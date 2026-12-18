#!/usr/bin/env python3
"""route_neck_lib.py -- (Pod agent 23f, 2026-12-18, E7: the pod's tools/rc3/neck_lib.py v2e, forked for the ECP5 under
tools/route_*) narrow same-net joins on a KiCad board, for route_neck_gate.py and route_fix_necks.py.  KiCad's Python.

(ECP5) The limit is 0.127 mm (MIN_NECK) except for a track, via or pad that meets a BGA_FANOUT rule area
(gen/board.rule_areas: the FPGA's and the eMMC's ball fields), where the escapes run at 0.1 mm by the "BGA fanout" rule
and the limit is BGA_NECK, 0.1 mm, as gen/project.py's "BGA fanout escapes" rule holds KiCad's connection_width ("A.Type
!= 'Zone' && A.intersectsArea('BGA_FANOUT')": the pours keep 0.127 everywhere).  A join's limit is the lesser of its two
items' (Item.lim).  A board with no such area (the pod's) is measured exactly as the pod's neck_lib does.

Every pair of one net's copper items that touch or overlap on a copper layer (tracks, vias, pads, zone fills with the
teardrops among them) is a JOIN.  A join is PROPER when a track's end sits on the other track's centre-line, at a via's
centre or inside a pad (or a via's centre inside a pad, or a track's end inside a fill).  Otherwise its NECK is the
chord of the two items' overlap, from KiCad's own polygons (TransformShapeToPolygon, ERROR_INSIDE): the copper width the
fab must hold where the current crosses.  GOOD: proper, or neck >= MIN_NECK (0.127 mm, the board's min track); NARROW:
the rest (touching within TOUCH counts, neck 0).

The net is then a graph: each track a chain of stations along its centre-line (its ends and every join's contact point),
each via, pad and fill island one node.  A narrow join is LOAD-BEARING when the good copper does not otherwise connect
its two contact points ("ONLY JOIN": the net hangs on it) or connects them only by more than LOOP_MM along the copper
("LOOP": it short-cuts a loop, so the line's length depends on whether the fab joins it).
"""
import collections
import heapq
import math

import pcbnew

MIN_NECK = 0.127
BGA_AREA = "BGA_FANOUT"    # (ECP5) the rule areas whose items' limit is BGA_NECK
BGA_NECK = 0.1             # (ECP5) gen/project.py's "BGA fanout" (track_width) and "BGA fanout escapes" (connection_width)
LOOP_MM = 0.5
TOUCH = 0.002              # mm: copper this near counts as touching (the fab may join it)
PROPER = 0.01              # mm: a track end this near a centre-line / via centre is on it
T = pcbnew.ToMM


def F(v):
    return pcbnew.FromMM(v)


def V(p):
    return pcbnew.VECTOR2I(F(p[0]), F(p[1]))


def sd(p, a, c):
    """distance from p to segment a-c, and the parameter (0..1) of the nearest point"""
    dx, dy = c[0] - a[0], c[1] - a[1]
    L2 = dx * dx + dy * dy
    u = 0.0 if L2 == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L2))
    return math.hypot(p[0] - a[0] - u * dx, p[1] - a[1] - u * dy), u


