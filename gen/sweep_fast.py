"""(Layout agent 7, sweep helper, 2026-11-26) Router.prune and Router.sweep (gen/routing.py), incremental.

The old two rebuild the net's owner map (Router._owners) and count its pieces (Router.unrouted: Router.groups, a
union-find over every cell of every item of the net and its zones) once or more per removal, and rescan every track
from the first: O(n^2) on a big net.  Here the net's owner map, the items' adjacency (a shared cell on a layer, a zone
over a cell, one pour) and its pieces are built once and kept per kill / add: a kill's split is found by searching out
from the killed item's neighbours side by side until all but one have met (the cost is that of the smaller sides); an
add merges the pieces it touches.  The next item to try is the smallest-numbered candidate, from a heap that holds
every candidate (each re-tested when it is popped; an item is pushed again when copper near what it tests changes).

The result is the old one exactly: the same items tried in the same order, the same tracks and vias killed, put back,
trimmed and joined, through the same Router calls (prune's within-a-pass owner map, stale after an item is put back,
and its junction's kill of the last item once per end, are kept as they are).  The old sweep could loop for ever (a
wide track's trim test reached a cell further out than its loose test, so the trim put back the track it took out,
found loose again): the trim radius is now routing.sweep_trim_r's in both (DRONECHIRP_SWEEP_TRIM_R=old: the loop
back), and as a backstop the net's state recurring exactly (the old code would never end) stops the sweep of that net
there (CYCLES; a line in the log).

DRONECHIRP_SWEEP_FAST=1 (routing.Router.prune / sweep dispatch here); 0: the old code.  trial(): negotiate.trial's
DRONECHIRP_NEG_MODE=sweep, the old against the new on a forked copy of a parked first pass (routes._park)."""
import heapq
import math
import os
import sys
import time
from collections import deque

CYCLES = []                                       # (net, n) of each sweep stopped where the old one never ends


