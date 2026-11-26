#!/usr/bin/env python3
"""The board's SerDes polarity (rp8, 2026-11-26: dc_platform.SERDES_INVERT): TX0/TX1 swapped at their DC blocks,
the monitor sampler's RX2 after C1423/C1424.  Two parts:

A. Icarus, on the real cores: a Lane with the board's TX inversion (cores/datapath.py, pin_invert=1) and a control
   Lane without it, each looped back through a model of the swapped pair (the flip-flop receives NOT pins, and its
   tap returns that 3 words later).  Checks:
     1. every cycle, the inverted lane's DCU word (tx_pins) is NOT tx, and the control's is tx;
     2. the inverted lane's lag checker locks in NORMAL polarity with no errors: the flip-flop got the pattern;
     3. the same with the user's txpol set: tx_pins is still NOT tx, and the lock is still normal;
     4. the control lane, on the same swapped board, locks INVERTED: the test sees the swap;
     5. SamplerInput (cores/monitor.py) with invert=1 gives NOT rx2 every cycle.
B. The 45F SoC as built (soc.py, elaborated, not synthesised): the bits are set.
     6. both lanes have pin_invert = 1 and the DCU0 channels are driven from tx_pins;
     7. the monitor stream comes from SamplerInput with invert = 1, and the snapshots (capture lane 1) take it;
     8. datapath_info reads both TX inversions ([16], [17]).
"""
import os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
GW = os.path.normpath(os.path.join(HERE, ".."))
sys.path.insert(0, GW)
OUT = os.path.join(GW, "build", "sim", "polarity")
DEPTH = 64


def build():
    from migen import Module, Signal
    from migen.fhdl.verilog import convert
    from cores.datapath import Lane
    from cores.monitor import SamplerInput
    w = Module()
    ios = set()
    def inp(name, sig):
        p = Signal(len(sig), name=name)
        w.comb += sig.eq(p)
        ios.add(p)
    def out(name, sig):
        p = Signal(len(sig), name=name)
        w.comb += p.eq(sig)
        ios.add(p)
    for tag, inv in (("a", 1), ("b", 0)):
        ln = Lane(DEPTH, pin_invert=inv)
        setattr(w.submodules, f"lane_{tag}", ln)
        p = ln.player
        inp(f"txpol_{tag}", ln.txpol); inp(f"rx_{tag}", ln.rx_in); inp(f"restart_{tag}", ln.lag.restart)
        w.comb += [p.source.eq(1), p.prbs_config.eq(3), p.enable.eq(1), ln.lag.enable.eq(1)]
        out(f"tx_{tag}", ln.tx); out(f"pins_{tag}", ln.tx_pins)
        out(f"state_{tag}", ln.lag.state); out(f"inv_{tag}", ln.lag.inverted)
        out(f"errors_{tag}", ln.lag.errors); out(f"bits_{tag}", ln.lag.bits)
    rx2 = Signal(40)
    si = SamplerInput(rx2, 1)
    w.submodules.si = si
    inp("rx2", rx2); out("stream", si.stream)
    os.makedirs(OUT, exist_ok=True)
    convert(w, ios=ios, name="polwrap").write(os.path.join(OUT, "polwrap.v"))


TB = r"""`timescale 1ns/1ps
module tb;
  reg dp_clk = 0, dp_rst = 1, sys_clk = 0, sys_rst = 1;
  always #4 dp_clk = ~dp_clk;  always #8 sys_clk = ~sys_clk;   // sys: the pattern RAM's write side
  reg txpol_a = 0, txpol_b = 0, restart_a = 0, restart_b = 0;
  reg [39:0] rx2 = 0;
  wire [39:0] tx_a, pins_a, tx_b, pins_b, stream;
  wire [1:0] state_a, state_b; wire inv_a, inv_b; wire [47:0] errors_a, errors_b, bits_a, bits_b;
  // the board: the pair is swapped, so the flip-flop receives NOT pins; its tap returns that 3 words later
  reg [39:0] d_a [0:2]; reg [39:0] d_b [0:2];
  wire [39:0] rx_a = ~d_a[2], rx_b = ~d_b[2];
  always @(posedge dp_clk) begin d_a[0] <= pins_a; d_a[1] <= d_a[0]; d_a[2] <= d_a[1];
                                 d_b[0] <= pins_b; d_b[1] <= d_b[0]; d_b[2] <= d_b[1]; end
  polwrap dut(.dp_clk(dp_clk), .dp_rst(dp_rst), .sys_clk(sys_clk), .sys_rst(sys_rst), .txpol_a(txpol_a), .txpol_b(txpol_b), .rx_a(rx_a), .rx_b(rx_b),
    .restart_a(restart_a), .restart_b(restart_b), .tx_a(tx_a), .pins_a(pins_a), .tx_b(tx_b), .pins_b(pins_b),
    .state_a(state_a), .inv_a(inv_a), .errors_a(errors_a), .bits_a(bits_a),
    .state_b(state_b), .inv_b(inv_b), .errors_b(errors_b), .bits_b(bits_b), .rx2(rx2), .stream(stream));
  integer f, cyc = 0, bad_pins_a = 0, bad_pins_b = 0, bad_stream = 0, i;
  always @(posedge dp_clk) begin
    #1;
    cyc = cyc + 1;
    if (!dp_rst) begin
      if (pins_a !== ~tx_a) bad_pins_a = bad_pins_a + 1;
      if (pins_b !== tx_b) bad_pins_b = bad_pins_b + 1;
      if (stream !== ~rx2) bad_stream = bad_stream + 1;
    end
  end
  always @(negedge dp_clk) rx2 <= {$random, $random};
  task restart; begin @(negedge dp_clk); restart_a = 1; restart_b = 1; @(negedge dp_clk); restart_a = 0; restart_b = 0; end endtask
  task report(input [8*12-1:0] name); begin
    $fwrite(f, "LOCK %0s a: state=%0d inv=%0d bits=%0d errors=%0d tx_ones=%0d b: state=%0d inv=%0d bits=%0d errors=%0d\n",
            name, state_a, inv_a, bits_a, errors_a, $countones(tx_a), state_b, inv_b, bits_b, errors_b);
  end endtask
  initial begin
    f = $fopen("out.txt", "w");
    for (i = 0; i < 4; i = i + 1) @(negedge dp_clk);
    dp_rst = 0; sys_rst = 0;
    for (i = 0; i < 100; i = i + 1) @(negedge dp_clk);
    restart;
    for (i = 0; i < 4000; i = i + 1) @(negedge dp_clk);
    report("txpol0");
    txpol_a = 1;                 // the user's inversion on top of the board's
    for (i = 0; i < 20; i = i + 1) @(negedge dp_clk);
    restart;
    for (i = 0; i < 4000; i = i + 1) @(negedge dp_clk);
    report("txpol1");
    $fwrite(f, "DONE cycles=%0d bad_pins_a=%0d bad_pins_b=%0d bad_stream=%0d\n", cyc, bad_pins_a, bad_pins_b, bad_stream);
    $fclose(f);
    $finish;
  end
endmodule
"""


