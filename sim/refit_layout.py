#!/usr/bin/env python3
"""refit_layout.py - the four ladders' part values refitted through the rows as laid (sim/path_model.py's circuit).

filters_bank.py fits each ladder as lumped parts on 0.15 pF nodes, with 0.15 nH under each shunt part. On the board,
each band has more than that:
- each pad's own capacitance (0.11 pF an 0402 pad, 0.22 pF an 0603);
- the 0402 inductors' lands (0.31 nH, fitted to openEMS);
- each shunt part's own ground via;
- the line between the series parts and at the rows' ends;
- the arms' copper.

This script keeps filters_bank.py's ladders, masks and objective (residuals(): pass masks on the ladder's own loss,
stop bands, return losses, the "stopc" bands at two tolerance corners) and its stock rules (candidates, snap_one, the
tight tolerances of the bands filter_bank.json lists). It replaces the ladder's circuit with the row's nodal network
from build/rf_extract.json:
- the pads, lands, vias and lines as extracted;
- SW1 and SW2 as filters_bank models them;
- "in" and the stub section as laid.

Only the values move: every part keeps its board package (filters_bank's family per element).

    ~/.local/micromamba/envs/em/bin/python sim/refit_layout.py --standin      the current extraction with the planned
                                                                               layout's stand-in (path_model.STANDIN:
                                                                               arms 0.4 mm from the line, one via each)
    ... sim/refit_layout.py --board PATH        extract PATH first (extract_rf.py), refit as laid, and write
                                                build/filter_bank_layout.json in filter_bank.json's format
    ... --bands lband broad   --lands 0.1 0.2 0.31   --quick

Writes build/filter_bank_layout_standin.json (--standin) or build/filter_bank_layout.json (a board), and prints the
masks: the design through the layout, against the refit through the layout.
"""
import argparse
import json
import math
import os
import subprocess
import sys
import time

import numpy as np
from scipy import optimize

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import path_model as M  # noqa: E402
import filters_bank as FB  # noqa: E402
import rfparts as rp  # noqa: E402
import filters_lb as lb  # noqa: E402

BUILD = os.path.join(ROOT, "build")
OUT = os.path.join(BUILD, "filter_bank_layout.json")
OUT_STANDIN = os.path.join(BUILD, "filter_bank_layout_standin.json")
FBJ = json.load(open(FB.OUT_JSON))
TIGHT_BANDS = set(FBJ.get("tight_bands", []))
BANDS = ["hband", "lowband", "lband", "broad"]


def f_opt(band):
    """filters_bank's fit grid for the band, every other point (1-2 MHz steps across the GNSS band and the edges)."""
    return FB.BANDS[band]["f_opt"][::2]


