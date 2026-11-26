#!/usr/bin/env python3
"""The printed quarter-wave stub cluster after each channel's low-pass (TL201-TL204, TL301-TL304) in openEMS.

What is modelled (2.5D, after CostasLink's sim/launch/launch_cl.py):

* In1 is a solid plane directly under F.Cu, so it is the domain's z-min PEC boundary; nothing below it matters.
* 0.2104 mm of 7628 prepreg, er 4.4 and tan d 0.02 (sim/rf_lines.py; CostasLink's loss tangent), as a fixed
  conductivity set at 5.5 GHz, the middle of the stub band (FDTD's loss tangent falls as 1/f away from there).
* F.Cu 35 um thick (sim/rf_lines.T), PEC.  Zero-thickness copper would put the line at 59 ohm, not 50
  (rf_lines.cpwg_z0 with t = 0), and move the stubs' impedance with it.
* The line: RF_W = 0.29 mm, gap 0.25 mm to the top pour (rf_lines.RF_W, RF_GAP), along x, 26 mm long.
* The stubs: 0.29 mm wide, from the line's edge, lengths gen/footprints.stub()'s round(filters.stub_len(f), 2):
  9.38, 8.09, 6.99, 5.73 mm; positions along the line from build/placement.json (TL201-TL204, 1.19 mm pitch),
  which stub is which from the footprints in hardware/DroneChirp-TXR.kicad_pcb (TL201 = 4.4 GHz ... TL204 =
  7.2 GHz, the longest nearest the filter, i.e. nearest port 1).
* The pour fills F.Cu with 0.25 mm clearance round the line and every stub, which leaves a 0.40 mm ground
  finger between neighbouring stubs, joined to the pour only beyond the shorter stub's tip (as the board's fill
  does: no via on a finger).
* Vias (0.25 mm drill, as one-cell PEC posts from In1 to F.Cu): the fence at +-(0.29/2 + 0.25 + 0.45) = 0.845 mm
  every 1.2 mm, and a 2.4 x 1.2 mm stitching grid on the rest of the pour; any via closer than 0.40 mm to a
  clearance is dropped, which removes the stub side's fence wherever the stubs leave the line.
* Ports: openEMS MSL ports at both ends running into 8-cell PMLs (the MSL_NotchFilter tutorial's set-up), their
  current probes widened to enclose the 35 um strip (stock MSLPort integrates round a zero-height box).
* Boundaries: In1 (PEC) below, 8-cell PMLs at the four sides (the pour stops 0.6 mm short of the y ones), and a
  PEC lid 4 mm above the board, which the line's field (confined to its 0.25 mm gaps) does not see.  No via may sit
  inside a PML: fence vias left in the x PMLs made every run go unstable after ~170k steps (10 ns).  The lid's
  height (8 mm) or an open (MUR) top moves a stub's notch by under 0.05 %.
* Mesh: openEMS's third rule at every metal and clearance edge (a line r/3 inside the copper, one 2r/3 outside),
  and no other line between the two (clean()): openEMS snaps a box's edge to the nearest line, and a line the
  smoother had put there made some stubs 0.31 mm wide instead of 0.25, which moved their resonance 6 %.

Cases: thru (the line alone), placed (TL201-TL204 as placed), single1..4 (one stub of the four alone, at its own
place), pitch<p>[:L1,L2,L3,L4] (the four at pitch p mm, lengths in mm), alt (7.2 GHz to the outer side), retune:L1,L2,L3,L4 (lengths in mm at
the placed pitch), stub:dx,L (one stub, dx from TL201's place); modifiers +fv (vias in the ground fingers) and
+nof (no pour between the stubs).

    ~/.local/micromamba/envs/em/bin/python sim/em_stubs/stubs_em.py placed [--mesh coarse|fine] [--tand 0]
                                                                         [--excite 2] [--sparse] [--threads 16]

Each run writes sim/em_stubs/out/<case>_<mesh>_<loss|lossless>[_sparse][_p2].npz: the ports' total voltages and
currents at their planes, their own line impedance and beta, so analyse.py can choose the reference impedance (or
build the ABCD) afterwards.  run_all.sh runs the sets the README uses.
"""
import argparse
import json
import os
import re
import shutil
import sys
import tempfile
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "sim"))
import rf_lines as RL  # noqa: E402
import filters as FL  # noqa: E402

