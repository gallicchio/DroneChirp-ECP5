#!/usr/bin/env python3
"""thermal_transient.py - the heated zone through a change of convection (Thermal agent T1, 2026-12-01).

Every case of sim/thermal.py, thermal_layout.py and thermal_timing.py is a steady state.  This steps the plate in time
(docs/review/STRATEGY_A.md A7): the same conductance matrix, heat capacity added, the four loops run as
firmware/src/heater.c runs them (PI, each group's and the total's limits, the rate limit, conditional integration; the
gains read from firmware/src/gen/heater_params.h), the heaters' heat split between the resistors and the pass device
as the circuit splits it.  It gives each timing and level path of sim/thermal_timing.py as a trajectory: how far the
path is from where it ends, and when it comes within a threshold and stays there.

What is added to the steady model, all estimates:
  C_BOARD   4.0 kJ/(m2 K): 1.6 mm of FR-4, its copper and the parts (firmware/tools/heater_design.py's figure, from
            PLAN.md 7).  --c-scale 1.5 is STRATEGY_A's 55 J/K over the zone.
  the cover a node behind each zone cell (both faces lumped): the board loses heat to it through the air gap and the
            foam (g_in), and it loses heat to the outside air (h_out).  At rest this is the steady model's h over the
            zone exactly: 1/h_zone = 1/g_in + 1/h_out, g_in taken from the zone h in use (--zone-h, flight) at the
            flight h_out of 35.  Its heat capacity C_SHELL: the 1.6 mm PETG wall (1270 kg/m3 x 1200 J/(kg K)) plus
            half the foam (30 kg/m3 x 2300 J/(kg K) x 7.5 mm mean), 2.7 kJ/(m2 K) a face.
  the outside air, by state (W/m2 K on the shell; outside the zone the steady cases' h_rest scaled alike):
            ground  9   the props stopped or idling (still air: the largest step; idle wash only shortens it)
            hover   35  prop wash (the steady flight cases)
            transit 46  prop wash plus forward flight, +30 % (assumed; --transit-factor)
  the Brain-1 (the pod) or the frame (the ECP5's standoffs) follows the case's own offset over the air, 18 C on the
            ground and 10 C in flight, with a first-order lag of 180 s (assumed).

    python3 sim/thermal_transient.py --show placed [--zone-h 3.84] [--cap-total 7.5] [--air 0,40]
        [--steps takeoff,transit,hover] [--t-end 1500] [--dt 0.5] [--c-scale 1.0] [--json OUT.json] [--csv DIR]

Steps: takeoff (ground -> hover), transit (hover -> transit), hover (transit -> hover), and warmup (the heaters
switched on from cold on the ground: the board at its heaters-off steady state, the loops' integrators at zero).
The numbers are as good as the steady model's h, the heat capacity and the firmware's gains; none is measured.
"""
import argparse
import json
import math
import os
import re
import sys

import numpy as np
from scipy import sparse
from scipy.sparse import linalg as spla

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import thermal_layout as TL    # noqa: E402
import thermal_timing as TT    # noqa: E402
TH = TL.TH

C_BOARD = 4000.0               # J/(m2 K): the board, its copper and the parts (firmware/tools/heater_design.py)
C_SHELL = 1270.0 * 1200.0 * 1.6e-3 + 0.5 * 30.0 * 2300.0 * 7.5e-3      # J/(m2 K) a face: the PETG wall, half the foam
H_OUT = dict(ground=TH.H_OUT_LAB, hover=TH.H_OUT_FLIGHT, transit=TH.H_OUT_FLIGHT * 1.3)
DT_BODY = dict(ground=TH.CASES[TL.LAB_STILL]["dt_brain"], hover=TH.CASES[TL.WASH]["dt_brain"],
               transit=TH.CASES[TL.WASH]["dt_brain"])
TAU_BODY = 180.0               # s: the Brain-1's (the frame's) own lag, assumed
STEPS = dict(takeoff=("ground", "hover"), transit=("hover", "transit"), hover=("transit", "hover"),
             warmup=("off", "ground"))
# thresholds a path must come within, and stay within, of where it ends
THRESH_PS = (1.0, 0.46, 0.1)                                   # 0.46 ps: a tenth of P2f's 4.6 ps gate
THRESH_DB = (TT.DB_1E3, 10 * math.log10(1.0003), 10 * math.log10(1.0001))    # 10^-3, 3x10^-4, 10^-4 in power


