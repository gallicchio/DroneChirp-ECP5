#!/usr/bin/env python3
"""section_12g_analyse.py - section_12g.py's runs against the circuit models: the ECP5 board's 5 Gb/s section against
DroneChirp-ECP5's sim/stubs_5g.section (its stubs and inductors), the pod's against filters_bank.stub_section.

S21 is the section's (built) over the same length of line (thru), both openEMS, so the lead lines and ports cancel;
the model is the section over its own line of the same length.  Prints the notches (the local minima of S21 under
-20 dB), the worst S21 over each stop band, S21 at 1.875 GHz and the worst S11 below 2 GHz.

    ~/.local/micromamba/envs/em/bin/python sim/em_stubs/section_12g_analyse.py
Writes build/section_12g.json, docs/images/sim/section_12g_pod.png and DroneChirp-ECP5's
docs/images/ecp5/sim/section_12g_ecp5.png.
"""
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SIM = os.path.dirname(HERE)
ROOT = os.path.dirname(SIM)
sys.path[:0] = [SIM, HERE]
import filters_bank as FB       # noqa: E402
import rfparts as rp            # noqa: E402
import section_em as SEC        # noqa: E402

OUT = os.path.join(HERE, "out")
db = lambda x: 20 * np.log10(np.maximum(np.abs(x), 1e-12))


def s_of(name, case):
    """A run's S11 and S21 (port 1 driven).  S2c's rerun (_s2c) is taken first where it exists; an aborted run is
    refused (FileNotFoundError, as if missing)."""
    for tag in ("_s2c", ""):
        path = os.path.join(OUT, "s12_%s_%s%s.npz" % (name, case, tag))
        if os.path.exists(path):
            info = json.loads(str(np.load(path)["info"]))
            if not info.get("aborted"):
                break
            print("s_of: %s was aborted; skipped" % os.path.basename(path))
    else:
        raise FileNotFoundError("s12_%s_%s: no valid run" % (name, case))
    p1 = np.load(path)
    f = p1["f"]
    s11 = p1["uref1"] / p1["uinc1"]
    s21 = p1["uref2"] / p1["uinc1"]
    return f, s11, s21


def model(name, f):
    L = SEC.X_HI - SEC.X_LO - 2 * SEC.XP                    # between the port planes
    if name == "ecp5":
        sys.path.insert(0, os.path.join(os.path.dirname(ROOT), "DroneChirp-ECP5", "sim"))
        import stubs_5g as S5
        d = json.load(open(os.path.join(os.path.dirname(ROOT), "DroneChirp-ECP5", "build", "stubs_5g.json")))["ecp5_5g"]
        stub_f = [x * 1e9 for x in d["stub_f_ghz"]]
        L_nh = d["inductors_nh"]
        parts = S5.parts_for(L_nh[0], L_nh[1:4])
        sec = FB.stub_section(f, 1.0, None, 1.0, stub_f=stub_f, parts=parts)
    else:
        sec = FB.stub_section(f, 1.0)
    # the model's section sits between lines making up the same plane-to-plane length; compare as section over line
    Lsec = 1.0 + 4 * 2.0 + 0.97 + 0.59                      # rough: the section's own span (cancels in the ratio)
    m = rp.cascade(FB.cpwg(f, max(L - Lsec, 0.0) / 2), sec, FB.cpwg(f, max(L - Lsec, 0.0) / 2))
    t = FB.cpwg(f, L)
    s11, s21, _, _ = rp.s_params(m)
    _, t21, _, _ = rp.s_params(t)
    return s11, s21 / t21


def notches(f, g, lo=3e9, hi=12e9):
    s = (f >= lo) & (f <= hi)
    ff, gg = f[s], g[s]
    i = [k for k in range(1, len(gg) - 1) if gg[k] < gg[k - 1] and gg[k] < gg[k + 1] and gg[k] < -20]
    return [(round(float(ff[k] / 1e9), 3), round(float(gg[k]), 1)) for k in i]


# the rows' pass bands (sim/em_region/bank_analyse.py's) and each board's line rate: a one-bit NRZ stream's images of a
# pass band [lo, hi] sit at k R +- [lo, hi]; the stub section is there to hold them down above 3 GHz
ROW_PASS = {"A": (10e6, 350e6), "B": (200e6, 1100e6), "C": (650e6, 1875e6), "D": (200e6, 1450e6)}
RATE = {"pod": 3.75e9, "ecp5": 5.0e9}
# S1 (2026-11-26): with JLCPCB's mask (30.5 um in the gaps, not em_stubs' 50 um) the printed stubs sit about 1.5 %
# higher in frequency than section_em.py's openEMS puts them (+0.3 % from STUB_F, not -1.2 to -1.6 %)
F_SHIFT = 0.015


def image_bands(rate, f_hi=12e9):
    out = []
    for r, (lo, hi) in ROW_PASS.items():
        for k in (1, 2, 3):
            for a, b in ((k * rate - hi, k * rate - lo), (k * rate + lo, k * rate + hi)):
                a, b = max(a, 3e9), min(b, f_hi)
                if b > a:
                    out.append((r, k, a, b))
    return out


