"""The last copper pass (Response 14): KiCad's own connectivity, not the router's grid, decides what
touches.  Every track end KiCad calls dangling is either a near miss (copper of the same net within
REACH on the same layer: joined by a short segment to it) or a dead stub (removed when short); a via
KiCad calls dangling is removed.  Builds 9-14 left five to seven of these: the router's cells said
two pieces met where their copper stopped 0.05-0.2 mm apart, or a stub ended just outside a pad's
corner.  Run it after the zones are filled (a stub that ends in a pour is not dangling) and fill
them again after it.
"""
import math
import os
import pcbnew
import holes as HL                   # (layout agent 8) the hole rule in _collides

_KEEP = []          # every item taken off the board, kept referenced: once a removed item's Python proxy is collected,
                    # KiCad 10's SWIG wrappers break (the next GetTracks() fails, "'SwigPyObject' object is not iterable")


# (pod agent 24, 2026-12-18, E5: the pod's tidy fixes, each behind its own flag; with every flag off tidy does what it
# did, item for item.  The pod has them on: DRONECHIRP_TIDY_GUARD defaults to on there.)
# (the coordinator, 2026-12-18: all three default to on here too, for the next ECP5 route; DRONECHIRP_TIDY_X=0 turns
# one off.  E5's checks: no DRC item tidy adds on sv30, sv30tw or la12q_v6h, against today's tidy's 40 on sv30.)
#   DRONECHIRP_TIDY_DEDUP=1  merge_close_vias keeps one of two coincident same-net vias.  It removed vias by
#       (net, x, y), so a via merged into one at the same point took that one with it: both went, and the tracks on
#       either side were left apart (the pod's +2V8_GNSS in 8 pieces on every c1 seed, 2026-12-02).  On: exact twins
#       (one net, size, drill and layer span, centres TWIN_TOL or less apart) become one with nothing moved, and each
#       merge removes the very via merged, by its KiCad id.
#   DRONECHIRP_TIDY_JOIN=1   the near-miss join is held to REACH and to CLEAR.  A pad's join point is where the line
#       toward its centre enters its copper, not the centre (the pod's c7_s3 refill joined a GND end 6.6 mm across
#       RX0_P/RX0_N to a ground pad's centre), a join longer than REACH is an AssertionError, and a join that comes
#       within CLEAR of another net's track, via or pad is not made (join_clear).  join_isolated_pads makes no join that
#       no width clears its neighbours at (it had kept the narrowest anyway).
#   DRONECHIRP_TIDY_GUARD=1  no removal or trim may leave a net (GND aside) in more pieces holding a pad than it was in
#       before (pad_pieces, KiCad's own connectivity): whatever did is put back and protected (_undo_splits).
def _flag(name):
    return os.environ.get("DRONECHIRP_TIDY_" + name, "1") == "1"


_PROTECT = set()    # uuids of items a removal put back because taking them out split their net (TIDY_GUARD)
_KEEP_NET = []      # (index in _KEEP, net code) of each removed item: a removed item no longer knows its net
_NOT_ADDED = []     # joins made and refused (TIDY_JOIN): never on the board, kept referenced as the removed are
TWIN_TOL = 0.001    # mm (TIDY_DEDUP)


def _remove(board, item):
    if _id(item) in _PROTECT:
        return False
    _KEEP_NET.append((len(_KEEP), item.GetNetCode()))
    _KEEP.append(item)
    board.Remove(item)
    return True


def pad_pieces(board, skip=("GND",)):
    """(the pod's layout agent 18, 2026-12-09) {net code: how many of KiCad's connected pieces of the net hold a pad},
    by KiCad's own connectivity (zones as filled now): the count tidy must not raise (TIDY_GUARD)."""
    board.BuildConnectivity()
    conn = board.GetConnectivity()
    pads = {}
    for fp in board.GetFootprints():
        for pd in fp.Pads():
            if pd.GetNetCode() > 0 and pd.GetNetname() not in skip:
                pads.setdefault(pd.GetNetCode(), []).append(pd)
    out = {}
    for net, ps in pads.items():
        seen, n = set(), 0
        for pd in ps:
            if _id(pd) in seen:
                continue
            n += 1
            todo = [pd]
            seen.add(_id(pd))
            while todo:
                it = todo.pop()
                for q in conn.GetConnectedItems(it):
                    k = _id(q)
                    if k not in seen:
                        seen.add(k)
                        todo.append(q)
        out[net] = n
    return out


