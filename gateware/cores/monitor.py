"""The in-flight monitor (docs/TELEMETRY.md item 10): the transmitted, filtered signal, sampled to one bit at 5 GS/s
by a fifth NB7V52M into DCU1 ch0 RX, cross-correlated with the pattern, line by line.

The method: synchronous (coherent) averaging, then a DFT on the host.
  * The pattern repeats every N bits (P = N / 40 words).  Every line of the transmitted spectrum is at a multiple of
    fs / N.  A retunable DDC (the GNSS DDC's structure, cores/ddc.py, with its window ROMs in LUT RAM so the host
    loads any centre) takes the monitor stream to complex baseband at fs / 400 (12.5 MS/s at 5 Gb/s): L = P / 10
    samples a period.
  * The NCO and the decimator restart at every period start (the counter j, started on a wrap of the selected
    lane), so every period is processed identically, and an accumulator per sample k (L <= 1024) sums the periods:
    after M periods, acc[k] = M x (the period-average of the baseband signal at k).
  * The host's DFT of acc (L points) gives every line within the DDC's pass band at once, at f_c + m fs / N: a
    1024-line slice of the spectrum, 12.5 MHz wide, per run.  Retuning walks the slices.  The same run on the
    transmitted words (`source` 3 or 4: the lane's TX, through the identical processing) is the reference: the
    ratio, line by line, is the analog path's transfer function (rows, switches, stubs, sampler), with the DDC's own
    response cancelled.  `tools/monlib.py` holds the bit-exact model (sim/run_monitor.py checks the RTL against it).
  * The period counter checks itself: a wrap of the selected lane while j != 0 sets `misaligned` (a period
    register that does not match the pattern).  The first period after the start is skipped (the CIC and the
    window hold samples from before it).

Coherence needs f_c on the grid where the NCO's phase advance over one period is a whole number of turns
(dtheta x P = 0 mod 2^32); the NCO's restart at each period forces periodicity anyway, so an off-grid f_c is still
consistent between the monitor and its reference, at the cost of leakage between lines.  The host snaps f_c.

Pipeline (dp, 125 MHz; cycle c carries word x_c on `rx`):
  window (x_{c-1}, x_c) -> 40 four-bit ROMs (registered, c+1) -> adder trees (c+6) -> P (c+7) -> two delays (c+9)
  theta' (c+1; theta'_{c+1} = 0 if sync_c, else theta'_c + dtheta) -> 6 delays -> the cos table, two ports (c+8)
  -> registered (c+9) -> 4 products (c+10) -> q (c+11) -> 4 integrators -> decimate by 10 -> 4 combs ->
  y, with its group index k -> y >> shift, saturated to 20 bits -> acc[k] += (two cycles, read-modify-write).
"""
import math
from migen import *
from migen.genlib.cdc import MultiReg, PulseSynchronizer
from litex.gen import LiteXModule
from litex.soc.interconnect.csr import CSR, CSRStatus, CSRStorage, CSRField

from cores.ddc import window, coefficients, group_rom, dtheta, nco_table, NCO_BITS, CIC_R, CIC_N, GROUPS

DEPTH = 1024          # baseband samples a period: P <= 10240 words (the pattern RAM's depth)
ACC_W = 36            # accumulator: 20-bit samples, 2^16 periods
Y_W = 20              # y >> shift, saturated
SYNC_D = 13           # sync (word j = 0 on rx) to the cycle whose integrator input is that word, less one (below)
SOURCES = {"mon": 0, "rx0": 1, "rx1": 2, "tx0": 3, "tx1": 4}


class SamplerInput(LiteXModule):
    """The monitor sampler's stream (DCU1 CH0 RX) as it enters the monitor path: the board's P/N swap on RX2
    (dc_platform.SERDES_INVERT["rx2"], after C1423/C1424) undone, so the snapshots (capture lane 1) and the
    correlator both see true polarity.  A fixed negation in the fabric, not a DCU setting over the SCI."""
    def __init__(self, rx, invert):
        self.invert = int(bool(invert))
        self.stream = Signal(len(rx))
        self.comb += self.stream.eq(rx ^ Replicate(self.invert, len(rx)))


