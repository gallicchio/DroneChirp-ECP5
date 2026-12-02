#!/usr/bin/env python3
"""test_swd_regs.py - tools/swd_regs.py without a probe: its reading of src/regs.h, its choice of the register image's
symbol in an ELF, its parsing of openocd's memory dump, and its decoding of an image (TMP117_EEPROM's verdict above
all: bring-up reads it before trusting the 85 C cut-off)."""
import io
import os
import struct
import subprocess
import sys
import tempfile
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
import swd_regs  # noqa: E402

fails = 0


def check(cond, what):
    global fails
    if not cond:
        fails += 1
        print("  FAIL", what)


regs, bits = swd_regs.parse_regs_h(os.path.join(HERE, "..", "src", "regs.h"))
by = {r[0]: r for r in regs}
check(by["ID"][1:4] == (0x00, 1, 32), "ID is 32 bits at 0")
check(by["STATUS"][1:4] == (0x06, 1, 16), "STATUS")
check(by["TEMP"][1:5] == (0x20, 4, 16, True), "TEMP is four signed 16-bit values")
check(by["TMP117_EEPROM"][1] == 0x58, "TMP117_EEPROM at 0x58")
check(by["UPTIME_S"][2:4] == (1, 32), "UPTIME_S is 32 bits")
check(by["CAL"][1:4] == (0x80, 128, 8), "CAL is 128 bytes")
check(bits["ST"][0] == "PLL_LOCKED" and bits["ST"][12] == "THERM", "STATUS bit names")
check(bits["FAULT"][9] == "CAL", "FAULTS bit names")
# no two registers overlap (a wrong width would show here)
spans = sorted((o, o + c * w // 8, n) for n, o, c, w, s, _ in regs)
for (a0, a1, an), (b0, b1, bn) in zip(spans, spans[1:]):
    check(a1 <= b0, f"{an} (to 0x{a1:X}) overlaps {bn} (from 0x{b0:X})")

# an image: the decode
size = 0x200
img = bytearray(size)
struct.pack_into("<I", img, by["ID"][1], 0x44434852)
struct.pack_into("<H", img, by["STATUS"][1], 0x1001)
struct.pack_into("<H", img, by["TMP117_EEPROM"][1], 0x2121)
struct.pack_into("<4h", img, by["TEMP"][1], 2512, -40, 6500, 8499)
struct.pack_into("<H", img, by["RESET_CAUSE"][1], 4)


def decode(image, *names):
    with tempfile.NamedTemporaryFile(suffix=".bin", delete=False) as f:
        f.write(image)
    out = io.StringIO()
    with redirect_stdout(out):
        swd_regs.main(["--load", f.name] + list(names))
    os.unlink(f.name)
    return out.getvalue()


text = decode(img)
check("DCHR" in text, "ID decoded as DCHR")
check("PLL_LOCKED" in text and "THERM" in text, "STATUS bits named")
check("2512 -40 6500 8499" in text, "TEMP signed")
check("the watchdog" in text, "RESET_CAUSE named")
check("the 85 C cut-off is in every sensor" in text, "TMP117_EEPROM 0x2121 is a pass")
struct.pack_into("<H", img, by["TMP117_EEPROM"][1], 0x2321)
text = decode(img, "TMP117_EEPROM")
check("PROGRAMMING FAILED" in text and "NOT ARMED" in text, "TMP117_EEPROM with a failed sensor is not a pass")
check(text.count("\n") == 1, "one register asked for, one line")
struct.pack_into("<H", img, by["TMP117_EEPROM"][1], 0x0000)
check("NOT ARMED" in decode(img, "TMP117_EEPROM"), "an unchecked TMP117_EEPROM is not a pass")

struct.pack_into("<H", img, by["HEAT_STATE"][1], 0x4109)
text = decode(img, "HEAT_STATE")
check("ARMED" in text and "READY" in text and "ready grade 1" in text and "STUCK-LOOP TRIP, group 3" in text,
      "HEAT_STATE decoded, the stuck-loop trip's group named")

# openocd's dump, as 0.12 prints `mdb`
fake = "\n".join(f"0x{0x200003ad + o:08x}: " + " ".join(f"{b:02x}" for b in img[o:o + 32]) for o in range(0, size, 32))
with tempfile.TemporaryDirectory() as d:
    sh = os.path.join(d, "openocd")
    open(sh, "w").write("#!/bin/sh\ncat <<'X'\nOpen On-Chip Debugger\nInfo : stm32g0x.cpu: hardware has 4 breakpoints\n"
                        + fake + "\nX\n")
    os.chmod(sh, 0o755)
    got = swd_regs.read_swd(0x200003ad, size, sh, "")
    check(got == bytes(img), "the dump parsed back to the image")
    open(sh, "w").write("#!/bin/sh\necho 'Error: open failed' >&2\n")
    try:
        swd_regs.read_swd(0x200003ad, size, sh, "")
        check(False, "a failed openocd must stop the tool")
    except SystemExit:
        pass

# the symbol in a real ELF, if one is built: regs.c's img, not sensors.c's or adc16.c's
elf = os.path.join(HERE, "..", "build", "firmware.elf")
if os.path.exists(elf):
    addr, sz = swd_regs.image_symbol(elf)
    nm = subprocess.run([swd_regs.NM, "-S", "-l", elf], capture_output=True, text=True).stdout
    line = [x for x in nm.splitlines() if f"{addr:08x}" in x and " img" in x]
    check(len(line) == 1 and "regs.c" in line[0], "regs.c's img chosen")
    check(0x20000000 <= addr < 0x20009000, "the image is in RAM")
    print(f"swd_regs: regs.c img at 0x{addr:08x}, {sz} bytes, in build/firmware.elf")
else:
    print("swd_regs: build/firmware.elf not built; the symbol check was skipped")
print("swd_regs: %d failure(s)" % fails)
sys.exit(1 if fails else 0)
