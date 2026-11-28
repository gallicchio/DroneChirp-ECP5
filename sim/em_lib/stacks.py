#!/usr/bin/env python3
"""stacks.py - each board's copper stack-up and its controlled-impedance geometries, in one place.

Shared by both boards (sim/em_lib; docs/PARITY.md rule 4: shared logic, per-board configuration).  Each stack is a
table: its layers in xsec.py's format, what each layer is for, and the line and pair geometries solved on it.  A board's
stack is chosen as sim/pair_skew.py chooses its pairs, by the repository's name (BOARD_STACK; P31: the pod on six
layers, DroneChirp-ECP5 on JLC08161H-7628 since the owner's decision of 2026-11-27); DroneChirp-ECP5 alone also takes
DRONECHIRP_LAYERS=6 or 8 to override it (its older six-layer boards).  Where a board file is read, its own copper
layer count decides (for_board(); simulation agent S4): a six-layer board is modelled on JLC06161H-7628 whichever
repository runs the model, so the pod's results cannot move.

    import stacks
    S = stacks.get()                        # this repo's stack (DroneChirp-ECP5 with DRONECHIRP_LAYERS=8: the 8-layer)
    S["lines"]["In2"]["w50"]                # a 50 ohm stripline's width on In2 (mm)
    X = xsec.Section(stack=stacks.xsec_stack(S["name"]), span=("In1.Cu", "In3.Cu"))

    ~/.local/micromamba/envs/em/bin/python sim/em_lib/stacks.py check                  # the tables' self-checks
    ~/.local/micromamba/envs/em/bin/python sim/em_lib/stacks.py solve JLC08161H-7628 [-j 4]
                                                          # the 2D solves -> data/lines_JLC08161H-7628.json
    ~/.local/micromamba/envs/em/bin/python sim/em_lib/stacks.py table JLC08161H-7628   # print the solved table

`check` asserts that this file's JLC06161H-7628 table is xsec.STACK exactly (xsec.STACK stays the six-layer table).
Read per board by (S4, P31): lines.py (the library's file and layer kinds), rf_lines.py (IN2_W and the stripline),
launch_sma.py / em3d.py / via_models.py (the 3D models' planes), em_region.py (the region models' planes), and
sim/pi/stack.py.
"""
import argparse
import json
import math
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
DATA = os.path.join(HERE, "data")
BOARD_NAME = os.path.basename(ROOT)

