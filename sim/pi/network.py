"""network.py - one net's copper as a conductor network: zone fills (and pads, via lands) as square cells, tracks as
line segments, vias and plated pins as barrels between layers.  The DC solve (dc.py) uses its conductances; the PDN
model (pdn.py) adds each element's inductance and capacitance to the ground planes.

    N = NetModel(B, "+2V5_CML", h=0.1)
    N.node_of_pad(pad) -> node index;  N.edges: arrays a, b, g (siemens), kind, length/width/layer for the AC model
"""
import collections
import math

import numpy as np
import scipy.sparse as sp
from scipy.sparse.csgraph import connected_components

import stack as S


def _pt_poly(x, y, poly):
    """Distance from a point to a filled polygon (0 inside)."""
    from matplotlib.path import Path
    if Path(poly).contains_point((x, y)):
        return 0.0
    a, b = poly, np.roll(poly, -1, axis=0)
    d = b - a
    L2 = np.maximum((d ** 2).sum(1), 1e-18)
    t = np.clip(((x - a[:, 0]) * d[:, 0] + (y - a[:, 1]) * d[:, 1]) / L2, 0, 1)
    return float(np.min(np.hypot(a[:, 0] + t * d[:, 0] - x, a[:, 1] + t * d[:, 1] - y)))


def _seg_poly(x1, y1, x2, y2, poly, n=24):
    """(distance, t): the closest approach of segment (x1,y1)-(x2,y2) to a filled polygon, and where along the segment
    (t in 0..1).  Sampled along the segment, then refined about the best sample."""
    ts = np.linspace(0, 1, n + 1)
    ds = [_pt_poly(x1 + t * (x2 - x1), y1 + t * (y2 - y1), poly) for t in ts]
    k = int(np.argmin(ds))
    lo, hi = ts[max(k - 1, 0)], ts[min(k + 1, n)]
    for _ in range(12):
        m1, m2 = lo + (hi - lo) / 3, hi - (hi - lo) / 3
        if _pt_poly(x1 + m1 * (x2 - x1), y1 + m1 * (y2 - y1), poly) < _pt_poly(x1 + m2 * (x2 - x1), y1 + m2 * (y2 - y1), poly):
            hi = m2
        else:
            lo = m1
    t = 0.5 * (lo + hi)
    return _pt_poly(x1 + t * (x2 - x1), y1 + t * (y2 - y1), poly), t


# (pod agent, 2026-12-24) True (dc.py --apart): cells of two separate pieces of one net are never neighbours, however close they stand.
# Without it a gap under about 1.4 cells is bridged; the pod has gaps of 0.01 to 0.05 mm between a net's own pieces.
APART = False


