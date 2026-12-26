#!/usr/bin/env python3
"""The block RAMs read on the DCU's clock are shut while that clock is disturbed (cores/memgate.py, README section 20).

A. On the chip's own primitives.  The SoC's reset (soc.py CRG), the DCU with its reset sequence (dcu_raw.py), both pattern
   players, the GNSS DDC and a boot ROM are synthesized by Yosys; the netlist runs in Icarus.  Every DP16KD port becomes a
   watcher that knows nothing of the design: it counts the edges of its own clock that come less than 7.5 ns after the one
   before, or after a level shorter than 3 ns, with its own enable on.  The DCU's model gives a clock that runs wild from
   each reset until its PLL has locked, and stutters at each release and sync toggle; between, it can stand still.
     1. power-up, restarts by software, resets of the whole SoC (short, long, in the middle of a restart), a clock that
        dies and comes back wild: no bad edge meets an open memory; the same edges are many (the test is not empty);
     2. the enables fell well before the first bad edge, and rose well after the last;
     3. the dp reset, which falls on the address registers without regard to the clock, comes only while they are shut;
     4. every memory is read again afterwards;
     5. a PLL that loses lock unannounced: bad edges do get in (nothing can stop that) until the loss is reported, none
        later, and `mem_suspect` says so; an announced restart does not set it;
     6. software's reset does not reach the RST pin of the `sys` PLL, and the boot ROM's clock never stutters.
B. The registers around the memories (RTL): a shut player sends zeros, keeps its place and goes on with the right bits; the
   NCO tables read back equal to nco_table() and to the firmware's copy of it, and an entry can be written and read
   through the sys port.

    . ./env.sh && $PYTHON sim/run_memgate.py [--gateware DIR]      (DIR: another copy of gateware/, such as an old one)
On the gateware before 2026-12-25 part A fails and part B has nothing to test.
"""
import argparse, functools, os, re, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser()
ap.add_argument("--gateware", default=os.path.join(HERE, ".."))
ap.add_argument("--out", default=None)
args = ap.parse_args()
GW = os.path.normpath(os.path.abspath(args.gateware))
OUT = os.path.abspath(args.out or os.path.join(HERE, "..", "build", "sim", "memgate"))
os.makedirs(OUT, exist_ok=True)
sys.path.insert(0, GW)
DEPTH = 1024
T_SHORT, T_LOCK = 40, 64                      # sys cycles (the board's build: 1024 and 2^20)

from migen import *
from litex.build.lattice.common import lattice_ecp5_trellis_special_overrides
from litex.gen.fhdl.verilog import convert as lx_convert


