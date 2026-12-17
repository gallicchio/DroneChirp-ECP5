#!/usr/bin/env python3
"""launch_sma.py - the BWSMA-KWE-Z001 launch (both boards' SMAs) in openEMS, DC-12 GHz, on JLC06161H-7628.

Shared by both boards (sim/em_lib; docs/SIMULATION_PLAN.md section 1.2).  After CostasLink-PYNQ-Z2's
sim/launch/launch_cl.py (the SyzygyRadioDrivers study's model, validated there against two VNA'd test boards),
re-built for the six-layer stack and this project's line:

* the connector as the footprint has it (gen/vendored SMA-TH_BWSMA-KWE-Z001, read off the boards by board_geom):
  centre pin 0.9 mm in a 1.3 mm plated hole with a 2.0 mm pad on F.Cu and B.Cu only, four 0.9 mm square legs in
  1.6 mm holes (2.2 mm pads, every layer) at (+-2.55, +-2.55); 1.9 mm of pin and legs below the 1.6 mm board, a solder
  cone on the B.Cu pad.  The jack's right-angle body is the maker's: the pin is fed from above by a vertical 50 ohm
  PTFE coax (1.27 / 4.1 mm), as in the study;
* the stack from xsec.STACK (F.Cu 35 um thick, the planes as sheets), the dielectrics at their 6 GHz permittivity
  (xsec.ds_eps: prepreg 4.30, core 4.26) and lossless (the line library carries the loss), solder mask (3.8) in the
  top copper's gaps and 15 um over it;
* the line: 0.29 mm CPWG, 0.25 mm gaps, the fence (0.45 mm vias at +-0.845 mm from 2.575 mm off the pin, every
  1.2 mm) as gen/routes lays it;
* gnd_vias (S6, 2026-12-16): more ground vias at given (x, y), as a board lays them round its jack (RC3's GNSS launches);
* the knobs: the void radius on each layer (r_void: {"In1.Cu": 2.2, ...}; None = no copper on that layer within the
  model, the pod's In3/In4 at its SMA end), the F.Cu clearance radius round the pad (r_f, 1.9 = LAUNCH_CLEAR 0.9 +
  the 1.0 mm pad), a keyhole (the void extended along the line: key_len from the pin's centre, key_hw half-width, on
  key_layers), the line's width over the keyhole (neck_w, neck_len from the pad's edge).

Ports: 1, the coax, its plane at the board's top face; 2, a line port on the CPWG, its plane at the pad's edge
(x = 1.0 mm from the pin) after de-embedding with the port's own measured line.  S-parameters to 50 ohm at both
planes; S11 is also given with port 2 terminated in the line's own impedance (the launch's own reflection).

    EM_SCRATCH=/tmp/em ~/.local/micromamba/envs/em/bin/python sim/em_lib/launch_sma.py run NAME [--set k=v ...]
    ~/.local/micromamba/envs/em/bin/python sim/em_lib/launch_sma.py show [NAME ...]
"""
import argparse
import json
import os
import shutil
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import xsec  # noqa: E402

OUT = os.path.join(HERE, "data", "launch_sma")
UNIT = 1e-3
EPS0, C0 = xsec.EPS0, xsec.C0
NPML = 8

# ---- the stack, z up with 0 at B.Cu's outer face (xsec.Section's frame)
_S = xsec.Section(mask=False)
Z = {k: v for k, v in _S.z.items()}                   # (z_bottom, z_top) of every layer
ZF0, ZF1 = Z["F.Cu"]                                  # F.Cu's copper, 35 um
ZB0, ZB1 = Z["B.Cu"]
# each inner plane as a sheet on its face toward the thinner (prepreg) side, so the F-In1 and In2-In3 prepregs keep
# their thickness; the cores grow by the 15 um copper (negligible)
ZPL = {"In1.Cu": Z["In1.Cu"][1], "In2.Cu": Z["In2.Cu"][0], "In3.Cu": Z["In3.Cu"][1], "In4.Cu": Z["In4.Cu"][0]}
ZPL["B.Cu"] = ZB1                                     # B.Cu as a sheet on the laminate's face
F_ER = 6e9
ER = {k: float(xsec.ds_eps(F_ER, m["er"], m["tand"], m["f_ref"]).real) for k, m in xsec.MATERIALS.items()}
SLABS = [(ZPL["In1.Cu"], ZF0, "prepreg"), (ZPL["In2.Cu"], ZPL["In1.Cu"], "core"),
         (ZPL["In3.Cu"], ZPL["In2.Cu"], "prepreg"), (ZPL["In4.Cu"], ZPL["In3.Cu"], "core"),
         (ZB1, ZPL["In4.Cu"], "prepreg")]
# the inner copper sheets lie inside the slabs' boundaries: give each plane's void the mean of its two neighbours
PLANE_ER = {"In1.Cu": (ER["prepreg"] + ER["core"]) / 2, "In2.Cu": (ER["prepreg"] + ER["core"]) / 2,
            "In3.Cu": (ER["prepreg"] + ER["core"]) / 2, "In4.Cu": (ER["prepreg"] + ER["core"]) / 2,
            "B.Cu": (ER["prepreg"] + 1.0) / 2}
MASK_T = 0.015
FLANGE_RELIEF = 0.10                 # mm: the body's relief over the line, as launch_cl.py
STACK6 = "JLC06161H-7628"
STACK_NAME = STACK6                  # the stack the module's planes are set for (set_stack)
INNER = ["In1.Cu", "In2.Cu", "In3.Cu", "In4.Cu"]


def geometry(name):
    """(Z, ZPL, SLABS, PLANE_ER, INNER) for any stacks.py stack, by the rules above: each inner copper a sheet on its
    face toward the prepreg (its etched face, stacks.py's "up"/"down"), each dielectric a slab between the sheets, B.Cu
    a sheet on the laminate's face.  For JLC06161H-7628 it gives the module's own numbers (S4 checked)."""
    import stacks
    S = xsec.Section(mask=False, stack=stacks.xsec_stack(name))
    z = {k: v for k, v in S.z.items()}
    lays = stacks.STACKS[name]["layers"]
    face = {l[0]: l[4] for l in lays if l[1] == "cu"}
    inner = stacks.copper(name)[1:-1]
    zpl = {l: (z[l][1] if face[l] == "up" else z[l][0]) for l in inner}
    zpl["B.Cu"] = z["B.Cu"][1]
    slabs = []
    for i, (nm, kind, t, m, f) in enumerate(lays):
        if kind != "d":
            continue
        a, b = lays[i - 1][0], lays[i + 1][0]
        slabs.append((z["B.Cu"][1] if b == "B.Cu" else zpl[b], z["F.Cu"][0] if a == "F.Cu" else zpl[a], m))
    per = {l: (ER["prepreg"] + ER["core"]) / 2 for l in inner}
    per["B.Cu"] = (ER["prepreg"] + 1.0) / 2
    return z, zpl, slabs, per, inner