class _Net:
    """One net's live items: the owner map {L * NN + cell: {item}} (zones left out, as Router._owners), its zones, and,
    once build() has run, the items' adjacency and the pieces (Router.groups' components, kept up to date)."""

    def __init__(self, R, net):
        self.R, self.net, self.items, self.g = R, net, R.items, R.g
        self.NN = R.g.nx * R.g.ny
        items = R.items
        self.ids = ids = [i for i in R.by_net.get(net, []) if items[i].what != "dead"]
        self.live = set(ids)
        own = self.owner = {}
        self.zones, self.zitems = [], []
        NN = self.NN
        for i in ids:
            it = items[i]
            if it.what == "zone":
                self.zones.append(i)
                self.zitems.append(it)
                continue
            for L, cells in it.cells.items():
                b = L * NN
                for k in cells:
                    s = own.get(b + k)
                    if s is None:
                        own[b + k] = {i}
                    else:
                        s.add(i)
        self.adj = None

    # ---- the pieces -------------------------------------------------------------------------------------------------
    def build(self):
        R, items, net = self.R, self.items, self.net
        adj = {i: set() for i in self.ids}
        for s in self.owner.values():
            if len(s) > 1:
                for a in s:
                    adj[a].update(s)
        for i in self.ids:
            adj[i].discard(i)
        for z in self.zones:
            for L, zc in items[z].cells.items():
                for i in self.ids:
                    if i == z:
                        continue
                    c = items[i].cells.get(L)
                    if c and not zc.isdisjoint(c):
                        adj[z].add(i)
                        adj[i].add(z)
        for i in self.ids:
            it = items[i]
            for pl in ([it.pour] if it.pour is not None else R.planes_of(net, i)):
                p = ("P", pl)                     # a pour: a hub node, there while an item stands in it
                if p not in adj:
                    adj[p] = set()
                adj[p].add(i)
                adj[i].add(p)
        comp, members = {}, {}
        lab = 0
        for v in adj:
            if v in comp:
                continue
            lab += 1
            mem = {v}
            comp[v] = lab
            st = [v]
            while st:
                u = st.pop()
                for w in adj[u]:
                    if w not in comp:
                        comp[w] = lab
                        mem.add(w)
                        st.append(w)
            members[lab] = mem
        self.adj, self.comp, self.members, self.next_label = adj, comp, members, lab + 1

    def unrouted(self):
        """Router.unrouted(net), from the kept pieces."""
        return len(self.members) - 1

    # ---- changes ----------------------------------------------------------------------------------------------------
    def kill(self, i):
        """Router._kill(i), the structures kept.  Returns the item's cells if it was live (else None)."""
        it = self.items[i]
        if i not in self.live:
            self.R._kill(i)
            return None
        cells = it.cells                          # (_kill rebinds it.cells, the sets stay as they are)
        self.live.discard(i)
        if it.what != "zone":
            own, NN = self.owner, self.NN
            for L, cs in cells.items():
                b = L * NN
                for k in cs:
                    s = own.get(b + k)
                    if s is not None:
                        s.discard(i)
                        if not s:
                            del own[b + k]
        self.R._kill(i)
        if self.adj is not None:
            self._remove(i)
        return cells

    def add(self, i):
        """After Router.track / via appended item i: into the owner map and the pieces."""
        it = self.items[i]
        self.live.add(i)
        own, NN = self.owner, self.NN
        nb = set()
        for L, cs in it.cells.items():
            b = L * NN
            for k in cs:
                s = own.get(b + k)
                if s is None:
                    own[b + k] = {i}
                else:
                    nb.update(s)
                    s.add(i)
        if self.adj is None:
            return
        items, adj = self.items, self.adj
        for z in self.zones:
            zc = items[z].cells
            for L, c in it.cells.items():
                zl = zc.get(L)
                if zl and c and not zl.isdisjoint(c):
                    nb.add(z)
                    break
        for pl in ([it.pour] if it.pour is not None else self.R.planes_of(self.net, i)):
            p = ("P", pl)
            if p not in adj:
                adj[p] = set()
            nb.add(p)
        nb.discard(i)
        adj[i] = nb
        for j in nb:
            adj[j].add(i)
        comp, members = self.comp, self.members
        labs = {}
        for j in nb:
            c = comp.get(j)
            if c is not None:
                labs[c] = len(members[c])
        if not labs:
            c = self.next_label
            self.next_label += 1
            mem = members[c] = set()
        else:
            c = max(labs, key=labs.get)
            mem = members[c]
            for o in labs:
                if o != c:
                    om = members.pop(o)
                    for v in om:
                        comp[v] = c
                    mem |= om
        for v in [i] + [j for j in nb if j not in comp]:
            comp[v] = c
            mem.add(v)

    def _remove(self, i):
        adj, comp, members = self.adj, self.comp, self.members
        nb = adj.pop(i)
        c = comp.pop(i)
        mem = members[c]
        mem.discard(i)
        for j in nb:
            adj[j].discard(i)
        for j in [j for j in nb if isinstance(j, tuple) and not adj[j]]:
            del adj[j]                            # a pour no item stands in any more
            del comp[j]
            mem.discard(j)
            nb.discard(j)
        if not nb:
            if not mem:
                del members[c]
            return
        if len(nb) == 1:
            return
        # does the piece fall apart?  A search from each neighbour, side by side; two that meet go on as one; one that
        # runs out has found a piece of its own.  Stop when one search is left (it keeps the label)
        starts = list(nb)
        n = len(starts)
        parent = list(range(n))

        def find(a):
            while parent[a] != a:
                parent[a] = parent[parent[a]]
                a = parent[a]
            return a
        seen = {}
        queues, visited = {}, {}
        for si, s in enumerate(starts):
            seen[s] = si
            queues[si] = deque([s])
            visited[si] = [s]
        active = set(range(n))
        done = []
        while len(active) > 1:
            for r in sorted(active):
                if r not in active:
                    continue
                q = queues[r]
                if not q:
                    active.discard(r)
                    done.append(visited.pop(r))
                    del queues[r]
                    if len(active) <= 1:
                        break
                    continue
                u = q.popleft()
                rr = r
                for w in adj[u]:
                    o = seen.get(w)
                    if o is None:
                        seen[w] = rr
                        queues[rr].append(w)
                        visited[rr].append(w)
                    else:
                        ro = find(o)
                        if ro != rr:
                            a, b = (ro, rr) if len(visited[ro]) >= len(visited[rr]) else (rr, ro)
                            parent[b] = a
                            queues[a].extend(queues.pop(b))
                            visited[a].extend(visited.pop(b))
                            active.discard(b)
                            rr = a
                if len(active) <= 1:
                    break
        for vis in done:
            lab = self.next_label
            self.next_label += 1
            s = set(vis)
            mem -= s
            members[lab] = s
            for v in s:
                comp[v] = lab


