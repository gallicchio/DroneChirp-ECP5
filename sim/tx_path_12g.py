#!/usr/bin/env python3
"""tx_path_12g.py - each transmit channel of the pod, flip-flop Q to the SMA, through every row, 10 kHz-12 GHz, as laid
(docs/SIMULATION_PLAN.md section 2, items 1-2's circuit part).

What it adds to sim/as_laid_rows.py (whose Row and Ends it uses, read only):
- **the whole path:** the flip-flop's legs (Q, Q-bar with their 50 ohm back-terminations, feed chokes, loopback and
  injection taps) and the balun (path_model.balun_y) as a Thevenin source at balun pin 1; the FF test tap and the line
  to SW1 (Ends.line_in); the bank; the stub section (Ends.tail); the POST tap and the detector tap; the PE43711
  (path_model.pe_abcd); the DNP amplifier's pads, the 10 dB pad, the ESD diode, the line and the SMA launch;
- **the bank as a network:** SW1 and SW2 as 5-ports (pe42540_s5: the PE42540's data-sheet table, absorptive), all four
  rows hung on their throws, so a row's stop band includes what leaks round it through the other rows and the switches'
  isolation;
- **a 10 kHz-12 GHz grid** for every piece: the parts' models (filters_bank's LC parts with their self-resonance, the
  LTCC parts' S-parameters, notch_model's B8666) are taken as they are; where a vendor file ends below 12 GHz it is
  held (see GAPS).

The row's rejection is chains.metrics's: S21 with the row against S21 with the row replaced by its own length of line,
everything else (the other rows included) the same.

    ~/.local/micromamba/envs/em/bin/python sim/tx_path_12g.py [--mc 300] [--iso-slope 20] [--leak FILE]

Writes build/tx_path_12g.json and docs/images/sim/tx_path_12g_*.png.
"""
import argparse
import json
import math
import os
import shutil
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for p in (HERE, os.path.join(HERE, "integrated_filters"), os.path.join(ROOT, "gen")):
    sys.path.insert(0, p)
import as_laid_rows as AL       # noqa: E402
import bank as BK               # noqa: E402
import chains as CH             # noqa: E402
import extract_rf as X          # noqa: E402
import filters_bank as FB       # noqa: E402
import path_model as PM         # noqa: E402
import rf_lines                 # noqa: E402
import rfparts as rp            # noqa: E402

BUILD = os.path.join(ROOT, "build")
OUT = os.path.join(BUILD, "tx_path_12g.json")
IMG = os.path.join(ROOT, "docs", "images", "sim")
COPY = os.path.join(BUILD, "tx_path_12g_board.kicad_pcb")
F12 = np.unique(np.concatenate([np.geomspace(1e4, 1e7, 31), np.arange(1e7, 12e9 + 1, 5e6)]))
T = CH.T_ZONE
GAPS = []                        # model gaps met on the way, for the report


# =====================================================================================================================
# 1. Lines of any width (the legs' 0.2 mm, the necks' 0.25 mm), scaled from filters_bank's nominal CPWG
# =====================================================================================================================
# Lines of other widths and gaps (S2c, 2026-11-26): scaled from the 0.29/0.25 line by S1b's field-solved grid
# (sim/em_lib/lines.Library, 431 geometries, mask on outer layers): Z by the ratio of the grid's Z, eeff by the ratio of
# its beta^2, the loss by the ratio of its alpha, each at every frequency, so the board's spreads (FB.cpwg_params) carry
# over.  LINE_LIB = False puts back rf_lines' closed-form ratios.
LINE_LIB = True
_LIB = {}


def lib():
    if "lib" not in _LIB:
        sys.path.insert(0, os.path.join(HERE, "em_lib"))
        import lines as EL
        _LIB["lib"] = EL.Library()
    return _LIB["lib"]


def lib_ratio(f, w, g, layer="F.Cu"):
    """(Z, eeff, alpha) of a (w, g) track over the 0.29/0.25 line's, on the grid f, from the line library; g >= 2 mm (or
    None): no coplanar fill."""
    kind = "B" if layer == "B.Cu" else "F"
    key = (kind, round(w, 4), None if g is None or g >= 1.99 else round(g, 4), len(f), float(f[0]), float(f[-1]))
    if key not in _LIB:
        L = lib()
        zr, gr = L.zg(kind, FB.CPW_W, FB.CPW_S, f)
        zw, gw = L.zg(kind, w, key[2], f)
        _LIB[key] = (np.real(zw / zr), (gw.imag / gr.imag) ** 2, gw.real / gr.real)
    return _LIB[key]


def line(f, mm, w=None, gaps=None, board=1.0, layer="F.Cu"):
    if w is None or abs(w - FB.CPW_W) < 0.005 and not gaps:
        return FB.cpwg(f, mm, board)
    g = [x if x is not None else 2.0 for x in (gaps or [FB.CPW_S, FB.CPW_S])]
    g = min(max(0.5 * (g[0] + g[1]), 0.1), 2.0)
    z0, eeff, _, _ = FB.cpwg_params(board)
    f = np.atleast_1d(np.asarray(f, float))
    if LINE_LIB:
        rz, re, ra = lib_ratio(f, w, g, layer)
        z, e = z0 * rz, eeff * re
        a = FB.cpwg_alpha_db_m(f, board) / 8.686 * ra
    else:
        z_n, e_n = rf_lines.cpwg_z0(FB.CPW_W, FB.CPW_S)
        z_w, e_w = rf_lines.cpwg_z0(w, g)
        z, e = z0 * z_w / z_n, eeff * e_w / e_n
        a = FB.cpwg_alpha_db_m(f, board) / 8.686 * z0 / z
    gam = (a + 1j * 2 * np.pi * f * np.sqrt(e) / 299792458.0) * mm * 1e-3
    ch, sh = np.cosh(gam), np.sinh(gam)
    return np.array([[ch, z * sh], [sh / z, ch]])


def abcd_to_y(m):
    a, b, c, d = m[0, 0], m[0, 1], m[1, 0], m[1, 1]
    return np.array([[d / b, (b * c - a * d) / b], [-1 / b, a / b]])


def s2_to_abcd(S):
    return FB.s_to_abcd(S[:, 0, 0], S[:, 0, 1], S[:, 1, 0], S[:, 1, 1])


def abcd_to_s2(m):
    s11, s21, s12, s22 = rp.s_params(m)
    S = np.zeros((m.shape[-1], 2, 2), complex)
    S[:, 0, 0], S[:, 1, 0], S[:, 0, 1], S[:, 1, 1] = s11, s21, s12, s22
    return S