def h_rest(state):
    return (TH.H_REST_LAB if state == "ground" else TH.H_REST_FLIGHT) * (H_OUT[state] / (
        TH.H_OUT_LAB if state == "ground" else TH.H_OUT_FLIGHT))


def gains():
    """(Kp mW/C, Ki mW/(C s), rate mW/s, sample s) from firmware/src/gen/heater_params.h (the default string's set)."""
    s = open(os.path.join(ROOT, "firmware", "src", "gen", "heater_params.h")).read()
    if "#else" in s:                                   # DroneChirp-ECP5: the default string's set follows #else
        s = s[s.index("#else"):]

    def arr(name):
        m = re.search(r"#define\s+%s\s+\{([^}]*)\}" % name, s)
        return np.array([float(v.strip().rstrip("f")) for v in m.group(1).split(",")])

    def one(name):
        return float(re.search(r"#define\s+%s\s+([0-9.]+)f" % name, s).group(1))
    return arr("HEATER_KP_MW_PER_C"), arr("HEATER_KI_MW_PER_CS"), one("HEATER_RATE_MW_PER_S"), one("HEATER_SAMPLE_S")


class Zone:
    """The plate with the cover's node behind each zone cell, for one outside state."""
    _gz = None

    def __init__(self, g_in, state, t_air, c_scale=1.0):
        self.state, self.t_air = state, t_air
        case = dict(TL.base_case(TL.WASH))
        case.update(h_rest=h_rest(state), t_air=t_air, dt_brain=0.0, h_zone=0.0)
        A0, rhs0, X, Y, solid, _ = TH.assemble(case)
        rhs1 = TH.assemble(dict(case, dt_brain=1.0))[1]
        if Zone._gz is None:                            # the zone's two faces per unit h, W/K per W/(m2 K), a cell
            Zone._gz = TH.assemble(dict(case, h_zone=1.0))[0].diagonal() - A0.diagonal()
        gz = Zone._gz
        self.n = n = A0.shape[0]
        self.zi = zi = np.nonzero(gz > 1e-12)[0]
        m = len(zi)
        g_board = gz[zi] * g_in
        g_out = gz[zi] * H_OUT[state]
        B = sparse.coo_matrix((g_board, (zi, np.arange(m))), shape=(n, m))
        top = sparse.hstack([A0 + sparse.diags(np.bincount(zi, g_board, n)), -B])
        bot = sparse.hstack([-B.T, sparse.diags(g_board + g_out)])
        self.M = sparse.vstack([top, bot]).tocsc()
        self.rhs0 = np.concatenate([rhs0, g_out * t_air])            # the body at the air's temperature
        self.rhs_body = np.concatenate([rhs1 - rhs0, np.zeros(m)])   # per C of the body over the air
        cap_b = np.where(solid.ravel(), C_BOARD * c_scale * TH.D * TH.D, 1e-9)
        self.cap = np.concatenate([cap_b, gz[zi] * C_SHELL])
        self.g_in = g_in

    def h_zone(self):
        return 1.0 / (1.0 / self.g_in + 1.0 / H_OUT[self.state])

    def rhs(self, dt_body):
        return self.rhs0 + dt_body * self.rhs_body

    def shell(self, Tb):
        """The cover nodes' steady temperature behind a board field."""
        ho = H_OUT[self.state]
        return (self.g_in * Tb[self.zi] + ho * self.t_air) / (self.g_in + ho)


def heater_vectors(el, n_ext, n):
    lay = TL.Layout(el, [])
    G = lay.ngroups()
    QR, QQ = np.zeros((G, n_ext)), np.zeros((G, n_ext))
    for kind, rot, I, J, g in lay.el:
        v = TL.patch_vector(TL.KMAP[(kind, rot)], I, J)
        if kind == "R":
            QR[g, :n] += v / TL.N_R
        else:
            QQ[g, :n] += v
    return QR, QQ


def obs_points():
    """{name: [cell index]}: thermal_timing's timing parts and level points, each read at its cell."""
    P = TT.parts()
    pts = {name: [tuple(TH.PLACE[r][:2]) for r in refs] for name, refs in P.items()}
    LP = TT.level_points()
    out = {}
    for src, pre in ((pts, ""), (LP, "level ")):
        for name, pp in src.items():
            out[pre + name] = [int(np.argmin(np.abs(TL.XS - by))) * TL.NYM + int(np.argmin(np.abs(TL.YS - bx)))
                               for bx, by in pp]
    return P, LP, out


