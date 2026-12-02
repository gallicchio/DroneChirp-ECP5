"""(layout agent 5, 2026-11-26) Antipads round the fast vias that exit on an inner layer (the coordinator's rule from
S1b's f2in2_ap: an F-to-In2 via with 0.6 mm antipads on In3 and B.Cu and 0.7 mm on In4 round its stub is -21.9 dB at
5 GHz, -24.7 at 3.75; without them -17.5).

Every via of a fast net (the 5 GHz clock legs that run on In2, routes.IN2_FIRST, and the DCU pairs: the nets on the
FPGA's SerDes balls) whose copper joins it on an inner layer gets a rule area (no zone fills) of ANTIPAD_R round it on
every copper layer outside the span of the layers it is joined on: an F-to-In2 via's stub runs In2 -> B, so In3, In4 and
B; a B-to-In2 via's runs In2 -> F, so In1 and F.  In4 takes ANTIPAD_R_IN4.  A via joined on F and B alone has no stub and
gets none.  The rule areas are named "ANTIPAD:<net>" so tools/launch_check.py --in2 can treat the hole as the line's own.

    DRONECHIRP_ANTIPAD_R (mm, default 0.8; 0 = off), DRONECHIRP_ANTIPAD_R_IN4 (default 0.9): the target
    DRONECHIRP_ANTIPAD_R_MIN (default 0.6), DRONECHIRP_ANTIPAD_R_MIN_IN4 (default 0.7): the floor
"""
import math, os, re
import pcbnew
import stack as ST               # (Layout agent 10, 2026-11-27, P31) the stack: 8 layers by default

# (layout agent 6, 2026-11-26, the coordinator from S1b's final via runs, worst S11 at 5 GHz against -21 dB: F-In2 with
# 0.6/0.7 holes -21.9, 0.8/0.9 -24.8; B-In2 bare -19.9, 0.6 -23.9, 0.8 -25.6; F-B through bare -23.4) the target radius
# is 0.8 mm (In4 0.9) from the via's centre; the floor 0.6 (In4 0.7).  A hole shrinks toward the floor only where the
# target would cut under a neighbouring track's reference; one that would need to go below the floor is laid at the
# floor and counted as a failure (target 0).
ANTIPAD_R = float(os.environ.get("DRONECHIRP_ANTIPAD_R", "0.8"))
ANTIPAD_R_IN4 = float(os.environ.get("DRONECHIRP_ANTIPAD_R_IN4", "0.9"))
ANTIPAD_R_MIN = float(os.environ.get("DRONECHIRP_ANTIPAD_R_MIN", "0.6"))
ANTIPAD_R_MIN_IN4 = float(os.environ.get("DRONECHIRP_ANTIPAD_R_MIN_IN4", "0.7"))
# DRONECHIRP_ANTIPAD_SPAN (layout agent 6, 2026-11-26, the coordinator's answer):
#   "branch" (default): the stub layers past the joined span (F+In2 -> In3, In4, B; B+In2 -> In1, F) and, within the
#       span, only the layers of a branch the barrel carries beyond the line layer (Q2's F+In2+B vias: In2 -> B feeds
#       R113/R114, so In3 and In4).  The main F-to-In2 transition's In1 keeps its standard clearance (S1b's model).
#   "outside": the stub layers only;  "all": every layer the via passes without joining (In1 too; agent 5's, withdrawn)
SPAN = os.environ.get("DRONECHIRP_ANTIPAD_SPAN", "branch")
SPAN_ALL = SPAN == "all"
LAST = {}                        # the last add()'s counts (gen/board.py prints them; the target is 0 below the floor)
GND_REACH = 1.0                  # (the coordinator's rules (b), (c)) a fast via's ground via within this, joined to the
GND_LAYERS = ("In1.Cu", "In3.Cu", "In4.Cu")   # ground fills on these layers, its pad overlapping each past every hole
if ST.L8:                        # (8 layers: the three planes, In1, In3, In6)
    GND_LAYERS = tuple(ST.PLANES)
