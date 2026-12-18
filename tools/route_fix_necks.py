#!/usr/bin/env python3
"""route_fix_necks.py IN OUT [--no-drc] [--no-ps] [--drc-json PREFIX] -- (Pod agent 23f, 2026-12-18, E7: the pod's
tools/rc3/fix_necks.py v2e, forked for the ECP5 under tools/route_*; the pod's: 2026-12-17, the coordinator's order
"fix_necks", its finish.sh's "necks" step) same-net copper narrower than 0.127 mm (0.1 mm for a track, via or pad
meeting a BGA_FANOUT rule area) made solid or opened, so KiCad's DRC reads no connection_width item once
gen/project.py's min_connection is 0.127 with its "BGA fanout escapes" rule.  KiCad's Python.

(ECP5) What the fork changes, and why:
  * the limits: route_neck_lib's (0.127 mm; 0.1 mm for a track, via or pad meeting BGA_FANOUT: the ball fields' 0.1 mm
    escapes, legal by the "BGA fanout" rule, read at a bare 0.127 as 144 of la12q_v6h's 162 KiCad items and as 195 of
    the 199 c3s1's report holds; the pours keep 0.127).  KiCad's DRC runs on a staged copy whose .kicad_pro says
    min_connection 0.127 and whose .kicad_dru holds the "BGA fanout escapes" rule (BGA_ESC_RULE, put after the "BGA
    fanout" rule when the board's own rules lack it; a .kicad_dru without "BGA fanout" is an error: nothing measured).
    A spot that is a track's own width under its limit (a 0.1 mm escape run on past BGA_FANOUT) is left as a NARROW
    TRACK, not bridged; BRIDGEs are the spot's limit wide at least.
  * pair_skew: sim/pair_skew.py is the pod's file shared byte for byte (PAIRS_BY_BOARD keyed by the repository); this
    tool reads ECP5_PAIRS' leg nets and runs it with --name DroneChirp-ECP5, whatever folder it runs from.  Its lane
    match row is printed before and after (the pod's 5.0 ps limit); a row not measured before is said so, not passed.
  * unconnected: KiCad's DRC lists at most 499 unconnected items (la12q_v6h has more), so a capped count cannot show a
    fix that splits a net: KiCad's own ratsnest (its connectivity, uncapped, the zones refilled) is counted on IN and
    on OUT too, and a growth there is a growth (OUT not written, exit 2).
  * --drc-json PREFIX writes KiCad's reports on IN and OUT (PREFIX_in.json, PREFIX_out.json).
  * a kind at KiCad's report limit (199 connection_width items) is said to be a floor.

TARGETS: KiCad's own connection_width items (kicad-cli's DRC on a copy whose .kicad_pro says min_connection 0.127), each
located by its width on its net and layer with neck_lib's reproduction of KiCad's measure (the net's copper merged from
ERROR_OUTSIDE polygons: it gives KiCad's widths to 0.1 um), and the two items whose outlines make it; and neck_gate's
load-bearing list where that measure confirms a neck.
FIXES, each one spot (X and Y the two items):
  BRIDGE  (a solid join) a short track of the net through the spot from deep in X to deep in Y (a track's centre-line, a
          via's centre, a pad's inside at half the bridge's width), width min(0.20, the items') and 0.127 at least.
          Nothing moves.
  GAP     (a clear gap of 0.127 mm at least) for a loop short-cut on a net of sim/pair_skew.py's PAIRS or of netclass DIFF
          or RF (impedance-controlled), WHEN the board's own pair_skew walk goes round the loop (v2, the coordinator
          10:4x): the via, or the touching track (with the ends it shares), moves straight off (another net's track
          short of clearance by 10 um or less is pushed off with it); of the candidates that clear the other nets the
          one moving the least copper is taken.  Whether the walk goes round or through is measured, not assumed: the
          GAP is laid on a trial copy and sim/pair_skew.py run on it; if the spot's pair (a pair whose leg nets hold
          the net) changes leg length by more than 0.1 mm, the walk (and tune, which matched that walk) went through
          the neck, and the spot is BRIDGEd instead (fr5m 515/516's LOOP1_P: a 0.092 mm neck tune walked through, P
          17.04 mm; a GAP sent the walk round the 2 mm hairpin, 19.06 mm, +10.9 ps).  A BRIDGE there that would break
          clearance is refused and the spot left (exit 1).
  zone fills are not moved: a spot on a fill is reported (a zone setting or the fill's neighbours, not a track).
Each fix is checked against other nets' tracks, vias and pads (netclass clearance) before it is made; then KiCad's DRC
(refilled) judges: a fix near any new violation, or that grows the unconnected count, is taken back and the DRC run
again (up to 3 rounds).  (v2e) KiCad's report is put in a fixed geometric order first (drc_sorted), so the fixes, and a
seeded finish's new UUIDs, come in the same order every run.  The zones are refilled before OUT is written.  PAIR_SKEW (v2): sim/pair_skew.py runs on IN
before and on OUT after (the system python3, KiCad's AppImage paths taken out of its environment); a pair whose skew
moves more than 0.5 ps, or that passed and no longer does (or is no longer measured), fails the run.  Exit 0 done, 1 a
spot left (listed), 2 KiCad's unconnected count grew, pair_skew failed as above, or pair_skew could not run (OUT not
written)."""
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
M = HERE                         # the tree: the first folder up holding gen/ and sim/ (tools/rc3/ once installed)
while M != "/" and not (os.path.isdir(os.path.join(M, "gen")) and os.path.isdir(os.path.join(M, "sim"))):
    M = os.path.dirname(M)
sys.path[:0] = [HERE, M + "/tools"]
import pcbnew                    # noqa: E402
import route_neck_lib as NL      # noqa: E402

NAME = "DroneChirp-ECP5"         # (ECP5) pair_skew's board name (PAIRS_BY_BOARD, LANES) and the pair list read here
PAIR_LIST = "ECP5_PAIRS"
DRC_CAP = 199                    # KiCad's ERROR_LIMIT: at most this many items of a kind (499 clearance, unconnected)

F, T, V = NL.F, NL.T, NL.V
HELD = []                        # removed items held for the run (clean_drc.py's note: never freed)


def tuned_nets():
    """the leg nets of sim/pair_skew.py's ECP5_PAIRS (read as text: KiCad's Python has no numpy for its imports); (ECP5)
    none found is an error, not an empty list"""
    src = open(os.path.join(M, "sim", "pair_skew.py")).read()
    s = src[src.index(PAIR_LIST + " = ["):src.index("PAIRS_BY_BOARD = {")]
    if '"%s": %s' % (NAME, PAIR_LIST) not in src:
        raise SystemExit("route_fix_necks: sim/pair_skew.py's PAIRS_BY_BOARD does not map %s to %s" % (NAME, PAIR_LIST))
    nets = set(re.findall(r'\(\s*"([^"]+)",\s*"[^"]+",\s*\[', s))
    if not nets:
        raise SystemExit("route_fix_necks: no leg net found in sim/pair_skew.py's %s" % PAIR_LIST)
    return nets


