#!/usr/bin/env python3
"""lfcv_em.py - row D (the CHORD row, D-7) with its first LFCV-1450+ (FL?401) as S1c's openEMS footprint
(em_lib/data/touchstone/fp_lfcv.s4p) and Mini-Circuits' .s2p across its pins, bounding the vendor file's reference
planes.  S2e, 2026-11-26.

Mini-Circuits measured the LFCV-1450+ on its TB-526+ test board and the .s2p does not say where the planes are.  If
the file includes the fixture's pads, the board's own (about 0.3 pF a pin, in the EM model) count twice.  The cases
(as_laid_rows.LFCV_EM):
  walk      the walked copper and the vendor files alone, as every earlier run (chains.PAD_C: the board's pads taken
            as the test board's, so the file is assumed to hold them);
  pins      the EM footprint, the vendor planes at the part's pins (nothing to remove), FL?402.2's board pad added;
  deembed   the same, with C_FIX of fixture pad removed from each port of both LFCVs (C_FIX 0.30 pF, the board's own
            pad, the upper bound; 0.15 pF also run);
  ", FL?403 too"  also the row's LFCG-1800+ (FL?403) by S1b's fp_lfcg.s4p (FL2101's footprint, a labelled stand-in:
            the same GE0805C land and a straight line in and out; as_laid_rows.LFCG_EM), the same planes rule, its
            de-embedding 0.10 pF a port (its pads' own, fp_lfcg's pi fits).
"pins" and "deembed" bound the question; "walk" is the model so far.  Judged: the jack's in-band level and ripple
(200-1450 MHz, the transmit path, tx_path_12g nominal on the release candidate, both channels, EM pads, the fixed taps,
the stub loss) and the row's rejection at 3.7-12 GHz (S2-1's bands, nominal; tx_path_12g.row_metrics).

    ~/.local/micromamba/envs/em/bin/python sim/lfcv_em.py [--rows ABC]
Writes build/lfcv_em.json and docs/images/sim/lfcv_em.png.

--rows ABC (coordinator, 2026-11-26): each row's LFCG on the GE0805C land by fp_lfcg.s4p (FL?101 its own part;
FL?201 and FL?304 labelled stand-ins), walk / pins / de-embedded 0.10 pF a port, the jack's in-band level and ripple
(row C's GNSS notch, 1.50-1.67 GHz, left out) and the row's own rejection at 3.7-12 GHz (nominal; S2-2 asks 30 dB on
the worst board).  Writes build/lfcg_em_rows.json and docs/images/sim/lfcg_em_rows.png.
"""
import json
import os
import shutil
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import tx_path_12g as TP        # noqa: E402

AL = TP.AL
RC = os.path.join(ROOT, "build", "rc_board_1125_2312.kicad_pcb")
C_PAD = 0.30e-12
CASES = [("walk", None, False), ("pins", dict(mode="pins", c_fix=0.0, c_pad=C_PAD), False),
         ("deembed 0.15 pF", dict(mode="deembed", c_fix=0.15e-12, c_pad=C_PAD), False),
         ("deembed 0.30 pF", dict(mode="deembed", c_fix=0.30e-12, c_pad=C_PAD), False),
         ("pins, FL?403 too", dict(mode="pins", c_fix=0.0, c_pad=C_PAD), True),
         ("deembed 0.30 pF, FL?403 too", dict(mode="deembed", c_fix=0.30e-12, c_fix_lfcg=0.10e-12, c_pad=C_PAD), True)]


ROW_CASES = [("walk", None, False), ("pins", dict(mode="pins", c_fix=0.0, c_pad=C_PAD), True),
             ("deembed 0.10 pF", dict(mode="deembed", c_fix=0.30e-12, c_fix_lfcg=0.10e-12, c_pad=C_PAD), True)]
GNSS_STOP = (1.50e9, 1.67e9)


def setup():
    AL.use_em_pads()
    TP.COPY = os.path.join(ROOT, "build", "lfcv_em_board.kicad_pcb")
    shutil.copy2(RC, TP.COPY)
    AL.use_built_line()
    AL.F = TP.F12
    return TP.setup_cached(TP.COPY)


