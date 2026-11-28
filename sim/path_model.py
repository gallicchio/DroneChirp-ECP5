#!/usr/bin/env python3
"""path_model.py - the post-layout model of DroneChirp-TXR's RF paths, its comparison with the design, its Monte
Carlo over parts and board, and its temperature drift.  sim/PATH_MODEL.md reports what it writes.

The circuit is built from the copper sim/extract_rf.py read off the board (build/rf_extract.json): every track piece is
a transmission line of its own width, the coplanar gaps the ground fill leaves it, its layer and its length outside the
pads; every pad is a capacitance; every part is its filters_bank.py / rfparts.py model on its own pads; the router's
shunt connections, its layer changes and vias, the printed stubs, the dangling fan-out via and the DNP pads' copper are
all in.  Each piece of a path is solved as a nodal network (every node of the copper, Kron-reduced to its ports) and
the pieces are cascaded:

    flip-flop Q / Q-bar (current sources, 50 ohm back-terminations) -> their copper, the feeds and the loopback taps
    -> the 10 nF blocks -> the ETC1-1-13 (coupled windings + the data sheet's loss) = a Thevenin source at balun pin 1
    -> "in" (to SW1 RFC) -> SW1 (filters_bank.sw_on_abcd) -> the row -> SW2 -> the stub section (to LS5)
    -> "post": the 470 ohm tap, PE43711 at 0 dB, 0 ohm, 10 dB pad, ESD, 9 mm of line -> the SMA launch -> 50 ohm

The line: rf_lines.cpwg_z0 per piece (its width and gaps), its er's frequency dependence and loss (filters_bank's
conductor and dielectric loss), the solder mask; scaled so that the nominal 0.29/0.25 mm line is what openEMS found on
this board with mask (sim/em_stubs/out/section_summary.json: 52.1 ohm, eeff 3.48), not the closed form's 49.8 / 3.13.
The pads: a CPWG section as wide as the pad over its length, scaled by one factor fitted so that the stub section as
laid matches openEMS's 2-port of it (section_analyse.py's planes).

    ~/.local/micromamba/envs/em/bin/python sim/path_model.py               everything (about 10 minutes, 28 cores)
    ... --quick                                                            fewer boards
    ... --nominal                                                          the comparison with the design only
Writes build/path_model.json and sim/path_*.png.
"""
import argparse
import json
import math
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import rfparts as rp  # noqa: E402
import rf_lines  # noqa: E402
import filters_bank as FB  # noqa: E402
import filters_lb as lb  # noqa: E402
import bias_lb as bl  # noqa: E402

BUILD = os.path.join(ROOT, "build")
EXTRACT = os.path.join(BUILD, "rf_extract.json")
OUT = os.path.join(BUILD, "path_model.json")
TEMPCO = os.path.join(BUILD, "part_tempco.json")
EM_SUMMARY = os.path.join(HERE, "em_stubs", "out", "section_summary.json")
C0 = 299792458.0
BANDS = ["hband", "lowband", "lband", "broad"]
TITLE = {"hband": "high band 300-1500 MHz", "lowband": "low band 10-250 MHz", "lband": "L band 650-1950 MHz",
         "broad": "broadband 10-1875 MHz"}
KEY_OF = {"hband": "hb", "lowband": "lb", "lband": "lband", "broad": "bb"}
CH = {"A": "2", "B": "3"}
# the in-band report frequencies: about 20 a band, the GNSS stop band's 1.46-1.71 GHz left out of the L and broad bands
REPORT = {
    "hband": np.linspace(300e6, 1500e6, 20),
    "lowband": np.linspace(10e6, 250e6, 20),
    "lband": np.concatenate([np.linspace(650e6, 1450e6, 14), np.linspace(1750e6, 1950e6, 6)]),
    "broad": np.concatenate([np.geomspace(10e6, 1450e6, 14), np.linspace(1750e6, 1875e6, 6)]),
}
GD_STEP = {"hband": 2e6, "lowband": 0.25e6, "lband": 2e6, "broad": 1e6}


# =====================================================================================================================
# 1. The board's parameters: nominal, their ranges, their groups
# =====================================================================================================================
# filters_bank.BOARD's ranges are used where it has them (one table for the design's and this model's Monte Carlo);
# the rest are added here, IPC-typical unless a source is named.
B_FB = FB.BOARD
EXTRA = {
    "er_slope": dict(nom=0.067, lo=0.04, hi=0.09, group="laminate",
                     src="er's fall per decade of frequency: JLCPCB quotes 4.6 at 1 MHz and 4.4 at high frequency for 7628 "
                         "(0.067 a decade); resin content moves it (FR-4-typical 0.04-0.09)"),
    "h_core": dict(nom=1.065, lo=1.065 * 0.95, hi=1.065 * 1.05, group="laminate",
                   src="the four-layer In1-In2 core, 1.065 mm, +-5 % (IPC-4101 core tolerance); only the vias see it.  On "
                       "six layers (since 2026-11-25) its draw over this nominal scales both 0.4 mm cores (_depth)"),
    "h3_scale": dict(nom=1.0, lo=0.9, hi=1.1, group="laminate",
                     src="the In2-B.Cu prepreg (7628, 0.2104 mm) +-10 %, independent of the top one: the B.Cu pieces of "
                         "the router's shunt connections ride on it"),
    "mask_top": dict(nom=0.015, lo=0.010, hi=0.025, group="mask",
                     src="mask over the copper, 10-25 um (LPI-typical; JLCPCB's calculator uses 0.5 mil over traces)"),
    "drill": dict(nom=0.25, lo=0.23, hi=0.27, group="vias",
                  src="via finished hole 0.25 mm +-0.02 after plating (IPC-6012 class 2: plating 20-25 um)"),
    "reg_mm": dict(nom=0.0, lo=0.0, hi=0.1, group="registration",
                   src="inner layers against the outer and the drill: 0-0.1 mm (IPC-typical for 4 layers); it offsets the "
                       "SMA launch's and the vias' antipads (In1 is solid under every line, so the CPWG does not see it)"),
    "fillet": dict(nom=1.0, lo=0.5, hi=1.5, group="assembly",
                   src="the solder fillet's capacitance at each 0402 pad end, 0.01 pF nominal (estimate: the fillet's "
                       "side facing the coplanar ground 0.25 mm away) x0.5-1.5"),
    "launch": dict(nom=1.0, lo=0.9, hi=1.1, group="registration",
                   src="the SMA launch's shunt capacitance (0.1 pF nominal, the brief's default; no EM of this jack here) "
                       "x0.9-1.1 with the antipad's registration and the drill"),
}
GROUP_OF = {"er": "laminate", "h_scale": "laminate", "tan_d": "laminate", "etch_mm": "etch", "t_cu_mm": "copper",
            "rough_um": "copper", "mask_t_gap_mm": "mask", "mask_er": "mask", "pad_board": "assembly",
            "pad_node": "assembly", "via": "vias"}
for k, v in EXTRA.items():
    GROUP_OF[k] = v["group"]
RANGES = {k: (v["lo"], v["hi"]) for k, v in B_FB.items()}
RANGES.update({k: (v["lo"], v["hi"]) for k, v in EXTRA.items()})
NOMINAL = {k: v["nom"] for k, v in B_FB.items()}
NOMINAL.update({k: v["nom"] for k, v in EXTRA.items()})
GROUPS = ["parts", "laminate", "copper", "etch", "mask", "vias", "registration", "assembly"]

# the mask's effect on eeff.  sim/em_lib's field solve (S1, 2026-11-26; JLCPCB's mask, 30.5 um in the gaps): the
# 0.29/0.25 mm line at eeff 2.948 bare and 3.219 with mask at 3 GHz, +9.2 %.  (sim/em_stubs' openEMS, with 50 um of
# mask in the gaps, had put it at +12.6 %, 3.02 to 3.40.)  It is scaled with (er_mask - 1) and the square root of the
# gap's fill, about the nominal board.
MASK_EEFF_EM = 0.092


def mask_m(b):
    return MASK_EEFF_EM * ((b["mask_er"] - 1) / 2.8) * math.sqrt(b["mask_t_gap_mm"] / 0.025) * (1 + 0.3 * (b["mask_top"] - 0.015) / 0.015)


# =====================================================================================================================
# 2. Lines, pads, vias
# =====================================================================================================================
def em_line():
    """The as-built line from openEMS (the stub section's thru, with mask), or None."""
    try:
        d = json.load(open(EM_SUMMARY))
        return dict(eeff=float(d["line er_eff"]["4.4"]), z=float(d["line Z at 1.875 GHz"]))
    except (OSError, KeyError, ValueError):
        return None


EM = em_line() or dict(eeff=3.40, z=53.1)          # sim/em_stubs' openEMS line (50 um of mask): for the record


def lib_line(f=3e9):
    """The as-built line: sim/em_lib/lines.py's field solve of the nominal 0.29/0.25 mm F.Cu CPWG with JLCPCB's mask
    (S1, 2026-11-26), Z and eeff at f; the solve's own numbers if its library cannot be read."""
    try:
        sys.path.insert(0, os.path.join(HERE, "em_lib"))
        import lines
        z, g = lines.Library().zg("F", 0.29, 0.25, np.array([f]))
        return dict(f=f, z=float(z[0].real), eeff=float((g[0].imag * C0 / (2 * np.pi * f)) ** 2), src="sim/em_lib/lines.py")
    except Exception:                                  # noqa: BLE001
        return dict(f=3e9, z=52.89, eeff=3.219, src="sim/em_lib field solve, 2026-11-26 (constants)")


LIB = lib_line()
# the two numbers fitted to openEMS's 2-port of the stub section as laid (calibrate()): the pads' capacitance scale and
# the series inductance of an 0402 inductor's two lands (Murata's value excludes them); loaded from build/path_model.json
CAL = dict(k_pad=1.0, l_term=0.0, fitted=False)
DROP_REFS = set()        # parts taken off the board with their pads (decision scenario S5: the PCT tanks)
Z_OVERRIDE = {}          # ref -> z(f, scale): another part's impedance on a part's pads (decision scenario S6)
STUB_MM = 0.4            # the planned layout's stand-in: an arm's signal pad this far from the line (refit_layout.py)
NODE_MM = 0.64           # the stand-in's line between two 0402 series parts' pads at the planned 2.2 mm pitch
STANDIN = dict(branch="stub", gnd="one_via", pitch="planned")
_GEO = {}


def geo(w, s, h, t):
    """Closed-form CPWG (rf_lines.cpwg_z0): Z in air, the filling factor q and dZair/dn for the conductor loss."""
    key = (round(w, 4), round(s, 4), round(h, 5), round(t, 5))
    if key not in _GEO:
        s = max(s, 0.02)
        za, ea = rf_lines.cpwg_z0(w, s, h=h, er=1.0, t=t)
        z4, e4 = rf_lines.cpwg_z0(w, s, h=h, er=4.4, t=t)
        q = (e4 - 1) / 3.4
        dn = 1e-4
        zb, _ = rf_lines.cpwg_z0(w - 2 * dn, s + 2 * dn, h=h + 2 * dn, er=1.0, t=t - 2 * dn)
        _GEO[key] = (za, q, (zb - za) / (dn * 1e-3))
    return _GEO[key]


def er_f(f, b):
    return b["er"] - b["er_slope"] * np.log10(np.maximum(f, 1e6) / 1e9)


