#!/usr/bin/env python3
"""DroneChirp-TXR (the pod) mech: every part's envelope on the board, and each connector's mating envelope.
(Ported from DroneChirp-ECP5's mech/parts.py by the mech agent, 2026-11-26; the tables carry both boards' parts.)

Read from the placement (build/placement.json by default, or $MECH_PLACEMENT), the netlist
(hardware/checks/netlist.net: ref -> footprint), the footprints (hardware/lib/DroneChirp.pretty) and their 3D models
(hardware/lib/DroneChirp.3dshapes).  A part is a list of boxes, one per solid of its model:
  - STEP models: each solid's bounding box, from FreeCAD (cached in mech/model_boxes.json; `--models` remakes it);
  - VRML models: each Shape's bounding box (KiCad's VRML unit is 2.54 mm); gen/library.py's stand-in boxes likewise;
  - parts with no model, or a model that misplaces them: HEIGHTS / SOLIDS below, from their data sheets.
A connector's mating envelope (MATE) is the plug, lid or tool that must reach it with the cover on.

Frame (gen/outline.py's): mm; x across the board (0-80), y down its length (0 at the SYZYGY tongue's end, the body
from y 12, L = 155.5 at the jacks' edge); z up from the board's top face (its bottom face at z = -T).  A footprint's own
frame (u, v) is KiCad's: v down; its model's Y is -v.  Rotation is KiCad's (counter-clockwise on screen).

    python3 mech/parts.py                  # list the connectors and the tall parts
    python3 mech/parts.py --models         # remake mech/model_boxes.json (needs freecadcmd)
"""
import json
import math
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get("MECH_ROOT") or os.path.dirname(HERE)      # the repo (MECH_ROOT: run from elsewhere)
sys.path.insert(0, os.path.join(ROOT, "gen"))
import outline as O  # noqa: E402

PLACEMENT = os.environ.get("MECH_PLACEMENT", os.path.join(ROOT, "build", "placement.json"))
NETLIST = os.path.join(ROOT, "hardware", "checks", "netlist.net")
PRETTY = os.path.join(ROOT, "hardware", "lib", "DroneChirp.pretty")
SHAPES = os.path.join(ROOT, "hardware", "lib", "DroneChirp.3dshapes")
MODEL_BOXES = os.path.join(HERE, "model_boxes.json")
T = 1.6                                      # the board (JLC06161H-7628, 1.6 mm)


# ---- s-expressions ---------------------------------------------------------------------------------------------------
def sexp(text):
    toks = re.findall(r'\(|\)|"(?:[^"\\]|\\.)*"|[^\s()]+', text)
    stack = [[]]
    for t in toks:
        if t == "(":
            stack.append([])
        elif t == ")":
            x = stack.pop()
            stack[-1].append(x)
        else:
            stack[-1].append(t[1:-1] if t.startswith('"') else t)
    return stack[0][0]


def _kids(node, name):
    return [c for c in node if isinstance(c, list) and c and c[0] == name]


def _kid(node, name):
    k = _kids(node, name)
    return k[0] if k else None


# ---- footprints --------------------------------------------------------------------------------------------------------
_FP = {}


def footprint(name):
    """Pads, the F.Fab / F.CrtYd bounding boxes (u0, v0, u1, v1) and the model of a footprint in the project library."""
    if name in _FP:
        return _FP[name]
    fp = sexp(open(os.path.join(PRETTY, name + ".kicad_mod"), encoding="utf-8").read())
    boxes, pads, models = {}, [], []
    for c in fp:
        if not isinstance(c, list):
            continue
        if c[0] == "pad":
            at, sz = _kid(c, "at"), _kid(c, "size")
            pads.append((c[1], c[2], float(at[1]), float(at[2]), float(sz[1]), float(sz[2])))
        elif c[0] in ("fp_line", "fp_rect", "fp_circle", "fp_poly"):
            layer = _kid(c, "layer")[1]
            if c[0] == "fp_poly":
                pts = [(float(p[1]), float(p[2])) for p in _kid(c, "pts") if p[0] == "xy"]
            elif c[0] == "fp_circle":
                cx, cy = float(_kid(c, "center")[1]), float(_kid(c, "center")[2])
                ex, ey = float(_kid(c, "end")[1]), float(_kid(c, "end")[2])
                r = math.hypot(ex - cx, ey - cy)
                pts = [(cx - r, cy - r), (cx + r, cy + r)]
            else:
                s, e = _kid(c, "start"), _kid(c, "end")
                pts = [(float(s[1]), float(s[2])), (float(e[1]), float(e[2]))]
            b = boxes.setdefault(layer, [1e9, 1e9, -1e9, -1e9])
            for u, v in pts:
                b[0], b[1], b[2], b[3] = min(b[0], u), min(b[1], v), max(b[2], u), max(b[3], v)
        elif c[0] == "model":
            models.append(os.path.basename(c[1]))
    _FP[name] = dict(name=name, pads=pads, fab=boxes.get("F.Fab"), crtyd=boxes.get("F.CrtYd"), models=models)
    return _FP[name]