class MonitorDDC(LiteXModule):
    """The retunable DDC.  dp domain.  rom_we/rom_adr/rom_dat write one ROM entry (adr = 16 group + entry; groups
    0-19 are I, 20-39 Q); csum_i/q are the ROM sums sum(C) (the x = 2b - 1 offset)."""
    def __init__(self, fs=5e9, fd=150e6):
        self.rx = Signal(40)
        self.sync_in = Signal()                    # word j = 0 of a period is on rx this cycle
        self.dtheta = Signal(32, reset=dtheta(fs, fd))
        self.rom_we = Signal()
        self.rom_adr = Signal(10)
        self.rom_dat = Signal((10, True))
        ci, cq = coefficients(fs, fd)
        self.csum_i = Signal((16, True), reset=sum(ci))
        self.csum_q = Signal((16, True), reset=sum(cq))
        self.y_i, self.y_q = Signal((28, True)), Signal((28, True))
        self.y_valid = Signal()
        self.y_k = Signal(max=DEPTH)               # the sample's index in the period
        self.y_first = Signal()                    # the sample opened a period (k = 0 after a sync)

        # # #

        prev = Signal(40)
        win = Signal(80)
        self.sync.dp += prev.eq(self.rx)
        self.comb += win.eq(Cat(prev, self.rx))

        # Stage 1: 40 ROMs of 16 x 10 bits in LUT RAM (one write port, an asynchronous read at the window's nibble)
        def tree(terms, width):
            level, w = terms, len(terms[0])            # each level one bit wider than the last
            while len(level) > 1:
                w = min(w + 1, width)
                nxt = []
                for a in range(0, len(level), 2):
                    s = Signal((w, True))
                    self.sync.dp += s.eq(level[a] + level[a + 1]) if a + 1 < len(level) else s.eq(level[a])
                    nxt.append(s)
                level = nxt
            return level[0]
        parts = []
        for k, c in enumerate((ci, cq)):
            terms = []
            for g in range(GROUPS):
                rom = [v & 0x3ff for v in group_rom(c, g)]
                mem = Memory(10, 16, init=rom, name=f"mon_rom{k}_{g}")
                rd = mem.get_port(async_read=True)
                wr = mem.get_port(write_capable=True, clock_domain="dp")
                self.specials += mem, rd, wr
                gi = k * GROUPS + g
                self.comb += [rd.adr.eq(win[4 * g: 4 * g + 4]), wr.adr.eq(self.rom_adr[:4]),
                              wr.dat_w.eq(self.rom_dat), wr.we.eq(self.rom_we & (self.rom_adr[4:] == gi))]
                t = Signal((10, True))
                self.sync.dp += t.eq(rd.dat_r)
                terms.append(t)
            parts.append(tree(terms, 15))
        si, sq = parts
        pi, pq = Signal((16, True)), Signal((16, True))
        self.sync.dp += [pi.eq(2 * si - self.csum_i), pq.eq(2 * sq - self.csum_q)]          # c + 7

        # Stage 2: the NCO, restarted at each period; one cos table read on two ports (sin = cos 90 degrees back)
        theta = Signal(32)
        self.sync.dp += If(self.sync_in, theta.eq(0)).Else(theta.eq(theta + self.dtheta))  # theta' for word c: c+1
        th = theta
        for _ in range(6):
            d = Signal(32)
            self.sync.dp += d.eq(th)
            th = d                                                                         # c + 7
        cos_t, _ = nco_table()
        tbl = Memory(14, 1 << NCO_BITS, init=[v & 0x3fff for v in cos_t], name="mon_nco")
        pc, ps = [tbl.get_port(clock_domain="dp", has_re=True, mode=READ_FIRST) for _ in range(2)]
        self.specials += tbl, pc, ps
        self.mem_en = Signal(reset=1)              # both ports' read enable (cores/memgate.py)
        self.comb += [pc.re.eq(self.mem_en), ps.re.eq(self.mem_en)]
        a = th[32 - NCO_BITS:]
        self.comb += [pc.adr.eq(a), ps.adr.eq(a - (1 << (NCO_BITS - 2)))]                # sin x = cos(x - pi/2)
        cs, sn = Signal((14, True)), Signal((14, True))
        self.sync.dp += [cs.eq(pc.dat_r), sn.eq(ps.dat_r)]                                 # c + 9
        pi_d, pq_d, pi_e, pq_e = (Signal((16, True)) for _ in range(4))
        self.sync.dp += [pi_d.eq(pi), pq_d.eq(pq), pi_e.eq(pi_d), pq_e.eq(pq_d)]           # c + 9
        m = [Signal((30, True)) for _ in range(4)]
        self.sync.dp += [m[0].eq(pi_e * cs), m[1].eq(pq_e * sn), m[2].eq(pq_e * cs), m[3].eq(pi_e * sn)]
        qi, qq = Signal((18, True)), Signal((18, True))
        self.sync.dp += [qi.eq((m[0] + m[1]) >> 13), qq.eq((m[2] - m[3]) >> 13)]           # c + 11

        # Stage 3: CIC-4, R = 10, its decimation restarted with each period.  |y| <= 3.6e7 < 2^25.1 (see ddc.py)
        W = 28
        def integ(x):
            acc = x
            for _ in range(CIC_N):
                s = Signal((W, True))
                self.sync.dp += s.eq(s + acc)
                acc = s
            return acc
        ii, iq = integ(qi), integ(qq)
        sd = self.sync_in
        for _ in range(SYNC_D):
            d = Signal()
            self.sync.dp += d.eq(sd)
            sd = d
        cnt = Signal(max=CIC_R)
        grp = Signal(max=DEPTH)
        newp = Signal()
        strobe = Signal()
        k0, f0 = Signal(max=DEPTH), Signal()
        self.sync.dp += [
            strobe.eq(0),
            If(sd,
                cnt.eq(0), grp.eq(0), newp.eq(1),
                strobe.eq(1), k0.eq(grp), f0.eq(newp)          # close the group in progress (a no-op re-phase
            ).Elif(cnt == CIC_R - 1,                           # when P is a multiple of 10: cnt is 9 here)
                cnt.eq(0), grp.eq(grp + 1), newp.eq(0),
                strobe.eq(1), k0.eq(grp), f0.eq(newp)
            ).Else(cnt.eq(cnt + 1))
        ]
        st, ks, fs_ = [strobe], [k0], [f0]
        for _ in range(CIC_N + 1):
            d, dk, df = Signal(), Signal(max=DEPTH), Signal()
            self.sync.dp += [d.eq(st[-1]), dk.eq(ks[-1]), df.eq(fs_[-1])]
            st.append(d), ks.append(dk), fs_.append(df)
        def combs(x):
            v = Signal((W, True))
            self.sync.dp += If(st[0], v.eq(x))
            acc = v
            for k in range(CIC_N):
                dly, o = Signal((W, True)), Signal((W, True))
                self.sync.dp += If(st[k + 1], o.eq(acc - dly), dly.eq(acc))
                acc = o
            return acc
        yi, yq = combs(ii), combs(iq)
        self.comb += [self.y_i.eq(yi), self.y_q.eq(yq), self.y_valid.eq(st[CIC_N + 1]),
                      self.y_k.eq(ks[CIC_N + 1]), self.y_first.eq(fs_[CIC_N + 1])]


