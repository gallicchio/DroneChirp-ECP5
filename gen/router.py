"""A grid router with A* per connection, for a four-layer board whose In1 is
an unbroken ground plane: tracks go on F.Cu, In2.Cu and B.Cu (DroneChirp-ECP5: and In3.Cu, index 3; In1 and In4
are its two ground planes).

Adapted from the ECP5-2ADC-2DAC project's pcb/router.py.  Obstacles live in
reference-counted cell grids, one per (layer, width class): an obstacle of
radius R blocks every cell closer than R + clearance + half the track width,
so a track of that class is legal wherever its cells are free.  A net's own
pads and tracks are lifted out of the grids while it is routed, which lets a
track start inside its pad and join its own net anywhere.  Vias are through
vias and need a free cell on every routing layer in the via's class.

Grid pitch 0.1 mm, so the RP2354A's 0.4 mm pins sit on it.
"""
import heapq, math
from array import array

PITCH = 0.1
# (Layout agent 10, 2026-11-27, P31) the layers from gen/stack.py: on 8 layers (the default) F, In2, B, In5, In4 (In1,
# In3, In6 the ground planes; In4 the supplies, index 4, where a signal pays stack.IN4_SIG_COST a step unless its
# layer-cost table names it); on 6, F, In2, B, In3 (In1 and In4 the planes).  The pod's indices (0 F, 1 In2, 2 B) keep
# their meaning; index 3 is the second inner signal layer
import stack as _ST
LAYERS = list(_ST.ROUTER)
NL = len(LAYERS)
LC_DEFAULT = list(_ST.LC_DEFAULT)              # a layer's step-cost multiplier where a search's table leaves it out
CLEAR = 0.16                                   # rules ask 0.15; the grid rounds
# half widths: fine 0.127 mm, thin 0.15, mid 0.2, wide 0.4, via 0.45 mm pad
# half widths: fine 0.127 mm, thin 0.15, mid 0.2, mid2 0.3, wide 0.4, fat 0.8 (a track wider than its
# class's half width overlaps its neighbours: Response 8's first board routed 0.8 mm rails as "wide")
# DroneChirp-ECP5: "vin", the drone input's power path (gen/project.py's Power_VIN class), for the widening only: 1.5 mm
# and the class's 0.04 mm over the grid's clearance either side (routing.Router.cls_for), 1.58 mm
SVIA_ = tuple(float(v) for v in __import__("os").environ.get("DRONECHIRP_SVIA", "0.3,0.15").split(","))   # (ECP5 layout agent 12) DRONECHIRP_SVIA: the small via
CLASSES = {"fine": 0.0635, "thin": 0.075, "mid": 0.1, "mid2": 0.15, "wide": 0.2, "fat": 0.4, "vin": 0.8, "via": 0.225,
           "svia": SVIA_[0] / 2}
CLS = ["fine", "thin", "mid", "mid2", "wide", "fat", "vin", "via", "svia"]
# ("svia": the 0.3/0.15 mm via, the rules' minimum and the BGA's, for the signals' own vias where the router lays them:
#  the routing agent, 2026-11-25, routing.Router.via_kind)
# (Layout agent 7's pair-router helper, 2026-11-26, from the pod) "pair": gen/pairs.py's coupled centreline, wide enough
# for both legs of the widest pair (In2's 0.22 mm legs 0.151 mm apart: 0.1855 + 0.11 + 0.0145 for a mitred corner);
# never a track's own class (width_class).  Only with DRONECHIRP_PAIR_ROUTER=pairs: every obstacle is stamped once more
import os as _os
if _os.environ.get("DRONECHIRP_PAIR_ROUTER", "") == "pairs":
    CLASSES["pair"] = 0.31
    CLS.append("pair")
VIA_SPACING = _os.environ.get("DRONECHIRP_VIA_SPACING", "1") == "1"   # (layout agent 8: route()'s last-via rule)
VIA_DRILL = {"via": 0.25, "svia": SVIA_[1]}       # the via classes' drills (routing.VIA, SMALL_VIA)
REGION = 40000                                 # a walled-in search smaller than this keeps its cells (rip-up)
VIA_COST = 40.0                                # about 4 mm of track
TURN_COST = 2.0
HUG = 0.3                                      # a step along a pair's first leg, at the pair's pitch (route(hug=...); the
                                               # pod's pair router, ported by the pair-skew helper 2026-11-26)
