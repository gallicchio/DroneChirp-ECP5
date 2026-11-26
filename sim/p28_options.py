#!/usr/bin/env python3
"""p28_options.py - parity item P28 (the loopback line as a stub on each flip-flop leg): the coordinator's three ways
to handle it, on both boards' legs.  S2e, 2026-11-26.

With the (a) legs (loopback taps under the flip-flop pins, C?08/C?10 on the bottom), the options are:
  X  the RX mux (HD3SS3212) moves to the bottom under each balun: the stub is X_STUB_MM, but each lane's sampler-to-mux
     and mux-to-RX lines grow (ROUTES: the ECP5's are the tap helper's planned routes, In2 with 2 fast vias a leg on
     each hop, its Manhattan lengths times ROUTE_ALLOW; the pod's the coordinator's first estimate, +23 / +26 mm),
     through the GNSS region;
  Y  a second HD3SS3212 at each flip-flop on the same RX_SEL, switching the loopback tap (after C?08) between the loop
     line (loopback) and a 49.9 ohm a leg dummy (flight).  The loop line keeps today's length;
  Z  nothing moves: the loop line is the stub at today's length (ROUTES "loop": the pod's RC1; the ECP5's taken as
     equal until its own are known).

Measured per option (the re-planned legs of sim/loopback_stub.py on the pod release candidate's path, ch A, nominal;
the ECP5's legs as a stand-in on it, as loopback_stub does):
- the transmit band: the jack's in-band ripple in flight (loopback off), the largest shape difference between the
  two RX_SEL states (levels aligned), the mean level shift between them, and the flight level against Z's;
- the balun eye in flight and the loopback eye at the RX (PRBS7; 150 mV and 0.30 UI asked), at the board's rate;
- the sampler eye at the RX (NB7V52M Q, 300 mV a leg into 50 ohm minimum) through today's lines (pod: the routed
  legs, serdes_eye; ECP5: the tap helper's "today" lengths, both legs at the longer) and with X's;
- X only: the coupling from its new lines (a 0.20 / 0.15 mm pair on F.Cu, the DCU pair) into a GNSS input line
  (0.29 / 0.25 mm CPWG) beside it, from a 2D field solve (em_lib/xsec.py) of the three conductors and a coupled-line
  model of a parallel run, at 0.5 / 1 / 2 mm edge to edge, bare or with a grounded pour strip between (a via fence),
  at L1 and L5.  The pair is driven differentially; the figure is the victim's wave over one leg's (strip_analyse's
  convention: each leg alone, +6 dB for a pair, is the bound it compares).

The HD3SS3212 (TI SLASE74F; datasheets/revb/hd3ss3212.pdf): the ON channel is TI's S-parameter model (SLAR119,
datasheets/em_models/TI_HD3SS3212/, git-ignored) as its differential mode at 50 ohm a leg; the OFF port is COFF
0.8 pF at its pin with the isolation fitted to OIRR (-23 dB at 2.5 GHz, -19 dB at 4 and 5 GHz) as a series C from the
A side.  The main mux keeps serdes_eye.mux (as loopback_stub and tap_branches), its OFF pin 0.8 pF (tap_branches'
default 0.5 pF; the data sheet's COFF is 0.8).

The lanes' lines (the loop pairs, X's added length, the Y switch's short lines, the ECP5's sampler and DCU lines) are
the 0.20 / 0.15 mm pair's odd mode from sim/em_lib's library (49 ohm a leg, eeff 3.0); --line se takes tap_branches'
0.20 mm single-ended line instead (62 ohm), as S2d's loopback_stub did, for comparison.

    OMP_NUM_THREADS=2 ~/.local/micromamba/envs/em/bin/python sim/p28_options.py [--xsec] [--line pair|se]
        [--geom FILE] [--tag T]
Writes build/p28_options.json (--line se: build/p28_options_se.json, no figure) and docs/images/sim/p28_options.png;
the 2D solves go to build/p28_options_xsec.json and are reused unless --xsec.
"""
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import filters_bank as FB       # noqa: E402
import loopback_stub as LS      # noqa: E402
import rfparts as rp            # noqa: E402
import serdes_eye as SE         # noqa: E402
import tap_branches as T        # noqa: E402

