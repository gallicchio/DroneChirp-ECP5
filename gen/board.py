#!/usr/bin/env python3
"""Make hardware/DroneChirp-TXR.kicad_pcb from the netlist and the placement plan (build/placement.json, made by
gen/placement.py), with the planned copper and the pours (gen/routes.py).

    python3 gen/board.py --place      outline, slots, marks, every part placed with its nets, the planes: no tracks
    python3 gen/board.py              the same, then the planned copper and the router (gen/routes.py)
    python3 gen/board.py --sync-values  only the routed board's values and BOARD_FIELDS, from a new netlist (a change
                                      of part values only, such as the filter refit: no re-route)

Runs inside KiCad's own Python (it relaunches itself there through tools/kienv.py), so pcbnew does every rotation
and flip, and the plan's model of them is checked against pcbnew's result (J1's pads against the SYZYGY template,
the RF pads against their lines) before any copper is laid.  Board coordinates are millimetres from the board's
top-left corner, x right, y down (gen/outline.py); board_info.ORIGIN puts that corner on KiCad's page.
After CostasLink-PYNQ-Z2's gen/board.py.
"""
import json, math, os, sys, time, zlib
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, HERE)

if "--inside" not in sys.argv:
    import subprocess, kienv
    p = subprocess.Popen(kienv.python() + [os.path.abspath(__file__), "--inside"] + sys.argv[1:],
                         cwd=ROOT, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, bufsize=1,
                         env=dict(os.environ, PYTHONHASHSEED="0", PYTHONUNBUFFERED="1"))
    for line in p.stdout:
        if "Font '" not in line:
            sys.stdout.write(line); sys.stdout.flush()
    sys.exit(p.wait())

import pcbnew
from sexp import parse, kids, kid, val
import board_info as BI
import outline as O
import placement as PL

HW = BI.HW
PCB = BI.PCB
# DroneChirp-ECP5: DRONECHIRP_OUT=<dir> writes the board (and the project files its refill and DRC read, and the route
# report) there instead of hardware/: seeds routed side by side (COSTASLINK_ROUTE_SEED) then do not write one file
OUT_DIR = os.environ.get("DRONECHIRP_OUT", "")
if OUT_DIR:
    OUT_DIR = os.path.abspath(OUT_DIR)
    os.makedirs(OUT_DIR, exist_ok=True)
    PCB = os.path.join(OUT_DIR, BI.NAME + ".kicad_pcb")
PRJ_DIR = os.path.dirname(PCB)
REPORT = os.path.join(OUT_DIR, "route_report.json") if OUT_DIR else os.path.join(ROOT, "build", "route_report.json")
NETLIST = BI.NETLIST
LIBDIR = os.path.join(HW, "lib", BI.LIB + ".pretty")
# (the layout rework agent, 2026-11-26) DRONECHIRP_HW_FROZEN=<dir>: the netlist (<dir>/netlist.net) and the footprint
# library (<dir>/lib/) from a frozen copy, so a trial is not broken by a schematic build rewriting hardware/ under it
if os.environ.get("DRONECHIRP_HW_FROZEN"):
    NETLIST = os.path.join(os.environ["DRONECHIRP_HW_FROZEN"], "netlist.net")
    LIBDIR = os.path.join(os.environ["DRONECHIRP_HW_FROZEN"], "lib", BI.LIB + ".pretty")
ORIGIN = BI.ORIGIN
PLAN = os.path.join(ROOT, "hardware", "placement.json")   # (ECP5 layout agent 12, 2026-12-01: the frozen placement, tools/make_placement.py)
# DroneChirp-ECP5: DRONECHIRP_PLACEMENT=<json> places (and plans the escapes on) a candidate placement instead, for a
# trial while build/placement.json stays as it is (gen/routes.plan_obj reads the same)
PLAN = os.path.abspath(os.environ.get("DRONECHIRP_PLACEMENT", PLAN))


def mm(v):
    return pcbnew.FromMM(float(v))


def P(x, y):
    """Board coordinates (mm from the top-left corner) to KiCad's."""
    return pcbnew.VECTOR2I(mm(ORIGIN[0] + x), mm(ORIGIN[1] + y))


def B(v):
    """KiCad's coordinates back to board millimetres."""
    return (pcbnew.ToMM(v.x) - ORIGIN[0], pcbnew.ToMM(v.y) - ORIGIN[1])


# The symbol fields a footprint carries (hidden, on F.Fab): the part numbers, and Production (gen/sch_util.part: "DNP"
# on the MMCX test jacks).  KiCad's DRC schematic parity check wants every symbol field on the footprint too: without
# Production it reported "Missing symbol field 'Production' in footprint" on each of the 11 jacks (E9, agent 23f,
# 2026-12-18; the pod's gen/board.py since 2026-12-10).
BOARD_FIELDS = ("LCSC", "MPN", "Production")


