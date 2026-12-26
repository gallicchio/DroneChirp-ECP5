#!/usr/bin/env python3
"""The 5.8 GHz launches as the GERBERS have them (Prompt 32: "make sure that all 5-6 GHz connectors have proper
capacitance and inductance in the gerbers").  Reads the plotted copper layers, not the board file, because the
board file's rules and settings are what the plot interprets, and a rule that never matched left build 36's
SMA antipads at 1.8 mm while the design said 4 mm.

    python3 tools/launch_check.py [gerber directory]        default mfg/release/gerbers

For every 5.8 GHz SMA (gen/routes.LAUNCH_SMAS): no pad flash at the centre pin on In1 or In2 (the rings were
removed), and no plane copper within LAUNCH_R - 0.05 mm of the pin centre on In1, In2 and B.Cu (and on In3 and In4
on six layers, when their gerbers are there).  For every
relieved RF pad (gen/routes.RELIEF_PADS): no In1 copper within half the pad plus VOID_MARGIN - 0.05 of its
centre.  Exit 1 with the list of what fails; writes hardware/checks/launches.json.

And from the board file (both DroneChirp boards since 2026-11-25, six layers): every In2 segment of the 50 ohm
stripline width (sim/rf_lines.IN2_W, 0.22 mm) has In3's GND fill directly under its whole length and at least
IN2_REF_K (3) widths beyond each edge, which that width assumes (0.2028 mm to In3, 0.4 mm to In1).  Points within a
via's pad plus 0.25 mm of a via of the line's own net (its layer change, which the fill must clear) are not sampled.

    python3 tools/launch_check.py --in2 [board.kicad_pcb]   the In2 check alone, on any routed board

And (2026-11-26, S3's cavity analysis; docs/SIMULATION_PLAN.md section 5 (f)) every via of a fast net (each leg of every
pair in sim/pair_skew.py's list for the board, and the injection lines) has a GND via within 1.0 mm, and (the same day,
the coordinator) that via's pad overlaps every ground fill round it by 0.15 mm or more ("GND VIA UNJOINED: n"):

    python3 tools/launch_check.py --return-vias [board.kicad_pcb]

And (2026-11-26, parity item P29, S2e's GNSS p5 EM result) the GNSS keep-out: every segment and via of a fast net
(as --return-vias) is at least KEEP_LINE (3 mm, edge to edge) from a GNSS input line (jack to LNA input) on F or B and
KEEP_JACK (5 mm) from a GNSS jack's centre; it crosses an input line only on an inner layer, at CROSS_MIN_DEG (60 deg)
or more, under solid In1 GND; no fast via sits inside a GNSS can or within 5 mm of a jack.  Per board: GNSS_KEEPOUT.

    python3 tools/launch_check.py --gnss-keepout [board.kicad_pcb] [--name DroneChirp-ECP5] [--json OUT]

And (2026-12-01, the coordinator's shared option; ECP5 Layout agent 11's gates helper) the outer layers' reference: every
track of the RF and DIFF net classes on F.Cu has the ground plane's fill on the next layer down (In1) under its whole
length and out across its coplanar gap (its edge + OUTER_REF_GAP), and on B.Cu the same on the next layer up (In4 on six
layers, In6 on eight).  Not sampled: points inside a designed no-fill rule area on that plane (names starting
"launch ", "mmcx ", "bridge "), inside an ANTIPAD:<net> area of the track's own net or its P/N partner's, or within a
via's pad + 0.25 mm of a via of its own net or its partner's.  (On eight layers gen/antipads.py holes In1 beside every
F-to-In2 fast via, which is why this is checked.)

    python3 tools/launch_check.py --outer-ref [board.kicad_pcb] [--json OUT]

And (2026-12-01, folded in from S5's tools/pair_planes.py, strategy review B's finding B5) every stretch of a
differential pair (sim/pair_skew.py's list) with no solid plane on the copper layer next to it: "none" on an inner
layer, an outer layer's one neighbour missing, "one-sided", or at a plane's "edge"; --gate exits 1 on any "none".
Its section below has the full description; tools/pair_planes.py is a shim with the same command line and imports.

    python3 tools/launch_check.py --pair-planes [board.kicad_pcb] [--name ...] [--json OUT] [--patch LAYER:x0,y0,x1,y1 ...]
        [--frame board|kicad] [--min-mm MM] [--gate] [--all] [--solve CLASSES.json [--also CLASS ...]] [-j N]
"""
import os, re, sys, math, json, glob
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "gen"))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "sim"))
import board_info as BI
from sexp import parse, kids, kid, val, num
import board_frame as BF


def gerber(path):
    """(flashes [(x, y, aperture)], regions [[(x, y), ...]]) in mm."""
    txt = open(path, encoding="utf-8", errors="replace").read()
    fs = re.search(r"%FSLAX(\d)(\d)Y(\d)(\d)\*%", txt)
    sc = 10 ** int(fs.group(2))
    ap = {}
    for m in re.finditer(r"%ADD(\d+)([A-Z]),([\d.X]+)\*%", txt):
        ap[m.group(1)] = (m.group(2), [float(v) for v in m.group(3).split("X")])
    cur, flashes, regions, inreg, poly, x, y = None, [], [], False, [], 0.0, 0.0
    for line in txt.splitlines():
        if line.startswith("D") and line.endswith("*") and line[1:-1].isdigit():
            cur = line[1:-1]
            continue
        if line == "G36*":
            inreg, poly = True, []
            continue
        if line == "G37*":
            inreg = False
            regions.append(poly)
            continue
        m = re.match(r"(?:X(-?\d+))?(?:Y(-?\d+))?D0([123])\*", line)
        if not m:
            continue
        if m.group(1):
            x = int(m.group(1)) / sc
        if m.group(2):
            y = int(m.group(2)) / sc
        if inreg and m.group(3) in "12":
            poly.append((x, y))
        elif m.group(3) == "3":
            flashes.append((x, y, ap.get(cur)))
    return flashes, regions


def inside(px, py, poly):
    ok, n = False, len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        if (y1 > py) != (y2 > py) and px < x1 + (py - y1) * (x2 - x1) / (y2 - y1):
            ok = not ok
    return ok


def nearest_copper(px, py, regions, rmax=4.0):
    """The smallest radius from (px, py) at which a sampled circle meets a filled region, or None."""
    polys = [p for p in regions if len(p) > 2]
    r = 0.3
    while r <= rmax:
        for a in range(0, 360, 10):
            qx, qy = px + r * math.cos(math.radians(a)), py + r * math.sin(math.radians(a))
            if any(inside(qx, qy, p) for p in polys):
                return r
        r += 0.05
    return None


def pad_centres(pcb):
    """(ref, pad) -> (x, y, w, h) in the gerber frame (mm from the board's bottom-left corner, y up), from the
    board file's footprints.  The gerbers are plotted from the file's drill/place origin (mfg/make_release.py), so the
    frame is taken from the file too (2026-12-01; until then from BI.ORIGIN and BI.BOARD_H, which say the same for a
    board gen/board.py made).  The file is read in the design frame (tools/board_frame.py), its origin with it."""
    out = {}
    doc, _ = BF.parse(pcb)
    H = float(BI.BOARD_H) if hasattr(BI, "BOARD_H") else 100.0
    su = kid(doc, "setup")
    au = kid(su, "aux_axis_origin") if su is not None else None
    ax, ay = (num(au, 1), num(au, 2)) if au is not None else (BI.ORIGIN[0], BI.ORIGIN[1] + H)
    for fp in kids(doc, "footprint"):
        ref = next((val(p, 2) for p in kids(fp, "property") if val(p, 1) == "Reference"), None)
        at = kid(fp, "at")
        fx, fy = num(at, 1), num(at, 2)
        rot = num(at, 3) if len(at) > 3 else 0.0
        c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot))
        for pad in kids(fp, "pad"):
            number = str(val(pad))
            pat = kid(pad, "at")
            dx, dy = num(pat, 1), num(pat, 2)
            sz = kid(pad, "size")
            w, h = num(sz, 1), num(sz, 2)
            # KiCad: y down on the page, a positive angle turns counter-clockwise on the screen
            x = fx + dx * c + dy * s
            y = fy - dx * s + dy * c
            key = (ref, number)
            if key not in out:                     # a connector's several ground pads share a number: keep the first
                out[key] = (x - ax, ay - y, w, h)
    return out


IN2_REF_K = 3.0        # In3's fill this many line widths beyond each edge of an In2 50 ohm line (the coordinator, 2026-11-25)


# (ECP5 Layout agent 10, 2026-11-27, parity P31: each board's own stack, read from the board file's layer table) a
# six-layer board (the pod; JLC06161H-7628) is checked exactly as before; an eight-layer one (DroneChirp-ECP5 on
# JLC08161H-7628, sim/em_lib/stacks.py) has its In2 50 ohm lines between two solid planes, In1 above and In3 below (both
# checked), its In2 lines over a slot bridge (In3-In6 cut there) widened to the bridge's 50 ohm width over In1 alone,
# and its ground planes In1, In3 and In6 (In4 is the supplies' layer)
def _stacks():
    import importlib.util
    m = sys.modules.get("_lc_stacks")
    if m is None:
        spec = importlib.util.spec_from_file_location("_lc_stacks", os.path.join(ROOT, "sim", "em_lib", "stacks.py"))
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        sys.modules["_lc_stacks"] = m
    return m


def board_stack(pcb):
    """(copper layers top-down, the ground layers that shield a crossing, [(In2 50 ohm width, its reference layers)])
    for the board file `pcb`."""
    ST = _stacks()
    S = ST.STACKS[ST.for_board(pcb)]
    if S["n_cu"] == 6:
        import rf_lines
        return (["F.Cu", "In1.Cu", "In2.Cu", "In3.Cu", "In4.Cu", "B.Cu"], ("In1.Cu", "In3.Cu", "In4.Cu"),
                [(rf_lines.IN2_W if S["name"] == getattr(rf_lines, "STACK_NAME", S["name"]) else S["lines"]["In2"]["w50"],
                  ("In3.Cu",))])
    L = S["lines"]
    return (ST.copper(S["name"]), tuple(S["planes"]),
            [(L["In2"]["w50"], tuple(L["In2"]["ref"])), (L["In2"]["pair"][0], tuple(L["In2"]["ref"])),
             (L["In2_bridge"]["w50"], tuple(L["In2_bridge"]["ref"]))])


def accepted_entry(net, layer, ref_layer, a, b, n_bad):
    """The entry of gen/board_info.ACCEPTED (optional; none by default) that accepts this In2 failure, else None.
    (pod agent 24, 2026-12-18; DECISIONS 2026-12-18, blocker 1.)  A board lists, with the DECISIONS that accept them, the
    items it is released with.  An entry is narrow: the check ("in2"), the net (its last path part), the line's layer,
    the reference layer it lacks, both ends of the segment within tol mm (either way round, in the design frame this
    check reads the board file in: tools/board_frame.py), and no more failing points than max_points.  Anything
    else, or the same item grown, still fails."""
    for e in getattr(BI, "ACCEPTED", None) or ():
        if (e.get("check"), e.get("net"), e.get("layer"), e.get("ref_layer")) != ("in2", net.split("/")[-1], layer, ref_layer):
            continue
        p, q = e["segment"]
        t = e["tol"]
        near = lambda u, v: math.hypot(u[0] - v[0], u[1] - v[1]) <= t
        if ((near(a, p) and near(b, q)) or (near(a, q) and near(b, p))) and n_bad <= e["max_points"]:
            return e
    return None