class Averager(LiteXModule):
    """acc[k] over periods 2 .. M + 1 after a start (dp).  Read port shared with the readout when idle."""
    def __init__(self, ddc):
        self.start = Signal()                      # pulse: arm (the caller starts the period counter)
        self.stop = Signal()
        self.periods = Signal(16, reset=64)        # M
        self.shift = Signal(5, reset=12)
        self.running = Signal()                    # armed or accumulating (TRIG OUT source 6: accumulating)
        self.accumulating = Signal()
        self.done = Signal()
        self.seen = Signal(16)                     # periods begun at the output since the start
        self.saturated = Signal()                  # sticky since the start
        self.rd_adr = Signal(max=DEPTH)
        self.rd_i, self.rd_q = Signal((ACC_W, True)), Signal((ACC_W, True))

        mi, mq = Memory(ACC_W, DEPTH, name="mon_acc_i"), Memory(ACC_W, DEPTH, name="mon_acc_q")
        ri, rq = mi.get_port(clock_domain="dp"), mq.get_port(clock_domain="dp")
        wi, wq = mi.get_port(write_capable=True, clock_domain="dp"), mq.get_port(write_capable=True, clock_domain="dp")
        self.specials += mi, mq, ri, rq, wi, wq

        def sat(y):
            z, o, s = Signal((32, True)), Signal((Y_W, True)), Signal()
            lim = (1 << (Y_W - 1)) - 1
            self.comb += z.eq(y >> self.shift)
            self.sync.dp += [If(z > lim, o.eq(lim), s.eq(1)).Elif(z < -lim - 1, o.eq(-lim - 1), s.eq(1))
                             .Else(o.eq(z), s.eq(0))]
            return o, s
        zi, si = sat(ddc.y_i)
        zq, sq = sat(ddc.y_q)
        # cycle e: y_valid with k -> read acc[k], saturate; e + 1: sum; e + 2: write
        v1, v2, first1 = Signal(), Signal(), Signal()
        k1, k2 = Signal(max=DEPTH), Signal(max=DEPTH)
        s_i, s_q = Signal((ACC_W, True)), Signal((ACC_W, True))
        n = Signal(16)
        acc_now, first_now = Signal(), Signal()
        ign = Signal(6)                            # tags in flight from before the start (<= 30 cycles) ignored
        tag = Signal()
        self.comb += tag.eq(ddc.y_first & (ign == 0))
        self.sync.dp += If(self.start, ign.eq(48)).Elif(ign != 0, ign.eq(ign - 1))
        self.comb += [
            n.eq(self.seen + tag),                  # the period number of this output sample
            acc_now.eq(ddc.y_valid & self.running & (n >= 2) & (n <= self.periods + 1)),
            first_now.eq(n == 2),
            ri.adr.eq(Mux(self.running, ddc.y_k, self.rd_adr)), rq.adr.eq(Mux(self.running, ddc.y_k, self.rd_adr)),
            self.rd_i.eq(ri.dat_r), self.rd_q.eq(rq.dat_r),
            wi.adr.eq(k2), wq.adr.eq(k2), wi.dat_w.eq(s_i), wq.dat_w.eq(s_q), wi.we.eq(v2), wq.we.eq(v2),
            self.accumulating.eq(self.running & (self.seen >= 2)),
        ]
        self.sync.dp += [
            v1.eq(acc_now), k1.eq(ddc.y_k), first1.eq(first_now),
            v2.eq(v1), k2.eq(k1),
            s_i.eq(Mux(first1, 0, ri.dat_r) + zi), s_q.eq(Mux(first1, 0, rq.dat_r) + zq),
            If(v1 & (si | sq), self.saturated.eq(1)),
            If(self.start,
                self.running.eq(1), self.done.eq(0), self.seen.eq(0), self.saturated.eq(0)
            ).Elif(self.stop,
                self.running.eq(0)
            ).Elif(self.running & ddc.y_valid & tag,
                self.seen.eq(n),
                If(n == self.periods + 2, self.running.eq(0), self.done.eq(1))
            ),
        ]


