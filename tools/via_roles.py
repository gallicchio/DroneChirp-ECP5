#!/usr/bin/env python3
"""via_roles.py DUMP.json [RAIL_PLAN.json] - the vias by role and size, for the via rule by role (docs/SIMULATION_PLAN.md
5, 2026-12-01: rail trunk layer changes 0.60/0.30, at most 1.0 A a 0.30 mm drill; rail and ground pad fan-outs and
ground stitches 0.45/0.25; the ball field 0.30/0.15).  (ECP5 layout agent 12's rails helper.)  A rail via is a trunk
via when a rail track 0.5 mm or wider ends on it; the ball field is the box of U1001's and U1505's pads grown 0.5 mm.
RAIL_PLAN.json (the build's <out>/rail_plan.json): its per-rail trunk report is printed too."""
import collections, json, math, sys
d = json.load(open(sys.argv[1]))
short = lambda n: n.split("/")[-1]
is_rail = lambda n: n.startswith("+") or "VBUS" in n or n.startswith("ISNS") or n.startswith("VIN")
fields = []
for ref in ("U1001", "U1505"):
    ps = [p for p in d["pads"] if p[0] == ref]
    if ps:
        fields.append((min(p[2] for p in ps) - 0.5, min(p[3] for p in ps) - 0.5, max(p[2] for p in ps) + 0.5, max(p[3] for p in ps) + 0.5))
wide_end = set()
for L, x0, y0, x1, y1, w, n in d["segs"]:
    if w >= 0.5 - 1e-9 and is_rail(short(n)):
        wide_end.add((round(x0, 2), round(y0, 2), short(n)))
        wide_end.add((round(x1, 2), round(y1, 2), short(n)))
c = collections.Counter()
for x, y, size, drill, net in d["vias"]:
    n = short(net)
    if any(b[0] <= x <= b[2] and b[1] <= y <= b[3] for b in fields):
        role = "ball field"
    elif n == "GND":
        role = "ground"
    elif is_rail(n):
        role = "rail trunk" if (round(x, 2), round(y, 2), n) in wide_end else "rail other"
    else:
        role = "signal"
    c[(role, "%.2f/%.2f" % (size, drill))] += 1
print("vias by role and size: " + "; ".join("%s %s: %d" % (r, s, k) for (r, s), k in sorted(c.items())))
if len(sys.argv) > 2:
    try:
        t = json.load(open(sys.argv[2])).get("trunks", {})
    except (OSError, ValueError):
        t = {}
    for rail, e in sorted(t.items()):
        print("   trunk %-14s %5.2f A: %2d changes, %d at 0.60/0.30, %d at 0.45/0.25, %d a change wanted, %d short" % (
            rail, e["amps"], e["changes"], e["vias_060"], e["vias_045"], e["need_per_change"], len(e["short"])))