# ---- 3D models -----------------------------------------------------------------------------------------------------------
def _wrl_boxes(path):
    """Each Shape's bounding box in a VRML file, in mm (model frame: X, Y up, Z up)."""
    t = open(path, encoding="utf-8", errors="replace").read()
    out = []
    for m in re.finditer(r"translation\s+([-\d.e]+)\s+([-\d.e]+)\s+([-\d.e]+).*?Box\s*\{\s*size\s+([-\d.e]+)\s+([-\d.e]+)\s+([-\d.e]+)",
                         t, re.S):
        tx, ty, tz, sx, sy, sz = (float(v) * 2.54 for v in m.groups())
        out.append([tx - sx / 2, ty - sy / 2, tz - sz / 2, tx + sx / 2, ty + sy / 2, tz + sz / 2])
    for blk in re.findall(r"point\s*\[([^\]]*)\]", t):
        nums = [float(v) * 2.54 for v in re.findall(r"-?\d+\.?\d*(?:[eE]-?\d+)?", blk)]
        p = [nums[i:i + 3] for i in range(0, len(nums) - 2, 3)]
        if p:
            xs, ys, zs = zip(*p)
            out.append([min(xs), min(ys), min(zs), max(xs), max(ys), max(zs)])
    return out


_FC_SCRIPT = r'''
import glob, json, os, sys
import Part
d, out = sys.argv[-2], sys.argv[-1]
res = {}
for f in sorted(glob.glob(os.path.join(d, "*.step")) + glob.glob(os.path.join(d, "*.stp"))):
    s = Part.Shape(); s.read(f)
    sol = s.Solids or [s]
    res[os.path.basename(f)] = [[round(v, 4) for v in (b.XMin, b.YMin, b.ZMin, b.XMax, b.YMax, b.ZMax)]
                                for b in (x.BoundBox for x in sol)]
json.dump(res, open(out, "w"), indent=0, sort_keys=True)
'''


def remake_model_boxes():
    script = os.path.join(HERE, ".fc_boxes.py")
    open(script, "w").write(_FC_SCRIPT)
    try:
        subprocess.run(["freecadcmd", script, SHAPES, MODEL_BOXES], check=True, capture_output=True, timeout=900)
    finally:
        os.remove(script)


_MB = None


def model_boxes(model):
    """Boxes (model frame) of a model file named in a footprint, or None if the library has no such file."""
    global _MB
    path = os.path.join(SHAPES, model)
    if model.lower().endswith(".wrl"):
        return _wrl_boxes(path) if os.path.exists(path) else None
    if _MB is None:
        if not os.path.exists(MODEL_BOXES):
            remake_model_boxes()
        _MB = json.load(open(MODEL_BOXES))
    return _MB.get(model)


