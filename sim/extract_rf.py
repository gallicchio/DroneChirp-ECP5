#!/usr/bin/env python3
"""extract_rf.py - the RF copper of DroneChirp-TXR as laid, path by path, for sim/path_model.py.

Reads a copy of the board (hardware/DroneChirp-TXR.kicad_pcb is copied to build/rf_extract_board.kicad_pcb first,
because a router may rewrite the original while this runs) with tools/sexp.py, so no KiCad is needed.  The spine of
every path is laid by plan (gen/routes.rf_lines_by_plan); the shunt parts' connections are the router's, so they can
change from build to build: re-run this after every build.

For each channel (A, B) and band (high, low, L, broad) it walks the copper:

    flip-flop Q (pin 11) / Q-bar (pin 10) -> the feed and loopback junctions -> the 10 nF blocks -> balun pins 3 / 5
    balun pin 1 -> SW1 (U?06) RFC ... the band's throw -> its jog -> the row's ladder -> the jog -> SW2 (U?07) throw
    ... SW2 RFC -> LS1 ... LS5 with the four printed stubs between them -> the 470 ohm tap -> PE43711 (U?04) RF1/RF2
    -> the 0 ohm amplifier bypass -> the 10 dB pad -> the ESD diode -> the SMA's centre pin

build/rf_extract.json holds
  "nets":  every net on a path as a graph: nodes (x, y), pads (size, the coplanar gap round them, In1 under them),
           edges ("line": length outside the pads, width, the gap each side from the F.Cu ground fill; "short": copper
           overlapping copper), vias, bends.  sim/path_model.py builds its circuit from these.
  "paths": per channel and band, the ordered elements from the flip-flop to the jack, as asked:
           {"kind": "line", net, len_mm, w_mm, gap_mm [left, right], ...}  a track piece on the spine
           {"kind": "bend", deg}                                           a corner between two pieces
           {"kind": "pad", ref, pad, size_mm, ...}                          a pad on the spine
           {"kind": "part", refs, values, footprint, pitch_mm}             a series part (or a parallel group: a trap)
           {"kind": "junction", net, shunts: [...], stubs: [...]}         what hangs on a node, with its copper
           {"kind": "via", ...}                                            a via on the signal's own net
           {"kind": "chip", ref, pins}                                     a switch / the attenuator, pin to pin
  "summary": per path, total line, bends, vias; the rows against filters_bank.py's assumptions.

    ~/.local/micromamba/envs/em/bin/python sim/extract_rf.py [--board PATH] [--copy]
"""
import argparse
import heapq
import json
import math
import os
import pickle
import shutil
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "gen"))
sys.path.insert(0, HERE)
from sexp import parse, kids, kid, val  # noqa: E402
import board_frame as BF  # noqa: E402   tools/board_frame.py: every board is read in the design frame (2026-12-01)
import bank as BK  # noqa: E402          gen/bank.py: no imports, safe to read
import rf_lines  # noqa: E402

BUILD = os.path.join(ROOT, "build")
SRC = os.path.join(ROOT, "hardware", "DroneChirp-TXR.kicad_pcb")
COPY = os.path.join(BUILD, "rf_extract_board.kicad_pcb")
OUT = os.path.join(BUILD, "rf_extract.json")
TOL = 0.002                         # mm: two copper ends this close are one point
REACH = 2.0                         # mm: a ground fill further than this from a track's edge is "no coplanar ground"
CH_REF = {"A": "2", "B": "3"}
BAND_OF = {"hb": "hband", "lb": "lowband", "lband": "lband", "bb": "broad"}
SW_PORT = {"23": 1, "20": 2, "11": 3, "8": 4}             # ADRF5040 pins: RF1 23, RF2 20, RF3 11, RF4 8; RFC 3


# =====================================================================================================================
# 1. The board file
# =====================================================================================================================
def _xy(node):
    return float(val(node, 1)), float(val(node, 2))


def _at(node):
    a = kid(node, "at")
    return float(val(a, 1)), float(val(a, 2)), (float(val(a, 3)) if len(a) > 3 else 0.0)


def rot(px, py, deg):
    """KiCad's rotation: positive is counter-clockwise on screen, y down."""
    t = math.radians(deg)
    c, s = math.cos(t), math.sin(t)
    return px * c + py * s, -px * s + py * c


def _stack_keys(path, d):
    """(P31; S4) the board's own stack, added after the cache (whose content is unchanged): d["cu"], its copper layers
    top-down; d["zplanes"], each copper layer's z (em_region's frame) on an eight-layer board, None on six (the
    callers keep em_region.Z there, exactly as before)."""
    sys.path.insert(0, os.path.join(HERE, "em_lib"))
    import stacks
    name = stacks.for_board(path)
    if name == "JLC06161H-7628":
        d["cu"], d["zplanes"] = NetGraph.LAYERS, None
    else:
        d["cu"], d["zplanes"] = tuple(stacks.copper(name)), stacks.inner_planes_z(name)
    d["stack"] = name
    return d


def load(path):
    """Footprints, pads, F.Cu/other segments, vias and zone fills; cached next to the file.

    Every position is in the DESIGN frame (tools/board_frame.py: the outline's top-left corner at (25, 25)), wherever
    the file's board sits on its page: a board moved with tools/translate_board.py loads with the same numbers, to the
    bit, as before the move.  d["page_shift"] is the file's page - design (add it to find a point in KiCad);
    d["origin"] is the outline's corner in the frame the positions are in."""
    return _stack_keys(path, _load(path))


