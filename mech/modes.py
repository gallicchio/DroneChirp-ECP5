#!/usr/bin/env python3
"""An estimate of the board's first bending modes, bare, with the printed cover, and with the cover's mid-span supports
(review finding B7, docs/review/STRATEGY_B.md in DroneChirp-TXR: a multirotor's motor band is roughly 50-200 Hz).
Nothing here is measured.  The tap test is the measurement: docs/BRINGUP.md phase 7 on the pod, mech/README.md
"Bring-up: the tap test" on the ECP5.

    python3 mech/modes.py            # writes mech/modes.txt (about five minutes on one core)
    python3 mech/modes.py --quick    # the main table only, no sensitivities, no 1 mm run
    python3 mech/modes.py --figure   # only docs/images/mech/modes_first.png: the first mode's shape at the two ends
                                     # of the as-built range (under a minute)

This one file serves both boards (DroneChirp-TXR, the pod, and DroneChirp-ECP5): it reads which one it is in from
gen/outline.py.  The two repos' copies are kept the same by hand, like the rest of mech/.

THE MODEL
  The board is a thin (Kirchhoff) plate of uniform stiffness on a grid of rectangles, 2 mm by default, with grid lines
  on every slot, bridge, hole and outline edge of gen/outline.py.  The slots and the pod's cutaways are left out, so
  the bridges carry what crosses them.  The element is the 12-term ACM rectangle (deflection and two slopes at each
  corner), with its consistent mass.  The lowest modes come from scipy's shift-invert Lanczos solver.
  Mass: the laminate, copper, mask and solder as a uniform areal mass, and every part of the placement as a point mass
  at its place (its 3D boxes' volume times one assumed density; the jacks, the RJ45 and the cans from a short table).
  Supports: each mounting hole either a pin (one node held, the board free to tilt about it) or a clamped pad (every
  node under the standoff's face held, so the board cannot tilt there).  The truth lies between: both are printed.

THE COVER WITHOUT ITS SUPPORTS, in four ways
  dead mass   its mass rides on the board's long edges and it adds no stiffness (the review's hand estimate)
  at the ties each long side of the cover is a beam (both shells' walls, with a strip of roof and floor as flanges,
              read from the STLs at every station), tied to the board's edge only where a zip tie clamps the two shells
              onto it.  On the ECP5 the beams are also held at the six mounting screws; on the pod they are held by
              nothing but the board
  loose       (ECP5) the same beams, the board's edges loose in the ledges everywhere: the board carries itself
  firm        the same beams tied to the board's edge along the cover's whole length (every ledge in firm contact)
  The spread between these is the answer to "does the cover add mass only, or stiffness": it depends on whether the
  1.2 mm ledges grip the board's edges, which the printed tolerances do not guarantee.

THE SUPPORTS (cover.scad's PROPS, and the pod's lugs)
  Each prop is a post from the shell's floor (or roof) with a silicone pad on its tip, pressing the board against the
  other shell's ledge.  In the model it is a spring (the pad) from the board to the cover's beam on that side, with
  or without the ledge beside it closed.  The pod's lugs tie the ends of its top shell to the pod's own four mounting
  screws: each is a spring from the beam's end to ground.
  AS BUILT is the three rows that carry the supports as cover.scad draws them (the props, and on the pod the lugs):
  ledges loose (the least the printed fit can give), the ledge closed beside each prop, and gripped at the zip ties.
  Its range runs from the least of them with the holes pinned to the most with them clamped.

Every number marked "assumed" below is an assumption, not a measurement.
"""
import argparse
import os
import re
import struct
import sys
import textwrap
import time

import numpy as np
from scipy import sparse
from scipy.sparse import linalg as spla

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get("MECH_ROOT") or os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "gen"))
sys.path.insert(0, HERE)
import outline as O  # noqa: E402
import parts as MP  # noqa: E402

ECP5 = hasattr(O, "DIG_Y0")
NAME = "DroneChirp-ECP5" if ECP5 else "DroneChirp-TXR (the pod)"
Y_TOP = O.DIG_Y0 if ECP5 else 0.0
W, L = O.W, O.L
SCAD = os.path.join(HERE, "cover.scad")

# ---- the assumptions (every one of them assumed; --quick skips their sensitivities) ---------------------------------
A = dict(
    h=2.0,              # mm, the grid
    t=1.6e-3,           # m, the board (JLC06161H-7628 / JLC08161H-7628)
    E=22e9,             # Pa, FR-4 with its copper, in plane, warm (laminate data sheets: 19-26 GPa cold and bare;
                        #   the review's D of 8.3 N m is 24 GPa).  Sensitivity: 17 and 27 GPa
    nu=0.14,            # FR-4 in plane
    m_base=3.95 if ECP5 else 3.75,   # kg/m2: 1.6 mm of laminate at 1.85 g/cm3, the stack's copper at the thermal
                        #   model's fill fractions, mask and solder; no parts.  Sensitivity: the whole board +-20 %
    rho_part=3.0,       # g/cm3 on each part's boxes (ceramic 4-6, moulded ICs 2, connectors 1-2)
    mass_scale=1.0,     # scales the board's and the parts' mass together
    plugs=True,         # each SMA jack carries its cable's plug (4.5 g assumed)
    E_petg=1.5e9,       # Pa, printed PETG, warm (2.0 GPa cold; it falls steeply above 60 C).  Sensitivity: 0.8, 2.1
    rho_petg=1.27,      # g/cm3, printed solid
    b_eff=15.0,         # mm of roof or floor counted as each wall's flange
    k_ledge=1.0e9,      # N/m per metre of ledge in firm contact (a 1.2 x 1.5 mm PETG foot)
    k_end=5.0e4 if ECP5 else 3.0e4,   # N/m.  The ECP5: the cover's path from each side wall to the far-end screw 24 mm
                        #   inboard of it (its end wall as a short deep beam).  The pod: each lug, from the screw to the
                        #   side wall's beam (the arm, the end wall as a deep beam, the roof strip over the GNSS notch)
    k_pad=2.0e4,        # N/m, one prop: a 4 mm x 2 mm silicone disc of 50 Shore A (E about 2.5 MPa, shape factor 0.5)
)
R_PAD = [2.5] * 6 if ECP5 else [2.5, 2.5, 1.9, 1.9]       # mm, each standoff's face (M3: 5 mm hex; the pod's far pair M2)
EXTRA_G = 6.5 if ECP5 else 7.9                             # g, the foams and the caps, spread along the zone
# parts weighed by hand (g): the part, and what plugs into it in flight.  All assumed from typical parts of the kind
MASS_FP = {"SMA_BWSMA-KWE-Z001": (3.0, 4.5), "RJ45_Hanrun_HR911130A": (10.0, 3.0),
           "Harwin_S03-15100300_Ring0.6mm": (0.7, 0.0)}


