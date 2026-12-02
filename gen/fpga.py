#!/usr/bin/env python3
"""The LFE5UM5G-45F-8BG381C's ball map, and which signal lives on which ball (after ECP5-2ADC-2DAC's gen/fpga.py,
rewritten for the 381-ball package and the SerDes).

    python3 gen/fpga.py        writes build/fpga_pins.json and prints the plan, by bank and as a ball picture

Sources, never retyped:
  * Lattice's pinout file, datasheets/lattice/ECP5UM5G-45Pinout.csv (git-ignored; Lattice's "Pin Out For ECP5-5G-45",
    the same file the ULX3S repository carries). Every ball's function, bank, dual function and pair.
  * Project Trellis's database for the same die (iodb.json, LFE5UM5G-45F; $TRELLIS_DB or the oss-cad-suite path below):
    every user I/O ball's (row, column, PIO letter), which must agree with the CSV's pad name (PT36A is row 0, column
    36, PIO A). A disagreement stops the build.
  * The -25F's file, datasheets/lattice/ECP5UM5G-25Pinout.csv: the footprint also takes the LFE5UM5G-25F-8BG381C
    (PLAN.md section 1). Its map is the 45F's but for six I/O balls it leaves unconnected (A15, C9, D10, E10, M5, T16)
    and DCU1. No signal here may use those six balls (NO_25F), so a -25F board loses only DCU1 (the MMCX test port and the monitor sampler).

The rule (as on ECP5-2ADC-2DAC): each peripheral faces one side of the package and takes the bank on that side, its
bits handed out in the order a ribbon arriving from that side meets the balls. A data bit is a data bit: the physical
order wins, and gen/pinswap.py (phase 2) may permute a bus within its bank to untangle the escape.

    bank 1, north right: the SDRAM's data and address        bank 0, north left: the SDRAM's control, CLK25, LEDs
    bank 2, east upper:  Ethernet (RGMII, MDIO) and the FT2232H's UART
    bank 6, west lower:  P2C_CLK, F9P A's PPS, the F9P links' I2C (all bound south-west)
    bank 3, east lower:  its south-east corner: the zone-bound lines through the centre bridge (the pMCU's I2C, NRST
                         and ALERT_N, TX_EN, RX_SEL, GNSS_EN, MON_SEL, PPS_GPSDO, REF_MON; 2026-11-26, by direction);
                         the power status lines and spares
    bank 7:              the microSD, eMMC, UARTs, F9P B's PPS
    bank 8, south-west: sysCONFIG: the SPI flash, JTAG
    south edge:          the SerDes (DCU0 cols 4-12: the pod's two lanes and REFCLK; DCU1 cols 13-20: the MMCX test port, the monitor sampler)

Every bank's VCCIO is +3V3. LVDS inputs (P2C_CLK) work at any VCCIO on the left and right banks (DS FPGA-DS-02012
Table 3.11 note 3: "These differential inputs use LVDS input comparator, which uses VCCAUX power"; note 4: "All
differential inputs and LVDS25 output are supported in the Left and Right banks only").
"""
import collections, csv, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CSV45 = os.path.join(ROOT, "datasheets", "lattice", "ECP5UM5G-45Pinout.csv")
CSV25 = os.path.join(ROOT, "datasheets", "lattice", "ECP5UM5G-25Pinout.csv")
OUT = os.path.join(ROOT, "build", "fpga_pins.json")
TRELLIS = os.environ.get("TRELLIS_DB", os.path.expanduser(
    "~/mudd/133electronics/icepi-zero-dac-adc/tools/oss-cad-suite/share/trellis/database"))
PART = "LFE5UM5G-45F-8BG381C"
PACKAGE = "CABGA381"
ROWS = "ABCDEFGHJKLMNPRTUVWY"        # 20 rows: no I, O, Q, S
PITCH = 0.8