def _load(path):
    cache = path + ".pkl"
    # S2h: the cache is keyed on the board's size and mtime, not "the cache is newer": shutil.copy2 (as_laid_rows',
    # tx_path_12g's working copies) keeps the source's older mtime, so a copy of another board onto a path whose cache
    # was newer read that other board's cache
    st = os.stat(path)
    stamp = (st.st_size, st.st_mtime_ns)
    if os.path.exists(cache):
        try:
            c = pickle.load(open(cache, "rb"))
            if isinstance(c, tuple) and len(c) == 2 and c[0] == stamp:
                # (2026-12-01) a cache from before the design frame has no "page_shift": it holds page positions,
                # which are the design frame's only for a board that has not been moved
                if "page_shift" in c[1]:
                    return c[1]
                if tuple(c[1].get("origin", ())) == BF.DESIGN_CORNER:
                    c[1]["page_shift"] = (0.0, 0.0)
                    return c[1]
        except Exception:
            pass
    root, page_shift = BF.parse(path)
    fps, pads, segs, vias, fills = {}, {}, [], [], []
    for fp in kids(root, "footprint"):
        fx, fy, fr = _at(fp)
        props = {val(p, 1): val(p, 2) for p in kids(fp, "property")}
        ref = props.get("Reference", "?")
        attr = kid(fp, "attr")
        dnp = bool(attr and any(isinstance(t, tuple) and t[1] == "dnp" for t in attr[1:]))
        fps[ref] = dict(ref=ref, fp=val(fp, 1).split(":")[-1], x=fx, y=fy, rot=fr, layer=val(kid(fp, "layer"), 1),
                        value=props.get("Value", ""), dnp=dnp)
        for p in kids(fp, "pad"):
            num = val(p, 1)
            px, py, pr = _at(p)                        # pr: the pad's absolute orientation (KiCad stores it so)
            dx, dy = rot(px, py, fr)
            sz = kid(p, "size")
            netn = kid(p, "net")
            prims = []
            pn = kid(p, "primitives")
            if pn is not None:
                for g in kids(pn, "gr_poly"):
                    prims.append([(fx + dx + a, fy + dy + b) for a, b in (rot(*_xy(q), pr) for q in kids(kid(g, "pts"), "xy"))])
            if (ref, num) in pads:
                continue
            pads[(ref, num)] = dict(ref=ref, num=num, x=fx + dx, y=fy + dy, w=float(val(sz, 1)), h=float(val(sz, 2)),
                                    angle=pr, shape=val(p, 3), type=val(p, 2),
                                    net=val(netn, 1) if netn is not None else "", prims=prims)
    for s in kids(root, "segment"):
        segs.append(dict(a=_xy(kid(s, "start")), b=_xy(kid(s, "end")), w=float(val(kid(s, "width"), 1)),
                         layer=val(kid(s, "layer"), 1), net=val(kid(s, "net"), 1)))
    for v in kids(root, "via"):
        x, y, _ = _at(v)
        vias.append(dict(x=x, y=y, size=float(val(kid(v, "size"), 1)), drill=float(val(kid(v, "drill"), 1)),
                         net=val(kid(v, "net"), 1) if kid(v, "net") is not None else ""))
    for z in kids(root, "zone"):
        netn = kid(z, "net")
        for fpoly in kids(z, "filled_polygon"):
            fills.append(dict(net=val(netn, 1) if netn is not None else "", layer=val(kid(fpoly, "layer"), 1),
                              pts=np.array([_xy(q) for q in kids(kid(fpoly, "pts"), "xy")])))
    edge = [_xy(kid(g, "start")) for g in kids(root, "gr_line") + kids(root, "gr_rect") if val(kid(g, "layer"), 1) == "Edge.Cuts"]
    out = dict(fps=fps, pads=pads, segs=segs, vias=vias, fills=fills,
               origin=(min(p[0] for p in edge), min(p[1] for p in edge)) if edge else (0.0, 0.0),
               page_shift=page_shift)
    pickle.dump((stamp, out), open(cache, "wb"))
    return out


# =====================================================================================================================
# 2. Geometry
# =====================================================================================================================
def pad_poly(p):
    if p["prims"]:
        return [np.array(q) for q in p["prims"]]
    hw, hh = p["w"] / 2, p["h"] / 2
    return [np.array([(p["x"] + a, p["y"] + b) for a, b in (rot(dx, dy, p["angle"]) for dx, dy in
                                                                ((-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh)))])]


def pad_half(p):
    """(half extent along x, along y) of a rectangular pad on the board."""
    a = math.radians(p["angle"]) % math.pi
    return (p["h"] / 2, p["w"] / 2) if abs(a - math.pi / 2) < 0.1 else (p["w"] / 2, p["h"] / 2)


def point_in_poly(poly, x, y):
    xs, ys = poly[:, 0], poly[:, 1]
    xj, yj = np.roll(xs, 1), np.roll(ys, 1)
    den = np.where(yj - ys == 0, 1e-30, yj - ys)
    c = ((ys > y) != (yj > y)) & (x < (xj - xs) * (y - ys) / den + xs)
    return bool(np.count_nonzero(c) % 2)


def seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    t = np.clip(((px - ax) * dx + (py - ay) * dy) / np.where(L2 == 0, 1e-30, L2), 0, 1)
    return np.hypot(px - (ax + t * dx), py - (ay + t * dy)), t


def in_pad(p, x, y, margin=0.0):
    for poly in pad_poly(p):
        if point_in_poly(poly, x, y):
            return True
        if margin > 0:
            a, b = poly, np.roll(poly, -1, axis=0)
            if seg_dist(x, y, a[:, 0], a[:, 1], b[:, 0], b[:, 1])[0].min() <= margin:
                return True
    return False


class Fill:
    """A layer's GND fill as edges, binned: rays to it (the coplanar gap) and point-inside tests."""

    def __init__(self, fills, layer, net="GND"):
        self.polys = [f["pts"] for f in fills if f["layer"] == layer and f["net"] == net]
        self.e = np.vstack([np.hstack([p, np.roll(p, -1, axis=0)]) for p in self.polys]) if self.polys else np.zeros((0, 4))
        self.cell = 2.0
        self.bins = {}
        for i, (ax, ay, bx, by) in enumerate(self.e):
            for gx in range(int(math.floor(min(ax, bx) / self.cell)), int(math.floor(max(ax, bx) / self.cell)) + 1):
                for gy in range(int(math.floor(min(ay, by) / self.cell)), int(math.floor(max(ay, by) / self.cell)) + 1):
                    self.bins.setdefault((gx, gy), []).append(i)
        self.box = [(p[:, 0].min(), p[:, 1].min(), p[:, 0].max(), p[:, 1].max()) for p in self.polys]

    def _near(self, x, y, r):
        idx = set()
        for gx in range(int(math.floor((x - r) / self.cell)), int(math.floor((x + r) / self.cell)) + 1):
            for gy in range(int(math.floor((y - r) / self.cell)), int(math.floor((y + r) / self.cell)) + 1):
                idx.update(self.bins.get((gx, gy), ()))
        return self.e[sorted(idx)] if idx else np.zeros((0, 4))

    def ray(self, x, y, ux, uy, reach=REACH):
        e = self._near(x, y, reach)
        if not len(e):
            return math.inf
        ax, ay, bx, by = e.T
        ex, ey = bx - ax, by - ay
        den = ux * ey - uy * ex
        ok = np.abs(den) > 1e-12
        dd = np.where(ok, den, 1)
        t = np.where(ok, ((ax - x) * ey - (ay - y) * ex) / dd, np.inf)
        s = np.where(ok, ((ax - x) * uy - (ay - y) * ux) / dd, -1)
        hit = ok & (t > 1e-6) & (t <= reach) & (s >= -1e-9) & (s <= 1 + 1e-9)
        return float(t[hit].min()) if hit.any() else math.inf

    def inside(self, x, y):
        for (x0, y0, x1, y1), p in zip(self.box, self.polys):
            if x0 <= x <= x1 and y0 <= y <= y1 and point_in_poly(p, x, y):
                return True
        return False