def _undo_splits(board, base, k0, log, what, trims=()):
    """(the pod's layout agent 18) every item removed since _KEEP[k0], and every track trimmed (trims: (track, net,
    start, end) before), whose net now has more pieces holding a pad than `base` goes back as it was, and is protected
    from removal and trimming.  Returns how many items went back."""
    now = pad_pieces(board)
    worse = {n for n, c in now.items() if c > base.get(n, c)}
    if not worse:
        return 0
    nt = 0
    for t, net, a, b in trims:
        if net in worse:
            t.SetStart(a)
            t.SetEnd(b)
            _PROTECT.add(_id(t))
            nt += 1
    nets = dict(_KEEP_NET)
    back = [(_KEEP[i], nets[i]) for i in range(k0, len(_KEEP)) if nets.get(i) in worse and _id(_KEEP[i]) not in _PROTECT]
    for it, net in back:
        board.Add(it)
        it.SetNetCode(net)
        _PROTECT.add(_id(it))
    names = {board.GetNetInfo().GetNetItem(n).GetNetname().split("/")[-1] for n in worse}
    log("   tidy: %s would split %s: %d items put back, %d trims undone" % (what, " ".join(sorted(names)), len(back), nt))
    return len(back)


REACH = 0.45        # mm: how far a dangling end may be joined
STUB = 3.0          # mm: a dangling track shorter than this with nothing in reach is removed


def _id(item):
    # KiCad's own identity: GetTracks() hands back fresh Python wrappers each time, so `is` never matches
    return item.m_Uuid.AsString()


def _mm(p):
    return (pcbnew.ToMM(p.x), pcbnew.ToMM(p.y))


def _seg_near(p, a, b):
    """distance from p to segment ab and the nearest point on it (mm)"""
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / L2))
    q = (ax + t * dx, ay + t * dy)
    return math.hypot(p[0] - q[0], p[1] - q[1]), q


def _touches(board, item, p, layer, net, pads, zones):
    """does same-net copper other than `item` touch the point p (mm) on `layer`?"""
    vp = pcbnew.VECTOR2I(pcbnew.FromMM(p[0]), pcbnew.FromMM(p[1]))
    for pad in pads.get(net, []):
        if pad.IsOnLayer(layer) and pad.HitTest(vp, pcbnew.FromMM(0.001)):
            return True
    for t in board.GetTracks():
        if t.GetNetCode() != net or _id(t) == _id(item):
            continue
        if t.GetClass() == "PCB_VIA":
            if t.IsOnLayer(layer) and math.hypot(*(a - b for a, b in zip(_mm(t.GetPosition()), p))) <= pcbnew.ToMM(t.GetWidth(layer)) / 2.0 + 0.001:
                return True
        elif t.GetLayer() == layer:
            d, _ = _seg_near(p, _mm(t.GetStart()), _mm(t.GetEnd()))
            if d <= pcbnew.ToMM(t.GetWidth()) / 2.0 + 0.001:
                return True
    for z in zones.get(net, []):
        if z.IsOnLayer(layer) and z.HitTestFilledArea(layer, vp):
            return True
    return False


def _pad_entry(pad, layer, p, c):
    """(the pod's layout agent 15, 2026-12-08; TIDY_JOIN) where a straight line from p toward the pad's centre c first
    meets the pad's copper on `layer`, carried 0.03 mm on into the pad (or to c when that is nearer): the end a join to
    this pad should have.  None when the line meets the pad nowhere short of its centre."""
    L = math.hypot(c[0] - p[0], c[1] - p[1])
    if L < 1e-6:
        return c
    n = max(1, int(L / 0.01))
    for k in range(n + 1):
        f = k / float(n)
        q = (p[0] + (c[0] - p[0]) * f, p[1] + (c[1] - p[1]) * f)
        if pad.HitTest(pcbnew.VECTOR2I(pcbnew.FromMM(q[0]), pcbnew.FromMM(q[1])), 0):
            g = min(1.0, f + 0.03 / L)
            return (p[0] + (c[0] - p[0]) * g, p[1] + (c[1] - p[1]) * g)
    return None


def _nearest(board, item, p, layer, net, pads):
    """the nearest same-net copper point within REACH on `layer` (mm), or None.  (TIDY_JOIN: a pad's point is where the
    line toward its centre enters its copper, and the join's own length must be within REACH; else the pad's centre,
    whenever the end comes within REACH of the pad's bounding box)"""
    best = None
    vp = pcbnew.VECTOR2I(pcbnew.FromMM(p[0]), pcbnew.FromMM(p[1]))
    held = _flag("JOIN")
    for pad in pads.get(net, []):
        if not pad.IsOnLayer(layer):
            continue
        c = _mm(pad.GetPosition())
        d = math.hypot(p[0] - c[0], p[1] - c[1])
        bb = pad.GetBoundingBox()
        half = max(pcbnew.ToMM(bb.GetWidth()), pcbnew.ToMM(bb.GetHeight())) / 2.0
        if held:
            if d - half > REACH:
                continue
            q = _pad_entry(pad, layer, p, c)
            if q is None:
                continue
            dq = math.hypot(p[0] - q[0], p[1] - q[1])
            if dq <= REACH and (best is None or dq < best[0]):
                best = (dq, q)
            continue
        if d - half <= REACH and (best is None or d - half < best[0]):
            best = (d - half, c)                               # join to the pad's centre
    for t in board.GetTracks():
        if t.GetNetCode() != net or _id(t) == _id(item):
            continue
        if t.GetClass() == "PCB_VIA":
            if t.IsOnLayer(layer):
                c = _mm(t.GetPosition())
                d = math.hypot(p[0] - c[0], p[1] - c[1])
                if d <= REACH and (best is None or d < best[0]):
                    best = (d, c)
        elif t.GetLayer() == layer:
            d, q = _seg_near(p, _mm(t.GetStart()), _mm(t.GetEnd()))
            if d <= REACH and (best is None or d < best[0]):
                best = (d, q)
    return None if best is None else best[1]