def _load(path):
    rows = list(csv.reader(open(path, encoding="utf-8", errors="replace")))
    hdr = next(i for i, r in enumerate(rows) if PACKAGE in [c.strip() for c in r])
    H = [c.strip() for c in rows[hdr]]
    ci = {h: i for i, h in enumerate(H)}
    balls = {}
    for r in rows[hdr + 1:]:
        if len(r) <= ci[PACKAGE]:
            continue
        b = r[ci[PACKAGE]].strip()
        if not b or b == "-":
            continue
        func = r[ci["Pin/Ball Function"]].strip()
        bank = r[ci["Bank"]].strip()
        d = dict(ball=b, pad=r[0].strip(), func=func, bank=bank, dual=r[ci["Dual Function"]].strip(),
                 diff=r[ci["Differential"]].strip(), hs=r[ci["High Speed"]].strip() == "TRUE", dqs=r[ci["DQS"]].strip())
        d["row"] = ROWS.index(b[0])
        d["col"] = int(b[1:]) - 1
        d["ring"] = min(d["row"], d["col"], 19 - d["row"], 19 - d["col"])
        d["x"] = round((d["col"] - 9.5) * PITCH, 3)           # package frame, mm, x right, y down, origin at the centre
        d["y"] = round((d["row"] - 9.5) * PITCH, 3)
        d["io"] = bool(re.match(r"P[LRTB]\d", func))
        d["pclk"] = "PCLK" in d["dual"]
        d["kind"] = ("io" if d["io"] else "gnd" if func == "GND" else "vcc" if func == "VCC" else
                     "vccauxa" if func.startswith("VCCAUXA") else "vccaux" if func.startswith("VCCAUX") else
                     "vccio" if func.startswith("VCCIO") else "vcca" if re.match(r"VCCA\d", func) else
                     "vcchtx" if func.startswith("VCCHTX") else "vcchrx" if func.startswith("VCCHRX") else
                     "serdes" if func.startswith(("HDTX", "HDRX", "REFCLK")) else
                     "nc" if func in ("NC", "RESERVED") else "cfg")
        balls[b] = d
    return balls


if os.path.exists(CSV45):
    BALLS = _load(CSV45)
else:                         # a fresh clone: the CSV is a vendor file (git-ignored); the committed plan carries its balls
    BALLS = json.load(open(OUT))["balls"]
    print("gen/fpga.py: %s not found; the ball map is build/fpga_pins.json's" % os.path.relpath(CSV45, ROOT))
assert len(BALLS) == 381, len(BALLS)


def _trellis_check():
    """Every user I/O ball in the CSV is the PIO Trellis puts there (row, column, letter from the pad name)."""
    path = os.path.join(TRELLIS, "ECP5", "LFE5UM5G-45F", "iodb.json")
    if not os.path.exists(path):
        return "Trellis database not found (%s): the CSV was not cross-checked" % path
    pk = json.load(open(path))["packages"][PACKAGE]
    bad = []
    io = {b for b, d in BALLS.items() if d["io"]}
    if set(pk) != io:
        bad.append("ball sets differ: CSV only %s, Trellis only %s" % (sorted(io - set(pk))[:8], sorted(set(pk) - io)[:8]))
    for b in sorted(io & set(pk)):
        m = re.match(r"P([LRTB])(\d+)([A-D])$", BALLS[b]["func"])
        t = pk[b]
        side, n, letter = m.group(1), int(m.group(2)), m.group(3)
        # Trellis: top PIOs are row 0 / column n; bottom row max / column n; left column 0 / row n; right column max / row n
        ok = t["pio"] == letter and ((side in "TB" and t["col"] == n) or (side in "LR" and t["row"] == n))
        if not ok:
            bad.append("%s: CSV %s, Trellis %s" % (b, BALLS[b]["func"], t))
    if bad:
        raise SystemExit("gen/fpga.py: the pinout CSV and Trellis disagree:\n  " + "\n  ".join(bad[:20]))
    return "Trellis iodb.json agrees on all %d user I/O balls" % len(io)


TRELLIS_NOTE = _trellis_check() if os.path.exists(CSV45) else "not re-checked (no CSV)"


def _no_25f():
    b25 = _load(CSV25)
    out = set()
    for b, d in BALLS.items():
        e = b25[b]
        if d["io"] and not re.match(r"P[LRTB]\d", e["func"]):
            out.add(b)
        elif d["io"] and (d["bank"] != e["bank"] or d["diff"][:4] != e["diff"][:4] or d["pclk"] != ("PCLK" in e["dual"])):
            raise SystemExit("gen/fpga.py: ball %s differs between the 45F and 25F beyond being unconnected" % b)
    return out