class LineModel:
    """Z(f) and gamma(f) of a track piece on a board b.  mode 'built': calibrated to openEMS with mask and er(f);
    'design': rf_lines' closed form at er 4.4 (filters_bank's nominal, its mask included by definition)."""

    def __init__(self, mode="built"):
        """'built' is scaled so that the nominal 0.29/0.25 mm line is the field solve's (LIB: 52.9 ohm, eeff 3.22 at
        3 GHz, JLCPCB's mask) at LIB's frequency, with this model's own er(f); the spreads are the closed form's about
        it.  (Until 2026-11-26 it was scaled to sim/em_stubs' openEMS line, 52.1 ohm / 3.48, whose 50 um of mask in
        the gaps made the lines about 3.5 % long.)"""
        self.mode = mode
        self.ke = self.kz = 1.0
        if mode == "built":
            f = np.array([LIB["f"]])
            z, g = self.zg(f, 0.29, 0.25, dict(NOMINAL))
            self.ke = LIB["eeff"] / float((g[0].imag * C0 / (2 * np.pi * f[0])) ** 2)
            z, g = self.zg(f, 0.29, 0.25, dict(NOMINAL))
            self.kz = LIB["z"] / float(z[0].real)

    def zg(self, f, w, s, b, layer="F.Cu", T=0.0):
        e = b["etch_mm"]
        h = rf_lines.H * (b["h_scale"] if layer == "F.Cu" else b["h3_scale"])
        t = b["t_cu_mm"]
        ww, ss = w + 2 * e, s - 2 * e
        za, q, dz = geo(ww, ss, h, t)
        if self.mode == "built":
            er = er_f(f, b) * (1 + b.get("er_tc", 0.0) * T)
            eeff = (1 + q * (er - 1)) * (1 + mask_m(b)) * self.ke
            z = za / np.sqrt(eeff) * self.kz * math.sqrt(self.ke)
        else:
            er = np.full(len(f), 4.4)
            eeff = 1 + q * (er - 1)
            z = za / np.sqrt(eeff)
        f1 = np.maximum(f, 1.0)
        sigma = FB.CU_SIGMA / (1 + 0.0039 * T)
        rs = np.sqrt(np.pi * f1 * 4e-7 * np.pi / sigma)
        skin = 1.0 / np.sqrt(np.pi * f1 * 4e-7 * np.pi * sigma)
        rough = b["rough_um"] if self.mode == "built" else 1.0
        tand = b["tan_d"] if self.mode == "built" else FB.TAN_D
        kr = 1 + 2 / np.pi * np.arctan(1.4 * (rough * 1e-6 / skin) ** 2)
        a_c = rs / (2 * z * 376.73) * dz * kr
        a_d = 2 * np.pi * f1 / C0 * er * (eeff - 1) * tand / (2 * np.sqrt(eeff) * (er - 1))
        beta = 2 * np.pi * f * np.sqrt(eeff) / C0 * (1 + b.get("cte", 0.0) * T)
        return z, (a_c + a_d) + 1j * beta

    def cap_per_m(self, w, s, b, layer="F.Cu"):
        """Static capacitance per metre of a piece (for a pad): sqrt(eeff) / (c Z)."""
        f = np.array([1e9])
        z, g = self.zg(f, w, s, b, layer)
        return float((g[0].imag / (2 * np.pi * 1e9)) / z[0].real)


def gap_of(g, far=2.0):
    """A side's gap (None: no ground within reach, a microstrip side)."""
    return far if g is None else max(0.05, g)


STACK_NAME = "JLC06161H-7628"          # (P31; S4) the board's stack: set_stack(bd.B["stack"]) for an eight-layer board


def set_stack(name):
    global STACK_NAME
    STACK_NAME = name or "JLC06161H-7628"


def _depth(layer, b):
    """A copper layer's depth below F.Cu, mm, on the six-layer stack (rf_lines.STACK6: F, prepreg, In1, core, In2,
    prepreg, In3, core, In4, prepreg, B): the outer prepregs scale with h_scale (top) and h3_scale (bottom), the cores
    with the draw's h_core over its nominal.  On JLC08161H-7628 (STACK_NAME; rf_lines.STACK8) the same rule over its
    four prepregs and three 0.2 mm cores."""
    kc = b["h_core"] / EXTRA["h_core"]["nom"]
    if STACK_NAME == "JLC08161H-7628":
        s = rf_lines.STACK8
        steps = [s["prepreg"] * b["h_scale"], s["core"] * kc, s["prepreg"], s["core"] * kc, s["prepreg"],
                 s["core"] * kc, s["prepreg"] * b["h3_scale"]]
        order = ("F.Cu", "In1.Cu", "In2.Cu", "In3.Cu", "In4.Cu", "In5.Cu", "In6.Cu", "B.Cu")
        return sum(steps[:order.index(layer)])
    s = rf_lines.STACK6
    steps = [s["prepreg_top"] * b["h_scale"], s["core"] * kc, s["prepreg_mid"], s["core"] * kc, s["prepreg_top"] * b["h3_scale"]]
    order = ("F.Cu", "In1.Cu", "In2.Cu", "In3.Cu", "In4.Cu", "B.Cu")
    return sum(steps[:order.index(layer)])

def via_l(t_mm, d_mm):
    """A via's partial inductance over t_mm of board (Johnson's 0.2 t (ln(4t/d) + 1) nH)."""
    return 0.2e-9 * t_mm * (math.log(4 * t_mm / d_mm) + 1)


# =====================================================================================================================
# 3. Part models
# =====================================================================================================================
def tempco():
    try:
        return json.load(open(TEMPCO))
    except (OSError, ValueError):
        return None


TC = tempco()
TC_CLASS = {k: (v["tc"], v["lo"], v["hi"]) for k, v in (TC or {}).get("coefficients", {}).items()} or {
    "C0G": (0.0, -30.0, 30.0), "LQW_ceramic": (100.0, 25.0, 125.0), "LQW18CN": (100.0, 25.0, 150.0),
    "LQH2MC": (300.0, -500.0, 1000.0), "thick_film": (0.0, -100.0, 100.0), "X7R": (-800.0, -2000.0, 500.0),
    "laminate_er": (150.0, 50.0, 400.0), "laminate_cte": (14.0, 12.0, 18.0)}


def fitted(path=None):
    d = json.load(open(path or FB.OUT_JSON))
    return {b: d["bands"][b]["fitted"] for b in BANDS}


VALUES = os.environ.get("PATH_MODEL_VALUES")     # another bank file's values (refit_layout's), else filter_bank.json
FIT = fitted(VALUES)
FIT_DESIGN = fitted()                            # the design the layout is compared with: filter_bank.json, lumped


def ref_map(ch):
    """Board reference -> (band, element name, fitted entry), gen/levels.bank_items' numbering; the stub section's
    LS1-LS5 are x92-x96."""
    h = int(CH[ch])
    out = {}
    order_hb = ["C1", "L2", "C3", "L4", "C5", "C6", "L7", "C7", "C8", "L9", "C9", "C10", "L11", "C11", "C12"]
    for b in BANDS:
        names = [e["name"] for e in FIT[b]]
        for e in FIT[b]:
            n = e["name"]
            if b == "hband":
                ref = "%s%d%02d" % (n[0], h, 51 + order_hb.index(n))
            elif b == "lowband":
                ref = "%s%d%02d" % (n[0], h, 71 + names.index(n))
            else:
                ref = "%s%d%d%02d" % (n[0], h, 1 if b == "lband" else 2, 1 + names.index(n))
            out[ref] = (b, n, e)
    for k, e in enumerate(FB.STUB_PARTS):
        out["L%d%02d" % (h, 92 + k)] = ("stub", e["name"], e)
    return out


def parse_value(s):
    s = s.strip().replace("u", "e-6").replace("n", "e-9").replace("p", "e-12")
    for suf in ("H", "F"):
        s = s.replace(suf, "")
    try:
        return float(s)
    except ValueError:
        return None


class Parts:
    """The part models of one channel, with their tolerances and temperature coefficients."""

    def __init__(self, ch, X):
        self.ch, self.X = ch, X
        self.map = ref_map(ch)
        self.fam = {b: FB._families(FB.BANDS[b]) if b in ("lband", "broad") else FB.BANDS[b]["fam"] for b in BANDS}
        self.models = {b: FB.models_for(FB.BANDS[b], FIT[b]) for b in BANDS}
        self.mismatch = []
        for ref, (b, n, e) in self.map.items():
            if ref in X["parts"]:
                v = parse_value(X["parts"][ref]["value"])
                if v and abs(v / e["value"] - 1) > 0.01:
                    self.mismatch.append((ref, b, n, X["parts"][ref]["value"], e["value"]))

    def tc_class(self, ref):
        if ref in self.map:
            b, n, e = self.map[ref]
            if n[0] == "C":
                return "C0G"
            return "LQW18CN" if (b == "broad" and n in ("L2", "L4")) or (b == "lowband" and e.get("family") == "LQW18CN") else "LQW_ceramic"
        if ref[0] == "R":
            return "thick_film"
        if ref[0] == "C":
            return "C0G"
        if ref[0] == "L":
            return "LQW_ceramic"
        return None

    def tol(self, ref):
        if ref in self.map:
            return self.map[ref][2]["tol_rel"]
        return {"R": 0.01, "C": 0.05, "L": 0.02, "D": 0.3}.get(ref[0], 0.0)

    def z(self, ref, f, pv):
        """The part's impedance between its pads (pv: this board's per-part draws: scale, tc, dl)."""
        p = pv.get(ref, {})
        s = p.get("scale", 1.0) * (1 + p.get("tc", 0.0) * 1e-6 * pv.get("_dT", 0.0))
        dl = 1j * 2 * np.pi * f * p.get("dl", 0.0)
        if ref in self.map:
            b, n, e = self.map[ref]
            if n[0] == "L" and getattr(self, "lands", True):
                dl = dl + 1j * 2 * np.pi * f * CAL["l_term"]
            if ref in Z_OVERRIDE:                   # another part on these pads (decision scenario S6: a coaxial resonator)
                return Z_OVERRIDE[ref](f, s) + dl
            if b == "stub":
                return rp.Inductor(e["value"] * s, e["srf"], e["q"]).z(f) + dl
            return self.models[b][n](e["value"] * s).z(f) + dl
        val = self.X["parts"][ref]["value"]
        if ref[0] == "R":
            r = parse_value(val.replace("k", "e3")) if "k" in val else parse_value(val)
            return rp.Resistor(max(r, 0.02) * s).z(f) + dl
        if ref[0] == "C":
            c = parse_value(val.split()[0])
            return rp.Capacitor(c * s, tand=1e-3 if c < 50e-9 else 0.025).z(f) + dl
        if ref[0] == "D":              # the ESD diode: its capacitance (data sheet 0.05 pF) on an 0402's 0.4 nH
            return rp.Capacitor(0.05e-12 * s, esl=0.4e-9, tand=0.01).z(f) + dl
        if ref[0] == "L":
            v = parse_value(val)
            return lb.WireWound(v * s, "LQW18AN", None).z(f) + dl
        raise ValueError(ref)


# ---- the PE43711 at 0 dB: a circuit fitted to its data sheet's typical curves (figure 6 insertion loss at 25 and 85 C,
# figure 7 input return loss at 0 dB), read off the figures; frequencies in GHz, dB positive
PE_F = np.array([0.01, 0.5, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0])
PE_IL25 = np.array([0.95, 1.05, 1.2, 1.5, 1.65, 1.85, 2.05, 2.2])
PE_IL85 = np.array([1.10, 1.25, 1.45, 1.75, 1.85, 2.05, 2.30, 2.45])
PE_RL = np.array([20.0, 20.0, 20.0, 23.0, 28.0, 22.0, 19.0, 25.0])
_PE = {}


