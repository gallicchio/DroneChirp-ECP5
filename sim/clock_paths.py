#!/usr/bin/env python3
"""clock_paths.py - the clock distribution as routed (the pod's 3.75 GHz; the ECP5 board's 5 GHz by its repo or --rate) (docs/SIMULATION_PLAN.md section 2, item 3).

LMX2572 RFoutA -> ADCLK944 CLK; ADCLK944 Q0/Q2 -> the TX flip-flops' CLK (U201, U301), Q1/Q3 -> the GNSS samplers'
(U710, U810).  Each leg is the routed copper from sim/net_path.py (via sim/pair_skew.Board.leg): every piece on its
own layer (outer: tx_path_12g.line at its width and gaps; In2/In3: asymmetric stripline, er 4.4), the vias as short
lines (their barrel at 60 ohm, er 4.4, and the barrel's unused stub below an inner layer as an open stub), the 100 ohm
pull-downs, the test and detector taps at their places, the 100 pF blocks, and the receiver.

Models (data sheets; what is assumed is marked):
- ADCLK944 output: LVPECL emitter follower; VO 600-960 mV single-ended static into 50 ohm (its table 2), its swing
  falling to 50 % at fmax 6.2 GHz min / 7.0 typ, taken as one pole (0.69 / 0.73 of static at 3.75 GHz); output
  resistance 10 ohm (5-20 assumed) behind 0.5 nH and 0.4 pF (assumed; no IBIS here yet).
- NB7V52M CLK input: 50 ohm (45-55, table) to VT, VT decoupled; 0.4 nH and 0.4 pF of package and pin (assumed).
  Needs VINPP >= 100 mV single-ended in differential mode, VCMR 1.05 V to VCC - 50 mV.
- ADCLK944 CLK input (RFoutA's receiver): 100 ohm across (50 ohm a side to VT), the same package assumption.
- LMX2572 RFoutA: not modelled as a source here (its level is set by OUTA_PWR); only the route's loss and match.
- The test tap (1 k to an MMCX, open in flight: 0.5 pF beyond it; 50 ohm in the lab) and the detector tap (470 ohm,
  10 nF, 49.9 ohm).

    ~/.local/micromamba/envs/em/bin/python sim/clock_paths.py [--board PATH]
Writes build/clock_paths.json and docs/images/sim/clock_paths.png.
"""
import argparse
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import em_region as ER          # noqa: E402
import filters_bank as FB       # noqa: E402
import pair_skew as PS          # noqa: E402
import rf_lines                 # noqa: E402
import rfparts as rp            # noqa: E402
import tx_path_12g as TP        # noqa: E402

OUT = os.path.join(ROOT, "build", "clock_paths.json")
IMG = os.path.join(ROOT, "docs", "images", "sim", "clock_paths.png")
# the clock: 3.75 GHz on the pod, 5 GHz on the ECP5 board (S2f, 2026-11-26: it was the pod's everywhere); --rate
FC = {"DroneChirp-TXR": 3.75e9, "DroneChirp-ECP5": 5.0e9}.get(PS.BOARD_NAME, 3.75e9)


def grid(fc):
    return np.unique(np.concatenate([np.linspace(0.1e9, 12e9, 239), [fc, 2 * fc, 3 * fc]]))


F = grid(FC)
C0 = 299792458.0
TAN_D = 0.02
# by role on this repo's board (pair_skew.find_pair), never by index (S2f, 2026-11-26)
LANES = {"TX clock, lane 0": PS.find_pair("clock", end="U201"), "TX clock, lane 1": PS.find_pair("clock", end="U301"),
         "sampler clock, lane 0": PS.find_pair("clock", end="U710"),
         "sampler clock, lane 1": PS.find_pair("clock", end="U810"),
         "RFoutA to the fanout": PS.find_pair("clock", start="U102", end="U103")}
for _name, _kw in (("U103 Q1 to the second fanout U1401", dict(start="U103", end="U1401")),     # the ECP5 board's
                   ("monitor sampler clock (U1401 Q2 to U1403)", dict(start="U1401", end="U1403"))):
    try:
        LANES[_name] = PS.find_pair("clock", **_kw)
    except KeyError:                                                        # not on this board (the pod)
        pass


