#!/usr/bin/env python3
"""xsec.py - 2D cross-section field solver for the boards' lines (quasi-TEM, finite elements).

Shared by both boards (sim/em_lib, docs/SIMULATION_PLAN.md section 1.1).  For a cross-section of the JLC06161H-7628
stack (traces, pours and planes on any layer, solder mask, each dielectric with its own causal dispersion) it solves
Laplace's equation with second-order triangles (scikit-fem on a gmsh mesh) and returns the per-unit-length RLGC
matrices from DC to 12 GHz:

  C(f), G(f)  from the static solve with each dielectric's complex permittivity at f (Djordjevic-Sarkar);
  L_ext       from the same solve with every dielectric replaced by vacuum, L = mu0 eps0 C_air^-1;
  R(f)        the surface-current integral of the vacuum solution (J_s = c sigma_s, the TEM current pattern) times
              Rs(f) and the roughness factor, blended with the strip's DC resistance; L_int = R_ac / omega.

From them: Z0 and gamma of a single line, or the odd/even modes (Zdiff, Zcomm) of a symmetric pair.

    import xsec
    X = xsec.Section()                                    # the stack, mask on by default
    X.trace("F.Cu", -0.145, 0.145, "S1")                  # a conductor: layer, u0, u1 (mm), its net
    X.trace("F.Cu", -3, -0.395, "GND"); X.trace("F.Cu", 0.395, 3, "GND"); X.plane("In1.Cu")
    r = X.solve(freqs)                                    # -> Result: r.z0, r.gamma, r.eeff, r.alpha_db_mm ...

The quasi-TEM solve leaves out the lines' geometric dispersion; for these lines (h 0.2-0.6 mm) it is under 1 % in
eeff at 12 GHz (checked in em_lib/README.md against openEMS).
"""
import json
import math
import os
import re

import numpy as np

EPS0 = 8.8541878128e-12
MU0 = 4e-7 * math.pi
C0 = 299792458.0
SIGMA_CU = 5.8e7                         # S/m (the project's value, sim/filters_bank.CU_SIGMA)

# ---- the stack (JLC06161H-7628; thicknesses from sim/rf_lines.STACK6) --------------------------------------------
# Dielectric constants: JLCPCB's impedance-calculator table for Nan Ya NP-155F (7628 prepreg 4.4, 0.4 mm core 4.36),
# taken at 1 GHz; loss tangent 0.02 (the project's 7628 value; JLCPCB publishes none: 0.0168 in third-party tables of
# its calculator).  Mask: JLCPCB's calculator, er 3.8, 1.2 mil (30.5 um) on the laminate and between traces, 0.6 mil
# (15.2 um) over copper; tan d 0.02 (a guess, as everyone's).  Trapezoid: the etched face 0.7 mil (17.8 um) narrower.
MATERIALS = {
    "prepreg": dict(er=4.40, tand=0.020, f_ref=1e9),
    "core": dict(er=4.36, tand=0.020, f_ref=1e9),
    "mask": dict(er=3.80, tand=0.020, f_ref=1e9),
    "air": dict(er=1.0, tand=0.0, f_ref=1e9),
}
MASK_BASE, MASK_TOP = 0.0305, 0.0152     # mm
ETCH_TOP = 0.0178                        # mm: the etched face narrower than the base by this (both sides together)
ROUGH_RQ = 1.0e-6                        # m: RMS roughness, Hammerstad (the project's nominal, filters_bank.ROUGH_RMS)

# top-down: (name, kind, thickness mm, gap-fill material for copper layers / material for dielectrics, etched face)
STACK = [("F.Cu", "cu", 0.035, "mask", "up"), ("pp_top", "d", 0.2104, "prepreg", None),
         ("In1.Cu", "cu", 0.0152, "prepreg", "up"), ("core1", "d", 0.40, "core", None),
         ("In2.Cu", "cu", 0.0152, "prepreg", "down"), ("pp_mid", "d", 0.2028, "prepreg", None),
         ("In3.Cu", "cu", 0.0152, "prepreg", "up"), ("core2", "d", 0.40, "core", None),
         ("In4.Cu", "cu", 0.0152, "prepreg", "down"), ("pp_bot", "d", 0.2104, "prepreg", None),
         ("B.Cu", "cu", 0.035, "mask", "down")]