def _mod(R):
    return sys.modules[type(R).__module__]


def trim_r(w, reach):
    """routing.sweep_trim_r (a copy: a parked process keeps the routing module it started with)."""
    m = os.environ.get("DRONECHIRP_SWEEP_TRIM_R", "wide")
    if m == "old":
        return w / 2 + 0.01
    if m == "one":
        return max(w / 2, reach)
    return min(w / 2 + 0.01, max(w / 2, reach))


def _disc_index(S, ids, rfun):
    """{L * NN + cell: {track}}: the cells each track's loose test looks at (its ends' discs, radius rfun(w))."""
    dix = {}
    for i in ids:
        _index_one(S, dix, i, rfun)
    return dix


def _index_one(S, dix, i, rfun):
    it = S.items[i]
    if it.what != "track" or not it.seg:
        return
    L, a, b, w = it.seg
    base = L * S.NN
    r = rfun(w)
    for p in (a, b):
        for kk in S.g._disc(p[0], p[1], r):
            s = dix.get(base + kk)
            if s is None:
                dix[base + kk] = {i}
            else:
                s.add(i)


# ---- prune ----------------------------------------------------------------------------------------------------------
def prune(R, net):
    """Router.prune(net), incremental (the same result).  The old one's passes: each tests the items in order against
    the owner map of the pass's start (stale after an item is put back: kept here as that map, the items killed since
    added back in and the ones added left out) and ends at the first removal that holds."""
    if net == "GND":
        return 0, 0
    RT = _mod(R)
    VIA, SMALL_VIA = RT.VIA, RT.SMALL_VIA
    items, g = R.items, R.g
    S = _Net(R, net)
    S.build()
    NN, own, zit = S.NN, S.owner, S.zitems
    base = S.unrouted()
    nv = nt = 0
    keep = set()
    rfun = lambda w: max(w / 2, 0.1)
    dix = _disc_index(S, S.ids, rfun)
    heap = list(S.ids)                            # (ascending: a heap)
    pass_added = set()                            # added in this pass: not in the pass's map
    ghost = {}                                    # killed in this pass, live at its start: still in the pass's map
    changed = []                                  # cells of what was killed or added in this pass

    def other(key, i):
        s = own.get(key)
        if s:
            if pass_added:
                for j in s:
                    if j != i and j not in pass_added:
                        return True
            elif len(s) > 1 or i not in s:
                return True
        gs = ghost.get(key)
        return bool(gs) and (len(gs) > 1 or i not in gs)

    def kill(i):
        c = S.kill(i)
        if c is not None:
            changed.append(c)
            if i not in pass_added:
                for L, cs in c.items():
                    b = L * NN
                    for k in cs:
                        gs = ghost.get(b + k)
                        if gs is None:
                            ghost[b + k] = {i}
                        else:
                            gs.add(i)

    def added():
        i = len(items) - 1
        S.add(i)
        pass_added.add(i)
        changed.append(items[i].cells)
        _index_one(S, dix, i, rfun)

    while True:
        killed = False
        last = None
        while heap:
            i = heapq.heappop(heap)
            if i == last:
                continue
            last = i
            it = items[i]
            if it.what == "dead" or not it.seg or it.seg in keep:
                continue
            if it.what == "via":
                used = set()
                for L in it.cells:
                    cs = it.cells[L]
                    b = L * NN
                    if any(other(b + k, i) for k in cs) or R._zone_touch(zit, L, cs):
                        used.add(L)
                if R.on_plane(net, it):
                    if used:
                        continue
                elif len(used) >= 2:
                    continue
            elif it.what == "track":
                L, a, b_, w = it.seg
                bL = L * NN
                loose = False
                for p in (a, b_):
                    near = g._disc(p[0], p[1], max(w / 2, 0.1))
                    if not any(other(bL + kk, i) for kk in near) and not R._zone_touch(zit, L, near):
                        loose = True
                if not loose:
                    continue
            else:
                continue
            seg, routed = it.seg, it.routed
            kill(i)
            if S.unrouted() > base:               # it was carrying the net after all
                if seg[0] == "via" and len(used) == 1:
                    L = next(iter(used))
                    x, y = seg[1], seg[2]
                    ends = []
                    for j in R.by_net.get(net, []):
                        jt = items[j]
                        if jt.what == "track" and jt.seg and jt.seg[0] == L:
                            for p in (jt.seg[1], jt.seg[2]):
                                if math.hypot(p[0] - x, p[1] - y) <= VIA[0] / 2 + 0.01:
                                    ends.append((p, jt.seg[3], jt.routed))
                    for p, w, r in ends:
                        if math.hypot(p[0] - x, p[1] - y) > 1e-6:
                            R.track(net, L, (x, y), p, w)
                            items[-1].routed = r
                            added()
                    if S.unrouted() <= base:
                        nv += 1
                        killed = True
                        break
                    for p, w, r in ends:
                        if math.hypot(p[0] - x, p[1] - y) > 1e-6:
                            kill(len(items) - 1)  # (as the old: the last item, once per end)
                if seg[0] == "via":
                    R.via(net, seg[1], seg[2], size=SMALL_VIA if abs(seg[3] - SMALL_VIA[1]) < 1e-6 else VIA)
                else:
                    R.track(net, seg[0], seg[1], seg[2], seg[3])
                items[-1].routed = routed
                added()
                keep.add(seg)
                continue
            if seg[0] == "via":
                nv += 1
            else:
                nt += 1
            killed = True
            break
        if not killed:
            return nv, nt
        # the next pass: what may test otherwise now, and what came in during this one
        push = set(j for j in pass_added if j in S.live)
        for cells in changed:
            for L, cs in cells.items():
                b = L * NN
                for k in cs:
                    s = own.get(b + k)
                    if s:
                        for j in s:
                            if items[j].what == "via":
                                push.add(j)
                    t = dix.get(b + k)
                    if t:
                        push.update(t)
        for j in push:
            heapq.heappush(heap, j)
        pass_added.clear()
        ghost.clear()
        del changed[:]


