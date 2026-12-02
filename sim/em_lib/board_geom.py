#!/usr/bin/env python3
"""board_geom.py - the copper of a KiCad board as shapely geometry, layer by layer and net by net, in a window.

Shared by both boards (sim/em_lib, docs/SIMULATION_PLAN.md section 1).  It reads the .kicad_pcb with tools/sexp.py (no
KiCad needed) and caches a compact list of items in build/em_lib/<board>.items.pkl (rebuilt when the board changes):

    tracks   (layer, net, x0, y0, x1, y1, width)
    vias     (x, y, size, drill, net, layers)                       layers: the via's span, e.g. ("F.Cu", "B.Cu")
    pads     (ref, num, net, layers, shapely polygon, drill, pad type, (x, y))
    fills    (layer, net, shapely polygon)                           the zones' filled polygons, as KiCad filled them

    B = Board(path)
    w = B.window(x0, y0, x1, y1)            # Window: copper[layer][net] -> (Multi)Polygon, vias, drills, pads
    w.copper["F.Cu"]["GND"]                 # every GND copper on F.Cu inside the window
    B.footprint("J201")                     # the footprint's position, rotation, layer and pads

Coordinates are mm, y down, in the design frame (tools/board_frame.py: the outline's top-left corner at (25, 25),
wherever the file's board sits on its page; the file's own coordinates for a board that was never moved).  Nothing
here edits a board.
"""
import hashlib
import math
import os
import pickle
import sys

from shapely import affinity
from shapely.geometry import Point, Polygon, box, LineString
from shapely.ops import unary_union

HERE = os.path.dirname(os.path.abspath(__file__))
SIM = os.path.dirname(HERE)
ROOT = os.path.dirname(SIM)
sys.path.insert(0, os.path.join(ROOT, "tools"))
CACHE = os.path.join(ROOT, "build", "em_lib")
CU = ("F.Cu", "In1.Cu", "In2.Cu", "In3.Cu", "In4.Cu", "B.Cu")
CU8 = ("F.Cu", "In1.Cu", "In2.Cu", "In3.Cu", "In4.Cu", "In5.Cu", "In6.Cu", "B.Cu")    # P31: an eight-layer board


def cu_of(path):
    """A board file's copper layers (P31; S4): CU8 for an eight-layer board, else the six-layer CU."""
    sys.path.insert(0, HERE)
    import stacks
    return CU8 if stacks.n_cu_of(path) == 8 else CU


def _xy(node):
    from sexp import val
    return float(val(node, 1)), float(val(node, 2))


def _rot(x, y, deg):
    """KiCad's rotation (y down, positive angle counter-clockwise on screen)."""
    a = math.radians(deg)
    return x * math.cos(a) + y * math.sin(a), -x * math.sin(a) + y * math.cos(a)


def _pad_shape(shape, sx, sy, rr, prims):
    """The pad's outline about its own centre, unrotated."""
    if shape == "circle":
        return Point(0, 0).buffer(sx / 2, 32)
    if shape == "oval":
        r = min(sx, sy) / 2
        if sx >= sy:
            return LineString([(-sx / 2 + r, 0), (sx / 2 - r, 0)]).buffer(r, 16)
        return LineString([(0, -sy / 2 + r), (0, sy / 2 - r)]).buffer(r, 16)
    if shape == "roundrect" and rr > 0:
        r = rr * min(sx, sy)
        return box(-sx / 2 + r, -sy / 2 + r, sx / 2 - r, sy / 2 - r).buffer(r, 8)
    if shape == "custom" and prims:
        return unary_union([box(-sx / 2, -sy / 2, sx / 2, sy / 2)] + prims)
    return box(-sx / 2, -sy / 2, sx / 2, sy / 2)


def _layers_of(names, cu=CU):
    out = []
    for n in names:
        if n in ("*.Cu", "F&B.Cu"):
            out += list(cu) if n == "*.Cu" else ["F.Cu", "B.Cu"]
        elif n in cu:
            out.append(n)
    return tuple(dict.fromkeys(out))


