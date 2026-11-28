#!/usr/bin/env python3
"""tap_branches.py - tap branches on fast lines, as planned or laid, each against the same taps with their line-side
pads on the line (the coordinator's tap rule).  S2d, 2026-11-26.

First written for the ECP5 board's remaining taps (DroneChirp-ECP5 docs/HANDOFF_ROUTING.md section 10.8, the table
"The remaining taps"); the flip-flop legs' trees are data (GEOM, or --geom FILE), so the same code takes the pod's legs
at 3.75 Gb/s and a tap helper's re-plans.

Every branch is a circuit tree hung on its line's node: F.Cu lines from sim/em_lib's field-solved library
(tx_path_12g.line, the 0.25 mm gap to the pour assumed), each pad at S1b's openEMS land capacitance (0402 0.102 pF,
0603 0.222 pF; as_laid_rows.use_em_pads), resistors with 0.4 nH / 0.03 pF (rfparts), the chokes from filters_bank's
Murata families, the F-to-In2 via from S1b's fit (0.26 nH, 0.29 pF).  "Ideal" is the same parts with every tap's
line-side pad on the node and no copper between.

Judged:
- **the land spec** (SIMULATION_PLAN.md 5: a land on an RF or clock path at or below -20 dB to 6 GHz): the branch's
  excess over the ideal, as the change in the reflection the node's shunt puts on a matched 50 ohm line,
  |G(y_planned) - G(y_ideal)|, G(y) = -y Z0 / (2 + y Z0);
- **the flip-flop legs** (FFQ / FFQB): the leg's S21 from the NB7V52M's Q to the balun, planned against ideal, to
  1.5 x the bit rate; the transmitted eye at the balun and the loopback eye at the receiver behind the HD3SS3212
  (150 mV differential and 0.30 UI asked, as serdes_eye's GTP RX), PRBS7 at the board's bit rate (ECP5 5 Gb/s, pod
  3.75 Gb/s);
- **the GNSS samplers' D taps** (ECP5): the D node's level and return loss at 1.16-1.61 GHz, planned against ideal.

A tree (JSON): {"parts": [["pad", "0603"], ["choke"], ["pad", "0402"], ["tap", 20, "loop"], ...],
                "arms": [{"lines": [[mm, w_mm], ...], "node": {...}}], "loop": true}
where a tap's far side is "loop" (R?05/R?06: C?08 -> the HD3SS3212 -> the RX), "inj" (R?84/R?85: the GNSS injection),
"tp" (a test jack, open in flight) or "det"; "loop": true marks the node whose voltage feeds the loopback tap.  A leg:
{"pre": [[mm, w], ...] (Q pin to the node), "post_mm": mm from the block to the balun, "loop_mm": C?08 to the mux
(default 10), "planned": tree, "ideal": tree}.

Assumed, not from a board: the balun leg as 25 ohm (differential mode of the 1:1 ETC1-1-13); the loopback line from
C?08 to the mux 10 mm of 0.20 mm, then (ECP5) 30 mm of 50 ohm to the DCU's RX or (pod) serdes_eye's Brain-1 side
(QTH and 40 mm) to the GTP's RX, 50 ohm a leg; the NB7V52M's Q: 50 ohm to VCC inside, 0.4 pF, 300 mV a leg into
50 ohm (minimum), 30 ps 20-80 % edges; the CLK_MON output (U103 Q3): 50 ohm, 0.5 pF; the detector U1405 behind C1434
as 1 k || 0.5 pF; MMCX test jacks open in flight (AL.TAP_FAR_PF); the sampler's D 50 ohm to VTD with 0.4 pF.

    ~/.local/micromamba/envs/em/bin/python sim/tap_branches.py [--board ecp5|pod] [--geom FILE] [--tag T]
Writes <board repo>/build/tap_branches<T>.json and its figure (ECP5 docs/images/ecp5/sim/, pod docs/images/sim/).
"""
import argparse
import copy
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import as_laid_rows as AL       # noqa: E402
import filters_bank as FB       # noqa: E402
import rfparts as rp            # noqa: E402
import serdes_eye as SE         # noqa: E402
import tx_path_12g as TP        # noqa: E402

REPO = {"ecp5": ROOT if os.path.basename(ROOT) == "DroneChirp-ECP5" else os.path.join(os.path.dirname(ROOT), "DroneChirp-ECP5"),
        "pod": ROOT if os.path.basename(ROOT) == "DroneChirp-TXR" else os.path.join(os.path.dirname(ROOT), "DroneChirp-TXR")}
