#!/usr/bin/env python3
"""The FPGA's junction with the digital half in still air: a plate of 1 mm cells, computed, nothing measured.

    python3 sim/thermal_fpga_still_air.py

sim/thermal.py models the heated zone.  Nothing modelled the digital half beside it, and a reviewer estimated that the commercial
FPGA passes its 85 C at about 30 C in the room (2026-12-24).  This is a second estimate.  The parts' watts are sim/thermal.py's PART_SPECS (typical), the
places are hardware/placement.json's; the copper counts as one sheet (kt); the zone is held at its 65 C, or left cold; the junction
is the board under the FPGA plus 10.6 C/W (junction to board, Lattice TN-02044).
"""
import json, os
import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as sl
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLACE = json.load(open(os.path.join(ROOT, "hardware", "placement.json")))["place"]
WATTS = dict(U1001=1.5, U1002=.15, U1101=.5, U1202=.3, U1303=.7, L1301=.3, U1313=.3, L1304=.1, U1305=.45, L1302=.15, U1306=.1,
             L1303=.05, U1307=.49, U1308=.05, U1419=.37, U106=.35)
REST = 1.08                              # the monitors, shunts and small regulators, spread like the rest
THETA_JB = 10.6
NX, NY, TOP = 80, 236, -80.0             # the board, and the y of its top edge
ZONE = (95, 200)                         # rows of the heated zone
kt0 = 390 * 0.11e-3                      # W/K a square: 0.11 mm of copper in eight layers


def junction(room, kt=kt0, h=11.0, scale=1.0, zone=True):
    q = np.zeros((NY, NX))
    for r, w in WATTS.items():
        x, y = PLACE[r][0], PLACE[r][1] - TOP
        a = 8 if r == "U1001" else 3
        x0, x1, y0, y1 = int(max(0, x - a)), int(min(NX, x + a)), int(max(0, y - a)), int(min(NY, y + a))
        q[y0:y1, x0:x1] += w * scale * REST / ((x1 - x0) * (y1 - y0))
    n = NX * NY
    idx = np.arange(n).reshape(NY, NX)
    g, t_out = np.full((NY, NX), 2 * h * 1e-6), np.full((NY, NX), float(room))
    if zone:
        g[ZONE[0]:ZONE[1]], t_out[ZONE[0]:ZONE[1]] = 1e3, 65.0
    else:
        g[ZONE[0]:ZONE[1]] *= .35                                     # under the cover's foam
    diag, i, j, v = g.ravel().copy(), [], [], []
    for a, c in ((idx[:, :-1], idx[:, 1:]), (idx[:-1], idx[1:])):
        a, c = a.ravel(), c.ravel()
        i += [a, c]; j += [c, a]; v += [np.full(a.size, -kt)] * 2
        np.add.at(diag, a, kt); np.add.at(diag, c, kt)
    m = sp.csr_matrix((np.concatenate(v + [diag]), (np.concatenate(i + [np.arange(n)]), np.concatenate(j + [np.arange(n)]))), shape=(n, n))
    t = sl.spsolve(m, q.ravel() + (g * t_out).ravel()).reshape(NY, NX)
    out = g * (t - t_out)
    assert abs(out.sum() - q.sum()) < 1e-6 * max(1.0, abs(out).sum()), "the plate does not balance"
    f = t[int(PLACE["U1001"][1] - TOP), int(PLACE["U1001"][0])]
    return t[:90].mean(), f, f + WATTS["U1001"] * REST * scale * THETA_JB


if __name__ == "__main__":
    print("%-58s %9s %9s %9s" % ("", "half (C)", "board (C)", "junction"))
    for name, kw in (("25 C room, still air (11 W/m2 K a side), typical loads", dict(room=25)), ("  9 W/m2 K", dict(room=25, h=9)),
                     ("  13 W/m2 K", dict(room=25, h=13)), ("  a quarter less copper", dict(room=25, kt=kt0 * .75)),
                     ("  loads up by 35 %", dict(room=25, scale=1.35)), ("  heaters off", dict(room=25, zone=False)),
                     ("  a fan (35 W/m2 K a side)", dict(room=25, h=35)), ("35 C room, still air", dict(room=35)),
                     ("-10 C air in flight (35 W/m2 K a side)", dict(room=-10, h=35))):
        print("%-58s %9.0f %9.0f %9.0f" % ((name,) + junction(**kw)))