class Slice(Module):
    def __init__(self):
        import soc as S, dcu_raw
        from cores.datapath import Datapath
        from cores.ddc import DDC
        dcu_raw.DCUInit = functools.partial(dcu_raw.DCUInit, t_short=T_SHORT)

        class Pads:
            def __init__(self, n):
                self.p, self.n = Signal(name=n + "_p"), Signal(name=n + "_n")

        class Platform:
            has_button = False
            def request(self, name, *a):
                return Signal(name="pad_" + name)
            def add_period_constraint(self, *a):
                pass

        pf = Platform()
        self.submodules.crg = crg = S.CRG(pf, 62.5e6)
        self.submodules.dcu = dcu = dcu_raw.DCURawDual(pf, Signal(name="refclk"), 312.5e6, 5e9,
            [Pads("tx0"), Pads("tx1")], [Pads("rx0"), Pads("rx1")], t_lock=T_LOCK)
        self.submodules.dp = dp = Datapath(DEPTH, sim=True)
        self.submodules.ddc = ddc = DDC(5e9)
        self.io = {}
        def io(name, sig, out=False):
            p = Signal(len(sig), name=name)
            self.comb += p.eq(sig) if out else sig.eq(p)
            self.io[name] = p
        io("soc_reset", crg.rst); io("dcu_restart", dcu.init.restart)
        io("arm", dp.timebase.startctl.arm)
        io("o_ready", dcu.init.tx_ready, True); io("o_sys_rst", ResetSignal("sys"), True)
        io("o_dp_rst", ResetSignal("dp"), True)
        io("o_sclk", ClockSignal("sys"), True); io("o_dclk", ClockSignal("dp"), True)
        io("o_run", Cat(dp.lanes[0].player.running, dp.lanes[1].player.running), True)
        for ch, ln in enumerate(dp.lanes):
            self.comb += [ln.player.k.eq(DEPTH - 2), ln.player.r.eq(7),
                          dcu.tx_data[ch].eq(ln.tx_pins), ln.rx_in.eq(dcu.rx_data[ch])]
            io(f"pat_we{ch}", ln.player.we); io(f"pat_adr{ch}", ln.player.adr); io(f"pat_dat{ch}", ln.player.dat_w)
            io(f"o_pat{ch}", ln.player.dat_r, True); io(f"o_tx{ch}", dcu.tx_data[ch], True)
        self.comb += [dp.enable.eq(1), ddc.rx.eq(dcu.rx_data[0]), ddc.enable.eq(1)]
        io("o_ddc", ddc.data, True)
        rom = Memory(32, 1024, init=[(0x9E3779B1 * (i + 1)) & 0xffffffff for i in range(1024)], name="bootrom")
        rp = rom.get_port()
        self.specials += rom, rp
        self.sync += rp.adr.eq(rp.adr + 1)
        io("o_rom", rp.dat_r, True)
        self.gated = hasattr(dcu.init, "mem_open")
        if self.gated:                                      # as in soc.py
            from cores.memgate import MemGate
            self.shut = Signal(); io("shut", self.shut)     # dcu_control[16], the firmware's hw_mem_shut()
            self.submodules.gate = gate = MemGate("dp", copies=3)
            self.comb += [gate.open.eq(dcu.init.mem_open), gate.kill.eq(dcu.init.mem_kill),
                          If(crg.shut | self.shut, dcu.init.mem_shut.eq(1)), ddc.mem_en.eq(gate.en[2]),
                          *[dp.lanes[ch].player.mem_en.eq(gate.en[ch]) for ch in range(2)]]
            io("o_suspect", dcu.init.mem_suspect, True); io("suspect_clear", dcu.init.mem_clear)


BODY = {
"DCUA": """
  // the TX word clock: wild until the PLL is locked, dead while it is held in reset, a stutter at each release or toggle
  wire hold = D_FFC_MACRO_RST | D_FFC_DUAL_RST | D_FFC_TRST;
  reg good = 0, dead = 0, lol = 1, clk = 0, jolt = 0;
  assign CH0_FF_TX_PCLK = clk;  assign D_FFS_PLOL = lol;
  assign CH0_FFS_RLOL = 1, CH1_FFS_RLOL = 1, CH0_FFS_RLOS = 0, CH1_FFS_RLOS = 0;
  always @(posedge hold) begin good = 0; lol = 1; #150 if (hold) dead = 1; end
  always @(negedge hold) begin dead = 0; #1500 if (!hold) begin good = 1; #300 lol = 0; end end
  always @(CH0_FFC_LANE_TX_RST or D_FFC_SYNC_TOGGLE) begin jolt = 1; #60 jolt = 0; end
  always @(posedge tb.lose_lock) begin good = 0; if (tb.lose_dead) dead = 1; #(tb.LOL_LATE) if (!tb.unseen) lol = 1; end
  integer seed = 11;
  function real wild(input integer x); wild = 0.15 + ($unsigned(x) % 300) / 100.0; endfunction
  always if (dead) #1 clk = 0;
         else if (!good | jolt) begin #(wild($random(seed))) clk = 1; #(wild($random(seed))) clk = 0; end
         else begin #2 clk = 1; #2 clk = 0; end
""",
"CLKDIVF": "  reg q = 0; always @(posedge CLKI) q <= ~q; assign CDIVX = q;\n",
"EHXPLLL": """
  // 62.5 MHz; its RST pin acts even where the bitstream would leave it off (PLLRST_ENA), so that it shows
  reg p = 0, q2 = 0, lk = 0;  assign CLKOP = p, CLKOS = ~p, CLKOS2 = q2, CLKOS3 = 0, LOCK = lk;
  integer seed = 5;
  always if (lk | $realtime < 1000) begin #4 q2 = ~q2; #4 q2 = ~q2; p = ~p; end
         else begin #(0.2 + ($unsigned($random(seed)) % 60) / 10.0) p = ~p; end
  initial #400 lk = 1;
  always @(posedge RST) begin tb.pll_resets = tb.pll_resets + 1; lk = 0; #2000 lk = 1; end
""",
"ODDRX1F": "  assign Q = 0;\n",
"MULT18X18D": "",
"EBR_WATCH": """
  ebr_port #("A") pa(.clk(CLKA), .ce(CEA));
  ebr_port #("B") pb(.clk(CLKB), .ce(CEB));
""",
}