def read_netlist(path):
    doc = parse(open(path, encoding="utf-8").read())[0]
    comps = {}
    for c in kids(kid(doc, "components"), "comp"):
        ref = val(kid(c, "ref"))
        fields = {}
        fl = kid(c, "fields")
        for f in kids(fl, "field") if fl else []:
            if len(f) > 2:
                fields[val(kid(f, "name"))] = val(f, 2)
        props = {}
        for p in kids(c, "property"):
            nm = kid(p, "name")
            if nm:
                props[val(nm)] = val(kid(p, "value")) if kid(p, "value") else ""
        comps[ref] = dict(value=val(kid(c, "value")), footprint=val(kid(c, "footprint")), fields=fields, dnp="dnp" in props)
    nets = {}
    for n in kids(kid(doc, "nets"), "net"):
        nets[val(kid(n, "name"))] = [(val(kid(x, "ref")), val(kid(x, "pin"))) for x in kids(n, "node")]
    return comps, nets


# DroneChirp-ECP5: JLCPCB's JLC06161H-7628, 1.6 mm (ECP5-2ADC-2DAC's pcb/board.py; their Layer Stackup dialog): F.Cu the
# RF lines (CPWG over In1 at 0.2104 mm, the pod's geometry unchanged) and signals, In1 a solid ground, In2 and In3
# signals with the supplies' pours, In4 a solid ground, B.Cu the heaters, signals under a ground fill
# (Layout agent 10, 2026-11-27, parity P31: the owner chose 8 layers) the stack from gen/stack.py: JLCPCB's
# JLC08161H-7628 by default, F | In1 GND | In2 signals | In3 GND | In4 supplies | In5 signals | In6 GND | B, the same
# 0.2104 mm of 7628 under F and over B; DRONECHIRP_LAYERS=6 the JLC06161H-7628 above
import stack as ST
STACKUP = list(ST.STACKUP)


def setup(board):
    board.SetCopperLayerCount(ST.N_CU)
    # the sheet (board_info.SHEET, 2026-12-01): the title block here; the paper on the saved file (set_sheet_paper),
    # because pcbnew's Python has no PAGE_INFO (the A3 request that stood here until then never took)
    S = BI.SHEET
    t = board.GetTitleBlock()
    t.SetTitle(S["title"]); t.SetRevision(S["rev"]); t.SetDate(S["date"]); t.SetCompany(S["company"])
    for k, c in enumerate(S["comments"]):
        t.SetComment(k, c)
    board.SetTitleBlock(t)
    ds = board.GetDesignSettings()
    ds.SetBoardThickness(mm(1.6))
    # DroneChirp-ECP5: the board's own minimums are gen/project.LIMITS' (0.1 mm and 0.3/0.15 mm vias for the BGA escapes;
    # the classes and the BGA_FANOUT rule hold 0.15 mm everywhere else)
    ds.m_MinClearance = mm(0.1)
    ds.m_HoleClearance = mm(0.2)
    ds.m_HoleToHoleMin = mm(0.25)
    ds.m_CopperEdgeClearance = mm(0.3)
    ds.m_TrackMinWidth = mm(0.1)
    ds.m_ViasMinSize = mm(0.3)
    ds.m_MinThroughDrill = mm(0.15)
    ds.m_SolderMaskMinWidth = mm(0.0)
    ds.m_SolderMaskExpansion = mm(0.0)
    for name in ST.INNER:
        board.SetLayerType(board.GetLayerID(name), pcbnew.LT_SIGNAL)
    ds.SetAuxOrigin(P(0, O.L))
    ds.SetGridOrigin(P(0, O.L))


def set_sheet_paper():
    """The saved board's page, from board_info.SHEET (a board loaded and saved again keeps it)."""
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import translate_board
    translate_board.set_paper(PCB, BI.SHEET["paper"], bool(BI.SHEET.get("portrait")), BI.SHEET.get("size"))


def same_sheet(src):
    """A routed board whose copper is reused or refilled must sit where this generator puts its own.  A board from
    before the sheet (2026-12-01: origin (25, 105) -> board_info.SHEET's) is moved first, with
    `tools/translate_board.py SRC OUT --sheet`."""
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import board_frame
    board_frame.need_generator_frame(src, BI, "board")


def edge_segment(board, a, b):
    s = pcbnew.PCB_SHAPE(board)
    s.SetShape(pcbnew.SHAPE_T_SEGMENT)
    s.SetStart(P(*a)); s.SetEnd(P(*b))
    s.SetLayer(pcbnew.Edge_Cuts); s.SetWidth(mm(0.1))
    board.Add(s)


