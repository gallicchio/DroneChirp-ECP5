#!/usr/bin/env python3
"""Simulate the RX capture path (cores/capture.py CaptureLane: packer, asynchronous FIFO dp -> sys, 40 -> 80 -> 16-bit
converters, LiteDRAM DMA writer) in Icarus, with a model of a 16-bit LiteDRAM native write port that stalls now and
then (as the controller does around refresh and other ports' bursts).

For every decimation (1, 2, 4, 5, 8, 10, 20, 40) and both sources (raw samples; the DDC's words, here any 40-bit
words), the SDRAM image must be the kept samples as one bit stream, LSB first: kept sample i at byte i // 8,
bit i % 8 from the lane's base address, with nothing lost, repeated or reordered; and a burst too long for the
FIFO at decim 1 with the port stalled must stop with `overflow` set and every word before the overflow intact.
"""
import os, random, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
GW = os.path.normpath(os.path.join(HERE, ".."))
sys.path.insert(0, GW)
OUT = os.path.join(GW, "build", "sim", "capture")
NRX = 4000
FIFO = 256


def build():
    from migen import Module, Signal
    from migen.fhdl.verilog import convert
    from litedram.common import LiteDRAMNativePort
    from cores.capture import CaptureLane
    port = LiteDRAMNativePort("write", address_width=24, data_width=16)
    w = Module()
    w.submodules.ln = ln = CaptureLane(port, fifo_depth=FIFO)
    ios = []
    def inp(n, s):
        x = Signal(len(s), name=n); w.comb += s.eq(x); ios.append(x)
    def out(n, s):
        x = Signal(len(s), name=n); w.comb += x.eq(s); ios.append(x)
    inp("rx", ln.rx); inp("decim_sel", ln.decim_sel); inp("run", ln.run); inp("clear", ln.clear)
    inp("clear_sys", ln.clear_sys); inp("base", ln.base); inp("src", ln.src)
    inp("alt_valid", ln.alt_valid); inp("alt_data", ln.alt_data)
    out("overflow", ln.overflow); out("words_dp", ln.words_dp); out("dma_words", ln.dma_words); out("idle", ln.idle)
    out("cmd_valid", port.cmd.valid); inp("cmd_ready", port.cmd.ready); out("cmd_addr", port.cmd.addr)
    out("cmd_we", port.cmd.we)
    out("wdata_valid", port.wdata.valid); inp("wdata_ready", port.wdata.ready); out("wdata_data", port.wdata.data)
    os.makedirs(OUT, exist_ok=True)
    convert(w, ios=set(ios), name="capwrap").write(os.path.join(OUT, "capwrap.v"))
    tb = os.path.join(OUT, "tb_capture.v")
    open(tb, "w").write(f"""`timescale 1ns/1ps
module tb;
  reg sys_clk = 0, dp_clk = 0, sys_rst = 1, dp_rst = 1;
  always #8 sys_clk = ~sys_clk;
  always #4 dp_clk = ~dp_clk;
  reg [39:0] rxw [0:{NRX - 1}];
  reg [39:0] rx = 0; reg [2:0] decim_sel = 0; reg run = 0, clear = 0, clear_sys = 0, src = 0, alt_valid = 0;
  reg [39:0] alt_data = 0; reg [31:0] base = 32'h100;
  wire overflow, idle_dummy; wire [31:0] words_dp, dma_words; wire [1:0] idle;
  wire cmd_valid, cmd_we, wdata_valid; wire [23:0] cmd_addr; wire [15:0] wdata_data;
  reg cmd_ready = 1, wdata_ready = 1;
  capwrap dut(.sys_clk(sys_clk), .sys_rst(sys_rst), .dp_clk(dp_clk), .dp_rst(dp_rst), .rx(rx), .decim_sel(decim_sel),
    .run(run), .clear(clear), .clear_sys(clear_sys), .base(base), .src(src), .alt_valid(alt_valid), .alt_data(alt_data),
    .overflow(overflow), .words_dp(words_dp), .dma_words(dma_words), .idle(idle),
    .cmd_valid(cmd_valid), .cmd_ready(cmd_ready), .cmd_addr(cmd_addr), .cmd_we(cmd_we),
    .wdata_valid(wdata_valid), .wdata_ready(wdata_ready), .wdata_data(wdata_data));
  integer f, c, nwords, stall, seed;
  reg [23:0] qaddr [0:65535]; integer qa = 0, qd = 0;
  // the port: a command, then its data beat, in order; stalls `stall` % of the cycles
  always @(posedge sys_clk) begin
    cmd_ready <= ($urandom % 100) >= stall;
    wdata_ready <= ($urandom % 100) >= stall;
    if (cmd_valid && cmd_ready) begin qaddr[qa] <= cmd_addr; qa <= qa + 1; end
    if (wdata_valid && wdata_ready) begin $fwrite(f, "M %0d %04h\\n", qaddr[qd], wdata_data); qd <= qd + 1; end
  end
  initial begin
    $readmemh("rx.hex", rxw);
    if (!$value$plusargs("decim=%d", decim_sel)) decim_sel = 0;
    if (!$value$plusargs("src=%d", src)) src = 0;
    if (!$value$plusargs("stall=%d", stall)) stall = 10;
    if (!$value$plusargs("nwords=%d", nwords)) nwords = {NRX};
    f = $fopen("out.txt", "w");
    repeat (4) @(posedge sys_clk); sys_rst = 0; dp_rst = 0;
    @(negedge sys_clk); clear_sys = 1; @(negedge sys_clk); clear_sys = 0;
    @(negedge dp_clk); clear = 1; @(negedge dp_clk); clear = 0;
    @(negedge dp_clk); run = 1;
    for (c = 0; c < nwords; c = c + 1) begin
      rx = rxw[c]; alt_data = rxw[c]; alt_valid = (c % 10) == 0;    // the DDC's words: one in 50 cycles really
      @(negedge dp_clk);
    end
    run = 0; alt_valid = 0;
    repeat (20000) @(posedge sys_clk);
    $fwrite(f, "S %0d %0d %0d\\n", overflow, words_dp, dma_words);
    $fclose(f); $finish;
  end
endmodule
""")
    subprocess.check_call(["iverilog", "-g2012", "-o", os.path.join(OUT, "tb.vvp"), tb, os.path.join(OUT, "capwrap.v")])


