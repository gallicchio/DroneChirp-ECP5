#!/usr/bin/env python3
"""sim/pattern_inst.py - telescope-weighted 1-bit patterns: what the receiving telescope's own band filter and
sampling would fold into its band, after our row's filter (CLAUDE_CODE_CHAT.md Prompt 28).

A line we emit at analogue frequency f reaches a telescope's digitiser as P(f) |H_row(f)|^2 |H_tel(f)|^2:
- H_row: our row's filter (sim/integrated_filters chains, as pattern_gen.py);
- H_tel: the telescope's band-defining or anti-alias filter (INSTRUMENTS; ASSUMED where marked).
- It lands at the digital frequency fold(f) = |f - m fs|, folded into [0, fs/2].
- If fold(f) falls inside the fold of the telescope's band, it lands IN BAND. With the line grid commensurate with fs,
  it lands exactly on one of the calibrator's own lines: a coherent bias on that line, not noise.
- Elsewhere it only uses the digitiser's headroom (weighted EPS_GUARD).

The pattern's band is the telescope's band, not the row's: power the row passes outside the telescope's band is at
best wasted and at worst aliased in.

The search is pattern_gen.py's: exact single-bit flips with O(1) quadratic terms, iterated local search, a sweep of
lambda_o. The quadratic out-of-band weight here is the telescope-folded one above, summed over each line's bit-rate
aliases (m fb +- f) out to 4 fb.

Compared under the same telescope metric, against the row's flat-band and filter-weighted patterns:
- aliased-in total: everything landing in the telescope's band from outside it, over the power in it (images of
  in-band lines included: at 3.75 Gb/s they fold too);
- worst-line bias: the coherent sum of everything landing on one calibrator line, over that line, worst line.

    ~/.local/micromamba/envs/em/bin/python sim/pattern_inst.py [CHIME CHORD ...]   -> sim/patterns_instrument/,
                                                         build/pattern_inst.json, docs/images/patterns_instrument/
    ... --plot
"""
import json, os, sys, time, warnings
from multiprocessing import Pool
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import pattern_gen as PG

FB = 3.75e9
EPS_GUARD = 0.01                  # weight of out-of-band power that folds outside the telescope's band (headroom only)
GNSS = PG.GNSS
NOTCH_HALF = PG.NOTCH_HALF
LAMBDA_N = 40.0
LAMBDAS_O = [0.0, 30.0, 100.0, 300.0, 1000.0, 3000.0]
TIME_S = 240
OUT_DIR = os.path.join(HERE, "patterns_instrument")
OUT_JSON = os.path.join(ROOT, "build", "pattern_inst.json")
FIG_DIR = os.path.join(ROOT, "docs", "images", "patterns_instrument")


def edge_rejection_db(f, lo, hi, slope_db_per_frac, floor_db):
    """A generic filter: 0 dB inside [lo, hi], rising slope_db_per_frac dB per unit fractional distance beyond the
    nearer edge, to floor_db. lo = 0 makes it a low-pass."""
    d = np.zeros_like(f, dtype=float)
    below = f < lo
    above = f > hi
    d[below] = (lo - f[below]) / lo if lo > 0 else 0.0
    d[above] = (f[above] - hi) / hi
    return np.minimum(slope_db_per_frac * d, floor_db)


def butterworth_lp_db(f, fc, order, floor_db):
    return np.minimum(10 * np.log10(1 + (np.asarray(f, float) / fc) ** (2 * order)), floor_db)