# =====================================================================================================================
# 2. The PE42540 (absorptive SP4T, 10 Hz-8 GHz), from its data sheet's table (pe42540.pdf, electrical specifications)
# =====================================================================================================================
PE_F_GHZ = np.array([9e-6, 3.0, 6.0, 7.5, 8.0])
PE_TAB = dict(il=[0.7, 0.8, 1.0, 1.1, 1.2], rl_on=[24, 23, 18, 14, 13], rl_term=[35, 18, 13, 11, 10],
              iso_c=[84, 45, 33, 29, 27], iso_c_min=[74, 40, 28, 24, 21],
              iso_x=[80, 45, 39, 32, 31], iso_x_min=[70, 40, 34, 27, 25])
ISO_SLOPE = None                 # dB/decade above 8 GHz; None: each curve's own 6-8 GHz slope (the pessimistic reading)
_PEON = {}


def _tab(key, f):
    """A table curve on f, linear in dB against log f; above 8 GHz extrapolated (isolations: ISO_SLOPE)."""
    lf, lt = np.log10(np.maximum(f, 1e3) / 1e9), np.log10(PE_F_GHZ)
    y = np.array(PE_TAB[key], float)
    out = np.interp(lf, lt, y)
    hi = f > 8e9
    if hi.any():
        if key.startswith("iso") and ISO_SLOPE is not None:
            s = -ISO_SLOPE
        else:
            s = (y[-1] - y[2]) / (lt[-1] - lt[2])
        out[hi] = y[-1] + s * (lf[hi] - lt[-1])
    return out


def _pe_on_fit():
    """The on path, RFC - Cp - Ls - R(f) - Ls - Cp - port, fitted to the table's loss and RFC return loss to 8 GHz."""
    if _PEON:
        return _PEON
    from scipy import optimize
    f = np.array([0.01, 1.0, 3.0, 4.5, 6.0, 7.0, 7.5, 8.0]) * 1e9

    def ab(f, x):
        w = 2 * np.pi * f
        r = x[0] + x[1] * np.sqrt(np.maximum(f, 1.0) / 1e9)
        return rp.cascade(rp.shunt(1j * w * x[3] * 1e-12), rp.series(1j * w * x[2] * 1e-9), rp.series(r + 0 * w),
                          rp.series(1j * w * x[2] * 1e-9), rp.shunt(1j * w * x[3] * 1e-12))

    def res(x):
        s11, s21, _, _ = rp.s_params(ab(f, x))
        return np.concatenate([(-rp.db(s21) - _tab("il", f)) * 10, (-rp.db(s11) - _tab("rl_on", f)) * 0.5])
    r = optimize.least_squares(res, [8.0, 0.5, 0.3, 0.15], bounds=([0, 0, 0, 0], [30, 10, 3, 2]))
    _PEON.update(x=r.x, ab=ab, rms=float(np.sqrt(np.mean(r.fun ** 2))))
    return _PEON


def pe42540_s5(f, on, p=None):
    """5-port S (F, 5, 5) at [RFC, RF1..RF4], RF`on` selected; the others terminated inside (absorptive).
    p: Monte Carlo draws (il_db, ph_deg, iso_frac: 0 = typical, 1 = the table's minimum, rl_scale, rl_rot_deg)."""
    p = p or {}
    P = _pe_on_fit()
    s11, s21, s12, s22 = rp.s_params(P["ab"](f, P["x"]))
    g = 10 ** (-p.get("il_db", 0.0) / 20) * np.exp(1j * np.radians(p.get("ph_deg", 0.0)))
    rot = p.get("rl_scale", 1.0) * np.exp(1j * np.radians(p.get("rl_rot_deg", 0.0)))
    k = p.get("iso_frac", 0.0)
    iso = lambda a: 10 ** (-((1 - k) * _tab(a, f) + k * _tab(a + "_min", f)) / 20) * (0.0 if p.get("ideal") else 1.0)
    S = np.zeros((len(f), 5, 5), complex)
    S[:, 0, 0] = s11 * rot
    S[:, on, on] = s22 * rot
    S[:, on, 0] = s21 * g
    S[:, 0, on] = s12 * g
    ph = np.exp(1j * (np.angle(s21) + np.pi / 2))
    offs = [m for m in (1, 2, 3, 4) if m != on]
    gt = 10 ** (-_tab("rl_term", f) / 20) * np.exp(-1j * (np.pi / 2 + np.radians(p.get("rl_rot_deg", 0.0))))
    for m in offs:
        S[:, m, m] = gt * p.get("rl_scale", 1.0)
        S[:, m, 0] = S[:, 0, m] = iso("iso_c") * ph
        S[:, m, on] = S[:, on, m] = iso("iso_x") * ph
        for n in offs:
            if n != m:
                S[:, m, n] = iso("iso_x") * ph
    sv = np.linalg.svd(S, compute_uv=False)[:, 0]
    return S / np.maximum(sv, 1.0)[:, None, None]


def vary_pe(rng):
    """Another PE42540: +-0.15 dB and +-3 deg on the on path (the table's typical to maximum loss is 0.3-0.4 dB), its
    isolation anywhere from typical to the table's minimum, its reflections x0.7-1.4 and turned +-45 deg."""
    return dict(il_db=rng.uniform(-0.15, 0.15), ph_deg=rng.uniform(-3, 3), iso_frac=rng.uniform(0.0, 1.0),
                rl_scale=rng.uniform(0.7, 1.4), rl_rot_deg=rng.uniform(-45, 45))


# =====================================================================================================================
# 3. The bank: SW1, the four rows on their throws, SW2, as one network
# =====================================================================================================================
def connect(blocks, pairs, ext):
    """S of a network of blocks (each (F, n, n)) joined port to port.  pairs: [(global port, global port)];
    ext: the global ports left as the network's ports, in order."""
    nf = blocks[0].shape[0]
    N = sum(b.shape[1] for b in blocks)
    S = np.zeros((nf, N, N), complex)
    o = 0
    for b in blocks:
        n = b.shape[1]
        S[:, o:o + n, o:o + n] = b
        o += n
    internal = [p for pr in pairs for p in pr]
    G = np.zeros((len(internal), len(internal)))
    idx = {p: i for i, p in enumerate(internal)}
    for a, b in pairs:
        G[idx[a], idx[b]] = G[idx[b], idx[a]] = 1.0
    See = S[:, ext][:, :, ext]
    Sei = S[:, ext][:, :, internal]
    Sie = S[:, internal][:, :, ext]
    Sii = S[:, internal][:, :, internal]
    W = np.linalg.solve(G[None] - Sii, Sie)
    return See + Sei @ W


