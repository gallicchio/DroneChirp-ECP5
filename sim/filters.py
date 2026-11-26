#!/usr/bin/env python3
"""filters.py - the output filter of each channel: design, as fitted, tolerance and temperature.

The filter sits between the balun (50 ohm) and the coupler.  Its jobs, from PLAN.md section 5:

  pass      320-1480 MHz: the measurement band (300-1500 MHz) less its outermost lines, which the
            calibration divides out anyway; flatness is not needed, stability is
  reject    GPS L1 (1575.42 MHz +-12 MHz, the pattern's own notch width) by >= 15 dB more than
            the pattern's 22 dB
  reject    everything that the ground receiver's 4 GSPS sampling folds into the band:
            2.5-3.7 GHz and 4.3-5.7 GHz, by >= 50 dB (link_quality.py: one 7th-order Chebyshev
            low-pass gave -61 dB of aliasing error; this asks the same of real parts)
  reject    below 200 MHz (the pattern's low lines and anything the flip-flop leaks at DC
            steps) by >= 20 dB

Topology: a 5th-order high-pass ladder (series C, shunt L) and a 7th-order elliptic low-pass
ladder (series L with a parallel C in arms 2 and 4, shunt C to ground), cascaded.  The element
values are optimised with the parts' parasitics in the loop (rfparts.py), snapped to stocked
values, then the fitted filter is checked across tolerances and temperature.

    ~/.local/micromamba/envs/em/bin/python sim/filters.py          (any python3 with numpy, scipy)
"""
import json
import math
import os
import sys

import numpy as np
from scipy import optimize

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import rfparts as rp  # noqa: E402

F = np.concatenate([np.linspace(50e6, 2.0e9, 391), np.linspace(2.0e9, 8.0e9, 301)[1:]])
L1 = 1575.42e6


def generic_inductor(l):
    """Until the stocked series is chosen: 0402 wire-wound, SRF ~13 GHz/sqrt(L in nH),
    Q 30 at 300 MHz rising to 55 at 1.5 GHz."""
    srf = 13e9 / np.sqrt(l / 1e-9)
    return rp.Inductor(l, srf, [(1e8, 18), (3e8, 30), (1e9, 50), (1.5e9, 55), (3e9, 50)])


C_NODE = 0.15e-12        # pads at each ladder node over L2, 0.21 mm down (CLAUDE_PCB.md section 14: ~0.08 pF an 0402 pad)
L_VIA = 0.15e-9          # a shunt part's ground via, on top of the part's own ESL


def build(vals, parts=None, scales=None, c_node=C_NODE, l_via=L_VIA, er_scale=1.0):
    """ABCD of the filter.  vals, in NAMES order:
      high-pass, 5th order:   C1 series, L2 shunt, C3 series, L4 shunt, C5 series
      low-pass, 7th-order elliptic in its minimum-inductor form:
                              C6 shunt, (L7 || C7) series, C8 shunt, (L9 || C9) series, C10 shunt,
                              (L11 || C11) series, C12 shunt
    Each shunt part reaches ground through a via (l_via); each node carries its pads' capacitance."""
    if scales is None:
        scales = np.ones(len(vals))

    def el(i):
        v = vals[i] * scales[i]
        if NAMES[i][0] == "L":
            return lambda f: generic_inductor(v).z(f)
        return lambda f: rp.Capacitor(v).z(f)

    def sh(z):
        return lambda f: z(f) + 1j * 2 * np.pi * f * l_via

    f = F
    e = [el(i) for i in range(len(NAMES))]
    node = rp.shunt(1j * 2 * np.pi * f * c_node)
    trap = lambda a, b: rp.series(1 / (1 / e[a](f) + 1 / e[b](f)))
    m = rp.cascade(
        rp.series(e[0](f)), node, rp.shunt(1 / sh(e[1])(f)), rp.series(e[2](f)), node, rp.shunt(1 / sh(e[3])(f)),
        rp.series(e[4](f)), node,
        rp.shunt(1 / sh(e[5])(f)), trap(6, 7), node, rp.shunt(1 / sh(e[8])(f)), trap(9, 10), node,
        rp.shunt(1 / sh(e[11])(f)), trap(12, 13), node, rp.shunt(1 / sh(e[14])(f)),
        *stubs(f, er_scale))
    return m


NAMES = ["C1", "L2", "C3", "L4", "C5", "C6", "L7", "C7", "C8", "L9", "C9", "C10", "L11", "C11", "C12"]

