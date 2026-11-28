#!/usr/bin/env python3
"""50 ohm line geometry on JLCPCB's JLC04161H-7628 4-layer stack-up (L1 copper over 0.2104 mm of
7628 prepreg to the L2 ground), for the board's RF class: a grounded coplanar waveguide (CPWG,
CLAUDE_PCB.md section 14) and, for comparison, plain microstrip.

Closed forms (Wadell, "Transmission Line Design Handbook", 1991; Hammerstad-Jensen for microstrip
with the IPC-2141 thickness correction).  The fab's own calculator is the authority
(CLAUDE_PCB.md section 13): JLCPCB's impedance tool for this stack gives 0.345 mm for a 50 ohm
microstrip (its published figure), which the formula below reproduces within 2 %.

    python3 sim/rf_lines.py      prints the widths; gen/project.py reads RF_W and RF_GAP
"""
import math

H = 0.2104          # prepreg thickness, mm (JLC04161H-7628)
ER = 4.4            # 7628 at 5.8 GHz (JLCPCB quotes 4.4 for 7628 at high frequency; 4.6 at 1 MHz)
T = 0.035           # 1 oz outer copper


def ellipk_ratio(k):
    """K(k)/K'(k) by Hilberg's approximation (0.1 % accurate)."""
    kp = math.sqrt(1 - k * k)
    if k <= 1 / math.sqrt(2):
        return math.pi / math.log(2 * (1 + math.sqrt(kp)) / (1 - math.sqrt(kp)))
    return math.log(2 * (1 + math.sqrt(k)) / (1 - math.sqrt(k))) / math.pi


def _cpwg_wadell(w, s, h=H, er=ER, t=T):
    """Grounded CPW with finite ground planes beside the line (Wadell 3.5.2): the closed form, uncorrected."""
    # effective width with copper thickness (a common correction)
    d = 1.25 * t / math.pi * (1 + math.log(4 * math.pi * w / t)) if t > 0 else 0
    w = w + d
    s = s - d
    k = w / (w + 2 * s)
    k1 = math.tanh(math.pi * w / (4 * h)) / math.tanh(math.pi * (w + 2 * s) / (4 * h))
    K = ellipk_ratio(k)
    K1 = ellipk_ratio(k1)
    eeff = (1 + er * K1 / K) / (1 + K1 / K)
    z0 = 60 * math.pi / math.sqrt(eeff) / (K + K1)
    return z0, eeff


def _microstrip_hj(w, h=H, er=ER, t=T):
    """Hammerstad-Jensen with the IPC-2141 width correction: the closed form, uncorrected."""
    we = w + t / math.pi * (1 + math.log(2 * h / t))          # IPC-2141 thickness correction
    u = we / h
    a = 1 + math.log((u ** 4 + (u / 52) ** 2) / (u ** 4 + 0.432)) / 49 + math.log(1 + (u / 18.1) ** 3) / 18.7
    b = 0.564 * ((er - 0.9) / (er + 3)) ** 0.053
    eeff = (er + 1) / 2 + (er - 1) / 2 * (1 + 10 / u) ** (-a * b)
    f = 6 + (2 * math.pi - 6) * math.exp(-(30.666 / u) ** 0.7528)
    z0 = 60 / math.sqrt(eeff) * math.log(f / u + math.sqrt(1 + (2 / u) ** 2))
    return z0, eeff