def scad(name, default=None):
    """A value from cover.scad: a number, true/false, or a list of numbers (PROPS, TIES)."""
    m = re.search(r"(?:^|;)[ \t]*%s\s*=\s*([^;]+);" % name, open(SCAD).read(), re.M)
    if not m:
        return default
    v = m.group(1).strip()
    if v in ("true", "false"):
        return v == "true"
    if v.startswith("["):
        rows = re.findall(r"\[([^\[\]]*)\]", v[1:-1])
        if rows:
            return [[float(x) if re.match(r"^-?[\d.]+$", x.strip()) else x.strip().strip('"') for x in r.split(",")]
                    for r in rows if r.strip()]
        return [float(x) for x in v[1:-1].split(",") if x.strip()]
    return float(v)


# ---- the ACM rectangle: w, dw/dx, dw/dy at each corner; 12 terms of a quartic ------------------------------------------
_gx, _gw = np.polynomial.legendre.leggauss(4)
_gx, _gw = (_gx + 1) / 2, _gw / 2


def _poly(s, t):
    p = [1, s, t, s * s, s * t, t * t, s ** 3, s * s * t, s * t * t, t ** 3, s ** 3 * t, s * t ** 3]
    ps = [0, 1, 0, 2 * s, t, 0, 3 * s * s, 2 * s * t, t * t, 0, 3 * s * s * t, t ** 3]
    pt = [0, 0, 1, 0, s, 2 * t, 0, s * s, 2 * s * t, 3 * t * t, s ** 3, 3 * s * t * t]
    pss = [0, 0, 0, 2, 0, 0, 6 * s, 2 * t, 0, 0, 6 * s * t, 0]
    ptt = [0, 0, 0, 0, 0, 2, 0, 0, 2 * s, 6 * t, 0, 6 * s * t]
    pst = [0, 0, 0, 0, 1, 0, 0, 2 * s, 2 * t, 0, 3 * s * s, 3 * t * t]
    return [np.array(v, float) for v in (p, ps, pt, pss, ptt, pst)]


def _unit():
    Am = np.zeros((12, 12))
    for n, (s, t) in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
        p, ps, pt = _poly(s, t)[:3]
        Am[3 * n], Am[3 * n + 1], Am[3 * n + 2] = p, ps, pt
    Ai = np.linalg.inv(Am)
    I = dict(pp=0, ss=0, tt=0, st2=0, cross=0)
    for s, ws in zip(_gx, _gw):
        for t, wt in zip(_gx, _gw):
            p, ps, pt, pss, ptt, pst = _poly(s, t)
            w = ws * wt
            I["pp"] = I["pp"] + w * np.outer(p, p)
            I["ss"] = I["ss"] + w * np.outer(pss, pss)
            I["tt"] = I["tt"] + w * np.outer(ptt, ptt)
            I["st2"] = I["st2"] + w * np.outer(pst, pst)
            I["cross"] = I["cross"] + w * (np.outer(pss, ptt) + np.outer(ptt, pss))
    return {k: Ai.T @ v @ Ai for k, v in I.items()}


_U = _unit()


def acm(a, b, D, nu, m):
    """Stiffness and consistent mass of an a x b (m) plate rectangle: D (N m), Poisson's ratio, areal mass (kg/m2)."""
    S = np.diag([1, a, b] * 4)
    K = D * a * b * (_U["ss"] / a ** 4 + _U["tt"] / b ** 4 + nu * _U["cross"] / (a * a * b * b)
                     + 2 * (1 - nu) * _U["st2"] / (a * a * b * b))
    return S @ K @ S, S @ (m * a * b * _U["pp"]) @ S


def beam(Lb, EI, mu):
    """An Euler-Bernoulli beam element (deflection and slope at each end): stiffness and consistent mass."""
    K = EI / Lb ** 3 * np.array([[12, 6 * Lb, -12, 6 * Lb], [6 * Lb, 4 * Lb * Lb, -6 * Lb, 2 * Lb * Lb],
                                 [-12, -6 * Lb, 12, -6 * Lb], [6 * Lb, 2 * Lb * Lb, -6 * Lb, 4 * Lb * Lb]])
    M = mu * Lb / 420 * np.array([[156, 22 * Lb, 54, -13 * Lb], [22 * Lb, 4 * Lb * Lb, 13 * Lb, -3 * Lb * Lb],
                                  [54, 13 * Lb, 156, -22 * Lb], [-13 * Lb, -3 * Lb * Lb, -22 * Lb, 4 * Lb * Lb]])
    return K, M


