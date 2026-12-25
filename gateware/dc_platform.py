"""LiteX platform for DroneChirp-ECP5: LFE5UM5G-45F-8BG381C (or the -25F in the same footprint).

Every ball comes from pinmap.py (one pin plan file); this file only says what each signal is electrically.
"""
from litex.build.generic_platform import Pins, Subsignal, IOStandard, Misc
from litex.build.lattice import LatticeECP5Platform
from litex.build.openfpgaloader import OpenFPGALoader

import pinmap

DEVICES = {
    "45F": "LFE5UM5G-45F-8BG381C",
    "25F": "LFE5UM5G-25F-8BG381C",
}

# The board's pair twists on the SerDes lanes (the netlist rp8, 2026-11-26; the layout agent's pair-twist check):
# P and N swapped at these DC blocks.  The gateware inverts the data at the DCU's own boundary, so every core
# (players, lag checkers, the monitor, the test-port mirror) works in true polarity, and the user's per-lane
# txpol/rxpol bits keep their meaning (0 = the flip-flops see the pattern as written).
SERDES_INVERT = {
    "tx0": 1,      # DCU0 CH0 TX -> flip-flop A: swapped at C201/C202 (datapath.py Lane.tx_pins)
    "tx1": 1,      # DCU0 CH1 TX -> flip-flop B: swapped at C301/C302
    "rx0": 0, "rx1": 0,
    "tx2": 0,      # DCU1 CH0 TX -> the test port
    "rx2": 1,      # DCU1 CH0 RX <- the monitor sampler: swapped after C1423/C1424 (monitor.py SamplerInput)
}
# Inverted too, with nothing to do in logic: CLK_SM, the monitor sampler's 5 GHz clock, at C1421/C1422 (a static
# 100 ps, half a period: README section 10), and REF_MON (an edge counter).


def _p(x):
    return Pins(" ".join(x) if isinstance(x, list) else x)