# ---- sweep ----------------------------------------------------------------------------------------------------------
def sweep(R, net, reach=0.25):
    """Router.sweep(net, reach), incremental (the same result; and it ends where the old one never does)."""
    items, g = R.items, R.g
    S = _Net(R, net)
    NN, own, zit = S.NN, S.owner, S.zitems
    rfun = lambda w: max(w / 2, reach)
    dix = None                                    # (built at the first hit, with the pieces)
    heap = [i for i in S.ids if items[i].what == "track"]
    first_new = len(items)
    seen = {}
    n = 0
    keep = set()

    def loose_ends(i):
        it = items[i]
        L, a, b, w = it.seg
        r = max(w / 2, reach)
        bL = L * NN
        out = []
        for p in (a, b):
            near = g._disc(p[0], p[1], r)
            hit = False
            for kk in near:
                s = own.get(bL + kk)
                if s and (len(s) > 1 or i not in s):
                    hit = True
                    break
            if not hit and not R._zone_touch(zit, L, near):
                out.append(p)
        return out

    def kill(i):
        c = S.kill(i)
        if c is not None:
            for L, cs in c.items():
                b = L * NN
                for k in cs:
                    t = dix.get(b + k)
                    if t:
                        for j in t:
                            heapq.heappush(heap, j)

    def added():
        i = len(items) - 1
        S.add(i)
        _index_one(S, dix, i, rfun)
        heapq.heappush(heap, i)

    while True:
        hit = None
        last = None
        while heap:
            i = heapq.heappop(heap)
            if i == last:
                continue
            last = i
            it = items[i]
            if it.what != "track" or not it.seg or it.seg in keep:
                continue
            le = loose_ends(i)
            if le:
                hit = i
                break
        if hit is None:
            return n
        if S.adj is None:
            S.build()
            dix = _disc_index(S, sorted(S.live), rfun)
        it = items[hit]
        seg, routed, base = it.seg, it.routed, S.unrouted()
        L, a, b, w = seg
        loose_end = le[-1]                        # (the old: the last loose end of the two)
        kill(hit)
        if S.unrouted() > base:
            # it carries the net through copper it crosses on the way and runs on past: trim it back to the last
            # point that touches something
            far, nearp = (a, b) if loose_end == a else (b, a)
            Ln = math.hypot(far[0] - nearp[0], far[1] - nearp[1])
            cut = None
            steps = max(1, int(Ln / 0.05))
            bL = L * NN
            for k in range(steps, -1, -1):
                t = k / float(steps)
                q = (nearp[0] + (far[0] - nearp[0]) * t, nearp[1] + (far[1] - nearp[1]) * t)
                cells = g._disc(q[0], q[1], trim_r(w, reach))
                touch = False
                for kk in cells:
                    s = own.get(bL + kk)
                    if s and (len(s) > 1 or hit not in s):
                        touch = True
                        break
                if touch or R._zone_touch(zit, L, cells):
                    cut = q
                    break
            if cut is not None and math.hypot(cut[0] - nearp[0], cut[1] - nearp[1]) > 0.05:
                R.track(net, L, nearp, cut, w)
                items[-1].routed = routed
                added()
                if S.unrouted() <= base:
                    n += 1
                    # the old sweep is a function of the net's state: that state back exactly means it never ends
                    fp = (len(keep),) + tuple(
                        j if j < first_new else (items[j].seg, items[j].routed)
                        for j in R.by_net[net] if items[j].what != "dead")
                    if fp in seen:
                        CYCLES.append((net, n - seen[fp]))
                        print("   sweep: %s: a loose end trimmed back to itself, again and again (the old sweep never "
                              "ends here): stopped, %d swept" % (net, seen[fp]), flush=True)
                        return seen[fp]
                    seen[fp] = n
                    continue
                kill(len(items) - 1)
            R.track(net, L, a, b, w)
            items[-1].routed = routed
            added()
            keep.add(seg)
            continue
        n += 1