UNIT = 1e-3
EPS0 = 8.8541878128e-12
H, ER, T = RL.H, RL.ER, RL.T
TAND, F_KAPPA = 0.02, 5.5e9
W, GAP = RL.RF_W, RL.RF_GAP
FENCE_Y = W / 2 + GAP + 0.45                     # 0.845 mm from the line's centre
FENCE_PITCH = 1.2
VIA_KEEP = 0.40                                  # a via's centre at least this far from any clearance
STUB_F = list(FL.STUB_F)
STUB_LEN = [round(FL.stub_len(f) * 1e3, 2) for f in STUB_F]     # as gen/footprints.stubs() draws them
LX = 26.0                                        # the line, PML to PML
XP = 6.0                                         # port length: feed 3 mm in (past the PML), plane at 6 mm
NPML = 8
Z_LID = float(os.environ.get("EM_Z_LID", 4.0))   # mm above In1
TOP = os.environ.get("EM_TOP", "PEC")            # the boundary above: PEC (a lid) or MUR
OUT = os.path.join(HERE, "out")
MASK_ER, MASK_T = 3.8, 0.015                     # LPI solder mask (--mask): fills the gaps, 15 um over the copper

MESH = {
    #          edge res   line/stub cross-section   along the stubs   elsewhere   cells in the prepreg
    "coarse": dict(r_fine=0.060, r_stub=0.20, r_far=0.30, nz=4),
    "fine":   dict(r_fine=0.030, r_stub=0.10, r_far=0.30, nz=8),
    "xfine":  dict(r_fine=0.015, r_stub=0.10, r_far=0.30, nz=12),
}


def as_placed():
    """[(ref, offset along the line from the first stub in mm, stub frequency)] for channel A, from
    build/placement.json and the footprint each reference carries on the board."""
    place = json.load(open(os.path.join(ROOT, "build", "placement.json")))["place"]
    txt = open(os.path.join(ROOT, "hardware", "DroneChirp-TXR.kicad_pcb")).read()
    fp = {}
    for blk in txt.split("\n\t(footprint ")[1:]:
        m = re.match(r'"Stub_([\d.]+)GHz"', blk)
        r = re.search(r'\(property "Reference" "(TL\d+)"', blk)
        if m and r:
            fp[r.group(1)] = float(m.group(1)) * 1e9
    refs = sorted(r for r in place if re.fullmatch(r"TL2\d\d", r))
    y0 = place[refs[0]][1]
    return [(r, round(place[r][1] - y0, 4), fp[r]) for r in refs]


def stubs_for(case):
    """The stubs of a case: list of dicts(x offset from the cluster's first stub, length, side, freq).
    A case may carry modifiers after '+': fv (a via in each ground finger at its line end and every 1.2 mm along
    it), nof (no pour between the stubs: a clearance over the whole cluster)."""
    case = case.split("+")[0]
    placed = as_placed()
    base = [dict(dx=dx, L=STUB_LEN[STUB_F.index(f)], side=+1, f=f, ref=r) for r, dx, f in placed]
    if case == "thru":
        return []
    if case == "placed":
        return base
    if case.startswith("single"):
        k = int(case[6:]) - 1
        return [dict(base[k], span=base[-1]["dx"])]          # where it sits in the cluster
    if case.startswith("pitch"):                      # pitch2.0[:L1,L2,L3,L4]: the same order at a larger pitch
        p, _, Ls = case[5:].partition(":")
        out = [dict(s, dx=i * float(p)) for i, s in enumerate(base)]
        if Ls:
            out = [dict(s, L=float(l)) for s, l in zip(out, Ls.split(","))]
        return out
    if case == "alt":                                 # 7.2 GHz to the outer side; the three inward spread out
        span = base[-1]["dx"]
        out = [dict(base[0], dx=0.0), dict(base[1], dx=span / 2), dict(base[2], dx=span),
               dict(base[3], dx=span / 2, side=-1)]
        return out
    if case.startswith("stub:"):                      # stub:dx,L: one stub, offset dx from TL201's place, L mm long
        dx, L = (float(v) for v in case.split(":")[1].split(","))
        return [dict(base[0], dx=dx, L=L, span=base[-1]["dx"], f=0.0, ref="probe")]
    if case.startswith("retune"):                     # retune:L1,L2,L3,L4 (mm) at the placed pitch
        Ls = [float(v) for v in case.split(":")[1].split(",")]
        return [dict(s, L=l) for s, l in zip(base, Ls)]
    raise SystemExit("unknown case %s" % case)