# ---- Corrections to the field solves (2026-11-26, simulation agent S1; sim/em_lib/README.md section 1.3) -----------
# The closed forms above were off by more than 2 % against 2D field solves of the same idealised cross-sections
# (rectangular copper, no mask, er 4.4 everywhere, quasi-static: sim/em_lib/xsec.py, lines.py's "rfl" cases): Wadell's
# CPWG 8-9 % low in Z and 4-7 % high in eeff, Hammerstad-Jensen 1.4-2 % low in Z and 3-5 % high in eeff (it has no
# thickness term in eeff), the IPC stripline -3 % to +5 %, the pair -3 %.  Each public function below is its closed form
# times a correction factor on what does not depend on er (the vacuum impedance and the filling factor q = (eeff-1)/(er-1)),
# so er and the thickness still move it as before.  CPWG: a table over w and s (interpolated in ln w,
# ln s); the others: polynomials.  Fitted over w 0.1-1.0 mm and s 0.1-1.0 mm (h 0.2104 mm, t 35 um);
# outside that range the factors are extrapolated.  sim/em_lib/rfl_fit.py fits and checks them.
# These are still the bare board.  As built (JLCPCB's mask, the etch, the stack's own materials and dispersion) the
# line is em_lib's: the 0.29/0.25 mm CPWG is 52.7 ohm with eeff 3.28 at 1 GHz (55.1 ohm, 3.00 bare).
COEF = {"cpwg": {"w": [0.1, 0.15, 0.2, 0.25, 0.29, 0.35, 0.4, 0.6, 1], "s": [0.1, 0.15, 0.2, 0.25, 0.35, 0.5, 1],
                 "z": [[0.149108, 0.074765, 0.05207, 0.040587, 0.025104, 0.004788, -0.045775],
                       [0.177483, 0.086068, 0.058952, 0.045402, 0.028215, 0.007246, -0.043387],
                       [0.196184, 0.092107, 0.062175, 0.047423, 0.02926, 0.008048, -0.042026],
                       [0.209686, 0.095483, 0.063671, 0.048158, 0.029438, 0.00824, -0.040955],
                       [0.218306, 0.097027, 0.064187, 0.048244, 0.029289, 0.00823, -0.040212],
                       [0.22866, 0.098137, 0.06416, 0.047868, 0.028763, 0.008005, -0.039132],
                       [0.235812, 0.098355, 0.063733, 0.047291, 0.02818, 0.007738, -0.038309],
                       [0.258065, 0.095844, 0.060287, 0.043814, 0.025308, 0.006374, -0.035473],
                       [0.307722, 0.086477, 0.051707, 0.036303, 0.01971, 0.003472, -0.031651]],
                 "q": [[-0.235446, -0.195419, -0.177839, -0.170677, -0.170324, -0.182275, -0.227191],
                       [-0.196462, -0.162994, -0.148902, -0.143714, -0.145623, -0.158741, -0.203742],
                       [-0.168138, -0.14055, -0.129241, -0.125592, -0.128957, -0.142679, -0.187308],
                       [-0.145171, -0.12323, -0.114288, -0.11189, -0.116211, -0.130405, -0.174467],
                       [-0.129839, -0.111938, -0.104655, -0.103031, -0.108124, -0.122468, -0.16575],
                       [-0.109848, -0.097766, -0.092492, -0.092048, -0.097852, -0.112345, -0.1547],
                       [-0.095541, -0.088064, -0.084232, -0.084547, -0.090858, -0.105296, -0.14677],
                       [-0.051954, -0.060686, -0.06126, -0.063424, -0.070931, -0.084839, -0.122781],
                       [0.004825, -0.033467, -0.038675, -0.042536, -0.050542, -0.062884, -0.095095]]},
        "microstrip": {"z": [-0.0191047, 0.0053679, 0.000914097, -0.00153253], "q": [-0.0952028, 0.0493227, -0.00656645, -0.000855764]},
        "stripline": {"z": [-0.0210777, 0.182504, 0.135116]},
        "stripline8": {"z": [-0.107179, 0.134301, 0.127159]},
        "pair": {"z": [0.024526, 0.0339591, -0.00866188, 0.0249023, -0.053439, -0.0529647]}}


def _poly2(c, u, v):
    return c[0] + c[1] * u + c[2] * v + c[3] * u * u + c[4] * u * v + c[5] * v * v


def _poly1(c, u):
    return sum(ck * u ** k for k, ck in enumerate(c))


def _table(tab, key, w, s):
    """Bilinear interpolation of tab[key] (rows w, columns s) in (ln w, ln s); clamped at the table's edges."""
    def bracket(x, xs):
        x = min(max(x, xs[0]), xs[-1])
        i = 1
        while i < len(xs) - 1 and xs[i] < x:
            i += 1
        a, b = xs[i - 1], xs[i]
        return i - 1, i, (math.log(x) - math.log(a)) / (math.log(b) - math.log(a))
    i0, i1, tw = bracket(w, tab["w"])
    j0, j1, ts = bracket(s, tab["s"])
    t = tab[key]
    return ((1 - tw) * ((1 - ts) * t[i0][j0] + ts * t[i0][j1]) + tw * ((1 - ts) * t[i1][j0] + ts * t[i1][j1]))


