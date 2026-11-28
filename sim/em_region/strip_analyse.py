#!/usr/bin/env python3
"""strip_analyse.py - the GNSS strip's EM coupling (strip_iso.py gnss) against FRONTEND.md 3.3-3.4, and the fan-out
region's lane-to-lane coupling (strip_iso.py fanout).

Ports (gnss): 1 J701 pin, 2 FL701 in, 3/4 U201 Q/Qb, 5/6 TX0 lane, 7/8 U103 Q0/Q0b, 9 U710 D, 10 T201.1.
- Transmit into the GNSS front end, at L1 (1559-1610 MHz): FRONTEND.md 3.3 asks >= 59 dB (band B's pattern, 28 dB
  antenna; 43-53 dB for the other bands).  Each aggressor leg was driven alone (single-ended); a differential pair's
  legs can add, so +6 dB is the bound.  Victim: the larger of the jack's and the first SAW's ports.
- The sampler's input (after the 73 dB front end) into the transmit chain (T201.1, U201 Q): FRONTEND.md 3.4 asks the
  coupling from the sampler's input node to the jack <= -81 dB (poor antenna isolation) or -59 dB (typical); the
  chain from the balun to the jack at L1 is taken from build/tx_path_12g_curves.npz per row.
- With both legs of a lane run (5 and 6; S2f, P29), also the pair as a pair, for the record: the sum bound
  max_f(|S_vP| + |S_vN|) (at most the +6 dB bound) and the balanced differential |S_vP - S_vN|, each per leg's wave.
  The pass mark stays the worse leg + 6 dB.

    strip_analyse.py                    # the release candidate's runs (gnss, gnss1, fanout) -> build/strip_iso.json
    strip_analyse.py --suffix _fix      # strip_iso --tag gnss_fix / gnss1_fix -> build/strip_iso_fix.json and
                                        # docs/images/sim/gnss_lanes_fix.png (no fan-out)
"""
import argparse
import glob
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
OUT = os.path.join(HERE, "out")
db = lambda x: 20 * np.log10(np.maximum(np.abs(x), 1e-15))
L1 = (1559e6, 1610e6)
L5 = (1164e6, 1215e6)


def cols(tag):
    out, f = {}, None
    for p in sorted(glob.glob(os.path.join(OUT, "%s_p*.npz" % tag))):
        d = np.load(p)
        inf = json.loads(str(d["info"]))
        if inf.get("aborted") or not inf.get("version"):    # stopped by the watchdog, or S2's unstable model
            print("skipped (%s):" % ("aborted" if inf.get("aborted") else "old model"), os.path.basename(p))
            continue
        out[int(p.split("_p")[-1].split(".")[0])] = d["S"]
        f = d["f"]
    return f, out


