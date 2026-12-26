#!/usr/bin/env python3
"""Build DroneChirp-ECP5 bitstreams: LiteX (and the BIOS), Yosys once, nextpnr-ecp5 over several seeds in
parallel, ecppack of the passing seed with the most margin, and a report.

    . ./env.sh
    $PYTHON build.py                          # 45F, 5 Gb/s (the board's plan)
    $PYTHON build.py --device 45F --rate 3g75 # the 3.75 Gb/s fallback
    $PYTHON build.py --device 25F             # the -25F the footprint also takes
    $PYTHON build.py --all                    # all three, one after another

Writes build/<device>_<rate>/: gateware/dronechirp.bit, csr.json, csr.csv, software/, report.json, report.txt.

A build passes when every clock meets its constraint, at most 8 global clocks are used (CLAUDE_PCB.md section 33:
a nine-global ECP5 design built and did not run), and the dp/dp_full crossings (the liteiclink gearboxes, which
nextpnr reports but does not check) are shorter than CROSSING_LIMIT_NS.

Runs use at most 16 CPUs (the owner's rule: 16 of the 32 free): SEEDS_PARALLEL runs of nextpnr with 2 threads.
"""
import argparse, json, os, re, shlex, shutil, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
if hasattr(os, "sched_setaffinity") and os.cpu_count() and os.cpu_count() > 16:
    os.sched_setaffinity(0, set(sorted(os.sched_getaffinity(0))[:16]))
    os.cpu_count = lambda: 16

SEEDS = 8
SEEDS_PARALLEL = 6
THREADS = 2
CROSSING_LIMIT_NS = 2.0          # dp (CLKDIVF /2) <-> dp_full: half the 4 ns period, the rest for CLKDIVF's delay
REJUDGE = False
SEED_TIMEOUT_MIN = 0             # a nextpnr run longer than this is stopped and counts as a fail (0: no limit)
STOPPED = set()                  # the seeds stopped at that limit
ROUTER = "router1"               # nextpnr's router (router2 copes better with congestion)
# The ECP5 has 16 primary clock networks (TN-02032), but a nine-global design built clean, met timing, loaded and was
# dead on the bench (ECP5-2ADC-2DAC board A, 2026-11-16).  This limit was 16 from 2026-11-25 to 2026-12-24, and the
# 45F's bitstream of 2026-12-01 has 10: do not load it as a first test.  The count is the log's, never the source's.
MAX_GLOBALS = 8
# Per-device options: the 25F (24,288 LUT4, 56 block RAMs) cannot hold the 45F's design (29.4k LUT4, 94 RAMs):
# no Etherbone (the firmware's UDP server still runs on the CPU's MAC); smaller pattern RAMs and capture FIFOs
# (soc.py PATTERN_DEPTH, CAPTURE_FIFO) and the BIOS without a console (soc.py BIOS).
EXTRA = {"25F": {"with_etherbone": False}}


def fmax_of(log):
    f = re.findall(r"Max frequency for clock\s+'([^']+)': ([\d.]+) MHz \((PASS|FAIL) at ([\d.]+) MHz\)", log)
    n = len(set(c for c, *_ in f))
    return [(c.replace("$glbnet$", ""), float(m), v, float(t)) for c, m, v, t in f[-n:]] if n else []


def crossings_of(log):
    x = re.findall(r"Max delay posedge (\S+)\s+-> posedge (\S+)\s*: ([\d.]+) ns", log)
    n = len(set((a, b) for a, b, _ in x))
    return [(a.replace("$glbnet$", ""), b.replace("$glbnet$", ""), float(d)) for a, b, d in x[-n:]] if n else []


def util_of(log):
    u = {}
    blk = log.split("Info: Device utilisation:")[-1].split("\n\n")[0] if "Device utilisation" in log else ""
    for k, a, b in re.findall(r"Info:\s+(\w+):\s+(\d+)/\s*(\d+)", blk):
        u[k] = (int(a), int(b))
    return u


def globals_of(log):
    return sorted(set(re.findall(r"promoting clock net (\S+) to global network", log)))


