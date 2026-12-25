#!/usr/bin/env python3
"""rules_check.py - the rules of CLAUDE_PCB.md that a script can measure on a netlist, a placement or a board.

Shared by DroneChirp-ECP5 and DroneChirp-TXR (the rules auditor, 2026-12-01; tools/parity_manifest.json).  It began as
the pod's rules audit of RC2.1 (its "For RC3" list): each of those findings is a rule here, so the next board is
measured, not read.  docs/CLAUDE_PCB_AUDIT.md says which row of the audit each rule answers.

    python3 tools/rules_check.py BOARD.kicad_pcb [--netlist N.net] [options]        a routed or planned board
    python3 tools/rules_check.py --placement PL.json --hw FROZEN_DIR [options]      a placement and its frozen netlist
    python3 tools/rules_check.py --netlist N.net [options]                          the netlist rules alone

    --only a,b,c    run these rules only (names below)        --skip a,b     leave these out
    --gate          exit 1 if a gated rule fails (GATED below; the others report)
    --json OUT      every rule's rows                         -v             every row, not the first 12
    --name NAME     the board's table in BOARDS (default: from the path)
    --list          the rules, what each needs and its limit

A board is read once with KiCad's Python (found by tools/kienv.py) into a small JSON, kept beside --json or in the
scratch directory given by --cache (default build/audit/cache); the rules themselves need only python3.  Positions
are board mm (tools/board_frame.origin).

Rules (needs: N netlist, P placed pads, C copper):
  decap         P  every IC supply pin has a capacitor on its net within DECAP_MM of the pin's pad (sec. 5, 14; 46)
  choke_bypass  N  every choke and ferrite has a capacitor to ground on its cold net; P: within CHOKE_CAP_MM (sec. 14)
  jack_dc       N  every coax jack's DC path: the IC pins it reaches with no series capacitor (sec. 14, 9)
  r_power       N  every resistor's worst-case dissipation against its package's rating (sec. 12, 29, 36)
  float_ctl     N  control inputs driven only by an MCU or FPGA pin, with no resistor: they float in reset (sec. 9, 15)
  bom           N  Basic / Preferred / Extended codes and thin stock, from tools/jlc_cache.json (sec. 3)
  jack_spacing  P  SMA jacks 14 mm apart along an edge (16 mm for two vertical jacks) (sec. 45)
  fiducials     P  three fiducials a populated side; local ones at each BGA and fine-pitch part (sec. 5)
  ep_vias       C  every exposed pad and tab has at least EP_MIN_VIAS vias of its net in it (sec. 10 gate 21)
  via_in_pad    C  no hole's edge inside an SMD pad's copper, exposed pads and tabs aside (sec. 29)
  fast_via_gnd  C  every via of a fast net has a ground via within FAST_GND_MM (sec. 13; 47)
  fast_se_via   C  every via of a fast single-ended net that changes reference plane has a ground via within FAST_SE_MM
  gnd_pad_via   C  every ground SMD pad has a ground via within GND_PAD_MM (sec. 5)
  via_size      C  power and ground vias by role: trunks at class size, two a layer change and enough for the rail's
                   current; other vias 0.45/0.25; ball fields 0.30/0.15, listed (sec. 15; SIMULATION_PLAN 5, 2026-12-01);
                   gated on a board whose BOARDS entry sets gate_via_size, reported on the others
  netclass      C  every class of the project binds nets; no routed net left in Default by mistake (sec. 11)
  launch_void   C  no track or via of another net inside a coax jack's launch void (sec. 14)
  edge          C  every pad's copper at least EDGE_MM from the outline and the slots (sec. 5, 7)
  layer_marks   C  a layer number on every copper layer, and the stack-up block (sec. 5)
  pair_planes   C  tools/pair_planes.py --gate: every pair has a plane on the layer next to it (sec. 13)
"""
import collections
import fnmatch
import gzip
import json
import math
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

DECAP_MM = 5.0          # an IC supply pin's nearest capacitor on its net (the pod's audit; 2.5 mm is reported as well)
DECAP_TIGHT_MM = 2.5    # CostasLink rev A's review figure for an RF chip's supply pin
CHOKE_CAP_MM = 5.0      # a choke's cold pad to the nearest capacitor on that net
EP_MIN_VIAS = 2         # fewer than this in an exposed pad or tab is reported (the data sheet's pattern is the real count)
EP_RATIO = 2.5          # an exposed pad or tab: a pad of at least this many times its footprint's median pad area
FAST_GND_MM = 1.0       # a fast via's nearest ground via, centre to centre
FAST_GND_ALT_MM = 1.5   # (reported beside it) the rules auditor's 2026-12-01 wording: a ground via within 1.5 mm, or the partner via
FAST_SE_MM = 1.5        # a fast single-ended via that changes reference plane: a ground via within this (the coordinator,
#                         2026-12-01, on the rules auditor's finding: "gated and written into SIMULATION_PLAN section 5")
GND_PAD_MM = 1.5        # a ground pad's edge to the nearest ground via's centre
VIA_PAD_NEAR = 0.05     # holes this close to a pad are printed (mask registration)
TRUNK_W = 0.5           # a power track at least this wide is a trunk; its layer change wants two vias (the coordinator's
#                         via roles, 2026-12-01: "any rail track of 0.5 mm or more changing layer"; 0.4 before)
REG_OUT_MM = 1.0        # a power via this near (to the pad's copper) a regulator's output pin of its net is a trunk via
SHUNT_OHM = 0.1         # a resistor of this or less between two power nets is a current-sense shunt: both carry the rail's current
TWIN_MM = 1.6           # the second via of a trunk's layer change is looked for within this
SMA_EDGE_MM = 14.0      # SMA to SMA along an edge
SMA_VERT_MM = 16.0      # two vertical SMAs
WRENCH_MM = 7.5         # the wrench head's reach from the nut's axis
EDGE_MM = 0.5           # pad copper to the outline or a slot (edge-mounted connectors are listed apart)
VOID_R = 2.0            # a launch void's radius where the footprint has no rule area of its own
THIN_STOCK = 5          # stock under this many times the need is thin
THIN_FLOOR = 100        # ... or under this many pieces

GATED = ("decap", "choke_bypass", "ep_vias", "via_in_pad", "fast_via_gnd", "fast_se_via", "via_size", "launch_void", "jack_spacing",
         "float_ctl", "netclass", "fiducials", "layer_marks", "edge", "spacing_3w", "acid_trap", "stitch", "in5_split", "drill_ar")
RATING_W = {"0201": 0.05, "0402": 0.0625, "0603": 0.1, "0805": 0.125, "1206": 0.25, "1210": 0.5, "2010": 0.75, "2512": 1.0}

# ---- what differs between the boards -------------------------------------------------------------------------------
_COMMON = dict(
    gnd=("GND",),
    fast_classes=("RF", "DIFF"),                     # fast_via_gnd's nets, by net class: gated
    slow_pair_classes=("HS", "USB", "MDI"),          # single-ended fast logic and the slow pairs: counted, not gated
    fast_se_classes=("HS",),                         # fast_se_via's nets (SDRAM, RGMII, SD; with fast_se_names): gated
    fast_se_names=(),                                # ... and nets by name (fnmatch on the full name, as KiCad's patterns)
    gnd_planes={},                                   # {copper layer count: the GND plane layers}: fast_se_via's reference map
    gate_via_size=False,                             # via_size gated (FAIL) or reported (info): on for a board that adopts the roles
    gate_jlc_layout=False,                           # spacing_3w, acid_trap, stitch, in5_split, drill_ar gated, or reported (info)
    split_planes={},                                 # in5_split: {signal layer: the split plane beside it}
    thickness=1.6,                                   # drill_ar: the finished board, mm
    min_hole=0.0,                                    # drill_ar: gated smallest hole (the order's price step; 0: not gated)
    power_budget=None,                               # via_size: the supply-plan table (sim/power_budget.py's JSON, from ROOT)
    amps_by_pattern=(),                              # via_size: (pattern, amps) for nets the table does not name
    power_classes=("Power", "Power_5V", "Power_VIN", "Power_Heat", "Heater", "Core", "GND"),
    jack_fp=r"SMA|MMCX|U\.?FL|IPEX|COAX",
    sma_fp=r"SMA",
    vin_max=26.0, vin_nets=("VIN", "VIN_F", "VIN_CD"),
    rating_mpn={"CRCW12061R00FKEAHP": 0.75},         # heater sense: a 0.75 W 1206 (gen/parts.py)
    boards_built=2,
    # the STM32G071's pins that its ROM bootloader drives or listens on (AN2606, STM32G07x/08x: USART1 PA9 TX / PA10 RX,
    # USART2 PA2 TX / PA3 RX, USART3 PB10 TX / PB11 RX and PC10 / PC11, I2C1 PB6 / PB7, I2C2 PB10 / PB11); a blank chip
    # runs that bootloader.  Checked against the data sheet by the reader, not here: this is the list to look at.
    boot_pins={"STM32G071": {"PA9": "USART1_TX, driven high by the ROM bootloader", "PA10": "USART1_RX", "PA2": "USART2_TX, driven",
                             "PA3": "USART2_RX", "PB10": "USART3_TX / I2C2_SCL", "PB11": "USART3_RX / I2C2_SDA", "PB6": "I2C1_SCL",
                             "PB7": "I2C1_SDA", "PA14": "BOOT0 / SWCLK"}},
)
BOARDS = {
    "DroneChirp-ECP5": dict(_COMMON, netlist="hardware/checks/netlist.net", controllers=("U407", "U1001"), bga=("U1001", "U1505"), pofv=True,
                            # fast_se_via: the ground planes by the board's copper layer count (gen/stack.py: JLC08161H-7628,
                            # In1 / In3 / In6 GND, In4 the split supply plane; the 6-layer stack's In1 / In4)
                            gnd_planes={8: ("In1.Cu", "In3.Cu", "In6.Cu"), 6: ("In1.Cu", "In4.Cu")},
                            # and the eMMC's lines, which no net class pattern binds yet (they sit in Default; 52 MHz)
                            fast_se_names=("*/EMMC_CLK*", "*/EMMC_CMD*", "*/EMMC_D[0-7]", "*/EMMC_D[0-7]_J", "*/EMMC_DS"),
                            # via_size's currents: sim/power_budget.py's table; the drone input and USB as gen/routes.power_amps
                            # has them (3.5 A, 3 A); a heater string 0.6 A (the 1.2 ohm option)
                            power_budget="build/power_budget.json", gate_via_size=True, gate_jlc_layout=True,
                            # in5_split: In5 lies between In4 (the zone's split supply plane) and In6 (GND); drill_ar: the
                            # stack's 1.6028 mm, and every hole 0.2 mm or more (a 0.15 mm hole adds $37.76 and the forced
                            # 4-wire test $17.79 to an order: mfg/price_check_8layer/README.md)
                            split_planes={"In5.Cu": "In4.Cu"}, thickness=1.6028, min_hole=0.2,
                            amps_by_pattern=(("+VIN*", 3.5), ("*/VIN_F", 3.5), ("*/VIN_CD", 3.5), ("*/VIN_DVDT", 3.5), ("*/VIN_RAW", 3.5),
                                             ("*/VBUS", 3.0), ("*/VBUS_S", 3.0), ("*/HEAT?_S?", 0.6), ("*/HEAT?_I", 0.6))),
    # (Pod layout agent 11, 2026-12-01) RC3's gate: JLC06161H-7628 (In1 and In4 ground, In2 the split supply layer beside
    # In3, the inner signal layer), 1.6 mm, holes 0.25 mm and up (gen/routes: 0.45/0.25 vias; trunks 0.60/0.30)
    "DroneChirp-TXR": dict(_COMMON, netlist="hardware/checks/netlist.net", controllers=("U407",), bga=(), gate_jlc_layout=True,
                           gnd_planes={6: ("In1.Cu", "In4.Cu")}, split_planes={"In3.Cu": "In2.Cu"}, thickness=1.6,
                           min_hole=0.2),
}


# ====================================================================================================================
# stage 1: KiCad's Python reads a board (or places a netlist's footprints) into JSON
# ====================================================================================================================
def _fp_dump(pcbnew, fp, ox, oy, netof=None):
    mm = pcbnew.ToMM
    p = fp.GetPosition()
    d = {"ref": fp.GetReference(), "value": fp.GetValue(), "fp": str(fp.GetFPID().GetLibItemName()),
         "at": [round(mm(p.x) - ox, 4), round(mm(p.y) - oy, 4)], "rot": round(fp.GetOrientationDegrees(), 2),
         "side": "B" if fp.IsFlipped() else "F", "dnp": bool(fp.IsDNP()) if hasattr(fp, "IsDNP") else False, "pads": []}
    try:
        bb = fp.GetCourtyard(pcbnew.B_CrtYd if fp.IsFlipped() else pcbnew.F_CrtYd).BBox()
        d["cy"] = [round(mm(bb.GetLeft()) - ox, 3), round(mm(bb.GetTop()) - oy, 3), round(mm(bb.GetRight()) - ox, 3), round(mm(bb.GetBottom()) - oy, 3)]
    except Exception:
        pass
    for pad in fp.Pads():
        c = pad.GetPosition(); bb = pad.GetBoundingBox(); ls = pad.GetLayerSet()
        net = pad.GetNetname() if netof is None else netof.get((d["ref"], pad.GetNumber()), "")
        layers = [n for n, l in (("F", pcbnew.F_Cu), ("B", pcbnew.B_Cu)) if ls.Contains(l)]
        lay = pcbnew.F_Cu if "F" in layers or not layers else pcbnew.B_Cu
        try:
            sz = pad.GetSize(lay); sh = pad.GetShape(lay)
        except TypeError:
            sz = pad.GetSize(); sh = pad.GetShape()
        d["pads"].append({"n": pad.GetNumber(), "net": net, "xy": [round(mm(c.x) - ox, 4), round(mm(c.y) - oy, 4)],
                          "bb": [round(mm(bb.GetLeft()) - ox, 3), round(mm(bb.GetTop()) - oy, 3), round(mm(bb.GetRight()) - ox, 3), round(mm(bb.GetBottom()) - oy, 3)],
                          "size": [round(mm(sz.x), 3), round(mm(sz.y), 3)], "L": "".join(layers), "round": sh == pcbnew.PAD_SHAPE_CIRCLE,
                          "drill": round(mm(pad.GetDrillSize().x), 3), "smd": pad.GetAttribute() == pcbnew.PAD_ATTRIB_SMD,
                          "np": pad.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH})
    return d