IMG = {"ecp5": os.path.join("docs", "images", "ecp5", "sim"), "pod": os.path.join("docs", "images", "sim")}
F = np.arange(5e6, 12e9 + 1, 5e6)
W = 2 * np.pi * F
Z0 = 50.0
L_VIA_F2IN2 = (0.2563e-9, 0.2886e-12)       # S1b: via_f2in2 compact fit (L, then C on the In2 side)
CFG = dict(board="ecp5", rate=5e9, loop_mm=10.0,
           c08=100e-9, c08_esl=0.30e-9, c08_tand=1e-3,   # C?08, the loopback DC block (S2e: 1 uF studied)
           feed="full")                                   # the legs' DC feed (choke_z; "s2d" = S2d's two stages)


def ln(mm, w):
    return TP.line(F, mm, w, [0.25, 0.25])


def zl_of(m, z):
    return AL.zin(m, z)


def vt(m, zload):
    """V out / V in of a 2-port (ABCD m) into zload."""
    return zload / (m[0, 0] * zload + m[0, 1])


def res(r):
    return rp.Resistor(r).z(F)


def cap(c):
    return rp.Capacitor(c).z(F)


def c08():
    """C?08 (the loopback DC block) from CFG: 100 nF 0402 as built (rfparts' 0.30 nH, tan d 1e-3)."""
    return rp.Capacitor(CFG["c08"], esl=CFG["c08_esl"], tand=CFG["c08_tand"]).z(F)


def pad(size="0402"):
    return 1j * W * AL.C_PAD[size]


def par(*zs):
    return 1 / sum(1 / z for z in zs)


def open_jack():
    return 1 / (1j * W * AL.TAP_FAR_PF * 1e-12)


def chip_pin(c=0.5e-12):
    return 1 / (1j * W * c)


# ------------------------------------------------------------------------------------------------- the far networks
def rx_path(y_branch=None):
    """From the HD3SS3212's far side to the receiver: ECP5, 30 mm of 50 ohm to the DCU; pod, the Brain-1 side
    (serdes_eye.carrier: the QTH and 40 mm) to the GTP.  y_branch (ECP5; S2h): a shunt admittance on the line
    MUX_T_MM from the mux's pin (the 1 k bias branch's T on G?_MUX_P, mux_bias_branch)."""
    if CFG["board"] == "ecp5" and y_branch is not None:
        return rp.cascade(SE.mux(F), TP.line(F, MUX_T_MM, None), rp.shunt(y_branch), TP.line(F, 30.0 - MUX_T_MM, None))
    return rp.cascade(SE.mux(F), TP.line(F, 30.0, None) if CFG["board"] == "ecp5" else SE.carrier(F))


def z_rx():
    return 1 / (1 / 50.0 + 1j * W * 0.3e-12)


def loopback_far(on):
    """C?08 (CFG c08) -> CFG loop_mm (the leg's "loop_mm", default 10) of 0.20 mm -> the HD3SS3212 -> the RX
    (on: 50 ohm; off: the mux pin, 0.5 pF)."""
    z = zl_of(rx_path(), z_rx()) if on else chip_pin(0.5e-12)
    return c08() + 1 / (pad() + 1 / zl_of(ln(CFG["loop_mm"], 0.20), z))


def injection_far():
    """R?84/R?85's far side: C?25 (1 nF) -> G?_INJP: C?27 0.3 pF to ground || R?13 1.8 k into the sampler's D (50 ohm)."""
    return cap(1e-9) + 1 / (pad() + 1 / par(cap(0.3e-12), res(1800.0) + 50.0))


def tp_far():
    """A test-point resistor's far side: its block (ignored) and the MMCX, open in flight."""
    return 1 / (pad() + 1 / open_jack())


def det_far():
    """CLK_MON's detector tap: R1430 49.9 ohm || C1434 -> the detector (1 k || 0.5 pF)."""
    return par(res(49.9), cap(10e-9) + par(res(1000.0), chip_pin(0.5e-12)))