def pe_fit():
    if _PE:
        return _PE
    from scipy import optimize
    f = PE_F * 1e9

    def ab(f, x, temp):
        w = 2 * np.pi * f
        s = np.sqrt(np.maximum(f, 1.0) / 1e9)
        r = x[0] + x[1] * s + (temp - 25.0) / 60.0 * (x[5] + x[6] * s)
        return rp.cascade(rp.shunt(1j * w * x[3] * 1e-12), rp.series(1j * w * x[2] * 1e-9), rp.series(r + 0 * w),
                          rp.series(1j * w * x[2] * 1e-9), rp.shunt(1j * w * x[4] * 1e-12))

    def res(x):
        out = []
        for temp, il in ((25.0, PE_IL25), (85.0, PE_IL85)):
            s11, s21, _, _ = rp.s_params(ab(f, x, temp))
            out.append((-rp.db(s21) - il) * 10)
        s11, _, _, _ = rp.s_params(ab(f, x, 25.0))
        out.append((-rp.db(s11) - PE_RL)[PE_F <= 3.0] * 0.5)
        return np.concatenate(out)
    r = optimize.least_squares(res, [11.0, 2.0, 0.3, 0.2, 0.2, 1.5, 0.5], bounds=([0, 0, 0, 0, 0, 0, 0], [30, 20, 3, 2, 2, 10, 10]))
    _PE.update(x=r.x, ab=ab)
    return _PE


def pe_abcd(f, temp, var):
    P = pe_fit()
    m = P["ab"](f, P["x"], temp)
    g = 10 ** (-var.get("il_db", 0.0) / 20) * np.exp(1j * np.radians(var.get("ph_deg", 0.0)))
    return _scale_s21(m, g)


def _scale_s21(m, g):
    s11, s21, s12, s22 = rp.s_params(m)
    return FB.s_to_abcd(s11, s12 * g, s21 * g, s22)


# ---- the ETC1-1-13: three coupled windings (pin 1 to ground; pin 3 to the grounded centre tap, pin 4; the tap to
# pin 5), 1:1, magnetizing inductance set by the data sheet's 4.5 MHz lower limit (taken as its 1 dB point: 1.7 uH),
# then a matched 2-port with the data sheet's insertion loss above that (figure "insertion loss", less its 3 dB
# reference) and an assumed 100 ps internal delay
BAL_LM = 1.7e-6
BAL_K = 0.9999
BAL_TAU = 100e-12
BAL_F = np.array([0.0, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 8.0])
BAL_IL = np.array([0.25, 0.30, 0.45, 0.60, 0.80, 1.20, 1.80, 6.0])


def balun_y(f, var, T=0.0):
    """Y (F, 4, 4) over [u (winding node), p3, p5, out]: the windings u-p3-p5 and the loss 2-port u-out."""
    w = 2 * np.pi * np.maximum(f, 1.0)
    lm = BAL_LM * var.get("lm", 1.0) * (1 + 0.002 * T)            # ferrite: +0.2 %/C assumed (not published)
    L = np.array([[1, BAL_K / 2, BAL_K / 2], [BAL_K / 2, 0.25, 0.25 * BAL_K], [BAL_K / 2, 0.25 * BAL_K, 0.25]]) * lm
    G = np.linalg.inv(L)[None] / (1j * w)[:, None, None]
    A = np.diag([1.0, 1.0, -1.0])
    Yw = A.T @ G @ A
    il = np.interp(f / 1e9, BAL_F, BAL_IL) + var.get("il_db", 0.0)
    t = 10 ** (-il / 20) * np.exp(-1j * w * BAL_TAU + 1j * np.radians(var.get("ph_deg", 0.0)))
    Y = np.zeros((len(f), 4, 4), complex)
    Y[:, :3, :3] += Yw
    S = np.zeros((len(f), 2, 2), complex)
    S[:, 0, 1] = S[:, 1, 0] = t
    I2 = np.eye(2)[None]
    Yl = (I2 - S) @ np.linalg.inv(I2 + S) / 50.0
    idx = [0, 3]
    for a in range(2):
        for c in range(2):
            Y[:, idx[a], idx[c]] += Yl[:, a, c]
    return Y


# =====================================================================================================================
# 4. A piece of a path as a nodal network
# =====================================================================================================================
DESIGN = dict(line="design", gaps="design", row_ends="design", ladder_lines="design", branch="design", pads="design",
              lands="design", gnd="design", stubs="design", extras="design")
LAID = dict({k: "laid" for k in DESIGN}, pitch="laid",
            tie_unrouted=bool(int(os.environ.get("PATH_MODEL_TIE", "0"))))   # tie pads the copper leaves unconnected
EFFECTS = {   # what each toggle reverts, for the attribution table
    "line": "the line itself: openEMS's 52 ohm / eeff 3.48 with mask, er(f), against rf_lines' 49.8 ohm / 3.13",
    "row_ends": "the row's (and SW2-LS1's, the stub nodes') line lengths against filters_bank's",
    "ladder_lines": "the line between a ladder's series parts (lumped in the design)",
    "branch": "the copper from the line to each shunt part, and between an arm's parts (router-laid; vias, B.Cu)",
    "pads": "the pads' capacitance as laid against the design's C_NODE a node",
    "gnd": "each ground pad's vias against the design's 0.15 nH",
    "stubs": "the printed stubs as laid (their copper, the line model) against filters.py's 50 ohm, eeff 3.3",
    "extras": "the dangling fan-out via on the PE43711's RF1 line and the DNP amplifier pads' copper",
    "lands": "the 0402 inductors' land inductance (0.31 nH a part, fitted to openEMS) the design leaves out",
    "gaps": "the coplanar gaps and widths as laid (necks, 0.15-0.2 mm router tracks, open sides) against 0.29/0.25 mm",
}


class UF:
    def __init__(self):
        self.p = {}

    def find(self, a):
        self.p.setdefault(a, a)
        while self.p[a] != a:
            self.p[a] = self.p[self.p[a]]
            a = self.p[a]
        return a

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.p[ra] = rb


