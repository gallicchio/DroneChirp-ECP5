#!/usr/bin/env python3
"""section_diag_analyse.py - S2d's stub-section diagnostic set (section_12g.py --tag _s2d on the ECP5 board's frozen
copper), against the as-built run and each case's own circuit counterpart.  S2d, 2026-11-26.

The question (sim/PATH_MODEL.md 11.10): S2c's EM built/thru rises to a broad floor (-80 dB at 6 GHz to -50 dB at
8.5-9.6 GHz) and two -30 dB peaks (9.9, 10.4 GHz) where the circuit has -60 to -110 dB.  The peaks are the section's
own transmission resonances moved down by the real node capacitance; the floor is a bypass.  Each case removes one
suspect:
  built         (S2c)  the section as laid
  built+stitch  (D6)   a fence along the section and a 2.4 mm via grid over the pour: the pour/In1 cavity, side coupling
  nostubs       (D5)   the inductors and their pads alone: is their blocking bypassed?
  built idealL  (D1)   each inductor L alone, no self-resonance C
  built+nopads  (D2)   no inductor pads or pad clearance: each L across a 0.38 mm gap in the bare line
  plainbuilt    (D3)   the four stubs on a plain line, no inductors or pads
  built+septum  (D7)   S2h: built, plus a GND via row across the line at each inductor's centre, both sides (a fix?)
  thru          (S2c)  the line alone
Every S21 is over the thru (the same length of line).  The circuit counterpart is filters_bank's ladder with the EM's
own assumptions (lossless L||C at the SRF, the 7628's conductivity: tan d = 0.02 x 5.5 GHz / f on the stubs) and the
EM-fitted node capacitance (C_NODE 0.25 pF, C_PAD1 0.136 pF, the Nov-22 fit), with the same piece removed.
"EM minus circuit" over 6-12 GHz is what the circuit cannot explain: a bypass.

Field maps: |E| at each dump frequency in two planes (mid-7628, the pour/In1 cavity; 0.05 mm above the mask), from
build/em_dumps/<run>/E_*.h5, with the copper outlined.

    ~/.local/micromamba/envs/em/bin/python sim/em_stubs/section_diag_analyse.py
Writes build/section_diag.json and DroneChirp-ECP5's docs/images/ecp5/sim/section_diag_s21.png,
section_diag_fields_<case>.png.
"""
import glob
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SIM = os.path.dirname(HERE)
ROOT = os.path.dirname(SIM)
sys.path[:0] = [HERE, SIM]
import filters as hb            # noqa: E402
import filters_bank as FB       # noqa: E402
import rfparts as rp            # noqa: E402
import section_em as SEC        # noqa: E402

OUT = os.path.join(HERE, "out")
ECP5 = ROOT if os.path.basename(ROOT) == "DroneChirp-ECP5" else os.path.join(os.path.dirname(ROOT), "DroneChirp-ECP5")
IMG = os.path.join(ECP5, "docs", "images", "ecp5", "sim")
db = lambda x: 20 * np.log10(np.maximum(np.abs(x), 1e-15))
CASES = [("built", "s12_ecp5_built", dict()),
         ("D6 built+stitch", "s12_ecp5_built_stitch_s2d", dict()),
         ("D5 nostubs", "s12_ecp5_nostubs_s2d", dict(stubs=False)),
         ("D1 ideal L", "s12_ecp5_built_idealL_s2d", dict(srf=False)),
         ("D2 no pads", "s12_ecp5_built_nopads_s2d", dict(c_node=0.05e-12, c_pad1=0.0)),
         ("D3 stubs on a plain line", "s12_ecp5_plainbuilt_s2d", dict(inds=False)),
         ("D7 built+septum", "s12_ecp5_built_septum_s2d", dict())]          # S2h: a GND via septum at each inductor
BANDS = [(1e9, 1.875e9), (3.0e9, 4.9e9), (4.9e9, 6.0e9), (6.0e9, 8.0e9), (8.0e9, 9.6e9), (9.6e9, 10.2e9), (10.2e9, 11.0e9),
         (11.0e9, 12.0e9)]