class RowFit:
    """One band's span (balun pin 1 to LS5) as a function of its ladder's values, on the row as laid."""

    def __init__(self, X, ch, band, opt, f, lands=None, alpha=1.0, notch=None):
        """alpha scales the layout's parasitics (the pads, the lands, the ground vias, the line inside the ladder and
        the arms' copper) for a homotopy from the lumped design (alpha 0) to the layout (alpha 1)."""
        self.band, self.B, self.f, self.alpha = band, FB.BANDS[band], f, alpha
        self.lands_nom = lands if lands is not None else M.CAL["l_term"] * 1e9
        if lands is not None:
            M.CAL["l_term"] = lands * 1e-9 * alpha
        self.chn = M.Channel(X, ch, opt)
        self.row = self.chn.rows[band]
        for k, ns, d in self.row.el:
            if k == "line" and d["kind"] in ("spine_ladder", "planned_arm", "branch"):
                d["len"] = d["len"] * alpha
        self.P = self.chn.P
        self.names = FB.names_of(self.B["steps"])
        self.ref_of = {n: ref for ref, (b, n, e) in self.P.map.items() if b == band and n in self.names}
        self.base_value = {n: self.P.map[ref][2]["value"] for n, ref in self.ref_of.items()}
        self.notch = notch(f) if notch else None
        refs = set(self.ref_of.values())
        stat, dyn = [], []
        for el in self.row.el:
            k, ns, d = el
            (dyn if k in ("Z", "Zg") and d.get("ref") in refs else stat).append(el)
        missing = refs - {d.get("ref") for k, ns, d in dyn}
        if missing:
            print("refit_layout: %s %s: parts not on the board's copper: %s" % (ch, band, sorted(missing)))
        self.LM = M.LineModel("built")
        b0 = dict(M.NOMINAL, k_pad=M.CAL["k_pad"] * alpha, via=max(alpha, 1e-3), fillet=alpha)
        self.boards = {0: b0}
        for direction, cn, lv in FB.CORNERS_FIT:
            self.boards[direction] = dict(b0, pad_board=cn, via=max(lv * alpha, 1e-3))
        keep = self.row.el
        self.row.el = stat
        self.Ys = {c: self.row.assemble(f, b, {}, self.LM) for c, b in self.boards.items()}
        self.row.el = keep
        self.dyn = [(k, [self.row.index[self.row.uf.find(n)] for n in ns], d) for k, ns, d in dyn]
        p1, p2 = (int(x.split(".")[1]) for x in self.row.sw)
        self.inp = self.chn.inp.two_port(f, b0, {}, self.LM)
        self.sw1 = FB.sw_on_abcd(f, M.FB_PORT[p1], FB.SW, 1, FB.T_ZONE)
        self.sw2 = FB.sw_on_abcd(f, M.FB_PORT[p2], FB.SW, 2, FB.T_ZONE)
        h = M.CH[ch]
        self.stub = {}
        for c, b in self.boards.items():
            pv = {} if c == 0 else {"L%s%02d" % (h, 92 + k): {"scale": 1 + c * e["tol_rel"]} for k, e in enumerate(FB.STUB_PARTS)}
            self.stub[c] = self.chn.stubsec.two_port(f, b, pv, self.LM)
        # the fixed loss no ladder can undo: the span with the row all line (its extracted spine length), no stubs
        Lrow = sum(d["len"] for k, ns, d in self.row.el if k == "line" and d["kind"] in ("spine", "spine_ladder"))
        z, g = self.LM.zg(f, 0.29, 0.25, b0)
        line = lambda mm: np.array([[np.cosh(g * mm * 1e-3), z * np.sinh(g * mm * 1e-3)], [np.sinh(g * mm * 1e-3) / z, np.cosh(g * mm * 1e-3)]])
        mids = [line(Lrow)] + ([self.notch] if self.notch is not None else [])
        self.base_db = rp.db(rp.s_params(rp.cascade(self.inp, self.sw1, *mids, self.sw2, line(0.7)))[1])
        self.row_len = Lrow

    def span(self, vals, c=0, scales=None):
        """S11, S21, S22 of the span for values (name -> value), at corner c (0, +1, -1) with part scales."""
        b = self.boards[c]
        pv = {self.ref_of[n]: {"scale": vals[n] * (scales[n] if scales else 1.0) / self.base_value[n]} for n in self.ref_of}
        Y = self.Ys[c].copy()
        f = self.f
        for k, idx, d in self.dyn:
            if k == "Z":
                y = 1.0 / self.P.z(d["ref"], f, pv)
                i, j = idx
                Y[:, i, i] += y
                Y[:, j, j] += y
                Y[:, i, j] -= y
                Y[:, j, i] -= y
            else:
                i = idx[0]
                Y[:, i, i] += 1.0 / self.row.zg(d, f, b, pv, 0.0)
        R = lb.y_to_abcd(lb._reduce(Y, self.row.port_idx))
        mids = [R] + ([self.notch] if self.notch is not None else [])
        s11, s21, _, s22 = rp.s_params(rp.cascade(self.inp, self.sw1, *mids, self.sw2, self.stub[c]))
        return s11, s21, s22

    def residuals(self, logv, exact=False):
        """filters_bank.residuals on this span."""
        vals = dict(zip(self.names, np.exp(logv)))
        s11, s21, s22 = self.span(vals)
        g = rp.db(s21)
        own = g - self.base_db
        rl, rlo = -rp.db(s11), -rp.db(s22)
        f = self.f
        r = []
        for lo, hi, kind, t, wt in self.B["fit"]:
            sel = (f >= lo) & (f <= hi)
            if kind == "pass":
                r.append(np.minimum(own[sel] - t, 0) * wt)
            elif kind == "rl":
                r.append(np.minimum(rl[sel] - t, 0) * wt)
            elif kind == "rlo":
                r.append(np.minimum(rlo[sel] - t, 0) * wt)
            else:
                r.append(np.maximum(g[sel] - t, 0) * wt)
        if any(m[2] == "stopc" for m in self.B["fit"]):
            for direction, cn, lv in FB.CORNERS_FIT:
                sc = FB.corner_scales(self.B, vals, direction, exact)
                if LANDS_RANGE:              # the lands' uncertainty with the corner that moves the zeros the same way
                    M.CAL["l_term"] = LANDS_RANGE[1 if direction > 0 else 0] * 1e-9 * self.alpha
                gc = rp.db(self.span(vals, direction, sc)[1])
                if LANDS_RANGE:
                    M.CAL["l_term"] = self.lands_nom * 1e-9 * self.alpha
                for lo, hi, kind, t, wt in self.B["fit"]:
                    if kind == "stopc":
                        sel = (f >= lo) & (f <= hi)
                        r.append(np.maximum(gc[sel] - (t + 4.0), 0) * wt * 0.8)
        return np.concatenate(r)

    def cost(self, vals, exact=True):
        return float(np.sum(self.residuals(np.log([vals[n] for n in self.names]), exact) ** 2))