# ---- the stacks --------------------------------------------------------------------------------------------------
# Layers top-down, as xsec.STACK: (name, "cu"|"d", thickness mm, the gap-fill material of a copper layer or a
# dielectric's material, the copper's etched (narrow) face "up"/"down").  The etched face is away from the core the
# copper sits on.  Materials are xsec.MATERIALS' (7628 prepreg er 4.40, core 4.36, tan d 0.02 at 1 GHz; mask 3.8).
STACKS = {
    "JLC06161H-7628": dict(
        name="JLC06161H-7628", n_cu=6, total_mm=1.5544,
        source="jlcpcb.com/impedance (6-layer table); sim/rf_lines.STACK6",
        layers=[("F.Cu", "cu", 0.035, "mask", "up"), ("pp_top", "d", 0.2104, "prepreg", None),
                ("In1.Cu", "cu", 0.0152, "prepreg", "up"), ("core1", "d", 0.40, "core", None),
                ("In2.Cu", "cu", 0.0152, "prepreg", "down"), ("pp_mid", "d", 0.2028, "prepreg", None),
                ("In3.Cu", "cu", 0.0152, "prepreg", "up"), ("core2", "d", 0.40, "core", None),
                ("In4.Cu", "cu", 0.0152, "prepreg", "down"), ("pp_bot", "d", 0.2104, "prepreg", None),
                ("B.Cu", "cu", 0.035, "mask", "down")],
        roles={"F.Cu": "parts, RF CPWG, pairs, signals", "In1.Cu": "GND plane",
               "In2.Cu": "signals and supply pours (over In3's fill)", "In3.Cu": "signals and supply pours",
               "In4.Cu": "GND plane", "B.Cu": "heaters, parts, signals"},
        planes=["In1.Cu", "In4.Cu"], signal=["F.Cu", "In2.Cu", "B.Cu", "In3.Cu"], power=None,
        # the geometries in use (em_lib/README.md 1.2, data/lines.json; as built, mask on the outer layers)
        lines={
            "F": dict(ref=("In1.Cu",), w50=0.29, s=0.25, z=52.7, eeff_1g=3.27, pair=(0.20, 0.15, 0.35),
                      zdiff=98.0, eeff_odd_1g=3.08, w015_z=67.0),
            "B": dict(ref=("In4.Cu",), w50=0.29, s=0.25, z=52.7, eeff_1g=3.27, pair=(0.20, 0.15, 0.35), zdiff=98.0),
            "In2": dict(ref=("In1.Cu", "In3.Cu"), w50=0.22, s=0.20, z=48.9, eeff_1g=4.48, w015_z=57.8),
        },
        eeff_outer=3.15, eeff_inner=4.40,
    ),
    "JLC08161H-7628": dict(
        name="JLC08161H-7628", n_cu=8, total_mm=1.6028,
        source=("JLCPCB's impedance calculator via github.com/kornilovvp/jlcpcb-altium-stackup, "
                "data/jlc_8L_1.6mm_outer1oz_inner0.5oz_templates.json (read 2026-11-26/27; CostasLink-FMC "
                "docs/research/JLC_8LAYER_STACK.md); the cores' glass and er are not in it: 4.36 +-0.2 carried"),
        layers=[("F.Cu", "cu", 0.035, "mask", "up"), ("pp1", "d", 0.2104, "prepreg", None),
                ("In1.Cu", "cu", 0.0152, "prepreg", "up"), ("core1", "d", 0.20, "core", None),
                ("In2.Cu", "cu", 0.0152, "prepreg", "down"), ("pp2", "d", 0.2104, "prepreg", None),
                ("In3.Cu", "cu", 0.0152, "prepreg", "up"), ("core2", "d", 0.20, "core", None),
                ("In4.Cu", "cu", 0.0152, "prepreg", "down"), ("pp3", "d", 0.2104, "prepreg", None),
                ("In5.Cu", "cu", 0.0152, "prepreg", "up"), ("core3", "d", 0.20, "core", None),
                ("In6.Cu", "cu", 0.0152, "prepreg", "down"), ("pp4", "d", 0.2104, "prepreg", None),
                ("B.Cu", "cu", 0.035, "mask", "down")],
        roles={"F.Cu": "parts, RF CPWG, pairs, short signals", "In1.Cu": "GND plane (solid across every bridge)",
               "In2.Cu": "signals: the fast inner layer, stripline In1/In3", "In3.Cu": "GND plane",
               "In4.Cu": "the supplies (split plane), signals only at a high cost",
               "In5.Cu": "signals: slow and long nets, stripline In4/In6", "In6.Cu": "GND plane",
               "B.Cu": "heaters, parts, signals"},
        planes=["In1.Cu", "In3.Cu", "In6.Cu"], signal=["F.Cu", "In2.Cu", "B.Cu", "In5.Cu"], power="In4.Cu",
        # Solved 2026-11-27 (Layout agent 9): data/lines_JLC08161H-7628.json, `stacks.py table`.  At 1 GHz, as built.
        # F and B: the same solve as the six-layer stack's, to the last digit (52.685 / 98.048 / 67.024 ohm, 1-12 GHz).
        # In2 and In5 are mirror images (within 0.01 ohm).  The cores' er +-0.2: +-0.6 ohm on 50, +-1.1 on 100.
        lines={
            "F": dict(ref=("In1.Cu",), w50=0.29, s=0.25, z=52.7, eeff_1g=3.27, pair=(0.20, 0.15, 0.35),
                      zdiff=98.0, eeff_odd_1g=3.08, w015_z=67.0, feed=(0.15, 0.25, 69.3)),
            "B": dict(ref=("In6.Cu",), w50=0.29, s=0.25, z=52.7, eeff_1g=3.27, pair=(0.20, 0.15, 0.35), zdiff=98.0),
            # 50 ohm at 0.169 (fill 0.20 off) to 0.177 mm (no fill); 0.15 mm is 52.8-54.1 ohm; eeff 4.49 (4.36 at 5 GHz)
            "In2": dict(ref=("In1.Cu", "In3.Cu"), w50=0.17, s=0.25, z=50.4, eeff_1g=4.49, w015_z=53.5,
                        pair=(0.12, 0.15, 0.35), zdiff=101.0, eeff_odd_1g=4.52, zcomm=34.0,
                        pair_alt=[(0.14, 0.20, 100.4), (0.15, 0.25, 100.9)]),
            "In5": dict(ref=("In4.Cu", "In6.Cu"), w50=0.17, s=0.25, z=50.4, eeff_1g=4.49, w015_z=53.5,
                        pair=(0.12, 0.15, 0.35), zdiff=101.0, eeff_odd_1g=4.52, zcomm=34.0),
            # In2 across a slot bridge with In3-In6 cut (over In1 alone): 50 ohm at 0.285 mm; 0.24 mm 54.2; 0.15 mm 66.1
            "In2_bridge": dict(ref=("In1.Cu",), w50=0.28, z=50.4, eeff_1g=4.41, w024_z=54.2, w015_z=66.1),
            # a line or pad on F over an In1 relief, In2 the reference 0.4256 mm down: 0.29 mm 66.3 ohm (six layers,
            # In2 0.6256 mm down: 70.6), 0.6 mm 49.2 (54.9); 50 ohm at 0.58 mm (0.75)
            "F_relief": dict(ref=("In2.Cu",), w029_z=66.3, w060_z=49.2, w50=0.58),
        },
        eeff_outer=3.15, eeff_inner=4.40,
    ),
}