def in2_reference_all(pcb, k=IN2_REF_K, accepted=None):
    """in2_reference for each of the board's In2 50 ohm widths and each of its reference layers (board_stack).
    accepted: as in2_reference."""
    rows, fails = [], []
    lines = board_stack(pcb)[2]
    for i, (w0, refs) in enumerate(lines):
        for ref in refs:
            # (2026-12-01, S5's 2D solve by way of the coordinator: an In2 pair at 0.12 / 0.15 over a slot bridge, In1 its
            # only plane, is 105.9 ohm, and a 9 mm crossing reflects -25 dB to 5 GHz) a coupled pair crosses the bridges
            # on In2 at its normal width with no step: a pair-width leg's points inside a "bridge ..." rule area are
            # checked against In1 alone.  The single-ended 50 ohm lines keep their 0.28 mm bridge width
            br = len(lines) == 3 and i == 1 and ref != refs[0]
            r, f = in2_reference(pcb, ref_layer=ref, k=k, w0=w0, bridge_free=br, accepted=accepted)
            for x in r:
                x["ref"] = ref
            rows += r
            fails += f
    return rows, fails


class _Fill:
    """A layer's filled polygons (KiCad saves them fractured: simple polygons, no holes), with each polygon's edges
    binned by y for a fast point-in-polygon test."""
    BIN = 0.5

    def __init__(self, polys):
        self.polys = []
        for pts in polys:
            if len(pts) < 3:
                continue
            xs, ys = [q[0] for q in pts], [q[1] for q in pts]
            bins = {}
            for a, b in zip(pts, pts[1:] + pts[:1]):
                if a[1] == b[1]:
                    continue
                for k in range(int(math.floor(min(a[1], b[1]) / self.BIN)), int(math.floor(max(a[1], b[1]) / self.BIN)) + 1):
                    bins.setdefault(k, []).append((a, b))
            self.polys.append(((min(xs), min(ys), max(xs), max(ys)), bins))

    def covers(self, x, y):
        k = int(math.floor(y / self.BIN))
        for (x0, y0, x1, y1), bins in self.polys:
            if not (x0 <= x <= x1 and y0 <= y <= y1):
                continue
            ok = False
            for (ax, ay), (bx, by) in bins.get(k, ()):
                if (ay > y) != (by > y) and x < ax + (y - ay) * (bx - ax) / (by - ay):
                    ok = not ok
            if ok:
                return True
        return False


_DOC = {}


def _doc(pcb):
    """The board file parsed once (several checks read it)."""
    key = (os.path.abspath(pcb), os.path.getmtime(pcb))
    if key not in _DOC:
        _DOC.clear()
        _DOC[key] = BF.parse(pcb)[0]        # in the design frame, as extract_rf.load() is (tools/board_frame.py)
    return _DOC[key]


def in2_reference(pcb, ref_layer="In3.Cu", ref_net="GND", k=IN2_REF_K, w0=None, bridge_free=False, accepted=None):
    """The In2 50 ohm segments and the fill under them (the module's docstring).  Returns (rows, failures).
    bridge_free: points inside a "bridge ..." no-fill rule area on ref_layer are not sampled (in2_reference_all).
    accepted: None (every caller but the release's main), or a list: a failure gen/board_info.ACCEPTED accepts
    (accepted_entry) goes into it as (failure, entry) instead of into the failures."""
    import rf_lines
    w0 = rf_lines.IN2_W if w0 is None else w0
    doc = _doc(pcb)
    netname = {}
    for n in kids(doc, "net"):
        if len(n) > 2:
            netname[str(val(n, 1))] = str(val(n, 2))
    name = lambda node: (lambda v: netname.get(str(v), str(v)))(val(kid(node, "net"), 1)) if kid(node, "net") is not None else ""
    segs, vias, polys = [], [], []
    for s in kids(doc, "segment"):
        if val(kid(s, "layer"), 1) == "In2.Cu" and abs(num(kid(s, "width"), 1) - w0) < 0.003:
            a, b = kid(s, "start"), kid(s, "end")
            segs.append((name(s), (num(a, 1), num(a, 2)), (num(b, 1), num(b, 2)), num(kid(s, "width"), 1)))
    for v in kids(doc, "via"):
        at = kid(v, "at")
        vias.append((name(v), num(at, 1), num(at, 2), num(kid(v, "size"), 1)))
    antipads = []        # (the ECP5 board's layout agent 5, 2026-11-26) gen/antipads.py's rule areas "ANTIPAD:<net>"
    bridges = []         # (bridge_free) the "bridge ..." rule areas on ref_layer: (bbox, points)
    for z in kids(doc, "zone"):
        zn = kid(z, "name")
        zn = str(val(zn, 1)) if zn is not None else ""
        if bridge_free and zn.startswith("bridge ") and kid(z, "keepout") is not None:
            zl = kid(z, "layer") if kid(z, "layer") is not None else kid(z, "layers")
            if zl is not None and ref_layer in [str(val(zl, i)) for i in range(1, len(zl))] and kid(z, "polygon") is not None:
                pts = [(num(q, 1), num(q, 2)) for q in kids(kid(kid(z, "polygon"), "pts"), "xy")]
                if pts:
                    bridges.append(((min(x for x, _ in pts), min(y for _, y in pts), max(x for x, _ in pts),
                                     max(y for _, y in pts)), pts))
            continue
        if zn.startswith("ANTIPAD:"):
            zl = kid(z, "layer") if kid(z, "layer") is not None else kid(z, "layers")
            if zl is not None and ref_layer in [str(val(zl, i)) for i in range(1, len(zl))]:
                pts = [(num(q, 1), num(q, 2)) for q in kids(kid(kid(z, "polygon"), "pts"), "xy")]
                if pts:
                    cx, cy = sum(x for x, _ in pts) / len(pts), sum(y for _, y in pts) / len(pts)
                    antipads.append((zn[len("ANTIPAD:"):], cx, cy, max(math.hypot(x - cx, y - cy) for x, y in pts)))
            continue
        if name(z) != ref_net:
            continue
        for fp in kids(z, "filled_polygon"):
            if val(kid(fp, "layer"), 1) == ref_layer:
                polys.append([(num(q, 1), num(q, 2)) for q in kids(kid(fp, "pts"), "xy")])
    fill = _Fill(polys)
    partners = {}
    try:
        import pair_skew as _PS
        bn = os.path.basename(pcb)
        bname = "DroneChirp-ECP5" if "ECP5" in bn else ("DroneChirp-TXR" if "TXR" in bn else BI.NAME)
        for row in _PS.PAIRS_BY_BOARD.get(bname, []):
            a_, b_ = row[3][0].split("/")[-1], row[4][0].split("/")[-1]
            partners[a_], partners[b_] = b_, a_
    except Exception as e:                       # (no pair list: the partner rule is off, as before)
        print("launch_check --in2: no pair list (%s); partner vias not exempted" % e)
    rows, fails = [], []
    for net, a, b, w in segs:
        L = math.hypot(b[0] - a[0], b[1] - a[1])
        if L < 1e-6:
            continue
        ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
        own = [(x, y, d / 2 + 0.25) for n, x, y, d in vias if n == net]
        # a fast via's antipad (gen/antipads.py, the line's own exit) holes the reference layer round it: the points
        # inside its circle (plus the fill's 0.05 mm of smoothing) are the line's own, as its via's are; beyond it they count
        # (and its pair partner's: a pair's two vias are one transition, 0.5 mm apart, so either leg's hole reaches the
        # other's line; "Net-(U103-Q0)"/"Net-(U103-Q0_N)", "CLK_SM_P"/"CLK_SM_N")
        pair = lambda n: re.sub(r"_[PN](?=\)?$)", "", n.split("/")[-1])
        own += [(x, y, r + 0.05) for n, x, y, r in antipads if n == net or pair(n) == pair(net)]
        # (layout agent 8, 2026-11-27, the coordinator's rule) and its P/N partner's vias, at the same radius as its own: a
        # coupled pair's two vias are one transition, and the partner's drill holes In3 0.5-0.8 mm from this leg (CLK_SM
        # on la7_c4: 22 failures, all but one at its own via pairs).  Only pair_skew's rows name a partner.
        mate = partners.get(net.split("/")[-1])
        if mate:
            own += [(x, y, d / 2 + 0.25) for n, x, y, d in vias if n.split("/")[-1] == mate]
        reach = w / 2 + k * w
        offs = [0.0, w / 2, -w / 2, w / 2 + k * w / 2, -(w / 2 + k * w / 2), reach, -reach]
        n_pts, bad = 0, []
        steps = max(1, int(math.ceil(L / 0.1)))
        for i in range(steps + 1):
            t = L * i / steps
            cx, cy = a[0] + ux * t, a[1] + uy * t
            for o in offs:
                px, py = cx - uy * o, cy + ux * o
                if any(math.hypot(px - x, py - y) < r for x, y, r in own):
                    continue
                if bridges and any(bx0 - 0.06 <= px <= bx1 + 0.06 and by0 - 0.06 <= py <= by1 + 0.06 and any(
                        inside(px + ex, py + ey, pts) for ex, ey in ((0, 0), (0.06, 0), (-0.06, 0), (0, 0.06), (0, -0.06)))
                        for (bx0, by0, bx1, by1), pts in bridges):
                    continue                      # (over a slot bridge: this plane is cut there by design; In1 is checked)
                n_pts += 1
                if not fill.covers(px, py):
                    bad.append((round(px, 2), round(py, 2), round(o, 2)))
        rows.append(dict(net=net, a=[round(a[0], 2), round(a[1], 2)], b=[round(b[0], 2), round(b[1], 2)], w=w,
                         points=n_pts, uncovered=len(bad), first=bad[0] if bad else None))
        if bad:
            msg = ("%s: In2 line (%.2f, %.2f)-(%.2f, %.2f), %.2f mm: %d of %d points without %s %s fill under or "
                   "%.0f widths beside it, first at (%.2f, %.2f), %.2f mm off its centre"
                   % (net.split("/")[-1], a[0], a[1], b[0], b[1], w, len(bad), n_pts, ref_layer, ref_net, k, *bad[0]))
            e = accepted_entry(net, "In2.Cu", ref_layer, a, b, len(bad)) if accepted is not None else None
            if e:
                accepted.append((msg, e))
            else:
                fails.append(msg)
    if not polys:
        fails.append("no %s %s fill in %s (unfilled board?)" % (ref_layer, ref_net, os.path.basename(pcb)))
    return rows, fails


def main_in2(argv):
    pcb = argv[2] if len(argv) > 2 else BI.PCB
    rows, fails = in2_reference_all(pcb)
    refs = sorted({r for _, rs in board_stack(pcb)[2] for r in rs}, key=lambda s: int(s[2]))
    rows_ = list({(r["net"], tuple(r["a"]), tuple(r["b"])): r for r in rows}.values())   # (each segment once)
    print("launch_check --in2: %d In2 50 ohm segments (%.0f mm) in %s" % (len(rows_), sum(math.hypot(r["b"][0] - r["a"][0], r["b"][1] - r["a"][1]) for r in rows_), os.path.relpath(pcb, ROOT) if pcb.startswith(ROOT) else pcb))
    for f in fails:
        print("  - " + f)
    print("launch_check --in2: %s" % ("%d failure(s)" % len(fails) if fails else "every one over %s ground fill, %.0f widths each side"
                                      % ("In3's" if refs == ["In3.Cu"] else " and ".join(r.split(".")[0] + "'s" for r in refs), IN2_REF_K)))
    return 1 if fails else 0

RETURN_REACH = 1.0                       # mm: a ground via this near every fast signal via (SIMULATION_PLAN.md 5 (f))
RETURN_NAMES = ("INJ",)                  # besides every leg of every pair in sim/pair_skew.py: the injection lines


GROUND_JOIN = 0.15                       # mm: a return via's pad over each ground fill it passes, at least
# (pod agent 24, 2026-12-16; DECISIONS 2026-12-16 13:21 and 21:51, ruling 2: a Phase 2 gate change, behind the flag)
# DRONECHIRP_RV_REFPLANES=1: a return via is judged against the transition's own reference planes, not every ground fill
# round it.  For each layer the fast net's copper leaves the via on, the reference planes are the nearest plane above
# and the nearest below that copper (walking outward through the stack from its layer, the first layer whose GND fill,
# or another net's pour, lies under the net's copper RV_NEAR from the via); the ground via must join the GND ones among
# them.  B.Cu, say, is no reference of an F <-> In3 transition (G1_MQB), nor any cut layer of a slot bridge (TX0_P).
# A via whose copper leaves on fewer than two layers is judged on every layer, as before.  Off: as before, exactly.
RV_REFPLANES = os.environ.get("DRONECHIRP_RV_REFPLANES", "") == "1"
RV_NEAR = (0.5, 1.5)                     # mm from the fast via: where its copper's planes are read
RV_STEP = 0.1                            # mm: the sampling step along that copper