class Piece:
    """The nodal network of a piece of path: the spine nets of `steps` (extract_rf's), the parts in series between
    them, and every shunt tree hanging on them.  ports: the pad keys "REF.N" that are its terminals (one or two).
    role: 'head' (the flip-flop's two legs and the balun), 'in', 'row', 'stubsec', 'post'."""

    def __init__(self, X, P, steps, ports, role, band=None, opt=None, extra_nets=()):
        self.X, self.P, self.role, self.band = X, P, role, band
        self.opt = dict(LAID, **(opt or {}))
        self.uf = UF()
        self.el = []                 # elements: (kind, nodes, data)
        self.ports = ports
        spine = [s["net"] for s in steps] + list(extra_nets)
        self.series = []
        for s in steps:
            for a, b in s["group"]:
                self.series.append((a, b))
        self.spine_nets = spine
        self.series_refs = {a.split(".")[0] for a, b in self.series}
        self.nets_done = set()
        self.hung = set()
        self.tied = []
        self.port_keys = set(ports)
        # which spine lines are which (for the toggles)
        self.first_part = None
        for net in spine:
            self.add_net(net, spine=True)
        for a, b in self.series:
            ref = a.split(".")[0]
            if ref[0] == "U":
                self.el.append(("pe", (self.pad_node(a), self.pad_node(b)), dict(ref=ref)))
                continue
            self.el.append(("Z", (self.pad_node(a), self.pad_node(b)), dict(ref=ref)))
        self.finish()

    # -- nodes
    def nid(self, net, i):
        return self.uf.find(("n", net, i))

    def pad_node(self, key):
        ref, num = key.split(".")
        net = self.X["parts"][ref]["pins"][num]
        g = self.X["nets"].get(net)
        if g is None or key not in g["pads"]:
            return self.uf.find(("pad", key))
        return self.nid(net, g["pads"][key]["node"])

    def is_ladder_net(self, net):
        """A net between two ladder parts of the row (or two stub-section inductors)."""
        pads = set(self.X["nets"][net]["pads"])
        lad = [(a, b) for a, b in self.series if a.split(".")[0] in self.P.map]
        return any(b in pads for a, b in lad) and any(a in pads for a, b in lad)

    def add_net(self, net, spine=False):
        if net in self.nets_done or net == "GND" or net.startswith(("+", "-")):
            return
        self.nets_done.add(net)
        g = self.X["nets"].get(net)
        if g is None:
            return
        opt = self.opt
        ladder_net = self.is_ladder_net(net)
        for e in g["edges"]:
            a, b = e["n"]
            if e["kind"] in ("short", "short_via"):
                self.uf.union(("n", net, a), ("n", net, b))
        if opt["branch"] == "design":
            # the design hangs every shunt part on the node itself: tie each non-line pad to the net's first line pad
            # (this also joins a pad the router left unconnected)
            line_pads = [k for k in g["pads"] if k in self.port_keys or any(k in s_ for s_ in self.series)]
            if line_pads:
                n0 = ("n", net, g["pads"][line_pads[0]]["node"])
                for k, pd in g["pads"].items():
                    if k not in line_pads and not k.split(".")[0].startswith("TL"):
                        self.uf.union(("n", net, pd["node"]), n0)
        if opt.get("tie_unrouted") and opt["branch"] == "laid":
            # a pad on the net with no copper to the line (the planned board leaves some to a later router pass): a
            # planned 0.4 mm stub from the line, as the stand-in's arms
            line_pads = [k for k in g["pads"] if k in self.port_keys or any(k in s_ for s_ in self.series)]
            if line_pads:
                adj = {}
                for e in g["edges"]:
                    adj.setdefault(e["n"][0], []).append(e["n"][1])
                    adj.setdefault(e["n"][1], []).append(e["n"][0])
                seen, todo = set(), [g["pads"][line_pads[0]]["node"]]
                while todo:
                    n = todo.pop()
                    if n not in seen:
                        seen.add(n)
                        todo += adj.get(n, [])
                n0 = ("n", net, g["pads"][line_pads[0]]["node"])
                for k, pd in g["pads"].items():
                    if pd["node"] not in seen and not k.split(".")[0].startswith("TL"):
                        self.tied.append(k)
                        self.el.append(("line", (n0, ("n", net, pd["node"])),
                                        dict(len=STUB_MM, w=0.29, gap=[0.25, 0.25], layer="F.Cu", kind="planned_arm", net=net)))
        if opt["branch"] == "stub":
            # the planned layout's stand-in (the coordinator's re-placement): every arm centred on its node, its signal
            # pad STUB_MM from the line by planned 0.29 mm copper; an arm's own parts pad to pad (a net with no line
            # pad is tied); the router's copper and its vias are left out
            line_pads = [k for k in g["pads"] if k in self.port_keys or any(k in s_ for s_ in self.series)]
            if line_pads:
                n0 = ("n", net, g["pads"][line_pads[0]]["node"])
                for k, pd in g["pads"].items():
                    if k not in line_pads and not k.split(".")[0].startswith("TL"):
                        self.el.append(("line", (n0, ("n", net, pd["node"])),
                                        dict(len=STUB_MM, w=0.29, gap=[0.25, 0.25], layer="F.Cu", kind="planned_arm", net=net)))
            else:
                ks = list(g["pads"])
                for k in ks[1:]:
                    self.uf.union(("n", net, g["pads"][k]["node"]), ("n", net, g["pads"][ks[0]]["node"]))
        # spine or branch: a piece of copper is "branch" when it does not lie on the shortest route between the net's
        # series pads (the junction's own copper)
        on_spine = self.spine_edges(net, g) if spine else set()
        for i, e in enumerate(g["edges"]):
            a, b = e["n"]
            if e["kind"] == "line":
                kind = ("spine_ladder" if ladder_net else "spine") if i in on_spine else "branch"
                L = e["len"]
                if kind == "branch" and opt["branch"] == "design":
                    self.uf.union(("n", net, a), ("n", net, b))
                    continue
                if kind == "branch" and opt["branch"] == "stub":
                    continue
                if kind == "spine_ladder" and opt["ladder_lines"] == "design" and self.role in ("row",):
                    self.uf.union(("n", net, a), ("n", net, b))
                    continue
                if kind == "spine_ladder" and opt.get("pitch") == "planned" and self.role == "row" and self.band != "lowband":
                    L = L * self.node_scale(net, g, on_spine)
                if L < 0.003:
                    self.uf.union(("n", net, a), ("n", net, b))
                    continue
                self.el.append(("line", (("n", net, a), ("n", net, b)),
                                dict(len=L, w=e["w"], gap=e["gap"], layer=e["layer"], kind=kind, net=net)))
            elif e["kind"] == "via":
                if opt["branch"] == "design":
                    self.uf.union(("n", net, a), ("n", net, b))
                    continue
                if opt["branch"] == "stub":
                    continue
                self.el.append(("via", (("n", net, a), ("n", net, b)), dict(span=e["span"], layers=e["layers"])))
        # dangling via barrels (a via with copper on one layer only): a stub to the board's far side
        for v in g["vias"]:
            ns = v["nodes"]
            used = [n for n in ns if any(n in e["n"] for e in g["edges"] if e["kind"] in ("line", "short", "short_via"))]
            if len(used) == 1 and opt["extras"] == "laid":
                self.el.append(("viastub", (("n", net, used[0]),), dict(drill=v["drill"])))
        # pads: capacitance, and what hangs on them
        for key, pd in g["pads"].items():
            ref, num = key.split(".")
            if ref in DROP_REFS:                    # a part taken off the board (its pads with it)
                continue
            node = ("n", net, pd["node"])
            info = self.X["parts"].get(ref, {})
            if ref[0] not in "UTJ" and not pd["custom"]:
                self.el.append(("pad", (node,), dict(key=key, size=pd["size"], gaps=pd["gaps"], net=net,
                                                     dnp=info.get("dnp", False), ladder=ladder_net)))
            if key in self.port_keys or any(key in (a, b) for a, b in self.series):
                continue
            self.hang(key, node, net)

    def node_scale(self, net, g, on_spine):
        """The stand-in's planned pitch: a ladder node's line scaled to NODE_MM (never lengthened)."""
        tot = sum(g["edges"][i]["len"] for i in on_spine if g["edges"][i]["kind"] == "line")
        return min(1.0, NODE_MM / tot) if tot > 0 else 1.0

    def spine_edges(self, net, g):
        """The edges on the shortest route between the net's series pads (or ports)."""
        keys = [k for k in g["pads"] if k in self.port_keys or any(k in s for s in self.series)]
        if len(keys) < 2:
            return set()
        import heapq
        adj = {}
        for i, e in enumerate(g["edges"]):
            w = e.get("len", 0.0) if e["kind"] == "line" else (0.5 * e.get("span", 0) if e["kind"] == "via" else 0.0)
            adj.setdefault(e["n"][0], []).append((e["n"][1], i, w))
            adj.setdefault(e["n"][1], []).append((e["n"][0], i, w))
        out = set()
        src = g["pads"][keys[0]]["node"]
        for k in keys[1:]:
            dst = g["pads"][k]["node"]
            dist, prev, h, done = {src: 0.0}, {}, [(0.0, src)], set()
            while h:
                d, n = heapq.heappop(h)
                if n in done:
                    continue
                done.add(n)
                if n == dst:
                    break
                for m, i, w in adj.get(n, []):
                    if d + w + 1e-9 < dist.get(m, math.inf):
                        dist[m] = d + w + 1e-9
                        prev[m] = (n, i)
                        heapq.heappush(h, (dist[m], m))
            n = dst
            while n in prev:
                n, i = prev[n]
                out.add(i)
        return out

    def hang(self, key, node, net):
        """A pad on an included net that is not the line's: its part and what lies beyond."""
        ref, num = key.split(".")
        info = self.X["parts"].get(ref)
        if info is None or info.get("dnp") or ref in self.hung:
            return
        self.hung.add(ref)
        pins = info["pins"]
        if ref.startswith("TL"):
            g = self.X["nets"][net]
            pd = g["pads"][key]
            x0, y0, x1, y1 = pd["poly_box"]
            self.el.append(("stub", (node,), dict(ref=ref, len=max(x1 - x0, y1 - y0), w=min(x1 - x0, y1 - y0))))
            return
        if len(pins) != 2:
            if ref.startswith("U") and self.X["parts"][ref]["value"].startswith("LTC5582"):
                self.el.append(("Zg", (node,), dict(kind="ltc_in")))
            return
        far_num = next(n for n in pins if n != num)
        far_net = pins[far_num]
        val = info["value"]
        # lumped branches: the flip-flops' feeds and loopback taps (their far copper is on other layers and leaves the
        # zone; budget.py and bias_lb.py model them lumped)
        if ref[0] == "L" and val.startswith("100nH") and self.role == "head":
            self.el.append(("Zg", (node,), dict(kind="feed", ref=ref)))
            return
        if ref[0] == "R" and val.strip() in ("20", "22") and self.role == "head":
            self.el.append(("Zg", (node,), dict(kind="tap", ref=ref)))
            return
        far_key = "%s.%s" % (ref, far_num)
        if far_net == "GND":
            gp = self.X["gnd_pads"].get(far_key, {})
            self.el.append(("Zg", (node,), dict(kind="part_gnd", ref=ref, vias=gp.get("vias", []))))
            return
        if far_net.startswith(("+", "-")):
            self.el.append(("Zg", (node,), dict(kind="part_rail", ref=ref)))
            return
        far = self.pad_node(far_key)
        self.el.append(("Z", (node, far), dict(ref=ref)))
        self.add_net(far_net)

    def finish(self):
        """Number the nodes."""
        nodes = set()
        for kind, ns, d in self.el:
            for n in ns:
                nodes.add(self.uf.find(n))
        for k in self.ports:
            nodes.add(self.pad_node(k))
        self.index = {n: i for i, n in enumerate(sorted(nodes, key=str))}
        self.N = len(self.index)
        self.tanks = {}
        for kind, ns, d in self.el:
            if kind == "Zg" and d["kind"] == "part_gnd":
                n = self.uf.find(ns[0])
                self.tanks[n] = self.tanks.get(n, 0) + 1
        self.tank_idx = {}
        for n, c in self.tanks.items():
            if c >= 2:
                self.tank_idx[n] = self.N
                self.N += 1
        self.port_idx = [self.index[self.pad_node(k)] for k in self.ports]
        # the design's pads: C_NODE after each series ladder part (and at each stub node), C_PAD1 at the stub
        # section's two ends (filters_bank.ladder_abcd, stub_section)
        self.design_c = []
        h = self.P.ch and CH[self.P.ch]
        for a, b in self.series:
            ref = a.split(".")[0]
            if ref in self.P.map and self.P.map[ref][0] != "stub":
                self.design_c.append((self.pad_node(b), FB.C_NODE))
            elif ref in self.P.map:
                k = int(ref[-1])
                if k == 2:
                    self.design_c.append((self.pad_node(a), FB.C_PAD1))
                if k == 6:
                    self.design_c.append((self.pad_node(b), FB.C_PAD1))
                else:
                    self.design_c.append((self.pad_node(b), FB.C_NODE))
        self.design_c = list({self.uf.find(n): (n, c) for n, c in self.design_c}.values())
        for n, c in self.design_c:
            if self.uf.find(n) not in self.index:
                self.index[self.uf.find(n)] = self.N
                self.N += 1
        # the design's line lengths: the row's two ends (filters_bank.row_lines), balun-SW1 1.5 mm, SW2-LS1 1.0 mm,
        # 0.515 mm each side of a stub node
        self.design_scale()

    def design_scale(self):
        lines = [d for k, ns, d in self.el if k == "line" and d["kind"] != "branch"]
        for d in lines:
            d["scale_design"] = 1.0
        if self.role == "in":
            tot = sum(d["len"] for d in lines)
            for d in lines:
                d["scale_design"] = FB.LINE_BALUN_SW1_MM / tot
        elif self.role == "row":
            B = FB.BANDS[self.band]
            a, b = FB.row_lines(self.band, json.load(open(FB.OUT_JSON))["geometry"]["d_mm"],
                                FB.ladder_length(B["steps"], FB.sizes_of(B)))
            n0 = self.X["parts"][self.ports[0].split(".")[0]]["pins"][self.ports[0].split(".")[1]]
            n1 = self.X["parts"][self.ports[1].split(".")[0]]["pins"][self.ports[1].split(".")[1]]
            for net, tgt in ((n0, a), (n1, b)):
                ls = [d for d in lines if d["net"] == net]
                tot = sum(d["len"] for d in ls)
                for d in ls:
                    d["scale_design"] = tgt / tot if tot else 1.0
        elif self.role == "stubsec":
            n0 = self.X["parts"][self.ports[0].split(".")[0]]["pins"][self.ports[0].split(".")[1]]
            for net in {d["net"] for d in lines}:
                ls = [d for d in lines if d["net"] == net]
                tot = sum(d["len"] for d in ls)
                tgt = FB.LINE_SW2_LS1_MM if net == n0 else 2 * (FB.STUB_PITCH_MM - FB.L0402_PAD_PITCH_MM) / 2
                for d in ls:
                    d["scale_design"] = tgt / tot if tot else 1.0

    # -- evaluation
    def stamp_y(self, Y, i, j, y):
        if j is None:
            Y[:, i, i] += y
        else:
            Y[:, i, i] += y
            Y[:, j, j] += y
            Y[:, i, j] -= y
            Y[:, j, i] -= y

    def assemble(self, f, b, pv, LM, T=0.0, scale_len=None):
        nf = len(f)
        Y = np.zeros((nf, self.N, self.N), complex)
        w = 2 * np.pi * f
        idx = lambda n: self.index[self.uf.find(n)]
        opt = self.opt
        kpad = b.get("k_pad", CAL["k_pad"])
        for kind, ns, d in self.el:
            if kind == "line":
                i, j = idx(ns[0]), idx(ns[1])
                L = d["len"] * (d.get("scale_design", 1.0) if opt["row_ends"] == "design" and d["kind"] != "spine_ladder"
                                or (opt["row_ends"] == "design" and self.role == "stubsec") else 1.0)
                if L < 0.003:
                    Y[:, i, j] -= 1e6
                    Y[:, j, i] -= 1e6
                    Y[:, i, i] += 1e6
                    Y[:, j, j] += 1e6
                    continue
                s = (gap_of(d["gap"][0]) + gap_of(d["gap"][1])) / 2
                wl = d["w"]
                if opt["gaps"] == "design" and d["kind"] != "branch":
                    s, wl = FB.CPW_S, FB.CPW_W
                z, g = LM.zg(f, wl, s, b, d["layer"], T)
                gl = g * L * 1e-3
                sh = np.sinh(gl)
                y11 = 1.0 / (z * np.tanh(gl))
                y12 = -1.0 / (z * sh)
                Y[:, i, i] += y11
                Y[:, j, j] += y11
                Y[:, i, j] += y12
                Y[:, j, i] += y12
            elif kind == "pad":
                if opt["pads"] == "design" or (d["dnp"] and opt["extras"] == "design"):
                    continue
                i = idx(ns[0])
                wd, ln = max(d["size"]), min(d["size"])
                gs = [x for x in d["gaps"].values() if x is not None]
                s = float(np.median(gs)) if gs else 2.0
                c = LM.cap_per_m(wd, s, b) * ln * 1e-3 * kpad * b["pad_board"] / b["h_scale"] * pv.get("_node", {}).get(d["key"], 1.0)
                c += 0.01e-12 * b["fillet"]
                Y[:, i, i] += 1j * w * c
            elif kind == "Z":
                i, j = idx(ns[0]), idx(ns[1])
                y = 1.0 / self.P.z(d["ref"], f, pv)
                self.stamp_y(Y, i, j, y)
            elif kind == "Zg":
                i = idx(ns[0])
                if d["kind"] == "part_gnd" and opt["gnd"] == "design" and self.tanks.get(self.uf.find(ns[0]), 0) >= 2:
                    # the design's tank: both parts to one ground pad and one via (filters_bank's PCT)
                    g = self.tank_idx[self.uf.find(ns[0])]
                    self.stamp_y(Y, i, g, 1.0 / self.P.z(d["ref"], f, pv))
                    continue
                Y[:, i, i] += 1.0 / self.zg(d, f, b, pv, T)
            elif kind == "via":
                i, j = idx(ns[0]), idx(ns[1])
                # the barrel's length between its two layers on the six-layer stack (rf_lines.STACK6; extract_rf's
                # spans count layer steps on it since 2026-11-25), each dielectric with its draw's scale
                la, lb = d.get("layers", ("F.Cu", "B.Cu"))
                tt = abs(_depth(lb, b) - _depth(la, b)) + 0.035 * d["span"]
                lv = via_l(tt, b["drill"])
                cv = 0.10e-12 * (1 + 2 * (b["reg_mm"] / 0.2) ** 2)
                self.stamp_y(Y, i, j, 1.0 / (1j * w * lv))
                Y[:, i, i] += 1j * w * cv / 2
                Y[:, j, j] += 1j * w * cv / 2
            elif kind == "viastub":
                i = idx(ns[0])
                tt = _depth("B.Cu", b) + 0.1
                lv = via_l(tt, b["drill"])
                cv = 0.25e-12 * (1 + 2 * (b["reg_mm"] / 0.2) ** 2)
                Y[:, i, i] += 1.0 / (1j * w * lv + 1.0 / (1j * w * cv))
            elif kind == "stub":
                i = idx(ns[0])
                Y[:, i, i] += self.stub_y(d, f, b, LM, T)
            elif kind == "pe":
                i, j = idx(ns[0]), idx(ns[1])
                Yp = lb.abcd_to_y(pe_abcd(f, FB.T_ZONE + T, pv.get("_pe", {})))
                Y[:, i, i] += Yp[:, 0, 0]
                Y[:, i, j] += Yp[:, 0, 1]
                Y[:, j, i] += Yp[:, 1, 0]
                Y[:, j, j] += Yp[:, 1, 1]
        for n, g in self.tank_idx.items():
            if opt["gnd"] == "design":
                Y[:, g, g] += 1.0 / (1j * w * FB.L_VIA * b["via"])
            else:
                Y[:, g, g] += 1.0
        if opt["pads"] == "design":
            for n, c in self.design_c:
                i = self.index[self.uf.find(n)]
                Y[:, i, i] += 1j * w * c * b["pad_board"] / b["h_scale"]
        return Y

    def stub_y(self, d, f, b, LM, T):
        if self.opt["stubs"] == "design":
            er = FB.hb.ER_EFF * b.get("er", 4.4) / 4.4
            fs = {"TL%s01" % h: 4.4e9 for h in "23"}
            k = int(d["ref"][-1]) - 1
            L = FB.hb.stub_len(FB.STUB_F[k])
            beta = 2 * np.pi * f * np.sqrt(er) / C0
            return FB.stub_y(f, L, beta, FB.hb.STUB_Z)       # lossless unless FB.STUB_TAND is set (S2d)
        L = (d["len"] + b["etch_mm"] + b.get("stub_dl", 0.0)) * (1 + b.get("cte", 0.0) * T)
        z, g = LM.zg(f, d["w"], 0.25, b, "F.Cu", T)
        return np.tanh(g * L * 1e-3) / z

    def zg(self, d, f, b, pv, T):
        """Impedance to ground of a lumped branch."""
        w = 2 * np.pi * np.maximum(f, 1.0)
        k = d["kind"]
        if k == "part_gnd":
            ref = d["ref"]
            z = self.P.z(ref, f, pv)
            if self.opt["gnd"] == "design":
                lg = FB.L_VIA * b["via"]
            elif self.opt["gnd"] == "one_via":         # the stand-in: one via of its own just beyond each ground pad
                lg = (via_l(rf_lines.H * b["h_scale"], b["drill"]) + 0.1e-9 * 0.2) * b["via"]
            else:
                vs = [v for v in d["vias"] if v["edge_mm"] <= 0.6] or d["vias"][:1]
                l1 = via_l(rf_lines.H * b["h_scale"], b["drill"])
                if vs:
                    lg = (l1 + 0.1e-9 * vs[0]["edge_mm"]) / len(vs) ** 0.8 * b["via"]
                else:
                    lg = 0.3e-9 * b["via"]
            return z + 1j * w * lg
        if k == "part_rail":
            return self.P.z(d["ref"], f, pv)
        if k == "feed":
            stages = [(s["part"], s["damping_ohm"]) for s in json.load(open(os.path.join(BUILD, "bias_lb.json")))["stages"]]
            z1 = self.P.z(d["ref"], f, pv)
            rest = bl.feed_z(f, stages[1:])
            rest = 1 / (1 / rest + 1j * w * bl.C_PAD)
            return z1 + rest
        if k == "tap":
            return self.P.z(d["ref"], f, pv) + rp.Capacitor(100e-9, tand=0.025).z(f) + 50.0
        if k == "ltc_in":                       # LTC5582: 400 ohm || 0.5 pF differential, its other input at AC ground
            return 1.0 / (1 / 400.0 + 1j * w * 0.5e-12)
        raise ValueError(k)

    def two_port(self, f, b, pv, LM, extra_y=None, T=0.0):
        """Y-reduced to the two ports, then ABCD."""
        Y = self.assemble(f, b, pv, LM, T)
        if extra_y:
            for fn in extra_y:
                fn(Y)
        keep = self.port_idx
        Yr = lb._reduce(Y, keep)
        return lb.y_to_abcd(Yr)


