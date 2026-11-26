#!/usr/bin/env python3
"""filters_bank.py - the four-path filter bank of each channel, between two ADI ADRF5040 SP4T switches.

Jason's choice (2026-11-22): four filtered paths per channel, selected by two ADRF5040s (9 kHz-12 GHz, nonreflective:
the unselected ports are terminated in 50 ohm inside the switch).  This replaces the two PE4259 SPDTs of
filters_lb.py.

    balun pin 1 -> SW1 RFC
                   SW1 RF4 -> left-outer row  : high band 300-1500 MHz (filters.py's ladder, refitted) -> SW2 RF1
                   SW1 RF3 -> left-inner row  : low band 10-250 MHz (filters_lb.py's ladder, refitted) -> SW2 RF2
                   SW1 RF2 -> right-inner row : L band 650-1950 MHz, GNSS stop band (new)            -> SW2 RF3
                   SW1 RF1 -> right-outer row : broadband 10-1875 MHz, GNSS stop band (new)          -> SW2 RF4
                   SW2 RFC -> the stub section (shared): LS1, stub 4.4 GHz, LS2, stub 5.1, LS3, stub 5.9, LS4, stub 7.2,
                   LS5 (section 2b) -> 470 ohm detector tap -> PE43711 -> pad -> ESD -> SMA

Power-up (V1 = V2 = high, the pMCU's pull-ups) selects RF4 on both switches' truth table, so SW1 RF4 is the high band.

Every path is fitted with what lies between the two switches' pins at GHz: the horizontal CPWG jog from each switch
to its row, the row's 50 ohm fill where the ladder is shorter than the longest one, and the ladder; and with the
switches themselves (section 1) and the shared stub section behind SW2 (section 2b).  The parts are filters.py's and filters_lb.py's
models (rfparts.py), snapped to JLCPCB codes with >= 1000 in stock (build/filter_lb_values.json), refined over
neighbouring values, then checked over 400 Monte Carlo boards.

Writes build/filter_bank.json and sim/filter_bank_s21.png; the design and its numbers are in sim/FILTER_BANK.md.

    ~/.local/micromamba/envs/em/bin/python sim/filters_bank.py            (numpy, scipy, matplotlib; ~25 min, 28 cores)
    ... sim/filters_bank.py --quick       fewer restarts and Monte Carlo boards
    ... sim/filters_bank.py --band lband  fit one band only (the others are read back from build/filter_bank.json)
    ... sim/filters_bank.py --from-json   start each fit from build/filter_bank.json's continuous values
    ... sim/filters_bank.py --no-fit      re-check the bank in build/filter_bank.json (Monte Carlo, levels, plot)
    ... sim/filters_bank.py --tables      print FILTER_BANK.md's tables from build/filter_bank.json
"""
import argparse
import json
import math
import os
import sys

import numpy as np
from scipy import optimize

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import rfparts as rp  # noqa: E402
import filters as hb  # noqa: E402      the high band's ladder, stubs, stock rules and tolerances
import filters_lb as lb  # noqa: E402   the low band's ladder, part families and their models
import rf_lines  # noqa: E402           the CPWG geometry on JLC04161H-7628

BUILD = os.path.join(ROOT, "build")
OUT_JSON = os.path.join(BUILD, "filter_bank.json")
OUT_PNG = os.path.join(HERE, "filter_bank_s21.png")

# ---- frequency grid: 1 MHz steps to 400 MHz (the low band's elliptic edge) and across 1.40-1.80 GHz (the GNSS stop
# band and its skirts), 5 MHz to 2 GHz, 20 MHz to 8 GHz ------------------------------------------------------------
F = np.unique(np.concatenate([np.geomspace(0.5e6, 10e6, 41), np.linspace(10e6, 400e6, 391),
                              np.linspace(400e6, 2.0e9, 321), np.linspace(1.40e9, 1.80e9, 401),
                              np.linspace(2.0e9, 8.0e9, 301)]))
GNSS = (1559e6, 1610e6)            # BeiDou B1I (1561.098 +-2.046), GPS L1 / Galileo E1 (1575.42 +-12), GLONASS L1 (to 1609)
T_ZONE = 65.0                      # the regulated zone's set point (PLAN.md), where the switches run
MIN_STOCK = hb.MIN_STOCK           # 1000
C_NODE, L_VIA = hb.C_NODE, hb.L_VIA


# =====================================================================================================================
# 1. The ADRF5040, from its data sheet (Rev. B) curves
# =====================================================================================================================
# ADI's S-parameter files for the part could not be fetched (the product page refuses scripts, HTTP 403, and no
# media URL of the usual patterns exists); the model is built from the data sheet's typical curves, read off the
# figures at 250 dpi.  Frequencies in GHz, values in dB (positive).
#   IL_25, IL_85     insertion loss, RFC to RF1/RF4 on (figure 12; RF2/RF3, figure 10, agree within 0.03 dB to 4 GHz)
#   RL_RFC           RFC return loss, a path on (figure 16)
#   RL_ON, RL_OFF    an RF port's return loss on, and off (terminated) (figure 18)
#   ISO_C            RFC to an off port, the worst of figures 11 and 13-15 at each frequency (44 dB typ to 4 GHz, table 1)
#   ISO_ON_OFF       the on port to an off port, the worst of figure 17 (RF1 to RF2)
#   ISO_OFF_OFF      two off ports (figure 17, RF3 to RF4)
SW_F = np.array([0.01, 0.1, 0.25, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 5.0, 6.0, 7.0, 8.0])
IL_25 = np.array([0.47, 0.49, 0.50, 0.51, 0.545, 0.57, 0.60, 0.615, 0.63, 0.645, 0.665, 0.72, 0.745, 0.77, 0.79])
IL_85 = np.array([0.57, 0.59, 0.61, 0.62, 0.67, 0.71, 0.74, 0.76, 0.78, 0.80, 0.82, 0.88, 0.95, 1.00, 1.02])
RL_RFC = np.array([25.5, 25.5, 25.5, 25.5, 24.0, 23.0, 22.8, 22.4, 21.2, 20.0, 19.0, 17.0, 15.5, 19.0, 17.0])
RL_ON = np.array([25.5, 25.5, 25.3, 25.0, 24.0, 22.5, 21.8, 21.5, 21.0, 20.5, 20.0, 18.5, 17.5, 22.0, 20.0])
RL_OFF = np.array([40.0, 40.3, 40.5, 39.0, 33.0, 29.0, 27.5, 26.0, 25.3, 26.2, 27.5, 25.0, 21.5, 19.0, 20.0])
ISO_C = np.array([80.0, 76.0, 72.0, 67.0, 59.0, 56.0, 52.0, 50.0, 48.0, 46.5, 45.0, 43.0, 40.0, 37.5, 35.0])
ISO_ON_OFF = np.array([80.0, 75.0, 68.0, 62.0, 55.0, 51.0, 49.0, 47.0, 45.5, 44.0, 43.0, 41.0, 39.0, 36.5, 34.0])
ISO_OFF_OFF = np.array([80.0, 75.0, 69.0, 63.0, 56.0, 53.0, 51.0, 49.5, 48.0, 47.0, 46.0, 45.0, 44.0, 42.5, 41.0])
SW = dict(il_db=0.0, ph_deg=0.0, iso_db=0.0, rl_scale=1.0, rl_rot_deg=0.0)   # perturbations (Monte Carlo)

# The on path as a circuit, so that its reflections have phases: RFC - Cp1 - Ls - R(f, T) - Ls - Cp2 - port.
# R(f) = R0 + R1 sqrt(f / 1 GHz) + (T - 25) / 60 * (D0 + D1 sqrt(f / 1 GHz)).  Its six numbers are fitted to the
# curves above once (fit_on_path) and kept in _ONP.
_ONP = {}


def _onpath_abcd(f, p, temp=25.0):
    w = 2 * np.pi * f
    s = np.sqrt(np.maximum(f, 1.0) / 1e9)
    r = p["r0"] + p["r1"] * s + (temp - 25.0) / 60.0 * (p["d0"] + p["d1"] * s)
    return rp.cascade(rp.shunt(1j * w * p["cp1"]), rp.series(1j * w * p["ls"]), rp.series(r + 0 * w),
                      rp.series(1j * w * p["ls"]), rp.shunt(1j * w * p["cp2"]))


def fit_on_path():
    if _ONP:
        return _ONP
    f = SW_F * 1e9
    sel = SW_F <= 6.0

    def res(x):
        p = dict(r0=x[0], r1=x[1], ls=x[2] * 1e-9, cp1=x[3] * 1e-12, cp2=x[4] * 1e-12, d0=x[5], d1=x[6])
        out = []
        for temp, il in ((25.0, IL_25), (85.0, IL_85)):
            s11, s21, _, s22 = rp.s_params(_onpath_abcd(f, p, temp))
            out.append((-rp.db(s21) - il)[sel] * 10)
        s11, s21, _, s22 = rp.s_params(_onpath_abcd(f, p, 25.0))
        out.append((-rp.db(s11) - RL_RFC)[sel] * 0.5)
        out.append((-rp.db(s22) - RL_ON)[sel] * 0.5)
        return np.concatenate(out)
    x0 = [5.5, 0.5, 0.4, 0.15, 0.15, 1.2, 0.3]
    r = optimize.least_squares(res, x0, bounds=([0, 0, 0, 0, 0, 0, 0], [20, 10, 3, 2, 2, 10, 10]))
    x = r.x
    _ONP.update(r0=x[0], r1=x[1], ls=x[2] * 1e-9, cp1=x[3] * 1e-12, cp2=x[4] * 1e-12, d0=x[5], d1=x[6])
    return _ONP


def _off_gamma(f):
    """An off port: the internal 50 ohm termination, |Gamma| from figure 18 (off), with the phase of a shunt
    capacitance (the termination's pad)."""
    mag = 10 ** (-np.interp(f / 1e9, SW_F, RL_OFF) / 20)
    return mag * np.exp(-1j * np.pi / 2)


def _iso(f, table, extra_db=0.0):
    return 10 ** (-(np.interp(np.log10(np.maximum(f / 1e9, 0.01)), np.log10(SW_F), table) + extra_db) / 20)


def sw_s5(f, on, p=None, temp=T_ZONE):
    """5-port S-matrix (F, 5, 5) of one ADRF5040 at its pins [RFC, RF1, RF2, RF3, RF4] with RF`on` selected.
    The isolations carry the phase of the on path plus 90 degrees (a coupling capacitance); their magnitudes are the
    worst curves of the data sheet, whatever the pair."""
    p = p or SW
    onp = fit_on_path()
    s11, s21, s12, s22 = rp.s_params(_onpath_abcd(f, onp, temp))
    g = 10 ** (-p["il_db"] / 20) * np.exp(1j * np.radians(p["ph_deg"]))
    rot = p["rl_scale"] * np.exp(1j * np.radians(p["rl_rot_deg"]))
    S = np.zeros((len(f), 5, 5), complex)
    S[:, 0, 0] = s11 * rot
    S[:, on, on] = s22 * rot
    S[:, on, 0] = s21 * g
    S[:, 0, on] = s12 * g
    ph = np.exp(1j * (np.angle(s21) + np.pi / 2))
    offs = [k for k in (1, 2, 3, 4) if k != on]
    for k in offs:
        S[:, k, k] = _off_gamma(f)
        S[:, k, 0] = S[:, 0, k] = _iso(f, ISO_C, p["iso_db"]) * ph
        S[:, k, on] = S[:, on, k] = _iso(f, ISO_ON_OFF, p["iso_db"]) * ph
        for m in offs:
            if m != k:
                S[:, k, m] = _iso(f, ISO_OFF_OFF, p["iso_db"]) * ph
    sv = np.linalg.svd(S, compute_uv=False)[:, 0]          # pieced together from curves: keep it passive
    return S / np.maximum(sv, 1.0)[:, None, None]


def sw_curves(f_ghz, temp=25.0):
    """The model's insertion loss, return losses and isolations (dB), for the table in FILTER_BANK.md."""
    f = np.asarray(f_ghz, float) * 1e9
    S = sw_s5(f, 4, temp=temp)
    d = lambda x: -rp.db(x)
    return dict(il=d(S[:, 4, 0]), rl_rfc=d(S[:, 0, 0]), rl_on=d(S[:, 4, 4]), rl_off=d(S[:, 1, 1]),
                iso_c=d(S[:, 1, 0]), iso_on_off=d(S[:, 3, 4]))


def vary_sw(rng):
    """Another ADRF5040: +-0.07 dB and +-2 deg on the on path (the data sheet gives typical curves only), +-3 dB on
    every isolation, its reflections x0.7-1.4 and turned by up to +-45 deg (their phases are a model's)."""
    return dict(il_db=rng.uniform(-0.07, 0.07), ph_deg=rng.uniform(-2, 2), iso_db=rng.uniform(-3, 3),
                rl_scale=rng.uniform(0.7, 1.4), rl_rot_deg=rng.uniform(-45, 45))


# =====================================================================================================================
# 2. The 50 ohm CPWG between the switches and the ladders
# =====================================================================================================================
# rf_lines.py's line: 0.29 mm track, 0.25 mm gaps, over 0.2104 mm of 7628 (er 4.4) to L2.  rf_lines gives its
# impedance and effective permittivity; its loss is added here:
#   conductor   Wheeler's incremental-inductance rule on rf_lines.cpwg_z0 (every copper wall receded by dn), with
#               Hammerstad's roughness factor for 1 um RMS (JLCPCB's ED copper; an estimate)
#   dielectric  tan d = 0.02 (the project's value for 7628, sim/em_stubs/stubs_em.py), with the CPWG's filling factor
CU_SIGMA = 5.8e7
ROUGH_RMS = 1.0e-6
TAN_D = 0.02
CPW_W, CPW_S = 0.29, 0.25