# ---- parts with no model, or one that misplaces them (footprint frame u, v; z up from the part's own board face) -------
# height above the board, over the footprint's F.Fab box (its courtyard if it has no Fab), from the data sheet
HEIGHTS = {
    "Balun_MACOM_ETC1-1-13": (2.95, "MACOM ETC1-1-13 outline: 2.75 +-0.2"),
    "Harwin_S03-15100300_Ring0.6mm": (3.15, "Harwin S03-15100300 can, 3.15 mm (gen/outline.py FRAMES)"),
    "Harwin_S0911-46R": (1.0, "Harwin S0911-46R clip, under the can"),
    "MiniCircuits_GE0805C_PL-429": (1.0, "Mini-Circuits LFCG, GE0805C case, 0.94 max"),
    "MiniCircuits_JV1210C_PL-307": (1.0, "Mini-Circuits LFCV, JV1210C case"),
    "Murata_SAW_1109-5_1.1x0.9mm": (0.6, "Murata SAW 1109 package, 0.5 max"),
    "RF360_SMD1713-10P_1.7x1.3mm": (0.6, "RF360 B8666 SMD1713, 0.53 max"),
    "pSemi_LGA-32_5x5mm_P0.5mm_EP3.08x3.08mm": (1.0, "PE42540 LGA-32, 0.85 max"),
    "Texas_RJR0014A_VQFN-HR-14_4x3.5mm": (1.0, "TI RJR0014A, 1.0 max"),
    "Texas_RKS0020A_VQFN-20-1EP_2.5x4.5mm_P0.5mm_EP1x3mm": (1.0, "TI RKS0020A, 1.0 max"),
    "TMP117_WSON-6_2x2mm_P0.65mm_NoEP": (0.8, "TI DRV WSON-6, 0.8 max"),
    "microSD_Hirose_DM3CS-SF": (1.83, "Hirose DM3CS-SF drawing: 1.83 (lid closed)"),
    "MountingHole_3.2mm_M3_Pad_Via": (0.0, "a hole"),
    "TestPoint_Pad_D1.5mm": (0.0, "a pad"),
    "Tag-Connect_TC2030-IDC-NL_2x03_P1.27mm_Vertical": (0.0, "pads only"),
    "Fiducial_1mm_Mask2mm": (0.0, "a pad"),
    "Stub_4.97GHz": (0.0, "copper"), "Stub_6.82GHz": (0.0, "copper"), "Stub_8.18GHz": (0.0, "copper"),
    # the pod's own
    "MMCX_Samtec_MMCX-J-P-H-ST-SM1_Vertical": (3.45, "Samtec MMCX-J-P-X-ST-SM1 drawing: 3.45 tall, on its 3.95 mm land"),
    "Stub_4.4GHz": (0.0, "copper"), "Stub_5.1GHz": (0.0, "copper"), "Stub_5.9GHz": (0.0, "copper"),
    "Stub_7.2GHz": (0.0, "copper"), "TestPoint_Pad_D1.0mm": (0.0, "a pad"), "MountingHole_2.2mm_M2_Pad_Via": (0.0, "a hole"),
    "WQFN-16-1EP_3x3mm_P0.5mm_EP1.75x1.75mm": (0.8, "WQFN-16, 0.8 max"),
}


def _b(u0, v0, z0, u1, v1, z1):
    return [min(u0, u1), min(v0, v1), min(z0, z1), max(u0, u1), max(v0, v1), max(z0, z1)]


def _round(r, c1, c2, a0, a1, axis):
    """A cylinder of radius r (axis "z" through (u, v) = (c1, c2), or "u" through (v, z) = (c1, c2); from a0 to a1
    along it) as three boxes that cover it: (r, 0.6 r), (0.6 r, r) and (0.8 r, 0.8 r) half sizes.  The union stands
    at most 0.13 r outside the circle, so a check against it errs safe by that, not by the square's 0.41 r."""
    out = []
    for p, q in ((1.0, 0.6), (0.6, 1.0), (0.8, 0.8)):
        if axis == "z":
            out.append(_b(c1 - p * r, c2 - q * r, a0, c1 + p * r, c2 + q * r, a1))
        else:
            out.append(_b(a0, c1 - p * r, c2 - q * r, a1, c1 + p * r, c2 + q * r))
    return out


# explicit solids (u0, v0, z0, u1, v1, z1), footprint frame, where the model's boxes are wrong or too coarse
SOLIDS = {
    # BWSMA-KWE-Z001 (its EasyEDA model, read Shape by Shape; the centre pin's L-shaped bbox split in two): four legs
    # and the centre pin through the board, a 4.2 mm pedestal to z 3.5, the 6 mm body to 9.5, the 1/4-36 thread
    # (r 3.15) on the axis at z 6.5 from u 1.5 to 11.5 (4.5 mm past the board edge at u = 7.0)
    "SMA_BWSMA-KWE-Z001": [_b(-3.0, -3.0, -3.5, 3.0, 3.0, 0.0), _b(-2.1, -2.1, 0.0, 2.1, 2.1, 3.5),
                           _b(-3.0, -3.0, 3.5, 3.0, 3.0, 9.5), _b(1.5, -3.15, 3.35, 11.5, 3.15, 9.65)],
    # AMASS XT30PW-M30 (data sheet: 9.9 x 9.0 housing, 5.2 tall, 3.0 mm tails); gen/library.py's stand-in box is
    # centred on pad 1, 8.6 mm off: the housing is the F.Fab box, its mating face at v = -13.1, the tails at v = 0
    "AMASS_XT30PW-M_1x02_P2.50mm_Horizontal": [_b(-7.45, -13.1, 0.0, 2.45, -4.1, 5.2),       # housing
                                               _b(-8.15, -11.0, 0.0, 3.15, -9.0, 5.2),       # ears
                                               _b(-6.0, -4.1, -1.4, 1.0, 1.0, 3.6)],         # pins to the tails
    # Hanrun HR911130A (data sheet p. 2: A 21.30, B 16.04, C 13.50; pins 3.05 min below): the F.Fab box
    "RJ45_Hanrun_HR911130A": [_b(-8.05, -10.92, 0.0, 8.05, 10.5, 13.5), _b(-8.0, -5.5, -3.05, 8.0, 9.5, 0.0)],
}

