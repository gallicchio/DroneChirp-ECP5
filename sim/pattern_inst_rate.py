#!/usr/bin/env python3
"""Telescope-weighted patterns at faster line rates (2026-11-24, CLAUDE_CODE_CHAT.md Prompt 31: the Kria question).

pattern_inst.py designs at the Brain-1's 3.75 Gb/s. This runs the same design for one telescope at other rates, so
what a faster transceiver (a Kria K26 GTH) buys that telescope can be read off directly:
- the period stays the telescope's (5.12 us for CHORD), so the lines stay on its channel centres:
  n = n(3.75) x rate / 3.75 bits;
- the row's filter, the telescope's filter and the fold are pattern_inst.py's, unchanged;
- 6 Gb/s is the fastest the pod's own clock parts run (ADCLK944 6.2 GHz, LMX2572 6.4 GHz); 10 Gb/s needs an LMX2594
  and a new fan-out, and is the NB7V52M's guaranteed limit.

    python3 sim/pattern_inst_rate.py CHORD 6 10                      # telescope, then rates in Gb/s
    python3 sim/pattern_inst_rate.py CHORD 3.75 3.75+LFCV-1450+ 5 5+LFCV-1450+ --lams 0,300,1000,3000

A config "rate+PART" adds a Mini-Circuits low-pass after our row (its vendored S2P in sim/integrated_filters/PART/,
cascaded as |S21|^2 alone, mismatch ignored): a telescope-specific top edge on the row, at the same rate.

Writes sim/patterns_instrument/<TEL>_<rate>[_<PART>].txt (e.g. CHORD_6g.txt, CHORD_3g75_LFCV-1450.txt) and
build/pattern_inst_rate_<TEL>.json. pattern_inst.py's own 3.75 Gb/s results stay in build/pattern_inst.json.
"""
import json, os, sys, time, warnings
from multiprocessing import Pool
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import pattern_inst as PI
import pattern_gen as PG

TIME_S = 900

# The worst case for CHORD's unpublished anti-alias low-pass: none at all. A design that holds here does not depend on it.
PI.INSTRUMENTS["CHORD-noAA"] = dict(PI.INSTRUMENTS["CHORD"], tel=lambda f: np.zeros_like(np.asarray(f, float)),
                                    tel_note="NO anti-alias filter (worst case for CHORD's unpublished low-pass)")
LAMS = None                       # --lams; default pattern_inst.LAMBDAS_O (must include 0: choose() measures against it)
OUT_JSON = os.path.join(ROOT, "build", "pattern_inst_rate_%s.json")   # one file a telescope: two runs at once must not
                                                                      # overwrite each other (they did, 2026-11-25)


def rate_tag(gbps):
    return ("%g" % gbps).replace(".", "g") + ("" if "." in "%g" % gbps else "g")


def key(inst, gbps, lp=None):
    return "%s@%s" % (inst, rate_tag(gbps)) + ("+" + lp if lp else "")


def file_tag(gbps, lp=None):
    return rate_tag(gbps) + ("_" + lp.rstrip("+") if lp else "")


def lp_db(part):
    """The part's insertion loss in dB against f, from its vendored S2P (the 25 C file where there are several)."""
    import glob
    d = os.path.join(HERE, "integrated_filters", part)
    fl = sorted([x for x in glob.glob(os.path.join(d, "*")) if x.lower().endswith(".s2p")],
                key=lambda x: ("25" not in os.path.basename(x), x))
    F, A, mult, fmt = [], [], 1e9, []
    for ln in open(fl[0], errors="replace"):
        t = ln.strip()
        if not t or t.startswith("!"):
            continue
        if t.startswith("#"):
            fmt = t.upper().split()
            mult = {"HZ": 1, "KHZ": 1e3, "MHZ": 1e6, "GHZ": 1e9}[fmt[1]]
            continue
        v = [float(x) for x in t.split()]
        if len(v) >= 9:
            F.append(v[0] * mult)
            A.append(-v[3] if "DB" in fmt else -20 * np.log10(v[3] if "MA" in fmt else np.hypot(v[3], v[4])))
    F, A = np.array(F), np.array(A)
    return lambda f: np.interp(f, F, A, left=A[0], right=A[-1]), os.path.relpath(fl[0], ROOT)


