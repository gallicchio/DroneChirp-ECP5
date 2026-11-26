#!/usr/bin/env python3
"""sim/line_rate_study.py - what a faster line rate buys the pod's four bands (CLAUDE_CODE_CHAT.md Prompt 23).

For each band (A 10-350, B 200-1100, C 900-1875, D 200-1875 MHz) and line rate, a pattern is designed with
onebit_spectra.design(): flat in band, GPS L1/L2/L5 notched +-12 MHz. Rates:
- 3.75 Gb/s, the Brain-1's XC7Z012S-1 GTP maximum;
- 5.0, the ECP5-5G;
- 6.0, about the limit of the pod's own clock parts (ADCLK944 6.2 GHz minimum);
- 10.0 and 12.5, a Kria K26 GTH. These need a new PLL and fanout.

Each pattern keeps the 6000-bit patterns' period, 1.6 us (625 kHz lines; 6000 bits at 3.75 Gb/s), so a line's power is directly
comparable between rates. The bit shape is the NB7V52M's: a rectangle and a one-pole edge of 6.3 GHz (35 ps 20-80 %),
since the pod retimes every bit.

A second set ("guarded") also asks each pattern to keep 30 % beyond each edge clean (the lower edge only from 200 MHz),
which only a rate with room above the band allows.

Reported for each band and rate, against the in-band mean line power:
- the effective in-band fraction (onebit_spectra.metrics), and the in-band line level relative to 3.75 Gb/s;
- the in-band ripple, and the sinc droop at the band's top before the pattern corrects it;
- the spill 5-20 % beyond each edge: what the filter's skirts must take;
- the nearest image band (fb - f_hi ... fb - f_lo), its level, and how far above the band top it starts;
- the L1 notch depth where L1 is in band.

    ~/.local/micromamba/envs/em/bin/python sim/line_rate_study.py      -> build/line_rate_study.json, docs/images/line_rate/
    ... --plot                                                       (the figure again from the json)
"""
import json, os, sys
from multiprocessing import Pool
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import onebit_spectra as OS

OS.EDGE_BW = 0.22 / 35e-12           # the NB7V52M's 35 ps (20-80 %) edge as a one-pole bandwidth: 6.3 GHz
BANDS = {"A": (10e6, 350e6), "B": (200e6, 1100e6), "C": (900e6, 1875e6), "D": (200e6, 1875e6)}
RATES = [3.75e9, 5.0e9, 6.0e9, 10.0e9, 12.5e9]
PERIOD = 1.6e-6
OUT = os.path.join(ROOT, "build", "line_rate_study.json")


def db(x):
    return 10 * np.log10(np.maximum(x, 1e-30))


GPS = dict(OS.GPS)
GUARD = 0.30                          # the guarded variant: keep 30 % beyond each edge (above 200 MHz) clean too


def guard_centres(lo, hi, fb):
    """onebit_spectra.design() stops lines within NOTCH_HALF of each GPS entry; tiling a guard band with such entries
    makes it stop the guard band as well (with the same weight, shared with the GPS notches)."""
    step = 2 * OS.NOTCH_HALF
    c = {}
    for a, b in ([(lo * (1 - GUARD), lo)] if lo >= 200e6 else []) + [(hi, min(hi * (1 + GUARD), fb / 2))]:
        for k, f0 in enumerate(np.arange(a + OS.NOTCH_HALF, b, step)):
            c["g%.0f_%d" % (a / 1e6, k)] = f0
    return c


def run(job):
    band, fb, guarded = job
    lo, hi = BANDS[band]
    OS.F_LO, OS.F_HI = lo, hi
    OS.GPS = dict(GPS, **(guard_centres(lo, hi, fb) if guarded else {}))
    n = int(round(PERIOD * fb / 20)) * 20
    x = OS.design(n=n, fb=fb, seed=1, passes=60)
    OS.GPS = dict(GPS)
    m = OS.metrics(band, x, fb)
    f, p, used = m["f"], m["p"], m["used"]
    ref = p[used].mean()
    out = dict(band=band, fb_gbps=fb / 1e9, guarded=guarded, bits=n, in_band_fraction=m["in_band_fraction"],
               effective_fraction=m["effective_fraction"], ripple_pp_db=m["ripple_pp_db"], papr_db=m["papr_db"],
               sinc_droop_at_top_db=float(db(np.sinc(hi / fb) ** 2)) - float(db(np.sinc(lo / fb) ** 2)))
    for name, (a, b) in {"spill_below": (lo * 0.80, lo * 0.95), "spill_above": (hi * 1.05, hi * 1.20),
                         "guard_below": (lo * (1 - GUARD), lo * 0.99), "guard_above": (hi * 1.01, hi * (1 + GUARD))}.items():
        sel = (f >= a) & (f <= b) & (p > 0)
        out[name + "_db"] = float(db(p[sel].mean() / ref)) if sel.any() else None
    ia, ib = fb - hi, fb - lo                         # the band's first image
    sel = (f >= ia) & (f <= ib)
    out["image_mhz"] = [ia / 1e6, ib / 1e6]
    out["image_gap_ratio"] = ia / hi                  # how far above the band top the image starts
    out["image_db"] = float(db(p[sel].mean() / ref)) if sel.any() else None
    out["image_peak_db"] = float(db(p[sel].max() / ref)) if sel.any() else None
    out["L1_db"] = m["L1"] if lo < OS.GPS["L1"] < hi else None
    # the spectrum, for the figure: one-sided line power over in-band mean, to 2.2 fb
    keep = f <= 2.2 * fb
    out["_f"] = f[keep][::4].tolist()
    out["_p"] = db(p[keep][::4] / ref).tolist()
    print("%s%s %5.2f Gb/s: eff %.3f  in %.3f  ripple %.2f  spill %s / %s  image %s dB at %.0f-%.0f MHz  L1 %s" % (
        band, "g" if guarded else " ", fb / 1e9, out["effective_fraction"], out["in_band_fraction"], out["ripple_pp_db"],
        out["spill_below_db"], out["spill_above_db"], out["image_db"], ia / 1e6, ib / 1e6, out["L1_db"]), flush=True)
    return out


