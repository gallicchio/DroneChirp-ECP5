"""railplan.py - the rails by plan (Layout agent 11's long-nets and rails helper, 2026-12-01; the coordinator's decision
on strategy review B2: "In4 in the zone drawn by hand as a split plane: one polygon a rail over its loads, the feeds
across the centre bridge as planned pours, a via at every supply pin beside its capacitor.  Take every rail and GND
off the router's net list").

DRONECHIRP_RAILS_PLANNED=1 turns it on (default 0 until its gate passes and Layout agent 11 folds it in).  Then:

1. **The table, gen/in4_plan.json** (DRONECHIRP_IN4_PLAN names another): "polys", each {name, rail, layer, priority,
   pts (placement frame, mm), reach (the pads the polygon must hold), anchors ([ref, pad, x, y]: where those parts stood
   when the polygon was drawn)}, and "spines", each {name, rail, from [ref, pad], w, pts}.  load() refuses a polygon
   loudly ("IN4 PLAN REFUSED") if an anchor has moved more than ANCHOR_TOL or a pad it must reach lies outside it, and
   the build goes on without that polygon (the rail pass then joins those pads as it can, and the gate shows it).
   routes.supply_pours lays the polygons in place of routes.IN2_POURS' entry for each rail the table names.
2. **Spines** (spines(), called in routes.power_hops before the hops): a planned In4 track from the rail's shunt across
   the bridge and along its polygon to each point of "pts", searched on In4 inside the polygon (so it steps round a
   through-hole pad or a jack's void).  A pour lets other nets' vias through, and a narrow strip of it can be cut by
   them; a track cannot, so the spine keeps the strip whole whatever the signals do later.  The hops of that rail are
   then searched from the polygon, and come out as the last millimetres to each load.
3. **The sense-only pads** (sense_pads()): an INA's IN+/IN- pin, a pin of type "input", a resistor of 1 kohm or more, a
   test point, on a rail or an ISNS_/VBUS_S net.  They carry no current: they keep their fan-out (routes.power_pins
   no longer takes it away), and tap_pass() joins each to its net at 0.15 mm with the 0.3/0.15 mm via before the rail
   pass can lay a power-class track to it.
4. **The rail pass** (rail_pass(), at the end of routes.plan_and_route, before any signal is routed): a second fan-out
   for the pour nets' pads still off their pour (the 0.3/0.15 mm via, a 0.2 mm stub), then every rail, ISNS, input and
   heater net still in pieces joined at its kind's widths as routes.autoroute would (and once more with the small via
   and 0.15 mm as a last width), widened, and reported pad by pad ("RAIL PLAN" lines, <out>/rail_plan.json).
5. **Off the router:** routes.autoroute then takes no net of kind pwr, pwr5, vin, heat or gnd.
"""
import json, math, os, time
import routing as RT
import router as RR
import stack as ST
import coarse as CM

ON = os.environ.get("DRONECHIRP_RAILS_PLANNED", "0") == "1"
HERE = os.path.dirname(os.path.abspath(__file__))
FILE = os.environ.get("DRONECHIRP_IN4_PLAN", os.path.join(HERE, "in4_plan.json"))
ANCHOR_TOL = 0.05                                 # mm: an anchor pad further than this from where the table has it
SENSE_OHMS = 1000.0                               # a resistor of this value or more on a rail only senses
TAPS = os.environ.get("DRONECHIRP_RAIL_TAPS", "1") == "1"
# (the coordinator's rule, 2026-12-01: "power and ground vias at their class size, 0.45/0.25 mm, not the 0.30/0.15
# signal size") the second tries with the 0.3/0.15 mm via are OFF; =1 shows how many pads only the small via reaches
SMALL = os.environ.get("DRONECHIRP_RAIL_SVIA", "0") == "1"
# a sense tap carries no current, but its net is a rail: (ECP5 layout agent 12, rails helper) the rails' 0.45/0.25 mm via
# by default now, the coordinator's class-size rule ("svia": the signals' 0.30/0.15, as the long-nets helper had it)
TAP_VIA = os.environ.get("DRONECHIRP_RAIL_TAP_VIA", "via")
GND_VIA_MM = float(os.environ.get("DRONECHIRP_GND_VIA_MM", "1.5"))   # a ground via this near every ground pad (0: off)
NEAR = float(os.environ.get("DRONECHIRP_RAIL_NEAR", "3.0"))   # mm: the rails' short connections joined first (0: off)
PASS_CLASS = os.environ.get("DRONECHIRP_RAIL_PASS_CLASS", "0") == "1"
TAP_MAP = float(os.environ.get("DRONECHIRP_TAP_MAP", "30"))   # mm: a planned search longer than this takes coarse.map
RAIL_KINDS = ("pwr", "pwr5", "vin", "heat")
TRUNK_W = 0.4                                     # mm: a rail track this wide or wider is a trunk (tools/rules_check.py)
_plan = None


def _short(n):
    return n.split("/")[-1]


def _inside(x, y, pts):
    return RT.point_in_poly(x, y, pts)


def load(pads, log=print):
    """The table, checked against the board: {"polys": [...], "spines": [...]} with the refused polygons left out."""
    global _plan
    if _plan is not None:
        return _plan
    _plan = {"polys": [], "spines": [], "rails": set(), "file": None}
    if not ON:
        return _plan
    if not os.path.exists(FILE):
        log("copper: IN4 PLAN: no table at %s; the rails keep routes.IN2_POURS" % FILE)
        return _plan
    d = json.load(open(FILE))
    _plan["file"] = FILE
    # (rails helper 2) a table drawn round the lanes (v6) names the lane guard it was drawn for ("lane_guard": "carve");
    # DRONECHIRP_LANE_GUARD in the environment still wins
    global LANE_GUARD
    if d.get("lane_guard") and "DRONECHIRP_LANE_GUARD" not in os.environ:
        LANE_GUARD = d["lane_guard"]
    refused = 0
    for p in d.get("polys", []):
        why = []
        for ref, num, x, y in p.get("anchors", []):
            xy = pads.xy.get((ref, str(num)))
            if xy is None:
                why.append("anchor %s.%s is not on the board" % (ref, num))
            elif math.hypot(xy[0] - x, xy[1] - y) > ANCHOR_TOL:
                why.append("anchor %s.%s moved %.2f mm, to (%.2f, %.2f)" % (ref, num, math.hypot(xy[0] - x, xy[1] - y),
                                                                             xy[0], xy[1]))
        pts = [tuple(q) for q in p["pts"]]
        for name in p.get("reach", []):
            ref, num = name.rsplit(".", 1)
            xy = pads.xy.get((ref, num))
            if xy is None:
                why.append("%s is not on the board" % name)
            elif _short(pads.net.get((ref, num), "")) != p["rail"]:
                why.append("%s is on %s now" % (name, _short(pads.net.get((ref, num), "")) or "no net"))
            elif not _inside(xy[0], xy[1], pts):
                why.append("%s at (%.2f, %.2f) lies outside it" % (name, xy[0], xy[1]))
        if why:
            refused += 1
            log("   IN4 PLAN REFUSED %s (%s): %s" % (p.get("name", "?"), p["rail"], "; ".join(why[:6])))
            continue
        _plan["polys"].append(dict(p, pts=pts))
        _plan["rails"].add(p["rail"])
    names = {p.get("name") for p in _plan["polys"]}
    for s in d.get("spines", []):
        if s.get("poly") and s["poly"] not in names:
            log("   IN4 PLAN REFUSED spine %s: its polygon %s was refused" % (s.get("name", "?"), s["poly"]))
            refused += 1
            continue
        _plan["spines"].append(s)
    log("copper: IN4 PLAN %s: %d polygons for %d rails (%s), %d spines; %d refused" % (
        os.path.basename(FILE), len(_plan["polys"]), len(_plan["rails"]), " ".join(sorted(_plan["rails"])),
        len(_plan["spines"]), refused))
    return _plan


def rails(pads):
    """The short names of the rails the table gives a polygon (empty with the knob off)."""
    return load(pads)["rails"]


def pours(pads, layer_of):
    """The table's polygons as routes.supply_pours' entries: (net, layer, polygon, priority, clearance, min width,
    connection), the lowest priority first (the router's owner map keeps the last one written)."""
    out = []
    for p in sorted(load(pads)["polys"], key=lambda p: p.get("priority", 3)):
        out.append((p["rail"], layer_of(p.get("layer", ST.POUR_ZONE)), list(p["pts"]), p.get("priority", 3),
                    p.get("clearance", 0.2), p.get("min_width", 0.25), p.get("connect", "solid")))
    return out


# ---- the lanes and the split plane -------------------------------------------------------------------------------------
# (ECP5 layout agent 12, rails helper; the coordinator, 2026-12-01: "the In4 polygons must stay clear of the In5 lanes: a
# lane's reference must not be cut")  In5 lies between In4 (the split plane) and In6.  DRONECHIRP_LANE_GUARD:
#   clear (default): the lane pass may not lay In5 copper under a rail's In4 pour or within LANE_GAP of it;
#   edge: only not within LANE_GAP of a rail pour's edge (a lane wholly under a rail is referenced to it);
#   off: as before.
# After the lanes, the In4 cells over every In5 lane track (and LANE_GAP either side) are given to GND in the router's
# owner map: no rail track (a hop, a spine) and no other net's In4 track can cross a lane's reference later; vias still
# may (a via's antipad is not a cut edge).
LANE_GUARD = os.environ.get("DRONECHIRP_LANE_GUARD", "clear")
LANE_GAP = float(os.environ.get("DRONECHIRP_LANE_GAP", "0.5"))


def _l5():
    return ST.ROUTER.index("In5.Cu") if "In5.Cu" in ST.ROUTER else None


LANE_OWN_MM = float(os.environ.get("DRONECHIRP_LANE_OWN_MM", "3.0"))


