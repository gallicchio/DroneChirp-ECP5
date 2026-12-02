#!/usr/bin/env python3
"""refclk_zdiff.py - the pod's REFCLK (LMK1D1204 OUT0 -> C135/C136 -> J1 -> the Brain-1's MGTREFCLK0), 117.1875 MHz
LVDS, with each segment's real differential impedance, against the same path at an ideal 100 ohm.  S2h, 2026-11-27.

Why: clock_paths, serdes_eye and pair_skew model each leg alone (S1b's single-line library: about 50 ohm a leg on
In2/In3 at 0.20 mm), so a pair laid coupled is in effect 100 ohm differential.  Layout agent 9's 2D solves give
0.20-0.22 mm legs at a 0.15 mm gap on the 6-layer In2/In3 about 82-87 ohm, and the pod release agent's table about 86
ohm for RC2's REFCLK on In2 at 0.151 mm.

The leg (balanced drive, so each leg is the odd-mode half circuit): the copper as pair_skew.Board.leg walks it on the
board, each In2/In3 piece split into its coupled share (the coupled length found per layer on the board: segments of
the two legs parallel, edge gap 0.3 mm or less) at Z = Zdiff/2 and the rest at the single line's Z, both with the
single line's propagation (stripline: the odd mode's eeff is the line's); F/B pieces as tx_path_12g.line; vias as
clock_paths.via; C135 100 nF; J1 and the carrier as serdes_eye.carrier; the receiver 50 ohm a leg || 0.4 pF
(clock_paths.receiver_z: the GTP's internal 100 ohm).  The driver (LMK1D1204, VOD 350 mV typ into 100 ohm, 250 min):
two bounds, back-matched (50 ohm a leg) and current-mode (1 k a leg), each scaled to its VOD at DC.  The clock:
alternating bits at UI = 1 / (2 x 117.1875 MHz), 0.25 ns 20-80 % edges (serdes_eye.waveform).

Judged against the Brain-1's MGTREFCLK input, a Zynq Z-7015 GTP: 350 mV differential p-p at least (DS187 Table 86,
VIDIFF 350-2000 mV; docs/research/SYZYGY_TXR_FACTS.md.  250 mV, used here until 2026-12-01, is the GTX's, DS191), as the swing's
worst point after each edge; and the crossing slope (V/ns), which sets the input's added jitter.

    ~/.local/micromamba/envs/em/bin/python sim/refclk_zdiff.py [--board B] [--zdiff 86] [--out build/refclk_zdiff.json]
The pod's REFCLK (pair_skew.PAIRS); shared by parity, it would need the ECP5's own pair and receiver to run there.  The
models' general fix since (pair_skew.Board.pair, clock_paths' coupled pieces: serdes_eye, clock_paths, pair_skew) covers
every pair on both boards.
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
import extract_rf as X          # noqa: E402
import pair_skew as PS          # noqa: E402
import rfparts as rp            # noqa: E402
import serdes_eye as SE         # noqa: E402
import tx_path_12g as TP        # noqa: E402

F = np.arange(5e6, 6e9 + 1, 5e6)
W = 2 * np.pi * F
FCLK = 117.1875e6
VOD_TYP, VOD_MIN, VID_REQ = 0.350, 0.250, 0.350      # VID_REQ: DS187 Table 86 (S5, 2026-12-01; 0.250 until then)


def coupled_mm(board, p_net, n_net, gap_max=0.3):
    """The two legs' coupled length per inner layer (parallel within 5 deg, edge gap <= gap_max)."""
    B = X.load(board)
    sh = lambda n: n.split("/")[-1]
    out = {}
    for layer in ("In2.Cu", "In3.Cu"):
        P = [s for s in B["segs"] if sh(s["net"]) == p_net and s["layer"] == layer]
        N = [s for s in B["segs"] if sh(s["net"]) == n_net and s["layer"] == layer]
        tot = 0.0
        for s in P:
            (ax, ay), (bx, by) = s["a"], s["b"]
            L = math.dist(s["a"], s["b"])
            if L < 0.05:
                continue
            ux, uy = (bx - ax) / L, (by - ay) / L
            for t in N:
                (cx, cy), (dx, dy) = t["a"], t["b"]
                M = math.dist(t["a"], t["b"])
                if M < 0.05 or abs(ux * (dx - cx) / M + uy * (dy - cy) / M) < 0.996:
                    continue
                if abs((cx - ax) * (-uy) + (cy - ay) * ux) - (s["w"] + t["w"]) / 2 > gap_max:
                    continue
                p0, p1 = (cx - ax) * ux + (cy - ay) * uy, (dx - ax) * ux + (dy - ay) * uy
                tot += max(0.0, min(L, max(p0, p1)) - max(0.0, min(p0, p1)))
        out[layer] = tot
    return out


def inner(mm, w, layer, z_override=None):
    z, gam = TP.lib().zg(layer.split(".")[0], w, None, F)
    if z_override is not None:
        z = z_override + 0 * z
    gl = gam * mm * 1e-3
    return np.array([[np.cosh(gl), z * np.sinh(gl)], [np.sinh(gl) / z, np.cosh(gl)]])