def choke_z():
    """L?86 / L?89: 100 nH 0603 (LQW18AN), then L?87 330 nH || R?87 680 ohm, then (CFG feed "full", S2e) L?88
    10 uH LQH2MCN100K02L || R?88 680 ohm with bias_lb's 0.15 pF of pads at that junction, to +2V5_CML's 100 nF (AC
    ground).  Both boards build all three stages.  CFG feed "s2d" stops after L?87 as S2d's model did: 27 ohm at
    10 MHz against the full feed's 479, which raised row A's RX_SEL-state floor from 0.5 to 0.7 dB (loopback_stub)."""
    lz = FB.part_model("L", "LQW18AN")(100e-9).z(F)
    z2 = par(res(680.0), 1j * W * 330e-9)
    if CFG.get("feed", "full") == "s2d":
        return lz + z2
    import bias_lb as BL
    z3 = par(res(680.0), BL.PARTS["LQH2MCN100K02L"][0].z(F))
    return lz + par(1 / (1j * W * BL.C_PAD), z2 + z3)


def tap(r, far, size="0402"):
    """A tap's impedance from its line-side pad's node, the pad excluded: R, its far pad, what lies beyond."""
    return res(r) + 1 / (pad(size) + 1 / far)


# --------------------------------------------------------------------------------------------- trees, as data
def part_y(p, loop_on):
    k = p[0]
    if k == "pad":
        return pad(p[1] if len(p) > 1 else "0402")
    if k == "choke":
        return 1 / choke_z()
    if k == "tap":
        far = {"loop": lambda: loopback_far(loop_on), "inj": injection_far, "tp": tp_far, "det": det_far}[p[2]]()
        return 1 / tap(float(p[1]), far)
    raise ValueError(p)


def tree_y(node, loop_on):
    """(y at the node, V at the node marked "loop" per V at this node; None if not below)."""
    y = sum((part_y(p, loop_on) for p in node.get("parts", [])), 0 * W + 0j)
    t_loop = (1.0 + 0 * W) if node.get("loop") else None
    for a in node.get("arms", []):
        yc, tc = tree_y(a["node"], loop_on)
        z = 1 / yc
        t = 1.0 + 0 * W
        for mm, w in reversed(a["lines"]):
            m = ln(mm, w)
            t = vt(m, z) * t
            z = zl_of(m, z)
        y = y + 1 / z
        if tc is not None:
            t_loop = t * tc
    return y, t_loop


def T(parts, arms=(), loop=False):
    return dict(parts=[list(p) for p in parts], arms=list(arms), loop=loop)


def A(lines, node):
    return dict(lines=[list(x) for x in lines], node=node)


P4, P6, CH = ("pad", "0402"), ("pad", "0603"), ("choke",)
# The ECP5 board's legs as planned (HANDOFF_ROUTING.md 10.8): Q at C?09.1: the choke 1.20 mm of 0.40 mm out, R?05 a
# further 1.60 mm, R?84 2.50 mm of 0.20 mm on from R?05.2, R14?1 0.70 mm on; Q-bar at C?11.1: the choke, R?06, and R?85
# by the router's detour (A 17 mm, B 46 mm) of 0.20 mm from the choke/R?06 corner.
_Q_IDEAL = T([P6, CH, P4, ("tap", 20, "loop"), P4, ("tap", 330, "inj"), P4, ("tap", 1000, "tp")], loop=True)
_QB_IDEAL = T([P6, CH, P4, ("tap", 20, "loop"), P4, ("tap", 330, "inj")], loop=True)
_Q_PLAN = T([], [A([(1.20, 0.40)], T([P6, CH], [A([(1.60, 0.40)], T([P4, ("tap", 20, "loop")], [
    A([(2.50, 0.20)], T([P4, ("tap", 330, "inj")], [A([(0.70, 0.20)], T([P4, ("tap", 1000, "tp")]))]))], loop=True))]))])


def _qb_plan(detour):
    return T([], [A([(1.20, 0.40)], T([P6, CH], [A([(1.60, 0.40)], T([P4, ("tap", 20, "loop")], [
        A([(detour, 0.20)], T([P4, ("tap", 330, "inj")]))], loop=True))]))])


_PRE = [[1.40, 0.20], [0.79, 0.29]]
GEOM = {
    "ecp5": {ch: {"Q": dict(pre=_PRE, post_mm=0.5, planned=_Q_PLAN, ideal=_Q_IDEAL),
                  "Q-bar": dict(pre=_PRE, post_mm=0.5, planned=_qb_plan(det), ideal=_QB_IDEAL)}
             for ch, det in (("A", 17.0), ("B", 46.0))},
    "pod": None,        # the pod fix agent's round-B legs, when sent (--geom FILE, the same form)
}


