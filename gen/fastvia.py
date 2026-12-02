"""fastvia.py - a fast via pair, its antipads and its ground vias on the 8-layer stack: the rule in one place, and the
ground-via sites for a planned via pair.  (Layout agent 11's gates helper, 2026-12-01.)  No pcbnew: the lane generator,
gen/revb_plan.py, gen/routes.py and plain python3 all import it.  `python3 gen/fastvia.py` prints the rule and tests it.

The rule (what passes tools/launch_check.py --in2, gen/antipads.py's floor and launch_check --return-vias together; each
figure with where it comes from; distances centre to centre unless said):

 1. HOLES (gen/antipads.rule8, S4's via models).  A fast via is holed on every layer it does not join:
      F-In2 (and F-In2-B)  0.80 mm, floor 0.70; In6, the far reference plane, 0.90, floor 0.80
      B-In5                the mirror image: 0.80 / 0.70, In1 0.90 / 0.80
      F-In5, B-In2         0.60 everywhere (target = floor)
      In2-In5              0.60, In4 0.70
      F-B                  none
    holes(joined) below returns the same table by layer name (checked against antipads.rule8 by antipads_agree()).
 2. THE GROUND VIA (launch_check --return-vias: one within 1.00 mm of every fast via, its pad over EVERY layer's ground
    fill round it by 0.15 mm; KiCad joins a via to a fill only with its centre 0.05 mm or more outside a no-fill area,
    antipads.GND_CENTRE_OUT).  So a ground via serves a fast via when it stands
      - within 1.00 mm of it, and
      - 0.05 mm or more outside every hole of every fast via near it, on every layer: antipads.add shrinks a hole for
        it only on the planes (In1, In3, In6), toward the floor, never on In4, In5 or B, where the ground fills are
        holed at the target.
    For an F-In2 (or B-In5) via that is 0.85 to 1.00 mm: at 0.95-1.00 every hole stays at its target; at 0.85-0.95 the
    far reference plane's hole (In6; In1 for B-In5) shrinks to d - 0.05, down to its 0.80 floor; nearer than 0.85 it
    joins neither In4, In5 nor B (GND VIA UNJOINED) and under 0.75 a plane's hole goes below its floor (BELOW FLOOR).
    For F-In5 / B-In2 it is 0.65 to 1.00 mm; for In2-In5 0.75 to 1.00 (In4's 0.70); for F-B the pads' clearance, 0.75
    by routes.PAIR_GND_LO (tried at 0.90 first).  gnd_range(joined) returns (nearest, the distance tried first: the
    nearest with every hole at its target, 1.00).
 3. NO OTHER GROUND VIA INSIDE A HOLE.  A ground via with its centre inside a hole (nearer than hole + 0.05) loses its
    ring on that layer and the plane backs drill/2 + 0.2 mm off its barrel (measured on la10_k2/s2: 0.33 mm round a
    0.45/0.25 via, 0.28 round a 0.30/0.15): the void then reaches past the antipad, under the pair's own legs
    (--in2 fails: Q0/Q0_N at U103, 44 points a layer), and the via is a grounded stub inside the antipad.  So no ground
    via at all nearer a fast via than gnd_range()[0], whoever lays it (pad fan-outs, fences, the placement's return
    vias): gnd_ok().
 4. THE PAIR'S OWN TRANSITION PASSES --in2 AS IT IS.  The gate does not sample a leg's points within pad/2 + 0.25 mm
    (0.475) of a via of the leg's net or of its P/N partner, nor within hole + 0.05 mm of an ANTIPAD:<net> rule area of
    the leg's net or its partner's (names equal with the _P/_N suffix off).  Two 0.45/0.25 vias 0.5 to 0.84 mm apart
    across the centreline (gen/pairs.py: 0.80 on an axis run, 0.84 on a diagonal), each holed 0.80, are one hole the
    gate takes as the pair's own; the cusps between the two circles round off inside the 0.05 mm.
 5. EVERYTHING ELSE KEEPS OFF THE LEGS' REFERENCE (--in2: In1 and In3 fill under an In2 leg and 3 widths beyond each
    edge: w/2 + 3w = 0.42 mm from a 0.12 mm leg's centre, 0.595 from a 0.17 mm line's).  From a leg's centre:
      another net's via, joined or not on that plane     reach + drill/2 + 0.2 + 0.02: leg 0.765 (0.45/0.25), 0.715 (0.30/0.15)
                                                          line 0.94 / 0.89
      another fast via with holes                         reach + hole + 0.05 + 0.02: leg 1.29 (0.80 hole), 1.19 (floor)
      a ground via                                        anywhere it is joined (rule 3)
    in2_keep(w, drill) and in2_keep_hole(w, hole).  In5 is not checked by --in2 (its planes are In4, the supplies, and In6).
 6. A fast via's hole on In1 (In6) must not cut another RF or fast net's F (B) track's reference: gen/antipads.py stops
    the hole 0.02 mm short of w/2 + 3w from such a track, and counts it BELOW FLOOR under the floor.  So an F-In2 via
    stands floor + w/2 + 3w + 0.02 from another pair's or RF line's F track: 1.14 mm from a 0.12 mm track, 1.42 from a
    0.20, 1.74 from a 0.29 mm RF line (la10_k2/s2: RX2_N's via 0.55 mm from ROW_BA_IN; Q0_N's and Q2_N's 1.66-1.69 from
    FFQB_A/B).  f_keep(w, hole).

gnd_sites(p, n, direction, layers, ...) gives the ground-via sites for a planned via pair by these rules.
"""
import math
import os

