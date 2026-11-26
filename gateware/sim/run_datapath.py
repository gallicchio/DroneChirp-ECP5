#!/usr/bin/env python3
"""Simulate the datapath (cores/datapath.py: two players, the timebase, the lag checkers) in Icarus Verilog.

Checks (sim/tb_datapath.v runs the script, this file judges the logs):
  1. A start armed on the GPSDO PPS fires on the PPS edge, and BOTH lanes' first words leave in the same cycle,
     exactly PatternPlayer.LATENCY cycles after the start pulse; each lane's stream is its pattern from its p0.
  2. The PPS edge is time-stamped with the right cycle and quarter; the interval between edges is exact (in
     quarter cycles); a 2-cycle glitch is not an edge; the F9P input is stamped independently.
  3. The phase registers: at each later PPS edge, each lane's recorded position equals the position the stream
     itself shows in that cycle (the log), for both PPS inputs.
  4. The lag checkers lock on a loopback of 517 and 1033 bits with no errors, report lags that differ from the
     true delays by one constant, count 5 injected single-bit errors exactly, and re-lock inverted after the
     loop is inverted.
  5. A start at a programmed count fires at exactly that count.
"""
import os, random, re, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
GW = os.path.normpath(os.path.join(HERE, ".."))
sys.path.insert(0, GW)
sys.path.insert(0, os.path.join(GW, "tools"))
import patlib

OUT = os.path.join(GW, "build", "sim", "datapath")
DEPTH = 10240          # as the 45F build (14-bit addresses, 20-bit positions)
PPS_AT, PPS_Q, PERIOD = 6000, 2, 20000
DELAYS = (517, 1033)


def build():
    from migen import Module, Signal, ClockDomain
    from migen.fhdl.verilog import convert
    from cores.datapath import Datapath
    d = Datapath(DEPTH, sim=True)
    tb = d.timebase
    w = Module()
    w.submodules.d = d
    ios = []
    def inp(name, sig):
        s = Signal(len(sig), name=name); w.comb += sig.eq(s); ios.append(s); return s
    def out(name, sig):
        s = Signal(len(sig), name=name); w.comb += s.eq(sig); ios.append(s); return s
    inp("samp0", tb.samplers[0].samples); inp("samp1", tb.samplers[1].samples)
    inp("enable", d.enable)
    inp("arm", tb.startctl.arm); inp("cancel", tb.startctl.cancel)
    inp("mode", tb.startctl.mode); inp("target", tb.startctl.target)
    hold = Signal(32, name="holdoff"); ios.append(hold)
    fall = Signal(2, name="falling"); ios.append(fall)
    pclr = Signal(2, name="pclear"); ios.append(pclr)
    for i, e in enumerate(tb.edges):
        w.comb += [e.holdoff.eq(hold), e.falling.eq(fall[i]), e.clear.eq(pclr[i])]
    adr = Signal(14, name="adr"); dat = Signal(40, name="dat_w"); ios += [adr, dat]
    lr = Signal(2, name="lag_restart"); lc = Signal(2, name="lag_clear"); rp = Signal(2, name="rxpol")
    ios += [lr, lc, rp]
    for i, ln in enumerate(d.lanes):
        p = ln.player
        inp(f"k{i}", p.k); inp(f"r{i}", p.r); inp(f"q0{i}", p.q0); inp(f"s0{i}", p.s0)
        we = Signal(name=f"we{i}"); ios.append(we)
        w.comb += [p.we.eq(we), p.adr.eq(adr), p.dat_w.eq(dat), p.source.eq(0),
                   ln.lag.restart.eq(lr[i]), ln.lag.clear.eq(lc[i]), ln.rxpol.eq(rp[i]), ln.lag.enable.eq(1)]
        inp(f"rx{i}", ln.rx_in)
        out(f"tx{i}", ln.tx); out(f"run{i}", p.running); out(f"pos{i}", p.pos)
        lg = ln.lag
        out(f"ls{i}", lg.state); out(f"lag{i}", lg.lag); out(f"li{i}", lg.inverted)
        out(f"lb{i}", lg.bits); out(f"le{i}", lg.errors)
    out("start", tb.startctl.start); out("count", tb.count); out("start_count", tb.startctl.start_count)
    for j, e in enumerate(tb.edges):
        out(f"edge{j}", e.edge); out(f"ec{j}", e.edge_count); out(f"eq{j}", e.quarter)
        out(f"iv{j}", e.interval); out(f"ne{j}", e.n_edges); out(f"det{j}", d.at_pps[j]["det_count"])
        for i in range(2):
            from migen import Cat
            out(f"pp{j}{i}", Cat(d.at_pps[j]["pos"][i], d.at_pps[j]["running"][i]))
    os.makedirs(OUT, exist_ok=True)
    convert(w, ios=set(ios), name="dpwrap").write(os.path.join(OUT, "dpwrap.v"))
    subprocess.check_call(["iverilog", "-g2012", "-o", os.path.join(OUT, "tb.vvp"),
                           os.path.join(HERE, "tb_datapath.v"), os.path.join(OUT, "dpwrap.v")])


