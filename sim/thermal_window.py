#!/usr/bin/env python3
"""thermal_window.py - the set points at which every heater loop regulates, per campaign air temperature, in the lab
calibration and in flight (Thermal agent T1, 2026-12-01; docs/THERMAL.md 14).

A loop regulates while its power stays between its floor and its limit.  The plate is linear in the air's temperature,
and the parts' own heat does not depend on it, so for one convection state the loops' powers depend only on
D = set point - air.  This finds, per state, the range of D over which every loop regulates:
  D_min  the zone's own heat: below it a loop sits at 0 W (the hot end; the set point is too close to the air);
  D_max  the heaters' limits: above it a group or the total is at its limit (the cold end).
A campaign at flight air T_f can then use the set points T_f + D_min .. T_f + D_max of its flight states, and the lab
calibration at air T_lab needs the same set point inside T_lab + D_min(lab) .. T_lab + D_max(lab).

The states (sim/thermal.py's cases; the transit state as sim/thermal_transient.py takes it):
  lab      "lab, fan, cover": the calibration, flight's h with the lab's air (--lab-air, default the case's 22 C)
  hover    "flight, prop wash, cover"
  transit  prop wash plus forward flight: the outside h and the h outside the zone times --transit-factor (1.3,
           assumed); through the cover that raises the zone's h a few percent
Each is solved at the nominal h and with the zone's h moved as the gate's variants move it: flight -10 % and +10 %,
the lab -25 % and +25 %.

"With headroom" (--floor, --ceil): each loop at least 0.05 W and at most 95 % of its group's limit, the total at most
95 % of its cap, in every variant.  "At the limits": the nominal h, 0 W and 100 %.

    python3 sim/thermal_window.py [--zone-h 3.84] [--p-total 7.5] [--air -20,-10,0,10,20,30,40] [--lab-air 22]
        [--options "LABEL:g1,g2,g3,g4:TOTAL;..."] [--rail33 N,W,T33,G5,T5] [--json OUT.json]

--options: other heater limits to compare at the cold end (each group's limit in W, and the total's).
--rail33 N,W,T33,G5,T5: N groups moved to the 3.3 V rail at W watts each (T33 together), the others on 5 V at G5 each
  (T5 together): the best choice of groups is found.  The heat's split inside a group is left as the 5 V string's.
The recommended set point per campaign and the paths at it (P2f, Ls, LM, Lc, L: lab to flight, nominal / worst over
the variants, hover and transit) follow the windows.  None of this is measured.
"""
import argparse
import itertools
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import thermal_layout as TL    # noqa: E402
sys.modules.setdefault("thermal_layout", TL)
import thermal_timing as TT    # noqa: E402
TH = TL.TH

SPLIT = "current"
T_SET_MAX = 70.0               # the parts' limit on the set point (docs/THERMAL.md 14.2)


class State:
    """One convection state, solved for any set point and air temperature from two factorised solves."""

    def __init__(self, el, nodes, case, over, label):
        self.label, self.case, self.over = label, case, dict(over)
        base = dict(over, t_air=0.0)
        p = TL.Plate(case, **base)
        c1 = dict(TH.CASES[case]); c1.update(base); c1["t_air"] = 1.0
        rhs1 = TH.assemble(c1)[1]
        self.T0 = p.T0                                   # the field at 0 C air, no heaters
        self.dT0 = p.solve(rhs1 - p.rhs)                 # per C of air
        lay = TL.Layout(el, [])
        self.G = lay.ngroups()
        n = TL.NXM * TL.NYM
        self.fR, self.fQ = [], []
        for g in range(self.G):
            qR, qQ = np.zeros(n), np.zeros(n)
            for kind, rot, I, J, gg in lay.el:
                if gg == g:
                    v = TL.patch_vector(TL.KMAP[(kind, rot)], I, J)
                    if kind == "R":
                        qR += v / TL.N_R
                    else:
                        qQ += v
            self.fR.append(p.solve(qR)); self.fQ.append(p.solve(qQ))
        W = TL.obs_matrix(nodes).tocsr()[TL.NO:]
        self.W = W
        self.GsR = np.array([W @ f for f in self.fR]).T
        self.GsQ = np.array([W @ f for f in self.fQ]).T
        self.s0, self.ds = W @ self.T0, W @ self.dT0

    def powers(self, tset, t_air, pmax):
        """The loops' steady powers with each group free up to pmax W (no total cap): (P, held)."""
        old = TL.P_GROUP_MAX
        TL.P_GROUP_MAX = pmax
        try:
            P, held = TL.clamped_powers(self.GsR, self.GsQ, tset - (self.s0 + t_air * self.ds), SPLIT)
        finally:
            TL.P_GROUP_MAX = old
        return np.array(P, float), held

    def field(self, P, t_air):
        fr, fq, _, _ = TL.shares(np.asarray(P, float), SPLIT)
        T = self.T0 + t_air * self.dT0
        for g in range(self.G):
            T = T + fr[g] * self.fR[g] + fq[g] * self.fQ[g]
        return T

    def flown(self, tset, t_air, lim):
        """The field as the firmware would hold it under the limits `lim`: groups clamped, the totals scaled."""
        pg = float(np.max(lim["groups"]))
        P, held = self.powers(tset, t_air, pg)
        P = np.minimum(P, lim["groups"])
        for idx, tot in lim["totals"]:
            s = P[list(idx)].sum()
            if s > tot + 1e-9:
                P[list(idx)] *= tot / s
        return P, self.field(P, t_air)


