#!/usr/bin/env python3
"""bank_path.py - the transmit path with the bank's EM coupling embedded in the circuit (spec S2-1 with the EM bypass;
docs/SIMULATION_PLAN.md section 2, item 2).  S2c, 2026-11-26.

bank_analyse.py adds |leak| x |path with the row a line| in phase: the leak as measured between 50 ohm ports.  In the
circuit the throws are not 50 ohm nodes in a row's stop band: the row's input reflects, so the voltage on SW1's throw is
up to twice the matched one, and SW2's throw sees the 50 ohm path in parallel with the row's output reactance (up to
twice the EM model's 25 ohm).  So here the EM coupling goes into the circuit as what it is: mutual admittances between
the bank's ten nodes (SW1 RFC, its four throws, SW2's four throws, SW2 RFC), and tx_path_12g's own network (both
PE42540 5-ports, the four rows as laid) is solved nodally with them.

- **EM ports** (bank_leak.py): 1-4 SW1's throws, 5-8 SW2's, 9 SW1 RFC, 10 SW2 RFC.  The runs excite 1-4 and 9, so every
  coupling with one end on SW1's side is measured (reciprocity gives the other direction).  Among SW2's own pads
  (5-8, 10) nothing is measured; that coupling sits in parallel with SW2's own isolation and needs a signal on an off
  throw first (second order), so it is left at zero.
- **Mutual admittance** of each pair (i, j): Y_ij = -2 S_ij / (Z0 (1 + S_ii)(1 + S_jj)) (weak coupling; S_jj of an
  unexcited port taken as 0: the throws are matched in the EM model, -31 dB in S2b's test).  Only the off-diagonal
  terms are added: each node's own copper is already in the circuit.
- Below the EM grid's 50 MHz the coupling is held at its 50 MHz value (pessimistic for a capacitive leak).
- **Monte Carlo:** tx_path_12g's own draws (same seeds, same order), each board solved with and without the coupling.
- **SW1's off-throw leak by its footprint (S2f, from S1c's fp_pe42540 EM; compact.json pe42540.offthrow_leak):** the
  EM coupling from the bank's line (BANK_A_IN) and RFC pin into the off rows' input lines, and from row A's line and
  RF1 pin into them, which the footprint's 4-port leaves out. It sits in parallel with the PE42540's own off-throw
  isolation (the vendor 5-port), then through the off row's filter and SW2. Added as mutual admittances between
  node 0 (SW1 RFC) or node 1 (row A's throw) and the off rows' throws (nodes 2-4), by the same weak-coupling formula;
  of the two driven ports at each node (line, pin) the larger |S| at each frequency.
  - The bank region's EM (bank_leak) measures RFC-to-throw coupling too, more coarsely, so `--offthrow max` (the
    default) takes, per entry and frequency, whichever of the two is larger; `add` sums them (it counts the
    footprint's coupling twice); `none` leaves it out. The nominal result is also given with the bank EM alone.
  - U206.23's pin reading is left out (S1c: a flat -58.3 dB at 0 deg, not physical); the off rows' lines are the
    measure. S1c bounds its effect at a -58 dB termination error.
  - U206's model (channel A) stands in for channel B's switch.

    ~/.local/micromamba/envs/em/bin/python sim/em_region/bank_path.py --ch A [--mc 300]
Writes build/bank_path_<ch>.json and docs/images/sim/bank_path_<ch>.png.
"""
import argparse
import json
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SIM = os.path.dirname(HERE)
ROOT = os.path.dirname(SIM)
for p in (HERE, SIM, os.path.join(SIM, "integrated_filters"), os.path.join(ROOT, "gen")):
    sys.path.insert(0, p)
import as_laid_rows as AL       # noqa: E402
import bank as BK               # noqa: E402
import bank_analyse as BA       # noqa: E402
import filters_bank as FB       # noqa: E402
import tx_path_12g as TP        # noqa: E402

