#!/usr/bin/env python3
"""Simulate the pattern player (cores/patplayer.py) in Icarus Verilog and check every bit it sends.

For each case: a pattern (a real 5 Gb/s pattern file, or random bits of an awkward length), a start phase p0, and
optionally a stop and a restart.  The check reads the player's 40-bit words bit 0 first (the order the DCU puts
them on the wire, dcu_raw.py) and requires:
  * the first word with `running` set arrives exactly LATENCY cycles after the start pulse;
  * from it on, the serial stream equals P[p0], P[p0+1], ... with the pattern repeated, no bit lost or repeated;
  * `pos` is the pattern position of each word's bit 0, and `wrap` marks exactly the words where pos == 0;
  * output is zero while not running, and a restart begins again at p0 with the same latency.
    . ./env.sh && $PYTHON sim/run_patplayer.py
"""
import os, random, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
GW = os.path.normpath(os.path.join(HERE, ".."))
sys.path.insert(0, GW)
sys.path.insert(0, os.path.join(GW, "tools"))
import patlib

PATTERNS = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "sim"))   # this repo's copy (synced from the pod)
DEPTH = 10240          # the 45F build's depth (soc.py)
OUT = os.path.join(GW, "build", "sim", "patplayer")


def build():
    from migen.fhdl.verilog import convert
    from cores.patplayer import PatternPlayer
    os.makedirs(OUT, exist_ok=True)
    p = PatternPlayer(DEPTH)
    ios = {p.k, p.r, p.q0, p.s0, p.start, p.stop, p.enable, p.source, p.prbs_config, p.fixed, p.we, p.adr,
           p.dat_w, p.out, p.running, p.wrap, p.pos}
    v = convert(p, ios=ios, name="patplayer")
    names = {p.k: "k", p.r: "r", p.q0: "q0", p.s0: "s0", p.start: "start", p.stop: "stop", p.enable: "enable",
             p.source: "source", p.prbs_config: "prbs_config", p.fixed: "fixed", p.we: "we", p.adr: "adr",
             p.dat_w: "dat_w", p.out: "out", p.running: "running", p.wrap: "wrap", p.pos: "pos"}
    # Name the ports: migen's convert uses the Python attribute names already (they are LiteXModule attributes).
    v.write(os.path.join(OUT, "patplayer.v"))
    src = open(os.path.join(OUT, "patplayer.v")).read()
    for sig, n in names.items():
        assert f" {n}" in src or f"\t{n}" in src, f"port {n} not found in the generated Verilog"
    subprocess.check_call(["iverilog", "-g2012", "-o", os.path.join(OUT, "tb.vvp"),
                           os.path.join(HERE, "tb_patplayer.v"), os.path.join(OUT, "patplayer.v")])
    return p.LATENCY