CLEAR = 0.15        # mm: the board's track clearance; a join must keep it from every other net's track, via and pad


def join_clear(board, seg, layer, net):
    """(the pod's layout agent 15, 2026-12-08; TIDY_JOIN) True when a new joining segment `seg` (net code `net`, on
    `layer`) keeps CLEAR from every other net's track, via and pad on that layer."""
    cl = pcbnew.FromMM(CLEAR) - 1000
    shp = seg.GetEffectiveShape(layer)
    bb = seg.GetBoundingBox()
    bb.Inflate(pcbnew.FromMM(1.0))
    for t in board.GetTracks():
        if t.GetNetCode() == net or not t.IsOnLayer(layer) or not bb.Intersects(t.GetBoundingBox()):
            continue
        if shp.Collide(t.GetEffectiveShape(layer), cl):
            return False
    for fp in board.GetFootprints():
        if not bb.Intersects(fp.GetBoundingBox(False)):
            continue
        for pd in fp.Pads():
            if pd.GetNetCode() == net or not pd.IsOnLayer(layer):
                continue
            if shp.Collide(pd.GetEffectiveShape(layer), cl):
                return False
    return True


def _r(p):
    return (round(p[0], 4), round(p[1], 4))


def _seg_key(t):
    return (t.GetNetCode(), t.GetLayer(), tuple(sorted([_r(_mm(t.GetStart())), _r(_mm(t.GetEnd()))])))


def dedupe(board, log=print):
    """Remove every track that repeats another of its net on its layer end for end, keeping the
    widest (snap_to_vias added its joining segment again on every pass until build 18, and the
    router laid some twice: build 17 carried 90).  Returns how many it removed."""
    best = {}
    for t in board.GetTracks():
        if t.GetClass() == "PCB_VIA":
            continue
        k = _seg_key(t)
        if k not in best or t.GetWidth() > best[k].GetWidth():
            best[k] = t
    gone = [t for t in board.GetTracks() if t.GetClass() != "PCB_VIA"
            and t.m_Uuid.AsString() != best[_seg_key(t)].m_Uuid.AsString()]
    for t in gone:
        _remove(board, t)
    if gone:
        log("   tidy: %d duplicate track segments removed" % len(gone))
    return len(gone)


def snap_to_vias(board, log=print):
    """Join every track end that lies inside a via of its own net, but off its centre, to the centre by
    a short segment.  The planned fan-out vias stand at exact, off-grid places and the router ends its
    tracks on the 0.1 mm grid inside them, up to 0.2 mm off; KiCad does not count such an end on an
    inner layer as joined, so the track and the via were each "dangling", and the pass below removed
    a via that carried ERR (Response 15).  The segment lies inside the via's own pad, so it cannot
    come near anything; moving the track's end instead dragged it at an angle into its neighbours
    (18 clearance errors) and collapsed short tracks to nothing.  Returns how many it added."""
    vias = {}
    for t in board.GetTracks():
        if t.GetClass() == "PCB_VIA":
            vias.setdefault(t.GetNetCode(), []).append((_mm(t.GetPosition()), pcbnew.ToMM(t.GetWidth(pcbnew.F_Cu)) / 2.0))
    added = 0
    have = {_seg_key(t) for t in board.GetTracks() if t.GetClass() != "PCB_VIA"}
    for t in list(board.GetTracks()):
        if t.GetClass() == "PCB_VIA":
            continue
        for p in (_mm(t.GetStart()), _mm(t.GetEnd())):
            for c, r in vias.get(t.GetNetCode(), []):
                d = math.hypot(p[0] - c[0], p[1] - c[1])
                key = (t.GetNetCode(), t.GetLayer(), tuple(sorted([_r(p), _r(c)])))
                if 0.005 < d <= r + 0.001 and key in have:
                    break                     # joined by an earlier pass (tidy runs again after the refill)
                if 0.005 < d <= r + 0.001:
                    have.add(key)
                    s_ = pcbnew.PCB_TRACK(board)
                    s_.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(p[0]), pcbnew.FromMM(p[1])))
                    s_.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(c[0]), pcbnew.FromMM(c[1])))
                    # no wider than 0.15 mm: a rail's 0.5 mm segment stood out of the via's 0.45 mm pad
                    s_.SetWidth(min(t.GetWidth(), pcbnew.FromMM(0.15)))
                    s_.SetLayer(t.GetLayer())
                    s_.SetNetCode(t.GetNetCode())
                    board.Add(s_)
                    added += 1
                    break
    if added:
        log("   tidy: %d track ends joined to their vias' centres" % added)
    return added



