"""The copper laid by plan before the router, and what the router is told.  Called by gen/board.py.

CostasLink-PYNQ-Z2's gen/routes.py, its tables (RF_PATHS, PAIR_PATHS, THROUGH, RF_PINS, BB_PINS, IN2_POURS, the
launches) rewritten for DroneChirp-TXR; the method is CostasLink's, as below.

In the order CLAUDE_PCB.md section 5 gives (ground and power planes, the critical lines, the
fan-outs, each block's own routing, then the rest):

  1. the supply pours on In2 and the ground fills (supply_pours, ground_fills);
  2. the two RF chains and the switch's three lines as straight grounded-coplanar tracks
     (sim/rf_lines.py) with a fence of ground vias either side (rf_lines_by_plan, fence);
  3. the LO pairs, the demodulator's I/Q pairs into their amplifiers, the slow pairs and the
     couplers' monitor ports as straight 0.2 mm lines on the top layer, pad to pad through the
     series parts the placement put on the line, each segment checked with exact geometry and
     left to the router where it is not clear (pair_lines_by_plan);
  4. a grid of ground vias in every exposed pad and a short tie from each ground pin into it
     (ep_vias, ep_ties);
  5. for every fine-pitch chip: its short local nets first, then a planned fan-out, each
     signal and supply pin a stub, a straight line and a via of its own, the vias of a side
     evenly spaced so the lines spread like a fan (fan, after OWLternating Current); the
     chip's area is then a keep-out for everything else on the top layer;
  6. a via beside every remaining ground pad and every decoupling capacitor's rail pad;
  7. the router: the RF leftovers and baseband on top, the rails on any layer, the slow
     signals underneath, ground last; then rip-up and reroute of what was walled in (repair),
     the unused fan-out vias taken out (prune), and the rails widened where there is room.

Everything is computed from the pads' positions on the board, so it follows gen/placement.py.
"""
import collections, json, math, os, re, time
import pcbnew
import board_info as BI
import placement as PL
import routing as RT
import router as RR
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sim"))
import rf_lines
import bga as BGA                    # DroneChirp-ECP5: the FPGA's and the eMMC's escapes
import holes as HL                   # (layout agent 8) the hole rules for the exact tests
import stack as ST                   # (Layout agent 10, 2026-11-27, P31) the copper stack: 8 layers by default
import railplan as RP                # (Layout agent 11's long-nets and rails helper) DRONECHIRP_RAILS_PLANNED: gen/in4_plan.json's
#                                      split plane, the sense taps, the rail pass before the signals, no rail left to the router
_PL = ST.pcb_layer                   # a layer name's pcbnew id
HOLE_EXACT = os.environ.get("DRONECHIRP_HOLE_EXACT", "1") == "1"   # (layout agent 8: 0 = the old tests, no hole rules)

# the signal nets' order (see autoroute): 0 is shortest first; the seed the board was last finished with is
# kept here so the build reproduces it; COSTASLINK_ROUTE_SEED overrides it for trials (Response 15)
ROUTE_SEED = int(os.environ.get("COSTASLINK_ROUTE_SEED", "0"))
# Response 15's two fixes for nets walled in near their own pads (CLAUDE_PCB.md section 5): join every short
# connection of a signal net first (NEAR_REACH mm, pad to pad; 0: off), and keep In2 for the signals where
# no supply needs a pour (DIG_POUR_SHRINK) at IN2_SIG_COST a millimetre.  The environment overrides them for trials.
# Trials of the four combinations (Response 15, with the GND fix): nets in pieces after the repair 2 (near
# only), 3 (near + In2 at 3), 1 (all three: only GND, which the fills join), 3 (neither).
NEAR_REACH = float(os.environ.get("COSTASLINK_NEAR", "5"))
DIG_POUR_SHRINK = int(os.environ.get("COSTASLINK_DIG_SHRINK", "1"))
IN2_SIG_COST = float(os.environ.get("COSTASLINK_IN2_COST", "3.0"))

RF_W, RF_GAP = rf_lines.RF_W, rf_lines.RF_GAP
FENCE_PITCH = 1.2                      # ground vias along an RF line, both sides (lambda/10 in the dielectric at 5.8 GHz is 2.5 mm)
FENCE_OFF = RF_W / 2 + RF_GAP + 0.45   # the fence's centre line from the track's: the via's pad clears the coplanar gap
BB_W = 0.2                             # baseband pairs
# the PAIR_PATHS that carry 5.8 GHz: the LO pairs and the couplers' ports, 50 ohm lines like the RF chains
# (they were BB_W, 57-60 ohm: the design review)
RF_PAIRS = ("A Q", "A Qb", "B Q", "B Qb", "CLK +", "CLK -", "B CLK +", "B CLK -")     # 50 ohm lines like the outputs
LO_PAIRS = ()
SIG_W = 0.15
FAN_W = 0.15                           # a fan-out line
PWR_W = 0.2                            # the rails' links to their pours.  Prompt 35 tried 0.3 (measured: most of a 3.3 V rail's length was 0.2 mm):
                                       # it routed, but the widening and the tidy then left a 0.2 mm sliver at the DSA's VDD pin that every refill
                                       # pass removed and the next tidy re-made (builds 40a-f); the widening pass (RAILS_3V3) is where the room is.  A wider
PWR5_W = 0.3                           # track cannot leave a 0.5 mm pad: route at the pad's width, CLAUDE_PCB.md section 5)
RAILS_3V3 = (0.4, 0.3)                 # what the rails are widened to afterwards, where there is room
RAILS_5V = (0.8, 0.4, 0.3)


class Pads:
    """(ref, pad number) -> (x, y, net, size), net -> [(ref, num)], each part's centre and DNP flag,
    from the board."""

    def __init__(self, board, B):
        self.xy, self.net, self.of, self.size, self.centre, self.dnp, self.layer, self.fp = {}, {}, {}, {}, {}, {}, {}, {}
        for fp in board.GetFootprints():
            ref = fp.GetReference()
            self.fp[ref] = str(fp.GetFPID().GetLibItemName())
            self.centre[ref] = B(fp.GetPosition())
            self.dnp[ref] = bool(fp.IsDNP())
            self.layer[ref] = 2 if fp.GetLayer() == pcbnew.B_Cu else 0
            for p in fp.Pads():
                key = (ref, p.GetNumber())
                if key in self.xy:
                    continue
                self.xy[key] = B(p.GetPosition())
                self.net[key] = p.GetNetname()
                bb = p.GetBoundingBox()
                self.size[key] = (pcbnew.ToMM(bb.GetWidth()), pcbnew.ToMM(bb.GetHeight()))
                self.of.setdefault(p.GetNetname(), []).append(key)


# ---------------------------------------------------------------------------------------------
# the RF paths: each a list of (ref, pad) in order; the parts between are found by walking the
# nets through the two-terminal parts that lie on the line
RF_PATHS = [
    ("OUT A", ("T201", "1"), ("J201", "1")),             # balun -> filter -> stubs' node -> attenuator -> pad -> SMA
    ("OUT B", ("T301", "1"), ("J301", "1")),
]
# the pairs and monitor lines laid straight at BB_W on the top layer, pad to pad through the
# series parts on the line (an L where a straight segment is not clear; the router where neither is)
PAIR_PATHS = [
    # each flip-flop's outputs into its balun (Q to pin 3, Q-bar to pin 5: gen/placement), through the DC blocks
    ("A Q", ("U201", "11"), ("T201", "3")), ("A Qb", ("U201", "10"), ("T201", "5")),
    ("B Q", ("U301", "11"), ("T301", "3")), ("B Qb", ("U301", "10"), ("T301", "5")),
    # the bit clock into the fanout, the fanout into flip-flop B (A's crosses lane A on In2: the router's)
    ("CLK +", ("U102", "23"), ("U103", "1")), ("CLK -", ("U102", "22"), ("U103", "4")),
    ("B CLK +", ("U103", "10"), ("U301", "6")), ("B CLK -", ("U103", "9"), ("U301", "7")),
    # the reference into the PLL (DroneChirp-ECP5: the pod's SYSREF pair, U102 RFoutB to U104, is gone: RFoutB drives
    # the delay line U105 on the bottom through C150/C151, 55-60 mm, and U105 drives U104's IN0, the router's; gen/tune.py
    # matches both pairs)
    ("OSC +", ("U101", "11"), ("U102", "8")), ("OSC -", ("U101", "10"), ("U102", "9")),
]
# (the LO monitor pins, RFOUTB, are fanned out like any signal: a via on a monitor line is fine,
# and their blocks cannot stand beside the LO pair's at 0.5 mm pitch)


def tap_paths(pads):
    """A planned line from every U.FL or MMCX tap's centre pad to the series part on it (a U.FL's
    centre pad has one way out, between its two ground pads; an MMCX's centre pin leaves along an
    axis between two legs, 0.9 mm apart; the router was walled off both)."""
    out = []
    for (ref, num), net in pads.net.items():
        if not (ref.startswith("J") and num == "1" and net and not net.startswith("unconnected")):
            continue
        if not ("U.FL" in pads.fp.get(ref, "") or "MMCX" in pads.fp.get(ref, "")):
            continue                                      # an SMA's centre pin, a header
        others = [k for k in pads.of[net] if k != (ref, num)]
        if len(others) == 1 and others[0][0][0] in "RC":
            out.append((ref + " tap", (ref, num), others[0]))
    return out
# three-pin parts the walk passes straight through: (ref prefix or exact) -> {in pad: out pad}
THROUGH = {"U204": {"5": "14", "14": "5"}, "U304": {"5": "14", "14": "5"}}       # the attenuators, RF1 to RF2


def _to_ground(pads, ref, net):
    """Whether the two-pin part `ref` on `net` has its other pad on ground."""
    nums = [n for (r, n) in pads.xy if r == ref]
    if len(nums) != 2:
        return False
    other = next((n for n in nums if pads.net.get((ref, n)) != net), None)
    return other is not None and pads.net.get((ref, other)) == "GND"


def walk(pads, start, stop):
    """The pads along an RF path from `start` to `stop`: at each net take the two-terminal part
    (or the chip in THROUGH) whose far end gets nearer the stop."""
    out = [start]
    seen = {start}
    cur = start
    sx, sy = pads.xy[stop]
    for _ in range(40):
        net = pads.net[cur]
        best = None
        cands = []
        for ref, num in pads.of[net]:
            if (ref, num) == cur or (ref, num) in seen:
                continue
            if (ref, num) == stop:
                best = [(ref, num)]
                break
            if ref in THROUGH and num in THROUGH[ref]:
                far = (ref, THROUGH[ref][num])
            else:
                nums = [n for (r, n) in pads.xy if r == ref]
                if len(nums) != 2 or ref[0] not in "CRL" or pads.dnp.get(ref):
                    continue
                far = (ref, [n for n in nums if n != num][0])
                fnet = pads.net[far]
                if fnet == "GND" or fnet.startswith("+"):
                    continue                       # a shunt off the line, not the line
                others = {r for r, _ in pads.of[fnet] if r != ref}
                if (ref[0] == "L" and len(others) == 1 and next(iter(others))[0] == "C" and stop not in pads.of[fnet]
                        and _to_ground(pads, next(iter(others)), fnet)):
                    continue                       # a shunt resonator's inductor: its far net is one capacitor to ground
            d = math.hypot(pads.xy[far][0] - sx, pads.xy[far][1] - sy)
            cands.append((d, (ref, num), far))
            if best is None or d < best[0]:
                best = (d, (ref, num), far)
        if best is None:
            raise SystemExit("routes: RF walk from %s stuck at %s" % (start, cur))
        if len(best) == 3:
            # a trap (two parts across the same two nets): the one in line with the pad the walk stands on, not the
            # one beside it whose far end happens to be nearer the stop (the high band's last trap ran the line 15 mm
            # on a slant to the outgoing switch)
            fn = pads.net[best[2]]
            par = [c for c in cands if pads.net[c[2]] == fn]
            if len(par) > 1:
                cx, cy = pads.xy[cur]
                best = min(par, key=lambda c: abs(pads.xy[c[1]][0] - cx) + abs(pads.xy[c[1]][1] - cy))
        # a part whose far end is on the stop's own net beats the nearest (a monitor's series
        # resistor sat nearer the slow stage than the slow stage's own resistor: Response 9)
        for ref, num in pads.of[net]:
            if (ref, num) == cur or (ref, num) in seen or len(best) == 1:
                continue
            nums = [n for (r, n) in pads.xy if r == ref]
            if len(nums) == 2 and ref[0] in "CRL" and not pads.dnp.get(ref):
                far = (ref, [n for n in nums if n != num][0])
                if stop in pads.of.get(pads.net[far], []):
                    best = (0.0, (ref, num), far)
                    break
        if len(best) == 1:
            out.append(best[0])
            return out
        _, near, far = best
        out += [near, far]
        seen.update([near, far])
        cur = far
    raise SystemExit("routes: RF walk from %s did not reach %s" % (start, stop))


NECK_W, NECK_L = 0.25, 0.6             # into a pad narrower than NARROW: the pad's own width for NECK_L along its axis
NARROW = 0.45


PIN_RUN = 1.4                          # a planned line's straight run out of a fine-pitch chip's pin before it may
                                       # turn: a diagonal from the pad's tip seals the pins beside it (Response 9)


def neck(pads, key, run=None):
    """For a narrow pad (a QFN or MSOP pin, the LNA's), the point NECK_L (or `run`) outside it along
    its axis, away from its part's centre; None for a pad wide enough to take the RF track."""
    w, h = pads.size[key]
    if min(w, h) >= NARROW:
        return None
    x, y = pads.xy[key]
    cx, cy = pads.centre[key[0]]
    dx, dy = x - cx, y - cy
    if abs(dx) >= abs(dy):
        d = (1.0 if dx >= 0 else -1.0, 0.0)
    else:
        d = (0.0, 1.0 if dy >= 0 else -1.0)
    L = run if run is not None else NECK_L
    return (x + d[0] * L, y + d[1] * L), min(NECK_W, min(w, h))


def fine_pin(pads, key):
    return key[0].startswith("U") and sum(1 for k in pads.xy if k[0] == key[0]) >= 16


import bank as BK


def switch_paths(pads):
    """The band banks: each ADRF5040 passes the main line between its common port (3) and its high-band throw; the
    other three bands are paths of their own, the incoming switch's throw to the outgoing one's (gen/bank.py)."""
    # rev B: the rows' integrated parts are walked through like the attenuators: a two-port filter IN 1 / OUT 2, the
    # B8666 ANT 1 / CELL 9; the GNSS chains' SAWs IN 1 / OUT 4
    for (ref, num) in list(pads.xy):
        if ref.startswith("FL") and ref not in THROUGH:
            nums = {n for (r, n) in pads.xy if r == ref}
            a, b = ("1", "9") if "9" in nums else (("1", "4") if ref[2] in "78" else ("1", "2"))
            THROUGH[ref] = {a: b, b: a}
    for h, ch in (("2", "A"), ("3", "B")):
        t = BK.CHANNELS[ch]
        r0, rfc = BK.ORDER[0], BK.SW_RFC                 # rev B: PE42540s, RFC pin 13; the main line through row A
        THROUGH["U%s06" % h] = {rfc: t[r0][0], t[r0][0]: rfc}
        THROUGH["U%s07" % h] = {t[r0][1]: rfc, rfc: t[r0][1]}
        for key in BK.ORDER[1:]:
            name = "BAND %s %s" % (key, ch)
            if not any(n == name for n, _, _ in RF_PATHS):
                RF_PATHS.append((name, ("U%s06" % h, t[key][0]), ("U%s07" % h, t[key][1])))


def throw_row_x(key):
    """The row x of a switch throw pad (ref, pin), or None if it is not one."""
    ref, pin = key
    if not (ref.startswith("U") and len(ref) == 4 and ref[1] in "23" and ref[2:] in ("06", "07")):
        return None
    ch = "A" if ref[1] == "2" else "B"
    i = 0 if ref[2:] == "06" else 1
    for band, (p1, p2, dx) in BK.CHANNELS[ch].items():
        if (p1, p2)[i] == pin:
            return PL.LINE_X[ch] + dx
    return None


def rf_points(pads, a, b, pa, pb):
    """The corners of a planned segment from pad a to pad b: an L through the row's x where either end is a switch
    throw (out along the throw's axis, then along the row), else straight."""
    xa, xb = throw_row_x(a), throw_row_x(b)
    pts = [pa]
    if xa is not None and xb is not None:
        pts += [(xa, pa[1]), (xa, pb[1])]
    elif xa is not None:
        pts += [(xa, pa[1])]
    elif xb is not None:
        pts += [(xb, pb[1])]
    pts.append(pb)
    return [p for i, p in enumerate(pts) if i == 0 or math.hypot(p[0] - pts[i - 1][0], p[1] - pts[i - 1][1]) > 1e-6]


OUT_FEED_W = 0.15
OUT_JACKS = (("J201", "1"), ("J301", "1"))
OUT_ARM_W = RF_W                       # an output shunt's arm (out_arms)


def out_arms(pads, net, pa, pb):
    """(output helper, 2026-11-26; S2c's output match, docs/SIMULATION_PLAN.md 5: "R?10, R?12 and D?01 pads within
    0.3 mm of the line, each on its own short arm") the fitted two-pad parts to ground on `net` that gen/placement's
    out_tight stood across the line pa-pb (line-side pad edge 0.28 mm from its centre): [(pad centre, its foot on the
    line, t along pa-pb)].  rf_lines_by_plan draws each arm straight across, pad centre to foot, so none runs through
    another part's pad (the router had tied R?12 to the line through D?01's pad: a 1.745 mm arm)."""
    dx, dy = pb[0] - pa[0], pb[1] - pa[1]
    L2 = dx * dx + dy * dy
    out = []
    if L2 < 1e-9:
        return out
    for k in sorted(pads.of[net]):
        nums = [n for (r, n) in pads.xy if r == k[0]]
        if len(nums) != 2 or pads.dnp.get(k[0]):
            continue
        other = next(n for n in nums if n != k[1])
        if pads.net.get((k[0], other)) != "GND":
            continue
        p = pads.xy[k]
        t = ((p[0] - pa[0]) * dx + (p[1] - pa[1]) * dy) / L2
        f = (pa[0] + t * dx, pa[1] + t * dy)
        if 0.0 < t < 1.0 and math.hypot(p[0] - f[0], p[1] - f[1]) < 1.0:
            out.append((p, f, t))
    return out


def on_line_pads(pads, net, a, b, p, q):
    """(output helper, 2026-11-26, the coordinator's tap rule) the centres of `net`'s other pads that stand on the
    segment p-q (within 0.02 mm of it, strictly between its ends), in order from p: gen/placement stands each tap's
    line-side pad (the post-filter node's detector, monitor and OUT TP taps) and the DNP amplifier blocks' pads there, so
    the line is laid pad to pad through them: each pad a node on the line, not a stub off it."""
    dx, dy = q[0] - p[0], q[1] - p[1]
    L2 = dx * dx + dy * dy
    if L2 < 1e-9:
        return []
    out = []
    for k in pads.of[net]:
        if k in (a, b) or k not in pads.xy:
            continue
        c = pads.xy[k]
        t = ((c[0] - p[0]) * dx + (c[1] - p[1]) * dy) / L2
        if 1e-3 < t < 1 - 1e-3 and math.hypot(p[0] + t * dx - c[0], p[1] + t * dy - c[1]) < 0.02:
            out.append((t, c))
    return [c for t, c in sorted(out)]


def rf_lines_by_plan(R, pads):
    """Each RF path: straight tracks between consecutive pads of one net (pad to pad), with a neck
    into every fine-pitch pin (a 0.29 mm track beside 0.25 mm pads at 0.5 mm pitch touches their neighbours), and
    the via fence along every segment longer than a pitch.  Returns the nets laid."""
    switch_paths(pads)
    laid = set()
    fences = []
    for name, start, stop in RF_PATHS:
        chain = walk(pads, start, stop)
        post = False                                   # past the attenuator: the output section (out_arms)
        for a, b in zip(chain[0::2], chain[1::2]):
            post = post or (name.startswith("OUT") and a[0] in ("U204", "U304"))
            net = pads.net[a]
            pa, pb = pads.xy[a], pads.xy[b]
            na, nb = neck(pads, a), neck(pads, b)
            if na:
                R.track(net, 0, pa, na[0], na[1]); pa = na[0]
            if nb:
                R.track(net, 0, pb, nb[0], nb[1]); pb = nb[0]
            if math.hypot(pb[0] - pa[0], pb[1] - pa[1]) < 1e-6:
                continue
            pts = rf_points(pads, a, b, pa, pb)
            keep = [pads.xy[k] for k in (a, b) if k[0].startswith("CP")]
            if a[0] in ("U204", "U304"):
                # (output helper, 2026-11-26) no fence via within 1.5 mm of the attenuator's LE, CLK and DATA pins on its
                # RF2 line: the output section 0.15 mm lower (gate_out2) put the first one 1.11 mm from LE, just past the
                # caller's 1.1 mm, and it walled ATTA_LE and ATTB_LE in at the pin
                keep = keep + [pads.xy[(a[0], n)] for n in ("16", "17", "18") if (a[0], n) in pads.xy]
            # (layout agent 3, 2026-11-26, the coordinator from the pod's output-match analysis, SIMULATION_PLAN.md 5) the
            # 7.7 mm feed from the output pad (R?12/D?01) to the jack's pin at OUT_FEED_W with the RF class's 0.25 mm
            # coplanar gap: about 70 ohm, a series L that cancels the output section's shunt capacitance (the pod's row
            # C -15.2 -> -23.4 dB in band against -20 dB; S2c confirms this board's with its launch model)
            w_ = OUT_FEED_W if b in OUT_JACKS else RF_W
            segs = [(p, q, w_) for p, q in zip(pts, pts[1:])]
            arms = out_arms(pads, net, pa, pb) if post and len(pts) == 2 else []
            if arms and b in OUT_JACKS:
                # (output helper, 2026-11-26) the 0.15 mm feed from the last shunt's arm (R?12/D?01) to the jack, as S2c
                # modelled it; from R?11 to that arm the line stays RF_W
                j = max(arms, key=lambda m: m[2])[1]
                segs = [(pa, j, RF_W), (j, pb, OUT_FEED_W)]
            for p, q, w in segs:
                # (output helper) on the output paths, through the pads standing on the line, pad to pad
                pts_ = [p] + (on_line_pads(pads, net, a, b, p, q) if name.startswith("OUT") else []) + [q]
                for u, v in zip(pts_, pts_[1:]):
                    R.track(net, 0, u, v, w)
                # no fence via within 1.5 mm of a coupler's end: its coupled-port pad and the stub out of it live there
                fences.append((p, q, keep))
            for p, f, _ in arms:                       # (output helper) each shunt's own arm, straight across to the line
                R.track(net, 0, p, f, OUT_ARM_W)
            laid.add(net)
    return laid, fences


def fence(R, segs, avoid):
    """Ground vias either side of each segment at FENCE_PITCH, skipping spots the grid says are
    taken (pads, other vias)."""
    n = 0
    for (x0, y0), (x1, y1), keep in segs:
        L = math.hypot(x1 - x0, y1 - y0)
        if L < FENCE_PITCH:
            continue
        ux, uy = (x1 - x0) / L, (y1 - y0) / L
        nx, ny = -uy, ux
        k = int(L / FENCE_PITCH)
        for i in range(k + 1):
            t = (L - k * FENCE_PITCH) / 2 + i * FENCE_PITCH
            for s in (1, -1):
                x, y = x0 + ux * t + s * nx * FENCE_OFF, y0 + uy * t + s * ny * FENCE_OFF
                if avoid(x, y) or any(math.hypot(x - kx, y - ky) < 1.5 for kx, ky in keep):
                    continue
                R.via("GND", x, y)
                n += 1
    return n


def via_free(R):
    """A test the fence uses: may a via go at (x, y)?"""
    vg = [R.g.g[(L, "via")] for L in range(3)]

    def ok(x, y):
        if not (1.2 < x < PL.BOARD["w"] - 1.2 and _O.DIG_Y0 + 1.2 < y < PL.BOARD["h"] - 1.2):
            return True
        # the via's centre and the cells round it (a position between grid nodes rounds by 0.05 mm)
        return any(R.g.novia[k] or any(v[k] for v in vg) for k in R.g._disc(x, y, 0.11))
    return ok


def rf_stubs(R, pads):
    """A stub straight out of every narrow RF pin of a chip (the LO pins, the synthesizers' four
    outputs) before anything else is laid, so that each keeps its own lane and no line of a
    neighbour can cut in front of it.  Returns the pads stubbed."""
    done = set()
    for key in sorted(RF_PINS):
        if key not in pads.xy or not key[0].startswith("U"):
            continue
        n = neck(pads, key, PIN_RUN if fine_pin(pads, key) else None)
        if n is None:
            continue
        net = pads.net[key]
        if not net or net.startswith("unconnected"):
            continue
        pa = pads.xy[key]
        if any(R.items[i].what == "track" and R.items[i].seg and R.items[i].seg[0] == 0 and
               min(math.hypot(e[0] - pa[0], e[1] - pa[1]) for e in R.items[i].seg[1:3]) < 0.05
               for i in R.by_net.get(net, [])):
            continue                     # a line laid by plan already leaves this pin (gen/revb_plan: the samplers, Q0-Q3)
        copper = local_copper(R, 0, (pa[0] - 3, pa[1] - 3, pa[0] + 3, pa[1] + 3))
        if _clear_of(copper, net, pa, n[0], BB_W / 2 + RR.CLEAR):
            R.track(net, 0, pa, n[0], BB_W)
            done.add(key)
    R.stubbed = done
    return len(done)


def _corners(qa, qb, ua, ub, prefer_b):
    """The two L corners between the stub ends, the one that extends the finer pin's own axis
    first (an L whose first leg runs along a chip's pin row cuts in front of the pins beside it)."""
    c1, c2 = (qa[0], qb[1]), (qb[0], qa[1])
    along_a = c1 if ua and ua[1] else c2                              # extends a's axis
    along_b = c2 if ub and ub[1] else c1                              # extends b's axis
    first = along_b if (prefer_b and ub) or not ua else along_a
    return [first, c2 if first == c1 else c1]                         # both, always


def pair_lines_by_plan(R, pads):
    """PAIR_PATHS as straight BB_W tracks on the top layer: out of each fine-pitch pad along its
    axis first (a line that leaves a 0.25 mm pad at an angle grazes the pin beside it), then
    straight to the far end, or an L through either corner when the straight line is not clear;
    each segment checked exactly against the copper already there.  A line that fits no way is
    left to the router and named with what was in its way.  Returns (segments laid, left)."""
    laid, left = 0, []
    for name, start, stop in PAIR_PATHS + tap_paths(pads):
        if start not in pads.xy or stop not in pads.xy:
            left.append("%s: no such pad" % name)
            continue
        try:
            chain = walk(pads, start, stop)
        except SystemExit as e:
            left.append("%s: %s" % (name, e))
            continue
        # the layer: the parts' own side (the pod's round seven: the taps and test jacks below lie on B.Cu); parts on both
        # sides are the router's (a through-hole jack takes its partner's side)
        sides = {pads.layer[k[0]] for k in chain if "THT" not in pads.fp.get(k[0], "") and "MMCX" not in pads.fp.get(k[0], "")}
        if len(sides) > 1:
            left.append("%s: its parts are on both sides" % name)
            continue
        L = sides.pop() if sides else 0
        for a, b in zip(chain[0::2], chain[1::2]):
            net = pads.net[a]
            pa, pb = pads.xy[a], pads.xy[b]
            if math.hypot(pb[0] - pa[0], pb[1] - pa[1]) < 1e-6:
                continue
            box = (min(pa[0], pb[0]) - 3, min(pa[1], pb[1]) - 3, max(pa[0], pb[0]) + 3, max(pa[1], pb[1]) + 3)
            copper = local_copper(R, L, box)
            # a 50 ohm line where 0.29 mm fits, else 0.2 mm (the RX coupler's isolated port had no room: build 18)
            for width in ((RF_W, BB_W) if name in RF_PAIRS else (BB_W,)):
                need = width / 2 + RR.CLEAR
                why = []
                ok = lambda p, q: _clear_of(copper, net, p, q, need, why) and _keep_free(R, L, p, q)
                # the stubs: NECK_L straight out of a narrow pad, along its axis (a coupler's own copper
                # ends inside its pads and is not in the way of a stub out of one)
                stubbed = getattr(R, "stubbed", set())
                own = [c for c in copper if not (c[4].startswith("copper ") and c[4].split()[1] in (a[0], b[0]))]

                def stub_of(key, pk):
                    """The run out of the pad: the fan band's depth at a fine pin if that is clear, else
                    the short neck; None for a wide pad."""
                    for run in ((PIN_RUN, 0.9, NECK_L) if fine_pin(pads, key) else (None,)):
                        n = neck(pads, key, run)
                        if n is None:
                            return None, pk
                        if key in stubbed or (_clear_of(own, net, pk, n[0], need, why) and _keep_free(R, L, pk, n[0])):
                            return n, n[0]
                    return False, pk
                na, qa = stub_of(a, pa)
                nb, qb = stub_of(b, pb)
                stubs = [(pa, qa, a[0])] if na and a not in stubbed else []
                stubs += [(pb, qb, b[0])] if nb and b not in stubbed else []
                if na is False or nb is False:
                    pts = None
                    continue
                pts = None
                if ok(qa, qb):
                    pts = [qa, qb]
                else:
                    ua = (qa[0] - pa[0], qa[1] - pa[1]) if na else None
                    ub = (qb[0] - pb[0], qb[1] - pb[1]) if nb else None
                    nb_pins = sum(1 for k in pads.xy if k[0] == b[0])
                    na_pins = sum(1 for k in pads.xy if k[0] == a[0])
                    for c in _corners(qa, qb, ua, ub, nb_pins >= na_pins):
                        why = []
                        if ok(qa, c) and ok(c, qb):
                            pts = [qa, c, qb]
                            break
                if pts is not None:
                    break
            if pts is None:
                left.append("%s: %s.%s -> %s.%s (%s)" % (name, a[0], a[1], b[0], b[1], ", ".join(sorted(set(why))[:6])))
                continue
            for p, q, _ in stubs:
                R.track(net, L, p, q, min(width, NECK_W) if name in RF_PAIRS else BB_W)   # a pin's own width out of it
            R.polyline(net, L, pts, width)
            laid += 1
        if name in LO_PAIRS:
            laid += choke_stubs(R, pads, chain, left, name)
    return laid, left


def mmcx_necks(R, pads):
    """(Layout agent 10, 2026-11-27; S4's TX2 direct-port model, rf_launch.MMCX_NECK) The planned tap line from each of
    J1003/J1004's pins: its first MMCX_NECK_L mm past the pin pad's edge at MMCX_NECK_W (series L), the rest at the 50 ohm
    RF_W where it clears (else as laid).  Returns the log lines."""
    out = []
    for ref in getattr(_RFL, "MMCX_NECK", ()):
        key = (ref, "1")
        if key not in pads.xy:
            continue
        net, (px, py) = pads.net[key], pads.xy[key]
        segs = [i for i in R.by_net.get(net, []) if R.items[i].what == "track" and R.items[i].seg and R.items[i].seg[0] == 0]
        first = [i for i in segs if any(math.hypot(e[0] - px, e[1] - py) < 0.05 for e in R.items[i].seg[1:3])]
        if len(first) != 1:
            out.append("%s: no single planned line from the pin (%d)" % (ref, len(first)))
            continue
        L, a, b, w = R.items[first[0]].seg
        if math.hypot(a[0] - px, a[1] - py) > 0.05:
            a, b = b, a
        ln = math.hypot(b[0] - a[0], b[1] - a[1])
        r1 = _RFL.MMCX_PAD_OD / 2 + _RFL.MMCX_NECK_L
        if ln <= r1 + 0.05:
            out.append("%s: its first segment (%.2f mm) is shorter than the neck" % (ref, ln))
            continue
        q = (a[0] + (b[0] - a[0]) * r1 / ln, a[1] + (b[1] - a[1]) * r1 / ln)
        R._kill(first[0])
        R.track(net, L, a, q, _RFL.MMCX_NECK_W)
        R.items[-1].routed = False
        # the rest at RF_W where it clears exactly
        box = (min(q[0], b[0]) - 2, min(q[1], b[1]) - 2, max(q[0], b[0]) + 2, max(q[1], b[1]) + 2)
        why = []
        wide = _clear_of(local_copper(R, L, box), net, q, b, RF_W / 2 + RR.CLEAR, why) and _keep_free(R, L, q, b)
        R.track(net, L, q, b, RF_W if wide else w)
        R.items[-1].routed = False
        others = [i for i in segs if i != first[0] and R.items[i].what == "track" and R.items[i].seg]
        nw = 0
        for i in others:
            L2, a2, b2, w2 = R.items[i].seg
            box = (min(a2[0], b2[0]) - 2, min(a2[1], b2[1]) - 2, max(a2[0], b2[0]) + 2, max(a2[1], b2[1]) + 2)
            if w2 < RF_W and _clear_of(local_copper(R, L2, box), net, a2, b2, RF_W / 2 + RR.CLEAR, []) and \
                    _keep_free(R, L2, a2, b2):
                R._kill(i)
                R.track(net, L2, a2, b2, RF_W)
                nw += 1
        out.append("%s: a %.2f mm neck %.2f mm from the pin's centre, then %.2f mm (%d more segments widened to 50 ohm)%s"
                   % (ref, _RFL.MMCX_NECK_W, r1, RF_W if wide else w, nw, "" if wide else " (" + ", ".join(why[:2]) + ")"))
    return out


def choke_stubs(R, pads, chain, left, name):
    """Each LO leg's pull-up choke (gen/placement.lo_blocks stands it beside its leg's
    synthesizer-side block, outboard): a straight stub from its pad to that block's pad, laid
    with the leg so both legs carry the same stub."""
    n = 0
    for key in chain:
        net = pads.net[key]
        for other in pads.of[net]:
            if other[0][0] != "L" or other in chain:
                continue
            near = min((k for k in chain if pads.net[k] == net), key=lambda k: math.hypot(pads.xy[k][0] - pads.xy[other][0],
                                                                                       pads.xy[k][1] - pads.xy[other][1]))
            if near != key:
                continue
            a, b = pads.xy[other], pads.xy[key]
            box = (min(a[0], b[0]) - 3, min(a[1], b[1]) - 3, max(a[0], b[0]) + 3, max(a[1], b[1]) + 3)
            why = []
            if _clear_of(local_copper(R, 0, box), net, a, b, CHOKE_W / 2 + RR.CLEAR, why) and _keep_free(R, 0, a, b):
                R.track(net, 0, a, b, CHOKE_W)
                n += 1
            else:
                left.append("%s: the choke %s.%s -> %s.%s (%s)" % (name, other[0], other[1], key[0], key[1], ", ".join(sorted(set(why)))))
    return n


CHOKE_W = 0.25                         # an LO pull-up choke's stub to its line


# ---------------------------------------------------------------------------------------------
# the supply pours on In2 (board mm), each a polygon; a via of the net inside it joins it
import outline as _O
_W, _CS, _SS, (_TX0, _TX1, _TY) = _O.W, _O.COLD_SLOT_Y, _O.SMA_SLOT_Y, _O.TONGUE
_ST = _O.STRIP                                                          # rev B: the GNSS strip below the cold slot
_BR = next(br for br in _O.COLD_BRIDGES if br[1] - br[0] > 10)          # the centre bridge
_UX = PL.ANCHORS["U410"][0]                                              # the rail monitor (the +3V3 pour's notch)
IN2_POURS = {
    # The supplies' pours on In2, each where its loads are (one polygon a net: routing.PLANES).  The centre column
    # between the two filter banks is left to the ground fill: the pMCU's lines run north-south there (the first
    # route on the T-shaped board failed about 40 of them with In2 there all pour).
    # +3V3: the tongue and the cold end's strip, with a notch in front of the centre bridge for the nets crossing it
    # rev B (2026-11-24): and a notch round the rail monitor U410's sense pins (B.Cu): a box over its south and east
    # pins (from 0.4 mm left of its centre to 3.4 mm right, from y 16.9) opening into a 2.5 mm channel along the pour's
    # south edge from the centre bridge's notch to 6 mm right of it, past the RF shunt R495.  With In2 all pour there, the sense lines had B.Cu alone
    # under U410, where the LDOs above leave few via spots, and +3V3_RF or +3V3_PLL was walled in at U410's pins in
    # most routes.  The +3V3 vias of U410's VS pins, C490 and the LDOs' inputs stay in the pour.
    # DroneChirp-ECP5: the cold end's strip only (the pod's tongue, y 0-13, is the digital region's SerDes corridor and test
    # points here; the digital region's +3V3 is its In3 pour, DIG_POURS)
    "+3V3": [(0.5, _TY + 0.5), (_W - 0.5, _TY + 0.5), (_W - 0.5, _CS - 0.5)]
            + ([(_UX + 6.0, _CS - 0.5), (_UX + 6.0, _CS - 3.0), (_UX + 3.4, _CS - 3.0), (_UX + 3.4, 16.9), (_UX - 0.4, 16.9),
                (_UX - 0.4, _CS - 3.0), (_BR[1] + 1.0, _CS - 3.0)] if os.environ.get("DRONECHIRP_U410_NOTCH", "1") == "1" else
               [(_BR[1] + 1.0, _CS - 0.5)])
            + [(_BR[1] + 1.0, _TY + 1.5), (_BR[0] - 1.0, _TY + 1.5), (_BR[0] - 1.0, _CS - 0.5),
               (0.5, _CS - 0.5)],
    # +2V5_CML: the flip-flops, their feeds and gates, the fanout: a band under the cold slot, notched at the bridge's exit
    # rev B (2026-11-24): a block under each flip-flop and its legs (y 59.6-67), joined by a bar under the fanout, and a
    # 3 mm stem from the lane-1 bridge (x 62-69) down beside lane 1's cans.  The centre of the row (x 30-50, y < 65.8)
    # and the whole strip are In2 ground: the GNSS chains' exits to the samplers' D pins and the fanout's Q0 and Q2 run
    # there on In2.  (The first rev B pour was a full-width band from y 53.5 with its stem up the strip's middle: every
    # sampler-row In2 crossing and the centre bridge's In2 lanes were shut.)
    "+2V5_CML": [(63.0, _CS + 0.0), (66.0, _CS + 0.0), (66.0, 59.6), (_W - 0.5, 59.6), (_W - 0.5, 67.0), (0.5, 67.0),
                 (0.5, 59.6), (30.0, 59.6), (30.0, 65.8), (50.0, 65.8), (50.0, 59.6), (63.0, 59.6)],
    # +3V3_PLL: under the PLL
    "+3V3_PLL": [(_W / 2 - 6.0, _CS + _ST + 17.0), (_W / 2 + 6.0, _CS + _ST + 17.0), (_W / 2 + 6.0, _CS + _ST + 29.0),
                 (_W / 2 - 6.0, _CS + _ST + 29.0)],
    # +3V3_RF: the detectors, attenuators and amplifier options, across the far end of the zone
    "+3V3_RF": [(0.5, _SS - 25.0), (_W - 0.5, _SS - 25.0), (_W - 0.5, _SS - 0.8), (0.5, _SS - 0.8)],
}
if os.environ.get("DRONECHIRP_RF_NOTCH", "1") == "1":
    # rev B (2026-11-24): +3V3_RF's pour stops short of the centre column below the pMCU (x 29-51, to 6 mm above the SMA
    # slot), a U round the notch: its loads there are none, and the pMCU's lines south (the detectors' and attenuators'
    # lines, the SWD header, the ADC dividers) had no In2 to leave by, the pour's edge cutting across the pMCU's pins
    IN2_POURS["+3V3_RF"] = [(0.5, _SS - 25.0), (29.0, _SS - 25.0), (29.0, _SS - 6.0), (51.0, _SS - 6.0),
                            (51.0, _SS - 25.0), (_W - 0.5, _SS - 25.0), (_W - 0.5, _SS - 0.8), (0.5, _SS - 0.8)]
# A second +3V3 pour in the centre column (the heater gates, the op-amp, the pMCU and its parts) was tried on
# 2026-11-24 and is off: side by side on one placement, the first pass left 52 nets in pieces with it and 44 without,
# the pMCU's own lines having no In2 under it to leave by.  DRONECHIRP_3V3_CENTRE=1 brings it back for a trial.
IN2_EXTRA = {"+3V3": [[(32.5, 93.0), (47.5, 93.0), (47.5, _SS - 25.5), (32.5, _SS - 25.5)]]} \
    if os.environ.get("DRONECHIRP_3V3_CENTRE", "0") == "1" else {}
if os.environ.get("DRONECHIRP_NO_BAR", "0") == "1":
    # trial: no +2V5_CML bar under the fanout; the two blocks are separate pours the router joins, and In2 is ground
    # across the middle of the flip-flop row for the north-south lines
    IN2_POURS["+2V5_CML"] = [(63.0, _CS), (66.0, _CS), (66.0, 59.6), (_W - 0.5, 59.6), (_W - 0.5, 67.0), (50.0, 67.0),
                             (50.0, 59.6), (63.0, 59.6)]
    IN2_EXTRA["+2V5_CML"] = [[(0.5, 59.6), (30.0, 59.6), (30.0, 67.0), (0.5, 67.0)]]


# DroneChirp-ECP5 (coordinator, for the thermal design, 2026-11-25): no In2, In3 or In4 fill across the slots' bridges
# (gen/outline.COLD_BRIDGES, SMA_BRIDGES): only In1, the F.Cu lines' reference, crosses whole.  A rule area without
# fills on those three layers over each bridge and the slot's width either side of it (y), tracks and vias allowed (the
# planned supply runs across the centre bridge, and whatever the router lays there, stay).
# (Layout agent 8's long-nets helper, 2026-11-27, the coordinator's part B: the thermal design restored) F.Cu and B.Cu
# too: the routed boards' GND fills covered 50-90 % of every bridge there (build/la8/long/bridges_c4s1.txt), which
# sim/thermal.py's tables never had.  On the SMA bridges F.Cu keeps each jack line's designed grounded-coplanar band
# (its gap, the fill beside it and its fence vias: BRIDGE_CPWG_HALF either side of the line); only beyond it is cut.
# DRONECHIRP_BRIDGE_FB=0: the old three layers.
BRIDGE_FB = os.environ.get("DRONECHIRP_BRIDGE_FB", "1") == "1"
# (Layout agent 10, 2026-11-27) on 8 layers every inner layer but In1 (In2-In6: the width step, In3 cut; HANDOFF 16.2)
BRIDGE_LAYERS = ST.pcb_layers((["F.Cu"] if BRIDGE_FB else []) + [n for n in ST.INNER if n != "In1.Cu"]
                              + (["B.Cu"] if BRIDGE_FB else []))
BRIDGE_CPWG_HALF = FENCE_OFF + 0.225 + 0.15    # the fence vias' outer edge and a 0.15 mm neck of fill beyond them


def bridge_rects():
    out = []
    for y0, bridges in ((_O.COLD_SLOT_Y, _O.COLD_BRIDGES), (_O.SMA_SLOT_Y, _O.SMA_BRIDGES)):
        for x0, x1 in bridges:
            out.append((x0, y0 - _O.SLOT_W, x1, y0 + 2 * _O.SLOT_W))
    return out


def bridge_void_rects(layer):
    """The no-fill rectangles on `layer`: each bridge's rect, less the jack line's CPWG band on the SMA bridges' F.Cu."""
    out = []
    for (x0, y0, x1, y1) in bridge_rects():
        sma = y0 > _O.COLD_SLOT_Y + _O.SLOT_W
        lines = [x for x in _O.SMA_X.values() if x0 < x < x1] if sma else []
        if layer == pcbnew.F_Cu and lines:
            xs = [x0] + [v for x in sorted(lines) for v in (x - BRIDGE_CPWG_HALF, x + BRIDGE_CPWG_HALF)] + [x1]
            out += [(a, y0, b, y1) for a, b in zip(xs[0::2], xs[1::2]) if b - a > 0.05]
        else:
            out.append((x0, y0, x1, y1))
    return out


def bridge_voids(R):
    n = 0
    for layer in BRIDGE_LAYERS:
        for (x0, y0, x1, y1) in bridge_void_rects(layer):
            R.void(layer, [(x0, y0), (x1, y0), (x1, y1), (x0, y1)], name="bridge %.1f-%.1f" % (x0, x1))
            n += 1
    return n


def _clip_voids(poly, layer):
    """The router's outline of a pour on `layer`: the bridges' voids cut out as holes (routing.Holed), so no via is taken
    as joined to fill the rule area removes.  (The KiCad zone keeps its outline: the rule area cuts its fill.)"""
    if layer not in BRIDGE_LAYERS:
        return poly
    xs, ys = [q[0] for q in poly], [q[1] for q in poly]
    holes = [[(x0, y0), (x1, y0), (x1, y1), (x0, y1)] for (x0, y0, x1, y1) in bridge_void_rects(layer)
             if x0 < max(xs) and x1 > min(xs) and y0 < max(ys) and y1 > min(ys)]
    if not holes:
        return poly
    out = RT.Holed(poly, list(getattr(poly, "holes", None) or []) + holes, getattr(poly, "margin", RT.PLANE_MARGIN))
    out.zone_holes = list(getattr(poly, "holes", None) or [])
    return out


# (Layout agent 8's long-nets helper, 2026-11-27, the coordinator's part B) slot-crossing signals on F.Cu or In2 only,
# beside In1's whole reference: over each bridge's rect (In4 is cut there) B.Cu and In3 are kept out of every search laid
# after the power stages, so the planned supply feeds keep their layers.  Vias stay allowed.  DRONECHIRP_BRIDGE_LAYERS=0:
# off.
BRIDGE_SIG_RULE = os.environ.get("DRONECHIRP_BRIDGE_LAYERS", "1") == "1"


def bridge_signal_layers(R):
    if not BRIDGE_SIG_RULE:
        return 0
    n = 0
    off = [i for i, L in enumerate(RT.LAYERS) if L not in (pcbnew.F_Cu, pcbnew.In2_Cu)]   # 6 layers: 2 B.Cu, 3 In3
    for y0, bridges in ((_O.COLD_SLOT_Y, _O.COLD_BRIDGES), (_O.SMA_SLOT_Y, _O.SMA_BRIDGES)):
        for x0, x1 in bridges:                             # the crossing itself: the slot's span and 0.5 mm, no pads there
            R.keepout(x0, y0 - 0.5, x1, y0 + _O.SLOT_W + 0.5, off, via=False)
            n += 1
    return n


def supply_pours(R, dig=()):
    """The pod's In2 pours, and DroneChirp-ECP5's digital-region pours (dig_pours: (net, layer, polygon, priority,
    clearance, min width, connection) each).  Every polygon of a net is a pour of its own (routing.PLANE_GROUP), joined
    to the others by the router."""
    # (Layout agent 11's long-nets helper) DRONECHIRP_RAILS_PLANNED: gen/in4_plan.json's polygons in place of IN2_POURS'
    # entry for each rail the table names (gen/railplan.py)
    planned_ = RP.rails(R.pads) if RP.ON else set()
    pours = [(net, _PL(ST.POUR_ZONE), p, 2 if "PLL" in net else 1, 0.2, 0.25, "thermal")   # (8 layers: In4)
             for net, poly in IN2_POURS.items() if net not in planned_ for p in [poly] + IN2_EXTRA.get(net, [])]
    pours += (RP.pours(R.pads, ST.pcb_layer) if RP.ON else []) + list(dig)
    pours = [(net, layer, _clip_voids(poly, layer)) + tuple(rest) for net, layer, poly, *rest in pours]
    RT.PLANES.clear()
    RT.PLANES["GND"] = None
    RT.PLANE_GROUP.clear()
    R.__dict__.pop("_onpl", None)                 # (routing.Router.planes_of: the vias' pours, remembered)
    for net, layer, poly, pri, clr, mw, conn in pours:
        polys = RT.PLANES.setdefault(net, [])
        gid = len(polys)
        polys.append(poly)                        # the real outlines: routing.inside_margin keeps off their edges
        RT.PLANE_GROUP.setdefault(net, []).append(gid)
        R.zone(net, layer, poly, priority=pri, clearance=clr, min_width=mw, item=True, connect=conn,
               name="%s %s%s" % (net, R.board.GetLayerName(layer), " %d" % gid if gid else ""), block_vias=False,
               pour=gid + 1)
    return [n for n in RT.PLANES if n != "GND"]


# The RF launches' voids (Prompt 32: "make sure that all 5-6 GHz connectors have proper capacitance and
# inductance in the gerbers").  Measured in build 36's gerbers: the SMA centre pins' rings were gone from the
# inner layers (Prompt 31) but the planes came to 0.90 mm of the pin, a 1.8 mm antipad, because the DRC rule
# meant to hold them off never matched; and the 2.0 mm top pad sat over In1 at 0.21 mm (about 0.4 pF).  A
# rule area that forbids copper fill is explicit and lands in the gerbers whatever the DRC engine thinks:
#   - each 5.8 GHz SMA: a circle of LAUNCH_R round the centre pin on In1, In2 and B.Cu.  The coax through
#     the board is then 60/sqrt(4.4) ln(4.4/1.3) = 35 ohm over 1.6 mm (0.065 lambda): |Gamma| about 0.15,
#     14-16 dB return loss, 0.1 dB; the ground legs' pads (inner edge 2.5 mm from the centre) cap the radius;
#   - the 5.8 GHz U.FL taps' centre pads and the ADL5611s' 1.3 x 0.9 mm RF pads: In1 relieved under the pad
#     with VOID_MARGIN round it, so the pad sees In2 at 1.3 mm instead of In1 at 0.21 (0.04 pF for 0.2;
#     "ground relief", ADI's own evaluation boards).  Not the 0402 blocks (0.03 pF), the balun or the
#     couplers' 0.29 mm pads.
from rf_launch import LAUNCH_SMAS, LAUNCH_R, LAUNCH_PAD_OD, LAUNCH_CLEAR, RELIEF_PADS, VOID_MARGIN   # shared with tools/launch_check.py
import rf_launch as _RFL


def rf_voids(R, pads):
    """Rule areas (no copper fill) round the SMA launches on the inner and back layers (LAUNCH_R), round the
    centre pad on the top layer (LAUNCH_PAD_OD / 2 + LAUNCH_CLEAR, the pour's clearance to the pad, which the
    launch's capacitance is mostly made of), and under the RF pads on In1 (above).  Returns the count."""
    import math
    n = 0
    for ref in LAUNCH_SMAS:
        if (ref, "1") not in pads.xy:
            continue
        cx, cy = pads.xy[(ref, "1")]
        pts = [(cx + LAUNCH_R * math.cos(2 * math.pi * k / 48), cy + LAUNCH_R * math.sin(2 * math.pi * k / 48)) for k in range(48)]
        for layer in ST.pcb_layers(ST.CU[1:]):   # (ECP5: every inner layer and B.Cu; 8 layers In1-In6)
            R.void(layer, pts, name="launch %s" % ref)
            n += 1
        if LAUNCH_CLEAR > 0.25:                      # the top pour kept off the centre pad (docs/LAUNCH.md section 5)
            r = LAUNCH_PAD_OD / 2 + LAUNCH_CLEAR
            pts = [(cx + r * math.cos(2 * math.pi * k / 48), cy + r * math.sin(2 * math.pi * k / 48)) for k in range(48)]
            R.void(pcbnew.F_Cu, pts, name="launch %s top" % ref)
            n += 1
    # (Layout agent 10, 2026-11-27) the MMCX jacks' voids (rf_launch.MMCX_VOIDS: S4's model, the coordinator's decision)
    for ref in getattr(_RFL, "MMCX_VOIDS", ()):
        if (ref, "1") not in pads.xy:
            continue
        cx, cy = pads.xy[(ref, "1")]
        for r_, layers in ((_RFL.MMCX_VOID_R, ST.pcb_layers(ST.CU[1:])), (_RFL.MMCX_F_CLEAR, (pcbnew.F_Cu,))):
            pts = [(cx + r_ * math.cos(2 * math.pi * k / 48), cy + r_ * math.sin(2 * math.pi * k / 48)) for k in range(48)]
            for layer in layers:
                R.void(layer, pts, name="mmcx %s" % ref)
                n += 1
    for ref, num in RELIEF_PADS:
        if (ref, num) not in pads.xy:
            continue
        cx, cy = pads.xy[(ref, num)]
        w, h = pads.size[(ref, num)] if hasattr(pads, "size") and (ref, num) in pads.size else (1.3, 1.0)
        hw, hh = w / 2 + VOID_MARGIN, h / 2 + VOID_MARGIN
        R.void(pcbnew.In1_Cu, [(cx - hw, cy - hh), (cx + hw, cy - hh), (cx + hw, cy + hh), (cx - hw, cy + hh)], name="relief %s.%s" % (ref, num))
        n += 1
    print("copper: %d RF launch voids (rule areas without copper fill)" % n, flush=True)
    return n


def drop_orphan_pours(R):
    """(E9, agent 23f, 2026-12-18) A supply pour that no copper of its net reaches when the copper is done (no via or
    through-hole pad of the net in it, no track of the net on its layer touching it) is taken off the board: its fill
    would be an island KiCad keeps and its DRC reports (isolated_copper).  rp18's plan: in4_plan_v6's RF-A-3
    (+3V3_RF, In4), whose jumper to RF-A was walled in and whose one pad, C1437.1 on B.Cu, got no via down.  After the
    router, so no route changes; the pour's net stays as open as it was."""
    tracks = list(R.board.GetTracks())
    pads = [p for fp in R.board.GetFootprints() for p in fp.Pads()]
    gone = []
    for z in list(R.board.Zones()):
        if z.GetIsRuleArea() or z.GetNetname() in ("", "GND"):
            continue
        ol, code, layer = z.Outline(), z.GetNetCode(), z.GetLayer()
        def inside(p, acc):
            return ol.Contains(p, -1, acc)
        hit = False
        for t in tracks:
            if t.GetNetCode() != code:
                continue
            if t.GetClass() == "PCB_VIA":
                hit = inside(t.GetPosition(), t.GetWidth(layer) // 2)
            elif t.GetLayer() == layer:
                a, b = t.GetStart(), t.GetEnd()
                n = max(1, int(pcbnew.ToMM((b - a).EuclideanNorm()) / 0.1))
                hit = any(inside(pcbnew.VECTOR2I(a.x + (b.x - a.x) * k // n, a.y + (b.y - a.y) * k // n), t.GetWidth() // 2)
                          for k in range(n + 1))
            if hit:
                break
        if not hit:
            for p in pads:
                if p.GetNetCode() == code and p.IsOnLayer(layer) and inside(p.GetPosition(), max(p.GetSizeX(), p.GetSizeY()) // 2):
                    hit = True
                    break
        if not hit:
            gone.append("%s (%s)" % (z.GetZoneName(), R.board.GetLayerName(layer)))
            R.board.Remove(z)
            R.__dict__.setdefault("_dropped_zones", []).append(z)     # held: a removed item must stay referenced
    print("copper: POURS DROPPED, no copper of their net reaches them: %s" % (", ".join(gone) if gone else "none"),
          flush=True)


def ground_fills(R):
    """GND on In1 (solid) and as fills on F.Cu, In2 and B.Cu, filled last by gen/board.py.

    The top, In1 and In2 ground joins every pad SOLIDLY (Prompt 32, from the SyzygyRadioBoard checklist): a
    thermal relief's four spokes are inductors at 5.8 GHz, and the balun's ground pad, the ESD shunts, the
    49.9 ohm loads, the LNA's ground pins and the SMAs' legs all return RF through them.  Reflow does not
    care; the one part soldered at home, the socket on the back, keeps thermal reliefs on every layer by its
    own pads' setting (gen/footprints.rpi_socket), and the back fill stays thermal."""
    W, H = PL.BOARD["w"], PL.BOARD["h"]
    whole = [(0, _O.DIG_Y0), (W, _O.DIG_Y0), (W, H), (0, H)]       # DroneChirp-ECP5: from the digital region's top edge
    R.zone("GND", pcbnew.In1_Cu, whole, priority=0, clearance=0.2, min_width=0.2, item=False, name="GND plane", connect="solid")
    # DroneChirp-ECP5: In4, the second solid ground (under In3, over B.Cu), and In3's fill (the In2 RF crossings' lower
    # reference in the RF block, 0.2028 mm below them)
    if ST.L8:
        # (Layout agent 10, 2026-11-27, P31) JLC08161H-7628: In3 and In6 solid planes (In2's lower reference, B's), In4
        # (the supplies' split plane) and In5 (signals) GND fills round their copper
        R.zone("GND", pcbnew.In6_Cu, whole, priority=0, clearance=0.2, min_width=0.2, item=False, name="GND plane In6", connect="solid")
        R.zone("GND", pcbnew.In3_Cu, whole, priority=0, clearance=0.2, min_width=0.2, item=False, name="GND plane In3", connect="solid")
        R.zone("GND", pcbnew.In5_Cu, whole, priority=0, clearance=0.2, min_width=0.25, item=False, name="GND In5", connect="solid")
        R.zone("GND", pcbnew.In4_Cu, whole, priority=0, clearance=0.2, min_width=0.25, item=False, name="GND In4", connect="solid")
    else:
        R.zone("GND", pcbnew.In4_Cu, whole, priority=0, clearance=0.2, min_width=0.2, item=False, name="GND plane In4", connect="solid")
        R.zone("GND", pcbnew.In3_Cu, whole, priority=0, clearance=0.2, min_width=0.25, item=False, name="GND In3", connect="solid")
    R.zone("GND", pcbnew.In2_Cu, whole, priority=0, clearance=0.2, min_width=0.25, item=False, name="GND In2", connect="solid")
    R.zone("GND", pcbnew.F_Cu, whole, priority=0, clearance=0.2, min_width=0.25, item=False, name="GND top", connect="solid")
    R.zone("GND", pcbnew.B_Cu, whole, priority=0, clearance=0.2, min_width=0.25, item=False, name="GND bottom")


# ---------------------------------------------------------------------------------------------
# exact geometry for the planned lines (a grid judges a line at any angle only to within its pitch)
def local_copper(R, L_, box):
    """The copper on grid layer L_ (pads as their bounding boxes, tracks, vias) inside `box`
    (board mm), for exact clearance checks of planned lines: [(net, kind, shape, bbox, what)].
    Zones are left out: a fill backs off round whatever is laid in it."""
    lid = RT.LAYERS[L_]
    bx0, by0, bx1, by1 = box
    out = []

    def bbox(x0, y0, x1, y1):
        return (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))

    def near(b):
        return b[0] <= bx1 and b[2] >= bx0 and b[1] <= by1 and b[3] >= by0

    for fp in R.board.GetFootprints():
        bars = RT.ring_bars(fp, R.B)
        for p in fp.Pads():
            if not p.IsOnLayer(lid):
                continue
            if bars is not None:                       # a shield can's ring: its four bars, not its bounding box
                for b in bars:
                    if near(b):
                        out.append((p.GetNetname(), "rect", b, b, "%s.%s" % (fp.GetReference(), p.GetNumber())))
                continue
            bb = p.GetBoundingBox()
            x0, y0 = R.B(pcbnew.VECTOR2I(bb.GetX(), bb.GetY()))
            x1, y1 = R.B(pcbnew.VECTOR2I(bb.GetRight(), bb.GetBottom()))
            b = bbox(x0, y0, x1, y1)
            if near(b):
                out.append((p.GetNetname(), "rect", b, b, "%s.%s" % (fp.GetReference(), p.GetNumber())))
        for it in fp.GraphicalItems():
            if it.GetClass() == "PCB_SHAPE" and it.GetLayer() == lid and it.GetShape() == pcbnew.SHAPE_T_SEGMENT:
                a, c = R.B(it.GetStart()), R.B(it.GetEnd())
                hw = pcbnew.ToMM(it.GetWidth()) / 2
                b = (min(a[0], c[0]) - hw, min(a[1], c[1]) - hw, max(a[0], c[0]) + hw, max(a[1], c[1]) + hw)
                if near(b):
                    for net, p0, p1 in RT.copper_split(fp, a, c, R.B):
                        bb2 = (min(p0[0], p1[0]) - hw, min(p0[1], p1[1]) - hw, max(p0[0], p1[0]) + hw, max(p0[1], p1[1]) + hw)
                        out.append((net, "seg", (p0, p1, hw), bb2, "copper " + fp.GetReference()))
    for t in R.board.GetTracks():
        if t.GetClass() == "PCB_VIA":
            x, y = R.B(t.GetPosition())
            r = pcbnew.ToMM(t.GetWidth(lid)) / 2
            b = (x - r, y - r, x + r, y + r)
            if near(b):
                out.append((t.GetNetname(), "disc", (x, y, r), b, "via"))
        elif t.GetLayer() == lid:
            a, c = R.B(t.GetStart()), R.B(t.GetEnd())
            hw = pcbnew.ToMM(t.GetWidth()) / 2
            b = (min(a[0], c[0]) - hw, min(a[1], c[1]) - hw, max(a[0], c[0]) + hw, max(a[1], c[1]) + hw)
            if near(b):
                out.append((t.GetNetname(), "seg", (a, c, hw), b, "track"))
    return out


def _clear_of(copper, net, a, b, need, why=None):
    """Is the segment a-b (its centre line) at least `need` from every copper of another
    net in `copper` (local_copper())?  `why`: a list to collect what is in the way."""
    sx0, sy0 = min(a[0], b[0]) - need, min(a[1], b[1]) - need
    sx1, sy1 = max(a[0], b[0]) + need, max(a[1], b[1]) + need
    for n, kind, sh, bb, what in copper:
        if n == net or bb[0] > sx1 or bb[2] < sx0 or bb[1] > sy1 or bb[3] < sy0:
            continue
        if kind == "disc":
            d = _pt_seg((sh[0], sh[1]), a, b) - sh[2]
        elif kind == "seg":
            d = _seg_seg(a, b, sh[0], sh[1]) - sh[2]
        else:
            pts = [(sh[0], sh[1]), (sh[2], sh[1]), (sh[2], sh[3]), (sh[0], sh[3])]
            if RT.point_in_poly(a[0], a[1], pts) or RT.point_in_poly(b[0], b[1], pts):
                d = 0.0
            else:
                d = min(_seg_seg(a, b, pts[i - 1], pts[i]) for i in range(len(pts)))
        if d < need:
            if why is None:
                return False
            why.append("%s %s" % (what, n.split("/")[-1]))
    return not why


def _keep_free(R, L, a, b):
    kl = R.g.keep[L]
    return not any(kl[k] for k in R.g.shape_cells(("seg", a[0], a[1], b[0], b[1], 0.0), RR.PITCH * 0.51))


def _via_free(R, copper, net, x, y, r=None):
    """A via of `net` at (x, y): clear of other nets' copper on every layer (exact), and
    where the grid allows a drill (not too near another) inside the board.  r: the via's radius (RT.VIA's)."""
    if not (R.g.x0 + 1.0 <= x < R.g.x0 + R.g.w - 1.0 and R.g.y0 + 1.0 <= y < R.g.y0 + R.g.h - 1.0):
        return False
    k = R.g.k(x, y)
    if R.g.novia[k]:
        return False
    if not in2_via_ok(R, net, x, y, r):           # (layout agent 5: the In2 lines' via ban by via size, GND exempt)
        return False
    if net == "GND" and not gnd_halo_ok(R, x, y):  # (the gates helper: never inside a fast via's hole, gen/fastvia.py)
        return False
    need = (r if r is not None else RT.VIA[0] / 2) + RR.CLEAR
    # (layout agent 8, 2026-11-27) and the hole-to-hole rule, exactly, from every via of any net: the novia cell above is
    # the candidate's nearest, and an off-grid spot 0.49 mm from a 0.25 mm via passed it (gen/holes.py)
    if HOLE_EXACT and not HL.hole_free(copper[0], net, x, y, r if r is not None else RT.VIA[0] / 2):
        return False
    return all(_clear_of(copper[L], net, (x, y), (x, y), need) for L in range(RR.NL))


def _pt_seg(p, a, b):
    return RT.pt_seg(p, a, b)


def _seg_seg(p, q, a, b):
    def side(o, x, y):
        return (x[0] - o[0]) * (y[1] - o[1]) - (x[1] - o[1]) * (y[0] - o[0])
    if side(p, q, a) * side(p, q, b) < 0 and side(a, b, p) * side(a, b, q) < 0:
        return 0.0
    return min(_pt_seg(p, a, b), _pt_seg(q, a, b), _pt_seg(a, p, q), _pt_seg(b, p, q))


# ---------------------------------------------------------------------------------------------
# exposed pads: the ground pins tied into the paddle
def ep_ties(R, pads, width=0.2):
    """From every ground pin of a chip with an exposed pad, a short tie into the paddle: straight
    in past the pad's tip, then to the nearest point 0.3 mm inside the paddle (a corner pin is not
    opposite the paddle, and a straight diagonal from it would graze the pin beside it).  Each tie
    is checked exactly against the other nets' pads; one that does not fit is left to the router
    and named.  Returns (ties, left).

    (E12, agent 23f, 2026-12-18; the coordinator's ep_ties ruling) each tie on its chip's own side: B.Cu for a chip on
    the bottom.  The ties were laid on F.Cu for every chip, and under a B-side chip an F tie touches neither its pin nor
    its paddle (both B-only pads): on rp18's plan the 9 such ties (U105, U107, U410, U411, U1404, U1405) touched only the
    F ground fill and took F room (U1405.15's met R121 on F).  e12's refill test: the 9 ties deleted, or laid on B, change
    no net's pieces; on B each one joins its pin to its paddle.  DRONECHIRP_EP_TIES_SIDE=0 lays them on F as before."""
    n, left = 0, []
    own_side = os.environ.get("DRONECHIRP_EP_TIES_SIDE", "1") == "1"
    for ref, shape in R.ep_shape.items():
        _, cx, cy, hw, hh, ang = shape
        L = pads.layer.get(ref, 0) if own_side else 0     # (E12) the chip's own side: 2 (B.Cu) for a bottom chip
        copper = local_copper(R, L, (cx - 5, cy - 5, cx + 5, cy + 5))
        need = width / 2 + RR.CLEAR
        for (r, num), xy in pads.xy.items():
            if r != ref or pads.net[(r, num)] != "GND":
                continue
            w, h = pads.size[(r, num)]
            if min(w, h) >= 1.5:
                continue                              # the paddle itself
            px, py = xy
            dx, dy = px - cx, py - cy
            if abs(dx) >= abs(dy):
                u = (-1.0 if dx > 0 else 1.0, 0.0)    # inward
                tip = w / 2
            else:
                u = (0.0, -1.0 if dy > 0 else 1.0)
                tip = h / 2
            a = (px + u[0] * (tip + 0.1), py + u[1] * (tip + 0.1))
            tx = min(max(px, cx - hw + 0.3), cx + hw - 0.3)      # a corner pin: clamped to the paddle
            ty = min(max(py, cy - hh + 0.3), cy + hh - 0.3)
            if u[0]:
                tx = cx - hw + 0.3 if u[0] > 0 else cx + hw - 0.3   # the paddle's near edge, 0.3 inside
            else:
                ty = cy - hh + 0.3 if u[1] > 0 else cy + hh - 0.3
            b = (tx, ty)
            if _clear_of(copper, "GND", (px, py), a, need) and _clear_of(copper, "GND", a, b, need):
                R.polyline("GND", L, [(px, py), a, b], width)
                n += 1
            else:
                left.append("%s.%s" % (r, num))
    return n, left


# ---------------------------------------------------------------------------------------------
# the fan-outs (OWLternating Current's gen/routes.py, 2026-10-09)
def is_rail(net):
    return net == "GND" or net.startswith("+") or net.endswith("VBUS")


def span(R, net):
    pts = [R.pads.xy[k] for k in R.pads.of.get(net, [])]
    if len(pts) < 2:
        return 0.0
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return (max(xs) - min(xs)) + (max(ys) - min(ys))


# (layout agent 4, 2026-11-26; the coordinator, from S1b's 3D via model: an F-to-In2 signal via is -17.5 dB at 5 GHz, over
# the -20 dB via spec, by its barrel's stub) the 5 GHz clock legs the router lays: on the outer layers their pads are on,
# F first; a layer change only where a pad is on B (a through via, no stub), never an inner layer.  The legs planned on
# In2 (IN2_FIRST: U103's Q0 and Q2, CLK_SM) are left as they are until S1b's antipad result decides (HANDOFF 11).
# DRONECHIRP_FAST_F=0 turns it off.
FAST_F_ON = os.environ.get("DRONECHIRP_FAST_F", "1") == "1"
FAST_F = {"CLK_FO2_P", "CLK_FO2_N", "FO2_INP", "FO2_INN", "CLK_S0_P", "CLK_S0_N", "CLK_S1_P", "CLK_S1_N", "G0_CK",
          "G0_CKB", "G1_CK", "G1_CKB", "SM_CK", "SM_CKB", "Net-(U201-CLK)", "Net-(U201-CLK_N)", "Net-(U301-CLK)",
          "Net-(U301-CLK_N)", "Net-(U102-RFoutAP)", "Net-(U102-RFoutAM)", "Net-(U103-CLK)", "Net-(U103-CLK_N)"}


def _fast_f(R, net, widths, kw):
    """route_power for a FAST_F leg: F only without vias, else (a pad on B) F and B with through vias, B dearer."""
    sides = set()
    for i in R.by_net.get(net, []):
        it = R.items[i]
        if it.what not in ("track", "via", "copper", "dead") and "." in it.what:
            sides.update(L for L in it.cells if L in (0, 2))
    base = {k: v for k, v in kw.items() if k not in ("layers", "allow_via", "layer_cost")}
    tries = [dict(base, layers=(0,) if 0 in sides or not sides else (2,), allow_via=False)]
    if sides == {0, 2}:
        tries.append(dict(base, layers=(0, 2), allow_via=True, layer_cost={0: 1.0, 2: 3.0}))
    ok = False
    for k, kw2 in enumerate(tries):
        n0 = len(R.failed)
        ok = route_power(R, net, widths, _fast=False, **kw2)
        if ok:
            if k:
                nv = sum(1 for i in R.by_net.get(net, []) if R.items[i].routed and R.items[i].what == "via")
                print("   FAST_F %s: F and B with %d routed through vias (a pad on B)" % (net.split("/")[-1], nv),
                      flush=True)
            break
        if k < len(tries) - 1:
            R.failed = R.failed[:n0]
    return ok


PAIR_CORRIDOR = float(os.environ.get("DRONECHIRP_PAIR_CORRIDOR", "1.0"))


def pair_corridor(R, p_net, reach=PAIR_CORRIDOR):
    """(Layout agent 7, from the clock-skew helper) the grid states within `reach` mm of `p_net`'s tracks (on their
    layers) and vias (on every layer): where a pair's second leg may run first (route_power's hug_of)."""
    g, out = R.g, set()
    full = next((n for n in R.by_net if n.split("/")[-1] == p_net.split("/")[-1]), p_net)
    for i in R.by_net.get(full, []):
        it = R.items[i]
        if it.what == "dead" or not it.seg:
            continue
        if it.seg[0] == "via":
            ring = g._disc(it.seg[1], it.seg[2], reach)
            for L in range(RR.NL):
                out.update(L * g.n + k for k in ring)
            continue
        L, a, b, _ = it.seg
        out.update(L * g.n + k for k in g.shape_cells(("seg", a[0], a[1], b[0], b[1], 0.0), reach))
    return out


IN2_RULE = os.environ.get("DRONECHIRP_IN2_RULE", "1") == "1"   # (layout agent 8: route_power's in2_rule=, below)


def _in2_rule_on(R, nets, margin=4.0):
    """(layout agent 8, 2026-11-27) Keep In2 (grid layer 1) out of the cells within pairs.IN2_KEEP (0.97 mm) of other
    nets' In3 copper (tracks, vias' cells, pads) and pours, round the nets' own copper plus `margin` mm: the In2 rule
    (tools/launch_check.py --in2) against what is laid so far.  Returns the cells it set, for the caller to clear."""
    import pairs as PR
    g = R.g
    xs, ys = [], []
    for n in nets:
        for i in R.by_net.get(n, []):
            b = R._bbox(R.items[i])
            if b:
                xs += [b[0], b[2]]
                ys += [b[1], b[3]]
    if not xs:
        return []
    i0, j0 = g.cell(min(xs) - margin, min(ys) - margin)
    i1, j1 = g.cell(max(xs) + margin, max(ys) + margin)
    box = (max(0, i0), max(0, j0), min(g.nx - 1, i1), min(g.ny - 1, j1))
    m = PR.in2_keep(R, set(nets), box, reach_extra=-PR.offl(1))
    kl = g.keep[1]
    saved = []
    for j in range(box[1], box[3] + 1):
        r0 = j * g.nx
        for k in range(r0 + box[0], r0 + box[2] + 1):
            if m[k] and not kl[k]:
                kl[k] = 1
                saved.append(k)
    return saved


def route_power(R, net, widths, **kw):
    """Join a net's pieces at the first width that fits each, then narrower; the last
    try searches four times as far.  hug_of=NET: the second leg of a pair, drawn along NET's copper (pair_hug; the
    pair-skew helper, 2026-11-26, from the pod)."""
    coupled = kw.pop("coupled", None)
    if coupled and R.unrouted(net) and R.unrouted(coupled) and not R.routed_copper(net) and \
            not R.routed_copper(coupled):
        # (the pair-router helper, from the pod: a coupled pair ripped whole is laid coupled again, both legs at once)
        res = _coupled_one(R, net, coupled, kw.get("layers", (0, 2)), kw.get("layer_cost"), widths)
        if res["ok"]:
            R.failed = [f for f in R.failed if f[0] not in (net, coupled)]
            return True
    if kw.pop("_fast", True) and FAST_F_ON and net.split("/")[-1] in FAST_F:
        return _fast_f(R, net, widths, kw)
    in2_nets = kw.pop("in2_rule", None)
    if in2_nets and IN2_RULE:
        # (layout agent 8, 2026-11-27) an In2 50 ohm leg first with the In2 rule against the copper already laid (no
        # In2 step within pairs.IN2_KEEP of another net's In3 copper, vias included): la7_c2 s2's 15 --in2 failures were
        # Q0_N / Q2 / Q2_N / CLK_SM_P legs laid 0.24-0.31 mm from foreign vias.  If that leaves the net in pieces, its
        # copper is put back and it is routed as before.
        cp, n0 = R.routed_copper(net), len(R.failed)
        saved = _in2_rule_on(R, in2_nets)
        try:
            ok = route_power(R, net, widths, **dict(kw))
        finally:
            for k_ in saved:
                R.g.keep[1][k_] = 0
        print("   in2 rule %s: %s (%d In2 cells kept out)" % (net.split("/")[-1], "whole" if ok else "in pieces, again "
              "without it", len(saved)), flush=True)
        if ok:
            return True
        R.failed = R.failed[:n0]
        R.rip(net)
        R.restore(net, cp)
    ok = False
    hug_of = kw.pop("hug_of", None)
    for k, w in enumerate(widths):
        if hug_of:
            kw["hug"] = pair_hug(R, hug_of, w)
        if k == len(widths) - 1:
            # (router-experiments helper: LONG_CAP, DRONECHIRP_LONG_POP's cap for a long net; 1.5 M otherwise)
            kw = dict(kw, max_pop=min(LONG_CAP.get(net, 1500000), 3 * kw.get("max_pop", 500000)))
            kw.pop("bbox_margin", None)
        n0 = len(R.failed)
        # (layout agent 7, the clock-skew helper's proposal) a pair's second leg first inside a corridor round its first
        # leg's copper (PAIR_CORRIDOR mm), so both take the same layers and via count; then free, as before
        ok = bool(hug_of and PAIR_CORRIDOR > 0) and R.route_net(net, w, corridor=pair_corridor(R, hug_of), **kw)
        if not ok:
            R.failed = R.failed[:n0]
            ok = R.route_net(net, w, **kw)
        if ok:
            R.failed = [f for f in R.failed if f[0] != net]
            break
        if k < len(widths) - 1:
            R.failed = R.failed[:n0]
    return ok


def usb_c_jumper(R, pads, ref="J1201", net_name="USB_DM", pins=("A7", "B7"), gap=0.32, w=0.2):
    """(layout agent 3, 2026-11-26) The USB-C receptacle's two D- pads (A7 and B7, 1.0 mm apart with D+'s B6 between
    them) joined by a short F.Cu jumper just inside the pin row, `gap` past the pads' inner ends, as planned copper:
    left to the router, A7 was walled in by its neighbours' pads, the row's other lines and the ground vias 0.9 mm
    inside it (diag_rp).  D+ (A6, B6) joins over the row's outer side as the router lays it."""
    ka, kb = (ref, pins[0]), (ref, pins[1])
    if ka not in pads.xy or kb not in pads.xy or not R.pads.net.get(ka, "").endswith(net_name):
        return False
    net = R.pads.net[ka]
    if R.pads.net.get(kb) != net:
        return False
    (xa, ya), (xb, yb) = pads.xy[ka], pads.xy[kb]
    if abs(ya - yb) > 0.05:
        return False
    fp = R.board.FindFootprintByReference(ref)
    pad = next(p for p in fp.Pads() if p.GetNumber() == pins[0])
    h = pcbnew.ToMM(max(pad.GetSize().x, pad.GetSize().y)) / 2
    # the row's inner side: away from the footprint's origin (the receptacle's mouth is at the board edge)
    cx_, cy_ = pads.centre.get(ref, (xa, ya))
    sgn = 1.0 if ya > cy_ else -1.0
    yj = ya + sgn * (h + gap)
    R.polyline(net, 0, [(xa, ya), (xa, yj), (xb, yj), (xb, yb)], w)
    print("copper: %s's %s and %s joined by a jumper on F.Cu %.2f mm inside its pin row" % (ref, pins[0], pins[1], gap),
          flush=True)
    return True


def local_first(R, ref, reach=8.0):
    """A chip's short local nets (a feedback resistor, a loop-filter capacitor), routed before
    its fan-out, on the top layer without a via when they can: the fan's vias would otherwise
    wall them in.  Returns how many it joined."""
    n = 0
    done = []
    nets = {R.pads.net[k] for k in R.pads.xy if k[0] == ref}
    for net in sorted((m for m in nets if m), key=lambda m: span(R, m)):
        if is_rail(net) or net.startswith("unconnected") or not R.unrouted(net) or span(R, net) > reach:
            continue
        if PAIR_RE.search(net) or net.split("/")[-1] in PAIR_LEGS:
            # (layout agent 4, 2026-11-26: and the loopbacks' legs, PAIR_LEGS: LOOP1_N, laid alone as U811's
            # local net along y 60, walled LOOP1_P in at U811.19 in every build: la4_diag1's postage stamp)
            # (layout agent 3, 2026-11-26) the USB and MDI pairs as pairs, in the baseband pass: as the FT2232H's local
            # net, USB_DM_F was laid on F.Cu straight across the USB-C's pin row and walled its A7 pad in (diag_rp)
            continue
        n0 = len(R.failed)
        ok = _local_try(R, net)
        if not ok:
            # (layout agent 3, 2026-11-26) a pin boxed in by its neighbours' local lines (U1301.5's VIN_OV under pin 4's
            # line, laid first as the shorter net; U1304's MUX_ILM, U1311's HMUX_SS): each of up to four nets this
            # chip laid nearest the failed pins ripped in turn, the failed net first, then it again; kept only if both
            # end whole, else both put back exactly
            R.failed = R.failed[:n0]
            ok = _local_swap(R, ref, net, done)
            if not ok:
                R.failed = R.failed[:n0]
                ok = route_power(R, net, (BB_W, SIG_W), layer_cost=TOP, bbox_margin=10.0)
        if ok:
            n += 1
            done.append(net)
        else:
            print("   %s: local net %s left in pieces before the fan-out" % (ref, net.split("/")[-1]))
    return n


def _local_try(R, net):
    return R.route_net(net, BB_W, layers=(0,), allow_via=False, max_pop=200000) or \
        R.route_net(net, SIG_W, layers=(0,), allow_via=False, max_pop=200000)


def _local_swap(R, ref, net, done, most=4):
    pins = [R.pads.xy[k] for k in R.pads.xy if k[0] == ref and R.pads.net.get(k) == net]
    if not pins or not done:
        return False

    def dist(m):
        best = 1e9
        for it in R.routed_copper(m):
            if it[0] == "via":
                pts = [(it[1], it[2])]
            else:
                pts = [it[1], it[2]]
            for q in pts:
                for p in pins:
                    best = min(best, math.hypot(q[0] - p[0], q[1] - p[1]))
        return best
    for m in sorted(done, key=dist)[:most]:
        if dist(m) > 2.5:
            break
        saved = R.routed_copper(m)
        n0 = len(R.failed)
        R.rip(m)
        if _local_try(R, net) and _local_try(R, m):
            print("   %s: local net %s joined after %s, ripped and laid again after it" % (
                ref, net.split("/")[-1], m.split("/")[-1]), flush=True)
            return True
        R.rip(net)
        R.rip(m)
        R.restore(m, saved)
        R.failed = R.failed[:n0]
    return False


# a fan's own clearances, exact: track to track, track to via, via to via (0.15 mm
# rule plus 0.02 mm), for a 0.15 mm track and a 0.45 mm via
FAN_TT, FAN_TV, FAN_VV = 0.32, 0.47, 0.62
# DroneChirp-ECP5: in the digital region the fan-outs take 0.3/0.15 mm vias (the BGA escape's, gen/bga.VIA; the rules'
# minimum everywhere, gen/project.LIMITS; ECP5-2ADC-2DAC's signal vias): its 0.4 and 0.5 mm pitch chips (the PHY, the
# FTDI, the muxes) stand among their decoupling, and the first route left a dozen of the PHY's pins with a line and
# no 0.45 mm via spot.  Their pattern clearances for a 0.3 mm via: track to via 0.075 + 0.15 + 0.15 + 0.02, via to via
# 0.3 + 0.15 + 0.02
SMALL_VIA = tuple(float(v) for v in __import__("os").environ.get("DRONECHIRP_SVIA", "0.3,0.15").split(","))   # (ECP5 layout agent 12: DRONECHIRP_SVIA)
FAN_TV_S, FAN_VV_S = 0.395 + (SMALL_VIA[0] - 0.3) / 2, 0.47 + (SMALL_VIA[0] - 0.3)


def fan(R, ref, width=FAN_W, no_fan=(), sides_in=None, layer=None, centre=None, reach=12.0, pin_layer=None):
    """A planned fan-out for a fine-pitch chip: each signal and supply pin a short straight stub,
    then a straight line out to a via of its own, the vias of a side evenly spaced in one
    row or two staggered rows (_fan_pattern), so the lines spread like a fan and none
    crosses another.  The pattern's own clearances are exact; against everything else
    the copper already there decides (exact too: a planned line is at any angle, which a
    grid can only judge to within its pitch); the pattern that serves the most pins is
    drawn, then one for each run of pins it left out.  The router then starts each net
    from its via, with every layer to choose from.  Pins in `no_fan` (the RF ones, which
    must not see a via), ground pins of a chip with a paddle, no-connects and pins whose
    net is already whole are left out.  Returns how many pins it fanned out.

    DroneChirp-ECP5: with `sides_in` ({outward unit: [(place along the side, (x, y), 0, net, name)]}), `layer` and
    `centre`, the same patterns for points that are not a chip's pads: the BGA escapes' ends (exit_fans); `pin_layer`
    {name: layer} draws each one's line on its own layer (a face's ends on all four in one pattern)."""
    fp = next(f for f in R.board.GetFootprints() if f.GetReference() == ref)
    L_ = (2 if fp.GetLayer() == pcbnew.B_Cu else 0) if layer is None else layer
    L0, pin_layer = L_, pin_layer or {}
    xs = [xy for (r, num), xy in R.pads.xy.items() if r == ref]
    cx, cy = centre or (sum(p[0] for p in xs) / len(xs), sum(p[1] for p in xs) / len(xs))
    has_ep = ref in R.ep_refs
    small = cy < _O.TONGUE[2]                         # the digital region: 0.3/0.15 mm vias (SMALL_VIA)
    vsize = SMALL_VIA if small else RT.VIA
    vr = vsize[0] / 2
    tv, vv = (FAN_TV_S, FAN_VV_S) if small else (FAN_TV, FAN_VV)
    sides = {} if sides_in is None else sides_in
    for p in (fp.Pads() if sides_in is None else []):
        net = p.GetNetname()
        num = p.GetNumber()
        if not net or net.startswith("unconnected") or p.GetAttribute() != pcbnew.PAD_ATTRIB_SMD:
            continue
        if (ref, num) in no_fan or (net == "GND" and has_ep):
            continue
        if not R.unrouted(net):
            continue                                  # whole already (local_first, or laid by plan)
        bb = p.GetBoundingBox()
        x0, y0 = R.B(pcbnew.VECTOR2I(bb.GetX(), bb.GetY()))
        x1, y1 = R.B(pcbnew.VECTOR2I(bb.GetRight(), bb.GetBottom()))
        x0, x1, y0, y1 = min(x0, x1), max(x0, x1), min(y0, y1), max(y0, y1)
        if (x1 - x0) >= 1.5 and (y1 - y0) >= 1.5:
            continue                                  # the exposed pad
        px, py = (x0 + x1) / 2, (y0 + y1) / 2
        dx, dy = px - cx, py - cy
        across = abs(dx) > abs(dy)
        if small and abs((x1 - x0) - (y1 - y0)) > 0.05:
            # DroneChirp-ECP5 (the digital placement helper, 2026-11-25): a pad's side from its own long axis, not from
            # its direction from the centre: on the SDRAM's TSOP (two 22 mm pin rows 11.5 mm apart) the 24 pads more
            # than 5.75 mm along from the centre were filed under N and S "sides" of two columns, and none had a fan-out
            across = (x1 - x0) > (y1 - y0)
        if across:
            u, tip = ((1.0 if dx > 0 else -1.0), 0.0), (x1 - x0) / 2
        else:
            u, tip = (0.0, (1.0 if dy > 0 else -1.0)), (y1 - y0) / 2
        t = (-u[1], u[0])                             # along the side
        sides.setdefault(u, []).append(((px - cx) * t[0] + (py - cy) * t[1], (px, py), tip, net, num))
    if sides_in is None:
        allpads = sorted(pcbnew.ToMM(p.GetPosition().x) for p in fp.Pads())
        pitch = min((b - a for a, b in zip(allpads, allpads[1:]) if b - a > 0.2), default=0.5)
    else:
        ss = sorted(q[0] for pins in sides_in.values() for q in pins)
        pitch = min((b - a for a, b in zip(ss, ss[1:]) if b - a > 0.2), default=0.4)
    copper = {}

    def legal(u, pin, vhs, memo):
        """Is this spot (place along the side, depth, straight run) one where the pin's
        stub, line and via are clear of everything already on the board?  Memoised per pin."""
        if vhs in memo:
            return memo[vhs]
        s0, (px, py), tip, net, num = pin
        L_ = pin_layer.get(num, L0)
        t = (-u[1], u[0])
        at = lambda hh, s: (px + u[0] * hh + t[0] * (s - s0), py + u[1] * hh + t[1] * (s - s0))
        a = tip + 0.25
        need = width / 2 + RR.CLEAR
        if "stub" not in memo:
            memo["stub"] = _clear_of(copper[L_], net, at(tip, s0), at(a, s0), need)
        if not memo["stub"]:
            memo[vhs] = False
            return False
        v, h, st = vhs
        if ("st", st) not in memo:
            memo[("st", st)] = _clear_of(copper[L_], net, at(a, s0), at(a + st, s0), need) \
                and _keep_free(R, L_, at(a, s0), at(a + st, s0))
        ok = memo[("st", st)] and _via_free(R, copper, net, *at(h, v), r=vr) and _keep_free(R, L_, at(a + st, s0), at(h, v)) \
            and _clear_of(copper[L_], net, at(a + st, s0), at(h, v), need)
        memo[vhs] = ok
        return ok

    def choose(u, pins):
        """The cheapest pattern for these pins that the board allows for the most of
        them: (pins it cannot serve, pattern, which it serves), or None.  Patterns are
        tried cheapest first and a pattern is abandoned as soon as it fails more pins
        than the best so far, so a side that fits takes a few hundred checks, not a
        million."""
        nonlocal copper
        copper = {L: local_copper(R, L, (cx - reach, cy - reach, cx + reach, cy + reach)) for L in range(RR.NL)}
        memos = [{} for _ in pins]
        best = None
        for pat in _fan_patterns(pins, small):
            geo = _fan_pattern(pins, *pat[1:], tv=tv, vv=vv, lay=[pin_layer.get(q[4], L0) for q in pins])
            if geo is None:
                continue
            fails, ok = 0, []
            for i, vhs in enumerate(geo):
                good = legal(u, pins[i], vhs, memos[i])
                ok.append(good)
                if not good:
                    fails += 1
                    if best is not None and fails >= best[0]:
                        break
            if len(ok) < len(geo):
                continue
            if best is None or fails < best[0]:
                best = (fails, geo, ok)
                if not fails:
                    break
        return best

    def group(u, pins):
        """The cheapest pattern for these pins that the board allows for the most of
        them, drawn; returns the pins it left out."""
        nonlocal copper
        best = choose(u, pins)
        if best is None:
            return list(pins)
        _, geo, ok = best
        t = (-u[1], u[0])
        need = width / 2 + RR.CLEAR
        left = []
        dirty = False                                 # a fallback has drawn off the pattern: re-check what follows
        for pin, (v, h, st), fine in zip(pins, geo, ok):
            s0, (px, py), tip, net, num = pin
            L_ = pin_layer.get(num, L0)
            at = lambda hh, s: (px + u[0] * hh + t[0] * (s - s0), py + u[1] * hh + t[1] * (s - s0))
            a = tip + 0.25
            if dirty:
                # the copper as it is now: channel B's flip-flop drew R_N's fallback via first, then R's pattern via
                # 0.21 mm from it from the stale snapshot (a short)
                copper = {L: local_copper(R, L, (px - 7, py - 7, px + 7, py + 7)) for L in range(RR.NL)}
                if fine:
                    fine = _via_free(R, copper, net, *at(h, v), r=vr) and \
                        _clear_of(copper[L_], net, at(a + st, s0), at(h, v), need)
            if fine:
                # the via on the router's 0.1 mm grid where it is as clear there (2026-11-24): a fan's vias sit at the
                # pins' 0.25/0.75 mm positions, so the gap between two of a row, 1.0 mm apart, was centred between
                # grid lines and no line from the row behind could pass it (the pMCU's inner-row vias)
                vx, vy = at(h, v)
                gx, gy = math.floor(vx / RR.PITCH + 0.5 + 1e-6) * RR.PITCH, math.floor(vy / RR.PITCH + 0.5 + 1e-6) * RR.PITCH
                if (gx, gy) != (vx, vy) and _via_free(R, copper, net, gx, gy, r=vr) and \
                        _clear_of(copper[L_], net, at(a + st, s0), (gx, gy), need):
                    vx, vy = gx, gy
                R.polyline(net, L_, [(px, py), at(a + st, s0), (vx, vy)], width)
                R.via(net, vx, vy, size=vsize)
                continue
            copper = {L: local_copper(R, L, (px - 7, py - 7, px + 7, py + 7)) for L in range(RR.NL)}
            clear = lambda p, q: _clear_of(copper[L_], net, p, q, need) and _keep_free(R, L_, p, q)
            if not clear(at(tip, s0), at(a, s0)):
                left.append(pin)
                continue
            # no via where the pattern puts it: the empty slot between its neighbours'
            # vias is twice as wide as a via, room for the line to go on through it to
            # a via further out
            on = None
            if clear(at(a, s0), at(a + st, s0)) and clear(at(a + st, s0), at(h, v)):
                on = next(((d, dv) for d in (0.4, 0.8, 1.2, 1.6, 2.0, 2.5, 3.0, 3.5, 4.0) for dv in (0.0, 0.2, -0.2, 0.4, -0.4)
                           if _via_free(R, copper, net, *at(h + d, v + dv), r=vr) and clear(at(h, v), at(h + d, v + dv))), None)
            if on:
                d, dv = on
                R.polyline(net, L_, [(px, py), at(a + st, s0), at(h, v), at(h + d, v + dv)], width)
                R.via(net, *at(h + d, v + dv), size=vsize)
                dirty = True
                continue
            if os.environ.get("FAN_WHY"):
                why = []
                for p_, q_ in ((at(a, s0), at(a + st, s0)), (at(a + st, s0), at(h, v)), (at(h, v), at(h, v))):
                    _clear_of(copper[L_], net, p_, q_, need, why)
                for L in range(RR.NL):
                    _clear_of(copper[L], net, at(h, v), at(h, v), RT.VIA[0] / 2 + RR.CLEAR, why)
                print("   why %s.%s (%s): %s" % (ref, num, net.split("/")[-1], ", ".join(sorted(set(why))) or "the grid (keep, edge or drill)"))
            # else the line still holds the pin's place in the fan as far as it is clear
            # (its neighbours lean over a gap), and the router takes the net on from its end
            pts = [(px, py), at(a, s0)]
            f = next((f for f in (1.0, 0.75, 0.5, 0.25) if clear(at(a, s0), at(a + st * f, s0))), 0.0) if st else 0.0
            if f:
                pts.append(at(a + st * f, s0))
            if f == 1.0:
                g = next((g for g in (1.0, 0.8, 0.6, 0.4, 0.2)
                          if clear(at(a + st, s0), at(a + st + (h - a - st) * g, s0 + (v - s0) * g))), 0.0)
                if g:
                    pts.append(at(a + st + (h - a - st) * g, s0 + (v - s0) * g))
            R.polyline(net, L_, pts, width)
            dirty = True
            R.__dict__.setdefault("partial", []).append("%s.%s" % (ref, num))
        return left

    def runs(pins, gap):
        """The pins in runs of neighbours (no gap wider than `gap` along the side)."""
        out = [[pins[0]]]
        for p0, p1 in zip(pins, pins[1:]):
            if p1[0] - p0[0] > gap:
                out.append([])
            out[-1].append(p1)
        return out

    def fan_part(u, pins):
        """A pattern for these pins; those it leaves out, a pattern for each run of them
        between the pins it served, until a run gets nothing."""
        left = group(u, pins)
        if not left or len(left) == len(pins):
            return left
        return [p for run in runs(left, 1.5 * pitch) for p in fan_part(u, run)]

    done, missed = 0, []
    for u, pins in sorted(sides.items()):
        pins.sort()
        # a side's pins in groups wherever two or more pins between them take no part
        # (ground, no-connects): each group its own fan, the gap kept clear
        left = [p for run in runs(pins, 2.5 * pitch) for p in fan_part(u, run)]
        missed += left
        done += len(pins) - len(left)
    for s0, xy, tip, net, num in (missed if sides_in is None else []):
        R.__dict__.setdefault("unfanned", []).append(net)
    part = [w for w in R.__dict__.pop("partial", []) if w.startswith(ref + ".")]
    if part:
        print("   %s: fan-out lines without a via for %s" % (ref, " ".join(part)))
    if missed:
        print("   %s: no fan-out for %s" % (ref, " ".join("%s.%s" % (ref, p[4]) for p in missed)))
    return done - len(part)


def plane_copper_check(R, gnd_vias, pour_nets=None):
    """GND and the poured rails before the router: each pad its own stub and via, so on the signal
    layers only short stubs.  Prints each one's track length per layer and flags a long run (more
    than 3 mm) or no ground vias at all: Response 15 found 875 mm of top-layer GND, laid by a
    helper that routed GND whole before the vias existed (CLAUDE_PCB.md section 5)."""
    for net in ["GND"] + list(pour_nets or IN2_POURS):
        per, longest = {}, (0.0, None)
        for i in R.by_net.get(net, []):
            it = R.items[i]
            if it.what != "track" or not it.seg:
                continue
            L, a, b, w = it.seg
            d = math.hypot(b[0] - a[0], b[1] - a[1])
            per[L] = per.get(L, 0.0) + d
            if d > longest[0]:
                longest = (d, (L, a, b))
        if not per:
            continue
        flag = "  LONG RUN %.1f mm on %s from (%.1f, %.1f)" % (longest[0], RR.LAYERS[longest[1][0]], *longest[1][1]) \
            if longest[0] > 3.0 else ""
        print("   plane copper %-12s %s%s" % (net.split("/")[-1], "  ".join("%s %.0f mm" % (RR.LAYERS[L], v)
                                                                       for L, v in sorted(per.items())), flag), flush=True)
    if not gnd_vias:
        print("   plane copper: NO ground vias beside the passives: something joined the ground pads first", flush=True)


UNFANNED_SPAN = 12.0    # rev B: the first planned build routed the sensor bus and THERM_N whole here, on the top layer,
                        # before the router ran: a ring of track round the GNSS cans and down the zone (2026-11-24)


def route_unfanned(R):
    """The few pins the fan-outs left out (a capacitor straight in front of them), routed
    whole at once while the board round them is still empty.  Not ground or a supply: their
    pads get a via of their own into the plane or the pour (Router.fanout, next), and routing
    GND "whole" here, before those vias existed, joined every bare ground pad on the board
    to every other by tracks on the top: 875 mm of them, which walled in the loop block
    (Response 15)."""
    for net in R.__dict__.pop("unfanned", []):
        if is_rail(net):
            continue
        if span(R, net) > UNFANNED_SPAN:
            continue                  # a board-wide net (the sensor bus, THERM_N): the router's, in its order
        if R.unrouted(net) and not route_power(R, net, (SIG_W,), layer_cost=TOP):
            print("   %s left in pieces (its pin has no fan-out)" % net.split("/")[-1])


def _fan_patterns(pins, small=False):
    """The fan patterns to try for one side, cheapest (most compact) first: (cost, rows,
    via spacing along the side, depth of the first row past the pads, sideways shift,
    straight run out of the pins before the lines lean).  Besides the shifts round the
    middle, a row with its first or last via straight out of its pin (something beside
    that end of the side)."""
    out = []
    n = len(pins)
    # (with SMALL_VIA the vias may stand closer: two rows from 0.4 mm along the side, one row from 0.5)
    for rows, Ps in (((2, (0.4, 0.45, 0.5)), (1, (0.5, 0.55, 0.65))) if small else ((2, (0.5, 0.55, 0.65)), (1, (0.65, 0.72, 0.8)))):
        for P in Ps:
            half = (pins[0][0] + pins[-1][0]) / 2
            ends = tuple(round(e + d, 3) for e in (pins[0][0] - (half - (n - 1) / 2.0 * P), pins[-1][0] - (half + (n - 1) / 2.0 * P))
                         for d in (0.0, 0.1, -0.1, 0.2, -0.2, 0.3, -0.3, 0.4, -0.4))
            for i in range(4, 20):
                h0 = i * 0.2
                for shift in (0.0, 0.4, -0.4, 0.8, -0.8) + ends:
                    for st in (0.0, 0.8, 1.6, 2.4):
                        if st + 0.6 > h0:
                            continue
                        out.append((h0 + (0.3 if rows == 2 else 0.0) + 0.4 * abs(shift) + (P - 0.5) + 0.1 * st,
                                    rows, P, h0, shift, st))
    out.sort()
    return out


def _fan_pattern(pins, rows, P, h0, shift, st, dh=0.55, tv=FAN_TV, vv=FAN_VV, lay=None):
    """Each pin's via (place along the side, depth) and straight run for one pattern:
    vias evenly spaced `P` apart, centred on the pins (plus `shift`), in one row `h0`
    past the pads or two staggered rows (lines to the second pass between the first's
    vias); each line straight out of its pin for `st` (through a gap between capacitors
    at the pins' own pitch), then leaning to its via.  None if a line leans more than 35
    degrees or the pattern's own copper is too close anywhere."""
    n = len(pins)
    centre = (pins[0][0] + pins[-1][0]) / 2 + shift
    geo, parts = [], []
    for i, (s0, xy, tip, net, num) in enumerate(pins):
        a = tip + 0.25
        v = centre + (i - (n - 1) / 2.0) * P
        h = tip + h0 + (dh if rows == 2 and i % 2 else 0.0)
        if abs(v - s0) > 0.7 * (h - a - st) + 1e-9:
            return None
        v, h = round(v, 4), round(h, 4)
        geo.append((v, h, st))
        parts.append(([((s0, tip), (s0, a + st)), ((s0, a + st), (v, h))], (v, h)))
    for i in range(n):
        for j in range(i + 1, min(n, i + 3)):
            (si, vi), (sj, vj) = parts[i], parts[j]
            if math.hypot(vi[0] - vj[0], vi[1] - vj[1]) < vv:
                return None
            if any(_pt_seg(vi, *sg) < tv for sg in sj) or any(_pt_seg(vj, *sg) < tv for sg in si):
                return None
            if (lay is None or lay[i] == lay[j]) and any(_seg_seg(a[0], a[1], b[0], b[1]) < FAN_TT for a in si for b in sj):
                return None                       # (lines on two layers may cross: exit_fans' faces)
    return geo


def launch_keepout(R, pads, half=3.1):
    """No routed track of any net, on any layer, and no via inside a 5.8 GHz SMA's legs (the 0.9 mm legs at
    +-2.55 mm): the only copper there is the planned line and the pin.  The router once took the LNA's
    VCC net up and round J101's pin, inside its legs, to get across the line (Prompt 33)."""
    for ref in LAUNCH_SMAS:
        if (ref, "1") in pads.xy:
            cx, cy = pads.xy[(ref, "1")]
            R.keepout(cx - half, cy - half, cx + half, cy + half, list(range(len(R.g.keep))), via=True)


def chip_keepout(R, pads, ref, inset=0.9):
    """No track of any other net on the top layer under a fine-pitch chip (inside its pin ring,
    between the pins and the paddle), and no via: only its own planned stubs and ties go there.
    The pins themselves stay out of it, or a pin with no fan-out is walled in at once."""
    xs = [xy for (r, num), xy in pads.xy.items() if r == ref]
    x0, x1 = min(p[0] for p in xs) + inset, max(p[0] for p in xs) - inset
    y0, y1 = min(p[1] for p in xs) + inset, max(p[1] for p in xs) - inset
    if x1 - x0 > 0.3 and y1 - y0 > 0.3:
        R.keepout(x0, y0, x1, y1, [pads.layer[ref]], via=True)


# ---------------------------------------------------------------------------------------------
# what the router does with each net
RF_PINS = {("J201", "1"), ("J301", "1"), ("J101", "1"),
           ("U201", "2"), ("U201", "3"), ("U201", "6"), ("U201", "7"), ("U201", "10"), ("U201", "11"),
           ("U301", "2"), ("U301", "3"), ("U301", "6"), ("U301", "7"), ("U301", "10"), ("U301", "11"),
           ("U103", "1"), ("U103", "4"), ("U103", "15"), ("U103", "14"), ("U103", "10"), ("U103", "9"),
           ("U102", "22"), ("U102", "23"), ("U102", "18"), ("U102", "19"), ("U102", "8"), ("U102", "9"),
           ("U104", "6"), ("U104", "7"), ("U101", "10"), ("U101", "11"), ("U101", "3")}
# the attenuators' RF pins and the switches' common and throw pins: no fan-out via on a line (sim/PATH_MODEL.md found
# one on U204's RF1, a 0.25 pF barrel stub)
_SWP = (BK.SW_RFC,) + tuple(BK.SW_THROWS.values())
RF_PINS |= {(u % h, n) for h in (2, 3) for u, ns in (("U%d04", ("5", "14")), ("U%d06", _SWP), ("U%d07", _SWP)) for n in ns}
# rev B: the samplers' data, clock and output pins, the fanout's Q1 and Q3, the RX muxes' signal pins
RF_PINS |= {("U103", n) for n in ("12", "11", "7", "6")}
RF_PINS |= {(u, n) for u in ("U710", "U810") for n in ("2", "3", "6", "7", "10", "11")}
# DroneChirp-ECP5: the pod's SYZYGY J1 pins (TX/RX pairs, REFCLK, P2C_CLK) are the FPGA's SerDes balls (gen/bga.SERDES:
# they leave south on F.Cu by plan) and P2C_CLK's PCLK pair, G2/F1
BB_PINS = {("U1001", b) for pair in BGA.SERDES for b in pair} | {("U1001", "G2"), ("U1001", "F1")} | \
          {("U104", n) for n in ("9", "10", "11", "12", "15", "16")}
# (layout agent 3, 2026-11-26: U104's OUT3, 15/16, too: REFCLK1's 70 mm first hop had been routed as a 0.15 mm slow
# signal, the pair-skew helper found)
BB_PINS |= {(u, n) for u in ("U711", "U811") for n in ("3", "4", "19", "18", "15", "14")}
# DroneChirp-ECP5: the monitor sampler's lines (U1401 Q2 to U1403's clock, U1402's output to its D, its Q outputs),
# which touch no pin in RF_PINS: rf, 0.2 mm on the top first (RF helper, 2026-11-25)
RF_NET_RE = re.compile(r"(^|/)(CLK_SM_[PN]|SM_DB?|SM_QB?)$")
HEAT_FP = ("R_2512", "SOT-223")             # the heaters and their transistors: 0.4 A a group


VIN_RE = re.compile(r"(^|/)(VIN_(F|CD|DVDT|RAW)|\+VIN)")   # gen/project.py's Power_VIN class (layout agent 6: VIN_EN
#                                                          and VIN_OV, the divider taps, are signals)
# the regulators' current paths that are not named as rails: the switch nodes, each inductor's or input's net to its
# shunt (ISNS_*), the USB input after its shunt, the PHY's own regulator output: pwr5, widened as the 5 V rails
POWER_RE = re.compile(r"(^|/)(ISNS_[A-Z0-9_]+|[A-Z0-9]+_SW|VBUS_S|PHY_REG_OUT)$")
# the bucks, the muxes and the core buck: their power pins get no 0.15 mm fan-out line and via (gen/routes.fan), the
# router takes them at the rail's width
POWER_CHIPS = ("U1303", "U1313", "U1305", "U1306", "U1304", "U1311")
# (the layout rework agent, 2026-11-26) power_stages routes these chips' short local signal nets before the wide ones
POWER_LOCAL_CHIPS = ("U1301", "U1303", "U1313", "U1305", "U1306", "U1304", "U1311", "U1307", "U1308")
POWER_LOCAL_SIG = os.environ.get("DRONECHIRP_POWER_LOCAL_SIG", "1") == "1"
PAIR_RE = re.compile(r"(^|/)(USB_D[MP](_F)?|MDI[0-3]_[PN])$")   # the USB and MDI pairs: 0.2 mm, as the SerDes pairs


def net_kind(pads, net):
    keys = pads.of.get(net, [])
    if net == "GND":
        return "gnd"
    if VIN_RE.search(net):
        return "vin"                              # DroneChirp-ECP5: the drone's 7-26 V, 0.2 mm clear, widened to 1.5 mm
    if POWER_RE.search(net):
        return "pwr5"
    # (DroneChirp-ECP5: +5V no longer feeds the heaters, +5V_HEAT does; +5V is a 2.6 A rail, pwr5, widened)
    if any(pads.fp.get(r, "").startswith("R_2512") or (pads.fp.get(r, "").startswith("SOT-223") and n != "1")
           for r, n in keys):
        return "heat"
    if net.startswith("+5V") or net.endswith("VBUS"):
        return "pwr5"
    if net.startswith("+"):
        return "pwr"
    if any(k in RF_PINS for k in keys) or RF_NET_RE.search(net):
        return "rf"
    if any(k in BB_PINS for k in keys) or PAIR_RE.search(net):
        return "bb"
    return "sig"


WIDTH = {"rf": RF_W, "bb": BB_W, "sig": SIG_W, "pwr": PWR_W, "pwr5": PWR5_W, "gnd": PWR_W, "heat": 0.5, "vin": 0.8}
VIN_W = (0.8, 0.4, 0.25, 0.15)            # DroneChirp-ECP5: the input path routed where a pin allows, then widened (0.15
#                                           at the LM74800's 0.5 mm pins, where 0.25 mm and Power_VIN's 0.2 mm do not fit):
RAILS_VIN = (1.5, 0.8, 0.4)               # 1.5 mm (Power_VIN) wherever there is room, 4 A at 26 V
HEAT_HEAD = "+5V_HEAT"                    # the heaters' supply (the pod's +5V): HEAT_W
HEAT_W = (0.6, 0.4, 0.25)                 # the heater currents (0.4 A a group, 1.2 A in +5V): widest where there is room
# trial switches (2026-11-24): the heater strings narrower (DRONECHIRP_HEAT_NARROW: 0.4 A a string needs 0.3 mm on the
# 1 oz outer layers, 0.4 mm on In2's 0.5 oz: about 2.5 ohm/m there, 0.2 ohm and 70 mV over the longest join, heat the
# zone wants anyway), and In2 nearly as cheap as B.Cu for them (DRONECHIRP_HEAT_IN2): the first rev B routes laid ~700 mm
# of 0.6 mm heater track on B.Cu up and down the centre column before any of the pMCU's lines, and fenced it in
HEAT_NARROW = os.environ.get("DRONECHIRP_HEAT_NARROW", "0") == "1"
HEAT_IN2 = os.environ.get("DRONECHIRP_HEAT_IN2", "0") == "1"
HEAT_W_STRING = (0.4, 0.3, 0.25) if HEAT_NARROW else HEAT_W
# DroneChirp-ECP5: In3 (index 3) costed in each; a layer a dict leaves out costs 1.0 (router.route), the cheapest
TOP = {0: 1.0, 1: IN2_SIG_COST, 2: 2.0, 3: 2.0}   # layer costs: F.Cu first, B.Cu second, In2 (the supply pours) last
BOT = {0: 1.6, 1: IN2_SIG_COST, 2: 1.0, 3: 1.3}   # the slow signals go underneath: the top is the RF's and the eye's
ANY = {0: 1.4, 1: 1.0, 2: 1.2, 3: 1.0}            # the rails: In2 is where their pours are (In3 in the digital region)
if ST.L8:                                          # (Layout agent 10, P31) 8 layers: the rails on In4, then F/B
    ANY = {0: 1.4, 1: 2.0, 2: 1.2, 3: 2.0, 4: 0.7}
HEAT_COST = {0: 2.0, 1: 1.2, 2: 1.0, 3: 1.2}      # the heater strings with DRONECHIRP_HEAT_IN2
# DroneChirp-ECP5: the heater strings and +5V_HEAT (0.6 A a string, 2.4 A in all, since 2026-11-27) on the 1 oz outer layers:
# In3 (0.5 oz) as dear as In2, where 0.4 mm at 0.5 A runs some 20 C over (IPC-2221); B.Cu first as on the pod
HEAT_BOT = {0: 1.6, 1: IN2_SIG_COST, 2: 1.0, 3: IN2_SIG_COST}
# DroneChirp-ECP5: a net wholly in the digital region (y < 13): In2 carries signals there (In3 is its +3V3 pour)
DIG_SIG = {0: 1.3, 1: 1.0, 2: 1.0, 3: 1.6}
DIG_TOP = {0: 1.0, 1: 1.3, 2: 1.6, 3: 2.0}
# (Layout agent 10, 2026-11-27, P31) DRONECHIRP_L8_COSTS=1 (a trial knob, default 0 until its A/B): on 8 layers In5
# (index 3) carries no pour anywhere (the digital region's +3V3 went to In4), so the slow nets' layer (STACK_8LAYER_PLAN
# 1.3: "In5: slow and long nets") is made as cheap as B.Cu for them and In2 kept for the fast ones
L8_COSTS = ST.L8 and os.environ.get("DRONECHIRP_L8_COSTS", "0") == "1"
if L8_COSTS:
    TOP = {0: 1.0, 1: IN2_SIG_COST, 2: 2.0, 3: 1.4}
    BOT = {0: 1.6, 1: IN2_SIG_COST, 2: 1.0, 3: 1.1}
    DIG_SIG = {0: 1.3, 1: 1.0, 2: 1.0, 3: 1.0}
    DIG_TOP = {0: 1.0, 1: 1.3, 2: 1.6, 3: 1.4}


IDENTITY_STRIP = None


def power_pins(pads, ref):
    """DroneChirp-ECP5: a chip's pins on the drone input's nets and the regulators' current paths, and a power chip's
    rail pins: none gets a fan-out (a 0.15 mm line and one via for amperes); the router joins them at their kind's
    width and the widening takes them on."""
    out = set()
    for (r, n), net in pads.net.items():
        if r != ref or not net or net == "GND":
            continue
        if (r, n) in getattr(pads, "sense", ()):
            continue                              # (Layout agent 11's long-nets helper: a sense-only pin keeps its fan-out)
        k = net_kind(pads, net)
        if k == "vin" or POWER_RE.search(net) or (ref in POWER_CHIPS and k in ("pwr5", "heat", "pwr")):
            out.add((r, n))
    return out


def fine_chips(pads):
    """The chips that get a planned fan-out: every U with five or more pads (the QFNs, the
    FDAs, the MSOPs, the SC-70s and the SOT-23-5 regulators), the RF ones first."""
    count = {}
    for (ref, num) in pads.xy:
        count[ref] = count.get(ref, 0) + 1
    refs = [r for r, n in count.items() if r.startswith("U") and n >= 5
            and not (r[:3] in ("U70", "U80") and r[3] in "2345")   # the GNSS LNAs: laid whole by plan (revb_copper)
            and r not in BGA_CHIPS]                                 # the FPGA and the eMMC: escaped by plan (gen/bga.py)
    first = ["U201", "U301", "U103", "U102", "U104", "U101", "U204", "U304", "U203", "U303", "U407"]
    return [r for r in first if r in refs] + sorted(r for r in refs if r not in first)


CLASSES_JSON = os.path.join(BI.ROOT, "build", "netclasses.json")
GNSS_RF_RE = re.compile(r"(^|/)G[01]_(JACK|N1|S[0-3]|A[0-3]|O[0-3]|P)$")   # (not the MMCX pick-offs G?_TP/TPR: the SMA antipad rule would hit their jacks)


def write_classes(pads):
    """The nets of the RF and LO net classes, by name, from the walks this file lays them by
    (gen/project.py binds them exactly: its name patterns had matched none of them, so the CPWG gap
    and the pair rule bound nothing: the design review), and each LO leg's nets in order for the
    skew gate (gen/board.lo_skew)."""
    import json
    switch_paths(pads)
    rf, lo, legs = set(), set(), {}
    for name, start, stop in RF_PATHS + [p for p in PAIR_PATHS if p[0] in RF_PAIRS]:
        chain = walk(pads, start, stop)
        nets = [pads.net[k] for k in chain[0::2]]
        if name in LO_PAIRS:
            lo.update(nets)
            legs[name] = nets
        else:
            rf.update(nets)
    # (the layout rework agent, 2026-11-26; S1's field solves via the coordinator) the GNSS input runs, laid by
    # revb_plan's chains and not walked above: jack, DC block, SAWs, matching, LNAs, splitter, test pick-offs.  Out of
    # the RF class the F.Cu fill came 0.10 mm from G1_N1 (44.7 ohm, -25 dB at each end); in it, the CPWG gap rule holds
    rf.update(n for n in pads.of if GNSS_RF_RE.search(n))
    # (Layout agent 10, 2026-11-27) the TX2 MMCX direct ports' lines (DC block to jack): S4 modelled their neck and line
    # with the 0.25 mm CPWG gap, the RF class's
    rf.update(n for n in pads.of if n.split("/")[-1] in ("TX2_MMCX_P", "TX2_MMCX_N"))
    # (Layout agent 9, 2026-11-27, as the pod release agent's fix for RC3) the DIFF class: the coupled pairs' legs
    # (ROUTE_PAIRS), less any already RF.  gen/project.class_patterns reads "DIFF"; this file wrote the pairs only as "LO"
    # (LO_PAIRS, empty), so the .kicad_dru's "Pair to pour" rule (rf_lines.DIFF_POUR) bound no net and the fills sat
    # 0.2 mm off the pairs
    short = {n.split("/")[-1]: n for n in pads.of}
    diff = {short[s] for p, q, *_ in ROUTE_PAIRS for s in (p, q) if s in short} - rf
    os.makedirs(os.path.dirname(CLASSES_JSON), exist_ok=True)
    # written whole and renamed (DroneChirp-ECP5: seeds routed side by side each write it, and gen/project.py reads it)
    tmp = "%s.%d.tmp" % (CLASSES_JSON, os.getpid())
    json.dump({"RF": sorted(rf), "DIFF": sorted(diff), "LO": sorted(lo), "lo_legs": legs}, open(tmp, "w"), indent=1)
    os.replace(tmp, CLASSES_JSON)


ARM_W = 0.4                            # a filter row's tie from an arm's pad to its node
ARM_IN_W = 0.3                         # the ties inside an arm (a PS's L to its C, a PCT's coupling capacitor to its tank)


def bank_rows(pads, post=False):
    """Each band row as (name, row refs, row nets): the walk between the incoming switch's throw and the outgoing
    one's, the switches left out.  With `post`, the main lines after the outgoing switch instead: the stubs, the
    detector tap, the attenuator, the 10 dB pad and the ESD diode up to the jack (sim/PATH_MODEL.md found the pad's
    shunts and the ESD diode left without copper to the line on the planned board)."""
    switch_paths(pads)
    out = []
    for name, start, stop in RF_PATHS:
        chain = walk(pads, start, stop)
        sw = [i for i, (r, n) in enumerate(chain) if len(r) == 4 and r.startswith("U") and r[2:] in ("06", "07")]
        if not sw:
            continue
        if post:
            if not name.startswith("OUT"):
                continue
            i0 = max(i for i in sw if chain[i][0].endswith("07"))
            part = chain[i0:]
            refs = {r for r, n in part if not (r.startswith("U") and r[2:] == "07")}
            nets = []
            for k in part:
                if pads.net[k] not in nets:
                    nets.append(pads.net[k])
            out.append((name, refs, nets))
            continue
        i0 = max(i for i in sw if chain[i][0].endswith("06"))
        i1 = min(i for i in sw if chain[i][0].endswith("07"))
        part = chain[i0:i1 + 1]
        refs = {r for r, n in part if not (r.startswith("U") and r[2:] in ("06", "07"))}
        nets = []
        for k in part:
            if pads.net[k] not in nets:
                nets.append(pads.net[k])
        out.append((name, refs, nets))
    return out


def _two(pads, ref):
    return sorted(n for (r, n) in pads.xy if r == ref)


def _rect_near(c, p):
    """The nearest point of copper item c (local_copper()) to p, and its distance."""
    kind, sh = c[1], c[2]
    if kind == "seg":
        (ax, ay), (bx, by), hw = sh
        dx, dy = bx - ax, by - ay
        L2 = dx * dx + dy * dy
        t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / L2))
        q = (ax + t * dx, ay + t * dy)
    elif kind == "rect":
        x0, y0, x1, y1 = sh
        q = (min(max(p[0], x0 + 0.1), x1 - 0.1), min(max(p[1], y0 + 0.1), y1 - 0.1))
    else:
        return None, 1e9
    return q, math.hypot(q[0] - p[0], q[1] - p[1])


def row_ties(R, pads):
    """Every part hanging on a band row, tied to its node by planned copper, with a ground via at each of its ground
    pads (sim/PATH_MODEL.md: the router had joined the GHz rows' arms through 8-11 mm of 0.15 mm track, some by B.Cu,
    and moved the GNSS stop band's zeros to 1.4 GHz).  gen/placement.compact_row stands each arm at its node, so a
    tie is a straight 0.35 mm run across from the arm's pad to the line.  Returns (ties, vias, what was left)."""
    nt = nv = 0
    left = []
    vd = RT.VIA[0]
    for post in (False, True):
      for name, refs, nets in bank_rows(pads, post):
        rowset = set(nets)
        done = set()
        for net in nets:
            for (ref, num) in sorted(pads.of[net]):
                if ref in refs or ref in done or ref[0] in "UJT" or len(_two(pads, ref)) != 2:
                    continue
                if pads.dnp.get(ref) and not post:
                    continue                           # (after the switch, the unfitted amplifier's blocks keep their copper)
                done.add(ref)
                # every pad of this arm's parts: the ones on row nets tied to the line, the inner nets pad to pad, the
                # ground pads to a via each; an arm that leads on to a chip (the detector tap) only has its head tied
                group, inner, todo, chip = {ref}, set(), [ref], False
                while todo:
                    r = todo.pop()
                    for n in _two(pads, r):
                        m = pads.net[(r, n)]
                        if m == "GND" or m in rowset or m in inner:
                            continue
                        inner.add(m)
                        for (r2, n2) in pads.of[m]:
                            if r2[0] in "UJT" or len(_two(pads, r2)) != 2:
                                chip = True
                                continue
                            if r2 not in group:
                                group.add(r2)
                                todo.append(r2)
                if chip:
                    group, inner = {ref}, set()
                done |= group
                for r in sorted(group):
                    for n in _two(pads, r):
                        k, m = (r, n), pads.net[(r, n)]
                        p = pads.xy[k]
                        if m in rowset:
                            nt += _tie_to_line(R, pads, k, m, refs, left)
                        elif m == "GND":
                            nv += _arm_via(R, pads, k, left)
                for m in sorted(inner):
                    ks = sorted(pads.of[m], key=lambda k: (0 if k[0] == ref else 1, k))
                    for k in ks[1:]:
                        nt += _tie_pads(R, pads, ks[0], k, m, left)
    return nt, nv, left


def leg_ties(R, pads):
    """Each flip-flop leg's node and feed by planned copper (gen/placement.ff_legs): the first choke's inner pad to the
    DC block's flip-flop pad, the loopback tap to the choke's inner pad, and each node of the feed beyond pad to pad,
    nearest first.  Returns (ties, what was left).
    (tap helper, 2026-11-26; docs/HANDOFF_ROUTING.md 10.9t) With the placement's "tap_hook" (ff_legs' hook): the leg's
    line itself (pin run, outward, down to the block, the block's far pad along the balun's pin row: pair_lines_by_plan
    then finds the same L, its straight way shut by the loopback's ground via), each outer tap's and the choke's pad
    tied to its foot on the line inside their own copper (no arm), each loopback tap's far pad by an F-B via to its
    block on the bottom with a ground via 0.95 mm out, a ground via for the balun's pin 4, and the feeds (Q's by a via
    to its parts on the bottom)."""
    hook = _tap_hook()
    if hook:
        return _leg_ties_hook(R, pads, hook)
    nt, left = 0, []
    for h in (2, 3):
        for pin, choke, tap in (("11", "L%d86" % h, "R%d05" % h), ("10", "L%d89" % h, "R%d06" % h)):
            node = pads.net.get(("U%d01" % h, pin))
            if not node:
                continue
            blk = next(k for k in pads.of[node] if k[0].startswith("C"))
            ci = next(k for k in pads.of[node] if k[0] == choke)
            ti = next(k for k in pads.of[node] if k[0] == tap)
            nt += _tie_pads(R, pads, blk, ci, node, left, width=ARM_W)
            nt += _tie_pads(R, pads, ci, ti, node, left, width=ARM_W)
            # the feed beyond: each inner node, pad to pad
            seen, net = {node}, pads.net[(choke, next(n for n in _two(pads, choke) if (choke, n) != ci))]
            while net and net not in seen and not net.startswith("+") and net != "GND":
                seen.add(net)
                ks = list(pads.of[net])
                chain = [ks.pop(0)]
                while ks:
                    p = pads.xy[chain[-1]]
                    k = min(ks, key=lambda k: math.hypot(pads.xy[k][0] - p[0], pads.xy[k][1] - p[1]))
                    ks.remove(k)
                    nt += _tie_pads(R, pads, chain[-1], k, net, left)
                    chain.append(k)
                nxt = [pads.net[(r, n)] for (r, _) in pads.of[net] for n in _two(pads, r) if pads.net[(r, n)] not in seen]
                net = nxt[0] if nxt else None
    return nt, left


def _tap_hook():
    """(tap helper, 2026-11-26) the placement JSON's "tap_hook" (gen/placement.ff_legs), or None."""
    path = os.environ.get("DRONECHIRP_PLACEMENT", os.path.join(BI.ROOT, "build", "placement.json"))
    try:
        return json.load(open(path)).get("tap_hook")
    except (OSError, ValueError):
        return None


def _leg_ties_hook(R, pads, hook):
    """(tap helper, 2026-11-26) leg_ties for ff_legs' hook (see leg_ties)."""
    nt, left = 0, []
    W = RF_W
    by_last = {}
    for n in pads.of:
        by_last.setdefault(n.split("/")[-1], n)

    def tie(net, L, a, b, w, record=True):
        nonlocal nt
        box = (min(a[0], b[0]) - 2, min(a[1], b[1]) - 2, max(a[0], b[0]) + 2, max(a[1], b[1]) + 2)
        copper = local_copper(R, L, box)
        need = w / 2 + RR.CLEAR
        for pts in ([a, b], [a, (b[0], a[1]), b], [a, (a[0], b[1]), b]):
            why = []
            if all(_clear_of(copper, net, p, q, need, why) for p, q in zip(pts, pts[1:])):
                R.polyline(net, L, pts, w)
                nt += 1
                return True
        if record:
            left.append("%s %s (%.2f, %.2f)-(%.2f, %.2f): %s" % (net.split("/")[-1], "FB"[L == 2], a[0], a[1], b[0], b[1],
                                                                  ", ".join(sorted(set(why))[:3])))
        return False

    def pad_of(ref, net):
        return next((k for k in pads.of.get(net, []) if k[0] == ref), None)
    for h, hk in sorted(hook.items()):
        for g in hk["legs"]:
            net = by_last.get(g["net"].split("/")[-1])
            if not net:
                left.append("%s: no such net" % g["net"])
                continue
            (xp, yq), (xs, y1), (xs_, yB) = g["pin"], g["corner"], g["block"]
            # the line, as pair_lines_by_plan's L: the pin run at the pin's width, then the 50 ohm line
            R.track(net, 0, (xp, yq), (xp, y1), BB_W)
            R.polyline(net, 0, [(xp, y1), (xs, y1), (xs, yB)], W)
            R.track(by_last[pads.net[pad_of_near(pads, g["block_far"])].split("/")[-1]], 0, tuple(g["block_far"]), tuple(g["balun"]), W)
            nt += 3
            for ref, x, yt in g["taps"]:
                R.track(net, 0, (x, yt), (x, y1), W)                # inside the pad and the line: no arm
                nt += 1
            R.track(net, 0, tuple(g["choke"]), (xs, g["choke"][1]), W)
            nt += 1
            # the loopback: far pad -> F-B via -> its block on the bottom; the via's ground via
            lf, lv = tuple(g["loop_far"]), tuple(g["loop_via"])
            fnet = pads.net[pad_of_near(pads, lf)]
            R.track(fnet, 0, lf, lv, W)
            R.via(fnet, *lv)
            R.via("GND", *g["loop_gnd"])
            blk = next(k for k in pads.of[fnet] if pads.layer.get(k[0]) == 2)
            tie(fnet, 2, lv, pads.xy[blk], W)
            # the feed: the choke's far pad on, nearest first (Q's through a via to the bottom)
            cf = tuple(g["choke_far"])
            n1 = pads.net[pad_of_near(pads, cf)]
            start = cf
            if g.get("feed_via"):
                fv = tuple(g["feed_via"])
                R.track(n1, 0, cf, fv, 0.3)
                R.via(n1, *fv)
                start = fv
            seen, cur, at_ = {net}, n1, start
            while cur and cur not in seen and not cur.startswith("+") and cur != "GND":
                seen.add(cur)
                ks = [k for k in pads.of[cur] if math.hypot(pads.xy[k][0] - cf[0], pads.xy[k][1] - cf[1]) > 0.05]
                Lc = 2 if ks and all(pads.layer.get(k[0]) == 2 for k in ks) else 0
                p = at_
                # (switch helper, 2026-11-26) the node's pads joined as a spanning tree (Prim's: the unjoined pad nearest
                # any joined one, tied from the nearest joined pad whose tie is clear): nearest-first from the last pad
                # had left one long tie back across the stage (lane 0's feed beside the tap switch)
                joined = [p]
                while ks:
                    k = min(ks, key=lambda k: min(math.hypot(pads.xy[k][0] - q[0], pads.xy[k][1] - q[1]) for q in joined))
                    ks.remove(k)
                    srcs = sorted(joined, key=lambda q: math.hypot(pads.xy[k][0] - q[0], pads.xy[k][1] - q[1]))
                    if not any(tie(cur, Lc, q, pads.xy[k], 0.3, record=False) for q in srcs[:3]):
                        tie(cur, Lc, srcs[0], pads.xy[k], 0.3)
                    joined.append(pads.xy[k])
                    p = pads.xy[k]
                nxt = [pads.net[(r, n)] for (r, _) in pads.of[cur] for n in _two(pads, r) if pads.net[(r, n)] not in seen]
                cur = nxt[0] if nxt else None
                at_ = None
                if cur:
                    # the next node starts at its pad nearest the last one laid
                    at_ = min((pads.xy[k] for k in pads.of[cur]), key=lambda q: math.hypot(q[0] - p[0], q[1] - p[1]))
                    cf = at_
        # the balun's pin 4 (the secondary's centre tap) to its ground via between the two loopback vias
        g4 = tuple(hk["pin4_gnd"])
        R.via("GND", *g4)
        b4 = ("T%s01" % h, "4")
        if b4 in pads.xy:
            R.track("GND", 0, g4, pads.xy[b4], 0.3)
            nt += 1
        # (switch helper, 2026-11-26; P28 option Y) the tap switch U?12's planned copper on the bottom, as
        # gen/placement.ff_legs' switch() worked it out: the two T legs (block to A pin, the shorter with its U), VCC to
        # its 100 nF and that capacitor's ground via, SEL's stub, the dummies' ties and the B pins' stubs
        sw = hk.get("sw")
        for net_l, L, pts, w in (sw or {}).get("tracks", []):
            net = by_last.get(net_l, net_l)
            if net not in pads.of:
                left.append("%s: switch copper on a net the board has not" % net_l)
                continue
            R.polyline(net, L, [tuple(p) for p in pts], w)
            nt += 1
        for net_l, xy in (sw or {}).get("vias", []):
            R.via(by_last.get(net_l, net_l), *xy)
    return nt, left


def pad_of_near(pads, xy):
    """(tap helper, 2026-11-26) the pad whose centre is at xy (within 0.06 mm)."""
    return min(pads.xy, key=lambda k: math.hypot(pads.xy[k][0] - xy[0], pads.xy[k][1] - xy[1]))


def _tie_to_line(R, pads, k, net, refs, left):
    p = pads.xy[k]
    box = (p[0] - 3, p[1] - 3, p[0] + 3, p[1] + 3)
    copper = local_copper(R, 0, box)
    best = None
    for c in copper:
        if c[0] != net or c[4] == "%s.%s" % k:
            continue
        if c[1] == "rect" and c[4].split(".")[0] not in refs and not c[4].startswith("U"):
            continue                                   # another arm's pad: tie to the line or the series pads only
        q, d = _rect_near(c, p)
        if q is not None and (best is None or d < best[1]):
            best = (q, d)
    if best is None:
        left.append("%s.%s: no line of %s near" % (k[0], k[1], net.split("/")[-1]))
        return 0
    q, d = best
    if d < 0.05:
        return 0                                       # already on it
    if d > 1.6:
        left.append("%s.%s: %.2f mm from its node" % (k[0], k[1], d))
    if not _clear_of(copper, net, p, q, ARM_W / 2 + RR.CLEAR):
        why = []
        _clear_of(copper, net, p, q, ARM_W / 2 + RR.CLEAR, why)
        left.append("%s.%s tie blocked by %s" % (k[0], k[1], ", ".join(why[:3])))
        return 0
    R.track(net, 0, p, q, ARM_W)
    return 1


def _tie_pads(R, pads, a, b, net, left, width=ARM_IN_W):
    """Two pads of an arm's inner net: straight if they line up, else an L, else a diagonal."""
    pa, pb = pads.xy[a], pads.xy[b]
    box = (min(pa[0], pb[0]) - 2, min(pa[1], pb[1]) - 2, max(pa[0], pb[0]) + 2, max(pa[1], pb[1]) + 2)
    copper = local_copper(R, 0, box)
    need = width / 2 + RR.CLEAR
    cands = []
    if abs(pa[0] - pb[0]) < 0.05 or abs(pa[1] - pb[1]) < 0.05:
        cands.append([pa, pb])
    else:
        xm = (pa[0] + pb[0]) / 2
        cands += [[pa, (xm, pa[1]), (xm, pb[1]), pb], [pa, (pa[0], pb[1]), pb], [pa, (pb[0], pa[1]), pb], [pa, pb]]
    for pts in cands:
        if all(_clear_of(copper, net, u, v, need) for u, v in zip(pts, pts[1:])):
            for u, v in zip(pts, pts[1:]):
                if math.hypot(v[0] - u[0], v[1] - u[1]) > 1e-6:
                    R.track(net, 0, u, v, width)
            return 1
    left.append("%s.%s-%s.%s: no clear tie" % (a + b))
    return 0


def _arm_via(R, pads, k, left):
    """A ground via at an arm part's ground pad: along the part's axis beyond the pad, else beside it, else inward;
    its ring just touching the pad, joined by a short track."""
    ref, num = k
    p = pads.xy[k]
    c = pads.centre[ref]
    w, h = pads.size[k]
    ax, ay = p[0] - c[0], p[1] - c[1]
    L = math.hypot(ax, ay) or 1.0
    ux, uy = ax / L, ay / L                            # outward along the part
    vx, vy = -uy, ux
    half_along = abs(ux) * w / 2 + abs(uy) * h / 2
    half_across = abs(vx) * w / 2 + abs(vy) * h / 2
    r = RT.VIA[0] / 2
    box = (p[0] - 2.5, p[1] - 2.5, p[0] + 2.5, p[1] + 2.5)
    copper = {L_: local_copper(R, L_, box) for L_ in range(RR.NL)}
    for dx, dy, d in ((ux, uy, half_along), (vx, vy, half_across), (-vx, -vy, half_across)):
        for extra in (0.05, 0.2, 0.35):
            x, y = p[0] + dx * (d + r + extra), p[1] + dy * (d + r + extra)
            if _via_free(R, copper, "GND", x, y):
                R.via("GND", x, y)
                R.track("GND", 0, p, (x, y), 0.3)
                return 1
    left.append("%s.%s: no room for its ground via" % k)
    return 0


def stub_finger_vias(R, pads):
    """Ground vias down the pour fingers between neighbouring printed stubs: at the line end of each finger and every
    1.2 mm along it, to the shorter neighbour's tip (sim/em_stubs/README.md: without them the fingers couple the stubs
    and the 5.1 GHz notch sits 4.3 % low).  Returns the count."""
    n = 0
    stubs = {}
    for (ref, num), (x, y) in pads.xy.items():
        if ref.startswith("TL"):
            w, h = pads.size[(ref, num)]                       # the custom pad's box: the stub itself
            stubs.setdefault(ref[:3], []).append((y, x, max(w, h)))
    for ch, lst in stubs.items():
        lst.sort()
        side = 1.0 if lst[0][1] < 25 else -1.0                 # channel A's stubs point +x, B's -x
        for (ya, xa, la), (yb, xb, lb) in zip(lst, lst[1:]):
            ym, L = (ya + yb) / 2, min(la, lb)
            d = 0.85                                           # clear of the stub section's inductor pads (0.64 mm wide)
                                                               # and the line's coplanar gap: 0.3 mm copper to copper
            while d < L - 0.4:
                n += _stub_via(R, xa + side * d, ym)
                d += 1.2
    return n


def _stub_via(R, x, y):
    """A ground via of the stub section where it must go: refused, loudly, if another net's copper is there (a heater
    on the bottom), never placed on it."""
    box = (x - 1.0, y - 1.0, x + 1.0, y + 1.0)
    copper = {L_: local_copper(R, L_, box) for L_ in range(RR.NL)}
    need = RT.VIA[0] / 2 + RR.CLEAR
    if all(_clear_of(copper[L_], "GND", (x, y), (x, y), need) for L_ in range(RR.NL)):
        R.via("GND", x, y)
        return 1
    print("   STUB VIA BLOCKED at (%.2f, %.2f): move what is there (gen/placement.BANK_KEEP_BOTTOM)" % (x, y))
    return 0


def stub_section_fence(R, pads):
    """The stub section's outer fence (sim/em_stubs/README.md part 2): its short pad-to-pad segments get no fence from
    fence(), and without one the pour beside it runs unstitched to the board's edge, costing 14 dB at 6.5-8 GHz.  Ground
    vias 1.0 mm out from the line's centre, on the side away from the stubs, every 1.2 mm from the first inductor to
    the last; and one on the stub side at each end (where no stub is).  Returns the count."""
    n = 0
    for h, ch in (("2", "A"), ("3", "B")):
        ls = ["L%s%02d" % (h, 92 + j) for j in range(5)]
        if not all((l, "1") in pads.xy for l in ls):
            continue
        x = PL.LINE_X[ch]
        inward = 1.0 if ch == "A" else -1.0            # the stubs point toward the middle
        ys = sorted(pads.xy[(l, p)][1] for l in ls for p in ("1", "2"))
        y0, y1 = ys[0] - 0.3, ys[-1] + 0.3
        k = 0
        while y0 + 1.2 * k <= y1 + 1e-6:
            n += _stub_via(R, x - inward * 1.0, y0 + 1.2 * k)
            k += 1
        for l in (ls[0], ls[-1]):
            yc = (pads.xy[(l, "1")][1] + pads.xy[(l, "2")][1]) / 2
            n += _stub_via(R, x + inward * 1.0, yc)
    return n


import revb_plan as RVB


def revb_copper(R, pads):
    """Rev B's GNSS front ends, the samplers' D feeds and clock legs, and the fanout's Q0/Q2 escapes, as
    gen/revb_plan.py draws them (the same geometry gen/placement.revb_parts placed the parts by).  Each segment and via
    is checked exactly against the copper already there, laid if clear and named if not.  Then the cans' insides are
    closed to every other net on the top layer and to every via, and the top and bottom layers over the chains' In2
    crossings to every track (B.Cu's ground fill is those lines' near reference).  Returns (segments, vias, refused)."""
    full = {}
    for name in R.nets:
        full.setdefault(name.split("/")[-1], name)
    chips = {r: pads.centre[r] for r in pads.centre if r[:3] in ("FL7", "FL8", "U70", "U80")}
    cu = []
    for lane in (0, 1):
        parts, c, exit_ = RVB.front_end(lane, chips)
        cu += c + RVB.sampler_d(lane, exit_, pads.xy[("U%d10" % (7 + lane), "2")])
    cu += RVB.clocks(lambda r, n: pads.xy[(r, n)])[1]
    cu += RVB.mux_lines(lambda r, n: pads.xy[(r, n)])
    cu += RVB.u104_supply(lambda r, n: pads.xy[(r, n)])
    ns = nv = 0
    refused = []
    for c in cu:
        net = full.get(c[1])
        if net is None:
            refused.append("no net %s" % c[1])
            continue
        if c[0] == "via":
            x, y = c[2]
            size = tuple(c[3]) if len(c) > 3 else RT.VIA      # (layout agent 7: a planned via may name its size, e.g.
            #                                                    the 0.3/0.15 svia R1407's ground takes, the clock-skew helper)
            box = (x - 1.0, y - 1.0, x + 1.0, y + 1.0)
            copper = {L: local_copper(R, L, box) for L in range(RR.NL)}
            why = []
            for L in range(RR.NL):
                _clear_of(copper[L], net, (x, y), (x, y), size[0] / 2 + RR.CLEAR, why)
            if why:
                refused.append("via %s at (%.2f, %.2f): %s" % (c[1], x, y, ", ".join(sorted(set(why))[:4])))
                continue
            if net == "GND" and FAST_HALO:
                # (the gates helper) the plan's own fast vias count whether laid yet or not: the placement's return
                # vias (place_rf.return_vias, sized on 6 layers) and a pad's planned ground via are dropped here, and
                # pair_gnd_vias / return_vias / GND FINAL lay the pair's ground via by the 8-layer rule
                in2 = {n.split("/")[-1] for n in IN2_FIRST}
                ex = []
                for c2 in cu:
                    if c2[0] == "via" and c2[1].split("/")[-1] in in2:
                        vx, vy = c2[2]
                        J_ = {RR.LAYERS[c3[2]] for c3 in cu if c3[0] == "track" and c3[1] == c2[1] and any(
                            abs(q_[0] - vx) < 0.05 and abs(q_[1] - vy) < 0.05 for q_ in (c3[3][0], c3[3][-1]))}
                        ex.append((vx, vy, tuple(sorted((J_ or {"F.Cu"}) | {"In2.Cu"}))))
                ok_, why_ = FV.gnd_ok((x, y), ex)
                if ok_ and not gnd_halo_ok(R, x, y):
                    ok_, why_ = False, "inside a fast via's hole"
                if not ok_:
                    print("   PLANNED GROUND VIA at (%.2f, %.2f) not laid: %s (FAST_HALO)" % (x, y, why_), flush=True)
                    continue
            R.via(net, x, y, size)
            nv += 1
            continue
        _, _, L, pts, w = c
        for p, q in zip(pts, pts[1:]):
            if math.hypot(q[0] - p[0], q[1] - p[1]) < 1e-6:
                continue
            box = (min(p[0], q[0]) - 1.5, min(p[1], q[1]) - 1.5, max(p[0], q[0]) + 1.5, max(p[1], q[1]) + 1.5)
            why = []
            # the rules' 0.15 mm, not the grid's 0.16: a line as wide as the pad it leaves, along the pad's axis, is as
            # far from the neighbouring pins as the pad is (0.15 mm at the LNA's 0.4 mm pitch); the grid's margin
            # refused every LNA pin's line
            if not _clear_of(local_copper(R, L, box), net, p, q, w / 2 + 0.1499, why):
                refused.append("%s on %s (%.2f, %.2f)-(%.2f, %.2f): %s" % (c[1], RR.LAYERS[L], p[0], p[1], q[0], q[1],
                                                                          ", ".join(sorted(set(why))[:4])))
                continue
            R.track(net, L, p, q, w)
            ns += 1
    # each B8666's GNSS port (pad 4) to its 49.9 ohm termination, straight out along the pad's row: the pad sits 0.1025 mm
    # from the part's ground bar, so the grid router (0.16 mm) can never leave it (every route since rev B failed these
    # four nets in 0 steps).  The part's own pads at the rules' 0.10 mm (gen/project.py "B8666 necks"), the rest at 0.15.
    for (ref, num), net in sorted(pads.net.items()):
        if num != "4" or pads.fp.get(ref, "") != "RF360_SMD1713-10P_1.7x1.3mm":
            continue
        others = [k for k in pads.of.get(net, []) if k != (ref, num)]
        if len(others) != 1:
            continue
        p, q = pads.xy[(ref, num)], pads.xy[others[0]]
        box = (min(p[0], q[0]) - 1.5, min(p[1], q[1]) - 1.5, max(p[0], q[0]) + 1.5, max(p[1], q[1]) + 1.5)
        cop = local_copper(R, 0, box)
        own = [c for c in cop if c[4].startswith(ref + ".")]
        rest = [c for c in cop if not c[4].startswith(ref + ".")]
        why = []
        if _clear_of(rest, net, p, q, 0.125 + 0.1499, why) and _clear_of(own, net, p, q, 0.125 + 0.0999, why):
            R.track(net, 0, p, q, 0.25)
            ns += 1
        else:
            refused.append("%s GNSS port tie: %s" % (ref, ", ".join(sorted(set(why))[:4])))
    # the cans: nothing else on their top layer, no other via in them
    import outline as O
    for (x0, y0, x1, y1) in O.FRAMES.values():
        R.keepout(x0 + 0.35, y0 + 0.35, x1 - 0.35, y1 - 0.35, [0], via=True)
    # over and under each In2 crossing of a chain: no track on F.Cu or B.Cu within 0.5 mm of it
    # DroneChirp-ECP5: under every In2 RF segment revb_plan lays (0.22 mm, W_RF_IN2: the GNSS chains' crossings, the
    # fanout's Q0/Q2 escapes), no track on In3 within 0.5 mm: In3's ground fill, 0.2028 mm below, is the stripline's
    # lower reference (B.Cu was the pod's, 1.07 mm under In1 there; it keeps its keep-out for the chains)
    for c in cu:
        if c[0] == "track" and c[2] == 1 and (c[1].startswith("G") or abs(c[4] - RVB.W_RF_IN2) < 1e-6):
            for p, q in zip(c[3], c[3][1:]):
                # (layout agent 4, 2026-11-26: In3 only.  On this stack B.Cu is under In3's fill and In4's solid ground,
                # so a B track there does not see the In2 line; the pod's B keep-out walled R1407.1 (CLK_S1_P's
                # pull-down, under G1_D's In2 line) in on B in every build: la4_diag1's postage stamp)
                if not ST.L8:                     # (8 layers: In3 is a solid plane; index 3, In5, does not see it)
                    R.keepout(min(p[0], q[0]) - 0.5, min(p[1], q[1]) - 0.5, max(p[0], q[0]) + 0.5, max(p[1], q[1]) + 0.5,
                              [3], via=False)
                if abs(c[4] - RVB.W_RF_IN2) < 1e-6:
                    in2_line_keepout(R, p, q, c[1])
    # (P30 helper) the branch rule on the copper planned so far (the BGA escapes and this plan; branch_rule below)
    branch_rule(R, pads)
    return ns, nv, refused


# (Layout agent 7, P30 helper, 2026-11-26; the coordinator, from S2h's land model of p30b and P27's tap rule) no planned
# branch over BRANCH_MAX off a 5 Gb/s line: on every net along a leg of sim/pair_skew.py's 5 GHz rows (the leg's first
# net and the net past each series part), each pad that is not the leg's (its start, its series parts, its end) is a
# tap.  A tap on planned copper that a planned segment passes through, or that two planned segments meet at, is on the
# line; one with a single planned segment is a branch, measured along the planned copper to the first junction, other
# pad or open end.  Taps with no planned copper are counted as left to the router (P27 asks none of those either).
# Run at the end of revb_copper (a line in the log); a second call after plan_and_route's leg_ties would add the
# flip-flop legs' planned taps (P27's own), which are laid later.
BRANCH_MAX = 1.0
BRANCH_EXEMPT = {"G0_D": ("C702",), "G1_D": ("C802",)}   # the GNSS chain's own line into D (LNA4's matched output)
_PS_ROWS5 = None


def _pair_skew_rows_5g():
    """[(first net, start ref, [series refs], end ref)] for both legs of every 5 GHz sim/pair_skew.py row (cached)."""
    global _PS_ROWS5
    if _PS_ROWS5 is None:
        import subprocess
        code = ("import sys, json; sys.path.insert(0, 'sim'); import pair_skew as P; "
                "print(json.dumps([[s[0], s[1], list(s[2]), s[3]] for r in P.PAIRS_BY_BOARD[%r] if r[2] >= 4.9e9 "
                "for s in (r[3], r[4])]))" % BI.NAME)
        try:
            r = subprocess.run(["/usr/bin/python3", "-c", code], cwd=BI.ROOT, capture_output=True, text=True, timeout=120,
                               env={k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "LD_"))})
            _PS_ROWS5 = [tuple(x) for x in json.loads(r.stdout.strip().splitlines()[-1])]
        except Exception as e:
            print("   branch rule: pair_skew's rows not read (%s)" % e, flush=True)
            _PS_ROWS5 = []
    return _PS_ROWS5


def branch_rule(R, pads, limit=BRANCH_MAX):
    """BRANCH_MAX above: prints a summary line and one line per planned branch over `limit`.  Returns that list."""
    nets = {}
    for net0, a, series, b in _pair_skew_rows_5g():
        cur, refs, chain = net0.split("/")[-1], {a, b} | set(series), []
        chain.append(cur)
        for ref in series:
            nx = {(pads.net.get(k) or "").split("/")[-1] for k in pads.xy if k[0] == ref} - {cur, ""}
            if len(nx) != 1:
                break
            cur = nx.pop()
            chain.append(cur)
        for n in chain:
            if n != "GND":
                nets.setdefault(n, set()).update(refs)
    segs, boxes, vias = {}, {}, {}
    for t in R.board.GetTracks():
        n = t.GetNetname().split("/")[-1]
        if n not in nets:
            continue
        if t.GetClass() == "PCB_VIA":                           # (it joins its layers' ends at one point: node())
            vias.setdefault(n, []).append(tuple(R.B(t.GetPosition())) + (pcbnew.ToMM(t.GetWidth(pcbnew.F_Cu)) / 2,))
        else:
            segs.setdefault(n, []).append((R.B(t.GetStart()), R.B(t.GetEnd()), pcbnew.ToMM(t.GetWidth()) / 2))
    for fp in R.board.GetFootprints():
        for p in fp.Pads():
            n = p.GetNetname().split("/")[-1]
            if n in nets and p.GetNumber():
                bb = p.GetBoundingBox()
                x0, y0 = R.B(pcbnew.VECTOR2I(bb.GetX(), bb.GetY()))
                x1, y1 = R.B(pcbnew.VECTOR2I(bb.GetRight(), bb.GetBottom()))
                boxes.setdefault(n, []).append(("%s.%s" % (fp.GetReference(), p.GetNumber()), fp.GetReference(),
                                                (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))))
    inside = lambda q, b: b[0] - 1e-3 <= q[0] <= b[2] + 1e-3 and b[1] - 1e-3 <= q[1] <= b[3] + 1e-3

    def box_dist(a, c, b):
        if inside(a, b) or inside(c, b):
            return 0.0
        pts = [(b[0], b[1]), (b[2], b[1]), (b[2], b[3]), (b[0], b[3])]
        return min(_seg_seg(a, c, pts[i - 1], pts[i]) for i in range(4))
    over, on, left = [], 0, []
    for n, refs in sorted(nets.items()):
        S, P = segs.get(n, []), boxes.get(n, [])

        def node(q):
            for name, _, b in P:
                if inside(q, b):
                    return ("pad", name)
            return ("pt", round(q[0], 3), round(q[1], 3))
        adj = {}
        for i, (a, c, hw) in enumerate(S):
            na, nc = node(a), node(c)
            if na != nc:
                ln = math.hypot(c[0] - a[0], c[1] - a[1])
                adj.setdefault(na, []).append((nc, ln, i))
                adj.setdefault(nc, []).append((na, ln, i))
        for name, ref, b in P:
            if ref in refs or ref in BRANCH_EXEMPT.get(n, ()):
                continue
            here = ("pad", name)
            deg = len(adj.get(here, []))
            if deg >= 2 or any(not inside(a, b) and not inside(c, b) and box_dist(a, c, b) <= hw for a, c, hw in S) or \
                    (deg == 0 and any(box_dist((vx, vy), (vx, vy), b) <= vr + 0.01 for vx, vy, vr in vias.get(n, []))):
                on += 1                                         # (the last: its pad abuts a via of the line, TAP_PAD)
                continue
            if deg == 0:
                left.append(name)
                continue
            cur, last, length = here, None, 0.0
            vset = {(round(vx, 3), round(vy, 3)) for vx, vy, _ in vias.get(n, [])}
            while length < 100.0:
                if cur != here and (cur[0] == "pad" or len(adj.get(cur, [])) != 2 or cur[1:] in vset):
                    break                                       # (a via: where a planned stub meets the line or
                nxt = [e for e in adj.get(cur, []) if e[2] != last]           # the router takes it on)
                if not nxt:
                    break
                cur, ln, last = nxt[0]
                length += ln
            if cur[0] == "pad":
                end = cur[1]
            elif cur[1:] in vset:
                end = "a via at (%.2f, %.2f)" % cur[1:]
            elif len(adj.get(cur, [])) >= 3:
                end = "a junction at (%.2f, %.2f)" % cur[1:]
            else:
                end = "an open end at (%.2f, %.2f) (the router's)" % cur[1:]
            if length > limit:
                over.append("%s (%s): %.2f mm of planned copper to %s" % (name, n, length, end))
            else:
                on += 1
    print("copper: branch rule (no planned branch over %.1f mm off a 5 Gb/s line, P27 / S2h): %d taps on or within it, "
          "%d over; %d taps with no planned copper, left to the router%s" % (
              limit, on, len(over), len(left), (": " + " ".join(sorted(left)[:14]) + (" ..." if len(left) > 14 else ""))
              if left else ""), flush=True)
    for o in over:
        print("   BRANCH OVER %.1f MM: %s" % (limit, o), flush=True)
    return over


# ---------------------------------------------------------------------------------------------
# DroneChirp-ECP5: the digital region.  The FPGA's and the eMMC's escapes are planned by gen/bga.py (via-in-pad 0.3/0.15,
# 0.1 mm tracks inside the ball fields, the SerDes pairs south on F.Cu); laid here as fixed copper before anything else,
# as revb_copper lays the pod's plan, and the ball fields are then closed to the router (bga_keepouts), so every FPGA and
# eMMC net starts from its escape's end, 1 mm past the FPGA's body (0.5 mm past the eMMC's).  The supply balls have a via
# each: GND reaches In1 and In4; +1V2 and VCCIO's +3V3 the islands under the core (gen/bga.islands, poured here); the
# SerDes rails and VCCAUX leave by rail_escapes.
BGA_CHIPS = (BGA.REF, BGA.EMMC)
RAIL_W = 0.2                  # a rail's escape inside the ball field: 0.15 mm to the next row's via pads at 0.4 mm
_PLAN = []


def plan_obj():
    """gen/placement's Plan with build/placement.json's positions: gen/bga.py plans on its pad model (gen/board.verify
    has checked that model against pcbnew's pads, to 0.02 mm)."""
    if not _PLAN:
        import json
        P = PL.Plan()
        path = os.environ.get("DRONECHIRP_PLACEMENT", os.path.join(BI.ROOT, "build", "placement.json"))
        for ref, pos in json.load(open(path))["place"].items():
            if ref in P.comps:
                P.pos[ref] = tuple(pos)
        _PLAN.append(P)
    return _PLAN[0]


def rail_escapes(P):
    """The FPGA's supply balls that no island takes, out of the ball field on an inner layer each, to the east face's exit
    line (gen/bga.EXIT): rows T-V hold the SerDes and PLL rails (row R between them and the core has no balls, and east
    of column 15 rows R-V are unconnected), VCCAUX its four corners of the core ring.  Each a 0.2 mm run along a midline
    between two ball rows, a stub from each of its balls' vias: on In3 +1V2_HRX (above row T) and +1V2_HTX (below it),
    VCCAUX's two pairs (rows F and P: outside the +1V2 island, which is In3's); on In2, below the +3V3 island, VCCA's
    four balls (columns 6 and 15 of rows T and U) and VCCAUXA's row V.  The router takes each on from its exit to its
    bead.  Each run is checked against the escape plan (gen/bga.Escape.ok: its tracks, ball lands and via pads, at
    0.1 mm); returns (copper, refused)."""
    E = BGA._escape(P)
    X = BGA.EXIT
    b = lambda ball: E.balls[ball][:2]
    out, bad = [], []
    # (the long-nets helper, 2026-11-27, layout agent 8's request) this function's own runs, which E.ok (the escape plan's
    # tracks, lands and vias) does not see: every candidate is checked against them too, so two rails' runs can never
    # cross or crowd (rp10's freed U18 let +2V5_AUXA's U-V midline through, onto +1V2_VCCA's second run).  Kept here,
    # not added to the cached escape plan, so nothing else the plan checks changes.
    laid = []

    def clear_of_laid(L, pts, w, net, what):
        for a, c in BGA._segs(pts):
            for (L2, p, q, w2, n2) in laid:
                if L2 == L and n2 != net and BGA.segdist(a, c, p, q) < BGA.CLR + (w + w2) / 2 - 1e-9:
                    print("copper: rail escape refused: %s's %s on %s would cross or crowd %s's run (%.2f, %.2f)-(%.2f, %.2f)"
                          % (net, what, BGA.LAYER_NAME[L], n2, p[0], p[1], q[0], q[1]), flush=True)
                    return False
        return True

    def take(L, net, pts, w):
        laid.extend((L, a, c, w, net) for a, c in BGA._segs(pts))
        out.append(("track", net, L, [E.to_board(q) for q in pts], w))

    def run(L, main, balls, v):
        net = E.balls[balls[0]][2]
        for ball in balls:
            if E.balls[ball][2] != net:
                bad.append("%s is %s, not %s" % (ball, E.balls[ball][2], net))
                return
        segs = [main] + [[b(m), (b(m)[0], v)] for m in balls[1:]]
        for pts in segs:
            if not E.ok(L, pts, RAIL_W, net) or not clear_of_laid(L, pts, RAIL_W, net, "run"):
                bad.append("%s on %s: %s" % (net, BGA.LAYER_NAME[L], pts))
                continue
            take(L, net, pts, RAIL_W)

    vT, vU, vV, vP, vF = b("T6")[1], b("U6")[1], b("V10")[1], b("P6")[1], b("F6")[1]
    h = BGA.PITCH / 2
    run(BGA.IN3, [b("T8"), (b("T8")[0], vT - h), (X, vT - h)], ["T8", "T9", "T12"], vT - h)              # +1V2_HRX
    run(BGA.IN3, [b("T7"), (b("T7")[0], vT + h), (X, vT + h)], ["T7", "T10", "T11", "T14"], vT + h)      # +1V2_HTX
    run(BGA.IN3, [b("P6"), (b("P6")[0], vP + h), (X, vP + h)], ["P6", "P15"], vP + h)                    # +2V5_AUX
    run(BGA.IN3, [b("F6"), (b("F6")[0], vF + h), (X, vF + h)], ["F6", "F15"], vF + h)
    run(BGA.IN2, [b("T6"), b("U6")], ["T6"], None)                                                       # +1V2_VCCA
    run(BGA.IN2, [b("T15"), b("U15")], ["T15"], None)
    run(BGA.IN2, [(b("T6")[0], vT + h), (X, vT + h)], ["T6", "U6", "T15", "U15"], vT + h)

    # (power helper 2, 2026-11-26, the coordinator's S3b fixes 1 and 3) run_whole: a run laid only if its main and every
    # stub pass E.ok, else nothing of it (run() above lays what passes, which left VCCAUXA three dangling stubs)
    def run_whole(L, main, balls, v, what="midline"):
        net = E.balls[balls[0]][2]
        segs = [main] + [[b(m), (b(m)[0], v)] for m in balls[1:]]
        if any(E.balls[m][2] != net for m in balls) or not all(E.ok(L, pts, RAIL_W, net) for pts in segs):
            return False
        if not all(clear_of_laid(L, pts, RAIL_W, net, what) for pts in segs):
            return False
        for pts in segs:
            take(L, net, pts, RAIL_W)
        return True

    # +1V2_VCCA's second run, on In2 along the U-V midline from U6 (U15's stub) to column 16.5, where it joins the T-U run
    # between U16 and U17 (no vias there), and the T-U run at 0.6 mm from column 15.1 to 17.4 (rows T and U have no vias
    # east of column 15 but ALERT_N's at U18): S3b found 12.5 of VCCA's 15.7 mV (1.31 %) in the one 0.2 mm In2 run, which
    # the ball rows cap at 0.2 mm, and no room under the ball field on F or B for the 0.6 mm feed to C1073 (B.Cu: the
    # 0402 rows and a via at every ball of rows T-V).  (pw2_1's first try, a second run on In3 joined outside the field,
    # walled in the HTX and HRX run ends there.)
    xj, xw = b("U15")[0] + 1.2, b("U15")[0] + 1.9
    if not run_whole(BGA.IN2, [b("U6"), (b("U6")[0], vU + h), (xj, vU + h), (xj, vT + h)], ["U6", "U15"], vU + h):
        bad.append("+1V2_VCCA's second run on In2.Cu (U-V midline)")
    elif E.ok(BGA.IN2, [(b("U15")[0] + 0.1, vT + h), (xw, vT + h)], 0.6, E.balls["U6"][2]) and \
            clear_of_laid(BGA.IN2, [(b("U15")[0] + 0.1, vT + h), (xw, vT + h)], 0.6, E.balls["U6"][2], "0.6 mm T-U piece"):
        take(BGA.IN2, E.balls["U6"][2], [(b("U15")[0] + 0.1, vT + h), (xw, vT + h)], 0.6)
    else:
        bad.append("+1V2_VCCA's 0.6 mm T-U piece east of U15")
    # +2V5_AUXA: the V-W midline on In2, as laid since pl_final, else the U-V midline.  (The long-nets helper,
    # 2026-11-27: the U-V midline came first while ALERT_N's U18 stub shut it at the exit; with ALERT_N gone (rp10) it
    # opened and AUXA's run there crossed +1V2_VCCA's second run on the same midline, which E.ok does not see.)
    if not (run_whole(BGA.IN2, [b("V10"), (b("V10")[0], vV + h), (X, vV + h)], ["V10", "V11", "V17", "V18"], vV + h,
                      "V-W midline") or
            run_whole(BGA.IN2, [b("V10"), (b("V10")[0], vV - h), (X, vV - h)], ["V10", "V11", "V17", "V18"], vV - h,
                      "U-V midline")):
        bad.append("+2V5_AUXA on In2.Cu: neither the U-V nor the V-W midline")
    return out, bad


def dig_pours(P):
    """The digital region's pours, supply_pours' format (net, layer, polygon, priority, clearance, min width, connection):
      - the islands under the core (gen/bga.islands): +1V2 on In3, its arm out through rows K-N on to the core buck's
        sense resistor R1324 (x 56.5); VCCIO's +3V3 on In2, its arm through rows K-L only (SPARE3_0's escape runs on In2
        along the K-N band's row M/N midline) and on to x 60, under the In3 pour's edge, where a via joins the two.  Both
        solid, 0.15 mm off the other nets' via pads at 0.8 mm (ECP5-2ADC-2DAC's islands: 0.15 mm, 0.15 mm wide), and
        a via counts as on them 0.2 mm in (their ring balls are 0.35 mm inside the outline);
      - +3V3 on In3 over the digital region (the board's power layer there; In2 keeps its signals), less a notch round
        the FPGA, its escapes' ends, the SerDes corridor south of it and the core and SerDes regulators east of it
        (x 28.5-58 from y -29.5, to x 67 below y -8), and a hole round every In3 escape's end still inside it (the
        eMMC's CLK), where the router takes that net to another layer."""
    E = BGA._escape(P)
    fx, fy = E.pos[0], E.pos[1]
    out = []
    hh = {"+1V2": 2 * BGA.PITCH + 0.75, "+3V3": 4 * BGA.PITCH + 0.75}      # gen/bga.islands' half widths
    # (the power helper of layout agent 3, 2026-11-26, S3b's fix 5) +1V2's In3 arm 5.8 mm wide (v -2.9 to 2.9; it was
    # -0.8 to 2.0, 2.8 mm, 9.1 mV of the core's 12.2 mV at 1.0 A on gate_m1), between the +2V5_AUX rail escapes on In3 at
    # v -3.2 and +3.2 (rail_escapes: rows F and P, to the exit line) and the fill's 0.15 mm off them
    for net, L, (v0, v1), u1 in (("+1V2", BGA.IN3, (-2.9, 2.9), 15.5), ("+3V3", BGA.IN2, (-0.8, 1.0), 19.0)):
        h = hh[net]
        pts = [E.to_board(q) for q in ((-h, -h), (h, -h), (h, v0), (u1, v0), (u1, v1), (h, v1), (h, h), (-h, h))]
        poly = RT.Holed(pts)
        poly.margin = 0.2
        out.append((net, (_PL(ST.POUR_DIG) if L == BGA.IN3 else pcbnew.In2_Cu), poly, 2, 0.15, 0.15, "solid"))
    top, bot, W = _O.DIG_Y0 + 0.5, _O.TONGUE[2] - 0.5, _O.W
    # (the layout rework agent, 2026-11-26: the west edge of the notch 13.5 mm out, the escape-end zone's edge, was 12.5:
    # the W face's In3 escapes, which must leave In3 before the pour, had 3 mm from their ends)
    outline = [(0.5, top), (W - 0.5, top), (W - 0.5, bot), (fx + 26.0, bot), (fx + 26.0, fy + 6.5), (fx + 17.0, fy + 6.5),
               (fx + 17.0, fy - 15.0), (fx - 13.5, fy - 15.0), (fx - 13.5, bot), (0.5, bot)]
    outline = outline[:7] + _in3_fingers(fy - 15.0) + outline[7:]   # (DRONECHIRP_IN3_SDRAM; none by default)
    ex = list(BGA.exits(P).values()) + list(BGA.emmc_exits(P).values())
    holes = []
    for L, x, y in ex:
        if L == BGA.IN3 and RT.point_in_poly(x, y, outline):
            holes.append([(x - 0.9, y - 0.9), (x + 0.9, y - 0.9), (x + 0.9, y + 0.9), (x - 0.9, y + 0.9)])
    if DIG_IN3 != "none":                         # (the routing agent's trial knob, DRONECHIRP_DIG_IN3)
        out.append(("+3V3", _PL(ST.POUR_DIG), RT.Holed(outline, holes), 1, 0.2, 0.25, "thermal"))   # (8 layers: In4)
    return out


# (the routing agent, 2026-11-25) a trial knob: "none" leaves the digital region's In3 +3V3 pour out, to measure what In3
# as a fourth signal layer there is worth to the signals (the rail is then joined by the router, after the signals)
DIG_IN3 = os.environ.get("DRONECHIRP_DIG_IN3", "full")
# (layout agent 7's router-experiments helper, 2026-11-26) DRONECHIRP_IN3_SDRAM=1: the In3 +3V3 pour backs off two strips
# along the SDRAM's flanks, fingers of the FPGA notch from its north edge (y -29.5) to y -54: x 34.0-37.6 (between U1304
# and the west pin row's fan-out vias) and x 50.6-55.8 (the east row's fan-out to U1305's caps).  In3 is GND fill
# there, and the river's and the north block's signals may run on it (la7_c1/s3 had no In3 track north of y -30).  No
# In2 50 ohm line runs over them.  "x0:x1,x0:x1@ytop" for other strips.  Off by default.
IN3_SDRAM = os.environ.get("DRONECHIRP_IN3_SDRAM", "0")


def _in3_fingers(y0):
    """The outline points of IN3_SDRAM's strips, east to west, cut into the notch's north edge at y0."""
    if IN3_SDRAM in ("", "0"):
        return []
    xs, _, yt = ("34.0:37.6,50.6:55.8@-54.0" if IN3_SDRAM == "1" else IN3_SDRAM).partition("@")
    yt = float(yt or -54.0)
    out = []
    for a, b in sorted((tuple(float(v) for v in s.split(":")) for s in xs.split(",") if s), reverse=True):
        out += [(b, y0), (b, yt), (a, yt), (a, y0)]
    return out


def digital_copper(R, pads):
    """gen/bga.plan() and emmc_plan() and rail_escapes() as fixed copper, each item checked exactly against the copper
    already on the board (the other parts' pads: the decoupling on the bottom stands on the ball vias by design, so only
    another net counts) at the BGA rule's 0.1 mm.  Laid even where that check finds something (the escape is the only
    way out of the ball field): each such conflict is printed.  Returns (segments, vias, conflicts)."""
    P = plan_obj()
    rails, bad = rail_escapes(P)
    for b_ in bad:
        print("   RAIL ESCAPE REFUSED: " + b_)
    ns = nv = 0
    conflicts = []
    for ref, cu in ((BGA.REF, BGA.plan(P) + rails), (BGA.EMMC, BGA.emmc_plan(P))):
        cx, cy = pads.centre[ref]
        copper = {L: local_copper(R, L, (cx - 13, cy - 13, cx + 13, cy + 13)) for L in range(RR.NL)}
        for c in cu:
            net = c[1]
            if net not in R.nets:
                conflicts.append("no net %s" % net)
                continue
            if c[0] == "via":
                x, y = c[2]
                why = []
                for L in range(RR.NL):
                    _clear_of(copper[L], net, (x, y), (x, y), BGA.VIA[0] / 2 + 0.0999, why)
                if why:
                    conflicts.append("%s via (%.2f, %.2f): %s" % (net.split("/")[-1], x, y, ", ".join(sorted(set(why))[:3])))
                R.via(net, x, y, size=BGA.VIA)
                nv += 1
                continue
            _, _, L, pts, w = c
            for p, q in zip(pts, pts[1:]):
                if math.hypot(q[0] - p[0], q[1] - p[1]) < 1e-6:
                    continue
                why = []
                if not _clear_of(copper[L], net, p, q, w / 2 + 0.0999, why):
                    conflicts.append("%s on %s (%.2f, %.2f)-(%.2f, %.2f): %s" % (net.split("/")[-1], RR.LAYERS[L], p[0], p[1],
                                                                              q[0], q[1], ", ".join(sorted(set(why))[:3])))
                R.track(net, L, p, q, w)
                ns += 1
    return ns, nv, conflicts


def exit_band(R, P, out=1.5):
    """No via of any net, until the router starts (restore_novia), in the band round each ball field from its keep-out to
    `out` mm past its escapes' ends (DroneChirp-ECP5: the escapes leave the FPGA's faces at 0.4 mm pitch on F.Cu, too
    close for a via between them, and the first route's ground and rail fan-out vias beside the ring capacitors stood on
    them: SDRAM_A0's end had a +3V3 via 0.4 mm past it and was walled in alone).  Returns what to put back."""
    saved = []
    for E, half, ex in ((BGA._escape(P), BGA.MID * BGA.PITCH, BGA.EXIT), (BGA._emmc(P), 6.5 * BGA.EMMC_PITCH,
                                                                         max(BGA.EMMC_BODY) + 0.5)):
        # (layout agent 7's escape helper: DRONECHIRP_EXIT_BAND_OUT widens the FPGA's band, e.g. over exit_stacks' runs)
        m = ex + (float(os.environ.get("DRONECHIRP_EXIT_BAND_OUT", out)) if ex == BGA.EXIT else out)
        pts = [E.to_board((sx * m, sy * m)) for sx in (-1, 1) for sy in (-1, 1)]
        i0, j0, i1, j1 = R.g.box(min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts))
        for j in range(j0, j1 + 1):
            for i in range(i0, i1 + 1):
                k = j * R.g.nx + i
                saved.append((k, R.g.novia[k]))
                R.g.novia[k] = 1
    return saved


def exit_vias(R, P, mode="need"):
    """(the layout rework agent, 2026-11-26; DRONECHIRP_EXIT_VIAS=need|all, in place of exit_fans for the FPGA) The
    escapes leave each face in 0.4 mm lanes: the ball rows (odd lanes) carry only the outer ring's straight F.Cu lines,
    the midlines (even lanes) one track per layer.  A via straight out of an end stands in its own lane on every layer,
    so it walls in any other end in that lane (the stacked midlines: exit_fans' rows of vias shut 33-34 escape nets in
    at every c3 first pass).  Here an end gets a via only when no other end (nor a rail escape) shares its lane, 0.6 mm
    out in a ball-row lane and 0.9 mm in a midline (two vias in neighbouring lanes 0.4 apart then stand 0.5 mm apart,
    and a line in a neighbouring lane passes a via 0.4 mm off, the 0.385 mm a 0.15 mm line needs), else 0.6 mm further.
    "need": only ends whose net must change layer (an F.Cu end bound for a bottom part, across the cold slot or more
    than gen/bga.DEST_NEAR away; a B.Cu end bound for a top part; every In3 end, In3 being the +3V3 pour past the
    notch); "all": every end alone in its lane.  Returns (vias laid, {reason: count} for the ends left without one)."""
    E = BGA._escape(P)
    ex = BGA.exits(P)
    cx, cy = E.pos[0], E.pos[1]
    serdes = {E.balls[b][2] for pair in BGA.SERDES for b in pair if b in E.balls}
    ball_of = {n: b for b, (u, v, n) in E.balls.items() if n}
    lanes = {}

    def face_lane(x, y):
        dx, dy = x - cx, y - cy
        if abs(dx) >= abs(dy):
            return ((1.0 if dx > 0 else -1.0), 0.0), int(round(dy / (BGA.PITCH / 2)))
        return (0.0, (1.0 if dy > 0 else -1.0)), int(round(dx / (BGA.PITCH / 2)))
    for net, (L, x, y) in ex.items():
        if net in serdes:
            continue
        lanes.setdefault(face_lane(x, y), []).append((net, L, x, y))
    rails, _ = rail_escapes(P)
    for c in rails:                               # a rail escape's end on the east face: its lane is taken
        x, y = c[3][-1]
        if abs(abs(x - cx) - BGA.EXIT) < 0.05:
            lanes.setdefault(face_lane(x, y), []).append((c[1], c[2], None, None))
    if mode == "stack":                           # (layout agent 7's escape helper: the stacked lanes too, exit_stacks)
        return exit_stacks(R, E, lanes, ball_of)
    why = collections.Counter()
    n = 0
    for (u, k), ends in sorted(lanes.items()):
        for net, L, x, y in ends:
            if x is None or net not in R.nets:
                continue
            side, dist, far = E.dest(ball_of[net]) if net in ball_of else ("F", 0.0, False)
            need = (L == BGA.F and not (side == "F" and not far)) or (L == BGA.B and (side == "F" or far)) or L == BGA.IN3
            if mode == "need" and not need:
                why["no layer change needed"] += 1
                continue
            if len(ends) > 1:
                why["stacked lane"] += 1
                continue
            box = (x - 3.0, y - 3.0, x + 3.0, y + 3.0)
            copper = {L_: local_copper(R, L_, box) for L_ in range(RR.NL)}
            d0 = 0.6 if k % 2 else 0.9
            for d in (d0, d0 + 0.6, d0 + 1.2):
                q = (x + u[0] * d, y + u[1] * d)
                if _via_free(R, copper, net, *q, r=SMALL_VIA[0] / 2) and \
                        _clear_of(copper[L], net, (x, y), q, 0.075 + RR.CLEAR) and _keep_free(R, L, (x, y), q):
                    R.track(net, L, (x, y), q, 0.15)
                    R.via(net, *q, size=SMALL_VIA)
                    n += 1
                    break
            else:
                why["no via spot"] += 1
    return n, why


# (layout agent 7's escape helper, 2026-11-26) exit_stacks' depths past the exit line tried for a stacked lane's via,
# and how far the stack's other ends run on past it
EXIT_STACK_X = (1.3, 1.5, 1.8, 2.1, 2.4)
EXIT_STACK_RUN = 0.6
# which end of a stacked lane keeps it and its via: "layer" (an In3 end, then one that must change layer, then an inner
# one) or "span" (the longest net, which autoroute's shortest-first order routes last; esc_span 31 escape nets in
# pieces against esc_stack's 34 with "layer")
EXIT_STACK_HOLD = os.environ.get("DRONECHIRP_EXIT_STACK_HOLD", "span")
# (the escape helper, after esc_span_fp1b: +1V2_HRX, +1V2_HTX and +2V5_AUXA in pieces at their rail escapes, boxed by
# the lone ends' vias 0.6 mm out in the lanes beside them, 0.4 mm off a rail the router widens) the lanes beside a rail
# escape get no via (a lone end there runs straight on instead) and no stepped-out end on the rail's layer
EXIT_STACK_RAIL = os.environ.get("DRONECHIRP_EXIT_STACK_RAIL", "1") == "1"


def exit_stacks(R, E, lanes, ball_of):
    """(layout agent 7's escape helper, 2026-11-26; DRONECHIRP_EXIT_VIAS=stack, in place of exit_fans for the FPGA)
    The FPGA's escapes leave each face in 0.4 mm lanes: a ball row's lane carries one F.Cu end, a midline's an F.Cu end
    with an In2/In3 (now and then B.Cu) end under it at the same point.  exit_fans' F.Cu fans stood a row of vias
    0.5 mm apart 1 mm past the ends across every lane, so the inner ends under them had a 1 mm strip along the face, and
    the first net routed along it walled in the rest (14 of the 18 FPGA nets in pieces in every la4_p0/la6_p0 seed were
    inner ends of stacked lanes, the others boxed in further out).  Here every lane holds one via at most, and that via
    is the last copper in its lane, so its net goes on straight out on a layer the lane leaves free:
      1. an end alone in its lane: a via straight out (exit_vias' depths, 0.6 mm in a ball row's lane, 0.9 in a
         midline's, else 0.6 or 1.2 mm further);
      2. a stacked lane: one end keeps the lane and gets a via EXIT_STACK_X past the exit line (an In3 end first, In3
         being the +3V3 pour past the notch, then an end whose net must change layer, then an inner end); each other end
         steps 45 degrees on its own layer into a neighbouring lane once past that lane's via (F.Cu and In3 one way, In2
         and B.Cu the other, and a lane with a via of its own takes two at most, so its net keeps two layers) and runs on
         EXIT_STACK_RUN past the stack's via; into a lane with no end of its own, it gets a via at its tip;
      3. a lane with a rail escape keeps no via: its other ends step out as in 2 (or its F.Cu end runs straight on);
         with EXIT_STACK_RAIL the lanes either side get no via either (a lone end there runs straight on) and no
         stepped-out end on the rail's layer, so the router can widen the rail.
    Lines 0.1 mm (gen/bga.W; a lone end's 0.15 as exit_vias), vias 0.3/0.15 (SMALL_VIA), each checked exactly against
    the copper already laid at the board's clearance.  A stack with no such plan runs on unstacked without its via, or
    else is left as exit_vias leaves it.  Returns (vias laid, {what: count})."""
    cx, cy = E.pos[0], E.pos[1]
    pit = BGA.PITCH / 2
    vr = SMALL_VIA[0] / 2
    w = BGA.W
    need_w = w / 2 + RR.CLEAR
    why = collections.Counter()
    n = 0
    vdepth = {}                                   # (u, k) -> depth past the exit line of the via in lane k
    taken = collections.defaultdict(set)          # (u, k) -> layers on which a line runs on in lane k past the front
    railside = set()                              # (u, k) beside a rail escape's lane: no via there (EXIT_STACK_RAIL)
    stacked = {key for key, ends in lanes.items() if len(ends) > 1}
    for (u, k), ends in lanes.items():
        for net, L, x, y in ends:
            if x is None:
                taken[(u, k)].add(L)              # a rail escape runs on in its lane
                if EXIT_STACK_RAIL:               # and is widened past it: no via beside it, and no stepped-out end
                    for k_ in (k - 1, k + 1):     # on its layer
                        taken[(u, k_)].add(L)
                        railside.add((u, k_))

    def at(u, k, d):
        tb = (0.0, 1.0) if u[1] == 0.0 else (1.0, 0.0)
        return (cx + u[0] * (BGA.EXIT + d) + tb[0] * k * pit, cy + u[1] * (BGA.EXIT + d) + tb[1] * k * pit)

    def need_of(net, L):
        side, dist, far = E.dest(ball_of[net]) if net in ball_of else ("F", 0.0, False)
        return (L == BGA.F and not (side == "F" and not far)) or (L == BGA.B and (side == "F" or far)) or L == BGA.IN3

    def seg(net, a, b):
        h = w / 2
        return (net, "seg", (a, b, h), (min(a[0], b[0]) - h, min(a[1], b[1]) - h, max(a[0], b[0]) + h,
                                        max(a[1], b[1]) + h), "plan")

    def disc(net, q):
        return (net, "disc", (q[0], q[1], vr), (q[0] - vr, q[1] - vr, q[0] + vr, q[1] + vr), "plan via")

    def line_ok(cp, net, L, pts, need=need_w):
        return all(_clear_of(cp[L], net, a, b, need) and _keep_free(R, L, a, b) for a, b in zip(pts, pts[1:]))

    # 1. the lone ends
    for (u, k), ends in sorted(lanes.items()):
        if len(ends) != 1 or ends[0][2] is None or ends[0][0] not in R.nets:
            continue
        net, L, x, y = ends[0]
        copper = {L_: local_copper(R, L_, (x - 3.0, y - 3.0, x + 3.0, y + 3.0)) for L_ in range(RR.NL)}
        if (u, k) in railside:                    # beside a rail: no via; it runs straight on past the stacks' vias
            d = EXIT_STACK_X[0] + EXIT_STACK_RUN
            q = (x + u[0] * d, y + u[1] * d)
            if line_ok(copper, net, L, [(x, y), q]):
                R.track(net, L, (x, y), q, w)
            taken[(u, k)].add(L)
            why["lone end beside a rail: no via"] += 1
            continue
        d0 = 0.6 if k % 2 else 0.9
        for d in (d0, d0 + 0.6, d0 + 1.2):
            q = (x + u[0] * d, y + u[1] * d)
            if _via_free(R, copper, net, *q, r=vr) and line_ok(copper, net, L, [(x, y), q], 0.075 + RR.CLEAR):
                R.track(net, L, (x, y), q, 0.15)
                R.via(net, *q, size=SMALL_VIA)
                vdepth[(u, k)] = d
                n += 1
                why["lone end: via"] += 1
                break
        else:
            taken[(u, k)].add(L)
            why["lone end: no via spot"] += 1

    # 2. and 3. the stacked lanes
    def prio_layer(e):
        return (e[1] == BGA.IN3, need_of(e[0], e[1]), e[1] != BGA.F, -e[1])

    def prio(e):
        if EXIT_STACK_HOLD == "span":             # the net routed last (autoroute: shortest first) keeps the via
            return (span(R, e[0]), e[1] == BGA.IN3, -e[1])
        return prio_layer(e)
    pref = {BGA.F: (1, -1), BGA.IN3: (1, -1), BGA.IN2: (-1, 1), BGA.B: (-1, 1)}
    for (u, k) in sorted(stacked):
        ends = lanes[(u, k)]
        mem = [e for e in ends if e[2] is not None and e[0] in R.nets]
        if not mem:
            continue
        rail = any(e[2] is None for e in ends)
        x0, y0 = at(u, k, 1.5)
        copper = {L_: local_copper(R, L_, (x0 - 4.0, y0 - 4.0, x0 + 4.0, y0 + 4.0)) for L_ in range(RR.NL)}
        plan = None
        hold0 = None if rail else max(mem, key=prio)
        holds = [h for h in ([hold0] + ([max(mem, key=prio_layer)] if hold0 else [])) if h]
        holds = [h for i, h in enumerate(holds) if h not in holds[:i]]
        # with a via for the end that keeps the lane at each depth in turn (the layer order's choice after the span's),
        # else no via (it runs straight on)
        tries = [(X, h, True) for h in holds for X in EXIT_STACK_X] + [(EXIT_STACK_X[0], hold0, False)]
        if (u, k) in railside:                    # beside a rail: no via in this lane
            tries = tries[-1:]
        if rail and EXIT_STACK_RAIL:              # a rail's lane: else its F.Cu end runs straight on beside the rail
            tries += [(EXIT_STACK_X[0], e, False) for e in mem if e[1] == BGA.F]
        for X, hold, with_via in tries:
            cp = {L_: list(copper[L_]) for L_ in range(RR.NL)}
            lines, vias, claim, tips = [], [], collections.defaultdict(set), []
            ok = True
            for net, L, x, y in [e for e in mem if e is not hold]:
                got = None
                # the neighbouring lane with fewer lines in it first, then F.Cu and In3 one way, In2 and B.Cu the other;
                # a lane with a via of its own takes two (three if nothing else serves: a four-high stack)
                for cap, s in [(c_, s_) for c_ in (2, 3) for s_ in sorted(pref[L], key=lambda s_: (
                        len(taken[(u, k + s_)] | claim[(u, k + s_)]), pref[L].index(s_)))]:
                    if got:
                        break
                    k2 = k + s
                    have = taken[(u, k2)] | claim[(u, k2)]
                    if (u, k2) in stacked or L in have or ((u, k2) in vdepth and len(have) >= cap):
                        continue
                    a0 = 0.2 if (u, k2) not in vdepth else vdepth[(u, k2)] + 0.1
                    for a in (a0, a0 + 0.1, a0 + 0.2, a0 + 0.3):
                        tipd = max(X + EXIT_STACK_RUN, a + pit + 0.3)
                        pts = [(x, y), (x + u[0] * a, y + u[1] * a), at(u, k2, a + pit), at(u, k2, tipd)]
                        if line_ok(cp, net, L, pts):
                            got = (k2, pts, tipd)
                            break
                    if got:
                        break
                if got is None:
                    if os.environ.get("DRONECHIRP_EXIT_STACK_DEBUG"):
                        print("   exit_stacks: lane %d %s, X %.1f, hold %s: no step for %s/%s (%s)" % (
                            k, u, X, hold and hold[0].split("/")[-1], net.split("/")[-1], RR.LAYERS[L], "; ".join(
                                "lane %d: %s%s" % (k + s_, sorted(taken[(u, k + s_)] | claim[(u, k + s_)]),
                                                   " via" if (u, k + s_) in vdepth else "") for s_ in (-1, 1))))
                    ok = False
                    break
                k2, pts, tipd = got
                lines.append((net, L, pts))
                cp[L].extend(seg(net, a, b) for a, b in zip(pts, pts[1:]))
                claim[(u, k2)].add(L)
                tips.append((net, L, k2, pts[-1], tipd))
            if ok and hold is not None:
                net, L, x, y = hold
                q = (x + u[0] * X, y + u[1] * X)
                if with_via and _via_free(R, cp, net, *q, r=vr) and line_ok(cp, net, L, [(x, y), q]):
                    lines.append((net, L, [(x, y), q]))
                    vias.append((net, q, (u, k), X))
                elif not with_via:                # no via in this lane: the end that keeps it runs straight on
                    q = (x + u[0] * (X + EXIT_STACK_RUN), y + u[1] * (X + EXIT_STACK_RUN))
                    if line_ok(cp, net, L, [(x, y), q]):
                        lines.append((net, L, [(x, y), q]))
                    else:
                        ok = False
                else:
                    ok = False
            if ok:
                # a stepped-out end alone in a lane that had no end of its own: a via at its tip
                for net, L, k2, q, tipd in tips:
                    if (u, k2) not in lanes and (u, k2) not in vdepth and not taken[(u, k2)] and claim[(u, k2)] == {L} \
                            and _via_free(R, cp, net, *q, r=vr):
                        vias.append((net, q, (u, k2), tipd))
                        for L_ in range(RR.NL):
                            cp[L_].append(disc(net, q))
                plan = (X, hold, with_via, lines, vias, claim)
                break
        if plan is None:
            why["stacked lane left as it is (ends)"] += len(mem)
            print("   EXIT STACK left as it is: lane %d of face %s: %s" % (k, u, " ".join(
                "%s/%s" % (e[0].split("/")[-1], RR.LAYERS[e[1]]) for e in mem)), flush=True)
            continue
        X, hold, with_via, lines, vias, claim = plan
        for net, L, pts in lines:
            R.polyline(net, L, pts, w)
        for net, q, lane, d in vias:
            R.via(net, *q, size=SMALL_VIA)
            vdepth[lane] = d
            n += 1
        for key, ls in claim.items():
            taken[key] |= ls
        if hold is not None and not with_via:
            taken[(u, k)].add(hold[1])
        why["stacked lane: %s" % ("rail, ends stepped out" if hold is None else "via for one end" if with_via
                                  else "no via, ends stepped out")] += 1
        why["stepped-out ends"] += len(mem) - (hold is not None)
        why["stepped-out end: via in a free lane"] += sum(1 for v_ in vias if v_[2] != (u, k))
    return n, why


def exit_fans(R, P, refs=(BGA.REF, BGA.EMMC)):
    """The BGA escapes' ends fanned out like a chip's pins (fan(), its patterns and exact checks): each face's ends on
    each layer a line straight on and a 0.3/0.15 mm via in one row or two staggered rows, so every FPGA and eMMC net
    starts from a via with every layer to choose from.  The first routes (BGA-first) left the faces' ends to the router:
    at the 0.4 mm pitch of the F.Cu escapes no via fits beside an end, and the nets that turned or dropped a via first
    (FLASH_SCK's 0.58 mm from FLASH_IO1's end) walled in their neighbours, 69 of the FPGA's nets in the digital region.
    The SerDes pairs (south, F.Cu) keep their lines.  Returns how many ends have a via."""
    n = 0
    for ref, E, ex, half in ((BGA.REF, BGA._escape(P), BGA.exits(P), BGA.EXIT), (BGA.EMMC, BGA._emmc(P), BGA.emmc_exits(P),
                                                                                    None)):
        if ref not in refs:
            continue
        cx, cy = E.pos[0], E.pos[1]
        serdes = {E.balls[b][2] for pair in BGA.SERDES for b in pair if b in E.balls}
        # each layer's ends a pattern of their own, the inner layers' first and F.Cu's last: the first exit_fans fanned
        # F.Cu's ends first, and its double row of vias walled in every In2 and In3 end behind it (on the N face 27 of 27
        # F ends got a via and 0 of 19 inner ones; the digital placement helper's FAN_WHY build, 2026-11-25), and an end
        # on In2 or In3 without a via is held to its layer, In3 being the +3V3 pour past the notch; an F.Cu end without
        # one goes on along F.Cu.  (One pattern for a face's ends on all layers served 23 of them.)
        groups = {}
        for net, (L, x, y) in ex.items():
            if net in serdes or net not in R.nets:
                continue
            dx, dy = x - cx, y - cy
            u = ((1.0 if dx > 0 else -1.0), 0.0) if abs(dx) >= abs(dy) else (0.0, (1.0 if dy > 0 else -1.0))
            t = (-u[1], u[0])
            groups.setdefault(L, {}).setdefault(u, []).append((dx * t[0] + dy * t[1], (x, y), 0.0, net, net.split("/")[-1]))
        if EXIT_F_FREE and 0 in groups:
            # (the routing agent, 2026-11-25) only the F.Cu ends with no inner-layer end at the same place along the face
            # (the ball rows' straight escapes): a via straight out of an F.Cu end on a midline stands in the lane of
            # the In2/In3 lines escaping under it, and a row of them walled every inner end in at 1 mm past it (t1
            # trials: the W face's In2 and In3 ends' pockets all stop at x 30.4)
            inner = {(u, round(q[0], 2)) for L2 in groups if L2 != 0 for u in groups[L2] for q in groups[L2][u]}
            for u in list(groups[0]):
                groups[0][u] = [q for q in groups[0][u] if all(abs(q[0] - t) > 0.05 for (u2, t) in inner if u2 == u)]
                if not groups[0][u]:
                    del groups[0][u]                  # (a face with no lone F.Cu end: no fan)
        for L in sorted(groups, key=lambda L: (L == 0, L)):              # In2, B.Cu, In3, then F.Cu
            if L not in EXIT_LAYERS:
                continue                          # (the routing agent's trial knob: these ends go on on their own layer)
            for u in groups[L]:
                groups[L][u].sort()
            n += fan(R, ref, width=0.15, sides_in=groups[L], layer=L, centre=(cx, cy), reach=16.0)
    return n


def exit_lanes(R, P):
    """(the routing agent, 2026-11-25; DRONECHIRP_EXIT_V3=1, in place of exit_fans) The BGA escapes leave each face every
    0.4 mm, and where a midline carries an inner-layer escape (In2, In3, B.Cu) an F.Cu one runs over it at the same place
    along the face: a via straight out of any end of such a stack stands in its neighbours' lane on every layer (the
    t1 trials: a row of fan-out vias walled the other layers' ends in 1 mm past them).  Here only the ends alone at
    their place get a via, straight out (no lean, so no via enters a stacked lane), 0.55 mm past the end, or 1.05 or
    1.55 mm where a neighbour's via took the nearer depth: a via 0.4 mm from a stacked lane leaves 0.175 mm to a 0.15 mm
    line in it.  A stack's lines are left to the router on their own layers, their lanes clear of planned vias.
    Returns how many ends have a via."""
    n = 0
    for ref, E, ex in ((BGA.REF, BGA._escape(P), BGA.exits(P)), (BGA.EMMC, BGA._emmc(P), BGA.emmc_exits(P))):
        cx, cy = E.pos[0], E.pos[1]
        serdes = {E.balls[b][2] for pair in BGA.SERDES for b in pair if b in E.balls}
        faces = {}
        for net, (L, x, y) in ex.items():
            if net in serdes or net not in R.nets:
                continue
            dx, dy = x - cx, y - cy
            u = ((1.0 if dx > 0 else -1.0), 0.0) if abs(dx) >= abs(dy) else (0.0, (1.0 if dy > 0 else -1.0))
            faces.setdefault(u, []).append((round(dx * -u[1] + dy * u[0], 2), L, x, y, net))
        for u, ends in faces.items():
            ends.sort()
            for t, L, x, y, net in ends:
                if any(abs(t - t2) < 0.3 and L2 != L for t2, L2, _, _, _ in ends):
                    continue                      # one of a stack: its lane stays clear
                box = (x - 3.0, y - 3.0, x + 3.0, y + 3.0)
                copper = {L_: local_copper(R, L_, box) for L_ in range(RR.NL)}
                for d in (0.55, 1.05, 1.55):
                    q = (x + u[0] * d, y + u[1] * d)
                    if _via_free(R, copper, net, *q, r=SMALL_VIA[0] / 2) and \
                            _clear_of(copper[L], net, (x, y), q, 0.075 + RR.CLEAR) and _keep_free(R, L, (x, y), q):
                        if L != 0 and not all(_clear_of(copper[L2], net, q, q, SMALL_VIA[0] / 2 + RR.CLEAR)
                                              for L2 in range(RR.NL)):
                            continue
                        R.track(net, L, (x, y), q, 0.15)
                        R.via(net, *q, size=SMALL_VIA)
                        n += 1
                        break
    return n


def restore_band(R, saved):
    """exit_band undone: the band's cells as they were, then the drill spacing of every via laid meanwhile beside it
    stamped again (routing.via bars other drills within 0.25 mm of each hole; the restore had wiped it in the band)."""
    R.restore_novia(saved)
    cells = {k for k, _ in saved}
    for it in R.items:
        if it.what == "via" and it.seg:
            _, x, y, d = it.seg
            ks = R.g._disc(x, y, d / 2 + RT.VIA[1] / 2 + 0.25)
            if not cells.isdisjoint(ks):
                for k in ks:
                    R.g.novia[k] = 1


def bga_keepouts(R, P):
    """The ball fields closed to the router on every layer, tracks and vias (their own escapes are laid): the FPGA's to its
    outer via pads and 0.15 mm more, so the escapes' last 1.6 mm (to 1 mm past the body) is where each net starts; the
    eMMC's the same (its escapes run 3 mm on past its field).  Returns the boxes."""
    out = []
    for E, half in ((BGA._escape(P), BGA.MID * BGA.PITCH), (BGA._emmc(P), 6.5 * BGA.EMMC_PITCH)):
        m = half + BGA.VIA[0] / 2 + 0.15
        pts = [E.to_board((sx * m, sy * m)) for sx in (-1, 1) for sy in (-1, 1)]
        box = (min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts))
        R.keepout(*box, layers=list(range(RR.NL)), via=True)
        out.append(box)
    return out


# the bucks' exposed pads (Texas RNP0030B, 1.8 x 4.5 mm): routing.ep_vias' 0.8 mm grid gives them 2 x 5; TI's LM76005
# layout (SNVSAG4 11.2) asks as many thermal vias as fit, so 3 x 7 at 0.6 x 0.65 mm (0.35 mm drill to drill, the rules'
# 0.25), the outer ones 0.08 mm inside the pad
BUCK_EP = ("Texas_RNP0030B", 3, 7, 0.6, 0.65)


def buck_ep_vias(R):
    fpn, nx, ny, px, py = BUCK_EP
    n = 0
    for net, shape, ref in R.eps:
        fp = next(f for f in R.board.GetFootprints() if f.GetReference() == ref)
        if not str(fp.GetFPID().GetLibItemName()).startswith(fpn):
            continue
        _, cx, cy, hw, hh, ang = shape
        if abs(ang) % 180 > 1:                     # turned a quarter: the grid turns with it
            nx_, ny_, px_, py_ = ny, nx, py, px
        else:
            nx_, ny_, px_, py_ = nx, ny, px, py
        for i in range(nx_):
            for j in range(ny_):
                x = cx - (nx_ - 1) * px_ / 2 + i * px_
                y = cy - (ny_ - 1) * py_ / 2 + j * py_
                R.via(net, x, y)
                n += 1
    return n


# DroneChirp-ECP5 (the pod's rule, shared, a release gate: tools/launch_check.py --in2): every 50 ohm In2 segment
# (sim/rf_lines.IN2_W, 0.22 mm) has In3's ground fill straight under it, out to w/2 + 3w either side.  So no In3 track
# within IN2_IN3_KEEP of its centre line, and no other net's via within IN2_VIA_KEEP (its antipad would cut the fill):
# the track keep-out at once, the via ban once the ground and rail fan-out vias stand (in2_via_bans; a ground via
# there joins the fill, it does not cut it)
IN2_IN3_KEEP = 1.07
IN2_VIA_KEEP = 1.2
# (layout agent 5, 2026-11-26) The ban each via needs, measured on gate_pw8's In3 fill: a non-GND via's knockout there
# is its drill radius plus the fill's clearance (0.2 mm; the RF class's CPWG gap 0.25), since routing.via removes the
# unconnected inner pads (0.275 mm round a 0.3/0.15 via, 0.325 round a 0.45/0.25, 0.375 for the RF class).
# launch_check --in2 wants the fill out to w/2 + 3w = 0.77 mm.  So a via's ban is 0.77 + drill/2 + clearance + 0.02:
# 1.07 mm for the router's 0.3/0.15 via ("svia"), 1.17 for its 0.45/0.25 ("via", RF class included), the others
# exactly in _via_free.  A GND via needs none: it joins In3's fill solidly (return_vias' were refused there).
# DRONECHIRP_IN2_BAN_V5=0: the old 1.2 mm ban on every via of every net.
IN2_BAN_V5 = os.environ.get("DRONECHIRP_IN2_BAN_V5", "1") != "0"
EARLY_IN2_BAN = os.environ.get("DRONECHIRP_EARLY_IN2_BAN", "1") == "1"   # (layout agent 7: in2_via_bans before the fan-outs)
IN2_REACH = RVB.W_RF_IN2 / 2 + 3 * RVB.W_RF_IN2
IN2_VIA_CLS = {"svia": IN2_REACH + 0.075 + 0.2 + 0.02, "via": IN2_REACH + 0.125 + 0.25 + 0.02}
_VIA_DRILL = {0.3: 0.15, 0.45: 0.25, 0.6: 0.3, 0.8: 0.4}
_RF_NETS = None


def _rf_class(net):
    global _RF_NETS
    if _RF_NETS is None:
        try:
            _RF_NETS = {n.split("/")[-1] for n in json.load(open(os.path.join(BI.ROOT, "build", "netclasses.json")))["RF"]}
        except Exception:
            _RF_NETS = set()
    return net.split("/")[-1] in _RF_NETS


def in2_via_need(net, r=None):
    """How far a via of `net` (pad radius r) must stand from an In2 50 ohm line's centre (0 for GND)."""
    if net == "GND":
        return 0.0
    if not IN2_BAN_V5:
        return IN2_VIA_KEEP
    pad = round(2 * (r if r is not None else RT.VIA[0] / 2), 2)
    drill = _VIA_DRILL.get(pad, 0.6 * pad)
    return IN2_REACH + drill / 2 + (0.25 if _rf_class(net) else 0.2) + 0.02


def in2_via_ok(R, net, x, y, r=None, lines=None):
    """May a via of `net` (pad radius r) stand at (x, y) by the In2 50 ohm lines laid so far?  (Every line
    in2_line_keepout has registered, not only those in2_via_bans has banned: the power stage runs before the bans, and
    on gate_final a +2V5_SMP hop's via 0.53 mm from Q2's planned In2 line cut In3's fill under it, launch_check --in2.)
    A fast net's via (FAST_VIA_BAN) stands FAST_VIA_NEED from the other pairs' lines."""
    if lines is None:
        lines = R.__dict__.get("in2_lines", []) if IN2_BAN_V5 else R.__dict__.get("in2_banned", [])
    need = in2_via_need(net, r)
    if need <= 0:
        return True
    fast = FAST_VIA_BAN and is_fast(R, net)
    me = _pair_key(net)
    owner = R.__dict__.get("in2_line_net", {})
    for a, b in lines:
        nd = max(need, FAST_VIA_NEED) if fast and _pair_key(owner.get((a, b)) or "") != me else need
        if min(a[0], b[0]) - nd <= x <= max(a[0], b[0]) + nd and min(a[1], b[1]) - nd <= y <= max(a[1], b[1]) + nd \
                and RT.pt_seg((x, y), a, b) < nd:
            return False
    return True


# (layout agent 6, 2026-11-26; the coordinator's answer to agent 5) the fast nets' vias (gen/antipads.fast_nets: IN2_FIRST
# and the nets on the FPGA's SerDes balls, the vias that get antipads) stand IN2_REACH + ANTIPAD_R_MIN + 0.02 = 1.39 mm from
# every other net's In2 50 ohm line (a pair's two legs count as one), so a full 0.6 mm hole on In3 (or In1) never needs
# shrinking; antipads.py's shrink stays as the logged fallback (its "ANTIPAD SHRUNK" line, target 0).  In the router it
# is a per-net via ban (routing.Router.own_via_guard's via_ban_of hook); in _via_free, in2_via_ok.
# DRONECHIRP_FAST_VIA_BAN=0 turns it off.
import antipads as AP
import fastvia as FV
FAST_VIA_BAN = os.environ.get("DRONECHIRP_FAST_VIA_BAN", "1") != "0"
FAST_VIA_NEED = IN2_REACH + AP.ANTIPAD_R_MIN + 0.02    # (sized for the floor, 0.6 mm: the coordinator, from S1b's final runs)
if ST.L8:                                          # (Layout agent 10: the 8-layer F-In2 floor, 0.8 mm, In1 and In3 holed)
    FAST_VIA_NEED = IN2_REACH + AP.R8_F2IN2_MIN + 0.02


def _pair_key(net):
    return re.sub(r"_[PN](?=\)?$)", "", net.split("/")[-1])


def is_fast(R, net):
    fs = R.__dict__.get("fast_nets")
    if fs is None:
        balls = {("U1001", b) for pair in BGA.SERDES for b in pair}
        fs = {n.split("/")[-1] for n in IN2_FIRST}
        fs |= {n.split("/")[-1] for n, ks in R.pads.of.items() if any(tuple(k) in balls for k in ks)}
        R.fast_nets = fs
        print("copper: %d fast nets' vias kept %.2f mm from the other nets' In2 lines (FAST_VIA_BAN): %s"
              % (len(fs), FAST_VIA_NEED, " ".join(sorted(fs))), flush=True)
    return net.split("/")[-1] in fs


# (Layout agent 11's gates helper, 2026-12-01; gen/fastvia.py rule 3) FAST_HALO: no ground via is laid with its centre
# inside a fast via's hole.  On la10_k2/s2 nine planned ground vias (pad fan-outs, the placement's 6-layer return via for
# Q0_N) stood 0.57-0.80 mm from F-In2 vias of Q0, Q0_N and RX2: unjoined on In1/In3, the plane backed 0.33 mm off their
# drills (launch_check --in2: 44 points a layer under Q0's legs), 7 antipads below the floor, 4 GND VIA UNJOINED.
# A fast via not yet joined on an inner layer counts as F-In2 if its net is one of IN2_FIRST (the pair router joins it
# later), else as it stands.  DRONECHIRP_FAST_HALO=0 turns it off.
FAST_HALO = os.environ.get("DRONECHIRP_FAST_HALO", "1") != "0" and ST.L8


def _joined_names(R, net, x, y):
    """The layers (names) on which copper of `net` ends at its via at (x, y): its tracks' layers; F or B alone if none."""
    J = set()
    for i in R.by_net.get(net, []):
        it = R.items[i]
        s_ = it.seg
        if it.what != "dead" and s_ and s_[0] != "via" and len(s_) == 4 and hasattr(s_[1], "__len__"):
            if any(abs(e[0] - x) < 0.05 and abs(e[1] - y) < 0.05 for e in (s_[1], s_[2])):
                J.add(RR.LAYERS[s_[0]])
    return J


def antipad_nets(R):
    """The nets gen/antipads.py holes (short names): is_fast's and, with antipads.NETS_MODE "pairs", every net along
    the legs of sim/pair_skew.py's rows (antipads.leg_nets' list, read here from the router's pads)."""
    c = R.__dict__.get("_antipad_nets")
    if c is None:
        is_fast(R, "GND")
        c = set(R.fast_nets)
        if AP.NETS_MODE == "pairs":
            full = {}
            for name in R.nets:
                full.setdefault(name.split("/")[-1], name)
            pads = R.pads
            for net0, series in _pair_skew_legs():
                cur = full.get(net0.split("/")[-1])
                if cur is None:
                    continue
                legs = [cur]
                for ref in series:
                    nets_ = {pads.net.get(k) for k in pads.xy if k[0] == ref} - {cur, None, ""}
                    if len(nets_) != 1:
                        break
                    cur = nets_.pop()
                    legs.append(cur)
                c.update(n.split("/")[-1] for n in legs if n != "GND" and not n.startswith("<"))
            if not AP.NETS_GNSS:
                c = {n for n in c if not re.match(r"G[01]_", n)}
        R._antipad_nets = c
    return c


def fast_vias(R):
    """[(x, y, joined layer names, net)] every via of a net gen/antipads.py holes (antipad_nets), as it stands now
    (cached by item count)."""
    c = R.__dict__.get("_fast_vias")
    if c is not None and c[0] == len(R.items):
        return c[1]
    in2 = {n.split("/")[-1] for n in IN2_FIRST}
    holed = antipad_nets(R)
    out = []
    for net, ids in R.by_net.items():
        if net == "GND" or net.startswith("<") or net.split("/")[-1] not in holed:
            continue
        for i in ids:
            it = R.items[i]
            if it.what != "via" or not it.seg:
                continue
            _, x, y, _d = it.seg
            J = _joined_names(R, net, x, y)
            if not (J - {"F.Cu", "B.Cu"}) and net.split("/")[-1] in in2:
                J = (J or {"F.Cu"}) | {"In2.Cu"}  # (a planned escape via the In2 pair has yet to reach: F-In2 by U103
                #                                   and U1401, B-In2 at CLK_SM's blocks under U1403)
            out.append((x, y, tuple(sorted(J)) or ("F.Cu", "B.Cu"), net))
    R._fast_vias = (len(R.items), out)
    return out


def gnd_halo_ok(R, x, y, extra=()):
    """May a ground via stand at (x, y) by the fast vias laid so far (and `extra`, [(x, y, joined)])?"""
    if not FAST_HALO:
        return True
    near = [(fx, fy, J) for fx, fy, J, _ in fast_vias(R) if abs(fx - x) < 1.2 and abs(fy - y) < 1.2] + list(extra)
    return not near or FV.gnd_ok((x, y), near)[0]


def fast_via_cells(R, net):
    """The router's extra via ban for a fast net: the cells within FAST_VIA_NEED of the other pairs' In2 lines."""
    if not FAST_VIA_BAN or not is_fast(R, net):
        return ()
    lines = R.__dict__.get("in2_lines", [])
    me = _pair_key(net)
    cache = R.__dict__.setdefault("fast_ban_cache", {})
    hit = cache.get(me)
    if hit is not None and hit[0] == len(lines):
        return hit[1]
    owner = R.__dict__.get("in2_line_net", {})
    cells = set()
    for a, b in lines:
        if _pair_key(owner.get((a, b)) or "") != me:
            cells.update(R.g.shape_cells(("seg", a[0], a[1], b[0], b[1], 0.0), FAST_VIA_NEED))
    cache[me] = (len(lines), tuple(cells))
    return cache[me][1]


FAST_GND_BAN = os.environ.get("DRONECHIRP_FAST_GND_BAN", "1") != "0" and ST.L8


def fast_gnd_cells(R, net):
    """(Layout agent 11's gates helper; gen/fastvia.py rule 3, the other way round) The In2 pairs' own vias (IN2_FIRST:
    every one joins In2, so every one is holed) keep off the ground vias already standing: the cells within
    FV.gnd_range(F-In2)[0] (0.85 mm) of each, so none ends up inside the new via's holes.  On la10_k2/s2 the planned
    escape vias of Q0 / Q0_N at U103 stood 0.61-0.80 mm from four ground vias; a via the pair router's fan-outs choose
    is kept clear here.  The other fast nets are not banned (their F-B vias have no holes)."""
    if not FAST_GND_BAN or net.split("/")[-1] not in {n.split("/")[-1] for n in IN2_FIRST}:
        return ()
    ids = R.by_net.get("GND", [])
    cache = R.__dict__.setdefault("fast_gnd_cache", [None, ()])
    if cache[0] != len(ids):
        r = FV.gnd_range(("F.Cu", "In2.Cu"))[0]
        cells = set()
        for i in ids:
            it = R.items[i]
            if it.what == "via" and it.seg:
                cells.update(R.g._disc(it.seg[1], it.seg[2], r))
        cache[0], cache[1] = len(ids), tuple(cells)
    return cache[1]


def in2_line_keepout(R, p, q, net=None):
    # (Layout agent 10, 2026-11-27) on 8 layers In3 is a solid plane, not a signal layer (index 3 is In5, under In3 and
    # In4): only the via ban stands
    if not ST.L8:
        R.keepout(min(p[0], q[0]) - IN2_IN3_KEEP, min(p[1], q[1]) - IN2_IN3_KEEP, max(p[0], q[0]) + IN2_IN3_KEEP,
                  max(p[1], q[1]) + IN2_IN3_KEEP, [3], via=False)
    R.__dict__.setdefault("in2_lines", []).append((p, q))
    R.__dict__.setdefault("in2_line_net", {})[(p, q)] = net      # (layout agent 6: whose line, for FAST_VIA_BAN)
    if "via_ban_of" not in R.__dict__:
        R.via_ban_of = lambda n: tuple(fast_via_cells(R, n)) + tuple(fast_gnd_cells(R, n))


def in2_via_bans(R, lines=None):
    """No via within IN2_VIA_KEEP of the In2 50 ohm lines' centres (from now on: the router's).  Returns how many."""
    lines = R.__dict__.get("in2_lines", []) if lines is None else lines
    if IN2_BAN_V5:
        # (layout agent 5) by via class in the router's In3 via grids (permanent counts, nobody's copper), and exactly
        # in _via_free for the other placements; GND vias exempt (see IN2_VIA_CLS)
        banned = R.__dict__.setdefault("in2_banned", [])
        for p, q in lines:
            if (p, q) in banned:
                continue
            banned.append((p, q))
            for c, rad in IN2_VIA_CLS.items():
                g = R.g.g[(3, c)]
                for k in R.g.shape_cells(("seg", p[0], p[1], q[0], q[1], 0.0), rad):
                    g[k] += 1
        return len(lines)
    for p, q in lines:
        for k in R.g.shape_cells(("seg", p[0], p[1], q[0], q[1], 0.0), IN2_VIA_KEEP):
            R.g.novia[k] = 1
    return len(lines)


def in2_routed(R, net):
    """The router's 50 ohm In2 tracks of `net` (IN2_FIRST at RVB.W_RF_IN2): their In3 keep-out and via ban."""
    ws = (RVB.W_RF_IN2,) + ((ST.PAIR_INNER[0],) if ST.L8 else ())   # (8 layers: and the coupled legs, 0.12 mm)
    segs = [it.seg for i in R.by_net.get(net, []) for it in [R.items[i]]
            if it.routed and it.seg and it.seg[0] == 1 and any(abs(it.seg[3] - w_) < 1e-6 for w_ in ws)]
    for L, a, b, w in segs:
        in2_line_keepout(R, a, b, net)
    in2_via_bans(R, [(a, b) for L, a, b, w in segs])


# The slow signals before the heaters and rails (2026-11-24: side by side, 30 nets in pieces after the first pass against
# 38-41 with the heaters first; the heaters' wide lines round the pMCU had shut its lines in).  SIG_POP: a trial switch,
# that many times the search budget and box for them (twice: no change, the failures being walled in, not cut short).
SIG_FIRST = os.environ.get("DRONECHIRP_SIG_FIRST", "1") == "1"
BGA_FIRST = os.environ.get("DRONECHIRP_BGA_FIRST", "1") == "1"    # DroneChirp-ECP5: autoroute's signal order
POWER_LOCAL = float(os.environ.get("DRONECHIRP_POWER_LOCAL", "25"))   # mm: the power stages' nets routed first
EXIT_FANS = os.environ.get("DRONECHIRP_EXIT_FANS", "1") == "1"         # the BGA escapes' ends fanned out (exit_fans)
# (the routing agent, 2026-11-25) which layers' escape ends exit_fans gives a via: F, In2, B, In3 (default all four)
EXIT_V3 = os.environ.get("DRONECHIRP_EXIT_V3", "0") == "1"   # (the routing agent: exit_lanes in place of exit_fans)
# (the layout rework agent, 2026-11-26) "need" or "all": exit_vias for the FPGA in place of exit_fans (the eMMC keeps
# exit_fans); "" for the old way
EXIT_VIAS = os.environ.get("DRONECHIRP_EXIT_VIAS", "stack")   # (layout agent 7: the escape helper's exit_stacks, A/B after negotiation 63 -> 56, escape nets 23 -> 16; "" = exit_fans)
BGA_BEFORE_NEAR = os.environ.get("DRONECHIRP_BGA_BEFORE_NEAR", "0") == "1"   # (the layout rework agent: see autoroute)
STOP_AFTER_BGA = os.environ.get("DRONECHIRP_STOP_AFTER_BGA", "0") == "1"     # (an escape trial: see autoroute)
EXIT_F_FREE = os.environ.get("DRONECHIRP_EXIT_F_FREE", "0") == "1"   # (the routing agent: see exit_fans)
EXIT_LAYERS = {{"F": 0, "In2": 1, "B": 2, "In3": 3, "In5": 3}[n] for n in os.environ.get("DRONECHIRP_EXIT_LAYERS", "F,In2,B,In3").split(",") if n}
COLUMN_HEAT_FIRST = os.environ.get("DRONECHIRP_COLUMN_HEAT", "1") == "1"
SIG_POP = float(os.environ.get("DRONECHIRP_SIG_POP", "1"))
# (layout agent 7's router-experiments helper, 2026-11-26) the long signals.  route_power caps a net's last width at
# 1.5 M steps, so every signal's budget was 1.5 M whatever autoroute's span/40 scaling or SIG_POP gave it.
# DRONECHIRP_LONG_POP=<factor>: that cap is factor x 1.5 M for the sig/bb nets of span over DRONECHIRP_LONG_SPAN mm
# (120: the 15 board-wide nets, FPGA to the zone and the far end).  DRONECHIRP_LONG_FIRST=1: those nets first among the
# signals, after the lead nets.  Both off by default.
LONG_POP = float(os.environ.get("DRONECHIRP_LONG_POP", "0"))
LONG_SPAN = float(os.environ.get("DRONECHIRP_LONG_SPAN", "120"))
LONG_FIRST = os.environ.get("DRONECHIRP_LONG_FIRST", "0") == "1"
LONG_CAP = {}                                     # net -> route_power's last-width cap (filled by autoroute)
CROSS_FIRST = os.environ.get("DRONECHIRP_CROSS_FIRST", "0") == "1"   # (the routing agent's trial knob: the nets crossing
#                                                                       the cold slot first among the signals)


# the fanout's Q0 and Q2 cross the sampler row on In2 (gen/revb_plan.clocks lays their escapes to a via each)
IN2_FIRST = ("Net-(U103-Q0)", "Net-(U103-Q0_N)", "Net-(U103-Q2)", "Net-(U103-Q2_N)",
             # DroneChirp-ECP5 (RF helper, 2026-11-25): the monitor sampler's clock, U1401 Q2 to U1403 on the bottom near
             # (50, 100), a 45 mm In2 leg down the centre column from its vias by U1401 (revb_plan.clocks)
             "CLK_SM_P", "CLK_SM_N")
INNER = {0: 4.0, 1: 1.0, 2: 4.0, 3: 4.0}
# (layout agent 4, 2026-11-26) DRONECHIRP_IN2_OUTER=NET,...: IN2_FIRST legs routed on F and B only, their planned vias
# then F-to-B through vias with no stub (the coordinator's option (b) for the 5 GHz via rule; CLK_SM needs no plan change,
# its planned vias at both ends serve either way; Q2's planned In2 start would need revb_plan.clocks changed).  Default none
IN2_OUTER = {n for n in os.environ.get("DRONECHIRP_IN2_OUTER", "").split(",") if n}


GNSS_VICTIMS = ("JACK", "N1", "S0", "A0")   # each lane's input, jack to its first LNA (G<lane>_...; gen/sch_gnss.lane)
GNSS_LINE_KEEP = 3.0                         # P29 (SIMULATION_PLAN.md 5, 2026-11-26): no fast line on F/B within 3 mm
GNSS_JACK_KEEP = 5.0                         # ... nor within 5 mm of a GNSS jack's centre, nor a fast via
FAST_HALF = 0.15                             # a fast line's half width and a little: the keep-outs hold line centres
GNSS_CHANNEL = 0.5                           # mm between the inner layers' crossing channels along an input line
GNSS_KEEP_ON = os.environ.get("DRONECHIRP_GNSS_KEEP", "1") == "1"
GNSS_OWN_RE = re.compile(r"(^|/)G[01]_")     # the GNSS lanes' own nets (the chain, its taps and injection): not aggressors


P30_RESERVE = os.environ.get("DRONECHIRP_P30_RESERVE", "1") == "1"
P30_BAND = 1.4                               # mm either side of the legs' In2 centrelines (GND fence vias at 1 mm)


def p30_reserve(R, pads):
    """(Layout agent 7, 2026-11-26; P30, provisional until S2g's reruns) the GNSS chain couples to itself through the
    In1-In3 stripline between its own In2 legs (G?_N1 into the first SAW, G?_D to the sampler), which cross the can walls
    on In2.  Keep room for the GND fence vias the rule will add at 1 mm pitch both sides: no other net's In2 track within
    P30_BAND of those legs, no other net's via there (GND exempt: its vias are the fence), and no other net's In2 track in
    the gaps between each lane's two cans.  Returns a summary."""
    g = R.g
    full = {n.split("/")[-1]: n for n in R.by_net}
    legs = [full[n] for n in ("G0_N1", "G1_N1", "G0_D", "G1_D") if n in full]
    keep_cells, via_cells, nseg = set(), set(), 0
    for net in legs:
        for i in R.by_net.get(net, []):
            it = R.items[i]
            if it.what != "track" or not it.seg or it.seg[0] != 1:
                continue
            nseg += 1
            _, a, b, w = it.seg
            cells = g.shape_cells(("seg", a[0], a[1], b[0], b[1], 0.0), P30_BAND)
            keep_cells.update(cells)
            via_cells.update(cells)
    # the gaps between each lane's two cans (SH701 over SH702, SH801 over SH802), on In2
    cans = {}
    for ref in ("SH701", "SH702", "SH801", "SH802"):
        if ref in pads.centre:
            cans[ref] = pads.centre[ref]
    gaps = 0
    for top, bot in (("SH701", "SH702"), ("SH801", "SH802")):
        if top in cans and bot in cans:
            (xt, yt), (xb, yb) = cans[top], cans[bot]
            y0, y1 = min(yt, yb) + 5.0, max(yt, yb) - 5.0          # the cans' 10 mm sides face each other
            if y1 > y0:
                keep_cells.update(g.box_cells(xt - 7.5, y0, xt + 7.5, y1) if hasattr(g, "box_cells") else
                                  g.shape_cells(("rect", xt, (y0 + y1) / 2, 7.5, (y1 - y0) / 2, 0.0), 0.0))
                gaps += 1
    # applied to every net's own searches but the chain's: the zone_keep mechanism (own_via_guard), In2 only
    zk = R.__dict__.setdefault("zone_keep", {})
    n_ = 0
    for net in R.by_net:
        if net.startswith("<") or net == "GND" or GNSS_OWN_RE.search(net):
            continue
        old = zk.get(net)
        if old:
            kb, nv = old
            kb = dict(kb)
            kb[1] = kb.get(1, set()) | keep_cells
            zk[net] = (kb, nv | via_cells)
        else:
            zk[net] = ({1: keep_cells}, via_cells)
        n_ += 1
    return "%d In2 leg segments, %d inter-can gaps, %d cells kept on In2 for %d nets" % (nseg, gaps, len(keep_cells), n_)


def gnss_fast_nets(R, pads):
    """P29's aggressors: every fast net (return_vias' kinds rf and bb, FAST_SIG_RE, and both legs of each ROUTE_PAIRS
    pair), less the GNSS lanes' own nets."""
    full = {}
    for name in R.nets:
        full.setdefault(name.split("/")[-1], name)
    out = set()
    for name in R.nets:
        if name.startswith("<") or name == "GND" or GNSS_OWN_RE.search(name):
            continue
        if FAST_SIG_RE.search(name) or net_kind(pads, name) in ("rf", "bb"):
            out.add(name)
    for p, q, _, _, _ in ROUTE_PAIRS:
        for n in (p, q):
            if n in full and not GNSS_OWN_RE.search(full[n]):
                out.add(full[n])
    # (layout agent 7, 2026-11-26, the coordinator: one list for the router and the gate) every net along each leg of
    # sim/pair_skew.py's rows for this board, as launch_check --gnss-keepout takes them: the leg's first net and the net
    # past each series part (from the netlist's pads).  pair_skew needs numpy, which KiCad's Python lacks: the system
    # python3 lists the legs.  These are the gate's fast nets, the GNSS lanes' own ones included (G1_MUX_P crossed G1_N1)
    for net0, series in _pair_skew_legs():
        cur = full.get(net0.split("/")[-1])
        if cur is None:
            continue
        legs = [cur]
        for ref in series:
            ks = [k for k in pads.xy if k[0] == ref]
            nets = {pads.net.get(k) for k in ks} - {cur, None, ""}
            if len(nets) != 1:
                break
            cur = nets.pop()
            legs.append(cur)
        out.update(n for n in legs if n != "GND" and not n.startswith("<") and not GNSS_VICTIM_RE.search(n))
    return out


GNSS_VICTIM_RE = re.compile(r"(^|/)G[01]_(JACK|N1|S0|A0)$")   # the inputs themselves (launch_check's input_re)
_PS_LEGS = None


def _pair_skew_legs():
    """[(first net, [series refs])] for both legs of every sim/pair_skew.py row of this board (cached; [] on failure)."""
    global _PS_LEGS
    if _PS_LEGS is None:
        import subprocess
        code = ("import sys, json; sys.path.insert(0, 'sim'); import pair_skew as P; "
                "print(json.dumps([[s[0], list(s[2])] for r in P.PAIRS_BY_BOARD[%r] for s in (r[3], r[4])]))" % BI.NAME)
        try:
            r = subprocess.run(["/usr/bin/python3", "-c", code], cwd=BI.ROOT, capture_output=True, text=True, timeout=120,
                               env={k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "LD_"))})
            _PS_LEGS = [tuple(x) for x in json.loads(r.stdout.strip().splitlines()[-1])]
        except Exception as e:                    # (the router goes on with the other fast nets; said in the log)
            print("   P29: pair_skew's legs not read (%s): the gate's fast-net list is not in the router's" % e, flush=True)
            _PS_LEGS = []
    return _PS_LEGS


# (Layout agent 10, 2026-11-27, P31) On 8 layers every inner layer but In1 and B's In6 are cut over the slots' bridges
# (BRIDGE_LAYERS: the width step, In3 cut, HANDOFF_ROUTING 16.2), so a line over a bridge's rect on In2, In4, In5 or B
# has In1 alone for its reference: a 50 ohm In2 line there wants 0.28 mm (bridge_width_step) and no pair geometry is
# solved for it.  So the fast nets (gnss_fast_nets: the pair legs, the RF and baseband kinds) cross the bridges on F.Cu,
# over In1 whole, as their own keep-outs (Router.zone_keep, merged with P29's).  DRONECHIRP_BRIDGE_FAST_F=1: on.
# Off by default since its first-pass A/B (la10_f1 on 75 / la10_f2 off 71 in pieces, pl_tap18, seed 1): with F alone over
# the centre bridge U104's OUT0/OUT1/OUT3 and RX2 failed.  On 6 layers the pairs crossed on In2 over In1 alone, 0.4 mm up;
# on 8 it is 0.2 mm (S4 asked for the pair's 2D solve over a bridge, In3-In6 cut)
BRIDGE_FAST_F = os.environ.get("DRONECHIRP_BRIDGE_FAST_F", "0") == "1"


def _clip_seg(a, b, rect):
    """The part of segment a-b inside rect (x0, y0, x1, y1), as (t0, t1) along it, or None (Liang-Barsky)."""
    x0, y0, x1, y1 = rect
    dx, dy = b[0] - a[0], b[1] - a[1]
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, a[0] - x0), (dx, x1 - a[0]), (-dy, a[1] - y0), (dy, y1 - a[1])):
        if abs(p) < 1e-12:
            if q < 0:
                return None
            continue
        r = q / p
        if p < 0:
            t0 = max(t0, r)
        else:
            t1 = min(t1, r)
    return (t0, t1) if t1 - t0 > 1e-6 else None


def bridge_width_step(R):
    """(Layout agent 10, 2026-11-27, P31; the width step of HANDOFF_ROUTING 16.2) Every In2 50 ohm segment (W_RF_IN2,
    0.17 mm) over a slot bridge's rect, where In3-In6 are cut (BRIDGE_LAYERS) and In1 is its only reference, is cut at
    the rect's edge and the part over the bridge widened to stack.W_IN2_BRIDGE (0.28 mm, 50 ohm over In1 alone) where
    the grid has room; otherwise logged BRIDGE WIDTH STEP REFUSED.  (bridge_fast_keepouts keeps the fast nets' own lines
    off the bridges' inner layers, so this finds only planned In2 RF lines that cross.)  Returns (widened, refused)."""
    if not ST.L8:
        return 0, 0
    w0, w1 = RVB.W_RF_IN2, ST.W_IN2_BRIDGE
    rects = bridge_rects()
    done = refused = 0
    for i in range(len(R.items)):
        it = R.items[i]
        if it.what != "track" or not it.seg or it.seg[0] != 1 or abs(it.seg[3] - w0) > 1e-6:
            continue
        L, a, b, w = it.seg
        for rect in rects:
            tt = _clip_seg(a, b, rect)
            if tt is None:
                continue
            net, routed = it.net, it.routed
            pt = lambda t: (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
            p, q = pt(tt[0]), pt(tt[1])
            cls = R.cls_for(net, w1)
            R.lift(net)
            try:
                cells = R.g.shape_cells(("seg", p[0], p[1], q[0], q[1], 0.0), RR.PITCH * 1.01)
                g, kl, zl, me = R.g.g[(L, cls)], R.g.keep[L], R.g.zone[L], R.nid(net)
                ok = not any(g[k] or kl[k] or (zl[k] and zl[k] != me) for k in cells)
            finally:
                R.drop(net)
            if not ok:
                refused += 1
                print("   BRIDGE WIDTH STEP REFUSED: %s's In2 line (%.2f, %.2f)-(%.2f, %.2f) over the bridge at x %.1f-%.1f: "
                      "no room for %.2f mm" % (net.split("/")[-1], p[0], p[1], q[0], q[1], rect[0], rect[2], w1), flush=True)
                break
            R._kill(i)
            for (u, v, ww) in ((a, p, w0), (p, q, w1), (q, b, w0)):
                if math.hypot(v[0] - u[0], v[1] - u[1]) > 1e-4:
                    R.track(net, L, u, v, ww)
                    R.items[-1].routed = routed
            done += 1
            break
    print("copper: the bridge width step: %d In2 50 ohm segments over a slot bridge widened to %.2f mm, %d refused "
          "(BRIDGE WIDTH STEP REFUSED)" % (done, w1, refused), flush=True)
    return done, refused


def bridge_fast_keepouts(R, pads):
    g = R.g
    cells = set()
    for (x0, y0, x1, y1) in bridge_rects():
        cells.update(g.shape_cells(("rect", (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2, (y1 - y0) / 2, 0.0), FAST_HALF))
    zk = R.__dict__.setdefault("zone_keep", {})
    n = 0
    merged = {}                                   # (one merged table per distinct P29 table: they are shared, and large)
    empty = ({}, set())
    for net in sorted(gnss_fast_nets(R, pads)):
        if any(k in pads.xy and g.k(*pads.xy[k]) in cells for k in pads.of.get(net, [])):
            continue                              # (a pad of its own in a bridge's rect: left free)
        keep, novia = zk.get(net, empty)
        key = id(keep)
        if key not in merged:
            m = {L: v for L, v in keep.items()}
            for L in ST.ALL:
                if L != 0:
                    m[L] = (m.get(L) or set()) | cells
            merged[key] = m
        zk[net] = (merged[key], novia)
        n += 1
    return "%d fast nets cross the slots' bridges on F.Cu only (%d cells a layer; BRIDGE_FAST_F)" % (n, len(cells))


def gnss_keepouts(R, pads):
    """P29 (the coordinator, 2026-11-26, from S2e's GNSS p5 EM run on the pod: TX0 into lane 0's input, 48 dB against 59;
    tools/launch_check.py --gnss-keepout is the gate).  (Layout agent 7: ported from the pod's gen/routes.py, the
    aggressors widened to every fast net, gnss_fast_nets.)  Each fast net gets zones of its own
    (routing.Router.zone_keep, applied only to its own searches, through own_via_guard):
      - F.Cu and B.Cu: no track within GNSS_LINE_KEEP (edge to edge) of any copper of a GNSS input (G?_JACK, G?_N1,
        G?_S0, G?_A0: the jack to the first LNA);
      - In2 and In3: inside that band only straight across, at right angles to the input's segment, along channels one
        cell wide every GNSS_CHANNEL mm (the gate asks 60 degrees or more; In1's solid ground lies over them);
      - no via within the band (by a via's radius more), nor within GNSS_JACK_KEEP of a GNSS jack's centre (J701, J801),
        nor a track on any layer there; the cans keep every via out already.
    A fast net with a pad inside its own zones is listed and left without them (its pin is there by plan).
    Returns a summary."""
    R.zone_keep = {}
    if not GNSS_KEEP_ON:
        return "off (DRONECHIRP_GNSS_KEEP=0)"
    g = R.g
    full = {}
    for name in R.nets:
        full.setdefault(name.split("/")[-1], name)
    victims = {full[n] for n in ("G%d_%s" % (l, v) for l in (0, 1) for v in GNSS_VICTIMS) if n in full}
    band, vband, inner, chan = set(), set(), set(), set()
    VIA_R = RT.VIA[0] / 2 + 0.06
    nseg = 0
    for net in victims:
        for i in R.by_net.get(net, []):
            it = R.items[i]
            if it.what != "track" or not it.seg:
                continue
            nseg += 1
            _, a, b, w = it.seg
            r = GNSS_LINE_KEEP + w / 2 + FAST_HALF
            rv = GNSS_LINE_KEEP + w / 2 + VIA_R
            L = math.hypot(b[0] - a[0], b[1] - a[1])
            n = max(1, int(L / 0.25))
            seg_cells = set()
            for t in range(n + 1):
                x, y = a[0] + (b[0] - a[0]) * t / n, a[1] + (b[1] - a[1]) * t / n
                seg_cells.update(g._disc(x, y, r))
                vband.update(g._disc(x, y, rv))
            band |= seg_cells
            if L < 1e-6:
                continue
            ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
            inner |= seg_cells
            for k in seg_cells:
                x, y = g.pos(k)
                along = (x - a[0]) * ux + (y - a[1]) * uy
                if 0.5 < along < L - 0.5:
                    m = along % GNSS_CHANNEL
                    if min(m, GNSS_CHANNEL - m) < 0.0355:
                        chan.add(k)
        for k in pads.of.get(net, []):
            if k not in pads.xy:
                continue
            w, h = pads.size[k]
            x, y = pads.xy[k]
            band.update(g._disc(x, y, GNSS_LINE_KEEP + max(w, h) / 2 + FAST_HALF))
            vband.update(g._disc(x, y, GNSS_LINE_KEEP + max(w, h) / 2 + VIA_R))
    jack, vjack = set(), set()
    for ref in ("J701", "J801"):
        if ref in pads.centre:
            x, y = pads.centre[ref]
            jack.update(g._disc(x, y, GNSS_JACK_KEEP + FAST_HALF))
            vjack.update(g._disc(x, y, GNSS_JACK_KEEP + VIA_R))
    inner_keep = (inner - chan) | jack
    keep = {0: band | jack, 2: band | jack, 1: inner_keep, 3: inner_keep}
    if ST.L8:                                     # (Layout agent 10: In4, under In1 and In3, as In2/In5)
        keep[4] = inner_keep
    novia = vband | vjack
    inside = []
    for n in sorted(gnss_fast_nets(R, pads)):
        hit = [k for k in pads.of.get(n, []) if k in pads.xy and g.k(*pads.xy[k]) in (band | jack)]
        if hit:
            inside.append("%s (%s)" % (n.split("/")[-1], " ".join("%s.%s" % k for k in hit[:3])))
            continue
        R.zone_keep[n] = (keep, novia)
    if inside:
        print("   P29: fast nets with a pad inside the GNSS band, left without the keep-out: " + ", ".join(inside), flush=True)
    return "%d victim nets (%d segments), %d band cells (%d channel cells on In2/In3), %d jack cells" % (
        len(victims), nseg, len(band), len(chan), len(jack))


FID_VIA_MARGIN = 0.35         # mm: the largest via's land radius (0.6 mm trunk vias) and the grid's half pitch
FID_TRACK_MARGIN = 0.2        # mm: a 0.3 mm line's half width and 0.05 for a diagonal step between two kept-clear cells


def plan_and_route(R, pads, planned_only=False, rework=None):
    """Everything from the pours to the last widened rail; returns a dict of counts.  rework=(SRC, [nets]): the plan,
    then SRC's router copper put back but for those nets (gen/rework.py), then the router for what is left."""
    out = {}
    RR._selftest()                                # a line's last cell clear of the other nets (gen/router.py)
    write_classes(pads)
    for x, y in PL.FIDUCIALS:
        R.keepout(x - 1.5, y - 1.5, x + 1.5, y + 1.5, [0, 2], via=True)  # a fiducial: bare laminate round its dot (both sides)
    for x, y, side in getattr(PL, "LOCAL_FIDUCIALS", ()):   # (ECP5 layout agent 12) a local one: its face, and no via
        R.keepout(x - 1.5, y - 1.5, x + 1.5, y + 1.5, [0] if side == "F" else [2], via=True)
    # (E9, agent 23f, 2026-12-18) the keep-outs above hold centre lines and via centres, and gen/board.marks' rule area
    # (KiCad's: radius 1.5 mm) holds copper.  rp18's plan had three 0.45 mm vias 1.65 mm from a local fiducial's centre
    # (GND x2 from Router.fanout, VBUS_S from power_stitch), their lands 0.07 mm inside its circle, and +5V widened by
    # Router.fatten to 1.5 mm with its centre line 0.07 mm off the square's corner, 0.05 mm inside.  So: no via centre
    # within the circle plus FID_VIA_MARGIN, and the circle's cells (R.g.fid, by layer) for fatten's test at the new width.
    # And no centre line within the circle plus FID_TRACK_MARGIN on its layers: the square above let a 0.2 mm +3V3_ETH
    # line run 1.56 mm from the dot (its edge 0.04 mm inside), once the vias' disc had moved the routes round it.
    R.g.fid = {}
    for x, y, lays in [(x, y, (0, 2)) for x, y in PL.FIDUCIALS] + \
            [(x, y, (0,) if s_ == "F" else (2,)) for x, y, s_ in getattr(PL, "LOCAL_FIDUCIALS", ())]:
        for k in R.g._disc(x, y, 1.5 + FID_VIA_MARGIN):
            R.g.novia[k] = 1
        for L_ in lays:
            R.g.fid.setdefault(L_, set()).update(R.g._disc(x, y, 1.5 + RR.PITCH * 0.6))
            for k in R.g._disc(x, y, 1.5 + FID_TRACK_MARGIN):
                R.g.keep[L_][k] = 1
    for x, y in getattr(_O, "LACING", ()):           # (Layout agent 11) the lacing holes, and the layer numbers' strip
        k_ = _O.LACING_KEEP
        R.keepout(x - k_, y - k_, x + k_, y + k_, list(range(RR.NL)), via=True)
    if hasattr(_O, "LADDER_BOX"):
        R.keepout(*_O.LADDER_BOX, layers=list(range(RR.NL)), via=True)
    import outline as O
    for (x0, y0, x1, y1) in O.CUTAWAY:           # the T's cut-away corners: not board
        R.keepout(x0 - 0.5, y0 - 0.5, x1 + 0.5, y1 + 0.5, list(ST.ALL), via=True)
    for (x0, y0, x1, y1) in O.SLOTS:             # the milled slots: nothing crosses them but the bridges.  0.5 mm: the
        # grid tests centres, and a via's 0.225 mm ring or a track's half width must still keep the rules' 0.3 mm
        R.keepout(x0 - 0.5, y0 - 0.5, x1 + 0.5, y1 + 0.5, list(ST.ALL), via=True)
    for (x0, y0, x1, y1) in list(O.SLOTS) + list(O.CUTAWAY):
        # (layout agent 3, 2026-11-26, the pod fix agent's fix, PARITY X4) and as an obstacle of each width class: on the
        # pod a 0.8 mm rail on the cold slot's edge bridge came 0.2 mm from the slot; the 0.5 mm keep-out holds a line
        # up to 0.4 mm wide, and the power class's are 0.6-2.0 mm
        R._item("<edge>", ("rect", (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2, (y1 - y0) / 2, 0.0), list(ST.ALL),
                clear=0.3, what="edge")
    # DroneChirp-ECP5: the digital region's pours with the pod's, then the FPGA's and the eMMC's escapes before any other
    # copper, and their ball fields closed
    P = plan_obj()
    print("copper: %d no-fill rule areas over the slots' bridges (%s)" % (bridge_voids(R), "/".join(R.board.GetLayerName(L) for L in BRIDGE_LAYERS)), flush=True)
    pour_nets = supply_pours(R, dig_pours(P))
    ns, nv, conflicts = digital_copper(R, pads)
    print("copper: the FPGA's and the eMMC's escapes and the FPGA's rail escapes: %d segments, %d vias; %d conflicts"
          % (ns, nv, len(conflicts)), flush=True)
    for c in conflicts:
        print("   PLANNED COPPER CONFLICT: " + c)
    for box in bga_keepouts(R, P):
        print("   ball field closed to the router: (%.2f, %.2f)-(%.2f, %.2f)" % box, flush=True)
    if EXIT_VIAS:
        nv_, why_ = exit_vias(R, P, EXIT_VIAS)
        print("copper: %d FPGA escape ends given a via in a lane of their own (exit_vias, %s); %s" % (
            nv_, EXIT_VIAS, ", ".join("%s %d" % kv for kv in sorted(why_.items()))), flush=True)
        if EXIT_FANS:
            print("copper: %d eMMC escape ends fanned out to a via" % exit_fans(R, P, refs=(BGA.EMMC,)), flush=True)
    elif EXIT_V3:
        print("copper: %d BGA escape ends given a via straight out, stacks left in their lanes (exit_lanes)"
              % exit_lanes(R, P), flush=True)
    elif EXIT_FANS:
        print("copper: %d BGA escape ends fanned out to a via" % exit_fans(R, P), flush=True)
    band = exit_band(R, P)                        # (no fan-out or ground via on the escapes' ends; restored for the router)
    ns, nv, refused = revb_copper(R, pads)
    print("copper: rev B's GNSS chains, D feeds and clock legs: %d segments, %d vias; %d refused" % (ns, nv, len(refused)),
          flush=True)
    for r in refused:
        print("   PLANNED COPPER REFUSED: " + r)
    print("copper: %d heater transistors' collector pins tied to their tabs" % tab_ties(R), flush=True)
    print("copper: %d pins given a via of their own (PIN_VIAS)" % pin_vias(R, pads), flush=True)
    # (layout agent 7, walled-nets helper) the walled-in pins' planned escapes (WALL_ESC, DRONECHIRP_WALL_ESC)
    print("copper: %d walled-in pins given a planned escape (WALL_ESC)" % wall_escapes(R, pads), flush=True)
    laid, segs = rf_lines_by_plan(R, pads)
    out["rf_nets"] = len(laid)
    nt, nv, left = row_ties(R, pads)
    out["row_ties"], out["arm_vias"] = nt, nv
    print("copper: the filter rows: %d ties, %d arm ground vias" % (nt, nv), flush=True)
    for l in left:
        print("   row tie left: " + l)
    nt, left = leg_ties(R, pads)
    out["leg_ties"] = nt
    print("copper: the flip-flops' legs: %d ties" % nt, flush=True)
    for l in left:
        print("   leg tie left: " + l)
    branch_rule(R, pads)                          # (layout agent 7: P27's taps on the flip-flop legs, laid just above, too)
    # no fence via within 1.1 mm of an attenuator's LE, CLK or DATA pin (2026-11-24): channel B's RF2 line runs straight
    # down beside them, and its fence via 1.0 mm below LE walled ATTB_LE in at the pin in nearly every rev B route
    busy = via_free(R)
    keep_pins = [pads.xy[(u % h, n)] for h in (2, 3) for u in ("U%d04",) for n in ("16", "17", "18") if (u % h, n) in pads.xy]
    out["fence_vias"] = fence(R, segs, lambda x, y: busy(x, y) or any(math.hypot(x - px, y - py) < 1.1
                                                                         for px, py in keep_pins))
    out["rf_stubs"] = rf_stubs(R, pads)
    out["finger_vias"] = stub_finger_vias(R, pads)
    out["stub_fence"] = stub_section_fence(R, pads)
    npair, left = pair_lines_by_plan(R, pads)
    out["pair_segments"] = npair
    for l in left:
        print("   pair line left to the router: " + l)
    for l in mmcx_necks(R, pads):                 # (Layout agent 10: the TX2 MMCX direct ports' necks, S4)
        print("   MMCX NECK " + l, flush=True)
    # (Layout agent 11's long-nets helper) DRONECHIRP_EP_VIAS4=1: four ground vias under every exposed pad that can take
    # them (routing.Router.ep_vias; the transmit flip-flops keep their one centre via: thermistors go under them)
    out["ep_vias"] = buck_ep_vias(R) + R.ep_vias(four=os.environ.get("DRONECHIRP_EP_VIAS4", "0") == "1",
                                                 keep=("U201", "U301"))
    nt, left = ep_ties(R, pads)
    out["ep_ties"] = nt
    if left:
        print("   paddle ties left to the router: " + " ".join(left))
    nz = gnss_keepouts(R, pads)                   # (layout agent 7, P29: before any routed net, the fan-outs too)
    print("copper: P29 GNSS keep-outs for %d fast nets: %s" % (len(R.zone_keep), nz), flush=True)
    if ST.L8 and BRIDGE_FAST_F:
        print("copper: %s" % bridge_fast_keepouts(R, pads), flush=True)
    if P30_RESERVE:
        print("copper: P30 room for the GNSS legs' fence vias: %s" % p30_reserve(R, pads), flush=True)
    fine = fine_chips(pads)
    nf = nl = 0
    t0 = time.time()
    # every chip's fan-out before any chip's local nets: a local net routed first ran along the
    # next chip's pin row and walled its pins in (Response 9); from its via a local net has every
    # layer to choose from and goes round
    launch_keepout(R, pads)                      # after the fence vias (planned), before any routed net
    if LANES_ON and PAIR_ROUTER == "pairs":       # (Layout agent 11: the planned lanes, before the power stage)
        # (ECP5 layout agent 12, rails helper) the table's "pre" (the clusters' planned escapes, runs and ground vias)
        # first, then the lanes inside the guard (railplan.lane_guard_before: no lane copper on In5 under the table's
        # rails, no lane via in their pours), which would refuse a planned ground via standing in a pour
        if RP.ON and RP.LANE_GUARD != "off" and os.path.exists(LANES_FILE) \
                and not os.environ.get("DRONECHIRP_LANES_SERVER"):
            pre_ = json.load(open(LANES_FILE)).get("pre")
            if pre_:
                _lane_pre(R, pads, None if pre_ == "all" else pre_)
                R._lane_pre_done = True
        # (ECP5 layout agent 12) a lane's own pads: its fan-out vias may stand in a pour there (U104 sits in RF-A)
        lane_xy_ = []
        if os.path.exists(LANES_FILE):
            for ln_ in json.load(open(LANES_FILE)).get("lanes", []):
                for n_ in (ln_.get("pair") or [ln_.get("net")]):
                    full_ = next((m for m in R.by_net if m.split("/")[-1] == n_), None)
                    lane_xy_ += [pads.xy[k][:2] for k in pads.of.get(full_, []) if k in pads.xy]
        held_ = RP.lane_guard_before(R, log=lambda m: print(m, flush=True), own_pads=lane_xy_)
        try:
            planned_lanes(R, pads)
        finally:
            RP.lane_guard_after(R, held_, log=lambda m: print(m, flush=True))
    if IN2_EARLY:
        # (the routing agent, 2026-11-25: the hand-off's fix) the In2 50 ohm legs (IN2_FIRST) before any fan-out, then
        # their In3 keep-out and via ban: laid by autoroute, after the fan-outs, they ran beside vias and In3 copper
        # already there and failed tools/launch_check.py --in2 some 36 times a board
        for net in [n for n in R.by_net if n.split("/")[-1] in IN2_FIRST and R.unrouted(n)]:
            ok = route_power(R, net, (RVB.W_RF_IN2, BB_W, SIG_W), layer_cost=INNER, max_pop=400000)
            in2_routed(R, net)
            print("copper: %s's In2 leg routed before the fan-outs: %s" % (net.split("/")[-1], "whole" if ok else "IN PIECES"),
                  flush=True)
    power_stages(R, pads)                        # (DroneChirp-ECP5: the regulators' current paths, before any fan-out)
    print("copper: %d bridges keep the signals laid from here on to F.Cu and In2 (BRIDGE_SIG_RULE)" %
          bridge_signal_layers(R), flush=True)
    if IN2_BAN_V5 and EARLY_IN2_BAN:
        # (layout agent 7, 2026-11-26, power helper 2's pw2_2 finding) the In2 lines' via ban before the fan-outs and the
        # local nets, not only after them: on pw2_2 G1_VT's via at board (70.00, 162.30), laid after the power stage,
        # cut G1_D's In2 reference (launch_check --in2).  Idempotent (IN2_BAN_V5 keeps the banned lines), as in
        # power_hops; the later call adds the lines registered since.
        in2_via_bans(R)
    if DENSE_LATE_ESC:                           # (dense-areas helper: after the power class's hops, before the fan-outs)
        print("copper: %d walled-in pins given a planned escape after the power stages (DENSE_LATE)" %
              wall_escapes(R, pads, DENSE_LATE_ESC), flush=True)
    if CLU_LINES:                                # (Layout agent 9, clusters helper: runs between the planned vias)
        print("copper: %d planned runs between the clusters' planned vias (CLU_LINES)" % clu_lines(R, pads), flush=True)
    if CLU_GND:                                  # (clusters helper: their fast vias' ground return vias)
        print("copper: %d ground return vias for the clusters' planned runs (CLU_GND)" % clu_gnd(R, pads), flush=True)
    if HOPS_GND:                               # (Layout agent 8, hops helper: HOPS_ESC's ground return vias)
        print("copper: %d ground return vias for the clock column's planned escapes (HOPS_GND)" % hops_gnd(R, pads),
              flush=True)
    for ref in fine:
        if ref in NO_FAN:
            continue
        t = time.time()
        b = fan(R, ref, no_fan=RF_PINS | power_pins(pads, ref))
        nf += b
        print("   %-5s %2d pins fanned %.0f s" % (ref, b, time.time() - t), flush=True)
        if ref in ESCAPE_CHIPS and (not planned_only or os.environ.get("DRONECHIRP_TRIAL")):
            escapes(R, pads, ref)                 # at once: the next chips' fan-outs and the ground vias took the
            #                                       pMCU's way out north (the op-amp's +3V3 via, the passives' ground vias)
    if PAD_VIAS:                                 # (DroneChirp-ECP5: after the chips' fan-outs, which need the room most)
        crowded_pad_vias(R, pads)
    # the filter banks' rows, top layer: nothing routed through them after their own copper and the switches' fan-outs
    # (the first planned build ran SNS_SCL, THERM_N and a heater gate's line between the rows)
    keep0, novia0 = bytearray(R.g.keep[0]), bytearray(R.g.novia)
    for (x0, y0, x1, y1) in PL.BANK_KEEP:
        R.keepout(x0, y0, x1, y1, [0], via=True)
    bank_windows(R, pads, keep0, novia0)
    plus_vias(R, pads)
    row_pad_vias(R, pads)
    usb_c_jumper(R, pads)
    for ref in fine:
        nl += local_first(R, ref)
    route_unfanned(R)
    for ref in fine:
        chip_keepout(R, pads, ref)
    out["local_nets"], out["fanned_pins"] = nl, nf
    print("copper: %d RF nets by plan, %d fence vias, %d pair segments, %d paddle vias, %d paddle ties, %d local nets, %d pins fanned out (%.0f s)"
          % (out["rf_nets"], out["fence_vias"], npair, out["ep_vias"], nt, nl, nf, time.time() - t0), flush=True)
    out["gnd_vias"] = R.fanout("GND", reach=2.0, skip_refs=R.ep_refs)
    nr = 0
    for net in pour_nets:
        nr += R.fanout(net, reach=2.5, skip=("TP",))
    out["rail_vias"] = nr
    print("copper: %d ground vias and %d rail vias beside the passives" % (out["gnd_vias"], nr), flush=True)
    plane_copper_check(R, out["gnd_vias"], pour_nets)
    restore_band(R, band)
    print("copper: %d In2 50 ohm segments: no In3 track within %.2f mm, no via within %.1f mm (launch_check --in2)"
          % (in2_via_bans(R), IN2_IN3_KEEP, IN2_VIA_KEEP), flush=True)
    if RP.ON:
        # (Layout agent 11's long-nets helper) every rail joined here, before any signal is routed (gen/railplan.py);
        # autoroute then takes no rail and no GND
        R.freeze_vias()
        if os.environ.get("DRONECHIRP_PARK_RAILS"):
            # (a trial hook) parked before the rail pass: an EXEC request runs a script on this state in a fork (_park)
            _park(R, {}, [], {net: net_kind(pads, net) for net in R.by_net if not net.startswith("<")},
                  os.environ["DRONECHIRP_PARK_RAILS"], -1)
        RP.rail_pass(sys.modules[__name__], R, pads, log=lambda m: print(m, flush=True))
    if os.environ.get("DRONECHIRP_PARK_PLAN"):
        # (Layout agent 11's long-nets helper) the planned copper parked before any routed net: requests as _park's
        # (EXEC=<file.py> runs a script on this state in a fork)
        R.freeze_vias()
        kinds_ = {net: net_kind(pads, net) for net in R.by_net if not net.startswith("<")}
        if SMALL_VIAS:
            R.via_kind = {n: "svia" for n, k in kinds_.items() if k in SMALL_VIAS}
        _park(R, {}, [], kinds_, os.environ["DRONECHIRP_PARK_PLAN"], -1)
    if SE_RETURN:
        # (ECP5 layout agent 12's gates helper) the planned copper's fast single-ended vias (the FPGA's and the eMMC's
        # escapes, the crowded pads' vias) that change reference plane get their ground via now; the router's own after
        # return_vias (rules_check fast_se_via)
        se = se_return_vias(R)
        print("copper: fast single-ended vias (planned): %d ground vias added within %.1f mm, %d had one, %d keep their "
              "reference, %d without a spot, %d joined on one layer" % ((se[0], FV.SE_REACH) + se[1:]), flush=True)
    if planned_only:
        trial(R, pads)
        return out
    # (ECP5 layout agent 12, step 5 of the method) the items laid so far are the plan's own: in a rework, a planned item
    # SRC lacks is new copper (kept), and SRC's router copper is put back but for the nets named (gen/rework.py)
    R.plan_end = len(R.items)
    if rework:
        import rework as RW
        RW.run(R, pads, rework[0], rework[1], log=lambda m: print(m, flush=True))
    autoroute(R, pads)
    return out


PAD_VIAS = os.environ.get("DRONECHIRP_PAD_VIAS", "1") == "1"
# (the routing agent, 2026-11-25) DRONECHIRP_SMALL_VIAS=sig,bb: the vias the router lays for these kinds of net are the
# rules' 0.3/0.15 mm (the BGA's and the fan-outs'), not 0.45/0.25: the RF block's first-pass failures are mostly pads
# and pins left with no via spot among the clock section's and the delay chip's parts.  The board already has some 700
# vias of that size, so it adds no process; rails, heaters and the input keep 0.45 mm.  "" for none.
SMALL_VIAS = tuple(k for k in os.environ.get("DRONECHIRP_SMALL_VIAS", "").split(",") if k)
IN2_EARLY = os.environ.get("DRONECHIRP_IN2_EARLY", "0") == "1"    # (the routing agent: see plan_and_route)
# (the routing agent, 2026-11-25) a trial knob: crowded_pad_vias over the whole board, the RF block's signal passives too
# (its first-pass failures are mostly pads walled in on their own layer, R517's, C823's), not the digital region alone
PAD_VIAS_ALL = os.environ.get("DRONECHIRP_PAD_VIAS_ALL", "0") == "1"


def crowded_pad_vias(R, pads, crowd=2, near=1.3):
    """DroneChirp-ECP5: in the digital region, each pad of a two-pad passive on a signal net still in pieces, with
    `crowd` or more other nets' pads within `near` mm of it on its layer (a row of series resistors or pull-ups), a
    0.15 mm stub and a 0.3/0.15 mm via of its own (SMALL_VIA), out along the part's axis, else to either side: the
    router then reaches it from every layer.  The first routes left the eMMC's series resistors (R1515-R1526), the
    flash's and the configuration pull-ups walled in at their pads, each in a pocket of 50-300 cells between its
    neighbours, the FPGA's escape at the other end open (the pod's row_pad_vias did this for the op-amp's rows).
    Returns how many."""
    by_layer = {}
    for k, xy in pads.xy.items():
        by_layer.setdefault(pads.layer.get(k[0], 0), []).append((xy, pads.net.get(k), k))
    n = 0
    for (ref, num), (x, y) in sorted(pads.xy.items()):
        if (y >= _O.TONGUE[2] and not PAD_VIAS_ALL) or ref[0] not in "RC" or len(_two(pads, ref)) != 2:
            continue
        net = pads.net.get((ref, num))
        if not net or net == "GND" or net_kind(pads, net) != "sig" or not R.unrouted(net):
            continue
        L = pads.layer.get(ref, 0)
        others = sum(1 for (q, m, k) in by_layer.get(L, []) if m != net and k[0] != ref
                     and abs(q[0] - x) < near and abs(q[1] - y) < near)
        if others < crowd:
            continue
        c = pads.centre[ref]
        ax, ay = x - c[0], y - c[1]
        d = math.hypot(ax, ay) or 1.0
        ux, uy = ax / d, ay / d
        w, h = pads.size[(ref, num)]
        half = abs(ux) * w / 2 + abs(uy) * h / 2
        side = abs(uy) * w / 2 + abs(ux) * h / 2
        box = (x - 2.0, y - 2.0, x + 2.0, y + 2.0)
        copper = {L_: local_copper(R, L_, box) for L_ in range(RR.NL)}
        r = SMALL_VIA[0] / 2
        done = False
        for dx, dy, base in ((ux, uy, half), (-uy, ux, side), (uy, -ux, side)):
            for extra in (0.12, 0.25, 0.4, 0.6):
                q = (x + dx * (base + r + extra), y + dy * (base + r + extra))
                if PAD_VIAS_ALL and not in2_via_ok(R, net, *q, r=SMALL_VIA[0] / 2,
                                                   lines=R.__dict__.get("in2_lines", [])):
                    continue                      # (no other net's via by an In2 50 ohm line: launch_check --in2)
                if _via_free(R, copper, net, *q, r=r) and _clear_of(copper[L], net, (x, y), q, 0.075 + 0.1499) \
                        and _keep_free(R, L, (x, y), q):
                    R.track(net, L, (x, y), q, 0.15)
                    R.via(net, *q, size=SMALL_VIA)
                    n += 1
                    done = True
                    break
            if done:
                break
    print("copper: %d crowded passive pads given a via of their own (crowded_pad_vias)" % n, flush=True)
    return n


# ---------------------------------------------------------------------------------------------
# (the layout rework agent, 2026-11-26) P25: the power class (docs/SIMULATION_PLAN.md section 5, S3's DC specs).  Every
# regulator output, ISNS_* net and rail feed at its current's width (0.6 mm to 0.3 A, 1.0 mm to 1 A, 1.5 mm above; the
# drone input's own Power_VIN 1.5 mm), long runs on the 35 um outer layers, two or more vias per layer change at 1 A
# and three at 2 A.  S3's DC drop on c3 seed 1: +5V_HEAT 8.3 % (2.0 A through 0.3 mm of ISNS_HEAT), +3V3_PLL 5.5 %
# (69 mm of 0.2 mm on In2), +3V3_RF 4.1 %, +2V5_CML 3.2 %, against the precision rails' 1 %.  The hops that carry each
# rail's current (the regulator to its shunt, the shunt to its loads) come from S3's own cases (sim/pi/cases_ecp5.py:
# source pins, shunt, sinks and their currents), so the copper and the check describe one circuit; each is routed pad
# to pad at its width before any fan-out (power_hops), the sense branches to the monitors left to the router.
POWER_CLASS = os.environ.get("DRONECHIRP_POWER_CLASS", "0") == "1"
OUTER = {0: 1.0, 1: 2.5, 2: 1.0, 3: 2.5}            # the 35 um outer layers first (S3: long runs outer or poured)
if ST.L8:                                          # (Layout agent 10, P31) 8 layers: the power hops on In4 first
    OUTER = {0: 1.0, 1: 2.5, 2: 1.0, 3: 2.5, 4: 0.8}


def power_w(amps):
    # (the power helper of layout agent 3, 2026-11-26: unchanged, and kept at the grid's widest class, 1.5 mm, since the
    # router's rail pass routes at power_w (autoroute); power_w_full below is the widening's target above 2.5 A)
    return 0.6 if amps <= 0.3 + 1e-9 else (1.0 if amps <= 1.0 + 1e-9 else 1.5)


def power_w_full(amps):
    """(the power helper of layout agent 3, 2026-11-26) The width a hop is widened toward past its necks: power_w, and
    2.0 mm above 2.5 A.  IPC-2152 by Brooks and Adam's fit (sim/pi/dc.py) on 35 um copper: 2.91 A (+5V's trunk, ISNS_5V)
    is a 12 C rise on 1.5 mm and needs 1.8 mm for 10 C (S3b's check of gate_m1: ISNS_5V's 0.4 mm ran 56 C)."""
    return 2.0 if amps > 2.5 + 1e-9 else power_w(amps)


def power_vias(amps):
    """Vias per layer change for a current (S3 (c): at most 1.0 A a via; 2 at 1 A, 3 at 2 A and more).
    (the power helper of layout agent 3, 2026-11-26: planned at 0.8 A a via from 0.9 A, so that vias sharing a change
    unevenly stay under 1.0 A: 2 at 0.9-1.6 A, 3 to 2.4 A, 4 at +5V's 2.91 A.  S3b found ISNS_1V2's single via at exactly
    1.0 A and +3V3's at 1.84 A; the old rule gave 1 below 1.0 A and 3 at any current from 2 A.)"""
    return 1 if amps < 0.9 else max(2, int(math.ceil(amps / 0.8 - 1e-9)))


def power_cases():
    """[(net, (ref, pad) from, [(ref, pad), ...] to, amps, sizing amps)]: the current-carrying hops of S3's DC cases.
    (the power helper of layout agent 3, 2026-11-26, S3b's fixes 1 and 3:)
    - sizing amps: the current that sizes the hop (power_w).  On a rail of 1 A or less every hop is sized by the rail's
      total; above 1 A each hop by its own load plus every later hop's of the same rail (they branch off it or off what
      came before), so the first hop from the shunt is the trunk at the rail's total.  It was each hop's own load: the
      0.38 A +2V5_CML trunk, 0.55 A +2V5_SMP and 2.91 A +5V ran on 0.6-0.8 mm.
    - the FPGA's sinks named by net (cases_ecp5: VCCA, VCCHTX, VCCHRX, VCCAUX, VCCAUXA) are hops now, the shunt's load
      side to the rail escape's balls (to [("U1001", "@<net>")], resolved to its balls in power_hops), through the bead
      where the case has one (lumped[k], k >= 1, joins the rail to nets[k + 1]): R1331.1 -> FB1301.1, FB1301.2 -> the HTX
      balls.  The core's and VCCIO's (pins None: every ball on the rail) stay the islands' (dig_pours)."""
    sys.path.insert(0, os.path.join(BI.ROOT, "sim", "pi"))
    import cases_ecp5
    out = []
    for c in cases_ecp5.cases(BI.ROOT):
        if "nets" not in c or "source" not in c:
            continue
        nets = c["nets"]
        isns, rail = nets[0], nets[1]
        total = sum(s[2] for s in c.get("sinks", []))
        src_ref, src_pins = c["source"]
        lumped = c.get("lumped", [])
        if lumped and lumped[0][3].endswith("shunt"):
            (sa, pa), (sb, pb) = lumped[0][0], lumped[0][1]
            out.append((isns, (src_ref, src_pins[0]), [(sa, pa)], total, total))     # the regulator to its shunt
            frm = (sb, pb)
            # (the power helper of layout agent 3, 2026-11-26) the regulator's other OUT pins joined to its first (both
            # carry the current: dc.py draws it from the first source node, which on the TPS7A94s lies in pin 10, so a
            # rail whose hop left pin 10 to the router read "no load joined"), and its own SNS pin, a Kelvin tap at
            # the OUT pins, carrying nothing
            # (the TPS7A94s' adjacent OUT pins 9/10 only: the TPS2121s' OUT pins 1 and 8 sit on opposite sides of the
            # package, a join round it would wall their MUX pins in, and dc.py draws +5V's from pin 1, the hop's)
            for p_ in src_pins[1:] if list(src_pins) == ["9", "10"] else []:
                out.append((isns, (src_ref, p_), [(src_ref, src_pins[0])], total, total))
            sref, spins = c.get("sense", (None, []))
            for p_ in spins if sref == src_ref else []:
                if p_ not in src_pins:
                    out.append((isns, (src_ref, p_), [(src_ref, src_pins[0])], 0.0, 0.0))
        else:
            frm = (src_ref, src_pins[0])
        bead = {nets[k + 1]: (lp[0], lp[1]) for k, lp in enumerate(lumped) if k >= 1 and "bead" in lp[3] and k + 1 < len(nets)}
        hops, past = [], []
        for ref, pins, amps, name in sorted(c.get("sinks", []), key=lambda s: -s[2]):
            if ref == "U1001" and not isinstance(pins, str):
                continue                                  # the core's and VCCIO's rails: the islands (dig_pours)
            if ref == "U1001":
                to = [("U1001", "@" + pins)]
                if pins in bead:
                    (ba, na), (bb, nb) = bead[pins]
                    hops.append((rail, frm, [(ba, na)], amps))
                    past.append((pins, (bb, nb), to, amps))
                else:
                    hops.append((rail, frm, to, amps))
                continue
            hops.append((rail, frm, [(ref, p) for p in pins] if isinstance(pins, list) else [(ref, None)], amps))
        rest = sum(h[3] for h in hops)
        for h in hops:
            out.append(h + (total if total <= 1.0 + 1e-9 else rest,))
            rest -= h[3]
        for h in past:
            out.append(h + (total if total <= 1.0 + 1e-9 else h[3],))
    if VBUS_S_HOP:
        out += VBUS_S_CASES
    return out


# (layout agent 7, walled-nets helper, 2026-11-26, the coordinator's power group) USB-C's VBUS after its 50 mohm shunt
# (R1312) to the two TPS2121 muxes' IN2 pins: not one of S3's DC cases, so the router joined it at pwr5 widths after the
# hops, and both mux pins (U1304.2 in the ISNS_5V pour's notch, U1311.2) and the INA3221's VBUS_S pin U1309.11 were
# walled in by then (wall_base).  Sized for USB-C's 1.5 A at 5 V, as the hop power_w gives it (1.5 mm, 2 vias a change);
# the heater mux's leg at 0.5 A.  OFF by default (DRONECHIRP_VBUS_S_HOP=1 lays them): in wall_b3 both hops were laid
# (necked at 0.8 mm) and VBUS_S went from 3 pieces to 2 (U1309.11 still walled, by +5V_HEAT), but the trunk ran past
# R1337.1 and walled ISNS_5V_BUCK there, and VBUS, whole before, was walled in at J1201.A9 (a +3V3 fan-out via moved under
# it): reverted, for the power helper.
VBUS_S_HOP = os.environ.get("DRONECHIRP_VBUS_S_HOP", "0") == "1"
VBUS_S_CASES = [("VBUS_S", ("R1312", "2"), [("U1304", "2")], 1.5, 1.5),
                ("VBUS_S", ("R1312", "2"), [("U1311", "2")], 0.5, 0.5)]


def _npads(pads, ref):
    c = pads.__dict__.setdefault("_npads", {})
    if not c:
        for r, _ in pads.xy:
            c[r] = c.get(r, 0) + 1
    return c.get(ref, 0)


def route_pads(R, pads, net, a, bs, width, layer_cost=OUTER, max_pop=1200000):
    """Join the piece holding pad `a` ((ref, num)) to the piece holding the nearest of pads `bs` ((ref, num); num None:
    any of ref's pads on the net), at `width`.  True if they are one piece afterwards.
    (the power helper of layout agent 3, 2026-11-26: the search is _hop_search's, which the power hops call themselves)"""
    st, path, _ = _hop_search(R, pads, net, a, bs, width, layer_cost=layer_cost, max_pop=max_pop)
    if st == "joined":
        return True
    if path is None:
        return False
    R.lay(net, path, width)
    return True


def _hop_search(R, pads, net, a, bs, width, layers=ST.ALL, layer_cost=OUTER, via_cost=None, max_pop=1200000,
                near=None):
    """(the power helper of layout agent 3, 2026-11-26) route_pads' pieces and search, without laying: returns (status,
    path, (starts found, goals found)); status "joined" (already one piece), "missing" (no piece holds a or any of bs),
    "found" or "failed".  layers, via_cost: the power hops keep their high-current hops on F/B and price a layer change
    by its companion vias.
    (layout agent 7's power-hop helper, 2026-11-26) near: a test on the items of a's piece; when given, the search starts
    only from the items that pass it (a second hop that must leave a given part of the piece: U1305_WEST)."""
    groups = R.groups(net)
    def piece(ref, num):
        for g in groups:
            for i in g:
                w = R.items[i].what
                if "." in w and w.rsplit(".", 1)[0] == ref and (num is None or w.rsplit(".", 1)[1] == num):
                    return g
        return None
    src = piece(*a)
    # the load's own pads on the net, and (for a whole chip, num None) every two-pad part's pad on the net within 6 mm of
    # the chip: a 0.6-1.5 mm feed lands on its decoupling or its pour, not on a 0.25 mm pin among other nets' pins
    cand = list(bs)
    for ref, num in bs:
        if num is None and ref in pads.centre:
            cx, cy = pads.centre[ref]
            cand += [k for k in pads.of.get(net, []) if k in pads.xy and k[0] != ref and _npads(pads, k[0]) == 2
                     and math.hypot(pads.xy[k][0] - cx, pads.xy[k][1] - cy) < 6.0]
    dsts = []
    for b in cand:
        g = piece(*b)
        if g is not None and all(g is not d for d in dsts):
            dsts.append(g)
    if src is None or not dsts:
        return "missing", None, (False, False)
    if any(g is src for g in dsts):
        return "joined", None, (True, True)
    if near is not None:
        src = [i for i in src if near(R.items[i])]
        if not src:
            return "missing", None, (False, False)
    dst = [i for g in dsts for i in g]
    cls = R.cls_for(net, width)
    edge = _edge_keep(R, width)
    R.lift(net)
    try:
        starts, goals = R.fit_cells(src, layers, cls), R.fit_cells(dst, layers, cls)
        path = None
        if starts and goals:
            guard = R.own_via_guard(net)
            try:
                path = R.g.route(starts, goals, cls, layers=layers, allow_via=len(layers) > 1, max_pop=max_pop, bbox=None,
                                 via_cost=RR.VIA_COST if via_cost is None else via_cost, layer_cost=layer_cost,
                                 own=R.nid(net), via_cls=R.via_kind.get(net, "via"))
            finally:
                R.restore_novia(guard)
    finally:
        R.drop(net)
        _unhalo(R, edge)
    return ("found" if path else "failed"), path, (bool(starts), bool(goals))


def _edge_keep(R, width):
    """(the power helper of layout agent 3, 2026-11-26) For one hop search at `width`: the slots' keep-out (plan_and_route:
    0.5 mm round each, for centres) grown to width/2 + 0.37 mm, so a wide track's copper keeps the rules' 0.3 mm
    copper-to-edge (+0.07 for the grid's cells).  gate_rf3 (the RF helper's gate on this power class): 7
    copper_edge_clearance items, the 1.0-1.5 mm +2V5_CML and +5V_HEAT hops along the cold slot's ends (board (75, 129)).
    Returns what to put back (_unhalo)."""
    import outline as O
    m = width / 2 + 0.37
    if m <= 0.5 + 1e-9:
        return []
    saved = []
    for (x0, y0, x1, y1) in O.SLOTS + list(O.CUTAWAY):
        i0, j0, i1, j1 = R.g.box(x0 - m, y0 - m, x1 + m, y1 + m)
        for L in range(RR.NL):
            kl = R.g.keep[L]
            for j in range(j0, j1 + 1):
                for i in range(i0, i1 + 1):
                    k = j * R.g.nx + i
                    if not kl[k]:
                        kl[k] = 1
                        saved.append((L, k))
    return saved


def power_amps(R, pads):
    """{net: amps} for the power class's via counts: the hops' currents (the most a net carries), the drone input's
    nets 3.5 A (25 W at 7 V), USB's VBUS 3 A.
    (the power helper of layout agent 3, 2026-11-26: each net's largest sizing current from power_cases, which already
    gives a rail's trunk its total: the old second loop, the ISNS current onto the shunt's other side, is that rule)"""
    full = {n.split("/")[-1]: n for n in R.by_net}
    out = {}
    for net, a, bs, amps, sz in power_cases():
        if net in full:
            out[full[net]] = max(out.get(full[net], 0.0), sz)
    for n in R.by_net:
        if VIN_RE.search(n):
            out[n] = max(out.get(n, 0.0), 3.5)
        elif n.endswith("VBUS") or n.endswith("VBUS_S"):
            out[n] = max(out.get(n, 0.0), 3.0)
    return out


def power_stitch(R, pads, amps_of, at=None):
    """Two vias per layer change at 1 A, three at 2 A (S3 (c), at most 1.0 A a via): beside each via of such a net that
    joins its tracks on two or more layers, companions along one of its tracks 0.65-1.25 mm out, each joined on the other
    layers by a stub from the first via, all checked exactly against the copper round them.  Returns (added, short).
    (the power helper of layout agent 3, 2026-11-26, S3b's fix 4: 11 changes were short of their count on gate_m1, among
    them +5V's two at 2.91 A, +3V3's at 1.84 A and ISNS_1V2's at 1.0 A, whose tracks were too short for a spot along
    them.  Now:
      - at: {(net, x, y): amps} (x, y to 0.01 mm), the planned hops' own vias at their own hop's current (power_hops), and
        only those; without it (the routed pass) every via of a net at the net's amps_of as before;
      - where the tracks leave no room along them, companions on a ring round the via (0.7, 0.95, 1.25 mm, every 30
        degrees), each joined to the first by a stub on every layer the via's tracks use (as wide as the narrowest of
        them there, at most 1.0 mm, else 0.6), checked exactly the same way;
      - the vias still short are listed in R._stitch_short as (net, x, y, amps, have, want).)"""
    added = short_ = 0
    R.__dict__["_stitch_short"] = shorts = []
    if at is not None:
        work = {}
        for (n, vx, vy), a_ in at.items():
            work.setdefault(n, {})[(vx, vy)] = a_
    else:
        work = {n: None for n in amps_of}
    for net in work:
        if net not in R.by_net:
            continue
        vias = [i for i in R.by_net[net] if R.items[i].what == "via" and R.items[i].seg]
        tracks = [R.items[j].seg for j in R.by_net[net] if R.items[j].what == "track" and R.items[j].seg]
        done_xy = []
        for i in vias:
            if not R.items[i].seg:
                continue
            _, x, y, d = R.items[i].seg
            amps = amps_of.get(net, 0.0) if work[net] is None else work[net].get((round(x, 2), round(y, 2)))
            if amps is None:
                continue
            # (power helper 2, 2026-11-26: S3b fix 2, POWER_MIN_VIAS, +2V5_SMP's 2 vias a change at 0.5 A)
            k = max(power_vias(amps), POWER_MIN_VIAS.get(net.split("/")[-1], 0))
            if k < 2:
                continue
            if any(math.hypot(x - u, y - v) < 1.4 for u, v in done_xy):
                continue                                  # a companion of an earlier one
            touch = {}
            for L, a, b, w in tracks:
                for p, q in ((a, b), (b, a)):
                    if math.hypot(p[0] - x, p[1] - y) < 0.06:
                        touch.setdefault(L, []).append((q, w))
            if len(touch) < 2:
                continue
            need = k - 1
            box = (x - 3.0, y - 3.0, x + 3.0, y + 3.0)
            copper = {L_: local_copper(R, L_, box) for L_ in range(RR.NL)}
            vr = RT.VIA[0] / 2
            for La in sorted(touch):
                for q, w in touch[La]:
                    L_q = math.hypot(q[0] - x, q[1] - y)
                    if L_q < 0.6:
                        continue
                    ux, uy = (q[0] - x) / L_q, (q[1] - y) / L_q
                    for dist in (0.65, 0.95, 1.25):
                        if need <= 0 or dist > L_q:
                            break
                        c = (x + ux * dist, y + uy * dist)
                        if not _via_free(R, copper, net, *c, r=vr):
                            continue
                        others = [Lb for Lb in touch if Lb != La]
                        wb = {Lb: min(w2 for _, w2 in touch[Lb]) for Lb in others}
                        if not all(_clear_of(copper[Lb], net, (x, y), c, wb[Lb] / 2 + RR.CLEAR) and _keep_free(R, Lb, (x, y), c)
                                   for Lb in others):
                            continue
                        for Lb in others:
                            R.track(net, Lb, (x, y), c, wb[Lb])
                        R.via(net, *c, size=RT.VIA)
                        copper = {L_: local_copper(R, L_, box) for L_ in range(RR.NL)}
                        added += 1
                        need -= 1
                        done_xy.append(c)
                if need <= 0:
                    break
            # (the power helper) the ring round the via, where its tracks gave no room
            placed = [c for c in done_xy if math.hypot(c[0] - x, c[1] - y) < 1.4]
            for dist in (0.7, 0.95, 1.25):
                for deg in range(0, 360, 30):
                    if need <= 0:
                        break
                    c = (x + dist * math.cos(math.radians(deg)), y + dist * math.sin(math.radians(deg)))
                    if any(math.hypot(c[0] - u, c[1] - v) < 0.55 for u, v in placed):
                        continue
                    if not _via_free(R, copper, net, *c, r=vr):
                        continue
                    wb = {}
                    for Lb in touch:
                        w0 = min(1.0, min(w2 for _, w2 in touch[Lb]))
                        for wt in (w0, 0.6) if w0 > 0.6 else (w0,):
                            if _clear_of(copper[Lb], net, (x, y), c, wt / 2 + RR.CLEAR) and _keep_free(R, Lb, (x, y), c):
                                wb[Lb] = wt
                                break
                    if len(wb) < len(touch):
                        continue
                    for Lb, wt in wb.items():
                        R.track(net, Lb, (x, y), c, wt)
                    R.via(net, *c, size=RT.VIA)
                    copper = {L_: local_copper(R, L_, box) for L_ in range(RR.NL)}
                    added += 1
                    need -= 1
                    placed.append(c)
                    done_xy.append(c)
            done_xy.append((x, y))
            if need > 0:
                short_ += 1
                shorts.append((net, x, y, amps, k - need, k))
    return added, short_


RETURN_VIAS = os.environ.get("DRONECHIRP_RETURN_VIAS", "1") == "1"
GND_FINAL = os.environ.get("DRONECHIRP_GND_FINAL", "0") == "1"   # (ground-via helper: gen/gndfinal.py after return_vias)


FAST_SIG_RE = re.compile(r"(^|/)(CLK_S[01]_[PN]|FO2_IN[PN]|SM_CKB?|DLY_(IN|OUT)_[PN]|REF_MON_[PN]|INJ\d?_[PN]|"
                         r"G[01]_INJ[PN]|INJ[01]_[PN]|Net-\(C[23]0[810]-Pad2\)|Net-\(U104-OUT3_[PN]\))$")


def return_vias(R, kinds, reach=1.0):
    """(the layout rework agent, 2026-11-26; S3's SIMULATION_PLAN.md section 5 (f), from the coordinator) every via of a
    fast net (the router's "rf" and "bb" kinds: the SerDes pairs, REFCLK, P2C_CLK, REF_MON, the clock legs, loopback,
    injection) has a ground via within `reach` mm, so its return current changes planes beside it (on the pod, fast vias
    without one drove ten cavity modes near the clock harmonics).  A 0.3/0.15 mm ground via on the nearest free spot
    0.5-1.0 mm out, checked exactly.  Returns (added, already had one, no spot)."""
    gnd = [R.items[i].seg[1:4] for i in R.by_net.get("GND", []) if R.items[i].what == "via" and R.items[i].seg]
    rpad = lambda d: (RT.SMALL_VIA[0] if abs(d - RT.SMALL_VIA[1]) < 1e-6 else RT.VIA[0]) / 2
    added = had = none = 0
    for net, k in kinds.items():
        # (layout agent 3, 2026-11-26) and the pair legs the router counts as "sig" (38 of sim/pair_skew's 118 leg nets:
        # the samplers' clock and D legs, the delay chip's, REF_MON, the injection and loopback taps, OUT3's)
        if k not in ("rf", "bb") and not FAST_SIG_RE.search(net):
            continue
        for i in list(R.by_net.get(net, [])):
            it = R.items[i]
            if it.what != "via" or not it.seg:
                continue
            _, x, y, d = it.seg
            # (layout agent 6, 2026-11-26, the coordinator's rule (a)) a fast via that exits on an inner layer gets
            # antipads (gen/antipads.py: 0.8 mm on In3, 0.9 on In4), and a ground via inside them joins neither fill:
            # its own ground via stands where its pad overlaps In4's fill past the hole by AP.GND_OVERLAP (a new
            # 0.3 mm one 0.9-1.0 mm out).  With no spot there, an existing ground via within reach is kept and
            # antipads.add shrinks the holes toward the floor for it (rule (b))
            # (KiCad joins a ground via to a fill only with its centre outside the hole: antipads.GND_CENTRE_OUT; so
            # 0.95-1.0 mm keeps In4's 0.9 whole, and one 0.85-0.9 out has In4's hole cut to 0.8-0.85 for it)
            holed = is_fast(R, net) and _inner_joined(R, net, x, y)
            lo = (lambda rg: AP.ANTIPAD_R + AP.GND_CENTRE_OUT - 1e-6) if holed else (lambda rg: 0.0)
            if any(lo(rpad(gd)) <= math.hypot(x - gx, y - gy) <= reach for gx, gy, gd in gnd):
                had += 1
                continue
            box = (x - 2.0, y - 2.0, x + 2.0, y + 2.0)
            copper = {L_: local_copper(R, L_, box) for L_ in range(RR.NL)}
            spot = None
            radii = (0.55, 0.65, 0.75, 0.85, 0.95)
            if holed:
                radii = (0.95, 1.0, 0.9, 0.85) + (() if any(math.hypot(x - gx, y - gy) <= reach for gx, gy, _ in gnd)
                                                  else radii)
            # (ECP5 layout agent 12's gates helper, the via roles) 0.45/0.25 first; 0.30/0.15 only where small_via_ok
            sizes = [tuple(RT.VIA), tuple(SMALL_VIA)] if RETURN_VIA_SIZE != "small" else [tuple(SMALL_VIA)]
            for sz in sizes:
                for r in radii:
                    for a in range(16):
                        q = (round(x + r * math.cos(a * math.pi / 8), 3), round(y + r * math.sin(a * math.pi / 8), 3))
                        if sz[0] < RT.VIA[0] - 1e-6 and not small_via_ok(*q):
                            continue
                        if _via_free(R, copper, "GND", *q, r=sz[0] / 2) and not R.g.novia[R.g.k(*q)]:
                            spot = q
                            break
                    if spot:
                        break
                if spot:
                    break
            if spot is None:
                if holed and any(math.hypot(x - gx, y - gy) <= reach for gx, gy, _ in gnd):
                    had += 1                      # (rule (b): antipads.add shrinks the holes for the one there)
                else:
                    none += 1
                continue
            R.via("GND", *spot, size=sz)
            gnd.append(spot + (sz[1],))
            added += 1
    return added, had, none


def _inner_joined(R, net, x, y):
    """(layout agent 6) Does a track of `net` on In2 or In3 end at the via at (x, y)?"""
    for i in R.by_net.get(net, []):
        it = R.items[i]
        if it.seg and it.seg[0] in (1, 3, 4) and len(it.seg) == 4 and hasattr(it.seg[1], "__len__"):   # (In4: 8 layers)
            if any(abs(e[0] - x) < 0.05 and abs(e[1] - y) < 0.05 for e in (it.seg[1], it.seg[2])):
                return True
    return False


def neck_clear(R, min_w=0.35, steps=(0.5, 0.4, 0.3, 0.25)):
    """(layout agent 3, 2026-11-26) Every track item at min_w or wider tested exactly (KiCad's shapes) against the other
    nets' pads, tracks and vias on its layer at the larger of the two items' own clearances; one that collides is
    narrowed to the first of `steps` that clears (only copper comes off, so nothing new can collide).  The power class's
    0.6 mm feeds ended on 0.5 mm pitch LDO pins at full width, 0.06 mm from the next pin (the PG pads of U106, U404,
    U405) or from its NR/SS line: the grid's goal cells pass a wide track a few hundredths too close at a fine pin.
    Returns (narrowed, left colliding)."""
    B = R.board
    cell = 1.0
    buckets = {}

    def put(key, obj):
        bb = obj.GetBoundingBox()
        x0, y0 = int(pcbnew.ToMM(bb.GetLeft()) // cell), int(pcbnew.ToMM(bb.GetTop()) // cell)
        x1, y1 = int(pcbnew.ToMM(bb.GetRight()) // cell), int(pcbnew.ToMM(bb.GetBottom()) // cell)
        for i in range(x0, x1 + 1):
            for j in range(y0, y1 + 1):
                buckets.setdefault((i, j), []).append((key, obj))

    for fp in B.GetFootprints():
        for pad in fp.Pads():
            put("pad", pad)
    for t in B.GetTracks():
        put("trk", t)
    narrowed = left = 0
    for it in list(R.items):
        obj = getattr(it, "obj", None)
        seg = getattr(it, "seg", None)
        if obj is None or not seg or it.what == "dead" or seg[0] == "via" or obj.GetClass() != "PCB_TRACK":
            continue
        w = pcbnew.ToMM(obj.GetWidth())
        if w < min_w - 1e-6:
            continue
        L = obj.GetLayer()
        code = obj.GetNetCode()
        bb = obj.GetBoundingBox()
        m = 0.6
        x0, y0 = int((pcbnew.ToMM(bb.GetLeft()) - m) // cell), int((pcbnew.ToMM(bb.GetTop()) - m) // cell)
        x1, y1 = int((pcbnew.ToMM(bb.GetRight()) + m) // cell), int((pcbnew.ToMM(bb.GetBottom()) + m) // cell)
        near, seen = [], set()
        for i in range(x0, x1 + 1):
            for j in range(y0, y1 + 1):
                for key, o in buckets.get((i, j), ()):
                    if id(o) in seen or o.GetNetCode() == code or (code and o.GetNetCode() == 0 and key == "trk"):
                        continue
                    seen.add(id(o))
                    if not o.IsOnLayer(L):
                        continue
                    near.append(o)
        if not near:
            continue

        def hits():
            sh = obj.GetEffectiveShape(L)
            for o in near:
                # (the rules' 0.15 mm at least: inside the build the board has no net classes yet, so the items' own
                # clearances read about 0 and only overlaps counted: 0 narrowed on gate_pw7, 5 items left)
                cl = max(obj.GetOwnClearance(L), o.GetOwnClearance(L), pcbnew.FromMM(0.15 + 0.005),
                         pcbnew.FromMM(max(R.net_clear.get(obj.GetNetname(), 0.0), R.net_clear.get(o.GetNetname(), 0.0))
                                       + 0.005) if hasattr(R, "net_clear") else 0)
                if HOLE_EXACT:                      # (layout agent 8) a via's bare hole on In2/In3: the 0.2 mm hole rule
                    cl = HL.clear_to(o, L, cl)
                if sh.Collide(o.GetEffectiveShape(L).get() if hasattr(o.GetEffectiveShape(L), "get") else
                              o.GetEffectiveShape(L), cl - pcbnew.FromMM(0.002)):
                    return True
            return False
        if not hits():
            continue
        ok = False
        for nw in [x for x in steps if x < w - 1e-6]:
            obj.SetWidth(pcbnew.FromMM(nw))
            if not hits():
                ok = True
                it.seg = (seg[0], seg[1], seg[2], nw)
                break
        if ok:
            narrowed += 1
        else:
            obj.SetWidth(pcbnew.FromMM(w))
            left += 1
    return narrowed, left


# (the power helper of layout agent 3, 2026-11-26) S3b's fixes 1, 2, 4 and 5 (CLAUDE_CODE_CHAT.md, "Simulation agent S3b",
# job 1, and the coordinator's brief): each hop at its sizing current's class (power_cases), the narrow fallback kept to
# a POWER_NECK mm neck at an end whose pad takes no class-width track and the middle searched again at the class, every
# hop widened past its necks toward power_w_full by an exact corridor test (_fits), hops above 1.2 A on F/B only with a
# layer change priced at its companion vias, each hop's vias recorded at its current for power_stitch, and +1V2's shunt
# stubs and feedback tap (core_1v2).
POWER_NECK = 1.0                                  # mm of a hop kept at its narrow width at an end that needs it
_WIDEN_CLS = ("mid2", "wide", "fat", "vin")


def _lay_ids(R, net, path, width):
    """R.lay, returning the new items' ids."""
    n0 = len(R.items)
    R.lay(net, path, width)
    return list(range(n0, len(R.items)))


def _neck_cut(R, path, neck=POWER_NECK):
    """The index i where path[:i + 1] first runs `neck` mm, or the last step before its first layer change."""
    d = 0.0
    for i in range(1, len(path)):
        if path[i][0] != path[i - 1][0]:
            return i - 1
        (x0, y0), (x1, y1) = R.g.pos(path[i - 1][1]), R.g.pos(path[i][1])
        d += math.hypot(x1 - x0, y1 - y0)
        if d >= neck - 1e-9:
            return i
    return len(path) - 1


def _fits(R, net, L, a, b, w):
    """(the power helper) Does a track of `net` at width w along a-b clear every other net's copper (the net lifted)?
    The class grid with the widest class not wider than w, every cell within (w/2 - its half width) + 0.14 mm of the
    centre line free (0.14: a cell's 0.071 mm offset twice, so copper anywhere is at least w/2 + 0.15 mm off), no
    keep-out, no other net's pour.  routing.Router.fatten instead asks w's own class free on the centre line, so a 1.0 mm
    track needs a 1.6 mm class's room there."""
    cls = max((c for c in _WIDEN_CLS if 2 * RR.CLASSES[c] <= w + 1e-9), key=lambda c: RR.CLASSES[c], default="mid2")
    hw = RR.CLASSES[cls]
    g, kl, zl, me = R.g.g[(L, cls)], R.g.keep[L], R.g.zone[L], R.nid(net)
    seg = ("seg", a[0], a[1], b[0], b[1], 0.0)
    for k in R.g.shape_cells(seg, max(0.0, w / 2 - hw) + 0.14):
        if g[k] or kl[k]:
            return False
    for k in R.g.shape_cells(seg, w / 2):
        if zl[k] and zl[k] != me:
            return False
    return True


def _fits_x(R, net, L, a, b, w, copper):
    """(the power helper) _fits exactly: the segment at width w at least RR.CLEAR (0.16 mm; 0.21 mm to Power_VIN) from
    every other net's copper on layer L (local_copper: pads as their boxes, tracks, vias), no keep-out (the slots and the
    T's cut-aways are keep-outs) or other net's pour under it, inside the board's outer edge by 0.3 mm.  _fits' grid test
    rejected anything under w/2 + 0.30 mm from other copper (the dilated grid's cells twice), so a narrow path laid along
    a pad, as the router lays it, never widened (ISNS_5V and ISNS_HEAT, 0.4 mm whole)."""
    hw = w / 2
    gx0, gy0, gx1, gy1 = R.g.x0, R.g.y0, R.g.x0 + R.g.w, R.g.y0 + R.g.h
    for p in (a, b):
        if not (gx0 + 0.3 + hw <= p[0] <= gx1 - 0.3 - hw and gy0 + 0.3 + hw <= p[1] <= gy1 - 0.3 - hw):
            return False
    if not _clear_of(copper[0], net, a, b, hw + RR.CLEAR) or not _clear_of(copper[1], net, a, b, hw + 0.21):
        return False
    kl, zl, me = R.g.keep[L], R.g.zone[L], R.nid(net)
    for k in R.g.shape_cells(("seg", a[0], a[1], b[0], b[1], 0.0), hw):
        if kl[k] or (zl[k] and zl[k] != me):
            return False
    return True


def _widen(R, net, ids, W, keep_narrow=(), piece=1.5, neck=POWER_NECK):
    """(the power helper) Widen the hop's tracks `ids` toward W wherever _fits finds room: each whole track first, then
    those still under W cut in pieces of at most `piece` mm, each piece on its own, so a tight spot narrows only its own
    piece (fatten cut a track only 1.5 mm from its ends: S3b found +3V3_DLY's 113 mm hop left at its 0.4 mm fallback).
    Tracks within POWER_NECK of another net's fine-pitch chip pin (keep_narrow) stay as laid: room for its own line
    out.  Returns the hop's ids as they now are."""
    steps = [w for w in (2.0, 1.5, 1.2, 1.0, 0.8, 0.6, 0.5, 0.4) if w <= W + 1e-9]
    clear = max(RR.CLEAR, R.net_clear.get(net, 0.0))
    segs = [R.items[i].seg for i in ids if R.items[i].what == "track" and R.items[i].seg]
    if not segs:
        return [i for i in ids if R.items[i].what != "dead"]
    bx0 = min(min(a[0], b[0]) for _, a, b, _ in segs) - 2.0
    bx1 = max(max(a[0], b[0]) for _, a, b, _ in segs) + 2.0
    by0 = min(min(a[1], b[1]) for _, a, b, _ in segs) - 2.0
    by1 = max(max(a[1], b[1]) for _, a, b, _ in segs) + 2.0
    # (power helper 2, 2026-11-26, the coordinator's S3b fix 5) a pin may come as (x, y, layer): it then holds narrow only
    # the hop's tracks on its own layer (an SMD pin is walled in by copper on its layer alone; S3b's 0.4 mm +5V on B.Cu
    # under U1304 was held by U1304's F.Cu pins), and `neck` is the pin rule's reach (POWER_NECK unless the hop says)
    near = [(p[0], p[1], p[2] if len(p) > 2 else None) for p in keep_narrow if bx0 <= p[0] <= bx1 and by0 <= p[1] <= by1]
    # (the exact test's copper: the other nets' on each layer round the hop, Power_VIN's apart for its 0.2 mm class)
    cop = {}

    def copper_of(L):
        if L not in cop:
            c = local_copper(R, L, (bx0 - 1.0, by0 - 1.0, bx1 + 1.0, by1 + 1.0))
            # a via whose land this layer lacks (unconnected layers' pads removed) still has its hole: at least the
            # 0.45 mm via's land, so the hole keeps its clearance too
            c = [(n_, k_, (sh[0], sh[1], max(sh[2], 0.225)), (sh[0] - 0.225, sh[1] - 0.225, sh[0] + 0.225, sh[1] + 0.225), w_)
                 if k_ == "disc" else (n_, k_, sh, bb_, w_) for n_, k_, sh, bb_, w_ in c]
            cop[L] = ([x for x in c if not VIN_RE.search(x[0])], [x for x in c if VIN_RE.search(x[0])])
        return cop[L]

    def pinned(a, b, L=None):
        return any(RT.pt_seg((x, y), a, b) < neck for x, y, pl in near if pl is None or L is None or pl == L)

    def attempt(cands):
        # a track laid at a narrow class hugs what it passed: widened on its own centre line it finds no room on the
        # hugging side, so each width is also tried moved sideways by up to half the gain, the new copper always
        # holding the old (both ends and the whole of its width), a stub at each end from the old end to the new
        short, stubs = [], []
        R.lift(net)
        try:
            for i in cands:
                it = R.items[i]
                L, a, b, w = it.seg
                if w >= W - 1e-6:
                    continue
                if pinned(a, b, L):
                    short.append(i)               # cut below, so its part away from the pins can widen
                    continue
                n_ = math.hypot(b[0] - a[0], b[1] - a[1])
                nx_, ny_ = ((a[1] - b[1]) / n_, (b[0] - a[0]) / n_) if n_ > 1e-6 else (0.0, 0.0)
                best = None
                for wn in steps:
                    if wn <= w + 1e-6:
                        break
                    om = (wn - w) / 2              # the near edge stays where the narrow track's was
                    for o in ((0.0, om, -om, om / 2, -om / 2) if n_ > 1e-6 else (0.0,)):
                        a2, b2 = (a[0] + o * nx_, a[1] + o * ny_), (b[0] + o * nx_, b[1] + o * ny_)
                        if _fits_x(R, net, L, a2, b2, wn, copper_of(L)):
                            best = (wn, a2, b2, o)
                            break
                    if best:
                        break
                if best is not None:
                    wn, a2, b2, o = best
                    it.obj.SetWidth(pcbnew.FromMM(wn))
                    if o:
                        it.obj.SetStart(R.P(*a2))
                        it.obj.SetEnd(R.P(*b2))
                        stubs += [(L, a, a2, w), (L, b, b2, w)]
                    it.seg = (L, a2, b2, wn)
                    it.stamp = R.g.obstacle(("seg", a2[0], a2[1], b2[0], b2[1], wn / 2), [L], clear)
                if (best[0] if best else w) < W - 1e-6:
                    short.append(i)
        finally:
            R.drop(net)
        for L, p, q, w in stubs:                  # laid after the drop: R.track stamps its own copper
            R.track(net, L, p, q, w)
            R.items[-1].routed = True
            extra.append(len(R.items) - 1)
        return short

    extra = []
    tr = [i for i in ids if R.items[i].what == "track" and R.items[i].seg]
    short = attempt(tr)
    pieces = []
    for i in short:
        it = R.items[i]
        L, a, b, w = it.seg
        n = math.hypot(b[0] - a[0], b[1] - a[1])
        m = int(math.ceil(n / piece - 1e-9))
        if m < 2:
            continue
        routed = it.routed
        R._kill(i)
        pts = [(a[0] + (b[0] - a[0]) * t / m, a[1] + (b[1] - a[1]) * t / m) for t in range(m + 1)]
        for q0, q1 in zip(pts, pts[1:]):
            R.track(net, L, q0, q1, w)
            R.items[-1].routed = routed
            pieces.append(len(R.items) - 1)
    if pieces:
        attempt(pieces)
    return [i for i in ids if R.items[i].what != "dead"] + pieces + extra


# (the power helper of layout agent 3, 2026-11-26, at layout agent 3's request) The RF corner helper's diag_rp found three
# nets walled in by 0.6 mm power hops run along their pins: LOOP0_P at C208.1 (+2V5_CML), LOOP1_P at U811.19 (+3V3_RF)
# and G0_MUX_N at U711.4 (+2V5_SMP).  DRONECHIRP_POWER_HALO (mm, 0 = off): for a hop's class-width searches, a keep-out
# that far round every pad of another signal net (not GND, not a supply, not unconnected) within 15 mm of the hop's ends,
# on its part's side, the hop's own end parts excepted: a 0.8 mm track then passes 0.46 mm off such a pad, room for one
# 0.15 mm line out.  A hop that finds no way with it is searched again without.
POWER_HALO = float(os.environ.get("DRONECHIRP_POWER_HALO", "0.86"))
# (layout agent 7, walled-nets helper, 2026-11-26, the coordinator's power group) the rail monitors' sense pins (INA3221 /
# INA226: their ISNS_* and VBUS_S inputs, POWER_RE nets but 0.25-0.35 mm signal pins there) get the halo too: on pl_tap5
# the +3V3 hop's 1.5 mm B.Cu run passed 0.18 mm from U411.2 (ISNS_GNSS) and walled it in, and ISNS_5V_BUCK's U1310.15
# hung on the same run's way.  OFF by default (DRONECHIRP_MON_HALO=1 turns it on): in wall_b3 it moved that run off
# U411's pins, but ISNS_GNSS stayed walled (+2V8_GNSS's line along the pin ends), so it joins nothing alone and only
# reroutes +3V3's trunk; with the ISNS_GNSS via (WALL_ESC) it joins ISNS_GNSS but walls ISNS_5V_BUCK and U406-FB_PG.
MON_HALO = os.environ.get("DRONECHIRP_MON_HALO", "0") == "1"
MON_PIN_RE = re.compile(r"(^|/)(ISNS_[A-Z0-9_]+|VBUS_S)$")


def _monitors(R):
    """The rail monitors' refs (a footprint whose value starts INA), cached on R; empty with MON_HALO off."""
    m = R.__dict__.get("_mon_refs")
    if m is None:
        m = R._mon_refs = {fp.GetReference() for fp in R.board.GetFootprints()
                           if MON_HALO and fp.GetValue().upper().startswith("INA")}
    return m


def _halo(R, pads, net, a, bs, reach=15.0):
    """Lay the pin halo for one hop (see POWER_HALO); returns what to put back (_unhalo)."""
    ends = {a[0]} | {r for r, _ in bs}
    pts = [pads.xy[k] for k in [a] + list(bs) if k in pads.xy] + [pads.centre[r] for r in ends if r in pads.centre]
    if not pts:
        return []
    x0, y0 = min(p[0] for p in pts) - reach, min(p[1] for p in pts) - reach
    x1, y1 = max(p[0] for p in pts) + reach, max(p[1] for p in pts) + reach
    cache = R.__dict__.setdefault("_halo_cells", {})
    mons = _monitors(R)
    saved = []
    for key, (x, y) in pads.xy.items():
        if key[0] in ends or not (x0 <= x <= x1 and y0 <= y <= y1):
            continue
        n = pads.net.get(key, "")
        short = n.split("/")[-1]
        if (not n or n == net or short == "GND" or short.startswith("+") or short.startswith("unconnected")
                or ((POWER_RE.search(n) or VIN_RE.search(n)) and not (key[0] in mons and MON_PIN_RE.search(n)))):
            continue
        L = pads.layer.get(key[0], 0)
        cells = cache.get(key)
        if cells is None:
            w, h = pads.size[key]
            cells = cache[key] = R.g.shape_cells(("rect", x, y, w / 2, h / 2, 0.0), POWER_HALO)
        kl = R.g.keep[L]
        for k in cells:
            if not kl[k]:
                kl[k] = 1
                saved.append((L, k))
    # (the power helper, at layout agent 3's request) and the escape band round each ball field (from its keep-out to
    # 1.5 mm past its escapes' ends, exit_band's ring) on every layer, unless the hop goes to that chip: r1p, the old
    # power class, left about 20 more signal nets in pieces than r1 without it
    P = plan_obj()
    for ref, E, half, ex in ((BGA.REF, BGA._escape(P), BGA.MID * BGA.PITCH, BGA.EXIT),
                             (BGA.EMMC, BGA._emmc(P), 6.5 * BGA.EMMC_PITCH, max(BGA.EMMC_BODY) + 0.5)):
        if ref in ends:
            continue
        cells = cache.get(("band", ref))
        if cells is None:
            m0, m1 = half + BGA.VIA[0] / 2 + 0.15, ex + 1.5
            outer = [E.to_board((sx * m1, sy * m1)) for sx in (-1, 1) for sy in (-1, 1)]
            inner = [E.to_board((sx * m0, sy * m0)) for sx in (-1, 1) for sy in (-1, 1)]
            ox0, oy0 = min(q[0] for q in outer), min(q[1] for q in outer)
            ox1, oy1 = max(q[0] for q in outer), max(q[1] for q in outer)
            ix0, iy0 = min(q[0] for q in inner), min(q[1] for q in inner)
            ix1, iy1 = max(q[0] for q in inner), max(q[1] for q in inner)
            i0, j0, i1, j1 = R.g.box(ox0, oy0, ox1, oy1)
            cells = []
            for j in range(j0, j1 + 1):
                for i in range(i0, i1 + 1):
                    k = j * R.g.nx + i
                    x, y = R.g.pos(k)
                    if not (ix0 <= x <= ix1 and iy0 <= y <= iy1):
                        cells.append(k)
            cache[("band", ref)] = cells
        for L in range(RR.NL):
            kl = R.g.keep[L]
            for k in cells:
                if not kl[k]:
                    kl[k] = 1
                    saved.append((L, k))
    return saved


def _signal_net(n):
    """A signal net for the pin halo and the widening's pin rule: not GND, a supply, an unconnected pad or a power-stage
    net."""
    short = n.split("/")[-1]
    return bool(n) and not (short == "GND" or short.startswith("+") or short.startswith("unconnected")
                            or POWER_RE.search(n) or VIN_RE.search(n))


def _unhalo(R, saved):
    for L, k in saved:
        R.g.keep[L][k] = 0


def _power_hop(R, pads, net, a, bs, sz, first=None, near=None, cost=None):
    """(the power helper) One hop sized by sz amps: whole at its class (1.0-1.5 mm hops searched in the 1.6 mm class, then
    at 0.8 mm); else a narrow path (0.4, then 0.3 mm) kept narrow only for POWER_NECK mm at an end whose pad took no
    class-width track even at 0.8 mm, the middle searched again at the class; else the narrow path (widened after, like
    every hop).  Above 1.2 A on F/B only (IPC-2152: 1.5 mm of 15 um inner copper at 2 A is a 13 C rise; S3b's +5V In2 hop
    ran 80 C), unless F/B cannot take it even narrow.  Returns (how, width, item ids, neck ids).
    (power helper 2, 2026-11-26) first: a wider width searched before the class (POWER_TRUNK_W).
    (layout agent 7's power-hop helper, 2026-11-26) near: passed to every _hop_search (U1305_WEST)."""
    W = power_w(sz)
    layers = (0, 2) if sz > 1.2 + 1e-9 else ST.ALL
    if ST.L8 and layers == ST.ALL:
        # (Layout agent 10, 2026-11-27) on 8 layers a power hop keeps off the signal layers In2/In5 (0.5 oz, and the
        # signals' own): F, B and In4, the supplies' layer (la10_p11: +2V5_SMP's trunk took 7.7 mm of In2/In5 round a
        # reserved via site and ran 1.057 %); ST.ALL stays the last resort below
        layers = (0, 2, ST.IN4)
    vc = RR.VIA_COST * power_vias(sz)                 # a layer change costs its companions too
    tries = ([first] if first and first > W + 1e-9 else []) + [W] + ([0.8] if W > 0.8 + 1e-9 else [])
    fits = []
    # (the power helper) the class-width searches first with the pin halo (_halo), then without it
    for halo in ((True, False) if POWER_HALO > 0 else (False,)):
        saved = _halo(R, pads, net, a, bs) if halo else []
        try:
            for w in tries:
                st, path, ends = _hop_search(R, pads, net, a, bs, w, layers, cost or OUTER, vc, near=near)
                if st in ("joined", "missing"):
                    return st, w, [], []
                fits.append(ends)
                if path:
                    return ("whole" if halo else "whole, no halo"), w, _lay_ids(R, net, path, w), []
        finally:
            _unhalo(R, saved)
    fits = fits[-len(tries):]
    path = None
    for lay_set in ((layers,) if len(layers) == ST.NL else (layers, ST.ALL)):
        for wn in (0.4, PWR5_W, 0.25, RAIL_W):       # (0.25, 0.2: the FPGA's escape ends, 0.2 mm, in 0.4 mm lanes)
            st, path, _ = _hop_search(R, pads, net, a, bs, wn, lay_set, cost or OUTER, vc, near=near)
            if path:
                break
        if path:
            layers = lay_set
            break
    if not path:
        return "failed", W, [], []
    na, nb = not fits[-1][0], not fits[-1][1]
    ia = _neck_cut(R, path) if na else 0
    ib = len(path) - 1 - (_neck_cut(R, path[::-1]) if nb else 0)
    if not (na or nb) or ib - ia < 3:
        return "narrow", wn, _lay_ids(R, net, path, wn), []
    necks = []
    if ia > 0:
        necks += _lay_ids(R, net, path[:ia + 1], wn)
    if ib < len(path) - 1:
        necks += _lay_ids(R, net, path[ib:], wn)
    for w in tries:
        st, mid, _ = _hop_search(R, pads, net, a, bs, w, layers, cost or OUTER, vc, near=near)
        if mid:
            return "necked", w, necks + _lay_ids(R, net, mid, w), necks
        if st == "joined":
            return "necked", wn, necks, necks
    return "narrow", wn, necks + _lay_ids(R, net, path[ia:ib + 1], wn), necks


def core_1v2(R, pads, shunt=("R1324", "1"), tap=("R1325", "1"), cap=("C1086", "1"), n=3, w=1.0):
    """(the power helper of layout agent 3, 2026-11-26, S3b's fix 5) +1V2, the core's 1.0 A:
      - the shunt's load pad R1324.1 joined to the In3 arm (dig_pours) by `n` vias on 1.0 mm stubs (0.6 where 1.0 does not
        clear), toward the core.  The fan-outs gave it two 0.25 mm B.Cu stubs: 2.1 mV and an 11.3 C rise at 1.0 A;
      - the buck's feedback R1325.1 tapped on the arm by C1086.1 or nearer the core, by a via of its own there and a sense
        line on R1325's own layer only (no other +1V2 copper on its way).  It was left to the router, which took it to the
        shunt: S3b's 1.02 % from R1324.1, 0.69 % with the tap at C1086.
    Returns the log lines."""
    out = []
    net = "+1V2"
    if net not in R.by_net or shunt not in pads.xy:
        return ["+1V2 core: no %s.%s on the board" % shunt]
    polys = RT.plane_polys(net) or []
    sx, sy = pads.xy[shunt]
    poly = next((p for p in polys if RT.point_in_poly(sx, sy, p)), polys[0] if polys else None)
    if poly is None:
        return ["+1V2 core: no +1V2 pour"]
    core = pads.centre.get("U1001", (sx - 10.0, sy))
    L = pads.layer.get(shunt[0], 0)
    box = (sx - 6.0, sy - 6.0, sx + 6.0, sy + 6.0)
    copper = {L_: local_copper(R, L_, box) for L_ in range(RR.NL)}
    vr = RT.VIA[0] / 2
    toward = math.atan2(core[1] - sy, core[0] - sx)
    cands = []
    for r in (1.0, 1.25, 1.5, 1.8, 2.1, 2.5):
        for deg in range(0, 360, 15):
            t = math.radians(deg)
            c = (sx + r * math.cos(t), sy + r * math.sin(t))
            if RT.inside_margin(c[0], c[1], poly, RT.PLANE_MARGIN):
                off = abs((t - toward + math.pi) % (2 * math.pi) - math.pi)
                cands.append((r + 1.5 * off, c))
    cands.sort()
    placed = []
    for _, c in cands:
        if len(placed) >= n:
            break
        if any(math.hypot(c[0] - u, c[1] - v) < 0.75 for u, v in placed):
            continue
        if not _via_free(R, copper, net, *c, r=vr):
            continue
        for wt in (w, 0.6):
            if _clear_of(copper[L], net, (sx, sy), c, wt / 2 + RR.CLEAR) and _keep_free(R, L, (sx, sy), c):
                R.track(net, L, (sx, sy), c, wt)
                R.via(net, *c, size=RT.VIA)
                copper = {L_: local_copper(R, L_, box) for L_ in range(RR.NL)}
                placed.append(c)
                out.append("+1V2 core: %s.%s to the In3 arm, a via at (%.2f, %.2f) on a %.1f mm %s stub" % (
                    shunt[0], shunt[1], c[0] + BI.ORIGIN[0], c[1] + BI.ORIGIN[1], wt, RR.LAYERS[L]))
                break
    if len(placed) < n:
        out.append("+1V2 core: only %d of %d shunt vias to the arm" % (len(placed), n))
    # the feedback tap
    if tap not in pads.xy or cap not in pads.xy:
        return out + ["+1V2 core: no %s.%s or %s.%s" % (tap + cap)]
    tx, ty = pads.xy[tap]
    cx, cy = pads.xy[cap]
    lim = math.hypot(cx - core[0], cy - core[1]) + 0.05
    Lt = pads.layer.get(tap[0], 0)
    src = [i for i in R.by_net[net] if R.items[i].what == "%s.%s" % tap]
    box2 = (min(tx, cx) - 8.0, min(ty, cy) - 6.0, max(tx, cx) + 3.0, max(ty, cy) + 6.0)
    copper = {L_: local_copper(R, L_, box2) for L_ in range(RR.NL)}
    spots = []
    x = cx + 0.3
    while x > cx - 4.0:
        y = cy - 3.0
        while y < cy + 3.5:
            if (math.hypot(x - core[0], y - core[1]) <= lim and RT.inside_margin(x, y, poly, RT.PLANE_MARGIN)
                    and all(math.hypot(x - u, y - v) > 1.0 for u, v in placed)):
                spots.append((math.hypot(x - core[0], y - core[1]) + 0.3 * math.hypot(x - tx, y - ty), (x, y)))
            y += 0.3
        x -= 0.3
    spots.sort()
    tried, done = [], None
    for _, c in spots:
        if len(tried) >= 10:
            break
        if any(math.hypot(c[0] - u, c[1] - v) < 0.8 for u, v in tried):
            continue
        if not src or not _via_free(R, copper, net, *c, r=vr):
            continue
        tried.append(c)
        R.via(net, *c, size=RT.VIA)
        iv = len(R.items) - 1
        path = None
        for wt in (0.25, SIG_W):
            cls = R.cls_for(net, wt)
            R.lift(net)
            try:
                starts, goals = R.fit_cells(src, (Lt,), cls), R.fit_cells([iv], (Lt,), cls)
                if starts and goals:
                    pts = [R.g.pos(k) for _, k in list(starts) + list(goals)]
                    bb = R.g.box(min(p[0] for p in pts) - 4.0, min(p[1] for p in pts) - 4.0,
                                 max(p[0] for p in pts) + 4.0, max(p[1] for p in pts) + 4.0)
                    path = R.g.route(starts, goals, cls, layers=(Lt,), allow_via=False, max_pop=300000, bbox=bb,
                                     own=R.nid(net))
            finally:
                R.drop(net)
            if path:
                R.lay(net, path, wt)
                done = (c, wt)
                break
        if done:
            break
        R._kill(iv)
    if done:
        out.append("+1V2 core: the feedback %s.%s tapped on the arm at board (%.2f, %.2f), %.1f mm nearer the core than "
                   "%s.%s, a %.2f mm %s line" % (tap + (done[0][0] + BI.ORIGIN[0], done[0][1] + BI.ORIGIN[1],
                   lim - 0.05 - math.hypot(done[0][0] - core[0], done[0][1] - core[1])) + cap + (done[1], RR.LAYERS[Lt])))
    else:
        out.append("+1V2 core: the feedback tap NOT LAID (%d spots tried); %s.%s is left to the router" % ((len(tried),) + tap))
    return out


def escape_runs(R, pads, caps=(("+1V2_VCCA", 1.0),), cap=0.6):
    """(the power helper of layout agent 3, 2026-11-26, with S3b's fix 3) The FPGA's rail escapes (rail_escapes: 0.2 mm runs
    on In2/In3 along a ball-row midline to the east exit line) widened past the net's last ball, where only unconnected
    balls (no copper off F.Cu) stand: each such run is cut at its last ball and the part beyond widened to the widest of
    1.0/0.8/0.6/0.4 mm (VCCA up to 1.0, the others to `cap`: the +2V5_AUX runs border the +1V2 arm) that clears every
    other net's copper exactly (local_copper; the ball field's keep-out is the router's, not this planned copper's).
    The harness DC check of the power stage: VCCA 2.48 %, 25.6 mV of it in 14.3 mm of the 0.2 mm In2 run.  The largest
    current first.  Returns the log lines."""
    out = []
    if "U1001" not in pads.centre:
        return out
    full = {n.split("/")[-1]: n for n in R.by_net}
    nets = [(h[0], h[3]) for h in power_cases() if any(b[0] == "U1001" for b in h[2])]
    for short, amps in sorted(nets, key=lambda t: -t[1]):
        net = full.get(short)
        if net is None:
            continue
        balls = [pads.xy[k] for k in pads.of.get(net, []) if k[0] == "U1001" and k in pads.xy]
        if not balls:
            continue
        bx = max(b[0] for b in balls) + 0.05
        wmax = dict(caps).get(short, cap)
        for i in list(R.by_net.get(net, [])):
            it = R.items[i]
            if it.what != "track" or not it.seg or it.routed or it.seg[0] not in (1, 3):
                continue
            L, a, b, w = it.seg
            if abs(a[1] - b[1]) > 1e-6 or max(a[0], b[0]) < bx + 0.5:
                continue                              # the east-west midline runs only
            lo, hi = (a, b) if a[0] < b[0] else (b, a)
            box = (max(lo[0], bx) - 2.0, lo[1] - 3.0, hi[0] + 2.0, lo[1] + 3.0)
            copper = local_copper(R, L, box)
            # from the last ball east, the first point past which the run clears at 0.6 mm or more (the re-plan's bank 3
            # balls east of column 15 have vias: ALERT_N's U18 stands 0.4 mm off VCCA's run), else 0.4 mm
            cut = wn = None
            x = max(lo[0], bx)
            while x < hi[0] - 1.0 and wn is None:
                c = (x, lo[1])
                wn = next((v for v in (1.0, 0.8, 0.6) if w + 1e-6 < v <= wmax + 1e-9
                           and _clear_of(copper, net, c, hi, v / 2 + RR.CLEAR)), None)
                cut = c
                x += 0.2
            if wn is None:
                x = max(lo[0], bx)
                while x < hi[0] - 1.0 and wn is None:
                    cut = (x, lo[1])
                    wn = 0.4 if _clear_of(copper, net, cut, hi, 0.2 + RR.CLEAR) and 0.4 > w + 1e-6 else None
                    x += 0.2
            if wn is None:
                out.append("%s's %s escape run: no room to widen it past its last ball" % (short, RR.LAYERS[L]))
                continue
            R._kill(i)
            if cut[0] > lo[0] + 1e-6:
                R.track(net, L, lo, cut, w)
            R.track(net, L, cut, hi, wn)
            out.append("%s's %s escape run widened to %.1f mm past its last ball, board x %.1f-%.1f at y %.1f" % (
                short, RR.LAYERS[L], wn, cut[0] + BI.ORIGIN[0], hi[0] + BI.ORIGIN[0], cut[1] + BI.ORIGIN[1]))
    return out


# (power helper 2, 2026-11-26) the coordinator's S3b fixes on gate_pw8 (CLAUDE_CODE_CHAT "S3b job 1b"), approved:
# - POWER_TRUNK_W: a rail's hops searched first at, and widened toward, this width (fix 2: +2V5_SMP's 82 mm B.Cu trunk at
#   1.0 mm gave 1.02 %; 1.5 mm gives 0.75 %), with POWER_MIN_VIAS vias at each of its layer changes (power_stitch);
# - POWER_FAULT_NECK: the pin rule's reach (_widen) for hops above 1.9 A, the TPS2121 paths (fix 5: SIMULATION_PLAN 5's
#   40 C at the limiters' 5.8 and 4.0 A needs 2.0 and 1.0 mm; POWER_NECK's 1 mm round U1311's HMUX_PR1 pin held
#   ISNS_HEAT at 0.4 mm on a run that clears it by 0.2 mm at 1.0 mm);
# - SECOND_FEED: nets whose hop to the FPGA is also joined to the end of a second rail escape (_second_feed).  Empty:
#   pw2_1's In3 VCCA run and its feeds walled in the HTX and HRX run ends; VCCA's second run now rejoins its first inside
#   the ball field (rail_escapes), so no feed is needed;
# - POUR_SPINES: a track along an In2 pour's narrow bar, laid before the fan-outs' vias, which otherwise stand in the bar
#   (fix 4: gate_pw8's +2V5_CML pour filled as two islands, cut at board x 59.4-59.7 by two GND vias in its 1.2 mm bar
#   under the fanout, IN2_POURS; U201, L288/L291, R201 and U202 were left open).  (net, layer, a, b) in the grid's mm.
POWER_TRUNK_W = {"+2V5_SMP": 1.5}
POWER_MIN_VIAS = {"+2V5_SMP": 2}
POWER_FAULT_NECK = float(os.environ.get("DRONECHIRP_POWER_FAULT_NECK", "0.6"))
SECOND_FEED = set()
POWER_IN2_BAN = os.environ.get("DRONECHIRP_POWER_IN2_BAN", "1") == "1"   # (power helper 2: power_hops)
POUR_SPINES = [("+2V5_CML", ST.IN4 if ST.L8 else 1, (29.0, 66.4), (51.0, 66.4))]   # IN2_POURS' bar: x 30-50, y 65.8-67.0
#                                                                   (8 layers: on In4, where the pours are)
# (layout agent 7's power-hop helper, 2026-11-26: the coordinator's option (b) on power helper 2's pw2_3 finding)
# U1305_WEST: a second +5V hop to the LM61460's VIN pin 12 (west side), laid right after the trunk's hop to U1305, which
# lands on VIN pin 8 (east).  On pw2_3 (dc.py --landing) that hop's 0.8 and 1.0 mm F.Cu necks at pin 8, KiCad (85.95,
# 72.55) and (86.85, 73.45), ran 56 and 43 C at U1305's 4.35 A fault share against SIMULATION_PLAN 5's 40 C; they
# cannot widen (B3_FB's line at y 73.3 between VIN pins 8 and 7, C1329's GND pad 0.9 mm off), and B3_FB, the more
# sensitive net, keeps its line.  Fed from both sides, each neck carries about half (I^2: about 14 C).  The hop leaves
# only from the trunk's copper wholly beyond pin 12 on its side of the chip (more than 0.5 mm out, within
# U1305_WEST_REACH mm of it: _west_case's test), so it cannot start at pin 8's end and run through those necks again;
# it is sized by U1305's own load (2.18 A), since in the part both VIN pins are one node.
U1305_WEST = os.environ.get("DRONECHIRP_U1305_WEST", "1") == "1"
U1305_WEST_PIN = ("U1305", "12")
U1305_WEST_REACH = 8.0


def _west_case(cases, pads, pin=U1305_WEST_PIN, reach=U1305_WEST_REACH):
    """(layout agent 7's power-hop helper, 2026-11-26) U1305_WEST: after the +5V case that reaches `pin`'s chip, a case
    (net, a, [pin], amps, amps, near) for the second hop, `near` the start test (_hop_search).  cases: 6-tuples."""
    if pin not in pads.xy or pin[0] not in pads.centre:
        return cases
    px, py = pads.xy[pin]
    side = 1.0 if px > pads.centre[pin[0]][0] else -1.0

    def near(it):
        if not it.seg or it.what not in ("track", "via"):
            return False
        pts = [it.seg[1], it.seg[2]] if it.what == "track" else [(it.seg[1], it.seg[2])]
        return all((p[0] - px) * side > 0.5 and math.hypot(p[0] - px, p[1] - py) < reach for p in pts)
    out = []
    for c in cases:
        out.append(c)
        if c[0] == "+5V" and pin in c[2] and c[5] is None:
            out.append((c[0], c[1], [pin], c[3], c[3], near))
    return out


# (layout agent 7's power-hop helper, 2026-11-26) U1305_WEST_VIAS: pads the second hop closes in on F.Cu, each given a
# via of its own (and a 0.3 mm stub) just before it, on the side away from the chip, so the hop goes round it.  The hop
# runs on F.Cu west of C1332 into C1328.1 and C1330.1 (the only F.Cu way in: the CBOOT chain C1332.1-R1320.2-pin 14
# and the trunk close the south), which shuts B3_SW's boot leg at C1332.2 in with it: the first pwr7 try left B3_SW
# "walled in (61 steps) from C1332.2" in the power stage (12 of 13 nets joined, against 13 of 13 on sw3).  From this via
# the power stage takes the boot leg to the switch node on another layer.
U1305_WEST_VIAS = [("C1332", "2")]


def _west_vias(R, pads, chip="U1305", w=0.3):
    """Lay U1305_WEST_VIAS' vias (see there); returns the log lines."""
    out = []
    if chip not in pads.centre:
        return out
    cx, cy = pads.centre[chip]
    vr = RT.VIA[0] / 2
    for pad in U1305_WEST_VIAS:
        net = pads.net.get(pad)
        if pad not in pads.xy or not net or net not in R.by_net:
            out.append("%s.%s: not on the board" % pad)
            continue
        g = next((g for g in R.groups(net) if any(R.items[i].what == "%s.%s" % pad for i in g)), [])
        if any(R.items[i].what == "via" for i in g):
            out.append("%s.%s: has a via already" % pad)
            continue
        sx, sy = pads.xy[pad]
        L = pads.layer.get(pad[0], 0)
        box = (sx - 3.0, sy - 3.0, sx + 3.0, sy + 3.0)
        copper = {L_: local_copper(R, L_, box) for L_ in range(RR.NL)}
        clear = max(RR.CLEAR, R.net_clear.get(net, 0.0))
        away = math.atan2(sy - cy, sx - cx)
        cands = []
        for r in (0.75, 0.9, 1.05, 1.2):
            for deg in range(0, 360, 15):
                t = math.radians(deg)
                off = abs((t - away + math.pi) % (2 * math.pi) - math.pi)
                cands.append((r + 1.5 * off, (sx + r * math.cos(t), sy + r * math.sin(t))))
        done = None
        for _, c in sorted(cands):
            if (_via_free(R, copper, net, *c, r=vr) and _clear_of(copper[L], net, (sx, sy), c, w / 2 + clear)
                    and _keep_free(R, L, (sx, sy), c)):
                R.track(net, L, (sx, sy), c, w)
                R.via(net, *c, size=RT.VIA)
                done = c
                break
        out.append(("%s.%s (%s): a via at KiCad (%.2f, %.2f) on a %.1f mm %s stub, before the second hop" % (
            pad[0], pad[1], net.split("/")[-1], done[0] + BI.ORIGIN[0], done[1] + BI.ORIGIN[1], w, RR.LAYERS[L]))
                   if done else "%s.%s: NO VIA SPOT" % pad)
    return out


def _feed_route(R, net, ends, w, layers=ST.ALL, max_pop=600000):
    """(power helper 2, 2026-11-26) One search for `net` at width w between the cells ends(cls) gives ((starts, goals)),
    the net lifted (its own copper passable), whether or not the two are one piece already.  Returns the path or None."""
    cls = R.cls_for(net, w)
    edge = _edge_keep(R, w)
    R.lift(net)
    try:
        starts, goals = ends(cls)
        if not starts or not goals:
            return None
        guard = R.own_via_guard(net)
        try:
            return R.g.route(starts, goals, cls, layers=layers, allow_via=len(layers) > 1, max_pop=max_pop, bbox=None,
                             via_cost=RR.VIA_COST, layer_cost=OUTER, own=R.nid(net), via_cls=R.via_kind.get(net, "via"))
        finally:
            R.restore_novia(guard)
    finally:
        R.drop(net)
        _unhalo(R, edge)


def _second_feed(R, net, hop_ids, widths=(0.6, 0.4, 0.3)):
    """(power helper 2, 2026-11-26, S3b fix 1) VCCA's hop joins one of its two rail escapes (In2 on the T-U midline, In3
    on the U-V midline, rail_escapes); join the other's east end to the hop as well, so both carry the current from the
    hop to the balls.  Returns (log line, new item ids)."""
    ends = {}
    for i in R.by_net.get(net, []):
        it = R.items[i]
        if it.what == "track" and it.seg and not it.routed and it.seg[0] in (1, 3) and abs(it.seg[1][1] - it.seg[2][1]) < 1e-6:
            e = max(it.seg[1], it.seg[2])
            if it.seg[0] not in ends or e[0] > ends[it.seg[0]][1][0]:
                ends[it.seg[0]] = (i, e)
    if len(ends) < 2:
        return "second feed: %d rail escape run(s) only" % len(ends), []
    hop = [i for i in hop_ids if R.items[i].what != "dead"]
    pts = []
    for i in hop:
        s = R.items[i].seg
        if s and R.items[i].what == "track":
            pts += [s[1], s[2]]
        elif s and R.items[i].what == "via":
            pts.append((s[1], s[2]))
    near = {L: min([math.hypot(p[0] - e[0], p[1] - e[1]) for p in pts] or [99.0]) for L, (i, e) in ends.items()}
    L = max(near, key=lambda k: (near[k], k))         # the run the hop did not join (In3 on a tie)
    dst = [ends[L][0]]
    for w in widths:
        path = _feed_route(R, net, lambda cls: (R.fit_cells(hop, None, cls), R.fit_cells(dst, None, cls)), w)
        if path:
            ids = _lay_ids(R, net, path, w)
            ln = sum(math.hypot(R.items[i].seg[2][0] - R.items[i].seg[1][0], R.items[i].seg[2][1] - R.items[i].seg[1][1])
                     for i in ids if R.items[i].what == "track" and R.items[i].seg)
            nv = sum(1 for i in ids if R.items[i].what == "via")
            e = ends[L][1]
            return ("second feed to its %s escape's end (%.2f, %.2f): %.1f mm at %.1f mm, %d vias" % (
                RR.LAYERS[L], e[0] + BI.ORIGIN[0], e[1] + BI.ORIGIN[1], ln, w, nv)), ids
    return "second feed to its %s escape: NOT LAID" % RR.LAYERS[L], []


def pour_spines(R, widths=(0.8, 0.6, 0.4)):
    """(power helper 2, 2026-11-26, S3b fix 4) POUR_SPINES: each a track of its net on its layer from a to b (inside the
    pour at both ends), searched on that layer alone at the first of `widths` that passes.  Returns the log lines."""
    out = []
    full = {n.split("/")[-1]: n for n in R.by_net}
    for short, L, a, b in POUR_SPINES:
        net = full.get(short)
        if net is None:
            continue

        def ends(cls, L=L, a=a, b=b):
            return tuple({(L, k) for k in RR.fit(R.g, L, R.g.shape_cells(("seg", p[0], p[1], p[0], p[1], 0.0), 0.35),
                                                 ("seg", p[0], p[1], p[0], p[1], 0.35), cls)} for p in (a, b))
        for w in widths:
            path = _feed_route(R, net, ends, w, layers=(L,))
            if path:
                ids = _lay_ids(R, net, path, w)
                out.append("%s's %s spine laid at %.1f mm, board (%.1f, %.1f) to (%.1f, %.1f), %d segments" % (
                    short, RR.LAYERS[L], w, a[0] + BI.ORIGIN[0], a[1] + BI.ORIGIN[1], b[0] + BI.ORIGIN[0],
                    b[1] + BI.ORIGIN[1], sum(1 for i in ids if R.items[i].what == "track")))
                break
        else:
            out.append("%s's %s spine: NOT LAID" % (short, RR.LAYERS[L]))
    return out


# (Layout agent 8, hops helper, 2026-11-27) HOP_PLAN (DRONECHIRP_HOP_PLAN, default 1): the clock column's precision-rail
# hops (+3V3_PLL R494.2 -> U102; +3V3_RF R495.2 -> U104, U101, U1404, U1405, U203, U303; +3V3_DLY R179.1 -> U105) laid
# along the paths the baseline router took on pl_tap12 + rp9 (gen/hop_plan.json, from build/la8/hops' base dump), not
# searched.  Every local fix tried in the clock column (CPout's join, SQ_N's vias, U104 OUT0's escape, R712/R710's move)
# sent one of these searched hops another way, and the new way split a neighbour (SPI_SCK/MOSI, VAC_REF0's via, SQ2_P/N,
# U104-OUT2_N).  Each hop's copper is checked exactly before it is laid (each track w/2 + CLEAR from other nets' copper,
# no keep-out or other net's pour on its centre line; each via _via_free); a hop that does not clear is searched as
# before and logged "POWER HOP PLAN REFUSED".  Keyed on the placement: the file's "requires" pads must stand in their
# boxes (pl_tap12's R712 on B, and each hop's own end pads), so older placements search as before.
# The precision rails' feeds (S3, SIMULATION_PLAN 5: 1 mm or more from regulator to zone): a planned hop's tracks are
# widened toward HOP_FEED_W (1.0 mm) where _widen finds room, except those in the column itself (HOP_KEEP_BOX, the zone's
# clock column, where they stay as laid: the room beside them is the column's local nets').
# DRONECHIRP_HOP_DUMP=<file>: every power hop's copper as laid (before widening), for making the plan.
# (Layout agent 10, 2026-11-27) gen/hop_plan.json is the 6-layer board's F/In2/B/In3 copper; on 8 layers the plan is
# gen/hop_plan8.json (HOP_PLAN_FILE below): the precision hops as searched on In4 on pl_tap19 (la10_p11's dump,
# build/la10/make_hop_plan8.py), keyed on their end pads
HOP_PLAN = os.environ.get("DRONECHIRP_HOP_PLAN", "1") == "1"
HOP_PLAN_FILE = os.environ.get("DRONECHIRP_HOP_PLAN_FILE",
                               os.path.join(os.path.dirname(os.path.abspath(__file__)), "hop_plan.json"))
HOP_DUMP = os.environ.get("DRONECHIRP_HOP_DUMP")
HOP_FEED_W = float(os.environ.get("DRONECHIRP_HOP_FEED_W", "1.0"))
HOP_KEEP_BOX = (26.0, 58.0, 56.0, 135.0)          # (pod frame) the zone's clock column, U101-U105
# (Layout agent 10, 2026-11-27, P31) On 8 layers the precision rails' hops go on In4, the supplies' layer: searched (or
# laid from gen/hop_plan8.json, the dump of those searches on pl_tap18, HOP_PLAN) at PREC_W first and then the class,
# with In4 the cheap layer (PREC_COST: the outer layers at the pins, the signal layers dear), and widened toward
# HOP_FEED_W everywhere on In4, the clock column included (the column's local nets are on the signal layers; HOP_KEEP_BOX
# holds only those).  Layout agent 9's trial searched them at 0.6 mm with In4 at 0.8: +3V3_PLL 1.007 %, +3V3_RF 1.072 %.
PREC_RAILS = ("+3V3_PLL", "+3V3_RF", "+3V3_DLY")
PREC_W = float(os.environ.get("DRONECHIRP_PREC_W", "0")) or None   # (0: the class's width first, then widened outside
#                                                                   the column; 1.2 in la10_p1-p3 took the column's via spots)
PREC_COST = {0: 2.0, 1: 5.0, 2: 2.0, 3: 5.0, 4: 0.6}
# the feeds' widening target on In4 by rail (HOP_FEED_W elsewhere): +3V3_DLY runs some 116 mm from R179 to U105 (la10_p0,
# 0.6 mm searched: 1.62 %); DRONECHIRP_PREC_FEED="net=w,..." overrides
PREC_FEED = {"+3V3_DLY": 1.5, "+3V3_PLL": 1.2, "+3V3_RF": 1.2}
# (Layout agent 10) PREC_POUR: in the clock column (HOP_KEEP_BOX), where a precision hop's In4 copper stays as laid so
# the column keeps its via spots, a pour of the rail's net PREC_FEED wide along each In4 segment (a zone, block_vias
# off: other nets' vias stand in it and its fill backs off them), skipped where it would overlap another net's pour on
# In4.  la10_p5: +3V3_DLY's 70.6 mm in the column at 0.6 mm gave 1.088 %.  PREC_RESERVE: planned via sites the
# precision hops keep off (la10_p1-p5: SQ_N's CLU_GND via at (34.25, 83.00) refused once the hops were on In4).
PREC_POUR = os.environ.get("DRONECHIRP_PREC_POUR", "1") == "1"
PREC_POUR_GND = 0.75               # mm: a feed pour's edge from a ground via's centre, at least (its pad, the fill's 0.2)
PREC_POUR_PIECE = 2.0              # mm: the feed pours' length, at most (one skipped near a ground via costs little)
# (the clusters helper, 2026-11-27) U104.16's OUT3_N fan-out exit: a +3V3_RF hop via at (49.30, 63.50) walled it (la10_c4)
PREC_SITES = [(("U104", "16", (49.20, 64.29, 49.30, 64.39)), 49.30, 63.50, 0.45)]
PREC_FEED.update({k: float(v) for k, v in (kv.split("=") for kv in os.environ.get("DRONECHIRP_PREC_FEED", "").split(",") if kv)})
if ST.L8:
    HOP_PLAN_FILE = os.environ.get("DRONECHIRP_HOP_PLAN_FILE",
                                   os.path.join(os.path.dirname(os.path.abspath(__file__)), "hop_plan8.json"))


# (hops helper) HOPS_SQN's edit of the plan: +3V3_RF's hop to U101 runs down B between R533.1 (a heater part's bottom
# pad, x 40.65) and SQ2_P's fan-out via; 0.15 mm further east (x 41.75; 0.225 mm from that via) it leaves SQ_N's via
# 1.0 mm above U101.10 0.20 mm.  [(old track (L, ax, ay, bx, by, w), new track), ...] by hop
HOP_PLAN_EDITS = {"+3V3_RF R495.2 -> U101": [
    ((2, 43.0, 79.4, 41.6, 80.8, 0.6), (2, 43.0, 79.4, 41.75, 80.65, 0.6)),
    ((2, 41.6, 80.8, 41.6, 84.1, 0.6), (2, 41.75, 80.65, 41.75, 83.95, 0.6)),
    ((2, 41.6, 84.1, 41.2, 84.5, 0.6), (2, 41.75, 83.95, 41.2, 84.5, 0.6)),
]}


def _hop_plan_load(pads):
    """The plan's hops {what: entry} if its placement key holds, else {} (and why, once)."""
    if not HOP_PLAN or not os.path.exists(HOP_PLAN_FILE):
        return {}
    d = json.load(open(HOP_PLAN_FILE))
    for ref, num, (x0, y0, x1, y1) in d.get("requires", []):
        xy = pads.xy.get((ref, num))
        if xy is None or not (x0 <= xy[0] <= x1 and y0 <= xy[1] <= y1):
            print("   POWER HOP PLAN not used: %s.%s not where %s stands it" % (ref, num, d.get("placement", "?")),
                  flush=True)
            return {}
    out = {}
    edits = dict(HOP_PLAN_EDITS) if os.environ.get("DRONECHIRP_HOPS_SQN", "1") == "1" else {}
    for what, e in d.get("hops", {}).items():
        if what in edits:
            e = dict(e)
            its = [list(t) for t in e["items"]]
            for old_, new_ in edits[what]:
                k = [i for i, t in enumerate(its) if t[0] == "track" and all(abs(u - v) < 1e-6 for u, v in zip(t[1:], old_))]
                if len(k) != 1:
                    print("   POWER HOP PLAN %s: edit %s not found; the plan as dumped" % (what, old_), flush=True)
                    break
                its[k[0]] = ["track"] + list(new_)
            else:
                e["items"] = its
        bad = [(r, n_) for r, n_, (x0, y0, x1, y1) in e.get("requires", [])
               if (r, n_) not in pads.xy or not (x0 <= pads.xy[(r, n_)][0] <= x1 and y0 <= pads.xy[(r, n_)][1] <= y1)]
        if bad:
            print("   POWER HOP PLAN %s not used: %s moved" % (what, " ".join("%s.%s" % b for b in bad)), flush=True)
            continue
        out[what] = e
    return out


def _plan_blockers(R, cop, net, L, a, b, hw, pads_of):
    """Other nets' copper on grid layer L within hw + CLEAR of the segment a-b (a == b: a disc), exactly: local_copper's
    pads are their bounding boxes, so a pad the box test flags is tested again with pcbnew's own shape (a round
    through-hole jack pad's box corner is 0.3 mm nearer than its copper).  Returns the blockers' names."""
    need = hw + RR.CLEAR - 0.01
    out = []
    for n, kind, sh, bb, what in cop:
        if n == net:
            continue
        w_ = []
        if _clear_of([(n, kind, sh, bb, what)], net, a, b, need, w_):
            continue
        pad = pads_of.get(what) if kind == "rect" else None
        if pad is not None:
            lid = RT.LAYERS[L]
            ps = pad.GetEffectiveShape(lid)
            ps = ps.get() if hasattr(ps, "get") else ps
            rs = pcbnew.SHAPE_SEGMENT(R.P(*a), R.P(*b), pcbnew.FromMM(2 * hw))
            if not rs.Collide(ps, HL.clear_to(pad, lid, pcbnew.FromMM(RR.CLEAR - 0.01))):
                continue
        out.append("%s %s" % (what, n.split("/")[-1]))
    return out


def _hop_plan_lay(R, net, e):
    """Lay a planned hop's copper (tracks, vias in their dumped order, as R.lay laid them) if every piece of it clears
    exactly; returns (how, width, ids, neck ids) as _power_hop does, or None (and why) when it does not clear."""
    its = e["items"]
    pts = [(t[2], t[3]) for t in its if t[0] == "track"] + [(t[4], t[5]) for t in its if t[0] == "track"] + \
        [(t[1], t[2]) for t in its if t[0] == "via"]
    if not pts:
        return None, "no copper"
    box = (min(p[0] for p in pts) - 1.5, min(p[1] for p in pts) - 1.5, max(p[0] for p in pts) + 1.5,
           max(p[1] for p in pts) + 1.5)
    cop = {L: local_copper(R, L, box) for L in range(RR.NL)}
    pads_of = {"%s.%s" % (fp.GetReference(), p_.GetNumber()): p_ for fp in R.board.GetFootprints() for p_ in fp.Pads()}
    me = R.nid(net)
    why = []
    for t in its:
        if t[0] == "track":
            _, L, ax, ay, bx, by, w = t
            a, b = (ax, ay), (bx, by)
            bl = _plan_blockers(R, cop[L], net, L, a, b, w / 2, pads_of)
            if bl:
                why.append("%s track (%.2f, %.2f)-(%.2f, %.2f): %s" % (RR.LAYERS[L], ax + BI.ORIGIN[0], ay + BI.ORIGIN[1],
                           bx + BI.ORIGIN[0], by + BI.ORIGIN[1], ", ".join(sorted(set(bl)))[:120]))
                continue
            zl = R.g.zone[L]
            if not _keep_free(R, L, a, b) or any(zl[k] and zl[k] != me
                                                 for k in R.g.shape_cells(("seg", ax, ay, bx, by, 0.0), 0.0)):
                why.append("%s track (%.2f, %.2f)-(%.2f, %.2f): a keep-out or another net's pour" % (
                    RR.LAYERS[L], ax + BI.ORIGIN[0], ay + BI.ORIGIN[1], bx + BI.ORIGIN[0], by + BI.ORIGIN[1]))
        else:
            _, x, y, size, drill = t
            bl = [b_ for L in range(RR.NL) for b_ in _plan_blockers(R, cop[L], net, L, (x, y), (x, y), size / 2, pads_of)]
            if R.g.novia[R.g.k(x, y)]:
                bl.append("no-via cell")
            if not in2_via_ok(R, net, x, y, size / 2):
                bl.append("In2 via ban")
            if HOLE_EXACT and not HL.hole_free(cop[0], net, x, y, size / 2):
                bl.append("hole to hole")
            if bl:
                why.append("via (%.2f, %.2f): %s" % (x + BI.ORIGIN[0], y + BI.ORIGIN[1], ", ".join(sorted(set(bl)))[:120]))
    if why:
        return None, "; ".join(why[:4]) + (" (+%d more)" % (len(why) - 4) if len(why) > 4 else "")
    n0 = len(R.items)
    for t in its:
        if t[0] == "track":
            _, L, ax, ay, bx, by, w = t
            R.track(net, L, (ax, ay), (bx, by), w)
        else:
            _, x, y, size, drill = t
            R.via(net, x, y, size=(size, drill))
        R.items[-1].routed = True
    ids = list(range(n0, len(R.items)))
    return (e["how"], e["w"], ids, [ids[k] for k in e.get("necks", [])]), None


def _hop_dump(R, what, net, how, w, ids, necks, store):
    its = []
    for i in ids:
        it = R.items[i]
        if it.what == "track" and it.seg:
            L, a, b, ww = it.seg
            its.append(["track", L, a[0], a[1], b[0], b[1], ww])
        elif it.what == "via" and it.seg:
            its.append(["via", it.seg[1], it.seg[2], round(2 * it.shape[3], 4), it.seg[3]])
    store[what] = {"net": net.split("/")[-1], "how": how, "w": w, "items": its,
                   "necks": [k for k, i in enumerate(ids) if i in set(necks)]}
    with open(HOP_DUMP, "w") as f:
        json.dump(store, f, indent=0)


def _prec_reserve(R, pads):
    """Keep the precision hops' searches off the planned via sites laid after them (CLU_GND's, where their placement
    stands): the cells within a via's pad + clearance + a 0.6 mm track's half width on every layer; returns them."""
    g = R.g
    held = []
    sites = []
    for x, y, size, req in CLU_GND:
        if any((r, p_) not in pads.xy or not (b[0] <= pads.xy[(r, p_)][0] <= b[2] and b[1] <= pads.xy[(r, p_)][1] <= b[3])
               for r, p_, b in req):
            continue
        sites.append((x, y, size[0]))
    # and the vias at the ends of the late planned escapes (DENSE_LATE_ESC: the walled pins' and the clusters' escapes
    # with a via, gen/clu8.py's included), laid after the power stages: their pin + last corner, where the placement holds
    # (la10_c1: a +3V3_RF In4 hop took DLY_IN's planned via column)
    for e in DENSE_LATE_ESC:
        if not e[5] or (e[1], e[2]) not in pads.xy:
            continue
        x, y = pads.xy[(e[1], e[2])]
        dx, dy = e[3][-1] if e[3] else (0.0, 0.0)
        q = (x + dx, y + dy)
        if len(e) > 6 and e[6] and not (e[6][0] <= q[0] <= e[6][2] and e[6][1] <= q[1] <= e[6][3]):
            continue
        if len(e) > 7 and any((k[0], k[1]) not in pads.xy or not (k[2][0] <= pads.xy[(k[0], k[1])][0] <= k[2][2] and
                                                               k[2][1] <= pads.xy[(k[0], k[1])][1] <= k[2][3]) for k in e[7]):
            continue
        sites.append((q[0], q[1], e[5][0]))
    # and PREC_SITES: via spots a planned escape (or the router's fan-out) needs that no entry above names, keyed on a
    # pad that must stand where it stands (the clusters helper's findings on pl_tap19)
    for (rf, pn, bx), x, y, d in PREC_SITES:
        if (rf, pn) in pads.xy and bx[0] <= pads.xy[(rf, pn)][0] <= bx[2] and bx[1] <= pads.xy[(rf, pn)][1] <= bx[3]:
            sites.append((x, y, d))
    for x, y, d in sites:
        for k in g._disc(x, y, d / 2 + RR.CLEAR + 0.3):
            for L in range(RR.NL):
                if not g.keep[L][k]:
                    g.keep[L][k] = 1
                    held.append((L, k))
    # and the planned runs between them (CLU_LINES, gen/clu8.py's included: the clusters helper's 0.12 mm In5 runs) on
    # their own layer, no via of the hops on them either
    for net_s, L, pts, widths, req in CLU_LINES:
        if any((r, p_) not in pads.xy or not (b[0] <= pads.xy[(r, p_)][0] <= b[2] and b[1] <= pads.xy[(r, p_)][1] <= b[3])
               for r, p_, b in req):
            continue
        for a, b in zip(pts, pts[1:]):
            for k in g.shape_cells(("seg", a[0], a[1], b[0], b[1], 0.0), max(widths) / 2 + RR.CLEAR + 0.3):
                if not g.keep[L][k]:
                    g.keep[L][k] = 1
                    held.append((L, k))
                if not g.novia[k]:
                    g.novia[k] = 1
                    held.append((-1, k))
    return held


def _prec_release(R, held):
    for L, k in held:
        if L < 0:
            R.g.novia[k] = 0
        else:
            R.g.keep[L][k] = 0


def prec_pours(R, net, ids, fw):
    """PREC_POUR's zones along a precision hop's In4 segments inside the clock column; returns (laid, skipped)."""
    if not (ST.L8 and PREC_POUR):
        return 0, 0
    others = [(n_, p_) for n_, polys in RT.PLANES.items() if n_ not in ("GND", net) for p_ in polys]
    # (la10_p8: two feed pours of different rails at one priority overlapped, KiCad's zones_intersect x16, and a GND via
    # beside one lost its In4 fill, SQ_N's CLU_GND: launch_check --return-vias) each rail its own priority, and no feed
    # pour within PREC_POUR_GND of a ground via standing or planned (CLU_GND)
    pri = {"+3V3_PLL": 5, "+3V3_RF": 4, "+3V3_DLY": 3}.get(net.split("/")[-1], 3)
    gv = [R.items[i_].seg[1:3] for i_ in R.by_net.get("GND", []) if R.items[i_].what == "via" and R.items[i_].seg]
    gv += [(x, y) for x, y, _s, _r in CLU_GND]
    laid = skipped = 0
    lid = _PL("In4.Cu")
    for i in ids:
        it = R.items[i]
        if it.what != "track" or not it.seg or it.seg[0] != ST.IN4 or not _hop_inside(R, i):
            continue
        _, a0, b0, w = it.seg
        L0 = math.hypot(b0[0] - a0[0], b0[1] - a0[1])
        if L0 < 1e-6:
            continue
        # (la10_p10: whole segments skipped near a ground via left +3V3_DLY at 0.919 %) in pieces of PREC_POUR_PIECE mm or
        # less, each skipped on its own
        n_ = max(1, int(math.ceil(L0 / PREC_POUR_PIECE)))
        for s_ in range(n_):
            a = (a0[0] + (b0[0] - a0[0]) * s_ / n_, a0[1] + (b0[1] - a0[1]) * s_ / n_)
            b = (a0[0] + (b0[0] - a0[0]) * (s_ + 1) / n_, a0[1] + (b0[1] - a0[1]) * (s_ + 1) / n_)
            L = L0 / n_
            ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
            h = fw / 2
            pts = [(a[0] - ux * h - uy * h, a[1] - uy * h + ux * h), (b[0] + ux * h - uy * h, b[1] + uy * h + ux * h),
                   (b[0] + ux * h + uy * h, b[1] + uy * h - ux * h), (a[0] - ux * h + uy * h, a[1] - uy * h - ux * h)]
            probe = pts + [((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), a, b]
            if any(RT.pt_seg((x, y), a, b) < h * 1.42 + PREC_POUR_GND for x, y in gv):
                skipped += 1
                continue
            if any(RT.point_in_poly(x, y, p_) for n_o, p_ in others for x, y in probe) or \
                    any(RT.point_in_poly(x, y, pts) for n_o, p_ in others for x, y in p_):
                skipped += 1
                continue
            # (la10_p10: KiCad's DRC wants distinct priorities on any two intersecting zones, of one net too: each feed
            # pour its own, from 10 up, above every supply pour)
            pz = R.__dict__.get("_feed_pri", 10)
            R._feed_pri = pz + 1
            R.zone(net, lid, pts, priority=pz, clearance=0.2, min_width=0.25, connect="solid",
                   name="%s In4 feed %d.%d" % (net.split("/")[-1], i, s_), item=True, block_vias=False)
            laid += 1
    return laid, skipped


def _hop_inside(R, i, box=HOP_KEEP_BOX, m=0.5):
    it = R.items[i]
    if it.what != "track" or not it.seg:
        return False
    return any(box[0] - m <= p[0] <= box[2] + m and box[1] - m <= p[1] <= box[3] + m for p in (it.seg[1], it.seg[2]))


def power_hops(R, pads):
    """The power class's hops (power_cases), widest current first, each at its width, falling back one class at a time
    (never under 0.6 mm: below that the router's own pass joins it as before).  Returns (laid, [left]).
    (the power helper of layout agent 3, 2026-11-26: the trunks first (by sizing current, then the load's own), each by
    _power_hop and widened by _widen toward power_w_full past its necks, its vias recorded at its current in
    R._power_via_amps for power_stitch; the FPGA's net-named sinks resolved to their balls; +1V2's core_1v2 first.  A
    line is logged for every hop not wholly at its class width, with how much of it is under.)"""
    laid, left = 0, []
    full = {n.split("/")[-1]: n for n in R.by_net}
    fine = set(fine_chips(pads))
    # (the pin rule: the other signal nets' fine pins only, as the halo's: a regulator's own power and ground pins round
    # ISNS_5V/ISNS_HEAT kept their 2-3 A hops at 0.4 mm whole)
    # (power helper 2, 2026-11-26) each pin with its part's layer (_widen holds narrow only the tracks on that layer)
    mons = _monitors(R)                     # (walled-nets helper: and the monitors' sense pins, as the halo's, MON_HALO)
    pins = [((xy[0], xy[1], pads.layer.get(k[0], 0)), pads.net.get(k, "")) for k, xy in pads.xy.items()
            if k[0] in fine and (_signal_net(pads.net.get(k, ""))
                                 or (k[0] in mons and MON_PIN_RE.search(pads.net.get(k, ""))))]
    vamps = R.__dict__.setdefault("_power_via_amps", {})
    # (power helper 2, 2026-11-26) the In2 50 ohm lines laid so far (the GNSS chains') get their via ban before the hops:
    # the hops' own vias come from their searches, which in2_via_bans' later call (plan_and_route) did not cover.  On pw2_2
    # a +3V3_DLY hop via at board (59.80, 159.70) cut In3's ground under G0_D (launch_check --in2).  in2_via_bans is
    # idempotent (IN2_BAN_V5 keeps the banned lines), so its later call is unchanged.
    if POWER_IN2_BAN:
        in2_via_bans(R)
    left += core_1v2(R, pads)
    left += escape_runs(R, pads)
    planned_ = RP.rails(pads) if RP.ON else set()
    if not ("+2V5_CML" in planned_):               # (the long-nets helper: the table's CML polygons have no bar to spine)
        left += pour_spines(R)
    if RP.ON:
        # (Layout agent 11's long-nets helper) the table's spines, under the late planned escapes' reservations as every
        # hop on 8 layers; the hops of a rail the table names are then searched (from its polygons), not laid from
        # gen/hop_plan8.json, whose trunks cross the new polygons
        held_ = _prec_reserve(R, pads) if ST.L8 else []
        if os.environ.get("DRONECHIRP_PARK_SPINES"):
            # (ECP5 layout agent 12, rails helper; a trial hook) parked just before the table's spines and jumpers: an
            # EXEC request runs a script on this state in a fork (_park), to try spine and jumper variants in seconds
            _park(R, {}, [], {net: net_kind(pads, net) for net in R.by_net if not net.startswith("<")},
                  os.environ["DRONECHIRP_PARK_SPINES"], -1)
        try:
            left += RP.spines(R, pads, log=lambda m: print(m, flush=True))
        finally:
            _prec_release(R, held_)
    hop_plan = _hop_plan_load(pads)                  # (Layout agent 8, hops helper: HOP_PLAN)
    hop_plan = {k_: v_ for k_, v_ in hop_plan.items() if k_.split(" ")[0] not in planned_}
    dumped = {}
    t0 = time.time()
    # the largest sizing current first (to 1 mA: a rail's sums tie), the regulator-to-shunt hop before its rail's, then
    # the largest load
    cases = [h + (None,) for h in sorted(power_cases(), key=lambda h: (-round(h[4], 3), not h[0].startswith("ISNS"), -h[3]))]
    if U1305_WEST:                                    # (layout agent 7's power-hop helper: the second hop to U1305.12)
        cases = _west_case(cases, pads)
    for net, a, bs, amps, sz, near in cases:
        n = full.get(net)
        if n is None:
            left.append("%s: no such net" % net)
            continue
        to = []
        for ref, num in bs:
            if num is not None and num.startswith("@"):
                to += [k for k in pads.of.get(full.get(num[1:], ""), []) if k[0] == ref]
            else:
                to.append((ref, num))
        W, Wf = power_w(sz), power_w_full(sz)
        tw = POWER_TRUNK_W.get(net)                   # (power helper 2, 2026-11-26: S3b fix 2, +2V5_SMP's trunk 1.5 mm)
        Wf = max(Wf, tw or 0.0)
        what = "%s %s.%s -> %s" % (net, a[0], a[1], bs[0][0] + ("." + bs[0][1] if bs[0][1] and len(bs) == 1 else ""))
        if near is not None:
            what += " (second hop, from the trunk's copper on its side: U1305_WEST)"
        if not to:
            left.append("%s: no pads" % what)
            continue
        th = time.time()
        if near is not None:
            left += ["%s: %s" % (what, l) for l in _west_vias(R, pads)]
        planned = False
        if what in hop_plan:                      # (Layout agent 8, hops helper: HOP_PLAN)
            got, why_ = _hop_plan_lay(R, n, hop_plan[what])
            if got is None:
                left.append("%s: PLAN REFUSED (%s); searched" % (what, why_))
            else:
                how, w, ids, necks = got
                planned = True
        prec8 = ST.L8 and net in PREC_RAILS               # (Layout agent 10: the precision rails on In4)
        if not planned:
            held = _prec_reserve(R, pads) if ST.L8 else []   # (every hop on 8 layers: la10_c4's +2V5_SMP hop took
            #                                                    U104-IN1_P's planned escape via)
            try:
                how, w, ids, necks = _power_hop(R, pads, n, a, to, sz, first=(PREC_W if prec8 else tw), near=near,
                                                cost=(PREC_COST if prec8 else None))
                if prec8 and how == "failed":     # (la10_p1: +3V3_PLL found no path at PREC_COST; OUTER's In4 0.8)
                    how, w, ids, necks = _power_hop(R, pads, n, a, to, sz, first=PREC_W, near=near)
            finally:
                _prec_release(R, held)
        if HOP_DUMP and how not in ("missing", "failed", "joined"):
            _hop_dump(R, what, n, how, w, ids, necks, dumped)
        if how == "missing":
            left.append("%s: %s" % (what, "no trunk copper on that side" if near is not None else "a pad not on the board"))
            continue
        if how == "failed":
            left.append("%s NOT LAID (%.1f mm for %.2f A)" % (what, W, sz))
            continue
        laid += 1
        if how == "joined":
            if near is not None:
                left.append("%s: already joined" % what)
            continue
        # (power helper 2, 2026-11-26, S3b fix 5: the TPS2121 paths, 2-2.9 A working and 4.0-5.8 A at the limiters, held
        # narrow by the pin rule only within POWER_FAULT_NECK of another net's pin on the same layer)
        FW = PREC_FEED.get(net, HOP_FEED_W) if prec8 else HOP_FEED_W   # (Layout agent 10: per rail on 8 layers)
        if (planned or prec8) and FW > Wf + 1e-9:   # (hops helper: the precision rails' feeds, outside the column)
            # (Layout agent 10: on 8 layers too the copper in the column stays as laid: widened there on In4, la10_p1's
            # hops took the via spots of VAC_REF0's wall escape, SQ_N's CLU_GND via and C503's row vias, since every
            # via passes In4)
            keep = [i for i in ids if i not in necks and _hop_inside(R, i)]
            ids = _widen(R, n, [i for i in ids if i not in necks and i not in keep], FW,
                         keep_narrow=[xy for xy, pn in pins if pn != n], neck=POWER_NECK) + keep + necks
            if prec8 and net not in planned_:    # (Layout agent 10: the column's In4 feed as pours, PREC_POUR; the
                #                                      long-nets helper: not for a rail gen/in4_plan.json gives its polygons)
                pl_, sk_ = prec_pours(R, n, ids, FW)
                if pl_ or sk_:
                    left.append("%s: %d In4 feed pours along its column segments at %.1f mm, %d skipped (another net's "
                                "pour)" % (what, pl_, FW, sk_))
            fw = [R.items[i].seg for i in ids if R.items[i].what == "track" and R.items[i].seg]
            left.append("%s: %s, %.1f of %.1f mm at %.1f mm or more after widening (%.1f mm in the column kept as "
                        "laid), %d vias" % (what, "PLANNED" if planned else "SEARCHED on In4 first (%s at %.1f mm)" % (how, w), sum(math.hypot(q[0] - p[0], q[1] - p[1]) for _, p, q, ww in fw
                                                      if ww >= FW - 1e-6),
                                            sum(math.hypot(q[0] - p[0], q[1] - p[1]) for _, p, q, ww in fw),
                                            FW, sum(math.hypot(R.items[i].seg[2][0] - R.items[i].seg[1][0],
                                                                       R.items[i].seg[2][1] - R.items[i].seg[1][1])
                                                            for i in keep),
                                            sum(1 for i in ids if R.items[i].what == "via")))
        else:
            ids = _widen(R, n, [i for i in ids if i not in necks], Wf, keep_narrow=[xy for xy, pn in pins if pn != n],
                         neck=POWER_FAULT_NECK if sz > 1.9 else POWER_NECK) + necks
        if net in SECOND_FEED:                        # (power helper 2, 2026-11-26: S3b fix 1, VCCA's second escape)
            fl, fids = _second_feed(R, n, ids)
            left.append("%s: %s" % (what, fl))
            ids = ids + fids
        tot = under = inner = 0.0
        nv = 0
        for i in ids:
            it = R.items[i]
            if it.what == "via" and it.seg:
                nv += 1
                key = (n, round(it.seg[1], 2), round(it.seg[2], 2))
                vamps[key] = max(vamps.get(key, 0.0), sz)
            elif it.what == "track" and it.seg:
                L_, p, q, ww = it.seg
                ln = math.hypot(q[0] - p[0], q[1] - p[1])
                tot += ln
                under += ln if ww < W - 1e-6 else 0.0
                inner += ln if L_ in (1, 3) else 0.0
        if how != "whole" or under > 0.05 or (sz > 1.2 and inner > 0) or near is not None:
            left.append("%s: %s at %.1f mm; %.1f of %.1f mm under %.1f mm after widening (to %.1f for %.2f A), %.1f mm "
                        "inner, %d vias (%.0f s)" % (what, how, w, under, tot, W, Wf, sz, inner, nv, time.time() - th))
        if near is not None:                          # (U1305_WEST: where it left the trunk, its layers and widths)
            segs = [R.items[i].seg for i in ids if R.items[i].what == "track" and R.items[i].seg]
            px, py = pads.xy[to[0]]
            ends = [p for s in segs for p in (s[1], s[2])]
            j = max(ends, key=lambda p: math.hypot(p[0] - px, p[1] - py)) if ends else (px, py)
            left.append("%s: from the trunk at KiCad (%.2f, %.2f), %.1f mm from the pin; on %s; widths %s mm" % (
                what, j[0] + BI.ORIGIN[0], j[1] + BI.ORIGIN[1], math.hypot(j[0] - px, j[1] - py),
                "/".join(sorted({RR.LAYERS[s[0]] for s in segs})), "/".join("%.2f" % x for x in sorted({s[3] for s in segs}))))
    left.append("(%d hops in %.0f s)" % (laid, time.time() - t0))
    return laid, left


# (layout agent 4, 2026-11-26) a power chip's pin on a long power-path net, tied to the net's nearest pad before the chip's
# own local nets are laid round it: U1301's VIN_F pins 2-3 (the input's sense, to R1303.1, the EN divider's top) were
# caged by Q1_G, VIN_EN, OV_TOP and VIN_OV's local lines in every build (la4_diag1: 3 pieces), and the vin class's
# 1.5 mm search has no cell at a 0.5 mm pin.  (chip, pin, the pad to tie it to, width)
# (layout agent 6, 2026-11-26) at 0.3 mm the leg FAILS (la4_diag2, la5_in2: it lays nothing).  Tried at 0.3/0.2/0.15
# in la6_t1: laid at 0.2 mm, VIN_F whole, but VIN_EN and VIN_OV then 3 pieces each (the leg ran between the EN divider
# R1303/R1304 and U1301.6).  With the dividers' two rows 1.1 mm south (build/la6/pl_la6a.json: R1301-R1304 all below
# the leg, so VIN_EN, VIN_OV and OV_TOP stay on U1301.4-6's side) the leg runs along y -50.75 above them at 0.2 mm:
# DRONECHIRP_PIN_LEG_W=0.3,0.2 for that placement (default 0.3 alone, which lays nothing on the old rows)
PIN_LEG_W = tuple(float(w) for w in os.environ.get("DRONECHIRP_PIN_LEG_W", "0.3").split(","))
PIN_LEGS = [("U1301", "2", ("R1303", "1"), PIN_LEG_W)]


# (layout agent 6, 2026-11-26) a pin's leg laid along a given path (checked exactly, laid only where clear), where a
# searched leg takes the short way and cuts a neighbour off.  U1301.2 (VIN_F) to R1303.1 (the EN divider's top), on
# pl_final2's rows: the search ran between the two divider rows and cut VIN_EN and VIN_OV off U1301.4-6 (la6_t1);
# moving the rows south (pl_la6a) made OV_TOP's line cross VIN_EN's at the pins instead (la6_t2).  This path leaves
# the pin, turns north 0.76 mm out (0.23 mm clear of pin 1's tip), runs west 0.33 mm north of R1304/R1303 and drops
# into R1303.1 from above: VIN_EN, VIN_OV and OV_TOP stay south of it, Q1_G leaves pin 1 northward over its corner.
# (chip, pin, the pad, offsets from the pin's centre to the corners, width); the last corner is set above the pad.
# (layout agent 7, walled-nets helper, 2026-11-26) VIN_EN: at 0.33 mm (y -51.9) the path boxed R1304.1 in on F (0.23 mm
# to the pad, VIN_OV's loop south of it, R1304.2 west), no via spot, in every la7_p0 seed and the pl_tap5 trial
# (build/trials/wall_base).  DRONECHIRP_WALL_VINF=1 (default): the run west 0.55 mm higher (y -52.45, 0.25 mm clear of
# Q1301.4), so R1304.1 has room above it for VIN_EN's planned via (WALL_ESC) and R1303.2 a lane to it; Q1_G goes over.
VINF_UP = -1.70 if os.environ.get("DRONECHIRP_WALL_VINF", "1") == "1" else -1.15
PIN_PATHS = [("U1301", "2", ("R1303", "1"), [(-0.76, 0.0), (-0.76, VINF_UP)], 0.2)]
PIN_PATHS_ON = os.environ.get("DRONECHIRP_PIN_PATHS", "1") == "1"


def pin_paths(R, pads):
    n = 0
    for ref, num, (tr, tn), offs, w in (PIN_PATHS if PIN_PATHS_ON else []):
        if (ref, num) not in pads.xy or (tr, tn) not in pads.xy:
            continue
        net = pads.net.get((ref, num))
        if not net or pads.net.get((tr, tn)) != net or not R.unrouted(net):
            continue
        (x, y), (tx, ty) = pads.xy[(ref, num)], pads.xy[(tr, tn)]
        pts = [(x, y)] + [(round(x + dx, 3), round(y + dy, 3)) for dx, dy in offs]
        pts += [(tx, pts[-1][1]), (tx, ty)]
        L0 = pads.layer.get(ref, 0)
        box = (min(p[0] for p in pts) - 1.0, min(p[1] for p in pts) - 1.0, max(p[0] for p in pts) + 1.0,
               max(p[1] for p in pts) + 1.0)
        cop = local_copper(R, L0, box)
        why = []
        if all(_clear_of(cop, net, a, b, w / 2 + 0.1599, why) for a, b in zip(pts, pts[1:])):
            for a, b in zip(pts, pts[1:]):
                R.track(net, L0, a, b, w)
            n += 1
            print("   PIN PATH %s.%s to %s.%s (%s): laid, %d corners" % (ref, num, tr, tn, net.split("/")[-1], len(pts) - 2),
                  flush=True)
        else:
            print("   PIN PATH %s.%s to %s.%s: REFUSED (%s)" % (ref, num, tr, tn, ", ".join(sorted(set(why)))[:200]),
                  flush=True)
    return n


def pin_legs(R, pads):
    n = pin_paths(R, pads)
    for ref, num, (tr, tn), w in PIN_LEGS:
        if (ref, num) not in pads.xy or (tr, tn) not in pads.xy:
            continue
        net = pads.net.get((ref, num))
        if not net or pads.net.get((tr, tn)) != net or not R.unrouted(net):
            continue
        groups = R.groups(net)
        ga = next((g for g in groups if any(R.items[i].what == "%s.%s" % (ref, num) for i in g)), None)
        gb = next((g for g in groups if any(R.items[i].what == "%s.%s" % (tr, tn) for i in g)), None)
        if ga is None or gb is None or ga is gb:
            continue
        ok = False
        for wk in (w if isinstance(w, tuple) else (w,)):
            ok = R.route_between(net, ga, gb, wk, layers=(0,), allow_via=False, max_pop=200000, margin=3.0) or \
                R.route_between(net, ga, gb, wk, layers=(0, 2), allow_via=True, max_pop=200000, margin=3.0)
            if ok:
                break
        print("   PIN LEG %s.%s to %s.%s (%s): %s" % (ref, num, tr, tn, net.split("/")[-1],
                                                     ("laid at %.2f mm" % wk) if ok else "FAILED"), flush=True)
        n += bool(ok)
    return n


# (power helper 2, 2026-11-26, the coordinator's S3b fix 5, with its approved moves: U1311 turned 180 deg, R1318 turned
# and swapped with R1311, build/pl_final.json) F.Cu pours from each TPS2121's OUT pin to its shunt, the pin flooded
# (solid), no track neck: SIMULATION_PLAN 5's 40 C at the limiters' maximum (U1304 5.8 A: 2.0 mm; U1311 4.0 A: 1.0 mm).
# (net, OUT pin, shunt pad, shape): "side", the shunt level with the pin outside the chip, a band 2.15 mm tall from 0.2 mm
# off the IN pin next to it; "down", the shunt past the chip's pin row, a 1.4 mm strip outside the pin from 0.2 mm off
# the IN pin, then a leg in to the shunt pad below the pin row.
TPS_POURS = [("ISNS_5V", ("U1304", "1"), ("R1318", "2"), "side"),
             ("ISNS_HEAT", ("U1311", "1"), ("R1344", "2"), "down")]


# (Layout agent 10, 2026-11-27; the coordinator's decision on the heater helper's finding, docs/THERMAL.md 11.1) a B.Cu
# pour of about COLL_POUR_AREA mm2 on each heater pass device's tab net (Q501-Q504: the BCP56's collector, the BSP295's
# drain), before any routing: at the linear loop's worst point (I = V / 2R, 0.74 W with five 1.5 ohm) the junction ran
# 145-165 C on the tab's own copper (103 K/W: the tab, pin 2's track, In6 0.21 mm under it); with about 10 x 10 mm,
# 102-118 C.  The pour runs from the tab's inner edge (COLL_POUR_GAP clear of pins 1 and 3, so they keep their way out)
# away from the pins, COLL_POUR_L long and COLL_POUR_W wide centred on the tab; clipped to the board less 0.6 mm and
# shortened to keep COLL_POUR_KEEP off every other part's pad on B.Cu (no pad of another net walled in), then widened
# (to COLL_POUR_WMAX) to win the area back.  Solid to the tab.  DRONECHIRP_COLL_POUR=0: off.
COLL_POUR = os.environ.get("DRONECHIRP_COLL_POUR", "1") == "1"
COLL_POUR_REFS = ("Q501", "Q502", "Q503", "Q504")
COLL_POUR_AREA, COLL_POUR_L, COLL_POUR_W, COLL_POUR_WMAX = 100.0, 10.0, 10.0, 16.0
COLL_POUR_GAP, COLL_POUR_KEEP = 0.6, 0.5
# (ECP5 layout agent 12, rails helper; thermal agent T2's pass of the frozen placement, 2026-12-01: Tj 108.6 C steady,
# 124.3 C fault, on each drain pour of 120 mm2 or more with 0.5 mm or more to supply copper) the pour drawn to 135 mm2
# so that its fill keeps 120 after backing off, and its fill held COLL_POUR_CLEAR off every other net's copper
COLL_POUR_AREA = float(os.environ.get("DRONECHIRP_COLL_POUR_AREA", "135"))
COLL_POUR_CLEAR = float(os.environ.get("DRONECHIRP_COLL_POUR_CLEAR", "0.5"))


def collector_pours(R, pads):
    """COLL_POUR's pours: for each pass device the largest rectangle (to COLL_POUR_AREA mm2) on B.Cu that holds its tab,
    starts COLL_POUR_GAP past pins 1 and 3, stays inside the board and keeps COLL_POUR_KEEP off every other part's B.Cu
    pad, preferring one centred on the tab (a 0.25 mm grid of edges; the heater helper's Tj gate: 3.5 mm off-centre costs
    4.8 K/W).  Returns the log lines."""
    out = []
    W_, L_ = PL.BOARD["w"], PL.BOARD["h"]
    bpads = [(k, pads.xy[k], pads.size[k]) for k in pads.xy if pads.layer.get(k[0]) == 2]
    fps = {fp.GetReference(): fp for fp in R.board.GetFootprints() if fp.GetReference() in COLL_POUR_REFS}
    for ref in COLL_POUR_REFS:
        if ref not in fps or ref not in pads.centre:
            out.append("%s: not on the board" % ref)
            continue
        # the tab from the footprint itself (the SOT-223's tab and its middle pin share the number 2, one key in Pads)
        fpads = []
        for p_ in fps[ref].Pads():
            bb = p_.GetBoundingBox()
            fpads.append((p_.GetNetname(), R.B(p_.GetPosition()), (pcbnew.ToMM(bb.GetWidth()), pcbnew.ToMM(bb.GetHeight()))))
        net, (tx, ty), (tw, th) = max(fpads, key=lambda f: f[2][0] * f[2][1])
        cx, cy = pads.centre[ref]
        ax = 0 if abs(tx - cx) >= abs(ty - cy) else 1          # the axis from the part's centre to its tab
        sg = 1.0 if (tx - cx, ty - cy)[ax] > 0 else -1.0
        u = lambda p: sg * p[ax]                              # along, toward the tab and beyond
        v = lambda p: p[1 - ax]                               # across
        tl, tv = (tw, th)[ax], (tw, th)[1 - ax]
        tu0, tu1 = u((tx, ty)) - tl / 2, u((tx, ty)) + tl / 2
        tv0, tv1 = v((tx, ty)) - tv / 2, v((tx, ty)) + tv / 2
        pins = [(xy, sz) for n_, xy, sz in fpads if n_ != net]
        u_lo = max([u(xy) + sz[ax] / 2 + COLL_POUR_GAP for xy, sz in pins] or [tu0])
        lim = {0: (0.6, W_ - 0.6), 1: (_O.DIG_Y0 + 0.6, L_ - 0.6)}
        ulim = sorted((sg * lim[ax][0], sg * lim[ax][1]))
        vlim = lim[1 - ax]
        obst = []
        for k, xy, sz in bpads:
            if k[0] == ref or pads.net.get(k) == net:
                continue
            pu, pv, hu, hv = u(xy), v(xy), sz[ax] / 2 + COLL_POUR_KEEP, sz[1 - ax] / 2 + COLL_POUR_KEEP
            if abs(pu - u((tx, ty))) < 20 and abs(pv - v((tx, ty))) < 20:
                obst.append((pu - hu, pu + hu, pv - hv, pv + hv))
        for (x0, y0, x1, y1) in list(_O.SLOTS) + list(_O.CUTAWAY) + bridge_rects():   # (the slots, and their bridges'
            ua, ub = sorted((u((x0, y0)), u((x1, y1))))                                #  no-fill rule areas)
            va_, vb_ = sorted((v((x0, y0)), v((x1, y1))))
            obst.append((ua - 0.6, ub + 0.6, va_ - 0.6, vb_ + 0.6))
        st = 0.25
        rng = lambda a, b: [a + st * i for i in range(int(round((b - a) / st)) + 1)] if b >= a else []
        best = None
        for u0 in rng(min(u_lo, tu0), tu0):
            for u1 in rng(tu1, tu1 + COLL_POUR_L + 2.0):
                if u0 < ulim[0] or u1 > ulim[1] or u1 - u0 > COLL_POUR_L + 2.0:
                    continue
                ob = [o for o in obst if o[1] > u0 and o[0] < u1]
                for va in rng(tv0 - COLL_POUR_WMAX / 2, tv0):
                    if va < vlim[0]:
                        continue
                    for vb in rng(tv1, tv1 + COLL_POUR_WMAX / 2):
                        if vb > vlim[1] or vb - va > COLL_POUR_WMAX:
                            break
                        if any(o[3] > va and o[2] < vb for o in ob):
                            break
                        area = min((u1 - u0) * (vb - va), COLL_POUR_AREA)
                        off = abs((u0 + u1) / 2 - u((tx, ty))) + abs((va + vb) / 2 - v((tx, ty)))
                        key = (round(area, 1), -off)
                        if best is None or key > best[0]:
                            best = (key, u0, u1, va, vb)
        if best is None:
            out.append("%s: COLLECTOR POUR REFUSED: no rectangle round the tab clear of the other pads" % ref)
            continue
        _, u0, u1, va, vb = best
        back = lambda uu, vv: ((sg * uu, vv) if ax == 0 else (vv, sg * uu))
        pts = [back(u0, va), back(u1, va), back(u1, vb), back(u0, vb)]
        R.zone(net, pcbnew.B_Cu, pts, priority=3, clearance=COLL_POUR_CLEAR, min_width=0.25, connect="solid",
               name="%s B.Cu collector pour %s" % (net.split("/")[-1], ref), item=True, block_vias=False)
        out.append("%s B.Cu collector pour %s (solid): %.2f x %.2f mm = %.0f mm2, centre %.2f mm from the tab's, %s" % (
            net.split("/")[-1], ref, u1 - u0, vb - va, (u1 - u0) * (vb - va), best[0][1] * -1,
            " ".join("(%.2f, %.2f)" % (x + BI.ORIGIN[0], y + BI.ORIGIN[1]) for x, y in pts)))
    return out


def tps_pours(R, pads):
    out = []
    full = {n.split("/")[-1]: n for n in R.by_net}
    for short, pin, sh, shape in TPS_POURS:
        net = full.get(short)
        if net is None or pin not in pads.xy or sh not in pads.xy or pin[0] not in pads.centre:
            out.append("%s: no such net or pad" % short)
            continue
        (px, py), (pw, ph) = pads.xy[pin], pads.size[pin]
        sx, sy = pads.xy[sh]
        cx = pads.centre[pin[0]][0]
        tip, inward = (px - pw / 2, 1.0) if px < cx else (px + pw / 2, -1.0)
        # the IN pin beside it (same side, 0.7 mm off): the pour keeps 0.2 mm from it, so the IN pin's line out stays
        nb = [k for k in pads.xy if k[0] == pin[0] and k != pin and abs(pads.xy[k][0] - px) < 0.05
              and pads.net.get(k) != net and abs(pads.xy[k][1] - py) < 1.0]
        if not nb:
            out.append("%s: no IN pin beside %s.%s" % (short, pin[0], pin[1]))
            continue
        d = 1.0 if pads.xy[nb[0]][1] > py else -1.0
        y_in = py + d * (ph / 2 + 0.1)
        x_pin = tip + inward * 0.15
        if shape == "side":
            pts = [(sx, y_in - d * 2.15), (x_pin, y_in - d * 2.15), (x_pin, y_in), (sx, y_in)]
        else:
            x_out, y_leg = tip - inward * 1.25, py - d * 1.4
            pts = [(x_pin, y_in), (x_out, y_in), (x_out, sy), (sx, sy), (sx, y_leg), (x_pin, y_leg)]
        R.zone(net, pcbnew.F_Cu, pts, priority=3, clearance=0.2, min_width=0.25, connect="solid",
               name="%s F.Cu pour %s.%s" % (short, pin[0], pin[1]), item=True, block_vias=True)
        out.append("%s F.Cu pour %s.%s -> %s.%s (solid): %s" % (short, pin[0], pin[1], sh[0], sh[1], " ".join(
            "(%.2f, %.2f)" % (x + BI.ORIGIN[0], y + BI.ORIGIN[1]) for x, y in pts)))
    return out


def power_stages(R, pads):
    """DroneChirp-ECP5: the regulators' own current paths first of all routed copper, as a power stage is laid out
    first: the drone input's nets and the switch nodes, inductor and shunt nets (net_kind vin, pwr5) of span under
    POWER_LOCAL mm, at their widths, any layer.  Left to the router's first pass they found the LM61460's switch node
    (U1305.10 to L1302, 3.4 mm) shut by a ground fan-out via between them and its own feedback line, both laid before
    any net was routed, in every route.  Returns how many it joined."""
    n = 0
    if POWER_LOCAL_SIG:
        # (the layout rework agent, 2026-11-26) each power chip's own short signal nets first (soft start, feedback,
        # ILIM, OV divider, charge pump, gate): the wide input and switch-node tracks below were laid along the chips'
        # pin rows, and in every c2/c3 seed walled in U1301's LM_CAP, OV_TOP and Q1_G, U1304's MUX_ILM and U1311's
        # HMUX_SS at their pins
        nt = pin_legs(R, pads)
        nl = sum(local_first(R, ref, reach=7.0) for ref in POWER_LOCAL_CHIPS if any(k[0] == ref for k in R.pads.xy))
        print("copper: %d of the power chips' own short nets joined before their power stages (%d pin legs first)" % (
            nl, nt), flush=True)
    if POWER_CLASS:
        for l in tps_pours(R, pads):                  # (power helper 2, 2026-11-26: S3b fix 5)
            print("   POWER POUR " + l, flush=True)
        if COLL_POUR:                                 # (Layout agent 10: the heater pass devices' tabs)
            for l in collector_pours(R, pads):
                print("   POWER POUR " + l, flush=True)
        laid, left = power_hops(R, pads)
        print("copper: %d power-class hops laid at their currents' widths (P25)" % laid, flush=True)
        for l in left:
            print("   POWER HOP " + l, flush=True)
        # (the power helper of layout agent 3, 2026-11-26) the hops' own vias, each at its own hop's current
        na, ns_ = power_stitch(R, pads, power_amps(R, pads), at=R.__dict__.get("_power_via_amps"))
        print("copper: %d companion vias on the power class's layer changes (power_vias: 2 from 0.9 A, 3 from 1.6 A, "
              "4 from 2.4 A); %d changes short of their count" % (na, ns_), flush=True)
        for net_, x_, y_, a_, have, want in R.__dict__.get("_stitch_short", []):
            print("   POWER VIAS SHORT %s at board (%.2f, %.2f): %d of %d for %.2f A" % (
                net_.split("/")[-1], x_ + BI.ORIGIN[0], y_ + BI.ORIGIN[1], have, want, a_), flush=True)
        nn, nl = neck_clear(R)
        print("copper: %d power-class segments necked clear of other nets at fine pins, %d still too close" % (nn, nl),
              flush=True)
    nets = [m for m in R.by_net if not m.startswith("<") and net_kind(pads, m) in ("vin", "pwr5") and R.unrouted(m)
            and span(R, m) < POWER_LOCAL]
    for net in sorted(nets, key=lambda m: span(R, m)):
        n0 = len(R.failed)
        widths = VIN_W if net_kind(pads, net) == "vin" else (PWR5_W, PWR_W, SIG_W)
        if route_power(R, net, widths, layer_cost=ANY, max_pop=1200000):
            n += 1
        else:
            R.failed = R.failed[:n0]                  # (the router's first pass tries it again)
    print("copper: %d of %d power stage nets joined before the fan-outs" % (n, len(nets)), flush=True)
    if POWER_CLASS:
        # (the power helper of layout agent 3, 2026-11-26) neck_clear once more after these short nets: they end on the
        # same fine pins as the wide hops (ISNS_DLY and +5V at U106, ISNS_PLL at U404 in gate_rf3's DRC)
        nn, nl = neck_clear(R)
        print("copper: %d power-class segments necked clear after the power stage nets, %d still too close" % (nn, nl),
              flush=True)
    return n


def trial(R, pads):
    """DRONECHIRP_TRIAL=NET,NET...: in a planned build, route just these nets on the planned copper, as the router
    would (their kind's widths and layer costs), and say whether each ends whole and, if not, where it was walled in."""
    names = [n for n in os.environ.get("DRONECHIRP_TRIAL", "").split(",") if n]
    full = {n.split("/")[-1]: n for n in R.by_net}
    if names == ["@bga"]:
        # (the layout rework agent, 2026-11-26) the escape plan's test: the baseband pairs, then every FPGA and eMMC
        # escape net in autoroute's order (span, BGA-first), with autoroute's via sizes, widths and layer costs; prints
        # how many of the escape nets end in pieces
        R.freeze_vias()
        kinds = {net: net_kind(pads, net) for net in R.by_net if not net.startswith("<")}
        if SMALL_VIAS:
            R.via_kind = {n: "svia" for n, k in kinds.items() if k in SMALL_VIAS}
        bga_nets = set(BGA.exits(plan_obj())) | set(BGA.emmc_exits(plan_obj()))
        def digital(net):
            return all(pads.xy[k][1] < _O.TONGUE[2] for k in pads.of.get(net, []) if k in pads.xy)
        bb = [n for n, k in kinds.items() if k == "bb" and R.unrouted(n)]
        sig = sorted([n for n in bga_nets if n in kinds and kinds[n] == "sig" and R.unrouted(n)], key=lambda n: span(R, n))
        t0 = time.time()
        route_pairs(R, kinds)                     # (the pair-skew helper: DRONECHIRP_ROUTE_PAIRS=1, as autoroute)
        for net in bb:
            route_power(R, net, (BB_W, SIG_W), layer_cost=DIG_TOP if digital(net) else TOP, max_pop=3 * 400000)
        bad = []
        for net in sig:
            n0 = len(R.failed)
            ok = route_power(R, net, (SIG_W,), layer_cost=DIG_SIG if digital(net) else BOT, bbox_margin=20.0,
                             max_pop=3 * 400000)
            if not ok:
                bad.append(net)
                print("   TRIAL @bga %s in pieces: %s" % (net.split("/")[-1], "; ".join(f[1][:100] for f in R.failed[n0:])),
                      flush=True)
        print("TRIAL @bga: %d baseband pairs, then %d escape nets: %d in pieces (%s) in %.0f s" % (
            len(bb), len(sig), len(bad), " ".join(n.split("/")[-1] for n in bad), time.time() - t0), flush=True)
        if os.environ.get("DRONECHIRP_SNAPSHOT"):
            R.board.Save(os.environ["DRONECHIRP_SNAPSHOT"])
        return
    if SMALL_VIAS and os.environ.get("DRONECHIRP_TRIAL_SVIA", "1") == "1":
        # (layout agent 7, walled-nets helper, 2026-11-26) the named nets with autoroute's via sizes too (its SMALL_VIAS
        # kinds' vias 0.3/0.15 mm, as negotiate's soft search): with 0.45 mm vias a trial called nets walled in that
        # the router would join through a 0.3 mm via.  DRONECHIRP_TRIAL_SVIA=0: the old trial (0.45 mm vias)
        R.via_kind = {n: "svia" for n in R.by_net if not n.startswith("<") and net_kind(pads, n) in SMALL_VIAS}
    # (Layout agent 8, hops helper) DRONECHIRP_TRIAL_PAIRS=P,...: those ROUTE_PAIRS entries routed first as pairs, as
    # route_pairs does (P then N along it, else N then P), with their entry's layers, costs and widths
    for p, n_, layers, cost, widths in ROUTE_PAIRS:
        if p not in [x for x in os.environ.get("DRONECHIRP_TRIAL_PAIRS", "").split(",") if x]:
            continue
        P_, N_ = full.get(p), full.get(n_)
        if P_ is None or N_ is None:
            continue
        layers, cost = pair_layers(R, p, layers, cost)
        kw = dict(layers=layers, layer_cost=cost, max_pop=PAIR_POP)
        tries, n0 = [], len(R.failed)
        for a, b in ((P_, N_), (N_, P_)):
            R.rip(P_)
            R.rip(N_)
            route_power(R, a, widths, **kw)
            route_power(R, b, widths, hug_of=a, **kw)
            left = R.unrouted(P_) + R.unrouted(N_)
            tries.append((left, a, R.routed_copper(P_), R.routed_copper(N_), R.failed[n0:]))
            R.failed = R.failed[:n0]
            if not left:
                break
        best = min(tries, key=lambda x: x[0])
        left, a, cp, cn, fl = best
        if best is not tries[-1]:
            R.rip(P_)
            R.rip(N_)
            R.restore(P_, cp)
            R.restore(N_, cn)
        lay = lambda c: "/".join(sorted({RR.LAYERS[x[0]] for x in c if x[0] != "via"}))
        print("   TRIAL PAIR %s / %s (layers %s): %s; P %d items on %s, %d vias; N %d items on %s, %d vias; %s first" % (
            p, n_, ",".join(RR.LAYERS[L] for L in layers), "whole" if not left else "%d pieces left" % (left + 2),
            len(cp), lay(cp), sum(1 for x in cp if x[0] == "via"), len(cn), lay(cn), sum(1 for x in cn if x[0] == "via"),
            a.split("/")[-1]), flush=True)
        for f in fl:
            print("      %s" % f[1][:140])
    for name in names:
        net = full.get(name)
        if net is None:
            print("   TRIAL %s: no such net" % name)
            continue
        kind = net_kind(pads, net)
        widths, cost = {"pwr": ((PWR_W, SIG_W), ANY), "pwr5": ((PWR5_W, PWR_W), ANY), "heat": (HEAT_W_STRING, BOT),
                        "bb": ((BB_W, SIG_W), TOP), "rf": ((BB_W, SIG_W), TOP)}.get(kind, ((SIG_W,), BOT))
        n0 = len(R.failed)
        if name in IN2_OUTER:                     # (layout agent 4: as autoroute)
            ok = route_power(R, net, (RVB.W_RF_IN2, BB_W, SIG_W), layers=(0, 2), layer_cost={0: 1.0, 2: 1.0},
                             max_pop=1500000)
        elif name in IN2_FIRST:                   # (layout agent 4: as autoroute, In2 first, kept over In3's fill)
            ok = route_power(R, net, (RVB.W_RF_IN2, BB_W, SIG_W), layer_cost=INNER, max_pop=1500000)
            in2_routed(R, net)
        else:
            ok = route_power(R, net, widths, layer_cost=cost, max_pop=1500000)
        laid = [R.items[i] for i in R.by_net[net] if R.items[i].routed and R.items[i].seg]
        layers = sorted({RR.LAYERS[it.seg[0]] for it in laid if it.seg[0] != "via"})
        print("   TRIAL %s (%s): %s; %d tracks and vias laid, on %s" % (name, kind, "whole" if ok else
              "%d pieces left" % (R.unrouted(net) + 1), len(laid), ", ".join(layers) or "no layer"), flush=True)
        for f in R.failed[n0:]:
            print("      %s" % f[1][:140])
        if net in R.region:
            cls, cells = R.region[net]
            box = {}
            for st in cells or ():
                L, k = divmod(st, R.g.n)
                x, y = R.g.pos(k)
                b = box.setdefault(L, [1e9, 1e9, -1e9, -1e9, 0])
                b[0], b[1], b[2], b[3], b[4] = min(b[0], x), min(b[1], y), max(b[2], x), max(b[3], y), b[4] + 1
            print("      pocket: %s" % "  ".join("%s %d cells (%.1f,%.1f)-(%.1f,%.1f)" % (RR.LAYERS[L], b[4], b[0], b[1],
                                                 b[2], b[3]) for L, b in sorted(box.items())))


def tab_ties(R, widths=(0.6, 0.4)):
    """Each heater transistor (SOT-223) with two pads numbered alike (its collector pin and its tab): a straight bar
    between them on their layer, laid first, where exactly clear (2026-11-24: Q501's, under the lane 1 mux, was cut by
    the P2C clock's line on B.Cu, routed before any heater link, and left unjoined in most routes).  Returns how many."""
    n = 0
    for fp in R.board.GetFootprints():
        if not fp.GetFPID().GetLibItemName().wx_str().startswith("SOT-223"):
            continue
        L = 2 if fp.GetLayer() == pcbnew.B_Cu else 0
        byn = {}
        for p in fp.Pads():
            byn.setdefault(p.GetNumber(), []).append(p)
        for num, ps in byn.items():
            if len(ps) != 2 or not ps[0].GetNetname():
                continue
            net = ps[0].GetNetname()
            a, b = R.B(ps[0].GetPosition()), R.B(ps[1].GetPosition())
            box = (min(a[0], b[0]) - 1.5, min(a[1], b[1]) - 1.5, max(a[0], b[0]) + 1.5, max(a[1], b[1]) + 1.5)
            cop = local_copper(R, L, box)
            for w in widths:
                if _clear_of(cop, net, a, b, w / 2 + 0.1499):
                    R.track(net, L, a, b, w)
                    n += 1
                    break
    return n


# pins that get a short stub and a via of their own by plan, (ref, pin, dx, dy) to the via (2026-11-24): the CML LDO's
# NR/SS pin (U406.7), whose sense line's way to the rail monitor U410 then ran across its front (unjoined in every seed
# after U410 moved).  (The PPS buffer's input, U902.2, was tried too: the grid bans a via 0.8 mm west of it.)
PIN_VIAS = [("U406", "7", 0.8, 0.0)]
# (layout agent 4, 2026-11-26) pins whose net goes to a part on the other side, walled in every build at the pin by their
# neighbours' lines with no via spot left (postage stamps, build/trials/la4_diag1): a via of their own, laid before the
# power stages and the local nets, at the first spot of a search outward from the chip (0.55-1.3 mm, +-50 degrees),
# a 0.3/0.15 mm via in the digital region.  The TPS2121 muxes' ILM and SS (R1317/C1321, C1347 underneath) and the
# FT2232H's USB_DM_F to the ESD U1201 underneath.
PIN_VIAS_AUTO = [("U1304", "10"), ("U1304", "11"), ("U1311", "11"), ("U1202", "7"),
                 # the injection resistors' line-side pads (G0_INJP, G1_INJP/N: boxed by their stack's neighbours and a
                 # power hop or planned supply copper in front, no via spot once those stand)
                 ("R713", "1"), ("R813", "1"), ("R814", "1")]


def pin_vias(R, pads):
    n = 0
    for ref, num, dx, dy in PIN_VIAS:
        if (ref, num) not in pads.xy:
            continue
        x, y = pads.xy[(ref, num)]
        net = pads.net.get((ref, num))
        if not net or not R.unrouted(net):
            continue
        q = (x + dx, y + dy)
        box = (min(x, q[0]) - 1.5, min(y, q[1]) - 1.5, max(x, q[0]) + 1.5, max(y, q[1]) + 1.5)
        copper = {L: local_copper(R, L, box) for L in range(RR.NL)}
        why = []
        line_ok = _clear_of(copper[0], net, (x, y), q, 0.1 + 0.1499, why)
        via_ok = _via_free(R, copper, net, *q)
        if line_ok and via_ok:
            R.track(net, 0, (x, y), q, 0.2)
            R.via(net, *q)
            n += 1
        else:
            print("   PIN VIA REFUSED: %s.%s at (%.2f, %.2f): %s" % (ref, num, q[0], q[1],
                  ", ".join(sorted(set(why))) or ("the via spot" if line_ok else "?")))
    for ref, num in PIN_VIAS_AUTO:
        if (ref, num) not in pads.xy or ref not in pads.centre:
            continue
        x, y = pads.xy[(ref, num)]
        net = pads.net.get((ref, num))
        if not net or not R.unrouted(net):
            continue
        cx, cy = pads.centre[ref]
        a0 = math.atan2(y - cy, x - cx)
        small = y < _O.TONGUE[2]
        vs = SMALL_VIA if small else RT.VIA
        box = (x - 2.0, y - 2.0, x + 2.0, y + 2.0)
        copper = {L: local_copper(R, L, box) for L in range(RR.NL)}
        done = None
        for d in (0.55, 0.65, 0.75, 0.9, 1.05, 1.2, 1.3):
            for da in (0, 15, -15, 30, -30, 45, -45, 50, -50):
                a = a0 + math.radians(da)
                q = (round(x + d * math.cos(a), 3), round(y + d * math.sin(a), 3))
                if _clear_of(copper[pads.layer.get(ref, 0)], net, (x, y), q, 0.1 + 0.1499) and \
                        _via_free(R, copper, net, *q, r=vs[0] / 2):
                    done = q
                    break
            if done:
                break
        if done:
            L0 = pads.layer.get(ref, 0)
            R.track(net, L0, (x, y), done, 0.2)
            R.via(net, *done, size=vs)
            n += 1
            print("   PIN VIA %s.%s (%s) at (%.2f, %.2f)" % (ref, num, net.split("/")[-1], done[0], done[1]), flush=True)
        else:
            print("   PIN VIA REFUSED: %s.%s: no spot within 1.3 mm" % (ref, num), flush=True)
    return n


# (layout agent 7, walled-nets helper, 2026-11-26) planned escapes for pins that the trial of negotiate's hard-walled
# nets (DRONECHIRP_TRIAL on pl_tap5 + rp8: build/trials/wall_base, stamps in build/la7/walls/) found walled in by fixed
# copper alone, where no rip-up reaches them: a stub from the pin along the given corners (offsets from the pin's
# centre, the pin's layer) and, with a via size, a via at its end.  Laid with the PIN_VIAS, before the power stages,
# the fan-outs and the local nets (they go round it), checked exactly; refused and said so where not clear.
# (net, ref, pin, corners, width, via size or None[, guard box (x0, y0, x1, y1): laid only with its end inside]); each
# entry's comment names the wall.  (Pod frame; board = pod + (25, 105).)
# (layout agent 7, dense-areas helper, 2026-11-26) an 8th field: [(ref, pin, box), ...] pads that must stand in their
# boxes (the placement the entry was made for, when the guard box alone cannot tell).
# DENSE_ESC (DRONECHIRP_DENSE, default 1): the dense-areas helper's escapes, each for a part move in build/pl_tap7.json
# (build/la7/dense/make_pl_tap7.py), every via 0.385 mm or more off every pad on the router's 0.1 mm grid
DENSE_ESC = [
    # G1_VT at U810.5 (with U810.4 by its planned stub): G1_CK's run (revb_plan.g1_clock_legs) followed C824 0.30 mm
    # down and C1435 (bottom) stands 0.15 mm east, so a via 0.90 mm below pin 5 clears pin 5's ring, the run (0.24 mm),
    # R1431.1 (0.44) and C1435.2 (0.48) on the bottom, east of Q2's In2 via ban
    ("G1_VT", "U810", "5", [(-0.05, 0.904)], 0.15, SMALL_VIA, (46.15, 60.9, 46.25, 61.0),
     [("C824", "2", (45.9, 62.0, 46.3, 62.3)), ("C1435", "2", (46.9, 60.7, 47.1, 60.9))]),
    # VAC_REF0 at R119.2: pl_tap7 stands R119 upright (IN0_P pad north on the C130.2 - U104.6 line), its VAC_REF0 pad
    # between IN0_P's and IN0_N's lines; a via 0.75 mm east of it (R120.2's ring and IN0_N's riser east of it)
    ("Net-(U104-VAC_REF0)", "R119", "2", [(0.75, 0.0)], 0.15, SMALL_VIA, (49.2, 69.7, 49.4, 69.85)),
    # and IN0_P by plan (R119.1 now on its straight line; dense_t2: left to the router, a +3V3_RF hop took the room
    # R119 left beside U104's +3V3_RF via and walled IN0_P in at U104.6): down from pin 6 and across into R119.1, and
    # C130.2 straight into R119.1
    ("Net-(U104-IN0_P)", "U104", "6", [(0.0, 1.49), (-1.2, 1.49)], 0.2, None, (48.5, 68.7, 48.6, 68.8),
     [("R119", "1", (48.5, 68.7, 48.6, 68.8))]),
    ("Net-(U104-IN0_P)", "C130", "2", [(1.13, 0.0)], 0.2, None, (48.5, 68.7, 48.6, 68.8),
     [("R119", "1", (48.5, 68.7, 48.6, 68.8))]),
    # (IN1_N at U104.4, tried in dense_t2 and taken out: R121/R122 swapped and C133/C134 0.55 mm east gave a via
    # column at (48.0, 67.6) and joined IN1_N, but the via stood on +2V5_SMP's 1.5 mm In3 hop, which then ran under the
    # IN1_P column south of R121 and walled IN1_P in; R122 0.54 mm west instead put R122.1 on DCLK_T's planned via)
    # (USB_DM_F at U1202.7, tried and taken out: U1201 0.70 mm east cleared the via spot straight out of the pin (44.72,
    # -68.10) and joined USB_DM_F (dense_t2, with a bottom stub into U1201.4 dense_t3), but U1202's fan-out pattern
    # still changed (U1201's own fan-out first: its east vias on U1202's pin 1-3 lines; fanned after U1202: U1202's
    # pattern served 34 pins against 30), R1204's +3V3 via moved under J1201.A9 and VBUS was walled in both times)
    # ISNS_5V_BUCK at U1303.9 (the buck's output sense pin): C1314 0.20 mm west (against L1301's courtyard) opens a via
    # spot between C1314.1's ring and pin 9's, between pin 8's (B5_VCC) and pin 10's (B5_RT) lines
    ("ISNS_5V_BUCK", "U1303", "9", [(-0.978, 0.04)], 0.15, SMALL_VIA, (19.9, -40.72, 20.0, -40.6),
     [("C1314", "1", (18.9, -41.1, 19.1, -40.9))]),
]
# the dense-areas helper's second batch (DRONECHIRP_DENSE2, default 1 since dense_t4), the rail monitors' sense pins
DENSE2_ESC = [
    # ISNS_GNSS at U411.2 (the GNSS rail's monitor, bottom): U411 0.60 mm east, so the via 0.94 mm west of the pin
    # (the walled-nets helper's ISNS_GNSS entry) stands 0.2 mm clear of +3V3's 1.5 mm trunk (x 68.2) on B and F, and the
    # trunk keeps its lane between U410 and U411
    ("ISNS_GNSS", "U411", "2", [(-0.94, 0.0)], 0.15, SMALL_VIA, (69.25, 17.25, 69.35, 17.4),
     [("U411", "2", (70.2, 17.2, 70.3, 17.4))]),
    # (VCCA_PG, tried in dense_t2 and taken out: C1341 0.40 mm / C1344 0.30 mm west gave via spots west of U1307.4 and
    # U1308.3 and joined it, but U1307.4's via stood on VA_FBPG's only way out of U1307.5 (north-west round pin 4's
    # end; south the +1V2_VCCA hop): VA_FBPG walled in)
]
# (Layout agent 7, clock-column helper, 2026-11-27) CCOL_ESC (DRONECHIRP_CCOL): the zone clock column's walled pins, each
# entry keyed on build/pl_tap8.json (its 8th field asks for R1417.2 where pl_tap8 stands it, with the entry's own parts).
# Trials on a frozen tree, 88 nets (build/la7/clock/): ccol_t2 with these against ccol_base changed no trial net, no
# ratsnest edge, no local net and no power hop (the column's power copper identical); DRONECHIRP_CCOL=0 lays none
_PL8 = ("R1417", "2", (51.45, 97.8, 51.55, 97.9))
# (Layout agent 8, hops helper, 2026-11-27) build/pl_tap12.json's own mark: R712 on B (new in pl_tap12)
_PL12 = ("R712", "1", (33.06, 54.52, 33.12, 54.58))
HOPS_SQN = os.environ.get("DRONECHIRP_HOPS_SQN", "1") == "1"
HOPS_CPOUT = os.environ.get("DRONECHIRP_HOPS_CPOUT", "1") == "1"
HOPS_OUT0 = os.environ.get("DRONECHIRP_HOPS_OUT0", "0") == "1"
CCOL_ESC = [
    # SQ_P (the squarer's OUT1+, U101.11 -> C105 by plan): its terminations R106 and R1439 stand 4-7 mm west, R107
    # (SQ_N's) between them; OSCinP's line from C105.2 round C105's west side to R108.1 had shut SQ_P in at C105.1 and
    # U101.11 (la7_c2 s2: walled in 442 steps).  On F by plan: C105.1 down to y 82.70 (0.38 mm under C114/R417's ground
    # via, 0.26 over U101.12's stub), west to R106.1; then under R107 at y 83.45 into R1439.1
    ("SQ_P", "C105", "1", [(0.0, 1.226), (-3.7, 1.226), (-4.025, 0.876)], 0.2, None, (36.2, 82.3, 36.35, 82.4),
     [_PL8, ("R106", "1", (36.2, 82.3, 36.35, 82.4)), ("R108", "1", (38.2, 83.5, 38.3, 83.6))]),
    ("SQ_P", "R106", "1", [(0.0, 1.1), (-2.75, 1.1), (-2.75, 0.0)], 0.2, None, (33.45, 82.3, 33.6, 82.4),
     [_PL8, ("R1439", "1", (33.45, 82.3, 33.6, 82.4)), ("R107", "1", (34.85, 82.3, 35.0, 82.4))],
     [_PL12] if HOPS_SQN else []),
    # (Layout agent 8, hops helper) on pl_tap12 with HOPS_SQN: the same run 0.15 mm lower, under R107 at y 83.60, so
    # SQ_N's planned via 0.75 mm under R107.1 (HOPS_ESC) keeps 0.25 mm from it (at y 83.45 it had 0.10)
    ("SQ_P", "R106", "1", [(0.0, 1.25), (-2.75, 1.25), (-2.75, 0.0)], 0.2, None, (33.45, 82.3, 33.6, 82.4),
     [_PL8, _PL12, ("R1439", "1", (33.45, 82.3, 33.6, 82.4)), ("R107", "1", (34.85, 82.3, 35.0, 82.4))])
    if HOPS_SQN else None,
    # (SQ_N, tried and taken out: laid after the power stages (ccol_t1) no via spot by U101.10 (R533.1's 1.2 x 3.4 mm
    # bottom pad, a heater part, west, +3V3_RF's 0.6 mm B.Cu hop east, 0.65 mm apart) nor under R107.1 (its own pad's
    # ring); on F it is shut in by SQ2_N's pad, SQ2_P's fan-out via and C113.  Laid before them, a via at (41.10, 82.40)
    # and one under R107.1 (SQ_P's line there at y 83.60) joined SQ_N, but +3V3_RF's B hop then left x 41.6: by x 43
    # over SQ2_P's fan-out via (ccol_t3, SQ2_P walled in), or, with SQ2_P's fan-out laid first, another way altogether
    # that took VAC_REF0's planned via spot by R119 (ccol_t4).  It needs that hop planned, or U101's corner re-placed)
    # (Net-(U102-CPout), tried in ccol_t1 and taken out: U102.12 straight into C121.1 joined it, but +3V3_PLL's hop
    # from U102.11's via then took another way, +3V3_RF's hop with it, which took VAC_REF0's planned via spot by R119
    # and walled SPI_SCK and SPI_MOSI in at U102.16/17)
    # ADC_FTUNE at R1435.2 (bottom, by U105; walled in 76 steps on B): a via 0.75 mm west of the pad
    ("ADC_FTUNE", "R1435", "2", [(-0.75, 0.0)], 0.15, SMALL_VIA, (34.3, 126.0, 34.45, 126.2), [_PL8]),
    # (DLY_IN_N at U105.5, tried in ccol_t2: its via 0.56 mm out of the pin was refused, the spot 0.395 mm off pins 4
    # and 6 and 0.38 under +2V5_CML's F.Cu line; s2 joined it anyway)
]
# (Layout agent 8, hops helper, 2026-11-27) HOPS_ESC: the clock column's walled pins, laid on the planned power hops
# (HOP_PLAN), each keyed on build/pl_tap12.json (_PL12) and its own parts.  Trials on build/la8/hops/tree, 88 nets.
HOPS_ESC = ([
    # Net-(U102-CPout), the LMX2572's charge pump to its loop filter C121: U102.12 straight into C121.1 on F (2.6 mm,
    # 0.175 mm clear of U102.11's +3V3_PLL via); left to the router it took a 17-segment way over B and In3 in hops_b0
    ("Net-(U102-CPout)", "U102", "12", [(2.622, 0.0)], 0.2, None, (45.5, 76.7, 45.62, 76.8),
     [_PL12, ("C121", "1", (45.5, 76.7, 45.62, 76.8))]),
] if HOPS_CPOUT else []) + ([
    # SQ_N (the squarer's OUT1-, U101.10/C106.1 to its termination R107.1, 6 mm west): R107.1 is boxed in by SQ_P's
    # planned run (south, east), R1439.1 and TP_REF_R (west), R107.2 (north); U101.10's side by C105, C106, C113 and
    # U101's pins.  A via under each (the clock-column helper's ccol_t3 pair): under R107.1 above SQ_P's run (now at
    # y 83.60), and 1.0 mm above U101.10 between R533.1 (bottom, a heater part: 0.30 mm) and +3V3_RF's planned B run,
    # which HOP_PLAN lays 0.15 mm further east there with HOPS_SQN (0.20 mm)
    ("SQ_N", "R107", "1", [(0.0, 0.75)], 0.15, SMALL_VIA, (34.85, 83.05, 35.0, 83.15), [_PL12]),
    ("SQ_N", "U101", "10", [(0.0, -0.6), (-0.075, -1.65)], 0.15, SMALL_VIA, (41.05, 82.35, 41.15, 82.45), [_PL12]),
] if HOPS_SQN else []) + ([
    # U104 OUT0_P/N (pins 9/10, east side; the pair runs to C135/C136 by the FPGA): east of the pins J106 (THT, REFCLK
    # jack), +5V_HEAT's 1.0 mm B trunk at x 53.2 and VAC_REF0's via leave one via column, x 54.01-54.14 (0.23 mm to the
    # trunk on B, 0.22 to J106's GND pad); the pair goes out on F at the pins' 0.5 mm pitch to two 0.3 mm vias 0.55 mm
    # apart there, with a ground return via (HOPS_GND) 0.95 / 0.57 mm from them
    ("Net-(U104-OUT0_N)", "U104", "10", [(2.47, 0.0), (2.62, 0.15)], 0.15, SMALL_VIA, (54.03, 66.15, 54.13, 66.25),
     [_PL12, ("J106", "1", (56.45, 64.45, 56.55, 64.55))]),
    ("Net-(U104-OUT0_P)", "U104", "9", [(2.417, 0.0), (2.617, 0.2)], 0.15, SMALL_VIA, (54.03, 66.7, 54.13, 66.8),
     [_PL12, ("J106", "1", (56.45, 64.45, 56.55, 64.55))]),
] if HOPS_OUT0 else [])
# ground return vias for HOPS_ESC's fast vias (x, y, size, the pads that must stand where pl_tap12 stands them)
HOPS_GND = ([(54.60, 66.98, RT.VIA, [_PL12, ("J106", "1", (56.45, 64.45, 56.55, 64.55))])] if HOPS_OUT0 else [])
# (Layout agent 9, clusters helper, 2026-11-27) CLU_ESC (DRONECHIRP_CLU, default 1): the pin-walled nets that stayed in
# pieces even with two extra free layers (build/la8/freerouting/result/compare.txt), each entry keyed on
# build/pl_tap15.json's own mark (_PL15: C1218 by U1204's pin 8, new in pl_tap15; build/la9/clusters/make_pl_tap15.py)
# and its own parts, so pl_tap14 and older build as before.  Trials: build/trials/la9c_*.
_PL15 = ("C1218", "1", (34.65, -78.13, 34.75, -78.03))
CLU_ON = os.environ.get("DRONECHIRP_CLU", "1") == "1"
_R121F = ("R121", "1", (46.50, 65.32, 46.62, 65.42))   # (E12) R121 on F by U104.3: IN1_P on F
CLU_ESC = [
    # Net-(U201-CLK), flip-flop A's clock (C203.2, its DC block, to U201.6; 2.4 mm): "A's crosses lane A on In2: the
    # router's", so no PAIR_PATHS line, and in every seed (la7_c4 s1-s3, wb_r1) the router laid U201-R (the input
    # termination's VT node: pins 1/4/5/8/13/14, R201/R202/C207 north) first, pin 5 west along y 56.05-56.3 and round
    # C203 at x 12.2 / y 54.6: C203.2 shut in (walled in 75-77 steps).  On F by plan: east out of the pad, 45 degrees
    # down to pin 6's row, into the pin along its axis (0.43 mm from pin 5's planned R stub, 0.5 mm from CLK_N's line)
    ("Net-(U201-CLK)", "C203", "2", [(0.30, 0.0), (1.28, 0.98), (2.17, 0.98)], 0.2, None, (13.76, 56.5, 13.86, 56.6),
     [_PL15, ("C203", "2", (11.59, 55.52, 11.69, 55.62)), ("U201", "6", (13.76, 56.5, 13.86, 56.6))]),
    # Net-(U104-IN1_N) (U104's unused IN1-, to its 1 k pull-down): the local-net stage laid IN1_P first and IN1_N was
    # walled at U104.4 (551 steps, every via spot on a B pad).  pl_tap15 stands R122 on F west of pin 4 (it was on B
    # under C133/C134's row); by plan west along pin 4's row into R122.1, whose pad stands 0.16 mm south of IN1_P's
    # west run from pin 3 (y 66.05), so IN1_P keeps its way to its via (la9c_t15, R122.1 at y 66.49: IN1_P shut in)
    ("Net-(U104-IN1_N)", "U104", "4", [(-0.40, 0.0), (-1.79, 0.09)], 0.2, None, (46.70, 66.59, 46.80, 66.69),
     [_PL15, ("R122", "1", (46.70, 66.59, 46.80, 66.69))]),
    # Net-(U104-IN1_P), its partner (U104.3 -> R121.1, still on B): with IN1_N's line under it the local-net stage left
    # IN1_P in pieces in la9c_g16 (REFBUF_SEL took the via spot west of the pins first).  Its la9c_fp14 route's start by
    # plan: west along pin 3's row, 45 degrees up past C1433.2 (0.30 mm) to a via at (45.70, 65.10), whence the router
    # joins R121.1 on In3 / B as it did there
    ("Net-(U104-IN1_P)", "U104", "3", [(-0.66, 0.0), (-1.74, -0.05), (-2.64, -0.95), (-2.84, -0.95)], 0.15, SMALL_VIA,
     (45.65, 65.05, 45.75, 65.15), [_PL15, ("R122", "1", (46.70, 66.59, 46.80, 66.69))], [_R121F]),
    # (pod agent 23, E12, 2026-12-18) with R121 on F north-west of pin 3 (over U1405's south-west corner; R121.1 at
    # (46.56, 65.37)), IN1_P stays on F: west out of pin 3, 45 degrees up clear of REFBUF_SEL's pad (0.28 mm) and north
    # of U1405.14's +3V3_RF via spot (47.25, 65.95), into R121.1; no via, and the B leg and the In3 hop it needed are gone
    ("Net-(U104-IN1_P)", "U104", "3", [(-0.44, 0.0), (-1.12, -0.68), (-1.98, -0.68)], 0.15, None,
     (46.50, 65.32, 46.62, 65.42), [_PL15, _R121F]),
    # DLY_IN_N at U105.5 (the delay chip's IN-, bottom; its 49.9 ohm R151 to VBB stands 4.8 mm east, below R150's row):
    # the router laid DLY_VBB (pin 6 -> C152.2 -> between R150 and R151 -> R151.2) first and walled pin 5 in (la7_c4,
    # wb_r1, la9c_fp14: 65 steps, its pair's only wall left in fp14).  On B by plan: out of pin 5 along its axis, east
    # 0.26 mm under R150's pads and 0.37 over C152's, then 45 degrees into R151.1; VBB keeps pin 6 -> C152 -> R151 south
    # of it and reaches R150.2 (north of it) by a via.  OFF by default (DRONECHIRP_CLU_DLYIN=1 lays it): in la9c_fp16 the
    # U105 end joined, but the pair then failed at its clock-column end (C150.2 / C151.2, F pockets 203 / 484 steps:
    # +3V3_RF, CPout, +3V3_PLL's planned track, RFOUTB_N), DLY_IN_P with it, and DLY_VBB crossed over on F round R506,
    # walling Net-(U501C--) at R506.1; the C150/C151 end has to be opened first
    ("DLY_IN_N", "U105", "5", [(0.68, 0.0), (0.75, 0.07), (4.18, 0.07), (4.81, 0.70)], 0.15, None,
     (47.2, 124.4, 47.3, 124.5), [_PL15, ("R151", "1", (47.2, 124.4, 47.3, 124.5)), ("R150", "2", (46.02, 123.2, 46.12, 123.3)),
                                  ("C152", "2", (45.01, 124.45, 45.11, 124.55))])
    if os.environ.get("DRONECHIRP_CLU_DLYIN", "0") == "1" else None,
    # (G1_INJN at R814.1, looked at and left out: west of the pad, the only side open on F, a via needs 0.4 mm from
    # R814.1 (F) and R1406's pads (B, under R813/R814), 1.2 mm from Q2's In2 corner (42.38, 60.40) and 0.15 mm from
    # +2V5_SMP's U1401 feed (its via (41.60, 59.78) and 0.8 mm In2 run, laid by the power stage): no spot meets all four.
    # It wants R1406 / the +2V5_SMP feed re-planned with it: docs/HANDOFF_ROUTING.md 16.c)
] if CLU_ON else []
CLU_ESC = [e for e in CLU_ESC if e]
# (clusters helper) CLU_LINES: runs on any layer between copper the plans above already laid (laid after DENSE_LATE, so
# their vias stand), each (net, layer, points, widths to try, [(ref, pin, box) pads that must stand there]); exactly
# clear (w/2 + 0.16 mm of other nets' copper) and off the grid's keep-outs, else not laid and named.
CLU_LINES = [
    # SQ_N between HOPS_ESC's two vias (under R107.1 (34.92, 83.10), above U101.10 (41.10, 82.40)): the hops helper's
    # trial joined it on In2 alone, but in a full pass the In2 room there goes to other nets first (la9c_fp14: walled
    # in 3351 steps from R107.1).  In2 east along y 83.10 (0.28 mm from the GND via (36.80, 83.70)), 45 degrees up into
    # the U101 via
    ("SQ_N", 1, [(34.92, 83.10), (40.40, 83.10), (41.10, 82.40)], (0.2, 0.15),
     [_PL15, _PL12, ("R107", "1", (34.87, 82.30, 34.97, 82.40)), ("U101", "10", (41.12, 84.00, 41.22, 84.10))]),
] if CLU_ON else []
# (clusters helper) ground return vias for the fast vias CLU_LINES makes whole (launch_check --return-vias: a GND via
# within 1.0 mm of every fast-net via; SQ_N's two HOPS_ESC vias were dangling, so tidied away, before CLU_LINES joined
# them, and are SQ_P/SQ_N pair vias since): (x, y, size, pads that must stand where pl_tap15 stands them).  Spots from
# a clearance search on la9c_g16's planned copper (0.63 / 0.50 mm from the two vias)
_SQN = [_PL15, _PL12, ("R107", "1", (34.87, 82.30, 34.97, 82.40)), ("U101", "10", (41.12, 84.00, 41.22, 84.10))]
CLU_GND = [(34.25, 83.00, RT.VIA, _SQN), (41.12, 81.88, SMALL_VIA, _SQN)] if CLU_ON else []
DENSE_LATE = os.environ.get("DRONECHIRP_DENSE_LATE", "1") == "1"


def clu_gnd(R, pads):
    """(clusters helper) CLU_GND's ground vias where their placement stands the pads and the spot is exactly clear."""
    n = 0
    for x, y, size, req in CLU_GND:
        off = [k for k in req if not ((k[0], k[1]) in pads.xy and k[2][0] <= pads.xy[(k[0], k[1])][0] <= k[2][2] and
                                      k[2][1] <= pads.xy[(k[0], k[1])][1] <= k[2][3])]
        if off:
            continue
        if any(R.items[i].what == "via" and R.items[i].seg and abs(R.items[i].seg[1] - x) < 0.01 and
               abs(R.items[i].seg[2] - y) < 0.01 for i in R.by_net.get("GND", [])):
            continue                               # laid already (a lane table's "pre")
        box = (x - 1.5, y - 1.5, x + 1.5, y + 1.5)
        copper = {L: local_copper(R, L, box) for L in range(RR.NL)}
        if not _via_free(R, copper, "GND", x, y, r=size[0] / 2):
            print("   CLU GND VIA REFUSED (%.2f, %.2f)" % (x, y), flush=True)
            continue
        R.via("GND", x, y, size=size)
        n += 1
    return n


def clu_lines(R, pads, only=None):
    """(clusters helper) CLU_LINES where their placement stands their pads and the run is exactly clear; returns how many.
    only: the nets (short names) to lay now (a lane table's "pre")."""
    n = 0
    for net_s, L, pts, widths, req in CLU_LINES:
        if only is not None and net_s not in only:
            continue
        off = [k for k in req if not ((k[0], k[1]) in pads.xy and k[2][0] <= pads.xy[(k[0], k[1])][0] <= k[2][2] and
                                      k[2][1] <= pads.xy[(k[0], k[1])][1] <= k[2][3])]
        if off:
            print("   CLU LINE %s: not laid, %s not where pl_tap15 stands it" % (net_s, " ".join("%s.%s" % k[:2] for k in off)),
                  flush=True)
            continue
        full = [k for k in R.by_net if k.split("/")[-1] == net_s]
        if not full:
            print("   CLU LINE %s: no such net" % net_s, flush=True)
            continue
        net = full[0]
        if not R.unrouted(net):
            continue
        box = (min(p[0] for p in pts) - 1.5, min(p[1] for p in pts) - 1.5, max(p[0] for p in pts) + 1.5,
               max(p[1] for p in pts) + 1.5)
        copper = local_copper(R, L, box)
        done, why = None, []
        for w in widths:
            why = []
            if all(_clear_of(copper, net, a, b, w / 2 + 0.1599, why) and _keep_free(R, L, a, b)
                   for a, b in zip(pts, pts[1:])):
                done = w
                break
        if done is None:
            print("   CLU LINE REFUSED: %s on %s: %s" % (net_s, RR.LAYERS[L], ", ".join(sorted(set(why))) or "a keep-out"),
                  flush=True)
            continue
        for a, b in zip(pts, pts[1:]):
            R.track(net, L, a, b, done)
        n += 1
        print("   CLU LINE %s: %d segments on %s at %.2f mm, %s" % (net_s, len(pts) - 1, RR.LAYERS[L], done,
              "whole" if not R.unrouted(net) else "still in %d pieces" % (R.unrouted(net) + 1)), flush=True)
    return n


# (Layout agent 10, 2026-11-27) the 8-layer clusters' planned copper lives in gen/clu8.py (ESC, LINES, GND: CLU_ESC's,
# CLU_LINES' and CLU_GND's formats), each entry keyed on its own placement as theirs are; added on 8 layers with
# DRONECHIRP_CLU8 (default 1)
if ST.L8 and CLU_ON and os.environ.get("DRONECHIRP_CLU8", "1") == "1":
    try:
        import clu8 as _C8
    except ImportError:
        _C8 = None
    if _C8 is not None:
        CLU_ESC = CLU_ESC + [e for e in getattr(_C8, "ESC", []) if e]
        CLU_LINES = CLU_LINES + list(getattr(_C8, "LINES", []))
        CLU_GND = CLU_GND + list(getattr(_C8, "GND", []))


def _dense_on():
    return (DENSE_ESC if os.environ.get("DRONECHIRP_DENSE", "1") == "1" else []) + \
        (DENSE2_ESC if os.environ.get("DRONECHIRP_DENSE2", "1") == "1" else []) + \
        ([c for c in CCOL_ESC if c] if os.environ.get("DRONECHIRP_CCOL", "1") == "1" else []) + HOPS_ESC + CLU_ESC


_DENSE_VIA_NETS = {e[0] for e in DENSE_ESC + DENSE2_ESC + [c for c in CCOL_ESC if c] + HOPS_ESC + CLU_ESC if e[5]}
WALL_ESC_ON = os.environ.get("DRONECHIRP_WALL_ESC", "1") == "1"
WALL_ESC = [
    # VIN_EN at R1304.1: boxed on F by VIN_F's planned PIN_PATH (north and east), R1304.2 (west) and VIN_OV's loop
    # (south); with the path moved up (VINF_UP) a 0.3 mm via 0.73 mm above the pad, in the lane R1303.2 joins along
    ("VIN_EN", "R1304", "1", [(0.0, -0.73)], 0.2, SMALL_VIA),
    # (Every via stands 0.4 mm or more from any pad's edge: the grid's novia ring round pads, VIA[0]/2 + CLEAR, refused
    # the first try's vias abutting their pads, wall_b1.  G1_VT at U810.4/5 and USB_DM_F at U1202.7 have no such spot:
    # CLAUDE_CODE_CHAT.md, the walled-nets helper's entries)
    # TRIG_J at R1437.2: R1437 stands on the slot bridge with D301-A1's fenced line; TRIG_Y1 comes down the bridge's one
    # free lane to R1437.1, a fence via (66.85, 142.34) shuts the pad's north side: a via 0.4 mm north of the pad, only
    # where pl_tap6 stands R1437 0.4 mm south (build/la7/walls/make_pl_tap6.py), 0.7 mm from that fence via
    ("TRIG_J", "R1437", "2", [(0.0, -0.67)], 0.15, SMALL_VIA, (66.5, 143.0, 67.0, 143.3)),
    # ISNS_GNSS at U411.2, the GNSS rail's monitor on the bottom: the +3V3 power hop's 1.5 mm B.Cu run passed 0.18 mm from
    # the pin row, as the pin halo skipped ISNS_* pins.  This via alone (wall_b2) joined it but pushed that run under
    # U1310 (ISNS_5V_BUCK walled at U1310.15); the monitors' halo (MON_HALO) alone moved the run off the pins but left
    # +2V8_GNSS's line along the pin ends (wall_b3).  Both together (wall_b4) walled ISNS_5V_BUCK at U1310.15 and
    # Net-(U406-FB_PG) again: the via stays out (DRONECHIRP_WALL_ISNS_GNSS=1 lays it), for the power helper
    ("ISNS_GNSS", "U411", "2", [(-0.94, 0.0)], 0.15, SMALL_VIA)
    if os.environ.get("DRONECHIRP_WALL_ISNS_GNSS", "0") == "1" else None,
    # (ISNS_5V_BUCK at U1303.9 has no spot either: C1314.1's and pin 10's novia rings leave none that does not stand in
    # B5_RT's way out of pin 10)
    # SPI_SCK at U102.16 (the PLL): its fan-out line (U102's pattern, to (45.59, 74.27)) gets no via, as +2V5_SMP's 1.5 mm
    # B.Cu power hop runs under its end and In2 is poured; the fan line's path and a via 0.43 mm short of C151.1, laid
    # before the power stage (the hop is laid at 0.8 mm and widened where there is room)
    ("SPI_SCK", "U102", "16", [(1.482, 0.0), (2.612, -0.46)], 0.15, SMALL_VIA),
    # USB_DM_F at U1202.7: between FT_REF's and USB_DP_F's fan-out lines, In3 poured, no via spot: U1201.6 (bottom) stood
    # 0.25 mm too near the one spot straight out of the pin.  pl_tap7 stands U1201 0.25 mm north
    # (build/la7/walls/make_pl_tap7.py's first version): a via 0.45 mm past the pin's end, 0.45 mm short of U1201.6.  It
    # joined USB_DM_F in wall_b3/b4, but took a slot of U1202's fan-out pattern: the row's west fan vias shifted, R1204's
    # +3V3 via went under J1201.A9 and VBUS (whole before) was walled in.  Out by default (DRONECHIRP_WALL_USB_DM=1, with
    # U1201 0.25 mm north, lays it); the fix wants U1202's fan pattern to keep R1204's via spot
    ("USB_DM_F", "U1202", "7", [(0.0, -1.225)], 0.15, SMALL_VIA, (44.6, -68.2, 44.9, -68.0))
    if os.environ.get("DRONECHIRP_WALL_USB_DM", "0") == "1" else None,
] + [e for e in _dense_on() if not (DENSE_LATE and e[0] in _DENSE_VIA_NETS)]
# (dense-areas helper) the escapes with a via laid after the power stages (DRONECHIRP_DENSE_LATE, default 1): laid
# before them (dense_t2/t3) the power hops took other ways (+2V5_SMP's to U1401, +3V3_DLY's 120 mm hop, +3V3_RF's
# past U407) and walled nets far off (U407's eight pins, DLY_FTUNE, ADC_DECAP); laid after them (dense_t4) every hop
# is as on the baseline and a via takes its spot only if the hops left it free; the fan-outs and local nets go round
# it.  The plain lines (IN0_P's) stay early: they hold the room R119 used to.
# (an entry joins the late list when any entry of its net lays a via: USB_DM_F's bottom stub goes with its via)
DENSE_LATE_ESC = [e for e in _dense_on() if DENSE_LATE and e[0] in _DENSE_VIA_NETS]


def hops_gnd(R, pads):
    """(Layout agent 8, hops helper) HOPS_GND's ground vias, each where its placement stands its parts and exactly
    clear (_via_free); returns how many."""
    n = 0
    for x, y, size, req in HOPS_GND:
        off = [k for k in req if not ((k[0], k[1]) in pads.xy and k[2][0] <= pads.xy[(k[0], k[1])][0] <= k[2][2] and
                                      k[2][1] <= pads.xy[(k[0], k[1])][1] <= k[2][3])]
        if off:
            print("   HOPS GND VIA (%.2f, %.2f): not laid, %s not where pl_tap12 stands it" % (
                x, y, " ".join("%s.%s" % k[:2] for k in off)), flush=True)
            continue
        box = (x - 1.5, y - 1.5, x + 1.5, y + 1.5)
        copper = {L: local_copper(R, L, box) for L in range(RR.NL)}
        if not _via_free(R, copper, "GND", x, y, r=size[0] / 2):
            print("   HOPS GND VIA REFUSED (%.2f, %.2f)" % (x, y), flush=True)
            continue
        R.via("GND", x, y, size=size)
        n += 1
    return n


def wall_escapes(R, pads, entries=None):
    n = 0
    for e in ((WALL_ESC if entries is None else entries) if WALL_ESC_ON else []):
        if e is None:
            continue
        short, ref, num, offs, w, vs = e[:6]
        key = (ref, num)
        net = pads.net.get(key)
        if key not in pads.xy or not net or net.split("/")[-1] != short:
            print("   WALL ESCAPE REFUSED: %s.%s is not on %s" % (ref, num, short), flush=True)
            continue
        if not R.unrouted(net):
            continue
        x, y = pads.xy[key]
        pts = [(x, y)] + [(round(x + dx, 3), round(y + dy, 3)) for dx, dy in offs]
        if len(e) > 6 and not (e[6][0] <= pts[-1][0] <= e[6][2] and e[6][1] <= pts[-1][1] <= e[6][3]):
            print("   WALL ESCAPE %s.%s (%s): not laid, its end (%.2f, %.2f) is outside its guard box (the placement it "
                  "was made for)" % (ref, num, short, pts[-1][0], pts[-1][1]), flush=True)
            continue
        off = [k for k in (e[7] if len(e) > 7 else []) if not ((k[0], k[1]) in pads.xy and
               k[2][0] <= pads.xy[(k[0], k[1])][0] <= k[2][2] and k[2][1] <= pads.xy[(k[0], k[1])][1] <= k[2][3])]
        if off:                                   # (dense-areas helper: the placement it was made for, by its parts)
            print("   WALL ESCAPE %s.%s (%s): not laid, %s not where the entry's placement stands it" % (
                ref, num, short, " ".join("%s.%s" % k[:2] for k in off)), flush=True)
            continue
        # (Layout agent 8, hops helper) a 9th field: pads that, all standing in their boxes, mark a placement the entry
        # is not for (a later variant takes its place there); nothing is printed, as for a placement before its own
        unl = e[8] if len(e) > 8 else []
        if unl and all((k[0], k[1]) in pads.xy and k[2][0] <= pads.xy[(k[0], k[1])][0] <= k[2][2] and
                       k[2][1] <= pads.xy[(k[0], k[1])][1] <= k[2][3] for k in unl):
            continue
        L0 = pads.layer.get(ref, 0)
        box = (min(p[0] for p in pts) - 1.5, min(p[1] for p in pts) - 1.5, max(p[0] for p in pts) + 1.5,
               max(p[1] for p in pts) + 1.5)
        copper = {L: local_copper(R, L, box) for L in range(RR.NL)}
        why = []
        ok = all(_clear_of(copper[L0], net, a, b, w / 2 + 0.1599, why) and _keep_free(R, L0, a, b)
                 for a, b in zip(pts, pts[1:]))
        if ok and vs and not _via_free(R, copper, net, *pts[-1], r=vs[0] / 2):
            ok = False
            why.append("the via spot")
        if not ok:
            print("   WALL ESCAPE REFUSED: %s.%s (%s): %s" % (ref, num, short, ", ".join(sorted(set(why))) or "a keep-out"),
                  flush=True)
            continue
        for a, b in zip(pts, pts[1:]):
            R.track(net, L0, a, b, w)
        if vs:
            R.via(net, *pts[-1], size=vs)
        n += 1
        print("   WALL ESCAPE %s.%s (%s): %d segments%s, end (%.2f, %.2f)" % (
            ref, num, short, len(pts) - 1, " and a %.2f mm via" % vs[0] if vs else "", pts[-1][0], pts[-1][1]), flush=True)
    return n


def row_pad_vias(R, pads, chip="U501", reach=6.5):
    """The heater op-amp's two rows of top-side passives (gen/placement.opamp_parts): each part's pad on a signal net
    still in pieces, on the row's far side from the chip (both pads of a part lying along the row), gets a 0.75 mm stub
    straight away from the chip and a via, before the rows' own short lines are routed (2026-11-24: those had walled in
    the lower pads, and U501A--, C501-Pad1 and C506-Pad2 were unjoined in every route).  Parts within `reach` of the
    chip's centre across the rows and over its pins along them; laid where exactly clear; returns how many."""
    cx, cy = pads.centre.get(chip, (0, 0))
    nets = {n for k, n in pads.net.items() if k[0] == chip and n and net_kind(pads, n) == "sig"}
    refs = sorted({r for n in nets for r, _ in pads.of.get(n, []) if r != chip and r[0] in "RC"
                   and len([k for k in pads.xy if k[0] == r]) == 2 and pads.layer.get(r, 0) == 0})
    n = 0
    for ref in refs:
        keys = [k for k in pads.xy if k[0] == ref]
        if any(abs(pads.xy[k][0] - cx) > 5.0 or abs(pads.xy[k][1] - cy) > reach for k in keys):
            continue
        ys = [pads.xy[k][1] for k in keys]
        flat = abs(ys[0] - ys[1]) < 0.05
        side = 1.0 if sum(ys) / 2 > cy else -1.0
        far = keys if flat else [max(keys, key=lambda k: side * pads.xy[k][1])]
        for k in far:
            x, y = pads.xy[k]
            net = pads.net.get(k)
            if not net or net_kind(pads, net) != "sig" or not R.unrouted(net):
                continue
            q = (x, y + side * 0.75)
            box = (x - 1.5, min(y, q[1]) - 1.5, x + 1.5, max(y, q[1]) + 1.5)
            copper = {L: local_copper(R, L, box) for L in range(RR.NL)}
            why = []
            line_ok = _clear_of(copper[0], net, (x, y), q, 0.1 + 0.1499, why)
            if line_ok and _via_free(R, copper, net, *q):
                R.track(net, 0, (x, y), q, 0.2)
                R.via(net, *q)
                n += 1
            else:
                print("   ROW VIA REFUSED: %s.%s at (%.2f, %.2f): %s" % (k[0], k[1], q[0], q[1],
                      ", ".join(sorted(set(why))) or "the via spot"))
    print("   %s's rows: %d far pads given a via" % (chip, n), flush=True)
    return n


# the heater op-amp's + inputs (TLV9064 pins 3, 5, 10, 12: each section's innermost pin) take their parts on the bottom,
# under the chip (gen/placement.opamp_parts): a stub from the pin inward and a via under the body this far from its
# centre, then a bottom-layer stub to the 4.7 k straight below
OPAMP_PLUS = ("U501", ("3", "5", "10", "12"), 0.9)
# chips left out of the planned fan-out: the heater op-amp's pins all lead by plan (2026-11-25: its + inputs by
# plus_vias, its outputs and inverting inputs straight onto the 1 nF under them, whose far pads row_pad_vias gives
# vias, its +3V3 onto C514); fanned out, its vias landed on those parts' far side and left them none
NO_FAN = ("U501",)


def plus_vias(R, pads):
    chip, pins, dy = OPAMP_PLUS
    cx, cy = pads.centre.get(chip, (0, 0))
    n = 0
    for p in pins:
        if (chip, p) not in pads.xy:
            continue
        x, y = pads.xy[(chip, p)]
        net = pads.net.get((chip, p))
        if not net or not R.unrouted(net):
            continue
        q = (x, cy + (dy if y > cy else -dy))
        below = [xy for k, xy in pads.xy.items() if pads.net.get(k) == net and k[0] != chip and pads.layer.get(k[0], 0)]
        t = min(below, key=lambda xy: math.hypot(xy[0] - q[0], xy[1] - q[1])) if below else None
        box = (x - 2.0, min(y, q[1], t[1] if t else y) - 1.5, x + 2.0, max(y, q[1], t[1] if t else y) + 1.5)
        copper = {L: local_copper(R, L, box) for L in range(RR.NL)}
        why = []
        ok = _clear_of(copper[0], net, (x, y), q, 0.1 + 0.1499, why) and _via_free(R, copper, net, *q)
        if ok and t and abs(t[0] - q[0]) < 0.05:
            ok = _clear_of(copper[3], net, q, t, 0.1 + 0.1499, why)
        if ok:
            R.track(net, 0, (x, y), q, 0.2)
            R.via(net, *q)
            if t and abs(t[0] - q[0]) < 0.05:
                R.track(net, 3, q, t, 0.2)
            n += 1
        else:
            print("   PLUS VIA REFUSED: %s.%s at (%.2f, %.2f): %s" % (chip, p, q[0], q[1], ", ".join(sorted(set(why))) or "the via spot"))
    print("   %s's + inputs: %d taken under the body to the bottom" % (chip, n), flush=True)
    return n


def bank_windows(R, pads, keep0, novia0):
    """Rev B: the longer rows took in parts that are not the rows' own (the TMP1075s and their capacitors, the band
    drivers U208/U308 and their resistors and capacitors, U206/U306 in SW1's jogs: three-digit references, the rows'
    own having four).  PL.BANK_KEEP walled each one's pins in: no top-layer track and no via within the rows, so
    their +3V3, SNS_SDA/SCL and BAND_* lines failed in every rev B route.  Each gets a window 1.2 mm round its pads
    where the keepout does not apply (keep0, novia0: layer 0's keepout and the via ban as they were before it).  A
    window is a pocket that leads nowhere but down, so no other net is let through a row on the top layer."""
    import re
    refs = {}
    for (ref, num), (x, y) in pads.xy.items():
        m = re.match(r"[A-Z]+(\d+)$", ref)
        if not m or len(m.group(1)) > 3 or (ref[0] == "U" and ref[2:] in ("06", "07")):
            continue                                  # the rows' own (four digits) and their switches (U?06, U?07)
        if any(x0 <= x <= x1 and y0 <= y <= y1 for (x0, y0, x1, y1) in PL.BANK_KEEP):
            refs.setdefault(ref, []).append((x, y))
    g = R.g
    for ref, pts in sorted(refs.items()):
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        i0, j0 = g.cell(min(xs) - 1.2, min(ys) - 1.2)
        i1, j1 = g.cell(max(xs) + 1.2, max(ys) + 1.2)
        for j in range(max(0, j0), min(g.ny - 1, j1) + 1):
            for i in range(max(0, i0), min(g.nx - 1, i1) + 1):
                k = j * g.nx + i
                g.keep[0][k] = keep0[k]
                g.novia[k] = novia0[k]
    print("   row keepout windows: %s" % " ".join(sorted(refs)), flush=True)


ESCAPE_CHIPS = ("U407",) if os.environ.get("DRONECHIRP_ESCAPE", "1") == "1" else ()


def escapes(R, pads, ref, out=3.0, width=SIG_W):
    """Rev B (2026-11-24): each signal pin's fan-out via of the pMCU gets a short line of its own on In2 or B.Cu,
    straight out past the via rows to a line `out` mm beyond the pins on its side, before any net is routed: the inner
    via row's first, so the outer row's vias do not box them in.  In the first rev B routes the pMCU's own early lines
    (and the rails past it) ran between and beside its two staggered via rows, and a dozen of its pins were walled in
    at their vias (100 to 300 cells each), every route.  The router then starts each net from its line's end."""
    xs = [xy for (r, num), xy in pads.xy.items() if r == ref]
    x0, x1 = min(p[0] for p in xs), max(p[0] for p in xs)
    y0, y1 = min(p[1] for p in xs), max(p[1] for p in xs)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    X0, X1, Y0, Y1 = x0 - out, x1 + out, y0 - out, y1 + out
    g = R.g
    i0, j0 = g.cell(X0, Y0)
    i1, j1 = g.cell(X1, Y1)
    i0, j0, i1, j1 = max(0, i0), max(0, j0), min(g.nx - 1, i1), min(g.ny - 1, j1)
    goals = {"E": [(i1, j) for j in range(j0, j1 + 1)], "W": [(i0, j) for j in range(j0, j1 + 1)],
             "S": [(i, j1) for i in range(i0, i1 + 1)], "N": [(i, j0) for i in range(i0, i1 + 1)]}
    jobs = []
    for (r, num), (px, py) in sorted(pads.xy.items()):
        if r != ref:
            continue
        net = pads.net.get((r, num))
        if not net or net not in R.by_net or net_kind(pads, net) != "sig" or not R.unrouted(net):
            continue
        dx, dy = px - cx, py - cy
        side = ("E" if dx > 0 else "W") if abs(dx) > abs(dy) else ("S" if dy > 0 else "N")
        tag = "%s.%s" % (r, num)
        grp = next((gr for gr in R.groups(net) if any(R.items[i].what == tag for i in gr)), None)
        if grp is None:
            continue
        if not R.cells_of(grp, (1, 2), inner=True):
            continue                                  # not fanned out
        starts = R.cells_of(grp, (1, 2), inner=True)
        depth = min(abs(g.pos(k)[0] - px) if side in "EW" else abs(g.pos(k)[1] - py) for _, k in starts)
        jobs.append((depth, net, side, grp))
    n = 0
    cls = RR.width_class(width)
    # not under the chip: the first try ran some lines under it to the far side, across the others' way out
    ci0, cj0 = g.cell(x0 + 0.6, y0 + 0.6)
    ci1, cj1 = g.cell(x1 - 0.6, y1 - 0.6)
    under = [j * g.nx + i for j in range(cj0, cj1 + 1) for i in range(ci0, ci1 + 1)]
    saved = {L: [g.keep[L][k] for k in under] for L in (1, 2)}
    for L in (1, 2):
        for k in under:
            g.keep[L][k] = 1
    for depth, net, side, grp in sorted(jobs, key=lambda j: j[0]):
        # In2 first: on B.Cu the lines fenced in the heater resistor under the pMCU's west side (R521) and the heater
        # lines to it (the second try with escapes); B.Cu only where In2 has no way out
        path = None
        R.lift(net)
        try:
            # the start in the via's own copper and the goal line's cells clear of every other net (the search may
            # enter any goal cell: routing.fit_cells)
            starts = R.fit_cells(grp, (1, 2), cls)
            goal = {(L, j * g.nx + i) for (i, j) in goals[side] for L in (1, 2) if not g.g[(L, cls)][j * g.nx + i]}
            for layers in ((1,), (1, 2)):
                path = g.route({s for s in starts if s[0] in layers}, goal, cls, layers=layers, allow_via=False,
                               max_pop=40000, bbox=(i0, j0, i1, j1), layer_cost={1: 1.0, 2: 1.5}, own=R.nid(net))
                if path:
                    break
        finally:
            R.drop(net)
        if path and len(path) > 1:
            R.lay(net, path, width)
            n += 1
    for L in (1, 2):
        for k, v in zip(under, saved[L]):
            g.keep[L][k] = v
    print("   %s: %d of %d fan-out vias given an escape line" % (ref, n, len(jobs)), flush=True)
    return n


# ---------------------------------------------------------------------------------------------
# (the pair-skew helper, 2026-11-26) Differential pairs routed as pairs: the pod's ROUTE_PAIRS block (its gen/routes.py,
# with router.HUG and route(hug=...)), for docs/HANDOFF_ROUTING.md 8.6c and SIMULATION_PLAN.md section 5: both legs of a
# pair on the same layer class with the same via count, matched in delay after (gen/tune.py, sim/pair_skew.py).  With
# DRONECHIRP_ROUTE_PAIRS=1, before anything else the router lays (autoroute; and TRIAL=@bga's bb pass), each pair's
# first leg goes on the pair's layers, then the other is drawn along it (a step at the pair's pitch beside the first
# leg's copper costs router.HUG of its usual), so they run side by side where there is room.  A leg the plan laid whole
# goes first (the other follows it); else P first, and if either is left in pieces, N first, the better of the two kept.
# A pair left in pieces both ways is finished by the router's own passes later (its kind's widths and layers).
# Entries: (P net, N net, layers, layer costs, widths); the router's layers: 0 F, 1 In2, 2 B, 3 In3.
ROUTE_PAIRS_MODE = os.environ.get("DRONECHIRP_ROUTE_PAIRS", "in2")   # (layout agent 7: "in2" = IN2_FIRST's pairs only,
#                                                                      Q0/Q2/CLK_SM, their second leg in pair_corridor)
ROUTE_PAIRS_ON = ROUTE_PAIRS_MODE in ("1", "in2")
PAIR_OUTER = {0: 1.0, 2: 1.15}                    # F.Cu and B.Cu only, F first: the DCU lanes, the long clock legs
PAIR_BOT = {0: 1.15, 2: 1.0}                      # B.Cu first: the delay line's legs (U105 on the bottom)
PAIR_IN2 = {0: 4.0, 1: 1.0}                       # the TX clocks Q0/Q2: In2 across the sampler row, F at the ends
PAIR_IN2_B = {0: 4.0, 1: 1.0, 2: 4.0}             # CLK_SM: In2 down the centre column, its planned ends F and B
# (Layout agent 8, hops helper, 2026-11-27) U104's OUT0 pair also on In2/In3 (DRONECHIRP_OUT0_INNER, at 1.6 x F's step
# cost, as the In2 lines' COSTASLINK_IN2_COST), keyed: only where pl_tap12's mark stands (pair_layers): east of
# U104.9/10 the outer layers are fenced by J106 (THT), +5V_HEAT's B trunk and U104.11/12's own OUT1 pair; its planned
# escape (HOPS_ESC) ends on two vias.  The P29 zones still bind.
OUT0_INNER = os.environ.get("DRONECHIRP_OUT0_INNER", "0") == "1"
PAIR_OUT0 = {0: 1.0, 2: 1.15, 1: 1.6, 3: 1.6}
# (Layout agent 10, 2026-11-27; the clusters helper's proposal) on 8 layers the clock column's long pairs walled at both
# ends (DLY_OUT, U104's OUT1 and OUT3, REF_MON) may run on In5 too, a GND-referenced stripline under In3 and In4 (In4
# an AC ground), its legs 0.12 / 0.15 (PAIR_W_LAYERS), In5 as cheap as F: the coupled pass finds the jogging way
PAIR_L8 = {0: 1.0, 2: 1.15, 3: 1.0}


def pair_layers(R, p, layers, cost):
    """A ROUTE_PAIRS entry's layers and costs on this placement: OUT0's In2/In3 too with OUT0_INNER on pl_tap12."""
    if OUT0_INNER and p == "Net-(U104-OUT0_P)":
        k = R.pads.xy.get(_PL12[:2])
        b = _PL12[2]
        if k is not None and b[0] <= k[0] <= b[2] and b[1] <= k[1] <= b[3]:
            return (0, 1, 2, 3), PAIR_OUT0
    return layers, cost
PAIR_W = (BB_W, SIG_W)
PAIR_W_IN2 = (RVB.W_RF_IN2, BB_W, SIG_W)          # IN2_FIRST's widths: In2's 50 ohm line first (in2_routed after)
PAIR_POP = 3 * 400000                             # (autoroute's bb budget: REFCLK runs ~70 mm, RX2 ~110 mm)
# the pairs the router lays in the plan as it stands (a planned build, build/trials/gate_tp: every hop of these is left
# to the router; the rest of each leg, its escapes and short hops, is planned copper)
ROUTE_PAIRS = [
    ("Net-(U103-Q0)", "Net-(U103-Q0_N)", (0, 1), PAIR_IN2, PAIR_W_IN2),
    ("Net-(U103-Q2)", "Net-(U103-Q2_N)", (0, 1), PAIR_IN2, PAIR_W_IN2),
    ("CLK_SM_P", "CLK_SM_N", (0, 1, 2), PAIR_IN2_B, PAIR_W_IN2),
    ("DLY_IN_P", "DLY_IN_N", (0, 2), PAIR_BOT, PAIR_W),             # C150/C151 to U105 IN
    ("DLY_OUT_P", "DLY_OUT_N", (0, 2, 3) if ST.L8 else (0, 2), PAIR_L8 if ST.L8 else PAIR_BOT, PAIR_W),   # U105 Q to C130/C131
    ("Net-(U104-OUT0_P)", "Net-(U104-OUT0_N)", (0, 2), PAIR_OUTER, PAIR_W),   # U104 to the blocks by the FPGA
    ("REFCLK_P", "REFCLK_N", (0, 2), PAIR_OUTER, PAIR_W),
    ("Net-(U104-OUT3_P)", "Net-(U104-OUT3_N)", (0, 2, 3) if ST.L8 else (0, 2), PAIR_L8 if ST.L8 else PAIR_OUTER, PAIR_W),
    ("REFCLK1_P", "REFCLK1_N", (0, 2), PAIR_OUTER, PAIR_W),
    ("Net-(U104-OUT1_P)", "Net-(U104-OUT1_N)", (0, 2, 3) if ST.L8 else (0, 2), PAIR_L8 if ST.L8 else PAIR_OUTER, PAIR_W),
    ("P2C_CLK_P", "P2C_CLK_N", (0, 2), PAIR_OUTER, PAIR_W),
    ("REF_MON_P", "REF_MON_N", (0, 2, 3) if ST.L8 else (0, 2), PAIR_L8 if ST.L8 else PAIR_OUTER, PAIR_W),   # C1425/C1426 (bottom, by U101) to L20/M20
    ("TX0_P", "TX0_N", (0, 2), PAIR_OUTER, PAIR_W),
    ("TX1_P", "TX1_N", (0, 2), PAIR_OUTER, PAIR_W),
    ("TX2_P", "TX2_N", (0, 2), PAIR_OUTER, PAIR_W),
    ("G0_MUX_P", "G0_MUX_N", (0, 2), PAIR_OUTER, PAIR_W),           # mux U711 A0 to C734/C735 by the FPGA
    ("RX0_P", "RX0_N", (0, 2), PAIR_OUTER, PAIR_W),
    ("G1_MUX_P", "G1_MUX_N", (0, 2), PAIR_OUTER, PAIR_W),
    ("RX1_P", "RX1_N", (0, 2), PAIR_OUTER, PAIR_W),
    ("RX2_P", "RX2_N", (0, 2), PAIR_OUTER, PAIR_W),                 # C1423/C1424 (bottom, by U1403) to Y14/Y15
    ("Net-(C208-Pad2)", "Net-(C210-Pad2)", (0, 2), PAIR_OUTER, PAIR_W),   # the loopback taps' R205/R206 to C208/C210
    ("LOOP0_P", "LOOP0_N", (0, 2), PAIR_OUTER, PAIR_W),
    ("Net-(C308-Pad2)", "Net-(C310-Pad2)", (0, 2), PAIR_OUTER, PAIR_W),
    ("LOOP1_P", "LOOP1_N", (0, 2), PAIR_OUTER, PAIR_W),
    ("INJ0_P", "INJ0_N", (0, 2), PAIR_OUTER, PAIR_W),               # R284/R285 to C725/C726
    ("G0_INJP", "G0_INJN", (0, 2), PAIR_OUTER, PAIR_W),             # C725/C726 to R713/R714
    ("INJ1_P", "INJ1_N", (0, 2), PAIR_OUTER, PAIR_W),
    ("G1_INJP", "G1_INJN", (0, 2), PAIR_OUTER, PAIR_W),
]
# (layout agent 4) the pair legs local_first leaves to the baseband pass: only the loopbacks, where it failed (CLAUDE_PCB.md
# 46: apply a routing fix only where the failure is)
PAIR_LEGS = {"LOOP0_P", "LOOP0_N", "LOOP1_P", "LOOP1_N"}
# (layout agent 7) pairs whose legs the first pass keeps on their ROUTE_PAIRS layers (one layer class, so pair_skew's
# eps_eff corners track), with DRONECHIRP_ROUTE_PAIRS off: the loop lines (U?12 B to U?11 B0)
PAIR_CLASS = tuple(x for x in os.environ.get("DRONECHIRP_PAIR_CLASS", "LOOP0,LOOP1").split(",") if x)
# pairs gen/revb_plan.py lays whole on F.Cu in the placements so far: skipped while both legs are whole, and where a
# placement leaves one leg to the router (gate_tp's log: "pair line left to the router: CLK -" and "B CLK -") it is
# drawn along its planned partner on F.Cu rather than routed alone on any layer
ROUTE_PAIRS += [(p, n, (0,), {0: 1.0}, PAIR_W) for p, n in (
    ("Net-(U102-RFoutAP)", "Net-(U102-RFoutAM)"), ("Net-(U103-CLK)", "Net-(U103-CLK_N)"),
    ("Net-(U201-CLK)", "Net-(U201-CLK_N)"), ("Net-(U301-CLK)", "Net-(U301-CLK_N)"), ("CLK_FO2_P", "CLK_FO2_N"),
    ("FO2_INP", "FO2_INN"), ("CLK_S0_P", "CLK_S0_N"), ("G0_CK", "G0_CKB"), ("CLK_S1_P", "CLK_S1_N"),
    ("G1_CK", "G1_CKB"), ("RFOUTB_P", "RFOUTB_N"), ("SQ_P", "SQ_N"), ("Net-(U102-OSCinP)", "Net-(U102-OSCinM)"),
    ("Net-(U201-D)", "Net-(U201-D_N)"), ("Net-(U301-D)", "Net-(U301-D_N)"), ("G0_Q", "G0_QB"), ("G1_Q", "G1_QB"))]
ROUTE_PAIRS += [(p, n, (2,), {2: 1.0}, PAIR_W) for p, n in (("SM_CK", "SM_CKB"), ("SM_Q", "SM_QB"))]   # (on the bottom)
PAIR_BAND = 0.13                                  # mm: the second leg's cheap band, from the closest the rules allow out


def pair_hug(R, p_net, w):
    """The grid states beside p_net's tracks and vias where a w-wide second leg runs at the pair's pitch."""
    g = R.g
    out = set()
    for i in R.by_net.get(p_net, []):
        it = R.items[i]
        if it.what == "dead" or not it.seg:
            continue
        if it.seg[0] == "via":
            _, x, y, d = it.seg                   # (d: the drill, which tells a 0.3/0.15 mm via from a 0.45)
            pad = RT.SMALL_VIA[0] if abs(d - RT.SMALL_VIA[1]) < 1e-6 else RT.VIA[0]
            r0 = pad / 2 + RR.CLEAR + w / 2
            ring = set(g._disc(x, y, r0 + PAIR_BAND)) - set(g._disc(x, y, r0 - 0.01))
            for L in range(RR.NL):
                out.update(L * g.n + k for k in ring)
            continue
        L, a, b, wp = it.seg
        r0 = wp / 2 + RR.CLEAR + w / 2
        sh = ("seg", a[0], a[1], b[0], b[1], 0.0)
        ring = set(g.shape_cells(sh, r0 + PAIR_BAND)) - set(g.shape_cells(sh, r0 - 0.01))
        out.update(L * g.n + k for k in ring)
    return out


# ---------------------------------------------------------------------------------------------
# (Layout agent 7's pair-router helper, 2026-11-26) DRONECHIRP_PAIR_ROUTER=pairs: the pod's coupled pair router
# (gen/pairs.py: one centreline, the legs offset from it, via pairs with a ground via outside each) lays every ROUTE_PAIRS
# pair with both legs in pieces, in the list's order, before route_pairs' old pass and every other net.  A pair it cannot
# lay coupled is left as it was for the old pass (route_pairs' "in2" pairs) or the passes by kind.  A coupled pair's spec
# has coupled= (P) and hug_of= (N), so negotiate holds both legs fixed and the old repair re-lays them coupled
# (route_power) and never rips them as walls (R.coupled_nets).  The In2 pairs (PAIR_W_IN2: Q0, Q2, CLK_SM) get 0.22 mm
# legs that keep the In2 rule from the copper already laid (pairs.in2_keep), then in2_routed.  Default off until measured.
PAIR_ROUTER = os.environ.get("DRONECHIRP_PAIR_ROUTER", "")
PAIR_ROUTER_S = float(os.environ.get("DRONECHIRP_PAIR_ROUTER_S", "240"))       # s: one pair's budget
PAIR_ROUTER_POP = int(os.environ.get("DRONECHIRP_PAIR_ROUTER_POP", "1200000"))  # one centreline search's steps
PAIR_GAP = 0.151                                  # the legs' gap (rf_lines.DIFF_GAP, and 1 um for nm rounding)
PAIR_GND_LO = 0.75                                # mm: a pair via's ground via no nearer any fast via (HANDOFF 13.1)
# the coupled pass's order (DRONECHIRP_PAIR_ORDER, P nets' short names; the rest after, in ROUTE_PAIRS' order): the pairs
# in pieces or over pair_skew's limit on la7_c1/s3 first, then the short ones, the long DCU lanes last (on the pair
# server, Q2 laid first walled CLK_SM in, and TX0/TX1 laid first walled TX2 and G0_MUX in; each alone is laid coupled)
PAIR_ORDER = ("CLK_SM_P,Net-(U103-Q0),DLY_IN_P,DLY_OUT_P,Net-(U104-OUT0_P),REFCLK_P,Net-(U104-OUT3_P),REFCLK1_P,"
              "REF_MON_P,G1_MUX_P,RX1_P,Net-(U103-Q2),Net-(U104-OUT1_P),P2C_CLK_P,G0_MUX_P,RX0_P,TX2_P,RX2_P,TX0_P,TX1_P")


def _coupled_geom(widths):
    if ST.L8:                                     # (Layout agent 10, P31: F/B 0.20 / 0.15, In2/In5 0.12 / 0.15)
        return BB_W, PAIR_GAP
    return (RVB.W_RF_IN2 if widths is PAIR_W_IN2 else BB_W), PAIR_GAP


# (Layout agent 10, 2026-11-27, P31) the coupled legs' width by router layer on 8 layers: the In2/In5 stripline pair
# (sim/em_lib/stacks.py: 0.12 / 0.15, 101.0 ohm; 100 at the pour 0.195 off, gen/project.PAIR_POUR) and In4's the same
PAIR_W_LAYERS = {1: ST.PAIR_INNER[0], 3: ST.PAIR_INNER[0], 4: ST.PAIR_INNER[0]} if ST.L8 else None


def pair_gnd_vias(R, nets, reach=1.0):
    """A ground via for every via of `nets` (a coupled pair's) by gen/fastvia.py's rule, the one the planned lanes
    use (Layout agent 11's gates helper, 2026-12-01): within `reach` of the via, 0.05 mm or more outside its holes,
    its partner's and every other holed via's (fast_vias: 0.85 mm from an F-In2 via, 0.65 from F-In5 / B-In2, 0.75
    from a via with no holes), found by fastvia.gnd_site (outward from the partner first, at the distance that keeps
    every hole at its target), checked exactly (_via_free, which also keeps it out of every fast via's hole).
    Returns (added, had one, no spot)."""
    g = R.g
    gnd = [R.items[i].seg[1:3] for i in R.by_net.get("GND", []) if R.items[i].what == "via" and R.items[i].seg]
    holed = antipad_nets(R)
    mine = [(net, R.items[i].seg[1], R.items[i].seg[2]) for net in nets for i in R.by_net.get(net, [])
            if R.items[i].what == "via" and R.items[i].seg and R.items[i].routed]
    plain = ("F.Cu", "B.Cu")
    added = had = none = 0
    for net, x, y in mine:
        J = tuple(sorted(_joined_names(R, net, x, y))) if net.split("/")[-1] in holed else plain
        if not (set(J) - set(plain)):
            J = plain
        # the holed vias near (fast_vias), and the pair's own other vias as plain ones where antipads.py does not hole them
        near = [(fx, fy, FJ) for fx, fy, FJ, fn in fast_vias(R)
                if abs(fx - x) < 2.5 and abs(fy - y) < 2.5 and not (abs(fx - x) < 1e-6 and abs(fy - y) < 1e-6)]
        near += [(px, py, plain) for n2, px, py in mine if n2.split("/")[-1] not in holed
                 and abs(px - x) < 2.5 and abs(py - y) < 2.5 and not (abs(px - x) < 1e-6 and abs(py - y) < 1e-6)]
        if FV.served((x, y), J, [q for q in gnd if abs(q[0] - x) <= reach and abs(q[1] - y) <= reach], near):
            had += 1
            continue
        part = [(px, py) for n2, px, py in mine if n2 != net and math.hypot(px - x, py - y) < 1.5]
        out = (x - part[0][0], y - part[0][1]) if part else (1.0, 0.0)
        box = (x - 2.0, y - 2.0, x + 2.0, y + 2.0)
        copper = [None]

        def free(qx, qy, size):
            k = g.k(qx, qy)
            if not (0 <= k < g.n) or any(g.keep[L][k] for L in range(RR.NL)):
                return False
            if size[0] < RT.VIA[0] - 1e-6 and not small_via_ok(qx, qy):
                return False                      # (ECP5 layout agent 12's gates helper: the via roles, small_via_ok)
            if copper[0] is None:
                copper[0] = {L_: local_copper(R, L_, box) for L_ in range(RR.NL)}
            # (the coordinator's rule, 2026-12-01) no via hole in a component pad, ground's own pads included
            if not all(_clear_of([e for e in copper[0][L_] if e[1] == "rect"], "<no net>", (qx, qy), (qx, qy), size[1] / 2)
                       for L_ in (0, 2)):
                return False
            return _via_free(R, copper[0], "GND", qx, qy, r=size[0] / 2)
        # the class size first (0.45/0.25, the ground via of S4's via models), 0.30/0.15 only where it has no site
        spot = FV.gnd_site_sized((x, y), out, J, free=free, fast=near, sizes=(tuple(RT.VIA), tuple(SMALL_VIA)))
        if spot is None:
            none += 1
            continue
        R.via("GND", spot[0], spot[1], size=spot[2])
        gnd.append(spot[:2])
        added += 1
        if spot[2][0] < RT.VIA[0] - 1e-6:
            pair_gnd_vias.small = getattr(pair_gnd_vias, "small", 0) + 1
    return added, had, none


# ---- the fast single-ended class's return vias (ECP5 layout agent 12's gates helper, 2026-12-01) ---------------------
# The coordinator, on the rules auditor's finding (159 of 192 such vias ungated on la10_k2/s2): a via of the fast
# single-ended class (SDRAM, RGMII, SD, eMMC) between two layers that share a reference plane needs no return via
# (F-In2 round In1, In5-B round In6, In2-In4 round In3: fastvia.keeps_reference); one that changes reference plane needs a
# ground via within 1.5 mm (fastvia.SE_REACH), the BGA's ground-ball vias counting as any.  tools/rules_check.py
# fast_se_via gates it; se_return_vias lays the missing ground vias, on the planned copper (before a planned-only build
# ends) and on the router's (after return_vias).  DRONECHIRP_SE_RETURN=0 leaves them out.
SE_RETURN = os.environ.get("DRONECHIRP_SE_RETURN", "1") == "1"
SE_CLASSES = ("HS",)          # gen/project.PATTERNS' classes of the fast single-ended nets
# and the eMMC's lines by name, which no class pattern binds yet (rules_check's BOARDS fast_se_names, the same list)
SE_NAMES = ("*/EMMC_CLK*", "*/EMMC_CMD*", "*/EMMC_D[0-7]", "*/EMMC_D[0-7]_J", "*/EMMC_DS")
# DRONECHIRP_SE_VIA_EXTRA=c (a trial knob, default 0: off): the router's search adds c (router.VIA_COST is 40, about 4 mm
# of track) to a fast single-ended net's layer change that changes reference plane, so it prefers F-In2 and In5-B
SE_VIA_EXTRA = float(os.environ.get("DRONECHIRP_SE_VIA_EXTRA", "0"))


def se_via_extra(R):
    """{net: [[cost]] by (from, to) router layer} for routing.route_net's searches (router.Grid.route(via_extra=)):
    SE_VIA_EXTRA on each change of reference plane of a fast single-ended net; {} when the knob is off."""
    if SE_VIA_EXTRA <= 0:
        return {}
    tab = [[0.0 if (a == b or FV.keeps_reference((ST.ROUTER[a], ST.ROUTER[b]))) else SE_VIA_EXTRA
            for b in range(RR.NL)] for a in range(RR.NL)]
    return {n: tab for n in se_nets(R)}


# (ECP5 layout agent 12's gates helper, 2026-12-01) the coordinator's via roles (SIMULATION_PLAN.md 5; rules_check
# via_size): a ground via beside a fast via, like every power and ground via outside a ball field, is 0.45/0.25 or more;
# 0.30/0.15 only in a ball field (the BGA_FANOUT areas).  pair_gnd_vias, se_return_vias, return_vias and gen/gndfinal.py
# lay them so.  DRONECHIRP_RETURN_VIA_SIZE=small: the 0.30/0.15 return vias anywhere, as before (return_vias' and
# gndfinal's were all 0.30/0.15).
RETURN_VIA_SIZE = os.environ.get("DRONECHIRP_RETURN_VIA_SIZE", "class")


def ball_fields():
    """The ball fields as board mm boxes: the FPGA's 17 mm body and the eMMC's 11.5 x 13 mm (gen/board.rule_areas'
    BGA_FANOUT areas, where the rules allow 0.30/0.15 vias)."""
    c = globals().get("_BALL_FIELDS")
    if c is None:
        P = plan_obj()
        c = []
        for E, (hx, hy) in ((BGA._escape(P), (8.5, 8.5)), (BGA._emmc(P), BGA.EMMC_BODY)):
            pts = [E.to_board((sx * hx, sy * hy)) for sx in (-1, 1) for sy in (-1, 1)]
            c.append((min(q[0] for q in pts), min(q[1] for q in pts), max(q[0] for q in pts), max(q[1] for q in pts)))
        globals()["_BALL_FIELDS"] = c
    return c


def small_via_ok(x, y):
    """May a power or ground via at (x, y) be 0.30/0.15 by the via roles: only in a ball field (or with
    DRONECHIRP_RETURN_VIA_SIZE=small)."""
    return RETURN_VIA_SIZE == "small" or any(b[0] <= x <= b[2] and b[1] <= y <= b[3] for b in ball_fields())


def se_nets(R):
    """The fast single-ended nets on the board (full names), by gen/project.PATTERNS' SE_CLASSES and SE_NAMES."""
    import fnmatch
    import project as PJ
    pats = [re.compile(fnmatch.translate(p)) for c, p in PJ.PATTERNS if c in SE_CLASSES] + \
        [re.compile(fnmatch.translate(p)) for p in SE_NAMES]
    return [n for n in R.by_net if not n.startswith("<") and any(rx.match(n) for rx in pats)]


def _se_joined(R, net, x, y, r):
    """The layers (names) a via of `net` at (x, y), pad radius r, joins: its net's tracks ending there and an SMD pad of
    its net that it stands in or touches (a ball's or a pad's via: the pad's face)."""
    J = set(_joined_names(R, net, x, y))
    pads = R.pads
    for key in pads.of.get(net, ()):
        (px, py), (w, h) = pads.xy[key], pads.size.get(key, (0.0, 0.0))
        if abs(px - x) <= w / 2 + r and abs(py - y) <= h / 2 + r:
            J.add("B.Cu" if pads.layer.get(key[0], 0) == 2 else "F.Cu")
    return J


def se_return_vias(R, reach=None):
    """A ground via within `reach` (fastvia.SE_REACH, 1.5 mm) of every via of a fast single-ended net (se_nets) that
    changes reference plane (fastvia.keeps_reference), where none stands: by fastvia.gnd_site_sized as the pairs' (the
    class size 0.45/0.25 first, 0.30/0.15 where that has no site; 0.90 mm out first, then the ring, then 0.75-1.50 mm;
    never with its hole in a component pad, outside every holed fast via's holes (fastvia.gnd_ok), checked exactly by
    _via_free).  Returns (added, already had one, kept its reference, no spot, joined on one layer)."""
    reach = FV.SE_REACH if reach is None else reach
    g = R.g
    gnd = [R.items[i].seg[1:3] for i in R.by_net.get("GND", []) if R.items[i].what == "via" and R.items[i].seg]
    added = had = keep = none = one = 0
    plain = ("F.Cu", "B.Cu")
    for net in se_nets(R):
        for i in list(R.by_net.get(net, [])):
            it = R.items[i]
            if it.what != "via" or not it.seg:
                continue
            _, x, y, d = it.seg
            r = (SMALL_VIA[0] if abs(d - SMALL_VIA[1]) < 1e-6 else RT.VIA[0]) / 2
            J = _se_joined(R, net, x, y, r)
            if len(J) < 2:
                one += 1
                continue
            if FV.keeps_reference(J):
                keep += 1
                continue
            if any(math.hypot(gx - x, gy - y) <= reach + 1e-6 for gx, gy in gnd):
                had += 1
                continue
            near = [(fx, fy, FJ) for fx, fy, FJ, fn in fast_vias(R) if abs(fx - x) < 3.0 and abs(fy - y) < 3.0]
            box = (x - 2.5, y - 2.5, x + 2.5, y + 2.5)
            copper = [None]

            def free(qx, qy, size):
                k = g.k(qx, qy)
                if not (0 <= k < g.n) or g.novia[k] or any(g.keep[L][k] for L in range(RR.NL)):
                    return False
                if size[0] < RT.VIA[0] - 1e-6 and not small_via_ok(qx, qy):
                    return False                  # (the via roles: 0.30/0.15 only in a ball field)
                if copper[0] is None:
                    copper[0] = {L_: local_copper(R, L_, box) for L_ in range(RR.NL)}
                # (the coordinator's rule, 2026-12-01) no via hole in a component pad, ground's own pads included
                if not all(_clear_of([e for e in copper[0][L_] if e[1] == "rect"], "<no net>", (qx, qy), (qx, qy), size[1] / 2)
                           for L_ in (0, 2)):
                    return False
                return _via_free(R, copper[0], "GND", qx, qy, r=size[0] / 2)
            spot = FV.gnd_site_sized((x, y), (1.0, 0.0), plain, free=free, fast=near,
                                     sizes=(tuple(RT.VIA), tuple(SMALL_VIA)), hi=reach)
            if spot is None:
                none += 1
                continue
            R.via("GND", spot[0], spot[1], size=spot[2])
            gnd.append(spot[:2])
            added += 1
    return added, had, keep, none, one


# ---- planned lanes (Layout agent 11, 2026-12-01; strategy review B4, the coordinator's step 3) ----------------------
# The long pairs and the long slow nets are not left to the whole-board search: each gets a lane, a list of boxes per
# router layer (gen/lanes.json, placement mm), and is laid inside it BEFORE the power stage, the fan-outs and every
# other routed net.  A pair is laid by gen/pairs.py's coupled router with its centreline confined to the lane
# (route_coupled(corridor=)), so the via pairs, their ground vias, the mitres and the fan-outs at the two ends are that
# router's own and obey the same rules as any coupled pair; a single net by route_net(corridor=).  What is laid is then
# fixed copper (not routed: neither the negotiation nor the repair may rip it), unless the lane says "fixed": false.
# The file is keyed to the placement: {"key": {"REF.PIN": [x, y], ...}, "lanes": [{"name", "pair": [P, N] | "net": N,
# "layers": [..], "cost": {layer: cost}, "corridor": {layer: [[x0, y0, x1, y1], ...]}, "ends": mm (a single net's
# squares round its own pads, default 2.5), "width": mm (a single net's, default SIG_W)}, ...]}.  A lane that cannot
# be laid is refused whole and printed ("LANE REFUSED"); the planned-build gate counts those lines.
# "cross": [[x0, y0, x1, y1], ...]: windows where the lane crosses a GNSS input line on an inner layer.  P29's zones
# (gnss_keepouts) let a single track through the 3 mm band only along one-cell channels at right angles to the input,
# which a pair's centreline, kept a leg's offset off every keep-out, can never use: the coupled pairs of la10_k2 all
# went round the jacks on the outer layers instead.  Inside a window the inner layers' band is lifted for this lane's
# two nets (the jack's 5 mm disc, the via ban and the outer layers' band stay): the window is drawn where the lane
# meets the input at 60 degrees or more, which tools/launch_check.py --gnss-keepout then checks on the copper.
SPACING_HS = float(os.environ.get("DRONECHIRP_SPACING_HS", "0"))   # (ECP5 layout agent 12: see build())
LANES_FILE = os.environ.get("DRONECHIRP_LANES_FILE", os.path.join(os.path.dirname(os.path.abspath(__file__)), "lanes.json"))
LANES_ON = os.environ.get("DRONECHIRP_LANES", "1") == "1"
LANE_S = float(os.environ.get("DRONECHIRP_LANE_S", "180"))


def _hot(names):
    """(dev, the lane server's forks) the named top-level functions of this file as it stands on disk now."""
    import re
    src = open(__file__[:-1] if __file__.endswith(".pyc") else __file__).read()
    for nm in names:
        m = re.search(r"^def %s\(.*?(?=^\S)" % nm, src, re.S | re.M)
        if m:
            exec(compile(m.group(0), __file__, "exec"), globals())


def _lane_pre(R, pads, names):
    """A lane table's "pre": nets whose late planned copper (the walled pins' and the clusters' escapes with their
    vias, the clusters' runs between them and their ground vias: DENSE_LATE_ESC, CLU_LINES, CLU_GND, gen/clu8.py's
    included) is laid before the lanes, so a lane starts from its planned escape and no lane takes a planned run's
    place.  The late stage finds them whole and passes on."""
    names = None if names is None else set(names)          # None: every late entry (the table's "pre": "all")
    a = wall_escapes(R, pads, [e for e in DENSE_LATE_ESC if e is not None and (names is None or e[0] in names)])
    b = clu_lines(R, pads, only=names)
    c = clu_gnd(R, pads)
    print("copper: before the lanes (the table's pre): %d planned escapes, %d planned runs, %d ground vias of the "
          "clusters' plan" % (a, b, c), flush=True)


def _lane_server(R, pads, d):
    """(dev) DRONECHIRP_LANES_SERVER=<dir>: wait at the lane pass; each <dir>/<name>.json (a lane table) forks a copy
    that reloads gen/pairs.py and lays that table on the planned copper, its log in <dir>/<name>.log with every laid
    track and via listed ("LANE ITEM ..."; nothing is saved: pcbnew's Save hangs in a fork).  <dir>/stop ends it."""
    import glob, importlib, signal, traceback
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "parked"), "w") as f:
        f.write("%d\n" % os.getpid())
    print("router: lane server parked before the lane pass; tables in %s" % d, flush=True)
    signal.signal(signal.SIGCHLD, signal.SIG_DFL)
    while not os.path.exists(os.path.join(d, "stop")):
        for req in sorted(glob.glob(os.path.join(d, "*.json"))):
            name = os.path.basename(req)[:-5]
            if os.path.exists(os.path.join(d, name + ".log")):
                continue
            sys.stdout.flush(); sys.stderr.flush()
            pid = os.fork()
            if pid == 0:
                try:
                    fd = os.open(os.path.join(d, name + ".log"), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644)
                    os.dup2(fd, 1); os.dup2(fd, 2)
                    import pairs as PR
                    importlib.reload(PR)
                    _hot(("planned_lanes", "clu_lines", "clu_gnd", "_lane_pre"))
                    n0 = len(R.items)
                    globals()["planned_lanes"](R, pads, table=req)
                    for it in R.items[n0:]:
                        if it.seg and it.what != "dead":
                            if it.seg[0] == "via":
                                print("LANE ITEM %s via (%.3f, %.3f)" % (it.net.split("/")[-1], it.seg[1], it.seg[2]))
                            else:
                                L, a, b, w = it.seg
                                print("LANE ITEM %s %s (%.3f, %.3f)-(%.3f, %.3f) w %.2f" % (
                                    it.net.split("/")[-1], RR.LAYERS[L], a[0], a[1], b[0], b[1], w))
                except BaseException:
                    traceback.print_exc()
                finally:
                    sys.stdout.flush(); sys.stderr.flush()
                    os._exit(0)
            print("router: lane trial %s forked (pid %d)" % (name, pid), flush=True)
        try:
            while os.waitpid(-1, os.WNOHANG)[0] > 0:
                pass
        except ChildProcessError:
            pass
        time.sleep(2)
    print("router: lane server stopped (%s/stop)" % d, flush=True)
    os._exit(0)


def planned_lanes(R, pads, table=None):
    """Lay gen/lanes.json's lanes (or `table`'s).  Returns (laid, refused names)."""
    if os.environ.get("DRONECHIRP_LANES_SERVER") and table is None:
        _lane_server(R, pads, os.environ["DRONECHIRP_LANES_SERVER"])
    table = table or LANES_FILE
    if not LANES_ON or not os.path.exists(table):
        return 0, []
    spec = json.load(open(table))
    off = [k for k, xy in spec.get("key", {}).items()
           if tuple(k.split(".", 1)) not in pads.xy or
           math.hypot(pads.xy[tuple(k.split(".", 1))][0] - xy[0], pads.xy[tuple(k.split(".", 1))][1] - xy[1]) > 0.02]
    if off:
        print("copper: PLANNED LANES NOT LAID: %s not where %s's key stands them (LANE REFUSED x %d)" % (
            " ".join(off), os.path.basename(table), len(spec["lanes"])), flush=True)
        return 0, [l["name"] for l in spec["lanes"]]
    full = {}
    for n in R.by_net:
        full.setdefault(n.split("/")[-1], n)
    only = set(x for x in os.environ.get("DRONECHIRP_LANES_ONLY", "").split(",") if x)
    g = R.g
    laid, refused = 0, []
    if spec.get("pre") and not R.__dict__.get("_lane_pre_done"):
        _lane_pre(R, pads, None if spec["pre"] == "all" else spec["pre"])
    for lane in spec["lanes"]:
        name = lane["name"]
        if only and name not in only:
            continue
        layers = tuple(lane["layers"])
        cost = {int(k): float(v) for k, v in lane.get("cost", {}).items()} or {L: 1.0 for L in layers}
        boxes = {int(k): [tuple(b) for b in v] for k, v in lane["corridor"].items()}
        nets = [full.get(x) for x in (lane["pair"] if "pair" in lane else [lane["net"]])]
        if None in nets:
            refused.append(name)
            print("   LANE REFUSED %s: no net %s on this board" % (name, lane.get("pair") or lane.get("net")), flush=True)
            continue
        t, n0 = time.time(), len(R.items)
        if lane.get("cross") and R.__dict__.get("zone_keep"):
            for n_ in nets:
                zk = R.zone_keep.get(n_)
                if not zk:
                    continue
                win = set()
                for x0, y0, x1, y1 in lane["cross"]:
                    i0, j0, i1, j1 = g.box(x0, y0, x1, y1)
                    for j in range(j0, j1 + 1):
                        win.update(range(j * g.nx + i0, j * g.nx + i1 + 1))
                keep2 = {L: (c - win if L not in (0, 2) else c) for L, c in zk[0].items()}
                R.zone_keep[n_] = (keep2, zk[1])
        if "pair" in lane:
            P_, N_ = nets
            if not (R.unrouted(P_) and R.unrouted(N_)):
                print("   lane %s: %s whole already (planned copper)" % (name, " and ".join(
                    x.split("/")[-1] for x in nets if not R.unrouted(x))), flush=True)
                continue
            import pairs as PR
            w, gap = _coupled_geom(PAIR_W)
            PR.FAN_STRICT[0] = bool(lane.get("fan_strict", True))
            try:
                res = PR.route_coupled(R, P_, N_, layers=layers, layer_cost=cost, max_pop=PAIR_ROUTER_POP, w=w, gap=gap,
                                       in2=bool(lane.get("in2", 1 in layers)), seconds=LANE_S, w_layers=PAIR_W_LAYERS,
                                       corridor=boxes)
            finally:
                PR.FAN_STRICT[0] = False
            if not res["ok"]:
                R.rip(P_)
                R.rip(N_)
                refused.append(name)
                print("   LANE REFUSED %s (%s / %s): %s (%.0f s)" % (name, lane["pair"][0], lane["pair"][1],
                                                                  res["why"][:400], time.time() - t), flush=True)
                continue
            if 1 in layers:
                in2_routed(R, P_)
                in2_routed(R, N_)
            gv = pair_gnd_vias(R, (P_, N_))
            R.coupled_nets = R.__dict__.get("coupled_nets", set()) | {P_, N_}
            (lpo, lpi, lpv), (lno, lni, lnv) = res["legs"]
            rule = "" if not res.get("in2_asked") else (" (In2 rule)" if res.get("in2_rule") else
                                                         " (IN2 RULE SHORT over %s mm)" % res.get("in2_short"))
            print("   lane %s: coupled %s / %s%s: centreline %.1f mm, %d via pairs, fan-outs %s; legs %.1f+%.1f / "
                  "%.1f+%.1f mm (outer+inner), %d / %d vias; ground vias %d added, %d had one, %d no spot (%.0f s)" % (
                      name, lane["pair"][0], lane["pair"][1], rule, res["centre"], res["vias"], " ".join(res["fan"]),
                      lpo, lpi, lno, lni, lpv, lnv, gv[0], gv[1], gv[2], time.time() - t), flush=True)
        else:
            net = nets[0]
            if not R.unrouted(net):
                continue
            cor = set()
            ends = float(lane.get("ends", 2.5))
            bx = {L: list(b) for L, b in boxes.items()}
            for rp in pads.of.get(net, []):                # the squares round its own pads: where it joins its lane
                if rp not in pads.xy:
                    continue
                c = pads.xy[rp][:2]
                for L in layers:
                    bx.setdefault(L, []).append((c[0] - ends, c[1] - ends, c[0] + ends, c[1] + ends))
            for L, bs in bx.items():
                for x0, y0, x1, y1 in bs:
                    i0, j0, i1, j1 = g.box(x0, y0, x1, y1)
                    for j in range(j0, j1 + 1):
                        base = L * g.n + j * g.nx
                        cor.update(range(base + i0, base + i1 + 1))
            before = R.unrouted(net)
            R.route_net(net, float(lane.get("width", SIG_W)), layers=layers, layer_cost=cost, corridor=cor,
                        max_pop=int(lane.get("pop", 3000000)))
            left = R.unrouted(net)
            if left >= before:
                refused.append(name)
                print("   LANE REFUSED %s (%s): nothing joined inside the lane (%.0f s)" % (name, lane["net"],
                                                                                     time.time() - t), flush=True)
                continue
            print("   lane %s: %s: %d of %d joins laid in the lane%s (%.0f s)" % (
                name, lane["net"], before - left, before, "" if not left else "; %d left to the local pass" % left,
                time.time() - t), flush=True)
        if lane.get("fixed", True):
            for it in R.items[n0:]:
                if it.net in nets and it.routed:
                    it.routed = False              # fixed copper from here on
        laid += 1
    print("copper: %d planned lanes laid, %d refused%s (gen/lanes.json)" % (
        laid, len(refused), (": " + " ".join(refused)) if refused else ""), flush=True)
    if os.environ.get("DRONECHIRP_LANES_STOP") and not os.environ.get("DRONECHIRP_LANES_SERVER"):    # (dev: a lane trial ends here, its board saved for a look)
        R.board.Save(os.environ["DRONECHIRP_LANES_STOP"])
        print("router: DRONECHIRP_LANES_STOP: board saved after the lane pass -> %s" % os.environ["DRONECHIRP_LANES_STOP"], flush=True)
        os._exit(0)
    return laid, refused


def _coupled_one(R, P_, N_, layers, cost, widths, rip_ok=None):
    """One pair by gen/pairs.py; on success its In2 lines registered and its ground vias laid.  Returns the result."""
    import pairs as PR
    w, gap = _coupled_geom(widths)
    res = PR.route_coupled(R, P_, N_, layers=layers, layer_cost=cost, max_pop=PAIR_ROUTER_POP, w=w, gap=gap,
                           in2=widths is PAIR_W_IN2, seconds=PAIR_ROUTER_S, rip_ok=rip_ok, w_layers=PAIR_W_LAYERS)
    if not res["ok"]:
        R.rip(P_)
        R.rip(N_)
        return res
    if widths is PAIR_W_IN2:
        in2_routed(R, P_)
        in2_routed(R, N_)
    res["gnd"] = pair_gnd_vias(R, (P_, N_))
    R.coupled_nets = R.__dict__.get("coupled_nets", set()) | {P_, N_}
    return res


def coupled_pairs(R, kinds, spec=None, order=None, only=None):
    """DRONECHIRP_PAIR_ROUTER=pairs: every ROUTE_PAIRS pair with both legs in pieces laid coupled (gen/pairs.py) where
    it can be.  Returns (pairs tried, laid coupled)."""
    if PAIR_ROUTER != "pairs":
        return 0, 0
    if os.environ.get("DRONECHIRP_PAIR_SERVER") and only is None:
        _pair_server(R, kinds, os.environ["DRONECHIRP_PAIR_SERVER"])
    full = {n.split("/")[-1]: n for n in kinds}
    only = set(only or [x for x in os.environ.get("DRONECHIRP_PAIR_ONLY", "").split(",") if x])
    tried = laid = 0
    t0 = time.time()
    lead = [x for x in os.environ.get("DRONECHIRP_PAIR_ORDER", PAIR_ORDER).split(",") if x]
    for p, n, layers, cost, widths in sorted(ROUTE_PAIRS, key=lambda q: lead.index(q[0]) if q[0] in lead else len(lead)):
        if p not in full or n not in full or (only and p not in only):
            continue
        P_, N_ = full[p], full[n]
        if not (R.unrouted(P_) and R.unrouted(N_)):
            continue                              # (a leg whole: planned copper; the old pass or the later ones)
        tried += 1
        t = time.time()
        layers, cost = pair_layers(R, p, layers, cost)    # (hops helper: OUT0's, keyed)
        res = _coupled_one(R, P_, N_, layers, cost, widths)
        if not res["ok"]:
            print("   coupled %s/%s: NOT coupled (%s; %.0f s)" % (p, n, res["why"][:400], time.time() - t), flush=True)
            continue
        laid += 1
        if spec is not None:
            kw = dict(layers=layers, layer_cost=cost, max_pop=PAIR_POP)
            spec[P_] = (widths, dict(kw, coupled=N_))
            spec[N_] = (widths, dict(kw, hug_of=P_))
            order += [x for x in (P_, N_) if x not in order]
        (lpo, lpi, lpv), (lno, lni, lnv) = res["legs"]
        print("   coupled %s/%s: centreline %.1f mm, %d via pairs%s%s, fan-outs %s; legs %.1f+%.1f / %.1f+%.1f mm "
              "(outer+inner), %d / %d vias; ground vias %d added, %d had one, %d no spot (%.0f s)" % (
                  p, n, res["centre"], res["vias"], "" if res.get("rv_room", True) else " (no ground-via room)",
                  (" (In2 rule%s)" % (", %d FAN-OUTS WITHOUT IT" % res["fan_in2_short"] if res.get("fan_in2_short") else ""))
                  if res.get("in2_rule") else (" (IN2 RULE SHORT over %.1f mm of the centre's path)"
                                               % res.get("in2_short", 0.0) if res.get("in2_asked") else ""),
                  " ".join(res["fan"]), lpo, lpi, lno, lni, lpv, lnv,
                  res["gnd"][0], res["gnd"][1], res["gnd"][2], time.time() - t), flush=True)
    print("router: %d differential pairs laid coupled (DRONECHIRP_PAIR_ROUTER=pairs) of %d tried, in %.0f s" % (
        laid, tried, time.time() - t0), flush=True)
    return tried, laid


def _pair_server(R, kinds, d):
    """(dev) DRONECHIRP_PAIR_SERVER=<dir>: wait at the coupled pass; each <dir>/<name>.req (JSON {"pairs": [P short
    names], "env": {VAR: value}}) forks a copy that reloads gen/pairs.py and runs the coupled pass on those pairs, its log
    in <dir>/<name>.log (nothing saved).  <dir>/stop ends the process."""
    global PAIR_ROUTER_S, PAIR_ROUTER_POP
    import glob, importlib, signal, traceback
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "parked"), "w") as f:
        f.write("%d\n" % os.getpid())
    print("router: pair server parked at the coupled pass; requests in %s" % d, flush=True)
    signal.signal(signal.SIGCHLD, signal.SIG_DFL)
    while not os.path.exists(os.path.join(d, "stop")):
        for req in sorted(glob.glob(os.path.join(d, "*.req"))):
            name = os.path.basename(req)[:-4]
            os.rename(req, req[:-4] + ".taken")
            q = json.load(open(req[:-4] + ".taken"))
            sys.stdout.flush(); sys.stderr.flush()
            pid = os.fork()
            if pid == 0:
                try:
                    fd = os.open(os.path.join(d, name + ".log"), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644)
                    os.dup2(fd, 1); os.dup2(fd, 2)
                    for k, v in q.get("env", {}).items():
                        os.environ[k] = str(v)
                    import pairs as PR
                    importlib.reload(PR)
                    # (gates helper, dev) "patch": files exec'd in this module's namespace (routes functions redefined for
                    # the trial), "after": a function of this module called with (R, kinds, pairs) when the pass is done
                    for pf in q.get("patch", []):
                        exec(compile(open(pf).read(), pf, "exec"), globals())
                    PAIR_ROUTER_S = float(os.environ.get("DRONECHIRP_PAIR_ROUTER_S", PAIR_ROUTER_S))
                    PAIR_ROUTER_POP = int(os.environ.get("DRONECHIRP_PAIR_ROUTER_POP", PAIR_ROUTER_POP))
                    coupled_pairs(R, kinds, None, None, only=q.get("pairs") or [p for p, *_ in ROUTE_PAIRS])
                    if q.get("after"):
                        globals()[q["after"]](R, kinds, q.get("pairs") or [])
                except BaseException:
                    traceback.print_exc()
                finally:
                    sys.stdout.flush(); sys.stderr.flush()
                    os._exit(0)
            print("router: pair trial %s forked (pid %d)" % (name, pid), flush=True)
        try:
            while os.waitpid(-1, os.WNOHANG)[0] > 0:
                pass
        except ChildProcessError:
            pass
        time.sleep(3)
    print("router: pair server stopped (%s/stop)" % d, flush=True)
    os._exit(0)


def route_pairs(R, kinds, spec=None, order=None):
    """ROUTE_PAIRS as pairs (DRONECHIRP_ROUTE_PAIRS=1; nothing otherwise).  spec/order: autoroute's, so the repair rips
    and re-lays a pair's second leg along its first (hug_of).  Returns (pairs tried, whole)."""
    coupled_pairs(R, kinds, spec, order)          # (the pair-router helper: DRONECHIRP_PAIR_ROUTER=pairs; else nothing)
    if not ROUTE_PAIRS_ON:
        return 0, 0
    full = {n.split("/")[-1]: n for n in kinds}
    tried = whole = 0
    t0 = time.time()
    in2_only = {x.split("/")[-1] for x in IN2_FIRST}
    for p, n, layers, cost, widths in ROUTE_PAIRS:
        if p not in full or n not in full:
            continue
        if ROUTE_PAIRS_MODE == "in2" and p not in in2_only:
            continue                              # (layout agent 7: "in2", only Q0, Q2 and CLK_SM as pairs)
        P_, N_ = full[p], full[n]
        if not (R.unrouted(P_) or R.unrouted(N_)):
            continue                              # both legs whole: planned copper
        tried += 1
        t = time.time()
        layers, cost = pair_layers(R, p, layers, cost)    # (hops helper: OUT0's, keyed)
        kw = dict(layers=layers, layer_cost=cost, max_pop=PAIR_POP)
        if widths is PAIR_W_IN2:
            kw["in2_rule"] = (P_, N_)         # (layout agent 8: the In2 rule first, route_power)
        tries, n0 = [], len(R.failed)
        for a, b in ([(N_, P_), (P_, N_)] if R.unrouted(P_) and not R.unrouted(N_) else [(P_, N_), (N_, P_)]):
            R.rip(P_)
            R.rip(N_)                             # (both legs together: a second leg alone has no first to follow)
            route_power(R, a, widths, **kw)
            route_power(R, b, widths, hug_of=a, **kw)
            left = R.unrouted(P_) + R.unrouted(N_)
            tries.append((left, a, b, R.routed_copper(P_), R.routed_copper(N_), R.failed[n0:]))
            R.failed = R.failed[:n0]
            if not left:
                break
        best = min(tries, key=lambda x: x[0])
        left, a, b, cp, cn, fl = best
        if best is not tries[-1]:                 # the first order was better: put it back
            R.rip(P_)
            R.rip(N_)
            R.restore(P_, cp)
            R.restore(N_, cn)
        R.failed += fl
        if widths is PAIR_W_IN2:
            in2_routed(R, P_)
            in2_routed(R, N_)
        if spec is not None:
            spec[a] = (widths, dict(kw))
            spec[b] = (widths, dict(kw, hug_of=a))
            for x in (a, b):
                if x not in order:
                    order.append(x)
        whole += not left
        layers_of = lambda m: "+".join(sorted({RR.LAYERS[it.seg[0]].replace(".Cu", "") for i in R.by_net.get(m, [])
                                               for it in [R.items[i]] if it.routed and it.seg and it.seg[0] != "via"}))
        vias_of = lambda m: sum(1 for i in R.by_net.get(m, []) for it in [R.items[i]]
                                if it.routed and it.seg and it.seg[0] == "via")
        print("   pair %s/%s: %s (%s first); routed on %s / %s, %d / %d vias  %.1f s" % (
            p, n, "whole" if not left else "IN PIECES", a.split("/")[-1], layers_of(P_) or "-", layers_of(N_) or "-",
            vias_of(P_), vias_of(N_), time.time() - t), flush=True)
        for f in (fl if left else [])[:4]:        # why a pair stayed in pieces (its best try's failures)
            print("      %s: %s" % (f[0].split("/")[-1], f[1][:140]), flush=True)
    print("router: %d differential pairs routed as pairs (DRONECHIRP_ROUTE_PAIRS), %d whole, in %.0f s" % (
        tried, whole, time.time() - t0), flush=True)
    return tried, whole


def autoroute(R, pads):
    R.freeze_vias()
    R.via_extra = se_via_extra(R)                 # (ECP5 layout agent 12's gates helper; {} unless DRONECHIRP_SE_VIA_EXTRA)
    if R.via_extra:
        print("router: %d fast single-ended nets pay %.0f more for a layer change off their reference plane"
              % (len(R.via_extra), SE_VIA_EXTRA), flush=True)
    kinds = {net: net_kind(pads, net) for net in R.by_net if not net.startswith("<")}
    LONG_CAP.clear()
    if LONG_POP > 0:                              # (router-experiments helper: DRONECHIRP_LONG_POP, see LONG_CAP)
        LONG_CAP.update({n: int(1500000 * LONG_POP) for n, k in kinds.items()
                         if k in ("sig", "bb") and span(R, n) > LONG_SPAN})
    if LONG_POP > 0 or LONG_FIRST:
        print("router: %d long nets (span over %.0f mm)%s%s: %s" % (
            sum(1 for n, k in kinds.items() if k in ("sig", "bb") and span(R, n) > LONG_SPAN), LONG_SPAN,
            ", first among the signals" if LONG_FIRST else "", ", budget cap %d" % int(1500000 * LONG_POP) if LONG_POP > 0
            else "", " ".join(sorted(n.split("/")[-1] for n, k in kinds.items() if k in ("sig", "bb")
                                     and span(R, n) > LONG_SPAN))), flush=True)
    if SMALL_VIAS:                                # (the routing agent, 2026-11-25: see SMALL_VIAS)
        R.via_kind = {n: "svia" for n, k in kinds.items() if k in SMALL_VIAS}
    spec, order = {}, []

    pair_class = {}                               # (layout agent 7) PAIR_CLASS: these pairs' legs on their pair's layers
    for p_, n_, lay_, _, _ in ROUTE_PAIRS:
        if any(p_.startswith(x + "_") for x in PAIR_CLASS):
            pair_class[p_] = pair_class[n_] = tuple(lay_)

    def take(net, widths, **kw):
        lay_ = pair_class.get(net.split("/")[-1])
        if lay_ and "layers" not in kw:
            # (layout agent 7, 2026-11-26, the switch helper's sw4 finding) one layer class for both legs: lane 0's
            # loop line had P on the inner layers and N mostly on top, outside pair_skew's dielectric range (-5.1 / +6.3)
            kw = dict(kw, layers=lay_)
        spec[net] = (widths, kw)
        order.append(net)
        t = time.time()
        ok = route_power(R, net, widths, **kw)
        dt = time.time() - t
        if not ok or dt > 15:
            print("   %-32s %-4s %s  %.1f s" % (net.split("/")[-1][:32], kinds[net], "ok" if ok else "FAILED", dt), flush=True)
        return ok

    t0 = time.time()
    route_pairs(R, kinds, spec, order)            # (the pair-skew helper: DRONECHIRP_ROUTE_PAIRS=1, the pairs first)
    # nets routed whole before any short connection is joined (2026-11-25, DRONECHIRP_EARLY): SPI_SCK leaves the
    # attenuator U204's pin 17 between pins 16 and 18, whose own short hops (join_near) ran across its front; it was
    # walled in at that pin in most routes of three campaigns, even routed first among the signals, though alone on the
    # planned copper it routes whole
    for name in [n for n in os.environ.get("DRONECHIRP_EARLY", "SPI_SCK").split(",") if n]:
        net = next((n for n in kinds if n.split("/")[-1] == name), None)
        if net and R.unrouted(net):
            take(net, (SIG_W,), layer_cost=BOT, bbox_margin=20.0 * SIG_POP, max_pop=int(3 * 400000 * SIG_POP))
    bga_nets_ = set(BGA.exits(plan_obj())) | set(BGA.emmc_exits(plan_obj()))
    if BGA_BEFORE_NEAR:
        # (the layout rework agent, 2026-11-26) the FPGA's and the eMMC's escape nets before join_near's short hops: alone
        # on the planned copper (DRONECHIRP_TRIAL=@bga) the c3 escape left 4 of them in pieces, in the full first pass 33
        def digital_(net):
            return all(pads.xy[k][1] < _O.TONGUE[2] for k in pads.of.get(net, []) if k in pads.xy)
        for net in sorted([n for n in bga_nets_ if kinds.get(n) == "sig" and R.unrouted(n)], key=lambda n: span(R, n)):
            take(net, (SIG_W,), layer_cost=DIG_SIG if digital_(net) else BOT, bbox_margin=20.0 * SIG_POP,
                 max_pop=int(3 * 400000 * SIG_POP))
        bad_ = [n for n in bga_nets_ if n in kinds and R.unrouted(n)]
        print("router: the BGA's %d escape nets first, before the short hops: %d in pieces (%s)" % (
            len(bga_nets_), len(bad_), " ".join(sorted(n.split("/")[-1] for n in bad_))), flush=True)
    if NEAR_REACH:
        nj, tried = join_near(R, kinds, NEAR_REACH)
        print("router: %d short connections joined first (of %d within %.1f mm)" % (nj, tried, NEAR_REACH), flush=True)
    rf = [n for n, k in kinds.items() if k == "rf" and R.unrouted(n)]
    POP = 400000                                  # a routable connection takes far fewer steps; a walled-in one is found sooner
    for net in rf:
        if net.split("/")[-1] in IN2_OUTER:      # (layout agent 4: option (b), the leg on F/B with through vias only)
            take(net, (RVB.W_RF_IN2, BB_W, SIG_W), layers=(0, 2), layer_cost={0: 1.0, 2: 1.0}, max_pop=POP)
            continue
        if net.split("/")[-1] in IN2_FIRST:      # the fanout's Q0, Q2: from their escape vias along In2 (revb_copper)
            # (DroneChirp-ECP5: at In2's 50 ohm width first, W_RF_IN2, and kept over In3's fill as the planned lines)
            take(net, (RVB.W_RF_IN2, BB_W, SIG_W), layer_cost=INNER, max_pop=POP)
            in2_routed(R, net)
            continue
        # the LO pairs and the monitor stubs leave 0.5 mm QFN pads: 0.2 mm, on the top layer if it can
        n0 = len(R.failed)
        if R.route_net(net, BB_W, layers=(0,), allow_via=False, max_pop=POP):
            spec[net] = ((BB_W,), dict(layer_cost=TOP, max_pop=POP)); order.append(net)
            continue
        R.failed = R.failed[:n0]
        take(net, (BB_W, SIG_W), layer_cost=TOP, max_pop=POP)
    def digital(net):
        return all(pads.xy[k][1] < _O.TONGUE[2] for k in pads.of.get(net, []) if k in pads.xy)
    # DroneChirp-ECP5: the regulators' own current paths before any signal (a power stage is laid first): the drone
    # input's nets and the switch nodes, inductor and shunt nets (vin, pwr5) of span under POWER_LOCAL mm.  Routed last
    # with the rails, as on the pod (whose rails have pours), the first routes left the LM61460's switch node, every
    # ISNS_* net and the input's back-to-back FETs' node walled in by the signals
    for net in sorted([n for n, k in kinds.items() if k in ("vin", "pwr5") and R.unrouted(n) and span(R, n) < POWER_LOCAL
                       and not RP.ON], key=lambda n: span(R, n)):
        take(net, VIN_W if kinds[net] == "vin" else (PWR5_W, PWR_W, SIG_W), layer_cost=ANY, max_pop=3 * POP)
    for net in [n for n, k in kinds.items() if k == "bb" and R.unrouted(n)]:
        # (DroneChirp-ECP5: three times the budget: REFCLK and P2C_CLK run 80-100 mm from the clock section to the FPGA,
        # and ran out of it in the first route)
        # (layout agent 3, 2026-11-26: and more past 40 mm of span: RX2, the monitor sampler's 104 mm lane to DCU1, ran
        # out of 1.2 M steps alone on the planned copper, diag_rp)
        take(net, (BB_W, SIG_W), layer_cost=DIG_TOP if digital(net) else TOP,
             max_pop=int(3 * POP * max(1.0, span(R, net) / 40.0)))
    pamps = power_amps(R, pads) if POWER_CLASS else {}     # (the layout rework agent: P25's widths, power_w)

    def heat_and_rails():
        if RP.ON:                                 # (Layout agent 11's long-nets helper: the rails are planned copper,
            return                                #  gen/railplan.rail_pass; the router is given none)
        for net in [n for n, k in kinds.items() if k == "vin" and R.unrouted(n)]:
            take(net, VIN_W, layer_cost=ANY, max_pop=3 * POP)
        for net in [n for n, k in kinds.items() if k == "heat" and R.unrouted(n)]:
            take(net, HEAT_W if net == HEAT_HEAD else HEAT_W_STRING, layer_cost=HEAT_COST if HEAT_IN2 else HEAT_BOT,
                 max_pop=3 * POP)
        for net in [n for n, k in kinds.items() if k == "pwr5" and R.unrouted(n)]:
            take(net, ((power_w(pamps.get(net, 0.3)),) if POWER_CLASS else ()) + (PWR5_W, PWR_W), layer_cost=ANY,
                 max_pop=3 * POP)
        for net in [n for n, k in kinds.items() if k == "pwr" and R.unrouted(n)]:
            take(net, ((power_w(pamps.get(net, 0.3)),) if POWER_CLASS else ()) + (PWR_W, SIG_W), layer_cost=ANY,
                 max_pop=3 * POP)
    # the heater strings' links in the centre column first (2026-11-24): the drive resistors under the pMCU (R519-R521)
    # had their 0.4 A lines walled in by the slow signals routed before them, one or two of them in every route with the
    # signals first.  Their links in and out of the column go before any signal; the rest of the heaters after.
    # And a heater transistor's collector pin to its own tab (Q501's: the lane 1 mux's ground paddle vias stand between
    # them on B.Cu, and the signals had closed the way round: Net-(Q501-C) unjoined in most routes).
    if COLUMN_HEAT_FIRST and not RP.ON:
        def in_col(key):
            return key in pads.xy and 30.0 <= pads.xy[key][0] <= 50.0
        # (and every heater link wholly in the centre column, end to end: R532's to R533, 40 mm up past the PLL, was
        # left unjoined in three seeds of eight)
        col = sorted(n for n, k in kinds.items() if k == "heat" and n != HEAT_HEAD and R.unrouted(n) and (any(
            in_col(key) and 95.0 <= pads.xy[key][1] <= 130.0 for key in pads.of.get(n, []))
            or all(in_col(key) for key in pads.of.get(n, []))
            or len({r for r, _ in pads.of.get(n, [])}) < len(pads.of.get(n, []))))
        for net in col:
            take(net, HEAT_W_STRING, layer_cost=HEAT_COST if HEAT_IN2 else HEAT_BOT, max_pop=3 * POP)
    # (the routing agent, 2026-11-25) DRONECHIRP_PRIORITY=<file>: the nets it names (one short name a line; the nets an
    # earlier run's first pass left in pieces, tools/route_fails.py's lists) routed here, in the file's order, before
    # every other signal and rail, each at its kind's widths and layer costs as below.  A sequential router's walled-in
    # nets are mostly the late ones; promoting them is the cheap half of negotiated rip-up
    prio = [ln.split()[0] for ln in open(os.environ["DRONECHIRP_PRIORITY"]) if ln.strip() and not ln.startswith("#")] \
        if os.environ.get("DRONECHIRP_PRIORITY") else []
    full = {n.split("/")[-1]: n for n in kinds}
    for name in prio:
        net = full.get(name)
        if net is None or not R.unrouted(net) or net in spec:
            continue
        k = kinds[net]
        if RP.ON and k in RP.RAIL_KINDS:
            continue
        if k == "sig":
            take(net, (SIG_W,), layer_cost=DIG_SIG if digital(net) else BOT, bbox_margin=20.0 * SIG_POP,
                 max_pop=int(3 * POP * SIG_POP))
        elif k == "bb":
            take(net, (BB_W, SIG_W), layer_cost=DIG_TOP if digital(net) else TOP, max_pop=3 * POP)
        elif k == "pwr":
            take(net, (PWR_W, SIG_W), layer_cost=ANY, max_pop=3 * POP)
        elif k == "pwr5":
            take(net, (PWR5_W, PWR_W), layer_cost=ANY, max_pop=3 * POP)
        elif k == "heat":
            take(net, HEAT_W if net == HEAT_HEAD else HEAT_W_STRING, layer_cost=HEAT_COST if HEAT_IN2 else HEAT_BOT,
                 max_pop=3 * POP)
        elif k == "vin":
            take(net, VIN_W, layer_cost=ANY, max_pop=3 * POP)
    if prio:
        print("router: %d priority nets (DRONECHIRP_PRIORITY) routed first, %d of them in pieces" % (
            sum(1 for n in prio if full.get(n) in spec), sum(1 for n in prio if full.get(n) in spec and R.unrouted(full[n]))),
              flush=True)
    if not SIG_FIRST:
        heat_and_rails()
    # the SPI bus first (Response 14): shortest-first left the board-wide lines to the end, after the
    # synthesizers' clock pins were walled in (SPI_SCLK failed in four builds of five).  Routing the
    # synthesizers' latches and MUX lines first too (Response 15) only walled in three other nets.
    # (2026-11-25: the names were CostasLink's, SPI_SCLK and SPI_SDATA, so nothing went first on this board, and SPI_SCK
    # was walled in at the attenuator U204's pin 17 in most routes; G1_INJP, lane 1's injection, at C825 in every one.
    # DRONECHIRP_LEAD names them, in order: "" for none)
    first = tuple("/" + n for n in os.environ.get("DRONECHIRP_LEAD", "SPI_SCK,SPI_MOSI,G1_INJP").split(",") if n)
    # ROUTE_SEED perturbs the shortest-first order by up to 15 % a net (0: none).  The board is near what
    # the router can finish, and which nets get walled in moves with any small change; trying a few orders
    # side by side and keeping the seed that finishes is faster than nudging parts (Response 15)
    import random
    rng = random.Random(ROUTE_SEED)
    jitter = {n: (rng.uniform(0.85, 1.15) if ROUTE_SEED else 1.0) for n in sorted(kinds)}
    # DroneChirp-ECP5: the FPGA's and the eMMC's nets before the other signals (after the lead nets), shortest first: in
    # the first route by span alone, 78 of the FPGA's nets were walled in at their escapes' ends (1 mm past the body) by
    # nets routed earlier across the band round the package
    bga_nets = set(BGA.exits(plan_obj())) | set(BGA.emmc_exits(plan_obj()))
    def crossing(net):                            # (the routing agent: a net with pads both sides of the cold slot)
        ys = [pads.xy[k][1] for k in pads.of.get(net, []) if k in pads.xy]
        return bool(ys) and min(ys) < _O.TONGUE[2] < max(ys)
    sig_order = sorted([n for n, k in kinds.items() if k == "sig" and R.unrouted(n)],
                       key=lambda n: (first.index("/" + n.split("/")[-1]) if n.endswith(first) else len(first),
                                      0 if (LONG_FIRST and span(R, n) > LONG_SPAN) else 1,
                                      0 if (CROSS_FIRST and crossing(n)) else 1,
                                      0 if (BGA_FIRST and n in bga_nets) else 1, span(R, n) * jitter[n]))
    last_bga = ([n for n in sig_order if n in bga_nets] or [None])[-1]
    for net in sig_order:
        # (layout agent 3, 2026-11-26: more past 40 mm of span: the zone-bound lines from bank 3, 120-140 mm to the
        # pMCU and the zone, ran out of their budget in rp_bga, walled in nowhere)
        take(net, (SIG_W,), layer_cost=DIG_SIG if digital(net) else BOT, bbox_margin=20.0 * SIG_POP,
             max_pop=int(3 * POP * SIG_POP * max(1.0, span(R, net) / 40.0)))
        if STOP_AFTER_BGA and net == last_bga:
            # (the layout rework agent: an escape-plan trial ends here, with the full pass's order up to the BGA nets)
            bad_ = sorted(n.split("/")[-1] for n in bga_nets if n in kinds and R.unrouted(n))
            print("router: STOP_AFTER_BGA: %d of the %d escape nets in pieces after the full order up to them: %s" % (
                len(bad_), len(bga_nets), " ".join(bad_)), flush=True)
            for n_, why in R.failed:
                if n_ in bga_nets:
                    print("   FIRST PASS %s: %s" % (n_.split("/")[-1], why[:120]), flush=True)
            if os.environ.get("DRONECHIRP_SNAPSHOT"):
                R.board.Save(os.environ["DRONECHIRP_SNAPSHOT"])
            os._exit(0)
    if SIG_FIRST:
        heat_and_rails()
    if R.unrouted("GND") and not RP.ON:
        R.route_net("GND", SIG_W, layers=(0,), allow_via=False, max_pop=60000)     # the fill reaches the rest
    def in_pieces():
        return sum(1 for n in R.by_net if not n.startswith("<") and R.unrouted(n))
    print("router: %d nets in %.0f s; %d in pieces before the repair" % (len(order), time.time() - t0, in_pieces()), flush=True)
    for net, why in R.failed:
        print("   FIRST PASS %s: %s" % (net.split("/")[-1], why[:120]), flush=True)
    g = R.g
    for net in sorted(R.region):                  # where each walled-in search was shut in, layer by layer
        if not R.unrouted(net):
            continue
        cls, cells = R.region[net]
        box = {}
        for st in cells or ():
            L, k = divmod(st, g.n)
            x, y = g.pos(k)
            b = box.setdefault(L, [1e9, 1e9, -1e9, -1e9, 0])
            b[0], b[1], b[2], b[3], b[4] = min(b[0], x), min(b[1], y), max(b[2], x), max(b[3], y), b[4] + 1
        print("   POCKET %s: %s" % (net.split("/")[-1], "  ".join("%s %d cells (%.1f,%.1f)-(%.1f,%.1f)" % (
            RR.LAYERS[L], b[4], b[0], b[1], b[2], b[3]) for L, b in sorted(box.items()))), flush=True)
    if os.environ.get("DRONECHIRP_SNAPSHOT"):     # the board after the first pass, to look at what walled the failures in
        R.board.Save(os.environ["DRONECHIRP_SNAPSHOT"])
        print("router: snapshot after the first pass -> %s" % os.environ["DRONECHIRP_SNAPSHOT"], flush=True)
    if os.environ.get("DRONECHIRP_PARK"):          # (layout agent 7: the first pass kept, trials forked from it)
        _park(R, spec, order, kinds, os.environ["DRONECHIRP_PARK"], in_pieces())
    if os.environ.get("DRONECHIRP_FIRST_ONLY") == "1":   # (the routing agent, 2026-11-25: an A/B trial ends here; its
        # log's FIRST PASS and POCKET lines are what tools/route_fails.py reads, and no board is written)
        print("router: DRONECHIRP_FIRST_ONLY: stopping after the first pass, %d in pieces" % in_pieces(), flush=True)
        os._exit(0)
    if NEGOTIATE:
        # (layout agent 7, 2026-11-26) the negotiated rip-up (gen/negotiate.py) before the old repair, which then takes
        # what is left (the RF nets and the pairs, which negotiate leaves alone)
        import negotiate as NEG
        NEG.negotiate(R, spec, order, kinds, route_power, log=lambda m: print("router: " + m, flush=True))
        if os.environ.get("DRONECHIRP_OUT") and os.environ.get("DRONECHIRP_NEG_SNAP", "1") == "1":
            # (layout agent 8, 2026-11-27) the board as negotiated, before any later step can lose it (la7_c3's three
            # seeds died in the repair after 80 min of negotiation, 50 / 55 / 52 in pieces, and wrote no board)
            _p = os.path.join(os.environ["DRONECHIRP_OUT"], "neg.kicad_pcb")
            R.board.Save(_p)
            print("router: the negotiated board -> %s" % _p, flush=True)
    order_r = order
    if NEGOTIATE and os.environ.get("DRONECHIRP_REPAIR_AFTER_NEG", "fixed") == "fixed":
        # (layout agent 7, 2026-11-26) after the negotiation the old repair only for the nets it leaves alone (the RF
        # nets and the pairs routed as pairs): on la7_c1/c2 the full repair took 40-60 min a seed and joined nothing
        paired = {kw.get("hug_of") for _, kw in spec.values() if kw.get("hug_of")}
        paired = {n for n in R.by_net if n.split("/")[-1] in {str(x).split("/")[-1] for x in paired}}
        order_r = [n for n in order if kinds.get(n) == "rf" or spec.get(n, ((), {}))[1].get("hug_of") or n in paired]
        print("router: the old repair on the %d nets negotiate leaves alone (DRONECHIRP_REPAIR_AFTER_NEG=all: every net)"
              % len(order_r), flush=True)
    repair(R, spec, order_r)
    if in_pieces():
        # a wider rip-up for what is left (Response 15): twelve walls, two levels down
        print("router: %d in pieces; the wider repair" % in_pieces(), flush=True)
        repair(R, spec, order_r, rounds=2, most=12, depth=2)
    R.failed = [f for f in R.failed if R.unrouted(f[0])]
    print("router: %d in pieces after the repair" % in_pieces(), flush=True)
    if REWORK_WALLED and getattr(R, "rework_named", None):
        # (pod agent 24, 2026-12-18, E10) the pod's walled-set stage on the nets a rework step names (gen/walled.py)
        walled_step(R, spec, order, kinds)
        R.failed = [f for f in R.failed if R.unrouted(f[0])]
        print("router: %d in pieces after the walled sets" % in_pieces(), flush=True)
    nv = nt = 0
    for net in list(R.by_net):
        if net.startswith("<"):
            continue
        v, t = R.prune(net)
        nv += v; nt += t
    print("router: %d in pieces after the pruning" % in_pieces(), flush=True)
    wide = 0
    fine = set(fine_chips(pads))
    pins = [xy for (ref, num), xy in pads.xy.items() if ref in fine]
    for net, k in kinds.items():
        cw = ((1.5, 1.0, 0.6) if POWER_CLASS else ())
        cw = tuple(w for w in cw if w <= power_w(pamps.get(net, 0.3)) + 1e-9)
        if k == "pwr5" or net == HEAT_HEAD:
            wide += R.fatten(net, tuple(sorted(set(cw + RAILS_5V), reverse=True)), keep_narrow=pins)[0]
        elif k == "vin":
            wide += R.fatten(net, RAILS_VIN, keep_narrow=pins)[0]
        elif k == "pwr":
            wide += R.fatten(net, tuple(sorted(set(cw + RAILS_3V3), reverse=True)), keep_narrow=pins)[0]
    print("router: %d in pieces after the widening" % in_pieces(), flush=True)
    if POWER_CLASS:
        na, ns_ = power_stitch(R, pads, power_amps(R, pads))
        print("router: %d companion vias on the power class's routed layer changes; %d short of their count" % (na, ns_),
              flush=True)
    nn, nl = neck_clear(R)
    print("router: %d wide segments necked clear of other nets, %d still too close" % (nn, nl), flush=True)
    if RETURN_VIAS:
        a_, h_, n_ = return_vias(R, kinds)
        print("router: return vias: %d ground vias added beside fast-net vias, %d had one within 1.0 mm, %d without a spot"
              % (a_, h_, n_), flush=True)
    if SE_RETURN:
        se = se_return_vias(R)
        print("router: fast single-ended vias: %d ground vias added within %.1f mm, %d had one, %d keep their reference, "
              "%d without a spot, %d joined on one layer" % ((se[0], FV.SE_REACH) + se[1:]), flush=True)
    if GND_FINAL:
        # (Layout agent 7, ground-via helper, 2026-11-26) the pod's final pass (gen/gndfinal.py): a fast via still with
        # no ground via that joins the fills gets one, where need be by ripping up another net's router copper at the
        # spot and routing that net again (kept only whole; else put back exactly)
        import gndfinal as GF
        GF.run(R, spec, order, kinds, route_power, log=lambda m: print("router: " + m, flush=True))
    ns = 0
    for net in list(R.by_net):
        if not net.startswith("<") and net != "GND":
            ns += R.sweep(net)
    print("router: %d unused vias and %d loose tracks removed, %d rail tracks widened, %d loose ends swept; %d in pieces"
          % (nv, nt, wide, ns, in_pieces()), flush=True)


NEGOTIATE = os.environ.get("DRONECHIRP_NEGOTIATE", "1") == "1"   # (la7_p0: 126 -> 102, 128 -> 107 in one round; the old repair 126 -> 126)

# (pod agent 24, 2026-12-18, E10) DRONECHIRP_REWORK_WALLED=1: in a rework (gen/rework.py), after the repair, the signal
# nets the step names (its --rip list, a pair's partner too: R.rework_named) are routed together by negotiation, the pod's
# walled-set stage (gen/walled.py; the pod's gen/negotiate.py and its routes.negotiate_step, Pod layout agent 18): each
# sees the others' router copper as a cost, not a wall, and the set is kept only if fewer of them end in pieces (else
# every one gets its copper back exactly).  E8 on rp18 seed 4: the small walled sets swapped in every step (U412-AIN3 /
# CML_SNS_A, PHY_RX_CTL / ETH_RXD2, SM_VT / R523-Pad1).  Off by default: nothing below runs and no copper changes.
# Only the named nets, at most DRONECHIRP_WALLED_MOST (24), in the router's order; the rails, GND, the pours' nets, the
# RF nets, the pairs routed as pairs, the coupled legs and FAST_F's nets stay out (as the pod's negotiate_step).
REWORK_WALLED = os.environ.get("DRONECHIRP_REWORK_WALLED", "0") == "1"
WALLED_MOST = int(os.environ.get("DRONECHIRP_WALLED_MOST", "24"))


def walled_step(R, spec, order, kinds):
    import walled as WS
    named = set(R.rework_named)
    pour_nets = {it.net for it in R.items if it.what == "zone"}
    full = {nm.split("/")[-1]: nm for nm in R.nets}
    pair_nets = set()
    for n_, (w_, kw_) in spec.items():
        if kw_.get("hug_of") or kw_.get("coupled"):
            pair_nets.add(n_)
            for h_ in (kw_.get("hug_of"), kw_.get("coupled")):
                if h_:
                    pair_nets.add(full.get(str(h_).split("/")[-1], h_))
    fast_f = {full[x] for x in FAST_F if x in full} if FAST_F_ON else set()
    # (E10 v2) a named net laid before autoroute (local_first's chip-local nets, the fan-outs' joins) has no spec: its
    # kind's first-pass spec, as gen/negotiate.py's locals give it.  w1 (rp18 s4): U412-AIN3, PHY_RX_CTL and SM_VT, one
    # leg of each set that swapped, were left out for want of one, and the stage negotiated the other legs alone
    spec = dict(spec)
    for n_ in named:
        if n_ not in spec and kinds.get(n_) in ("sig", "bb"):
            spec[n_] = (((SIG_W,), dict(layer_cost=BOT, max_pop=400000)) if kinds[n_] == "sig" else
                        ((BB_W, SIG_W), dict(layer_cost=TOP, max_pop=400000)))
    ok_ = lambda q: q in spec and q != "GND" and kinds.get(q) in ("sig", "bb") and q not in pour_nets \
        and q not in pair_nets and q not in fast_f
    rank = {n: i for i, n in enumerate(order)}
    nets = sorted((n for n in named if ok_(n)), key=lambda n: (rank.get(n, len(rank)), n))[:WALLED_MOST]
    out = sorted(n.split("/")[-1] for n in named if n not in nets)
    print("router: walled sets: %d of the %d named nets negotiated together (%d in pieces): %s%s" % (
        len(nets), len(named), sum(1 for n in nets if R.unrouted(n)), " ".join(n.split("/")[-1] for n in nets),
        ("; left out (no spec, not a signal net, a pair's, a pour's or FAST_F's): " + " ".join(out)) if out else ""),
        flush=True)
    WS.negotiate(R, nets, lambda n: route_power(R, n, spec[n][0], **spec[n][1]),
                 log=lambda m, flush=True: print("router: " + m.strip(), flush=flush))


def _park(R, spec, order, kinds, d, n0):
    """(Layout agent 7, 2026-11-26) DRONECHIRP_PARK=<dir>: after the first pass, wait; each <dir>/<name>.req (lines
    VAR=value) forks a copy of this process that sets them, reloads gen/negotiate.py and runs negotiate.trial on the
    first pass as it stands, logging to <dir>/<name>.log.  <dir>/stop ends the wait (the trials run on; they are in
    this process group).  So one first pass (an hour) serves any number of repair trials."""
    import glob, importlib, signal
    if d == "1":                                  # (=1: <DRONECHIRP_OUT>/park, one per seed of a campaign)
        d = os.path.join(os.environ.get("DRONECHIRP_OUT", "."), "park")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "parked"), "w") as f:
        f.write("%d %d\n" % (os.getpid(), n0))
    print("router: parked after the first pass (%d in pieces); requests in %s" % (n0, d), flush=True)
    signal.signal(signal.SIGCHLD, signal.SIG_DFL)
    while not os.path.exists(os.path.join(d, "stop")):
        for req in sorted(glob.glob(os.path.join(d, "*.req"))):
            name = os.path.basename(req)[:-4]
            os.rename(req, req[:-4] + ".taken")
            env = [ln.strip().split("=", 1) for ln in open(req[:-4] + ".taken") if "=" in ln and not ln.startswith("#")]
            sys.stdout.flush(); sys.stderr.flush()
            pid = os.fork()
            if pid == 0:
                try:
                    fd = os.open(os.path.join(d, name + ".log"), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644)
                    os.dup2(fd, 1); os.dup2(fd, 2)
                    for k, v in env:
                        os.environ[k] = v
                    ex = dict(env).get("EXEC")
                    if ex:
                        # (Layout agent 11's long-nets helper) EXEC=<file.py> in a request: the fork runs that script on
                        # the parked state instead of a negotiation trial (R, spec, order, kinds, pads in its globals,
                        # with this module's own): one parked pass serves any number of search experiments
                        g_ = dict(globals())
                        g_.update(R=R, spec=spec, order=order, kinds=kinds, pads=R.pads, __file__=ex)
                        exec(compile(open(ex).read(), ex, "exec"), g_)
                    else:
                        import negotiate as NEG
                        importlib.reload(NEG)
                        NEG.trial(R, spec, order, kinds, log=lambda m: print(m, flush=True))
                except BaseException:
                    import traceback
                    traceback.print_exc()
                finally:
                    sys.stdout.flush(); sys.stderr.flush()
                    os._exit(0)
            print("router: trial %s forked (pid %d)" % (name, pid), flush=True)
        try:
            while os.waitpid(-1, os.WNOHANG)[0] > 0:
                pass
        except ChildProcessError:
            pass
        time.sleep(5)
    print("router: parked first pass stopped (%s/stop)" % d, flush=True)
    os._exit(0)


def join_near(R, kinds, reach):
    """Every connection of a signal net whose pads lie within `reach` of each other, shortest first,
    before any net is routed whole (Response 15).  A net is routed whole in the order of its span, so a
    board-wide net's 2 mm hop from a pin to its capacitor waited for the long nets, and they had fenced
    the pad in on the top and filled the layer underneath: VC's U112.7 to C156, the PI node's R126 to
    R127.  Each pair is searched only round itself; the top layer without a via first."""
    cands = []
    for net, k in kinds.items():
        if k not in ("sig", "bb") or not R.unrouted(net):
            continue
        pts = [(rp, xy) for g in R.groups(net) for rp, xy in R.pad_points(g).items()]
        for i, (a, pa) in enumerate(pts):
            for b, pb in pts[i + 1:]:
                d = math.hypot(pa[0] - pb[0], pa[1] - pb[1])
                if d <= reach:
                    cands.append((d, net, a, b))
    cands.sort()
    joined = 0
    for d, net, a, b in cands:
        groups = R.groups(net)
        ga = next((g for g in groups if a in R.pad_points(g)), None)
        gb = next((g for g in groups if b in R.pad_points(g)), None)
        if ga is None or gb is None or ga is gb:
            continue
        w = BB_W if kinds[net] == "bb" else SIG_W
        if R.route_between(net, ga, gb, w, layers=(0,), allow_via=False, max_pop=40000, margin=1.0) or \
                R.route_between(net, ga, gb, w, layer_cost=BOT, max_pop=80000, margin=2.0):
            joined += 1
    return joined, len(cands)


REPAIR_BUDGET = float(os.environ.get("DRONECHIRP_REPAIR_S", "5400"))   # each repair pass's wall-clock budget: the
# first rev B route spent six hours in its two passes and was killed before it saved anything (2026-11-24)


def repair(R, spec, order, rounds=2, most=6, depth=1):
    """Rip-up and reroute.  For each net still in pieces: route it again to see the
    pocket its search was walled into, take out the router's copper of the nets (`most`
    at most) that bound the pocket, route the walled-in net first and then those, in
    their first order; a net that ends in pieces then gets the same, `depth` levels
    down.  Kept if fewer of the nets touched end in pieces than before; otherwise every
    one of them gets its old copper back, exactly."""
    rank = {n: i for i, n in enumerate(order)}
    tried = set()

    def attempt(net, depth, saved, was):
        widths, kw = spec[net]
        R.region.pop(net, None)
        if route_power(R, net, widths, **kw):
            return [net]
        cls, region = R.region.get(net, (None, None))
        # (the pair-router helper, from the pod's fin6: a pair laid coupled is not ripped for another net; re-laid it took
        # minutes and could come back as two legs.  R.coupled_nets is empty with DRONECHIRP_PAIR_ROUTER off)
        keep_ = R.__dict__.get("coupled_nets", ())
        walls = [n for n in R.walls(net, cls, region) if n in spec and n not in saved and n not in keep_][:most] \
            if region else []
        if not walls or (net, tuple(walls)) in tried:
            return [net]
        tried.add((net, tuple(walls)))
        for n in walls:
            saved[n] = R.routed_copper(n)
            was[n] = R.unrouted(n) > 0
            R.rip(n)
        # (layout agent 8, 2026-11-27) walls outside `order` (REPAIR_AFTER_NEG=fixed passes only the nets negotiate leaves
        # alone) last: rank.get gave None for them and the sort raised, after the walls were ripped (la7_c3: all 3 seeds died)
        group = [net] + sorted(walls, key=lambda n: rank.get(n, len(rank)))
        for n in group:
            widths, kw = spec[n]
            route_power(R, n, widths, **kw)
        touched = list(group)
        if depth > 0:
            for n in group:
                if R.unrouted(n):
                    touched += attempt(n, depth - 1, saved, was)
        return touched

    t_end = time.time() + REPAIR_BUDGET
    for rnd in range(rounds):
        fixed = 0
        for net in [n for n in order if R.unrouted(n)]:
            if not R.unrouted(net):
                continue
            if time.time() > t_end:
                print("   repair: out of its %.0f s budget (DRONECHIRP_REPAIR_S)" % REPAIR_BUDGET, flush=True)
                return
            t = time.time()
            saved, was = {net: R.routed_copper(net)}, {net: True}
            nfail = len(R.failed)
            try:
                attempt(net, depth, saved, was)
            except Exception as e:                # (layout agent 8) never lose the board to a repair step: put back
                import traceback
                traceback.print_exc()
                print("   repair %s: FAILED (%s); its rips put back" % (net.split("/")[-1], e), flush=True)
                for n in saved:
                    R.rip(n)
                    R.restore(n, saved[n])
                R.failed = R.failed[:nfail]
                continue
            before = sum(1 for n in saved if was[n])
            after = sum(1 for n in saved if R.unrouted(n))
            if after < before:
                fixed += before - after
                verdict = "kept"
            else:
                for n in saved:
                    R.rip(n)
                    R.restore(n, saved[n])
                R.failed = R.failed[:nfail]
                verdict = "undone"
            if len(saved) > 1:
                print("   repair %s: ripped %s; %d -> %d in pieces, %s (%.0f s)"
                      % (net.split("/")[-1], " ".join(n.split("/")[-1] for n in saved if n != net), before, after,
                         verdict, time.time() - t), flush=True)
        if not fixed:
            break


# ---------------------------------------------------------------------------------------------
def build(board, fps, netinfo, P, B, planned_only=False, rework=None):
    """gen/board.py's copper stage: the router over the placed board, the planned copper, the router's nets,
    the fills and the launch voids.  Returns the Router."""
    # DroneChirp-ECP5: the grid from the digital region's top edge (y -80) to the far end
    R = RT.Router(board, P, B, PL.BOARD["w"], PL.BOARD["h"] - _O.DIG_Y0, x0=0.0, y0=_O.DIG_Y0)
    R.gnd_spot_ok = lambda x, y: gnd_halo_ok(R, x, y)        # (the gates helper: Router.fanout's ground vias, FAST_HALO)
    R.net_clear = {n: 0.2 for n in R.nets if VIN_RE.search(n)}     # Power_VIN's clearance (gen/project.py), pads too
    # (ECP5 layout agent 12, 2026-12-01; the owner's JLCPCB multilayer guide, "3W spacing applied to all clocks and data
    # strobes"; rules_check spacing_3w) DRONECHIRP_SPACING_HS=<mm>: the HS class's single-ended nets (SDRAM, RGMII, SD,
    # eMMC: 0.127 mm, so 3W centre to centre is 0.25 mm edge to edge) keep this from other nets.  Off by default (0): a
    # router trial first.  Not for pairs: a net's clearance applies to its partner leg too.
    if SPACING_HS > 0:
        import fnmatch as _fn, project as _PJ
        hs_pats = [p_ for c_, p_ in _PJ.PATTERNS if c_ == "HS"]
        for n in R.nets:
            if any(_fn.fnmatchcase(n, p_) for p_ in hs_pats):
                R.net_clear[n] = max(R.net_clear.get(n, 0.0), SPACING_HS)
        print("copper: SPACING_HS %.2f mm on %d HS nets" % (SPACING_HS, sum(1 for n in R.net_clear if R.net_clear[n] == SPACING_HS)), flush=True)
    R.load_pads()
    pads = Pads(board, B)
    R.pads = pads
    # (Layout agent 11's long-nets helper) the rails' sense-only pads (gen/railplan.sense_pads); empty with the knob off
    pads.sense = RP.sense_pads(board, lambda n: net_kind(pads, n) in RP.RAIL_KINDS) if RP.ON else set()
    if RP.ON:
        _sn = collections.Counter(pads.net[k].split("/")[-1] for k in pads.sense)
        print("copper: RAIL PLAN: %d sense-only pads on %d rail nets keep their fan-out and are tapped thin: %s" % (
            len(pads.sense), len(_sn), " ".join("%s:%d" % kv for kv in sorted(_sn.items()))), flush=True)
    out = plan_and_route(R, pads, planned_only=planned_only, rework=rework)
    bridge_width_step(R)                          # (Layout agent 10: 8 layers, In2 50 ohm over the bridges 0.28 mm)
    drop_orphan_pours(R)
    ground_fills(R)
    rf_voids(R, pads)
    board.BuildConnectivity()
    R.summary = out
    return R