def cpwg_z0(w, s, h=H, er=ER, t=T):
    """Grounded CPW (F.Cu over In1, the coplanar ground at s each side): (Z0, eeff), bare board, corrected to the 2D
    field solves (em_lib/README.md section 1.3)."""
    za, _ = _cpwg_wadell(w, s, h=h, er=1.0, t=t)
    _, e = _cpwg_wadell(w, s, h=h, er=er, t=t)
    k = h / H                                  # the table is in mm at h = 0.2104: scale w and s with h
    za *= math.exp(_table(COEF["cpwg"], "z", w / k, s / k))
    q = (e - 1) / (er - 1) * math.exp(_table(COEF["cpwg"], "q", w / k, s / k)) if er != 1 else 0.0
    eeff = 1 + q * (er - 1)
    return za / math.sqrt(eeff), eeff


def microstrip_z0(w, h=H, er=ER, t=T):
    """Microstrip (no coplanar ground within reach): (Z0, eeff), bare board, corrected to the field solves."""
    za, _ = _microstrip_hj(w, h=h, er=1.0, t=t)
    _, e = _microstrip_hj(w, h=h, er=er, t=t)
    u = math.log(w / h)
    za *= math.exp(_poly1(COEF["microstrip"]["z"], u))
    q = (e - 1) / (er - 1) * math.exp(_poly1(COEF["microstrip"]["q"], u)) if er != 1 else 0.0
    eeff = 1 + q * (er - 1)
    return za / math.sqrt(eeff), eeff


def solve(fn, target=50.0, lo=0.1, hi=1.5):
    for _ in range(60):
        mid = (lo + hi) / 2
        if fn(mid)[0] > target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


RF_GAP = 0.25                                         # CPWG gap: wide enough for the fab's 0.127 mm rules twice over
# The laid width (both boards' gen/ read it): pinned, so a correction to the formulas never moves copper by itself.
# It came from the uncorrected cpwg_z0 (49.8 ohm); field-solved it is 54.5 ohm bare and 52.7 ohm as built (mask).
# RF_W_50 is the corrected bare-board 50 ohm width, for reference; a width change is the coordinator's decision.
RF_W = 0.29
RF_W_50 = round(solve(lambda w: cpwg_z0(w, RF_GAP)), 3)
MS_W = round(solve(lambda w: microstrip_z0(w)), 3)
# The six-layer stack both DroneChirp boards use since 2026-11-25 (JLCPCB's JLC06161H-7628, 1.6 mm; PARITY: one place
# for its numbers), outer to inner: F.Cu 35 um, 7628 prepreg 0.2104 mm, In1 (ground) 15.2 um, core 0.4 mm, In2, prepreg
# 0.2028 mm, In3, core 0.4 mm, In4 (ground), prepreg 0.2104 mm, B.Cu.  The top dielectric is the four-layer stack's, so
# RF_W and RF_GAP above hold on both stacks.
STACK6 = dict(name="JLC06161H-7628", outer_cu=0.035, inner_cu=0.0152, prepreg_top=0.2104, core=0.4, prepreg_mid=0.2028)


def _stripline_ipc(w, h_near, h_far, er=ER, t=STACK6["inner_cu"]):
    """IPC-2141 asymmetric stripline: a trace h_near above one plane and h_far below the other.  The (1 - h/4H) factor
    takes H as the planes' whole spacing, h_near + h_far + t (DroneChirp-ECP5's reading, 2026-11-25).  -> (z0, er).
    The closed form, uncorrected."""
    H_ = h_near + h_far + t
    z = 80.0 / math.sqrt(er) * math.log(1.9 * (2 * h_near + t) / (0.8 * w + t)) * (1 - h_near / (4 * H_))
    return z, er


