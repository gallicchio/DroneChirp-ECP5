#!/usr/bin/env python3
"""(DroneChirp-TXR: the mech agent's port of DroneChirp-ECP5's mech/check_cover.py, 2026-11-26.)
Check the printed cover (the STLs) against the placement: every part's clearance, every connector's opening, the
regulated zone's enclosure, the foam, the screws, and the cover's mass.  Any interference is a failure (exit 1).

    python3 mech/check_cover.py [--placement build/la6/pl_la6a.json] [--top mech/cover_top.stl]
                                [--bottom mech/cover_bottom.stl] [--out mech/check_cover.txt]

The parts are mech/parts.py's: each part a set of boxes from its 3D model (or data sheet), each connector a mating
envelope (the plug, or the lid / tool that must reach it).  The cover is read from the STLs alone, un-mirrored into the
board's frame (cover.scad mirrors y to make them right-handed).

Clearance is the L-infinity distance (the largest of the x, y and z gaps) from a part's box to the nearest triangle of
either shell, found by bisection on exact box-triangle overlap tests (separating axes).  It is never larger than the
true distance, so it errs safe; it is exact for faces square to the axes, which is nearly all of this cover.  A box with
no triangle crossing it is also tested for lying wholly inside a shell.  "Above" is the vertical gap from a part's top
(a bottom part's underside) to the shell over (under) it.
"""
import argparse
import math
import os
import re
import struct
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import parts as M  # noqa: E402

O = M.O
PETG = 1.27            # g/cm3, printed solid (PETG 1.27; ASA 1.07)
TALL = 1.5             # a "tall" part, mm
WARN = 0.3             # a clearance under this is listed as tight
DMAX = 20.0            # clearances are reported up to this


# ---- STL ------------------------------------------------------------------------------------------------------------------
def load_stl(path):
    data = open(path, "rb").read()
    if data[:5] == b"solid" and b"facet" in data[:400]:
        v = np.array(re.findall(rb"vertex\s+(\S+)\s+(\S+)\s+(\S+)", data), dtype=float).reshape(-1, 3, 3)
    else:
        n = struct.unpack("<I", data[80:84])[0]
        rec = np.frombuffer(data[84:84 + 50 * n], dtype=np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]))
        v = rec["v"].astype(float)
    v[:, :, 1] *= -1.0               # un-mirror: the board's frame
    v = v[:, ::-1, :]                # and keep the triangles' winding outward
    return v


def volume(v):
    return float(np.einsum("ij,ij->i", v[:, 0], np.cross(v[:, 1], v[:, 2])).sum() / 6.0)


def manifold(v):
    from collections import Counter
    e = Counter()
    k = np.round(v, 4)
    for t in k:
        a, b, c = map(tuple, t)
        for p, q in ((a, b), (b, c), (c, a)):
            e[(p, q) if p < q else (q, p)] += 1
    return sum(1 for n in e.values() if n != 2)


# ---- geometry ---------------------------------------------------------------------------------------------------------------
class Shell:
    def __init__(self, name, v):
        self.name, self.v = name, v
        self.lo, self.hi = v.min(axis=1), v.max(axis=1)

    def near(self, box, d):
        lo, hi = np.array(box[:3]) - d, np.array(box[3:]) + d
        m = np.all(self.hi >= lo, axis=1) & np.all(self.lo <= hi, axis=1)
        return self.v[m]


def overlap(tris, c, h):
    """Which triangles (N,3,3) overlap the box centre c, half sizes h (separating axes, Akenine-Moller)."""
    if len(tris) == 0:
        return np.zeros(0, bool)
    v = tris - c
    sep = np.zeros(len(v), bool)
    for i in range(3):
        sep |= (v[:, :, i].min(axis=1) > h[i]) | (v[:, :, i].max(axis=1) < -h[i])
    e = [v[:, 1] - v[:, 0], v[:, 2] - v[:, 1], v[:, 0] - v[:, 2]]
    n = np.cross(e[0], e[1])
    d = np.einsum("ij,ij->i", n, v[:, 0])
    r = np.abs(n) @ h
    sep |= np.abs(d) > r + 1e-12
    for ej in e:
        z = np.zeros(len(ej))
        for a in (np.stack([z, -ej[:, 2], ej[:, 1]], 1), np.stack([ej[:, 2], z, -ej[:, 0]], 1),
                  np.stack([-ej[:, 1], ej[:, 0], z], 1)):
            p = np.einsum("ij,ikj->ik", a, v)
            r = np.abs(a) @ h
            sep |= (p.min(axis=1) > r + 1e-12) | (p.max(axis=1) < -r - 1e-12)
    return ~sep


