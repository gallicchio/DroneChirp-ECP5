#!/usr/bin/env python3
"""land_em.py - the 0402 inductors' land inductance from openEMS, with the part's real terminations.

sim/em_stubs/section_em.py models the stub section with each inductor as a lumped element. The element lies in the
copper plane across the pads' 0.38 mm gap, so its current crosses the whole of both pads: an upper estimate of the
lands. path_model.calibrate() fitted 0.31 nH an inductor to that model.

This script re-runs the same section (section_em.layout, the same mesh rules, ports and materials) with each
inductor as a part sitting on its pads:
- two metallised end caps, PEC, 0.25 mm long, 0.5 mm wide and 0.45 mm tall, on the pads' inner ends (the part body,
  1.0 x 0.5 mm, centred between the pads);
- the winding as the lumped element (L || C at Murata's self-resonance), between the caps' inner faces, across the
  body's cross-section (0.5 x 0.35 mm, 0.05-0.40 mm above the pads).

The current therefore enters each cap where the solder joins it, as on the board. The runs are lossless, port 1 and
port 2 driven. The (pads' scale, lands) pair is fitted to them exactly as path_model.calibrate() fits the
lumped-in-gap runs, and the two are compared.

    EM_SCRATCH=/tmp ~/.local/micromamba/envs/em/bin/python sim/land_em.py run       # two runs, about 10 minutes
    ~/.local/micromamba/envs/em/bin/python sim/land_em.py fit                       # the fit, both models
Writes build/em_lands/*.npz and build/em_lands/land_fit.json.
"""
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(HERE, "em_stubs"))
sys.path.insert(0, HERE)
OUTDIR = os.path.join(ROOT, "build", "em_lands")
BOARD = os.path.join(ROOT, "build", "rf_extract_board.kicad_pcb")
CAP_L, BODY_W, CAP_H = 0.25, 0.5, 0.45          # LQW15AN: 1.0 x 0.5 x 0.5 mm max; the caps on the pads' inner ends
EL_Z0, EL_Z1, EL_HW = 0.05, 0.40, 0.25