def inner_line(f, mm, w, layer, er=4.4, tand=TAN_D, gap=None):
    """An In2/In3 track: S1b's field solve (sim/em_lib/lines.Library: In2/In3, 0.10-0.40 mm, with or without the
    layer's fill beside it), or the closed form below if TP.LINE_LIB is off or the grid has no point near it."""
    if TP.LINE_LIB and layer in ("In2.Cu", "In3.Cu", "In5.Cu"):
        g = None
        if gap:
            gs = [x for x in gap if x is not None and math.isfinite(x)]
            g = (sum(gs) / len(gs)) if len(gs) == 2 else None
            g = None if g is None or g >= 1.99 else g
        try:
            z, gam = TP.lib().zg(layer.split(".")[0], w, g, f)
            gl = gam * mm * 1e-3
            return np.array([[np.cosh(gl), z * np.sinh(gl)], [np.sinh(gl) / z, np.cosh(gl)]])
        except KeyError:
            pass
    return _inner_closed(f, mm, w, layer, er, tand)


def _inner_closed(f, mm, w, layer, er=4.4, tand=TAN_D):
    """Asymmetric stripline on In2 (In3's fill 0.2028 mm below, In1 0.4 above) or In3 (In2 0.2028 above, In4 0.4
    below)."""
    if PS.ZPL:                                      # (P31) an eight-layer board: In2/In5 between 0.2 / 0.2104 mm
        z, _ = rf_lines.stripline8_z0(w, er=er)
    else:
        z, _ = rf_lines.stripline_asym_z0(w, ER.S6["prepreg_mid"], ER.S6["core"], er=er)
    rs = np.sqrt(np.pi * np.maximum(f, 1.0) * 4e-7 * np.pi / 5.8e7) * 1.3          # roughness x1.3 (assumed)
    a_c = rs / (z * w * 1e-3)                                                        # both faces of the strip, Np/m
    a_d = np.pi * f * math.sqrt(er) * tand / C0
    g = (a_c + a_d + 1j * 2 * np.pi * f * math.sqrt(er) / C0) * mm * 1e-3
    return np.array([[np.cosh(g), z * np.sinh(g)], [np.sinh(g) / z, np.cosh(g)]])


def via(f, layers):
    """A via between two layers: the barrel as a 60 ohm line at er 4.4; below an inner layer, the barrel's unused
    length down to B.Cu as an open stub."""
    Z = PS.ZPL or ER.Z                              # (P31) the board's own planes on eight layers
    za, zb = Z[layers[0]], Z[layers[1]]
    span = abs(za - zb)
    m = rp.tline(f, 60.0, span * 1e-3, 4.4)
    inner = [l for l in layers if l not in ("F.Cu", "B.Cu")]
    if inner:
        stub = min(Z[inner[0]] - Z["B.Cu"], Z["F.Cu"] - Z[inner[0]])
        beta = 2 * np.pi * f * math.sqrt(4.4) / C0
        y = 1j * np.tan(beta * stub * 1e-3) / 60.0
        m = rp.cascade(m, rp.shunt(y))
    pad = rp.shunt(1j * 2 * np.pi * f * 0.04e-12)
    return rp.cascade(pad, m, pad)


def branch_z(f, b, lab=False):
    """A pad on the leg: a pull-down, a tap; its copper on to the part ignored if 0."""
    w = 2 * np.pi * f
    v = str(b["value"]).lower().replace("ohm", "")
    ref = b["pad"][0]
    if ref[0] == "C" and TP.PM.parse_value(b["value"]) >= 1e-9:     # a block into a matched load (the balun's leg)
        return 1j * w * 0.075e-12 + 1 / (rp.Capacitor(TP.PM.parse_value(b["value"])).z(f) + 50.0)
    if ref[0] == "D":                                # an ESD diode: 0.05 pF on 0.4 nH (path_model)
        return 1 / (1 / (1j * w * 0.05e-12) + 1j * w * 0.4e-9)
    if ref[0] != "R":
        return None
    r = float(v[:-1]) * 1e3 if v.endswith("k") else float(v)
    z = rp.Resistor(r).z(f)
    if r <= 120:                                     # the 100 ohm pull-down: to ground through its via
        z = z + 1j * w * 0.3e-9
    elif r >= 900:                                   # the 1 k test tap: an open MMCX (flight) or 50 ohm (lab)
        z = z + (50.0 if lab else 1 / (1j * w * 0.5e-12))
    else:                                            # the 470 ohm detector tap: 10 nF, then 49.9 ohm to ground
        z = z + rp.Capacitor(10e-9).z(f) + 49.9 + 1j * w * 0.3e-9
    y = 1j * w * 0.075e-12 + 1 / z                   # its pad on the leg
    if b["len_mm"] > 0.01:
        m = TP.line(f, b["len_mm"], 0.2, [0.3, 0.3])
        y = 1 / TP.AL.zin(m, 1 / y)
    return y


