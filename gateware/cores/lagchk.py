"""The loopback lag checker: is the received stream the transmitted stream, delayed by a whole number of bits?

The loopback (RX_SEL low: the RX mux takes the flip-flop's 20 ohm output tap) returns each lane's own bits,
retimed by the flip-flop, some L bits later.  This checker compares the received words with a history of the
words the lane sent (the player's output: any pattern, the PRBS, anything), so it needs no copy of the pattern
RAM and works for a pattern of any length.  It is rotation-tolerant in the sense of DroneChirp-TXR's
lb_checker.v: it finds the alignment by search, here over the loop delay, which is short (about 13 words).

    SEARCH  for lags L = 1, 2, 3, ... (W = (L - 1) div 40, sh = 40 (W + 1) - L): the expected word is bits
            sh .. sh+39 of {tx(t-W), tx(t-W-1)}; compare `m_words` received words; a candidate passes with at most
            `thresh` bit errors (normal) or at least 40 m_words - thresh (inverted: a polarity swap in the loop),
            and only if the received bits are 1/8 to 7/8 ones (a muted loop's zeros match zeros at every lag)
            A clear mismatch moves to the next lag after two words.  After a lock has been lost or restarted the
            search starts 2 bits below the last lag, so an eye-scan step that moves the lag by one re-locks within a
            few candidates.
    LOCKED  count bits, bit errors and errored words at the lag found; a block of 1024 words with more than a
            quarter of its bits wrong (a slip), or with under 1/16 or over 15/16 ones (a mute), drops back to SEARCH
The eye scan (firmware/eyescan.c) steps the MC100EP196B delay, re-searches, then counts.  The lag moving by one
bit between neighbouring error-free windows is the flip-flop taking the next bit: proof the scan crossed an eye.

All in dp.  Search time from lag 1: about 13 cycles a wrong lag (a 520-bit loop: 54 us at 125 MHz).
"""
from migen import *
from litex.gen import LiteXModule


def popcount(sync, v, width):
    """Registered popcount in two stages (8-bit groups, then their sum)."""
    groups = [v[i:i + 8] for i in range(0, width, 8)]
    parts = [Signal(4) for _ in groups]
    for g, p in zip(groups, parts):
        e = Constant(0, 4)
        for i in range(len(g)):
            e = e + g[i]
        sync += p.eq(e)
    total = Signal(bits_for(width))
    e = Constant(0, bits_for(width))
    for p in parts:
        e = e + p
    sync += total.eq(e)
    return total


