"""stack.py - DroneChirp-ECP5's copper stack-up, in one place (parity item P31; docs/STACK_8LAYER_PLAN.md 1.3).

    DRONECHIRP_LAYERS=8 (the default since 2026-11-27): JLCPCB's JLC08161H-7628, 1.6028 mm,

        F.Cu 35 um | 7628 0.2104 | In1 GND | core 0.2 | In2 sig | 7628 0.2104 | In3 GND | core 0.2 | In4 supplies
        | 7628 0.2104 | In5 sig | core 0.2 | In6 GND | 7628 0.2104 | B.Cu 35 um

      the same 0.2104 mm of 7628 under F and over B as the 6-layer stack, so every F/B geometry carries over; In2 is a
      GND/GND stripline (In1 0.2 mm above, In3 0.2104 below), In5 the mirror image under In4 (the split supply plane).
    DRONECHIRP_LAYERS=6: JLCPCB's JLC06161H-7628, the board as built until 2026-11-27 (a fallback).

The router's layers keep their indices on both stacks: 0 F.Cu, 1 In2.Cu, 2 B.Cu, 3 the second inner signal layer (In5
on 8 layers, In3 on 6), and on 8 layers 4 In4.Cu, the supplies' layer, where a signal pays IN4_SIG_COST a step unless
its layer-cost table names index 4 (the rails and the power hops put it first).  Every plan the code lays on index 3
lands on In5 on 8 layers.  The geometries are sim/em_lib/stacks.py's 2D solves (data/lines_JLC08161H-7628.json).
This module needs no pcbnew: gen/project.py and gen/board_info.py read it too.
"""
import os

N_CU = int(os.environ.get("DRONECHIRP_LAYERS", "8"))
if N_CU not in (6, 8):
    raise SystemExit("gen/stack.py: DRONECHIRP_LAYERS is 6 or 8, not %r" % os.environ.get("DRONECHIRP_LAYERS"))
L8 = N_CU == 8
NAME = "JLC08161H-7628" if L8 else "JLC06161H-7628"

STACKUP6 = [("F.Cu", "copper", 0.035), ("dielectric 1", "prepreg", 0.2104),
            ("In1.Cu", "copper", 0.0152), ("dielectric 2", "core", 0.4),
            ("In2.Cu", "copper", 0.0152), ("dielectric 3", "prepreg", 0.2028),
            ("In3.Cu", "copper", 0.0152), ("dielectric 4", "core", 0.4),
            ("In4.Cu", "copper", 0.0152), ("dielectric 5", "prepreg", 0.2104),
            ("B.Cu", "copper", 0.035)]
STACKUP8 = [("F.Cu", "copper", 0.035), ("dielectric 1", "prepreg", 0.2104),
            ("In1.Cu", "copper", 0.0152), ("dielectric 2", "core", 0.2),
            ("In2.Cu", "copper", 0.0152), ("dielectric 3", "prepreg", 0.2104),
            ("In3.Cu", "copper", 0.0152), ("dielectric 4", "core", 0.2),
            ("In4.Cu", "copper", 0.0152), ("dielectric 5", "prepreg", 0.2104),
            ("In5.Cu", "copper", 0.0152), ("dielectric 6", "core", 0.2),
            ("In6.Cu", "copper", 0.0152), ("dielectric 7", "prepreg", 0.2104),
            ("B.Cu", "copper", 0.035)]
STACKUP = STACKUP8 if L8 else STACKUP6
CU = [n for n, kind, _ in STACKUP if kind == "copper"]          # top down
INNER = CU[1:-1]
# the solid ground planes (In1 whole across every slot bridge; In3 and In6 cut over the bridges on 8 layers)
PLANES = ("In1.Cu", "In3.Cu", "In6.Cu") if L8 else ("In1.Cu", "In4.Cu")
GND_ONLY = PLANES                                                  # layers that carry nothing but GND
POWER = "In4.Cu" if L8 else None                                   # the supplies' layer (a split plane)
# the plane each outer layer's lines reference, and the plane B's fast nets see (antipads, return vias)
REF_F, REF_B = "In1.Cu", ("In6.Cu" if L8 else "In4.Cu")
# the router's layers by index (gen/router.LAYERS, gen/routing.LAYERS)
ROUTER = ["F.Cu", "In2.Cu", "B.Cu", "In5.Cu", "In4.Cu"] if L8 else ["F.Cu", "In2.Cu", "B.Cu", "In3.Cu"]
NL = len(ROUTER)
ALL = tuple(range(NL))                     # every router layer (on 8 layers In4 too, at IN4_SIG_COST for a signal)
SIG4 = (0, 1, 2, 3)                        # the four signal layers
L3_NAME = ROUTER[3]                        # index 3's layer: "In5.Cu" (8) / "In3.Cu" (6)
IN4 = 4 if L8 else None                    # In4's router index (8 layers only)
IN4_SIG_COST = float(os.environ.get("DRONECHIRP_IN4_SIG_COST", "5.0"))   # Costas's figure (CostasLink-FMC gen/stack.py)
LC_DEFAULT = [1.0, 1.0, 1.0, 1.0] + ([IN4_SIG_COST] if L8 else [])      # a layer a cost table leaves out
DIR_PENALTY = {0: (1.0, 1.0), 1: (1.0, 1.3), 2: (1.3, 1.0), 3: (1.3, 1.0)}   # In3 / In5 across In2, as B.Cu
if L8:
    DIR_PENALTY[4] = (1.0, 1.0)
# the supplies' pours: the zone's (6 layers In2), the digital region's +3V3 and the core's +1V2 island (6 layers In3)
POUR_ZONE = "In4.Cu" if L8 else "In2.Cu"
POUR_DIG = "In4.Cu" if L8 else "In3.Cu"
# In2's lower reference: In3 on both stacks (6 layers: a GND fill other nets' In3 copper can cut; 8: a solid plane)
IN2_REF = ("In1.Cu", "In3.Cu") if L8 else ("In3.Cu",)
# ---- the controlled geometries (sim/em_lib/stacks.py; 2026-11-27 solves, as built, 1 GHz) -------------------------
W_IN2_50 = 0.17 if L8 else 0.22            # In2/In5 50 ohm stripline (8: 0.169-0.177 by the fill; 6: In2 over In3's fill)
W_IN2_BRIDGE = 0.28 if L8 else None        # In2 over a slot bridge with In3-In6 cut: 50 ohm over In1 alone
PAIR_INNER = (0.12, 0.15) if L8 else None  # In2/In5 100 ohm pairs (101.0 ohm, the fill 0.35 off; 100 at 0.195)
# In3's fill/plane is cut over the bridges on 8 layers (the width step, HANDOFF_ROUTING 16.2), so In2 there sees In1 only
BRIDGE_CUT = ("In3.Cu", "In4.Cu", "In5.Cu", "In6.Cu") if L8 else ()


def pcb_layer(name):
    """The pcbnew layer id of a layer name ("In5.Cu" -> pcbnew.In5_Cu)."""
    import pcbnew
    return getattr(pcbnew, name.replace(".", "_"))


def pcb_layers(names):
    return tuple(pcb_layer(n) for n in names)