def leg_abcd(f, hops, lab=False, taps=True, tand=TAN_D):
    w = 2 * np.pi * f
    mats = []
    for h in hops:
        if "part" in h:                              # a series part on its pads: the AC block (or a tap's resistor)
            pad = rp.shunt(1j * w * 0.075e-12)
            v = str(h.get("value", "100pF"))
            z = (rp.Capacitor(TP.PM.parse_value(v)).z(f) if h["part"][0] == "C" else rp.Resistor(TP.AL._ohms(v)).z(f))
            mats += [pad, rp.series(z), pad]
            continue
        br = sorted([b for b in h["branches"] if taps or str(b["value"]) == "100"], key=lambda b: b["at_mm"])
        pos = 0.0
        for q in h["pieces"]:
            if q.get("via"):
                mats.append(via(f, q["layers"]))
                continue
            L = q["len_mm"]
            cuts = [b for b in br if pos - 1e-6 <= b["at_mm"] < pos + L - 1e-6]
            start = pos
            for b in cuts:
                seg = b["at_mm"] - start
                if seg > 1e-6:
                    mats.append(piece(f, q, seg, tand, start - pos))
                y = branch_z(f, b, lab)
                if y is not None:
                    mats.append(rp.shunt(y))
                start = b["at_mm"]
            if pos + L - start > 1e-6:
                mats.append(piece(f, q, pos + L - start, tand, start - pos))
            pos += L
        for b in br:                                 # a branch at the very end of a net
            if b["at_mm"] >= pos - 1e-6:
                y = branch_z(f, b, lab)
                if y is not None:
                    mats.append(rp.shunt(y))
    return rp.cascade(*mats)


# S2h, 2026-11-27: a pair's coupled copper (pair_skew.Board.pair's "coupled_mm") at its differential impedance, as the
# odd-mode half circuit (balanced drive): inner (In2/In3, 0.20 mm legs at 0.15 mm) 86 ohm from Layout agent 9's 2D
# solves (82-87; --zdiff-inner 82 is the corner), with the single line's propagation (stripline); outer at em_lib's
# pair_w0.2_g0.15_p0.35_m1 (98.6 ohm).  COUPLED = False restores the legs taken alone (the models to 2026-11-27).
COUPLED = True
ZDIFF = {"inner": 86.0, "outer": 98.6}
ZDIFF_INNER_8 = 100.1      # (P31; S4) an eight-layer board's inner pairs, 0.12/0.15 mm (em_lib lines_lib_JLC08161H-7628)


def _with_z(m, z_new):
    """The same line's ABCD (cosh/sinh of gamma l kept) at characteristic impedance z_new."""
    a, b, c = m[0, 0], m[0, 1], m[1, 0]
    z_old = np.sqrt(b / c)                           # the line's own Z (principal root: Re > 0)
    sh = b / z_old                                   # sinh(gamma l), its sign kept
    return np.array([[a, z_new * sh], [sh / z_new, a]])


# S5, 2026-12-01 (strategy review B, finding B5): pair copper with no plane on the layer next to it, at its own
# cross-section's field solve.  tools/pair_planes.py marks each piece's "runs" [(mm, class or None), ...] in the order
# the leg is walked (use_planes sets it up: --planes CLASSES.json), and PLANES holds each class's solved odd mode
# (Z_odd, gamma on f).  A class with no solve, and every run whose planes are there, is modelled as before.  PLANES
# None (the default): nothing changes.
PLANES = None
PLANES_USED = {}         # class -> mm modelled from its solve (both legs, every lane); "unsolved <class>" -> mm left as before