def third(edge, metal_side, r):
    """openEMS's third rule: a line r/3 inside the metal and one 2r/3 outside, none on the edge."""
    return [edge + metal_side * r / 3.0, edge - metal_side * 2.0 * r / 3.0]


def clean(lines, pairs):
    """Drop any line the smoother put between a third-rule pair: openEMS snaps a box edge to the nearest line, so a
    line there moves the metal's edge (it made some stubs 0.31 mm wide and others 0.25, a 5 % shift in resonance)."""
    out = []
    for v in lines:
        if not any(min(a, b) + 1e-6 < v < max(a, b) - 1e-6 for a, b in pairs):
            out.append(v)
    return out


def smooth(lines, res, ratio=1.3):
    from CSXCAD.SmoothMeshLines import SmoothMeshLines
    return list(SmoothMeshLines(np.unique(np.round(np.array(lines, float), 6)), res, ratio))


def geometry(stubs, mods=()):
    """Metal and clearance rectangles in mm: (x0, x1, y0, y1)."""
    span = max([s.get("span", s["dx"]) for s in stubs], default=0.0)
    xc0 = LX / 2 - span / 2
    metal = [(0.0, LX, -W / 2, W / 2)]
    voids = [(0.0, LX, -W / 2 - GAP, W / 2 + GAP)]
    for s in stubs:
        x = xc0 + s["dx"]
        sd = s["side"]
        y_edge, y_tip = sd * W / 2, sd * (W / 2 + s["L"])
        metal.append((x - W / 2, x + W / 2, min(y_edge, y_tip), max(y_edge, y_tip)))
        y_ct = sd * (W / 2 + s["L"] + GAP)
        voids.append((x - W / 2 - GAP, x + W / 2 + GAP, min(0.0, y_ct), max(0.0, y_ct)))
        s["x"] = x
    if "nof" in mods:
        for sd in (+1, -1):
            ss = [s for s in stubs if s["side"] == sd]
            if len(ss) > 1:
                y_ct = sd * (W / 2 + max(s["L"] for s in ss) + GAP)
                voids.append((min(s["x"] for s in ss) - W / 2 - GAP, max(s["x"] for s in ss) + W / 2 + GAP,
                              min(0.0, y_ct), max(0.0, y_ct)))
    in_tip = max([W / 2 + s["L"] + GAP for s in stubs if s["side"] > 0], default=W / 2 + GAP)
    out_tip = max([W / 2 + s["L"] + GAP for s in stubs if s["side"] < 0], default=W / 2 + GAP)
    y_hi = max(in_tip + 2.0, 4.0)
    y_lo = -max(out_tip + 2.0, 4.0)
    return metal, voids, y_lo, y_hi


def dist_to_rect(x, y, r):
    x0, x1, y0, y1 = r
    dx = max(x0 - x, 0.0, x - x1)
    dy = max(y0 - y, 0.0, y - y1)
    return np.hypot(dx, dy)