Z0 = 50.0
NODE = {9: 0, 1: 1, 2: 2, 3: 3, 4: 4, 5: 5, 6: 6, 7: 7, 8: 8, 10: 9}     # EM port -> bank node
_BANK_S = TP.bank_s


def interp_c(fg, f, s):
    """Complex interpolation on magnitude (dB) and unwrapped phase; held flat outside f."""
    m = np.interp(fg, f, 20 * np.log10(np.maximum(np.abs(s), 1e-15)))
    ph = np.interp(fg, f, np.unwrap(np.angle(s)))
    return 10 ** (m / 20) * np.exp(1j * ph)


def coupling_y(f_em, cols, fg, scale=1.0):
    """(F, 10, 10) mutual admittances between the bank's nodes from the EM columns {excited port: S (10, F_em)}."""
    nf = len(fg)
    sii = {j: interp_c(fg, f_em, S[j - 1]) for j, S in cols.items()}
    acc = {}
    for j, S in cols.items():
        for i in range(1, S.shape[0] + 1):
            if i == j:
                continue
            s = interp_c(fg, f_em, S[i - 1])
            y = -2 * s / (Z0 * (1 + sii.get(i, 0.0)) * (1 + sii[j])) * scale
            key = tuple(sorted((i, j)))
            acc.setdefault(key, []).append(y)
    Y = np.zeros((nf, 10, 10), complex)
    for (i, j), ys in acc.items():
        y = sum(ys) / len(ys)                                 # both directions measured: their mean (reciprocal)
        Y[:, NODE[i], NODE[j]] = Y[:, NODE[j], NODE[i]] = y
    return Y


def s_to_y(S):
    n = S.shape[1]
    I = np.eye(n)[None]
    return np.linalg.solve(I + S, I - S) / Z0


def y_to_s(Y):
    n = Y.shape[1]
    I = np.eye(n)[None]
    return np.linalg.solve(I + Z0 * Y, I - Z0 * Y)


def bank_s_nodal(rows_abcd, on, sw1, sw2, Yc=None):
    """tx_path_12g.bank_s solved nodally, with the mutual admittances Yc (F, 10, 10) added between the nodes."""
    f = TP.F12
    nf = len(f)
    Y = np.zeros((nf, 10, 10), complex)

    def stamp(Yb, nodes):
        for a, p in enumerate(nodes):
            for b, q in enumerate(nodes):
                Y[:, p, q] += Yb[:, a, b]
    stamp(s_to_y(TP.pe42540_s5(f, on + 1, sw1)), [0, 1, 2, 3, 4])
    stamp(s_to_y(TP.pe42540_s5(f, on + 1, sw2)), [9, 5, 6, 7, 8])
    for k, m in enumerate(rows_abcd):
        stamp(s_to_y(TP.abcd_to_s2(m)), [1 + k, 5 + k])
    if Yc is not None:
        Y = Y + Yc
    e, i = [0, 9], list(range(1, 9))
    Yee, Yei, Yie, Yii = Y[:, e][:, :, e], Y[:, e][:, :, i], Y[:, i][:, :, e], Y[:, i][:, :, i]
    Yr = Yee - Yei @ np.linalg.solve(Yii, Yie)
    return y_to_s(Yr)


OFFTHROW_LINES = {3: "B", 5: "C", 4: "D"}            # fp_pe42540's line ports 3-5: ROW_AB_IN, ROW_AC_IN, ROW_AD_IN
OFFTHROW_FROM = {0: (1, 6), 1: (2, 7)}                # bank node: its EM ports (line, pin): BANK_A_IN / U206.13 (RFC),
                                                      # ROW_AA_IN / U206.18 (RF1)