def bank_s(rows_abcd, on, sw1, sw2):
    """2-port S, SW1 RFC to SW2 RFC.  rows_abcd: the four rows' ABCDs in BK.ORDER (pads at the throws included);
    on: the selected row's index; sw1, sw2: draws for pe42540_s5."""
    f = F12
    S1 = pe42540_s5(f, on + 1, sw1)
    S2 = pe42540_s5(f, on + 1, sw2)
    blocks = [S1]
    for k, m in enumerate(rows_abcd):
        Sr = abcd_to_s2(m)
        blocks.append(Sr)
    blocks.append(S2)
    # ports: SW1 0..4, rows 5..12 (row k: 5+2k, 6+2k), SW2 13..17
    pairs = []
    for k in range(4):
        pairs.append((1 + k, 5 + 2 * k))
        pairs.append((6 + 2 * k, 14 + k))
    return connect(blocks, pairs, [0, 13])


def y_parallel(m, Sleak):
    """The row's ABCD m in parallel with a bypass 2-port Sleak (both between the same two nodes, common ground)."""
    Ya = abcd_to_y(m)
    Z0 = 50.0
    I = np.eye(2)[None]
    Yl = np.linalg.solve(I + Sleak, I - Sleak) / Z0
    Yl = np.transpose(Yl, (1, 2, 0))
    Y = Ya + Yl
    y11, y12, y21, y22 = Y[0, 0], Y[0, 1], Y[1, 0], Y[1, 1]
    return np.array([[-y22 / y21, -1 / y21], [(y12 * y21 - y11 * y22) / y21, -y11 / y21]])


# =====================================================================================================================
# 4. The pieces beyond the bank, from the walked copper
# =====================================================================================================================
def is_jack(n):
    return any(k in str(n.get("footprint", "")) + str(n.get("ref", "")) for k in ("MMCX", "U.FL", "SMA", "J"))


def z_of(bd, ref, value, f):
    v = str(value).strip()
    fp = bd.B["fps"].get(ref, {})
    if ref[0] == "R":
        return rp.Resistor(AL._ohms(v)).z(f)
    if ref[0] == "C":
        x = PM.parse_value(v)
        return rp.Capacitor(x).z(f)
    if ref[0] == "L":
        x = PM.parse_value(v)
        fam = "LQW18AN" if "0603" in fp.get("fp", "") else "LQW15AN"
        return FB.part_model("L", fam)(x).z(f)
    if ref[0] == "D":                   # the ESD diode: 0.05 pF on 0.4 nH (path_model)
        return 1 / (1j * 2 * np.pi * f * 0.05e-12) + 1j * 2 * np.pi * f * 0.4e-9
    raise ValueError(ref)


def tree_z(bd, t, f, board):
    """A shunt tree from its first part's line-side pad (extract_rf.shunt_tree's form)."""
    w = 2 * np.pi * f
    ref = t.get("ref")
    if not ref or bd.B["fps"].get(ref, {}).get("dnp"):
        return None                                   # an unfitted part: its pad only (added by the caller)
    if ref[0] in "UQTY":                              # a chip's pin beyond a block or tap: 0.3 pF, otherwise open
        return 1 / (1j * w * 0.3e-12)
    z = z_of(bd, ref, t.get("value"), f)
    if t.get("end") == "GND":
        return z + 1j * w * FB.L_VIA
    y = 1j * w * AL.C_PAD["0402"]                     # the part's far pad
    for c in t.get("next") or []:
        if is_jack(c):                                # a test jack, open in flight: its pin, trace and pad
            y = y + 1j * w * AL.TAP_FAR_PF * 1e-12
            continue
        zc = tree_z(bd, c, f, board)
        if zc is None:
            continue
        y = y + 1 / (AL.zin(line(f, c.get("copper_mm") or 0.0, board=board), zc) + 0j)
    return z + 1 / y


def _piece_key(c):
    r = lambda p: tuple(round(float(v), 3) for v in (p or ()))
    a, b = r(c.get("a")), r(c.get("b"))
    return (c.get("layer"), min(a, b), max(a, b))


def shunt_groups(shunts):
    """A junction's shunt trees, grouped by the arm copper they share (S2c, 2026-11-26): two parts on one arm (the
    ESD diode and the pad's last resistor, the POST and DET taps) were each given the whole arm, so its copper counted
    twice.  Returns [(shared_mm, [(shunt, own_mm)])]: the shared pieces once, from the junction to the node where the
    members part, then each member's own copper."""
    sh = [s for s in shunts if s.get("tree")]
    keys = [{_piece_key(c): float(c.get("len") or 0.0) for c in (s.get("copper") or []) if c.get("kind") == "line"} for s in sh]
    parent = list(range(len(sh)))

    def find(i):
        while parent[i] != i:
            i = parent[i]
        return i
    for i in range(len(sh)):
        for j in range(i + 1, len(sh)):
            if set(keys[i]) & set(keys[j]):
                parent[find(j)] = find(i)
    groups = {}
    for i in range(len(sh)):
        groups.setdefault(find(i), []).append(i)
    out = []
    for g in groups.values():
        if len(g) == 1:
            s = sh[g[0]]
            out.append((0.0, [(s, s.get("copper_mm") or 0.0)]))
            continue
        common = set.intersection(*(set(keys[i]) for i in g))
        shared = sum(keys[g[0]][k] for k in common)
        out.append((shared, [(sh[i], max((sh[i].get("copper_mm") or 0.0) - shared, 0.0)) for i in g]))
    return out


