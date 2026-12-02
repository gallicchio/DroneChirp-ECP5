#!/usr/bin/env python3
"""swd_regs.py - read the pMCU's registers over SWD, with no FPGA or carrier attached.

The firmware keeps its register file in RAM (src/regs.c's `img`: what the host reads at sub-address 0x4000 + offset).
This tool finds that array's address in the ELF, reads it through an ST-LINK on the Tag-Connect footprint with
openocd, without halting or resetting the chip, and prints every register by name.  The names, offsets and widths
come from src/regs.h itself, so the tool cannot drift from the firmware.

  tools/swd_regs.py                      # every register, decoded (needs build/firmware.elf: run `make` first)
  tools/swd_regs.py TMP117_EEPROM STATUS FAULTS
  tools/swd_regs.py --watch 1            # again every second
  tools/swd_regs.py --raw                # a hex dump of the image
  tools/swd_regs.py --save regs.bin      # keep the image;  --load regs.bin decodes one later, with no probe
  tools/swd_regs.py --elf build_rp13/firmware.elf --openocd-args "-f interface/stlink.cfg -f target/stm32g0x.cfg"

The ELF must be the one that is flashed (the address moves from build to build).  The read attaches the debugger and
does nothing else: no halt, no reset, so the firmware, its watchdog and the heater loops run on.  After an ST-LINK has
attached, the chip ignores the BOOT0 pin until the next power-on (RM0444 2.5).
"""
import argparse
import os
import re
import struct
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
FW = os.path.dirname(HERE)
NM = os.environ.get("NM", "/usr/bin/arm-none-eabi-nm")

RESET_CAUSES = {1: "power-on", 2: "the reset pin", 4: "the watchdog", 8: "software", 16: "other",
                32: "the option-byte loader"}
EE_OUTCOME = {0: "not yet checked", 1: "already right", 2: "programmed and verified", 3: "PROGRAMMING FAILED",
              4: "no answer"}


def parse_regs_h(path):
    """[(name, offset, count, bits, signed, comment)] from the REG_ defines, and {prefix: {bit: name}} for bit names."""
    regs, bits = [], {}
    text = open(path).read()
    for m in re.finditer(r"^#define\s+REG_(\w+)\s+(0x[0-9A-Fa-f]+)\s*(?:/\*\s*(.*))?$", text, re.M):
        name, off, comment = m.group(1), int(m.group(2), 16), (m.group(3) or "").strip()
        mm = re.match(r"(?:(\d+)\s*x\s*)?(\d+)\b", comment)
        count = int(mm.group(1)) if mm and mm.group(1) else 1
        width = int(mm.group(2)) if mm else 16
        if width not in (16, 32):
            count, width = width, 8                         # a block ("128 RW": CAL): that many bytes
        signed = "(signed)" in comment[:60]
        regs.append((name, off, count, width, signed, comment.rstrip("*/ ").strip()))
    for m in re.finditer(r"^#define\s+(ST|FAULT|FAULT2|CTL|HS|BOOT_OPT)_(\w+)\s+\(1u\s*<<\s*(\d+)\)", text, re.M):
        bits.setdefault(m.group(1), {})[int(m.group(3))] = m.group(2)
    return regs, bits


def image_symbol(elf, source="regs.c", name="img"):
    """(address, size) of `name` as defined in `source` (three modules have an `img`)."""
    out = subprocess.run([NM, "-S", "-l", elf], capture_output=True, text=True, check=True).stdout
    for line in out.splitlines():
        f = line.split()
        if len(f) >= 5 and f[3] == name and os.path.basename(f[4].split(":")[0]) == source:
            return int(f[0], 16), int(f[1], 16)
    raise SystemExit(f"{elf}: no `{name}` from {source} (was it built with -g?)")


def read_swd(addr, size, openocd, args):
    cmd = [openocd] + args.split() + ["-c", "init", "-c", f"mdb 0x{addr:08x} {size}", "-c", "exit"]
    p = subprocess.run(cmd, capture_output=True, text=True)
    data = bytearray()
    for line in (p.stdout + p.stderr).splitlines():
        m = re.match(r"^0x([0-9a-fA-F]{8}):((?:\s+[0-9a-fA-F]{2})+)\s*$", line)
        if m:
            data += bytes(int(b, 16) for b in m.group(2).split())
    if len(data) < size:
        sys.stderr.write(p.stdout + p.stderr)
        raise SystemExit(f"openocd read {len(data)} of {size} bytes (probe attached? board powered? see above)")
    return bytes(data[:size])