TI_S4P = os.path.join(ROOT, "datasheets", "em_models", "TI_HD3SS3212", "HD3SS3212_s_param_model.S4P")
C_OFF = 0.8e-12                                    # HD3SS3212 COFF (data sheet 7.5)
OIRR = {2.5e9: -23.0, 4e9: -19.0, 5e9: -19.0}      # differential OFF isolation (7.6)
VIA = (0.0771e-9, 0.1224e-12)                     # S1b's via_f2in2_ap8g95 (the buildable 0.8 mm antipads, ground via 0.95)
R_TAP = 20.0
X_STUB_MM = 5.0
X_VIAS_HOP = 2                                     # fast vias a leg on each moved hop (8 a lane)
ROUTE_ALLOW = 1.15                                 # the tap helper's Manhattan estimates plus 10-20 % for routing
Y_A_MM, Y_DUMMY_MM, R_DUMMY = 2.0, 1.0, 49.9
# A leg's lines (mm).  loop: C?08 to the mux today (pod RC1, tap_branches_geom_pod_rc1; ECP5 assumed equal).
# pod: today's sampler and RX lines are the walked copper (serdes_eye's RX pair "rx"); X adds x_samp_add / x_rx_add.
# ecp5 (the tap helper, 2026-11-26, for X): today sampler-to-mux samp (F, no vias) and mux-to-DCU rx_mm (P; N is
# 30 / 40 mm today, 64 / 63 mm with X: both legs taken at P's, i.e. delay-matched); X x_samp (In2 bar 1.6 mm on F/B)
# and x_rx, each with X_VIAS_HOP vias a leg.
ROUTES = {"pod": {"lane 0": dict(loop=37.0, rx="RX0 from sampler 0", x_samp_add=23.0, x_rx_add=26.0),
                  "lane 1": dict(loop=12.9, rx="RX1 from sampler 1", x_samp_add=23.0, x_rx_add=26.0)},
          "ecp5": {"lane 0": dict(loop=37.0, samp=2.0, rx_mm=61.0, x_samp=26.0 * ROUTE_ALLOW, x_rx=77.0 * ROUTE_ALLOW),
                   "lane 1": dict(loop=12.9, samp=6.0, rx_mm=77.0, x_samp=23.0 * ROUTE_ALLOW,
                                  x_rx=100.0 * ROUTE_ALLOW)}}
IN2_KEY = "In2_w0.22_s9_m0"                        # In2 stripline, 51 ohm, eeff 4.4
# --geom FILE (the board agents' real Y geometry): {"y": {"a_mm": .., "dummy_mm": .., "r_dummy": ..},
#  "routes": {"pod"|"ecp5": {"lane 0"|"lane 1": {"loop": mm, ...}}}}; each given key replaces the default above.
if "--geom" in sys.argv:
    _g = json.load(open(sys.argv[sys.argv.index("--geom") + 1]))
    Y_A_MM = _g.get("y", {}).get("a_mm", Y_A_MM)
    Y_DUMMY_MM = _g.get("y", {}).get("dummy_mm", Y_DUMMY_MM)
    R_DUMMY = _g.get("y", {}).get("r_dummy", R_DUMMY)
    for _b, _ls in _g.get("routes", {}).items():
        for _l, _v in _ls.items():
            ROUTES[_b][_l].update(_v)
RX_DVPP, RX_UI_FRAC = 0.150, 0.30
GNSS = {"L5": (1164e6, 1215e6), "L1": (1559e6, 1610e6)}
SPACINGS = [(0.5, False), (1.0, False), (1.0, True), (2.0, False), (2.0, True)]
RUN_MM = [10.0, 25.0]
LINE_MODEL = sys.argv[sys.argv.index("--line") + 1] if "--line" in sys.argv else "pair"
PAIR_KEY = "pair_w0.2_g0.15_p0.35_m1"


def lane(mm, kind="pair"):
    """mm of a lane's line, a leg: the F.Cu pair's odd mode (LINE_MODEL "pair"; or the 0.20 mm single-ended line,
    "se"), or (kind "in2") the In2 stripline."""
    if LINE_MODEL == "se" and kind == "pair":
        return T.ln(mm, 0.20)
    if kind not in _TI:
        d = json.load(open(os.path.join(HERE, "em_lib", "data", "lines.json")))[PAIR_KEY if kind == "pair" else IN2_KEY]
        o = d["odd" if kind == "pair" else "se"]
        _TI[kind] = (np.array(d["f"]), np.array(o["z0_re"]) + 1j * np.array(o["z0_im"]),
                     np.array(o["gamma_re"]) + 1j * np.array(o["gamma_im"]))
    ff, zz, gg = _TI[kind]
    z = np.interp(T.F, ff, zz.real) + 1j * np.interp(T.F, ff, zz.imag)
    g = (np.interp(T.F, ff, gg.real) + 1j * np.interp(T.F, ff, gg.imag)) * mm * 1e-3
    return np.array([[np.cosh(g), z * np.sinh(g)], [np.sinh(g) / z, np.cosh(g)]])


