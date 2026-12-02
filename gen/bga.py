#!/usr/bin/env python3
"""The FPGA's BGA escape, by construction (ECP5-2ADC-2DAC's pcb/escape.py, grown for the caBGA381 and its 6 layers).

    python3 gen/bga.py            plan it on the anchored FPGA and print what it planned (counts per layer and side,
                                  anything that found no way out, the decoupling sites under the package)

plan(P) returns the planned copper for every connected ball of U1001, in gen/revb_plan.py's format:
    ("track", net, layer, [(x, y), ...], width)        layer 0 F.Cu, 1 In2.Cu, 2 B.Cu, 3 In3.Cu
    ("via", net, (x, y))                               0.3 mm on a 0.15 mm hole, in the ball's pad (filled and capped)
keepouts(P) the boxes (x0, y0, x1, y1, sides) the placer keeps other parts' courtyards out of; cap_sites(P) where the
decoupling capacitors can stand on the bottom spanning a supply ball's via and a ground ball's via; exits(P) where each
escape ends (the router's terminal for the net); islands(P) the supply islands the board writer pours under the core.

Via-in-pad, not dog-bones (the choice, and why):
  * JLCPCB fills and caps vias in pads (POFV) at no extra charge on 6-layer and up, so the cost argument for dog-bones
    is gone; ECP5-2ADC-2DAC was built that way (0.3/0.15 under the BGA) and worked.
  * At 0.8 mm pitch a dog-bone via (0.3 mm) in the middle of four balls leaves 0.22 mm to each ball and blocks the
    diagonal; its stub and via take the F.Cu channel between the outer rows, so the outer two rings could not all leave
    on F.Cu.  In the pad, a via takes no routing room: every channel between two balls (0.5 mm between two via pads,
    0.4 mm between two ball pads) carries one 0.1 mm track with 0.15-0.2 mm to spare on every layer.
  * The bottom under the package is then free for the decoupling: a 0402 spans a supply ball's via and a ground ball's
    via 0.8 mm away, the loop is the two vias and nothing else (TN-02038 3.5: as close to the ball as possible).
  * The SerDes balls (rows W and Y) need no via at all: every pair leaves on F.Cu, the TX pairs of row W through the
    gaps Lattice left in row Y (Y4, Y9/Y10, Y13), so the 5 Gb/s lines keep In1's solid ground under them from the ball
    to the receiver.

Layers: a ball whose straight path to the package edge crosses no ball leaves straight out on F.Cu; any other signal
ball leaves along the midline between two rows (or columns), one track per midline per layer, on the first layer that
is free in the preference F.Cu, In2, In3, B.Cu (outer balls first, so the outer rings take F.Cu); a ball on an inner
layer gets a via in its pad.  The exit side is the nearest package edge counting only populated balls in the way, ties
and near-ties to the side the ball's bank faces (0/1 north to the SDRAM, 2/3 east to the PHY and the power status, 6/7/8
west to the delay chip, the microSD and the flash; the SerDes south).  Every ball with a supply or ground net gets a via
in its pad; GND reaches In1 and In4, the supplies the islands of islands() on In2/In3.

Balls listed in EMMC_SPARE (none now that the eMMC is on the schematic) get their exits planned and reserved (no
copper laid), so no other escape takes their midlines.

The eMMC (U1505, 153-ball at 0.5 mm): emmc_plan(P) in the same format.  Every used ball has a via in its pad (0.3/0.15:
nothing else fits at 0.5 mm); each signal leaves along the ball grid's own lines through the unconnected balls' sites
(no copper there off F.Cu), on F.Cu only where no land is in the way, to 0.5 mm past the body, on a side facing the
FPGA.  emmc_keepouts(), emmc_cap_sites(), emmc_exits() as for the FPGA.

What the router must do next (gen/routes, the board agent): lay plan() and emmc_plan() as fixed copper before anything
else (as revb_copper is laid), take exits() and emmc_exits() as the nets' terminals on their layers, pour islands()
(+1V2 on In3, VCCIO's +3V3 on In2, each out through the east face's quiet rows K-N toward the core buck), connect each
decoupling capacitor's pads to the vias they sit on (they already do: pad on via), give the ring capacitors round the
package one via per pad, and route the SerDes pairs on from their exits at 9.5 mm south as DIFF pairs on F.Cu.
pinswap_gain() measures what ECP5-2ADC-2DAC's pin swapper would gain (nothing is swapped: the gateware is built on
build/fpga_pins.json).
"""
import math, os, re, sys

ROWS = "ABCDEFGHJKLMNPRTUVWY"
PITCH = 0.8
NGRID = 20
MID = (NGRID - 1) / 2.0         # 9.5: the package centre in ball units
EXIT = 9.5                      # an escape ends this far from the package centre (1 mm past the 17 mm body)
W = 0.1                         # escape track (JLCPCB 0.09; the BGA rule in gen/project.py)
CLR = 0.1                       # copper to copper inside the ball field
BALL_R = 0.2                    # the 0.4 mm ball land
VIA = tuple(float(v) for v in __import__("os").environ.get("DRONECHIRP_SVIA", "0.3,0.15").split(","))   # in the pad (ECP5 layout agent 12: DRONECHIRP_SVIA="0.40,0.20" tries 8:1 vias)
F, IN2, B, IN3 = 0, 1, 2, 3
# (Layout agent 10, 2026-11-27, P31) index 3 is the second inner signal layer: In5 on 8 layers (gen/stack.py), In3 on 6
import stack as _ST
LAYER_NAME = {F: "F.Cu", IN2: "In2.Cu", B: "B.Cu", IN3: _ST.L3_NAME}
LAYER_ORDER = [F, IN2, IN3, B]
SIDE_OF_BANK = {"0": "N", "1": "N", "2": "E", "3": "E", "6": "W", "7": "W", "8": "W", "40": "W"}   # 40: JTAG
DIR = {"N": (-1, 0), "S": (1, 0), "W": (0, -1), "E": (0, 1)}
REF = "U1001"
# the SerDes pairs (P ball, N ball), all leaving south on F.Cu; DIFF_W/DIFF_GAP outside the ball field (gen/project.py's
# DIFF class), W_SD inside it
SERDES = [("W4", "W5"), ("Y5", "Y6"), ("Y7", "Y8"), ("W8", "W9"), ("Y11", "Y12"), ("W13", "W14"), ("Y14", "Y15"),
          ("Y19", "W20")]
