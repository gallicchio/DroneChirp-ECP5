#!/usr/bin/env python3
"""p30_diag.py - parity item P30 (FRONTEND.md 2.7: the GNSS chain's output-to-input isolation, at least 85-95 dB in
band) on today's lane-0 copper: diagnostic variants of strip_iso.py gnss, model-only (the board file is untouched),
driven at port 9 (U710 D, the sampler's input).  S2g, 2026-11-26, from GNSS p9 (PATH_MODEL.md 11.13.2: FL701.1 <-
U710 D is -73.7 dB over L1).

  a   GND via fences at 1.0 mm pitch both sides of G0_N1's and G0_D's In2 segments (FENCE_OFF off the centreline),
      and both lane-0 cans' wall lines stitched with through vias at WALL_PITCH.  Routing unchanged.
  b   the chain's ends on F.Cu inside the cans: G0_N1 and G0_D cross the can wall on In2 only, between a via
      TUNNEL_IN inside the wall and one outside it, a GND via each side of the crossing; no other stitching.
      The GND fills are voided round the new copper; the old vias' antipads are left (holes of 0.85 mm in the planes).
  c   today's copper with the cans as clip-mounted cans (seam_cans): each wall lifted one mesh cell (0.126 mm) off
      F.Cu, touching it only at its six clips; plus E-field maps at L1 on four planes (DUMP_DIR, --fieldmap).
  ab  b, plus a's fences along whatever In2 of G0_N1 and G0_D is left.
  w   today's copper, the PEC cans with their walls (em_region's fix): the baseline for c and d.
  d   today's copper (PEC cans) without the nets under the cans that aren't the chain's (D_NETS: S_GNSS_EN, +3V3_PLL,
      S_REF_MON, Net-(R521-Pad2)) in the window, their footprints filled with GND; +2V8_GNSS (the chain's) kept.

    p30_diag.py a|b --check            # the added / moved copper and what it had to skip; no EM
    p30_diag.py a|b --run [--threads 5] # out/p30<v>_p9.npz (strip_iso's gnss model on the variant)
    p30_diag.py --report [--img PNG]    # FL701.1 and J701 <- U710 D over L1, today's copper (gnss_p9) and each variant
    p30_diag.py --fieldmap PNG [--json J] # variant c's |E| maps at L1 and each foreign line's excess over its plane

A new GND via is placed only where its pad plus CLR clears every other net's copper on every layer and every other via
by 0.6 mm (centre to centre); the ones skipped are listed.
"""
import argparse
import copy
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SIM = os.path.dirname(HERE)
sys.path.insert(0, SIM)
sys.path.insert(0, HERE)
import extract_rf as X          # noqa: E402
import em_region as ER          # noqa: E402
import strip_iso as SI          # noqa: E402

CLR = 0.15                      # copper-to-copper clearance, mm
VIA = dict(size=0.45, drill=0.25)
VIA_PITCH_MIN = 0.6             # centre to centre, any net
FENCE_PITCH, FENCE_OFF = 1.0, 0.6
WALL_PITCH = 1.25
CANS = [(45.5, 55.8, 60.5, 65.8), (45.5, 67.4, 60.5, 77.4)]     # lane 0's, as strip_iso.gnss
LAYERS = ER.LAYERS
L1 = (1559e6, 1610e6)
GND = "GND"


def short(n):
    return n.split("/")[-1]


def net_of(B, n):
    for s in B["segs"]:
        if short(s["net"]) == n:
            return s["net"]
    raise KeyError(n)


def copper(B):
    """[(layer, net, polygon, kind)] for every copper item near lane 0's window."""
    from shapely.geometry import Polygon, Point, box
    W = box(SI_WIN[0] - 2, SI_WIN[1] - 2, SI_WIN[2] + 2, SI_WIN[3] + 2)
    out = []
    for s in B["segs"]:
        p = Polygon(ER._poly_track(s))
        if p.intersects(W):
            out.append((s["layer"], s["net"], p, "seg"))
    for (ref, num), p in B["pads"].items():
        fp = B["fps"].get(ref)
        if fp is None or p["type"] == "np_thru_hole":
            continue
        lays = [fp["layer"]] if p["type"] in ("smd", "connect") else LAYERS
        for q in X.pad_poly(p):
            try:
                poly = Point(p["x"], p["y"]).buffer(p["w"] / 2) if p["shape"] == "circle" else Polygon(q).buffer(0)
            except Exception:
                continue
            if poly.intersects(W):
                for l in lays:
                    out.append((l, p["net"], poly, "pad %s.%s" % (ref, num)))
    for v in B["vias"]:
        poly = Point(v["x"], v["y"]).buffer(v["size"] / 2)
        if poly.intersects(W):
            for l in LAYERS:
                out.append((l, v.get("net", ""), poly, "via"))
    for fz in B["fills"]:
        poly = Polygon(fz["pts"]).buffer(0)
        if poly.intersects(W):
            out.append((fz["layer"], fz["net"], poly.intersection(W), "fill"))
    return out


