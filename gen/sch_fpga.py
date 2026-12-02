"""The FPGA sheet: the LFE5UM5G-45F-8BG381C drawn one unit per bank (as on ECP5-2ADC-2DAC), its SDRAM, its flash and
configuration, the 25 MHz system clock, the LEDs, the DCU1 test port's MMCXs, and every supply ball's decoupling.
References 3xxx... no: 10xx (U1001 is the FPGA).

Every ball is joined by name (sch_util.pin_to): the pin plan is gen/fpga.py's (build/fpga_pins.json), and a net that
leaves the sheet ends in a hierarchical label at its ball. The pin plan is the one source of truth; this sheet, the
LPF (gen/lpf.py) and docs/INTERFACES.md read it.

Configuration (FPGA-TN-02038 Table 6.2 and 6.3; FPGA-DS-02012 3.5):
  * Master SPI from the W25Q128JV: CFG[2:0] = 010 (CFG1 4.7 k up, CFG0 and CFG2 1 k down); CCLK 33 ohm in series at
    the FPGA and 1 k up; CSSPIN 4.7 k up at the flash; IO2/IO3 (WP#, HOLD#) 10 k up, high during the x1 boot read.
  * PROGRAMN and INITN 4.7 k up. PROGRAMN also on a push button and on the FT2232H's ADBUS4 (through 1 k on the USB
    sheet): the host can reload the FPGA (ECP5-2ADC-2DAC REVB 6). DONE 4.7 k up, read by the FT2232H's ADBUS5, lights
    the DONE LED through a 2N7002; INITN to ADBUS6.
  * JTAG: TDI, TMS, TDO 4.7 k up, TCK 4.7 k down (Table 6.1).
  * VCCIO8 is +3V3, up before VCC and VCCAUX (the power sheet's order: +3V3, then +1V2 and VCCA, then +2V5).
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import sch_util as U
from sch_util import G, part, gnd, flag, W, J, label, note, title, pin_to, series_net
from sch_gnss import Grid, two
import fpga as F

PIN = None                      # the pin plan: signal -> ball (gen/fpga.py)
REF = "U1001"
KEY = "ECP5"
UNIT = {"0": 1, "1": 2, "2": 3, "3": 4, "6": 5, "7": 6, "8": 7, "DCU0": 8, "DCU1": 9, "CORE": 10, "GND": 11}

# the nets that leave this sheet, by signal, with their shape as seen from here
OUT = {"TX0_P", "TX0_N", "TX1_P", "TX1_N", "ETH_TXC", "ETH_TX_CTL", "ETH_TXD0", "ETH_TXD1", "ETH_TXD2", "ETH_TXD3",
       "ETH_MDC", "ETH_RST_N", "UART_TX", "TX_EN", "RX_SEL", "GNSS_EN", "PMCU_SCL", "PMCU_NRST", "PMCU_BOOT0",
       "TRIG_OUT",
       "SD_CLK", "SD_PWR_EN", "TELEM_TX", "TELEM_RTS", "EMMC_CLK", "EMMC_RST_N"}
IN = {"RX0_P", "RX0_N", "RX1_P", "RX1_N", "REFCLK_P", "REFCLK_N", "REFCLK1_P", "REFCLK1_N", "P2C_CLK_P", "P2C_CLK_N",
      "ETH_RXC", "ETH_RX_CTL", "ETH_RXD0", "ETH_RXD1", "ETH_RXD2", "ETH_RXD3", "ETH_INT_N", "UART_RX", "FTDI_RTS_N",
      "FTDI_DTR_N", "PPS_GPSDO", "PPS_F9P", "PWR_ST", "RX2_P", "RX2_N", "REF_MON_P", "REF_MON_N",
      "IMU_INT1", "IMU_INT2", "BUCK5_PG", "SD_CD_N", "TELEM_RX", "TELEM_CTS",
      "PPS_F9P_B", "F9PA_READY", "F9PB_READY"}
BIDIR = {"SD_CMD", "SD_D0", "SD_D1", "SD_D2", "SD_D3", "EMMC_CMD", "EMMC_D0", "EMMC_D1", "EMMC_D2", "EMMC_D3",
         "EMMC_D4", "EMMC_D5", "EMMC_D6", "EMMC_D7", "F9PA_SDA", "F9PA_SCL", "F9PB_SDA", "F9PB_SCL", "ETH_MDIO", "PMCU_SDA", "JTAG_TCK", "JTAG_TMS", "JTAG_TDI", "JTAG_TDO", "PROGRAMN", "DONE", "INITN"}
LOCAL = None                    # every other signal stays on this sheet (SDRAM, flash, clock, LEDs, spares, DCU1's port)


def ball_net(sig):
    return sig


def unit_pins(unit):
    _, pins = U.kisch.SYMS.get(U.PARTS[KEY]["sym"])
    return [p for p in pins if p["unit"] == unit]


def place_unit(name, x, y):
    return part(KEY, REF, x, y, unit=UNIT[name], value="LFE5UM5G-45F-8BG381C" if name == "0" else None,
                hide_value=name != "0")


def wire_unit(pl, name, supply=None):
    """Every pin of one unit: a used ball to its net (a hierarchical label if the net leaves the sheet), an unused
    I/O ball to a no-connect mark, supplies to their rails, grounds to ground."""
    inv = {b: s for s, b in PIN.items()}
    bars = {}
    for p in unit_pins(pl.unit):
        n = p["num"]
        d = F.BALLS[n]
        k = d["kind"]
        if n in inv:
            s = inv[n]
            if s in SPECIAL:
                pin_to(pl, n, SPECIAL[s])
            elif s in OUT:
                pin_to(pl, n, s, shape="output")
            elif s in IN:
                pin_to(pl, n, s, shape="input")
            elif s in BIDIR:
                pin_to(pl, n, s, shape="bidirectional")
            else:
                pin_to(pl, n, s)
        elif k == "io":
            pin_to(pl, n, "NC")
        elif k in ("gnd", "vcc", "vccaux", "vccio", "vcca", "vccauxa", "vcchtx", "vcchrx"):
            net = "GND" if k == "gnd" else RAIL_OF(d)
            (_, _), (dx, dy) = U.pin_dir(pl, n)
            if dy and net != "NC":
                bars.setdefault((dy, net), []).append(n)
            else:
                pin_to(pl, n, net)
        elif k == "nc":
            pin_to(pl, n, "NC")
        else:
            raise SystemExit("ball %s (%s) not wired" % (n, d["func"]))
    for (dy, net), nums in bars.items():
        U.pins_bar(pl, nums, net)


def RAIL_OF(d):
    f, k = d["func"], d["kind"]
    if k == "vcc":
        return "+1V2"
    if k == "vccaux":
        return "+2V5_AUX"
    if k == "vccio":
        return "+3V3"
    if k == "vcca":
        return "+1V2_VCCA"
    if k == "vccauxa":
        return "+2V5_AUXA"
    if k == "vcchtx":
        return "+1V2_HTX"                       # the unused DCU1 CH1's too: TN-02038 3.8 "Connect VCCA and VCCHTX to a power rail"
    if k == "vcchrx":
        return "NC" if f == "VCCHRX1_D1CH1" else "+1V2_HRX"     # 3.8: "Leave the VCCAUXA, VCCHRX ... open" (the unused channel's)
    raise KeyError(f)


# signals whose ball goes to a fixed net here (the unused DCU1 channel)
SPECIAL = {"DCU1_CH1_RX_P": "GND", "DCU1_CH1_RX_N": "GND", "DCU1_CH1_TX_P": "NC", "DCU1_CH1_TX_N": "NC"}


def decoupling(x0, y0, rail, caps, why, cols=8):
    """A row of decoupling for one rail: each capacitor from the rail to ground (one per ball, as TN-02038 Table 3.1)."""
    g = Grid(x0, y0, cols, w=17.78, h=22.86)
    for k, c in enumerate(caps):
        x, y = g.at()
        series_net(c, U.nref("C"), x, y, rail, "GND")
    note(x0, g.bottom() + 1, why, cols=60)
    return g.bottom() + 12


def build(S):
    global PIN
    U.begin(S, ref_base=1000)
    import json
    PIN = json.load(open(F.OUT))["assign"]
    title(20, 18, "FPGA: Lattice ECP5-5G LFE5UM5G-45F-8BG381C, its SDRAM, flash, clock and configuration", size=3.0)
    note(20, 26, "One box per I/O bank, as on ECP5-2ADC-2DAC.  Every ball is named by its ball number and its pad; a PCLK "
         "is a primary clock input.  The pin plan is gen/fpga.py's (build/fpga_pins.json), from Lattice's pinout CSV and "
         "checked against Project Trellis's database; the LPF and docs/INTERFACES.md are written from the same file.  "
         "Every bank's VCCIO is +3V3.  The footprint also takes the LFE5UM5G-25F-8BG381C, which has no DCU1 (the MMCX "
         "port) and leaves six I/O balls unconnected that this plan does not use.", cols=110)
    # ---- the six I/O banks ----
    for name, x, y in (("0", 90, 95), ("1", 260, 95), ("2", 430, 95), ("3", 600, 95), ("7", 90, 230), ("6", 260, 230)):
        u = place_unit(name, x, y)
        wire_unit(u, name)
    # ---- bank 8 with configuration and JTAG, and its parts ----
    u8 = place_unit("8", 430, 230)
    wire_unit(u8, "8")
    config_parts(470, 300)
    # ---- the SerDes ----
    d0 = place_unit("DCU0", 90, 390)
    wire_unit(d0, "DCU0")
    d1 = place_unit("DCU1", 260, 390)
    wire_unit(d1, "DCU1")
    ufl_port(330, 360)
    # ---- the SDRAM, the flash, the clock, the LEDs ----
    sdram(780, 95)
    flash(780, 250)
    clock_and_leds(780, 330)
    # ---- supplies and ground ----
    core = place_unit("CORE", 230, 520)
    wire_unit(core, "CORE")
    gu = place_unit("GND", 560, 520)
    wire_unit(gu, "GND")
    y = 600
    y = decoupling(30, y, "+1V2", ["C 10uF"] * 3 + ["C 100nF BGA"] * 20,
                   "VCC, the 1.2 V core: 3 x 10 uF and 100 nF a ball (TN-02038 Table 3.1), the 100 nF under the BGA (a trimmed 0402: C_0402_1005Metric_BGA).")
    y = decoupling(30, y, "+3V3", ["C 10uF"] * 7 + ["C 100nF BGA"] * 18,
                   "VCCIO, banks 0-3 and 6-8 at +3V3: 10 uF a bank and 100 nF a ball.")
    y2 = decoupling(520, 600, "+2V5_AUX", ["C 10uF"] + ["C 100nF BGA"] * 4, "VCCAUX 2.5 V (after its 120 ohm bead on the power sheet).", cols=6)
    y2 = decoupling(520, y2, "+2V5_AUXA", ["C 10uF"] + ["C 100nF BGA"] * 4, "VCCAUXA 2.5 V, the SerDes' auxiliary supply.", cols=6)
    y2 = decoupling(520, y2, "+1V2_VCCA", ["C 10uF"] + ["C 100nF BGA"] * 4, "VCCA 1.2 V +-3 %, the SerDes' analog supply.", cols=6)
    y2 = decoupling(520, y2, "+1V2_HTX", ["C 10uF"] + ["C 100nF BGA"] * 4, "VCCHTX 1.2 V, the transmitters' supply.", cols=6)
    y2 = decoupling(520, y2, "+1V2_HRX", ["C 10uF"] + ["C 100nF BGA"] * 3, "VCCHRX 1.2 V, the receivers' termination (AC-coupled inputs).", cols=6)
    # (the layout rework agent's RF fork, 2026-11-26: the coordinator's addition from S3's PDN check, +1V2 at 0.19 ohm at
    # 56 kHz against Lattice's 48 mohm) two 22 uF X5R 0805 on the core, by its VCC balls; fixed references after the
    # sheet's own (gen/p26.CORE_BULK)
    import p26
    g = Grid(520, y2, 6, w=17.78, h=22.86)
    for ref, key, rail in p26.CORE_BULK:
        x, y = g.at()
        series_net(key, ref, x, y, rail, "GND")
    note(520, g.bottom() + 1, "VCC bulk: 2 x 22 uF (X5R, 0805) beside the core balls, from S3's PDN check (2026-11-26): "
         "the core's impedance at the buck's crossover (about 56 kHz) was 0.19 ohm against Lattice's 48 mohm.", cols=60)
    watchdog(1000, 250)             # rp13: after everything else, fixed references


def config_parts(x0, y0):
    """Pulls on the configuration pins, the PROGRAMN button, DONE's LED."""
    title(x0 - 10, y0 - 8, "Configuration: pulls, PROGRAMN button, DONE LED (TN-02038 Tables 6.1-6.3)", size=1.6)
    g = Grid(x0, y0, 6)
    for net, key, to in (("CFG1", "R 4.7k", "+3V3"), ("CFG0", "R 1k", "GND"), ("CFG2", "R 1k", "GND"),
                         ("PROGRAMN", "R 4.7k", "+3V3"), ("INITN", "R 4.7k", "+3V3"), ("DONE", "R 4.7k", "+3V3"),
                         ("JTAG_TDI", "R 4.7k", "+3V3"), ("JTAG_TMS", "R 4.7k", "+3V3"), ("JTAG_TDO", "R 4.7k", "+3V3"),
                         ("JTAG_TCK", "R 4.7k", "GND"), ("FPGA_CCLK", "R 1k", "+3V3")):
        two(g, key, U.nref("R"), net, to)
    two(g, "R 33", U.nref("R"), "FPGA_CCLK", "FLASH_SCK")
    x, y = g.at()
    sw = part("SW_PUSH", U.nref("SW"), x, y, value="PROG")
    pin_to(sw, "1", "PROGRAMN")
    pin_to(sw, "2", "GND")
    # the DONE LED: +3V3, 1 k, LED, the 2N7002's drain; its gate on DONE
    x, y = g.at()
    q = part("2N7002", U.nref("Q"), x, y)
    pin_to(q, "1", "DONE")
    pin_to(q, "2", "GND")
    pin_to(q, "3", "DONE_LED_K")
    two(g, "R 1k", U.nref("R"), "+3V3", "DONE_LED_A")
    x, y = g.at()
    d = part("LED_R", U.nref("D"), x, y, rot=90, value="DONE")
    pin_to(d, "2", "DONE_LED_A")
    pin_to(d, "1", "DONE_LED_K")
    g.row()
    # P2C_CLK (the LMK1D1204's OUT1, AC-coupled on the signal sheet) into an LVDS PCLK pair: terminated here, 2 x 49.9 ohm
    # across the pair, the centre biased at 1.1 V (20 k / 10 k from +3V3, 100 nF): inside the LVDS comparator's
    # 0.05-2.35 V common-mode range (DS FPGA-DS-02012 Table 3.13, line 3315), so DIFFRESISTOR stays off
    two(g, "R 49.9", U.nref("R"), "P2C_CLK_P", "P2C_BIAS")
    two(g, "R 49.9", U.nref("R"), "P2C_CLK_N", "P2C_BIAS")
    two(g, "R 20k", U.nref("R"), "+3V3", "P2C_BIAS")
    two(g, "R 10k", U.nref("R"), "P2C_BIAS", "GND")
    two(g, "C 100nF", U.nref("C"), "P2C_BIAS", "GND")
    g.row()
    note(x0, g.bottom() + 1, "CFG[2:0] = 010: master SPI.  CCLK (ball U3) through 33 ohm to the flash, 1 k up at the "
         "FPGA (TN-02038 Table 6.2).  PROGRAMN low reloads from flash: the PROG button, or the FT2232H's ADBUS4.  The "
         "DONE LED lights once the FPGA is configured.  P2C_CLK: 2 x 49.9 ohm across the pair, its centre at 1.1 V (the "
         "pod's termination, which sat at the SYZYGY connector), for the AC-coupled LVDS into ball G2/F1.", cols=60)


