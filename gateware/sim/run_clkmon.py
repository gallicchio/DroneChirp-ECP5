#!/usr/bin/env python3
"""Simulate the clock meters (cores/clkmon.py) and TRIG OUT (cores/trigout.py) in Icarus.

Four clocks of known period, each kind of meter: sys (16 ns, the "sys" counter), dp (8 ns, gray), a 100 ns clock
(gray, as REF_MON), a 4 ns clock (the /16 prescaler, as the DCU's recovered clocks).  The gate is scaled down to
20,000 sys cycles (320 us), and a PPS pulse comes every 30,000 dp cycles (240 us) on PPS 0 only.  Checks: each
meter's gate and PPS counts within one count of the exact ratio, the present bits (four clocks and PPS 0, not
PPS 1), the PPS interval in sys cycles; TRIG OUT's pulse width and its latency from a PPS edge, the manual level,
the inversion, and the start pulse delayed by the player's latency.
"""
import os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
GW = os.path.normpath(os.path.join(HERE, ".."))
sys.path.insert(0, GW)
OUT = os.path.join(GW, "build", "sim", "clkmon")
GATE_SYS = 20000
PPS_DP = 30000


def build():
    from migen import Module, Signal, ClockDomain
    from migen.fhdl.verilog import convert
    from cores.clkmon import ClockMeters
    from cores.trigout import TrigOut
    w = Module()
    fast = Signal(name="fastclk")
    pps0, pps1, start = Signal(name="pps0"), Signal(name="pps1"), Signal(name="start")
    meters = [("clk25", "sys", None, 25e6), ("dp", "gray", "dp", 125e6), ("ref", "gray", "slow", 10e6),
              ("rx", "pre", (fast, "pre_rx"), 250e6)]
    cctl = Signal(32, name="cctl")
    cm = ClockMeters(meters, [pps0, pps1], sys_clk_freq=GATE_SYS, ctl=cctl)
    w.submodules.cm = cm
    trig = Signal(name="trig")
    tctl = Signal(32, name="tctl")
    t = TrigOut(trig, start, [Signal(name="wr0"), Signal(name="wr1")], [pps0, pps1], ctl=tctl)
    w.submodules.t = t
    ios = {fast, pps0, pps1, start, trig, tctl, cctl}
    for nm, sig in [("present", cm._present.status), ("pps_sys0", cm._pps_sys0.status),
                    ("gate_total", cm._gate_total.status), ("gate_prev", cm._gate_prev.status),
                    ("pps_total", cm._pps_total.status), ("pps_prev", cm._pps_prev.status)]:
        p = Signal(32, name=nm)
        w.comb += p.eq(sig)
        ios.add(p)
    os.makedirs(OUT, exist_ok=True)
    convert(w, ios=ios, name="cmwrap").write(os.path.join(OUT, "cmwrap.v"))


TB = r"""`timescale 1ns/1ps
module tb;
  reg sys_clk = 0, dp_clk = 0, slow_clk = 0, fastclk = 0, sys_rst = 1, dp_rst = 1;
  always #8 sys_clk = ~sys_clk;  always #4 dp_clk = ~dp_clk;  always #50 slow_clk = ~slow_clk;
  always #2 fastclk = ~fastclk;
  reg pps0 = 0, pps1 = 0, start = 0; reg [31:0] tctl = 0, cctl = 0;
  wire trig; wire [31:0] gate_total, gate_prev, pps_total, pps_prev, present, pps_sys0;
  cmwrap dut(.sys_clk(sys_clk), .sys_rst(sys_rst), .dp_clk(dp_clk), .dp_rst(dp_rst), .slow_clk(slow_clk), .slow_rst(1'b0),
    .fastclk(fastclk), .pps0(pps0), .pps1(pps1), .start(start), .trig(trig), .tctl(tctl), .cctl(cctl),
    .gate_total(gate_total), .gate_prev(gate_prev), .pps_total(pps_total), .pps_prev(pps_prev),
    .present(present), .pps_sys0(pps_sys0));
  integer c, f, hi, first, t_pps, t_rise, m;
  initial begin
    f = $fopen("out.txt", "w");
    #100 sys_rst = 0; dp_rst = 0;
    // PPS 0 every PPS_DP dp cycles; TRIG OUT on source 2 (PPS), width 10, not inverted
    tctl = 2 | (10 << 16);
    hi = 0; first = -1; t_pps = -1; t_rise = -1;
    for (c = 0; c < 4 * PPS_DP + 10; c = c + 1) begin
      @(posedge dp_clk); #1;
      pps0 = (c % PPS_DP == PPS_DP - 1);
      if (pps0 && t_pps < 0 && c > PPS_DP) t_pps = c;
      if (t_pps >= 0 && c > t_pps && c < t_pps + 40) begin
        if (trig) hi = hi + 1;
        if (trig && t_rise < 0) t_rise = c;
      end
    end
    $fwrite(f, "TRIG_PPS %0d %0d\n", hi, t_rise - t_pps);
    for (m = 0; m < 4; m = m + 1) begin                 // each meter through the select register
      cctl = m << 8; repeat (4) @(posedge sys_clk); #1;
      $fwrite(f, "R %0d %0d %0d\n", m, gate_total - gate_prev, pps_total - pps_prev);
    end
    $fwrite(f, "M %0d %0d\n", present, pps_sys0);
    // the level, then inverted, then the start pulse delayed by the player's latency (8)
    tctl = 0 | (1 << 4); repeat (8) @(posedge dp_clk); #1; $fwrite(f, "LEVEL %0d\n", trig);
    tctl = 0 | (1 << 4) | (1 << 5); repeat (8) @(posedge dp_clk); #1; $fwrite(f, "INV %0d\n", trig);
    tctl = 1 | (4 << 16); repeat (8) @(posedge dp_clk); #1;
    start = 1; @(posedge dp_clk); #1; start = 0;
    hi = 0; t_rise = -1;
    for (c = 1; c < 40; c = c + 1) begin
      if (trig) hi = hi + 1;
      if (trig && t_rise < 0) t_rise = c;
      @(posedge dp_clk); #1;
    end
    $fwrite(f, "START %0d %0d\n", hi, t_rise);
    $fclose(f); $finish;
  end
endmodule
""".replace("PPS_DP", str(PPS_DP))