def set_stack(name):
    """Model the launch on another stack (P31: the ECP5 board on JLC08161H-7628).  Its results go to
    data/launch_sma/<name>/; JLC06161H-7628's stay in data/launch_sma/."""
    global Z, ZF0, ZF1, ZB0, ZB1, ZPL, SLABS, PLANE_ER, INNER, STACK_NAME, OUT
    if name == STACK_NAME:
        return
    Z, ZPL, SLABS, PLANE_ER, INNER = geometry(name)
    ZF0, ZF1 = Z["F.Cu"]
    ZB0, ZB1 = Z["B.Cu"]
    STACK_NAME = name
    OUT = os.path.join(HERE, "data", "launch_sma") if name == STACK6 else os.path.join(HERE, "data", "launch_sma", name)

SMA = dict(drill=1.3, pad_od=2.0, leg_xy=2.55, leg_drill=1.6, leg_pad=2.2)
PIN = dict(d=0.9, below=1.9, leg_w=0.9)
COAX = dict(d_i=1.27, d_o=4.10, er=2.05)
LINE = dict(w=0.29, gap=0.25, fence_y=0.845, fence_x0=2.575, fence_pitch=1.2, via_d=0.45)

DEFAULT = dict(r_void={"In1.Cu": 2.2, "In2.Cu": 2.2, "In3.Cu": None, "In4.Cu": None, "B.Cu": 2.2},
               r_f=1.9, key_len=0.0, key_hw=0.0, key_layers=("In1.Cu", "In2.Cu"), neck_w=None, neck_len=0.0,
               pin_below=PIN["below"], legs_below=PIN["below"], solder_h=0.4, legs=True, fence=True, mask=True,
               b_pad=True, coax_len=5.0, x_hi=9.0, win=5.0, res_fine=0.05, res_line=0.04, res_mid=0.15, res_far=0.4, nz_pp=4,
               nz_core=6)
PRESETS = {
    # the pod's J201/J301 as built: In3/In4 empty at the SMA end
    "pod_built": {},
    # the ECP5 board's J201/J301 as built: In3/In4 ground, voided 2.2
    "ecp5_built": dict(r_void={"In1.Cu": 2.2, "In2.Cu": 2.2, "In3.Cu": 2.2, "In4.Cu": 2.2, "B.Cu": 2.2}),
    # the GNSS SMAs (J701/J801) on the pod as built: no voids (planes 0.2 mm off the 1.3 mm hole), the pour 0.2 mm
    # off the pad; In4 empty
    "pod_gnss_built": dict(r_void={"In1.Cu": 0.85, "In2.Cu": 0.85, "In3.Cu": 0.85, "In4.Cu": None, "B.Cu": 1.2},
                           r_f=1.2, fence=False),
    "ecp5_gnss_built": dict(r_void={"In1.Cu": 0.85, "In2.Cu": 0.85, "In3.Cu": 0.85, "In4.Cu": 0.85, "B.Cu": 1.1},
                            r_f=1.1, fence=False),
    # JLC08161H-7628 (P31, the ECP5 board; S4): every inner layer and B.Cu voided 2.2 mm (gen/rf_launch.LAUNCH_R on
    # every plane the pin passes), F.Cu 1.9 mm; the transmit jacks with the line's fence, the GNSS jacks without
    "e8_out": dict(r_void={"In%d.Cu" % k: 2.2 for k in range(1, 7)} | {"B.Cu": 2.2}),
    "e8_gnss": dict(r_void={"In%d.Cu" % k: 2.2 for k in range(1, 7)} | {"B.Cu": 2.2}, fence=False),
    # the jacks with no voids (the planes 0.2 mm off the 1.3 mm hole), for the record
    "e8_gnss_novoid": dict(r_void={"In%d.Cu" % k: 0.85 for k in range(1, 7)} | {"B.Cu": 1.1}, r_f=1.1, fence=False),
    # the BWMMCX-KE test jacks (gen/footprints.mmcx: pin pad 1.52 on a 0.92 drill, legs 1.6 on 1.1 at +-1.25), as
    # Layout agent 9's 8-layer A/B board has them: the pin's 1.52 mm pad on every layer (remove_unused_layers no) and
    # every plane and pour 0.86 mm from the centre (0.10 mm off the pad; no launch void: LAUNCH_SMAS holds only the
    # SMAs); the line between the legs with its fence from 2.1 mm.  _void: every inner plane and B voided 1.6 mm
    "e8_mmcx": dict(part="mmcx", r_void={"In%d.Cu" % k: 0.86 for k in range(1, 7)} | {"B.Cu": 0.86}, r_f=0.86,
                    inner_pads=True, fence_x0=2.1, pin_below=1.4, legs_below=1.4, solder_h=0.3),
    "e8_mmcx_void": dict(part="mmcx", r_void={"In%d.Cu" % k: 1.6 for k in range(1, 7)} | {"B.Cu": 1.6}, r_f=0.86,
                         inner_pads=True, fence_x0=2.1, pin_below=1.4, legs_below=1.4, solder_h=0.3),
    # the pod's BWMMCX-KE test jacks as laid on RC2.1 (S5, 2026-12-01; six layers; measured off the board): the pin's
    # 1.52 mm pad on every layer, every plane and pour 0.96 mm from its centre (0.20 mm off the pad), no fence, no
    # other via within 3 mm.  _trig: J404 (TRIG OUT, a direct port), a 0.20/0.20 mm line on F and no In3/In4 copper
    # at the cold end.  _post: J203/J303 (POST A/B, the 1 k pick-offs; J302 likewise), planes on all four inner
    # layers, the 0.15 mm branch from the 1 k arriving on In3 (line_layer); _post_f: the same jack fed on F
    "pod_mmcx_trig": dict(part="mmcx", r_void={"In1.Cu": 0.96, "In2.Cu": 0.96, "In3.Cu": None, "In4.Cu": None,
                                               "B.Cu": 0.96}, r_f=0.96, inner_pads=True, fence=False, line_w=0.20,
                          line_gap=0.20, pin_below=1.4, legs_below=1.4, solder_h=0.3),
    "pod_mmcx_post_f": dict(part="mmcx", r_void={"In%d.Cu" % k: 0.96 for k in range(1, 5)} | {"B.Cu": 0.96}, r_f=0.96,
                            inner_pads=True, fence=False, line_w=0.15, line_gap=0.20, pin_below=1.4, legs_below=1.4,
                            solder_h=0.3),
    "pod_mmcx_post": dict(part="mmcx", r_void={"In%d.Cu" % k: 0.96 for k in range(1, 5)} | {"B.Cu": 0.96}, r_f=0.96,
                          inner_pads=True, fence=False, line_w=0.15, line_gap=0.20, line_layer="In3.Cu",
                          pin_below=1.4, legs_below=1.4, solder_h=0.3),
}
def _repo_stack():
    import stacks
    return stacks.name_for()