def limits(groups, totals):
    return dict(groups=np.array(groups, float), totals=[(tuple(i), float(t)) for i, t in totals])


def ok_cold(P, lim, ceil):
    if np.any(P > ceil * lim["groups"] + 1e-9):
        return False
    return all(P[list(idx)].sum() <= ceil * tot + 1e-9 for idx, tot in lim["totals"])


def d_range(st, lim, floor, ceil, tset=65.0):
    """(D_min, D_max) of one state under the limits: bisection on the air's temperature at one set point."""
    # each group free a quarter past its limit, but no further than the string can go (past V^2 / R the model's split
    # between the resistors and the pass device has no meaning, and the loops' equations gain false solutions)
    big = min(1.25 * float(np.max(lim["groups"])), TL.V_HEAT ** 2 / TL.R_STRING)

    def hot_ok(D):
        P, held = st.powers(tset, tset - D, big)
        return P.min() >= floor - 1e-9

    def cold_ok(D):
        P, held = st.powers(tset, tset - D, big)
        return ok_cold(P, lim, ceil)
    lo, hi = 0.0, 150.0                               # hot end: the smallest D with every loop at its floor or above
    if hot_ok(lo):
        dmin = lo
    else:
        for _ in range(40):
            m = 0.5 * (lo + hi)
            lo, hi = (lo, m) if hot_ok(m) else (m, hi)
        dmin = hi
    lo, hi = 0.0, 200.0                               # cold end: the largest D inside the limits
    if not cold_ok(lo):
        dmax = float("nan")
    else:
        for _ in range(40):
            m = 0.5 * (lo + hi)
            lo, hi = (m, hi) if cold_ok(m) else (lo, m)
        dmax = lo
    return dmin, dmax


def build_states(el, nodes, zh, tf, lab_air):
    """{(state, variant label): State}"""
    g_in = 1.0 / (1.0 / zh - 1.0 / TH.H_OUT_FLIGHT)
    zh_t = 1.0 / (1.0 / g_in + 1.0 / (tf * TH.H_OUT_FLIGHT))
    lab_rest = TL.base_case(TL.LAB)["h_rest"]
    fl_rest = TL.base_case(TL.WASH)["h_rest"]
    out = {}
    for f, lb in ((1.0, "nominal"), (0.75, "lab zone h -25 %"), (1.25, "lab zone h +25 %")):
        out[("lab", lb)] = State(el, nodes, TL.LAB, dict(h_zone=zh * f, h_rest=lab_rest), "lab, " + lb)
    for f, lb in ((1.0, "nominal"), (0.9, "flight zone h -10 %"), (1.1, "flight zone h +10 %")):
        out[("hover", lb)] = State(el, nodes, TL.WASH, dict(h_zone=zh * f, h_rest=fl_rest), "hover, " + lb)
        out[("transit", lb)] = State(el, nodes, TL.WASH, dict(h_zone=zh_t * f, h_rest=fl_rest * tf), "transit, " + lb)
    return out