def els_abcd(bd, els, f, board=1.0):
    """ABCD of walked elements (lines, pads, series parts, junctions)."""
    w = 2 * np.pi * f
    mats = []
    for e in els:
        k = e["kind"]
        if k == "line":
            mats.append(line(f, e["len_mm"], e.get("w_mm"), e.get("gap_mm"), board))
        elif k == "pad":
            if not bd.B["fps"].get(e["ref"], {}).get("ref", "").startswith(("U", "J", "T")):
                mats.append(rp.shunt(1j * w * AL.C_PAD["0402"]))
        elif k == "part":
            zs = [z_of(bd, r, v, f) for r, v in zip(e["refs"], e["values"])]
            mats.append(rp.series(1 / sum(1 / z for z in zs)))
        elif k == "junction":
            y = np.zeros(len(f), complex)
            for shared_mm, members in shunt_groups(e["shunts"]):
                yx = np.zeros(len(f), complex)
                for s, own_mm in members:
                    cu = line(f, own_mm, board=board)
                    pad = 1j * w * AL.C_PAD["0402"]
                    zt = tree_z(bd, s["tree"], f, board)
                    arm = 1 / (pad + (1 / zt if zt is not None else 0))
                    yx = yx + 1 / AL.zin(cu, arm)
                y = y + (1 / AL.zin(line(f, shared_mm, board=board), 1 / yx) if shared_mm > 0 else yx)
            mats.append(rp.shunt(y))
        elif k in ("bend", "via"):
            continue
        else:
            raise SystemExit("els_abcd: %s" % e)
    return rp.cascade(*mats) if mats else rp.series(np.zeros(len(f), complex))


SMA_C = 0.1e-12                  # the old SMA launch (the brief's 0.1 pF), kept for --launch cap
# The SMA launches (S2c, 2026-11-26): S1b's openEMS models (sim/em_lib/launch_sma.py, data/launch_sma/NAME.s2p), true
# 50 ohm at both ports: port 1 the jack's coax at the board's top face, port 2 the 0.29/0.25 CPWG at the pad's edge,
# 1.0 mm from the pin.  The walked copper runs to the pin, so its last 1.0 mm is taken off (a line of -1.0 mm) and the
# launch put after it.  Lossless models; the Monte Carlo's "sma" draw is kept (same random sequence) but unused.
LAUNCH_DIR = os.path.join(HERE, "em_lib", "data", "launch_sma")
LAUNCH_TX = "pod_built_c"        # OUT A/B as built (compact model: 0.75 pF, 1.26 nH, 0.27 pF from the coax); None: SMA_C
LAUNCH_PAD_MM = 1.0
_LAUNCH = {}


def read_s2p(path):
    """(f, S (F, 2, 2)) of a 2-port Touchstone file (HZ/GHZ, S, RI/MA/DB, R 50)."""
    unit, fmt, z0 = 1.0, "MA", 50.0
    rows = []
    for ln in open(path):
        ln = ln.split("!")[0].strip()
        if not ln:
            continue
        if ln.startswith("#"):
            t = ln[1:].upper().split()
            unit = {"HZ": 1.0, "KHZ": 1e3, "MHZ": 1e6, "GHZ": 1e9}.get(t[0], 1e9)
            fmt = next((x for x in t if x in ("RI", "MA", "DB")), "MA")
            if "R" in t:
                z0 = float(t[t.index("R") + 1])
            continue
        rows.append([float(x) for x in ln.split()])
    a = np.array(rows)
    assert a.shape[1] == 9 and abs(z0 - 50.0) < 1e-9, path
    f = a[:, 0] * unit
    p, q = a[:, 1::2], a[:, 2::2]
    if fmt == "RI":
        v = p + 1j * q
    elif fmt == "MA":
        v = p * np.exp(1j * np.radians(q))
    else:
        v = 10 ** (p / 20) * np.exp(1j * np.radians(q))
    S = np.zeros((len(f), 2, 2), complex)
    S[:, 0, 0], S[:, 1, 0], S[:, 0, 1], S[:, 1, 1] = v[:, 0], v[:, 1], v[:, 2], v[:, 3]
    return f, S


def launch_s(f, name):
    """S (F, 2, 2) of the launch NAME on the grid f: interpolated on real and imaginary parts, with S = [[0, 1], [1, 0]]
    at DC, held flat above the file's last point."""
    key = (name, len(f), float(f[0]), float(f[-1]))
    if key not in _LAUNCH:
        fs, S = read_s2p(os.path.join(LAUNCH_DIR, name + ".s2p"))
        fs = np.concatenate([[0.0], fs])
        S = np.concatenate([np.array([[[0, 1], [1, 0]]], complex), S])
        out = np.zeros((len(f), 2, 2), complex)
        for i in range(2):
            for j in range(2):
                out[:, i, j] = np.interp(f, fs, S[:, i, j].real) + 1j * np.interp(f, fs, S[:, i, j].imag)
        _LAUNCH[key] = out
    return _LAUNCH[key]


def launch_abcd(f, name, from_board=True):
    """ABCD of the launch NAME: from the board's line to the coax (from_board) or from the coax to the line."""
    S = launch_s(f, name)
    if from_board:
        return FB.s_to_abcd(S[:, 1, 1], S[:, 1, 0], S[:, 0, 1], S[:, 0, 0])
    return FB.s_to_abcd(S[:, 0, 0], S[:, 0, 1], S[:, 1, 0], S[:, 1, 1])


# The taps on ATTIN_A as laid (S2c, 2026-11-26): S1b's openEMS model, sim/em_lib/data/touchstone/fp_taps.s4p (50 ohm;
# port 1 on the main line 0.5 mm before the junction (stub-section side), port 2 2.0 mm after it (attenuator side),
# ports 3/4 at R?40's and R?07's far pads, the resistors in the model).  It replaces the walked taps' junction and the
# 2.5 mm of line round it; port 3 sees the flight load beyond R?40 (the MMCX open: AL.TAP_FAR_PF), port 4 C?12 and
# R?08 to ground.  Modelled on channel A's copper; channel B's (a copy) takes the same.  TAPS_EM = False: the walk.
TAPS_EM = True
TAPS_S4P = os.path.join(HERE, "em_lib", "data", "touchstone", "fp_taps.s4p")
TAPS_PLANES = (0.5, 2.0)          # mm of the walked line before and after the junction that the model replaces
# S2d (coordinator, 2026-11-26): S1b's fp_taps_fixed.s4p, the taps as re-placed (R140 then R207, each pad 1 centred on
# the line, 1.24 mm apart; synthetic, sim/em_lib/footprints_em.py taps_fixed), is the default (--taps em); the as-laid
# fp_taps.s4p stays for comparisons (--taps em_laid).  Each model: its file, its planes (mm of line before its first
# tap and after its last) and the line between its taps.  taps_abcd() replaces the walk from its first tap junction
# less planes[0] to its last plus planes[1] (plus any of `inner` the walk lacks); where the walk is too short (the RC's
# 1.07 mm from LS5 to the junction, against the fixed model's 1.8) the model's extra line is kept and recorded
# (Path.taps_extra_mm, the output's taps.extra_mm).
TAPS_MODELS = {"fixed": dict(s4p="fp_taps_fixed.s4p", planes=(1.8, 1.8), inner=1.24),
               "laid": dict(s4p="fp_taps.s4p", planes=TAPS_PLANES, inner=0.0)}