# =====================================================================================================================
# The fit: continuous least squares, the snap to stock, the coordinate search (filters_bank's method)
# =====================================================================================================================
_FIT = {}


def _setup(X, ch, opt, lands):
    _FIT.update(X=X, ch=ch, opt=opt, lands=lands, cache={})


def _rowfit(band, alpha=1.0):
    key = (band, _FIT["lands"], alpha)
    if key not in _FIT["cache"]:
        _FIT["cache"][key] = RowFit(_FIT["X"], _FIT["ch"], band, _FIT["opt"], f_opt(band), _FIT["lands"], alpha,
                                    notch_fn(band))
    M.CAL["l_term"] = _FIT["lands"] * 1e-9 * alpha
    return _FIT["cache"][key]


def _continuous(args):
    band, start, seed, spread, nfev = args[:5]
    alpha = args[5] if len(args) > 5 else 1.0
    FB.TIGHT[0] = band in TIGHT_BANDS
    R = _rowfit(band, alpha)
    B = R.B
    names = R.names
    lo = np.log([B["bounds"][n][0] for n in names])
    hi = np.log([B["bounds"][n][1] for n in names])
    rng = np.random.default_rng(seed)
    x0 = np.clip(np.log([start[n] for n in names]) + (rng.normal(0, spread, len(names)) if spread else 0), lo + 1e-3, hi - 1e-3)
    r = optimize.least_squares(R.residuals, x0, bounds=(lo, hi), max_nfev=nfev, diff_step=1e-3)
    return band, float(np.sum(r.fun ** 2)), dict(zip(names, np.exp(r.x)))


def _discrete(args):
    """Snap to stock, then a coordinate search over each element's neighbouring stocked values (exact tolerances at
    the corners)."""
    band, vals, rounds, reach = args
    FB.TIGHT[0] = band in TIGHT_BANDS
    R = _rowfit(band)
    B = R.B
    fit = FB.snap(B, vals)
    cur = {e["name"]: e["value"] for e in fit}
    best = R.cost(cur)
    for _ in range(rounds):
        improved = False
        for n in R.names:
            lo_, hi_ = B["bounds"][n]
            vs = [x for x in FB.stocked_values(n, B["fam"][n], band) if lo_ / 1.05 <= x <= hi_ * 1.05]
            j = int(np.argmin([abs(math.log(x / cur[n])) for x in vs]))
            for k in range(max(0, j - reach), min(len(vs), j + reach + 1)):
                if vs[k] == cur[n]:
                    continue
                t = dict(cur)
                t[n] = vs[k]
                c = R.cost(t)
                if c < best - 1e-9:
                    best, cur, improved = c, t, True
        if not improved:
            break
    return band, best, FB.snap(B, cur)