TB = r"""`timescale 1ns/1ps
module ebr_port #(parameter P = "A") (input wire clk, input wire ce);
  realtime rise = 0, fall = 0, ce_fell = 0, ce_rose = 0, bad_at = -1.0;
  reg seen = 0, fast = 0, waiting = 0;  integer on_scene = 0;
  // the enable's own edges
  always @(negedge ce) ce_fell = $realtime;
  always @(posedge ce) begin ce_rose = $realtime;
    if (bad_at >= 0 && $realtime - bad_at < tb.after_min) tb.after_min = $realtime - bad_at; end
  always @(negedge clk) begin fall = $realtime; if (fall - rise < 3.0) bad; end
  always @(posedge clk) begin
    if (seen && ($realtime - rise < 7.5 || $realtime - fall < 3.0)) bad;
    else if (seen && ce === 1'b1) begin on_scene = on_scene + 1; if ($realtime - rise < 10 && tb.steady) fast = 1; end
    seen = 1; rise = $realtime; end
  task bad; begin
    tb.bad_all = tb.bad_all + 1;
    if (ce !== 1'b0) begin tb.bad_on = tb.bad_on + 1; tb.last_hit = $realtime; end
    else if (bad_at < ce_fell && ce_fell > 0 && $realtime - ce_fell < tb.before_min) tb.before_min = $realtime - ce_fell;
    bad_at = $realtime; end endtask
  always @(posedge tb.o_dp_rst) if (fast && ce !== 1'b0) tb.rst_open = tb.rst_open + 1;
  // is this port read again at the end of a scene?  (`fast`: a port on dp, by its clock's measured period)
  always @(posedge tb.scene_ends) if (fast) begin tb.ports = tb.ports + 1; if (on_scene == 0) tb.silent = tb.silent + 1; end
  always @(posedge tb.scene_begins) on_scene = 0;
endmodule

module tb;
  parameter LOL_LATE = 1000;
  integer bad_on = 0, bad_all = 0, rst_open = 0, ports = 0, silent = 0, pll_resets = 0, fails = 0;
  realtime before_min = 1e9, after_min = 1e9, last_hit = 0, t0 = 0;
  reg scene_begins = 0, scene_ends = 0, lose_lock = 0, lose_dead = 0, steady = 0, unseen = 0;
  reg soc_reset = 0, dcu_restart = 0, arm = 0;
  wire sys_clk, dp_clk, o_ready, o_sys_rst, o_dp_rst;  wire [1:0] o_run;  wire [31:0] o_rom;  wire [39:0] o_pat0, o_pat1, o_tx0, o_tx1, o_ddc;
  wire o_sclk, o_dclk;  assign sys_clk = o_sclk, dp_clk = o_dclk;
  GATEWIRES
  slice dut(.pat_we0(1'b0), .pat_adr0(10'd0), .pat_dat0(40'd0), .pat_we1(1'b0), .pat_adr1(10'd0), .pat_dat1(40'd0), PORTS);
  task check(input ok, input [8*110-1:0] what);
    begin if (ok) $display("ok   %0s", what); else begin fails = fails + 1; $display("FAIL %0s", what); end end endtask
  task play;                                  // wait for the DCU, start both players, let them run
    begin wait (o_ready === 1'b1); repeat (40) @(posedge dp_clk);
          @(posedge dp_clk) #1 arm = 1; @(posedge dp_clk) #1 arm = 0; repeat (60) @(posedge dp_clk);
          if (o_run !== 2'b11) begin fails = fails + 1; $display("FAIL the players do not run"); end end endtask
  task begin_scene;
    begin bad_on = 0; bad_all = 0; rst_open = 0; ports = 0; silent = 0; scene_begins = 1; #1 scene_begins = 0; end endtask
  task end_scene(input [8*60-1:0] name, input announced);
    begin scene_begins = 1; #1 scene_begins = 0; #500 scene_ends = 1; #1 scene_ends = 0;
      $display("     %0s: %0d bad edges at the memories' ports, %0d with the enable on", name, bad_all, bad_on);
      if (announced) begin
        check(bad_all > 100 && bad_on == 0, {name, ": no bad edge meets an open memory"});
        check(rst_open == 0, {name, ": the dp reset comes only while they are shut"});
      end
      check(ports == 8 && silent == 0, {name, ": every memory on dp is read again"}); end endtask
  task restart(input integer n);
    begin @(posedge sys_clk) #1 dcu_restart = 1; repeat (n) @(posedge sys_clk); #1 dcu_restart = 0; wait (o_ready !== 1'b1); end endtask
  task reset_soc(input integer n);
    begin @(posedge sys_clk) #1 soc_reset = 1; repeat (n) @(posedge sys_clk); #1 soc_reset = 0; wait (o_sys_rst === 1'b1); wait (o_sys_rst === 1'b0); end endtask

  integer i;
  initial begin
    #1 begin_scene; play; steady = 1; #200 steady = 0; end_scene("power-up", 1);
    begin_scene; for (i = 0; i < 4; i = i + 1) begin restart(i == 2 ? 30 : 1); play; end end_scene("4 restarts of the DCU", 1);
    begin_scene; for (i = 0; i < 3; i = i + 1) begin reset_soc(i == 1 ? 40 : 1); play; end end_scene("3 resets of the SoC", 1);
    begin_scene; restart(1); #700 reset_soc(1); play; end_scene("a reset of the SoC inside a restart", 1);
    begin_scene; restart(1); #3000 reset_soc(1); play; end_scene("a reset of the SoC while the PLL locks", 1);
    $display("     enables off %0.0f ns before the first bad edge at least, on %0.0f ns after the last", before_min, after_min);
    check(before_min >= 100 && before_min < 1e8, "the enables were off at least 100 ns before the clock went bad");
    check(after_min >= 500 && after_min < 1e8, "and came back at least 0.5 us after its last bad edge (the board's build: 16 us)");
    check(pll_resets == 0, "software's reset never reaches the RST pin of the sys PLL");
    SUSPECT0
    SHUTSCENE
    // unannounced: the clock stops dead with the memories open; it comes back wild when the DCU is reset
    begin_scene; lose_dead = 1; lose_lock = 1; wait (o_ready !== 1'b1); lose_lock = 0; play; end_scene("a clock that dies and comes back wild", 1);
    SUSPECT1
    // unannounced: the PLL loses lock and the clock runs wild until the loss is reported
    begin_scene; lose_dead = 0; t0 = $realtime; lose_lock = 1; wait (o_ready !== 1'b1); lose_lock = 0; play; end_scene("a PLL that loses lock unannounced", 0);
    check(bad_on > 0, "unannounced: bad edges do reach the open memories (no gate can stop that)");
    check(last_hit - t0 < LOL_LATE + 300, "but none later than 0.3 us after the loss is reported");
    SUSPECT1
    if (fails == 0) $display("tb_memgate: ALL CHECKS PASS"); else $display("tb_memgate: %0d FAILURES", fails);
    $finish;
  end
  initial begin #3000000 $display("FAIL timeout"); $finish; end
endmodule
"""


