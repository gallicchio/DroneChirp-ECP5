#!/usr/bin/env python3
"""The 8-layer routing trial's build tree (layout agent 4, 2026-11-26; Layout agent 9, 2026-11-27: the recommended
stack).  A TRIAL only: the 6-layer path stays intact.

    python3 tools/route_l8tree.py [--stack jlc7628|s4|6] [--src TREE] [DEST]      (default build/l8/tree)

Copies gen/ and tools/ (from the repo, or from a frozen tree --src, so the 8-layer arm runs the same code as its 6-layer
control) to DEST, and sim/ with sim/pi copied (for the 8-layer PI stack) and the rest linked; links every other
top-level entry of the source, then rewrites the copy for eight copper layers.

--stack jlc7628 (default; docs/STACK_8LAYER_PLAN.md 1.3, JLCPCB's JLC08161H-7628, sim/em_lib/stacks.py):

    F.Cu 35 um | 7628 0.2104 | In1 GND | core 0.2 | In2 sig | 7628 0.2104 | In3 GND | core 0.2 | In4 supplies
    | 7628 0.2104 | In5 sig | core 0.2 | In6 GND | 7628 0.2104 | B.Cu 35 um

  - the router's layers F, In2, B, In5, In4: indices 0-2 keep their meaning, 3 is In5 (where the six-layer board's
    In3 was: every plan the code lays on index 3 lands on In5), 4 is In4 (new).  A search pays IN4_SIG_COST (5.0, Costas's
    figure; DRONECHIRP_IN4_SIG_COST) a step on In4 unless its layer-cost table names index 4: the rails' (ANY) and the
    power hops' (OUTER) tables put it first.  Every default layer set gets index 4;
  - In1, In3 and In6 solid GND planes (In6 in the six-layer In4's place, In3 new); GND fills on F, In2, In4, In5, B;
  - the supplies' pours move to In4: the zone's In2 pours (IN2_POURS), the digital region's +3V3 pour and the core's
    +1V2 island (dig_pours' In3 copper).  VCCIO's +3V3 island under the core stays on In2 (it would overlap +1V2's on one
    layer; the BGA plan keeps In2 there);
  - HOP_PLAN off by default (the clock column's planned F/In2/B hops become searched hops, In4 first; plan item 11);
  - the slots' bridges: no fill on F, In2-In6 and B (In1 alone whole), the thermal check's width-step option (In3 cut);
  - launch voids on In1-In6 and B; BGA_FANOUT on all eight layers;
  - antipads off (gen/antipads.py's indices are the six-layer stack's; its holes are fill-only rule areas laid after
    routing, so the routing is not changed; an 8-layer antipad plan is item 3's);
  - the gates' tools: launch_check --gnss-keepout's stack and planes, sim/pi/stack.py's layers (dc.py).
  Not changed (the trial's scope): the In2 50 ohm width (0.22 mm; 0.17 on this stack), the IN2 rule (its In3 part now
  keeps In2 legs off In5 copper, which costs a little In5), pair widths, the planned copper's coordinates.

--stack s4: the 2026-11-26 trial's assumed stack (F | GND | S | S | S | S | GND | B: six router layers, In4/In5 signal
only, no fill), as before.

Run with the campaign's settings from DEST:  cd DEST && env ... tools/route_campaign.sh TAG ...
"""
import argparse, os, re, shutil, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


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


def copy_tree(src):
    if os.path.exists(DEST):
        shutil.rmtree(DEST)
    os.makedirs(DEST)
    for name in os.listdir(src):
        s = os.path.realpath(os.path.join(src, name))
        if name in ("gen", "tools"):
            shutil.copytree(s, os.path.join(DEST, name), ignore=shutil.ignore_patterns("__pycache__"))
        elif name == "sim":
            os.makedirs(os.path.join(DEST, "sim"))
            for n2 in os.listdir(s):
                s2 = os.path.join(s, n2)
                if n2 == "pi":
                    shutil.copytree(s2, os.path.join(DEST, "sim", "pi"), ignore=shutil.ignore_patterns("__pycache__"))
                else:
                    os.symlink(s2, os.path.join(DEST, "sim", n2))
        else:
            os.symlink(s, os.path.join(DEST, name))