# ------------------------------------------------------------------------------------------------------ the measures
def excess(yp, yi):
    """The change in the reflection the node's shunt puts on a matched 50 ohm line, planned against ideal:
    |G(yp) - G(yi)|, G(y) = -y Z0 / (2 + y Z0) (bounded; a bare land's own reflection is G of its pad)."""
    g = lambda y: -y * Z0 / (2 + y * Z0)
    return 20 * np.log10(np.maximum(np.abs(g(yp) - g(yi)), 1e-12))


def worst(f, g, lo, hi):
    s = (f >= lo) & (f <= hi)
    i = int(np.argmax(g[s]))
    return round(float(g[s][i]), 1), round(float(f[s][i] / 1e9), 2)


def ff_leg_h(y_tree, pre, post_mm):
    """V at the node and at the balun leg (25 ohm) per volt of the Q's open-circuit source (50 ohm, 0.4 pF inside):
    the Q pin -> pre -> the node (the taps) -> C?09 (10 nF) and its far pad -> post_mm of 0.29 mm -> 25 ohm."""
    zsrc = 1 / (1 / 50.0 + 1j * W * 0.4e-12)
    m_pre = rp.cascade(*[ln(mm, w) for mm, w in pre])
    post = rp.cascade(rp.series(cap(10e-9)), rp.shunt(pad()), ln(post_mm, 0.29))
    zb = 25.0 + 0j * W
    znode = 1 / (1 / zl_of(post, zb) + y_tree)
    M = rp.cascade(rp.series(zsrc), m_pre)
    vnode = vt(M, znode)
    return vnode, vnode * vt(post, zb)


def ff_rx_h(vnode, t_loop):
    """V at the RX (50 ohm) per volt of the Q's open-circuit source: the loop node (t_loop from the leg's node), R?05
    (20 ohm), C?08, 10 mm, the mux, the RX path."""
    zt = 1 / (pad() + 1 / loopback_far(True))
    v_far = vnode * t_loop * zt / (res(20.0) + zt)
    m = rp.cascade(rp.series(c08()), ln(CFG["loop_mm"], 0.20), rx_path())
    return v_far * vt(m, z_rx())


def eye_of(hp, hn, vleg_oc=0.600, vth=None):
    """The differential eye (height V, width s) of a PRBS7 through H(P) and H(N) at CFG's bit rate, each leg's source
    +-vleg_oc/2 open circuit (300 mV a leg into 50 ohm: 600 mV open), 30 ps edges (serdes_eye's waveform and eye)."""
    keep = (SE.UI, SE.TR_2080, SE.VTH)
    SE.UI, SE.TR_2080 = 1 / CFG["rate"], 30e-12
    SE.VTH = vth if vth is not None else 0.0
    bits = SE.prbs7(127 * 4)
    vp = SE.waveform(bits, hp, F) * vleg_oc / 2
    vn = -SE.waveform(bits, hn, F) * vleg_oc / 2
    h, width, _ = SE.eye(vp - vn, bits)
    SE.UI, SE.TR_2080, SE.VTH = keep
    return float(h.max()), width


