#!/usr/bin/env python3
"""rails_rules.py DUMP.json [--list] - the coordinator's measurable rules for rails, ground and their vias, counted on a
board (tools/in4_dump.py's dump; Layout agent 11's long-nets and rails helper, 2026-12-01, until the shared
tools/rules_check.py lands):

  1. a ground via within GV mm (1.5) of every ground pad: SMD ground pads with none, measured from the pad's edge
     (its bounding box) to the via's centre; through-hole ground pads are their own;
  2. ground vias under every exposed pad on GND (a U or Q pad 0.75 mm or more both ways): how many have fewer than 4,
     and whether four fit (a 0.65 mm grid of 0.45 mm vias 0.3 mm inside the pad's edge);
  3. a via hole in a component pad: vias whose centre lies in an SMD pad of their net, less the exposed pads of 2 and
     the ball grids (BGA below);
  4. each IC supply pin's nearest decoupler on its rail (a C with its other pad on GND): pins with none within FAR mm (2.0);
  5. vias of rails and ground under the power size (drill under 0.25 mm), less the ball grids' and the exposed pads'.
"""
import collections, json, math, sys
GV, FAR = 1.5, 2.0
BGA = ("U1001", "U1505")
d = json.load(open(sys.argv[1]))
LIST = "--list" in sys.argv
short = lambda n: n.split("/")[-1]
is_rail = lambda n: n.startswith("+") or "VBUS" in n or n.startswith("ISNS") or n.startswith("VIN_")
pads = [dict(ref=r, num=n, x=x, y=y, net=short(net), side=s, w=w, h=h, pt=pt, pf=pf, val=val, pth=pth)
        for r, n, x, y, net, s, w, h, pt, pf, val, pth in d["pads"]]
