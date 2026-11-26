"""Two pieces reused unchanged from the ECP5-2ADC-2DAC tutorial's working LiteX SoC
(~/mudd/133electronics/ecp5-2adc-2dac-tutorial/src/linux/ecp5_linux.py, run on board A 2026-11-16):

  rgmii_phy_class()          LiteEth's ECP5 RGMII PHY with the received preamble taken off byte by byte: the fix
                             for board A's lost frames with a 32-bit MAC datapath (its README, "The receive fix")
  ecp5_pll_phase_stepper()   CSR control of an ECP5 PLL output's dynamic phase shift, with the CSRs the BIOS's SDR
                             clock-phase leveling uses (sdram_clk_phase): the SDRAM clock is centred at every boot

Copied, not imported, because that tree is not this project's and ~/tmp may go; the code is as it was there.
"""

def rgmii_phy_class():
    """LiteEth's ECP5 RGMII PHY, with the received frames' preamble taken off byte by byte, at 8 bits on the PHY's
    clock, before the MAC widens them to 32 bits.

    Why: with the MAC's datapath at 32 bits (add_ethernet(data_width=32)), LiteEth checks the preamble a 32-bit word
    at a time and passes a frame only if one word is exactly 55 55 55 D5, i.e. only if the preamble and SFD came to
    4, 8 or 12 bytes.  A gigabit PHY may deliver the preamble a byte shorter or longer from frame to frame (the PCS
    starts a frame on an even code-group), and those frames were dropped: on board A (2026-11-16, 21:19) the MAC's
    preamble error count rose by 11 over three BIOS pings, one of which got its reply, and its CRC error count stayed
    0.  LiteEth's 8-bit checker, used here, looks for the D5 alone, as the tutorial's own receivers do.  The MAC's
    32-bit checker becomes a pass-through, which still feeds the MAC's preamble error count (CSR
    ethmac_rx_datapath_preamble_errors) with this checker's errors."""
    from migen import Signal, ClockDomainsRenamer
    from migen.genlib.cdc import PulseSynchronizer
    from litex.gen import LiteXModule
    from litex.soc.interconnect import stream
    from liteeth.common import eth_phy_description
    from liteeth.mac import preamble
    from liteeth.phy import LiteEthECP5PHYRGMII

    byte_checker = getattr(preamble, "_byte_checker", preamble.LiteEthMACPreambleChecker)
    preamble._byte_checker = byte_checker
    shared = {}

    class WordPassThrough(LiteXModule):            # stands in for the MAC's 32-bit LiteEthMACPreambleChecker
        def __init__(self, dw):
            self.sink   = stream.Endpoint(eth_phy_description(dw))
            self.source = stream.Endpoint(eth_phy_description(dw))
            self.error  = shared.get("error", Signal())     # the byte checker's errors, in sys
            self.comb  += self.sink.connect(self.source)

    preamble.LiteEthMACPreambleChecker = WordPassThrough

    class PHY(LiteEthECP5PHYRGMII):
        def __init__(self, *args, **kwargs):
            LiteEthECP5PHYRGMII.__init__(self, *args, **kwargs)
            self.rx_preamble = ClockDomainsRenamer("eth_rx")(byte_checker(8))
            self.comb += self.rx.source.connect(self.rx_preamble.sink)
            self.source = self.rx_preamble.source
            self.rx_preamble_ps = PulseSynchronizer("eth_rx", "sys")
            self.comb += self.rx_preamble_ps.i.eq(self.rx_preamble.error)
            shared["error"] = self.rx_preamble_ps.o

    return PHY


def ecp5_pll_phase_stepper(pll, clkout):
    """CSR control of an ECP5 PLL output's dynamic phase shift, with the CSRs of LiteX's IntelPLLPhaseStepper
    (dir, step, busy, position, steps), which the BIOS's SDR clock-phase leveling uses when they are named
    sdram_clk_phase.  EHXPLLL (Lattice TN1263): PHASESEL picks the output (0 CLKOS, 1 CLKOS2, 2 CLKOS3, 3 CLKOP),
    PHASEDIR 0 delays it, 1 advances it, and each falling edge of PHASESTEP (held high 5 ns or more) moves it by an
    eighth of a VCO period.  The leveling steps one way only, so it centres the window whichever way a step goes."""
    from migen import Signal, If, Mux
    from migen.genlib.fsm import FSM, NextState, NextValue
    from litex.gen import LiteXModule
    from litex.soc.interconnect.csr import CSR, CSRStatus, CSRStorage

    class ECP5PLLPhaseStepper(LiteXModule):
        def __init__(self):
            pll.expose_dpa()
            self.dir      = CSRStorage(1, reset=1, description="Step direction (1: later, 0: earlier).")
            self.step     = CSR()
            self.busy     = CSRStatus(description="A step is in progress.")
            self.position = CSRStatus(16, description="Signed steps from the build-time phase.")
            self.steps    = CSRStatus(16, description="Steps per period of the output.")

            step     = Signal()
            count    = Signal(8)
            position = Signal((16, True))
            self.comb += [
                pll.phase_sel.eq({0: 3, 1: 0, 2: 1, 3: 2}[clkout]),
                pll.phase_dir.eq(~self.dir.storage),
                pll.phase_load.eq(0),
                pll.phase_step.eq(step),
            ]
            self.fsm = fsm = FSM(reset_state="IDLE")
            fsm.act("IDLE",
                NextValue(count, 0),
                If(self.step.re, NextState("HIGH"))
            )
            fsm.act("HIGH",                         # PHASESTEP high for 8 clocks (160 ns at 50 MHz)...
                NextValue(count, count + 1),
                If(count == 7, NextValue(count, 0), NextState("SETTLE"))
            )
            fsm.act("SETTLE",                       # ...then low: the falling edge steps; 64 clocks to settle
                NextValue(count, count + 1),
                If(count == 63,
                    NextValue(position, position + Mux(self.dir.storage, 1, -1)),
                    NextState("IDLE"))
            )
            self.sync += step.eq(fsm.ongoing("HIGH"))       # registered: no glitch can make an extra edge
            self.comb += [
                self.busy.status.eq(~fsm.ongoing("IDLE") | step),
                self.position.status.eq(position),
            ]

        def do_finalize(self):
            config = pll.compute_config()
            self.comb += self.steps.status.eq(round(8 * config["vco"] / config[f"clko{clkout}_freq"]))

    return ECP5PLLPhaseStepper()