SI_WIN = (28.0, 52.0, 68.0, 93.0)


def via_ok(cu, vias, x, y, gnd_net, layers=None):
    """a new GND via at (x, y) spanning `layers` (default all): clear of other nets' copper on those layers and of
    every via."""
    from shapely.geometry import Point
    for v in vias:
        if math.hypot(v["x"] - x, v["y"] - y) < VIA_PITCH_MIN:
            return "via %s at %.2f mm" % (short(v.get("net", "")) or "?", math.hypot(v["x"] - x, v["y"] - y))
    d = Point(x, y).buffer(VIA["size"] / 2 + CLR)
    for (l, n, p, k) in cu:
        if (layers is None or l in layers) and n != gnd_net and p.intersects(d):
            return "%s %s on %s" % (k, short(n) or "(no net)", l)
    return None


SPANS = {"fence": [None, ("In1.Cu", "In2.Cu", "In3.Cu")],      # through, else buried In1-In3 (model-only)
         "wall": [None, ("F.Cu", "In1.Cu", "In2.Cu", "In3.Cu"),   # through, else blind F-In3, F-In2, F-In1
                  ("F.Cu", "In1.Cu", "In2.Cu"), ("F.Cu", "In1.Cu")],    # (model-only)
         "flank": [None]}


def add_vias(B, cu, pts, gnd_net, why, spans=None):
    """GND vias at pts: a through via where it fits, else (variant a) the first partial span in SPANS that fits,
    kept in B["p30_posts"] (a one-cell PEC post between those layers, added to the model by add_posts)."""
    added, skipped = [], []
    allv = lambda: B["vias"] + [dict(x=p["x"], y=p["y"]) for p in B.get("p30_posts", [])]
    for (x, y) in pts:
        r = None
        for lays in (spans or SPANS[why]):
            r = via_ok(cu, allv(), x, y, gnd_net, lays)
            if r is None:
                if lays is None:
                    B["vias"].append(dict(x=float(x), y=float(y), net=gnd_net, **VIA))
                    added.append((round(x, 2), round(y, 2), why, "through"))
                else:
                    B.setdefault("p30_posts", []).append(dict(x=float(x), y=float(y), top=lays[0], bot=lays[-1]))
                    added.append((round(x, 2), round(y, 2), why, "%s-%s" % (lays[0][:3], lays[-1][:3])))
                break
        if r:
            skipped.append((round(x, 2), round(y, 2), r))
    return added, skipped


def add_posts(R, posts):
    """R.build plus B["p30_posts"]: one-cell PEC posts on the nearest mesh lines, as em_region's vias."""
    orig = R.build

    def build(CSX, FDTD, excite):
        ports, info = orig(CSX, FDTD, excite)
        g = CSX.GetGrid()
        xl, yl = np.array(g.GetLines("x")), np.array(g.GetLines("y"))
        m = CSX.AddMetal("p30_posts")
        for p in posts:
            xi, yi = xl[np.argmin(abs(xl - p["x"]))], yl[np.argmin(abs(yl - p["y"]))]
            m.AddBox([xi, yi, ER.Z[p["bot"]]], [xi, yi, ER.Z[p["top"]]], priority=12)
        info["p30_posts"] = len(posts)
        return ports, info
    R.build = build


def along(a, b, pitch, off):
    """points every `pitch` along a->b, offset `off` to each side."""
    (ax, ay), (bx, by) = a, b
    L = math.hypot(bx - ax, by - ay)
    if L < 1e-9:
        return []
    ux, uy = (bx - ax) / L, (by - ay) / L
    nx, ny = -uy, ux
    n = max(1, int(round(L / pitch)))
    out = []
    for i in range(n + 1):
        t = L * i / n
        for s in ((+1, -1) if off else (0,)):
            out.append((ax + ux * t + s * nx * off, ay + uy * t + s * ny * off))
    return out


def variant_a(B):
    cu = copper(B)
    g = net_of(B, GND) if any(short(s["net"]) == GND for s in B["segs"]) else GND
    pts = []
    for s in B["segs"]:
        if short(s["net"]) in ("G0_N1", "G0_D") and s["layer"] == "In2.Cu":
            pts += along(s["a"], s["b"], FENCE_PITCH, FENCE_OFF)
    a1, s1 = add_vias(B, cu, pts, g, "fence")
    pts = []
    for (x0, y0, x1, y1) in CANS:
        for a, b in (((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))):
            pts += along(a, b, WALL_PITCH, 0)
    a2, s2 = add_vias(B, cu, pts, g, "wall")
    return dict(added=a1 + a2, skipped=s1 + s2)