# ---- the comparison: negotiate.trial's DRONECHIRP_NEG_MODE=sweep ---------------------------------------------------
class _Loop(Exception):
    pass


def _dump(R, path, info):
    """The router's items in order (index, net, what, seg, routed) and the board's tracks and vias, sorted."""
    import pcbnew
    with open(path + ".items", "w") as f:
        for i, it in enumerate(R.items):
            f.write("%d %s %s %r %d\n" % (i, it.net, it.what, it.seg, it.routed))
    bl = []
    for t in R.board.GetTracks():
        nm = t.GetNetname()
        if t.GetClass() == "PCB_VIA":
            p = t.GetPosition()
            bl.append("%s via %d %d %d %d" % (nm, p.x, p.y, t.GetWidth(pcbnew.F_Cu), t.GetDrillValue()))
        else:
            s, e = t.GetStart(), t.GetEnd()
            bl.append("%s %s %d %d %d %d %d %d" % (nm, t.GetClass(), t.GetLayer(), s.x, s.y, e.x, e.y, t.GetWidth()))
    bl.sort()
    with open(path + ".board", "w") as f:
        f.write("\n".join(bl) + "\n")
    with open(path + ".info", "w") as f:
        for k in sorted(info):
            f.write("%s %r\n" % (k, info[k]))