def stubs(share):
    """The black boxes with bodies: the module headers are Yosys's own (cells_bb.v, cells_sim.v)."""
    text = open(os.path.join(share, "cells_bb.v")).read()
    sim = open(os.path.join(share, "cells_sim.v")).read()
    out = []
    for name, body in BODY.items():
        src, real = (sim, "DP16KD") if name == "EBR_WATCH" else (text, name)
        m = re.search(r"^module %s\b.*?^endmodule" % real, src, re.M | re.S)
        out.append(m.group(0).replace("module " + real, "module " + name, 1)[:-len("endmodule")] + body + "endmodule\n")
    return "\n".join(out)


def sh(cmd, log):
    with open(os.path.join(OUT, log), "w") as f:
        r = subprocess.run(cmd, cwd=OUT, stdout=f, stderr=subprocess.STDOUT)
    text = open(os.path.join(OUT, log)).read()
    if r.returncode:
        sys.exit(f"{cmd[0]} failed:\n{text[-3000:]}")
    return text


def part_a():
    share = os.path.join(os.environ["OSS_CAD_SUITE"], "share", "yosys", "ecp5")
    s = Slice()
    v = lx_convert(s, ios=set(s.io.values()), name="slice", special_overrides=lattice_ecp5_trellis_special_overrides)
    cwd = os.getcwd(); os.chdir(OUT)
    v.write("slice.v"); os.chdir(cwd)
    open(os.path.join(OUT, "slice.ys"), "w").write(
        "read_verilog slice.v\nsynth_ecp5 -top slice\nselect -assert-min 6 t:DP16KD\nchtype -set EBR_WATCH t:DP16KD\n"
        "write_verilog -noattr -norename net.v\n")
    sh(["yosys", "-q", "slice.ys"], "yosys.log")
    names = list(s.io)
    ports = ", ".join(f".{n}({n})" for n in names if not n.startswith("pat_"))
    tb = TB.replace("PORTS", ports)
    tb = tb.replace("GATEWIRES", "wire o_suspect; reg suspect_clear = 0, shut = 0;" if s.gated else "")
    tb = tb.replace("SUSPECT0", 'check(o_suspect === 1\'b0, "announced restarts leave mem_suspect clear");' if s.gated else "")
    # as the firmware does it (pmcu.c pod_quiesce(), pod_resume()); the TX PLL never reports its loss of lock
    tb = tb.replace("SHUTSCENE", 'begin_scene; @(posedge sys_clk) #1 shut = 1; repeat (100) @(posedge sys_clk); unseen = 1; '
                    'lose_lock = 1; #3000 restart(1); lose_lock = 0; unseen = 0; repeat (4) @(posedge sys_clk); #1 shut = 0; play; '
                    'end_scene("the reference stopped on purpose, shut first", 1); '
                    'check(o_suspect === 1\'b0, "and mem_suspect stays clear");' if s.gated else "")
    tb = tb.replace("SUSPECT1", 'check(o_suspect === 1\'b1, "mem_suspect is set"); @(posedge sys_clk) #1 suspect_clear = 1; '
                    '@(posedge sys_clk) #1 suspect_clear = 0; #100 check(o_suspect === 1\'b0, "and can be cleared");' if s.gated else "")
    open(os.path.join(OUT, "tb.v"), "w").write(tb)
    open(os.path.join(OUT, "stubs.v"), "w").write("`timescale 1ns/1ps\n" + stubs(share))
    sh(["iverilog", "-g2012", "-o", "tb.vvp", "-s", "tb", "-I", share, "tb.v", "stubs.v", "net.v",
        os.path.join(share, "cells_sim.v")], "iverilog.log")
    text = sh(["vvp", "-n", "tb.vvp"], "vvp.log")
    print(text.strip())
    return "ALL CHECKS PASS" in text


