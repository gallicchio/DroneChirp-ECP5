#!/usr/bin/env python3
"""loopback_stub.py - parity item P28: the loopback line as a stub on each flip-flop leg, with the legs re-planned
(each tap's pad on the Q line, the loopback tap nearest the pin: the shape the tap helper is designing), swept over the
tap-to-mux line length, in both RX_SEL states.  S2d, 2026-11-26.

With the loopback deselected (flight: the RX on the samplers) the HD3SS3212's loopback port is open, and C?08's line to
it hangs on the Q node through the 20 ohm tap; selected, it ends in the RX's 50 ohm.  sim/PATH_MODEL.md 10.4 has the
release candidate's figures; this sizes the layout options.

The re-planned leg, Q pin to the balun pin, 0.20 mm wide: 0.40 mm to the loopback tap R?05's pad (on the line), 0.55 mm
to R?84's, (ECP5: 0.55 mm to R14?1's), 0.55 mm to the choke's 0603 pad, 0.30 mm to C?09, its far pad, 0.5 mm of
0.29 mm to the balun.  The taps' far sides as sim/tap_branches.py (whose models this uses).  The transmit path is the
pod's release candidate (tx_path_12g, channel A, nominal, EM pads, the fixed taps, the stub loss) with tx_path_12g's
LEG_ABCD hook; for the ECP5 board its legs and RX path on the pod's path (the ECP5 board is not routed): the legs'
share of the ripple and the state difference, not the ECP5's own rows.

Measures per loop length (C?08 to the mux, 0.20 mm): the in-band ripple of the jack's voltage with the loopback off;
the largest shape difference between the two states (levels aligned); the mean level shift; on the ECP5 the 5 Gb/s
balun eye with the stub; for the 30 ohm option the same and the loopback eye at the RX (150 mV / 0.30 UI asked).

    ~/.local/micromamba/envs/em/bin/python sim/loopback_stub.py [--c08]
Writes build/loopback_stub.json and docs/images/sim/loopback_stub.png.

--c08 (S2e, 2026-11-26): C?08, the loopback DC block, at 1 uF against the 100 nF as built (row A's 0.6-0.7 dB floor
between the RX_SEL states), at the re-plans' C?08-to-mux lengths (pod lane 1 <= 6 mm, lane 0 13-15 mm; ECP5 <= 5 mm),
20 ohm tap.  The cases (C08_CASES): 100 nF X7R as built (rfparts' 0.30 nH); 1 uF X5R nominal; 1 uF at its low corner
(-10 % tolerance and its DC-bias loss, 0.7 uF) with 0.45 nH.  Writes build/loopback_stub_c08.json and
docs/images/sim/loopback_stub_c08.png.  Result: no change (within 0.01 dB nominal).  100 nF is 0.16 ohm at 10 MHz
against the selected loopback's ~56 ohm, so C?08 never set the floor; S2d's truncated feed (tap_branches.choke_z)
raised it, and the 0.5 dB left is the loopback's load on the Q node, as in rows B-D.
"""
import json
import os
import shutil
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import rfparts as rp            # noqa: E402
import tap_branches as T        # noqa: E402
import tx_path_12g as TP        # noqa: E402

LENGTHS = [4.0, 8.0, 12.0, 20.0]
PASS = {"A": (10e6, 350e6), "B": (200e6, 1100e6), "C": (650e6, 1875e6), "D": (200e6, 1450e6)}
GNSS_STOP = (1.50e9, 1.67e9)                       # row C's own notch, kept out of its ripple
RC = os.path.join(ROOT, "build", "rc_board_1125_2312.kicad_pcb")
# (label, C, ESL, tan d): C?08 as built and the 1 uF option (S2e)
C08_CASES = [("100 nF as built", 100e-9, 0.30e-9, 1e-3), ("1 uF", 1e-6, 0.30e-9, 1e-3),
             ("1 uF low corner (0.7 uF, 0.45 nH)", 0.7e-6, 0.45e-9, 0.05)]