def side_gaps(F, a, b, w, step=0.1):
    """Coplanar gaps along a track a-b of width w, both sides, every `step` mm: (left, right) lists (inf: open)."""
    L = math.hypot(b[0] - a[0], b[1] - a[1])
    if L < 1e-9:
        return [], []
    ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
    nx, ny = -uy, ux
    n = max(1, int(round(L / step)))
    left, right = [], []
    for i in range(n):
        t = (i + 0.5) / n * L
        x, y = a[0] + ux * t, a[1] + uy * t
        left.append(F.ray(x + nx * w / 2, y + ny * w / 2, nx, ny))
        right.append(F.ray(x - nx * w / 2, y - ny * w / 2, -nx, -ny))
    return left, right


def _stat(v):
    f = [x for x in v if math.isfinite(x)]
    return (round(float(np.median(f)), 3) if f else None), round(1 - len(f) / max(1, len(v)), 2)


# =====================================================================================================================
# 3. One net's copper as a graph
# =====================================================================================================================
class NetGraph:
    """Nodes are track ends (per layer), the points where a track's end lands on another track (a T), pad centres
    and via barrels; edges are track pieces ("line", with the length outside the net's pads), "short"s (copper on
    copper) and "via"s (a barrel between two layers' nodes).  Every copper layer is included: the router takes some
    shunt connections through B.Cu.  Six layers (both DroneChirp boards since 2026-11-25, JLC06161H-7628): In3 and In4
    in their stack order, so a via's span is the number of layer steps it crosses on that stack."""
    LAYERS = ("F.Cu", "In1.Cu", "In2.Cu", "In3.Cu", "In4.Cu", "B.Cu")

    def __init__(self, B, net, fills):
        self.LAYERS = tuple(B.get("cu") or NetGraph.LAYERS)     # P31: an eight-layer board's own layers
        self.B, self.net = B, net
        self.segs = [dict(s) for s in B["segs"] if s["net"] == net]
        self.pads = sorted(k for k, p in B["pads"].items() if p["net"] == net)
        self.vias = [v for v in B["vias"] if v["net"] == net]
        self.nodes = []
        self.edges = []
        self._drop_covered()
        self._split_tees()
        for s in self.segs:
            s["na"], s["nb"] = self._node(s["a"], s["layer"]), self._node(s["b"], s["layer"])
        # two track ends whose copper overlaps (a router's end beside a planned line's end) are one point
        ends = [(s["na"], s["w"]) for s in self.segs] + [(s["nb"], s["w"]) for s in self.segs]
        for i, (na, wa) in enumerate(ends):
            for nb, wb in ends[i + 1:]:
                if na != nb and self.nodes[na][3] == self.nodes[nb][3] and \
                        math.hypot(self.nodes[na][0] - self.nodes[nb][0], self.nodes[na][1] - self.nodes[nb][1]) <= max(wa, wb) / 2:
                    self.edges.append(dict(kind="short", n=(na, nb)))
        self.pad_node = {}
        for k in self.pads:
            p = B["pads"][k]
            lay = self._smd_layer(k) if p["type"] == "smd" else "*"
            self.pad_node[k] = self._node((p["x"], p["y"]), lay, new=True, tag="pad %s.%s" % k)
        self.via_nodes = []
        for v in self.vias:
            used = sorted({s["layer"] for s in self.segs if any(math.hypot(q[0] - v["x"], q[1] - v["y"]) < v["size"] / 2
                                                                  for q in (s["a"], s["b"]))} | {"F.Cu", "B.Cu"},
                          key=self.LAYERS.index)
            ns = [self._node((v["x"], v["y"]), lay) for lay in used]
            self.via_nodes.append(ns)
            for (la, na), (lb, nb) in zip(zip(used, ns), list(zip(used, ns))[1:]):
                self.edges.append(dict(kind="via", n=(na, nb), layers=[la, lb], drill=v["drill"], size=v["size"],
                                       span=self.LAYERS.index(lb) - self.LAYERS.index(la)))
        self._edges(fills)
        self._pad_info(fills)
        self._join_pads()
        self.adj = {}
        for i, e in enumerate(self.edges):
            self.adj.setdefault(e["n"][0], []).append((e["n"][1], i))
            self.adj.setdefault(e["n"][1], []).append((e["n"][0], i))

    def _smd_layer(self, k):
        """An SMD pad's copper layer: its footprint's side (a bottom part's pads are on B.Cu)."""
        fp = self.B["fps"].get(k[0])
        return fp["layer"] if fp and fp.get("layer") in ("F.Cu", "B.Cu") else "F.Cu"

    def _node(self, xy, layer, new=False, tag=None):
        if not new:
            for i, (x, y, t, lay) in enumerate(self.nodes):
                if lay == layer and abs(x - xy[0]) < TOL and abs(y - xy[1]) < TOL:
                    return i
        self.nodes.append((float(xy[0]), float(xy[1]), tag, layer))
        return len(self.nodes) - 1

    def _drop_covered(self):
        """A narrow track lying inside a wider one's copper (a fan-out line over the RF line) is the same copper."""
        keep = []
        for i, s in enumerate(self.segs):
            others = [t for j, t in enumerate(self.segs)
                      if j != i and t["layer"] == s["layer"] and (t["w"] > s["w"] or (t["w"] == s["w"] and j < i))]
            if not others:
                keep.append(s)
                continue
            # covered when every point along it lies inside some wider track's copper (one track, or several in a row)
            L = math.hypot(s["b"][0] - s["a"][0], s["b"][1] - s["a"][1])
            n = max(2, int(L / 0.02))
            covered = True
            for k in range(n + 1):
                x = s["a"][0] + (s["b"][0] - s["a"][0]) * k / n
                y = s["a"][1] + (s["b"][1] - s["a"][1]) * k / n
                if not any(seg_dist(x, y, *t["a"], *t["b"])[0] <= (t["w"] - s["w"]) / 2 + 1e-3 for t in others):
                    covered = False
                    break
            if not covered:
                keep.append(s)
        self.dropped = len(self.segs) - len(keep)
        self.segs = keep

    def _split_tees(self):
        """A track's end on another track's copper of the same layer (not at its ends) splits that track there."""
        for _ in range(200):
            changed = False
            for s0 in list(self.segs):
                for p in (s0["a"], s0["b"]):
                    for j, s in enumerate(self.segs):
                        if s["layer"] != s0["layer"]:
                            continue
                        a, b = s["a"], s["b"]
                        if math.hypot(p[0] - a[0], p[1] - a[1]) < TOL or math.hypot(p[0] - b[0], p[1] - b[1]) < TOL:
                            continue
                        d, t = seg_dist(p[0], p[1], a[0], a[1], b[0], b[1])
                        if d <= s["w"] / 2 + 1e-3 and 1e-4 < t < 1 - 1e-4:
                            q = (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
                            self.segs[j] = dict(s, b=q)
                            self.segs.append(dict(s, a=q))
                            if d > TOL:
                                self.segs.append(dict(s, a=p, b=q, w=max(s0["w"], s["w"]), short=True))
                            changed = True
                            break
                    if changed:
                        break
                if changed:
                    break
            if not changed:
                return

    def _edges(self, fills):
        P = self.B["pads"]
        for s in self.segs:
            a, b = s["a"], s["b"]
            L = math.hypot(b[0] - a[0], b[1] - a[1])
            if s.get("short") or L < 1e-6:
                self.edges.append(dict(kind="short", n=(s["na"], s["nb"])))
                continue
            n = max(4, int(L / 0.005))
            ts = np.linspace(0, 1, n + 1)
            xs, ys = a[0] + (b[0] - a[0]) * ts, a[1] + (b[1] - a[1]) * ts
            inside = np.zeros(n + 1, bool)
            for k in self.pads:
                p = P[k]
                if p["type"] == "smd" and s["layer"] != self._smd_layer(k):
                    continue
                r = max(p["w"], p["h"])
                sel = (np.abs(xs - p["x"]) <= r) & (np.abs(ys - p["y"]) <= r)
                for i in np.where(sel)[0]:
                    if not inside[i] and in_pad(p, xs[i], ys[i]):
                        inside[i] = True
            if inside.all():
                self.edges.append(dict(kind="short", n=(s["na"], s["nb"])))
                continue
            i0 = int(np.argmax(~inside))
            i1 = n - int(np.argmax(~inside[::-1]))
            aa, bb = (xs[i0], ys[i0]), (xs[i1], ys[i1])
            F = fills.get(s["layer"])
            left, right = side_gaps(F, aa, bb, s["w"]) if F is not None else ([], [])
            gl, ol = _stat(left)
            gr, orr = _stat(right)
            fin = [x for x in left + right if math.isfinite(x)]
            self.edges.append(dict(kind="line", n=(s["na"], s["nb"]), layer=s["layer"], len=round(math.hypot(bb[0] - aa[0], bb[1] - aa[1]), 4),
                                   len_cc=round(L, 4), w=s["w"], a=[round(a[0], 4), round(a[1], 4)], b=[round(b[0], 4), round(b[1], 4)],
                                   gap=[gl, gr], open=[ol, orr], gap_min=round(min(fin), 3) if fin else None))

    def _pad_info(self, fills):
        P = self.B["pads"]
        F, F1 = fills["F.Cu"], fills["In1.Cu"]
        self.pad = {}
        for k in self.pads:
            p = P[k]
            hx, hy = pad_half(p)
            gaps = {}
            if not p["prims"]:
                for name, (x, y, ux, uy) in dict(px=(p["x"] + hx, p["y"], 1, 0), nx=(p["x"] - hx, p["y"], -1, 0),
                                                  py=(p["x"], p["y"] + hy, 0, 1), ny=(p["x"], p["y"] - hy, 0, -1)).items():
                    g = F.ray(x, y, ux, uy)
                    gaps[name] = round(g, 3) if math.isfinite(g) else None
            self.pad[k] = dict(ref=k[0], num=k[1], xy=[round(p["x"], 4), round(p["y"], 4)], size=[round(2 * hx, 3), round(2 * hy, 3)],
                               shape=p["shape"], type=p["type"], gaps=gaps, custom=bool(p["prims"]), in1=F1.inside(p["x"], p["y"]))
            if p["prims"]:
                pts = np.vstack(p["prims"])
                self.pad[k]["poly_box"] = [round(float(pts[:, 0].min()), 4), round(float(pts[:, 1].min()), 4),
                                           round(float(pts[:, 0].max()), 4), round(float(pts[:, 1].max()), 4)]

    def _join_pads(self):
        """Track ends inside a pad, a pad over a track's middle, vias on a track's middle, overlapping pads: shorts."""
        P = self.B["pads"]
        for k, pn in self.pad_node.items():
            p = P[k]
            smd = p["type"] == "smd"
            for i, (x, y, tag, lay) in enumerate(self.nodes):
                if i == pn or (tag or "").startswith("pad") or (smd and lay != self._smd_layer(k)):
                    continue
                if in_pad(p, x, y, 0.001):
                    self.edges.append(dict(kind="short", n=(pn, i)))
            # a pad lying over a track's middle (a stub's root pad on the line): split the track there
            for j, s in enumerate(list(self.segs)):
                if smd and s["layer"] != self._smd_layer(k):
                    continue
                d, t = seg_dist(p["x"], p["y"], *s["a"], *s["b"])
                hx, hy = pad_half(p)
                if 1e-3 < t < 1 - 1e-3 and d <= s["w"] / 2 + min(hx, hy) + 1e-3 and not s.get("short"):
                    q = (s["a"][0] + (s["b"][0] - s["a"][0]) * t, s["a"][1] + (s["b"][1] - s["a"][1]) * t)
                    if any(in_pad(p, *e, 0.001) for e in (s["a"], s["b"])):
                        continue
                    # find this segment's edge and split it
                    for ei, e in enumerate(self.edges):
                        if e["kind"] == "line" and e["n"] == (s["na"], s["nb"]):
                            qn = self._node(q, s["layer"])
                            f = t
                            e1 = dict(e, n=(s["na"], qn), len=round(e["len"] * f, 4), b=[round(q[0], 4), round(q[1], 4)])
                            e2 = dict(e, n=(qn, s["nb"]), len=round(e["len"] * (1 - f), 4), a=[round(q[0], 4), round(q[1], 4)])
                            self.edges[ei] = e1
                            self.edges.append(e2)
                            self.edges.append(dict(kind="short", n=(pn, qn)))
                            s1 = dict(s, b=q, nb=qn)
                            s2 = dict(s, a=q, na=qn)
                            self.segs[j] = s1
                            self.segs.append(s2)
                            break
        keys = list(self.pad_node)
        for i, ka in enumerate(keys):
            for kb in keys[i + 1:]:
                pa, pb = P[ka], P[kb]
                if any(in_pad(pb, *q, 0.001) for poly in pad_poly(pa) for q in poly) or \
                        any(in_pad(pa, *q, 0.001) for poly in pad_poly(pb) for q in poly):
                    self.edges.append(dict(kind="short", n=(self.pad_node[ka], self.pad_node[kb])))
        for v, ns in zip(self.vias, self.via_nodes):
            for vn in ns:
                vx, vy, _, lay = self.nodes[vn]
                for s in self.segs:
                    if s["layer"] != lay or vn in (s.get("na"), s.get("nb")):
                        continue
                    d, t = seg_dist(vx, vy, *s["a"], *s["b"])
                    if d <= s["w"] / 2 + v["size"] / 2:
                        near = s["na"] if t < 0.5 else s["nb"]
                        self.edges.append(dict(kind="short_via", n=(vn, near), at_t=round(float(t), 3)))
                        break
                for k, pn in self.pad_node.items():
                    if (P[k]["type"] != "smd" or lay == self._smd_layer(k)) and in_pad(P[k], vx, vy, v["size"] / 2):
                        self.edges.append(dict(kind="short", n=(vn, pn)))

    def length(self, i):
        e = self.edges[i]
        if e["kind"] == "line":
            return e.get("len", 0.0)
        return 0.5 * e["span"] if e["kind"] == "via" else 0.0

    def dijkstra(self, src, targets):
        dist = {n: 0.0 for n in src}
        prev = {}
        h = [(0.0, n) for n in src]
        heapq.heapify(h)
        done = set()
        while h:
            d, n = heapq.heappop(h)
            if n in done:
                continue
            done.add(n)
            if n in targets:
                path = []
                m = n
                while m in prev:
                    m, i = prev[m]
                    path.append(i)
                return n, path[::-1], d
            for m, i in self.adj.get(n, []):
                nd = d + self.length(i) + (1e-6 if self.edges[i]["kind"] != "line" else 0)
                if nd < dist.get(m, math.inf):
                    dist[m] = nd
                    prev[m] = (n, i)
                    heapq.heappush(h, (nd, m))
        return None, None, None

    def to_json(self):
        return dict(net=self.net, nodes=[[round(x, 4), round(y, 4), t, lay] for x, y, t, lay in self.nodes], edges=self.edges,
                    pads={"%s.%s" % k: dict(self.pad[k], node=self.pad_node[k]) for k in self.pads},
                    vias=[dict(v, nodes=n) for v, n in zip(self.vias, self.via_nodes)])


# =====================================================================================================================
# 4. The walk (gen/routes.walk's rules) and the paths
# =====================================================================================================================
class Board:
    def __init__(self, path):
        self.B = load(path)
        self.fills = {lay: Fill(self.B["fills"], lay) for lay in (self.B.get("cu") or NetGraph.LAYERS)}
        self.F = self.fills["F.Cu"]
        self.of = {}
        for key, p in self.B["pads"].items():
            self.of.setdefault(p["net"], []).append(key)
        self.npads = {}
        for (ref, _n) in self.B["pads"]:
            self.npads[ref] = self.npads.get(ref, 0) + 1
        self.graphs = {}

    def graph(self, net):
        if net not in self.graphs:
            self.graphs[net] = NetGraph(self.B, net, self.fills)
        return self.graphs[net]

    def net(self, key):
        return self.B["pads"][key]["net"]

    def two_pin(self, ref):
        return self.npads.get(ref, 0) == 2 and ref[0] in "CRLD" and not self.B["fps"][ref]["dnp"]

    def other(self, key):
        return next((key[0], n) for (r, n) in self.B["pads"] if r == key[0] and n != key[1])

    def to_ground(self, ref, net):
        far = next(((r, n) for (r, n) in self.B["pads"] if r == ref and self.B["pads"][(r, n)]["net"] != net), None)
        return far is not None and self.B["pads"][far]["net"] == "GND"

    def walk(self, start, stop, through):
        B = self.B
        out, seen, cur = [start], {start}, start
        sx, sy = B["pads"][stop]["x"], B["pads"][stop]["y"]
        for _ in range(80):
            net = self.net(cur)
            best = None
            for key in self.of[net]:
                ref, num = key
                if key == cur or key in seen:
                    continue
                if key == stop:
                    best = [key]
                    break
                if ref in through and num in through[ref]:
                    far = (ref, through[ref][num])
                else:
                    if not self.two_pin(ref) or ref[0] == "D":
                        continue
                    far = self.other(key)
                    fnet = self.net(far)
                    if fnet == "GND" or fnet.startswith("+"):
                        continue
                    others = {r for r, _ in self.of[fnet] if r != ref}
                    if (ref[0] == "L" and len(others) == 1 and next(iter(others))[0] == "C" and stop not in self.of[fnet]
                            and self.to_ground(next(iter(others)), fnet)):
                        continue
                d = math.hypot(B["pads"][far]["x"] - sx, B["pads"][far]["y"] - sy)
                if best is None or d < best[0]:
                    best = (d, key, far)
            if best is None:
                raise SystemExit("extract_rf: walk from %s stuck at %s" % (start, cur))
            if len(best) != 1:
                for key in self.of[net]:
                    if key == cur or key in seen or not self.two_pin(key[0]) or key[0][0] == "D":
                        continue
                    far = self.other(key)
                    if stop in self.of.get(self.net(far), []):
                        best = (0.0, key, far)
                        break
            if len(best) == 1:
                out.append(best[0])
                return out
            _, near, far = best
            out += [near, far]
            seen.update([near, far])
            cur = far
        raise SystemExit("extract_rf: walk from %s did not reach %s" % (start, stop))

    def parallel(self, near, far):
        """Every two-pin part between the same two nets as (near, far): a trap's L and C."""
        na, nb = self.net(near), self.net(far)
        out = []
        for key in self.of[na]:
            if not self.two_pin(key[0]) or key[0][0] == "D":
                continue
            o = self.other(key)
            if self.net(o) == nb:
                out.append((key, o))
        return out

    def chain_segments(self, chain):
        """A walked chain as (net, entry pads, exit pads, series group after it)."""
        steps = []
        i = 0
        entry = [chain[0]]
        while i < len(chain) - 1:
            near, far = chain[i + 1], (chain[i + 2] if i + 2 < len(chain) else None)
            net = self.net(chain[i])
            if far is None or near[0] != far[0]:            # the stop pad itself
                steps.append(dict(net=net, entry=entry, exit=[near], group=None))
                break
            grp = self.parallel(near, far) if self.two_pin(near[0]) else [(near, far)]
            steps.append(dict(net=net, entry=entry, exit=[g[0] for g in grp], group=grp))
            entry = [g[1] for g in grp]
            i += 2
        return steps


# =====================================================================================================================
# 5. Path elements (the ordered list) from the graphs
# =====================================================================================================================
def spine_elements(bd, step, line_keys):
    """The ordered elements of one net on the spine: from its entry pad(s) to its exit pad(s), with the junctions
    where the other pads' copper joins the spine."""
    G = bd.graph(step["net"])
    src = [G.pad_node[k] for k in step["entry"]]
    dst = {G.pad_node[k] for k in step["exit"]}
    end, path, L = G.dijkstra(src, dst)
    els = [dict(kind="pad", ref=k[0], pad=k[1], size_mm=G.pad[k]["size"], gaps=G.pad[k]["gaps"], in1=G.pad[k]["in1"])
           for k in step["entry"]]
    if path is None:
        els.append(dict(kind="unrouted", net=step["net"], between=["%s.%s" % k for k in step["entry"] + step["exit"]]))
        return els, set()
    spine_nodes = list(src)
    cur = src[0]
    for i in path:
        e = G.edges[i]
        cur = e["n"][1] if e["n"][0] == cur else e["n"][0]
        spine_nodes.append(cur)
    # the other pads: where their copper meets the spine
    attach = {}
    for k in G.pads:
        if k in line_keys or k in step["entry"] or k in step["exit"]:
            continue
        n, bp, bl = G.dijkstra([G.pad_node[k]], set(spine_nodes))
        if n is None:
            attach.setdefault(None, []).append(dict(pad="%s.%s" % k, copper_mm=None, unrouted=True))
            continue
        attach.setdefault(n, []).append(dict(pad="%s.%s" % k, copper_mm=round(bl, 3),
                                             copper=[G.edges[j] for j in bp if G.edges[j]["kind"] == "line"]))
    prev = None
    cur = src[0]
    for n0 in (spine_nodes[:1]):
        if n0 in attach:
            els.append(dict(kind="junction", net=step["net"], at_pad="entry", shunts=attach.pop(n0)))
    for i in path:
        e = G.edges[i]
        nxt = e["n"][1] if e["n"][0] == cur else e["n"][0]
        if e["kind"] == "line":
            a, b = (e["a"], e["b"]) if math.hypot(e["a"][0] - G.nodes[cur][0], e["a"][1] - G.nodes[cur][1]) < \
                math.hypot(e["b"][0] - G.nodes[cur][0], e["b"][1] - G.nodes[cur][1]) else (e["b"], e["a"])
            if prev is not None:
                ang = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]) - math.atan2(prev[1][1] - prev[0][1], prev[1][0] - prev[0][0]))
                ang = (ang + 180) % 360 - 180
                if abs(ang) > 1:
                    els.append(dict(kind="bend", net=step["net"], deg=round(ang, 1), w_mm=e["w"]))
            els.append(dict(kind="line", net=step["net"], len_mm=e["len"], w_mm=e["w"], layer="F.Cu", gap_mm=e["gap"],
                            gap_min_mm=e["gap_min"], open_frac=e["open"], a=a, b=b))
            prev = (a, b)
        if nxt in attach:
            els.append(dict(kind="junction", net=step["net"], shunts=attach.pop(nxt)))
        cur = nxt
    for k, v in attach.items():
        els.append(dict(kind="junction", net=step["net"], shunts=v, note="not reached by copper" if k is None else ""))
    for v, vns in zip(G.vias, G.via_nodes):
        els.append(dict(kind="via", net=step["net"], xy=[v["x"], v["y"]], size=v["size"], drill=v["drill"],
                        on_spine=any(vn in spine_nodes for vn in vns)))
    els += [dict(kind="pad", ref=k[0], pad=k[1], size_mm=G.pad[k]["size"], gaps=G.pad[k]["gaps"], in1=G.pad[k]["in1"])
            for k in step["exit"]]
    return els, set(spine_nodes)