GND_OVERLAP = 0.15               # by this, and (measured, KiCad 10's filler on a c3 copy, layout agent 6) with its centre
GND_CENTRE_OUT = 0.05            # this far outside the hole: a ground via whose centre lies inside a no-fill rule area
#                                  is not joined on that layer at all (its ring is dropped and the fill backs off the drill
#                                  by the hole clearance, about 0.35 mm), however far its pad overlaps the fill
# (Layout agent 10, 2026-11-27) the stack's copper top down (8 layers: In1-In6); the B side's reference plane (6 layers
# In4, 8 layers In6, the same 0.2104 mm over B) takes ANTIPAD_R_IN4, its "_IN4" names kept for that role
STACK = tuple(ST.CU)
LAST_I = len(STACK) - 1                      # B.Cu's index
REFB_I = STACK.index(ST.REF_B)
NAME = "ANTIPAD:"
RVB_W_IN2 = ST.W_IN2_50          # revb_plan.W_RF_IN2: the In2 50 ohm line (6 layers 0.22, 8 layers 0.17)
# (Layout agent 10, 2026-11-27; the coordinator's 8-layer rule from S4's via models, CLAUDE_CODE_CHAT "the antipad rule
# does not carry over to 8 layers"; spec -20 dB to 6 GHz) On 8 layers In1 is 0.2 mm above In2 (0.4 on 6), so the barrel's
# run through In1 in an F-to-In2 transition is a large shunt C: an F-In2 fast via (and B-In5, its mirror) is holed on
# every layer it does not join, In1 (In6) included, at R8_F2IN2 (B's or F's reference plane, In6 / In1, at
# R8_F2IN2_REF), the floor R8_F2IN2_MIN 0.7 mm (the reference plane's R8_F2IN2_REF_MIN 0.8: S4's run, -22.0 dB to 6 GHz;
# 0.6 fails), the target 0.8 where room allows: stub-only it was -16.8 dB to 6 GHz, all
# layers at 0.8 -25.1 dB.  F-In5 and B-In2 (its mirror) and In2-In5: every layer not joined at R8_OTHER (0.6 mm; In2-In5's
# In4 0.7), which passes (-21.6 / -31.2 dB; 0.8 is too much for F-In5, -17.5).  F-B through vias stay unholed (-29.5).
R8_F2IN2 = float(os.environ.get("DRONECHIRP_ANTIPAD8_F2IN2", "0.8"))
R8_F2IN2_REF = float(os.environ.get("DRONECHIRP_ANTIPAD8_F2IN2_REF", "0.9"))
R8_F2IN2_MIN = float(os.environ.get("DRONECHIRP_ANTIPAD8_F2IN2_MIN", "0.7"))       # (S4's 0.7 run: -22.0 dB to 6 GHz)
R8_F2IN2_REF_MIN = float(os.environ.get("DRONECHIRP_ANTIPAD8_F2IN2_REF_MIN", "0.8"))   # (the reference plane's floor)
R8_OTHER = float(os.environ.get("DRONECHIRP_ANTIPAD8_OTHER", "0.6"))
R8_IN25_IN4 = 0.7


def rule8(J):
    """The 8-layer holes of a via joined on the stack indices J (0 F, 1 In1, 2 In2, ..., 6 In6, 7 B): {index: (target,
    floor)}, or None where the six-layer stub rule applies (an exit on In4 alone)."""
    if not ST.L8 or not (J - {0, LAST_I}):
        return None if (J - {0, LAST_I}) else {}
    i2, i5, i1, i6 = STACK.index("In2.Cu"), STACK.index("In5.Cu"), STACK.index("In1.Cu"), STACK.index("In6.Cu")
    free = [i for i in range(LAST_I + 1) if i not in J]
    if i2 in J and i5 in J:                                   # In2-In5
        return {i: ((R8_IN25_IN4 if STACK[i] == "In4.Cu" else R8_OTHER),) * 2 for i in free}
    if i2 in J and 0 in J:                                    # F-In2 (and F+In2+B, the branch to B)
        return {i: ((R8_F2IN2_REF, R8_F2IN2_REF_MIN) if i == i6 else (R8_F2IN2, R8_F2IN2_MIN)) for i in free}
    if i5 in J and LAST_I in J and 0 not in J:                # B-In5, F-In2's mirror
        return {i: ((R8_F2IN2_REF, R8_F2IN2_REF_MIN) if i == i1 else (R8_F2IN2, R8_F2IN2_MIN)) for i in free}
    if i2 in J or i5 in J:                                    # B-In2, F-In5 (and F+In5+B)
        return {i: (R8_OTHER, R8_OTHER) for i in free}
    return None