def inside(tris, p):
    """Is point p inside the closed surface (ray parity along a skew direction)?"""
    dvec = np.array([0.5773, 0.6123, 0.5401])
    dvec /= np.linalg.norm(dvec)
    v0, v1, v2 = tris[:, 0], tris[:, 1], tris[:, 2]
    e1, e2 = v1 - v0, v2 - v0
    pv = np.cross(dvec, e2)
    det = np.einsum("ij,ij->i", e1, pv)
    ok = np.abs(det) > 1e-12
    inv = np.where(ok, 1.0 / np.where(ok, det, 1.0), 0.0)
    tv = p - v0
    u = np.einsum("ij,ij->i", tv, pv) * inv
    qv = np.cross(tv, e1)
    w = (qv @ dvec) * inv
    t = np.einsum("ij,ij->i", e2, qv) * inv
    hit = ok & (u >= 0) & (w >= 0) & (u + w <= 1) & (t > 0)
    return int(hit.sum()) % 2 == 1


def clearance(shells, box, dmax=DMAX):
    """L-infinity clearance from a box to the shells: > 0 clear, < 0 the depth of an interference, dmax if farther."""
    box = np.array(box, float)
    c, h = (box[:3] + box[3:]) / 2, np.maximum((box[3:] - box[:3]) / 2, 1e-4)
    tris = np.concatenate([s.near(box, dmax) for s in shells]) if shells else np.zeros((0, 3, 3))
    if len(tris) == 0:
        return dmax
    if overlap(tris, c, h).any():
        lo, hi = 0.0, float(h.min())                  # shrink until it stops touching: the interference's depth
        for _ in range(14):
            mid = (lo + hi) / 2
            (lo, hi) = (mid, hi) if overlap(tris, c, np.maximum(h - mid, 1e-4)).any() else (lo, mid)
        return -max(lo, 0.01)
    for s in shells:                                   # wholly inside a shell?
        if len(s.v) and np.all(box[:3] > s.lo.min(axis=0)) and np.all(box[3:] < s.hi.max(axis=0)) and inside(s.v, c):
            return -float(h.min())
    if not overlap(tris, c, h + dmax).any():
        return dmax
    lo, hi = 0.0, dmax
    for _ in range(16):
        mid = (lo + hi) / 2
        (lo, hi) = (lo, mid) if overlap(tris, c, h + mid).any() else (mid, hi)
    return hi


def ray_z(tris, x, y, z0, up=True):
    """The first surface a vertical ray from (x, y, z0) meets going up (down): its z, or None."""
    a, b, c = tris[:, 0], tris[:, 1], tris[:, 2]
    det = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (c[:, 0] - a[:, 0]) * (b[:, 1] - a[:, 1])
    ok = np.abs(det) > 1e-12
    det = np.where(ok, det, 1.0)
    l1 = ((x - a[:, 0]) * (c[:, 1] - a[:, 1]) - (c[:, 0] - a[:, 0]) * (y - a[:, 1])) / det
    l2 = ((b[:, 0] - a[:, 0]) * (y - a[:, 1]) - (x - a[:, 0]) * (b[:, 1] - a[:, 1])) / det
    m = ok & (l1 >= -1e-9) & (l2 >= -1e-9) & (l1 + l2 <= 1 + 1e-9)
    z = a[:, 2] + l1 * (b[:, 2] - a[:, 2]) + l2 * (c[:, 2] - a[:, 2])
    z = z[m & ((z > z0) if up else (z < z0))]
    if len(z) == 0:
        return None
    return float(z.min() if up else z.max())