HOMOTOPY = [0.25, 0.5, 0.75, 1.0, 1.0, 1.0]
NOTCH = {}               # --notch S5a / S5b: dict(bands, parts): a notch part in series at the row's end, no PCT tanks
NOTCH_SETS = {"S5a": dict(bands=["lband"], parts=["B8666", "N016MD9S"]), "S5b": dict(bands=["broad"], parts=["N016MD9S"])}


def notch_fn(band):
    if not NOTCH or band not in NOTCH["bands"]:
        return None
    import notch_model as NM
    return lambda f: NM.abcd(NOTCH["parts"], f)


def attach_notch(chn):
    if NOTCH:
        import notch_model as NM
        chn.notch = dict(bands=NOTCH["bands"], abcd=lambda f, pv, T: NM.abcd(NOTCH["parts"], f, pv, T))


def setup_notch(name):
    """The PCT GNSS tanks off the rows of NOTCH's bands (their steps, their parts and pads), the notch on."""
    NOTCH.update(NOTCH_SETS[name])
    drop = set()
    for b in NOTCH["bands"]:
        B = FB.BANDS[b]
        pct = [st for st in B["steps"] if st[0] == "PCT"]
        B["steps_orig"] = list(B["steps"])
        B["steps"] = [st for st in B["steps"] if st[0] != "PCT"]
        names = [n for st in pct for n in st[1:]]
        for ch in ("A", "B"):
            for ref, (bb, n, e) in M.ref_map(ch).items():
                if bb == b and n in names:
                    drop.add(ref)
    M.DROP_REFS.update(drop)
    return drop
LANDS_RANGE = []         # --lands-range lo hi: the stop bands fitted at the lands' two ends too (a robust fit)     # the last two: restarts about the layout's own best (a polish)


def refit(X, ch, opt, bands, lands, pool, restarts, nfev, start=None):
    """Each band: a homotopy from the lumped design to the layout (the parasitics scaled by HOMOTOPY's steps), at each
    step least squares from the last step's best and `restarts` perturbed starts; then snapped and refined.
    Returns {band: dict(continuous, cost_continuous, fitted, cost, path)}."""
    best = {b: (None, start[b] if start else _design_start(b)) for b in bands}
    path = {b: [] for b in bands}
    for alpha in HOMOTOPY:
        jobs = []
        for b in bands:
            for k in range(restarts + 1):
                jobs.append((b, best[b][1], 200 + k + int(alpha * 100), 0.06 if k else 0.0, nfev, alpha))
        res = pool.map(_continuous, jobs, chunksize=1)
        step = {}
        for b, c, v in res:
            if b not in step or c < step[b][0]:
                step[b] = (c, v)
        for b in bands:
            best[b] = step[b]
            path[b].append((alpha, float(step[b][0])))
        print("  homotopy alpha %.2f: %s" % (alpha, ", ".join("%s %.1f" % (b, best[b][0]) for b in bands)), flush=True)
    disc = pool.map(_discrete, [(b, best[b][1], 3, 2) for b in bands], chunksize=1)
    return {b: dict(continuous=best[b][1], cost_continuous=best[b][0], fitted=fit, cost=c, path=path[b]) for b, c, fit in disc}