# ---------------------------------------------------------------------------------------------------- the switch
_TI = {}


def ti_sdd():
    if "S" not in _TI:
        vals = []
        for ln in open(TI_S4P):
            ln = ln.split("!")[0].strip()
            if ln and not ln.startswith("#"):
                vals += [float(x) for x in ln.split()]
        a = np.array(vals).reshape(-1, 33)
        S = (a[:, 1::2] * np.exp(1j * np.deg2rad(a[:, 2::2]))).reshape(-1, 4, 4)
        P = [(0, 1), (2, 3)]
        sdd = np.zeros((len(a), 2, 2), complex)
        for i in range(2):
            for j in range(2):
                (a1, b1), (a2, b2) = P[i], P[j]
                sdd[:, i, j] = 0.5 * (S[:, a1, a2] - S[:, a1, b2] - S[:, b1, a2] + S[:, b1, b2])
        _TI["f"], _TI["S"] = a[:, 0], sdd
    return _TI["f"], _TI["S"]


def ti_leg():
    """The ON channel, A to the selected port, a leg (the differential mode at 50 ohm a leg), on T.F."""
    fs, S = ti_sdd()
    Si = np.zeros((len(T.F), 2, 2), complex)
    for i in range(2):
        for j in range(2):
            Si[:, i, j] = np.interp(T.F, fs, S[:, i, j].real) + 1j * np.interp(T.F, fs, S[:, i, j].imag)
    return FB.s_to_abcd(Si[:, 0, 0], Si[:, 0, 1], Si[:, 1, 0], Si[:, 1, 1])


def fit_ciso():
    """The OFF path's series C (A to the unselected pin), fitted to OIRR with the A node between a 50 ohm source and
    the ON path's 50 ohm, the off pin COFF || 50 ohm."""
    f = np.array(sorted(OIRR))
    w = 2 * np.pi * f
    want = np.array([OIRR[x] for x in f])
    best = None
    for c in np.linspace(5e-15, 200e-15, 391):
        zc = 1 / (1j * w * c)
        zp = 1 / (1 / 50.0 + 1j * w * C_OFF)
        za = 1 / (1 / 50.0 + 1 / (zc + zp))
        s = 20 * np.log10(np.abs(2 * za / (50 + za) * zp / (zc + zp)))
        e = float(np.sqrt(np.mean((s - want) ** 2)))
        if best is None or e < best[1]:
            best = (c, e, s)
    return best


C_ISO = fit_ciso()[0]


def off_branch_y(z_beyond):
    """The admittance the unselected port puts on the A node: C_ISO in series with its pin (COFF) and what lies
    beyond it."""
    zp = 1 / (1j * T.W * C_OFF + 1 / z_beyond)
    return 1 / (1 / (1j * T.W * C_ISO) + zp)


def via():
    return rp.cascade(rp.series(1j * T.W * VIA[0]), rp.shunt(1j * T.W * VIA[1]))


def ext(mm, nvia, kind="in2"):
    """mm of line with nvia vias, one at each end of the inner run (F/B stubs folded into the run)."""
    if nvia <= 0:
        return lane(mm, kind)
    m = [via()]
    for _ in range(nvia - 1):
        m += [lane(mm / max(nvia - 1, 1), kind), via()]
    return rp.cascade(*m) if nvia > 1 else rp.cascade(via(), lane(mm, kind))


def rx_after_mux(board, ln, x):
    """The main mux and its far side to the RX, today or with X (ln: the lane's ROUTES entry)."""
    m = [SE.mux(T.F)]
    if board == "pod":
        if x:
            m.append(ext(ln["x_rx_add"], X_VIAS_HOP))
        m.append(SE.carrier(T.F))
    else:
        m.append(ext(ln["x_rx"], X_VIAS_HOP) if x else lane(ln["rx_mm"], "in2"))
    return rp.cascade(*m)


def z_dummy():
    return 1 / (T.pad() + 1 / (T.res(R_DUMMY) + 1j * T.W * FB.L_VIA))


