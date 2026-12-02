#!/usr/bin/env python3
"""thermal_passdev.py - the heater groups' pass transistors' junctions, a standing gate (docs/THERMAL.md 11, 15).

Layout agent 10's heater helper, 2026-11-27 (the coordinator's item 4).  Each group's pass device (gen/sch_heat.py: the
BSP295, SOT-223, its drain on the tab) dissipates I (V - I R), R its string plus the 1 ohm sense; the most at
I* = V / (2 R): V^2 / (4 R), 0.735 W with the 1.5 ohm strings (R 8.5 ohm) and 0.893 W with the 1.2 ohm (7 ohm) at 5.0 V.

    Tj = (the board under it) + P x theta

  - the board under it: sim/thermal_layout.py's plate (thermal_layout.direct, the loops at 65 C), the max over the
    device's 5 x 5 mm patch.  Two points: steady (every case's solved powers, the device at its own I (V - I R)) and a
    bound (one group held at I* on the hot day, the others as solved: a closed loop does not sit there, so it is
    conservative);
  - theta = Rth(j-s) (the data sheet's maximum) + pour_theta(): the tab's rise above that patch, per watt, through the
    drain's copper on B.Cu into the planes.  Three sheets on a 0.1 mm grid: B.Cu where the copper is (the footprint's
    pads and the drain pour), the first plane under it (8 layers In6, 6 layers In4, solid GND, 0.0152 mm, 0.2104 mm of
    7628 away), the other layers lumped at thermal.sheet()'s fractions (0.2 mm below that), FR4 0.3 W/(m K) through;
    less the same power spread over the plate's 5 x 5 mm patch on one lumped sheet (what the plate already counts).

THERMAL_POUR = "W,H[,DX,DY]" (mm): the drain pour, a W x H rectangle on B.Cu centred on the tab (offset DX, DY);
"none": the footprint's pads only (la10_p0 as routed).  Default 10,10 (the coordinator's planning figure; the planned
build's real outline replaces it).  Both heater strings (thermal.HEATER_STRINGS) are evaluated.

The gate has two lines (the coordinator, 2026-12-01; Thermal agent T2; docs/THERMAL.md 15), both at the heater
supply's 5.5 V:
  steady       every flight and lab case, at the set points 58, 65 and 70 C (the per-campaign rule's range), each
               device at its own I (V - I R) from its group's solved power: Tj <= 125 C;
  fault bound  one loop stuck at half supply (I*), on the 40 C day at the 70 C set point, the others as solved:
               Tj < 150 C (the part's maximum), with the margin reported.
The device is the BUK98150-55A/CUF (Nexperia; Rth(j-sp) 15 K/W max) since 2026-12-01 (Simulation agent S6, adopted
by the coordinator); it was the BSP295 (25 K/W).

    python3 sim/thermal_passdev.py [--pour 10,10]      the gate alone, on $THERMAL_PLACEMENT (or build/placement.json)
    sim/thermal_timing.py prints it after the timing paths (TJ lines).
"""
import argparse
import os
import sys

import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spla

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import thermal_layout as TL   # noqa: E402

TH = TL.TH
T_LIMIT = 125.0                  # C: the steady line (every flight and lab case)
T_FAULT = 150.0                  # C: the fault bound's line, the part's maximum junction temperature (not reached)
V_GATE = 5.5                     # V: the heater supply at both lines (+5V_HEAT's high bound, as the pod's SYZYGY +5V)
TSETS = (58.0, 65.0, 70.0)       # C: the steady line's set points (docs/CAMPAIGN.md's rule; 70 C is the hot day's)
TSET_FAULT = 70.0                # C: the fault bound's set point, the hot campaign's
DEVICE = dict(name="BUK98150-55A/CUF", rth_js=15.0,                  # K/W junction - soldering point, max
              src="Nexperia BUK98150-55A data sheet, Rth(j-sp) max (Simulation agent S6, 2026-12-01)")
