#!/usr/bin/env python3
"""DroneChirp-ECP5: the LiteX SoC.

    . ./env.sh
    $PYTHON soc.py                         # LiteX + BIOS + csr.json/csr.h only (seconds)
    $PYTHON soc.py --build                 # + yosys / nextpnr-ecp5 / ecppack (see build.py for seeds and reports)
    $PYTHON soc.py --rate 3g75 --device 25F --build

The SoC (PLAN.md section 4):
  * VexRiscv "lite" (rv32im, instruction cache) at 62.5 MHz from the 25 MHz oscillator; BIOS in block RAM, which
    levels the SDRAM clock and boots the firmware from the SPI flash into the SDRAM;
  * the W9825G6KH (32 MB SDR SDRAM, LiteDRAM GENSDRPHY, CL 2), its clock a phase-stepped PLL output
    (litex_reuse.py, from the ECP5-2ADC-2DAC tutorial);
  * LiteEth on the RTL8211F (RGMII, the tutorial's preamble fix): a hardware UDP/IP core with Etherbone and the
    CPU's own MAC, sharing the PHY ("hybrid"); both MAC and IP addresses set at run time from the flash config;
  * LiteSPI on the W25Q128JV (bitstream, firmware, a pMCU image, config, patterns, and the block-protected golden
    region: FLASH below), quad read, with a master for writes and the status registers;
  * WDT_KICK's kicker for the configuration watchdog (cores/wdt.py) and PMCU_BOOT0 (cores/podio.py);
  * a bit-banged I2C master to the pod's STM32 pMCU (0x31) and the delay word's TCA6416A (U107, 0x20: the
    MC100EP196B's word and MON_SEL are I2C writes, firmware/delay.c); the pod's S lines (TX_EN, RX_SEL, GNSS_EN;
    ALERT_N went on 2026-11-27: the firmware polls the pMCU's ALERT_LATCH);
  * both DCU0 channels raw (dcu_raw.py) with the 125 MHz datapath (cores/).
Global clocks: sys, sys_ps (SDRAM clock), eth_ref (RGMII TX), eth_rx (RGMII RXC), dp_full (250 MHz), dp (125 MHz):
6 of the 8 that CLAUDE_PCB.md section 33 allows.
"""
import argparse, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
# The owner's rule: leave at least 16 of the 32 cores free.  LiteX runs make -j<cpu_count>; pin this process and
# everything it starts to 16 CPUs (and say so to anything that asks).
if hasattr(os, "sched_setaffinity") and os.cpu_count() and os.cpu_count() > 16:
    os.sched_setaffinity(0, set(sorted(os.sched_getaffinity(0))[:16]))
    os.cpu_count = lambda: 16

from migen import *
from litex.gen import LiteXModule
from litex.build.io import DDROutput
from litex.soc.cores.clock import ECP5PLL
from migen import ClockDomain
from migen.genlib.cdc import MultiReg
from migen.genlib.resetsync import AsyncResetSynchronizer
from litex.soc.interconnect.csr import CSRStorage
from litex.soc.cores.bitbang import I2CMaster
from litex.soc.integration.soc_core import SoCCore
from litex.soc.integration.soc import SoCRegion
from litex.soc.integration.builder import Builder
from litex.soc.interconnect.csr import CSRStorage, CSRStatus, CSRField
from migen.fhdl.specials import TSTriple

import dc_platform as board
from dcu_raw import DCURawDual
from cores.datapath import DatapathCSR
from cores.capture import Capture
from cores.podio import PodIO
from cores.clkmon import ClockMeters
from cores.trigout import TrigOut
from cores.memgate import MemGate
from litex_reuse import rgmii_phy_class, ecp5_pll_phase_stepper

