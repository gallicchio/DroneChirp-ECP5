#!/usr/bin/env python3
"""as_laid_fit.py - rows A and B's LC values refitted through the rows AS LAID (sim/as_laid_rows.py's model of the
routed copper), the layout held fixed: values only.

Round seven (2026-11-25, the coordinator's decision after the as-laid table): the planned fit (chains.fit_lc) treats
each LC section as lumped; on the board each section has its node lines, its arms' copper, every part's own pads and a
via for every grounded part, and rows A and B came out of the as-laid evaluation with their pass-band edges pulled
down (row B: -10.6 dB at 1100 MHz against -4.3 planned).  This fits the same targets chains.py fits them to
(chains.FIT["A"], FIT["B"]: the same residuals as chains._residuals_one, pass, stop and return loss), but on the row's
as-laid circuit, SW1's throw pin to SW2's, between 50 ohm, over an ENSEMBLE of drawn boards as chains.SECTION_FIT's
ensemble does for lpg4: each board its parts' tolerances, its lands, pads and vias (LC.draw), its integrated parts'
spread (as_laid_rows.draws) and the board's etch, dielectric, copper and mask (filters_bank.vary_board), both channels'
geometry.  Then each value is snapped to JLCPCB stock (filters_bank.snap_one, any tolerance) with chains.fit_lc's
coordinate search over the stocked neighbours.

chains.py's fitting code is not touched; its residual rules are reproduced here on the as-laid circuit.

    ~/.local/micromamba/envs/em/bin/python sim/as_laid_fit.py [--ens 12] [--board PATH]

Writes build/as_laid_fit.json ({chain id: {section: {values, parts}}}): tools/make_rows_revb.py prefers it when present.
"""
import argparse
import json
import math
import os
import shutil
import sys

import numpy as np
from scipy.optimize import least_squares

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import as_laid_rows as AL       # noqa: E402
CH, FB, rp, X, BK = AL.CH, AL.FB, AL.rp, AL.X, AL.BK

OUT = os.path.join(ROOT, "build", "as_laid_fit.json")
ROWS = ("A", "B")


def residuals(row, g, s11, s22, fixed_db):
    """chains._residuals_one's rules for the row's band, on |S21| g (dB) and the ports' S11 / S22."""
    f = AL.F
    spec = CH.FIT[row.band]
    r = []
    for lo, hi, ex in spec.get("pass_excess", []):
        m = CH.sel(f, lo, hi)
        r.append(np.maximum(0, (fixed_db[m] - g[m]) - ex) * 3.0)
    for lo, hi, t in spec.get("pass_abs", []):
        m = CH.sel(f, lo, hi)
        r.append(np.maximum(0, t - g[m]) * 3.0)
    for lo, hi, t in spec.get("stop", []):
        m = CH.sel(f, lo, hi)
        r.append(np.maximum(0, g[m] + t) * 1.0)
    for lo, hi, t in spec.get("rl", []):
        m = CH.sel(f, lo, hi)
        r.append(np.maximum(0, CH.db(s11[m]) + t) * 0.3)
        r.append(np.maximum(0, CH.db(s22[m]) + t) * 0.3)
    return np.concatenate(r)


class Fit:
    def __init__(self, rows, ens, seed=100):
        self.rows = rows                                  # the row in each channel (shared values)
        self.names = [(k, n) for k, lc in rows[0].lcs.items() for n in lc.vals]
        self.boards = [({}, 1.0)]                         # nominal, then drawn boards
        rng = np.random.default_rng(seed)
        for _ in range(ens):
            self.boards.append((AL.draws(rng, rows[0]), FB.vary_board(rng)))
        # the integrated parts' own loss, for the pass_excess rules (chains.fit_lc: the chain without the LC sections)
        lcs, ch = rows[0].lcs, rows[0].chain
        pos = [i for i, p in enumerate(ch["parts"]) if p[0] != "lc"]
        self.fixed = CH.db(rp.s_params(CH.chain_abcd(AL.F, rows[0].band, ch, lcs, only=pos))[1])

    def set(self, x):
        for row in self.rows:
            for (k, n), v in zip(self.names, np.exp(x)):
                row.lcs[k].vals[n] = v

    def resid(self, x):
        self.set(x)
        out = []
        for row in self.rows:
            for d, board in self.boards:
                m = row.abcd(d, board)
                s11, s21, _, s22 = rp.s_params(m)
                out.append(residuals(row, CH.db(s21), s11, s22, self.fixed))
        return np.concatenate(out) / math.sqrt(len(self.rows) * len(self.boards))

    def cost(self):
        x = np.log([self.rows[0].lcs[k].vals[n] for k, n in self.names])
        return float(np.sum(self.resid(x) ** 2) / 2)