def build_caps(CSX, FDTD, G, tand, er, excite):
    """section_em.build with the inductors as parts on their pads (see the module's note)."""
    import section_em as S
    SE = S.SE
    H, T, W, GAP, PAD_W = S.H, S.T, S.W, S.GAP, S.PAD_W
    rf, rm, rr = S.R_FINE, S.R_MID, S.R_FAR
    mesh = CSX.GetGrid()
    mesh.SetDeltaUnit(S.UNIT)
    px, py = [], []
    edge_x = lambda e, side: px.append(SE.third(e, side, rf))
    edge_y = lambda e, side: py.append(SE.third(e, side, rf))
    for x0, x1, y0, y1 in G["metal"]:
        if x1 - x0 < 5:
            edge_x(x0, +1)
            edge_x(x1, -1)
    for a, b in G["cuts"]:
        edge_x(a, -1)
        edge_x(b, +1)
    caps = []
    for d in G["inds"]:
        xc = d["x"]
        for s in (-1, 1):
            caps.append((xc + s * CAP_L, xc + s * 2 * CAP_L) if s > 0 else (xc - 2 * CAP_L, xc - CAP_L))
        edge_x(xc - 2 * CAP_L, +1)
        edge_x(xc - CAP_L, -1)
        edge_x(xc + CAP_L, +1)
        edge_x(xc + 2 * CAP_L, -1)
    for x0, x1, y0, y1 in G["voids"]:
        if x1 - x0 < 20:
            edge_x(x0, -1)
            edge_x(x1, +1)
    xs = sorted(set(np.round(sum(px, []), 6)))
    xs = SE.smooth(xs, rf) if xs else []
    lo, hi = (min(xs) - 0.6, max(xs) + 0.6) if xs else (5.0, 5.0)
    base = [v for v in np.arange(S.X_LO, S.X_HI + 1e-9, 0.3) if v < lo or v > hi]
    xl = SE.clean(SE.smooth(sorted(set(np.round(base + xs, 6))), rr), px)
    for e in (W / 2, PAD_W / 2):
        edge_y(e, -1)
        edge_y(-e, +1)
    for e in (W / 2 + GAP, S.GAP_PAD):
        edge_y(e, +1)
        edge_y(-e, -1)
    edge_y(BODY_W / 2, -1)
    edge_y(-BODY_W / 2, +1)
    ys = SE.smooth(sorted(set(np.round(sum(py, []) + [0.0, S.FENCE_Y, -S.FENCE_Y], 6))), rf)
    tips = []
    for st in G["stubs"]:
        py.append(SE.third(st["y1"], -1, rf))
        py.append(SE.third(st["y1"] + GAP, +1, rf))
        tips += SE.smooth(py[-2] + py[-1], rf)
    pml = [S.Y_HI + 0.6 + k * 0.3 for k in range(S.NPML + 1)]
    yl = SE.smooth(sorted(set(np.round(ys + tips + [-2.0, S.Y_HI] + pml, 6))), rm)
    yl = SE.clean(SE.smooth(sorted(set(np.round(yl + [S.Y_EDGE, S.Y_POUR_LO], 6))), rr), py)
    zt = H + T
    zl = SE.smooth(list(np.linspace(0, H, S.NZ + 1)) + [zt, zt + SE.MASK_T, zt + EL_Z0, zt + 0.15, zt + 0.25,
                                                        zt + EL_Z1, zt + CAP_H, zt + 0.7, S.Z_LID], 0.6, ratio=1.6)
    mesh.SetLines("x", xl)
    mesh.SetLines("y", yl)
    mesh.SetLines("z", zl)
    yd = (min(yl), max(yl))
    kappa = 2 * np.pi * SE.F_KAPPA * S.EPS0 * er * tand
    fr4 = CSX.AddMaterial("prepreg", epsilon=er, kappa=kappa) if tand > 0 else CSX.AddMaterial("prepreg", epsilon=er)
    fr4.AddBox([S.X_LO, yd[0], 0], [S.X_HI, yd[1], H], priority=1)
    km = 2 * np.pi * SE.F_KAPPA * S.EPS0 * SE.MASK_ER * tand
    sm = CSX.AddMaterial("mask", epsilon=SE.MASK_ER, kappa=km) if tand > 0 else CSX.AddMaterial("mask", epsilon=SE.MASK_ER)
    pec = CSX.AddMetal("PEC")
    pec.AddBox([S.X_LO, S.Y_POUR_LO, H], [S.X_HI, S.Y_HI, H + T], priority=10)
    for x0, x1, y0, y1 in G["voids"]:
        sm.AddBox([x0, y0, H], [x1, y1, H + T], priority=21)
    sm.AddBox([S.X_LO, S.Y_POUR_LO, H + T], [S.X_HI, S.Y_HI, H + T + SE.MASK_T], priority=21)
    for x0, x1, y0, y1 in G["metal"]:
        pec.AddBox([x0, y0, H], [x1, y1, H + T], priority=30)
    xa, ya = np.array(xl), np.array(yl)
    nv = 0
    for x, y in G["vias"]:
        if S.X_LO + S.NPML * 0.3 < x < S.X_HI - S.NPML * 0.3:
            pec.AddBox([float(xa[np.argmin(abs(xa - x))]), float(ya[np.argmin(abs(ya - y))]), 0],
                       [float(xa[np.argmin(abs(xa - x))]), float(ya[np.argmin(abs(ya - y))]), H], priority=40)
            nv += 1
    # the parts: end caps on the pads, the winding between them across the body
    for a, b in caps:
        pec.AddBox([a, -BODY_W / 2, zt], [b, BODY_W / 2, zt + CAP_H], priority=36)
    for d in G["inds"]:
        m = S.ind_model(d["ref"])
        e = CSX.AddLumpedElement("L_" + d["ref"], ny=0, caps=True, L=m["L"], C=m["C"], LEtype=0)
        e.AddBox([d["x"] - CAP_L, -EL_HW, zt + EL_Z0], [d["x"] + CAP_L, EL_HW, zt + EL_Z1], priority=35)
    p1 = FDTD.AddMSLPort(1, pec, [S.X_LO, -W / 2, H], [S.X_LO + S.XP, W / 2, 0.0], "x", "z", excite=-1 if excite == 1 else 0,
                         FeedShift=10 * 0.3, MeasPlaneShift=S.XP, priority=50)
    p2 = FDTD.AddMSLPort(2, pec, [S.X_HI, -W / 2, H], [S.X_HI - S.XP, W / 2, 0.0], "x", "z", excite=-1 if excite == 2 else 0,
                         FeedShift=10 * 0.3, MeasPlaneShift=S.XP, priority=50)
    for p in (p1, p2):
        for prop in p.port_props:
            if "_it" in prop.GetName():
                for prim in prop.GetAllPrimitives():
                    a, b = list(prim.GetStart()), list(prim.GetStop())
                    a[2], b[2] = H, H + T
                    prim.SetStart(a)
                    prim.SetStop(b)
    info = dict(nx=len(xl), ny=len(yl), nz=len(zl), n_vias=nv, plane1=S.X_LO + S.XP, plane2=S.X_HI - S.XP,
                inds=[dict(d, **S.ind_model(d["ref"])) for d in G["inds"]], stubs=G["stubs"], model="caps")
    return (p1, p2), info