def rule8_router(Lset):
    """rule8 for a via joined on router layers Lset (0 F, 1 In2, 2 B, 3 In5, 4 In4): its holes' largest (target, floor),
    or None (no 8-layer rule)."""
    if not ST.L8:
        return None
    m = {0: 0, 1: STACK.index("In2.Cu"), 2: LAST_I, 3: STACK.index("In5.Cu"), 4: STACK.index("In4.Cu")}
    h = rule8({m[L] for L in Lset if L in m})
    if not h:
        return None
    return max(t for t, f in h.values()), max(f for t, f in h.values())
IN2_REACH = RVB_W_IN2 / 2 + 3 * RVB_W_IN2   # launch_check --in2: In3 fill this far from the line's centre


# (Layout agent 11's gates helper, 2026-12-01, the coordinator: one fast-net list) DRONECHIRP_ANTIPAD_NETS=pairs (the
# default): and every net along both legs of each sim/pair_skew.py row of this board, through its series parts: the list
# routes.gnss_fast_nets takes for P29 and tools/launch_check.py's gates take for the return vias and the GNSS keep-out
# (DLY_IN/OUT, REF_MON, U104's outputs, the loop and injection lines come in; the GNSS chains' own G0_/G1_ nets too
# unless DRONECHIRP_ANTIPAD_GNSS=0: their P30 wall tunnels were modelled without holes).  "serdes": as until now.
NETS_MODE = os.environ.get("DRONECHIRP_ANTIPAD_NETS", "pairs")
NETS_GNSS = os.environ.get("DRONECHIRP_ANTIPAD_GNSS", "1") != "0"
# the P30 wall tunnels' vias (a GNSS chain net's via at an end of an inner segment of its net no longer than 2 mm:
# tools/launch_check.py _p30_tunnel) are never holed: the tunnel is a via, 1.6 mm of In2 and a via between flank ground
# vias 1.0 mm or nearer, and S4's P30 model has no antipads there (a 0.8 mm hole would swallow the flank vias)
P30_HOLES = os.environ.get("DRONECHIRP_ANTIPAD_P30", "0") == "1"


def leg_nets(board):
    """Every net along both legs of each sim/pair_skew.py row (routes._pair_skew_legs: the leg's first net and the net
    past each series part), by full name, read from the board's own pads."""
    import routes
    full, by_ref = {}, {}
    for fp in board.GetFootprints():
        for p in fp.Pads():
            n = p.GetNetname()
            if n:
                full.setdefault(n.split("/")[-1], n)
                by_ref.setdefault(fp.GetReference(), set()).add(n)
    out = set()
    for net0, series in routes._pair_skew_legs():
        cur = full.get(net0.split("/")[-1])
        if cur is None:
            continue
        legs = [cur]
        for ref in series:
            nets = by_ref.get(ref, set()) - {cur}
            if len(nets) != 1:
                break
            cur = next(iter(nets))
            legs.append(cur)
        out.update(n for n in legs if n.split("/")[-1] != "GND")
    if not NETS_GNSS:
        out = {n for n in out if not re.match(r"G[01]_", n.split("/")[-1])}
    return out


def fast_nets(board):
    """The nets the rule covers: routes.IN2_FIRST, every net on a SerDes ball of the FPGA (gen/bga.SERDES) and, with
    NETS_MODE "pairs", leg_nets()."""
    import bga, routes
    out = set(routes.IN2_FIRST)
    balls = {b for pair in bga.SERDES for b in pair}
    for fp in board.GetFootprints():
        if fp.GetReference() != bga.REF:
            continue
        for p in fp.Pads():
            if p.GetNumber() in balls and p.GetNetname():
                out.add(p.GetNetname())
    if NETS_MODE == "pairs":
        out |= leg_nets(board)
    return out


