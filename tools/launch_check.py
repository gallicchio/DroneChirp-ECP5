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
"""
import os, re, sys, math, json, glob
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "gen"))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "sim"))
import board_info as BI
from sexp import parse, kids, kid, val, num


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
    board file's footprints (the page origin BI.ORIGIN, the board BI.BOARD_H high)."""
    out = {}
    doc = parse(open(pcb, encoding="utf-8").read())[0]
    H = float(BI.BOARD_H) if hasattr(BI, "BOARD_H") else 100.0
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
                out[key] = (x - BI.ORIGIN[0], (BI.ORIGIN[1] + H) - y, w, h)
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


def in2_reference_all(pcb, k=IN2_REF_K):
    """in2_reference for each of the board's In2 50 ohm widths and each of its reference layers (board_stack)."""
    rows, fails = [], []
    for w0, refs in board_stack(pcb)[2]:
        for ref in refs:
            r, f = in2_reference(pcb, ref_layer=ref, k=k, w0=w0)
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
        _DOC[key] = parse(open(pcb, encoding="utf-8").read())[0]
    return _DOC[key]


def in2_reference(pcb, ref_layer="In3.Cu", ref_net="GND", k=IN2_REF_K, w0=None):
    """The In2 50 ohm segments and the fill under them (the module's docstring).  Returns (rows, failures)."""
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
    for z in kids(doc, "zone"):
        zn = kid(z, "name")
        zn = str(val(zn, 1)) if zn is not None else ""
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
                n_pts += 1
                if not fill.covers(px, py):
                    bad.append((round(px, 2), round(py, 2), round(o, 2)))
        rows.append(dict(net=net, a=[round(a[0], 2), round(a[1], 2)], b=[round(b[0], 2), round(b[1], 2)], w=w,
                         points=n_pts, uncovered=len(bad), first=bad[0] if bad else None))
        if bad:
            fails.append("%s: In2 line (%.2f, %.2f)-(%.2f, %.2f), %.2f mm: %d of %d points without %s %s fill under or "
                         "%.0f widths beside it, first at (%.2f, %.2f), %.2f mm off its centre"
                         % (net.split("/")[-1], a[0], a[1], b[0], b[1], w, len(bad), n_pts, ref_layer, ref_net, k, *bad[0]))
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
    for v in fast:
        d = min((math.hypot(v["x"] - x, v["y"] - y) for x, y in gnd), default=1e9)
        if d > RETURN_REACH:
            fails.append("%s via at (%.2f, %.2f): nearest ground via %.2f mm" % (short(v["net"]), v["x"] - ox, v["y"] - oy, d))
            continue
        # (2026-11-26, the coordinator: and that ground via joined to every ground fill it passes, its pad over the fill
        # by GROUND_JOIN at least: a fast via's antipads, 0.8-0.9 mm, can swallow a nearer ground via whole)
        why = []
        poured = []
        for x, y in gnd:
            if math.hypot(v["x"] - x, v["y"] - y) <= RETURN_REACH:
                bad = _unjoined_layers(fills, x, y, gsize[(x, y)] / 2)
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
            unjoined.append("GND VIA UNJOINED: %s via at (%.2f, %.2f): its ground vias %s" % (
                short(v["net"]), v["x"] - ox, v["y"] - oy, "; ".join(why)))
    fails += unjoined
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
    print("launch_check --return-vias: %s" % ("%d failure(s)" % len(fails) if fails else
                                              "every one has a ground via within %.1f mm, joined to every ground fill "
                                              "it passes" % RETURN_REACH))
    return 1 if fails else 0


# ---- the GNSS keep-out (parity item P29; S2e, 2026-11-26; docs/SIMULATION_PLAN.md section 5) ------------------------
# Per board: the GNSS jacks, the input lines' nets (jack to the first LNA's input: J?01.1 -> C?01 -> FL?01 -> L?01 ->
# the LNA) and the GNSS cans (footprint key: its outline, mm, unrotated).  The fast nets are every leg of every pair in
# sim/pair_skew.py's list for the board, through its series parts (as --return-vias).
GNSS_KEEPOUT = {
    "DroneChirp-TXR": dict(jacks=("J701", "J801"), input_re=r"(^|/)G[01]_(JACK|N1|S0|A0)$",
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
    in2_rows, in2_fails = in2_reference_all(BI.PCB)      # the board file's In2 50 ohm lines over In3 (the docstring)
    fails += in2_fails
    print("  In2 50 ohm lines: %d segments, %d without In3's fill under them" % (len(in2_rows), len(in2_fails)))
    out = os.path.join(BI.CHECKS, "launches.json")
    os.makedirs(BI.CHECKS, exist_ok=True)
    json.dump(dict(gerbers=os.path.relpath(gdir, ROOT), rows=rows, in2_lines=in2_rows, failures=fails), open(out, "w"), indent=1)
    for row in rows:
        print("  %-8s (%6.2f, %6.2f)  %s" % (row["ref"], row["x"], row["y"],
              "  ".join("%s %s" % (k, ("%.2f mm" % v) if v else ">4 mm") for k, v in row.items() if k.endswith("_Cu"))))
    if fails:
        print("launch_check: %d failure(s)" % len(fails))
        for f in fails:
            print("  - " + f)
        return 1
    print("launch_check: %d SMA launches and %d relieved pads as designed -> %s" % (len(RS.LAUNCH_SMAS), len(RS.RELIEF_PADS), os.path.relpath(out, ROOT)))
    return 0


if __name__ == "__main__":
    sys.exit(main_in2(sys.argv) if sys.argv[1:2] == ["--in2"] else
             main_return(sys.argv) if sys.argv[1:2] == ["--return-vias"] else
             main_gnss(sys.argv) if sys.argv[1:2] == ["--gnss-keepout"] else main(sys.argv))