def _near_other(board, seg, layer, net, m):
    """(layout agent 5) Other nets' pads and tracks on `layer` within m mm of seg's box."""
    bb = seg.GetBoundingBox()
    x0, y0 = bb.GetLeft() - pcbnew.FromMM(m), bb.GetTop() - pcbnew.FromMM(m)
    x1, y1 = bb.GetRight() + pcbnew.FromMM(m), bb.GetBottom() + pcbnew.FromMM(m)
    out = []
    items = [p for fp in board.GetFootprints() for p in fp.Pads()] + list(board.GetTracks())
    for o in items:
        if o.GetNetCode() == net or not o.IsOnLayer(layer):
            continue
        ob = o.GetBoundingBox()
        if ob.GetRight() < x0 or ob.GetLeft() > x1 or ob.GetBottom() < y0 or ob.GetTop() > y1:
            continue
        out.append(o)
    return out


def _collides(seg, near, layer, clear=0.155):
    sh = seg.GetEffectiveShape(layer)
    for o in near:
        osh = o.GetEffectiveShape(layer)
        # (layout agent 8, 2026-11-27) the 0.2 mm hole rule where the layer shows only a via's hole (gen/holes.py)
        if sh.Collide(osh.get() if hasattr(osh, "get") else osh, HL.clear_to(o, layer, pcbnew.FromMM(clear))):
            return True
    return False

def join_isolated_pads(board, log=print):
    """Join every SMD pad that no copper of its net reaches (no track end, via or filled zone inside it) to
    the nearest same-net track on its layer, when one passes within REACH of the pad's edge, by a segment
    from the pad's centre (KiCad's connectivity says which pads are isolated).  The router's cells can count a track that runs past a pad as joined to it while
    KiCad, which wants a track's end inside the pad, does not: TX_EN's line passed R227's pad 1 0.05 mm
    clear of it and the DRC said "unconnected" (Response 15).  The dangling-end pass below never sees this:
    the track's own ends are anchored elsewhere.  Returns how many it joined."""
    board.BuildConnectivity()
    conn = board.GetConnectivity()
    tracks_by_net = {}
    for t in board.GetTracks():
        tracks_by_net.setdefault(t.GetNetCode(), []).append(t)
    members = {}
    for fp in board.GetFootprints():
        for pad in fp.Pads():
            members[pad.GetNetCode()] = members.get(pad.GetNetCode(), 0) + 1
    joined = 0
    for fp in board.GetFootprints():
        for pad in fp.Pads():
            net = pad.GetNetCode()
            if net <= 0 or pad.GetAttribute() != pcbnew.PAD_ATTRIB_SMD or members.get(net, 0) < 2:
                continue
            # KiCad's own connectivity decides (a track over a pad counts; the pad's exact shape decides near a
            # corner): isolated means nothing but pads joined to it
            if any(i.GetClass() != "PAD" for i in conn.GetConnectedItems(pad)):
                continue
            layer = pcbnew.F_Cu if pad.IsOnLayer(pcbnew.F_Cu) else pcbnew.B_Cu
            c = _mm(pad.GetPosition())
            bb = pad.GetBoundingBox()
            half = min(pcbnew.ToMM(bb.GetWidth()), pcbnew.ToMM(bb.GetHeight())) / 2.0
            best = None
            for t in tracks_by_net.get(net, []):
                if t.GetClass() == "PCB_VIA" or t.GetLayer() != layer:
                    continue
                d, q = _seg_near(c, _mm(t.GetStart()), _mm(t.GetEnd()))
                if d - half <= REACH and (best is None or d < best[0]):
                    best = (d, q, t)
            if best is None:
                continue
            d, q, t = best
            seg = pcbnew.PCB_TRACK(board)
            seg.SetStart(pad.GetPosition())
            seg.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(q[0]), pcbnew.FromMM(q[1])))
            seg.SetLayer(layer)
            seg.SetNetCode(net)
            # (layout agent 5, 2026-11-26) the join at the line's width, else the widest that clears every other net's
            # copper on its layer by 0.155 mm (gate_final: U106 pad 3's 0.6 mm +5V join came 0.06 mm from pad 4, PG)
            w0 = pcbnew.ToMM(t.GetWidth())
            near = _near_other(board, seg, layer, net, 0.8)
            clear = False
            for w in [w0] + [x for x in (0.5, 0.4, 0.3, 0.25, 0.2, 0.15) if x < w0 - 1e-6]:
                seg.SetWidth(pcbnew.FromMM(w))
                if not _collides(seg, near, layer):
                    clear = True
                    break
            if not clear and _flag("JOIN"):
                _NOT_ADDED.append(seg)
                log("   tidy: NOT joined %s pad %s (%s) to its line %.2f mm away: no width clears its neighbours" % (
                    fp.GetReference(), pad.GetNumber(), pad.GetNetname(), d))
                continue
            board.Add(seg)
            tracks_by_net[net].append(seg)
            joined += 1
            log("   tidy: joined %s pad %s (%s) to its line %.2f mm away%s" % (fp.GetReference(), pad.GetNumber(), pad.GetNetname(), d,
                "" if w == w0 else " (at %.2f mm, clear of its neighbours)" % w))
    return joined