def legs(geom, out, curves):
    rate = CFG["rate"]
    ui_ps = 1e12 / rate
    for ch, g in geom.items():
        for loop_on in (False, True):
            tag = "loopback %s" % ("selected" if loop_on else "off")
            r, H = {}, {}
            for leg in ("Q", "Q-bar"):
                d = g[leg]
                CFG["loop_mm"] = float(d.get("loop_mm", 10.0))
                (yp, tp), (yi, ti) = tree_y(d["planned"], loop_on), tree_y(d["ideal"], loop_on)
                x = excess(yp, yi)
                vn_p, vb_p = ff_leg_h(yp, d["pre"], d["post_mm"])
                vn_i, vb_i = ff_leg_h(yi, d["pre"], d["post_mm"])
                H[leg] = dict(bp=vb_p, bi=vb_i, rp=ff_rx_h(vn_p, tp) if tp is not None else None,
                              ri=ff_rx_h(vn_i, ti) if ti is not None else None)
                d21 = 20 * np.log10(np.abs(vb_p) / np.abs(vb_i))
                s = F <= 1.5 * rate
                r[leg] = dict(excess_reflection_worst_0_6_db=worst(F, x, 0, 6e9), land_spec_db=-20.0,
                              land_pass=bool(worst(F, x, 0, 6e9)[0] <= -20.0),
                              s21_change_worst_to_1p5_rate_db=round(float(d21[s][np.argmax(np.abs(d21[s]))]), 2),
                              s21_change_at_half_rate_db=round(float(np.interp(rate / 2, F, d21)), 2),
                              s21_change_at_rate_db=round(float(np.interp(rate, F, d21)), 2))
                curves["%s %s %s" % (ch, tag, leg)] = (x, d21)
            hp, _ = eye_of(H["Q"]["bp"], H["Q-bar"]["bp"])
            hi, _ = eye_of(H["Q"]["bi"], H["Q-bar"]["bi"])
            r["balun eye (planned / ideal)"] = dict(height_mV=[round(1e3 * hp, 1), round(1e3 * hi, 1)],
                                                     height_change_db=round(20 * math.log10(max(hp, 1e-6) / hi), 2))
            if loop_on and H["Q"]["rp"] is not None and H["Q-bar"]["rp"] is not None:
                rx = {}
                for nm, kp, kb in (("planned", "rp", "rp"), ("ideal", "ri", "ri")):
                    h, w = eye_of(H["Q"][kp], H["Q-bar"][kb], vth=0.075)
                    rx[nm] = dict(height_mV=round(1e3 * h, 1), width_ps=round(w * 1e12, 1))
                rx["asked"] = "150 mV differential over 0.30 UI (%.0f ps) at the RX" % (0.3 * ui_ps)
                rx["pass"] = bool(rx["planned"]["width_ps"] >= 0.3 * ui_ps)
                r["loopback eye at the RX"] = rx
            out["branches"]["flip-flop legs, channel %s, %s" % (ch, tag)] = r
            print(ch, tag, json.dumps(r), flush=True)


# ------------------------------------------------------------------------------------- the ECP5 board's other taps
def clkmon_p_tree(planned, l1=0.85, l2=1.0):
    """At R117.1 (the line's end; R117 100 ohm to ground is the line's own load): C1433 (l1 of 0.20 mm), then R1429
    (220 ohm; C1433.2 to R1429.1 l2 of 0.20 mm; 0: pad to pad) into DCLK_T: R1430 49.9 ohm || C1434 -> the detector."""
    z29 = tap(220.0, det_far())
    if not planned:
        return pad() + 1 / (cap(100e-12) + 1 / (pad() + pad() + 1 / z29))
    y2 = pad() + (1 / zl_of(ln(l2, 0.20), 1 / (pad() + 1 / z29)) if l2 > 0 else pad() + 1 / z29)
    yc = pad() + 1 / (cap(100e-12) + 1 / y2)
    return 1 / zl_of(ln(l1, 0.20), 1 / yc) if l1 > 0 else yc


def clkmon_n_tree(planned, l1=0.60):
    """At R118.1: R1440 (470 ohm TP) by l1 of 0.20 mm."""
    z40 = tap(470.0, tp_far())
    if not planned:
        return pad() + 1 / z40
    return 1 / zl_of(ln(l1, 0.20), 1 / (pad() + 1 / z40))


def sampler_d_tree(planned):
    """At the D via's pad: R?13 (1.8 k injection; 0.4 mm of 0.20 mm to R?13.2) and R?19 (1 k TP; 0.36 mm on, pad to
    pad).  R?13's far side: C?25 1 nF and C?27 0.3 pF (to ground) -> the injection's 330 ohm."""
    z13 = tap(1800.0, par(cap(0.3e-12) + 0 * W, cap(1e-9) + 330.0))
    z19 = tap(1000.0, tp_far())
    if not planned:
        return pad() + 1 / z13 + pad() + 1 / z19
    y2 = pad() + 1 / z13 + 1 / zl_of(ln(0.36, 0.20), 1 / (pad() + 1 / z19))
    return 1 / zl_of(ln(0.40, 0.20), 1 / y2)


def detector_change():
    """dB at DCLK_T, planned against ideal, for the same voltage at R117.1 (the tap's own arm only)."""
    zd = 1 / (pad() + 1 / det_far())
    out = []
    for planned in (True, False):
        stage = [ln(0.85, 0.20)] if planned else []
        stage += [rp.shunt(pad()), rp.series(cap(100e-12)), rp.shunt(pad())]
        stage += [ln(1.0, 0.20)] if planned else []
        stage += [rp.shunt(pad()), rp.series(res(220.0))]
        out.append(np.abs(vt(rp.cascade(*stage), zd)))
    return 20 * np.log10(out[0] / out[1])