R_SENSE = 1.0
K_FR4 = 0.3                      # W/(m K) through the laminate (resin-rich 7628; 0.3-0.4 typical)
T_PREPREG, T_CORE = 0.2104e-3, 0.2e-3
GRID, WINDOW, R_EDGE = 0.1e-3, 30e-3, 14e-3
PATCH_MM = TL.PATCH["Q"][0] * TL.PITCH          # the plate's Q patch, mm square
# the SOT-223 footprint (SOT-223-3_TabPin2), mm from its centre: the tab (the drain) and the three pins
TAB = (3.15, 0.0, 2.0, 3.8)
PINS = [(-3.15, 2.3, 2.0, 1.5), (-3.15, 0.0, 2.0, 1.5), (-3.15, -2.3, 2.0, 1.5)]
_cache = {}


def pour_spec(text=None):
    """THERMAL_POUR (or text): None for the pads only, else (W, H, DX, DY) mm."""
    text = text if text is not None else os.environ.get("THERMAL_POUR", "10,10")
    if text.strip().lower() == "none":
        return None
    v = [float(x) for x in text.split(",")]
    return tuple(v + [0.0] * (4 - len(v)))


def pour_theta(pour):
    """The tab's rise above the plate's patch, K/W (see the docstring), cached per pour and stack."""
    key = (pour, TH.NCU)
    if key in _cache:
        return _cache[key]
    D = GRID
    N = int(round(WINDOW / D))
    X = (np.arange(N) - N / 2 + 0.5) * D
    XX, YY = np.meshgrid(X, X, indexing="ij")
    mm = 1e-3

    def rect(cx, cy, w, h):
        return (np.abs(XX - cx * mm) <= w / 2 * mm) & (np.abs(YY - cy * mm) <= h / 2 * mm)
    tab = rect(*TAB)
    cuA = tab.copy()
    for p in PINS:
        cuA |= rect(*p)
    if pour:
        w, h, dx, dy = pour
        cuA |= rect(TAB[0] + dx, TAB[1] + dy, w, h) & ~(rect(-3.15, 0, 2.6, 6.4))   # clear of the pins (0.3 mm)
    g_cu_b = TH.K_CU * TH.OZ1
    g_plane = TH.K_CU * TH.OZ05
    g_all = TH.sheet()
    g_rest = g_all - g_cu_b * 0.6 - g_plane           # less B.Cu's share (fraction 0.6) and the first plane
    edge = np.hypot(XX, YY) >= R_EDGE

    def solve(sheets, couple, src):
        idx, n = [], 0
        for g, m in sheets:
            a = -np.ones((N, N), int)
            live = m & ~edge
            a[live] = np.arange(n, n + live.sum())
            n += int(live.sum())
            idx.append(a)
        rows, cols, vals = [], [], []
        diag = np.zeros(n)
        b = np.zeros(n)
        for s, (g, m) in enumerate(sheets):
            a = idx[s]
            for di, dj in ((1, 0), (0, 1)):
                p, q = a[:N - di, :N - dj], a[di:, dj:]
                mp = m[:N - di, :N - dj] & m[di:, dj:]
                both = (p >= 0) & (q >= 0) & mp
                pe = (p >= 0) & mp & (q < 0) & edge[di:, dj:]
                qe = (q >= 0) & mp & (p < 0) & edge[:N - di, :N - dj]
                rows += list(p[both]) + list(q[both])
                cols += list(q[both]) + list(p[both])
                vals += [-g] * (2 * int(both.sum()))
                np.add.at(diag, p[both], g)
                np.add.at(diag, q[both], g)
                np.add.at(diag, p[pe], g)
                np.add.at(diag, q[qe], g)
        for i, j, hh in couple:
            ai, aj = idx[i], idx[j]
            ok = (ai >= 0) & (aj >= 0)
            G = hh * D * D
            rows += list(ai[ok]) + list(aj[ok])
            cols += list(aj[ok]) + list(ai[ok])
            vals += [-G] * (2 * int(ok.sum()))
            np.add.at(diag, ai[ok], G)
            np.add.at(diag, aj[ok], G)
        for s, q in src:
            a = idx[s]
            ok = a >= 0
            np.add.at(b, a[ok], q[ok])
        A = sp.csr_matrix((vals + list(diag), (rows + list(range(n)), cols + list(range(n)))), shape=(n, n))
        x = spla.spsolve(A.tocsc(), b)
        out = []
        for a in idx:
            T = np.full((N, N), np.nan)
            T[a >= 0] = x[a[a >= 0]]
            out.append(T)
        return out
    full = np.ones((N, N), bool)
    TA, _, _ = solve([(g_cu_b, cuA), (g_plane, full), (g_rest, full)],
                     [(0, 1, K_FR4 / T_PREPREG), (1, 2, K_FR4 / T_CORE)], [(0, np.where(tab, 1.0 / tab.sum(), 0.0))])
    patch = rect(0, 0, PATCH_MM, PATCH_MM)
    (TP,) = solve([(g_all, full)], [], [(0, np.where(patch, 1.0 / patch.sum(), 0.0))])
    r = float(np.nanmean(TA[tab]) - np.nanmax(TP[patch]))
    _cache[key] = r
    return r