def io_list(pins, device="45F"):
    P = pins
    io = [
        ("clk25",   0, _p(P["clk25"]), IOStandard("LVCMOS33"), Misc("CLAMP=ON")),
        # The fabric's copy of the DCU reference clock (LMK1D1204 OUT1): a frequency/presence check only.
        # LVDS: declared on the true pad only; the complement ball (P["refclk_fab.n"]) is implied (TN-02032).  The
        # board terminates it (2 x 49.9 ohm at 1.1 V: docs/INTERFACES.md section 2), so no DIFFRESISTOR here.
        ("refclk_fab", 0, _p(P["refclk_fab.p"]), IOStandard("LVDS")),
        *[("user_led", i, _p(b), IOStandard("LVCMOS33"), Misc("DRIVE=4")) for i, b in enumerate(P["user_led"])],
        ("serial", 0, Subsignal("tx", _p(P["serial.tx"])), Subsignal("rx", _p(P["serial.rx"]), Misc("PULLMODE=UP")),
            IOStandard("LVCMOS33")),
        # W9825G6KH-6, 32 MB SDR SDRAM (as ECP5-2ADC-2DAC: slow edges on unterminated lines)
        ("sdram_clock", 0, _p(P["sdram_clock"]), IOStandard("LVCMOS33"), Misc("SLEWRATE=FAST")),
        ("sdram", 0,
            Subsignal("a",     _p(P["sdram.a"])),
            Subsignal("dq",    _p(P["sdram.dq"]), Misc("CLAMP=ON")),     # banks 0, 1 and 8 have no clamp to VCCIO unless asked
            Subsignal("we_n",  _p(P["sdram.we_n"])),
            Subsignal("ras_n", _p(P["sdram.ras_n"])),
            Subsignal("cas_n", _p(P["sdram.cas_n"])),
            Subsignal("cs_n",  _p(P["sdram.cs_n"])),
            Subsignal("cke",   _p(P["sdram.cke"])),
            Subsignal("ba",    _p(P["sdram.ba"])),
            Subsignal("dm",    _p(P["sdram.dm"])),
            IOStandard("LVCMOS33"), Misc("SLEWRATE=SLOW")),
        # W25Q128JV on the sysCONFIG pins; its clock is CCLK, driven through USRMCLK
        ("spiflash4x", 0, Subsignal("cs_n", _p(P["spiflash4x.cs_n"])), Subsignal("dq", _p(P["spiflash4x.dq"]), Misc("CLAMP=ON")),
            IOStandard("LVCMOS33")),
        # RTL8211F-CG, RGMII at 3.3 V (TX delay strapped on in the PHY, as ECP5-2ADC-2DAC)
        ("eth_clocks", 0, Subsignal("tx", _p(P["eth_clocks.tx"])), Subsignal("rx", _p(P["eth_clocks.rx"])),
            IOStandard("LVCMOS33")),
        ("eth", 0,
            Subsignal("rst_n",   _p(P["eth.rst_n"])),
            Subsignal("int_n",   _p(P["eth.int_n"])),
            Subsignal("mdio",    _p(P["eth.mdio"])),
            Subsignal("mdc",     _p(P["eth.mdc"])),
            Subsignal("rx_ctl",  _p(P["eth.rx_ctl"])),
            Subsignal("rx_data", _p(P["eth.rx_data"])),
            Subsignal("tx_ctl",  _p(P["eth.tx_ctl"])),
            Subsignal("tx_data", _p(P["eth.tx_data"])),
            IOStandard("LVCMOS33")),
        # The pMCU's I2C (the board has pull-ups; the FPGA's are kept off so an unconfigured FPGA adds nothing)
        ("i2c", 0, Subsignal("scl", _p(P["i2c.scl"])), Subsignal("sda", _p(P["i2c.sda"])), IOStandard("LVCMOS33")),
        # The pod's S lines.  TX_EN, RX_SEL and GNSS_EN have pull-downs on the board.  (ALERT_N is gone since
        # 2026-11-27: the firmware polls the pMCU's STATUS and ALERT_LATCH over I2C, firmware/pmcu.c.)
        ("pod", 0,
            Subsignal("tx_en",   _p(P["pod.tx_en"]),   Misc("PULLMODE=DOWN")),
            Subsignal("rx_sel",  _p(P["pod.rx_sel"]),  Misc("PULLMODE=DOWN")),
            Subsignal("gnss_en", _p(P["pod.gnss_en"]), Misc("PULLMODE=DOWN")),
            Subsignal("pmcu_nrst", _p(P["pod.pmcu_nrst"]), Misc("PULLMODE=NONE"), Misc("OPENDRAIN=ON")),   # INTERFACES 6
            # PA14-BOOT0 through R444 (1 k), R445 (10 k) down: low except to start the pMCU's ROM bootloader (INTERFACES 7)
            Subsignal("pmcu_boot0", _p(P["pod.pmcu_boot0"]), Misc("DRIVE=4"), Misc("SLEWRATE=SLOW")),
            Subsignal("pwr_st", _p(P["pod.pwr_st"])),
            IOStandard("LVCMOS33")),
        ("pps", 0, Subsignal("gpsdo", _p(P["pps.gpsdo"])), Subsignal("f9p", _p(P["pps.f9p"])),
            IOStandard("LVCMOS33"), Misc("PULLMODE=DOWN")),
        # (The MC100EP196B's word is no longer on FPGA balls: a TCA6416A, U107, at 0x20 on the pMCU's I2C above
        # drives D0-D9, LEN, SETMIN, SETMAX and FTUNE; the firmware writes it, firmware/delay.c.)
        *[("tp", i, _p(b), IOStandard("LVCMOS33")) for i, b in enumerate(P["tp"])],
        # The MAX6369 U1004's WDI (10 k down; bank 8, D4/IO4: a user I/O once configured, pinmap.BANK8_OK).  Toggled
        # by cores/wdt.py while the CPU is alive; the watchdog runs only while DONE and the pMCU's WDT_EN are high
        ("wdt_kick", 0, _p(P["wdt_kick"]), IOStandard("LVCMOS33"), Misc("DRIVE=4"), Misc("SLEWRATE=SLOW")),
    ]
    if "user_btn" in P:
        io.append(("user_btn", 0, _p(P["user_btn"]), IOStandard("LVCMOS33"), Misc("PULLMODE=UP")))
    if "ref_mon.p" in P:      # the GPSDO's reference (125 MHz in flight), AC-coupled into LVDS (docs/TELEMETRY.md 1)
        # As P2C_CLK: the board is expected to terminate and bias it; if it does not, add Misc("DIFFRESISTOR=100") here
        io.append(("ref_mon", 0, _p(P["ref_mon.p"]), IOStandard("LVDS")))
    if "trig_out" in P:       # TRIG OUT: a 3.3 V buffer, 33 ohm, to the MMCX
        io.append(("trig_out", 0, _p(P["trig_out"]), IOStandard("LVCMOS33"), Misc("DRIVE=8")))
    if "imu_int" in P:        # the LSM6DSO's INT1/INT2 (push-pull)
        io.append(("imu_int", 0, _p(P["imu_int"]), IOStandard("LVCMOS33")))
    if "buck5_pg" in P:       # the LM76005 buck's power good, through a 56 k / 100 k divider: high = in regulation
        io.append(("buck5_pg", 0, _p(P["buck5_pg"]), IOStandard("LVCMOS33")))
    if all(k in P for k in ("sd.clk", "sd.cmd", "sd.data", "sd.cd_n", "sd.pwr_en")):
        # the microSD (RECORDER_PLAN.md 3): 33 ohm on CLK, 22 ohm on CMD/D at the FPGA, 47 k pull-ups on the card's
        # switched supply, so no FPGA pull (it would feed an unpowered card); 8 mA FAST for the 50 MHz bus
        io.append(("sdcard", 0, Subsignal("clk", _p(P["sd.clk"])), Subsignal("cmd", _p(P["sd.cmd"])),
                   Subsignal("data", _p(P["sd.data"])), Subsignal("cd_n", _p(P["sd.cd_n"])),
                   Subsignal("pwr_en", _p(P["sd.pwr_en"])),
                   IOStandard("LVCMOS33"), Misc("PULLMODE=NONE"), Misc("DRIVE=8"), Misc("SLEWRATE=FAST")))
    if all(k in P for k in ("emmc.clk", "emmc.cmd", "emmc.data", "emmc.rst_n")):
        # the eMMC: 33 ohm on CLK, 22 ohm on the others at the FPGA; RST_N pulled up (47 k) on the board
        io.append(("emmc", 0, Subsignal("clk", _p(P["emmc.clk"])), Subsignal("cmd", _p(P["emmc.cmd"])),
                   Subsignal("data", _p(P["emmc.data"])), Subsignal("rst_n", _p(P["emmc.rst_n"])),
                   IOStandard("LVCMOS33"), Misc("PULLMODE=NONE"), Misc("DRIVE=8"), Misc("SLEWRATE=FAST")))
    for i, ab in enumerate("ab"):
        keys = (f"f9p{ab}.sda", f"f9p{ab}.scl", f"f9p{ab}.ready")
        if all(k in P for k in keys):       # open drain, 2.2 k pull-ups on the board (the TCA4307's FPGA side)
            io.append(("f9p_i2c", i, Subsignal("sda", _p(P[keys[0]])), Subsignal("scl", _p(P[keys[1]])),
                       Subsignal("ready", _p(P[keys[2]])), IOStandard("LVCMOS33"), Misc("PULLMODE=NONE")))
    if "pps_f9p_b" in P:      # the second F9P's TIMEPULSE (GR_PCLK7_1)
        io.append(("pps_f9p_b", 0, _p(P["pps_f9p_b"]), IOStandard("LVCMOS33"), Misc("PULLMODE=DOWN")))
    for name, keys in (("f9p_serial", ("f9p.tx", "f9p.rx")), ("telem_serial", ("telem.tx", "telem.rx"))):
        if all(k in P for k in keys):
            sub = [Subsignal("tx", _p(P[keys[0]])), Subsignal("rx", _p(P[keys[1]]))]
            if name == "telem_serial" and "telem.cts" in P and "telem.rts" in P:
                sub += [Subsignal("cts", _p(P["telem.cts"])), Subsignal("rts", _p(P["telem.rts"]))]
            io.append((name, 0, *sub, IOStandard("LVCMOS33")))
    # (MON_SEL, the monitor's SPDT switch, is no FPGA ball since 2026-11-27: U107's P16, written by the firmware)
    # SerDes: dedicated balls; no I/O standard (the DCU owns the pads).
    for name, pp in pinmap.SERDES.items():
        if name in ("serdes_tx2", "serdes_rx2", "serdes_refclk1") and device == "25F":
            continue
        io.append((name, 0, Subsignal("p", Pins(pp["p"])), Subsignal("n", Pins(pp["n"]))))
    return io


class Platform(LatticeECP5Platform):
    default_clk_name   = "clk25"
    default_clk_period = 1e9 / 25e6

    def __init__(self, device="45F", pin_file=None, toolchain="trellis", **kwargs):
        self.pin_path, self.pin_part, pins = pinmap.load(pin_file)
        self.pin_problems = pinmap.check(pins)
        self.has_button = "user_btn" in pins
        self.provisional_nets = dict(pins.get("_provisional", {}))
        self.pins = pins
        self.device_name = device
        LatticeECP5Platform.__init__(self, DEVICES[device], io_list(pins, device), toolchain=toolchain, **kwargs)

    def create_programmer(self):
        return OpenFPGALoader(cable="ft2232")

    def do_finalize(self, fragment):
        LatticeECP5Platform.do_finalize(self, fragment)
        self.add_period_constraint(self.lookup_request("clk25", loose=True), 1e9 / 25e6)
        self.add_period_constraint(self.lookup_request("eth_clocks:rx", loose=True), 1e9 / 125e6)
