"""Coupled differential pairs: one centreline, the legs offset from it, vias as pairs across the line.

(Layout agent 7's pair-router helper, 2026-11-26.)  Ported from the pod's gen/pairs.py (DroneChirp-TXR, Pod fix agent 3,
2026-11-26: P29's "every fast lane routed as a coupled, delay-matched pair", docs/SIMULATION_PLAN.md 5), where it took
pair_skew to 27/27 with 9 of 10 pairs coupled.  The old way (gen/routes.py's route_pairs: the first leg alone, the
second held to a corridor beside it) lets the second leg be walled in at its own end pad by the first, so the legs part.
Used by gen/routes.py only with DRONECHIRP_PAIR_ROUTER=pairs (router.CLASSES then has the "pair" class).

route_coupled(R, P, N) lays a pair as one corridor:
  1. the ends: the two nets' pieces in two clusters (end A, end B); at each end an anchor per leg, the piece's point
     nearest the other end (a pad, a planned stub's free end, an escape via);
  2. fan-out fields: from each anchor's piece, the cost of reaching each cell nearby as a single leg (a small
     Dijkstra in the leg's class, its own net lifted, its partner's copper in place);
  3. the centreline: an A* in the router's "pair" class (both legs fit wherever the centre may go), with the direction
     in the state.  Turns are 45 degrees and every segment is at least 3 cells, so each leg's mitred corners stay inside
     the corridor; a layer change is a pair of vias side by side across the line (0.4 mm either side, 0.42 on a
     diagonal) with room for a ground via outside each (0.9 mm out) and 6 cells straight after it.  Which leg runs on
     which side is fixed at the start and checked at the goal (a pair twisted between its ends is reported);
  4. the legs: the centreline offset by +-(w + gap) / 2 with mitred corners, jogged out to their vias at each layer
     change; a centreline whose legs or vias meet each other is refused (_self_conflict, the pod's fin19 TX1 shorts);
  5. the fan-outs: each leg's two ends joined to its anchors' pieces by short single-leg routes (refused when the four
     together exceed the coupled run and FAN_MAX: two legs, not a pair), then any other piece of the net by route_net.
The centreline obeys the nets' own keep-out zones (Router.zone_keep: P29's GNSS bands, P30's In2 room), widened by a
leg's offset, the grid's keep-outs and the other nets' pours (router.Grid.zone).  in2=True (the In2 50 ohm pairs, Q0, Q2,
CLK_SM): on In2 the legs also keep the In2 rule from the copper already laid (launch_check --in2: In3's ground fill under
and 3 widths beside each leg, so no other net's In3 copper within IN2_KEEP and no other net's via within IN2_VIA of a
leg's centre); routes.in2_routed registers the lines after.

Board differences from the pod handled here: the grid's origin (Grid.x0/y0: the digital region above y 0), the pours'
owner map (Grid.zone), own_via_guard's (cell, old) entries, the per-net via class (Router.via_kind "svia") and width
class (Router.cls_for), per-pair leg width and gap (geometry()).
"""
import heapq
import math
import os
import time
from array import array

import router as RR
import stack as ST             # (Layout agent 10, 2026-11-27, P31) 8 layers: In3 a solid plane under In2

W = 0.20                       # the legs (sim/rf_lines.DIFF_W); geometry() sets it per pair
GAP = 0.151                    # the gap (rf_lines.DIFF_GAP 0.15, and 1 um so nm rounding never makes 0.1499)
OFF = (W + GAP) / 2.0          # a leg's centre from the pair's centreline
# (Layout agent 10, 2026-11-27, P31) per-layer leg widths (geometry(w_layers=)): on 8 layers the inner pairs are
# 0.12 / 0.15 (In2/In5 stripline, 101 ohm) and the outer 0.20 / 0.15 (98 ohm), one gap; a layer not named takes W
W_L = {}


def wl(L):
    return W_L.get(L, W)


def offl(L):
    """A leg's centre from the centreline on layer L."""
    return (wl(L) + GAP) / 2.0

VIA_AX = 4                     # cells: a pair via's centre from the centreline on an axis run (0.40 mm; 0.8 pitch)
VIA_DG = 3                     # ... on a diagonal run, (3, 3) cells (0.42 mm)
RV_AX = 9                      # cells: a pair via's ground via outside it (0.9 mm: outside the fast via's 0.8/0.9 mm
#                                antipads, gen/antipads.py, so the fills join it; HANDOFF_ROUTING.md 13.1)
RV_DG = 6                      # ... diagonal runs, (6, 6) cells (0.85 mm)
TURN_MIN = 3                   # cells straight after every turn
START_RUN = 3                  # cells straight at the start (its direction sets the polarity)
VIA_PRE = 3                    # cells straight on the old layer before a layer change (each leg's jog to its via)
VIA_RUN = 6                    # cells straight after a layer change (the next via of each net 0.6 mm or more away)
TURN_COST = 2.0
VIA_COST = 60.0                # a pair of vias: half as dear again as one (router.VIA_COST 40)
END_GROW = (0.0, 2.0, 4.5)     # mm added to an end's radius for its centre cells, a try at a time (walled-in ends)
SOFT_COST = 4.0                # a cell through copper that may be ripped up (route_coupled's rip_ok), on top of its 1
SOFT_VIA = 40.0                # ... a pair via's site there
TRIES = 5                      # route_coupled's tries, each keeping the centre further from an end whose fan-outs failed
HEUR_W = float(os.environ.get("DRONECHIRP_COUPLED_HEUR", "1.35"))   # the heuristic's weight (1: optimal A*)
FAN_VIA = 4.0                  # mm: a fan-out's own via (router.VIA_COST's 40 cells)
# (Layout agent 11, 2026-12-01: planned lanes) FAN_STRICT[0]: a fan-out changes layer only to reach the centreline's
# layer from a piece that has no copper on it, and once: a piece that stands on the layer (a planned via, a pad on it)
# joins with no via.  So a pair's two legs, starting alike, carry the same number of vias (U104's outputs came out
# 4 / 3 and 5 / 4 without it: one leg hopping layers by its planned via and dropping back on a via of its own).
FAN_STRICT = [False]
FAN_MAX = 8.0                  # mm: the four fan-outs together may exceed the coupled run only up to this
FAN_W = 1.0                    # a leg's fan-out mm against a centreline mm (which carries both legs)
DIRS = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)]
KEEP_GROW = 0.21               # mm: the keep-outs grown for the centreline (a leg's centre is OFF from it)
BRIDGE_IN = 1.2                # mm: a pair's centre from a slot piece's side, where it crosses a bridge (centre_keep)
IN2_KEEP = 0.97                # mm: an In2 leg's centre from other nets' In3 copper (launch_check's 3 widths, 0.77, and
#                                the In3 fill's 0.2 mm clearance; routes.IN2_IN3_KEEP 1.07 for a 0.2 mm track's centre)
DEBUG = os.environ.get("DRONECHIRP_COUPLED_DEBUG", "0") == "1"
PAIR_CLS = os.environ.get("DRONECHIRP_COUPLED_CLASS", "pair")    # (debug only: another class's grid for the centre)
FIELD_W = float(os.environ.get("DRONECHIRP_COUPLED_FIELD_W", "0"))   # mm: the fan-out fields' width class (0: the legs')
DEADLINE = [None]              # time.time() past which the searches give up (route_coupled's deadline=)


def geometry(w, gap, w_layers=None):
    """Set the legs' width and gap (per pair: the In2 pairs' 0.22 mm legs, the outer pairs' 0.2; w_layers: {router
    layer: width} where a layer's legs differ, the 8-layer inner pairs' 0.12)."""
    global W, GAP, OFF
    W, GAP = w, gap
    W_L.clear()
    W_L.update(w_layers or {})
    OFF = (W + GAP) / 2.0
    need = OFF + W / 2 + 0.0145
    assert RR.CLASSES.get("pair", 0.0) >= need - 0.002, \
        "router.CLASSES['pair'] (DRONECHIRP_PAIR_ROUTER=pairs) must fit both legs: %.3f" % need


def _log(msg):
    if DEBUG:
        print("      coupled: " + msg, flush=True)


def _late():
    return DEADLINE[0] is not None and time.time() > DEADLINE[0]


# ---- geometry helpers -------------------------------------------------------------------------------------------
def _cross(a, b):
    return a[0] * b[1] - a[1] * b[0]


def _side(u, s, tol=0.3):
    """+1 / -1: which side of the travel direction u the P end of s = aP - aN lies; 0 when they are nearly in line."""
    nu, ns = math.hypot(*u), math.hypot(*s)
    if ns < 1e-6:
        return 0
    c = _cross(u, s) / (nu * ns)
    return 0 if abs(c) < tol else (1 if c > 0 else -1)


def _offset(pts, d):
    """The polyline pts offset by d to its left (n = (-uy, ux)), mitred; where two corners are so close that the
    offset segment between them would run backwards, the two mitres become one, at the crossing of the offset lines."""
    out = _offset_raw(pts, d)
    segs = [((b[0] - a[0]), (b[1] - a[1])) for a, b in zip(pts, pts[1:])]
    changed = True
    while changed and len(out) > 2:
        changed = False
        for i in range(1, len(out) - 2):
            a, b = out[i], out[i + 1]
            u = segs[i]
            if (b[0] - a[0]) * u[0] + (b[1] - a[1]) * u[1] <= 1e-9:
                p0, p1, q0, q1 = out[i - 1], out[i], out[i + 1], out[i + 2]
                r = (p1[0] - p0[0], p1[1] - p0[1])
                s_ = (q1[0] - q0[0], q1[1] - q0[1])
                den = _cross(r, s_)
                if abs(den) < 1e-12:
                    continue
                t = _cross((q0[0] - p0[0], q0[1] - p0[1]), s_) / den
                x = (p0[0] + t * r[0], p0[1] + t * r[1])
                out[i:i + 2] = [x]
                segs[i - 1:i + 2] = [segs[i - 1], segs[i + 1]] if i + 1 < len(segs) else [segs[i - 1]]
                changed = True
                break
    return out