def seg_seg(a, b, c, d):
    """nearest points between segments a-b and c-d: (distance, point on ab, point on cd)"""
    def ccw(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    if ccw(a, b, c) * ccw(a, b, d) < 0 and ccw(c, d, a) * ccw(c, d, b) < 0:
        den = (b[0] - a[0]) * (d[1] - c[1]) - (b[1] - a[1]) * (d[0] - c[0])
        u = ((c[0] - a[0]) * (d[1] - c[1]) - (c[1] - a[1]) * (d[0] - c[0])) / den
        q = (a[0] + u * (b[0] - a[0]), a[1] + u * (b[1] - a[1]))
        return 0.0, q, q
    best = None
    for p, s0, s1, first in ((a, c, d, True), (b, c, d, True), (c, a, b, False), (d, a, b, False)):
        dd, u = sd(p, s0, s1)
        q = (s0[0] + u * (s1[0] - s0[0]), s0[1] + u * (s1[1] - s0[1]))
        if best is None or dd < best[0]:
            best = (dd, p, q) if first else (dd, q, p)
    return best


class Item:
    __slots__ = ("i", "kind", "net", "layers", "a", "b", "r", "obj", "zl", "poly", "box", "length", "lim")

    def __init__(self, i, kind, net, layers, a, b, r, obj, box, zl=None, poly=None):
        self.i, self.kind, self.net, self.layers, self.a, self.b, self.r, self.obj = i, kind, net, layers, a, b, r, obj
        self.box, self.zl, self.poly = box, zl, poly
        self.length = math.dist(a, b) if kind == "trk" else 0.0
        self.lim = MIN_NECK                      # (ECP5) BGA_NECK for a track, via or pad meeting BGA_FANOUT (Board._add)

    def name(self, board):
        if self.kind == "trk":
            return "track %s (%.3f,%.3f)-(%.3f,%.3f) w%.3f" % (board.GetLayerName(self.layers[0]), self.a[0], self.a[1],
                                                               self.b[0], self.b[1], 2 * self.r)
        if self.kind == "via":
            return "via (%.3f,%.3f) d%.3f" % (self.a[0], self.a[1], 2 * self.r)
        if self.kind == "pad":
            return "pad %s.%s (%.3f,%.3f)" % (self.obj.GetParentFootprint().GetReference(), self.obj.GetNumber(),
                                              self.a[0], self.a[1])
        return "fill %s %s island" % (self.obj.GetZoneName() or "-", board.GetLayerName(self.zl))


class Join:
    __slots__ = ("A", "B", "layer", "proper", "neck", "ca", "cb", "overlap", "end", "nodes", "verdict", "geo")

    def __init__(self, A, B, layer, proper, neck, ca, cb, overlap, end=None):
        self.A, self.B, self.layer, self.proper, self.neck, self.ca, self.cb = A, B, layer, proper, neck, ca, cb
        self.overlap, self.end = overlap, end
        self.nodes, self.verdict, self.geo = None, None, None

    @property
    def lim(self):
        return min(self.A.lim, self.B.lim)

    @property
    def good(self):
        return self.proper or self.neck >= self.lim


def item_poly(it, layer, grow=0.0):
    if it.kind == "fill":
        if not grow:
            return it.poly
        s = pcbnew.SHAPE_POLY_SET(it.poly)
        s.Inflate(F(grow), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, F(0.0005))
        return s
    s = pcbnew.SHAPE_POLY_SET()
    it.obj.TransformShapeToPolygon(s, layer, F(grow), F(0.0005), pcbnew.ERROR_INSIDE)
    return s


def deep_inside(it, layer, p, depth):
    """p lies inside item it's copper on layer with at least depth of copper all round"""
    if it.kind == "trk":
        return it.r - sd(p, it.a, it.b)[0] >= depth
    if it.kind == "via":
        return it.r - math.dist(p, it.a) >= depth
    P = item_poly(it, layer)
    return all(P.Contains(V((p[0] + depth * math.cos(k * math.pi / 4), p[1] + depth * math.sin(k * math.pi / 4))))
               for k in range(8)) and P.Contains(V(p))


def _edges(poly, box):
    """poly's outline and hole segments (mm) whose box meets box"""
    out = []
    for k in range(poly.OutlineCount()):
        chains = [poly.Outline(k)] + [poly.Hole(k, h) for h in range(poly.HoleCount(k))]
        for ch in chains:
            n = ch.PointCount()
            pts = [(T(ch.CPoint(m).x), T(ch.CPoint(m).y)) for m in range(n)]
            for m in range(n):
                a, c = pts[m], pts[(m + 1) % n]
                if max(a[0], c[0]) >= box[0] and min(a[0], c[0]) <= box[2] and max(a[1], c[1]) >= box[1] and \
                        min(a[1], c[1]) <= box[3]:
                    out.append((a, c))
    return out


def chord(A, B, layer):
    """(neck mm, centre) of A and B's overlap, from KiCad's polygons (A grown by TOUCH, so a flat edge on a flat edge
    shares its length): the neck is the distance between the points where the two outlines cross (the cut the current
    takes between the reentrant corners of the union); the overlap's widest chord when they do not cross twice.
    (0, None) if they do not overlap."""
    if A.kind == "fill" and B.kind != "fill":
        A, B = B, A
    pa, pb = item_poly(A, layer, TOUCH), item_poly(B, layer)
    s = pcbnew.SHAPE_POLY_SET(pa)
    try:
        s.BooleanIntersection(pb)
    except TypeError:
        s.BooleanIntersection(pb, pcbnew.SHAPE_POLY_SET.PM_FAST)
    best, cen = 0.0, None
    for k in range(s.OutlineCount()):
        o = s.Outline(k)
        pts = [(T(o.CPoint(m).x), T(o.CPoint(m).y)) for m in range(o.PointCount())]
        if not pts:
            continue
        box = (min(p[0] for p in pts) - 0.01, min(p[1] for p in pts) - 0.01, max(p[0] for p in pts) + 0.01,
               max(p[1] for p in pts) + 0.01)
        ea, eb = _edges(pa, box), _edges(pb, box)

        def on(p, es):
            return any(sd(p, a, c)[0] < 0.0015 for a, c in es)
        cross = [p for p in pts if on(p, ea) and on(p, eb)]
        if len(cross) >= 2:
            c = max(math.dist(p, q) for p in cross for q in cross)
        else:
            c = max(math.dist(p, q) for p in pts for q in pts)
        if c > best or cen is None:
            best = c
            cen = (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))
    return best, cen