def _joined_layers(board, via, tracks, pads):
    """The stack indices of the layers on which the via's own net's copper meets it (tracks ending on it, pads it sits in)."""
    pos, code = via.GetPosition(), via.GetNetCode()
    r = via.GetWidth(pcbnew.F_Cu) // 2
    out = set()
    for t in tracks.get(code, ()):
        for e in (t.GetStart(), t.GetEnd()):
            if (e - pos).EuclideanNorm() <= r + t.GetWidth() // 2:
                ln = board.GetLayerName(t.GetLayer())
                if ln in STACK:
                    out.add(STACK.index(ln))
    for p in pads.get(code, ()):
        for i, ln in enumerate(STACK):
            if p.IsOnLayer(board.GetLayerID(ln)) and p.HitTest(pos):
                out.add(i)
    return out


def _circle(board, x, y, r, layer, name, n=24):
    z = pcbnew.ZONE(board)
    z.SetIsRuleArea(True)
    z.SetZoneName(name)
    for setter, v in (("SetDoNotAllowZoneFills", True), ("SetDoNotAllowCopperPour", True), ("SetDoNotAllowTracks", False),
                      ("SetDoNotAllowVias", False), ("SetDoNotAllowPads", False), ("SetDoNotAllowFootprints", False)):
        if hasattr(z, setter):
            getattr(z, setter)(v)
    ls = pcbnew.LSET()
    ls.AddLayer(layer)
    z.SetLayerSet(ls)
    ol = z.Outline()
    ol.NewOutline()
    rr = r / math.cos(math.pi / n)                # the polygon circumscribes the circle: the hole is at least r
    for k in range(n):
        a = 2 * math.pi * k / n
        ol.Append(int(x + rr * 1e6 * math.cos(a)), int(y + rr * 1e6 * math.sin(a)))
    board.Add(z)