# ---- The board's own variation (Jason, 2026-11-22: "include variation in the PCB materials and fabrication process as
# well as components"; CLAUDE_PCB.md: every Monte Carlo varies the board).  Board-wide parameters are drawn once a board
# (the panel's correlated etch included); the pads' placement offset is drawn per node.  Ranges (uniform), with their
# sources; JLCPCB's where it publishes one, IPC-typical otherwise:
BOARD = {
    "er": dict(nom=4.4, lo=4.2, hi=4.7, src="JLC04161H-7628 prepreg: JLCPCB quotes 4.4 at high frequency (4.6 in its "
               "impedance calculator, at 1 MHz); the project's range (CLAUDE_PCB.md section 14)"),
    "h_scale": dict(nom=1.0, lo=0.9, hi=1.1, src="7628 prepreg pressed thickness 0.2104 mm +-10 %: IPC-4101/4104-typical "
                    "(JLCPCB publishes no dielectric tolerance; its +-10 % impedance control is consistent)"),
    "tan_d": dict(nom=0.02, lo=0.015, hi=0.025, src="7628 loss tangent: not published by JLCPCB; FR-4-typical range"),
    "etch_mm": dict(nom=0.0, lo=-0.025, hi=0.025, src="copper edge position, per edge, panel-wide: +-0.025 mm (IPC-typical "
                    "for 1 oz outer layers; JLCPCB publishes +-20 % width only for flex). Correlated: a trace widens by "
                    "2 x etch as each of its gaps narrows by 2 x etch; a stub's open end moves by the etch"),
    "t_cu_mm": dict(nom=0.035, lo=0.030, hi=0.045, src="outer copper, 1 oz finished: 30-45 um (IPC-6012-typical with plating)"),
    "rough_um": dict(nom=1.0, lo=0.5, hi=2.5, src="RMS roughness of standard ED copper: 0.5-2.5 um (IPC-typical; not "
                     "published by JLCPCB)"),
    "mask_t_gap_mm": dict(nom=0.025, lo=0.020, hi=0.030, src="solder mask in the gaps between traces: JLCPCB's stack-up "
                          "page and impedance calculator, 0.8-1.2 mil (20-30 um)"),
    "mask_er": dict(nom=3.8, lo=3.5, hi=4.2, src="solder mask er: JLCPCB 3.8; LPI-typical 3.5-4.2"),
    "pad_board": dict(nom=1.0, lo=0.85, hi=1.15, src="0402 pads' capacitance over L2, board-wide (pad etch, mask opening, "
                      "fillet height): +-15 % (estimate), times 1/h_scale"),
    "pad_node": dict(nom=1.0, lo=0.85, hi=1.15, src="the same, per node, independent (placement offset, fillet): +-15 % "
                     "(estimate)"),
    "via": dict(nom=1.0, lo=0.7, hi=1.5, src="ground-via inductance under a shunt part (drill, plating, registration): "
                "x0.7-1.5 of 0.15 nH (filters.py's range)"),
}
BOARD_NOM = {k: v["nom"] for k, v in BOARD.items()}
# The solder mask in the gaps raises the CPWG's eeff.  No closed form here covers it; estimate: JLCPCB's typical
# mask (25 um, er 3.8) raises eeff 4 % (the CPWG's gaps hold much of its field), in proportion to (er_mask - 1) and the
# mask's thickness.  The fits were made at that typical mask: the model's nominal includes it, and the Monte Carlo
# varies it about it (+-1.3 % in eeff).
MASK_EEFF_NOM = 0.04


def _mask_m(b):
    return MASK_EEFF_NOM * ((b["mask_er"] - 1) / 2.8) * (b["mask_t_gap_mm"] / 0.025)


def board_of(x=1.0):
    """A board dict from a board dict, or from the old er_scale float (er = 4.4 x it, the rest nominal)."""
    if isinstance(x, dict):
        return x
    b = dict(BOARD_NOM)
    b["er"] = rf_lines.ER * x
    return b


_CPW = {}


def cpwg_params(x=1.0):
    """Z0, eeff, er, dZ0_air/dn and the board of the CPWG on board x (a board dict or an er scale)."""
    b = board_of(x)
    key = tuple(sorted(b.items()))
    if key not in _CPW:
        if len(_CPW) > 4096:
            _CPW.clear()
        er = b["er"]
        e = b["etch_mm"]
        w, sgap, h, t = CPW_W + 2 * e, CPW_S - 2 * e, rf_lines.H * b["h_scale"], b["t_cu_mm"]
        z0, eeff = rf_lines.cpwg_z0(w, sgap, h=h, er=er, t=t)
        m, m0 = _mask_m(b), _mask_m(BOARD_NOM)
        eeff *= (1 + m) / (1 + m0)
        z0 *= math.sqrt((1 + m0) / (1 + m))
        dn = 1e-4                                          # mm
        za, _ = rf_lines.cpwg_z0(w, sgap, h=h, er=1.0, t=t)
        zb, _ = rf_lines.cpwg_z0(w - 2 * dn, sgap + 2 * dn, h=h + 2 * dn, er=1.0, t=t - 2 * dn)
        _CPW[key] = (z0, eeff, er, (zb - za) / (dn * 1e-3), b)
    return _CPW[key][:4]


def cpwg_alpha_db_m(f, x=1.0):
    """Loss of the line (dB/m) at f."""
    b = board_of(x)
    z0, eeff, er, dz_dn = cpwg_params(b)
    f = np.maximum(f, 1.0)
    rs = np.sqrt(np.pi * f * 4e-7 * np.pi / CU_SIGMA)
    skin = 1.0 / np.sqrt(np.pi * f * 4e-7 * np.pi * CU_SIGMA)
    kr = 1 + 2 / np.pi * np.arctan(1.4 * (b["rough_um"] * 1e-6 / skin) ** 2)
    a_c = rs / (2 * z0 * 376.73) * dz_dn * kr               # Np/m
    k0 = 2 * np.pi * f / 299792458.0
    a_d = k0 * er * (eeff - 1) * b["tan_d"] / (2 * np.sqrt(eeff) * (er - 1))
    return 8.686 * (a_c + a_d)


def vary_board(rng):
    b = {k: rng.uniform(v["lo"], v["hi"]) for k, v in BOARD.items() if k != "pad_node"}
    return b


def cpwg(f, mm, er_scale=1.0):
    """ABCD of mm of the CPWG (er_scale: an er scale, or a board dict)."""
    z0, eeff, _, _ = cpwg_params(er_scale)
    a = cpwg_alpha_db_m(f, er_scale) / 8.686
    beta = 2 * np.pi * f * np.sqrt(eeff) / 299792458.0
    g = (a + 1j * beta) * mm * 1e-3
    ch, sh = np.cosh(g), np.sinh(g)
    return np.array([[ch, z0 * sh], [sh / z0, ch]])


LINE_BALUN_SW1_MM = lb.LINE_BALUN_SW1_MM     # 1.5 mm, balun pin 1 to SW1 RFC (filters_lb.py's)
C_PAD_SW = 0.05e-12                          # each LFCSP RF pin's pad over L2 beyond the curves' evaluation board


# =====================================================================================================================
# 2b. The shared stub section behind SW2: series inductors between the four printed stubs
# =====================================================================================================================
# Coordinator's decision (2026-11-22): SW2 RFC -> LS1 -> stub 4.4 GHz (TL201, nearest the switch) -> LS2 -> stub 5.1
# -> LS3 -> stub 5.9 -> LS4 -> stub 7.2 -> LS5 -> the detector tap.  The stubs' 3.7 pF and the inductors form a
# 50 ohm image-impedance low-pass (2.2 nH against about 0.9 pF a stub) with the stubs' zeros in its stop band: the
# section passes 1-2 GHz with 0.2-0.4 dB and adds 30-40 dB at 4.3-8 GHz, where the stubs alone gave 12.5 dB.
#   LS2-LS4  2.2 nH: Murata LQW15AN2N2G8ZD, +-2 %, SRF >= 15.5 GHz, Q >= 30 at 250 MHz (its data sheet, 8ZD series)
#   LS1, LS5 the 1.1 nH half-sections: no wire-wound 1.1 nH is stocked; the nearest is LQW15AN1N3C80D, 1.3 nH
#            +-0.2 nH (SRF >= 18 GHz in the 8ZD series' table).  It gives what an ideal 1.1 nH gives within 0.05 dB
#            below 2 GHz and 0.6 dB at 4.3-8 GHz; two 2.2 nH in parallel give no more for twice the parts; the stocked
#            multilayer LQG15HS1N1B02D (1.1 nH +-0.1 nH) gives 1-2 dB more at 4.3-8 GHz by its 6 GHz self-resonance,
#            0.05 dB more loss, and a lower Q (FILTER_BANK.md section 8)
# Geometry: the stubs keep filters.py's lengths and their 2.0 mm pitch (the pitch openEMS checked, sim/em_stubs);
# each 0402 inductor (pads 0.59 x 0.64 mm on 0.97 mm centres) stands on the line between two stub roots, leaving
# 0.44 mm between neighbouring inductors' pads for the 0.29 mm stub root.  Each stub node carries two pads
# (0.15 pF, rfparts' C_NODE); each end inductor's outer pad 0.08 pF (one 0402 pad over L2).
STUB_F = list(hb.STUB_F)                       # unchanged: gen/footprints.stub() keeps round(filters.stub_len(f), 2)
STUB_PITCH_MM = 2.0                            # stub centre to stub centre, as before
L0402_PAD_PITCH_MM = 0.97                      # hardware/lib/DroneChirp.pretty/L_0402_1005Metric: pads at +-0.485 mm
LINE_SW2_LS1_MM = 1.0                          # SW2 RFC's pad to LS1's first pad
C_PAD1 = 0.08e-12
Q_LQW15_2N2 = [(1e8, 18), (3e8, 30), (1e9, 50), (1.5e9, 55), (3e9, 50)]      # filters.py's generic Q
Q_LQW15_1N3 = [(1e8, 12), (2.5e8, 20), (1e9, 40), (3e9, 45)]                 # Q >= 20 at 250 MHz (data sheet)
STUB_PARTS = [
    dict(name="LS1", value=1.3e-9, tol="C", tol_rel=0.2 / 1.3, mpn="LQW15AN1N3C80D", lcsc="C412260", stock=4853,
         package="0402", family="LQW15AN", srf=18e9, q=Q_LQW15_1N3),
    dict(name="LS2", value=2.2e-9, tol="G", tol_rel=0.02, mpn="LQW15AN2N2G8ZD", lcsc="C2041629", stock=6923,
         package="0402", family="LQW15AN", srf=15.5e9, q=Q_LQW15_2N2),
    dict(name="LS3", value=2.2e-9, tol="G", tol_rel=0.02, mpn="LQW15AN2N2G8ZD", lcsc="C2041629", stock=6923,
         package="0402", family="LQW15AN", srf=15.5e9, q=Q_LQW15_2N2),
    dict(name="LS4", value=2.2e-9, tol="G", tol_rel=0.02, mpn="LQW15AN2N2G8ZD", lcsc="C2041629", stock=6923,
         package="0402", family="LQW15AN", srf=15.5e9, q=Q_LQW15_2N2),
    dict(name="LS5", value=1.3e-9, tol="C", tol_rel=0.2 / 1.3, mpn="LQW15AN1N3C80D", lcsc="C412260", stock=4853,
         package="0402", family="LQW15AN", srf=18e9, q=Q_LQW15_1N3),
]
STUB_ORDER = ["LS1", "TL 4.4 GHz", "LS2", "TL 5.1 GHz", "LS3", "TL 5.9 GHz", "LS4", "TL 7.2 GHz", "LS5"]
STUB_F_RETUNED = [4.26e9, 4.68e9, 6.34e9, 8.08e9]   # the best worst-case 4.3-8 GHz of the section alone (not used)
# The printed stubs' dielectric loss (S2d, approved 2026-11-26).  filters.py's open stub is lossless; on the board each
# stub is a piece of the 0.29 mm CPWG over 7628 (tan d 0.02, flat), whose effective loss tangent on the line is
# er (eeff - 1) tan d / (eeff (er - 1)) = 0.018 (path_model's a_d).  At 1.875 GHz it costs the section (with its 1 mm
# from SW2) 0.19 dB on the pod (-0.45 -> -0.65 dB) and 0.21 dB on the ECP5 board (-0.41 -> -0.62); 0.06 / 0.06 dB at
# 1 GHz.  0 here, so the design (results.json, refit_layout,
# stubs_5g's tuning) is unchanged; the post-layout models set STUB_TAND_BUILT through as_laid_rows.use_stub_loss().
STUB_TAND = 0.0
STUB_TAND_BUILT = 0.018


def stub_y(f, length_m, beta, z_stub, tand=None):
    """An open stub's input admittance.  Lossless (tand 0): j tan(beta l) / Z.  With a shunt (dielectric) loss tangent:
    tanh(gamma l) / Z', gamma = j beta sqrt(1 - j tand), Z' = Z / sqrt(1 - j tand)."""
    t = STUB_TAND if tand is None else tand
    if not t:
        return 1j * np.tan(beta * length_m) / z_stub
    q = np.sqrt(1 - 1j * t)
    return np.tanh(1j * beta * q * length_m) * q / z_stub


def stub_section(f, er_scale=1.0, scales=None, pad=1.0, stub_f=None, parts=None):
    """ABCD from LS1's first pad to LS5's last: inductors, 0.515 mm of line each side of each inductor to the stub
    roots, the stubs (filters.py's open-stub model, eeff 3.3), the pads.  scales: per inductor (Monte Carlo)."""
    stub_f = stub_f or STUB_F
    parts = parts or STUB_PARTS
    w = 2 * np.pi * f
    b = board_of(er_scale)
    # the stubs (filters.py: Z 50 ohm, eeff 3.3 nominal) follow the board's CPWG: their eeff and Z0 move as the line's
    # do (er, thickness, etch, copper, mask), and the etch moves each open end
    z_n, e_n, _, _ = cpwg_params(1.0)
    z_b, e_b, _, _ = cpwg_params(b)
    er = hb.ER_EFF * e_b / e_n
    z_stub = hb.STUB_Z * z_b / z_n
    dl = b["etch_mm"] * 1e-3
    seg = (STUB_PITCH_MM - L0402_PAD_PITCH_MM) / 2
    beta = 2 * np.pi * f * np.sqrt(er) / 299792458.0

    def ind(i):
        e = parts[i]
        return rp.series(rp.Inductor(e["value"] * (scales.get(e["name"], 1.0) if scales else 1.0), e["srf"], e["q"]).z(f))
    m = [rp.shunt(1j * w * C_PAD1 * pad), ind(0)]
    for k, fs in enumerate(stub_f):
        y = stub_y(f, hb.stub_len(fs) + dl, beta, z_stub)
        m += [cpwg(f, seg, er_scale), rp.shunt(y + 1j * w * C_NODE * pad), cpwg(f, seg, er_scale), ind(k + 1)]
    m.append(rp.shunt(1j * w * C_PAD1 * pad))
    return rp.cascade(*m)