# Which stack each board uses (P31).  The owner chose option C on 2026-11-27: DroneChirp-ECP5 on eight layers.
BOARD_STACK = {"DroneChirp-TXR": "JLC06161H-7628", "DroneChirp-ECP5": "JLC08161H-7628"}
LAYERS_OPTION = {"DroneChirp-ECP5": {"6": "JLC06161H-7628", "8": "JLC08161H-7628"}}
BY_N_CU = {6: "JLC06161H-7628", 8: "JLC08161H-7628"}


def name_for(board=None, layers=None):
    board = board or BOARD_NAME
    layers = layers or os.environ.get("DRONECHIRP_LAYERS")
    if layers and board in LAYERS_OPTION:
        return LAYERS_OPTION[board][str(layers)]
    return BOARD_STACK.get(board, "JLC06161H-7628")


def get(board=None, layers=None):
    return STACKS[name_for(board, layers)]


def n_cu_of(path):
    """The copper layer count a .kicad_pcb declares (its (layers ...) table: F.Cu, In1..InN, B.Cu), read from the
    file's head only; None if it can't be read."""
    import re
    try:
        with open(path, encoding="utf-8", errors="ignore") as fh:
            head = fh.read(200000)
    except OSError:
        return None
    m = re.search(r"\(layers\s(.*?)\n\s*\)", head, re.S)
    if not m:
        return None
    cu = set(re.findall(r'"((?:F|B|In\d+)\.Cu)"', m.group(1)))
    return len(cu) or None


def for_board(path=None, board=None, layers=None):
    """The stack's name for a board file: by its own copper layer count when it has one we know, else name_for()."""
    n = n_cu_of(path) if path else None
    return BY_N_CU.get(n) or name_for(board, layers)