def _offset_raw(pts, d):
    segs = []
    for a, b in zip(pts, pts[1:]):
        L = math.hypot(b[0] - a[0], b[1] - a[1])
        segs.append(((b[0] - a[0]) / L, (b[1] - a[1]) / L))
    out = []
    for i, p in enumerate(pts):
        if i == 0:
            u = segs[0]
            n = (-u[1], u[0])
            out.append((p[0] + d * n[0], p[1] + d * n[1]))
        elif i == len(pts) - 1:
            u = segs[-1]
            n = (-u[1], u[0])
            out.append((p[0] + d * n[0], p[1] + d * n[1]))
        else:
            u0, u1 = segs[i - 1], segs[i]
            n0, n1 = (-u0[1], u0[0]), (-u1[1], u1[0])
            k = 1.0 + n0[0] * n1[0] + n0[1] * n1[1]
            out.append((p[0] + d * (n0[0] + n1[0]) / k, p[1] + d * (n0[1] + n1[1]) / k))
    return out


def _simplify(pts):
    out = [pts[0]]
    for p in pts[1:]:
        if math.hypot(p[0] - out[-1][0], p[1] - out[-1][1]) < 1e-9:
            continue
        if len(out) >= 2:
            a, b = out[-2], out[-1]
            if abs(_cross((b[0] - a[0], b[1] - a[1]), (p[0] - b[0], p[1] - b[1]))) < 1e-9 and \
                    (b[0] - a[0]) * (p[0] - b[0]) + (b[1] - a[1]) * (p[1] - b[1]) > 0:
                out[-1] = p
                continue
        out.append(p)
    return out


def _dilate(g, cells, r, out=None):
    """bytearray of the cells within r of any of `cells` (only the border cells are grown); into `out` if given."""
    if out is None:
        out = bytearray(g.n)
    nx, ny = g.nx, g.ny
    m = int(math.ceil(r / RR.PITCH))
    offs = [(di, dj) for di in range(-m, m + 1) for dj in range(-m, m + 1)
            if (di * di + dj * dj) * RR.PITCH * RR.PITCH <= r * r + 1e-9]
    cs = cells if isinstance(cells, (set, frozenset)) else set(cells)
    for k in cs:
        out[k] = 1
    for k in cs:
        if (k + 1 in cs and k - 1 in cs and k + nx in cs and k - nx in cs):
            continue
        i, j = k % nx, k // nx
        for di, dj in offs:
            ii, jj = i + di, j + dj
            if 0 <= ii < nx and 0 <= jj < ny:
                out[jj * nx + ii] = 1
    return out


def _box_cells(g, arr, box):
    """{k} of the set cells of `arr` inside the cell box (i0, j0, i1, j1)."""
    i0, j0, i1, j1 = box
    nx = g.nx
    out = set()
    for j in range(j0, j1 + 1):
        r0 = j * nx + i0
        row = arr[r0:r0 + (i1 - i0 + 1)]
        if any(row):
            out.update(r0 + t for t, v in enumerate(row) if v)
    return out


def _in_box(g, cells, box):
    i0, j0, i1, j1 = box
    nx = g.nx
    return {k for k in cells if i0 <= k % nx <= i1 and j0 <= k // nx <= j1}


def centre_keep(R, nets, box):
    """{L: bytearray}: where the pair's centreline may not go, within the cell box: the grid's keep-outs and the nets'
    own zones (Router.zone_keep: P29, P30), grown by a leg's offset (KEEP_GROW)."""
    g = R.g
    t0 = time.time()
    m = int(math.ceil(KEEP_GROW / RR.PITCH)) + 1
    bx = (max(0, box[0] - m), max(0, box[1] - m), min(g.nx - 1, box[2] + m), min(g.ny - 1, box[3] + m))
    zk = R.__dict__.get("zone_keep", {}) or {}
    zones = [zk.get(n) for n in nets if zk.get(n)]
    out = {}
    for L in range(RR.NL):
        cells = _box_cells(g, g.keep[L], bx)
        for z in zones:
            zc = z[0].get(L)
            if zc:
                cells |= _in_box(g, zc, bx)
        out[L] = _dilate(g, cells, KEEP_GROW) if cells else bytearray(g.n)
    # (Layout agent 11, 2026-12-01) a pair crosses a slot bridge with In1 as its one plane, and In1 ends 0.3 mm inside
    # the bridge's edge.  The pair wants three gaps of plane beyond its outer leg (the coordinator), so its centre stays
    # BRIDGE_IN from every slot piece's side: 0.3 + 3 x 0.15 + the leg's offset and half width, and a little.
    try:
        import outline as _O
        nx = g.nx
        for (x0, y0, x1, y1) in _O.SLOTS:
            for xa, xb in ((x0 - BRIDGE_IN, x0), (x1, x1 + BRIDGE_IN)):
                i0, j0, i1, j1 = g.box(xa, y0 - 0.3, xb, y1 + 0.3)
                if i1 < bx[0] or i0 > bx[2] or j1 < bx[1] or j0 > bx[3] or i1 < i0:
                    continue
                one = b"\x01" * (i1 - i0 + 1)
                for L in out:
                    for j in range(j0, j1 + 1):
                        out[L][j * nx + i0:j * nx + i1 + 1] = one
    except ImportError:
        pass
    _log("centre keep-outs built in %.1f s" % (time.time() - t0))
    return out


def corridor_keep(g, kd, corridor, ends, rads, layers=()):
    """(Layout agent 11, 2026-12-01: planned lanes) kd with every cell outside a lane closed to the centreline.
    corridor: {router layer: [(x0, y0, x1, y1), ...]} in placement mm, the boxes the pair's centre may run in on that
    layer; a layer not named is closed.  The squares round the pair's two ends (where its fan-outs start; `ends` their
    middles, `rads` their radii) stay as kd has them on every one of the pair's `layers`, so the fan-outs and the first
    via pair at a pin are the pair router's own."""
    nx, ny = g.nx, g.ny
    out = {}
    for L in kd:
        m = bytearray(b"\x01") * g.n
        boxes = [tuple(b) for b in corridor.get(L, corridor.get(str(L), ()))]
        if boxes or L in layers:
            boxes += [(mx - r, my - r, mx + r, my + r) for (mx, my), r in zip(ends, rads)]
        for x0, y0, x1, y1 in boxes:
            i0, j0, i1, j1 = g.box(x0, y0, x1, y1)
            i0, j0, i1, j1 = max(0, i0), max(0, j0), min(nx - 1, i1), min(ny - 1, j1)
            if i1 < i0:
                continue
            z = bytes(i1 - i0 + 1)
            for j in range(j0, j1 + 1):
                m[j * nx + i0:j * nx + i1 + 1] = z
        out[L] = bytearray((int.from_bytes(kd[L], "little") | int.from_bytes(m, "little")).to_bytes(g.n, "little"))
    return out


def in2_keep(R, nets, box, reach_extra=0.0):
    """bytearray: the In2 cells where a leg's centre would break the In2 rule against copper already laid (another
    net's In3 copper within IN2_KEEP, a via's In3 footprint the same; GND's own copper is the fill), grown by OFF for the
    centreline.  Within the cell box."""
    g = R.g
    if ST.L8 and os.environ.get("DRONECHIRP_IN2_KEEP8", "1") != "0":     # (0: the 6-layer figure, for an A/B)
        return _in2_keep8(R, nets, box, reach_extra)
    r = IN2_KEEP + offl(1) + reach_extra
    m = int(math.ceil(r / RR.PITCH)) + 1
    bx = (max(0, box[0] - m), max(0, box[1] - m), min(g.nx - 1, box[2] + m), min(g.ny - 1, box[3] + m))
    x0, y0 = g.pos(bx[1] * g.nx + bx[0])
    x1, y1 = g.pos(bx[3] * g.nx + bx[2])
    cells = set()
    for it in R.items:
        if it.what == "dead" or it.net in nets or it.net == "GND" or not it.cells or 3 not in it.cells:
            continue
        if ST.L8 and not all(L in it.cells for L in ST.ALL):
            continue                  # (8 layers: In3 is a plane only a through via or hole cuts; index 3 is In5)
        sh = it.shape
        if sh and sh[0] in ("disc", "seg", "rect"):
            # (a cheap box test first: most items are nowhere near)
            if sh[0] == "seg":
                xa, xb, ya, yb = min(sh[1], sh[3]), max(sh[1], sh[3]), min(sh[2], sh[4]), max(sh[2], sh[4])
            else:
                xa, xb, ya, yb = sh[1], sh[1], sh[2], sh[2]
            if xb < x0 - 3.0 or xa > x1 + 3.0 or yb < y0 - 3.0 or ya > y1 + 3.0:
                continue
        cells |= _in_box(g, it.cells[3], bx)
    # other nets' pours on In3 (their cells; the zone items' own cells are in it.cells too, but the owner map is exact)
    zl = g.zone[3]
    for k in (() if ST.L8 else _box_cells(g, zl, bx)):     # (8 layers: no pour on In3)
        cells.add(k)
    return _dilate(g, cells, r) if cells else bytearray(g.n)


def _in2_keep8(R, nets, box, reach_extra=0.0, w=None):
    """(Layout agent 11's gates helper, 2026-12-01) in2_keep on 8 layers, sized by gen/fastvia.py's rule 5.  In1 and In3
    are solid planes there, so only what drills them counts, each by its own hole: another net's via closes the cells
    within reach + drill/2 + 0.2 + 0.02 of its centre (a 0.12 mm leg: 0.765 mm from a 0.45/0.25 via, 0.715 from a
    0.30/0.15), another fast net's via those within reach + its 0.8 mm hole + 0.07 (1.29), any other through copper (a
    through-hole pad) those within reach + 0.23 of its copper; all grown by the leg's offset for the centreline.  The
    6-layer figure kept here until now (IN2_KEEP 0.97 mm beyond a via's pad: 1.33 mm from its centre for the
    centreline, 1.20 for a leg) closed the clock column to CLK_SM and Q2 on la10_k2, the pair router fell back to its
    try without the rule, and both pairs were laid 0.42-0.63 mm from thirteen vias already there (--in2: 93 points a
    layer).  w: the leg's width (the layer's, wl(1))."""
    import fastvia as FV
    g = R.g
    w = wl(1) if w is None else w
    grow = offl(1) + reach_extra
    fast = R.__dict__.get("fast_nets") or ()
    r_max = FV.in2_keep_hole(w, FV.R_F2IN2) + grow
    m = int(math.ceil(r_max / RR.PITCH)) + 1
    bx = (max(0, box[0] - m), max(0, box[1] - m), min(g.nx - 1, box[2] + m), min(g.ny - 1, box[3] + m))
    x0, y0 = g.pos(bx[1] * g.nx + bx[0])
    x1, y1 = g.pos(bx[3] * g.nx + bx[2])
    out = bytearray(g.n)
    other = set()
    nx = g.nx
    for it in R.items:
        if it.what == "dead" or it.net in nets or it.net == "GND" or not it.cells:
            continue
        if not all(L in it.cells for L in ST.ALL):
            continue                  # (not through the planes)
        if it.seg and it.seg[0] == "via":
            _, x, y, drill = it.seg
            if not (x0 - 2.0 <= x <= x1 + 2.0 and y0 - 2.0 <= y <= y1 + 2.0):
                continue
            r = (FV.in2_keep_hole(w, FV.R_F2IN2) if it.net.split("/")[-1] in fast else FV.in2_keep(w, drill)) + grow
            for k in g._disc(x, y, r):
                if bx[0] <= k % nx <= bx[2] and bx[1] <= k // nx <= bx[3]:
                    out[k] = 1
            continue
        sh = it.shape
        if sh and sh[0] in ("disc", "seg", "rect"):
            if sh[0] == "seg":
                xa, xb, ya, yb = min(sh[1], sh[3]), max(sh[1], sh[3]), min(sh[2], sh[4]), max(sh[2], sh[4])
            else:
                xa, xb, ya, yb = sh[1], sh[1], sh[2], sh[2]
            if xb < x0 - 3.0 or xa > x1 + 3.0 or yb < y0 - 3.0 or ya > y1 + 3.0:
                continue
        other |= _in_box(g, it.cells[1], bx)
    if other:
        d = _dilate(g, other, FV.in2_reach(w) + FV.HOLE_CLEAR + 0.03 + grow)
        j0, j1 = bx[1], bx[3]
        for j in range(j0, j1 + 1):
            r0 = j * nx
            row = d[r0 + bx[0]: r0 + bx[2] + 1]
            if any(row):
                for t, v in enumerate(row):
                    if v:
                        out[r0 + bx[0] + t] = 1
    return out


# ---- the ends ---------------------------------------------------------------------------------------------------
def _points(R, ids):
    """[(x, y, layers, item id)] of a piece: pad centres, via centres, track ends."""
    out = []
    for i in ids:
        it = R.items[i]
        if it.what == "dead":
            continue
        Ls = tuple(sorted(it.cells.keys()))
        if it.seg and it.seg[0] == "via":
            out.append((it.seg[1], it.seg[2], Ls, i))
        elif it.seg:
            L, a, b, w = it.seg
            out.append((a[0], a[1], (L,), i))
            out.append((b[0], b[1], (L,), i))
        elif "." in it.what and getattr(R, "pads", None) is not None:
            ref, num = it.what.rsplit(".", 1)
            xy = R.pads.xy.get((ref, num))
            if xy is not None:
                out.append((xy[0], xy[1], Ls, i))
        elif it.shape is not None and it.shape[0] in ("disc", "rect"):
            out.append((it.shape[1], it.shape[2], Ls, i))
    return out


def _centroid(pts):
    return (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))