KAPPA_F = 5.5e9


def load(name):
    p = os.path.join(OUT, name + ".npz")
    if not os.path.exists(p):
        return None
    d = np.load(p)
    info = json.loads(str(d["info"]))
    if info.get("aborted"):
        print("aborted, skipped:", name)
        return None
    return d["f"], d["uref1"] / d["uinc1"], d["uref2"] / d["uinc1"], info


def ecp5_set():
    sys.path.insert(0, os.path.join(ECP5, "sim"))
    import stubs_5g as S5
    d = json.load(open(os.path.join(ECP5, "build", "stubs_5g.json")))["ecp5_5g"]
    return [x * 1e9 for x in d["stub_f_ghz"]], S5.parts_for(d["inductors_nh"][0], d["inductors_nh"][1:4])


def circuit(f, stub_f, parts, stubs=True, inds=True, srf=True, c_node=0.25e-12, c_pad1=0.136e-12, L=12.7):
    """The ladder (FB.stub_section's topology) with the EM's assumptions, over its own line of length L mm."""
    w = 2 * np.pi * f
    z0 = FB.cpwg_params(1.0)[0]
    beta = 2 * np.pi * f * np.sqrt(hb.ER_EFF) / 299792458.0
    td = 0.02 * KAPPA_F / np.maximum(f, 1e6) * 0.9
    q = np.sqrt(1 - 1j * td)
    gam = 1j * beta * q

    def line(mm):
        g = gam * mm * 1e-3
        z = z0 / q
        return np.array([[np.cosh(g), z * np.sinh(g)], [np.sinh(g) / z, np.cosh(g)]])

    def ind(e):
        if not inds:
            return line(FB.L0402_PAD_PITCH_MM)
        zl = 1j * w * e["value"]
        if srf:
            zl = 1.0 / (1.0 / zl + 1j * w / ((2 * np.pi * e["srf"]) ** 2 * e["value"]))
        return rp.series(zl)
    seg = (FB.STUB_PITCH_MM - FB.L0402_PAD_PITCH_MM) / 2
    cp, cn = (c_pad1, c_node) if inds else (0.0, 0.0)
    m = [rp.shunt(1j * w * cp), ind(parts[0])]
    for k, fs in enumerate(stub_f):
        y = (np.tanh(gam * hb.stub_len(fs)) * q / hb.STUB_Z) if stubs else 0 * f
        m += [line(seg), rp.shunt(y + 1j * w * cn), line(seg), ind(parts[k + 1])]
    m.append(rp.shunt(1j * w * cp))
    span = 4 * 2 * seg + (5 * FB.L0402_PAD_PITCH_MM if not inds else 0.0)
    lead = max(L - span, 0.0) / 2
    s11, s21, _, _ = rp.s_params(rp.cascade(line(lead), *m, line(lead)), z0)
    _, t21, _, _ = rp.s_params(line(L), z0)
    return s11, s21 / t21


def band_stats(f, g):
    out = {}
    for lo, hi in BANDS:
        s = (f >= lo) & (f <= hi)
        i = int(np.argmax(g[s]))
        out["%.1f-%.1f" % (lo / 1e9, hi / 1e9)] = [round(float(g[s][i]), 1), round(float(f[s][i] / 1e9), 2)]
    return out


def main():
    th = None
    for t in ("s12_ecp5_thru_s2c", "s12_ecp5_thru"):
        th = load(t)
        if th is not None and np.median(db(th[2][(th[0] > 0.5e9) & (th[0] < 2e9)])) > -3:
            break
    f, _, t21, _ = th
    stub_f, parts = ecp5_set()
    res, curves = {}, {}
    for label, name, kw in CASES:
        r = load(name)
        if r is None:
            print("missing:", name)
            continue
        _, s11, s21, info = r
        g = db(s21 / t21)
        c11, c21 = circuit(f, stub_f, parts, **kw)
        gc = db(c21)
        be, bc = band_stats(f, g), band_stats(f, gc)
        res[label] = dict(run=name, em=be, circuit=bc,
                          excess_db={k: round(be[k][0] - bc[k][0], 1) for k in be},      # EM's band max over the circuit's
                          s11_0p25_1p875_db=round(float(db(s11)[(f >= 0.25e9) & (f <= 1.875e9)].max()), 1),
                          wall_s=round(info.get("wall_s", 0)))
        curves[label] = (g, gc)
        print(label, json.dumps(res[label]))
    json.dump(res, open(os.path.join(ROOT, "build", "section_diag.json"), "w"), indent=1)
    plot_s21(f, curves)
    for label, name, kw in CASES:
        d = os.path.join(ROOT, "build", "em_dumps", name)
        if os.path.isdir(d):
            plot_fields(name, d, label)


