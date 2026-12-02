#!/usr/bin/env python3
"""lines.py - the boards' line library: every line geometry in use, field-solved by xsec.py, DC-12 GHz.

Shared by both boards (sim/em_lib; docs/SIMULATION_PLAN.md section 1.1).  The geometries (from the boards' rules and
measured off the copper with board_geom.profile, em_lib/README.md section 1):

  F     a track on F.Cu over In1 (0.2104 mm 7628), the F.Cu ground fill at gap s each side (s None: none within 2 mm)
  B     the same on B.Cu over In4
  In2   a track on In2 between In1 (0.4 mm core above) and In3's ground fill (0.2028 mm prepreg below), In2's fill at s
  In3   a track on In3 between In2 (0.2028 mm prepreg above, ground fill or a supply pour: an AC ground) and In4 (0.4 mm
        core below), In3's fill at s
  pair  an edge-coupled pair on F.Cu over In1: width w, gap g, the fill at p from each outer edge

On JLC08161H-7628 (P31, the ECP5 board; simulation agent S4, 2026-11-27) the library is data/lines_lib_JLC08161H-7628.json
plus lines.json's F, B and pair entries (the same cross-section on both stacks: F over 0.2104 mm of 7628 to In1, B over
the same to In6; stacks.py's solve agrees to the last digit), and the kinds are
  In2         a track on In2 between In1 (0.2 mm core above) and In3 (0.2104 mm prepreg below), both solid GND
  In5         a track on In5 between In4 (the supplies' plane, 0.2104 mm prepreg above: an AC ground) and In6 (0.2 mm core)
  In2_bridge  In2 across a slot bridge: In1 above, In3-In6 and B cut (B's mask below), In2's fill at s
  F_relief    a track or pad on F over an In1 relief: In2 the reference, 0.4256 mm down
  pair_In2 / pair_In5   an edge-coupled stripline pair (w, gap g, fill at p)
  pair_In2_bridge       the In2 pair across a slot bridge: In1 above, no In2 fill unless p is given, In3-In6 and B cut
                        (B's mask below); pair_In2_bridge4 the same over a supply run left on In4 (the centre bridge)
  In5_bridge / pair_In5_bridge   In5 across a slot bridge (In4 and In6 cut: In1, 0.83 mm up, the only plane): what a
                        fast net on In5 would see there (simulation agent S5, 2026-12-01)
The stack is this repository's (stacks.name_for(): the pod six layers, DroneChirp-ECP5 eight) unless a caller names one:
lines.Library(stack=...), `lines.py run --stack NAME`.

    ~/.local/micromamba/envs/em/bin/python sim/em_lib/lines.py run [--grid] [--only KEY...]   # solve, write data/
    ~/.local/micromamba/envs/em/bin/python sim/em_lib/lines.py table                          # print the tables

    import lines
    L = lines.Library()                       # sim/em_lib/data/lines.json
    z, g = L.zg("F", 0.29, 0.25, f)           # Z0(f) (complex) and gamma(f) (1/m), interpolated in (w, s); mask on
    A = L.abcd("F", 0.29, 0.25, f, 3.2)       # the ABCD of 3.2 mm of it, shape (n, 2, 2)
    L.entry("F_w0.29_s0.25_m1")               # one solved geometry, its full curves
"""
import argparse
import json
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import xsec  # noqa: E402
import stacks  # noqa: E402