import stack as ST

E = os.environ.get
# gen/antipads.py's figures (the same knobs; antipads_agree() checks the two modules against each other in KiCad's python)
R_F2IN2 = float(E("DRONECHIRP_ANTIPAD8_F2IN2", "0.8"))
R_F2IN2_REF = float(E("DRONECHIRP_ANTIPAD8_F2IN2_REF", "0.9"))
R_F2IN2_MIN = float(E("DRONECHIRP_ANTIPAD8_F2IN2_MIN", "0.7"))
R_F2IN2_REF_MIN = float(E("DRONECHIRP_ANTIPAD8_F2IN2_REF_MIN", "0.8"))
R_OTHER = float(E("DRONECHIRP_ANTIPAD8_OTHER", "0.6"))
R_IN25_IN4 = 0.7
GND_CENTRE_OUT = 0.05        # a ground via's centre this far outside a hole, or the fill does not join it
GND_REACH = 1.0              # launch_check.RETURN_REACH
GND_LO_PLAIN = 0.75          # routes.PAIR_GND_LO: a ground via from a fast via without holes (F-B)
GND_PREF_PLAIN = 0.90        # ... and where it is tried first (gen/pairs.py keeps a spot 0.9 mm out for it, RV_AX)
HOLE_CLEAR = 0.2             # the fill's clearance from an unjoined drill (measured 0.205 on la10_k2/s2)
MARGIN = 0.02
SV = tuple(float(v) for v in __import__("os").environ.get("DRONECHIRP_SVIA", "0.3,0.15").split(","))   # the ground via the router lays (routing.SMALL_VIA; DRONECHIRP_SVIA)
VIA = (0.45, 0.25)
CU = tuple(ST.CU)
PLANES = tuple(ST.PLANES)    # In1, In3, In6: the layers antipads.add shrinks a hole on for a ground via