class Board:
    def __init__(self, board, pours=True):
        self.b = board
        self.cu = list(board.GetEnabledLayers().CuStack())
        self.bga = []                            # (ECP5) the BGA_FANOUT rule areas: (box, outline polygon set)
        for z in board.Zones():
            if z.GetIsRuleArea() and z.GetZoneName() == BGA_AREA:
                bb = z.GetBoundingBox()
                self.bga.append(((T(bb.GetLeft()), T(bb.GetTop()), T(bb.GetRight()), T(bb.GetBottom())),
                                 pcbnew.SHAPE_POLY_SET(z.Outline())))
        self.items = []
        self.by_net = collections.defaultdict(list)
        for t in board.GetTracks():
            n = t.GetNetname()
            if not n:
                continue
            if t.GetClass() == "PCB_VIA":
                p = t.GetPosition()
                c = (T(p.x), T(p.y))
                lays = [L for L in self.cu if t.FlashLayer(L)]
                r = max(T(t.GetWidth(L)) for L in lays) / 2 if lays else 0
                self._add("via", n, lays, c, c, r, t)
            elif t.GetClass() in ("PCB_TRACK", "PCB_ARC"):
                a, c = t.GetStart(), t.GetEnd()
                self._add("trk", n, [t.GetLayer()], (T(a.x), T(a.y)), (T(c.x), T(c.y)), T(t.GetWidth()) / 2, t)
        for fp in board.GetFootprints():
            for p in fp.Pads():
                n = p.GetNetname()
                if not n:
                    continue
                lays = [L for L in self.cu if p.IsOnLayer(L) and p.FlashLayer(L)]
                c = p.GetPosition()
                self._add("pad", n, lays, (T(c.x), T(c.y)), (T(c.x), T(c.y)), 0, p)
        for z in board.Zones():
            n = z.GetNetname()
            if not n or z.GetIsRuleArea() or not z.IsFilled():
                continue
            if not pours and not z.IsTeardropArea() and (n.endswith("GND") or n.startswith("+")):
                continue
            for L in self.cu:
                if not z.IsOnLayer(L):
                    continue
                fp = z.GetFilledPolysList(L)
                for k in range(fp.OutlineCount()):
                    isl = fp.UnitSet(k)
                    bb = isl.BBox()
                    box = (T(bb.GetLeft()), T(bb.GetTop()), T(bb.GetRight()), T(bb.GetBottom()))
                    c = ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
                    self._add("fill", n, [L], c, c, 0, z, box=box, zl=L, poly=isl)

    def _add(self, kind, net, layers, a, b, r, obj, box=None, zl=None, poly=None):
        if not layers:
            return
        if box is None:
            if kind == "pad":
                bb = obj.GetBoundingBox()
                box = (T(bb.GetLeft()), T(bb.GetTop()), T(bb.GetRight()), T(bb.GetBottom()))
            else:
                box = (min(a[0], b[0]) - r, min(a[1], b[1]) - r, max(a[0], b[0]) + r, max(a[1], b[1]) + r)
        it = Item(len(self.items), kind, net, layers, a, b, r, obj, box, zl, poly)
        if self.bga and kind != "fill" and self._in_bga(it):
            it.lim = BGA_NECK
        self.items.append(it)
        self.by_net[net].append(it)

    def _in_bga(self, it):
        """(ECP5) track, via or pad it meets a BGA_FANOUT area (on any of its layers: the areas are on every copper layer)"""
        for (x0, y0, x1, y1), P in self.bga:
            if it.box[0] > x1 or it.box[2] < x0 or it.box[1] > y1 or it.box[3] < y0:
                continue
            if it.kind == "trk":
                if P.Collide(pcbnew.SEG(V(it.a), V(it.b)), F(it.r)):
                    return True
            elif it.kind == "via":
                if P.Collide(V(it.a), F(it.r)):
                    return True
            else:
                s = pcbnew.SHAPE_POLY_SET(item_poly(it, it.layers[0]))
                try:
                    s.BooleanIntersection(P)
                except TypeError:
                    s.BooleanIntersection(P, pcbnew.SHAPE_POLY_SET.PM_FAST)
                if s.OutlineCount():
                    return True
        return False

    # ---- joins
    def _pair(self, A, B, layer):
        """the join of A and B on layer (A.kind <= B.kind in fill < pad < trk < via order is not assumed), or None"""
        ka, kb = A.kind, B.kind
        if ka == "trk" and kb == "trk":
            d, pa, pb = seg_seg(A.a, A.b, B.a, B.b)
            o = A.r + B.r - d
            if o < -TOUCH:
                return None
            for X, Y in ((A, B), (B, A)):
                for e in (X.a, X.b):
                    if sd(e, Y.a, Y.b)[0] < PROPER:
                        return Join(A, B, layer, True, 2 * min(A.r, B.r), e, e, o, end=(X, e))
            c, _ = chord(A, B, layer)
            end = None
            for X, Y in ((A, B), (B, A)):           # the end nearest the other track, if it is the contact
                for e in (X.a, X.b):
                    if sd(e, Y.a, Y.b)[0] <= X.r + Y.r + TOUCH and (end is None or sd(e, Y.a, Y.b)[0] < end[2]):
                        end = (X, e, sd(e, Y.a, Y.b)[0])
            return Join(A, B, layer, False, c, pa, pb, o, end=end[:2] if end else None)
        if {ka, kb} == {"trk", "via"}:
            t, v = (A, B) if ka == "trk" else (B, A)
            d, u = sd(v.a, t.a, t.b)
            o = t.r + v.r - d
            if o < -TOUCH:
                return None
            q = (t.a[0] + u * (t.b[0] - t.a[0]), t.a[1] + u * (t.b[1] - t.a[1]))
            for e in (t.a, t.b):
                if math.dist(e, v.a) < PROPER:
                    return Join(A, B, layer, True, 2 * t.r, e, e, o, end=(t, e))
            c, _ = chord(t, v, layer)
            e = min((t.a, t.b), key=lambda e: math.dist(e, v.a))
            end = (t, e) if math.dist(e, v.a) <= t.r + v.r + TOUCH else None
            ca, cb = (q, v.a) if ka == "trk" else (v.a, q)
            return Join(A, B, layer, False, c, ca, cb, o, end=end)
        if ka == "via" and kb == "via":
            d = math.dist(A.a, B.a)
            o = A.r + B.r - d
            if o < -TOUCH:
                return None
            if d < PROPER:
                return Join(A, B, layer, True, 2 * min(A.r, B.r), A.a, B.a, o)
            c, _ = chord(A, B, layer)
            return Join(A, B, layer, False, c, A.a, B.a, o)
        # pads and fills: KiCad's polygons
        if "fill" in (ka, kb) or "pad" in (ka, kb):
            X, Y = (A, B) if ka in ("pad", "fill") else (B, A)          # X a pad or fill
            Xp = item_poly(X, layer)
            if Y.kind == "trk":
                for e in (Y.a, Y.b):
                    if deep_inside(X, layer, e, Y.r):
                        return self._join(A, B, X, Y, layer, True, 2 * Y.r, e, e, 1.0, end=(Y, e))
                if Xp.Collide(pcbnew.SEG(V(Y.a), V(Y.b)), 0):
                    q = self._cross(Xp, Y)
                    return self._join(A, B, X, Y, layer, True, 2 * Y.r, q, q, 1.0)
                if not Xp.Collide(pcbnew.SEG(V(Y.a), V(Y.b)), F(Y.r + TOUCH)):
                    return None
                c, cen = chord(X, Y, layer)
                cen = cen or Y.a
                d, u = sd(cen, Y.a, Y.b)
                q = (Y.a[0] + u * (Y.b[0] - Y.a[0]), Y.a[1] + u * (Y.b[1] - Y.a[1]))
                e = min((Y.a, Y.b), key=lambda e: math.dist(e, cen))
                end = (Y, e) if math.dist(e, q) < 1e-6 or u in (0.0, 1.0) else None
                return self._join(A, B, X, Y, layer, False, c, X.a if X.kind == "pad" else cen, q, 0.0, end=end)
            if Y.kind == "via":
                if deep_inside(X, layer, Y.a, min(X.lim, Y.lim) / 2):
                    return self._join(A, B, X, Y, layer, True, 2 * Y.r, Y.a, Y.a, 1.0)
                if not Xp.Collide(V(Y.a), F(Y.r + TOUCH)):
                    return None
                c, cen = chord(X, Y, layer)
                return self._join(A, B, X, Y, layer, False, c, X.a if X.kind == "pad" else (cen or Y.a), Y.a, 0.0)
            # pad-pad, pad-fill, fill-fill
            c, cen = chord(X, Y, layer)
            if cen is None:
                return None
            return self._join(A, B, X, Y, layer, c >= min(X.lim, Y.lim), c, cen, cen, 0.0)
        return None

    @staticmethod
    def _cross(Xp, Y):
        """a point of track Y's centre-line inside polygon Xp"""
        for k in range(0, 21):
            u = k / 20.0
            q = (Y.a[0] + u * (Y.b[0] - Y.a[0]), Y.a[1] + u * (Y.b[1] - Y.a[1]))
            if Xp.Contains(V(q)):
                return q
        return Y.a

    @staticmethod
    def _join(A, B, X, Y, layer, proper, neck, cx, cy, o, end=None):
        ca, cb = (cx, cy) if A is X else (cy, cx)
        return Join(A, B, layer, proper, neck, ca, cb, o, end=end)

    def joins(self, net):
        its = self.by_net.get(net, [])
        grid = collections.defaultdict(list)
        G = 0.5
        for it in its:
            for gx in range(int(math.floor((it.box[0] - TOUCH) / G)), int(math.floor((it.box[2] + TOUCH) / G)) + 1):
                for gy in range(int(math.floor((it.box[1] - TOUCH) / G)), int(math.floor((it.box[3] + TOUCH) / G)) + 1):
                    grid[(gx, gy)].append(it)
        seen = set()
        out = []
        for cell in grid.values():
            for x in range(len(cell)):
                for y in range(x + 1, len(cell)):
                    A, B = cell[x], cell[y]
                    key = (min(A.i, B.i), max(A.i, B.i))
                    if key in seen:
                        continue
                    seen.add(key)
                    if A.box[0] > B.box[2] + TOUCH or B.box[0] > A.box[2] + TOUCH or \
                            A.box[1] > B.box[3] + TOUCH or B.box[1] > A.box[3] + TOUCH:
                        continue
                    best = None
                    for L in set(A.layers) & set(B.layers):
                        j = self._pair(A, B, L)
                        if j is not None and (best is None or (j.good, j.neck) > (best.good, best.neck)):
                            best = j
                    if best is not None:
                        out.append(best)
        return its, out

    # ---- the graph
    def analyse(self, net):
        """(items, joins, narrow joins each with .verdict 'ONLY JOIN' / 'LOOP x mm' / None)"""
        its, js = self.joins(net)
        st = collections.defaultdict(list)            # item -> [(param, node)]
        nid = [0]

        def node(it, p):
            if it.kind != "trk":
                if not st[it.i]:
                    st[it.i].append((0.0, nid[0]))
                    nid[0] += 1
                return st[it.i][0][1]
            u = sd(p, it.a, it.b)[1] * it.length
            for q, n in st[it.i]:
                if abs(q - u) < 1e-4:
                    return n
            st[it.i].append((u, nid[0]))
            nid[0] += 1
            return nid[0] - 1

        for it in its:
            if it.kind == "trk":
                node(it, it.a)
                node(it, it.b)
        adj = collections.defaultdict(list)
        for j in js:
            j.ca, j.cb = j.ca or j.A.a, j.cb or j.B.a
            j.nodes = (node(j.A, j.ca), node(j.B, j.cb))
        for i, lst in st.items():
            lst.sort()
            for (u0, n0), (u1, n1) in zip(lst, lst[1:]):
                adj[n0].append((n1, u1 - u0))
                adj[n1].append((n0, u1 - u0))
        for j in js:
            if j.good:
                na, nb = j.nodes
                w = math.dist(j.ca, j.cb)
                adj[na].append((nb, w))
                adj[nb].append((na, w))
        narrow = []
        idx = collections.defaultdict(list)
        for it in its:
            idx[(int(it.box[0] // 1), int(it.box[1] // 1))].append(it)
        for j in js:
            if j.good:
                continue
            p = ((j.ca[0] + j.cb[0]) / 2, (j.ca[1] + j.cb[1]) / 2)
            if any(C is not j.A and C is not j.B and j.layer in C.layers and
                   C.box[0] - 0.01 <= p[0] <= C.box[2] + 0.01 and C.box[1] - 0.01 <= p[1] <= C.box[3] + 0.01 and
                   deep_inside(C, j.layer, p, j.lim / 2) for C in its):
                continue                             # a third item's copper covers the contact: the union is solid
            narrow.append(j)
        for j in narrow:
            na, nb = j.nodes
            dist = {na: 0.0}
            pq = [(0.0, na)]
            f = None
            while pq:
                d, u = heapq.heappop(pq)
                if u == nb:
                    f = d
                    break
                if d > dist.get(u, 1e18) or d > 50.0:
                    continue
                for v, w in adj[u]:
                    nd = d + w
                    if nd < dist.get(v, 1e18):
                        dist[v] = nd
                        heapq.heappush(pq, (nd, v))
            j.verdict, j.geo = ("ONLY JOIN" if f is None else ("LOOP %.2f mm" % f if f > LOOP_MM else None)), f
        return its, js, narrow


def scan(board, pours=True, nets=None):
    """every net's narrow joins: [(net, join, verdict, geodesic)] and the Board"""
    NB = Board(board, pours=pours)
    out = []
    for n in sorted(NB.by_net):
        if nets and n not in nets:
            continue
        _, _, narrow = NB.analyse(n)
        for j in narrow:
            out.append((n, j, j.verdict, j.geo))
    return NB, out


def describe(NB, n, j, v, f):
    b = NB.b
    return "%-24s %-6s neck %.3f mm  %-14s %s  /  %s" % (
        n.split("/")[-1][:24], b.GetLayerName(j.layer), j.neck, v or "redundant", j.A.name(b), j.B.name(b))


# ---- KiCad's own measure (DRC_TEST_PROVIDER_CONNECTION_WIDTH's way, reproduced: on s514 its G1_VT 0.0115, LOOP1_P
# 0.0919 and +3V3_SZG 0.0272 mm come out to the 0.1 um): the net's copper on a layer merged from ERROR_OUTSIDE polygons
# at the board's 5 um, unfractured, and every place two stretches of an outline more than ARC apart along it (or on two
# of its chains) come nearer than MIN_NECK across copper
UARC = 0.3


def union_poly(b, net, L, err=0.005):
    U = pcbnew.SHAPE_POLY_SET()
    for z in b.Zones():
        if z.GetNetname() == net and not z.GetIsRuleArea() and z.IsOnLayer(L) and z.IsFilled():
            U.Append(z.GetFilledPolysList(L))
    for t in b.GetTracks():
        if t.GetNetname() == net and t.IsOnLayer(L) and (t.GetClass() != "PCB_VIA" or t.FlashLayer(L)):
            s = pcbnew.SHAPE_POLY_SET()
            t.TransformShapeToPolygon(s, L, 0, F(err), pcbnew.ERROR_OUTSIDE)
            U.Append(s)
    for fp in b.GetFootprints():
        for p in fp.Pads():
            if p.GetNetname() == net and p.IsOnLayer(L) and p.FlashLayer(L):
                s = pcbnew.SHAPE_POLY_SET()
                p.TransformShapeToPolygon(s, L, 0, F(err), pcbnew.ERROR_OUTSIDE)
                U.Append(s)
    try:
        U.Simplify()
    except TypeError:
        U.Simplify(pcbnew.SHAPE_POLY_SET.PM_FAST)
    return U


def _substantial(pts, m, k0, W):
    """KiCad's POLYGON_TEST::isSubstantial: walking the outline from vertex m towards segment k0..k0+1, both ways, the
    walk must reach more than W off m in x and in y before it gets there"""
    n = len(pts)
    x0, y0 = pts[m]
    for step, stop in ((1, k0 % n), (-1, (k0 + 1) % n)):
        i, xc, yc, c = (m + step) % n, False, False, 0
        while i != stop and i != m and c < n and not (xc and yc):
            xc = xc or abs(pts[i][0] - x0) > W
            yc = yc or abs(pts[i][1] - y0) > W
            i, c = (i + step) % n, c + 1
        if i == stop and not (xc and yc):
            return False
    return True


def outline_necks(isl, W=MIN_NECK, ARC=UARC, G=0.2, sep=0.3):
    """[(width, mid, u, v)]: u a vertex of the outline, v the nearest point of a far stretch, copper between.  Far: on
    another chain, or (ARC a number) more than ARC along the outline, or (ARC "kicad") KiCad's substantial walk"""
    cs = []
    for k in range(isl.OutlineCount()):
        for ch in [isl.Outline(k)] + [isl.Hole(k, h) for h in range(isl.HoleCount(k))]:
            cs.append([(T(ch.CPoint(m).x), T(ch.CPoint(m).y)) for m in range(ch.PointCount())])
    segs, grid = [], collections.defaultdict(list)
    for ci, pts in enumerate(cs):
        n, s = len(pts), 0.0
        per = sum(math.dist(pts[m], pts[(m + 1) % n]) for m in range(n))
        for m in range(n):
            a, c = pts[m], pts[(m + 1) % n]
            L = math.dist(a, c)
            segs.append((ci, s, s + L, per, a, c, m))
            k = len(segs) - 1
            for gx in range(int((min(a[0], c[0]) - W) // G), int((max(a[0], c[0]) + W) // G) + 1):
                for gy in range(int((min(a[1], c[1]) - W) // G), int((max(a[1], c[1]) + W) // G) + 1):
                    grid[(gx, gy)].append(k)
            s += L
    found = []
    for ci, pts in enumerate(cs):
        n, s = len(pts), 0.0
        for m in range(n):
            v0 = pts[m]
            for k in set(grid[(int(v0[0] // G), int(v0[1] // G))]):
                cj, s0, s1, per2, a, c, k0 = segs[k]
                if cj == ci:
                    if k0 == m or (k0 + 1) % n == m:
                        continue
                    if ARC == "kicad":
                        if not _substantial(pts, m, k0, W):
                            continue
                    elif min(abs(s - s0), per2 - abs(s - s0), abs(s - s1), per2 - abs(s - s1)) < ARC:
                        continue
                d, u = sd(v0, a, c)
                if d >= W:
                    continue
                q = (a[0] + u * (c[0] - a[0]), a[1] + u * (c[1] - a[1]))
                mid = ((v0[0] + q[0]) / 2, (v0[1] + q[1]) / 2)
                if d > 1e-4 and not isl.Contains(V(mid)):
                    continue
                found.append((d, mid, v0, q))
            s += math.dist(v0, pts[(m + 1) % n])
    found.sort()
    keep = []
    for f in found:
        if all(math.dist(f[1], g[1]) > sep for g in keep):
            keep.append(f)
    return keep


def union_spots(b, net, L, ARC=UARC, sep=0.3):
    U = union_poly(b, net, L)
    out = []
    for k in range(U.OutlineCount()):
        out += outline_necks(U.UnitSet(k), ARC=ARC, sep=sep)      # (Simplify's union is already in holes form: unfracturing it lost
                                                 # G1_VT's and +3V3_SZG's spots on s514)
    return out


def edge_dist(it, layer, p):
    """distance from p to item it's outline on layer (mm)"""
    if it.kind == "trk":
        return abs(sd(p, it.a, it.b)[0] - it.r)
    if it.kind == "via":
        return abs(math.dist(p, it.a) - it.r)
    P = item_poly(it, layer)
    es = _edges(P, (p[0] - 0.3, p[1] - 0.3, p[0] + 0.3, p[1] + 0.3))
    return min((sd(p, a, c)[0] for a, c in es), default=9.0)


def spot_items(NB, net, layer, u, v):
    """the two items whose outlines make the neck: nearest u, nearest v (different items where it can)"""
    its = [it for it in NB.by_net.get(net, []) if layer in it.layers and
           it.box[0] - 0.3 <= u[0] <= it.box[2] + 0.3 and it.box[1] - 0.3 <= u[1] <= it.box[3] + 0.3]
    if not its:
        return None, None
    du = sorted(its, key=lambda it: edge_dist(it, layer, u))
    dv = sorted(its, key=lambda it: edge_dist(it, layer, v))
    X = du[0]
    if dv[0] is not X:
        return X, dv[0]
    if len(dv) > 1 and edge_dist(dv[1], layer, v) < 0.005:
        return X, dv[1]
    return X, X                                  # both sides on one item's outline: a crack or pinch in it


def geodesic(NB, net, X, Y, p):
    """the copper path (mm) from X to Y near p through the net's good joins, X-Y's own joins left out; None if none"""
    its, js = NB.joins(net)
    st = collections.defaultdict(list)
    nid = [0]

    def node(it, q):
        if it.kind != "trk":
            if not st[it.i]:
                st[it.i].append((0.0, nid[0]))
                nid[0] += 1
            return st[it.i][0][1]
        u = sd(q, it.a, it.b)[1] * it.length
        for w, n in st[it.i]:
            if abs(w - u) < 1e-4:
                return n
        st[it.i].append((u, nid[0]))
        nid[0] += 1
        return nid[0] - 1
    for it in its:
        if it.kind == "trk":
            node(it, it.a)
            node(it, it.b)
    src, dst = node(X, p), node(Y, p)
    edges = []
    for j in js:
        if not j.good or {j.A.i, j.B.i} == {X.i, Y.i}:
            continue
        ca, cb = j.ca or j.A.a, j.cb or j.B.a
        edges.append((node(j.A, ca), node(j.B, cb), math.dist(ca, cb)))
    adj = collections.defaultdict(list)
    for a, c, w in edges:
        adj[a].append((c, w))
        adj[c].append((a, w))
    for lst in st.values():
        lst.sort()
        for (u0, n0), (u1, n1) in zip(lst, lst[1:]):
            adj[n0].append((n1, u1 - u0))
            adj[n1].append((n0, u1 - u0))
    dist = {src: 0.0}
    pq = [(0.0, src)]
    while pq:
        d, u = heapq.heappop(pq)
        if u == dst:
            return d
        if d > dist.get(u, 1e18) or d > 50.0:
            continue
        for v, w in adj[u]:
            if d + w < dist.get(v, 1e18):
                dist[v] = d + w
                heapq.heappush(pq, (d + w, v))
    return None