DATA = os.path.join(HERE, "data")
OUT6 = os.path.join(DATA, "lines.json")
STACK6 = "JLC06161H-7628"
# each kind on each stack: (layer, the planes, the section's span); the six-layer table is the one section() always used
KINDS = {
    STACK6: {"F": ("F.Cu", ["In1.Cu"], ("F.Cu", "In1.Cu")), "pair": ("F.Cu", ["In1.Cu"], ("F.Cu", "In1.Cu")),
             "B": ("B.Cu", ["In4.Cu"], ("In4.Cu", "B.Cu")), "In2": ("In2.Cu", ["In1.Cu", "In3.Cu"], ("In1.Cu", "In3.Cu")),
             "In3": ("In3.Cu", ["In2.Cu", "In4.Cu"], ("In2.Cu", "In4.Cu"))},
    "JLC08161H-7628": {"F": ("F.Cu", ["In1.Cu"], ("F.Cu", "In1.Cu")), "pair": ("F.Cu", ["In1.Cu"], ("F.Cu", "In1.Cu")),
                       "B": ("B.Cu", ["In6.Cu"], ("In6.Cu", "B.Cu")),
                       "In2": ("In2.Cu", ["In1.Cu", "In3.Cu"], ("In1.Cu", "In3.Cu")),
                       "In5": ("In5.Cu", ["In4.Cu", "In6.Cu"], ("In4.Cu", "In6.Cu")),
                       "In2_bridge": ("In2.Cu", ["In1.Cu"], ("In1.Cu", "B.Cu")),
                       "F_relief": ("F.Cu", ["In2.Cu"], ("F.Cu", "In2.Cu")),
                       "pair_In2": ("In2.Cu", ["In1.Cu", "In3.Cu"], ("In1.Cu", "In3.Cu")),
                       "pair_In5": ("In5.Cu", ["In4.Cu", "In6.Cu"], ("In4.Cu", "In6.Cu")),
                       "pair_In2_bridge": ("In2.Cu", ["In1.Cu"], ("In1.Cu", "B.Cu")),
                       "pair_In2_bridge4": ("In2.Cu", ["In1.Cu", "In4.Cu"], ("In1.Cu", "In4.Cu")),
                       "In5_bridge": ("In5.Cu", ["In1.Cu"], ("In1.Cu", "B.Cu")),
                       "pair_In5_bridge": ("In5.Cu", ["In1.Cu"], ("In1.Cu", "B.Cu"))}}
SHARED_KINDS = ("F", "B", "pair")          # the same cross-section on both stacks: kept once, in lines.json


def out_path(stack=None):
    stack = stack or stacks.name_for()
    return OUT6 if stack == STACK6 else os.path.join(DATA, "lines_lib_%s.json" % stack)


OUT = out_path()
FREQS = np.unique(np.concatenate([[1e4, 1e5, 1e6, 1e7, 3e7, 1e8, 2e8, 3e8, 5e8, 7.5e8],
                                  np.arange(1, 49) * 0.25e9]))
GAP_NONE = 9.0               # the key's s for "no coplanar ground": a large gap


def section(kind, w, s=None, mask=True, g=None, p=None, stack=None, **kw):
    """The xsec.Section of a library geometry (on `stack`, default the six-layer table as always)."""
    stack = stack or STACK6
    U = max(3.0, w + (s if s else 0) + 2.0)
    if kind.startswith("pair"):
        U = max(3.0, w * 2 + g / 2 + p + 2.0)
    lay, planes, span = KINDS[stack][kind]
    if stack != STACK6:
        kw = dict(kw, stack=stacks.xsec_stack(stack))
    X = xsec.Section(mask=mask, span=span, half_width=U, **kw)
    if kind.startswith("pair"):
        X.trace(lay, -g / 2 - w, -g / 2, "S1").trace(lay, g / 2, g / 2 + w, "S2")
        X.trace(lay, -U, -g / 2 - w - p, "GND").trace(lay, g / 2 + w + p, U, "GND")
    else:
        X.trace(lay, -w / 2, w / 2, "S1")
        if s is not None and s < GAP_NONE:
            X.trace(lay, -U, -w / 2 - s, "GND").trace(lay, w / 2 + s, U, "GND")
    for pl in planes:
        X.plane(pl)
    return X


def key_of(kind, w, s=None, mask=True, g=None, p=None, tag=""):
    if kind.startswith("pair"):
        k = "%s_w%.3g_g%.3g_p%.3g" % (kind, w, g, p)
    else:
        k = "%s_w%.3g_s%.3g" % (kind, w, s if s is not None else GAP_NONE)
    return k + "_m%d" % int(bool(mask)) + (("_" + tag) if tag else "")


def solve_one(kind, w, s=None, mask=True, g=None, p=None, tag="", h_cu=0.006, stack=None, **kw):
    X = section(kind, w, s, mask, g, p, stack=stack, **kw)
    t = time.time()
    r = X.solve(FREQS, h_cu=h_cu)
    d = r.to_json()
    # the quasi-static numbers (no internal inductance, the dielectric at 1 GHz): for closed-form checks
    j = int(np.argmin(abs(FREQS - 1e9)))
    Lx, Ca, C1 = r.d["Lext"], r.d["Cair"], r.d["C"][j]
    if Lx.shape[0] == 1:
        static = dict(z=float(np.sqrt(Lx[0, 0] / C1[0, 0])), eeff=float(C1[0, 0] / Ca[0, 0]))
    else:
        lo, co, ca = Lx[0, 0] - Lx[0, 1], C1[0, 0] - C1[0, 1], Ca[0, 0] - Ca[0, 1]
        static = dict(zdiff=float(2 * np.sqrt(lo / co)), eeff_odd=float(co / ca))
    if stack and stack != STACK6:
        d["stack"] = stack
    d.update(kind=kind, w=w, s=s, mask=mask, g=g, p=p, tag=tag, opts={k: v for k, v in kw.items()},
             summary=r.summary(), static=static, Lext=Lx.tolist(), Cair=Ca.tolist(), n_dofs=int(r.d["n_dofs"]),
             seconds=round(time.time() - t, 1))
    del d["rlgc"]["G"], d["rlgc"]["R"]        # (kept: L and C; R and G are rebuilt from alpha below if needed)
    return key_of(kind, w, s, mask, g, p, tag), d


