#!/usr/bin/env python3
"""rails_unconnected.py DRC.json - the unconnected items of a board's DRC that are on a rail, GND, an ISNS_ net or VBUS,
by net and by region (digital y < 13, cold end 13-27, zone > 27; placement frame).  The rail plan's gate wants none
(Layout agent 11's long-nets and rails helper)."""
import collections, json, re, sys
d = json.load(open(sys.argv[1]))
OX, OY = 25.0, 105.0
c = collections.defaultdict(lambda: [0, 0, 0])
ex = collections.defaultdict(list)
heat = re.compile(r"^(HEAT\d_I|Net-\(Q50\d-[A-Z]\))$")
for it in d.get("unconnected_items", []):
    m = re.search(r"\[([^\]]+)\]", it["items"][0]["description"])
    n = m.group(1).split("/")[-1] if m else "?"
    if not (n.startswith("+") or n == "GND" or "VBUS" in n or n.startswith("ISNS") or heat.match(n) or n.endswith("_SW")
            or n.startswith("VIN_")):
        continue
    y = max(i["pos"]["y"] - OY for i in it["items"])
    c[n][2 if y > 27 else (1 if y > 13 else 0)] += 1
    ex[n].append(" / ".join("%s(%.1f,%.1f)" % (re.sub(r" \[[^\]]*\]", "", i["description"])[:26], i["pos"]["x"] - OX,
                                             i["pos"]["y"] - OY) for i in it["items"]))
tot = sum(sum(v) for v in c.values())
print("rails unconnected: %d items on %d nets (of %d unconnected in all)" % (tot, len(c), len(d.get("unconnected_items", []))))
print("  " + " ".join("%s:%d" % (n, sum(c[n])) for n in sorted(c, key=lambda n: -sum(c[n]))))
print("  by region (digital / cold end / zone): %d / %d / %d" % tuple(sum(v[i] for v in c.values()) for i in range(3)))
for n in sorted(c, key=lambda n: -sum(c[n])):
    for e in ex[n]:
        print("   %-14s %s" % (n, e))