def outline(board):
    """The pod's outline (O.OUTLINE, the T: rounded at its convex corners, sharp at the two inside corners, which the
    router's bit rounds) and the milled slots round the regulated zone (closed rectangles inside it)."""
    r = O.CORNER_R
    pts = O.OUTLINE
    n = len(pts)
    ends = []                                      # each corner's (in, out) points after its fillet
    for i in range(n):
        p0, p1, p2 = pts[i - 1], pts[i], pts[(i + 1) % n]
        d_in = ((p1[0] - p0[0]), (p1[1] - p0[1]))
        d_out = ((p2[0] - p1[0]), (p2[1] - p1[1]))
        ln_in, ln_out = math.hypot(*d_in), math.hypot(*d_out)
        u_in = (d_in[0] / ln_in, d_in[1] / ln_in)
        u_out = (d_out[0] / ln_out, d_out[1] / ln_out)
        convex = u_in[0] * u_out[1] - u_in[1] * u_out[0] > 0          # clockwise on a y-down page: a right turn
        if convex:
            a = (p1[0] - u_in[0] * r, p1[1] - u_in[1] * r)
            c = (p1[0] + u_out[0] * r, p1[1] + u_out[1] * r)
            centre = (a[0] + u_out[0] * r, a[1] + u_out[1] * r)
            s = pcbnew.PCB_SHAPE(board)
            s.SetShape(pcbnew.SHAPE_T_ARC)
            s.SetCenter(P(*centre))
            s.SetStart(P(*a))
            s.SetArcAngleAndEnd(pcbnew.EDA_ANGLE(90, pcbnew.DEGREES_T), True)
            s.SetLayer(pcbnew.Edge_Cuts); s.SetWidth(mm(0.1))
            board.Add(s)
            ends.append((a, c))
        else:
            ends.append((p1, p1))
    for i in range(n):
        edge_segment(board, ends[i][1], ends[(i + 1) % n][0])
    for (x0, y0, x1, y1) in O.SLOTS:
        s = pcbnew.PCB_SHAPE(board)
        s.SetShape(pcbnew.SHAPE_T_RECT)
        s.SetStart(P(x0, y0)); s.SetEnd(P(x1, y1))
        s.SetLayer(pcbnew.Edge_Cuts); s.SetWidth(mm(0.1))
        board.Add(s)
    for (x, y) in getattr(O, "LACING", ()):        # (Layout agent 11: the cable tie-down holes, plain, in the outline)
        s = pcbnew.PCB_SHAPE(board)
        s.SetShape(pcbnew.SHAPE_T_CIRCLE)
        s.SetCenter(P(x, y)); s.SetEnd(P(x + O.LACING_D / 2, y))
        s.SetLayer(pcbnew.Edge_Cuts); s.SetWidth(mm(0.1))
        board.Add(s)


def marks(board):
    """Fiducials: a 1 mm copper disc in a 2 mm mask opening, a rule area keeping the pour 1.5 mm off."""
    def disc(layer, x, y, r):
        s = pcbnew.PCB_SHAPE(board)
        s.SetShape(pcbnew.SHAPE_T_CIRCLE)
        s.SetCenter(P(x, y)); s.SetEnd(P(x + r, y))
        s.SetFilled(True); s.SetWidth(0)
        s.SetLayer(layer)
        board.Add(s)
    # (Layout agent 11, 2026-12-01; review B12) the same three on the bottom: 449 parts are placed there
    for x, y in PL.FIDUCIALS:
        for cu, mask in ((pcbnew.F_Cu, pcbnew.F_Mask), (pcbnew.B_Cu, pcbnew.B_Mask)):
            disc(cu, x, y, 0.5)
            disc(mask, x, y, 1.0)
            z = pcbnew.ZONE(board)
            z.SetIsRuleArea(True)
            z.SetDoNotAllowZoneFills(True); z.SetDoNotAllowTracks(True); z.SetDoNotAllowVias(True)
            z.SetDoNotAllowPads(False); z.SetDoNotAllowFootprints(False)
            z.SetLayer(cu)
            z.SetZoneName("fiducial")
            ol = z.Outline()
            ol.NewOutline()
            for k in range(16):
                a = 2 * math.pi * k / 16
                v = P(x + 1.5 * math.cos(a), y + 1.5 * math.sin(a))
                ol.Append(v.x, v.y)
            board.Add(z)
    # (ECP5 layout agent 12) the local fiducials, on their part's face only
    for x, y, side in getattr(PL, "LOCAL_FIDUCIALS", ()):
        cu, mask = (pcbnew.F_Cu, pcbnew.F_Mask) if side == "F" else (pcbnew.B_Cu, pcbnew.B_Mask)
        disc(cu, x, y, 0.5)
        disc(mask, x, y, 1.0)
        z = pcbnew.ZONE(board)
        z.SetIsRuleArea(True)
        z.SetDoNotAllowZoneFills(True); z.SetDoNotAllowTracks(True); z.SetDoNotAllowVias(True)
        z.SetDoNotAllowPads(False); z.SetDoNotAllowFootprints(False)
        z.SetLayer(cu)
        z.SetZoneName("fiducial")
        ol = z.Outline()
        ol.NewOutline()
        for k in range(16):
            a = 2 * math.pi * k / 16
            v = P(x + 1.5 * math.cos(a), y + 1.5 * math.sin(a))
            ol.Append(v.x, v.y)
        board.Add(z)
    ladder(board)
    stackup_block(board)