def controller(kp, ki, rate, pmax, ptotal):
    """firmware/src/heater.c heater_step(), in W: (state) -> step(e, dt) -> P."""
    st = dict(integ=None, out=None)

    def step(e, dt):
        u = kp * e + st["integ"]
        want = np.clip(u, 0.0, pmax)
        if want.sum() > ptotal and want.sum() > 0:
            want = want * ptotal / want.sum()
        p = np.clip(want, st["out"] - rate * dt, st["out"] + rate * dt)
        held_high = (p < u - 1e-6) & (e > 0)
        held_low = (p > u + 1e-6) & (e < 0)
        free = ~(held_high | held_low)
        st["integ"] = np.where(free, np.clip(st["integ"] + ki * e * dt, 0.0, pmax), st["integ"])
        st["out"] = p
        return p
    return st, step


def run_step(el, nodes, tset, g_in, before, after, t_air, t_end, dt, cap_total, c_scale, kp, ki, rate, every=2.0):
    """One step of the outside state at t = 0, from the loops' steady state in `before`.  Returns the record."""
    split = "current"
    cold = before == "off"                                 # warm-up: the ground state with the heaters off
    before = "ground" if cold else before
    hz0 = 1.0 / (1.0 / g_in + 1.0 / H_OUT[before])
    hz1 = 1.0 / (1.0 / g_in + 1.0 / H_OUT[after])
    var0 = {TL.WASH: dict(h_zone=hz0, h_rest=h_rest(before), t_air=t_air, dt_brain=DT_BODY[before])}
    var1 = {TL.WASH: dict(h_zone=hz1, h_rest=h_rest(after), t_air=t_air, dt_brain=DT_BODY[after])}
    r0 = TL.direct(el, nodes, tset, split, variant=var0, cases=(TL.WASH,))[TL.WASH]
    r1 = TL.direct(el, nodes, tset, split, variant=var1, cases=(TL.WASH,))[TL.WASH]
    P0, P1 = np.array(r0["P"], float), np.array(r1["P"], float)
    ptot = cap_total if cap_total is not None else TL.P_TOTAL_MAX
    capped = False
    if cap_total is not None:                              # the end state under the firmware's total cap
        for r, var in ((r0, var0), (r1, var1)):
            if np.sum(r["P"]) > cap_total + 1e-9:
                T, Pc, _ = TT.capped(el, nodes, tset, split, var, TL.WASH, cap_total)
                r["T"], r["P"] = T, Pc
                capped = True
        P0, P1 = np.array(r0["P"], float), np.array(r1["P"], float)
    z0 = Zone(g_in, before, t_air, c_scale)
    z1 = Zone(g_in, after, t_air, c_scale)
    n, n_ext = z1.n, z1.M.shape[0]
    QR, QQ = heater_vectors(el, n_ext, n)
    W = TL.obs_matrix(nodes).tocsr()[TL.NO:]                # the loop sensors
    P, LP, pts = obs_points()
    names = list(pts)
    if cold:                                               # no heater power, the parts' own heat only
        P0 = np.zeros_like(P0)
        r0 = dict(r0, T=r0["plate"].T0.copy(), held=[])
    T = np.concatenate([r0["T"], z0.shell(r0["T"])])
    Tend = r1["T"]
    lu = spla.splu((sparse.diags(z1.cap / dt) + z1.M).tocsc())
    st, ctl = controller(kp * 1e-3, ki * 1e-3, rate * 1e-3, TL.P_GROUP_MAX, ptot)
    st["integ"], st["out"] = P0.copy(), P0.copy()
    body = float(DT_BODY[before])
    nstep = int(round(t_end / dt))
    keep = max(1, int(round(every / dt)))
    ts, Ps, sens, obs = [], [], [], []

    def read(Tv):
        return np.array([np.mean(Tv[pts[k]]) for k in names])
    for k in range(nstep + 1):
        t = k * dt
        s = W @ T[:n]
        if k % keep == 0:
            ts.append(t); Ps.append(st["out"].copy()); sens.append(s); obs.append(read(T))
        p = ctl(tset - s, dt)
        fr, fq, _, _ = TL.shares(p, split)
        body += (DT_BODY[after] - body) * (1.0 - math.exp(-dt / TAU_BODY))
        T = lu.solve(z1.cap / dt * T + z1.rhs(body) + fr @ QR + fq @ QQ)
    ts, Ps, sens, obs = np.array(ts), np.array(Ps), np.array(sens), np.array(obs)
    end = read(Tend)
    start = obs[0]
    # each path's distance from where it ends: sum |coef| |mean over its parts of (T(t) - T(end))|
    recs = []
    paths = [(pid, lb, terms, "ps", TT.TEMPCO, "") for pid, lb, _, terms in TT.paths(P)] + \
            [(pid, lb, terms, "dB", None, "level ") for pid, lb, _, terms in TT.level_paths(LP)]
    for pid, lb, terms, unit, table, pre in paths:
        dev = np.zeros(len(ts)); step_total = 0.0
        for tname, key, ns in terms:
            c = abs(table[key][0]) if table else abs(TT.level_coef(key)[0])
            idx = [names.index(pre + nm) for nm in ns]
            if tname == "swing less its thermometer":      # Lc: the flip-flop's change less its thermometer's
                d = obs[:, idx] - end[idx]
                dev += c * np.abs(d[:, 0] - d[:, 1])
                step_total += c * abs(float((end[idx[0]] - start[idx[0]]) - (end[idx[1]] - start[idx[1]])))
                continue
            dev += c * np.abs((obs[:, idx] - end[idx]).mean(1))
            step_total += c * abs(float((end[idx] - start[idx]).mean()))
        th = THRESH_PS if unit == "ps" else THRESH_DB
        settle = []
        for x in th:
            over = np.nonzero(dev > x)[0]
            settle.append(0.0 if len(over) == 0 else (None if over[-1] == len(ts) - 1 else float(ts[over[-1] + 1])))
        recs.append(dict(path=pid, label=lb, unit=unit, step=step_total, peak=float(dev.max()),
                         t_peak=float(ts[int(dev.argmax())]), thresholds=list(th), settle_s=settle,
                         final_dev=float(dev[-1]), trace=dev))
    return dict(before="heaters off" if cold else before, after=after, t_air=t_air, h_zone=(hz0, hz1), P0=P0, P1=P1,
                capped=capped,
                t=ts, P=Ps, sens=sens, paths=recs, names=names, obs=obs, obs_end=end,
                held=(sorted(r0["held"]), sorted(r1["held"])))