def lane_guard_before(R, log=print, own_pads=()):
    """Bar In5 under the rails' In4 pours for the lane pass (LANE_GUARD); returns what lane_guard_after restores.
    own_pads: the lanes' own pads (x, y): within LANE_OWN_MM of one, a lane's fan-out via may stand in a pour (ECP5
    layout agent 12, 2026-12-01: U104 sits inside RF-A, and with every via there barred OUT0, OUT3 and REF_MON found no
    centreline: "the ends not joined")."""
    L5, L4 = _l5(), ST.IN4
    if not ON or LANE_GUARD == "off" or L5 is None or L4 is None:
        return None
    if LANE_GUARD == "carve":
        # (ECP5 layout agent 12, rails helper 2) carve: the lanes lay as they would with no rail plan (nothing barred);
        # the table's polygons are drawn clear of the fast lanes instead (table v6, cut_table.py), and after the lane
        # pass In4 over every lane is given to GND as in clear (lane_guard_after)
        log("copper: LANE GUARD (carve): nothing barred for the lanes; In4 over them goes to GND after")
        return (None, len(R.items), [])
    g = R.g
    zl = g.zone[L4]
    gnd = R.nid("GND")
    nx, ny = g.nx, g.ny
    # the table's rails only (the split plane in the zone): the digital region's +3V3 pours on In4 are that region's
    # plane, which its In5 lines reference as before
    full = {_short(n): n for n in R.by_net}
    ids = {R.nid(full[r]) for r in load(R.pads)["rails"] if r in full}
    rail = bytearray(g.n)
    for k in range(g.n):
        if zl[k] in ids:
            rail[k] = 1
    m = int(math.ceil(LANE_GAP / RR.PITCH))
    disc = [(di, dj) for dj in range(-m, m + 1) for di in range(-m, m + 1) if di * di + dj * dj <= m * m]
    bar = set()
    for k in range(g.n):
        if not rail[k]:
            continue
        i, j = k % nx, k // nx
        if LANE_GUARD == "clear":
            bar.add(k)
        if all(0 <= i + di < nx and 0 <= j + dj < ny and rail[(j + dj) * nx + i + di]
               for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1))):
            continue                               # inside: only the edge cells are grown
        for di, dj in disc:
            if 0 <= i + di < nx and 0 <= j + dj < ny:
                bar.add((j + dj) * nx + i + di)
    # in the In5 owner map (as GND's), not the keep-out: no other net's In5 track there, while vias (the lanes' ground
    # return vias among them) may still stand anywhere
    import array as _array
    z5 = g.zone[L5]
    saved = _array.array(z5.typecode, z5)
    for k in bar:
        if not z5[k]:
            z5[k] = gnd
    # (clear) and no lane via inside a rail's pour: a lane's drop from In2 to In5 just past the bridge stood in the
    # strips' bars there and cut them, and a spine laid after could not get through (la12r_v4a: the RF spine, 1 of 5
    # legs).  The cells barred here are freed after the lane pass, less those a lane via's own ban covers by then.
    nv = []
    if LANE_GUARD == "clear":
        novia = g.novia
        own = bytearray(g.n)
        r_ = int(math.ceil(LANE_OWN_MM / RR.PITCH))
        for (x_, y_) in own_pads:
            k0 = g.k(x_, y_)
            i0, j0 = k0 % nx, k0 // nx
            for dj in range(-r_, r_ + 1):
                for di in range(-r_, r_ + 1):
                    if di * di + dj * dj <= r_ * r_ and 0 <= i0 + di < nx and 0 <= j0 + dj < ny:
                        own[(j0 + dj) * nx + i0 + di] = 1
        for k in range(g.n):
            if rail[k] and not novia[k] and not own[k]:
                novia[k] = 1
                nv.append(k)
    log("copper: LANE GUARD (%s): %d In5 cells under or within %.1f mm of the rails' In4 pours barred for the lanes; "
        "%d cells of those pours barred for the lanes' vias" % (LANE_GUARD, len(bar), LANE_GAP, len(nv)))
    return (saved, len(R.items), nv)


def lane_guard_after(R, held, log=print):
    """Undo lane_guard_before's bar; give In4 over the laid In5 lane copper (and LANE_GAP round it) to GND."""
    if held is None:
        return
    saved, n0, nv = held
    L5, L4 = _l5(), ST.IN4
    g = R.g
    if saved is not None:
        g.zone[L5][:] = saved
    for k in nv:
        g.novia[k] = 0
    for i in range(n0, len(R.items)):              # the lanes' own vias' bans, as Router.via laid them
        it = R.items[i]
        if it.what == "via" and it.seg:
            R._novia(it.seg[1], it.seg[2], it.seg[3] / 2 + RT.VIA[1] / 2 + 0.25)
    zl = g.zone[L4]
    gnd = R.nid("GND")
    got = clash = 0
    by = {}
    # (rails helper 2) carve: only the pair lanes (the fast and clock nets) keep their In4 reference whole; a slow lane
    # (PMCU_SCL/SDA, PPS_GPSDO, TX_EN, RX_SEL, GNSS_EN) may cross a split (the owner's rule), so it is not carved and a
    # spine may cross it (north of the centre bridge GNSS_EN, PPS_GPSDO, TX_EN and RX_SEL run down to y 21-22)
    fast_ = None
    if LANE_GUARD == "carve" and os.environ.get("DRONECHIRP_LANE_CARVE", "fast") == "fast":
        lf = os.environ.get("DRONECHIRP_LANES_FILE", os.path.join(HERE, "lanes.json"))
        if os.path.exists(lf):
            fast_ = {_short(n) for l in json.load(open(lf)).get("lanes", []) for n in l.get("pair", [])}
    for i in range(n0, len(R.items)):
        it = R.items[i]
        if it.what != "track" or not it.seg or it.seg[0] != L5:
            continue
        if fast_ is not None and _short(it.net) not in fast_:
            continue
        L, a, b, w = it.seg
        for k in g.shape_cells(("seg", a[0], a[1], b[0], b[1], w / 2), LANE_GAP):
            if zl[k] == gnd:
                continue
            if zl[k]:
                clash += 1
                by[_short(it.net)] = by.get(_short(it.net), 0) + 1
                continue
            zl[k] = gnd
            got += 1
    log("copper: LANE GUARD: %d In4 cells over the In5 lanes kept for GND (no rail or other track may cross them); "
        "%d already a rail's pour%s" % (got, clash, (" (%s)" % " ".join("%s:%d" % kv for kv in sorted(by.items())))
                                        if by else ""))


# ---- one planned search, laid ------------------------------------------------------------------------------------------
def _leg(R, net, src_ids, goal_cells, width, layers, cost, corridor=None, allow_via=True, max_pop=600000, vcls="via",
         via_cost=RR.VIA_COST, goal_ids=None):
    """Search from the items `src_ids` to the cells `goal_cells` ({(L, k)}), or to the items `goal_ids`, and lay the
    path; (item ids, None) or (None, why).  A search over routing.coarse's DRONECHIRP_LONG_MAP apart takes the map."""
    cls = R.cls_for(net, width)
    R.lift(net)
    path = None
    why = "no cell to start or end on"
    try:
        starts = R.fit_cells(src_ids, layers, cls)
        goals = set()
        if goal_ids is not None:
            goals = R.fit_cells(goal_ids, layers, cls)
        if goal_cells is not None and (goal_ids is None or goal_cells):
            # (rails helper 2) both may be given: a jumper's goal is its polygon's In4 cells and the rail's pads there
            goals |= {(L, k) for (L, k) in goal_cells if not R.g.g[(L, cls)][k] and not R.g.keep[L][k]}
        if starts and goals:
            guard = R.own_via_guard(net)
            try:
                hm = None
                if corridor is None and TAP_MAP > 0 and CM.apart(starts, goals, R.g.nx) >= TAP_MAP:
                    # a long tap (ISNS_5V's 67 mm, +5V's 106 mm to its divider by the pMCU): the map as the estimate
                    hm = CM.map(R.g, starts, goals, cls, layers=layers, layer_cost=cost, via_cost=via_cost,
                                own=R.nid(net), via_cls=vcls, allow_via=allow_via)
                if hm is not None and hm.shut:
                    R.g.last_why = "walled in (the map: no way for a %s line)" % cls
                else:
                    path = R.g.route(starts, goals, cls, layers=layers, allow_via=allow_via, max_pop=max_pop,
                                     via_cost=via_cost, layer_cost=cost, own=R.nid(net), via_cls=vcls, corridor=corridor,
                                     hmap=hm)
                why = getattr(R.g, "last_why", "?")
            finally:
                R.restore_novia(guard)
    finally:
        R.drop(net)
    if path is None:
        return None, why
    n0 = len(R.items)
    old = R.via_kind.get(net)
    R.via_kind[net] = vcls
    try:
        R.lay(net, path, width)
    finally:
        if old is None:
            R.via_kind.pop(net, None)
        else:
            R.via_kind[net] = old
    return list(range(n0, len(R.items))), None


def _group_of(R, net, ref, num):
    for g in R.groups(net):
        for i in g:
            if R.items[i].what == "%s.%s" % (ref, num):
                return g
    return None