def stackup_block(board):
    """(ECP5 layout agent 12's gates helper, 2026-12-01; review B12, tools/rules_check.py layer_marks) the stack-up as a
    printed block on User.Comments beside the board, on the sheet (board_info.SHEET: 20 mm free right of the outline),
    from gen/stack.STACKUP: what the file's (setup (stackup ...)) holds (set_stackup), where a person reading the
    drawing sees it.  Nothing on copper, mask or silk."""
    rows = ["STACK-UP", ST.NAME, "%.2f mm, %d layers" % (sum(t for _, _, t in ST.STACKUP), ST.N_CU)]
    role = {L: "GND" for L in ST.PLANES}
    if ST.POWER:
        role[ST.POWER] = "supplies"
    k = 0
    for name, kind, th in ST.STACKUP:
        if kind == "copper":
            k += 1
            outer = name in ("F.Cu", "B.Cu")
            rows.append("%d %s %s" % (k, name if outer else name.split(".")[0],
                                      "%gum" % round(th * 1000) if outer else role.get(name, "sig")))
        else:
            rows.append("  %s %g" % ("7628" if kind == "prepreg" else "core", th))
    t = pcbnew.PCB_TEXT(board)
    t.SetText("\n".join(rows))
    t.SetLayer(pcbnew.Cmts_User)
    t.SetPosition(P(O.W + 2.0 if hasattr(O, "W") else 82.0, O.DIG_Y0 + 2.0 if hasattr(O, "DIG_Y0") else -78.0))
    t.SetTextSize(pcbnew.VECTOR2I(mm(0.8), mm(0.8)))
    t.SetTextThickness(mm(0.12))
    t.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_LEFT)
    t.SetVertJustify(pcbnew.GR_TEXT_V_ALIGN_TOP)
    board.Add(t)


def ladder(board):
    """The copper layer numbers (gen/outline.LADDER; review B12): each copper layer's number, top down, in copper on
    that layer, in a strip where no layer has fill, track or via (a rule area on every copper layer)."""
    if not hasattr(O, "LADDER"):
        return
    x, y0, pitch, h = O.LADDER
    for k, name in enumerate(ST.CU):
        layer = board.GetLayerID(name)
        t = pcbnew.PCB_TEXT(board)
        t.SetText(str(k + 1))
        t.SetLayer(layer)
        t.SetPosition(P(x, y0 + k * pitch))
        t.SetTextSize(pcbnew.VECTOR2I(mm(h * 0.8), mm(h)))
        t.SetTextThickness(mm(0.2))
        t.SetMirrored(name == "B.Cu")
        board.Add(t)
    z = pcbnew.ZONE(board)
    z.SetIsRuleArea(True)
    z.SetDoNotAllowZoneFills(True); z.SetDoNotAllowTracks(True); z.SetDoNotAllowVias(True)
    z.SetDoNotAllowPads(False); z.SetDoNotAllowFootprints(False)
    ls = pcbnew.LSET()
    for name in ST.CU:
        ls.AddLayer(board.GetLayerID(name))
    z.SetLayerSet(ls)
    z.SetZoneName("layer numbers")
    ol = z.Outline()
    ol.NewOutline()
    x0, ya, x1, yb = O.LADDER_BOX
    for px, py in ((x0, ya), (x1, ya), (x1, yb), (x0, yb)):
        v = P(px, py)
        ol.Append(v.x, v.y)
    board.Add(z)


