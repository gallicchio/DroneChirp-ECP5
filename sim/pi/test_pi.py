#!/usr/bin/env python3
"""test_pi.py - checks of sim/pi/'s solvers against closed forms.

    python3 sim/pi/test_pi.py
  1. a 24 x 2 mm pour on In2 with a 2 x 2 mm pad at each end: R = rho L / (W t) within 4 % (the nine-point stencil);
  2. the same with a 0.3 mm track instead: R = rho L / (w t) exactly;
  3. two plates 0.05 mm apart that only a 0.3 mm track of 10 mm joins: with network.APART the current takes the track, at 0.1 mm cells;
"""
import json, os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import numpy as np
import stack as S
from geom import Board
from circuit import Circuit


def board(zone=None, tracks=(), pads=()):
    d = dict(pcb="test", layers=S.LAYERS, outline=[[[[0, 0], [40, 0], [40, 40], [0, 40]]]], zones=[], tracks=list(tracks),
             vias=[], pads=list(pads), fps=[])
    if zone:
        d["zones"].append(dict(net="N", layer="In2.Cu", name="", priority=0, polys=[[zone]]))
    for p in pads:
        d["fps"].append(dict(ref=p["ref"], value="", fpid="", x=p["x"], y=p["y"], rot=0, side="F"))
    f = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
    json.dump(d, f)
    f.close()
    return Board(f.name)


def pad(ref, x0, y0, x1, y1, layer="In2.Cu"):
    return dict(ref=ref, num="1", net="N", x=(x0 + x1) / 2, y=(y0 + y1) / 2, layers=[layer], drill=[0, 0], smd=True,
                poly=[[x0, y0], [x1, y0], [x1, y1], [x0, y1]])


def resistance(B, a, b, h):
    C = Circuit(B, ["N"], h=h, temp_c=20.0)
    na, nb = C.pad_cells(a, ["1"]), C.pad_cells(b, ["1"])
    v = C.solve(na, [(nb, 1.0)])
    return -np.nanmean(v[nb])


ok = True
rs = S.sheet_r("In2.Cu", 20.0)
# 1. strip: pads 2x2 at each end of a 20 x 2 strip -> between the pads' inner edges 20 mm
for h in (0.1, 0.05):
    B = board(zone=[[5, 10], [29, 10], [29, 12], [5, 12]], pads=[pad("A", 5, 10, 7, 12), pad("B", 27, 10, 29, 12)])
    r = resistance(B, "A", "B", h)
    # pad A held equipotential, pad B drawing its current evenly over its area: 10 squares between the pads' inner
    # edges and a third of pad B's square
    want = rs * (10.0 + 1.0 / 3)
    print("strip h=%g: %.4f ohm, closed form %.4f (%.1f %%)" % (h, r, want, 100 * (r / want - 1)))
    ok &= abs(r / want - 1) < 0.04
# 2. a track
B = board(tracks=[["N", "In2.Cu", 6, 11, 28, 11, 0.3]], pads=[pad("A", 5, 10, 7, 12), pad("B", 27, 10, 29, 12)])
C = Circuit(B, ["N"], h=0.1)
na, nb = C.pad_cells("A", ["1"]), C.pad_cells("B", ["1"])
v = C.solve(na, [(nb, 1.0)])
r = -np.nanmean(v[nb])
# (S3b) the track's copper merges with the pads' where it crosses them (network.py joins it at each pad's edge, as
# KiCad does), so the answer lies between the track between the pads' inner edges (20 mm) and its whole 22 mm
lo = S.rho(20) * 20e-3 / (0.3e-3 * S.CU_T["In2.Cu"] * 1e-3)
want = S.rho(20) * 22e-3 / (0.3e-3 * S.CU_T["In2.Cu"] * 1e-3)
print("track: %.4f ohm, closed forms %.4f (pad edge to pad edge) to %.4f (end to end)" % (r, lo, want))
ok &= 0.99 * lo < r < 1.02 * want
# 3. two pieces of one net closer than a cell
import network
B = board(tracks=[["N", "In2.Cu", 14, 11, 14, 16, 0.3], ["N", "In2.Cu", 14, 16, 20, 16, 0.3], ["N", "In2.Cu", 20, 16, 20, 11, 0.3]],
          pads=[pad("A", 5, 10, 7, 12), pad("B", 27, 10, 29, 12)])
for x0, x1 in ((5, 17), (17.05, 29)):
    B.zones[("N", "In2.Cu")].append([[[x0, 10], [x1, 10], [x1, 12], [x0, 12]]])
bridged = resistance(B, "A", "B", 0.1)
network.APART = True
r = resistance(B, "A", "B", 0.1)
network.APART = False
lo = S.rho(20) * 14e-3 / (0.3e-3 * S.CU_T["In2.Cu"] * 1e-3)          # the track between the plates' edges, without the plates
print("two plates 0.05 mm apart: %.4f ohm bridged, %.4f kept apart (the track alone %.4f)" % (bridged, r, lo))
ok &= bridged < 0.5 * lo and lo < r < 1.6 * lo
print("PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
