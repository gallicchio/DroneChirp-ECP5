"""The pattern player: one lane's pattern from block RAM, any length N >= 40 bits, 40 bits per dp clock.

The pattern P (N bits, P[0] first on the wire) is stored as its periodic extension: RAM word w holds bits
P[(40 w + b) mod N], b = 0..39, bit b in RAM bit b, for w = 0 .. K+1 where K = N div 40 (the host writes K+2
words; firmware/patterns.c and tools/dctx_ecp5.py pack it).  Then the 40 bits that start at any pattern position
p < N are bits s .. s+39 of {word q+1, word q}, q = p div 40, s = p mod 40, with no wrap inside the window.

Each cycle the player emits the window at p and steps p to (p + 40) mod N:
    no wrap:  q <- q + 1, s unchanged
    wrap:     q <- 0,     s <- (s - r) mod 40,     r = N mod 40,
    wrap when (q == K-1 and s >= r) or (q == K and s < r).
Consecutive windows share a word, so one RAM read a cycle (word q+1) suffices: the low word is the previous
cycle's high word, or word 0 (cached at start) whenever q == 0.

Start: from (q0, s0) = (p0 div 40, p0 mod 40), the pattern position p0 of the first word's bit 0 (the "phase
register"), either at once or at the next PPS edge (`start` pulses in dp; the PPS logic makes it).  Both lanes
are started by the same pulse in the same clock domain, so they start in the same cycle.

The output word is gated: zero unless the lane is running and `enable` (TX_EN) is set.
"""
from migen import *
from litex.gen import LiteXModule
from litex.soc.cores.prbs import PRBSTX


def barrel80_40(lo, hi, s, sync, stages=2):
    """(Cat(lo, hi) >> s)[0:40], s in 0..39, as two pipeline stages: >> 8*(s >> 3), then >> (s & 7)."""
    a = Signal(48)
    s_lo = Signal(3)
    out = Signal(40)
    sync += [
        Case(s[3:6], {k: a.eq(Cat(lo, hi)[8 * k: 8 * k + 48]) for k in range(5)}),
        s_lo.eq(s[0:3]),
    ]
    sync += Case(s_lo, {k: out.eq(a[k: k + 40]) for k in range(8)})
    return out