def holds_of(log):
    """nextpnr prints a broken hold time as a warning and still calls the clock met (ECP5-white-rabbit, 2026-12-24)."""
    return re.findall(r"Hold/min time violation[^\n]*", log)


def unclamped(lpf):
    """The SDRAM's and the flash's data lines without CLAMP=ON in the build's pin file: they read through banks 0, 1 and 8,
    which have no clamp to VCCIO unless asked (Lattice FPGA-DS-02012; 2026-12-24)."""
    rows = dict(re.findall(r'IOBUF PORT "((?:sdram|spiflash4x)_dq\[\d+\])"([^;]*);', lpf))
    return sorted(k for k, v in rows.items() if "CLAMP=ON" not in v) if rows else ["no data line found"]


def judge(log):
    """(passed, margin, fmax, crossings, globals, dp crossings): build.py --selftest plants a fault for each rule."""
    fm = fmax_of(log)
    xs = crossings_of(log)
    gl = globals_of(log)
    # the gearboxes' crossings (the DCU TX clock's net name gets a prefix in some builds: match the endings)
    def is_dp(n):
        return n.endswith("dp_clk") and "full" not in n
    def is_full(n):                                   # the DCU's TX clock: named by the module, or by its domain
        return n.endswith("dcurawdual_txoutclk") or n.endswith("dp_full_clk")
    dp_cross = [d for a, b, d in xs if (is_dp(a) and is_full(b)) or (is_full(a) and is_dp(b))]
    if not dp_cross:
        return False, 0, fm, xs, gl, dp_cross                    # no crossing found: never pass vacuously
    ok = bool(fm) and all(v == "PASS" for *_, v, _ in fm) and 0 < len(gl) <= MAX_GLOBALS and \
        all(d < CROSSING_LIMIT_NS for d in dp_cross) and not holds_of(log)
    margin = min(m / t for _, m, _, t in fm) if fm else 0
    return ok, margin, fm, xs, gl, dp_cross


def selftest(path):
    """Each rule of judge() against a planted fault, on a real log (--selftest LOG)."""
    good = open(path, errors="replace").read()
    clocks = re.findall(r"^.*promoting clock net \S+ to global network.*$", good, re.M)
    keep = "\n".join(l for l in good.splitlines() if "promoting clock net" not in l)
    base = keep + "\n" + "\n".join(clocks[:MAX_GLOBALS])                       # the log with eight globals at most
    planted = {
        "nine global clocks": base + "".join("\nInfo: promoting clock net extra%d to global network" % i
                                             for i in range(MAX_GLOBALS + 1 - min(len(clocks), MAX_GLOBALS))),
        "a hold time broken": base + "\nWarning: Hold/min time violation for clock 'x' (path delay -0.10 ns).",
        "a clock too slow": base.replace("(PASS at", "(FAIL at"),
        "no global counted": keep,
        "no crossing found": re.sub(r"Max delay posedge", "Max delay edge", base)}
    pins = 'IOBUF PORT "sdram_dq[0]" IO_TYPE=LVCMOS33 CLAMP=ON;\n'
    ends = [("every data line clamped", unclamped(pins) == []), ("a data line without its clamp", unclamped(pins + pins.replace(" CLAMP=ON", "").replace("[0]", "[1]")) != []),
            ("no data line in the pin file", unclamped("") != [])]
    rows = ends + [("the log itself, eight globals", judge(base)[0] is True)] + [(k, judge(t)[0] is False) for k, t in planted.items()]
    for k, ok in rows:
        print("%-4s %s" % ("PASS" if ok else "FAIL", k))
    print("this log as built: %d global clocks: %s" % (len(globals_of(good)), "PASS" if judge(good)[0] else "FAIL"))
    return 0 if all(ok for _, ok in rows) else 1


