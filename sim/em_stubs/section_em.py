#!/usr/bin/env python3
"""The stub section behind SW2 as built (sim/FILTER_BANK.md section 8): SW2 RFC -> LS1 -> TL 4.4 GHz -> LS2 -> TL 5.1
-> LS3 -> TL 5.9 -> LS4 -> TL 7.2 -> LS5, channel A (U207, L292-L296, TL201-TL204), in openEMS.

The copper is read from a copy of hardware/DroneChirp-TXR.kicad_pcb (the router rewrites the original; pass --board),
in local coordinates: x along the line from SW2's RFC pad centre (board y - 100.748), y across it toward the stubs
(board x - 39.0).  What is modelled, on top of stubs_em.py's stack (In1 as the z-min PEC, 0.2104 mm 7628, 35 um PEC
copper, LPI mask er 3.8 filling the clearances and 15 um over everything):

* the line 0.29 mm wide, broken under each inductor; the inductors' pads 0.59 x 0.64 mm on 0.97 mm centres; the stubs
  0.29 mm wide from the line's edge, their lengths from the footprints' polygons; the 0.075 mm slots between each
  stub root and the pads beside it are left open, as drawn;
* the pour: everything out to the board edge (25.3 mm, a PMC wall at the edge itself) less 0.25 mm round the copper:
  +-0.395 mm round the bare line, +-0.57 mm along the inductor pads, 0.25 mm round the stubs (the fill's rounded
  corners, and its 0.44-0.48 mm dips between pads on the outer side, are left square at 0.57);
* the top open (MUR, 2.75 mm above the copper), the board edge a PMC wall, PMLs elsewhere;
* every ground via of the board in the window, as one-cell posts (the finger vias, the row by the switch, the few
  round the tap); the switch itself is replaced by a fenced 50 ohm lead-in, its port plane taken to the RFC pad;
* each inductor as one lumped element across its pads' 0.38 mm gap: L in parallel with the C that puts its
  self-resonance at Murata's minimum SRF, lossless.  (openEMS's series R-L element went unstable here, and a test of
  it held its energy and grew; the parallel L-C is stable, its ports' signals decay to -67 dB.  The winding's loss is
  put back by the circuit model, section_analyse.py.)

    ~/.local/micromamba/envs/em/bin/python sim/em_stubs/section_em.py built [--board copy.kicad_pcb] [--excite 2]
        [--tand 0] [--er 4.2] cases: built, thru, single1..4 (one stub, all five inductors), plainsingle1..4 (one stub
        off a plain line, no inductors or pads: the junction the earlier study had), built+nofv (no finger vias),
        built+fv085 (each finger's first via at 0.85 mm from the line's centre, not 0.995), built+L4=5.14 (a stub's
        length, mm from the line's edge),
        built+fence (a fence along the outer side), built+stitch (the fence and a 2.4 mm via grid over the pour),
        built+nopads (S2d: no inductor pads or pad clearance, each lumped L across its 0.38 mm gap in the bare line),
        built+septum (S2h, D7: a GND via row across the line at each series inductor's centre, both sides, from
        0.80 mm off the line's centre out to 2.75 mm: a septum between the inductor's two line ends);
        IND_IDEAL = True (section_12g --ideal-l) puts each inductor in as L alone, without its self-resonance C

Each run writes sim/em_stubs/out/sec_<case>_<er>_<loss|lossless>[_p2].npz (port voltages and currents, as
stubs_em.py's).
"""
import argparse
import json
import math
import os
import re
import shutil
import sys
import tempfile
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "sim"))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import stubs_em as SE  # noqa: E402

H, T, W, GAP = SE.H, SE.T, SE.W, SE.GAP
EPS0 = SE.EPS0
OUT = SE.OUT
UNIT = 1e-3
NPML = 8
OX, OY = 100.748, 39.0                 # board coordinates of the origin: SW2 (U207) pin 3's pad centre, the line
PAD_L, PAD_W = 0.59, 0.64              # the inductors' pads (L_0402_1005Metric: along the line, across)
PAD_PITCH = 0.97
GAP_PAD = 0.57                         # the pour's edge along the inductor pads: 0.32 + 0.25
Y_EDGE, Y_POUR_LO = -14.0, -13.7       # the board edge (x = 25.0) and the pour's edge (x = 25.3)
Y_HI = 11.5                            # the pour runs past here into the PML (board x 50.5)
X_LO, X_HI = -5.0, 15.7                # the domain along the line; ports' planes 4.0 mm in from each end
XP = 4.0
Z_LID = 3.0                            # the top of the domain, 2.75 mm above the copper
TOP = os.environ.get("EM_SEC_TOP", "MUR")   # open (MUR).  A PEC lid here made the air a parallel-plate guide that
                                       # carried the stubs' and pads' radiation round the section: a floor at -55 dB
                                       # from 5 GHz rising to -15 dB at 9 GHz, which the bare board does not have
