"""Frequency counters on every clock the FPGA sees, and each PPS's interval (docs/TELEMETRY.md items 1 and 10;
the coordinator's brief from Prompt 40).

Every meter keeps a running count of its clock's edges in sys (32 bits, wrapping), and latches it two ways:
  * every 1 s of sys (62,500,000 cycles of the PLL from CLK25): `gate_total` and the previous latch `gate_prev`,
    so (gate_total - gate_prev) is the clock in Hz against CLK25 (times the meter's scale);
  * at every edge of the selected PPS (`pps_sel`): `pps_total` and `pps_prev`, so their difference is the clock
    in Hz against GPS time.  The PPS pulse reaches sys through a synchroniser: +-1 sys cycle (16 ns) of jitter
    on each gate, so a 10 MHz clock reads to +-1 count (100 ppb) a second; the firmware takes differences of
    pps_total over n seconds for 100 / n ppb.
The latches are read one meter at a time (`sel`): a 4 x 32-bit read mux instead of 32 CSRs, and no subtractors
in the fabric (the firmware subtracts; `seq` tells it the four values come from the same gates).
Kinds of meter:
  "sys"    the sys cycle counter itself (CLK25 x 5/2): its PPS count is CLK25 against GPS;
  "gray"   a 32-bit gray-code counter in the clock's own domain (any clock up to the domain's own timing);
  "pre"    a 4-bit prescaler on a clock net kept off the global network (`noglobal`), its MSB counted in sys:
           counts are clock / 16 (for clocks too fast or too local for a domain: P2C_CLK, the DCU's recovered clocks).
`present` has bit m set when meter m's count moved by about 1000 or more in the last gate (its bits 31:10 changed),
bit 16 + p when PPS p had an edge in the last 1.5 s.  `pps_sys0/1`: sys cycles between the last two edges of each
PPS (CLK25 against that PPS).
"""
from migen import *
from migen.genlib.cdc import MultiReg, PulseSynchronizer
from litex.gen import LiteXModule
from litex.soc.interconnect.csr import CSRStatus, CSRStorage, CSRField


class _Count(LiteXModule):
    """The running count (32 bits, wrapping) of one clock's edges, in sys."""
    def __init__(self, kind, arg, sys_count=None):
        self.now = Signal(32)
        if kind == "sys":
            self.sync += self.now.eq(self.now + 1)
            self.scale = 1
        elif kind == "gray":
            cnt, gray, g_s = Signal(32), Signal(32), Signal(32)
            sync = getattr(self.sync, arg)
            sync += [cnt.eq(cnt + 1), gray.eq(cnt ^ (cnt >> 1))]       # gray registered: one bit changes a cycle
            self.specials += MultiReg(gray, g_s)
            b = [Signal() for _ in range(32)]
            for i in range(31, -1, -1):
                self.comb += b[i].eq(g_s[i] ^ (b[i + 1] if i < 31 else 0))
            self.sync += self.now.eq(Cat(*b))
            self.scale = 1
        elif kind == "pre":
            clk, cdname = arg
            cd = ClockDomain(cdname, reset_less=True)
            setattr(self, "cd_" + cdname, cd)
            self.comb += cd.clk.eq(clk)
            c = Signal(4)
            sync = getattr(self.sync, cdname)
            sync += c.eq(c + 1)
            msb, msb_d = Signal(), Signal()
            self.specials += MultiReg(c[3], msb)
            self.sync += [msb_d.eq(msb), If(msb & ~msb_d, self.now.eq(self.now + 1))]
            self.scale = 16
        else:
            raise ValueError(kind)


