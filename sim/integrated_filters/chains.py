#!/usr/bin/env python3
"""sim/integrated_filters/chains.py - integrated-filter chains for the four bands, cascaded and compared with today's LC rows.

Each chain is a cascade, in 50 ohm, of:
- **Mini-Circuits LTCC filters** from their measured S-parameters (the .s2p files in this directory, one directory a model).
  Where a model has files at -55, +25 and +100/+125 C, the response at 65 C is interpolated between +25 C and the hot file
  (dB and phase, linearly in temperature). Where it has only +25 C files (two units), the family's measured edge tempco
  (LFCN_TC_PPM) moves it in frequency.
- **The GNSS notch parts** of sim/notch_parts (RF360 B8666, Knowles N016MD9S), through sim/notch_model.py: digitised typical
  curves with minimum phase, the B8666 at -30 ppm/C. No S-parameters exist for them.
- **LC sections** where no integrated part can make the edge (the high-pass edges at 10, 320 and 650 MHz, the low band's
  250 -> 290 MHz): filters_bank.py's ladder and part models, 0.15 pF of pads a node, 0.15 nH of via, and 0.20 nH of land
  on each inductor. Their values are fitted here with the integrated parts in place, then snapped to JLCPCB stock.
- 1 mm of the board's 50 ohm CPWG between neighbouring parts.

Two views of each chain:
- **alone:** the chain between 50 ohm ports. The masks apply to it directly.
- **span:** the chain in place of the ladder in filters_bank.path_abcd: balun pin 1, SW1, the row's lines, the chain, SW2
  and the stub section, at 65 C. This is the convention of build/decision_scenarios.json's span_nominal_db, so today's S1
  rows compare directly. Pass masks are then on (span - the same path with the row all line), as filters_bank.py's are.

Monte Carlo (N boards): each LTCC part moves in frequency (normal, sigma LTCC_SIGMA, clipped at 2.5 sigma) and gains an extra
common ground inductance (uniform 0-LG_MAX) and extra pad capacitance at each port; the notch parts take notch_model.draw();
the LC parts their tolerance, pads x0.7-1.3, vias x0.7-1.5 and lands 0.10-0.31 nH; the span also draws both switches and
the board (filters_bank.vary_sw / vary_board).

    ~/.local/micromamba/envs/em/bin/python sim/integrated_filters/chains.py            # fit, evaluate, write results.json + figures
    ... --mc 400                                                                        # Monte Carlo boards (default 300)

The .s2p files are vendor data: read here as numbers only.
"""
import glob
import json
import math
import os
import re
import sys

import numpy as np
from scipy.optimize import least_squares

HERE = os.path.dirname(os.path.abspath(__file__))
SIM = os.path.dirname(HERE)
ROOT = os.path.dirname(SIM)
sys.path.insert(0, SIM)
import filters_bank as FB          # noqa: E402
import notch_model as NM           # noqa: E402
import rfparts as rp               # noqa: E402

F = FB.F
T_ZONE = 65.0
OUT_JSON = os.path.join(HERE, "results.json")
CURVES = os.path.join(ROOT, "build", "integrated_filters_curves.npz")   # the figures' curves (build/ is git-ignored)
IMG = os.path.join(ROOT, "docs", "images", "integrated_filters")
SCEN = os.path.join(ROOT, "build", "decision_scenarios.json")

# Edge tempco for LTCC models without temperature files, from the LFCN models that have them (3 dB edge, -55 to +100 C):
# LFCN-1200+ -167, LFCN-1700+ -141, LFCN-1800+ -173, LFCN-400+ -252, LFCN-120+ -84 ppm/C (survey in README.md)
LFCN_TC_PPM = -170.0
# Part-to-part: the 3 dB edges of the two published units of each LFCN model differ by 0.4-1.8 % (mean 1.1 %), i.e.
# sigma about 1 % a part if the units are independent draws; not a published tolerance
LTCC_SIGMA = 0.010
# Ceramic coaxial-resonator filters are tuned parts; no tolerance is published. CBP-1423AF+'s data sheet guarantees
# <= 3 dB over 1333-1513 MHz against a typical 3 dB edge near 1300 MHz, so its edge stays within about 2.6 %. Assumed
# sigma 0.5 %.
NOTCH_TC = {"B8666": (-40.0, -20.0), "N016MD9S": (-10.0, 10.0)}     # ppm/C ranges drawn in the Monte Carlo
PART_SIGMA = {"CBP-1423AF+": 0.005, "CBP-1400BD+": 0.005}
# Parts with no temperature data and not LFCN: Kyocera AVX thin film publishes no coefficient. Thin-film capacitors on
# alumina and spiral inductors move little; -20 ppm/C is assumed (an estimate, not a published value)
TC_PPM_ASSUMED = {"LP2816A1600SNTR": -20.0, "LP0805H1800ASTR": -20.0}    # AVX organic (MLO) parts: LFCN's -170 assumed
# Extra common ground inductance against the vendor's test board, per part: an estimate. A common-lead inductance is the
# worst way for it to act; the part's several ground pads, each with its own via to In1 0.21 mm below, likely do better
# than the test board, so the draw is U(0, LG_MAX), and a separate sensitivity gives 0.05 and 0.10 nH.
LG_MAX = 0.02e-9
PAD_C = (-0.02e-12, 0.05e-12)      # each LTCC port's pad against the test board's
LINE_MM = 1.0
LAND_NOM, LAND_LO, LAND_HI = 0.20e-9, 0.10e-9, 0.31e-9
L_TC = 100e-6                      # LQW inductors, +100 ppm/C (PARTS_STABILITY.md); C0G taken as 0