def _run_stage(R, stage, impl, log):
    """prune or sweep of every net, as autoroute runs it, by one implementation; {net: (result, seconds)} and the
    nets stopped (the old sweep's endless loops, caught by the re-add count, or its time limit)."""
    import signal
    os.environ["DRONECHIRP_SWEEP_FAST"] = "1" if impl == "new" else "0"
    per, stopped = {}, {}
    limit = int(os.environ.get("DRONECHIRP_SWEEP_OLD_LIMIT", "1800"))
    loop_n = int(os.environ.get("DRONECHIRP_SWEEP_LOOP_N", "200"))
    real_track = R.track
    mine = impl == "old" and stage == "sweep"
    if mine:
        cnt = {}

        def counted(net, L, a, b, width, stamp=True):
            t = real_track(net, L, a, b, width, stamp)
            key = (net, L, a, b, width)
            cnt[key] = cnt.get(key, 0) + 1
            if cnt[key] > loop_n:
                raise _Loop("%s: the same track put back %d times: %r" % (net, cnt[key], key[1:]))
            return t
        R.track = counted

    def on_alarm(sig, frm):
        raise _Loop("time limit %d s" % limit)
    old_h = signal.signal(signal.SIGALRM, on_alarm)
    try:
        for net in list(R.by_net):
            if net.startswith("<") or (stage == "sweep" and net == "GND"):
                continue
            t = time.time()
            if impl == "old" and stage == "sweep":
                signal.alarm(limit)
            try:
                res = R.prune(net) if stage == "prune" else R.sweep(net)
            except _Loop as e:
                res = None
                stopped[net] = str(e)
                log("sweep cmp: %s %s %s stopped: %s" % (stage, impl, net, e))
            finally:
                signal.alarm(0)
            per[net] = (res, time.time() - t)
    finally:
        signal.signal(signal.SIGALRM, old_h)
        if mine:
            R.track = real_track
            if real_track == getattr(type(R), "track").__get__(R):
                del R.track
    return per, stopped


def _stage(R, stage, out, log, in_pieces):
    """The old in a fork (an identical copy), then the new here; both dumped and compared.  The sweep also runs the
    old code with the old trim radius first (oldR: DRONECHIRP_SWEEP_TRIM_R=old, in a fork; the loop's evidence), and
    the old and the new then with DRONECHIRP_SWEEP_TRIM_R as set (wide by default)."""
    import gc
    import traceback
    gc.collect()
    gc.freeze()                                   # (fewer pages copied into the fork)
    radius = os.environ.get("DRONECHIRP_SWEEP_TRIM_R", "wide")
    runs = [("old", "old"), ("new", "new")]
    if stage == "sweep" and radius != "old":
        runs.insert(0, ("oldR", "old"))
    for name, impl in runs:
        path = os.path.join(out, "%s_%s" % (stage, name))
        pid = os.fork() if name != "new" else 0
        if pid:
            os.waitpid(pid, 0)
            continue
        try:
            os.environ["DRONECHIRP_SWEEP_TRIM_R"] = "old" if name == "oldR" else radius
            t0 = time.time()
            per, stopped = _run_stage(R, stage, impl, log)
            dt = time.time() - t0
            info = {"seconds": round(dt, 1), "in_pieces": in_pieces(), "stopped": stopped,
                    "total": [sum(v[0][k] for v in per.values() if v[0] is not None) for k in (0, 1)]
                    if stage == "prune" else sum(v[0] for v in per.values() if v[0] is not None),
                    "slowest": sorted(((round(v[1], 1), k) for k, v in per.items()), reverse=True)[:8],
                    "cycles": list(CYCLES)}
            _dump(R, path, info)
            with open(path + ".pernet", "w") as f:
                for k in sorted(per):
                    f.write("%s %r %.2f\n" % (k, per[k][0], per[k][1]))
            log("sweep cmp: %s %s (trim radius %s): %.0f s, %d in pieces, result %r, stopped %d, cycles %d" % (
                stage, name, os.environ["DRONECHIRP_SWEEP_TRIM_R"], dt, info["in_pieces"], info["total"],
                len(stopped), len(CYCLES)))
        except BaseException:
            traceback.print_exc()
        finally:
            if name != "new":
                sys.stdout.flush()
                sys.stderr.flush()
                os._exit(0)
    for kind in ("items", "board", "pernet"):
        a = open(os.path.join(out, "%s_old.%s" % (stage, kind))).read()
        b = open(os.path.join(out, "%s_new.%s" % (stage, kind))).read()
        if kind == "pernet":                      # (the results only, not the times)
            a = "\n".join(ln.rsplit(" ", 1)[0] for ln in a.splitlines())
            b = "\n".join(ln.rsplit(" ", 1)[0] for ln in b.splitlines())
        log("sweep cmp: %s %s: %s" % (stage, kind, "IDENTICAL" if a == b else "DIFFER (%d vs %d bytes)" % (len(a), len(b))))
    if runs[0][0] == "oldR":                      # the old radius against the new, by net
        a = open(os.path.join(out, "%s_oldR.board" % stage)).read().splitlines()
        b = open(os.path.join(out, "%s_new.board" % stage)).read().splitlines()
        sa, sb = set(a), set(b)
        nets = sorted({ln.split(" ", 1)[0] for ln in sa ^ sb})
        log("sweep cmp: the old trim radius against the new: %d tracks/vias only in the old, %d only in the new, nets %s"
            % (len(sa - sb), len(sb - sa), " ".join(nets)))