def ds_eps(f, er, tand, f_ref=1e9, f1=1e4, f2=1e12):
    """Djordjevic-Sarkar wideband Debye permittivity (e^{j w t}: eps = eps' - j eps''), set to er and tand at f_ref."""
    f = np.asarray(f, dtype=float)
    if tand == 0:
        return np.full(f.shape, er, dtype=complex)
    lg = lambda ff: np.log10((f2 + 1j * ff) / (f1 + 1j * ff))
    k = -er * tand / lg(f_ref).imag              # Delta-eps / (m2 - m1), from eps'' = er tand at f_ref
    einf = er - k * lg(f_ref).real
    return einf + k * lg(np.maximum(f, 1.0))


def rough_hammerstad(f, rq=ROUGH_RQ, sigma=SIGMA_CU):
    d = 1.0 / np.sqrt(np.pi * np.maximum(f, 1.0) * MU0 * sigma)
    return 1 + 2 / np.pi * np.arctan(1.4 * (rq / d) ** 2)


def rough_groiss(f, rq=ROUGH_RQ, sigma=SIGMA_CU):
    d = 1.0 / np.sqrt(np.pi * np.maximum(f, 1.0) * MU0 * sigma)
    return 1 + np.exp(-(d / (2 * rq)) ** 1.6)


def freq_grid(n_log=25, n_lin=48):
    """10 kHz-100 MHz in log steps, then 0.25-12 GHz in 0.25 GHz steps."""
    return np.unique(np.concatenate([np.logspace(4, 8, n_log), np.arange(1, n_lin + 1) * 0.25e9]))