INSTRUMENTS = {
    # 800 MS/s, 8-bit, second Nyquist zone (arXiv 2201.07869 s2.4.1). Band filter: a custom Mini-Circuits BPF-600-2+
    # after the first FLA stage, "very sharp" edges for half-Nyquist sampling. The only published rejection is
    # ">20 dB by 390 MHz and by 815 MHz" (arXiv 1406.2288 s4.3): modelled as 1070 dB per unit fractional distance
    # beyond each edge (20 dB at 815, 27 at 390), floor ASSUMED 60 dB. Channels: 1024 x 390.625 kHz, a critically
    # sampled 4-tap PFB. N = 9600 puts one line on each channel centre.
    "CHIME": dict(band=(400e6, 800e6), fs=800e6, row="B", n=9600,
                  tel=lambda f: edge_rejection_db(f, 400e6, 800e6, 1070.0, 60.0),
                  tel_note="BPF-600-2+: >20 dB at 390 and 815 MHz (published); 60 dB floor ASSUMED",
                  sampling="800 MS/s, second Nyquist zone"),
    # 3.2 GS/s, 14-bit, ZU47DR RFSoC, first Nyquist zone DC-1600 MHz, 1500-1600 MHz a guard band (arXiv 2607.01625
    # s2.1). Its anti-alias low-pass is described only qualitatively: "a slow roll-off is deliberately preferred".
    # ASSUMED: a 7th-order Butterworth, 3 dB at 1650 MHz, 70 dB floor. Channels: 8192 x 195.3125 kHz, a critically
    # sampled 4-tap PFB (Table 1). N = 19200 puts one line on each channel centre. Row D is the one row covering
    # 300-1500 MHz; 1700-2900 MHz folds onto the band (f -> 3.2 GHz - f), and that includes row D's 1750-1875 MHz.
    "CHORD": dict(band=(300e6, 1500e6), fs=3.2e9, row="D", n=19200,
                  tel=lambda f: butterworth_lp_db(f, 1650e6, 7, 70.0),
                  tel_note="anti-alias low-pass 'slow roll-off' (published); ASSUMED 7th-order Butterworth at 1650 MHz",
                  sampling="3.2 GS/s, first Nyquist zone"),
}


def fold(f, fs):
    d = np.mod(f, fs)
    return np.where(d > fs / 2, fs - d, d)


def tel_weight(inst, f):
    """f -> the power fraction that reaches the telescope's digitiser and lands in its band (1), or only uses its
    headroom (EPS_GUARD), times its analogue filter."""
    I = INSTRUMENTS[inst]
    lo, hi = I["band"]
    dlo, dhi = sorted((float(fold(np.array([lo]), I["fs"])[0]), float(fold(np.array([hi]), I["fs"])[0])))
    d = fold(f, I["fs"])
    harm = np.where((d > dlo) & (d < dhi), 1.0, EPS_GUARD)
    return harm * 10 ** (-I["tel"](f) / 10)