# =====================================================================================================================
# 5. A channel's pieces, and a path's response
# =====================================================================================================================
def seg_steps(X, name):
    return X["segments"][name]["steps"]


class Channel:
    def __init__(self, X, ch, opt=None):
        self.X, self.ch, self.h = X, ch, CH[ch]
        self.P = Parts(ch, X)
        self.opt = dict(LAID, **(opt or {}))
        self.P.lands = self.opt["lands"] == "laid"
        h = self.h
        sq, sqb = seg_steps(X, "%s head Q" % ch), seg_steps(X, "%s head Qb" % ch)
        self.head = Piece(X, self.P, sq + sqb, ["U%s01.11" % h, "U%s01.10" % h, "T%s01.3" % h, "T%s01.5" % h],
                          "head", opt=self.opt)
        self.inp = Piece(X, self.P, seg_steps(X, "%s in" % ch), ["T%s01.1" % h, "U%s06.3" % h], "in", opt=self.opt)
        tail = seg_steps(X, "%s tail" % ch)
        k = next(i for i, s in enumerate(tail) if any(g[1] == "L%s96.2" % h for g in s["group"]))
        self.stubsec = Piece(X, self.P, tail[:k + 1], ["U%s07.3" % h, "L%s96.2" % h], "stubsec", opt=self.opt)
        self.post = Piece(X, self.P, tail[k + 1:], ["L%s96.2" % h, "J%s01.1" % h], "post", opt=self.opt)
        self.rows = {}
        for b in BANDS:
            st = seg_steps(X, "%s row %s" % (ch, b))
            p1 = st[0]["entry"][0]
            p2 = st[-1]["exit"][0]
            self.rows[b] = Piece(X, self.P, st, [p1, p2], "row", band=b, opt=self.opt)
            self.rows[b].sw = (p1, p2)

    def head_source(self, f, b, pv, LM, T=0.0):
        """(V_s, Z_s) at balun pin 1 for +1 A into Q and -1 A into Q-bar, each pin with its 50 ohm back-termination
        and 0.4 pF of pin (assumed)."""
        H = self.head
        Y = H.assemble(f, b, pv, LM, T)
        nf = len(f)
        w = 2 * np.pi * f
        iq, iqb, i3, i5 = H.port_idx
        N = H.N
        Yb = np.zeros((nf, N + 2, N + 2), complex)        # + the balun's winding node u and its output (pin 1)
        Yb[:, :N, :N] = Y
        u, o = N, N + 1
        bv = pv.get("_balun", {})
        Ybal = balun_y(f, bv, T)
        idx = [u, i3, i5, o]
        for a in range(4):
            for c in range(4):
                Yb[:, idx[a], idx[c]] += Ybal[:, a, c]
        for i, key in ((iq, "rt_q"), (iqb, "rt_qb")):
            Yb[:, i, i] += 1.0 / pv.get("_ff", {}).get(key, 50.0) + 1j * w * 0.4e-12
        I = np.zeros((nf, N + 2), complex)
        I[:, iq] = 1.0
        I[:, iqb] = -1.0
        V = np.linalg.solve(Yb, I[:, :, None])[:, :, 0]
        voc = V[:, o]
        I2 = np.zeros((nf, N + 2), complex)
        I2[:, o] = 1.0
        zs = np.linalg.solve(Yb, I2[:, :, None])[:, o, 0]
        return voc, zs

    def pieces(self, f, b, pv, LM, band, T=0.0):
        row = self.rows[band]
        p1 = int(row.sw[0].split(".")[1])
        p2 = int(row.sw[1].split(".")[1])
        temp = FB.T_ZONE + T
        sw1 = FB.sw_on_abcd(f, FB_PORT[p1], pv.get("_sw1", FB.SW), 1, temp)
        sw2 = FB.sw_on_abcd(f, FB_PORT[p2], pv.get("_sw2", FB.SW), 2, temp)
        out = dict(inp=self.inp.two_port(f, b, pv, LM, T=T), sw1=sw1, row=row.two_port(f, b, pv, LM, T=T), sw2=sw2,
                   stubsec=self.stubsec.two_port(f, b, pv, LM, T=T), post=self.post.two_port(f, b, pv, LM, T=T))
        nt = getattr(self, "notch", None)
        if nt and band in nt["bands"]:              # a GNSS notch part in series at the row's end, before SW2
            out["notch"] = nt["abcd"](f, pv, T)
        return out


FB_PORT = {23: 1, 20: 2, 11: 3, 8: 4}


def span_abcd(pc):
    if "notch" in pc:
        return rp.cascade(pc["inp"], pc["sw1"], pc["row"], pc["notch"], pc["sw2"], pc["stubsec"])
    return rp.cascade(pc["inp"], pc["sw1"], pc["row"], pc["sw2"], pc["stubsec"])


def jack_v(vs, zs, M, zl=50.0):
    a, b_, c, d = M[0, 0], M[0, 1], M[1, 0], M[1, 1]
    return vs / (a + b_ / zl + zs * c + zs * d / zl)


V_REF = 2 * 13.4615 * 1.0      # budget.py's flat node: 1 A into 50 || 25 || 72 ohm a side, differential, into 50 ohm