class MonitorCore(LiteXModule):
    """Everything in dp: the source mux, the period counter, the DDC and the averager.  Controls are plain
    signals (quasi-static, or dp pulses: start, stop, rom_we); sim/run_monitor.py drives this directly."""
    def __init__(self, sources, wraps, fs, fd=150e6):
        self.submodules.ddc = ddc = MonitorDDC(fs, fd)
        self.submodules.avg = avg = Averager(ddc)
        self.src, self.inv, self.lane = Signal(3), Signal(), Signal()
        self.P = Signal(16, reset=640)
        self.start, self.stop = Signal(), Signal()
        self.misaligned = Signal()
        self.sync_in = Signal()
        self.comb += avg.start.eq(self.start), avg.stop.eq(self.stop)

        x = Signal(40)
        cases = {i: x.eq(s) for i, s in enumerate(sources)}
        cases["default"] = x.eq(0)
        xs = Signal(40)
        self.comb += Case(self.src, cases)
        self.sync.dp += xs.eq(x ^ Replicate(self.inv, 40))
        wrap = Signal()
        self.comb += wrap.eq(Mux(self.lane, wraps[1], wraps[0]))
        wrap_d = Signal()
        self.sync.dp += wrap_d.eq(wrap)            # aligned with xs (one register)
        j = Signal(16)
        counting, armed = Signal(), Signal()
        self.sync.dp += [
            If(self.start, armed.eq(1), counting.eq(0), self.misaligned.eq(0)),
            If(self.stop, armed.eq(0), counting.eq(0)),
            If(armed & wrap_d, armed.eq(0), counting.eq(1), j.eq(1)
            ).Elif(counting, If(j == self.P - 1, j.eq(0)).Else(j.eq(j + 1)),
                   If(wrap_d & (j != 0), self.misaligned.eq(1))),
        ]
        self.comb += [self.sync_in.eq((armed & wrap_d) | (counting & (j == 0))), ddc.rx.eq(xs),
                      ddc.sync_in.eq(self.sync_in)]