def setup(inst, fb=FB):
    I = INSTRUMENTS[inst]
    n = I["n"]
    lo, hi = I["band"]
    k = np.arange(n)
    kk = np.minimum(k, n - k)
    f = kk * fb / n
    inb = (f >= lo) & (f <= hi)
    notch = np.zeros(n, bool)
    for fc in GNSS.values():
        if lo < fc < hi:
            notch |= np.abs(f - fc) <= NOTCH_HALF
    pos = (k > 0) & (k <= n // 2)
    kb = np.where(inb & ~notch & pos)[0]
    K = len(kb)
    sb = PG.shape2(f[kb], fb) * 2.0 / n ** 2
    Wrow = PG.filt_weight(I["row"])
    wn = np.zeros(n)
    gn = np.zeros(n, bool)                          # GNSS protection wherever L1/L2/L5 are, after our row's filter
    for fc in GNSS.values():
        gn |= np.abs(f - fc) <= NOTCH_HALF
    kn = max(1, np.count_nonzero(gn & pos))
    # GNSS bands just above the telescope's band (pattern_gen.GNSS_GUARD) count in full, like in-band notches: row D-7
    # stops the L1 group by only 12-22 dB (2026-11-25), so the pattern itself must keep its noise out of it
    guard = np.zeros(n, bool)
    for fc in GNSS.values():
        if hi <= fc <= hi + PG.GNSS_GUARD:
            guard |= np.abs(f - fc) <= NOTCH_HALF
    wn[gn] = K / kn * PG.shape2(f[gn], fb) * np.where(notch[gn] | guard[gn], 1.0, Wrow(f[gn])) / n ** 2
    wo = np.zeros(n)
    out = ~inb & (kk > 0)
    fo = f[out]
    acc = np.zeros(len(fo))
    for m in range(PG.ALIASES + 1):
        for fa in ([fo + m * fb] + ([m * fb - fo] if m else [])):
            acc += PG.shape2(fa, fb) * Wrow(fa) * tel_weight(inst, fa)
    wo[out] = acc / n ** 2
    return dict(n=n, fb=fb, f=f, inb=inb, notch=notch, kb=kb, K=K, sb=sb, wn=wn, wo=wo)


def measure(x, inst, fb=FB):
    I = INSTRUMENTS[inst]
    lo, hi = I["band"]
    n = len(x)
    X = np.fft.fft(x)
    k = np.arange(1, (PG.ALIASES + 1) * n)
    f = k * fb / n
    p = 2 * np.abs(X[k % n]) ** 2 / n ** 2 * PG.shape2(f, fb)
    base = np.minimum(k % n, n - k % n) * fb / n
    inb = (f >= lo) & (f <= hi)
    image = ~inb & (base >= lo) & (base <= hi)
    notch = np.zeros(len(f), bool)
    for fc in GNSS.values():
        if lo < fc < hi:
            notch |= np.abs(f - fc) <= NOTCH_HALF
    used = inb & ~notch
    ref = p[used].mean()
    d = 10 * np.log10(p[used] / ref)
    Wrow = PG.filt_weight(I["row"])(f)
    tel = 10 ** (-I["tel"](f) / 10)
    q = p * Wrow * tel                                   # at the telescope's digitiser
    dig = fold(f, I["fs"])
    dlo, dhi = sorted((float(fold(np.array([lo]), I["fs"])[0]), float(fold(np.array([hi]), I["fs"])[0])))
    lands = ~inb & (dig > dlo) & (dig < dhi)             # outside the band, folding into it
    sig = q[inb].sum()
    # coherent worst case on each calibrator line: everything landing within half a line spacing of its digital frequency
    sp = fb / n
    sig_d, sig_q = dig[used], q[used]
    order = np.argsort(sig_d)
    sd, sq = sig_d[order], sig_q[order]
    idx = np.clip(np.searchsorted(sd, dig[lands]), 1, len(sd) - 1)
    near = np.where(np.abs(dig[lands] - sd[idx - 1]) < np.abs(dig[lands] - sd[idx]), idx - 1, idx)
    ok = np.abs(dig[lands] - sd[near]) < sp / 2
    amp = np.zeros(len(sd))
    np.add.at(amp, near[ok], np.sqrt(q[lands][ok]))
    bias = 20 * np.log10(np.maximum(amp, 1e-30) / np.sqrt(sq))
    nds = {g: float(10 * np.log10(p[np.abs(f - fc) <= NOTCH_HALF].mean() / ref)) for g, fc in GNSS.items() if lo < fc < hi}
    out = dict(inst=inst, bits=n, effective_fraction=float(len(d) ** 2 / np.sum(1 / p[used])),
               in_band_fraction=float(p[inb].sum()), ripple_pp_db=float(d.max() - d.min()), weakest_db=float(d.min()),
               notch_db=nds,
               aliased_in_db=float(10 * np.log10(q[lands].sum() / sig)),
               aliased_in_noise_db=float(10 * np.log10(max(q[lands & ~image].sum(), 1e-300) / sig)),
               aliased_in_images_db=float(10 * np.log10(max(q[lands & image].sum(), 1e-300) / sig)),
               worst_line_bias_db=float(bias.max()), median_line_bias_db=float(np.median(bias)),
               worst_line_bias_mhz=float(sd[np.argmax(bias)] / 1e6))
    keep = f <= 4.0e9
    out["_f"] = f[keep].tolist()
    out["_q"] = (10 * np.log10(np.maximum(q[keep], 1e-30) / q[used].mean())).tolist()
    out["_lands"] = lands[keep].tolist()
    return out


def job(args):
    inst, lam_o = args
    warnings.simplefilter("ignore")
    t0 = time.time()
    S = setup(inst)
    rng = np.random.default_rng(1)
    x0 = PG.start(S, lam_o, LAMBDA_N, rng)
    x, J, kicks = PG.optimize(S, lam_o, LAMBDA_N, x0, rng, t0 + TIME_S)
    m = measure(x, inst)
    m.update(kind="telescope_weighted", lambda_o=lam_o, kicks=kicks, seconds=round(time.time() - t0, 1),
             bits_str="".join("1" if v > 0 else "0" for v in x))
    print("%s lam_o %6s: eff %.3f ripple %.1f notches %s aliased in %.1f dB (noise %.1f, images %.1f), worst line bias "
          "%.1f dB at %.0f MHz, kicks %d" % (inst, lam_o, m["effective_fraction"], m["ripple_pp_db"],
                                            {g: round(v, 1) for g, v in m["notch_db"].items()}, m["aliased_in_db"],
                                            m["aliased_in_noise_db"], m["aliased_in_images_db"],
                                            m["worst_line_bias_db"], m["worst_line_bias_mhz"], kicks), flush=True)
    return m


def row_patterns(inst):
    """The row's flat-band and filter-weighted patterns (sim/patterns_edge, build/pattern_gen_bits.json), measured
    for this telescope."""
    I = INSTRUMENTS[inst]
    res = json.load(open(PG.ALL_BITS))
    flat = [r for r in res if r["band"] == I["row"] and r["fb_gbps"] == FB / 1e9 and r["kind"] in ("flat_band", "old")][0]
    out = {}
    for kind, bits in (("flat_band", flat["bits_str"]),
                       ("filter_weighted", open(os.path.join(PG.PAT_DIR, "%s_3g75.txt" % I["row"])).read().strip())):
        x = np.array([1.0 if c == "1" else -1.0 for c in bits])
        m = measure(x, inst)
        m.update(kind=kind)
        out[kind] = m
    return out


def choose(cands):
    eff0 = max(c["effective_fraction"] for c in cands if c["lambda_o"] == 0)
    n0 = [c for c in cands if c["lambda_o"] == 0][0]["notch_db"]
    loss = lambda c: -10 * np.log10(c["effective_fraction"] / eff0)
    ok = [c for c in cands if loss(c) <= 1.0 and all(c["notch_db"][g] <= n0[g] + 0.5 for g in n0)] or cands
    return min(ok, key=lambda c: c["aliased_in_db"] + 5.0 * max(loss(c), 0.0))


def main(insts):
    jobs = [(i, lam) for i in insts for lam in LAMBDAS_O]
    with Pool(min(len(jobs), max(1, (os.cpu_count() or 4) - 16))) as pool:   # leave 16 for the router
        res = pool.map(job, jobs, chunksize=1)
    os.makedirs(OUT_DIR, exist_ok=True)
    old = json.load(open(OUT_JSON)) if os.path.exists(OUT_JSON) else {}
    best = old.get("best", {})
    curves = old.get("curves", {})
    for inst in insts:
        b = choose([r for r in res if r["inst"] == inst])
        open(os.path.join(OUT_DIR, "%s_3g75.txt" % inst), "w").write(b["bits_str"])
        rows = row_patterns(inst)
        trio = {"flat_band": rows["flat_band"], "filter_weighted": rows["filter_weighted"], "telescope_weighted": b}
        best[inst] = {w: {k: v for k, v in r.items() if not k.startswith("_") and k != "bits_str"} for w, r in trio.items()}
        curves[inst] = {w: dict(f=r["_f"], q=r["_q"], lands=r["_lands"]) for w, r in trio.items()}
    meta = {i: dict(band=I["band"], fs=I["fs"], row=I["row"], n=I["n"], tel_note=I["tel_note"], sampling=I["sampling"])
            for i, I in INSTRUMENTS.items()}
    json.dump(dict(readme=__doc__.split("\n\n")[0], instruments=meta, best=best, curves=curves,
                   all=[{k: v for k, v in r.items() if not k.startswith("_") and k != "bits_str"} for r in res]),
              open(OUT_JSON, "w"))
    print("wrote", OUT_JSON)
    plot()


def plot():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    d = json.load(open(OUT_JSON))
    insts = list(d["best"])
    fig, axs = plt.subplots(len(insts), 1, figsize=(15, 5.2 * len(insts) + 1.6), dpi=130, squeeze=False)
    fig.patch.set_facecolor("#fcfcfb")
    col = {"flat_band": "#2a78d6", "filter_weighted": "#eb6834", "telescope_weighted": "#1baf7a"}
    for i, inst in enumerate(insts):
        ax = axs[i, 0]
        ax.set_facecolor("#fcfcfb")
        meta = d["instruments"][inst]
        lo, hi = meta["band"]
        row = meta["row"]
        lab = {"flat_band": "flat-band design for row %s (sim/onebit_spectra.py)" % row,
               "filter_weighted": "filter-weighted design for row %s (sim/pattern_gen.py)" % row,
               "telescope_weighted": "telescope-weighted design for %s (sim/pattern_inst.py)" % inst}
        ax.axvspan(lo / 1e6, hi / 1e6, color="#e9e8e4", lw=0, zorder=0)
        edges = np.arange(0, 4000 + 10, 10)
        for w in ("flat_band", "filter_weighted", "telescope_weighted"):
            c = d["curves"][inst][w]
            f = np.array(c["f"]) / 1e6
            q = 10 ** (np.array(c["q"]) / 10)
            idx = np.digitize(f, edges)
            v = np.array([q[idx == t].mean() if np.any(idx == t) else np.nan for t in range(1, len(edges))])
            b = d["best"][inst][w]
            ax.plot((edges[:-1] + edges[1:]) / 2, 10 * np.log10(v), color=col[w], lw=1.5, zorder=3,
                    label="%s: aliased into the band %.0f dB, worst line bias %.0f dB" % (
                        lab[w], b["aliased_in_db"], b["worst_line_bias_db"]))
        # where out-of-band power folds into the band
        c = d["curves"][inst]["telescope_weighted"]
        f = np.array(c["f"]) / 1e6
        lands = np.array(c["lands"])
        ax.fill_between(f, -125, -118, where=lands, color="#e34948", alpha=0.5, lw=0, step="mid", zorder=1)
        ax.text(5, -116, "red: out-of-band frequencies that %s's sampling folds into its band" % inst, fontsize=8.5,
                color="#52514e")
        ax.set_xlim(0, 4000)
        ax.set_ylim(-125, 10)
        ax.grid(True, color="#e2e1dc", lw=0.6)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        for s in ("left", "bottom"):
            ax.spines[s].set_color("#a9a8a2")
        ax.tick_params(colors="#52514e", labelsize=8.5)
        ax.set_ylabel("at %s's digitiser: after row %s and\n%s's front-end filter, dB over the mean in-band line" % (
            inst, row, inst), fontsize=9, color="#0b0b0b")
        rlo, rhi, rcid = PG.BANDS[row]
        ax.set_title("%s, %g-%g MHz: %s; its front-end filter %s;\nour row %s (chain %s, %g-%g MHz), 3.75 Gb/s, "
                     "%d-bit period" % (inst, lo / 1e6, hi / 1e6, meta["sampling"], meta["tel_note"], row, rcid,
                                        rlo / 1e6, rhi / 1e6, meta["n"]),
            loc="left", fontsize=9.5, color="#0b0b0b")
        ax.legend(loc="upper right", frameon=False, fontsize=8.5)
        if i == len(insts) - 1:
            ax.set_xlabel("frequency we emit (MHz), 10 MHz bins", fontsize=9, color="#0b0b0b")
    fig.suptitle("Three ways to design a 1-bit calibration pattern, judged by what each telescope's front end and sampling "
                 "would fold into its band (DroneChirp-TXR rev B rows as of %s)" % time.strftime(
                     "%Y-%m-%d", time.localtime(os.path.getmtime(OUT_JSON))), x=0.01, ha="left", fontsize=12,
                 color="#0b0b0b")
    fig.tight_layout(rect=(0, 0, 1, 0.97))
    os.makedirs(FIG_DIR, exist_ok=True)
    out = os.path.join(FIG_DIR, "telescope_weighted.png")
    fig.savefig(out, facecolor=fig.get_facecolor())
    print("drew", out)


if __name__ == "__main__":
    if "--plot" in sys.argv:
        plot()
    else:
        main([a for a in sys.argv[1:] if not a.startswith("-")] or list(INSTRUMENTS))
