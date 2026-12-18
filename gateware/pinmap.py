"""The pin plan the gateware is built against: the ONE place a ball is chosen.

PIN_FILE names a JSON file with the board generator's schema ({"part": ..., "assign": {NET: ball}}): the board's
build/fpga_pins.json.  platform.py takes every ball from here, and check() refuses a plan that breaks a rule the
gateware relies on.  A plan whose net names differ from NETS below
fails with the list of nets it lacks; rename them in NETS (the board's names win).
"""
import json, os, re

HERE = os.path.dirname(os.path.abspath(__file__))

PIN_FILE = "../build/fpga_pins.json"     # the board's plan (2026-11-26 02:02: the delay word on I2C, the SDRAM swap,
                                         # 11 balls from bank 6 to bank 3); pins_provisional.json is a copy of it

# LiteX resource signal -> board net.  Vectors are listed bit 0 first.
NETS = {
    "clk25":            "CLK25",
    "refclk_fab.p":     "P2C_CLK_P",             # LMK1D1204 OUT1 (the DCU refclk's twin), LVDS, a PCLK pair
    "refclk_fab.n":     "P2C_CLK_N",
    "user_led":         ["LED0", "LED1", "LED2", "LED3"],
    "serial.tx":        "UART_TX",               # FT2232H channel B
    "serial.rx":        "UART_RX",
    "sdram_clock":      "SDRAM_CLK",
    "sdram.a":          [f"SDRAM_A{i}" for i in range(13)],
    "sdram.dq":         [f"SDRAM_DQ{i}" for i in range(16)],
    "sdram.we_n":       "SDRAM_WE_N",
    "sdram.ras_n":      "SDRAM_RAS_N",
    "sdram.cas_n":      "SDRAM_CAS_N",
    "sdram.cs_n":       "SDRAM_CS_N",
    "sdram.cke":        "SDRAM_CKE",
    "sdram.ba":         ["SDRAM_BA0", "SDRAM_BA1"],
    "sdram.dm":         ["SDRAM_DQML", "SDRAM_DQMH"],
    "spiflash4x.cs_n":  "FLASH_CS_N",
    "spiflash4x.dq":    ["FLASH_IO0", "FLASH_IO1", "FLASH_IO2", "FLASH_IO3"],
    "eth_clocks.tx":    "ETH_TXC",
    "eth_clocks.rx":    "ETH_RXC",
    "eth.rst_n":        "ETH_RST_N",
    "eth.int_n":        "ETH_INT_N",
    "eth.mdio":         "ETH_MDIO",
    "eth.mdc":          "ETH_MDC",
    "eth.rx_ctl":       "ETH_RX_CTL",
    "eth.rx_data":      [f"ETH_RXD{i}" for i in range(4)],
    "eth.tx_ctl":       "ETH_TX_CTL",
    "eth.tx_data":      [f"ETH_TXD{i}" for i in range(4)],
    "i2c.scl":          "PMCU_SCL",              # the pod's STM32 pMCU (was the SYZYGY I2C)
    "i2c.sda":          "PMCU_SDA",
    "pod.pmcu_nrst":    "PMCU_NRST",             # open drain: the FPGA can reset the pMCU
    "pod.pmcu_boot0":   "PMCU_BOOT0",            # rp13: the pMCU's PA14-BOOT0 through 1 k, 10 k down (INTERFACES 7):
                                                 # high through a PMCU_NRST pulse starts its ROM bootloader (recover.c)
    "pod.pwr_st":       "PWR_ST",                # the TPS2121's ST: which source feeds +5V
    "pod.tx_en":        "TX_EN",                 # the pod's S lines (INTERFACES.md section 1)
    "pod.rx_sel":       "RX_SEL",
    "pod.gnss_en":      "GNSS_EN",
    # (ALERT_N left the FPGA on 2026-11-27, the coordinator's item 4 (A1): the firmware polls the pMCU's STATUS and
    # ALERT_LATCH over I2C instead, firmware/pmcu.c pod_alert_poll(); U18 and its pull-up are gone)
    "pps.gpsdo":        "PPS_GPSDO",             # the GPSDO's 1PPS, buffered
    "pps.f9p":          "PPS_F9P",               # the ZED-F9P's TIMEPULSE
    # (the MC100EP196B's word, DLY_*, left the FPGA on 2026-11-25: a TCA6416A at 0x20 on PMCU_SDA/SCL drives it)
    "tp":            ["SPARE3_0", "SPARE3_1"],   # spare balls on test pads: the pattern marker, PPS as sampled
    "wdt_kick":         "WDT_KICK",              # rp13: the MAX6369 U1004's WDI (10 k down); cores/wdt.py toggles it
                                                 # while the CPU kicks (docs/INTERFACES.md 6, 7).  Bank 8: see BANK8_OK
}

