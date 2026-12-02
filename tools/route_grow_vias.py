"""(Layout agent 11's gates helper, 2026-12-01; audit row B14) Grow the 0.30/0.15 mm vias to 0.45/0.25 mm wherever the
copper round them allows it on every layer, after the routing is closed (as routing.Router.fatten widens tracks):

    KiCad python: tools/route_grow_vias.py IN.kicad_pcb OUT.kicad_pcb [--report OUT.json] [--keep FILE] [--no-fill]
                  [--no-pour-rule]

A via stays 0.30/0.15 when it is
  - a BGA escape (inside a BGA_FANOUT rule area) or a via in a pad of its own net (left alone by rule),
  - a fast net's via (gen/antipads.fast_nets: its antipads and S4's via models are for the via as laid),
  - too near other copper for the larger pad or drill, tested exactly against every other via (hole to hole, pad to
    pad), every other net's track on every layer (the grown pad is taken to stand on every layer, which also covers
    the hole clearance where it does not), every other net's pad (KiCad's own shape test), every drilled pad's hole and
    the board's edge; each at the larger of the two items' own clearances (the net classes') plus MARGIN,
  - in or within POUR_NEAR of another net's pour on any layer (a supply's fill backs off the larger via and a neck of
    it can part; the ground planes and fills are not counted),
  - too near an In2 50 ohm line or coupled leg of another net for its larger drill (gen/fastvia.in2_keep: the plane's
    hole round a 0.25 mm drill reaches 0.05 mm further; tools/launch_check.py --in2), unless it is a ground via,
  - too near an RF or DIFF class track on F or B for the same reason (launch_check --outer-ref: the plane under the
    track and across its gap), unless it is a ground via,
  - named in --keep FILE (one "x y" a line, board file mm: the vias a DRC run named after an earlier pass).
(--no-pour-rule: the pour test off; then run DRC and name the vias beside any new unconnected item in --keep: on
la10_k2/s2 that grows 272 where the pour rule grows 97.)
The ground vias are taken first, then the rails', then the signals', and each is tested against its neighbours as they then stand (grown or not), so two
small vias side by side are not both grown into each other.  The zones are refilled (--no-fill: not) and the report
lists how many grew, by net kind, and why each of the rest stays.  DRC before and after is the proof (tools/pcb_check.py
--board): this tool's tests are meant to be exact, and a via a later DRC still names goes into --keep.
"""
import json, math, os, sys
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path[:0] = [os.path.join(ROOT, "gen"), os.path.join(ROOT, "tools")]
import pcbnew
import antipads
import routes, bga                 # (imported before the board is loaded: importing them after it crashed KiCad 10)
import fastvia as FV

SMALL, BIG = (0.30, 0.15), (0.45, 0.25)
MARGIN = 0.006                     # mm over every clearance (nm rounding, the fill's arcs)
H2H = 0.25                         # hole to hole (gen/holes.py, the rules' minimum)
EDGE = 0.30                        # copper to the board's edge (router.Grid's edge_clear)
POUR_NEAR = 0.60                   # mm: a via this near another net's pour stays (hole 0.125 + 0.2 clearance + a 0.25 web)
OUTER_GAP = {"RF": 0.25, "DIFF": 0.20}     # launch_check.OUTER_REF_GAP
mm = pcbnew.ToMM


def pt_seg(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 < 1e-12 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L2))
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