class NetModel:
    def __init__(self, B, net, h=0.1, temp_c=20.0, layers=None):
        self.B, self.net, self.h, self.temp_c = B, net, h, temp_c
        g = self.g = B.grid(h)
        layers = layers or S.LAYERS
        self.layers = layers
        rho = S.rho(temp_c)
        # ---- cells --------------------------------------------------------------------------------------------
        self.mask, self.idx = {}, {}
        xs, ys, ls, zc = [], [], [], []
        n = 0
        for li, l in enumerate(S.LAYERS):
            m = B.mask(g, net, l) if l in layers else np.zeros((g.ny, g.nx), bool)
            zm = B.mask(g, net, l, pads=False, vias=False) if (l in layers and (net, l) in B.zones) else None
            self.mask[l] = m
            zc.append(zm[m] if zm is not None else np.zeros(int(m.sum()), bool))
            ix = -np.ones(m.shape, np.int64)
            k = int(m.sum())
            ix[m] = np.arange(n, n + k)
            self.idx[l] = ix
            ii, jj = np.nonzero(m)
            xs.append(g.x0 + (jj + 0.5) * h)
            ys.append(g.y0 + (ii + 0.5) * h)
            ls.append(np.full(k, li))
            n += k
        self.n_cells = n
        self.zone_cell = np.concatenate(zc) if zc else np.zeros(0, bool)     # a cell of a zone fill (not a land)
        A, Bn, G, K = [], [], [], []
        Lk, Wk, Ly = [], [], []          # the AC model's geometry: length, width (mm), layer index
        for li, l in enumerate(S.LAYERS):
            ix = self.idx[l]
            gs = 1.0 / S.sheet_r(l, temp_c)
            # the isotropic nine-point stencil: 2/3 of the sheet conductance to each side neighbour, 1/6 to each
            # corner one (a uniform sheet keeps its resistance; a one-cell diagonal spoke stays joined)
            for a, b, wgt, ln in ((ix[:, :-1], ix[:, 1:], 2 / 3, h), (ix[:-1, :], ix[1:, :], 2 / 3, h),
                                  (ix[:-1, :-1], ix[1:, 1:], 1 / 6, h * math.sqrt(2)),
                                  (ix[:-1, 1:], ix[1:, :-1], 1 / 6, h * math.sqrt(2))):
                ok = (a >= 0) & (b >= 0)
                A.append(a[ok]); Bn.append(b[ok]); G.append(np.full(ok.sum(), gs * wgt)); K.append(np.zeros(ok.sum(), int))
                Lk.append(np.full(ok.sum(), ln)); Wk.append(np.full(ok.sum(), h * wgt * ln / h)); Ly.append(np.full(ok.sum(), li))
        # ---- extra nodes (track ends off copper) ----------------------------------------------------------------
        ex_xy, ex_l = [], []
        endpoint = {}

        def cell_node(li, x, y, reach=0.0):
            i, j = g.ij(x, y)
            ix = self.idx[S.LAYERS[li]]
            if g.inside(i, j) and ix[i, j] >= 0:
                return ix[i, j]
            if reach > 0:                    # a track ending just off a pad's edge
                r = int(math.ceil(reach / h))
                best = None
                for di in range(-r, r + 1):
                    for dj in range(-r, r + 1):
                        if g.inside(i + di, j + dj) and ix[i + di, j + dj] >= 0:
                            d = di * di + dj * dj
                            if best is None or d < best[0]:
                                best = (d, ix[i + di, j + dj])
                if best:
                    return best[1]
            return None

        def free_node(li, x, y):
            key = (li, round(x, 3), round(y, 3))
            if key not in endpoint:
                endpoint[key] = n + len(ex_xy)
                ex_xy.append((x, y)); ex_l.append(li)
            return endpoint[key]

        segs = [(S.LAYERS.index(l), x1, y1, x2, y2, w) for (l, x1, y1, x2, y2, w) in B.tracks.get(net, [])
                if l in layers]
        # vias and pads a track runs over (not ending on them) join it there too
        # (S3b) a pad is tested by its polygon (a track can graze a rectangular pad's corner beyond its inscribed
        # circle, as KiCad joins it); a via by its land's circle
        taps = collections.defaultdict(list)
        for (x, y, dr, dia, t, b) in B.vias.get(net, []):
            for li in range(S.LAYERS.index(t), S.LAYERS.index(b) + 1):
                taps[li].append((x, y, dia / 2, None))
        for p in B.pads.get(net, []):
            if p["poly"]:
                px_ = [q[0] for q in p["poly"]]
                py_ = [q[1] for q in p["poly"]]
                r = min(max(px_) - min(px_), max(py_) - min(py_)) / 2
                for l in p["layers"]:
                    taps[S.LAYERS.index(l)].append((p["x"], p["y"], r, np.asarray(p["poly"], float)))
        cut_pts = set()
        segs = self._split_tees(segs, taps, cut_pts)
        snap = self._snap_ends(segs)
        # a cluster of overlapping ends is one joint (S3b, 2026-11-26): an end on copper keeps its own cell, an end off
        # copper meets the cluster's node, and the node is joined to every member's cell by a short piece of track.
        # (It took the first member's cell for every end off copper; a cluster can span a millimetre, so a track
        # from a pad to a via pair had both ends on the pad's cell and the pad was cut off: gate_pw8's R1331.)
        cl_cells = collections.defaultdict(dict)       # rep -> {cell: (x, y, w)}
        for li, x1, y1, x2, y2, w in segs:
            for x, y in ((x1, y1), (x2, y2)):
                rep = (li,) + snap.get((li, round(x, 4), round(y, 4)), (x, y))
                c = cell_node(li, x, y, reach=w / 2)
                if c is not None and (c not in cl_cells[rep] or w > cl_cells[rep][c][2]):
                    cl_cells[rep][c] = (x, y, w)
        t_of = lambda li: S.CU_T[S.LAYERS[li]] * 1e-3
        hubs = set()
        cap_links = []
        cell_xy = np.c_[np.concatenate(xs), np.concatenate(ys)] if xs else np.zeros((0, 2))

        def off_tap(px, py, tx, ty, tr, poly):
            """How far a point lies off one pad or via land (0 or less: on it)."""
            return (math.hypot(tx - px, ty - py) - tr) if poly is None else _pt_poly(px, py, poly)

        def tap_cell(li, x, y, tx, ty, tr, poly, reach):
            """The cell of one pad or via land (its centre within a cell of it) nearest a point, within reach; else
            the cell at its centre."""
            i, j = g.ij(x, y)
            ix = self.idx[S.LAYERS[li]]
            r = int(math.ceil(reach / h))
            best = None
            for di in range(-r, r + 1):
                for dj in range(-r, r + 1):
                    if not g.inside(i + di, j + dj) or ix[i + di, j + dj] < 0:
                        continue
                    k = ix[i + di, j + dj]
                    if off_tap(cell_xy[k, 0], cell_xy[k, 1], tx, ty, tr, poly) > h:
                        continue
                    d = math.hypot(cell_xy[k, 0] - x, cell_xy[k, 1] - y)
                    if best is None or d < best[0]:
                        best = (d, k)
            return best[1] if best else cell_node(li, tx, ty)

        for li, x1, y1, x2, y2, w in segs:
            L = math.hypot(x2 - x1, y2 - y1)
            if L < 1e-6:
                continue
            ends = []
            for x, y in ((x1, y1), (x2, y2)):
                c = cell_node(li, x, y, reach=w / 2 + (h if (li, round(x, 4), round(y, 4)) in cut_pts else 0.0))
                rep = (li,) + snap.get((li, round(x, 4), round(y, 4)), (x, y))
                if c is None:
                    c = free_node(li, rep[1], rep[2])
                    hubs.add(rep)
                ends.append(c)
                # (S3b) the end's round cap joins every other pad or via land it overlaps (a 1 mm track ending on a
                # regulator's pin 9 also covers pin 8: KiCad joins them)
                for (tx, ty, tr, poly) in taps.get(li, []):
                    if abs(tx - x) > w / 2 + 3.0 or abs(ty - y) > w / 2 + 3.0:
                        continue
                    dd = off_tap(x, y, tx, ty, tr, poly)
                    if dd >= w / 2:
                        continue                   # its cap misses that copper
                    if dd <= 0.0:
                        # the end is on that copper, and so is its node when the node is the end's own cell (that
                        # cell's centre is within a cell of the end).  (helper to Pod layout agent 20, 2026-12-09)
                        # But an end on bare cells takes the nearest cell within reach, counted in whole cells from
                        # its own, and that can be another copper's: a B.Cu end on R546.1's rounded corner took a
                        # 0.6 mm via land's cell one step away over the pad's a diagonal step away, and the pad was
                        # cut off (heater 4's MODEL GAP once grow_vias enlarged the via; at 0.45 mm the land did not
                        # reach that cell).  Join the node to that copper's nearest cell too.
                        if c < n and off_tap(cell_xy[c, 0], cell_xy[c, 1], tx, ty, tr, poly) <= h:
                            continue
                        tc = tap_cell(li, x, y, tx, ty, tr, poly, w / 2 + h)
                        if tc is not None and tc != c:
                            cap_links.append((c, tc, li, w, h / 2))
                        continue
                    tc = cell_node(li, tx, ty)
                    if tc is None or tc == c:
                        continue
                    if c < n:                          # the end's own cell already in that pad or land: nothing to add
                        ex_ = cell_xy[c]
                        if off_tap(ex_[0], ex_[1], tx, ty, tr, poly) <= h / 2:
                            continue
                    cap_links.append((c, tc, li, w, max(dd, h / 2)))
            A.append(np.array([ends[0]])); Bn.append(np.array([ends[1]]))
            G.append(np.array([(w * 1e-3) * t_of(li) / (rho * L * 1e-3)])); K.append(np.array([1]))
            Lk.append(np.array([L])); Wk.append(np.array([w])); Ly.append(np.array([li]))
        for c, tc, li, w, L in set(cap_links):
            A.append(np.array([c])); Bn.append(np.array([tc]))
            G.append(np.array([(w * 1e-3) * t_of(li) / (rho * L * 1e-3)])); K.append(np.array([1]))
            Lk.append(np.array([L])); Wk.append(np.array([w])); Ly.append(np.array([li]))
        for rep, cells in cl_cells.items():
            if len(cells) < 2 and rep not in hubs:
                continue
            li, hx, hy = rep
            hub = free_node(li, hx, hy) if rep in hubs else None
            items = list(cells.items())
            if hub is None:                        # every member on copper, on different cells: join them to the first
                hub, (hx, hy, _) = items[0][0], items[0][1]
                items = items[1:]
            for c, (x, y, w) in items:
                L = max(math.hypot(x - hx, y - hy), h / 2)
                A.append(np.array([hub])); Bn.append(np.array([c]))
                G.append(np.array([(w * 1e-3) * t_of(li) / (rho * L * 1e-3)])); K.append(np.array([1]))
                Lk.append(np.array([L])); Wk.append(np.array([w])); Ly.append(np.array([li]))
        n_all = n + len(ex_xy)
        if ex_xy:
            ex = np.array(ex_xy)
            xs.append(ex[:, 0]); ys.append(ex[:, 1]); ls.append(np.array(ex_l))
        # ---- barrels: vias and plated pins ------------------------------------------------------------------------
        barrels = [(x, y, dr, S.LAYERS.index(t), S.LAYERS.index(b)) for (x, y, dr, dia, t, b) in B.vias.get(net, [])]
        for p in B.pads.get(net, []):
            if p["drill"][0] > 0 and len(p["layers"]) > 1:
                lis = sorted(S.LAYERS.index(l) for l in p["layers"])
                barrels.append((p["x"], p["y"], min(p["drill"]), lis[0], lis[-1]))
        self.barrels = []
        for x, y, dr, t, b in barrels:
            on = [li for li in range(t, b + 1) if cell_node(li, x, y) is not None]
            for l1, l2 in zip(on[:-1], on[1:]):
                dz = (S.z_of(S.LAYERS[l2]) - S.z_of(S.LAYERS[l1])) * 1e-3
                area = math.pi * (dr * 1e-3 + S.VIA_PLATING * 1e-3) * S.VIA_PLATING * 1e-3
                A.append(np.array([cell_node(l1, x, y)])); Bn.append(np.array([cell_node(l2, x, y)]))
                G.append(np.array([area / (rho * dz)])); K.append(np.array([2]))
                Lk.append(np.array([dz * 1e3])); Wk.append(np.array([dr])); Ly.append(np.array([l1 * 10 + l2]))
            self.barrels.append((x, y, dr, on))
        self.n = n_all
        self.x = np.concatenate(xs) if xs else np.zeros(0)
        self.y = np.concatenate(ys) if ys else np.zeros(0)
        self.li = np.concatenate(ls) if ls else np.zeros(0, int)
        self.a = np.concatenate(A).astype(np.int64)
        self.b = np.concatenate(Bn).astype(np.int64)
        self.gc = np.concatenate(G)
        self.kind = np.concatenate(K)              # 0 sheet, 1 track, 2 barrel
        self.length = np.concatenate(Lk)
        self.width = np.concatenate(Wk)
        self.elayer = np.concatenate(Ly)
        self.cut = self._cut_between_pieces() if APART and self.n_cells else 0
        adj = sp.coo_matrix((np.ones(len(self.a)), (self.a, self.b)), shape=(self.n, self.n))
        self.ncomp, self.comp = connected_components(adj, directed=False)
        self._cell_node = cell_node

    def _cut_between_pieces(self):
        """Take out the sheet edges between cells of two separate pieces of copper (the union of the net's fills, pads and via lands on
        the layer); returns how many.  Tracks, vias and pins join the pieces where they do on the board."""
        import shapely
        lab = np.zeros(self.n, int)
        for li, l in enumerate(S.LAYERS):
            sel = np.nonzero(self.li[:self.n_cells] == li)[0]
            if not len(sel):
                continue
            ps = [shapely.Polygon(rings[0], [h for h in rings[1:] if len(h) >= 3])
                  for rings in self.B.zones.get((self.net, l), []) if len(rings[0]) >= 3]
            ps += [shapely.Polygon(p["poly"]) for p in self.B.pads.get(self.net, []) if self.B.pad_on(p, l) and p["poly"]]
            ps += [shapely.Point(x, y).buffer(dia / 2) for x, y, dr, dia, t, b in self.B.vias.get(self.net, [])
                   if S.LAYERS.index(t) <= li <= S.LAYERS.index(b)]
            u = shapely.union_all([shapely.make_valid(q) for q in ps])
            parts = [q for q in getattr(u, "geoms", [u]) if q.geom_type == "Polygon"]
            q, k = shapely.STRtree(parts).query_nearest(shapely.points(self.x[sel], self.y[sel]), all_matches=False)
            lab[sel[q]] = k + 1
        cut = (self.kind == 0) & (lab[self.a] != lab[self.b])
        for name in ("a", "b", "gc", "kind", "length", "width", "elayer"):
            setattr(self, name, getattr(self, name)[~cut])
        return int(cut.sum())

    @staticmethod
    def _snap_ends(segs):
        """Track ends whose copper overlaps (closer than their half widths summed) are one node, as KiCad counts them."""
        from scipy.spatial import cKDTree
        pts, ws = [], []
        for li, x1, y1, x2, y2, w in segs:
            for x, y in ((x1, y1), (x2, y2)):
                pts.append((li, x, y)); ws.append(w)
        if not pts:
            return {}
        P = np.array([(x, y, li * 1000.0) for li, x, y in pts])
        tree = cKDTree(P)
        parent = list(range(len(pts)))

        def find(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i
        for i, j in tree.query_pairs(max(ws)):
            if math.hypot(P[i, 0] - P[j, 0], P[i, 1] - P[j, 1]) < (ws[i] + ws[j]) / 2 and P[i, 2] == P[j, 2]:
                parent[find(i)] = find(j)
        out = {}
        for i, (li, x, y) in enumerate(pts):
            r = find(i)
            out[(li, round(x, 4), round(y, 4))] = (pts[r][1], pts[r][2])
        return out

    @staticmethod
    def _split_tees(segs, taps=None, cut_pts=None):
        """Split a segment where another one's end, or a via or pad of the net, lands on its middle.  The split points
        made for vias and pads are added to cut_pts (their ends look a little further for the pad's cells)."""
        ends = collections.Counter()
        for li, x1, y1, x2, y2, w in segs:
            ends[(li, round(x1, 3), round(y1, 3))] += 1
            ends[(li, round(x2, 3), round(y2, 3))] += 1
        cuts = collections.defaultdict(list)
        for li, x1, y1, x2, y2, w in segs:
            for (x, y) in ((x1, y1), (x2, y2)):
                # (S3b) an end shared by two stubs can still land on a third track's middle (two ball stubs meeting
                # on a rail escape): test every end, not only the lone ones
                for k, (lj, a1, b1, a2, b2, w2) in enumerate(segs):
                    if lj != li:
                        continue
                    dx, dy = a2 - a1, b2 - b1
                    L2 = dx * dx + dy * dy
                    if L2 < 1e-12:
                        continue
                    t = ((x - a1) * dx + (y - b1) * dy) / L2
                    if 0.001 < t < 0.999:
                        px, py = a1 + t * dx, b1 + t * dy
                        if math.hypot(px - x, py - y) < (w + w2) / 2:
                            cuts[k].append((t, x, y))
        for k, (li, a1, b1, a2, b2, w) in enumerate(segs):
            dx, dy = a2 - a1, b2 - b1
            L2 = dx * dx + dy * dy
            if L2 < 1e-12:
                continue
            L = math.sqrt(L2)
            for (x, y, r, poly) in (taps or {}).get(li, []):
                if math.hypot(x - 0.5 * (a1 + a2), y - 0.5 * (b1 + b2)) > L / 2 + w / 2 + 3.0:
                    continue
                if poly is None:
                    t = ((x - a1) * dx + (y - b1) * dy) / L2
                    hit = math.hypot(a1 + t * dx - x, b1 + t * dy - y) < w / 2 + r
                else:
                    d, t = _seg_poly(a1, b1, a2, b2, poly)
                    hit = d < w / 2
                if hit and 0.001 < t < 0.999:
                    px, py = a1 + t * dx, b1 + t * dy
                    if math.hypot(px - a1, py - b1) > 0.05 and math.hypot(px - a2, py - b2) > 0.05:
                        cuts[k].append((t, px, py))
                        if cut_pts is not None:
                            cut_pts.add((li, round(px, 4), round(py, 4)))
        out = []
        for k, (li, x1, y1, x2, y2, w) in enumerate(segs):
            if k not in cuts:
                out.append((li, x1, y1, x2, y2, w))
                continue
            pts = [(x1, y1)] + [(x, y) for t, x, y in sorted(cuts[k])] + [(x2, y2)]
            for (p, q) in zip(pts[:-1], pts[1:]):
                out.append((li, p[0], p[1], q[0], q[1], w))
        return out

    # ---- ports ---------------------------------------------------------------------------------------------------
    def node_of_pad(self, p):
        for l in p["layers"]:
            li = S.LAYERS.index(l)
            c = self._cell_node(li, p["x"], p["y"], reach=0.3)
            if c is not None:
                return c
        return None

    def cells_of_pad(self, p):
        """The raster cells under a pad's polygon on its first layer that has this net's copper there."""
        from PIL import Image, ImageDraw
        g = self.g
        for l in p["layers"]:
            ix = self.idx[l]
            if not p["poly"]:
                continue
            xs = [q[0] for q in p["poly"]]
            ys = [q[1] for q in p["poly"]]
            i0, j0 = g.ij(min(xs), min(ys))
            i1, j1 = g.ij(max(xs), max(ys))
            i0, j0 = max(i0 - 1, 0), max(j0 - 1, 0)
            i1, j1 = min(i1 + 2, g.ny), min(j1 + 2, g.nx)
            im = Image.new("1", (j1 - j0, i1 - i0), 0)
            pts = [((x - g.x0) / g.h - 0.5 - j0, (y - g.y0) / g.h - 0.5 - i0) for x, y in p["poly"]]
            ImageDraw.Draw(im).polygon(pts, fill=1, outline=1)
            sel = np.asarray(im, bool) & (ix[i0:i1, j0:j1] >= 0)
            if sel.any():
                return ix[i0:i1, j0:j1][sel]
        return np.zeros(0, np.int64)

    def node_at(self, layer, x, y, reach=0.3):
        return self._cell_node(S.LAYERS.index(layer), x, y, reach=reach)

    def laplacian(self, gc=None):
        gc = self.gc if gc is None else gc
        n = self.n
        Gm = sp.coo_matrix((np.concatenate([gc, gc, -gc, -gc]),
                            (np.concatenate([self.a, self.b, self.a, self.b]),
                             np.concatenate([self.a, self.b, self.b, self.a]))), shape=(n, n)).tocsr()
        return Gm