# Bank 8 holds the sysCONFIG pins; only the flash and these may use it.  WDT_KICK is on V1, PB6B, "D4/IO4" (the
# ECP5 data sheet's sysCONFIG pin table: "Parallel configuration I/O.  Open drain during configuration ... When not in
# configuration, it can be used as general purpose I/O"): the parallel modes' data bit, unused in master SPI with one
# quad flash, so it is a user I/O once DONE is high.  The MAX6369 runs only while DONE is high (rp15: SET2 = DONE AND
# WDT_EN), so whatever the ball does while the FPGA configures cannot reach it.
BANK8_OK = {"wdt_kick"}

# The SerDes pins are dedicated balls of the package (Lattice ECP5UM5G-45 pinout, CABGA381); not in the plan.
SERDES = {
    "serdes_refclk": {"p": "Y11", "n": "Y12"},                       # REFCLKP/N_D0
    "serdes_refclk1": {"p": "Y19", "n": "W20"},                      # REFCLKP/N_D1 <- LMK1D1204 OUT3 (45F only)
    "serdes_tx0":    {"p": "W4",  "n": "W5"},                        # HDTXP/N0_D0CH0 -> flip-flop A
    "serdes_rx0":    {"p": "Y5",  "n": "Y6"},                        # HDRXP/N0_D0CH0 <- RX mux U711
    "serdes_tx1":    {"p": "W8",  "n": "W9"},                        # HDTXP/N0_D0CH1 -> flip-flop B
    "serdes_rx1":    {"p": "Y7",  "n": "Y8"},                        # HDRXP/N0_D0CH1 <- RX mux U811
    "serdes_tx2":    {"p": "W13", "n": "W14"},                       # HDTXP/N0_D1CH0 -> U.FL test port (45F only)
    "serdes_rx2":    {"p": "Y14", "n": "Y15"},                       # HDRXP/N0_D1CH0 <- the monitor sampler (45F only)
}


def load(pin_file=None):
    fn = os.path.normpath(os.path.join(HERE, pin_file or PIN_FILE))
    d = json.load(open(fn))
    assign = d["assign"]
    missing = []
    out = {}
    for key, nets in NETS.items():
        if isinstance(nets, list):
            balls = [assign.get(n) for n in nets]
            missing += [n for n, b in zip(nets, balls) if b is None]
            out[key] = balls
        else:
            if nets not in assign:
                missing.append(nets)
            out[key] = assign.get(nets)
    if missing:
        raise SystemExit(f"{fn}: nets missing from the pin plan: {', '.join(missing)} "
                         "(rename them in gateware/pinmap.py NETS)")
    for key, net in OPTIONAL.items():
        if net in assign:
            out[key] = assign[net]
    used = set(assign.values())
    out["_provisional"] = {}
    for key, (net, ball) in OPTIONAL_TELEMETRY.items():
        if isinstance(net, list):
            if all(x in assign for x in net):
                out[key] = [assign[x] for x in net]
        elif net in assign:
            out[key] = assign[net]
        elif ball is not None and ball not in used:
            out[key] = ball
            out["_provisional"][net] = ball
    if ("ref_mon.p" in out) != ("ref_mon.n" in out):            # a pair or nothing
        out.pop("ref_mon.p", None), out.pop("ref_mon.n", None)
    out["_serdes_problems"] = check_serdes(assign)
    return fn, d.get("part"), out