def tail_abcd(f, er_scale=1.0, sec=None, stubs=True):
    """SW2 RFC onward: the line to LS1, then the stub section (sec: dict(scales=..., pad=...))."""
    sec = sec or {}
    return rp.cascade(cpwg(f, LINE_SW2_LS1_MM, er_scale), *([stub_section(f, er_scale, sec.get("scales"), sec.get("pad", 1.0))]
                                                          if stubs else []))


def vary_section(rng, pad):
    return dict(scales={e["name"]: 1 + rng.uniform(-1, 1) * e["tol_rel"] for e in STUB_PARTS}, pad=pad)


# =====================================================================================================================
# 3. The layout: rows, jogs, fills
# =====================================================================================================================
# SW1 turned RFC up: RF1 (pin 23) and RF2 (pin 20) on its right side, RF1 the upper; RF4 (pin 8) and RF3 (pin 11) on
# its left, RF4 the upper.  SW2 turned RFC down: RF2 above RF1 on its left, RF3 above RF4 on its right.  The pins on
# a side are 1.5 mm apart (three 0.5 mm pitches), +-0.75 mm about the switch's centre line.  Each row is joined to
# each switch by a horizontal jog from the pin (2 mm from the switch's centre) to the row, then runs vertically.
# An outer row leaves SW1 from its upper pin and reaches SW2 at its lower pin, so its vertical run is the switch
# spacing D + 1.5 mm; an inner row's is D - 1.5 mm.  Nothing crosses.
ROWS = {   # band: (row x, mm; SW1 port; SW2 port; outer?)
    "hband": (-9.75, 4, 1, True),
    "lowband": (-3.25, 3, 2, False),
    "lband": (+3.25, 2, 3, False),
    "broad": (+9.75, 1, 4, True),
}
SW_HALF = 2.0                         # the switch's half-width: its pins' pads end here
PIN_OFFSET = 0.75                     # each RF pin from the switch's centre line along its side
BEND_MM = 0.6                         # each end of a row keeps this much plain line beyond the corner (the bend and
                                      # the ground vias round it) before the first part's pad
D_DEFAULT = 26.0                      # the brief's switch spacing, centre to centre


def jog_mm(band):
    return abs(ROWS[band][0]) - SW_HALF


def vertical_mm(band, d):
    return d + (2 * PIN_OFFSET if ROWS[band][3] else -2 * PIN_OFFSET)


# How long a ladder is along its row.  Footprints (JLCPCB's land patterns): an 0402 series part takes 1.5 mm pad end
# to pad end, an 0603 2.3 mm.  Between two series parts there is a node: 0.4 mm of copper, or the width a shunt
# part's pad needs where one stands there (0402 0.6 mm, 0603 0.9 mm), shunt parts alternating sides of the row.
# A T step (parallel L-C in series) puts its two parts side by side: its length is the longer one's.  Shunt arms
# stand perpendicular to the row; PS and PP arms reach 3-4.5 mm sideways (section 9 of FILTER_BANK.md).
SER_LEN = {"0402": 1.5, "0603": 2.3}
SH_W = {"0402": 0.6, "0603": 0.9}
NODE_MIN = 0.4


def ladder_length(steps, sizes):
    """Length (mm) of a ladder along its row; sizes maps element name -> '0402' / '0603'."""
    total = 0.0
    node = 0.0                   # the widest shunt pad waiting at the current node
    node_parts = []
    nseries = 0
    for st in steps:
        kind, names = st[0], st[1:]
        if kind in ("S", "T"):
            if nseries:
                total += max(NODE_MIN, node)
            total += max(SER_LEN[sizes[n]] for n in names)
            node = 0.0
            nseries += 1
        else:                    # P, PS, PP: at the node after the last series step; parts at one node alternate
            node_parts = (node_parts if node else []) + [SH_W[sizes[n]] for n in (names if kind == "PP" else names[:1])]
            node = max(node_parts) * math.ceil(len(node_parts) / 2)    # sides; a third part needs another width
    total += node                # a shunt arm after the last series part
    return total


# =====================================================================================================================
# 4. Ladders: steps, parts, models, stock
# =====================================================================================================================
# A ladder is a list of steps from SW1's side to SW2's:
#   ("S", X)        X in series
#   ("P", X)        X from the line to ground
#   ("PS", L, C)    a shunt arm: L and C in series to ground, the inductor on the line side
#   ("T", L, C)     a trap: L and C in parallel, in series with the line
#   ("PP", L, C)    a shunt tank: L and C in parallel from the line to ground, each through its own via
#   ("PCT", Cc, L, C)  a tapped shunt resonator (new kind): a coupling capacitor Cc from the line to a parallel L-C
#                   tank whose two parts share one ground pad and via.  It has a transmission zero where the tank,
#                   inductive below its own resonance, cancels Cc: f_z = 1 / (2 pi sqrt(L (C + Cc))).  Near f_z it
#                   acts as a series resonator of high reactance slope (150-250 ohm), as a narrow stop band inside
#                   a wide pass band needs, while its capacitors stay at 1-3 pF; a plain series L-C of that slope
#                   needs 0.5 pF, whose +-0.05 pF would move the zero +-5 %
# Every node after a series step (S or T) carries C_NODE of pads; every part to ground reaches it through L_VIA.
FAM_SIZE = {"C0402": "0402", "LQW15AN": "0402", "LQW18AN": "0603", "LQW18CN": "0603"}


def part_model(name, fam, dcr=None):
    if name[0] == "C":
        return lambda v: rp.Capacitor(v)
    return lambda v, fam=fam, dcr=dcr: lb.inductor(v, fam, dcr)


def ladder_abcd(f, steps, vals, models, scales=None, c_node=C_NODE, l_via=L_VIA, jitter=None):
    """ABCD of a ladder; vals and scales are dicts by element name, models[name](v) gives a part with .z(f).
    jitter: per-node factors on c_node (placement offset), in the order of the series steps."""
    w = 2 * np.pi * f
    jv = 1j * w * l_via
    z = {n: models[n](vals[n] * (scales.get(n, 1.0) if scales else 1.0)).z(f) for n in vals}
    mats = []
    k = [0]

    def node():
        j = jitter[k[0]] if jitter is not None and k[0] < len(jitter) else 1.0
        k[0] += 1
        return rp.shunt(1j * w * c_node * j)
    for st in steps:
        kind, a = st[0], st[1:]
        if kind == "S":
            mats += [rp.series(z[a[0]]), node()]
        elif kind == "T":
            mats += [rp.series(1.0 / (1.0 / z[a[0]] + 1.0 / z[a[1]])), node()]
        elif kind == "P":
            mats.append(rp.shunt(1.0 / (z[a[0]] + jv)))
        elif kind == "PS":
            mats.append(rp.shunt(1.0 / (z[a[0]] + z[a[1]] + jv)))
        elif kind == "PP":
            mats.append(rp.shunt(1.0 / (z[a[0]] + jv) + 1.0 / (z[a[1]] + jv)))
        elif kind == "PCT":
            mats.append(rp.shunt(1.0 / (z[a[0]] + 1.0 / (1.0 / z[a[1]] + 1.0 / z[a[2]]) + jv)))
        else:
            raise ValueError(kind)
    return rp.cascade(*mats)


def names_of(steps):
    out = []
    for st in steps:
        out += list(st[1:])
    return out


G_ONLY = set()       # (band, element) pairs that may use +-2 % (G) inductors only: the GNSS arms' tanks
# --tight (Jason, 2026-11-22: "parts with reasonably tight tolerances"): capacitors at +-0.05 pF (W) below 10 pF and
# +-1 % (F) from 10 pF; LQW15AN/LQW18AN inductors at +-2 % (G) or +-0.1 nH (B); LQW18CN has J (+-5 %) only
TIGHT = [False]


def _tight_ok(name, c):
    if not TIGHT[0]:
        return True
    if name[0] == "C":
        return c["tol"] == "W" if c["value"] < 10e-12 else c["tol"] == "F"
    if c["fam"] == "LQW18CN":
        return True
    return c["tol"] in ("G", "B")


def candidates(name, fam, band=None):
    st = lb.stocked_lb()
    if name[0] == "C":
        c = [e for e in st if e["kind"] == "C" and e["fam"] in ("GJM1555C1H", "GRM1555C1H")]
    else:
        c = [e for e in st if e["kind"] == "L" and e["fam"] == fam]
        if (band, name) in G_ONLY:
            c = [e for e in c if e["tol"] == "G"]
    if band != "any":
        c = [e for e in c if _tight_ok(name, e)]
    return [e for e in c if e["stock"] >= MIN_STOCK]


def snap_one(name, fam, v, band=None):
    cands = candidates(name, fam, band)
    best = min(cands, key=lambda c: abs(math.log(c["value"] / v)))
    same = [c for c in cands if abs(c["value"] - best["value"]) < 1e-15]
    pick = min(same, key=lambda c: (hb.tol_of(name[0], c["value"], c["tol"]), -c["stock"]))
    return dict(name=name, value=pick["value"], tol=pick["tol"], tol_rel=hb.tol_of(name[0], pick["value"], pick["tol"]),
                mpn=pick["mpn"], lcsc=pick["lcsc"], stock=pick["stock"], family=pick["fam"],
                package=FAM_SIZE[fam] if name[0] == "L" else "0402", dcr=pick["dcr"])


def stocked_values(name, fam, band=None):
    return sorted(set(c["value"] for c in candidates(name, fam, band)))


# =====================================================================================================================
# 5. A path: SW1, jog, fill, ladder, fill, jog, SW2, the stubs
# =====================================================================================================================
def s_to_abcd(s11, s12, s21, s22, z0=50.0):
    a = ((1 + s11) * (1 - s22) + s12 * s21) / (2 * s21)
    b = z0 * ((1 + s11) * (1 + s22) - s12 * s21) / (2 * s21)
    c = ((1 - s11) * (1 - s22) - s12 * s21) / (2 * s21 * z0)
    d = ((1 - s11) * (1 + s22) + s12 * s21) / (2 * s21)
    return np.array([[a, b], [c, d]])


_SW2P = {}


def sw_on_abcd(f, port, p=None, side=1, temp=T_ZONE):
    """The selected path of one switch as a 2-port (its other ports in their own 50 ohm), pads included.
    side 1: RFC -> port (SW1); side 2: port -> RFC (SW2)."""
    p = p or SW
    key = (tuple(sorted(p.items())), port, side, temp, len(f), float(f[0]), float(f[-1]))
    if key not in _SW2P:
        if len(_SW2P) > 256:
            _SW2P.clear()
        S = sw_s5(f, port, p, temp)
        i, j = (0, port) if side == 1 else (port, 0)
        w = 2 * np.pi * f
        pad = rp.shunt(1j * w * C_PAD_SW)
        _SW2P[key] = rp.cascade(pad, s_to_abcd(S[:, i, i], S[:, i, j], S[:, j, i], S[:, j, j]), pad)
    return _SW2P[key]


def row_lines(band, d, lad_len):
    """(before, after) the ladder in mm of line: jog + bend + half the fill, each side."""
    v = vertical_mm(band, d)
    fill = v - lad_len
    if fill < 2 * BEND_MM - 1e-9:
        raise ValueError("%s: a %.1f mm ladder does not fit a %.1f mm row" % (band, lad_len, v))
    each = jog_mm(band) + fill / 2
    return each, each


def path_abcd(f, band, lad, d, lad_len, sw1=None, sw2=None, er_scale=1.0, stubs=True, temp=T_ZONE, sec=None):
    """Balun pin 1 -> SW1 (RFC to the band's port) -> its row -> SW2 -> the stub section, as one ABCD."""
    a, b = row_lines(band, d, lad_len)
    return rp.cascade(cpwg(f, LINE_BALUN_SW1_MM, er_scale), sw_on_abcd(f, ROWS[band][1], sw1, 1, temp),
                      cpwg(f, a, er_scale), lad, cpwg(f, b, er_scale), sw_on_abcd(f, ROWS[band][2], sw2, 2, temp),
                      tail_abcd(f, er_scale, sec, stubs))


def bank_abcd(f, sel, ladders, d, lens, sw1=None, sw2=None, er_scale=1.0, temp=T_ZONE, drop=(), sec=None):
    """The whole bank with band `sel` selected: both switches as 5-ports, every row between them (the bands in
    `drop` left off, their switch ports open), then the stubs.  ladders and lens are dicts by band."""
    sw1 = sw1 or SW
    sw2 = sw2 or SW
    w = 2 * np.pi * f
    nf = len(f)
    Y = np.zeros((nf, 10, 10), complex)
    s1 = lb.s_to_y(sw_s5(f, ROWS[sel][1], sw1, temp))
    s2 = lb.s_to_y(sw_s5(f, ROWS[sel][2], sw2, temp))
    Y[:, :5, :5] += s1
    Y[:, 5:, 5:] += s2
    for k in range(1, 5):
        Y[:, k, k] += 1j * w * C_PAD_SW
        Y[:, 5 + k, 5 + k] += 1j * w * C_PAD_SW
    Y[:, 0, 0] += 1j * w * C_PAD_SW
    Y[:, 5, 5] += 1j * w * C_PAD_SW
    for band, lad in ladders.items():
        if band in drop:
            continue
        a, b = row_lines(band, d, lens[band])
        y2 = lb.abcd_to_y(rp.cascade(cpwg(f, a, er_scale), lad, cpwg(f, b, er_scale)))
        i, j = ROWS[band][1], 5 + ROWS[band][2]
        Y[:, i, i] += y2[:, 0, 0]
        Y[:, i, j] += y2[:, 0, 1]
        Y[:, j, i] += y2[:, 1, 0]
        Y[:, j, j] += y2[:, 1, 1]
    m = lb.y_to_abcd(lb._reduce(Y, [0, 5]))
    return rp.cascade(cpwg(f, LINE_BALUN_SW1_MM, er_scale), m, tail_abcd(f, er_scale, sec))


