#!/usr/bin/env python3
"""em_region.py - a window of the routed board as an openEMS model (docs/SIMULATION_PLAN.md section 2, items 2 and 5).

Everything copper in the window, on all six layers (JLC06161H-7628, rf_lines.STACK6; an eight-layer board on its own
JLC08161H-7628 planes, P31: Region reads the board's copper layer count, sim/em_lib/stacks.for_board), as zero-thickness PEC sheets:
the tracks, the pads of every footprint (on its side; through-hole pads on both), the zone fills (KiCad's filled
polygons), and the vias as one-cell PEC posts through the board.  7628 (er 4.4, tan d 0.02 as a fixed conductivity at
6 GHz) between the layers; air above and below to the cover's roofs (mech/cover.scad: PETG, 7.0 mm inside above the
board and 5.0 mm below, 1.6 mm walls; not conductive, so a dielectric slab, er 2.7).

The domain, from the inside out (S2b, 2026-11-26; the S2 version went unstable, PATH_MODEL.md section 11.8):
- the window, meshed at dxy;
- a buffer (margin, 2 mm) where the board's copper carries on as laid, vias and pads included, and the mesh grades up
  to the PML's cell (ratio <= 1.3);
- PML_8 on all six sides.  In the side PMLs only copper that is uniform along the PML's normal: what crosses the
  buffer's outer edge (the planes, and any track crossing it) is extruded straight out through the PML; no via, pad,
  track end or fill edge lies in a PML.  The 7628 and the roofs are full-width slabs, so uniform there too.  The top
  and bottom PMLs are in air, beyond the roofs.
- The pulse is DC-free (sine carrier), so no static charge is left in the model for a PML to integrate.
- openEMS's default time step.

Parts are not in the model, only their pads.  A model names, by (ref, pad[, ground layer]):
- ports:  50 ohm lumped ports from the pad down to its ground layer (In1 for F.Cu parts, In4 for B.Cu, In6 on an
          eight-layer board; one excited per run);
- terms:  50 ohm lumped resistors (plain R, parallel type), the same way (a removed part's signal pads, so the copper
          on either side of it ends matched);
- shorts: pairs of pads joined by a PEC strip (a decoupling capacitor at RF).
Every port and termination must lie in the window, and both its ends are checked to land on copper (info["ends"]).
Copper is zero thickness, so a 0.29 mm line comes out a few ohms high (sim/em_stubs: 59 against 53 ohm with 35 um):
right for coupling to about 1 dB, not for impedance.

    from em_region import Region
    R = Region(board, (x0, y0, x1, y1), ports=[...], terms=[...], shorts=[...], cans=[...])
    R.run(excite=k, threads=5, tag="...")      # writes sim/em_region/out/<tag>_p<k>.npz (f, S[:, k-1] column)
"""
import json
import math
import os
import shutil
import sys
import tempfile
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import extract_rf as X          # noqa: E402
import rf_lines                 # noqa: E402

OUT = os.path.join(HERE, "em_region", "out")
S6 = rf_lines.STACK6
# z of each copper plane, mm, B.Cu at 0 (zero-thickness copper, the dielectrics at their nominal thickness)
Z = {}
Z["B.Cu"] = 0.0
Z["In4.Cu"] = Z["B.Cu"] + S6["prepreg_top"]
Z["In3.Cu"] = Z["In4.Cu"] + S6["core"]
Z["In2.Cu"] = Z["In3.Cu"] + S6["prepreg_mid"]
Z["In1.Cu"] = Z["In2.Cu"] + S6["core"]
Z["F.Cu"] = Z["In1.Cu"] + S6["prepreg_top"]
LAYERS = ["F.Cu", "In1.Cu", "In2.Cu", "In3.Cu", "In4.Cu", "B.Cu"]
STACK6 = "JLC06161H-7628"


def stack_of(board):
    """(name, Z, LAYERS) for a board file (P31; S4): its own copper layer count picks the stack; six layers keep this
    module's Z and LAYERS exactly."""
    sys.path.insert(0, os.path.join(HERE, "em_lib"))
    import stacks
    name = stacks.for_board(board)
    if name == STACK6:
        return name, Z, LAYERS
    return name, stacks.inner_planes_z(name), stacks.copper(name)


