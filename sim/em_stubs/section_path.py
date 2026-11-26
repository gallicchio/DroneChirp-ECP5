#!/usr/bin/env python3
"""section_path.py - the pod's transmit path with the openEMS stub section in place of the circuit's (spec S2-1 with
the stub section as EM sees it; docs/SIMULATION_PLAN.md section 2, item 6).  S2c, 2026-11-26.

section_12g_analyse.py compares the section's openEMS S21 (built over thru, the stubs moved +1.5 % for JLCPCB's mask)
with the circuit model.  Here the EM section replaces the circuit's in tx_path_12g's path, as a ratio: the path's S21
times |EM section| / |the circuit's own section|, where the circuit's section is the one the path holds (as_laid_rows'
Ends.tail, SW2 RFC to LS5's far pad, as laid, over its own length of line), so a notch the circuit has and EM moves
is taken out where the path has it.  The section's mismatch with its neighbours is taken as the circuit's.  The EM run is
channel A's section (U207); channel B's is scaled by the same ratio over its own circuit section.  Where bank_path.py's
curves exist (the bank's EM coupling), the two are combined.

    ~/.local/micromamba/envs/em/bin/python sim/em_stubs/section_path.py [--curves C.npz] [--board B] [--section pod|ecp5]
Writes build/section_path.json and docs/images/sim/section_path.png.
"""
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SIM = os.path.dirname(HERE)
ROOT = os.path.dirname(SIM)
sys.path[:0] = [HERE, SIM]
import section_12g_analyse as SA    # noqa: E402

PASS = {"A": (10e6, 350e6), "B": (200e6, 1100e6), "C": (650e6, 1875e6), "D": (200e6, 1450e6)}
STOP = [(3.7e9, 5.0e9), (5.0e9, 6.0e9), (6.0e9, 8.0e9), (8.0e9, 10.0e9), (10.0e9, 12.0e9)]
db = lambda x: 20 * np.log10(np.maximum(np.abs(x), 1e-15))


def circuit_section(f, ch="A", board=None):
    """|S21| (dB) of the path's own stub section (as_laid_rows.Ends.tail, built line) over its own length of line."""
    for p in (os.path.join(SIM, "integrated_filters"), os.path.join(ROOT, "gen")):
        if p not in sys.path:
            sys.path.insert(0, p)
    import as_laid_rows as AL
    import extract_rf as X
    import filters_bank as FB
    import rfparts as rp
    import tx_path_12g as TP
    AL.use_built_line()
    AL.F = f
    E = AL.Ends(X.Board(board or TP.COPY), ch)
    m = E.tail(1.0)
    L = sum(e["len_mm"] for e in E.tail_els if e["kind"] == "line") + \
        sum(e.get("pitch_mm") or 0.0 for e in E.tail_els if e["kind"] == "part")
    _, s21, _, _ = rp.s_params(m)
    _, t21, _, _ = rp.s_params(FB.cpwg(f, L, 1.0))
    return db(s21) - db(t21), L


def em_section(name):
    """(f, S21) of a board's EM stub section over its own line: built / thru, or, if the thru does not pass (median
    S21 under -3 dB at 0.5-2 GHz), the built run alone calibrated to 0 dB at 0.1-0.5 GHz (its lead lines' loss there is
    a few hundredths of a dB; the run's own offset about -1 dB on the ECP5 board's)."""
    f, b11, b21 = SA.s_of(name, "built")
    try:
        _, t11, t21 = SA.s_of(name, "thru")
        lb = (f >= 0.5e9) & (f <= 2e9)
        ok = np.median(db(t21[lb])) > -3.0
    except FileNotFoundError:
        ok = False
    if ok:
        return f, b21 / t21, "built / thru"
    lo = (f >= 0.1e9) & (f <= 0.5e9)
    return f, b21 / np.median(np.abs(b21[lo])), "built alone, calibrated to 0 dB at 0.1-0.5 GHz (thru invalid)"


def ratio_db(fc, ch="A", name="pod", board=None):
    f, s21, how = em_section(name)
    em = db(SA.shifted(f, s21, SA.F_SHIFT))
    emc = np.interp(fc, f, em, left=0.0, right=em[-1])
    cs, L = circuit_section(fc, ch, board)
    r = np.where(fc >= f[0], emc - cs, 0.0)                  # below the EM grid's 50 MHz: no correction
    return r, emc, cs, L


