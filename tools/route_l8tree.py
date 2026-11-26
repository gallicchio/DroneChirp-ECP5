#!/usr/bin/env python3
"""The 8-layer first-pass trial's build tree (layout agent 4, 2026-11-26; the coordinator's pre-approval: a TRIAL only,
the 6-layer path stays intact).

    python3 tools/route_l8tree.py [DEST]        (default build/l8/tree)

Copies gen/ and tools/ to DEST and links every other top-level entry of the repo, then rewrites the copy for eight
copper layers.  The copy's stack (an assumption until JLCPCB's 8-layer table is in hand, docs/TO_FETCH.md):

    F.Cu 35 um | 7628 0.2104 mm | In1 GND | core 0.2 | In2 sig | pp 0.2 | In3 sig | core 0.2 | In4 sig (new)
    | pp 0.2 | In5 sig (new) | core 0.2 | In6 GND | 7628 0.2104 mm | B.Cu 35 um

F over In1 at 0.2104 mm and B over In6 at 0.2104 mm are as on JLC06161H-7628, so the RF block's F lines and B lines keep
their geometry; In2/In3 move (the In2 RF crossings' reference distances change; not judged in a routing trial).
The router gets two more routing layers, indices 4 (In4.Cu, horizontal-leaning like In2) and 5 (In5.Cu, vertical like
In3); every layer-cost table gives them their inner neighbours' costs; vias need all six free; the second ground plane
moves from In4 to In6; the new layers get no fill (signal only).  The BGA escape plan (gen/bga.py) is unchanged: the
router reaches the new layers from the escapes' end vias.  Run with DRONECHIRP_FIRST_ONLY=1 from DEST:

    cd DEST && env ... DRONECHIRP_OUT=<dir> python3 gen/board.py
"""
import os, re, shutil, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEST = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "build", "l8", "tree"))


def sub(text, old, new, count=1, fn=""):
    n = text.count(old)
    if n != count:
        raise SystemExit("route_l8tree: %s: %r found %d times, expected %d" % (fn, old[:70], n, count))
    return text.replace(old, new)


def edit(rel, pairs):
    p = os.path.join(DEST, rel)
    t = open(p).read()
    for item in pairs:
        old, new = item[0], item[1]
        cnt = item[2] if len(item) > 2 else 1
        t = sub(t, old, new, cnt, rel)
    open(p, "w").write(t)