ER, TAND, F_KAPPA = rf_lines.ER, 0.02, 6.0e9
EPS0 = 8.854187817e-12
COVER_TOP, COVER_BOT, COVER_T, COVER_ER = 7.0, 5.0, 1.6, 2.7
NPML = 8
RATIO = 1.3                       # neighbouring cells differ by at most this
D_PML = 0.4                       # the side PMLs' cell, mm
DZ_PML = 0.6                      # the top and bottom PMLs' cell, mm
DZ_AIR = 0.8                      # the largest air cell, mm (lambda/30 at 12 GHz)
AIR_GAP = 1.0                     # air between a roof and its PML, mm
PULSE = (6.0e9, 6.0e9)            # f0, fc of the DC-free Gaussian: 0.5-12 GHz within 23 dB of its peak
EXTRUDE = True                    # the copper crossing the buffer's edge runs on through the side PMLs (False: it ends
                                  # at the PMLs' inner face, as sim/em_lib/em3d.py does)


def _poly_track(s):
    (ax, ay), (bx, by), w = s["a"], s["b"], s["w"]
    dx, dy = bx - ax, by - ay
    L = math.hypot(dx, dy)
    if L < 1e-9:
        ux, uy = 1.0, 0.0
    else:
        ux, uy = dx / L, dy / L
    nx, ny = -uy * w / 2, ux * w / 2
    ex, ey = ux * w / 2, uy * w / 2                       # square ends, as long as the round ones reach
    return np.array([(ax - ex + nx, ay - ey + ny), (bx + ex + nx, by + ey + ny), (bx + ex - nx, by + ey - ny),
                     (ax - ex - nx, ay - ey - ny)])


def _disc(x, y, r, n=12):
    t = np.linspace(0, 2 * np.pi, n, endpoint=False)
    return np.stack([x + r * np.cos(t), y + r * np.sin(t)], 1)


def smooth(fixed, max_res, ratio=RATIO):
    """Mesh lines through the fixed ones, no cell above max_res, neighbours within ratio (CSXCAD's smoother), and no
    line closer than a quarter of the local step to another (slivers merged)."""
    from CSXCAD.SmoothMeshLines import SmoothMeshLines
    v = np.array(sorted(set(np.round(fixed, 6))))
    out = np.array(SmoothMeshLines(list(v), max_res, ratio, check_symmetry=False))
    keep = [out[0]]
    for a in out[1:]:
        if a - keep[-1] > 1e-4:
            keep.append(a)
    return np.array(keep)


def dropped_pads(path):
    """The pads extract_rf.load() skips: it keeps one pad per (ref, number), so a footprint's other pads of the same
    number (the LTCC filters' ground pads, an exposed pad's sub-pads, a jack's other ground posts: 590 on the pod's
    release candidate) are not in its dict.  Here they are, keyed (ref, number + "#k"), in load()'s format; cached."""
    import hashlib
    import pickle
    cdir = os.path.join(os.path.dirname(HERE), "build", "em_cache")          # never next to the board (hardware/)
    os.makedirs(cdir, exist_ok=True)
    cache = os.path.join(cdir, "%s_%s.dropped.pkl" % (os.path.basename(path),
                                                      hashlib.md5(os.path.abspath(path).encode()).hexdigest()[:8]))
    st = os.stat(path)                  # S2h: keyed on the board's size and mtime (shutil.copy2 keeps an older mtime)
    stamp = (st.st_size, st.st_mtime_ns)
    # (2026-12-01) in the design frame, as load() is (tools/board_frame.py).  A moved board's cache is a 3-tuple, so
    # one written by a copy of this file from before the design frame (page positions) is never taken for it
    moved = X.load(path)["page_shift"] != (0.0, 0.0)
    if os.path.exists(cache):
        try:
            c = pickle.load(open(cache, "rb"))
            if isinstance(c, tuple) and len(c) == (3 if moved else 2) and c[0] == stamp:
                return c[1]
        except Exception:
            pass
    from extract_rf import kids, kid, val
    root, _ = X.BF.parse(path)
    out = {}
    for fp in kids(root, "footprint"):
        fx, fy, fr = X._at(fp)
        ref = {val(p, 1): val(p, 2) for p in kids(fp, "property")}.get("Reference", "?")
        seen = {}
        for p in kids(fp, "pad"):
            num = val(p, 1)
            seen[num] = seen.get(num, 0) + 1
            if seen[num] == 1:
                continue
            px, py, pr = X._at(p)
            dx, dy = X.rot(px, py, fr)
            sz = kid(p, "size")
            netn = kid(p, "net")
            prims = []
            pn = kid(p, "primitives")
            if pn is not None:
                for g in kids(pn, "gr_poly"):
                    prims.append([(fx + dx + a, fy + dy + b) for a, b in (X.rot(*X._xy(q), pr) for q in kids(kid(g, "pts"), "xy"))])
            out[(ref, "%s#%d" % (num, seen[num]))] = dict(ref=ref, num=num, x=fx + dx, y=fy + dy, w=float(val(sz, 1)),
                                                          h=float(val(sz, 2)), angle=pr, shape=val(p, 3), type=val(p, 2),
                                                          net=val(netn, 1) if netn is not None else "", prims=prims)
    try:
        pickle.dump((stamp, out, "design") if moved else (stamp, out), open(cache, "wb"))
    except OSError:
        pass
    return out