set_stack(_repo_stack())             # this repository's stack (the pod: six layers, unchanged; DroneChirp-ECP5: eight)

# the jacks' parts: the SMA above; the BWMMCX-KE (datasheets/BWMMCX-KE_C5137198.pdf, gen/footprints.mmcx), fed by a
# vertical 50 ohm PTFE coax on its 0.92 mm pin (d_o = 0.92 x exp(50 sqrt(2.05) / 60) = 3.04 mm)
PARTS = {"sma": dict(SMA=SMA, PIN=PIN, COAX=COAX),
         "mmcx": dict(SMA=dict(drill=0.92, pad_od=1.52, leg_xy=1.25, leg_drill=1.1, leg_pad=1.6),
                      PIN=dict(d=0.90, below=1.4, leg_w=0.6), COAX=dict(d_i=0.90, d_o=2.98, er=2.05))}


def params(preset="pod_built", **over):
    p = json.loads(json.dumps(DEFAULT))
    p["key_layers"] = list(p["key_layers"])
    for k, v in PRESETS.get(preset, {}).items():
        p[k] = json.loads(json.dumps(v))
    for k, v in over.items():
        if k.startswith("r_void."):
            p["r_void"][k[7:]] = v
        else:
            p[k] = v
    return p


def _circle(r, n=72, cx=0.0, cy=0.0):
    a = np.linspace(0, 2 * np.pi, n, endpoint=False)
    return [list(cx + r * np.cos(a)), list(cy + r * np.sin(a))]


def fill(lines, res_of, ratio=1.3, merge=0.25):
    """Mesh lines through every feature, no step larger than res_of(position), neighbours growing by <= ratio."""
    v0 = sorted(set(round(x, 5) for x in lines))
    v = [v0[0]]
    for x in v0[1:]:                                   # merge features closer than a quarter of the local step
        if x - v[-1] < merge * res_of(x):
            continue
        v.append(x)
    out = [v[0]]
    for b in v[1:]:
        while b - out[-1] > res_of(out[-1]) * 1.0001:
            a = out[-1]
            prev = out[-1] - out[-2] if len(out) > 1 else res_of(a)
            step = min(res_of(a), prev * ratio)
            if b - a - step < 0.4 * step:
                step = (b - a) / 2
            out.append(round(a + step, 5))
        if b - out[-1] > 2e-3:
            out.append(b)
        elif b != out[-1] and len(out) > 1:
            out[-1] = b
    return out


def smooth(lines, res, ratio=1.4):
    """Fill between sorted lines so no step exceeds res and neighbouring steps grow by at most ratio."""
    v = sorted(set(round(x, 5) for x in lines))
    out = [v[0]]
    for b in v[1:]:
        a = out[-1]
        while b - a > res * 1.0001:
            prev = out[-1] - out[-2] if len(out) > 1 else res
            step = min(res, max(prev * ratio, 1e-3), (b - a))
            if b - a - step < 0.3 * step:
                step = (b - a) / 2 if b - a > res else b - a
            a = a + step
            out.append(round(a, 5))
        if b - out[-1] > 1e-5:
            out.append(b)
    return out


RATIO = 1.3                          # S2b's recipe: neighbouring cells within 1.3 both ways
GRADE_K = (RATIO - 1) * 0.85         # the allowed cell size's slope away from a fine region (margin under the ratio)


def grade(lines, res_of, ratio=RATIO, merge=0.25, slack=0.85):
    """Mesh lines through every feature (features closer than merge x the local step are merged, the domain's ends
    kept), no cell larger than res_of(position), and neighbouring cells within ratio BOTH ways (fill() limits only the
    growth to the right; S1b, 2026-11-26).  The allowed cell size is the Lipschitz envelope of res_of and of every
    short gap between features (slope (ratio-1) x slack); each gap between features is divided evenly in the
    coordinate stretched by it, and the envelope is lowered over the larger cell wherever rounding up a gap's cell
    count left a jump.  Jumps remain only at a gap between features that is itself one cell (grade_check reports the
    worst)."""
    v0 = sorted(set(round(float(x), 6) for x in lines))
    lo, hi = v0[0], v0[-1]
    v = [lo]
    for x in v0[1:]:
        if x - v[-1] < merge * res_of(x):
            continue
        v.append(x)
    if v[-1] != hi:
        v[-1] = hi
    v = np.array(v)
    r0 = np.array([res_of(x) for x in v])
    h = max(min(r0.min(), np.diff(v).min()) / 3, (hi - lo) / 40000)
    s = np.unique(np.concatenate([v, np.arange(lo, hi, h)]))
    r = np.array([res_of(x) for x in s])
    iv = np.searchsorted(s, v)
    gaps = np.diff(v)
    adj = np.minimum(np.concatenate([[np.inf], gaps]), np.concatenate([gaps, [np.inf]]))
    r[iv] = np.minimum(r[iv], adj)
    k = (ratio - 1) * slack
    out = None
    for _ in range(25):
        rg = r.copy()
        for i in range(1, len(s)):
            rg[i] = min(rg[i], rg[i - 1] + k * (s[i] - s[i - 1]))
        for i in range(len(s) - 2, -1, -1):
            rg[i] = min(rg[i], rg[i + 1] + k * (s[i + 1] - s[i]))
        out = [lo]
        for a, b in zip(iv[:-1], iv[1:]):
            ss, rr = s[a:b + 1], rg[a:b + 1]
            cum = np.concatenate([[0.0], np.cumsum(np.diff(ss) * 0.5 * (1 / rr[1:] + 1 / rr[:-1]))])
            n = max(1, int(np.ceil(cum[-1] - 1e-6)))
            out += list(np.interp(np.linspace(0, cum[-1], n + 1)[1:], cum, ss))
        out = np.array(out)
        d = np.diff(out)
        q = np.maximum(d[1:] / d[:-1], d[:-1] / d[1:])
        if q.max() <= ratio * 1.005:
            break
        # shrink the larger cell of each jump (never the smaller): lower the envelope over it.  A cell that is a
        # whole gap between two features cannot shrink without splitting that gap; that jump is accepted (it only
        # occurs at features closer together than the ratio allows, e.g. the 35 um copper against its prepreg)
        feat = set(np.round(v, 6))
        moved = False
        for j in np.where(q > ratio * 1.005)[0]:
            L = j if d[j] > d[j + 1] else j + 1
            a, b = out[L], out[L + 1]
            if round(a, 6) in feat and round(b, 6) in feat:
                continue
            m = (s > a - 1e-9) & (s < b + 1e-9)
            tgt = min(d[j], d[j + 1]) * ratio * 0.97
            if np.any(r[m] > tgt):
                r[m] = np.minimum(r[m], tgt)
                moved = True
        if not moved:
            break
    out[0], out[-1] = lo, hi
    return [round(float(x), 6) for x in out]