def ends(R, P, N):
    """The pair's two ends: [(end A), (end B)], each {net: (anchor (x, y), layers, piece ids, other pieces)}, or None
    with a reason."""
    pieces = []
    for net in (P, N):
        for grp in R.groups(net):
            pts = _points(R, grp)
            if pts:
                pieces.append((net, grp, pts, _centroid(pts)))
    if sum(1 for p in pieces if p[0] == P) < 2 or sum(1 for p in pieces if p[0] == N) < 2:
        return None, "a leg is already whole"
    best = (-1, None, None)
    for a in range(len(pieces)):
        for b in range(a + 1, len(pieces)):
            d = math.hypot(pieces[a][3][0] - pieces[b][3][0], pieces[a][3][1] - pieces[b][3][1])
            if d > best[0]:
                best = (d, a, b)
    ca, cb = pieces[best[1]][3], pieces[best[2]][3]
    cl = ([], [])
    for p in pieces:
        da = math.hypot(p[3][0] - ca[0], p[3][1] - ca[1])
        db = math.hypot(p[3][0] - cb[0], p[3][1] - cb[1])
        cl[0 if da <= db else 1].append(p)
    out = []
    for e in (0, 1):
        other = _centroid([q for p in cl[1 - e] for q in p[2]])
        end = {}
        for net in (P, N):
            mine = [p for p in cl[e] if p[0] == net]
            if not mine:
                return None, "end %s has no piece of %s" % ("AB"[e], net.split("/")[-1])

            def rank(q):
                it = R.items[q[3]]
                if it.seg and it.seg[0] == "via":
                    return 0
                return 1 if it.seg else 2
            cand = [(rank(q), math.hypot(q[0] - other[0], q[1] - other[1]), q, p) for p in mine for q in p[2]]
            _, _, q, p = min(cand, key=lambda t: (t[0], t[1]))
            end[net] = ((q[0], q[1]), q[2], p[1], [m[1] for m in mine if m is not p])
            end.setdefault("_cand", {})[net] = (cand, mine)
        # (this board: G1_MUX_N's anchor was R818's pad, 7 mm from P's escape via at U811.4, its own pin U811.3 beside
        # it a piece left over: when the two anchors stand over 3 mm apart, the pair of points nearest each other, a
        # little toward the other end, by rank as before)
        (cP, mP), (cN, mN) = end["_cand"][P], end["_cand"][N]
        del end["_cand"]
        if math.hypot(end[P][0][0] - end[N][0][0], end[P][0][1] - end[N][0][1]) > 3.0:
            _, a, b = min(((ra + rb) * 0.5 + math.hypot(qa[0] - qb[0], qa[1] - qb[1]) + 0.3 * (da + db) / 2, (qa, pa),
                           (qb, pb)) for ra, da, qa, pa in cP for rb, db, qb, pb in cN)
            for net, (q, p), mine in ((P, a, mP), (N, b, mN)):
                end[net] = ((q[0], q[1]), q[2], p[1], [m[1] for m in mine if m is not p])
        out.append(end)
    return out, ""


# ---- searches ---------------------------------------------------------------------------------------------------
def _field(R, net, ids, layers, radius, centre, cls=None):
    """{(L, k): cost (mm)} of reaching each cell within `radius` of `centre` from the piece `ids` as a single leg of
    class `cls` (the net's for W) on `layers`, with a via of its own where one fits (FAN_VIA mm) (the net lifted; its
    own zones applied; other nets' pours closed)."""
    g = R.g
    nx = g.nx
    cls = cls or R.cls_for(net, FIELD_W or W)
    vcls = R.via_kind.get(net, "via")
    me = R.nid(net)
    R.lift(net)
    guard = R.own_via_guard(net)
    try:
        src = R.fit_cells(ids, layers, cls)
        seeds = set(L for L, _ in src) if FAN_STRICT[0] else None
        cx, cy = centre
        r2 = radius * radius
        dist = {}
        pq = []
        for (L, k) in src:
            dist[(L, k)] = 0.0
            pq.append((0.0, L, k))
        heapq.heapify(pq)
        while pq:
            d, L, k = heapq.heappop(pq)
            if dist.get((L, k), 1e18) < d - 1e-9:
                continue
            gl, kl, zl = g.g[(L, cls)], g.keep[L], g.zone[L]
            i, j = k % nx, k // nx
            for di, dj in DIRS:
                ii, jj = i + di, j + dj
                if not (0 <= ii < nx and 0 <= jj < g.ny):
                    continue
                x, y = g.x0 + ii * RR.PITCH, g.y0 + jj * RR.PITCH
                if (x - cx) ** 2 + (y - cy) ** 2 > r2:
                    continue
                kk = jj * nx + ii
                if gl[kk] or kl[kk] or (zl[kk] and zl[kk] != me):
                    continue
                if di and dj and (gl[k + di] or gl[k + dj * nx]):
                    continue
                nd = d + (0.1414 if di and dj else 0.1)
                if nd < dist.get((L, kk), 1e18) - 1e-9:
                    dist[(L, kk)] = nd
                    heapq.heappush(pq, (nd, L, kk))
            if len(layers) > 1 and not g.novia[k] and not any(g.g[(LL, vcls)][k] for LL in range(RR.NL)) and \
                    (seeds is None or L in seeds):
                nd = d + FAN_VIA
                for LL in layers:
                    if seeds is not None and LL in seeds:
                        continue                   # (FAN_STRICT) the piece stands on that layer already
                    if LL != L and not g.g[(LL, cls)][k] and not g.keep[LL][k] and \
                            not (g.zone[LL][k] and g.zone[LL][k] != me) and nd < dist.get((LL, k), 1e18) - 1e-9:
                        dist[(LL, k)] = nd
                        heapq.heappush(pq, (nd, LL, k))
    finally:
        R.restore_novia(guard)
        R.drop(net)
    return dist


