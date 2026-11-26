#!/usr/bin/env python3
"""via_models.py - the boards' via transitions in openEMS (em3d on a synthetic board), DC-12 GHz.

Shared by both boards (sim/em_lib; docs/SIMULATION_PLAN.md section 1.2).  The geometry is the boards' (measured off
the copper with board_geom, em_lib/README.md section 2.3): a 0.45/0.25 mm through via (F.Cu to B.Cu); the antipads
round it 0.425 mm (F.Cu, In2, B.Cu: the pad and 0.2 mm), 0.325 mm (In1, In3), 0.625 mm (In4); the lines 0.29 mm CPWG
(0.25 mm gaps) on F.Cu and 0.22 mm on In2 (In2's fill 0.2 mm off, In1 above, In3's fill below).

    cases  f2in2         F.Cu CPWG -> via -> In2 stripline, the ground via 0.85 mm beside it (the GNSS crossings)
           f2in2_nognd   the same without the ground via (the pod's 3.75 GHz clock legs, CLK_Q0P/Q2P)
           f2in2_2gnd    two ground vias, at +-0.85 mm
           f2in2_ap      f2in2 with 0.6-0.7 mm antipads round the stub below In2 (In3, In4, B.Cu; S1b)
           f2in2_ap8     the same at 0.8-0.9 mm
           b2in2         B.Cu CPWG -> via -> In2, the stub up past In1 to F.Cu (0.66 mm), ground via at 0.85 mm
           b2in2_ap      b2in2 with 0.6 mm antipads round the stub on In1 and F.Cu; b2in2_ap8 at 0.8 mm
           q2, q2_ap, q2_ap1   the ECP5's Q2 vias: F escape -> In2 line, a B.Cu branch to a 100 ohm pull-down; In3/In4
                         antipads 0.6/0.7 (q2_ap), and In1 0.6 too (q2_ap1); q2_abut_ap1: the pull-down's pad
                         against the via's ring (no branch), with q2_ap1's antipads
           f2b           F.Cu CPWG -> via -> B.Cu CPWG (over In4), one ground via at 0.85 mm
           thru_f, thru_in2   straight lines of the same length (the reference for de-embedding)
    EM_SCRATCH=/tmp/em python via_models.py run CASE [CASE ...]     # both ports driven, about 10 min a run
    python via_models.py fit                                       # the Touchstone files and the compact models
"""
import json
import os
import sys

import numpy as np
from shapely.geometry import box, Point, LineString

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from board_geom import SynthBoard  # noqa: E402
import em3d  # noqa: E402

L_IN, L_OUT = 3.0, 3.0           # mm of line each side of the via
AP = {"F.Cu": 0.425, "In1.Cu": 0.325, "In2.Cu": 0.427, "In3.Cu": 0.325, "In4.Cu": 0.625, "B.Cu": 0.425}
# S1b: the antipads tried round each via's stub (beyond its exit layer); radii in mm
AP_VAR = {"f2in2_ap": {"In3.Cu": 0.6, "In4.Cu": 0.7, "B.Cu": 0.6},
          "f2in2_ap8": {"In3.Cu": 0.8, "In4.Cu": 0.9, "B.Cu": 0.8},
          "b2in2_ap": {"In1.Cu": 0.6, "F.Cu": 0.6},
          "b2in2_ap8": {"In1.Cu": 0.8, "F.Cu": 0.8},
          "q2_ap": {"In3.Cu": 0.6, "In4.Cu": 0.7},
          "q2_ap1": {"In1.Cu": 0.6, "In3.Cu": 0.6, "In4.Cu": 0.7},
          "q2_abut_ap1": {"In1.Cu": 0.6, "In3.Cu": 0.6, "In4.Cu": 0.7},
          # KiCad 10 joins a GND via to a fill only if its centre is outside the no-fill hole (layout agent 6): ap8's GND
          # via at 0.85 mm sat inside In4's 0.9 mm hole.  The two buildable forms:
          "f2in2_ap8g95": {"In3.Cu": 0.8, "In4.Cu": 0.9, "B.Cu": 0.8},      # (i) the GND via at 0.95 mm
          "f2in2_ap8cut": {"In3.Cu": 0.8, "In4.Cu": 0.9, "B.Cu": 0.8}}      # (ii) In4's hole cut back to 0.8 at the GND via
# q2 (S1b, for the ECP5's U103 Q2/Q2_N vias): F.Cu escape (0.20 mm) -> via -> In2 line (0.22 mm), and on B.Cu a
# branch (0.55 mm of 0.15 mm track) to an 0402 100 ohm pull-down to GND (R113/R114), its ground pad on a ground via;
# In1, In3 and In4 unjoined (no pads), a ground via 0.85 mm off on the far side from the branch
Q2_BRANCH = 0.55
HW = 2.0