TB_B = r"""`timescale 1ns/1ps
module tb;
  reg dp_clk = 0, sys_clk = 0, rst = 1;  always #4 dp_clk = ~dp_clk;  always #8 sys_clk = ~sys_clk;
  reg start = 0, mem_en = 1, we = 0, tab_we = 0;  reg [6:0] adr = 0;  reg [39:0] dat = 0;
  reg [9:0] tab_adr = 0;  reg [27:0] tab_w = 0;  wire [27:0] tab_r;
  wire [39:0] out_a, out_b;  wire run_a, run_b;  wire [12:0] pos_a, pos_b;
  regs dut(.dp_clk(dp_clk), .sys_clk(sys_clk), .dp_rst(rst), .sys_rst(rst), .start(start), .mem_en(mem_en), .we(we), .adr(adr),
           .dat(dat), .out_a(out_a), .out_b(out_b), .run_a(run_a), .run_b(run_b), .pos_a(pos_a), .pos_b(pos_b),
           .tab_adr(tab_adr), .tab_we(tab_we), .tab_w(tab_w), .tab_r(tab_r));
  integer i, f, fails = 0, zeros = 0, wrong = 0, same = 0, lost = 0;
  task check(input ok, input [8*100-1:0] what);
    begin if (ok) $display("ok   %0s", what); else begin fails = fails + 1; $display("FAIL %0s", what); end end endtask
  always @(posedge dp_clk) if (run_b) begin
    if (pos_a !== pos_b || !run_a) lost = lost + 1;
    if (out_a === out_b) same = same + 1; else if (out_a === 40'd0) zeros = zeros + 1; else wrong = wrong + 1; end
  initial begin
    repeat (8) @(posedge sys_clk); #1 rst = 0;
    for (i = 0; i < 102; i = i + 1) begin @(posedge sys_clk) #1 we = 1; adr = i; dat = {8'h80 | i[7:0], $random} ; end
    @(posedge sys_clk) #1 we = 0;
    @(posedge dp_clk) #1 start = 1; @(posedge dp_clk) #1 start = 0;
    repeat (150) @(posedge dp_clk);
    #1 check(zeros == 0 && wrong == 0 && same > 100, "open: the player with the gate sends what the one without does");
    same = 0; #1 mem_en = 0; repeat (6) @(posedge dp_clk); #1 zeros = 0; wrong = 0; same = 0;
    repeat (200) @(posedge dp_clk); #1 check(zeros == 200 && wrong == 0, "shut: zeros only, from 6 cycles on");
    mem_en = 1; repeat (8) @(posedge dp_clk); #1 zeros = 0; wrong = 0; same = 0;
    repeat (300) @(posedge dp_clk); #1 check(same == 300, "open again: the right bits, from 8 cycles on");
    check(lost == 0, "its place in the pattern was right in every cycle");
    f = $fopen("table.txt", "w");
    for (i = 0; i < 1024; i = i + 1) begin @(posedge sys_clk) #1 tab_adr = i; @(posedge sys_clk) #1 $fdisplay(f, "%h", tab_r); end
    $fclose(f);
    @(posedge sys_clk) #1 tab_adr = 77; tab_w = 28'h5A5A5A5; tab_we = 1; @(posedge sys_clk) #1 tab_we = 0;
    @(posedge sys_clk) #1 check(tab_r === 28'h5A5A5A5, "an entry of the NCO tables is written and read back");
    @(posedge sys_clk) #1 tab_adr = 78; @(posedge sys_clk) #1 check(tab_r !== 28'h5A5A5A5, "its neighbour is not");
    if (fails == 0) $display("tb_memregs: ALL CHECKS PASS"); else $display("tb_memregs: %0d FAILURES", fails);
    $finish;
  end
endmodule
"""