# ---- the cases --------------------------------------------------------------------------------------------------
def nominal_cases():
    """The geometries the boards use (em_lib/README.md section 1), with and without mask where it applies."""
    c = []
    for m in (True, False):
        c += [("F", 0.29, 0.25, m), ("F", 0.29, None, m), ("F", 0.20, 0.25, m), ("F", 0.25, 0.25, m),
              ("F", 0.40, 0.25, m), ("F", 0.15, 0.20, m), ("F", 0.20, 0.20, m), ("F", 0.15, None, m),
              ("F", 0.29, 0.10, m),
              ("B", 0.15, 0.20, m), ("B", 0.20, 0.20, m), ("B", 0.29, 0.25, m)]
        c += [dict(kind="pair", w=0.20, g=0.15, p=0.35, mask=m), dict(kind="pair", w=0.15, g=0.15, p=0.35, mask=m),
              dict(kind="pair", w=0.20, g=0.15, p=9.0, mask=m)]
    c += [("In2", 0.22, 0.20, False), ("In2", 0.22, 0.25, False), ("In2", 0.22, None, False), ("In2", 0.20, 0.25, False),
          ("In2", 0.15, 0.20, False), ("In2", 0.20, 0.20, False),
          ("In3", 0.15, 0.20, False), ("In3", 0.20, 0.20, False), ("In3", 0.22, 0.25, False)]
    return c


def grid_cases():
    c = []
    for kind, ws, ss in (("F", (0.10, 0.15, 0.20, 0.25, 0.29, 0.35, 0.40, 0.50, 0.60, 0.80, 1.00, 1.40),
                          (0.10, 0.15, 0.20, 0.25, 0.30, 0.40, 0.60, 1.00, None)),
                         ("In2", (0.10, 0.15, 0.20, 0.22, 0.25, 0.30, 0.40), (0.15, 0.20, 0.25, 0.35, 0.50, None)),
                         ("In3", (0.10, 0.15, 0.20, 0.22, 0.25, 0.30, 0.40), (0.15, 0.20, 0.25, 0.35, 0.50, None)),
                         ("B", (0.15, 0.20, 0.25, 0.29, 0.40), (0.15, 0.20, 0.25, 0.35, None))):
        for w in ws:
            for s in ss:
                c.append((kind, w, s, kind in ("F", "B")))
                if kind == "F":
                    c.append((kind, w, s, False))
    return c


def rf_lines_cases():
    """rf_lines.py's own assumptions (rectangular copper, no mask, one er 4.4, quasi-static): its formulas' check."""
    one = dict(etch=False, materials={"core": dict(er=4.4, tand=0.0), "prepreg": dict(tand=0.0)})
    c = []
    for w in (0.20, 0.25, 0.29, 0.35, 0.40):
        c.append(dict(kind="F", w=w, s=0.25, mask=False, tag="rfl", **one))
    for w in (0.20, 0.29, 0.345, 0.40):
        c.append(dict(kind="F", w=w, s=None, mask=False, tag="rfl", **one))
    for w in (0.15, 0.20, 0.22, 0.25):
        c.append(dict(kind="In2", w=w, s=None, mask=False, tag="rfl", **one))
    c.append(dict(kind="pair", w=0.20, g=0.15, p=9.0, mask=False, tag="rfl", **one))
    # sensitivities about the nominal line (mask on, the board's materials)
    c += [dict(kind="F", w=0.29, s=0.25, mask=True, tag="t40", t_out=0.0406),
          dict(kind="F", w=0.29, s=0.25, mask=True, tag="rect", etch=False),
          dict(kind="F", w=0.29, s=0.25, mask=True, tag="er4.2", materials={"prepreg": dict(er=4.2)}),
          dict(kind="F", w=0.29, s=0.25, mask=True, tag="er4.6", materials={"prepreg": dict(er=4.6)}),
          dict(kind="F", w=0.29, s=0.25, mask=True, tag="mask4.2", materials={"mask": dict(er=4.2)}),
          dict(kind="In2", w=0.22, s=0.20, mask=False, tag="core4.6", materials={"core": dict(er=4.6)})]
    return c