def fit(rows, ens):
    F = Fit(rows, ens)
    lcs = rows[0].lcs
    lo = np.log([lcs[k].bounds[n][0] for k, n in F.names])
    hi = np.log([lcs[k].bounds[n][1] for k, n in F.names])
    x0 = np.clip(np.log([lcs[k].vals[n] for k, n in F.names]), lo + 1e-6, hi - 1e-6)
    c0 = F.cost()
    best = None
    rng = np.random.default_rng(7)
    for k in range(3):
        start = x0 if k == 0 else np.clip(x0 + rng.normal(0, 0.12, len(x0)), lo + 1e-6, hi - 1e-6)
        sol = least_squares(F.resid, start, bounds=(lo, hi), max_nfev=300, x_scale=0.3)
        print("  start %d: cost %.4g" % (k, sol.cost), flush=True)
        if best is None or sol.cost < best.cost:
            best = sol
    F.set(best.x)
    c_cont = float(best.cost)
    # snap to stock, then chains.fit_lc's coordinate search over the stocked neighbours
    parts = {}
    for k, n in F.names:
        p = FB.snap_one(n, lcs[k].fam[n], lcs[k].vals[n], band="any")
        parts[(k, n)] = p
        for row in rows:
            row.lcs[k].vals[n] = p["value"]
    c = F.cost()
    for _ in range(2):
        for k, n in F.names:
            vals = FB.stocked_values(n, lcs[k].fam[n], band="any")
            i = int(np.argmin([abs(math.log(v / lcs[k].vals[n])) for v in vals]))
            for j in range(max(0, i - 2), min(len(vals), i + 3)):
                old = lcs[k].vals[n]
                for row in rows:
                    row.lcs[k].vals[n] = vals[j]
                cj = F.cost()
                if cj < c - 1e-9:
                    c = cj
                    parts[(k, n)] = FB.snap_one(n, lcs[k].fam[n], vals[j], band="any")
                else:
                    for row in rows:
                        row.lcs[k].vals[n] = old
    for row in rows:
        for (k, n), p in parts.items():
            row.lcs[k].vals[n] = p["value"]
            row.lcs[k].parts = row.lcs[k].parts or {}
            row.lcs[k].parts[n] = p
    return dict(cost_before=c0, cost_continuous=c_cont, cost_snapped=c, ensemble=ens)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ens", type=int, default=12)
    ap.add_argument("--board", default=os.path.join(ROOT, "hardware", "DroneChirp-TXR.kicad_pcb"))
    ap.add_argument("--line", choices=("built", "design"), default="built",
                    help="built: S1's field-solved line (as_laid_rows.use_built_line); design: filters_bank's closed form")
    ap.add_argument("--pads", choices=("em", "design"), default="em",
                    help="em: S1b's openEMS pad capacitance (as_laid_rows.use_em_pads); design: C_NODE / 2 an 0402 pad")
    ap.add_argument("--rows", default="".join(ROWS))
    ap.add_argument("--out", default=OUT, help="the JSON written (tools/make_rows_revb.py reads %(default)s)")
    a = ap.parse_args()
    if a.line == "built":
        AL.use_built_line()
    if a.pads == "em":
        AL.use_em_pads()
    shutil.copy2(a.board, AL.COPY)
    bd = X.Board(AL.COPY)
    res = json.load(open(os.path.join(HERE, "integrated_filters", "results.json")))
    rows_file = json.load(open(AL.ROWS_FILE))
    through = {}
    for ref, fp in bd.B["fps"].items():
        if fp["value"] in BK.INLINE_PARTS:
            i, o = BK.INLINE_PARTS[fp["value"]]
            through[ref] = {i: o, o: i}
    full_f = AL.F
    AL.F = full_f[(full_f <= 8e9)][::2]                  # chains.fit_lc's fit grid
    out = {}
    for row in a.rows:
        rs = [AL.Row(bd, row, ch, res, rows_file, through) for ch in ("A", "B")]
        before = {k: dict(lc.vals) for k, lc in rs[0].lcs.items()}
        print("row %s (%s): fitting %d values over %d boards x 2 channels" % (row, rs[0].cid, sum(len(v) for v in before.values()),
                                                                             a.ens + 1), flush=True)
        info = fit(rs, a.ens)
        out[rs[0].cid] = dict(band=rs[0].band, fit=info, sections={
            k: dict(values=dict(lc.vals), before=before[k],
                    parts={n: {x: lc.parts[n][x] for x in ("mpn", "lcsc", "tol", "tol_rel", "stock", "package", "family")}
                           for n in lc.vals})
            for k, lc in rs[0].lcs.items()})
        for k, lc in rs[0].lcs.items():
            print("  %s: %s" % (k, ", ".join("%s %s->%s" % (n, _fmt(n, before[k][n]), _fmt(n, v)) for n, v in lc.vals.items())))
        print("  cost %.4g -> %.4g (continuous %.4g)" % (info["cost_before"], info["cost_snapped"], info["cost_continuous"]),
              flush=True)
    AL.F = full_f
    out["note"] = __doc__.split("\n\n")[0]
    out["board"] = os.path.relpath(a.board, ROOT)
    out["line"] = dict(AL.LINE)
    out["pads"] = dict(AL.PADS)
    json.dump(out, open(a.out, "w"), indent=1, default=float)
    print("wrote", os.path.relpath(a.out, ROOT))


def _fmt(n, v):
    return "%.3gnH" % (v * 1e9) if n[0] == "L" else "%.3gpF" % (v * 1e12)


if __name__ == "__main__":
    main()