def stripline_asym_z0(w, h_near, h_far, er=ER, t=STACK6["inner_cu"]):
    """Asymmetric stripline (no coplanar ground within reach): (Z0, er), the IPC-2141 form corrected to the field
    solves of this stack's In2 (h_near 0.2028, h_far 0.4): the factor is a function of w / h_near."""
    z, e = _stripline_ipc(w, h_near, h_far, er=er, t=t)
    return z * math.exp(_poly1(COEF["stripline"]["z"], math.log(w / h_near))), e


# 50 ohm on In2: 0.2028 mm above In3's ground fill (its near reference, kept clear under the line) and 0.4 mm below In1
# pinned as laid (the corrected formula gives about the same; as built, with In2's fill 0.2 mm off, 48.9 ohm)
IN2_W = 0.22
IN2_W_50 = round(solve(lambda w: stripline_asym_z0(w, STACK6["prepreg_mid"], STACK6["core"]), lo=0.05, hi=1.0), 3)

# ---- The eight-layer stack (P31; simulation agent S4, 2026-11-27): DroneChirp-ECP5 on JLCPCB's JLC08161H-7628 -------
# F.Cu 35 um, 7628 0.2104, In1 (GND), core 0.2, In2 (signals), 7628 0.2104, In3 (GND), core 0.2, In4 (supplies),
# 7628 0.2104, In5 (signals), core 0.2, In6 (GND), 7628 0.2104, B.Cu (sim/em_lib/stacks.py's table).  The top and bottom
# dielectrics are the six-layer stack's, so RF_W, RF_GAP, the pairs on F/B and every F/B figure above hold unchanged.
# The inner signal layers are a near-symmetric stripline (0.2 mm one side, 0.2104 the other), In2 between solid In1 and
# In3, In5 between In4's supply plane (an AC ground) and In6.  Which stack a board uses: stacks.BOARD_STACK (per
# repository: the pod six layers, DroneChirp-ECP5 eight).
STACK8 = dict(name="JLC08161H-7628", outer_cu=0.035, inner_cu=0.0152, prepreg=0.2104, core=0.20)


def _board_stack():
    """This repository's stack name (sim/em_lib/stacks.py name_for(), loaded by path: no numpy, no sys.path change,
    so gen/ under KiCad's Python can import this module as before)."""
    import importlib.util
    import os
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "em_lib", "stacks.py")
    try:
        spec = importlib.util.spec_from_file_location("_rf_lines_stacks", p)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        return m.name_for()
    except Exception:                        # (no em_lib beside this file: the six-layer default)
        return STACK6["name"]


STACK_NAME = _board_stack()


def stripline8_z0(w, er=ER, t=STACK8["inner_cu"]):
    """The eight-layer In2/In5 stripline (no coplanar ground within reach): (Z0, er), the IPC-2141 asymmetric form with
    the core (0.2 mm) as h_near, corrected to the 2D field solves under rf_lines' own assumptions (rectangular copper,
    er 4.4 throughout, quasi-static: em_lib lines.py's In2 "rfl" cases on JLC08161H-7628) by a factor in w / h_near."""
    z, e = _stripline_ipc(w, STACK8["core"], STACK8["prepreg"], er=er, t=t)
    return z * math.exp(_poly1(COEF["stripline8"]["z"], math.log(w / STACK8["core"]))), e


# The inner layers' 50 ohm width on this repository's stack.  Six layers: IN2_W above (0.22, as laid).  Eight layers:
# 0.17 mm, the 2D solve as built (50.4 ohm with the fill 0.25 mm off, 50.9 with none: em_lib data/
# lines_lib_JLC08161H-7628.json; stacks.py's table), the width ECP5 Layout agent 10 lays.  gen/tune.py and
# tools/launch_check.py --in2 read IN2_W.
IN_W_8 = 0.17
if STACK_NAME == STACK8["name"]:
    IN2_W = IN_W_8
# the inner differential pairs (legs, gap): six layers as laid (0.20 / 0.15, 82-87 ohm coupled: SIMULATION_PLAN 5's
# open item); eight layers 0.12 / 0.15 (100.1 ohm with the fill 0.20 mm off, 101.1 with none)
DIFF_INNER_6 = (0.20, 0.15)
DIFF_INNER_8 = (0.12, 0.15)
DIFF_INNER = DIFF_INNER_8 if STACK_NAME == STACK8["name"] else DIFF_INNER_6
IN_W_8_50 = round(solve(lambda w: stripline8_z0(w), lo=0.05, hi=1.0), 3)

