#!/usr/bin/env python3
"""sim/integrated_filters/band_plans.py - today's four rows against the chosen four-throw plan, instrument by instrument.

For each instrument of sim/notch_parts/CONTEXT.md table A it picks, in each plan, the row that covers most of the
instrument's band (ties: the least excess), and reports:
- coverage: the share of the instrument's band (capped at 1875 MHz, the 3.75 Gb/s Nyquist, and without the GNSS gap
  1450-1750 MHz that no GNSS-safe row passes) that the row passes;
- excess: the row's pass band outside the instrument's band, in MHz. There the one-bit pattern's quantization noise
  (about 20-25 dB below the designed band's level) reaches the antenna unfiltered while that instrument is calibrated.
It writes band_plans.json and docs/images/integrated_filters/band_plans.png.

    python3 sim/integrated_filters/band_plans.py
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
IMG = os.path.join(ROOT, "docs", "images", "integrated_filters")
NYQ = 1875.0
GAP = (1450.0, 1750.0)

# pass bands (MHz) of each row, as asked
PLANS = {
    "today": {"low 10-250": [(10, 250)], "high 320-1500": [(320, 1500)],
              "L 650-1950": [(650, 1450), (1750, 1950)], "broad 10-1875": [(10, 1450), (1750, 1875)]},
    "chosen": {"A 10-350": [(10, 350)], "B 200-1100": [(200, 1100)], "C 900-1875": [(900, 1450), (1750, 1875)],
               "D 200-1875": [(200, 1450), (1750, 1875)]},
}
# sim/notch_parts/CONTEXT.md table A (MHz, as published)
INSTRUMENTS = [
    ("ALBATROS", [(1.2, 125)]), ("OVRO-LWA", [(13.4, 86.9)]), ("MIST", [(25, 105)]), ("LEDA", [(30, 88)]),
    ("SARAS 3", [(43.75, 87.5)]), ("EDGES low", [(50, 100)]), ("EDGES high", [(90, 190)]), ("PRIZM", [(30, 200)]),
    ("REACH", [(50, 170)]), ("HERA", [(50, 250)]), ("LOFAR", [(10, 240)]), ("MWA", [(70, 300)]),
    ("SKA-Low", [(50, 350)]), ("uGMRT B2", [(120, 250)]), ("uGMRT B3", [(250, 500)]), ("VLA P", [(200, 500)]),
    ("GBT PF1", [(290, 395), (680, 920)]), ("PUMA", [(200, 1100)]), ("SKA-Mid B1", [(350, 1050)]),
    ("CHIME", [(400, 800)]), ("HIRAX", [(400, 800)]), ("Tianlai (now)", [(700, 800)]), ("uGMRT B4", [(550, 850)]),
    ("MeerKAT UHF", [(580, 1015)]), ("CHORD", [(300, 1500)]), ("BINGO", [(980, 1260)]), ("FAST", [(1050, 1450)]),
    ("uGMRT B5", [(1000, 1460)]), ("Tianlai (planned low-z)", [(1320, 1420)]), ("DSA-110", [(1280, 1530)]),
    ("MeerKAT L", [(900, 1670)]), ("SKA-Mid B2", [(950, 1760)]), ("GBT L", [(1150, 1730)]), ("Apertif", [(1130, 1750)]),
    ("VLA L", [(1000, 2000)]), ("ASKAP", [(700, 1800)]), ("DSA-2000", [(700, 2000)]),
    ("Parkes cryoPAF", [(700, 1950)]), ("GBT UWBR", [(700, 4000)]), ("Parkes UWL", [(704, 4032)]),
]


def clip(bands, gap=True):
    """Cap at Nyquist and (gap=True) remove the GNSS gap."""
    out = []
    for lo, hi in bands:
        hi = min(hi, NYQ)
        if lo >= hi:
            continue
        for a, b in (((lo, min(hi, GAP[0])), (max(lo, GAP[1]), hi)) if gap else ((lo, hi),)):
            if b > a:
                out.append((a, b))
    return out


def length(bands):
    return sum(b - a for a, b in bands)


def inter(x, y):
    out = []
    for a, b in x:
        for c, d in y:
            lo, hi = max(a, c), min(b, d)
            if hi > lo:
                out.append((lo, hi))
    return out


def fit(inst, plan):
    want = clip(inst)
    best = None
    for row, bands in PLANS[plan].items():
        got = inter(want, clip(bands, gap=False))
        cov = length(got) / max(length(want), 1e-9)
        exc = length(clip(bands, gap=False)) - length(got)
        key = (round(cov, 3), -exc)
        if best is None or key > best[0]:
            best = (key, row, cov, exc)
    return dict(row=best[1], coverage=round(best[2], 3), excess_mhz=round(best[3], 1))


def plot(rows):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    col = {"today": "#5f5e5a", "chosen": "#2a78d6"}
    fig, ax = plt.subplots(figsize=(11, 11.5), facecolor="white")
    y = 0
    ticks, labels = [], []
    for plan in ("today", "chosen"):
        for row, bands in PLANS[plan].items():
            for a, b in clip(bands, gap=False):
                ax.barh(y, b - a, left=a, height=0.7, color=col[plan], alpha=0.85)
            ticks.append(y)
            labels.append("%s: %s" % (plan, row))
            y -= 1
        y -= 0.6
    for name, bands, ft, fa in rows:
        for a, b in bands:
            ax.barh(y, min(b, 2000) - a, left=a, height=0.45, color="#1baf7a")
        ax.text(2150, y, "%s / %s" % (ft["row"].split()[0], fa["row"].split()[0]), va="center", fontsize=7.5,
                color="#4a4a48")
        ticks.append(y)
        labels.append(name)
        y -= 1
    ax.axvspan(*GAP, color="#e34948", alpha=0.08, lw=0)
    ax.axvspan(1400, 1427, color="#2a78d6", alpha=0.10, lw=0)
    ax.axvline(NYQ, color="#77756f", ls="--", lw=1)
    ax.set_xscale("log")
    ax.set_xlim(1, 2000)
    ax.set_yticks(ticks)
    ax.set_yticklabels(labels, fontsize=8)
    ax.set_xlabel("frequency (MHz)")
    ax.grid(True, axis="x", color="#e4e3df")
    ax.set_axisbelow(True)
    ax.set_title("Rows: today (grey) and the chosen plan (blue). Instruments in green; right: the row each would use "
                 "(today / chosen)", loc="left", fontsize=9.5)
    ax.text(1.05, ticks[-1] - 1.2, "pink: the GNSS gap no GNSS-safe row passes; dashed: 1875 MHz, the pattern's "
            "Nyquist; light blue: HI 1400-1427", fontsize=7.5, color="#5f5e5a")
    fig.tight_layout()
    os.makedirs(IMG, exist_ok=True)
    p = os.path.join(IMG, "band_plans.png")
    fig.savefig(p, dpi=130)
    plt.close(fig)
    return p


def main():
    rows, out = [], []
    for name, bands in INSTRUMENTS:
        ft, fa = fit(bands, "today"), fit(bands, "chosen")
        rows.append((name, bands, ft, fa))
        out.append({"instrument": name, "band_mhz": bands, "today": ft, "chosen": fa})
    tot = {k: dict(mean_coverage=round(sum(r[k]["coverage"] for r in out) / len(out), 3),
                   full_coverage=sum(1 for r in out if r[k]["coverage"] >= 0.999),
                   median_excess_mhz=sorted(r[k]["excess_mhz"] for r in out)[len(out) // 2],
                   excess_over_1000_mhz=sum(1 for r in out if r[k]["excess_mhz"] > 1000))
           for k in ("today", "chosen")}
    json.dump(dict(readme=__doc__.split("\n\n")[0], plans=PLANS, instruments=out, totals=tot),
              open(os.path.join(HERE, "band_plans.json"), "w"), indent=1)
    print("| Instrument | Band (MHz) | Today: row, excess MHz | Chosen plan: row, excess MHz |")
    print("|---|---|---|---|")
    for r in out:
        cells = []
        for k in ("today", "chosen"):
            c = r[k]
            cells.append("%s: %s%d" % (c["row"].split()[0], "" if c["coverage"] >= 0.999 else
                                         "%d %% covered, " % round(100 * c["coverage"]), c["excess_mhz"]))
        print("| %s | %s | %s |" % (r["instrument"], ", ".join("%g-%g" % b for b in r["band_mhz"]), " | ".join(cells)))
    print(tot)
    print(plot(rows))


if __name__ == "__main__":
    main()