C08_LENGTHS = {"pod": [4.0, 6.0, 13.0, 15.0], "ecp5": [4.0, 5.0]}


def grid(f):
    T.F, T.W = f, 2 * np.pi * f


def nodes(board, r_loop):
    n = [(0.40, [T.P4, ("tap", r_loop, "loop")]), (0.55, [T.P4, ("tap", 330, "inj")])]
    if board == "ecp5":
        n.append((0.55, [T.P4, ("tap", 1000, "tp")]))
    return n + [(0.55, [T.P6, T.CH]), (0.30, [])]


def leg_abcd(f, board, loop_mm, loop_on, r_loop=20.0):
    """Q pin -> the re-planned taps -> C?09 -> 0.5 mm -> the balun pin."""
    grid(f)
    T.CFG.update(board=board, loop_mm=loop_mm)
    ms = []
    for mm, parts in nodes(board, r_loop):
        ms.append(T.ln(mm, 0.20))
        if parts:
            ms.append(rp.shunt(sum(T.part_y(p, loop_on) for p in parts)))
    ms += [rp.series(T.cap(10e-9)), rp.shunt(T.pad()), T.ln(0.5, 0.29)]
    return rp.cascade(*ms)


def balun_h(f, board, loop_mm, loop_on, r_loop=20.0):
    """V at the balun leg (25 ohm) per V of the Q's open-circuit source (50 ohm || 0.4 pF), and V at the loop node."""
    grid(f)
    w = 2 * np.pi * f
    zsrc = 1 / (1 / 50.0 + 1j * w * 0.4e-12)
    m = leg_abcd(f, board, loop_mm, loop_on, r_loop)
    vb = T.vt(rp.cascade(rp.series(zsrc), m), 25.0 + 0 * w)
    # V at the loop node (the first): the rest of the leg from there, into 25 ohm
    rest = rp.cascade(*[x for x in _rest(f, board, loop_mm, loop_on, r_loop)])
    zin1 = T.zl_of(rest, 25.0 + 0 * w)
    vloop = T.vt(rp.cascade(rp.series(zsrc), T.ln(0.40, 0.20)), zin1)
    return vb, vloop


def _rest(f, board, loop_mm, loop_on, r_loop):
    grid(f)
    T.CFG.update(board=board, loop_mm=loop_mm)
    out = []
    for i, (mm, parts) in enumerate(nodes(board, r_loop)):
        if i:
            out.append(T.ln(mm, 0.20))
        if parts:
            out.append(rp.shunt(sum(T.part_y(p, loop_on) for p in parts)))
    return out + [rp.series(T.cap(10e-9)), rp.shunt(T.pad()), T.ln(0.5, 0.29)]


def eyes(board, loop_mm, r_loop):
    """The balun eye with the loopback off (its stub) and the loopback eye at the RX (selected), at the board's rate."""
    f = np.arange(5e6, 12e9 + 1, 5e6)
    T.CFG.update(rate=5e9 if board == "ecp5" else 3.75e9)
    vb_off, _ = balun_h(f, board, loop_mm, False, r_loop)
    _, vl_on = balun_h(f, board, loop_mm, True, r_loop)
    grid(f)
    T.CFG.update(board=board, loop_mm=loop_mm)
    hb, _ = T.eye_of(vb_off, vb_off)
    hr_v = _rx_h(f, vl_on, r_loop)
    hr, wr = T.eye_of(hr_v, hr_v, vth=0.075)
    return dict(balun_eye_off_mV=round(1e3 * hb, 1), loopback_rx_eye_mV=round(1e3 * hr, 1),
                loopback_rx_width_ps=round(1e12 * wr, 1))


def _rx_h(f, vnode, r_loop):
    grid(f)
    zt = 1 / (T.pad() + 1 / T.loopback_far(True))
    v_far = vnode * zt / (T.res(r_loop) + zt)
    m = rp.cascade(rp.series(T.c08()), T.ln(T.CFG["loop_mm"], 0.20), T.rx_path())
    return v_far * T.vt(m, T.z_rx())