def shunt_tree(bd, key, depth=0, seen=None):
    """From a shunt part's pad: the part, the far net's copper, and on to ground (or a rail, or an off-board net)."""
    seen = seen or set()
    ref = key[0]
    fp = bd.B["fps"].get(ref, {})
    out = dict(ref=ref, pad=key[1], value=fp.get("value", ""), footprint=fp.get("fp", ""), dnp=fp.get("dnp", False))
    if bd.npads.get(ref) != 2 or fp.get("dnp"):
        out["end"] = "chip pin" if bd.npads.get(ref) != 2 else "dnp"
        return out
    far = bd.other(key)
    fnet = bd.net(far)
    out["far_pad"] = far[1]
    out["far_net"] = fnet
    if fnet == "GND":
        out["end"] = "GND"
        out["gnd_vias"] = gnd_vias(bd, far)
        out["gnd_pad_in_fill"] = pad_in_fill(bd, far)
        return out
    if fnet.startswith("+") or fnet.startswith("-") or depth > 3 or fnet in seen:
        out["end"] = fnet
        return out
    seen = seen | {fnet}
    G = bd.graph(fnet)
    out["far_graph"] = fnet
    kids_ = []
    for k in G.pads:
        if k == far:
            continue
        n, bp, bl = G.dijkstra([G.pad_node[far]], {G.pad_node[k]})
        t = shunt_tree(bd, k, depth + 1, seen)
        t["copper_mm"] = round(bl, 3) if bl is not None else None
        kids_.append(t)
    out["next"] = kids_
    return out