def read_items(path):
    from sexp import kids, kid, val, head
    import board_frame                    # tools/board_frame.py (2026-12-01): every board is read in the design frame
    cu = cu_of(path)
    root = board_frame.parse(path)[0]
    tracks, vias, pads, fills = [], [], [], []
    for n in root[1:]:
        if not isinstance(n, list):
            continue
        h = head(n)
        if h == "segment":
            a, b = _xy(kid(n, "start")), _xy(kid(n, "end"))
            net = val(kid(n, "net")) if kid(n, "net") else ""
            tracks.append((val(kid(n, "layer")), net, a[0], a[1], b[0], b[1], float(val(kid(n, "width")))))
        elif h == "arc":
            a, m, b = _xy(kid(n, "start")), _xy(kid(n, "mid")), _xy(kid(n, "end"))
            net = val(kid(n, "net")) if kid(n, "net") else ""
            w = float(val(kid(n, "width")))
            for p, q in ((a, m), (m, b)):           # two chords: good enough for a window's copper
                tracks.append((val(kid(n, "layer")), net, p[0], p[1], q[0], q[1], w))
        elif h == "via":
            x, y = _xy(kid(n, "at"))
            ly = kid(n, "layers")
            vias.append((x, y, float(val(kid(n, "size"))), float(val(kid(n, "drill"))),
                         val(kid(n, "net")) if kid(n, "net") else "", tuple(val(ly, i) for i in range(1, len(ly)))))
        elif h == "zone":
            net = val(kid(n, "net")) if kid(n, "net") else (val(kid(n, "net_name")) if kid(n, "net_name") else "")
            for fp in kids(n, "filled_polygon"):
                pts = kid(fp, "pts")
                xy = [_xy(p) for p in pts[1:] if isinstance(p, list) and head(p) == "xy"]
                if len(xy) >= 3:
                    poly = Polygon(xy)
                    if not poly.is_valid:
                        poly = poly.buffer(0)
                    fills.append((val(kid(fp, "layer")), net, poly))
        elif h == "footprint":
            X, Y = _xy(kid(n, "at"))
            at = kid(n, "at")
            th = float(val(at, 3)) if len(at) > 3 else 0.0
            ref = ""
            for p in kids(n, "property"):
                if val(p, 1) == "Reference":
                    ref = val(p, 2)
            for p in kids(n, "pad"):
                num, ptype, shape = val(p, 1), val(p, 2), val(p, 3)
                pat = kid(p, "at")
                px, py = float(val(pat, 1)), float(val(pat, 2))
                pr = float(val(pat, 3)) if len(pat) > 3 else 0.0
                sz = kid(p, "size")
                sx, sy = float(val(sz, 1)), float(val(sz, 2))
                rr = float(val(kid(p, "roundrect_rratio"))) if kid(p, "roundrect_rratio") else 0.0
                prims = []
                if kid(p, "primitives"):
                    for g in kid(p, "primitives")[1:]:
                        if isinstance(g, list) and head(g) == "gr_poly":
                            xy = [_xy(q) for q in kid(g, "pts")[1:] if isinstance(q, list) and head(q) == "xy"]
                            if len(xy) >= 3:
                                prims.append(Polygon(xy).buffer(0))
                        elif isinstance(g, list) and head(g) == "gr_circle":
                            c, e = _xy(kid(g, "center")), _xy(kid(g, "end"))
                            prims.append(Point(c).buffer(math.hypot(e[0] - c[0], e[1] - c[1]), 16))
                        elif isinstance(g, list) and head(g) == "gr_line":
                            s, e = _xy(kid(g, "start")), _xy(kid(g, "end"))
                            prims.append(LineString([s, e]).buffer(float(val(kid(g, "width"))) / 2, 8))
                shp = _pad_shape(shape, sx, sy, rr, prims)
                # pad orientation in the file is absolute; its position is the footprint's frame
                shp = affinity.rotate(shp, -pr, origin=(0, 0))
                cx, cy = _rot(px, py, th)
                shp = affinity.translate(shp, X + cx, Y + cy)
                dr = kid(p, "drill")
                drill = None
                if dr is not None and len(dr) > 1:
                    v = [x for x in dr[1:] if not isinstance(x, list)]
                    if v and v[0][1] == "oval":
                        drill = (float(v[1][1]), float(v[2][1]) if len(v) > 2 else float(v[1][1]))
                    elif v:
                        drill = (float(v[0][1]),) * 2
                ly = kid(p, "layers")
                lays = _layers_of([val(ly, i) for i in range(1, len(ly))], cu)
                if ptype == "thru_hole" and kid(p, "remove_unused_layers") is not None \
                        and val(kid(p, "remove_unused_layers")) == "yes":
                    lays = tuple(l for l in lays if l in ("F.Cu", "B.Cu"))
                net = val(kid(p, "net")) if kid(p, "net") else ""
                pads.append((ref, num, net, lays, shp, drill, ptype, (X + cx, Y + cy), th))
    return dict(tracks=tracks, vias=vias, pads=pads, fills=fills)


