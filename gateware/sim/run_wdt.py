#!/usr/bin/env python3
"""Simulate WDT_KICK's kicker (cores/wdt.py) in Icarus, with its times scaled down: a lease of 400 sys cycles, a boot
grace of 2,000, a half-period of 20 (the SoC's: 2.1 s, 60 s, 125 ms).

Checks, in order, on one kicker:
  1. the boot grace: it toggles from reset, every 20 cycles, and stops at the end of the grace (no kick written);
  2. a write of KICK_KEY restarts it, and it toggles for the lease (400 cycles) and then stops: a hung CPU stops it;
  3. kicks written every 300 cycles keep it toggling without a gap of more than one half-period, for 3,000 cycles;
  4. a wrong value is ignored (counted, no lease);
  5. STOP_KEY stops it at once, and a later KICK_KEY does not restart it (until the next reset);
  6. a reset (the SoC's) starts the boot grace again;
and a second kicker built free-running (the CPU-less test builds) toggles for ever.  The status word's bits follow.
"""
import os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
GW = os.path.normpath(os.path.join(HERE, ".."))
sys.path.insert(0, GW)
OUT = os.path.join(GW, "build", "sim", "wdt")
LEASE, GRACE, HALF = 400, 2000, 20


def build():
    from migen import Module, Signal
    from migen.fhdl.verilog import convert
    from cores.wdt import WdtKicker, KICK_KEY, STOP_KEY
    w = Module()
    we, data = Signal(name="we"), Signal(32, name="wdata")
    pin, pin_fr = Signal(name="pin"), Signal(name="pin_fr")
    st, st_fr = Signal(32, name="st"), Signal(32, name="st_fr")
    k = WdtKicker(pin, LEASE, GRACE, HALF, wr=(we, data))
    fr = WdtKicker(pin_fr, LEASE, GRACE, HALF, free_run=True, wr=(Signal(name="fr_we"), Signal(32, name="fr_wd")))
    w.submodules.k, w.submodules.fr = k, fr
    w.comb += [st.eq(k.status_word), st_fr.eq(fr.status_word)]
    os.makedirs(OUT, exist_ok=True)
    convert(w, ios={we, data, pin, pin_fr, st, st_fr}, name="wdtwrap").write(os.path.join(OUT, "wdtwrap.v"))
    return KICK_KEY, STOP_KEY


TB = r"""`timescale 1ns/1ps
module tb;
  reg sys_clk = 0, sys_rst = 1;
  always #8 sys_clk = ~sys_clk;
  reg we = 0; reg [31:0] wdata = 0;
  wire pin, pin_fr; wire [31:0] st, st_fr;
  wdtwrap dut(.sys_clk(sys_clk), .sys_rst(sys_rst), .we(we), .wdata(wdata), .pin(pin), .pin_fr(pin_fr), .st(st),
              .st_fr(st_fr));
  integer f, c, edges, last, gap, maxgap, first, lastedge, edges_fr;
  reg prev, prev_fr, q_fr = 0;
  integer fr_total = 0;
  always @(posedge sys_clk) begin q_fr <= pin_fr; if (pin_fr != q_fr) fr_total = fr_total + 1; end
  task kick(input [31:0] v); begin we = 1; wdata = v; @(posedge sys_clk); #1; we = 0; wdata = 0; end endtask
  // count edges over n cycles: edges, the first and last edge's cycle, the longest gap between edges
  task watch(input integer n); begin
    edges = 0; first = -1; lastedge = -1; maxgap = 0; last = 0; edges_fr = 0;
    for (c = 0; c < n; c = c + 1) begin
      prev = pin; prev_fr = pin_fr; @(posedge sys_clk); #1;
      if (pin != prev) begin
        edges = edges + 1; if (first < 0) first = c;
        if (lastedge >= 0 && c - lastedge > maxgap) maxgap = c - lastedge;
        lastedge = c;
      end
      if (pin_fr != prev_fr) edges_fr = edges_fr + 1;
    end
  end endtask
  initial begin
    f = $fopen("out.txt", "w");
    repeat (3) @(posedge sys_clk); #1; sys_rst = 0;
    // 1. the boot grace (2000 cycles from reset), then silence
    watch(@GRACE@ + 200);
    $fwrite(f, "GRACE %0d %0d %0d %0d %0d\n", edges, first, lastedge, maxgap, edges_fr);
    $fwrite(f, "ST1 %0d\n", st);
    // 2. one kick: a lease of 400 cycles
    kick(@KICK@);
    watch(@LEASE@ + 200);
    $fwrite(f, "LEASE %0d %0d %0d %0d\n", edges, first, lastedge, maxgap);
    $fwrite(f, "ST2 %0d\n", st);
    // 3. kicks every 300 cycles for 3000 cycles
    edges = 0; maxgap = 0; lastedge = -1; gap = 0;
    begin : kicking
      integer i, j, e, lg, mg;
      e = 0; lg = -1; mg = 0;
      for (i = 0; i < 10; i = i + 1) begin
        kick(@KICK@);
        for (j = 0; j < 299; j = j + 1) begin
          prev = pin; @(posedge sys_clk); #1;
          if (pin != prev) begin e = e + 1; if (lg >= 0 && (300 * i + j) - lg > mg) mg = (300 * i + j) - lg; lg = 300 * i + j; end
        end
      end
      $fwrite(f, "KEPT %0d %0d\n", e, mg);
    end
    // 4. a wrong value, after the lease has run out
    watch(@LEASE@ + 100);
    kick(32'h12345678);
    watch(300);
    $fwrite(f, "WRONG %0d %0d\n", edges, (st >> 8) & 255);
    // 5. kick, then STOP at once, then KICK again: nothing
    kick(@KICK@); watch(50); kick(@STOP@); watch(100); kick(@KICK@); watch(@LEASE@);
    $fwrite(f, "STOP %0d %0d\n", edges, st & 31);
    // 6. a reset: the grace again
    sys_rst = 1; @(posedge sys_clk); #1; sys_rst = 0;
    watch(300);
    $fwrite(f, "RESET %0d %0d\n", edges, st & 31);
    $fwrite(f, "FR %0d %0d\n", fr_total, st_fr & 31);
    $fclose(f); $finish;
  end
endmodule
"""