def band_max(f, x, lo, hi):
    s = (f >= lo) & (f <= hi)
    return float(db(x[s]).max())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--suffix", default="", help="read gnss<S>/gnss1<S> (strip_iso --tag), write strip_iso<S>.json")
    ap.add_argument("--e5x", default=None, help="(S4) the ECP5's P29 runs instead: strip_iso gnss_e5x / gnss1_e5x "
                    "tags, lane 0 first, comma-separated; the DCU TX legs are excitations 4 (P) and 5 (N), the victims "
                    "ports 1 (jack) and 2 (first SAW), judged as the pod's lanes")
    ap.add_argument("--json", default=None, help="(S4, with --e5x) the JSON written")
    a = ap.parse_args()
    if a.e5x:
        res = {}
        for lane_, tag in enumerate(a.e5x.split(",")):
            f, C = cols(tag)
            if 4 in C and 5 in C:
                r = pair(f, C, (4, 5))
                for nm, (lo, hi) in (("L1", L1), ("L5", L5)):
                    r[nm]["legs"] = {("P", "N")[i]: {v: round(band_max(f, C[k][j], lo, hi), 1)
                                                     for j, v in ((0, "jack"), (1, "first SAW"))}
                                     for i, k in enumerate((4, 5))}
                res["lane %d (%s)" % (lane_, tag)] = r
                print("lane %d" % lane_, json.dumps(r))
            else:
                print("lane %d: %s has excitations %s, not 4 and 5" % (lane_, tag, sorted(C)))
        json.dump(res, open(a.json or os.path.join(ROOT, "build", "strip_iso_e5x.json"), "w"), indent=1)
        return
    res = {}
    curves = np.load(os.path.join(ROOT, "build", "tx_path_12g_curves.npz"))
    pairs = {}
    # lane 0 (strip_iso gnss) and, from S2e (P29), lane 1 (strip_iso gnss1: the same port meanings, channel B)
    for tag, ch, jack, names in (("gnss", "A", "J701", {3: "TX flip-flop A, Q leg", 5: "GTP TX0 lane, P leg", 6: "GTP TX0 lane, N leg",
                                          7: "3.75 GHz clock Q0, P leg", 9: "sampler 0 D input"}),
                           ("gnss1", "B", "J801", {3: "lane 1: TX flip-flop B, Q leg", 5: "lane 1: GTP TX1 lane, P leg",
                                           6: "lane 1: GTP TX1 lane, N leg", 7: "lane 1: 3.75 GHz clock Q2, P leg",
                                           9: "lane 1: sampler 1 D input"})):
        f, C = cols(tag + a.suffix)
        if C:
            lane(res, f, C, curves, ch, names, jack)
            if 5 in C and 6 in C:
                pairs[tag] = (f, C, jack)
                res[tag + " lane pair (5 and 6)"] = pair(f, C)
                print(tag, "pair", json.dumps(res[tag + " lane pair (5 and 6)"]))
    if pairs and a.suffix:
        plot_pairs(pairs, a.suffix)
    if not a.suffix:
        fanout_main(res)
    json.dump(res, open(os.path.join(ROOT, "build", "strip_iso%s.json" % a.suffix), "w"), indent=1)


def pair(f, C, ks=(5, 6)):
    """Both legs of a lane (excitations 5 P, 6 N; the ECP5's 4 and 5) into the jack (1) and the first SAW (2), per
    leg's incident wave."""
    out = {}
    p, n = ks
    for nm, (lo, hi), req in (("L1", L1, 59), ("L5", L5, 67)):
        s = (f >= lo) & (f <= hi)
        legs = max(float(db(C[k][v][s]).max()) for k in (p, n) for v in (0, 1))
        summ = max(float(db(abs(C[p][v][s]) + abs(C[n][v][s])).max()) for v in (0, 1))
        diff = max(float(db(C[p][v][s] - C[n][v][s]).max()) for v in (0, 1))
        com = max(float(db((C[p][v][s] + C[n][v][s]) / 2).max()) for v in (0, 1))
        out[nm] = dict(worse_leg_db=round(legs, 1), isolation_bound_6db=round(-legs - 6, 1),
                       isolation_sum_bound_db=round(-summ, 1), isolation_balanced_diff_db=round(-diff, 1),
                       common_mode_per_leg_db=round(com, 1), required_db=req, margin_db=round(-legs - 6 - req, 1))
    return out


def plot_pairs(pairs, suffix):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, axs = plt.subplots(1, len(pairs), figsize=(6.2 * len(pairs), 4.6), squeeze=False)
    for ax, (tag, (f, C, jack)) in zip(axs[0], pairs.items()):
        g = f / 1e9
        for k, c, nm in ((5, "C0", "P leg"), (6, "C1", "N leg")):
            ax.plot(g, db(np.maximum(abs(C[k][0]), abs(C[k][1]))), c, lw=1, label="%s alone (worse of %s, SAW in)" % (nm, jack))
        sb = np.maximum(abs(C[5][0]) + abs(C[6][0]), abs(C[5][1]) + abs(C[6][1]))
        df = np.maximum(abs(C[5][0] - C[6][0]), abs(C[5][1] - C[6][1]))
        ax.plot(g, db(sb), "k", lw=1.2, label="pair, sum bound |P| + |N|")
        ax.plot(g, db(df), "C2", lw=1, ls="--", label="pair, balanced |P - N|")
        ax.axhline(-59, color="C3", lw=0.9, ls="--", label="-59 dB (FRONTEND 3.3, L1)")
        ax.axhline(-67, color="C4", lw=0.9, ls=":", label="-67 dB (tri-band, L5)")
        for (lo, hi) in (L1, L5):
            ax.axvspan(lo / 1e9, hi / 1e9, color="0.85", lw=0)
        ax.set_xlim(0.5, 4.0)
        ax.set_ylim(-120, -20)
        ax.grid(alpha=0.3)
        ax.set_xlabel("GHz")
        ax.set_ylabel("dB")
        ax.set_title("%s%s: the TX lane into %s / the first SAW (openEMS)" % (tag, suffix, jack), fontsize=9)
        ax.legend(fontsize=7, loc="upper left")
    fig.tight_layout()
    p = os.path.join(ROOT, "docs", "images", "sim", "gnss_lanes%s.png" % suffix)
    fig.savefig(p, dpi=110)
    plt.close(fig)
    print("wrote", os.path.relpath(p, ROOT))