def grade_check(lines, npml=NPML):
    """(max neighbour ratio, the outer npml cells' spread on each side): the PML must sit on uniform cells."""
    d = np.diff(np.asarray(lines))
    q = np.maximum(d[1:] / d[:-1], d[:-1] / d[1:])
    lo, hi = d[:npml], d[-npml:]
    return float(q.max()), float(lo.max() / lo.min()), float(hi.max() / hi.min())


def build(CSX, FDTD, p):
    SMA, PIN, COAX = (PARTS[p.get("part", "sma")][k] for k in ("SMA", "PIN", "COAX"))
    LINE = dict(globals()["LINE"], fence_x0=p.get("fence_x0", globals()["LINE"]["fence_x0"]))
    if p.get("line_w"):             # (S4) another line than the 0.29/0.25 CPWG (the TX2 MMCX legs: 0.20 mm)
        LINE.update(w=p["line_w"], gap=p.get("line_gap", LINE["gap"]))
    ll = p.get("line_layer") or "F.Cu"   # (S5) the line on an inner layer: a track in a slot of that layer's plane
    pec = CSX.AddMetal("PEC")
    x_lo, x_hi, y_h = -p["win"], p["x_hi"], p["win"]
    pml = (NPML + 2) * p["res_far"]
    if p.get("grade"):              # room outside the window to grade up to the PML's cell, then uniform PML cells
        pml += (p["res_far"] - p["res_mid"]) / GRADE_K + p["res_far"]
    X0, X1, Y0, Y1 = x_lo - pml, x_hi + pml, -y_h - pml, y_h + pml
    z_board_top = ZF1                                   # the coax lands on the pad's copper (the mask stays outside it)
    z_top = z_board_top + p["coax_len"]
    z_bot = ZB0 - max(p["pin_below"], p["legs_below"]) - 0.8 - pml
    # dielectrics
    for k, (za, zb, m) in enumerate(SLABS):
        CSX.AddMaterial("d%d" % k, epsilon=ER[m]).AddBox([X0, Y0, za], [X1, Y1, zb], priority=1)
    mask = CSX.AddMaterial("mask", epsilon=ER["mask"]) if p["mask"] else None
    if mask:
        mask.AddBox([X0, Y0, ZF0], [X1, Y1, z_board_top], priority=2)
    # the planes and their voids
    for l in tuple(INNER) + ("B.Cu",):
        r = p["r_void"].get(l)
        if r is None:
            continue
        z = ZPL[l]
        pec.AddBox([X0, Y0, z], [X1, Y1, z], priority=5)
        vd = CSX.AddMaterial("void_" + l[:3], epsilon=PLANE_ER[l])
        vd.AddCylinder([0, 0, z - 1e-4], [0, 0, z + 1e-4], radius=r, priority=20)
        if p["key_len"] > 0 and l in p["key_layers"]:
            vd.AddBox([0, -p["key_hw"], z - 1e-4], [p["key_len"], p["key_hw"], z + 1e-4], priority=20)
        if l == ll:                 # (S5) the line's slot in this plane, and the line as a sheet
            vd.AddBox([0, -(LINE["w"] / 2 + LINE["gap"]), z - 1e-4], [X1, LINE["w"] / 2 + LINE["gap"], z + 1e-4],
                      priority=20)
            pec.AddBox([0, -LINE["w"] / 2, z], [X1, LINE["w"] / 2, z], priority=30)
    # F.Cu: the pour, its clearance round the pad and along the line, the pad, the line (35 um thick)
    pour = pec
    pour.AddBox([X0, Y0, ZF0], [X1, Y1, ZF1], priority=6)
    clr = CSX.AddMaterial("fclear", epsilon=ER["mask"] if p["mask"] else 1.0)
    clr.AddCylinder([0, 0, ZF0], [0, 0, ZF1], radius=p["r_f"], priority=21)
    w, g = LINE["w"], LINE["gap"]
    nw = p["neck_w"] or w
    x_pad = SMA["pad_od"] / 2
    x_neck = x_pad + (p["neck_len"] if p["neck_w"] else 0.0)
    if x_neck > x_pad and ll == "F.Cu":
        clr.AddBox([0, -(nw / 2 + g), ZF0], [x_neck, nw / 2 + g, ZF1], priority=21)
    if ll == "F.Cu":
        clr.AddBox([x_neck, -(w / 2 + g), ZF0], [X1, w / 2 + g, ZF1], priority=21)
    pec.AddCylinder([0, 0, ZF0], [0, 0, ZF1], radius=SMA["pad_od"] / 2, priority=30)
    if x_neck > x_pad and ll == "F.Cu":
        pec.AddBox([0, -nw / 2, ZF0], [x_neck, nw / 2, ZF1], priority=30)
    if ll == "F.Cu":
        pec.AddBox([x_neck if x_neck > x_pad else 0.0, -w / 2, ZF0], [X1, w / 2, ZF1], priority=30)
    # B.Cu pad, the barrel, the pin below, the solder cone
    if p["b_pad"]:
        pec.AddCylinder([0, 0, ZB1 - 1e-4], [0, 0, ZB1 + 1e-4], radius=SMA["pad_od"] / 2, priority=30)
    if p.get("inner_pads"):         # (S4) a pad on every inner layer too (the MMCX's remove_unused_layers no)
        for l in INNER:
            pec.AddCylinder([0, 0, ZPL[l] - 1e-4], [0, 0, ZPL[l] + 1e-4], radius=SMA["pad_od"] / 2, priority=30)
    pec.AddCylinder([0, 0, ZB1], [0, 0, ZF0], radius=SMA["drill"] / 2, priority=40)
    if p["pin_below"] > 0:
        pec.AddCylinder([0, 0, ZB1], [0, 0, ZB1 - p["pin_below"]], radius=PIN["d"] / 2, priority=40)
    if p["solder_h"] > 0:
        n = 4
        for k in range(n):
            zt, zb = ZB1 - p["solder_h"] * k / n, ZB1 - p["solder_h"] * (k + 1) / n
            rk = SMA["pad_od"] / 2 + (PIN["d"] / 2 - SMA["pad_od"] / 2) * (k + 0.5) / n
            pec.AddCylinder([0, 0, zt], [0, 0, zb], radius=rk, priority=40)
    q = SMA["leg_xy"]
    legs = [(sx * q, sy * q) for sx in (-1, 1) for sy in (-1, 1)] if p["legs"] else []
    for (lx, ly) in legs:
        pec.AddCylinder([lx, ly, ZB1], [lx, ly, ZF1], radius=SMA["leg_drill"] / 2, priority=40)
        for l in tuple(INNER) + ("B.Cu",):
            pec.AddCylinder([lx, ly, ZPL[l] - 1e-4], [lx, ly, ZPL[l] + 1e-4], radius=SMA["leg_pad"] / 2, priority=41)
        if p["legs_below"] > 0:
            lw = PIN["leg_w"] / 2
            pec.AddBox([lx - lw, ly - lw, ZB1 - p["legs_below"]], [lx + lw, ly + lw, ZB1], priority=40)
    fence = []
    if p["fence"]:
        xv = LINE["fence_x0"]
        while xv < x_hi - 0.3:
            for sy in (-1, 1):
                pec.AddCylinder([xv, sy * LINE["fence_y"], ZB1], [xv, sy * LINE["fence_y"], ZF1], radius=LINE["via_d"] / 2,
                                priority=42)
            fence.append(xv)
            xv += LINE["fence_pitch"]
    # (S6 row 6, agent 23f, 2026-12-16) gnd_vias: more ground vias as a board lays them, [[x, y], ...] in the model's frame
    # (the pin at the origin, the line along +x), each from B.Cu to F.Cu at the fence's 0.45 mm, joined to every plane it
    # passes, as the fence's are: RC3's GNSS launches (J701/J801: the ruled via 3.3 mm behind the pin, the line's stitch
    # and halo vias).  Those within 0.3 mm of the window's edge are left out.  Absent or empty: the model is unchanged.
    xvias = [(float(v[0]), float(v[1])) for v in p.get("gnd_vias") or ()
             if x_lo + 0.3 <= v[0] <= x_hi - 0.3 and abs(v[1]) <= y_h - 0.3]
    for (vx, vy) in xvias:
        pec.AddCylinder([vx, vy, ZB1], [vx, vy, ZF1], radius=LINE["via_d"] / 2, priority=42)
    # the coax above the pad
    ri, ro = COAX["d_i"] / 2, COAX["d_o"] / 2
    ros = ro + 0.35
    CSX.AddMaterial("ptfe", epsilon=COAX["er"]).AddCylinder([0, 0, z_board_top], [0, 0, z_top], radius=ro, priority=3)
    # the jack's flange relief over the line (launch_cl.py's flange_gap): without it the coax's shell lands on the line
    # where it leaves the pad, a short (found by check() on the rasterised metal)
    if ll == "F.Cu":
        CSX.AddMaterial("flange_gap", epsilon=1.0).AddBox([x_pad, -(w / 2 + g), z_board_top],
                                                          [ros + 0.3, w / 2 + g, z_board_top + FLANGE_RELIEF], priority=60)

    # ---- mesh
    mesh = CSX.GetGrid()
    mesh.SetDeltaUnit(UNIT)
    rf, rl, rr = p["res_fine"], p["res_line"], p["res_far"]
    feat_r = [SMA["drill"] / 2, SMA["pad_od"] / 2, p["r_f"], ro, ros, PIN["d"] / 2] + \
             [v for v in p["r_void"].values() if v]
    fx = [0.0] + [s * r for r in feat_r for s in (-1, 1)]
    for (lx, ly) in legs:
        fx += [lx - SMA["leg_drill"] / 2, lx + SMA["leg_drill"] / 2, lx - PIN["leg_w"] / 2, lx + PIN["leg_w"] / 2]
    fx += [x_neck, p["key_len"]] if p["key_len"] > 0 else [x_neck]
    for xv in fence:
        fx += [xv - LINE["via_d"] / 2, xv + LINE["via_d"] / 2]
    fx += [vx for (vx, vy) in xvias]    # gnd_vias: a line through each centre only (their edges beside the jack's
    #                                     features cut slivers that halve the time step; at the GNSS band the via
    #                                     staircases on the window's own cells)
    fy = [0.0] + [s * r for r in feat_r for s in (-1, 1)]
    fy += [s * v for v in (w / 2, w / 2 + g, nw / 2, nw / 2 + g, LINE["fence_y"] - LINE["via_d"] / 2,
                            LINE["fence_y"] + LINE["via_d"] / 2, p["key_hw"]) for s in (-1, 1) if v > 0]
    fy += [s * q + d for s in (-1, 1) for d in (-SMA["leg_drill"] / 2, SMA["leg_drill"] / 2, -PIN["leg_w"] / 2, PIN["leg_w"] / 2)]
    fy += [vy for (vx, vy) in xvias]
    # fine across the line's width (it runs to the x boundary)
    fy += list(np.arange(-w / 2, w / 2 + 1e-9, w / 6))
    rin = max(2.6, max(v for v in p["r_void"].values() if v) + 0.4, p["r_f"] + 0.5)
    rx = lambda x: rf if abs(x) < rin else (p["res_mid"] if x_lo <= x <= x_hi else rr)
    ry = lambda y: rf if abs(y) < rin else (p["res_mid"] if -y_h <= y <= y_h else rr)
    mesher = grade if p.get("grade") else fill
    xs = mesher([v for v in fx if x_lo <= v <= x_hi] + [x_lo, x_hi, X0, X1], rx)
    ys = mesher([v for v in fy if -y_h <= v <= y_h] + [-y_h, y_h, Y0, Y1], ry)
    zs = [ZB0, ZB1, ZF0, ZF1, z_board_top, z_board_top + FLANGE_RELIEF] + [ZPL[l] for l in ZPL]
    zres = lambda z: rf * 1.5 if ZB0 - 0.3 < z < z_board_top + 0.3 else 0.25
    if p.get("grade"):              # the cells per slab as a resolution, not as fixed lines (they would pin the grading)
        zr0 = zres
        zres = lambda z: min([zr0(z)] + [(zb - za) / (p["nz_pp"] if m == "prepreg" else p["nz_core"])
                                         for za, zb, m in SLABS if za - 1e-9 <= z <= zb + 1e-9])
    else:
        for za, zb, m in SLABS:
            zs += list(np.linspace(za, zb, (p["nz_pp"] if m == "prepreg" else p["nz_core"]) + 1))
    zs += [ZB1 - p["pin_below"], ZB1 - p["legs_below"], ZB1 - p["solder_h"] / 2, ZB1 - p["solder_h"]]
    zs = mesher(zs + [z_top, z_bot], zres)
    mesh.SetLines("x", xs)
    mesh.SetLines("y", ys)
    mesh.SetLines("z", zs)

    # ---- ports
    z_meas1 = z_top - (NPML + 4) * 0.25
    p1 = FDTD.AddCoaxialPort(1, pec, None, [0, 0, z_top], [0, 0, z_board_top], "z", ri, ro, ros, excite=1,
                             FeedShift=(NPML + 1) * 0.25, MeasPlaneShift=z_top - z_meas1, priority=50)
    xp = x_hi - 2.0
    if ll == "F.Cu":
        p2 = FDTD.AddMSLPort(2, pec, [X1, -w / 2, ZF0], [xp, w / 2, ZPL["In1.Cu"]], "x", "z",
                             MeasPlaneShift=X1 - xp, priority=50)
    else:                           # (S5) a stripline: its voltage to the nearer plane, the current round the sheet
        ks = INNER.index(ll)
        near = min((INNER[k] for k in (ks - 1, ks + 1) if 0 <= k < len(INNER) and p["r_void"].get(INNER[k])),
                   key=lambda l: abs(ZPL[l] - ZPL[ll]))
        p2 = FDTD.AddMSLPort(2, pec, [X1, -w / 2, ZPL[ll]], [xp, w / 2, ZPL[near]], "x", "z",
                             MeasPlaneShift=X1 - xp, priority=50)
    for prop in p2.port_props:
        if ll != "F.Cu":
            break
        if "_it" in prop.GetName():
            for prim in prop.GetAllPrimitives():
                a, b = list(prim.GetStart()), list(prim.GetStop())
                a[2], b[2] = ZF0, ZF1
                prim.SetStart(a)
                prim.SetStop(b)
    info = dict(nx=len(xs), ny=len(ys), nz=len(zs), cells=len(xs) * len(ys) * len(zs), z_meas1=z_meas1,
                l_coax=z_meas1 - z_board_top, x_plane2=xp, l_line=xp - x_pad, min_dx=float(min(np.diff(xs))),
                min_dy=float(min(np.diff(ys))), min_dz=float(min(np.diff(zs))),
                grading={a: [round(g, 3) for g in grade_check(v)] for a, v in (("x", xs), ("y", ys), ("z", zs))})
    return p1, p2, info