NO_25F = _no_25f() if os.path.exists(CSV25) else {"A15", "C9", "D10", "E10", "M5", "T16"}
assert NO_25F == {"A15", "C9", "D10", "E10", "M5", "T16"}, NO_25F


# ---- the signals ---------------------------------------------------------------------------------------------------
def _bus(prefix, n):
    return ["%s%d" % (prefix, i) for i in range(n)]


# Fixed by the silicon: the sysCONFIG pins the SPI flash must use (Master SPI, x4 after configuration), JTAG and the
# configuration controls (dedicated balls; the CSV's names), and the SerDes.
FIXED = {
    "FLASH_CS_N": "R2",        # PB15A, CSSPIN
    "FLASH_SCK": "U3",         # CCLK / MCLK, dedicated: user logic reaches it through USRMCLK
    "FLASH_IO0": "W2",         # PB11B, D0/MOSI
    "FLASH_IO1": "V2",         # PB11A, D1/MISO
    "FLASH_IO2": "Y2",         # PB9B, D2 (the flash's WP#)
    "FLASH_IO3": "W1",         # PB9A, D3 (the flash's HOLD#)
    "JTAG_TCK": "T5", "JTAG_TMS": "U5", "JTAG_TDI": "R5", "JTAG_TDO": "V4",
    "PROGRAMN": "W3", "INITN": "V3", "DONE": "Y3", "CFG0": "U4", "CFG1": "T4", "CFG2": "R4",
    # DCU0: the pod's two lanes (ch0 -> flip-flop A and RX mux U711; ch1 -> flip-flop B and U811) and its REFCLK
    "TX0_P": "W4", "TX0_N": "W5", "RX0_P": "Y5", "RX0_N": "Y6",
    "TX1_P": "W8", "TX1_N": "W9", "RX1_P": "Y7", "RX1_N": "Y8",
    "REFCLK_P": "Y11", "REFCLK_N": "Y12",
    # DCU1 ch0: TX the MMCX test port, RX the monitor sampler U1403; ch1 unused (TN-02038 3.8: RX to ground, TX open); its REFCLK from the LMK1D1204's OUT3
    "TX2_P": "W13", "TX2_N": "W14", "RX2_P": "Y14", "RX2_N": "Y15",
    "DCU1_CH1_TX_P": "W17", "DCU1_CH1_TX_N": "W18", "DCU1_CH1_RX_P": "Y16", "DCU1_CH1_RX_N": "Y17",
    "REFCLK1_P": "Y19", "REFCLK1_N": "W20",
}

# Signals that must be on a primary clock input; and differential inputs (true ball = _P, its pair = _N).
NEED_PCLK = {"CLK25", "ETH_RXC", "P2C_CLK_P", "REF_MON_P"}
NEED_GR = {"PPS_GPSDO", "PPS_F9P", "PPS_F9P_B"}            # general-routing clock balls: the time-tag inputs, onto low-skew routing
DIFF_IN = {"P2C_CLK_P": "P2C_CLK_N", "REF_MON_P": "REF_MON_N"}
PREF = {"CLK25": ["B11"], "ETH_RXC": ["J20"], "P2C_CLK_P": ["G2"], "PPS_F9P": ["J3"]}
# bank 6's later groups kept on the balls they had when the delay word left (2026-11-25), so the escape, the placement
# and the gateware's LPF do not move for them
PREF.update({'F9PA_SDA': ['K5'], 'F9PA_SCL': ['J1'], 'F9PB_SDA': ['J5'], 'F9PB_SCL': ['H1']})
# The zone-bound lines by direction (layout agent 3, 2026-11-26; the coordinator's pin re-plan, HANDOFF_ROUTING.md
# 9.2b, approved in advance): the pMCU bus, TX_EN, RX_SEL, GNSS_EN, MON_SEL, PPS_GPSDO and REF_MON all run south to the
# zone through the cold slot's centre bridge (x 30-50).  On bank 6 (W face rows G-L) each had to turn south across the
# face's westbound lines and the SW corner's configuration rows (about 20 of them in pieces in every escape variant).
# Bank 3's south-east corner (E face rows L-U), nearly unused and facing the same bridge, takes them instead: every
# bank is LVCMOS33 at +3V3, REF_MON keeps a true/complement PCLK pair (PCLKT3_1/PCLKC3_1, L20/M20: LVDS in), PPS_GPSDO a
# GR_PCLK ball (GR_PCLK3_1, L18).  build/fpga_pins_before_replan.json has the old balls.
PREF.update({'PMCU_BOOT0': ['P20'], 'WDT_KICK': ['V1']})      # rp13 (Layout agent 11 chose both, 2026-12-01)
PREF.update({'REF_MON_P': ['L20'], 'PPS_GPSDO': ['L18'],
             'GNSS_EN': ['R20'], 'RX_SEL': ['T20'], 'TX_EN': ['U20'],
             'PMCU_NRST': ['P19'], 'PMCU_SDA': ['T19'], 'PMCU_SCL': ['U19']})