def spines(R, pads, log=print):
    """Lay the table's spines (module docstring, 2).  Returns the lines to report (what could not be laid)."""
    plan = load(pads)
    left = []
    if not plan["spines"]:
        return left
    full = {_short(n): n for n in R.by_net}
    L4 = ST.IN4
    n4 = L4 * R.g.n
    for s in plan["spines"]:
        net = full.get(s["rail"])
        name = s.get("name", s["rail"])
        if net is None:
            left.append("spine %s: no net %s" % (name, s["rail"]))
            continue
        if s.get("from_poly"):
            try:
                left += _jumper(R, pads, plan, s, net, log)
            except Exception as e:                # (a table's mistake must not end the build: reported, as a refusal)
                import traceback
                traceback.print_exc()
                left.append("spine %s: IN4 JUMPER FAILED (%s)" % (name, e))
            continue
        ref, num = s["from"]
        w = float(s.get("w", 1.0))
        me = R.nid(net)
        zl = R.g.zone[L4]
        t0 = time.time()
        laid = 0
        ids_all = []
        cor, prev_free = None, False
        for k_, pt in enumerate(s["pts"]):
            x, y = pt[0], pt[1]
            # (rails helper 2) a point may end with {"w": mm}: the widest track for the leg to it (a 0.8 mm crossing of the
            # centre bridge keeps the "fat" class: any track over 0.8 mm takes the "vin" class's 1.6 mm room)
            opt = pt[-1] if isinstance(pt[-1], dict) else {}
            pt = [v for v in pt if not isinstance(v, dict)]
            wl = float(opt.get("w", w))
            free = len(pt) > 2 and pt[2] == "free"   # a point outside the polygons (the bridge's lane): any In4 cell
            # (ECP5 layout agent 12, rails helper 2) "hop": the leg to this point (in a polygon) may leave In4 for B.Cu
            # (and F.Cu at 1.5 a step) over a fast lane's band, which In4 may not cross (table v6: the polygons are cut
            # clear of the lanes); searched inside the box round the leg's two points, pt[3] mm (default 4) larger
            hop = len(pt) > 2 and pt[2] == "hop"
            # from the spine's own copper so far (the first leg: from the shunt's pad and what is joined to it): the
            # polygon it has reached is one piece with it by then, and a search from the whole piece starts at its goal
            src = ids_all if ids_all else _group_of(R, net, ref, str(num))
            if src is None:
                left.append("spine %s: %s.%s is not on %s" % (name, ref, num, s["rail"]))
                break
            goal = {(L4, k) for k in R.g._disc(x, y, float(s.get("r", 0.8) if not free else 0.3)) if free or zl[k] == me}
            if not goal:
                left.append("spine %s: point (%.1f, %.1f) is not in a %s polygon" % (name, x, y, s["rail"]))
                break
            # the first leg leaves the shunt's pad, takes a via and runs on In4 (its pad's layer and In4); a leg from
            # a "free" point (the bridge's lane) stays on In4; a leg between two points of the rail's polygons stays on
            # In4 inside them
            ids, why = None, "?"
            for ww in (wl, 1.0, 0.8, 0.6, 0.4):
                if ww > wl + 1e-9:
                    continue
                if k_ == 0:
                    Lp = pads.layer.get(ref, 0)
                    cor0 = None
                    if s.get("box0"):
                        # (rails helper 2) "box0": the first leg kept inside this box (la12q_park2: DLY's leg from R179 ran
                        # along the slot's edge across the whole centre bridge on In4 and took PLL's and SMP's places)
                        # (a box, or a list of boxes: their union)
                        cor0 = set()
                        for bx0, by0, bx1, by1 in (s["box0"] if isinstance(s["box0"][0], list) else [s["box0"]]):
                            i0_, j0_ = R.g.cell(bx0, by0)
                            i1_, j1_ = R.g.cell(bx1, by1)
                            cor0 |= {L * R.g.n + j * R.g.nx + i for L in range(RR.NL)
                                     for j in range(max(0, j0_), min(R.g.ny - 1, j1_) + 1)
                                     for i in range(max(0, i0_), min(R.g.nx - 1, i1_) + 1)}
                    if s.get("layers0"):
                        # (ECP5 layout agent 12, rails helper 2) "layers0": the first leg's layers (with "cost0" by
                        # name, default 1.5 a step, In4 1.0).  +2V5_CML's shunt R496 stands north of its LDO, and on F
                        # and In4 alone its leg to the x 62-69 bridge found no way through the digital region's +3V3
                        # plane: 369 mm round the board on the frozen placement (la12q_park1), 51 mm on la12r_f4;
                        # with B.Cu, 16 mm (F 0.6, B 10.2, In4 5.1, 2 vias)
                        lz = sorted({RT.LIDX[ST.pcb_layer(l)] for l in s["layers0"]} | {Lp, L4})
                        cz = {L: float(s.get("cost0", {}).get(RR.LAYERS[L], 1.0 if L == L4 else 1.5)) for L in lz}
                        ids, why = _leg(R, net, src, goal, ww, tuple(lz), cz, corridor=cor0, max_pop=900000)
                    else:
                        ids, why = _leg(R, net, src, goal, ww, (Lp, L4) if Lp != L4 else (L4,), {Lp: 1.5, L4: 1.0},
                                        corridor=cor0, max_pop=900000)
                elif hop:
                    m_ = float(pt[3]) if len(pt) > 3 else 4.0
                    q0 = [v for v in s["pts"][k_ - 1] if not isinstance(v, dict)]
                    lB, lF = RT.LIDX[ST.pcb_layer("B.Cu")], RT.LIDX[ST.pcb_layer("F.Cu")]
                    i0_, j0_ = R.g.cell(min(q0[0], x) - m_, min(q0[1], y) - m_)
                    i1_, j1_ = R.g.cell(max(q0[0], x) + m_, max(q0[1], y) + m_)
                    hb = [j * R.g.nx + i for j in range(max(0, j0_), min(R.g.ny - 1, j1_) + 1)
                          for i in range(max(0, i0_), min(R.g.nx - 1, i1_) + 1)]
                    hcor = {L * R.g.n + k for L in (L4, lB, lF) for k in hb}
                    ids, why = _leg(R, net, src, goal, ww, (L4, lB, lF), {L4: 1.0, lB: 1.0, lF: 1.5}, corridor=hcor,
                                    max_pop=900000)
                elif free or prev_free:
                    ids, why = _leg(R, net, src, goal, ww, (L4,), {L4: 1.0}, allow_via=False, max_pop=900000)
                else:
                    if cor is None:
                        cor = {n4 + k for k in range(R.g.n) if zl[k] == me}
                    ids, why = _leg(R, net, src, goal, ww, (L4,), {L4: 1.0}, corridor=cor, allow_via=False,
                                    max_pop=900000)
                if ids is not None:
                    break
            prev_free = free
            if ids is None:
                left.append("spine %s: no way to (%.1f, %.1f): %s" % (name, x, y, why))
                break
            for i in ids:
                R.items[i].routed = False          # planned copper: not widened, pruned or ripped
            ids_all += ids
            laid += 1
        mm = sum(math.hypot(R.items[i].seg[2][0] - R.items[i].seg[1][0], R.items[i].seg[2][1] - R.items[i].seg[1][1])
                 for i in ids_all if R.items[i].what == "track" and R.items[i].seg)
        log("   IN4 SPINE %s (%s): %d of %d legs, %.1f mm, %d vias (%.0f s)" % (
            name, s["rail"], laid, len(s["pts"]), mm, sum(1 for i in ids_all if R.items[i].what == "via"),
            time.time() - t0))
    return left


def _poly_cells(R, net, pts):
    """The In4 cells of `net`'s pours inside the polygon `pts`."""
    L4 = ST.IN4
    me = R.nid(net)
    zl = R.g.zone[L4]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    i0, j0 = R.g.cell(min(xs), min(ys))
    i1, j1 = R.g.cell(max(xs), max(ys))
    out = []
    for j in range(max(0, j0), min(R.g.ny - 1, j1) + 1):
        for i in range(max(0, i0), min(R.g.nx - 1, i1) + 1):
            k = j * R.g.nx + i
            if zl[k] == me and _inside(*R.g.pos(k), pts):
                out.append(k)
    return out


def _jumper(R, pads, plan, s, net, log=print):
    """(ECP5 layout agent 12, rails helper) A spine with "from_poly": a planned jumper from the rail's copper in one of
    its polygons to another of its polygons over the layers it names ("layers", e.g. ["B.Cu"]), wholly inside "box"
    on those layers and inside the two polygons on In4: the hop that joins two blocks of a rail across another rail's
    strip, which In4 cannot cross (on v1-v3 +2V5_CML's west and centre blocks hung off CML-E by a searched 1.0 mm In4
    hop of 38-72 mm round the PLL strip: U201 1.19-1.61 % against dc.py's 1 %).  Keys: from_poly, to_poly, layers,
    box [x0, y0, x1, y1], w (then 1.5, 1.2, 1.0 if narrower), pts (optional goal points in to_poly; r, default 1.5 mm),
    cost {layer: c}, amps (the companion vias' current, default 1.0 A: two vias a layer change).  Its copper is
    planned (not widened, pruned or ripped).  Returns the lines to report."""
    import sys as _sys
    name = s.get("name", s["rail"])
    polys = {p.get("name"): p for p in plan["polys"]}
    pa, pb = polys.get(s["from_poly"]), polys.get(s["to_poly"])
    if pa is None or pb is None:
        return ["spine %s: polygon %s or %s not in the plan" % (name, s["from_poly"], s["to_poly"])]
    t0 = time.time()
    L4 = ST.IN4
    n = R.g.n
    ca, cb = _poly_cells(R, net, pa["pts"]), _poly_cells(R, net, pb["pts"])
    if (not ca and not s.get("from_pads")) or (not cb and not s.get("to_pads")):
        log("   IN4 JUMPER %s (%s): NOT LAID: no pour cells in %s or %s" % (name, s["rail"], s["from_poly"], s["to_poly"]))
        return ["spine %s: no %s pour cells in %s or %s" % (name, s["rail"], s["from_poly"], s["to_poly"])]
    sa = set(ca)
    src = [i for i in R.by_net.get(net, []) if R.items[i].what == "zone" and L4 in R.items[i].cells
           and sa & R.items[i].cells[L4]]
    if not src and not s.get("from_pads"):
        log("   IN4 JUMPER %s (%s): NOT LAID: no pour item in %s" % (name, s["rail"], s["from_poly"]))
        return ["spine %s: no pour item in %s" % (name, s["from_poly"])]
    if s.get("pts"):
        r = float(s.get("r", 1.5))
        want = set()
        for q in s["pts"]:
            want.update(R.g._disc(q[0], q[1], r))
        goal = {(L4, k) for k in cb if k in want}
    else:
        goal = {(L4, k) for k in cb}
    lays = [ST.pcb_layer(l) for l in s.get("layers", ["B.Cu"])]
    lidx = [RT.LIDX[l] for l in lays]
    # (ECP5 layout agent 12, rails helper 2) "to_pads" / "from_pads": the rail's own pads inside to_poly / from_poly on
    # the jumper's layers are goals / starts too (U103's decouplers C126-C129 stand on B.Cu over CML-C, where no via
    # from B.Cu down to the In4 pour fits: la12r_f4's "walled in" jumpers); "ws": the widths to try, widest first
    def _pads_in(poly):
        out = []
        for i in R.by_net.get(net, []):
            it = R.items[i]
            sh = getattr(it, "shape", None)
            if "." not in it.what or not sh or sh[0] not in ("rect", "disc") or not any(L in it.cells for L in lidx):
                continue
            if _inside(sh[1], sh[2], poly["pts"]):
                out.append(i)
        return out
    if s.get("from_pads"):
        src = src + _pads_in(pa)
    goal_ids = _pads_in(pb) if s.get("to_pads") else None
    if not src or (not goal and not goal_ids):
        log("   IN4 JUMPER %s (%s): NOT LAID: nothing to start from or to reach (%d starts, %d goal cells, %d goal pads)"
            % (name, s["rail"], len(src), len(goal), len(goal_ids or [])))
        return ["spine %s: nothing to start from or reach" % name]
    x0, y0, x1, y1 = s.get("box", [-1e9, -1e9, 1e9, 1e9])
    box = []
    i0, j0 = R.g.cell(x0, y0)
    i1, j1 = R.g.cell(x1, y1)
    for j in range(max(0, j0), min(R.g.ny - 1, j1) + 1):
        for i in range(max(0, i0), min(R.g.nx - 1, i1) + 1):
            box.append(j * R.g.nx + i)
    cor = {L4 * n + k for k in ca} | {L4 * n + k for k in cb} | {L * n + k for L in lidx for k in box}
    cost = {L4: 1.0}
    for l, L in zip(s.get("layers", ["B.Cu"]), lidx):
        cost[L] = float(s.get("cost", {}).get(l, 1.0))
    w = min(float(s.get("w", 1.5)), 2 * RR.CLASSES["vin"])   # the router's widest class (1.6 mm)
    ids, why = None, "?"
    for ww in [float(v) for v in s.get("ws", [])] or (w, 1.5, 1.2, 1.0):
        if ww > w + 1e-9:
            continue
        ids, why = _leg(R, net, src, goal, ww, tuple([L4] + lidx), cost, corridor=cor, max_pop=int(s.get("pop", 1500000)),
                        goal_ids=goal_ids)
        if ids is not None:
            break
    if ids is None:
        log("   IN4 JUMPER %s (%s): NOT LAID: %s (%.0f s)" % (name, s["rail"], why, time.time() - t0))
        return ["spine %s: no way from %s to %s: %s" % (name, s["from_poly"], s["to_poly"], why)]
    for i in ids:
        R.items[i].routed = False
    vias = [R.items[i].seg for i in ids if R.items[i].what == "via" and R.items[i].seg]
    RS = _sys.modules.get("routes")
    na = 0
    if RS is not None and vias:
        at = {(net, round(v[1], 2), round(v[2], 2)): float(s.get("amps", 1.0)) for v in vias}
        n0 = len(R.items)
        na, _short_ = RS.power_stitch(R, pads, {}, at=at)
        for i in range(n0, len(R.items)):
            R.items[i].routed = False
    mm = {}
    for i in ids:
        it = R.items[i]
        if it.what == "track" and it.seg:
            L, a, b, wd = it.seg
            mm[RR.LAYERS[L]] = mm.get(RR.LAYERS[L], 0.0) + math.hypot(b[0] - a[0], b[1] - a[1])
    log("   IN4 JUMPER %s (%s): %s -> %s, %.1f mm wide, %s, %d vias + %d companions (%.0f s)" % (
        name, s["rail"], s["from_poly"], s["to_poly"], ww, " ".join("%s %.1f mm" % kv for kv in sorted(mm.items())),
        len(vias), na, time.time() - t0))
    return []