def run(name, p, threads=8, f_max=12e9, end=3e-4, nrts=400000, dry=False):
    from CSXCAD import ContinuousStructure
    from openEMS import openEMS
    os.makedirs(OUT, exist_ok=True)
    scratch = os.path.join(os.environ.get("EM_SCRATCH", "/tmp"), "launch_sma_" + name)
    shutil.rmtree(scratch, ignore_errors=True)
    os.makedirs(scratch)
    FDTD = openEMS(NrTS=nrts, EndCriteria=end)
    FDTD.SetGaussExcite(f_max / 2, f_max / 2, dc_free=True)    # no DC: an isolated conductor keeps no static charge (S2b)
    FDTD.SetBoundaryCond(["PML_%d" % NPML] * 6)
    CSX = ContinuousStructure()
    FDTD.SetCSX(CSX)
    p1, p2, info = build(CSX, FDTD, p)
    print(name, json.dumps(info), flush=True)
    if not dry:
        ok, msg = check(p)
        print("check:", msg, flush=True)
        if not ok:
            raise RuntimeError("launch_sma %s: %s" % (name, msg))
    if dry:
        CSX.Write2XML(os.path.join(scratch, "geom.xml"))
        return info
    t = time.time()
    FDTD.Run(scratch, cleanup=True, numThreads=threads, verbose=0)
    f = np.linspace(0.01e9, f_max, 1200)
    p1.CalcPort(scratch, f, ref_impedance=50)
    p2.CalcPort(scratch, f)
    zl = np.array(p2.Z_ref, dtype=complex) * np.ones(len(f))
    beta = np.real(np.array(p2.beta, dtype=complex)) * np.ones(len(f)) if hasattr(p2, "beta") else None
    out = dict(f=f, u1i=p1.uf_inc, u1r=p1.uf_ref, i1i=p1.if_inc, i1r=p1.if_ref, u2=p2.uf_tot, i2=p2.if_tot,
               u2i=p2.uf_inc, u2r=p2.uf_ref, zl=zl, beta=beta if beta is not None else np.zeros_like(f),
               info=json.dumps(dict(info, params=p, seconds=round(time.time() - t))))
    np.savez_compressed(os.path.join(OUT, name + ".npz"), **out)
    shutil.rmtree(scratch, ignore_errors=True)
    return analyse(name)