def watchdog(x0, y0):
    """Netlist rp13 (2026-12-01; strategy review B8, recovery with nobody nearby): a MAX6369 on PROGRAMN.  Drawn last
    with fixed references, so nothing earlier renumbers."""
    title(x0 - 10, y0 - 8, "Configuration watchdog: MAX6369 on PROGRAMN, kicked by the gateware (WDT_KICK)", size=1.6)
    g = Grid(x0, y0, 4)
    x, y = g.at(2)
    w = part("MAX6369", "U1004", x, y)
    U.pins_to_bars(w, "MAX6369", {"WDI": "WDT_KICK", "SET2": "WDT_SET2", "SET1": "+3V3", "SET0": "WDT_SET0",
                                  "WDO": "WDT_WDO", "N.C.": "NC", "VCC": "+3V3", "GND": "GND"}, rail_len=17.78)
    two(g, "C 100nF", "C1088", "+3V3", "GND")
    two(g, "R 10k", "R1026", "WDT_KICK", "GND")               # WDI defined while the FPGA is unconfigured (its 100 k maximum)
    g.row()
    # (netlist rp15, the coordinator's remote-use item, 2026-12-01) armed only by the pMCU: SET2 = DONE AND WDT_EN,
    # SET0 = NOT SET2, SET1 = +3V3.  Both high: 110 (10-30 s start-up delay, then a 10-30 s time-out); otherwise 011,
    # disabled.  WDT_EN is the pMCU's PA0 with 10 k down (R1027, until rp14 SET0's pull-up on DONE_LED_K), so a blank,
    # reset or bootloader pMCU leaves the watchdog off.  The parts are the board's own 74LVC1G08 and 74LVC2G14 (no new
    # BOM line); the 2G14's second gate is unused, its input grounded, as U208's.  A row's gap first: the MAX6369's
    # ground bar reaches into the next row's cells
    g.k += g.cols
    x, y = g.at(2)
    a = part("LVC1G08", "U1005", x, y)
    for pn, net in (("1", "DONE"), ("2", "WDT_EN"), ("3", "GND"), ("4", "WDT_SET2"), ("5", "+3V3")):
        pin_to(a, pn, net)
    x, y = g.at(2)
    v = part("LVC2G14", "U1006", x, y)
    for pn, net in (("1", "WDT_SET2"), ("3", "GND"), ("4", "NC"), ("6", "WDT_SET0")):
        pin_to(v, pn, net)
    flag("+3V3", *v.pin("5"))
    gnd(*v.pin("2"))
    g.row()
    two(g, "C 100nF", "C1089", "+3V3", "GND")                 # U1005's, at its pin 5
    two(g, "C 100nF", "C1090", "+3V3", "GND")                 # U1006's, at its pin 5
    two(g, "R 10k", "R1027", "WDT_EN", "GND")                 # disarmed while the pMCU's PA0 floats
    two(g, "R 0", "R1028", "WDT_WDO", "PROGRAMN")             # lift it to take the watchdog off PROGRAMN (bring-up)
    x, y = g.at()
    W((x - 10.16, y), (x + 5.08, y))
    label(x - 10.16, y, "WDT_EN")
    U.S.hlabel(x + 5.08, y, "WDT_EN", shape="input", rot=0)
    g.row()
    note(x0, g.bottom() + 1, "MAX6369 (pin-selectable watchdog timer, open-drain output).  The gateware toggles WDT_KICK "
         "(ball V1) at 1 Hz or faster.  If no edge comes for 10-30 s, WDO pulls PROGRAMN low for 100-300 ms and the "
         "FPGA reloads from the address its running image named (ecppack --bootaddr): the golden image.\n"
         "Armed by the pMCU (rp15): SET2 = DONE AND WDT_EN (U1005), SET0 = NOT SET2 (U1006), SET1 = +3V3.  Both high: "
         "110, a 10-30 s start-up delay and then a 10-30 s time-out.  Otherwise 011, disabled (WDO high), so the timer "
         "never runs while the FPGA is configuring, blank, or being programmed over JTAG (PROGRAMN can only fall in user "
         "mode: TN-02039 4.6.2 forbids a falling edge during initialization), nor until the pMCU's firmware raises "
         "WDT_EN (PA0, 10 k down: off while the pMCU is blank, in reset or in its bootloader).  A setting change takes "
         "effect after the 300 us set-up time without a power cycle (MAX6369 data sheet, Applications Information), so "
         "the pMCU can disarm a bitstream that kicks badly from afar.  R1028 (0 ohm) still takes the watchdog off "
         "PROGRAMN.", cols=60)