def run(decim_index, src=0, stall=10, nwords=NRX):
    subprocess.check_call(["vvp", "-n", os.path.join(OUT, "tb.vvp"), f"+decim={decim_index}", f"+src={src}",
                           f"+stall={stall}", f"+nwords={nwords}"], cwd=OUT, stdout=subprocess.DEVNULL)
    mem = {}
    stat = None
    for l in open(os.path.join(OUT, "out.txt")):
        p = l.split()
        if p[0] == "M":
            a = int(p[1])
            if a in mem:
                raise AssertionError(f"address {a} written twice")
            mem[a] = int(p[2], 16)
        else:
            stat = tuple(map(int, p[1:]))
    return mem, stat


def image(mem, base_word):
    n = len(mem)
    out = bytearray()
    for i in range(n):
        v = mem.get(base_word + i)
        if v is None:
            raise AssertionError(f"gap at word {i}")
        out += bytes([v & 0xff, v >> 8])
    return bytes(out)


def main():
    from cores.capture import DECIMS
    build()
    rnd = random.Random(2)
    rxw = [rnd.getrandbits(40) for _ in range(NRX)]
    open(os.path.join(OUT, "rx.hex"), "w").write("".join(f"{x:010x}\n" for x in rxw))
    stream = [(w >> i) & 1 for w in rxw for i in range(40)]
    fails = 0
    for di, d in enumerate(DECIMS):
        # raw at decim 1, 2, 4 outruns the 16-bit port (5, 2.5, 1.25 Gb/s against ~0.9): a burst the FIFO holds
        n = min(NRX, int(0.9 * FIFO) * d) if d < 5 else NRX
        mem, (ovf, wdp, dma) = run(di, nwords=n)
        img = image(mem, 0x100 // 2)
        kept = stream[0:40 * n:d]
        nbits = 8 * len(img)
        want = kept[:nbits]
        got = [(img[i >> 3] >> (i & 7)) & 1 for i in range(nbits)]
        ok = got == want and not ovf and nbits >= len(kept) - 80
        fails += not ok
        print(f"{'PASS' if ok else 'FAIL'}  decim {d:2d}: {n} RX words -> {wdp} packed words -> {dma} beats; the image is "
              f"kept samples 0, {d}, {2 * d}, ... LSB first ({nbits} bits{', OVERFLOW' if ovf else ''})")
    # the DDC source: every third RX word as a 40-bit word, in order
    mem, (ovf, wdp, dma) = run(0, src=1)
    img = image(mem, 0x100 // 2)
    words = [int.from_bytes(img[5 * i: 5 * i + 5], "little") for i in range(len(img) // 5)]
    want = rxw[0::10][:len(words)]
    ok = words == want and len(words) >= NRX // 10 - 2 and not ovf
    fails += not ok
    print(f"{'PASS' if ok else 'FAIL'}  source DDC: {len(words)} words stored in order, 5 bytes each")
    # overflow: decim 1, the port stalled 60 % of the time, far more than the FIFO holds
    mem, (ovf, wdp, dma) = run(0, stall=60, nwords=NRX)
    img = image(mem, 0x100 // 2)
    nbits = 8 * len(img)
    got = [(img[i >> 3] >> (i & 7)) & 1 for i in range(nbits)]
    ok = ovf == 1 and got == stream[:nbits] and wdp < NRX
    fails += not ok
    print(f"{'PASS' if ok else 'FAIL'}  overflow: {wdp} of {NRX} words in before the FIFO filled; overflow flagged; "
          f"the {nbits} bits stored are the stream's first, intact")
    print(f"tb_capture: {'PASS' if not fails else 'FAIL'}")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