IN2_SOFT = int(os.environ.get("DRONECHIRP_IN2_SOFT", "6"))    # x SOFT_COST a cell inside the In2 keep on the soft try (0: off)


def _centreline(R, eA, eB, layers, layer_cost, kd, nv, lam, bbox, max_pop, via_cost=VIA_COST, need_rv=True,
                hard=None, vcls="via", extra=None, extra_soft=None):
    """The A* over (layer, cell, direction).  eA / eB: the ends ({"cells": the centre cells, "fP"/"fN": the legs'
    fan-out fields, "s": P's anchor less N's}); a start or goal costs its two legs' fan-outs, each read at the leg's
    own end (OFF beside the centre, on its side for polarity lam).  Returns (path, total) with path a list of (L, k)
    states (the start cell first; consecutive states on two layers at one cell are a via), or (None, why).
    hard: {"pair": {L: grid}, "via": [grid per layer]} without the copper that may be ripped up (soft walls).
    extra: {L: bytearray} more cells closed to the centre (the In2 rule, in2_keep)."""
    g = R.g
    tc0 = time.time()
    sA, sB = eA["s"], eB["s"]

    def fan(e, L, k, d):
        u = DIRS[d]
        ln = math.hypot(u[0], u[1])
        ox, oy = -u[1] / ln * offl(L) * lam, u[0] / ln * offl(L) * lam
        x, y = g.pos(k)
        a = e["fP"].get((L, g.k(x + ox, y + oy)))
        b = e["fN"].get((L, g.k(x - ox, y - oy)))
        return None if a is None or b is None else FAN_W * (a + b) / RR.PITCH
    goals = eB["cells"]
    nx = g.nx
    i0, j0, i1, j1 = bbox
    NXB, NYB = i1 - i0 + 1, j1 - j0 + 1
    use = list(layers)
    li = {L: t for t, L in enumerate(use)}
    N = len(use) * NXB * NYB * 8
    INF = 3.0e38
    best = array("d", [INF]) * N                 # (the pod: float32 here made states at g ~150 look stale: 1e-5 ulp)
    par = array("i", [-1]) * N
    full_pg = {L: g.g[(L, PAIR_CLS)] for L in use}
    full_vg = [g.g[(L, vcls)] for L in range(RR.NL)]
    pg = hard["pair"] if hard else full_pg
    vg = hard["via"] if hard else full_vg
    keep = g.keep
    zone = g.zone
    cost = {}
    for L in use:
        ph, pv = RR.DIR_PENALTY[L]
        lc = (layer_cost or {}).get(L, 1.0)
        cost[L] = [(ph if dj == 0 else pv if di == 0 else 1.414 * (ph + pv) / 2.0) * lc for di, dj in DIRS]
    dk = [dj * nx + di for di, dj in DIRS]

    def sid(L, k, d):
        return ((li[L] * NYB + (k // nx - j0)) * NXB + (k % nx - i0)) * 8 + d

    def unsid(s):
        d = s % 8
        c = s // 8
        i = c % NXB
        c //= NXB
        j = c % NYB
        return use[c // NYB], (j + j0) * nx + (i + i0), d

    edge = [0]
    # one lookup per cell: the pair class, the grown keep-outs, another net's pour (the pair's nets own none), the In2
    # rule; and the box's edge (cells outside it blocked)
    blk = {}
    for L in use:
        b = bytearray(b"\x01") * g.n
        gl, kl, zl = pg[L], kd[L], zone[L]
        xl = (extra or {}).get(L)
        for j in range(j0, j1 + 1):
            r0 = j * nx + i0
            r1 = r0 + NXB
            if xl is None:
                b[r0:r1] = bytes(1 if (x or y or z) else 0 for x, y, z in zip(gl[r0:r1], kl[r0:r1], zl[r0:r1]))
            else:
                b[r0:r1] = bytes(1 if (x or y or z or w) else 0
                                 for x, y, z, w in zip(gl[r0:r1], kl[r0:r1], zl[r0:r1], xl[r0:r1]))
        blk[L] = b
    soft = {}
    for L in use:
        sb = bytearray(g.n)
        if hard:
            fl, gl = full_pg[L], pg[L]
            for j in range(j0, j1 + 1):
                r0 = j * nx + i0
                r1 = r0 + NXB
                sb[r0:r1] = bytes(1 if (x and not y) else 0 for x, y in zip(fl[r0:r1], gl[r0:r1]))
        xs_ = (extra_soft or {}).get(L)
        if xs_ is not None and IN2_SOFT > 0:
            # (the gates helper) the In2 rule as a cost: a cell inside the keep is IN2_SOFT soft cells dear, so the
            # centre leaves the rule only where no other way is and for as short as it can
            for j in range(j0, j1 + 1):
                r0 = j * nx + i0
                r1 = r0 + NXB
                sb[r0:r1] = bytes(min(255, a + IN2_SOFT * (1 if b else 0)) for a, b in zip(sb[r0:r1], xs_[r0:r1]))
        soft[L] = sb
    inbox = bytearray(g.n)
    for j in range(j0, j1 + 1):
        inbox[j * nx + i0: j * nx + i1 + 1] = b"\x01" * NXB
    diag = [(DIRS[d][0], DIRS[d][1] * nx) if d % 2 else None for d in range(8)]

    def free(L, k, d):
        """the step into cell k on L along direction d (from k - dk[d]) is legal"""
        b = blk[L]
        if b[k]:
            if not inbox[k]:
                edge[0] += 1
            return False
        dd = diag[d]
        if dd:
            kp = k - dk[d]
            if b[kp + dd[0]] or b[kp + dd[1]]:
                return False
        return True

    def run(L, k, d, m):
        """k moved m cells along d on L, each step legal: (the end cell, or -1; the cost of the soft cells crossed)"""
        sb = soft[L]
        n = 0
        for _ in range(m):
            k = k + dk[d]
            if not free(L, k, d):
                return -1, 0
            n += sb[k]
        return k, n * SOFT_COST

    gnv = g.novia
    vmemo = {}

    def via_ok(c, bans):
        """a through via at cell c: free on every layer, no keep-out, not banned (bans: nv for the pair's own, the
        grid's novia for a ground via)"""
        key = (c, bans is gnv)
        v = vmemo.get(key)
        if v is None:
            v = 0 <= c < g.n and not bans[c] and not any(vv[c] for vv in vg) and \
                not any(keep[LL][c] for LL in range(RR.NL))
            if v and hard and any(vv[c] for vv in full_vg):
                v = 2
            vmemo[key] = v
        return v

    def rv_room(k, p, m, sgn, d):
        """a free spot for a ground via outside the sgn side's signal via, within 1 mm of it"""
        out = m + (RV_AX if d % 2 == 0 else RV_DG)
        step = p[1] * nx + p[0]
        for a in (0, 1, -1, 2, -2):
            if via_ok(k + sgn * out * step + a * dk[d], gnv):
                return True
        return False

    # the heuristic: the cost to go from each cell to the goal, by a Dijkstra back from the goal cells over the same
    # cells and costs but without the turn and via rules (so never more than the real cost)
    t1 = time.time()
    pvmemo = {}

    def pv_ok(k):
        v = pvmemo.get(k)
        if v is None:
            v = False
            for d in range(4):
                p = DIRS[(d + 2) % 8]
                m = VIA_AX if d % 2 == 0 else VIA_DG
                st_ = p[1] * nx + p[0]
                if via_ok(k + m * st_, nv) and via_ok(k - m * st_, nv) and \
                        (not need_rv or (rv_room(k, p, m, +1, d) and rv_room(k, p, m, -1, d))):
                    v = True
                    break
            pvmemo[k] = v
        return v
    INFF = 3.0e38
    togo = {L: array("d", [INFF]) * g.n for L in use}
    q = []
    for (L, k) in goals:
        if L in togo and not blk[L][k]:
            fc = [fan(eB, L, k, d) for d in range(8) if _side(DIRS[d], sB) == lam]
            fc = [c for c in fc if c is not None]
            if fc:
                togo[L][k] = min(fc)
                q.append((min(fc), L, k))
    heapq.heapify(q)
    while q:
        dcur, L, k = heapq.heappop(q)
        tl = togo[L]
        if dcur > tl[k]:
            continue
        b_, sb, cl = blk[L], soft[L], cost[L]
        enter = dcur + SOFT_COST * sb[k]
        for d in range(8):
            kk = k - dk[d]
            if b_[kk]:
                if not inbox[kk]:
                    edge[0] += 1                    # (the field met the box: a wider margin may find the way)
                continue
            dd = diag[d]
            if dd and (b_[kk + dd[0]] or b_[kk + dd[1]]):
                continue
            nd = enter + cl[d]
            if nd < tl[kk]:
                tl[kk] = nd
                heapq.heappush(q, (nd, L, kk))
        if not pv_ok(k):
            continue
        for LL in use:
            if LL != L and not blk[LL][k] and dcur + via_cost < togo[LL][k]:
                togo[LL][k] = dcur + via_cost
                heapq.heappush(q, (dcur + via_cost, LL, k))
    hw = HEUR_W

    def h(L, k):
        v = togo[L][k]
        return v * hw if v < INFF else None

    _log("cost-to-go field in %.1f s (grids %.1f s before it): %d goal cells seeded of %d, %d cells reached" % (
        time.time() - t1, t1 - tc0, sum(1 for L in use for k in () ) + len([1 for (L, k) in goals if L in togo and
                                                                        togo[L][k] < INFF]), len(goals),
        sum(sum(1 for v in togo[L] if v < INFF) for L in use) if DEBUG else -1))
    pq = []
    start_of = {}
    why0 = [0, 0, 0, 0, 0]                         # (debug: starts by fate: side, fan, run, h, pushed)
    for (L, k) in eA["cells"]:
        if L not in li:
            continue
        for d in range(8):
            if _side(DIRS[d], sA) != lam:
                why0[0] += 1
                continue
            c0 = fan(eA, L, k, d)
            if c0 is None:
                why0[1] += 1
                continue
            k2, sc = run(L, k, d, START_RUN)
            if k2 < 0:
                why0[2] += 1
                continue
            if h(L, k2) is None:
                why0[3] += 1
            else:
                why0[4] += 1
            gc = c0 + START_RUN * cost[L][d] + sc
            s = sid(L, k2, d)
            if gc < best[s]:
                best[s] = gc
                par[s] = -2
                start_of[s] = (L, k)
                hv_ = h(L, k2)
                if hv_ is not None:
                    heapq.heappush(pq, (gc + hv_, -gc, s))
    found, total, pops = -1, INF, 0
    first_goal = None
    h0 = min(pq)[0] if pq else -1
    late = False
    while pq:
        f, gc, s = heapq.heappop(pq)
        gc = -gc
        if s < 0:
            found, total = -s - 1, gc
            break
        if gc > best[s] + 1e-6:
            continue
        pops += 1
        if pops > max_pop:
            break
        if not pops % 50000 and _late():
            late = True
            break
        L, k, d = unsid(s)
        if (L, k) in goals and _side(DIRS[d], sB) == lam:
            gk = fan(eB, L, k, d)
            if gk is not None and gc + gk < total:
                if first_goal is None:
                    first_goal = (pops, gc + gk, f)
                total = gc + gk
                heapq.heappush(pq, (total, -total, -s - 1))
        moves = []
        k2 = k + dk[d]
        if free(L, k2, d):
            moves.append((L, k2, d, cost[L][d] + SOFT_COST * soft[L][k2]))
        for d2 in ((d + 1) % 8, (d - 1) % 8):
            k2, sc = run(L, k, d2, TURN_MIN)
            if k2 >= 0:
                moves.append((L, k2, d2, TURN_MIN * cost[L][d2] + TURN_COST + sc))
        kv, sc0 = run(L, k, d, VIA_PRE)
        if kv >= 0:
            p = DIRS[(d + 2) % 8]
            m = VIA_AX if d % 2 == 0 else VIA_DG
            va, vb = kv + m * (p[1] * nx + p[0]), kv - m * (p[1] * nx + p[0])
            oa, ob = via_ok(va, nv), via_ok(vb, nv)
            if oa and ob and (not need_rv or (rv_room(kv, p, m, +1, d) and rv_room(kv, p, m, -1, d))):
                vs = SOFT_VIA * ((oa == 2) + (ob == 2))
                for LL in use:
                    if LL == L or blk[LL][kv]:
                        continue
                    k2, sc = run(LL, kv, d, VIA_RUN)
                    if k2 >= 0:
                        moves.append((LL, k2, d, via_cost + (VIA_PRE * cost[L][d] + sc0) + VIA_RUN * cost[LL][d] + sc
                                      + vs))
        for (L2, k2, d2, c) in moves:
            s2 = sid(L2, k2, d2)
            ng = gc + c
            if ng < best[s2] - 1e-6:
                hv_ = h(L2, k2)
                if hv_ is None:
                    continue
                best[s2] = ng
                par[s2] = s
                heapq.heappush(pq, (ng + hv_, -ng, s2))
    _log("search: %d steps in %.1f s (first f %.1f; first goal at step %s; %d left in the heap; starts: %d wrong "
         "side, %d no fan-out, %d no run, %d unreached, %d pushed)" % (pops, time.time() - tc0, h0, first_goal, len(pq),
                                                                       *why0))
    if found < 0:
        return None, "no centreline (%d steps%s%s%s%s)" % (pops, ", budget" if pops > max_pop else "",
                                                            ", the ends not joined" if not pops else "",
                                                          ", met the search box" if edge[0] else "",
                                                          ", deadline" if late else "")
    chain = []
    s = found
    while s >= 0:
        chain.append(s)
        s = par[s]
    chain.reverse()
    L0, k0 = start_of[chain[0]]
    path = [(L0, k0)]
    for s in chain:
        L, k, d = unsid(s)
        Lp, kp = path[-1]
        if L != Lp:
            for _ in range(VIA_PRE):
                kp += dk[d]
                path.append((Lp, kp))
            path.append((L, kp))
        while kp != k:
            kp += dk[d]
            path.append((L, kp))
            if len(path) > 200000:
                return None, "path reconstruction ran away"
    return path, total


# ---- laying -----------------------------------------------------------------------------------------------------
def _unit(a, b):
    L = math.hypot(b[0] - a[0], b[1] - a[1])
    return ((b[0] - a[0]) / L, (b[1] - a[1]) / L)


def _geometry(R, path, lam):
    """From the centreline's cells: {side: [(layer, [points])]} and the vias [((x, y) of the +side, (x, y) of the
    -side, the run's unit direction)].  +side is the leg on the centreline's left (n = (-uy, ux))."""
    g = R.g
    runs = []
    for (L, k) in path:
        if runs and runs[-1][0] == L:
            runs[-1][1].append(k)
        else:
            runs.append((L, [k]))
    legs = {+1: [], -1: []}
    vias = []
    for r, (L, cells) in enumerate(runs):
        pts = _simplify([g.pos(k) for k in cells])
        for sgn in (+1, -1):
            o = _offset(pts, sgn * offl(L))
            if r > 0:
                vx, vy = vias[r - 1][0 if sgn > 0 else 1]
                u = _unit(pts[0], pts[1])
                dlt = math.hypot(vx - pts[0][0], vy - pts[0][1]) - offl(L)
                o[0] = (o[0][0] + u[0] * dlt, o[0][1] + u[1] * dlt)
                o.insert(0, (vx, vy))
            if r < len(runs) - 1:
                if sgn > 0:
                    u = _unit(pts[-2], pts[-1])
                    n = (-u[1], u[0])
                    m = VIA_AX if abs(u[0]) < 1e-6 or abs(u[1]) < 1e-6 else VIA_DG
                    c = pts[-1]
                    if m == VIA_AX:
                        va = (c[0] + n[0] * m * RR.PITCH, c[1] + n[1] * m * RR.PITCH)
                        vb = (c[0] - n[0] * m * RR.PITCH, c[1] - n[1] * m * RR.PITCH)
                    else:
                        sx, sy = (1 if n[0] > 0 else -1), (1 if n[1] > 0 else -1)
                        va = (c[0] + sx * m * RR.PITCH, c[1] + sy * m * RR.PITCH)
                        vb = (c[0] - sx * m * RR.PITCH, c[1] - sy * m * RR.PITCH)
                    vias.append((va, vb, u))
                vx, vy = vias[r][0 if sgn > 0 else 1]
                u = _unit(pts[-2], pts[-1])
                dlt = math.hypot(vx - pts[-1][0], vy - pts[-1][1]) - offl(L)
                o[-1] = (o[-1][0] - u[0] * dlt, o[-1][1] - u[1] * dlt)
                o.append((vx, vy))
            legs[sgn].append((L, o))
    return legs, vias


def _self_conflict(R, path, lam):
    """The laid pair's legs and vias against each other (the pod's Pod fix agent 4: a centreline that comes back over
    itself on another layer laid fin19's TX1 via pairs 0.1 mm apart, P's via on N's).  Returns why, or None when the
    two legs keep their gap and every via its pitch."""
    legs, vias = _geometry(R, path, lam)
    pts = [(p, s) for v in vias for p, s in zip(v[:2], (+1, -1))]
    for i in range(len(pts)):
        for j in range(i + 1, len(pts)):
            (a, sa), (b, sb) = pts[i], pts[j]
            if math.hypot(a[0] - b[0], a[1] - b[1]) < 0.55:
                return "vias %.2f mm apart at (%.2f, %.2f)" % (math.hypot(a[0] - b[0], a[1] - b[1]), a[0], a[1])
    segs = {sd: [(L, a, b) for L, ps in legs[sd] for a, b in zip(ps, ps[1:])] for sd in (+1, -1)}
    for (L1, a1, b1) in segs[+1]:
        for (L2, a2, b2) in segs[-1]:
            if L1 == L2 and _seg_dist(a1, b1, a2, b2) < wl(L1) + 0.13:
                return "legs %.2f mm apart on layer %d at (%.2f, %.2f)" % (_seg_dist(a1, b1, a2, b2), L1, a1[0], a1[1])
    for (p, sd) in pts:
        for (L, a, b) in segs[-sd]:
            if _seg_dist(p, p, a, b) < 0.225 + wl(L) / 2 + 0.13:
                return "a via %.2f mm from the other leg at (%.2f, %.2f)" % (_seg_dist(p, p, a, b), p[0], p[1])
    return None


def _via_size(R, net):
    import routing as RT
    return RT.SMALL_VIA if R.via_kind.get(net) == "svia" else RT.VIA


def _lay_leg(R, net, runs, vias_of_net):
    n0 = len(R.items)
    for L, pts in runs:
        R.polyline(net, L, pts, wl(L))
    for (x, y) in vias_of_net:
        R.via(net, x, y, size=_via_size(R, net))
    for it in R.items[n0:]:
        it.routed = True
    return list(range(n0, len(R.items)))


def _seg_dist(p, q, a, b):
    """distance between segments pq and ab"""
    def pt(c, u, v):
        dx, dy = v[0] - u[0], v[1] - u[1]
        L2 = dx * dx + dy * dy
        t = 0.0 if L2 < 1e-12 else max(0.0, min(1.0, ((c[0] - u[0]) * dx + (c[1] - u[1]) * dy) / L2))
        return math.hypot(c[0] - u[0] - t * dx, c[1] - u[1] - t * dy)
    d1, d2 = _cross((q[0] - p[0], q[1] - p[1]), (a[0] - p[0], a[1] - p[1])), \
        _cross((q[0] - p[0], q[1] - p[1]), (b[0] - p[0], b[1] - p[1]))
    d3, d4 = _cross((b[0] - a[0], b[1] - a[1]), (p[0] - a[0], p[1] - a[1])), \
        _cross((b[0] - a[0], b[1] - a[1]), (q[0] - a[0], q[1] - a[1]))
    if d1 * d2 < 0 and d3 * d4 < 0:
        return 0.0
    return min(pt(p, a, b), pt(q, a, b), pt(a, p, q), pt(b, p, q))


FAN_IN2_SHORT = [0]            # fan-outs laid on their try without the In2 rule (route_coupled_once reports them)


def _fanout(R, net, piece, end_pt, L, partner_segs, margin=1.5, layers=None, in2_nets=None):
    """Join the piece (its item ids) to the leg's end at end_pt on layer L: a short single-leg route at the legs'
    width (else 0.15 mm) to a free cell within 0.25 mm of the end, then a straight piece onto the end itself, kept a
    gap from the partner's leg (partner_segs: its segments on L near this end).  True if laid.
    in2_nets (the gates helper, 2026-12-01; 8 layers): the pair's nets when it keeps the In2 rule: the fan-out keeps
    it too on In2 (in2_keep for a single leg), and only if no way is found is it laid without (FAN_IN2_SHORT counts);
    on la10_k2 the centreline kept the rule and a fan-out ran 0.39 mm from C507's via."""
    g = R.g
    for w in (wl(L), 0.15):
        cls = R.cls_for(net, w)
        R.lift(net)
        guard = R.own_via_guard(net)
        try:
            starts = R.fit_cells(piece, layers or [L], cls)
            if FAN_STRICT[0] and layers:
                on = set(L_ for L_, _ in starts)
                if L in on:                        # the piece stands on the centre's layer: no via
                    starts = set(q_ for q_ in starts if q_[0] == L)
                    layers = [L]
                else:
                    layers = sorted(on | {L})
            gl, kl, zl, me = g.g[(L, cls)], g.keep[L], g.zone[L], R.nid(net)
            goals = set()
            for k in g._disc(end_pt[0], end_pt[1], 0.25):
                if gl[k] or kl[k] or (zl[k] and zl[k] != me):
                    continue
                q = g.pos(k)
                if all(_seg_dist(q, end_pt, a, b) >= wl(L) / 2 + w / 2 + GAP - 1e-4 for a, b in partner_segs):
                    goals.add((L, k))
            path = None
            if starts and goals:
                pts = [g.pos(k) for _, k in list(starts) + list(goals)]
                bbox = g.box(min(p[0] for p in pts) - margin, min(p[1] for p in pts) - margin,
                             max(p[0] for p in pts) + margin, max(p[1] for p in pts) + margin)
                for strict in ((True, False) if (in2_nets and ST.L8 and 1 in (layers or [L])) else (False,)):
                    saved = []
                    if strict:
                        m_ = in2_keep(R, set(in2_nets), bbox, reach_extra=-offl(1))
                        k1 = g.keep[1]
                        for j in range(bbox[1], bbox[3] + 1):
                            r0 = j * g.nx
                            for k in range(r0 + bbox[0], r0 + bbox[2] + 1):
                                if m_[k] and not k1[k]:
                                    k1[k] = 1
                                    saved.append(k)
                    try:
                        path = g.route(starts, goals, cls, layers=layers or [L],
                                       allow_via=bool(layers and len(layers) > 1), max_pop=120000, bbox=bbox, own=me,
                                       via_cls=R.via_kind.get(net, "via"))
                    finally:
                        for k in saved:
                            g.keep[1][k] = 0
                    if path:
                        if in2_nets and ST.L8 and not strict and any(L_ == 1 for L_, _ in path):
                            FAN_IN2_SHORT[0] += 1
                        break
        finally:
            R.restore_novia(guard)
            R.drop(net)
        if path:
            n0 = len(R.items)
            R.lay(net, path, w)
            q = g.pos(path[-1][1])
            if math.hypot(q[0] - end_pt[0], q[1] - end_pt[1]) > 1e-6:
                R.track(net, L, q, end_pt, w)
            for it in R.items[n0:]:
                it.routed = True
            return True
    return False


def _join(R, net, ga, gb, layers, margin=2.0):
    """Join two pieces of a net (item ids) by a short route at the legs' width, else 0.15 mm, its own zones applied
    (own_via_guard; routing.route_between does not).  True if laid."""
    g = R.g
    for w in (W, 0.15):
        cls = R.cls_for(net, w)
        R.lift(net)
        guard = R.own_via_guard(net)
        try:
            starts = R.fit_cells(ga, layers, cls)
            goals = R.fit_cells(gb, layers, cls)
            path = None
            if starts and goals:
                pts = [g.pos(k) for _, k in list(starts) + list(goals)]
                bbox = g.box(min(p[0] for p in pts) - margin, min(p[1] for p in pts) - margin,
                             max(p[0] for p in pts) + margin, max(p[1] for p in pts) + margin)
                path = g.route(starts, goals, cls, layers=list(layers), allow_via=len(layers) > 1, max_pop=150000,
                               bbox=bbox, own=R.nid(net), via_cls=R.via_kind.get(net, "via"))
        finally:
            R.restore_novia(guard)
            R.drop(net)
        if path:
            n0 = len(R.items)
            R.lay(net, path, w)
            for it in R.items[n0:]:
                it.routed = True
            return True
    return False


def _prejoin(R, P, N, E, layers):
    """A leg's other pieces at an end (a bias or termination resistor, a pad on the far side) joined to its anchor's
    piece before the pair is laid, where they would be walled in by its fan-outs after (G0_MUX's R717, Q2's B-side
    pads).  Returns how many were joined."""
    n = 0
    for e in E:
        want = sum(len(e[x][3]) for x in (P, N))
        if not want:
            continue
        best = None
        for order in ((P, N), (N, P)):         # (G0_MUX: P's join to R717 walled N's U711.3 in: N first then)
            n0, got = len(R.items), 0
            for net in order:
                main = list(e[net][2])
                for other in e[net][3]:
                    if _join(R, net, main, other, tuple(sorted(set(layers) | {0, 2}))) or \
                            _join(R, net, main, other, (0, 1, 2, 3)):
                        got += 1
            if got == want or order == (N, P) and (best is None or got >= best):
                n += got
                break
            best = got if best is None else max(best, got)
            for i in range(n0, len(R.items)):
                if R.items[i].what != "dead":
                    R._kill(i)
    return n


def _length(R, net, ids):
    o = i = v = 0.0
    for t in ids:
        it = R.items[t]
        if it.what == "dead" or not it.seg:
            continue
        if it.seg[0] == "via":
            v += 1
            continue
        L, a, b, w = it.seg
        d = math.hypot(b[0] - a[0], b[1] - a[1])
        if L in (0, 2):
            o += d
        else:
            i += d
    return o, i, v


def _hard_grids(R, P, N, layers, rip_ok, vcls="via"):
    """The pair and via classes' grids without the router copper of the nets rip_ok allows to be ripped up, and those
    items (route_coupled's soft walls)."""
    g = R.g
    hp = {L: array("H", g.g[(L, "pair")]) for L in layers}
    hv = [array("H", g.g[(L, vcls)]) for L in range(RR.NL)]
    owners = []
    for net, ids in R.by_net.items():
        if net in (P, N) or not rip_ok(net):
            continue
        for i in ids:
            it = R.items[i]
            if not it.routed or it.what == "dead" or not it.stamp:
                continue
            owners.append(i)
            for (L, c), cells in it.stamp.items():
                a = hp.get(L) if c == "pair" else hv[L] if c == vcls else None
                if a is None:
                    continue
                for k in cells:
                    if a[k]:
                        a[k] -= 1
    return {"pair": hp, "via": hv}, owners


def _crossed(R, path, vias, hard, owners, vcls="via"):
    """The nets whose router copper the laid pair would cross."""
    g = R.g
    cells = {(L, k) for (L, k) in path if g.g[(L, "pair")][k] > hard["pair"][L][k]}
    vk = set()
    for va, vb, _u in vias:
        for (x, y) in (va, vb):
            k = g.k(x, y)
            if any(g.g[(L, vcls)][k] > hard["via"][L][k] for L in range(RR.NL)):
                vk.add(k)
    nets = set()
    for i in owners:
        it = R.items[i]
        if it.net in nets:
            continue
        for (L, c), ks in it.stamp.items():
            if (c == "pair" and cells and any((L, k) in cells for k in ks)) or (c == vcls and vk and
                                                                               any(k in vk for k in ks)):
                nets.add(it.net)
                break
    return nets


def _end_map(R, e, kd, half=25):
    """(debug, DRONECHIRP_COUPLED_MAP=1) an end's cells round its midpoint, a row a line, layer by layer: # the pair
    class blocked, k a keep-out (grown), z a pour, B both legs' fields, P / N one leg's, . nothing."""
    g = R.g
    ci, cj = g.cell(*e["m"])
    for L in e["Ls"]:
        print("      map L%d round (%.2f, %.2f), x from %.1f, y from %.1f:" % (L, e["m"][0], e["m"][1],
                                                                       g.pos(cj * g.nx + ci - half)[0],
                                                                       g.pos((cj - half) * g.nx + ci)[1]))
        for j in range(cj - half, cj + half + 1):
            row = []
            for i in range(ci - half, ci + half + 1):
                k = j * g.nx + i
                p, n = (L, k) in e["fP"], (L, k) in e["fN"]
                blk_ = g.g[(L, "pair")][k] or kd[L][k] or g.zone[L][k]
                row.append(("b" if blk_ else "B") if p and n else "P" if p else "N" if n else "z" if g.zone[L][k] else
                           "k" if kd[L][k] else "#" if g.g[(L, "pair")][k] else ".")
            print("      " + "".join(row))


def route_coupled(R, P, N, layers=(0, 2), layer_cost=None, max_pop=1200000, margins=(8.0, 20.0), rip_ok=None,
                  tries=None, w=0.20, gap=0.151, in2=False, seconds=None, w_layers=None, corridor=None):
    """route_coupled_once, and again with the centre kept 1 mm further from an end whose fan-outs could not be laid
    (up to `tries` times).  w, gap: the legs (geometry()); in2: the In2 rule on layer 1 (in2_keep), and a try without
    it if no centreline keeps it; seconds: the pair's time budget; w_layers: {layer: leg width} (geometry).  The nets
    ripped up on the way are all listed."""
    geometry(w, gap, w_layers)
    if os.environ.get("DRONECHIRP_COUPLED_OLD") == "1":      # (debug, the pair server: the old pass on this pair)
        import routes as RS
        kw = dict(layers=layers, layer_cost=layer_cost, max_pop=RS.PAIR_POP)
        widths = RS.PAIR_W_IN2 if abs(w - 0.22) < 1e-6 else RS.PAIR_W
        out = []
        for a, b in ((P, N), (N, P)):
            R.rip(P)
            R.rip(N)
            n0 = len(R.failed)
            RS.route_power(R, a, widths, **kw)
            RS.route_power(R, b, widths, hug_of=a, **kw)
            out.append("%s first: %d+%d pieces left, %s" % (a.split("/")[-1], R.unrouted(a), R.unrouted(b),
                                                            "; ".join(f[1][:100] for f in R.failed[n0:][:3])))
        R.rip(P)
        R.rip(N)
        return dict(ok=False, why="old pass: " + " | ".join(out))
    DEADLINE[0] = time.time() + seconds if seconds else None
    exclude, ripped = [], []
    res = None
    t = 0
    try:
        for t in range(tries or TRIES):
            res = route_coupled_once(R, P, N, layers, layer_cost, max_pop, margins, rip_ok, exclude, in2=in2,
                                     corridor=corridor)
            ripped += [n for n in res.get("ripped", []) if n not in ripped]
            if res["ok"] or res.get("fail_end") is None or _late():
                break
            exclude.append((res["fail_end"], res["fail_pt"], 1.0 + 0.5 * t))
            if t >= 2:
                exclude.append((res["fail_end"], res["fail_pt"], 2.0 + 0.5 * t))
            _log("%s: fan-outs failed at end %s; again with the centre 1 mm off (%.2f, %.2f)" % (
                P.split("/")[-1], "AB"[res["fail_end"]], res["fail_pt"][0], res["fail_pt"][1]))
    finally:
        DEADLINE[0] = None
    res["ripped"] = ripped
    res["tries"] = t + 1
    return res


def route_coupled_once(R, P, N, layers=(0, 2), layer_cost=None, max_pop=1200000, margins=(8.0, 20.0),
                       rip_ok=None, exclude=(), in2=False, corridor=None):
    """Lay the pair P / N coupled (see the module's notes).  Returns a dict: ok, why, and on success the centreline's
    length, the legs' fan-outs, the vias (vias_xy: [(P's, N's, the run's direction)]) and the polarity.  On failure
    nothing of it is left on the board.  rip_ok(net): that net's router copper is a soft wall; the nets the pair
    crosses are ripped up before it is laid and listed in "ripped" (the caller routes them again)."""
    t0 = time.time()
    g = R.g
    E, why = ends(R, P, N)
    if E is None:
        return dict(ok=False, why=why)
    if any(e[n][3] for e in E for n in (P, N)) and _prejoin(R, P, N, E, layers):
        E, why = ends(R, P, N)
        if E is None:
            R.rip(P)
            R.rip(N)
            return dict(ok=False, why="after the ends' own joins: " + why)
    for e in E:
        _log("end: %s" % "; ".join("%s anchor (%.2f, %.2f) on %s, %d items, %d other pieces %s" % (
            n.split("/")[-1], e[n][0][0], e[n][0][1], e[n][1], len(e[n][2]), len(e[n][3]),
            " ".join("(%s at %.2f, %.2f)" % (R.items[o[0]].what, *_points(R, o)[0][:2]) for o in e[n][3]
                     if _points(R, o))) for n in (P, N)))
    if os.environ.get("DRONECHIRP_COUPLED_PROBE"):          # (debug: what is at these cells: "x,y,L;...")
        rev = {v: k for k, v in R.net_no.items()}
        for spec_ in os.environ["DRONECHIRP_COUPLED_PROBE"].split(";"):
            x, y, L = spec_.split(",")
            x, y, L = float(x), float(y), int(L)
            k = g.k(x, y)
            who = sorted({"%s:%s%s" % (R.items[i].net.split("/")[-1], R.items[i].what, "*" if R.items[i].routed else "")
                          for i in range(len(R.items)) if R.items[i].stamp and
                          k in set(R.items[i].stamp.get((L, "pair"), ()))})
            print("      probe (%.2f, %.2f) L%d: pair grid %d, keep %d, novia %d, pour %s; %s" % (
                x, y, L, g.g[(L, "pair")][k], g.keep[L][k], g.novia[k], rev.get(g.zone[L][k], "-"),
                " ".join(who[:12])), flush=True)
    vcls = R.via_kind.get(P, "via")
    hard = owners = None
    if rip_ok is not None:
        hard, owners = _hard_grids(R, P, N, layers, rip_ok, vcls)
        _log("soft walls: %d router items may be ripped up" % len(owners))
    # the vias' bans: the grid's, each net's own vias, its via_ban_of hook (routes.fast_via_cells) and zones
    nv = bytearray(g.novia)
    for net in (P, N):
        saved = R.own_via_guard(net)
        for e in saved:
            if len(e) == 2:
                nv[e[0]] = 1
            elif e[0] is g.novia:
                nv[e[1]] = 1
        R.restore_novia(saved)
    best = None
    tried = []
    twisted = False
    kd_box = kd = x2 = None
    for grow in END_GROW:
        if _late():
            tried.append("deadline")
            break
        ep = []
        for e in E:
            (aP, LP, idsP, _), (aN, LN, idsN, _) = e[P], e[N]
            Ls = list(layers)
            m = ((aP[0] + aN[0]) / 2, (aP[1] + aN[1]) / 2)
            s = (aP[0] - aN[0], aP[1] - aN[1])
            rad = max(1.8, math.hypot(*s) / 2 + 1.6) + grow
            fP = _field(R, P, idsP, Ls, rad + 0.6, m)
            fN = _field(R, N, idsN, Ls, rad + 0.6, m)
            ep.append(dict(m=m, s=s, rad=rad, Ls=Ls, fP=fP, fN=fN, name=P.split("/")[-1]))
        # the keep-outs for the largest box this grow may search (computed once per box)
        xs_ = [e["m"][0] for e in ep]
        ys_ = [e["m"][1] for e in ep]
        rr = max(e["rad"] for e in ep)
        big = g.box(min(xs_) - rr - max(margins), min(ys_) - rr - max(margins),
                    max(xs_) + rr + max(margins), max(ys_) + rr + max(margins))
        if kd_box is None or not (kd_box[0] <= big[0] and kd_box[1] <= big[1] and kd_box[2] >= big[2]
                                  and kd_box[3] >= big[3]):
            kd = centre_keep(R, (P, N), big)
            if os.environ.get("DRONECHIRP_COUPLED_NOKD"):      # (debug: which keep-outs close the way)
                mode_ = os.environ["DRONECHIRP_COUPLED_NOKD"]
                kd = {L: (bytearray(g.n) if mode_ == "all" else
                          _dilate(g, _box_cells(g, g.keep[L], big), KEEP_GROW) if mode_ == "zones" else
                          bytearray(g.keep[L])) for L in range(RR.NL)}
            x2 = {1: in2_keep(R, (P, N), big)} if in2 and 1 in layers else None
            kd_box = big
            if corridor:                                       # (a planned lane: the centre stays inside it)
                kd = corridor_keep(g, kd, corridor, [e["m"] for e in ep], [e["rad"] for e in ep], layers)
        for e in ep:
            cells = set()
            ex = [(pt, r_) for (ei, pt, r_) in exclude if ei == ep.index(e)]
            for (L, k), dp in e["fP"].items():
                if (L, k) not in e["fN"] or g.g[(L, PAIR_CLS)][k] or kd[L][k] or (g.zone[L][k]):
                    continue
                x, y = g.pos(k)
                if math.hypot(x - e["m"][0], y - e["m"][1]) <= e["rad"] and \
                        not any(math.hypot(x - pt[0], y - pt[1]) < r_ for pt, r_ in ex):
                    cells.add((L, k))
            e["cells"] = cells
            _log("%s end (%.2f, %.2f) on %s, radius %.1f: %d centre cells (P field %d, N field %d)" % (
                P.split("/")[-1], e["m"][0], e["m"][1], e["Ls"], e["rad"], len(cells), len(e["fP"]), len(e["fN"])))
            if DEBUG and not cells and grow == 0.0 and os.environ.get("DRONECHIRP_COUPLED_MAP"):
                _end_map(R, e, kd)
        if not ep[0]["cells"] or not ep[1]["cells"]:
            tried.append("ends grown %.1f mm: no room for the pair's centre at end %s" % (
                grow, "A" if not ep[0]["cells"] else "B"))
            continue
        xs = [g.pos(k)[0] for e in ep for (_, k) in e["cells"]]
        ys = [g.pos(k)[1] for e in ep for (_, k) in e["cells"]]
        ab = (ep[1]["m"][0] - ep[0]["m"][0], ep[1]["m"][1] - ep[0]["m"][1])
        la, lb = _side(ab, ep[0]["s"]), _side(ab, ep[1]["s"])
        lams = (la, -la) if la and la == lb else (lb, -lb) if lb and not la else (+1, -1)
        twisted = bool(la and lb and la != lb)
        for mg in margins:
            b0 = g.box(min(xs) - mg, min(ys) - mg, max(xs) + mg, max(ys) + mg)
            bbox = (max(1, b0[0]), max(1, b0[1]), min(g.nx - 2, b0[2]), min(g.ny - 2, b0[3]))
            n0 = len(tried)
            for strict in ((True, False) if x2 else (False,)):
                for need_rv in (True, False):
                    for t, lam in enumerate(lams):
                        if (t and best and not twisted) or _late():
                            break
                        path, tot = _centreline(R, ep[0], ep[1], layers, layer_cost, kd, nv, lam, bbox, max_pop,
                                                need_rv=need_rv, hard=hard, vcls=vcls, extra=x2 if strict else None,
                                                extra_soft=x2 if (x2 and not strict and ST.L8) else None)
                        sc = _self_conflict(R, path, lam) if path else None
                        if sc:
                            path, tot = None, "the legs meet themselves: " + sc
                        tried.append("ends +%.1f, margin %.0f, polarity %+d%s%s: %s" % (
                            grow, mg, lam, "" if need_rv else " (no ground-via room)",
                            " (In2 rule)" if strict else "", "%.1f" % tot if path else tot))
                        if path and (best is None or tot < best[1]):
                            best = (path, tot, lam, need_rv, strict)
                    if best:
                        break
                if best:
                    break
            if best or not any("met the search box" in t for t in tried[n0:]):
                break
        if best or any("budget" in t or "deadline" in t for t in tried):
            break
    _log("%s: %s (%.1f s)" % (P.split("/")[-1], "; ".join(tried), time.time() - t0))
    if best is None:
        return dict(ok=False, why="no centreline: " + "; ".join(tried))
    path, tot, lam, had_rv, strict = best
    FAN_IN2_SHORT[0] = 0
    # (the gates helper) how much of the In2 centreline lies inside the rule's keep (0 with the rule kept): the log's
    # "(In2 rule)" or "(In2 rule short over n mm)"
    in2_short = 0.0
    if x2 and not strict:
        in2_short = RR.PITCH * sum(1 for (L_, k_) in path if L_ == 1 and x2[1][k_])
    legs, vias = _geometry(R, path, lam)
    ripped = []
    if hard:
        ripped = sorted(_crossed(R, path, vias, hard, owners, vcls))
        for net in ripped:
            R.rip(net)
    sideP = +1 if lam > 0 else -1
    vP = [v[0 if sideP > 0 else 1] for v in vias]
    vN = [v[1 if sideP > 0 else 0] for v in vias]
    _lay_leg(R, P, legs[sideP], vP)
    _lay_leg(R, N, legs[-sideP], vN)
    ok = True
    fan = []
    legs_of = {P: (legs[sideP], legs[-sideP]), N: (legs[-sideP], legs[sideP])}
    failed_end = None
    fan_len = [0.0]
    for e, (iA, which) in zip(E, ((0, "first"), (-1, "last"))):
        for order in ((P, N), (N, P)):
            laid, notes, ok = [], [], True
            for net in order:
                runs, other = legs_of[net]
                L, pts = runs[iA]
                pt = pts[iA]
                ops = other[iA][1]
                psegs = [(u, v) for u, v in zip(ops, ops[1:])
                         if min(math.hypot(u[0] - pt[0], u[1] - pt[1]), math.hypot(v[0] - pt[0], v[1] - pt[1])) < 3.0
                         or _seg_dist(pt, pt, u, v) < 1.0]
                n0 = len(R.items)
                if not _fanout(R, net, e[net][2], pt, L, psegs, layers=list(layers),
                               in2_nets=(P, N) if (in2 and strict) else None):
                    ok = False
                    notes.append("%s %s end: FAILED" % (net.split("/")[-1], which))
                    break
                laid += list(range(n0, len(R.items)))
                o, i, v = _length(R, net, range(n0, len(R.items)))
                notes.append("%s %.2f" % (net.split("/")[-1], o + i))
                fan_len[0] += o + i
            if ok:
                break
            for i in laid:
                if R.items[i].what != "dead":
                    R._kill(i)
        fan += notes
        if not ok:
            failed_end = which
            break
    if not ok:
        R.rip(P)
        R.rip(N)
        fe = 0 if failed_end == "first" else 1
        return dict(ok=False, why="fan-out: " + ", ".join(fan), total=tot, ripped=ripped, fail_end=fe,
                    fail_pt=g.pos(path[0][1] if fe == 0 else path[-1][1]))
    centre_len = sum(math.hypot(b[0] - a[0], b[1] - a[1]) for L, pts in legs[+1] for a, b in zip(pts, pts[1:]))
    if fan_len[0] > max(FAN_MAX, centre_len):
        # (the pod's fin8 LOOP1: a 1.8 mm "pair" between 7-15 mm fan-outs is two legs, not a pair)
        R.rip(P)
        R.rip(N)
        return dict(ok=False, why="fan-outs %.1f mm against a coupled run of %.1f mm" % (fan_len[0], centre_len),
                    total=tot, ripped=ripped)
    # (this board: a leg's third pad, a bias or termination resistor beside an end, G0_MUX's R717: at the legs' width
    # and then 0.15 mm, on the pair's layers and then on F/B too)
    for net in (P, N):
        for w_, ls_ in ((W, tuple(layers)), (0.15, tuple(layers)), (0.15, tuple(sorted(set(layers) | {0, 2}))),
                        (0.15, (0, 1, 2, 3))):
            if not R.unrouted(net):
                break
            n0 = len(R.failed)
            R.route_net(net, w_, layers=ls_, layer_cost=layer_cost, max_pop=400000)
            R.failed = R.failed[:n0]
    left = R.unrouted(P) + R.unrouted(N)
    lp, ln = _length(R, P, R.by_net.get(P, [])), _length(R, N, R.by_net.get(N, []))
    return dict(ok=not left, why="" if not left else "%d pieces left" % left, total=tot, polarity=lam, twisted=twisted,
                ripped=ripped, vias=len(vias), vias_xy=[(v[0 if sideP > 0 else 1], v[1 if sideP > 0 else 0], v[2])
                                                        for v in vias],
                rv_room=had_rv, in2_rule=strict, in2_short=in2_short, in2_asked=bool(x2), fan_in2_short=FAN_IN2_SHORT[0],
                centre=centre_len,
                legs=(lp, ln), fan=fan, secs=time.time() - t0)
