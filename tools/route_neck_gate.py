#!/usr/bin/env python3
"""route_neck_gate.py BOARD [--all] [--no-pours] -- (Pod agent 23f, 2026-12-18, E7: the pod's tools/rc3/neck_gate.py,
forked for the ECP5 under tools/route_*; the pod's version: 2026-12-17, the coordinator's order "fix_necks", after
C447.1's 0.064 mm neck on every finished board) narrow same-net joins (route_neck_lib.py; under 0.127 mm, or 0.1 mm
where an item meets a BGA_FANOUT rule area, as the "BGA fanout" rule holds connection_width): FAIL on any load-bearing
one between tracks, vias and pads (neck under 0.127 mm and the only join, or a loop short-cut over 0.5 mm along the
copper) that KiCad's own measure confirms (neck_lib.union_spots: the net's merged copper, as DRC's connection_width
sees it); those on zone fills, those the merged copper clears and the count of all narrow joins are information.  Exit 0 PASS, 1 FAIL, 2 a tool error.  KiCad's Python.
  --all       list the redundant narrow joins too
  --no-pours  leave out GND's and the + rails' zone fills (teardrops kept): faster, less exact on those nets"""
import math
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pcbnew                    # noqa: E402
import route_neck_lib as NL      # noqa: E402


def main(a):
    t0 = time.time()
    path = a[0]
    b = pcbnew.LoadBoard(path)
    NB, rows = NL.scan(b, pours="--no-pours" not in a)
    lb = [r for r in rows if r[2]]
    cache = {}
    fail, fills, unconf = [], [], []
    for r in lb:
        n, j = r[0], r[1]
        if j.A.kind == "fill" or j.B.kind == "fill":
            fills.append(r)
            continue
        if (n, j.layer) not in cache:
            cache[(n, j.layer)] = NL.union_spots(b, n, j.layer)
        p = ((j.ca[0] + j.cb[0]) / 2, (j.ca[1] + j.cb[1]) / 2)
        sp = [s for s in cache[(n, j.layer)] if math.dist(s[1], p) < 0.4 and s[0] < j.lim]   # (ECP5) under its limit
        (fail if sp else unconf).append((r, sp[0][0] if sp else None))
    print("route_neck_gate: %s" % path)
    for r, w in sorted(fail, key=lambda x: (x[0][2] != "ONLY JOIN", x[1])):
        print("  LOAD-BEARING (KiCad's measure %.4f mm) %s" % (w, NL.describe(NB, *r)))
    for r in fills:
        print("  info, on a zone fill: %s" % NL.describe(NB, *r))
    for r, w in unconf:
        print("  info, the merged copper is %.3f mm or more there: %s" % (r[1].lim, NL.describe(NB, *r)))
    if "--all" in a:
        for r in sorted((r for r in rows if not r[2]), key=lambda r: r[1].neck):
            print("  info " + NL.describe(NB, *r))
    only = sum(r[2] == "ONLY JOIN" for r, w in fail)
    v = "FAIL" if fail else "PASS"
    print("%s  necks: %d load-bearing narrow join(s) of tracks, vias and pads (under %.3f mm by KiCad's measure, %.3f "
          "where an item meets %s (%d such area(s)): %d the only join, %d a loop short-cut over %.1f mm) against 0; %d on "
          "zone fills and %d the merged copper clears (info); %d narrow joins in all; %.0f s" % (
              v, len(fail), NL.MIN_NECK, NL.BGA_NECK, NL.BGA_AREA, len(NB.bga), only, len(fail) - only, NL.LOOP_MM,
              len(fills), len(unconf), len(rows), time.time() - t0))
    return 1 if fail else 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except SystemExit:
        raise
    except Exception as e:                       # noqa: BLE001
        import traceback
        traceback.print_exc()
        print("ERROR route_neck_gate: %s" % e)
        sys.exit(2)