# ----------------------------------------------------------------------------------------- each option's far side
class Option:
    """The network beyond R?05's far pad (into C?08), in either RX_SEL state, and the RX transfer when selected."""

    def __init__(self, kind, board, ln):
        self.kind, self.board, self.ln = kind, board, ln
        self.loop_mm = X_STUB_MM if kind == "X" else ln["loop"]

    def to_rx(self):
        """ABCD from C?08's input to the RX, loopback selected (C?08's far pad included)."""
        head = [rp.series(T.c08()), rp.shunt(T.pad())]
        if self.kind == "Y":
            yd = off_branch_y(T.zl_of(lane(Y_DUMMY_MM), z_dummy()))
            head += [lane(Y_A_MM), rp.shunt(yd), ti_leg()]
        return rp.cascade(*head, lane(self.loop_mm), rx_after_mux(self.board, self.ln, self.kind == "X"))

    def far(self, on):
        if on:
            return T.zl_of(self.to_rx(), T.z_rx())
        if self.kind == "Y":                            # flight: A to the dummy; the loop line on the off port
            yl = off_branch_y(T.zl_of(lane(self.loop_mm), 1 / (1j * T.W * C_OFF)))
            m = rp.cascade(rp.series(T.c08()), rp.shunt(T.pad()), lane(Y_A_MM), rp.shunt(yl), ti_leg(),
                           lane(Y_DUMMY_MM))
            return T.zl_of(m, z_dummy())
        m = rp.cascade(rp.series(T.c08()), rp.shunt(T.pad()), lane(self.loop_mm))
        return T.zl_of(m, 1 / (1j * T.W * C_OFF))       # the main mux's unselected pin

    def install(self):
        T.loopback_far = self.far


def eyes(opt):
    """The balun eye in flight and the loopback eye at the RX, PRBS7 at the board's rate."""
    f = np.arange(5e6, 12e9 + 1, 5e6)
    board = opt.board
    T.CFG.update(rate=5e9 if board == "ecp5" else 3.75e9)
    vb_off, _ = LS.balun_h(f, board, opt.loop_mm, False, R_TAP)
    _, vl_on = LS.balun_h(f, board, opt.loop_mm, True, R_TAP)
    LS.grid(f)
    T.CFG.update(board=board, loop_mm=opt.loop_mm)
    hb, _ = T.eye_of(vb_off, vb_off)
    zt = 1 / (T.pad() + 1 / opt.far(True))
    hr = vl_on * zt / (T.res(R_TAP) + zt) * T.vt(opt.to_rx(), T.z_rx())
    h, wdt = T.eye_of(hr, hr, vth=RX_DVPP / 2)
    return dict(balun_eye_flight_mV=round(1e3 * hb, 1), loopback_eye_mV=round(1e3 * h, 1),
                loopback_width_ps=round(1e12 * wdt, 1), loopback_width_asked_ps=round(1e12 * RX_UI_FRAC / T.CFG["rate"], 1))


# ------------------------------------------------------------------------------------------------- the sampler eye
def sampler_eye(board, ln, x):
    """The sampler's eye at the RX (PRBS7), through today's lines or X's."""
    f = np.arange(5e6, 12e9 + 1, 5e6)
    LS.grid(f)
    T.CFG.update(board=board, rate=5e9 if board == "ecp5" else 3.75e9)
    if board == "pod":
        import clock_paths as CP
        import pair_skew as PS
        if "bd" not in _TI:
            _TI["bd"] = PS.Board(PS.BOARD)
        bd = _TI["bd"]
        src, rxp = SE.RX[ln["rx"]]
        hs = []
        for leg in (3, 4):
            m = [rp.series(50.0 + 0 * T.W), CP.leg_abcd(f, bd.leg(src[leg]))]
            if x:
                m.append(ext(ln["x_samp_add"], X_VIAS_HOP))
            m += [SE.mux(f), CP.leg_abcd(f, bd.leg(rxp[leg]))]
            if x:
                m.append(ext(ln["x_rx_add"], X_VIAS_HOP))
            m.append(SE.carrier(f))
            hs.append(T.vt(rp.cascade(*m), T.z_rx()))
        hp, hn = hs
    else:
        m = [rp.series(50.0 + 0 * T.W), ext(ln["x_samp"], X_VIAS_HOP) if x else lane(ln["samp"]),
             rx_after_mux(board, ln, x)]
        hp = hn = T.vt(rp.cascade(*m), T.z_rx())
    h, wdt = T.eye_of(hp, hn, vth=RX_DVPP / 2)
    return dict(sampler_eye_mV=round(1e3 * h, 1), sampler_width_ps=round(1e12 * wdt, 1))