def fingers(stubs):
    """The ground fingers the pour leaves between neighbouring stubs on one side: (x centre, side, length)."""
    out = []
    for sd in (+1, -1):
        ss = sorted([s for s in stubs if s["side"] == sd], key=lambda s: s["x"])
        for a, b in zip(ss, ss[1:]):
            if b["x"] - a["x"] - W - 2 * GAP > 0.2:
                out.append(((a["x"] + b["x"]) / 2, sd, min(a["L"], b["L"])))
    return out


def build(CSX, FDTD, stubs, m, tand=TAND, sparse=False, excite=1, mods=(), mask=False):
    mesh = CSX.GetGrid()
    mesh.SetDeltaUnit(UNIT)
    metal, voids, y_lo, y_hi = geometry(stubs, mods)
    rf, rs, rr = m["r_fine"], m["r_stub"], m["r_far"]

    # ---- mesh, x (along the line): fine across each stub and its clearance, coarse along the plain line
    xs, px = [], []
    for s in stubs:
        x = s["x"]
        for e, side in ((x - W / 2, +1), (x + W / 2, -1), (x - W / 2 - GAP, -1), (x + W / 2 + GAP, +1)):
            px.append(third(e, side, rf))
            xs += px[-1]
    if "fv" in mods:
        xs += [xf for xf, sd, L in fingers(stubs)]
    xs = smooth(xs, rf) if xs else []
    if xs:
        lo, hi = min(xs) - 1.2, max(xs) + 1.2
    else:
        lo = hi = LX / 2
    base = [v for v in np.arange(0.0, LX + 1e-9, rr) if v < lo or v > hi]
    xl = clean(smooth(sorted(set(np.round(base + xs, 6))), rr), px)

    # ---- mesh, y (across the line, along the stubs)
    py = [third(-W / 2, +1, rf), third(W / 2, -1, rf), third(-W / 2 - GAP, -1, rf), third(W / 2 + GAP, +1, rf)]
    ys = sum(py, []) + [-FENCE_Y, FENCE_Y, 0.0]
    ys = smooth(ys, rf)
    # keep the tips' fine lines local: each tip's two third-rule pairs, smoothed on their own
    tips = []
    for s in stubs:
        sd = s["side"]
        tip = sd * (W / 2 + s["L"])
        py += [third(tip, -sd, rf), third(tip + sd * GAP, sd, rf)]
        tips += smooth(py[-2] + py[-1], rf)
    pml_y = [y_lo - 0.6 - k * rr for k in range(NPML + 1)] + [y_hi + 0.6 + k * rr for k in range(NPML + 1)]
    yl = clean(smooth(sorted(set(np.round(ys + tips + [y_lo, y_hi] + pml_y, 6))), rs), py)
    y_dom = (min(yl), max(yl))

    # ---- mesh, z: In1 at 0 (PEC boundary), the prepreg, the copper, air to a PEC lid at Z_LID
    zl = list(np.linspace(0.0, H, m["nz"] + 1)) + [H + T, Z_LID] + ([H + T + MASK_T] if mask else [])
    zl = smooth(zl, 0.5, ratio=1.4)

    mesh.SetLines("x", xl)
    mesh.SetLines("y", yl)
    mesh.SetLines("z", zl)

    # ---- materials and metal
    kappa = 2 * np.pi * F_KAPPA * EPS0 * ER * tand
    fr4 = CSX.AddMaterial("prepreg_7628", epsilon=ER, kappa=kappa) if tand > 0 else CSX.AddMaterial("prepreg_7628", epsilon=ER)
    fr4.AddBox([0, y_dom[0], 0], [LX, y_dom[1], H], priority=1)       # through the PMLs
    pec = CSX.AddMetal("PEC")
    air = CSX.AddMaterial("clearance", epsilon=1.0)
    pec.AddBox([0, y_lo, H], [LX, y_hi, H + T], priority=10)              # the pour
    for x0, x1, y0, y1 in voids:
        air.AddBox([x0, y0, H], [x1, y1, H + T], priority=20)
    if mask:                                       # the mask fills the clearances and lies 15 um over everything
        sm = CSX.AddMaterial("solder_mask", epsilon=MASK_ER, kappa=2 * np.pi * F_KAPPA * EPS0 * MASK_ER * tand) \
            if tand > 0 else CSX.AddMaterial("solder_mask", epsilon=MASK_ER)
        for x0, x1, y0, y1 in voids:
            sm.AddBox([x0, y0, H], [x1, y1, H + T], priority=21)
        sm.AddBox([0, y_lo, H + T], [LX, y_hi, H + T + MASK_T], priority=21)
    for x0, x1, y0, y1 in metal:
        pec.AddBox([x0, y0, H], [x1, y1, H + T], priority=30)

    # ---- vias, snapped to mesh lines (one-cell posts from In1 to the pour)
    xa, ya = np.array(xl), np.array(yl)
    snapx = lambda v: float(xa[np.argmin(abs(xa - v))])
    snapy = lambda v: float(ya[np.argmin(abs(ya - v))])
    vias = []
    xv_all = [v for v in np.arange(0.3, LX - 0.1, FENCE_PITCH) if NPML * rr + 0.2 < v < LX - NPML * rr - 0.2]   # none in the PMLs
    rows = [FENCE_Y + 1.2 * k for k in range(0, 40) if FENCE_Y + 1.2 * k < y_hi - 0.3]
    rows += [-(FENCE_Y + 1.2 * k) for k in range(0, 40) if FENCE_Y + 1.2 * k < -y_lo - 0.3]
    if stubs:
        cx0 = min(s["x"] for s in stubs) - 3.0
        cx1 = max(s["x"] for s in stubs) + 3.0
    for yv in rows:
        fence = abs(abs(yv) - FENCE_Y) < 1e-6
        for i, xv in enumerate(xv_all):
            if not fence and i % 2:
                continue                                   # the stitching grid is 2.4 mm along x
            if sparse and not fence and stubs and cx0 < xv < cx1 and yv > 0:
                continue                                   # the board: no stitching round the cluster
            if min(dist_to_rect(xv, yv, v) for v in voids) < VIA_KEEP:
                continue
            vias.append((snapx(xv), snapy(yv)))
    if "fv" in mods:                                       # vias down each ground finger
        for xf, sd, L in fingers(stubs):
            for yv in np.arange(W / 2 + GAP + 0.25, W / 2 + L, 1.2):
                vias.append((snapx(xf), snapy(sd * yv)))
    for xv, yv in vias:
        pec.AddBox([xv, yv, 0.0], [xv, yv, H], priority=40)

    # ---- ports
    ports = []
    p1 = FDTD.AddMSLPort(1, pec, [0.0, -W / 2, H], [XP, W / 2, 0.0], "x", "z", excite=-1 if excite == 1 else 0,
                         FeedShift=10 * rr, MeasPlaneShift=XP, priority=50)
    p2 = FDTD.AddMSLPort(2, pec, [LX, -W / 2, H], [LX - XP, W / 2, 0.0], "x", "z", excite=-1 if excite == 2 else 0,
                         FeedShift=10 * rr, MeasPlaneShift=XP, priority=50)
    for p in (p1, p2):                                # enclose the 35 um strip in the current integral
        for prop in p.port_props:
            if "_it" in prop.GetName() or prop.GetName().startswith("port_it"):
                for prim in prop.GetAllPrimitives():
                    a, b = list(prim.GetStart()), list(prim.GetStop())
                    b[2] = H + T
                    a[2] = H
                    prim.SetStart(a)
                    prim.SetStop(b)
    ports = [p1, p2]
    info = dict(nx=len(xl), ny=len(yl), nz=len(zl), y_lo=y_lo, y_hi=y_hi, n_vias=len(vias),
                stubs=[dict(x=s["x"], L=s["L"], side=s["side"], f=s["f"], ref=s.get("ref")) for s in stubs],
                plane1=XP, plane2=LX - XP)
    return ports, info, vias