# =====================================================================================================================
# 6. Fitting
# =====================================================================================================================
# A band's fit masks are (lo, hi, kind, target dB, weight):
#   "pass"  |S21| >= target                   "stop"  |S21| <= target
#   "rl"    input return loss >= target        "stopc" a stop band also held at the tolerance corners (below)
# The corners are boards at the edges of the parts' tolerances: every part at the high end of the tightest
# tolerance stocked at its value (tol_guess), with the vias x1.5 and pads x1.3 (every resonance low), and the
# opposite (every resonance high).  They are what moves a narrow stop band, so the GNSS stop band and the elliptic
# skirts are fitted at them, 4 dB less deep than at nominal.  Using each value's own tolerance keeps the fit away
# from values that exist only loosely toleranced (an inductor under 2.2 nH is +-0.1 nH, not +-2 %).
CORNERS_FIT = [(+1, 1.3, 1.5), (-1, 0.7, 0.7)]     # (direction, pads, vias)
G_FROM = {"LQW15AN": 2.2e-9, "LQW18AN": 3.9e-9}    # the smallest value with a +-2 % (G) code in stock


def tol_guess(name, fam, v):
    if name[0] == "L":
        if fam == "LQW18CN":
            return 0.05
        return 0.02 if v >= G_FROM.get(fam, 2.2e-9) else 0.1e-9 / v
    if v < 10e-12:
        return 0.05e-12 / v
    return 0.02 if v < 47e-12 else 0.05


_STOL = {}


def stock_tol(name, fam, v):
    """The tightest tolerance stocked (>= MIN_STOCK) at exactly this value, as a fraction; tol_guess if none."""
    key = (name[0], fam, round(v * 1e15))
    if key not in _STOL:
        ts = [hb.tol_of(name[0], c["value"], c["tol"]) for c in candidates(name, fam, "any") if abs(c["value"] / v - 1) < 1e-6]
        _STOL[key] = min(ts) if ts else tol_guess(name, fam, v)
    return _STOL[key]


def corner_scales(B, vals, direction, exact=False):
    t = stock_tol if exact else tol_guess
    return {n: 1 + direction * t(n, B["fam"][n], v) for n, v in vals.items()}


def band_eval(f, B, vals, models, scales=None, c_node=C_NODE, l_via=L_VIA, sw1=None, sw2=None, er_scale=1.0,
              temp=T_ZONE, d=None, stubs=True, sec=None):
    lad = ladder_abcd(f, B["steps"], vals, models, scales, c_node, l_via)
    m = path_abcd(f, B["band"], lad, d or B["d"], B["len"], sw1, sw2, er_scale, stubs, temp, sec)
    s11, s21, _, s22 = rp.s_params(m)
    return s11, s21, s22


_BASE = {}


def base_db(B, f, d=None):
    """|S21| (dB) of the band's path with its row all 50 ohm line and no stubs: the switches' and the lines' own
    loss, which no ladder can undo.  The stubs' 3.7 pF is left out on purpose: filters.py's ladder absorbed it as
    its last shunt capacitor, and each ladder here is asked to absorb as much of it as it can through SW2."""
    d = d or B["d"]
    key = (B["band"], d, len(f), float(f[0]), float(f[-1]))
    if key not in _BASE:
        one = rp.cascade(rp.series(np.zeros(len(f), complex)))
        _BASE[key] = rp.db(rp.s_params(path_abcd(f, B["band"], one, d, 0.0, stubs=False))[1])
    return _BASE[key]


def residuals(logv, B, f, models, names, exact_tol=False):
    """Pass masks ("pass") are on the ladder's own loss: |S21| over the same path with its row all line
    (base_db), so that the switches' and lines' fixed loss does not crowd out the stop bands; "rlo" is the output
    return loss (at the stubs' far side)."""
    vals = dict(zip(names, np.exp(logv)))
    s11, s21, s22 = band_eval(f, B, vals, models)
    g = rp.db(s21)
    own = g - base_db(B, f)
    rl = -rp.db(s11)
    rlo = -rp.db(s22)
    r = []
    for lo, hi, kind, t, wt in B["fit"]:
        sel = (f >= lo) & (f <= hi)
        if kind == "pass":
            r.append(np.minimum(own[sel] - t, 0) * wt)
        elif kind == "rl":
            r.append(np.minimum(rl[sel] - t, 0) * wt)
        elif kind == "rlo":
            r.append(np.minimum(rlo[sel] - t, 0) * wt)
        else:
            r.append(np.maximum(g[sel] - t, 0) * wt)
    if any(m[2] == "stopc" for m in B["fit"]):
        for direction, cn, lv in CORNERS_FIT:
            sc = corner_scales(B, vals, direction, exact_tol)
            sec = dict(scales={e["name"]: 1 + direction * e["tol_rel"] for e in STUB_PARTS}, pad=cn)
            gc = rp.db(band_eval(f, B, vals, models, sc, C_NODE * cn, L_VIA * lv, sec=sec)[1])
            for lo, hi, kind, t, wt in B["fit"]:
                if kind == "stopc":
                    sel = (f >= lo) & (f <= hi)
                    r.append(np.maximum(gc[sel] - (t + 4.0), 0) * wt * 0.8)
    return np.concatenate(r)


def models_for(B, fitted=None):
    dcr = {e["name"]: e.get("dcr") for e in fitted} if fitted else {}
    return {n: part_model(n, B["fam"][n], dcr.get(n)) for n in names_of(B["steps"])}


def fit_continuous(B, start, restarts=4, seed=3, spread=0.15, max_nfev=1500):
    names = names_of(B["steps"])
    lo = np.log([B["bounds"][n][0] for n in names])
    hi = np.log([B["bounds"][n][1] for n in names])
    models = models_for(B)
    f = B["f_opt"]
    rng = np.random.default_rng(seed)
    x0 = np.clip(np.log([start[n] for n in names]), lo + 1e-3, hi - 1e-3)
    best = None
    for k in range(restarts + 1):
        xs = np.clip(x0 + (rng.normal(0, spread, len(x0)) if k else 0), lo + 1e-3, hi - 1e-3)
        r = optimize.least_squares(residuals, xs, bounds=(lo, hi), args=(B, f, models, names), max_nfev=max_nfev)
        c = float(np.sum(r.fun ** 2))
        if best is None or c < best[0]:
            best = (c, np.exp(r.x))
    return dict(zip(names, best[1])), best[0]


def snap(B, vals):
    return [snap_one(n, B["fam"][n], vals[n], B["band"]) for n in names_of(B["steps"])]


def refine(B, fitted, rounds=3, reach=3):
    """Coordinate search over each element's neighbouring stocked values (filters.refine_discrete's method)."""
    names = names_of(B["steps"])
    f = B["f_opt"]
    vals = {e["name"]: e["value"] for e in fitted}

    def cost(v):
        fit = snap(B, v)
        return float(np.sum(residuals(np.log([v[n] for n in names]), B, f, models_for(B, fit), names, True) ** 2))
    best = cost(vals)
    for _ in range(rounds):
        improved = False
        for n in names:
            lo, hi = B["bounds"][n]
            vs = [x for x in stocked_values(n, B["fam"][n], B["band"]) if lo / 1.05 <= x <= hi * 1.05]
            j = int(np.argmin([abs(math.log(x / vals[n])) for x in vs]))
            for k in range(max(0, j - reach), min(len(vs), j + reach + 1)):
                t = dict(vals)
                t[n] = vs[k]
                c = cost(t)
                if c < best - 1e-9:
                    best, vals, improved = c, t, True
        if not improved:
            break
    return snap(B, vals), best


# =====================================================================================================================
# 7. The four bands
# =====================================================================================================================
def _f_sub(lo, hi, every=1, extra=()):
    sel = (F >= lo) & (F <= hi)
    return np.unique(np.concatenate([F[sel][::every], np.asarray(extra, float)]))


def _start_from(path):
    d = json.load(open(path))
    return {e["name"]: e["value"] for e in d["fitted"]}


# ---- high band: filters.py's ladder and masks, refitted from the PE4259 version (build/filter_hb_switched.json) ----
HB = dict(
    band="hband", title="high band, 300-1500 MHz",
    steps=[("S", "C1"), ("P", "L2"), ("S", "C3"), ("P", "L4"), ("S", "C5"), ("P", "C6"), ("T", "L7", "C7"), ("P", "C8"),
           ("T", "L9", "C9"), ("P", "C10"), ("T", "L11", "C11"), ("P", "C12")],
    fam={n: ("LQW15AN" if n[0] == "L" else "C0402") for n in hb.NAMES},
    bounds={n: ((1.0e-12, 47e-12) if n[0] == "C" else (2.2e-9, 47e-9)) for n in hb.NAMES},
    start_file=os.path.join(BUILD, "filter_hb_switched.json"),
    fit=[(lo, hi, kind, (t - 0.6 if (kind == "pass" and lo < 1.4e9) else t), 3.0 if kind == "pass" else 1.0)
         for (lo, hi), kind, t in hb.masks()]
        + [(320e6, 1450e6, "rl", 10.0, 0.5), (1450e6, 1500e6, "rl", 10.0, 0.5), (320e6, 1500e6, "rlo", 8.0, 0.3)],
    report=[((320e6, 1450e6), "pass", -1.0), ((1450e6, 1500e6), "pass", -3.0), ((300e6, 1500e6), "pass", None),
            ((hb.L1 - 12e6, hb.L1 + 12e6), "stop", -15.0), ((GNSS[0], GNSS[1]), "stop", None),
            ((2.5e9, 3.7e9), "stop", -50.0), ((4.3e9, 5.7e9), "stop", -50.0), ((6.5e9, 8.0e9), "stop", -30.0),
            ((50e6, 200e6), "stop", -20.0)],
    rl=[(320e6, 1480e6, 10.0)],
    inband=(300e6, 1500e6), mean_band=(320e6, 1480e6),
)
HB["f_opt"] = _f_sub(50e6, 8e9, 2)

# ---- low band: filters_lb.py's ladder and masks, refitted from build/filter_lb_design.json -------------------------
LB = dict(
    band="lowband", title="low band, 10-250 MHz",
    steps=[tuple(s) for s in lb.LB_LADDER],
    fam={n: ("C0402" if lb.LB_FAM[n] in ("C0402", "GRM1555C1H") else lb.LB_FAM[n]) for n in lb.LB_NAMES},
    bounds=dict(lb.LB_BOUNDS),
    start_file=os.path.join(BUILD, "filter_lb_design.json"),
    fit=[(10e6, 240e6, "pass", -0.75, 3.0), (240e6, 250e6, "pass", -1.9, 3.0), (10e6, 250e6, "rl", 12.0, 0.5),
         (10e6, 250e6, "rlo", 10.0, 0.3),
         (0.5e6, 1.7e6, "stop", -45.0, 1.0), (1.7e6, 3.0e6, "stop", -35.0, 1.0),
         (290e6, 3.0e9, "stopc", -48.0, 2.0), (3.0e9, 8.0e9, "stop", -30.0, 0.3)],
    report=[((10e6, 250e6), "pass", None), ((10e6, 11e6), "pass", None), ((240e6, 250e6), "pass", None),
            ((0.5e6, 1.7e6), "stop", -30.0), ((1.7e6, 3.0e6), "stop", None), ((3.0e6, 5.0e6), "stop", None),
            ((290e6, 300e6), "stop", -40.0), ((290e6, 3.0e9), "stop", -40.0), ((300e6, 1.5e9), "stop", -40.0),
            ((3.0e9, 8.0e9), "stop", None)],
    rl=[(10e6, 250e6, None)],
    inband=(10e6, 250e6), mean_band=(10e6, 250e6),
)
LB["f_opt"] = np.concatenate([F[(F >= 0.5e6) & (F <= 400e6)][::2], F[F > 400e6][::4]])


# =====================================================================================================================
# 8. Checking a fitted bank: masks, Monte Carlo, temperature, what each row does to the others
# =====================================================================================================================
def ladders_of(bands, fitted, f, scales=None, c_node=C_NODE, l_via=L_VIA, jitter=None):
    out = {}
    for b, B in bands.items():
        vals = {e["name"]: e["value"] for e in fitted[b]}
        out[b] = ladder_abcd(f, B["steps"], vals, models_for(B, fitted[b]), scales[b] if scales else None, c_node, l_via,
                             jitter[b] if jitter else None)
    return out


def n_nodes(B):
    return sum(1 for st in B["steps"] if st[0] in ("S", "T"))


def draw_board(rng, bands):
    """One board: the board-wide parameters, the pads (board-wide x 1/thickness, and per node), the vias."""
    b = vary_board(rng)
    cn = C_NODE * b["pad_board"] / b["h_scale"]
    lv = L_VIA * b["via"]
    jit = {k: rng.uniform(BOARD["pad_node"]["lo"], BOARD["pad_node"]["hi"], n_nodes(B)) for k, B in bands.items()}
    return b, cn, lv, jit


def mask_key(lo, hi, kind):
    return "%s %g-%g MHz" % (kind, lo / 1e6, hi / 1e6)