def check(p):
    """openEMS's own rasterised metal (--debug-PEC), flood-filled from the pad's centre: the signal must reach the
    line's far end and not the pour (launch_cl's check_cl.py)."""
    import tempfile
    from collections import deque
    import vtk
    from vtk.util.numpy_support import vtk_to_numpy
    from CSXCAD import ContinuousStructure
    from openEMS import openEMS
    sp = tempfile.mkdtemp(prefix="pec_", dir=os.environ.get("EM_SCRATCH", "/tmp"))
    FDTD = openEMS(NrTS=10, EndCriteria=1e-2)
    FDTD.SetGaussExcite(6e9, 6e9)
    FDTD.SetBoundaryCond(["PML_%d" % NPML] * 6)
    CSX = ContinuousStructure()
    FDTD.SetCSX(CSX)
    build(CSX, FDTD, p)
    FDTD.Run(sp, cleanup=True, verbose=0, setup_only=True, debug_PEC=True)
    rd = vtk.vtkXMLPolyDataReader()
    rd.SetFileName(os.path.join(sp, "PEC_dump.vtp"))
    rd.Update()
    out = rd.GetOutput()
    P = vtk_to_numpy(out.GetPoints().GetData()) * 1e3
    ln = vtk_to_numpy(out.GetLines().GetConnectivityArray()).reshape(-1, 2)
    shutil.rmtree(sp, ignore_errors=True)
    adj = {}
    for a, b in ln:
        adj.setdefault(int(a), []).append(int(b))
        adj.setdefault(int(b), []).append(int(a))
    near = lambda x, y, z: int(np.argmin(np.sum((P - np.array([x, y, z])) ** 2, axis=1)))
    start = near(0.0, 0.0, ZF1)
    seen = {start}
    q = deque([start])
    while q:
        n = q.popleft()
        for m in adj.get(n, ()):
            if m not in seen:
                seen.add(m)
                q.append(m)
    gnd = near(0.0, p["win"] * 0.8, ZF1)
    far = near(p["x_hi"] - 0.5, 0.0, ZF1 if not p.get("line_layer") else ZPL[p["line_layer"]])
    shorted, reached = gnd in seen, far in seen
    return (not shorted) and reached, "%s; the line's far end %s" % ("SHORTED to ground" if shorted else
                                                                   "isolated from ground", "reached" if reached else "NOT reached")


