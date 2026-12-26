"""A one-bit GNSS DDC for 5 GS/s (or 3.75): DroneChirp-TXR docs/gnss_timing/GATEWARE.md section 2.2, re-derived
for 40 samples a 125 MHz word, and reduced to fit beside the rest of the 45F design.

    x[n] in {-1, +1}, n = 40 t + i (bit i of RX word t, i = 0..39, bit 0 first received)
    stage 1  P(t) = sum_{i=0}^{79} x[40 (t-1) + i] C_i,   C_i = round(A h_i exp(-j w_d i) / 40),  h_i = min(i+1, 79-i)
             (h: two 40-sample boxcars convolved, a CIC-2 at R = 40; w_d = 2 pi f_d / fs, f_d the build-time centre).
             x = 2 b - 1, so P = 2 sum b_i C_i - sum C_i: 20 ROMs of 16 entries (4 bits each) for I and Q, an adder
             tree.  No multipliers.
    stage 2  Q(t) = P(t) exp(-j theta(t)),  theta += dtheta each word (32-bit accumulator, 10-bit phase into a
             1024-entry cos/sin table of 14 bits): dtheta = 2^32 frac(40 f_c / fs).  For f_c = f_d this is the
             exact mix of GATEWARE.md; for another f_c within the window's pass band (B1I at -14.3 MHz, G1 at
             +26.6 MHz: H = -0.4 and -1.3 dB) the channel is retuned by the NCO alone.  4 MULT18X18D.
    stage 3  a 4th-order CIC, decimating by 10: 12.5 MS/s complex at 5 Gb/s (9.375 at 3.75)
    output   `shift` (a register) selects 4 bits of I and of Q; 5 complex samples a 40-bit word, I in the low nibble
             of each byte, sample 0 in bits 0-7: the capture path stores them like raw words (cores/capture.py).

What GATEWARE.md has that this does not (to do offline, or with more fabric): the FIR (CIC droop compensation and
the decimation to 6.25 MS/s; here the CIC's alias rejection is 49 dB at the L1 channel's edges and its droop
-2.5 dB at +-2.6 MHz), the 2-bit requantizer (here 4-bit), three channels at once (here one, retunable), the
TX-synchronous canceller and the injection fold.  sim/run_ddc.py checks this RTL bit for bit against a Python model.
"""
import math
from migen import *
from litex.gen import LiteXModule

A = 63
GROUPS = 20          # 80 window bits in groups of 4
NCO_BITS = 10
NCO_AMP = 8191
CIC_R = 10
CIC_N = 4


def window():
    return [min(i + 1, 79 - i) for i in range(80)]        # h[79] = 0


def coefficients(fs, fd):
    w = 2 * math.pi * fd / fs
    h = window()
    ci = [round(A * h[i] / 40 * math.cos(-w * i)) for i in range(80)]
    cq = [round(A * h[i] / 40 * math.sin(-w * i)) for i in range(80)]
    return ci, cq


def nco_table():
    n = 1 << NCO_BITS
    return ([round(NCO_AMP * math.cos(2 * math.pi * k / n)) for k in range(n)],
            [round(NCO_AMP * math.sin(2 * math.pi * k / n)) for k in range(n)])


def dtheta(fs, fc):
    return round(((40 * fc / fs) % 1.0) * (1 << 32)) & 0xffffffff


def group_rom(c, g):
    """16 entries: sum of c[4g + k] over the set bits k of the index."""
    return [sum(c[4 * g + k] for k in range(4) if (e >> k) & 1) for e in range(16)]


def sext(v, bits):
    v &= (1 << bits) - 1
    return v - (1 << bits) if v >> (bits - 1) else v


