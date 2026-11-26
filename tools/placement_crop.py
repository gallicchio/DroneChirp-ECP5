#!/usr/bin/env python3
"""Draw part of the placement (build/placement.json) with courtyards, pads (green ground, red supply, orange signal) and
references: python3 tools/placement_crop.py X0 Y0 X1 Y1 OUT.png [B]  (board mm; B for the bottom side)."""
import sys, json, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "gen"))
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
import placement as PL
P = PL.Plan()
P.pos = {r: tuple(v) for r, v in json.load(open("build/placement.json"))["place"].items()}
x0, y0, x1, y1 = map(float, sys.argv[1:5]); out = sys.argv[5]; SIDE = sys.argv[6] if len(sys.argv) > 6 else "F"
fig, ax = plt.subplots(figsize=((x1 - x0) / 2.2, (y1 - y0) / 2.2))
for r, pos in P.pos.items():
    if pos[3] != SIDE: continue
    b = P.bbox(r)
    if not (b[2] > x0 and b[0] < x1 and b[3] > y0 and b[1] < y1): continue
    ax.add_patch(plt.Rectangle((b[0], b[1]), b[2] - b[0], b[3] - b[1], fill=False, lw=0.5, ec="grey"))
    for num, (px, py, w, h) in P.fp(r)["pads"].items():
        (cx, cy) = PL.place_pt((px, py), pos)
        rot = pos[2] % 180
        ww, hh = (w, h) if rot == 0 else (h, w)
        net = P.pin_net.get((r, num), "")
        col = "green" if net == "GND" else ("red" if net.startswith("+") or net.startswith("-") else "orange")
        ax.add_patch(plt.Rectangle((cx - ww / 2, cy - hh / 2), ww, hh, color=col, alpha=0.6))
    ax.text((b[0] + b[2]) / 2, (b[1] + b[3]) / 2, r + "\n" + P.comps[r]["value"][:7], fontsize=3.2, ha="center", va="center")
ax.set_xlim(x0, x1); ax.set_ylim(y1, y0); ax.set_aspect("equal"); ax.grid(lw=0.2)
fig.savefig(out, dpi=220, bbox_inches="tight")