def trial(R, spec, order, kinds, log=print):
    """On a forked copy of a parked first pass: what autoroute does after it (DRONECHIRP_SWEEP_PRE=auto: negotiate if
    routes.NEGOTIATE, the old repair, the wider one; none: straight on), then prune of every net by the old code (in a
    fork) and by the new, compared; autoroute's widening, power stitching, necks, return vias (and gndfinal if
    DRONECHIRP_GND_FINAL=1); then sweep of every net, old against new the same way.  Into DRONECHIRP_SWEEP_OUT (default
    <park>/../sweep_cmp): <stage>_<old|new>.{items,board,info,pernet}."""
    import routes as RS
    import negotiate as NEG
    out = os.environ.get("DRONECHIRP_SWEEP_OUT") or os.path.join(os.environ.get("DRONECHIRP_OUT", "."), "sweep_cmp")
    os.makedirs(out, exist_ok=True)
    pre = os.environ.get("DRONECHIRP_SWEEP_PRE", "auto")

    def in_pieces():
        return sum(1 for n in R.by_net if not n.startswith("<") and R.unrouted(n))
    t0 = time.time()
    log("sweep cmp: %d in pieces at the start (pre %s)" % (in_pieces(), pre))
    if pre == "auto":
        if RS.NEGOTIATE:
            NEG.negotiate(R, spec, order, kinds, RS.route_power, log=log)
        RS.repair(R, spec, order)
        if in_pieces():
            RS.repair(R, spec, order, rounds=2, most=12, depth=2)
    R.failed = [f for f in R.failed if R.unrouted(f[0])]
    log("sweep cmp: %d in pieces after the repair (%.0f s)" % (in_pieces(), time.time() - t0))
    stages = os.environ.get("DRONECHIRP_SWEEP_STAGES", "prune,sweep").split(",")
    if "prune" in stages:
        _stage(R, "prune", out, log, in_pieces)
    else:
        os.environ["DRONECHIRP_SWEEP_FAST"] = "1"
        for net in list(R.by_net):
            if not net.startswith("<"):
                R.prune(net)
    pads = R.pads
    fine = set(RS.fine_chips(pads))
    pins = [xy for (ref, num), xy in pads.xy.items() if ref in fine]
    pamps = RS.power_amps(R, pads) if RS.POWER_CLASS else {}
    for net, k in kinds.items():
        cw = ((1.5, 1.0, 0.6) if RS.POWER_CLASS else ())
        cw = tuple(w for w in cw if w <= RS.power_w(pamps.get(net, 0.3)) + 1e-9)
        if k == "pwr5" or net == RS.HEAT_HEAD:
            R.fatten(net, tuple(sorted(set(cw + RS.RAILS_5V), reverse=True)), keep_narrow=pins)
        elif k == "vin":
            R.fatten(net, RS.RAILS_VIN, keep_narrow=pins)
        elif k == "pwr":
            R.fatten(net, tuple(sorted(set(cw + RS.RAILS_3V3), reverse=True)), keep_narrow=pins)
    if RS.POWER_CLASS:
        RS.power_stitch(R, pads, RS.power_amps(R, pads))
    RS.neck_clear(R)
    if RS.RETURN_VIAS:
        RS.return_vias(R, kinds)
    if RS.GND_FINAL:
        import gndfinal as GF
        GF.run(R, spec, order, kinds, RS.route_power, log=log)
    log("sweep cmp: %d in pieces before the sweep (%.0f s)" % (in_pieces(), time.time() - t0))
    if "sweep" in stages:
        _stage(R, "sweep", out, log, in_pieces)
    log("sweep cmp: done (%.0f s)" % (time.time() - t0))