def sampler_level(planned):
    """|V at D| for 1 V open circuit at the line's far end (50 ohm source, In2 line taken as matched): the via (S1b's
    fit), the node with the taps, 1.05 mm of 0.25 mm F.Cu, D (50 ohm || 0.4 pF)."""
    lv, cv = L_VIA_F2IN2
    zd = 1 / (1 / 50.0 + 1j * W * 0.4e-12)
    m = rp.cascade(rp.series(50.0 + 0j * W), rp.series(1j * W * lv), rp.shunt(1j * W * cv),
                   rp.shunt(sampler_d_tree(planned)), ln(1.05, 0.25))
    return 20 * np.log10(np.abs(vt(m, zd)))


# S2h, 2026-11-26: G0_MUX_P's 1 k bias branch to R717.1 on the ECP5's P30 copper (trial p30b; gen/revb_plan's
# p30_escapes): from the trunk's T (about 2 mm from U711.4), the router's F.Cu join (taken as 0.5 mm), a 0.3 mm via
# to B.Cu, about 2.33 mm under G1_D, a 0.3 mm via back up, 0.77 mm of 0.20 mm F.Cu north into R717.1; R717.2 is on GND.
# 3.6 mm in all.  The vias: em_lib's f2b compact fit (shunt 0.0997 pF, series 0.356 nH; S1's 0.45 mm via, so a bound
# for the 0.3 mm ones).  The B.Cu run is taken as the F.Cu line (B.Cu over In4 mirrors F.Cu over In1).
VIA_F2B = (0.3562e-9, 0.0997e-12)
MUX_T_MM = 2.0
MUX_HOP = dict(join=0.5, b=2.33, f=0.77, w=0.20)


def via_f2b():
    lv, cv = VIA_F2B
    return rp.cascade(rp.shunt(1j * W * cv), rp.series(1j * W * lv))


def mux_bias_y(kind, r=1000.0, hop=MUX_HOP):
    """The admittance R717's branch puts on G0_MUX_P at its T: "ideal" R717.1's pad on the line; "hop" the p30b plan
    (F join, via, B.Cu, via, F into R717.1); "f<mm>" a plain F.Cu branch of that length (the old one: f2.4)."""
    y_r = pad() + 1 / res(r)                           # R717.1's pad, the 1 k, R717.2's pad on GND
    if kind == "ideal":
        return y_r
    if kind.startswith("f"):
        return 1 / zl_of(ln(float(kind[1:]), hop["w"]), 1 / y_r)
    m = rp.cascade(ln(hop["join"], hop["w"]), via_f2b(), ln(hop["b"], hop["w"]), via_f2b(), ln(hop["f"], hop["w"]))
    return 1 / zl_of(m, 1 / y_r)


def mux_rx_h(y_branch, src_mm=10.0):
    """V at the DCU (50 ohm || 0.3 pF) per volt open circuit of a CML leg (50 ohm) src_mm of 50 ohm before the mux
    (a sampler's output or the loop line), the branch on the line after the mux."""
    m = rp.cascade(rp.series(50.0 + 0j * W), TP.line(F, src_mm, None), rx_path(y_branch))
    return vt(m, z_rx())