def gnd_vias(bd, key, reach=1.2):
    p = bd.B["pads"][key]
    out = []
    for v in bd.B["vias"]:
        if v["net"] != "GND" or abs(v["x"] - p["x"]) > 2.5 or abs(v["y"] - p["y"]) > 2.5:
            continue
        poly = pad_poly(p)[0]
        a, b = poly, np.roll(poly, -1, axis=0)
        d = 0.0 if point_in_poly(poly, v["x"], v["y"]) else float(seg_dist(v["x"], v["y"], a[:, 0], a[:, 1], b[:, 0], b[:, 1])[0].min())
        if d <= reach:
            out.append(dict(edge_mm=round(d, 3), size=v["size"], drill=v["drill"]))
    return sorted(out, key=lambda t: t["edge_mm"])


def pad_in_fill(bd, key):
    p = bd.B["pads"][key]
    hx, hy = pad_half(p)
    return sum(bd.F.inside(p["x"] + dx, p["y"] + dy) for dx, dy in ((hx + 0.05, 0), (-hx - 0.05, 0), (0, hy + 0.05), (0, -hy - 0.05)))


def stub_info(bd, key, line_x=None):
    G = bd.graph(bd.net(key))
    info = G.pad[key]
    x0, y0, x1, y1 = info["poly_box"]
    dx, dy = x1 - x0, y1 - y0
    along_x = dx > dy
    return dict(ref=key[0], net=bd.net(key), len_mm=round(max(dx, dy), 3), w_mm=round(min(dx, dy), 3), box=info["poly_box"],
                along="x" if along_x else "y", gaps=None)


