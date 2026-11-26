"""The 125 MHz datapath: two pattern players, the timebase (count, PPS, start), the loopback lag checkers, and
the per-lane PPS phase registers.  Datapath is plain signals (for the testbenches); DatapathCSR wraps it for the
SoC, with every crossing explicit:
  * sys -> dp quasi-static controls: MultiReg (set them, then start)
  * sys -> dp pulses: PulseSynchronizer
  * dp -> sys values: a snapshot.  Writing SNAP copies every dp status value into shadow registers in one dp
    cycle and flips SNAP_SEQ; software waits for the flip, then reads a coherent, static set.
"""
from migen import *
from migen.genlib.cdc import MultiReg, PulseSynchronizer
from litex.gen import Reduce
from litex.gen import LiteXModule
from litex.soc.interconnect.csr import CSRStorage, CSRStatus, CSRField, CSR

from cores.patplayer import PatternPlayer
from cores.timing import Timebase
from cores.lagchk import LagChecker


class Lane(LiteXModule):
    """pin_invert: the board's P/N swap on this lane's TX pair (dc_platform.SERDES_INVERT), undone at the DCU's
    input only.  `tx` stays what the flip-flop receives (the lag checker's reference, the monitor's, the test-port
    mirror's); `tx_pins` goes to the DCU."""
    def __init__(self, depth, pin_invert=0):
        self.player = PatternPlayer(depth)
        self.lag = LagChecker()
        self.txpol = Signal()
        self.rxpol = Signal()
        self.pin_invert = int(bool(pin_invert))
        self.tx = Signal(40)          # what the flip-flop receives (the user's txpol applied)
        self.tx_pins = Signal(40)     # to the DCU: tx, inverted where the board swaps the pair
        self.rx_in = Signal(40)       # from the DCU
        self.rx = Signal(40)          # polarity applied
        self.comb += [
            self.tx.eq(self.player.out ^ Replicate(self.txpol, 40)),
            self.tx_pins.eq(self.tx ^ Replicate(self.pin_invert, 40)),
            self.rx.eq(self.rx_in ^ Replicate(self.rxpol, 40)),
            self.lag.tx.eq(self.tx), self.lag.rx.eq(self.rx),
        ]


class Datapath(LiteXModule):
    def __init__(self, depth, pps_pads=None, sim=False, tx_invert=(0, 0)):
        self.timebase = tb = Timebase(pps_pads, sim=sim)
        self.lanes = [Lane(depth, tx_invert[0]), Lane(depth, tx_invert[1])]
        self.lane0, self.lane1 = self.lanes
        self.enable = Signal()        # TX_EN in the fabric (dp)
        for ln in self.lanes:
            self.comb += [ln.player.start.eq(tb.startctl.start), ln.player.stop.eq(tb.startctl.stop),
                          ln.player.enable.eq(self.enable)]
        # Phase registers: at each PPS edge, each lane's position and running flag, and the count, all taken in
        # the detection cycle.
        self.at_pps = []
        for e in tb.edges:
            rec = dict(det_count=Signal(48), pos=[Signal(20), Signal(20)], running=Signal(2))
            self.sync.dp += If(e.edge,
                rec["det_count"].eq(tb.count),
                rec["pos"][0].eq(self.lanes[0].player.pos), rec["pos"][1].eq(self.lanes[1].player.pos),
                rec["running"].eq(Cat(self.lanes[0].player.running, self.lanes[1].player.running)))
            self.at_pps.append(rec)
        self.marker = Signal()
        self.sync.dp += self.marker.eq(self.lanes[0].player.wrap)
        # A lane plays data: its pattern runs, or it sources a PRBS or a fixed word (the TX_EN interlock, podio.py)
        self.active = Signal()
        self.sync.dp += self.active.eq(Reduce("OR", [ln.player.running | (ln.player.source == 1) |
                                                     (ln.player.source == 2) for ln in self.lanes]))


class Snapshot(LiteXModule):
    """dp values -> static shadow copies readable from sys, on request."""
    def __init__(self):
        self.request = CSR()
        self.seq = CSRStatus(8, description="Increments when a snapshot has been taken.")
        self._items = []
        self.ps = PulseSynchronizer("sys", "dp")
        self.comb += self.ps.i.eq(self.request.re)
        self.seq_dp = Signal(8)
        self.specials += MultiReg(self.seq_dp, self.seq.status)
        self.sync.dp += If(self.ps.o, self.seq_dp.eq(self.seq_dp + 1))

    def add(self, sig):
        shadow = Signal(len(sig))
        self.sync.dp += If(self.ps.o, shadow.eq(sig))
        return shadow