STACKUP6 = '''STACKUP = [("F.Cu", "copper", 0.035), ("dielectric 1", "prepreg", 0.2104),
           ("In1.Cu", "copper", 0.0152), ("dielectric 2", "core", 0.4),
           ("In2.Cu", "copper", 0.0152), ("dielectric 3", "prepreg", 0.2028),
           ("In3.Cu", "copper", 0.0152), ("dielectric 4", "core", 0.4),
           ("In4.Cu", "copper", 0.0152), ("dielectric 5", "prepreg", 0.2104),
           ("B.Cu", "copper", 0.035)]'''


def board_common(stackup):
    edit("gen/board.py", [
        (STACKUP6, stackup),
        ('board.SetCopperLayerCount(6)', 'board.SetCopperLayerCount(8)'),
        ('for name in ("In1.Cu", "In2.Cu", "In3.Cu", "In4.Cu"):', 'for name in ("In1.Cu", "In2.Cu", "In3.Cu", "In4.Cu", "In5.Cu", "In6.Cu"):'),
        ('for layer in (pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.In3_Cu, pcbnew.In4_Cu, pcbnew.B_Cu):',
         'for layer in (pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.In3_Cu, pcbnew.In4_Cu, pcbnew.In5_Cu, pcbnew.In6_Cu, pcbnew.B_Cu):'),
    ])
    edit("gen/board_info.py", [('PCB_LAYERS = 6 ', 'PCB_LAYERS = 8 ')])


