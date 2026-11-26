#!/usr/bin/env python3
"""sim/pattern_gen.py - 1-bit patterns that keep their quantization noise away from the band edges, where the filter
is weak, and put it where the filter is strong (CLAUDE_CODE_CHAT.md Prompt 24).

A 1-bit pattern must put the power it does not put in band somewhere. onebit_spectra.design() asks only for a flat
band and the GNSS notches, so its noise sits right beside the edges. Here every out-of-band line is weighted by what
the row's own filter leaves of it, over every alias of the line out to 4 fb:
- the chain's simulated span from sim/integrated_filters (build/integrated_filters_curves.npz), the larger of the
  nominal and the 97.5 % boards, relative to its in-band mean;
- floored at -50 dB, and -50 dB above the data's 8 GHz.

The cost, with the line powers normalised so that the pattern's total is 1:
    J = 1 / (effective in-band fraction)                    (the onebit_spectra figure of merit: weak lines cost)
      + lambda_n * (mean GNSS-notch line power / a flat in-band line's power)
      + lambda_o * (post-filter out-of-band power)
It is minimised by single-bit flips, with each flip evaluated exactly and fast:
- the quadratic terms in O(1) from a running circular correlation G = x (*) R, R = FFT(weights), updated in O(n) per
  flip;
- the in-band term in O(lines in band).
Iterated local search (random kicks of 0.5 % of the bits, then greedy again, keeping the best) runs until a time
limit, from alternating-projection starts.

For each band (rows A-1, B-1, C-6, D-5) and rate (3.75, 5, 12.5 Gb/s), lambda_o and the notches' weight lambda_n are
swept. The best pattern (choose()) is within 1 dB of the flat-band design's in-band efficiency (the level is set by
the attenuator anyway), has every in-band GNSS notch within 0.5 dB of the flat-band design's, and minimises the
post-filter noise plus 5 dB for each dB of efficiency given up. The images of the in-band lines (fb - f) are
the band's own copies, fixed by the rate: reported, not optimised.

    ~/.local/micromamba/envs/em/bin/python sim/pattern_gen.py           # all 12 (about 25 min on 32 cores)
    ... --choose                                                         # choose again from build/pattern_gen_bits.json
    ... --plot                                                           # the figure again from the json
Writes sim/patterns_edge/<band>_<rate>.txt (bits, first on the wire first, as sim/pattern_A.txt),
build/pattern_gen.json and docs/images/patterns_edge/post_filter.png.
"""
import json, os, sys, time, warnings
from multiprocessing import Pool
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import onebit_spectra as OS

EDGE_BW = 0.22 / 35e-12                   # the NB7V52M's 35 ps edge as a one-pole bandwidth
OS.EDGE_BW = EDGE_BW
BANDS = {"A": (10e6, 350e6, "A-1"), "B": (200e6, 1100e6, "B-1"), "C": (650e6, 1875e6, "C-7"), "D": (200e6, 1500e6, "D-7")}
# Rows C and D moved on 2026-11-25 (Prompt 32): C-7 (650-1875 MHz) and D-6 (200-1500 MHz, CHORD's row) are in
# sim/integrated_filters/chains.py's bands C650 and D1500. Until 2026-11-24 they were C-6 (900-1875) and D-5 (200-1875);
# the patterns in sim/patterns_edge/ for C and D were designed for those and are due to be redone.
CHAIN_BAND = {"C": "C650", "D": "D1500"}
RATES = [3.75e9, 5.0e9, 12.5e9]
PERIOD = 1.6e-6                           # 625 kHz lines, as the 6000-bit patterns at 3.75 Gb/s
GNSS = {"L1": 1575.42e6, "L2": 1227.60e6, "L5": 1176.45e6,
        # 2026-11-25 (Prompt 40): row D became D-7 (two LFCV-1450+, no LC GNSS arms), whose stop is 22 dB nominal and 12 dB
        # on the worst board at 1559 MHz, so the patterns notch the whole L1 group 1549-1614 MHz: BeiDou B1I and GLONASS G1
        "B1": 1561.098e6, "G1": 1602.0e6}
NOTCH_HALF = 12e6
# GNSS bands protected beyond a row's top edge too, where its filter's skirt is still weak (2026-11-25, Prompt 40): row D
# (D-7, to 1500 MHz) stops the L1 group by only 12-22 dB, and row B (to 1100 MHz) L5/L2 by its skirt. The pattern keeps
# its quantization noise out of these as it does out of in-band notches.
GNSS_GUARD = 150e6