def stackup_text():
    """The board's stack-up as KiCad stores it in (setup ...), from gen/stack.STACKUP (review B12: the file had none,
    so KiCad showed its default).  JLC08161H-7628's figures: 7628 prepreg er 4.4, the 0.2 mm cores 4.36 (sim/em_lib/
    stacks.py); the mask 0.01 mm nominal."""
    er = {"prepreg": 4.4, "core": 4.36 if ST.L8 else 4.6}
    rows = ['(layer "F.SilkS" (type "Top Silk Screen"))', '(layer "F.Paste" (type "Top Solder Paste"))',
            '(layer "F.Mask" (type "Top Solder Mask") (thickness 0.01))']
    for name, kind, t in ST.STACKUP:
        if kind == "copper":
            rows.append('(layer "%s" (type "copper") (thickness %g))' % (name, t))
        else:
            rows.append('(layer "%s" (type "%s") (thickness %g) (material "FR4") (epsilon_r %g) (loss_tangent 0.02))' % (
                name, kind, t, er[kind]))
    rows += ['(layer "B.Mask" (type "Bottom Solder Mask") (thickness 0.01))', '(layer "B.Paste" (type "Bottom Solder Paste"))',
             '(layer "B.SilkS" (type "Bottom Silk Screen"))', '(copper_finish "ENIG")', '(dielectric_constraints yes)']
    return "\t\t(stackup\n" + "".join("\t\t\t%s\n" % r for r in rows) + "\t\t)\n"


def set_stackup():
    """Write the stack-up into the saved board's (setup ...) where it has none (pcbnew's Python does not build one)."""
    text = open(PCB, encoding="utf-8").read()
    if "(stackup" in text:
        return False
    i = text.find("\n\t(setup\n")
    if i < 0:
        print("board: no (setup ...) to put the stack-up in")
        return False
    j = i + len("\n\t(setup\n")
    open(PCB, "w", encoding="utf-8").write(text[:j] + stackup_text() + text[j:])
    return True


def load_fp(fpid):
    lib, name = fpid.split(":", 1)
    fp = pcbnew.FootprintLoad(LIBDIR, name)
    if fp is None:
        raise SystemExit("footprint %s not found in %s" % (fpid, LIBDIR))
    return fp


SEEDS = set()


def seed(what):
    n = zlib.crc32(("dronechirp:" + what).encode()) or 1
    assert n not in SEEDS, "two seeds collide: %s" % what
    SEEDS.add(n)
    pcbnew.KIID.SeedGenerator(n)


def place_parts(board, comps, nets, plan):
    netinfo = {}
    for name in nets:
        ni = pcbnew.NETINFO_ITEM(board, name)
        board.Add(ni)
        netinfo[name] = ni
    pin_net = {(ref, pin): name for name, nodes in nets.items() for ref, pin in nodes}
    fps, missing = {}, []
    for ref, c in sorted(comps.items()):
        if not c["footprint"] or c["footprint"].endswith(":"):
            continue
        seed(ref)
        fp = load_fp(c["footprint"])
        fp.SetReference(ref)
        fp.SetValue(c["value"])
        for k, v in c["fields"].items():
            if k in BOARD_FIELDS:
                fp.SetField(k, v)
                f = fp.GetField(k) if hasattr(fp, "GetField") else fp.GetFieldByName(k)
                f.SetVisible(False)
                f.SetLayer(pcbnew.F_Fab)
        if c["dnp"]:
            fp.SetDNP(True)
            fp.SetExcludedFromPosFiles(True)
            fp.SetExcludedFromBOM(True)
        board.Add(fp)
        if ref not in plan:
            missing.append(ref)
            x, y, rot, side = 60.0, 3.0 * len(missing), 0, "F"
        else:
            x, y, rot, side = plan[ref]
        fp.SetPosition(P(x, y))
        if side == "B":
            fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
        fp.SetOrientationDegrees(rot)
        for pad in fp.Pads():
            n = pin_net.get((ref, pad.GetNumber()))
            if n:
                pad.SetNet(netinfo[n])
        fps[ref] = fp
    return fps, netinfo, missing


def pad_xy(fps, ref, num):
    for p in fps[ref].Pads():
        if p.GetNumber() == num:
            return B(p.GetPosition())
    raise KeyError((ref, num))


def verify(fps):
    """pcbnew's pads where the plan says: J1 on the SYZYGY template (pad 1, 2, 39, 40), the RF pads on their lines."""
    probs = []
    # (DroneChirp-ECP5 has no SYZYGY connector to check against its template)
    for ref, num, xw in (("T201", "1", O.LINE_X["A"]), ("U204", "5", O.LINE_X["A"]), ("U204", "14", O.LINE_X["A"]), ("J201", "1", O.LINE_X["A"]),
                         ("T301", "1", O.LINE_X["B"]), ("U304", "5", O.LINE_X["B"]), ("U304", "14", O.LINE_X["B"]), ("J301", "1", O.LINE_X["B"])):
        x, y = pad_xy(fps, ref, num)
        if abs(x - xw) > 0.05:
            probs.append("%s.%s at x %.2f, its line is at %.2f" % (ref, num, x, xw))
    # the plan's own pad model against pcbnew's, for every pad of every part: a rotation or flip modelled wrong
    plan = PL.Plan()
    plan.pos = {r: tuple(v) for r, v in json.load(open(PLAN))["place"].items()}
    worst = (0.0, None)
    for ref, fp in fps.items():
        if ref not in plan.pos:
            continue
        nums = [p.GetNumber() for p in fp.Pads()]
        for p in fp.Pads():
            num = p.GetNumber()
            if not num or num not in plan.fp(ref)["pads"] or nums.count(num) > 1:
                continue                         # a number on several pads (a ground blade, a jack's legs): ambiguous
            px, py = plan.pad_xy(ref, num)
            x, y = B(p.GetPosition())
            d = math.hypot(px - x, py - y)
            if d > worst[0]:
                worst = (d, "%s.%s" % (ref, num))
    if worst[0] > 0.02:
        probs.append("the plan's pad model is off by %.3f mm at %s" % worst)
    return probs