def use_planes(board, classes_json, name=None, patches=()):
    """Model the board's unreferenced pair copper from classes_json (tools/pair_planes.py --solve)."""
    global PLANES
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import pair_planes
    S = pair_planes.Scan(board, name or PS.BOARD_NAME, patches=patches, pairs=[])
    PS.ANNOTATE = S.annotate
    PLANES = json.load(open(classes_json))
    return S


def _class_abcd(f, name, mm, coupled=1.0):
    """`mm` of a leg on the class's cross-section: the share `coupled` as the pair's odd mode, the rest as the leg
    alone (where the legs part), each from its own solve."""
    c = PLANES[name]
    ff = np.array(c["f"])
    out = []
    for share, zk, gk in ((coupled, "z_odd", "gamma"), (1.0 - coupled, "z_se", "gamma_se")):
        if share * mm <= 1e-6:
            continue
        z = np.interp(f, ff, c[zk + "_re"]) + 1j * np.interp(f, ff, c[zk + "_im"])
        gl = (np.interp(f, ff, c[gk + "_re"]) + 1j * np.interp(f, ff, c[gk + "_im"])) * share * mm * 1e-3
        out.append(np.array([[np.cosh(gl), z * np.sinh(gl)], [np.sinh(gl) / z, np.cosh(gl)]]))
    return rp.cascade(*out)


def piece(f, q, mm, tand, off=0.0):
    """`mm` of the line piece q, starting `off` mm into it."""
    if PLANES is not None and q.get("runs"):
        parts, pos, q1 = [], 0.0, dict(q, runs=None)
        for d, nm in q["runs"]:
            a, b = max(pos, off), min(pos + d, off + mm)
            pos += d
            if b - a <= 1e-6:
                continue
            if nm is not None and nm in PLANES:
                cs = (min(1.0, q.get("coupled_mm", 0.0) / q["len_mm"]) if (COUPLED and q["len_mm"] > 1e-6) else 0.0)
                parts.append(_class_abcd(f, nm, b - a, cs))
                PLANES_USED[nm] = PLANES_USED.get(nm, 0.0) + (b - a)
            else:
                if nm is not None:
                    PLANES_USED["unsolved " + nm] = PLANES_USED.get("unsolved " + nm, 0.0) + (b - a)
                parts.append(piece(f, q1, b - a, tand))
        if pos < off + mm - 1e-3:                    # the runs fall short of the piece (rounding): the rest as before
            parts.append(piece(f, q1, off + mm - max(pos, off), tand))
        return rp.cascade(*parts)
    c = q.get("coupled_mm", 0.0) if COUPLED else 0.0
    if c > 1e-3 and q["len_mm"] > 1e-6:
        fr = min(1.0, c / q["len_mm"])
        zd = ZDIFF["outer" if q["layer"] in ("F.Cu", "B.Cu") else "inner"]
        q1 = dict(q, coupled_mm=0.0)
        parts = [_with_z(piece(f, q1, fr * mm, tand), zd / 2)]
        if (1 - fr) * mm > 1e-6:
            parts.append(piece(f, q1, (1 - fr) * mm, tand))
        return rp.cascade(*parts)
    if q["layer"] in ("F.Cu", "B.Cu"):
        g = q.get("gap") or [0.3, 0.3]
        g = [x if (x is not None and math.isfinite(x)) else 2.0 for x in g]
        return TP.line(f, mm, q["w_mm"], g, layer=q["layer"])
    return inner_line(f, mm, q["w_mm"], q["layer"], tand=tand, gap=q.get("gap"))


def driver(f, rs=10.0):
    w = 2 * np.pi * f
    return rs + 1j * w * 0.5e-9, 1j * w * 0.4e-12       # series impedance, pin admittance


def receiver_z(f, rt=50.0):
    w = 2 * np.pi * f
    zin = 1 / (1 / rt + 1j * w * 0.4e-12)
    return zin + 1j * w * 0.4e-9