SYS_CLK_FREQ = 62.5e6
RATES = {                      # name: (DCU refclk Hz, line rate b/s, where the DCU's refclk comes from)
    "5g":    (312.5e6, 5.0e9, "pins"),     # the board's plan (PLAN.md 3.1): LMX2572 RFoutB = 5000/16, x16, EXTREF0
    "3g75":  (234.375e6, 3.75e9, "pins"),  # the fallback: the LMX2572's CHDIV16 of 3.75 GHz, x16 (coordinator,
                                           # 2026-11-25: 20 is not a CHDIV ratio, so not 187.5 MHz x20)
    "5gpll": (250e6, 5.0e9, "fabric"),     # 5 Gb/s in liteiclink's recorded configuration (ECPIX-5, commit 939f4ad):
                                           # 250 MHz x20 from an ECP5 PLL, here fed by P2C_CLK (312.5 MHz x 4/5).  No
                                           # board change; costs the fabric PLL's jitter (TN-02206 8.3) and a PLL
}
PATTERN_DEPTH = {"45F": 10240, "25F": 4096}     # 40-bit words a lane: 409,559 / 163,759 bits
CAPTURE_FIFO = {"45F": 2048, "25F": 1024}       # 40-bit words a lane
FLASH = {                                       # SPI flash map (16 MB, W25Q128JV; README section 1, docs/RECOVERY.md)
    "bitstream": 0x000000,                      # the working bitstream (2 MB; the firmware never writes below 0x200000)
    "firmware":  0x200000,                      # the working firmware's boot image (.fbi, the BIOS's), 768 kB
    "pmcu":      0x2C0000,                      # a pMCU image for recover.c: a 256-byte header, then up to 126 kB
    "config":    0x2F0000,                      # the config record (its own 64 kB block)
    "patterns":  0x300000,                      # 176 pattern slots of 64 kB, to 0xDFFFFF
    # The golden region, the top 2 MB: block-protected in the flash itself (SR1 BP2:0 = 100, TB = SEC = 0, CMP = 0:
    # E00000h-FFFFFFh; the firmware sets it at boot, firmware/flashmap.c), and refused by the firmware's own guard.
    # Written over JTAG only (openFPGALoader --unprotect-flash), at a release (docs/RECOVERY.md).
    "golden":    0xE00000,                      # the golden bitstream (1.5 MB; the 45F's is at most 9.74 Mb)
    "golden_firmware": 0xF80000,                # the golden image's firmware (its BIOS boots from here), 256 kB
    "golden_pmcu":     0xFC0000,                # a known-good pMCU image, as at "pmcu" (128 kB)
    "jump":      0xFFFF00,                      # the ECP5's jump block, 256 bytes (TN-02039 6.1.3; Trellis ecpmulti)
}
SDRAM_CAPTURE = 0x01000000                     # capture buffers: the SDRAM's upper 16 MB
UART_BAUD = 3_000_000                          # FT2232H channel B (as the tutorial's SoC)
BIOS = {                                        # ROM size and BIOS console: 42 KB with the "lite" console, 26 KB
    "45F": (0xC000, "lite"),                    # without one (2026-11-25 build); the 25F's block RAM is short
    "25F": (0x8000, "disable"),
}


class CRG(LiteXModule):
    def __init__(self, platform, sys_clk_freq, sdram_phase=180):
        """self.rst: a reset of the whole SoC, asked for by software (LiteX's ctrl_reset).  It never touches the PLL: the
        boot ROM is a block RAM read on `sys` that only a new load of the bitstream can write, so `sys` must not stutter.
        First `shut` rises, for the memories on the DCU's clock (cores/memgate.py): the reset takes that clock down.  64
        clocks later comes the reset, 64 clocks long, straight from a flip-flop on `sys`."""
        self.rst = Signal()
        self.shut = Signal()
        self.cd_sys = ClockDomain()
        self.cd_sys_ps = ClockDomain()
        self.cd_eth_ref = ClockDomain()
        self.pll = pll = ECP5PLL()
        if platform.has_button:                                              # 0 = pressed: reset everything
            self.comb += pll.reset.eq(~platform.request("user_btn"))         # (the board has none)
        pll.register_clkin(platform.request("clk25"), 25e6)
        pll.create_clkout(self.cd_sys, sys_clk_freq, with_reset=False)
        pll.create_clkout(self.cd_sys_ps, sys_clk_freq, phase=sdram_phase, with_reset=False)
        pll.create_clkout(self.cd_eth_ref, 125e6, with_reset=False)
        self.specials += DDROutput(1, 0, platform.request("sdram_clock"), ClockSignal("sys_ps"))
        self.cd_por = ClockDomain()                                          # its reset: the PLL has no lock
        self.comb += self.cd_por.clk.eq(self.cd_sys.clk)
        self.specials += AsyncResetSynchronizer(self.cd_por, ~pll.locked)
        n = Signal(7, reset_less=True)                                       # these outlive the reset they make
        now, rst = Signal(reset_less=True), Signal(reset=1, reset_less=True)
        self.sync += [If(n != 0, n.eq(n + 1)).Elif(self.rst, n.eq(1)), self.shut.eq(n != 0), now.eq(n[6]),
                      rst.eq(now | self.cd_por.rst)]
        self.comb += self.cd_sys.rst.eq(rst)


