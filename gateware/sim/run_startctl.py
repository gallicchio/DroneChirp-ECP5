#!/usr/bin/env python3
"""The start control's registered mode-3 compare (cores/timing.py StartControl) against the old combinational one,
cycle for cycle, in Icarus.

Both are built side by side on the same inputs. OldStartControl below is the code before 2026-11-26, verbatim.
Every dp cycle the testbench compares every output of the two (start, stop, armed, start_count, n_starts); any
difference is a failure. `count` is the testbench's model of Timebase's: +1 every cycle, 0 on reset. To reach the
48-bit wrap it is also loaded (a "jump") while nothing is armed; the real counter is never loaded, so each jump
is followed by a few idle cycles. The scenarios, each with the start counts it must give:
  1. a target in the future                         -> a start at the target
  2. armed in the same cycle as target = count + 1  -> a start at count + 1 (the nearest reachable)
  3. armed in the cycle where count == target       -> none (the arm takes priority; the target is then past)
  4. a target in the past                           -> none
  5. re-arms: armed again while armed -> one start; armed after the start with the same (past) target -> none;
     the target moved while armed -> a start at the new one; cancel then arm -> a start
  6. the counter's wrap: targets 0, 1, 2^48 - 1 and 5, armed just before the wrap -> a start at each
  7. a dp reset, then armed in the first cycle out of it: targets 3 and 1 -> a start at each; target 0 -> none
  8. modes 0 (at once) and 1 (a PPS edge) still work (their path is unchanged)
"""
import os, re, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
GW = os.path.normpath(os.path.join(HERE, ".."))
sys.path.insert(0, GW)
OUT = os.path.join(GW, "build", "sim", "startctl")
WRAP = 1 << 48