class Model:
    """A plate on grid lines xs, ys (mm), the cells in `active` present, with beams, springs, point masses and extra
    degrees of freedom added to it."""

    def __init__(self, xs, ys, active, D, nu, m_area):
        self.xs, self.ys = np.asarray(xs, float), np.asarray(ys, float)
        self.nx, self.ny = len(xs) - 1, len(ys) - 1
        self.nn = (self.nx + 1) * (self.ny + 1)
        self.ndof = 3 * self.nn
        self.k, self.m = [], []
        self.fixed, self.extra, self.wextra = set(), [], []
        types = {}
        for i, j in zip(*np.nonzero(active)):
            types.setdefault((round(self.xs[i + 1] - self.xs[i], 6), round(self.ys[j + 1] - self.ys[j], 6)), []).append((i, j))
        for (a, b), cells in types.items():
            Ke, Me = acm(a * 1e-3, b * 1e-3, D, nu, m_area)
            c = np.array(cells)
            n = np.stack([self.node(c[:, 0], c[:, 1]), self.node(c[:, 0] + 1, c[:, 1]),
                          self.node(c[:, 0] + 1, c[:, 1] + 1), self.node(c[:, 0], c[:, 1] + 1)], 1)
            ed = (3 * n[:, :, None] + np.arange(3)[None, None, :]).reshape(len(c), 12)
            r, cc = np.repeat(ed, 12, axis=1).ravel(), np.tile(ed, (1, 12)).ravel()
            self.k.append((r, cc, np.tile(Ke.ravel(), len(c))))
            self.m.append((r, cc, np.tile(Me.ravel(), len(c))))
        used = np.zeros(self.nn, bool)
        ii, jj = np.nonzero(active)
        for di, dj in ((0, 0), (1, 0), (1, 1), (0, 1)):
            used[self.node(ii + di, jj + dj)] = True
        self.used = used

    def node(self, i, j):
        return i * (self.ny + 1) + j

    def nearest(self, x, y):
        X, Y = np.meshgrid(self.xs, self.ys, indexing="ij")
        d = (X - x) ** 2 + (Y - y) ** 2
        d[~self.used.reshape(self.nx + 1, self.ny + 1)] = 1e30
        return int(np.argmin(d))

    def within(self, x, y, r):
        X, Y = np.meshgrid(self.xs, self.ys, indexing="ij")
        return np.flatnonzero((((X - x) ** 2 + (Y - y) ** 2 <= r * r + 1e-9) & self.used.reshape(X.shape)).ravel())

    def new_dofs(self, n):
        s = self.ndof
        self.ndof += n
        self.extra += list(range(s, s + n))
        return s

    def add(self, dofs, Ke, Me=None):
        dofs = np.asarray(dofs)
        r, c = np.repeat(dofs, len(dofs)), np.tile(dofs, len(dofs))
        self.k.append((r, c, np.asarray(Ke, float).ravel()))
        if Me is not None:
            self.m.append((r, c, np.asarray(Me, float).ravel()))

    def spring(self, d1, d2, k):
        self.add([d1], [[k]]) if d2 is None else self.add([d1, d2], [[k, -k], [-k, k]])

    def mass(self, dof, kg):
        self.m.append((np.array([dof]), np.array([dof]), np.array([float(kg)])))

    def fix(self, dofs):
        self.fixed.update(int(d) for d in np.atleast_1d(dofs))

    def solve(self, n=6, fmin=1.0):
        """The lowest n modes above fmin (Hz): frequencies, shapes (all dofs), each one's share of the moving mass."""
        N = self.ndof
        mat = lambda tr: sparse.coo_matrix((np.concatenate([t[2] for t in tr]), (np.concatenate([t[0] for t in tr]),
                                                                                 np.concatenate([t[1] for t in tr]))), shape=(N, N)).tocsc()
        K, M = mat(self.k), mat(self.m)
        use = np.zeros(N, bool)
        un = np.flatnonzero(self.used)
        for k in range(3):
            use[3 * un + k] = True
        use[self.extra] = True
        use[list(self.fixed)] = False
        idx = np.flatnonzero(use)
        K, M = K[idx][:, idx], M[idx][:, idx]
        vals, vecs = spla.eigsh(K, k=n + 6, M=M, sigma=-(2 * np.pi * 2.0) ** 2, which="LM")
        o = np.argsort(vals)
        f = np.sqrt(np.maximum(vals[o], 0)) / (2 * np.pi)
        vecs = vecs[:, o]
        r = np.zeros(N)
        r[0:3 * self.nn:3] = 1.0
        r[self.wextra] = 1.0
        rr = r[idx]
        mt = float(rr @ (M @ rr))
        eff = np.array([(vecs[:, k] @ (M @ rr)) ** 2 / (vecs[:, k] @ (M @ vecs[:, k])) / mt for k in range(len(f))])
        full = np.zeros((N, len(f)))
        full[idx] = vecs
        keep = np.flatnonzero(f >= fmin)[:n]
        return f[keep], full[:, keep], eff[keep]

    def describe(self, phi):
        """Where the board moves most (x, y), and whether its two long edges move together (+1) or against each other (-1)."""
        w = phi[0:3 * self.nn:3].reshape(self.nx + 1, self.ny + 1)
        w = np.where(self.used.reshape(w.shape), w, 0.0)
        i, j = np.unravel_index(np.argmax(np.abs(w)), w.shape)
        return self.xs[i], self.ys[j], float((w * w[::-1, :]).sum() / max((w * w).sum(), 1e-30))


def lines(points, h):
    """Grid lines through every point, the intervals between them cut into equal pieces no longer than h."""
    p = sorted(set(round(float(v), 6) for v in points))
    out = [p[0]]
    for a, b in zip(p, p[1:]):
        n = max(1, int(np.ceil((b - a) / h - 1e-9)))
        out += [a + (b - a) * k / n for k in range(1, n + 1)]
    return np.array(out)


# ---- the solver against closed forms ------------------------------------------------------------------------------------
def check_ss(a=80.0, b=144.0, h=2.0, D=7.66, nu=0.14, m=4.0, nm=6):
    """A simply supported a x b plate: f = (pi/2) sqrt(D/m) ((p/a)^2 + (q/b)^2), exact."""
    xs, ys = lines([0, a], h), lines([0, b], h)
    Mo = Model(xs, ys, np.ones((len(xs) - 1, len(ys) - 1), bool), D, nu, m)
    for i in range(Mo.nx + 1):
        for j in range(Mo.ny + 1):
            n = Mo.node(i, j)
            if i in (0, Mo.nx) or j in (0, Mo.ny):
                Mo.fix(3 * n)
                if i in (0, Mo.nx):
                    Mo.fix(3 * n + 2)          # w = 0 along the edge x = const, so dw/dy = 0 on it
                if j in (0, Mo.ny):
                    Mo.fix(3 * n + 1)
    f = Mo.solve(nm)[0]
    ex = sorted((np.pi / 2) * np.sqrt(D / m) * ((p / (a * 1e-3)) ** 2 + (q / (b * 1e-3)) ** 2)
                for p in range(1, 6) for q in range(1, 8))[:nm]
    return f, np.array(ex)


def check_square(h=2.0, corners=False, a=100.0, D=7.66, nu=0.3, m=4.0, nm=4):
    """A free square plate, or one held at its four corners: omega a^2 sqrt(m/D), against Leissa's tables (nu 0.3)."""
    xs = lines([0, a], h)
    Mo = Model(xs, xs, np.ones((len(xs) - 1, len(xs) - 1), bool), D, nu, m)
    if corners:
        for i in (0, Mo.nx):
            for j in (0, Mo.ny):
                Mo.fix(3 * Mo.node(i, j))
    f = Mo.solve(nm)[0]
    return 2 * np.pi * f * (a * 1e-3) ** 2 * np.sqrt(m / D)