def copper(name):
    """The copper layers' names, top-down."""
    return [l[0] for l in STACKS[name]["layers"] if l[1] == "cu"]


def inner_planes_z(name):
    """em_region's frame: each copper layer's z (mm) with B.Cu at 0, the copper as zero-thickness sheets and every
    dielectric at its nominal thickness (the six-layer table gives exactly em_region.Z's numbers)."""
    z, out = 0.0, {}
    lays = STACKS[name]["layers"]
    for nm, kind, t, m, f in reversed(lays):
        if kind == "cu":
            out[nm] = round(z, 10)
        else:
            z += t
    return out


def xsec_stack(name):
    return [tuple(x) for x in STACKS[name]["layers"]]


def depth(name):
    """Each layer's (top, bottom) depth below F.Cu's top face, mm."""
    z, out = 0.0, {}
    for nm, kind, t, m, f in STACKS[name]["layers"]:
        out[nm] = (round(z, 4), round(z + t, 4))
        z += t
    return out


# ---- the 2D solves -----------------------------------------------------------------------------------------------
GAP_NONE = 9.0


def cases(name):
    """The geometries to solve on a stack (8 layers; docs/STACK_8LAYER_PLAN.md 1.4 and 6 step 2)."""
    c = []
    if STACKS[name]["n_cu"] == 6:              # the six-layer contrast to the 8-layer relief case below
        return [dict(kind="se", layer="F.Cu", refs=["In2.Cu"], w=w, s=0.25, mask=True, span=("F.Cu", "In2.Cu"),
                     tag="F_relief") for w in (0.29, 0.50, 0.60, 0.80)]
    # F and B unchanged: the same 0.2104 mm of 7628 to In1 / In6.  Solved here on this stack for the record.
    for m in (True,):
        c += [dict(kind="se", layer="F.Cu", refs=["In1.Cu"], w=0.29, s=0.25, mask=m, tag="F_cpwg"),
              dict(kind="se", layer="F.Cu", refs=["In1.Cu"], w=0.15, s=0.25, mask=m, tag="F_feed"),
              dict(kind="se", layer="F.Cu", refs=["In1.Cu"], w=0.15, s=0.20, mask=m, tag="F_w015"),
              dict(kind="pair", layer="F.Cu", refs=["In1.Cu"], w=0.20, g=0.15, p=0.35, mask=m, tag="F_pair"),
              dict(kind="se", layer="B.Cu", refs=["In6.Cu"], w=0.29, s=0.25, mask=m, tag="B_cpwg"),
              dict(kind="pair", layer="B.Cu", refs=["In6.Cu"], w=0.20, g=0.15, p=0.35, mask=m, tag="B_pair")]
    # the two striplines: In2 (In1 0.2 core above, In3 0.2104 prepreg below), In5 (In4 0.2104 above, In6 0.2 below)
    for lay, refs in (("In2.Cu", ["In1.Cu", "In3.Cu"]), ("In5.Cu", ["In4.Cu", "In6.Cu"])):
        for w in (0.10, 0.12, 0.13, 0.14, 0.15, 0.16, 0.18, 0.22):
            for s in (0.20, 0.25, 0.35, None):
                c.append(dict(kind="se", layer=lay, refs=refs, w=w, s=s, mask=False, tag=lay[:3]))
        for w in (0.09, 0.10, 0.11, 0.12, 0.13, 0.14, 0.15, 0.16):
            for g in (0.15, 0.20, 0.25):
                if w > 0.13 and g == 0.15:
                    continue
                c.append(dict(kind="pair", layer=lay, refs=refs, w=w, g=g, p=0.35, mask=False, tag=lay[:3] + "_pair"))
        # the core's er, not in the template: +-0.2 about 4.36
        for er in (4.16, 4.56):
            mat = {"core": dict(er=er)}
            c.append(dict(kind="se", layer=lay, refs=refs, w=0.14, s=0.25, mask=False, materials=mat,
                          tag=lay[:3] + "_core%.2f" % er))
            c.append(dict(kind="pair", layer=lay, refs=refs, w=0.11, g=0.15, p=0.35, mask=False, materials=mat,
                          tag=lay[:3] + "_pair_core%.2f" % er))
    # In2 across a slot bridge with In3 (and everything below it) cut: In2 over In1 only, B's mask below
    for w in (0.15, 0.20, 0.22, 0.24, 0.26, 0.28, 0.30):
        c.append(dict(kind="se", layer="In2.Cu", refs=["In1.Cu"], w=w, s=None, mask=True, span=("In1.Cu", "B.Cu"),
                      tag="In2_bridge"))
    # a pad or line on F over an In1 relief: In2 the reference, 0.4256 mm down (on 6 layers 0.6256 mm)
    for w in (0.29, 0.50, 0.60):
        c.append(dict(kind="se", layer="F.Cu", refs=["In2.Cu"], w=w, s=0.25, mask=True, span=("F.Cu", "In2.Cu"),
                      tag="F_relief"))
    return c


