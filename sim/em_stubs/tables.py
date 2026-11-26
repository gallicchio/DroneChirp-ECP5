#!/usr/bin/env python3
"""The README's pass-band and convergence tables, from out/*.npz.

    ~/.local/micromamba/envs/em/bin/python sim/em_stubs/tables.py
"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import analyse as A  # noqa: E402

FQ = (0.3e9, 1.0e9, 1.5e9, A.L1)
OFF = [0.0, A.PITCH, 2 * A.PITCH, 3 * A.PITCH]
SINGLES = ["single1", "single2", "single3", "single4"]


def passband(variant="_mask", fix="pitch2.0+fv"):
    A.VARIANT = variant
    em = A.EM("coarse", False)
    f = em.f
    rows = [("ideal: filters.py stubs, 1.19 mm", A.ideal(f)[0]),
            ("ideal: filters.py as designed, 2.0 mm", A.ideal(f, pitch_mm=2.0)[0]),
            ("EM uncoupled, 1.19 mm", em.uncoupled(SINGLES, OFF)[0]),
            ("EM as placed", em.norm("placed")[0])]
    try:
        rows.append(("EM, " + A.label(fix), em.norm(fix)[0]))
    except FileNotFoundError:
        pass
    print("| stubs alone, lossless | " + " | ".join("%.3f GHz" % (q / 1e9) for q in FQ) + " | shunt C at 0.3 GHz |")
    print("|---|" + "---|" * (len(FQ) + 1))
    for name, s21 in rows:
        z = 50.0 if name.startswith("ideal") else em.zr
        y = (2.0 / s21 - 2.0) / z
        k = int(np.argmin(abs(f - 0.3e9)))
        c = y[k].imag / (2 * np.pi * f[k]) * 1e12
        print("| %s | " % name + " | ".join("%.2f dB" % A.il_at(f, s21, q) for q in FQ) + " | %.2f pF |" % c)
    try:
        line = A.Line("coarse", False)
    except FileNotFoundError:
        return
    sel = f <= 8.0e9
    ff = f[sel]
    wf = [("filters.py as designed", A.whole_filter(ff, gap_mm=2.0))]
    for name, case in (("EM as placed", "placed"), ("EM, " + A.label(fix), fix)):
        try:
            wf.append((name, A.whole_filter(ff, A.cluster_abcd(case, "coarse", False, line)[sel])))
        except FileNotFoundError:
            pass                                       # no lossless port-2 run for this one
    print()
    print("| whole filter, lossless EM | worst 320-1450 MHz | worst 1450-1500 MHz | return loss 320-1480 MHz | L1 |")
    print("|---|---|---|---|---|")
    for name, (s21, s11) in wf:
        m = A.filter_masks(ff, s21, s11)
        print("| %s | %.2f dB | %.2f dB | %.1f dB | %.1f dB |" % (name, m["pass 320-1450 MHz"], m["pass 1450-1500 MHz"],
                                                              m["pass-band return loss"], m["L1 1575 MHz"]))


def convergence():
    A.VARIANT = ""
    print("| bare board, lossy | coarse | fine |")
    print("|---|---|---|")
    ems = {m: A.EM(m, True) for m in ("coarse", "fine")}
    zl = {m: "%.1f ohm, er_eff %.3f" % (np.interp(5.5e9, e.f, e.zr.real), np.interp(5.5e9, e.f, e.eeff)) for m, e in ems.items()}
    print("| line | %s | %s |" % (zl["coarse"], zl["fine"]))
    for c in ("single1", "single4", "placed"):
        cells = []
        for m, e in ems.items():
            try:
                t, _, info = e.norm(c)
                cells.append(", ".join("%.3f" % (a / 1e9) for a, b in A.notches(e.f, t)) + " GHz (%.2f M cells)" % (info["ncells"] / 1e6))
            except FileNotFoundError:
                cells.append("-")
        print("| %s notches | %s | %s |" % (c, cells[0], cells[1]))


if __name__ == "__main__":
    for what in sys.argv[1:] or ["passband", "convergence"]:
        try:
            {"passband": passband, "convergence": convergence}[what]()
        except FileNotFoundError as e:
            print("(%s: %s missing)" % (what, os.path.basename(str(e).split("'")[-2] if "'" in str(e) else str(e))))
        print()