def shifted(f, g, shift):
    """S21 with its stub features moved up by shift: g(f / (1 + shift)), the whole curve above 2.5 GHz (the stubs set
    it there; below, the inductors and the line, which the mask hardly moves)."""
    m = np.interp(f / (1 + shift), f, np.abs(g))
    return np.where(f > 2.5e9, m, np.abs(g))


def main():
    out = {}
    curves = {}
    bands = {"ecp5": [(4.9e9, 10e9), (10e9, 12e9), (3e9, 4.9e9)], "pod": [(4.3e9, 8e9), (8e9, 12e9), (3e9, 4.3e9)]}
    for name in ("ecp5", "pod"):
        try:
            f, b11, b21 = s_of(name, "built")
            _, t11, t21 = s_of(name, "thru")
        except FileNotFoundError as e:
            print(name, "missing", e)
            continue
        # S2c: a thru that does not pass (ECP5's of 2026-11-26: 70 x 170 cells, 28 s, S21 -27 dB flat) would scale the
        # section by +27 dB; then the built run is used alone (its lead lines' loss left in, a few tenths of a dB)
        lb = (f >= 0.5e9) & (f <= 2e9)
        thru_ok = bool(np.median(db(t21[lb])) > -3.0)
        if not thru_ok:
            print(name, "thru invalid (median S21 %.1f dB at 0.5-2 GHz): the built run alone" % np.median(db(t21[lb])))
        em21 = b21 / t21 if thru_ok else b21
        m11, m21 = model(name, f)
        r = dict(thru_valid=thru_ok, em_notches=notches(f, db(em21)), model_notches=notches(f, db(m21)),
                 s21_1875_em_db=round(float(db(em21[np.argmin(abs(f - 1.875e9))])), 2),
                 s21_1875_model_db=round(float(db(m21[np.argmin(abs(f - 1.875e9))])), 2),
                 s11_below_2g_em_db=round(float(db(b11[f <= 2e9]).max()), 1), s11_below_2g_model_db=round(float(db(m11[f <= 2e9]).max()), 1))
        emc = shifted(f, em21, F_SHIFT)
        r["em_notches_corrected"] = notches(f, db(emc))
        for lo, hi in bands[name]:
            s = (f >= lo) & (f <= hi)
            r["worst_%.1f_%.1f_em_db" % (lo / 1e9, hi / 1e9)] = round(float(db(em21[s]).max()), 1)
            r["worst_%.1f_%.1f_em_corrected_db" % (lo / 1e9, hi / 1e9)] = round(float(db(emc[s]).max()), 1)
            r["worst_%.1f_%.1f_model_db" % (lo / 1e9, hi / 1e9)] = round(float(db(m21[s]).max()), 1)
        imgs = []
        for row, k, lo, hi in image_bands(RATE[name]):
            s = (f >= lo) & (f <= hi)
            imgs.append(dict(row=row, k=k, ghz=[round(lo / 1e9, 3), round(hi / 1e9, 3)], em_db=round(float(db(em21[s]).max()), 1),
                             em_corrected_db=round(float(db(emc[s]).max()), 1), model_db=round(float(db(m21[s]).max()), 1)))
        r["images"] = imgs
        out[name] = r
        curves[name] = (f, em21, m21)
        print(name, json.dumps(r))
    json.dump(out, open(os.path.join(ROOT, "build", "section_12g.json"), "w"), indent=1)
    if curves:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        for name, (f, e, m) in curves.items():
            fig, ax = plt.subplots(figsize=(8, 4.5))
            ax.plot(f / 1e9, db(e), lw=1.5, label="openEMS, as placed (section_em's 50 um mask, tan d 0.02)")
            ax.plot(f / 1e9, db(shifted(f, e, F_SHIFT)), lw=1, label="openEMS, stubs +%.1f %% (S1: JLCPCB's mask)" % (100 * F_SHIFT))
            for row, k, lo, hi in image_bands(RATE[name]):
                ax.axvspan(lo / 1e9, hi / 1e9, color="C3", alpha=0.06)
            ax.plot(f / 1e9, db(m), "--", lw=1, label="circuit model")
            ax.set_ylim(-90, 2)
            ax.grid(alpha=0.3)
            ax.set_xlabel("GHz")
            ax.set_ylabel("dB")
            ax.set_title("%s stub section, S21 over its own length of line" % ("ECP5 5 Gb/s" if name == "ecp5" else "pod 3.75 Gb/s"))
            ax.legend(fontsize=8)
            fig.tight_layout()
            # each board's figure in its own repo: the pod's docs/images/sim, the ECP5 board's docs/images/ecp5/sim
            d = os.path.join(ROOT, "docs", "images", "sim") if name == "pod" else \
                os.path.join(os.path.dirname(ROOT), "DroneChirp-ECP5", "docs", "images", "ecp5", "sim")
            os.makedirs(d, exist_ok=True)
            p = os.path.join(d, "section_12g_%s.png" % name)
            fig.savefig(p, dpi=110)
            plt.close(fig)
            print("wrote", p)

if __name__ == "__main__":
    main()
