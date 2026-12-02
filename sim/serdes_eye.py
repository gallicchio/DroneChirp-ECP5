#!/usr/bin/env python3
"""serdes_eye.py - the GTP lanes at 3.75 Gb/s, Brain-1 GTP pins to the NB7V52M D inputs, as routed
(docs/SIMULATION_PLAN.md section 2, item 4).

Each leg (P, N) is its routed copper on the pod (sim/pair_skew.Board.leg: every piece on its own layer, the vias,
the 100 nF block) as sim/clock_paths.leg_abcd builds it, behind:
- the GTP transmitter (DS187): CML, 50 ohm a leg, 1000 mV p-p differential at the top swing setting (its minimum
  for that setting), 50 ps 20-80 % edges (TRTX/TFTX, typical; a Gaussian edge), total jitter 0.30 UI at 3.75 Gb/s;
- the Brain-1's own trace and the SYZYGY QTH/QSH pair: NOT MODELLED FROM DATA yet (S1's Samtec model is to come):
  taken as 40 mm of 50 ohm stripline in FR-4 (tan d 0.02) and a connector of 0.25 dB at 1.875 GHz (Samtec's
  QSH/QTH rating curve, read roughly) with 20 dB of return loss, the same for both legs;
- the NB7V52M D input: 50 ohm (45-55) to VTD, 0.4 nH and 0.4 pF of package (assumed).

The eye is the differential waveform at the D termination for the rows' own 3.75 Gb/s patterns
(sim/patterns_edge/*_3g75.txt) and a PRBS7, folded at the UI.  Its needs (NB7V52M data sheet):
- height: VID >= 100 mV (|VIHD - VILD|), and VINPP >= 100 mV a leg in differential mode, so >= 200 mV
  differential p-p at the sampling instant: the inner eye must be open by +-100 mV;
- width: setup 40 ps + hold 50 ps (maxima; 15 + 20 typical) inside what is left after the GTP's 0.30 UI total
  jitter (80 ps at 1e-12).

    ~/.local/micromamba/envs/em/bin/python sim/serdes_eye.py [--board PATH]
Writes build/serdes_eye.json and docs/images/sim/serdes_eye.png.

The ECP5 board (S2f, 2026-11-26; --driver dcu, the default in its repo): the LFE5UM5G's DCU on the board itself, no
carrier and no QTH, at 5 Gb/s (FPGA-DS-02012-3.4):
- TX: the swing at the selected amplitude +-25 % (Table 3.24), 1.0 V p-p taken as the setting and its -25 % corner
  0.75 V as a case (PCIe 5 Gb/s, Table 3.31: 0.8-1.2 V); edges >= 50 ps 20-80 % (Table 3.24); TX eye >= 0.75 UI
  (Table 3.31), so 0.25 UI of total jitter;
- RX: sensitivity 150 mV p-p differential (Table 3.27; Table 3.31's PCIe eye, 343 mV, recorded); jitter tolerance
  0.65 UI at 3.125 Gb/s and below (Table 3.28; "TBD" at 5 Gb/s), so the eye must be open over 0.35 UI = 70 ps;
- the receivers (NB7V52M D, the samplers' CML outputs, the HD3SS3212s) as on the pod; patterns *_5.txt.
--unrouted-mm L walks a row the board has not routed as L mm of the 0.29 mm CPWG (labelled "stand-in" in the JSON),
for checks before the copper is there; without it such a lane is skipped with a note.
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
import clock_paths as CP        # noqa: E402
import pair_skew as PS          # noqa: E402
import rfparts as rp            # noqa: E402

OUT = os.path.join(ROOT, "build", "serdes_eye.json")
IMG = os.path.join(ROOT, "docs", "images", "sim", "serdes_eye.png")
FB_RATE = 3.75e9
UI = 1 / FB_RATE
NS = 32                          # samples a UI
LANES = {"TX%d (to U%d01 D)" % (k, k + 2): PS.find_pair("data", p_net="TX%d_P" % k, end="U%d01" % (k + 2))
         for k in (0, 1)}                # by role on this repo's board (PAIRS_BY_BOARD), never by index
V_DIFF_PP = 1.000
TR_2080 = 50e-12
TJ_UI = 0.30
T_SETUP, T_HOLD = 40e-12, 50e-12
VTH = 0.100                      # +-100 mV differential at the sampling instant


def prbs7(n):
    s, out = 0x7F, []
    for _ in range(n):
        b = ((s >> 6) ^ (s >> 5)) & 1
        s = ((s << 1) | b) & 0x7F
        out.append(b)
    return np.array(out)


# The drivers and receivers by board (see the docstring).  main() applies the board's; importers keep the GTP's.
PROFILES = {"gtp": dict(rate=3.75e9, swings=(1.000,), tr=50e-12, tj_ui=0.30, rx_dvpp=0.150, rx_width_ui=0.30,
                        carrier=True, patterns="_3g75"),
            "dcu": dict(rate=5.0e9, swings=(1.000, 0.750), tr=50e-12, tj_ui=0.25, rx_dvpp=0.150, rx_width_ui=0.35,
                        carrier=False, patterns="_5", rx_dvpp_pcie_eye=0.343)}
DEFAULT_DRIVER = {"DroneChirp-TXR": "gtp", "DroneChirp-ECP5": "dcu"}.get(PS.BOARD_NAME, "gtp")
PROFILE = dict(PROFILES["gtp"], name="gtp")
UNROUTED_MM = None


def apply_profile(name):
    global FB_RATE, UI, V_DIFF_PP, TR_2080, TJ_UI, RX_DVPP, RX_WIDTH, PROFILE
    PROFILE = dict(PROFILES[name], name=name)
    FB_RATE = PROFILE["rate"]
    UI = 1 / FB_RATE
    V_DIFF_PP, TR_2080, TJ_UI = PROFILE["swings"][0], PROFILE["tr"], PROFILE["tj_ui"]
    RX_DVPP, RX_WIDTH = PROFILE["rx_dvpp"], PROFILE["rx_width_ui"] * UI


def _carrier(f):
    """The path from the transceiver's pins to the board: the Brain-1 side (GTP), nothing (the ECP5's DCU)."""
    return carrier(f) if PROFILE["carrier"] else rp.series(0j * f)


def _abcd(f, hops):
    if isinstance(hops, tuple) and hops and hops[0] == "stand-in":
        return CP.TP.line(f, hops[1], None)
    return CP.leg_abcd(f, hops)


def _pair(bd, row, notes):
    """A row's two legs' hops, or (UNROUTED_MM given) both legs as a stand-in line where either has no copper yet: a
    stand-in on one leg against copper on the other would make a skew that isn't there.  A stand-in has no series
    parts (the row's blocks, a loopback's tap), so a loopback through one is a placeholder."""
    try:
        return bd.pair(row[3], row[4])
    except ValueError as e:
        if UNROUTED_MM is None:
            raise
        notes.append("%s: %s -> both legs a %.0f mm stand-in" % (row[0][:40], str(e)[:70], UNROUTED_MM))
        return ("stand-in", UNROUTED_MM), ("stand-in", UNROUTED_MM)


def carrier(f):
    """The Brain-1 side, both legs alike (assumed: see the docstring)."""
    w = 2 * np.pi * f
    er, tand = 4.2, 0.02
    a_d = np.pi * f * math.sqrt(er) * tand / 299792458.0
    a_c = np.sqrt(np.pi * np.maximum(f, 1.0) * 4e-7 * np.pi / 5.8e7) * 1.3 / (50 * 0.12e-3)
    g = (a_c + a_d + 1j * w * math.sqrt(er) / 299792458.0) * 40e-3
    line = np.array([[np.cosh(g), 50 * np.sinh(g)], [np.sinh(g) / 50, np.cosh(g)]])
    il = 10 ** (-0.25 * np.sqrt(np.maximum(f, 1.0) / 1.875e9) / 20)
    conn = rp.cascade(rp.series(0.1 * 50 * (1 - il) + 0j * w), rp.shunt(1j * w * 0.15e-12))   # a lossy, slightly capacitive pair
    return rp.cascade(line, conn)


def leg_h(f, hops, rt=50.0):
    """V at the D termination per volt of the GTP's open-circuit source (50 ohm behind it)."""
    w = 2 * np.pi * f
    M = rp.cascade(rp.series(50.0 + 0j * w), _carrier(f), _abcd(f, hops))
    zl = CP.receiver_z(f, rt)
    a, b = M[0, 0], M[0, 1]
    v2 = zl / (a * zl + b)
    zterm = 1 / (1 / rt + 1j * w * 0.4e-12)
    return v2 * zterm / zl


