#!/usr/bin/env python3
"""plot_lines.py - the library's main lines: Z0 and loss, 10 MHz-12 GHz (docs/images/sim/em_lib_lines.png)."""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lines  # noqa: E402
import plotstyle as P  # noqa: E402

L = lines.Library()
f = np.linspace(0.01e9, 12e9, 400)
cases = [("F", 0.29, 0.25, "CPWG 0.29/0.25, F.Cu, mask"), ("F", 0.20, 0.20, "0.20 mm leg, F.Cu, fill 0.2"),
         ("In2", 0.22, 0.20, "0.22 mm, In2, fill 0.2"), ("In2", 0.20, 0.25, "0.20 mm, In2, fill 0.25")]
fig, ax = P.axes(2, h=3.0)
for k, (kind, w, s, lab) in enumerate(cases):
    z, g = L.zg(kind, w, s, f)
    P.line(ax[0], f / 1e9, z.real, k, lab)
    P.line(ax[1], f / 1e9, 8.686 * g.real * 1e-3 * 10, k, lab)
d = L.entry("pair_w0.2_g0.15_p0.35_m1")
ff = np.array(d["f"])
P.line(ax[0], ff / 1e9, np.array(d["odd"]["z0_re"]), 4, "DCU pair 0.20/0.15, fill 0.35: Zdiff / 2")
ax[0].set_ylabel("Z0, ohm", color=P.INK)
ax[1].set_ylabel("loss, dB per 10 mm", color=P.INK)
ax[0].set_xlim(0, 12)
ax[0].set_ylim(40, 70)
print(P.finish(fig, ax, "em_lib_lines.png", "The boards' lines as built (2D field solve, JLC06161H-7628)"))