class Board(LiteXModule):
    """LEDs, test points, the build's identity and the frequency meters."""
    def __init__(self, platform, soc, dcu, dp):
        leds = Cat(*[platform.request("user_led", i) for i in range(4)])
        hb = Signal(26)
        self.sync += hb.eq(hb + 1)
        self.comb += leds.eq(Cat(hb[-1], dcu.init.tx_ready, soc.podio._status.fields.tx_en_pin,
                                 dp.dp.lanes[0].player.running | dp.dp.lanes[1].player.running))
        tp0, tp1 = platform.request("tp", 0), platform.request("tp", 1)
        m, lvl = Signal(), Signal()
        self.sync.dp += [m.eq(dp.dp.marker), lvl.eq(dp.dp.timebase.edges[0].level)]
        self.comb += [tp0.eq(m), tp1.eq(lvl)]


class DroneChirpSoC(SoCCore):
    def __init__(self, device="45F", rate="5g", rx_clock="tx", pin_file=None, with_etherbone=True,
                 with_capture=True, with_refclk_meter=True, sdram_phase=180, t_lock=2**20, with_ddc=None,
                 rx_taps=0, with_monitor=None, with_correlator=False, meters=None, golden=False):
        platform = board.Platform(device, pin_file=pin_file)
        refclk_freq, linerate, refclk_src = RATES[rate]
        if refclk_src == "fabric":
            with_refclk_meter = False             # P2C_CLK feeds the PLL instead
        SoCCore.__init__(self, platform, SYS_CLK_FREQ,
            cpu_type             = "vexriscv",
            cpu_variant          = "lite",
            ident                = f"DroneChirp-ECP5 {device} {rate} gateware{' (GOLDEN)' if golden else ''}",
            integrated_rom_size  = BIOS[device][0],
            integrated_sram_size = 0x2000,
            uart_name            = "serial",
            uart_baudrate        = UART_BAUD,
            uart_fifo_depth      = 64,
            timer_uptime         = True,
        )
        self.platform_device = device
        self.rate = rate
        self.crg = CRG(platform, SYS_CLK_FREQ, sdram_phase)

        # SDRAM, with the BIOS's clock-phase leveling (the PLL's output 1, CLKOS)
        from litedram.modules import W9825G6KH6
        from litedram.phy import GENSDRPHY
        self.sdrphy = GENSDRPHY(platform.request("sdram"), SYS_CLK_FREQ)
        self.add_sdram("sdram", phy=self.sdrphy, module=W9825G6KH6(SYS_CLK_FREQ, "1:1"), l2_cache_size=2048)
        self.sdram_clk_phase = ecp5_pll_phase_stepper(self.crg.pll, clkout=1)

        # SPI flash: quad reads (memory-mapped), a master for erase/program (liblitespi)
        from litespi.modules import W25Q128JV
        from litespi.opcodes import SpiNorFlashOpCodes as Codes
        self.add_spi_flash(mode="4x", module=W25Q128JV(Codes.READ_1_1_4), rate="1:1", with_master=True)
        # No status-register write at boot.  The W25Q128JV module names no quad-enable method, so liblitespi's BIOS
        # would send its generic one at every boot: 06h, then 01h 43h 07h, which the JV takes as SR1 = 43h and SR2 =
        # 07h (its data sheet 8.2.5, Figure 9b): BP2:0 = 000 (the golden region unprotected), SEC = 1, and SRL = 1
        # (the status register locked until power-off, so the firmware could not protect it again), a non-volatile
        # write at every boot.  The board's W25Q128JVSIQ has QE = 1 from the factory ("IQ": its data sheet 7.1.4), so
        # the quad reads need nothing; the firmware reports QE and sets the block protection (firmware/flashmap.c).
        self.constants.pop("SPIFLASH_MODULE_QUAD_CAPABLE", None)
        boot = FLASH["golden_firmware" if golden else "firmware"]
        self.add_constant("FLASH_BOOT_ADDRESS", self.bus.regions["spiflash"].origin + boot)
        for k, v in FLASH.items():
            self.add_constant(f"FLASH_{k.upper()}_OFFSET", v)
        self.add_constant("FLASH_GOLDEN_SIZE", 0x1000000 - FLASH["golden"])
        if golden:
            self.add_constant("GOLDEN_IMAGE")

        # Ethernet: the tutorial's RGMII PHY; Etherbone (hardware UDP/IP) and the CPU's MAC on it
        self.ethphy = rgmii_phy_class()(
            clock_pads = platform.request("eth_clocks"),
            pads       = platform.request("eth"),
            tx_delay   = 0,                       # both RGMII delays are in the PHY (docs/INTERFACES.md 5:
            rx_delay   = (rx_taps + 0.5) * 25e-12 if rx_taps else 0,   # straps up): no FPGA delay by default
            tx_clk     = self.crg.cd_eth_ref.clk,
        )
        if with_etherbone:
            self.add_etherbone_hybrid()
        else:
            self.add_ethernet(phy=self.ethphy, data_width=32)

        # The pod's I2C: the pMCU (0x31) and the delay word's TCA6416A (U107, 0x20; firmware/delay.c), then the S lines
        self.i2c0 = I2CMaster(platform.request("i2c"), default_dev=True)
        self.add_constant("I2C_FREQ_HZ", 100_000)

        # SerDes: DCU0 ch0 -> flip-flop A, ch1 -> flip-flop B; RX ch0/ch1 <- the RX muxes
        refclk = Signal()
        if refclk_src == "pins":
            rc = platform.request("serdes_refclk")
            self.specials.extref0 = Instance("EXTREFB", i_REFCLKP=rc.p, i_REFCLKN=rc.n, o_REFCLKO=refclk,
                p_REFCK_PWDNB="0b1", p_REFCK_RTERM="0b1", p_REFCK_DCBIAS_EN="0b1")
            # AC-coupled on the board: 100 ohm and the internal DC bias on (docs/INTERFACES.md 6; TN-02077 6, Fig. 6.3)
            self.extref0.attr.add(("LOC", "EXTREF0"))
        else:
            # the DCU's refclk from the fabric (TN-02206 8.3, 8.4.2): an EHXPLLL on P2C_CLK, the LMK1D1204's OUT1
            rf = platform.request("refclk_fab")
            platform.add_period_constraint(rf, 1e9 / 312.5e6)
            self.cd_dcuref = ClockDomain("dcuref", reset_less=True)
            self.refpll = rp = ECP5PLL()
            rp.register_clkin(rf, 312.5e6)
            rp.create_clkout(self.cd_dcuref, refclk_freq, margin=0)
            self.comb += refclk.eq(self.cd_dcuref.clk)
        self.dcu = dcu = DCURawDual(platform, refclk, refclk_freq, linerate,
            [platform.request("serdes_tx0"), platform.request("serdes_tx1")],
            [platform.request("serdes_rx0"), platform.request("serdes_rx1")], dual=0, rx_clock=rx_clock,
            t_lock=t_lock)
        dcu.add_csr()
        self.add_constant("LINERATE_MBPS", int(linerate / 1e6))
        self.add_constant("REFCLK_KHZ", int(refclk_freq / 1e3))

        # TX_EN only while the DCU's TX is ready AND a lane plays data (docs/INTERFACES.md 6: "TX_EN low until the
        # pattern player runs"), unless forced
        self.podio = PodIO(platform.request("pod"), dcu.init.tx_ready, active=None)

        # WDT_KICK (ball V1): the configuration watchdog's kicker, toggling only while the firmware renews its lease
        # (cores/wdt.py; docs/INTERFACES.md 6, 7).  In every bitstream: one without it reloads every 20-60 s once the
        # pMCU arms the MAX6369
        from cores.wdt import WdtKicker, cycles as wdt_cycles, KICK_KEY, STOP_KEY
        self.wdt = WdtKicker(platform.request("wdt_kick"), **wdt_cycles(SYS_CLK_FREQ))
        self.add_constant("WDT_KICK_KEY", KICK_KEY)
        self.add_constant("WDT_STOP_KEY", STOP_KEY)

        # The datapath (125 MHz): players, PPS/timebase, lag checkers
        depth = PATTERN_DEPTH[device]
        self.datapath = dpc = DatapathCSR(depth, platform.request("pps"), self.podio.tx_en_req,
                                          tx_invert=(board.SERDES_INVERT["tx0"], board.SERDES_INVERT["tx1"]))
        self.add_constant("PATTERN_DEPTH", depth)
        self.comb += self.podio.active_dp.eq(dpc.dp.active)
        for ch in range(2):
            # tx_pins: the lane's TX with the board's P/N swap undone (rp8: both TX pairs, dc_platform.SERDES_INVERT)
            self.comb += [dcu.tx_data[ch].eq(dpc.dp.lanes[ch].tx_pins), dpc.dp.lanes[ch].rx_in.eq(dcu.rx_data[ch])]

        # The block RAMs read on the DCU's clock: shut around every reset of it (cores/memgate.py; README section 20)
        self.memgate = gate = MemGate("dp", copies=3)
        self.comb += [gate.open.eq(dcu.init.mem_open), gate.kill.eq(dcu.init.mem_kill),
                      If(self.crg.shut, dcu.init.mem_shut.eq(1)),
                      *[dpc.dp.lanes[ch].player.mem_en.eq(gate.en[ch]) for ch in range(2)]]

        # RX capture into the SDRAM, one crossbar port per lane
        if with_capture:
            ports = [self.sdram.crossbar.get_port(mode="write", data_width=16) for _ in range(2)]
            tb = dpc.dp.timebase
            self.capture = cap = Capture(ports, tb.count, [e.edge for e in tb.edges], CAPTURE_FIFO[device])
            for ch in range(2):
                self.comb += cap.rx[ch].eq(dpc.dp.lanes[ch].rx)
            self.add_constant("CAPTURE_FIFO_WORDS", CAPTURE_FIFO[device])
            self.add_constant("SDRAM_CAPTURE_OFFSET", SDRAM_CAPTURE)
            # The GNSS DDC (cores/ddc.py): one L1-group channel a lane, into the capture path (source 1)
            if with_ddc if with_ddc is not None else device == "45F":
                from cores.ddc import DDCs
                # the 45F: one DDC, switchable between the lanes, until the recorder's four channels replace it
                self.ddcs = DDCs([dpc.dp.lanes[ch].rx for ch in range(2)], linerate,
                                 channels=1 if device == "45F" else 2)
                self.comb += self.ddcs.mem_en.eq(gate.en[2])
                for ch in range(2):
                    self.comb += [cap.lanes[ch].alt_valid.eq(self.ddcs.valid[ch]),
                                  cap.lanes[ch].alt_data.eq(self.ddcs.data[ch])]
                self.add_constant("WITH_DDC")
                self.add_constant("DDC_CHANNELS", self.ddcs.channels)

        # DCU1 and the in-flight monitor (docs/TELEMETRY.md item 10; the 45F only: the 25F has one DCU).
        # DCU1 ch0 RX <- the fifth sampler (5 Gb/s, one bit); ch0 TX -> the test port (idle unless a lane is
        # mirrored); its refclk is LMK1D1204 OUT3 on REFCLKP/N_D1 (or the fabric PLL's, like DCU0's).
        lanes = dpc.dp.lanes
        with_monitor = (device == "45F") if with_monitor is None else with_monitor
        mon_stream = Signal(40)
        if with_monitor:
            refclk1 = refclk
            if refclk_src == "pins":
                rc1 = platform.request("serdes_refclk1")
                refclk1 = Signal()
                self.specials.extref1 = Instance("EXTREFB", i_REFCLKP=rc1.p, i_REFCLKN=rc1.n, o_REFCLKO=refclk1,
                    p_REFCK_PWDNB="0b1", p_REFCK_RTERM="0b1", p_REFCK_DCBIAS_EN="0b1")
                self.extref1.attr.add(("LOC", "EXTREF1"))
            self.dcu1 = dcu1 = DCURawDual(platform, refclk1, refclk_freq, linerate,
                [platform.request("serdes_tx2"), None], [platform.request("serdes_rx2"), None], dual=1,
                t_lock=t_lock, channels=(0,), clock_master=False)
            dcu1.add_csr(tx_idle_reset=0b01)
            self.dcu1_tx = LiteXModule()
            self.dcu1_tx.source = CSRStorage(2, name="source", description="DCU1 ch0 TX (the test port): "
                                             "0 zeros, 1 lane 0's TX word, 2 lane 1's (clear tx_idle to drive it).")
            tsel = Signal(2)
            self.specials += MultiReg(self.dcu1_tx.source.storage, tsel, "dp")
            self.sync.dp += dcu1.tx_data[0].eq(Mux(tsel == 1, lanes[0].tx, Mux(tsel == 2, lanes[1].tx, 0)))
            from cores.monitor import SamplerInput    # the board swaps RX2's pair (rp8): negated here, for every user
            self.mon_input = SamplerInput(dcu1.rx_data[0], board.SERDES_INVERT["rx2"])
            self.comb += mon_stream.eq(self.mon_input.stream)
            if with_capture:                        # the snapshots: capture lane 1 takes DCU1's stream (RECORDER_PLAN 1)
                self.comb += self.capture.mon_rx.eq(mon_stream)
                self.add_constant("WITH_MON_SNAPSHOT")
            # The monitor's RF switch (the PE42540 U1402's V1: low = RF1 = channel A's tap, high = RF2 = channel B's;
            # 10 k down) is U107's P16 since 2026-11-27 (the coordinator's item 4, M1; ball P20 is gone), which the
            # firmware writes over I2C (firmware/delay.c mon_sel_write()).  The CSR below, or the correlator's
            # control[20], only records the channel asked for (0 A, 1 B) for the firmware and the host.  (The pad
            # used to be driven inverted, so CSR 0 selected channel B: fixed with the move.)
            if with_correlator:                     # the in-fabric correlator (cores/monitor.py): a larger device's
                from cores.monitor import Monitor
                self.monitor = Monitor([mon_stream, lanes[0].rx, lanes[1].rx, lanes[0].tx, lanes[1].tx],
                                       [lanes[0].player.period, lanes[1].player.period], linerate)
                self.comb += self.monitor.core.ddc.mem_en.eq(gate.en[2])
                self.add_constant("WITH_MONITOR")
            else:
                self.mon_ctl = LiteXModule()
                self.mon_ctl.sel = CSRStorage(1, name="sel", description="The monitor's RF switch as asked for: 0 "
                                              "channel A's post-filter tap, 1 channel B's (the firmware drives "
                                              "U107 P16 to match; no pad).")

        # Frequency meters (cores/clkmon.py): every clock the FPGA sees, over 1 s of sys (CLK25) and between PPS
        # edges.  Names and their order are the firmware's (hw.h CLK_*); a missing clock is left out.
        tb = dpc.dp.timebase
        # "eight": every meter but the DCUs' three recovered clocks, each of which costs a global network: with them the
        # chip has ten, and an ECP5 with nine was dead on the bench (build.py MAX_GLOBALS; 2026-12-24).  "all" has them.
        meter_set = meters if meters is not None else ("light" if device == "25F" else "eight")
        meters = [("clk25", "sys", None, 25e6), ("dp", "gray", "dp", linerate / 40)]
        def local_clock(clk, period_ns):
            c = Signal()
            c.attr.add("noglobal")                 # a counter's clock only: keep it off the global network
            self.comb += c.eq(clk)
            platform.add_period_constraint(clk, period_ns)
            return c
        if refclk_src == "pins" and with_refclk_meter:
            rf = platform.request("refclk_fab")
            meters.append(("p2c", "pre", (local_clock(rf, 1e9 / refclk_freq), "pre_p2c"), refclk_freq))
        elif refclk_src == "fabric":
            meters.append(("p2c", "pre", (self.cd_dcuref.clk, "pre_p2c"), refclk_freq))   # the PLL's output
        if "ref_mon.p" in platform.pins:
            self.cd_refmon = ClockDomain("refmon", reset_less=True)
            rm = platform.request("ref_mon")
            self.comb += self.cd_refmon.clk.eq(rm)
            platform.add_period_constraint(rm, 1e9 / 125e6)    # the drone's LBE-1421 at 125 MHz (2026-12-01)
            meters.append(("ref_mon", "gray", "refmon", 125e6))  # (a lab 10 MHz: firmware/clocks.c picks the nominal)
        # The DCU's recovered clocks (FF_RX_PCLK) reach the fabric only through the global network: a local route
        # from the DCU fails in nextpnr's router, and with four loads nextpnr does not promote them by itself.  So
        # each goes through an explicit DCCA (a global buffer) to its 4-bit prescaler.
        def dcu_clock(clk, period_ns):
            platform.add_period_constraint(clk, period_ns)
            g = Signal()
            self.specials += Instance("DCCA", i_CLKI=clk, i_CE=1, o_CLKO=g)
            return g
        if meter_set == "all":
            for ch in range(2):
                meters.append((f"rx{ch}", "pre", (dcu_clock(dcu.rxoutclk[ch], 1e9 / (linerate / 20)), f"pre_rx{ch}"),
                               linerate / 20))
            if with_monitor:
                meters.append(("mon_rx", "pre", (dcu_clock(self.dcu1.rxoutclk[0], 1e9 / (linerate / 20)), "pre_mon"),
                               linerate / 20))
        meters.append(("eth_rx", "gray", "eth_rx", 125e6))
        if meter_set == "light":                   # the 25F, at its LUT limit (101 % with all eight, 98 % with
            meters = [m for m in meters if m[0] in ("clk25", "dp")]   # four): CLK25 and dp only
        self.clkmon = ClockMeters(meters, [e.edge for e in tb.edges], SYS_CLK_FREQ)
        for name, m in self.clkmon.meta.items():
            self.add_constant(f"CLKMON_{name.upper()}_INDEX", m["index"])
            self.add_constant(f"CLKMON_{name.upper()}_SCALE", m["scale"])
            self.add_constant(f"CLKMON_{name.upper()}_NOMINAL", m["nominal"])

        # The IMU's interrupts (timestamped on the PPS timebase) and BUCK5_PG (the coordinator, 2026-11-25)
        from cores.boardin import BoardInputs
        lean = meter_set == "light"                # the 25F: no IMU stamps (BUCK5_PG only), no TRIG OUT
        self.boardin = BoardInputs(platform.request("imu_int") if "imu_int" in platform.pins and not lean else None,
                                   platform.request("buck5_pg") if "buck5_pg" in platform.pins else None, tb.count)

        # The recorder's pins (RECORDER_PLAN.md), held safe until it is built: the card off (SD_PWR_EN low) and its
        # lines Hi-Z (no pulls: they must not feed an unpowered card); the UARTs' TX idle high, TELEM RTS low.
        if "sdcard" in [r[0] for r in platform.constraint_manager.available]:
            sd = platform.request("sdcard")
            self.comb += sd.pwr_en.eq(0)
            for sig in (sd.clk, sd.cmd, sd.data):
                t = TSTriple(len(sig))
                self.specials += t.get_tristate(sig)
                self.comb += t.oe.eq(0)
            self.recpins = LiteXModule()
            self.recpins.status = CSRStatus(8, name="status", description="[0] SD card present (SD_CD_N low), "
                                            "[2] TELEM RX level, [3] TELEM CTS level, [4] F9P A's TCA4307 READY "
                                            "(that F9P powered), [5] F9P B's, [6] PPS_F9P_B level.")
            lv = Signal(4)
            self.specials += MultiReg(Cat(~sd.cd_n, Signal(3)), lv)
            self.comb += self.recpins.status.status[0].eq(lv[0])
        avail = [r[0] for r in platform.constraint_manager.available]
        if "emmc" in avail:                         # the eMMC: CLK low, CMD and DAT Hi-Z, RST_N released (47 k up)
            em = platform.request("emmc")
            self.comb += em.clk.eq(0)
            for sig in (em.cmd, em.data, em.rst_n):
                t = TSTriple(len(sig))
                self.specials += t.get_tristate(sig)
                self.comb += t.oe.eq(0)
        for i in range(2):                          # the F9Ps' I2C buses released (open drain, idle high)
            if ("f9p_i2c", i) in [(r[0], r[1]) for r in platform.constraint_manager.available]:
                b = platform.request("f9p_i2c", i)
                for sig in (b.sda, b.scl):
                    t = TSTriple(1)
                    self.specials += t.get_tristate(sig)
                    self.comb += t.oe.eq(0)
                if hasattr(self, "recpins"):
                    r = Signal()
                    self.specials += MultiReg(b.ready, r)
                    self.comb += self.recpins.status.status[4 + i].eq(r)
        if "pps_f9p_b" in avail and hasattr(self, "recpins"):
            r = Signal()
            self.specials += MultiReg(platform.request("pps_f9p_b"), r)
            self.comb += self.recpins.status.status[6].eq(r)
        for name in ("f9p_serial", "telem_serial"):
            if name in [r[0] for r in platform.constraint_manager.available]:
                u = platform.request(name)
                self.comb += u.tx.eq(1)
                if hasattr(u, "rts"):
                    self.comb += u.rts.eq(0)
                if hasattr(self, "recpins"):
                    rx = Signal()
                    self.specials += MultiReg(u.rx, rx)
                    self.comb += self.recpins.status.status[1 if name == "f9p_serial" else 2].eq(rx)
                    if hasattr(u, "cts"):
                        c = Signal()
                        self.specials += MultiReg(u.cts, c)
                        self.comb += self.recpins.status.status[3].eq(c)

        # TRIG OUT (docs/TELEMETRY.md item 8)
        self.trig = TrigOut(platform.request("trig_out") if "trig_out" in platform.pins and not lean else None,
                            tb.startctl.start, [lanes[0].player.period, lanes[1].player.period],
                            [e.edge for e in tb.edges], self.monitor.accumulating if with_correlator and with_monitor else None)
        if "trig_out" in platform.pins and not lean:
            self.add_constant("WITH_TRIG_OUT")

        self.board = Board(platform, self, dcu, dpc)
        for net, ball in platform.provisional_nets.items():
            self.add_constant(f"PROVISIONAL_{net}", ball)
        self.add_constant("SYS_CLK_FREQ_HZ", int(SYS_CLK_FREQ))

    def add_etherbone_hybrid(self, eb_port=1234):
        """LiteX's add_etherbone(with_ethmac=True), with the hardware core's MAC and IP addresses in CSRs (the
        firmware sets them from the flash config) instead of build-time constants."""
        from liteeth.core import LiteEthUDPIPCore
        from liteeth.frontend.etherbone import LiteEthEtherbone
        self.eb_addr = LiteXModule()
        self.eb_addr.mac = CSRStorage(48, reset=0x0200_00DC_E501, name="mac")
        self.eb_addr.ip = CSRStorage(32, reset=(192 << 24) | (168 << 16) | (1 << 8) | 51, name="ip")
        ethcore = LiteEthUDPIPCore(phy=self.ethphy, mac_address=self.eb_addr.mac.storage,
            ip_address=self.eb_addr.ip.storage, clk_freq=self.clk_freq, arp_entries=4, dw=32,
            with_ip_broadcast=True, with_sys_datapath=True, interface="hybrid",
            endianness=self.cpu.endianness)
        self.ethcore_etherbone = ethcore
        self.etherbone = etherbone = LiteEthEtherbone(ethcore.udp, eb_port, buffer_depth=16, cd="sys")
        self.bus.add_master(name="etherbone", master=etherbone.wishbone.bus)
        self.add_ethernet_timing_constraints(self.ethphy)
        ethcore.autocsr_exclude = {"mac"}
        self.ethmac = ethmac = ethcore.mac
        rx_size = ethmac.rx_slots.constant * ethmac.slot_size.constant
        tx_size = ethmac.tx_slots.constant * ethmac.slot_size.constant
        self.bus.add_region("ethmac", SoCRegion(origin=self.mem_map.get("ethmac", None),
                                                size=rx_size + tx_size, linker=True, cached=False))
        base = self.bus.regions["ethmac"].origin
        self.bus.add_slave(name="ethmac_rx", slave=ethmac.bus_rx,
                           region=SoCRegion(origin=base, size=rx_size, mode="r", linker=False, cached=False))
        self.bus.add_slave(name="ethmac_tx", slave=ethmac.bus_tx,
                           region=SoCRegion(origin=base + rx_size, size=tx_size, linker=False, cached=False))
        if self.irq.enabled:
            self.irq.add("ethmac", use_loc_if_exists=True)
        self.add_constant("ETH_PHY_NO_RESET")
        self.add_constant("ETHERBONE_UDP_PORT", eb_port)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--device", default="45F", choices=list(board.DEVICES))
    p.add_argument("--rate", default="5g", choices=list(RATES))
    p.add_argument("--rx-clock", default="tx", choices=["tx", "recovered"])
    p.add_argument("--pins", default=None, help="pin plan JSON (default: pinmap.PIN_FILE)")
    p.add_argument("--build", action="store_true")
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--no-capture", action="store_true")
    p.add_argument("--out", default=None)
    p.add_argument("--golden", action="store_true", help="the golden image: its BIOS boots the firmware at "
                   "FLASH golden_firmware (docs/RECOVERY.md; not built or tested yet)")
    a = p.parse_args()
    soc = DroneChirpSoC(a.device, a.rate, a.rx_clock, a.pins, with_capture=not a.no_capture, golden=a.golden)
    if soc.platform.pin_problems:
        print("PIN PLAN PROBLEMS:\n  " + "\n  ".join(soc.platform.pin_problems))
        if not all(x.startswith("(") for x in soc.platform.pin_problems):
            sys.exit(1)
    out = a.out or os.path.join(HERE, "build", f"soc_{a.device}_{a.rate}")
    builder = Builder(soc, output_dir=out, csr_json=os.path.join(out, "csr.json"),
                      csr_csv=os.path.join(out, "csr.csv"), bios_lto=True, bios_console=BIOS[a.device][1])
    builder.build(build_name="dronechirp", run=a.build, seed=a.seed)


if __name__ == "__main__":
    main()
