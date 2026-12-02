"""(P30 VT helper) every net's pad groups on a board from its own copper (pads, tracks, vias; layer-aware; zones ignored),
after build/la7/p30/conn.py with a grid hash: prints "net groups pads" for nets in more than one group.
    python3 pieces.py BOARD > out.txt"""
import sys, os, math
from collections import defaultdict
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "sim"))
import numpy as np, extract_rf as X
B = X.load(sys.argv[1])
sh = lambda n: n.split("/")[-1]
ALL = ("F.Cu", "In1.Cu", "In2.Cu", "In3.Cu", "In4.Cu", "In5.Cu", "In6.Cu", "B.Cu")   # (Layout agent 10: 6 or 8 layers)
bynet = defaultdict(list)
for (ref, num), p in B["pads"].items():
    if not p["net"]: continue
    q = np.vstack(X.pad_poly(p)); lays = {B["fps"][ref]["layer"]} if p["type"] in ("smd", "connect") else set(ALL)
    bynet[sh(p["net"])].append(("pad", lays, (q.min(0), q.max(0)), "%s.%s" % (ref, num)))
for s in B["segs"]:
    bynet[sh(s["net"])].append(("seg", {s["layer"]}, (np.array(s["a"]), np.array(s["b"]), s["w"] / 2), None))
for v in B["vias"]:
    bynet[sh(v["net"])].append(("via", set(ALL), (np.array((v["x"], v["y"])), v["size"] / 2), None))
def pts(it):
    k, _, g, _ = it
    if k == "seg": return [g[0], g[1]]
    if k == "via": return [g[0]]
    return [(g[0] + g[1]) / 2]
def touches(it, p):
    k, _, g, _ = it
    if k == "pad": return np.all(p >= g[0] - 1e-3) and np.all(p <= g[1] + 1e-3)
    if k == "via": return math.hypot(*(p - g[0])) <= g[1] + 1e-3
    a, b, r = g; d = b - a; L2 = d @ d; t = 0 if L2 < 1e-12 else max(0, min(1, (p - a) @ d / L2))
    return math.hypot(*(a + t * d - p)) <= r + 1e-3
def bbox(it):
    k, _, g, _ = it
    if k == "pad": return g[0], g[1]
    if k == "via": return g[0] - g[1], g[0] + g[1]
    a, b, r = g; return np.minimum(a, b) - r, np.maximum(a, b) + r
C = 1.0
for net in sorted(bynet):
    if net == "GND": continue
    items = bynet[net]
    if not any(it[0] == "pad" for it in items): continue
    par = list(range(len(items)))
    def f(i):
        while par[i] != i: par[i] = par[par[i]]; i = par[i]
        return i
    grid = defaultdict(list)
    bbs = [bbox(it) for it in items]
    for i, (lo, hi) in enumerate(bbs):
        for gx in range(int(lo[0] // C), int(hi[0] // C) + 1):
            for gy in range(int(lo[1] // C), int(hi[1] // C) + 1):
                grid[(gx, gy)].append(i)
    done = set()
    for cell in grid.values():
        for ii in range(len(cell)):
            for jj in range(ii + 1, len(cell)):
                i, j = cell[ii], cell[jj]
                if (i, j) in done: continue
                done.add((i, j))
                a, b = items[i], items[j]
                if not (a[1] & b[1]) or f(i) == f(j): continue
                if any(touches(b, p) for p in pts(a)) or any(touches(a, p) for p in pts(b)):
                    par[f(i)] = f(j)
    groups = defaultdict(list)
    for i, it in enumerate(items):
        if it[0] == "pad": groups[f(i)].append(it[3])
    if len(groups) > 1:
        print("%s %d %d" % (net, len(groups), sum(len(g) for g in groups.values())))