# The SDRAM's balls in the order its pins meet a line from the north face (the routing agent, 2026-11-25; the
# coordinator approved a swap within banks 0 and 1): each bank keeps its own balls, I/O standard and signals; only which
# of its balls carries which SDRAM signal changes.  Its west column (DQ0-7, DQML, WE..BA1, A10, A0-A3, north to south)
# takes the face's west ends, its east column (A4-A12, CKE, CLK, DQMH, DQ8-15, south to north) the east ends, each in
# perimeter order (bank 0's control from the west: WE, CAS, RAS, CS, BA0, BA1, then CKE and CLK, which are east-column
# pins); the first plan's bus order had crossed them (A0-A3 at the face's east end, A8/A9 at its west, the data bytes
# in the middle; 17 SDRAM nets in pieces after the router's first pass).  build/sdram_swap.json has the old and new balls.
PREF.update({'SDRAM_A0': ['D13'], 'SDRAM_A1': ['A14'], 'SDRAM_A10': ['C13'], 'SDRAM_A11': ['B16'], 'SDRAM_A12': ['C16'], 'SDRAM_A2': ['C14'], 'SDRAM_A3': ['D14'], 'SDRAM_A4': ['E14'], 'SDRAM_A5': ['E15'], 'SDRAM_A6': ['B15'], 'SDRAM_A7': ['C15'], 'SDRAM_A8': ['D15'], 'SDRAM_A9': ['A16'], 'SDRAM_BA0': ['C7'], 'SDRAM_BA1': ['E6'], 'SDRAM_CAS_N': ['D6'], 'SDRAM_CKE': ['A7'], 'SDRAM_CLK': ['D7'], 'SDRAM_CS_N': ['B6'], 'SDRAM_DQ0': ['D11'], 'SDRAM_DQ1': ['E11'], 'SDRAM_DQ10': ['C17'], 'SDRAM_DQ11': ['A18'], 'SDRAM_DQ12': ['B18'], 'SDRAM_DQ13': ['A19'], 'SDRAM_DQ14': ['B19'], 'SDRAM_DQ15': ['B20'], 'SDRAM_DQ2': ['D12'], 'SDRAM_DQ3': ['A12'], 'SDRAM_DQ4': ['B12'], 'SDRAM_DQ5': ['C12'], 'SDRAM_DQ6': ['E13'], 'SDRAM_DQ7': ['A13'], 'SDRAM_DQ8': ['A17'], 'SDRAM_DQ9': ['B17'], 'SDRAM_DQMH': ['D16'], 'SDRAM_DQML': ['B13'], 'SDRAM_RAS_N': ['A6'], 'SDRAM_WE_N': ['C6']})