def _design_start(b):
    """The design's continuous values (filter_bank.json fit_info) where they exist, else its stocked values; with
    TANK_L, each GNSS tank's L moved into the range and its C moved to keep the arm's zero (L (C + Cc) constant)."""
    cont = FBJ["bands"][b].get("fit_info", {}).get("continuous")
    names = FB.names_of(FB.BANDS[b]["steps"])
    st = dict(cont) if cont and sorted(cont) == sorted(names) else {e["name"]: e["value"] for e in FBJ["bands"][b]["fitted"]}
    if TANK_L and b in ("lband", "broad"):
        lo, hi = TANK_L[0] * 1e-9, TANK_L[1] * 1e-9
        for step in FB.BANDS[b]["steps"]:
            if step[0] == "PCT":
                cc, l, c = step[1:]
                lnew = math.sqrt(lo * hi)
                st[c] = max(0.35e-12, st[l] / lnew * (st[c] + st[cc]) - st[cc])
                st[l] = lnew
    return st


TANK_L = []              # --tank-l lo hi (nH): the GNSS tanks' inductors held to this range


def apply_tank_bounds():
    if not TANK_L:
        return
    for b in ("lband", "broad"):
        B = FB.BANDS[b]
        for step in B["steps"]:
            if step[0] == "PCT":
                B["bounds"][step[2]] = (TANK_L[0] * 1e-9, TANK_L[1] * 1e-9)
                B["bounds"][step[3]] = (0.3e-12, 47e-12)


def move_edges(B, d):
    """The L band's / broadband's pass edges next to the GNSS stop band moved in by d (Hz): 1450 -> 1450 - d,
    1750 -> 1750 + d, and the transition masks with them."""
    out = []
    for lo, hi, kind, t, wt in B["fit"]:
        if kind in ("pass", "rl", "rlo"):
            if 1.3e9 <= lo < 1.5e9:
                lo -= d
            if 1.3e9 < hi < 1.55e9:
                hi -= d
            if 1.6e9 <= lo < 1.9e9:
                lo += d
            if 1.6e9 <= hi <= 1.76e9 and lo >= 1.6e9:
                hi += d
        out.append((lo, hi, kind, t, wt))
    B["fit"] = out
    rep = []
    for (lo, hi), kind, t in B["report"]:
        if kind == "pass" and 1.3e9 < hi < 1.55e9:
            hi -= d
        if kind == "pass" and 1.6e9 <= lo < 1.9e9:
            lo += d
        rep.append(((lo, hi), kind, t))
    B["report"] = rep
    B["rl"] = [(lo, hi - d if 1.3e9 < hi < 1.55e9 else hi, t) if lo < 1.6e9 else (lo + d, hi, t) for lo, hi, t in B["rl"]]


# =====================================================================================================================
# Checking: the masks on filters_bank's full grid, nominal and over Monte Carlo boards
# =====================================================================================================================
def span_full(X, ch, opt, band, fitted, lands, b=None, pv=None):
    """S11, S21, S22 on filters_bank.F with these fitted parts (path_model's whole span)."""
    M.CAL["l_term"] = lands * 1e-9
    keep = dict(M.FIT)
    try:
        M.FIT[band] = fitted
        chn = M.Channel(X, ch, opt)
        attach_notch(chn)
        pc = chn.pieces(M.F, b or dict(M.NOMINAL), pv or {}, M.LineModel("built"), band)
        s11, s21, _, s22 = rp.s_params(M.span_abcd(pc))
    finally:
        M.FIT.update(keep)
    return s11, s21, s22


def _mc_job(args):
    X, ch, opt, band, fitted, lands, seed, n = args
    M.CAL["l_term"] = lands * 1e-9
    keep = dict(M.FIT)
    M.FIT[band] = fitted
    chn = M.Channel(X, ch, opt)
    attach_notch(chn)
    M.FIT.update(keep)
    rng = np.random.default_rng(seed)
    LM = M.LineModel("built")
    out = []
    for _ in range(n):
        b = M.draw_board(rng)
        pv = M.draw_parts(rng, chn)
        if NOTCH:
            import notch_model as NM
            pv["_notch"] = NM.draw(rng, NOTCH["parts"])
        pc = chn.pieces(M.F, b, pv, LM, band)
        s11, s21, _, s22 = rp.s_params(M.span_abcd(pc))
        out.append(masks(band, s11, s21, s22))
    return out