def above(shells, box, side):
    """Vertical gap from the part's top (bottom part: its underside) to the shell over (under) it, on a grid."""
    up = side == "F"
    z0 = box[5] if up else box[2]
    best = None
    tris = np.concatenate([s.near([box[0], box[1], -60, box[3], box[4], 60], 0.01) for s in shells])
    for x in np.linspace(box[0], box[3], 5):
        for y in np.linspace(box[1], box[4], 5):
            z = ray_z(tris, x, y, z0, up)
            if z is not None:
                g = (z - z0) if up else (z0 - z)
                best = g if best is None else min(best, g)
    return best


# ---- the regulated zone ---------------------------------------------------------------------------------------------------
def h_eff(gap_mm, foam_mm, h_out, wall=1.6):
    """A 1-D estimate of the cover's effective h over the zone, per face (W/m2 K): board -> air gap (conduction, no
    convection: Ra < 1708 for these gaps; radiation board to foam, both e 0.9) -> foam (PE, k 0.038) -> PETG
    (k 0.20) -> the outside air (h_out, sim/thermal.py's bare-board h for the case)."""
    t_mean = 273.15 + 55.0
    h_rad = 4 * 5.67e-8 * t_mean ** 3 / (1 / 0.9 + 1 / 0.9 - 1)
    r = 1.0 / (0.028 / (gap_mm / 1000.0) + h_rad) + (foam_mm / 1000.0) / 0.038 + (wall / 1000.0) / 0.20 + 1.0 / h_out
    return 1.0 / r


def zone_check(top, bot, lines):
    zy0, zy1 = O.ZONE[2], O.ZONE[3]
    xs = np.arange(1.5, O.W - 1.0, 1.0)
    ys = np.arange(zy0 + 0.5, zy1, 1.0)
    roofs, floors, open_top, open_bot = [], [], [], []
    for x in xs:
        for y in ys:
            zt = ray_z(top.near([x, y, -60, x, y, 60], 0.01), x, y, 0.01, True)
            zb = ray_z(bot.near([x, y, -60, x, y, 60], 0.01), x, y, -M.T - 0.01, False)
            (open_top.append((x, y)) if zt is None else roofs.append(zt))
            (open_bot.append((x, y)) if zb is None else floors.append(zb))
    n = len(xs) * len(ys)
    # the end walls (over the slots) and the side walls: rays from the zone's middle outward
    ends, sides = [], []
    zt_s = np.arange(1.2, 11.5, 1.0)
    for x in np.arange(2.0, O.W - 1.5, 2.0):
        for z in list(zt_s) + list(-M.T - np.arange(1.5, 7.5, 1.0)):
            sh = top if z > 0 else bot
            for y0, d in ((zy0 + 10, -1), (zy1 - 10, 1)):
                hit = _ray_h(sh, np.array([x, y0, z]), np.array([0.0, d, 0.0]))
                ends.append(hit is not None and abs(hit - y0) < 20)
    for y in np.arange(zy0 + 1.0, zy1, 2.0):
        for z in list(zt_s) + list(-M.T - np.arange(1.5, 7.5, 1.0)):
            sh = top if z > 0 else bot
            for d in (-1, 1):
                hit = _ray_h(sh, np.array([O.W / 2, y, z]), np.array([d, 0.0, 0.0]))
                sides.append(hit is not None and abs(hit - O.W / 2) < O.W / 2 + 2.5)
    lines.append("")
    lines.append("THE REGULATED ZONE (x 0-%g, y %g-%g, both faces), as sim/thermal.py's cover cases assume it" % (O.W, zy0, zy1))
    lines.append("  roof over the board:  %5.1f %% of a 1 mm grid covered; openings at %d points (the capped ports)"
                 % (100.0 * len(roofs) / n, len(open_top)))
    lines.append("  floor under it:       %5.1f %% covered; openings at %d points" % (100.0 * len(floors) / n, len(open_bot)))
    lines.append("  end walls over the slots: %5.1f %% of rays stopped; side walls: %5.1f %% (the rest: the GNSS SMA notches)"
                 % (100.0 * np.mean(ends), 100.0 * np.mean(sides)))
    zr, zf = float(np.median(roofs)), float(np.median(floors))
    # the side walls' openings into the zone (the GNSS jacks' notches), on a 0.5 mm grid of rays outward
    for d, name in ((-1, "left"), (1, "right")):
        opn = 0
        for y in np.arange(zy0 + 0.25, zy1, 0.5):
            for z in np.arange(-M.T / 2 - 0.25, zr, 0.5):
                sh = top if z > -M.T / 2 else bot
                hit = _ray_h(sh, np.array([O.W / 2, y, z]), np.array([d, 0.0, 0.0]))
                opn += hit is None
        lines.append("  the %-5s side wall: %5.1f mm2 open (its GNSS jack's notch; a plug's 8 mm hex nut fills 55.4 mm2 of it)"
                     % (name, opn * 0.25))
    # under the end walls: rays along y at 0.5 mm from the board's faces, from inside the zone outward
    for y0, d, name in ((zy0 + 6, -1, "cold-end"), (zy1 - 6, 1, "jack-end")):
        for z, sh, face in ((0.5, top, "top"), (-M.T - 0.5, bot, "bottom")):
            xs_open = [x for x in np.arange(0.125, O.W, 0.25)
                       if (lambda h: h is None or abs(h - y0) > 12)(_ray_h(sh, np.array([x, y0, z]), np.array([0.0, d, 0.0])))]
            runs, start, prev = [], None, None
            for x in xs_open:
                if start is None or x - prev > 0.3:
                    if start is not None:
                        runs.append((start - 0.125, prev + 0.125))
                    start = x
                prev = x
            if start is not None:
                runs.append((start - 0.125, prev + 0.125))
            lines.append("  under the %s wall, %-6s face: %4.1f mm of its width open at 0.5 mm from the board (%s): the "
                         "gasket's length" % (name, face, 0.25 * len(xs_open), ", ".join("%.1f-%.1f" % r for r in runs)))
    return zr, zf, open_top, open_bot