# Printed open stubs after the lumped filter: quarter waves at these frequencies take out 4-8 GHz, where 0402
# parts have stopped being what their values say (their self-resonances, pads and vias).  Copper, not parts:
# no tolerance but the laminate's (er 4.2-4.7, CLAUDE_PCB.md section 14) and nothing to drift but FR4.
STUB_F = [4.4e9, 5.1e9, 5.9e9, 7.2e9]
STUB_Z = 50.0
ER_EFF = 3.3                       # microstrip on 0.21 mm of 7628 (er ~4.4); the layout's solver replaces it
STUB_GAP_MM = 2.0                  # 50 ohm line between stubs


def stub_len(f, er_eff=ER_EFF):
    return 299792458.0 / (4 * f * math.sqrt(er_eff))


def stubs(f, er_scale=1.0):
    er = ER_EFF * er_scale
    out = []
    for fs in STUB_F:
        l = stub_len(fs)
        beta = 2 * np.pi * f * np.sqrt(er) / 299792458.0
        y = 1j * np.tan(beta * l) / STUB_Z                  # open stub: Y = j tan(bl) / Z0
        out.append(rp.shunt(y))
        out.append(rp.tline(f, 50.0, STUB_GAP_MM * 1e-3, er))
    return out
KIND = [n[0] for n in NAMES]


def masks():
    """(frequency band, kind, target dB) for the optimiser."""
    return [
        ((320e6, 1450e6), "pass", -1.0),
        ((1450e6, 1500e6), "pass", -3.0),
        ((L1 - 12e6, L1 + 12e6), "stop", -18.0),       # 15 dB asked, 3 dB kept for the tolerances
        ((2.5e9, 3.7e9), "stop", -50.0),
        ((4.3e9, 5.7e9), "stop", -50.0),
        ((6.5e9, 8.0e9), "stop", -30.0),        # the bit stream itself is ~25 dB down here (sinc^2)
        ((50e6, 200e6), "stop", -20.0),
    ]


def residuals(logv, parts=None):
    vals = np.exp(logv)
    s11, s21, _, _ = rp.s_params(build(vals, parts))
    g = rp.db(s21)
    r = []
    for (lo, hi), kind, t in masks():
        sel = (F >= lo) & (F <= hi)
        if kind == "pass":
            r.append(np.minimum(g[sel] - t, 0) * 3)            # loss beyond 1 dB, weighted
            r.append(np.minimum(-10 - rp.db(s11[sel]), 0) * 0.5)  # return loss under 10 dB
        else:
            r.append(np.maximum(g[sel] - t, 0))
    return np.concatenate(r)


def start():
    """A starting point: a 5th-order 0.1 dB Chebyshev high-pass at 250 MHz, and an elliptic low-pass at 1.5 GHz
    whose three traps sit at 1.62 GHz (above L1), 2.6 GHz and 3.4 GHz (the first band the ground folds back)."""
    w_h = 2 * np.pi * 250e6
    g = [1.1468, 1.3712, 1.9750, 1.3712, 1.1468]          # 0.1 dB Chebyshev, n = 5
    hp = [1 / (g[0] * 50 * w_h), 50 / (g[1] * w_h), 1 / (g[2] * 50 * w_h), 50 / (g[3] * w_h), 1 / (g[4] * 50 * w_h)]
    w = 2 * np.pi * 1.5e9
    c_sh = [0.9 / (50 * w), 1.5 / (50 * w), 1.5 / (50 * w), 0.9 / (50 * w)]
    l_tr = [1.1 * 50 / w, 1.2 * 50 / w, 1.0 * 50 / w]
    zeros = [1.62e9, 3.4e9, 2.6e9]
    c_tr = [1 / ((2 * np.pi * z) ** 2 * l) for z, l in zip(zeros, l_tr)]
    lp = [c_sh[0], l_tr[0], c_tr[0], c_sh[1], l_tr[1], c_tr[1], c_sh[2], l_tr[2], c_tr[2], c_sh[3]]
    return np.array(hp + lp)


def design(parts=None, x0=None, restarts=6, seed=3):
    """Least squares from the prototype start and from a few random restarts around it; the best wins."""
    rng = np.random.default_rng(seed)
    best = None
    for k in range(restarts + 1):
        s0 = start() * (np.exp(rng.normal(0, 0.25, len(NAMES))) if k else 1.0)
        v, r = _design1(parts, s0)
        c = float(np.sum(r.fun ** 2))
        if best is None or c < best[0]:
            best = (c, v, r)
    return best[1], best[2]


