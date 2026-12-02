#!/usr/bin/env python3
"""supply_vias.py DUMP.json [--list] [--mm V] [--netlist N.net] - the coordinator's decoupling rule counted on a board (ECP5 layout agent
12's rails helper, 2026-12-01): "a via at every supply pin beside its capacitor".  DUMP.json: tools/in4_dump.py's.

For every IC supply pin (a U's pad of pin type power_in on a rail with a pour, not GND): its nearest capacitor on the rail whose
other pad is on GND, and whether a via of the rail stands within V mm (1.0) of the pin's copper or of that capacitor's
rail pad (edge to the via's centre).  Pins on the ball grids (U1001, U1505) are left out (their vias are the escape
plan's).  Prints the count with no such via, by rail; --list names them."""
import collections, json, math, sys
V = float(sys.argv[sys.argv.index("--mm") + 1]) if "--mm" in sys.argv else 1.0
BGA = ("U1001", "U1505")
d = json.load(open(sys.argv[1]))
short = lambda n: n.split("/")[-1]
is_rail = lambda n: n.startswith("+") or "VBUS" in n or n.startswith("ISNS") or n.startswith("VIN")
# the generated board's pads carry no pin type: from the netlist (--netlist N.net) when given
types = {}
if "--netlist" in sys.argv:
    import re
    text = open(sys.argv[sys.argv.index("--netlist") + 1]).read()
    for m in re.finditer(r'\(node\s*\(ref "([^"]+)"\)\s*\(pin "([^"]+)"\)(?:\s*\(pinfunction "([^"]*)"\))?\s*'
                         r'\(pintype "([^"]+)"\)', text):
        types[(m.group(1), m.group(2))] = m.group(4)
pads = [dict(ref=r, num=n, x=x, y=y, net=short(net), side=s, w=w, h=h, pt=pt or types.get((r, n), ""), pf=pf, val=val,
             pth=pth) for r, n, x, y, net, s, w, h, pt, pf, val, pth in d["pads"]]
vias = collections.defaultdict(list)
for x, y, p, dr, net in d["vias"]:
    vias[short(net)].append((x, y))
def edge_d(p, x, y):
    return math.hypot(max(0.0, abs(x - p["x"]) - p["w"] / 2), max(0.0, abs(y - p["y"]) - p["h"] / 2))
def via_near(p):
    return any(edge_d(p, x, y) <= V for x, y in vias.get(p["net"], ()) if abs(x - p["x"]) < 4 and abs(y - p["y"]) < 4)
byref = collections.defaultdict(list)
for p in pads:
    byref[p["ref"]].append(p)
caps = collections.defaultdict(list)            # rail -> its decouplers' rail pads
for ref, pp in byref.items():
    if ref.startswith("C") and len(pp) == 2 and "GND" in (pp[0]["net"], pp[1]["net"]):
        q = pp[0] if pp[1]["net"] == "GND" else pp[1]
        if q["net"] != "GND":
            caps[q["net"]].append(q)
poured = {short(z["net"]) for z in d["zones"] if z["net"]}      # a rail with no pour: a via would join nothing; not counted
pins = [p for p in pads if p["ref"].startswith("U") and p["ref"] not in BGA and str(p["pt"]).lower() in ("power_in",)
        and p["net"] and p["net"] != "GND" and is_rail(p["net"]) and p["net"] in poured]
miss, ok = [], 0
_seen = set()
pins = [p for p in pins if not ((p["ref"], p["num"]) in _seen or _seen.add((p["ref"], p["num"])))]
for p in pins:
    cs = sorted(caps.get(p["net"], []), key=lambda c: math.hypot(c["x"] - p["x"], c["y"] - p["y"]))
    c = cs[0] if cs else None
    dc = math.hypot(c["x"] - p["x"], c["y"] - p["y"]) if c else 99.0
    if via_near(p) or (c is not None and dc <= 3.0 and via_near(c)):
        ok += 1
    else:
        miss.append((p, c, dc))
by = collections.Counter(p["net"] for p, c, dc in miss)
print("supply pins with no via of their rail within %.1f mm of the pin or of its nearest decoupler (3 mm or less away): "
      "%d of %d (%s)" % (V, len(miss), len(pins), " ".join("%s:%d" % kv for kv in by.most_common())))
if "--list" in sys.argv:
    for p, c, dc in sorted(miss, key=lambda m: (m[0]["net"], m[0]["ref"])):
        print("   %-10s %-8s %s.%s (%.2f, %.2f)  nearest cap %s %.1f mm" % (p["net"], p["ref"], p["ref"], p["num"], p["x"], p["y"],
                                                                         c["ref"] if c else "-", dc))