def path_metrics(P, board, loop_mm, r_loop):
    f = TP.F12
    hs = {}
    for state in (False, True):
        TP.LEG_ABCD = lambda path, ff, k, b, s=state: leg_abcd(ff, board, loop_mm, s, r_loop)
        hs[state] = {TP.BK.ORDER[k]: TP.db(P.response(k)["h"]) for k in range(4)}
    TP.LEG_ABCD = None
    out = {}
    for row, (lo, hi) in PASS.items():
        s = (f >= lo) & (f <= hi)
        if row == "C":
            s &= ~((f > GNSS_STOP[0]) & (f < GNSS_STOP[1]))
        g0, g1 = hs[False][row], hs[True][row]
        shift = float(g1[s].mean() - g0[s].mean())
        d = (g1 - shift) - g0
        j = int(np.argmax(np.abs(d[s])))
        out[row] = dict(ripple_off_db=round(float(np.ptp(g0[s])), 2), ripple_on_db=round(float(np.ptp(g1[s])), 2),
                        state_shape_diff_db=round(float(np.abs(d[s]).max()), 2), mean_shift_db=round(shift, 2),
                        state_shape_diff_at_mhz=round(float(f[s][j] / 1e6), 1))
    out["worst_state_shape_diff_db"] = max(v["state_shape_diff_db"] for v in out.values() if isinstance(v, dict))
    out["worst_mean_shift_db"] = max(abs(v["mean_shift_db"]) for v in out.values() if isinstance(v, dict) and "mean_shift_db" in v)
    return out, hs


def setup():
    TP.AL.use_em_pads()
    TP.COPY = os.path.join(ROOT, "build", "loopback_stub_board.kicad_pcb")
    shutil.copy2(RC, TP.COPY)
    TP.AL.use_built_line()
    TP.AL.F = TP.F12
    bd, res, rows_file, through = TP.setup_cached(TP.COPY)
    return TP.Path(bd, "A", res, rows_file, through)


def main():
    if "--c08" in sys.argv[1:]:
        return main_c08()
    P = setup()
    out = dict(note="P28; re-planned legs on the pod RC's path (ch A, nominal); ECP5 legs as a stand-in on it",
               lengths_mm=LENGTHS, feed=T.CFG["feed"], boards={})
    curves = {}
    for board in ("pod", "ecp5"):
        rb = {}
        for r_loop in (20.0, 30.0):
            for lm in LENGTHS + ([37.0] if board == "pod" else []):
                m, hs = path_metrics(P, board, lm, r_loop)
                m.update(eyes(board, lm, r_loop))
                key = "%g ohm, %g mm" % (r_loop, lm)
                rb[key] = m
                curves[(board, r_loop, lm)] = hs
                print(board, key, json.dumps(m), flush=True)
        out["boards"][board] = rb
    json.dump(out, open(os.path.join(ROOT, "build", "loopback_stub.json"), "w"), indent=1)
    plot(curves)


def plot(curves):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    f = TP.F12
    fig, axs = plt.subplots(2, 4, figsize=(16, 7.5), sharex="col")
    for i, board in enumerate(("pod", "ecp5")):
        for j, row in enumerate("ABCD"):
            ax = axs[i, j]
            lo, hi = PASS[row]
            s = (f >= lo * 0.8) & (f <= hi * 1.15)
            for n, lm in enumerate(LENGTHS):
                hs = curves[(board, 20.0, lm)]
                ax.plot(f[s] / 1e9, hs[False][row][s], "C%d" % n, lw=1, label="%g mm, loopback off" % lm)
                ax.plot(f[s] / 1e9, hs[True][row][s], "C%d:" % n, lw=1, label="%g mm, selected" % lm)
            ax.axvspan(lo / 1e9, hi / 1e9, color="0.9", zorder=0)
            ax.grid(alpha=0.3)
            ax.set_title("%s legs, row %s (20 ohm tap)" % (board, row), fontsize=9)
            if j == 0:
                ax.set_ylabel("jack voltage, dB re V_REF")
            if i == 1:
                ax.set_xlabel("GHz")
    axs[0, 0].legend(fontsize=6)
    fig.suptitle("P28: the loopback line's stub on re-planned flip-flop legs, both RX_SEL states (pod RC path, ch A)")
    fig.tight_layout()
    p = os.path.join(ROOT, "docs", "images", "sim", "loopback_stub.png")
    fig.savefig(p, dpi=100)
    print("wrote", p)


