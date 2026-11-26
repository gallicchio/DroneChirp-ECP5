"""RX capture: each GNSS sampler lane's raw bits into the SDRAM, in bursts.

Per lane (dp domain): keep one sample in `decim` (decim divides 40: 1, 2, 4, 5, 8, 10, 20, 40), pack the kept
samples into 40-bit words, oldest in bit 0, and push them into an asynchronous FIFO (block RAM) to sys.  In sys, a
40 -> 80 -> 16-bit stream converter feeds a LiteDRAM DMA writer on its own crossbar port.  So the SDRAM region
holds the kept samples as one bit stream, LSB first: kept sample i at byte i // 8, bit i % 8 of the region, and
kept sample i is RX sample 40 start_count + decim * i (start_count latched by the trigger, timing.py).

The SDRAM takes about 0.85 Gb/s (16 bits at 62.5 MHz, less refresh and turnarounds).  So:
  * decim = 1 (5 GS/s, both lanes 10 Gb/s) is a burst into the FIFO: about `fifo_depth` words a lane;
  * decim = 20 (250 MS/s; GNSS L1 1559-1606 MHz lands at 59-106 MHz, inside one Nyquist zone) streams both lanes
    continuously until the region is full.
A FIFO overflow ends the capture with `overflow` set; the words before it are intact.

Trigger (shared by the two lanes, so they start in the same dp cycle): 0 now, 1 next GPSDO PPS edge, 2 next F9P
TIMEPULSE edge, 3 when count == target.
"""
from migen import *
from migen.genlib.cdc import MultiReg, PulseSynchronizer
from litex.gen import LiteXModule
from litex.soc.interconnect import stream
from litex.soc.interconnect.csr import CSRStorage, CSRStatus, CSRField

DECIMS = [1, 2, 4, 5, 8, 10, 20, 40]