def flash(x0, y0):
    title(x0 - 10, y0 - 8, "Flash: W25Q128JV, 16 MB, quad SPI: the bitstream, the VexRiscv's firmware, patterns", size=1.6)
    g = Grid(x0, y0, 5)
    x, y = g.at(2)
    f = part("W25Q128", "U1003", x, y)
    for pin, net in (("1", "FLASH_CS_N"), ("2", "FLASH_IO1"), ("3", "FLASH_IO2"), ("5", "FLASH_IO0"), ("6", "FLASH_SCK"),
                     ("7", "FLASH_IO3"), ("8", "+3V3"), ("4", "GND")):
        pin_to(f, pin, net)
    two(g, "C 100nF", U.nref("C"), "+3V3", "GND")
    two(g, "R 4.7k", U.nref("R"), "FLASH_CS_N", "+3V3")
    two(g, "R 10k", U.nref("R"), "FLASH_IO2", "+3V3")
    two(g, "R 10k", U.nref("R"), "FLASH_IO3", "+3V3")
    g.row()
    return g.bottom()


def sdram(x0, y0):
    title(x0 - 10, y0 - 8, "SDRAM: W9825G6KH-6I, 32 MB, 16 bits (the GNSS capture buffer and long patterns)", size=1.6)
    x, y = x0 + 40, y0 + 58
    m = part("W9825G6KH", "U1002", x, y)
    names = {"A10/AP": "SDRAM_A10", "LDQM": "SDRAM_DQML", "UDQM": "SDRAM_DQMH", "CLK": "SDRAM_CLK", "CKE": "SDRAM_CKE",
             "CS_N": "SDRAM_CS_N", "RAS_N": "SDRAM_RAS_N", "CAS_N": "SDRAM_CAS_N", "WE_N": "SDRAM_WE_N", "BA0": "SDRAM_BA0",
             "BA1": "SDRAM_BA1", "VDD": "+3V3", "VDDQ": "+3V3", "VSS": "GND", "VSSQ": "GND", "NC": "NC"}
    for i in range(13):
        names.setdefault("A%d" % i, "SDRAM_A%d" % i)
    for i in range(16):
        names["DQ%d" % i] = "SDRAM_DQ%d" % i
    U.pins_to_bars(m, "W9825G6KH", names)
    g = Grid(x0 + 90, y0 + 10, 3, w=17.78, h=22.86)
    for c in ["C 10uF"] + ["C 100nF"] * 7:
        x, y = g.at()
        series_net(c, U.nref("C"), x, y, "+3V3", "GND")
    note(x0, g.bottom() + 1, "100 nF at each of VDD x3 and VDDQ x4, 10 uF beside.  Clock it half a cycle off the command "
         "lines (ECP5-2ADC-2DAC REVB 19: the gateware's inverted ODDRX1F); keep SDRAM_CLK's length with the commands'.",
         cols=60)


