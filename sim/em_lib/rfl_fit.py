#!/usr/bin/env python3
"""rfl_fit.py - fit sim/rf_lines.py's corrections to the 2D field solves (lines.py's "rfl" cases: rectangular copper,
no mask, er 4.4 everywhere, quasi-static), and check the corrected module against every solve.

The corrections act on what does not depend on er: the line's impedance in vacuum Z_air (a factor) and its filling
factor q = (eeff - 1) / (er - 1) (a factor), each a quadratic in u = ln(w/h) and v = ln(s/h) (CPWG), a cubic in u
(microstrip), a quadratic in ln(w/h_near) (stripline) and in (u, ln(g/h)) for the pair's Zdiff.

    python sim/em_lib/rfl_fit.py fit        # prints the coefficient tables for rf_lines.py
    python sim/em_lib/rfl_fit.py check      # the corrected rf_lines against every solve
"""
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import lines  # noqa: E402

H = 0.2104
db = json.load(open(lines.OUT6))          # the six-layer library (P31: lines.OUT is per board)
rfl = {k: d for k, d in db.items() if d.get("tag") == "rfl" and "static" in d}


def basis2(u, v):
    return np.array([np.ones_like(u), u, v, u * u, u * v, v * v])


def basis1(u, n=3):
    return np.array([u ** k for k in range(n + 1)])


def data(kind):
    out = []
    for k, d in rfl.items():
        if d["kind"] != kind:
            continue
        st = d["static"]
        out.append((d["w"], d["s"], d.get("g"), st))
    return out


def fit():
    import rf_lines as R
    res = {}
    # CPWG (F over In1, coplanar ground at s)
    rows = [(w, s, st) for (w, s, g, st) in data("F") if s is not None]
    u = np.array([math.log(w / H) for w, s, st in rows])
    v = np.array([math.log(s / H) for w, s, st in rows])
    za_em = np.array([st["z"] * math.sqrt(st["eeff"]) for w, s, st in rows])
    q_em = np.array([(st["eeff"] - 1) / 3.4 for w, s, st in rows])
    za_cf, q_cf = [], []
    for w, s, st in rows:
        za, _ = R._cpwg_wadell(w, s, er=1.0)
        z4, e4 = R._cpwg_wadell(w, s, er=4.4)
        za_cf.append(za)
        q_cf.append((e4 - 1) / 3.4)
    # a table in (w, s), interpolated bilinearly in (ln w, ln s) by rf_lines: a quadratic left +-2 % in s
    ws = sorted(set(w for w, s, st in rows))
    ss = sorted(set(s for w, s, st in rows))
    tz = [[None] * len(ss) for _ in ws]
    tq = [[None] * len(ss) for _ in ws]
    for (w, s, st), a, b, c, d in zip(rows, za_em, za_cf, q_em, q_cf):
        tz[ws.index(w)][ss.index(s)] = round(math.log(a / b), 6)
        tq[ws.index(w)][ss.index(s)] = round(math.log(c / d), 6)
    res["cpwg"] = dict(w=ws, s=ss, z=tz, q=tq, n=len(rows))
    # microstrip
    rows = [(w, st) for (w, s, g, st) in data("F") if s is None]
    u = np.array([math.log(w / H) for w, st in rows])
    za_em = np.array([st["z"] * math.sqrt(st["eeff"]) for w, st in rows])
    q_em = np.array([(st["eeff"] - 1) / 3.4 for w, st in rows])
    za_cf = np.array([R._microstrip_hj(w, er=1.0)[0] for w, st in rows])
    q_cf = np.array([(R._microstrip_hj(w, er=4.4)[1] - 1) / 3.4 for w, st in rows])
    A = basis1(u).T
    res["microstrip"] = dict(z=np.linalg.lstsq(A, np.log(za_em / za_cf), rcond=None)[0].tolist(),
                             q=np.linalg.lstsq(A, np.log(q_em / q_cf), rcond=None)[0].tolist(), n=len(rows))
    # stripline on In2 (no coplanar ground)
    rows = [(w, st) for (w, s, g, st) in data("In2") if s is None]
    hn = R.STACK6["prepreg_mid"]
    u = np.array([math.log(w / hn) for w, st in rows])
    z_em = np.array([st["z"] for w, st in rows])
    z_cf = np.array([R._stripline_ipc(w, hn, R.STACK6["core"])[0] for w, st in rows])
    A = basis1(u, 2).T
    res["stripline"] = dict(z=np.linalg.lstsq(A, np.log(z_em / z_cf), rcond=None)[0].tolist(), n=len(rows))
    # edge-coupled pair, no pour
    rows = [(w, g, st) for (w, s, g, st) in data("pair")]
    if len(rows) < 8 and False:
        print(json.dumps(res, indent=1))
        return res
    u = np.array([math.log(w / H) for w, g, st in rows])
    v = np.array([math.log(g / H) for w, g, st in rows])
    z_em = np.array([st["zdiff"] for w, g, st in rows])
    z_cf = np.array([R._diff_wadell(w, g) for w, g, st in rows])
    A = basis2(u, v).T
    res["pair"] = dict(z=np.linalg.lstsq(A, np.log(z_em / z_cf), rcond=None)[0].tolist(), n=len(rows))
    print(json.dumps(res, indent=1))
    return res


def check():
    import importlib
    import rf_lines as R
    importlib.reload(R)
    worst = {}
    print("| geometry | 2D Z | rf_lines Z | err | 2D eeff | rf_lines eeff | err |")
    print("|---|---|---|---|---|---|---|")
    for k, d in sorted(rfl.items(), key=lambda kv: (kv[1]["kind"], kv[1]["w"], kv[1]["s"] or 9, kv[1].get("g") or 0)):
        st = d["static"]
        if d["kind"] == "F":
            if d["s"] is None:
                z, e = R.microstrip_z0(d["w"])
                kind = "microstrip"
            else:
                z, e = R.cpwg_z0(d["w"], d["s"])
                kind = "cpwg"
            ze, ee = st["z"], st["eeff"]
        elif d["kind"] == "In2":
            z, e = R.stripline_asym_z0(d["w"], R.STACK6["prepreg_mid"], R.STACK6["core"])
            ze, ee, kind = st["z"], 4.4, "stripline"
        else:
            z, e, kind = R.diff_z(d["w"], d["g"]), float("nan"), "pair"
            ze, ee = st["zdiff"], float("nan")
        ez, eq = 100 * (z / ze - 1), 100 * (e / ee - 1)
        worst[kind] = max(worst.get(kind, 0), abs(ez), 0 if math.isnan(eq) else abs(eq))
        print("| %s w %.3g s %s g %s | %.2f | %.2f | %+.2f %% | %.3f | %.3f | %+.2f %% |" % (
            d["kind"], d["w"], d["s"], d.get("g"), ze, z, ez, ee, e, eq))
    print("worst |error| by kind (%):", {k: round(v, 2) for k, v in worst.items()})


if __name__ == "__main__":
    {"fit": fit, "check": check}[sys.argv[1]]()