def waveform(bits, H, f):
    """The leg's voltage (one period of the pattern) for an NRZ source of +-1 V open circuit."""
    n = len(bits) * NS
    x = np.repeat(2.0 * bits - 1.0, NS)
    X = np.fft.rfft(x)
    fx = np.fft.rfftfreq(n, UI / NS)
    sig = TR_2080 / 1.6832                              # a Gaussian edge: 20-80 % is 1.6832 sigma
    G = np.exp(-0.5 * (2 * np.pi * fx * sig) ** 2)
    Hx = np.interp(fx, f, H.real) + 1j * np.interp(fx, f, H.imag)
    Hx[fx > f[-1]] = 0.0
    return np.fft.irfft(X * G * Hx, n)


def eye(v, bits):
    """Inner height (V) at each phase of the UI, and the eye's open width (s) at +-VTH round its best phase.  The
    channel's delay is found by correlating the waveform with the bits; the UI window is then centred on the eye."""
    n = len(bits)
    ref = np.repeat(2.0 * bits - 1.0, NS)
    xc = np.fft.irfft(np.fft.rfft(v) * np.conj(np.fft.rfft(ref)), len(v))
    d = int(np.argmax(xc))                              # the delay, in samples: the bits' edges
    sh = (d - NS // 2) % len(v)                         # shift so each bit's eye sits mid-window
    Vs = np.roll(v, -sh - NS // 2 + NS // 2).reshape(n, NS)
    Vs = np.roll(v, -d).reshape(n, NS)                  # bit k's own UI, edges at the window's ends
    one, zero = bits == 1, bits == 0
    top, bot = Vs[one].min(0), Vs[zero].max(0)
    h = top - bot
    ok = (top >= VTH) & (bot <= -VTH)
    c = int(np.argmax(h))
    lo = c
    while lo - 1 >= 0 and ok[lo - 1]:
        lo -= 1
    hi = c
    while hi + 1 < NS and ok[hi + 1]:
        hi += 1
    width = (hi - lo + 1) * UI / NS if ok[c] else 0.0
    return h, width, d


# The RX lanes: a sampler's or a TX flip-flop's loopback output, through the HD3SS3212 (0.8 dB at 2.5 GHz, 1.4 dB at
# 4 GHz, 8 GHz bandwidth, 6 ps intra-pair skew max: its data sheet) and the RX pair to J1, the Brain-1 side, into the
# GTP receiver (100 ohm differential, AC-coupled inside; DVPPIN >= 150 mV p-p differential; jitter tolerance 0.70 UI,
# so the eye must be open over at least 0.30 UI = 80 ps).  The NB7V52M's output: CML, 50 ohm to VCC inside, VOUTPP
# 300 mV min (400 typ) a leg into 50 ohm.
#
# The rows by role on this repo's board (pair_skew.find_pair; S2f, 2026-11-26: by index they broke when the pod's
# loopback rows split).  RX[name] = (the row into the RX mux U?11, the row from the mux to the receiver).  A loopback
# (option Y, P28) runs U?01 Q -> its tap -> tap switch U?12 -> loop line -> U?11: RX holds the loop line and RX_PRE the
# rows before it, each followed by a switch.  A board from before U?12 (one row U?01 -> U?11) has no RX_PRE entry.


def _rx_rows(board_name=None):
    rx, pre = {}, {}
    for k in (0, 1):
        mux_ref = "U%d11" % (k + 7)
        rxp = PS.find_pair("data", start=mux_ref, board_name=board_name)
        rx["RX%d from sampler %d" % (k, k)] = (PS.find_pair("data", p_net="G%d_Q" % k, end=mux_ref,
                                                           board_name=board_name), rxp)
        ff, tap = "U%d01" % (k + 2), "U%d12" % (k + 7)
        try:
            rx["RX%d from loopback %d" % (k, k)] = (PS.find_pair("data", start=ff, end=mux_ref, board_name=board_name),
                                                    rxp)
        except KeyError:
            rx["RX%d from loopback %d" % (k, k)] = (PS.find_pair("data", start=tap, end=mux_ref, board_name=board_name),
                                                    rxp)
            pre["RX%d from loopback %d" % (k, k)] = [PS.find_pair("data", start=ff, end=tap, board_name=board_name)]
    return rx, pre


RX, RX_PRE = _rx_rows()
RX_DVPP = 0.150
RX_WIDTH = 0.30 * UI


def mux(f):
    w = 2 * np.pi * f
    il_db = np.interp(f, [0, 2.5e9, 4e9, 5e9, 12e9], [0.5, 0.8, 1.4, 1.6, 4.0])
    r = 2 * 50 * (10 ** (il_db / 20) - 1)
    pad = rp.shunt(1j * w * 0.2e-12)
    return rp.cascade(pad, rp.series(r + 1j * w * 0.3e-9), pad)


def rx_leg_h(f, hops_a, hops_b, rs=50.0, pre=()):
    """A leg from its driver (rs) through the rows in pre (each into a switch), hops_a into the RX mux, hops_b to the
    receiver."""
    w = 2 * np.pi * f
    m = [rp.series(rs + 0j * w)]
    for h in pre:
        m += [_abcd(f, h), mux(f)]
    M = rp.cascade(*m, _abcd(f, hops_a), mux(f), _abcd(f, hops_b), _carrier(f))
    zl = 1 / (1 / 50.0 + 1j * w * 0.3e-12)
    a, b = M[0, 0], M[0, 1]
    return zl / (a * zl + b)


def rx_main(bd, f, pats, out):
    for name, (src, rxp) in RX.items():
        res = {}
        for leg_i in (3, 4):
            pass
        notes = []
        try:
            pre = [_pair(bd, r, notes) for r in RX_PRE.get(name, [])]
            sp, rp2 = _pair(bd, src, notes), _pair(bd, rxp, notes)
            hp = rx_leg_h(f, sp[0], rp2[0], pre=[x[0] for x in pre])
            hn = rx_leg_h(f, sp[1], rp2[1], pre=[x[1] for x in pre])
        except ValueError as e:                  # e.g. the release candidate has no tap switch U?12
            out["rx"][name] = dict(skipped=str(e))
            print(name, "skipped on this board:", e, flush=True)
            continue
        for pname in ("PRBS7",):
            bits = pats[pname]
            vs = 2 * 0.300                                 # a leg's open-circuit swing: 300 mV into 50 ohm, minimum
            vp = waveform(bits, hp, f) * vs / 2
            vn = -waveform(bits, hn, f) * vs / 2
            vd = vp - vn
            global VTH
            keep, VTH = VTH, RX_DVPP / 2
            h, width, sh = eye(vd, bits)
            VTH = keep
            res[pname] = dict(height_mV=round(1e3 * float(h.max()), 1), width_ps=round(width * 1e12, 1),
                              width_margin_ps=round((width - RX_WIDTH) * 1e12, 1),
                              height_margin_db=round(20 * math.log10(max(float(h.max()), 1e-6) / RX_DVPP), 1))
        if notes:
            res["stand_in"] = notes
        out["rx"][name] = res
        print(name, json.dumps(res), flush=True)


def main():
    global OUT, IMG, UNROUTED_MM
    ap = argparse.ArgumentParser()
    ap.add_argument("--board", default=PS.BOARD)
    ap.add_argument("--driver", choices=sorted(PROFILES), default=DEFAULT_DRIVER,
                    help="gtp (the pod: Brain-1 GTP, 3.75 Gb/s) or dcu (the ECP5's DCU, 5 Gb/s); default the board's")
    ap.add_argument("--unrouted-mm", type=float, default=None, help="walk an unrouted row as this many mm of CPWG")
    ap.add_argument("--out", default=None)
    ap.add_argument("--img", default=None)
    ap.add_argument("--uncoupled", action="store_true", help="S2h: each leg alone, as the models to 2026-11-27 "
                    "(a coupled In2/In3 pair then counts as about 107 ohm)")
    ap.add_argument("--zdiff-inner", type=float, default=None, help="S2h: the coupled In2/In3 pair's Zdiff (default "
                    "86 ohm, Layout agent 9's 2D solves; 82 is the corner)")
    ap.add_argument("--planes", default=None, metavar="CLASSES.json", help="S5: model pair copper with no plane next "
                    "to it from tools/pair_planes.py --solve's classes (clock_paths.use_planes)")
    ap.add_argument("--plane-patch", nargs="*", default=[], metavar="LAYER:x0,y0,x1,y1", help="S5: with --planes, a "
                    "rectangle of fill added first (KiCad's frame): what a ground patch restores")
    a = ap.parse_args()
    if a.planes:
        CP.use_planes(a.board, a.planes, patches=[(p.split(":")[0],) + tuple(float(v) for v in p.split(":")[1].split(","))
                                                   for p in a.plane_patch])
    if a.uncoupled:
        CP.COUPLED = False
    if a.zdiff_inner:
        CP.ZDIFF["inner"] = a.zdiff_inner
    apply_profile(a.driver)
    UNROUTED_MM = a.unrouted_mm
    OUT, IMG = a.out or OUT, a.img or IMG
    bd = PS.Board(a.board)
    if PS.ZPL and not a.zdiff_inner:                # (P31; S4) eight layers: the 0.12/0.15 inner pair
        CP.ZDIFF["inner"] = CP.ZDIFF_INNER_8
    f = np.linspace(1e6, 20e9, 2000)
    pats = {"PRBS7": np.tile(prbs7(127), 8)}
    for r in "ABCD":
        p = os.path.join(HERE, "patterns_edge", "%s%s.txt" % (r, PROFILE["patterns"]))
        if os.path.exists(p):
            s = "".join(ch for ch in open(p).read() if ch in "01")
            pats["row %s pattern" % r] = np.array([int(ch) for ch in s])
    out = dict(board=os.path.relpath(a.board, ROOT), driver=PROFILE, unrouted_mm=UNROUTED_MM, lanes={})
    eyes = {}
    for name, pair in LANES.items():
        notes = []
        try:
            hp, hn = _pair(bd, pair, notes)
        except ValueError as e:                  # not routed on this board
            out["lanes"][name] = dict(skipped=str(e))
            print(name, "skipped on this board:", e, flush=True)
            continue
        res = {}
        cases = [("typ", 50.0, V_DIFF_PP), ("RT 45", 45.0, V_DIFF_PP), ("RT 55", 55.0, V_DIFF_PP)] + \
                [("swing %.2f V" % v, 50.0, v) for v in PROFILE["swings"][1:]]
        for case, rt, vpp in cases:
            HP, HN = leg_h(f, hp, rt), leg_h(f, hn, rt)
            for pname, bits in pats.items():
                vs = vpp / 2                            # a leg's open-circuit source: +-vs, i.e. +-vs/2 into a match
                vp = waveform(bits, HP, f) * vs
                vn = -waveform(bits, HN, f) * vs
                vd = vp - vn
                h, width, sh = eye(vd, bits)
                hmax = float(h.max())
                left = width - TJ_UI * UI
                res["%s, %s" % (case, pname)] = dict(height_mV=round(1e3 * hmax, 1), width_ps=round(width * 1e12, 1),
                                                    width_after_tj_ps=round(left * 1e12, 1),
                                                    margin_ps_vs_max=round((left - T_SETUP - T_HOLD) * 1e12, 1),
                                                    margin_ps_vs_typ=round((left - 35e-12) * 1e12, 1),
                                                    height_margin_db=round(20 * math.log10(max(hmax, 1e-6) / (2 * VTH)), 1))
                if case == "typ" and pname == "PRBS7":
                    eyes[name] = (vd, bits, sh)
        if notes:
            res["stand_in"] = notes
        out["lanes"][name] = res
        worst = min((r for r in res.values() if isinstance(r, dict)), key=lambda r: r["margin_ps_vs_max"])
        print(name, "worst:", json.dumps(worst), flush=True)
        for k, v in res.items():
            if k.startswith("typ"):
                print("   ", k, json.dumps(v))
    out["rx"] = {}
    rx_main(bd, f, pats, out)
    if CP.PLANES is not None:                       # (S5) what --planes modelled from its solves, mm over every leg walked
        out["planes"] = {k: round(v, 1) for k, v in sorted(CP.PLANES_USED.items())}
        print("planes:", json.dumps(out["planes"]), flush=True)
    json.dump(out, open(OUT, "w"), indent=1)
    if eyes:
        plot(eyes)


def plot(eyes):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, axs = plt.subplots(1, len(eyes), figsize=(6 * len(eyes), 4.5), sharey=True)
    for ax, (name, (vd, bits, sh)) in zip(np.atleast_1d(axs), eyes.items()):
        v = np.roll(vd, -sh + NS // 2)
        n = len(bits)
        t = np.arange(2 * NS) / NS * UI * 1e12
        for k in range(1, n - 2):
            seg = v[(k * NS):(k * NS + 2 * NS)]
            if len(seg) == 2 * NS:
                ax.plot(t, 1e3 * seg, color="C0", lw=0.3, alpha=0.3)
        ax.axhline(100, color="C3", lw=0.8, ls="--")
        ax.axhline(-100, color="C3", lw=0.8, ls="--")
        ax.set_title(name + ", PRBS7, typical")
        ax.set_xlabel("ps")
        ax.grid(alpha=0.3)
    np.atleast_1d(axs)[0].set_ylabel("differential mV at the D termination")
    fig.tight_layout()
    fig.savefig(IMG, dpi=110)
    print("wrote", os.path.relpath(IMG, ROOT))


if __name__ == "__main__":
    main()