def report_masks(B, s11, s21, s22, f=None):
    f = F if f is None else f
    g = rp.db(s21)
    res = {}
    for (lo, hi), kind, _ in B["report"]:
        sel = (f >= lo) & (f <= hi)
        res[mask_key(lo, hi, kind)] = float(g[sel].min() if kind == "pass" else g[sel].max())
    for lo, hi, _ in B["rl"]:
        sel = (f >= lo) & (f <= hi)
        res["return loss %g-%g MHz" % (lo / 1e6, hi / 1e6)] = float(-rp.db(s11[sel]).max())
        res["output return loss %g-%g MHz" % (lo / 1e6, hi / 1e6)] = float(-rp.db(s22[sel]).max())
    for fm in B.get("points", []):
        res["at %g MHz" % fm] = float(np.interp(fm * 1e6, f, g))
    return res


def is_low_better(key):
    return key.startswith("pass") or "return loss" in key


def monte_carlo(bands, fitted, d, lens, n=400, seed=1):
    """n boards.  Each varies every part within its tolerance (uniform), the board (BOARD: er, thickness, loss, the
    correlated etch, copper, mask, pads board-wide and per node, vias; draw_board), and each switch (vary_sw); all four
    rows are on the board, each with its own
    tolerances, and so does the stub section's inductors; each band is selected in turn.  Returns, per band, the worst of each mask over the boards and the
    spread of |S21| at the band's report points."""
    rng = np.random.default_rng(seed)
    worst = {b: {} for b in bands}
    pts = {b: [] for b in bands}
    for _ in range(n):
        er, cn, lv, jit = draw_board(rng, bands)
        sc = {b: {e["name"]: 1 + rng.uniform(-1, 1) * e["tol_rel"] for e in fitted[b]} for b in bands}
        sw1, sw2 = vary_sw(rng), vary_sw(rng)
        sec = vary_section(rng, cn / C_NODE)
        lads = ladders_of(bands, fitted, F, sc, cn, lv, jit)
        for b, B in bands.items():
            s11, s21, _, s22 = rp.s_params(bank_abcd(F, b, lads, d, lens, sw1, sw2, er, sec=sec))
            r = report_masks(B, s11, s21, s22)
            for k, v in r.items():
                if k.startswith("at "):
                    continue
                worst[b][k] = min(worst[b].get(k, 1e9), v) if is_low_better(k) else max(worst[b].get(k, -1e9), v)
            pts[b].append([r[k] for k in r if k.startswith("at ")])
    spread = {}
    for b, B in bands.items():
        if B.get("points"):
            a = np.array(pts[b])
            spread[b] = {("at %g MHz" % fm): [float(a[:, i].min()), float(np.median(a[:, i])), float(a[:, i].max())]
                         for i, fm in enumerate(B["points"])}
    return worst, spread


SW_IL_TC_DB = float(np.mean((IL_85 - IL_25)[SW_F <= 2.0]) / 60.0)    # one ADRF5040's insertion loss per C, below 2 GHz


def temperature(B, fitted, d, lens_b, dT=1.0):
    """Phase and amplitude of S21 across the band for dT of every part (filters.py's TC, worst signs), and the two
    switches' own change (their data sheet's 25 to 85 C curves)."""
    vals = {e["name"]: e["value"] for e in fitted}
    models = models_for(B, fitted)
    sc = {n: 1 + hb.TC[n[0]] * dT for n in vals}
    sel = (F >= B["mean_band"][0]) & (F <= B["mean_band"][1])
    lad0 = ladder_abcd(F, B["steps"], vals, models)
    lad1 = ladder_abcd(F, B["steps"], vals, models, sc)
    a = rp.s_params(path_abcd(F, B["band"], lad0, d, lens_b))[1]
    b = rp.s_params(path_abcd(F, B["band"], lad1, d, lens_b))[1]
    c = rp.s_params(path_abcd(F, B["band"], lad0, d, lens_b, temp=T_ZONE + dT))[1]
    keep = sel & (np.abs(a) > 10 ** (-6 / 20))                 # the pass band, not the stop bands inside it
    return dict(parts_dphi_deg=float(np.abs(np.degrees(np.angle(b[keep] / a[keep]))).max()),
                parts_damp_db=float(np.abs(rp.db(b[keep]) - rp.db(a[keep])).max()),
                switches_damp_db=float(np.abs(rp.db(c[keep]) - rp.db(a[keep])).max()),
                switches_dphi_deg=float(np.abs(np.degrees(np.angle(c[keep] / a[keep]))).max()))


def interaction(bands, fitted, d, lens, iso_extra_db=0.0):
    """For each band: the bank with the other three rows minus the bank with them left off (their switch ports
    open).  'ripple' is the largest change in the band's pass band; 'other paths' is |S21 with - S21 without|."""
    lads = ladders_of(bands, fitted, F)
    p = dict(SW, iso_db=iso_extra_db)
    out = {}
    for b, B in bands.items():
        a = rp.s_params(bank_abcd(F, b, lads, d, lens, p, p))[1]
        c = rp.s_params(bank_abcd(F, b, lads, d, lens, p, p, drop=[x for x in bands if x != b]))[1]
        sel = (F >= B["mean_band"][0]) & (F <= B["mean_band"][1]) & (np.abs(c) > 10 ** (-6 / 20))
        other = rp.db(a - c)
        out[b] = dict(ripple_db=float(np.abs(rp.db(a[sel]) - rp.db(c[sel])).max()),
                      ripple_deg=float(np.abs(np.degrees(np.angle(a[sel] / c[sel]))).max()),
                      other_paths_max_db=float(other.max()),
                      other_paths_max_at_mhz=float(F[np.argmax(other)] / 1e6),
                      other_paths_db=other)
    return out


# =====================================================================================================================
# 9. Levels at the jack (budget.py section 3, each band's own pattern and its path through the bank)
# =====================================================================================================================
PATTERNS = {"hband": os.path.join(HERE, "designed_6000.txt"), "lowband": os.path.join(BUILD, "pattern_lb_6000.txt"),
            "lband": os.path.join(BUILD, "pattern_lband_6000.txt"), "broad": os.path.join(BUILD, "pattern_broad_6000.txt")}


def design_pattern(band, path, inband, passes=30):
    """A 6000-bit pattern for a new band by onebit_spectra.design(): flat across `inband`, with its own notch over
    the GNSS stop band (1559-1610 MHz, as two 26 MHz-wide notches)."""
    import onebit_spectra as ob
    keep = (ob.F_LO, ob.F_HI, dict(ob.GPS), ob.NOTCH_HALF)
    try:
        ob.F_LO, ob.F_HI = inband
        ob.GPS = {"GNSS-a": 1572.0e6, "GNSS-b": 1597.0e6}
        ob.NOTCH_HALF = 13.0e6
        x = ob.design(n=6000, seed=1, passes=passes, w_notch=3.0)
    finally:
        ob.F_LO, ob.F_HI, ob.GPS, ob.NOTCH_HALF = keep
    open(path, "w").write("".join("1" if v > 0 else "0" for v in x) + "\n")
    print("designed %s's pattern into %s" % (band, path))


def pattern_lines(band, inband):
    import onebit_spectra as ob
    path = PATTERNS[band]
    if not os.path.exists(path):
        design_pattern(band, path, inband)
    bits = np.array([1.0 if c == "1" else -1.0 for c in open(path).read().split()[0]])
    f, a = ob.line_spectrum(bits)
    p = np.abs(a) ** 2
    p[1:] *= 2
    return f, p


def levels(bands, fitted, d, lens):
    """In-band power at the jack at 0 dB of attenuation, as budget.py section 3 computes it: the flip-flop's power
    into the balun (budget.py, min and typical part), the output feed's effect in the band (bias_lb.py's feed), the
    pattern's fraction in band, budget.py's balun, tap, attenuator and ESD losses, the 10 dB pad, and the bank's own
    loss: the pattern's line powers weighted by |S21|^2 of the selected path (both switches, row, stubs)."""
    import budget as Bu
    import bias_lb as bl
    stages = [(s["part"], s["damping_ohm"]) for s in json.load(open(os.path.join(BUILD, "bias_lb.json")))["stages"]]
    il_other = Bu.IL["balun"] + Bu.IL["coupler"] + Bu.IL["dsa"] + Bu.IL["esd_and_line"]
    out = {}
    for b, B in bands.items():
        lo, hi = B["inband"]
        fl, p = pattern_lines(b, (lo, hi))
        inb = (fl >= lo) & (fl <= hi)
        lads = ladders_of(bands, fitted, fl[inb])
        g2 = np.abs(rp.s_params(bank_abcd(fl[inb], b, lads, d, lens))[1]) ** 2
        frac = float(p[inb].sum())
        il_bank = float(-10 * np.log10(np.sum(p[inb] * g2) / frac))
        zf = bl.feed_z(fl[inb], stages)
        _, gb, _ = bl.node(fl[inb], zf)
        dev = float(10 * np.log10(np.sum(p[inb] * np.abs(gb / Bu.r_node) ** 2) / frac))
        o = dict(band_mhz=[lo / 1e6, hi / 1e6], frac_in_band=frac, bank_loss_db=il_bank, feed_dev_db=dev,
                 other_losses_db=il_other, pad_db=Bu.PAD_DB)
        for k in ("min", "typ"):
            jack = Bu.dbm(Bu.p_balun[k]) + dev + 10 * np.log10(frac) - il_other - il_bank - Bu.PAD_DB
            o[k] = dict(jack_dbm_dsa0=float(jack), jack_dbm_per_mhz_dsa0=float(jack - 10 * np.log10((hi - lo) / 1e6)),
                        jack_dbm_dsamax=float(jack - Bu.DSA_RANGE[1]))
        out[b] = o
    return out


# =====================================================================================================================
# 10. The plot, the JSON, main
# =====================================================================================================================
COLOURS = {"hband": "#2a78d6", "lowband": "#eb6834", "lband": "#1baf7a", "broad": "#eda100"}   # the dataviz skill's
INK, MUTED, GRID, SHADE = "#0b0b0b", "#52514e", "#e4e3df", "#f0efec"                          # reference palette