# ---- the cover, from its STLs -----------------------------------------------------------------------------------------------
def load_stl(path):
    data = open(path, "rb").read()
    if data[:5] == b"solid" and b"facet" in data[:400]:
        v = np.array(re.findall(rb"vertex\s+(\S+)\s+(\S+)\s+(\S+)", data), dtype=float).reshape(-1, 3, 3)
    else:
        n = struct.unpack("<I", data[80:84])[0]
        rec = np.frombuffer(data[84:84 + 50 * n], dtype=np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]))
        v = rec["v"].astype(float)
    v[:, :, 1] *= -1.0               # cover.scad mirrors y: back to the board's frame
    return v


def sections(v, ycs, x0, x1, dx=0.2):
    """The solid cut at each station y: for each column of width dx across x, the (length, first moment, second moment)
    of what the cut holds along z (mm, mm2, mm3).  Even-odd along z, from the triangles the plane crosses."""
    ymin, ymax = v[:, :, 1].min(1), v[:, :, 1].max(1)
    cols = np.arange(x0 + dx / 2, x1, dx)
    out = np.zeros((len(ycs), len(cols), 3))
    for s, yc in enumerate(ycs):
        t = v[(ymin < yc) & (ymax > yc)]
        if len(t) == 0:
            continue
        cr, X, Z = [], [], []
        for e0, e1 in ((0, 1), (1, 2), (2, 0)):
            p, q = t[:, e0], t[:, e1]
            c = (p[:, 1] - yc) * (q[:, 1] - yc) < 0
            u = np.where(c, (yc - p[:, 1]) / np.where(c, q[:, 1] - p[:, 1], 1.0), 0.0)
            cr.append(c); X.append(p[:, 0] + u * (q[:, 0] - p[:, 0])); Z.append(p[:, 2] + u * (q[:, 2] - p[:, 2]))
        cr, X, Z = np.stack(cr, 1), np.stack(X, 1), np.stack(Z, 1)
        ok = cr.sum(1) == 2
        cr, X, Z = cr[ok], X[ok], Z[ok]
        o = np.argsort(~cr, axis=1, kind="stable")[:, :2]
        r = np.arange(len(cr))
        xa, xb, za, zb = X[r, o[:, 0]], X[r, o[:, 1]], Z[r, o[:, 0]], Z[r, o[:, 1]]
        lo, hi = np.minimum(xa, xb), np.maximum(xa, xb)
        for c, xc in enumerate(cols):
            m = (lo <= xc) & (hi > xc)
            if not m.any():
                continue
            z = np.sort(za[m] + (xc - xa[m]) / (xb[m] - xa[m]) * (zb[m] - za[m]))
            if len(z) % 2:
                continue
            z0, z1 = z[0::2], z[1::2]
            out[s, c] = ((z1 - z0).sum(), ((z1 ** 2 - z0 ** 2) / 2).sum(), ((z1 ** 3 - z0 ** 3) / 3).sum())
    return cols, out


def side_props(cols, sec, dx, b_eff):
    """Per station and side (0: x < W/2; 1: the other): that half's area (mm2), and the second moment (mm4), about its
    own centroid, of what lies within b_eff of that side's board edge."""
    Aa, I = np.zeros((sec.shape[0], 2)), np.zeros((sec.shape[0], 2))
    for s, m_all, m_eff in ((0, cols < W / 2, cols < b_eff), (1, cols >= W / 2, cols > W - b_eff)):
        Aa[:, s] = sec[:, m_all, 0].sum(1) * dx
        a = sec[:, m_eff, 0].sum(1) * dx
        m1, m2 = sec[:, m_eff, 1].sum(1) * dx, sec[:, m_eff, 2].sum(1) * dx
        zc = np.where(a > 0, m1 / np.where(a > 0, a, 1), 0)
        I[:, s] = np.maximum(m2 - a * zc ** 2, 0)
    return Aa, I


def volume(v):
    return abs(float(np.einsum("ij,ij->i", v[:, 0], np.cross(v[:, 1], v[:, 2])).sum() / 6.0))


_CACHE = {}


def cover_sections(yc):
    key = (len(yc), float(yc[0]), float(yc[-1]))
    if key not in _CACHE:
        top = load_stl(os.path.join(HERE, "cover_top.stl"))
        bot = load_stl(os.path.join(HERE, "cover_bottom.stl"))
        dx = 0.2
        cols, st = sections(top, yc + 0.0137, -2.0, W + 2.0, dx)      # 0.0137: off every face that lies on a grid line
        _, sb = sections(bot, yc + 0.0137, -2.0, W + 2.0, dx)
        _CACHE[key] = (cols, st, sb, dx, volume(top), volume(bot), float(top[:, :, 1].min()), float(top[:, :, 1].max()))
    return _CACHE[key]


_PARTS = None


def part_masses(a):
    """(x, y, g) for every part of the placement."""
    global _PARTS
    if _PARTS is None:
        _PARTS = MP.parts()
    out = []
    for r, p in _PARTS.items():
        if p["fp"] in MASS_FP:
            out.append((p["x"], p["y"], MASS_FP[p["fp"]][0] + (MASS_FP[p["fp"]][1] if a["plugs"] else 0.0)))
            continue
        for b in p["boxes"]:
            if b[5] <= 0.0 and b[2] >= -MP.T:
                continue                     # a pin inside the board
            out.append(((b[0] + b[3]) / 2, (b[1] + b[4]) / 2, (b[3] - b[0]) * (b[4] - b[1]) * (b[5] - b[2]) / 1000.0 * a["rho_part"]))
    return out