# ---- the sense-only pads ------------------------------------------------------------------------------------------------
def _ohms(v):
    """A resistor's value in ohms from its text ("4.7k", "100k", "0.02", "56R", "1M"); None if it does not parse."""
    s = str(v).strip().replace(" ", "").replace("ohm", "").replace("Ω", "")
    mult = {"R": 1.0, "k": 1e3, "K": 1e3, "M": 1e6, "m": 1e-3}
    try:
        for c, m in mult.items():
            if c in s:
                a, b = s.split(c, 1)
                return float((a or "0") + ("." + b if b else "")) * m
        return float(s)
    except ValueError:
        return None


_PINS = None


def netlist_pins():
    """(ECP5 layout agent 12, rails helper) {(ref, pin): (pin function, pin type)} from the build's netlist
    (DRONECHIRP_HW_FROZEN's netlist.net, else gen/board_info.NETLIST).  The generated board's pads carry neither (every
    pad's GetPinType() and GetPinFunction() is empty on a planned board), so the tests on them never fired."""
    global _PINS
    if _PINS is not None:
        return _PINS
    import re
    import board_info as BI
    path = os.path.join(os.environ["DRONECHIRP_HW_FROZEN"], "netlist.net") if os.environ.get("DRONECHIRP_HW_FROZEN") \
        else BI.NETLIST
    _PINS = {}
    try:
        text = open(path).read()
    except OSError:
        return _PINS
    for m in re.finditer(r'\(node\s*\(ref "([^"]+)"\)\s*\(pin "([^"]+)"\)(?:\s*\(pinfunction "([^"]*)"\))?\s*'
                         r'\(pintype "([^"]+)"\)', text):
        _PINS[(m.group(1), m.group(2))] = (m.group(3) or "", m.group(4))
    return _PINS


def _pin(p, ref):
    """(function, type) of a pad: the board's, else the netlist's."""
    fn, typ = str(p.GetPinFunction()), str(p.GetPinType())
    if not typ:
        fn, typ = netlist_pins().get((ref, p.GetNumber()), (fn, typ))
    return fn, typ


def sense_pads(board, is_power):
    """{(ref, pad)}: the pads on a rail, ISNS or input net (is_power(net name)) that only sense (module docstring, 3)."""
    out = set()
    for fp in board.GetFootprints():
        ref = fp.GetReference()
        val = str(fp.GetValue())
        res = ref.startswith("R") and ref[1:2].isdigit()
        ohms = _ohms(val) if res else None
        for p in fp.Pads():
            net = p.GetNetname()
            if not net or _short(net) == "GND" or not is_power(net):
                continue
            fn, typ = _pin(p, ref)
            fn, typ = fn.upper(), typ.lower()
            if ref.startswith("TP"):
                out.add((ref, p.GetNumber()))
            elif res and ohms is not None and ohms >= SENSE_OHMS:
                out.add((ref, p.GetNumber()))
            elif val.upper().startswith("INA") and (fn.startswith("IN+") or fn.startswith("IN-")):
                out.add((ref, p.GetNumber()))
            elif ref.startswith("U") and typ == "input":
                out.add((ref, p.GetNumber()))
    return out


def _pieces(R, net):
    return len(R.groups(net))


def _loose(R, net):
    """The pads of every piece but the largest: [[ "ref.pad", ...], ...]."""
    gs = sorted(R.groups(net), key=lambda g: -len(R.cells_of(g)))
    return [sorted("%s.%s" % rp for rp in R.pad_points(g)) for g in gs[1:]]


def tap_pass(RS, R, pads, kinds, log=print):
    """Join each sense-only pad's piece to its net at 0.15 mm with the small via (module docstring, 3)."""
    sense = getattr(pads, "sense", set())
    n_ok = n_all = 0
    left = []
    t0 = time.time()
    by_net = {}
    for key in sorted(sense):
        net = pads.net.get(key)
        if net and kinds.get(net) in RAIL_KINDS:
            by_net.setdefault(net, []).append(key)
    for net in sorted(by_net, key=lambda n: RS.span(R, n)):
        for ref, num in by_net[net]:
            groups = R.groups(net)
            if len(groups) < 2:
                break
            src = next((g for g in groups if any(R.items[i].what == "%s.%s" % (ref, num) for i in g)), None)
            if src is None or src is max(groups, key=lambda g: len(R.cells_of(g))):
                continue
            # a piece that holds a pad carrying current is not a tap (a divider on its regulator's output pin)
            if any(rp not in sense for rp in R.pad_points(src)):
                continue
            n_all += 1
            others = [i for g in groups if g is not src for i in g]
            ids, why = _leg(R, net, src, None, RS.SIG_W, ST.ALL, RS.BOT, max_pop=1500000, vcls=TAP_VIA, goal_ids=others)
            if ids is None:
                left.append("%s.%s (%s): %s" % (ref, num, _short(net), why))
                continue
            R.__dict__.setdefault("_rail_taps", set()).update(ids)
            n_ok += 1
    log("copper: RAIL PLAN taps: %d of %d sense-only pads' pieces joined at %.2f mm (%.0f s)" % (
        n_ok, n_all, RS.SIG_W, time.time() - t0))
    for l in left:
        log("   RAIL PLAN TAP LEFT " + l)
    return n_ok, left


def near_pass(RS, R, nets, log=print):
    """The rails' short connections first, shortest first over every rail: a pad off its net's largest piece to the
    nearest pad of another piece within NEAR mm, searched only round the two (routing.Router.route_between), at the
    rails' link width and then 0.15 mm.  A decoupler then meets its pin before another rail's line runs between them
    (base experiment, build/la11/long/park_plan/expB.log: +1V8_FTDI's C1204.1 walled by +3V3_FTPHY's line laid before)."""
    if NEAR <= 0:
        return 0
    t0 = time.time()
    cands = []
    for net in nets:
        groups = R.groups(net)
        if len(groups) < 2:
            continue
        main = max(range(len(groups)), key=lambda gi: len(R.cells_of(groups[gi])))
        pts = [(xy, gi, rp) for gi, g in enumerate(groups) for rp, xy in R.pad_points(g).items()]
        for pa, ga, a in pts:
            if ga == main:
                continue
            best = None
            for pb, gb, b in pts:
                if gb == ga:
                    continue
                d = math.hypot(pa[0] - pb[0], pa[1] - pb[1])
                if d <= NEAR and (best is None or d < best[0]):
                    best = (d, b)
            if best is not None:
                cands.append((best[0], net, a, best[1]))
    cands.sort()
    joined = 0
    for d, net, a, b in cands:
        groups = R.groups(net)
        ga = next((g for g in groups if a in R.pad_points(g)), None)
        gb = next((g for g in groups if b in R.pad_points(g)), None)
        if ga is None or gb is None or ga is gb:
            continue
        for w in (RS.PWR_W, RS.SIG_W):
            if R.route_between(net, ga, gb, w, layers=(pads_layer(R, a),), allow_via=False, max_pop=40000, margin=1.0) or \
                    R.route_between(net, ga, gb, w, layer_cost=RS.ANY, max_pop=80000, margin=2.0):
                joined += 1
                break
    log("copper: RAIL PLAN short connections: %d of %d within %.1f mm joined first (%.0f s)" % (
        joined, len(cands), NEAR, time.time() - t0))
    return joined


def pads_layer(R, key):
    return R.pads.layer.get(key[0], 0)


def _gnd_spot(R, it, box, width):
    return _spot_near(R, "GND", it, box, width, GND_VIA_MM)


