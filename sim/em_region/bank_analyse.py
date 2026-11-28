#!/usr/bin/env python3
"""bank_analyse.py - the bank's EM leakage (bank_leak.py's runs) against spec S2-3, and the transmit path's
suppression with it added (S2-1).

S2-3 (SIMULATION_PLAN.md section 5): the leakage from a row's input throw to its output throw at most the row's mask
less 15 dB: 55 dB where the mask is 40 (and 3.7-12 GHz for every row), 65 dB for B's 2.5-3.7 GHz, 40 dB for C's and D's
GNSS stop.  The path with the leak: |S21| of the path plus |leak| times the path with that row a line (in phase: a
bound), against the row's mean pass-band level.

    ~/.local/micromamba/envs/em/bin/python sim/em_region/bank_analyse.py [--ch A]
"""
import argparse
import glob
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SIM = os.path.dirname(HERE)
ROOT = os.path.dirname(SIM)
sys.path[:0] = [SIM]
OUT = os.path.join(HERE, "out")
REQ = {  # row: [(lo, hi, required leakage dB)]
    "A": [(0.42e9, 3.7e9, -55), (3.7e9, 12e9, -55)],
    "B": [(0.05e9, 0.15e9, -55), (1.3e9, 2.5e9, -55), (2.5e9, 3.7e9, -65), (3.7e9, 12e9, -55)],
    "C": [(0.05e9, 0.5e9, -55), (1.559e9, 1.61e9, -40), (2.5e9, 3.7e9, -55), (3.7e9, 12e9, -55)],
    "D": [(0.05e9, 0.15e9, -45), (1.559e9, 1.61e9, -40), (1.7e9, 2.9e9, -55), (2.5e9, 3.7e9, -45), (3.7e9, 12e9, -55)],
}
ROWS = "ABCD"


def load(ch, tag=None):
    cols, f = {}, None
    for p in sorted(glob.glob(os.path.join(OUT, "%s_p*.npz" % (tag or "bank%s" % ch)))):
        d = np.load(p)
        inf = json.loads(str(d["info"]))
        if inf.get("aborted") or not inf.get("version"):    # stopped by the watchdog, or S2's unstable model
            print("skipped (%s):" % ("aborted" if inf.get("aborted") else "old model"), os.path.basename(p))
            continue
        k = int(p.split("_p")[-1].split(".")[0])
        cols[k] = d["S"]
        f = d["f"]
    return f, cols


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ch", default="A")
    ap.add_argument("--overlay", default=None, help="S2h: a bank_leak --tag (another board's rerun of some excitations): "
                    "its columns replace the channel's; writes bank_leak_<ch>_<tag>.json and its figure")
    a = ap.parse_args()
    f, cols = load(a.ch)
    if a.overlay:
        f2, c2 = load(a.ch, a.overlay)
        assert c2 and np.allclose(f2, f), "no overlay runs, or another frequency grid"
        print("overlay %s: columns %s" % (a.overlay, sorted(c2)))
        cols.update(c2)
    out = dict(ch=a.ch, rows={})
    db = lambda x: 20 * np.log10(np.maximum(np.abs(x), 1e-15))
    curves = np.load(os.path.join(ROOT, "build", "tx_path_12g_curves.npz"))
    fc = curves["f"]
    for k, r in enumerate(ROWS, 1):
        if k not in cols:
            continue
        S = cols[k]
        leak = S[4 + k - 1]                                   # SW2's throw for the same row
        res = dict(s11_in=None, bands=[])
        for lo, hi, req in REQ[r]:
            s = (f >= lo) & (f <= hi)
            w = float(db(leak[s]).max())
            res["bands"].append(dict(band_ghz=[lo / 1e9, hi / 1e9], required_db=req, leak_worst_db=round(w, 1),
                                     margin_db=round(req - w, 1), at_ghz=round(float(f[s][np.argmax(db(leak[s]))] / 1e9), 2)))
        # the other rows' outputs and the far RFC, for the record
        res["to_other_rows_worst_db"] = {ROWS[j]: round(float(db(S[4 + j]).max()), 1) for j in range(4) if j != k - 1}
        if S.shape[0] >= 10:
            res["to_sw2_rfc_worst_db"] = round(float(db(S[9]).max()), 1)
        # the path with the leak (channel A's circuit, nominal)
        key = "%s_%s_" % (a.ch, r)
        s21, base = curves[key + "s21"], curves[key + "base"]
        lk = np.interp(fc, f, np.abs(leak), left=np.abs(leak[0]), right=np.abs(leak[-1]))
        tot = 20 * np.log10(10 ** (s21 / 20) + lk * 10 ** (base / 20))
        lo_, hi_ = {"A": (10e6, 350e6), "B": (200e6, 1100e6), "C": (650e6, 1875e6), "D": (200e6, 1450e6)}[r]
        ref = float(np.mean(s21[(fc >= lo_) & (fc <= hi_)]))
        sel = fc >= 3.7e9
        res["path_supp_3p7_12_with_leak_db"] = round(float(ref - tot[sel].max()), 1)
        res["path_supp_3p7_12_circuit_db"] = round(float(ref - s21[sel].max()), 1)
        out["rows"][r] = res
        print(r, json.dumps(res))
    if 9 in cols:
        S = cols[9]
        out["rfc_to_rfc_worst_db"] = {"%.1f-%.1f GHz" % (lo / 1e9, hi / 1e9): round(float(db(S[9][(f >= lo) & (f <= hi)]).max()), 1)
                                      for lo, hi in ((0.05e9, 1.9e9), (1.9e9, 3.7e9), (3.7e9, 8e9), (8e9, 12e9))}
        print("SW1 RFC -> SW2 RFC", out["rfc_to_rfc_worst_db"])
    sfx = a.ch + ("_" + a.overlay if a.overlay else "")
    if a.overlay:
        out["overlay"] = a.overlay
    json.dump(out, open(os.path.join(ROOT, "build", "bank_leak_%s.json" % sfx), "w"), indent=1)
    plot(f, cols, sfx)


def plot(f, cols, ch):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    db = lambda x: 20 * np.log10(np.maximum(np.abs(x), 1e-15))
    fig, ax = plt.subplots(figsize=(10, 5))
    for k, r in enumerate(ROWS, 1):
        if k in cols:
            ax.plot(f / 1e9, db(cols[k][4 + k - 1]), "C%d" % k, lw=1, label="row %s: its input throw to its output throw" % r)
    if 9 in cols:
        ax.plot(f / 1e9, db(cols[9][9]), "k:", lw=1, label="SW1 RFC to SW2 RFC")
    ax.axhline(-55, color="C3", ls="--", lw=0.8, label="S2-3: -55 dB (mask 40 + 15)")
    ax.set_xlabel("GHz")
    ax.set_ylabel("dB")
    ax.set_ylim(-140, -20)
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8)
    ax.set_title("Channel %s bank: EM leakage round each row (openEMS, parts off, pads 50 ohm)" % ch)
    fig.tight_layout()
    p = os.path.join(ROOT, "docs", "images", "sim", "bank_leak_%s.png" % ch)
    fig.savefig(p, dpi=110)
    print("wrote", os.path.relpath(p, ROOT))


if __name__ == "__main__":
    main()