# ---- one case -------------------------------------------------------------------------------------------------------------------
def build(a, support="pin", cover=None, ledge="ties", props=(), seat=False, lugs=False):
    """support: "pin" or "pad".  cover: None, "mass" (dead mass on the edges) or "beam".  ledge (cover "beam"): "full",
    "ties" or "none".  props: [(x, y), ...].  seat: the ledge beside each prop closed.  lugs: the pod's top shell tied
    to its four mounting screws."""
    h = a["h"]
    px = [0, W] + [v for b in O.COLD_BRIDGES + O.SMA_BRIDGES for v in b] + [x for x, y in O.HOLES]
    py = [Y_TOP, L, O.COLD_SLOT_Y, O.COLD_SLOT_Y + O.SLOT_W, O.SMA_SLOT_Y, O.SMA_SLOT_Y + O.SLOT_W] + [y for x, y in O.HOLES]
    if not ECP5:
        px += [O.TONGUE[0], O.TONGUE[1]]
        py += [O.TONGUE[2]]
    px += [W - v for v in px]                                      # the same lines mirrored: a symmetric grid
    xs, ys = lines(px, h), lines(py, h)
    xc, yc = (xs[:-1] + xs[1:]) / 2, (ys[:-1] + ys[1:]) / 2
    act = np.ones((len(xc), len(yc)), bool)
    for (x0, y0, x1, y1) in list(O.CUTAWAY) + list(O.SLOTS):
        act[np.ix_((xc > x0) & (xc < x1), (yc > y0) & (yc < y1))] = False
    D = a["E"] * a["t"] ** 3 / (12 * (1 - a["nu"] ** 2))
    Mo = Model(xs, ys, act, D, a["nu"], a["m_base"] * a["mass_scale"])
    dy = np.diff(ys)
    info = dict(D=D, board_g=a["m_base"] * float(np.diff(xs) @ act.astype(float) @ dy) * 1e-3, nodes=int(Mo.used.sum()))
    pm = part_masses(a)
    info["parts_g"] = sum(g for _, _, g in pm)
    for x, y, g in pm:
        Mo.mass(3 * Mo.nearest(min(max(x, 0), W), min(max(y, Y_TOP), L)), g * 1e-3 * a["mass_scale"])
    for (x, y), r in zip(O.HOLES, R_PAD):
        Mo.fix(3 * Mo.nearest(x, y) if support == "pin" else 3 * Mo.within(x, y, r))
    if not cover:
        return Mo, info
    cols, st, sb, dx, vt, vb, y0c, y1c = cover_sections(yc)
    At, It = side_props(cols, st, dx, a["b_eff"])
    Ab, Ib = side_props(cols, sb, dx, a["b_eff"])
    mu = (At + Ab) * 1e-6 * a["rho_petg"] * 1e3                    # kg/m, each side
    has = (It + Ib).sum(1) > 50.0                                  # mm4: where the side walls run (not the pod's lugs)
    zone = (yc > O.ZONE[2]) & (yc < O.ZONE[3])
    mu[zone] += EXTRA_G * 1e-3 / 2 / (dy[zone].sum() * 1e-3)
    EI = a["E_petg"] * (It + Ib) * 1e-12                           # N m2, each side
    jm = int(np.argmin(np.abs(yc - 80.0)))
    jj = np.flatnonzero(has)
    j0, j1 = int(jj[0]), int(jj[-1]) + 1                           # the beams' nodes: grid lines j0 .. j1
    info.update(shells_g=(vt + vb) * 1e-3 * a["rho_petg"], cover_on_board_g=float((mu.sum(1) * dy * 1e-3)[has].sum()) * 1e3,
                I_top=It[jm].mean(), I_bot=Ib[jm].mean(), EI_mid=EI[jm].mean(), EI_min=float(EI[has].min()),
                cover_y=(max(float(ys[j0]), Y_TOP), min(float(ys[j1]), L)))   # the walls' run (the STLs' extent: the
                                                                               # pod's lugs reach the holes)
    edge = ((0, 0), (1, Mo.nx))
    if cover == "mass":
        for s, i in edge:
            for j in jj:
                for jn in (j, j + 1):
                    Mo.mass(3 * Mo.nearest(xs[i], ys[jn]), mu[j, s] * dy[j] * 1e-3 / 2)
        return Mo, info
    nb = j1 - j0 + 1
    base = Mo.new_dofs(4 * nb)
    bd = lambda s, j: base + 2 * (s * nb + (j - j0))               # the beam's deflection dof (its slope: + 1)
    jy = lambda y: min(max(int(np.argmin(np.abs(ys - y))), j0), j1)
    Mo.wextra = [bd(s, j) for s in (0, 1) for j in range(j0, j1 + 1)]
    for s in (0, 1):
        for j in jj:
            Ke, Me = beam(dy[j] * 1e-3, max(EI[j, s], 1e-6), mu[j, s])
            Mo.add([bd(s, j), bd(s, j) + 1, bd(s, j + 1), bd(s, j + 1) + 1], Ke, Me)
    ties = scad("TIES", [])
    closed = [(s, t) for t in ties for s in (0, 1)] if ledge == "ties" else []
    if seat:
        closed += [(0 if x < W / 2 else 1, y) for x, y in props]
    for s, i in edge:
        for j in range(j0, j1 + 1):
            n = Mo.node(i, j)
            if not Mo.used[n]:
                continue
            if ledge == "full" or any(ss == s and abs(ys[j] - t) <= 2.5 for ss, t in closed):
                trib = (dy[j - 1] if j > j0 else 0) / 2 + (dy[j] if j < j1 else 0) / 2
                Mo.spring(3 * n, bd(s, j), a["k_ledge"] * trib * 1e-3)
    if ECP5:                                                       # the cover's own six screws
        for (x, y) in O.HOLES:
            s = 0 if x < W / 2 else 1
            Mo.fix(bd(s, jy(y))) if (x < 8 or x > W - 8) else Mo.spring(bd(s, jy(y)), None, a["k_end"])
    elif lugs:
        for (x, y) in O.HOLES:
            Mo.spring(bd(0 if x < W / 2 else 1, jy(y)), None, a["k_end"])
    for (x, y) in props:
        Mo.spring(3 * Mo.nearest(x, y), bd(0 if x < W / 2 else 1, jy(y)), a["k_pad"])
    return Mo, info


def run(a, n=4, **kw):
    Mo, info = build(a, **kw)
    f, phi, eff = Mo.solve(n)
    rows = []
    for k in range(len(f)):
        x, y, sym = Mo.describe(phi[:, k])
        rows.append((float(f[k]), "bend" if sym > 0.5 else ("twist" if sym < -0.5 else "mixed"), x, y, float(eff[k])))
    return rows, info


def fmt(rows, n=4):
    return "  ".join("%6.1f %-5s(%2.0f,%4.0f)" % r[:4] for r in rows[:n])


# ---- the report ---------------------------------------------------------------------------------------------------------------------
def supports():
    """cover.scad's props (if `props` is on) and whether the pod's lugs are fitted."""
    P = [(p[0], p[1]) for p in (scad("PROPS") or [])] if scad("props", True) else []
    return P, bool(scad("lugs", False)) and not ECP5