def clock_and_leds(x0, y0):
    title(x0 - 10, y0 - 8, "25 MHz system clock, LEDs, spare balls", size=1.6)
    g = Grid(x0, y0, 5)
    x, y = g.at(2)
    o = part("OSC25", "X1001", x, y)
    U.pins_to(o, "OSC25", {"EN": "+3V3", "GND": "GND", "OUT": "CLK25_OSC", "VDD": "+3V3"})
    two(g, "C 100nF", U.nref("C"), "+3V3", "GND")
    two(g, "R 33", U.nref("R"), "CLK25_OSC", "CLK25")
    g.row()
    for k in range(4):
        two(g, "R 1k", U.nref("R"), "LED%d" % k, "LED%d_A" % k)
        x, y = g.at()
        d = part("LED_R", U.nref("D"), x, y, rot=90, value="LED%d" % k)
        pin_to(d, "2", "LED%d_A" % k)
        pin_to(d, "1", "GND")
    g.row()
    for s in ("SPARE3_0", "SPARE3_1", "SPARE7_0", "SPARE7_1"):
        x, y = g.at()
        tp = part("TP", U.nref("TP"), x, y, value=s)
        pin_to(tp, "1", s)
    g.row()
    note(x0, g.bottom() + 1, "The oscillator's 25 MHz feeds a PCLK ball (B11) for LiteX's system PLL.  LED0-3 are "
         "lit by a high; on the board they read LED3 LED2 LED1 LED0 from left to right (ECP5-2ADC-2DAC REVB 28).  Four "
         "spare balls (banks 3 and 7) on test pads.", cols=60)