class Window:
    """The copper inside a rectangle: copper[layer][net] -> geometry, plus vias, drills and pads."""

    def __init__(self, B, x0, y0, x1, y1):
        self.rect = box(x0, y0, x1, y1)
        self.bounds = (x0, y0, x1, y1)
        r = self.rect
        CU_ = getattr(B, "cu", CU)
        cu = {l: {} for l in CU_}

        def add(layer, net, g):
            if layer in cu and g.intersects(r):
                cu[layer].setdefault(net, []).append(g.intersection(r))
        for (l, net, xa, ya, xb, yb, w) in B.items["tracks"]:
            if max(xa, xb) + w < x0 or min(xa, xb) - w > x1 or max(ya, yb) + w < y0 or min(ya, yb) - w > y1:
                continue
            add(l, net, LineString([(xa, ya), (xb, yb)]).buffer(w / 2, 8) if (xa, ya) != (xb, yb)
                else Point(xa, ya).buffer(w / 2, 8))
        self.vias = []
        for (x, y, s, d, net, lays) in B.items["vias"]:
            if x0 - s < x < x1 + s and y0 - s < y < y1 + s:
                self.vias.append(dict(x=x, y=y, size=s, drill=d, net=net, layers=lays))
                i0, i1 = CU_.index(lays[0]), CU_.index(lays[-1])
                order = list(CU_)
                depth = {l: k for k, l in enumerate(order)}
                lo, hi = sorted((depth[lays[0]], depth[lays[-1]]))
                for l in order[lo:hi + 1]:
                    add(l, net, Point(x, y).buffer(s / 2, 16))
        self.pads = []
        for (ref, num, net, lays, shp, drill, ptype, c, th) in B.items["pads"]:
            if not shp.intersects(r):
                continue
            self.pads.append(dict(ref=ref, num=num, net=net, layers=lays, shape=shp, drill=drill, type=ptype, xy=c))
            for l in lays:
                add(l, net, shp)
        for (l, net, g) in B.items["fills"]:
            add(l, net, g)
        self.copper = {l: {n: unary_union(gs) for n, gs in d.items()} for l, d in cu.items()}
        self.drills = [dict(x=p["xy"][0], y=p["xy"][1], d=p["drill"][0], net=p["net"], ref=p["ref"], num=p["num"],
                            plated=p["type"] == "thru_hole") for p in self.pads if p["drill"]]
        self.drills += [dict(x=v["x"], y=v["y"], d=v["drill"], net=v["net"], ref="via", num="", plated=True,
                             layers=v["layers"]) for v in self.vias]

    def nets(self, layer):
        return sorted(self.copper[layer])