W_SD = 0.15                     # a SerDes track between the balls
DIFF_W, DIFF_GAP = 0.20, 0.15   # the pair from 8.6 mm out (sim/rf_lines.DIFF_W, DIFF_GAP)
# bank 7's free balls kept for a soldered eMMC (coordinator, 2026-11-25): 8 data, CLK, CMD, RST and two spare
EMMC_SPARE = []                 # (the eMMC is on the schematic now: its balls are signals; none held back)
SUPPLY_PREFIX = ("+",)
# (the layout rework agent, 2026-11-26) Each midline carries one track per layer, and the old order (outer balls first,
# F.Cu, In2, In3, B.Cu first free) put an F.Cu line on nearly every midline with In2/In3 lines stacked under it: an end
# of such a stack can have no via that leaves the others their lane, so the nets bound for the bottom side or across the
# cold slot (which must change layer) were walled in at the faces (33-34 escape nets in pieces after every c3 first
# pass).  ESC_DEST: a midline's F.Cu slot goes to a net that stays on the top side nearby; a net bound for a bottom part,
# for the far side of the cold slot or more than DEST_NEAR away takes an inner layer (via in its pad, which is free),
# B.Cu first for a bottom part; and of two midlines the one carrying fewer tracks is taken, so fewer lanes are stacked.
# A ring-0 ball's straight F.Cu escape is always first: its lane (a ball row) carries no other track, so its end can
# have a via of its own (gen/routes.exit_vias).
ESC_DEST = os.environ.get("DRONECHIRP_ESC_DEST", "0") == "1"
# (the layout rework agent, 2026-11-26) ESC_SOUTH: the west half's balls whose nets cross the cold slot (the pMCU bus,
# TX_EN, RX_SEL, GNSS_EN, MON_SEL, the PPS lines, REF_MON) leave SOUTH through the ball field, on a vertical midline
# west of column 6 on In3 (then B.Cu), out of the S face, whose inner layers carry nothing (the SerDes leave on F.Cu).
# Through the W face they had to turn south across every westbound lane, and some 20 of them were walled in there in
# every trial (HANDOFF_ROUTING.md 9.2).  Planned before the other signals, so the westbound escapes keep off their runs.
ESC_SOUTH = os.environ.get("DRONECHIRP_ESC_SOUTH", "0") == "1"
SOUTH_U_MAX = -3.9              # west of column 6: routes.rail_escapes leave T6-T8, P6 and F6 eastward on In3
SOUTH_ROW_MIN = 5               # from row F down (the rows above leave west and north)
DEST_NEAR = 30.0                # mm from the ball to the nearest other pad of its net: beyond, an inner layer
ZONE_Y = 13.0                   # gen/outline.TONGUE[2]: a pad beyond it is across the cold slot


def rc(ball):
    return ROWS.index(ball[0]), int(ball[1:]) - 1


def uv(r, c):
    """A ball's place in the package frame (mm from its centre, v down the rows)."""
    return ((c - MID) * PITCH, (r - MID) * PITCH)


# ---------------------------------------------------------------------------------------------- geometry
def _pdist(p, a, b):
    ax, ay = a; bx, by = b; px, py = p
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 < 1e-12 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L2))
    return math.hypot(px - ax - t * dx, py - ay - t * dy)


