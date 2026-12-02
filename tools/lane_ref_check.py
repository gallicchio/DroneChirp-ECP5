#!/usr/bin/env python3
"""lane_ref_check.py DUMP.json [LANES.json] [--list] - do the In4 rail polygons and tracks cut an In5 lane's reference?
(ECP5 layout agent 12's rails helper, 2026-12-01; the coordinator: "the In4 polygons must stay clear of the In5 lanes:
a lane's reference must not be cut".)  In5 lies between In4 (the split plane: GND fill and the rails' polygons) and
In6 (GND).  Each In5 track of a lane's net is sampled every 0.25 mm; at each sample the In4 copper under the track and
GAP mm (0.5) either side of it, across the track, is classed "rail" (inside a rail's In4 zone outline or within its
In4 track's half-width) or "ground" (anything else; the In4 GND fill).  A sample where the classes differ is a cut
reference; a sample wholly over a rail is "over a rail" (a reference of another net, reported, not a cut).
DUMP.json: tools/in4_dump.py's (placement frame).  LANES.json: default gen/lanes.json beside this tools/."""
import json, math, os, sys
GAP = 0.5
a = [x for x in sys.argv[1:] if not x.startswith("--")]
d = json.load(open(a[0]))
lanes = json.load(open(a[1] if len(a) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "gen", "lanes.json")))
short = lambda n: n.split("/")[-1]
lane_nets = {}
for l in lanes["lanes"]:
    for n in (l["pair"] if "pair" in l else [l["net"]]):
        lane_nets[short(n)] = l["name"]
def inside(x, y, pts):
    c = False
    n = len(pts)
    for i in range(n):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % n]
        if (y0 > y) != (y1 > y) and x < x0 + (y - y0) * (x1 - x0) / (y1 - y0):
            c = not c
    return c
def seg_d(px, py, x0, y0, x1, y1):
    dx, dy = x1 - x0, y1 - y0
    L = dx * dx + dy * dy
    t = 0.0 if L == 0 else max(0.0, min(1.0, ((px - x0) * dx + (py - y0) * dy) / L))
    return math.hypot(px - x0 - t * dx, py - y0 - t * dy)
polys = [(short(z["net"]), z["pts"]) for z in d["zones"] if z["layer"] == "In4.Cu" and short(z["net"]) != "GND" and z["net"]]
trk = [(short(s[6]), s[1:5], s[5] / 2) for s in d["segs"] if s[0] == "In4.Cu" and short(s[6]) != "GND"]
def rail_at(x, y):
    for n, pts in polys:
        if inside(x, y, pts):
            return n
    for n, (x0, y0, x1, y1), hw in trk:
        if seg_d(x, y, x0, y0, x1, y1) <= hw:
            return n
    return None
rows = {}
for s in d["segs"]:
    if s[0] != "In5.Cu" or short(s[6]) not in lane_nets:
        continue
    L, x0, y0, x1, y1, w, net = s
    ln = math.hypot(x1 - x0, y1 - y0)
    if ln < 1e-6:
        continue
    ux, uy = (x1 - x0) / ln, (y1 - y0) / ln
    nx, ny = -uy, ux
    k = max(1, int(ln / 0.25))
    r = rows.setdefault(lane_nets[short(net)], {"mm": 0.0, "cut": 0, "over": 0, "n": 0, "where": [], "rails": set()})
    r["mm"] += ln
    for i in range(k + 1):
        x, y = x0 + (x1 - x0) * i / k, y0 + (y1 - y0) * i / k
        off = w / 2 + GAP
        cls = [rail_at(x + nx * o, y + ny * o) for o in (-off, 0.0, off)]
        r["n"] += 1
        if len(set(cls)) > 1:
            r["cut"] += 1
            r["rails"].update(c for c in cls if c)
            if len(r["where"]) < 6:
                r["where"].append("(%.1f, %.1f)" % (x, y))
        elif cls[0]:
            r["over"] += 1
            r["rails"].add(cls[0])
cut = sum(r["cut"] for r in rows.values())
print("In5 lanes: %d with In5 copper, %.1f mm; reference cut by an In4 rail edge at %d of %d samples (0.25 mm); over a rail "
      "at %d" % (len(rows), sum(r["mm"] for r in rows.values()), cut, sum(r["n"] for r in rows.values()),
                 sum(r["over"] for r in rows.values())))
for name, r in sorted(rows.items()):
    if r["cut"] or r["over"] or "--list" in sys.argv:
        print("   %-10s In5 %.1f mm: cut %d, over a rail %d (%s) %s" % (name, r["mm"], r["cut"], r["over"],
                                                                    " ".join(sorted(r["rails"])), " ".join(r["where"])))