def build(device, rate, seeds=SEEDS, extra=None):
    """seeds: how many (1..seeds), or a list of seeds to run."""
    from soc import DroneChirpSoC, BIOS
    seeds = list(seeds) if isinstance(seeds, (list, tuple)) else list(range(1, seeds + 1))
    from litex.soc.integration.builder import Builder
    name = f"{device}_{rate}"
    out = os.path.join(HERE, "build", name)
    t0 = time.time()
    soc = DroneChirpSoC(device, rate, **(extra or {}))
    if soc.platform.pin_problems and not all(p.startswith("(") for p in soc.platform.pin_problems):
        sys.exit("pin plan problems:\n  " + "\n  ".join(soc.platform.pin_problems))
    builder = Builder(soc, output_dir=out, csr_json=os.path.join(out, "csr.json"),
                      csr_csv=os.path.join(out, "csr.csv"), bios_lto=True, bios_console=BIOS[device][1])
    builder.build(build_name="dronechirp", run=False)
    gw = os.path.join(out, "gateware")
    bad = unclamped(open(os.path.join(gw, "dronechirp.lpf")).read())
    if bad:
        sys.exit("no clamp on the inputs of banks 0, 1 and 8 (dc_platform.py): " + " ".join(bad))
    script = open(os.path.join(gw, "build_dronechirp.sh")).read()
    pnr = [l for l in script.splitlines() if l.startswith("nextpnr-ecp5")][0]
    pack = [l for l in script.splitlines() if l.startswith("ecppack")][0]
    if REJUDGE:                                       # --rejudge: judge the seed logs already there, no rerun
        return finish(name, device, rate, soc, out, gw, pack, seeds, t0, 0.0,
                      {s: judge(open(os.path.join(gw, f"seed{s}.log"), errors="replace").read())
                       for s in seeds if os.path.exists(os.path.join(gw, f"seed{s}.config"))})
    print(f"[{name}] yosys ...", flush=True)
    subprocess.check_call("yosys -q -l dronechirp.rpt dronechirp.ys", shell=True, cwd=gw)
    sys.path.insert(0, os.path.join(HERE, "tools"))
    from ebr_ports import problems                    # a block RAM read on the DCU's clock without the gate's enable
    bad = problems(os.path.join(gw, "dronechirp.json"))
    if bad:
        sys.exit("block RAMs open to the DCU's clock (cores/memgate.py):\n  " + "\n  ".join(bad))
    t_syn = time.time() - t0
    base = re.sub(r"--seed \d+", "", pnr).replace('--textcfg "dronechirp.config"', "")
    runs = {}
    pending = list(seeds)
    results = {}
    print(f"[{name}] nextpnr ({ROUTER}) seeds {','.join(map(str, seeds))}, {SEEDS_PARALLEL} at a time, {THREADS} thread(s) each"
          f"{f', at most {SEED_TIMEOUT_MIN:g} min each' if SEED_TIMEOUT_MIN else ''} ...", flush=True)
    started = {}
    while pending or runs:
        while pending and len(runs) < SEEDS_PARALLEL:
            s = pending.pop(0)
            for f in (f"seed{s}.config", f"seed{s}.pid"):        # nothing left from an earlier build
                if os.path.exists(os.path.join(gw, f)):
                    os.remove(os.path.join(gw, f))
            # nextpnr itself, not through a shell: the PID below is nextpnr's (seed<N>.pid), it can be stopped alone,
            # and it stays in this process's group, so stopping the build stops it too
            cmd = shlex.split(f"{base} --textcfg seed{s}.config --seed {s} --threads {THREADS} --router {ROUTER}")
            runs[s] = subprocess.Popen(cmd, cwd=gw, stdout=open(os.path.join(gw, f"seed{s}.log"), "w"),
                                       stderr=subprocess.STDOUT)
            started[s] = time.time()
            open(os.path.join(gw, f"seed{s}.pid"), "w").write(f"{runs[s].pid}\n")
        for s, p in list(runs.items()):
            late = SEED_TIMEOUT_MIN and p.poll() is None and time.time() - started[s] > 60 * SEED_TIMEOUT_MIN
            if late:                                    # a router that does not converge: free its slot
                STOPPED.add(s)
                p.terminate()
                try:
                    p.wait(60)
                except subprocess.TimeoutExpired:
                    p.kill()
                    p.wait()
            if p.poll() is not None:
                del runs[s]
                os.remove(os.path.join(gw, f"seed{s}.pid"))
                log = open(os.path.join(gw, f"seed{s}.log"), errors="replace").read()
                results[s] = (False, 0) + judge(log)[2:] if late else judge(log)
                ok, margin, fm, *_ = results[s]
                mins = (time.time() - started[s]) / 60
                print(f"[{name}]   seed {s}: {'PASS' if ok else 'fail'}  worst clock at {margin:.3f} x target"
                      f"  ({mins:.0f} min{', stopped at the limit' if late else ''})", flush=True)
        time.sleep(2)
    return finish(name, device, rate, soc, out, gw, pack, seeds, t0, t_syn, results)