def windows(states, lim, floor, ceil):
    """Per state and variant (D_min, D_max) with headroom, and at the limits for the nominal."""
    D = {}
    for key, st in states.items():
        D[key] = d_range(st, lim, floor, ceil)
        if key[1] == "nominal":
            D[key + ("limit",)] = d_range(st, lim, 1e-3, 1.0)     # (1 mW: a loop at 0 W is not regulating)
    return D


def flight_lab(D):
    """The flight states' and the lab's D ranges: with headroom over the variants, and at the limits (nominal)."""
    fl = [v for k, v in D.items() if k[0] in ("hover", "transit") and len(k) == 2]
    lab = [v for k, v in D.items() if k[0] == "lab" and len(k) == 2]
    fl0 = [v for k, v in D.items() if k[0] in ("hover", "transit") and len(k) == 3]
    lab0 = [v for k, v in D.items() if k[0] == "lab" and len(k) == 3]

    def box(v):
        return max(a for a, _ in v), min(b for _, b in v)
    return dict(flight=box(fl), lab=box(lab), flight_limit=box(fl0), lab_limit=box(lab0))


def recommend(tf, R, lab_air, margin):
    """The set point for a campaign at flight air tf: 65 C where it fits, else the nearest whole degree inside the
    flight window that is `margin` from its ends, held under T_SET_MAX; and the lab air it needs."""
    lo, hi = tf + R["flight"][0], min(tf + R["flight"][1], T_SET_MAX)
    if lo > hi:
        return None
    if lo + margin <= 65.0 <= hi - margin:
        ts = 65.0
    elif 65.0 > hi - margin:                          # a cold campaign: as high as the heaters allow, less the margin
        ts = float(math.floor(max(hi - margin, 0.5 * (lo + hi))))
    else:                                             # a hot campaign: as low as the zone's own heat allows, plus it
        ts = float(math.ceil(min(lo + margin, 0.5 * (lo + hi))))
    ts = min(max(ts, lo), hi)
    lab_lo, lab_hi = ts - R["lab"][1], ts - R["lab"][0]          # the lab air this set point can be calibrated in
    return dict(tset=ts, window=(lo, hi), lab_air_range=(lab_lo, lab_hi),
                lab_ok=lab_lo <= lab_air <= lab_hi, lab_air=lab_air if lab_lo <= lab_air <= lab_hi else
                float(math.floor(min(lab_hi, lab_air))))