def holes(joined):
    """{layer: (target, floor)} of a fast via joined on the layers `joined` (names, e.g. ("F.Cu", "In2.Cu")): the
    table of gen/antipads.rule8.  {} for a via with no holes (F-B, or 6 layers)."""
    J = set(joined)
    inner = J - {"F.Cu", "B.Cu"}
    if not ST.L8 or not inner:
        return {}
    free = [L for L in CU if L not in J]
    if "In2.Cu" in J and "In5.Cu" in J:
        return {L: ((R_IN25_IN4,) * 2 if L == "In4.Cu" else (R_OTHER,) * 2) for L in free}
    if "In2.Cu" in J and "F.Cu" in J:
        return {L: ((R_F2IN2_REF, R_F2IN2_REF_MIN) if L == "In6.Cu" else (R_F2IN2, R_F2IN2_MIN)) for L in free}
    if "In5.Cu" in J and "B.Cu" in J and "F.Cu" not in J:
        return {L: ((R_F2IN2_REF, R_F2IN2_REF_MIN) if L == "In1.Cu" else (R_F2IN2, R_F2IN2_MIN)) for L in free}
    if "In2.Cu" in J or "In5.Cu" in J:
        return {L: (R_OTHER, R_OTHER) for L in free}
    return {}


def gnd_range(joined):
    """(nearest a joined ground via may stand, nearest with every hole at its target, farthest) from a fast via joined
    on `joined`, centre to centre.  A plane's hole (In1, In3, In6) may shrink to its floor for the ground via; the other
    layers' holes are laid at the target whatever stands in them."""
    h = holes(joined)
    if not h:
        return GND_LO_PLAIN, GND_PREF_PLAIN, GND_REACH
    lo = max((f if L in PLANES else t) for L, (t, f) in h.items()) + GND_CENTRE_OUT
    full = max(t for t, f in h.values()) + GND_CENTRE_OUT
    return round(lo, 4), round(full, 4), GND_REACH


def gnd_ok(q, fast):
    """May a ground via stand at q?  fast: [(x, y, joined layers)] the fast vias near it.  Returns (ok, why): not with
    its centre inside any of their holes (rule 3)."""
    for x, y, J in fast:
        lo = gnd_range(J)[0]
        d = math.hypot(q[0] - x, q[1] - y)
        if d < lo - 1e-6:
            return False, "%.2f mm from the fast via at (%.2f, %.2f), under %.2f" % (d, x, y, lo)
    return True, ""


def served(v, joined, gnd, fast=()):
    """Is the fast via v (x, y), joined on `joined`, served by one of the ground vias gnd [(x, y)]: within GND_REACH,
    outside its holes and outside those of the other fast vias `fast` [(x, y, joined)]?"""
    lo, _, hi = gnd_range(joined)
    for g in gnd:
        d = math.hypot(g[0] - v[0], g[1] - v[1])
        if lo - 1e-6 <= d <= hi + 1e-6 and gnd_ok(g, fast)[0]:
            return True
    return False


def in2_reach(w):
    """launch_check --in2: the fill this far from the centre of an In2 line of width w."""
    return w / 2 + 3 * w


def in2_keep(w, drill):
    """An In2 leg's or line's centre (width w) from the centre of another net's via of that drill (rule 5)."""
    return in2_reach(w) + drill / 2 + HOLE_CLEAR + MARGIN


def in2_keep_hole(w, hole):
    """... from the centre of another fast via whose hole on In1 or In3 has radius `hole`."""
    return in2_reach(w) + hole + GND_CENTRE_OUT + MARGIN


def f_keep(w, hole=None):
    """An F-In2 (B-In5) via's centre from the centreline of another RF or fast net's F (B) track of width w, for a hole
    of radius `hole` on In1 (In6) (default: the floor): rule 6."""
    return (R_F2IN2_MIN if hole is None else hole) + w / 2 + 3 * w + MARGIN


def _unit(d):
    n = math.hypot(d[0], d[1])
    return (d[0] / n, d[1] / n)