class LagChecker(LiteXModule):
    def __init__(self, depth=64, m_words=16, thresh=2):
        self.tx = Signal(40)            # in: the word sent this cycle
        self.rx = Signal(40)            # in: the word received this cycle
        self.enable = Signal(reset=1)
        self.restart = Signal()         # pulse: search again
        self.clear = Signal()           # pulse: zero the counters
        self.state = Signal(2)          # 0 idle, 1 search, 2 locked
        self.inverted = Signal()
        self.lag = Signal(16)           # bits
        self.bits = Signal(48)
        self.errors = Signal(48)
        self.err_words = Signal(32)
        self.losses = Signal(16)
        self.searches = Signal(16)

        # # #

        aw = bits_for(depth - 1)
        mem = Memory(40, depth, name="lag_history")
        wp = mem.get_port(write_capable=True, clock_domain="dp")
        rp = mem.get_port(clock_domain="dp")
        self.specials += mem, wp, rp
        wptr = Signal(aw)
        W, sh = Signal(aw), Signal(6)
        self.sync.dp += wptr.eq(wptr + 1)
        self.comb += [wp.adr.eq(wptr), wp.dat_w.eq(self.tx), wp.we.eq(1),
                      rp.adr.eq(wptr - W)]           # read data next cycle: tx(t - W) aligned below
        # Align: rp.dat_r at cycle t is tx(t-1-W) written at cycle t-1-W... the constant pipeline offsets are
        # folded into the reported lag (LAG_OFFSET), measured in sim/run_lagchk.py.
        newer = Signal(40)
        older = Signal(40)
        rx_d = [Signal(40) for _ in range(4)]
        self.sync.dp += [newer.eq(rp.dat_r), older.eq(newer),
                         rx_d[0].eq(self.rx), rx_d[1].eq(rx_d[0]), rx_d[2].eq(rx_d[1]), rx_d[3].eq(rx_d[2])]
        # expected = bits sh .. sh+39 of Cat(older, newer): the barrel shift of patplayer, two stages.
        from cores.patplayer import barrel80_40
        sh_d = Signal(6)
        self.sync.dp += sh_d.eq(sh)
        exp = barrel80_40(older, newer, sh_d, self.sync.dp)
        diff = Signal(40)
        self.sync.dp += diff.eq(exp ^ rx_d[3])
        nerr = popcount(self.sync.dp, diff, 40)       # two more stages
        anyerr = Signal()
        anyerr_d = Signal()
        self.sync.dp += [anyerr.eq(diff != 0), anyerr_d.eq(anyerr)]

        ones = popcount(self.sync.dp, rx_d[3], 40)    # activity: a muted loop (all zeros) must not "lock"
        # Control.  Every decision compares REGISTERED sums with constants or registers (no adder feeds a compare
        # in the same cycle: CLAUDE_PCB.md section 31).  The candidate lag L = 40 (W + 1) - sh steps up one bit
        # at a time: sh 39 .. 0 within W, then W + 1.
        settle = Signal(4)
        acc = Signal(16)                      # errors over the words counted so far (registered)
        acc_p = Signal(16)                    # acc + thresh, kept in its own register
        acc1 = Signal(16)                     # ones over the same words
        lim = Signal(16)                      # 40 x words counted - thresh: below it, not an inverted match
        cnt = Signal(max=1025)
        blk = Signal(16)
        blk1 = Signal(17)
        full = 40 * m_words
        e = Signal(6)
        self.sync.dp += e.eq(Mux(self.inverted, 40 - nerr, nerr))     # one cycle behind nerr (and ones_d below)
        ones_d = Signal(6)
        self.sync.dp += ones_d.eq(ones)
        last_ok = Signal()                    # restart near the last lock (2 bits below it) instead of from 1
        def next_lag():
            return If(sh == 0,
                NextValue(sh, 39),
                If(W == depth - 2, NextValue(W, 0)).Else(NextValue(W, W + 1))
            ).Else(NextValue(sh, sh - 1))
        def new_candidate():
            return [NextValue(cnt, 0), NextValue(settle, 0), NextValue(acc, 0), NextValue(acc1, 0),
                    NextValue(lim, 0), NextValue(acc_p, thresh)]
        # The FSM runs in dp, with the pipeline it steers and reads (2026-11-26: it was in migen's default sys domain,
        # so in hardware W/sh crossed into dp and nerr/ones into sys unsynchronised, between unrelated clocks, and
        # it summed every other word; the testbenches clocked sys at exactly dp / 2 and hid it)
        self.fsm = fsm = ClockDomainsRenamer("dp")(FSM(reset_state="IDLE"))
        fsm.act("IDLE",
            If(self.enable,
                If(last_ok,
                    If(sh >= 38,
                        If(W == 0, NextValue(sh, 39)).Else(NextValue(W, W - 1), NextValue(sh, sh - 38)))
                    .Else(NextValue(sh, sh + 2))
                ).Else(NextValue(W, 0), NextValue(sh, 39)),
                *new_candidate(),
                NextState("SEARCH")))
        fsm.act("SEARCH",
            If(settle != 10,                       # the pipeline shows a new candidate within 9 cycles
                NextValue(settle, settle + 1)
            ).Elif(cnt != m_words,
                NextValue(acc, acc + nerr), NextValue(acc1, acc1 + ones), NextValue(cnt, cnt + 1),
                NextValue(lim, lim + 40), NextValue(acc_p, acc_p + nerr),
                # neither a match nor an inverted match after two words: next candidate at once
                If((cnt >= 2) & (acc > thresh) & (acc_p < lim), *new_candidate(), next_lag())
            ).Else(                                # all m_words in: judge on the registered sums
                *new_candidate(), NextValue(blk, 0), NextValue(blk1, 0),
                If((acc1 >= full // 8) & (acc1 <= full * 7 // 8) & (acc <= thresh),
                    NextValue(self.inverted, 0), NextValue(last_ok, 1), NextState("LOCKED")
                ).Elif((acc1 >= full // 8) & (acc1 <= full * 7 // 8) & (acc >= full - thresh),
                    NextValue(self.inverted, 1), NextValue(last_ok, 1), NextState("LOCKED")
                ).Else(next_lag())
            ),
            If(~self.enable | self.restart, NextState("IDLE"))
        )
        # LOCKED: blocks of 1024 words, judged at the block's end on the registered sums.
        lost = Signal()
        self.comb += lost.eq((cnt == 1023) & ((blk > 1024 * 10) | (blk1 < 1024 * 40 // 16) | (blk1 > 1024 * 40 * 15 // 16)))
        fsm.act("LOCKED",
            NextValue(blk, blk + e), NextValue(blk1, blk1 + ones_d), NextValue(cnt, cnt + 1),
            If(cnt == 1023, NextValue(cnt, 0), NextValue(blk, 0), NextValue(blk1, 0)),
            If(lost | ~self.enable | self.restart, NextState("IDLE"))
        )
        locked = Signal()
        self.comb += locked.eq(fsm.ongoing("LOCKED"))
        locked_d = Signal()
        self.sync.dp += [
            locked_d.eq(locked),
            If(self.clear,
                self.bits.eq(0), self.errors.eq(0), self.err_words.eq(0), self.losses.eq(0), self.searches.eq(0)
            ).Else(
                If(locked & locked_d,                  # e lags by a cycle: count from the second locked cycle
                    self.bits.eq(self.bits + 40),
                    self.errors.eq(self.errors + e),
                    If(e != 0, self.err_words.eq(self.err_words + 1)),
                ),
                If(locked & lost, self.losses.eq(self.losses + 1)),
                If(fsm.ongoing("IDLE") & self.enable, self.searches.eq(self.searches + 1)),
            )
        ]
        # x 40 as two shifts, registered: the comb product was a MULT18X18D between two carry chains, and dp's slowest path
        # (7.5 of 8 ns, the build of 2026-12-01).  Lag and state change together, one word (8 ns) after the lock.
        words = Signal(max=1024)
        self.comb += words.eq(W + 1)
        self.sync.dp += [
            self.state.eq(Mux(locked, 2, Mux(fsm.ongoing("SEARCH"), 1, 0))),
            self.lag.eq((words << 5) + (words << 3) - sh),
        ]