def mux_bias_branch(out, curves):
    """G0_MUX_P's R717 branch: the land spec (excess reflection, planned against R717.1's pad on the line, <= -20 dB
    to 6 GHz) and the DCU RX eye (5 Gb/s PRBS7, 300 mV a leg; serdes_eye's DCU: 150 mV differential open over
    0.35 UI = 70 ps), P with the branch, N with R718's pad on its line; also through the flip-flop loopback (channel
    A's legs with their taps on the line, P27, loopback selected)."""
    yi = mux_bias_y("ideal")
    r = {}
    for kind in ("hop", "f2.4", "f1.0", "f0.6"):
        x = excess(mux_bias_y(kind), yi)
        r[kind] = dict(excess_reflection_worst_0_6_db=worst(F, x, 0, 6e9),
                       at_2p5ghz_db=round(float(np.interp(2.5e9, F, x)), 1),
                       at_5ghz_db=round(float(np.interp(5e9, F, x)), 1),
                       land_pass=bool(worst(F, x, 0, 6e9)[0] <= -20.0))
        if kind == "hop":
            curves["G0_MUX_P: R717 (1 k bias) by the B.Cu hop"] = (x, None)
    ui = 1 / CFG["rate"]
    eyes = {}
    hn = mux_rx_h(yi)
    for kind in ("ideal", "hop", "f2.4"):
        h, w = eye_of(mux_rx_h(mux_bias_y(kind)), hn, vth=0.075)
        eyes[kind] = dict(height_mV=round(1e3 * h, 1), width_ps=round(w * 1e12, 1))
    eyes["asked"] = "150 mV differential open over 0.35 UI (%.0f ps) at the DCU" % (0.35 * ui * 1e12)
    eyes["pass"] = bool(eyes["hop"]["width_ps"] >= 0.35 * ui * 1e12)
    lp = {}
    g = GEOM["ecp5"]["A"]
    CFG["loop_mm"] = float(g["Q"].get("loop_mm", 10.0))
    for kind in ("ideal", "hop"):
        H = {}
        for leg, yb in (("Q", mux_bias_y(kind)), ("Q-bar", yi)):
            yt, tl = tree_y(g[leg]["ideal"], True)
            vn, _ = ff_leg_h(yt, g[leg]["pre"], g[leg]["post_mm"])
            zt = 1 / (pad() + 1 / loopback_far(True))
            v_far = vn * tl * zt / (res(20.0) + zt)
            m = rp.cascade(rp.series(c08()), ln(CFG["loop_mm"], 0.20), rx_path(yb))
            H[leg] = v_far * vt(m, z_rx())
        h, w = eye_of(H["Q"], H["Q-bar"], vth=0.075)
        lp[kind] = dict(height_mV=round(1e3 * h, 1), width_ps=round(w * 1e12, 1))
    lp["pass"] = bool(lp["hop"]["width_ps"] >= 0.35 * ui * 1e12)
    nm = "G0_MUX_P: R717 (1 k bias), p30b's B.Cu hop (S2h)"
    out["branches"][nm] = dict(geometry=dict(MUX_HOP, t_from_mux_mm=MUX_T_MM, via_f2b_nH_pF=[0.3562, 0.0997]),
                               land=r, land_pass=r["hop"]["land_pass"], dcu_rx_eye_sampler_source=eyes,
                               dcu_rx_eye_loopback_A=lp)
    print(nm, json.dumps(out["branches"][nm]), flush=True)


def ecp5_others(out, curves):
    mux_bias_branch(out, curves)
    for nm, fn in (("CLK_MON_P: C1433 + R1429 (detector)", clkmon_p_tree), ("CLK_MON_N: R1440 (TP)", clkmon_n_tree)):
        x = excess(fn(True), fn(False))
        r = dict(excess_reflection_worst_0_6_db=worst(F, x, 0, 6e9), at_5ghz_db=round(float(np.interp(5e9, F, x)), 1),
                 land_pass=bool(worst(F, x, 0, 6e9)[0] <= -20.0))
        if nm.startswith("CLK_MON_P"):
            r["detector_level_change_at_5ghz_db"] = round(float(np.interp(5e9, F, detector_change())), 2)
            r["re_plan_c1433_within_mm"] = {"%.2f" % l1: worst(F, excess(clkmon_p_tree(True, l1, 0.0), clkmon_p_tree(False)), 0, 6e9)
                                            for l1 in (0.4, 0.6, 0.8, 0.95)}
        out["branches"][nm] = r
        curves[nm] = (x, None)
        print(nm, json.dumps(r), flush=True)
    x = excess(sampler_d_tree(True), sampler_d_tree(False))
    lv = sampler_level(True) - sampler_level(False)
    g = (F >= 1.16e9) & (F <= 1.61e9)
    r = dict(excess_reflection_worst_gnss_db=worst(F, x, 1.16e9, 1.61e9), excess_reflection_worst_0_6_db=worst(F, x, 0, 6e9),
             land_pass=bool(worst(F, x, 0, 6e9)[0] <= -20.0),
             d_level_change_gnss_db=[round(float(lv[g].min()), 3), round(float(lv[g].max()), 3)])
    out["branches"]["sampler D taps R?19 / R?13"] = r
    curves["sampler D taps"] = (x, None)
    print("sampler D", json.dumps(r), flush=True)