def run(threads=16):
    import section_em as S
    os.makedirs(OUTDIR, exist_ok=True)
    S.build = build_caps
    S.OUT = OUTDIR
    tag0 = S.tag
    S.tag = lambda case, er, tand, excite: tag0(case, er, tand, excite) + "_caps"
    for excite in (1, 2):
        S.run("built", BOARD, er=4.4, tand=0.0, excite=excite, threads=threads)


def em_curves(path1, path2, ll):
    import section_analyse as SA
    load = lambda p: {k: v for k, v in np.load(p).items() if k != "info"} | {"info": json.loads(str(np.load(p)["info"]))}
    return SA.s_of(ll.deembed(SA.abcd(load(path1), load(path2))))


def fit():
    import section_analyse as SA
    import path_model as M
    from scipy.optimize import least_squares
    import rfparts as rp
    X = json.load(open(M.EXTRACT))
    ll = SA.Line(loss=False)
    f = ll.f
    full = SA.s_of(SA.model(f))
    lossless = SA.s_of(SA.model(f, False, False, None))
    sel = (f > 0.2e9) & (f < 2.6e9)
    fs = f[sel]
    out = {}
    models = {"lumped across the pads' gap (section_em.py)": (os.path.join(SA.OUT, "sec_built_er4.40_lossless.npz"),
                                                              os.path.join(SA.OUT, "sec_built_er4.40_lossless_p2.npz")),
              "part on its pads, end caps (land_em.py)": (os.path.join(OUTDIR, "sec_built_er4.40_lossless_caps.npz"),
                                                          os.path.join(OUTDIR, "sec_built_er4.40_lossless_p2_caps.npz"))}
    b = dict(M.NOMINAL)
    LM = M.LineModel("built")
    ch = M.Channel(X, "A")
    for name, (p1, p2) in models.items():
        if not (os.path.exists(p1) and os.path.exists(p2)):
            out[name] = "missing"
            continue
        e = em_curves(p1, p2, ll)
        tgt = (e[0][sel], e[1][sel] * full[1][sel] / lossless[1][sel], e[2][sel])

        def mine(kpad, lt):
            M.CAL["l_term"] = lt * 1e-9
            bb = dict(b, k_pad=kpad)
            Sx = ch.stubsec.two_port(fs, bb, {}, LM)
            w = 2 * np.pi * fs
            cpad = LM.cap_per_m(0.64, 0.25, bb) * 0.59e-3 * kpad + 0.01e-12
            z, g = LM.zg(fs, 0.29, 0.25, bb)
            tl = lambda mm: np.array([[np.cosh(g * mm * 1e-3), z * np.sinh(g * mm * 1e-3)], [np.sinh(g * mm * 1e-3) / z, np.cosh(g * mm * 1e-3)]])
            return rp.s_params(rp.cascade(tl(0.41), Sx, rp.shunt(1j * w * cpad), tl(1.295)))

        def res(x):
            s11, s21, _, s22 = mine(*x)
            d = np.concatenate([s11 - tgt[0], s22 - tgt[2]])
            return np.concatenate([d.real, d.imag, np.angle(s21 / tgt[1])])
        r = least_squares(res, [1.0, 0.1], bounds=([0.2, -0.5], [3.0, 1.0]))
        # the land inductance alone, the pads held at the lumped model's scale (the pads are the same copper)
        r1 = least_squares(lambda x: res([1.064, x[0]]), [0.1], bounds=([-0.5], [1.0]))
        J = r1.jac
        sig = float(np.sqrt(np.sum(r1.fun ** 2) / max(1, len(r1.fun) - 1) / float((J.T @ J).ravel()[0])))
        out[name] = dict(k_pad=float(r.x[0]), lands_nh=float(r.x[1]), rms=float(np.sqrt(np.mean(r.fun ** 2))),
                         lands_nh_pads_fixed=float(r1.x[0]), lands_sigma_nh=sig)
        print("%-48s pads x%.3f, lands %.3f nH (rms %.4f); pads held at x1.064: lands %.3f +- %.3f nH"
              % (name, r.x[0], r.x[1], out[name]["rms"], r1.x[0], sig))
    json.dump(out, open(os.path.join(OUTDIR, "land_fit.json"), "w"), indent=1)
    return out


if __name__ == "__main__":
    if sys.argv[1:2] == ["run"]:
        run()
    else:
        fit()