def lane(res, f, C, curves, ch, names, jack="J701"):
    fc = curves["f"]
    for k, S in C.items():
        r = {}
        for v, vn in ((1, "GNSS jack " + jack), (2, "first SAW input"), (10, "balun output T201.1"), (3, "FF Q"), (9, "sampler D")):
            if v == k:
                continue
            r[vn] = dict(L1_db=round(band_max(f, S[v - 1], *L1), 1), at_3p75_db=round(band_max(f, S[v - 1], 3.70e9, 3.80e9), 1),
                         worst_0p05_12_db=round(float(db(S[v - 1]).max()), 1))
        if k in (3, 5, 6):
            worst = max(r["GNSS jack " + jack]["L1_db"], r["first SAW input"]["L1_db"])
            r["isolation_L1_db"] = round(-worst, 1)
            r["isolation_L1_bound_db"] = round(-worst - 6, 1)
            r["required_db"] = 59
            r["margin_db"] = round(-worst - 6 - 59, 1)
            # FRONTEND.md 3.3's second line, L5/E5b (1164-1215 MHz): 65-67 dB for a tri-band lane (C and D today);
            # lane 0 is an L1 lane, so this is for the record
            w5 = max(band_max(f, S[0], *L5), band_max(f, S[1], *L5))
            r["isolation_L5_bound_db"] = round(-w5 - 6, 1)
            r["L5_required_tri_band_db"] = 67
        if k == 7:
            # FRONTEND.md 2.7: the 3.75 GHz clock folds to DC (no timing effect), but must stay out of LNA1's
            # compression.  An LVPECL leg is about +2 dBm; SAW0 gives >= 30 dB at 3.3-4.2 GHz; LNA1 (BGA524N6) has an
            # input P1dB of -12 dBm.  Asked here: 20 dB under it, -32 dBm at LNA1's input.
            c = max(band_max(f, S[0], 3.70e9, 3.80e9), band_max(f, S[1], 3.70e9, 3.80e9))
            lna1 = 2.0 + c + 6 - 30.0                      # +6: both legs in phase, a bound
            r["clock_into_gnss_input_db"] = round(c, 1)
            r["clock_at_lna1_dbm_bound"] = round(lna1, 1)
            r["clock_required_dbm"] = -32.0
            r["clock_margin_db"] = round(-32.0 - lna1, 1)
        if k == 9:
            g = {}
            for row in "ABCD":
                s21 = curves["%s_%s_s21" % (ch, row)]
                chain = float(np.max(s21[(fc >= L1[0]) & (fc <= L1[1])]))      # balun pin 1 to the jack at L1
                to_jack = r["balun output T201.1"]["L1_db"] + chain
                g[row] = dict(chain_L1_db=round(chain, 1), sampler_to_jack_db=round(to_jack, 1),
                              margin_poor_db=round(-81 - to_jack, 1), margin_typical_db=round(-59 - to_jack, 1))
            r["re_radiation"] = g
        res[names.get(k, str(k))] = r
        print(names.get(k, k), json.dumps(r))


def fanout_main(res):
    f2, C2 = cols("fanout")
    if C2:
        S = C2[5]                                           # U103.10 (Q2 P, TX clock lane 1) driven
        lab = ["Q0P", "Q0N", "Q1P", "Q1N", "Q2P", "Q2N", "Q3P", "Q3N", "C723 (S0 P far)", "C724 (S0 N far)", "C823", "C824"]
        fan = {lab[j]: round(band_max(f2, S[j], 3.70e9, 3.80e9), 1) for j in range(len(lab)) if j != 4}
        res["fanout, Q2P driven, at 3.75 GHz"] = fan
        print("fanout", json.dumps(fan))
        res["fanout_lanes"] = fanout_lanes(f2, S)
        for k, v in res["fanout_lanes"].items():
            print("fanout", k, json.dumps(v))
        plot_fanout(f2, S)