# a quarter wave of CPWG at 5.8 GHz, for the -20 dB coupled-line couplers (TX MON, RX MON)
_z, _eeff = cpwg_z0(RF_W, RF_GAP)
QUARTER_WAVE = 299.792458 / 5.8 / math.sqrt(_eeff) / 4           # mm

if __name__ == "__main__":
    print("JLC04161H-7628: h = %.4f mm, er = %.1f, t = %.3f mm" % (H, ER, T))
    print("microstrip 50 ohm: w = %.3f mm (JLCPCB publishes 0.345)" % MS_W)
    z, e = cpwg_z0(RF_W, RF_GAP)
    print("CPWG 50 ohm with gap %.2f mm: w = %.2f mm (Z0 %.1f ohm, eeff %.2f); quarter wave at 5.8 GHz %.2f mm" % (RF_GAP, RF_W, z, e, QUARTER_WAVE))
    for w in (0.25, 0.30, 0.35, 0.40):
        print("   w = %.2f: CPWG %.1f ohm, microstrip %.1f ohm" % (w, cpwg_z0(w, RF_GAP)[0], microstrip_z0(w)[0]))

# 100 ohm differential pairs (the transceiver lanes, the CML and LVDS clocks): edge-coupled microstrip on L1 over
# L2, Zdiff ~ 2 Z0 (1 - 0.48 exp(-0.96 s / h)) (Wadell); a field solve replaces this before the order.
DIFF_GAP = 0.15
DIFF_W = 0.20
DIFF_POUR = 0.35                    # the ground pour keeps this far from a pair, so the pair is not coplanar


def _diff_wadell(w=DIFF_W, s=DIFF_GAP):
    """Wadell's edge-coupled microstrip Zdiff on _microstrip_hj: the closed form, uncorrected."""
    z0 = _microstrip_hj(w)[0]
    return 2 * z0 * (1 - 0.48 * math.exp(-0.96 * s / H))


def diff_z(w=DIFF_W, s=DIFF_GAP, h=H):
    """Edge-coupled microstrip pair on F.Cu over In1, no pour within reach: Zdiff (ohm), corrected to the field solves
    (em_lib/README.md section 1.3).  The boards' pairs keep the pour DIFF_POUR off: 0.6 % lower (em_lib lines.json)."""
    u, v = math.log(w / h), math.log(s / h)
    return _diff_wadell(w, s) * math.exp(_poly2(COEF["pair"]["z"], u, v))

# Delay per mm for the pairs' skew (sim/pair_skew.py and gen/tune.py read these; docs/SIMULATION_PLAN.md section 5: match
# each pair's legs in delay, not length).  On JLC06161H-7628 (STACK6):
# - outer layers (F.Cu, B.Cu): a 0.15-0.29 mm line over 0.2104 mm of 7628 under solder mask, the pour 0.35 mm off:
#   eps_eff 3.15 (S1's 2D field solves at 3 GHz, 2026-11-26: 0.20 mm legs 3.14-3.17, 0.15 mm 3.12, a coupled pair's odd
#   mode 3.02, the 0.29 mm CPWG 3.22; until then 3.45 from sim/em_stubs, about 9 % high), 3.00-3.30 as the range;
# - inner layers (In2, In3): stripline in 7628, eps_eff = er = 4.4 at GHz (JLCPCB), 4.2-4.7 as the range;
# - a via's barrel between the two layers it joins at the inner figure.
# Both legs of a pair share one board's eps_eff, so a pair's skew range comes from its outer/inner split alone.
EEFF_OUTER, EEFF_OUTER_RANGE = 3.15, (3.00, 3.30)
EEFF_INNER, EEFF_INNER_RANGE = 4.40, (4.20, 4.70)
OUTER_LAYERS = ("F.Cu", "B.Cu")
C_MM_PS = 0.299792458                 # mm per ps


def ps_per_mm(layer, eout=EEFF_OUTER, ein=EEFF_INNER):
    """A track's delay per mm on `layer` (a KiCad layer name)."""
    return math.sqrt(eout if layer in OUTER_LAYERS else ein) / C_MM_PS