class DDC(LiteXModule):
    """dp domain.  rx: the lane's 40-bit word.  Out: valid/data, one 40-bit word per 5 output samples."""
    LATENCY_NOTE = "see sim/run_ddc.py"

    def __init__(self, fs=5e9, fd=1575.42e6):
        self.rx = Signal(40)
        self.enable = Signal()
        self.dtheta = Signal(32, reset=dtheta(fs, fd))
        self.shift = Signal(5, reset=21)          # y >> shift, saturated: 21 puts noise-like input at ~2 LSB rms
        self.valid = Signal()
        self.data = Signal(40)
        self.mem_en = Signal(reset=1)             # the NCO tables' read enable (cores/memgate.py)
        # The NCO tables' second port (sys): software reads them back, or writes them again.  They come with the
        # bitstream, so without it a word that went wrong would stay wrong until the FPGA is loaded again.
        self.tab_adr, self.tab_we = Signal(NCO_BITS), Signal()
        self.tab_dat_w, self.tab_dat_r = Signal(28), Signal(28)            # [13:0] cos, [27:14] sin

        # # #

        ci, cq = coefficients(fs, fd)
        csum_i, csum_q = sum(ci), sum(cq)
        prev = Signal(40)
        win = Signal(80)
        self.sync.dp += prev.eq(self.rx)
        self.comb += win.eq(Cat(prev, self.rx))           # window bit i = x[40 (t-1) + i]

        # Stage 1: 20 four-bit ROMs for I and Q (registered), then a pipelined adder tree.
        def tree(terms, width):
            # each level one bit wider than the last (10-bit terms: 11, 12, ... 15), not 15 bits throughout
            level, w = terms, len(terms[0])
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
        for c in (ci, cq):
            terms = []
            for g in range(GROUPS):
                rom = group_rom(c, g)
                t = Signal((10, True))
                self.sync.dp += Case(win[4 * g: 4 * g + 4], {e: t.eq(rom[e]) for e in range(16)})
                terms.append(t)
            parts.append(tree(terms, 15))
        si, sq = parts
        pi, pq = Signal((16, True)), Signal((16, True))
        self.sync.dp += [pi.eq(2 * si - csum_i), pq.eq(2 * sq - csum_q)]
        self.stage1_latency = 1 + 1 + 5 + 1                  # prev, ROM, tree (20 -> 1: 5 levels), P

        # Stage 2: the NCO and the complex rotation.  theta(t) runs on the same cycle numbering as the window.
        cos_t, sin_t = nco_table()
        cmem = Memory(14, 1 << NCO_BITS, init=[v & 0x3fff for v in cos_t], name="nco_cos")
        smem = Memory(14, 1 << NCO_BITS, init=[v & 0x3fff for v in sin_t], name="nco_sin")
        crp, srp = [m.get_port(clock_domain="dp", has_re=True, mode=READ_FIRST) for m in (cmem, smem)]
        ctp, stp = [m.get_port(write_capable=True, clock_domain="sys") for m in (cmem, smem)]
        self.specials += cmem, smem, crp, srp, ctp, stp
        self.comb += [
            crp.re.eq(self.mem_en), srp.re.eq(self.mem_en),
            ctp.adr.eq(self.tab_adr), stp.adr.eq(self.tab_adr), ctp.we.eq(self.tab_we), stp.we.eq(self.tab_we),
            Cat(ctp.dat_w, stp.dat_w).eq(self.tab_dat_w), self.tab_dat_r.eq(Cat(ctp.dat_r, stp.dat_r)),
        ]
        theta = Signal(32)
        self.sync.dp += theta.eq(theta + self.dtheta)
        # theta is delayed to meet P: P(t) needs theta(t-1) (the window starts at word t-1)
        th_d = [Signal(32) for _ in range(self.stage1_latency - 1)]
        self.sync.dp += th_d[0].eq(theta)
        for k in range(1, len(th_d)):
            self.sync.dp += th_d[k].eq(th_d[k - 1])
        self.comb += [crp.adr.eq(th_d[-1][32 - NCO_BITS:]), srp.adr.eq(th_d[-1][32 - NCO_BITS:])]
        cs, sn = Signal((14, True)), Signal((14, True))
        self.sync.dp += [cs.eq(crp.dat_r), sn.eq(srp.dat_r)]      # registered: block RAM clock-to-out 5.6 ns
        # (P_I + j P_Q)(cos - j sin) = (P_I cos + P_Q sin) + j (P_Q cos - P_I sin)
        pi_d, pq_d = Signal((16, True)), Signal((16, True))
        pi_e, pq_e = Signal((16, True)), Signal((16, True))
        self.sync.dp += [pi_d.eq(pi), pq_d.eq(pq), pi_e.eq(pi_d), pq_e.eq(pq_d)]
        pi_d, pq_d = pi_e, pq_e
        m = [Signal((30, True)) for _ in range(4)]
        self.sync.dp += [m[0].eq(pi_d * cs), m[1].eq(pq_d * sn), m[2].eq(pq_d * cs), m[3].eq(pi_d * sn)]
        qi, qq = Signal((18, True)), Signal((18, True))
        self.sync.dp += [qi.eq((m[0] + m[1]) >> 13), qq.eq((m[2] - m[3]) >> 13)]

        # Stage 3: CIC, order 4, R = 10 (integrators every word, combs at the output rate).
        W = 28             # |y| <= 10^4 x |q| <= 10^4 x 1.414 x sum|C| (2520) = 3.6e7 < 2^25.1: 28 bits hold it
        def cic(x):
            acc = x
            ints = []
            for k in range(CIC_N):
                s = Signal((W, True))
                self.sync.dp += s.eq(s + acc)
                ints.append(s)
                acc = s
            return acc
        ii, iq = cic(qi), cic(qq)
        cnt = Signal(max=CIC_R)
        strobe = Signal()
        self.sync.dp += [strobe.eq(0), If(cnt == CIC_R - 1, cnt.eq(0), strobe.eq(1)).Else(cnt.eq(cnt + 1))]
        # Combs at the output rate, one stage a cycle after each strobe (no subtract chain in one cycle).
        st = [strobe]
        for k in range(CIC_N + 1):
            d = Signal()
            self.sync.dp += d.eq(st[-1])
            st.append(d)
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
        strobe_dd = st[CIC_N + 1]                  # the last comb stage's output is valid in this cycle
        self.y_i, self.y_q, self.y_valid = yi, yq, strobe_dd       # for the testbench

        # Output: 4 bits of each, 5 samples a word.
        def nib(y):                                # y >> shift, saturated to -8..7 (two's complement nibble);
            z = Signal((W, True))                  # two registers (the shift, then the saturation): y is stable
            s = Signal(4)                          # for 10 cycles between strobes
            self.sync.dp += [z.eq(y >> self.shift),
                             If(z > 7, s.eq(7)).Elif(z < -8, s.eq(-8 & 15)).Else(s.eq(z[:4]))]
            return s
        smp = Signal(8)
        self.comb += smp.eq(Cat(nib(yi), nib(yq)))
        st_out = Signal()                          # the strobe, two cycles later, with the registered nibbles
        st_out_d = Signal()
        self.sync.dp += [st_out_d.eq(strobe_dd), st_out.eq(st_out_d)]
        word = Signal(40)
        k = Signal(3)
        valid = Signal()
        self.sync.dp += [
            valid.eq(0),
            If(~self.enable, k.eq(0)
            ).Elif(st_out,
                word.eq(Cat(word[8:], smp)),
                If(k == 4, k.eq(0), valid.eq(1)).Else(k.eq(k + 1))
            )
        ]
        self.comb += [self.valid.eq(valid), self.data.eq(word)]