# (P31; S4) the ECP5 on JLC08161H-7628: its vias from em_lib's eight-layer fits (data/compact_JLC08161H-7628.json,
# analyse.vias8): F-to-In2 with the antipad rule as gen lays it (rule8: every layer not joined 0.8 mm, In6 0.9:
# e8_f2in2_a80), F-to-B (e8_f2b);
# each as (series L, the shunt C of both sides), as the six-layer constants above
VIA8 = {"L_VIA_F2IN2": "e8_f2in2_a80", "VIA_F2B": "e8_f2b"}       # rule8 as laid (F-In2 0.8, In6 0.9)


def use_stack_vias():
    global L_VIA_F2IN2, VIA_F2B
    sys.path.insert(0, os.path.join(HERE, "em_lib"))
    import stacks
    if stacks.name_for("DroneChirp-ECP5") != "JLC08161H-7628":
        return
    d = json.load(open(os.path.join(HERE, "em_lib", "data", "compact_JLC08161H-7628.json")))["vias"]
    fit = lambda c: (d[c]["fit"]["L_nH"] * 1e-9, (d[c]["fit"]["C1_pF"] + d[c]["fit"]["C2_pF"]) * 1e-12)
    L_VIA_F2IN2, VIA_F2B = fit(VIA8["L_VIA_F2IN2"]), fit(VIA8["VIA_F2B"])
    CFG["vias"] = {k: [c, round(globals()[k][0] * 1e9, 4), round(globals()[k][1] * 1e12, 4)] for k, c in VIA8.items()}
    print("tap_branches: eight-layer vias", CFG["vias"], flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--board", choices=("ecp5", "pod"), default="ecp5")
    ap.add_argument("--geom", default=None, help="a JSON file of the legs ({channel: {Q: leg, Q-bar: leg}}), as GEOM")
    ap.add_argument("--rate", type=float, default=None, help="Gb/s (default: ECP5 5, pod 3.75)")
    ap.add_argument("--tag", default="")
    a = ap.parse_args()
    CFG.update(board=a.board, rate=(a.rate or (5.0 if a.board == "ecp5" else 3.75)) * 1e9)
    if a.board == "ecp5":
        use_stack_vias()
    AL.use_built_line()
    AL.use_em_pads()
    geom = json.load(open(a.geom)) if a.geom else copy.deepcopy(GEOM[a.board])
    if geom is None:
        raise SystemExit("no legs for %s: give --geom" % a.board)
    out = dict(board=a.board, rate_gbps=CFG["rate"] / 1e9, geom=a.geom or "GEOM[%s]" % a.board,
               note="as planned or laid against each tap's pad on its line; S2d", feed=CFG["feed"], branches={})
    if "vias" in CFG:
        out["vias"] = CFG["vias"]
    curves = {}
    legs(geom, out, curves)
    if a.board == "ecp5" and not a.geom:
        ecp5_others(out, curves)
    repo = REPO[a.board]
    os.makedirs(os.path.join(repo, "build"), exist_ok=True)
    json.dump(out, open(os.path.join(repo, "build", "tap_branches%s.json" % a.tag), "w"), indent=1)
    plot(curves, os.path.join(repo, IMG[a.board], "tap_branches%s.png" % a.tag))


def plot(curves, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, axs = plt.subplots(1, 2, figsize=(14, 5))
    for k, (x, d21) in curves.items():
        if "selected" in k:
            continue
        axs[0].plot(F / 1e9, x, lw=1, label=k)
        if d21 is not None:
            axs[1].plot(F / 1e9, d21, lw=1, label=k)
    axs[0].axhline(-20, color="k", ls="--", lw=0.8, label="land spec, -20 dB to 6 GHz")
    axs[0].axvline(6, color="0.5", lw=0.6)
    axs[0].set_ylim(-60, 0)
    axs[0].set_ylabel("the branch's excess reflection on 50 ohm, dB")
    axs[0].set_title("each tap branch over its pads on the line", fontsize=10)
    axs[1].axvline(1.5 * CFG["rate"] / 1e9, color="0.5", lw=0.6)
    axs[1].set_ylim(-12, 3)
    axs[1].set_ylabel("Q -> balun S21, planned over ideal, dB")
    axs[1].set_title("the flip-flop legs at %.2f Gb/s (loopback off)" % (CFG["rate"] / 1e9), fontsize=10)
    for ax in axs:
        ax.set_xlim(0, 12)
        ax.grid(alpha=0.3)
        ax.set_xlabel("GHz")
        ax.legend(fontsize=6)
    fig.tight_layout()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fig.savefig(path, dpi=110)
    plt.close(fig)
    print("wrote", path)


if __name__ == "__main__":
    main()