# --------------------------------------------------------------------------------------- X: the GNSS line beside it
def xsec_coupling(s, fence, f):
    """Per-unit-length Z, Y (3x3: pair P, pair N, the GNSS line) for the pair beside the line, s mm edge to edge."""
    sys.path.insert(0, os.path.join(HERE, "em_lib"))
    import xsec
    w, g, p = 0.20, 0.15, 0.35                     # the DCU pair (S1: 98 ohm), its pour 0.35 mm off
    wv, sv = 0.29, 0.25                            # the GNSS input line, 0.29 / 0.25 mm CPWG
    U = 4.5
    X = xsec.Section(mask=True, span=("F.Cu", "In1.Cu"), half_width=U)
    x0, x1 = -g / 2 - w, g / 2 + w
    xv0 = x1 + s
    X.trace("F.Cu", x0, x0 + w, "S1").trace("F.Cu", x1 - w, x1, "S2").trace("F.Cu", xv0, xv0 + wv, "S3")
    X.trace("F.Cu", -U, x0 - p, "GND").trace("F.Cu", xv0 + wv + sv, U, "GND")
    if fence:
        X.trace("F.Cu", x1 + p, xv0 - sv, "GND")
    X.plane("In1.Cu")
    r = X.solve(f, n_solve=2)
    return r.Zpul, r.Ypul


def mtl_coupling(Z, Y, f, run_mm, z0=50.0):
    """Near- and far-end victim voltage over one aggressor leg's incident wave, the pair driven +-1 through 50 ohm
    each, every end in 50 ohm; Z, Y (n, 3, 3) per metre."""
    from scipy.linalg import expm
    near, far = [], []
    L = run_mm * 1e-3
    for k in range(len(f)):
        M = np.zeros((6, 6), complex)
        M[:3, 3:], M[3:, :3] = Z[k], Y[k]
        Tm = expm(-M * L)                       # [V(L); I(L)] = Tm [V(0); I(0)]
        # unknowns V0 (3), I0 (3): V0 = Vs - z0 I0;  V(L) = z0 I(L)
        Vs = np.array([1.0, -1.0, 0.0])
        A = np.zeros((6, 6), complex)
        b = np.zeros(6, complex)
        A[:3, :3], A[:3, 3:], b[:3] = np.eye(3), z0 * np.eye(3), Vs
        T11, T12, T21, T22 = Tm[:3, :3], Tm[:3, 3:], Tm[3:, :3], Tm[3:, 3:]
        A[3:, :3], A[3:, 3:] = T11 - z0 * T21, T12 - z0 * T22
        x = np.linalg.solve(A, b)
        v0, i0 = x[:3], x[3:]
        vl = T11 @ v0 + T12 @ i0
        near.append(abs(v0[2]) / 0.5)           # one leg's incident wave is 0.5 V
        far.append(abs(vl[2]) / 0.5)
    return 20 * np.log10(np.array(near)), 20 * np.log10(np.array(far))


def gnss_coupling():
    f = np.array([GNSS["L5"][0], 1.19e9, GNSS["L5"][1], GNSS["L1"][0], 1.585e9, GNSS["L1"][1]])
    out = {}
    for s, fence in SPACINGS:
        Z, Y = xsec_coupling(s, fence, f)
        key = "%g mm%s" % (s, ", fenced pour between" if fence else ", bare")
        r = {}
        for run in RUN_MM:
            ne, fe = mtl_coupling(Z, Y, f, run)
            for band, sl in (("L5", slice(0, 3)), ("L1", slice(3, 6))):
                r["%s, %g mm run" % (band, run)] = dict(near_db=round(float(ne[sl].max()), 1),
                                                       far_db=round(float(fe[sl].max()), 1))
        r["k_L_pair"] = round(float((Z[0][1, 2] - Z[0][0, 2]).imag / Z[0][2, 2].imag), 5)
        out[key] = r
        print("gnss", key, json.dumps(r), flush=True)
    return out