def ufl_port(x0, y0):
    """DCU1 channel 0's TX to two MMCXs (its RX is the fifth sampler's): TX2 out through 100 nF, RX2 in through 100 nF (the channel's internal termination
    biases its side)."""
    title(x0 - 10, y0 - 8, "DCU1 channel 0: TX on two MMCX (a test port); RX from the fifth sampler (telemetry sheet)", size=1.6)
    g = Grid(x0, y0, 4)
    for k, (sig, jack) in enumerate((("TX2_P", "TX2_MMCX_P"), ("TX2_N", "TX2_MMCX_N"))):
        two(g, "C 100nF", U.nref("C"), sig, jack)
        x, y = g.at()
        j = part("MMCX", "J%d" % (1003 + k), x, y, value=jack.replace("_MMCX", ""))
        pin_to(j, "1", jack)
        pin_to(j, "2", "GND")
    g.row()
    note(x0, g.bottom() + 1, "TX2 (W13/W14): a third output at up to 5 Gb/s, each leg AC-coupled to an MMCX "
         "(docs/TELEMETRY.md item 9).  RX2 (Y14/Y15): the fifth sampler's stream (item 10), AC-coupled on the telemetry "
         "sheet.  The MMCXs stand clear of fine-pitch parts (ECP5-2ADC-2DAC REVB 27).  DCU1 channel 1 is unused: its RX to ground, its TX open, VCCHTX on +1V2_HTX, VCCHRX "
         "open (TN-02038 3.8).  DCU1's REFCLK comes from the LMK1D1204's OUT3 (signal sheet).", cols=60)