class Board:
    def __init__(self, path):
        self.path = path
        self.cu = cu_of(path)
        st = os.stat(path)
        key = hashlib.sha1(("%s %d %d" % (os.path.abspath(path), st.st_size, int(st.st_mtime))).encode()).hexdigest()[:12]
        import board_frame                # a moved board's cache has its own name: one written by a copy of this file
        if board_frame.shift(path) != (0.0, 0.0):       # from before the design frame (page positions) is never read
            key += "d"
        os.makedirs(CACHE, exist_ok=True)
        cp = os.path.join(CACHE, "%s.%s.items.pkl" % (os.path.basename(path), key))
        if os.path.exists(cp):
            self.items = pickle.load(open(cp, "rb"))
        else:
            self.items = read_items(path)
            pickle.dump(self.items, open(cp, "wb"))

    def window(self, x0, y0, x1, y1):
        return Window(self, x0, y0, x1, y1)

    def footprint(self, ref):
        ps = [p for p in self.items["pads"] if p[0] == ref]
        return [dict(ref=p[0], num=p[1], net=p[2], layers=p[3], shape=p[4], drill=p[5], type=p[6], xy=p[7], rot=p[8])
                for p in ps]

    def net_tracks(self, net):
        return [t for t in self.items["tracks"] if t[1] == net]


if __name__ == "__main__":
    import time
    t = time.time()
    B = Board(sys.argv[1])
    print("items: %d tracks, %d vias, %d pads, %d fills (%.1f s)" % (len(B.items["tracks"]), len(B.items["vias"]),
                                                                     len(B.items["pads"]), len(B.items["fills"]), time.time() - t))


def profile(B, x, y, ux, uy, half=2.5, nets_as_signal=()):
    """The copper crossing the line through (x, y) perpendicular to the direction (ux, uy), on every layer:
    {layer: [(u0, u1, net)]} with u measured along (-uy, ux) from (x, y).  For xsec.Section.trace()."""
    n = math.hypot(ux, uy)
    px, py = -uy / n, ux / n
    a, b = (x - half * px, y - half * py), (x + half * px, y + half * py)
    w = B.window(min(a[0], b[0]) - 0.1, min(a[1], b[1]) - 0.1, max(a[0], b[0]) + 0.1, max(a[1], b[1]) + 0.1)
    cut = LineString([a, b])
    out = {}
    for l in getattr(B, "cu", CU):
        iv = []
        for net, g in w.copper[l].items():
            s = g.intersection(cut)
            parts = [s] if s.geom_type == "LineString" else list(getattr(s, "geoms", []))
            for p in parts:
                if p.geom_type != "LineString" or p.length < 1e-6:
                    continue
                us = sorted(((q[0] - x) * px + (q[1] - y) * py) for q in p.coords)
                iv.append((round(us[0], 4), round(us[-1], 4), net))
        out[l] = sorted(iv)
    return out


class SynthBoard(Board):
    """A board made of given shapes (for parametric structures): Board's interface without a file.
        S = SynthBoard(); S.track("F.Cu", "S", (x0, y0), (x1, y1), w); S.via((x, y), "S"); S.fill("In1.Cu", "GND", poly)"""

    def __init__(self, cu=CU):
        self.path = None
        self.cu = tuple(cu)
        self.items = dict(tracks=[], vias=[], pads=[], fills=[])

    def track(self, layer, net, a, b, w):
        self.items["tracks"].append((layer, net, a[0], a[1], b[0], b[1], w))

    def via(self, xy, net, size=0.45, drill=0.25, layers=("F.Cu", "B.Cu")):
        self.items["vias"].append((xy[0], xy[1], size, drill, net, tuple(layers)))

    def fill(self, layer, net, poly):
        for q in ([poly] if poly.geom_type == "Polygon" else list(poly.geoms)):
            self.items["fills"].append((layer, net, q))

    def pad(self, ref, num, net, layers, shape, xy, drill=None, ptype="smd"):
        self.items["pads"].append((ref, num, net, tuple(layers), shape, drill, ptype, xy, 0.0))