def load(name):
    d = dict(np.load(os.path.join(OUT, name + ".npz"), allow_pickle=False))
    d["info"] = json.loads(str(d["info"]))
    return d


def two_port(d, lowband=True):
    """S-parameters to 50 ohm at the planes (the board's top face; the pad's edge) from a port-1 run.  Port 1: the
    coax's waves moved from the measurement plane to the board face.  Port 2: the total V and I at its plane moved
    to the pad's edge along the port's own measured line (Z, beta).  Lossless and reciprocal: S22 by unitarity.

    In the run, port 2 is the line running on into the PML: terminated in the model line's own impedance zl, not in
    50 ohm, so a 50 ohm wave a2 = (V - 50 I) / 2 sqrt(50) comes back from it.  b1/a1 is then S11 + S21 a2/a1, not S11
    (S1b, 2026-11-26: S1's version took b1/a1 as S11 and terminated() then added zl's mismatch a second time; about
    +-0.5 dB at -23 dB on the sweep mesh, where zl is 49.7, and +1.3 dB on the fine mesh, where it is 50.9).  Solved
    here with S12 = S21 and S22 from unitarity, by fixed-point iteration (a2/a1 is under 0.01)."""
    f = d["f"]
    info = d["info"]
    b1 = 2 * np.pi * f * np.sqrt(COAX["er"]) / C0 * info["l_coax"] * 1e-3
    s11 = d["u1r"] / d["u1i"] * np.exp(2j * b1)
    a1 = d["u1i"] * np.exp(-1j * b1) / np.sqrt(50.0)            # power wave incident at the board face
    zl, beta = d["zl"], d["beta"]
    if not np.any(beta):
        beta = 2 * np.pi * f / C0 * np.sqrt(3.3)
    L = info["l_line"] * 1e-3
    V2, Ipx = d["u2"], -d["i2"]                                   # openEMS's port current flows into the network (-x)
    cb, sb = np.cos(beta * L), np.sin(beta * L)
    Vp = V2 * cb + 1j * zl * Ipx * sb
    Ipxp = Ipx * cb + 1j * V2 / zl * sb
    b2 = (Vp + 50.0 * Ipxp) / (2 * np.sqrt(50.0))                # the wave leaving the launch into the line
    a2 = (Vp - 50.0 * Ipxp) / (2 * np.sqrt(50.0))                # the wave the zl-terminated line sends back
    raw, r = s11, a2 / a1
    s21 = b2 / a1
    for _ in range(6):
        s11 = raw - s21 * r
        s22 = -np.conj(s11) * s21 / np.conj(s21)
        s21 = b2 / a1 - s22 * r
    s11 = raw - s21 * r
    s22 = -np.conj(s11) * s21 / np.conj(s21)
    if lowband:
        s11, s21, s22 = low_band(f, d, s11, s21, s22)
    return f, s11, s21, s22, zl


F_LB = (0.25e9, 0.40e9)


def low_band(f, d, s11, s21, s22):
    """Below 0.25 GHz a DC-free pulse leaves too little energy for the FDTD's S-parameters (S11 reads -26 to -31 dB
    at 10 MHz where the launch is about -69 dB; S1b, 2026-11-26): there, the C-L-C compact model fitted over
    0.4-2 GHz, cross-faded in over 0.25-0.40 GHz.  Runs whose pulse carries DC (pod_built_c) are returned unchanged."""
    a = np.abs(d["u1i"])
    if np.interp(0.01e9, f, a) > 1e-2 * a.max():           # the pulse carries DC: the low band is good as it is
        return s11, s21, s22
    fit, model = lumped_fit(f, s11, s21, fmax=2e9, fmin=F_LB[1])
    m11, m21 = model([fit["C1_pF"], fit["L_nH"], fit["C2_pF"], fit["tau_ps"]], f)
    m22 = -np.conj(m11) * m21 / np.conj(m21)
    w = np.clip((f - F_LB[0]) / (F_LB[1] - F_LB[0]), 0, 1)
    w = 0.5 - 0.5 * np.cos(np.pi * w)
    return (w * s11 + (1 - w) * m11, w * s21 + (1 - w) * m21, w * s22 + (1 - w) * m22)


def terminated(s11, s21, s22, zl):
    """S11 with port 2 terminated in zl: in the model's own line (zl, what the run simulated), or the board's."""
    g = (zl - 50.0) / (zl + 50.0)
    return s11 + s21 ** 2 * g / (1 - s22 * g)