def rfl_grid_cases():
    """The closed forms' own assumptions over the widths and gaps in use, for rf_lines.py's correction fit."""
    one = dict(etch=False, materials={"core": dict(er=4.4, tand=0.0), "prepreg": dict(tand=0.0)})
    c = []
    for w in (0.10, 0.15, 0.20, 0.25, 0.29, 0.35, 0.40, 0.60, 1.00):
        for s in (0.10, 0.15, 0.20, 0.25, 0.35, 0.50, 1.00, None):
            c.append(dict(kind="F", w=w, s=s, mask=False, tag="rfl", **one))
    for w in (0.10, 0.15, 0.20, 0.22, 0.25, 0.30, 0.40):
        c.append(dict(kind="In2", w=w, s=None, mask=False, tag="rfl", **one))
    for w in (0.10, 0.15, 0.20, 0.25):
        for g in (0.10, 0.15, 0.20, 0.30):
            c.append(dict(kind="pair", w=w, g=g, p=9.0, mask=False, tag="rfl", **one))
    return c


def stack8_cases():
    """The eight-layer library (JLC08161H-7628, P31): In2 and In5 over the widths and gaps the ECP5 board may lay, the
    slot-bridge widths, F over an In1 relief, the inner pairs, and rf_lines' own assumptions on In2 for its stripline
    fit (docs/STACK_8LAYER_PLAN.md 1.4, section 3 item 1)."""
    c = []
    for kind in ("In2", "In5"):
        for w in (0.10, 0.12, 0.15, 0.17, 0.20, 0.22, 0.25, 0.30, 0.40):
            for s in (0.15, 0.20, 0.25, 0.35, 0.50, None):
                c.append((kind, w, s, False))
        for (w, g) in ((0.12, 0.15), (0.13, 0.15), (0.11, 0.15), (0.14, 0.20), (0.15, 0.25), (0.15, 0.15),
                       (0.20, 0.15)):
            for p in (0.20, 9.0):
                c.append(dict(kind="pair_" + kind, w=w, g=g, p=p, mask=False))
    for w in (0.15, 0.17, 0.20, 0.24, 0.28, 0.30, 0.35, 0.40):
        for s in (0.25, None):
            c.append(dict(kind="In2_bridge", w=w, s=s, mask=True))
    for w in (0.29, 0.40, 0.50, 0.58, 0.60, 0.80, 1.00, 1.40):
        for s in (0.25, None):
            c.append(dict(kind="F_relief", w=w, s=s, mask=True))
    one = dict(etch=False, materials={"core": dict(er=4.4, tand=0.0), "prepreg": dict(tand=0.0)})
    for w in (0.10, 0.12, 0.15, 0.17, 0.20, 0.22, 0.25, 0.30, 0.40):
        c.append(dict(kind="In2", w=w, s=None, mask=False, tag="rfl", **one))
    # the In2 pair across a slot bridge (S5, 2026-12-01; Layout agent 10's request of 2026-11-27): the leg width and
    # gap for 100 ohm over In1 alone, with and without In2 copper 0.20 mm off; then the same over an In4 supply run,
    # the core's er +-0.2, and In5 across a bridge (no plane within 0.8 mm)
    for g in (0.15, 0.20):
        for w in (0.10, 0.11, 0.12, 0.13, 0.14, 0.15, 0.16, 0.17, 0.18, 0.20, 0.22, 0.24, 0.28):
            for p in (0.20, 9.0):
                c.append(dict(kind="pair_In2_bridge", w=w, g=g, p=p, mask=True))
    for g in (0.10, 0.125, 0.25, 0.30):
        for w in (0.12, 0.14, 0.15, 0.17, 0.20):
            c.append(dict(kind="pair_In2_bridge", w=w, g=g, p=9.0, mask=True))
    for (w, g) in ((0.12, 0.15), (0.14, 0.15), (0.15, 0.15)):
        c.append(dict(kind="pair_In2_bridge4", w=w, g=g, p=9.0, mask=False))
        for er in (4.16, 4.56):
            c.append(dict(kind="pair_In2_bridge", w=w, g=g, p=9.0, mask=True, tag="core%.2f" % er,
                          materials={"core": dict(er=er)}))
    for p in (0.20, 9.0):
        c.append(dict(kind="pair_In5_bridge", w=0.12, g=0.15, p=p, mask=True))
    for w in (0.17, 0.28):
        c.append(dict(kind="In5_bridge", w=w, s=None, mask=True))
    return c