class Packer(LiteXModule):
    """dp: take bits 0, d, 2d, ... of each 40-bit word (40/d bits), pack them into 40-bit words."""
    def __init__(self):
        self.sink = Signal(40)
        self.decim_sel = Signal(3)        # index into DECIMS
        self.run = Signal()               # packing (clears the partial word when low)
        self.valid = Signal()
        self.data = Signal(40)

        # # #

        buf = Signal(40)
        fill = Signal(6)
        for i, d in enumerate(DECIMS):
            w = 40 // d
            kept = Cat(*[self.sink[j * d] for j in range(w)])
            # shift right by w, new bits at the top: after 40/w cycles the oldest bits are in bit 0
            new = Cat(buf[w:], kept) if w < 40 else kept
            self.sync.dp += If(self.decim_sel == i,
                If(~self.run,
                    fill.eq(0)
                ).Else(
                    buf.eq(new),
                    If(fill + w == 40, fill.eq(0)).Else(fill.eq(fill + w)),
                )
            )
        last = Signal()
        self.comb += last.eq(Array([fill + (40 // d) == 40 for d in DECIMS])[self.decim_sel])
        valid = Signal()
        self.sync.dp += valid.eq(self.run & last)
        self.comb += [self.valid.eq(valid), self.data.eq(buf)]


class CaptureLane(LiteXModule):
    """dp front end + async FIFO + sys back end (converter + DMA writer)."""
    def __init__(self, port, fifo_depth=2048):
        self.rx = Signal(40)              # dp
        self.decim_sel = Signal(3)        # dp (quasi-static)
        self.run = Signal()               # dp: capturing
        self.words_dp = Signal(32)        # dp: words pushed
        self.overflow = Signal()          # dp: sticky until the next arm
        self.clear = Signal()             # dp pulse

        # sys side
        self.base = Signal(32)            # byte address in SDRAM (port address = base / 2)
        self.dma_words = Signal(32)       # 16-bit beats written
        self.idle = Signal()

        # # #

        self.packer = packer = Packer()
        self.comb += [packer.sink.eq(self.rx), packer.decim_sel.eq(self.decim_sel), packer.run.eq(self.run)]
        # the word source: the raw packer, or (src = 1) a DDC's packed 4-bit I/Q words (cores/ddc.py)
        self.src = Signal()
        self.alt_valid, self.alt_data = Signal(), Signal(40)
        self.word_valid, word_data = Signal(), Signal(40)
        self.comb += [
            self.word_valid.eq(Mux(self.src, self.alt_valid & self.run, packer.valid)),
            word_data.eq(Mux(self.src, self.alt_data, packer.data)),
        ]
        self.fifo = fifo = ClockDomainsRenamer({"write": "dp", "read": "sys"})(
            stream.AsyncFIFO([("data", 40)], fifo_depth, buffered=True))
        self.comb += [fifo.sink.valid.eq(self.word_valid & ~self.overflow), fifo.sink.data.eq(word_data)]
        self.sync.dp += [
            If(self.clear, self.overflow.eq(0), self.words_dp.eq(0)
            ).Else(
                If(self.word_valid & ~fifo.sink.ready, self.overflow.eq(1)),
                If(self.word_valid & fifo.sink.ready & ~self.overflow, self.words_dp.eq(self.words_dp + 1)),
            )
        ]
        self.up = up = stream.Converter(40, 80)
        self.down = down = stream.Converter(80, 16)
        self.comb += [fifo.source.connect(up.sink), up.source.connect(down.sink)]
        from litedram.frontend.dma import LiteDRAMDMAWriter
        self.dma = dma = LiteDRAMDMAWriter(port, fifo_depth=16, fifo_buffered=True)
        adr = Signal(32)
        clear_sys = Signal()
        self.clear_sys = clear_sys
        self.sync += [
            If(clear_sys, adr.eq(0), self.dma_words.eq(0)
            ).Elif(dma.sink.valid & dma.sink.ready, adr.eq(adr + 1), self.dma_words.eq(self.dma_words + 1))
        ]
        self.comb += [
            dma.sink.valid.eq(down.source.valid),
            down.source.ready.eq(dma.sink.ready),
            dma.sink.address.eq(self.base[1:] + adr),
            dma.sink.data.eq(down.source.data),
            self.idle.eq(~fifo.source.valid & ~up.source.valid & ~down.source.valid),
        ]


class Capture(LiteXModule):
    """Both lanes, the shared trigger, and the CSRs (sys)."""
    def __init__(self, ports, count, pps_edges, fifo_depth=2048):
        self.rx = [Signal(40), Signal(40)]
        self.mon_rx = Signal(40)          # dp: the monitor sampler's stream (DCU1 ch0), lane 1's alternative
        self.lanes = []
        for i, p in enumerate(ports):
            ln = CaptureLane(p, fifo_depth)
            setattr(self.submodules, f"lane{i}", ln)
            if i == 0:
                self.comb += ln.rx.eq(self.rx[0])
            else:
                self._mon = Signal()
                self.comb += ln.rx.eq(Mux(self._mon, self.mon_rx, self.rx[1]))
            self.lanes.append(ln)

        self._control = CSRStorage(fields=[
            CSRField("arm", size=1, pulse=True, description="Arm a capture (clears the counters)."),
            CSRField("abort", size=1, offset=1, pulse=True),
            CSRField("trigger", size=2, offset=4, description="0 now, 1 GPSDO PPS, 2 F9P TIMEPULSE, 3 count == target."),
            CSRField("lanes", size=2, offset=8, reset=0b11, description="Lanes to capture."),
            CSRField("decim", size=3, offset=12, description="Index into 1, 2, 4, 5, 8, 10, 20, 40."),
            CSRField("source", size=1, offset=16, description="0 raw samples (decimated), 1 the DDCs' 4-bit I/Q."),
            CSRField("mon", size=1, offset=17, description="Lane 1 captures the monitor sampler (DCU1 ch0 RX) "
                                                           "instead of RX lane 1: the in-flight monitor's snapshots."),
        ])
        self._words = CSRStorage(32, description="40-bit words to capture per lane.")
        self._target = CSRStorage(48, description="Trigger 3: dp count to start at.")
        self._base0 = CSRStorage(32, description="Lane 0 SDRAM byte address (bus address minus main RAM base).")
        self._base1 = CSRStorage(32, description="Lane 1 SDRAM byte address.")
        self._status = CSRStatus(fields=[
            CSRField("armed", size=1), CSRField("running", size=1, offset=1), CSRField("done", size=1, offset=2),
            CSRField("overflow", size=2, offset=4), CSRField("idle", size=2, offset=8),
        ])
        self._start_count = CSRStatus(48, description="dp count of the first captured word (sample 40 x count).")
        self._dma0 = CSRStatus(32, description="16-bit beats written, lane 0.")
        self._dma1 = CSRStatus(32, description="16-bit beats written, lane 1.")

        # dp control: quasi-static values through MultiReg, pulses through PulseSynchronizer
        decim, trig, lanes, words, target = Signal(3), Signal(2), Signal(2), Signal(32), Signal(48)
        src = Signal()
        self.specials += [
            MultiReg(self._control.fields.source, src, "dp"),
            MultiReg(self._control.fields.mon, self._mon, "dp"),
            MultiReg(self._control.fields.decim, decim, "dp"),
            MultiReg(self._control.fields.trigger, trig, "dp"),
            MultiReg(self._control.fields.lanes, lanes, "dp"),
            MultiReg(self._words.storage, words, "dp"),
            MultiReg(self._target.storage, target, "dp"),
        ]
        self.ps_arm = ps_arm = PulseSynchronizer("sys", "dp")
        self.ps_abort = ps_abort = PulseSynchronizer("sys", "dp")
        self.comb += [ps_arm.i.eq(self._control.fields.arm), ps_abort.i.eq(self._control.fields.abort)]

        armed, running, done = Signal(), Signal(), Signal()
        start_count = Signal(48)
        n = Signal(32)
        fire = Signal()
        self.comb += Case(trig, {0: fire.eq(1), 1: fire.eq(pps_edges[0]), 2: fire.eq(pps_edges[1]),
                                 3: fire.eq(count == target)})
        # `n` counts packed words of lane 0 (both lanes pack in step): run until `words` are out.
        any_valid = Signal()
        self.comb += any_valid.eq(self.lanes[0].word_valid | self.lanes[1].word_valid)
        for ln in self.lanes:
            self.comb += ln.src.eq(src)
        self.sync.dp += [
            If(ps_abort.o,
                armed.eq(0), running.eq(0)
            ).Elif(ps_arm.o,
                armed.eq(1), running.eq(0), done.eq(0), n.eq(0)
            ).Elif(armed & fire,
                armed.eq(0), running.eq(1), start_count.eq(count)
            ).Elif(running,
                If(any_valid, n.eq(n + 1)),
                If(any_valid & (n == words - 1), running.eq(0), done.eq(1))
            )
        ]
        for i, ln in enumerate(self.lanes):
            run_r, clr_r = Signal(), Signal()          # registered: they fan out to 40-bit packers (timing)
            self.sync.dp += [run_r.eq(running & lanes[i]), clr_r.eq(ps_arm.o)]
            self.comb += [ln.decim_sel.eq(decim), ln.run.eq(run_r), ln.clear.eq(clr_r)]
        self.comb += [
            self.lanes[0].base.eq(self._base0.storage), self.lanes[1].base.eq(self._base1.storage),
            self.lanes[0].clear_sys.eq(self._control.fields.arm), self.lanes[1].clear_sys.eq(self._control.fields.arm),
        ]
        # status back to sys (single bits: MultiReg; start_count is stable while read: captured at the trigger)
        st = Signal(7)
        self.specials += MultiReg(Cat(armed, running, done, self.lanes[0].overflow, self.lanes[1].overflow), st)
        self.comb += [
            self._status.fields.armed.eq(st[0]), self._status.fields.running.eq(st[1]),
            self._status.fields.done.eq(st[2]), self._status.fields.overflow.eq(st[3:5]),
            self._status.fields.idle.eq(Cat(self.lanes[0].idle, self.lanes[1].idle)),
            self._start_count.status.eq(start_count),
            self._dma0.status.eq(self.lanes[0].dma_words), self._dma1.status.eq(self.lanes[1].dma_words),
        ]