TAPS_MODEL = "fixed"
_TAPS = {}
LEG_ABCD = None                   # S2d: a callable (path, f, k, board) -> ABCD of flip-flop leg k (0 Q, 1 Q-bar), or None



def read_snp(path, n):
    unit, z0, vals = 1.0, 50.0, []
    for ln in open(path):
        ln = ln.split("!")[0].strip()
        if not ln:
            continue
        if ln.startswith("#"):
            t = ln[1:].upper().split()
            unit = {"HZ": 1.0, "KHZ": 1e3, "MHZ": 1e6, "GHZ": 1e9}.get(t[0], 1e9)
            assert "RI" in t and abs(float(t[t.index("R") + 1]) - 50.0) < 1e-9, path
            continue
        vals += [float(x) for x in ln.split()]
    a = np.array(vals).reshape(-1, 1 + 2 * n * n)
    f = a[:, 0] * unit
    S = (a[:, 1::2] + 1j * a[:, 2::2]).reshape(-1, n, n)
    return f, S


def taps_em_abcd(f):
    """The taps' 2-port (port 1 to port 2) on the grid f, ports 3 and 4 terminated as in flight."""
    key = (TAPS_MODEL, len(f), float(f[0]), float(f[-1]))
    if key not in _TAPS:
        fs, S = read_snp(os.path.join(HERE, "em_lib", "data", "touchstone", TAPS_MODELS[TAPS_MODEL]["s4p"]), 4)
        Si = np.zeros((len(f), 4, 4), complex)
        for i in range(4):
            for j in range(4):
                Si[:, i, j] = np.interp(f, fs, S[:, i, j].real) + 1j * np.interp(f, fs, S[:, i, j].imag)
        w = 2 * np.pi * np.maximum(f, 1.0)
        z3 = 1 / (1j * w * AL.TAP_FAR_PF * 1e-12)                       # the MMCX's trace and open jack
        z4 = 1 / (1j * w * 10e-9) + 49.9 + 1j * w * (0.4e-9 + FB.L_VIA)   # C?12 10 nF, R?08 49.9 ohm, its via
        G = np.zeros((len(f), 2, 2), complex)
        G[:, 0, 0], G[:, 1, 1] = (z3 - 50) / (z3 + 50), (z4 - 50) / (z4 + 50)
        e, i = [0, 1], [2, 3]
        See, Sei, Sie, Sii = Si[:, e][:, :, e], Si[:, e][:, :, i], Si[:, i][:, :, e], Si[:, i][:, :, i]
        Sr = See + Sei @ G @ np.linalg.solve(np.eye(2)[None] - Sii @ G, Sie)
        _TAPS[key] = FB.s_to_abcd(Sr[:, 0, 0], Sr[:, 0, 1], Sr[:, 1, 0], Sr[:, 1, 1])
    return _TAPS[key]