def path_response(chn, f, b, pv, LM, band, T=0.0):
    """Returns (H: V at the jack / V_REF, span S21 in 50 ohm)."""
    vs, zs = chn.head_source(f, b, pv, LM, T)
    pc = chn.pieces(f, b, pv, LM, band, T)
    span = span_abcd(pc)
    M = rp.cascade(span, pc["post"])
    v = jack_v(vs, zs, M)
    return v / V_REF, rp.s_params(span)[1], pc


# =====================================================================================================================
# 6. Draws: the board, the parts
# =====================================================================================================================
def draw_board(rng, groups=GROUPS):
    """A board dict: nominal unless its group is drawn."""
    b = dict(NOMINAL)
    for k, (lo, hi) in RANGES.items():
        if k == "pad_node":
            continue
        if GROUP_OF.get(k) in groups:
            b[k] = rng.uniform(lo, hi)
    return b


def draw_parts(rng, chn, groups=GROUPS, tc_draw=False):
    """Per-part draws of one channel: value (tolerance), placement (+-0.02 nH), tempco; the switches, the PE43711,
    the balun, the flip-flop's back-terminations; per-pad capacitance jitter."""
    pv = {}
    parts = "parts" in groups
    asm = "assembly" in groups
    for ref in chn.X["parts"]:
        t = chn.P.tol(ref)
        p = {}
        if parts and t:
            p["scale"] = 1 + rng.uniform(-1, 1) * t
        if asm and ref[0] in "CLRD":
            p["dl"] = rng.uniform(-0.02e-9, 0.02e-9)
        cls = chn.P.tc_class(ref)
        if cls and cls in TC_CLASS:
            tc, lo, hi = TC_CLASS[cls]
            p["tc"] = rng.uniform(lo, hi) if tc_draw else tc
        pv[ref] = p
    if parts:
        pv["_sw1"], pv["_sw2"] = FB.vary_sw(rng), FB.vary_sw(rng)
        pv["_pe"] = dict(il_db=rng.uniform(-0.1, 0.1), ph_deg=rng.uniform(-1, 1))
        pv["_balun"] = dict(il_db=rng.uniform(-0.1, 0.1), ph_deg=rng.uniform(-2, 2), lm=rng.uniform(0.8, 1.2))
        pv["_ff"] = dict(rt_q=rng.uniform(45, 55), rt_qb=rng.uniform(45, 55))
    if asm:
        pv["_node"] = {k: rng.uniform(B_FB["pad_node"]["lo"], B_FB["pad_node"]["hi"])
                       for net in chn.X["nets"].values() for k in net["pads"]}
    return pv


# =====================================================================================================================
# 7. Calibration against openEMS (the stub section as laid)
# =====================================================================================================================
def calibrate(X):
    """Fit the pads' capacitance scale and the 0402 inductor lands' inductance so that the stub section as laid
    (channel A, U207.3 pad centre to 1.0 mm past L296's outer pad, section_analyse.py's planes) matches openEMS's
    2-port: S11, S22 and the phase of S21 at 0.2-2.6 GHz.  |S21| is left out: the EM's lossless run carries
    filters_bank's losses, which leave out the stubs' dielectric loss this model has."""
    sys.path.insert(0, os.path.join(HERE, "em_stubs"))
    try:
        import section_analyse as SA
        ll = SA.Line(loss=False)
        f = ll.f
        e = SA.s_of(ll.deembed(SA.abcd(SA.load("built", loss=False), SA.load("built", loss=False, p2=True))))
        full = SA.s_of(SA.model(f))
        lossless = SA.s_of(SA.model(f, False, False, None))
    except Exception as ex:                       # noqa: BLE001
        print("calibration: no openEMS 2-port of the stub section (%s); pads x1, no land inductance" % ex)
        return dict(CAL)
    from scipy.optimize import least_squares
    sel = (f > 0.2e9) & (f < 2.6e9)
    fs = f[sel]
    tgt = (e[0][sel], e[1][sel] * full[1][sel] / lossless[1][sel], e[2][sel])
    b = dict(NOMINAL)
    LM = LineModel("built")
    ch = Channel(X, "A")

    def mine(kpad, lt):
        CAL["l_term"] = lt * 1e-9
        bb = dict(b, k_pad=kpad)
        S = ch.stubsec.two_port(fs, bb, {}, LM)
        w = 2 * np.pi * fs
        cpad = LM.cap_per_m(0.64, 0.25, bb) * 0.59e-3 * kpad + 0.01e-12
        z, g = LM.zg(fs, 0.29, 0.25, bb)
        tl = lambda mm: np.array([[np.cosh(g * mm * 1e-3), z * np.sinh(g * mm * 1e-3)], [np.sinh(g * mm * 1e-3) / z, np.cosh(g * mm * 1e-3)]])
        return rp.s_params(rp.cascade(tl(0.41), S, rp.shunt(1j * w * cpad), tl(1.295)))

    def res(x):
        s11, s21, _, s22 = mine(*x)
        d = np.concatenate([s11 - tgt[0], s22 - tgt[2]])
        return np.concatenate([d.real, d.imag, np.angle(s21 / tgt[1])])
    x0 = res([1.0, 0.0])
    r = least_squares(res, [1.0, 0.1], bounds=([0.2, 0.0], [3.0, 1.0]))
    CAL.update(k_pad=float(r.x[0]), l_term=float(r.x[1]) * 1e-9, fitted=True, rms=float(np.sqrt(np.mean(r.fun ** 2))),
               rms_uncalibrated=float(np.sqrt(np.mean(x0 ** 2))))
    s11, s21, _, s22 = mine(r.x[0], r.x[1])
    CAL["check"] = {"%.3g GHz" % (q / 1e9): dict(model_s11=float(rp.db(s11[i])), em_s11=float(rp.db(tgt[0][i])),
                                                 model_s21=float(rp.db(s21[i])), em_s21_with_model_loss=float(rp.db(tgt[1][i])),
                                                 phase_diff_deg=float(np.degrees(np.angle(s21[i] / tgt[1][i]))))
                    for q in (0.5e9, 1e9, 1.5e9, 1.875e9, 2.5e9) for i in [int(np.argmin(abs(fs - q)))]}
    return dict(CAL)


# =====================================================================================================================
# 8. Metrics, the design comparison and its causes
# =====================================================================================================================
F = FB.F
FB_GEOM = json.load(open(FB.OUT_JSON))["geometry"]


def design_span(f, band, pv=None):
    B = FB.BANDS[band]
    vals = {e["name"]: e["value"] for e in FIT_DESIGN[band]}
    lad = FB.ladder_abcd(f, B["steps"], vals, FB.models_for(B, FIT_DESIGN[band]))
    return rp.s_params(FB.path_abcd(f, band, lad, FB_GEOM["d_mm"], FB.ladder_length(B["steps"], FB.sizes_of(B))))[1]


def pass_sel(band, f=F):
    sel = np.zeros(len(f), bool)
    for lo, hi in FB.BANDS[band]["mean_bands"]:
        sel |= (f >= lo) & (f <= hi)
    return sel


def stop_bands(band):
    return [(lo, hi, t) for (lo, hi), kind, t in FB.BANDS[band]["report"] if kind == "stop"]


def gd(f, s):
    ph = np.unwrap(np.angle(s))
    return -np.gradient(ph, 2 * np.pi * f)


def metrics(f, s, band):
    """Pass-band loss (mean of |S21|^2), ripple, phase from linear, group delay, stop bands."""
    sel = pass_sel(band, f)
    g = rp.db(s)
    out = dict(mean_loss_db=float(-10 * np.log10(np.mean(np.abs(s[sel]) ** 2))))
    ripple = []
    for lo, hi in FB.BANDS[band]["mean_bands"]:
        q = (f >= lo) & (f <= hi)
        ripple.append(float(g[q].max() - g[q].min()))
    out["ripple_db"] = ripple
    t = gd(f, s)
    out["gd_ns_mean"] = float(np.mean(t[sel]) * 1e9)
    out["gd_ns_pp"] = [float((t[(f >= lo) & (f <= hi)].max() - t[(f >= lo) & (f <= hi)].min()) * 1e9)
                       for lo, hi in FB.BANDS[band]["mean_bands"]]
    for lo, hi, tgt in stop_bands(band):
        q = (f >= lo) & (f <= hi)
        out["stop %g-%g MHz" % (lo / 1e6, hi / 1e6)] = float(g[q].max())
    return out


def envelope(f, g, frac=0.025):
    lo = np.searchsorted(f, f * (1 - frac))
    hi = np.searchsorted(f, f * (1 + frac), side="right")
    return np.array([g[a:b_].max() for a, b_ in zip(lo, hi)])


def regions(f, mask):
    """Contiguous runs of True in mask: [(f_lo, f_hi, i_lo, i_hi)]."""
    out = []
    i = 0
    while i < len(f):
        if mask[i]:
            j = i
            while j + 1 < len(f) and mask[j + 1]:
                j += 1
            out.append((f[i], f[j], i, j))
            i = j + 1
        else:
            i += 1
    return out


def compare(X, ch, band, f=F):
    """The laid span against the design, and what each layout effect does: for each effect, the laid response with
    that effect reverted to the design's assumption (the difference is the effect's share), and the design with only
    that effect laid."""
    b = dict(NOMINAL)
    ref = design_span(f, band)
    laid = path_response(Channel(X, ch), f, b, {}, LineModel("built"), band)[1]
    rev, only = {}, {}
    for k in DESIGN:
        o = dict(LAID)
        o[k] = "design"
        if k == "lands":
            pass
        rev[k] = path_response(Channel(X, ch, o), f, b, {}, LineModel("design" if k == "line" else "built"), band)[1]
        o = dict(DESIGN)
        o[k] = "laid"
        only[k] = path_response(Channel(X, ch, o), f, b, {}, LineModel("built" if k == "line" else "design"), band)[1]
    return ref, laid, rev, only


LANDS_OFF = {"lands"}


def findings(f, band, ref, laid, rev, only):
    """Every place where the laid response leaves the design's by more than 0.2 dB in band or 3 dB in a stop band
    (stop bands: worse, i.e. less rejection; also more), with the effects that cause it."""
    d = rp.db(laid) - rp.db(ref)
    out = []
    sel = pass_sel(band, f)
    stops = np.zeros(len(f), bool)
    for lo, hi, t in stop_bands(band):
        stops |= (f >= lo) & (f <= hi)
    # stop bands are judged on their envelope (the worst |S21| within +-2.5 %), as rejection is, and only where
    # either response is above -80 dB
    env = lambda s: envelope(f, rp.db(s))
    E = dict(ref=env(ref), laid=env(laid))
    de = E["laid"] - E["ref"]
    for kind, m, thr in (("pass", sel, 0.2), ("stop", stops & ~sel, 3.0)):
        dd = d if kind == "pass" else de
        live = np.ones(len(f), bool) if kind == "pass" else (np.maximum(E["laid"], E["ref"]) > -80)
        for lo, hi, i0, i1 in regions(f, m & live & (np.abs(dd) > thr)):
            k = i0 + int(np.argmax(np.abs(dd[i0:i1 + 1])))
            causes = []
            for e in rev:
                if kind == "pass":
                    share = float(rp.db(laid[k]) - rp.db(rev[e][k]))      # what reverting the effect would undo
                    alone = float(rp.db(only[e][k]) - rp.db(ref[k]))
                else:
                    share = float(E["laid"][k] - envelope(f, rp.db(rev[e]))[k])
                    alone = float(envelope(f, rp.db(only[e]))[k] - E["ref"][k])
                causes.append((e, share, alone))
            causes.sort(key=lambda t: -abs(t[1]))
            out.append(dict(kind=kind, f_lo_mhz=float(lo / 1e6), f_hi_mhz=float(hi / 1e6), worst_at_mhz=float(f[k] / 1e6),
                            delta_db=float(dd[k]), design_db=float(rp.db(ref[k]) if kind == "pass" else E["ref"][k]),
                            laid_db=float(rp.db(laid[k]) if kind == "pass" else E["laid"][k]),
                            causes=[dict(effect=e, undo_db=s, alone_db=a) for e, s, a in causes[:4]]))
    return out