PLAN = [
    # bank 1, north right: the SDRAM's 16 data bits with their masks, and its 13 address bits
    ("SDRAM_DQ", 1, _bus("SDRAM_DQ", 16) + ["SDRAM_DQML", "SDRAM_DQMH"]),
    ("SDRAM_A", 1, _bus("SDRAM_A", 13)),
    # bank 0, north left: the SDRAM's control and clock (ODDRX1F: not bank 8, ECP5-2ADC-2DAC REVB 1), the 25 MHz
    # system clock, the user LEDs
    ("SDRAM_CTL", 0, ["SDRAM_BA0", "SDRAM_BA1", "SDRAM_CLK", "SDRAM_CKE", "SDRAM_CS_N", "SDRAM_RAS_N", "SDRAM_CAS_N", "SDRAM_WE_N"]),
    ("CLOCK", 0, ["CLK25"]),
    ("LEDS", 0, ["LED0", "LED1", "LED2", "LED3"]),
    # bank 2, east upper: RGMII (the receive clock on a PCLK), the PHY's management, the FT2232H's serial port
    ("ETH_RX", 2, ["ETH_RXC", "ETH_RX_CTL", "ETH_RXD0", "ETH_RXD1", "ETH_RXD2", "ETH_RXD3"]),
    ("ETH_TX", 2, ["ETH_TXC", "ETH_TX_CTL", "ETH_TXD0", "ETH_TXD1", "ETH_TXD2", "ETH_TXD3"]),
    ("ETH_MGMT", 2, ["ETH_MDC", "ETH_MDIO", "ETH_RST_N", "ETH_INT_N"]),
    ("UART", 2, ["UART_RX", "UART_TX", "FTDI_RTS_N", "FTDI_DTR_N"]),
    # bank 6, west lower (toward the pod's clock section and DCU0): the MC100EP196B's 10-bit word, latch and limits,
    # its FTUNE option, P2C_CLK (LVDS, a PCLK pair), both PPS inputs, the S lines and the pMCU's I2C and reset
    ("P2C", 6, ["P2C_CLK_P"]),
    ("PPS", 6, ["PPS_F9P"]),                     # F9P A's TIMEPULSE, bound for the cold slot's west bridge
    # bank 3, east lower (its south-east corner, toward the centre bridge): the zone-bound lines (2026-11-26, by
    # direction; see PREF above)
    ("REFMON", 3, ["REF_MON_P"]),                # the LTC6957-1's OUT2 (docs/TELEMETRY.md item 1): a PCLK pair
    ("PPS_Z", 3, ["PPS_GPSDO"]),
    # (MON_SEL, the monitor switch's V1, left the FPGA on 2026-11-27: U107's P16 drives it from the pMCU bus, the
    # coordinator's item 4, so it no longer crosses the cold slot.  ALERT_N went the same day: the FPGA polls the pMCU)
    # (the MC100EP196B's word, latch, limits and FTUNE had 14 balls here; since 2026-11-25 a TCA6416A beside it in the
    # zone drives them from the pMCU bus: the coordinator, to take the word off the cold slot's bridges)
    ("POD", 3, ["TX_EN", "RX_SEL", "GNSS_EN", "PMCU_SCL", "PMCU_SDA", "PMCU_NRST"]),
    # banks 3 and 7: spare balls to test pads (one each, probe or wire)
    ("POWER", 3, ["PWR_ST", "BUCK5_PG"]),        # the TPS2121's status; the LM76005's power good
    ("TELEM", 7, ["TRIG_OUT", "IMU_INT1", "IMU_INT2"]),   # TRIG OUT (item 8), the IMU's interrupts (item 7)
    # the microSD (item 11; native 4-bit SD at 50 MHz, a bank of its own away from bank 8) and the two UARTs (12, 13)
    ("SD", 7, ["SD_CLK", "SD_CMD", "SD_D0", "SD_D1", "SD_D2", "SD_D3", "SD_CD_N", "SD_PWR_EN"]),
    ("UARTS", 7, ["TELEM_RX", "TELEM_TX", "TELEM_CTS", "TELEM_RTS"]),
    # the eMMC (item 11; 8 data bits routed): bank 7 beside the microSD; F9P B's TIMEPULSE on a GR_PCLK ball there
    ("EMMC", 7, ["EMMC_CLK", "EMMC_CMD"] + ["EMMC_D%d" % k for k in range(8)] + ["EMMC_RST_N"]),
    ("PPS2", 7, ["PPS_F9P_B"]),
    ("F9P_READY", 7, ["F9PA_READY", "F9PB_READY"]),
    # the two F9Ps' I2C buses (item 12): bank 6, the side facing the RF block where J901 and J902 sit
    ("F9P_I2C", 6, ["F9PA_SDA", "F9PA_SCL", "F9PB_SDA", "F9PB_SCL"]),
    ("SPARE3", 3, ["SPARE3_0", "SPARE3_1"]),
    ("SPARE7", 7, ["SPARE7_0", "SPARE7_1"]),
    # netlist rp13 (2026-12-01; strategy review B8, recovery with nobody nearby), last so that no earlier ball moves:
    # PMCU_BOOT0 to the pMCU's PA14-BOOT0 through 1 k (P20, beside PMCU_NRST's P19: the pMCU's lines share one lane);
    # WDT_KICK to the configuration watchdog's WDI (V1: PB6B, a bank 8 ball, unused in master SPI, at the corner
    # where PROGRAMN and DONE are; a slow output, so the rule that keeps user logic off bank 8 does not bite)
    ("BOOT", 3, ["PMCU_BOOT0"]),
    ("WDT", 8, ["WDT_KICK"]),
]