def main_rows(rows):
    bd, res, rows_file, through = setup()
    f = TP.F12
    out = dict(note="S2e: each row's LFCG by fp_lfcg.s4p (FL?101 its own part; the others labelled stand-ins)", rows={})
    curves = {}
    for row in rows:
        k = TP.BK.ORDER.index(row)
        lo, hi = TP.PASS[row]
        s = (f >= lo) & (f <= hi)
        if row == "C":
            s &= ~((f > GNSS_STOP[0]) & (f < GNSS_STOP[1]))
        rr = {}
        for ch in ("A", "B"):
            P = TP.Path(bd, ch, res, rows_file, through)
            r = P.rows[k]
            ref = [e["refs"][0] for e in r.els if e["kind"] == "part" and e["values"][0].startswith("LFCG-")]
            rc = dict(lfcg=ref, stand_in=bool(ref) and not ref[0].endswith("101"))
            for name, opt, lg in ROW_CASES:
                AL.LFCV_EM, AL.LFCG_EM = opt, lg
                on = P.response(k)
                m, _ = TP.row_metrics(f, on, P.response(k, base=True), row)
                hd = TP.db(on["h"])
                rc[name] = dict(level_db=round(float(hd[s].mean()), 3), ripple_db=round(float(np.ptp(hd[s])), 3),
                                stop_rej_db={b: v["rej_db"] for b, v in m["stop"].items()},
                                worst_rej_db=min(v["rej_db"] for v in m["stop"].values()))
                curves[(row, ch, name)] = hd
            AL.LFCV_EM, AL.LFCG_EM = None, False
            rc["lfcg_short_mm"] = round(getattr(r, "lfcg_short_mm", 0.0), 3)
            for name, _, _ in ROW_CASES[1:]:
                dl = curves[(row, ch, name)] - curves[(row, ch, "walk")]
                rc[name]["vs_walk"] = dict(level_db=round(rc[name]["level_db"] - rc["walk"]["level_db"], 3),
                                           ripple_db=round(rc[name]["ripple_db"] - rc["walk"]["ripple_db"], 3),
                                           shape_max_db=round(float(np.abs((dl - dl[s].mean())[s]).max()), 3))
            rr[ch] = rc
            print(row, ch, json.dumps(rc), flush=True)
        out["rows"][row] = rr
    json.dump(out, open(os.path.join(ROOT, "build", "lfcg_em_rows.json"), "w"), indent=1)
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    col = ["#2a78d6", "#eb6834", "#1baf7a"]
    fig, axs = plt.subplots(2, len(rows), figsize=(5 * len(rows), 7), squeeze=False)
    for j, row in enumerate(rows):
        lo, hi = TP.PASS[row]
        sp = (f >= lo * 0.8) & (f <= hi * 1.1)
        sb = (f >= lo) & (f <= hi)
        for i, ch in enumerate("AB"):
            ax = axs[i, j]
            for n, (name, _, _) in enumerate(ROW_CASES):
                ax.plot(f[sp] / 1e9, curves[(row, ch, name)][sp], color=col[n], lw=1.2, label=name)
            top = max(curves[(row, ch, nm)][sb].max() for nm, _, _ in ROW_CASES)
            ax.set_ylim(top - 12, top + 1)
            if row == "A":
                ax.set_xscale("log")
            ax.axvspan(lo / 1e9, hi / 1e9, color="0.93", zorder=0)
            ax.grid(alpha=0.25)
            ax.set_title("row %s, channel %s: the LFCG by fp_lfcg%s" % (row, ch, "" if row == "A" else " (stand-in)"),
                         fontsize=9)
            if i == 1:
                ax.set_xlabel("GHz")
    axs[0, 0].set_ylabel("jack voltage, dB re V_REF")
    axs[0, 0].legend(fontsize=8)
    fig.tight_layout()
    p = os.path.join(ROOT, "docs", "images", "sim", "lfcg_em_rows.png")
    fig.savefig(p, dpi=100)
    print("wrote", p)