def main_c08():
    """C?08 at 1 uF against 100 nF (S2e): the state difference, the flight-state ripple and the eyes."""
    P = setup()
    out = dict(note="S2e: C?08 at 1 uF; re-planned legs on the pod RC's path (ch A, nominal), 20 ohm tap; ECP5 legs as "
                    "a stand-in on it", cases=[c[0] for c in C08_CASES], lengths_mm=C08_LENGTHS, feed=T.CFG["feed"],
               boards={})
    curves = {}
    keep = {k: T.CFG[k] for k in ("c08", "c08_esl", "c08_tand")}
    for board in ("pod", "ecp5"):
        rb = {}
        for lab, c, esl, tand in C08_CASES:
            T.CFG.update(c08=c, c08_esl=esl, c08_tand=tand)
            for lm in C08_LENGTHS[board]:
                m, hs = path_metrics(P, board, lm, 20.0)
                m.update(eyes(board, lm, 20.0))
                key = "%s, %g mm" % (lab, lm)
                rb[key] = m
                curves[(board, lab, lm)] = hs
                print(board, key, json.dumps(m), flush=True)
        out["boards"][board] = rb
    T.CFG.update(keep)
    json.dump(out, open(os.path.join(ROOT, "build", "loopback_stub_c08.json"), "w"), indent=1)
    plot_c08(curves)


def plot_c08(curves):
    """The state difference (selected minus off, levels aligned) per row, pod legs, at 4 / 6 / 13 / 15 mm."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    f = TP.F12
    col = ["#2a78d6", "#eb6834", "#1baf7a"]        # the cases, fixed order
    lens = C08_LENGTHS["pod"]
    fig, axs = plt.subplots(len(lens), 4, figsize=(16, 2.6 * len(lens) + 0.6), sharex="col")
    for i, lm in enumerate(lens):
        for j, row in enumerate("ABCD"):
            ax = axs[i, j]
            lo, hi = PASS[row]
            s = (f >= lo) & (f <= hi)
            if row == "C":
                s &= ~((f > GNSS_STOP[0]) & (f < GNSS_STOP[1]))
            for n, (lab, *_r) in enumerate(C08_CASES):
                hs = curves[("pod", lab, lm)]
                g0, g1 = hs[False][row], hs[True][row]
                d = (g1 - (g1[s].mean() - g0[s].mean())) - g0
                ax.plot(f[s] / 1e9, d[s], color=col[n], lw=1.2, ls="-" if n < 2 else "--",
                        label="C?08 " + lab)
            ax.axhline(0, color="0.6", lw=0.6)
            ax.grid(alpha=0.25)
            if row == "A":
                ax.set_xscale("log")
            ax.set_title("row %s, C?08 to mux %g mm" % (row, lm), fontsize=9)
            if j == 0:
                ax.set_ylabel("selected - off, dB\n(levels aligned)")
            if i == len(lens) - 1:
                ax.set_xlabel("GHz")
    axs[0, 0].legend(fontsize=7)
    fig.suptitle("C?08 (loopback DC block) 1 uF against 100 nF: the transmit band's change between RX_SEL states "
                 "(pod legs, 20 ohm tap, RC path ch A)", fontsize=10)
    fig.tight_layout()
    p = os.path.join(ROOT, "docs", "images", "sim", "loopback_stub_c08.png")
    fig.savefig(p, dpi=100)
    print("wrote", p)


if __name__ == "__main__":
    main()