def register(inst, gbps, lp=None):
    """A copy of the telescope's entry with n scaled to the rate (and the extra low-pass folded into its filter, which
    multiplies our row's), under its own key: tel_weight and measure look instruments up by name."""
    I = dict(PI.INSTRUMENTS[inst])
    n = I["n"] * gbps / (PI.FB / 1e9)
    assert abs(n - round(n)) < 1e-9, n
    I["n"] = int(round(n))
    if lp:
        extra, src = lp_db(lp)
        tel0 = I["tel"]
        I["tel"] = lambda f, tel0=tel0, extra=extra: tel0(f) + extra(np.asarray(f, float))
        I["lp_source"] = src
    PI.INSTRUMENTS[key(inst, gbps, lp)] = I
    return key(inst, gbps, lp)


def job(args):
    inst, gbps, lp, lam_o = args
    warnings.simplefilter("ignore")
    k = register(inst, gbps, lp)
    fb = gbps * 1e9
    t0 = time.time()
    S = PI.setup(k, fb=fb)
    rng = np.random.default_rng(1)
    x0 = PG.start(S, lam_o, PI.LAMBDA_N, rng)
    x, J, kicks = PG.optimize(S, lam_o, PI.LAMBDA_N, x0, rng, t0 + TIME_S)
    m = PI.measure(x, k, fb=fb)
    m.update(inst=inst, gbps=gbps, extra_lp=lp, config=k, kind="telescope_weighted", lambda_o=lam_o, kicks=kicks,
             seconds=round(time.time() - t0, 1), bits_str="".join("1" if v > 0 else "0" for v in x))
    print("%s lam_o %6s: eff %.3f ripple %.1f notches %s aliased in %.1f dB (noise %.1f, images %.1f), worst "
          "line %.1f dB at %.0f MHz, kicks %d" % (k, lam_o, m["effective_fraction"], m["ripple_pp_db"],
                                                  {g: round(v, 1) for g, v in m["notch_db"].items()}, m["aliased_in_db"],
                                                  m["aliased_in_noise_db"], m["aliased_in_images_db"],
                                                  m["worst_line_bias_db"], m["worst_line_bias_mhz"], kicks), flush=True)
    return m


def main(inst, configs):
    jobs = [(inst, r, lp, lam) for r, lp in configs for lam in (LAMS or PI.LAMBDAS_O)]
    with Pool(min(len(jobs), max(1, (os.cpu_count() or 4) - 16))) as pool:   # leave 16 for the router
        res = pool.map(job, jobs, chunksize=1)
    out_json = OUT_JSON % inst
    old = json.load(open(out_json)) if os.path.exists(out_json) else {}
    best = old.get("best", {})
    for r, lp in configs:
        b = PI.choose([c for c in res if c["config"] == key(inst, r, lp)])
        open(os.path.join(PI.OUT_DIR, "%s_%s.txt" % (inst, file_tag(r, lp))), "w").write(b["bits_str"])
        best[key(inst, r, lp)] = {k: v for k, v in b.items() if not k.startswith("_") and k != "bits_str"}
        print("best %s: lambda_o %s, aliased in %.1f dB, worst line %.1f dB at %.0f MHz, eff %.3f" % (
            key(inst, r, lp), b["lambda_o"], b["aliased_in_db"], b["worst_line_bias_db"], b["worst_line_bias_mhz"],
            b["effective_fraction"]))
    json.dump(dict(readme=__doc__.split("\n\n")[0], best=best,
                   all=old.get("all", []) + [{k: v for k, v in c.items() if not k.startswith("_") and k != "bits_str"}
                                             for c in res]),
              open(out_json, "w"), indent=1)
    print("wrote", out_json)


if __name__ == "__main__":
    args = sys.argv[1:]
    if "--time" in args:
        i = args.index("--time")
        TIME_S = float(args[i + 1])
        del args[i:i + 2]
    if "--lams" in args:
        i = args.index("--lams")
        LAMS = [float(v) for v in args[i + 1].split(",")]
        del args[i:i + 2]
    cfgs = []
    for a in args[1:]:
        r, _, lp = a.partition("+")
        cfgs.append((float(r), lp or None))      # "3.75+LFCV-1450+" -> (3.75, "LFCV-1450+")
    main(args[0], cfgs)
