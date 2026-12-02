"""coarse.py - a map for the grid router's long searches (Layout agent 11's long-nets helper, 2026-12-01).

gen/router.Grid.route is A* on the 0.1 mm grid with the straight-line (octile) distance as its estimate.  That estimate
knows nothing of the board: not the slots (crossed only at a bridge, on F.Cu or In2), not that a run on the cheap
layer is cut by every track laid across it, not what the vias it needs will cost.  Over 100 mm or more the true cost
runs some hundreds of steps over the estimate, and A* then opens every cell whose detour costs less than that
difference: millions of states, more than any budget (PMCU_NRST, PMCU_SCL, PMCU_SDA, PPS_GPSDO, FPGA to the pMCU,
110-125 mm: "search budget (1500000 steps)" on every seed of la10_k2, and alone on the planned copper).

Here the grid is cut into blocks of C x C cells (0.5 mm at C = 5).  On each layer a block's cells a line of the
search's class may stand on fall into connected pieces; a piece is a node.  Two pieces join where their cells meet
across a block edge; two pieces of one block on different layers join where a cell of both takes a via.  That graph
has exactly the fine grid's connectivity (a fine path maps onto it; a node pair with no path in it has none on the
grid), at a twenty-fifth of the states, so a search over it is cheap: map() runs A* over it backwards from the goal and
returns each node's cost to the goal.  Grid.route(hmap=) then uses that cost as its estimate, and walks the fine grid
along the map's best channel with few cells opened beside it; a join the map shows to be shut is reported walled in at
once, without the fine search.

The soft search of gen/negotiate.py takes a map too (soft=, softv=: the rippable copper passable at its price).

Knobs (read by gen/routing.py and gen/negotiate.py): DRONECHIRP_LONG_MAP (mm; a join whose pieces lie further apart
than this is searched with the map; 0 = never), DRONECHIRP_MAP_RESCUE (1: a search out of its budget is tried again
with the map), DRONECHIRP_MAP_C (5, the block's side in cells), DRONECHIRP_MAP_W (1.0, the estimate's weight),
DRONECHIRP_MAP_NODES (600000, the map's own budget).
"""
import heapq, os
from array import array
import router as RR

C = int(os.environ.get("DRONECHIRP_MAP_C", "5"))
W = float(os.environ.get("DRONECHIRP_MAP_W", "1.0"))
LONG_MM = float(os.environ.get("DRONECHIRP_LONG_MAP", "0"))
RESCUE = os.environ.get("DRONECHIRP_MAP_RESCUE", "0") == "1"
MAX_NODES = int(os.environ.get("DRONECHIRP_MAP_NODES", "600000"))
VERBOSE = os.environ.get("DRONECHIRP_MAP_VERBOSE", "0") == "1"
NL = RR.NL
SHIFT = 4                                         # a block-layer's pieces: at most 16 (the rest merged into the last)


class HMap:
    """What map() returns.  table: {block-layer key: cost | [(mask, cost), ...]} for the nodes it settled; far(i, j):
    a lower bound for a cell of a node it did not reach; shut: True if no start node can reach the goal at all."""
    __slots__ = ("table", "c", "nxc", "npl", "w", "f_end", "spts", "smin", "shut", "nodes", "cost", "secs")

    def far(self, i, j):
        m = 1e18
        for si, sj in self.spts:
            a, b = abs(si - i), abs(sj - j)
            v = (a + 0.414 * b) if a > b else (b + 0.414 * a)
            if v < m:
                m = v
        v = self.f_end - m * self.smin
        return v if v > 0.0 else 0.0


def _consts(c):
    full = (1 << (c * c)) - 1
    col0 = 0
    for r in range(c):
        col0 |= 1 << (r * c)
    not0 = full & ~col0                           # after a shift left by one: nothing lands in column 0
    notl = full & ~(col0 << (c - 1))              # after a shift right by one: nothing lands in the last column
    row = (1 << c) - 1
    return full, not0, notl, row, col0