def tag(case, mesh, tand, sparse, excite=1, mask=False):
    t = "%s_%s_%s" % (case.replace(":", "_").replace(",", "_").replace("+", "_"), mesh, "loss" if tand > 0 else "lossless")
    return t + ("_sparse" if sparse else "") + ("_mask" if mask else "") + ("_p2" if excite == 2 else "")


def run(case, mesh="coarse", threads=8, keep=False, f=None, end_crit=1e-5, nrts=2_000_000, setup_only=False,
        tand=TAND, sparse=False, excite=1, mask=False):
    from CSXCAD import ContinuousStructure
    from openEMS import openEMS
    f = np.arange(0.1e9, 9.5e9 + 1, 5e6) if f is None else f
    m = MESH[mesh]
    stubs = stubs_for(case)
    FDTD = openEMS(NrTS=nrts, EndCriteria=end_crit)
    FDTD.SetGaussExcite(4.75e9, 4.75e9)
    FDTD.SetBoundaryCond(["PML_%d" % NPML] * 4 + ["PEC", TOP])
    CSX = ContinuousStructure()
    FDTD.SetCSX(CSX)
    ports, info, vias = build(CSX, FDTD, stubs, m, tand, sparse, excite, mods=case.split("+")[1:], mask=mask)
    scratch = os.environ.get("EM_SCRATCH", tempfile.gettempdir())
    sim_path = os.path.join(scratch, "em_stubs_" + tag(case, mesh, tand, sparse, excite, mask))
    os.makedirs(sim_path, exist_ok=True)
    if setup_only:
        CSX.Write2XML(os.path.join(sim_path, "model.xml"))
        return info
    t0 = time.time()
    FDTD.Run(sim_path, cleanup=True, numThreads=threads, verbose=0)
    wall = time.time() - t0
    res = {}
    for k, p in enumerate(ports, 1):
        p.CalcPort(sim_path, f)                      # ref = the port's own line impedance
        res["u%d" % k] = np.array(p.uf_tot)
        res["i%d" % k] = np.array(p.if_tot)
        res["z%d" % k] = np.array(p.Z_ref)
        res["beta%d" % k] = np.array(p.beta)
    os.makedirs(OUT, exist_ok=True)
    out = os.path.join(OUT, tag(case, mesh, tand, sparse, excite, mask) + ".npz")
    info.update(case=case, mesh=mesh, tand=tand, sparse=sparse, excite=excite, mask=mask, wall_s=wall, ncells=info["nx"] * info["ny"] * info["nz"])
    np.savez(out, f=f, info=json.dumps(info), **res)
    if not keep:
        shutil.rmtree(sim_path, ignore_errors=True)
    print("%s: %d x %d x %d = %.2f M cells, %d vias, %.0f s -> %s"
          % (tag(case, mesh, tand, sparse, excite, mask), info["nx"], info["ny"], info["nz"], info["ncells"] / 1e6, info["n_vias"], wall, out), flush=True)
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cases", nargs="+")
    ap.add_argument("--mesh", default="coarse", choices=list(MESH))
    ap.add_argument("--threads", type=int, default=8)
    ap.add_argument("--keep", action="store_true")
    ap.add_argument("--setup-only", action="store_true")
    ap.add_argument("--tand", type=float, default=TAND, help="0 for a lossless run")
    ap.add_argument("--sparse", action="store_true", help="no stitching vias within 3 mm of the cluster (the board)")
    ap.add_argument("--excite", type=int, default=1, choices=(1, 2), help="2: drive port 2 (for the full 2-port)")
    ap.add_argument("--mask", action="store_true", help="add LPI solder mask (er 3.8, 15 um over the copper)")
    a = ap.parse_args()
    for c in a.cases:
        r = run(c, a.mesh, a.threads, a.keep, setup_only=a.setup_only, tand=a.tand, sparse=a.sparse,
                excite=a.excite, mask=a.mask)
        if a.setup_only:
            print(c, json.dumps(r))
