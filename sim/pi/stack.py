"""stack.py - the six-layer stack and the materials, for the power-integrity models (sim/pi/).

JLCPCB JLC06161H-7628, as gen/board.STACKUP and sim/rf_lines.STACK6 give it (shared by both boards):

    F.Cu 35 um | prepreg 0.2104 | In1 15.2 um | core 0.4 | In2 | prepreg 0.2028 | In3 | core 0.4 | In4 | prepreg 0.2104 | B.Cu 35 um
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