def norm(c):
    if isinstance(c, dict):
        return dict(c)
    kind, w, s, m = c
    return dict(kind=kind, w=w, s=s, mask=m)


def _solve_case(args):
    c, stack = args
    kw = {q: v for q, v in c.items() if q not in ("kind", "w", "s", "mask", "g", "p", "tag")}
    return solve_one(c["kind"], c["w"], c.get("s"), c.get("mask", True), c.get("g"), c.get("p"), c.get("tag", ""),
                     stack=stack, **kw)


def run(which, only=None, stack=None, jobs=1):
    stack = stack or STACK6
    if stack != STACK6:
        return run8(stack, only, jobs)
    os.makedirs(DATA, exist_ok=True)
    OUT = OUT6
    db = json.load(open(OUT)) if os.path.exists(OUT) else {}
    cases = []
    if "nominal" in which:
        cases += nominal_cases()
    if "rfl" in which:
        cases += rf_lines_cases()
    if "grid" in which:
        cases += grid_cases()
    if "rflgrid" in which:
        cases += rfl_grid_cases()
    for c in cases:
        c = norm(c)
        k = key_of(c["kind"], c["w"], c.get("s"), c.get("mask", True), c.get("g"), c.get("p"), c.get("tag", ""))
        if k in db or (only and k not in only):
            continue
        kw = {q: v for q, v in c.items() if q not in ("kind", "w", "s", "mask", "g", "p", "tag")}
        k2, d = solve_one(c["kind"], c["w"], c.get("s"), c.get("mask", True), c.get("g"), c.get("p"), c.get("tag", ""), **kw)
        db[k2] = d
        sm = d["summary"]
        first = list(sm)[0]
        print("%-36s %s  Z(1G) %.2f  eeff(1G) %.3f  a(6G) %.4f dB/mm  (%d dofs, %.0f s)" % (
            k2, first, sm[first]["1"]["z"], sm[first]["1"]["eeff"], sm[first]["6"]["a_db_mm"], d["n_dofs"], d["seconds"]),
              flush=True)
        json.dump(db, open(OUT + ".tmp", "w"))
        os.replace(OUT + ".tmp", OUT)
    return db


def run8(stack, only=None, jobs=4):
    """The eight-layer library, solved `jobs` at a time (one thread each), into its own file."""
    from multiprocessing import Pool
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    path = out_path(stack)
    db = json.load(open(path)) if os.path.exists(path) else {}
    todo = []
    for c in stack8_cases():
        c = norm(c)
        k = key_of(c["kind"], c["w"], c.get("s"), c.get("mask", True), c.get("g"), c.get("p"), c.get("tag", ""))
        if k in db or (only and not any(o in k for o in only)):
            continue
        todo.append(c)
    print("lines: %d of the %s cases to solve, %d jobs" % (len(todo), stack, jobs), flush=True)
    with Pool(jobs) as P:
        for k2, d in P.imap_unordered(_solve_case, [(c, stack) for c in todo]):
            db[k2] = d
            sm = d["summary"]
            first = list(sm)[0]
            print("%-40s %s  Z(1G) %.2f  eeff(1G) %.3f  a(6G) %.4f dB/mm  (%.0f s)" % (
                k2, first, sm[first]["1"]["z"], sm[first]["1"]["eeff"], sm[first]["6"]["a_db_mm"], d["seconds"]),
                flush=True)
            json.dump(db, open(path + ".tmp", "w"))
            os.replace(path + ".tmp", path)
    return db