class ClockMeters(LiteXModule):
    def __init__(self, meters, pps_pulses_dp, sys_clk_freq, gate_s=1.0, ctl=None):
        """meters: list of (name, kind, arg, nominal_hz).  pps_pulses_dp: the two PPS edge pulses (dp domain).
        ctl: drive the control word from this signal instead of the CSR (the testbench)."""
        n = len(meters)
        assert n <= 16
        self.names = [m[0] for m in meters]
        self.meta = {}
        self._control = CSRStorage(fields=[
            CSRField("pps_sel", size=1, description="The PPS that gates the PPS latches: 0 GPSDO, 1 ZED-F9P."),
            CSRField("sel", size=4, offset=8, description="The meter the four latch registers show."),
        ])
        self._present = CSRStatus(32, description="[15:0] meter m counted (about) 1000 or more in the last gate; "
                                                  "[17:16] PPS GPSDO / F9P had an edge in the last 1.5 s.")
        self._seq = CSRStatus(16, description="[7:0] 1 s gates so far, [15:8] PPS gates so far (mod 256).")
        self._gate_total = CSRStatus(32, description="Meter `sel`: its running count at the last 1 s gate.")
        self._gate_prev = CSRStatus(32, description="Meter `sel`: its running count at the gate before.")
        self._pps_total = CSRStatus(32, description="Meter `sel`: its running count at the last PPS edge.")
        self._pps_prev = CSRStatus(32, description="Meter `sel`: its running count at the PPS edge before.")
        gate = int(sys_clk_freq * gate_s)

        # the PPS pulses in sys (fixed latency through the synchroniser, +-1 sys cycle)
        pps = []
        for i, p in enumerate(pps_pulses_dp):
            ps = PulseSynchronizer("dp", "sys")
            setattr(self.submodules, f"pps_sync{i}", ps)
            self.comb += ps.i.eq(p)
            pps.append(ps.o)
        c = self._control.storage if ctl is None else ctl
        pps_sel, sel = c[0], c[8:12]
        pps_g = Signal()
        self.comb += pps_g.eq(Mux(pps_sel, pps[1], pps[0]))

        timer = Signal(32)
        tick = Signal()
        gate_seq, pps_seq = Signal(8), Signal(8)
        self.sync += [tick.eq(0), timer.eq(timer + 1),
                      If(timer == gate - 1, timer.eq(0), tick.eq(1), gate_seq.eq(gate_seq + 1)),
                      If(pps_g, pps_seq.eq(pps_seq + 1))]
        self.comb += self._seq.status.eq(Cat(gate_seq, pps_seq))

        present = Signal(16)
        gt, gp, pt, pp = [], [], [], []
        sysc = None
        for m, (name, kind, arg, nominal) in enumerate(meters):
            c = _Count(kind, arg)
            setattr(self.submodules, f"cnt_{name}", c)
            if kind == "sys":
                sysc = c.now
            self.meta[name] = dict(index=m, scale=c.scale, nominal=int(nominal), kind=kind)
            a, b, x, y = Signal(32), Signal(32), Signal(32), Signal(32)
            self.sync += [
                If(tick, a.eq(c.now), b.eq(a), present[m].eq(c.now[10:] != a[10:])),
                If(pps_g, x.eq(c.now), y.eq(x)),
            ]
            gt.append(a), gp.append(b), pt.append(x), pp.append(y)
        self.comb += self._present.status[:16].eq(present)
        for reg, lst in ((self._gate_total, gt), (self._gate_prev, gp), (self._pps_total, pt), (self._pps_prev, pp)):
            self.sync += Case(sel, {i: reg.status.eq(v) for i, v in enumerate(lst)})

        # each PPS: its interval in sys cycles, and present (an edge within 1.5 s)
        sysc = sysc if sysc is not None else timer
        for i in range(2):
            iv = CSRStatus(32, name=f"pps_sys{i}", description=f"PPS {('GPSDO', 'F9P')[i]}: sys cycles between "
                                                                "its last two edges (CLK25 x 5/2 against it).")
            setattr(self, f"_pps_sys{i}", iv)
            last, age = Signal(32), Signal(28)
            here = Signal()
            self.sync += [
                If(pps[i], iv.status.eq(sysc - last), last.eq(sysc), age.eq(0), here.eq(1)
                ).Elif(age < int(1.5 * sys_clk_freq), age.eq(age + 1)
                ).Else(here.eq(0))
            ]
            self.comb += self._present.status[16 + i].eq(here)
