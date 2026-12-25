#!/usr/bin/env python3
"""test_pin_modes.py - the one check the host tests cannot make: that src/target/hw_stm32.c, which they replace with
test/sim.c, leaves every output of its pin table an output.  For each build variant the file is run through the
preprocessor with that variant's defines; then every pin of `out_pins` (and REFBUF, the IN_SEL line) is collected,
and every pin_mode(GPIOx, n, MODE_AN or MODE_IN) in hw_init() after the table's loop must name a pin that is not one
of them.  (2026-12-01: hw_init() set PA1, rp14's HEAT_ARM, back to analog after the loop, so on the chip the heaters
could never have armed, and every host test passed.)  Each variant also checks that no two outputs share a pin."""
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
FW = os.path.dirname(HERE)
CC = os.environ.get("CROSS_CC", "/usr/bin/arm-none-eabi-gcc")
SRC = os.environ.get("PIN_MODES_SRC", os.path.join(FW, "src", "target", "hw_stm32.c"))   # (a planted copy: the test of this test)
INC = ["-I" + os.path.join(FW, d) for d in ("src", "vendor/cmsis-device-g0/Include", "vendor/cmsis-core/Include")]
VARIANTS = {"rp16": [], "rp15": ["-DBOARD_NETLIST=15"], "rp14": ["-DBOARD_NETLIST=14"], "rp13": ["-DBOARD_NETLIST=13"]}

fails = 0


def check(cond, what):
    global fails
    if not cond:
        fails += 1
        print("  FAIL", what)


def expand(defs):
    """The file preprocessed for one variant, with the device header replaced by an empty one, so GPIOx stays a name"""
    with tempfile.TemporaryDirectory() as stub:
        open(os.path.join(stub, "stm32g0xx.h"), "w").write("")
        cmd = [CC, "-E", "-P", "-DTARGET_STM32", "-DSTM32G071xx", "-mcpu=cortex-m0plus", "-mthumb", "-I" + stub] + defs \
              + INC + [SRC]
        return subprocess.run(cmd, capture_output=True, text=True, check=True).stdout


def pins_of(text):
    """[(port letter, pin)] in `text`, written as GPIOx, n or the CMSIS expansion of GPIOx."""
    return [(m.group(1), int(m.group(2))) for m in re.finditer(r"GPIO([A-F])\s*,\s*(\d+)", text)]


for name, defs in VARIANTS.items():
    # the pin table and REFBUF, from the preprocessed source with the GPIOx macros kept readable
    pre = expand(defs)
    m = re.search(r"out_pins\s*\[[^\]]*\]\s*=\s*\{(.*?)\};", pre, re.S)
    check(m is not None, f"{name}: out_pins found")
    outs = pins_of(m.group(1)) if m else []
    rb = re.search(r"pin_refbuf\s*=\s*\{\s*GPIO([A-F])\s*,\s*(\d+)\s*\}", pre)
    check(len(outs) == len(set(outs)), f"{name}: two outputs share a pin: {sorted(outs)}")
    # hw_init's body after the output loop
    h = re.search(r"void\s+hw_init\s*\(\s*void\s*\)\s*\{(.*)", pre, re.S)
    body = h.group(1) if h else ""
    loop_end = body.find("hw_refbuf_sel")
    after = body[loop_end:] if loop_end >= 0 else body
    for mm in re.finditer(r"pin_mode\s*\(\s*GPIO([A-F])\s*,\s*(\d+)\s*,\s*MODE_(AN|IN)\s*\)", after):
        p = (mm.group(1), int(mm.group(2)))
        check(p not in outs, f"{name}: hw_init sets P{p[0]}{p[1]}, an output of the pin table, to MODE_{mm.group(3)} "
                              "after the table's loop")
        if rb:
            check(p != (rb.group(1), int(rb.group(2))) or mm.group(3) == "AN",
                  f"{name}: REFBUF P{p[0]}{p[1]} made an input")
    # (2026-12-24) the speed of the pins whose edges matter.  OSPEEDR is 0 after a reset: 2 MHz at most, edges of up to
    # 75-100 ns (DS12232 table 53), against an SPI clock whose half period is 62-125 ns, and against 10 ns/V at the
    # inputs of the 74LVC1G08s behind the heaters' PWM and FF_EN.  They need speed 1: 15-30 ns.  The lines that stay at 0
    # do so by the loop's own `if`.
    fast = {m.group(1) + m.group(2) for m in re.finditer(r"pin_speed\s*\(\s*GPIO([A-F])\s*,\s*(\d+)\s*,\s*1\s*\)", pre)}
    for pin, what in (("D1", "SPI2 SCK"), ("B15", "SPI2 MOSI"), ("A8", "TIM1 CH1"), ("A9", "TIM1 CH2"), ("A10", "TIM1 CH3"),
                      ("A11", "TIM1 CH4")):
        check(pin in fast, f"{name}: P{pin} ({what}) is left at OSPEEDR's reset value, 2 MHz")
    loop = body[:loop_end]
    check(re.search(r"pin_speed\s*\(\s*p->port\s*,\s*p->pin\s*,[^;]*\?\s*0\s*:\s*1\s*\)", loop) is not None,
          f"{name}: the output loop does not give every pin a speed")
    print(f"pin_modes: {name}: {len(outs)} outputs" + (f", REFBUF P{rb.group(1)}{rb.group(2)}" if rb else ""))

print("pin_modes: %d failure(s)" % fails)
sys.exit(1 if fails else 0)