def check_soc():
    """Part B: the 45F SoC, elaborated."""
    from migen.fhdl.structure import _Assign
    import dc_platform
    from soc import DroneChirpSoC
    soc = DroneChirpSoC("45F", "5g")
    assigns = []
    def walk(m):
        f = m._fragment if hasattr(m, "_fragment") else m.get_fragment()
        stack = list(f.comb)
        while stack:
            st = stack.pop()
            if isinstance(st, _Assign):
                assigns.append(st)
            elif isinstance(st, (list, tuple)):
                stack += list(st)
    walk(soc)
    def driven_from(lhs, rhs):
        return any(a.l is lhs and a.r is rhs for a in assigns)
    res = []
    lanes = soc.datapath.dp.lanes
    res.append(("6. the board's table: tx0, tx1, rx2 inverted",
                (dc_platform.SERDES_INVERT["tx0"], dc_platform.SERDES_INVERT["tx1"], dc_platform.SERDES_INVERT["rx2"]) == (1, 1, 1)))
    res.append(("6. both lanes pin_invert = 1", (lanes[0].pin_invert, lanes[1].pin_invert) == (1, 1)))
    res.append(("6. DCU0 CH0/CH1 driven from tx_pins",
                all(driven_from(soc.dcu.tx_data[ch], lanes[ch].tx_pins) for ch in range(2))))
    mon = [a.l for a in assigns if a.r is soc.mon_input.stream]
    res.append(("7. the monitor input negates RX2 (invert = 1)", soc.mon_input.invert == 1))
    res.append(("7. the snapshots take the negated stream",
                len(mon) == 1 and driven_from(soc.capture.mon_rx, mon[0])))
    info = soc.datapath._info.status.reset.value
    res.append((f"8. datapath_info 0x{info:x}: [16] and [17] set", (info >> 16) & 3 == 3))
    return res


def main():
    build()
    open(os.path.join(OUT, "tb_polarity.v"), "w").write(TB)
    subprocess.check_call(["iverilog", "-g2012", "-o", os.path.join(OUT, "tb.vvp"), os.path.join(OUT, "tb_polarity.v"),
                           os.path.join(OUT, "polwrap.v")])
    subprocess.check_call(["vvp", "-n", os.path.join(OUT, "tb.vvp")], cwd=OUT, stdout=subprocess.DEVNULL)
    import re
    txt = open(os.path.join(OUT, "out.txt")).read()
    done = dict(re.findall(r"(\w+)=(\d+)", re.search(r"DONE .*", txt).group(0)))
    res = []
    res.append((f"1. tx_pins = NOT tx on the inverted lane, = tx on the control, every cycle of {done['cycles']}",
                done["bad_pins_a"] == "0" and done["bad_pins_b"] == "0"))
    def lane(name):
        # the LOCK line holds lane a's fields, then lane b's (the same names): split them
        line = re.search(rf"LOCK {name} a: (.*) b: (.*)", txt)
        return dict(re.findall(r"(\w+)=(\d+)", line.group(1))), dict(re.findall(r"(\w+)=(\d+)", line.group(2)))
    for name, n, what in (("txpol0", "2", "txpol 0"), ("txpol1", "3", "the user's txpol 1")):
        a, b = lane(name)
        res.append((f"{n}. {what}: the inverted lane locks normal with no errors (state {a['state']}, inverted "
                    f"{a['inv']}, {a['bits']} bits, {a['errors']} errors)",
                    a["state"] == "2" and a["inv"] == "0" and a["errors"] == "0" and int(a["bits"]) > 0))
        if name == "txpol0":
            res.append((f"4. the control lane on the same swapped board locks inverted (state {b['state']}, inverted "
                        f"{b['inv']})", b["state"] == "2" and b["inv"] == "1"))
    res.append(("5. SamplerInput: stream = NOT rx2 every cycle", done["bad_stream"] == "0"))
    res += check_soc()
    ok = True
    for name, good in res:
        ok &= bool(good)
        print(("PASS" if good else "FAIL") + "  " + name)
    print(f"tb_polarity: {'PASS' if ok else 'FAIL'}: {sum(bool(g) for _, g in res)} of {len(res)} cases pass")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