def jlc7628():
    # ---- the router: F, In2, B, In5, In4 ---------------------------------------------------------------------------
    edit("gen/router.py", [
        ('LAYERS = ["F.Cu", "In2.Cu", "B.Cu", "In3.Cu"]', 'LAYERS = ["F.Cu", "In2.Cu", "B.Cu", "In5.Cu", "In4.Cu"]'),
        ('NL = len(LAYERS)\n',
         'NL = len(LAYERS)\n'
         '# (route_l8tree, JLC08161H-7628) index 4 is In4, the supplies\' layer: a search pays IN4_SIG_COST a step there unless\n'
         '# its layer-cost table names index 4\n'
         'import os as _os8\n'
         'IN4_SIG_COST = float(_os8.environ.get("DRONECHIRP_IN4_SIG_COST", "5.0"))\n'
         'LC_DEFAULT = [1.0, 1.0, 1.0, 1.0, IN4_SIG_COST]\n'),
        ('DIR_PENALTY = {0: (1.0, 1.0), 1: (1.0, 1.3), 2: (1.3, 1.0), 3: (1.3, 1.0)}',
         'DIR_PENALTY = {0: (1.0, 1.0), 1: (1.0, 1.3), 2: (1.3, 1.0), 3: (1.3, 1.0), 4: (1.0, 1.0)}'),
        ('vg0, vg1, vg2, vg3 = vg ', 'vg0, vg1, vg2, vg3, vg4 = vg '),
        ('not vg0[k] and not vg1[k] and not vg2[k] and not vg3[k]:',
         'not vg0[k] and not vg1[k] and not vg2[k] and not vg3[k] and not vg4[k]:'),
        ('lc = layer_cost.get(L, 1.0) if layer_cost else 1.0', 'lc = layer_cost.get(L, LC_DEFAULT[L]) if layer_cost else LC_DEFAULT[L]'),
    ])
    edit("gen/negotiate.py", [
        ('lc = layer_cost.get(L, 1.0) if layer_cost else 1.0',
         'lc = layer_cost.get(L, RR.LC_DEFAULT[L]) if layer_cost else RR.LC_DEFAULT[L]'),
        ('def neg_route_net(R, S, net, width, P, hist, layers=(0, 1, 2, 3),',
         'def neg_route_net(R, S, net, width, P, hist, layers=(0, 1, 2, 3, 4),'),
    ])
    edit("gen/routing.py", [
        ('LAYERS = [pcbnew.F_Cu, pcbnew.In2_Cu, pcbnew.B_Cu, pcbnew.In3_Cu]',
         'LAYERS = [pcbnew.F_Cu, pcbnew.In2_Cu, pcbnew.B_Cu, pcbnew.In5_Cu, pcbnew.In4_Cu]'),
        ('LIDX = {pcbnew.F_Cu: 0, pcbnew.In2_Cu: 1, pcbnew.B_Cu: 2, pcbnew.In3_Cu: 3}',
         'LIDX = {pcbnew.F_Cu: 0, pcbnew.In2_Cu: 1, pcbnew.B_Cu: 2, pcbnew.In5_Cu: 3, pcbnew.In4_Cu: 4}'),
        ('            return [0, 1, 2, 3]\n', '            return [0, 1, 2, 3, 4]\n'),
        ('0.0), [0, 1, 2, 3], clear=0.3, what="npth")', '0.0), [0, 1, 2, 3, 4], clear=0.3, what="npth")'),
        ('size[0] / 2), [0, 1, 2, 3], plane=True, what="via")', 'size[0] / 2), [0, 1, 2, 3, 4], plane=True, what="via")'),
        ('layers=(0, 1, 2, 3)', 'layers=(0, 1, 2, 3, 4)', 2),
    ])
    edit("gen/bga.py", [('LAYER_NAME = {F: "F.Cu", IN2: "In2.Cu", B: "B.Cu", IN3: "In3.Cu"}',
                         'LAYER_NAME = {F: "F.Cu", IN2: "In2.Cu", B: "B.Cu", IN3: "In5.Cu"}')])
    # ---- routes.py: planes, pours, voids, keep-outs, layer sets and costs -----------------------------------------
    p = os.path.join(DEST, "gen/routes.py")
    t = open(p).read()
    t = sub(t, 'pcbnew.In4_Cu, pcbnew.B_Cu) if BRIDGE_FB', 'pcbnew.In4_Cu, pcbnew.In5_Cu, pcbnew.In6_Cu, pcbnew.B_Cu) if BRIDGE_FB',
            1, "routes")
    t = sub(t, 'else (pcbnew.In2_Cu, pcbnew.In3_Cu, pcbnew.In4_Cu))',
            'else (pcbnew.In2_Cu, pcbnew.In3_Cu, pcbnew.In4_Cu, pcbnew.In5_Cu, pcbnew.In6_Cu))', 1, "routes")
    t = sub(t, 'for layer in (pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.In3_Cu, pcbnew.In4_Cu, pcbnew.B_Cu):',
            'for layer in (pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.In3_Cu, pcbnew.In4_Cu, pcbnew.In5_Cu, pcbnew.In6_Cu, pcbnew.B_Cu):',
            1, "routes")
    t = sub(t, '''    R.zone("GND", pcbnew.In4_Cu, whole, priority=0, clearance=0.2, min_width=0.2, item=False, name="GND plane In4", connect="solid")
    R.zone("GND", pcbnew.In3_Cu, whole, priority=0, clearance=0.2, min_width=0.25, item=False, name="GND In3", connect="solid")''',
            '''    # (route_l8tree, JLC08161H-7628) In3 and In6 solid planes; In4 (the supplies) and In5 (signals) GND fills
    R.zone("GND", pcbnew.In6_Cu, whole, priority=0, clearance=0.2, min_width=0.2, item=False, name="GND plane In6", connect="solid")
    R.zone("GND", pcbnew.In3_Cu, whole, priority=0, clearance=0.2, min_width=0.2, item=False, name="GND plane In3", connect="solid")
    R.zone("GND", pcbnew.In5_Cu, whole, priority=0, clearance=0.2, min_width=0.25, item=False, name="GND In5", connect="solid")
    R.zone("GND", pcbnew.In4_Cu, whole, priority=0, clearance=0.2, min_width=0.25, item=False, name="GND In4", connect="solid")''',
            1, "routes")
    t = sub(t, 'pours = [(net, pcbnew.In2_Cu, p, 2 if "PLL" in net else 1, 0.2, 0.25, "thermal")',
            'pours = [(net, pcbnew.In4_Cu, p, 2 if "PLL" in net else 1, 0.2, 0.25, "thermal")', 1, "routes")
    t = sub(t, 'out.append((net, (pcbnew.In3_Cu if L == BGA.IN3 else pcbnew.In2_Cu), poly, 2, 0.15, 0.15, "solid"))',
            'out.append((net, (pcbnew.In4_Cu if L == BGA.IN3 else pcbnew.In2_Cu), poly, 2, 0.15, 0.15, "solid"))', 1, "routes")
    t = sub(t, 'out.append(("+3V3", pcbnew.In3_Cu, RT.Holed(outline, holes), 1, 0.2, 0.25, "thermal"))',
            'out.append(("+3V3", pcbnew.In4_Cu, RT.Holed(outline, holes), 1, 0.2, 0.25, "thermal"))', 1, "routes")
    t = sub(t, ', [0, 1, 2, 3], via=True)', ', [0, 1, 2, 3, 4], via=True)', 2, "routes")
    t = sub(t, '0.0), [0, 1, 2, 3],\n', '0.0), [0, 1, 2, 3, 4],\n', 1, "routes")
    t = sub(t, 'layers=(0, 1, 2, 3), layer_cost=OUTER', 'layers=(0, 1, 2, 3, 4), layer_cost=OUTER', 1, "routes")
    t = sub(t, 'def _feed_route(R, net, ends, w, layers=(0, 1, 2, 3), max_pop=600000):',
            'def _feed_route(R, net, ends, w, layers=(0, 1, 2, 3, 4), max_pop=600000):', 1, "routes")
    t = sub(t, 'layers = (0, 2) if sz > 1.2 + 1e-9 else (0, 1, 2, 3)', 'layers = (0, 2) if sz > 1.2 + 1e-9 else (0, 1, 2, 3, 4)',
            1, "routes")
    t = sub(t, 'for lay_set in ((layers,) if len(layers) == 4 else (layers, (0, 1, 2, 3))):',
            'for lay_set in ((layers,) if len(layers) == 5 else (layers, (0, 1, 2, 3, 4))):', 1, "routes")
    t = sub(t, 'copper[RR.NL - 1]', 'copper[3]', 1, "routes")
    t = sub(t, 'R.track(net, RR.NL - 1, q, t, 0.2)', 'R.track(net, 3, q, t, 0.2)', 1, "routes")
    t = sub(t, 'EXIT_LAYERS = {{"F": 0, "In2": 1, "B": 2, "In3": 3}[n]',
            'EXIT_LAYERS = {{"F": 0, "In2": 1, "B": 2, "In3": 3, "In5": 3}[n]', 1, "routes")
    t = sub(t, 'ANY = {0: 1.4, 1: 1.0, 2: 1.2, 3: 1.0}',
            'ANY = {0: 1.4, 1: 2.0, 2: 1.2, 3: 2.0, 4: 0.7}   # (route_l8tree: the rails on In4, then the outer layers)', 1, "routes")
    t = sub(t, 'OUTER = {0: 1.0, 1: 2.5, 2: 1.0, 3: 2.5}',
            'OUTER = {0: 1.0, 1: 2.5, 2: 1.0, 3: 2.5, 4: 0.8}   # (route_l8tree: the power hops on In4 first)', 1, "routes")
    t = sub(t, 'HOP_PLAN = os.environ.get("DRONECHIRP_HOP_PLAN", "1") == "1"',
            'HOP_PLAN = os.environ.get("DRONECHIRP_HOP_PLAN", "0") == "1"   # (route_l8tree: the hops searched, In4 first)',
            1, "routes")
    open(p, "w").write(t)
    edit("gen/antipads.py", [('ANTIPAD_R = float(os.environ.get("DRONECHIRP_ANTIPAD_R", "0.8"))',
                              'ANTIPAD_R = float(os.environ.get("DRONECHIRP_ANTIPAD_R", "0"))   # (route_l8tree: off on 8 layers)')])
    board_common('''STACKUP = [("F.Cu", "copper", 0.035), ("dielectric 1", "prepreg", 0.2104),
           ("In1.Cu", "copper", 0.0152), ("dielectric 2", "core", 0.2),
           ("In2.Cu", "copper", 0.0152), ("dielectric 3", "prepreg", 0.2104),
           ("In3.Cu", "copper", 0.0152), ("dielectric 4", "core", 0.2),
           ("In4.Cu", "copper", 0.0152), ("dielectric 5", "prepreg", 0.2104),
           ("In5.Cu", "copper", 0.0152), ("dielectric 6", "core", 0.2),
           ("In6.Cu", "copper", 0.0152), ("dielectric 7", "prepreg", 0.2104),
           ("B.Cu", "copper", 0.035)]                 # (route_l8tree: JLC08161H-7628, sim/em_lib/stacks.py)''')
    edit("gen/board.py", [
        ('''    for layer, name in ((pcbnew.In1_Cu, "GND In1"), (pcbnew.In4_Cu, "GND In4"), (pcbnew.F_Cu, "GND top"),
                        (pcbnew.In2_Cu, "GND In2"), (pcbnew.In3_Cu, "GND In3"), (pcbnew.B_Cu, "GND bottom")):''',
         '''    for layer, name in ((pcbnew.In1_Cu, "GND In1"), (pcbnew.In6_Cu, "GND In6"), (pcbnew.F_Cu, "GND top"),
                        (pcbnew.In2_Cu, "GND In2"), (pcbnew.In3_Cu, "GND In3"), (pcbnew.In4_Cu, "GND In4"),
                        (pcbnew.In5_Cu, "GND In5"), (pcbnew.B_Cu, "GND bottom")):'''),
    ])
    # ---- the gates' tools on the 8-layer board ----------------------------------------------------------------------
    edit("tools/launch_check.py", [
        ('planes = {L: f for L, f in _ground_fills(pcb).items() if L in ("In1.Cu", "In3.Cu", "In4.Cu")}',
         'planes = {L: f for L, f in _ground_fills(pcb).items() if L in ("In1.Cu", "In3.Cu", "In6.Cu")}'),
        ('stack = ["F.Cu", "In1.Cu", "In2.Cu", "In3.Cu", "In4.Cu", "B.Cu"]',
         'stack = ["F.Cu", "In1.Cu", "In2.Cu", "In3.Cu", "In4.Cu", "In5.Cu", "In6.Cu", "B.Cu"]'),
    ])
    edit("sim/pi/stack.py", [
        ('LAYERS = ["F.Cu", "In1.Cu", "In2.Cu", "In3.Cu", "In4.Cu", "B.Cu"]',
         'LAYERS = ["F.Cu", "In1.Cu", "In2.Cu", "In3.Cu", "In4.Cu", "In5.Cu", "In6.Cu", "B.Cu"]   # (route_l8tree: JLC08161H-7628)'),
        ('CU_T = {"F.Cu": 0.035, "In1.Cu": 0.0152, "In2.Cu": 0.0152, "In3.Cu": 0.0152, "In4.Cu": 0.0152, "B.Cu": 0.035}',
         'CU_T = {"F.Cu": 0.035, "In1.Cu": 0.0152, "In2.Cu": 0.0152, "In3.Cu": 0.0152, "In4.Cu": 0.0152, "In5.Cu": 0.0152,\n'
         '        "In6.Cu": 0.0152, "B.Cu": 0.035}'),
        ('DIEL = [0.2104, 0.4, 0.2028, 0.4, 0.2104]', 'DIEL = [0.2104, 0.2, 0.2104, 0.2, 0.2104, 0.2, 0.2104]'),
    ])