def finish(name, device, rate, soc, out, gw, pack, seeds, t0, t_syn, results):
    from soc import BIOS
    passing = {s: r for s, r in results.items() if r[0]}
    done = {s: r for s, r in results.items() if os.path.exists(os.path.join(gw, f"seed{s}.config"))}
    if not done:                                      # no seed finished routing: nothing to pack, keep report.json
        txt = (f"{name}: FAIL, no seed of {len(seeds)} ({','.join(map(str, seeds))}) finished routing"
               f"{f' within {SEED_TIMEOUT_MIN:g} min' if SEED_TIMEOUT_MIN else ''} ({time.strftime('%Y-%m-%d %H:%M')})")
        open(os.path.join(out, "report_failed.txt"), "w").write(txt + "\n")
        print(txt, flush=True)
        return {"variant": name, "passed": False}
    best = max(passing, key=lambda s: passing[s][1]) if passing else max(done, key=lambda s: results[s][1])
    shutil.copyfile(os.path.join(gw, f"seed{best}.config"), os.path.join(gw, "dronechirp.config"))
    subprocess.check_call(pack, shell=True, cwd=gw)
    log = open(os.path.join(gw, f"seed{best}.log"), errors="replace").read()
    ok, margin, fm, xs, gl, dp_cross = results[best]
    util = util_of(log)
    bios = os.path.join(out, "software", "bios", "bios.bin")
    rep = {
        "variant": name, "device": soc.platform.device, "rate": rate, "linerate_gbps": soc.dcu.linerate / 1e9,
        "refclk_mhz": soc.dcu.pll.config["clkin"] / 1e6, "multiplier": soc.dcu.pll.config["m"],
        "pin_file": os.path.relpath(soc.platform.pin_path, HERE), "seed": best, "passed": ok,
        "provisional_nets": soc.platform.provisional_nets,
        "features": {"correlator": hasattr(soc, "monitor"), "dcu1 snapshots": hasattr(soc, "dcu1"),
                     "ddc": hasattr(soc, "ddcs"), "recorder pins held": hasattr(soc, "recpins"),
                     "etherbone": hasattr(soc, "etherbone"), "meters": list(soc.clkmon.meta),
                     "trig_out": "trig_out" in soc.platform.pins},
        "seeds_passing": sorted(passing), "seeds_tried": len(seeds), "seed_list": seeds,
        "seeds_stopped_at_limit": sorted(STOPPED),
        "seed_limit_min": SEED_TIMEOUT_MIN or None, "nextpnr_threads": THREADS, "router": ROUTER,
        "fmax": [{"clock": c, "mhz": m, "target_mhz": t, "verdict": v} for c, m, v, t in fm],
        "globals": gl, "dp_crossings_ns": dp_cross,
        "crossings": [{"from": a, "to": b, "ns": d} for a, b, d in xs],
        "utilisation": {k: {"used": a, "of": b} for k, (a, b) in util.items()},
        "bios_bytes": os.path.getsize(bios) if os.path.exists(bios) else None,
        "rom_bytes": BIOS[device][0],
        "minutes": round((time.time() - t0) / 60, 1), "synthesis_minutes": round(t_syn / 60, 1),
        "built": time.strftime("%Y-%m-%d %H:%M"),
        "nextpnr": subprocess.check_output(["nextpnr-ecp5", "--version"], stderr=subprocess.STDOUT).decode().strip(),
        "yosys": subprocess.check_output(["yosys", "-V"]).decode().strip(),
    }
    json.dump(rep, open(os.path.join(out, "report.json"), "w"), indent=1)
    txt = [f"{name}: {rep['device']}, {rep['linerate_gbps']:g} Gb/s ({rep['refclk_mhz']:g} MHz x{rep['multiplier']}), "
           f"seed {best} of {len(seeds)} ({','.join(map(str, seeds))}; {len(passing)} pass"
           f"{f', {len(STOPPED)} stopped at {SEED_TIMEOUT_MIN:g} min' if STOPPED else ''}): {'PASS' if ok else 'FAIL'}"]
    for c, m, v, t in fm:
        txt.append(f"  {v}  {c:34s} {m:7.2f} MHz  (needs {t:.2f})")
    txt.append(f"  global clocks: {len(gl)} of {MAX_GLOBALS}: {', '.join(gl)}")
    if rep["provisional_nets"]:
        txt.append("  provisional balls (not in the board's plan yet): " +
                   ", ".join(f"{n} {b}" for n, b in rep["provisional_nets"].items()))
    txt.append("  features: " + ", ".join(k for k, v in rep["features"].items() if v and k != "meters") +
               "; meters " + " ".join(rep["features"]["meters"]))
    txt.append(f"  dp <-> dp_full crossings: {', '.join(f'{d:.2f}' for d in dp_cross)} ns (limit {CROSSING_LIMIT_NS})")
    for k in ["TRELLIS_COMB", "TRELLIS_FF", "TRELLIS_RAMW", "DP16KD", "MULT18X18D", "EHXPLLL", "DCUA", "TRELLIS_IO"]:
        if k in util:
            a, b = util[k]
            txt.append(f"  {k:13s} {a:6d} / {b:6d}  {100 * a / b:5.1f} %")
    txt.append(f"  BIOS {rep['bios_bytes']} of {rep['rom_bytes']} bytes; {rep['minutes']} min")
    open(os.path.join(out, "report.txt"), "w").write("\n".join(txt) + "\n")
    print("\n".join(txt), flush=True)
    return rep


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--device", default="45F")
    p.add_argument("--rate", default="5g")
    p.add_argument("--seeds", type=int, default=SEEDS)
    p.add_argument("--seed-list", help="comma-separated seeds to run instead of 1..SEEDS, e.g. 1,7")
    p.add_argument("--all", action="store_true")
    p.add_argument("--variants", help="comma-separated DEVICE_RATE list, e.g. 45F_3g75,25F_5g")
    p.add_argument("--selftest", metavar="LOG", help="plant a fault for each pass rule in a nextpnr log and see it refused")
    p.add_argument("--rejudge", action="store_true", help="judge and pack the seed logs already built (no rerun)")
    p.add_argument("--parallel", type=int, default=SEEDS_PARALLEL,
                   help=f"nextpnr runs at once ({THREADS} threads each; default {SEEDS_PARALLEL})")
    p.add_argument("--seed-timeout", type=float, default=SEED_TIMEOUT_MIN,
                   help="minutes: stop a nextpnr run that takes longer, as a fail (default: no limit)")
    p.add_argument("--router", default=ROUTER, choices=["router1", "router2"], help="nextpnr's router (default router1)")
    p.add_argument("--threads", type=int, default=THREADS,
                   help=f"threads per nextpnr run (default {THREADS}; 1 when other jobs hold the machine's cores)")
    a = p.parse_args()
    if a.selftest:
        sys.exit(selftest(a.selftest))
    globals()["SEEDS_PARALLEL"] = a.parallel
    globals()["THREADS"] = a.threads
    globals()["SEED_TIMEOUT_MIN"] = a.seed_timeout
    globals()["ROUTER"] = a.router
    globals()["REJUDGE"] = a.rejudge
    # the board is 45F only (the coordinator, 2026-11-25): the 25F variant is retired (build/history keeps its report)
    variants = [("45F", "5g"), ("45F", "3g75"), ("45F", "5gpll")] if a.all else [(a.device, a.rate)]
    if a.variants:
        variants = [tuple(v.split("_")) for v in a.variants.split(",")]
    seeds = [int(x) for x in a.seed_list.split(",")] if a.seed_list else a.seeds
    reps = [build(d, r, seeds, EXTRA.get(d)) for d, r in variants]
    sys.exit(0 if all(r["passed"] for r in reps) else 1)


if __name__ == "__main__":
    main()