def _seg_d(q, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 < 1e-12 else max(0.0, min(1.0, ((q[0] - a[0]) * dx + (q[1] - a[1]) * dy) / L2))
    return math.hypot(q[0] - a[0] - t * dx, q[1] - a[1] - t * dy)


def se_refs(layer):
    """The GND planes next to a signal layer (name): the copper layers directly above and below it that are planes
    (ST.PLANES).  8 layers: F In1; In2 In1 + In3; In4 In3; In5 In6 (In4 above it is the split supply plane); B In6."""
    i = CU.index(layer)
    return {L for L in (CU[i - 1] if i > 0 else None, CU[i + 1] if i + 1 < len(CU) else None) if L in PLANES}


def keeps_reference(joined):
    """Does a signal via joined on these layers (names) keep its return current on one plane: do all its signal
    layers share a GND plane?  8 layers: F-In2 (In1), In5-B (In6), In2-In4 (In3) yes; F-B, F-In5, In2-In5, In2-B no.
    (The coordinator, 2026-12-01, on the rules auditor's finding: a fast single-ended via that changes reference plane
    gets a ground via within SE_REACH; one that keeps it needs none.  tools/rules_check.py fast_se_via gates the same
    rule, its plane map by the board's layer count.)"""
    sig = [L for L in joined if L not in PLANES]
    if len(sig) < 2:
        return True
    common = None
    for L in sig:
        common = se_refs(L) if common is None else common & se_refs(L)
    return bool(common)


SE_REACH = 1.5               # tools/rules_check.FAST_SE_MM: a fast single-ended via's ground via, centre to centre


def gnd_site(v, out, layers=("F.Cu", "In2.Cu"), free=None, fast=(), legs=(), size=SV, leg_clear=0.15, hi=None):
    """The ground-via site for ONE fast via v (x, y) joined on `layers`: the first free spot of its ring, outward
    (the direction `out`, e.g. away from its pair partner) first, at the distance that keeps every hole at its target
    (0.95 mm for F-In2; 0.90 for a via with no holes), then round the ring a step of 15 degrees at a time, then the
    other distances of gnd_range(layers), the nearest to that first.
    fast: [(x, y, joined)] the other fast vias near (v's partner among them); free, legs, size: as gnd_sites.
    hi: the farthest distance tried, if not gnd_range's (a fast single-ended via's ground via: SE_REACH, with layers
    ("F.Cu", "B.Cu"), a via antipads.py does not hole).
    Returns (x, y) or None.  routes.pair_gnd_vias lays the router's pairs' ground vias with it; gnd_sites, for a
    planned via pair, calls it for each via; routes.se_return_vias, a fast single-ended via's."""
    lo, full, hi_ = gnd_range(layers)
    hi = hi_ if hi is None else hi
    allfast = [(v[0], v[1], layers)] + list(fast)
    pad = size[0] / 2
    # the preferred distance first, then the others of lo..hi in 0.05 mm steps, the nearest to it first (F-In2:
    # 0.95, 0.90, 1.00, 0.85; a via with no holes: 0.90, 0.85, 0.95, 0.80, 1.00, 0.75)
    radii = {round(lo + 0.05 * i, 3) for i in range(int(round((hi - lo) / 0.05)) + 1)} | {round(full, 3)}
    radii = sorted(radii, key=lambda r: (abs(r - full), r > full))
    o = _unit(out) if (abs(out[0]) + abs(out[1])) > 1e-9 else (1.0, 0.0)
    a0 = math.atan2(o[1], o[0])
    for r in radii:
        for s in [0] + [k * sg for k in range(1, 12) for sg in (1, -1)] + [12]:
            a = a0 + s * math.pi / 12
            q = (round(v[0] + r * math.cos(a), 3) + 0.0, round(v[1] + r * math.sin(a), 3) + 0.0)
            if not gnd_ok(q, allfast)[0]:
                continue
            if any(_seg_d(q, a_, b_) < pad + leg_clear + w / 2 for a_, b_, w in legs):
                continue
            if free is None or free(q[0], q[1], size):
                return q
    return None


def gnd_site_sized(v, out, layers=("F.Cu", "In2.Cu"), free=None, fast=(), legs=(), sizes=(VIA, SV), leg_clear=0.15, hi=None):
    """gnd_site at the first of `sizes` that has a site: the class size first (0.45/0.25: the ground via S4's via models
    have, one 0.95 mm from the signal via, sim/em_lib/via_models.py E8_GND_VIA), 0.30/0.15 only where that does not fit.
    The rule is by centres (rule 2), so both sizes take the same sites as far as the holes go; the larger needs 0.075 mm
    more room all round on the board (`free`) and 0.05 mm more from another drill.  `free` must also keep the hole out
    of every component pad (routes.pair_gnd_vias does).  hi: as gnd_site.  Returns (x, y, (pad, drill)) or None."""
    for size in sizes:
        q = gnd_site(v, out, layers, free, fast, legs, size, leg_clear, hi)
        if q is not None:
            return (q[0], q[1], tuple(size))
    return None


def gnd_sites(p, n, direction=None, layers=("F.Cu", "In2.Cu"), free=None, fast=(), legs=(), size=None, shared=True,
              leg_clear=0.15, sizes=(VIA, SV)):
    """The ground-via sites for a planned via pair.

    p, n       the two signal vias' centres (x, y), mm
    direction  the pair's run at the transition (dx, dy), any length; None: across the line through p and n
    layers     the layers the two vias join, e.g. ("F.Cu", "In2.Cu")
    free       free(x, y, size) -> bool: may a ground via of `size` (pad, drill) stand there on the board (every other
               net's copper on every layer, hole to hole, the grid's bans; routes._via_free does it)?  None: geometry only
    fast       [(x, y, joined layers)] the other fast vias near (their holes are kept clear too)
    legs       [(a, b, w)] the pair's own legs near the vias on any layer, as segments: a through ground via keeps
               leg_clear + its pad from every one
    shared     also try one ground via for both (possible only where no leg runs: an end or a U-turn)

    size / sizes  the ground via's (pad, drill): `sizes` are tried in order, the class size 0.45/0.25 first and
               0.30/0.15 only where that has no site (size=: that one size only)

    Returns (sites, why): sites is [(x, y, (pad, drill))] - two sites, p's then n's, or one that serves both - and why
    is "" or what is missing ("no site for P", ...).  Each site is 0.85-1.00 mm (by gnd_range(layers)) from the via it serves, outside
    both vias' holes and the others', preferring the distance that keeps every hole at its target (0.95 for F-In2) and
    the spot straight out from the pair on the line through the two vias, then round the ring a step of 15 degrees at a
    time, then the nearer radii."""
    lo, full, hi = gnd_range(layers)
    axis = _unit((p[0] - n[0], p[1] - n[1]))                    # n -> p
    if direction is not None:
        d = _unit(direction)
    else:
        d = (-axis[1], axis[0])
    allfast = [(p[0], p[1], layers), (n[0], n[1], layers)] + list(fast)
    sizes = (tuple(size),) if size is not None else tuple(tuple(z) for z in sizes)

    def seg_d(q, a, b):
        dx, dy = b[0] - a[0], b[1] - a[1]
        L2 = dx * dx + dy * dy
        t = 0.0 if L2 < 1e-12 else max(0.0, min(1.0, ((q[0] - a[0]) * dx + (q[1] - a[1]) * dy) / L2))
        return math.hypot(q[0] - a[0] - t * dx, q[1] - a[1] - t * dy)

    def ok(q, size):
        if not gnd_ok(q, allfast)[0]:
            return False
        if any(seg_d(q, a, b) < size[0] / 2 + leg_clear + w / 2 for a, b, w in legs):
            return False
        return free is None or bool(free(q[0], q[1], size))

    if shared:
        # one via for both: within reach of both and outside both vias' holes, on the pair's centreline, either side
        m = ((p[0] + n[0]) / 2, (p[1] + n[1]) / 2)
        half = math.hypot(p[0] - n[0], p[1] - n[1]) / 2
        if half < hi:
            h_lo = math.sqrt(max(0.0, lo * lo - half * half))
            h_hi = math.sqrt(hi * hi - half * half)
            h_full = math.sqrt(max(0.0, full * full - half * half))
            hs = [h for h in (h_full, (h_full + h_hi) / 2, h_hi - 0.01, (h_lo + h_full) / 2, h_lo + 0.01)
                  if h_lo <= h <= h_hi]
            for size_ in sizes:
                for h in hs:
                    for sg in (1, -1):
                        q = (round(m[0] + sg * h * d[0], 3) + 0.0, round(m[1] + sg * h * d[1], 3) + 0.0)
                        if all(lo - 1e-6 <= math.hypot(q[0] - v[0], q[1] - v[1]) <= hi + 1e-6 for v in (p, n)) \
                                and ok(q, size_):
                            return [(q[0], q[1], size_)], ""
    sites, why = [], []
    for name, v, o_, out in (("P", p, n, axis), ("N", n, p, (-axis[0], -axis[1]))):
        got = gnd_site_sized(v, out, layers, free, [(o_[0], o_[1], layers)] + list(fast), legs, sizes, leg_clear)
        if got is None:
            why.append("no site for %s's via at (%.2f, %.2f)" % (name, v[0], v[1]))
        else:
            sites.append(got)
    return sites, "; ".join(why)


def antipads_agree():
    """(KiCad's python) holes() against gen/antipads.rule8 for every pair of joined layers: [] or the differences."""
    import antipads as AP
    bad = []
    for J in (("F.Cu", "In2.Cu"), ("F.Cu", "In2.Cu", "B.Cu"), ("B.Cu", "In5.Cu"), ("F.Cu", "In5.Cu"), ("B.Cu", "In2.Cu"),
              ("In2.Cu", "In5.Cu"), ("F.Cu", "B.Cu"), ("F.Cu", "In5.Cu", "B.Cu")):
        a = AP.rule8({AP.STACK.index(L) for L in J}) or {}
        a = {AP.STACK[i]: tuple(v) for i, v in a.items()}
        if a != holes(J):
            bad.append((J, a, holes(J)))
    return bad


if __name__ == "__main__":
    print("fastvia: %s, %d copper layers" % (ST.NAME, ST.N_CU))
    for J in (("F.Cu", "In2.Cu"), ("B.Cu", "In5.Cu"), ("F.Cu", "In5.Cu"), ("B.Cu", "In2.Cu"), ("In2.Cu", "In5.Cu"),
              ("F.Cu", "B.Cu")):
        h = holes(J)
        print("  %-14s ground via %.2f (every hole at target from %.2f) to %.2f mm; holes %s" % (
            "-".join(L.split(".")[0] for L in J), *gnd_range(J),
            " ".join("%s %.2f/%.2f" % (L.split(".")[0], t, f) for L, (t, f) in h.items()) or "none"))
    wl, wr = ST.PAIR_INNER[0], ST.W_IN2_50
    print("  another net's via from an In2 leg's centre (0.12): %.3f (0.45/0.25), %.3f (0.30/0.15); from a 0.17 line: %.3f / %.3f"
          % (in2_keep(wl, 0.25), in2_keep(wl, 0.15), in2_keep(wr, 0.25), in2_keep(wr, 0.15)))
    print("  another fast via's 0.80 / 0.70 hole from a leg's centre: %.2f / %.2f; from a line's: %.2f / %.2f"
          % (in2_keep_hole(wl, 0.8), in2_keep_hole(wl, 0.7), in2_keep_hole(wr, 0.8), in2_keep_hole(wr, 0.7)))
    print("  an F-In2 via from another fast or RF net's F track (hole at the floor): %.2f (0.12), %.2f (0.20), %.2f (0.29)"
          % (f_keep(0.12), f_keep(0.20), f_keep(0.29)))
    # la10_k2/s2's cases (board coordinates): Q2's planned ground via passes, Q0's four planned ground vias do not
    FI = ("F.Cu", "In2.Cu")
    q2, q2n, g2 = (67.38, 169.35), (67.83, 169.84), (67.05, 170.26)
    assert served(q2, FI, [g2], [q2 + (FI,), q2n + (FI,)]) and served(q2n, FI, [g2], [q2 + (FI,), q2n + (FI,)])
    q0, q0n = (61.2, 172.4), (60.2, 171.45)
    f0 = [q0 + (FI,), q0n + (FI,)]
    for g in ((59.5, 171.2), (59.7, 171.8), (60.6, 172.14), (61.6, 172.9)):
        assert not gnd_ok(g, f0)[0], g
    assert not served(q0, FI, [(59.5, 171.2), (59.7, 171.8), (60.6, 172.14), (61.6, 172.9)], f0)
    # an axis-run via pair as gen/pairs.py lays it: 0.8 mm apart across a run along y
    s, why = gnd_sites((0.4, 0.0), (-0.4, 0.0), (0, 1), FI, shared=False)
    assert why == "" and s == [(1.35, 0.0, VIA), (-1.35, 0.0, VIA)], (s, why)
    # with the legs along the centreline on both sides nothing is shared; at an end one via serves both
    legs = [((0.135, -3.0), (0.135, 3.0), 0.12), ((-0.135, -3.0), (-0.135, 3.0), 0.12)]
    s2_, _ = gnd_sites((0.4, 0.0), (-0.4, 0.0), (0, 1), FI, legs=legs)
    assert len(s2_) == 2, s2_
    s3_, _ = gnd_sites((0.4, 0.0), (-0.4, 0.0), (0, 1), FI, legs=[(a, (b[0], 0.0), w) for a, b, w in legs])
    assert len(s3_) == 1 and s3_[0][1] > 0.7, s3_
    for v in ((0.4, 0.0), (-0.4, 0.0)):
        assert served(v, FI, [q[:2] for q in s3_], [(0.4, 0.0, FI), (-0.4, 0.0, FI)])
    # the class size first, the small via only where the board (`free`) has no room for it
    s4_, _ = gnd_sites((0.4, 0.0), (-0.4, 0.0), (0, 1), FI, shared=False, free=lambda x, y, z: z[0] < 0.4)
    assert [q[2] for q in s4_] == [SV, SV], s4_
    print("  a 0.8 mm via pair across a run along y, F-In2: ground vias %s; at the line's end one for both: %s" % (s, s3_))
    # a fast single-ended via: which transitions keep the reference, and its ground via out to SE_REACH
    if ST.L8:
        keep = {J: keeps_reference(J) for J in (("F.Cu", "In2.Cu"), ("In5.Cu", "B.Cu"), ("In2.Cu", "In4.Cu"), ("F.Cu", "B.Cu"),
                                                ("F.Cu", "In5.Cu"), ("In2.Cu", "In5.Cu"), ("In2.Cu", "B.Cu"), ("F.Cu", "In2.Cu", "B.Cu"))}
        assert [J for J, k in keep.items() if k] == [("F.Cu", "In2.Cu"), ("In5.Cu", "B.Cu"), ("In2.Cu", "In4.Cu")], keep
        q = gnd_site_sized((0.0, 0.0), (1, 0), ("F.Cu", "B.Cu"), free=lambda x, y, z: x < -1.2, hi=SE_REACH)
        assert q is not None and 1.2 < math.hypot(q[0], q[1]) <= SE_REACH + 1e-9 and q[2] == VIA, q
        print("  fast single-ended vias keep the reference on %s; a ground via found %.2f mm out when nearer is blocked"
              % (", ".join("-".join(L.split(".")[0] for L in J) for J, k in keep.items() if k), math.hypot(q[0], q[1])))
    print("fastvia: self-test passed")