# =====================================================================================================================
# 6. Main: every path of both channels
# =====================================================================================================================
def channel_paths(bd, ch):
    h = CH_REF[ch]
    U = lambda n: "U%s%s" % (h, n)
    th_att = {U("04"): {"5": "14", "14": "5"}}
    seg = {}
    seg["head Q"] = bd.walk((U("01"), "11"), ("T%s01" % h, "3"), {})
    seg["head Qb"] = bd.walk((U("01"), "10"), ("T%s01" % h, "5"), {})
    seg["in"] = bd.walk(("T%s01" % h, "1"), (U("06"), "3"), {})
    seg["tail"] = bd.walk((U("07"), "3"), ("J%s01" % h, "1"), th_att)
    for key, (p1, p2, dx) in BK.CHANNELS[ch].items():
        seg["row " + BAND_OF[key]] = bd.walk((U("06"), p1), (U("07"), p2), {})
    return seg


def describe(bd, chain, through_pairs=()):
    """Ordered elements of a walked chain."""
    steps = bd.chain_segments(chain)
    line_keys = set(chain)
    for st in steps:
        if st["group"]:
            for a, b in st["group"]:
                line_keys.update([a, b])
    els, nets = [], []
    for st in steps:
        e, _ = spine_elements(bd, st, line_keys)
        for j in e:
            if j["kind"] == "junction":
                for s in j["shunts"]:
                    k = tuple(s["pad"].split("."))
                    if k[0] in bd.B["fps"]:
                        s["tree"] = shunt_tree(bd, k)
                    if k[0].startswith("TL"):
                        s["stub"] = stub_info(bd, k)
        els += e
        nets.append(st["net"])
        if st["group"]:
            refs = [a[0] for a, _ in st["group"]]
            fp = bd.B["fps"][refs[0]]
            a, b = st["group"][0]
            pa, pb = bd.B["pads"][a], bd.B["pads"][b]
            if fp["ref"][0] == "U":
                els.append(dict(kind="chip", ref=refs[0], pins=[a[1], b[1]]))
            else:
                els.append(dict(kind="part", refs=refs, values=[bd.B["fps"][r]["value"] for r in refs], footprint=fp["fp"],
                                pads=[[x[1], y[1]] for x, y in st["group"]],
                                pitch_mm=round(math.hypot(pb["x"] - pa["x"], pb["y"] - pa["y"]), 3)))
    return els, steps