POUR_P = (0.10, 0.125, 0.15, 0.20, 0.25, 0.30, 0.35, 0.50, GAP_NONE)


def pour_cases(name):
    """The pairs' fill gap (the .kicad_dru's "Pair to pour"; coordinator, 2026-11-27): each pair geometry as routed
    (legs 0.15, 0.20, 0.22 mm at the pair router's 0.15 mm gap) on each layer pairs run on, against the fill's distance p
    from the outer edges."""
    S = STACKS[name]
    if S["n_cu"] == 6:
        lays = [("F.Cu", ["In1.Cu"], True, (0.15, 0.20)), ("In2.Cu", ["In1.Cu", "In3.Cu"], False, (0.15, 0.20, 0.22)),
                ("In3.Cu", ["In2.Cu", "In4.Cu"], False, (0.15, 0.20))]
    else:
        lays = [("In2.Cu", ["In1.Cu", "In3.Cu"], False, (0.12, 0.15, 0.20, 0.22)),
                ("In5.Cu", ["In4.Cu", "In6.Cu"], False, (0.12, 0.20))]
    c = []
    for lay, refs, m, ws in lays:
        for w in ws:
            for pp in POUR_P:
                c.append(dict(kind="pair", layer=lay, refs=refs, w=w, g=0.15, p=pp, mask=m, tag="pour_" + lay[:3]))
    return c


def key(cs):
    k = "%s_%s_w%.3g" % (cs["tag"], cs["kind"], cs["w"])
    if cs["kind"] == "pair":
        k += "_g%.3g_p%.3g" % (cs["g"], cs["p"])
    else:
        k += "_s%.3g" % (cs["s"] if cs["s"] is not None else GAP_NONE)
    return k + "_m%d" % int(bool(cs["mask"]))


def section(name, cs):
    import xsec
    w, lay, refs = cs["w"], cs["layer"], cs["refs"]
    if cs["kind"] == "pair":
        g, p = cs["g"], cs["p"]
        U = max(3.0, w * 2 + g / 2 + p + 2.0)
    else:
        s = cs["s"]
        U = max(3.0, w + (s if s else 0) + 2.0)
    order = [l[0] for l in STACKS[name]["layers"] if l[1] == "cu"]
    span = cs.get("span")
    if not span:
        idx = sorted(order.index(x) for x in [lay] + list(refs))
        span = (order[idx[0]], order[idx[-1]])
    X = xsec.Section(mask=cs["mask"], stack=xsec_stack(name), span=span, half_width=U,
                     materials=cs.get("materials"))
    if cs["kind"] == "pair":
        X.trace(lay, -g / 2 - w, -g / 2, "S1").trace(lay, g / 2, g / 2 + w, "S2")
        X.trace(lay, -U, -g / 2 - w - p, "GND").trace(lay, g / 2 + w + p, U, "GND")
    else:
        X.trace(lay, -w / 2, w / 2, "S1")
        if s is not None and s < GAP_NONE:
            X.trace(lay, -U, -w / 2 - s, "GND").trace(lay, w / 2 + s, U, "GND")
    for r in refs:
        X.plane(r)
    return X