# variant b: the new routes (net, layer, [points]) and vias (net, x, y); the old In2 legs and their vias go
B_ROUTES = {
    "G0_N1": dict(drop_layers=("In2.Cu",), drop_vias=[(56.75, 53.8), (59.35, 60.8)],
                  drop_segs=[((55.96, 53.80), (56.75, 53.80))],
                  segs=[("F.Cu", 0.29, [(55.96, 53.80), (58.15, 53.80), (59.35, 55.00)]),
                        ("In2.Cu", 0.22, [(59.35, 55.00), (59.35, 56.60)]),
                        ("F.Cu", 0.25, [(59.35, 56.60), (59.35, 60.80)])],
                  vias=[(59.35, 55.00), (59.35, 56.60)], flank=[(58.70, 55.80), (60.00, 55.80)]),
    "G0_D": dict(drop_layers=(), drop_vias=[(58.8, 68.6)],
                 drop_segs=[((58.80, 69.52), (58.80, 68.60)), ((58.80, 68.60), (59.75, 69.55)),
                            ((59.75, 69.55), (59.75, 78.60))],
                 segs=[("F.Cu", 0.25, [(58.80, 69.52), (59.50, 69.52), (59.50, 76.60)]),
                       ("In2.Cu", 0.22, [(59.50, 76.60), (59.50, 78.35), (59.75, 78.60)])],
                 vias=[(59.50, 76.60)], flank=[(58.85, 77.40), (60.15, 77.40)]),
    # G0_V3 (LNA3's supply) blocked that F.Cu path at x 59.55: feed it from U705.6 (58.4, 72.8) instead of U705.2
    "G0_V3": dict(drop_layers=(), drop_vias=[],
                  drop_segs=[((58.80, 72.40), (59.55, 72.40)), ((59.55, 72.40), (59.55, 74.15)),
                             ((59.55, 74.15), (55.40, 74.15))],
                  segs=[("F.Cu", 0.20, [(58.40, 72.80), (58.40, 74.15), (55.40, 74.15)])],
                  vias=[], flank=[]),
}


def holefree(P, depth=0):
    """P (a Polygon or MultiPolygon) as polygons without holes: each holed piece is cut by a vertical line through
    its first hole."""
    from shapely.geometry import LineString
    from shapely.ops import split
    out = []
    for q in getattr(P, "geoms", [P]):
        if q.is_empty or q.geom_type != "Polygon":
            continue
        if not q.interiors or depth > 40:
            out.append(q)
            continue
        hx = q.interiors[0].centroid.x
        b = q.bounds
        for r in split(q, LineString([(hx, b[1] - 1), (hx, b[3] + 1)])).geoms:
            out += holefree(r, depth + 1)
    return out


def _near(p, q, tol=0.02):
    return abs(p[0] - q[0]) < tol and abs(p[1] - q[1]) < tol


def variant_b(B):
    from shapely.geometry import Polygon, Point
    from shapely.ops import unary_union
    g = GND
    log = dict(dropped=[], conflicts=[], added=[], skipped=[])
    new_cu = {l: [] for l in LAYERS}
    for n, r in B_ROUTES.items():
        full = net_of(B, n)
        keep = []
        for s in B["segs"]:
            if short(s["net"]) == n and (s["layer"] in r["drop_layers"] or any(
                    (_near(s["a"], a) and _near(s["b"], b)) or (_near(s["a"], b) and _near(s["b"], a))
                    for a, b in r["drop_segs"])):
                log["dropped"].append((n, s["layer"], tuple(round(c, 2) for c in s["a"] + s["b"])))
                continue
            keep.append(s)
        B["segs"] = keep
        nv = len(B["vias"])
        B["vias"] = [v for v in B["vias"] if not (short(v.get("net", "")) == n and
                                                  any(_near((v["x"], v["y"]), q) for q in r["drop_vias"]))]
        log["dropped"].append((n, "vias", nv - len(B["vias"])))
        for (layer, w, pts) in r["segs"]:
            for a, b in zip(pts[:-1], pts[1:]):
                s = dict(a=a, b=b, w=w, layer=layer, net=full)
                B["segs"].append(s)
                new_cu[layer].append((full, Polygon(ER._poly_track(s))))
        for (x, y) in r["vias"]:
            B["vias"].append(dict(x=x, y=y, net=full, **VIA))
            for l in LAYERS:
                new_cu[l].append((full, Point(x, y).buffer(VIA["size"] / 2)))
    # conflicts: the new copper against every other net's copper except the GND fills, which get voided
    cu = copper(B)
    for l in LAYERS:
        for (n, p) in new_cu[l]:
            for (l2, n2, p2, k) in cu:
                if l2 == l and n2 != n and not (k == "fill" and short(n2) == GND) and p.buffer(CLR).intersects(p2):
                    log["conflicts"].append((short(n), l, k, short(n2)))
    voids = {l: unary_union([p.buffer(CLR + 0.05) for (_, p) in new_cu[l]]) for l in LAYERS if new_cu[l]}
    for fz in B["fills"]:
        if short(fz["net"]) == GND and fz["layer"] in voids:
            P = Polygon(fz["pts"]).buffer(0)
            if P.intersects(voids[fz["layer"]]):
                fz["_poly"] = P.difference(voids[fz["layer"]])
    fills = []
    for fz in B["fills"]:
        P = fz.pop("_poly", None)
        if P is None:
            fills.append(fz)
            continue
        for q in holefree(P):                            # a fill record is an exterior only
            if q.area >= 1e-4:
                fills.append(dict(net=fz["net"], layer=fz["layer"], pts=[tuple(c) for c in q.exterior.coords]))
    B["fills"] = fills
    cu = copper(B)
    pts = [p for r in B_ROUTES.values() for p in r["flank"]]
    a, s = add_vias(B, cu, pts, g, "flank")
    log["added"], log["skipped"] = a, s
    return log