def protected(lo, hi, fc):
    return lo < fc < hi or hi <= fc <= hi + GNSS_GUARD
FLOOR_DB = -50.0
ALIASES = 4                               # count each line's copies out to 4 fb
LAMBDAS_N = [10.0, 40.0]                  # the GNSS notches' weight: 10 keeps them about as deep as the flat-band design's, 40 deeper
LAMBDAS_O = [0.0, 30.0, 100.0, 300.0, 1000.0]
SEEDS = [1]                               # a second seed changed the results by 0.5-2 dB at most (first run, 2026-11-24)
TIME_S = {3.75e9: 120, 5.0e9: 160, 12.5e9: 300}
EFF_LOSS_DB = 1.0                         # against the flat-band design: the 0-31.75 dB attenuator sets the level anyway
# The two techniques compared, by name (a figure or file read a year from now must say which is which):
FLAT, WEIGHTED = "flat_band", "filter_weighted"
METHOD = {
    FLAT: "flat-band design: in-band flatness and GNSS notches only, out-of-band noise left where it falls "
          "(sim/onebit_spectra.py design(), 2026-11-22)",
    WEIGHTED: "filter-weighted design: also minimises the out-of-band noise the row's filter passes "
              "(sim/pattern_gen.py, 2026-11-24)",
}
SHORT = {FLAT: "flat-band", WEIGHTED: "filter-weighted"}
CURVES = os.path.join(ROOT, "build", "integrated_filters_curves.npz")
PAT_DIR = os.path.join(HERE, "patterns_edge")
OUT_JSON = os.path.join(ROOT, "build", "pattern_gen.json")
ALL_BITS = os.path.join(ROOT, "build", "pattern_gen_bits.json")   # every candidate's bits, to choose again (--choose)
FIG = os.path.join(ROOT, "docs", "images", "patterns_edge", "post_filter.png")


def shape2(f, fb):
    """A rectangular bit's power envelope at f, with the flip-flop's edge."""
    return np.sinc(f / fb) ** 2 / (1 + (f / EDGE_BW) ** 2)


_W = {}


def filt_weight(band):
    """f -> the row's post-filter power at f over its in-band mean (linear)."""
    if band not in _W:
        import filters_bank as FB
        cv = np.load(CURVES)
        lo, hi, cid = BANDS[band]
        key = "%s|%s|" % (CHAIN_BAND.get(band, band), cid)
        F = FB.F
        inb = (F >= lo) & (F <= hi)
        ref = 10 * np.log10(np.mean(10 ** (cv[key + "span"][inb] / 10)))
        rel = np.maximum(np.maximum(cv[key + "span"], cv[key + "p97_5"]) - ref, FLOOR_DB)
        _W[band] = (F.copy(), rel)
    F, rel = _W[band]
    return lambda f: 10 ** (np.interp(f, F, rel, right=FLOOR_DB) / 10)