def _set_string(name):
    r, i = TH.HEATER_STRINGS[name]
    TH.R_STRING = TL.R_STRING = r
    TL.I_MAX = i
    TL.KR = r / TL.V_HEAT ** 2
    TL.P_GROUP_MAX = i * TL.V_HEAT


def gate(el, nodes, tset=65.0, variant=None, pour="env", strings=None):
    """For each heater string: the steady worst and the hot-day bound, {string: dict(...)}.  The plate's inputs
    (TL.BASE, the variant) are the caller's; thermal_layout's string constants are restored afterwards."""
    pour = pour_spec() if pour == "env" else pour         # None: the pads only
    theta = DEVICE["rth_js"] + pour_theta(pour)
    # (Layout agent 10, 2026-11-27) THERMAL_POUR_GROUPS = "W,H,DX,DY;...;..." (group 1 first, "none" for no pour): each
    # group's own drain pour as the planned build lays it (gen/routes.collector_pours; build/la10/tools/pour_frames.py
    # reads them off a board), in place of THERMAL_POUR's one pour for all
    pg = os.environ.get("THERMAL_POUR_GROUPS")
    thetas = None
    if pg and pour is not None and pour == pour_spec():
        thetas = [DEVICE["rth_js"] + pour_theta(pour_spec(s)) for s in pg.split(";")]
    save = (TH.R_STRING, TL.R_STRING, TL.I_MAX, TL.KR, TL.P_GROUP_MAX)
    qs = [(I, J, g) for kind, rot, I, J, g in el if kind == "Q"]
    hi = TL.PATCH["Q"][0] // 2
    out = {}
    try:
        for name in strings or list(TH.HEATER_STRINGS):
            _set_string(name)
            R = TL.R_STRING + R_SENSE
            V = V_GATE
            Is = V / (2 * R)
            Ps = Is * (V - Is * R)
            steady, bound = None, None
            runs = [(ts, case, r) for ts in TSETS
                    for case, r in TL.direct(el, nodes, ts, "current", variant=variant).items() if case in TL.CASES]
            for ts, case, r in runs:
                p = r["plate"]
                T = r["T"].reshape(TL.NXM, TL.NYM)
                for (I, J, g) in qs:
                    sl = (slice(I - hi, I + hi), slice(J - hi, J + hi))
                    P = float(r["P"][g])
                    i = P / V
                    pq = i * (V - i * R)
                    th_g = thetas[g] if thetas and g < len(thetas) else theta
                    tj = float(T[sl].max()) + pq * th_g
                    if steady is None or tj > steady["tj"]:
                        steady = dict(tj=tj, case=case, group=g + 1, board=float(T[sl].max()), p=pq, tset=ts)
                    if case != TL.HOT or ts != TSET_FAULT:
                        continue
                    qR = np.zeros(TL.NXM * TL.NYM)
                    qQ = np.zeros(TL.NXM * TL.NYM)
                    for kind, rot, Ii, Jj, gg in el:
                        if gg == g:
                            v = TL.patch_vector(TL.KMAP[(kind, rot)], Ii, Jj)
                            if kind == "R":
                                qR += v / TL.N_R
                            else:
                                qQ += v
                    fR = p.solve(qR).reshape(TL.NXM, TL.NYM)
                    fQ = p.solve(qQ).reshape(TL.NXM, TL.NYM)
                    pr_s = Is ** 2 * TL.R_STRING            # the resistors' share at I*; the device and its sense the rest
                    d = (pr_s - TL.KR * P * P) * fR + ((V * Is - pr_s) - (P - TL.KR * P * P)) * fQ
                    tb = float((T + d)[sl].max())
                    tjb = tb + Ps * th_g
                    if bound is None or tjb > bound["tj"]:
                        bound = dict(tj=tjb, case=case, group=g + 1, board=tb, p=Ps, i=Is, tset=ts)
            out[name] = dict(steady=steady, bound=bound, theta=theta, rth_js=DEVICE["rth_js"],
                             pour_theta=theta - DEVICE["rth_js"], pour=pour, limit=T_LIMIT, limit_fault=T_FAULT, v=V,
                             thetas=thetas, margin_fault=round(T_FAULT - bound["tj"], 1),
                             ok=bool(steady["tj"] <= T_LIMIT and bound["tj"] < T_FAULT))
    finally:
        TH.R_STRING, TL.R_STRING, TL.I_MAX, TL.KR, TL.P_GROUP_MAX = save
    return out