def _covered(board, t, step=0.05):
    """(layout agent 8, 2026-11-27) Does other copper of t's net on t's layer (tracks, pads) hold the whole of t: its centre
    line and both edges, every `step` mm?  Then t adds nothing and can go (la7_c4: a 0.44 mm, 0.15 mm wide +3V3 stub inside
    a 0.25 mm track at U508.5, which KiCad calls dangling and tidy's reach test calls joined)."""
    L, net = t.GetLayer(), t.GetNetCode()
    a, b = _mm(t.GetStart()), _mm(t.GetEnd())
    ln = math.hypot(b[0] - a[0], b[1] - a[1])
    if ln > 2.0:
        return False
    hw = pcbnew.ToMM(t.GetWidth()) / 2.0 - 0.005
    ux, uy = ((b[0] - a[0]) / ln, (b[1] - a[1]) / ln) if ln > 1e-9 else (1.0, 0.0)
    bb = t.GetBoundingBox()
    m = pcbnew.FromMM(0.5)
    others = [o for o in board.GetTracks() if o is not t and o.GetNetCode() == net and o.IsOnLayer(L)
              and o.GetBoundingBox().Intersects(bb)]
    others += [p for fp in board.GetFootprints() for p in fp.Pads() if p.GetNetCode() == net and p.IsOnLayer(L)
               and p.GetBoundingBox().Intersects(bb)]
    if not others:
        return False
    shapes = [o.GetEffectiveShape(L) for o in others]
    n = max(1, int(math.ceil(ln / step)))
    for k in range(n + 1):
        cx, cy = a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n
        for off in (0.0, hw, -hw):
            q = pcbnew.VECTOR2I(pcbnew.FromMM(cx - uy * off), pcbnew.FromMM(cy + ux * off))
            if not any(sh.Collide(q, 0) for sh in shapes):
                return False
    return True


def drop_covered_stubs(board, log=print):
    """A dangling track no longer than it is wide is removed: it lies inside its neighbours' copper, so tidy's own reach
    test calls its end joined, but KiCad calls it dangling (the widening's leftovers, 0.1-0.2 mm, 2026-11-24).  Its
    other end is the only one joined, so nothing comes apart.  Returns how many it removed."""
    n = 0
    for _ in range(6):                            # a removed step can leave the one behind it dangling: again
        board.BuildConnectivity()
        conn = board.GetConnectivity()
        out = []
        for t in board.GetTracks():
            if t.GetClass() == "PCB_VIA" or not conn.TestTrackEndpointDangling(t, False):
                continue
            a, b = _mm(t.GetStart()), _mm(t.GetEnd())
            if _id(t) in _PROTECT:
                continue
            if math.hypot(b[0] - a[0], b[1] - a[1]) <= pcbnew.ToMM(t.GetWidth()) + 1e-6 or _covered(board, t):
                out.append(t)
        for t in out:
            log("   tidy: removed a %.2f mm stub of %s inside its neighbours' copper" % (
                math.hypot(_mm(t.GetEnd())[0] - _mm(t.GetStart())[0], _mm(t.GetEnd())[1] - _mm(t.GetStart())[1]),
                t.GetNetname()))
            _remove(board, t)
        n += len(out)
        if not out:
            break
    return n