D_NETS = ("S_GNSS_EN", "+3V3_PLL", "S_REF_MON", "Net-(R521-Pad2)")    # variant d: the foreign nets under the cans
D_FILL = 0.35                   # the removed copper's footprint (its clearance void), mm beyond the copper


def variant_d(B):
    """today's copper without D_NETS' segments and vias in the window (+2 mm); their footprints filled with GND on
    each layer where the fill joins existing GND fill (no floating islands), clear of other nets by CLR."""
    from shapely.geometry import Polygon, Point, box
    from shapely.ops import unary_union
    W = box(SI_WIN[0] - 2, SI_WIN[1] - 2, SI_WIN[2] + 2, SI_WIN[3] + 2)
    gone = {l: [] for l in LAYERS}
    log = dict(removed_segs=0, removed_vias=0, fill_mm2={}, floating_dropped=0)
    keep = []
    for s in B["segs"]:
        p = Polygon(ER._poly_track(s))
        if short(s["net"]) in D_NETS and p.intersects(W):
            if s["layer"] in gone:
                gone[s["layer"]].append(p)
            log["removed_segs"] += 1
            continue
        keep.append(s)
    B["segs"] = keep
    keepv = []
    for v in B["vias"]:
        if short(v.get("net", "")) in D_NETS and W.contains(Point(v["x"], v["y"])):
            for l in LAYERS:
                gone[l].append(Point(v["x"], v["y"]).buffer(v["size"] / 2))
            log["removed_vias"] += 1
            continue
        keepv.append(v)
    B["vias"] = keepv
    cu = copper(B)
    for l in LAYERS:
        if not gone[l]:
            continue
        patch = unary_union([g.buffer(D_FILL) for g in gone[l]]).intersection(W)
        other = unary_union([p.buffer(CLR) for (l2, n, p, k) in cu if l2 == l and short(n) != GND])
        gfill = unary_union([p for (l2, n, p, k) in cu if l2 == l and short(n) == GND and k == "fill"])
        patch = patch.difference(other)
        area = 0.0
        for q in getattr(patch, "geoms", [patch]):
            if q.is_empty or q.geom_type != "Polygon" or q.area < 1e-3:
                continue
            if not q.buffer(0.01).intersects(gfill):
                log["floating_dropped"] += 1
                continue
            for h in holefree(q):
                if h.area >= 1e-4:
                    B["fills"].append(dict(net=GND, layer=l, pts=[tuple(c) for c in h.exterior.coords]))
                    area += h.area
        log["fill_mm2"][l] = round(area, 1)
    return log


def variant_ab(B):
    """b, plus a's fences (FENCE_PITCH, FENCE_OFF; through, else In1-In3) along whatever In2 of G0_N1 / G0_D is left."""
    log = variant_b(B)
    cu = copper(B)
    pts = []
    for s in B["segs"]:
        if short(s["net"]) in ("G0_N1", "G0_D") and s["layer"] == "In2.Cu":
            pts += along(s["a"], s["b"], FENCE_PITCH, FENCE_OFF)
    a, k = add_vias(B, cu, pts, GND, "fence")
    log["added"] = log["added"] + a
    log["skipped"] = log["skipped"] + k
    return log


def build(v):
    B = copy.deepcopy(X.load(SI.BOARD))
    B["pads"] = dict(B["pads"])
    log = (variant_a(B) if v == "a" else variant_b(B) if v == "b" else variant_d(B) if v == "d"
           else variant_ab(B) if v == "ab"
           else dict(seam="today's copper; cans per seam_cans") if v == "c" else dict(baseline="today's copper"))
    return B, log


DUMP_F = 1.575e9                # the field maps' frequency (L1)
DUMP_DIR = os.path.join(os.path.dirname(SIM), "build", "em_runs", "p30_dumps")


def dump_planes(Z=None):
    """the field maps' planes: mid In1-In2, mid In2-In3 (the In2 lines' and In3's S_GNSS_EN's fields), mid In3-In4,
    and 1.0 mm above F.Cu (inside the cans).  Z: a region's own planes (an eight-layer board's, P31), else ER.Z."""
    Z = Z or ER.Z
    return {"In1-In2": (Z["In1.Cu"] + Z["In2.Cu"]) / 2, "In2-In3": (Z["In2.Cu"] + Z["In3.Cu"]) / 2,
            "In3-In4": (Z["In3.Cu"] + Z["In4.Cu"]) / 2, "F+1mm": Z["F.Cu"] + 1.0}