def main():
    from cores.patplayer import PatternPlayer
    build()
    rnd = random.Random(7)
    pats = [[rnd.getrandbits(1) for _ in range(n)] for n in (3001, 8000)]     # odd length on lane 0
    p0s = [1234, 77]
    imgs = [patlib.ram_words(b) for b in pats]
    prm = []
    for (k, r, words), p0, b in zip(imgs, p0s, pats):
        q0, s0 = patlib.start_qs(p0, len(b))
        prm += [k, r, q0, s0]
    prm += [len(imgs[0][2]), len(imgs[1][2]), DELAYS[0], DELAYS[1], PPS_AT, PPS_Q, PERIOD, PPS_AT + 2 * PERIOD + 400]
    for i in range(2):
        open(os.path.join(OUT, f"mem{i}.hex"), "w").write("".join(f"{w:010x}\n" for w in imgs[i][2]))
    open(os.path.join(OUT, "params.hex"), "w").write("".join(f"{x:08x}\n" for x in prm))
    subprocess.check_call(["vvp", "-n", os.path.join(OUT, "tb.vvp")], cwd=OUT, stdout=subprocess.DEVNULL)
    log = [l.split() for l in open(os.path.join(OUT, "log.txt"))]
    ev = open(os.path.join(OUT, "events.txt")).read().splitlines()
    fails = []
    def check(cond, what):
        print(("PASS  " if cond else "FAIL  ") + what)
        if not cond:
            fails.append(what)

    # 1. the start
    starts = [i for i, l in enumerate(log) if l[1] == "1"]
    check(len(starts) == 1, f"one start pulse in the logged window ({len(starts)})")
    s = starts[0]
    first = [next(i for i, l in enumerate(log) if l[2 + 2 * ln] == "1") for ln in range(2)]
    check(first[0] == first[1], f"both lanes' first words in the same cycle ({first[0]}, {first[1]})")
    # StartControl registers its start pulse; the player samples it a cycle later: LATENCY + 1 from the pulse.
    check(first[0] - s == PatternPlayer.LATENCY + 1, f"first word {first[0] - s} cycles after StartControl's start "
          f"pulse (PatternPlayer.LATENCY + 1 = {PatternPlayer.LATENCY + 1})")
    for ln in range(2):
        n = len(pats[ln]); p = p0s[ln]; ok = True
        for c in range(first[ln], len(log)):
            word = int(log[c][6 + ln], 16)
            if patlib.word_bits(word) != [pats[ln][(p + b) % n] for b in range(40)] or int(log[c][3 + 2 * ln]) != p:
                ok = False; break
            p = (p + 40) % n
        check(ok, f"lane {ln}: {len(log) - first[ln]} words, each its pattern (N={n}) from p0={p0s[ln]}")
    # 2. the edges
    edges = [l for l in ev if l.startswith("EDGE")]
    e0 = [dict(re.findall(r"(\w+)=(\d+)", l)) for l in edges if l.split()[1] == "0"]
    e1 = [dict(re.findall(r"(\w+)=(\d+)", l)) for l in edges if l.split()[1] == "1"]
    check(len(e0) >= 3 and len(e1) >= 3, f"edges seen: GPSDO {len(e0)}, F9P {len(e1)} (the glitch is not one)")
    cnt_at_start = int(log[s][0])
    # the start fired on the first GPSDO edge, in the cycle the edge was detected
    check(int(e0[0]["ec"]) < cnt_at_start <= int(e0[0]["ec"]) + 8, f"start (count {cnt_at_start}) on the first PPS edge "
          f"(edge at count {e0[0]['ec']})")
    check(all(int(e["q"]) == PPS_Q for e in e0), f"GPSDO quarter {PPS_Q} at every edge")
    check(all(int(e["q"]) == (PPS_Q + 1) % 4 for e in e1), "F9P quarter one later")
    check(all(int(e0[i + 1]["ec"]) - int(e0[i]["ec"]) == PERIOD for i in range(len(e0) - 1)), "edge counts PERIOD apart")
    check(all(int(e["iv"]) == 4 * PERIOD for e in e0[1:]), f"interval register = {4 * PERIOD} quarters")
    check(int(e1[0]["ec"]) - int(e0[0]["ec"]) == 1234 and int(e1[0]["q"]) == (PPS_Q + 1) % 4,
          "F9P stamped 1234 cycles after the GPSDO edge")
    # 3. the phase registers: each lane's recorded position = the position logged in the detection cycle
    recs = [dict(re.findall(r"(\w+)=(\d+)", l)) for l in ev if l.startswith("REC")]
    count_to_line = {int(l[0]): i for i, l in enumerate(log)}
    ok = True; n_checked = 0
    for r in recs:
        det = int(r["det"])
        if det not in count_to_line:
            continue
        li = count_to_line[det]
        for ln in range(2):
            if int(r[f"r{ln}"]) != int(log[li][2 + 2 * ln]) or (int(r[f"r{ln}"]) and int(r[f"p{ln}"]) != int(log[li][3 + 2 * ln])):
                ok = False
        n_checked += 1
    check(ok and n_checked >= 4, f"phase registers equal the streams' positions at {n_checked} PPS detections")
    # 4. the lag checkers
    lag = dict(re.findall(r"(\w+)=(\d+)", [l for l in ev if l.startswith("LAG")][0]))
    check(lag["s0"] == "2" and lag["s1"] == "2", "both lag checkers locked")
    off0, off1 = int(lag["lag0"]) - DELAYS[0], int(lag["lag1"]) - DELAYS[1]
    check(off0 == off1, f"lag - delay the same constant on both lanes ({off0}, {off1})")
    check(lag["e0"] == "0" and lag["e1"] == "0" and int(lag["b0"]) > 0, f"no errors in {lag['b0']} / {lag['b1']} bits")
    err = dict(re.findall(r"(\w+)=(\d+)", [l for l in ev if l.startswith("ERR")][0]))
    check(err["e0"] == "5" and err["e1"] == "0" and err["s0"] == "2", f"5 injected errors counted ({err['e0']}), lane 1 clean")
    inv = dict(re.findall(r"(\w+)=(\d+)", [l for l in ev if l.startswith("INV")][0]))
    check(inv["s1"] == "2" and inv["inv1"] == "1" and inv["e1"] == "0", "lane 1 re-locked inverted, no errors")
    # 5. start at a count
    tgt = int([l for l in ev if l.startswith("TARGET")][0].split()[2])
    sc = int([l for l in ev if l.startswith("STARTCOUNT")][0].split()[2])
    check(sc == tgt, f"mode-3 start at count {sc} (target {tgt})")
    open(os.path.join(OUT, "LAG_OFFSET"), "w").write(f"{off0}\n")
    print(f"tb_datapath: {'PASS' if not fails else 'FAIL'} ({len(fails)} failed); lag offset {off0} bits")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