def tidy(board, log=print):
    """Joins first, always: a round that joined anything recomputes KiCad's connectivity before
    removing a thing (a via removed before the tracks that nearly reached it were joined took the
    whole path with it, Response 14's first run).  Then dead stubs, then vias touching nothing."""
    joined = removed = 0
    guard, held = _flag("GUARD"), _flag("JOIN")
    snap_to_vias(board, log)
    if guard:
        base = pad_pieces(board)          # (TIDY_GUARD) no removal from here may leave a net in more pieces than this
    k0 = len(_KEEP)
    removed += merge_close_vias(board, max_move=0.15, log=log)
    removed += dedupe(board, log)
    joined += join_isolated_pads(board, log)
    removed += drop_covered_stubs(board, log)
    if guard:
        removed -= _undo_splits(board, base, k0, log, "merging vias, removing duplicates and covered stubs")
    for _ in range(8):
        k0 = len(_KEEP)
        trims = []
        board.BuildConnectivity()
        conn = board.GetConnectivity()
        pads, zones = {}, {}
        for fp in board.GetFootprints():
            for pad in fp.Pads():
                pads.setdefault(pad.GetNetCode(), []).append(pad)
        for z in board.Zones():
            zones.setdefault(z.GetNetCode(), []).append(z)
        dangling = [t for t in board.GetTracks() if conn.TestTrackEndpointDangling(t, False)]
        if not dangling:
            break
        tracks = [t for t in dangling if t.GetClass() != "PCB_VIA"]
        vias = [t for t in dangling if t.GetClass() == "PCB_VIA"]
        stubs = []
        joins = 0
        for t in tracks:
            net, layer = t.GetNetCode(), t.GetLayer()
            ends = [_mm(t.GetStart()), _mm(t.GetEnd())]
            free = [e for e in ends if not _touches(board, t, e, layer, net, pads, zones)]
            if not free:
                continue
            w = pcbnew.ToMM(t.GetWidth())
            done = False
            for e in free:
                q = _nearest(board, t, e, layer, net, pads)
                if q is not None and _seg_near(q, ends[0], ends[1])[0] <= w / 2.0 + 0.001:
                    q = None                                   # back along the stub itself: nothing new in reach
                if held and q is not None and math.hypot(q[0] - e[0], q[1] - e[1]) > REACH + 1e-3:
                    raise AssertionError("tidy: a join of %s from (%.2f, %.2f) to (%.2f, %.2f) is longer than REACH" % (
                        t.GetNetname(), e[0], e[1], q[0], q[1]))
                if q is not None and math.hypot(q[0] - e[0], q[1] - e[1]) > 1e-4:
                    s = pcbnew.PCB_TRACK(board)
                    s.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(e[0]), pcbnew.FromMM(e[1])))
                    s.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(q[0]), pcbnew.FromMM(q[1])))
                    s.SetWidth(t.GetWidth())
                    s.SetLayer(layer)
                    s.SetNetCode(net)
                    if held and not join_clear(board, s, layer, net):
                        _NOT_ADDED.append(s)      # (never added; kept referenced all the same)
                        log("   tidy: NOT joined %s at (%.2f, %.2f) to (%.2f, %.2f): another net within %.2f mm" % (
                            t.GetNetname(), e[0], e[1], q[0], q[1], CLEAR))
                        continue
                    board.Add(s)
                    joins += 1
                    done = True
                    log("   tidy: joined %s at (%.2f, %.2f) to (%.2f, %.2f)" % (t.GetNetname(), e[0], e[1], q[0], q[1]))
            if not done:
                stubs.append((t, ends, len(free)))
        joined += joins
        if joins:
            continue                                           # recompute before removing anything
        for t, ends, nfree in stubs:
            length = math.hypot(ends[1][0] - ends[0][0], ends[1][1] - ends[0][1])
            if nfree == 1:
                # trim, do not remove: walk in from the free end to the first point where other copper
                # touches the stub (a line may meet it mid-length, Response 14's LOOP_HOLD); remove it
                # only when nothing does short of its anchored end
                net, layer = t.GetNetCode(), t.GetLayer()
                fe = ends[0] if not _touches(board, t, ends[0], layer, net, pads, zones) else ends[1]
                ae = ends[1] if fe is ends[0] else ends[0]
                steps = max(2, int(length / 0.025))
                cut = None
                for k in range(1, steps):
                    f = k / float(steps)
                    pt = (fe[0] + (ae[0] - fe[0]) * f, fe[1] + (ae[1] - fe[1]) * f)
                    if _touches(board, t, pt, layer, net, pads, zones):
                        cut = pt
                        break
                if cut is not None and math.hypot(cut[0] - ae[0], cut[1] - ae[1]) > 0.01 and _id(t) not in _PROTECT:
                    vp = pcbnew.VECTOR2I(pcbnew.FromMM(cut[0]), pcbnew.FromMM(cut[1]))
                    trims.append((t, t.GetNetCode(), pcbnew.VECTOR2I(t.GetStart()), pcbnew.VECTOR2I(t.GetEnd())))
                    if fe == _mm(t.GetStart()):
                        t.SetStart(vp)
                    else:
                        t.SetEnd(vp)
                    log("   tidy: trimmed a stub of %s back to (%.2f, %.2f)" % (t.GetNetname(), cut[0], cut[1]))
                    removed += 1
                    continue
            if length < STUB or nfree == 2:
                if _remove(board, t):
                    log("   tidy: removed a %.2f mm dead stub of %s" % (length, t.GetNetname()))
                    removed += 1
        if guard and stubs:
            removed -= _undo_splits(board, base, k0, log, "removing and trimming dead stubs", trims)
        if stubs and (not guard or len(_KEEP) > k0):
            continue                                           # vias only once no stub is left to settle
        k1 = len(_KEEP)
        for v in vias:
            if _remove(board, v):
                log("   tidy: removed a dangling via of %s at (%.2f, %.2f)" % ((v.GetNetname(),) + _mm(v.GetPosition())))
                removed += 1
        if guard and len(_KEEP) > k1:
            removed -= _undo_splits(board, base, k1, log, "removing dangling vias")
        if guard and len(_KEEP) == k0:
            break                                              # nothing more came off (what is left is protected)
    return joined, removed