def report(out):
    """The gate's lines (thermal_timing's table style)."""
    labels = {"1r5": "1.5 ohm strings (the default)", "1r2": "1.2 ohm strings (option, not for release)"}
    first = next(iter(out.values()))
    pour = first["pour"]
    if first.get("thetas"):
        print("TJ    pass device %s at its worst point I* = V/2R; theta by group %s K/W (Rth(j-s) %.0f max + each "
              "group's own drain pour, THERMAL_POUR_GROUPS)" % (DEVICE["name"], " / ".join("%.1f" % t for t in first["thetas"]),
                                                                first["rth_js"]))
    else:
        print("TJ    pass device %s at its worst point I* = V/2R; theta %.1f K/W = Rth(j-s) %.0f (max) + %.1f (%s)" % (
            DEVICE["name"], first["theta"], first["rth_js"], first["pour_theta"],
            "the pads only" if not pour else "a %g x %g mm drain pour on B.Cu" % pour[:2]))
    print("TJ    two lines at %.1f V: steady (every case, set points %s C) <= %.0f C; fault bound (one loop stuck at I*, "
          "the hot day, %.0f C set point) < %.0f C" % (first["v"], "/".join("%.0f" % t for t in TSETS), T_LIMIT, TSET_FAULT,
                                                     T_FAULT))
    print("%-5s %-44s %8s %8s %8s   %s" % ("", "", "limits C", "steady", "fault", "where"))
    for name, x in out.items():
        s, b = x["steady"], x["bound"]
        print("%-5s %-44s %3.0f/%-4.0f %8.1f %8.1f   %s (fault margin %.1f C); steady: %s at %.0f C, group %d (board %.1f C, "
              "%.2f W); fault: group %d at %.3f A on the hot day (board %.1f C, %.3f W)" % (
                  "TJ", labels.get(name, name), x["limit"], x["limit_fault"], s["tj"], b["tj"], "ok" if x["ok"] else "OVER",
                  x["margin_fault"], s["case"], s["tset"], s["group"], s["board"], s["p"], b["group"], b["i"], b["board"], b["p"]))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--pour", help="W,H[,DX,DY] mm, or none (default $THERMAL_POUR, else 10,10)")
    ap.add_argument("--zone-h", metavar="LAB,FLIGHT", help="the cover's h over the zone (W/m2 K), as thermal_timing")
    a = ap.parse_args()
    if a.zone_h:
        hl, hf = (float(v) for v in a.zone_h.split(","))
        for c in TL.CASES:
            TL.BASE[c] = dict(TL.BASE.get(c, {}), h_zone=hl if c == TL.LAB else hf)
    el = TL.placed_elems()
    ng = 1 + max(e[4] for e in el)
    snap_y = getattr(TL, "snap_y", TL.snap)
    nodes = [(snap_y(TH.PLACE[r][1]), TL.snap(TH.PLACE[r][0])) for r in TL.SENSOR_REFS[:ng]]
    report(gate(el, nodes, pour=pour_spec(a.pour) if a.pour else "env"))


if __name__ == "__main__":
    main()