def old_start_control():
    """StartControl as it was before 2026-11-26 (mode 3: a combinational count == target)."""
    from migen import Signal, Case, If
    from litex.gen import LiteXModule

    class OldStartControl(LiteXModule):
        def __init__(self, count, pps_edges):
            self.arm = Signal()
            self.cancel = Signal()
            self.mode = Signal(2)
            self.target = Signal(48)
            self.start = Signal()
            self.stop = Signal()
            self.armed = Signal()
            self.start_count = Signal(48)
            self.n_starts = Signal(16)
            fire = Signal()
            self.comb += Case(self.mode, {
                0: fire.eq(1),
                1: fire.eq(pps_edges[0]),
                2: fire.eq(pps_edges[1]),
                3: fire.eq(count == self.target),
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
    return OldStartControl


def build():
    from migen import Module, Signal
    from migen.fhdl.verilog import convert
    from cores.timing import StartControl
    w = Module()
    count = Signal(48, name="count")
    arm, cancel = Signal(name="arm"), Signal(name="cancel")
    mode, target, pps = Signal(2, name="mode"), Signal(48, name="target"), Signal(2, name="pps")
    ios = {count, arm, cancel, mode, target, pps}
    for tag, cls in (("n", StartControl), ("o", old_start_control())):
        sc = cls(count, [pps[0], pps[1]])
        setattr(w.submodules, f"sc_{tag}", sc)
        w.comb += [sc.arm.eq(arm), sc.cancel.eq(cancel), sc.mode.eq(mode), sc.target.eq(target)]
        for nm in ("start", "stop", "armed", "start_count", "n_starts"):
            s = getattr(sc, nm)
            p = Signal(len(s), name=f"{tag}_{nm}")
            w.comb += p.eq(s)
            ios.add(p)
    os.makedirs(OUT, exist_ok=True)
    convert(w, ios=ios, name="scwrap").write(os.path.join(OUT, "scwrap.v"))


TB = r"""`timescale 1ns/1ps
module tb;
  reg dp_clk = 0, dp_rst = 1;
  always #4 dp_clk = ~dp_clk;
  // Timebase's counter: +1 every cycle, 0 on reset; `jump` loads it (only while nothing is armed)
  reg [47:0] count = 0, jump_to = 0; reg jump = 0;
  always @(posedge dp_clk) count <= dp_rst ? 48'd0 : (jump ? jump_to : count + 48'd1);
  reg arm = 0, cancel = 0; reg [1:0] mode = 3, pps = 0; reg [47:0] target = 0;
  wire n_start, n_stop, n_armed, o_start, o_stop, o_armed;
  wire [47:0] n_start_count, o_start_count; wire [15:0] n_n_starts, o_n_starts;
  scwrap dut(.dp_clk(dp_clk), .dp_rst(dp_rst), .count(count), .arm(arm), .cancel(cancel), .mode(mode),
    .target(target), .pps(pps), .n_start(n_start), .n_stop(n_stop), .n_armed(n_armed),
    .n_start_count(n_start_count), .n_n_starts(n_n_starts), .o_start(o_start), .o_stop(o_stop),
    .o_armed(o_armed), .o_start_count(o_start_count), .o_n_starts(o_n_starts));
  integer f, cyc = 0, mism = 0;
  always @(posedge dp_clk) begin
    #1;
    cyc = cyc + 1;
    if ({n_start, n_stop, n_armed, n_start_count, n_n_starts} !== {o_start, o_stop, o_armed, o_start_count, o_n_starts}) begin
      mism = mism + 1;
      $fwrite(f, "MISMATCH cycle=%0d count=%0d new=%b%b%b,%0d,%0d old=%b%b%b,%0d,%0d\n", cyc, count, n_start, n_stop,
              n_armed, n_start_count, n_n_starts, o_start, o_stop, o_armed, o_start_count, o_n_starts);
    end
    if (n_start) $fwrite(f, "START new %0d\n", n_start_count);
    if (o_start) $fwrite(f, "START old %0d\n", o_start_count);
  end
  task idle(input integer n); integer i; begin for (i = 0; i < n; i = i + 1) @(negedge dp_clk); end endtask
  task pulse_arm; begin @(negedge dp_clk); arm = 1; @(negedge dp_clk); arm = 0; end endtask
  task pulse_cancel; begin @(negedge dp_clk); cancel = 1; @(negedge dp_clk); cancel = 0; end endtask
  task scen(input [8*24-1:0] name); begin $fwrite(f, "SCEN %0s\n", name); end endtask
  task tgt; begin $fwrite(f, "TARGET %0d\n", target); end endtask
  task jump_near(input [47:0] v); begin   // load the counter, then let it run: only while disarmed
    @(negedge dp_clk); jump = 1; jump_to = v; @(negedge dp_clk); jump = 0; idle(4);
  end endtask
  task reset_dp(input integer n); begin @(negedge dp_clk); dp_rst = 1; idle(n); dp_rst = 0; end endtask
  initial begin
    f = $fopen("out.txt", "w");
    idle(3); dp_rst = 0; idle(100);
    mode = 3;
    scen("future");      target = count + 40; tgt; idle(2); pulse_arm; idle(60);
    scen("same_cycle");  @(negedge dp_clk); target = count + 1; tgt; arm = 1; @(negedge dp_clk); arm = 0; idle(10);
    scen("arm_on_hit");  @(negedge dp_clk); target = count; arm = 1; @(negedge dp_clk); arm = 0; idle(20);
                         pulse_cancel; idle(5);
    scen("past");        target = count - 10; idle(2); pulse_arm; idle(200); pulse_cancel; idle(5);
    scen("rearm_armed"); target = count + 30; tgt; idle(2); pulse_arm; idle(10); pulse_arm; idle(40);
    scen("rearm_past");  pulse_arm; idle(100); pulse_cancel; idle(5);
    scen("retarget");    target = count + 200; idle(2); pulse_arm; idle(20); target = count + 30; tgt; idle(60);
    scen("cancel_arm");  target = count + 50; tgt; idle(2); pulse_arm; idle(5); pulse_cancel; idle(5); pulse_arm;
                         idle(60);
    scen("wrap_t0");     jump_near(48'hFFFFFFFFFFFF - 39); target = 0;  idle(2); pulse_arm; idle(60);
    scen("wrap_t1");     jump_near(48'hFFFFFFFFFFFF - 39); target = 1;  idle(2); pulse_arm; idle(60);
    scen("wrap_tmax");   jump_near(48'hFFFFFFFFFFFF - 39); target = 48'hFFFFFFFFFFFF; idle(2); pulse_arm; idle(60);
    scen("wrap_t5");     jump_near(48'hFFFFFFFFFFFF - 39); target = 5;  idle(2); pulse_arm; idle(60);
    scen("reset_t3");    target = 3; reset_dp(3); arm = 1; @(negedge dp_clk); arm = 0; idle(20);
    scen("reset_t1");    target = 1; reset_dp(3); arm = 1; @(negedge dp_clk); arm = 0; idle(20);
    scen("reset_t0");    target = 0; reset_dp(3); arm = 1; @(negedge dp_clk); arm = 0; idle(50); pulse_cancel; idle(5);
    scen("mode0");       mode = 0; idle(2); pulse_arm; idle(10);
    scen("mode1");       mode = 1; idle(2); pulse_arm; idle(10); @(negedge dp_clk); pps = 1; @(negedge dp_clk); pps = 0;
                         idle(10); mode = 3;
    scen("end");
    $fwrite(f, "DONE cycles=%0d mismatches=%0d\n", cyc, mism);
    $fclose(f);
    $finish;
  end
endmodule
"""


def main():
    build()
    open(os.path.join(OUT, "tb_startctl.v"), "w").write(TB)
    subprocess.check_call(["iverilog", "-g2012", "-o", os.path.join(OUT, "tb.vvp"), os.path.join(OUT, "tb_startctl.v"),
                           os.path.join(OUT, "scwrap.v")])
    subprocess.check_call(["vvp", "-n", os.path.join(OUT, "tb.vvp")], cwd=OUT, stdout=subprocess.DEVNULL)
    lines = open(os.path.join(OUT, "out.txt")).read().splitlines()
    scen, starts, mism, done = None, {}, [], None
    order = []
    for l in lines:
        p = l.split()
        if p[0] == "SCEN":
            scen = p[1]
            order.append(scen)
            starts[scen] = {"new": [], "old": []}
        elif p[0] == "TARGET":
            starts[scen]["target"] = int(p[1])
        elif p[0] == "START":
            starts[scen][p[1]].append(int(p[2]))
        elif p[0] == "MISMATCH":
            mism.append(l)
        elif p[0] == "DONE":
            done = dict(re.findall(r"(\w+)=(\d+)", l))
    m = WRAP - 1
    # the expected start counts, from each scenario's construction (see the docstring): "T" one start at the
    # scenario's target (its last TARGET line), a number that many starts (modes 0 and 1), a list those counts
    want = {"future": "T", "same_cycle": "T", "arm_on_hit": [], "past": [], "rearm_armed": "T", "rearm_past": [],
            "retarget": "T", "cancel_arm": "T", "wrap_t0": [0], "wrap_t1": [1], "wrap_tmax": [m], "wrap_t5": [5],
            "reset_t3": [3], "reset_t1": [1], "reset_t0": [], "mode0": 1, "mode1": 1, "end": []}
    ok, n_cases = True, 0
    for sc in order:
        new, old = starts[sc]["new"], starts[sc]["old"]
        w = want[sc]
        if w == "T":
            w = [starts[sc]["target"]]
        good = new == old and (len(new) == w if isinstance(w, int) else new == w)
        n_cases += 1
        ok &= good
        print(("PASS" if good else "FAIL") + f"  {sc}: starts at {new} (old compare {old}; want "
              f"{w if isinstance(w, list) else str(w) + ' start(s)'})")
    good = not mism and done is not None
    ok &= good
    print(("PASS" if good else "FAIL") + f"  cycle for cycle: {done and done['mismatches']} mismatching cycles in "
          f"{done and done['cycles']} (start, stop, armed, start_count, n_starts)")
    for l in mism[:10]:
        print("   ", l)
    print(f"tb_startctl: {'PASS' if ok else 'FAIL'}: {n_cases + 1} checks, {done and done['cycles']} cycles, "
          f"{len(mism)} mismatches against the old compare")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