def setup(band, fb, n):
    lo, hi, _ = BANDS[band]
    k = np.arange(n)
    kk = np.minimum(k, n - k)
    f = kk * fb / n
    inb = (f >= lo) & (f <= hi)
    notch = np.zeros(n, bool)
    for fc in GNSS.values():
        if protected(lo, hi, fc):
            notch |= np.abs(f - fc) <= NOTCH_HALF
    pos = (k > 0) & (k <= n // 2)
    kb = np.where(inb & ~notch & pos)[0]
    K = len(kb)
    sb = shape2(f[kb], fb) * 2.0 / n ** 2        # |X_k|^2 -> one-sided line power, total 1
    wn = np.zeros(n)
    if notch.any():
        kn = np.count_nonzero(notch & pos)
        wn[notch] = K / kn * shape2(f[notch], fb) / n ** 2      # each line seen at k and n - k: half each
    wo = np.zeros(n)
    out = ~inb & (kk > 0)
    W = filt_weight(band)
    fo = f[out]
    acc = np.zeros(len(fo))
    for m in range(ALIASES + 1):
        acc += shape2(fo + m * fb, fb) * W(fo + m * fb)
        if m:
            acc += shape2(m * fb - fo, fb) * W(m * fb - fo)
    wo[out] = acc / n ** 2
    return dict(n=n, fb=fb, f=f, inb=inb, notch=notch, kb=kb, K=K, sb=sb, wn=wn, wo=wo)


def cost_parts(x, S, lam_o, lam_n):
    X = np.fft.fft(x)
    p = np.abs(X) ** 2
    with np.errstate(divide="ignore"):
        B = np.sum(1.0 / (p[S["kb"]] * S["sb"]))
    return B / S["K"] ** 2, lam_n * np.sum(S["wn"] * p), lam_o * np.sum(S["wo"] * p)


def optimize(S, lam_o, lam_n, x, rng, t_end):
    n, kb, sb, K2 = S["n"], S["kb"], S["sb"], S["K"] ** 2
    wq = lam_n * S["wn"] + lam_o * S["wo"]
    R = np.real(np.fft.fft(wq))
    FR = np.fft.fft(R)
    tw = np.exp(-2j * np.pi * np.arange(n) / n)

    def state(x):
        X = np.fft.fft(x)
        Xb = X[kb].copy()
        G = np.real(np.fft.ifft(np.fft.fft(x) * FR))
        with np.errstate(divide="ignore"):
            B = np.sum(1.0 / (np.abs(Xb) ** 2 * sb))
        return Xb, G, B, float(np.sum(wq * np.abs(X) ** 2))

    def greedy(x):
        Xb, G, B, Q = state(x)
        while True:
            flips = 0
            for j in rng.permutation(n):
                Xn = Xb - 2.0 * x[j] * tw[(kb * j) % n]
                with np.errstate(divide="ignore"):
                    Bn = np.sum(1.0 / (np.abs(Xn) ** 2 * sb))
                dQ = -4.0 * x[j] * (G[j] - x[j] * R[0])
                if (Bn - B) / K2 + dQ < -1e-12 * (B / K2 + Q):
                    G -= 2.0 * x[j] * np.roll(R, j)
                    x[j] = -x[j]
                    Xb, B, Q = Xn, Bn, Q + dQ
                    flips += 1
                if time.time() > t_end:
                    break
            Xb, G, B, Q = state(x)              # against drift
            if flips == 0 or time.time() > t_end:
                return x, B / K2 + Q

    x, J = greedy(x.copy())
    best_x, best_J, kicks = x.copy(), J, 0
    r = max(8, n // 200)
    while time.time() < t_end:
        y = best_x.copy()
        y[rng.choice(n, size=r, replace=False)] *= -1
        y, Jy = greedy(y)
        kicks += 1
        if Jy < best_J:
            best_x, best_J = y.copy(), Jy
    return best_x, best_J, kicks


def start(S, lam_o, lam_n, rng, iters=200):
    """Alternating projections: flat in band, nothing in the notches, out of band damped where the weight is high."""
    n, fb = S["n"], S["fb"]
    fr = np.fft.rfftfreq(n, 1 / fb)
    m = len(fr)
    inb, notch = S["inb"][:m], S["notch"][:m]
    use = inb & ~notch
    tgt = np.where(use, 1 / np.sqrt(shape2(fr, fb)), 0.0)
    alpha = 0.3 / (1 + 0.1 * lam_o * S["wo"][:m] * n ** 2)
    x = np.sign(np.fft.irfft(tgt * np.exp(2j * np.pi * rng.random(m)), n))
    x[x == 0] = 1
    best_x, best_J = x.copy(), np.inf
    for _ in range(iters):
        J = sum(cost_parts(x, S, lam_o, lam_n))
        if J < best_J:
            best_x, best_J = x.copy(), J
        X = np.fft.rfft(x)
        a = np.mean(np.abs(X[use]) / tgt[use])
        Y = alpha * X
        Y[use] = a * tgt[use] * np.exp(1j * np.angle(X[use]))
        Y[notch] = 0
        x = np.sign(np.fft.irfft(Y, n))
        x[x == 0] = 1
    return best_x


def measure(x, band, fb):
    """Line powers out to ALIASES fb: in band, notches, edges, and after the filter."""
    lo, hi, _ = BANDS[band]
    n = len(x)
    X = np.fft.fft(x)
    k = np.arange(1, (ALIASES + 1) * n)
    f = k * fb / n
    p = 2 * np.abs(X[k % n]) ** 2 / n ** 2 * shape2(f, fb)
    base = np.minimum(k % n, n - k % n) * fb / n                 # the baseband line each one copies
    inb = (f >= lo) & (f <= hi)
    image = ~inb & (base >= lo) & (base <= hi)                     # copies of in-band lines: fixed by the rate
    notch = np.zeros(len(f), bool)
    notch_db = {}
    for g, fc in GNSS.items():
        if protected(lo, hi, fc):
            s = np.abs(f - fc) <= NOTCH_HALF
            notch |= s
    used = inb & ~notch
    ref = p[used].mean()
    for g, fc in GNSS.items():
        if protected(lo, hi, fc):
            notch_db[g] = float(10 * np.log10(p[np.abs(f - fc) <= NOTCH_HALF].mean() / ref))
    d = 10 * np.log10(p[used] / ref)
    W = filt_weight(band)(f)
    q = p * W                                                      # after the filter, relative to its in-band mean
    qref = q[used].mean()
    noise = ~inb & ~image
    out = dict(band=band, fb_gbps=fb / 1e9, bits=n,
               effective_fraction=float(len(d) ** 2 / np.sum(1 / p[used])), in_band_fraction=float(p[inb].sum()),
               ripple_pp_db=float(d.max() - d.min()), weakest_db=float(d.min()), notch_db=notch_db,
               pre_noise_total_db=float(10 * np.log10(p[noise].sum() / p[inb].sum())),
               post_noise_total_db=float(10 * np.log10(q[noise].sum() / q[inb].sum())),
               post_all_total_db=float(10 * np.log10(q[~inb].sum() / q[inb].sum())),   # noise and images: across rates
               post_noise_max_db=float(10 * np.log10(q[noise].max() / qref)),
               post_noise_max_mhz=float(f[noise][np.argmax(q[noise])] / 1e6),
               post_image_max_db=float(10 * np.log10(q[image].max() / qref)) if image.any() else None,
               post_image_total_db=float(10 * np.log10(q[image].sum() / q[inb].sum())) if image.any() else None)
    win = {"above_0_10": (hi, hi * 1.1), "above_10_20": (hi * 1.1, hi * 1.2), "above_20_50": (hi * 1.2, hi * 1.5)}
    if lo >= 100e6:
        win.update({"below_0_10": (lo * 0.9, lo), "below_10_20": (lo * 0.8, lo * 0.9), "below_20_50": (lo * 0.5, lo * 0.8)})
    for name, (a, b) in win.items():
        s = (f > a) & (f < b) & noise
        if s.any():
            out["pre_" + name + "_db"] = float(10 * np.log10(p[s].mean() / ref))
            out["post_" + name + "_db"] = float(10 * np.log10(q[s].mean() / qref))
    # for the figure: post-filter, in bins
    keep = f <= min(2.2 * fb, 8e9)
    out["_f"] = f[keep].tolist()
    out["_q"] = (10 * np.log10(np.maximum(q[keep], 1e-30) / qref)).tolist()
    return out


def job(args):
    band, fb, kind, lam_o, lam_n, seed = args
    warnings.simplefilter("ignore")
    n = int(round(PERIOD * fb / 20)) * 20
    lo, hi, _ = BANDS[band]
    t0 = time.time()
    if kind == FLAT:
        OS.F_LO, OS.F_HI = lo, hi
        x = OS.design(n=n, fb=fb, seed=1, passes=60).astype(float)
        J, kicks = None, 0
    else:
        S = setup(band, fb, n)
        rng = np.random.default_rng(seed)
        x0 = start(S, lam_o, lam_n, rng)
        x, J, kicks = optimize(S, lam_o, lam_n, x0, rng, t0 + TIME_S[fb])
    m = measure(x, band, fb)
    m.update(kind=kind, lambda_o=lam_o, lambda_n=lam_n, seed=seed, cost=J, kicks=kicks, seconds=round(time.time() - t0, 1),
             bits_str="".join("1" if v > 0 else "0" for v in x))
    print("%s %5.2f %-3s lam_n %4s lam_o %6s seed %d: eff %.3f ripple %.1f notches %s  post noise %.1f dB (max %.1f at %.0f MHz)"
          "  kicks %d  %.0f s" % (band, fb / 1e9, kind, lam_n, lam_o, seed, m["effective_fraction"], m["ripple_pp_db"],
                                 {g: round(v, 1) for g, v in m["notch_db"].items()}, m["post_noise_total_db"],
                                 m["post_noise_max_db"], m["post_noise_max_mhz"], kicks, m["seconds"]), flush=True)
    return m


NOTCH_SLACK_DB = 0.5                      # a notch may be this much shallower than the flat-band design's (the strict rule threw out C at 5
#                                           Gb/s's best, 7 dB cleaner for 0.13 dB, over an L1 notch 0.1 dB short)
CLEAN_PER_EFF = 5.0                       # each dB of in-band efficiency given up must buy this many dB of cleanliness


def choose(cands):
    """Among the filter-weighted patterns that lose at most EFF_LOSS_DB of in-band efficiency against the flat-band
    design and whose every in-band GNSS notch is within NOTCH_SLACK_DB of its: the lowest post-filter noise plus
    CLEAN_PER_EFF times the efficiency lost."""
    old = [c for c in cands if c["kind"] == FLAT][0]
    new = [c for c in cands if c["kind"] == WEIGHTED]

    def loss(c):
        return -10 * np.log10(c["effective_fraction"] / old["effective_fraction"])
    ok = [c for c in new if loss(c) <= EFF_LOSS_DB
          and all(c["notch_db"][g] <= old["notch_db"][g] + NOTCH_SLACK_DB for g in old["notch_db"])]
    if not ok:
        return old
    return min(ok, key=lambda c: c["post_noise_total_db"] + CLEAN_PER_EFF * max(loss(c), 0.0))


def main(bands=None):
    """bands: redo only these rows (e.g. ["C", "D"] after a row changes), keeping the others' saved candidates."""
    jobs = []
    for band in (bands or BANDS):
        for fb in RATES:
            jobs.append((band, fb, FLAT, None, None, 1))
            jobs += [(band, fb, WEIGHTED, lo, ln, s) for ln in LAMBDAS_N for lo in LAMBDAS_O for s in SEEDS]
    jobs.sort(key=lambda j: -j[1])                 # the slow 12.5 Gb/s jobs first
    with Pool(min(len(jobs), max(1, (os.cpu_count() or 4) - 8))) as pool:      # leave 8 for the router
        res = pool.map(job, jobs, chunksize=1)
    if bands and os.path.exists(ALL_BITS):
        res = [r for r in json.load(open(ALL_BITS)) if r["band"] not in bands] + res
    json.dump(res, open(ALL_BITS, "w"))
    select(res)


def select(res):
    for r in res:                                  # the first run's files called them "old" and "new"
        r["kind"] = {"old": FLAT, "new": WEIGHTED}.get(r["kind"], r["kind"])
        if "post_all_total_db" not in r:           # and had no total with the images
            r["post_all_total_db"] = float(10 * np.log10(10 ** (r["post_noise_total_db"] / 10)
                                                         + 10 ** ((r["post_image_total_db"] or -300) / 10)))
    os.makedirs(PAT_DIR, exist_ok=True)
    best = {}
    for band in BANDS:
        for fb in RATES:
            c = [r for r in res if r["band"] == band and r["fb_gbps"] == fb / 1e9]
            b = choose(c)
            old = [r for r in c if r["kind"] == FLAT][0]
            name = "%s_%s" % (band, ("%.2f" % (fb / 1e9)).rstrip("0").rstrip(".").replace(".", "g"))
            open(os.path.join(PAT_DIR, name + ".txt"), "w").write(b["bits_str"])
            best[name] = {WEIGHTED: b, FLAT: old}
    summary = {k: {w: {kk: vv for kk, vv in r.items() if not kk.startswith("_") and kk != "bits_str"}
                   for w, r in v.items()} for k, v in best.items()}
    json.dump(dict(readme=__doc__.split("\n\n")[0], methods=METHOD, lambdas_o=LAMBDAS_O, lambdas_n=LAMBDAS_N, seeds=SEEDS,
                   eff_loss_db=EFF_LOSS_DB, best=summary,
                   all=[{kk: vv for kk, vv in r.items() if not kk.startswith("_") and kk != "bits_str"} for r in res],
                   curves={k: {w: dict(f=r["_f"], q=r["_q"]) for w, r in v.items()} for k, v in best.items()}),
              open(OUT_JSON, "w"))
    print("wrote", OUT_JSON, "and", PAT_DIR)
    plot()


def plot():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    d = json.load(open(OUT_JSON))
    fig, axs = plt.subplots(4, 3, figsize=(16, 16.6), dpi=130)
    fig.patch.set_facecolor("#fcfcfb")
    xmax = {"A": 1200, "B": 4000, "C": 7000, "D": 7000}
    binw = {"A": 5, "B": 20, "C": 20, "D": 20}
    for i, band in enumerate(BANDS):
        lo, hi, cid = BANDS[band]
        for j, fb in enumerate(RATES):
            ax = axs[i, j]
            ax.set_facecolor("#fcfcfb")
            name = "%s_%s" % (band, ("%.2f" % (fb / 1e9)).rstrip("0").rstrip(".").replace(".", "g"))
            ax.axvspan(lo / 1e6, hi / 1e6, color="#e9e8e4", lw=0, zorder=0)
            edges = np.arange(0, xmax[band] + binw[band], binw[band])
            for w, col in ((FLAT, "#2a78d6"), (WEIGHTED, "#eb6834")):      # the dataviz skill's slots 1, 2
                c = d["curves"][name][w]
                f = np.array(c["f"]) / 1e6
                q = 10 ** (np.array(c["q"]) / 10)
                idx = np.digitize(f, edges)
                v = np.array([q[idx == t].mean() if np.any(idx == t) else np.nan for t in range(1, len(edges))])
                ax.plot((edges[:-1] + edges[1:]) / 2, 10 * np.log10(v), color=col, lw=1.6, label=METHOD[w], zorder=3)
            b = d["best"][name]
            ax.set_title("band %s, %g-%g MHz (filter %s), %g Gb/s\n"
                         "all out-of-band: flat-band %.0f dB, filter-weighted %.0f dB\n"
                         "noise alone (no images): flat-band %.0f dB, filter-weighted %.0f dB" % (
                band, lo / 1e6, hi / 1e6, cid, fb / 1e9, b[FLAT]["post_all_total_db"], b[WEIGHTED]["post_all_total_db"],
                b[FLAT]["post_noise_total_db"], b[WEIGHTED]["post_noise_total_db"]),
                loc="left", fontsize=9.2, color="#0b0b0b")
            ax.set_xlim(0, xmax[band])
            ax.set_ylim(-90, 8)
            ax.grid(True, color="#e2e1dc", lw=0.6)
            for s in ("top", "right"):
                ax.spines[s].set_visible(False)
            for s in ("left", "bottom"):
                ax.spines[s].set_color("#a9a8a2")
            ax.tick_params(colors="#52514e", labelsize=8)
            if j == 0:
                ax.set_ylabel("after the row's filter, dB\nover the in-band mean line", fontsize=9, color="#0b0b0b")
            if i == 3:
                ax.set_xlabel("frequency (MHz)", fontsize=9, color="#0b0b0b")
    fig.suptitle("Two ways to design a repeating 1-bit pattern for a band, compared after that band's filter "
                 "(DroneChirp-TXR rev B rows; 1.6 us period, 625 kHz lines; NB7V52M edges)",
                 x=0.01, y=0.995, ha="left", fontsize=12, color="#0b0b0b")
    h, l = axs[0, 0].get_legend_handles_labels()
    fig.legend(h, l, loc="upper left", bbox_to_anchor=(0.01, 0.975), frameon=False, fontsize=9.5, ncol=1)
    fig.text(0.01, 0.912, "Grey: the band. Curves: line power after the filter in 5 MHz (A) or 20 MHz bins, over the "
             "mean in-band line.\nIn each title, after the filter, over the power in the band: all out-of-band power, and "
             "the noise alone, without the images of in-band lines (fb - f), which no pattern can move: only the bit rate.",
             fontsize=9, color="#52514e", va="bottom", linespacing=1.5)
    fig.tight_layout(rect=(0, 0, 1, 0.905))
    os.makedirs(os.path.dirname(FIG), exist_ok=True)
    fig.savefig(FIG, facecolor=fig.get_facecolor())
    print("drew", FIG)


if __name__ == "__main__":
    if "--plot" in sys.argv:
        plot()
    elif "--choose" in sys.argv:                  # choose again from every candidate's saved bits
        res = json.load(open(ALL_BITS))
        select(res)
        json.dump(res, open(ALL_BITS, "w"))       # with the techniques' names
    elif "--bands" in sys.argv:                   # e.g. --bands C,D
        main(sys.argv[sys.argv.index("--bands") + 1].split(","))
    else:
        main()