def add(board, log=print):
    """Lay the rule areas.  Returns (vias given antipads, rule areas laid)."""
    if ANTIPAD_R <= 0:
        return 0, 0
    for z in list(board.Zones()):                 # (a board built before keeps none of an older run's)
        if z.GetIsRuleArea() and z.GetZoneName().startswith(NAME):
            board.Remove(z)
    # (Layout agent 11's gates helper, 2026-12-01) by short name: routes.IN2_FIRST's are short, the SerDes balls' come
    # with their sheet path, and a via's GetNetname() is the full one, so CLK_SM_P/N ("/Telemetry: .../CLK_SM_P")
    # matched neither and got no antipads at all on la10_k2 (Q0 and Q2, "Net-(U103-Q0)", have no path and did)
    nets = {n.split("/")[-1] for n in fast_nets(board)}
    tracks, pads = {}, {}
    for t in board.GetTracks():
        if t.GetClass() == "PCB_TRACK" or t.GetClass() == "PCB_ARC":
            tracks.setdefault(t.GetNetCode(), []).append(t)
    for fp in board.GetFootprints():
        for p in fp.Pads():
            pads.setdefault(p.GetNetCode(), []).append(p)
    # the neighbouring tracks' references a hole may not cut (a pair's two legs are one transition):
    # - the other nets' In2 50 ohm lines: In3 below and In1 above, out to IN2_REACH (launch_check --in2's w/2 + 3w);
    # - (layout agent 6) the other RF, fast and FAST_F nets' tracks on F (In1 is their reference) and on B (In4), out to
    #   w/2 + 3w of each.  Slow lines' references may be holed: their edges are not signal paths at these rates.
    # A hole stops 0.02 mm short of a reference's reach.  refs: {layer index of the hole: [(net, a, b, reach)]}
    w0 = RVB_W_IN2
    refs = {1: [], 3: [], REFB_I: []}
    keep = set(nets) | _rf_and_fast()
    for t in board.GetTracks():
        if t.GetClass() != "PCB_TRACK":
            continue
        ln, w = board.GetLayerName(t.GetLayer()), pcbnew.ToMM(t.GetWidth())
        seg = (t.GetNetname(), _mm(t.GetStart()), _mm(t.GetEnd()))
        if ln == "In2.Cu" and (abs(w - w0) < 0.003 or (ST.W_IN2_BRIDGE and abs(w - ST.W_IN2_BRIDGE) < 0.003)):
            refs[1].append(seg + (IN2_REACH,))
            refs[3].append(seg + (IN2_REACH,))
        elif ln == "In2.Cu" and ST.PAIR_INNER and abs(w - ST.PAIR_INNER[0]) < 0.003:
            # (the gates helper) the coupled 0.12 mm legs too: launch_check --in2 checks them on In1 and In3 out to
            # w/2 + 3w, and another fast net's hole was free to cut under one
            refs[1].append(seg + (w / 2 + 3 * w,))
            refs[3].append(seg + (w / 2 + 3 * w,))
        elif ln in ("F.Cu", "B.Cu") and t.GetNetname().split("/")[-1] in keep:
            refs[1 if ln == "F.Cu" else REFB_I].append(seg + (w / 2 + 3 * w,))
    plan = []
    p30_skipped = []
    for v in list(board.GetTracks()):
        if v.GetClass() != "PCB_VIA" or v.GetNetname().split("/")[-1] not in nets:
            continue
        J = _joined_layers(board, v, tracks, pads)
        if not J or not (J - {0, LAST_I}):         # no inner layer joined: no inner exit
            continue
        if not P30_HOLES and re.match(r"G[01]_", v.GetNetname().split("/")[-1]):
            pv, rv = v.GetPosition(), v.GetWidth(pcbnew.F_Cu) // 2
            if any(t.GetClass() == "PCB_TRACK" and board.GetLayerName(t.GetLayer()) not in ("F.Cu", "B.Cu")
                   and t.GetLength() <= pcbnew.FromMM(2.0)
                   and min((t.GetStart() - pv).EuclideanNorm(), (t.GetEnd() - pv).EuclideanNorm()) <= rv
                   for t in tracks.get(v.GetNetCode(), ())):
                p30_skipped.append(v.GetNetname().split("/")[-1])
                continue
        lo, hi = min(J), max(J)
        r8 = rule8(J)                              # (Layout agent 10: the 8-layer rule, S4's via models)
        if r8 is not None:
            outside = sorted(r8)
        elif SPAN_ALL:
            outside = [i for i in range(LAST_I + 1) if i not in J]
        else:
            outside = [i for i in range(LAST_I + 1) if i < lo or i > hi]          # the stub
            if SPAN == "branch" and 0 in J and LAST_I in J:
                # joined on both outer layers and an inner one: the main transition runs from F to the line layer
                # (U103's F escape to Q2's In2 line), and the barrel on past the line layer to B is a branch (R113/R114's
                # B stubs): hole the layers it passes there.  In1, in the main transition, stays standard.
                line = max(i for i in J if 0 < i < LAST_I)
                outside += [i for i in range(line + 1, LAST_I) if i not in J]
        if not outside:
            continue
        p = v.GetPosition()
        q = _mm(p)
        me = _pair(v.GetNetname())
        d_other = min([_pt_seg(q, a, b) for i in (1, 3) for n, a, b, _ in refs[i] if _pair(n) != me] or [99.0])
        holes = {}
        for i in outside:
            r0 = ANTIPAD_R_IN4 if i == REFB_I else ANTIPAD_R
            floor = ANTIPAD_R_MIN_IN4 if i == REFB_I else ANTIPAD_R_MIN
            if r8 is not None:
                r0, floor = r8[i]
            r = min([r0] + [_pt_seg(q, a, b) - reach - 0.02 for n, a, b, reach in refs.get(i, ()) if _pair(n) != me])
            holes[i] = [r, floor, r0, "reference"]
        plan.append(dict(v=v, p=p, q=q, J=J, holes=holes, d_other=d_other))
    # (layout agent 6, 2026-11-26, the coordinator's rule (b)) each fast via's ground via within GND_REACH must join the
    # In1, In3 and In4 fills: its pad overlapping the fill past every hole on those layers by GND_OVERLAP.  Where the best
    # ground via (the one needing least) does not, those holes shrink toward the floor until it does (counted in shrunk);
    # routes.return_vias first tries a ground via of the via's own 0.85-1.0 mm out, rule (a)
    gvias = [(_mm(t.GetPosition()), pcbnew.ToMM(t.GetWidth(pcbnew.F_Cu)) / 2) for t in board.GetTracks()
             if t.GetClass() == "PCB_VIA" and t.GetNetname() == "GND"]
    nog = []
    for e in plan:
        q = e["q"]
        cands = [(g, rg, math.hypot(g[0] - q[0], g[1] - q[1])) for g, rg in gvias
                 if abs(g[0] - q[0]) <= GND_REACH and abs(g[1] - q[1]) <= GND_REACH]
        cands = [c for c in cands if c[2] <= GND_REACH]
        if not cands:
            nog.append("%s (%.2f, %.2f)" % (e["v"].GetNetname().split("/")[-1], q[0], q[1]))
            continue
        best = None
        for g, rg, _ in cands:
            # the holes on ground layers (In1, In3, In4) of every planned via near g that its pad must clear
            need = []
            for f in plan:
                dg = math.hypot(g[0] - f["q"][0], g[1] - f["q"][1])
                for i, h in f["holes"].items():
                    rmax = min(dg + rg - GND_OVERLAP, dg - GND_CENTRE_OUT)
                    if STACK[i] in GND_LAYERS and h[0] > rmax + 1e-6:
                        need.append((f, i, rmax))
            cost = sum(f["holes"][i][0] - rmax for f, i, rmax in need)
            if best is None or cost < best[0]:
                best = (cost, need)
        for f, i, rmax in best[1]:
            h = f["holes"][i]
            if rmax < h[0]:
                h[0] = rmax                        # (below the floor: laid at the floor and counted, below)
                h[3] = "ground via"
    nv = na = short = shrunk = 0
    shrunk_at = []
    for e in plan:
        v, p, q, J = e["v"], e["p"], e["q"], e["J"]
        sizes = []
        for i, (r, floor, r0, why) in sorted(e["holes"].items()):
            if r < r0 - 1e-6:                      # toward the floor: informational
                shrunk += 1
                if r < floor - 1e-6:               # below the floor: the failure (laid at the floor)
                    short += 1
                    shrunk_at.append("%s %s needs %.2f (%s)" % (v.GetNetname().split("/")[-1], STACK[i], max(r, 0.0), why))
                    r = floor
            _circle(board, p.x, p.y, r, board.GetLayerID(STACK[i]), NAME + v.GetNetname())
            sizes.append("%s %.2f%s" % (STACK[i], r, "" if r >= r0 - 1e-6 else " (%s)" % why))
            na += 1
        nv += 1
        d_other = e["d_other"]
        log("   ANTIPAD %s at (%.2f, %.2f): joined on %s; holes %s%s" % (
            v.GetNetname().split("/")[-1], q[0], q[1], "+".join(STACK[i] for i in sorted(J)), ", ".join(sizes),
            "" if d_other > 2.0 else " (another net's In1/In3 reference line %.2f mm away)" % d_other))
    if p30_skipped:
        log("   ANTIPAD: %d P30 wall-tunnel vias left without holes (%s)" % (len(p30_skipped), " ".join(sorted(set(p30_skipped)))))
    if nog:
        log("   ANTIPAD: %d fast vias with holes have no ground via within %.1f mm: %s" % (len(nog), GND_REACH, "; ".join(nog)))
    LAST.clear()
    LAST.update(vias=nv, areas=na, shrunk=shrunk, below_floor=short, span=SPAN, at=shrunk_at, no_gnd=len(nog))
    if ST.L8:                                      # (the 8-layer rule's own targets and floors, rule8)
        log("   ANTIPAD SHRUNK: %d below the target (informational); BELOW FLOOR: %d (target 0; 8 layers: F-In2/B-In5 "
            "%.2f (ref %.2f), floor %.2f; F-In5/B-In2/In2-In5 %.2f)%s" % (shrunk, short, R8_F2IN2, R8_F2IN2_REF,
                                                                    R8_F2IN2_MIN, R8_OTHER,
                                                                    (": " + "; ".join(shrunk_at)) if shrunk_at else ""))
        return nv, na
    log("   ANTIPAD SHRUNK: %d below the target %.2f/%.2f (informational); BELOW FLOOR %.2f/%.2f: %d (target 0)%s" % (
        shrunk, ANTIPAD_R, ANTIPAD_R_IN4, ANTIPAD_R_MIN, ANTIPAD_R_MIN_IN4, short,
        (": " + "; ".join(shrunk_at)) if shrunk_at else ""))
    return nv, na