def main(argv):
    args = [a for a in argv[1:] if not a.startswith("--")]
    opt = lambda k: argv[argv.index(k) + 1] if k in argv else None
    args = [a for a in args if a not in (opt("--report"), opt("--keep"))]
    src, dst = args[:2]
    keep_xy = []
    if opt("--keep"):
        keep_xy = [tuple(map(float, ln.split()[:2])) for ln in open(opt("--keep")) if ln.strip() and not ln.startswith("#")]
    b = pcbnew.LoadBoard(src)
    short = lambda n: n.split("/")[-1]
    fast = {short(n) for n in antipads.fast_nets(b)}
    cu = [b.GetLayerID(n) for n in antipads.STACK]
    name_of = {lid: b.GetLayerName(lid) for lid in cu}
    # the net classes of launch_check --outer-ref (the project file beside the board, else build/netclasses.json)
    import fnmatch
    pats = []
    pro = os.path.splitext(src)[0] + ".kicad_pro"
    try:
        pats = [(e["pattern"], e["netclass"]) for e in json.load(open(pro))["net_settings"]["netclass_patterns"]
                if e.get("netclass") in OUTER_GAP]
    except Exception:
        try:
            nc = json.load(open(os.path.join(ROOT, "build", "netclasses.json")))
            pats = [(n, c) for c in OUTER_GAP for n in nc.get(c, [])]
        except Exception:
            pats = []
    exact = {p: c for p, c in pats if not any(ch in p for ch in "*?[")}
    wild = [(p, c) for p, c in pats if any(ch in p for ch in "*?[")]
    cls_cache = {}

    def cls(net):
        if net not in cls_cache:
            c = exact.get(net) or exact.get(short(net))
            if c is None:
                for p, c2 in wild:
                    if fnmatch.fnmatchcase(net, p) or fnmatch.fnmatchcase(short(net), p):
                        c = c2
                        break
            cls_cache[net] = c
        return cls_cache[net]
    clr_cache = {}

    def clr(item):
        """the item's own clearance (its net class's), mm"""
        net = item.GetNetname()
        if net not in clr_cache:
            try:
                clr_cache[net] = max(0.15, mm(item.GetOwnClearance(pcbnew.F_Cu)))
            except Exception:
                clr_cache[net] = 0.15
        return clr_cache[net]
    # ---- the board's copper, bucketed by 1 mm ------------------------------------------------------------------
    vias, tracks, pads = [], [], []
    for t in b.GetTracks():
        c = t.GetClass()
        if c == "PCB_VIA":
            p = t.GetPosition()
            vias.append(dict(o=t, x=mm(p.x), y=mm(p.y), d=mm(t.GetWidth(pcbnew.F_Cu)), h=mm(t.GetDrillValue()),
                             net=t.GetNetname(), clr=clr(t)))
        elif c == "PCB_TRACK":
            s, e = t.GetStart(), t.GetEnd()
            tracks.append((b.GetLayerName(t.GetLayer()), (mm(s.x), mm(s.y)), (mm(e.x), mm(e.y)), mm(t.GetWidth()),
                           t.GetNetname(), clr(t)))
    for fp in b.GetFootprints():
        for p in fp.Pads():
            q = p.GetPosition()
            bb = p.GetBoundingBox()
            pads.append(dict(o=p, x=mm(q.x), y=mm(q.y), r=max(mm(bb.GetWidth()), mm(bb.GetHeight())) / 2 + 0.05,
                             net=p.GetNetname(), clr=clr(p),
                             hole=max(mm(p.GetDrillSize().x), mm(p.GetDrillSize().y)),
                             layers=[lid for lid in cu if p.IsOnLayer(lid)], ref="%s.%s" % (fp.GetReference(), p.GetNumber())))

    def buckets(items, box):
        out = {}
        for it in items:
            x0, y0, x1, y1 = box(it)
            for i in range(int(math.floor(x0)), int(math.floor(x1)) + 1):
                for j in range(int(math.floor(y0)), int(math.floor(y1)) + 1):
                    out.setdefault((i, j), []).append(it)
        return out
    vb = buckets(vias, lambda v: (v["x"], v["y"], v["x"], v["y"]))
    tb = buckets(tracks, lambda t: (min(t[1][0], t[2][0]) - t[3] / 2, min(t[1][1], t[2][1]) - t[3] / 2,
                                    max(t[1][0], t[2][0]) + t[3] / 2, max(t[1][1], t[2][1]) + t[3] / 2))
    pb = buckets(pads, lambda p: (p["x"] - p["r"], p["y"] - p["r"], p["x"] + p["r"], p["y"] + p["r"]))

    def near(bk, x, y, r):
        seen, out = set(), []
        for i in range(int(math.floor(x - r)), int(math.floor(x + r)) + 1):
            for j in range(int(math.floor(y - r)), int(math.floor(y + r)) + 1):
                for it in bk.get((i, j), ()):
                    if id(it) not in seen:
                        seen.add(id(it))
                        out.append(it)
        return out
    fan = [z.Outline() for z in b.Zones() if z.GetIsRuleArea() and z.GetZoneName() == "BGA_FANOUT"]
    outline = pcbnew.SHAPE_POLY_SET()
    try:
        try:
            have_edge = bool(b.GetBoardPolygonOutlines(outline, True))     # (KiCad 10: aInferOutlineIfNecessary)
        except TypeError:
            have_edge = bool(b.GetBoardPolygonOutlines(outline))
    except Exception as ex:                       # (no outline: the edge test is left to DRC, and said)
        print("grow_vias: the board's outline was not read (%s): no edge test here" % ex)
        have_edge = False
    # the other nets' pours (not GND's planes and fills): [(net, layer id, filled polygons, bounding box)]
    pours = []
    for z in b.Zones():
        if z.GetIsRuleArea() or not z.GetNetname() or short(z.GetNetname()) == "GND":
            continue
        for lid in cu:
            if z.IsOnLayer(lid):
                ps = z.GetFilledPolysList(lid)
                if ps.OutlineCount():
                    pours.append((z.GetNetname(), lid, ps, ps.BBox()))
    in2_w = [w for w in (antipads.ST.W_IN2_50, antipads.ST.W_IN2_BRIDGE, (antipads.ST.PAIR_INNER or (None,))[0]) if w]
    R1, H1 = BIG[0] / 2, BIG[1] / 2
    grown, stay = [], {}
    kinds = {}
    # (the coordinator's rule: ground and supply vias at their class size) the ground vias first, then the rails',
    # then the signals', so where two small vias cannot both grow the ground or supply one does
    rank = lambda v: 0 if short(v["net"]) == "GND" else (1 if short(v["net"]).startswith("+") else 2)
    for v in sorted(vias, key=rank):
        if not (abs(v["d"] - SMALL[0]) < 0.011 and abs(v["h"] - SMALL[1]) < 0.011):
            continue
        x, y, net = v["x"], v["y"], v["net"]
        pos = v["o"].GetPosition()
        why = None
        if any(abs(x - kx) < 0.02 and abs(y - ky) < 0.02 for kx, ky in keep_xy):
            why = "kept by --keep (a DRC run named it)"
        elif any(o.Contains(pos) for o in fan):
            why = "BGA escape"
        elif short(net) in fast:
            why = "fast net (its antipads and via model are for the via as laid)"
        if why is None:
            for p in near(pb, x, y, 0.1):
                if p["net"] == net and any(p["o"].IsOnLayer(l) for l in (pcbnew.F_Cu, pcbnew.B_Cu)) and p["o"].HitTest(pos):
                    why = "via in pad"
                    break
        if why is None:
            for o in near(vb, x, y, 1.3):
                if o is v:
                    continue
                d = math.hypot(o["x"] - x, o["y"] - y)
                if d - H1 - o["h"] / 2 < H2H + MARGIN:
                    why = "hole to hole: a via of %s" % short(o["net"])
                    break
                if o["net"] != net and d - R1 - o["d"] / 2 < max(v["clr"], o["clr"]) + MARGIN:
                    why = "pad to pad: a via of %s" % short(o["net"])
                    break
        if why is None:
            gnd = short(net) == "GND"
            for L, a, e, w, tn, tc in near(tb, x, y, 1.6):
                if tn == net:
                    continue
                d = pt_seg((x, y), a, e)
                if d - R1 - w / 2 < max(v["clr"], tc) + MARGIN:
                    why = "a track of %s on %s" % (short(tn), L)
                    break
                if gnd:
                    continue
                if L == "In2.Cu" and any(abs(w - w_) < 0.003 for w_ in in2_w) and d < FV.in2_keep(w, BIG[1]):
                    why = "In2 reference of %s (launch_check --in2)" % short(tn)
                    break
                if L in ("F.Cu", "B.Cu") and cls(tn) and d < w / 2 + OUTER_GAP[cls(tn)] + H1 + FV.HOLE_CLEAR + 0.01:
                    why = "outer-layer reference of a %s class track (launch_check --outer-ref)" % cls(tn)
                    break
        if why is None:
            for p in near(pb, x, y, 0.1 + R1 + 0.3):
                if p["hole"] > 0 and math.hypot(p["x"] - x, p["y"] - y) - H1 - p["hole"] / 2 < H2H + MARGIN:
                    why = "hole to hole: pad %s" % p["ref"]
                    break
                if p["net"] != net and p["o"].HitTest(pos, pcbnew.FromMM(R1 + max(v["clr"], p["clr"]) + MARGIN)):
                    why = "a pad of another net"
                    break
        if why is None and pours and "--no-pour-rule" not in argv:
            # another net's pour at or beside the via: the fill backs off the larger pad and drill, and a neck of it
            # can part (la10_k2/s2: a ground via grown beside a +3V3 fill on F.Cu left two +3V3 tracks unjoined)
            rr = pcbnew.FromMM(POUR_NEAR)
            pts = [pos] + [pcbnew.VECTOR2I(int(pos.x + rr * math.cos(k * math.pi / 6)), int(pos.y + rr * math.sin(k * math.pi / 6)))
                           for k in range(12)]
            for pn, lid, ps, bb in pours:
                if pn == net or not (bb.GetLeft() - rr <= pos.x <= bb.GetRight() + rr and bb.GetTop() - rr <= pos.y <= bb.GetBottom() + rr):
                    continue
                if any(ps.Contains(q) for q in pts):
                    why = "in or beside the pour of another net (%s on %s)" % (short(pn), name_of[lid])
                    break
        if why is None and have_edge:
            rr = R1 + EDGE
            for k in range(16):
                q = pcbnew.VECTOR2I(int(pos.x + pcbnew.FromMM(rr) * math.cos(k * math.pi / 8)),
                                    int(pos.y + pcbnew.FromMM(rr) * math.sin(k * math.pi / 8)))
                if not outline.Contains(q):
                    why = "the board's edge or a slot"
                    break
        kind = "GND" if short(net) == "GND" else ("rail" if short(net).startswith("+") else "signal")
        kinds.setdefault(kind, [0, 0])[1] += 1
        if why:
            key = why.split(":")[0].split(" of ")[0].split(" (")[0]
            stay.setdefault(key, []).append((round(x, 3), round(y, 3), short(net), why))
            continue
        v["o"].SetWidth(pcbnew.FromMM(BIG[0]))
        v["o"].SetDrill(pcbnew.FromMM(BIG[1]))
        v["d"], v["h"] = BIG
        grown.append((round(x, 3), round(y, 3), short(net)))
        kinds[kind][0] += 1
    n_small = len(grown) + sum(len(s) for s in stay.values())
    print("grow_vias: %d vias, %d of them %.2f/%.2f; %d grown to %.2f/%.2f (%s); %d stay" % (
        len(vias), n_small, SMALL[0], SMALL[1], len(grown), BIG[0], BIG[1],
        ", ".join("%s %d of %d" % (k, a, n) for k, (a, n) in sorted(kinds.items())), n_small - len(grown)))
    for k, lst in sorted(stay.items(), key=lambda kv: -len(kv[1])):
        print("   stay %5d  %s" % (len(lst), k))
    if "--no-fill" not in argv:
        pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    b.Save(dst)
    if opt("--report"):
        json.dump(dict(src=src, vias=len(vias), small=n_small, grown=grown, kinds=kinds,
                       stay={k: lst for k, lst in stay.items()}), open(opt("--report"), "w"), indent=0)
    print("grow_vias: saved %s" % dst)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