# ---- what must reach each connector with the cover on (footprint frame; z from the part's board face) ------------------
#   kind "plug": the mating plug, as far as it stands from the board (a fail if the cover touches it);
#   kind "tool": a hand, a probe or a lid that needs the cover open over it (also a fail)
#   each a list of boxes; a round one (a plug's sleeve or nut, a pen) as _round()'s three
MATE = {
    # the plug's coupling nut, 8 mm AF (9.24 across corners, r 4.62), on the axis (z 6.5), from 2 mm behind the
    # board edge (u 5.0: the nut's back face is about 5.6 mm behind the jack's reference plane at u 11.5) out to the
    # cable's boot (u 35)
    "SMA_BWSMA-KWE-Z001": [("plug", "SMA plug, 8 mm hex nut", _round(4.62, 0.0, 6.5, 5.0, 35.0, "u"))],
    # a straight MMCX plug (sleeve OD 4.2 max) over the jack, and its cable straight up
    "MMCX_BWMMCX-KE_Vertical": [("plug", "straight MMCX plug", _round(2.1, 0.0, 0.0, 1.5, 30.0, "z"))],
    "MMCX_Samtec_MMCX-J-P-H-ST-SM1_Vertical": [("plug", "straight MMCX plug", _round(2.1, 0.0, 0.0, 1.0, 30.0, "z"))],
    # JST GHR-06V-S (9.25 x 4.25 envelope) in the mouth (the MP side, v = +2.45), 12 mm out with its wires
    "JST_GH_SM06B-GHS-TB_1x06-1MP_P1.25mm_Horizontal": [("plug", "GHR-06V-S plug", [_b(-4.75, 2.45, 0.0, 4.75, 14.45, 4.25)])],
    # XT30U-F on the drone's lead, the male's cross-section +0.3, 16 mm out from the mating face
    "AMASS_XT30PW-M_1x02_P2.50mm_Horizontal": [("plug", "XT30U-F plug", [_b(-7.75, -29.1, 0.0, 2.75, -13.1, 5.5)])],
    # a USB-C plug's overmold at the spec's maximum (12.35 x 6.5) on the receptacle's axis (z 1.655), 25 mm out
    "USB_C_Receptacle_GCT_USB4105-xx-A_16P_TopMnt_Horizontal": [
        ("plug", "USB-C plug overmold (spec max)", [_b(-6.18, 3.67, 1.655 - 3.25, 6.18, 28.67, 1.655 + 3.25)])],
    # an 8P8C plug with its boot, inside the jack's face less 1 mm a side, 30 mm out from the mouth (v = -10.92)
    "RJ45_Hanrun_HR911130A": [("plug", "8P8C plug and boot", [_b(-7.0, -40.92, 0.5, 7.0, -10.92, 12.5)])],
    # the lid open past 90 degrees about its hinge (v = -7.05, z 1.8; 14.1 long), and the card going into it
    "microSD_Hirose_DM3CS-SF": [("tool", "hinged lid open, card in", [_b(-6.9, -7.05 - 2.45, 0.0, 6.9, 7.05, 35.0)])],
    # the TC2030-IDC-NL plug held square on the pads
    "Tag-Connect_TC2030-IDC-NL_2x03_P1.27mm_Vertical": [("tool", "TC2030-IDC-NL plug", [_b(-5.0, -2.6, 0.0, 5.0, 2.6, 40.0)])],
    # a fingertip or a pen on the actuator
    "SW_Push_1P1T_XKB_TS-1187A": [("tool", "pen on the actuator", _round(1.5, 0.0, 0.0, 1.5, 30.0, "z"))],
}
CONNECTOR_FPS = set(MATE)