def end_walls(top, bot):
    """The end walls' y ranges and how far the top (bottom) one stands from the board, measured on the STLs at x 40."""
    out = []
    for yo, d, br in ((0.0, 1, O.COLD_BRIDGES), (O.L - 2.0, -1, O.SMA_BRIDGES)):
        xb = min(((b[0] + b[1]) / 2 for b in br), key=lambda x: abs(x - 40.0))
        a = _ray_h(top, np.array([xb, yo, 5.0]), np.array([0.0, d, 0.0]))
        b = _ray_h(top, np.array([xb, a + d * 0.05, 5.0]), np.array([0.0, d, 0.0]))
        y0, y1 = min(a, b), max(a, b)
        yc = (y0 + y1) / 2
        zt = ray_z(top.near([xb, yc, -60, xb, yc, 60], 0.01), xb, yc, 0.01, True)
        zb = ray_z(bot.near([xb, yc, -60, xb, yc, 60], 0.01), xb, yc, -M.T - 0.01, False)
        out.append((y0, y1, zt, -M.T - zb))
    return out


def _ray_h(shell, p, d):
    """Distance along a horizontal axis ray to the first triangle; returns the hit coordinate on that axis."""
    ax = 0 if d[0] else 1
    box = [p[0] - 0.01, p[1] - 0.01, p[2] - 0.01, p[0] + 0.01, p[1] + 0.01, p[2] + 0.01]
    if d[ax] > 0:
        box[3 + ax] = 400
    else:
        box[ax] = -400
    tris = shell.near(box, 0.0)
    if len(tris) == 0:
        return None
    # intersect: solve in the plane perpendicular to the axis
    o = [i for i in range(3) if i != ax]
    a, b, c = tris[:, 0], tris[:, 1], tris[:, 2]
    det = (b[:, o[0]] - a[:, o[0]]) * (c[:, o[1]] - a[:, o[1]]) - (c[:, o[0]] - a[:, o[0]]) * (b[:, o[1]] - a[:, o[1]])
    ok = np.abs(det) > 1e-12
    det = np.where(ok, det, 1.0)
    X, Y = p[o[0]], p[o[1]]
    l1 = ((X - a[:, o[0]]) * (c[:, o[1]] - a[:, o[1]]) - (c[:, o[0]] - a[:, o[0]]) * (Y - a[:, o[1]])) / det
    l2 = ((b[:, o[0]] - a[:, o[0]]) * (Y - a[:, o[1]]) - (X - a[:, o[0]]) * (b[:, o[1]] - a[:, o[1]])) / det
    m = ok & (l1 >= 0) & (l2 >= 0) & (l1 + l2 <= 1)
    w = a[:, ax] + l1 * (b[:, ax] - a[:, ax]) + l2 * (c[:, ax] - a[:, ax])
    w = w[m & ((w > p[ax]) if d[ax] > 0 else (w < p[ax]))]
    if len(w) == 0:
        return None
    return float(w.min() if d[ax] > 0 else w.max())