FENCE_Y = W / 2 + GAP + 0.45           # 0.845: the lead-in's and lead-out's fence
SEPTUM_Y = (0.80, 1.45, 2.10, 2.75)    # S2h, D7: the septum's vias off the line's centre (built+septum)
FENCE_SEC = 1.0                        # the optional fence along the section: 0.43 mm out from the pads' clearance
R_FINE, R_MID, R_FAR, NZ = 0.04, 0.2, 0.4, 4
# (agent 23f, 2026-12-16; row 5, channel B) the channel read: its parts' reference prefixes and the side its stubs
# point.  section_12g --board podB sets "L39", "TL30" and MIRROR: channel B (U307, L392-L396, TL301-TL304) is channel A
# mirrored across the board's centre line, so its across coordinate is the line's board x less board x (y toward its
# stubs, the board edge at -14 as A's); along the line nothing changes.  The defaults read channel A as before.
L_PRE, TL_PRE = "L29", "TL20"
MIRROR = False


# --------------------------------------------------------------------------------------------- the board, read once
def read_board(path):
    from sexp import kids, kid, val
    import board_frame                    # tools/board_frame.py (2026-12-01): read in the design frame, where OX, OY are
    t = board_frame.parse(path)[0]
    pads, vias = {}, []
    for fp in kids(t, "footprint"):
        ref = next((val(p, 2) for p in kids(fp, "property") if val(p, 1) == "Reference"), None)
        if not ref or not (re.fullmatch(L_PRE + r"[2-6]", ref) or re.fullmatch(TL_PRE + r"[1-4]", ref)):
            continue
        at = kid(fp, "at")
        fx, fy = float(val(at, 1)), float(val(at, 2))
        fr = math.radians(float(val(at, 3)) if len(at) > 3 else 0.0)
        rot = lambda x, y: (fx + x * math.cos(fr) + y * math.sin(fr), fy - x * math.sin(fr) + y * math.cos(fr))
        for pd in kids(fp, "pad"):
            pa = kid(pd, "at")
            gx, gy = rot(float(val(pa, 1)), float(val(pa, 2)))
            prim = kid(pd, "primitives")
            poly = None
            if prim:
                gp = kids(prim, "gr_poly")[0]
                poly = [rot(float(val(q, 1)), float(val(q, 2))) for q in kids(kid(gp, "pts"), "xy")]
            pads[(ref, val(pd, 1))] = dict(x=gx, y=gy, poly=poly, fp=val(fp, 1))
    for v in kids(t, "via"):
        a = kid(v, "at")
        n = kid(v, "net")
        vias.append((float(val(a, 1)), float(val(a, 2)), val(n, len(n) - 1)))
    inds = []
    for k in range(5):
        ref = L_PRE + "%d" % (2 + k)
        p1, p2 = pads[(ref, "1")], pads[(ref, "2")]
        c = (p1["y"] + p2["y"]) / 2 - OX
        assert abs(p1["x"] - OY) < 1e-3 and abs(abs(p2["y"] - p1["y"]) - PAD_PITCH) < 1e-3, ref
        inds.append(dict(ref=ref, x=c))
    stubs = []
    for k in range(4):
        ref = TL_PRE + "%d" % (1 + k)
        p = pads[(ref, "1")]
        xs = [q[0] for q in p["poly"]]
        ys = [q[1] for q in p["poly"]]
        if MIRROR:
            stubs.append(dict(ref=ref, x=(min(ys) + max(ys)) / 2 - OX, w=max(ys) - min(ys), y0=OY - max(xs), y1=OY - min(xs),
                              fp=p["fp"]))
        else:
            stubs.append(dict(ref=ref, x=(min(ys) + max(ys)) / 2 - OX, w=max(ys) - min(ys), y0=min(xs) - OY, y1=max(xs) - OY,
                              fp=p["fp"]))
    if MIRROR:
        gv = [(y - OX, OY - x) for x, y, n in vias if n == "GND" and -1.0 < y - OX < 13.5 and Y_EDGE < OY - x < Y_HI]
    else:
        gv = [(y - OX, x - OY) for x, y, n in vias if n == "GND" and -1.0 < y - OX < 13.5 and Y_EDGE < x - OY < Y_HI]
    gv = [(x, y) for x, y in gv if not (x < -0.05 and -2.0 < y < 2.0)]          # the switch's own (exposed pad, pins)
    return dict(inductors=inds, stubs=stubs, vias=gv)


