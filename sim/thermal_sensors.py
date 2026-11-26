#!/usr/bin/env python3
"""Where the three loops' sensors should go: sim/thermal.py's field solved once per case (no heat, then each heater
group alone at 1 W), then every choice of three sensor spots from CANDIDATES tried at once.  A choice is good when
no group ever needs negative power and the critical parts move least between the lab (cover on) and flight (cover on).

    python3 sim/thermal_sensors.py [--tset 65]
"""
import argparse, itertools, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import thermal as TH

# candidate spots in thermal.py's frame (x along the board from the connector end, y across): where a TMP117 fits
CANDIDATES = {
    "FF A": (30.5, 11.5), "FF B": (30.5, 40.5), "fanout": (35.0, 21.0), "PLL": (47.0, 19.0),
    "filter A edge": (52.0, 9.5), "filter B edge": (52.0, 40.5), "filter A in": (50.0, 14.0),
    "att A": (66.0, 12.0), "att B": (66.0, 38.0), "ref": (66.0, 25.0), "mid": (58.0, 25.0),
}


def fields(case):
    X, Y, T0, solid = TH.solve(case, 0.0, [0, 0, 0])
    resp = []
    for k in range(3):
        g = [0, 0, 0]; g[k] = 1.0
        resp.append(TH.solve(case, 0.0, g)[2] - T0)
    return X, Y, T0, resp


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tset", type=float, default=TH.T_SET)
    a = ap.parse_args()
    cases = ["lab, still air, cover", "flight, prop wash, cover", "flight, hot day, cover"]
    F = {c: fields(TH.CASES[c]) for c in cases}
    crit = [(n, px, py) for n, px, py, w, c in TH.PARTS if c]
    names = list(CANDIDATES)
    rows = []
    for trio in itertools.permutations(names, 3):
        sens = [CANDIDATES[n] for n in trio]
        ok, temps, watts = True, {}, {}
        for c in cases:
            X, Y, T0, resp = F[c]
            M = np.array([[TH.at(X, Y, resp[k], *s) for k in range(3)] for s in sens])
            b = np.array([a.tset - TH.at(X, Y, T0, *s) for s in sens])
            try:
                p = np.linalg.solve(M, b)
            except np.linalg.LinAlgError:
                ok = False; break
            if (p < -0.05).any():
                ok = False; break
            T = T0 + sum(pk * rk for pk, rk in zip(p, resp))
            temps[c] = np.array([TH.at(X, Y, T, px, py) for _, px, py in crit])
            watts[c] = p
        if not ok:
            continue
        d = temps["flight, prop wash, cover"] - temps["lab, still air, cover"]
        dh = temps["flight, hot day, cover"] - temps["lab, still air, cover"]
        worst = max(np.abs(d).max(), np.abs(dh).max())
        rows.append((worst, trio, d, dh, watts["flight, prop wash, cover"]))
    rows.sort(key=lambda r: r[0])
    print("set point %.0f C; %d sensor choices with no group ever negative, best first:" % (a.tset, len(rows)))
    print("parts: " + ", ".join(n for n, _, _ in crit))
    for worst, trio, d, dh, w in rows[:8]:
        print("  worst %.2f C  groups 1/2/3 sensors at %-14s %-14s %-14s  flight-lab %s  W %s"
              % (worst, trio[0], trio[1], trio[2], np.array2string(d, precision=1), np.array2string(w, precision=2)))


if __name__ == "__main__":
    main()
