"""The pod's S lines and frequency meters (all sys domain).

PodIO (DroneChirp-TXR INTERFACES.md section 1, gateware/README.md "S lines"):
  * TX_EN: CONTROL[0] requests it; the pin goes high only while the DCU's TX is ready (PLL locked, TX out of
    reset) and a lane plays data (a pattern running, or a PRBS or fixed word: docs/INTERFACES.md 6, "TX_EN low until
    the pattern player runs"), unless CONTROL[1] overrides that.  The same request gates the players in the fabric (datapath.py), so
    TX_EN acts in both places (INTERFACES.md 3.4: the flip-flops' R-bar is TX_EN AND the pMCU's FF_EN).
  * RX_SEL: 0 = loopback (the flip-flops' 20 ohm taps), 1 = GNSS samplers.  GNSS_EN: the LNAs.  All three are low
    after configuration (and the board pulls them down while the FPGA is unconfigured).
  * PMCU_NRST (open drain) and PMCU_BOOT0 (ball P20, rp13): CONTROL[4] holds the pMCU in reset, CONTROL[5] drives
    BOOT0 high; the firmware sequences them to start the pMCU's ROM bootloader (firmware/recover.c, INTERFACES.md 7).
  * ALERT_N is gone (2026-11-27, the coordinator's item 4, A1: its ball U18 and pull-up were deleted).  The firmware
    polls the pMCU's STATUS and ALERT_LATCH over I2C at 10 Hz and keeps the alert flag, sticky flag and count itself
    (firmware/pmcu.c pod_alert_poll).  STATUS's bits [1], [2] and [31:16] and CONTROL[8] read 0 here; the other
    fields kept their offsets, so the CSR map did not move.

The MC100EP196B delay word is not here any more: since 2026-11-25 a TCA6416A (U107, 0x20 on the pMCU's I2C) drives
it, and the firmware writes it (firmware/delay.c; docs/INTERFACES.md 2).  Its 14 FPGA balls are free.
"""
from migen import *
from migen.genlib.cdc import MultiReg
from migen.fhdl.specials import Tristate
from litex.gen import LiteXModule
from litex.soc.interconnect.csr import CSRStorage, CSRStatus, CSRField, CSR


class PodIO(LiteXModule):
    def __init__(self, pads, tx_ready, active=None):
        self._control = CSRStorage(fields=[
            CSRField("tx_en", size=1, description="TX_EN request (the pin and the fabric gate)."),
            CSRField("tx_en_force", size=1, offset=1, description="Drive TX_EN without the interlock (DCU ready, a lane playing)."),
            CSRField("rx_sel", size=1, offset=2, description="0 loopback taps, 1 GNSS samplers."),
            CSRField("gnss_en", size=1, offset=3, description="GNSS LNAs on."),
            CSRField("pmcu_reset", size=1, offset=4, description="Hold PMCU_NRST low (open drain): the pMCU in reset."),
            CSRField("pmcu_boot0", size=1, offset=5, description="Drive PMCU_BOOT0 high (ball P20, rp13): held through "
                     "a PMCU_NRST pulse and 10 ms after it, the pMCU starts its ROM bootloader (firmware/recover.c)."),
        ])
        self._status = CSRStatus(fields=[
            CSRField("tx_en_pin", size=1),
            CSRField("pwr_st", size=1, offset=3, description="The TPS2121's ST: which source feeds +5V."),
        ])
        self.tx_en_req = self._control.fields.tx_en
        pin = Signal()
        self.active_dp = Signal()                 # dp: a lane plays data (datapath.py Datapath.active)
        active = Signal()
        self.specials += MultiReg(self.active_dp, active)
        if hasattr(pads, "pmcu_nrst"):
            self.specials += Tristate(pads.pmcu_nrst, 0, self._control.fields.pmcu_reset)
        if hasattr(pads, "pmcu_boot0"):             # push-pull; low (and 10 k down on the board) unless asked
            self.comb += pads.pmcu_boot0.eq(self._control.fields.pmcu_boot0)
        if hasattr(pads, "pwr_st"):
            pst = Signal()
            self.specials += MultiReg(pads.pwr_st, pst)
            self.comb += self._status.fields.pwr_st.eq(pst)
        self.comb += [
            pin.eq(self._control.fields.tx_en & ((tx_ready & active) | self._control.fields.tx_en_force)),
            pads.tx_en.eq(pin),
            pads.rx_sel.eq(self._control.fields.rx_sel),
            pads.gnss_en.eq(self._control.fields.gnss_en),
            self._status.fields.tx_en_pin.eq(pin),
        ]


class FreqMeter(LiteXModule):
    """Counts edges of `clk` (a clock domain name) over a gate of `gate` sys cycles: value = cycles per gate."""
    def __init__(self, cd, gate, width=32, name=None):
        self.value = CSRStatus(width, name=name, description=f"{cd} cycles in {gate} sys cycles.")
        cnt = Signal(width)
        gray = Signal(width)
        sync = getattr(self.sync, cd)
        sync += cnt.eq(cnt + 1)
        # gray code across the domains
        self.comb += gray.eq(cnt ^ (cnt >> 1))
        g_s = Signal(width)
        self.specials += MultiReg(gray, g_s)
        binv = [Signal() for _ in range(width)]
        for i in range(width - 1, -1, -1):
            self.comb += binv[i].eq(g_s[i] ^ (binv[i + 1] if i + 1 < width else 0))
        now = Signal(width)
        self.comb += now.eq(Cat(*binv))
        last = Signal(width)
        timer = Signal(32)
        self.sync += [
            timer.eq(timer + 1),
            If(timer == gate - 1, timer.eq(0), self.value.status.eq(now - last), last.eq(now)),
        ]


class PrescaledFreqMeter(LiteXModule):
    """A clock too fast or too local for a domain of its own (the fabric refclk, (* noglobal *)): a 4-bit counter
    on it, its MSB counted in sys.  value = clk cycles / 16 per gate."""
    def __init__(self, clk, gate, name=None):
        self.value = CSRStatus(32, name=name, description=f"(clock / 16) edges in {gate} sys cycles.")
        self.cd_pre = ClockDomain("refclk_pre", reset_less=True)
        self.comb += self.cd_pre.clk.eq(clk)
        c = Signal(4)
        self.sync.refclk_pre += c.eq(c + 1)
        msb = Signal()
        self.specials += MultiReg(c[3], msb)
        msb_d = Signal()
        n = Signal(32)
        timer = Signal(32)
        self.sync += [
            msb_d.eq(msb),
            timer.eq(timer + 1),
            If(timer == gate - 1, timer.eq(0), self.value.status.eq(n + (msb & ~msb_d)), n.eq(0)
            ).Else(If(msb & ~msb_d, n.eq(n + 1))),
        ]