def _rv_refs(B, v, stack, fills, pours):
    """(the layers the fast via v's own net leaves it on, their GND reference layers, their other-net pour layers), or
    None when the net's copper leaves on fewer than two layers."""
    x, y, r = v["x"], v["y"], v["size"] / 2
    lo, hi = RV_NEAR
    on, pts = set(), {}
    for s in B["segs"]:
        if s["net"] != v["net"] or s["layer"] not in stack:
            continue
        (ax, ay), (bx, by) = s["a"], s["b"]
        if any(math.hypot(px - x, py - y) <= r for px, py in (s["a"], s["b"])):
            on.add(s["layer"])
        n = max(1, int(math.ceil(math.hypot(bx - ax, by - ay) / RV_STEP)))
        for i in range(n + 1):
            px, py = ax + (bx - ax) * i / n, ay + (by - ay) * i / n
            if lo <= math.hypot(px - x, py - y) <= hi:
                pts.setdefault(s["layer"], []).append((px, py))
    for k, p in B["pads"].items():                # (a via in an SMD pad of its own net: the pad's side)
        if p["net"] == v["net"] and math.hypot(p["x"] - x, p["y"] - y) <= max(p["w"], p["h"]) / 2:
            L = B["fps"].get(k[0], {}).get("layer")
            if L in stack:
                on.add(L)
    if len(on) < 2:
        return None
    ring = [(x + R * math.cos(a), y + R * math.sin(a)) for R in (lo + 0.1, (lo + hi) / 2, hi - 0.1)
            for a in (k * math.pi / 8 for k in range(16))]
    gnd, other = set(), set()
    for L in on:
        P = pts.get(L) or ring                    # (no copper of its own out there: the ring round the via)
        i = stack.index(L)
        for d in (-1, 1):
            j = i + d
            while 0 <= j < len(stack):
                M = stack[j]
                if M in fills and any(fills[M].covers(px, py) for px, py in P):
                    gnd.add(M)
                    break
                if M in pours and any(pours[M].covers(px, py) for px, py in P):
                    other.add(M)
                    break
                j += d
    return sorted(on, key=stack.index), sorted(gnd, key=stack.index), sorted(other, key=stack.index)


def _ground_fills(pcb, other=False):
    """{layer: _Fill} of the GND zones' filled polygons (other=True: every other net's zone outlines, the supply pours'
    areas; rule areas are not zones of a net and are left out)."""
    doc = _doc(pcb)
    netname = {}
    for n in kids(doc, "net"):
        if len(n) > 2:
            netname[str(val(n, 1))] = str(val(n, 2))
    polys = {}
    for z in kids(doc, "zone"):
        zn = kid(z, "net")
        is_gnd = True
        if zn is None or netname.get(str(val(zn, 1)), str(val(zn, 1))).split("/")[-1] != "GND":
            nm = kid(z, "net_name")
            if nm is None or str(val(nm, 1)) != "GND":
                is_gnd = False
        if is_gnd == other:
            continue
        if other:                                 # (a pour's area: its outline, which its own fill backs off inside)
            if kid(z, "keepout") is not None or zn is None or str(val(zn, 1)) in ("0", ""):
                continue                          # (a rule area, or no net)
            for pg in kids(z, "polygon"):
                for L in [str(val(kid(z, "layer"), 1))] if kid(z, "layer") is not None else []:
                    polys.setdefault(L, []).append([(num(q, 1), num(q, 2)) for q in kids(kid(pg, "pts"), "xy")])
            continue
        for fp in kids(z, "filled_polygon"):
            L = str(val(kid(fp, "layer"), 1))
            polys.setdefault(L, []).append([(num(q, 1), num(q, 2)) for q in kids(kid(fp, "pts"), "xy")])
    return {L: _Fill(p) for L, p in polys.items()}


def _unjoined_layers(fills, x, y, r):
    """The ground layers whose fill stands round (x, y) (within 1.0-1.3 mm) but does not reach within r - GROUND_JOIN of
    it (a via pad of radius r there would overlap the fill by less than GROUND_JOIN)."""
    bad = []
    for L, f in sorted(fills.items()):
        ring = [(x + R * math.cos(a), y + R * math.sin(a)) for R in (1.0, 1.3) for a in (k * math.pi / 8 for k in range(16))]
        if not any(f.covers(px, py) for px, py in ring):
            continue                              # (no fill of this layer here: nothing to join)
        rr = max(0.0, r - GROUND_JOIN)
        pts = [(x, y)] + [(x + rr * math.cos(a), y + rr * math.sin(a)) for a in (k * math.pi / 8 for k in range(16))]
        if not any(f.covers(px, py) for px, py in pts):
            bad.append(L)
    return bad


def return_vias(pcb, name=None):
    """Every via of a fast net (each leg of every pair in sim/pair_skew.py's list for this board, through its series
    parts, and the injection lines) has a GND via within RETURN_REACH (S3's cavity analysis, 2026-11-26).  Returns
    (fast vias, failures)."""
    import pair_skew as PS
    bd = PS.Board(pcb)
    nets = set()
    for pair in PS.PAIRS_BY_BOARD.get(name or BI.NAME, []):
        for spec in pair[3:5]:
            try:
                nets.update(h["net"] for h in bd.leg(spec) if "net" in h)
            except (ValueError, KeyError, StopIteration):
                pass
    vias = bd.B["vias"]
    short = lambda n: n.split("/")[-1]
    fast = [v for v in vias if short(v["net"]) in nets or any(s in v["net"] for s in RETURN_NAMES)]
    gnd = [(v["x"], v["y"]) for v in vias if short(v["net"]) == "GND"]
    ox, oy = bd.B.get("origin", (0.0, 0.0))
    fills = _ground_fills(pcb)
    pours = _ground_fills(pcb, other=True)
    gsize = {(v["x"], v["y"]): v["size"] for v in vias if short(v["net"]) == "GND"}
    fails, unjoined = [], []
    nofill = []
    if RV_REFPLANES:
        stack = board_stack(pcb)[0]
        return_vias.refs = dict(own=0, every=0, noref=[])
    for v in fast:
        d = min((math.hypot(v["x"] - x, v["y"] - y) for x, y in gnd), default=1e9)
        if d > RETURN_REACH:
            fails.append("%s via at (%.2f, %.2f): nearest ground via %.2f mm" % (short(v["net"]), v["x"] - ox, v["y"] - oy, d))
            continue
        # (2026-11-26, the coordinator: and that ground via joined to every ground fill it passes, its pad over the fill
        # by GROUND_JOIN at least: a fast via's antipads, 0.8-0.9 mm, can swallow a nearer ground via whole)
        why = []
        poured = []
        need = None
        if RV_REFPLANES:
            t = _rv_refs(bd.B, v, stack, fills, pours)
            if t is None:
                return_vias.refs["every"] += 1
            else:
                return_vias.refs["own"] += 1
                need = t[1]
                trans = "%s, reference planes %s" % ("<->".join(L.split(".")[0] for L in t[0]),
                                                      "/".join(L.split(".")[0] for L in t[1]) or "none")
                if not need:
                    return_vias.refs["noref"].append("NO GND REFERENCE: %s via at (%.2f, %.2f) (%s; other pours %s)" % (
                        short(v["net"]), v["x"] - ox, v["y"] - oy, trans, "/".join(L.split(".")[0] for L in t[2]) or "none"))
                    continue
        for x, y in gnd:
            if math.hypot(v["x"] - x, v["y"] - y) <= RETURN_REACH:
                bad = _unjoined_layers(fills, x, y, gsize[(x, y)] / 2)
                if need is not None:              # (DRONECHIRP_RV_REFPLANES: the transition's own planes only)
                    bad = [L for L in bad if L in need]
                # (2026-11-26, the coordinator: a layer where another net's pour covers the ground via's spot has no
                # ground fill there to join: not a failure, reported apart as "no GND fill on layer")
                pour = [L for L in bad if L in pours and pours[L].covers(x, y)]
                bad = [L for L in bad if L not in pour]
                if not bad:
                    why = None
                    if pour:
                        poured.append("(%.2f, %.2f) on %s" % (x - ox, y - oy, "/".join(L.split(".")[0] for L in pour)))
                    break
                why.append("(%.2f, %.2f) not on %s" % (x - ox, y - oy, "/".join(L.split(".")[0] for L in bad)))
        if why is None and poured:
            nofill.append("NO GND FILL ON LAYER: %s via at (%.2f, %.2f): its ground via %s sits in another net's pour" % (
                short(v["net"]), v["x"] - ox, v["y"] - oy, poured[0]))
        if why is not None:
            if need is not None:
                unjoined.append("GND VIA UNJOINED: %s via at (%.2f, %.2f) (%s): its ground vias %s" % (
                    short(v["net"]), v["x"] - ox, v["y"] - oy, trans, "; ".join(why)))
            else:
                unjoined.append("GND VIA UNJOINED: %s via at (%.2f, %.2f): its ground vias %s" % (
                    short(v["net"]), v["x"] - ox, v["y"] - oy, "; ".join(why)))
    fails += unjoined
    if RV_REFPLANES:                              # (a transition with no GND plane at all: a failure of its own)
        fails += return_vias.refs["noref"]
    return_vias.unjoined = len(unjoined)
    return_vias.nofill = nofill
    if not nets or not fast:
        fails.append("no fast nets or no fast vias found in %s (pair list for %s?)" % (os.path.basename(pcb), name or BI.NAME))
    return fast, fails


def main_return(argv):
    pcb = argv[2] if len(argv) > 2 else BI.PCB
    fast, fails = return_vias(pcb)
    print("launch_check --return-vias: %d fast-net vias in %s" % (len(fast), os.path.relpath(pcb, ROOT) if pcb.startswith(ROOT) else pcb))
    for f in fails:
        print("  - " + f)
    for f in getattr(return_vias, "nofill", []):
        print("  - " + f)
    print("launch_check --return-vias: GND VIA UNJOINED: %d; no GND fill on the layer (another net's pour, not a failure): %d" % (
        getattr(return_vias, "unjoined", 0), len(getattr(return_vias, "nofill", []))))
    if RV_REFPLANES:
        rf = getattr(return_vias, "refs", dict(own=0, every=0, noref=[]))
        print("launch_check --return-vias: DRONECHIRP_RV_REFPLANES=1: %d fast vias judged on their transition's own "
              "reference planes, %d on every ground layer (copper on fewer than two layers); NO GND REFERENCE: %d" % (
                  rf["own"], rf["every"], len(rf["noref"])))
    print("launch_check --return-vias: %s" % ("%d failure(s)" % len(fails) if fails else
                                              "every one has a ground via within %.1f mm, joined to every ground fill "
                                              "it passes" % RETURN_REACH))
    return 1 if fails else 0


# ---- the GNSS keep-out (parity item P29; S2e, 2026-11-26; docs/SIMULATION_PLAN.md section 5) ------------------------
# Per board: the GNSS jacks, the input lines' nets (jack to the first LNA's input: J?01.1 -> C?01 -> FL?01 -> L?01 ->
# the LNA) and the GNSS cans (footprint key: its outline, mm, unrotated).  The fast nets are every leg of every pair in
# sim/pair_skew.py's list for the board, through its series parts (as --return-vias).
GNSS_KEEPOUT = {
    # (RC3 netlist revision 10, pod agent 24: the on-board splitter's arms and outputs and the UBLOX jacks; on a board
    # without them nothing matches)
    "DroneChirp-TXR": dict(jacks=("J701", "J801", "J703", "J803"), input_re=r"(^|/)G[01]_(JACK|N1|S0|A0|SM1|SM2|SP|SU|UB)$",
                           cans={"S03-15100300": (15.0, 10.0)}),
    "DroneChirp-ECP5": dict(jacks=("J701", "J801"), input_re=r"(^|/)G[01]_(JACK|N1|S0|A0)$",
                            cans={"S03-15100300": (15.0, 10.0)}),
}
KEEP_LINE = 3.0          # mm, edge to edge, from a GNSS input line on F or B
KEEP_JACK = 5.0          # mm from a GNSS jack's centre (copper edge)
CROSS_MIN_DEG = 60.0     # an inner-layer crossing's angle, at least
IN1_MARGIN = 0.5         # mm each way along both lines round a crossing that In1's GND fill must cover
OUTER = ("F.Cu", "B.Cu")