def main():
    jobs = [(b, fb, False) for b in BANDS for fb in RATES] + [(b, fb, True) for b in ("B", "C", "D") for fb in RATES]
    with Pool(min(len(jobs), os.cpu_count() or 4)) as pool:
        res = pool.map(run, jobs)
    base = {r["band"]: r["effective_fraction"] for r in res if r["fb_gbps"] == 3.75 and not r["guarded"]}
    for r in res:
        r["level_vs_3g75_db"] = float(db(r["effective_fraction"] / base[r["band"]]))
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(dict(readme=__doc__.split("\n\n")[0], edge_bw_ghz=OS.EDGE_BW / 1e9, period_us=PERIOD * 1e6,
                   results=res), open(OUT, "w"), indent=1)
    print("wrote", OUT)




def plot():
    """Band D's spectrum at 3.75, 5 and 12.5 Gb/s (20 MHz bins, line power over the in-band mean), to 7 GHz."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    d = json.load(open(OUT))
    col = {3.75: "#2a78d6", 5.0: "#eb6834", 12.5: "#1baf7a"}   # the dataviz skill's categorical slots 1-3
    label = {3.75: "3.75 Gb/s (Brain-1)", 5.0: "5 Gb/s (ECP5-5G)", 12.5: "12.5 Gb/s (Kria K26 GTH)"}
    fig, ax = plt.subplots(figsize=(11, 5.2), dpi=150)
    fig.patch.set_facecolor("#fcfcfb")
    ax.set_facecolor("#fcfcfb")
    ax.axvspan(200, 1875, color="#e9e8e4", lw=0, zorder=0)
    ax.text(1037, 6.5, "band D, 200-1875 MHz", ha="center", va="bottom", fontsize=9, color="#52514e")
    edges = np.arange(0, 7000 + 20, 20)
    for r in d["results"]:
        if r["band"] != "D" or r["fb_gbps"] not in col or r.get("guarded"):
            continue
        f = np.array(r["_f"]) / 1e6
        p = 10 ** (np.array(r["_p"]) / 10)
        idx = np.digitize(f, edges)
        c = np.array([p[idx == i].mean() if np.any(idx == i) else np.nan for i in range(1, len(edges))])
        mid = (edges[:-1] + edges[1:]) / 2
        ax.plot(mid, 10 * np.log10(c), color=col[r["fb_gbps"]], lw=2.0, label=label[r["fb_gbps"]], zorder=3)
        ia = r["image_mhz"][0]
        if ia < 7000:
            ax.annotate("first image\nfrom %.0f MHz" % ia, xy=(ia, -2), xytext=(ia + 250, 3.5), fontsize=8.5,
                        color="#0b0b0b", arrowprops=dict(arrowstyle="-", color="#52514e", lw=0.8))
    ax.set_xlim(0, 7000)
    ax.set_ylim(-45, 9)
    ax.set_xlabel("frequency (MHz)", color="#0b0b0b")
    ax.set_ylabel("line power over the in-band mean (dB),\n20 MHz bins, before any filter", color="#0b0b0b")
    ax.set_title("Band D (200-1875 MHz), one repeating 1-bit pattern per line rate, before any filter: the images move "
                 "away from the band\nflat-band design (sim/onebit_spectra.py design(): in-band flatness and GNSS "
                 "notches only)\n1.6 us period, NB7V52M edges; sim/line_rate_study.py, 2026-11-24",
                 loc="left", fontsize=10, color="#0b0b0b")
    ax.grid(True, color="#e2e1dc", lw=0.6)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color("#a9a8a2")
    ax.tick_params(colors="#52514e")
    ax.legend(loc="lower right", frameon=False, fontsize=9)
    out = os.path.join(ROOT, "docs", "images", "line_rate", "band_D_spectra.png")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    fig.tight_layout()
    fig.savefig(out, facecolor=fig.get_facecolor())
    print("drew", out)


if __name__ == "__main__":
    if "--plot" in sys.argv:
        plot()
    else:
        main()
        plot()