def stitch_islands(board, net_name="GND", via_d=0.45, drill=0.25, clear=0.2, step=0.2, log=print):
    """A ground via in every island of a ground fill (top, In2 or bottom) that holds a ground pad but no via and no
    plated hole: such an island joins its pads to nothing (2026-11-24, the rev B routes: the op-amp's ground pin, the
    cold end's INA3221 and INA paddles, each in a pocket of fill its neighbours' lines had cut off).  The via goes at
    the first point of a 0.2 mm grid in the island that keeps `clear` from every other net's copper on every layer and
    from every hole, and lies inside the island by its own radius.  Run after a fill; fill again if it added any.
    Returns how many it added."""
    gnd = board.GetNetInfo().GetNetItem(net_name)
    if gnd is None:
        return 0
    code = gnd.GetNetCode()
    cu = [pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu]
    vias = [t for t in board.GetTracks() if t.GetClass() == "PCB_VIA"]
    pads = [p for fp in board.GetFootprints() for p in fp.Pads()]
    holes = [(v.GetPosition(), v.GetDrillValue()) for v in vias] + \
            [(p.GetPosition(), max(p.GetDrillSize().x, p.GetDrillSize().y)) for p in pads if p.GetDrillSize().x > 0]
    others_t = [t for t in board.GetTracks() if t.GetNetCode() != code]
    others_p = [p for p in pads if p.GetNetCode() != code]
    others_z = [z for z in board.Zones() if z.GetNetCode() != code and not z.GetIsRuleArea()]
    rv = pcbnew.FromMM(via_d / 2)
    acc = pcbnew.FromMM(via_d / 2 + clear)

    def free(pt):
        for t in others_t:
            if t.HitTest(pt, acc):
                return False
        for p in others_p:
            if p.HitTest(pt, acc):
                return False
        for z in others_z:
            for L in z.GetLayerSet().Seq():
                if L in cu and z.HitTestFilledArea(L, pt, acc):
                    return False
        for h, d in holes:
            if (h - pt).EuclideanNorm() < pcbnew.FromMM(drill / 2 + 0.25) + d / 2:
                return False
        return True

    added = 0
    for z in list(board.Zones()):
        if z.GetNetCode() != code or z.GetIsRuleArea():
            continue
        for L in z.GetLayerSet().Seq():
            if L not in (pcbnew.F_Cu, pcbnew.In2_Cu, pcbnew.B_Cu):
                continue
            fill = z.GetFilledPolysList(L)
            for i in range(fill.OutlineCount()):
                if any(fill.Contains(v.GetPosition(), i) for v in vias if v.GetNetCode() == code):
                    continue
                mine = [p for p in pads if p.GetNetCode() == code and p.IsOnLayer(L) and fill.Contains(p.GetPosition(), i)]
                if not mine or any(p.GetDrillSize().x > 0 for p in mine):
                    continue                                   # no pad to serve, or a plated hole joins it already
                bb = fill.Outline(i).BBox()
                spot = None
                n = pcbnew.FromMM(step)
                y = bb.GetY() + rv
                while y < bb.GetBottom() - rv and spot is None:
                    x = bb.GetX() + rv
                    while x < bb.GetRight() - rv:
                        pt = pcbnew.VECTOR2I(int(x), int(y))
                        if fill.Contains(pt, i) and all(fill.Contains(pt + pcbnew.VECTOR2I(dx, dy), i)
                                                        for dx, dy in ((rv, 0), (-rv, 0), (0, rv), (0, -rv))) and free(pt):
                            spot = pt
                            break
                        x += n
                    y += n
                if spot is None:
                    log("   tidy: no room for a stitching via in the %s island at %s (pads %s)" % (
                        board.GetLayerName(L), _mm(bb.Centre()), " ".join(p.GetParentFootprint().GetReference() + "." + p.GetNumber() for p in mine[:4])))
                    continue
                v = pcbnew.PCB_VIA(board)
                v.SetPosition(spot)
                v.SetWidth(pcbnew.FromMM(via_d))
                v.SetDrill(pcbnew.FromMM(drill))
                v.SetNetCode(code)
                board.Add(v)
                vias.append(v)
                holes.append((spot, pcbnew.FromMM(drill)))
                added += 1
                log("   tidy: a stitching via in the %s island of %s at (%.2f, %.2f)" % (
                    board.GetLayerName(L), " ".join(p.GetParentFootprint().GetReference() + "." + p.GetNumber() for p in mine[:3]),
                    *_mm(spot)))
    return added