def _csv():
    """Lattice's pinout CSV for the 45F, CABGA381: {ball: (function, bank, dual function, differential)}."""
    import csv
    for d in [os.path.join(HERE, "..", "datasheets", "lattice"), os.path.expanduser("~/OpticsPCBs/IcepiZeroADCDAC/datasheets")]:
        for name in ["ECP5UM5G-45Pinout.csv"]:
            fn = os.path.join(d, name)
            if os.path.exists(fn):
                rows = list(csv.reader(open(fn)))
                h = [i for i, r in enumerate(rows) if r and r[0] == "PAD"][0]
                ci = rows[h].index("CABGA381")
                return {r[ci]: (r[1], r[2], r[3], r[4]) for r in rows[h + 1:] if len(r) > ci and r[ci] not in ("-", "")}
    return None


OPTIONAL = {"user_btn": "BTN0"}             # used when the plan has them (the board has no user button)

# Prompt 40's additions (docs/TELEMETRY.md items 1, 8 and 10), used when the plan has them.  Until the board agent's
# plan names them, PROVISIONAL gives each a ball that is free in the plan (checked at load), so the gateware builds
# and times with them; the build report lists every provisional ball.  Each entry: resource key -> (the board's net
# name as expected, its provisional ball).  A different name from the board: change it here.
OPTIONAL_TELEMETRY = {
    # (the plan has all four now: these fallbacks are the board's own balls, 2026-11-26 02:02)
    "ref_mon.p":   ("REF_MON_P", "L20"),     # REF IN's bypass node, the GPSDO's 125 MHz, LVDS: PCLKT3_1 (bank 3)
    "ref_mon.n":   ("REF_MON_N", "M20"),     # its complement (PCLKC3_1)
    "trig_out":    ("TRIG_OUT",  "A2"),      # the MMCX buffer (33 ohm, 3.3 V), bank 7
    # (MON_SEL left the FPGA on 2026-11-27, the coordinator's item 4 (M1): it is U107's P16, the delay word's
    # TCA6416A, written by the firmware (firmware/delay.c mon_sel_write()); ball P20 is gone.  Not listed here, so no
    # provisional ball is ever given to it)
    "imu_int":     (["IMU_INT1", "IMU_INT2"], None),   # the LSM6DSO's interrupts (push-pull): timestamped
    "buck5_pg":    ("BUCK5_PG",  None),      # the drone's 5 V buck in regulation (low: on USB power)
    # Prompts 41-42 (RECORDER_PLAN.md): the microSD and the two UARTs, bank 7.  Held in a safe state until the
    # recorder is built: SD_PWR_EN low (card off), the SD lines Hi-Z, the UART TX lines idle high, RTS low.
    "sd.clk":      ("SD_CLK", None), "sd.cmd": ("SD_CMD", None),
    "sd.data":     (["SD_D0", "SD_D1", "SD_D2", "SD_D3"], None),
    "sd.cd_n":     ("SD_CD_N", None), "sd.pwr_en": ("SD_PWR_EN", None),
    "telem.rx":    ("TELEM_RX", None), "telem.tx": ("TELEM_TX", None),
    "telem.cts":   ("TELEM_CTS", None), "telem.rts": ("TELEM_RTS", None),
    # Prompt 43: the eMMC (8 bits routed, 4 used at first), the two F9Ps' I2C buses (TCA4307s) and the second TIMEPULSE
    "emmc.clk":    ("EMMC_CLK", None), "emmc.cmd": ("EMMC_CMD", None),
    "emmc.data":   ([f"EMMC_D{i}" for i in range(8)], None), "emmc.rst_n": ("EMMC_RST_N", None),
    "f9pa.sda":    ("F9PA_SDA", None), "f9pa.scl": ("F9PA_SCL", None), "f9pa.ready": ("F9PA_READY", None),
    "f9pb.sda":    ("F9PB_SDA", None), "f9pb.scl": ("F9PB_SCL", None), "f9pb.ready": ("F9PB_READY", None),
    "pps_f9p_b":   ("PPS_F9P_B", None),
}