def s4():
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
    p = os.path.join(DEST, "gen/routes.py")
    t = open(p).read()
    # (the long-nets helper, 2026-11-27: part B made BRIDGE_LAYERS F, In2-In4, B, or the old three with DRONECHIRP_BRIDGE_FB=0)
    t = sub(t, 'pcbnew.In4_Cu, pcbnew.B_Cu) if BRIDGE_FB', 'pcbnew.In4_Cu, pcbnew.In5_Cu, pcbnew.In6_Cu, pcbnew.B_Cu) if BRIDGE_FB',
            1, "routes")
    t = sub(t, 'else (pcbnew.In2_Cu, pcbnew.In3_Cu, pcbnew.In4_Cu))', 'else (pcbnew.In2_Cu, pcbnew.In3_Cu, pcbnew.In4_Cu, pcbnew.In5_Cu, pcbnew.In6_Cu))',
            1, "routes")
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
    costs = {"TOP": "2.0, 5: 2.0", "BOT": "1.3, 5: 1.3", "ANY": "1.0, 5: 1.0", "HEAT_COST": "1.2, 5: 1.2",
             "HEAT_BOT": "IN2_SIG_COST, 5: IN2_SIG_COST", "DIG_SIG": "1.0, 5: 1.0", "DIG_TOP": "2.0, 5: 2.0",
             "INNER": "1.0, 5: 1.0", "OUTER": "2.5, 5: 2.5"}
    for name, add in costs.items():
        m = re.search(r"^%s = \{([^}]*)\}" % name, t, re.M)
        if not m:
            raise SystemExit("route_l8tree: no %s table" % name)
        t = t[:m.end(1)] + ", 4: " + add + t[m.end(1):]
    open(p, "w").write(t)
    board_common('''STACKUP = [("F.Cu", "copper", 0.035), ("dielectric 1", "prepreg", 0.2104),
           ("In1.Cu", "copper", 0.0152), ("dielectric 2", "core", 0.2),
           ("In2.Cu", "copper", 0.0152), ("dielectric 3", "prepreg", 0.2),
           ("In3.Cu", "copper", 0.0152), ("dielectric 4", "core", 0.2),
           ("In4.Cu", "copper", 0.0152), ("dielectric 5", "prepreg", 0.2),
           ("In5.Cu", "copper", 0.0152), ("dielectric 6", "core", 0.2),
           ("In6.Cu", "copper", 0.0152), ("dielectric 7", "prepreg", 0.2104),
           ("B.Cu", "copper", 0.035)]                 # (route_l8tree: the 8-layer TRIAL's assumed stack)''')
    edit("gen/board.py", [('(pcbnew.In4_Cu, "GND In4")', '(pcbnew.In6_Cu, "GND In6")')])


def main():
    global DEST
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("dest", nargs="?", default=os.path.join(ROOT, "build", "l8", "tree"))
    ap.add_argument("--stack", choices=["jlc7628", "s4", "6"], default="jlc7628",
                    help="6: the copy alone, unchanged (a 6-layer control made the same way)")
    ap.add_argument("--src", default=ROOT, help="the tree to copy gen/ and tools/ from (default: the repo)")
    a = ap.parse_args()
    DEST = os.path.abspath(a.dest)
    copy_tree(os.path.abspath(a.src))
    {"jlc7628": jlc7628, "s4": s4, "6": lambda: None}[a.stack]()
    print("route_l8tree: %s (--stack %s; gen/ and tools/ copied from %s and rewritten for 8 layers; the rest linked)"
          % (DEST, a.stack, os.path.abspath(a.src)))


DEST = None
if __name__ == "__main__":
    main()