class Library:
    """The solved geometries, with interpolation in (w, s) for a layer kind.  Library() is this repository's stack
    (stacks.name_for()); Library(stack=NAME) names one; Library(path) reads one file as before."""

    def __init__(self, path=None, stack=None):
        self.stack = stack or (STACK6 if path else stacks.name_for())
        if path or self.stack == STACK6:
            self.db = json.load(open(path or OUT6))
        else:
            six = json.load(open(OUT6))
            self.db = {k: d for k, d in six.items() if d["kind"] in SHARED_KINDS}
            self.db.update(json.load(open(out_path(self.stack))))

    def entry(self, key):
        return self.db[key]

    def _grid(self, kind, mask):
        pts = {}
        for k, d in self.db.items():
            if d["kind"] == kind and bool(d["mask"]) == bool(mask) and not d["tag"]:
                s = d["s"] if d["s"] is not None else GAP_NONE
                pts[(round(d["w"], 4), round(s, 4))] = d
        return pts

    def zg(self, kind, w, s, f, mask=None):
        """Z0(f) and gamma(f) of a single-ended track, interpolated in log w and 1/s (bilinear between solved points).
        mask defaults to on for outer layers."""
        if mask is None:
            mask = kind in ("F", "B")
        pts = self._grid(kind, mask)
        s = GAP_NONE if s is None else min(s, GAP_NONE)
        ws = sorted(set(p[0] for p in pts))
        ss = sorted(set(p[1] for p in pts))
        f = np.atleast_1d(np.asarray(f, dtype=float))

        def at(d):
            m = d["se"]
            ff = np.array(d["f"])
            z = np.interp(f, ff, m["z0_re"]) + 1j * np.interp(f, ff, m["z0_im"])
            g = np.interp(f, ff, m["gamma_re"]) + 1j * np.interp(f, ff, m["gamma_im"])
            return z, g

        def bracket(v, grid, tr):
            v = min(max(v, grid[0]), grid[-1])
            i = int(np.searchsorted(grid, v))
            i = min(max(i, 1), len(grid) - 1)
            a, b = grid[i - 1], grid[i]
            t = (tr(v) - tr(a)) / (tr(b) - tr(a)) if b != a else 0.0
            return a, b, t
        w0, w1, tw = bracket(w, ws, np.log)
        s0, s1, ts = bracket(s, ss, lambda x: 1.0 / x)
        acc_z, acc_g, wt = 0, 0, 0
        for (a, wa) in ((w0, 1 - tw), (w1, tw)):
            for (b, wb) in ((s0, 1 - ts), (s1, ts)):
                d = pts.get((round(a, 4), round(b, 4)))
                if d is None or wa * wb == 0:
                    continue
                z, g = at(d)
                acc_z, acc_g, wt = acc_z + wa * wb * z, acc_g + wa * wb * g, wt + wa * wb
        if wt == 0:
            raise KeyError("lines: no solved geometry near %s w %.3f s %.3f" % (kind, w, s))
        return acc_z / wt, acc_g / wt

    def abcd(self, kind, w, s, f, mm, mask=None):
        z, g = self.zg(kind, w, s, f, mask)
        gl = g * mm * 1e-3
        A = np.empty((len(z), 2, 2), complex)
        A[:, 0, 0] = A[:, 1, 1] = np.cosh(gl)
        A[:, 0, 1] = z * np.sinh(gl)
        A[:, 1, 0] = np.sinh(gl) / z
        return A


def table(keys=None, stack=None):
    db = json.load(open(out_path(stack)))
    print("| geometry | Z (1 GHz) | Z (6 GHz) | eeff 1 / 6 / 12 GHz | loss 1 / 6 / 12 GHz (dB/mm): total (cond., diel.) |")
    print("|---|---|---|---|---|")
    for k, d in db.items():
        if keys and k not in keys:
            continue
        for mode, rows in d["summary"].items():
            a, b, c = rows["1"], rows["6"], rows["12"]
            print("| %s %s | %.2f | %.2f | %.3f / %.3f / %.3f | %.4f (%.4f, %.4f) / %.4f (%.4f, %.4f) / %.4f |" % (
                k, "" if mode == "single" else mode, a["z"], b["z"], a["eeff"], b["eeff"], c["eeff"], a["a_db_mm"],
                a["ac_db_mm"], a["ad_db_mm"], b["a_db_mm"], b["ac_db_mm"], b["ad_db_mm"], c["a_db_mm"]))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["run", "table"])
    ap.add_argument("--what", nargs="+", default=["nominal", "rfl"])
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--stack", default=None, help="a stacks.py name (default: the six-layer library, lines.json; "
                    "JLC08161H-7628: the eight-layer cases into data/lines_lib_JLC08161H-7628.json)")
    ap.add_argument("-j", "--jobs", type=int, default=4, help="eight-layer solves at once (one thread each)")
    a = ap.parse_args()
    if a.cmd == "run":
        run(a.what, a.only, a.stack, a.jobs)
    else:
        table(a.only, a.stack or STACK6)