def leg_response(f, hops, rs=10.0, rt=50.0, lab=False, taps=True, tand=TAN_D):
    """V at the receiver's termination per volt of the driver's open-circuit source; the driver pin's reflection
    (50 ohm reference) and the receiver's view back (its own reflection, the driver behind)."""
    M = leg_abcd(f, hops, lab, taps, tand)
    zs, ypin = driver(f, rs)
    Mfull = rp.cascade(rp.series(zs), rp.shunt(ypin), M)
    zl = receiver_z(f, rt)
    a, b, c, d = Mfull[0, 0], Mfull[0, 1], Mfull[1, 0], Mfull[1, 1]
    v2 = zl / (a * zl + b)                                 # V at the receiver's pin per Vs
    w = 2 * np.pi * f
    zterm = 1 / (1 / rt + 1j * w * 0.4e-12)
    v_t = v2 * zterm / zl                                  # across the 50 ohm, after the package L
    zin_drv = TP.AL.zin(M, zl)
    s11 = (zin_drv - 50) / (zin_drv + 50)
    # looking back from the receiver: the leg reversed, loaded by the driver
    zdrv = 1 / (1 / zs + ypin)
    Mr = np.array([[M[1, 1], M[0, 1]], [M[1, 0], M[0, 0]]])
    zback = TP.AL.zin(Mr, zdrv)
    s22 = (zback - 50) / (zback + 50)
    return dict(h=v_t, s11=s11, s22=s22, z_back=zback)


def at(f, x, f0):
    return x[np.argmin(abs(f - f0))]


