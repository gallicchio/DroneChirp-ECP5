"""Rip-and-rework on the frozen board (DroneChirp-ECP5 step 5, HANDOFF_ROUTING §18.0 / §19; ported by ECP5 layout agent
12 from the pod's gen/rework.py, 2026-12-01):  `python3 gen/board.py --rework SRC [--rip NET,NET,...]`.

A full build re-routes every net to change a few.  The rework instead:
1. builds the board exactly as a full build does up to the router (the frozen placement, the planned lanes, the rail
   plan, fan-outs, keep-outs, pours): the new plan, with whatever it now adds;
2. takes the router's copper of SRC (a routed board: every track and via that the plan did not lay) and puts it back
   item for item, as the router's (so negotiation may rip it up), except
   - the nets named with --rip (a pair's partner is added: name either leg), and
   - any item that now meets the new plan's copper (a new planned line, a part moved): the grid's own test, each
     imported item's centre-line cells against the new copper's clearance for its width class, then pcbnew's exact
     shape test;
   a planned item of any other net that SRC no longer has (the old flow's prune, tidy and widening took it out) is
   taken out here too, so every other net is copper for copper what SRC had;
3. routes what is left in pieces with the full build's own order and widths (routes.autoroute).
The refill after it (tune, silk, fill, tidy) is the full build's.  Each step's SRC, --rip list and result md5 go in the
tracked recipe, tools/route_rework_recipe.json (tools/route_rework.sh runs one step and records it).  At most 15 nets a
step (the method's rule).
"""
import json, math, os, time
import pcbnew
import router as RR
import routing as RT

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

AUGMENT = {"GND"}           # nets whose new planned copper is added to SRC's (the decoupling's ground vias), not
#                             in place of it
# (pod agent 24, 2026-12-18, E8) DRONECHIRP_REWORK_SRC_COPPER=1: a planned item SRC lacks (its prune, tidy, widening or
# negotiate changed or took it out) is taken out, as this docstring's step 2 says, unless its net is ripped, is ground
# (AUGMENT) or is a planned lane's (gen/lanes.json): every other net is copper for copper what SRC had.  Off (0), every
# planned item before plan_end is new copper (kept), and plan_end is set just before autoroute, so the fan-outs, pad
# vias, local nets and rail plan the old flow had pruned or widened all come back and push SRC's router items of other
# nets out: on rp18 seed 4 (E8 step r1, 15 nets named) 104 more nets lost items and 189 were in pieces before routing
# (s4 had 109); the step ended at 120 in pieces against s4's 110 (the pod sets plan_end before its fan-outs)
SRC_COPPER = os.environ.get("DRONECHIRP_REWORK_SRC_COPPER", "0") == "1"


def _key_track(L, a, b, w):
    p, q = (round(a[0], 3), round(a[1], 3)), (round(b[0], 3), round(b[1], 3))
    if q < p:
        p, q = q, p
    return ("t", L, p, q, round(w, 3))


def _key_via(x, y):
    return ("v", round(x, 3), round(y, 3))


def _short(n):
    return n.split("/")[-1]