def _split(mask, c, full, not0, notl):
    """The 4-connected pieces of a block's cell mask."""
    out = []
    while mask:
        comp = mask & -mask
        while True:
            g = (comp | ((comp << 1) & not0) | ((comp >> 1) & notl) | (comp << c) | (comp >> c)) & mask
            if g == comp:
                break
            comp = g
        out.append(comp)
        mask &= ~comp
    return out


def _col(comp, c, q):
    v = 0
    for r in range(c):
        if (comp >> (r * c + q)) & 1:
            v |= 1 << r
    return v


def reps(cells, nx, most=48):
    """Up to `most` representative (i, j) of a set of (L, k): one a millimetre square."""
    r = {}
    for (_, k) in cells:
        i, j = k % nx, k // nx
        r.setdefault((i // 10, j // 10), (i, j))
    pts = list(r.values())
    if len(pts) > most:
        pts = pts[::max(1, len(pts) // most)]
    return pts


def apart(starts, goals, nx):
    """How far apart two cell sets lie, mm (octile, between representatives)."""
    a, b = reps(starts, nx, 16), reps(goals, nx, 200)
    m = 1e18
    for si, sj in a:
        for gi, gj in b:
            dx, dy = abs(si - gi), abs(sj - gj)
            v = (dx + 0.414 * dy) if dx > dy else (dy + 0.414 * dx)
            if v < m:
                m = v
    return m * RR.PITCH


def map(G, starts, goals, cls, layers=None, layer_cost=None, via_cost=RR.VIA_COST, own=0, via_cls="via",
        soft=None, softv=None, pres=0.0, entry=0.0, c=None, w=None, max_nodes=None, margin=None, allow_via=True):
    """The cost to the goal of every node near the best channel from `starts` to `goals` (sets of (L, k)), for a line
    of class `cls`, as Grid.route would cost it (layer costs, the layers' directions, vias; turns are left out).
    soft, softv: negotiate.Soft's counts for `cls` and `via_cls`: a cell blocked by rippable copper alone is passable
    at `pres` a cell, and `entry` x `pres` on entering it.  Returns an HMap."""
    import time
    t0 = time.time()
    c = c or C
    nx, ny, n = G.nx, G.ny, G.n
    nxc, nyc = (nx + c - 1) // c, (ny + c - 1) // c
    npl = nxc * nyc
    full, not0, notl, rowm, col0 = _consts(c)
    use = list(layers) if layers is not None else list(range(NL))
    grid = [G.g[(L, cls)] for L in range(NL)]
    vg = [G.g[(L, via_cls)] for L in range(NL)]
    keep, zone, novia = G.keep, G.zone, G.novia
    cost = {}
    smin = 1e9
    for L in use:
        ph, pv = RR.DIR_PENALTY[L]
        lc = layer_cost.get(L, RR.LC_DEFAULT[L]) if layer_cost else RR.LC_DEFAULT[L]
        cost[L] = (ph * lc * c, pv * lc * c, (ph + pv) * lc / 2.0 * 1.414 * c)
        smin = min(smin, ph * lc, pv * lc)
    # the start and goal cells: passable whatever stands on them (Grid.route enters any goal cell but a keep-out)
    extra = {}
    for cells in (starts, goals):
        for (L, k) in cells:
            if L not in cost or keep[L][k]:
                continue
            i, j = k % nx, k // nx
            key = L * npl + (j // c) * nxc + i // c
            extra[key] = extra.get(key, 0) | (1 << ((j % c) * c + i % c))
    zero_h = {q: array("H", bytes(2 * q)) for q in range(1, c + 1)}
    zero_b = {q: bytes(q) for q in range(1, c + 1)}
    info = {}                                     # block-layer key -> [(mask, soft fraction, n, s, w, e), ...]
    vmask = {}                                    # block -> the cells that take a via

    def pieces(key):
        v = info.get(key)
        if v is not None:
            return v
        L, b = divmod(key, npl)
        J, I = divmod(b, nxc)
        gl, kl, zl = grid[L], keep[L], zone[L]
        sl = soft[L] if soft is not None else None
        i0 = I * c
        wd = min(nx, i0 + c) - i0
        zh, zb = zero_h[wd], zero_b[wd]
        m = sm = 0
        for r in range(c):
            j = J * c + r
            if j >= ny:
                break
            a = j * nx + i0
            gs = gl[a:a + wd]
            ks = kl[a:a + wd]
            zs = zl[a:a + wd]
            if gs == zh and zs == zh and ks == zb:
                m |= ((1 << wd) - 1) << (r * c)
                continue
            if sl is None and gs.count(0) == 0:
                continue
            for q in range(wd):
                if ks[q]:
                    continue
                z = zs[q]
                if z and z != own:
                    continue
                g = gs[q]
                if not g:
                    m |= 1 << (r * c + q)
                elif sl is not None and g == sl[a + q]:
                    bit = 1 << (r * c + q)
                    m |= bit
                    sm |= bit
        m |= extra.get(key, 0)
        if not m:
            v = info[key] = ()
            return v
        if m == full:
            v = info[key] = ((m, bin(sm).count("1") / float(c * c), rowm, rowm, rowm, rowm),)
            return v
        out = []
        for comp in _split(m, c, full, not0, notl):
            out.append((comp, (bin(comp & sm).count("1") / float(bin(comp).count("1"))) if sm else 0.0, comp & rowm,
                        (comp >> (c * (c - 1))) & rowm,
                        _col(comp, c, 0), _col(comp, c, c - 1)))
        if len(out) > (1 << SHIFT):
            out = out[:(1 << SHIFT)]
        v = info[key] = tuple(out)
        return v

    def vias(b):
        v = vmask.get(b)
        if v is not None:
            return v
        J, I = divmod(b, nxc)
        i0 = I * c
        wd = min(nx, i0 + c) - i0
        m = 0
        for r in range(c):
            j = J * c + r
            if j >= ny:
                break
            a = j * nx + i0
            for q in range(wd):
                k = a + q
                if novia[k]:
                    continue
                ok = True
                for LL in range(NL):
                    x = vg[LL][k]
                    if x and (softv is None or x != softv[LL][k]):
                        ok = False
                        break
                if ok:
                    m |= 1 << (r * c + q)
        vmask[b] = m
        return m

    def node_of(L, k):
        i, j = k % nx, k // nx
        key = L * npl + (j // c) * nxc + i // c
        bit = 1 << ((j % c) * c + i % c)
        for x, p in enumerate(pieces(key)):
            if p[0] & bit:
                return (key << SHIFT) | x
        return None
    snodes = set()
    for (L, k) in starts:
        if L in cost:
            nd = node_of(L, k)
            if nd is not None:
                snodes.add(nd)
    spts = reps(starts, nx)
    sblk = [(i // c, j // c) for i, j in spts]
    hc = smin * c

    def hs(I, J):
        m = 1e18
        for si, sj in sblk:
            a, b = abs(si - I), abs(sj - J)
            v = (a + 0.414 * b) if a > b else (b + 0.414 * a)
            if v < m:
                m = v
        m -= 1.5
        return m * hc if m > 0 else 0.0
    best = {}
    pq = []
    push, pop = heapq.heappush, heapq.heappop
    for (L, k) in goals:
        if L in cost:
            nd = node_of(L, k)
            if nd is not None and nd not in best:
                best[nd] = 0.0
                b = (nd >> SHIFT) % npl
                push(pq, (hs(b % nxc, b // nxc), 0.0, nd))
    out = HMap()
    out.c, out.nxc, out.npl, out.w = c, nxc, npl, (w if w is not None else W)
    out.spts, out.smin = spts, smin
    done = {}
    max_nodes = max_nodes or MAX_NODES
    c0 = None
    f_stop = 1e18
    f_last = 0.0
    left = set(snodes)
    pe = pres * c
    while pq:
        f, g, nd = pop(pq)
        if nd in done:
            continue
        if f > f_stop or len(done) >= max_nodes:
            f_last = f
            break
        done[nd] = g
        f_last = f
        if nd in left:
            left.discard(nd)
            if c0 is None:
                c0 = g
                # the channel's width: every node whose way through costs this much more than the best start's
                f_stop = f + (margin if margin is not None else 0.12 * g + 2.5 * via_cost)
        key, x = nd >> SHIFT, nd & ((1 << SHIFT) - 1)
        L, b = divmod(key, npl)
        J, I = divmod(b, nxc)
        me = info[key][x]
        mm, msoft, mn, ms, mw, me_ = me
        ch, cv, cd = cost[L]
        # the four blocks beside this one: pieces that share an edge cell pair
        side = []
        for dI, dJ, mine, theirs, stepc in ((1, 0, me_, 4, ch), (-1, 0, mw, 5, ch), (0, 1, ms, 2, cv), (0, -1, mn, 3, cv)):
            if not mine:
                side.append(())
                continue
            II, JJ = I + dI, J + dJ
            if II < 0 or JJ < 0 or II >= nxc or JJ >= nyc:
                side.append(())
                continue
            k2 = L * npl + JJ * nxc + II
            adj = []
            for y, p in enumerate(pieces(k2)):
                if p[theirs] & mine:
                    adj.append((k2, y, p))
                    n2 = (k2 << SHIFT) | y
                    if n2 in done:
                        continue
                    ng = g + stepc
                    if p[1]:
                        ng += pe * p[1] + (0.0 if msoft else entry * pres)
                    if ng < best.get(n2, 1e18):
                        best[n2] = ng
                        push(pq, (ng + hs(II, JJ), ng, n2))
            side.append(adj)
        # the diagonal blocks, through a piece of a side block that touches both
        for (sa, sb, dI, dJ) in ((0, 2, 1, 1), (0, 3, 1, -1), (1, 2, -1, 1), (1, 3, -1, -1)):
            II, JJ = I + dI, J + dJ
            if II < 0 or JJ < 0 or II >= nxc or JJ >= nyc:
                continue
            k2 = L * npl + JJ * nxc + II
            seen = None
            for via_side, horiz in ((side[sa], True), (side[sb], False)):
                for (_, _, p) in via_side:
                    # from a piece east/west of this block on to the block above/below it (or the other way round)
                    if horiz:
                        edge = p[3] if dJ > 0 else p[2]
                        theirs = 2 if dJ > 0 else 3
                    else:
                        edge = p[5] if dI > 0 else p[4]
                        theirs = 4 if dI > 0 else 5
                    if not edge:
                        continue
                    for y, p2 in enumerate(pieces(k2)):
                        if p2[theirs] & edge:
                            if seen is None:
                                seen = set()
                            if y in seen:
                                continue
                            seen.add(y)
                            n2 = (k2 << SHIFT) | y
                            if n2 in done:
                                continue
                            ng = g + cd
                            if p2[1]:
                                ng += pe * p2[1] + (0.0 if msoft else entry * pres)
                            if ng < best.get(n2, 1e18):
                                best[n2] = ng
                                push(pq, (ng + hs(II, JJ), ng, n2))
        # a via: a cell of this piece that takes one and is a cell of a piece on the other layer
        vm = (vias(b) & mm) if allow_via else 0
        if vm:
            hv = None
            for LL in use:
                if LL == L:
                    continue
                k2 = LL * npl + b
                for y, p in enumerate(pieces(k2)):
                    if p[0] & vm:
                        n2 = (k2 << SHIFT) | y
                        if n2 in done:
                            continue
                        ng = g + via_cost
                        if ng < best.get(n2, 1e18):
                            best[n2] = ng
                            if hv is None:
                                hv = hs(I, J)
                            push(pq, (ng + hv, ng, n2))
    out.shut = c0 is None and not pq and len(done) < max_nodes
    out.f_end = f_last
    out.cost = c0
    out.nodes = len(done)
    table = {}
    for nd, g in done.items():
        key, x = nd >> SHIFT, nd & ((1 << SHIFT) - 1)
        ps = info[key]
        if len(ps) == 1:
            table[key] = g
        else:
            t = table.get(key)
            if t is None:
                t = table[key] = []
            t.append((ps[x][0], g))
    out.table = table
    out.secs = time.time() - t0
    return out