def monte_carlo(X, ch, opt, band, fitted, lands, pool, n=280):
    per = max(1, n // 28)
    res = pool.map(_mc_job, [(X, ch, opt, band, fitted, lands, 7000 + k, per) for k in range(n // per)], chunksize=1)
    rows = [r for chunk in res for r in chunk]
    worst = {}
    for r in rows:
        for k, v in r.items():
            if k.startswith("at "):
                continue
            low = FB.is_low_better(k) or k.startswith("skirt")
            worst[k] = min(worst.get(k, 1e9), v) if low else max(worst.get(k, -1e9), v)
    return worst, len(rows)


SKIRTS = {"lband": [(1400e6, 1450e6), (1700e6, 1750e6), (650e6, 1400e6), (1800e6, 1950e6)],
          "broad": [(1400e6, 1450e6), (1700e6, 1750e6), (10e6, 1400e6), (1800e6, 1875e6)]}


def masks(band, s11, s21, s22):
    """filters_bank's report masks, and for the GNSS bands the skirts next to the stop band and the pass bands with
    their edges 50 MHz in (the worst |S21| in each)."""
    r = FB.report_masks(FB.BANDS[band], s11, s21, s22)
    g = rp.db(s21)
    for lo, hi in SKIRTS.get(band, []):
        sel = (FB.F >= lo) & (FB.F <= hi)
        r["skirt %g-%g MHz" % (lo / 1e6, hi / 1e6)] = float(g[sel].min())
    return r


def table(band, cols):
    B = FB.BANDS[band]
    asked = {FB.mask_key(lo, hi, k): t for (lo, hi), k, t in B["report"]}
    keys = list(next(iter(cols.values())).keys())
    print("  %-34s " % "dB" + " ".join("%14s" % c for c in cols) + "   asked")
    for k in keys:
        if k.startswith("at "):
            continue
        print("  %-34s " % k + " ".join("%14.1f" % cols[c].get(k, float("nan")) for c in cols) +
              ("   %g" % asked[k] if asked.get(k) is not None else ""))


# =====================================================================================================================
# Main
# =====================================================================================================================
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--standin", action="store_true", help="the current extraction with path_model.STANDIN")
    ap.add_argument("--board", help="a board file: extract it (extract_rf.py) and refit as laid")
    ap.add_argument("--bands", nargs="+", default=BANDS)
    ap.add_argument("--channel", default="A")
    ap.add_argument("--lands", nargs="+", type=float, default=None,
                    help="0402 inductor land inductances (nH) to refit at; default the openEMS fit")
    ap.add_argument("--lands-range", nargs=2, type=float, default=None,
                    help="fit the stop bands (stopc) with the lands at these two ends, combined with the tolerance corners")
    ap.add_argument("--tank-l", nargs=2, type=float, default=None,
                    help="restrict the L band's and broadband's GNSS tank inductors to this range (nH); their capacitors free")
    ap.add_argument("--edges-in", type=float, default=0.0,
                    help="move the L band's and broadband's asked pass edges next to the GNSS stop band in by this (MHz)")
    ap.add_argument("--tag", default="", help="a suffix for the output file")
    ap.add_argument("--notch", choices=sorted(NOTCH_SETS), help="decision scenario S5: a notch part instead of the PCT tanks")
    ap.add_argument("--out", help="write the refit record here (the current extraction as laid, unless --standin); "
                                  "build/filter_bank_layout.json is then left alone")
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--jobs", type=int, default=28)
    ap.add_argument("--mc", type=int, default=280)
    a = ap.parse_args()
    t0 = time.time()
    if a.board:
        # a copy first: a router may rewrite the board while this runs
        import shutil
        copy = os.path.join(BUILD, "rf_extract_board.kicad_pcb")
        if os.path.abspath(a.board) != copy:
            shutil.copy2(a.board, copy)
        subprocess.check_call([sys.executable, os.path.join(HERE, "extract_rf.py"), "--board", copy])
    if a.lands_range:
        LANDS_RANGE[:] = a.lands_range
    if a.tank_l:
        TANK_L[:] = a.tank_l
    if a.notch:
        setup_notch(a.notch)
    if a.edges_in:
        for b in ("lband", "broad"):
            move_edges(FB.BANDS[b], a.edges_in * 1e6)
    X = json.load(open(M.EXTRACT))
    cal = M.calibrate(X)
    lands_fit = cal["l_term"] * 1e9
    lands_list = a.lands or [lands_fit]
    opt = dict(M.STANDIN) if a.standin else {}
    restarts, nfev = (2, 60) if a.quick else (5, 200)
    import multiprocessing as mp
    apply_tank_bounds()
    out = dict(note="sim/refit_layout.py: each ladder refitted through the row as laid (path_model.py); filters_bank's "
                    "masks, objective and stock rules", board=X["board"], layout="stand-in %s" % M.STANDIN if a.standin else "as laid",
               channel=a.channel, calibration=cal, lands_fit_nh=lands_fit, refits={})
    for lands in lands_list:
        M.CAL["l_term"] = lands * 1e-9
        pool = mp.get_context("fork").Pool(a.jobs, initializer=_setup, initargs=(X, a.channel, opt, lands))
        res = refit(X, a.channel, opt, a.bands, lands, pool, restarts, nfev)
        print("refit at lands %.2f nH (%.0f s)" % (lands, time.time() - t0))
        for b in a.bands:              # the notch scenario: the tanks' entries kept (marked removed) for the numbering
            if NOTCH and b in NOTCH["bands"]:
                got = {e["name"]: e for e in res[b]["fitted"]}
                res[b]["fitted"] = [got.get(e["name"], dict(e, removed=True)) for e in FBJ["bands"][b]["fitted"]]
        rec = {}
        for b in a.bands:
            fit = res[b]["fitted"]
            design = FBJ["bands"][b]["fitted"]
            cols = {}
            for name, fv in (("design, lumped", None), ("design, laid", design), ("refit, laid", fit)):
                if fv is None:
                    B = dict(FB.BANDS[b], steps=FB.BANDS[b].get("steps_orig", FB.BANDS[b]["steps"]))
                    vals = {e["name"]: e["value"] for e in design}
                    lad = FB.ladder_abcd(FB.F, B["steps"], vals, FB.models_for(B, design))
                    s11, s21, _, s22 = rp.s_params(FB.path_abcd(FB.F, b, lad, FBJ["geometry"]["d_mm"], FB.ladder_length(B["steps"], FB.sizes_of(B))))
                else:
                    s11, s21, s22 = span_full(X, a.channel, opt, b, fv, lands)
                cols[name] = masks(b, s11, s21, s22)
                cols[name]["mean pass-band loss"] = FB.mean_loss(FB.BANDS[b], s21)
            mc, n = monte_carlo(X, a.channel, opt, b, fit, lands, pool, a.mc)
            cols["refit, MC worst"] = mc
            cross, cross_mc = {}, {}
            for other in sorted(set([0.1, 0.2, round(lands_fit, 2)] + lands_list)):
                s11, s21, s22 = span_full(X, a.channel, opt, b, fit, other)
                cross["%.2f nH" % other] = masks(b, s11, s21, s22)
                if b in ("lband", "broad", "hband"):
                    cross_mc["%.2f nH" % other] = monte_carlo(X, a.channel, opt, b, fit, other, pool, max(56, a.mc // 2))[0]
            print("\n== %s, channel %s, lands %.2f nH: cost %.1f (continuous %.1f)" % (FB.BANDS[b]["title"], a.channel, lands,
                                                                                  res[b]["cost"], res[b]["cost_continuous"]))
            table(b, cols)
            moved = ["%s %s -> %s" % (e["name"], FB.fmt_v(d), FB.fmt_v(e)) for e, d in zip(fit, design)
                     if abs(e["value"] / d["value"] - 1) > 1e-6]
            print("  values moved: " + (", ".join(moved) or "none"))
            gn = [k for k in cols["refit, laid"] if k.startswith("stop 1559")]
            if gn:
                print("  GNSS 1559-1610 MHz with the refit at other land inductances (nominal; MC worst): " +
                      ", ".join("%s %.1f; %.1f dB" % (k, v[gn[0]], cross_mc.get(k, {}).get(gn[0], float("nan"))) for k, v in cross.items()))
            rec[b] = dict(fitted=FB.strip(fit), continuous={k: float(v) for k, v in res[b]["continuous"].items()},
                          cost=res[b]["cost"], cost_continuous=res[b]["cost_continuous"], homotopy=res[b]["path"],
                          masks={k: {kk: float(vv) for kk, vv in v.items()} for k, v in cols.items()}, mc_boards=n,
                          lands_cross={k: {kk: float(vv) for kk, vv in v.items()} for k, v in cross.items()},
                          lands_cross_mc={k: {kk: float(vv) for kk, vv in v.items()} for k, v in cross_mc.items()},
                          moved=moved, row_line_mm=_rowfit_len(X, a.channel, opt, b),
                          removed=[e["name"] for e in fit if e.get("removed")],
                          notch=NOTCH.get("parts") if NOTCH and b in NOTCH["bands"] else None)
        out["refits"]["%.2f" % lands] = rec
        pool.close()
    path = OUT_STANDIN if a.standin else OUT
    if a.lands and a.standin:
        path = path.replace(".json", "_lands_%s.json" % "_".join("%g" % x for x in a.lands))
    if a.lands_range:
        path = path.replace(".json", "_range_%g_%g.json" % tuple(a.lands_range)) if a.standin else path
        out["lands_range_nh"] = a.lands_range
    if a.tank_l:
        path = path.replace(".json", "_tank_%g_%g.json" % tuple(a.tank_l)) if a.standin else path
        out["tank_l_nh"] = a.tank_l
    if a.edges_in:
        path = path.replace(".json", "_edges_in_%g.json" % a.edges_in) if a.standin else path
        out["edges_in_mhz"] = a.edges_in
    if a.tag:
        path = path.replace(".json", "_%s.json" % a.tag)
    if a.out:
        path = a.out
        json.dump(out, open(path, "w"), indent=1, default=float)
    elif not a.standin:
        write_bank_json(out, lands_list[0], path)
    else:
        json.dump(out, open(path, "w"), indent=1, default=float)
    print("\nwrote %s (%.0f s)" % (path, time.time() - t0))


def _rowfit_len(X, ch, opt, band):
    c = M.Channel(X, ch, opt)
    return float(sum(d["len"] for k, ns, d in c.rows[band].el if k == "line" and d["kind"] in ("spine", "spine_ladder")))


def write_bank_json(out, lands, path):
    """filter_bank.json with each refitted band's "fitted" replaced (gen/levels.py reads "fitted" and "ladder"), and
    the refit's record under "layout_refit"."""
    d = json.loads(json.dumps(FBJ))
    rec = out["refits"]["%.2f" % lands]
    for b, r in rec.items():
        d["bands"][b]["fitted"] = r["fitted"]
        d["bands"][b]["masks_layout"] = r["masks"]
        d["bands"][b]["fit_info"] = dict(d["bands"][b].get("fit_info", {}), layout_cost=r["cost"],
                                         layout_continuous=r["continuous"])
    d["layout_refit"] = {k: v for k, v in out.items() if k != "refits"}
    d["layout_refit"]["refits"] = out["refits"]
    d["note"] = d.get("note", "") + "; values refitted through the rows as laid by sim/refit_layout.py"
    json.dump(d, open(path, "w"), indent=1, default=float)


if __name__ == "__main__":
    main()