# =====================================================================================================================
# 9. Monte Carlo
# =====================================================================================================================
def mc_grid(band):
    r = REPORT[band]
    st = GD_STEP[band]
    lo, hi = FB.BANDS[band]["inband"]
    fan = np.linspace(max(lo * 0.5, 1e6), hi * 1.25, 160) if band != "broad" else np.geomspace(5e6, hi * 1.2, 160)
    return np.unique(np.concatenate([r - st, r, r + st, fan]))


_W = {}


def _worker_init(X, opt=None):
    _W["X"] = X
    _W["ch"] = {c: Channel(X, c, opt) for c in CH}
    _W["LM"] = LineModel("built")
    _W["grid"] = {b: mc_grid(b) for b in BANDS}


def _board(args):
    """One board: a board-wide draw shared by both channels, each channel's own parts; H on each band's grid."""
    seed, groups, dT, tc_draw = args
    rng = np.random.default_rng(seed)
    b = draw_board(rng, groups)
    er_tc = rng.uniform(*TC_CLASS["laminate_er"][1:]) if tc_draw else TC_CLASS["laminate_er"][0]
    cte = rng.uniform(*TC_CLASS["laminate_cte"][1:]) if tc_draw else TC_CLASS["laminate_cte"][0]
    out = {}
    for c, chn in _W["ch"].items():
        pv = draw_parts(rng, chn, groups, tc_draw)
        for band in BANDS:
            f = _W["grid"][band]
            H = path_response(chn, f, b, pv, _W["LM"], band)[0]
            if dT:
                pv["_dT"] = dT
                bt = dict(b, er_tc=er_tc * 1e-6, cte=cte * 1e-6)
                Ht = path_response(chn, f, bt, pv, _W["LM"], band, T=dT)[0]
                pv["_dT"] = 0.0
                out[(c, band)] = (H, Ht)
            else:
                out[(c, band)] = H
    return out


