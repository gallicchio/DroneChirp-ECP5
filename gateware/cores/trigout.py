"""TRIG OUT (docs/TELEMETRY.md item 8): a register-selected source on the MMCX, driven from a dp-domain register so
its edges keep a fixed relation to the pattern's words (8 ns grid, plus the pad's fixed delay).

Sources (`source`):
  0 level      the `level` bit (a manual level)
  1 start      the players' start pulse, delayed by the player's latency: the dp cycle of a start's first word
  2 pps        each accepted edge of the GPSDO PPS (its detection cycle: `confirm` = 4 words after the edge, a fixed
               32 ns, plus the 2 ns sampler; the edge's 2 ns stamp is in the PPS registers)
  3 eyescan    the eye scan's step level: the firmware holds it high during each step's dwell (counting window)
               and low during the settle, so a scope sees every step of the sweep
  4 wrap0      lane 0's pattern period start, every period (the old TP0 marker)
  5 wrap1      lane 1's
  6 monitor    high while the in-flight monitor accumulates
  7 pps_f9p    each accepted edge of the ZED-F9P's TIMEPULSE
Pulsed sources (1, 2, 4, 5, 7) are stretched to `width` dp cycles (default 125: 1 us); `invert` flips the output.
"""
from migen import *
from migen.genlib.cdc import MultiReg
from litex.gen import LiteXModule
from litex.soc.interconnect.csr import CSRStorage, CSRField

SOURCES = {"level": 0, "start": 1, "pps": 2, "eyescan": 3, "wrap0": 4, "wrap1": 5, "monitor": 6, "pps_f9p": 7}


class TrigOut(LiteXModule):
    def __init__(self, pad, start, wraps, pps_edges, monitor=None, start_latency=8, ctl=None):
        """ctl: drive the control word from this signal instead of the CSR (the testbench, sim/run_clkmon.py)."""
        self._control = CSRStorage(fields=[
            CSRField("source", size=3, description="0 level, 1 start, 2 GPSDO PPS, 3 eye-scan steps, 4 lane 0 period, "
                                                   "5 lane 1 period, 6 monitor accumulating, 7 F9P PPS."),
            CSRField("level", size=1, offset=4, description="The level for source 0."),
            CSRField("invert", size=1, offset=5, description="Invert the output."),
            CSRField("eyescan", size=1, offset=6, description="The eye scan's step level (source 3)."),
            CSRField("width", size=16, offset=16, reset=125, description="Pulse width, dp cycles (8 ns)."),
        ])
        self.out = Signal()
        src, lvl, inv, es, width = Signal(3), Signal(), Signal(), Signal(), Signal(16)
        c = self._control.storage if ctl is None else ctl
        self.specials += [MultiReg(c[0:3], src, "dp"), MultiReg(c[4], lvl, "dp"), MultiReg(c[5], inv, "dp"),
                          MultiReg(c[6], es, "dp"), MultiReg(c[16:32], width, "dp")]
        st = [start]
        for _ in range(start_latency):
            d = Signal()
            self.sync.dp += d.eq(st[-1])
            st.append(d)
        pulse = Signal()
        self.comb += Case(src, {1: pulse.eq(st[-1]), 2: pulse.eq(pps_edges[0]), 4: pulse.eq(wraps[0]),
                                5: pulse.eq(wraps[1]), 7: pulse.eq(pps_edges[1]), "default": pulse.eq(0)})
        left = Signal(16)
        mon = monitor if monitor is not None else Signal()
        level = Signal()
        self.comb += Case(src, {0: level.eq(lvl), 3: level.eq(es), 6: level.eq(mon), "default": level.eq(left != 0)})
        self.sync.dp += [
            If(pulse, left.eq(width)).Elif(left != 0, left.eq(left - 1)),
            self.out.eq(level ^ inv),
        ]
        if pad is not None:
            o = Signal()
            self.sync.dp += o.eq(self.out)          # one more register: packed into the I/O flip-flop
            self.comb += pad.eq(o)