# ---- main ----------------------------------------------------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--placement", default=M.PLACEMENT)
    ap.add_argument("--top", default=os.path.join(HERE, "cover_top.stl"))
    ap.add_argument("--bottom", default=os.path.join(HERE, "cover_bottom.stl"))
    ap.add_argument("--caps", default=os.path.join(HERE, "cover_caps.stl"))
    ap.add_argument("--out", default=os.path.join(HERE, "check_cover.txt"))
    ap.add_argument("--foam-top", type=float, default=3.0)
    ap.add_argument("--foam-bot", type=float, default=6.0)
    a = ap.parse_args()

    top = Shell("top", load_stl(a.top))
    bot = Shell("bottom", load_stl(a.bottom))
    shells = [top, bot]
    P = M.parts(a.placement)
    lines, fails = [], []
    rel = lambda p: os.path.relpath(p, M.ROOT)
    lines.append("mech/check_cover.py: %s, %s against %s (%d parts)" % (rel(a.top), rel(a.bottom), rel(a.placement), len(P)))

    # -- the shells
    lines.append("")
    lines.append("THE SHELLS")
    tot = 0.0
    for s, path in ((top, a.top), (bot, a.bottom)):
        vol = -volume(s.v) / 1000.0 if volume(s.v) < 0 else volume(s.v) / 1000.0
        nm = manifold(s.v)
        tot += vol
        lo, hi = s.v.reshape(-1, 3).min(axis=0), s.v.reshape(-1, 3).max(axis=0)
        lines.append("  %-7s %6d triangles, %s; %6.1f cm3 = %5.1f g PETG; x %.2f..%.2f y %.2f..%.2f z %.2f..%.2f"
                     % (s.name, len(s.v), "closed" if nm == 0 else "%d NON-MANIFOLD EDGES" % nm, vol, vol * PETG,
                        lo[0], hi[0], lo[1], hi[1], lo[2], hi[2]))
        if nm:
            fails.append("%s: %d non-manifold edges" % (s.name, nm))
    capv = 0.0
    if os.path.exists(a.caps):
        cv = load_stl(a.caps)
        capv = abs(volume(cv)) / 1000.0
        lines.append("  caps    %6d triangles; %6.2f cm3 = %5.1f g" % (len(cv), capv, capv * PETG))
    lines.append("  total   %6.1f cm3 = %5.1f g PETG printed solid (ASA: %.1f g); the caps included: %.1f g"
                 % (tot + capv, (tot + capv) * PETG, (tot + capv) * 1.07, capv * PETG))
    mass = (tot + capv) * PETG

    # -- every part
    rows = []
    for ref, p in sorted(P.items()):
        if not p["boxes"]:
            continue
        tall = p["height"] >= TALL or p["mate"]
        dm = DMAX if tall else 2.0
        cl = min(clearance(shells, b, dm) for b in p["boxes"])
        ab = None
        if tall:
            top_box = max(p["boxes"], key=lambda b: b[5]) if p["side"] == "F" else min(p["boxes"], key=lambda b: b[2])
            ab = above(shells, top_box, p["side"])
        rows.append((ref, p, cl, ab))
        if cl < 0:
            fails.append("%s (%s) touches the cover: %.2f mm deep" % (ref, p["fp"], -cl))

    lines.append("")
    lines.append("CONNECTORS: the part, and its mating plug / lid / tool (clearance: the L-inf gap to the cover; "
                 "above: to the roof or floor over it)")
    lines.append("  %-7s %-24s %-5s %-6s  %7s %7s   %-34s %7s" % ("ref", "value", "side", "exit", "part", "above",
                                                                   "mating envelope", "clear"))
    conn = []
    for ref, p, cl, ab in rows:
        if not p["mate"]:
            continue
        for kind, what, bl in p["mate"]:
            mc = min(clearance(shells, b, DMAX) for b in bl)
            conn.append((ref, mc))
            if mc < 0:
                fails.append("%s's %s meets the cover: %.2f mm" % (ref, what, -mc))
            lines.append("  %-7s %-24s %-5s %-6s  %7.2f %7s   %-34s %7.2f%s" % (
                ref, p["value"][:24], p["side"], M.edge_of(p), cl, "%.2f" % ab if ab is not None else "open",
                what[:34], mc, "  FAIL" if mc < 0 else ("  tight" if mc < WARN else "")))

    lines.append("")
    lines.append("TALL PARTS (%.1f mm or more), not connectors" % TALL)
    lines.append("  %-7s %-24s %-5s %6s %7s %7s  %s" % ("ref", "value", "side", "h", "clear", "above", "where from"))
    for ref, p, cl, ab in sorted(rows, key=lambda r: -r[1]["height"]):
        if p["mate"] or p["height"] < TALL:
            continue
        lines.append("  %-7s %-24s %-5s %6.2f %7.2f %7s  %s" % (ref, p["value"][:24], p["side"], p["height"], cl,
                                                              "%.2f" % ab if ab is not None else "open", p["src"][:46]))

    small = [r for r in rows if not (r[1]["mate"] or r[1]["height"] >= TALL)]
    near = sorted([r for r in small if r[2] < 2.0], key=lambda r: r[2])
    lines.append("")
    lines.append("THE OTHER %d PARTS: %d within 2 mm of the cover; the closest:" % (len(small), len(near)))
    for ref, p, cl, ab in near[:8]:
        lines.append("  %-7s %-24s %s h %.2f at (%.1f, %.1f): %.2f" % (ref, p["value"][:24], p["side"], p["height"], p["x"], p["y"], cl))

    # -- the zone
    zr, zf, open_top, open_bot = zone_check(top, bot, lines)
    gap_t, gap_b = zr - a.foam_top, (-M.T - zf) - a.foam_bot
    lines.append("  roof underside %.2f above the board, %.1f mm foam: an air gap of %.2f mm; floor %.2f below, %.1f mm foam: %.2f mm"
                 % (zr, a.foam_top, gap_t, -M.T - zf, a.foam_bot, gap_b))
    for case, h_out in (("flight, prop wash (outside h 35)", 35.0), ("lab, still air (outside h 9)", 9.0)):
        ht, hb = h_eff(gap_t, a.foam_top, h_out), h_eff(gap_b, a.foam_bot, h_out)
        lines.append("  effective h, %-33s top %.2f, bottom %.2f, mean %.2f W/m2 K (sim/thermal.py: 4.0 on each face)"
                     % (case + ":", ht, hb, (ht + hb) / 2))
    # the foam: what crosses its inside face, in the zone
    cuts = []
    for ref, p in sorted(P.items()):
        if not (O.ZONE[2] - 2 <= p["y"] <= O.ZONE[3] + 2):
            continue
        for b in p["boxes"] + [b for m in p["mate"] for b in m[2]]:
            if p["side"] == "F" and b[5] > zr - a.foam_top - 0.5 and b[2] < zr:
                cuts.append(("top", ref, b))
                break
            if (b[2] < zf + a.foam_bot + 0.5) and b[5] > zf and (p["side"] == "B" or b[2] < -M.T):
                cuts.append(("bottom", ref, b))
                break
    lines.append("  the foam is cut round (anything within 0.5 mm of its face): " + ", ".join("%s %s" % (s, r) for s, r, b in cuts))
    # the parts under the end walls (on the slots' bridges): what the gasket meets
    for (y0, y1, gt, gb), name in zip(end_walls(top, bot), ("cold-end", "jack-end")):
        under = []
        for ref, p in sorted(P.items()):
            for b in p["boxes"]:
                if b[1] < y1 and b[4] > y0 and (b[5] > 0.01 or b[2] < -M.T - 0.01):
                    h = b[5] if b[5] > 0.01 else -M.T - b[2]
                    under.append((ref, p["side"], h))
                    break
        hmax = max([h for _, _, h in under], default=0.0)
        lines.append("  the %s wall, y %.2f-%.2f, stands %.2f (top) / %.2f (bottom) off the board over its bridges; on them, "
                     "under it: %s; tallest %.2f mm" % (name, y0, y1, gt, gb, ", ".join("%s(%s %.2f)" % u for u in under)
                                                        or "nothing", hmax))

    # -- the screws
    lines.append("")
    lines.append("MOUNTING (the board's holes: a boss on each pad under the cover; holes outside it are left alone)")
    near = lambda s, x, y: s.near([x, y, -60, x, y, 60], 0.01)
    for (x, y) in O.HOLES:
        zt = ray_z(near(top, x + 2.4, y), x + 2.4, y, -0.3, True)                # the top boss's face on the board
        if zt is None and ray_z(near(bot, x + 2.4, y), x + 2.4, y, -M.T + 0.3, False) is None:
            lines.append("  (%5.1f, %6.1f): outside the cover" % (x, y))
            continue
        zt2 = ray_z(near(top, x + 2.4, y), x + 2.4, y, zt + 0.01, True) if zt is not None else None   # the roof's top
        zb = ray_z(near(bot, x + 2.4, y), x + 2.4, y, -M.T + 0.3, False)         # a PETG boss's face, if any
        top_ok = zt is not None and abs(zt) < 0.05
        if zb is None:                                                          # a hex socket: the brass standoff
            xp = x + (3.8 if x < O.W / 2 else -3.8)                             # in the sleeve, toward the board's middle
            zs = ray_z(near(bot, xp, y), xp, y, -M.T - 0.01, False)              # the sleeve's top
            zf = ray_z(near(bot, xp, y), xp, y, zs - 0.01, False) if zs is not None else None   # the floor's outside
            ls = -M.T - zf if zf is not None else float("nan")
            grip = (zt2 or 0) + M.T
            std = [l for l in (16, 20, 25, 30) if grip + 4.0 <= l <= grip + ls / 2 + 0.01]
            ok = top_ok and abs(ls - 10.0) < 0.05 and std
            lines.append("  (%5.1f, %6.1f): top boss on the board %s; brass standoff M3 x %.1f (board to the floor's outside: "
                         "%.2f mm; its sleeve %.2f mm short of the board); screw from the roof: M3 x %s (%.1f mm into "
                         "the standoff)" % (x, y, "yes" if top_ok else "NO", ls, ls, -M.T - zs if zs else float("nan"),
                                            std[0] if std else "?", (std[0] - grip) if std else 0))
            if not ok:
                fails.append("the mounting at (%.1f, %.1f) does not stack up" % (x, y))
        else:
            zb2 = ray_z(near(bot, x + 2.4, y), x + 2.4, y, zb - 0.01, False)
            ok = top_ok and abs(zb + M.T) < 0.05
            grip = (zt2 or 0) - (zb2 or 0)
            need = grip + 2.4 + 1.0                       # a nut (2.4) and a thread past it
            std = [l for l in (16, 20, 25, 30, 35, 40) if l >= need]
            lines.append("  (%5.1f, %6.1f): bosses on the board %s; grip %.2f mm; with a nut: M3 x %s (%.1f past the nut)"
                         % (x, y, "both" if ok else "NOT BOTH", grip, std[0] if std else "?",
                            (std[0] - grip - 2.4) if std else 0))
            if not ok:
                fails.append("the bosses at (%.1f, %.1f) do not both bear on the board" % (x, y))
    lines.append("")
    if fails:
        lines.append("FAIL (%d):" % len(fails))
        lines += ["  " + f for f in fails]
    else:
        mn = min(r[2] for r in rows)
        lines.append("PASS: nothing touches the cover. Smallest part clearance %.2f mm, smallest mating clearance %.2f mm; "
                     "mass %.1f g" % (mn, min(c for _, c in conn), mass))
    txt = "\n".join(lines) + "\n"
    open(a.out, "w").write(txt)
    print(txt)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