def _seg_pt(px, py, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((px - a[0]) * dx + (py - a[1]) * dy) / L2))
    return math.hypot(a[0] + t * dx - px, a[1] + t * dy - py)


def _cross(a, b, c, d):
    """The intersection point of segments ab and cd, or None."""
    r = (b[0] - a[0], b[1] - a[1])
    q = (d[0] - c[0], d[1] - c[1])
    den = r[0] * q[1] - r[1] * q[0]
    if abs(den) < 1e-12:
        return None
    t = ((c[0] - a[0]) * q[1] - (c[1] - a[1]) * q[0]) / den
    u = ((c[0] - a[0]) * r[1] - (c[1] - a[1]) * r[0]) / den
    return (a[0] + t * r[0], a[1] + t * r[1]) if 0 <= t <= 1 and 0 <= u <= 1 else None


def _seg_seg(a, b, c, d):
    if _cross(a, b, c, d):
        return 0.0
    return min(_seg_pt(a[0], a[1], c, d), _seg_pt(b[0], b[1], c, d), _seg_pt(c[0], c[1], a, b), _seg_pt(d[0], d[1], a, b))


def _angle(a, b, c, d):
    u = math.atan2(b[1] - a[1], b[0] - a[0])
    v = math.atan2(d[1] - c[1], d[0] - c[0])
    x = abs(math.degrees(u - v)) % 180.0
    return min(x, 180.0 - x)


P30_OWN_RE = re.compile(r"(^|/)G[01]_")      # the GNSS chain's own nets (G?_D, G?_N1 and their kin)
P30_TUNNEL_MAX = 2.0                         # mm: the longest inner segment that counts as a wall tunnel
P30_FLANK = 1.0                              # mm: a GND via this close to the tunnel on each side


def _p30_tunnel(v, B, cans):
    """(Layout agent 7, 2026-11-27, the coordinator's P30 exemption) True if via v is one end of a P30 wall tunnel:
    a via of the GNSS chain's own nets, at one end of an inner-layer segment of its net no longer than P30_TUNNEL_MAX
    (the segment's far end may be another via, as on this board, or the line's run on, as on the pod), crossing a can's wall (one end inside the can, the other
    outside), with a GND via within P30_FLANK of the segment on each side.  Foreign fast vias are never exempt."""
    if not P30_OWN_RE.search(v["net"]):
        return False
    near = lambda p, q: math.hypot(p[0] - q[0], p[1] - q[1]) < 0.05
    vp = (v["x"], v["y"])
    gnd = [(w["x"], w["y"]) for w in B["vias"] if w["net"].split("/")[-1] == "GND"]
    inside = lambda p, c: c[1] <= p[0] <= c[3] and c[2] <= p[1] <= c[4]
    for g in B["segs"]:
        if g["net"] != v["net"] or g["layer"] in OUTER:
            continue
        a, b = tuple(g["a"]), tuple(g["b"])
        if near(b, vp):
            a, b = b, a
        if not near(a, vp):
            continue
        L = math.hypot(b[0] - a[0], b[1] - a[1])
        if L > P30_TUNNEL_MAX or L < 1e-6:
            continue
        if not any(inside(a, c) != inside(b, c) for c in cans):
            continue
        sides = set()
        for q in gnd:
            if _seg_pt(q[0], q[1], a, b) <= P30_FLANK:
                cr = (b[0] - a[0]) * (q[1] - a[1]) - (b[1] - a[1]) * (q[0] - a[0])
                if abs(cr) > 1e-9:
                    sides.add(cr > 0)
        if sides == {True, False}:
            return True
    return False


def gnss_keepout(pcb, name=None):
    """Every fast-net segment and via against the GNSS keep-out (P29).  Returns ({net: [violations]}, summary)."""
    import extract_rf as X
    import pair_skew as PS
    name = name or ("DroneChirp-ECP5" if "ECP5" in os.path.basename(pcb) else BI.NAME)
    cfg = GNSS_KEEPOUT[name]
    bd = PS.Board(pcb)
    nets = set()
    for pair in PS.PAIRS_BY_BOARD.get(name, []):
        for spec in pair[3:5]:
            try:
                nets.update(h["net"] for h in bd.leg(spec) if "net" in h)
            except (ValueError, KeyError, StopIteration):
                pass
    short = lambda n: n.split("/")[-1]
    nets.discard("GND")
    B = X.load(pcb)
    ox, oy = B.get("origin", (0.0, 0.0))
    inp = re.compile(cfg["input_re"])
    in_segs = [g for g in B["segs"] if inp.search(g["net"]) and g["layer"] in OUTER]
    in_inner = [g for g in B["segs"] if inp.search(g["net"]) and g["layer"] not in OUTER]
    in_pads = [p for p in B["pads"].values() if inp.search(p["net"])]
    jacks = [(j, B["fps"][j]["x"], B["fps"][j]["y"]) for j in cfg["jacks"] if j in B["fps"]]
    cans = []
    for ref, fp in B["fps"].items():
        for key, (cw, ch) in cfg["cans"].items():
            if key in str(fp.get("fp", "")):
                w, h = (ch, cw) if round(float(fp.get("rot") or 0)) % 180 == 90 else (cw, ch)
                cans.append((ref, fp["x"] - w / 2, fp["y"] - h / 2, fp["x"] + w / 2, fp["y"] + h / 2))
    in1 = _ground_fills(pcb).get("In1.Cu")
    fast_segs = [g for g in B["segs"] if short(g["net"]) in nets and not inp.search(g["net"])]
    fast_vias = [v for v in B["vias"] if short(v["net"]) in nets and not inp.search(v["net"])]
    out = {}
    P = lambda x, y: "(%.2f, %.2f)" % (x - ox, y - oy)

    def add(net, msg):
        out.setdefault(short(net), []).append(msg)
    for g in fast_segs:
        a, b, w = g["a"], g["b"], g["w"]
        for j, jx, jy in jacks:
            d = _seg_pt(jx, jy, a, b) - w / 2
            if d < KEEP_JACK:
                add(g["net"], "%s segment %s-%s: %.2f mm from %s's centre (%.0f asked)" % (g["layer"], P(*a), P(*b), d, j, KEEP_JACK))
        for h in in_segs:
            c, e = h["a"], h["b"]
            x = _cross(a, b, c, e)
            if g["layer"] in OUTER:
                d = _seg_seg(a, b, c, e) - (w + h["w"]) / 2
                if x is not None and g["layer"] != h["layer"]:
                    add(g["net"], "%s segment %s-%s crosses %s on %s at %s (outer-layer crossing)" % (
                        g["layer"], P(*a), P(*b), short(h["net"]), h["layer"], P(*x)))
                elif d < KEEP_LINE:
                    add(g["net"], "%s segment %s-%s: %.2f mm from %s on %s (%.0f asked)" % (
                        g["layer"], P(*a), P(*b), d, short(h["net"]), h["layer"], KEEP_LINE))
            elif x is not None:
                ang = _angle(a, b, c, e)
                why = []
                if g["layer"] == "In1.Cu":
                    why.append("on In1 itself")
                if ang < CROSS_MIN_DEG:
                    why.append("at %.0f deg (%.0f asked)" % (ang, CROSS_MIN_DEG))
                if g["layer"] != "In1.Cu":
                    pts = [x]
                    for (p0, p1) in ((a, b), (c, e)):
                        L = math.hypot(p1[0] - p0[0], p1[1] - p0[1]) or 1.0
                        ux, uy = (p1[0] - p0[0]) / L, (p1[1] - p0[1]) / L
                        pts += [(x[0] + ux * IN1_MARGIN, x[1] + uy * IN1_MARGIN), (x[0] - ux * IN1_MARGIN, x[1] - uy * IN1_MARGIN)]
                    if in1 is None or not all(in1.covers(px, py) for px, py in pts):
                        why.append("without solid In1 GND over it")
                if why:
                    add(g["net"], "%s segment %s-%s crosses %s at %s %s" % (g["layer"], P(*a), P(*b), short(h["net"]),
                                                                          P(*x), ", ".join(why)))
        if g["layer"] in OUTER:
            for p in in_pads:
                d = _seg_pt(p["x"], p["y"], a, b) - w / 2 - max(p["w"], p["h"]) / 2
                if d < KEEP_LINE:
                    add(g["net"], "%s segment %s-%s: %.2f mm from %s.%s (%s; %.0f asked)" % (
                        g["layer"], P(*a), P(*b), d, p["ref"], p["num"], short(p["net"]), KEEP_LINE))
    # (2026-11-26, P30 on the pod: a GNSS input line may now run on In2 between its DC block and its can's tunnel)
    # an inner-layer input segment: a fast line on its own layer keeps KEEP_LINE from it; one on another layer crosses
    # it only at CROSS_MIN_DEG or more with a ground plane between them solid round the crossing (In1 for F.Cu over
    # In2; In3 or In4 for B.Cu under it), and never on the next layer with no plane between
    # (ECP5 Layout agent 10, 2026-11-27: the board's own stack, board_stack; six layers as above, eight layers In1, In3
    # and In6 the planes)
    stack, gl, _ = board_stack(pcb)
    planes = {L: f for L, f in _ground_fills(pcb).items() if L in gl}
    for g in fast_segs:
        a, b, w = g["a"], g["b"], g["w"]
        for h in in_inner:
            c, e = h["a"], h["b"]
            x = _cross(a, b, c, e)
            if g["layer"] == h["layer"]:
                d = _seg_seg(a, b, c, e) - (w + h["w"]) / 2
                if d < KEEP_LINE:
                    add(g["net"], "%s segment %s-%s: %.2f mm from %s on %s (%.0f asked)" % (
                        g["layer"], P(*a), P(*b), d, short(h["net"]), h["layer"], KEEP_LINE))
                continue
            if x is None or g["layer"] not in stack or h["layer"] not in stack:
                continue
            i0, i1 = sorted((stack.index(g["layer"]), stack.index(h["layer"])))
            between = [L for L in stack[i0 + 1:i1] if L in planes]
            ang = _angle(a, b, c, e)
            why = []
            if ang < CROSS_MIN_DEG:
                why.append("at %.0f deg (%.0f asked)" % (ang, CROSS_MIN_DEG))
            pts = [x]
            for (p0, p1) in ((a, b), (c, e)):
                L = math.hypot(p1[0] - p0[0], p1[1] - p0[1]) or 1.0
                ux, uy = (p1[0] - p0[0]) / L, (p1[1] - p0[1]) / L
                pts += [(x[0] + ux * IN1_MARGIN, x[1] + uy * IN1_MARGIN), (x[0] - ux * IN1_MARGIN, x[1] - uy * IN1_MARGIN)]
            if not any(all(planes[L].covers(px, py) for px, py in pts) for L in between):
                why.append("without a solid ground plane between (%s)" % ("/".join(between) or "none"))
            if why:
                add(g["net"], "%s segment %s-%s crosses %s on %s at %s %s" % (
                    g["layer"], P(*a), P(*b), short(h["net"]), h["layer"], P(*x), ", ".join(why)))
    for v in fast_vias:
        r = v["size"] / 2
        for j, jx, jy in jacks:
            d = math.hypot(v["x"] - jx, v["y"] - jy) - r
            if d < KEEP_JACK:
                add(v["net"], "via at %s: %.2f mm from %s's centre (%.0f asked)" % (P(v["x"], v["y"]), d, j, KEEP_JACK))
        for ref, x0, y0, x1, y1 in cans:
            if x0 - r <= v["x"] <= x1 + r and y0 - r <= v["y"] <= y1 + r:
                if _p30_tunnel(v, B, cans):
                    continue                      # (P30: the chain's own wall tunnel, flanked by GND vias)
                add(v["net"], "via at %s inside GNSS can %s" % (P(v["x"], v["y"]), ref))
        for h in in_segs:
            d = _seg_pt(v["x"], v["y"], h["a"], h["b"]) - r - h["w"] / 2
            if d < KEEP_LINE:
                add(v["net"], "via at %s: %.2f mm from %s on %s (%.0f asked)" % (P(v["x"], v["y"]), d, short(h["net"]),
                                                                              h["layer"], KEEP_LINE))
    summ = dict(board=pcb, name=name, fast_nets=len(nets), fast_segments=len(fast_segs), fast_vias=len(fast_vias),
                input_segments=len(in_segs), inner_input_segments=len(in_inner), jacks=[j for j, _, _ in jacks],
                cans=[c[0] for c in cans],
                in1_fill=in1 is not None)
    return out, summ