def offthrow_y(fg, name="fp_pe42540", ports=(1, 2, 6, 7)):
    """(F, 10, 10) mutual admittances from SW1's footprint EM (S1c): nodes 0 and 1 to the off rows' throws."""
    sys.path.insert(0, os.path.join(SIM, "em_lib"))
    import em3d                                                     # noqa: E402
    f, _, A, B, _ = em3d.waves(name, list(ports))
    N = len(ports)
    Am = np.zeros((len(f), N, N), complex)
    for j, k in enumerate(ports):
        for i, m in enumerate(ports):
            Am[:, i, j] = A[k][m]
    Ai = np.linalg.inv(Am)
    Y = np.zeros((len(fg), 10, 10), complex)
    worst = {}
    for m, row in OFFTHROW_LINES.items():
        bm = np.stack([B[k][m] for k in ports], axis=1)
        Sm = np.einsum("fj,fji->fi", bm, Ai)                       # (nf, driven port): as analyse.offthrow_leak
        nv = 1 + BK.ORDER.index(row)
        for node, (pl, pp) in OFFTHROW_FROM.items():
            a, b = Sm[:, ports.index(pl)], Sm[:, ports.index(pp)]
            s = interp_c(fg, f, np.where(np.abs(a) >= np.abs(b), a, b))
            Y[:, node, nv] = Y[:, nv, node] = -2 * s / Z0
            sel = (fg >= 3.7e9) & (fg <= 12e9)
            worst["%s -> row %s" % ("SW1 RFC / bank line" if node == 0 else "row A's throw", row)] = \
                round(float(20 * np.log10(np.abs(s[sel]).max())), 1)
    return Y, worst


def combine(Yc, Yo, mode):
    if mode == "none" or Yo is None:
        return Yc
    if mode == "add":
        return Yc + Yo
    return np.where(np.abs(Yo) > np.abs(Yc), Yo, Yc)