def run_mc(X, n, groups=GROUPS, seed0=1000, pool=None, dT=0.0, tc_draw=False):
    args = [(seed0 + i, tuple(groups), dT, tc_draw) for i in range(n)]
    res = pool.map(_board, args, chunksize=max(1, n // 112)) if pool else [_board(a) for a in args]
    return res


def spreads(X, res, nominal):
    """Per channel and band, at the report frequencies: magnitude (dB) and phase (deg) against the nominal board
    (2.5-97.5 % and sigma), the phase with each board's best-fit delay and offset removed, and the group delay."""
    out = {}
    for c in CH:
        for band in BANDS:
            f = mc_grid(band)
            r = REPORT[band]
            st = GD_STEP[band]
            ii = np.searchsorted(f, r)
            im, ip = np.searchsorted(f, r - st), np.searchsorted(f, r + st)
            H = np.array([x[(c, band)] for x in res])
            H0 = nominal[(c, band)]
            dm = rp.db(H[:, ii]) - rp.db(H0[ii])
            dp = np.degrees(np.angle(H[:, ii] / H0[ii]))
            # the phase less each board's own delay and offset (a straight line in f through its in-band points)
            A = np.vstack([np.ones(len(r)), r / 1e9]).T
            coef = np.linalg.lstsq(A, dp.T, rcond=None)[0]
            dpl = dp - (A @ coef).T
            gdel = (np.angle(H[:, im] / H[:, ip])) / (2 * np.pi * 2 * st) * 1e12
            gd0 = (np.angle(H0[im] / H0[ip])) / (2 * np.pi * 2 * st) * 1e12
            dg = gdel - gd0
            q = lambda a: dict(lo=np.percentile(a, 2.5, axis=0).tolist(), hi=np.percentile(a, 97.5, axis=0).tolist(),
                               sigma=np.std(a, axis=0).tolist())
            out["%s %s" % (c, band)] = dict(f_mhz=(r / 1e6).tolist(), nominal_db=rp.db(H0[ii]).tolist(),
                                            nominal_gd_ps=gd0.tolist(), mag_db=q(dm), phase_deg=q(dp), phase_less_delay_deg=q(dpl),
                                            gd_ps=q(dg), delay_ps=dict(sigma=float(np.std(-coef[1] / 360 * 1e3)),
                                                                       lo=float(np.percentile(-coef[1] / 360 * 1e3, 2.5)),
                                                                       hi=float(np.percentile(-coef[1] / 360 * 1e3, 97.5))),
                                            summary=dict(mag_db_95=float(np.max(np.percentile(np.abs(dm), 95, axis=0))),
                                                         mag_db_sigma_mean=float(np.mean(np.std(dm, axis=0))),
                                                         phase_deg_95=float(np.max(np.percentile(np.abs(dp), 95, axis=0))),
                                                         phase_less_delay_deg_95=float(np.max(np.percentile(np.abs(dpl), 95, axis=0))),
                                                         gd_ps_95=float(np.max(np.percentile(np.abs(dg), 95, axis=0)))))
    return out


def channel_diff(res):
    """A against B on the same board (the board-wide draws shared): the spread of H_A / H_B about its nominal."""
    out = {}
    for band in BANDS:
        f = mc_grid(band)
        ii = np.searchsorted(f, REPORT[band])
        R = np.array([x[("A", band)][ii] / x[("B", band)][ii] for x in res])
        R0 = np.median(R, axis=0)
        out[band] = dict(mag_db_95=float(np.max(np.percentile(np.abs(rp.db(R) - rp.db(R0)), 95, axis=0))),
                         phase_deg_95=float(np.max(np.percentile(np.abs(np.degrees(np.angle(R / R0))), 95, axis=0))))
    return out


# =====================================================================================================================
# 10. Plots (the dataviz skill's reference palette, as filters_bank.py uses it)
# =====================================================================================================================
COLOURS = {"hband": "#2a78d6", "lowband": "#eb6834", "lband": "#1baf7a", "broad": "#eda100"}
INK, MUTED, GRID, SURF = "#0b0b0b", "#52514e", "#e4e3df", "#fcfcfb"


def _style(ax):
    ax.set_facecolor(SURF)
    ax.grid(True, which="both", color=GRID, lw=0.6)
    ax.tick_params(colors=MUTED, labelsize=8)
    for sp in ax.spines.values():
        sp.set_color(GRID)


def plot_compare(cmp, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(4, 2, figsize=(11, 12.5), gridspec_kw=dict(width_ratios=[1.35, 1]))
    fig.patch.set_facecolor(SURF)
    for r, band in enumerate(BANDS):
        lo, hi = FB.BANDS[band]["inband"]
        ax, bx = axes[r]
        x = F / 1e6
        ref = cmp["A"][band]["ref"]
        sel = (F >= lo * 0.3) & (F <= min(hi * 2.2, 4.5e9))
        ax.plot(x[sel], rp.db(ref)[sel], color=INK, lw=1.2, ls="--", label="filters_bank.py design")
        ax.plot(x[sel], rp.db(cmp["A"][band]["laid"])[sel], color=COLOURS[band], lw=1.8, label="as laid, channel A")
        ax.plot(x[sel], rp.db(cmp["B"][band]["laid"])[sel], color=COLOURS[band], lw=1.2, ls=":", label="as laid, channel B")
        ax.set_xscale("log")
        ax.set_ylim(-80, 2)
        ax.set_ylabel("S21 (dB), balun pin 1 to LS5", color=INK, fontsize=8.5)
        ax.set_title(TITLE[band], color=INK, fontsize=9.5, loc="left")
        ax.legend(loc="lower left", fontsize=7.5, frameon=False)
        sp = (F >= lo * 0.7) & (F <= hi * 1.15)
        for c, ls in (("A", "-"), ("B", ":")):
            bx.plot(x[sp], rp.db(cmp[c][band]["laid"])[sp] - rp.db(ref)[sp], color=COLOURS[band], lw=1.6 if c == "A" else 1.2,
                    ls=ls, label="channel %s" % c)
        bx.axhspan(-0.2, 0.2, color=GRID, zorder=0)
        bx.axhline(0, color=MUTED, lw=0.8)
        bx.set_ylim(-20, 6)
        bx.set_ylabel("as laid - design (dB)", color=INK, fontsize=8.5)
        bx.legend(loc="lower left", fontsize=7.5, frameon=False)
        for a in (ax, bx):
            _style(a)
    axes[-1][0].set_xlabel("frequency (MHz)", color=INK)
    axes[-1][1].set_xlabel("frequency (MHz)", color=INK)
    fig.suptitle("DroneChirp-TXR: the bank's paths as laid against the design (nominal parts)", color=INK, fontsize=11, x=0.01, ha="left")
    fig.tight_layout()
    fig.savefig(path, dpi=120, facecolor=SURF)
    plt.close(fig)


def plot_fan(res, nominal, path, ch="A", n=200):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(4, 2, figsize=(11, 12.5))
    fig.patch.set_facecolor(SURF)
    for r, band in enumerate(BANDS):
        f = mc_grid(band)
        lo, hi = FB.BANDS[band]["inband"]
        sel = (f >= lo) & (f <= hi)
        x = f[sel] / 1e6
        H0 = nominal[(ch, band)][sel]
        ax, bx = axes[r]
        for k in range(min(n, len(res))):
            H = res[k][(ch, band)][sel]
            ax.plot(x, rp.db(H), color=COLOURS[band], lw=0.5, alpha=0.18)
            bx.plot(x, np.degrees(np.angle(H / H0)), color=COLOURS[band], lw=0.5, alpha=0.18)
        ax.plot(x, rp.db(H0), color=INK, lw=1.4, label="nominal board")
        ax.plot([], [], color=COLOURS[band], lw=1.0, label="%d Monte Carlo boards" % min(n, len(res)))
        bx.axhline(0, color=INK, lw=1.0)
        ax.set_ylabel("jack / flat node (dB)", color=INK, fontsize=8.5)
        bx.set_ylabel("phase - nominal (deg)", color=INK, fontsize=8.5)
        ax.set_title("%s, channel %s: magnitude" % (TITLE[band], ch), color=INK, fontsize=9.5, loc="left")
        bx.set_title("phase against the nominal board", color=INK, fontsize=9.5, loc="left")
        ax.legend(loc="lower left", fontsize=7.5, frameon=False)
        lo_db = np.percentile(rp.db(np.array([res[k][(ch, band)][sel] for k in range(len(res))])), 1)
        ax.set_ylim(max(lo_db - 2, -60), rp.db(H0).max() + 2)
        if band == "broad":
            ax.set_xscale("log")
            bx.set_xscale("log")
        for a in (ax, bx):
            _style(a)
            if band in ("lband", "broad"):
                a.axvspan(1559, 1610, color=GRID, zorder=0)
    axes[-1][0].set_xlabel("frequency (MHz)", color=INK)
    axes[-1][1].set_xlabel("frequency (MHz)", color=INK)
    fig.suptitle("DroneChirp-TXR: the signal at the jack over Monte Carlo boards (parts, laminate, copper, etch, mask, vias, "
                 "registration, assembly)", color=INK, fontsize=10, x=0.01, ha="left")
    fig.tight_layout()
    fig.savefig(path, dpi=120, facecolor=SURF)
    plt.close(fig)


# =====================================================================================================================
# 11. Main
# =====================================================================================================================
def _cmp_job(args):
    ch, band = args
    X = _W["X"]
    ref, laid, rev, only = compare(X, ch, band)
    H = path_response(Channel(X, ch), F, dict(NOMINAL), {}, LineModel("built"), band)[0]
    return (ch, band), dict(ref=ref, laid=laid, rev=rev, only=only, H=H)


def _arr(a):
    return [round(float(x), 4) for x in a]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--nominal", action="store_true")
    ap.add_argument("--n", type=int, default=1000)
    ap.add_argument("--n-group", type=int, default=300)
    ap.add_argument("--jobs", type=int, default=28)
    ap.add_argument("--revert", action="append", default=[],
                    help="run the Monte Carlo with these layout effects reverted to the design (e.g. branch: every shunt "
                         "arm tied to its node); writes build/path_model_<effects>.json")
    a = ap.parse_args()
    variant = {k: "design" for k in a.revert}
    out_json = OUT if not variant else OUT.replace(".json", "_" + "_".join(sorted(variant)) + ".json")
    tag = "" if not variant else "_" + "_".join(sorted(variant))
    if a.quick:
        a.n, a.n_group = 120, 60
    t0 = time.time()
    X = json.load(open(EXTRACT))
    set_stack(X.get("stack"))
    cal = calibrate(X)
    print("openEMS calibration of the pads and lands: k_pad %.3f, 0402 inductor lands %.3f nH (rms %.4f, %.4f before)"
          % (cal["k_pad"], cal["l_term"] * 1e9, cal.get("rms", 0), cal.get("rms_uncalibrated", 0)))
    if os.environ.get("PATH_MODEL_LANDS"):          # the land inductance chosen for the board (sim/PATH_MODEL.md 9.4)
        CAL["l_term"] = float(os.environ["PATH_MODEL_LANDS"]) * 1e-9
        cal = dict(cal, l_term_used=CAL["l_term"])
        print("lands set to %.2f nH" % (CAL["l_term"] * 1e9))
    import multiprocessing as mp
    pool = mp.get_context("fork").Pool(a.jobs, initializer=_worker_init, initargs=(X, variant))
    _worker_init(X, variant)
    out = dict(note="sim/path_model.py: the post-layout model of the RF paths (build/rf_extract.json), against "
                    "filters_bank.py's design, over Monte Carlo boards, and its temperature drift",
               values=VALUES or FB.OUT_JSON, tie_unrouted=LAID["tie_unrouted"],
               extract=dict(board=X["board"], mtime=X["board_mtime"]), calibration=cal, line=dict(EM, closed_form=dict(
                   z=rf_lines.cpwg_z0(0.29, 0.25)[0], eeff=rf_lines.cpwg_z0(0.29, 0.25)[1])),
               board_ranges={k: dict(lo=v[0], hi=v[1], nom=NOMINAL[k], group=GROUP_OF.get(k),
                                     src=(B_FB.get(k) or EXTRA.get(k))["src"]) for k, v in RANGES.items()},
               value_mismatch={c: [list(m) for m in Channel(X, c).P.mismatch] for c in CH}, effects=EFFECTS)
    out["variant"] = variant
    # ---- the comparison with the design
    jobs = [(c, b) for c in CH for b in BANDS] if not variant else []
    cmp = {c: {} for c in CH}
    for (c, b), r in pool.map(_cmp_job, jobs):
        cmp[c][b] = r
    out["compare"] = {}
    for c in (CH if not variant else ()):
        for b in BANDS:
            r = cmp[c][b]
            out["compare"]["%s %s" % (c, b)] = dict(
                design=metrics(F, r["ref"], b), laid=metrics(F, r["laid"], b),
                revert={k: metrics(F, v, b) for k, v in r["rev"].items()},
                only={k: metrics(F, v, b) for k, v in r["only"].items()},
                findings=findings(F, b, r["ref"], r["laid"], r["rev"], r["only"]),
                jack=dict(mean_db=float(10 * np.log10(np.mean(np.abs(r["H"][pass_sel(b)]) ** 2))),
                          at={"%g MHz" % (q / 1e6): float(np.interp(q, F, rp.db(r["H"]))) for q in REPORT[b][::3]}))
    print("comparison done (%.0f s)" % (time.time() - t0))
    if not variant:
        plot_compare(cmp, os.path.join(HERE, "path_compare.png"))
    if a.nominal:
        json.dump(out, open(OUT, "w"), indent=1, default=float)
        pool.close()
        return
    # ---- Monte Carlo: everything, then each group alone
    nominal = _board((0, (), 0.0, False))
    res = run_mc(X, a.n, GROUPS, 1000, pool)
    out["mc"] = dict(n=a.n, groups=GROUPS, spreads=spreads(X, res, nominal), channel_a_vs_b=channel_diff(res))
    print("Monte Carlo, %d boards (%.0f s)" % (a.n, time.time() - t0))
    plot_fan(res, nominal, os.path.join(HERE, "path_mc_fan_A%s.png" % tag), "A")
    plot_fan(res, nominal, os.path.join(HERE, "path_mc_fan_B%s.png" % tag), "B")
    shares = {}
    for g in GROUPS:
        rg = run_mc(X, a.n_group, [g], 50000 + 1000 * GROUPS.index(g), pool)
        sg = spreads(X, rg, nominal)
        for key, v in sg.items():
            shares.setdefault(key, {})[g] = dict(mag_var=float(np.mean(np.square(v["mag_db"]["sigma"]))),
                                                 phase_var=float(np.mean(np.square(v["phase_deg"]["sigma"]))),
                                                 phase_ld_var=float(np.mean(np.square(v["phase_less_delay_deg"]["sigma"]))),
                                                 gd_var=float(np.mean(np.square(v["gd_ps"]["sigma"]))))
        print("  group %s alone, %d boards (%.0f s)" % (g, a.n_group, time.time() - t0))
    for key, d in shares.items():
        for m in ("mag_var", "phase_var", "phase_ld_var", "gd_var"):
            tot = sum(v[m] for v in d.values()) or 1.0
            for g in d:
                d[g][m.replace("_var", "_share")] = d[g][m] / tot
    out["mc"]["variance_by_group"] = shares
    # ---- temperature: +1 C of the zone with the best-estimate coefficients, then over the coefficients' ranges
    tn = _board((0, (), 1.0, False))
    tr = run_mc(X, a.n_group, GROUPS, 90000, pool, dT=1.0, tc_draw=True)
    temp = {}
    for c in CH:
        for b in BANDS:
            f = mc_grid(b)
            ii = np.searchsorted(f, REPORT[b])
            H, Ht = tn[(c, b)]
            dm = (rp.db(Ht) - rp.db(H))[ii]
            dp = np.degrees(np.angle(Ht / H))[ii]
            D = np.array([rp.db(x[(c, b)][1][ii]) - rp.db(x[(c, b)][0][ii]) for x in tr])
            P = np.array([np.degrees(np.angle(x[(c, b)][1][ii] / x[(c, b)][0][ii])) for x in tr])
            temp["%s %s" % (c, b)] = dict(f_mhz=_arr(REPORT[b] / 1e6), per_c_db=_arr(dm), per_c_deg=_arr(dp),
                                          per_c_db_95=_arr(np.percentile(np.abs(D), 95, axis=0)),
                                          per_c_deg_95=_arr(np.percentile(np.abs(P), 95, axis=0)),
                                          worst=dict(db=float(np.max(np.abs(dm))), deg=float(np.max(np.abs(dp))),
                                                     db_95=float(np.max(np.percentile(np.abs(D), 95, axis=0))),
                                                     deg_95=float(np.max(np.percentile(np.abs(P), 95, axis=0)))))
    out["temperature"] = temp
    if not variant:
        out["board_sensitivity"] = dict(laid=board_sensitivity(X), branch_reverted=board_sensitivity(X, {"branch": "design"}))
    pool.close()
    json.dump(out, open(out_json, "w"), indent=1, default=float)
    print("wrote %s (%.0f s)" % (out_json, time.time() - t0))
    report(out)


def report(out):
    print("\n== as laid against the design (nominal parts): mean pass-band loss, dB")
    for key, v in out["compare"].items():
        print("  %-10s design %.2f laid %.2f; jack %.2f dB; findings: %d" % (key, v["design"]["mean_loss_db"], v["laid"]["mean_loss_db"],
                                                                         v["jack"]["mean_db"], len(v["findings"])))
        for fnd in v["findings"][:6]:
            print("     %s %.0f-%.0f MHz: %+.1f dB at %.0f (design %.1f, laid %.1f); %s" % (
                fnd["kind"], fnd["f_lo_mhz"], fnd["f_hi_mhz"], fnd["delta_db"], fnd["worst_at_mhz"], fnd["design_db"], fnd["laid_db"],
                ", ".join("%s %+.1f" % (c["effect"], c["undo_db"]) for c in fnd["causes"][:3])))
    if "mc" in out:
        print("\n== Monte Carlo spreads in band (95 %% of boards, worst report frequency)")
        for key, v in out["mc"]["spreads"].items():
            s = v["summary"]
            print("  %-10s +-%.2f dB, +-%.1f deg (+-%.1f deg less delay), group delay +-%.0f ps; delay sigma %.1f ps" % (
                key, s["mag_db_95"], s["phase_deg_95"], s["phase_less_delay_deg_95"], s["gd_ps_95"], v["delay_ps"]["sigma"]))
        print("  A against B on one board:", {b: (round(v["mag_db_95"], 2), round(v["phase_deg_95"], 1)) for b, v in out["mc"]["channel_a_vs_b"].items()})
        print("\n== variance shares (magnitude / phase)")
        for key, d in out["mc"]["variance_by_group"].items():
            print("  %-10s " % key + "  ".join("%s %.0f/%.0f%%" % (g, 100 * x["mag_share"], 100 * x["phase_share"]) for g, x in d.items()))
        print("\n== temperature, per C of the zone (best estimate; 95 % over the coefficients' ranges)")
        for key, v in out["temperature"].items():
            w = v["worst"]
            print("  %-10s %.4f dB, %.3f deg (95 %%: %.4f dB, %.3f deg)" % (key, w["db"], w["deg"], w["db_95"], w["deg_95"]))



def board_sensitivity(X, opt=None, ch="A"):
    """Each board-level parameter alone at the two ends of its range (the rest nominal): the in-band change of
    magnitude and phase at the report frequencies, as the standard deviation a uniform draw over the range gives
    (|hi - lo| / sqrt 12), the median over the band's frequencies."""
    chn = Channel(X, ch, opt)
    LM = LineModel("built")
    out = {}
    for band in BANDS:
        f = REPORT[band]
        rows = {}
        for k, (lo, hi) in RANGES.items():
            if k == "pad_node":
                continue
            Hs = []
            for v in (lo, hi):
                b = dict(NOMINAL)
                b[k] = v
                Hs.append(path_response(chn, f, b, {}, LM, band)[0])
            dm = np.abs(rp.db(Hs[1]) - rp.db(Hs[0])) / math.sqrt(12)
            dp = np.abs(np.degrees(np.angle(Hs[1] / Hs[0]))) / math.sqrt(12)
            rows[k] = dict(group=GROUP_OF.get(k), mag_db_sigma=float(np.median(dm)), phase_deg_sigma=float(np.median(dp)),
                           mag_db_sigma_max=float(dm.max()), phase_deg_sigma_max=float(dp.max()))
        out[band] = dict(sorted(rows.items(), key=lambda t: -t[1]["phase_deg_sigma"]))
    return out


if __name__ == "__main__":
    main()