# ----------------------------------------------------------------------------------------------- the inductors
# Murata LQW15AN, 8ZD series data sheet: L and SRF (min); the EM uses L and the C that puts the SRF there, lossless
# (the R, from Q at 1.875 GHz in filters_bank.py's tables, is for the circuit model only).
IND = {"L292": (1.3e-9, 18.0e9, 42.0), "L293": (2.2e-9, 15.5e9, 54.0), "L294": (2.2e-9, 15.5e9, 54.0),
       "L295": (2.2e-9, 15.5e9, 54.0), "L296": (1.3e-9, 18.0e9, 42.0)}
F_R = 1.875e9
IND_IDEAL = False                      # S2d: True puts each inductor in as L alone (no SRF C): section_12g --ideal-l


def ind_model(ref):
    l, srf, q = IND[ref]
    return dict(L=l, R=2 * math.pi * F_R * l / q, C=1.0 / ((2 * math.pi * srf) ** 2 * l))


# ------------------------------------------------------------------------------------------------------- geometry
def layout(B, case):
    """Rectangles (x0, x1, y0, y1): metal, voids (clearances), and via positions, for a case."""
    base, *mods = case.split("+")
    inds = B["inductors"]
    stubs = list(B["stubs"])
    if base == "thru":
        inds, stubs = [], []
    if base == "nostubs":                               # the inductors and their pads only
        stubs = []
    if base.startswith("plain"):                        # no inductors, no pads: the stubs off a plain line (the old junction)
        inds = []
        base = base[5:]
    if base.startswith("single"):
        stubs = [stubs[int(base[6:]) - 1]]
    for m in mods:                                      # L4=5.14: TL204's length in mm (from the line's edge)
        if re.fullmatch(r"L[1-4]=[\d.]+", m):
            k, v = int(m[1]) - 1, float(m.split("=")[1])
            stubs = [dict(st, y1=st["y0"] + v) if st["ref"] == TL_PRE + "%d" % (k + 1) else st for st in stubs]
    metal, voids = [], []
    cuts = [(d["x"] - PAD_PITCH / 2 + PAD_L / 2, d["x"] + PAD_PITCH / 2 - PAD_L / 2) for d in inds]   # the gaps
    xs = [X_LO] + [v for c in cuts for v in c] + [X_HI]
    for a, b in zip(xs[0::2], xs[1::2]):
        metal.append((a, b, -W / 2, W / 2))
    voids.append((X_LO, X_HI, -W / 2 - GAP, W / 2 + GAP))
    nopads = "nopads" in mods                           # S2d: no inductor pads or pad clearance; each lumped L across a
    if inds and not nopads:                             # 0.38 mm gap in the bare 0.29 mm line, the pour at its 0.25 mm
        for d in inds:
            for s in (-1, 1):
                xc = d["x"] + s * PAD_PITCH / 2
                metal.append((xc - PAD_L / 2, xc + PAD_L / 2, -PAD_W / 2, PAD_W / 2))
        x0 = inds[0]["x"] - PAD_PITCH / 2 - PAD_L / 2
        x1 = inds[-1]["x"] + PAD_PITCH / 2 + PAD_L / 2
        voids.append((x0 - GAP, x1 + GAP, -GAP_PAD, GAP_PAD))
    for s in stubs:
        metal.append((s["x"] - s["w"] / 2, s["x"] + s["w"] / 2, s["y0"], s["y1"]))
        voids.append((s["x"] - s["w"] / 2 - GAP, s["x"] + s["w"] / 2 + GAP, 0.0, s["y1"] + GAP))
    vias = list(B["vias"])
    if "fv085" in mods:                                 # each finger's first via at 0.85 mm from the line's centre, as
        vias = [(x, 0.85) if (abs(y - 0.995) < 0.02 and any(abs(x - d["x"]) < 0.05 for d in inds)) else (x, y)
                for x, y in vias]                       # gen/routes.stub_finger_vias meant (it steps from the line's edge)
    if "nofv" in mods:                                  # drop the finger vias (on the inductors' centre lines, inward)
        vias = [(x, y) for x, y in vias if not (y > 0.6 and any(abs(x - d["x"]) < 0.05 for d in inds))]
    lead = [v for v in np.arange(X_LO + NPML * 0.3 + 0.3, X_HI - NPML * 0.3 - 0.2, 1.2)]
    sec = (inds[0]["x"] - 1.6, inds[-1]["x"] + 1.6) if inds else (-0.6, 12.2)
    for x in lead:
        if x < sec[0] or x > sec[1] or "fence" in mods or "stitch" in mods or base == "thru":
            fy = FENCE_Y if (x < sec[0] or x > sec[1] or not inds) else FENCE_SEC     # clear of the pads' 0.57 mm
            for y in (-fy, fy):
                if all(SE.dist_to_rect(x, y, v) >= 0.40 for v in voids) and \
                        all(abs(x - a) > 0.35 or abs(y - b) > 0.35 for a, b in vias):
                    vias.append((x, y))
    if "stitch" in mods:                                # a 2.4 mm grid of vias over all the pour in the window
        for x in np.arange(-0.3, 12.6, 2.4):
            for y in np.arange(-13.2, 11.1, 2.4):
                if all(SE.dist_to_rect(x, y, v) >= 0.40 for v in voids) and \
                        all(abs(x - a) > 0.5 or abs(y - b) > 0.5 for a, b in vias):
                    vias.append((x, y))
    if "septum" in mods:                                # S2h, D7 (PATH_MODEL 11.13.11): a via row across the line at
        for d in inds:                                  # each inductor's centre, both sides, 0.65 mm pitch, the first
            for y in SEPTUM_Y:                          # 0.23 mm from the pads' clearance (the 0.2 mm rule below)
                for s in (-1, 1):
                    if all(abs(d["x"] - a) > 0.35 or abs(s * y - b) > 0.35 for a, b in vias):
                        vias.append((d["x"], s * y))
    vias = [(x, y) for x, y in vias if all(SE.dist_to_rect(x, y, v) > 0.2 for v in voids)]
    return dict(metal=metal, voids=voids, vias=vias, inds=inds, stubs=stubs, cuts=cuts, el_w=W if nopads else PAD_W)