class Monitor(LiteXModule):
    """The monitor with its CSRs (sys).  sources: the 40-bit streams of SOURCES (dp); wraps: the two lanes' period
    start pulses (dp).  mon_sel: a signal to follow control[20] (or None).  On this board the switch has no pad since
    2026-11-27 (U107's P16, written by the firmware): control[20] only records the channel asked for."""
    def __init__(self, sources, wraps, fs, mon_sel=None, fd=150e6):
        self.submodules.core = core = MonitorCore(sources, wraps, fs, fd)
        ddc, avg = core.ddc, core.avg
        self._control = CSRStorage(fields=[
            CSRField("start", size=1, pulse=True, description="Arm: start at the next period start of `lane`."),
            CSRField("stop", size=1, offset=1, pulse=True, description="Stop."),
            CSRField("source", size=3, offset=4, description="0 the monitor sampler (DCU1 ch0 RX), 1 RX lane 0, "
                                                             "2 RX lane 1, 3 TX lane 0, 4 TX lane 1."),
            CSRField("invert", size=1, offset=7, description="Invert the stream."),
            CSRField("lane", size=1, offset=8, description="The lane whose period the monitor follows."),
            CSRField("shift", size=5, offset=12, reset=12, description="Accumulate (y >> shift), saturated to 20 bits."),
            CSRField("mon_sel", size=1, offset=20, description="The monitor's RF switch: 0 channel A, 1 channel B."),
        ])
        self._period = CSRStorage(32, reset=640 | (64 << 16), description="[15:0] P, words a pattern period "
                                  "(N / 40); [31:16] M, periods to accumulate.")
        self._dtheta = CSRStorage(32, reset=dtheta(fs, fd), description="NCO step: 2^32 frac(40 f_c / fs).")
        ci, cq = coefficients(fs, fd)
        self._csum = CSRStorage(32, reset=(sum(ci) & 0xffff) | ((sum(cq) & 0xffff) << 16),
                                description="[15:0] sum of the I window coefficients, [31:16] of the Q.")
        self._rom = CSRStorage(32, description="[9:0] ROM entry value (signed), [19:16] entry, [25:20] group "
                                               "(0-19 I, 20-39 Q).  Then write ROM_WE.")
        self._rom_we = CSR()
        self._rd_adr = CSRStorage(16, description="Readout: the sample index (when not running).")
        self._rd_i = CSRStatus(ACC_W, description="acc_i[rd_adr] (signed, 36 bits).")
        self._rd_q = CSRStatus(ACC_W, description="acc_q[rd_adr].")
        self._rd_echo = CSRStatus(16, description="The index the readout registers hold.")
        self._status = CSRStatus(fields=[
            CSRField("running", size=1), CSRField("done", size=1, offset=1),
            CSRField("misaligned", size=1, offset=2, description="Sticky: a wrap of the lane came with j != 0."),
            CSRField("saturated", size=1, offset=3, description="Sticky: a sample saturated at 20 bits."),
            CSRField("accumulating", size=1, offset=4),
            CSRField("seen", size=16, offset=16, description="Periods begun since the start."),
        ])
        self.mon_sel = Signal()
        self.comb += self.mon_sel.eq(self._control.fields.mon_sel)
        if mon_sel is not None:
            self.comb += mon_sel.eq(self.mon_sel)

        # sys -> dp
        f = self._control.fields
        shift, M, dth, csum, rom, rd_adr = Signal(5), Signal(16), Signal(32), Signal(32), Signal(32), Signal(16)
        self.specials += [MultiReg(f.source, core.src, "dp"), MultiReg(f.invert, core.inv, "dp"),
                          MultiReg(f.lane, core.lane, "dp"), MultiReg(f.shift, shift, "dp"),
                          MultiReg(self._period.storage[:16], core.P, "dp"),
                          MultiReg(self._period.storage[16:], M, "dp"), MultiReg(self._dtheta.storage, dth, "dp"),
                          MultiReg(self._csum.storage, csum, "dp"), MultiReg(self._rom.storage, rom, "dp"),
                          MultiReg(self._rd_adr.storage, rd_adr, "dp")]
        pss = {}
        for nm, sig in (("start", f.start), ("stop", f.stop), ("we", self._rom_we.re)):
            ps = PulseSynchronizer("sys", "dp")
            setattr(self.submodules, f"ps_{nm}", ps)
            self.comb += ps.i.eq(sig)
            pss[nm] = ps.o
        self.comb += [ddc.dtheta.eq(dth), ddc.csum_i.eq(csum[:16]), ddc.csum_q.eq(csum[16:]),
                      ddc.rom_we.eq(pss["we"]), ddc.rom_adr.eq(Cat(rom[16:20], rom[20:26])), ddc.rom_dat.eq(rom[:10]),
                      avg.periods.eq(M), avg.shift.eq(shift), avg.rd_adr.eq(rd_adr),
                      core.start.eq(pss["start"]), core.stop.eq(pss["stop"])]

        # dp -> sys (quasi-static: the readout is read when idle; the status bits are levels)
        st = Signal(21)
        self.specials += MultiReg(Cat(avg.running, avg.done, core.misaligned, avg.saturated, avg.accumulating,
                                      avg.seen), st)
        self.comb += [self._status.fields.running.eq(st[0]), self._status.fields.done.eq(st[1]),
                      self._status.fields.misaligned.eq(st[2]), self._status.fields.saturated.eq(st[3]),
                      self._status.fields.accumulating.eq(st[4]), self._status.fields.seen.eq(st[5:21])]
        # the readout: hold_a lags the address by the same two cycles the data does (address, then BRAM)
        ri, rq, re = Signal(ACC_W), Signal(ACC_W), Signal(16)
        hold_i, hold_q, a1, hold_a = Signal(ACC_W), Signal(ACC_W), Signal(16), Signal(16)
        self.sync.dp += [hold_i.eq(avg.rd_i), hold_q.eq(avg.rd_q), a1.eq(rd_adr), hold_a.eq(a1)]
        self.specials += [MultiReg(hold_i, ri), MultiReg(hold_q, rq), MultiReg(hold_a, re)]
        self.comb += [self._rd_i.status.eq(ri), self._rd_q.status.eq(rq), self._rd_echo.status.eq(re)]
        self.accumulating = avg.accumulating