class Path:
    """One channel: the source, the line to SW1, the four rows, the stub section and everything to the jack."""

    def __init__(self, bd, ch, res, rows_file, through):
        h = AL.CH_REF[ch]
        self.bd, self.ch, self.h = bd, ch, h
        self.ends = AL.Ends(bd, ch)
        self.rows = [AL.Row(bd, r, ch, res, rows_file, through) for r in BK.ORDER]
        legs = []
        for q, tp in (("11", "3"), ("10", "5")):
            legs.append(X.describe(bd, bd.walk(("U%s01" % h, q), ("T%s01" % h, tp), {}))[0])
        self.legs = legs
        tail = X.describe(bd, bd.walk(("U%s07" % h, BK.SW_RFC), ("U%s04" % h, "5"), {}))[0]
        self.taps = tail[len(self.ends.tail_els):]             # LS5's far pad on: the POST tap, the detector tap
        self.post = X.describe(bd, bd.walk(("U%s04" % h, "14"), ("J%s01" % h, "1"), {}))[0]

    def source(self, f, board=1.0, var=None):
        """(Vs, Zs) at balun pin 1 for +1 A into Q and -1 A into Q-bar (path_model.head_source's convention)."""
        var = var or {}
        w = 2 * np.pi * f
        nf = len(f)
        # nodes: 0 Q pin, 1 Qb pin, 2 balun pin 3, 3 pin 5, 4 winding node u, 5 balun pin 1
        Y = np.zeros((nf, 6, 6), complex)
        for k, (leg, (a, b)) in enumerate(zip(self.legs, ((0, 2), (1, 3)))):
            # S2d: LEG_ABCD(path, f, k, board), k 0 for Q and 1 for Q-bar, puts a modelled leg (Q pin to the balun pin)
            # in place of the walked one (sim/loopback_stub.py's re-planned legs)
            m = LEG_ABCD(self, f, k, board) if LEG_ABCD else els_abcd(self.bd, leg, f, board)
            y = abcd_to_y(m)
            for i, p in enumerate((a, b)):
                for j, q in enumerate((a, b)):
                    Y[:, p, q] += y[i, j]
        Yb = PM.balun_y(f, var.get("balun", {}), 0.0)
        idx = [4, 2, 3, 5]
        for i in range(4):
            for j in range(4):
                Y[:, idx[i], idx[j]] += Yb[:, i, j]
        for i, key in ((0, "rt_q"), (1, "rt_qb")):
            Y[:, i, i] += 1.0 / var.get(key, 50.0) + 1j * w * 0.4e-12
        Y[:, 4, 4] += 1e-9
        I = np.zeros((nf, 6, 1), complex)
        I[:, 0, 0], I[:, 1, 0] = 1.0, -1.0
        voc = np.linalg.solve(Y, I)[:, 5, 0]
        I2 = np.zeros((nf, 6, 1), complex)
        I2[:, 5, 0] = 1.0
        zs = np.linalg.solve(Y, I2)[:, 5, 0]
        return voc, zs

    def pieces(self, f, board=1.0, d=None, sec=None, var=None):
        d = d or {}
        var = var or {}
        a = self.ends.line_in(board)
        b = self.ends.tail(board, sec)
        taps = self.taps_abcd(f, board)
        pe = PM.pe_abcd(f, T, var.get("pe", {}))
        post = els_abcd(self.bd, self.post, f, board)
        if LAUNCH_TX:
            launch = rp.cascade(line(f, -LAUNCH_PAD_MM, board=board), launch_abcd(f, LAUNCH_TX))
        else:
            launch = rp.shunt(1j * 2 * np.pi * f * SMA_C * var.get("sma", 1.0))
        return a, rp.cascade(b, taps, pe, post, launch)

    def taps_abcd(self, f, board=1.0):
        """The walked taps (LS5's far pad to the attenuator's pin), or with TAPS_EM S1b's model in place of the junction
        and the line round it (TAPS_MODELS[TAPS_MODEL]: from the first tap junction less its planes[0] to the last plus
        its planes[1]; S2d)."""
        m = TAPS_MODELS[TAPS_MODEL]
        if not (TAPS_EM and os.path.exists(os.path.join(HERE, "em_lib", "data", "touchstone", m["s4p"]))):
            return els_abcd(self.bd, self.taps, f, board)
        J = [i for i, e in enumerate(self.taps) if e["kind"] == "junction"]
        before, middle, after = self.taps[:J[0]], self.taps[J[0]:J[-1] + 1], self.taps[J[-1] + 1:]
        inner_walk = sum(e["len_mm"] for e in middle if e["kind"] == "line")

        def trim(els, need, from_end):
            """Take up to `need` mm of line off one end of els (lines only; stops at anything else)."""
            els = list(els)
            got = 0.0
            for j in (range(len(els) - 1, -1, -1) if from_end else range(len(els))):
                e = els[j]
                if e["kind"] != "line" or got >= need - 1e-9:
                    break
                take = min(e["len_mm"], need - got)
                els[j] = dict(e, len_mm=e["len_mm"] - take)
                got += take
            return [e for e in els if not (e["kind"] == "line" and e["len_mm"] <= 1e-9)], got
        before, got_b = trim(before, m["planes"][0], True)
        after, got_a = trim(after, m["planes"][1] + max(m["inner"] - inner_walk, 0.0), False)
        self.taps_extra_mm = round(sum(m["planes"]) + m["inner"] - (got_b + inner_walk + got_a), 3)
        return rp.cascade(els_abcd(self.bd, before, f, board), taps_em_abcd(f), els_abcd(self.bd, after, f, board))

    def row_abcd(self, k, d, board, as_line=False):
        r = self.rows[k]
        w = 2 * np.pi * F12
        pad = rp.shunt(1j * w * FB.C_PAD_SW)
        if as_line:
            L = sum(e["len_mm"] for e in r.els if e["kind"] == "line") + sum(e.get("pitch_mm") or 0.0 for e in r.els
                                                                                if e["kind"] == "part")
            core = FB.cpwg(F12, L, board)
        else:
            core = r.abcd(d.get(BK.ORDER[k]), board)
        return rp.cascade(pad, core, pad)

    def response(self, on, board=1.0, d=None, sw=(None, None), sec=None, var=None, leak=None, base=False, block=False):
        """dict: s21 (balun pin 1 to the jack, 50 ohm), s11 (at balun pin 1), s22 (at the jack, the source behind it),
        h (the jack's voltage against path_model.V_REF), for the row `on` (index in BK.ORDER)."""
        d = d or {}
        f = F12
        rows = [self.row_abcd(k, d, board, as_line=(base and k == on)) for k in range(4)]
        if block:                                     # the selected row taken out: what gets round it
            rows[on] = rp.series(1e9 + 0j * F12)
        if leak is not None and not base:
            rows[on] = y_parallel(rows[on], leak)
        Sb = bank_s(rows, on, sw[0], sw[1])
        a, tail = self.pieces(f, board, d, sec, var)
        M = rp.cascade(a, s2_to_abcd(Sb), tail)
        s11, s21, s12, s22 = rp.s_params(M)
        vs, zs = self.source(f, board, var)
        gs = (zs - 50) / (zs + 50)
        s22s = s22 + s12 * s21 * gs / (1 - s11 * gs)
        h = PM.jack_v(vs, zs, M) / PM.V_REF
        return dict(s21=s21, s11=s11, s22=s22s, h=h)


# =====================================================================================================================
# 5. Metrics
# =====================================================================================================================
STOP_BANDS = [(3.7e9, 5.0e9), (5.0e9, 6.0e9), (6.0e9, 8.0e9), (8.0e9, 10.0e9), (10.0e9, 12.0e9)]
PASS = {"A": (10e6, 350e6), "B": (200e6, 1100e6), "C": (650e6, 1875e6), "D": (200e6, 1450e6)}


def db(x):
    return 20 * np.log10(np.maximum(np.abs(x), 1e-15))


def worst_in(f, y, lo, hi, fn=np.max):
    s = (f >= lo) & (f <= hi)
    return float(fn(y[s]))


def images(row, fb=3.75e9, upto=12e9):
    """The bands where the row's pass band images: k fb -+ the pass band, k = 1, 2, 3."""
    lo, hi = PASS[row]
    out = []
    for k in (1, 2, 3):
        for a, b in ((k * fb - hi, k * fb - lo), (k * fb + lo, k * fb + hi)):
            if a < upto:
                out.append((max(a, 3.7e9), min(b, upto)))
    return [x for x in out if x[1] > x[0]]


def row_metrics(f, r, rb, row):
    g, gb = db(r["s21"]), db(rb["s21"])
    rej = g - gb
    lo, hi = PASS[row]
    ps = (f >= lo) & (f <= hi)
    out = dict(mean_loss_db=round(float(-np.mean(g[ps])), 2), stop={}, images={}, rl_in_pass=round(float(-np.max(db(r["s11"])[ps])), 1),
               rl_out_pass=round(float(-np.max(db(r["s22"])[ps])), 1))
    for a, b in STOP_BANDS:
        out["stop"]["%.1f-%.1f" % (a / 1e9, b / 1e9)] = dict(rej_db=round(-worst_in(f, rej, a, b), 1),
                                                           s21_db=round(worst_in(f, g, a, b), 1))
    for a, b in images(row):
        out["images"]["%.2f-%.2f" % (a / 1e9, b / 1e9)] = dict(rej_db=round(-worst_in(f, rej, a, b), 1),
                                                             s21_db=round(worst_in(f, g, a, b), 1))
    for a, b in ((3.7e9, 6e9), (6e9, 12e9)):
        s = (f >= a) & (f <= b)
        out["s11_max_%g_%g" % (a / 1e9, b / 1e9)] = round(float(np.max(db(r["s11"])[s])), 1)
        out["s22_max_%g_%g" % (a / 1e9, b / 1e9)] = round(float(np.max(db(r["s22"])[s])), 1)
    return out, rej