def _cross(a, b, c, d):
    def orient(p, q, r):
        v = (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
        return 0 if abs(v) < 1e-12 else (1 if v > 0 else -1)
    o1, o2, o3, o4 = orient(a, b, c), orient(a, b, d), orient(c, d, a), orient(c, d, b)
    return o1 != o2 and o3 != o4 and 0 not in (o1, o2, o3, o4)


def segdist(a, b, c, d):
    if _cross(a, b, c, d):
        return 0.0
    return min(_pdist(a, c, d), _pdist(b, c, d), _pdist(c, a, b), _pdist(d, a, b))


def _segs(pts):
    return list(zip(pts, pts[1:]))


# ---------------------------------------------------------------------------------------------- the plan
class Escape:
    """The escape in the package frame; to_board() turns a point into board millimetres."""

    def __init__(self, P, ref=REF):
        self.P, self.ref = P, ref
        self.pos = P.pos[ref]
        import placement as PL
        self._place_pt = PL.place_pt
        fp = P.fp(ref)
        self.balls = {}                      # ball -> (u, v, net or "")
        for num, (x, y, w, h) in fp["pads"].items():
            net = P.pin_net.get((ref, num), "")
            if net.startswith("unconnected"):
                net = ""
            self.balls[num] = (x, y, net)
        self.grid = {rc(b): b for b in self.balls}
        import json
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.info = json.load(open(os.path.join(here, "build", "fpga_pins.json")))["balls"]
        self.vias = {}                       # ball -> net
        self.segs = {L: [] for L in LAYER_ORDER}   # layer -> [(a, b, w, net)]
        self.copper = []                     # in the package frame: ("track", net, L, pts, w) / ("via", net, (u, v))
        self.exits = {}                      # net -> (layer, u, v)
        self.how = {}                        # ball -> (side, layer, kind)
        self.reserved = {}                   # spare ball -> (side, layer, pts)
        self.fails = []

    # -- frames
    def to_board(self, p):
        return self._place_pt(p, self.pos)

    # -- clearance
    def ok(self, L, pts, w, net, extra_vias=(), own=None):
        for a, b in _segs(pts):
            for (c, d, w2, n2) in self.segs[L]:
                if n2 != net and segdist(a, b, c, d) < CLR + (w + w2) / 2 - 1e-9:
                    return False
            for ball, (u, v, bn) in self.balls.items():
                if ball == own:
                    continue
                if L == F:
                    r = BALL_R
                elif ball in self.vias or ball in extra_vias:
                    r = VIA[0] / 2
                else:
                    continue
                n2 = self.vias.get(ball, bn)
                if n2 == net and n2:
                    continue
                if _pdist((u, v), a, b) < CLR + w / 2 + r - 1e-9:
                    return False
        return True

    def lay(self, L, pts, w, net):
        for a, b in _segs(pts):
            self.segs[L].append((a, b, w, net))
        self.copper.append(("track", net, L, list(pts), w))

    def via(self, ball, net):
        if ball not in self.vias:
            self.vias[ball] = net
            u, v, _ = self.balls[ball]
            self.copper.append(("via", net, (u, v)))

    # -- candidates
    def depth(self, r, c, side):
        dr, dc = DIR[side]
        n, k = 0, 1
        while 0 <= r + k * dr < NGRID and 0 <= c + k * dc < NGRID:
            if (r + k * dr, c + k * dc) in self.grid:
                n += 1
            k += 1
        return n

    def candidates(self, ball, sides):
        """(side, layer, kind, points) in preference order."""
        r, c = rc(ball)
        u, v = uv(r, c)
        out = []
        per_side = []
        for s in sides:
            dr, dc = DIR[s]
            end = lambda a, b: (a, -EXIT if s == "N" else EXIT) if s in "NS" else (-EXIT if s == "W" else EXIT, b)
            opts = []
            if self.depth(r, c, s) == 0:
                opts.append(("straight", [(u, v), end(u, v)]))
            # the midlines either side of the ball's row/column, the one away from the package centre first
            if s in "NS":
                offs = [-0.4, 0.4] if c <= MID else [0.4, -0.4]
                for du in offs:
                    j = (u + du, v + dr * 0.4)
                    opts.append(("mid", [(u, v), j, end(j[0], j[1])]))
            else:
                offs = [-0.4, 0.4] if r <= MID else [0.4, -0.4]
                for dv in offs:
                    j = (u + dc * 0.4, v + dv)
                    opts.append(("mid", [(u, v), j, end(j[0], j[1])]))
            per_side.append((s, opts))
        for L in LAYER_ORDER:
            for s, opts in per_side:
                for kind, pts in opts:
                    out.append((s, L, kind, pts))
        return out

    def sides_for(self, ball):
        r, c = rc(ball)
        bank = self.info.get(ball, {}).get("bank", "")
        pref = SIDE_OF_BANK.get(bank, None)
        cost = {}
        for s in "NSWE":
            if s == "S":
                continue                     # the south face is the SerDes': nothing else leaves there
            cost[s] = self.depth(r, c, s) - (2.5 if s == pref else 0.0)
        best = sorted(cost, key=lambda s: cost[s])
        return [s for s in best if cost[s] <= cost[best[0]] + 1.0]

    def dest(self, ball):
        """(side of the nearest other pad of the ball's net, mm to it, far): far when a pad of the net is across the cold
        slot or the nearest is more than DEST_NEAR away.  ("F", 0, False) for a net with no other placed pad."""
        if not hasattr(self, "_dest"):
            self._dest = {}
        if ball in self._dest:
            return self._dest[ball]
        net = self.balls[ball][2]
        bx, by = self.to_board(self.balls[ball][:2])
        best, far = None, False
        for r, n in self.P.nets.get(net, []):
            if r == self.ref or r not in self.P.pos:
                continue
            x, y = self.P.pad_xy(r, n)
            if y > ZONE_Y:
                far = True
            d = math.hypot(x - bx, y - by)
            if best is None or d < best[1]:
                best = (self.P.pos[r][3], d)
        out = ("F", 0.0, False) if best is None else (best[0], best[1], far or best[1] > DEST_NEAR)
        self._dest[ball] = out
        return out

    def cross_slot(self, ball):
        net = self.balls[ball][2]
        return any(self.P.pad_xy(r, n)[1] > ZONE_Y for r, n in self.P.nets.get(net, []) if r != self.ref and r in self.P.pos)

    def south_run(self, ball, net, layers=(IN3, B)):
        """ESC_SOUTH's escape for one ball: diagonally to the corner between it and the row below, then straight down a
        column midline to the S face's exit line, on In3 or else B.Cu, its via in its pad.  True if laid."""
        r, c = rc(ball)
        u, v = uv(r, c)
        for L in layers:
            for du in (-PITCH / 2, PITCH / 2):
                um = u + du
                if um > SOUTH_U_MAX:
                    continue
                pts = [(u, v), (um, v + PITCH / 2), (um, EXIT)]
                if self.ok(L, pts, W, net, (ball,), own=ball):
                    self.via(ball, net)
                    self.lay(L, pts, W, net)
                    self.exits[net] = (L, um, EXIT)
                    self.how[ball] = ("S", L, "south")
                    ln = self.lane("S", pts)
                    self.lane_use[ln] = self.lane_use.get(ln, 0) + 1
                    return True
        return False

    def lane(self, s, pts):
        """(side, lane index): the end's place along the face in 0.4 mm lanes (odd: a ball row, even: a midline)."""
        u, v = pts[-1]
        return (s, int(round((v if s in "WE" else u) / (PITCH / 2))))

    def ordered(self, ball, cands):
        """ESC_DEST's preference among a ball's candidates (see ESC_DEST)."""
        side, dist, far = self.dest(ball)
        if side == "F" and not far:
            pref = {F: 0, IN2: 2, IN3: 3, B: 4}
        elif side == "B" and not far:
            pref = {B: 0.5, IN2: 1, IN3: 2, F: 3}
        else:
            pref = {IN2: 1, IN3: 2, B: 2.5, F: 3}
        sides = []
        for c in cands:
            if c[0] not in sides:
                sides.append(c[0])
        use = getattr(self, "lane_use", {})

        def cost(i_c):
            i, (s, L, kind, pts) = i_c
            if kind == "straight" and L == F:
                return (-1.0, i)                      # a ring-0 ball: straight out on F.Cu, its own lane
            return (pref[L] + 1.5 * sides.index(s) + 0.6 * use.get(self.lane(s, pts), 0), i)
        return [c for _, c in sorted(enumerate(cands), key=cost)]

    # -- the whole escape
    def run(self, spare=EMMC_SPARE):
        sig = []
        for ball, (u, v, net) in self.balls.items():
            if not net:
                continue
            if net == "GND" or net.startswith(SUPPLY_PREFIX):
                self.via(ball, net)
            else:
                sig.append(ball)
        # the SerDes pairs first, by hand
        sd = set()
        for p, n in SERDES:
            if p in self.balls and n in self.balls and self.balls[p][2] and self.balls[n][2]:
                self.serdes_pair(p, n)
                sd |= {p, n}
        rest = [b for b in sig if b not in sd]
        for b in sig:
            if b not in sd and rc(b)[0] >= 17 and self.info[b]["kind"] == "serdes":
                self.fails.append(b)        # a SerDes ball not in a known pair
        # then everything else, outer balls first; the eMMC's spare balls take their place in the order (reserved)
        def key(b):
            r, c = rc(b)
            return (min(self.depth(r, c, s) for s in self.sides_for(b)), b)
        spare = [b for b in spare if b in self.balls and not self.balls[b][2]]
        self.lane_use = {}
        if ESC_SOUTH:
            south = [b for b in rest if self.balls[b][2] and rc(b)[0] >= SOUTH_ROW_MIN and uv(*rc(b))[0] <= SOUTH_U_MAX + 0.4
                     and self.info.get(b, {}).get("kind") not in ("serdes", "cfg") and self.info.get(b, {}).get("bank") != "40"
                     and self.cross_slot(b)]
            # the deepest balls first: their runs pass the outer ones' rows, so they take the inner midlines
            for b in sorted(south, key=lambda b: (-rc(b)[1], rc(b)[0])):
                if self.south_run(b, self.balls[b][2]):
                    rest.remove(b)
        for ball in sorted(rest, key=key) + sorted(spare, key=key):     # the signals first, then the reserved balls
            net = self.balls[ball][2] or ("SPARE_" + ball)
            done = False
            cands = self.candidates(ball, self.sides_for(ball))
            if ESC_DEST and self.balls[ball][2]:
                cands = self.ordered(ball, cands)
            for s, L, kind, pts in cands:
                extra = (ball,) if L != F else ()
                if not self.ok(L, pts, W, net, extra, own=ball):
                    continue
                ln = self.lane(s, pts)
                self.lane_use[ln] = self.lane_use.get(ln, 0) + 1
                if self.balls[ball][2]:
                    if L != F:
                        self.via(ball, net)
                    self.lay(L, pts, W, net)
                    self.exits[net] = (L, pts[-1][0], pts[-1][1])
                else:                        # reserved: its midline is held, nothing is laid
                    for a, b in _segs(pts):
                        self.segs[L].append((a, b, W, net))
                    if L != F:
                        self.vias[ball] = net
                    self.reserved[ball] = (s, L, pts)
                self.how[ball] = (s, L, kind)
                done = True
                break
            if not done and ESC_SOUTH and self.balls[ball][2] and uv(*rc(ball))[0] <= SOUTH_U_MAX + 0.4:
                done = self.south_run(ball, net, (IN3, B, IN2, F))   # (ESC_SOUTH: a ball the south runs shut out)
            if not done:
                self.fails.append(ball)
        return self

    def serdes_pair(self, p, n):
        """One pair south on F.Cu: row Y balls straight down; a row W pair through the empty sites of row Y below it."""
        rp, cp = rc(p); rn, cn = rc(n)
        up, vp = uv(rp, cp); un, vn = uv(rn, cn)
        netp, netn = self.balls[p][2], self.balls[n][2]
        y_row = (NGRID - 1 - MID) * PITCH          # row Y, 7.6
        y_out = y_row + 0.5                         # past the last balls
        y_pair = y_row + 1.0                        # the pair at its own pitch from here
        half = (DIFF_W + DIFF_GAP) / 2
        if rp == NGRID - 2 and rn == NGRID - 2:     # both in row W
            gaps = [c for c in range(NGRID) if (NGRID - 1, c) not in self.grid and min(abs(c - cp), abs(c - cn)) <= 1]
            gu = [uv(NGRID - 1, c)[0] for c in gaps]
            if len(gaps) >= 2:                      # two empty sites (Y9/Y10): each line through its own, diagonally
                a, b = sorted(gu)[:2]
                mid = (a + b) / 2
                ptsp = [(up, vp), (a, y_row), (a, y_out), (mid - half, y_pair), (mid - half, EXIT)]
                ptsn = [(un, vn), (b, y_row), (b, y_out), (mid + half, y_pair), (mid + half, EXIT)]
            else:                                   # one empty site under P (Y4, Y13): the pair squeezes through it
                g = gu[0]
                ym = vp + 0.5
                ptsp = [(up, vp), (g - half, ym), (g - half, y_pair), (g - half, EXIT)]
                ptsn = [(un, vn), (g + half, ym), (g + half, y_pair), (g + half, EXIT)]
        else:                                       # row Y balls (and REFCLK1's W20 over the empty Y20): straight down
            mid = (up + un) / 2
            ptsp = [(up, vp), (up, y_out), (mid - half, y_pair), (mid - half, EXIT)]
            ptsn = [(un, vn), (un, y_out), (mid + half, y_pair), (mid + half, EXIT)]
            if vp < y_row - 0.1:
                ptsp = [(up, vp)] + ptsp[1:]
            if vn < y_row - 0.1:
                ptsn = [(un, vn)] + ptsn[1:]
        for net, pts in ((netp, ptsp), (netn, ptsn)):
            # inside the field the narrow width, the pair's own width from y_pair out
            k = next(i for i, q in enumerate(pts) if q[1] >= y_pair - 1e-6 or i == len(pts) - 1)
            inner, outer = pts[:k + 1], pts[k:]
            own = p if net == netp else n
            if not self.ok(F, inner, W_SD, net, own=own) or not self.ok(F, outer, DIFF_W, net, own=own):
                self.fails.append(p if net == netp else n)
            self.lay(F, inner, W_SD, net)
            self.lay(F, outer, DIFF_W, net)
            self.exits[net] = (F, pts[-1][0], pts[-1][1])
        self.how[p] = self.how[n] = ("S", F, "serdes")

    # -- outputs in board millimetres
    def board_copper(self):
        out = []
        for c in self.copper:
            if c[0] == "via":
                out.append(("via", c[1], self.to_board(c[2])))
            else:
                out.append(("track", c[1], c[2], [self.to_board(p) for p in c[3]], c[4]))
        return out

    def counts(self):
        import collections
        n = collections.Counter()
        for ball, (s, L, kind) in self.how.items():
            if ball in self.reserved:
                continue
            n[(s, LAYER_NAME[L])] += 1
        return n


_CACHE = {}


def _escape(P, ref=REF):
    key = (id(P), tuple(P.pos[ref]))
    if key not in _CACHE:
        _CACHE.clear()
        _CACHE[key] = Escape(P, ref).run()
    return _CACHE[key]


def plan(P, ref=REF):
    """The planned copper of every connected ball, board millimetres (see the module's docstring)."""
    return _escape(P, ref).board_copper()


def exits(P, ref=REF):
    """net -> (layer, x, y): where each escape ends, the router's terminal for that net."""
    E = _escape(P, ref)
    return {net: (L, ) + tuple(E.to_board((u, v))) for net, (L, u, v) in E.exits.items()}


def reserved(P, ref=REF):
    """The eMMC's spare balls: ball -> (side, layer, board points of the reserved escape)."""
    E = _escape(P, ref)
    return {b: (s, L, [E.to_board(p) for p in pts]) for b, (s, L, pts) in E.reserved.items()}


def keepouts(P, ref=REF, pad=0.15):
    """Boxes (x0, y0, x1, y1, sides) no other part's courtyard may enter: the ball field on the bottom (its vias; the
    capacitors hand-placed on them by gen/place_digital.py are exempt) and every planned track on B.Cu and its ends."""
    E = _escape(P, ref)
    half = MID * PITCH + VIA[0] / 2 + pad
    corners = [E.to_board((sx * half, sy * half)) for sx in (-1, 1) for sy in (-1, 1)]
    xs, ys = [p[0] for p in corners], [p[1] for p in corners]
    out = [(min(xs), min(ys), max(xs), max(ys), "B")]
    for c in E.copper:
        if c[0] == "track" and c[2] == B:
            for a, b in _segs(c[3]):
                a, b = E.to_board(a), E.to_board(b)
                h = c[4] / 2 + pad
                out.append((min(a[0], b[0]) - h, min(a[1], b[1]) - h, max(a[0], b[0]) + h, max(a[1], b[1]) + h, "B"))
    return out


# ---------------------------------------------------------------------------------------------- decoupling sites
def _rect_circle(cx, cy, hw, hh, px, py):
    dx = max(abs(px - cx) - hw, 0.0)
    dy = max(abs(py - cy) - hh, 0.0)
    return math.hypot(dx, dy)


def cap_sites(P, ref=REF, sizes=(("0402", 0.8), ("0603", 1.6))):
    """Every place on the bottom where a capacitor can span a supply ball's via and a ground ball's via: (rail, size,
    (u_rail, v_rail), (u_gnd, v_gnd)) in the package frame, with its pads 0.12 mm or more from every other net's via.
    gen/place_digital.py picks a set whose courtyards do not overlap."""
    E = _escape(P, ref)
    pads = {"0402": (0.47, 0.27, 0.31), "0603": (0.775, 0.45, 0.475)}   # pad centre offset, half width, half height
    viaxy = {b: (E.balls[b][0], E.balls[b][1], n) for b, n in E.vias.items()}
    out = []
    for b, (u, v, n) in viaxy.items():
        if not n.startswith(SUPPLY_PREFIX):
            continue
        for size, span in sizes:
            off, hw, hh = pads[size]
            for du, dv in ((span, 0), (-span, 0), (0, span), (0, -span)):
                g = next((g for g, (gu, gv, gn) in viaxy.items() if gn == "GND" and abs(gu - u - du) < 1e-6
                          and abs(gv - v - dv) < 1e-6), None)
                if g is None:
                    continue
                cx, cy = u + du / 2, v + dv / 2
                horiz = dv == 0
                ok = True
                for sgn, net in ((-1 if (du < 0 or dv < 0) else 1, "GND"), (1 if (du < 0 or dv < 0) else -1, n)):
                    px = cx + (sgn * off if horiz else 0.0)
                    py = cy + (0.0 if horiz else sgn * off)
                    w2, h2 = (hw, hh) if horiz else (hh, hw)
                    for ob, (ou, ov, on) in viaxy.items():
                        if on != net and _rect_circle(px, py, w2, h2, ou, ov) < 0.12 + VIA[0] / 2:
                            ok = False
                            break
                    if not ok:
                        break
                if ok:
                    out.append((n, size, (u, v), (u + du, v + dv)))
    return out


def islands(P, ref=REF):
    """The supply islands under the core (board polygons): +1V2's twenty balls (a 6 x 6 ring) on In3, VCCIO's eighteen
    +3V3 balls (the ring round it) on In2, each reaching out of the package on its own layer through the east face's
    rows K-N (bank 3 uses four balls of them) toward the regulators; the board writer pours them as zones."""
    E = _escape(P, ref)
    v0, v1, u1 = -2 * PITCH + 0.8, 2.0, EXIT + 1.0        # rows K-N's band, out to 1 mm past the escapes' ends
    def island(h):
        return [E.to_board(p) for p in ((-h, -h), (h, -h), (h, v0), (u1, v0), (u1, v1), (h, v1), (h, h), (-h, h))]
    return [("+1V2", IN3, island(2 * PITCH + 0.75)), ("+3V3", IN2, island(4 * PITCH + 0.75))]


def verify(P, ref=REF):
    """An independent check of the plan: on every layer every planned track against every other net's track, ball land
    (F.Cu) and via, at CLR.  Returns the violations (layer, what, gap)."""
    E = _escape(P, ref)
    bad = []
    tr = [(c[2], c[1], c[3], c[4]) for c in E.copper if c[0] == "track"]
    for i, (L, n, pts, w) in enumerate(tr):
        for (L2, n2, pts2, w2) in tr[i + 1:]:
            if L2 != L or n2 == n:
                continue
            g = min(segdist(a, b, c, d) for a, b in _segs(pts) for c, d in _segs(pts2)) - (w + w2) / 2
            if g < CLR - 1e-6:
                bad.append((LAYER_NAME[L], "%s / %s" % (n.split("/")[-1], n2.split("/")[-1]), round(g, 3)))
        for ball, (u, v, bn) in E.balls.items():
            on = E.vias.get(ball, bn)
            if on == n and on:
                continue
            if L == F:
                r = BALL_R
            elif ball in E.vias and ball not in E.reserved:
                r = VIA[0] / 2
            else:
                continue
            g = min(_pdist((u, v), a, b) for a, b in _segs(pts)) - w / 2 - r
            if g < CLR - 1e-6:
                bad.append((LAYER_NAME[L], "%s / ball %s" % (n.split("/")[-1], ball), round(g, 3)))
    return bad


# ---------------------------------------------------------------------------------------------- the eMMC
EMMC = "U1505"
EMMC_ROWS = "ABCDEFGHJKLMNP"          # JEDEC 153-ball, 14 x 14 at 0.5 mm (the used balls only populated by function)
EMMC_PITCH = 0.5
EMMC_BODY = (5.75, 6.5)               # half the 11.5 x 13 mm body
EMMC_BALL_R = 0.12
EMMC_FPGA = REF


class EmmcEscape:
    """The eMMC's escape: every used ball gets a via in its pad (0.3/0.15, filled and capped: 0.5 mm pitch leaves no
    room for anything else); each signal leaves along the ball grid's lines on the first layer where its way out is free:
    F.Cu only where no other land is in the way, else In2 or In3 through the unconnected balls' sites (an unconnected
    ball has no copper off F.Cu), to 0.5 mm past the body, on the side facing the FPGA where it can.  A track on a grid
    line passes the next line's vias 0.5 mm off (0.3 mm of copper between); no track runs between two adjacent balls."""

    def __init__(self, P, ref=EMMC, toward=EMMC_FPGA):
        import placement as PL
        self.P, self.ref, self.pos, self._pp = P, ref, P.pos[ref], PL.place_pt
        self.balls = {}
        for num, (x, y, w, h) in P.fp(ref)["pads"].items():
            net = P.pin_net.get((ref, num), "")
            self.balls[num] = (x, y, "" if net.startswith("unconnected") else net)
        self.node = {}
        for num, (x, y, n) in self.balls.items():
            self.node[(int(round(y / EMMC_PITCH + 6.5)), int(round(x / EMMC_PITCH + 6.5)))] = num
        # the direction of the FPGA in this package's frame
        tx, ty = P.pos[toward][:2] if toward in P.pos else self.pos[:2]
        ang = math.radians(self.pos[2])
        dx, dy = tx - self.pos[0], ty - self.pos[1]
        # undo the rotation (placement.turn is counter-clockwise on screen), then the bottom's mirror
        c, s_ = math.cos(-ang), math.sin(-ang)
        lx, ly = dx * c + dy * s_, -dx * s_ + dy * c
        self.toward = (lx, -ly if self.pos[3] == "B" else ly)
        self.vias, self.copper, self.exits, self.fails = {}, [], {}, []
        self.used = {L: {} for L in LAYER_ORDER}           # layer -> {node: net}

    def to_board(self, p):
        return self._pp(p, self.pos)

    def xy(self, rc_):
        r, c = rc_
        return ((c - 6.5) * EMMC_PITCH, (r - 6.5) * EMMC_PITCH)

    def free(self, L, node, net, own):
        if node in self.used[L] and self.used[L][node] != net:
            return False
        b = self.node.get(node)
        if b is None or b == own:
            return True
        bn = self.balls[b][2]
        if L == F:
            return bn == net and bool(net)
        return not (b in self.vias and self.vias[b] != net)

    def route(self, ball, net):
        import heapq
        r0, c0 = [k for k, v in self.node.items() if v == ball][0]
        tvx, tvy = self.toward
        best = None
        for L in LAYER_ORDER:
            if L == B:
                continue
            # Dijkstra over (node, direction): a step 1, a bend 0.6, leaving away from the FPGA 6
            start = (r0, c0)
            pq = [(0.0, start, None, [start])]
            seen = {}
            while pq:
                cost, n, d, path = heapq.heappop(pq)
                if (n, d) in seen and seen[(n, d)] <= cost:
                    continue
                seen[(n, d)] = cost
                r, c = n
                if not (0 <= r < 14 and 0 <= c < 14):
                    ddx, ddy = d[1], d[0]
                    away = 0.0 if ddx * tvx + ddy * tvy > 0 else 6.0
                    tot = cost + away + (0.0 if L == F else 0.5)
                    if best is None or tot < best[0]:
                        best = (tot, L, path, d)
                    continue
                for dd in ((0, 1), (0, -1), (1, 0), (-1, 0)):
                    m = (r + dd[0], c + dd[1])
                    if not self.free(L, m, net, ball):
                        continue
                    if abs(m[0] - 6.5) > 9 or abs(m[1] - 6.5) > 9:
                        continue
                    nc = cost + 1.0 + (0.6 if d is not None and dd != d else 0.0)
                    heapq.heappush(pq, (nc, m, dd, path + [m]))
        if best is None:
            self.fails.append(ball)
            return
        _, L, path, d = best
        # the polyline: the corners, then straight on to 0.5 mm past the body
        pts = [self.xy(path[0])]
        for i in range(1, len(path) - 1):
            a, b_, c_ = path[i - 1], path[i], path[i + 1]
            if (b_[0] - a[0], b_[1] - a[1]) != (c_[0] - b_[0], c_[1] - b_[1]):
                pts.append(self.xy(b_))
        ex, ey = self.xy(path[-1])
        if d[1]:
            ex = math.copysign(EMMC_BODY[0] + 0.5, d[1])
        else:
            ey = math.copysign(EMMC_BODY[1] + 0.5, d[0])
        pts.append((ex, ey))
        for n in path:
            self.used[L][n] = net
        if L != F:
            self.vias[ball] = net
        self.copper.append(("track", net, L, pts, W))
        self.exits[net] = (L, ex, ey)

    def run(self):
        sig = []
        for ball, (x, y, net) in self.balls.items():
            if not net:
                continue
            self.vias[ball] = net                      # every used ball: a via in its pad
            if not (net == "GND" or net.startswith(SUPPLY_PREFIX)):
                sig.append(ball)
        # signals nearest the edge first
        def depth(b):
            r, c = [k for k, v in self.node.items() if v == b][0]
            return min(r, c, 13 - r, 13 - c)
        for b in sorted(sig, key=lambda b: (depth(b), b)):
            net = self.balls[b][2]
            del self.vias[b]                           # its own via is decided by the layer it leaves on
            self.route(b, net)
        for b, n in self.vias.items():
            u, v, _ = self.balls[b]
            self.copper.append(("via", n, (u, v)))
        return self


_ECACHE = {}


def _emmc(P, ref=EMMC):
    key = (id(P), tuple(P.pos[ref]), tuple(P.pos.get(EMMC_FPGA, ())))
    if key not in _ECACHE:
        _ECACHE.clear()
        _ECACHE[key] = EmmcEscape(P, ref).run()
    return _ECACHE[key]


def emmc_plan(P, ref=EMMC):
    """The eMMC's planned copper (vias in its used balls' pads, the signals' escapes), board millimetres, plan()'s format."""
    E = _emmc(P, ref)
    out = []
    for c in E.copper:
        if c[0] == "via":
            out.append(("via", c[1], E.to_board(c[2])))
        else:
            out.append(("track", c[1], c[2], [E.to_board(p) for p in c[3]], c[4]))
    return out


def emmc_exits(P, ref=EMMC):
    E = _emmc(P, ref)
    return {net: (L,) + tuple(E.to_board((u, v))) for net, (L, u, v) in E.exits.items()}


def emmc_keepouts(P, ref=EMMC, pad=0.15):
    """The eMMC's used balls' vias on the bottom: no part but its own decoupling there."""
    E = _emmc(P, ref)
    pts = [E.to_board(E.balls[b][:2]) for b in E.vias]
    if not pts:
        return []
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    h = VIA[0] / 2 + pad
    return [(min(xs) - h, min(ys) - h, max(xs) + h, max(ys) + h, "B")]


def emmc_cap_sites(P, ref=EMMC):
    """(supply ball, ground ball, supply pad board xy, ground pad board xy) where a 0402 on the bottom can span a +3V3
    via and a ground via 0.5 or 1.0 mm apart with its pads 0.1 mm or more from every other via; 1.0 mm spans first."""
    E = _emmc(P, ref)
    pos = {b: E.balls[b][:2] for b in E.vias}
    out = []
    for b, n in E.vias.items():
        if not n.startswith(SUPPLY_PREFIX):
            continue
        u, v = pos[b]
        for span in (1.0, 0.5):
            for du, dv in ((span, 0), (-span, 0), (0, span), (0, -span)):
                g = next((g for g, (gu, gv) in pos.items() if E.vias[g] == "GND" and abs(gu - u - du) < 1e-6
                          and abs(gv - v - dv) < 1e-6), None)
                if g is None:
                    continue
                cx, cy = u + du / 2, v + dv / 2
                horiz = dv == 0
                ok = True
                for sgn, net in ((1, "GND"), (-1, n)):
                    k = 1 if (du > 0 or dv > 0) else -1
                    px = cx + (sgn * k * 0.48 if horiz else 0.0)
                    py = cy + (0.0 if horiz else sgn * k * 0.48)
                    w2, h2 = (0.28, 0.31) if horiz else (0.31, 0.28)
                    for ob, (ou, ov) in pos.items():
                        if E.vias[ob] != net and _rect_circle(px, py, w2, h2, ou, ov) < 0.1 + VIA[0] / 2:
                            ok = False
                if ok:
                    out.append((span, b, g, E.to_board((u, v)), E.to_board((u + du, v + dv))))
    out.sort(key=lambda t: -t[0])
    return [t[1:] for t in out]


# ---------------------------------------------------------------------------------------------- what a pin swap would gain
def pinswap_gain(P, ref=REF):
    """What ECP5-2ADC-2DAC's pcb/pinswap.py would gain here, measured without changing anything: for each face of the
    package, the signals leaving it (SerDes, configuration, clock-capable and the JTAG balls kept where they are) matched
    to that face's escape exits by minimum total exit-to-destination length (scipy's linear_sum_assignment, as pinswap
    does), against today's pin plan: the total length and the number of crossing pairs (the straight lines from each
    exit to its destination; a minimum-length matching of a planar bundle has none).  Destinations are the other pads
    on the net (their centroid), so a placed series resistor counts.  {face: (n, mm now, mm swapped, crossings now,
    crossings swapped, balls moved)}."""
    import numpy as np
    from scipy.optimize import linear_sum_assignment
    E = _escape(P, ref)
    fixed_kind = ("serdes", "cfg")
    out = {}
    for face in "NEW":
        sigs, exits = [], []
        for ball, (s, L, kind) in E.how.items():
            if s != face or ball in E.reserved:
                continue
            info = E.info.get(ball, {})
            net = E.balls[ball][2]
            short_ = net.split("/")[-1]
            # kept where they are: the SerDes, configuration and JTAG balls, the clock inputs (PCLK balls) and the
            # differential pairs (true/complement ball pairs)
            if info.get("kind") in fixed_kind or info.get("bank") == "40" or re.search(r"(CLK|RXC|TXC|_P$|_N$)", short_):
                continue
            pts = [P.pad_xy(r, n) for r, n in P.nets.get(net, []) if r != ref and r in P.pos]
            if not pts:
                continue
            dest = (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))
            L_, u, v = E.exits[net]
            sigs.append((ball, net, dest))
            exits.append(E.to_board((u, v)))
        n = len(sigs)
        if n < 2:
            continue
        cost = np.array([[math.hypot(ex[0] - d[0], ex[1] - d[1]) for ex in exits] for (_, _, d) in sigs])
        now = float(sum(cost[i][i] for i in range(n)))
        rows, cols = linear_sum_assignment(cost)
        after = float(cost[rows, cols].sum())

        def crossings(pairs):
            c = 0
            for i in range(len(pairs)):
                for j in range(i + 1, len(pairs)):
                    if _cross(pairs[i][0], pairs[i][1], pairs[j][0], pairs[j][1]):
                        c += 1
            return c
        c_now = crossings([(exits[i], sigs[i][2]) for i in range(n)])
        c_after = crossings([(exits[j], sigs[i][2]) for i, j in zip(rows, cols)])
        moved = sum(1 for i, j in zip(rows, cols) if i != j)
        out[face] = (n, round(now, 1), round(after, 1), c_now, c_after, moved)
    return out


