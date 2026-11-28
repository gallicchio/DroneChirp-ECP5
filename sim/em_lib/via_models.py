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
    e8_A2B[_ap|_ap8]   JLC08161H-7628 (P31, the ECP5 board; S4): A, B in f, b, in2, in5 (e8_f2in2, e8_f2in5, e8_f2b,
                 e8_in2in5); lines 0.29/0.25 CPWG on F/B, 0.17 mm on In2/In5 (the fill 0.25 off); In4 the supplies'
                 plane (its own net: the GND via passes it in a 0.325 mm clearance); one GND via at 0.95 mm (the via-join
                 rule's buildable distance).  Antipads: as built, every plane 0.2 mm off the hole (0.325) or off the pad
                 (0.425) where the via has one; _ap the rule's floor, 0.6 mm on every layer the via passes without a
                 line (0.7 on In4); _ap8 0.8 (0.9 on In4).  _g6 / _g8: gen/antipads.py's rule as Layout agent 10
                 laid it on eight layers: holes only on the stub layers (outside the joined span), 0.6 / 0.8 mm, and
                 0.7 / 0.9 on In6 (B's reference plane takes the "_IN4" radii); the passed layers keep 0.325.  A
                 trailing "i4g" (e8_f2in2_g8i4g): In4 a GND fill at the via instead of a supply pour.  _aNN: every
                 layer the via passes without joining at NN/100 mm (In6 0.1 more), _sNN the stub layers only.
                 _r8: gen/antipads.rule8 on eight layers (F-In2 and B-In5 every unjoined layer 0.8, the far reference
                 plane 0.9; F-In5, B-In2 0.6; In2-In5 0.6 with In4 0.7; F-B none)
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


E8 = "JLC08161H-7628"
E8_LAYERS = ("F.Cu", "In1.Cu", "In2.Cu", "In3.Cu", "In4.Cu", "In5.Cu", "In6.Cu", "B.Cu")
E8_LINE = {"F.Cu": (0.29, 0.25), "B.Cu": (0.29, 0.25), "In2.Cu": (0.17, 0.25), "In5.Cu": (0.17, 0.25)}
E8_SUPPLY = "In4.Cu"
E8_GND_VIA = 0.95
E8_AP = {"": (None, None), "ap": (0.6, 0.7), "ap8": (0.8, 0.9)}       # (every unjoined layer, the supply plane)


def e8_parse(case):
    import re
    m = re.match(r"^e8_(f|b|in\d)2?(f|b|in\d)(?:_(ap8|ap|g6|g8|r8|[as]\d\d))?(i4g)?$", case)
    if not m:
        raise ValueError("via_models: no eight-layer case %s" % case)
    lay = lambda t: {"f": "F.Cu", "b": "B.Cu"}.get(t, "In%s.Cu" % t[2:])
    return lay(m.group(1)), lay(m.group(2)), m.group(3) or ""


def e8_antipads(case):
    """Each layer's clearance radius round the signal via (mm)."""
    a, b, ap = e8_parse(case)
    out = {}
    if ap == "r8":                  # gen/antipads.rule8 (Layout agent 10, 16:25; the coordinator's rule from these runs)
        ends = {a, b}
        big = ends in ({"F.Cu", "In2.Cu"}, {"B.Cu", "In5.Cu"})       # F-In2 and its mirror B-In5: 0.8
        r = 0.8 if big else (0.0 if ends == {"F.Cu", "B.Cu"} else 0.6)
        for l in E8_LAYERS:
            if l in ends:
                out[l] = 0.425
            elif r == 0.0:
                out[l] = 0.425 if l in ("F.Cu", "B.Cu") else 0.325
            elif big and l == ("In6.Cu" if "F.Cu" in ends else "In1.Cu"):
                out[l] = 0.9                                          # the far side's reference plane
            elif ends == {"In2.Cu", "In5.Cu"} and l == "In4.Cu":
                out[l] = 0.7
            else:
                out[l] = r
        return out
    nn = len(ap) == 3 and ap[0] in "as" and ap[1:].isdigit()        # _aNN / _sNN
    if ap in ("g6", "g8") or nn:                            # gen/antipads.py on eight layers (branch span rule)
        if nn:                         # _aNN: every layer the via passes without joining at NN/100 mm (In6 +0.1);
            r = int(ap[1:]) / 100.0    # _sNN: the stub layers only, the same radii
            r6 = r + 0.1
        else:
            r, r6 = (0.6, 0.7) if ap == "g6" else (0.8, 0.9)
        ia, ib = sorted((E8_LAYERS.index(a), E8_LAYERS.index(b)))
        for i, l in enumerate(E8_LAYERS):
            stub = i < ia or i > ib or (nn and ap[0] == "a" and l not in (a, b) and l not in ("F.Cu", "B.Cu"))
            if l in (a, b):
                out[l] = 0.425
            elif stub:
                out[l] = r6 if l == "In6.Cu" else r
            else:
                out[l] = 0.425 if l in ("F.Cu", "B.Cu") else 0.325
        return out
    r_un, r_sup = E8_AP[ap]
    for l in E8_LAYERS:
        joined = l in (a, b)
        if joined:
            out[l] = 0.425                                  # the pad and 0.2 mm (the line leaves through its gap)
        elif l in ("F.Cu", "B.Cu"):                         # an end pad, no line: the stub's end
            out[l] = r_un if r_un else 0.425
        elif l == E8_SUPPLY:
            out[l] = r_sup if r_sup else 0.325
        else:
            out[l] = r_un if r_un else 0.325
    return out


def synth8(case):
    a, b, ap = e8_parse(case)
    S = SynthBoard(cu=E8_LAYERS)
    rect = (-L_IN, -HW, L_OUT, HW)
    full = box(rect[0] - 4, rect[1] - 4, rect[2] + 4, rect[3] + 4)
    S.track(a, "SIG", (-L_IN - 5, 0), (0, 0), E8_LINE[a][0])
    S.track(b, "SIG", (0, 0), (L_OUT + 5, 0), E8_LINE[b][0])
    S.via((0, 0), "SIG")
    segs = {a: LineString([(-L_IN - 5, 0), (0, 0)]), b: LineString([(0, 0), (L_OUT + 5, 0)])}
    gv = (0.0, E8_GND_VIA)
    S.via(gv, "GND")
    aps = e8_antipads(case)
    for l in E8_LAYERS:
        g = full
        if l in segs:
            w, gap = E8_LINE[l]
            g = g.difference(segs[l].buffer(w / 2 + gap, cap_style=2))
        g = g.difference(Point(0, 0).buffer(aps[l], 32))
        net = "GND"
        if l == E8_SUPPLY and not case.endswith("i4g"):    # the supplies' plane: its own net, clear of the GND via
            net = "PWR"
            g = g.difference(Point(*gv).buffer(0.325, 32))
        S.fill(l, net, g)
    return S, rect, b


def model(case, **kw):
    if case.startswith("e8_"):
        em3d.set_stack(E8)
        S, rect, out_layer = synth8(case)
        M = em3d.Model(S, rect, focus=[(-0.9, -1.25, 0.9, 1.25)], air=0.5, **kw)
        M.line_port(1, "SIG", "x0")
        M.line_port(2, "SIG", "x1")
        return M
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