def setup(board_path):
    if os.path.abspath(board_path) != os.path.abspath(COPY):
        shutil.copy2(board_path, COPY)
    bd = X.Board(COPY)
    PM.set_stack(bd.B["stack"])                     # (P31; S4) the vias' barrels on the board's own stack
    res = json.load(open(os.path.join(HERE, "integrated_filters", "results.json")))
    rows_file = json.load(open(AL.ROWS_FILE))
    through = {}
    for ref, fp in bd.B["fps"].items():
        if fp["value"] in BK.INLINE_PARTS:
            i, o = BK.INLINE_PARTS[fp["value"]]
            through[ref] = {i: o, o: i}
    return bd, res, rows_file, through


def run_one(args):
    """One channel and row: nominal (with the decomposition) and the Monte Carlo."""
    ch, k, n_mc, board_path, iso_slope = args
    global ISO_SLOPE
    ISO_SLOPE = iso_slope
    AL.F = F12
    bd, res, rows_file, through = setup_cached(board_path)
    P = Path(bd, ch, res, rows_file, through)
    row = BK.ORDER[k]
    f = F12
    r = P.response(k)
    rb = P.response(k, base=True)
    m, rej = row_metrics(f, r, rb, row)
    ideal = dict(ideal=True)
    r_row = P.response(k, sw=(ideal, ideal))
    rb_row = P.response(k, sw=(ideal, ideal), base=True)
    r_byp = P.response(k, block=True)
    lo, hi = PASS[row]
    ps = (f >= lo) & (f <= hi)
    ref = float(np.mean(db(r["s21"])[ps]))
    c = dict(s21=db(r["s21"]), s11=db(r["s11"]), s22=db(r["s22"]), h=db(r["h"]), rej=rej, base=db(rb["s21"]),
             rej_row_only=db(r_row["s21"]) - db(rb_row["s21"]), bypass=db(r_byp["s21"]) - db(rb["s21"]),
             supp=ref - db(r["s21"]))
    m["taps_extra_mm"] = getattr(P, "taps_extra_mm", None)     # S2d: the tap model's line beyond the walk's
    m["decomp"] = {}
    for a_, b_ in STOP_BANDS:
        key = "%.1f-%.1f" % (a_ / 1e9, b_ / 1e9)
        m["decomp"][key] = dict(row_only=round(-worst_in(f, c["rej_row_only"], a_, b_), 1),
                                round_the_row=round(-worst_in(f, c["bypass"], a_, b_), 1),
                                supp_below_pass=round(worst_in(f, c["supp"], a_, b_, np.min), 1))
    if n_mc:
        rng = np.random.default_rng(100 + k + (0 if ch == "A" else 50))
        rejs, s21s, s11s, s22s, supps = [], [], [], [], []
        for _ in range(n_mc):
            board = FB.vary_board(rng)
            d = {r_.row: AL.draws(rng, r_) for r_ in P.rows}
            sw = (vary_pe(rng), vary_pe(rng))
            sec = FB.vary_section(rng, board["pad_board"])
            var = dict(pe=dict(il_db=rng.uniform(-0.1, 0.1), ph_deg=rng.uniform(-1, 1)),
                       balun=dict(lm=rng.uniform(0.8, 1.2), il_db=rng.uniform(-0.1, 0.1), ph_deg=rng.uniform(-2, 2)),
                       rt_q=rng.uniform(45, 55), rt_qb=rng.uniform(45, 55), sma=rng.uniform(0.9, 1.1))
            x = P.response(k, board, d, sw, sec, var)
            xb = P.response(k, board, d, sw, sec, var, base=True)
            g = db(x["s21"])
            rejs.append(g - db(xb["s21"]))
            supps.append(float(np.mean(g[ps])) - g)
            s21s.append(g)
            s11s.append(db(x["s11"]))
            s22s.append(db(x["s22"]))
        rejs, s21s, s11s, s22s, supps = map(np.array, (rejs, s21s, s11s, s22s, supps))
        c.update(rej_mc_max=rejs.max(0), s21_mc_min=s21s.min(0), s21_mc_max=s21s.max(0), s11_mc_max=s11s.max(0),
                 s22_mc_max=s22s.max(0), supp_mc_min=supps.min(0))
        mcw = {}
        for a_, b_ in STOP_BANDS:
            key = "%.1f-%.1f" % (a_ / 1e9, b_ / 1e9)
            mcw[key] = dict(rej=round(-worst_in(f, rejs.max(0), a_, b_), 1),
                            supp=round(worst_in(f, supps.min(0), a_, b_, np.min), 1))
        for a_, b_ in images(row):
            mcw["img %.2f-%.2f" % (a_ / 1e9, b_ / 1e9)] = dict(rej=round(-worst_in(f, rejs.max(0), a_, b_), 1),
                                                             supp=round(worst_in(f, supps.min(0), a_, b_, np.min), 1))
        mcw["rl_in_pass_worst"] = round(float(-np.max(s11s.max(0)[ps])), 1)
        mcw["rl_out_pass_worst"] = round(float(-np.max(s22s.max(0)[ps])), 1)
        mcw["mean_loss_range_db"] = [round(float(-np.max(np.mean(s21s[:, ps], 1))), 2), round(float(-np.min(np.mean(s21s[:, ps], 1))), 2)]
        m["mc_worst"] = mcw
        m["mc_n"] = n_mc
    print(ch, row, "done", flush=True)
    return ch, row, m, c


_SETUP = {}


def setup_cached(board_path):
    if board_path not in _SETUP:
        _SETUP[board_path] = setup(board_path)
    return _SETUP[board_path]