# ------------------------------------------------------------------------------------------------------------ main
def main():
    P = LS.setup()
    orig_far = T.loopback_far
    out = dict(note=__doc__.split("\n\n")[0], c_iso_fF=round(C_ISO * 1e15, 1), c_off_pF=C_OFF * 1e12,
               routes=ROUTES, x=dict(stub_mm=X_STUB_MM, vias_a_leg_a_hop=X_VIAS_HOP, via=VIA), y=dict(a_mm=Y_A_MM, dummy_mm=Y_DUMMY_MM,
               r_dummy=R_DUMMY), feed=T.CFG["feed"], line_model=LINE_MODEL, boards={})
    curves = {}
    for board in ("pod", "ecp5"):
        rb = {}
        for lname, ln in ROUTES[board].items():
            base, xs = sampler_eye(board, ln, False), sampler_eye(board, ln, True)
            for kind in ("Z", "X", "Y"):
                opt = Option(kind, board, ln)
                opt.install()
                m, hs = LS.path_metrics(P, board, opt.loop_mm, R_TAP)
                m.update(eyes(opt))
                m.update(xs if kind == "X" else base)
                rb["%s, %s" % (kind, lname)] = m
                curves[(board, kind, lname)] = hs
            for kind in ("X", "Y"):                    # each option's flight level against Z's, per row
                d = {}
                for row, (lo, hi) in LS.PASS.items():
                    s = (TP_F() >= lo) & (TP_F() <= hi)
                    d[row] = round(float(curves[(board, kind, lname)][False][row][s].mean()
                                         - curves[(board, "Z", lname)][False][row][s].mean()), 2)
                rb["%s, %s" % (kind, lname)]["flight_level_vs_Z_db"] = d
            for kind in ("Z", "X", "Y"):
                print(board, "%s, %s" % (kind, lname), json.dumps(rb["%s, %s" % (kind, lname)]), flush=True)
        out["boards"][board] = rb
    T.loopback_far = orig_far
    xp = os.path.join(ROOT, "build", "p28_options_xsec.json")      # the 2D solves, kept apart (minutes each)
    if "--xsec" in sys.argv[1:] or not os.path.exists(xp):
        json.dump(gnss_coupling(), open(xp, "w"), indent=1)
    out["x_gnss_coupling"] = json.load(open(xp))
    name = "p28_options.json" if LINE_MODEL == "pair" else "p28_options_se.json"
    if "--tag" in sys.argv:
        name = name.replace(".json", "_%s.json" % sys.argv[sys.argv.index("--tag") + 1])
    json.dump(out, open(os.path.join(ROOT, "build", name), "w"), indent=1)
    if LINE_MODEL == "pair":
        plot(curves)


def TP_F():
    return LS.TP.F12


def plot(curves):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    f = TP_F()
    col = {"Z": "#eb6834", "X": "#2a78d6", "Y": "#1baf7a"}
    fig, axs = plt.subplots(2, 4, figsize=(16, 7), sharex="col")
    for i, lane in enumerate(ROUTES["pod"]):
        for j, row in enumerate("ABCD"):
            ax = axs[i, j]
            lo, hi = LS.PASS[row]
            s = (f >= lo) & (f <= hi)
            for kind in ("Z", "X", "Y"):
                hs = curves[("pod", kind, lane)]
                ax.plot(f[s] / 1e9, hs[False][row][s], color=col[kind], lw=1.3, label="%s, flight" % kind)
                ax.plot(f[s] / 1e9, hs[True][row][s], color=col[kind], lw=1.0, ls=":", label="%s, loopback" % kind)
            if row == "A":
                ax.set_xscale("log")
            if row == "C":                             # the GNSS notch off the scale: the pass band's shape
                top = max(curves[("pod", k, lane)][fl][row][s].max() for k in ("Z", "X", "Y") for fl in (False, True))
                ax.set_ylim(top - 9, top + 1)
            ax.grid(alpha=0.25)
            ax.set_title("pod legs, %s, row %s" % (lane, row), fontsize=9)
            if j == 0:
                ax.set_ylabel("jack voltage, dB")
            if i == 1:
                ax.set_xlabel("GHz")
    axs[0, 0].legend(fontsize=7)
    fig.suptitle("P28 options: X (mux under the balun, %g mm stub), Y (a second HD3SS3212 and a dummy), Z (today's "
                 "line); flight solid, loopback dotted" % X_STUB_MM, fontsize=10)
    fig.tight_layout()
    p = os.path.join(ROOT, "docs", "images", "sim", "p28_options.png")
    fig.savefig(p, dpi=100)
    print("wrote", p)


if __name__ == "__main__":
    main()
