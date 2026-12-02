#!/usr/bin/env python3
"""drain_pours.py DUMP.json - the heater pass devices' drain pours as thermal agent T2's pass of the frozen placement
assumes them (2026-12-01: each FET's drain pour 120 mm2 or more, 0.5 mm or more clear of supply copper, no supply pad
beside a drain pad).  (ECP5 layout agent 12's rails helper.)  DUMP.json: tools/in4_dump.py's.  For Q501-Q504: the
drain net (the tab's), its pours (layer, filled mm2), the nearest supply copper (a rail's pad, track or via, edge to
edge, on the pour's layer, within the pour's outline grown 2 mm) and the nearest supply pad to a drain pad."""
import json, math, sys
d = json.load(open(sys.argv[1]))
short = lambda n: n.split("/")[-1]
is_rail = lambda n: n.startswith("+") or "VBUS" in n or n.startswith("ISNS") or n.startswith("VIN")
pads = d["pads"]
def box_d(a, b):
    dx = max(0.0, abs(a[0] - b[0]) - (a[2] + b[2]) / 2)
    dy = max(0.0, abs(a[1] - b[1]) - (a[3] + b[3]) / 2)
    return math.hypot(dx, dy)
def seg_d(px, py, x0, y0, x1, y1):
    dx, dy = x1 - x0, y1 - y0
    L = dx * dx + dy * dy
    t = 0.0 if L == 0 else max(0.0, min(1.0, ((px - x0) * dx + (py - y0) * dy) / L))
    return math.hypot(px - x0 - t * dx, py - y0 - t * dy)
def ss_d(a, b, c, e):
    def side(o, x, y):
        return (x[0] - o[0]) * (y[1] - o[1]) - (x[1] - o[1]) * (y[0] - o[0])
    if side(a, b, c) * side(a, b, e) < 0 and side(c, e, a) * side(c, e, b) < 0:
        return 0.0
    return min(seg_d(a[0], a[1], c[0], c[1], e[0], e[1]), seg_d(b[0], b[1], c[0], c[1], e[0], e[1]),
               seg_d(c[0], c[1], a[0], a[1], b[0], b[1]), seg_d(e[0], e[1], a[0], a[1], b[0], b[1]))
def inside(x, y, pts):
    c = False
    for i in range(len(pts)):
        x0, y0 = pts[i]; x1, y1 = pts[(i + 1) % len(pts)]
        if (y0 > y) != (y1 > y) and x < x0 + (y - y0) * (x1 - x0) / (y1 - y0):
            c = not c
    return c
bad = 0
for q in ("Q501", "Q502", "Q503", "Q504"):
    mine = [p for p in pads if p[0] == q]
    if not mine:
        print("%s: not on the board" % q); continue
    tab = max(mine, key=lambda p: p[6] * p[7])
    net = short(tab[4]); side = tab[5]
    layer = "B.Cu" if side == "B" else "F.Cu"
    zs = [z for z in d["zones"] if short(z["net"]) == net]
    area = {z["layer"]: 0.0 for z in zs}
    for z in zs:
        area[z["layer"]] += max(0.0, z["area"])
    dp = [p for p in mine if short(p[4]) == net]
    sup = [p for p in pads if p[0] != q and p[4] and is_rail(short(p[4])) and p[5] == side]
    near_pad = min(((min(box_d((a[2], a[3], a[6], a[7]), (b[2], b[3], b[6], b[7])) for a in dp), b) for b in sup),
                   default=(99, None), key=lambda t: t[0])
    # supply copper on the pour's layer near its outline
    main = max((z for z in zs if z["layer"] == layer), key=lambda z: z["area"], default=None)
    cu = 99.0
    if main is not None:
        xs = [p[0] for p in main["pts"]]; ys = [p[1] for p in main["pts"]]
        bx = (min(xs) - 2, min(ys) - 2, max(xs) + 2, max(ys) + 2)
        for L, x0, y0, x1, y1, w, n in d["segs"]:
            if L == layer and is_rail(short(n)) and bx[0] <= (x0 + x1) / 2 <= bx[2] and bx[1] <= (y0 + y1) / 2 <= bx[3]:
                pts = main["pts"]
                dd = 0.0 if inside((x0 + x1) / 2, (y0 + y1) / 2, pts) else min(
                    ss_d((x0, y0), (x1, y1), pts[i], pts[(i + 1) % len(pts)]) for i in range(len(pts)))
                cu = min(cu, dd - w / 2)
    ok = area.get(layer, 0.0) >= 120.0 and near_pad[0] >= 0.5
    bad += not ok
    print("%s drain %-14s pours %s; nearest supply pad to a drain pad %.2f mm (%s); a supply track %.2f mm from the "
          "pour's outline%s" % (q, net, " ".join("%s %.0f mm2" % kv for kv in sorted(area.items())) or "none",
                                near_pad[0], ("%s.%s %s" % (near_pad[1][0], near_pad[1][1], short(near_pad[1][4]))) if near_pad[1] else "-",
                                cu, "" if ok else "   <- SHORT of T2's 120 mm2 / 0.5 mm"))
print("drain pours: %d of 4 short of T2's assumptions" % bad)