def main(curves_path=os.path.join(ROOT, "build", "tx_path_12g_curves.npz"), board=None, section="pod"):
    """section: whose EM stub section goes into the path ("ecp5": the ECP5 board's in the pod's path, the pod's rows a
    stand-in for the ECP5 board's, which are the same parts in the same RF block)."""
    C = np.load(curves_path)
    fc = C["f"]
    R = {ch: ratio_db(fc, ch, name=section, board=board) for ch in "AB"}
    rate = SA.RATE[section]
    out = dict(curves=os.path.relpath(curves_path, ROOT), f_shift=SA.F_SHIFT, section=section, em=em_section(section)[2],
               rate_gbps=rate / 1e9, rows={})
    plots = {}
    for ch in "AB":
        bp = os.path.join(ROOT, "build", "bank_path_%s_curves.npz" % ch)
        B = np.load(bp) if os.path.exists(bp) else None
        rc, emc, cs, L = R[ch]
        out["section_" + ch] = dict(len_mm=round(L, 2))
        for row in "ABCD":
            k = "%s_%s_" % (ch, row)
            s21 = C[k + "s21"]
            ps = (fc >= PASS[row][0]) & (fc <= PASS[row][1])
            ref = float(np.mean(s21[ps]))
            ref_em = float(np.mean((s21 + rc)[ps]))
            supp_c = ref - s21
            supp_e = ref_em - (s21 + rc)
            mc_c = C[k + "supp_mc_min"]
            mc_b = B[row + "_s1_mc"] if B is not None and (row + "_s1_mc") in B else None

            def est(lo, hi, base):
                """The worst board's suppression over [lo, hi] with the EM section: the circuit's worst board moved by
                what the EM section does to the nominal board over the band (pointwise, a nominal notch the MC boards
                don't share would count against them)."""
                s = (fc >= lo) & (fc <= hi)
                delta = float(supp_e[s].min() - supp_c[s].min())
                return round(float(base[s].min()) + min(0.0, delta), 1), round(delta, 1)
            res = dict(pass_level_change_db=round(ref_em - ref, 3), bands={})
            for lo, hi in STOP:
                s = (fc >= lo) & (fc <= hi)
                e, d = est(lo, hi, mc_c)
                res["bands"]["%.1f-%.1f" % (lo / 1e9, hi / 1e9)] = dict(
                    nominal_circuit_db=round(float(supp_c[s].min()), 1), nominal_em_section_db=round(float(supp_e[s].min()), 1),
                    mc_circuit_db=round(float(mc_c[s].min()), 1), mc_em_section_db=e,
                    mc_em_section_and_bank_db=est(lo, hi, mc_b)[0] if mc_b is not None else None)
            bands = res["bands"].values()
            res["worst_3p7_12"] = dict(nominal_em_section_db=min(v["nominal_em_section_db"] for v in bands),
                                       mc_em_section_db=min(v["mc_em_section_db"] for v in bands),
                                       mc_em_section_and_bank_db=min(v["mc_em_section_and_bank_db"] for v in bands)
                                       if mc_b is not None else None)
            res["images"] = {}
            for rr, kk, lo, hi in SA.image_bands(rate):
                if rr != row or hi <= 3.7e9:
                    continue
                s = (fc >= max(lo, 3.7e9)) & (fc <= hi)
                res["images"]["%d: %.2f-%.2f" % (kk, lo / 1e9, hi / 1e9)] = dict(
                    nominal_circuit_db=round(float(supp_c[s].min()), 1), nominal_em_section_db=round(float(supp_e[s].min()), 1),
                    mc_circuit_db=round(float(mc_c[s].min()), 1), mc_em_section_db=est(max(lo, 3.7e9), hi, mc_c)[0])
            out["rows"][ch + row] = res
            plots[ch + row] = (supp_c, supp_e, mc_c)
            print(ch + row, json.dumps(res), flush=True)
    tag = "" if section == "pod" else "_" + section
    json.dump(out, open(os.path.join(ROOT, "build", "section_path%s.json" % tag), "w"), indent=1)
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, axs = plt.subplots(1, 2, figsize=(14, 5))
    _, emc, cs, _ = R["A"]
    axs[0].plot(fc / 1e9, cs, "--", lw=1, label="the path's circuit section (the pod's, channel A, as laid)")
    axs[0].plot(fc / 1e9, emc, lw=1.2, label="openEMS, stubs +%.1f %%" % (100 * SA.F_SHIFT))
    for rr, kk, lo, hi in SA.image_bands(rate):
        axs[0].axvspan(lo / 1e9, hi / 1e9, color="C3", alpha=0.05)
    axs[0].set_ylim(-100, 2)
    axs[0].set_title("%s stub section, S21 over its own line (red: the rows' images at %g Gb/s)" % (
        "pod" if section == "pod" else "ECP5 5 Gb/s", rate / 1e9), fontsize=9)
    for i, row in enumerate("ABCD"):
        supp_c, supp_e, mc_c = plots["A" + row]
        axs[1].plot(fc / 1e9, supp_c, "C%d:" % i, lw=0.8)
        axs[1].plot(fc / 1e9, supp_e, "C%d-" % i, lw=1, label="row %s, nominal, EM section (dotted: circuit)" % row)
    axs[1].axhline(40, color="k", ls="--", lw=0.8, label="S2-1: 40 dB")
    axs[1].set_ylim(0, 160)
    axs[1].set_xlim(3, 12)
    axs[1].set_title("channel A: below the pass band, balun pin 1 to the jack%s" % (
        "" if section == "pod" else " (the pod's rows and path, the ECP5 board's EM stub section)"), fontsize=9)
    for ax in axs:
        ax.grid(alpha=0.3)
        ax.set_xlabel("GHz")
        ax.legend(fontsize=7)
    axs[0].set_ylabel("dB")
    axs[1].set_ylabel("dB below the mean pass-band level")
    fig.tight_layout()
    p = os.path.join(ROOT, "docs", "images", "sim", "section_path%s.png" % tag) if section == "pod" else \
        os.path.join(os.path.dirname(ROOT), "DroneChirp-ECP5", "docs", "images", "ecp5", "sim", "section_path_estimate.png")
    fig.savefig(p, dpi=110)
    print("wrote", os.path.relpath(p, ROOT))


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--curves", default=os.path.join(ROOT, "build", "tx_path_12g_curves.npz"))
    ap.add_argument("--board", default=None, help="the board the curves were run on (its stub section is divided out)")
    ap.add_argument("--section", choices=("pod", "ecp5"), default="pod")
    a = ap.parse_args()
    main(a.curves, a.board, a.section)