def main():
    global FC, F, OUT, IMG
    ap = argparse.ArgumentParser()
    ap.add_argument("--board", default=PS.BOARD)
    ap.add_argument("--rate", type=float, default=None, help="the clock, Hz (default: the board's, %.2f GHz)" % (FC / 1e9))
    ap.add_argument("--out", default=None, help="the JSON (default build/clock_paths.json)")
    ap.add_argument("--img", default=None, help="the figure (default docs/images/sim/clock_paths.png)")
    ap.add_argument("--uncoupled", action="store_true", help="S2h: each leg alone, as the models to 2026-11-27 "
                    "(a coupled In2/In3 pair then counts as about 107 ohm)")
    ap.add_argument("--zdiff-inner", type=float, default=None, help="S2h: the coupled In2/In3 pair's Zdiff (default "
                    "86 ohm, Layout agent 9's 2D solves; 82 is the corner)")
    ap.add_argument("--planes", default=None, metavar="CLASSES.json", help="S5: model pair copper with no plane next "
                    "to it from tools/pair_planes.py --solve's classes")
    ap.add_argument("--plane-patch", nargs="*", default=[], metavar="LAYER:x0,y0,x1,y1", help="S5: with --planes, a "
                    "rectangle of fill added first (KiCad's frame): what a ground patch restores")
    a = ap.parse_args()
    if a.planes:
        use_planes(a.board, a.planes, patches=[(p.split(":")[0],) + tuple(float(v) for v in p.split(":")[1].split(","))
                                                for p in a.plane_patch])
    if a.uncoupled:
        globals()["COUPLED"] = False
    if a.zdiff_inner:
        ZDIFF["inner"] = a.zdiff_inner
    if a.rate:
        FC, F = a.rate, grid(a.rate)
    OUT, IMG = a.out or OUT, a.img or IMG
    bd = PS.Board(a.board)
    if PS.ZPL and not a.zdiff_inner:                # (P31; S4) eight layers: the 0.12/0.15 inner pair, fill 0.20 off
        ZDIFF["inner"] = ZDIFF_INNER_8
    out = dict(board=os.path.relpath(a.board, ROOT), clock_ghz=FC / 1e9, lanes={})
    curves = {}
    VO = dict(min=0.600, typ=0.780, max=0.960)
    g = FC / 1e9
    ROLL = dict(min=1 / math.sqrt(1 + (g / (6.2 / math.sqrt(3))) ** 2), typ=1 / math.sqrt(1 + (g / (7.0 / math.sqrt(3))) ** 2))
    for name, pair in LANES.items():
        try:
            hp, hn = bd.pair(pair[3], pair[4])
        except ValueError as e:                             # not routed on this board
            out["lanes"][name] = dict(skipped=str(e))
            print(name, "skipped:", e, flush=True)
            continue
        rx_diff = "fanout" in name                          # the ADCLK944's input: 50 ohm a side to VT
        cases = {}
        for case, (rs, rt, vo, roll, tand) in dict(typ=(10.0, 50.0, VO["typ"], ROLL["typ"], 0.02),
                                                    min=(20.0, 45.0, VO["min"], ROLL["min"], 0.025),
                                                    hi=(5.0, 55.0, VO["max"], ROLL["typ"], 0.015)).items():
            rp_ = leg_response(F, hp, rs, rt, tand=tand)
            rn_ = leg_response(F, hn, rs, rt, tand=tand)
            vs = vo * roll * (50 + rs) / 50                 # p-p of the fundamental, open circuit, per leg
            hP, hN = at(F, rp_["h"], FC), at(F, rn_["h"], FC)
            se_p, se_n = abs(vs * hP), abs(vs * hN)
            vdiff = abs(vs * (hP + hN))
            vcm = abs(vs * (hP - hN)) / 2
            cases[case] = dict(se_p_mVpp=round(1e3 * se_p, 1), se_n_mVpp=round(1e3 * se_n, 1),
                               diff_mVpp=round(1e3 * vdiff, 1), cm_mVpp=round(1e3 * vcm, 1),
                               skew_ps=round(float(np.angle(hP / hN) / (2 * np.pi * FC) * 1e12), 1),
                               margin_db=round(20 * math.log10(min(se_p, se_n) / 0.100), 1) if not rx_diff else None)
            if case == "typ":
                curves[name] = dict(hp=rp_["h"], hn=rn_["h"], s11p=rp_["s11"], s11n=rn_["s11"], s22p=rp_["s22"],
                                    s22n=rn_["s22"])
                refl = {}
                for f0 in (FC, 2 * FC, 3 * FC):
                    refl["%.2f GHz" % (f0 / 1e9)] = dict(
                        s11_p_db=round(float(TP.db(at(F, rp_["s11"], f0))), 1), s11_n_db=round(float(TP.db(at(F, rn_["s11"], f0))), 1),
                        s22_p_db=round(float(TP.db(at(F, rp_["s22"], f0))), 1), s22_n_db=round(float(TP.db(at(F, rn_["s22"], f0))), 1),
                        loss_p_db=round(float(-TP.db(at(F, rp_["h"], f0) * (50 + rs) / 50 * 1)), 2),
                        loss_n_db=round(float(-TP.db(at(F, rn_["h"], f0) * (50 + rs) / 50 * 1)), 2))
                # the taps' load: the same leg without its taps, and with a 50 ohm instrument on the test jack
                tp0 = leg_response(F, hp, rs, rt, taps=False)
                tpl = leg_response(F, hp, rs, rt, lab=True)
                taps = dict(flight_db=round(float(TP.db(hP / at(F, tp0["h"], FC))), 2),
                            lab_db=round(float(TP.db(at(F, tpl["h"], FC) / at(F, tp0["h"], FC))), 2),
                            lab_vs_flight_ps=round(float(np.angle(at(F, tpl["h"], FC) / hP) / (2 * np.pi * FC) * 1e12), 2))
        out["lanes"][name] = dict(cases=cases, reflections_typ=refl, taps_on_P=taps,
                                  branches=[(b["pad"][0], b["value"], b["at_mm"]) for h in hp + hn if "net" in h for b in h["branches"]])
        print(name, json.dumps(out["lanes"][name]), flush=True)
    try:
        out["crosstalk"] = crosstalk(bd)
    except ValueError as e:                                 # a lane not routed on this board
        out["crosstalk"] = dict(skipped=str(e))
    for k, v in out["crosstalk"].items():
        print("xtalk", k, v)
    if PLANES is not None:                          # (S5) what --planes modelled from its solves, mm over every leg walked
        out["planes"] = {k: round(v, 1) for k, v in sorted(PLANES_USED.items())}
        print("planes:", json.dumps(out["planes"]), flush=True)
    json.dump(out, open(OUT, "w"), indent=1, default=float)
    plot(curves)