def summarize(els):
    L = sum(e["len_mm"] for e in els if e["kind"] == "line")
    nb = sum(1 for e in els if e["kind"] == "bend")
    nv = sum(1 for e in els if e["kind"] == "via")
    parts = sum(len(e["refs"]) for e in els if e["kind"] == "part")
    shunts = sum(len(e["shunts"]) for e in els if e["kind"] == "junction")
    branch = sum((s.get("copper_mm") or 0.0) for e in els if e["kind"] == "junction" for s in e["shunts"])
    unrouted = [s["pad"] for e in els if e["kind"] == "junction" for s in e["shunts"] if s.get("unrouted")] + \
               [u for e in els if e["kind"] == "unrouted" for u in e["between"]]
    gaps = [g for e in els if e["kind"] == "line" for g in e["gap_mm"] if g is not None]
    open_mm = sum(e["len_mm"] * (e["open_frac"][0] + e["open_frac"][1]) / 2 for e in els if e["kind"] == "line")
    return dict(line_mm=round(L, 3), bends=nb, vias=nv, series_parts=parts, shunt_pads=shunts, branch_copper_mm=round(branch, 3),
                unrouted=unrouted, gap_median_mm=round(float(np.median(gaps)), 3) if gaps else None,
                gap_min_mm=round(min(gaps), 3) if gaps else None, line_without_coplanar_ground_mm=round(open_mm, 3),
                widths=sorted({e["w_mm"] for e in els if e["kind"] == "line"}))