def _solve(args):
    name, cs = args
    sys.path.insert(0, HERE)
    import numpy as np
    import lines
    t = time.time()
    r = section(name, cs).solve(lines.FREQS, h_cu=0.006)
    out = dict(cs, summary=r.summary(), seconds=round(time.time() - t, 1))
    out["materials"] = cs.get("materials")
    j = lambda f: int(np.argmin(abs(r.f - f)))
    m = r.mode["se" if "se" in r.mode else "odd"]
    zf = 2.0 if cs["kind"] == "pair" else 1.0
    out["z_1g"] = round(float(m["z0"][j(1e9)].real) * zf, 3)
    out["z_5g"] = round(float(m["z0"][j(5e9)].real) * zf, 3)
    out["eeff_1g"] = round(float(m["eeff"][j(1e9)]), 4)
    out["eeff_5g"] = round(float(m["eeff"][j(5e9)]), 4)
    out["db_mm_5g"] = round(float(m["a_db_mm"][j(5e9)]), 5)
    if cs["kind"] == "pair":
        e = r.mode["even"]
        out["zcomm_1g"] = round(float(e["z0"][j(1e9)].real) / 2, 3)
    return key(cs), out


def run(name, jobs=4, only=None, which="lines"):
    from multiprocessing import Pool
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    cs = [c for c in (pour_cases(name) if which == "pour" else cases(name)) if not only or any(o in key(c) for o in only)]
    path = os.path.join(DATA, "lines_%s.json" % name)
    old = json.load(open(path)) if os.path.exists(path) else {}
    todo = [c for c in cs if key(c) not in old]
    print("stacks: %d cases on %s, %d to solve, %d jobs" % (len(cs), name, len(todo), jobs), flush=True)
    with Pool(jobs) as P:
        for k, d in P.imap_unordered(_solve, [(name, c) for c in todo]):
            old[k] = d
            print("  %-44s Z %7.2f ohm  eeff %.3f  (%.0f s)" % (k, d["z_1g"], d["eeff_1g"], d["seconds"]), flush=True)
            json.dump(old, open(path + ".tmp", "w"), indent=0, sort_keys=True)
            os.replace(path + ".tmp", path)
    return old


def _interp_w(rows, target):
    """The width giving `target` ohm by linear interpolation in ln(w) over solved (w, z) rows."""
    rows = sorted(rows)
    for (w0, z0), (w1, z1) in zip(rows, rows[1:]):
        if (z0 - target) * (z1 - target) <= 0:
            a = (z0 - target) / (z0 - z1)
            return math.exp(math.log(w0) + a * (math.log(w1) - math.log(w0)))
    return None


def table(name):
    d = json.load(open(os.path.join(DATA, "lines_%s.json" % name)))
    out = []
    groups = {}
    for k, v in sorted(d.items()):
        g = (v["tag"], v["kind"], v.get("s"), v.get("g"), json.dumps(v.get("materials"), sort_keys=True))
        groups.setdefault(g, []).append(v)
    for (tag, kind, s, g, mat), vs in sorted(groups.items(), key=lambda x: str(x[0])):
        target = 100.0 if kind == "pair" else 50.0
        rows = [(v["w"], v["z_1g"]) for v in vs]
        wt = _interp_w(rows, target)
        lab = "%s %s %s" % (tag, kind, ("g %.2f" % g) if kind == "pair" else ("s %s" % s))
        out.append("%-34s %s  | %s ohm at %s" % (
            lab, "  ".join("w%.2f:%.1f/%.2f" % (v["w"], v["z_1g"], v["eeff_1g"]) for v in sorted(vs, key=lambda v: v["w"])),
            int(target), ("w = %.3f" % wt) if wt else "-"))
    return "\n".join(out)