def with_coupling(Yc):
    TP.bank_s = (lambda rows, on, a, b: bank_s_nodal(rows, on, a, b, Yc)) if Yc is not None else _BANK_S


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ch", default="A")
    ap.add_argument("--mc", type=int, default=0)
    ap.add_argument("--rows", default="ABCD")
    ap.add_argument("--board", default=TP.COPY, help="the board the EM runs were built from (bank_leak.BOARD)")
    ap.add_argument("--pads", choices=("em", "design"), default="em")
    ap.add_argument("--offthrow", choices=("max", "add", "none"), default="max",
                    help="SW1's footprint off-throw leak (S1c's fp_pe42540): with the bank EM, the larger, the sum, or none")
    ap.add_argument("--suffix", default="", help="outputs bank_path_<ch><suffix>.json/_curves.npz/.png")
    a = ap.parse_args()
    if a.pads == "em":
        AL.use_em_pads()
    f_em, cols = BA.load(a.ch)
    if not cols:
        print("no valid EM columns for channel", a.ch)
        return
    AL.use_built_line()
    AL.F = TP.F12
    f = TP.F12
    bd, res, rows_file, through = TP.setup_cached(a.board)
    P = TP.Path(bd, a.ch, res, rows_file, through)
    Yb = coupling_y(f_em, cols, f)
    Yo, ot_worst = offthrow_y(f) if a.offthrow != "none" else (None, {})
    Yc = combine(Yb, Yo, a.offthrow)
    # the nodal solve against tx_path_12g's connect(), no coupling, row 0
    rows0 = [P.row_abcd(k, {}, 1.0) for k in range(4)]
    chk = float(np.max(np.abs(bank_s_nodal(rows0, 0, None, None) - _BANK_S(rows0, 0, None, None))))
    out = dict(ch=a.ch, em_columns=sorted(cols), nodal_check_max_abs=chk, mc_n=a.mc, rows={},
               offthrow=dict(mode=a.offthrow, source="S1c fp_pe42540 (U206; compact.json pe42540.offthrow_leak)",
                             worst_3p7_12_db=ot_worst, stand_in=(a.ch != "A"),
                             note="U206.23's pin reading excluded as non-physical (flat -58.3 dB, 0 deg); S1c bounds "
                                  "its effect at a -58 dB termination error"))
    print("nodal vs connect, max |dS|: %.2e" % chk, flush=True)
    curves = {}
    for k, row in enumerate(BK.ORDER):
        if row not in a.rows:
            continue
        lo, hi = TP.PASS[row]
        ps = (f >= lo) & (f <= hi)
        sel = f >= 3.7e9
        t0 = time.time()
        with_coupling(None)
        r0 = P.response(k)
        rb = P.response(k, base=True)
        with_coupling(Yc)
        r1 = P.response(k)
        g0, g1, gb = TP.db(r0["s21"]), TP.db(r1["s21"]), TP.db(rb["s21"])
        ref0, ref1 = float(np.mean(g0[ps])), float(np.mean(g1[ps]))
        res_r = dict(pass_level_change_db=round(ref1 - ref0, 3), bands={})
        if Yo is not None:                              # the bank EM alone, nominal, to show what the leak adds
            with_coupling(Yb)
            gq = TP.db(P.response(k)["s21"])
            res_r["supp_3p7_12_bank_em_only_db"] = round(float(np.min((float(np.mean(gq[ps])) - gq)[sel])), 1)
            with_coupling(Yc)
        for lo_, hi_ in TP.STOP_BANDS:
            key = "%.1f-%.1f" % (lo_ / 1e9, hi_ / 1e9)
            res_r["bands"][key] = dict(supp_circuit_db=round(TP.worst_in(f, ref0 - g0, lo_, hi_, np.min), 1),
                                       supp_with_em_db=round(TP.worst_in(f, ref1 - g1, lo_, hi_, np.min), 1),
                                       rej_circuit_db=round(-TP.worst_in(f, g0 - gb, lo_, hi_), 1),
                                       rej_with_em_db=round(-TP.worst_in(f, g1 - gb, lo_, hi_), 1))
        res_r["supp_3p7_12_circuit_db"] = round(float(np.min((ref0 - g0)[sel])), 1)
        res_r["supp_3p7_12_with_em_db"] = round(float(np.min((ref1 - g1)[sel])), 1)
        res_r["at_ghz"] = round(float(f[sel][np.argmin((ref1 - g1)[sel])] / 1e9), 2)
        # the row's other stop bands (S2-3's, below 3.7 GHz) through the whole path, for the record
        res_r["low_bands"] = {}
        for lo_, hi_, _req in BA.REQ[row]:
            if hi_ <= 3.7e9:
                key = "%.2f-%.2f" % (lo_ / 1e9, hi_ / 1e9)
                res_r["low_bands"][key] = dict(supp_circuit_db=round(TP.worst_in(f, ref0 - g0, lo_, hi_, np.min), 1),
                                               supp_with_em_db=round(TP.worst_in(f, ref1 - g1, lo_, hi_, np.min), 1))
        c = dict(g0=g0, g1=g1, gb=gb, ref0=ref0, ref1=ref1)
        if a.mc:
            rng = np.random.default_rng(100 + k + (0 if a.ch == "A" else 50))
            s0, s1, rj1 = [], [], []
            for _ in range(a.mc):
                board = FB.vary_board(rng)
                d = {r_.row: AL.draws(rng, r_) for r_ in P.rows}
                sw = (TP.vary_pe(rng), TP.vary_pe(rng))
                sec = FB.vary_section(rng, board["pad_board"])
                var = dict(pe=dict(il_db=rng.uniform(-0.1, 0.1), ph_deg=rng.uniform(-1, 1)),
                           balun=dict(lm=rng.uniform(0.8, 1.2), il_db=rng.uniform(-0.1, 0.1), ph_deg=rng.uniform(-2, 2)),
                           rt_q=rng.uniform(45, 55), rt_qb=rng.uniform(45, 55), sma=rng.uniform(0.9, 1.1))
                with_coupling(None)
                x0 = TP.db(P.response(k, board, d, sw, sec, var)["s21"])
                xb = TP.db(P.response(k, board, d, sw, sec, var, base=True)["s21"])
                with_coupling(Yc)
                x1 = TP.db(P.response(k, board, d, sw, sec, var)["s21"])
                s0.append(float(np.mean(x0[ps])) - x0)
                s1.append(float(np.mean(x1[ps])) - x1)
                rj1.append(x1 - xb)
            s0, s1, rj1 = np.min(s0, 0), np.min(s1, 0), np.max(rj1, 0)
            res_r["mc"] = dict(supp_3p7_12_circuit_db=round(float(np.min(s0[sel])), 1),
                               supp_3p7_12_with_em_db=round(float(np.min(s1[sel])), 1),
                               at_ghz=round(float(f[sel][np.argmin(s1[sel])] / 1e9), 2),
                               bands={"%.1f-%.1f" % (lo_ / 1e9, hi_ / 1e9):
                                      dict(supp_circuit_db=round(TP.worst_in(f, s0, lo_, hi_, np.min), 1),
                                           supp_with_em_db=round(TP.worst_in(f, s1, lo_, hi_, np.min), 1),
                                           rej_with_em_db=round(-TP.worst_in(f, rj1, lo_, hi_), 1))
                                      for lo_, hi_ in TP.STOP_BANDS})
            c.update(s0_mc=s0, s1_mc=s1)
        with_coupling(None)
        out["rows"][row] = res_r
        curves[row] = c
        print(a.ch, row, "%.0f s" % (time.time() - t0), json.dumps(res_r), flush=True)
    json.dump(out, open(os.path.join(ROOT, "build", "bank_path_%s%s.json" % (a.ch, a.suffix)), "w"), indent=1)
    np.savez_compressed(os.path.join(ROOT, "build", "bank_path_%s%s_curves.npz" % (a.ch, a.suffix)), f=f,
                        **{"%s_%s" % (r, k): v for r, c in curves.items() for k, v in c.items()})
    plot(f, curves, a.ch, a.suffix)