def zone(board, net, layer, poly, name, priority=0, clearance=0.2, min_w=0.2):
    z = pcbnew.ZONE(board)
    z.SetLayer(layer)
    z.SetNet(net)
    z.SetZoneName(name)
    z.SetAssignedPriority(priority)
    z.SetLocalClearance(mm(clearance))
    z.SetMinThickness(mm(min_w))
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
    z.SetThermalReliefGap(mm(0.25))
    z.SetThermalReliefSpokeWidth(mm(0.3))
    z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
    ol = z.Outline()
    ol.NewOutline()
    for x, y in poly:
        v = P(x, y)
        ol.Append(v.x, v.y)
    board.Add(z)
    return z


def planes(board, netinfo):
    """Ground on every layer over the whole board (In1 solid; the others round the copper laid on them).
    The supplies' pours on In2 come with the routing (gen/routes.py)."""
    full = [(0, O.DIG_Y0), (O.W, O.DIG_Y0), (O.W, O.L), (0, O.L)]
    g = netinfo["GND"]
    order = (["In1.Cu", "In4.Cu", "F.Cu", "In2.Cu", "In3.Cu", "B.Cu"] if not ST.L8 else
             ["In1.Cu", "In6.Cu", "F.Cu", "In2.Cu", "In3.Cu", "In4.Cu", "In5.Cu", "B.Cu"])
    label = {"F.Cu": "GND top", "B.Cu": "GND bottom"}
    for layer, name in ((ST.pcb_layer(n), label.get(n, "GND " + n.split(".")[0])) for n in order):
        zone(board, g, layer, full, name, priority=0)


# The converters' switch nodes, up to 2.7 A: a filled area on the front from the chip's pins to its coil (a reviewer's finding, 2026-12-24:
# the router had given B5_SW one 0.2 mm track).  Corners in the file's millimetres, as measured on the board; they hold for this placement.
SWITCH_AREAS = {
    "B5_SW": [(46.5, 50.6), (50.35, 50.6), (51.3, 52.1), (51.3, 54.35), (49.0, 54.35), (49.0, 54.2), (46.5, 54.2)],
    "B3_SW": [(86.6, 60.3), (88.17, 60.3), (88.17, 65.2), (87.73, 65.2), (87.73, 63.0), (87.05, 62.5), (86.6, 61.9)],
    "C_SW": [(85.4, 81.1), (86.9, 81.1), (86.9, 82.4), (86.4, 82.9), (86.4, 86.0), (85.4, 86.0)],
    "H5_SW": [(98.7, 62.0), (101.2, 62.0), (101.2, 64.3), (100.9, 64.6), (100.9, 66.7), (99.2, 66.7), (99.2, 64.6), (98.7, 64.0)],
}


def switch_areas(board, netinfo):
    full = {str(n).split("/")[-1]: v for n, v in netinfo.items()}
    for net, poly in SWITCH_AREAS.items():
        z = zone(board, full[net], ST.pcb_layer("F.Cu"), [(x - ORIGIN[0], y - ORIGIN[1]) for x, y in poly], "switch " + net, priority=50, clearance=0.15)
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
        z.SetLocked(True)


def refill_by_project():
    """Refill the pours in a process of its own with the project's rules loaded (the RF nets' CPWG gap is a project
    rule on their net class, which the empty board this build starts from does not have)."""
    import subprocess, kienv
    r = subprocess.run(kienv.python() + [os.path.abspath(__file__), "--inside", "--refill"], cwd=ROOT)
    if r.returncode:
        raise SystemExit("board: the refill failed")


EXITS_BAND = 5.0   # mm past the body: bga.EXIT 1 + routes.EXIT_STACK_X 2.4 at most + EXIT_STACK_RUN 0.6, and 1 to spare


