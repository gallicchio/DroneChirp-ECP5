"""PPS sampling, the free-running sample counter, and the start of both pattern players.

Time in the datapath is the dp cycle count `count` (48 bits, 125 MHz at 5 Gb/s): TX word `count` carries line
bits 40 count .. 40 count + 39, and in rx_clock="tx" mode RX word `count` carries RX samples 40 count .. +39 (each
plus a fixed latency).  So `count` IS the free-running sample counter of both directions, in 40-sample units.

Each PPS input is sampled four times a dp cycle (2 ns apart at 5 Gb/s: an IDDRX1F on the 250 MHz dp_full clock,
PPSSampler); PPSEdge finds rising edges in that stream:
  * an edge is a 0 -> 1 step whose next `confirm` cycles are all high (rejects glitches shorter than that);
  * after an edge, nothing is taken for `holdoff` cycles (ringing; default 1 ms);
  * its time is `count` of the cycle holding the step (`edge_count`) and the sample index of the first high
    sample in it (`quarter`, 0-3): edge at RX sample 40 edge_count + 10 quarter, give or take the sampler's fixed
    latency (SAMPLER_LATENCY dp cycles, a constant of the build).
Latched at every edge, per input: the edge's count and quarter, the interval since the previous edge (in quarter
cycles: 500,000,000 for one second at 5 Gb/s), the number of edges, and each lane's pattern position on the
player output in the cycle the edge is detected (`pos_at_det`, with `det_count`, so the position at the edge is
pos_at_det - 40 (det_count - edge_count) mod N).

StartControl arms a start of BOTH players in the same cycle: at once, at the next edge of either PPS input, or
when `count` reaches a target.  `start_count` records the cycle of the start pulse: the first word (pattern
position p0) leaves the player PatternPlayer.LATENCY cycles later.
"""
from migen import *
from migen.genlib.cdc import MultiReg
from litex.gen import LiteXModule


class PPSSampler(LiteXModule):
    """pad -> `samples` (4 bits per dp cycle, bit 0 earliest).  IDDRX1F on dp_full (Q0 rising, Q1 falling edge),
    two dp_full registers against metastability, then pairs of dp_full words into one dp word (the toggle phase
    detection of liteiclink's RX gearbox).  sim=True: `samples` is an input (the testbench drives it)."""
    LATENCY = 4      # dp cycles from the pad to `samples` (approximate; a constant of the build)

    def __init__(self, pad=None, sim=False):
        self.samples = Signal(4)
        if sim:
            return
        q0, q1 = Signal(), Signal()
        self.specials += Instance("IDDRX1F", i_D=pad, i_SCLK=ClockSignal("dp_full"), i_RST=0, o_Q0=q0, o_Q1=q1)
        s1, s2 = Signal(2), Signal(2)
        prev = Signal(2)
        toggle, toggle_r, toggle_d = Signal(), Signal(), Signal()
        word = Signal(4)
        self.sync.dp_full += [s1.eq(Cat(q0, q1)), s2.eq(s1), prev.eq(s2),
                              toggle_r.eq(toggle), toggle_d.eq(toggle_r),
                              If(toggle_r != toggle_d, word.eq(Cat(prev, s2)))]
        self.sync.dp += [toggle.eq(~toggle), self.samples.eq(word)]