def worst_by_path(recs):
    out = {}
    for r in recs:
        k = r["path"]

        def key(x):
            return max((1e9 if s is None else s) for s in x["settle_s"]), x["peak"]
        if k not in out or key(r) > key(out[k]):
            out[k] = r
    return out


def report(res, tset):
    print("\n== step %s -> %s, air %g C: zone h %.2f -> %.2f; heaters %s -> %s W (total %.2f -> %.2f)%s" % (
        res["before"], res["after"], res["t_air"], res["h_zone"][0], res["h_zone"][1],
        np.array2string(res["P0"], precision=2), np.array2string(res["P1"], precision=2), res["P0"].sum(),
        res["P1"].sum(), "; the total cap binds" if res["capped"] else ""))
    if res["held"][0] or res["held"][1]:
        print("   loops held at a limit: before %s, after %s" % ([k + 1 for k in res["held"][0]],
                                                                [k + 1 for k in res["held"][1]]))
    e = res["sens"] - tset
    t = res["t"]
    out_band = np.nonzero(np.abs(e).max(1) > 0.2)[0]
    print("   loop sensors: worst error %.2f C at %.0f s; all four within 0.2 C from %s s; heaters' total peaks at "
          "%.2f W" % (np.abs(e).max(), t[int(np.abs(e).max(1).argmax())],
                      "0" if len(out_band) == 0 else ("%.0f" % t[min(out_band[-1] + 1, len(t) - 1)]),
                      res["P"].sum(1).max()))
    w = worst_by_path(res["paths"])
    print("   %-5s %-40s %9s %9s %7s   settles within (s after the step)" % ("path", "worst of", "end-start", "peak",
                                                                           "at s"))
    for pid in ("P1", "P2f", "P2", "P3", "P4", "L", "Lc", "Ls", "LM"):
        if pid not in w:
            continue
        r = w[pid]
        fmt = "%.2f" if r["unit"] == "ps" else "%.4f"
        cells = ", ".join("%s %s: %s" % (("%g" % x) if r["unit"] == "ps" else ("%.5f" % x), r["unit"],
                                         "never in %.0f s" % t[-1] if s is None else "%.0f" % s)
                          for x, s in zip(r["thresholds"], r["settle_s"]))
        print("   %-5s %-40s %9s %9s %7.0f   %s" % (pid, r["label"][:40], fmt % r["step"], fmt % r["peak"],
                                                    r["t_peak"], cells))
    return w


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--show", default="placed", help="a layout file, or 'placed'")
    ap.add_argument("--which", type=int, default=0)
    ap.add_argument("--tset", type=float, default=65.0)
    ap.add_argument("--zone-h", type=float, help="the cover's flight h over the zone (default thermal.H_ZONE_FLIGHT)")
    ap.add_argument("--cap-total", type=float, help="the heaters' total cap, W (the firmware's)")
    ap.add_argument("--air", default="0,40", help="air temperatures, C")
    ap.add_argument("--steps", default="takeoff,transit,hover")
    ap.add_argument("--t-end", type=float, default=1500.0)
    ap.add_argument("--dt", type=float, default=0.5)
    ap.add_argument("--c-scale", type=float, default=1.0, help="the board's heat capacity, times C_BOARD")
    ap.add_argument("--transit-factor", type=float, default=1.3)
    ap.add_argument("--json")
    ap.add_argument("--csv", help="a directory for each step's trajectories (t, heaters, sensors, the paths)")
    a = ap.parse_args()
    H_OUT["transit"] = TH.H_OUT_FLIGHT * a.transit_factor
    TT.LEVEL = True
    if a.show == "placed":
        el = TL.placed_elems()
        ng = 1 + max(e[4] for e in el)
        snap_y = getattr(TL, "snap_y", TL.snap)
        nodes = [(snap_y(TH.PLACE[r][1]), TL.snap(TH.PLACE[r][0])) for r in TL.SENSOR_REFS[:ng]]
    else:
        d = json.load(open(a.show))
        lay, nodes = TL.layout_from_dict(d["layouts"][a.which])
        el = lay.el
    hz = a.zone_h or TH.H_ZONE_FLIGHT
    g_in = 1.0 / (1.0 / hz - 1.0 / TH.H_OUT_FLIGHT)
    kp, ki, rate, _ = gains()
    print("transient: %s, zone h %.2f in flight (the cover's inner path %.2f W/m2 K), board %.1f kJ/m2 K, cover %.1f "
          "kJ/m2 K a face, dt %.2f s; gains Kp %s mW/C, Ki %s mW/(C s), %g mW/s" % (
              a.show, hz, g_in, C_BOARD * a.c_scale / 1e3, C_SHELL / 1e3, a.dt, kp, ki, rate))
    out = []
    for air in (float(v) for v in a.air.split(",")):
        for sname in a.steps.split(","):
            before, after = STEPS[sname]
            res = run_step(el, nodes, a.tset, g_in, before, after, air, a.t_end, a.dt, a.cap_total, a.c_scale,
                           kp, ki, rate)
            w = report(res, a.tset)
            if a.csv:
                os.makedirs(a.csv, exist_ok=True)
                cols = ["t_s"] + ["P%d_W" % (k + 1) for k in range(res["P"].shape[1])] + \
                       ["sensor%d_C" % (k + 1) for k in range(res["sens"].shape[1])] + \
                       ["%s %s (%s)" % (r["path"], r["label"].replace(",", ";"), r["unit"]) for r in w.values()]
                M = np.column_stack([res["t"], res["P"], res["sens"]] + [r["trace"] for r in w.values()])
                np.savetxt(os.path.join(a.csv, "%s_air%g.csv" % (sname, air)), M[::5], delimiter=",", fmt="%.5g",
                           header=",".join(cols), comments="")
            out.append(dict(step=sname, before=before, after=after, t_air=air, h_zone=res["h_zone"],
                            P0=res["P0"].tolist(), P1=res["P1"].tolist(), capped=res["capped"],
                            sensor_worst_c=float(np.abs(res["sens"] - a.tset).max()),
                            p_total_peak_w=float(res["P"].sum(1).max()),
                            paths={k: {kk: vv for kk, vv in r.items() if kk != "trace"} for k, r in w.items()}))
    if a.json:
        os.makedirs(os.path.dirname(os.path.abspath(a.json)), exist_ok=True)
        json.dump(dict(board=TT.board(), layout=a.show, zone_h=hz, g_in=g_in, c_board=C_BOARD * a.c_scale,
                       c_shell=C_SHELL, h_out=H_OUT, tau_body_s=TAU_BODY, dt=a.dt, t_end=a.t_end,
                       gains=dict(kp=kp.tolist(), ki=ki.tolist(), rate=rate), steps=out),
                  open(a.json, "w"), indent=1, default=float)
        print("wrote", a.json)


if __name__ == "__main__":
    main()