def plot(bands, fitted, d, lens, mc_env, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    lads = ladders_of(bands, fitted, F)
    s = {b: rp.db(rp.s_params(bank_abcd(F, b, lads, d, lens))[1]) for b in bands}
    fig, axes = plt.subplots(3, 1, figsize=(9.6, 11.5), gridspec_kw=dict(height_ratios=[3.2, 2.2, 2.4]))
    ax = axes[0]
    for b, B in bands.items():
        ax.semilogx(F / 1e6, s[b], color=COLOURS[b], lw=1.8, label=B["title"])
    ax.axvspan(GNSS[0] / 1e6, GNSS[1] / 1e6, color=SHADE, zorder=0)
    ax.set_xlim(0.5, 8000)
    ax.set_ylim(-110, 3)
    ax.set_ylabel("S21 (dB)", color=INK)
    ax.set_title("DroneChirp-TXR filter bank: each path through both ADRF5040s, its row and the stubs",
                 color=INK, fontsize=10.5, loc="left")
    ax.legend(loc="lower left", fontsize=8, frameon=False)
    for b, xy in (("broad", (0.55, -48)), ("lowband", (4.6, -78)), ("hband", (60, -78)), ("lband", (110, -30))):
        ax.annotate(bands[b]["title"].split(",")[0], xy, color=INK, fontsize=8)
    ax = axes[1]
    for b, B in bands.items():
        ax.semilogx(F / 1e6, s[b], color=COLOURS[b], lw=1.8)
    ax.axvspan(GNSS[0] / 1e6, GNSS[1] / 1e6, color=SHADE, zorder=0)
    ax.set_xlim(5, 3000)
    ax.set_ylim(-8, 0.5)
    ax.set_ylabel("S21 (dB), pass bands", color=INK)
    ax = axes[2]
    sel = (F >= 1.3e9) & (F <= 2.1e9)
    for b in ("lband", "broad"):
        ax.plot(F[sel] / 1e6, s[b][sel], color=COLOURS[b], lw=1.8, label=bands[b]["title"] + ", nominal")
        if b in mc_env:
            lo, hi = mc_env[b]
            ax.fill_between(F[sel] / 1e6, lo[sel], hi[sel], color=COLOURS[b], alpha=0.12, lw=0,
                            label="%s, Monte Carlo range (400 boards)" % bands[b]["title"].split(",")[0])
    ax.axvspan(GNSS[0] / 1e6, GNSS[1] / 1e6, color=SHADE, zorder=0)
    ax.plot([GNSS[0] / 1e6, GNSS[1] / 1e6], [-25, -25], color=INK, lw=1.0)
    ax.annotate("GNSS 1559-1610 MHz: 25 dB asked", (GNSS[1] / 1e6 + 8, -27), color=INK, fontsize=8)
    ax.set_xlim(1300, 2100)
    ax.set_ylim(-70, 1)
    ax.set_xlabel("frequency (MHz)", color=INK)
    ax.set_ylabel("S21 (dB), GNSS stop band", color=INK)
    ax.legend(loc="lower left", fontsize=7.5, frameon=False)
    for a in axes:
        a.grid(True, which="both", color=GRID, lw=0.6)
        a.tick_params(colors=MUTED)
        for sp in a.spines.values():
            sp.set_color(GRID)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    print("plot: %s" % path)


def mc_envelope(bands, fitted, d, lens, which=("lband", "broad"), n=400, seed=1):
    """|S21| range over the same boards as monte_carlo(), for the plot."""
    rng = np.random.default_rng(seed)
    env = {b: [np.full(len(F), 1e9), np.full(len(F), -1e9)] for b in which}
    for _ in range(n):
        er, cn, lv, jit = draw_board(rng, bands)
        sc = {b: {e["name"]: 1 + rng.uniform(-1, 1) * e["tol_rel"] for e in fitted[b]} for b in bands}
        sw1, sw2 = vary_sw(rng), vary_sw(rng)
        sec = vary_section(rng, cn / C_NODE)
        lads = ladders_of(bands, fitted, F, sc, cn, lv, jit)
        for b in which:
            g = rp.db(rp.s_params(bank_abcd(F, b, lads, d, lens, sw1, sw2, er, sec=sec))[1])
            env[b][0] = np.minimum(env[b][0], g)
            env[b][1] = np.maximum(env[b][1], g)
    return env


def stubs_check():
    """The stubs alone between 50 ohm: as drawn before (filters.py's, 2.0 mm of line between, 1.5 mm from SW2), and
    as the stub section (1.0 mm from SW2, then LS1-LS5), nominal and over 400 boards (the board's variation, BOARD, and
    the inductors' tolerances); and the section with the stubs retuned (STUB_F_RETUNED, not adopted)."""
    f = np.concatenate([np.array([0.5, 1.0, 1.5, 1.875, 2.5, 3.0, 3.7]) * 1e9, np.linspace(4.3e9, 8e9, 186)])
    pts = ["%g GHz" % (x / 1e9) for x in f[:7]]

    def summary(m):
        s11, s21, _, s22 = rp.s_params(m)
        g = rp.db(s21)
        return dict(s21_db=dict(zip(pts, map(float, g[:7]))), s11_db=dict(zip(pts, map(float, rp.db(s11)[:7]))),
                    s22_db=dict(zip(pts, map(float, rp.db(s22)[:7]))), worst_4p3_8_ghz_db=float(g[7:].max()),
                    worst_4p3_5p7_ghz_db=float(g[7:][f[7:] <= 5.7e9].max()), worst_6p5_8_ghz_db=float(g[7:][f[7:] >= 6.5e9].max()))
    out = {"as drawn before": summary(rp.cascade(cpwg(f, 1.5), *hb.stubs(f))),
           "stub section": summary(tail_abcd(f)),
           "stub section, stubs retuned to %s GHz (not adopted)" % "/".join("%.2f" % (x / 1e9) for x in STUB_F_RETUNED):
               summary(rp.cascade(cpwg(f, LINE_SW2_LS1_MM), stub_section(f, stub_f=STUB_F_RETUNED)))}
    rng = np.random.default_rng(3)
    worst = None
    for _ in range(400):
        b = vary_board(rng)
        r = summary(tail_abcd(f, b, vary_section(rng, b["pad_board"] / b["h_scale"])))
        if worst is None:
            worst = r
            continue
        for k in r:
            if isinstance(r[k], dict):        # S21 below 3 GHz: the lowest; everything else (S11, S22, stop): the highest
                worst[k] = {p: (min if (k == "s21_db" and float(p.split()[0]) < 3) else max)(worst[k][p], r[k][p]) for p in r[k]}
            else:
                worst[k] = max(worst[k], r[k])
    out["stub section, worst of 400 boards"] = worst
    return out


def strip(fitted):
    keys = ["name", "value", "tol", "tol_rel", "mpn", "lcsc", "stock", "package", "family", "dcr"]
    return [{k: e[k] for k in keys if k in e} for e in fitted]


# ---- L band (new): a 7th-order elliptic high-pass (zeros near 330-500 MHz), then a 7th-order elliptic low-pass whose
# three shunt nodes each also carry a tapped GNSS arm (PCT).  The low-pass's series inductors and capacitive nodes
# act as the quarter-wave inverters between the GNSS arms at 1.58 GHz.  The blocks were first fitted alone between
# 50 ohm (sim/FILTER_BANK.md section 5); the starting values are the final joint fit through the bank (three
# arms beat four here: 27.8 against 27.0 dB at the 200-board worst, for six parts fewer).
LBAND_UPPER = [("S", "L8"), ("PS", "L9", "C9"), ("PCT", "C10a", "L10", "C10b"), ("S", "L11"), ("PS", "L12", "C12"),
               ("PCT", "C13a", "L13", "C13b"), ("S", "L14"), ("PS", "L15", "C15"), ("PCT", "C16a", "L16", "C16b"),
               ("S", "L17")]
LBAND = dict(
    band="lband", title="L band, 650-1950 MHz",
    steps=[("S", "C1"), ("PS", "L2", "C2"), ("S", "C3"), ("PS", "L4", "C4"), ("S", "C5"), ("PS", "L6", "C6"),
           ("S", "C7")] + LBAND_UPPER,
    start=dict(C1=46.86e-12, L2=25.95e-9, C2=3.841e-12, C3=4.835e-12, L4=8.684e-9, C4=33.53e-12, C5=4.021e-12,
               L6=18.71e-9, C6=7.044e-12, C7=33.41e-12, L8=4.015e-9, L9=1.51e-9, C9=1.014e-12, C10a=0.9649e-12,
               L10=2.381e-9, C10b=2.62e-12, L11=6.143e-9, L12=2.313e-9, C12=0.7498e-12, C13a=1.163e-12, L13=2.219e-9,
               C13b=3.184e-12, L14=5.28e-9, L15=3.448e-9, C15=0.9106e-12, C16a=1.218e-12, L16=2.2e-9, C16b=2.979e-12,
               L17=2.01e-9),
    fit=[(650e6, 700e6, "pass", -1.5, 3.0), (700e6, 1400e6, "pass", -1.0, 3.0), (1750e6, 1950e6, "pass", -1.5, 3.0),
         (650e6, 1450e6, "rl", 12.0, 0.5), (1750e6, 1950e6, "rl", 11.0, 0.5),
         (650e6, 1450e6, "rlo", 9.0, 0.3), (1750e6, 1950e6, "rlo", 9.0, 0.3),
         (1400e6, 1480e6, "pass", -3.0, 0.7), (1700e6, 1750e6, "pass", -3.0, 0.7),
         (GNSS[0], GNSS[1], "stopc", -35.0, 2.5),
         (2.5e9, 3.7e9, "stopc", -48.0, 2.0), (3.7e9, 4.4e9, "stop", -30.0, 0.3),
         (300e6, 500e6, "stopc", -38.0, 3.0), (10e6, 300e6, "stop", -36.0, 1.0)],
    report=[((650e6, 1450e6), "pass", None), ((1750e6, 1950e6), "pass", None), ((650e6, 700e6), "pass", None),
            ((GNSS[0], GNSS[1]), "stop", -25.0), ((2.5e9, 3.7e9), "stop", -40.0), ((400e6, 500e6), "stop", -30.0),
            ((0.5e6, 500e6), "stop", -30.0), ((3.7e9, 4.3e9), "stop", None), ((4.3e9, 8.0e9), "stop", None)],
    rl=[(650e6, 1450e6, None), (1750e6, 1950e6, None)],
    points=[1000, 1400, 1450, 1500, 1530, 1550, 1559, 1585, 1610, 1620, 1650, 1700, 1750, 1875],
    inband=(650e6, 1950e6), mean_band=(650e6, 1950e6), mean_bands=[(650e6, 1450e6), (1750e6, 1950e6)],
)

# ---- broadband (new): a 5th-order Chebyshev high-pass of 650 nH LQW18CNs (as the low band's; its -3 dB point near
# 7 MHz), then a 9th-order elliptic low-pass with four tapped GNSS arms at its four shunt nodes (three arms left the
# 200-board worst at 24.6 dB; four give 30.0)
BROAD = dict(
    band="broad", title="broadband, 10-1875 MHz",
    steps=[("S", "C1"), ("P", "L2"), ("S", "C3"), ("P", "L4"), ("S", "C5"), ("S", "L6"), ("PS", "L7", "C7"),
           ("PCT", "C8a", "L8", "C8b"), ("S", "L9"), ("PS", "L10", "C10"), ("PCT", "C11a", "L11", "C11b"), ("S", "L12"),
           ("PS", "L13", "C13"), ("PCT", "C14a", "L14", "C14b"), ("S", "L15"), ("PS", "L16", "C16"),
           ("PCT", "C17a", "L17", "C17b"), ("S", "L18")],
    start=dict(C1=519e-12, L2=644.6e-9, C3=337.1e-12, L4=588.9e-9, C5=1299e-12, L6=4.409e-9, L7=2.126e-9,
               C7=0.8383e-12, C8a=0.8142e-12, L8=2.345e-9, C8b=2.925e-12, L9=3.165e-9, L10=4.035e-9, C10=0.5425e-12,
               C11a=0.4016e-12, L11=3.246e-9, C11b=2.165e-12, L12=4.419e-9, L13=3.215e-9, C13=0.7955e-12,
               C14a=1.283e-12, L14=2.2e-9, C14b=2.835e-12, L15=5.589e-9, L16=1.869e-9, C16=1.027e-12, C17a=1.143e-12,
               L17=2.213e-9, C17b=3.226e-12, L18=1.508e-9),
    fit=[(10e6, 12e6, "pass", -0.8, 3.0), (12e6, 1400e6, "pass", -0.8, 3.0), (1750e6, 1875e6, "pass", -1.5, 3.0),
         (10e6, 1450e6, "rl", 12.0, 0.5), (1750e6, 1875e6, "rl", 11.0, 0.5),
         (10e6, 1450e6, "rlo", 9.0, 0.3), (1750e6, 1875e6, "rlo", 9.0, 0.3),
         (1400e6, 1480e6, "pass", -3.0, 0.7), (1700e6, 1750e6, "pass", -3.0, 0.7),
         (GNSS[0], GNSS[1], "stopc", -35.0, 2.5),
         (2.5e9, 3.7e9, "stopc", -38.0, 2.0), (3.7e9, 4.4e9, "stop", -25.0, 0.3),
         (0.5e6, 1.7e6, "stop", -46.0, 1.0)],
    report=[((10e6, 1450e6), "pass", None), ((1750e6, 1875e6), "pass", None), ((10e6, 11e6), "pass", None),
            ((200e6, 1100e6), "pass", None), ((GNSS[0], GNSS[1]), "stop", -25.0), ((2.5e9, 3.7e9), "stop", -30.0),
            ((0.5e6, 1.7e6), "stop", -40.0), ((3.7e9, 4.3e9), "stop", None), ((4.3e9, 8.0e9), "stop", None)],
    rl=[(10e6, 1450e6, None), (1750e6, 1875e6, None)],
    points=[1.7, 5, 7, 10, 1000, 1400, 1450, 1500, 1530, 1550, 1559, 1585, 1610, 1620, 1650, 1700, 1750, 1875],
    inband=(10e6, 1875e6), mean_band=(10e6, 1875e6), mean_bands=[(10e6, 1450e6), (1750e6, 1875e6)],
)
HB["points"] = [300, 320, 1000, 1450, 1500, 1575.42]
HB["mean_bands"] = [(320e6, 1480e6)]
LB["points"] = [1.7, 10, 250, 290]
LB["mean_bands"] = [(10e6, 250e6)]


def _families(B):
    fam = {}
    for n in names_of(B["steps"]):
        if n[0] == "C":
            fam[n] = "C0402"
        elif B["band"] == "broad" and n in ("L2", "L4"):
            fam[n] = "LQW18CN"
        else:
            fam[n] = "LQW15AN"
    return fam


for _B in (LBAND, BROAD):
    _B["fam"] = _families(_B)
    _B["bounds"] = {n: ((0.3e-12, 47e-12) if n[0] == "C" else (1.5e-9, 82e-9)) for n in names_of(_B["steps"])}
BROAD["bounds"].update(C1=(100e-12, 2200e-12), C3=(47e-12, 2200e-12), C5=(100e-12, 2200e-12), L2=(100e-9, 650e-9),
                       L4=(100e-9, 650e-9))
LBAND["f_opt"] = np.unique(np.concatenate([F[(F >= 10e6) & (F < 1.4e9)][::3], F[(F >= 1.4e9) & (F <= 1.8e9)][::2],
                                           F[(F > 1.8e9) & (F <= 4.5e9)]]))
BROAD["f_opt"] = np.unique(np.concatenate([F[(F >= 0.5e6) & (F < 1.4e9)][::3], F[(F >= 1.4e9) & (F <= 1.8e9)][::2],
                                           F[(F > 1.8e9) & (F <= 4.5e9)]]))
BANDS = {"hband": HB, "lowband": LB, "lband": LBAND, "broad": BROAD}
for _b, _B in (("lband", LBAND), ("broad", BROAD)):
    for _st in _B["steps"]:
        if _st[0] == "PCT":
            G_ONLY.add((_b, _st[2]))


def sizes_of(B):
    return {n: (FAM_SIZE[B["fam"][n]] if n[0] == "L" else "0402") for n in names_of(B["steps"])}


def d_needed(bands):
    """The switch spacing that the longest ladder needs: its row's vertical run must hold it and BEND_MM each end."""
    need = 0.0
    for b, B in bands.items():
        l = ladder_length(B["steps"], sizes_of(B))
        need = max(need, l + 2 * BEND_MM - (2 * PIN_OFFSET if ROWS[b][3] else -2 * PIN_OFFSET))
    return need


def _fit_one(args):
    B, start, seed, spread, nfev = args
    rng = np.random.default_rng(seed)
    s = {n: v * float(np.exp(rng.normal(0, spread))) for n, v in start.items()}
    return fit_continuous(B, s, restarts=0, max_nfev=nfev)


def _refine_one(args):
    B, vals = args
    return refine(B, snap(B, vals))


def fit_bands(bands, todo, restarts, pool):
    """For every band in todo: continuous least squares from its start and from `restarts` perturbed starts, the
    best kept; then the snap to stock and the coordinate search over neighbouring stocked values.  All the bands'
    starts run at once on the pool."""
    jobs, owner = [], []
    for b in todo:
        B = bands[b]
        spread = 0.12 if "start_file" in B else 0.15
        nfev = 1500 if b in ("lband", "broad") else 800
        for k in range(restarts + 1):
            jobs.append((B, B["start"], 100 + k, spread if k else 0.0, nfev))
            owner.append(b)
    res = pool.map(_fit_one, jobs, chunksize=1) if pool else [_fit_one(j) for j in jobs]
    best = {}
    for b, r in zip(owner, res):
        if b not in best or r[1] < best[b][1]:
            best[b] = r
    ref = pool.map(_refine_one, [(bands[b], best[b][0]) for b in todo], chunksize=1) if pool \
        else [_refine_one((bands[b], best[b][0])) for b in todo]
    return {b: (best[b][0], best[b][1], r[0], r[1]) for b, r in zip(todo, ref)}


def mean_loss(B, s21):
    sel = np.zeros(len(F), bool)
    for lo, hi in B["mean_bands"]:
        sel |= (F >= lo) & (F <= hi)
    return float(-10 * np.log10(np.mean(np.abs(s21[sel]) ** 2)))


def md_table(rows, head):
    out = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for r in rows:
        out.append("| " + " | ".join(r) + " |")
    return "\n".join(out)


def fmt_v(e):
    v = e["value"]
    if e["name"][0] == "L":
        return "%g nH" % round(v * 1e9, 2) if v < 1e-6 else "%g uH" % round(v * 1e6, 3)
    return "%g pF" % round(v * 1e12, 2) if v < 1e-9 else "%g nF" % round(v * 1e9, 3)


TOL_TEXT = {"G": "+-2 %", "J": "+-5 %", "F": "+-1 %", "H": "+-3 %", "K": "+-10 %"}


def tol_text(e):
    t = e["tol"]
    if e["name"][0] == "L" and t in ("B", "C", "D"):
        return "+-%g nH" % (hb.TOL_ABS["L"][t] * 1e9)
    if e["name"][0] == "C" and t in ("W", "B", "C", "D"):
        return "+-%g pF" % (hb.TOL_ABS["C"][t] * 1e12)
    return TOL_TEXT.get(t, t)


def role_of(steps, name):
    for st in steps:
        if name in st[1:]:
            k = st[0]
            if k == "S":
                return "series"
            if k == "P":
                return "shunt"
            if k == "PS":
                return "shunt arm, %s" % ("L (line side)" if name[0] == "L" else "C (to ground)")
            if k == "T":
                return "trap (L parallel C, in series), %s" % name[0]
            if k == "PCT":
                return {1: "GNSS arm, coupling C", 2: "GNSS arm, tank L", 3: "GNSS arm, tank C"}[st.index(name)]
    return ""


def print_tables(path=OUT_JSON):
    """FILTER_BANK.md's tables, from build/filter_bank.json (and the PE4259 versions' JSON for comparison)."""
    d = json.load(open(path))
    print("## masks per band (nominal / Monte Carlo worst / asked)\n")
    for b, x in d["bands"].items():
        rows = []
        for k, v in x["masks"].items():
            if k.startswith("at "):
                continue
            mc = x["monte_carlo"].get(k)
            asked = x["asked"].get(k)
            rows.append([k, "%.1f" % v, "%.1f" % mc if mc is not None else "", "%g" % asked if asked is not None else ""])
        print("### %s\n" % x["title"])
        print(md_table(rows, ["dB", "nominal", "MC worst", "asked"]) + "\n")
        if x["monte_carlo_points"]:
            rows = [[k.replace("at ", ""), "%.1f" % x["masks"][k], "%.1f / %.1f / %.1f" % tuple(v)]
                    for k, v in x["monte_carlo_points"].items()]
            print(md_table(rows, ["at", "nominal dB", "MC lowest / median / highest"]) + "\n")
        print("mean pass-band loss %.2f dB; pattern-weighted %.2f dB; per C of every part %.3f deg %.4f dB; switches %.4f dB/C\n"
              % (x["mean_in_band_loss_db"], x["pattern_weighted_loss_db"], x["per_degree"]["parts_dphi_deg"],
                 x["per_degree"]["parts_damp_db"], x["per_degree"]["switches_damp_db"]))
    print("## parts\n")
    for b, x in d["bands"].items():
        steps = [tuple(s) for s in x["ladder"]]
        rows = [[e["name"], role_of(steps, e["name"]), fmt_v(e), tol_text(e), e["mpn"], e["lcsc"], "{:,}".format(e["stock"]),
                 e["package"]] for e in x["fitted"]]
        print("### %s\n" % x["title"])
        print(md_table(rows, ["#", "role", "value", "tol.", "part", "LCSC", "stock", "size"]) + "\n")
        nl = sum(1 for e in x["fitted"] if e["name"][0] == "L")
        codes = len(set(e["lcsc"] for e in x["fitted"]))
        print("%d parts (%d L, %d C), %d codes; ladder %s\n" % (len(x["fitted"]), nl, len(x["fitted"]) - nl, codes,
                                                               " ".join("%s(%s)" % (s[0], ",".join(s[1:])) for s in steps)))
    print("## levels\n")
    rows = []
    for b, x in d["bands"].items():
        o = x["levels"]
        rows.append([x["title"], "%.1f %%" % (100 * o["frac_in_band"]), "%.2f" % o["bank_loss_db"], "%+.2f" % o["feed_dev_db"],
                     "%.1f / %.1f" % (o["min"]["jack_dbm_dsa0"], o["typ"]["jack_dbm_dsa0"]),
                     "%.1f / %.1f" % (o["min"]["jack_dbm_per_mhz_dsa0"], o["typ"]["jack_dbm_per_mhz_dsa0"]),
                     "%.1f / %.1f" % (o["min"]["jack_dbm_dsamax"], o["typ"]["jack_dbm_dsamax"])])
    print(md_table(rows, ["band", "pattern in band", "bank loss on the pattern, dB", "feed", "jack, 0 dB: dBm (min / typ)",
                          "dBm/MHz (min / typ)", "at 31.75 dB"]) + "\n")
    print("## interaction\n")
    rows = [[d["bands"][b]["title"], "%.1e / %.1e" % (x["ripple_db"], x["ripple_deg"]), "%.1f at %.0f MHz" % (x["other_paths_max_db"], x["other_paths_max_at_mhz"]),
             "%.1e" % x["isolation_10db_worse"]["ripple_db"], "%.1f" % x["isolation_10db_worse"]["other_paths_max_db"]]
            for b, x in d["interaction"].items()]
    print(md_table(rows, ["selected", "ripple dB / deg", "other rows, worst dB", "ripple, iso 10 dB worse", "other rows, iso 10 dB worse"]) + "\n")
    print("## rows swapped (low band <-> broadband), same ladders, D %.1f mm; and at D = 26 mm\n" % d["swapped_rows"]["d_mm"])
    rows = []
    for b, x in d["bands"].items():
        rows.append([x["title"], "%.2f" % x["mean_in_band_loss_db"], "%.2f" % d["swapped_rows"][b]["mean_loss_db"],
                     "%.2f" % d["at_26mm"][b]["mean_loss_db"]])
    print(md_table(rows, ["band", "mean loss as fitted", "rows swapped", "at 26 mm"]) + "\n")
    for b in d["bands"]:
        diffs = []
        for k, v in d["bands"][b]["masks"].items():
            for lab, alt in (("swap", d["swapped_rows"][b]["masks"].get(k)), ("26mm", d["at_26mm"][b]["masks"].get(k))):
                if alt is not None and abs(alt - v) >= 0.3:
                    diffs.append("%s %s %.1f->%.1f" % (lab, k, v, alt))
        print("  %s: %s" % (b, "; ".join(diffs) or "no mask moves 0.3 dB"))
    print()
    print("## the stub section\n")
    st = d["stubs"]
    rows = [[e["name"], fmt_v(e), tol_text(e), e["mpn"], e["lcsc"], "{:,}".format(e["stock"]), e["package"]] for e in st["fitted"]]
    print(md_table(rows, ["#", "value", "tol.", "part", "LCSC", "stock", "size"]) + "\n")
    print("order: %s; stubs %s GHz, %s mm long; pitch %.1f mm\n" % (" -> ".join(st["order"]), "/".join("%g" % (x / 1e9) for x in st["stub_f_hz"]),
                                                                     "/".join("%.2f" % x for x in st["stub_len_mm"]), st["pitch_mm"]))
    pts = list(next(iter(st["check"].values()))["s21_db"])
    rows = []
    for k, v in st["check"].items():
        rows.append([k + ": S21"] + ["%.2f" % v["s21_db"][p] for p in pts] + ["%.1f" % v["worst_4p3_5p7_ghz_db"], "%.1f" % v["worst_6p5_8_ghz_db"]])
        rows.append([k + ": S11 / S22"] + ["%.0f / %.0f" % (v["s11_db"][p], v["s22_db"][p]) for p in pts] + ["", ""])
    print(md_table(rows, ["alone, 50 ohm (dB)"] + pts + ["4.3-5.7 GHz", "6.5-8 GHz"]) + "\n")
    if d.get("before_stub_section"):
        print("## before and after the stub section (nominal; MC worst)\n")
        for b, x in d["bands"].items():
            bf = d["before_stub_section"].get(b)
            if not bf:
                continue
            rows = []
            for k, v in x["masks"].items():
                if k in bf["masks"] and not k.startswith("at "):
                    rows.append([k, "%.1f; %.1f" % (bf["masks"][k], bf["monte_carlo"][k]), "%.1f; %.1f" % (v, x["monte_carlo"][k])])
            rows.append(["mean pass-band loss", "%.2f" % bf["mean_in_band_loss_db"], "%.2f" % x["mean_in_band_loss_db"]])
            rows.append(["jack, typ part, 0 dB (dBm)", "%.1f" % bf["levels"]["typ"]["jack_dbm_dsa0"], "%.1f" % x["levels"]["typ"]["jack_dbm_dsa0"]])
            print("### %s\n" % x["title"])
            print(md_table(rows, ["dB", "before", "with the stub section"]) + "\n")
    # the PE4259 versions
    try:
        hs = json.load(open(os.path.join(BUILD, "filter_hb_switched.json")))
        ld = json.load(open(os.path.join(BUILD, "filter_lb_design.json")))
        fd = json.load(open(os.path.join(BUILD, "filter_design.json")))
        print("\n## high band: filters.py / PE4259 refit / ADRF5040 refit (nominal; MC worst)\n")
        x = d["bands"]["hband"]
        rows = []
        for k0 in hs["masks"]:
            if k0 == "return loss":
                k = "return loss 320-1480 MHz"
            else:
                lo, hi = [float(t) for t in k0.split()[1].split("-")]
                k = mask_key(lo * 1e6, hi * 1e6, k0.split()[0])
                if k not in x["masks"]:
                    k = [kk for kk in x["masks"] if kk.startswith(k0.split()[0] + " %g" % lo)][0]
            rows.append([k0, "%.1f; %.1f" % (fd["masks"][k0], fd["monte_carlo"][k0]), "%.1f; %.1f" % (hs["masks"][k0], hs["monte_carlo"][k0]),
                         "%.1f; %.1f" % (x["masks"][k], x["monte_carlo"][k])])
        print(md_table(rows, ["dB", "filters.py, no switches", "PE4259 refit", "ADRF5040 refit"]) + "\n")
        old = {e["name"]: e["value"] for e in hs["fitted"]}
        print("values moved from the PE4259 refit: " + ", ".join("%s %s -> %s" % (e["name"], fmt_v(dict(e, value=old[e["name"]])), fmt_v(e))
                                                              for e in x["fitted"] if abs(old[e["name"]] / e["value"] - 1) > 1e-6))
        print("\n## low band: PE4259 / ADRF5040 (nominal; MC worst)\n")
        x = d["bands"]["lowband"]
        rows = []
        for k0, v0 in ld["masks"].items():
            k = k0 if k0 in x["masks"] else k0.replace("return loss in", "return loss")
            if k not in x["masks"] or k not in x["monte_carlo"]:
                continue
            rows.append([k0, "%.1f; %.1f" % (v0, ld["monte_carlo"][k0]), "%.1f; %.1f" % (x["masks"][k], x["monte_carlo"][k])])
        print(md_table(rows, ["dB", "PE4259", "ADRF5040"]) + "\n")
        old = {e["name"]: e["value"] for e in ld["fitted"]}
        print("values moved: " + ", ".join("%s %s -> %s" % (e["name"], fmt_v(dict(e, value=old[e["name"]])), fmt_v(e))
                                          for e in x["fitted"] if abs(old[e["name"]] / e["value"] - 1) > 1e-6))
        print("mean in-band loss: high band %.2f -> %.2f dB, low band %.2f -> %.2f dB" % (
            ld["mean_in_band_loss_db"]["hb"], d["bands"]["hband"]["mean_in_band_loss_db"], ld["mean_in_band_loss_db"]["lb"],
            d["bands"]["lowband"]["mean_in_band_loss_db"]))
    except (OSError, KeyError, IndexError) as e:
        print("(no comparison: %s)" % e)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true", help="fewer restarts and Monte Carlo boards")
    ap.add_argument("--band", action="append", help="fit only these bands (the others from build/filter_bank.json)")
    ap.add_argument("--no-fit", action="store_true", help="re-check the bank in build/filter_bank.json")
    ap.add_argument("--d", type=float, help="switch spacing, mm (default: what the longest ladder needs)")
    ap.add_argument("--jobs", type=int, default=28)
    ap.add_argument("--from-json", action="store_true", help="start each fit from build/filter_bank.json's values")
    ap.add_argument("--tight", action="store_true", help="snap to tight tolerances only (+-0.05 pF / 1 %; +-2 % / +-0.1 nH)")
    ap.add_argument("--refine-only", action="store_true", help="skip the continuous fit: snap and refine from the JSON's "
                                                                "continuous values")
    ap.add_argument("--tables", action="store_true", help="print FILTER_BANK.md's tables from build/filter_bank.json")
    a = ap.parse_args()
    if a.tables:
        print_tables()
        return
    TIGHT[0] = bool(a.tight)
    restarts, n_mc = (2, 100) if a.quick else (7, 400)
    bands = BANDS
    onp = fit_on_path()
    print("ADRF5040 on path (fitted to the data sheet's curves): R %.2f + %.2f sqrt(f/GHz) ohm (+%.2f + %.2f sqrt(f) "
          "at 85 C), Ls 2 x %.2f nH, Cp %.3f / %.3f pF" % (onp["r0"], onp["r1"], onp["d0"], onp["d1"], onp["ls"] * 1e9,
                                                        onp["cp1"] * 1e12, onp["cp2"] * 1e12))
    swc = sw_curves([0.01, 0.1, 0.5, 1.0, 1.5, 2.0, 3.0, 4.0, 6.0], temp=T_ZONE)
    print("  at %.0f C, 10 MHz-6 GHz: IL %s; RFC RL %s; off-port iso %s" % (
        T_ZONE, " ".join("%.2f" % v for v in swc["il"]), " ".join("%.0f" % v for v in swc["rl_rfc"]),
        " ".join("%.0f" % v for v in swc["iso_c"])))
    fl = np.array([0.1e9, 0.5e9, 1e9, 1.5e9, 2e9, 3e9])
    z0, eeff, _, _ = cpwg_params()
    print("CPWG %.2f/%.2f mm: Z0 %.1f ohm, eeff %.2f (%.2f ps/mm), loss %s dB/mm at 0.1-3 GHz" % (
        CPW_W, CPW_S, z0, eeff, np.sqrt(eeff) / 0.299792458, " ".join("%.4f" % v for v in cpwg_alpha_db_m(fl) / 1e3)))
    need = d_needed(bands)
    d = a.d or math.ceil(need * 2) / 2
    lens = {}
    for b, B in bands.items():
        lens[b] = ladder_length(B["steps"], sizes_of(B))
        B["d"], B["len"] = d, lens[b]
        bf, af = row_lines(b, d, lens[b])
        print("  %-8s ladder %4.1f mm, %d parts; row %+.2f mm (SW1 RF%d, SW2 RF%d): jog %.2f mm, vertical %.1f mm, "
              "line before/after the ladder %.1f / %.1f mm" % (b, lens[b], len(names_of(B["steps"])), ROWS[b][0], ROWS[b][1],
                                                              ROWS[b][2], jog_mm(b), vertical_mm(b, d), bf, af))
    print("switch spacing: the longest ladder needs %.1f mm; using %.1f mm" % (need, d))

    prev = json.load(open(OUT_JSON)) if os.path.exists(OUT_JSON) else None
    fitted, fitinfo = {}, {}
    todo = [] if a.no_fit else (a.band or list(bands))
    import multiprocessing as mp
    for b in todo:
        if "start_file" in bands[b]:
            bands[b]["start"] = _start_from(bands[b]["start_file"])
        cont = (prev or {}).get("bands", {}).get(b, {}).get("fit_info", {}).get("continuous") if a.from_json else None
        if cont and sorted(cont) == sorted(names_of(bands[b]["steps"])):
            bands[b]["start"] = cont
    pool = mp.get_context("fork").Pool(min(a.jobs, len(todo) * (restarts + 1))) if todo else None
    if todo and a.refine_only:
        conts = {b: prev["bands"][b]["fit_info"]["continuous"] for b in todo}
        ref = pool.map(_refine_one, [(bands[b], conts[b]) for b in todo], chunksize=1)
        results = {b: (conts[b], prev["bands"][b]["fit_info"].get("cost_continuous", float("nan")), r[0], r[1])
                   for b, r in zip(todo, ref)}
    else:
        results = fit_bands(bands, todo, restarts, pool) if todo else {}
    for b, B in bands.items():
        if b in todo:
            vals, cost, fit, cost_d = results[b]
            fitted[b] = fit
            fitinfo[b] = dict(cost_continuous=cost, cost_snapped=cost_d,
                              continuous={n: float(v) for n, v in vals.items()})
            print("\n== %s: fitted (continuous cost %.1f, stocked %.1f)" % (B["title"], cost, cost_d))
            for e in fit:
                u = 1e9 if e["name"][0] == "L" else 1e12
                print("  %-5s %8.2f %s  (fit %8.3f)  %-22s %-10s %-5s %8d  tol %s" % (
                    e["name"], e["value"] * u, "nH" if e["name"][0] == "L" else "pF", vals[e["name"]] * u, e["mpn"],
                    e["lcsc"], e["package"], e["stock"], e["tol"]))
        else:
            fitted[b] = prev["bands"][b]["fitted"]
            for e in fitted[b]:
                e.setdefault("tol_rel", hb.tol_of(e["name"][0], e["value"], e["tol"]))
            fitinfo[b] = prev["bands"][b].get("fit_info", {})
    if pool:
        pool.close()
    if todo:                    # a checkpoint: --no-fit can re-check from here if a later step fails
        ck = prev or dict(bands={})
        for b in bands:
            ck["bands"].setdefault(b, {})["fitted"] = strip(fitted[b])
            ck["bands"][b]["fit_info"] = fitinfo[b]
        json.dump(ck, open(OUT_JSON, "w"), indent=1)

    # ---- the whole bank: nominal, Monte Carlo, temperature, the rows' effect on each other, levels ----------------
    lads = ladders_of(bands, fitted, F)
    nominal, s21s = {}, {}
    for b, B in bands.items():
        s11, s21, _, s22 = rp.s_params(bank_abcd(F, b, lads, d, lens))
        nominal[b] = report_masks(B, s11, s21, s22)
        s21s[b] = s21
    print("\nMonte Carlo, %d boards ..." % n_mc)
    mc, spread = monte_carlo(bands, fitted, d, lens, n=n_mc)
    env = mc_envelope(bands, fitted, d, lens, n=n_mc)
    temp = {b: temperature(B, fitted[b], d, lens[b]) for b, B in bands.items()}
    inter = interaction(bands, fitted, d, lens)
    inter_p = interaction(bands, fitted, d, lens, iso_extra_db=-10.0)
    lv = levels(bands, fitted, d, lens)
    for b, B in bands.items():
        print("\n== %s, through SW1, its row, SW2 and the stubs (nominal / Monte Carlo worst):" % B["title"])
        asked = {mask_key(lo, hi, k): t for (lo, hi), k, t in B["report"]}
        for k, v in nominal[b].items():
            if k.startswith("at "):
                sp = spread.get(b, {}).get(k)
                print("    %-34s %8.2f dB   (MC %.1f / %.1f / %.1f)" % (k, v, *sp) if sp else "    %-34s %8.2f dB" % (k, v))
            else:
                t = asked.get(k)
                print("    %-34s %8.2f   %8.2f dB%s" % (k, v, mc[b][k], "   (asked %g)" % t if t is not None else ""))
        print("    mean pass-band loss %.2f dB; per degree C of every part %.3f deg / %.4f dB; switches %.4f dB/C"
              % (mean_loss(B, s21s[b]), temp[b]["parts_dphi_deg"], temp[b]["parts_damp_db"], temp[b]["switches_damp_db"]))
        print("    the other rows: ripple %.1e dB / %.1e deg; their contribution at most %.1f dB (at %.0f MHz); "
              "with isolation 10 dB worse %.1e dB, %.1f dB" % (inter[b]["ripple_db"], inter[b]["ripple_deg"],
                                                                inter[b]["other_paths_max_db"], inter[b]["other_paths_max_at_mhz"],
                                                                inter_p[b]["ripple_db"], inter_p[b]["other_paths_max_db"]))
        o = lv[b]
        print("    level at the jack, 0 dB: %.1f / %.1f dBm in band (min / typ part), %.1f / %.1f dBm/MHz; pattern %.1f %% in "
              "band, bank loss on the pattern %.2f dB, feed %+.2f dB" % (o["min"]["jack_dbm_dsa0"], o["typ"]["jack_dbm_dsa0"],
                                                                      o["min"]["jack_dbm_per_mhz_dsa0"], o["typ"]["jack_dbm_per_mhz_dsa0"],
                                                                      100 * o["frac_in_band"], o["bank_loss_db"], o["feed_dev_db"]))

    # ---- the row assignment and the spacing: the same ladders on the other rows, and at 26 mm --------------------
    alt = {}
    keep_rows = dict(ROWS)
    try:
        ROWS["lowband"], ROWS["broad"] = keep_rows["broad"], keep_rows["lowband"]
        d_sw = math.ceil(d_needed(bands) * 2) / 2
        lads_a = ladders_of(bands, fitted, F)
        for b, B in bands.items():
            s11, s21, _, s22 = rp.s_params(bank_abcd(F, b, lads_a, d_sw, lens))
            alt[b] = dict(mean_loss_db=mean_loss(B, s21), masks=report_masks(B, s11, s21, s22))
        alt["d_mm"] = d_sw
    finally:
        ROWS.update(keep_rows)
    at26 = {}
    for b, B in bands.items():
        s11, s21, _, s22 = rp.s_params(bank_abcd(F, b, lads, 26.0, lens))
        at26[b] = dict(mean_loss_db=mean_loss(B, s21), masks=report_masks(B, s11, s21, s22))

    # ---- write ---------------------------------------------------------------------------------------------------
    before_tight = (prev or {}).get("before_tightening")
    if a.tight and before_tight is None and prev and not prev.get("tight_tolerances"):
        before_tight = {b: dict(fitted=x.get("fitted"), masks=x.get("masks"), monte_carlo=x.get("monte_carlo"),
                                mean_in_band_loss_db=x.get("mean_in_band_loss_db")) for b, x in prev["bands"].items()}
    before = (prev or {}).get("before_stub_section")
    if before is None and prev and "fitted" not in (prev.get("stubs") or {}):     # the bank as it was before LS1-LS5
        before = {b: dict(masks=x.get("masks"), monte_carlo=x.get("monte_carlo"), mean_in_band_loss_db=x.get("mean_in_band_loss_db"),
                          levels=x.get("levels")) for b, x in prev["bands"].items()}
    out = dict(
        note="sim/filters_bank.py: four paths per channel between two ADRF5040 SP4Ts; every figure through SW1, the "
             "row (jogs, fill, ladder), SW2 and the four shared stubs, the switches at the zone's %.0f C" % T_ZONE,
        ladder_kinds=dict(S="X in series", P="X from the line to ground", PS="L then C in series, line to ground",
                          T="L and C in parallel, in series with the line", PP="L and C in parallel, line to ground",
                          PCT="Cc from the line to a parallel L-C tank (L || C) whose parts share one ground pad and via"),
        switch=dict(part="ADI ADRF5040BCPZ", model="data sheet Rev. B curves (figures 9-18); S-parameters not obtainable",
                    temp_c=T_ZONE, on_path={k: float(v) for k, v in onp.items()},
                    truth_table={"RF1": "V1 low, V2 low", "RF2": "V1 high, V2 low", "RF3": "V1 low, V2 high",
                                 "RF4": "V1 high, V2 high (power-up, pulled high)"}),
        line=dict(w_mm=CPW_W, gap_mm=CPW_S, z0_ohm=z0, eeff=eeff, tan_d=TAN_D, rough_rms_um=ROUGH_RMS * 1e6,
                  loss_db_per_mm={("%g GHz" % (x / 1e9)): float(v / 1e3) for x, v in zip(fl, cpwg_alpha_db_m(fl))}),
        geometry=dict(d_mm=d, d_needed_mm=need, bend_mm=BEND_MM, rows={b: dict(x_mm=ROWS[b][0], sw1_port="RF%d" % ROWS[b][1],
                      sw2_port="RF%d" % ROWS[b][2], jog_mm=jog_mm(b), vertical_mm=vertical_mm(b, d), ladder_mm=lens[b],
                      line_before_after_mm=list(row_lines(b, d, lens[b]))) for b in bands}),
        tight_tolerances=bool(a.tight) or bool((prev or {}).get("tight_tolerances")),
        tight_bands=(prev or {}).get("tight_bands") or (list(todo) if a.tight else []),
        board={k: dict(v) for k, v in BOARD.items()},
        board_note="drawn once a board (pad_node once a node); the stubs and lines follow the CPWG's Z0 and eeff on the "
                   "board; the solder mask's effect on eeff is an estimate (MASK_EEFF_NOM, 4 % at JLCPCB's typical mask)",
        bands={}, interaction={}, swapped_rows=alt, at_26mm=at26,
        stubs=dict(fitted=[{k: e[k] for k in ("name", "value", "tol", "tol_rel", "mpn", "lcsc", "stock", "package")}
                           for e in STUB_PARTS], order=STUB_ORDER, stub_f_hz=STUB_F,
                   stub_len_mm=[round(hb.stub_len(x) * 1e3, 2) for x in STUB_F], stub_z_ohm=hb.STUB_Z,
                   pitch_mm=STUB_PITCH_MM, inductor_pad_pitch_mm=L0402_PAD_PITCH_MM, line_sw2_to_ls1_mm=LINE_SW2_LS1_MM,
                   pads_pf=dict(stub_node=C_NODE * 1e12, end=C_PAD1 * 1e12),
                   note="SW2 RFC -> LS1 -> TL 4.4 GHz (TL201, nearest SW2) -> LS2 -> TL 5.1 -> LS3 -> TL 5.9 -> LS4 -> TL 7.2 "
                        "-> LS5 -> detector tap; stub lengths unchanged (filters.STUB_F); LS1/LS5 stand for the 1.1 nH asked",
                   check=stubs_check()),
        before_stub_section=before, before_tightening=before_tight)
    for b, B in bands.items():
        out["bands"][b] = dict(
            title=B["title"], fitted=strip(fitted[b]), ladder=[list(s) for s in B["steps"]],
            masks=nominal[b], monte_carlo=mc[b], monte_carlo_points=spread.get(b, {}),
            asked={mask_key(lo, hi, k): t for (lo, hi), k, t in B["report"] if t is not None},
            fit_masks=[[lo, hi, k, t, w] for lo, hi, k, t, w in B["fit"]],
            mean_in_band_loss_db=mean_loss(B, s21s[b]), pattern_weighted_loss_db=lv[b]["bank_loss_db"],
            per_degree=temp[b], levels=lv[b], fit_info=fitinfo[b])
        out["interaction"][b] = {k: v for k, v in inter[b].items() if k != "other_paths_db"}
        out["interaction"][b]["isolation_10db_worse"] = {k: v for k, v in inter_p[b].items() if k != "other_paths_db"}
    json.dump(out, open(OUT_JSON, "w"), indent=1)
    print("\nwrote %s" % OUT_JSON)
    plot(bands, fitted, d, lens, env, OUT_PNG)


if __name__ == "__main__":
    main()