def leg_abcd(hops, frac, zdiff):
    """frac: each inner layer's coupled share of its length; zdiff: the coupled sections' Zdiff (None: the single
    line's own Z, i.e. the models' ideal)."""
    mats = []
    for h in hops:
        if "part" in h:
            pad = rp.shunt(1j * W * 0.075e-12)
            mats += [pad, rp.series(rp.Capacitor(100e-9).z(F)), pad]
            continue
        for q in h["pieces"]:
            if q.get("via"):
                mats.append(CP.via(F, q["layers"]))
                continue
            L, lay, w = q["len_mm"], q["layer"], q["w_mm"]
            if lay in ("F.Cu", "B.Cu"):
                mats.append(TP.line(F, L, w, [0.3, 0.3], layer=lay))
                continue
            c = frac.get(lay, 0.0) * L
            if zdiff is not None and c > 1e-3:
                mats.append(inner(c, w, lay, zdiff / 2))
                if L - c > 1e-3:
                    mats.append(inner(L - c, w, lay))
            else:
                mats.append(inner(L, w, lay))
    mats.append(SE.carrier(F))
    return rp.cascade(*mats)


def response(M, rs):
    zs, ypin = CP.driver(F, rs)
    Mf = rp.cascade(rp.series(zs), rp.shunt(ypin), M)
    zl = CP.receiver_z(F, 50.0)
    return zl / (Mf[0, 0] * zl + Mf[0, 1])


def clock_metrics(H, rs, vod):
    keep = (SE.UI, SE.TR_2080)
    SE.UI, SE.TR_2080 = 1 / (2 * FCLK), 0.25e-9
    bits = np.array([1, 0] * 16, float)
    v = SE.waveform(bits, H, F)                            # one leg, +-1 V open circuit
    SE.UI, SE.TR_2080 = keep
    h0 = abs(np.interp(0.0, F, H.real) if F[0] > 0 else H[0].real)
    h0 = abs(H[0])                                          # the DC transfer (5 MHz)
    vd = 2 * v * (vod / 2) / h0                             # differential, scaled to VOD at DC
    ns = SE.NS
    t = np.arange(len(vd)) * (1 / (2 * FCLK)) / ns
    zc = np.where(np.diff(np.sign(vd)) != 0)[0]
    slopes = [abs(vd[i + 1] - vd[i]) / (t[1] - t[0]) * 1e-9 for i in zc]   # V/ns at each crossing
    worst = []
    for a, b in zip(zc[:-1], zc[1:]):                       # each half period's flat top: from 0.6 ns after its crossing
        k0 = a + int(0.6e-9 / (t[1] - t[0]))                # to 0.6 ns before the next (S5, 2026-12-01: it ran to the
        k1 = b - int(0.6e-9 / (t[1] - t[0]))                # next crossing and so read the next edge's start as a dip:
        if k0 < k1:                                         # 400 mV where the top's lowest point is 434-478 mV)
            worst.append(np.min(np.abs(vd[k0:k1])))
    return dict(vdiff_pp_worst_mV=round(2e3 * float(min(worst)), 1), vdiff_pp_max_mV=round(2e3 * float(np.max(np.abs(vd))), 1),
                slope_v_per_ns=round(float(np.median(slopes)), 3))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--board", default=os.path.join(ROOT, "build", "podfix_s2h", "RC2.kicad_pcb"))
    ap.add_argument("--zdiff", type=float, nargs="*", default=[86.0, 82.0])
    ap.add_argument("--out", default=os.path.join(ROOT, "build", "refclk_zdiff.json"))
    a = ap.parse_args()
    TP.LINE_LIB = True
    bd = PS.Board(a.board)
    spec = [p for p in PS.PAIRS if p[0].startswith("REFCLK (")][0]
    hops = {leg: bd.leg(spec[i]) for leg, i in (("P", 3), ("N", 4))}
    cm = coupled_mm(a.board, "REFCLK_P", "REFCLK_N")
    lens = {}
    for h in hops["P"]:
        for q in h.get("pieces", []):
            if not q.get("via"):
                lens[q["layer"]] = lens.get(q["layer"], 0.0) + q["len_mm"]
    frac = {l: min(1.0, cm.get(l, 0.0) / lens[l]) for l in ("In2.Cu", "In3.Cu") if lens.get(l)}
    z_single = {l: float(np.real(TP.lib().zg(l.split(".")[0], 0.2, None, np.array([FCLK]))[0][0])) for l in frac}
    out = dict(board=os.path.relpath(a.board, ROOT), clock_hz=FCLK, leg_mm=lens, coupled_mm=cm, coupled_share=frac,
               single_line_z_ohm=z_single, note="odd-mode half circuit; P leg's copper; N alike", cases={})
    for zd in [None] + list(a.zdiff):
        M = leg_abcd(hops["P"], frac, zd)
        name = "ideal (each leg alone, %.0f ohm diff)" % (2 * np.mean(list(z_single.values()))) if zd is None else \
            "coupled sections at %.0f ohm diff" % zd
        r = {}
        for drv, rs in (("back-matched 50 ohm", 50.0), ("current-mode 1 k", 1000.0)):
            H = response(M, rs)
            r[drv] = {"VOD %.0f mV" % (1e3 * vod): clock_metrics(H, rs, vod) for vod in (VOD_TYP, VOD_MIN)}
        zs, ypin = CP.driver(F, 50.0)
        zin = TP.AL.zin(M, CP.receiver_z(F, 50.0))
        g = (zin - 50.0) / (zin + 50.0)
        r["return_loss_at_driver_db"] = {"%.0f MHz" % (k * FCLK / 1e6): round(float(20 * np.log10(abs(np.interp(k * FCLK, F, np.abs(g))))), 1)
                                         for k in (1, 3, 5, 9)}
        out["cases"][name] = r
        print(name, json.dumps(r), flush=True)
    out["required"] = "MGTREFCLK: %.0f mV differential p-p at least (VIDIFF)" % (1e3 * VID_REQ)
    json.dump(out, open(a.out, "w"), indent=1)
    print(json.dumps({k: v for k, v in out.items() if k != "cases"}))


if __name__ == "__main__":
    main()