def gnd_check(board, pcb=None, log=print):
    """(layout agent 6, 2026-11-26, the coordinator's rule (c)) After the final fill: every fast via (fast_nets' and the
    pair legs' and injection lines' that tools/launch_check.py --return-vias covers) has a GND via within GND_REACH
    whose pad the GND fills on In1, In3 and In4 all reach.  Prints "GND VIA UNJOINED: n of m" (target 0) and returns n."""
    import sys, board_info as BI
    short = lambda n: n.split("/")[-1]
    names = {short(n) for n in fast_nets(board)}
    if pcb:
        # the pair legs as launch_check --return-vias finds them (sim/pair_skew needs numpy, which KiCad's Python lacks:
        # the system Python reads the saved board)
        import json, subprocess
        code = ("import sys, json; sys.path[:0] = [%r, %r]; import launch_check as LC; "
                "print(json.dumps(sorted({v['net'].split('/')[-1] for v in LC.return_vias(%r)[0]})))"
                % (os.path.join(BI.ROOT, "tools"), os.path.join(BI.ROOT, "sim"), pcb))
        try:
            r = subprocess.run(["/usr/bin/python3", "-c", code], capture_output=True, text=True, timeout=600,
                               cwd=BI.ROOT, env={k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "LD_"))})
            names |= set(json.loads(r.stdout.strip().splitlines()[-1]))
        except Exception as ex:                    # (the check still runs on fast_nets alone)
            log("   GND VIA check: the pair legs not read (%s)" % str(ex)[:200])
    fills = {}
    for ln in GND_LAYERS:
        lid = board.GetLayerID(ln)
        fills[ln] = [z.GetFilledPolysList(lid) for z in board.Zones()
                     if not z.GetIsRuleArea() and z.GetNetname() == "GND" and z.IsOnLayer(lid)]
    gv = [(t.GetPosition(), t.GetWidth(pcbnew.F_Cu), t.GetDrillValue()) for t in board.GetTracks()
          if t.GetClass() == "PCB_VIA" and t.GetNetname() == "GND"]

    def joined(pos, w, drill):
        r_in, r_out = (drill / 2 + w / 2) / 2, w / 2 + pcbnew.FromMM(0.03)
        pts = [pcbnew.VECTOR2I(int(pos.x + r * math.cos(k * math.pi / 6)), int(pos.y + r * math.sin(k * math.pi / 6)))
               for r in (r_in, r_out) for k in range(12)]
        return all(any(ps.Contains(pt) for ps in fills[ln] for pt in pts) for ln in GND_LAYERS)
    reach = pcbnew.FromMM(GND_REACH)
    m, bad = 0, []
    for v in board.GetTracks():
        if v.GetClass() != "PCB_VIA" or v.GetNetname() == "GND" or short(v.GetNetname()) not in names:
            continue
        m += 1
        p = v.GetPosition()
        near = [g for g in gv if abs(g[0].x - p.x) <= reach and abs(g[0].y - p.y) <= reach
                and (g[0] - p).EuclideanNorm() <= reach]
        if not any(joined(*g) for g in near):
            q = _mm(p)
            bad.append("%s (%.2f, %.2f)%s" % (short(v.GetNetname()), q[0], q[1], "" if near else " none within 1.0"))
    log("GND VIA UNJOINED: %d of %d fast vias (target 0; a GND via within %.1f mm joined to the %s fills)%s" % (
        len(bad), m, GND_REACH, ", ".join(l.split(".")[0] for l in GND_LAYERS), (": " + "; ".join(bad[:40])) if bad else ""))
    return len(bad)


def _rf_and_fast():
    """The RF class's nets (build/netclasses.json) and routes.FAST_F's: their F and B tracks' references are kept."""
    import json, board_info as BI, routes
    out = set(routes.FAST_F)
    try:
        out |= {n.split("/")[-1] for n in json.load(open(os.path.join(BI.ROOT, "build", "netclasses.json")))["RF"]}
    except Exception:
        pass
    return out


def r_plain(v):
    """The fill's own knockout round a via's drill (no pad on an unjoined inner layer: drill/2 + 0.2 mm)."""
    return pcbnew.ToMM(v.GetDrillValue()) / 2 + 0.2


def _mm(p):
    return (pcbnew.ToMM(p.x), pcbnew.ToMM(p.y))


def _pair(n):
    return re.sub(r"_[PN](?=\)?$)", "", n.split("/")[-1])


def _pt_seg(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 < 1e-12 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L2))
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)