def seam_cans(R, tag):
    """variant c, the cans as Harwin's clip-mounted cans: each wall lifted one mesh cell off F.Cu (0.126 mm, more than
    a can resting on solder mask, so pessimistic), touching F.Cu only at its six clips (SH7x1-SH7x6, 2.3 mm along the
    wall); the lid as before.  The mesh is the PEC-can model's.  Adds E-field maps at DUMP_F (dump_planes), kept in
    DUMP_DIR/<tag>_<plane>.h5."""
    cans = list(R.cans)
    ml = R.mesh_lines()
    R.mesh_lines = lambda: ml
    R.cans = []
    zF = ER.Z["F.Cu"]
    z1 = float(min(z for z in ml[2] if z > zF + 1e-6))
    clips = [(r, p) for (r, n), p in R.B["pads"].items() if r.startswith("SH7") and p["w"] > 1]
    orig = R.build

    sx = lambda v: float(ml[0][np.argmin(abs(np.asarray(ml[0]) - v))])     # walls on mesh lines (em_region's fix)
    sy = lambda v: float(ml[1][np.argmin(abs(np.asarray(ml[1]) - v))])

    def build(CSX, FDTD, excite):
        ports, info = orig(CSX, FDTD, excite)
        m = CSX.AddMetal("p30_cans")
        nc = 0
        for (x0, y0, x1, y1, h) in [(sx(c[0]), sy(c[1]), sx(c[2]), sy(c[3]), c[4]) for c in cans]:
            t = zF + h
            for a, b in (([x0, y0, z1], [x1, y0, t]), ([x0, y1, z1], [x1, y1, t]), ([x0, y0, z1], [x0, y1, t]),
                         ([x1, y0, z1], [x1, y1, t]), ([x0, y0, t], [x1, y1, t])):
                m.AddBox(a, b, priority=13)
            for r, p in clips:
                L = max(p["w"], p["h"]) / 2
                py, px = sy(p["y"]), sx(p["x"])
                if abs(py - y0) < 1e-6 or abs(py - y1) < 1e-6:
                    if x0 - 0.1 <= p["x"] <= x1 + 0.1:
                        m.AddBox([max(x0, p["x"] - L), py, zF], [min(x1, p["x"] + L), py, z1], priority=13)
                        nc += 1
                elif abs(px - x0) < 1e-6 or abs(px - x1) < 1e-6:
                    if y0 - 0.1 <= p["y"] <= y1 + 0.1:
                        m.AddBox([px, max(y0, p["y"] - L), zF], [px, min(y1, p["y"] + L), z1], priority=13)
                        nc += 1
        xl, yl = ml[0], ml[1]
        for name, z in dump_planes().items():
            CSX.AddDump("p30_E_" + name, dump_type=10, dump_mode=0, file_type=1, frequency=[DUMP_F]).AddBox(
                [xl[0], yl[0], z], [xl[-1], yl[-1], z])
        info.update(seam_gap_mm=round(z1 - zF, 4), clip_contacts=nc)
        print("seam_cans: gap %.4f mm, %d clip contacts" % (z1 - zF, nc), flush=True)
        return ports, info
    R.build = build
    keep_dumps(tag)


def keep_dumps(tag):
    """em_region.Region.run removes its sim directory after the run: copy the field maps out first."""
    import shutil
    orig = shutil.rmtree

    def rmtree(path, *a, **k):
        if ("emr_%s_p" % tag) in str(path) and os.path.isdir(path):
            os.makedirs(DUMP_DIR, exist_ok=True)
            for f in os.listdir(path):
                if f.startswith("p30_E_"):
                    shutil.copy(os.path.join(path, f), os.path.join(DUMP_DIR, "%s_%s" % (tag, f)))
        return orig(path, *a, **k)
    shutil.rmtree = rmtree


def patched(B):
    orig = X.load

    def load(path, *a, **k):
        if os.path.abspath(path) == os.path.abspath(SI.BOARD):
            return copy.deepcopy(B)
        return orig(path, *a, **k)
    X.load = load