def merge_close_vias(board, min_gap=0.25, max_move=0.15, log=print):
    """(Only for vias at most `max_move` apart: a 0.28 mm move of HEAT3_I's track ends made a clearance error.  The
    router keeps a net's new vias off its own, routing.own_via_guard, but one path can still change layer twice a cell
    apart: HEAT1_I's and R509's 0.1 mm via pairs, 2026-11-24.)  Two vias of one net whose holes come nearer than `min_gap` (the rules' hole-to-hole) become one: the tracks that
    end at the second end at the first instead (2026-11-24: two of the router's joins of one net, each dropping its
    via a cell from the other's, left +5V and HEAT3_I via pairs 0.0-0.03 mm apart, hole to hole).  Run after
    snap_to_vias (track ends at via centres).  It removes vias through proxies fetched after the tracks were moved:
    removing through the first list's broke SWIG's type table (GetTracks failed after).  Returns how many it removed."""
    vias = [(t.GetNetCode(), t.GetPosition().x, t.GetPosition().y, t.GetDrillValue(), t)
            for t in board.GetTracks() if t.GetClass() == "PCB_VIA"]
    by_net = {}
    for v in vias:
        if v[0] > 0:
            by_net.setdefault(v[0], []).append(v)
    gap = pcbnew.FromMM(min_gap)
    tol = pcbnew.FromMM(0.01)
    drop, moves = [], []                              # vias to remove; (net, from xy, to xy) for the track ends
    dedup = _flag("DEDUP")
    twins, drop_ids = set(), set()                    # (TIDY_DEDUP) uuids: exact twins; the merged vias themselves
    ttol = pcbnew.FromMM(TWIN_TOL)
    for net, vs in by_net.items():
        gone = set()
        for i, (_, ax, ay, ad, _a) in enumerate(vs):
            if i in gone:
                continue
            grp = [_a]                                # (TIDY_DEDUP) _a and its exact twins
            for j in range(i + 1, len(vs)):
                if j in gone:
                    continue
                _, bx, by, bd, bobj = vs[j]
                if dedup and abs(ax - bx) <= ttol and abs(ay - by) <= ttol and ad == bd \
                        and _a.GetWidth(_a.TopLayer()) == bobj.GetWidth(bobj.TopLayer()) \
                        and (_a.TopLayer(), _a.BottomLayer()) == (bobj.TopLayer(), bobj.BottomLayer()):
                    gone.add(j)
                    grp.append(bobj)
                    continue
                d = math.hypot(ax - bx, ay - by)
                if d >= (ad + bd) / 2 + gap or d > pcbnew.FromMM(max_move):
                    continue
                gone.add(j)
                drop.append((net, bx, by))
                drop_ids.add(_id(bobj))
                moves.append((net, (bx, by), (ax, ay)))
                log("   tidy: merged a %s via at (%.2f, %.2f) into the one at (%.2f, %.2f)" % (
                    bobj.GetNetname(), pcbnew.ToMM(bx), pcbnew.ToMM(by), pcbnew.ToMM(ax), pcbnew.ToMM(ay)))
            if len(grp) > 1:
                kept = max(grp, key=lambda o: _id(o) in _PROTECT)     # a protected one, else the first: the same via
                twins |= {_id(o) for o in grp if _id(o) != _id(kept)}
                log("   tidy: a %s via at (%.3f, %.3f) stood on %d exact twin(s): one kept" % (
                    _a.GetNetname(), pcbnew.ToMM(ax), pcbnew.ToMM(ay), len(grp) - 1))
    if twins:
        for v in [t for t in board.GetTracks() if t.GetClass() == "PCB_VIA" and _id(t) in twins]:
            _remove(board, v)
    if not drop:
        return len(twins)
    for t in board.GetTracks():
        if t.GetClass() == "PCB_VIA":
            continue
        for net, (bx, by), (ax, ay) in moves:
            if t.GetNetCode() != net:
                continue
            sx, sy, ex, ey = t.GetStart().x, t.GetStart().y, t.GetEnd().x, t.GetEnd().y
            if math.hypot(sx - bx, sy - by) < tol:
                t.SetStart(pcbnew.VECTOR2I(int(ax), int(ay)))
            if math.hypot(ex - bx, ey - by) < tol:
                t.SetEnd(pcbnew.VECTOR2I(int(ax), int(ay)))
    drop = set(drop)
    for v in [t for t in board.GetTracks() if t.GetClass() == "PCB_VIA"]:     # fresh proxies: older ones went stale
        # (TIDY_DEDUP) the merged via itself, by its id: by (net, x, y) a via merged into one at its own point took both
        if (_id(v) in drop_ids) if dedup else ((v.GetNetCode(), v.GetPosition().x, v.GetPosition().y) in drop):
            _remove(board, v)
    for t in [t for t in board.GetTracks() if t.GetClass() != "PCB_VIA"]:     # the tracks that joined the pair: no length now
        if t.GetStart().x == t.GetEnd().x and t.GetStart().y == t.GetEnd().y:
            _remove(board, t)
    return len(drop) + len(twins)