class PatternPlayer(LiteXModule):
    """Ports (dp domain unless noted):
        k, r            pattern length N = 40 k + r (quasi-static: set while stopped); k >= 1
        q0, s0          start position (s0 < 40, q0 <= k)
        start           pulse: (re)start at (q0, s0)
        stop            pulse: stop (output zero)
        enable          TX_EN in the fabric
        mem_en          the pattern RAM's read enable (cores/memgate.py): low while the DCU's clock may be bad.  The
                        pattern source then sends zeros; PRBS, fixed words and the position go on
        source          0 pattern RAM, 1 PRBS (prbs_config 1/2/3 = 7/15/31), 2 fixed word, 3 zeros
        fixed           the fixed word (source 2)
        out             the 40-bit word to the DCU (bit 0 first on the wire)
        running, pos    playing; pattern position p = 40 q + s of `out`'s bit 0 (valid with running)
        wrap            pulse with the word whose bit 0 is pattern bit 0 (p == 0): the pattern marker
        period          pulse once a period at any start phase: with the first word whose position p is lower
                        than the word before's (the word after the one holding pattern bit 0, or that word when
                        bit 0 is its bit 0); the monitor's and TRIG OUT's period marker
        ram write port  sys domain: we, adr, dat_w (40 bits); dat_r reads back the addressed word
    """
    LATENCY = 8          # start pulse -> first word on `out` (dp cycles); measured and checked by sim/run_patplayer.py

    def __init__(self, depth):
        self.depth = depth
        aw = bits_for(depth - 1)
        self.k, self.r = Signal(aw, name="k"), Signal(6, name="r")
        self.q0, self.s0 = Signal(aw, name="q0"), Signal(6, name="s0")
        self.start, self.stop = Signal(name="start"), Signal(name="stop")
        self.enable = Signal()
        self.mem_en = Signal(reset=1)
        self.source = Signal(2)
        self.prbs_config = Signal(2)
        self.fixed = Signal(40)
        self.out = Signal(40)
        self.running = Signal()
        self.pos = Signal(aw + 6)
        self.wrap = Signal()
        self.period = Signal()
        # sys-side RAM port
        self.we, self.adr = Signal(name="we"), Signal(aw, name="adr")
        self.dat_w, self.dat_r = Signal(40, name="dat_w"), Signal(40, name="dat_r")

        # # #

        mem = Memory(40, depth, name="patmem")
        self.specials += mem
        wp = mem.get_port(write_capable=True, clock_domain="sys")
        rp = mem.get_port(clock_domain="dp", has_re=True, mode=READ_FIRST)     # its enable: never tied high (memgate.py)
        self.specials += wp, rp
        self.comb += rp.re.eq(self.mem_en)
        self.comb += [wp.adr.eq(self.adr), wp.dat_w.eq(self.dat_w), wp.we.eq(self.we), self.dat_r.eq(wp.dat_r)]

        # Stage A: the position sequence and the read address (word q+1) ---------------------------------------
        q, s = Signal(aw), Signal(6)
        run_a, first_a = Signal(), Signal()
        prime = Signal(3)             # priming: read word 0 into w0
        km1 = Signal(aw)
        s_ge_r = Signal()
        self.comb += [km1.eq(self.k - 1), s_ge_r.eq(s >= self.r)]
        wrapnow = Signal()
        self.comb += wrapnow.eq(((q == km1) & s_ge_r) | ((q == self.k) & ~s_ge_r))
        s_minus_r = Signal((7, True))
        self.comb += s_minus_r.eq(s - self.r)
        self.sync.dp += [
            If(self.stop,
                run_a.eq(0), prime.eq(0)
            ).Elif(self.start,
                prime.eq(1), run_a.eq(0), q.eq(self.q0), s.eq(self.s0)
            ).Elif(prime != 0,
                prime.eq(prime + 1),
                If(prime == 2, prime.eq(0), run_a.eq(1))
            ).Elif(run_a,
                If(wrapnow,
                    q.eq(0),
                    If(s_minus_r < 0, s.eq(s_minus_r + 40)).Else(s.eq(s_minus_r))
                ).Else(
                    q.eq(q + 1)
                )
            )
        ]
        # Read address: word 0 while priming, else word q+1.  The BRAM registers the address, so its data comes a
        # cycle later; then a register on the BRAM output (5.6 ns clock-to-out, CLAUDE_PCB.md section 9).
        # Priming: word 0 (cached in w0, the low word whenever q == 0), then word q0 (which becomes the first
        # window's low word through prev_hi); then word q+1 each cycle.
        self.comb += If(prime == 1, rp.adr.eq(0)).Elif(prime == 2, rp.adr.eq(q)).Else(rp.adr.eq(q + 1))
        run_b, first_b, s_b, pos_b = Signal(), Signal(), Signal(6), Signal(aw + 6)
        run_b2, first_b2, s_b2, pos_b2 = Signal(), Signal(), Signal(6), Signal(aw + 6)
        hi = Signal(40)
        w0 = Signal(40)
        prime_d = Signal(3)
        self.sync.dp += [
            run_b.eq(run_a & ~self.stop), first_b.eq(q == 0), s_b.eq(s), pos_b.eq(q * 40 + s),
            prime_d.eq(prime),
            hi.eq(rp.dat_r),
            run_b2.eq(run_b & ~self.stop), first_b2.eq(first_b), s_b2.eq(s_b), pos_b2.eq(pos_b),
            If(prime_d == 1, w0.eq(rp.dat_r)),       # word 0: addressed while prime == 1, on dat_r the cycle after
        ]
        # Stage C: the two words of the window; then the barrel shift in two stages ------------------------------
        lo = Signal(40)
        prev_hi = Signal(40)
        lo_c, hi_c, s_c, run_c, pos_c = Signal(40), Signal(40), Signal(6), Signal(), Signal(aw + 6)
        self.comb += lo.eq(Mux(first_b2, w0, prev_hi))
        self.sync.dp += [
            prev_hi.eq(hi),
            lo_c.eq(lo), hi_c.eq(hi), s_c.eq(s_b2), run_c.eq(run_b2 & ~self.stop), pos_c.eq(pos_b2),
        ]
        shifted = barrel80_40(lo_c, hi_c, s_c, self.sync.dp)
        run_e, pos_d, pos_e, run_d = Signal(), Signal(aw + 6), Signal(aw + 6), Signal()
        self.sync.dp += [run_d.eq(run_c & ~self.stop), pos_d.eq(pos_c),
                         run_e.eq(run_d & ~self.stop), pos_e.eq(pos_d)]

        # Sources and the gate ----------------------------------------------------------------------------------
        self.prbs = prbs = ClockDomainsRenamer("dp")(PRBSTX(40, reverse=True))
        self.comb += prbs.config.eq(self.prbs_config)
        word = Signal(40)
        self.comb += Case(self.source, {
            0: word.eq(shifted),
            1: word.eq(prbs.o),
            2: word.eq(self.fixed),
            3: word.eq(0),
        })
        play = Signal()
        mem_on = Signal(reset=1)
        self.sync.dp += mem_on.eq(self.mem_en)              # memory shut: zeros, not its last word over and over
        self.comb += play.eq(Mux(self.source == 0, run_e & mem_on, run_e | (self.source != 3)))
        self.sync.dp += [
            self.out.eq(Mux(play & self.enable, word, 0)),
            self.running.eq(run_e),
            self.pos.eq(pos_e),
            self.wrap.eq(run_e & (pos_e == 0)),
        ]
        pos_p, run_p = Signal(aw + 6), Signal()
        self.sync.dp += [pos_p.eq(pos_e), run_p.eq(run_e),
                         self.period.eq(run_e & run_p & (pos_e < pos_p))]