class PPSEdge(LiteXModule):
    def __init__(self, count, confirm=4, holdoff_default=125000):
        self.samples = Signal(4)                  # in, dp
        self.holdoff = Signal(32, reset=holdoff_default)
        self.falling = Signal()                   # take falling edges instead
        self.clear = Signal()                     # pulse: zero the edge count and interval
        self.edge = Signal()                      # out: pulse in the detection cycle
        self.edge_count = Signal(48)
        self.quarter = Signal(2)
        self.interval = Signal(40)                # in quarter cycles
        self.n_edges = Signal(32)
        self.level = Signal()

        # # #

        x = Signal(4)
        self.comb += x.eq(Mux(self.falling, ~self.samples, self.samples))
        last = Signal()                           # the last sample of the previous word
        cand, cand_count, cand_q = Signal(), Signal(48), Signal(2)
        conf = Signal(max=confirm + 2)
        hold = Signal(32)
        prev_tq = Signal(50)
        first_one = Signal(2)
        step = Signal()
        self.comb += [
            step.eq(~last & (x != 0)),
            If(x[0], first_one.eq(0)).Elif(x[1], first_one.eq(1)).Elif(x[2], first_one.eq(2)).Else(first_one.eq(3)),
        ]
        have_prev = Signal()
        tq = Signal(50)
        self.comb += tq.eq(Cat(cand_q, cand_count))
        self.sync.dp += [
            last.eq(x[3]),
            self.level.eq(x[3]),
            self.edge.eq(0),
            If(hold != 0, hold.eq(hold - 1)),
            If(self.clear, self.n_edges.eq(0), have_prev.eq(0), self.interval.eq(0)),
            If(cand,
                If(x != 0b1111,
                    cand.eq(0)                                      # a glitch: not high long enough
                ).Elif(conf == confirm - 1,
                    cand.eq(0),
                    self.edge.eq(1),
                    self.edge_count.eq(cand_count), self.quarter.eq(cand_q),
                    If(have_prev, self.interval.eq(tq - prev_tq)),
                    prev_tq.eq(tq), have_prev.eq(1),
                    self.n_edges.eq(self.n_edges + 1),
                    hold.eq(self.holdoff),
                ).Else(conf.eq(conf + 1))
            ).Elif(step & (hold == 0),
                cand.eq(1), conf.eq(0), cand_count.eq(count), cand_q.eq(first_one),
            )
        ]


class StartControl(LiteXModule):
    """mode: 0 at once, 1 next GPSDO PPS edge, 2 next F9P TIMEPULSE edge, 3 when count == target.

    Mode 3's 48-bit compare is registered (2026-11-26: it was the 45F's dp critical path, count -> compare -> armed).
    It is made one cycle early: `count_p1` holds count + 1 (loaded with count + 2), and `hit` registers
    count_p1 == target, i.e. count == target - 1 (48-bit, modular).  So in each cycle `hit` is exactly the old
    combinational count == target, the counter's wrap and target 0 included, given what Timebase guarantees:
      * `count` advances by exactly 1 every dp cycle (never loaded) and resets to 0, in this module's domain and
        reset (count_p1 resets to 1 with it);
      * `target` was the same in the previous cycle (it comes from a CSR through a MultiReg and is set before the
        arm: a change in the very cycle before the hit would be seen one cycle late).
    sim/run_startctl.py checks it cycle for cycle against the old compare."""
    def __init__(self, count, pps_edges):
        self.arm = Signal()          # in, dp: pulse
        self.cancel = Signal()       # in, dp: pulse (also stops the players)
        self.mode = Signal(2)
        self.target = Signal(48)
        self.start = Signal()        # out: one pulse to both players
        self.stop = Signal()
        self.armed = Signal()
        self.start_count = Signal(48)
        self.n_starts = Signal(16)

        fire = Signal()
        count_p1 = Signal(48, reset=1)            # count + 1, as a register (count resets to 0)
        hit = Signal()                            # count == target in this cycle, compared one cycle early
        self.sync.dp += [count_p1.eq(count + 2), hit.eq(count_p1 == self.target)]
        self.comb += Case(self.mode, {
            0: fire.eq(1),
            1: fire.eq(pps_edges[0]),
            2: fire.eq(pps_edges[1]),
            3: fire.eq(hit),
        })
        self.sync.dp += [
            self.start.eq(0), self.stop.eq(0),
            If(self.cancel,
                self.armed.eq(0), self.stop.eq(1)
            ).Elif(self.arm,
                self.armed.eq(1)
            ).Elif(self.armed & fire,
                self.armed.eq(0), self.start.eq(1),
                self.start_count.eq(count), self.n_starts.eq(self.n_starts + 1)
            )
        ]


class Timebase(LiteXModule):
    """The count, the two PPS inputs, and the start control (dp domain)."""
    def __init__(self, pads=None, sim=False):
        self.count = Signal(48)
        self.sync.dp += self.count.eq(self.count + 1)
        self.samplers = []
        self.edges = []
        for name in ("gpsdo", "f9p"):
            smp = PPSSampler(None if sim else getattr(pads, name), sim=sim)
            e = PPSEdge(self.count)
            self.comb += e.samples.eq(smp.samples)
            setattr(self.submodules, f"sampler_{name}", smp)
            setattr(self.submodules, f"edge_{name}", e)
            self.samplers.append(smp)
            self.edges.append(e)
        self.startctl = StartControl(self.count, [e.edge for e in self.edges])