def _spot_near(R, net, it, box, width, maxd):
    """(ECP5 layout agent 12, rails helper) Router._via_spot for gnd_pass: the nearest cell, by its distance from the
    pad's copper (the rule's measure, edge to the via's centre; _via_spot measured from the pad's centre, so a pad's own
    half-width came off the 1.5 mm: an 0805's ground pad was searched to 1.0 mm of its edge, a filter's 1.2 mm pad to
    0.9), where a 0.45/0.25 mm ground via fits, reached from the pad on its own layer by a `width` stub.  The via ban
    over every pad, the keep-outs, the fast-via halo and every other net's copper stand as in _via_spot.  Returns
    (path, (x, y)) or None."""
    g = R.g
    cls = RR.width_class(width)
    L = min(it.cells)
    _, x0, y0, hw, hh = box[:5]
    reach = maxd + max(hw, hh)
    lifted = R.lift_near(net, x0, y0, reach + 2.0)
    me = R.nid(net)
    polys = RT.plane_polys(net)
    zl = g.zone[L]
    nx = g.nx
    try:
        gl = g.g[(L, cls)]
        vg = [g.g[(LL, "via")] for LL in range(RR.NL)]
        start = [k for k in it.cells[L] if not g.keep[L][k]]
        if not start:
            return None
        spot_ok = R.__dict__.get("gnd_spot_ok") if net == "GND" else None
        def edge(k):
            px, py = g.pos(k)
            return math.hypot(max(0.0, abs(px - x0) - hw), max(0.0, abs(py - y0) - hh))
        par = {k: None for k in start}
        frontier = list(start)
        best = None
        while frontier:
            nxt = []
            for k in frontier:
                if k in it.cells[L]:
                    continue
                e = edge(k)
                if e > maxd or (best is not None and e >= best[0]):
                    continue
                if g.novia[k] or any(v[k] for v in vg) or any(g.keep[LL][k] for LL in range(RR.NL)):
                    continue
                px, py = g.pos(k)
                if spot_ok is not None and not spot_ok(px, py):
                    continue
                if polys and not any(RT.inside_margin(px, py, pl, RT.PLANE_MARGIN) for pl in polys):
                    continue                       # a rail's via stands on its pour
                best = (e, k)
            for k in frontier:
                i, j = k % nx, k // nx
                for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
                    ii, jj = i + di, j + dj
                    if not (0 <= ii < nx and 0 <= jj < g.ny):
                        continue
                    kk = jj * nx + ii
                    if kk in par or gl[kk] or g.keep[L][kk] or (zl[kk] and zl[kk] != me):
                        continue
                    if di and dj and (g.keep[L][j * nx + ii] or g.keep[L][jj * nx + i]):
                        continue
                    if edge(kk) > maxd:
                        continue
                    par[kk] = k
                    nxt.append(kk)
            frontier = nxt
        if best is None:
            return None
        path = []
        c = best[1]
        while c is not None:
            path.append((L, c))
            c = par[c]
        path.reverse()
        ck = g.k(x0, y0)                           # from the pad's centre, as _via_spot (no corner-only joins)
        if ck in it.cells[L] and path[0][1] != ck and not g.keep[L][ck]:
            # (E9, agent 23f, 2026-12-18) and straight from it to the first cell outside the pad: the search starts from
            # every cell of the pad, so its path began at the cell where it left, often a corner, and the stub from the
            # centre ran to that corner and turned there.  rp18's plan: C1075.2's ground stub left by the corner beside
            # C1075.1 (+1V2_VCCA), and B.Cu's ground fill met it there in a 0.079 mm neck.
            path = [(L, ck)] + [q for q in path if q[1] not in it.cells[L]]
        return path, g.pos(best[1])
    finally:
        R.drop_ids(lifted)