def main():
    global ISO_SLOPE, COPY, LAUNCH_TX, TAPS_EM, TAPS_MODEL
    ap = argparse.ArgumentParser()
    ap.add_argument("--mc", type=int, default=300)
    ap.add_argument("--iso-slope", type=float, default=None, help="dB/decade of the switches' isolation above 8 GHz")
    ap.add_argument("--board", default=os.path.join(ROOT, "hardware", "DroneChirp-TXR.kicad_pcb"))
    ap.add_argument("--tag", default="")
    ap.add_argument("--jobs", type=int, default=5)
    ap.add_argument("--line", choices=("built", "design"), default="built",
                    help="built: S1's field-solved line (as_laid_rows.use_built_line); design: filters_bank's closed form")
    ap.add_argument("--copy", default=COPY,
                    help="the working copy of --board (default %(default)s, which the EM region models also read: "
                         "give another path when running on a board they were not built from)")
    ap.add_argument("--launch", default=LAUNCH_TX, help="the SMA launch: a data/launch_sma model, or cap (the old 0.1 pF)")
    ap.add_argument("--pads", choices=("em", "design"), default="em",
                    help="em: S1b's openEMS pad capacitance (as_laid_rows.use_em_pads); design: C_NODE / 2 an 0402 pad")
    ap.add_argument("--rows-file", default=AL.ROWS_FILE, help="the rows' values (default: tools/make_rows_revb.py's)")
    ap.add_argument("--taps", choices=("em", "em_laid", "walk"), default="em",
                    help="em: S1b's fp_taps_fixed.s4p, the taps re-placed on the line (TAPS_MODELS['fixed']); em_laid: "
                         "fp_taps.s4p, the RC's branch as laid; walk: the walked copper")
    ap.add_argument("--stubs", choices=("auto", "pod", "ecp5"), default="auto",
                    help="the stub section's inductors: auto (from the board's stub footprints), pod (3.75 Gb/s) or "
                         "ecp5 (5 Gb/s, DroneChirp-ECP5 sim/stubs_5g.py); as_laid_rows.use_stub_parts")
    ap.add_argument("--ltcc-em", choices=("deembed", "pins", "off"), default="deembed",
                    help="the LTCC filters by their openEMS footprints (as_laid_rows.use_ltcc_em; S2e)")
    a = ap.parse_args()
    AL.use_ltcc_em(a.ltcc_em)
    AL.ROWS_FILE = os.path.abspath(a.rows_file)
    TAPS_EM = a.taps in ("em", "em_laid")
    TAPS_MODEL = "laid" if a.taps == "em_laid" else "fixed"
    if a.pads == "em":
        AL.use_em_pads()
    COPY = os.path.abspath(a.copy)
    LAUNCH_TX = None if a.launch == "cap" else a.launch
    ISO_SLOPE = a.iso_slope
    if a.line == "built":
        AL.use_built_line()
    AL.use_stub_parts(AL.stub_set_of(a.board) if a.stubs == "auto" else a.stubs)
    shutil.copy2(a.board, COPY)
    f = F12
    out = dict(board=os.path.relpath(a.board, ROOT), board_mtime=os.path.getmtime(a.board), iso_slope=ISO_SLOPE,
               launch=LAUNCH_TX or "cap %.2f pF" % (SMA_C * 1e12), pads=dict(AL.PADS),
               rows_file=os.path.relpath(AL.ROWS_FILE, ROOT),
               taps="em (%s)" % TAPS_MODELS[TAPS_MODEL]["s4p"] if TAPS_EM else "walked",
               line=dict(AL.LINE), stubs=dict(AL.STUBS), ltcc_em=dict(AL.LTCC_EM),
               pe_on_fit=dict(x=list(map(float, _pe_on_fit()["x"])), rms=_pe_on_fit()["rms"]), channels={"A": {}, "B": {}})
    tasks = [(ch, k, a.mc, COPY, ISO_SLOPE) for ch in ("A", "B") for k in range(4)]
    if a.jobs > 1:
        import multiprocessing as mp
        with mp.get_context("fork").Pool(a.jobs) as pool:
            results = pool.map(run_one, tasks, chunksize=1)
    else:
        results = [run_one(t) for t in tasks]
    curves = {}
    for ch, row, m, c in results:
        out["channels"][ch][row] = m
        curves[(ch, row)] = c
    tag = a.tag or ("" if ISO_SLOPE is None else "_slope%g" % ISO_SLOPE)
    json.dump(out, open(OUT.replace(".json", tag + ".json"), "w"), indent=1, default=float)
    np.savez_compressed(os.path.join(BUILD, "tx_path_12g_curves%s.npz" % tag), f=f,
                        **{"%s_%s_%s" % (ch, row, k): v for (ch, row), c in curves.items() for k, v in c.items()})
    plot(f, curves, tag)
    report(out)


def report(out):
    for ch, rows in out["channels"].items():
        for row, m in rows.items():
            print("%s%s loss %.2f dB, RL in/out in band %.1f/%.1f" % (ch, row, m["mean_loss_db"], m["rl_in_pass"], m["rl_out_pass"]))
            for key, v in m["stop"].items():
                dc = m["decomp"][key]
                mc = m.get("mc_worst", {}).get(key, {})
                print("   %-9s rej %6.1f (row alone %6.1f, round it %6.1f) below pass %6.1f | MC worst rej %s, below pass %s" % (
                    key, v["rej_db"], dc["row_only"], dc["round_the_row"], dc["supp_below_pass"], mc.get("rej"), mc.get("supp")))


def plot(f, curves, tag=""):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    os.makedirs(IMG, exist_ok=True)
    fig, axs = plt.subplots(2, 2, figsize=(13, 8.5), sharex=True)
    for ax, row in zip(axs.flat, BK.ORDER):
        for ch, ls in (("A", "-"), ("B", ":")):
            c = curves[(ch, row)]
            ax.plot(f / 1e9, c["s21"], "C0" + ls, lw=1, label="S21 balun pin 1 to jack, ch %s" % ch)
            if "s21_mc_max" in c and ch == "A":
                ax.fill_between(f / 1e9, c["s21_mc_min"], c["s21_mc_max"], color="C0", alpha=0.15, lw=0, label="MC envelope (A)")
            ax.plot(f / 1e9, c["s11"], "C1" + ls, lw=0.8, label="S11 ch %s" % ch)
            ax.plot(f / 1e9, c["s22"], "C2" + ls, lw=0.8, label="S22 (source behind) ch %s" % ch)
        for k in (1, 2, 3):
            ax.axvline(3.75 * k, color="0.6", lw=0.6, ls="--")
        for a_, b_ in images(row):
            ax.axvspan(a_ / 1e9, b_ / 1e9, color="C3", alpha=0.07)
        ax.set_ylim(-140, 5)
        ax.set_title("row %s (%s)" % (row, AL.ROWBAND[row][1]))
        ax.grid(alpha=0.3)
        ax.set_ylabel("dB")
    axs[1, 0].set_xlabel("GHz")
    axs[1, 1].set_xlabel("GHz")
    axs[0, 0].legend(fontsize=7, loc="lower left")
    fig.suptitle("Transmit path as laid, 10 kHz-12 GHz (shaded red: the 3.75 Gb/s images of the row's band)")
    fig.tight_layout()
    p = os.path.join(IMG, "tx_path_12g_s%s.png" % tag)
    fig.savefig(p, dpi=110)
    print("wrote", os.path.relpath(p, ROOT))


if __name__ == "__main__":
    main()