def crosstalk(bd):
    """Lane-to-lane coupling from the routed geometry: every two segments of different clock lanes on one layer that
    run parallel (within 10 deg) side by side; backward coupling taken as Johnson's 1 / (1 + (D/H)^2) for a saturated
    length, scaled by |sin(beta L)| for the overlap L; summed in magnitude (a bound).  D: centre spacing; H: height over
    the nearest plane."""
    nets = {}
    for name, pair in LANES.items():
        if "fanout" in name:
            continue
        for leg in (pair[3], pair[4]):
            for h in bd.leg(leg):
                if "net" in h:
                    nets[h["net"].split("/")[-1]] = name
    # pair_skew's legs name nets by their short name, the board's segments by the full hierarchical one: match on the
    # short name (S2c: with the full name nothing matched, and the bound came back empty without a warning)
    segs = [dict(s, net=s["net"].split("/")[-1]) for s in bd.B["segs"] if s["net"].split("/")[-1] in nets]
    found = {nets[s["net"]] for s in segs}
    missing = sorted({v for v in nets.values()} - found)
    if not nets or missing:                              # a check that measures nothing must not pass
        raise RuntimeError("clock_paths.crosstalk: no routed segments for %s (legs' nets: %s)" %
                           (missing or "any lane", sorted(nets)))
    H = {"F.Cu": 0.2104, "B.Cu": 0.2104, "In2.Cu": 0.2028, "In3.Cu": 0.2028}
    if PS.ZPL:                                      # (P31) eight layers: In2/In5's nearer plane is 0.2 mm off
        H = {"F.Cu": 0.2104, "B.Cu": 0.2104, "In2.Cu": 0.2, "In5.Cu": 0.2}
    acc = {}
    for i, s in enumerate(segs):
        for t in segs[i + 1:]:
            la, lb = nets[s["net"]], nets[t["net"]]
            if la == lb or s["layer"] != t["layer"]:
                continue
            ax, ay = s["b"][0] - s["a"][0], s["b"][1] - s["a"][1]
            bx, by = t["b"][0] - t["a"][0], t["b"][1] - t["a"][1]
            La, Lb = math.hypot(ax, ay), math.hypot(bx, by)
            if La < 0.05 or Lb < 0.05:
                continue
            if abs(ax * by - ay * bx) / (La * Lb) > math.sin(math.radians(10)):
                continue
            ux, uy = ax / La, ay / La
            p = lambda q: (q[0] - s["a"][0]) * ux + (q[1] - s["a"][1]) * uy
            lo, hi = max(0.0, min(p(t["a"]), p(t["b"]))), min(La, max(p(t["a"]), p(t["b"])))
            if hi - lo < 0.05:
                continue
            mx, my = t["a"][0] - s["a"][0], t["a"][1] - s["a"][1]
            D = abs(mx * uy - my * ux)
            if D > 2.0:
                continue
            e = 3.45 if s["layer"] in ("F.Cu", "B.Cu") else 4.4
            beta = 2 * np.pi * FC * math.sqrt(e) / C0
            k = 1 / (1 + (D / H[s["layer"]]) ** 2) * abs(math.sin(beta * (hi - lo) * 1e-3))
            key = " / ".join(sorted((la, lb)))
            acc[key] = acc.get(key, 0.0) + k
    return {k: dict(coupling_db=round(20 * math.log10(v), 1), phase_error_ps=round(v / (2 * np.pi * FC) * 1e12, 2))
            for k, v in sorted(acc.items(), key=lambda kv: -kv[1])}


def plot(curves):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, axs = plt.subplots(1, 2, figsize=(13, 4.8))
    for i, (name, c) in enumerate(curves.items()):
        axs[0].plot(F / 1e9, TP.db(c["hp"] * 60 / 50), "C%d-" % i, lw=1, label=name + " P")
        axs[0].plot(F / 1e9, TP.db(c["hn"] * 60 / 50), "C%d:" % i, lw=1, label=name + " N")
        axs[1].plot(F / 1e9, TP.db(c["s22p"]), "C%d-" % i, lw=1)
        axs[1].plot(F / 1e9, TP.db(c["s22n"]), "C%d:" % i, lw=1)
    for ax in axs:
        for k in (1, 2, 3):
            ax.axvline(FC / 1e9 * k, color="0.6", lw=0.6, ls="--")
        ax.grid(alpha=0.3)
        ax.set_xlabel("GHz")
    axs[0].set_ylabel("V at the termination / V into 50 ohm at the driver (dB)")
    axs[0].set_ylim(-12, 2)
    axs[1].set_ylabel("reflection seen from the receiver, driver behind (dB)")
    axs[0].legend(fontsize=6.5, ncol=2)
    fig.suptitle("%.2f GHz clock legs as routed (typical case)" % (FC / 1e9))
    fig.tight_layout()
    fig.savefig(IMG, dpi=110)
    print("wrote", os.path.relpath(IMG, ROOT))


if __name__ == "__main__":
    main()