def case_list(P, lugs):
    """The report's cases, the supported ones, and the three of those that are the cover as built."""
    cases = [("bare board, no cover", dict())]
    cases.append(("cover as dead mass on the edges (the review's assumption)", dict(cover="mass")))
    if ECP5:
        cases.append(("cover, no supports, the board loose in every ledge", dict(cover="beam", ledge="none")))
    cases.append(("cover, no supports, gripped only at the zip ties", dict(cover="beam", ledge="ties")))
    cases.append(("cover, no supports, every ledge firm (best case)", dict(cover="beam", ledge="full")))
    sup = []
    if P:
        nm = "props" + (" and lugs" if lugs else "")
        sup.append(("with the %s: pads only, the ledges loose" % nm, dict(cover="beam", ledge="none", props=P, lugs=lugs)))
        sup.append(("with the %s: pads, ledge closed beside each" % nm, dict(cover="beam", ledge="none", props=P, seat=True, lugs=lugs)))
        sup.append(("with the %s, and gripped at the zip ties" % nm, dict(cover="beam", ledge="ties", props=P, seat=True, lugs=lugs)))
        if lugs:
            sup.append(("props only, no lugs, gripped at the zip ties", dict(cover="beam", ledge="ties", props=P, seat=True)))
            sup.append(("lugs only, no props, gripped at the zip ties", dict(cover="beam", ledge="ties", lugs=True)))
    built = sup[:3] if sup else [c for c in cases if c[1].get("ledge") == "ties"]
    return cases, sup, built


def imu_parts():
    """(ref, x, y) of the board's IMU (an LSM6DSO), for the tap test: it is under the cover."""
    global _PARTS
    if _PARTS is None:
        _PARTS = MP.parts()
    return [(r, p["x"], p["y"]) for r, p in sorted(_PARTS.items()) if "LSM6" in str(p.get("value", ""))]