def part_b():
    from cores.patplayer import PatternPlayer
    from cores.ddc import DDC, nco_table
    m, ios = Module(), {}
    def io(name, *sigs, out=False):
        p = Signal(len(sigs[0]), name=name)
        ios[name] = p
        for s in sigs:
            m.comb += p.eq(s) if out else s.eq(p)
    for cd in ("dp", "sys"):
        c = ClockDomain(cd)
        setattr(m.clock_domains, "cd_" + cd, c)
        ios[cd + "_clk"], ios[cd + "_rst"] = c.clk, c.rst
    a, b, d = PatternPlayer(128), PatternPlayer(128), DDC(5e9)
    m.submodules += a, b, d
    m.comb += [x.eq(v) for p in (a, b) for x, v in ((p.k, 100), (p.r, 13), (p.q0, 97), (p.s0, 5), (p.enable, 1))]
    io("start", a.start, b.start); io("mem_en", a.mem_en)
    io("we", a.we, b.we); io("adr", a.adr, b.adr); io("dat", a.dat_w, b.dat_w)
    for t, p in (("a", a), ("b", b)):
        io("out_" + t, p.out, out=True); io("run_" + t, p.running, out=True); io("pos_" + t, p.pos, out=True)
    io("tab_adr", d.tab_adr); io("tab_we", d.tab_we); io("tab_w", d.tab_dat_w); io("tab_r", d.tab_dat_r, out=True)
    cwd = os.getcwd(); os.chdir(OUT)
    lx_convert(m, ios=set(ios.values()), name="regs", special_overrides=lattice_ecp5_trellis_special_overrides).write("regs.v")
    os.chdir(cwd)
    open(os.path.join(OUT, "tb_b.v"), "w").write(TB_B)
    sh(["iverilog", "-g2012", "-o", "tb_b.vvp", "-s", "tb", "tb_b.v", "regs.v"], "iverilog_b.log")
    text = sh(["vvp", "-n", "tb_b.vvp"], "vvp_b.log")
    print(text.strip())
    cos_t, sin_t = nco_table()
    want = [(c & 0x3fff) | (s & 0x3fff) << 14 for c, s in zip(cos_t, sin_t)]
    got = [int(x, 16) for x in open(os.path.join(OUT, "table.txt")).read().split()]
    ok = got == want
    print(("ok  " if ok else "FAIL") + " the NCO tables' 1024 entries read back through the sys port equal nco_table()")
    q = [int(x) for x in re.search(r"\{([-\d,\s]+)\}", open(os.path.join(GW, "firmware", "nco_table.h")).read()).group(1).split(",") if x.strip()]
    def cos_fw(k):                                          # as nco_table.h's nco_cos()
        k %= 1024
        k = min(k, 1024 - k)
        return q[k] if k <= 256 else -q[512 - k]
    fw = len(q) == 257 and all(cos_fw(k) == cos_t[k] and cos_fw(k + 768) == sin_t[k] for k in range(1024))
    print(("ok  " if fw else "FAIL") + " and the firmware's table (firmware/nco_table.h), which memcheck compares them with, is the same")
    return ok and fw and "ALL CHECKS PASS" in text


if __name__ == "__main__":
    ok = part_a()
    if os.path.exists(os.path.join(GW, "cores", "memgate.py")):
        ok &= part_b()
    else:
        print("     (part B: this gateware has no memory gate)")
    print("tb_memgate: all parts pass" if ok else "tb_memgate: FAILED")
    sys.exit(0 if ok else 1)