# =====================================================================================================================
# 1. Touchstone files and the LTCC parts
# =====================================================================================================================
def read_s2p(path):
    unit, fmt, vals = 1.0, "MA", []
    with open(path, encoding="latin-1") as fh:
        for line in fh:
            line = line.split("!")[0].strip()
            if not line:
                continue
            if line.startswith("#"):
                for tok in line[1:].upper().split():
                    if tok in ("HZ", "KHZ", "MHZ", "GHZ"):
                        unit = {"HZ": 1.0, "KHZ": 1e3, "MHZ": 1e6, "GHZ": 1e9}[tok]
                    if tok in ("DB", "MA", "RI"):
                        fmt = tok
                continue
            vals += [float(v) for v in line.replace(",", " ").split()]
    a = np.array(vals[: len(vals) // 9 * 9]).reshape(-1, 9)
    a = a[np.argsort(a[:, 0])]
    f = a[:, 0] * unit
    S = np.zeros((len(f), 2, 2), complex)
    for k, (i, j) in enumerate([(0, 0), (1, 0), (0, 1), (1, 1)]):
        x, y = a[:, 1 + 2 * k], a[:, 2 + 2 * k]
        S[:, i, j] = (10 ** (x / 20) * np.exp(1j * np.deg2rad(y)) if fmt == "DB" else
                      x * np.exp(1j * np.deg2rad(y)) if fmt == "MA" else x + 1j * y)
    return f, S


def _temp_of(fn):
    m = re.search(r"(?i)(minus|plus)\s*(\d+)\s*deg", os.path.basename(fn))
    return None if not m else (-1 if m.group(1).lower() == "minus" else 1) * int(m.group(2))


class Ltcc:
    """A Mini-Circuits LTCC model from its .s2p files."""

    def __init__(self, name):
        self.name = name
        files = [p for p in glob.glob(os.path.join(HERE, name, "**", "*"), recursive=True) if p.lower().endswith(".s2p")]
        temps = {_temp_of(p): p for p in files if _temp_of(p) is not None}
        if 25 in temps:
            self.f, self.S25 = read_s2p(temps[25])
            hot = max(t for t in temps if t > 25)
            fh, Sh = read_s2p(temps[hot])
            self.hot = (hot, self._on(fh, Sh, self.f))
            self.source = "%s at +25 and %+d C" % (os.path.basename(temps[25]), hot)
        else:
            units = sorted(files)
            self.f, self.S25 = read_s2p(units[0])
            self.hot = None
            self.tc = TC_PPM_ASSUMED.get(name, LFCN_TC_PPM)
            self.source = "%s (no temperature data: %d ppm/C assumed)" % (os.path.basename(units[0]), self.tc)
        self.mag = 20 * np.log10(np.maximum(np.abs(self.S25), 1e-12))
        self.ph = np.unwrap(np.angle(self.S25), axis=0)

    @staticmethod
    def _on(f0, S0, f1):
        """S0 (on f0) on grid f1, by dB and unwrapped phase."""
        m = 20 * np.log10(np.maximum(np.abs(S0), 1e-12))
        p = np.unwrap(np.angle(S0), axis=0)
        out = np.zeros((len(f1), 2, 2), complex)
        for i in range(2):
            for j in range(2):
                out[:, i, j] = 10 ** (np.interp(f1, f0, m[:, i, j]) / 20) * np.exp(1j * np.interp(f1, f0, p[:, i, j]))
        return out

    def s(self, f, T=T_ZONE, scale=0.0, lg=0.0):
        """S at f (n, 2, 2): at T, moved up in frequency by the fraction scale, with lg of extra common ground inductance."""
        if self.hot is None:
            scale = (1 + scale) * (1 + self.tc * 1e-6 * (T - 25.0)) - 1
        fq = f / (1 + scale)
        mag = np.zeros((len(f), 2, 2))
        ph = np.zeros((len(f), 2, 2))
        for i in range(2):
            for j in range(2):
                mag[:, i, j] = np.interp(fq, self.f, self.mag[:, i, j])
                ph[:, i, j] = np.interp(fq, self.f, self.ph[:, i, j])
        if self.hot is not None and T != 25.0:
            th, Sh = self.hot
            w = (T - 25.0) / (th - 25.0)
            mh = 20 * np.log10(np.maximum(np.abs(Sh), 1e-12))
            dph = np.angle(Sh / np.where(np.abs(self.S25) > 0, self.S25, 1))      # wrapped phase difference
            for i in range(2):
                for j in range(2):
                    mag[:, i, j] += w * np.interp(fq, self.f, mh[:, i, j] - self.mag[:, i, j])
                    ph[:, i, j] += w * np.interp(fq, self.f, dph[:, i, j])
        S = 10 ** (mag / 20) * np.exp(1j * ph)
        if lg:
            z0 = 50.0
            I = np.eye(2)[None]
            Z = z0 * np.linalg.solve(np.transpose(I - S, (0, 2, 1)), np.transpose(I + S, (0, 2, 1))).transpose(0, 2, 1)
            Z = Z + (1j * 2 * np.pi * f * lg)[:, None, None]
            S = np.linalg.solve(np.transpose(Z + z0 * I, (0, 2, 1)), np.transpose(Z - z0 * I, (0, 2, 1))).transpose(0, 2, 1)
        return S

    def abcd(self, f, T=T_ZONE, scale=0.0, lg=0.0, pads=(0.0, 0.0)):
        S = self.s(f, T, scale, lg)
        m = FB.s_to_abcd(S[:, 0, 0], S[:, 0, 1], S[:, 1, 0], S[:, 1, 1])
        w = 2 * np.pi * f
        return rp.cascade(rp.shunt(1j * w * pads[0]), m, rp.shunt(1j * w * pads[1]))


_LTCC = {}


def ltcc(name):
    if name not in _LTCC:
        _LTCC[name] = Ltcc(name)
    return _LTCC[name]


N016_CENTRE = 1578.5e6       # the middle of the N016MD9S's digitised >= 25 dB band, 1565-1592 MHz


def notch_abcd(name, f, T=T_ZONE, d=None):
    """A notch part. "N016MD9S@1236" is the N016MD9S's response moved bodily to a 1236 MHz centre (the same relative
    shape): a stand-in for a ceramic notch at L2 or L5 (Knowles DLI's catalogue N012ME9S at 1227 MHz, or a custom part),
    whose data are not to hand."""
    d = d or {}
    k = 1.0
    if "@" in name:
        name, fc = name.split("@")
        k = N016_CENTRE / (float(fc) * 1e6)
    s21, s11 = NM.s_params(name, f * k, T, d.get("df", 0.0) * k, d.get("depth", 0.0), d.get("refl", 0.0))
    return FB.s_to_abcd(s11, s21, s21, s11)


# =====================================================================================================================
# 2. LC sections
# =====================================================================================================================
# (steps, starting values, families, bounds).  Starting values: today's refit (build/filter_bank_layout.json).
LC_SECTIONS = {
    # the high band's 5th-order high-pass (its first five steps)
    "hp320": dict(steps=[("S", "C1"), ("P", "L2"), ("S", "C3"), ("P", "L4"), ("S", "C5")],
                  start=dict(C1=43e-12, L2=9.8e-9, C3=10e-12, L4=9.5e-9, C5=43e-12),
                  fam=dict(C1="C0402", L2="LQW15AN", C3="C0402", L4="LQW15AN", C5="C0402"),
                  bounds=dict(C1=(5e-12, 100e-12), L2=(4e-9, 47e-9), C3=(3e-12, 100e-12), L4=(4e-9, 47e-9),
                              C5=(5e-12, 100e-12))),
    # the L band's 7th-order elliptic high-pass (zeros near 300, 430 and 500 MHz)
    "hp650": dict(steps=[("S", "C1"), ("PS", "L2", "C2"), ("S", "C3"), ("PS", "L4", "C4"), ("S", "C5"), ("PS", "L6", "C6"),
                         ("S", "C7")],
                  start=dict(C1=36e-12, L2=11e-9, C2=9e-12, C3=4.3e-12, L4=9e-9, C4=15e-12, C5=4.3e-12, L6=22e-9,
                             C6=19e-12, C7=9e-12),
                  fam=dict(C1="C0402", L2="LQW15AN", C2="C0402", C3="C0402", L4="LQW15AN", C4="C0402", C5="C0402",
                           L6="LQW15AN", C6="C0402", C7="C0402"),
                  bounds={**{c: (1.5e-12, 100e-12) for c in ("C1", "C2", "C3", "C4", "C5", "C6", "C7")},
                          **{l: (3e-9, 47e-9) for l in ("L2", "L4", "L6")}}),
    # the broadband's 5th-order high-pass of LQW18CN shunt inductors
    "hp10": dict(steps=[("S", "C1"), ("P", "L2"), ("S", "C3"), ("P", "L4"), ("S", "C5")],
                 start=dict(C1=470e-12, L2=470e-9, C3=180e-12, L4=470e-9, C5=270e-12),
                 fam=dict(C1="C0402", L2="LQW18CN", C3="C0402", L4="LQW18CN", C5="C0402"),
                 bounds=dict(C1=(47e-12, 1000e-12), L2=(100e-9, 650e-9), C3=(47e-12, 1000e-12), L4=(100e-9, 650e-9),
                             C5=(47e-12, 1000e-12))),
    # the low band: its high-pass and its full 7th-order elliptic low-pass (today's ladder)
    "lb_full": dict(steps=[("S", "C1"), ("P", "L2"), ("S", "C3"), ("P", "L4"), ("S", "C5"), ("S", "L6"), ("PS", "L7", "C7"),
                           ("S", "L8"), ("PS", "L9", "C9"), ("S", "L10"), ("PS", "L11", "C11"), ("S", "L12")],
                    start=dict(C1=180e-12, L2=650e-9, C3=180e-12, L4=650e-9, C5=270e-12, L6=39e-9, L7=47e-9, C7=5.7e-12,
                               L8=51e-9, L9=18e-9, C9=9.7e-12, L10=91e-9, L11=3.9e-9, C11=9.7e-12, L12=72e-9),
                    fam=dict(C1="C0402", L2="LQW18CN", C3="C0402", L4="LQW18CN", C5="C0402", L6="LQW18AN", L7="LQW18AN",
                             C7="C0402", L8="LQW18AN", L9="LQW18AN", C9="C0402", L10="LQW18AN", L11="LQW18AN",
                             C11="C0402", L12="LQW18AN"),
                    bounds=dict(C1=(47e-12, 1000e-12), L2=(100e-9, 650e-9), C3=(47e-12, 1000e-12), L4=(100e-9, 650e-9),
                                C5=(47e-12, 1000e-12), L6=(5e-9, 100e-9), L7=(2.2e-9, 82e-9), C7=(1e-12, 82e-12),
                                L8=(5e-9, 100e-9), L9=(2.2e-9, 82e-9), C9=(1e-12, 82e-12), L10=(5e-9, 100e-9),
                                L11=(2.2e-9, 82e-9), C11=(1e-12, 82e-12), L12=(5e-9, 100e-9))),
    # the low band with a 5th-order elliptic low-pass (two arms): the LTCC takes over above about 600 MHz
    "lb_short": dict(steps=[("S", "C1"), ("P", "L2"), ("S", "C3"), ("P", "L4"), ("S", "C5"), ("S", "L6"), ("PS", "L7", "C7"),
                            ("S", "L8"), ("PS", "L9", "C9"), ("S", "L10")],
                     start=dict(C1=180e-12, L2=650e-9, C3=180e-12, L4=650e-9, C5=270e-12, L6=39e-9, L7=47e-9, C7=5.7e-12,
                                L8=51e-9, L9=18e-9, C9=9.7e-12, L10=40e-9),
                     fam=dict(C1="C0402", L2="LQW18CN", C3="C0402", L4="LQW18CN", C5="C0402", L6="LQW18AN",
                              L7="LQW18AN", C7="C0402", L8="LQW18AN", L9="LQW18AN", C9="C0402", L10="LQW18AN"),
                     bounds=dict(C1=(47e-12, 1000e-12), L2=(100e-9, 650e-9), C3=(47e-12, 1000e-12), L4=(100e-9, 650e-9),
                                 C5=(47e-12, 1000e-12), L6=(5e-9, 100e-9), L7=(2.2e-9, 82e-9), C7=(1e-12, 82e-12),
                                 L8=(5e-9, 100e-9), L9=(2.2e-9, 82e-9), C9=(1e-12, 82e-12), L10=(5e-9, 100e-9))),
    # the alternative plan's sections (section 6 of README.md): the low band's ladder with its low-pass scaled to 350 MHz
    "lpA": dict(steps=[("S", "C1"), ("P", "L2"), ("S", "C3"), ("P", "L4"), ("S", "C5"), ("S", "L6"), ("PS", "L7", "C7"),
                       ("S", "L8"), ("PS", "L9", "C9"), ("S", "L10"), ("PS", "L11", "C11"), ("S", "L12")],
                start=dict(C1=180e-12, L2=650e-9, C3=180e-12, L4=650e-9, C5=270e-12, L6=28e-9, L7=34e-9, C7=4.1e-12,
                           L8=36e-9, L9=13e-9, C9=6.9e-12, L10=65e-9, L11=2.8e-9, C11=6.9e-12, L12=51e-9),
                fam=dict(C1="C0402", L2="LQW18CN", C3="C0402", L4="LQW18CN", C5="C0402", L6="LQW18AN", L7="LQW18AN",
                         C7="C0402", L8="LQW18AN", L9="LQW18AN", C9="C0402", L10="LQW18AN", L11="LQW18AN", C11="C0402",
                         L12="LQW18AN"),
                bounds=dict(C1=(47e-12, 1000e-12), L2=(100e-9, 650e-9), C3=(47e-12, 1000e-12), L4=(100e-9, 650e-9),
                            C5=(47e-12, 1000e-12), L6=(4e-9, 100e-9), L7=(2.2e-9, 82e-9), C7=(1e-12, 82e-12),
                            L8=(4e-9, 100e-9), L9=(2.2e-9, 82e-9), C9=(1e-12, 82e-12), L10=(4e-9, 100e-9),
                            L11=(2.2e-9, 82e-9), C11=(1e-12, 82e-12), L12=(4e-9, 100e-9))),
    # the L band's 7th-order elliptic high-pass scaled to a 200 MHz edge (zeros near 90-155 MHz) and to a 900 MHz edge
    "hp200": dict(steps=[("S", "C1"), ("PS", "L2", "C2"), ("S", "C3"), ("PS", "L4", "C4"), ("S", "C5"), ("PS", "L6", "C6"),
                         ("S", "C7")],
                  start=dict(C1=117e-12, L2=36e-9, C2=29e-12, C3=14e-12, L4=29e-9, C4=49e-12, C5=14e-12, L6=72e-9,
                             C6=62e-12, C7=29e-12),
                  fam=dict(C1="C0402", L2="LQW18AN", C2="C0402", C3="C0402", L4="LQW18AN", C4="C0402", C5="C0402",
                           L6="LQW18AN", C6="C0402", C7="C0402"),
                  bounds={**{c: (3e-12, 330e-12) for c in ("C1", "C2", "C3", "C4", "C5", "C6", "C7")},
                          **{l: (8e-9, 100e-9) for l in ("L2", "L4", "L6")}}),
    "hp900": dict(steps=[("S", "C1"), ("PS", "L2", "C2"), ("S", "C3"), ("PS", "L4", "C4"), ("S", "C5"), ("PS", "L6", "C6"),
                         ("S", "C7")],
                  start=dict(C1=26e-12, L2=7.9e-9, C2=6.5e-12, C3=3.1e-12, L4=6.5e-9, C4=10.8e-12, C5=3.1e-12, L6=15.9e-9,
                             C6=13.7e-12, C7=6.5e-12),
                  fam=dict(C1="C0402", L2="LQW15AN", C2="C0402", C3="C0402", L4="LQW15AN", C4="C0402", C5="C0402",
                           L6="LQW15AN", C6="C0402", C7="C0402"),
                  bounds={**{c: (1.0e-12, 100e-12) for c in ("C1", "C2", "C3", "C4", "C5", "C6", "C7")},
                          **{l: (2.2e-9, 47e-9) for l in ("L2", "L4", "L6")}}),
    # a 5th-order elliptic low-pass, minimum-capacitor form, for a 1100 MHz pass edge with zeros near 1.35-1.5 GHz
    "lp1300": dict(steps=[("S", "L1"), ("PS", "L2", "C2"), ("S", "L3"), ("PS", "L4", "C4"), ("S", "L5")],
                   start=dict(L1=7e-9, L2=5.6e-9, C2=2.5e-12, L3=11e-9, L4=4.5e-9, C4=2.5e-12, L5=7e-9),
                   fam=dict(L1="LQW15AN", L2="LQW15AN", C2="C0402", L3="LQW15AN", L4="LQW15AN", C4="C0402", L5="LQW15AN"),
                   bounds=dict(L1=(1.5e-9, 30e-9), L2=(1.5e-9, 30e-9), C2=(0.5e-12, 20e-12), L3=(1.5e-9, 30e-9),
                               L4=(1.5e-9, 30e-9), C4=(0.5e-12, 20e-12), L5=(1.5e-9, 30e-9))),
    # rev A's broadband low-pass (sim/filters_bank.py BROAD, L6-L18): a 9th-order elliptic low-pass whose four shunt
    # nodes each carry a tapped GNSS arm (PCT). Its series inductors and nodes are the inverters between the arms.
    # For row D without notch parts (docs/REVB.md, CLAUDE_CODE_CHAT.md Prompt 21); fitted with SECTION_FIT["lpg4"]
    "lpg4": dict(steps=[("S", "L6"), ("PS", "L7", "C7"), ("PCT", "C8a", "L8", "C8b"), ("S", "L9"), ("PS", "L10", "C10"),
                        ("PCT", "C11a", "L11", "C11b"), ("S", "L12"), ("PS", "L13", "C13"), ("PCT", "C14a", "L14", "C14b"),
                        ("S", "L15"), ("PS", "L16", "C16"), ("PCT", "C17a", "L17", "C17b"), ("S", "L18")],
                 start=dict(L6=3.2e-9, L7=2.5e-9, C7=0.6e-12, C8a=0.7e-12, L8=5.3e-9, C8b=0.9e-12, L9=3.8e-9, L10=1.8e-9, C10=0.4e-12, C11a=0.4e-12, L11=6.2e-9, C11b=1e-12, L12=3.6e-9, L13=1.4e-9, C13=0.9e-12, C14a=0.8e-12, L14=3.8e-9, C14b=1.5e-12, L15=5.8e-9, L16=1.7e-9, C16=0.6e-12, C17a=0.5e-12, L17=6.8e-9, C17b=0.75e-12, L18=1.3e-9),
                 fam={**{n: "LQW15AN" for n in ("L6", "L7", "L8", "L9", "L10", "L11", "L12", "L13", "L14", "L15", "L16",
                                                "L17", "L18")},
                      **{n: "C0402" for n in ("C7", "C8a", "C8b", "C10", "C11a", "C11b", "C13", "C14a", "C14b", "C16",
                                              "C17a", "C17b")}},
                 bounds={**{n: (1.0e-9, 12e-9) for n in ("L6", "L9", "L12", "L15", "L18")},
                         **{n: (1.0e-9, 8.2e-9) for n in ("L7", "L10", "L13", "L16")},
                         **{n: (2.2e-9, 10e-9) for n in ("L8", "L11", "L14", "L17")},   # 6.8 until the ensemble
                         #   fit pressed L17 against it: a larger tank inductor feels the land less
                         **{n: (0.3e-12, 5e-12) for n in ("C7", "C10", "C13", "C16")},
                         **{n: (0.3e-12, 3e-12) for n in ("C8a", "C11a", "C14a", "C17a")},
                         **{n: (0.5e-12, 6e-12) for n in ("C8b", "C11b", "C14b", "C17b")}}),
    # one tapped shunt resonator (PCT) to deepen the GNSS band's top edge, standing alone at a node
    "pct1600": dict(steps=[("PCT", "Ca", "La", "Cb")], start=dict(Ca=1.2e-12, La=2.2e-9, Cb=3.0e-12),
                    fam=dict(Ca="C0402", La="LQW15AN", Cb="C0402"),
                    bounds=dict(Ca=(0.5e-12, 3e-12), La=(2.2e-9, 2.2001e-9), Cb=(0.5e-12, 6e-12))),
}


class LC:
    def __init__(self, key, vals=None):
        d = LC_SECTIONS[key]
        self.key = key
        self.steps = d["steps"]
        self.fam = d["fam"]
        self.bounds = d["bounds"]
        self.vals = dict(vals or d["start"])
        self.parts = None          # after snapping: the stocked parts

    def models(self):
        return {n: FB.part_model(n, self.fam[n], (self.parts or {}).get(n, {}).get("dcr")) for n in self.vals}

    def abcd(self, f, T=T_ZONE, d=None, vals=None):
        """d: Monte Carlo draws (scales, pads, via, lands)."""
        d = d or {}
        v = dict(vals or self.vals)
        land = d.get("land", LAND_NOM)
        for n in v:
            if n[0] == "L":
                v[n] = (v[n] * d.get("scales", {}).get(n, 1.0) + land) * (1 + L_TC * (T - 25.0))
            else:
                v[n] = v[n] * d.get("scales", {}).get(n, 1.0)
        return FB.ladder_abcd(f, self.steps, v, self.models(), c_node=FB.C_NODE * d.get("pad", 1.0),
                              l_via=FB.L_VIA * d.get("via", 1.0))

    def length_mm(self):
        sizes = {n: ("0603" if self.fam[n] in ("LQW18AN", "LQW18CN") else "0402") for n in self.vals}
        return FB.ladder_length(self.steps, sizes)

    def draw(self, rng):
        tol = {n: (self.parts[n]["tol_rel"] if self.parts else 0.02) for n in self.vals}
        return dict(scales={n: 1 + rng.uniform(-1, 1) * tol[n] for n in self.vals}, pad=rng.uniform(0.7, 1.3),
                    via=rng.uniform(0.7, 1.5), land=rng.uniform(LAND_LO, LAND_HI))


# =====================================================================================================================
# 3. Chains, bands and masks
# =====================================================================================================================
# Masks (Jason's brief, filters_bank.py's report masks): (lo, hi, kind, dB). pass: |S21| >= dB; stop: rejection >= dB.
MASKS = {
    "hband": [(320e6, 1450e6, "pass", -1.0), (1450e6, 1500e6, "pass", -3.0), (1563.42e6, 1587.42e6, "stop", 15.0),
              (2.5e9, 3.7e9, "stop", 50.0), (4.3e9, 5.7e9, "stop", 50.0), (6.5e9, 8.0e9, "stop", 30.0),
              (50e6, 200e6, "stop", 20.0)],
    "lowband": [(10e6, 250e6, "pass", None), (290e6, 3.0e9, "stop", 40.0), (0.5e6, 1.7e6, "stop", 30.0),
                (600e6, 3.0e9, "stop", None)],          # the last: not asked; where 0603 pads resonate on the board
    "lband": [(650e6, 1450e6, "pass", None), (1750e6, 1950e6, "pass", None), (1559e6, 1610e6, "stop", 25.0),
              (2.5e9, 3.7e9, "stop", 40.0), (0.5e6, 500e6, "stop", 30.0)],
    "broad": [(10e6, 1450e6, "pass", None), (1750e6, 1875e6, "pass", None), (1559e6, 1610e6, "stop", 25.0),
              (2.5e9, 3.7e9, "stop", 30.0), (0.5e6, 1.7e6, "stop", 40.0)],
}
PASS_BANDS = {"hband": [(320e6, 1450e6), (1450e6, 1500e6)], "lowband": [(10e6, 250e6)],
              "lband": [(650e6, 1450e6), (1750e6, 1950e6)], "broad": [(10e6, 1450e6), (1750e6, 1875e6)]}
HI = (1400e6, 1427e6)
POINTS_MHZ = {"hband": [320, 1000, 1400, 1420.4, 1450, 1500, 1575.42],
              "lowband": [1.7, 10, 100, 250, 290, 500, 1000],
              "lband": [500, 650, 1000, 1400, 1420.4, 1450, 1559, 1575.42, 1610, 1700, 1750, 1950],
              "broad": [1.7, 10, 1000, 1400, 1420.4, 1450, 1559, 1575.42, 1610, 1700, 1750, 1875]}

# A chain: list of (kind, name). kind: "lc" (an LC_SECTIONS key), "ltcc" (a model), "notch" (a notch_model part).
CHAINS = {
    "hband": [
        dict(id="H1", parts=[("lc", "hp320"), ("ltcc", "LFCG-1525+"), ("notch", "N016MD9S")],
             note="LC high-pass, LFCG-1525+ low-pass, N016MD9S ceramic notch"),
        dict(id="H2", parts=[("lc", "hp320"), ("ltcc", "LFCG-1400+"), ("ltcc", "LFCN-1575+"), ("notch", "N016MD9S")],
             note="LFCG-1400+ and LFCN-1575+ (also cuts 1.65-2.5 GHz), N016MD9S"),
        dict(id="H3", parts=[("lc", "hp320"), ("ltcc", "LP2816A1600SNTR"), ("notch", "N016MD9S")],
             note="Kyocera AVX thin-film LP2816A1600SNTR, N016MD9S"),
    ],
    "lowband": [
        dict(id="Lo1", parts=[("lc", "lb_full"), ("ltcc", "LFCG-360+")],
             note="today's LC ladder, refit, then LFCG-360+ for 0.6-3 GHz"),
        dict(id="Lo2", parts=[("lc", "lb_full"), ("ltcc", "LFCN-320+")],
             note="today's LC ladder, refit, then LFCN-320+ (459 at JLCPCB)"),
        dict(id="Lo3", parts=[("lc", "lb_full")],
             note="reference: today's LC ladder alone in this chain model (lumped, no layout)"),
    ],
    "lband": [
        dict(id="L1", parts=[("lc", "hp650"), ("notch", "B8666"), ("notch", "N016MD9S"), ("ltcc", "LFCG-1800+")],
             note="LC elliptic high-pass, B8666 SAW extractor, N016MD9S, LFCG-1800+"),
        dict(id="L2", parts=[("lc", "hp650"), ("notch", "N016MD9S"), ("notch", "N016MD9S"), ("ltcc", "LFCG-1800+")],
             note="as L1 with a second N016MD9S instead of the B8666"),
        dict(id="L3", parts=[("lc", "hp650"), ("notch", "N016MD9S"), ("notch", "N016MD9S"), ("ltcc", "LP0DA1880A7")],
             note="as L2 with Kyocera AVX LP0DA1880A7 (40 dB guaranteed from 2.42 GHz)"),
    ],
    "broad": [
        dict(id="W1", parts=[("lc", "hp10"), ("notch", "N016MD9S"), ("notch", "N016MD9S"), ("ltcc", "LFCG-1800+")],
             note="LC high-pass, two N016MD9S, LFCG-1800+"),
        dict(id="W2", parts=[("lc", "hp10"), ("notch", "N016MD9S"), ("notch", "N016MD9S"), ("ltcc", "LP0805H1800ASTR")],
             note="as W1 with Kyocera AVX thin-film LP0805H1800ASTR"),
        dict(id="W3", parts=[("lc", "hp10"), ("notch", "N016MD9S"), ("ltcc", "LFCG-1800+")],
             note="one N016MD9S alone (to show what one notch part gives)"),
    ],
}
# The fit's targets for the LC sections (on the chain alone), with margin over the masks
FIT = {
    "hband": dict(pass_excess=[(320e6, 1500e6, 0.35)], stop=[(50e6, 200e6, 24.0)], rl=[(320e6, 1500e6, 14.0)]),
    "lowband": dict(pass_abs=[(10e6, 240e6, -0.9), (240e6, 250e6, -1.8)], stop=[(290e6, 3.0e9, 45.0), (0.5e6, 1.7e6, 35.0)],
                    rl=[(10e6, 250e6, 12.0)]),
    "lband": dict(pass_excess=[(650e6, 1950e6, 0.4)], stop=[(0.5e6, 500e6, 35.0)], rl=[(650e6, 1950e6, 12.0)]),
    "broad": dict(pass_excess=[(10e6, 1875e6, 0.3)], stop=[(0.5e6, 1.7e6, 45.0)], rl=[(10e6, 1875e6, 14.0)]),
}
PCT_FIT = {"lband": (1600e6, 1622e6, 34.0), "broad": (1590e6, 1618e6, 34.0)}
# A section's own fit targets, where the band's FIT would not ask for what the section is for (the GNSS stop).
# lpg4: the stop with margin for the lands (0.10-0.31 nH), the band flat to 1400 MHz, the stop's shoulders let go
# Fitted at the nominal board alone (the first run, 2026-11-24), lpg4 gave 37 dB nominal but 10 dB on the worst of 300
# boards (median 28): the lands, pads and the 0.3-1 pF capacitors' +-0.05 pF slide its 2.4-2.9 nH tanks' zeros off the
# band. "ensemble": fit on that many drawn boards at once (draw_chain, seeds 100...), every board held to the targets.
# The ensemble alone (2026-11-24) moved the worst of 300 boards only from 10 to 11 dB (2.5 % below 17.5 dB, median 32):
# a board's common land error slides all four zeros together by about +-28 MHz. So the stop asked of each board is
# widened from 1559-1610 to 1545-1625 MHz (Jason, Prompt 21: "widen the band a little"), and 1750-1800 MHz is let go
# a little more; started from the ensemble fit's values.
SECTION_FIT = {"lpg4": dict(pass_excess=[(200e6, 1400e6, 0.5), (1400e6, 1430e6, 2.0), (1430e6, 1450e6, 8.0),
                                         (1750e6, 1800e6, 8.0), (1800e6, 1875e6, 2.0)],
                            stop=[(1545e6, 1625e6, 30.0)], rl=[(200e6, 1400e6, 12.0), (1800e6, 1875e6, 10.0)],
                            ensemble=16)}

# ---- The alternative four-throw plan (Jason's question via the coordinator, 2026-11-23): A 10-350, B 200-1100,
# C 900-1875 with the GNSS stop, D1 a dedicated HI band 1300-1480 or D2 200-1875 with the GNSS stop. Masks as asked;
# where the ask gave none, the broadband's (D2: 30 dB at 2.5-3.7 GHz and below 150 MHz) or the L band's (C, D1: 40 dB at
# 2.5-3.7 GHz). "stop ..., None" rows are reported, not asked.
MASKS.update({
    "A": [(10e6, 350e6, "pass", None), (420e6, 3.7e9, "stop", 40.0), (0.5e6, 1.7e6, "stop", 30.0)],
    "B": [(200e6, 1100e6, "pass", None), (0.5e6, 150e6, "stop", 40.0), (1300e6, 3.7e9, "stop", 40.0),
          (2.5e9, 3.7e9, "stop", 50.0), (1559e6, 1610e6, "stop", None)],
    "C": [(900e6, 1450e6, "pass", None), (1750e6, 1875e6, "pass", None), (1559e6, 1610e6, "stop", 25.0),
          (2.5e9, 3.7e9, "stop", 40.0), (0.5e6, 700e6, "stop", 40.0)],
    "D1x": [(1320e6, 1480e6, "pass", None), (1400e6, 1430e6, "pass", None), (1563.42e6, 1587.42e6, "stop", 25.0),
           (1559e6, 1610e6, "stop", None), (2.5e9, 3.7e9, "stop", 40.0), (0.5e6, 1100e6, "stop", None),
           (1750e6, 2500e6, "stop", None)],
    "D": [(200e6, 1450e6, "pass", None), (1750e6, 1875e6, "pass", None), (1559e6, 1610e6, "stop", 25.0),
           (2.5e9, 3.7e9, "stop", 30.0), (0.5e6, 150e6, "stop", 30.0)],
})
PASS_BANDS.update({"A": [(10e6, 350e6)], "B": [(200e6, 1100e6)], "C": [(900e6, 1450e6), (1750e6, 1875e6)],
                   "D": [(200e6, 1450e6), (1750e6, 1875e6)]})
POINTS_MHZ.update({"A": [1.7, 10, 100, 250, 350, 420, 500, 1000],
                   "B": [150, 200, 600, 1100, 1300, 1420.4, 1575.42],
                   "C": [700, 900, 1000, 1400, 1420.4, 1450, 1559, 1610, 1750, 1875],
                   "D": [150, 200, 1000, 1400, 1420.4, 1450, 1559, 1610, 1750, 1875]})
FIT.update({
    "A": dict(pass_abs=[(10e6, 340e6, -0.9), (340e6, 350e6, -1.8)],
              stop=[(420e6, 3.0e9, 45.0), (385e6, 420e6, 15.0), (0.5e6, 1.7e6, 35.0)],
              rl=[(10e6, 350e6, 12.0)]),
    "B": dict(pass_excess=[(200e6, 1100e6, 0.5)],
              stop=[(0.5e6, 150e6, 45.0), (150e6, 180e6, 15.0), (1210e6, 1320e6, 20.0), (1320e6, 1700e6, 45.0)],
              rl=[(200e6, 1100e6, 12.0)]),
    "C": dict(pass_excess=[(900e6, 1875e6, 0.4)], stop=[(0.5e6, 720e6, 45.0), (720e6, 810e6, 15.0)],
              rl=[(900e6, 1875e6, 12.0)]),
    "D": dict(pass_excess=[(200e6, 1875e6, 0.3)], stop=[(0.5e6, 160e6, 40.0), (160e6, 180e6, 15.0)], rl=[(200e6, 1875e6, 14.0)]),
})
ALT_CHAINS = {
    "A": [
        dict(id="A-1", parts=[("lc", "lpA"), ("ltcc", "LFCG-360+")],
             note="LC high-pass + elliptic low-pass (the low band's, moved to 350 MHz), LFCG-360+"),
        dict(id="A-2", parts=[("lc", "lpA"), ("ltcc", "LFCN-490+")],
             note="as A-1 with LFCN-490+ (3 dB at 632 MHz; 171 at JLCPCB)"),
    ],
    "B": [
        dict(id="B-1", parts=[("lc", "hp200"), ("lc", "lp1300"), ("ltcc", "LFCG-1200+")],
             note="LC elliptic high-pass and low-pass (zeros near 1.35-1.5 GHz), LFCG-1200+"),
        dict(id="B-2", parts=[("lc", "hp200"), ("ltcc", "LFCN-1000+"), ("ltcc", "LFHK-1000+")],
             note="LC high-pass, LFCN-1000+ and LFHK-1000+ (no LC above 1 GHz)"),
    ],
    "C": [
        dict(id="C-1", parts=[("ltcc", "HFCG-880+"), ("notch", "B8666"), ("notch", "N016MD9S"), ("ltcc", "LFCG-1800+")],
             note="HFCG-880+, B8666, N016MD9S, LFCG-1800+ (no LC at all)"),
        dict(id="C-2", parts=[("lc", "hp900"), ("notch", "B8666"), ("notch", "N016MD9S"), ("ltcc", "LFCG-1800+")],
             note="LC elliptic high-pass, B8666, N016MD9S, LFCG-1800+"),
        dict(id="C-3", parts=[("lc", "hp900"), ("notch", "N016MD9S"), ("notch", "N016MD9S"), ("ltcc", "LFCG-1800+")],
             note="LC elliptic high-pass, two N016MD9S, LFCG-1800+ (no SAW)"),
        dict(id="C-4", parts=[("lc", "hp900"), ("notch", "B8666"), ("notch", "N016MD9S"), ("notch", "B8666"),
                              ("ltcc", "LFCG-1800+")],
             note="LC elliptic high-pass, B8666, N016MD9S, a second B8666, LFCG-1800+"),
        dict(id="C-6", parts=[("lc", "hp900"), ("notch", "B8666"), ("notch", "B8666"), ("notch", "B8666"),
                              ("ltcc", "LFCG-1800+")],
             note="LC elliptic high-pass, three B8666, LFCG-1800+ (no N016MD9S; rev B's row C from 2026-11-24)"),
    ],
    "D": [
        dict(id="D-1", parts=[("lc", "hp200"), ("notch", "N016MD9S"), ("notch", "N016MD9S"), ("ltcc", "LFCG-1800+")],
             note="LC elliptic high-pass, two N016MD9S, LFCG-1800+"),
        dict(id="D-2", parts=[("lc", "hp200"), ("notch", "N016MD9S"), ("notch", "N016MD9S"), ("ltcc", "LP0DA1880A7")],
             note="as D-1 with Kyocera AVX LP0DA1880A7 (steeper above 1.9 GHz)"),
        dict(id="D-5", parts=[("lc", "hp200"), ("lc", "lpg4"), ("ltcc", "LFCG-1800+")],
             note="LC elliptic high-pass, rev A's elliptic low-pass with four LC GNSS arms, LFCG-1800+ (no notch parts)"),
    ],
}
# The rows the alternative throws would use for the span (the switch and stub path is the same)
ROW = {"A": "lowband", "B": "hband", "C": "lband", "D": "broad", "L25": "lband"}
# "If L2 and L5 must be notched too" (the drone's ZED-F9P receivers; docs/gnss_timing): C-4 and D-1 with two more
# ceramic notches, at L5/E5a (1164-1191 MHz) and L2/G2 (1215-1254 MHz). Their LC sections keep C-4's and D-1's values.
MASKS["L25"] = [(1270e6, 1450e6, "pass", None), (1750e6, 1875e6, "pass", None), (1164e6, 1191e6, "stop", 25.0),
                (1215e6, 1254e6, "stop", 25.0), (1559e6, 1610e6, "stop", 25.0), (2.5e9, 3.7e9, "stop", 30.0)]
PASS_BANDS["L25"] = [(1270e6, 1450e6), (1750e6, 1875e6)]
POINTS_MHZ["L25"] = [1100, 1150, 1176, 1236, 1270, 1300, 1400, 1420.4, 1430, 1450, 1575.42, 1610, 1750]
ALT_CHAINS["L25"] = [
    dict(id="C-4+L2L5", parts=[("lc", "hp900"), ("notch", "N016MD9S@1177.5"), ("notch", "N016MD9S@1234.5"),
                               ("notch", "B8666"), ("notch", "N016MD9S"), ("notch", "B8666"), ("ltcc", "LFCG-1800+")],
         note="C-4 plus ceramic notches at L5 (1177.5) and L2/G2 (1234.5 MHz), N016MD9S-shaped", lc_from=("C", "C-4")),
    dict(id="D-1+L2L5", parts=[("lc", "hp200"), ("notch", "N016MD9S@1177.5"), ("notch", "N016MD9S@1234.5"),
                               ("notch", "N016MD9S"), ("notch", "N016MD9S"), ("ltcc", "LFCG-1800+")],
         note="D-1 plus the same two notches", lc_from=("D", "D-1")),
]
# Each band's outer edges, for the rejection 10, 20 and 50 % beyond them (noise-shaped patterns put their quantization
# noise just outside the edges): a lower edge at f (1 - x), an upper edge at f (1 + x)
EDGES = {"hband": (320e6, 1500e6), "lowband": (10e6, 250e6), "lband": (650e6, 1950e6), "broad": (10e6, 1875e6),
         "A": (10e6, 350e6), "B": (200e6, 1100e6), "C": (900e6, 1875e6), "D": (200e6, 1875e6)}
SKIRT_X = (0.10, 0.20, 0.50)


def chain_abcd(f, band, ch, lcs, T=T_ZONE, d=None, only=None):
    """ABCD of a chain. lcs: {key: LC}. d: Monte Carlo draws by position. only: positions to include (None: all)."""
    d = d or {}
    mats = []
    for i, (kind, name) in enumerate(ch["parts"]):
        if only is not None and i not in only:
            continue
        di = d.get(i, {})
        if mats:
            mats.append(FB.cpwg(f, LINE_MM, d.get("board", 1.0)))
        if kind == "lc":
            mats.append(lcs[name].abcd(f, T, di))
        elif kind == "ltcc":
            mats.append(ltcc(name).abcd(f, T, di.get("scale", 0.0), di.get("lg", 0.0), di.get("pads", (0.0, 0.0))))
        else:
            mats.append(notch_abcd(name, f, T, di))
    if not mats:
        one, zero = np.ones(len(f), complex), np.zeros(len(f), complex)
        return np.array([[one, zero], [zero, one]])
    return rp.cascade(*mats)


def chain_len_mm(ch, lcs):
    n = 0.0
    for kind, name in ch["parts"]:
        n += lcs[name].length_mm() if kind == "lc" else {"N016MD9S": 7.5, "B8666": 2.5}.get(name, 3.6)
    return n + LINE_MM * (len(ch["parts"]) - 1)


def db(x):
    return 20 * np.log10(np.maximum(np.abs(x), 1e-15))


def sel(f, lo, hi):
    return (f >= lo) & (f <= hi)


# =====================================================================================================================
# 4. Fitting the LC sections with the integrated parts in place, then snapping to stock
# =====================================================================================================================
def _fit_residuals(logv, names, band, ch, lcs, key, f, fixed_db, draws=None):
    lc = lcs[key]
    lc.vals = dict(zip(names, np.exp(logv)))
    if draws:                            # an ensemble of boards: each its own residuals against its own rest-of-chain
        return np.concatenate([_residuals_one(band, ch, lcs, key, f, fx, d) for fx, d in
                               zip(fixed_db, draws)]) / math.sqrt(len(draws))
    return _residuals_one(band, ch, lcs, key, f, fixed_db, None)


def _residuals_one(band, ch, lcs, key, f, fixed_db, d):
    s11, s21, _, s22 = rp.s_params(chain_abcd(f, band, ch, lcs, d=d))
    g = db(s21)
    r = []
    spec = SECTION_FIT.get(key, FIT[band]) if key != "pct1600" else None
    if key == "pct1600":
        lo, hi, rej = PCT_FIT[band]
        m = sel(f, lo, hi)
        r.append(np.maximum(0, g[m] + rej) * 1.0)
        for (plo, phi) in [(1400e6, 1450e6), (1750e6, 1950e6)]:
            m = sel(f, plo, phi)
            r.append(np.maximum(0, (fixed_db[m] - g[m]) - 0.3) * 3.0)
        return np.concatenate(r)
    for lo, hi, ex in spec.get("pass_excess", []):
        m = sel(f, lo, hi)
        r.append(np.maximum(0, (fixed_db[m] - g[m]) - ex) * 3.0)
    for lo, hi, t in spec.get("pass_abs", []):
        m = sel(f, lo, hi)
        r.append(np.maximum(0, t - g[m]) * 3.0)
    for lo, hi, t in spec.get("stop", []):
        m = sel(f, lo, hi)
        r.append(np.maximum(0, g[m] + t) * 1.0)
    for lo, hi, t in spec.get("rl", []):
        m = sel(f, lo, hi)
        r.append(np.maximum(0, db(s11[m]) + t) * 0.3)
        r.append(np.maximum(0, db(s22[m]) + t) * 0.3)
    return np.concatenate(r)


def fit_lc(band, ch, lcs, key, f):
    lc = lcs[key]
    names = list(lc.vals)
    pos = [i for i, p in enumerate(ch["parts"]) if p != ("lc", key)]
    _, s21f, _, _ = rp.s_params(chain_abcd(f, band, ch, lcs, only=pos))
    fixed_db = db(s21f)
    draws = None
    n_ens = (SECTION_FIT.get(key) or {}).get("ensemble")
    if n_ens:
        draws = [draw_chain(np.random.default_rng(100 + b), ch, lcs) for b in range(n_ens)]
        fixed_db = [db(rp.s_params(chain_abcd(f, band, ch, lcs, d=d, only=pos))[1]) for d in draws]
    lo = np.log([lc.bounds[n][0] for n in names])
    hi = np.log([lc.bounds[n][1] for n in names])
    best = None
    rng = np.random.default_rng(7)
    x0 = np.clip(np.log([lc.vals[n] for n in names]), lo + 1e-6, hi - 1e-6)
    for k in range(4):
        start = x0 if k == 0 else np.clip(x0 + rng.normal(0, 0.15, len(x0)), lo + 1e-6, hi - 1e-6)
        sol = least_squares(_fit_residuals, start, bounds=(lo, hi), args=(names, band, ch, lcs, key, f, fixed_db, draws),
                            max_nfev=400, x_scale=0.3)
        if best is None or sol.cost < best.cost:
            best = sol
    lc.vals = dict(zip(names, np.exp(best.x)))
    cost_cont = float(best.cost)
    # snap to JLCPCB stock (filters_bank's rules, any tolerance), then a coordinate search over the neighbours
    parts = {n: FB.snap_one(n, lc.fam[n], lc.vals[n], band="any") for n in names}
    lc.parts = parts
    lc.vals = {n: parts[n]["value"] for n in names}

    def cost():
        return float(np.sum(_fit_residuals(np.log([lc.vals[n] for n in names]), names, band, ch, lcs, key, f,
                                           fixed_db, draws) ** 2) / 2)
    c = cost()
    for _ in range(2):
        for n in names:
            vals = FB.stocked_values(n, lc.fam[n], band="any")
            i = int(np.argmin([abs(math.log(v / lc.vals[n])) for v in vals]))
            for j in range(max(0, i - 2), min(len(vals), i + 3)):
                old = lc.vals[n]
                lc.vals[n] = vals[j]
                cj = cost()
                if cj < c - 1e-9:
                    c = cj
                    parts[n] = FB.snap_one(n, lc.fam[n], vals[j], band="any")
                else:
                    lc.vals[n] = old
    lc.vals = {n: parts[n]["value"] for n in names}
    return dict(cost_continuous=cost_cont, cost_snapped=c)


# =====================================================================================================================
# 5. Evaluation
# =====================================================================================================================
def base_span(f, band, lad_len, sw1=None, sw2=None, board=1.0, sec=None):
    one = np.ones(len(f), complex)
    zero = np.zeros(len(f), complex)
    ident = np.array([[one, zero], [zero, one]])
    return FB.path_abcd(f, ROW.get(band, band), ident, D_MM, lad_len, sw1, sw2, board, sec=sec)


D_MM = 21.5        # filters_bank's switch spacing: the rows' lines as fitted (build/filter_bank_layout.json geometry)


def span_abcd(f, band, lad, lad_len, sw1=None, sw2=None, board=1.0, sec=None):
    return FB.path_abcd(f, ROW.get(band, band), lad, D_MM, lad_len, sw1, sw2, board, sec=sec)


def lad_len_for(band, ch, lcs):
    v = FB.vertical_mm(ROW.get(band, band), D_MM) - 2 * FB.BEND_MM
    return min(chain_len_mm(ch, lcs), v)


def metrics(f, band, g, s11=None, s22=None, base=None):
    """Mask margins and figures of |S21| g (dB). base: the row-all-line path for span pass masks."""
    out = {"masks": [], "points": {}}
    for lo, hi, kind, t in MASKS[band]:
        m = sel(f, lo, hi)
        if kind == "pass":
            val = float(np.min(g[m] - (base[m] if base is not None else 0.0)))
            out["masks"].append(dict(band_mhz=[lo / 1e6, hi / 1e6], kind="pass", asked=t, value=round(val, 2),
                                     margin=(round(val - t, 2) if t is not None else None),
                                     abs_min=round(float(np.min(g[m])), 2)))
        else:
            val = float(-np.max(g[m]))
            out["masks"].append(dict(band_mhz=[lo / 1e6, hi / 1e6], kind="stop", asked=t, value=round(val, 2),
                                     margin=(round(val - t, 2) if t is not None else None)))
    lin = 10 ** (g / 10)
    m = np.zeros(len(f), bool)
    for lo, hi in PASS_BANDS[band]:
        m |= sel(f, lo, hi)
    out["mean_loss_db"] = round(float(-10 * np.log10(np.mean(lin[m]))), 2)
    out["flatness_db"] = [round(float(np.ptp(g[sel(f, lo, hi)])), 2) for lo, hi in PASS_BANDS[band]]
    if any(lo <= HI[0] and hi >= HI[1] for lo, hi in PASS_BANDS[band]):
        h = sel(f, *HI)
        out["hi_1400_1427"] = dict(min=round(float(np.min(g[h])), 2), ptp=round(float(np.ptp(g[h])), 3))
    for p in POINTS_MHZ[band]:
        out["points"][str(p)] = round(float(np.interp(p * 1e6, f, g)), 2)
    if band in EDGES:
        lo, hi = EDGES[band]
        out["skirts"] = {}
        for x in SKIRT_X:
            for name, fq in (("lo-%d%%" % (100 * x), lo * (1 - x)), ("hi+%d%%" % (100 * x), hi * (1 + x))):
                out["skirts"][name] = dict(f_mhz=round(fq / 1e6, 1), rej_db=round(-float(np.interp(fq, f, g)), 1))
    if s11 is not None:
        out["rl_in_db"] = [round(float(-np.max(db(s11[sel(f, lo, hi)]))), 1) for lo, hi in PASS_BANDS[band]]
        out["rl_out_db"] = [round(float(-np.max(db(s22[sel(f, lo, hi)]))), 1) for lo, hi in PASS_BANDS[band]]
    return out


def draw_chain(rng, ch, lcs):
    d = {}
    for i, (kind, name) in enumerate(ch["parts"]):
        if kind == "lc":
            d[i] = lcs[name].draw(rng)
        elif kind == "ltcc":
            sg = PART_SIGMA.get(name, LTCC_SIGMA)
            d[i] = dict(scale=float(np.clip(rng.normal(0, sg), -2.5 * sg, 2.5 * sg)),
                        lg=rng.uniform(0, LG_MAX), pads=(rng.uniform(*PAD_C), rng.uniform(*PAD_C)))
        else:
            # frequency and depth vary part to part; the reflections' phase is one unknown of the design, the same on
            # every board, so it is held at notch_model's nominal here and swept separately (evaluate: refl_phase)
            name = name.split("@")[0]
            d[i] = NM.draw(rng, [name])[name]
            d[i]["refl"] = 0.0
            # the tempco, unpublished for both: B8666 LiTaO3 -20..-40 ppm/C (notch_model takes -30), N016MD9S
            # "temperature stable" ceramic taken as -10..+10 (notch_model 0); at 65 C that moves the notch
            lo_tc, hi_tc = NOTCH_TC[name]
            d[i]["df"] += (rng.uniform(lo_tc, hi_tc) - NM.PARTS[name]["tcf_ppm"]) * 1e-6 * (T_ZONE - 25.0) * 1590.0
    return d


def evaluate(band, ch, lcs, n_mc, seed=11):
    f = F
    lad_len = lad_len_for(band, ch, lcs)
    m = chain_abcd(f, band, ch, lcs)
    s11, s21, _, s22 = rp.s_params(m)
    alone = metrics(f, band, db(s21), s11, s22)
    sp = rp.s_params(span_abcd(f, band, m, lad_len))
    base = db(rp.s_params(base_span(f, band, lad_len))[1])
    span = metrics(f, band, db(sp[1]), base=base)
    # temperature: d|S21|/dT at 65 C, and the 25 -> 65 C move
    g_lo = db(rp.s_params(chain_abcd(f, band, ch, lcs, T=T_ZONE - 1.0))[1])
    g_hi = db(rp.s_params(chain_abcd(f, band, ch, lcs, T=T_ZONE + 1.0))[1])
    g25 = db(rp.s_params(chain_abcd(f, band, ch, lcs, T=25.0))[1])
    dgdT = (g_hi - g_lo) / 2.0
    mp = np.zeros(len(f), bool)
    for lo, hi in PASS_BANDS[band]:
        mp |= sel(f, lo, hi)
    temp = dict(db_per_c_median=round(float(np.median(np.abs(dgdT[mp]))), 4),
                db_per_c_max=round(float(np.max(np.abs(dgdT[mp]))), 4),
                db_per_c_max_at_mhz=round(float(f[mp][np.argmax(np.abs(dgdT[mp]))] / 1e6), 1),
                over_zone_pm065_db=round(float(np.max(np.abs(dgdT[mp])) * 0.65), 4),
                shift_25_to_65_db_max=round(float(np.max(np.abs(db(s21)[mp] - g25[mp]))), 2),
                shift_25_to_65_at_mhz=round(float(f[mp][np.argmax(np.abs(db(s21)[mp] - g25[mp]))] / 1e6), 1))
    # the integrated parts' grounding: every LTCC part with extra common ground inductance against the test board
    lg_sens = {}
    for lg in (0.05e-9, 0.10e-9):
        d = {i: dict(lg=lg) for i, (kind, _) in enumerate(ch["parts"]) if kind == "ltcc"}
        if d:
            g = db(rp.s_params(chain_abcd(f, band, ch, lcs, d=d))[1])
            lg_sens["%.2f_nH" % (lg * 1e9)] = [mk["value"] for mk in metrics(f, band, g)["masks"]]
    # the notch parts' unknown reflection phase (no S-parameters exist): all of them turned together
    refl = {}
    if any(k == "notch" for k, _ in ch["parts"]):
        for ph in (90.0, 180.0, 270.0):
            d = {i: dict(refl=ph) for i, (kind, _) in enumerate(ch["parts"]) if kind == "notch"}
            mm = chain_abcd(f, band, ch, lcs, d=d)
            mt = metrics(f, band, db(rp.s_params(mm)[1]))
            refl["%d_deg" % ph] = dict(masks=[mk["value"] for mk in mt["masks"]], mean_loss_db=mt["mean_loss_db"],
                                      hi=mt.get("hi_1400_1427"))
    # Monte Carlo
    rng = np.random.default_rng(seed)
    alone_mc, span_mc, curves = [], [], []
    for _ in range(n_mc):
        d = draw_chain(rng, ch, lcs)
        board = FB.vary_board(rng)
        d["board"] = board
        mm = chain_abcd(f, band, ch, lcs, d=d)
        a11, a21, _, a22 = rp.s_params(mm)
        alone_mc.append(metrics(f, band, db(a21)))
        sw1, sw2 = FB.vary_sw(rng), FB.vary_sw(rng)
        sec = FB.vary_section(rng, board["pad_board"])
        b_sp = db(rp.s_params(base_span(f, band, lad_len, sw1, sw2, board, sec))[1])
        g_sp = db(rp.s_params(span_abcd(f, band, mm, lad_len, sw1, sw2, board, sec))[1])
        span_mc.append(metrics(f, band, g_sp, base=b_sp))
        curves.append(g_sp)
    curves = np.array(curves)

    def spread(rows):
        out = []
        for k in range(len(rows[0]["masks"])):
            v = np.array([r["masks"][k]["value"] for r in rows])
            o = dict(p2_5=round(float(np.percentile(v, 2.5)), 2), p50=round(float(np.median(v)), 2),
                     p97_5=round(float(np.percentile(v, 97.5)), 2), worst=round(float(np.min(v)), 2))
            if "abs_min" in rows[0]["masks"][k]:
                a = np.array([r["masks"][k]["abs_min"] for r in rows])
                o["abs_min_p2_5"] = round(float(np.percentile(a, 2.5)), 2)
                o["abs_min_worst"] = round(float(np.min(a)), 2)
            out.append(o)
        pts = {}
        for p in rows[0]["points"]:
            v = np.array([r["points"][p] for r in rows])
            pts[p] = [round(float(np.percentile(v, 2.5)), 2), round(float(np.percentile(v, 97.5)), 2)]
        ml = np.array([r["mean_loss_db"] for r in rows])
        sk = {}
        for k in rows[0].get("skirts", {}):
            v = np.array([r["skirts"][k]["rej_db"] for r in rows])
            sk[k] = dict(p2_5=round(float(np.percentile(v, 2.5)), 1), worst=round(float(np.min(v)), 1))
        hi = [r["hi_1400_1427"]["ptp"] for r in rows if r.get("hi_1400_1427")]
        return dict(masks=out, points=pts, skirts=sk, mean_loss_db=[round(float(np.percentile(ml, 2.5)), 2),
                                                                   round(float(np.percentile(ml, 97.5)), 2)],
                    hi_ripple_p97_5=(round(float(np.percentile(hi, 97.5)), 3) if hi else None))
    hw = np.percentile(curves, 97.5, axis=0) - np.percentile(curves, 2.5, axis=0)
    inb = float(np.median(hw[mp]) / 2)
    res = dict(id=ch["id"], note=ch["note"], parts=[list(p) for p in ch["parts"]], ladder_mm=round(lad_len, 1),
               alone=alone, span=span, temperature=temp, lg_sensitivity_alone=lg_sens, refl_phase_alone=refl,
               mc=dict(n=n_mc, alone=spread(alone_mc), span=spread(span_mc),
                       span_inband_95_halfwidth_db_median=round(inb, 3),
                       span_inband_95_halfwidth_db_max=round(float(np.max(hw[mp]) / 2), 2)),
               lc={k: dict(values={n: lcs[k].vals[n] for n in lcs[k].vals},
                           parts={n: {x: lcs[k].parts[n][x] for x in ("mpn", "lcsc", "tol", "stock")}
                                  for n in lcs[k].vals} if lcs[k].parts else None)
                   for k in {p[1] for p in ch["parts"] if p[0] == "lc"}})
    res["_curves"] = dict(alone=db(s21), span=db(sp[1]), base=base,
                          p2_5=np.percentile(curves, 2.5, axis=0), p97_5=np.percentile(curves, 97.5, axis=0))
    return res


# =====================================================================================================================
# 6. The figures
# =====================================================================================================================
COL = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4"]    # the dataviz skill's categorical slots 1-5 (light mode; row C has five chains since 2026-11-24)
TODAY = "#5f5e5a"
TITLES = {"hband": "High band, 320-1500 MHz", "lowband": "Low band, 10-250 MHz", "lband": "L band, 650-1950 MHz",
          "broad": "Broadband, 10-1875 MHz"}
ZOOM = {"hband": (1300, 1700), "lowband": (150, 450), "lband": (1300, 2000), "broad": (1300, 2000)}
TITLES.update({"L25": "C and D with L2 and L5 notched too", "A": "A, 10-350 MHz", "B": "B, 200-1100 MHz", "C": "C, 900-1875 MHz less GNSS",
               "D": "D, 200-1875 MHz less GNSS"})
ZOOM.update({"L25": (1100, 1700), "A": (250, 600), "B": (900, 1700), "C": (1300, 2000), "D": (1300, 2000)})
TODAY_REF = {"hband": ("hband", "common", "today's LC row"), "lowband": ("lowband", "common", "today's LC row"),
             "lband": ("lband", "S1", "today's LC row"), "broad": ("broad", "S1", "today's LC row"),
             "A": ("lowband", "common", "today's low band (LC), for reference"),
             "B": ("hband", "common", "today's high band (LC), for reference"),
             "C": ("lband", "S1", "today's L band (LC), for reference"),
             "D": ("broad", "S1", "today's broadband (LC), for reference"),
             "L25": ("lband", "S1", "today's L band (LC), for reference")}
XMIN = {"hband": 10, "B": 10, "C": 10, "L25": 100}

# ---- 2026-11-25 (CLAUDE_CODE_CHAT.md Prompt 32): rows C and D re-aimed at the first and third targets --------------
# CHORD (300-1500 MHz, 3.2 GS/s) folds 1.7-2.9 GHz onto its band, and D-5 passes 1750-1875 MHz at about 5 dB: the fold
# of row D's own pass band, not the bit rate, limited a CHORD pattern (sim/patterns_instrument/README.md). D-6 adds a
# Mini-Circuits LFCV-1450+ ahead of the LFCG-1800+ (which covers the LFCV's re-entry at 2.3-2.6 GHz), with D-5's LC
# values unchanged: a 200-1500 MHz CHORD row. Row C's high-pass moves from 900 to 650 MHz, so that one row still covers
# DSA-2000 (0.7-2 GHz), MeerKAT L and ASKAP: C-7. Jason approved both (Prompt 32).
MASKS.update({
    "C650": [(650e6, 1450e6, "pass", None), (1750e6, 1875e6, "pass", None), (1559e6, 1610e6, "stop", 25.0),
             (2.5e9, 3.7e9, "stop", 40.0), (0.5e6, 500e6, "stop", 40.0)],
    "D1500": [(200e6, 1450e6, "pass", None), (1559e6, 1610e6, "stop", 25.0), (1700e6, 2900e6, "stop", 40.0),
              (2.5e9, 3.7e9, "stop", 30.0), (0.5e6, 150e6, "stop", 30.0)],
})
PASS_BANDS.update({"C650": [(650e6, 1450e6), (1750e6, 1875e6)], "D1500": [(200e6, 1450e6)]})
POINTS_MHZ.update({"C650": [500, 600, 650, 700, 900, 1000, 1400, 1420.4, 1450, 1559, 1610, 1750, 1875],
                   "D1500": [150, 200, 1000, 1400, 1420.4, 1450, 1500, 1559, 1610, 1700, 1750, 1875, 2300, 2900]})
# C's targets with the edge moved from 900 to 650 MHz (its stop shoulders scaled by the same 0.72)
FIT.update({"C650": dict(pass_excess=[(650e6, 1875e6, 0.4)], stop=[(0.5e6, 520e6, 45.0), (520e6, 585e6, 15.0)],
                         rl=[(650e6, 1875e6, 12.0)]),
            "D1500": FIT["D"]})          # not used: D-6 takes D-5's fitted values (lc_from)
ROW.update({"C650": "lband", "D1500": "broad"})
EDGES.update({"C650": (650e6, 1875e6), "D1500": (200e6, 1500e6)})
TITLES.update({"C650": "C, 650-1875 MHz less GNSS (DSA-2000)", "D1500": "D, 200-1500 MHz less GNSS (CHORD)"})
ZOOM.update({"C650": (1300, 2000), "D1500": (1300, 3000)})
TODAY_REF.update({"C650": ("lband", "S1", "rev A's L band (LC), for reference"),
                  "D1500": ("broad", "S1", "rev A's broadband (LC), for reference")})
XMIN.update({"C650": 10})
CHAINS.update({
    "C650": [dict(id="C-7", parts=[("lc", "hp650"), ("notch", "B8666"), ("notch", "B8666"), ("notch", "B8666"),
                                   ("ltcc", "LFCG-1800+")],
                  note="LC elliptic high-pass at 650 MHz, three B8666 SAW extractors, LFCG-1800+")],
    "D1500": [dict(id="D-6", parts=[("lc", "hp200"), ("lc", "lpg4"), ("ltcc", "LFCV-1450+"), ("ltcc", "LFCG-1800+")],
                   lc_from=("D", "D-5"),
                   note="D-5 (its LC values) with an LFCV-1450+ ahead of the LFCG-1800+: CHORD's top edge"),
              # 2026-11-25 (Prompt 40): the as-laid check (sim/as_laid_rows.py) found lpg4's GNSS arms detuned ~150 MHz
              # by the layout's pads and copper (0.3-1.3 pF parts against 0.075-0.15 pF pads). D-7 drops lpg4 and takes
              # the GNSS stop from a second LFCV-1450+: LTCC parts carry their own layout, so the row is nearly immune
              dict(id="D-7", parts=[("lc", "hp200"), ("ltcc", "LFCV-1450+"), ("ltcc", "LFCV-1450+"), ("ltcc", "LFCG-1800+")],
                   lc_from=("D", "D-5"),
                   note="hp200 (D-5's values) + 2 x LFCV-1450+ + LFCG-1800+: no LC GNSS arms"),
              dict(id="D-8", parts=[("lc", "hp200"), ("ltcc", "LFCV-1450+"), ("ltcc", "LFCV-1450+"), ("ltcc", "LFCV-1450+"),
                                    ("ltcc", "LFCG-1800+")],
                   lc_from=("D", "D-5"),
                   note="hp200 (D-5's values) + 3 x LFCV-1450+ + LFCG-1800+")],
})


def plot_band(band, results, scen):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.size": 10.5, "axes.edgecolor": "#8a8984", "axes.labelcolor": "#2b2b2a",
                         "xtick.color": "#4a4a48", "ytick.color": "#4a4a48", "axes.titleweight": "semibold"})
    gm = np.array(scen["grid_mhz"])
    tb, key, tlabel = TODAY_REF[band]
    today = np.array(scen["bands"][tb][key]["span_nominal_db"])
    fig, axs = plt.subplots(2, 1, figsize=(10.5, 9.0), facecolor="white")
    fm = F / 1e6
    for ax, zoom in zip(axs, (False, True)):
        ax.set_facecolor("white")
        ax.grid(True, color="#e4e3df", lw=0.8)
        ax.set_axisbelow(True)
        base = results[0]["_curves"]["base"]
        for lo, hi, kind, t in MASKS[band]:
            if kind == "stop" and t is not None:
                ax.fill_between([lo / 1e6, hi / 1e6], [-t, -t], [10, 10], color="#c9c7c0", alpha=0.45, lw=0,
                                zorder=1)
                ax.plot([lo / 1e6, hi / 1e6], [-t, -t], color="#77756f", lw=1.2, zorder=2)
            elif kind == "pass" and t is not None:
                m = sel(F, lo, hi)
                ax.plot(fm[m], base[m] + t, color="#77756f", lw=1.4, ls="--", zorder=2)
        ax.plot(gm, today, color=TODAY, lw=2.0, ls=(0, (4, 2)), zorder=3,
                label="%s (S1, planned board, nominal; model to 2 GHz)" % tlabel)
        for k, r in enumerate(results):
            c = r["_curves"]
            if zoom:
                ax.fill_between(fm, c["p2_5"], c["p97_5"], color=COL[k], alpha=0.16, lw=0, zorder=3)
            ax.plot(fm, c["span"], color=COL[k], lw=2.0, zorder=4, label="%s: %s" % (r["id"], r["note"]))
        if not zoom:
            ax.set_xscale("log")
            ax.set_xlim(XMIN.get(band, 0.5), 8000)
            ax.set_ylim(-110, 3)
            ax.set_title("%s: |S21| through both switches and the stubs, 65 C" % TITLES[band], loc="left",
                         fontsize=11.5)
            ax.legend(loc="lower left", fontsize=8.6, frameon=True, framealpha=0.95, edgecolor="#d6d5d0")
        else:
            lo, hi = ZOOM[band]
            ax.set_xlim(lo, hi)
            m = sel(F, lo * 1e6, hi * 1e6)
            ymin = max(-80, float(np.min([r["_curves"]["span"][m].min() for r in results])) - 5)
            ax.set_ylim(ymin, 1)
            ax.set_title("zoom; bands: 95 %% of %d Monte Carlo boards (parts, board, switches)"
                         % results[0]["mc"]["n"], loc="left", fontsize=10.5)
            if hi > 1427 and lo < 1400:
                ax.axvspan(1400, 1427, color="#2a78d6", alpha=0.07, lw=0)
                ax.text(1413.5, ymin + 2, "HI 1400-1427", ha="center", fontsize=8.5, color="#4a4a48")
        ax.set_xlabel("frequency (MHz)")
        ax.set_ylabel("|S21| (dB)")
    fig.text(0.01, 0.005, "Grey boxes: stop masks (forbidden). Grey dashed: pass masks, on the same path with the row all "
             "line. Chains: vendor .s2p data at 65 C; notch parts: digitised typical curves.\n"
             "Today's LC row: build/decision_scenarios.json (the planned board's model), which stops at 2 GHz. "
             "sim/integrated_filters/chains.py", fontsize=7.8, color="#5f5e5a")
    fig.tight_layout(rect=(0, 0.035, 1, 1))
    os.makedirs(IMG, exist_ok=True)
    p = os.path.join(IMG, "chains_%s.png" % band)
    fig.savefig(p, dpi=130)
    plt.close(fig)
    return p