def main():
    kick, stop = build()
    tb = TB.replace("@GRACE@", str(GRACE)).replace("@LEASE@", str(LEASE)).replace("@KICK@", f"32'h{kick:08X}") \
           .replace("@STOP@", f"32'h{stop:08X}")
    open(os.path.join(OUT, "tb_wdt.v"), "w").write(tb)
    subprocess.check_call(["iverilog", "-g2012", "-o", os.path.join(OUT, "tb.vvp"), os.path.join(OUT, "tb_wdt.v"),
                           os.path.join(OUT, "wdtwrap.v")])
    subprocess.check_call(["vvp", "-n", os.path.join(OUT, "tb.vvp")], cwd=OUT, stdout=subprocess.DEVNULL)
    r = {}
    for l in open(os.path.join(OUT, "out.txt")):
        p = l.split()
        r[p[0]] = [int(x) for x in p[1:]]
    ok = True

    def check(cond, text):
        nonlocal ok
        ok &= bool(cond)
        print(("PASS" if cond else "FAIL") + "  " + text)

    e, first, last, gap, efr = r["GRACE"]
    want = GRACE // HALF
    check(abs(e - want) <= 1 and gap == HALF and abs(last - GRACE) <= HALF + 3,
          f"boot grace: {e} edges (want {want} +-1), every {gap} cycles (want {HALF}), the last at cycle {last} "
          f"(the grace ends at {GRACE})")
    st = r["ST1"][0]
    check(st & 0x1E == 0x4, f"after the grace: status {st:#x}: not toggling, [2] still set (no kick since reset: the "
          f"grace ran out), not stopped, not free-run")
    e, first, last, gap = r["LEASE"]
    check(abs(e - LEASE // HALF) <= 1 and first <= HALF + 2 and abs(last - LEASE) <= HALF + 3,
          f"one kick: {e} edges over its lease (want {LEASE // HALF} +-1), the first at {first}, the last at {last} "
          f"(the lease ends at {LEASE}): a CPU that stops kicking stops the pin")
    st = r["ST2"][0]
    check(st >> 16 == 1 and st & 0x6 == 0, f"status {st:#x}: one lease given, no longer toggling, grace over")
    e, mg = r["KEPT"]
    check(e >= 10 * 299 // HALF - 2 and mg == HALF, f"kicks every 300 cycles: {e} edges in 2,990 cycles, never more "
          f"than {mg} cycles apart (want {HALF})")
    e, bad = r["WRONG"]
    check(e == 0 and bad == 1, f"a wrong value: {e} edges, counted {bad} time(s) (want 0 and 1)")
    e, s = r["STOP"]
    check(e == 0 and s & 0x8 and not s & 0x2, f"STOP: {e} edges after it, through a later KICK (want 0); status "
          f"[3] stopped {s >> 3 & 1}, [1] toggling {s >> 1 & 1}")
    e, s = r["RESET"]
    check(e >= 300 // HALF - 1 and s & 0x6 == 0x6 and not s & 0x8, f"a reset: the grace again ({e} edges in 300 "
          f"cycles), status {s:#x} (toggling, grace, not stopped)")
    e, s = r["FR"]
    check(e > 300 and s & 0x12 == 0x12, f"free-running (no CPU): {e} edges since the start, status {s:#x}")
    print("tb_wdt: " + ("PASS" if ok else "FAIL") + " (9 checks)")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