def _zone_dump(pcbnew, b, z, ox, oy, ref=""):
    mm = pcbnew.ToMM
    bb = z.GetBoundingBox()
    rule = bool(z.GetIsRuleArea())
    d = {"net": "" if rule else z.GetNetname(), "layers": [b.GetLayerName(l) for l in z.GetLayerSet().Seq()], "rule": rule, "fp": ref,
         "name": z.GetZoneName(),
         "no": [bool(z.GetDoNotAllowTracks()), bool(z.GetDoNotAllowVias()), bool(z.GetDoNotAllowZoneFills())] if rule else [],
         "bb": [round(mm(bb.GetLeft()) - ox, 3), round(mm(bb.GetTop()) - oy, 3), round(mm(bb.GetRight()) - ox, 3), round(mm(bb.GetBottom()) - oy, 3)]}
    if not rule and any(l.startswith("In") and l.endswith(".Cu") for l in d["layers"]):   # (in5_split) inner zones' outlines
        ol = z.Outline()
        d["prio"] = z.GetAssignedPriority()
        d["pts"] = [[[round(mm(o.CPoint(i).x) - ox, 3), round(mm(o.CPoint(i).y) - oy, 3)] for i in range(o.PointCount())]
                    for o in (ol.Outline(k) for k in range(ol.OutlineCount()))]
    return d


def dump_board(src, dst):
    sys.path[:0] = [HERE, os.path.join(ROOT, "gen")]
    import pcbnew
    import board_frame as BF
    import board_info as BI
    mm = pcbnew.ToMM
    ox, oy = BF.origin(src, BI)
    b = pcbnew.LoadBoard(src)
    cu = [l for l in b.GetEnabledLayers().CuStack()]
    lname = {l: b.GetLayerName(l) for l in cu}
    out = {"kind": "board", "src": os.path.abspath(src), "origin": [ox, oy], "layers": [lname[l] for l in cu], "fps": [], "vias": [],
           "tracks": [], "zones": [], "texts": [], "edges": [], "circles": []}
    try:                                          # (layer_marks reports it) the file's own (setup (stackup ...))
        out["stackup_in_setup"] = bool(b.GetDesignSettings().m_HasStackup)
    except Exception:
        pass

    def shape(d, ref=""):
        cls = d.GetClass(); ln = b.GetLayerName(d.GetLayer())
        if cls in ("PCB_TEXT", "PCB_TEXTBOX", "PCB_FIELD"):
            q = d.GetPosition(); out["texts"].append([ln, d.GetText(), round(mm(q.x) - ox, 2), round(mm(q.y) - oy, 2), ref])
        elif cls == "PCB_TABLE":
            q = d.GetPosition()
            out["texts"].append([ln, "TABLE: " + " | ".join(c.GetText() for c in d.GetCells())[:600], round(mm(q.x) - ox, 2), round(mm(q.y) - oy, 2), ref])
        elif cls == "PCB_SHAPE":
            sh = d.GetShape()
            if sh == pcbnew.SHAPE_T_CIRCLE and ln != "Edge.Cuts":
                c = d.GetCenter()
                if ln.endswith((".Cu", ".Mask")):
                    out["circles"].append([ln, round(mm(c.x) - ox, 3), round(mm(c.y) - oy, 3), round(mm(d.GetRadius()), 3), bool(d.IsFilled()) if hasattr(d, "IsFilled") else True, ref])
            elif ln == "Edge.Cuts":
                s, e = d.GetStart(), d.GetEnd()
                rec = {"t": int(sh), "a": [round(mm(s.x) - ox, 3), round(mm(s.y) - oy, 3)], "b": [round(mm(e.x) - ox, 3), round(mm(e.y) - oy, 3)]}
                if sh == pcbnew.SHAPE_T_ARC:
                    c = d.GetCenter(); m = d.GetArcMid()
                    rec["c"] = [round(mm(c.x) - ox, 3), round(mm(c.y) - oy, 3)]; rec["m"] = [round(mm(m.x) - ox, 3), round(mm(m.y) - oy, 3)]
                    rec["kind"] = "arc"
                elif sh == pcbnew.SHAPE_T_CIRCLE:
                    c = d.GetCenter(); rec["c"] = [round(mm(c.x) - ox, 3), round(mm(c.y) - oy, 3)]; rec["r"] = round(mm(d.GetRadius()), 3); rec["kind"] = "circle"
                elif sh == pcbnew.SHAPE_T_POLY:
                    o = d.GetPolyShape().Outline(0)
                    rec["pts"] = [[round(mm(o.CPoint(i).x) - ox, 3), round(mm(o.CPoint(i).y) - oy, 3)] for i in range(o.PointCount())]; rec["kind"] = "poly"
                elif sh == pcbnew.SHAPE_T_RECT:
                    rec["kind"] = "rect"
                else:
                    rec["kind"] = "line"
                out["edges"].append(rec)

    for fp in b.GetFootprints():
        out["fps"].append(_fp_dump(pcbnew, fp, ox, oy))
        for it in fp.GraphicalItems():
            shape(it, fp.GetReference())
        for z in fp.Zones():
            out["zones"].append(_zone_dump(pcbnew, b, z, ox, oy, fp.GetReference()))
    for t in b.GetTracks():
        cls = t.GetClass()
        if cls == "PCB_VIA":
            p = t.GetPosition()
            try:
                w = t.GetWidth(pcbnew.F_Cu)
            except TypeError:
                w = t.GetWidth()
            out["vias"].append([round(mm(p.x) - ox, 4), round(mm(p.y) - oy, 4), t.GetNetname(), round(mm(w), 3), round(mm(t.GetDrillValue()), 3),
                                lname.get(t.TopLayer(), "?"), lname.get(t.BottomLayer(), "?")])
        elif cls in ("PCB_TRACK", "PCB_ARC"):
            s, e = t.GetStart(), t.GetEnd()
            out["tracks"].append([round(mm(s.x) - ox, 4), round(mm(s.y) - oy, 4), round(mm(e.x) - ox, 4), round(mm(e.y) - oy, 4), round(mm(t.GetWidth()), 3),
                                  lname.get(t.GetLayer(), "?"), t.GetNetname()])
    for z in b.Zones():
        out["zones"].append(_zone_dump(pcbnew, b, z, ox, oy))
    for d in b.GetDrawings():
        shape(d)
    json.dump(out, gzip.open(dst, "wt"), separators=(",", ":"))
    print("%s: %d footprints, %d vias, %d tracks, %d zones, %d texts, %d circles, %d edge shapes" % (
        os.path.basename(dst), len(out["fps"]), len(out["vias"]), len(out["tracks"]), len(out["zones"]), len(out["texts"]), len(out["circles"]), len(out["edges"])))


def dump_placement(pl, hw, dst):
    sys.path[:0] = [HERE, os.path.join(ROOT, "gen")]
    import pcbnew
    import board_info as BI
    comps, nets, pins = read_netlist(os.path.join(hw, "netlist.net"))
    netof = {k: v[0] for k, v in pins.items()}
    lib = os.path.join(hw, "lib", BI.LIB + ".pretty")
    plan = json.load(open(pl))
    plan = plan.get("place", plan)
    b = pcbnew.BOARD()
    out = {"kind": "placement", "src": os.path.abspath(pl), "hw": os.path.abspath(hw), "origin": [0, 0], "layers": [], "fps": [], "vias": [], "tracks": [],
           "zones": [], "texts": [], "edges": [], "circles": [], "unplaced": []}
    for ref, c in sorted(comps.items()):
        if not c["footprint"] or c["footprint"].endswith(":"):
            continue
        fp = pcbnew.FootprintLoad(lib, c["footprint"].split(":", 1)[1])
        if fp is None:
            out["unplaced"].append(ref); continue
        fp.SetReference(ref); fp.SetValue(c["value"]); b.Add(fp)
        if ref not in plan:
            out["unplaced"].append(ref); continue
        x, y, rot, side = plan[ref][:4]
        fp.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y)))
        if side == "B":
            fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
        fp.SetOrientationDegrees(rot)
        d = _fp_dump(pcbnew, fp, 0, 0, netof); d["dnp"] = bool(c["dnp"]); out["fps"].append(d)
    json.dump(out, gzip.open(dst, "wt"), separators=(",", ":"))
    print("%s: %d footprints placed, %d of the netlist's without a place" % (os.path.basename(dst), len(out["fps"]), len(out["unplaced"])))


# ====================================================================================================================
# the netlist (KiCad's, versions D and E)
# ====================================================================================================================
DNP_VALUE = re.compile(r"\b(DNP|DNF|DNI|DNM|NOPOP|NO[ _-]?POP|NO[ _-]?FIT|NOT[ _-]?FITTED|DO[ _-]NOT[ _-](FIT|POPULATE|PLACE))\b", re.I)


def _sexp(text):
    tok = re.compile(r'\(|\)|"(?:[^"\\]|\\.)*"|[^\s()"]+')
    stack, cur = [], []
    for m in tok.finditer(text):
        t = m.group(0)
        if t == "(":
            stack.append(cur); cur = []
        elif t == ")":
            done = cur; cur = stack.pop(); cur.append(done)
        else:
            cur.append(t[1:-1].replace('\\"', '"').replace("\\\\", "\\") if t.startswith('"') else t)
    return cur[0]


def _f(node, key):
    for x in node[1:]:
        if isinstance(x, list) and x and x[0] == key:
            return x[1] if len(x) > 1 else ""
    return None


def read_netlist(path):
    """comps {ref: value, footprint, dnp, fields}, nets [(name, [(ref, pin, function, type)])], pins {(ref, pin): (net, function, type)}"""
    tree = _sexp(open(path, encoding="utf-8", errors="replace").read())
    comps, nets = {}, []
    for sec in tree[1:]:
        if isinstance(sec, list) and sec[0] == "components":
            for c in sec[1:]:
                if isinstance(c, list) and c[0] == "comp":
                    value = _f(c, "value") or ""
                    props = {(_f(p, "name") or "").lower() for p in c[1:] if isinstance(p, list) and p[0] == "property"}
                    fields = {}
                    for fl in c[1:]:
                        if isinstance(fl, list) and fl[0] == "fields":
                            for f in fl[1:]:
                                if isinstance(f, list) and f[0] == "field" and len(f) > 2:
                                    fields[_f(f, "name")] = f[2] if not isinstance(f[2], list) else ""
                    comps[_f(c, "ref")] = {"value": value, "footprint": _f(c, "footprint") or "", "dnp": "dnp" in props or bool(DNP_VALUE.search(value)),
                                           "fields": fields}
        if isinstance(sec, list) and sec[0] == "nets":
            for n in sec[1:]:
                if isinstance(n, list) and n[0] == "net":
                    nodes = [(_f(x, "ref"), _f(x, "pin"), _f(x, "pinfunction") or "", _f(x, "pintype") or "") for x in n[1:] if isinstance(x, list) and x[0] == "node"]
                    nets.append((_f(n, "name"), nodes))
    pins = {(ref, pin): (name, func, typ) for name, nodes in nets for ref, pin, func, typ in nodes}
    return comps, nets, pins


def ohms(value):
    v = (value or "").strip().replace("Ω", "R").replace("ohm", "R")
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*([kKmM]?)\s*R?(?:\s.*)?", v)
    if m:
        return float(m.group(1)) * {"": 1, "k": 1e3, "K": 1e3, "m": 1e-3, "M": 1e6}[m.group(2)]
    m = re.fullmatch(r"(\d+)([RkKM])(\d+)(?:\s.*)?", v)
    if m:
        return float(m.group(1) + "." + m.group(3)) * {"R": 1, "k": 1e3, "K": 1e3, "M": 1e6}[m.group(2)]
    return None


class Net:
    """The netlist as the rules want it: fitted parts only (DNP parts are listed by the rules that care)."""

    def __init__(self, path, cfg):
        self.path, self.cfg = path, cfg
        self.comps, nets, self.pins = read_netlist(path)
        self.nets = dict(nets)
        self.by = collections.defaultdict(dict)
        for (ref, pin), v in self.pins.items():
            self.by[ref][pin] = v
        self.gnd = set(cfg["gnd"])

    def fitted(self, ref):
        return ref in self.comps and not self.comps[ref]["dnp"]

    def kind(self, ref):
        return re.match(r"[A-Za-z]+", ref).group(0) if re.match(r"[A-Za-z]+", ref) else "?"

    def is_ic(self, ref):
        return bool(re.match(r"(U|IC|X)\d", ref))

    def two(self, ref):
        p = self.by.get(ref, {})
        return [p[k][0] for k in sorted(p)] if len(p) == 2 else None

    def other(self, ref, net):
        t = self.two(ref)
        if not t:
            return None
        return t[1] if t[0] == net else t[0] if t[1] == net else None

    def caps_to_gnd(self, net):
        out = []
        for ref, pin, f, t in self.nets.get(net, ()):
            if ref.startswith("C") and self.fitted(ref):
                o = self.other(ref, net)
                if o in self.gnd:
                    out.append(ref)
        return out

    def is_rail(self, net):
        n = net.split("/")[-1]
        return n.startswith("+") or n in self.cfg["vin_nets"] or n in ("VBUS", "VBUS_S")

    def supply_pin(self, ref, pin):
        net, func, typ = self.pins[(ref, pin)]
        if net in self.gnd or net.startswith("unconnected"):
            return False
        if typ in ("power_in", "power_out"):
            return True
        if any(t for n, f, t in self.by[ref].values()):
            return False                                # the symbol has pin types and this pin is not a supply by them
        return (self.is_rail(net) and bool(re.match(
            r"^(~?\{?)?(V(CC|DD|EE|SS|IO|CORE|PHY|PLL|REG|REF|IN|BAT|BUS|USB|AUX|A|D|S|\+|-|POS)\w*|AVDD\w*|DVDD\w*|PVDD\w*|IOVDD\w*|VDDIO\w*|V\+|VP|VS\+?)(_\w+)?$",
            func or "", re.I)))

    def volts(self, net):
        """A net's highest voltage if its name says so (+3V3, +5V_HEAT, +1V2_VCCA, VBUS), else None."""
        n = net.split("/")[-1]
        if net in self.gnd:
            return 0.0
        m = re.match(r"\+?(\d+)V(\d*)", n)
        if m:
            return float(m.group(1) + "." + (m.group(2) or "0"))
        if n.startswith("+VIN") or n in self.cfg["vin_nets"]:
            return self.cfg["vin_max"]
        if n.startswith("VBUS"):
            return 5.25
        return None

    def drive_volts(self, net):
        """The highest supply of any IC with a pin on this net: what a signal net can be driven to."""
        best = None
        for ref, pin, f, t in self.nets.get(net, ()):
            if self.is_ic(ref) or ref.startswith("Q"):
                for p, (n, ff, tt) in self.by[ref].items():
                    v = self.volts(n)
                    if v is not None and (tt == "power_in" or self.is_rail(n)) and (best is None or v > best):
                        best = v
        return best