def rule_areas(board, fps):
    """DroneChirp-ECP5: the rule areas gen/project.py's rules name: BGA_FANOUT over the FPGA's and the eMMC's bodies, where
    the escapes (gen/bga.py) run at 0.1 mm with 0.3/0.15 mm vias (ECP5-2ADC-2DAC's build_pcb.py: the body, 17 mm).
    (E7b, 2026-12-18) BGA_EXITS, the same box grown EXITS_BAND mm, holds the escapes' ends (gen/bga.EXIT, 1 mm past the
    body) and the 0.1 mm lines gen/routes.exit_stacks / exit_vias lay on from them (up to 4 mm past the body, 3.8 on
    rp18's first route): only the connection_width rule names it, so its clearance and widths stay the board's."""
    import bga
    for ref, (hx, hy) in ((bga.REF, (8.5, 8.5)), (bga.EMMC, bga.EMMC_BODY)):
        if ref not in fps:
            continue
        fp = fps[ref]
        cx, cy = B(fp.GetPosition())
        if abs(fp.GetOrientationDegrees()) % 180 > 1:
            hx, hy = hy, hx
        for name, g in (("BGA_FANOUT", 0.0), ("BGA_EXITS", EXITS_BAND)):
            z = pcbnew.ZONE(board)
            z.SetIsRuleArea(True)
            z.SetZoneName(name)
            ls = pcbnew.LSET()
            for layer in ST.pcb_layers(ST.CU):
                ls.AddLayer(layer)
            z.SetLayerSet(ls)
            for setter in ("SetDoNotAllowZoneFills", "SetDoNotAllowTracks", "SetDoNotAllowVias", "SetDoNotAllowPads",
                           "SetDoNotAllowFootprints"):
                if hasattr(z, setter):
                    getattr(z, setter)(False)
            ol = z.Outline()
            ol.NewOutline()
            for x, y in ((cx - hx - g, cy - hy - g), (cx + hx + g, cy - hy - g), (cx + hx + g, cy + hy + g),
                         (cx - hx - g, cy + hy + g)):
                v = P(x, y)
                ol.Append(v.x, v.y)
            board.Add(z)


def refill_only():
    same_sheet(PCB)
    board = pcbnew.LoadBoard(PCB)
    # round five (the pod, 2026-11-25), on the routed board before its last fill; neither moves any other net's copper,
    # so the route is the same with them or without: each clock pair's legs matched to 0.25 mm by meanders on the short
    # leg (gen/tune.py), and the silkscreen made DRC-clean (gen/silk.py: references placed clear, or hidden)
    import tune, silk
    print("clock pairs, as routed (gen/tune.py):")
    tune.report(board)
    # (ECP5 layout agent 12, 2026-12-01: Layout agent 11's lane match, HANDOFF_ROUTING 18.3) the lanes' data-minus-clock
    # delays brought within 5 ps by trombones on the early lane's data pair first; match() then trims single legs
    lm = tune.lane_match(board)
    if lm:
        print("   lane match: %.1f -> %.1f ps" % lm)
    tune.match(board)
    silk.tidy_silk(board)
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    import tidy
    if tidy.stitch_islands(board):                # ground islands holding a pad and no via (gen/tidy.py)
        pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    # and the dangling-end pass again on this fill: the router's fill had touched stubs that the project's rules' fill
    # (the CPWG gap) backs off from, so 0.1-0.2 mm stubs came out dangling (2026-11-24)
    j, r = tidy.tidy(board)
    if j or r:
        print("refill: tidy joined %d and removed %d on the final fill" % (j, r))
        pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    board.Save(PCB)
    print("refill: %d zones filled with the project's rules" % len(list(board.Zones())))
    try:                                          # (layout agent 6, 2026-11-26: the coordinator's rule (c))
        import antipads
        antipads.gnd_check(board, PCB)
    except Exception as ex:
        print("GND VIA UNJOINED: the check failed (%s)" % ex)
    print("clock pairs, matched:")
    tune.report(board)
    return 0


def sync_values():
    """The routed board's values and BOARD_FIELDS brought up to the netlist, nothing else touched: for a change of
    part values only (the filter refit, sim/refit_layout.py), which must not cost a re-route.  Refuses if any
    footprint, reference or net differs: that needs a build."""
    comps, nets = read_netlist(NETLIST)
    board = pcbnew.LoadBoard(PCB)
    have = {fp.GetReference(): fp for fp in board.GetFootprints()}
    want = {r: c for r, c in comps.items() if c["footprint"] and not c["footprint"].endswith(":")}
    if set(have) != set(want):
        raise SystemExit("sync: references differ (%s): rebuild the board" % " ".join(sorted(set(have) ^ set(want))[:10]))
    n = 0
    for ref, c in want.items():
        fp = have[ref]
        if str(fp.GetFPID().GetLibItemName()) != c["footprint"].split(":")[-1]:
            raise SystemExit("sync: %s's footprint is now %s: rebuild the board" % (ref, c["footprint"]))
        changed = fp.GetValue() != c["value"]
        fp.SetValue(c["value"])
        for k, v in c["fields"].items():
            if k in BOARD_FIELDS:
                f = fp.GetField(k) if hasattr(fp, "GetField") else fp.GetFieldByName(k)
                changed |= f is None or f.GetText() != v
                fp.SetField(k, v)
                f = fp.GetField(k) if hasattr(fp, "GetField") else fp.GetFieldByName(k)
                f.SetVisible(False)
                f.SetLayer(pcbnew.F_Fab)
        n += bool(changed)
    pin_net = {(ref, pin): name for name, nodes in nets.items() for ref, pin in nodes}
    for fp in board.GetFootprints():
        for p in fp.Pads():
            want_net = pin_net.get((fp.GetReference(), p.GetNumber()), "")
            if p.GetNumber() and want_net and p.GetNetname() != want_net:
                raise SystemExit("sync: %s.%s is now on %s: rebuild the board" % (fp.GetReference(), p.GetNumber(), want_net))
    board.Save(PCB)
    print("sync: %d footprints' values or fields brought up to the netlist; copper untouched" % n)
    return 0