# The board's names for the dedicated SerDes balls (build/fpga_pins.json), checked against SERDES above.
SERDES_NETS = {"serdes_refclk": ("REFCLK_P", "REFCLK_N"), "serdes_refclk1": ("REFCLK1_P", "REFCLK1_N"), "serdes_tx0": ("TX0_P", "TX0_N"),
               "serdes_rx0": ("RX0_P", "RX0_N"), "serdes_tx1": ("TX1_P", "TX1_N"), "serdes_rx1": ("RX1_P", "RX1_N"),
               "serdes_tx2": ("TX2_P", "TX2_N"), "serdes_rx2": ("RX2_P", "RX2_N")}


def check_serdes(assign):
    bad = []
    for res, (p, n) in SERDES_NETS.items():
        if p in assign and (assign[p], assign.get(n)) != (SERDES[res]["p"], SERDES[res]["n"]):
            bad.append(f"{res}: the plan puts {p}/{n} on {assign[p]}/{assign.get(n)}, the DCU's balls are "
                       f"{SERDES[res]['p']}/{SERDES[res]['n']}")
    return bad


def check(pins):
    """The rules the gateware relies on (a plan from the board must pass them too).  Returns a list of problems."""
    pads = _csv()
    if pads is None:
        return ["(no Lattice pinout CSV found: pin rules not checked)"]
    bad = list(pins.get("_serdes_problems", []))
    flat = {}
    for k, v in pins.items():
        if k.startswith("_"):
            continue
        for i, b in enumerate(v if isinstance(v, list) else [v]):
            flat[f"{k}[{i}]" if isinstance(v, list) else k] = b
    seen = {}
    for k, b in flat.items():
        if b in seen:
            bad.append(f"{b} used by both {seen[b]} and {k}")
        seen[b] = k
        if b not in pads:
            bad.append(f"{k}: {b} is not a CABGA381 ball")
            continue
        func, bank, dual, diff = pads[b]
        if not func.startswith(("PT", "PB", "PL", "PR")) and func != "CCLK":
            bad.append(f"{k}: {b} is {func}, not a user I/O")
        if bank == "8" and not k.startswith("spiflash") and k not in BANK8_OK:
            bad.append(f"{k}: {b} is in bank 8 (sysCONFIG); keep it for the flash")
    for k in ("clk25", "eth_clocks.rx", "refclk_fab.p", "ref_mon.p"):
        b = flat.get(k)
        if b in pads and "PCLK" not in pads[b][2] and "GPLL" not in pads[b][2]:
            bad.append(f"{k}: {b} ({pads[b][2]}) is not a PCLK/GPLL input")
    # the PPS inputs: sampled by IDDRX1F (data), but kept on clock-capable balls (GR_PCLK or PCLK), as the board
    # plans them, so a counter could take one as a clock (the coordinator, 2026-11-26)
    for k in ("pps.gpsdo", "pps.f9p", "pps_f9p_b"):
        b = flat.get(k)
        if b in pads and "PCLK" not in pads[b][2]:
            bad.append(f"{k}: {b} ({pads[b][2]}) is not a clock-capable (GR_PCLK/PCLK) ball")
    for res in ("refclk_fab", "ref_mon"):
        p, n = flat.get(res + ".p"), flat.get(res + ".n")
        if p in pads and n in pads:
            if pads[p][1] not in "2367":
                bad.append(f"{res}: bank {pads[p][1]} has no LVDS input (left/right banks 2, 3, 6, 7 only)")
            if pads[n][3] != "Comp_OF_" + pads[p][0]:
                bad.append(f"{res}: {n} is not the complement of {p}")
    only45 = {"A15", "C9", "D10", "E10", "M5", "T16"}       # user I/O on the 45F only (CABGA381)
    for k, b in flat.items():
        if b in only45:
            bad.append(f"{k}: {b} is an I/O on the 45F only; the board also takes the 25F")
    return bad
