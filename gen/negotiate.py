"""Negotiated rip-up and reroute (layout agent 7, 2026-11-26), in the PathFinder style, after gen/routes.autoroute's
first pass.

The first pass is a sequential router on hard obstacles: a net routed late is walled in by the copper of nets routed
before it, and routes.repair can only rip the nets bounding the pocket its search was shut in (0-2 nets re-laid a
run).  Here a net still in pieces searches again with the router's own copper of the other rippable nets made
passable at a price (soft_route): the price of a cell is the round's present-congestion factor times one plus its
history, plus an entry charge where the path first enters another net's copper.  The nets whose copper the path
crosses (its victims) are ripped, the net is laid along that path, and the victims are routed again on hard
obstacles with their first-pass specs (routes.route_power); a victim that cannot be re-laid is in pieces for the next
round, where it negotiates in turn.  Every crossing adds to the history of its cells, and the present factor grows each
round, so the nets that keep fighting over a place are pushed round it.  It ends when no rippable net is in pieces, or
at NEG_ROUNDS rounds or NEG_S seconds; the best round seen (fewest nets in pieces) is put back at the end.

Not rippable, and never routed through: the planned copper (no item the router laid), the pours, the RF nets (kind
"rf"), the pairs routed as pairs (both legs of a spec with hug_of), FAST_F's nets and the nets with pours
(their pieces join through the fill).  Those keep their copper and their specs.  The rippable nets keep theirs too:
widths, layers, layer costs and budgets are their first-pass spec's.

Knobs (environment): DRONECHIRP_NEG_ROUNDS (30), DRONECHIRP_NEG_S (14400; the rounds also stop after
DRONECHIRP_NEG_FLAT (2) in a row gaining fewer than DRONECHIRP_NEG_MIN_GAIN (1) nets), DRONECHIRP_NEG_P0 (3.0, the first round's
price a cell), DRONECHIRP_NEG_GROW (1.6 a round), DRONECHIRP_NEG_HIST (1.0, history weight), DRONECHIRP_NEG_ENTRY (12,
cells' worth of price charged on entering another net's copper), DRONECHIRP_NEG_MAXV (8 victims a join at most),
DRONECHIRP_NEG_POP (400000 steps a soft search), DRONECHIRP_NEG_VPOP (300000 a victim's re-lay),
DRONECHIRP_NEG_PARTIAL (0: rip the whole victim; 1: only its items the path crosses), DRONECHIRP_NEG_RELAY (power:
routes.route_power at the spec's budgets; bounded: route_net at NEG_VPOP), DRONECHIRP_NEG_VERBOSE (1: a line a net).  A net whose soft search
is walled in by hard copper alone is not tried again.
"""
import heapq, math, os, time
from array import array

import router as RR
import coarse as CM                    # (Layout agent 11's long-nets helper) the long searches' map
import board_info as BI                # (layout agent 8: NEG_SAVE's rebuild path)

NL = RR.NL


def knobs():
    e = os.environ.get
    return dict(rounds=int(e("DRONECHIRP_NEG_ROUNDS", "30")), budget=float(e("DRONECHIRP_NEG_S", "14400")),
                min_gain=int(e("DRONECHIRP_NEG_MIN_GAIN", "1")), flat=int(e("DRONECHIRP_NEG_FLAT", "2")),
                p0=float(e("DRONECHIRP_NEG_P0", "3.0")), grow=float(e("DRONECHIRP_NEG_GROW", "1.6")),
                hw=float(e("DRONECHIRP_NEG_HIST", "1.0")), entry=float(e("DRONECHIRP_NEG_ENTRY", "12")),
                maxv=int(e("DRONECHIRP_NEG_MAXV", "8")), pop=int(e("DRONECHIRP_NEG_POP", "400000")),
                vpop=int(e("DRONECHIRP_NEG_VPOP", "300000")),
                partial=e("DRONECHIRP_NEG_PARTIAL", "0") == "1",
                relay=e("DRONECHIRP_NEG_RELAY", "power"),
                skip_budget=e("DRONECHIRP_NEG_SKIP_BUDGET", "1") == "1",
                locals=e("DRONECHIRP_NEG_LOCALS", "1") == "1",
                verbose=e("DRONECHIRP_NEG_VERBOSE", "1") == "1")