def _design1(parts=None, x0=None):
    x0 = start() if x0 is None else x0
    # what is stocked (build/filter_values.json): C0G 1.0-47 pF, wire-wound 1.3-91 nH; inductors are kept at
    # 2.2 nH and up, where +-2 % parts exist
    lo = np.log(np.array([1.0e-12 if n[0] == "C" else 2.2e-9 for n in NAMES]))
    hi = np.log(np.array([47e-12 if n[0] == "C" else 47e-9 for n in NAMES]))
    x0 = np.clip(np.log(x0), lo + 1e-3, hi - 1e-3)
    res = optimize.least_squares(residuals, x0, bounds=(lo, hi), args=(parts,), max_nfev=4000)
    return np.exp(res.x), res


def report(vals, label):
    s11, s21, _, _ = rp.s_params(build(vals))
    g = rp.db(s21)
    print("\n== %s" % label)
    for n, v in zip(NAMES, vals):
        print("  %-4s %8.3f %s" % (n, v * (1e9 if n[0] == "L" else 1e12), "nH" if n[0] == "L" else "pF"))
    for (lo, hi), kind, t in masks():
        sel = (F >= lo) & (F <= hi)
        worst = g[sel].min() if kind == "pass" else g[sel].max()
        print("  %-5s %6.0f-%6.0f MHz  target %6.1f dB  worst %7.2f dB" % (kind, lo / 1e6, hi / 1e6, t, worst))
    sel = (F >= 320e6) & (F <= 1480e6)
    print("  pass-band return loss worst %.1f dB" % (-rp.db(s11[sel]).max()))
    return g


STOCK = os.path.join(HERE, "..", "build", "filter_values.json")
TOL = {"G": 0.02, "H": 0.03, "J": 0.05, "F": 0.01}           # relative
TOL_ABS = {"L": {"B": 0.1e-9, "C": 0.2e-9, "D": 0.3e-9},           # Murata's letters mean different things
           "C": {"W": 0.05e-12, "B": 0.1e-12, "C": 0.25e-12, "D": 0.5e-12}}   # for inductors and capacitors
TC = {"L": 100e-6, "C": 30e-6}    # per C: wire-wound ceramic-core inductors (estimate, +0 to +150 ppm/C class),
                                  # C0G 0 +-30 ppm/C (the worst sign is used)


MIN_STOCK = 1000                  # JLCPCB's minimum buys (C882562's was 246 against 228 in stock, 2026-11-22)


def stocked():
    d = json.load(open(STOCK))
    out = {"L": [], "C": []}
    for kind in ("L", "C"):
        for key, (stock, mpn, code) in d[kind].items():
            v, t = key.split("|")
            v = float(v) * (1e-9 if kind == "L" else 1e-12)
            out[kind].append((v, t, mpn, code, stock))
    return out


def tol_of(kind, v, t):
    if t in TOL_ABS[kind]:
        return TOL_ABS[kind][t] / v
    return TOL.get(t, 0.05)


def snap(vals):
    """Nearest stocked value of the tightest tolerance on offer: for L, +-2 % (G) where it exists, else +-0.1 nH
    (B); for C, +-0.05 pF (W) below 10 pF, else +-1 % (F) or +-2 % (G)."""
    st = stocked()
    out = []
    for name, v in zip(NAMES, vals):
        kind = name[0]
        cands = st[kind]
        best = min(cands, key=lambda c: (abs(math.log(c[0] / v)), tol_of(kind, c[0], c[1])))
        same = [c for c in cands if abs(c[0] - best[0]) < 1e-15]
        same = [c for c in same if c[4] >= MIN_STOCK] or same      # a code JLCPCB cannot cover with its minimum buy is no use
        pick = min(same, key=lambda c: tol_of(kind, c[0], c[1]))
        out.append(dict(name=name, value=pick[0], tol=pick[1], tol_rel=tol_of(kind, pick[0], pick[1]),
                        mpn=pick[2], lcsc=pick[3], stock=pick[4]))
    return out


def evaluate(vals, scales=None, **kw):
    s11, s21, _, _ = rp.s_params(build(vals, scales=scales, **kw))
    g = rp.db(s21)
    res = {}
    for (lo, hi), kind, t in masks():
        sel = (F >= lo) & (F <= hi)
        res["%s %.0f-%.0f" % (kind, lo / 1e6, hi / 1e6)] = float(g[sel].min() if kind == "pass" else g[sel].max())
    sel = (F >= 320e6) & (F <= 1480e6)
    res["return loss"] = float(-rp.db(s11[sel]).max())
    return res, s21