def main():
    if os.path.exists(DEST):
        shutil.rmtree(DEST)
    os.makedirs(DEST)
    for name in os.listdir(ROOT):
        src = os.path.join(ROOT, name)
        if name in ("gen", "tools"):
            shutil.copytree(src, os.path.join(DEST, name), ignore=shutil.ignore_patterns("__pycache__"))
        else:
            os.symlink(src, os.path.join(DEST, name))
    # ---- the router ---------------------------------------------------------------------------------------
    edit("gen/router.py", [
        ('LAYERS = ["F.Cu", "In2.Cu", "B.Cu", "In3.Cu"]', 'LAYERS = ["F.Cu", "In2.Cu", "B.Cu", "In3.Cu", "In4.Cu", "In5.Cu"]'),
        ('DIR_PENALTY = {0: (1.0, 1.0), 1: (1.0, 1.3), 2: (1.3, 1.0), 3: (1.3, 1.0)}',
         'DIR_PENALTY = {0: (1.0, 1.0), 1: (1.0, 1.3), 2: (1.3, 1.0), 3: (1.3, 1.0), 4: (1.0, 1.3), 5: (1.3, 1.0)}'),
        ('vg0, vg1, vg2, vg3 = vg ', 'vg0, vg1, vg2, vg3, vg4, vg5 = vg '),
        ('not vg0[k] and not vg1[k] and not vg2[k] and not vg3[k]:',
         'not vg0[k] and not vg1[k] and not vg2[k] and not vg3[k] and not vg4[k] and not vg5[k]:'),
    ])
    edit("gen/routing.py", [
        ('LAYERS = [pcbnew.F_Cu, pcbnew.In2_Cu, pcbnew.B_Cu, pcbnew.In3_Cu]',
         'LAYERS = [pcbnew.F_Cu, pcbnew.In2_Cu, pcbnew.B_Cu, pcbnew.In3_Cu, pcbnew.In4_Cu, pcbnew.In5_Cu]'),
        ('LIDX = {pcbnew.F_Cu: 0, pcbnew.In2_Cu: 1, pcbnew.B_Cu: 2, pcbnew.In3_Cu: 3}',
         'LIDX = {pcbnew.F_Cu: 0, pcbnew.In2_Cu: 1, pcbnew.B_Cu: 2, pcbnew.In3_Cu: 3, pcbnew.In4_Cu: 4, pcbnew.In5_Cu: 5}'),
        ('            return [0, 1, 2, 3]\n', '            return [0, 1, 2, 3, 4, 5]\n'),
        ('0.0), [0, 1, 2, 3], clear=0.3, what="npth")', '0.0), [0, 1, 2, 3, 4, 5], clear=0.3, what="npth")'),
        ('size[0] / 2), [0, 1, 2, 3], plane=True, what="via")', 'size[0] / 2), [0, 1, 2, 3, 4, 5], plane=True, what="via")'),
        ('layers=(0, 1, 2, 3)', 'layers=(0, 1, 2, 3, 4, 5)', 2),
    ])
    # ---- routes.py: planes, voids, keep-outs, layer costs ------------------------------------------------------
    p = os.path.join(DEST, "gen/routes.py")
    t = open(p).read()
    t = sub(t, 'BRIDGE_LAYERS = (pcbnew.In2_Cu, pcbnew.In3_Cu, pcbnew.In4_Cu)',
            'BRIDGE_LAYERS = (pcbnew.In2_Cu, pcbnew.In3_Cu, pcbnew.In4_Cu, pcbnew.In5_Cu, pcbnew.In6_Cu)', 1, "routes")
    t = sub(t, 'for layer in (pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.In3_Cu, pcbnew.In4_Cu, pcbnew.B_Cu):',
            'for layer in (pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.In3_Cu, pcbnew.In4_Cu, pcbnew.In5_Cu, pcbnew.In6_Cu, pcbnew.B_Cu):',
            1, "routes")
    t = sub(t, 'R.zone("GND", pcbnew.In4_Cu, whole, priority=0, clearance=0.2, min_width=0.2, item=False, name="GND plane In4"',
            'R.zone("GND", pcbnew.In6_Cu, whole, priority=0, clearance=0.2, min_width=0.2, item=False, name="GND plane In6"',
            1, "routes")
    t = sub(t, ', [0, 1, 2, 3], via=True)', ', [0, 1, 2, 3, 4, 5], via=True)', 2, "routes")
    t = sub(t, '0.0), [0, 1, 2, 3],\n', '0.0), [0, 1, 2, 3, 4, 5],\n', 1, "routes")
    t = sub(t, 'layers=(0, 1, 2, 3), layer_cost=OUTER', 'layers=(0, 1, 2, 3, 4, 5), layer_cost=OUTER', 1, "routes")
    t = sub(t, 'layers = (0, 2) if sz > 1.2 + 1e-9 else (0, 1, 2, 3)', 'layers = (0, 2) if sz > 1.2 + 1e-9 else (0, 1, 2, 3, 4, 5)',
            1, "routes")
    t = sub(t, 'for lay_set in ((layers,) if len(layers) == 4 else (layers, (0, 1, 2, 3))):',
            'for lay_set in ((layers,) if len(layers) == 6 else (layers, (0, 1, 2, 3, 4, 5))):', 1, "routes")
    t = sub(t, 'copper[RR.NL - 1]', 'copper[3]', 1, "routes")
    t = sub(t, 'R.track(net, RR.NL - 1, q, t, 0.2)', 'R.track(net, 3, q, t, 0.2)', 1, "routes")
    t = sub(t, 'EXIT_LAYERS = {{"F": 0, "In2": 1, "B": 2, "In3": 3}[n]', 'EXIT_LAYERS = {{"F": 0, "In2": 1, "B": 2, "In3": 3, "In4": 4, "In5": 5}[n]',
            1, "routes")
    # the layer-cost tables: the new layers at their inner neighbours' cost
    costs = {"TOP": "2.0, 5: 2.0", "BOT": "1.3, 5: 1.3", "ANY": "1.0, 5: 1.0", "HEAT_COST": "1.2, 5: 1.2",
             "HEAT_BOT": "IN2_SIG_COST, 5: IN2_SIG_COST", "DIG_SIG": "1.0, 5: 1.0", "DIG_TOP": "2.0, 5: 2.0",
             "INNER": "1.0, 5: 1.0", "OUTER": "2.5, 5: 2.5"}
    for name, add in costs.items():
        m = re.search(r"^%s = \{([^}]*)\}" % name, t, re.M)
        if not m:
            raise SystemExit("route_l8tree: no %s table" % name)
        t = t[:m.end(1)] + ", 4: " + add + t[m.end(1):]
    open(p, "w").write(t)
    # ---- the board: eight copper layers ----------------------------------------------------------------------
    edit("gen/board.py", [
        ('''STACKUP = [("F.Cu", "copper", 0.035), ("dielectric 1", "prepreg", 0.2104),
           ("In1.Cu", "copper", 0.0152), ("dielectric 2", "core", 0.4),
           ("In2.Cu", "copper", 0.0152), ("dielectric 3", "prepreg", 0.2028),
           ("In3.Cu", "copper", 0.0152), ("dielectric 4", "core", 0.4),
           ("In4.Cu", "copper", 0.0152), ("dielectric 5", "prepreg", 0.2104),
           ("B.Cu", "copper", 0.035)]''',
         '''STACKUP = [("F.Cu", "copper", 0.035), ("dielectric 1", "prepreg", 0.2104),
           ("In1.Cu", "copper", 0.0152), ("dielectric 2", "core", 0.2),
           ("In2.Cu", "copper", 0.0152), ("dielectric 3", "prepreg", 0.2),
           ("In3.Cu", "copper", 0.0152), ("dielectric 4", "core", 0.2),
           ("In4.Cu", "copper", 0.0152), ("dielectric 5", "prepreg", 0.2),
           ("In5.Cu", "copper", 0.0152), ("dielectric 6", "core", 0.2),
           ("In6.Cu", "copper", 0.0152), ("dielectric 7", "prepreg", 0.2104),
           ("B.Cu", "copper", 0.035)]                 # (route_l8tree: the 8-layer TRIAL's assumed stack)'''),
        ('board.SetCopperLayerCount(6)', 'board.SetCopperLayerCount(8)'),
        ('for name in ("In1.Cu", "In2.Cu", "In3.Cu", "In4.Cu"):', 'for name in ("In1.Cu", "In2.Cu", "In3.Cu", "In4.Cu", "In5.Cu", "In6.Cu"):'),
        ('(pcbnew.In4_Cu, "GND In4")', '(pcbnew.In6_Cu, "GND In6")'),
        ('for layer in (pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.In3_Cu, pcbnew.In4_Cu, pcbnew.B_Cu):',
         'for layer in (pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.In3_Cu, pcbnew.In4_Cu, pcbnew.In5_Cu, pcbnew.In6_Cu, pcbnew.B_Cu):'),
    ])
    edit("gen/board_info.py", [('PCB_LAYERS = 6 ', 'PCB_LAYERS = 8 ')])
    print("route_l8tree: %s (gen/ and tools/ copied and rewritten for 8 layers; the rest linked)" % DEST)


if __name__ == "__main__":
    main()