# ---- the soft search -------------------------------------------------------------------------------------------
def soft_route(G, starts, goals, cls, soft, softv, hist, pres, entry, hw, layers=None, allow_via=True, max_pop=600000,
               bbox=None, via_cost=RR.VIA_COST, layer_cost=None, own=0, via_cls="via", hmap=None, via_extra=None):
    """router.Grid.route with the rippable copper passable: soft[L] / softv[L] count, per cell, the obstacle stamps of
    rippable items in class `cls` / `via_cls` on layer L.  A cell whose whole count is soft costs pres * (1 + hw *
    hist[state]) more to enter, and entry more again where the step comes from a cell clear of other copper.  Keep-outs,
    pours and every other obstacle stay hard; the via ban (novia) stays hard.  via_extra: as router.Grid.route's (a
    fast single-ended net's change of reference plane, routes.SE_VIA_EXTRA).  Returns the path or None."""
    nx, n = G.nx, G.n
    if bbox is None:
        i0, j0, i1, j1 = 0, 0, nx - 1, G.ny - 1
    else:
        i0, j0, i1, j1 = bbox
    grid = [G.g[(L, cls)] for L in range(NL)]
    vg = [G.g[(L, via_cls)] for L in range(NL)]
    keep, zone, novia = G.keep, G.zone, G.novia
    use = list(layers) if layers is not None else list(range(NL))
    if getattr(G, "_best", None) is None:
        G._best = array("d", bytes(8 * NL * n))
        G._stamp = array("i", bytes(4 * NL * n))
        G._par = array("i", bytes(4 * NL * n))
        G._gen = 0
    G._gen += 1
    gen, best, stamp, par = G._gen, G._best, G._stamp, G._par
    goal = {L * n + k for (L, k) in goals}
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

    # (Layout agent 11's long-nets helper) hmap: gen/coarse.map's cost-to-goal as the estimate (router.Grid.route's)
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
        push(pq, ((h(k % nx, k // nx) if hd is None else h3(k % nx, k // nx, L)), 0.0, st, -1))
    NB = [(1, 0, 1.0, 0), (-1, 0, 1.0, 0), (0, 1, 1.0, 1), (0, -1, 1.0, 1),
          (1, 1, 1.414, 2), (1, -1, 1.414, 3), (-1, 1, 1.414, 3), (-1, -1, 1.414, 2)]
    NB = [(di, dj, c, nd, dj * nx + di) for di, dj, c, nd in NB]
    cost = {}
    for L in range(NL):
        ph, pv = RR.DIR_PENALTY[L]
        lc = layer_cost.get(L, RR.LC_DEFAULT[L]) if layer_cost else RR.LC_DEFAULT[L]
        cost[L] = (ph * lc, pv * lc, (ph + pv) * lc / 2.0)
    pops, found = 0, -1
    G.last_why = "?"
    while pq:
        f, gc, st, d = pop(pq)
        if best[st] < gc - 1e-9:
            continue
        pops += 1
        if pops > max_pop:
            G.last_why = "search budget (%d steps)" % max_pop
            break
        if st in goal:
            found = st
            break
        L = st // n
        k = st - L * n
        i, j = k % nx, k // nx
        ph, pv, pd = cost[L]
        gl, kl, zl, sl = grid[L], keep[L], zone[L], soft[L]
        here_soft = gl[k] > 0
        base = L * n
        for di, dj, c, nd, dk in NB:
            ii, jj = i + di, j + dj
            if ii < i0 or jj < j0 or ii > i1 or jj > j1:
                continue
            kk = k + dk
            s2 = base + kk
            if kl[kk]:
                continue
            pen = 0.0
            gk = gl[kk]
            if (gk or (zl[kk] and zl[kk] != own)) and s2 not in goal:
                if gk != sl[kk] or (zl[kk] and zl[kk] != own):
                    continue
                pen = pres * (1.0 + hw * hist[s2]) + (0.0 if here_soft else entry * pres)
            if di and dj:
                ka, kb = k + di, k + dj * nx
                if kl[ka] or kl[kb]:
                    continue
                ga, gb = gl[ka], gl[kb]
                if (ga and ga != sl[ka]) or (gb and gb != sl[kb]):
                    continue
                if (ga or gb) and not pen:
                    pen = pres
                cc = c * pd
            else:
                cc = ph if di else pv
            if d >= 0 and d != nd:
                cc += RR.TURN_COST
            ng = gc + cc + pen
            if stamp[s2] != gen or ng < best[s2]:
                best[s2], stamp[s2], par[s2] = ng, gen, st
                push(pq, (ng + (h(ii, jj) if hd is None else h3(ii, jj, L)), ng, s2, nd))
        if allow_via and not novia[k]:
            vsoft = False
            ok = True
            for LL in range(NL):
                a = vg[LL][k]
                if a:
                    if a != softv[LL][k]:
                        ok = False
                        break
                    vsoft = True
            if not ok:
                continue
            vpen = (4.0 * pres * (1.0 + hw * hist[L * n + k]) + (0.0 if here_soft else entry * pres)) if vsoft else 0.0
            hv = None
            for LL in use:
                if LL == L:
                    continue
                s2 = LL * n + k
                pen = vpen
                if (grid[LL][k] or keep[LL][k] or (zone[LL][k] and zone[LL][k] != own)) and s2 not in goal:
                    if keep[LL][k] or (zone[LL][k] and zone[LL][k] != own) or grid[LL][k] != soft[LL][k]:
                        continue
                    pen += pres * (1.0 + hw * hist[s2])
                ng = gc + via_cost + pen if via_extra is None else gc + via_cost + pen + via_extra[L][LL]
                if stamp[s2] != gen or ng < best[s2]:
                    best[s2], stamp[s2], par[s2] = ng, gen, st
                    if hd is not None:
                        push(pq, (ng + h3(i, j, LL), ng, s2, -1))
                        continue
                    if hv is None:
                        hv = h(i, j)
                    push(pq, (ng + hv, ng, s2, -1))
    G.last_pops = pops
    if found < 0:
        if pops <= max_pop:
            G.last_why = "walled in (%d steps)" % pops
        return None
    path, cur = [], found
    while cur >= 0:
        path.append((cur // n, cur % n))
        cur = par[cur]
    path.reverse()
    return path


# ---- the rippable copper's counts ----------------------------------------------------------------------------------
class Soft:
    """Per class, per layer, how many obstacle stamps of rippable routed items cover each cell (the part of the grid's
    count that a soft search may pass).  Kept in step with the router by sync() (new items) and unrip() (before a rip)."""

    def __init__(self, R, rippable):
        self.R = R
        self.ok = rippable
        self.arr = {}
        self.counted = set()
        self.n_seen = 0
        self.sync()

    def _items(self):
        for i, it in enumerate(self.R.items):
            if i in self.counted:
                yield i, it

    def get(self, cls):
        if cls not in self.arr:
            n = self.R.g.n
            a = [array("H", bytes(2 * n)) for _ in range(NL)]
            for i in self.counted:
                st = self.R.items[i].stamp
                for L in range(NL):
                    ks = st.get((L, cls))
                    if ks:
                        al = a[L]
                        for k in ks:
                            al[k] += 1
            self.arr[cls] = a
        return self.arr[cls]

    def _apply(self, i, sign):
        st = self.R.items[i].stamp
        for cls, a in self.arr.items():
            for L in range(NL):
                ks = st.get((L, cls))
                if ks:
                    al = a[L]
                    if sign > 0:
                        for k in ks:
                            al[k] += 1
                    else:
                        for k in ks:
                            if al[k]:
                                al[k] -= 1

    def sync(self):
        items = self.R.items
        for i in range(self.n_seen, len(items)):
            it = items[i]
            if it.routed and it.stamp and it.what in ("track", "via") and it.net in self.ok:
                self.counted.add(i)
                self._apply(i, +1)
        self.n_seen = len(items)

    def unrip(self, net):
        """Before R.rip(net) or a lift for its own search: take its counted items out (returns them, for relift)."""
        out = []
        for i in self.R.by_net.get(net, []):
            if i in self.counted:
                self._apply(i, -1)
                self.counted.discard(i)
                out.append(i)
        return out

    def relift(self, ids):
        for i in ids:
            if self.R.items[i].stamp:
                self.counted.add(i)
                self._apply(i, +1)


# ---- one net's negotiated route --------------------------------------------------------------------------------------
def _conflicts(R, path, soft, softv):
    """The path's cells that only rippable copper blocks: {(L, k)} on the line's class grid, and the via cells."""
    g = R.g
    nx = g.nx
    track, via = set(), set()
    prev = None
    for (L, k) in path:
        if soft[L][k]:
            track.add((L, k))
        if prev is not None:
            pL, pk = prev
            if pL != L:
                for LL in range(NL):
                    if softv[LL][k]:
                        via.add((LL, k))
            else:
                d = k - pk
                if d not in (1, -1, nx, -nx):          # a diagonal: its two corner cells
                    di = (k % nx) - (pk % nx)
                    for kk in (pk + di, k - di):
                        if soft[L][kk]:
                            track.add((L, kk))
        prev = (L, k)
    return track, via


def _victims(R, S, net, track, via, cls, vcls):
    """{net: [its items]}: the rippable nets (not `net`) whose routed items' stamps cover the conflict cells."""
    if not track and not via:
        return {}
    byL, vbyL = {}, {}
    for L, k in track:
        byL.setdefault(L, set()).add(k)
    for L, k in via:
        vbyL.setdefault(L, set()).add(k)
    xs, ys = [], []
    for L, k in list(track) + list(via):
        x, y = R.g.pos(k)
        xs.append(x); ys.append(y)
    m = 2.5
    x0, y0, x1, y1 = min(xs) - m, min(ys) - m, max(xs) + m, max(ys) + m
    out = {}
    for i in list(S.counted):
        it = R.items[i]
        if it.net == net:
            continue
        b = R._bbox(it)
        if b is not None and (b[2] < x0 or b[0] > x1 or b[3] < y0 or b[1] > y1):
            continue
        st = it.stamp
        hit = False
        for L, ks in byL.items():
            c = st.get((L, cls))
            if c and not ks.isdisjoint(c):
                hit = True
                break
        if not hit:
            for L, ks in vbyL.items():
                c = st.get((L, vcls))
                if c and not ks.isdisjoint(c):
                    hit = True
                    break
        if hit:
            out.setdefault(it.net, []).append(i)
    return out


def _near_nets(R, S, net, ids, m=0.45):
    """The rippable nets whose routed copper comes within about m of these items' copper (bounding boxes)."""
    boxes = [b for b in (R._bbox(R.items[i]) for i in ids) if b is not None]
    out = set()
    if not boxes:
        return out
    for i in list(S.counted):
        it = R.items[i]
        if it.net == net or it.net in out:
            continue
        b = R._bbox(it)
        if b is None:
            continue
        for a in boxes:
            if not (b[2] < a[0] - m or b[0] > a[2] + m or b[3] < a[1] - m or b[1] > a[3] + m):
                out.add(it.net)
                break
    return out


def neg_route_net(R, S, net, width, P, hist, layers=RR._ST.ALL, layer_cost=None, via_cost=RR.VIA_COST,
                  max_pop=600000, allow_via=True, bbox_margin=None, **_):
    """routing.Router.route_net with the soft search: join the net's pieces, smallest first; each join's victims are
    ripped at once (S.unrip, R.rip) and the join laid.  Returns (whole?, victims ripped)."""
    cls = R.cls_for(net, width)
    vcls = R.via_kind.get(net, "via")
    soft, softv = S.get(cls), S.get(vcls)
    ripped = set()
    stuck = set()
    tries = 0
    n = R.g.n
    while True:
        groups = R.groups(net)
        if len(groups) < 2:
            return True, ripped
        groups.sort(key=lambda g: len(R.cells_of(g)))
        free = [g for g in groups if not stuck.intersection(g)]
        if not free:
            return False, ripped
        src = free[0]
        others = [i for g in groups if g is not src for i in g]
        own_ids = S.unrip(net)                       # the net's own copper is no obstacle to itself
        R.lift(net)
        path = None
        try:
            starts = R.fit_cells(src, layers, cls)
            goals = R.fit_cells(others, layers, cls)
            if starts and goals:
                bbox = None
                if bbox_margin is not None:
                    pts = [R.g.pos(k) for _, k in list(starts) + list(goals)]
                    m = bbox_margin
                    bbox = R.g.box(min(p[0] for p in pts) - m, min(p[1] for p in pts) - m,
                                   max(p[0] for p in pts) + m, max(p[1] for p in pts) + m)
                guard = R.own_via_guard(net)
                try:
                    # (Layout agent 11's long-nets helper) a long join, or one out of its budget, with gen/coarse.py's
                    # map of the soft grid as the estimate (DRONECHIRP_LONG_MAP, DRONECHIRP_MAP_RESCUE)
                    mapped = None
                    if CM.LONG_MM > 0 and CM.apart(starts, goals, R.g.nx) >= CM.LONG_MM:
                        mapped = "long"
                    while True:
                        hm = None
                        if mapped:
                            hm = CM.map(R.g, starts, goals, cls, layers=layers, layer_cost=layer_cost, via_cost=via_cost,
                                        own=R.nid(net), via_cls=vcls, allow_via=allow_via, soft=soft, softv=softv,
                                        pres=P["pres"], entry=P["entry"])
                            if CM.VERBOSE:
                                print("   MAP soft %s (%s): %d nodes, cost %s%s, %.1f s" % (
                                    net.split("/")[-1], mapped, hm.nodes, "%.0f" % hm.cost if hm.cost is not None else
                                    "-", ", shut" if hm.shut else "", hm.secs), flush=True)
                            if hm.shut:               # hard copper alone shuts it: no price opens a way
                                path = None
                                R.g.last_why = "walled in (the map: no way for a %s line)" % cls
                                break
                        path = soft_route(R.g, starts, goals, cls, soft, softv, hist, P["pres"], P["entry"], P["hw"],
                                          layers=layers, allow_via=allow_via, max_pop=max_pop,
                                          bbox=None if hm is not None else bbox,
                                          via_cost=via_cost, layer_cost=layer_cost, own=R.nid(net), via_cls=vcls, hmap=hm,
                                          via_extra=R.__dict__.get("via_extra", {}).get(net))
                        if CM.VERBOSE and hm is not None:
                            print("   MAP soft %s: fine search %s, %d steps" % (net.split("/")[-1], "found" if path else
                                  R.g.last_why, R.g.last_pops), flush=True)
                        if path is None and not mapped and CM.RESCUE and R.g.last_why.startswith("search budget"):
                            mapped = "rescue"
                            continue
                        break
                    if path is not None:
                        track, via = _conflicts(R, path, soft, softv)
                finally:
                    R.restore_novia(guard)
        finally:
            R.drop(net)
            S.relift(own_ids)
        key = (net, min(src) if src else -1)
        if path is None and (not starts or not goals) and key not in P.setdefault("freed", set()):
            # no cell to start or end on, clear of the other nets: rip the rippable copper crowding those pads (once)
            P["freed"].add(key)
            vic = _near_nets(R, S, net, src if not starts else others)
            if vic and len(vic) <= P["maxv"]:
                for v in vic:
                    S.unrip(v)
                    R.rip(v)
                    ripped.add(v)
                continue
        if path is None:
            stuck.update(src)
            why_ = getattr(R.g, "last_why", "")
            if starts and goals and (why_.startswith("walled") or (P.get("skip_budget") and why_.startswith("search"))):
                # walled in by hard copper alone (planned copper, pads, keep-outs, the fixed nets): no round changes that.
                # (NEG_SKIP_BUDGET: a soft search out of its budget is not tried again either: a higher price only
                # widens the search, and each such try cost about 25 s at 600k steps)
                P.setdefault("hard", set()).add(net)
            continue
        vic = _victims(R, S, net, track, via, cls, vcls)
        if len(vic) > P["maxv"]:
            for L, k in track | via:
                hist[L * n + k] += 1.0
            stuck.update(src)
            continue
        for L, k in track | via:
            hist[L * n + k] += 1.0
        for v, ids in vic.items():
            if P.get("partial", True):
                # only the victim's tracks and vias the path crosses: it is then in pieces, and its re-lay joins just
                # the gap (the rest of a long net stays as laid; prune takes out what is left loose)
                for i in ids:
                    if i in S.counted:
                        S._apply(i, -1)
                        S.counted.discard(i)
                    R._kill(i)
            else:
                S.unrip(v)
                R.rip(v)
            ripped.add(v)
        # the path is now clear of every soft obstacle it crossed: lay it as route_net would
        R.lay(net, path, width)
        S.sync()
        tries += 1
        if tries > 200:
            return False, ripped


# ---- the rounds -----------------------------------------------------------------------------------------------------
def negotiate(R, spec, order, kinds, route_power, log=print):
    """The rounds (module docstring).  Returns (in pieces before, after) over every net, as autoroute counts them."""
    K = knobs()
    t0 = time.time()
    t_end = t0 + K["budget"]
    pour_nets = {it.net for it in R.items if it.what == "zone"}
    import routes as RS
    # the pairs routed as pairs (routes.route_pairs: the second leg's spec has hug_of its first): both legs fixed.  The
    # ROUTE_PAIRS nets routed one at a time (the pair router off for them) are ordinary nets here
    full = {nm.split("/")[-1]: nm for nm in R.nets}
    pair_nets = set()
    for n_, (w_, kw_) in spec.items():
        if kw_.get("hug_of"):
            pair_nets.add(n_)
            h_ = kw_["hug_of"]
            pair_nets.add(full.get(h_.split("/")[-1], h_))
    fast_f = {full[x] for x in getattr(RS, "FAST_F", ()) if x in full} if getattr(RS, "FAST_F_ON", False) else set()

    def eligible(n):
        if n not in spec or n in pour_nets or n in pair_nets or n in fast_f or n == "GND":
            return False
        if kinds.get(n) not in ("sig", "bb", "pwr", "pwr5", "heat", "vin"):
            return False
        w, kw = spec[n]
        return not kw.get("hug_of")
    if K["locals"]:
        # the nets laid before autoroute (local_first's chip-local nets, the fan-outs' joins) have no spec: give the
        # signal and baseband ones their kind's first-pass spec, so their copper can be ripped and re-laid too (VIN_OV's
        # local line walled VIN_EN in at R1304.1 in every la7_p0 seed, and VIN_EN's soft search found it hard copper)
        spec = dict(spec)
        for n, k in kinds.items():
            if n in spec or k not in ("sig", "bb") or n in pour_nets or n in pair_nets or n in fast_f:
                continue
            if not any(R.items[i].routed for i in R.by_net.get(n, [])):
                continue
            spec[n] = (((RS.SIG_W,), dict(layer_cost=RS.BOT, max_pop=400000)) if k == "sig" else
                       ((RS.BB_W, RS.SIG_W), dict(layer_cost=RS.TOP, max_pop=400000)))
    rippable = {n for n in spec if eligible(n)}
    order = list(dict.fromkeys(list(order) + sorted(spec)))   # (deduplicated: an early net appears twice in autoroute's;
    #                                                       the spec-less local nets last)
    rank = {n: i for i, n in enumerate(order)}

    def in_pieces():
        return sum(1 for n in R.by_net if not n.startswith("<") and R.unrouted(n))

    def failing():
        return [n for n in order if n in rippable and R.unrouted(n)]
    S = Soft(R, rippable)
    hist = array("f", bytes(4 * NL * R.g.n))
    before = in_pieces()
    best = (before, None)
    snap = {n: R.routed_copper(n) for n in rippable}
    changed = set()
    log("negotiate: %d nets in pieces, %d of them rippable (of %d rippable nets); %s" % (
        before, len(failing()), len(rippable), " ".join("%s=%s" % kv for kv in sorted(K.items()))))
    pres = K["p0"]
    flat = 0
    hard = set()                                   # nets a soft search found walled in by hard copper: not tried again
    for rnd in range(K["rounds"]):
        todo = [n for n in failing() if n not in hard]
        if not todo:
            break
        P = dict(pres=pres, entry=K["entry"], hw=K["hw"], maxv=K["maxv"], hard=hard, partial=K["partial"], skip_budget=K["skip_budget"])
        t_r = time.time()
        nwhole = nrip = nback = 0
        for net in sorted(todo, key=lambda n: rank.get(n, 1e9)):
            if time.time() > t_end:
                break
            if not R.unrouted(net):
                continue
            widths, kw = spec[net]
            kw = dict(kw)
            kw.pop("hug_of", None)
            kw.pop("_fast", None)
            kw.pop("hug", None)
            kw["max_pop"] = min(int(kw.get("max_pop", 600000)), K["pop"])
            ok, vic = False, set()
            t_n = time.time()
            for w in widths:
                ok, v = neg_route_net(R, S, net, w, P, hist, **kw)
                vic |= v
                if ok:
                    break
            if K["verbose"]:
                log("   neg %s: %s, %d ripped (%s)%s %.0f s" % (net.split("/")[-1], "whole" if ok else "in pieces", len(vic),
                    " ".join(sorted(v.split("/")[-1] for v in vic))[:80], " HARD" if net in hard else "", time.time() - t_n))
            changed.add(net)
            changed |= vic
            nwhole += ok
            nrip += len(vic)
            for v in sorted(vic, key=lambda n: rank.get(n, 1e9)):
                # a victim back on hard obstacles at its spec's widths, on a bounded budget (no last-width x3 as
                # route_power gives: a victim that cannot go back negotiates next round instead)
                w2, kw2 = spec[v]
                if K["relay"] == "power":         # (v1: route_power at the spec's own budgets, the last width x3)
                    if route_power(R, v, w2, **dict(kw2)):
                        nback += 1
                    S.sync()
                    continue
                kw2 = {k: x for k, x in kw2.items() if k not in ("hug_of", "_fast", "hug")}
                kw2["max_pop"] = min(int(kw2.get("max_pop", 600000)), K["vpop"])
                for w in w2:
                    if R.route_net(v, w, **kw2):
                        nback += 1
                        break
                S.sync()
        R.failed = [f for f in R.failed if R.unrouted(f[0])]
        now = in_pieces()
        log("negotiate: round %d (price %.1f): %d tried, %d whole, %d victims ripped, %d of them re-laid; %d in pieces"
            " (%.0f s)" % (rnd + 1, pres, len(todo), nwhole, nrip, nback, now, time.time() - t_r))
        if now < best[0]:
            gain = best[0] - now
            best = (now, rnd + 1)
            snap.update({n: R.routed_copper(n) for n in changed})
            changed = set()
        else:
            gain = 0
        # (the coordinator: keep going while the count falls) stop after NEG_FLAT rounds in a row that gain fewer than
        # NEG_MIN_GAIN nets on the best so far
        flat = flat + 1 if gain < K["min_gain"] else 0
        if flat >= K["flat"]:
            log("negotiate: %d rounds in a row gained fewer than %d nets: stopping" % (flat, K["min_gain"]))
            break
        if time.time() > t_end:
            log("negotiate: out of its %.0f s budget (DRONECHIRP_NEG_S)" % K["budget"])
            break
        pres *= K["grow"]
    now = in_pieces()
    if now > best[0]:
        # put the best round back: every net changed since it gets that round's copper again
        for n in changed:
            S.unrip(n)
            R.rip(n)
        for n in changed:
            R.restore(n, snap[n])
        S.sync()
        log("negotiate: the best round (%s) put back: %d -> %d in pieces" % (best[1], now, in_pieces()))
    log("negotiate: %d -> %d in pieces in %.0f s" % (before, in_pieces(), time.time() - t0))
    return before, in_pieces()


# ---- the parked first pass's trials (routes._park) ------------------------------------------------------------------
def trial(R, spec, order, kinds, log=print):
    """One trial on a forked copy of the first pass: DRONECHIRP_NEG_MODE=old (routes.repair as autoroute runs it),
    neg (negotiate alone) or both (negotiate, then the old repair on what is left)."""
    import routes as RS
    mode = os.environ.get("DRONECHIRP_NEG_MODE", "neg")
    if mode == "gnd":                             # (ground-via helper: gen/gndfinal.py's trial, the post-route stages)
        import importlib, gndfinal
        importlib.reload(gndfinal)
        return gndfinal.trial(R, spec, order, kinds, log=log)
    if mode == "sweep":                           # (sweep helper: gen/sweep_fast.py's trial, prune and sweep old vs new)
        import importlib, sweep_fast
        importlib.reload(sweep_fast)
        return sweep_fast.trial(R, spec, order, kinds, log=log)

    def in_pieces():
        return sum(1 for n in R.by_net if not n.startswith("<") and R.unrouted(n))
    t0 = time.time()
    log("trial %s: %d in pieces at the start" % (mode, in_pieces()))
    if mode in ("neg", "both"):
        negotiate(R, spec, order, kinds, RS.route_power, log=log)
    if mode in ("old", "both"):
        RS.repair(R, spec, order)
        if in_pieces():
            RS.repair(R, spec, order, rounds=2, most=12, depth=2)
        log("trial %s: %d in pieces after the old repair" % (mode, in_pieces()))
    left = sorted(n.split("/")[-1] for n in R.by_net if not n.startswith("<") and R.unrouted(n))
    log("trial %s: %d in pieces at the end (%.0f s): %s" % (mode, len(left), time.time() - t0, " ".join(left)))
    if os.environ.get("DRONECHIRP_NEG_SAVE"):
        # (pcbnew's Save deadlocks in this forked child: the copper as JSON, rebuilt onto the first pass's snapshot in
        # a fresh process; build/la7/pairs/rebuild.py, checked on la7 pairs' first pass: pair_skew identical)
        import json, subprocess, kienv, pcbnew
        out = os.environ["DRONECHIRP_NEG_SAVE"]
        rows = []
        for t in R.board.GetTracks():
            if t.GetClass() == "PCB_VIA":
                p = t.GetPosition()
                rows.append(["via", t.GetNetname(), p.x, p.y, t.GetWidth(pcbnew.F_Cu), t.GetDrillValue()])
            elif t.GetClass() == "PCB_ARC":
                a, b, m = t.GetStart(), t.GetEnd(), t.GetMid()
                rows.append(["arc", t.GetNetname(), a.x, a.y, b.x, b.y, t.GetWidth(), t.GetLayer(), m.x, m.y])
            else:
                a, b = t.GetStart(), t.GetEnd()
                rows.append(["track", t.GetNetname(), a.x, a.y, b.x, b.y, t.GetWidth(), t.GetLayer()])
        with open(out + ".json", "w") as f:
            json.dump(rows, f)
        snap = os.environ.get("DRONECHIRP_SNAPSHOT") or os.path.join(os.environ.get("DRONECHIRP_OUT", "."),
                                                                      "first.kicad_pcb")
        r = subprocess.run(kienv.python() + [os.path.join(BI.ROOT, "tools", "rebuild_dump.py"), snap,
                                             out + ".json", out], capture_output=True, text=True)
        log("trial %s: %d tracks and vias dumped; %s" % (mode, len(rows), (r.stdout.strip().splitlines() or
                                                                          ["rebuild FAILED: " + r.stderr[-200:]])[-1]))