DIRECTION = {}      # signal -> "in", "out", "inout", "diff_in"; for the LPF and the schematic's labels
for s in _bus("SDRAM_DQ", 16) + ["ETH_MDIO", "PMCU_SDA", "FLASH_IO0", "FLASH_IO1", "FLASH_IO2", "FLASH_IO3",
                                  "SD_CMD", "SD_D0", "SD_D1", "SD_D2", "SD_D3", "EMMC_CMD"] + ["EMMC_D%d" % k for k in range(8)] + \
          ["F9PA_SDA", "F9PA_SCL", "F9PB_SDA", "F9PB_SCL"]:
    DIRECTION[s] = "inout"
for s in ["CLK25", "ETH_RXC", "ETH_RX_CTL", "ETH_RXD0", "ETH_RXD1", "ETH_RXD2", "ETH_RXD3", "ETH_INT_N", "UART_RX",
          "FTDI_RTS_N", "FTDI_DTR_N", "PPS_GPSDO", "PPS_F9P", "PWR_ST", "BUCK5_PG", "IMU_INT1", "IMU_INT2", "SD_CD_N",
          "TELEM_RX", "TELEM_CTS", "PPS_F9P_B", "F9PA_READY", "F9PB_READY", "SPARE3_0", "SPARE3_1", "SPARE7_0", "SPARE7_1"]:
    DIRECTION[s] = "in"
DIRECTION["P2C_CLK_P"] = "diff_in"
DIRECTION["REF_MON_P"] = "diff_in"


def _order_key(bank):
    """Sort a bank's balls in the order a ribbon arriving from that side meets them: along the side, then inward."""
    if bank == 6:                       # west lower, facing the pod: from its south end up, outer first
        return lambda d: (-d["row"], d["col"])
    if bank == 7:                       # west upper: top to bottom, outer first
        return lambda d: (d["row"], d["col"])
    if bank in (2, 3):                  # east: top to bottom, outer first
        return lambda d: (d["row"], -d["col"])
    if bank in (0, 1):                  # north: left to right, outer first
        return lambda d: (d["col"], d["row"])
    return lambda d: (d["col"], -d["row"])


def assign():
    out = dict(FIXED)
    used = set(FIXED.values())
    pool = collections.defaultdict(list)
    for b, d in BALLS.items():
        if d["io"] and b not in used and b not in NO_25F and int(d["bank"]) != 8:
            pool[int(d["bank"])].append(d)
    for bank in pool:
        pool[bank].sort(key=_order_key(bank))
    by_ball = {d["ball"]: d for d in BALLS.values()}
    for name, bank, sigs in PLAN:
        for s in sigs:
            avail = [d for d in pool[bank] if d["ball"] not in used]
            if s in PREF:
                cands = [by_ball[b] for b in PREF[s] if b not in used]
            elif s in NEED_PCLK:
                cands = [d for d in avail if "PCLKT" in d["dual"] and "GR_" not in d["dual"]]
            elif s in NEED_GR:
                cands = [d for d in avail if "GR_PCLK" in d["dual"]]
            else:
                # keep the clock-capable balls for clocks, and the pair partner of a differential input free
                cands = [d for d in avail if not d["pclk"]] or avail
            if not cands:
                raise SystemExit("bank %d ran out of balls at %s (%s)" % (bank, s, name))
            d = cands[0]
            assert int(d["bank"]) == bank, (s, d["ball"], d["bank"])
            if s in NEED_PCLK:
                assert d["pclk"] and d["diff"].startswith("True_OF_"), "%s on %s: not a true PCLK ball" % (s, d["ball"])
            out[s] = d["ball"]
            used.add(d["ball"])
            if s in DIFF_IN:                                   # its complement: the pair named in the CSV
                partner = d["diff"].split("_OF_")[1]
                nb = next(x["ball"] for x in BALLS.values() if x["func"] == partner)
                assert nb not in used, (s, nb)
                out[DIFF_IN[s]] = nb
                used.add(nb)
    for s in DIFF_IN:
        assert BALLS[out[DIFF_IN[s]]]["diff"] == "Comp_OF_" + BALLS[out[s]]["func"], s
    return out