def plot_s21(f, curves):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    n = len(curves)
    fig, axs = plt.subplots((n + 1) // 2, 2, figsize=(13, 3.3 * ((n + 1) // 2)), sharex=True, squeeze=False)
    for ax, (label, (g, gc)) in zip(axs.flat, curves.items()):
        ax.plot(f / 1e9, g, "k", lw=1.3, label="openEMS / thru")
        ax.plot(f / 1e9, gc, "C3", lw=1, label="circuit, the same case (EM's assumptions, C_NODE 0.25 pF)")
        ax.set_ylim(-120, 3)
        ax.set_xlim(3, 12)
        ax.grid(alpha=0.3)
        ax.set_title(label, fontsize=9)
        ax.set_ylabel("dB")
    axs.flat[0].legend(fontsize=7, loc="lower left")
    for ax in list(axs.flat)[n:]:
        ax.set_visible(False)
    for ax in axs[-1]:
        ax.set_xlabel("GHz")
    fig.suptitle("ECP5 5 Gb/s stub section: the diagnostic set, S21 over the thru", fontsize=11)
    fig.tight_layout()
    os.makedirs(IMG, exist_ok=True)
    p = os.path.join(IMG, "section_diag_s21.png")
    fig.savefig(p, dpi=110)
    plt.close(fig)
    print("wrote", p)


def plot_fields(name, d, label):
    import h5py
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    meta = json.load(open(os.path.join(d, "dumps.json")))
    files = {k: os.path.join(d, "E_%s.h5" % k) for k in ("mid7628", "above")}
    nf = len(meta["dump_ghz"])
    fig, axs = plt.subplots(2, nf, figsize=(3.6 * nf, 6.4), squeeze=False)
    for i, (plane, fn) in enumerate(files.items()):
        if not os.path.exists(fn):
            continue
        h = h5py.File(fn, "r")
        x, y = np.array(h["Mesh/x"]), np.array(h["Mesh/y"])
        for j in range(nf):
            ds = h["FieldData/FD/f%d" % j]
            e = np.array(ds)
            if e.dtype.names:                               # (real, imag) compound
                e = e["real"] + 1j * e["imag"]
            elif "f%d_imag" % j in h["FieldData/FD"]:
                e = e + 1j * np.array(h["FieldData/FD/f%d_imag" % j])
            mag = np.sqrt(np.sum(np.abs(e[:, :, :, 0]) ** 2, axis=0))
            ax = axs[i, j]
            im = ax.pcolormesh(x, y, 20 * np.log10(np.maximum(mag.T, 1e-12) / mag.max()), vmin=-50, vmax=0, cmap="magma",
                               shading="auto")
            ax.set_aspect("equal")
            ax.set_xlim(-3, 14)
            ax.set_ylim(-6, 11)
            ax.set_title("%s, %.2f GHz" % (plane, meta["dump_ghz"][j]), fontsize=8)
            ax.tick_params(labelsize=6)
        h.close()
    fig.colorbar(im, ax=axs, shrink=0.6, label="|E|, dB re its maximum in the plane")
    fig.suptitle("%s: |E| (x along the line from SW2's RFC pad, mm; y toward the stubs)" % label, fontsize=10)
    p = os.path.join(IMG, "section_diag_fields_%s.png" % name.replace("s12_ecp5_", "").replace("_s2d", ""))
    fig.savefig(p, dpi=100)
    plt.close(fig)
    print("wrote", p)


if __name__ == "__main__":
    main()