# The fan-out (S2c): U103's pins 15/14 Q0 (TX clock lane 0), 12/11 sampler lane 0 (CLK_S0_P/N), 10/9 Q2 (TX clock
# lane 1, the aggressor: port 5 = pin 10 driven), 7/6 sampler lane 1; C723/C724 and C823/C824 the samplers' blocks.
# Every clock is the same 3.75 GHz, so the coupling is coherent: a static phase pull of at most atan(c) / (2 pi f),
# not jitter.  c, the victim's differential coupling relative to its own wave, bounded from the one leg driven:
# - (|S_vP| + |S_vN|) for the aggressor's P leg; its N leg (pin 9) is 0.5 mm farther from every victim, so its
#   coupling is no larger, and the differential sum (|S_vP,aP| + |S_vN,aP| + |S_vP,aN| + |S_vN,aN|) / 2 is at most this;
# - near end (U103's pins) plus far end (the blocks): the backward wave reflects off the ADCLK944's low-impedance
#   output (|Gamma| <= 1) and reaches the receiver too;
# - the victim's own wave taken as 0 dB (its line within the window is 4 mm: about 0.1 dB).
# clock_paths.crosstalk's bound (Johnson's rule on the routed segments): -21 dB, 3.77 ps, TX lane 1 into sampler lane 0.
FAN_VICTIMS = {"sampler clock, lane 0": dict(near=(2, 3), far=(8, 9)),
               "sampler clock, lane 1": dict(near=(6, 7), far=(10, 11)),
               "TX clock, lane 0": dict(near=(0, 1), far=())}
F_CLK = 3.75e9


def fanout_lanes(f, S):
    out = {}
    for name, v in FAN_VICTIMS.items():
        r = {}
        for fc in (F_CLK, 2 * F_CLK, 3 * F_CLK):
            i = int(np.argmin(abs(f - fc)))
            near = sum(abs(S[j][i]) for j in v["near"])
            far = sum(abs(S[j][i]) for j in v["far"])
            c = near + far
            r["%.2f GHz" % (fc / 1e9)] = dict(near_db=round(float(db(near)), 1), far_db=round(float(db(far)), 1) if v["far"] else None,
                                             bound_db=round(float(db(c)), 1),
                                             phase_pull_ps=round(float(np.arctan(c) / (2 * np.pi * fc) * 1e12), 2))
        r["required_db"] = -21.0
        r["margin_db"] = round(-21.0 - r["3.75 GHz"]["bound_db"], 1)
        out["TX clock lane 1 into " + name] = r
    return out


def plot_fanout(f, S):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(9, 4.8))
    for i, (name, v) in enumerate(FAN_VICTIMS.items()):
        c = sum(abs(S[j]) for j in v["near"]) + sum(abs(S[j]) for j in v["far"])
        ax.plot(f / 1e9, db(c), "C%d" % i, lw=1.2, label="into %s: bound (near + far, both legs)" % name)
    ax.axhline(-21, color="k", ls="--", lw=0.8, label="clock_paths bound, -21 dB (3.8 ps)")
    for k in (1, 2, 3):
        ax.axvline(3.75 * k, color="0.6", lw=0.6, ls=":")
    ax.set_xlim(0, 12)
    ax.set_ylim(-80, 0)
    ax.grid(alpha=0.3)
    ax.set_xlabel("GHz")
    ax.set_ylabel("dB")
    ax.set_title("ADCLK944 fan-out: TX clock lane 1 (U103.10 driven) into the other lanes (openEMS)")
    ax.legend(fontsize=8)
    fig.tight_layout()
    p = os.path.join(ROOT, "docs", "images", "sim", "fanout_xtalk.png")
    fig.savefig(p, dpi=110)
    plt.close(fig)
    print("wrote", os.path.relpath(p, ROOT))


if __name__ == "__main__":
    main()