def main():
    if "--rows" in sys.argv:
        return main_rows(list(sys.argv[sys.argv.index("--rows") + 1]))
    AL.use_em_pads()
    TP.COPY = os.path.join(ROOT, "build", "lfcv_em_board.kicad_pcb")
    shutil.copy2(RC, TP.COPY)
    AL.use_built_line()
    AL.F = TP.F12
    bd, res, rows_file, through = TP.setup_cached(TP.COPY)
    f = TP.F12
    k = TP.BK.ORDER.index("D")
    lo, hi = TP.PASS["D"]
    s = (f >= lo) & (f <= hi)
    out = dict(note=__doc__.split("\n\n")[0], c_pad_pf=C_PAD * 1e12, channels={})
    curves = {}
    for ch in ("A", "B"):
        P = TP.Path(bd, ch, res, rows_file, through)
        r = P.rows[k]
        sp = r.lfcv_span()
        rc = {"span": [r.els[sp[0]]["ref"], r.els[sp[1]]["refs"][0], r.els[sp[2]]["refs"][0]]}
        for name, opt, lg in CASES:
            AL.LFCV_EM, AL.LFCG_EM = opt, lg
            on = P.response(k)
            base = P.response(k, base=True)
            m, _ = TP.row_metrics(f, on, base, "D")
            hd = TP.db(on["h"])
            rc[name] = dict(level_db=round(float(hd[s].mean()), 3), ripple_db=round(float(np.ptp(hd[s])), 3),
                            mean_loss_db=m["mean_loss_db"], rl_in_pass=m["rl_in_pass"], rl_out_pass=m["rl_out_pass"],
                            stop_rej_db={b: v["rej_db"] for b, v in m["stop"].items()})
            curves[(ch, name)] = hd
        AL.LFCV_EM, AL.LFCG_EM = None, False
        rc["lfcg_short_mm"] = round(getattr(r, "lfcg_short_mm", 0.0), 3)
        ref = curves[(ch, "walk")]
        for name, _, _ in CASES[1:]:
            dlt = curves[(ch, name)] - ref
            rc[name]["vs_walk"] = dict(level_db=round(rc[name]["level_db"] - rc["walk"]["level_db"], 3),
                                       ripple_db=round(rc[name]["ripple_db"] - rc["walk"]["ripple_db"], 3),
                                       shape_max_db=round(float(np.abs((dlt - dlt[s].mean())[s]).max()), 3))
        for a_, b_ in (("deembed 0.30 pF", "pins"), ("deembed 0.30 pF, FL?403 too", "pins, FL?403 too")):
            dp = curves[(ch, a_)] - curves[(ch, b_)]
            rc["bound: %s - %s" % (a_, b_)] = dict(level_db=round(float(dp[s].mean()), 3),
                                                  shape_max_db=round(float(np.abs((dp - dp[s].mean())[s]).max()), 3),
                                                  ripple_db=round(rc[a_]["ripple_db"] - rc[b_]["ripple_db"], 3))
        out["channels"][ch] = rc
        print(ch, json.dumps(rc), flush=True)
    json.dump(out, open(os.path.join(ROOT, "build", "lfcv_em.json"), "w"), indent=1)
    plot(f, curves)


def plot(f, curves):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    col = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#7a5fd6"]
    fig, axs = plt.subplots(1, 2, figsize=(13, 4.5))
    lo, hi = TP.PASS["D"]
    s = (f >= 0.1e9) & (f <= 2.0e9)
    for ax, ch in zip(axs, "AB"):
        for n, (name, _, _) in enumerate(CASES):
            ax.plot(f[s] / 1e9, curves[(ch, name)][s], color=col[n], lw=1.3, label=name)
        ax.axvspan(lo / 1e9, hi / 1e9, color="0.92", zorder=0)
        top = max(curves[(ch, nm)][(f >= lo) & (f <= hi)].max() for nm, _, _ in CASES)
        ax.set_ylim(top - 12, top + 1)
        ax.grid(alpha=0.25)
        ax.set_title("row D, channel %s: FL?401 by openEMS, the vendor file's planes bounded" % ch, fontsize=9)
        ax.set_xlabel("GHz")
    axs[0].set_ylabel("jack voltage, dB re V_REF")
    axs[0].legend(fontsize=8)
    fig.tight_layout()
    p = os.path.join(ROOT, "docs", "images", "sim", "lfcv_em.png")
    fig.savefig(p, dpi=100)
    print("wrote", p)


if __name__ == "__main__":
    main()