class DatapathCSR(LiteXModule):
    def __init__(self, depth, pps_pads, tx_en, tx_invert=(0, 0)):
        """tx_en: the sys-domain TX_EN request (PodIO), which also gates the players here.  tx_invert: the board's
        P/N swaps on the lanes' TX pairs (dc_platform.SERDES_INVERT), undone at the DCU's inputs."""
        self.dp = d = Datapath(depth, pps_pads, tx_invert=tx_invert)
        self.depth = depth
        tb = d.timebase

        # Global control ---------------------------------------------------------------------------------------
        inv = (int(bool(tx_invert[0])) << 16) | (int(bool(tx_invert[1])) << 17)
        self._info = CSRStatus(32, reset=depth | inv, description="[15:0] pattern RAM depth in 40-bit words; "
                               "[16], [17]: lane 0's, lane 1's TX inverted at the DCU (the board swaps the pair).")
        self._control = CSRStorage(fields=[
            CSRField("arm", size=1, offset=1, pulse=True, description="Arm a start of both players."),
            CSRField("stop", size=1, offset=2, pulse=True, description="Stop both players (and disarm)."),
            CSRField("mode", size=2, offset=4, description="Start: 0 at once, 1 GPSDO PPS, 2 F9P TIMEPULSE, 3 count."),
            CSRField("pps_clear", size=2, offset=8, pulse=True, description="Clear PPS edge counts / intervals."),
            CSRField("pps_falling", size=2, offset=12, description="Take falling edges (per input)."),
        ])
        self._target = CSRStorage(48, description="Start mode 3: the dp count to start at.")
        self._holdoff = CSRStorage(32, reset=125000, description="PPS hold-off after an edge, dp cycles.")
        ctl = self._control.fields
        en, mode, falling, target, holdoff = Signal(), Signal(2), Signal(2), Signal(48), Signal(32)
        self.specials += [MultiReg(tx_en, en, "dp"), MultiReg(ctl.mode, mode, "dp"),
                          MultiReg(ctl.pps_falling, falling, "dp"), MultiReg(self._target.storage, target, "dp"),
                          MultiReg(self._holdoff.storage, holdoff, "dp")]
        self.comb += [d.enable.eq(en), tb.startctl.mode.eq(mode), tb.startctl.target.eq(target)]
        for i, e in enumerate(tb.edges):
            self.comb += [e.falling.eq(falling[i]), e.holdoff.eq(holdoff)]
        pulses = {}
        for name, sig in [("arm", ctl.arm), ("stop", ctl.stop), ("pc0", ctl.pps_clear[0]), ("pc1", ctl.pps_clear[1])]:
            ps = PulseSynchronizer("sys", "dp")
            setattr(self.submodules, f"ps_{name}", ps)
            self.comb += ps.i.eq(sig)
            pulses[name] = ps.o
        self.comb += [tb.startctl.arm.eq(pulses["arm"]), tb.startctl.cancel.eq(pulses["stop"]),
                      tb.edges[0].clear.eq(pulses["pc0"]), tb.edges[1].clear.eq(pulses["pc1"])]

        # Pattern RAM access (sys): ADDR = [16] lane, [13:0] word; DATA0 bits 0-31, then DATA1 bits 32-39 writes
        # the word and increments ADDR.  RDATA0/1 read the word at ADDR.
        self._pat_addr = CSRStorage(17, description="[16] lane, [13:0] word: where the next PAT_DATA1 write goes, and "
                                                    "what PAT_RDATA reads.")
        self._pat_data0 = CSRStorage(32, description="Bits 0-31 of the next word (bit 0 first on the wire).")
        self._pat_data1 = CSRStorage(8, description="Bits 32-39: writing it writes the word and increments the address.")
        self._pat_rdata0 = CSRStatus(32, description="Bits 0-31 of the word at PAT_ADDR.")
        self._pat_rdata1 = CSRStatus(8, description="Bits 32-39 of the word at PAT_ADDR.")
        lane_sel = self._pat_addr.storage[16]
        adr = Signal(14)          # loaded by a write of ADDR (its re comes the cycle after, storage then valid)
        self.sync += If(self._pat_addr.re, adr.eq(self._pat_addr.storage[:14])).Elif(self._pat_data1.re, adr.eq(adr + 1))
        for i, ln in enumerate(d.lanes):
            self.comb += [ln.player.adr.eq(adr), ln.player.dat_w.eq(Cat(self._pat_data0.storage, self._pat_data1.storage)),
                          ln.player.we.eq(self._pat_data1.re & (lane_sel == i))]
        self.comb += [
            self._pat_rdata0.status.eq(Mux(lane_sel, d.lanes[1].player.dat_r[:32], d.lanes[0].player.dat_r[:32])),
            self._pat_rdata1.status.eq(Mux(lane_sel, d.lanes[1].player.dat_r[32:], d.lanes[0].player.dat_r[32:])),
        ]

        # Per-lane controls -----------------------------------------------------------------------------------
        for i, ln in enumerate(d.lanes):
            p = ln.player
            c = CSRStorage(fields=[
                CSRField("source", size=2, description="0 pattern RAM, 1 PRBS, 2 fixed word, 3 zeros."),
                CSRField("prbs", size=2, offset=2, description="PRBS 1: 7, 2: 15, 3: 31."),
                CSRField("txpol", size=1, offset=4), CSRField("rxpol", size=1, offset=5),
                CSRField("lag_enable", size=1, offset=8, reset=1),
                CSRField("lag_restart", size=1, offset=9, pulse=True),
                CSRField("lag_clear", size=1, offset=10, pulse=True),
            ], name=f"lane{i}_control")
            length = CSRStorage(fields=[CSRField("k", size=14), CSRField("r", size=6, offset=16)],
                                name=f"lane{i}_length", description="N = 40 k + r bits (k >= 1); RAM holds k + 2 words.")
            start = CSRStorage(fields=[CSRField("q0", size=14), CSRField("s0", size=6, offset=16)],
                               name=f"lane{i}_start", description="Start phase p0 = 40 q0 + s0.")
            fixed = CSRStorage(40, name=f"lane{i}_fixed")
            setattr(self, f"_lane{i}_control", c)
            setattr(self, f"_lane{i}_length", length)
            setattr(self, f"_lane{i}_start", start)
            setattr(self, f"_lane{i}_fixed", fixed)
            cf = c.fields
            for src, dst in [(cf.source, p.source), (cf.prbs, p.prbs_config), (cf.txpol, ln.txpol),
                             (cf.rxpol, ln.rxpol), (cf.lag_enable, ln.lag.enable),
                             (length.fields.k, p.k), (length.fields.r, p.r), (start.fields.q0, p.q0),
                             (start.fields.s0, p.s0), (fixed.storage, p.fixed)]:
                self.specials += MultiReg(src, dst, "dp")
            for name, sig, dst in [("restart", cf.lag_restart, ln.lag.restart), ("clear", cf.lag_clear, ln.lag.clear)]:
                ps = PulseSynchronizer("sys", "dp")
                setattr(self.submodules, f"ps_lane{i}_{name}", ps)
                self.comb += [ps.i.eq(sig), dst.eq(ps.o)]

        # Status: one snapshot of everything ------------------------------------------------------------------
        self.snap = snap = Snapshot()
        def status(name, sig, desc=""):
            s = CSRStatus(len(sig), name=name, description=desc)
            setattr(self, "_" + name, s)
            self.comb += s.status.eq(snap.add(sig))
        status("count", tb.count, "dp cycles since the DCU came up: RX/TX sample 40 x count.")
        sc = tb.startctl
        status("start_state", Cat(sc.armed, d.lanes[0].player.running, d.lanes[1].player.running), "[0] armed, [1] [2] lanes running")
        status("start_count", sc.start_count, "dp count of the last start pulse (first word LATENCY cycles later).")
        status("n_starts", sc.n_starts)
        for j, (e, nm) in enumerate(zip(tb.edges, ["gpsdo", "f9p"])):
            rec = d.at_pps[j]
            status(f"pps_{nm}_edge", Cat(e.quarter, e.edge_count), "[1:0] quarter (2 ns), [49:2] dp count of the edge")
            status(f"pps_{nm}_interval", e.interval, "quarter cycles between the last two edges")
            status(f"pps_{nm}_n", e.n_edges)
            status(f"pps_{nm}_level", e.level)
            status(f"pps_{nm}_det", rec["det_count"], "dp count when the edge was detected")
            status(f"pps_{nm}_pos0", Cat(rec["pos"][0], rec["running"][0]), "lane 0 position at detection, [20] running")
            status(f"pps_{nm}_pos1", Cat(rec["pos"][1], rec["running"][1]), "lane 1 position at detection, [20] running")
        for i, ln in enumerate(d.lanes):
            lg = ln.lag
            status(f"lane{i}_pos", Cat(ln.player.pos, ln.player.running), "position now, [20] running")
            status(f"lane{i}_lag", Cat(lg.lag, lg.state, lg.inverted), "[15:0] lag (bits), [17:16] 0 idle 1 search 2 locked, [18] inverted")
            status(f"lane{i}_bits", lg.bits)
            status(f"lane{i}_errors", lg.errors)
            status(f"lane{i}_errwords", lg.err_words)
            status(f"lane{i}_events", Cat(lg.losses, lg.searches), "[15:0] lock losses, [31:16] searches")
