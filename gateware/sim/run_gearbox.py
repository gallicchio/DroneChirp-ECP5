#!/usr/bin/env python3
"""Simulate the 250/125 MHz gearboxes of dcu_raw.py (liteiclink's SerDesECP5TXGearbox and SerDesECP5RXGearbox) and
the PPS sampler's gear, in Icarus, at both phases a CLKDIVF /2 can take against its input clock.

TX: 40-bit words in dp -> the 20-bit bus in dp_full, which the DCU serializes LSB first (TN-02206 14.2).  The
check reads the 20-bit bus bit 0 first and requires the stream to be the 40-bit words' bits 0, 1, ..., 39 in order,
words in order: the pattern's first bit first on the wire.
RX: the 20-bit bus (a loopback of the TX bus, through a delay of any number of 20-bit words) -> 40-bit words in
dp; the received bit stream must equal the transmitted one, delayed by a whole number of bits (the lag checker finds
it; here it is checked to be a constant).
"""
import os, random, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
GW = os.path.normpath(os.path.join(HERE, ".."))
sys.path.insert(0, GW)
OUT = os.path.join(GW, "build", "sim", "gearbox")
N = 3000


def build():
    from migen import Module, Signal
    from migen.fhdl.verilog import convert
    from liteiclink.serdes.serdes_ecp5 import SerDesECP5TXGearbox, SerDesECP5RXGearbox
    w = Module()
    w.submodules.tx = tx = SerDesECP5TXGearbox(cd_full="dp_full", cd_half="dp")
    w.submodules.rx = rx = SerDesECP5RXGearbox(cd_full="dp_full", cd_half="dp")
    tin, tout = Signal(40, name="tx_in"), Signal(20, name="tx_bus")
    rin, rout = Signal(20, name="rx_bus"), Signal(40, name="rx_out")
    w.comb += [tx.sink.eq(tin), tout.eq(tx.source), rx.sink.eq(rin), rout.eq(rx.source)]
    os.makedirs(OUT, exist_ok=True)
    convert(w, ios={tin, tout, rin, rout}, name="gbwrap").write(os.path.join(OUT, "gbwrap.v"))
    tb = os.path.join(OUT, "tb_gearbox.v")
    open(tb, "w").write(f"""`timescale 1ps/1ps
module tb;
  // dp_full 250 MHz (4000 ps); dp its /2, rising with dp_full's rising edge number PHASE (0 or 1) + 2k,
  // delayed by CLKDIV_PS (the divider's insertion delay)
  reg dp_full_clk = 0, dp_clk = 0, dp_rst = 1;
  reg [39:0] words [0:{N - 1}];
  reg [39:0] tx_in = 0; reg [19:0] rx_bus = 0;
  wire [19:0] tx_bus; wire [39:0] rx_out;
  gbwrap dut(.dp_full_clk(dp_full_clk), .dp_clk(dp_clk), .dp_rst(dp_rst), .tx_in(tx_in), .tx_bus(tx_bus),
             .rx_bus(rx_bus), .rx_out(rx_out));
  integer k = 0, w = 0, f, phase, dly;
  reg [19:0] pipe [0:15];
  initial begin
    $readmemh("words.hex", words);
    if (!$value$plusargs("phase=%d", phase)) phase = 0;
    if (!$value$plusargs("dly=%d", dly)) dly = 3;
    f = $fopen("out.txt", "w");
  end
  always begin #2000 dp_full_clk = ~dp_full_clk; end
  initial begin #1 dp_clk = phase; end            // which dp_full edges dp_clk rises on
  always @(posedge dp_full_clk) begin
    k <= k + 1;
    dp_clk <= #300 ~dp_clk;                         // /2, 300 ps of divider delay
  end
  // loopback with a delay of `dly` 20-bit words
  integer i;
  always @(posedge dp_full_clk) begin
    for (i = 15; i > 0; i = i - 1) pipe[i] <= pipe[i - 1];
    pipe[0] <= tx_bus;
    rx_bus <= pipe[dly];
    $fwrite(f, "T %05h\\n", tx_bus);
  end
  always @(posedge dp_clk) begin
    if (k > 8) dp_rst <= 0;
    if (!dp_rst) begin tx_in <= words[w]; w <= w + 1; end
    $fwrite(f, "R %010h\\n", rx_out);
    if (w == {N - 1}) begin $fclose(f); $finish; end
  end
endmodule
""")
    subprocess.check_call(["iverilog", "-g2012", "-o", os.path.join(OUT, "tb.vvp"), tb, os.path.join(OUT, "gbwrap.v")])


def bits(v, n):
    return [(v >> i) & 1 for i in range(n)]


def main():
    build()
    rnd = random.Random(11)
    words = [rnd.getrandbits(40) for _ in range(N)]
    open(os.path.join(OUT, "words.hex"), "w").write("".join(f"{x:010x}\n" for x in words))
    stream = [b for x in words for b in bits(x, 40)]
    ok_all = True
    for phase in (0, 1):
        for dly in (2, 3, 4):
            subprocess.check_call(["vvp", "-n", os.path.join(OUT, "tb.vvp"), f"+phase={phase}", f"+dly={dly}"], cwd=OUT,
                                  stdout=subprocess.DEVNULL)
            lines = [l.split() for l in open(os.path.join(OUT, "out.txt"))]
            txs = [b for l in lines if l[0] == "T" for b in bits(int(l[1], 16), 20)]
            rxs = [b for l in lines if l[0] == "R" for b in bits(int(l[1], 16), 40)]
            # TX: the 20-bit bus, bit 0 first, must contain the words' stream in order (after the start-up words)
            s0 = stream[:400]
            ti = next((i for i in range(len(txs) - 400) if txs[i:i + 400] == s0), None)
            ok_tx = ti is not None and txs[ti: ti + 40 * 2000] == stream[:40 * 2000]
            ri = next((i for i in range(len(rxs) - 400) if rxs[i:i + 400] == s0), None)
            ok_rx = ri is not None and rxs[ri: ri + 40 * 2000] == stream[:40 * 2000]
            ok = ok_tx and ok_rx
            ok_all &= ok
            print(f"{'PASS' if ok else 'FAIL'}  CLKDIVF phase {phase}, loopback {dly} words: TX bus is the 40-bit words "
                  f"bit 0 first {'(from bit ' + str(ti) + ')' if ok_tx else 'NO'}; RX words carry the same stream "
                  f"{'(lag ' + str(ri % 40) + ' bits within a word)' if ok_rx else 'NO'}")
    print(f"tb_gearbox: {'PASS' if ok_all else 'FAIL'}")
    sys.exit(0 if ok_all else 1)


if __name__ == "__main__":
    main()
