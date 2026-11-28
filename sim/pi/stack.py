"""stack.py - the six-layer stack and the materials, for the power-integrity models (sim/pi/).

JLCPCB JLC06161H-7628, as gen/board.STACKUP and sim/rf_lines.STACK6 give it (shared by both boards):

    F.Cu 35 um | prepreg 0.2104 | In1 15.2 um | core 0.4 | In2 | prepreg 0.2028 | In3 | core 0.4 | In4 | prepreg 0.2104 | B.Cu 35 um

DroneChirp-ECP5 since 2026-11-27 (P31; simulation agent S4): JLCPCB JLC08161H-7628 (sim/em_lib/stacks.py),

    F.Cu 35 um | 7628 0.2104 | In1 GND | core 0.2 | In2 sig | 7628 0.2104 | In3 GND | core 0.2 | In4 supplies
    | 7628 0.2104 | In5 sig | core 0.2 | In6 GND | 7628 0.2104 | B.Cu 35 um

The module's LAYERS, CU_T, DIEL and THICK are this repository's stack at import (the pod: six layers, unchanged) and
follow a board's own layer list when geom.Board reads its JSON (use()), so a six-layer board is modelled on six layers
and an eight-layer one on eight, whichever repository runs it.
"""
import math

LAYERS = ["F.Cu", "In1.Cu", "In2.Cu", "In3.Cu", "In4.Cu", "B.Cu"]
CU_T = {"F.Cu": 0.035, "In1.Cu": 0.0152, "In2.Cu": 0.0152, "In3.Cu": 0.0152, "In4.Cu": 0.0152, "B.Cu": 0.035}
# dielectric below each copper layer (mm), F.Cu downward
DIEL = [0.2104, 0.4, 0.2028, 0.4, 0.2104]
ER = 4.4            # 7628 at GHz (sim/rf_lines.ER); 4.6 at 1 MHz
ER_LF = 4.6
TAND = 0.02         # FR-4 7628, the usual 1 GHz figure (JLCPCB publishes none); a model input, see README
RHO_CU = 1.72e-8    # ohm m at 20 C
TCR_CU = 0.00393    # per C
VIA_PLATING = 0.018  # mm: JLCPCB's average hole-wall copper (18 um), the conservative end
MU0 = 4e-7 * math.pi
EPS0 = 8.854e-12
C0 = 299792458.0


def z_of(layer):
    """Depth (mm) of the middle of a copper layer below the top surface of F.Cu."""
    z = 0.0
    for i, l in enumerate(LAYERS):
        if l == layer:
            return z + CU_T[l] / 2
        z += CU_T[l] + (DIEL[i] if i < len(DIEL) else 0.0)
    raise KeyError(layer)


def gap(l1, l2):
    """Dielectric between two copper layers (mm, the copper between them included)."""
    a, b = sorted((LAYERS.index(l1), LAYERS.index(l2)))
    return sum(DIEL[a:b]) + sum(CU_T[LAYERS[k]] for k in range(a + 1, b))


def rho(temp_c=20.0):
    return RHO_CU * (1 + TCR_CU * (temp_c - 20.0))


def sheet_r(layer, temp_c=20.0):
    """DC sheet resistance (ohm per square)."""
    return rho(temp_c) / (CU_T[layer] * 1e-3)


THICK = sum(CU_T.values()) + sum(DIEL)
STACK6 = dict(LAYERS=list(LAYERS), CU_T=dict(CU_T), DIEL=list(DIEL), name="JLC06161H-7628")
STACK8 = dict(LAYERS=["F.Cu"] + ["In%d.Cu" % k for k in range(1, 7)] + ["B.Cu"],
              CU_T=dict({"F.Cu": 0.035, "B.Cu": 0.035}, **{"In%d.Cu" % k: 0.0152 for k in range(1, 7)}),
              DIEL=[0.2104, 0.2, 0.2104, 0.2, 0.2104, 0.2, 0.2104], name="JLC08161H-7628")
NAME = STACK6["name"]


def use(layers):
    """Set the module's stack to the one with these copper layers (a board JSON's "layers"): six or eight."""
    global LAYERS, CU_T, DIEL, THICK, NAME
    st = {6: STACK6, 8: STACK8}[len(layers)]
    if list(layers) != st["LAYERS"]:
        raise ValueError("pi/stack: unknown layer list %s" % layers)
    if st["name"] == NAME:
        return
    LAYERS, CU_T, DIEL, NAME = list(st["LAYERS"]), dict(st["CU_T"]), list(st["DIEL"]), st["name"]
    THICK = sum(CU_T.values()) + sum(DIEL)


def _repo_stack():
    import importlib.util
    import os
    p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "em_lib", "stacks.py")
    try:
        spec = importlib.util.spec_from_file_location("_pi_stacks", p)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        return m.name_for()
    except Exception:
        return STACK6["name"]


if _repo_stack() == STACK8["name"]:
    use(STACK8["LAYERS"])