def pour_table(name, target=100.0):
    """Zdiff (1 GHz) against the fill gap p, per layer and leg width, and the p that gives `target` (interpolated in p;
    "none" if no fill gap reaches it: a fill only lowers Zdiff)."""
    d = json.load(open(os.path.join(DATA, "lines_%s.json" % name)))
    rows = {}
    for k, v in d.items():
        if v["tag"].startswith("pour_"):
            rows.setdefault((v["layer"], v["w"], v["g"]), []).append((v["p"], v["z_1g"]))
    out = []
    for (lay, w, g), r in sorted(rows.items()):
        r.sort()
        pz = None
        for (p0, z0), (p1, z1) in zip(r, r[1:]):
            if (z0 - target) * (z1 - target) <= 0 and z1 != z0:
                pz = p0 + (target - z0) / (z1 - z0) * (p1 - p0)
                break
        out.append("%-7s w %.2f g %.2f  %s  | %d ohm at p = %s" % (
            lay, w, g, "  ".join("p%s:%.1f" % ("-" if p >= GAP_NONE else "%.3g" % p, z) for p, z in r), int(target),
            ("%.3f" % pz) if pz is not None else "none (max %.1f, no fill)" % r[-1][1]))
    return "\n".join(out)


def check():
    sys.path.insert(0, HERE)
    import xsec
    assert [tuple(x) for x in STACKS["JLC06161H-7628"]["layers"]] == [tuple(x) for x in xsec.STACK], "6L != xsec.STACK"
    for nm, S in STACKS.items():
        tot = sum(l[2] for l in S["layers"])
        assert abs(tot - S["total_mm"]) < 2e-4, (nm, tot)
        assert sum(1 for l in S["layers"] if l[1] == "cu") == S["n_cu"]
    a, b = STACKS["JLC06161H-7628"]["layers"], STACKS["JLC08161H-7628"]["layers"]
    same = lambda x, y: [l[1:] for l in x] == [l[1:] for l in y]       # (the dielectrics' names differ)
    assert same(a[:3], b[:3]), "F/pp/In1 differ"
    assert same(a[-3:], b[-3:]), "B/pp/its plane differ"
    assert name_for("DroneChirp-TXR", "8") == "JLC06161H-7628"
    assert name_for("DroneChirp-TXR") == "JLC06161H-7628" and name_for("DroneChirp-ECP5", "6") == "JLC06161H-7628"
    assert name_for("DroneChirp-ECP5", "8") == "JLC08161H-7628"
    assert copper("JLC08161H-7628") == ["F.Cu"] + ["In%d.Cu" % k for k in range(1, 7)] + ["B.Cu"]
    print("stacks: check OK (6L table == xsec.STACK; F-pp-In1 and In6/In4-pp-B identical on both stacks; "
          "totals %.4f / %.4f mm)" % (sum(l[2] for l in a), sum(l[2] for l in b)))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=["check", "solve", "table", "pour-table", "which"])
    ap.add_argument("name", nargs="?", default="JLC08161H-7628")
    ap.add_argument("-j", "--jobs", type=int, default=4)
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--set", default="lines", choices=["lines", "pour"], help="pour: the pairs' fill gap (pour_cases)")
    a = ap.parse_args()
    if a.cmd == "check":
        check()
    elif a.cmd == "solve":
        run(a.name, a.jobs, a.only, a.set)
    elif a.cmd == "table":
        print(table(a.name))
    elif a.cmd == "pour-table":
        print(pour_table(a.name))
    else:
        print(BOARD_NAME, name_for())