def plot(f, curves, ch, suffix=""):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, axs = plt.subplots(2, 2, figsize=(13, 8.5), sharex=True)
    for ax, row in zip(axs.flat, BK.ORDER):
        if row not in curves:
            ax.set_visible(False)
            continue
        c = curves[row]
        ax.plot(f / 1e9, c["ref0"] - c["g0"], "C0", lw=1, label="circuit (tx_path_12g), nominal")
        ax.plot(f / 1e9, c["ref1"] - c["g1"], "C3", lw=1, label="with the bank's EM coupling, nominal")
        if "s1_mc" in c:
            ax.plot(f / 1e9, c["s0_mc"], "C0:", lw=1, label="circuit, worst of the Monte Carlo")
            ax.plot(f / 1e9, c["s1_mc"], "C3:", lw=1, label="with EM, worst of the Monte Carlo")
        ax.axhline(40, color="k", ls="--", lw=0.8, label="S2-1: 40 dB")
        ax.axvline(3.7, color="0.5", lw=0.6)
        ax.set_ylim(0, 160)
        ax.set_xlim(0, 12)
        ax.grid(alpha=0.3)
        ax.set_title("channel %s, row %s: below the pass band, balun pin 1 to the jack" % (ch, row), fontsize=9)
        ax.set_ylabel("dB below the mean pass-band level")
        if row == "A":
            ax.legend(fontsize=7)
    for ax in axs[1]:
        ax.set_xlabel("GHz")
    fig.tight_layout()
    p = os.path.join(ROOT, "docs", "images", "sim", "bank_path_%s%s.png" % (ch, suffix))
    fig.savefig(p, dpi=110)
    print("wrote", os.path.relpath(p, ROOT))


if __name__ == "__main__":
    main()