# ---------------------------------------------------------------------------------------------- a picture
def draw(P, path, ref=REF):
    """The escape plan in the package frame (F.Cu red, In2 green, In3 blue, B.Cu purple; vias black dots; supply balls
    orange, ground grey), the decoupling sites' capacitors on the bottom if placed, and the eMMC's beside it."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Circle, Rectangle
    col = {F: "#d62728", IN2: "#2ca02c", IN3: "#1f77b4", B: "#9467bd"}
    panels = [(_escape(P, ref), PITCH, BALL_R, 8.5, 8.5, "%s: the FPGA (caBGA381, 0.8 mm)" % ref)]
    if EMMC in P.pos:
        panels.append((_emmc(P), EMMC_PITCH, EMMC_BALL_R, EMMC_BODY[0], EMMC_BODY[1], "%s: the eMMC (153-ball, 0.5 mm)" % EMMC))
    fig, axs = plt.subplots(1, len(panels), figsize=(9 * len(panels), 9.5), dpi=120)
    if len(panels) == 1:
        axs = [axs]
    for ax, (E, pitch, br, hx, hy, title) in zip(axs, panels):
        for b, (u, v, n) in E.balls.items():
            fc = "#eeeeee" if not n else ("#9a9a9a" if n == "GND" else ("#f5b041" if n.startswith("+") else "#ffffff"))
            ax.add_patch(Circle((u, v), br, fc=fc, ec="k", lw=0.3))
            if b in E.vias:
                ax.add_patch(Circle((u, v), VIA[1] / 2, fc="k"))
        for c in E.copper:
            if c[0] == "track":
                ax.plot([p[0] for p in c[3]], [p[1] for p in c[3]], color=col[c[2]], lw=c[4] * 22, alpha=0.85,
                        solid_capstyle="round")
        ax.add_patch(Rectangle((-hx, -hy), 2 * hx, 2 * hy, fill=False, ec="k", lw=0.6))
        m = max(hx, hy) + 1.5
        ax.set_xlim(-m, m); ax.set_ylim(m, -m); ax.set_aspect("equal")
        ax.set_title(title + "\nF.Cu red, In2 green, In3 blue, B.Cu purple; black dot: via in the pad", fontsize=10)
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)


# ---------------------------------------------------------------------------------------------- report
def summary(P, ref=REF):
    E = _escape(P, ref)
    lines = []
    nsig = sum(1 for b in E.how if b not in E.reserved)
    nvia = sum(1 for c in E.copper if c[0] == "via")
    nsv = sum(1 for b, n in E.vias.items() if not (n == "GND" or n.startswith(SUPPLY_PREFIX)) and b not in E.reserved)
    lines.append("BGA escape: %d signal balls escaped (%d SerDes on F.Cu), %d vias in pads (%d supply/ground, %d signal), "
                 "%d reserved for the eMMC, %d failed%s" % (
                     nsig, sum(1 for h in E.how.values() if h[2] == "serdes"), nvia, nvia - nsv, nsv, len(E.reserved),
                     len(E.fails), (": " + " ".join(sorted(E.fails))) if E.fails else ""))
    c = E.counts()
    for s in "NESW":
        lines.append("  %s face: %s" % (s, ", ".join("%s %d" % (LAYER_NAME[L], c[(s, LAYER_NAME[L])]) for L in LAYER_ORDER
                                                     if c[(s, LAYER_NAME[L])])))
    return lines


def main():
    """python3 gen/bga.py [build/<placement>.json]: on the anchors alone, or on a placement's every part."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import placement as PL, json
    P = PL.Plan()
    if len(sys.argv) > 1:
        for ref, pos in json.load(open(sys.argv[1]))["place"].items():
            if ref in P.comps:
                P.pos[ref] = tuple(pos)
    for line in summary(P):
        print(line)
    E = _escape(P)
    import collections
    byring = collections.Counter()
    for b, (s, L, k) in E.how.items():
        byring[(E.info[b]["ring"], LAYER_NAME[L])] += 1
    print("  by ring:", ", ".join("ring %d %s %d" % (r, l, n) for (r, l), n in sorted(byring.items())))
    sites = cap_sites(P)
    print("  decoupling sites on the bottom: %d (%s)" % (len(sites), ", ".join("%s %d" % (k, v) for k, v in sorted(
        collections.Counter(s[0] for s in sites).items()))))
    print("  reserved for the eMMC:", ", ".join("%s %s %s" % (b, s, LAYER_NAME[L]) for b, (s, L, pts) in sorted(E.reserved.items())))
    if EMMC in P.pos:
        Em = _emmc(P)
        nt = sum(1 for c in Em.copper if c[0] == "track")
        print("  eMMC %s: %d vias in pads, %d signals escaped (%s), %d failed %s; %d decoupling sites" % (
            EMMC, len(Em.vias), nt, ", ".join("%s %d" % (LAYER_NAME[L], sum(1 for c in Em.copper if c[0] == "track" and c[2] == L))
                                       for L in (F, IN2, IN3)), len(Em.fails), Em.fails, len(emmc_cap_sites(P))))
    for face, (n, a, b, c0, c1, mv) in sorted(pinswap_gain(P).items()):
        print("  pin swap on the %s face: %d signals, exit-to-pad %.0f -> %.0f mm, %d -> %d crossing pairs, %d balls would move"
              % (face, n, a, b, c0, c1, mv))
    if os.environ.get("BGA_DRAW"):
        draw(P, os.environ["BGA_DRAW"])
        print("  drew", os.environ["BGA_DRAW"])
    bad = verify(P)
    print("  clearance check (%.2f mm on every layer): %s" % (CLR, "%d violations: %s" % (len(bad), bad[:10]) if bad else "clean"))


if __name__ == "__main__":
    main()