def synth(case):
    S = SynthBoard()
    out_layer = "B.Cu" if case.startswith("f2b") else "In2.Cu"
    in_layer = "B.Cu" if case.startswith("b2") else "F.Cu"          # b2in2: B.Cu CPWG -> In2, the stub up to F
    q2 = case.startswith("q2")
    thru = case.startswith("thru")
    if case == "thru_in2":
        out_layer = "In2.Cu"
    rect = (-L_IN, -HW, L_OUT, HW)
    full = box(rect[0] - 4, rect[1] - 4, rect[2] + 4, rect[3] + 4)       # the fills run on into the PML
    wl = {"F.Cu": 0.20 if q2 else 0.29, "B.Cu": 0.29, "In2.Cu": 0.22}
    gap = {"F.Cu": 0.20 if q2 else 0.25, "B.Cu": 0.25, "In2.Cu": 0.20}
    if thru:
        lay = "F.Cu" if case == "thru_f" else "In2.Cu"
        S.track(lay, "SIG", (-L_IN - 5, 0), (L_OUT + 5, 0), wl[lay])
        segs = {lay: [LineString([(-L_IN - 5, 0), (L_OUT + 5, 0)])]}
    else:
        S.track(in_layer, "SIG", (-L_IN - 5, 0), (0, 0), wl[in_layer])
        S.track(out_layer, "SIG", (0, 0), (L_OUT + 5, 0), wl[out_layer])
        S.via((0, 0), "SIG")
        segs = {in_layer: [LineString([(-L_IN - 5, 0), (0, 0)])], out_layer: [LineString([(0, 0), (L_OUT + 5, 0)])]}
    gv = []
    if case in ("f2in2", "f2b") or case in AP_VAR or case in ("b2in2", "q2"):
        gv = [(0.0, 0.85)]
    elif case == "f2in2_2gnd":
        gv = [(0.0, 0.85), (0.0, -0.85)]
    if case == "f2in2_ap8g95":
        gv = [(0.0, 0.95)]
    if q2:
        gv = [(0.0, -0.85)]
        pw, ph = 0.54, 0.64                                         # an 0402 pad, the part along y
        qb = 0.225 if "_abut" in case else Q2_BRANCH                 # _abut: the pad against the via's ring
        y_sig, y_gnd = qb + pw / 2, qb + pw / 2 + 1.02
        S.track("B.Cu", "SIG", (0, 0), (0, qb), 0.15)
        S.pad("RT", "2", "SIG", ["B.Cu"], box(-ph / 2, y_sig - pw / 2, ph / 2, y_sig + pw / 2), (0.0, y_sig))
        S.pad("RT", "1", "GND", ["B.Cu"], box(-ph / 2, y_gnd - pw / 2, ph / 2, y_gnd + pw / 2), (0.0, y_gnd))
        gv.append((0.0, y_gnd + 0.6))
        segs["B.Cu"] = [LineString([(0, 0), (0, y_sig)])]
    for xy in gv:
        S.via(xy, "GND")
    for l in ("F.Cu", "In1.Cu", "In2.Cu", "In3.Cu", "In4.Cu", "B.Cu"):
        g = full
        for sg in segs.get(l, []):
            if q2 and l == "B.Cu":                                  # the branch and its pad, 0.2 mm clear
                qb = 0.225 if "_abut" in case else Q2_BRANCH
                g = g.difference(sg.buffer(0.075 + 0.2)).difference(box(-0.32 - 0.2, qb - 0.2, 0.32 + 0.2,
                                                                         qb + 0.54 + 0.2))
                continue
            g = g.difference(sg.buffer(wl[l] / 2 + gap[l], cap_style=2))
        if not thru:
            hole = Point(0, 0).buffer(AP_VAR.get(case, {}).get(l, AP[l]), 32)
            if case == "f2in2_ap8cut" and l == "In4.Cu":
                hole = hole.difference(box(-1.0, 0.8, 1.0, 1.2))       # flat at 0.8 mm toward the GND via (0, 0.85)
            g = g.difference(hole)
        S.fill(l, "GND", g)
    return S, rect, out_layer


def model(case, **kw):
    S, rect, out_layer = synth(case)
    lay = {"thru_f": "F.Cu", "thru_in2": "In2.Cu"}.get(case, None)
    M = em3d.Model(S, rect, focus=[(-0.9, -1.2, 0.9, 2.4 if case.startswith("q2") else 1.2)], air=0.5, **kw)
    M.line_port(1, "SIG", "x0")
    M.line_port(2, "SIG", "x1")
    if case.startswith("q2"):
        M.part("RT", "R", 100.0)
    return M


def run(cases, threads=None):
    for c in cases:
        M = model(c)
        for ex in (1, 2):
            if not os.path.exists(os.path.join(em3d.OUT, "via_%s_p%d.npz" % (c, ex))):
                M.run("via_" + c, ex, threads=threads)


if __name__ == "__main__":
    if sys.argv[1] == "run":
        run(sys.argv[2:])
    elif sys.argv[1] == "dry":
        for c in sys.argv[2:]:
            model(c).run("via_" + c, 1, dry=True)