def report(img=None, extra=()):
    db = lambda x: 20 * np.log10(np.maximum(np.abs(x), 1e-15))
    res = {}
    for tag, name in (("gnss", "today's copper (gnss p9, lid-only cans)"), ("p30w", "w: today's copper, walled PEC cans"), ("p30a", "a: fences + wall stitching"),
                      ("p30b", "b: ends on F.Cu, wall tunnels"), ("p30c", "c: today's copper, seamed cans"),
                      ("p30d", "d: without the foreign nets under the cans"),
                      ("p30aw", "a, walled, L1 pulse"), ("p30bw", "b, walled, L1 pulse"),
                      ("p30abw", "a + b, walled, L1 pulse")) + tuple((t, t) for t in extra):
        tg, k = (tag.split(":") + ["9"])[:2]               # TAG or TAG:K (the ECP5's models drive port 3)
        p = os.path.join(ER.OUT, "%s_p%s.npz" % (tg, k))
        if not os.path.exists(p):
            continue
        d = np.load(p)
        f, S = d["f"], d["S"]
        s = (f >= L1[0]) & (f <= L1[1])
        r = dict(FL701_L1_db=round(float(db(S[1][s]).max()), 1), J701_L1_db=round(float(db(S[0][s]).max()), 1),
                 FL701_at_1p2_2_db=[round(float(db(S[1][np.argmin(abs(f - x))])), 1) for x in (1.2e9, 2.0e9)])
        r["isolation_db"] = -max(r["FL701_L1_db"], r["J701_L1_db"])
        r["vs_85_db"], r["vs_95_db"] = round(r["isolation_db"] - 85, 1), round(r["isolation_db"] - 95, 1)
        res[name] = r
        res[name]["_curve"] = (f, S, tag)
    for k, r in res.items():
        print(k, json.dumps({a: b for a, b in r.items() if a != "_curve"}))
    if img and res:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(figsize=(8.5, 5.0))
        for k, r in res.items():
            f, S, tag = r["_curve"]
            if tag in ("gnss", "p30a", "p30b"):             # the 6 GHz pulse's runs: their floor is about -90 dB at L1
                continue
            m = f <= 3e9
            ax.plot(f[m] / 1e9, db(S[1][m]), label="FL701.1 <- U710 D, " + k)
        ax.axvspan(L1[0] / 1e9, L1[1] / 1e9, color="0.85")
        ax.axhline(-85, color="C3", ls="--", lw=0.9, label="-85 dB (FRONTEND 2.7, 73 dB gain + 12)")
        ax.axhline(-95, color="C3", ls=":", lw=0.9, label="-95 dB (+ 22)")
        ax.set_xlabel("GHz")
        ax.set_ylabel("dB")
        ax.set_title("P30: lane 0's sampler input into its chain input (EM, region model)")
        ax.grid(alpha=0.3)
        ax.legend(fontsize=7, loc="lower right")
        ax.set_ylim(-125, -60)
        fig.tight_layout()
        fig.savefig(img, dpi=130)
        print("wrote", img)
    return {k: {a: b for a, b in r.items() if a != "_curve"} for k, r in res.items()}