def main_gnss(argv):
    args = [a for a in argv[2:] if not a.startswith("--")]
    pcb = args[0] if args else BI.PCB
    name = argv[argv.index("--name") + 1] if "--name" in argv else None
    out, summ = gnss_keepout(pcb, name)
    print("launch_check --gnss-keepout: %s (%s): %d fast nets, %d segments, %d vias; GNSS input segments %d (%d more on "
          "inner layers), jacks %s, cans %s%s" % (
              os.path.relpath(pcb, ROOT) if pcb.startswith(ROOT) else pcb, summ["name"], summ["fast_nets"],
              summ["fast_segments"], summ["fast_vias"], summ["input_segments"], summ["inner_input_segments"],
              "/".join(summ["jacks"]),
                         "/".join(summ["cans"]), "" if summ["in1_fill"] else "; NO In1 GND FILL (unfilled board?)"))
    for net in sorted(out):
        print("  %s: %d violation(s)" % (net, len(out[net])))
        for m in out[net][:6]:
            print("    - " + m)
        if len(out[net]) > 6:
            print("    - ... %d more" % (len(out[net]) - 6))
    n = sum(len(v) for v in out.values())
    if "--json" in argv:
        json.dump(dict(summary=summ, violations=out), open(argv[argv.index("--json") + 1], "w"), indent=1)
    print("launch_check --gnss-keepout: %s" % ("%d violation(s) on %d net(s)" % (n, len(out)) if n else
                                               "no fast net breaks the GNSS keep-out"))
    return 1 if n or not summ["in1_fill"] else 0


# ---- the outer layers' reference (2026-12-01; the module's docstring) ---------------------------------------------
OUTER_REF_CLASSES = ("RF", "DIFF")           # the net classes checked (gen/project.py's; build/netclasses.json)
OUTER_REF_GAP = {"RF": None, "DIFF": 0.20}   # mm beyond the track's edge (RF: sim/rf_lines.RF_GAP, the CPWG gap)
OUTER_REF_VOIDS = ("launch ", "mmcx ", "bridge ")   # designed no-fill rule areas, by the start of their names
OUTER_REF_STEP = 0.1                         # mm along a track between samples


def _outer_ref_nets(pcb):
    """{net: class} for OUTER_REF_CLASSES: from the project file beside the board (its netclass patterns), else the
    repo's build/netclasses.json (short names)."""
    import fnmatch
    out, pats = {}, []
    pro = os.path.splitext(pcb)[0] + ".kicad_pro"
    if os.path.exists(pro):
        try:
            for e in json.load(open(pro)).get("net_settings", {}).get("netclass_patterns", []):
                if e.get("netclass") in OUTER_REF_CLASSES:
                    pats.append((e["pattern"], e["netclass"]))
        except (ValueError, KeyError):
            pats = []
    if not pats:
        try:
            nc = json.load(open(os.path.join(ROOT, "build", "netclasses.json")))
            pats = [(n, c) for c in OUTER_REF_CLASSES for n in nc.get(c, [])]
        except (OSError, ValueError):
            pats = []
    exact = {p_: c for p_, c in pats if not any(ch in p_ for ch in "*?[")}
    wild = [(p_, c) for p_, c in pats if any(ch in p_ for ch in "*?[")]

    def cls(net):
        for key in (net, net.split("/")[-1]):
            if key in exact:
                return exact[key]
        for p_, c in wild:
            if fnmatch.fnmatchcase(net, p_) or fnmatch.fnmatchcase(net.split("/")[-1], p_):
                return c
        return None
    return cls


def outer_reference(pcb):
    """The RF and DIFF classes' F.Cu and B.Cu tracks against the plane next to them (the module's docstring).
    Returns (rows, failures, summary)."""
    import rf_lines
    layers = board_stack(pcb)[0]
    ref_of = {layers[0]: layers[1], layers[-1]: layers[-2]}
    doc = _doc(pcb)
    netname = {}
    for n in kids(doc, "net"):
        if len(n) > 2:
            netname[str(val(n, 1))] = str(val(n, 2))
    name = lambda node: (lambda v: netname.get(str(v), str(v)))(val(kid(node, "net"), 1)) if kid(node, "net") is not None else ""
    cls = _outer_ref_nets(pcb)
    segs = []
    for s_ in kids(doc, "segment"):
        L = str(val(kid(s_, "layer"), 1))
        if L not in ref_of:
            continue
        net = name(s_)
        c = cls(net)
        if c is None:
            continue
        a, b = kid(s_, "start"), kid(s_, "end")
        segs.append((net, c, L, (num(a, 1), num(a, 2)), (num(b, 1), num(b, 2)), num(kid(s_, "width"), 1)))
    vias = []
    for v in kids(doc, "via"):
        at = kid(v, "at")
        vias.append((name(v), num(at, 1), num(at, 2), num(kid(v, "size"), 1)))
    voids, antipads = {}, {}                 # per reference layer: [(name, bbox, pts)], [(net, cx, cy, r)]
    for z in kids(doc, "zone"):
        zn = kid(z, "name")
        zn = str(val(zn, 1)) if zn is not None else ""
        if kid(z, "keepout") is None or not (zn.startswith("ANTIPAD:") or zn.startswith(OUTER_REF_VOIDS)):
            continue
        zl = kid(z, "layer") if kid(z, "layer") is not None else kid(z, "layers")
        zls = [str(val(zl, i)) for i in range(1, len(zl))] if zl is not None else []
        pg = kid(z, "polygon")
        pts = [(num(q, 1), num(q, 2)) for q in kids(kid(pg, "pts"), "xy")] if pg is not None else []
        if not pts:
            continue
        for L in zls:
            if L not in ref_of.values() and not L.startswith("*"):
                continue
            for R_ in (set(ref_of.values()) if L.startswith("*") else (L,)):
                if zn.startswith("ANTIPAD:"):
                    cx, cy = sum(x for x, _ in pts) / len(pts), sum(y for _, y in pts) / len(pts)
                    antipads.setdefault(R_, []).append((zn[len("ANTIPAD:"):], cx, cy,
                                                        max(math.hypot(x - cx, y - cy) for x, y in pts)))
                else:
                    xs, ys = [q[0] for q in pts], [q[1] for q in pts]
                    voids.setdefault(R_, []).append((zn, (min(xs), min(ys), max(xs), max(ys)), pts))
    fills = _ground_fills(pcb)
    pair = lambda n: re.sub(r"_[PN](?=\)?$)", "", n.split("/")[-1])
    partners = {}
    try:
        import pair_skew as _PS
        bn = os.path.basename(pcb)
        bname = "DroneChirp-ECP5" if "ECP5" in bn else ("DroneChirp-TXR" if "TXR" in bn else BI.NAME)
        for row in _PS.PAIRS_BY_BOARD.get(bname, []):
            a_, b_ = row[3][0].split("/")[-1], row[4][0].split("/")[-1]
            partners[a_], partners[b_] = b_, a_
    except Exception as e:
        print("launch_check --outer-ref: no pair list (%s); partners by the _P/_N suffix only" % e)

    def in_void(L, px, py):
        for zn, (x0, y0, x1, y1), pts in voids.get(L, ()):
            if x0 - 0.06 <= px <= x1 + 0.06 and y0 - 0.06 <= py <= y1 + 0.06:
                # (the fill backs off a rule area's edge and rounds its corners: 0.06 mm of grace)
                if any(inside(px + dx, py + dy, pts) for dx, dy in ((0, 0), (0.06, 0), (-0.06, 0), (0, 0.06), (0, -0.06))):
                    return zn
        return None
    rows, fails = [], []
    n_pts = n_bad = n_under = 0
    for net, c, L, a, b, w in segs:
        ln = math.hypot(b[0] - a[0], b[1] - a[1])
        if ln < 1e-6:
            continue
        R_ = ref_of[L]
        fill = fills.get(R_)
        if fill is None:
            continue
        gap = OUTER_REF_GAP.get(c)
        gap = rf_lines.RF_GAP if gap is None else gap
        ux, uy = (b[0] - a[0]) / ln, (b[1] - a[1]) / ln
        short = net.split("/")[-1]
        mate = partners.get(short)
        own = [(x, y, d / 2 + 0.25) for n, x, y, d in vias if n == net or (mate and n.split("/")[-1] == mate)
               or (not mate and n != net and pair(n) == pair(net))]
        own += [(x, y, r + 0.05) for n, x, y, r in antipads.get(R_, ()) if n == net or pair(n) == pair(net)
                or (mate and n.split("/")[-1] == mate)]
        offs = [0.0, w / 2, -w / 2, w / 2 + gap, -(w / 2 + gap)]
        steps = max(1, int(math.ceil(ln / OUTER_REF_STEP)))
        pts_n, bad = 0, []
        for i in range(steps + 1):
            t = ln * i / steps
            cx, cy = a[0] + ux * t, a[1] + uy * t
            for o in offs:
                px, py = cx - uy * o, cy + ux * o
                if any(math.hypot(px - x, py - y) < r for x, y, r in own) or in_void(R_, px, py):
                    continue
                pts_n += 1
                if not fill.covers(px, py):
                    bad.append((px, py, o))
        n_pts += pts_n
        n_bad += len(bad)
        under = sum(1 for q in bad if abs(q[2]) <= w / 2 + 1e-9)       # (under the copper itself, not only in the gap)
        n_under += under
        if bad:
            bad.sort(key=lambda q: abs(q[2]) > w / 2 + 1e-9)          # (a point under the copper first, if there is one)
            px, py, o = bad[0]
            # what holds the first point: another net's antipad, or another net's via (its drill's clearance), else unknown
            why = ""
            for n, x, y, r in antipads.get(R_, ()):
                if math.hypot(px - x, py - y) < r + 0.05:
                    why = "inside %s's antipad at (%.2f, %.2f)" % (n.split("/")[-1], x, y)
                    break
            if not why:
                near = sorted((math.hypot(px - x, py - y), n, x, y) for n, x, y, d in vias
                              if math.hypot(px - x, py - y) < d / 2 + 0.4)
                if near:
                    why = "%.2f mm from %s's via at (%.2f, %.2f)" % (near[0][0], near[0][1].split("/")[-1], near[0][2], near[0][3])
            rows.append(dict(net=net, layer=L, ref=R_, a=[round(a[0], 3), round(a[1], 3)], b=[round(b[0], 3), round(b[1], 3)],
                             w=w, points=pts_n, uncovered=len(bad), under=under,
                             first=[round(px, 3), round(py, 3), round(o, 3)], why=why))
            fails.append("%s (%s): %s track (%.2f, %.2f)-(%.2f, %.2f), %.2f mm: %d of %d points without %s GND fill under "
                         "it or across its %.2f mm gap (%d under the copper), first at (%.2f, %.2f), %.2f mm off its centre%s"
                         % (short, c, L, a[0], a[1], b[0], b[1], w, len(bad), pts_n, R_, gap, under, px, py, o,
                            (" (" + why + ")") if why else ""))
    summ = dict(board=pcb, segments=len(segs), length=round(sum(math.hypot(g[4][0] - g[3][0], g[4][1] - g[3][1]) for g in segs), 1),
                points=n_pts, uncovered=n_bad, under=n_under, failing_segments=len(fails),
                failing_under=sum(1 for r in rows if r["under"]),
                nets=len({g[0] for g in segs}), failing_nets=len({r["net"] for r in rows}),
                refs={k: v for k, v in ref_of.items()}, voids={k: len(v) for k, v in voids.items()},
                antipads={k: len(v) for k, v in antipads.items()})
    if not segs:
        fails.append("no RF or DIFF class track on %s in %s (net classes not found?)" % ("/".join(ref_of), os.path.basename(pcb)))
    for R_ in set(ref_of.values()):
        if R_ not in fills:
            fails.append("no %s GND fill in %s (unfilled board?)" % (R_, os.path.basename(pcb)))
    return rows, fails, summ