def main():
    args = [a for a in sys.argv[1:] if a != "--inside"]
    t0 = time.time()
    if "--refill" in args:
        return refill_only()
    if "--sync-values" in args:
        return sync_values()
    pcbnew.KIID.SeedGenerator(4881)
    comps, nets = read_netlist(NETLIST)
    plan = json.load(open(PLAN))["place"]
    board = pcbnew.CreateEmptyBoard()
    setup(board)
    outline(board)
    marks(board)
    fps, netinfo, missing = place_parts(board, comps, nets, plan)
    probs = verify(fps)
    for p in probs:
        print("   PLACEMENT: " + p)
    if probs:
        board.Save(PCB)
        set_sheet_paper()
        raise SystemExit("board: the placement plan and pcbnew disagree; fix gen/placement.py's model")
    R = None
    if "--place" in args:
        seed("planes")
        planes(board, netinfo)
        switch_areas(board, netinfo)
    else:
        import routes as RS
        seed("copper")
        rework = None
        if "--rework" in args:                    # (ECP5 layout agent 12) gen/rework.py: SRC's route but for the nets named
            src = os.path.abspath(args[args.index("--rework") + 1])
            names = args[args.index("--rip") + 1].split(",") if "--rip" in args else []
            print("board: rework of %s, ripping %s" % (src, ",".join(names) or "nothing named"), flush=True)
            rework = (src, names)
        R = RS.build(board, fps, netinfo, P, B, planned_only="--planned" in args, rework=rework)
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    if R is not None:
        import tidy
        j, r = tidy.tidy(board) if "--planned" not in args else (0, 0)
        print("tidy: %d near misses joined, %d dead stubs and vias removed" % (j, r))
        if j or r:
            pcbnew.ZONE_FILLER(board).Fill(board.Zones())
        left = {n: R.unrouted(n) for n in R.by_net if not n.startswith("<") and R.unrouted(n)}
        json.dump(dict(tracks=R.n_tracks, vias=R.n_vias, unrouted=left, failed=[list(f) for f in R.failed],
                       seed=os.environ.get("COSTASLINK_ROUTE_SEED", "0")), open(REPORT, "w"), indent=1)
        for net, why in R.failed[:40]:
            print("   UNROUTED %s: %s" % (net, why))
        print("copper: %d tracks, %d vias; %d nets with unjoined pieces%s" % (R.n_tracks, R.n_vias, len(left),
              (": " + ", ".join(sorted(left))[:600]) if left else ""))
    rule_areas(board, fps)
    if R is not None:
        # (layout agent 5, 2026-11-26) the antipads round the fast vias that exit on an inner layer (gen/antipads.py)
        import antipads
        nv, na = antipads.add(board)
        print("antipads: %d fast vias exit on an inner layer, %d rule areas (%.2f mm, In4 %.2f, span %s), %d holes "
              "below the target, %d below the floor (%.2f, In4 %.2f)" % (
                  nv, na, antipads.ANTIPAD_R, antipads.ANTIPAD_R_IN4, antipads.SPAN, antipads.LAST.get("shrunk", -1),
                  antipads.LAST.get("below_floor", -1), antipads.ANTIPAD_R_MIN, antipads.ANTIPAD_R_MIN_IN4))
    board.Save(PCB)
    set_sheet_paper()
    set_stackup()
    import project
    project.write(PRJ_DIR)
    if R is not None:
        refill_by_project()
        project.write(PRJ_DIR)
    print("board: %d footprints placed%s -> %s (%.0f s)" % (len(fps), ("; NOT IN THE PLAN: " + " ".join(missing)) if missing else "",
                                                           PCB if OUT_DIR else os.path.relpath(PCB, ROOT), time.time() - t0))
    return 0


if __name__ == "__main__":
    sys.exit(main())