vias = [dict(x=x, y=y, pad=p, drill=dr, net=short(net)) for x, y, p, dr, net in d["vias"]]
cell = collections.defaultdict(list)
for v in vias:
    cell[(v["net"], int(v["x"] // 2), int(v["y"] // 2))].append(v)
def near(net, x, y, r):
    out = []
    for i in range(int((x - r) // 2), int((x + r) // 2) + 1):
        for j in range(int((y - r) // 2), int((y + r) // 2) + 1):
            out += cell.get((net, i, j), [])
    return out
def edge_d(p, x, y):
    dx = max(0.0, abs(x - p["x"]) - p["w"] / 2)
    dy = max(0.0, abs(y - p["y"]) - p["h"] / 2)
    return math.hypot(dx, dy)
def is_ep(p):
    return p["ref"][0] in "UQ" and p["ref"] not in BGA and min(p["w"], p["h"]) >= 0.75 and not p["pth"]
region = lambda y: "digital" if y < 13 else ("cold end" if y < 27 else "zone")
# 1
none = [p for p in pads if p["net"] == "GND" and not p["pth"] and p["ref"] not in BGA
        and not any(edge_d(p, v["x"], v["y"]) <= GV for v in near("GND", p["x"], p["y"], GV + max(p["w"], p["h"])))]
ng = sum(1 for p in pads if p["net"] == "GND" and not p["pth"] and p["ref"] not in BGA)
c = collections.Counter(region(p["y"]) for p in none)
print("1. ground pads with no ground via within %.1f mm of the pad: %d of %d (digital %d, cold end %d, zone %d)" % (
    GV, len(none), ng, c["digital"], c["cold end"], c["zone"]))
if LIST:
    print("   " + " ".join("%s.%s(%.0f,%.0f)" % (p["ref"], p["num"], p["x"], p["y"]) for p in none))
# 2
eps = [p for p in pads if p["net"] == "GND" and is_ep(p)]
few = []
for p in eps:
    n = sum(1 for v in near("GND", p["x"], p["y"], max(p["w"], p["h"])) if edge_d(p, v["x"], v["y"]) == 0.0)
    fit = max(0, int((p["w"] - 0.6) / 0.65) + 1) * max(0, int((p["h"] - 0.6) / 0.65) + 1) if min(p["w"], p["h"]) >= 0.6 else 0
    if n < 4:
        few.append((p, n, fit))
print("2. exposed ground pads with fewer than 4 ground vias: %d of %d; of those, four would fit under %d" % (
    len(few), len(eps), sum(1 for p, n, fit in few if fit >= 4)))
if LIST:
    print("   " + " ".join("%s.%s:%d(%.1fx%.1f,fits %d)" % (p["ref"], p["num"], n, p["w"], p["h"], fit) for p, n, fit in few))
# 3
smd = [p for p in pads if not p["pth"] and p["net"] and p["ref"] not in BGA and not is_ep(p)]
pc = collections.defaultdict(list)
for p in smd:
    pc[(p["net"], int(p["x"] // 2), int(p["y"] // 2))].append(p)
inpad = []
for v in vias:
    for i in (-1, 0, 1):
        for j in (-1, 0, 1):
            for p in pc.get((v["net"], int(v["x"] // 2) + i, int(v["y"] // 2) + j), []):
                if edge_d(p, v["x"], v["y"]) == 0.0:
                    inpad.append((v, p))
c = collections.Counter("ground" if v["net"] == "GND" else ("rail" if is_rail(v["net"]) else "signal") for v, p in inpad)
print("3. via holes in a component pad (centre inside an SMD pad of its net; not the ball grids, not exposed pads): %d "
      "(ground %d, rail %d, signal %d)" % (len(inpad), c["ground"], c["rail"], c["signal"]))
if LIST:
    print("   " + " ".join("%s.%s[%s]" % (p["ref"], p["num"], v["net"][:10]) for v, p in inpad[:120]))
# 4
byref = collections.defaultdict(list)
for p in pads:
    byref[p["ref"]].append(p)
decap = collections.defaultdict(list)
for ref, ps in byref.items():
    if ref.startswith("C") and len(ps) == 2 and {q["net"] for q in ps} & {"GND"}:
        for q in ps:
            if q["net"] != "GND" and q["net"].startswith("+"):
                decap[q["net"]].append(q)
far, npin = [], 0
for p in pads:
    if p["ref"].startswith("U") and p["net"].startswith("+") and not is_ep(p) and p["ref"] not in BGA \
            and str(p["pt"]).lower() != "input":
        npin += 1
        dm = min([math.hypot(p["x"] - q["x"], p["y"] - q["y"]) for q in decap.get(p["net"], [])] or [1e9])
        if dm > FAR:
            far.append((dm, p))
far.sort(key=lambda t: -t[0])
print("4. IC supply pins with no decoupler of their rail within %.1f mm (pin centre to capacitor pad centre): %d of %d" % (
    FAR, len(far), npin))
if LIST:
    print("   " + " ".join("%s.%s(%s %s)" % (p["ref"], p["num"], p["net"], ("%.1f" % dm) if dm < 1e8 else "none") for dm, p in far))
# 5
small = [v for v in vias if (v["net"] == "GND" or is_rail(v["net"])) and v["drill"] < 0.25 - 1e-6]
bga = {p["ref"]: p for p in pads if p["ref"] in BGA}
box = {}
for p in pads:
    if p["ref"] in BGA:
        b = box.setdefault(p["ref"], [1e9, 1e9, -1e9, -1e9])
        b[0], b[1], b[2], b[3] = min(b[0], p["x"]), min(b[1], p["y"]), max(b[2], p["x"]), max(b[3], p["y"])
def in_bga(v):
    return any(b[0] - 1.0 <= v["x"] <= b[2] + 1.0 and b[1] - 1.0 <= v["y"] <= b[3] + 1.0 for b in box.values())
ep_all = [p for p in pads if is_ep(p)]
def in_ep(v):
    return any(edge_d(p, v["x"], v["y"]) == 0.0 and p["net"] == v["net"] for p in ep_all
               if abs(p["x"] - v["x"]) < 6 and abs(p["y"] - v["y"]) < 6)
out = [v for v in small if not in_bga(v) and not in_ep(v)]
c = collections.Counter(v["net"] for v in out)
print("5. rail and ground vias under the power size (drill < 0.25 mm), outside the ball grids and exposed pads: %d of %d "
      "rail and ground vias (%s)" % (len(out), sum(1 for v in vias if v["net"] == "GND" or is_rail(v["net"])),
                                     " ".join("%s:%d" % kv for kv in c.most_common(8))))