def figure(path, panels, title):
    """The first mode's shape over the outline for each (label, kw, support) of panels, side by side: the deflection
    relative to the antinode's, the holes, props, lugs and zip ties marked, the antinode (where to tap) and the IMU."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm
    from matplotlib.lines import Line2D
    from matplotlib.patches import Polygon, Rectangle
    cmap = LinearSegmentedColormap.from_list("bend", ["#184f95", "#86b6ef", "#f0efec", "#f0a3a2", "#b42b2b"])
    imu = imu_parts()
    span = L - Y_TOP
    fig, axs = plt.subplots(1, len(panels), figsize=(3.4 * len(panels) + 1.4, 1.25 + 4.2 * span / 155.5), squeeze=False)
    fig.patch.set_facecolor("white")
    notes = []
    for ax, (label, kw, s) in zip(axs[0], panels):
        Mo, info = build(A, support=s, **kw)
        f, phi, _ = Mo.solve(1)
        w = phi[0:3 * Mo.nn:3, 0].reshape(Mo.nx + 1, Mo.ny + 1)
        used = Mo.used.reshape(w.shape)
        k = np.unravel_index(np.argmax(np.where(used, np.abs(w), 0.0)), w.shape)
        w = np.ma.masked_where(~used, w / w[k])
        X, Y = np.meshgrid(Mo.xs, Mo.ys, indexing="ij")
        cs = ax.contourf(X, Y, w, levels=np.linspace(-0.25, 1.0, 26), cmap=cmap, extend="min",
                         norm=TwoSlopeNorm(vmin=-0.25, vcenter=0.0, vmax=1.0))
        ax.contour(X, Y, w, levels=[0.25, 0.5, 0.75, 0.9], colors="#3d3d3a", linewidths=0.5)
        for (x0, y0, x1, y1) in list(O.CUTAWAY) + list(O.SLOTS):
            ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fc="white", ec="#8a8a86", lw=0.5))
        ax.add_patch(Polygon(O.OUTLINE, closed=True, fill=False, ec="#2b2b29", lw=1.0))
        if kw.get("cover"):
            c0, c1 = info["cover_y"]
            ax.add_patch(Rectangle((-2.5, c0), W + 5, c1 - c0, fill=False, ec="#6b6b67", lw=0.9, ls=(0, (4, 2))))
            for t in scad("TIES", []):
                ax.plot([-4, W + 4], [t, t], color="#6b6b67", lw=1.6, ls=(0, (1, 1.5)))
        hx, hy = zip(*O.HOLES)
        ax.plot(hx, hy, "o", ms=8 if s == "pad" else 6, mfc="#2b2b29" if s == "pad" else "white", mec="#2b2b29", mew=1.2)
        if kw.get("lugs"):
            ax.plot(hx, hy, "s", ms=12, mfc="none", mec="#2b2b29", mew=1.0)
        for (x, y) in kw.get("props", ()):
            ax.plot(x, y, "^", ms=9, mfc="#f0efec", mec="#2b2b29", mew=1.2)
        xa, ya = float(X[k]), float(Y[k])
        ax.plot(xa, ya, "X", ms=11, mfc="#2b2b29", mec="white", mew=1.0)
        for r, x, y in imu:
            ax.plot(x, y, "D", ms=6, mfc="white", mec="#2b2b29", mew=1.2)
            i, j = int(np.argmin(np.abs(Mo.xs - x))), int(np.argmin(np.abs(Mo.ys - y)))
            notes.append("%s: %s at %.0f %% of the antinode" % (label.split(",")[0], r, 100 * abs(float(w[i, j]))))
        ax.set_title("%s\nholes %s: %.0f Hz" % (textwrap.fill(label, 34), "pinned" if s == "pin" else "clamped", f[0]),
                     fontsize=9)
        ax.set_aspect("equal")
        ax.set_xlim(-7, W + 7)
        ax.set_ylim(L + 7, Y_TOP - 7)
        ax.set_xlabel("x, mm", fontsize=8)
        ax.tick_params(labelsize=7)
        ax.text(xa + 3, ya - 3, "tap", fontsize=8, color="#2b2b29")
    axs[0][0].set_ylabel("y, mm (down the board)", fontsize=8)
    fig.subplots_adjust(left=0.09, right=0.85, top=1 - 1.0 / fig.get_figheight(), bottom=0.8 / fig.get_figheight(), wspace=0.12)
    cb = fig.colorbar(cs, cax=fig.add_axes([0.89, 0.3, 0.018, 0.4]), ticks=[-0.25, 0, 0.25, 0.5, 0.75, 1])
    cb.set_label("deflection / the antinode's", fontsize=8)
    cb.ax.tick_params(labelsize=7)
    h = [Line2D([], [], ls="none", marker="o", mfc="white", mec="#2b2b29", label="screw, pinned"),
         Line2D([], [], ls="none", marker="o", mfc="#2b2b29", mec="#2b2b29", label="screw, clamped pad")]
    if any(p[1].get("lugs") for p in panels):
        h.append(Line2D([], [], ls="none", marker="s", ms=10, mfc="none", mec="#2b2b29", label="lug on the screw"))
    if any(p[1].get("props") for p in panels):
        h.append(Line2D([], [], ls="none", marker="^", mfc="#f0efec", mec="#2b2b29", label="prop (silicone pad)"))
    h += [Line2D([], [], color="#6b6b67", lw=1.6, ls=(0, (1, 1.5)), label="zip tie"),
          Line2D([], [], color="#6b6b67", lw=0.9, ls=(0, (4, 2)), label="cover"),
          Line2D([], [], ls="none", marker="X", ms=9, mfc="#2b2b29", mec="white", label="antinode: tap here")]
    if imu:
        h.append(Line2D([], [], ls="none", marker="D", mfc="white", mec="#2b2b29", label="IMU (%s)" % ", ".join(r for r, _, _ in imu)))
    fig.legend(handles=h, loc="lower center", ncol=4, fontsize=7.5, frameon=False)
    fig.suptitle(title, fontsize=10)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fig.savefig(path, dpi=110)
    plt.close(fig)
    return notes


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--figure", action="store_true", help="write only docs/images/mech/modes_first.png")
    ap.add_argument("--out", default=os.path.join(HERE, "modes.txt"))
    arg = ap.parse_args()
    t0 = time.time()
    P, lugs = supports()
    cases, sup, built = case_list(P, lugs)
    if arg.figure:
        r = {(n, s): run(A, n=1, support=s, **kw)[0][0][0] for n, kw in built for s in ("pin", "pad")}
        lo = min(built, key=lambda c: r[(c[0], "pin")])
        hi = max(built, key=lambda c: r[(c[0], "pad")])
        path = os.path.join(ROOT, "docs", "images", "mech", "modes_first.png")
        notes = figure(path, [(lo[0], lo[1], "pin"), (hi[0], hi[1], "pad")],
                       "%s: the first bending mode, the cover on as built:\n%.0f to %.0f Hz (a model, not a measurement)"
                       % (NAME, r[(lo[0], "pin")], r[(hi[0], "pad")]))
        print("wrote %s (%.0f kB)" % (os.path.relpath(path, ROOT), os.path.getsize(path) / 1e3))
        for n in notes:
            print("  " + n)
        return
    out = []
    say = out.append
    say("mech/modes.py: %s, the first bending modes.  A model, not a measurement: %s has the tap test."
        % (NAME, "mech/README.md" if ECP5 else "docs/BRINGUP.md phase 7"))
    say("Placement %s; cover from mech/cover_top.stl and cover_bottom.stl; supports from mech/cover.scad."
        % os.path.relpath(MP.PLACEMENT, ROOT))
    say("")
    say("THE SOLVER AGAINST CLOSED FORMS")
    for h in (2.0, 1.0):
        f, ex = check_ss(h=h)
        say("  simply supported 80 x 144 mm plate, %.0f mm grid: modes %s Hz; exact %s Hz; worst error %.3f %%"
            % (h, " ".join("%.1f" % v for v in f), " ".join("%.1f" % v for v in ex), 100 * np.max(np.abs(f / ex - 1))))
    lf, lc = check_square(), check_square(corners=True)
    say("  free square plate (Poisson 0.3), 2 mm grid: omega a2 sqrt(m/D) = %s; Leissa's tables: 13.47, 19.60, 24.27, 34.80"
        % ", ".join("%.2f" % v for v in lf))
    say("  the same held at its four corners:          %s; Leissa's tables: 7.12, 15.77, 15.77, 19.60"
        % ", ".join("%.2f" % v for v in lc))
    say("  (The second and third lines test free edges and point supports, which the board model relies on. Leissa's")
    say("  figures are quoted from memory of NASA SP-160, so treat those two as a cross-check, not a proof.)")

    res = {}
    info = {}
    for name, kw in cases + sup:
        for s in ("pin", "pad"):
            res[(name, s)], i = run(A, support=s, **kw)
            info.update(i)
    say("")
    say("WHAT WENT IN (assumed unless it says otherwise)")
    say("  Board: plate stiffness D %.2f N m (E %.0f GPa, Poisson %.2f, %.1f mm). Laminate, copper, mask and solder %.2f kg/m2,"
        % (info["D"], A["E"] / 1e9, A["nu"], A["t"] * 1e3, A["m_base"]))
    say("  %.1f g over the outline; the placement's %d parts %.1f g, of which the jacks with their cables' plugs %.1f g."
        % (info["board_g"], len(_PARTS), info["parts_g"],
           sum(sum(MASS_FP[p["fp"]]) for p in _PARTS.values() if p["fp"].startswith("SMA_"))))
    say("  Mounting holes (gen/outline.py): %s." % ", ".join("(%.1f, %.1f)" % h for h in O.HOLES))
    say("  Pinned: one node held at each hole. Clamped pad: every node within %s mm of it held."
        % "/".join("%.1f" % r for r in sorted(set(R_PAD), reverse=True)))
    say("  Cover: the two shells %.1f g (their STLs, PETG at %.2f g/cm3), foams and caps %.1f g; %.1f g of it along the board,"
        % (info["shells_g"], A["rho_petg"], EXTRA_G, info["cover_on_board_g"]))
    say("  y %.1f to %.1f mm. Each side as a beam at y 80: top shell %.0f mm4, bottom shell %.0f mm4 (each about its own"
        % (info["cover_y"][0], info["cover_y"][1], info["I_top"], info["I_bot"]))
    say("  centroid, the wall with %.0f mm of roof or floor), so EI %.2f N m2 a side at E %.1f GPa; the least along it %.2f."
        % (A["b_eff"], info["EI_mid"], A["E_petg"] / 1e9, info["EI_min"]))
    say("  For scale, the board's own D x 80 mm is %.2f N m2." % (info["D"] * W * 1e-3))
    say("  Zip ties at y %s. %s" % (", ".join("%g" % t for t in scad("TIES", [])),
                                    "The cover is also held at the six screws: fixed at the four by the side walls, through "
                                    "%.0f kN/m at each of the far end's two." % (A["k_end"] / 1e3) if ECP5 else
                                    "The cover is held by nothing but the board, unless the lugs are fitted."))
    if P:
        say("  Props (cover.scad PROPS): %s; each a spring of %.0f kN/m (the silicone pad)%s."
            % (", ".join("(%.2f, %.2f)" % p for p in P), A["k_pad"] / 1e3,
               "; each lug %.0f kN/m to ground" % (A["k_end"] / 1e3) if lugs else ""))
    say("")
    say("THE MODES, Hz (2 mm grid).  Each: frequency, bend (the long edges move together) or twist (against each other),")
    say("and where the board moves most (x, y).  First with every hole a pin, then with every hole a clamped pad.")
    for name, kw in cases + sup:
        say("  %s" % name)
        say("      pinned:  %s" % fmt(res[(name, "pin")]))
        say("      clamped: %s" % fmt(res[(name, "pad")]))
    say("")
    say("THE FIRST MODE IN BRIEF, Hz (pinned to clamped)")
    for name, kw in cases + sup:
        say("  %-58s %5.0f to %3.0f" % (name, res[(name, "pin")][0][0], res[(name, "pad")][0][0]))
    lo = min(built, key=lambda c: res[(c[0], "pin")][0][0])
    hi = max(built, key=lambda c: res[(c[0], "pad")][0][0])
    say("  AS BUILT (the supports as cover.scad draws them: %s; the %d rows that carry them): %.0f to %.0f Hz,"
        % ("the props" + (" and the lugs" if lugs else "") if P else "none", len(built),
           res[(lo[0], "pin")][0][0], res[(hi[0], "pad")][0][0]))
    say("  the least \"%s\" with the holes pinned. A mid-span support is due under 100 Hz (DECISIONS B7)." % lo[0])
    Dn = info["D"]
    span = (max(y for x, y in O.HOLES) - sorted(set(y for x, y in O.HOLES))[-2]) * 1e-3
    yh = sorted(set(y for x, y in O.HOLES))[-2:]
    jacks = sum(sum(MASS_FP[p["fp"]]) for p in _PARTS.values()                 # the jacks at the supports: left out
                if p["fp"].startswith("SMA_") and min(abs(p["y"] - y) for y in yh) < 10.0)
    mb = (info["board_g"] + info["parts_g"] - jacks) * 1e-3 / (info["board_g"] * 1e-3 / A["m_base"])
    mc = info["cover_on_board_g"] * 1e-3 / (W * 1e-3 * (info["cover_y"][1] - info["cover_y"][0]) * 1e-3)
    say("  For comparison, a strip on two line supports %.1f mm apart, f = (pi/2) sqrt(D/m) / span2: bare %.0f Hz (%.1f kg/m2,"
        % (span * 1e3, np.pi / 2 * np.sqrt(Dn / mb) / span ** 2, mb))
    say("  the board and its parts spread evenly, less the %.0f g of jacks and plugs within 10 mm of a support line)," % jacks)
    say("  with the cover as dead mass %.0f Hz (%.1f kg/m2). The review's figure was 64 Hz (D 8.3 N m, 11.6 kg/m2)."
        % (np.pi / 2 * np.sqrt(Dn / (mb + mc)) / span ** 2, mb + mc))

    if not arg.quick:
        say("")
        say("SENSITIVITY OF THE FIRST MODE, Hz (pinned / clamped), one assumption changed at a time")
        heads = [("bare board", dict()), ("cover as dead mass", dict(cover="mass")),
                 ("cover, gripped at the ties", dict(cover="beam", ledge="ties"))]
        if P:
            heads.append(("with the supports, pads only", dict(cover="beam", ledge="none", props=P, lugs=lugs)))
        var = [("as above", {}),
               ("board and parts 20 % heavier", dict(mass_scale=1.2)), ("board and parts 20 % lighter", dict(mass_scale=0.8)),
               ("no cable plugs on the jacks", dict(plugs=False)),
               ("FR-4 at 17 GPa", dict(E=17e9)), ("FR-4 at 27 GPa", dict(E=27e9)),
               ("PETG at 0.8 GPa", dict(E_petg=0.8e9)), ("PETG at 2.1 GPa", dict(E_petg=2.1e9)),
               ("flange 5 mm, not 15", dict(b_eff=5.0)),
               ("%s half as stiff" % ("far-end path" if ECP5 else "lugs"), dict(k_end=A["k_end"] / 2)),
               ("%s twice as stiff" % ("far-end path" if ECP5 else "lugs"), dict(k_end=A["k_end"] * 2)),
               ("pads half as stiff", dict(k_pad=A["k_pad"] / 2)), ("pads twice as stiff", dict(k_pad=A["k_pad"] * 2))]
        say("  %-30s %s" % ("", "".join("%-30s" % h[0] for h in heads)))
        for vn, dv in var:
            cells = []
            for hn, kw in heads:
                touches = (not dv) or any(k in ("mass_scale", "plugs", "E") for k in dv) or \
                    (kw.get("cover") == "beam" and any(k in ("E_petg", "b_eff") for k in dv)) or \
                    (kw.get("cover") == "beam" and "k_end" in dv and (ECP5 or kw.get("lugs"))) or (kw.get("props") and "k_pad" in dv)
                if not touches:
                    cells.append("%-30s" % "   -")
                    continue
                a = dict(A, **dv)
                cells.append("%-30s" % ("%5.0f / %3.0f" % (run(a, n=1, support="pin", **kw)[0][0][0],
                                                          run(a, n=1, support="pad", **kw)[0][0][0])))
            say("  %-30s %s" % (vn, "".join(cells)))
        say("")
        say("THE GRID: the first mode on a 1 mm grid against the 2 mm grid above, Hz (pinned / clamped)")
        a1 = dict(A, h=1.0)
        for hn, kw in heads[:1] + heads[2:]:
            r = [run(a, n=1, support=s, **kw)[0][0][0] for a in (A, a1) for s in ("pin", "pad")]
            say("  %-30s 2 mm: %5.1f / %5.1f    1 mm: %5.1f / %5.1f" % (hn, r[0], r[1], r[2], r[3]))
        say("  (A finer grid puts more nodes under each clamped pad and resolves the stress round each pin, so the two move")
        say("  a little in opposite directions. Neither shift matters beside the spread between pinned and clamped.)")
    say("")
    say("(%.0f s on one core.)" % (time.time() - t0))
    txt = "\n".join(out) + "\n"
    open(arg.out, "w").write(txt)
    sys.stdout.write(txt)


if __name__ == "__main__":
    main()
