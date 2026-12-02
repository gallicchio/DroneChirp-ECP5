#!/usr/bin/env python3
"""in4_census.py DUMP.json - what stands on In4 (tools/in4_dump.py's dump): zones and filled area a net, track length a
net, and the tracks crossing the cold slot's bridges at y 25.5 on In4 (their widths' sum against the thermal model's
allowance).  (Layout agent 11's long-nets and rails helper)"""
import collections, json, sys
d = json.load(open(sys.argv[1]))
z = collections.defaultdict(lambda: [0, 0.0])
for q in d["zones"]:
    if q["layer"] == "In4.Cu":
        z[q["net"].split("/")[-1]][0] += 1
        z[q["net"].split("/")[-1]][1] += q["area"]
t = collections.defaultdict(float)
for k, v in d["tracks"].items():
    net, L = k.rsplit("|", 1)
    if L == "In4.Cu":
        t[net.split("/")[-1]] += v
print("In4 zones (count, filled mm2): " + "  ".join("%s %d %.0f" % (n, z[n][0], z[n][1]) for n in sorted(z, key=lambda n: -z[n][1])))
print("In4 tracks, %.0f mm: " % sum(t.values()) + "  ".join("%s %.0f" % (n, t[n]) for n in sorted(t, key=lambda n: -t[n])))
cross = []
for L, x0, y0, x1, y1, w, net in d["segs"]:
    if L == "In4.Cu" and (y0 - 25.5) * (y1 - 25.5) < 0:
        cross.append((round(x0 + (x1 - x0) * (25.5 - y0) / (y1 - y0), 1), w, net.split("/")[-1]))
cross.sort()
cen = sum(w for x, w, n in cross if 30 <= x <= 50)
print("In4 across the cold slot: " + "  ".join("%s %.1f mm at x %.1f" % (n, w, x) for x, w, n in cross)
      + "; centre bridge %.1f mm of 20 (%.2f; the thermal model's THERMAL_IN4_CENTRE is 0.30)" % (cen, cen / 20.0))