# ====================================================================================================================
# geometry
# ====================================================================================================================
class Geo:
    def __init__(self, d, net=None):
        self.d = d
        self.kind = d["kind"]
        self.fps = {f["ref"]: f for f in d["fps"]}
        self.vias = d["vias"]
        self.tracks = d["tracks"]
        self.pads = []
        for f in d["fps"]:
            for p in f["pads"]:
                p["ref"] = f["ref"]; p["side"] = f["side"]
                self.pads.append(p)
        self._vg = None
        self.layers = d.get("layers") or []

    def via_grid(self):
        if self._vg is None:
            g = collections.defaultdict(list)
            for i, v in enumerate(self.vias):
                g[(int(v[0] // 2), int(v[1] // 2))].append(i)
            self._vg = g
        return self._vg

    def vias_near(self, x, y, r):
        g = self.via_grid(); out = []
        n = int(r // 2) + 1
        cx, cy = int(x // 2), int(y // 2)
        for i in range(cx - n, cx + n + 1):
            for j in range(cy - n, cy + n + 1):
                for k in g.get((i, j), ()):
                    v = self.vias[k]
                    if (v[0] - x) ** 2 + (v[1] - y) ** 2 <= r * r:
                        out.append(v)
        return out


def d_box(bb, x, y):
    dx = max(bb[0] - x, 0, x - bb[2]); dy = max(bb[1] - y, 0, y - bb[3])
    return math.hypot(dx, dy)


def pad_gap(p, x, y):
    """Distance from a point to a pad's copper (0 inside): a round pad by its radius, any other by its box."""
    if p.get("round"):
        return max(0.0, math.hypot(p["xy"][0] - x, p["xy"][1] - y) - p["size"][0] / 2)
    return d_box(p["bb"], x, y)


def seg_box(x0, y0, x1, y1, bb, grow=0.0):
    """Does a segment touch a box (grown by `grow`)?"""
    a, b, c, d = bb[0] - grow, bb[1] - grow, bb[2] + grow, bb[3] + grow
    t0, t1 = 0.0, 1.0
    for p, q in ((x0 - x1, x0 - a), (x1 - x0, c - x0), (y0 - y1, y0 - b), (y1 - y0, d - y0)):
        if abs(p) < 1e-12:
            if q < 0:
                return False
        else:
            t = q / p
            if p < 0:
                t0 = max(t0, t)
            else:
                t1 = min(t1, t)
    return t0 <= t1


def seg_pt(x0, y0, x1, y1, px, py):
    dx, dy = x1 - x0, y1 - y0
    L = dx * dx + dy * dy
    t = 0 if L == 0 else max(0, min(1, ((px - x0) * dx + (py - y0) * dy) / L))
    return math.hypot(px - x0 - t * dx, py - y0 - t * dy)


def lands(fp):
    """A footprint's lands: its numbered SMD pads, with the pads of one number that touch joined into one land (a pin
    drawn as two overlapping shapes, as TI's DSC0010J draws each of its ten pins, a 0.28 mm square tip on a 0.85 mm
    oval; an exposed pad laid as panes).  Pads of one number that do not touch stay apart (a connector's two shield
    tabs).  [{"n", "pads", "bb", "area", "xy"}]: area the pieces' summed area, at most their box's."""
    out = []
    by = collections.defaultdict(list)
    for p in fp["pads"]:
        if p["n"] and p["smd"]:
            by[p["n"]].append(p)
    for num, pp in by.items():
        groups = [[p] for p in pp]
        joined = True
        while joined and len(groups) > 1:
            joined = False
            for i in range(len(groups)):
                for j in range(i + 1, len(groups)):
                    if any(a["bb"][0] <= b["bb"][2] + 0.01 and b["bb"][0] <= a["bb"][2] + 0.01 and
                           a["bb"][1] <= b["bb"][3] + 0.01 and b["bb"][1] <= a["bb"][3] + 0.01 for a in groups[i] for b in groups[j]):
                        groups[i] += groups.pop(j); joined = True
                        break
                if joined:
                    break
        for g in groups:
            bb = [min(p["bb"][0] for p in g), min(p["bb"][1] for p in g), max(p["bb"][2] for p in g), max(p["bb"][3] for p in g)]
            area = min(sum(p["size"][0] * p["size"][1] for p in g), (bb[2] - bb[0]) * (bb[3] - bb[1])) if len(g) > 1 else g[0]["size"][0] * g[0]["size"][1]
            out.append({"n": num, "pads": g, "bb": bb, "area": area, "xy": ((bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2) if len(g) > 1 else tuple(g[0]["xy"])})
    return out


def exposed(fp):
    """A footprint's exposed pads and tabs: the pads of its lands (lands()) of at least EP_RATIO times the median land's
    area and 0.5 mm2.  (2026-12-01, ECP5 layout agent 12's gates helper: by lands, not single pads: a pane of a split
    exposed pad counts with its pad, and a pin drawn in two pieces is one land, not two smaller ones that pull the
    median down.)"""
    ll = lands(fp)
    if len(ll) < 3:
        return []
    areas = sorted(l["area"] for l in ll)
    med = areas[len(areas) // 2] if len(areas) % 2 else 0.5 * (areas[len(areas) // 2 - 1] + areas[len(areas) // 2])
    return [p for l in ll if l["area"] >= EP_RATIO * med and l["area"] >= 0.5 for p in l["pads"]]


# ====================================================================================================================
# the rules: each returns {"status", "summary", "rows"}; a row is a dict with at least "what"
# ====================================================================================================================
def res(fails, summary, rows, total=None, info=False):
    return {"status": "info" if info else ("PASS" if not fails else "FAIL"), "fails": fails, "total": total, "summary": summary, "rows": rows}


def r_decap(N, G, cfg):
    caps = collections.defaultdict(list)
    for p in G.pads:
        if p["ref"].startswith("C") and N.fitted(p["ref"]) and p["net"]:
            caps[p["net"]].append(p)
    rows, n, far, tight, nocap = [], 0, 0, 0, 0
    pins = collections.defaultdict(list)
    for p in G.pads:
        ref = p["ref"]
        if N.is_ic(ref) and (ref, p["n"]) in N.pins and N.fitted(ref) and N.supply_pin(ref, p["n"]):
            pins[(ref, p["n"])].append(p)
    for (ref, pin), pp in sorted(pins.items()):
        p = pp[0]
        if not caps.get(p["net"]) and any(r.startswith(("L", "FB")) for r, q, f, t in N.nets[p["net"]]):
            continue                                    # a regulator's switch or pre-filter node: its capacitors follow the inductor
        n += 1
        best, who = None, None
        for p_ in pp:
            for c in caps.get(p["net"], ()):
                d = pad_gap(p_, c["xy"][0], c["xy"][1])
                if best is None or d < best:
                    best, who = d, c["ref"]
        if best is None:
            nocap += 1
        if best is None or best > DECAP_TIGHT_MM:
            tight += 1
        if best is None or best > DECAP_MM:
            far += 1
            rows.append({"what": "%s.%s" % (ref, p["n"]), "part": N.comps[ref]["value"], "net": p["net"], "mm": None if best is None else round(best, 2),
                         "nearest": who or "no capacitor on the net", "at": p["xy"], "side": p["side"]})
    rows.sort(key=lambda r: -(r["mm"] or 1e9))
    return res(far, "%d of %d IC supply pins have no capacitor on their net within %.1f mm (%d with none on the net at all; %d beyond %.1f mm)"
               % (far, n, DECAP_MM, nocap, tight, DECAP_TIGHT_MM), rows, n)


def r_choke_bypass(N, G, cfg):
    rows, fails, n = [], 0, 0
    padof = collections.defaultdict(dict)
    if G:
        for p in G.pads:
            padof[p["ref"]][p["n"]] = p
    for ref in sorted(N.comps):
        if not (ref.startswith(("L", "FB")) and not ref.startswith("LED")) or not N.fitted(ref):
            continue
        t = N.two(ref)
        if not t or t[0] == t[1]:
            continue
        a, b = t
        if a in N.gnd or b in N.gnd:
            continue                                   # a shunt element of a filter
        n += 1
        ca, cb = N.caps_to_gnd(a), N.caps_to_gnd(b)
        supply = lambda net: any(N.is_ic(r) and N.pins[(r, p)][2] == "power_in" for r, p, f, ty in N.nets[net])
        why = None
        if not ca and not cb:
            if ref.startswith("FB") or N.is_rail(a) or N.is_rail(b) or supply(a) or supply(b):
                why = "no capacitor to ground on either side"
        else:
            for net, c in ((a, ca), (b, cb)):
                if not c and supply(net):
                    why = "feeds supply pins on %s with no capacitor after it" % net
        row = {"what": ref, "value": N.comps[ref]["value"], "nets": [a, b], "caps": [len(ca), len(cb)]}
        if G and ref in padof and (ca or cb):
            ds = []
            for pin, (net, f, ty) in sorted(N.by[ref].items()):
                cc = N.caps_to_gnd(net)
                if not cc or pin not in padof[ref]:
                    continue
                me = padof[ref][pin]["xy"]
                dd = [math.hypot(q["xy"][0] - me[0], q["xy"][1] - me[1]) for c in cc if c in padof for q in padof[c].values() if q["net"] == net]
                if dd:
                    ds.append((min(dd), net))
            # the cold side is the bypassed one; with both bypassed (a pi filter) the nearer capacitor is asked of each
            if ds:
                worst = min(ds) if len(ds) == 1 else max(ds)
                row["cap_mm"] = round(worst[0], 2)
                hot = [net for net, c in ((a, ca), (b, cb)) if not c]
                if len(hot) == 1 and not N.is_rail(hot[0]) and not supply(hot[0]) and ds[0][0] > CHOKE_CAP_MM and not why:
                    why = "the nearest capacitor on its cold net (%s) is %.1f mm from its pad" % (ds[0][1], ds[0][0])
        if why:
            fails += 1; row["why"] = why; rows.append(row)
    return res(fails, "%d of %d chokes and ferrites (not shunt elements) lack a bypass on their cold net%s" % (
        fails, n, " or have it more than %.0f mm away" % CHOKE_CAP_MM if G else ""), rows, n)


def _jacks(N, cfg):
    out = []
    for ref, c in sorted(N.comps.items()):
        if ref.startswith("J") and re.search(cfg["jack_fp"], c["footprint"], re.I):
            sig = [(p, v) for p, v in N.by[ref].items() if v[0] not in N.gnd and not v[0].startswith("unconnected")]
            for p, v in sig:
                out.append((ref, p, v[0]))
    return out


def r_jack_dc(N, G, cfg):
    rows, fails = [], 0
    for ref, pin, net0 in _jacks(N, cfg):
        seen, todo, ends, shunt = {net0: 0.0}, [net0], [], []
        while todo:
            net = todo.pop()
            for r, p, f, ty in N.nets.get(net, ()):
                if (r, p) == (ref, pin) or not N.fitted(r):
                    continue
                if r.startswith(("R", "L", "FB")) and N.two(r):
                    o = N.other(r, net)
                    w = (ohms(N.comps[r]["value"]) or 0.0) if r.startswith("R") else 0.0
                    if o in N.gnd:
                        shunt.append("%s %s to GND" % (r, N.comps[r]["value"]))
                    elif N.is_rail(o):
                        shunt.append("%s %s to %s" % (r, N.comps[r]["value"], o))
                    elif o is not None and o not in seen:
                        seen[o] = seen[net] + w; todo.append(o)
                elif N.is_ic(r) or r.startswith(("Q", "D", "T")):
                    ends.append("%s.%s(%s) %s after %g ohm" % (r, p, re.sub(r"_\w+$", "", f) or ty, N.comps[r]["value"], seen[net]))
        ics = [e for e in ends if re.match(r"(U|IC|X|Q)\d", e)]
        dnp = "" if N.fitted(ref) else " [jack DNP]"
        row = {"what": "%s.%s %s%s" % (ref, pin, N.comps[ref]["value"], dnp), "net": net0, "dc_to": ends, "dc_shunts": shunt}
        if ics:
            fails += 1
        rows.append(row)
    rows.sort(key=lambda r: -len([e for e in r["dc_to"] if re.match(r"(U|IC|X|Q)\d", e)]))
    return res(fails, "%d of %d coax jack pins have a DC path (through R, L, FB, no capacitor) to an IC or transistor pin: read each" % (fails, len(rows)),
               rows, len(rows), info=True)


def r_r_power(N, G, cfg):
    """Three cases the netlist can bound.  across: both ends named rails (exact).  short: one end on a connector pin and
    the other driven (a rail or an IC's output): the connector shorted to ground.  load: one end a rail or ground, the
    other an IC output: an upper bound (the output at its supply).  A series element of 2.5 ohm or less in a supply's path
    heats by I^2 R: it is listed with the current that reaches its rating, for the power budget to answer."""
    rows, n = [], 0
    conn = lambda net: [] if net in N.gnd or N.is_rail(net) else [r for r, p, f, t in N.nets.get(net, ()) if r.startswith("J") and N.fitted(r)
                                                                   and re.search(cfg["jack_fp"], N.comps[r]["footprint"], re.I)]
    drives = lambda net: any((N.is_ic(r) or r.startswith("Q")) and t in ("output", "bidirectional", "tri_state", "power_out", "open_emitter") for r, p, f, t in N.nets.get(net, ()))
    for ref in sorted(N.comps):
        if not re.match(r"R\d", ref) or not N.fitted(ref):
            continue
        t = N.two(ref)
        R = ohms(N.comps[ref]["value"])
        if not t or not R:
            continue
        n += 1
        m = re.search(r"_(\d{4})_", N.comps[ref]["footprint"])
        rating = cfg["rating_mpn"].get(N.comps[ref]["fields"].get("MPN", ""), RATING_W.get(m.group(1) if m else "", 0.0625))
        a, b = t
        va, vb = N.volts(a), N.volts(b)
        base = {"what": ref, "value": N.comps[ref]["value"], "pkg": m.group(1) if m else "?", "rated_W": rating, "nets": [a.split("/")[-1], b.split("/")[-1]]}
        if R <= 2.5 and (va is not None or vb is not None) and not (va == 0 or vb == 0):
            rows.append(dict(base, case="series", W=None, how="in a supply's path: %.2f A reaches its rating" % math.sqrt(rating / R)))
            continue
        if va is not None and vb is not None:
            p, case, how = (va - vb) ** 2 / R, "across", "%.1f V across it, always" % abs(va - vb)
        else:
            da = va if va is not None else (N.drive_volts(a) if drives(a) else None)
            db = vb if vb is not None else (N.drive_volts(b) if drives(b) else None)
            ja, jb = conn(a), conn(b)
            if (ja and db) or (jb and da):
                v = db if ja and db else da
                p, case, how = v * v / R, "short", "%s shorted to ground with %.1f V behind it" % ((ja if ja and db else jb)[0], v)
            elif (va is not None and db is not None) or (vb is not None and da is not None):
                v = max(abs((da or 0) - (vb or 0)), abs((db or 0) - (va or 0))) if (va is None) != (vb is None) else 0
                rail = va if va is not None else vb
                drv = db if va is not None else da
                v = max(abs(drv - rail), rail if rail else 0)
                p, case, how = v * v / R, "load", "an output against %s: at most %.1f V (an upper bound)" % (a if va is not None else b, v)
            else:
                continue
        if p > rating:
            rows.append(dict(base, case=case, W=round(p, 3), how=how, info=case == "load"))
    order = {"across": 0, "short": 1, "load": 2, "series": 3}
    rows.sort(key=lambda r: (order[r["case"]], -(r["W"] or 0) / r["rated_W"]))
    k = collections.Counter(r["case"] for r in rows)
    return res(k["across"] + k["short"], "%d resistors: %d over their package's rating across two rails, %d into a shorted connector; %d by the upper bound of an output against a rail (read each); "
               "%d series elements listed with the current that reaches their rating" % (n, k["across"], k["short"], k["load"], k["series"]), rows, n, info=True)


def r_float_ctl(N, G, cfg):
    rows, fails = [], 0
    ctl = set(cfg["controllers"])
    boot = {}
    for r in ctl:
        for key, pins in cfg["boot_pins"].items():
            if r in N.comps and key in N.comps[r]["value"]:
                boot[r] = pins
    for net, nodes in sorted(N.nets.items()):
        if net in N.gnd or N.is_rail(net) or net.startswith("unconnected"):
            continue
        drv = [(r, p, f) for r, p, f, t in nodes if r in ctl]
        loads = [(r, p, f, t) for r, p, f, t in nodes if r not in ctl and N.fitted(r) and (N.is_ic(r) or r.startswith("Q")) and t in ("input", "", "passive")]
        other_drv = [(r, p) for r, p, f, t in nodes if r not in ctl and N.fitted(r) and N.is_ic(r) and t in ("output", "tri_state", "open_collector", "open_drain", "bidirectional")]
        pulls = [r for r, p, f, t in nodes if r.startswith("R") and N.fitted(r)]
        if not drv or not loads or pulls or other_drv:
            continue
        b = []
        for r, p, f in drv:
            for name, why in boot.get(r, {}).items():
                if re.search(r"(^|[/_])%s([/_]|$)" % name, re.sub(r"_%s$" % re.escape(p), "", f)):
                    b.append("%s.%s %s: %s" % (r, p, name, why))
        ctrl_like = any(r.startswith("Q") or N.comps[r]["value"].startswith("74") or re.search(
            r"(^|[^A-Z])(EN|ENABLE|ENBL|SHDN|SD\d?|OE|PWR|ON|SET|GATE|PON|PD|RESET|RST|NRST|BOOT\d?|PROG\w*|CE)([^A-Z]|$)", re.sub(r"_[0-9A-Z]{1,3}$", "", f) or "", re.I)
            for r, p, f, t in loads)
        row = {"what": net, "driver": ["%s.%s(%s)" % d for d in drv], "loads": ["%s.%s(%s) %s" % (r, p, re.sub(r"_\w+$", "", f), N.comps[r]["value"]) for r, p, f, t in loads],
               "boot": b, "control": ctrl_like}
        if b or ctrl_like:
            fails += 1
        rows.append(row)
    rows.sort(key=lambda r: (not r["boot"], not r["control"], r["what"]))
    return res(sum(1 for r in rows if r["boot"]), "%d nets join a controller pin to IC inputs with no resistor (they float while the controller is blank or in reset); "
               "%d of them look like enables or selects, %d sit on a ROM-bootloader pin" % (len(rows), sum(1 for r in rows if r["control"]), sum(1 for r in rows if r["boot"])), rows, len(rows))


def r_bom(N, G, cfg):
    cache_p = os.path.join(HERE, "jlc_cache.json")
    if not os.path.exists(cache_p):
        return res(0, "no tools/jlc_cache.json", [], info=True)
    cache = json.load(open(cache_p, encoding="utf-8"))
    by_code = {}
    for k, v in cache.items():
        for it in v.get("list", []) if isinstance(v, dict) else []:
            c = (it.get("componentCode") or "").upper()
            if c and (c not in by_code or v.get("fetched_epoch", 0) > by_code[c][1]):
                by_code[c] = (it, v.get("fetched_epoch", 0), v.get("fetched", ""))
    lines = collections.defaultdict(list)
    nocode = []
    for ref, c in N.comps.items():
        if c["dnp"] or ref.startswith(("TP", "H", "FID", "SH")) and not c["fields"].get("LCSC"):
            continue
        code = (c["fields"].get("LCSC") or "").upper()
        if code:
            lines[code].append(ref)
        elif c["footprint"]:
            nocode.append(ref)
    kinds = collections.Counter(); rows = []; oldest = None
    for code, refs in sorted(lines.items(), key=lambda kv: -len(kv[1])):
        if code not in by_code:
            kinds["not in the cache"] += 1
            rows.append({"what": code, "refs": len(refs), "type": "not in the cache", "value": N.comps[refs[0]]["value"], "first": refs[0]})
            continue
        it, ep, when = by_code[code]
        oldest = when if oldest is None or when < oldest else oldest
        t = (it.get("componentLibraryType") or "").lower()
        typ = "Preferred" if it.get("preferredComponentFlag") else ("Basic" if t == "base" else "Extended")
        kinds[typ] += 1
        need = len(refs) * cfg["boards_built"]
        left = it.get("canPresaleNumber")        # what others' orders leave of the shelf's count (tools/jlc_api.free_stock)
        stock = max(0, min(int(it.get("stockCount") or 0), int(left) if left is not None else 10 ** 9))
        thin = stock < max(THIN_STOCK * need, THIN_FLOOR)
        if typ == "Extended" or thin:
            rows.append({"what": code, "refs": len(refs), "type": typ, "value": N.comps[refs[0]]["value"], "first": refs[0], "mpn": it.get("componentModelEn"),
                         "stock": stock, "need": need, "thin": thin, "passive": refs[0][0] in "RCL" and not refs[0].startswith("LED")})
    thin = [r for r in rows if r.get("thin")]
    ext_passive = [r for r in rows if r["type"] == "Extended" and r.get("passive")]
    rows.sort(key=lambda r: (not r.get("thin", False), not r.get("passive", False), -r["refs"]))
    if nocode:
        g = collections.Counter(N.comps[r]["value"] for r in nocode)
        rows.insert(0, {"what": "no LCSC code", "parts": ", ".join("%d x %s" % (k, v) for v, k in g.most_common(12)), "refs": len(nocode), "type": "-"})
    return res(len(thin), "%d codes on %d fitted parts: %s; %d Extended codes are R, C or L (a Basic part may exist); %d codes with stock under %d times the need or %d pieces; "
               "%d fitted parts with a footprint and no code; cache read back to %s" % (
                   len(lines), sum(len(v) for v in lines.values()), ", ".join("%d %s" % (v, k) for k, v in kinds.most_common()), len(ext_passive), len(thin), THIN_STOCK, THIN_FLOOR,
                   len(nocode), (oldest or "?")[:10]), rows, len(lines), info=True)


def r_jack_spacing(N, G, cfg):
    sma = [f for f in G.d["fps"] if re.search(cfg["sma_fp"], f["fp"], re.I) and f["ref"].startswith("J")]
    jacks = [f for f in G.d["fps"] if re.search(cfg["jack_fp"], f["fp"], re.I) and f["ref"].startswith("J")]
    rows, fails = [], 0
    for i, a in enumerate(sma):
        for b in sma[i + 1:]:
            d = math.hypot(a["at"][0] - b["at"][0], a["at"][1] - b["at"][1])
            if d < SMA_EDGE_MM:
                fails += 1
                rows.append({"what": "%s - %s" % (a["ref"], b["ref"]), "mm": round(d, 2), "limit": SMA_EDGE_MM, "at": [a["at"], b["at"]],
                             "names": [a["value"], b["value"]]})
            elif d < SMA_VERT_MM:
                rows.append({"what": "%s - %s" % (a["ref"], b["ref"]), "mm": round(d, 2), "limit": SMA_VERT_MM, "note": "passes along an edge (14); under 16 for two vertical jacks",
                             "at": [a["at"], b["at"]], "info": True})
        for b in jacks:
            if b in sma:
                continue
            d = math.hypot(a["at"][0] - b["at"][0], a["at"][1] - b["at"][1])
            if d < WRENCH_MM + 2.0:
                rows.append({"what": "%s - %s" % (a["ref"], b["ref"]), "mm": round(d, 2), "limit": WRENCH_MM + 2.0, "note": "a push-on jack inside the wrench's reach", "info": True})
    return res(fails, "%d SMA jacks; %d pairs closer than %.0f mm centre to centre" % (len(sma), fails, SMA_EDGE_MM), rows, len(sma))


def _fiducials(G):
    """Fiducials: footprints named so, or a filled copper circle with a mask opening round it (a generated board's)."""
    out = []
    for f in G.d["fps"]:
        if f["ref"].startswith("FID") or "iducial" in f["fp"]:
            out.append((f["side"], f["at"][0], f["at"][1]))
    cu = [c for c in G.d.get("circles", []) if c[0].endswith(".Cu")]
    mask = [c for c in G.d.get("circles", []) if c[0].endswith(".Mask")]
    for c in cu:
        if 0.3 <= c[3] <= 1.1 and any(m[0][0] == c[0][0] and abs(m[1] - c[1]) < 0.05 and abs(m[2] - c[2]) < 0.05 and m[3] > c[3] for m in mask):
            out.append((c[0][0], c[1], c[2]))
    return out


def r_fiducials(N, G, cfg):
    fid = _fiducials(G)
    sides = collections.Counter(s for s, x, y in fid)
    pop = collections.Counter(f["side"] for f in G.d["fps"] if any(p["smd"] for p in f["pads"]))
    rows, fails = [], 0
    for s in "FB":
        if pop[s] and sides[s] < 3:
            fails += 1
            rows.append({"what": "side %s" % s, "fiducials": sides[s], "smd_parts": pop[s], "why": "fewer than three global fiducials"})
    # local fiducials: BGAs, and parts of 16 lands or more at 0.5 mm pitch or less.  By lands (lands()), not pads (ECP5
    # layout agent 12's gates helper, 2026-12-01): TI's DSC0010J draws each of the TPS7A9401's ten 0.5 mm pitch pins as
    # two overlapping pads of one number and its exposed pad as 13 panes, so 28 "pins" 0.28 mm apart had failed it
    for f in G.d["fps"]:
        pads = lands(f)
        if len(pads) < 16 or "cy" not in f:
            continue
        epn = {id(p) for p in exposed(f)}
        small = [l for l in pads if not any(id(p) in epn for p in l["pads"])]
        if len(small) < 16:
            continue
        nn = sorted(min(math.hypot(a["xy"][0] - b["xy"][0], a["xy"][1] - b["xy"][1]) for b in small if b is not a) for a in small)
        pitch = nn[len(nn) // 2]                        # the median nearest-neighbour distance: the pitch
        bga = "BGA" in f["fp"].upper()
        if not (bga or pitch <= 0.5 + 1e-6):
            continue
        cy = f["cy"]
        near = [q for q in fid if q[0] == f["side"] and d_box(cy, q[1], q[2]) <= 6.0]
        row = {"what": f["ref"], "part": f["value"], "pitch": round(pitch, 2), "pads": len(pads), "local_fiducials": len(near), "side": f["side"], "bga": bga}
        if len(near) < 2:
            row["why"] = "fewer than two fiducials within 6 mm of its courtyard"
            if bga or pitch <= 0.4 + 1e-6:
                fails += 1
            else:
                row["info"] = True
            rows.append(row)
    return res(fails, "fiducials: %d front, %d back (SMD parts: %d front, %d back); %d BGAs and parts at 0.4 mm pitch or less, and %d at 0.5 mm, without two local ones" % (
        sides["F"], sides["B"], pop["F"], pop["B"], sum(1 for r in rows if "pitch" in r and not r.get("info")), sum(1 for r in rows if r.get("info"))), rows)


def r_ep_vias(N, G, cfg):
    rows, fails, n = [], 0, 0
    for f in G.d["fps"]:
        if f["ref"].startswith(("H", "SH", "TP", "J", "FID")):
            continue
        groups = collections.defaultdict(list)
        for p in exposed(f):
            if p["net"]:
                groups[p["n"]].append(p)
        for num, pp in sorted(groups.items()):
            n += 1
            bb = [min(p["bb"][0] for p in pp), min(p["bb"][1] for p in pp), max(p["bb"][2] for p in pp), max(p["bb"][3] for p in pp)]
            cx, cy = (bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2
            vs = [v for v in G.vias_near(cx, cy, math.hypot(bb[2] - bb[0], bb[3] - bb[1]) / 2 + 0.5) if v[2] == pp[0]["net"] and d_box(bb, v[0], v[1]) <= 0.05]
            own = [q for q in f["pads"] if q["drill"] > 0 and q["net"] == pp[0]["net"] and d_box(bb, q["xy"][0], q["xy"][1]) <= 0.05]
            k = len(vs) + len(own)
            if k < EP_MIN_VIAS:
                fails += 1
                rows.append({"what": "%s.%s" % (f["ref"], num), "part": f["value"], "fp": f["fp"][:36], "net": pp[0]["net"], "pad_mm": [round(bb[2] - bb[0], 2), round(bb[3] - bb[1], 2)],
                             "vias": k, "at": [round(cx, 2), round(cy, 2)], "side": f["side"]})
    rows.sort(key=lambda r: (r["vias"], -r["pad_mm"][0] * r["pad_mm"][1]))
    return res(fails, "%d of %d exposed pads and tabs have fewer than %d vias of their net in them (%d have none)" % (fails, n, EP_MIN_VIAS, sum(1 for r in rows if r["vias"] == 0)), rows, n)


def r_via_in_pad(N, G, cfg):
    rows, fails, near = [], 0, 0
    ep = set()
    for f in G.d["fps"]:
        for p in exposed(f):
            ep.add((f["ref"], p["n"]))
    grid = collections.defaultdict(list)
    for p in G.pads:
        if not p["smd"] or not p["n"] or (p["ref"], p["n"]) in ep or p["ref"].startswith(("H", "FID", "SH")):   # a can's pad is a frame: its box is the can
            continue
        bb = p["bb"]
        for i in range(int(bb[0] // 2), int(bb[2] // 2) + 1):
            for j in range(int(bb[1] // 2), int(bb[3] // 2) + 1):
                grid[(i, j)].append(p)
    for v in G.vias:
        x, y, net, size, drill, top, bot = v
        seen = set()
        for i in (int((x - 1) // 2), int((x + 1) // 2)):
            for j in (int((y - 1) // 2), int((y + 1) // 2)):
                for p in grid.get((i, j), ()):
                    if id(p) in seen:
                        continue
                    seen.add(id(p))
                    side_layer = "F.Cu" if p["side"] == "F" else "B.Cu"
                    if side_layer not in (top, bot):
                        continue
                    g = pad_gap(p, x, y) - drill / 2
                    if g < VIA_PAD_NEAR:
                        if g < 0:
                            fails += 1
                        else:
                            near += 1
                        rows.append({"what": "%s.%s" % (p["ref"], p["n"]), "net": p["net"], "via_net": net, "hole_in_pad_mm": round(-g, 3), "via": [x, y, size, drill], "inside": g < 0})
    rows.sort(key=lambda r: -r["hole_in_pad_mm"])
    bga = [G.fps[r]["cy"] for r in cfg.get("bga", ()) if r in G.fps and "cy" in G.fps[r]]
    for r in rows:
        r["bga_field"] = any(b[0] - 1 <= r["via"][0] <= b[2] + 1 and b[1] - 1 <= r["via"][1] <= b[3] + 1 for b in bga)
    out = [r for r in rows if r["inside"] and not r["bga_field"]]
    refs = collections.Counter(re.match(r"[A-Z]+", r["what"]).group(0) for r in out)
    wrong = sum(1 for r in rows if r["inside"] and r["net"] != r["via_net"])
    rows.sort(key=lambda r: (r["bga_field"], -r["hole_in_pad_mm"]))
    return res(len(out) + wrong, "%d holes have an edge inside an SMD pad's copper: %d in the BGA fields, %d elsewhere (%s); %d of another net than the pad; %d more within %.2f mm; "
               "exposed pads, tabs and cans aside%s" % (fails, fails - len(out), len(out), ", ".join("%d on %s" % (v, k) for k, v in refs.most_common()) or "none", wrong, near, VIA_PAD_NEAR,
                                                     "; this board is ordered with filled and capped vias (POFV), so the count is a note for the order, not a fault" if cfg.get("pofv") else ""),
               rows, len(G.vias), info=bool(cfg.get("pofv")) and not wrong)


def net_classes(G, pro_path):
    """{net: class} by the project's patterns (KiCad: a wildcard pattern on the whole net name, first match wins here)."""
    if not pro_path or not os.path.exists(pro_path):
        return None, None, None
    ns = json.load(open(pro_path))["net_settings"]
    classes = {c["name"]: c for c in ns["classes"]}
    pats = [(p["pattern"], p["netclass"]) for p in ns.get("netclass_patterns") or []]
    nets = {p["net"] for p in G.pads if p["net"]} | {v[2] for v in G.vias if v[2]} | {t[6] for t in G.tracks if t[6]}
    exact = {p: c for p, c in pats if not any(ch in p for ch in "*?[")}
    wild = [(re.compile(fnmatch.translate(p)), c, p) for p, c in pats if any(ch in p for ch in "*?[")]
    of, used = {}, collections.Counter()
    for n in nets:
        if n in exact:
            of[n] = exact[n]; used[n] += 1; continue
        for rx, c, p in wild:
            if rx.match(n):
                of[n] = c; used[p] += 1; break
        else:
            of[n] = "Default"
    dead = [p for p, c in pats if not used[p]]
    return of, classes, dead


def r_netclass(N, G, cfg, pro=None, dru=None):
    of, classes, dead = net_classes(G, pro)
    if of is None:
        return res(0, "no .kicad_pro beside the board", [], info=True)
    cnt = collections.Counter(of.values())
    rows, fails = [], 0
    for name in classes:
        if name != "Default" and not cnt[name]:
            fails += 1; rows.append({"what": "class " + name, "why": "no net of the board matches any of its patterns"})
    if dru and os.path.exists(dru):
        txt = open(dru).read()
        for m in sorted(set(re.findall(r"NetClass\s*==\s*'([^']+)'", txt))):
            if not cnt[m]:
                fails += 1; rows.append({"what": "DRC rule on class " + m, "why": "the rule names a class with no nets: it binds nothing"})
    # nets that look like rails or pairs and sit in Default
    sus = [n for n, c in of.items() if c == "Default" and (N.is_rail(n) if N else n.startswith("+"))]
    for n in sorted(sus):
        fails += 1; rows.append({"what": n, "why": "a rail by name, in class Default"})
    pairs = [n for n, c in of.items() if c == "Default" and re.search(r"(_P|_N|\+|-)$", n) and not n.startswith(("unconnected", "Net-("))]
    for n in sorted(pairs):
        rows.append({"what": n, "why": "named like a pair leg, in class Default", "info": True})
    # widths: tracks narrower than the class's width (necks are expected: the count is information)
    narrow = collections.Counter(); seen = collections.Counter()
    for t in G.tracks:
        c = of.get(t[6], "Default"); seen[c] += 1
        if t[4] + 1e-6 < classes[c].get("track_width", 0):
            narrow[c] += 1
    for c, k in narrow.most_common():
        rows.append({"what": "class " + c, "why": "%d of %d segments narrower than the class's %.3f mm" % (k, seen[c], classes[c]["track_width"]), "info": True})
    return res(fails, "%d classes; nets by class: %s; %d patterns match no net" % (len(classes), ", ".join("%s %d" % kv for kv in cnt.most_common()), len(dead)), rows, len(of))


def r_fast_via_gnd(N, G, cfg, pro=None):
    of, classes, dead = net_classes(G, pro)
    if of is None:
        return res(0, "no .kicad_pro beside the board: the fast nets are not known", [], info=True)
    fast = set(cfg["fast_classes"]); slow = set(cfg["slow_pair_classes"])
    gnd = [v for v in G.vias if v[2] in cfg["gnd"]]
    GG = Geo({"kind": "x", "fps": [], "vias": gnd, "tracks": []})
    # ground through-hole pads count as ground vias (a jack's posts, a can's pins)
    gpads = [p for p in G.pads if p["net"] in cfg["gnd"] and p["drill"] > 0]
    bga = [G.fps[r]["cy"] for r in cfg.get("bga", ()) if r in G.fps and "cy" in G.fps[r]]
    rows, fails, n, nslow, fslow, under = [], 0, 0, 0, 0, 0
    for v in G.vias:
        c = of.get(v[2], "Default")
        if c not in fast and c not in slow:
            continue
        near = GG.vias_near(v[0], v[1], FAST_GND_MM + 1e-6)
        if not near and any(math.hypot(p["xy"][0] - v[0], p["xy"][1] - v[1]) <= FAST_GND_MM + p["size"][0] / 2 for p in gpads):
            near = [1]
        if c in slow:
            nslow += 1; fslow += 0 if near else 1
            continue
        n += 1
        if not near:
            d = min([math.hypot(g[0] - v[0], g[1] - v[1]) for g in GG.vias_near(v[0], v[1], 6.0)] or [99])
            ub = any(d_box(b, v[0], v[1]) == 0 for b in bga)
            under += ub
            fails += 1
            # (ECP5 layout agent 12's gates helper, 2026-12-01) beside the gate, the rules auditor's wording of the same
            # day, "a ground via within 1.5 mm, or the partner via": does this via meet it?  Reported, not gated: the
            # coordinator's 1.0 mm (SIMULATION_PLAN.md 5 (f), launch_check --return-vias) is the tighter of the two
            pn = partner(v[2])
            alt = d <= FAST_GND_ALT_MM or any(math.hypot(p["xy"][0] - v[0], p["xy"][1] - v[1]) <= FAST_GND_ALT_MM + p["size"][0] / 2 for p in gpads)
            via_p = bool(pn) and any(o[2] == pn for o in G.vias_near(v[0], v[1], FAST_GND_ALT_MM + 1e-6))
            rows.append({"what": v[2], "class": c, "at": [v[0], v[1]], "nearest_gnd_via_mm": round(d, 2), "layers": "%s-%s" % (v[5], v[6]), "under_bga": ub,
                         "alt_rule": "ground via within %.1f" % FAST_GND_ALT_MM if alt else "partner via" if via_p else "fails it too"})
    rows.sort(key=lambda r: -r["nearest_gnd_via_mm"])
    alt_fail = sum(1 for r in rows if r["alt_rule"] == "fails it too")
    return res(fails, "%d of %d vias on fast nets (classes %s) have no ground via within %.1f mm (%d of them under a BGA); %d of these %d fail the auditor's "
               "\"within %.1f mm or the partner via\" too; %d of %d on %s" % (
                   fails, n, "/".join(sorted(fast)), FAST_GND_MM, under, alt_fail, fails, FAST_GND_ALT_MM, fslow, nslow, "/".join(sorted(slow))), rows, n)


def partner(net):
    """A pair leg's partner by name: _P / _N (also inside KiCad's "Net-(U104-OUT0_P)"), + / -; None if not a leg."""
    for a, b in (("_P", "_N"), ("_P)", "_N)"), ("+", "-")):
        if net.endswith(a):
            return net[:-len(a)] + b
        if net.endswith(b):
            return net[:-len(b)] + a
    return None


def ref_planes(layers, planes):
    """{signal layer: the GND planes next to it} for a copper stack (top down) and its GND plane layers: a layer's
    references are the planes directly above and below it (8 layers: F In1; In2 In1 + In3; In4 In3; In5 In6, In4 being
    the split supply plane; B In6)."""
    out = {}
    for i, L in enumerate(layers):
        if L in planes:
            continue
        out[L] = {M for M in (layers[i - 1] if i > 0 else None, layers[i + 1] if i + 1 < len(layers) else None) if M in planes}
    return out


def via_layers(G, v, tracks_by_net=None, pads_by_net=None):
    """The layers on which copper of the via's own net meets it: its net's tracks ending on its pad, and an SMD pad of
    its net that its pad touches (a via in or on a pad: the pad's face)."""
    x, y, net, size = v[0], v[1], v[2], v[3]
    r = size / 2 + 0.01
    J = set()
    for t in (tracks_by_net or {}).get(net, ()) if tracks_by_net is not None else (t for t in G.tracks if t[6] == net):
        if math.hypot(t[0] - x, t[1] - y) <= r or math.hypot(t[2] - x, t[3] - y) <= r:
            J.add(t[5])
    for p in (pads_by_net or {}).get(net, ()) if pads_by_net is not None else (p for p in G.pads if p["net"] == net):
        if p["smd"] and pad_gap(p, x, y) <= size / 2:
            J.add("F.Cu" if p["side"] == "F" else "B.Cu")
    return J


def r_fast_se_via(N, G, cfg, pro=None):
    """(ECP5 layout agent 12's gates helper, 2026-12-01; the coordinator on the rules auditor's finding: "the fast
    single-ended class gets the 1.5 mm return-via rule where it changes reference plane") every via of a fast
    single-ended net (cfg fast_se_classes, and fast_se_names by name: SDRAM, RGMII, SD, eMMC) that joins two layers with
    no ground plane in common (ref_planes: F-In2 share In1, In5-B In6, In2-In4 In3; F-B, F-In5, In2-In5, In2-B do not)
    has a ground via within FAST_SE_MM, centre to centre, or a ground through-hole pad (its copper) within that; in the
    BGA fields the ground balls' vias count as any ground via.  A via that keeps its reference needs none.  A via joined
    on one layer only (a planned escape whose other side is not laid yet, a stub) is counted apart, not judged."""
    of, classes, dead = net_classes(G, pro)
    if of is None:
        return res(0, "no .kicad_pro beside the board: the nets' classes are not known", [], info=True)
    planes = cfg.get("gnd_planes", {}).get(len(G.layers))
    if not planes:
        return res(0, "no ground-plane map for a %d-layer board of this name in BOARDS (gnd_planes): not run" % len(G.layers), [], info=True)
    refs = ref_planes(G.layers, set(planes))
    cls = set(cfg.get("fast_se_classes", ()))
    pats = [re.compile(fnmatch.translate(p)) for p in cfg.get("fast_se_names", ())]
    fast = lambda net: of.get(net, "Default") in cls or any(rx.match(net) for rx in pats)
    nets = {v[2] for v in G.vias if v[2] and fast(v[2])}
    tb, pb = collections.defaultdict(list), collections.defaultdict(list)
    for t in G.tracks:
        if t[6] in nets:
            tb[t[6]].append(t)
    for p in G.pads:
        if p["net"] in nets:
            pb[p["net"]].append(p)
    gnd = [v for v in G.vias if v[2] in cfg["gnd"]]
    GG = Geo({"kind": "x", "fps": [], "vias": gnd, "tracks": []})
    gpads = [p for p in G.pads if p["net"] in cfg["gnd"] and p["drill"] > 0]
    bga = [G.fps[r]["cy"] for r in cfg.get("bga", ()) if r in G.fps and "cy" in G.fps[r]]
    rows, n, keep, one, served, fails = [], 0, 0, 0, 0, 0
    by_cls = collections.Counter()
    for v in G.vias:
        if v[2] not in nets:
            continue
        n += 1
        by_cls[of.get(v[2], "Default") if of.get(v[2], "Default") in cls else "by name"] += 1
        J = via_layers(G, v, tb, pb) - set(planes)
        if len(J) < 2:
            one += 1
            rows.append({"what": v[2].split("/")[-1], "at": [v[0], v[1]], "joined": sorted(J), "why": "joined on %d layer: not judged" % len(J), "info": True})
            continue
        common = set.intersection(*[refs.get(L, set()) for L in J])
        if common:
            keep += 1
            continue
        if GG.vias_near(v[0], v[1], FAST_SE_MM + 1e-6) or any(
                math.hypot(p["xy"][0] - v[0], p["xy"][1] - v[1]) <= FAST_SE_MM + p["size"][0] / 2 for p in gpads
                if abs(p["xy"][0] - v[0]) < 4 and abs(p["xy"][1] - v[1]) < 4):
            served += 1
            continue
        fails += 1
        d = min([math.hypot(g[0] - v[0], g[1] - v[1]) for g in GG.vias_near(v[0], v[1], 6.0)] or [99])
        rows.append({"what": v[2].split("/")[-1], "class": of.get(v[2], "Default"), "at": [v[0], v[1]], "joined": "-".join(L.split(".")[0] for L in sorted(J, key=G.layers.index)),
                     "nearest_gnd_via_mm": round(d, 2), "in_bga_field": any(b[0] - 1 <= v[0] <= b[2] + 1 and b[1] - 1 <= v[1] <= b[3] + 1 for b in bga)})
    rows.sort(key=lambda r: (r.get("info", False), -r.get("nearest_gnd_via_mm", 0)))
    return res(fails, "%d of %d vias on fast single-ended nets (%s) change reference plane with no ground via within %.1f mm; %d keep their reference, "
               "%d change it with one in reach, %d joined on one layer only (not judged)" % (
                   fails, n, ", ".join("%s %d" % kv for kv in by_cls.most_common()) or "none", FAST_SE_MM, keep, served, one), rows, n)


def r_gnd_pad_via(N, G, cfg):
    gnd = [v for v in G.vias if v[2] in cfg["gnd"]]
    GG = Geo({"kind": "x", "fps": [], "vias": gnd, "tracks": []})
    th = [p for p in G.pads if p["net"] in cfg["gnd"] and p["drill"] > 0]
    rows, fails, n = [], 0, 0
    for p in G.pads:
        if p["net"] not in cfg["gnd"] or not p["smd"] or not p["n"]:
            continue
        n += 1
        r = max(p["size"]) / 2 + GND_PAD_MM
        if any(d_box(p["bb"], v[0], v[1]) <= GND_PAD_MM for v in GG.vias_near(p["xy"][0], p["xy"][1], r + 0.5)):
            continue
        if any(d_box(p["bb"], q["xy"][0], q["xy"][1]) <= GND_PAD_MM + q["size"][0] / 2 for q in th if abs(q["xy"][0] - p["xy"][0]) < 8 and abs(q["xy"][1] - p["xy"][1]) < 8):
            continue
        d = min([d_box(p["bb"], v[0], v[1]) for v in GG.vias_near(p["xy"][0], p["xy"][1], 8.0)] or [99])
        fails += 1
        rows.append({"what": "%s.%s" % (p["ref"], p["n"]), "mm": round(d, 2), "at": p["xy"], "side": p["side"]})
    rows.sort(key=lambda r: -r["mm"])
    by = collections.Counter(re.match(r"[A-Z]+", r["what"]).group(0) for r in rows)
    return res(fails, "%d of %d ground SMD pads have no ground via within %.1f mm of their copper (%s)" % (
        fails, n, GND_PAD_MM, ", ".join("%s %d" % kv for kv in by.most_common(6))), rows, n, info=True)


def _via_amps(N, cfg, nets):
    """{net: amps} a trunk's layer change must carry: each rail's maximum from the board's supply-plan table (cfg
    "power_budget", sim/power_budget.py's JSON: its regulators' max_a), the same on the far side of a current-sense
    shunt (a resistor of SHUNT_OHM or less; ISNS_3V3 carries +3V3's), then cfg "amps_by_pattern" (fnmatch on the full
    name).  A net with none: None (its trunks are held to two vias a change only)."""
    short = lambda n: n.split("/")[-1]
    tab = {}
    path = cfg.get("power_budget")
    if path and os.path.exists(os.path.join(ROOT, path)):
        try:
            for r in json.load(open(os.path.join(ROOT, path))).get("regulators", []):
                tab[r["rail"]] = max(tab.get(r["rail"], 0.0), float(r.get("max_a") or 0.0))
        except (ValueError, KeyError, TypeError):
            pass
    if N is not None:
        for _ in range(3):
            for ref, c in N.comps.items():
                if not ref.startswith("R") or not N.fitted(ref):
                    continue
                t2, o = N.two(ref), ohms(c["value"])
                if not t2 or o is None or o > SHUNT_OHM:
                    continue
                a, b = short(t2[0]), short(t2[1])
                if a in tab and b not in tab:
                    tab[b] = tab[a]
                elif b in tab and a not in tab:
                    tab[a] = tab[b]
    pats = [(re.compile(fnmatch.translate(p)), a) for p, a in cfg.get("amps_by_pattern", ())]
    out = {}
    for n in nets:
        a = tab.get(short(n))
        if a is None:
            a = next((x for rx, x in pats if rx.match(n)), None)
        out[n] = a
    return out


def _via_amp(drill):
    """A via's current at the coordinator's figures: 1.0 A a 0.30 mm drill, 0.7 A a 0.25; smaller drills pro rata."""
    return 1.0 if drill >= 0.30 - 1e-6 else (0.7 if drill >= 0.25 - 1e-6 else 0.7 * drill / 0.25)


def r_via_size(N, G, cfg, pro=None):
    """Power and ground vias by role (the coordinator, 2026-12-01, both boards; docs/SIMULATION_PLAN.md section 5; ECP5
    layout agent 12's gates helper wrote this version).  Each via of a net in cfg power_classes is one of:
      (c) in a ball field (a BGA_FANOUT rule area, else a cfg "bga" part's courtyard): 0.30/0.15 or more; listed for the
          order notes (filled and capped);
      (a) a trunk via: a track of its net TRUNK_W (0.5 mm) or wider ends on it (a rail track changing layer, a hop, a
          feed, an In4 spine's drop), or it stands within REG_OUT_MM of a regulator's output pin of its net (a power_out
          pin): at its class's size (0.60/0.30; Power_VIN's 0.80/0.40).  The trunk vias of a net within TWIN_MM of one
          another are one layer change: at least two, and enough for the rail's current (_via_amps) at _via_amp a via;
      (b) any other (pad fan-outs, stitching, return vias): 0.45/0.25 or more.
    The class table (each class's vias by size) is listed as information.  Gated where cfg "gate_via_size" (the ECP5;
    the pod's RC2.1 is in release, and its RC3 adopts the roles through its own agents), else reported."""
    of, classes, dead = net_classes(G, pro)
    if of is None:
        return res(0, "no .kicad_pro beside the board", [], info=True)
    rows = []
    sizes = collections.defaultdict(collections.Counter)
    for v in G.vias:
        sizes[of.get(v[2], "Default")]["%.2f/%.2f" % (v[3], v[4])] += 1
    for c in sorted(sizes):
        want = classes[c].get("via_diameter", 0), classes[c].get("via_drill", 0)
        rows.append({"what": "class " + c, "class_via": "%.2f/%.2f" % want, "vias": sum(sizes[c].values()), "sizes": dict(sizes[c].most_common(4)), "info": True})
    pw = {n for n, c in of.items() if c in cfg["power_classes"]}
    fields = [z["bb"] for z in G.d["zones"] if z.get("rule") and "BGA_FANOUT" in (z.get("name") or "")] or \
        [G.fps[r]["cy"] for r in cfg.get("bga", ()) if r in G.fps and "cy" in G.fps[r]]
    wide = collections.defaultdict(list)            # (net) -> [(x, y, width)] of its tracks' ends TRUNK_W or wider
    for t in G.tracks:
        if t[6] in pw and t[4] >= TRUNK_W - 1e-6:
            wide[t[6]] += [(t[0], t[1], t[4]), (t[2], t[3], t[4])]
    regout = collections.defaultdict(list)
    if N is not None:
        for p in G.pads:
            k = (p["ref"], p["n"])
            if p["net"] in pw and k in N.pins and N.pins[k][2] == "power_out":
                regout[p["net"]].append(p)
    amps = _via_amps(N, cfg, pw)
    role = collections.Counter(); bad = collections.Counter(); trunks = collections.defaultdict(list)
    small_ok = (0.30 - 1e-6, 0.15 - 1e-6); other_ok = (0.45 - 1e-6, 0.25 - 1e-6)
    order = []
    for v in G.vias:
        net = v[2]
        if net not in pw:
            continue
        x, y, size, drill = v[0], v[1], v[3], v[4]
        if any(b[0] <= x <= b[2] and b[1] <= y <= b[3] for b in fields):
            role["c"] += 1
            order.append(v)
            if size < small_ok[0] or drill < small_ok[1]:
                bad["c"] += 1
                rows.append({"what": net.split("/")[-1], "role": "(c) ball field", "at": [x, y], "via": "%.2f/%.2f" % (size, drill), "why": "under 0.30/0.15"})
            continue
        r = size / 2 + 0.01
        w = max([e[2] for e in wide.get(net, ()) if math.hypot(e[0] - x, e[1] - y) <= r] or [0.0])
        reg = [p for p in regout.get(net, ()) if pad_gap(p, x, y) <= REG_OUT_MM]
        if w or reg:
            role["a"] += 1
            trunks[net].append(v)
            c = of.get(net, "Default")
            want = classes[c].get("via_diameter", 0), classes[c].get("via_drill", 0)
            if size + 1e-6 < want[0] or drill + 1e-6 < want[1]:
                bad["a"] += 1
                rows.append({"what": net.split("/")[-1], "role": "(a) trunk", "at": [x, y], "via": "%.2f/%.2f" % (size, drill), "want": "%.2f/%.2f" % want,
                             "why": ("a %.2f mm track ends on it" % w) if w else "beside %s.%s, a regulator output" % (reg[0]["ref"], reg[0]["n"])})
            continue
        role["b"] += 1
        if size < other_ok[0] or drill < other_ok[1]:
            bad["b"] += 1
            rows.append({"what": net.split("/")[-1], "role": "(b) other", "at": [x, y], "via": "%.2f/%.2f" % (size, drill), "why": "under 0.45/0.25"})
    # each trunk's layer changes: its trunk vias within TWIN_MM of one another
    changes = few = short_a = 0
    for net, vs in trunks.items():
        grp = list(range(len(vs)))
        def root(i):
            while grp[i] != i:
                grp[i] = grp[grp[i]]; i = grp[i]
            return i
        for i in range(len(vs)):
            for j in range(i + 1, len(vs)):
                if math.hypot(vs[i][0] - vs[j][0], vs[i][1] - vs[j][1]) <= TWIN_MM:
                    grp[root(i)] = root(j)
        cl = collections.defaultdict(list)
        for i in range(len(vs)):
            cl[root(i)].append(vs[i])
        for c_ in cl.values():
            changes += 1
            cap = sum(_via_amp(v[4]) for v in c_)
            need = amps.get(net)
            why = []
            if len(c_) < 2:
                few += 1; why.append("one via")
            if need is not None and cap + 1e-6 < need:
                short_a += 1; why.append("%.2f A of vias for the rail's %.2f A" % (cap, need))
            if why:
                rows.append({"what": net.split("/")[-1], "role": "(a) trunk layer change", "at": [round(sum(v[0] for v in c_) / len(c_), 2), round(sum(v[1] for v in c_) / len(c_), 2)],
                             "vias": len(c_), "sizes": sorted("%.2f/%.2f" % (v[3], v[4]) for v in c_), "why": "; ".join(why)})
    for v in order:
        rows.append({"what": v[2].split("/")[-1], "role": "(c) ball field, for the order notes", "at": [v[0], v[1]], "via": "%.2f/%.2f" % (v[3], v[4]), "info": True})
    fails = bad["a"] + bad["b"] + bad["c"] + few + short_a
    rows.sort(key=lambda r: (r.get("info", False), r.get("role", "")))
    known = sum(1 for n in trunks if amps.get(n) is not None)
    return res(fails, "power and ground vias by role: (a) %d trunk vias in %d layer changes, %d under class size, %d changes on one via, %d short of "
               "the rail's current (%d of %d trunk nets with a current); (b) %d others, %d under 0.45/0.25; (c) %d in ball fields (listed for "
               "the order notes), %d under 0.30/0.15" % (role["a"], changes, bad["a"], few, short_a, known, len(trunks), role["b"], bad["b"], role["c"], bad["c"]),
               rows, sum(role.values()), info=not cfg.get("gate_via_size"))


def r_launch_void(N, G, cfg):
    rows, fails, n = [], 0, 0
    zones = [z for z in G.d["zones"] if z.get("rule") and z["no"] and z["no"][2]]
    for f in G.d["fps"]:
        if not (f["ref"].startswith("J") and re.search(cfg["jack_fp"], f["fp"], re.I)):
            continue
        sig = [p for p in f["pads"] if p["net"] and p["net"] not in cfg["gnd"]]
        for p in sig:
            n += 1
            x, y = p["xy"]
            mine = [z for z in zones if z["bb"][0] <= x <= z["bb"][2] and z["bb"][1] <= y <= z["bb"][3] and (z["bb"][2] - z["bb"][0]) < 12 and (z["bb"][3] - z["bb"][1]) < 12]
            voids = [(z["bb"], set(z["layers"])) for z in mine] or [([x - VOID_R, y - VOID_R, x + VOID_R, y + VOID_R], set(G.layers))]
            hits = collections.defaultdict(lambda: [0.0, set()])
            for t in G.tracks:
                if t[6] == p["net"]:
                    continue
                for bb, lays in voids:
                    if t[5] in lays and seg_box(t[0], t[1], t[2], t[3], bb, t[4] / 2):
                        hits[t[6]][0] += math.hypot(t[2] - t[0], t[3] - t[1]); hits[t[6]][1].add(t[5]); break
            vh = collections.Counter()
            for v in G.vias_near(x, y, 8.0):
                if v[2] != p["net"] and v[2] not in cfg["gnd"] and any(d_box(bb, v[0], v[1]) <= v[3] / 2 for bb, lays in voids):
                    vh[v[2]] += 1
            for net, (mmlen, lays) in sorted(hits.items()):
                g = net in cfg["gnd"] or not mine           # no void drawn at this jack (a slow input): listed, not failed
                fails += 0 if g else 1
                rows.append({"what": "%s %s" % (f["ref"], f["value"]), "net": net, "layers": sorted(lays), "track_mm_in_void": round(mmlen, 2), "void": "rule area" if mine else "%.1f mm circle" % VOID_R,
                             "info": g})
            for net, k in vh.items():
                fails += 1 if mine else 0
                rows.append({"what": "%s %s" % (f["ref"], f["value"]), "net": net, "vias_in_void": k, "void": "rule area" if mine else "%.1f mm circle" % VOID_R})
    return res(fails, "%d coax jack launches; %d other signal or supply nets have copper inside a launch void (ground tracks listed as information)" % (n, fails), rows, n)


def _edge_pts(G, step=0.2):
    pts = []
    def line(a, b):
        L = math.hypot(b[0] - a[0], b[1] - a[1]); k = max(1, int(L / step))
        for i in range(k + 1):
            pts.append((a[0] + (b[0] - a[0]) * i / k, a[1] + (b[1] - a[1]) * i / k))
    for e in G.d["edges"]:
        k = e.get("kind")
        if k == "line":
            line(e["a"], e["b"])
        elif k == "rect":
            (x0, y0), (x1, y1) = e["a"], e["b"]
            line((x0, y0), (x1, y0)); line((x1, y0), (x1, y1)); line((x1, y1), (x0, y1)); line((x0, y1), (x0, y0))
        elif k == "poly":
            P = e["pts"]
            for i in range(len(P)):
                line(P[i], P[(i + 1) % len(P)])
        elif k == "circle":
            c, r = e["c"], e["r"]; kk = max(12, int(2 * math.pi * r / step))
            for i in range(kk):
                pts.append((c[0] + r * math.cos(2 * math.pi * i / kk), c[1] + r * math.sin(2 * math.pi * i / kk)))
        elif k == "arc":
            c = e["c"]; r = math.hypot(e["a"][0] - c[0], e["a"][1] - c[1])
            a0 = math.atan2(e["a"][1] - c[1], e["a"][0] - c[0]); am = math.atan2(e["m"][1] - c[1], e["m"][0] - c[0]); a1 = math.atan2(e["b"][1] - c[1], e["b"][0] - c[0])
            d1 = (am - a0) % (2 * math.pi); d2 = (a1 - a0) % (2 * math.pi)
            sweep = d2 if d1 <= d2 else d2 - 2 * math.pi
            kk = max(4, int(abs(sweep) * r / step))
            for i in range(kk + 1):
                pts.append((c[0] + r * math.cos(a0 + sweep * i / kk), c[1] + r * math.sin(a0 + sweep * i / kk)))
    return pts


def r_edge(N, G, cfg):
    pts = _edge_pts(G)
    if not pts:
        return res(0, "no outline in the file", [], info=True)
    grid = collections.defaultdict(list)
    for q in pts:
        grid[(int(q[0] // 2), int(q[1] // 2))].append(q)
    rows, fails = [], 0
    for p in G.pads:
        if p["np"] or not p["n"] and not p["net"]:
            continue
        bb = p["bb"]; best = 9.0
        for i in range(int((bb[0] - 1) // 2), int((bb[2] + 1) // 2) + 1):
            for j in range(int((bb[1] - 1) // 2), int((bb[3] + 1) // 2) + 1):
                for q in grid.get((i, j), ()):
                    d = d_box(bb, q[0], q[1])
                    if d < best:
                        best = d
        if best < EDGE_MM - 0.1:                       # the outline is sampled every 0.2 mm: 0.1 mm of doubt
            conn = p["ref"].startswith(("J", "SW", "H"))
            fails += 0 if conn else 1
            rows.append({"what": "%s.%s" % (p["ref"], p["n"]), "mm": round(best, 2), "at": p["xy"], "info": conn, "note": "a connector, hole or switch: check by eye" if conn else ""})
    rows.sort(key=lambda r: (r["info"], r["mm"]))
    return res(fails, "%d pads of parts other than connectors have copper within %.1f mm of the outline or a slot; %d connector and hole pads listed" % (
        fails, EDGE_MM, sum(1 for r in rows if r["info"])), rows)


def r_layer_marks(N, G, cfg):
    rows, fails = [], 0
    cu = G.layers
    marks = collections.defaultdict(list)
    for ln, text, x, y, ref in G.d["texts"]:
        if ln in cu and not ref and re.fullmatch(r"\s*(L?\d{1,2}|[A-Za-z0-9.]{1,6})\s*", text or ""):
            marks[ln].append(text.strip())
    for i, ln in enumerate(cu):
        want = str(i + 1)
        if not any(want == re.sub(r"\D", "", m) for m in marks[ln]):
            fails += 1; rows.append({"what": ln, "why": "no layer number %s in this layer's copper" % want, "texts": marks[ln][:4]})
    stack = [t for t in G.d["texts"] if re.search(r"stack.?up|TABLE:.*(prepreg|core|7628|2116|1080|3313)", t[1] or "", re.I)]
    if not stack:
        fails += 1; rows.append({"what": "stack-up block", "why": "no text or table in the board file names the stack-up"})
    st = G.d.get("stackup_in_setup")
    return res(fails, "%d of %d copper layers carry their number; stack-up block %s%s" % (
        len(cu) - sum(1 for r in rows if r["what"] in cu), len(cu), "present" if stack else "absent",
        "" if st is None else " (the file's setup %s)" % ("holds a stack-up" if st else "has none")), rows, len(cu))


def r_pair_planes(N, G, cfg, board=None, name=None):
    tool = os.path.join(HERE, "pair_planes.py")
    em = os.path.expanduser("~/.local/micromamba/envs/em/bin/python")
    if not board or not os.path.exists(tool):
        return res(0, "needs a board file and tools/pair_planes.py", [], info=True)
    out = os.path.join(os.path.dirname(os.path.abspath(board)), "pair_planes_rules.json")
    try:
        pr = subprocess.run([em if os.path.exists(em) else sys.executable, tool, board, "--name", name, "--gate"], capture_output=True, text=True, timeout=3000)
    except Exception as e:
        return res(0, "tools/pair_planes.py did not run: %s" % e, [], info=True)
    lines = [l for l in pr.stdout.splitlines() if l.strip()]
    rows = [{"what": l[:200]} for l in lines if re.search(r"\bnone\b|no plane|missing", l)][:200]
    return res(1 if pr.returncode else 0, "tools/pair_planes.py --gate: exit %d; %s" % (pr.returncode, (lines[-1] if lines else pr.stderr.strip()[-200:])[:200]), rows)


# ---- JLCPCB's multilayer guide (the owner's copy, 2026-12-01, "Multilayer PCB Stack-up and Layout Best Practices"; the
# coordinator's list (b)-(e); ECP5 layout agent 12).  Gated where cfg "gate_jlc_layout", reported elsewhere.
SPACING_K = {"HS": 3.0, "DIFF": 4.0, "RF": 4.0}    # centre to centre to another net's track, in the track's own widths
SPACING_PAD_MM = 1.5                               # ... not counted within this of a pad of either net (a pin's escape)
STITCH_FAST_MM, STITCH_MM, STITCH_STEP = 3.0, 6.0, 0.5   # lambda/10 at 5 GHz on FR-4 near fast and RF nets; elsewhere
ACID_DEG, RIGHT_TOL = 89.0, 1.0                    # a junction under 89 degrees is an acid trap; 90 +- 1 a right angle
SPLIT_STEP = 0.2                                   # in5_split's sample step along a track


def _seg_closest(a, b):
    """(distance, (x, y) on a) between segments a and b, each (x0, y0, x1, y1)."""
    def pt_seg(px, py, s):
        x0, y0, x1, y1 = s
        dx, dy = x1 - x0, y1 - y0
        L = dx * dx + dy * dy
        t = 0.0 if L == 0 else max(0.0, min(1.0, ((px - x0) * dx + (py - y0) * dy) / L))
        qx, qy = x0 + t * dx, y0 + t * dy
        return math.hypot(px - qx, py - qy), (qx, qy)
    best = None
    for (px, py) in ((a[0], a[1]), (a[2], a[3])):
        d, q = pt_seg(px, py, b)
        if best is None or d < best[0]:
            best = (d, (px, py))
    for (px, py) in ((b[0], b[1]), (b[2], b[3])):
        d, q = pt_seg(px, py, a)
        if d < best[0]:
            best = (d, q)
    # crossing segments
    def ccw(p, q, r):
        return (r[1] - p[1]) * (q[0] - p[0]) - (q[1] - p[1]) * (r[0] - p[0])
    A, B, C, D = (a[0], a[1]), (a[2], a[3]), (b[0], b[1]), (b[2], b[3])
    if ccw(A, C, D) * ccw(B, C, D) < 0 and ccw(A, B, C) * ccw(A, B, D) < 0:
        return 0.0, best[1]
    return best


def _partner(n):
    """The other leg's name candidates: X_P / X_N, XP / XN (G0_INJP), and X / X_N (Net-(U103-Q2) / Net-(U103-Q2_N))."""
    out = set()
    t = n[:-1] if n.endswith(")") else n
    close = ")" if n.endswith(")") else ""
    for a, b in (("_P", "_N"), ("_N", "_P"), ("P", "N"), ("N", "P")):
        if t.endswith(a):
            out.add(t[:-len(a)] + b + close)
    out.add(t + "_N" + close)
    if t.endswith("_N"):
        out.add(t[:-2] + close)
    return out


def _in_field(G, cfg, x, y, m=0.0):
    for ref in cfg.get("bga", ()):
        f = G.fps.get(ref)
        if f and "cy" in f and d_box(f["cy"], x, y) <= m:
            return True
    return False


def _seg_grid(segs, cell=1.0):
    g = collections.defaultdict(list)
    for i, t in enumerate(segs):
        for cx in range(int(min(t[0], t[2]) // cell), int(max(t[0], t[2]) // cell) + 1):
            for cy in range(int(min(t[1], t[3]) // cell), int(max(t[1], t[3]) // cell) + 1):
                g[(t[5], cx, cy)].append(i)
    return g


def _pin_partners(N):
    """(agent 23f, 2026-12-16; the coordinator's DECISIONS 1bee113 item 3) {net: {its pair partners}} from the netlist's
    pin functions: on one part, a pin F_N (or FN, F-) and a pin F, F_P (FP, F+) are a pair's two legs, whatever their
    nets are called (the netlist's pin functions without their "_<pin number>").  _partner's names miss a leg whose net was named by hand on one side and by KiCad on the other:
    CLK_Q2P with Net-(U103-Q2_N), CLK_Q0P with Net-(U103-Q0_N) (the ADCLK944's Q2 / Q2_N)."""
    out = collections.defaultdict(set)
    if N is None:
        return out
    by = collections.defaultdict(dict)
    sig = lambda n: n and not n.split("/")[-1].startswith(("+", "GND", "unconnected-"))
    for (ref, pin), (net, func, typ) in N.pins.items():
        # signal pins only (inputs, outputs, bidirectional, tri-state): not supplies, references (an ADC's REFP / REFN)
        # or passive pins, and no supply, ground or unconnected net
        if sig(net) and func and (typ or "").split("+")[0] in ("input", "output", "bidirectional", "tri_state"):
            if pin and func.endswith("_" + pin):      # the netlist's pinfunction carries the pin number: Q2_N_9, Q2_10
                func = func[:-len(pin) - 1]
            by[ref][func] = net
    for ref, fn in by.items():
        for f, net in fn.items():
            for neg, pos in (("_N", ("", "_P")), ("N", ("P",)), ("-", ("+",))):
                if not f.endswith(neg) or len(f) <= len(neg):
                    continue
                base = f[:-len(neg)]
                for sfx in pos:
                    other = fn.get(base + sfx)
                    if other and other != net and base + sfx != f:
                        out[net].add(other)
                        out[other].add(net)
    return out


def r_spacing_3w(N, G, cfg, pro=None):
    of, classes, _ = net_classes(G, pro)
    pinpart = _pin_partners(N)
    if of is None:
        return res(0, "no .kicad_pro beside the board", [], info=True)
    segs = G.tracks
    grid = _seg_grid(segs)
    padxy = collections.defaultdict(list)
    for p in G.pads:
        if p["net"]:
            padxy[p["net"]].append(p["xy"])
    near_pad = lambda n, x, y: any(math.hypot(x - q[0], y - q[1]) <= SPACING_PAD_MM for q in padxy.get(n, ()))
    hits, per_net = set(), collections.defaultdict(lambda: [0, 9e9, None])
    for i, s in enumerate(segs):
        k = SPACING_K.get(of.get(s[6]))
        if not k or s[4] <= 0:
            continue
        need = k * s[4]
        part = _partner(s[6]) | pinpart.get(s[6], set())
        seen = set()
        r = need + 1.0
        for cx in range(int((min(s[0], s[2]) - r) // 1.0), int((max(s[0], s[2]) + r) // 1.0) + 1):
            for cy in range(int((min(s[1], s[3]) - r) // 1.0), int((max(s[1], s[3]) + r) // 1.0) + 1):
                for j in grid.get((s[5], cx, cy), ()):
                    if j in seen or j == i:
                        continue
                    seen.add(j)
                    t = segs[j]
                    if t[6] == s[6] or t[6] in part or not t[6]:
                        continue
                    d, (x, y) = _seg_closest(s[:4], t[:4])
                    if d >= need - 1e-3 or _in_field(G, cfg, x, y, 0.5) or near_pad(s[6], x, y) or near_pad(t[6], x, y):
                        continue
                    key = (min(i, j), max(i, j))
                    if key in hits:
                        continue
                    hits.add(key)
                    rec = per_net[s[6]]
                    rec[0] += 1
                    if d / s[4] < rec[1]:
                        rec[1], rec[2] = d / s[4], (round(x, 2), round(y, 2), s[5], t[6])
    rows = [{"what": n, "class": of.get(n), "pairs": v[0], "worst_x_w": round(v[1], 2), "at": list(v[2][:2]), "layer": v[2][2],
             "beside": v[2][3]} for n, v in sorted(per_net.items(), key=lambda kv: -kv[1][0])]
    return res(len(hits), "%d track pairs closer than %s widths centre to centre (HS 3W, DIFF / RF 4W; not within %.1f mm of a "
               "pad of either net, nor in a ball field) on %d nets" % (len(hits), "3-4", SPACING_PAD_MM, len(per_net)), rows,
               info=not cfg.get("gate_jlc_layout"))


def r_acid_trap(N, G, cfg, pro=None):
    of, classes, _ = net_classes(G, pro)
    fast = {"RF", "DIFF", "HS"}
    ends = collections.defaultdict(list)
    for t in G.tracks:
        if math.hypot(t[2] - t[0], t[3] - t[1]) < 1e-4:
            continue
        for (x, y), (ox_, oy_) in (((t[0], t[1]), (t[2], t[3])), ((t[2], t[3]), (t[0], t[1]))):
            ends[(t[6], t[5], round(x, 3), round(y, 3))].append(math.atan2(oy_ - y, ox_ - x))
    pads = collections.defaultdict(list)
    for p in G.pads:
        pads[p["net"]].append(p["bb"])
    vias = collections.defaultdict(list)
    for v in G.vias:
        vias[v[2]].append((v[0], v[1], v[3] / 2))
    acute, right = [], []
    for (net, L, x, y), angs in ends.items():
        if len(angs) < 2:
            continue
        if any(bb[0] - 0.01 <= x <= bb[2] + 0.01 and bb[1] - 0.01 <= y <= bb[3] + 0.01 for bb in pads.get(net, ())) or \
                any(math.hypot(x - vx, y - vy) <= vr for vx, vy, vr in vias.get(net, ())):
            continue                                 # a pad or a via fills the corner
        for a in range(len(angs)):
            for b in range(a + 1, len(angs)):
                d = abs(math.degrees(angs[a] - angs[b])) % 360
                d = min(d, 360 - d)
                if d < 1.0:
                    continue                         # two tracks on one line (an overlap), not a corner
                if d < ACID_DEG:
                    acute.append({"what": net, "layer": L, "at": [round(x, 2), round(y, 2)], "deg": round(d, 1), "why": "acid trap"})
                elif d <= 90.0 + RIGHT_TOL:
                    right.append({"what": net, "layer": L, "at": [round(x, 2), round(y, 2)], "deg": round(d, 1),
                                  "why": "right angle" + (" on a fast net (miter it)" if of and of.get(net) in fast else "")})
    rows = acute + right
    return res(len(rows), "%d acid traps (junctions under %.0f degrees), %d right-angle corners (none at a pad or via)" % (
        len(acute), ACID_DEG, len(right)), rows, info=not cfg.get("gate_jlc_layout"))


def r_stitch(N, G, cfg, pro=None):
    of, classes, _ = net_classes(G, pro)
    gnd = set(cfg["gnd"])
    gv = [v for v in G.vias if v[2] in gnd]
    cell = collections.defaultdict(list)
    for v in gv:
        cell[(int(v[0] // 3), int(v[1] // 3))].append(v)
    def nearest(x, y, r):
        best = 9e9
        for i in range(int((x - r) // 3), int((x + r) // 3) + 1):
            for j in range(int((y - r) // 3), int((y + r) // 3) + 1):
                for v in cell.get((i, j), ()):
                    best = min(best, math.hypot(v[0] - x, v[1] - y))
        return best
    fast = {"RF", "DIFF", "HS"}
    miss = collections.defaultdict(lambda: [0, 0.0, None])
    for t in G.tracks:
        if not of or of.get(t[6]) not in fast:
            continue
        L = math.hypot(t[2] - t[0], t[3] - t[1])
        n = max(1, int(L / STITCH_STEP))
        for k in range(n + 1):
            x, y = t[0] + (t[2] - t[0]) * k / n, t[1] + (t[3] - t[1]) * k / n
            if _in_field(G, cfg, x, y, 0.5):
                continue
            d = nearest(x, y, STITCH_FAST_MM + 0.5)
            if d > STITCH_FAST_MM:
                m = miss[t[6]]
                m[0] += 1
                if d > m[1]:
                    m[1], m[2] = d, [round(x, 2), round(y, 2), t[5]]
    # the board at large: a ground via within STITCH_MM of every point 1.5 mm or more inside the outline (reported)
    xs = [e["a"][0] for e in G.d.get("edges", [])] + [e["b"][0] for e in G.d.get("edges", [])]
    ys = [e["a"][1] for e in G.d.get("edges", [])] + [e["b"][1] for e in G.d.get("edges", [])]
    far = 0
    if xs:
        x0, x1, y0, y1 = min(xs) + 1.5, max(xs) - 1.5, min(ys) + 1.5, max(ys) - 1.5
        y = y0
        while y <= y1:
            x = x0
            while x <= x1:
                if nearest(x, y, STITCH_MM + 0.5) > STITCH_MM:
                    far += 1
                x += 2.0
            y += 2.0
    rows = [{"what": n, "class": of.get(n) if of else None, "points": v[0],
             "worst_mm": round(v[1], 2) if v[1] < 1e6 else "none within %.1f" % (STITCH_FAST_MM + 0.5), "at": v[2]}
            for n, v in sorted(miss.items(), key=lambda kv: -kv[1][0])]
    rows.append({"what": "board", "points_2mm_grid_over_%.0f_mm" % STITCH_MM: far, "info": True})
    return res(len(miss), "%d fast / RF nets with points over %.1f mm from a ground via (sampled every %.1f mm; ball fields "
               "excepted); board grid: %d points over %.0f mm (reported; fill islands are DRC's isolated-copper check)" % (
                   len(miss), STITCH_FAST_MM, STITCH_STEP, far, STITCH_MM), rows, info=not cfg.get("gate_jlc_layout"))


def _in_poly(x, y, pts):
    inside = False
    n = len(pts)
    j = n - 1
    for i in range(n):
        xi, yi = pts[i]; xj, yj = pts[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-12) + xi:
            inside = not inside
        j = i
    return inside


def r_in5_split(N, G, cfg, pro=None):
    """Fast tracks (RF, DIFF, HS) on a signal layer crossing a zone edge of the split plane beside it (cfg split_planes,
    {signal layer: plane layer}; the ECP5: In5 over In4)."""
    sp = cfg.get("split_planes") or {}
    if not sp:
        return res(0, "no split plane named for this board (BOARDS split_planes)", [], info=True)
    of, classes, _ = net_classes(G, pro)
    fast = {"RF", "DIFF", "HS"}
    rows, have = [], False
    for sig, plane in sp.items():
        zs = sorted([z for z in G.d.get("zones", []) if "pts" in z and plane in z["layers"]], key=lambda z: -z.get("prio", 0))
        if not zs or sig not in G.layers:
            continue
        have = True
        def under(x, y):
            for z in zs:
                bb = z["bb"]
                if bb[0] <= x <= bb[2] and bb[1] <= y <= bb[3] and any(_in_poly(x, y, o) for o in z["pts"]):
                    return z["net"]
            return None
        for t in G.tracks:
            if t[5] != sig or not of or of.get(t[6]) not in fast:
                continue
            L = math.hypot(t[2] - t[0], t[3] - t[1])
            n = max(1, int(L / SPLIT_STEP))
            prev = under(t[0], t[1])
            for k in range(1, n + 1):
                x, y = t[0] + (t[2] - t[0]) * k / n, t[1] + (t[3] - t[1]) * k / n
                cur = under(x, y)
                if cur != prev:
                    rows.append({"what": t[6], "class": of.get(t[6]), "layer": sig, "plane": plane, "at": [round(x, 2), round(y, 2)],
                                 "from": prev or "(no copper)", "to": cur or "(no copper)"})
                prev = cur
    if not have:
        return res(0, "no zone outlines on %s in the dump (an old cache: rerun on a fresh dump), or no such layer" %
                   ", ".join(sp.values()), [], info=True)
    nets = {r["what"] for r in rows}
    return res(len(rows), "%d crossings of a split plane's zone edge by fast tracks (RF, DIFF, HS; %s), on %d nets" % (
        len(rows), ", ".join("%s under %s" % kv for kv in sp.items()), len(nets)), rows, info=not cfg.get("gate_jlc_layout"))


# JLCPCB: "Additional charges will apply when the via hole<0.3mm and the via diameter<=0.4mm"; "For multi-layer boards,
# if the via diameter>=0.45mm, the 0.2mm hole is also without an extra charge" (mfg/fab_notes.JLC_SAID, read 2026-12-01).
# The multilayer guide: aspect ratio 10:1 or less, annular ring 0.15 mm (its checklist); JLCPCB's own via, 0.3 hole in a
# 0.4-0.45 pad, has 0.05-0.075 mm, so the guide's figure is reported and JLCPCB's capability (RING_JLC) gated.
AR_MAX, RING_JLC, RING_GUIDE = 10.0, 0.05, 0.15


def r_drill_ar(N, G, cfg, pro=None):
    """Every via and plated hole: aspect ratio (board thickness / finished drill), annular ring, and the order's price
    steps (a hole under cfg min_hole; JLCPCB's small-via charge)."""
    th = cfg.get("thickness", 1.6)
    holes = [("via", v[2], v[0], v[1], v[3], v[4]) for v in G.vias]
    for p in G.pads:
        if p.get("drill", 0) > 0 and not p.get("np"):
            holes.append(("pad %s.%s" % (p["ref"], p["n"]), p["net"], p["xy"][0], p["xy"][1], min(p["size"]), p["drill"]))
    sizes = collections.Counter()
    rows, ar_bad, ring_bad, small, charge, guide = [], 0, 0, 0, 0, 0
    for what, net, x, y, dia, drill in holes:
        if drill <= 0:
            continue
        sizes["%.2f/%.2f" % (dia, drill)] += 1
        ar, ring = th / drill, (dia - drill) / 2
        bad = []
        if ar > AR_MAX + 1e-6:
            ar_bad += 1; bad.append("aspect %.1f:1" % ar)
        if ring < RING_JLC - 1e-6:
            ring_bad += 1; bad.append("ring %.3f" % ring)
        if cfg.get("min_hole") and drill < cfg["min_hole"] - 1e-6:
            small += 1; bad.append("hole %.2f under %.2f" % (drill, cfg["min_hole"]))
        if what == "via" and drill < 0.3 - 1e-6 and not (dia >= 0.45 - 1e-6 and drill >= 0.2 - 1e-6):
            charge += 1
        if ring < RING_GUIDE - 1e-6:
            guide += 1
        if bad and len(rows) < 400:
            rows.append({"what": what, "net": net, "at": [round(x, 2), round(y, 2)], "size": "%.2f/%.2f" % (dia, drill), "why": ", ".join(bad)})
    fails = ar_bad + ring_bad + small
    rows.append({"what": "sizes", "count": dict(sizes.most_common(8)), "info": True})
    return res(fails, "%d holes: %d over %.0f:1 (on %.3f mm), %d with a ring under %.2f mm, %d under the %.2f mm hole; "
               "reported: %d vias drawing JLCPCB's small-via charge, %d rings under the guide's %.2f mm" % (
                   len(holes), ar_bad, AR_MAX, th, ring_bad, RING_JLC, small, cfg.get("min_hole") or 0, charge, guide, RING_GUIDE),
               rows, len(holes), info=not cfg.get("gate_jlc_layout"))

RULES = [  # name, needs, function
    ("decap", "P", r_decap), ("choke_bypass", "N", r_choke_bypass), ("jack_dc", "N", r_jack_dc), ("r_power", "N", r_r_power),
    ("float_ctl", "N", r_float_ctl), ("bom", "N", r_bom), ("jack_spacing", "P", r_jack_spacing), ("fiducials", "P", r_fiducials),
    ("ep_vias", "C", r_ep_vias), ("via_in_pad", "C", r_via_in_pad), ("fast_via_gnd", "C", r_fast_via_gnd), ("fast_se_via", "C", r_fast_se_via),
    ("gnd_pad_via", "C", r_gnd_pad_via),
    ("via_size", "C", r_via_size), ("netclass", "C", r_netclass), ("launch_void", "C", r_launch_void), ("edge", "C", r_edge),
    ("layer_marks", "C", r_layer_marks), ("pair_planes", "C", r_pair_planes),
    ("spacing_3w", "C", r_spacing_3w), ("acid_trap", "C", r_acid_trap), ("stitch", "C", r_stitch), ("in5_split", "C", r_in5_split),
    ("drill_ar", "C", r_drill_ar),
]


def kicad_python():
    sys.path.insert(0, HERE)
    try:
        import kienv
        ap = kienv.launcher()
        if ap:
            return [ap, "python3.11"]
    except Exception:
        pass
    ap = os.path.expanduser("~/.local/kicad10/AppDir/AppRun")
    return [ap, "python3.11"] if os.path.exists(ap) else [sys.executable]


def cached_dump(args, cache):
    src = args[-2] if args[0] == "--dump-placement" else args[1]
    st = os.stat(src)
    tag = "v3-%s-%s-%d-%d" % (os.path.basename(os.path.dirname(os.path.abspath(src)))[:24], os.path.basename(src).split(".")[0][:24], int(st.st_mtime), st.st_size)
    if args[0] == "--dump-placement":
        src = args[1]; st = os.stat(src)
        tag = "pl-%s-%s-%d-%d" % (os.path.basename(args[2].rstrip("/")), os.path.basename(src).split(".")[0][:24], int(st.st_mtime), st.st_size)
    dst = os.path.join(cache, tag + ".json.gz")
    if not os.path.exists(dst):
        os.makedirs(cache, exist_ok=True)
        cmd = kicad_python() + [os.path.abspath(__file__)] + args + [dst]
        pr = subprocess.run(cmd, capture_output=True, text=True)
        if pr.returncode or not os.path.exists(dst):
            raise SystemExit("rules_check: the dump failed (%s)\n%s" % (" ".join(cmd), (pr.stdout + pr.stderr)[-1500:]))
    return json.load(gzip.open(dst, "rt")), dst


def main(argv):
    if argv and argv[0] == "--dump-board":
        return dump_board(argv[1], argv[2])
    if argv and argv[0] == "--dump-placement":
        return dump_placement(argv[1], argv[2], argv[3])
    if "--list" in argv or not argv:
        print(__doc__); return 0
    opt = lambda k, d=None: argv[argv.index(k) + 1] if k in argv else d
    flags = {"--only", "--skip", "--json", "--name", "--netlist", "--placement", "--hw", "--cache", "--dump"}
    pos = [a for i, a in enumerate(argv) if not a.startswith("-") and (i == 0 or argv[i - 1] not in flags)]
    board = pos[0] if pos else None
    pl, hw = opt("--placement"), opt("--hw")
    name = opt("--name") or next((n for n in BOARDS if n in os.path.abspath(board or pl or opt("--netlist") or ROOT)), None) or next(
        (n for n in BOARDS if n in ROOT), "DroneChirp-ECP5")
    cfg = BOARDS[name]
    cache = opt("--cache", os.path.join(ROOT, "build", "audit", "cache"))
    G = None
    if opt("--dump"):
        G = Geo(json.load(gzip.open(opt("--dump"), "rt")))
    elif board:
        d, where = cached_dump(["--dump-board", board], cache); G = Geo(d)
    elif pl:
        if not hw:
            raise SystemExit("--placement needs --hw FROZEN_DIR (its netlist.net and lib/)")
        d, where = cached_dump(["--dump-placement", pl, hw], cache); G = Geo(d)
    netlist = opt("--netlist") or (os.path.join(hw, "netlist.net") if hw else os.path.join(ROOT, cfg["netlist"]))
    N = Net(netlist, cfg) if os.path.exists(netlist) else None
    have = "N" + ("P" if G else "") + ("C" if G and G.kind == "board" else "")
    if G and G.kind == "x":
        have = "NPC"
    only = set((opt("--only") or "").split(",")) - {""}
    skip = set((opt("--skip") or "").split(",")) - {""}
    pro = dru = None
    src = board or (G.d.get("src") if G else None)
    if src and src.endswith(".kicad_pcb"):
        pro, dru = src[:-10] + ".kicad_pro", src[:-10] + ".kicad_dru"
    print("rules_check: %s  %s%s  netlist %s" % (name, "board " + os.path.relpath(src) if G and G.kind == "board" else "placement " + os.path.relpath(pl) if pl else "netlist only",
                                                   "" if not G else " (%d parts, %d vias, %d tracks)" % (len(G.fps), len(G.vias), len(G.tracks)),
                                                   os.path.relpath(netlist) if N else "MISSING"))
    out, bad = {}, 0
    verbose = "-v" in argv
    for rname, needs, fn in RULES:
        if (only and rname not in only) or rname in skip:
            continue
        if needs not in have and not (needs == "N" and N):
            print("%-13s skipped: needs %s" % (rname, {"P": "placed pads", "C": "copper (a board file)", "N": "a netlist"}[needs])); continue
        if N is None and rname not in ("jack_spacing", "fiducials", "ep_vias", "via_in_pad", "gnd_pad_via", "launch_void", "edge", "layer_marks"):
            print("%-13s skipped: no netlist" % rname); continue
        if rname == "pair_planes" and "pair_planes" not in only:
            print("%-13s not run by default (minutes): --only pair_planes" % rname); continue
        kw = {}
        if rname in ("netclass",):
            kw = {"pro": pro, "dru": dru}
        if rname in ("fast_via_gnd", "fast_se_via", "via_size", "spacing_3w", "acid_trap", "stitch", "in5_split", "drill_ar"):
            kw = {"pro": pro}
        if rname == "pair_planes":
            kw = {"board": board, "name": name}
        r = fn(N, G if needs != "N" or rname == "choke_bypass" else None, cfg, **kw) if rname != "choke_bypass" else fn(N, G, cfg)
        out[rname] = r
        gated = rname in GATED and r["status"] == "FAIL"
        bad += 1 if gated else 0
        print("%-13s %-4s %s" % (rname, r["status"] if r["status"] != "info" else "note", r["summary"]))
        show = r["rows"] if verbose else [x for x in r["rows"] if not x.get("info")][:12]
        for x in show:
            print("      " + "  ".join("%s=%s" % (k, json.dumps(v) if isinstance(v, (list, dict)) else v) for k, v in x.items() if k not in ("info",) and v not in ("", None, False))[:230])
        if not verbose and len(r["rows"]) > len(show):
            print("      ... %d more rows (-v, or --json)" % (len(r["rows"]) - len(show)))
    if opt("--json"):
        json.dump({"board": name, "src": src or pl, "netlist": netlist, "rules": out}, open(opt("--json"), "w"), indent=1)
    print("rules_check: %d gated rule(s) failing%s" % (bad, "" if "--gate" in argv else " (reported; --gate makes this the exit code)"))
    return 1 if bad and "--gate" in argv else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