def bit_names(v, table):
    return " ".join(table.get(b, f"bit{b}") for b in range(16) if v >> b & 1) or "-"


def show(img, regs, bits, only):
    for name, off, count, width, signed, comment in regs:
        if only and name not in only:
            continue
        if off + count * width // 8 > len(img):
            continue
        if width == 8:
            print(f"0x{off:03X} {name:<16} {img[off:off + count].hex()}")
            continue
        fmt = "<" + ({16: "h", 32: "i"} if signed else {16: "H", 32: "I"})[width]
        vals = [struct.unpack_from(fmt, img, off + k * width // 8)[0] for k in range(count)]
        text = " ".join(f"{v}" for v in vals) if count > 1 else f"{vals[0]} (0x{vals[0] & (2**width - 1):0{width // 4}X})"
        extra = ""
        v = vals[0] & 0xFFFF
        if name == "STATUS":
            extra = bit_names(v, bits.get("ST", {}))
        elif name == "ALERT_LATCH":
            extra = bit_names(v, bits.get("ST", {}))
        elif name == "CONTROL":
            extra = bit_names(v, bits.get("CTL", {}))
        elif name == "FAULTS":
            extra = bit_names(v, bits.get("FAULT", {}))
        elif name == "HEAT_STATE":
            extra = bit_names(v & 0xFF, bits.get("HS", {})) + f"; ready grade {v >> 8 & 3}"
            if v & 0xF000:
                extra += "; STUCK-LOOP TRIP, group " + " ".join(str(k + 1) for k in range(4) if v >> (12 + k) & 1)
        elif name == "RESET_CAUSE":
            extra = RESET_CAUSES.get(v, "?")
        elif name == "TMP117_EEPROM":
            extra = "; ".join(f"sensor {k}: {EE_OUTCOME.get(v >> 4 * k & 15, '?')}" for k in range(4))
            if all((v >> 4 * k & 15) in (1, 2) for k in range(4)):
                extra += "  -> the 85 C cut-off is in every sensor"
            else:
                extra += "  -> TREAT THE CUT-OFF AS NOT ARMED"
        elif name == "ID":
            extra = struct.pack("<I", vals[0])[::-1].decode("ascii", "replace")
        print(f"0x{off:03X} {name:<16} {text}" + (f"   [{extra}]" if extra else ""))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("names", nargs="*", help="registers to print (regs.h names without REG_); default: all")
    ap.add_argument("--elf", default=os.path.join(FW, "build", "firmware.elf"))
    ap.add_argument("--regs-h", default=os.path.join(FW, "src", "regs.h"))
    ap.add_argument("--openocd", default="openocd")
    ap.add_argument("--openocd-args", default="-f interface/stlink.cfg -f target/stm32g0x.cfg")
    ap.add_argument("--raw", action="store_true")
    ap.add_argument("--save")
    ap.add_argument("--load", help="decode a saved image instead of reading the chip")
    ap.add_argument("--watch", type=float, metavar="SECONDS")
    a = ap.parse_args(argv)
    regs, bits = parse_regs_h(a.regs_h)
    while True:
        if a.load:
            img = open(a.load, "rb").read()
        else:
            addr, size = image_symbol(a.elf)
            img = read_swd(addr, size, a.openocd, a.openocd_args)
            print(f"# {os.path.relpath(a.elf)}: regs.c img at 0x{addr:08x}, {size} bytes")
        if a.save:
            open(a.save, "wb").write(img)
        if a.raw:
            for o in range(0, len(img), 16):
                print(f"0x{o:03X}: " + " ".join(f"{b:02x}" for b in img[o:o + 16]))
        else:
            show(img, regs, bits, set(n.upper().replace("REG_", "") for n in a.names))
        if not a.watch or a.load:
            return 0
        time.sleep(a.watch)


if __name__ == "__main__":
    sys.exit(main())