def main_outer(argv):
    args = [a for a in argv[2:] if not a.startswith("--")]
    if "--json" in argv:
        args = [a for a in args if a != argv[argv.index("--json") + 1]]
    pcb = args[0] if args else BI.PCB
    rows, fails, summ = outer_reference(pcb)
    print("launch_check --outer-ref: %d RF and DIFF class segments on %s (%.0f mm, %d nets) in %s; %s; %d designed voids, "
          "%d antipads on those planes" % (summ["segments"], "/".join(summ["refs"]), summ["length"], summ["nets"],
                                           os.path.relpath(pcb, ROOT) if pcb.startswith(ROOT) else pcb,
                                           ", ".join("%s over %s" % (k, v) for k, v in summ["refs"].items()),
                                           sum(summ["voids"].values()), sum(summ["antipads"].values())))
    for f in fails:
        print("  - " + f)
    if "--json" in argv:
        json.dump(dict(summary=summ, rows=rows), open(argv[argv.index("--json") + 1], "w"), indent=1)
    print("launch_check --outer-ref: %s" % ("%d failure(s) on %d net(s), %d of %d points; %d segment(s) with no fill under "
                                            "the copper itself (%d points), the rest in the gap only" % (
        len(fails), summ["failing_nets"], summ["uncovered"], summ["points"], summ.get("failing_under", 0),
        summ.get("under", 0)) if fails else
        "every one over its plane's ground fill, its gap included (%d points)" % summ["points"]))
    return 1 if fails else 0