def plot(img):
    """lane 0's chain ends and what runs near them, today and in each variant (In2, In3, B.Cu; the cans)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle
    col = {"G0_N1": "C0", "G0_D": "C3", "S_GNSS_EN": "C2", "+3V3_PLL": "C1", "Net-(R521-Pad2)": "C4", "G0_V3": "C5",
           "S_REF_MON": "C8", "+2V8_GNSS": "C9"}
    ls = {"F.Cu": "-", "In2.Cu": "--", "In3.Cu": ":", "B.Cu": "-."}
    fig, axs = plt.subplots(1, 3, figsize=(15, 6.6), sharex=True, sharey=True)
    for ax, (v, title) in zip(axs, ((None, "today (RC1)"), ("a", "a: fences + wall stitching"),
                                    ("b", "b: ends on F.Cu, wall tunnels"))):
        B = copy.deepcopy(X.load(SI.BOARD)) if v is None else build(v)[0]
        for c in CANS:
            ax.add_patch(Rectangle(c[:2], c[2] - c[0], c[3] - c[1], fill=False, color="0.4", lw=1.2))
        seen = set()
        for s in B["segs"]:
            n = short(s["net"])
            if n in col and s["layer"] in ls:
                lab = n if (n not in seen and v is None) else None
                seen.add(n)
                ax.plot([s["a"][0], s["b"][0]], [s["a"][1], s["b"][1]], ls[s["layer"]], color=col[n],
                        lw=1.6 if n.startswith("G0_") else 1.0, label=lab)
        for vv in B["vias"]:
            n = short(vv.get("net", ""))
            ax.plot(vv["x"], vv["y"], "o", ms=3, color=col.get(n, "k") if n != GND else "0.6", mfc="none")
        if v == "a":
            for p in B.get("p30_posts", []):
                ax.plot(p["x"], p["y"], "s", ms=3, color="k")
            ax.plot([], [], "s", ms=3, color="k", label="added post, blind/buried (model-only)")
            ax.plot([], [], "o", ms=3, color="0.6", mfc="none", label="GND via (incl. added through)")
        for (r, num), p in B["pads"].items():
            if (r, num) in (("FL701", "1"), ("U710", "2"), ("C701", "1"), ("C702", "2")):
                ax.plot(p["x"], p["y"], "*", ms=9, color="k")
                ax.annotate("%s.%s" % (r, num), (p["x"], p["y"]), fontsize=7, xytext=(3, 3), textcoords="offset points")
        ax.set_title(title, fontsize=10)
        ax.set_xlim(43, 64)
        ax.set_ylim(84, 51)
        ax.set_aspect("equal")
        ax.grid(alpha=0.2)
        ax.set_xlabel("x, mm")
    axs[0].set_ylabel("y, mm")
    h0, l0 = axs[0].get_legend_handles_labels()
    h1, l1 = axs[1].get_legend_handles_labels()
    fig.legend(h0 + h1, l0 + l1, fontsize=7, loc="lower center", ncol=6)
    fig.suptitle("P30: lane 0's GNSS chain ends (G0_N1 in, G0_D out) and the lines under the cans "
                 "(solid F.Cu, dashed In2, dotted In3, dash-dot B.Cu)", fontsize=10)
    fig.tight_layout(rect=(0, 0.07, 1, 1))
    fig.savefig(img, dpi=120)
    print("wrote", img)


def read_dump(path):
    """an openEMS FD field dump (HDF5): x, y in mm and |E| (V/m, all components) on its plane."""
    import h5py
    with h5py.File(path, "r") as h:
        x, y = np.array(h["Mesh/x"]), np.array(h["Mesh/y"])
        g = h["FieldData/FD"]
        if "f0" in g:                                     # one complex dataset, d_order NXYZ
            E = np.array(g["f0"])
            if E.dtype.names:                             # a compound (r, i)
                E = E[E.dtype.names[0]] + 1j * E[E.dtype.names[1]]
        else:
            E = np.array(g["f0_real"]) + 1j * np.array(g["f0_imag"])
        scale = float(h["Mesh"].attrs.get("mesh_scaling", 1e-3))
    if x.max() < 1.0:                                     # metres (whatever mesh_scaling says)
        x, y = x * 1e3, y * 1e3
    E = np.sqrt((np.abs(E) ** 2).sum(0)).squeeze()        # (3, nx, ny, 1) -> |E|[ix, iy]
    return x, y, E


def fieldmap(tag, img, lines_json=None, board=None, box=(42, 65, 50, 85), cans=None, col=None,
             excess_nets=("S_GNSS_EN", "+3V3_PLL"), inner=(45, 61, 53, 80), title=None):
    """the field maps of a seam_cans run at DUMP_F: |E| in dB on each plane, the lines under the cans drawn over, and
    |E| along S_GNSS_EN and +3V3_PLL against the plane's level 1.5 mm to each side (the line's excess, dB)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle
    B = X.load(board or SI.BOARD)          # S2h: board, box (x0, x1, y0, y1), cans, col, excess_nets, inner for others
    col = col or {"G0_N1": "C0", "G0_D": "C3", "S_GNSS_EN": "lime", "+3V3_PLL": "orange", "Net-(R521-Pad2)": "violet",
                  "S_REF_MON": "yellow"}
    cans = cans if cans is not None else CANS
    planes = list(dump_planes())
    fig, axs = plt.subplots(1, len(planes), figsize=(4.4 * len(planes), 6.4), sharex=True, sharey=True)
    out = {}
    ref = None
    for ax, name in zip(axs, planes):
        f = os.path.join(DUMP_DIR, "%s_p30_E_%s.h5" % (tag, name))
        if not os.path.exists(f):
            continue
        x, y, E = read_dump(f)
        ref = ref or float(E.max())
        dbm = 20 * np.log10(np.maximum(E / ref, 1e-12))
        sx = (x > box[0]) & (x < box[1])
        sy = (y > box[2]) & (y < box[3])
        im = ax.pcolormesh(x[sx], y[sy], dbm[np.ix_(sx, sy)].T, vmin=-110, vmax=-20, cmap="viridis", shading="auto")
        for c in cans:
            ax.add_patch(Rectangle(c[:2], c[2] - c[0], c[3] - c[1], fill=False, color="w", lw=0.8))
        for sg in B["segs"]:
            n = short(sg["net"])
            if n in col:
                ax.plot([sg["a"][0], sg["b"][0]], [sg["a"][1], sg["b"][1]], color=col[n], lw=0.7,
                        ls="-" if sg["layer"] in ("In2.Cu", "In3.Cu") else ":")
        ax.set_title(name, fontsize=9)
        ax.set_xlim(box[0], box[1])
        ax.set_ylim(box[3], box[2])
        ax.set_aspect("equal")
        # each line's excess over the plane 1.5 mm to each side, along its In2/In3 run within the cans' span
        ix = lambda v: int(np.argmin(abs(x - v)))
        iy = lambda v: int(np.argmin(abs(y - v)))
        ex = {}
        for n in excess_nets:
            vals = []
            for sg in B["segs"]:
                if short(sg["net"]) != n or sg["layer"] not in ("In2.Cu", "In3.Cu"):
                    continue
                (ax_, ay), (bx, by) = sg["a"], sg["b"]
                L = math.hypot(bx - ax_, by - ay)
                if L < 0.5:
                    continue
                nx_, ny_ = -(by - ay) / L, (bx - ax_) / L
                for t in np.linspace(0, 1, max(2, int(L / 0.5))):
                    px, py = ax_ + t * (bx - ax_), ay + t * (by - ay)
                    if not (inner[0] <= px <= inner[1] and inner[2] <= py <= inner[3]):
                        continue
                    on = E[ix(px), iy(py)]
                    side = 0.5 * (E[ix(px + 1.5 * nx_), iy(py + 1.5 * ny_)] + E[ix(px - 1.5 * nx_), iy(py - 1.5 * ny_)])
                    vals.append(20 * np.log10(max(on, 1e-30) / max(side, 1e-30)))
            if vals:
                ex[n] = dict(median_excess_db=round(float(np.median(vals)), 1), max_excess_db=round(float(np.max(vals)), 1),
                             n=len(vals))
        out[name] = ex
    fig.colorbar(im, ax=axs, shrink=0.6, label="|E| at %.4g GHz, dB re the plane-set's peak" % (DUMP_F / 1e9))
    fig.suptitle(title or ("P30 %s: U710 D driven; the field on each plane (white: cans; green S_GNSS_EN, orange "
                           "+3V3_PLL, violet R521 net, yellow S_REF_MON, blue G0_N1, red G0_D)" % tag), fontsize=9)
    fig.savefig(img, dpi=110)
    print("wrote", img)
    print(json.dumps(out))
    if lines_json:
        json.dump(out, open(lines_json, "w"), indent=1)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("variant", nargs="?", choices=("a", "b", "c", "d", "w", "ab"))
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--threads", type=int, default=5)
    ap.add_argument("--f0", type=float, default=None, help="the pulse's centre, Hz (em_region.PULSE; default 6 GHz)")
    ap.add_argument("--fc", type=float, default=None, help="the pulse's 20 dB half-width, Hz")
    ap.add_argument("--end-crit", type=float, default=1e-5, help="openEMS's energy end criterion (1e-5: -50 dB)")
    ap.add_argument("--nrts", type=int, default=200_000)
    ap.add_argument("--suffix", default="", help="out/p30<v><suffix>_p9.npz (no '_p'); 'w' for a/b rerun with walls")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--img", default=None)
    ap.add_argument("--json", default=None)
    ap.add_argument("--tags", default="", help="--report: more strip_iso tags whose p9 to add (e.g. gnssL1fix,gnss1L1fix, or "
                    "TAG:K for excitation K, as gnssE5L1:3; port 2 is the first SAW's input on every model)")
    ap.add_argument("--plot", default=None, help="the variants' geometry to this PNG")
    ap.add_argument("--fieldmap", default=None, help="variant c's field maps to this PNG (and --json)")
    ap.add_argument("--fieldmap-e5l1", default=None, help="S2h: the ECP5 lane-1 run's maps (strip_iso gnss1_e5 --dump, "
                    "tag gnss1E5L1cd on build/e5_s2h/p30c_frozen.kicad_pcb) to this PNG (and --json)")
    ap.add_argument("--e5l1-tag", default="gnss1E5L1cd", help="S2h: --fieldmap-e5l1's run (strip_iso --dump tag)")
    ap.add_argument("--e5l1-board", default="p30c_frozen.kicad_pcb", help="S2h: --fieldmap-e5l1's board in build/e5_s2h")
    a = ap.parse_args()
    if a.fieldmap:
        fieldmap("p30c", a.fieldmap, a.json)
        return 0
    if a.fieldmap_e5l1:
        fieldmap(a.e5l1_tag, a.fieldmap_e5l1, a.json,
                 board=os.path.join(os.path.dirname(SIM), "build", "e5_s2h", a.e5l1_board),
                 box=(62, 92, 132, 170), cans=[(69.5, 135.8, 84.5, 145.8), (69.5, 147.4, 84.5, 157.4)],
                 col={"G1_N1": "C0", "G1_D": "C3", "G1_VT": "orange", "G0_MUX_P": "violet", "G1_MUX_P": "yellow",
                      "S_GNSS_EN": "lime"},
                 excess_nets=("G1_VT", "S_GNSS_EN", "G1_MUX_P"), inner=(64, 90, 134, 168),
                 title="P30, the ECP5's lane 1 (" + a.e5l1_board.split("_")[0] + ", " + a.e5l1_tag + "): U810 D driven at L1; the field on each plane (white: cans; "
                       "blue G1_N1, red G1_D, orange G1_VT, violet G0_MUX_P, yellow G1_MUX_P, green S_GNSS_EN)")
        return 0
    if a.plot:
        plot(a.plot)
        return 0
    if a.report:
        r = report(a.img, [t for t in a.tags.split(",") if t])
        if a.json:
            json.dump(r, open(a.json, "w"), indent=1)
        return 0
    B, log = build(a.variant)
    print(json.dumps({k: (v if not isinstance(v, list) else (len(v), v[:40])) for k, v in log.items()}, default=str))
    if a.check:
        return 0
    if a.run:
        patched(B)
        R, meta = SI.gnss()
        add_posts(R, B.get("p30_posts", []))
        if a.variant == "c":
            seam_cans(R, "p30c")
        print(json.dumps(meta, default=str)[:300], flush=True)
        if a.f0:
            ER.PULSE = (a.f0, a.fc or a.f0)
        ob = R.build

        def build_info(CSX, FDTD, excite):
            ports, info = ob(CSX, FDTD, excite)
            info.update(pulse=list(ER.PULSE), end_crit=a.end_crit)
            return ports, info
        R.build = build_info
        print(R.run(excite=9, threads=a.threads, tag="p30" + a.variant + a.suffix, end_crit=a.end_crit, nrts=a.nrts),
              flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