def _exact_out(R, new_items, met, log, clear=0.15):
    """Kill every routed (imported) track or via that comes within `clear` of a new item's copper of another net
    (pcbnew's own shape test, on each copper layer both are on).  Returns how many."""
    news = [R.items[i] for i in new_items if R.items[i].obj is not None and R.items[i].what != "dead"]
    # the new pads too (moved or new parts: their pad items carry no pcbnew object; use the footprints' pads)
    moved_refs = {R.items[i].what.split(".")[0] for i in new_items if "." in R.items[i].what}
    pads = [p for fp in R.board.GetFootprints() if fp.GetReference() in moved_refs for p in fp.Pads()]
    buckets = {}

    def put(obj, net):
        bb = obj.GetBoundingBox()
        for cx in range(int(bb.GetX() // 1000000), int(bb.GetRight() // 1000000) + 1):
            for cy in range(int(bb.GetY() // 1000000), int(bb.GetBottom() // 1000000) + 1):
                buckets.setdefault((cx, cy), []).append((obj, net))
    for it in news:
        put(it.obj, it.net)
    for p in pads:
        put(p, p.GetNetname())
    cl = pcbnew.FromMM(clear) - 1000                  # (1 um under the rule: round-off)
    layers = list(R.board.GetEnabledLayers().CuStack())
    n = 0
    for i, it in enumerate(R.items):
        if not it.routed or it.obj is None or it.what == "dead":
            continue
        o = it.obj
        bb = o.GetBoundingBox()
        hit = False
        seen = set()
        for cx in range(int((bb.GetX() - cl) // 1000000), int((bb.GetRight() + cl) // 1000000) + 1):
            for cy in range(int((bb.GetY() - cl) // 1000000), int((bb.GetBottom() + cl) // 1000000) + 1):
                for other, onet in buckets.get((cx, cy), ()):
                    if onet == it.net or id(other) in seen:
                        continue
                    seen.add(id(other))
                    for L in layers:
                        if o.IsOnLayer(L) and other.IsOnLayer(L) and \
                                o.GetEffectiveShape(L).Collide(other.GetEffectiveShape(L), cl):
                            hit = True
                            break
                    if hit:
                        break
                if hit:
                    break
            if hit:
                break
        if hit:
            R._kill(i)
            if it.net != "GND":                  # (a ground via or track just goes: the fills join the rest)
                met.add(it.net)
            n += 1
    if n:
        log("rework: %d imported items within %.2f mm of new copper (exact test) left out" % (n, clear))
    return n


def run(R, pads, src, rip_names, log=print):
    """Import SRC's router copper into R (the planned board).  Returns the set of nets left to route (full names)."""
    t0 = time.time()
    B, P = R.B, R.P
    full = {}
    for name in R.nets:
        full.setdefault(_short(name), name)
    import routes as RS
    rip = set()
    names = [n for n in rip_names if n]
    for n in list(names):                         # a pair's partner (name either leg)
        for a_, b_ in (("_P", "_N"), ("_N", "_P"), ("P)", "N)"), ("N)", "P)")):
            if n.endswith(a_):
                names.append(n[:-len(a_)] + b_)
    if len(set(names)) > 30:
        log("rework: %d nets named: the method's rule is 15 or fewer a step (pairs count once)" % len(set(names)))
    for n in names:
        if n in full:
            rip.add(full[n])
        elif n:
            log("rework: no net %s" % n)
    # the plan's copper: tracks and vias with a pcbnew object
    planned = {}
    for i, it in enumerate(R.items):
        if it.obj is None or not it.seg or it.what == "dead":
            continue
        if it.seg[0] == "via":
            k = (it.net, _key_via(it.seg[1], it.seg[2]))
        else:
            L, a, b, w = it.seg
            k = (it.net, _key_track(L, a, b, w))
        planned.setdefault(k, []).append(i)
    sb = pcbnew.LoadBoard(src)
    # pads that moved since SRC: their nets are re-routed, their new copper is checked against
    # (every pad of a number, as a set: a footprint may have several pads of one number, or unnumbered ones)
    def pad_sets(board):
        out = {}
        for fp in board.GetFootprints():
            for p in fp.Pads():
                x, y = B(p.GetPosition())
                out.setdefault((fp.GetReference(), p.GetNumber()), set()).add((round(x, 3), round(y, 3)))
        return out
    src_pad, new_pad = pad_sets(sb), pad_sets(R.board)
    moved = sorted(k for k, xy in new_pad.items() if src_pad.get(k) != xy)
    for k in moved:
        n = pads.net.get(k)
        if n and _short(n) not in AUGMENT:          # (a ground pad that moved: its copper is checked item by item)
            rip.add(n)
    if moved:
        log("rework: %d pads moved or new since SRC: %s" % (len(moved), " ".join("%s.%s" % k for k in moved[:30])))
    # SRC's copper
    srcs, matched = [], set()
    for t in sb.GetTracks():
        net = t.GetNetname()
        if t.GetClass() == "PCB_VIA":
            x, y = B(t.GetPosition())
            k = (net, _key_via(x, y))
            if k in planned:
                matched.add(k)
                continue
            srcs.append((net, ("via", x, y, pcbnew.ToMM(t.GetWidth(pcbnew.F_Cu)), pcbnew.ToMM(t.GetDrillValue()))))
        else:
            if t.GetLayer() not in RT.LIDX:
                log("rework: a track of %s on %s is not on a routing layer: left out" % (net, t.GetLayerName()))
                continue
            L = RT.LIDX[t.GetLayer()]
            a, b, w = B(t.GetStart()), B(t.GetEnd()), pcbnew.ToMM(t.GetWidth())
            if t.GetClass() == "PCB_ARC":
                log("rework: an arc of %s: left out" % net)
                continue
            k = (net, _key_track(L, a, b, w))
            if k in planned:
                matched.add(k)
                continue
            srcs.append((net, ("track", L, a, b, w)))
    # the plan's copper that SRC lacks: new (kept: a ripped net's, or a moved pad's) or taken out by the old flow
    new_items, killed = [], 0
    lane_nets = set()
    if SRC_COPPER:
        try:
            for ln in json.load(open(RS.LANES_FILE)).get("lanes", []):
                lane_nets.update(x for x in (ln.get("pair") or [ln.get("net")]) if x)
        except (OSError, ValueError, AttributeError) as e:
            raise SystemExit("rework: DRONECHIRP_REWORK_SRC_COPPER=1 but the lanes can't be read (%s): no lane "
                             "net would keep its planned copper" % e)
    for k, ids in planned.items():
        if k in matched:
            continue
        for i in ids:
            if R.items[i].net in rip or _short(R.items[i].net) in AUGMENT or (
                    i < getattr(R, "plan_end", 0) and (not SRC_COPPER or _short(R.items[i].net) in lane_nets)):
                new_items.append(i)              # (a ripped net's, ground's, or the plan's own: new copper)
            else:
                R._kill(i)
                killed += 1
    for k in moved:
        new_items += [i for i in R.by_net.get(pads.net.get(k, ""), []) if R.items[i].what == "%s.%s" % k]
    rip.discard("GND")
    # a ripped net's pours are new copper too (a power net's new pour: what crosses it is routed again)
    new_items += [i for n in rip for i in R.by_net.get(n, []) if R.items[i].what == "zone"]
    # the new copper's clearance cells, by (layer, class), with its net
    block = {}
    for i in new_items:
        it = R.items[i]
        for key, cells in it.stamp.items():
            d = block.setdefault(key, {})
            for c in cells:
                d.setdefault(c, set()).add(it.net)
    g = R.g

    why = {}

    def meets(net, cu):
        if cu[0] == "via":
            _, x, y, size, drill = cu
            cells = g._disc(x, y, 0.0) or [g.k(x, y)]
            keys = [(L, "via") for L in range(RR.NL)]
        else:
            _, L, a, b, w = cu
            cells = g.shape_cells(("seg", a[0], a[1], b[0], b[1], 0.0), 0.0)
            keys = [(L, RR.width_class(w))]
        for key in keys:
            d = block.get(key)
            if not d:
                continue
            for c in cells:
                owners = d.get(c)
                if owners and (owners - {net}):
                    x, y = g.pos(c)
                    why.setdefault(net, "%s at (%.1f, %.1f) on %s" % (_short(sorted(owners - {net})[0]), x, y,
                                                                     RR.LAYERS[key[0]]))
                    return True
        return False
    met, gnd_out = set(), 0
    skip = set()
    # a ground via of SRC's beside a new planned ground via (a fan-out via moved by the new copper): the new one stays
    new_gnd = [R.items[i].seg[1:3] for i in new_items if _short(R.items[i].net) == "GND" and R.items[i].seg
               and R.items[i].seg[0] == "via"]
    for j, (net, cu) in enumerate(srcs):
        if _short(net) == "GND" and cu[0] == "via" and any(math.hypot(cu[1] - x, cu[2] - y) < 0.55 for x, y in new_gnd):
            skip.add(j)
            gnd_out += 1
    for j, (net, cu) in enumerate(srcs):
        if j in skip or net in rip or not meets(net, cu):
            continue
        # only the items that meet the new copper are left out (2026-11-26: ripping the whole net, a long signal met by
        # a new capacitor's via 40 mm away had to be routed again from J1, where the pairs now leave, and was walled
        # in there); the router joins what is left of the net round the new copper, prune and sweep tidy the stubs
        skip.add(j)
        if net == "GND":
            gnd_out += 1
        else:
            met.add(net)
    n_in = 0
    for j, (net, cu) in enumerate(srcs):
        if net in rip or net not in R.nets or j in skip:
            continue
        if cu[0] == "via":
            _, x, y, size, drill = cu
            R.via(net, x, y, size=(size, drill))
        else:
            _, L, a, b, w = cu
            R.track(net, L, a, b, w)
        R.items[-1].routed = True
        n_in += 1
    # and exactly, by pcbnew's shapes: an imported item that comes within the rules' clearance of a new planned item
    # of another net goes too (2026-11-26: the grid's test had let an imported In3 track run 0.15 mm from a new
    # decoupling capacitor's ground via: a short)
    n_exact = _exact_out(R, new_items, met, log)
    left = {n for n in R.by_net if not n.startswith("<") and n != "GND" and R.unrouted(n)}
    extra = left - rip
    log("rework: from %s: %d of the router's items put back, %d planned items matched, %d planned items SRC had taken "
        "out removed; ripped: %d named; %d nets with items meeting the new copper, those items left out (%s), %d ground items left out; %d nets in pieces now%s "
        "(%.0f s)" % (
            os.path.basename(src), n_in, len(matched), killed, len(rip), len(met),
            " ".join(sorted(_short(n) for n in met)) or "none", gnd_out, len(left),
            ("; not ripped yet in pieces: " + " ".join(sorted(_short(n) for n in extra))) if extra else "", time.time() - t0))
    for n in sorted(met):
        log("   rework: %s meets %s" % (_short(n), why.get(n, "?")))
    if os.environ.get("DRONECHIRP_REWORK_SNAPSHOT"):   # the board as imported, before anything is routed
        R.board.Save(os.environ["DRONECHIRP_REWORK_SNAPSHOT"])
    R.rework_ripped = sorted(rip | extra)
    R.rework_named = sorted(rip)       # (pod agent 24, 2026-12-18, E10) the nets the step names: routes.walled_step's set
    R.rework_met = sorted(met)
    return rip | extra