def gnd_pass(R, log=print):
    """A ground via within GND_VIA_MM of every SMD ground pad (the coordinator's rule; measured from the pad's edge to
    the via's centre): a pad with none gets a 0.45/0.25 mm via on the shortest stub that reaches a free spot (0.25,
    0.2, then 0.15 mm wide), never in a pad (the via ban over every pad stands).  Returns (pads short of one before,
    vias laid, [pads left])."""
    if GND_VIA_MM <= 0:
        return 0, 0, []
    t0 = time.time()
    cell = {}
    def add(x, y):
        cell.setdefault((int(x // 2), int(y // 2)), []).append((x, y))
    for i in R.by_net.get("GND", []):
        it = R.items[i]
        if it.what == "via" and it.seg:
            add(it.seg[1], it.seg[2])
    def has(shape):
        _, x, y, hw, hh = shape[:5]
        r = GND_VIA_MM + max(hw, hh)
        for a in range(int((x - r) // 2), int((x + r) // 2) + 1):
            for b in range(int((y - r) // 2), int((y + r) // 2) + 1):
                for vx, vy in cell.get((a, b), ()):
                    if math.hypot(max(0.0, abs(vx - x) - hw), max(0.0, abs(vy - y) - hh)) <= GND_VIA_MM:
                        return True
        return False
    short, laid, left = 0, 0, []
    for i in list(R.by_net.get("GND", [])):
        it = R.items[i]
        if it.plane or it.what in ("track", "via", "zone", "copper", "dead", "edge") or not it.what or "." not in it.what:
            continue
        sh = it.shape
        if not sh or sh[0] not in ("rect", "disc"):
            continue
        if sh[0] == "disc":
            box = ("rect", sh[1], sh[2], sh[3], sh[3])
        else:
            ca, sa = abs(math.cos(math.radians(sh[5]))), abs(math.sin(math.radians(sh[5])))
            box = ("rect", sh[1], sh[2], sh[3] * ca + sh[4] * sa, sh[3] * sa + sh[4] * ca)
        if has(box):
            continue
        short += 1
        spot = None
        for w in (0.25, 0.2, 0.15):
            spot = _gnd_spot(R, it, box, w)
            if spot is not None:
                break
        if spot is None:
            left.append(it.what)
            continue
        path, (x, y) = spot
        if len(path) > 1:
            R.lay("GND", path, w)
        R.via("GND", x, y)
        add(x, y)
        laid += 1
    log("copper: RAIL PLAN ground vias: %d SMD ground pads had no ground via within %.1f mm; %d given one (0.45/0.25 mm, "
        "beside the pad); %d left with no spot (%.0f s)" % (short, GND_VIA_MM, laid, len(left), time.time() - t0))
    if left:
        log("   RAIL PLAN GND LEFT " + " ".join(left)[:900])
    return short, laid, left


SUPPLY_VIA_MM = float(os.environ.get("DRONECHIRP_SUPPLY_VIA_MM", "1.0"))   # 0: off


def _box(it):
    sh = it.shape
    if not sh or sh[0] not in ("rect", "disc"):
        return None
    if sh[0] == "disc":
        return ("rect", sh[1], sh[2], sh[3], sh[3])
    ca, sa = abs(math.cos(math.radians(sh[5]))), abs(math.sin(math.radians(sh[5])))
    return ("rect", sh[1], sh[2], sh[3] * ca + sh[4] * sa, sh[3] * sa + sh[4] * ca)


def supply_pass(R, pads, kinds, log=print):
    """(ECP5 layout agent 12, rails helper; the coordinator's rule of 2026-12-01: "decoupling: a via at every supply pin
    beside its capacitor") Every IC supply pin (a U's pad of pin type power_in on a rail; not the ball grids, whose
    vias are the escape plan's): its nearest decoupler on the rail (a C whose other pad is on GND) within 3 mm; if no
    via of the rail stands within SUPPLY_VIA_MM of the pin's copper or of that capacitor's rail pad (edge to centre),
    a 0.45/0.25 mm via beside the capacitor's pad, on the rail's pour if it has one, on a 0.3-0.2 mm stub (beside the
    pin itself when it has no decoupler that near).  Returns (pins short before, vias laid, [pins left])."""
    if SUPPLY_VIA_MM <= 0:
        return 0, 0, []
    t0 = time.time()
    item_of = {}
    for i, it in enumerate(R.items):
        if it.what and "." in it.what and it.what not in ("track", "via", "zone", "copper", "dead", "edge") and not it.plane:
            item_of.setdefault((it.net, it.what), i)
    vias = {}
    for i, it in enumerate(R.items):
        if it.what == "via" and it.seg:
            vias.setdefault(it.net, []).append((it.seg[1], it.seg[2]))
    def near(net, box):
        _, x, y, hw, hh = box
        return any(math.hypot(max(0.0, abs(vx - x) - hw), max(0.0, abs(vy - y) - hh)) <= SUPPLY_VIA_MM
                   for vx, vy in vias.get(net, ()) if abs(vx - x) < 5 and abs(vy - y) < 5)
    caps = {}
    for net, keys in pads.of.items():
        for ref, num in keys:
            if not ref.startswith("C") or pads.dnp.get(ref):
                continue
            other = [k for k in pads.of_ref.get(ref, ()) if k != (ref, num)] if hasattr(pads, "of_ref") else None
            if other is None:
                other = [(ref, n_) for n_ in ("1", "2") if n_ != num]
            if len(other) == 1 and _short(pads.net.get(other[0], "")) == "GND":
                caps.setdefault(net, []).append((ref, num))
    short_, laid, left = 0, 0, []
    for fp in R.board.GetFootprints():
        ref = fp.GetReference()
        if not ref.startswith("U") or ref in ("U1001", "U1505") or pads.dnp.get(ref):
            continue
        seen_ = set()
        for p in fp.Pads():
            if _pin(p, ref)[1].lower() != "power_in" or p.GetNumber() in seen_:
                continue
            seen_.add(p.GetNumber())                # (a pin drawn as two pads, the DSC0010J's: once)
            net = p.GetNetname()
            if not net or _short(net) == "GND" or kinds.get(net) not in RAIL_KINDS:
                continue
            if RT.plane_polys(net) == []:
                continue                           # a rail with no pour: a via there would join nothing
            pi = item_of.get((net, "%s.%s" % (ref, p.GetNumber())))
            if pi is None:
                continue
            pbox = _box(R.items[pi])
            if pbox is None:
                continue
            xy = pads.xy.get((ref, p.GetNumber()))
            cs = sorted((math.hypot(pads.xy[c][0] - xy[0], pads.xy[c][1] - xy[1]), c) for c in caps.get(net, [])
                        if c in pads.xy) if xy else []
            ci = item_of.get((net, "%s.%s" % cs[0][1])) if cs and cs[0][0] <= 3.0 else None
            cbox = _box(R.items[ci]) if ci is not None else None
            if near(net, pbox) or (cbox is not None and near(net, cbox)):
                continue
            short_ += 1
            spot, w = None, None
            for it_i, bx in ((ci, cbox), (pi, pbox)):
                if it_i is None or bx is None:
                    continue
                for w in (0.3, 0.25, 0.2):
                    spot = _spot_near(R, net, R.items[it_i], bx, w, SUPPLY_VIA_MM)
                    if spot is not None:
                        break
                if spot is not None:
                    break
            if spot is None:
                left.append("%s.%s(%s%s)" % (ref, p.GetNumber(), _short(net), ", " + cs[0][1][0] if ci is not None else ""))
                continue
            path, (x, y) = spot
            if len(path) > 1:
                R.lay(net, path, w)
            R.via(net, x, y)
            vias.setdefault(net, []).append((x, y))
            laid += 1
    log("copper: RAIL PLAN supply-pin vias: %d IC supply pins had no via of their rail within %.1f mm of the pin or of "
        "its decoupler; %d given one beside the capacitor (or the pin); %d left with no spot (%.0f s)" % (
            short_, SUPPLY_VIA_MM, laid, len(left), time.time() - t0))
    if left:
        log("   RAIL PLAN SUPPLY LEFT " + " ".join(left)[:900])
    return short_, laid, left


FET_TABS = os.environ.get("DRONECHIRP_FET_TAB_VIAS", "1") == "1"


def fet_tabs(R, pads, log=print):
    """(ECP5 layout agent 12, rails helper; the coordinator's rule of 2026-12-01: "every exposed pad gets its vias ...
    the heater FET tabs") Vias of its own net inside every transistor's tab (a Q's SMD pad 1.5 mm or more both ways
    on a net other than GND: the BSP295s' 2.0 x 3.8 mm drain tabs), 0.45/0.25 mm, as many as fit 0.9 mm apart wholly
    inside the pad, and a patch of the tab's net on the far outer layer over them (the tab's own outline grown 0.3
    mm): without copper of their net on a second layer the vias are dangling and gen/tidy.py takes them out; with it
    they carry the tab's heat to the far side.  Returns (tabs, vias, patches)."""
    if not FET_TABS:
        return 0, 0, 0
    import pcbnew
    tabs = vias = patches = 0
    r = RT.VIA[0] / 2 + 0.05
    for fp in R.board.GetFootprints():
        ref = fp.GetReference()
        if not ref.startswith("Q") or pads.dnp.get(ref):
            continue
        fpads = list(fp.Pads())
        if not fpads:
            continue
        big = max(fpads, key=lambda p_: p_.GetBoundingBox().GetWidth() * p_.GetBoundingBox().GetHeight())
        for pad in (big,):                         # the tab only (a SOT-223's pin 2 lead is 2.0 x 1.5 mm too)
            if pad.GetAttribute() != pcbnew.PAD_ATTRIB_SMD:
                continue
            net = pad.GetNetname()
            sz = pad.GetSize(pcbnew.F_Cu)
            if not net or _short(net) == "GND" or min(pcbnew.ToMM(sz.x), pcbnew.ToMM(sz.y)) < 1.5:
                continue
            bb = pad.GetBoundingBox()
            x0, y0 = R.B(pcbnew.VECTOR2I(bb.GetX(), bb.GetY()))
            x1, y1 = R.B(pcbnew.VECTOR2I(bb.GetRight(), bb.GetBottom()))
            x0, x1, y0, y1 = min(x0, x1), max(x0, x1), min(y0, y1), max(y0, y1)
            tabs += 1
            pos = []
            for lo, hi in ((x0, x1), (y0, y1)):
                span = max(0.0, (hi - lo) - 2 * r)
                k = 1 + int(span / 0.9 + 1e-9)
                c = (lo + hi) / 2
                pos.append([c] if k == 1 else [c - span / 2 + i * span / (k - 1) for i in range(k)])
            got = []
            lifted = R.lift_near(net, (x0 + x1) / 2, (y0 + y1) / 2, max(x1 - x0, y1 - y0) + 1.0)   # its own copper
            try:
                for x in pos[0]:
                    for y in pos[1]:
                        ring = [(x, y)] + [(x + r * math.cos(a), y + r * math.sin(a)) for a in [i * math.pi / 4 for i in range(8)]]
                        if not all(pad.HitTest(R.P(px, py)) for px, py in ring):
                            continue
                        k = R.g.k(x, y)
                        if any(R.g.g[(LL, "via")][k] for LL in range(RR.NL)):
                            continue               # another net's copper on some layer there
                        got.append((x, y))
            finally:
                R.drop_ids(lifted)
            for x, y in got:
                R.via(net, x, y)
            if not got:
                log("   FET TAB %s.%s (%s): no via fits" % (ref, pad.GetNumber(), _short(net)))
                continue
            vias += len(got)
            far = pcbnew.F_Cu if fp.GetLayer() == pcbnew.B_Cu else pcbnew.B_Cu
            m = 0.3
            pts = [(x0 - m, y0 - m), (x1 + m, y0 - m), (x1 + m, y1 + m), (x0 - m, y1 + m)]
            R.zone(net, far, pts, priority=4, clearance=0.5, min_width=0.25, connect="solid",
                   name="%s %s tab patch" % (_short(net), ref), item=True, block_vias=False)
            patches += 1
    log("copper: RAIL PLAN FET tabs: %d tabs, %d vias in them, %d far-side patches of their nets" % (tabs, vias, patches))
    return tabs, vias, patches


# (ECP5 layout agent 12, rails helper; the coordinator's via rule by role, 2026-12-01, docs/SIMULATION_PLAN.md 5) a rail's
# trunk layer change (a regulator's output, a spine, a hop, an In4 feed: a rail track TRUNK_MIN_W or wider changing layer,
# or meeting its pour on another layer) stands on 0.60/0.30 mm vias, at least two, and enough that each carries at most
# 1.0 A (0.7 A on a 0.25 mm drill) of the rail's current from the supply plan (routes.power_amps); pad fan-out vias of
# rails and ground and the ground stitches stay 0.45/0.25, the ball field 0.30/0.15.  DRONECHIRP_TRUNK_VIAS=0: off.
TRUNK_VIAS = os.environ.get("DRONECHIRP_TRUNK_VIAS", "1") == "1"
TRUNK_VIA = (0.6, 0.3)
TRUNK_MIN_W = 0.5
TRUNK_A = {0.30: 1.0, 0.25: 0.7}                  # amps a via of this drill may carry


def _via_cap(d):
    return TRUNK_A[0.30] if d >= 0.299 else (TRUNK_A[0.25] if d >= 0.249 else 0.0)


class _CopperIndex:
    """routes.local_copper's lists for every router layer, gathered once and bucketed by 2 mm, so that a via's exact
    clearance test (routes._clear_of, holes.hole_free) looks only near it; kept up to date by _grow and rebuilt after
    routes.power_stitch lays copper."""
    def __init__(self, RS, R):
        self.RS, self.R = RS, R
        self.build()

    def build(self):
        R = self.R
        big = (R.g.x0 - 1, R.g.y0 - 1, R.g.x0 + R.g.w + 1, R.g.y0 + R.g.h + 1)
        self.b = {}
        for L in range(RR.NL):
            for e in self.RS.local_copper(R, L, big):
                self._add(L, e)

    def _add(self, L, e):
        bb = e[3]
        for a in range(int(bb[0] // 2), int(bb[2] // 2) + 1):
            for c in range(int(bb[1] // 2), int(bb[3] // 2) + 1):
                self.b.setdefault((L, a, c), []).append(e)

    def near(self, L, box):
        out, seen = [], set()
        for a in range(int(box[0] // 2), int(box[2] // 2) + 1):
            for c in range(int(box[1] // 2), int(box[3] // 2) + 1):
                for e in self.b.get((L, a, c), ()):
                    if id(e) not in seen:
                        seen.add(id(e))
                        out.append(e)
        return out

    def swap_via(self, net, x, y, r_new):
        for L in range(RR.NL):
            for a in range(int((x - 1) // 2), int((x + 1) // 2) + 1):
                for c in range(int((y - 1) // 2), int((y + 1) // 2) + 1):
                    lst = self.b.get((L, a, c))
                    if lst:
                        lst[:] = [e for e in lst if not (e[4] == "via" and e[0] == net and abs(e[2][0] - x) < 0.01
                                                         and abs(e[2][1] - y) < 0.01)]
        e = (net, "disc", (x, y, r_new), (x - r_new, y - r_new, x + r_new, y + r_new), "via")
        for L in range(RR.NL):
            self._add(L, e)


# (E9, agent 23f, 2026-12-18) copper of one net that barely meets, with nothing else of the net over the meeting point,
# is joined by a sliver: KiCad's connection_width test (min_connection 0.127 mm) reads it.  rp18's plan: +2V5_SMP's
# trunk companions 0.5996 mm apart (power_stitch's 0.65 and 1.25 mm spots on one track, two rounds) both grown here to
# 0.60 mm, a 0.079 mm waist on the six layers no track covers; R1535.1's +3V3 via grown to 0.60 mm 0.6 mm from the end
# of R1534.1's fan-out (fattened to 0.6 mm); VIN_CD's ring companion grown 0.421 mm from route_power's 0.25 mm line.
# A via is grown only where, on every layer, its new land either clears each other copper of the net by VIA_APART,
# overlaps it by a chord of VIA_CHORD or more (a track's side taken as a straight edge, its ends as discs; a pad as its
# box), or meets it at a point that a third piece of the net's copper covers by COVER (a companion's stub, a trunk).
VIA_APART = 0.012                                 # mm: KiCad's polygons (ERROR_OUTSIDE) stand up to 0.005 mm proud
VIA_CHORD = 0.15                                  # mm: a join wider than min_connection with room to spare
COVER = 0.05


def _covers(c, e, by):
    n, kind, sh, bb, what = e
    if kind == "disc":
        return math.hypot(c[0] - sh[0], c[1] - sh[1]) <= sh[2] - by
    if kind == "seg":
        return RT.pt_seg(c, sh[0], sh[1]) <= sh[2] - by
    return sh[0] + by <= c[0] <= sh[2] - by and sh[1] + by <= c[1] <= sh[3] - by


def _apart_or_merged(copper, net, x, y, r):
    mine = [e for e in copper if e[0] == net and e[3][0] <= x + r + 1.5 and e[3][2] >= x - r - 1.5
            and e[3][1] <= y + r + 1.5 and e[3][3] >= y - r - 1.5]
    for e in mine:
        n, kind, sh, bb, what = e
        if kind == "disc":
            d = math.hypot(sh[0] - x, sh[1] - y)
            if d < 0.01:
                continue                          # the via itself
            q, r2 = (sh[0], sh[1]), sh[2]
            if d >= r + r2 + VIA_APART or d <= abs(r - r2):
                continue
            c2 = (-d + r - r2) * (-d - r + r2) * (-d + r + r2) * (d + r + r2)
            chord = math.sqrt(c2) / d if c2 > 0 else 0.0
        elif kind == "seg":
            (ax, ay), (bx, by), r2 = sh
            l2 = (bx - ax) ** 2 + (by - ay) ** 2
            t = 0.0 if l2 < 1e-12 else max(0.0, min(1.0, ((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / l2))
            q = (ax + t * (bx - ax), ay + t * (by - ay))
            d = math.hypot(q[0] - x, q[1] - y)
            if d >= r + r2 + VIA_APART or d <= abs(r - r2):
                continue
            if 0.0 < t < 1.0:                     # the track's side: a straight edge r2 from its centre line
                chord = 2 * math.sqrt(max(r * r - (d - r2) ** 2, 0.0)) if d > r2 else VIA_CHORD
            else:
                c2 = (-d + r - r2) * (-d - r + r2) * (-d + r + r2) * (d + r + r2)
                chord = math.sqrt(c2) / d if c2 > 0 else 0.0
        else:                                     # a pad's box
            q = (min(max(x, sh[0]), sh[2]), min(max(y, sh[1]), sh[3]))
            d = math.hypot(q[0] - x, q[1] - y)
            if d <= 1e-9 or d >= r + VIA_APART:
                continue
            chord = 2 * math.sqrt(max(r * r - d * d, 0.0))
        if chord >= VIA_CHORD:
            continue
        c = (x + r * (q[0] - x) / d, y + r * (q[1] - y) / d) if d > 1e-9 else (x, y)
        if any(_covers(c, z, COVER) for z in mine if z is not e and not (z[1] == "disc" and
                                                                          math.hypot(z[2][0] - x, z[2][1] - y) < 0.01)):
            continue                              # the meeting point lies inside other copper of the net
        return False
    return True


# (E9 p7, agent 23f, 2026-12-18) the same test for a track that Router.fatten widens: rp18's plan had R1534.1's +3V3
# fan-out widened to 0.6 mm with its end's cap tangent to R1535.1's line, also widened to 0.6 mm (x 48.9), a 0.079 mm
# waist; and, once p5 had moved the routes, a 0.2 mm +3V3 In4 line tangent to a trunk's end widened to 0.6 mm.  The new
# copper is the segment a-b at half width hw: its ends are discs, its sides straight edges; each other piece of the net
# on the layer is met at its closest points, and the join there is read as p6 reads a via's: apart by VIA_APART,
# merged (centre lines crossing, one piece's centre inside the other, sides along each other, or a chord of VIA_CHORD
# or more), or a meeting point that a third piece of the net covers by COVER.  `own`: the track's own entry, skipped.
def _proj(p, a, b):
    l2 = (b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2
    t = 0.0 if l2 < 1e-12 else max(0.0, min(1.0, ((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) / l2))
    return (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])), t


def _crosses(a, b, p, q):
    def o(u, v, w):
        return (v[0] - u[0]) * (w[1] - u[1]) - (v[1] - u[1]) * (w[0] - u[0])
    return o(a, b, p) * o(a, b, q) < 0 and o(p, q, a) * o(p, q, b) < 0


def _run(a, b, p, q):
    """The length along which parallel segments a-b and p-q lie side by side (0 when they are not parallel)."""
    n = math.hypot(b[0] - a[0], b[1] - a[1]); m = math.hypot(q[0] - p[0], q[1] - p[1])
    if n < 1e-9 or m < 1e-9:
        return 0.0
    ux, uy = (b[0] - a[0]) / n, (b[1] - a[1]) / n
    if abs(ux * (q[1] - p[1]) - uy * (q[0] - p[0])) > 1e-6 * m:
        return 0.0
    s0, s1 = sorted(((p[0] - a[0]) * ux + (p[1] - a[1]) * uy, (q[0] - a[0]) * ux + (q[1] - a[1]) * uy))
    return min(s1, n) - max(s0, 0.0)


def _seg_close(a, b, p, q):
    """Closest points of segments a-b and p-q that do not cross: (on a-b, t, on p-q, u)."""
    best = None
    for pt, t, qt, u in ((None, None, p, 0.0), (None, None, q, 1.0), (a, 0.0, None, None), (b, 1.0, None, None)):
        if pt is None:
            pt, t = _proj(qt, a, b)
        else:
            qt, u = _proj(pt, p, q)
        d = math.hypot(pt[0] - qt[0], pt[1] - qt[1])
        if best is None or d < best[0]:
            best = (d, pt, t, qt, u)
    return best[1:]


def _seg_box_close(a, b, bx):
    """Closest points of segment a-b and box bx when the segment stays out of it: (on a-b, t, on the box, corner?),
    or None when it enters the box."""
    x0, y0, x1, y1 = bx
    inside = lambda p: x0 <= p[0] <= x1 and y0 <= p[1] <= y1
    cs = ((x0, y0), (x1, y0), (x1, y1), (x0, y1))
    if inside(a) or inside(b) or any(_crosses(a, b, cs[i], cs[(i + 1) % 4]) for i in range(4)):
        return None
    best = None
    for c in cs:
        pt, t = _proj(c, a, b)
        d = math.hypot(pt[0] - c[0], pt[1] - c[1])
        if best is None or d < best[0] - 1e-12:
            best = (d, pt, t, c, True)
    for pt, t in ((a, 0.0), (b, 1.0)):
        q = (min(max(pt[0], x0), x1), min(max(pt[1], y0), y1))
        d = math.hypot(pt[0] - q[0], pt[1] - q[1])
        if d < best[0] - 1e-12:
            best = (d, pt, t, q, q[0] in (x0, x1) and q[1] in (y0, y1))
    return best[1:]


def _seg_apart_or_merged(mine, own, a, b, hw):
    sx0, sy0 = min(a[0], b[0]) - hw - VIA_APART, min(a[1], b[1]) - hw - VIA_APART
    sx1, sy1 = max(a[0], b[0]) + hw + VIA_APART, max(a[1], b[1]) + hw + VIA_APART
    for e in mine:
        n, kind, sh, bb, what = e
        if e is own or bb[0] > sx1 or bb[2] < sx0 or bb[1] > sy1 or bb[3] < sy0:
            continue
        if kind == "disc":
            q, r2 = (sh[0], sh[1]), sh[2]
            p, t = _proj(q, a, b)
            theirs_round = True
        elif kind == "seg":
            if _crosses(a, b, sh[0], sh[1]) or _run(a, b, sh[0], sh[1]) >= VIA_CHORD:
                continue                          # crossing, or side by side along a run: one polygon, no waist
            r2 = sh[2]
            p, t, q, u = _seg_close(a, b, sh[0], sh[1])
            theirs_round = u <= 1e-9 or u >= 1 - 1e-9
        else:
            got = _seg_box_close(a, b, sh)
            if got is None:
                continue                          # the line runs into the pad
            r2 = 0.0
            p, t, q, corner = got
        d = math.hypot(q[0] - p[0], q[1] - p[1])
        if d >= hw + r2 + VIA_APART or d <= 1e-9:
            continue
        ours_round = t <= 1e-9 or t >= 1 - 1e-9
        if kind not in ("disc", "seg"):
            if ours_round:
                chord = 2 * math.sqrt(max(hw * hw - d * d, 0.0))     # p6's pad test, the line's end as its disc
            elif corner:
                chord = 2 * max(hw - d, 0.0)          # a pad's corner into the line's side
            else:
                continue                              # the line's side along a pad's edge
        elif ours_round and theirs_round:
            if d <= abs(hw - r2):
                continue
            c2 = (-d + hw - r2) * (-d - hw + r2) * (-d + hw + r2) * (d + hw + r2)
            chord = math.sqrt(c2) / d if c2 > 0 else 0.0
        elif ours_round:                              # the line's end against their side
            chord = 2 * math.sqrt(max(hw * hw - (d - r2) ** 2, 0.0)) if d > r2 else VIA_CHORD
        elif theirs_round:                            # their disc or end against the line's side
            chord = 2 * math.sqrt(max(r2 * r2 - (d - hw) ** 2, 0.0)) if d > hw else VIA_CHORD
        else:
            continue                                  # side by side: joined along their common run
        if chord >= VIA_CHORD:
            continue
        c = (p[0] + hw * (q[0] - p[0]) / d, p[1] + hw * (q[1] - p[1]) / d)
        if any(_covers(c, z, COVER) for z in mine if z is not e and z is not own and
               z[3][0] <= c[0] <= z[3][2] and z[3][1] <= c[1] <= z[3][3]):
            continue
        return False
    return True


def _grow(RS, R, i, idx):
    """Grow via item i of a rail to TRUNK_VIA where the copper round it allows on every layer (exact: other nets' copper
    at the clearance, hole to hole, the In2 lines' via ban); returns the via's item index (new or the same) or None."""
    import holes as HL
    it = R.items[i]
    _, x, y, d = it.seg
    if d >= TRUNK_VIA[1] - 1e-6:
        return i
    net = it.net
    r = TRUNK_VIA[0] / 2
    if not (R.g.x0 + 1.0 <= x < R.g.x0 + R.g.w - 1.0 and R.g.y0 + 1.0 <= y < R.g.y0 + R.g.h - 1.0):
        return None
    box = (x - 2.0, y - 2.0, x + 2.0, y + 2.0)
    copper = {L: idx.near(L, box) for L in range(RR.NL)}
    if not RS.in2_via_ok(R, net, x, y, r) or not HL.hole_free(copper[0], net, x, y, r):
        return None
    if not all(RS._clear_of(copper[L], net, (x, y), (x, y), r + RR.CLEAR) for L in range(RR.NL)):
        return None
    if not all(_apart_or_merged(copper[L], net, x, y, r) for L in range(RR.NL)):
        return None
    R._kill(i)
    R.via(net, x, y, size=TRUNK_VIA)
    j = len(R.items) - 1
    R.items[j].routed = False
    idx.swap_via(net, x, y, r)
    return j


def trunk_vias(RS, R, pads, nets, log=print):
    """The trunk layer changes of every rail at the via rule's size and count (above).  Returns the per-rail report
    {rail: {"changes", "vias_060", "vias_045", "amps", "short": [...]}}."""
    if not TRUNK_VIAS:
        return {}
    t0 = time.time()
    amps_of = RS.power_amps(R, pads)
    idx = _CopperIndex(RS, R)
    rep = {}
    for net in nets:
        ends = {}
        for j in R.by_net.get(net, []):
            it = R.items[j]
            if it.what == "track" and it.seg:
                L, a, b, w = it.seg
                for q in (a, b):
                    e = ends.setdefault((round(q[0], 2), round(q[1], 2)), {})
                    e[L] = max(e.get(L, 0.0), w)
        vias = [i for i in R.by_net.get(net, []) if R.items[i].what == "via" and R.items[i].seg]
        trunk = []
        for i in vias:
            it = R.items[i]
            key = (round(it.seg[1], 2), round(it.seg[2], 2))
            lays = ends.get(key, {})
            wide = [L for L, w in lays.items() if w >= TRUNK_MIN_W - 1e-9]
            if wide and (len(lays) >= 2 or R.on_plane(net, it)):
                trunk.append(i)
        if not trunk:
            continue
        amps = amps_of.get(net, 0.0)
        need_n = max(2, int(math.ceil(amps / TRUNK_A[0.30] - 1e-9)))
        e = rep.setdefault(_short(net), {"changes": 0, "vias_060": 0, "vias_045": 0, "amps": round(amps, 3),
                                         "need_per_change": need_n, "short": []})
        done = set()
        for i in trunk:
            if i in done or R.items[i].what != "via":
                continue
            x, y = R.items[i].seg[1], R.items[i].seg[2]
            def cluster():
                return [k for k in R.by_net.get(net, []) if R.items[k].what == "via" and R.items[k].seg
                        and math.hypot(R.items[k].seg[1] - x, R.items[k].seg[2] - y) <= 1.6]
            for k in cluster():
                done.add(k)
                _grow(RS, R, k, idx)
            for _round in range(3):
                cl = cluster()
                cap = sum(_via_cap(R.items[k].seg[3]) for k in cl)
                if len(cl) >= 2 and cap >= amps - 1e-9:
                    break
                want = max(need_n, len(cl) + 1)
                n0 = len(R.items)
                a_req = max(0.9, 0.8 * (want - len(cl)) + 0.05)
                RS.power_stitch(R, pads, {}, at={(net, round(x, 2), round(y, 2)): a_req})
                if len(R.items) > n0:
                    idx.build()
                for k in range(n0, len(R.items)):
                    if R.items[k].what == "via" and R.items[k].seg and R.items[k].net == net:
                        _grow(RS, R, k, idx)
                if len(R.items) == n0:
                    break                          # no room for another companion
            cl = cluster()
            done.update(cl)
            cap = sum(_via_cap(R.items[k].seg[3]) for k in cl)
            e["changes"] += 1
            e["vias_060"] += sum(1 for k in cl if R.items[k].seg[3] >= 0.299)
            e["vias_045"] += sum(1 for k in cl if R.items[k].seg[3] < 0.299)
            if len(cl) < 2 or cap < amps - 1e-9:
                e["short"].append("(%.2f, %.2f) %d vias %.1f A of %.2f" % (x, y, len(cl), cap, amps))
    for k_, e in sorted(rep.items()):
        log("   TRUNK VIAS %-14s %5.2f A: %2d changes, %d vias 0.60/0.30 + %d 0.45/0.25 (%d a change wanted); short %d%s" % (
            k_, e["amps"], e["changes"], e["vias_060"], e["vias_045"], e["need_per_change"], len(e["short"]),
            (": " + "; ".join(e["short"][:3])) if e["short"] else ""))
    log("copper: RAIL PLAN trunk vias: %d changes on %d rails, %d at 0.60/0.30, %d at 0.45/0.25, %d short of the rule "
        "(%.0f s)" % (sum(e["changes"] for e in rep.values()), len(rep), sum(e["vias_060"] for e in rep.values()),
                      sum(e["vias_045"] for e in rep.values()), sum(len(e["short"]) for e in rep.values()),
                      time.time() - t0))
    return rep


def rail_pass(RS, R, pads, log=print):
    """Every rail joined before any signal (module docstring, 4).  Returns the report (also <out>/rail_plan.json)."""
    t00 = time.time()
    kinds = {net: RS.net_kind(pads, net) for net in R.by_net if not net.startswith("<")}
    nets = sorted(n for n, k in kinds.items() if k in RAIL_KINDS)
    pour_nets = [n for n in RT.PLANES if n != "GND"]
    before = {n: _pieces(R, n) - 1 for n in nets}
    before["GND"] = _pieces(R, "GND") - 1
    # 1. the pour nets' pads still off their pour: the small via, a 0.2 mm stub
    nv = 0
    if SMALL:
        for net in pour_nets:
            nv += R.fanout(net, reach=2.5, width=0.2, skip=("TP",), vcls="svia")
        ng = R.fanout("GND", reach=2.5, width=0.2, skip_refs=R.ep_refs, vcls="svia")
        log("copper: RAIL PLAN second fan-out (0.3/0.15 mm vias): %d rail pads, %d ground pads" % (nv, ng))
    else:
        # the pour nets' pads still off their pour: once more with a 0.2 mm stub and the 0.45 mm via (the first fan-out's
        # stub is 0.25 mm)
        for net in pour_nets:
            nv += R.fanout(net, reach=2.5, width=0.2, skip=("TP",))
        log("copper: RAIL PLAN second fan-out (0.2 mm stubs, 0.45/0.25 mm vias): %d rail pads" % nv)
    fet_tabs(R, pads, log)
    gnd = gnd_pass(R, log)
    # 2. the sense taps, thin
    if TAPS:
        tap_pass(RS, R, pads, kinds, log)
    near_pass(RS, R, nets, log)
    sup = supply_pass(R, pads, kinds, log)
    # 3. the rails, as autoroute's heat_and_rails and its local power stage would, here before any signal
    pamps = RS.power_amps(R, pads) if RS.POWER_CLASS else {}
    POP = 400000

    def spec_of(net):
        k = kinds[net]
        if k == "vin":
            return RS.VIN_W, dict(layer_cost=RS.ANY, max_pop=3 * POP)
        if k == "heat":
            return (RS.HEAT_W if net == RS.HEAT_HEAD else RS.HEAT_W_STRING), dict(
                layer_cost=RS.HEAT_COST if RS.HEAT_IN2 else RS.HEAT_BOT, max_pop=3 * POP)
        # the current paths are the hops' and the polygons' (routes.power_hops, the table); what is left for this pass
        # are decouplers, small loads and taps, joined at the rails' link widths and widened after where there is room.
        # DRONECHIRP_RAIL_PASS_CLASS=1: the net's power-class width first, as autoroute's rail pass tried it
        cw = (RS.power_w(pamps.get(net, 0.3)),) if RS.POWER_CLASS and PASS_CLASS else ()
        if k == "pwr5":
            return cw + (RS.PWR5_W, RS.PWR_W), dict(layer_cost=RS.ANY, max_pop=3 * POP)
        return cw + (RS.PWR_W, RS.SIG_W), dict(layer_cost=RS.ANY, max_pop=3 * POP)
    order = {"vin": 0, "heat": 1, "pwr5": 2, "pwr": 3}
    left = {}
    t0 = time.time()
    for net in sorted([n for n in nets if R.unrouted(n)], key=lambda n: (order[kinds[n]], RS.span(R, n))):
        w, kw = spec_of(net)
        n0 = len(R.failed)
        if not RS.route_power(R, net, w, **kw):
            left[net] = [f[1] for f in R.failed[n0:] if f[0] == net]
    log("copper: RAIL PLAN rail pass: %d nets still in pieces at their kind's widths (%.0f s)" % (len(left), time.time() - t0))
    if SMALL and left:
        t0 = time.time()
        for net in sorted(left, key=lambda n: RS.span(R, n)):
            old = R.via_kind.get(net)
            R.via_kind[net] = "svia"
            w, kw = spec_of(net)
            w = tuple(w) + ((RS.SIG_W,) if RS.SIG_W not in w else ())
            n0 = len(R.failed)
            ok = RS.route_power(R, net, w, **kw)
            if old is None:
                R.via_kind.pop(net, None)
            else:
                R.via_kind[net] = old
            if ok:
                left.pop(net)
            else:
                left[net] = [f[1] for f in R.failed[n0:] if f[0] == net]
        log("copper: RAIL PLAN rail pass, the leftovers with 0.3/0.15 mm vias and 0.15 mm as a last width: %d nets still in "
            "pieces (%.0f s)" % (len(left), time.time() - t0))
    R.failed = [f for f in R.failed if kinds.get(f[0]) not in RAIL_KINDS or R.unrouted(f[0])]
    # 4. widened where there is room, as autoroute does at its end (the taps stay thin)
    fine = set(RS.fine_chips(pads))
    pins = [xy for (ref, num), xy in pads.xy.items() if ref in fine]
    wide = 0
    for net in nets:
        k = kinds[net]
        for i in R.by_net.get(net, []):
            if i in R.__dict__.get("_rail_taps", ()):
                R.items[i].routed = False          # a tap stays as laid: thin, and planned copper from here on
        cw = ((1.5, 1.0, 0.6) if RS.POWER_CLASS else ())
        cw = tuple(w for w in cw if w <= RS.power_w(pamps.get(net, 0.3)) + 1e-9)
        if k == "pwr5" or net == RS.HEAT_HEAD:
            wide += R.fatten(net, tuple(sorted(set(cw + RS.RAILS_5V), reverse=True)), keep_narrow=pins)[0]
        elif k == "vin":
            wide += R.fatten(net, RS.RAILS_VIN, keep_narrow=pins)[0]
        elif k == "pwr":
            wide += R.fatten(net, tuple(sorted(set(cw + RS.RAILS_3V3), reverse=True)), keep_narrow=pins)[0]
    # the power class's companion vias on the layer changes this pass laid (two a change, more at 1 A and 2 A)
    if RS.POWER_CLASS:
        na, ns_ = RS.power_stitch(R, pads, RS.power_amps(R, pads))
        log("copper: RAIL PLAN: %d companion vias on the rails' layer changes; %d short of their count" % (na, ns_))
    # (ECP5 layout agent 12, rails helper) the trunk layer changes at the via rule's size and count (trunk_vias)
    trunks = trunk_vias(RS, R, pads, nets, log)
    # 5. the report
    rep = {"nets": {}, "gnd": {}}
    tot = 0
    for net in nets:
        p = _pieces(R, net) - 1
        if before[net] or p:
            rep["nets"][_short(net)] = {"kind": kinds[net], "before": before[net], "left": p,
                                        "loose": _loose(R, net) if p else [], "why": left.get(net, [])[:8]}
        tot += p
    g = _pieces(R, "GND") - 1
    rep["gnd"] = {"before": before["GND"], "left": g, "loose": _loose(R, "GND")[:400] if g else [],
                  "no_via_within": GND_VIA_MM, "pads_short": gnd[0], "vias_laid": gnd[1], "pads_left": gnd[2]}
    rep["supply"] = {"via_within": SUPPLY_VIA_MM, "pins_short": sup[0], "vias_laid": sup[1], "pins_left": sup[2]}
    rep["trunks"] = trunks
    log("copper: RAIL PLAN: %d joins missing on %d rail nets before the pass, %d on %d after it; GND's pads off the "
        "planes (the router's count, fills not counted) %d -> %d; %d tracks widened (%.0f s)" % (
            sum(before[n] for n in nets), sum(1 for n in nets if before[n]), tot,
            sum(1 for n in nets if _pieces(R, n) > 1), before["GND"], g, wide, time.time() - t00))
    for name, e in sorted(rep["nets"].items()):
        if e["left"]:
            log("   RAIL PLAN LEFT %-16s %2d: %s" % (name, e["left"], " | ".join(",".join(x)[:60] for x in e["loose"])[:300]))
            for wtxt in e["why"][:4]:
                log("      " + wtxt[:150])
    out = os.environ.get("DRONECHIRP_OUT")
    if out:
        try:
            json.dump(rep, open(os.path.join(out, "rail_plan.json"), "w"), indent=1)
        except OSError:
            pass
    return rep