def own_in2_gate(pcb):
    """(2026-12-25) gen/board_info.IN2_GATE, optional: this board's own test of the holes beside its In2 50 ohm lines, a
    script that takes the board file, exits 1 when a net fails, and with --plant proves on the same board that it finds
    planted holes.  Both run here, side by side; it then decides in place of in2_reference_all's one-point rule, whose
    rows are still counted and written.  Returns None (no such test) or (its last line, the failures)."""
    script = getattr(BI, "IN2_GATE", None)
    if not script:
        return None
    import subprocess
    py = os.path.expanduser("~/.local/micromamba/envs/em/bin/python")      # (shapely)
    py = py if os.path.exists(py) else sys.executable
    runs = [subprocess.Popen([py, os.path.join(ROOT, script), pcb] + extra, cwd=ROOT, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            for extra in ([], ["--plant"])]
    (text, plant), codes = [r.communicate()[0] for r in runs], [r.returncode for r in runs]
    last = [t.strip().splitlines()[-1] if t.strip() else "(it printed nothing)" for t in (text, plant)]
    bad = [l[5:] for l in text.splitlines() if l.startswith("FAIL ")] if codes[0] else []
    if codes[0] and not bad:
        bad = ["%s stopped: %s" % (script, last[0])]
    if codes[1]:
        bad.append("%s --plant: %s" % (script, last[1]))
    return "%s; %s" % (last[0], last[1]), ["In2: " + l for l in bad]


def main(argv):
    import rf_launch as RS
    gdir = argv[1] if len(argv) > 1 else os.path.join(ROOT, "mfg", "release", "gerbers")
    # every Gerber, by KiCad's .gbr or by the Protel extensions it writes by default (.gtl, .g1 ... .gbl; 2026-11-25:
    # the release's plot uses those, and this check had found no copper layers at all)
    files = {os.path.basename(f): f for f in glob.glob(os.path.join(gdir, "*"))
             if os.path.splitext(f)[1].lower() not in (".drl", ".gbrjob", ".zip", ".csv", ".txt", ".md")}
    layer = {k: next((v for n, v in files.items() if k in n), None) for k in ("F_Cu", "In1_Cu", "In2_Cu", "B_Cu")}
    if not all(layer.values()):
        print("launch_check: missing copper gerbers in %s" % gdir)
        return 2
    # six layers (both DroneChirp boards since 2026-11-25, JLC06161H-7628): In3 and In4 as well, when their gerbers exist
    inner = ["In1_Cu", "In2_Cu"] + [k for k in ("In3_Cu", "In4_Cu", "In5_Cu", "In6_Cu") if any(k in n for n in files)]
    for k in inner[2:]:
        layer[k] = next(v for n, v in files.items() if k in n)
    parsed = {k: gerber(v) for k, v in layer.items()}
    pads = pad_centres(BI.PCB)
    fails, rows = [], []
    for ref in RS.LAUNCH_SMAS:
        if (ref, "1") not in pads:
            continue
        px, py, w, h = pads[(ref, "1")]
        row = dict(ref=ref, x=round(px, 2), y=round(py, 2))
        for k in inner:
            fl = [f for f in parsed[k][0] if math.hypot(f[0] - px, f[1] - py) < 0.3]
            if fl:
                fails.append("%s centre pin: a pad flash on %s (%s): the ring is back" % (ref, k, fl[0][2]))
        for k in inner + ["B_Cu"]:
            r = nearest_copper(px, py, parsed[k][1])
            row[k] = r
            if r is not None and r < RS.LAUNCH_R - 0.05:
                fails.append("%s centre pin: %s copper %.2f mm from the pin, the launch wants %.2f" % (ref, k, r, RS.LAUNCH_R))
        # the top pour's clearance from the pad (the study's 0.9 mm lever): the pour is a region, the pad a flash
        r = nearest_copper(px, py, parsed["F_Cu"][1], rmax=3.0)
        row["F_Cu"] = r
        want = RS.LAUNCH_PAD_OD / 2 + RS.LAUNCH_CLEAR - 0.1
        if r is not None and r < want:
            fails.append("%s: the top pour %.2f mm from the pin, the pad's clearance wants %.2f" % (ref, r, want))
        rows.append(row)
    for ref, num in RS.RELIEF_PADS:
        if (ref, num) not in pads:
            continue
        px, py, w, h = pads[(ref, num)]
        want = min(w, h) / 2 + RS.VOID_MARGIN - 0.05
        r = nearest_copper(px, py, parsed["In1_Cu"][1], rmax=2.0)
        rows.append(dict(ref="%s.%s" % (ref, num), x=round(px, 2), y=round(py, 2), In1_Cu=r))
        if r is not None and r < want:
            fails.append("%s.%s: In1 copper %.2f mm from the pad's centre, the relief wants %.2f" % (ref, num, r, want))
    # the taper's direction: every line leaves along the footprint's -x (180 deg); with a taper fitted, a line
    # leaving any other way would run off the taper's side
            if not real:
                fails.append("%s: no track leaves its centre pin" % ref)
            for ang, L, w in real:
                if abs(abs(ang) - 180) > 30:
                    fails.append("%s: a %.2f mm track leaves the pin at %.0f deg in the footprint's frame; the taper points along -x (180)" % (ref, L, ang))
    in2_acc = []                                          # (gen/board_info.ACCEPTED: accepted_entry)
    in2_rows, in2_fails = in2_reference_all(BI.PCB, accepted=in2_acc)   # the board file's In2 50 ohm lines over In3
    print("  In2 50 ohm lines: %d segments, %d without In3's fill under them" % (len(in2_rows), len(in2_fails) + len(in2_acc)))
    own = own_in2_gate(BI.PCB)
    if own:
        print("  judged by %s: %s" % (BI.IN2_GATE, own[0]))
    fails += in2_fails if own is None else own[1]
    for msg, e in in2_acc:                                # listed, never hidden: each with what accepts it
        print("  ACCEPTED: %s (%s; at most %d points)" % (msg, e["ref"], e["max_points"]))
    for e in getattr(BI, "ACCEPTED", None) or ():
        if e.get("check") == "in2" and not any(e is x for _, x in in2_acc):
            print("  ACCEPTED entry matched nothing (fixed, or moved?): %s %s %s (%s)" % (e["net"], e["layer"], e["segment"], e["ref"]))
    out = os.path.join(BI.CHECKS, "launches.json")
    os.makedirs(BI.CHECKS, exist_ok=True)
    acc = dict(accepted=[dict(failure=m, ref=e["ref"], max_points=e["max_points"]) for m, e in in2_acc]) if in2_acc else {}
    json.dump(dict(gerbers=os.path.relpath(gdir, ROOT), rows=rows, in2_lines=in2_rows, failures=fails, **acc), open(out, "w"), indent=1)
    for row in rows:
        print("  %-8s (%6.2f, %6.2f)  %s" % (row["ref"], row["x"], row["y"],
              "  ".join("%s %s" % (k, ("%.2f mm" % v) if v else ">4 mm") for k, v in row.items() if k.endswith("_Cu"))))
    if fails:
        print("launch_check: %d failure(s)" % len(fails))
        for f in fails:
            print("  - " + f)
        return 1
    print("launch_check: %d SMA launches and %d relieved pads as designed%s -> %s" % (
        len(RS.LAUNCH_SMAS), len(RS.RELIEF_PADS),
        ", %d accepted item(s) listed above (gen/board_info.ACCEPTED)" % len(in2_acc) if in2_acc else
        "; In2 by %s: %s" % (BI.IN2_GATE, own[0]) if own else "", os.path.relpath(out, ROOT)))
    return 0


# ---------------------------------------------------------------------------------------------------------------------
# --pair-planes (folded in from tools/pair_planes.py by simulation agent S6, 2026-12-01; the code is S5's, unchanged
# but for main -> main_pair_planes; tools/pair_planes.py is now a shim that re-exports it).  Its own description:
#
#   pair_planes.py - every stretch of a differential pair that has no solid plane on the copper layer next to it.
#
#   Shared by both boards (simulation agent S5, 2026-12-01; from strategy review B's finding B5: on the pod's RC2.1 the
#   In3 and In4 ground fills stop short of the connector end, so the pairs there run on B.Cu with nothing nearer than In2,
#   0.83 mm up, while the eye and clock models took every B.Cu pair as 98 ohm over In4).
#
#   For each leg of each pair in sim/pair_skew.py's list for the board (the list --return-vias and --gnss-keepout use),
#   every track segment is sampled every STEP mm.  At each sample the copper layer directly above and directly below is
#   tested for a zone fill (ground or a supply pour: an AC reference) under the track and MARGIN mm beyond each edge:
#     outer layers (F, B)   need the one layer next to them;
#     inner layers          are "ok" with both neighbours, "one-sided" with one, "none" with neither;
#     "edge"                every neighbour needed is under the track's centre, but one ends within MARGIN of its edge.
#   Samples within VIA_SKIP mm of a via of either leg (the antipads there), or inside one of the net's own pads, are
#   skipped.  Samples in the same state that touch become one stretch, across segments; a stretch is reported when it is
#   at least MIN_MM long.  For each: the nearest layer that does have fill above and below it, the dielectric between
#   (face to face), and how far the track's own layer's fill stands off its edge (the coplanar gap, up to 1 mm).
#
#       ~/.local/micromamba/envs/em/bin/python tools/pair_planes.py [board.kicad_pcb] [--name DroneChirp-TXR]
#           [--json OUT] [--patch LAYER:x0,y0,x1,y1 ...] [--frame board|kicad] [--gate] [--all]
#           [--solve CLASSES.json [--also CLASS ...]]
#
#   --patch adds a rectangle of fill on a layer before the scan (what a ground patch would restore), in the board's own
#   frame unless --frame kicad.  --gate exits 1 when any pair has a stretch with no plane next to it ("none" on an inner
#   layer, or an outer layer's one neighbour missing).  Prints one line a stretch and a table by pair.
#
#       import pair_planes
#       S = pair_planes.Scan(pcb, name)          # S.rows (stretches), S.by_pair
#       S.annotate(hops)                         # each line piece's "runs": [(mm, class or None), ...] (sim/clock_paths.piece)
#       pair_planes.solve_classes(names, stack, out)                   # each class's pair, field-solved (sim/em_lib/xsec.py)
# sim/em_lib for stacks and xsec, appended so that it shadows none of the modules above
if os.path.join(ROOT, "sim", "em_lib") not in sys.path:
    sys.path.append(os.path.join(ROOT, "sim", "em_lib"))
import argparse  # noqa: E402
_PAIR_PLANES_DOC = "pair_planes.py - every stretch of a differential pair that has no solid plane on the copper layer next to it."

STEP = 0.25        # mm between samples along a track
MARGIN = 0.30      # mm of fill asked beyond each edge of the track (about 1.5 x the 0.2 mm to the plane)
MIN_MM = 1.0       # a stretch shorter than this is not reported (an antipad, a neck between two vias)
VIA_SKIP = 1.30    # mm from a via's centre: the largest antipad (0.9 mm) + MARGIN + half a track
SIDES = (0.15, 0.20, 0.25, 0.35, 0.50, 0.75, 1.00)   # mm from the track's edge: where its own layer's fill is looked for


def layer_z(stack_name):
    """Every copper layer's (top face, bottom face) depth below F.Cu's top (mm), from sim/em_lib/stacks.py."""
    import stacks
    z, out = 0.0, {}
    for nm, kind, t, _m, _f in stacks.STACKS[stack_name]["layers"]:
        if kind == "cu":
            out[nm] = (z, z + t)
        z += t
    return out


def gap_mm(z, a, b):
    """The dielectric between two copper layers, face to face."""
    (a0, a1), (b0, b1) = z[a], z[b]
    return round(b0 - a1 if b0 > a0 else a0 - b1, 4)


class Scan:
    def __init__(self, pcb, name=None, patches=(), step=STEP, margin=MARGIN, min_mm=MIN_MM, pairs=None):
        import extract_rf as X
        import pair_skew as PS
        import stacks
        from shapely.geometry import Polygon, box
        from shapely.strtree import STRtree
        self.pcb, self.step, self.margin, self.min_mm = pcb, step, margin, min_mm
        self.name = name or os.path.basename(ROOT)
        B = self.B = X.load(pcb)
        self.cu = list(B["cu"])
        self.z = layer_z(stacks.for_board(pcb))
        self.origin = tuple(B.get("origin") or (0.0, 0.0))
        polys = {}
        for f in B["fills"]:
            p = Polygon(f["pts"])
            if not p.is_valid:
                p = p.buffer(0)
            if not p.is_empty:
                polys.setdefault(f["layer"], []).append(p)
        for (layer, x0, y0, x1, y1) in patches:
            polys.setdefault(layer, []).append(box(x0, y0, x1, y1))
        self.tree = {l: STRtree(v) for l, v in polys.items()}
        self.polys = polys
        self.pads = B["pads"]
        self.pairs = pairs if pairs is not None else PS.PAIRS_BY_BOARD.get(self.name, [])
        self.full = {}
        for s in B["segs"]:
            self.full.setdefault(s["net"].split("/")[-1], s["net"])
        for k, p in self.pads.items():
            self.full.setdefault(p["net"].split("/")[-1], p["net"])
        self.rows, self.by_pair = [], []
        for row in self.pairs:
            self._pair(row)

    # ---- geometry --------------------------------------------------------------------------------------------------
    def covered(self, layer, x, y):
        from shapely.geometry import Point
        t = self.tree.get(layer)
        if t is None:
            return False
        p = Point(x, y)
        return any(self.polys[layer][i].contains(p) for i in t.query(p))

    def under(self, layer, x, y, nx, ny, half):
        """Fill on `layer` under the track's centre and `half` either side of it (nx, ny: the unit normal)."""
        return (self.covered(layer, x, y) and self.covered(layer, x + nx * half, y + ny * half)
                and self.covered(layer, x - nx * half, y - ny * half))

    def state(self, layer, x, y, nx, ny, w):
        """(state, the neighbours with fill, nearest filled layer above, below) at one point of a track."""
        i = self.cu.index(layer)
        half = w / 2 + self.margin
        nb = [l for l in (self.cu[i - 1] if i > 0 else None, self.cu[i + 1] if i + 1 < len(self.cu) else None) if l]
        have = [l for l in nb if self.covered(l, x, y)]
        up = next((l for l in self.cu[:i][::-1] if self.covered(l, x, y)), None)
        dn = next((l for l in self.cu[i + 1:] if self.covered(l, x, y)), None)
        if len(have) == len(nb):
            st = "ok" if all(self.under(l, x, y, nx, ny, half) for l in nb) else "edge"
        elif have:
            st = "one-sided"
        else:
            st = "none"
        return st, up, dn

    def side(self, layer, x, y, nx, ny, w):
        """How far the layer's own fill stands off the track's edge, on its nearer side (None: over 1 mm)."""
        for d in SIDES:
            if self.covered(layer, x + nx * (w / 2 + d), y + ny * (w / 2 + d)) or \
                    self.covered(layer, x - nx * (w / 2 + d), y - ny * (w / 2 + d)):
                return d
        return None

    def leg_nets(self, spec):
        """The nets of a leg: its first net and the net beyond each series part."""
        net0, start, series, end = spec
        nets, net = [], self.full.get(net0, net0)
        nets.append(net)
        for ref in series:
            ks = [k for k in self.pads if k[0] == ref]
            other = [self.pads[k]["net"] for k in ks if self.pads[k]["net"] != net]
            if not other:
                break
            net = other[0]
            nets.append(net)
        return nets

    def seg_samples(self, s, vias, pads):
        (ax, ay), (bx, by) = s["a"][:2], s["b"][:2]
        L = math.hypot(bx - ax, by - ay)
        if L < 1e-6:
            return []
        ux, uy = (bx - ax) / L, (by - ay) / L
        n = max(1, int(round(L / self.step)))
        out = []
        for k in range(n):
            t = (k + 0.5) * L / n
            x, y = ax + ux * t, ay + uy * t
            skip = any(math.hypot(x - v["x"], y - v["y"]) < VIA_SKIP for v in vias) or \
                any(abs(x - p["x"]) < p["w"] / 2 + 0.1 and abs(y - p["y"]) < p.get("h", p["w"]) / 2 + 0.1 for p in pads)
            st = ("skip", None, None) if skip else self.state(s["layer"], x, y, -uy, ux, s["w"])
            out.append((x, y, L / n, st))
        return out

    def _pair(self, row):
        import numpy as np
        from scipy.sparse import coo_matrix
        from scipy.sparse.csgraph import connected_components
        from scipy.spatial import cKDTree
        label, kind, f = row[0], row[1], row[2]
        legs = {leg: self.leg_nets(spec) for leg, spec in (("P", row[3]), ("N", row[4]))}
        allnets = {n for v in legs.values() for n in v}
        vias = [v for v in self.B["vias"] if v["net"] in allnets]
        tot, worst = {}, {"none": 0.0, "one-sided": 0.0, "edge": 0.0}
        for leg, nets in legs.items():
            for net in nets:
                pads = [p for p in self.pads.values() if p["net"] == net]
                smp = {}
                for s in self.B["segs"]:
                    if s["net"] != net:
                        continue
                    L = math.hypot(s["b"][0] - s["a"][0], s["b"][1] - s["a"][1])
                    nx, ny = (-(s["b"][1] - s["a"][1]) / L, (s["b"][0] - s["a"][0]) / L) if L > 1e-6 else (0.0, 0.0)
                    for (x, y, d, (st, up, dn)) in self.seg_samples(s, vias, pads):
                        if st == "skip":
                            continue
                        tot[(leg, s["layer"], st)] = tot.get((leg, s["layer"], st), 0.0) + d
                        if st != "ok":
                            sd = self.side(s["layer"], x, y, nx, ny, s["w"]) if st != "edge" else None
                            smp.setdefault((s["layer"], st), []).append((x, y, d, up, dn, s["w"], sd))
                for (layer, st), pts in smp.items():
                    xy = np.array([(p[0], p[1]) for p in pts])
                    pr = cKDTree(xy).query_pairs(1.6 * self.step, output_type="ndarray")
                    n = len(pts)
                    g = coo_matrix((np.ones(len(pr)), (pr[:, 0], pr[:, 1])), shape=(n, n)) if len(pr) else coo_matrix((n, n))
                    _, lab = connected_components(g, directed=False)
                    for c in range(lab.max() + 1):
                        q = [pts[i] for i in np.where(lab == c)[0]]
                        mm = sum(p[2] for p in q)
                        worst[st] = max(worst[st], mm)
                        if mm < self.min_mm:
                            continue
                        mode = lambda v: max(set(v), key=v.count)
                        up, dn, sd = mode([p[3] for p in q]), mode([p[4] for p in q]), mode([p[6] for p in q])
                        ends = max(((a, b) for a in q for b in q), key=lambda ab: math.hypot(ab[0][0] - ab[1][0], ab[0][1] - ab[1][1])) \
                            if len(q) <= 400 else (q[0], q[-1])
                        ox, oy = self.origin
                        self.rows.append(dict(
                            pair=label, leg=leg, net=net.split("/")[-1], layer=layer, state=st, mm=round(mm, 2), w=q[0][5],
                            a=[round(ends[0][0] - ox, 2), round(ends[0][1] - oy, 2)],
                            b=[round(ends[1][0] - ox, 2), round(ends[1][1] - oy, 2)],
                            above=up, above_mm=up and gap_mm(self.z, up, layer), below=dn, below_mm=dn and gap_mm(self.z, layer, dn),
                            above_share=round(sum(p[2] for p in q if p[3] == up) / mm, 2),
                            own_fill_mm=sd))
                        self.rows[-1]["cls"] = class_name(self.rows[-1])
        lay = {}
        for (leg, layer, st), v in tot.items():
            e = lay.setdefault(layer, dict(P=0.0, N=0.0, none=0.0, one_sided=0.0, edge=0.0))
            e[leg] += v
            if st != "ok":
                e[st.replace("-", "_")] += v / 2                 # the two legs' mean
        self.by_pair.append(dict(pair=label, kind=kind, rate=f, layers={k: {q: round(v, 2) for q, v in e.items()}
                                                                        for k, e in sorted(lay.items())},
                                 longest_none_mm=round(worst["none"], 2), longest_one_sided_mm=round(worst["one-sided"], 2),
                                 longest_edge_mm=round(worst["edge"], 2)))

    # ---- for the circuit models ----------------------------------------------------------------------------------
    def annotate(self, hops):
        """Give each line piece of a leg (pair_skew.Board.leg's hops) "runs": [(mm, class name or None), ...] in the
        order the leg is walked, summing to the piece's length (None: its planes are there).  No via or pad is skipped
        here: the circuit models take the copper as it is.  sim/clock_paths.piece reads it when its PLANES is set."""
        for h in hops:
            for q in h.get("pieces", []):
                if q.get("via"):
                    continue
                runs, end = [], None
                for a, b, lo in q.get("segs", []):
                    L = math.hypot(b[0] - a[0], b[1] - a[1])
                    if L < 1e-6:
                        continue
                    if end is not None and math.dist(b, end) < math.dist(a, end):
                        a, b = b, a                               # walk on from where the last segment ended
                    end = b
                    s = dict(a=a, b=b, layer=q["layer"], w=q["w_mm"])
                    nx, ny = -(b[1] - a[1]) / L, (b[0] - a[0]) / L
                    for (x, y, d, (st, up, dn)) in self.seg_samples(s, [], []):
                        nm = None
                        if st in ("none", "one-sided"):
                            nm = class_name(dict(layer=q["layer"], state=st, above=up, below=dn, w=q["w_mm"],
                                                 own_fill_mm=self.side(q["layer"], x, y, nx, ny, q["w_mm"])))
                        d *= lo / L
                        if runs and runs[-1][1] == nm:
                            runs[-1][0] += d
                        else:
                            runs.append([d, nm])
                q["runs"] = [(round(d, 4), nm) for d, nm in runs]
        return hops


# ---- the cross-section classes and their 2D solves ---------------------------------------------------------------------
def class_name(r):
    """A stretch's cross-section class: its layer, the nearest filled layer above and below ("x": none), whether its
    own layer's fill stands within 0.35 mm of it ("f"), and the leg's width where it is not 0.20 mm."""
    return "%s_%s_%s%s%s" % (r["layer"].split(".")[0], (r["above"] or "x").split(".")[0], (r["below"] or "x").split(".")[0],
                             "_f" if (r.get("own_fill_mm") and r["own_fill_mm"] <= 0.35) else "",
                             "" if abs(r["w"] - 0.20) < 0.026 else "_w%d" % round(r["w"] * 100))


def class_geom(name):
    q = name.split("_")
    cu = lambda v: None if v == "x" else v + ".Cu"
    w = next((int(v[1:]) / 100 for v in q[3:] if v.startswith("w")), 0.20)
    return dict(layer=q[0] + ".Cu", above=cu(q[1]), below=cu(q[2]), fill=0.25 if "f" in q[3:] else None, w=w)


def _solve(args):
    name, stack, gap = args
    import numpy as np
    import stacks
    import xsec
    g = class_geom(name)
    cu = stacks.copper(stack)
    top = g["above"] or cu[0]              # no fill above: the whole board up to F.Cu and the air over it
    bot = g["below"] or cu[-1]
    if cu.index(top) > cu.index(g["layer"]) or cu.index(bot) < cu.index(g["layer"]):
        raise ValueError("pair_planes: class %s names a layer on the wrong side of %s" % (name, g["layer"]))
    U = 3.0
    X = xsec.Section(mask=True, span=(top, bot), half_width=U, stack=stacks.xsec_stack(stack))
    w = g["w"]
    X.trace(g["layer"], -gap / 2 - w, -gap / 2, "S1").trace(g["layer"], gap / 2, gap / 2 + w, "S2")
    if g["fill"]:
        X.trace(g["layer"], -U, -gap / 2 - w - g["fill"], "GND").trace(g["layer"], gap / 2 + w + g["fill"], U, "GND")
    for pl in (g["above"], g["below"]):
        if pl and pl != g["layer"]:
            X.plane(pl)
    f = np.unique(np.concatenate([[1e6, 1e7, 1e8, 3e8, 5e8, 7.5e8], np.arange(1, 49) * 0.25e9]))
    r = X.solve(f, h_cu=0.006)
    m = r.mode["odd"]
    at = lambda fq, a: float(np.interp(fq, f, np.real(a)))
    # one leg alone on the same cross-section (a pair's legs where they part: a jog, a breakout, a split round a via)
    X1 = xsec.Section(mask=True, span=(top, bot), half_width=U, stack=stacks.xsec_stack(stack))
    X1.trace(g["layer"], -w / 2, w / 2, "S1")
    if g["fill"]:
        X1.trace(g["layer"], -U, -w / 2 - g["fill"], "GND").trace(g["layer"], w / 2 + g["fill"], U, "GND")
    for pl in (g["above"], g["below"]):
        if pl and pl != g["layer"]:
            X1.plane(pl)
    s1 = X1.solve(f, h_cu=0.006).mode["se"]
    return name, dict(geom=g, gap=gap, stack=stack, zdiff_1g=round(2 * at(1e9, m["z0"]), 2),
                      zcomm_1g=round(at(1e9, r.mode["even"]["z0"]) / 2, 2), eeff_odd_1g=round(at(1e9, m["eeff"]), 3),
                      loss_db_mm_1g875=round(at(1.875e9, m["a_db_mm"]), 5), z_single_1g=round(at(1e9, s1["z0"]), 2),
                      eeff_single_1g=round(at(1e9, s1["eeff"]), 3), f=f.tolist(),
                      z_odd_re=np.real(m["z0"]).tolist(), z_odd_im=np.imag(m["z0"]).tolist(),
                      gamma_re=np.real(m["gamma"]).tolist(), gamma_im=np.imag(m["gamma"]).tolist(),
                      z_se_re=np.real(s1["z0"]).tolist(), z_se_im=np.imag(s1["z0"]).tolist(),
                      gamma_se_re=np.real(s1["gamma"]).tolist(), gamma_se_im=np.imag(s1["gamma"]).tolist())


def solve_classes(names, stack, out, gap=0.15, jobs=4):
    """The 2D field solve (sim/em_lib/xsec.py) of each class's coupled pair, as built: Zdiff, the odd mode's eeff and
    loss, and the full curves, into the JSON `out` (kept: a class already there is not solved again)."""
    from multiprocessing import Pool
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    db = json.load(open(out)) if os.path.exists(out) else {}
    todo = [(n, stack, gap) for n in names if n not in db or "z_se_re" not in db[n]]
    if todo:
        with Pool(min(jobs, len(todo))) as P:
            for name, d in P.imap_unordered(_solve, todo):
                db[name] = d
                json.dump(db, open(out + ".tmp", "w"))
                os.replace(out + ".tmp", out)
    return db


def main_pair_planes(argv=None):
    ap = argparse.ArgumentParser(description=_PAIR_PLANES_DOC)
    ap.add_argument("board", nargs="?", default=os.path.join(ROOT, "hardware", os.path.basename(ROOT) + ".kicad_pcb"))
    ap.add_argument("--name", default=None, help="whose pair list (DroneChirp-TXR or DroneChirp-ECP5; default this repo)")
    ap.add_argument("--json", default=None)
    ap.add_argument("--patch", nargs="*", default=[], help="LAYER:x0,y0,x1,y1 a rectangle of fill to add first")
    ap.add_argument("--frame", choices=("board", "kicad"), default="board", help="the --patch rectangles' frame")
    ap.add_argument("--min-mm", type=float, default=MIN_MM)
    ap.add_argument("--gate", action="store_true")
    ap.add_argument("--all", action="store_true", help="list the one-sided and plane's-edge stretches too")
    ap.add_argument("--solve", default=None, metavar="JSON", help="2D-solve each cross-section class found (and the "
                    "classes named with --also) into this file, and print them")
    ap.add_argument("--also", nargs="*", default=[], help="more class names for --solve (a reference: B_x_In4_f)")
    ap.add_argument("-j", "--jobs", type=int, default=4)
    a = ap.parse_args(argv)
    import extract_rf as X
    ox, oy = (X.load(a.board).get("origin") or (0.0, 0.0)) if a.frame == "board" else (0.0, 0.0)
    patches = []
    for p in a.patch:
        layer, r = p.split(":")
        x0, y0, x1, y1 = (float(v) for v in r.split(","))
        patches.append((layer, x0 + ox, y0 + oy, x1 + ox, y1 + oy))
    S = Scan(a.board, a.name, patches=patches, min_mm=a.min_mm)
    print("pair_planes: %s (%s), %d pairs, %s%s; coordinates in the board's frame (KiCad's less %g, %g)" % (
        os.path.relpath(a.board, ROOT) if os.path.abspath(a.board).startswith(ROOT) else a.board, S.name, len(S.pairs),
        "/".join(l.split(".")[0] for l in S.cu), "; patches %s" % a.patch if a.patch else "", S.origin[0], S.origin[1]))
    for r in sorted(S.rows, key=lambda r: (("none", "one-sided", "edge").index(r["state"]), r["pair"], r["leg"], -r["mm"])):
        if r["state"] != "none" and not a.all:
            continue
        print("  %-9s %-34s %s %-7s %5.1f mm  (%.1f, %.1f) -> (%.1f, %.1f)  nearest fill: above %s, below %s; own layer's %s" % (
            r["state"], r["pair"][:34], r["leg"], r["layer"], r["mm"], r["a"][0], r["a"][1], r["b"][0], r["b"][1],
            "%s %.2f mm" % (r["above"], r["above_mm"]) if r["above"] else "none",
            "%s %.2f mm" % (r["below"], r["below_mm"]) if r["below"] else "none",
            "%.2f mm off" % r["own_fill_mm"] if r["own_fill_mm"] else "over 1 mm off"))
    print("| pair | copper by layer, mm (P / N) | no plane next to it, mm | one-sided, mm | plane's edge, mm | "
          "longest stretch: none / one-sided |")
    print("|---|---|---|---|---|---|")
    bad = 0
    for p in S.by_pair:
        none = sum(e["none"] for e in p["layers"].values())
        one = sum(e["one_sided"] for e in p["layers"].values())
        bad += p["longest_none_mm"] >= a.min_mm
        cell = lambda k: ", ".join("%s %.1f" % (l.split(".")[0], e[k]) for l, e in p["layers"].items() if e[k] >= 0.3) or "-"
        print("| %s | %s | %s | %s | %s | %.1f / %.1f |" % (
            p["pair"], ", ".join("%s %.1f / %.1f" % (l.split(".")[0], e["P"], e["N"]) for l, e in p["layers"].items()),
            cell("none"), cell("one_sided"), cell("edge"), p["longest_none_mm"], p["longest_one_sided_mm"]))
    print("pair_planes: %d of %d pairs have a stretch of %.1f mm or more with no plane next to it" % (bad, len(S.by_pair), a.min_mm))
    cls = {}
    for r in S.rows:
        if r["state"] != "edge":
            c = cls.setdefault(r["cls"], dict(state=r["state"], mm=0.0, pairs=set()))
            c["mm"] += r["mm"] / 2
            c["pairs"].add(r["pair"].split(" (")[0])
    cls = {k: dict(v, mm=round(v["mm"], 1), pairs=sorted(v["pairs"])) for k, v in sorted(cls.items(), key=lambda kv: -kv[1]["mm"])}
    if a.solve:
        import stacks
        db = solve_classes(list(cls) + list(a.also), stacks.for_board(a.board), a.solve, jobs=a.jobs)
        print("| class (layer, fill above, below, own fill, width) | state | mm on the board (the legs' mean) | Zdiff, ohm | "
              "eeff, odd | Zcomm, ohm | loss at 1.875 GHz, dB/mm | one leg alone, ohm | pairs |")
        print("|---|---|---|---|---|---|---|---|---|")
        for k in list(a.also) + list(cls):
            d, c = db[k], cls.get(k, dict(state="reference", mm=0.0, pairs=[]))
            print("| %s | %s | %s | %.1f | %.2f | %.1f | %.4f | %.1f | %s |" % (
                k, c["state"], c["mm"] or "-", d["zdiff_1g"], d["eeff_odd_1g"], d["zcomm_1g"], d["loss_db_mm_1g875"],
                d["z_single_1g"], ", ".join(c["pairs"])))
    if a.json:
        json.dump(dict(board=a.board, name=S.name, origin=S.origin, patches=a.patch, step=STEP, margin=MARGIN, min_mm=a.min_mm,
                       stretches=S.rows, pairs=S.by_pair, classes=cls), open(a.json, "w"), indent=1)
    return 1 if (a.gate and bad) else 0


if __name__ == "__main__":
    sys.exit(main_in2(sys.argv) if sys.argv[1:2] == ["--in2"] else
             main_return(sys.argv) if sys.argv[1:2] == ["--return-vias"] else
             main_gnss(sys.argv) if sys.argv[1:2] == ["--gnss-keepout"] else
             main_outer(sys.argv) if sys.argv[1:2] == ["--outer-ref"] else
             main_pair_planes(sys.argv[2:]) if sys.argv[1:2] == ["--pair-planes"] else main(sys.argv))