def build(CSX, FDTD, G, tand, er, excite):
    rf, rm, rr = R_FINE, R_MID, R_FAR
    mesh = CSX.GetGrid()
    mesh.SetDeltaUnit(UNIT)
    px, py = [], []

    def edge_x(e, side):
        px.append(SE.third(e, side, rf))

    def edge_y(e, side):
        py.append(SE.third(e, side, rf))
    # x: every metal edge across the line (pads, cuts, roots) and every clearance edge, third rule
    for x0, x1, y0, y1 in G["metal"]:
        if x1 - x0 < 5:                                 # pads and stubs (the line's pieces end at the cuts)
            edge_x(x0, +1)
            edge_x(x1, -1)
    for a, b in G["cuts"]:
        edge_x(a, -1)
        edge_x(b, +1)
    for x0, x1, y0, y1 in G["voids"]:
        if x1 - x0 < 20:
            edge_x(x0, -1)
            edge_x(x1, +1)
    xs = sorted(set(np.round(sum(px, []), 6)))
    xs = SE.smooth(xs, rf) if xs else []
    if xs:
        lo, hi = min(xs) - 0.6, max(xs) + 0.6
    else:
        lo = hi = 5.0
    base = [v for v in np.arange(X_LO, X_HI + 1e-9, 0.3) if v < lo or v > hi]
    xl = SE.clean(SE.smooth(sorted(set(np.round(base + xs, 6))), rr), px)
    # y: the line, the pads, the clearances, the stubs' tips
    for e in (W / 2, PAD_W / 2):
        edge_y(e, -1)
        edge_y(-e, +1)
    for e in (W / 2 + GAP, GAP_PAD):
        edge_y(e, +1)
        edge_y(-e, -1)
    ys = SE.smooth(sorted(set(np.round(sum(py, []) + [0.0, FENCE_Y, -FENCE_Y], 6))), rf)
    tips = []
    for s in G["stubs"]:
        py.append(SE.third(s["y1"], -1, rf))
        py.append(SE.third(s["y1"] + GAP, +1, rf))
        tips += SE.smooth(py[-2] + py[-1], rf)
    pml = [Y_HI + 0.6 + k * 0.3 for k in range(NPML + 1)]
    yl = SE.smooth(sorted(set(np.round(ys + tips + [-2.0, Y_HI] + pml, 6))), rm)        # near: 0.15 mm along the stubs
    yl = SE.clean(SE.smooth(sorted(set(np.round(yl + [Y_EDGE, Y_POUR_LO], 6))), rr), py)  # out to the board edge
    zl = SE.smooth(list(np.linspace(0, H, NZ + 1)) + [H + T, H + T + SE.MASK_T, Z_LID], 0.6, ratio=1.6)
    mesh.SetLines("x", xl)
    mesh.SetLines("y", yl)
    mesh.SetLines("z", zl)
    yd = (min(yl), max(yl))

    kappa = 2 * np.pi * SE.F_KAPPA * EPS0 * er * tand
    fr4 = CSX.AddMaterial("prepreg", epsilon=er, kappa=kappa) if tand > 0 else CSX.AddMaterial("prepreg", epsilon=er)
    fr4.AddBox([X_LO, yd[0], 0], [X_HI, yd[1], H], priority=1)
    km = 2 * np.pi * SE.F_KAPPA * EPS0 * SE.MASK_ER * tand
    sm = CSX.AddMaterial("mask", epsilon=SE.MASK_ER, kappa=km) if tand > 0 else CSX.AddMaterial("mask", epsilon=SE.MASK_ER)
    pec = CSX.AddMetal("PEC")
    pec.AddBox([X_LO, Y_POUR_LO, H], [X_HI, Y_HI, H + T], priority=10)               # the pour
    for x0, x1, y0, y1 in G["voids"]:
        sm.AddBox([x0, y0, H], [x1, y1, H + T], priority=21)
    sm.AddBox([X_LO, Y_POUR_LO, H + T], [X_HI, Y_HI, H + T + SE.MASK_T], priority=21)
    for x0, x1, y0, y1 in G["metal"]:
        pec.AddBox([x0, y0, H], [x1, y1, H + T], priority=30)
    xa, ya = np.array(xl), np.array(yl)
    nv = 0
    for x, y in G["vias"]:
        if X_LO + NPML * 0.3 < x < X_HI - NPML * 0.3:
            pec.AddBox([float(xa[np.argmin(abs(xa - x))]), float(ya[np.argmin(abs(ya - y))]), 0],
                       [float(xa[np.argmin(abs(xa - x))]), float(ya[np.argmin(abs(ya - y))]), H], priority=40)
            nv += 1
    # the inductors: L in parallel with the self-resonance C, across the pads' gap, the full pad width
    ew = G.get("el_w", PAD_W)
    for d, (a, b) in zip(G["inds"], G["cuts"]):
        m = ind_model(d["ref"])
        if IND_IDEAL:                                   # S2d: L alone, no self-resonance C
            e = CSX.AddLumpedElement("L_" + d["ref"], ny=0, caps=True, L=m["L"], LEtype=0)
        else:
            e = CSX.AddLumpedElement("L_" + d["ref"], ny=0, caps=True, L=m["L"], C=m["C"], LEtype=0)
        e.AddBox([a, -ew / 2, H], [b, ew / 2, H + T], priority=35)
    p1 = FDTD.AddMSLPort(1, pec, [X_LO, -W / 2, H], [X_LO + XP, W / 2, 0.0], "x", "z", excite=-1 if excite == 1 else 0,
                         FeedShift=10 * 0.3, MeasPlaneShift=XP, priority=50)
    p2 = FDTD.AddMSLPort(2, pec, [X_HI, -W / 2, H], [X_HI - XP, W / 2, 0.0], "x", "z", excite=-1 if excite == 2 else 0,
                         FeedShift=10 * 0.3, MeasPlaneShift=XP, priority=50)
    for p in (p1, p2):
        for prop in p.port_props:
            if "_it" in prop.GetName():
                for prim in prop.GetAllPrimitives():
                    a, b = list(prim.GetStart()), list(prim.GetStop())
                    a[2], b[2] = H, H + T
                    prim.SetStart(a)
                    prim.SetStop(b)
    info = dict(nx=len(xl), ny=len(yl), nz=len(zl), n_vias=nv, plane1=X_LO + XP, plane2=X_HI - XP,
                inds=[dict(d, **ind_model(d["ref"])) for d in G["inds"]], stubs=G["stubs"])
    return (p1, p2), info