class Section:
    def __init__(self, mask=True, materials=None, stack=None, t_out=None, etch=True, half_width=3.0, air=3.0,
                 span=("F.Cu", "B.Cu")):
        self.mask = mask
        self.mat = dict(MATERIALS)
        if materials:
            for k, v in materials.items():
                self.mat[k] = dict(self.mat[k], **v)
        self.stack = [list(s) for s in (stack or STACK)]
        if t_out is not None:
            for s in self.stack:
                if s[0] in ("F.Cu", "B.Cu"):
                    s[2] = t_out
        self.etch = etch
        self.U = half_width
        self.air = air
        self.cond = []            # (layer, u0, u1, net)
        self.z = {}
        z = 0.0
        for name, kind, t, m, face in self.stack:   # z down from F.Cu's top face, then flipped: z up, 0 at B.Cu bottom
            self.z[name] = (z, z + t)
            z += t
        tot = z
        self.z = {k: (tot - b, tot - a) for k, (a, b) in self.z.items()}
        self.ztot = tot
        i0, i1 = [s[0] for s in self.stack].index(span[0]), [s[0] for s in self.stack].index(span[1])
        self.span = [s[0] for s in self.stack][i0:i1 + 1]

    def trace(self, layer, u0, u1, net):
        self.cond.append((layer, float(u0), float(u1), net))
        return self

    def plane(self, layer, net="GND"):
        return self.trace(layer, -self.U, self.U, net)

    # ---- geometry ------------------------------------------------------------------------------------------------
    def _shapes(self):
        from shapely.geometry import Polygon, box
        from shapely.ops import unary_union
        face = {s[0]: s[4] for s in self.stack}
        U = self.U
        conds = []
        for (layer, u0, u1, net) in self.cond:
            zb, zt = self.z[layer]
            d = ETCH_TOP / 2 if (self.etch and (u1 - u0) < 2 * U - 1e-6) else 0.0
            a0 = u0 + (d if u0 > -U + 1e-9 else 0)
            a1 = u1 - (d if u1 < U - 1e-9 else 0)
            if face[layer] == "up":       # the narrow face on top
                p = Polygon([(u0, zb), (u1, zb), (a1, zt), (a0, zt)])
            else:
                p = Polygon([(a0, zb), (a1, zb), (u1, zt), (u0, zt)])
            conds.append((p, net))
        allc = unary_union([p for p, _ in conds])
        z_lo = self.z[self.span[-1]][0] - (self.air if self.span[-1] == "B.Cu" else 0.0)
        z_hi = self.z[self.span[0]][1] + (self.air if self.span[0] == "F.Cu" else 0.0)
        dom = box(-U, z_lo, U, z_hi)
        regions = []                       # (polygon, material)
        used = allc
        if self.mask:
            for layer, side in (("F.Cu", 1), ("B.Cu", -1)):
                if layer not in self.span:
                    continue
                zb, zt = self.z[layer]
                base = zb if side > 0 else zt
                band = box(-U, base, U, base + MASK_BASE) if side > 0 else box(-U, base - MASK_BASE, U, base)
                cu = unary_union([p for (p, n), c in zip(conds, self.cond) if c[0] == layer] or [Polygon()])
                coat = cu.buffer(MASK_TOP, join_style=2) if not cu.is_empty else Polygon()
                m = unary_union([band, coat]).difference(used).intersection(dom)
                # nothing below the outer face (the laminate side)
                m = m.difference(box(-U, z_lo, U, zb)) if side > 0 else m.difference(box(-U, zt, U, z_hi))
                if not m.is_empty:
                    regions.append((m, "mask"))
                    used = used.union(m)
        for name, kind, t, mname, f in self.stack:
            if name not in self.span:
                continue
            zb, zt = self.z[name]
            fill = mname if kind == "d" else (mname if mname != "mask" else "air")
            r = box(-U, zb, U, zt).difference(used)
            if not r.is_empty:
                regions.append((r, fill))
                used = used.union(r)
        r = dom.difference(used)
        if not r.is_empty:
            regions.append((r, "air"))
        return conds, regions, dom

    def mesh(self, h_cu=0.004, h_far=0.25, grow=0.06):
        import gmsh
        from shapely.geometry import Polygon, MultiPolygon
        conds, regions, dom = self._shapes()
        gmsh.initialize(["-noenv"])
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.model.add("xsec")
        occ = gmsh.model.occ
        tags, labels = [], []

        def add_poly(poly):
            out = []
            polys = [poly] if isinstance(poly, Polygon) else list(getattr(poly, "geoms", []))
            for pg in polys:
                if not isinstance(pg, Polygon) or pg.area < 1e-12:
                    continue
                loops = []
                for ring in [pg.exterior] + list(pg.interiors):
                    xy = list(ring.coords)[:-1]
                    pts = [occ.addPoint(x, y, 0) for x, y in xy]
                    lines = [occ.addLine(pts[i], pts[(i + 1) % len(pts)]) for i in range(len(pts))]
                    loops.append(occ.addCurveLoop(lines))
                out.append(occ.addPlaneSurface(loops))
            return out
        for k, (p, net) in enumerate(conds):
            for t in add_poly(p):
                tags.append((2, t))
                labels.append(("cond", k))
        for p, m in regions:
            for t in add_poly(p):
                tags.append((2, t))
                labels.append(("mat", m))
        out, omap = occ.fragment(tags, [])
        occ.synchronize()
        lab = {}
        for (dim, t), children in zip(tags, omap):
            for c in children:
                lab.setdefault(c[1], labels[tags.index((dim, t))])
        # mesh size: fine at the conductors' edges
        ccurves = []
        for s, l in lab.items():
            if l[0] == "cond":
                ccurves += [abs(c[1]) for c in gmsh.model.getBoundary([(2, s)], oriented=False)]
        f1 = gmsh.model.mesh.field.add("Distance")
        gmsh.model.mesh.field.setNumbers(f1, "CurvesList", sorted(set(ccurves)))
        gmsh.model.mesh.field.setNumber(f1, "Sampling", 400)
        f2 = gmsh.model.mesh.field.add("MathEval")
        gmsh.model.mesh.field.setString(f2, "F", "min(%g, %g + %g * F%d)" % (h_far, h_cu, grow, f1))
        gmsh.model.mesh.field.setAsBackgroundMesh(f2)
        gmsh.option.setNumber("Mesh.MeshSizeExtendFromBoundary", 0)
        gmsh.option.setNumber("Mesh.MeshSizeFromPoints", 0)
        gmsh.option.setNumber("Mesh.MeshSizeFromCurvature", 0)
        gmsh.option.setNumber("Mesh.Algorithm", 6)
        gmsh.model.mesh.generate(2)
        nt, xyz, _ = gmsh.model.mesh.getNodes()
        idx = {int(t): i for i, t in enumerate(nt)}
        P = xyz.reshape(-1, 3)[:, :2].T
        tris, elab = [], []
        for s, l in lab.items():
            et, _, en = gmsh.model.mesh.getElements(2, s)
            for typ, conn in zip(et, en):
                if typ != 2:
                    continue
                c = np.array([idx[int(v)] for v in conn]).reshape(-1, 3)
                tris.append(c)
                elab += [l] * len(c)
        gmsh.finalize()
        T = np.vstack(tris).T
        # orient counter-clockwise
        a = P[:, T[1]] - P[:, T[0]]
        b = P[:, T[2]] - P[:, T[0]]
        neg = (a[0] * b[1] - a[1] * b[0]) < 0
        T[:, neg] = T[[0, 2, 1]][:, neg]
        used = np.unique(T)
        remap = -np.ones(P.shape[1], dtype=int)
        remap[used] = np.arange(len(used))
        return P[:, used], remap[T], elab, conds

    # ---- the solve -------------------------------------------------------------------------------------------------
    def solve(self, freqs=None, rough=rough_hammerstad, rq=ROUGH_RQ, h_cu=0.004, n_solve=13, check=False):
        import scipy.sparse as sp
        import scipy.sparse.linalg as sla
        from skfem import MeshTri, Basis, ElementTriP2, BilinearForm, asm, InteriorFacetBasis
        from skfem.helpers import dot, grad
        freqs = freq_grid() if freqs is None else np.asarray(freqs, dtype=float)
        P, T, elab, conds = self.mesh(h_cu=h_cu)
        mesh = MeshTri(P, T)
        basis = Basis(mesh, ElementTriP2())
        nq = basis.X.shape[1]

        @BilinearForm
        def lap(u, v, w):
            return w["ind"] * dot(grad(u), grad(v))
        mats = sorted(set(l[1] for l in elab if l[0] == "mat"))
        Kr = {}
        for m in mats + ["_cond"]:
            ind = np.array([1.0 if ((l[0] == "mat" and l[1] == m) or (m == "_cond" and l[0] == "cond")) else 0.0
                            for l in elab])
            Kr[m] = asm(lap, basis, ind=np.repeat(ind[:, None], nq, axis=1)).tocsr() * EPS0
        # conductors: dofs; nets: the grounds (GND and every other net but the signals) at 0 V
        nets = [n for _, n in conds]
        sig = []
        for n in nets:
            if n not in sig and re.fullmatch(r"S\d+", n):
                sig.append(n)
        sig.sort()
        dofs_of_cond = {}
        edofs = basis.element_dofs
        for e, l in enumerate(elab):
            if l[0] == "cond":
                dofs_of_cond.setdefault(l[1], set()).update(edofs[:, e].tolist())
        bnd = set(basis.get_dofs().flatten().tolist())       # the box: a far shield at 0 V
        dofs_sig = {s: sorted(set().union(*[dofs_of_cond[k] for k, n in enumerate(nets) if n == s])) for s in sig}
        dofs_gnd = sorted(set().union(*[dofs_of_cond[k] for k, n in enumerate(nets) if n not in sig]) | bnd)
        fixed = np.array(sorted(set(dofs_gnd).union(*[set(v) for v in dofs_sig.values()])))
        N = basis.N
        free = np.setdiff1d(np.arange(N), fixed)
        ns = len(sig)

        import pyamg
        prec = {}

        def charges(K, key, x0s=None):
            """Real Laplace solves (each signal conductor at 1 V, the rest at 0): CG preconditioned by algebraic
            multigrid built once per key.  Returns the Maxwell capacitance matrix and the potentials."""
            KII = (K[free][:, free] / EPS0).tocsr()
            KIF = (K[free][:, fixed] / EPS0).tocsr()
            if key not in prec:
                prec[key] = pyamg.smoothed_aggregation_solver(KII, symmetry="symmetric").aspreconditioner()
            Q = np.zeros((ns, ns))
            phis = []
            for j, s in enumerate(sig):
                x = np.zeros(N)
                x[dofs_sig[s]] = 1.0
                b = -(KIF @ x[fixed])
                y, info = sla.cg(KII, b, x0=None if x0s is None else x0s[j][free], M=prec[key], rtol=1e-11, maxiter=3000)
                if info != 0:
                    raise RuntimeError("xsec: CG did not converge (%s)" % info)
                x[free] = y
                r = K @ x
                for i, s2 in enumerate(sig):
                    Q[i, j] = r[dofs_sig[s2]].sum()
                phis.append(x)
            return Q, phis
        Kair = sum(Kr.values())
        Cair, phis_air = charges(Kair, "air")
        Lext = MU0 * EPS0 * np.linalg.inv(Cair)
        # The surface charge of the vacuum solutions on every conductor's boundary (J_s = c sigma for the TEM currents),
        # recovered from the solves' nodal reactions r = K phi by the consistent boundary projection M_b sigma = r
        # (M_b: the P2 mass matrix on the conductor-dielectric facets).  Then  oint sigma_k sigma_l = r_k^T M_b^-1 r_l,
        # and oint sigma = Q exactly.  The box (a far shield) is left out.
        cond_el = np.array([l[0] == "cond" for l in elab])
        f2t = mesh.f2t
        inner = np.where((f2t[1] >= 0))[0]
        a_, b_ = f2t[0, inner], f2t[1, inner]
        side0 = inner[cond_el[a_] & ~cond_el[b_]]
        side1 = inner[~cond_el[a_] & cond_el[b_]]

        @BilinearForm
        def bmass(u, v, w):
            return u * v
        Mb = None
        for facets, dside in ((side0, 1), (side1, 0)):
            if len(facets):
                m_ = asm(bmass, InteriorFacetBasis(mesh, ElementTriP2(), facets=facets, side=dside))
                Mb = m_ if Mb is None else Mb + m_
        Mb = Mb.tocsr()
        dg = Mb.diagonal()
        bd = np.where(dg > 1e-12 * dg.max())[0]                      # the dofs on conductor surfaces
        Mbb = (Mb[bd][:, bd] * 1e-3).tocsc()                            # mm -> m (the mesh is in mm)
        reac = np.array([(Kair @ x)[bd] for x in phis_air]).T           # (n_bd, ns): charge per unit length
        Ci = np.linalg.inv(Cair)
        pats = reac @ Ci                                                # unit-charge (unit-current) patterns
        sol = sla.splu(Mbb).solve(pats)
        sig_int = pats.T @ sol                                          # oint sigma_k sigma_l dl  (C^2/m^3 per unit q^2)
        if check:
            own = np.zeros(N, dtype=bool)
            own[dofs_sig[sig[0]]] = True
            self._qcheck = float(reac[own[bd], 0].sum())
            print("xsec check: oint sigma on S1 = %.5e, C_air = %.5e" % (self._qcheck, Cair[0, 0]))
        # DC resistance of each signal conductor (its own cross-section; the planes' is negligible)
        area = {s: sum(p.area for (p, n) in conds if n == s) * 1e-6 for s in sig}
        Rdc = np.diag([1.0 / (SIGMA_CU * area[s]) for s in sig])
        out = dict(f=freqs, sig=sig, Cair=Cair, Lext=Lext, sig_int=sig_int, Rdc=Rdc)
        # the dielectric solve on a log grid (each eps(f) is smooth in log f), interpolated to freqs
        fs = np.logspace(np.log10(max(min(freqs), 1e3)), np.log10(max(max(freqs), 1e4)), n_solve)
        Cs, Ds = [], []
        # eps = eps' - j eps'': C from the real solve at eps'(f); G / omega to first order in the loss tangent, from the
        # same potentials, phi^T K(eps'') phi (an error of order tand^2, 4e-4 relative)
        x0s = None
        for f in fs:
            ep = {m: complex(ds_eps(f, self.mat[m]["er"], self.mat[m]["tand"], self.mat[m]["f_ref"])) for m in mats}
            K = Kr["_cond"] + sum(Kr[m] * ep[m].real for m in mats)
            Kim = sum(Kr[m] * (-ep[m].imag) for m in mats)
            Q, phis = charges(K, "diel", x0s)
            x0s = phis
            Cs.append(Q)
            Ds.append(np.array([[phis[i] @ (Kim @ phis[j]) for j in range(ns)] for i in range(ns)]))
        Cs, Ds = np.array(Cs), np.array(Ds)
        lf, lq = np.log10(fs), np.log10(np.maximum(freqs, 1e3))
        Ci = np.empty((len(freqs), ns, ns))
        Di = np.empty((len(freqs), ns, ns))
        for i in range(ns):
            for j in range(ns):
                Ci[:, i, j] = np.interp(lq, lf, Cs[:, i, j])
                Di[:, i, j] = np.interp(lq, lf, Ds[:, i, j])
        out["C"] = Ci
        out["G"] = Di * (2 * np.pi * freqs)[:, None, None]
        rs = np.sqrt(np.pi * freqs * MU0 / SIGMA_CU)
        kr = rough(freqs, rq) if rough else np.ones_like(freqs)
        Rac = (rs * kr)[:, None, None] * sig_int[None]
        R = Rac.copy()
        for i in range(ns):
            R[:, i, i] = np.sqrt(Rdc[i, i] ** 2 + Rac[:, i, i] ** 2)
        w = 2 * np.pi * np.maximum(freqs, 1.0)
        L = Lext[None] + Rac / w[:, None, None]
        out.update(R=R, L=L, Rac=Rac, n_dofs=N, n_tri=T.shape[1], Cair_q=Cair)
        return Result(out, self)


