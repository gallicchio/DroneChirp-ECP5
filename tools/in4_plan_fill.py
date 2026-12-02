#!/usr/bin/env python3
"""in4_plan_fill.py DRAFT.json DUMP.json OUT.json - finish a hand-drawn In4 plan (Layout agent 11's long-nets and rails
helper, 2026-12-01; gen/railplan.py reads the result as gen/in4_plan.json).

DRAFT.json holds the polygons as drawn: {"polys": [{"name", "rail", "pts", optional "layer", "priority"}], "spines":
[...]}.  DUMP.json is tools/in4_dump.py's dump of a placed or planned board on the placement the polygons were drawn
for.  For each polygon this writes "reach", every pad of its rail whose centre lies inside it (the pads it must hold),
and "anchors", up to four of them spread over it with their coordinates (the parts that key it to the placement).  It
prints each rail's pads in the zone that no polygon holds (they are the rail pass's to join), any pad of another rail
inside a polygon (its via will be a hole in the plane there), and any two polygons nearer than GAP mm.

A polygon is edited by hand in OUT.json afterwards; run this again on the edited file to refresh reach and anchors.
"""
import json, math, sys

GAP = 0.25
ZONE_Y = 27.0


def inside(x, y, pts):
    c = False
    n = len(pts)
    for i in range(n):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % n]
        if (y0 > y) != (y1 > y) and x < x0 + (y - y0) * (x1 - x0) / (y1 - y0):
            c = not c
    return c


def seg_d(p, a, b):
    ax, ay = b[0] - a[0], b[1] - a[1]
    n = ax * ax + ay * ay
    t = 0.0 if n == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * ax + (p[1] - a[1]) * ay) / n))
    return math.hypot(p[0] - a[0] - t * ax, p[1] - a[1] - t * ay)


def edge_d(p, pts):
    return min(seg_d(p, pts[i], pts[(i + 1) % len(pts)]) for i in range(len(pts)))


def poly_gap(a, b):
    if any(inside(q[0], q[1], b) for q in a) or any(inside(q[0], q[1], a) for q in b):
        return 0.0
    return min(min(edge_d(q, b) for q in a), min(edge_d(q, a) for q in b))


def main():
    draft, dump, out = sys.argv[1:4]
    d = json.load(open(draft))
    pads = json.load(open(dump))["pads"]
    short = lambda n: n.split("/")[-1]
    rails = {p["rail"] for p in d["polys"]}
    held = set()
    for p in d["polys"]:
        pts = p["pts"]
        mine, other = [], []
        for ref, num, x, y, net, side, w, h, pt, pf, val, pth in pads:
            if not inside(x, y, pts):
                continue
            if short(net) == p["rail"]:
                mine.append((ref, num, x, y))
            elif short(net).startswith("+") and short(net) in rails:
                other.append("%s.%s (%s)" % (ref, num, short(net)))
        mine.sort(key=lambda m: (m[3], m[2]))
        p["reach"] = ["%s.%s" % (m[0], m[1]) for m in mine]
        held.update(p["reach"])
        step = max(1, len(mine) // 4)
        p["anchors"] = [[m[0], m[1], m[2], m[3]] for m in mine[::step][:4]]
        thin = [m for m in mine if edge_d((m[2], m[3]), pts) < 0.6]
        print("%-10s %-10s %3d pads; %d within 0.6 mm of its edge%s%s" % (
            p.get("name", "?"), p["rail"], len(mine), len(thin),
            (": " + " ".join("%s.%s" % (m[0], m[1]) for m in thin)[:120]) if thin else "",
            ("; OTHER RAILS' PADS INSIDE: " + " ".join(other)[:200]) if other else ""))
    for r in sorted(rails):
        loose = sorted("%s.%s(%.0f,%.0f)" % (ref, num, x, y) for ref, num, x, y, net, side, w, h, pt, pf, val, pth in pads
                       if short(net) == r and y > ZONE_Y and "%s.%s" % (ref, num) not in held)
        print("%-10s in the zone and in no polygon: %d  %s" % (r, len(loose), " ".join(loose)[:300]))
    ps = d["polys"]
    for i in range(len(ps)):
        for j in range(i + 1, len(ps)):
            if ps[i]["rail"] == ps[j]["rail"]:
                continue
            g = poly_gap(ps[i]["pts"], ps[j]["pts"])
            if g < GAP:
                print("TOO CLOSE: %s and %s, %.2f mm" % (ps[i].get("name"), ps[j].get("name"), g))
    json.dump(d, open(out, "w"), indent=1)
    print("wrote", out)


if __name__ == "__main__":
    main()