def tag(case, er, tand, excite):
    t = "sec_%s_er%.2f_%s%s" % (case.replace("+", "_"), er, "loss" if tand > 0 else "lossless", "_p2" if excite == 2 else "")
    return t + ("" if TOP == "MUR" else "_" + TOP.lower())


def run(case, board, er=4.4, tand=SE.TAND, excite=1, threads=16, end_crit=1e-4, nrts=420_000, setup_only=False,
        f_kappa=None):
    from CSXCAD import ContinuousStructure
    from openEMS import openEMS
    B = read_board(board)
    G = layout(B, case)
    f = np.arange(0.01e9, 9.0e9 + 1, 5e6)
    FDTD = openEMS(NrTS=nrts, EndCriteria=end_crit)
    FDTD.SetGaussExcite(4.5e9, 4.5e9)
    FDTD.SetBoundaryCond(["PML_%d" % NPML, "PML_%d" % NPML, "PMC", "PML_%d" % NPML, "PEC", TOP])
    CSX = ContinuousStructure()
    FDTD.SetCSX(CSX)
    if f_kappa:
        SE.F_KAPPA = f_kappa
    ports, info = build(CSX, FDTD, G, tand, er, excite)
    t = tag(case, er, tand, excite) + ("_k%.1f" % (f_kappa / 1e9) if f_kappa else "")
    sim_path = os.path.join(os.environ.get("EM_SCRATCH", tempfile.gettempdir()), "em_" + t)
    os.makedirs(sim_path, exist_ok=True)
    if setup_only:
        CSX.Write2XML(os.path.join(sim_path, "model.xml"))
        return info, G
    t0 = time.time()
    FDTD.Run(sim_path, cleanup=True, numThreads=threads, verbose=0)
    wall = time.time() - t0
    res = {}
    for k, p in enumerate(ports, 1):
        p.CalcPort(sim_path, f)
        res["u%d" % k], res["i%d" % k] = np.array(p.uf_tot), np.array(p.if_tot)
        res["z%d" % k], res["beta%d" % k] = np.array(p.Z_ref), np.array(p.beta)
    info.update(case=case, er=er, tand=tand, excite=excite, f_kappa=SE.F_KAPPA, wall_s=wall, ncells=info["nx"] * info["ny"] * info["nz"])
    out = os.path.join(OUT, t + ".npz")
    np.savez(out, f=f, info=json.dumps(info), **res)
    shutil.rmtree(sim_path, ignore_errors=True)
    print("%s: %d x %d x %d = %.2f M cells, %d vias, %.0f s" % (t, info["nx"], info["ny"], info["nz"], info["ncells"] / 1e6,
                                                               info["n_vias"], wall), flush=True)
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cases", nargs="+")
    ap.add_argument("--board", default=os.path.join(ROOT, "hardware", "DroneChirp-TXR.kicad_pcb"))
    ap.add_argument("--er", type=float, default=4.4)
    ap.add_argument("--tand", type=float, default=SE.TAND)
    ap.add_argument("--excite", type=int, default=1, choices=(1, 2))
    ap.add_argument("--threads", type=int, default=16)
    ap.add_argument("--setup-only", action="store_true")
    ap.add_argument("--kappa-at", type=float, default=None, help="GHz where the fixed conductivity gives tan d 0.02")
    a = ap.parse_args()
    for c in a.cases:
        r = run(c, a.board, a.er, a.tand, a.excite, a.threads, setup_only=a.setup_only,
                f_kappa=a.kappa_at * 1e9 if a.kappa_at else None)
        if a.setup_only:
            print(c, json.dumps(r[0], default=str)[:400])