def refine_discrete(fitted, rounds=3):
    """Coordinate search over each element's neighbouring stocked values, to undo what snapping costs."""
    st = stocked()
    vals = np.array([e["value"] for e in fitted])

    def cost(v):
        r = residuals(np.log(v))
        return float(np.sum(r ** 2))
    best = cost(vals)
    for _ in range(rounds):
        improved = False
        for i, name in enumerate(NAMES):
            kind = name[0]
            vs = sorted(set(c[0] for c in st[kind]))
            j = int(np.argmin([abs(math.log(x / vals[i])) for x in vs]))
            for k in range(max(0, j - 3), min(len(vs), j + 4)):
                trial = vals.copy(); trial[i] = vs[k]
                c = cost(trial)
                if c < best - 1e-9:
                    best, vals, improved = c, trial, True
        if not improved:
            break
    return snap(vals)


def monte_carlo(fitted, n=400, seed=1):
    rng = np.random.default_rng(seed)
    vals = np.array([e["value"] for e in fitted])
    tols = np.array([e["tol_rel"] for e in fitted])
    worst = {}
    phases = []
    for _ in range(n):
        sc = 1 + rng.uniform(-1, 1, len(vals)) * tols
        r, s21 = evaluate(vals, scales=sc, c_node=C_NODE * rng.uniform(0.7, 1.3), l_via=L_VIA * rng.uniform(0.7, 1.5),
                          er_scale=rng.uniform(4.2 / 4.4, 4.7 / 4.4))
        for k, v in r.items():
            if k.startswith("pass") or k == "return loss":
                worst[k] = min(worst.get(k, 1e9), v)
            else:
                worst[k] = max(worst.get(k, -1e9), v)
    return worst


def temperature(fitted, dT=1.0):
    """Phase and amplitude change of S21 across the band for dT of every part, at the worst signs."""
    vals = np.array([e["value"] for e in fitted])
    sc = np.array([1 + TC[n[0]] * dT for n in NAMES])
    _, a = evaluate(vals)
    _, b = evaluate(vals, scales=sc)
    sel = (F >= 300e6) & (F <= 1500e6)
    dphi = np.degrees(np.angle(b[sel] / a[sel]))
    damp = rp.db(b[sel]) - rp.db(a[sel])
    return dict(f=F[sel], dphi_deg=dphi, damp_db=damp)


if __name__ == "__main__":
    import math  # noqa
    vals, res = design()
    report(vals, "optimised, continuous values, generic 0402 parts and the board's pads and vias")
    fitted = snap(vals)
    r0, _ = evaluate(np.array([e["value"] for e in fitted]))
    fitted = refine_discrete(fitted)
    rf, _ = evaluate(np.array([e["value"] for e in fitted]))
    print("\n== fitted (stocked values)")
    for e in fitted:
        u = 1e9 if e["name"][0] == "L" else 1e12
        print("  %-4s %7.2f %s  %-20s %-9s tol %s (%.1f %%)" % (e["name"], e["value"] * u, "nH" if e["name"][0] == "L" else "pF",
              e["mpn"], e["lcsc"], e["tol"], 100 * e["tol_rel"]))
    print("  masks, snapped then refined:")
    for k in rf:
        print("    %-22s %8.2f dB   (snapped only %8.2f)" % (k, rf[k], r0[k]))
    mc = monte_carlo(fitted)
    print("  stubs: %s mm (quarter waves at %s GHz)" % (", ".join("%.2f" % (stub_len(f) * 1e3) for f in STUB_F), ", ".join("%.1f" % (f / 1e9) for f in STUB_F)))
    print("  Monte Carlo (400 boards: every tolerance, pads +-30 %, vias x0.7-1.5, er 4.2-4.7), worst:")
    for k, v in mc.items():
        print("    %-22s %8.2f dB" % (k, v))
    t = temperature(fitted)
    print("  per degree C of every part: phase %.3f to %.3f deg, amplitude %.4f to %.4f dB across 300-1500 MHz"
          % (t["dphi_deg"].min(), t["dphi_deg"].max(), t["damp_db"].min(), t["damp_db"].max()))
    out = os.path.join(HERE, "..", "build", "filter_design.json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    json.dump(dict(fitted=fitted, masks=rf, monte_carlo=mc,
                   per_degree=dict(dphi_deg_max=float(np.abs(t["dphi_deg"]).max()), damp_db_max=float(np.abs(t["damp_db"]).max()))),
              open(out, "w"), indent=1)