BGA_RULE = '(rule "BGA fanout"\n'
BGA_ESC_RULE = ('(rule "BGA fanout escapes"\n    (constraint connection_width (min %gmm))\n'
                '    (condition "A.Type != \'Zone\' && A.intersectsArea(\'BGA_FANOUT\')"))\n' % NL.BGA_NECK)


def dru_bga(text):
    """(ECP5) the .kicad_dru with gen/project.py's "BGA fanout escapes" rule (connection_width BGA_NECK for the tracks,
    vias and pads meeting BGA_FANOUT), put after its "BGA fanout" rule when it lacks it"""
    if '(rule "BGA fanout escapes"' in text:
        return text
    k = text.find(BGA_RULE)
    if k < 0:
        raise SystemExit("route_fix_necks: the .kicad_dru has no \"BGA fanout\" rule: the BGA escapes' limit is unknown")
    end = text.find("))\n", text.find("(condition", k)) + 3
    return text[:end] + BGA_ESC_RULE + text[end:]


def kicad_drc(board_path, min_conn=None):
    import kienv
    with tempfile.TemporaryDirectory(dir=os.path.dirname(os.path.abspath(board_path))) as t:
        base = os.path.splitext(board_path)[0]
        for ext in (".kicad_pcb", ".kicad_pro", ".kicad_dru"):
            if os.path.exists(base + ext):
                shutil.copy(base + ext, os.path.join(t, "b" + ext))
        if min_conn is not None:
            pj = os.path.join(t, "b.kicad_pro")
            d = json.load(open(pj))
            d["board"]["design_settings"]["rules"]["min_connection"] = min_conn
            json.dump(d, open(pj, "w"), indent=2)
            dj = os.path.join(t, "b.kicad_dru")
            if not os.path.exists(dj):
                raise SystemExit("route_fix_necks: no .kicad_dru beside %s" % board_path)
            txt = dru_bga(open(dj).read())       # read before the write truncates it
            open(dj, "w").write(txt)
        j = os.path.join(t, "drc.json")
        subprocess.run(kienv.cli() + ["pcb", "drc", "--refill-zones", "--format", "json", "--severity-all", "--units",
                                      "mm", "-o", j, os.path.join(t, "b.kicad_pcb")],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return drc_sorted(json.load(open(j)))


def _item_key(i):
    p = i.get("pos") or {}
    return (round(float(p.get("x", 0.0)), 4), round(float(p.get("y", 0.0)), 4), i.get("description", ""), i.get("uuid", ""))


def drc_sorted(d):
    """(v2e) KiCad's report in a fixed order: each entry's items by their rounded positions, then description (then UUID),
    and the entries by their items' keys, then type and description.  KiCad lists them in a different order each run, and
    the fixes follow this order (and with a seeded UUID generator the new copper's UUIDs, so the saved bytes)."""
    for k in ("violations", "unconnected_items", "schematic_parity"):
        lst = d.get(k)
        if not isinstance(lst, list):
            continue
        for v in lst:
            if isinstance(v.get("items"), list):
                v["items"] = sorted(v["items"], key=_item_key)
        lst.sort(key=lambda v: (tuple(_item_key(i) for i in v.get("items") or []), v.get("type", ""), v.get("description", "")))
    return d


def vkey(v):
    return (v["type"], tuple(sorted(i["uuid"] for i in v["items"])))


def actual(v):
    m = re.search(r"actual ([0-9.]+) mm", v["description"])
    return float(m.group(1)) if m else None


def vlayer(v):
    m = re.search(r"\(([A-Za-z0-9.]+\.Cu)\)\s*$", v["description"])
    return m.group(1) if m else None


def clear(NB, net, layer, segs, cl):
    """segs [(a, b, r)] of net on layer clear every other net's track, via and pad by cl (mm); else what they hit"""
    bx = (min(min(a[0], c[0]) - r for a, c, r in segs) - 1.0, min(min(a[1], c[1]) - r for a, c, r in segs) - 1.0,
          max(max(a[0], c[0]) + r for a, c, r in segs) + 1.0, max(max(a[1], c[1]) + r for a, c, r in segs) + 1.0)
    for it in NB.items:
        if it.net == net or it.kind == "fill" or layer not in it.layers:
            continue
        if it.box[0] > bx[2] or it.box[2] < bx[0] or it.box[1] > bx[3] or it.box[3] < bx[1]:
            continue
        c2 = max(cl, T(it.obj.GetOwnClearance(layer)))
        for a, c, r in segs:
            if it.kind == "trk":
                d = NL.seg_seg(a, c, it.a, it.b)[0] - it.r - r
            elif it.kind == "via":
                d = NL.sd(it.a, a, c)[0] - it.r - r
            else:
                if NL.item_poly(it, layer).Collide(pcbnew.SEG(V(a), V(c)), F(r + c2)):
                    return "%s (%s)" % (it.name(NB.b), it.net.split("/")[-1])
                continue
            if d < c2 - 1e-4:
                return "%s (%s) %.3f mm" % (it.name(NB.b), it.net.split("/")[-1], d)
    return None


def clear_all(NB, net, layer, segs, cl):
    """[(item, deficit mm)] of every other net's track or via the segs come nearer than its clearance (pads: deficit
    None)"""
    out = []
    bx = (min(min(a[0], c[0]) - r for a, c, r in segs) - 1.0, min(min(a[1], c[1]) - r for a, c, r in segs) - 1.0,
          max(max(a[0], c[0]) + r for a, c, r in segs) + 1.0, max(max(a[1], c[1]) + r for a, c, r in segs) + 1.0)
    for it in NB.items:
        if it.net == net or it.kind == "fill" or layer not in it.layers:
            continue
        if it.box[0] > bx[2] or it.box[2] < bx[0] or it.box[1] > bx[3] or it.box[3] < bx[1]:
            continue
        c2 = max(cl, T(it.obj.GetOwnClearance(layer)))
        worst = None
        for a, c, r in segs:
            if it.kind == "trk":
                d = NL.seg_seg(a, c, it.a, it.b)[0] - it.r - r
            elif it.kind == "via":
                d = NL.sd(it.a, a, c)[0] - it.r - r
            else:
                if NL.item_poly(it, layer).Collide(pcbnew.SEG(V(a), V(c)), F(r + c2)):
                    worst = 9.0
                continue
            if d < c2 - 1e-4:
                worst = max(worst or 0.0, c2 - d)
        if worst is not None:
            out.append((it, worst if it.kind != "pad" else None))
    return out


def push(NB, Q, segs, layer, deficit, cl):
    """another net's track Q moved straight off segs by deficit + 1 um, the ends it shares with it: (moves, its net's
    copper change) or None (a via or pad at its ends, or it then hits something)"""
    (a, c, r) = min(segs, key=lambda s: NL.seg_seg(s[0], s[1], Q.a, Q.b)[0])
    d, pq, ps = NL.seg_seg(Q.a, Q.b, a, c)
    if d < 1e-6:
        return None
    m = deficit + 0.001
    vec = ((pq[0] - ps[0]) / d * m, (pq[1] - ps[1]) / d * m)
    g = moved_geometry(NB, Q, vec)
    if g is None:
        return None
    tr, _ = g
    for it, na, nb in tr:
        if clear_all(NB, Q.net, it.layers[0], [(na, nb, it.r)], T(Q.obj.GetOwnClearance(layer))):
            return None
    return tr, sum(math.dist(na, nb) - it.length for it, na, nb in tr)


def width_of(it):
    if it.kind in ("trk", "via"):
        return 2 * it.r
    try:
        s = it.obj.GetSize(it.layers[0])
        return min(T(s.x), T(s.y))
    except Exception:                            # noqa: BLE001
        return 0.2


def deep_point(it, p, layer, w):
    """the point of item it nearest p with copper w/2 all round it"""
    if it.kind == "trk":
        d, u = NL.sd(p, it.a, it.b)
        return (it.a[0] + u * (it.b[0] - it.a[0]), it.a[1] + u * (it.b[1] - it.a[1]))
    if it.kind == "via":
        return it.a
    P = pcbnew.SHAPE_POLY_SET(NL.item_poly(it, layer))
    if it.kind == "fill":
        P.Unfracture()                           # (fills are stored fractured: a slit would open into a channel)
    P.Inflate(-F(w / 2 + 0.005), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, F(0.002))
    if P.OutlineCount() == 0:
        return it.a
    if P.Contains(V(p)):
        return p
    es = NL._edges(P, (-1e9, -1e9, 1e9, 1e9))
    best = min(((NL.sd(p, a, c), a, c) for a, c in es), key=lambda r: r[0][0])
    (d, u), a, c = best
    return (a[0] + u * (c[0] - a[0]), a[1] + u * (c[1] - a[1]))


# ---- zone fills: nothing of the zone moves; a track of the net makes the copper solid
def fill_fix(b, NB, net, L, mid, X, Y, cl):
    """a via or pad that reaches a fill through a neck: BRIDGE from deep in it to deep in the fill's body beyond the
    neck; a crack or pinch inside one fill: PATCH, a 0.15 mm track inside the fill laid over it along the fill's edge.
    (track, how, points) or the reason none fits"""
    F_ = X if X.kind == "fill" else Y
    O = Y if F_ is X else X
    if O.kind != "fill" and O is not F_:
        bw = max(O.lim, min(0.20, width_of(O)))
        p = deep_point(O, mid, L, bw)
        c = O.a if O.kind != "trk" else p
        dc = math.dist(c, mid)
        u = ((mid[0] - c[0]) / dc, (mid[1] - c[1]) / dc) if dc > 1e-6 else (0.0, 0.0)
        tries = []
        for far in (0.15, 0.25, 0.35, 0.5):
            q = deep_point(F_, (mid[0] + u[0] * far, mid[1] + u[1] * far), L, bw + 0.02)
            if math.dist(p, q) > 1.2 or math.dist(q, mid) > 0.8:
                continue
            bad = clear(NB, net, L, [(p, q, bw / 2)], cl)
            if not bad:
                return _track(b, O, L, p, q, bw), "BRIDGE into the fill (%.3f,%.3f)-(%.3f,%.3f) w%.3f" % (
                    p[0], p[1], q[0], q[1], bw), [p, q, mid]
            tries.append(bad)
        return "no bridge into the fill clears: " + (tries[0] if tries else "no fill body near")
    # a crack in the fill (or between two fills): a patch along its edge
    w = 0.15
    c = deep_point(F_, mid, L, 2 * (w / 2 - 0.004) - 0.010)    # deflated by w/2 - 4 um: the patch overhangs the edge 4 um
    dc = math.dist(c, mid)
    if dc < 1e-6:
        return "the spot is inside the fill"
    n = ((c[0] - mid[0]) / dc, (c[1] - mid[1]) / dc)
    t = (-n[1], n[0])
    for half in (0.10, 0.07, 0.05):
        p = (c[0] - t[0] * half, c[1] - t[1] * half)
        q = (c[0] + t[0] * half, c[1] + t[1] * half)
        bad = clear(NB, net, L, [(p, q, w / 2)], cl)
        if not bad:
            return _track(b, F_, L, p, q, w), "PATCH over the crack (%.3f,%.3f)-(%.3f,%.3f) w%.3f" % (
                p[0], p[1], q[0], q[1], w), [p, q, mid]
    return "no patch clears: " + bad


def _track(b, it, L, p, q, w):
    t = pcbnew.PCB_TRACK(b)
    t.SetStart(V(p))
    t.SetEnd(V(q))
    t.SetWidth(F(w))
    t.SetLayer(L)
    t.SetNet(it.obj.GetNet() if it.kind != "fill" else it.obj.GetNet())
    b.Add(t)
    return t


# ---- GAP: moves
def moved_geometry(NB, X, vec):
    """[(track item, new a, new b)] and (via item, new centre) or None for a move of X by vec; None if an end would
    leave a via or a pad"""
    its = NB.by_net[X.net]
    near = lambda p, q: math.dist(p, q) < 0.001   # noqa: E731
    sh = lambda p: (p[0] + vec[0], p[1] + vec[1])  # noqa: E731
    tr = []
    if X.kind == "via":
        for it in its:
            if it.kind == "trk":
                na = sh(it.a) if near(it.a, X.a) else it.a
                nb = sh(it.b) if near(it.b, X.a) else it.b
                if na != it.a or nb != it.b:
                    tr.append((it, na, nb))
        return tr, (X, sh(X.a))
    ends = (X.a, X.b)
    for it in its:
        if it is X:
            continue
        for e in ends:
            if (it.kind == "via" and near(it.a, e)) or (it.kind == "pad" and it.obj.HitTest(V(e))):
                return None
    tr.append((X, sh(X.a), sh(X.b)))
    for it in its:
        if it.kind == "trk" and it is not X:
            na = sh(it.a) if any(near(it.a, e) for e in ends) else it.a
            nb = sh(it.b) if any(near(it.b, e) for e in ends) else it.b
            if na != it.a or nb != it.b:
                tr.append((it, na, nb))
    return tr, None


def gap_moves(X, Y, layer):
    """[(item to move, vector)]: X or Y straight off the other by what a 0.128 mm gap needs"""
    out = []
    for A, B in ((X, Y), (Y, X)):
        if A.kind not in ("via", "trk") or B.kind not in ("via", "trk"):
            continue
        if A.kind == "via" and B.kind == "via":
            pa, pb = A.a, B.a
        elif A.kind == "via":
            pa = A.a
            d, u = NL.sd(pa, B.a, B.b)
            pb = (B.a[0] + u * (B.b[0] - B.a[0]), B.a[1] + u * (B.b[1] - B.a[1]))
        elif B.kind == "via":
            pb = B.a
            d, u = NL.sd(pb, A.a, A.b)
            pa = (A.a[0] + u * (A.b[0] - A.a[0]), A.a[1] + u * (A.b[1] - A.a[1]))
        else:
            d, pa, pb = NL.seg_seg(A.a, A.b, B.a, B.b)
        dc = math.dist(pa, pb)
        if dc < 1e-6:
            continue
        need = NL.MIN_NECK + 0.001 - (dc - A.r - B.r)
        need = math.ceil(need / 0.001) * 0.001
        out.append((A, ((pa[0] - pb[0]) / dc * need, (pa[1] - pb[1]) / dc * need)))
    return out


def stub_shorted(NB, it, new, via):
    """pair_skew's walker (extract_rf.NetGraph) takes a track end whose copper reaches a via's copper as the via itself
    (a "short"): a via's entry track whose far end lies within the via's radius plus its half width is not in its path.
    True when that holds for track it before and after the move (new: its new ends; via: (via item, new centre))"""
    if it.kind != "trk":
        return False
    for V_ in [x for x in NB.by_net[it.net] if x.kind == "via"]:
        c0 = V_.a
        c1 = via[1] if via is not None and via[0] is V_ else V_.a
        lim = V_.r + it.r
        for (a, b_), c in (((it.a, it.b), c0), (new, c1)):
            if math.dist(a, c) < 0.001:
                far = b_
            elif math.dist(b_, c) < 0.001:
                far = a
            else:
                break
            if math.dist(far, c) > lim:
                break
        else:
            return True
    return False


def uturn_fix(NB, net, near_p, dl, cl, skip, pushed=(), every=False, radius=3.0):
    """put dl mm of copper back on net: a U-turn top (a track whose two neighbours share its ends and turn the same way,
    no via or pad at its ends) within 3 mm moved out (or in); [(track, a, b)] or None"""
    its = NB.by_net[net]
    trs = [it for it in its if it.kind == "trk"]
    near = lambda p, q: math.dist(p, q) < 0.001   # noqa: E731
    cands = []
    for S in trs:
        if S in skip or min(math.dist(S.a, near_p), math.dist(S.b, near_p)) > radius:
            continue
        n1 = [t for t in trs if t is not S and (near(t.a, S.a) or near(t.b, S.a))]
        n2 = [t for t in trs if t is not S and (near(t.a, S.b) or near(t.b, S.b))]
        if len(n1) != 1 or len(n2) != 1 or n1[0] is n2[0] or n1[0] in skip or n2[0] in skip:
            continue
        if any((it.kind == "via" and (near(it.a, S.a) or near(it.a, S.b))) or
               (it.kind == "pad" and (it.obj.HitTest(V(S.a)) or it.obj.HitTest(V(S.b)))) for it in its):
            continue
        N1, N2 = n1[0], n2[0]
        f1 = N1.b if near(N1.a, S.a) else N1.a
        f2 = N2.b if near(N2.a, S.b) else N2.a
        dx, dy = S.b[0] - S.a[0], S.b[1] - S.a[1]
        L = math.hypot(dx, dy)
        if L < 1e-6:
            continue
        nx, ny = -dy / L, dx / L
        s1 = (f1[0] - S.a[0]) * nx + (f1[1] - S.a[1]) * ny
        s2 = (f2[0] - S.b[0]) * nx + (f2[1] - S.b[1]) * ny
        if s1 * s2 <= 0:
            continue                             # not a U-turn
        out = (-nx, -ny) if s1 > 0 else (nx, ny)   # away from the far ends

        def lens(dlt):
            a = (S.a[0] + out[0] * dlt, S.a[1] + out[1] * dlt)
            c = (S.b[0] + out[0] * dlt, S.b[1] + out[1] * dlt)
            return math.dist(f1, a) + math.dist(f2, c) - N1.length - N2.length, a, c
        lo, hi = -0.25, 0.6
        if not (lens(lo)[0] <= dl <= lens(hi)[0]):
            continue
        for _ in range(60):
            mid = (lo + hi) / 2
            if lens(mid)[0] < dl:
                lo = mid
            else:
                hi = mid
        g, a, c = lens((lo + hi) / 2)
        na1 = (a if near(N1.a, S.a) else N1.a, a if near(N1.b, S.a) else N1.b)
        na2 = (c if near(N2.a, S.b) else N2.a, c if near(N2.b, S.b) else N2.b)
        moves = [(S, a, c), (N1, na1[0], na1[1]), (N2, na2[0], na2[1])]
        bad = None
        for it, p, q in moves:
            bad = bad or clear(NB, net, it.layers[0], [(p, q, it.r)], cl)
        cands.append((bad is not None, abs((lo + hi) / 2), moves, bad, S))
    cands.sort(key=lambda r: (r[0], r[1]))
    for c in cands:
        print("     U-turn %s by %.3f: %s" % (c[4].name(NB.b), c[1], c[3] or "clear"), flush=True)
    if every:
        return cands
    return cands[0] if cands else None


PS_SKEW = 0.5                    # ps: the most any pair's skew may move (v2, the coordinator 10:4x)
PS_THROUGH = 0.1                 # mm: a GAP trial changing the spot's pair's leg by more: the walk went through the neck


def _child_env():
    """this environment without KiCad's AppImage paths (its PYTHONHOME / PYTHONPATH would load the wrong numpy)"""
    e = {}
    for k, v in os.environ.items():
        if k in ("PYTHONHOME", "LD_PRELOAD", "APPDIR", "APPIMAGE", "ARGV0", "OWD"):
            continue
        if k in ("PYTHONPATH", "PATH", "LD_LIBRARY_PATH"):
            v = ":".join(p for p in v.split(":") if "/AppDir" not in p)
        e[k] = v
    e.update(OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1")
    return e


def run_ps(board_path, tag):
    """sim/pair_skew.py on board_path: its JSON, or None (the reason printed)"""
    out = os.path.join(tempfile.mkdtemp(prefix="fix_necks_ps_"), "ps_%s.json" % tag)
    py = os.environ.get("DRONECHIRP_PS_PY", "/usr/bin/python3")
    ps = os.path.join(M, "sim", "pair_skew.py")
    # (v2d) the pair list is named after the repository pair_skew.py really lives in: run from a test tree (M's basename
    # not the repository's) pair_skew would otherwise find no pair list and measure nothing
    name = NAME                                 # (ECP5) the ECP5's pairs whatever folder this runs from
    try:
        r = subprocess.run([py, ps, "--board", board_path, "--out", out, "--name", name], cwd=M,
                           env=_child_env(), capture_output=True, text=True, timeout=1800)
        d = json.load(open(out))
    except Exception as e:                      # noqa: BLE001 (any failure: no reading)
        print("fix_necks: pair_skew (%s) failed: %s %s" % (tag, e, locals().get("r") and r.stderr[-300:]), flush=True)
        return None
    shutil.rmtree(os.path.dirname(out), ignore_errors=True)
    n = len([p for p in d.get("pairs", []) if p.get("skew_ps") is not None])
    if n == 0:                                  # (v2d) nothing measured is no reading, never a pass
        print("fix_necks: pair_skew (%s, --name %s) measured no pair: no reading" % (tag, name), flush=True)
        return None
    return d


def links(board):
    """(ECP5) KiCad's ratsnest: the board's unconnected links, uncapped (its connectivity, as the zones stand)"""
    board.BuildConnectivity()
    return board.GetConnectivity().GetUnconnectedCount(False)


def lane_txt(d):
    """(ECP5) pair_skew's lane-match row(s): mismatch, limit, verdict, or not measured and why"""
    out = []
    for ln in d.get("lanes", []):
        if ln.get("mismatch_ps") is None:
            out.append("%s: NOT MEASURED (%s)" % (ln.get("row", "lane match")[:10], str(ln.get("error", "?"))[:160]))
        else:
            out.append("%s: %.2f ps against %.1f, %s" % (ln.get("row", "lane match")[:10], ln["mismatch_ps"],
                                                       ln.get("limit_ps", 5.0), "PASS" if ln.get("pass") else "FAIL"))
    return "; ".join(out) or "no lane-match row"


def ps_rows(d):
    """{name: (skew_ps or None, pass, p_len, n_len, leg nets)} for every pair, sum and lane-match row"""
    rows = {}
    for p in d.get("pairs", []):
        rows[p["pair"]] = (p.get("skew_ps"), bool(p.get("pass")), p.get("p_len_mm"), p.get("n_len_mm"),
                           set(p.get("p_nets") or []) | set(p.get("n_nets") or []))
    for ln in d.get("lanes", []):
        rows[ln.get("row", "lane match")] = (ln.get("mismatch_ps"), bool(ln.get("pass")), None, None, set())
    return rows


def ps_problems(d0, d1):
    """the rows of d1 that moved more than PS_SKEW from d0, or passed in d0 and not in d1 (or are not measured)"""
    r0, r1 = ps_rows(d0), ps_rows(d1)
    bad = []
    for k, (s0, ok0, _, _, _) in r0.items():
        s1, ok1 = r1.get(k, (None, False))[:2]
        if s0 is None:
            continue
        if s1 is None:
            bad.append("%s: %+.2f ps before, not measured after" % (k, s0))
        elif abs(s1 - s0) > PS_SKEW:
            bad.append("%s: %+.2f -> %+.2f ps (moved %.2f, the bar %.1f)" % (k, s0, s1, abs(s1 - s0), PS_SKEW))
        elif ok0 and not ok1:
            bad.append("%s: %+.2f -> %+.2f ps, over its limit now" % (k, s0, s1))
    return bad


def leg_change(d0, d1, net):
    """the largest change in leg length (mm) of the pairs whose leg nets hold net, and those pairs"""
    r0, r1 = ps_rows(d0), ps_rows(d1)
    worst, names = 0.0, []
    for k, (s0, _, p0, n0, nets) in r0.items():
        if net not in nets and not any(n.split("/")[-1] == net for n in nets):
            continue
        names.append(k)
        s1, _, p1, n1, _ = r1.get(k, (None, False, None, None, set()))
        for a, c in ((p0, p1), (n0, n1)):
            if a is not None:
                worst = max(worst, abs((c if c is not None else 1e9) - a))
    return worst, names


def trial_ps(b, tag):
    """pair_skew on the board as it stands (a trial copy, zones as they are)"""
    tdir = tempfile.mkdtemp(prefix="fix_necks_trial_")
    tp = os.path.join(tdir, "trial.kicad_pcb")
    pcbnew.SaveBoard(tp, b)
    d = run_ps(tp, tag)
    shutil.rmtree(tdir, ignore_errors=True)
    return d


def net_leg(d, net, sn):
    """(pair name, 'p' or 'n', that leg's length in mm, the pair's skew in ps, the other leg's nets) of the first pair
    with net on a leg"""
    for p in (d or {}).get("pairs", []):
        for side in ("p", "n"):
            nets = p.get(side + "_nets") or []
            if (net in nets or sn in nets) and p.get(side + "_len_mm") is not None and p.get("skew_ps") is not None:
                return p["pair"], side, p[side + "_len_mm"], p["skew_ps"], p.get(("n" if side == "p" else "p") + "_nets") or []
    return None


def reading(d, name, side):
    for p in (d or {}).get("pairs", []):
        if p["pair"] == name and p.get(side + "_len_mm") is not None and p.get("skew_ps") is not None:
            return p[side + "_len_mm"], p["skew_ps"]
    return None


def bridge_comp(b, NB, net, sn, mid, cl, X, Y, ps0):
    """(v2, the coordinator 10:5x) after a BRIDGE on a neck pair_skew's walk went through: measure the bridged board,
    and take back what the bridge changed in the walk by moving a U-turn top of the net, each candidate measured.
    (fix or None, log text, refusal or None)"""
    leg = net_leg(ps0, net, sn)
    if leg is None:
        return None, "no pair_skew pair has %s on a leg" % sn, None
    name, side, l0, s0, others = leg
    psb = trial_ps(b, "bridge")
    rb = reading(psb, name, side)
    if rb is None:
        return None, "", "pair_skew did not measure %s after the bridge" % name
    lb, sb = rb
    txt = "pair_skew %s: before %+.2f ps (%s leg %.3f mm), after the bridge %+.2f ps (leg %+.3f mm)" % (
        name[:44], s0, side.upper(), l0, sb, lb - l0)
    if abs(sb - s0) <= 0.1:
        return None, txt + ", no U-turn moved, final %+.2f ps" % sb, None
    # the leg the bridge lengthened, shortened (a U-turn top of the net moved in); else the other leg lengthened as much
    # (a U-turn top of its net moved out): each candidate measured, the skew back within 0.25 ps of before
    full = {k.split("/")[-1]: k for k in NB.by_net}
    tries = [(net, side, -(lb - l0))] + [(full[o], "n" if side == "p" else "p", lb - l0) for o in others if o in full]
    tried = []
    for tnet, tside, want in tries:
        r0 = reading(psb, name, tside)
        for c in [c for c in uturn_fix(NB, tnet, mid, want, cl, [X, Y], every=True) if not c[0]][:4]:
            S = c[4]
            for attempt in range(2):
                fxm = apply_tracks(c[2])
                psf = trial_ps(b, "uturn")
                rf = reading(psf, name, tside)
                if rf is not None and abs(rf[1] - s0) <= 0.25:
                    return fxm, txt + ", U-turn top %s (%s) moved %.3f mm (%+.3f mm of copper on the %s leg), final %+.2f ps" % (
                        S.name(b), tnet.split("/")[-1], c[1], want, tside.upper(), rf[1]), None
                undo_fix(b, fxm)
                got = (rf[0] - r0[0]) if rf is not None and r0 is not None else 0.0
                tried.append("%s by %.3f: %s" % (S.name(b), c[1], "%+.2f ps" % rf[1] if rf else "not measured"))
                if attempt or abs(got) < 0.25 * abs(want):
                    break                         # off the walk (or a second try missed): the next U-turn
                want2 = want * want / got         # on the walk but not one for one: scale once
                again = [k for k in uturn_fix(NB, tnet, mid, want2, cl, [X, Y], every=True) if k[4] is S and not k[0]]
                if not again:
                    break
                c = again[0]
    return None, txt, "the bridge moves pair_skew %+.2f -> %+.2f ps and no U-turn top takes it back (%s)" % (
        s0, sb, "; ".join(tried) or "no U-turn top of %s within 3 mm clears" % " or ".join(t[0].split("/")[-1] for t in tries))


def apply_tracks(moves, via=None):
    undo = []
    for it, na, nb in moves:
        undo.append(("trk", it.obj, it.obj.GetStart(), it.obj.GetEnd()))
        it.obj.SetStart(V(na))
        it.obj.SetEnd(V(nb))
    if via is not None:
        undo.append(("via", via[0].obj, via[0].obj.GetPosition(), None))
        via[0].obj.SetPosition(V(via[1]))
    return ("move", undo)


def undo_fix(b, fx):
    if fx[0] == "multi":
        for f in reversed(fx[1]):
            undo_fix(b, f)
    elif fx[0] == "bridge":
        b.Remove(fx[1])
        HELD.append(fx[1])
    else:
        for kind, o, p, q in reversed(fx[1]):
            if kind == "trk":
                o.SetStart(p)
                o.SetEnd(q)
            else:
                o.SetPosition(p)


def main(a):
    src, dst = os.path.abspath(a[0]), os.path.abspath(a[1])
    drc_on = "--no-drc" not in a
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    for ext in (".kicad_pro", ".kicad_dru"):
        if os.path.exists(os.path.splitext(src)[0] + ext):
            shutil.copy(os.path.splitext(src)[0] + ext, os.path.splitext(dst)[0] + ext)
    cdir = os.path.join(os.path.dirname(src), "checks")
    if os.path.isdir(cdir) and os.path.abspath(cdir) != os.path.abspath(os.path.join(os.path.dirname(dst), "checks")):
        shutil.copytree(cdir, os.path.join(os.path.dirname(dst), "checks"), dirs_exist_ok=True)
    tuned = tuned_nets()
    b = pcbnew.LoadBoard(src)
    for name, ni in b.GetNetsByName().items():      # and every impedance-controlled net: its loops are opened, not made
        try:                                        # solid (a series part's far net is not in PAIRS' leg names)
            nc = ni.GetNetClassName()
        except AttributeError:
            nc = ni.GetNetClass().GetName()
        if any(c in str(nc).split(",") for c in ("DIFF", "RF")):
            tuned.add(str(name).split("/")[-1])
    d0 = kicad_drc(src, NL.MIN_NECK) if drc_on else {"violations": [], "unconnected_items": []}
    u0 = len(d0.get("unconnected_items", []))
    cw0 = [v for v in d0["violations"] if v["type"] == "connection_width"]
    print("fix_necks: %s: KiCad (min_connection %.3f, %.3f in BGA_FANOUT): %d connection_width item(s)%s, %d unconnected%s, "
          "%d other violation(s)" % (src, NL.MIN_NECK, NL.BGA_NECK, len(cw0), " (KiCad's limit: a floor)" if len(cw0) >= DRC_CAP
                                    else "", u0, " (KiCad's limit: a floor)" if u0 >= 499 else "",
                                    len(d0["violations"]) - len(cw0)), flush=True)
    jout = a[a.index("--drc-json") + 1] if "--drc-json" in a else None
    if jout and drc_on:
        json.dump(d0, open(jout + "_in.json", "w"), indent=1)
    b0 = pcbnew.LoadBoard(src)                      # (ECP5) KiCad's ratsnest on IN, zones refilled: uncapped
    pcbnew.ZONE_FILLER(b0).Fill(b0.Zones())
    rn0 = links(b0)
    HELD.append(b0)
    print("fix_necks: KiCad's ratsnest on IN (refilled): %d unconnected link(s)" % rn0, flush=True)
    ps0 = run_ps(src, "before") if "--no-ps" not in a else None
    if ps0 is None and "--no-ps" not in a:
        print("fix_necks: pair_skew could not run on IN: nothing done, OUT not written", flush=True)
        return 2
    if ps0 is not None:
        print("fix_necks: pair_skew on IN: %s" % lane_txt(ps0), flush=True)
    NB = NL.Board(b)
    obj_net, by_uuid = {}, {}
    for it in NB.items:
        obj_net[it.obj.m_Uuid.AsString()] = it.net
        if it.kind != "fill":
            by_uuid[it.obj.m_Uuid.AsString()] = it
    for z in b.Zones():
        obj_net[z.m_Uuid.AsString()] = z.GetNetname()
    spots_c = {}

    def spots(net, L):
        if (net, L) not in spots_c:
            spots_c[(net, L)] = NL.union_spots(b, net, L, sep=0.0005)   # every vertex pair: KiCad lists some twice
        return spots_c[(net, L)]
    targets = []                                 # (net, layer, width, mid, X, Y, why)
    for v in cw0:
        net = next((obj_net[i["uuid"]] for i in v["items"] if i["uuid"] in obj_net), None)
        ln, w = vlayer(v), actual(v)
        if net is None or ln is None or w is None:
            targets.append((None, None, w, None, None, None, "KiCad, unlocated: " + v["description"][:100]))
            continue
        L = b.GetLayerID(ln)
        near_it = [by_uuid[i["uuid"]] for i in v["items"] if i["uuid"] in by_uuid]
        sp = [s for s in spots(net, L) if not near_it or any(
            it.box[0] - 0.3 <= s[1][0] <= it.box[2] + 0.3 and it.box[1] - 0.3 <= s[1][1] <= it.box[3] + 0.3 for it in near_it)]
        sp = sorted(sp, key=lambda s: abs(s[0] - w))
        if near_it and sp and abs(sp[0][0] - w) > 0.002:
            # KiCad measures vertex to vertex, this measure vertex to edge: where its vertices fall the other way (s501's
            # U811.5: KiCad 0.1145, this 0.0833 at the same place) take the narrowest spot by the items it names
            sp = sorted((s for s in sp if s[0] <= w + 0.002), key=lambda s: s[0]) or sp
        if not sp or (abs(sp[0][0] - w) > 0.002 and not (near_it and sp[0][0] <= w + 0.002)):
            targets.append((net, L, w, None, None, None, "KiCad %.4f mm, not found by the measure" % w))
            continue
        d, mid, u, vv = sp[0]
        if any(t[3] is not None and t[0] == net and t[1] == L and math.dist(t[3], mid) < 0.05 for t in targets):
            print("   KiCad %.4f mm on %s %s at (%.3f,%.3f): the same spot as one before" % (w, net.split("/")[-1],
                                                                                         ln, mid[0], mid[1]))
            continue
        X, Y = NL.spot_items(NB, net, L, u, vv)
        targets.append((net, L, d, mid, X, Y, "KiCad %.4f mm" % w))
    NBn, rows = NL.scan(b)
    for n, j, vd, f in rows:
        if not vd or j.A.kind == "fill" or j.B.kind == "fill":
            continue
        p = ((j.ca[0] + j.cb[0]) / 2, (j.ca[1] + j.cb[1]) / 2)
        sp = [s for s in spots(n, j.layer) if math.dist(s[1], p) < 0.4 and s[0] < j.lim]
        if not sp or any(t[3] is not None and t[0] == n and t[1] == j.layer and math.dist(t[3], sp[0][1]) < 0.05
                         for t in targets):
            continue
        d, mid, u, vv = sp[0]
        X, Y = NL.spot_items(NB, n, j.layer, u, vv)
        targets.append((n, j.layer, d, mid, X, Y, "gate %s" % vd))
    print("fix_necks: %d spot(s) to fix (KiCad's items and the gate's load-bearing ones its measure confirms)" % len(targets),
          flush=True)
    fixes, left = [], []
    for net, L, w, mid, X, Y, why in targets:
        if mid is None:
            left.append("UNLOCATED %s" % why)
            continue
        sn = net.split("/")[-1]
        desc = "%s %s %.4f mm at (%.3f,%.3f) [%s]: %s / %s" % (sn, b.GetLayerName(L), w, mid[0], mid[1], why,
                                                              X.name(b) if X else "?", Y.name(b) if Y else "?")
        if X is None or Y is None:
            left.append("UNLOCATED " + desc)
            continue
        own = [width_of(x) for x in (X, Y) if x.kind == "trk"]
        if own and min(own) < min(X.lim, Y.lim) and w >= min(own) - 0.002:
            # (ECP5) the spot is a track's own width, under the limit there (a 0.1 mm escape run on past BGA_FANOUT): a
            # bridge cannot widen it; the track is to be widened or the area to cover it
            left.append("NARROW TRACK " + desc + "  (a %.3f mm track's own width, under the %.3f mm limit here)" % (
                min(own), min(X.lim, Y.lim)))
            continue
        cl = max(T(x.obj.GetOwnClearance(L)) for x in (X, Y))
        if X.kind == "fill" or Y.kind == "fill":
            fx = fill_fix(b, NB, net, L, mid, X, Y, cl)
            if isinstance(fx, str):
                left.append("FILL? " + desc + "  (" + fx + ")")
            else:
                fixes.append((("bridge", fx[0]), desc, fx[1], fx[2]))
            continue
        through = False                          # (v2) pair_skew's walk goes through this neck: BRIDGE and compensate
        geo = NL.geodesic(NB, net, X, Y, mid)
        if sn in tuned and geo is not None and geo > NL.LOOP_MM:
            best = None
            for Z, vec in gap_moves(X, Y, L):
                g = moved_geometry(NB, Z, vec)
                if g is None:
                    continue
                tr, via = g
                hits = []
                for it, na, nb in tr:
                    hits += [(h, dd, it.layers[0], [(na, nb, it.r)]) for h, dd in clear_all(NB, net, it.layers[0], [(na, nb, it.r)], cl)]
                if via is not None:
                    for LL in via[0].layers:
                        hits += [(h, dd, LL, [(via[1], via[1], via[0].r)]) for h, dd in clear_all(NB, net, LL, [(via[1], via[1], via[0].r)], cl)]
                dl = sum(math.dist(na, nb) - it.length for it, na, nb in tr)
                pushed, bad = [], None
                for h, dd, LL, sg in hits:
                    if any(h is p[0] for p in pushed):
                        continue
                    pr = push(NB, h, sg, LL, dd, cl) if (h.kind == "trk" and dd is not None and dd <= 0.010) else None
                    if pr is None or abs(pr[1]) > 0.02:
                        bad = "%s (%s) short by %s" % (h.name(b), h.net.split("/")[-1], "%.3f mm" % dd if dd else "a pad")
                        break
                    pushed.append((h, pr))
                if bad:
                    print("   gap move %s by (%.3f,%.3f): %s" % (Z.name(b), vec[0], vec[1], bad), flush=True)
                    continue
                for h, pr in pushed:
                    print("   gap move %s by (%.3f,%.3f): %s pushed off, its net's copper %+.4f mm" % (
                        Z.name(b), vec[0], vec[1], h.name(b), pr[1]), flush=True)
                    tr = tr + pr[0]
                cost = abs(dl)
                if best is None or cost < best[0]:
                    best = (cost, Z, vec, tr, via, dl)
            # (v2) the board's own pair_skew walk decides: the GAP on a trial copy, pair_skew run on it
            through, why_t = None, ""
            if best is not None and ps0 is not None:
                cost, Z, vec, tr, via, dl = best
                fx = apply_tracks(tr, via)
                tdir = tempfile.mkdtemp(prefix="fix_necks_trial_")
                tpath = os.path.join(tdir, "trial.kicad_pcb")
                pcbnew.SaveBoard(tpath, b)
                undo_fix(b, fx)
                ps_t = run_ps(tpath, "trial")
                shutil.rmtree(tdir, ignore_errors=True)
                if ps_t is None:
                    left.append("GAP?  " + desc + "  (pair_skew did not run on the GAP trial)")
                    continue
                dL, names = leg_change(ps0, ps_t, sn)
                through = dL > PS_THROUGH
                why_t = "pair_skew's walk %s the neck: a GAP trial changes %s by %.3f mm" % (
                    "goes through" if through else "goes round", " / ".join(n[:40] for n in names) or "no pair", dL)
                print("   %s: %s" % (desc[:60], why_t), flush=True)
            if best is None and not through:
                left.append("GAP?  " + desc + "  (geodesic %.2f mm; no move clears the other nets)" % geo)
                continue
            if not through:
                cost, Z, vec, tr, via, dl = best
                fx = apply_tracks(tr, via)
                how = "GAP: %s moved (%.3f,%.3f): copper %+.3f mm (%s)" % (Z.name(b), vec[0], vec[1], dl, why_t)
                fixes.append((fx, desc, how, [p for it, p, q in tr] + [q for it, p, q in tr]))
                continue
            desc += "  [%s]" % why_t                    # (through: made solid below, as tune walked it)
        bw = max(min(X.lim, Y.lim), min(0.20, width_of(X), width_of(Y)))
        p = deep_point(X, mid, L, bw)
        q = deep_point(Y, mid, L, bw)
        bad = clear(NB, net, L, [(p, q, bw / 2)], cl)
        if bad:
            left.append("BRIDGE? " + desc + "  (%s)" % bad)
            continue
        t = pcbnew.PCB_TRACK(b)
        t.SetStart(V(p))
        t.SetEnd(V(q))
        t.SetWidth(F(bw))
        t.SetLayer(L)
        t.SetNet(X.obj.GetNet())
        b.Add(t)
        fx, pts, comp_txt = ("bridge", t), [p, q], ""
        if through:
            fxm, comp_txt, refused = bridge_comp(b, NB, net, sn, mid, cl, X, Y, ps0)
            print("   %s: %s" % (desc[:60], comp_txt + ("; REFUSED: " + refused if refused else "")), flush=True)
            if refused:
                undo_fix(b, fx)
                left.append("BRIDGE? " + desc + "  (%s)" % refused)
                continue
            if fxm:
                fx = ("multi", [fx, fxm])
                for kind, ob, _, _ in fxm[1]:
                    if kind == "trk":
                        pts += [(ob.GetStart().x / 1e6, ob.GetStart().y / 1e6), (ob.GetEnd().x / 1e6, ob.GetEnd().y / 1e6)]
            comp_txt = "; " + comp_txt
        fixes.append((fx, desc, "BRIDGE (%.3f,%.3f)-(%.3f,%.3f) w%.3f%s%s" % (
            p[0], p[1], q[0], q[1], bw, "" if geo is None or geo <= NL.LOOP_MM else " (a loop of %.2f mm made solid)" % geo,
            comp_txt), pts))
    print("fix_necks: %d fix(es) made, %d spot(s) left" % (len(fixes), len(left)), flush=True)

    def save(path):
        pcbnew.ZONE_FILLER(b).Fill(b.Zones())
        pcbnew.SaveBoard(path, b)
    save(dst)
    for rnd in range(1, 4 if drc_on else 1):
        d1 = kicad_drc(dst, NL.MIN_NECK)
        u1 = len(d1.get("unconnected_items", []))
        rn1 = links(b)                              # (ECP5) b as saved: refilled by save()
        old = {vkey(v) for v in d0["violations"]}
        new = [v for v in d1["violations"] if v["type"] != "connection_width" and vkey(v) not in old]
        cw1 = [v for v in d1["violations"] if v["type"] == "connection_width"]
        print("fix_necks: DRC round %d: connection_width %d -> %d, unconnected %d -> %d (ratsnest %d -> %d), %d new "
              "violation(s)" % (rnd, len(cw0), len(cw1), u0, u1, rn0, rn1, len(new)), flush=True)
        if not new and u1 <= u0 and rn1 <= rn0:
            break
        pts = [(i["pos"]["x"], i["pos"]["y"]) for v in new for i in v["items"]]
        back = [k for k, f in enumerate(fixes) if any(math.dist(p, q) < 1.5 for p in pts for q in f[3])] if pts else \
            list(range(len(fixes)))
        for v in new:
            print("   new: %s %s" % (v["type"], " / ".join(i["description"][:50] + " @(%.2f,%.2f)" % (
                i["pos"]["x"], i["pos"]["y"]) for i in v["items"])), flush=True)
        for k in sorted(back, reverse=True):
            undo_fix(b, fixes[k][0])
            left.append("UNDONE " + fixes[k][1] + "  (" + fixes[k][2] + ": KiCad's DRC)")
            del fixes[k]
        save(dst)
    for _, desc, how, _ in fixes:
        print("  FIXED %s  ->  %s" % (desc, how))
    for s in left:
        print("  LEFT  %s" % s)
    if drc_on:
        d2 = kicad_drc(dst, NL.MIN_NECK)
        u2 = len(d2.get("unconnected_items", []))
        rn2 = links(b)
        if jout:
            json.dump(d2, open(jout + "_out.json", "w"), indent=1)
        cw2 = [v for v in d2["violations"] if v["type"] == "connection_width"]
        print("fix_necks: %d fixed; KiCad on OUT: connection_width %d -> %d%s, unconnected %d -> %d (ratsnest %d -> %d), "
              "violations %d -> %d" % (len(fixes), len(cw0), len(cw2), " (KiCad's limit: a floor)" if len(cw2) >= DRC_CAP else "",
                                       u0, u2, rn0, rn2, len(d0["violations"]), len(d2["violations"])))
        for v in cw2:
            print("  KiCad left: %s  %s" % (" / ".join(i["description"][:50] + " @(%.2f,%.2f)" % (
                i["pos"]["x"], i["pos"]["y"]) for i in v["items"]), v["description"].split("actual ")[-1].split(")")[0]))
        if u2 > u0 or rn2 > rn0:
            os.remove(dst)
            print("fix_necks: KiCad's unconnected count grew (DRC %d -> %d, ratsnest %d -> %d): OUT not written" % (
                u0, u2, rn0, rn2))
            return 2
    if ps0 is not None:
        ps1 = run_ps(dst, "after")
        if ps1 is None:
            os.remove(dst)
            print("fix_necks: pair_skew could not run on OUT: OUT not written")
            return 2
        r0, r1 = ps_rows(ps0), ps_rows(ps1)
        moved = [(k, r0[k][0], r1.get(k, (None,))[0]) for k in r0 if r0[k][0] is not None and
                 (r1.get(k, (None,))[0] is None or abs(r1[k][0] - r0[k][0]) >= 0.05)]
        print("fix_necks: pair_skew IN -> OUT: %d row(s), %d moved 0.05 ps or more%s" % (
            len(r0), len(moved), "".join("\n   %s: %+.2f -> %s ps" % (k, s0, "%+.2f" % s1 if s1 is not None else "not measured")
                                         for k, s0, s1 in moved)), flush=True)
        print("fix_necks: pair_skew on OUT: %s" % lane_txt(ps1), flush=True)
        bad = ps_problems(ps0, ps1)
        if bad:
            os.remove(dst)
            print("fix_necks: PAIR_SKEW FAIL (OUT not written):\n   " + "\n   ".join(bad), flush=True)
            return 2
        print("fix_necks: pair_skew PASS: no pair moved more than %.1f ps or newly over its limit" % PS_SKEW, flush=True)
    if drc_on and cw2:
        return 1
    return 1 if left else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