def paths_at(states, lim, ts, lab_air, tf, P, LP):
    """Lab to flight at one set point: each path's nominal and worst over the gate's variants, hover and transit."""
    names = [("nominal", "nominal", "nominal"), ("lab zone h -25 %", "lab zone h -25 %", "nominal"),
             ("lab zone h +25 %", "lab zone h +25 %", "nominal"), ("flight zone h -10 %", "nominal", "flight zone h -10 %"),
             ("flight zone h +10 %", "nominal", "flight zone h +10 %")]
    cache = {}

    def temps(key, air):
        if (key, air) not in cache:
            Pw, T = states[key].flown(ts, air, lim)
            cache[(key, air)] = (TT.part_temps(T, P), TT.point_temps(T, LP), Pw)
        return cache[(key, air)]
    out, powers = {}, {}
    tp, lp = TT.paths(P), TT.level_paths(LP)
    for vl, lab_v, fl_v in names:
        tl, ll, pl = temps(("lab", lab_v), lab_air)
        for stn in ("hover", "transit"):
            t, l, pw = temps((stn, fl_v), tf)
            if vl == "nominal":
                powers[stn] = pw
                powers["lab"] = pl
            for pid, label, budget, terms in tp:
                ps = sum(abs(TT.TEMPCO[k][0]) * abs(float(np.mean([t[n] - tl[n] for n in ns]))) for _, k, ns in terms)
                a = out.setdefault(pid, [0.0, 0.0])
                a[0] = max(a[0], ps) if vl == "nominal" else a[0]
                a[1] = max(a[1], ps)
            for pid, label, budget, terms in lp:
                db = 0.0
                for tn, k, ns in terms:
                    if tn == "swing less its thermometer":
                        dT = abs((l[ns[0]] - ll[ns[0]]) - (l[ns[1]] - ll[ns[1]])) + TT.NTC_ALLOW_C
                    else:
                        dT = float(np.mean([l[n] - ll[n] for n in ns]))
                    db += abs(TT.level_coef(k)[0] * dT)
                a = out.setdefault(pid, [0.0, 0.0])
                a[0] = max(a[0], db) if vl == "nominal" else a[0]
                a[1] = max(a[1], db)
    return out, powers


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--zone-h", type=float, help="the cover's flight h over the zone (default thermal.H_ZONE_FLIGHT)")
    ap.add_argument("--p-total", type=float, default=TL.P_TOTAL_MAX, help="the heaters' total cap, W")
    ap.add_argument("--p-group", type=float, default=TL.P_GROUP_MAX, help="a group's limit, W")
    ap.add_argument("--air", default="-20,-10,0,10,20,30,40", help="campaign air temperatures in flight, C")
    ap.add_argument("--lab-air", type=float, default=TH.CASES[TL.LAB]["t_air"])
    ap.add_argument("--transit-factor", type=float, default=1.3)
    ap.add_argument("--floor", type=float, default=0.05, help="headroom: a loop's least power, W")
    ap.add_argument("--ceil", type=float, default=0.95, help="headroom: the share of each limit a loop or total may use")
    ap.add_argument("--margin", type=float, default=2.0, help="the recommended set point's distance from a window's end, C")
    ap.add_argument("--options", help='other limits at the cold end: "LABEL:g1,g2,g3,g4:TOTAL;..."')
    ap.add_argument("--rail33", action="append", default=[],
                    help="N,W,T33,G5,T5: N groups on the 3.3 V rail at W each (T33 together), the others on 5 V at G5 (T5)")
    ap.add_argument("--no-paths", action="store_true", help="the windows only")
    ap.add_argument("--json")
    a = ap.parse_args()
    TT.LEVEL = True
    el = TL.placed_elems()
    ng = 1 + max(e[4] for e in el)
    snap_y = getattr(TL, "snap_y", TL.snap)
    nodes = [(snap_y(TH.PLACE[r][1]), TL.snap(TH.PLACE[r][0])) for r in TL.SENSOR_REFS[:ng]]
    zh = a.zone_h or TH.H_ZONE_FLIGHT
    lim = limits([a.p_group] * ng, [(range(ng), a.p_total)])
    print("thermal_window: %s, placed (%s); zone h %.2f in flight and the lab's fan, transit x%.2f outside; each group "
          "%.2f W, total %.2f W; headroom: each loop %.2f W to %.0f %% of its limit, the total %.0f %% of its cap; lab "
          "air %.0f C" % (TT.board(), os.path.relpath(TH.PLACEMENT, ROOT), zh, a.transit_factor, a.p_group, a.p_total,
                          a.floor, 100 * a.ceil, 100 * a.ceil, a.lab_air), flush=True)
    states = build_states(el, nodes, zh, a.transit_factor, a.lab_air)
    D = windows(states, lim, a.floor, a.ceil)
    print("\nD = set point - air over which every loop regulates (C)")
    print("%-9s %-22s %9s %9s   %s" % ("state", "variant", "D_min", "D_max", "(with headroom; the nominal's at the limits in brackets)"))
    for key in sorted(k for k in D if len(k) == 2):
        lo, hi = D[key]
        extra = "   (%.1f .. %.1f)" % D[key + ("limit",)] if key[1] == "nominal" else ""
        print("%-9s %-22s %9.1f %9.1f%s" % (key[0], key[1], lo, hi, extra))
    R = flight_lab(D)
    print("flight (hover and transit, h -10 %% .. +10 %%): D %.1f .. %.1f with headroom; %.1f .. %.1f at the limits, nominal h"
          % (R["flight"] + R["flight_limit"]))
    print("lab (fan, h -25 %% .. +25 %%):                  D %.1f .. %.1f with headroom; %.1f .. %.1f at the limits, nominal h"
          % (R["lab"] + R["lab_limit"]))
    rec = dict(board=TT.board(), zone_h=zh, p_group=a.p_group, p_total=a.p_total, lab_air=a.lab_air,
               D={" | ".join(k): v for k, v in D.items()}, ranges=R, campaigns=[], options=[])
    P, LP = TT.parts(), TT.level_points()
    print("\nper campaign (flight air): the set points every loop regulates at, in flight and in a %.0f C lab; the "
          "recommended set point; lab to flight at it (nominal / worst)" % a.lab_air)
    for tf in (float(v) for v in a.air.split(",")):
        fl = (tf + R["flight"][0], tf + R["flight"][1])
        lab = (a.lab_air + R["lab"][0], a.lab_air + R["lab"][1])
        both = (max(fl[0], lab[0]), min(fl[1], lab[1], T_SET_MAX))
        r = recommend(tf, R, a.lab_air, a.margin)
        line = "air %+4.0f C: flight %.1f .. %.1f C; lab %.1f .. %.1f C; both (under %.0f C) %s" % (
            tf, fl[0], fl[1], lab[0], lab[1], T_SET_MAX, ("%.1f .. %.1f C" % both) if both[0] <= both[1] else "none")
        if r is None:
            print(line + "; no set point under %.0f C regulates in flight" % T_SET_MAX)
            rec["campaigns"].append(dict(air=tf, flight=fl, lab=lab, both=None, recommended=None))
            continue
        line += "; set point %.0f C, calibrated in %s" % (
            r["tset"], ("the %.0f C lab" % a.lab_air) if r["lab_ok"] else
            ("air at or below %.0f C (the %.0f C lab's loops would sit at 0 W)" % (r["lab_air_range"][1], a.lab_air)))
        print(line, flush=True)
        entry = dict(air=tf, flight=fl, lab=lab, both=both if both[0] <= both[1] else None, recommended=r)
        if not a.no_paths:
            pv, pw = paths_at(states, lim, r["tset"], r["lab_air"], tf, P, LP)
            print("            calibrated at %.0f C air: %s" % (r["lab_air"], "; ".join(
                ("%s %.2f / %.2f ps" if k.startswith("P") else "%s %.4f / %.4f dB") % (k, v[0], v[1])
                for k, v in pv.items() if k in ("P2f", "P3", "P4", "Ls", "LM", "Lc", "L"))))
            print("            heaters: lab %s = %.2f W; hover %s = %.2f W; transit %s = %.2f W" % (
                np.round(pw["lab"], 2), pw["lab"].sum(), np.round(pw["hover"], 2), pw["hover"].sum(),
                np.round(pw["transit"], 2), pw["transit"].sum()), flush=True)
            entry.update(paths=pv, powers={k: v.tolist() for k, v in pw.items()})
        rec["campaigns"].append(entry)
    # ---- other limits at the cold end
    opts = []
    for item in (a.options.split(";") if a.options else []):
        lb, gs, tot = item.rsplit(":", 2)
        opts.append((lb.strip(), limits([float(v) for v in gs.split(",")], [(range(ng), float(tot))])))
    for p33 in a.rail33:
        v33 = [float(v) for v in p33.split(",")]
        n33, w33, t33, g5, t5 = int(v33[0]), v33[1], v33[2], v33[3], v33[4]
        best = None
        for sub in itertools.combinations(range(ng), n33):
            rest = [g for g in range(ng) if g not in sub]
            lm = limits([w33 if g in sub else g5 for g in range(ng)], [(sub, t33), (rest, t5)])
            dm = min(d_range(st, lm, a.floor, a.ceil)[1] for k, st in states.items() if k[0] in ("hover", "transit"))
            if best is None or dm > best[0]:
                best = (dm, sub, lm)
        opts.append(("group%s %s on 3.3 V at %.2f W each (%.2f W together), the others on 5 V at %.2f W each (%.2f W)" % (
            "s" if n33 > 1 else "", " and ".join(str(g + 1) for g in best[1]), w33, t33, g5, t5), best[2]))
    if opts:
        print("\nthe cold end under other heater limits (flight: hover and transit, h -10 % .. +10 %, with headroom)")
        base = R["flight"][1]
        print("  %-96s D_max %.1f C" % ("as it is: each group %.2f W, total %.2f W" % (a.p_group, a.p_total), base))
        for lb, lm in opts:
            dm = min(d_range(st, lm, a.floor, a.ceil)[1] for k, st in states.items() if k[0] in ("hover", "transit"))
            print("  %-96s D_max %.1f C (%+.1f C of cold air)" % (lb, dm, dm - base), flush=True)
            rec["options"].append(dict(label=lb, groups=lm["groups"].tolist(), d_max=dm, gain_c=dm - base))
    if a.json:
        os.makedirs(os.path.dirname(os.path.abspath(a.json)), exist_ok=True)
        json.dump(rec, open(a.json, "w"), indent=1, default=float)
        print("wrote", a.json)


if __name__ == "__main__":
    main()