class Region:
    def __init__(self, board, window, ports=(), terms=(), shorts=(), drop=(), cans=(), margin=2.0, dxy=0.1,
                 fine=None, air_top=COVER_TOP, air_bot=COVER_BOT, cover=True):
        self.board = board
        self.stack, self.Z, self.LAYERS = stack_of(board)
        self.B = dict(X.load(board))
        self.B["pads"] = {**self.B["pads"], **dropped_pads(board)}        # copper only: never a port or termination
        self.win = window
        self.ports, self.terms, self.shorts = list(ports), list(terms), list(shorts)
        self.drop = set(drop)
        self.cans = list(cans)                             # (x0, y0, x1, y1, h): PEC boxes standing on F.Cu
        self.margin, self.dxy = margin, dxy
        self.air_top, self.air_bot, self.cover = air_top, air_bot, cover
        self.fine = fine                                   # optional (x0, y0, x1, y1): dxy there, else 2 dxy
        x0, y0, x1, y1 = window
        for key in self.ports + self.terms + [k for s in self.shorts for k in s]:
            x, y, _ = self.pad_xy(key)
            if not (x0 <= x <= x1 and y0 <= y <= y1):
                raise ValueError("%s at (%.3f, %.3f) is outside the window %s" % (key, x, y, window))
        for c in self.cans:
            if not (x0 <= c[0] and c[2] <= x1 and y0 <= c[1] and c[3] <= y1):
                raise ValueError("can %s is not inside the window %s" % (c, window))
        self.shapes = self._collect()

    # ---- geometry --------------------------------------------------------------------------------------------------
    def _collect(self):
        """Copper polygons per layer (hole-free: a polygon with holes is cut through each hole) over the window and its
        buffer, the vias inside the buffer, and the copper that crosses the buffer's outer edge extruded out through
        the side PMLs (uniform along each PML's normal)."""
        from shapely.geometry import Polygon, box, LineString
        from shapely.ops import unary_union, split
        x0, y0, x1, y1 = self.win
        m = self.margin
        bx0, by0, bx1, by1 = x0 - m, y0 - m, x1 + m, y1 + m
        W = box(bx0, by0, bx1, by1)
        P = NPML * D_PML                                   # the PML's depth
        B = self.B
        per = {l: [] for l in self.LAYERS}
        for s in B["segs"]:
            if s["layer"] in per:
                p = Polygon(_poly_track(s))
                if p.intersects(W):
                    per[s["layer"]].append(p)
        for (ref, num), p in B["pads"].items():
            fp = B["fps"].get(ref)
            if fp is None or p["type"] == "np_thru_hole":
                continue
            lays = [fp["layer"]] if p["type"] in ("smd", "connect") else ["F.Cu", "B.Cu"]
            for q in X.pad_poly(p):
                try:
                    poly = Polygon(_disc(p["x"], p["y"], p["w"] / 2)) if p["shape"] == "circle" else Polygon(q)
                except Exception:
                    continue
                if not poly.is_valid:
                    poly = poly.buffer(0)
                if poly.intersects(W):
                    for l in lays:
                        if l in per:
                            per[l].append(poly)
        for fz in B["fills"]:
            if fz["layer"] in per:
                poly = Polygon(fz["pts"])
                if not poly.is_valid:
                    poly = poly.buffer(0)
                if poly.intersects(W):
                    per[fz["layer"]].append(poly.intersection(W))
        # vias and plated holes: one-cell posts, only where the buffer's mesh is (at least 0.3 mm inside its edge)
        inner = box(bx0 + 0.3, by0 + 0.3, bx1 - 0.3, by1 - 0.3)
        vias = []
        for v in B["vias"]:
            if inner.contains(Polygon(_disc(v["x"], v["y"], 0.01, 4))):
                vias.append((v["x"], v["y"]))
                for l in ("F.Cu", "B.Cu"):
                    per[l].append(Polygon(_disc(v["x"], v["y"], v["size"] / 2, 8)))
        for (ref, num), p in B["pads"].items():
            if p["type"] == "thru_hole" and bx0 + 0.3 <= p["x"] <= bx1 - 0.3 and by0 + 0.3 <= p["y"] <= by1 - 0.3:
                vias.append((p["x"], p["y"]))

        def holefree(g, depth=0):
            if not g.interiors or depth > 40:
                return [g]
            hx = g.interiors[0].centroid.x
            bb = g.bounds
            parts = split(g, LineString([(hx, bb[1] - 1), (hx, bb[3] + 1)]))
            out = []
            for q in parts.geoms:
                if q.geom_type == "Polygon":
                    out += holefree(q, depth + 1)
            return out

        def intervals(g, a, b):
            """(lo, hi) spans of g along an edge segment a-b (axis-parallel)."""
            seg = LineString([a, b]).intersection(g)
            if seg.is_empty:
                return []
            parts = list(seg.geoms) if hasattr(seg, "geoms") else [seg]
            ax = 1 if abs(a[0] - b[0]) < 1e-9 else 0         # the coordinate that varies along the edge
            out = []
            for q in parts:
                if q.geom_type == "LineString" and q.length > 0.5 * self.dxy:
                    cs = [c[ax] for c in q.coords]
                    out.append((min(cs), max(cs)))
            return out
        out, ext = {}, {}
        e = 1e-3
        for l, ps in per.items():
            u = unary_union([q.intersection(W) for q in ps]) if ps else None
            geoms = [] if u is None or u.is_empty else (list(u.geoms) if hasattr(u, "geoms") else [u])
            hf = []
            for g in geoms:
                if g.geom_type == "Polygon" and g.area > 1e-4:
                    hf += [q for q in holefree(g) if q.area > 1e-4]
            out[l] = hf
            # the copper at the buffer's edges, extruded straight out through the PMLs; the corners only where the
            # buffer's corner is copper
            xs = []
            if u is not None and not u.is_empty:
                for lo, hi in intervals(u, (bx0 + e, by0), (bx0 + e, by1)):
                    xs.append((bx0 - P, lo, bx0, hi))
                for lo, hi in intervals(u, (bx1 - e, by0), (bx1 - e, by1)):
                    xs.append((bx1, lo, bx1 + P, hi))
                for lo, hi in intervals(u, (bx0, by0 + e), (bx1, by0 + e)):
                    xs.append((lo, by0 - P, hi, by0))
                for lo, hi in intervals(u, (bx0, by1 - e), (bx1, by1 - e)):
                    xs.append((lo, by1, hi, by1 + P))
                from shapely.geometry import Point
                for cx, cy, r in ((bx0, by0, (bx0 - P, by0 - P, bx0, by0)), (bx1, by0, (bx1, by0 - P, bx1 + P, by0)),
                                  (bx0, by1, (bx0 - P, by1, bx0, by1 + P)), (bx1, by1, (bx1, by1, bx1 + P, by1 + P))):
                    if u.contains(Point(cx + (e if cx == bx0 else -e), cy + (e if cy == by0 else -e))):
                        xs.append(r)
            ext[l] = xs if EXTRUDE else []
        return dict(layers=out, ext=ext, vias=vias, buffer=(bx0, by0, bx1, by1))

    def pad_xy(self, key):
        """(x, y, side) of a port or termination: a (ref, pad[, ground layer]) key, or an in-plane port's dict
        {name, a: (x, y, layer), b: (x, y, layer)} (its a end)."""
        if isinstance(key, dict):
            return key["a"]
        p = self.B["pads"][tuple(key[:2])]
        return p["x"], p["y"], self.B["fps"][key[0]]["layer"]

    @staticmethod
    def name(key):
        return key["name"] if isinstance(key, dict) else "%s.%s" % tuple(key[:2])

    # ---- the mesh --------------------------------------------------------------------------------------------------
    def mesh_lines(self):
        x0, y0, x1, y1 = self.win
        m, d = self.margin, self.dxy
        P = NPML * D_PML

        def span(a, b, step):
            return list(np.linspace(a, b, max(1, int(round((b - a) / step))) + 1))

        def axis(a, b, fa, fb):
            if fa is None:
                lines = span(a, b, d)
            else:                                          # dxy in the fine zone, 2 dxy elsewhere
                lines = span(fa, fb, d)
                if fa - 2 * d > a:
                    lines += span(a, fa - 2 * d, 2 * d)
                if fb + 2 * d < b:
                    lines += span(fb + 2 * d, b, 2 * d)
            lo, hi = a - m, b + m                          # the buffer's edges, where the PMLs start
            v = smooth(lines + [lo - D_PML, lo, hi, hi + D_PML], D_PML * 1.001)
            return np.array(sorted(set(np.round(list(v) + [lo - k * D_PML for k in range(2, NPML + 1)] +
                                                [hi + k * D_PML for k in range(2, NPML + 1)], 6))))
        f = self.fine
        xl = axis(x0, x1, f[0] if f else None, f[2] if f else None)
        yl = axis(y0, y1, f[1] if f else None, f[3] if f else None)
        zs = []
        Z = self.Z
        planes = sorted(Z.values())
        for a, b in zip(planes, planes[1:]):
            n = max(2, int(math.ceil((b - a) / 0.11 - 1e-9)))
            zs += list(np.linspace(a, b, n + 1))
        top = Z["F.Cu"]
        dz0 = min(np.diff(zs))
        zs += [top + dz0, -dz0]                            # the first air cell as the board's
        t_hi = top + self.air_top                          # the roofs' inner faces
        t_lo = -self.air_bot
        if self.cover:
            zs += [t_hi, t_hi + COVER_T / 3, t_hi + 2 * COVER_T / 3, t_hi + COVER_T,
                   t_lo, t_lo - COVER_T / 3, t_lo - 2 * COVER_T / 3, t_lo - COVER_T]
            z_hi, z_lo = t_hi + COVER_T + AIR_GAP, t_lo - COVER_T - AIR_GAP
        else:
            z_hi, z_lo = t_hi, t_lo
        for c in self.cans:
            zs.append(top + c[4])
        zs += [z_hi, z_hi + DZ_PML, z_lo, z_lo - DZ_PML]
        zl = smooth(zs, DZ_AIR)
        zl = np.array(sorted(set(np.round(list(zl) + [z_hi + k * DZ_PML for k in range(2, NPML + 1)] +
                                          [z_lo - k * DZ_PML for k in range(2, NPML + 1)], 6))))
        return xl, yl, zl

    # ---- the model -------------------------------------------------------------------------------------------------
    def build(self, CSX, FDTD, excite):
        from shapely.geometry import Point
        Z = self.Z
        xl, yl, zl = self.mesh_lines()
        mesh = CSX.GetGrid()
        mesh.SetDeltaUnit(1e-3)
        mesh.SetLines("x", xl)
        mesh.SetLines("y", yl)
        mesh.SetLines("z", zl)
        X0, X1, Y0, Y1 = xl[0], xl[-1], yl[0], yl[-1]
        kap = 2 * np.pi * F_KAPPA * EPS0 * ER * TAND
        fr4 = CSX.AddMaterial("7628", epsilon=ER, kappa=kap) if TAND > 0 else CSX.AddMaterial("7628", epsilon=ER)
        fr4.AddBox([X0, Y0, Z["B.Cu"]], [X1, Y1, Z["F.Cu"]], priority=1)
        if self.cover:
            petg = CSX.AddMaterial("PETG", epsilon=COVER_ER)
            t = Z["F.Cu"] + self.air_top
            petg.AddBox([X0, Y0, t], [X1, Y1, t + COVER_T], priority=1)
            petg.AddBox([X0, Y0, -self.air_bot - COVER_T], [X1, Y1, -self.air_bot], priority=1)
        pec = CSX.AddMetal("copper")
        npoly = 0
        for l, geoms in self.shapes["layers"].items():
            for g in geoms:
                ext = np.array(g.exterior.coords)[:-1]
                pec.AddPolygon([ext[:, 0], ext[:, 1]], 2, Z[l], priority=10)
                npoly += 1
        next_ = 0
        for l, rects in self.shapes["ext"].items():
            for (a0, b0, a1, b1) in rects:
                pec.AddBox([a0, b0, Z[l]], [a1, b1, Z[l]], priority=10)
                next_ += 1
        for (x, y) in self.shapes["vias"]:                   # one-cell PEC posts on the nearest mesh line
            xi, yi = xl[np.argmin(abs(xl - x))], yl[np.argmin(abs(yl - y))]
            pec.AddBox([xi, yi, Z["B.Cu"]], [xi, yi, Z["F.Cu"]], priority=12)
        for c in self.cans:
            cx0, cy0, cx1, cy1, h = c
            # a wall is a zero-thickness sheet: off a mesh line it holds no edge and openEMS drops it ("Unused
            # primitive"), so before S2g's fix (2026-11-26) the cans were their lids alone.  Snap each wall to the
            # nearest mesh line (within half a cell; the mesh is unchanged).
            cx0, cx1 = (float(xl[np.argmin(abs(np.asarray(xl) - v))]) for v in (cx0, cx1))
            cy0, cy1 = (float(yl[np.argmin(abs(np.asarray(yl) - v))]) for v in (cy0, cy1))
            t = Z["F.Cu"]
            for a, b in (([cx0, cy0, t], [cx1, cy0, t + h]), ([cx0, cy1, t], [cx1, cy1, t + h]),
                         ([cx0, cy0, t], [cx0, cy1, t + h]), ([cx1, cy0, t], [cx1, cy1, t + h]),
                         ([cx0, cy0, t + h], [cx1, cy1, t + h])):
                pec.AddBox(a, b, priority=13)

        from shapely.ops import unary_union
        unions = {}

        def U(layer):
            if layer not in unions:
                unions[layer] = unary_union(self.shapes["layers"][layer]).buffer(1e-6)
            return unions[layer]

        def n_edges(layer, i, j):
            """How many of the four in-plane edges at node (i, j) are this layer's copper (openEMS tests their
            mid-points)?  One is enough to tie the node to the copper."""
            x, y = xl[i], yl[j]
            pts = [Point((x + xl[i + 1]) / 2, y) if i + 1 < len(xl) else None, Point((x + xl[i - 1]) / 2, y) if i else None,
                   Point(x, (y + yl[j + 1]) / 2) if j + 1 < len(yl) else None, Point(x, (y + yl[j - 1]) / 2) if j else None]
            return sum(1 for p in pts if p is not None and U(layer).contains(p))

        ends = {}

        def vert(key):
            """A vertical element from the pad down (or up) to its ground layer, at the node near the pad's centre with
            the most copper edges on both layers."""
            x, y, side = self.pad_xy(key)
            gl = key[2] if len(key) > 2 else ("In1.Cu" if side == "F.Cu" else self.LAYERS[-2])   # (ref, pad, ground)
            i0, j0 = int(np.argmin(abs(xl - x))), int(np.argmin(abs(yl - y)))
            best = None
            for i in range(max(i0 - 1, 0), min(i0 + 2, len(xl))):
                for j in range(max(j0 - 1, 0), min(j0 + 2, len(yl))):
                    sc = (min(n_edges(side, i, j), n_edges(gl, i, j)), n_edges(side, i, j) + n_edges(gl, i, j),
                          -math.hypot(xl[i] - x, yl[j] - y))
                    if best is None or sc > best[0]:
                        best = (sc, i, j)
            _, i, j = best
            ends[self.name(key)] = dict(pad=n_edges(side, i, j), ground=n_edges(gl, i, j), gl=gl)
            lo, hi = sorted((Z[gl], Z[side]))
            return [xl[i], yl[j], lo], [xl[i], yl[j], hi], "z"

        def flat(key):
            """An in-plane port across a gap, from copper at a to copper at b on one layer (a jack's pin to its ground,
            say): along the mesh line nearest a, the node on a's copper nearest b, and the first node beyond it on
            b's copper."""
            (ax, ay, la), (bx, by, lb) = key["a"], key["b"]
            assert la == lb, "an in-plane port is on one layer"
            ux = abs(bx - ax) >= abs(by - ay)
            if ux:
                j = int(np.argmin(abs(yl - ay)))
                nodes = [(i, j) for i in range(len(xl))]
                pos = lambda n: xl[n[0]]
                s, t = ax, bx
            else:
                i = int(np.argmin(abs(xl - ax)))
                nodes = [(i, j) for j in range(len(yl))]
                pos = lambda n: yl[n[1]]
                s, t = ay, by
            d = 1 if t > s else -1
            near = lambda q: [g for g in (U(la).geoms if hasattr(U(la), "geoms") else [U(la)]) if g.distance(q) < 1e-3]
            ga = near(Point(ax - (d * 0.02 if ux else 0), ay - (0 if ux else d * 0.02)))
            gb = near(Point(bx + (d * 0.02 if ux else 0), by + (0 if ux else d * 0.02)))
            assert ga and gb, "%s: no copper at its ends" % key["name"]
            on = lambda g, n: g.contains(Point(xl[n[0]], yl[n[1]]))
            na = max((n for n in nodes if on(ga[0], n) and d * (pos(n) - s) <= 0.3), key=lambda n: d * pos(n))
            nb = min((n for n in nodes if on(gb[0], n) and d * (pos(n) - pos(na)) > 0), key=lambda n: d * pos(n))
            ends[key["name"]] = dict(pad=n_edges(la, *na), ground=n_edges(la, *nb), gl=la, length=abs(pos(nb) - pos(na)))
            z = Z[la]
            p0 = [xl[na[0]], yl[na[1]], z]
            p1 = [xl[nb[0]], yl[nb[1]], z]
            return p0, p1, "x" if ux else "y"
        ports = []
        for k, key in enumerate(self.ports, 1):
            a, b, d = flat(key) if isinstance(key, dict) else vert(key)
            if d != "z" and b[0 if d == "x" else 1] < a[0 if d == "x" else 1]:
                a, b = b, a                                    # the excitation's sign does not matter for |S|
            ports.append(FDTD.AddLumpedPort(k, 50.0, a, b, d, excite=1.0 if k == excite else 0.0, priority=50))
        for i, key in enumerate(self.terms):
            a, b, _ = vert(key)
            e = CSX.AddLumpedElement("T%d" % i, ny=2, caps=True, R=50.0, LEtype=0)
            e.AddBox(a, b, priority=45)
        for i, (ka, kb) in enumerate(self.shorts):           # a PEC strip pad to pad (a block at RF)
            xa, ya, _ = self.pad_xy(ka)
            xb, yb, side = self.pad_xy(kb)
            z = Z[side]
            xa_, xb_ = sorted((xl[np.argmin(abs(xl - xa))], xl[np.argmin(abs(xl - xb))]))
            ya_, yb_ = sorted((yl[np.argmin(abs(yl - ya))], yl[np.argmin(abs(yl - yb))]))
            pec.AddBox([xa_, ya_, z], [xb_, yb_, z], priority=45)
        nel = 0
        for i, (ka, kb, rv, lv) in enumerate(getattr(self, "elements", [])):
            # S2h: a lumped series R (+ L) across the gap between two facing pads on one side: a part's own internal
            # resistor (the NB7V52M's 50 ohm input terminations) or a decoupling capacitor's real impedance at RF
            xa, ya, side = self.pad_xy(ka)
            xb, yb, _ = self.pad_xy(kb)
            pa, pb = self.B["pads"][tuple(ka[:2])], self.B["pads"][tuple(kb[:2])]
            ha, hb = min(pa["w"], pa["h"]) / 2, min(pb["w"], pb["h"]) / 2   # the pads' half-size across the gap
            z = Z[side]
            ux = abs(xb - xa) >= abs(yb - ya)
            ul, vl = (xl, yl) if ux else (yl, xl)
            ua, ub, v = (xa, xb, (ya + yb) / 2) if ux else (ya, yb, (xa + xb) / 2)
            sg = 1.0 if ub > ua else -1.0
            snap = lambda q, L: float(L[int(np.argmin(abs(np.asarray(L) - q)))])
            u0, u1, v = snap(ua + sg * ha, ul), snap(ub - sg * hb, ul), snap(v, vl)
            if u0 == u1:                                     # a gap under one cell: span the cell beyond it
                k = int(np.argmin(abs(np.asarray(ul) - u0)))
                u1 = float(ul[min(max(k + int(sg), 0), len(ul) - 1)])
            kw = dict(R=float(rv))
            if lv:
                kw["L"] = float(lv)
            e = CSX.AddLumpedElement("E%d" % i, ny=0 if ux else 1, caps=True, LEtype=1, **kw)
            a3, b3 = ([min(u0, u1), v, z], [max(u0, u1), v, z]) if ux else ([v, min(u0, u1), z], [v, max(u0, u1), z])
            e.AddBox(a3, b3, priority=46)
            nel += 1
        bad = {k: v for k, v in ends.items() if not (v["pad"] and v["ground"])}
        info_ends = {k: [v["pad"], v["ground"]] for k, v in ends.items()}
        info = dict(nx=len(xl), ny=len(yl), nz=len(zl), ncells=len(xl) * len(yl) * len(zl), npoly=npoly, next=next_,
                    nvias=len(self.shapes["vias"]), ports=[self.name(p) for p in self.ports], nterms=len(self.terms),
                    nshorts=len(self.shorts), nelements=len(getattr(self, "elements", [])), min_cell=[float(np.diff(a).min()) for a in (xl, yl, zl)],
                    max_ratio=[float(max(np.max(np.diff(a)[1:] / np.diff(a)[:-1]), np.max(np.diff(a)[:-1] / np.diff(a)[1:])))
                               for a in (xl, yl, zl)],
                    domain=[float(X0), float(Y0), float(zl[0]), float(X1), float(Y1), float(zl[-1])],
                    ends_off_copper=bad, ends=info_ends, version="S2b-2026-11-26")
        if bad:
            print("em_region: ends not on copper (pad/ground): %s" % json.dumps(bad), flush=True)
        return ports, info

    def run(self, excite=1, threads=5, tag="region", f=None, end_crit=1e-5, nrts=200_000, setup_only=False,
            dump=False):
        from CSXCAD import ContinuousStructure
        from openEMS import openEMS
        f = np.arange(0.05e9, 12.0e9 + 1, 25e6) if f is None else f
        FDTD = openEMS(NrTS=nrts, EndCriteria=end_crit)
        FDTD.SetGaussExcite(PULSE[0], PULSE[1], dc_free=True)
        FDTD.SetBoundaryCond(["PML_%d" % NPML] * 6)
        CSX = ContinuousStructure()
        FDTD.SetCSX(CSX)
        ports, info = self.build(CSX, FDTD, excite)
        info.update(pulse=list(PULSE), end_crit=end_crit)
        t = "%s_p%d" % (tag, excite)
        sim = os.path.join(os.environ.get("EM_SCRATCH", tempfile.gettempdir()), "emr_" + t)
        shutil.rmtree(sim, ignore_errors=True)
        os.makedirs(sim, exist_ok=True)
        if dump:                                           # E over the whole domain (diagnosis of a late growth)
            d = info["domain"]
            CSX.AddDump("Et", dump_type=0, dump_mode=0, file_type=1).AddBox(d[:3], d[3:])
        print("em_region %s: %d x %d x %d = %.2f M cells; sim %s" % (t, info["nx"], info["ny"], info["nz"],
                                                                     info["ncells"] / 1e6, sim), flush=True)
        if setup_only:
            CSX.Write2XML(os.path.join(sim, "model.xml"))
            return info, sim
        t0 = time.time()
        FDTD.Run(sim, cleanup=False, numThreads=threads, verbose=0)
        wall = time.time() - t0
        for p in ports:
            p.CalcPort(sim, f)
        a = np.array(ports[excite - 1].uf_inc)
        S = np.array([np.array(p.uf_ref) / a for p in ports])
        info.update(excite=excite, wall_s=wall, tag=tag, aborted=os.path.exists(os.path.join(sim, "ABORT")))
        os.makedirs(OUT, exist_ok=True)
        out = os.path.join(OUT, t + ".npz")
        np.savez(out, f=f, S=S, info=json.dumps(info))
        if not dump:
            shutil.rmtree(sim, ignore_errors=True)
        print("%s: %d x %d x %d = %.2f M cells, %.0f s%s" % (t, info["nx"], info["ny"], info["nz"], info["ncells"] / 1e6,
                                                           wall, " (ABORTED)" if info["aborted"] else ""), flush=True)
        return out