class DDCs(LiteXModule):
    """The GNSS DDC with its CSRs (sys) crossing into dp by MultiReg (set them, then capture).  channels=2: one DDC
    a lane; channels=1 (the 45F beside the in-flight monitor): one DDC on the lane whose enable bit is set (lane 0
    if both), so one lane at a time; the CSRs are the same.  valid[i]/data[i]: lane i's output."""
    def __init__(self, rx, fs, fd=1575.42e6, channels=2):
        from migen.genlib.cdc import MultiReg
        from litex.soc.interconnect.csr import CSRStorage, CSRStatus, CSRField
        self._control = CSRStorage(fields=[
            CSRField("enable", size=2, description="Run the DDC of lane 0 / lane 1."),
            CSRField("shift", size=5, offset=8, reset=21, description="Output = CIC output >> shift, saturated."),
        ])
        self._dtheta0 = CSRStorage(32, reset=dtheta(fs, fd), description="Lane 0 NCO step: 2^32 frac(40 f_c / fs).")
        self._dtheta1 = CSRStorage(32, reset=dtheta(fs, fd), description="Lane 1 NCO step.")
        self._table_adr = CSRStorage(NCO_BITS + 1, description="NCO tables: [9:0] the entry that TABLE_RDATA reads and "
                                     "the next TABLE_DATA write goes to, [10] which DDC (a build with two).")
        self._table_data = CSRStorage(28, description="[13:0] cos, [27:14] sin, two's complement, 8191 = 1: writing it "
                                      "writes the entry and moves on to the next.  Only with the DDC off.")
        self._table_rdata = CSRStatus(28, description="The entry at TABLE_ADR.")
        self.mem_en = Signal(reset=1)              # dp: the tables' read enable (cores/memgate.py)
        self.ddc = []
        self.valid, self.data = [Signal(), Signal()], [Signal(40), Signal(40)]
        self.channels = channels
        en, sh, dt = [Signal(), Signal()], Signal(5), [Signal(32), Signal(32)]
        self.specials += MultiReg(self._control.fields.shift, sh, "dp")
        for i in range(2):
            self.specials += [MultiReg(self._control.fields.enable[i], en[i], "dp"),
                              MultiReg(getattr(self, f"_dtheta{i}").storage, dt[i], "dp")]
        if channels == 2:
            for i in range(2):
                d = DDC(fs, fd)
                setattr(self.submodules, f"ddc{i}", d)
                self.comb += [d.rx.eq(rx[i]), d.enable.eq(en[i]), d.shift.eq(sh), d.dtheta.eq(dt[i]),
                              self.valid[i].eq(d.valid), self.data[i].eq(d.data)]
                self.ddc.append(d)
        else:
            d = DDC(fs, fd)
            self.submodules.ddc0 = d
            lane1 = Signal()
            self.comb += lane1.eq(~en[0] & en[1])
            x = Signal(40)
            self.sync.dp += x.eq(Mux(lane1, rx[1], rx[0]))        # registered: the mux is not on the DDC's path
            self.comb += [d.rx.eq(x), d.enable.eq(en[0] | en[1]), d.shift.eq(sh),
                          d.dtheta.eq(Mux(lane1, dt[1], dt[0])),
                          self.valid[0].eq(d.valid & ~lane1), self.valid[1].eq(d.valid & lane1),
                          self.data[0].eq(d.data), self.data[1].eq(d.data)]
            self.ddc.append(d)
        # The NCO tables' sys port, with the pattern RAM's rule: ADR, then DATA writes, each of which moves on by one.
        tadr = Signal(NCO_BITS + 1)
        self.sync += If(self._table_adr.re, tadr.eq(self._table_adr.storage)).Elif(self._table_data.re, tadr.eq(tadr + 1))
        for i, d in enumerate(self.ddc):
            self.comb += [d.mem_en.eq(self.mem_en), d.tab_adr.eq(tadr[:NCO_BITS]), d.tab_dat_w.eq(self._table_data.storage),
                          d.tab_we.eq(self._table_data.re & ((tadr[NCO_BITS] == i) | (len(self.ddc) == 1)))]
        self.comb += self._table_rdata.status.eq(Mux(tadr[NCO_BITS], self.ddc[-1].tab_dat_r, self.ddc[0].tab_dat_r))