# ---- the SerDes and power balls, for the schematic and the audit ----------------------------------------------------
def balls_of(kind):
    return sorted((b for b, d in BALLS.items() if d["kind"] == kind), key=lambda b: (BALLS[b]["row"], BALLS[b]["col"]))


def by_func(prefix):
    return sorted((b for b, d in BALLS.items() if d["func"].startswith(prefix)), key=lambda b: (BALLS[b]["row"], BALLS[b]["col"]))


def summary(a):
    inv = collections.defaultdict(list)
    for s, b in a.items():
        inv[BALLS[b]["bank"]].append(s)
    lines = []
    for bank in sorted(inv, key=lambda k: (not k.isdigit(), k)):
        n_io = sum(1 for d in BALLS.values() if d["io"] and d["bank"] == bank)
        lines.append("bank %-3s %3d signals (of %d user I/O)" % (bank, len(inv[bank]), n_io))
    return "\n".join(lines)


def grid(a):
    inv = {b: s for s, b in a.items()}
    short = [("SDRAM", "M"), ("ETH", "E"), ("UART", "u"), ("FTDI", "u"), ("CLK25", "c"), ("LED", "l"), ("FLASH", "F"),
             ("JTAG", "J"), ("DLY", "d"), ("P2C", "p"), ("PPS", "s"), ("TX_EN", "S"), ("RX_SEL", "S"), ("GNSS_EN", "S"),
             ("ALERT", "S"), ("PMCU", "i"), ("SPARE", "x"), ("TX", "T"), ("RX", "R"), ("REFCLK", "K"), ("DCU1", "t")]
    out = ["     " + " ".join("%2d" % (c + 1) for c in range(20))]
    for r in range(20):
        cells = []
        for c in range(20):
            b = "%s%d" % (ROWS[r], c + 1)
            d = BALLS.get(b)
            if d is None:
                cells.append("  ")
            elif b in inv:
                cells.append(" " + next((v for k, v in short if inv[b].startswith(k)), "?"))
            else:
                cells.append({"io": " -", "gnd": " .", "nc": " n"}.get(d["kind"], " V" if d["kind"].startswith("vcc") else " x"))
        out.append("%2s   " % ROWS[r] + " ".join(cells))
    return "\n".join(out)


def main():
    a = assign()
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    doc = {"part": PART, "package": PACKAGE, "source": "datasheets/lattice/ECP5UM5G-45Pinout.csv; " + TRELLIS_NOTE,
           "also_fits": "LFE5UM5G-25F-8BG381C (DCU1 and balls %s unconnected; none used here)" % ", ".join(sorted(NO_25F)),
           "assign": dict(sorted(a.items())),
           "signals": {s: dict(ball=b, bank=BALLS[b]["bank"], pad=BALLS[b]["func"], dual=BALLS[b]["dual"],
                               diff=BALLS[b]["diff"], direction=DIRECTION.get(s, "out")) for s, b in sorted(a.items())},
           "balls": {b: {k: v for k, v in d.items()} for b, d in sorted(BALLS.items())}}
    json.dump(doc, open(OUT, "w"), indent=1, sort_keys=False)
    print(TRELLIS_NOTE)
    print(summary(a))
    print(grid(a))
    print("%d signals -> %s" % (len(a), os.path.relpath(OUT, ROOT)))
    return a


if __name__ == "__main__":
    main()