def run_case(name, bits, p0, ncycles=None, stop_at=None, restart_at=None):
    from cores.patplayer import PatternPlayer
    lat = PatternPlayer.LATENCY
    n = len(bits)
    k, r, words = patlib.ram_words(bits)
    assert len(words) <= DEPTH, (name, len(words))
    q0, s0 = patlib.start_qs(p0, n)
    if ncycles is None:
        ncycles = lat + 2 * (n // 40) + 60
    big = 1 << 30
    prm = [k, r, q0, s0, ncycles, len(words), stop_at if stop_at is not None else big,
           restart_at if restart_at is not None else big]
    d = os.path.join(OUT, name)
    os.makedirs(d, exist_ok=True)
    open(os.path.join(d, "mem.hex"), "w").write("".join(f"{w:010x}\n" for w in words))
    open(os.path.join(d, "params.hex"), "w").write("".join(f"{x:08x}\n" for x in prm))
    subprocess.check_call(["vvp", "-n", os.path.join(OUT, "tb.vvp")], cwd=d, stdout=subprocess.DEVNULL)
    lines = [l.split() for l in open(os.path.join(d, "out.txt"))]
    errs = []
    # Segments of running words: from each start pulse (cycle 0 and restart_at).
    starts = [0] + ([restart_at] if restart_at is not None else [])
    for si, st in enumerate(starts):
        end = (stop_at if (stop_at is not None and stop_at > st) else
               (starts[si + 1] if si + 1 < len(starts) else len(lines)))
        first = st + lat
        for c in range(st, min(first, len(lines))):
            if lines[c][0] != "0" and not (si > 0 and c < st + lat):    # a restart drops the old run at once
                errs.append(f"cycle {c}: running before the latency ({lat}) was up")
                break
        if first >= len(lines) or lines[first][0] != "1":
            errs.append(f"start at {st}: first running word not at cycle {first}")
            continue
        p = p0
        c = first
        limit = end + 6 if stop_at is not None and stop_at > st else end
        while c < len(lines) and c < limit and lines[c][0] == "1":
            run, wrp, pos, word = int(lines[c][0]), int(lines[c][1]), int(lines[c][2]), int(lines[c][3], 16)
            want = [bits[(p + b) % n] for b in range(40)]
            if patlib.word_bits(word) != want:
                errs.append(f"cycle {c}: word {word:010x} != pattern from p={p}")
                break
            if pos != p:
                errs.append(f"cycle {c}: pos {pos} != {p}")
                break
            if wrp != (p == 0):
                errs.append(f"cycle {c}: wrap {wrp} at p={p}")
                break
            p = (p + 40) % n
            c += 1
        checked = c - first
        if stop_at is not None and stop_at > st:
            # stopped: a few pipeline words may still come out, then nothing
            if c >= len(lines) or c > stop_at + 8:
                errs.append(f"stop at {stop_at}: still running at cycle {c}")
            for cc in range(stop_at + 8, end):
                if lines[cc][0] != "0" or int(lines[cc][3], 16) != 0:
                    errs.append(f"cycle {cc}: output while stopped")
                    break
        elif si + 1 < len(starts):
            if checked < end - first:              # ended by a restart: every word up to the restart pulse
                errs.append(f"only {checked} words matched before the restart at {end}")
        elif checked < min(2 * (n // 40), len(lines) - first - 1):
            errs.append(f"only {checked} words matched")
    return errs, ncycles


def main():
    lat = build()
    rnd = random.Random(20261125)
    cases = []
    chord = patlib.read_pattern(os.path.join(PATTERNS, "patterns_instrument", "CHORD_5g.txt"))
    cases.append(("chord5g_p0", chord, 0, {}))
    cases.append(("chord5g_p12345", chord, 12345, {}))
    for b in "ABCD":
        cases.append((f"edge_{b}5", patlib.read_pattern(os.path.join(PATTERNS, "patterns_edge", f"{b}_5.txt")),
                      rnd.randrange(8000), {}))
    for n in [40, 41, 79, 80, 81, 119, 997, 1000, 12345, patlib.capacity_bits(DEPTH)]:
        bits = [rnd.getrandbits(1) for _ in range(n)]
        for p0 in sorted({0, n - 1, rnd.randrange(n), (n // 40) * 40 if (n // 40) * 40 < n else 0}):
            cases.append((f"rand{n}_p{p0}", bits, p0, {}))
    bits = [rnd.getrandbits(1) for _ in range(5001)]
    cases.append(("stop_restart", bits, 333, {"ncycles": 900, "stop_at": 300, "restart_at": 500}))
    cases.append(("restart_while_running", bits, 4999, {"ncycles": 700, "restart_at": 250}))
    fails = 0
    for name, bits, p0, kw in cases:
        errs, nc = run_case(name, bits, p0, **kw)
        status = "PASS" if not errs else "FAIL"
        fails += bool(errs)
        print(f"{status}  {name:24s} N={len(bits):6d} p0={p0:6d} cycles={nc:6d}" + ("" if not errs else "  " + errs[0]))
    # A planted bug: judge chord5g_p0's real output as if the wire took bit 39 of each word first.  The check must
    # fail, or it would not have seen a reversed bit order either.
    lines = [l.split() for l in open(os.path.join(OUT, "chord5g_p0", "out.txt"))]
    first = next(i for i, l in enumerate(lines) if l[0] == "1")
    word = int(lines[first][3], 16)
    rev = [(word >> (39 - b)) & 1 for b in range(40)]
    planted_caught = rev != chord[:40]
    print(("PASS" if planted_caught else "FAIL") + "  planted bug (bit order reversed in the check) is caught")
    fails += not planted_caught
    print(f"tb_patplayer: {len(cases) + 1 - fails} of {len(cases) + 1} cases pass (latency {lat} dp cycles)")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