def row_report(bd, ch, band_key, els):
    """The row's lines: SW1 pin to the first part, the ladder's internal copper, the last part to SW2's pin."""
    first = next(i for i, e in enumerate(els) if e["kind"] == "part")
    last = max(i for i, e in enumerate(els) if e["kind"] == "part")
    pre = sum(e["len_mm"] for e in els[:first] if e["kind"] == "line")
    post = sum(e["len_mm"] for e in els[last:] if e["kind"] == "line")
    inner = sum(e["len_mm"] for e in els[first:last] if e["kind"] == "line")
    return dict(sw1_to_ladder_mm=round(pre, 3), ladder_internal_line_mm=round(inner, 3), ladder_to_sw2_mm=round(post, 3),
                bends_pre=sum(1 for e in els[:first] if e["kind"] == "bend"), bends_post=sum(1 for e in els[last:] if e["kind"] == "bend"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--board", default=COPY)
    ap.add_argument("--copy", action="store_true", help="copy hardware/DroneChirp-TXR.kicad_pcb to build/ first")
    a = ap.parse_args()
    if a.copy or not os.path.exists(a.board):
        shutil.copy2(SRC, COPY)
        a.board = COPY
    bd = Board(a.board)
    st = os.stat(a.board)
    out = dict(board=os.path.relpath(a.board, ROOT), board_mtime=st.st_mtime, board_bytes=st.st_size,
               origin=bd.B["origin"], paths={}, segments={}, nets={}, summary={})
    if bd.B["stack"] != "JLC06161H-7628":                  # (P31; S4) an eight-layer board (six: unchanged output)
        out["stack"] = bd.B["stack"]
    try:
        import filters_bank as FBk
        fb_rows = {b: FBk.row_lines(b, 21.5, FBk.ladder_length(FBk.BANDS[b]["steps"], FBk.sizes_of(FBk.BANDS[b])))
                   for b in FBk.BANDS}
    except Exception:                                      # noqa: BLE001
        fb_rows = {}
    for ch in ("A", "B"):
        segs = channel_paths(bd, ch)
        desc = {}
        for name, chain in segs.items():
            els, steps = describe(bd, chain)
            desc[name] = els
            out["segments"]["%s %s" % (ch, name)] = dict(
                chain=["%s.%s" % k for k in chain], elements=els,
                steps=[dict(net=s["net"], entry=["%s.%s" % k for k in s["entry"]], exit=["%s.%s" % k for k in s["exit"]],
                            group=[["%s.%s" % x, "%s.%s" % y] for x, y in (s["group"] or [])]) for s in steps],
                summary=summarize(els))
        for key in BK.ORDER:
            b = BAND_OF[key]
            p1, p2, dx = BK.CHANNELS[ch][key]
            h = CH_REF[ch]
            path = (desc["head Q"], desc["head Qb"], desc["in"],
                    [dict(kind="chip", ref="U%s06" % h, pins=["3", p1], role="SW1 RFC to RF%d" % SW_PORT[p1])],
                    desc["row " + b], [dict(kind="chip", ref="U%s07" % h, pins=[p2, "3"], role="SW2 RF%d to RFC" % SW_PORT[p2])],
                    desc["tail"])
            name = "%s %s" % (ch, b)
            out["paths"][name] = dict(order=["head Q", "head Qb", "in", "SW1", "row " + b, "SW2", "tail"],
                                      elements=[e for part in path for e in part])
            s = summarize(path[2] + path[4] + path[6])
            s["head_Q"] = summarize(path[0])
            s["head_Qb"] = summarize(path[1])
            s["row"] = dict(row_report(bd, ch, key, desc["row " + b]), x_offset_mm=dx, **summarize(desc["row " + b]))
            if b in fb_rows:
                s["row"]["filters_bank_line_each_end_mm"] = round(fb_rows[b][0], 3)
            out["summary"][name] = s
    # every net reached by a shunt tree too (their graphs), and every part touching those nets
    for _ in range(3):
        for net in list(bd.graphs):
            for k in bd.graphs[net].pads:
                if bd.two_pin(k[0]) or (bd.npads.get(k[0]) == 2 and bd.B["fps"][k[0]]["dnp"]):
                    fnet = bd.net(bd.other(k))
                    if fnet != "GND" and not fnet.startswith(("+", "-")) and fnet:
                        bd.graph(fnet)
    out["parts"], out["gnd_pads"] = {}, {}
    for net, G in bd.graphs.items():
        out["nets"][net] = G.to_json()
        for k in G.pads:
            ref = k[0]
            if ref in out["parts"]:
                continue
            fp = bd.B["fps"][ref]
            pins = {n: bd.B["pads"][(r, n)]["net"] for (r, n) in bd.B["pads"] if r == ref}
            out["parts"][ref] = dict(value=fp["value"], footprint=fp["fp"], dnp=fp["dnp"], pins=pins,
                                     xy=[round(fp["x"], 3), round(fp["y"], 3)])
            for n, pn in pins.items():
                if pn == "GND" and bd.npads.get(ref) == 2:
                    out["gnd_pads"]["%s.%s" % (ref, n)] = dict(vias=gnd_vias(bd, (ref, n)), in_fill=pad_in_fill(bd, (ref, n)))
    json.dump(out, open(OUT, "w"), indent=1, default=float)
    print_summary(out)
    print("\nwrote %s (%d nets, %d paths)" % (OUT, len(out["nets"]), len(out["paths"])))


def print_summary(out):
    print("board: %s (%d bytes)" % (out["board"], out["board_bytes"]))
    print("\n%-14s %8s %6s %5s %6s %8s %8s %6s  %s" % ("path", "line mm", "bends", "vias", "parts", "branch", "no-CPW",
                                                       "gap", "unrouted"))
    for name, s in out["summary"].items():
        print("%-14s %8.2f %6d %5d %6d %8.2f %8.2f %6s  %s" % (name, s["line_mm"], s["bends"], s["vias"], s["series_parts"],
                                                            s["branch_copper_mm"], s["line_without_coplanar_ground_mm"],
                                                            s["gap_median_mm"], " ".join(s["unrouted"]) or "-"))
    print("\nthe rows (filters_bank.py fits 21.5 mm switch spacing; its line each end of the ladder in brackets):")
    print("%-14s %8s %8s %8s %8s %6s" % ("path", "SW1->lad", "inside", "lad->SW2", "total", "bends"))
    for name, s in out["summary"].items():
        r = s["row"]
        print("%-14s %8.2f %8.2f %8.2f %8.2f %6d   (%s)" % (name, r["sw1_to_ladder_mm"], r["ladder_internal_line_mm"],
                                                          r["ladder_to_sw2_mm"], r["line_mm"], r["bends"],
                                                          r.get("filters_bank_line_each_end_mm", "-")))
    print("\nthe flip-flop's legs (pin to balun):")
    for name, s in out["summary"].items():
        if name.endswith("hband"):
            print("  %s: Q %.2f mm line + %.2f mm of branches, Q-bar %.2f mm + %.2f mm; skew %.2f mm" % (
                name[0], s["head_Q"]["line_mm"], s["head_Q"]["branch_copper_mm"], s["head_Qb"]["line_mm"],
                s["head_Qb"]["branch_copper_mm"], s["head_Q"]["line_mm"] - s["head_Qb"]["line_mm"]))


if __name__ == "__main__":
    main()