def lumped_fit(f, s11, s21, z2=50.0, fmax=12e9, fmin=0.1e9):
    """coax (50) - shunt C1 - series L - shunt C2 - line (z2), plus a delay: the compact model."""
    from scipy.optimize import least_squares
    m = (f <= fmax) & (f >= fmin)
    fm, a, b = f[m], s11[m], s21[m]
    w = 2 * np.pi * fm

    def model(x, ff=fm):
        C1, L, C2, tau = x
        ww = 2 * np.pi * ff
        A = np.zeros((len(ff), 2, 2), complex)
        A[:, 0, 0] = 1 + 1j * ww * L * 1e-9 * 1j * ww * C2 * 1e-12
        A[:, 0, 1] = 1j * ww * L * 1e-9
        A[:, 1, 0] = 1j * ww * C1 * 1e-12 * A[:, 0, 0] + 1j * ww * C2 * 1e-12
        A[:, 1, 1] = 1 + 1j * ww * C1 * 1e-12 * 1j * ww * L * 1e-9
        ph = np.exp(-1j * ww * tau * 1e-12)
        aa, bb, cc, dd = A[:, 0, 0], A[:, 0, 1], A[:, 1, 0], A[:, 1, 1]
        z1 = 50.0
        den = aa * z2 + bb + cc * z1 * z2 + dd * z1
        s11m = (aa * z2 + bb - cc * z1 * z2 - dd * z1) / den
        s21m = 2 * np.sqrt(z1 * z2) / den * ph
        return s11m * ph ** 0, s21m

    def res(x):
        e11, e21 = model(x)
        return np.concatenate([(e11 - a).real, (e11 - a).imag, (e21 - b).real, (e21 - b).imag])
    best = None
    for x0 in ([0.3, 0.3, 0.1, 10.0], [0.1, 0.8, 0.1, 10.0], [0.5, 0.1, 0.0, 5.0]):
        r = least_squares(res, x0, bounds=([0, 0, 0, -50], [5, 5, 5, 200]))
        if best is None or r.cost < best.cost:
            best = r
    C1, L, C2, tau = best.x
    return dict(C1_pF=round(C1, 4), L_nH=round(L, 4), C2_pF=round(C2, 4), tau_ps=round(tau, 2),
                rms=float(np.sqrt(np.mean(best.fun ** 2)))), model


def analyse(name, write=True):
    d = load(name)
    f, s11, s21, s22, zl = two_port(d)
    zline = np.real(zl)
    m11 = terminated(s11, s21, s22, zline)
    db = lambda x: 20 * np.log10(np.maximum(abs(x), 1e-9))
    band = lambda a, b: (f >= a) & (f <= b)
    fit, _ = lumped_fit(f, s11, s21)
    res = dict(name=name, cells=d["info"]["cells"], seconds=d["info"].get("seconds"),
               z_line_6g=round(float(np.interp(6e9, f, zline)), 2),
               s11_50={("%g" % g): round(float(np.interp(g * 1e9, f, db(s11))), 2) for g in (1, 2, 5, 5.5, 6, 8, 10, 12)},
               s11_line={("%g" % g): round(float(np.interp(g * 1e9, f, db(m11))), 2) for g in (1, 2, 5, 5.5, 6, 8, 10, 12)},
               worst_s11_line_0_6=round(float(db(m11)[band(0.05e9, 6e9)].max()), 2),
               worst_s11_line_6_12=round(float(db(m11)[band(6e9, 12e9)].max()), 2),
               worst_s11_50_0_6=round(float(db(s11)[band(0.05e9, 6e9)].max()), 2),
               worst_s11_50_6_12=round(float(db(s11)[band(6e9, 12e9)].max()), 2),
               passivity_6g=round(float(np.interp(6e9, f, abs(s11) ** 2 + abs(s21) ** 2)), 3),
               fit=fit, params=d["info"]["params"])
    if write:
        json.dump(res, open(os.path.join(OUT, name + ".json"), "w"), indent=1)
        write_s2p(name, f, s11, s21, s22)
    return res


def write_s2p(name, f, s11, s21, s22):
    path = os.path.join(OUT, name + ".s2p")
    with open(path, "w") as fh:
        fh.write("! %s: BWSMA-KWE-Z001 launch, openEMS (sim/em_lib/launch_sma.py), lossless\n" % name)
        fh.write("! port 1: the jack's coax at the board's top face; port 2: the 0.29/0.25 CPWG at the pad's edge "
                 "(1.0 mm from the pin), 50 ohm both\n")
        fh.write("# HZ S RI R 50\n")
        for k in range(len(f)):
            fh.write("%.6e %.6e %.6e %.6e %.6e %.6e %.6e %.6e %.6e\n" % (
                f[k], s11[k].real, s11[k].imag, s21[k].real, s21[k].imag, s21[k].real, s21[k].imag,
                s22[k].real, s22[k].imag))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["run", "dry", "show"])
    ap.add_argument("names", nargs="*")
    ap.add_argument("--preset", default="pod_built")
    ap.add_argument("--set", nargs="*", default=[])
    ap.add_argument("--threads", type=int, default=8)
    ap.add_argument("--stack", default=None, help="a stacks.py name (default: this repository's, stacks.name_for())")
    a = ap.parse_args()
    if a.stack:
        set_stack(a.stack)
    if a.cmd in ("run", "dry"):
        over = {}
        for kv in a.set:
            k, v = kv.split("=", 1)
            over[k] = json.loads(v)
        p = params(a.preset, **over)
        r = run(a.names[0], p, threads=a.threads, dry=a.cmd == "dry")
        print(json.dumps(r, indent=1) if a.cmd == "run" else r)
    else:
        for n in a.names or sorted(x[:-5] for x in os.listdir(OUT) if x.endswith(".json")):
            r = json.load(open(os.path.join(OUT, n + ".json")))
            print("%-28s S11(line) worst 0-6 %6.2f  6-12 %6.2f | @5 %6.2f @6 %6.2f @12 %6.2f | 50ohm worst 0-6 %6.2f | "
                  "C1 %.3f L %.3f C2 %.3f | Zl %.1f | %d cells %s s" % (
                      n, r["worst_s11_line_0_6"], r["worst_s11_line_6_12"], r["s11_line"]["5"], r["s11_line"]["6"],
                      r["s11_line"]["12"], r["worst_s11_50_0_6"], r["fit"]["C1_pF"], r["fit"]["L_nH"],
                      r["fit"]["C2_pF"], r["z_line_6g"], r["cells"], r["seconds"]))