# per layer, the cost multiplier of (horizontal, vertical) steps: F.Cu free,
# In2 and B.Cu nudged toward one direction each so they cross cleanly
DIR_PENALTY = dict(_ST.DIR_PENALTY)            # In3 / In5 across In2, as B.Cu; In4 (8 layers) free


def width_class(w):
    hw = w / 2.0
    for c in ("fine", "thin", "mid", "mid2", "wide", "fat", "vin"):
        if hw <= CLASSES[c] + 1e-6:
            return c
    raise ValueError("no width class for a %.2f mm track" % w)


class Grid:
    def __init__(self, w, h, edge_clear=0.3, x0=0.0, y0=0.0):
        """A w x h mm grid whose cell (0, 0) is board point (x0, y0).  DroneChirp-ECP5: the board's frame is the pod's,
        and the digital region stands above its y = 0 (gen/outline.DIG_Y0, -80): every board coordinate goes through
        cell() and pos(), never a bare division by the pitch."""
        self.w, self.h = w, h
        self.x0, self.y0 = x0, y0
        self.nx, self.ny = int(round(w / PITCH)) + 1, int(round(h / PITCH)) + 1
        self.n = self.nx * self.ny
        self.g = {(L, c): array("H", bytes(2 * self.n)) for L in range(NL) for c in CLS}
        self.keep = {L: bytearray(self.n) for L in range(NL)}    # 1 = no track of any net
        self.novia = bytearray(self.n)
        # DroneChirp-ECP5: the pours, as an owner per cell and layer (a net's number, 0 none) rather than obstacle counts
        # in every class grid: the In3 +3V3 pour is some 600,000 cells, and every lift() and drop() of its net (each
        # join, each fan-out pad) added and took them all, seven classes over.  A search may not enter another net's
        # pour (its fill would back off round the track); its edge band is the fill's own to keep clear of.
        self.zone = {L: array("H", bytes(2 * self.n)) for L in range(NL)}
        # the board edge: copper keeps edge_clear from it (the edge bands only: a loop over every cell of the 80 x 236 mm
        # board, for each layer and class, took a minute)
        nx, ny = self.nx, self.ny
        for c in CLS:
            m = min(int(math.ceil((edge_clear + CLASSES[c]) / PITCH)), nx // 2, ny // 2)
            band = [j * nx + i for j in range(ny) for i in (list(range(m)) + list(range(nx - m, nx)))]
            band += [j * nx + i for j in list(range(m)) + list(range(ny - m, ny)) for i in range(m, nx - m)]
            for L in range(NL):
                a = self.g[(L, c)]
                for k in band:
                    a[k] += 1

    def cell(self, x, y):
        return (int(round((x - self.x0) / PITCH)), int(round((y - self.y0) / PITCH)))

    def k(self, x, y):
        i, j = self.cell(x, y)
        return j * self.nx + i

    def pos(self, k):
        return (self.x0 + (k % self.nx) * PITCH, self.y0 + (k // self.nx) * PITCH)

    def box(self, xa, ya, xb, yb):
        """The cell range (i0, j0, i1, j1) of a board rectangle, clamped to the grid (a search's bbox)."""
        i0, j0 = self.cell(min(xa, xb), min(ya, yb))
        i1, j1 = self.cell(max(xa, xb), max(ya, yb))
        return (max(0, i0), max(0, j0), min(self.nx - 1, i1), min(self.ny - 1, j1))

    # ---- obstacles --------------------------------------------------------
    def shape_cells(self, shape, r):
        """Cells within r of a shape: ("disc", x, y, rad) | ("rect", x, y, hw,
        hh, ang) | ("seg", x0, y0, x1, y1, hw)."""
        kind = shape[0]
        if kind == "disc":
            _, x, y, rad = shape
            return self._disc(x, y, rad + r)
        if kind == "seg":
            _, x0, y0, x1, y1, hw = shape
            L = math.hypot(x1 - x0, y1 - y0)
            n = max(1, int(L / (PITCH * 0.5)))
            out = set()
            for s in range(n + 1):
                t = s / float(n)
                out.update(self._disc(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, hw + r))
            return out
        _, x, y, hw, hh, ang = shape
        ca, sa = math.cos(math.radians(ang)), math.sin(math.radians(ang))
        rr = math.hypot(hw, hh) + r
        ci, cj = self.cell(x, y)
        n = int(math.ceil(rr / PITCH)) + 1
        out = []
        for di in range(-n, n + 1):
            i = ci + di
            if not (0 <= i < self.nx):
                continue
            for dj in range(-n, n + 1):
                j = cj + dj
                if not (0 <= j < self.ny):
                    continue
                dx, dy = self.x0 + i * PITCH - x, self.y0 + j * PITCH - y
                ux, uy = dx * ca + dy * sa, -dx * sa + dy * ca
                gx, gy = max(0.0, abs(ux) - hw), max(0.0, abs(uy) - hh)
                if gx * gx + gy * gy <= r * r + 1e-9:
                    out.append(j * self.nx + i)
        return out

    def _disc(self, x, y, r):
        ci, cj = self.cell(x, y)
        n = int(math.ceil(r / PITCH)) + 1
        out = []
        r2 = r * r + 1e-9
        for di in range(-n, n + 1):
            i = ci + di
            if not (0 <= i < self.nx):
                continue
            dx2 = (self.x0 + i * PITCH - x) ** 2
            for dj in range(-n, n + 1):
                j = cj + dj
                if 0 <= j < self.ny and dx2 + (self.y0 + j * PITCH - y) ** 2 <= r2:
                    out.append(j * self.nx + i)
        return out

    def obstacle(self, shape, layers, clear=CLEAR):
        """{(L, cls): cells} that `shape` on `layers` blocks for each class."""
        out = {}
        for c in CLS:
            cells = self.shape_cells(shape, clear + CLASSES[c])
            for L in layers:
                out[(L, c)] = cells
        return out

    def add(self, cells):
        for key, ks in cells.items():
            a = self.g[key]
            for k in ks:
                a[k] += 1

    def sub(self, cells):
        for key, ks in cells.items():
            a = self.g[key]
            for k in ks:
                if a[k] > 0:
                    a[k] -= 1

    def keepout(self, x0, y0, x1, y1, layers, via=True):
        i0, j0 = self.cell(min(x0, x1), min(y0, y1))
        i1, j1 = self.cell(max(x0, x1), max(y0, y1))
        for j in range(max(0, j0), min(self.ny - 1, j1) + 1):
            for i in range(max(0, i0), min(self.nx - 1, i1) + 1):
                k = j * self.nx + i
                for L in layers:
                    self.keep[L][k] = 1
                if via:
                    self.novia[k] = 1

    # ---- the search -------------------------------------------------------
    def route(self, starts, goals, cls, layers=None, allow_via=True, max_pop=600000, bbox=None,
              via_cost=VIA_COST, layer_cost=None, own=0, via_cls="via", hug=None, corridor=None, hmap=None,
              via_extra=None, soft=None):
        """starts, goals: sets of (L, k).  Returns [(L, k), ...] or None.  own: the net's pour number (Grid.zone).
        layer_cost: {L: multiplier} on a layer's step costs (default 1).  hug: a set of states (L * n + k) where a step
        costs HUG of its usual (a pair's second leg along its first, routes.pair_hug).  via_extra: [[cost]] by (from
        layer, to layer), added to via_cost for that layer change (ECP5 layout agent 12's gates helper: a fast
        single-ended net's change of reference plane, routes.SE_VIA_EXTRA).  soft: (occ, hist, pf, vocc, vban) from
        gen/walled.py, or None (pod agent 24, 2026-12-18, E10: the pod's walled-set stage): the negotiated nets' copper,
        lifted out of the grid, costs a step (1 + hist[L][k]) * (1 + pf * occ[L][k]) times its usual, and a via
        (1 + hist) * (1 + pf * (its cell's via-class occupancy on every layer searched + vban)) times its usual
        (PathFinder, McMurchie and Ebeling 1995).  A search that
        fails leaves the cells it explored in last_region (for the rip-up) and why in
        last_why."""
        nx, n = self.nx, self.n
        if bbox is None:
            i0, j0, i1, j1 = 0, 0, nx - 1, self.ny - 1
        else:
            i0, j0, i1, j1 = bbox
        grid = [self.g[(L, cls)] for L in range(NL)]
        vg = [self.g[(L, via_cls)] for L in range(NL)]
        vg0, vg1, vg2, vg3 = vg[:4]                   # a via needs its cell free on every routing layer
        vg4 = vg[4] if NL > 4 else vg3                # (8 layers: In4's too)
        keep = self.keep
        zone = self.zone
        novia = self.novia
        use = list(layers) if layers is not None else list(range(NL))
        # a search's states are L * n + k in flat arrays kept between searches: a state's
        # cost is valid only where its stamp is this search's number, so nothing is cleared
        if getattr(self, "_best", None) is None:
            self._best = array("d", bytes(8 * NL * n))
            self._stamp = array("i", bytes(4 * NL * n))
            self._par = array("i", bytes(4 * NL * n))
            self._gen = 0
        if getattr(self, "_lastv", None) is None or len(self._lastv) != NL * n:
            self._lastv = array("i", bytes(4 * NL * n))
        self._gen += 1
        gen, best, stamp, par = self._gen, self._best, self._stamp, self._par
        # (layout agent 8, 2026-11-27) the cell of the last layer change on each state's best path: a path's next via
        # stands at least the hole-to-hole rule from it (0.25 mm between drills), or two vias of one path came out 0.2 mm
        # apart (a power hop F -> In2 -> B) or at one spot (two layer changes in one cell: duplicate vias, la7_c4 s3)
        lastv = self._lastv
        vd = VIA_DRILL.get(via_cls, 0.25)
        vneed2 = ((vd + 0.25 + 0.005) / PITCH) ** 2 if VIA_SPACING else -1.0
        goal = {L * n + k for (L, k) in goals}
        # the heuristic: the octile distance to the nearest of at most 24 representatives
        # of the goal (one a millimetre square), less what a representative may lie beyond
        # the goal's nearest cell, so it never overestimates by much
        reps = {}
        for (_, k) in goals:
            i, j = k % nx, k // nx
            reps.setdefault((i // 10, j // 10), (i, j))
        gpts = list(reps.values())
        if len(gpts) > 24:
            gpts = gpts[::max(1, len(gpts) // 24)]
        slack = 14 if len(reps) > 1 or len(goals) > 1 else 0

        def h(i, j):
            m = 1e18
            for gi, gj in gpts:
                a, b = abs(gi - i), abs(gj - j)
                v = (a + 0.414 * b) if a > b else (b + 0.414 * a)
                if v < m:
                    m = v
            m -= slack
            return m * 0.98 if m > 0 else 0.0

        # (Layout agent 11's long-nets helper) hmap: gen/coarse.map's cost-to-goal of the board's blocks as the estimate
        # (a long search: the octile distance knows no slot, no bridge and no via)
        hd = None
        if hmap is not None:
            hd, cs, nxc, npl, hfar, hwt = hmap.table, hmap.c, hmap.nxc, hmap.npl, hmap.far, hmap.w

            def h3(i, j, L):
                v = hd.get(L * npl + (j // cs) * nxc + i // cs)
                if v is None:
                    return hfar(i, j) * hwt
                if v.__class__ is float:
                    return v * hwt
                b = 1 << ((j % cs) * cs + i % cs)
                for m, val in v:
                    if m & b:
                        return val * hwt
                return hfar(i, j) * hwt
        pq = []
        push, pop = heapq.heappush, heapq.heappop
        for (L, k) in starts:
            st = L * n + k
            if st in goal:
                return [(L, k)]
            if L not in use:
                continue
            best[st], stamp[st], par[st] = 0.0, gen, -1
            lastv[st] = -1
            push(pq, ((h(k % nx, k // nx) if hd is None else h3(k % nx, k // nx, L)), 0.0, st, -1))
        NB = [(1, 0, 1.0, 0), (-1, 0, 1.0, 0), (0, 1, 1.0, 1), (0, -1, 1.0, 1),
              (1, 1, 1.414, 2), (1, -1, 1.414, 3), (-1, 1, 1.414, 3), (-1, -1, 1.414, 2)]
        NB = [(di, dj, c, nd, dj * nx + di) for di, dj, c, nd in NB]
        cost = {}
        for L in range(NL):
            ph, pv = DIR_PENALTY[L]
            lc = layer_cost.get(L, LC_DEFAULT[L]) if layer_cost else LC_DEFAULT[L]
            cost[L] = (ph * lc, pv * lc, (ph + pv) * lc / 2.0)
        pops, found = 0, -1
        if soft is not None:
            socc, shist, spf, svocc, svban = soft
        seen = self.last_region = []          # where a search that walls in went (rip-up)
        self.last_why = "?"
        while pq:
            f, gc, st, d = pop(pq)
            if best[st] < gc - 1e-9:
                continue
            pops += 1
            if pops < REGION:
                seen.append(st)
            if pops > max_pop:
                self.last_why = "search budget (%d steps)" % max_pop
                break
            if st in goal:
                found = st
                break
            L = st // n
            k = st - L * n
            i, j = k % nx, k // nx
            ph, pv, pd = cost[L]
            gl, kl, zl = grid[L], keep[L], zone[L]
            base = L * n
            for di, dj, c, nd, dk in NB:
                ii, jj = i + di, j + dj
                if ii < i0 or jj < j0 or ii > i1 or jj > j1:
                    continue
                kk = k + dk
                s2 = base + kk
                if corridor is not None and s2 not in corridor and s2 not in goal:
                    continue                          # (layout agent 7: a pair's second leg kept near its first)
                if kl[kk] or ((gl[kk] or (zl[kk] and zl[kk] != own)) and s2 not in goal):
                    continue                          # a keep-out never serves, not even as the goal's own cell
                if di and dj:
                    if gl[k + di] or gl[k + dj * nx] or kl[k + di] or kl[k + dj * nx]:
                        continue                      # a diagonal clips both corner cells (a rule area too)
                    cc = c * pd
                else:
                    cc = ph if di else pv
                if hug is not None and s2 in hug:
                    cc *= HUG
                if soft is not None:
                    o_, h_ = socc[L][kk], shist[L][kk]
                    if o_ or h_:
                        cc *= (1.0 + h_) * (1.0 + spf * o_)
                if d >= 0 and d != nd:
                    cc += TURN_COST
                ng = gc + cc
                if stamp[s2] != gen or ng < best[s2]:
                    best[s2], stamp[s2], par[s2] = ng, gen, st
                    lastv[s2] = lastv[st]
                    push(pq, (ng + (h(ii, jj) if hd is None else h3(ii, jj, L)), ng, s2, nd))
            lv = lastv[st]
            if lv >= 0 and vneed2 > 0 and ((lv % nx) - i) ** 2 + ((lv // nx) - j) ** 2 < vneed2:
                pass                                  # (layout agent 8) too near this path's last via
            elif allow_via and not novia[k] and not vg0[k] and not vg1[k] and not vg2[k] and not vg3[k] and not vg4[k]:
                hv = None
                for LL in use:
                    if LL == L:
                        continue
                    s2 = LL * n + k
                    if corridor is not None and s2 not in corridor and s2 not in goal:
                        continue
                    # (layout agent 3, 2026-11-26, the pod fix agent's fix, PARITY X4) the line goes on from the via on LL
                    # at this cell: the cell must be free for its class there too (only the via's own class was tested,
                    # and on the pod a 0.8 mm rail leaving a via came 0.09 mm from a 0.15 mm signal)
                    if (grid[LL][k] or keep[LL][k] or (zone[LL][k] and zone[LL][k] != own)) and s2 not in goal:
                        continue
                    ng = gc + via_cost if via_extra is None else gc + via_cost + via_extra[L][LL]
                    if soft is not None:
                        o_ = svban[k] + sum(svocc[L2][k] for L2 in use)
                        h_ = shist[LL][k]
                        if o_ or h_:
                            ng = gc + (via_cost if via_extra is None else via_cost + via_extra[L][LL]) * \
                                (1.0 + h_) * (1.0 + spf * o_)
                    if stamp[s2] != gen or ng < best[s2]:
                        best[s2], stamp[s2], par[s2] = ng, gen, st
                        lastv[s2] = k
                        if hd is not None:
                            push(pq, (ng + h3(i, j, LL), ng, s2, -1))
                            continue
                        if hv is None:
                            hv = h(i, j)
                        push(pq, (ng + hv, ng, s2, -1))
        self.last_pops = pops
        if found < 0:
            if pops <= max_pop:
                self.last_why = "walled in (%d steps)" % pops
            if pops >= REGION:
                self.last_region = []
            return None
        path, cur = [], found
        while cur >= 0:
            path.append((cur // n, cur % n))
            cur = par[cur]
        path.reverse()
        return path


def simplify(path, nx, x0=0.0, y0=0.0):
    """Runs of one direction on one layer become segments; a change of layer
    is a via.  Returns (segments [(L, x0, y0, x1, y1)], vias [(x, y)]); (x0, y0): the grid's origin (Grid.x0, y0)."""
    segs, vias = [], []
    if not path:
        return segs, vias
    pts = [(L, x0 + (k % nx) * PITCH, y0 + (k // nx) * PITCH) for L, k in path]
    i = 0
    while i < len(pts) - 1:
        L, x, y = pts[i]
        if pts[i + 1][0] != L:
            vias.append((x, y))
            i += 1
            continue
        dx, dy = round((pts[i + 1][1] - x) / PITCH), round((pts[i + 1][2] - y) / PITCH)
        j = i + 1
        while j + 1 < len(pts) and pts[j + 1][0] == L and \
                (round((pts[j + 1][1] - pts[j][1]) / PITCH), round((pts[j + 1][2] - pts[j][2]) / PITCH)) == (dx, dy):
            j += 1
        segs.append((L, x, y, pts[j][1], pts[j][2]))
        i = j
    return segs, vias


def covers(shape, x, y, m):
    """Does the shape's copper hold the whole disc of radius m at (x, y)?  A track of half width m ending there then
    adds no copper.  shape: as shape_cells takes; anything else (a pour, whose fill backs off from other nets) never."""
    kind = shape[0] if shape else None
    if kind == "disc":
        _, cx, cy, rad = shape
        return math.hypot(x - cx, y - cy) + m <= rad + 1e-6
    if kind == "seg":
        _, x0, y0, x1, y1, hw = shape
        ax, ay = x1 - x0, y1 - y0
        n = ax * ax + ay * ay
        t = 0.0 if n == 0 else max(0.0, min(1.0, ((x - x0) * ax + (y - y0) * ay) / n))
        return math.hypot(x - x0 - t * ax, y - y0 - t * ay) + m <= hw + 1e-6
    if kind == "rect":
        _, cx, cy, hw, hh, ang = shape
        ca, sa = math.cos(math.radians(ang)), math.sin(math.radians(ang))
        dx, dy = x - cx, y - cy
        ux, uy = dx * ca + dy * sa, -dx * sa + dy * ca
        return abs(ux) + m <= hw + 1e-6 and abs(uy) + m <= hh + 1e-6
    return False


def fit(grid, L, cells, shape, cls, tiny=False):
    """Of an item's cells on layer L, those a track of class `cls` may start or end on: clear of every other net's
    clearance for that class (the item's own net lifted out of the grid), or inside the item's own copper by the
    class's half width (covers).  The search enters any goal cell it is handed (route), so this is the only check
    there is on a track's last cell.  `tiny`: a pad too small for any cell to qualify keeps its cells."""
    g = grid.g[(L, cls)]
    hw = CLASSES[cls]
    out = []
    for k in cells:
        if not g[k] or tiny:
            out.append(k)
        elif shape is not None:
            x, y = grid.pos(k)
            if covers(shape, x, y, hw):
                out.append(k)
    return out


def _selftest():
    """The 2026-11-24 case: HEAT4_SET's 0.2 mm line ended on the end cell of its own 0.15 mm stub, 0.12 mm from
    SWDIO's via (the rules ask 0.15 mm).  A via of another net, a 0.15 mm stub of ours ending 0.3 mm east of it and
    0.35 mm below, and a 0.2 mm line routed to the stub from below.  Prints the clearance with every cell of the stub
    a goal (as before) and with fit's cells, and fails if fit's line comes nearer than 0.15 mm."""
    g = Grid(10.0, 10.0, edge_clear=0.0)
    via = ("disc", 5.22, 5.25, 0.225)
    g.add(g.obstacle(via, [0]))
    stub = ("seg", 6.29, 5.6, 5.53, 5.6, 0.075)
    cells = set(g.shape_cells(stub, 0.0))
    starts = {(0, g.k(5.5, 6.6))}

    def clearance(goal_cells):
        path = g.route(starts, {(0, k) for k in goal_cells}, "mid", layers=(0,), allow_via=False)
        segs, _ = simplify(path, g.nx)
        ex, ey = g.pos(path[-1][1])
        d = 1e9
        for _, x0, y0, x1, y1 in segs + [(0, ex, ey, ex, ey)]:
            ax, ay = x1 - x0, y1 - y0
            n = ax * ax + ay * ay
            t = 0.0 if n == 0 else max(0.0, min(1.0, ((5.22 - x0) * ax + (5.25 - y0) * ay) / n))
            d = min(d, math.hypot(5.22 - x0 - t * ax, 5.25 - y0 - t * ay) - 0.225 - CLASSES["mid"])
        return d

    old = clearance(cells)
    new = clearance(fit(g, 0, cells, stub, "mid"))
    print("router selftest: a 0.2 mm line to a 0.15 mm stub beside another net's via: %.3f mm with every stub cell a "
          "goal, %.3f mm with fit's (rules: 0.150)" % (old, new))
    if new < 0.15 - 1e-6:
        raise SystemExit("router selftest FAILED: a line ends %.3f mm from another net's via" % new)
    return old, new


if __name__ == "__main__":
    import sys
    if "--selftest" in sys.argv:
        _selftest()