class Result:
    def __init__(self, d, sec):
        self.d = d
        self.f = d["f"]
        self.sig = d["sig"]
        w = 2 * np.pi * self.f
        Z = d["R"] + 1j * w[:, None, None] * d["L"]
        Y = d["G"] + 1j * w[:, None, None] * d["C"]
        self.Zpul, self.Ypul = Z, Y
        if len(self.sig) == 1:
            z, y = Z[:, 0, 0], Y[:, 0, 0]
            self.modes = {"se": (z, y)}
        else:
            z11, z12, y11, y12 = Z[:, 0, 0], Z[:, 0, 1], Y[:, 0, 0], Y[:, 0, 1]
            self.modes = {"odd": (z11 - z12, y11 - y12), "even": (z11 + z12, y11 + y12)}
        self.mode = {}
        for k, (z, y) in self.modes.items():
            z0 = np.sqrt(z / y)
            g = np.sqrt(z * y)
            g = np.where(g.imag < 0, -g, g)
            eeff = (g.imag * C0 / np.maximum(w, 1e-30)) ** 2
            self.mode[k] = dict(z0=z0, gamma=g, eeff=eeff, a_db_mm=8.686 * g.real * 1e-3,
                                ac_db_mm=8.686 * (z.real / (2 * z0.real)) * 1e-3,
                                ad_db_mm=8.686 * (y.real * z0.real / 2) * 1e-3)
        # the static (quasi-TEM, 1 GHz) numbers
        j = int(np.argmin(abs(self.f - 1e9)))
        m = self.mode["se" if "se" in self.mode else "odd"]
        self.z_1g = float(m["z0"][j].real)
        self.eeff_1g = float(m["eeff"][j])

    def at(self, f, mode=None):
        mode = mode or ("se" if "se" in self.mode else "odd")
        m = self.mode[mode]
        i = lambda a: np.interp(f, self.f, a)
        return dict(z0=i(m["z0"].real), eeff=i(m["eeff"]), a_db_mm=i(m["a_db_mm"]), ac_db_mm=i(m["ac_db_mm"]),
                    ad_db_mm=i(m["ad_db_mm"]))

    def summary(self, fs=(1e8, 1e9, 2e9, 5e9, 5.5e9, 6e9, 12e9)):
        out = {}
        for k in self.mode:
            rows = {}
            for f in fs:
                a = self.at(f, k)
                zf = 2 if k == "odd" else (0.5 if k == "even" else 1)
                rows["%.4g" % (f / 1e9)] = dict(z=round(float(a["z0"]) * zf, 3), eeff=round(float(a["eeff"]), 4),
                                                a_db_mm=round(float(a["a_db_mm"]), 6),
                                                ac_db_mm=round(float(a["ac_db_mm"]), 6),
                                                ad_db_mm=round(float(a["ad_db_mm"]), 6))
            out[{"se": "single", "odd": "diff (2 Z_odd)", "even": "common (Z_even/2)"}[k]] = rows
        return out

    def to_json(self):
        d = {"f": self.f.tolist(), "sig": self.sig}
        for k, m in self.mode.items():
            d[k] = {q: (np.real(m[q]).tolist() if q != "z0" else None) for q in ("eeff", "a_db_mm", "ac_db_mm", "ad_db_mm")}
            d[k]["z0_re"] = m["z0"].real.tolist()
            d[k]["z0_im"] = m["z0"].imag.tolist()
            d[k]["gamma_re"] = m["gamma"].real.tolist()
            d[k]["gamma_im"] = m["gamma"].imag.tolist()
        d["rlgc"] = {"R": self.d["R"].tolist(), "L": self.d["L"].tolist(), "G": self.d["G"].tolist(),
                     "C": self.d["C"].tolist()}
        return d