# ---- the board ------------------------------------------------------------------------------------------------------------
def netlist():
    t = open(NETLIST, encoding="utf-8").read()
    comps = re.findall(r'\(comp\s+\(ref "([^"]+)"\)\s+\(value "([^"]*)"\)\s+\(footprint "([^"]*)"\)', t)
    return {r: (v, f.split(":")[-1]) for r, v, f in comps}


def placement(path=None):
    d = json.load(open(path or PLACEMENT))
    return d.get("place", d)


def to_board(box, x0, y0, rot, side):
    """A box in a footprint's frame (u, v, z up from its own face) -> the board's frame, as an axis-aligned box."""
    u0, v0, z0, u1, v1, z1 = box
    c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    xs, ys = [], []
    for u in (u0, u1):
        for v in (v0, v1):
            uu = -u if side == "B" else u
            xs.append(x0 + uu * c + v * s)
            ys.append(y0 - uu * s + v * c)
    if side == "B":
        za, zb = -T - z1, -T - z0
    else:
        za, zb = z0, z1
    r = lambda a: round(a, 4)
    return [r(min(xs)), r(min(ys)), r(za), r(max(xs)), r(max(ys)), r(zb)]


def local_solids(fpname):
    """The part's solids in its footprint frame, and where they came from."""
    if fpname in SOLIDS:
        return SOLIDS[fpname], "data sheet (mech/parts.py SOLIDS)"
    fp = footprint(fpname)
    for m in fp["models"]:
        bx = model_boxes(m)
        if bx:
            # model frame Y is up: footprint v = -Y
            return [_b(b[0], -b[4], b[2], b[3], -b[1], b[5]) for b in bx], m
    if fpname in HEIGHTS:
        h, src = HEIGHTS[fpname]
        bb = fp["fab"] or fp["crtyd"]
        if h <= 0 or bb is None:
            return [], src
        return [_b(bb[0], bb[1], 0.0, bb[2], bb[3], h)], src
    raise SystemExit("mech/parts.py: no model and no height for footprint %s" % fpname)


def parts(path=None):
    """Every placed part: {ref: dict(value, fp, x, y, rot, side, boxes [board frame], src, height, mate [(kind, what, box)])}."""
    net, pl = netlist(), placement(path)
    out = {}
    for ref, v in pl.items():
        x, y, rot, side = v[:4]
        value, fpname = net[ref]
        loc, src = local_solids(fpname)
        boxes = [to_board(b, x, y, rot, side) for b in loc]
        if side == "B":
            h = max([-T - b[2] for b in boxes], default=0.0)
        else:
            h = max([b[5] for b in boxes], default=0.0)
        mate = [(k, w, [to_board(b, x, y, rot, side) for b in bl]) for k, w, bl in MATE.get(fpname, [])]
        out[ref] = dict(ref=ref, value=value, fp=fpname, x=x, y=y, rot=rot, side=side, boxes=boxes, src=src,
                        height=round(h, 3), mate=mate)
    return out


def edge_of(p):
    """Which board edge a connector's plug leaves by ('top', 'bottom' y L, 'left' x 0, 'right' x W), or 'roof' / 'floor'."""
    if not p["mate"]:
        return None
    bl = p["mate"][0][2]
    b = [min(x[i] for x in bl) for i in range(3)] + [max(x[i] for x in bl) for i in range(3, 6)]
    if b[5] >= 25.0:
        return "roof"
    if b[2] <= -25.0:
        return "floor"
    cx, cy = (b[0] + b[3]) / 2, (b[1] + b[4]) / 2
    d = {"left": cx - 0.0, "right": O.W - cx, "top": cy - getattr(O, "DIG_Y0", 0.0), "bottom": O.L - cy}
    return min(d, key=d.get)


if __name__ == "__main__":
    if "--models" in sys.argv:
        remake_model_boxes()
        print("wrote", MODEL_BOXES)
        sys.exit(0)
    P = parts()
    print("placement %s: %d parts" % (os.path.relpath(PLACEMENT, ROOT), len(P)))
    for r, p in sorted(P.items(), key=lambda kv: (kv[1]["fp"], kv[0])):
        if p["mate"] or p["height"] >= 2.0:
            print("%-7s %-24s %s %6.2f %7.2f %4.0f h %5.2f %-6s %s" % (r, p["value"][:24], p["side"], p["x"], p["y"], p["rot"],
                                                                p["height"], edge_of(p) or "", p["fp"][:40]))