def plot_tempco():
    """The LTCC parts' 3 dB edge against temperature, from the .s2p files that carry it."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    rows = []
    for d in sorted(glob.glob(os.path.join(HERE, "*"))):
        name = os.path.basename(d)
        files = [p for p in glob.glob(os.path.join(d, "*")) if p.lower().endswith(".s2p") and _temp_of(p) is not None]
        if len(files) < 3 or not name.startswith(("LF", "HF")):
            continue
        out = []
        for p in sorted(files, key=_temp_of):
            f, S = read_s2p(p)
            g = db(S[:, 1, 0])
            out.append((_temp_of(p), _edge(f, g, 3.0, name.startswith("H"))))
        t = np.array([o[0] for o in out])
        e = np.array([o[1] for o in out])
        e25 = e[t == 25][0]
        rows.append((name, np.polyfit(t, e, 1)[0] / e25 * 1e6, e25))
    fig, ax = plt.subplots(figsize=(9.5, 4.8), facecolor="white")
    rows.sort(key=lambda r: r[1])
    y = np.arange(len(rows))
    ax.barh(y, [r[1] for r in rows], color=["#2a78d6" if r[0].startswith("L") else "#eb6834" for r in rows],
            height=0.62)
    ax.axvspan(-62, -12, color="#1baf7a", alpha=0.15, lw=0)
    ax.text(120, len(rows) * 0.45, "green band: today's LC edges,\n-12 to -62 ppm/C\n(LQW +25..+125 ppm/C, C0G 0)",
            ha="left", va="center", fontsize=8.5, color="#2b2b2a")
    ax.set_yticks(y)
    ax.set_yticklabels(["%s (%.0f MHz)" % (r[0], r[2] / 1e6) for r in rows], fontsize=8.5)
    ax.set_xlabel("3 dB edge, ppm/C (fit to -55, +25, +100/+125 C .s2p files)")
    ax.set_title("Mini-Circuits LTCC: edge temperature coefficient (blue low-pass, orange high-pass)", loc="left",
                 fontsize=11)
    ax.grid(True, axis="x", color="#e4e3df")
    ax.set_axisbelow(True)
    fig.tight_layout()
    p = os.path.join(IMG, "ltcc_edge_tempco.png")
    fig.savefig(p, dpi=130)
    plt.close(fig)
    return p, [(r[0], round(r[1]), round(r[2] / 1e6, 1)) for r in rows]


def _edge(f, g, level, hp):
    if not hp:
        i0 = int(np.argmax(g[: max(3, len(f) // 3)]))
        for i in range(i0, len(f) - 1):
            if g[i] >= -level > g[i + 1]:
                return f[i] + (f[i + 1] - f[i]) * (g[i] + level) / (g[i] - g[i + 1])
    else:
        i0 = int(np.argmax(g))
        for i in range(i0, 0, -1):
            if g[i] >= -level > g[i - 1]:
                return f[i - 1] + (f[i] - f[i - 1]) * (-level - g[i - 1]) / (g[i] - g[i - 1])
    return float("nan")


# =====================================================================================================================
def main(argv):
    n_mc = 300
    if "--mc" in argv:
        n_mc = int(argv[argv.index("--mc") + 1])
    only = None
    if "--band" in argv:
        only = argv[argv.index("--band") + 1]
    scen = json.load(open(SCEN))
    if "--plot" in argv:                 # redraw the figures from the last run's results and curves
        res = json.load(open(OUT_JSON))
        cv = np.load(CURVES)
        figs = []
        for band, results in res["bands"].items():
            for r in results:
                r["_curves"] = {k: cv["%s|%s|%s" % (band, r["id"], k)] for k in ("alone", "span", "base", "p2_5", "p97_5")}
            figs.append(plot_band(band, results, scen))
        figs.append(plot_tempco()[0])
        print("drew", *figs)
        return
    out = dict(readme=__doc__.split("\n\n")[0], assumptions=dict(
        T_zone_c=T_ZONE, ltcc_sigma=LTCC_SIGMA, ltcc_tc_ppm_without_files=LFCN_TC_PPM, lg_max_nh=LG_MAX * 1e9,
        pad_c_pf=[p * 1e12 for p in PAD_C], line_mm=LINE_MM, lands_nh=[LAND_LO * 1e9, LAND_NOM * 1e9, LAND_HI * 1e9],
        d_mm=D_MM), bands={})
    if only and os.path.exists(OUT_JSON):
        out["bands"] = json.load(open(OUT_JSON)).get("bands", {})
    figs = []
    curves = dict(np.load(CURVES)) if (only and os.path.exists(CURVES)) else {}
    ffit = F[(F <= 8e9)][::2]
    plans = dict(CHAINS)
    plans.update(ALT_CHAINS)
    for band, chains in plans.items():
        if only and band not in only.split(","):
            continue
        results = []
        for ch in chains:
            lcs = {name: LC(name) for kind, name in ch["parts"] if kind == "lc"}
            fits = {}
            keys = [n for k, n in ch["parts"] if k == "lc" and n != "pct1600"]
            if "lc_from" in ch:            # reuse another chain's fitted LC values
                src = [r for r in out["bands"][ch["lc_from"][0]] if r["id"] == ch["lc_from"][1]][0]
                for key, v in src["lc"].items():
                    if key not in lcs:          # the source chain has a section this one dropped (D-7: no lpg4)
                        continue
                    lcs[key].vals = dict(v["values"])
                    lcs[key].parts = {n: FB.snap_one(n, lcs[key].fam[n], x, band="any") for n, x in v["values"].items()}
                keys = []
            for key in (keys * 2 if len(keys) > 1 else keys) + [n for k, n in ch["parts"] if n == "pct1600"]:
                fits[key] = fit_lc(band, ch, lcs, key, ffit)
            r = evaluate(band, ch, lcs, n_mc)
            r["fit"] = fits
            results.append(r)
            print(band, ch["id"], json.dumps(r["alone"]["masks"]), "| span", json.dumps([m["value"] for m in r["span"]["masks"]]),
                  "| mean", r["alone"]["mean_loss_db"], r["span"]["mean_loss_db"], flush=True)
        figs.append(plot_band(band, results, scen))
        for r in results:
            for k, v in r.pop("_curves").items():
                curves["%s|%s|%s" % (band, r["id"], k)] = v
        out["bands"][band] = results
    tc = plot_tempco()
    out["ltcc_edge_tempco_ppm"] = tc[1]
    figs.append(tc[0])
    json.dump(out, open(OUT_JSON, "w"), indent=1, default=float)
    np.savez_compressed(CURVES, **curves)
    print("wrote", OUT_JSON, *figs)


if __name__ == "__main__":
    main(sys.argv[1:])