def main():
    build()
    open(os.path.join(OUT, "tb_clkmon.v"), "w").write(TB)
    subprocess.check_call(["iverilog", "-g2012", "-o", os.path.join(OUT, "tb.vvp"), os.path.join(OUT, "tb_clkmon.v"),
                           os.path.join(OUT, "cmwrap.v")])
    subprocess.check_call(["vvp", "-n", os.path.join(OUT, "tb.vvp")], cwd=OUT, stdout=subprocess.DEVNULL)
    res, rows = {}, {}
    for l in open(os.path.join(OUT, "out.txt")):
        p = l.split()
        if p[0] == "R":
            rows[int(p[1])] = (int(p[2]), int(p[3]))
        else:
            res[p[0]] = [int(x) for x in p[1:]]
    ok = True
    pps_ns = PPS_DP * 8
    gate_ns = GATE_SYS * 16
    want = [("clk25 gate", rows[0][0], gate_ns / 16, 1), ("clk25 pps", rows[0][1], pps_ns / 16, 1),
            ("dp gate", rows[1][0], gate_ns / 8, 1), ("dp pps", rows[1][1], pps_ns / 8, 1),
            ("ref gate", rows[2][0], gate_ns / 100, 1), ("ref pps", rows[2][1], pps_ns / 100, 1),
            ("rx /16 gate", rows[3][0], gate_ns / 4 / 16, 1), ("rx /16 pps", rows[3][1], pps_ns / 4 / 16, 1),
            ("pps_sys0", res["M"][1], pps_ns / 16, 1)]
    m = [0] * 8 + res["M"]
    for name, got, exp, tol in want:
        good = abs(got - exp) <= tol
        ok &= good
        print(("PASS" if good else "FAIL") + f"  {name}: {got} (exact {exp:g}, +-{tol})")
    pres = m[8]
    good = pres == (0xf | 1 << 16)
    ok &= good
    print(("PASS" if good else "FAIL") + f"  present {pres:#x}: the four clocks and PPS 0, not PPS 1 (want 0x1000f)")
    hi, lat = res["TRIG_PPS"]
    good = hi == 10 and 1 <= lat <= 4
    ok &= good
    print(("PASS" if good else "FAIL") + f"  TRIG OUT on PPS: high {hi} dp cycles (width 10), {lat} cycles after the edge")
    good = res["LEVEL"] == [1] and res["INV"] == [0]
    ok &= good
    print(("PASS" if good else "FAIL") + f"  TRIG OUT level {res['LEVEL'][0]}, inverted {res['INV'][0]}")
    hi, lat = res["START"]
    good = hi == 4 and lat == 8 + 3
    ok &= good
    print(("PASS" if good else "FAIL") + f"  TRIG OUT on start: high {hi} cycles (width 4), rising {lat} cycles after the "
          "start pulse (the player's 8 + 3 registers)")
    print("tb_clkmon: " + ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
