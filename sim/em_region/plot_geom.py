#!/usr/bin/env python3
"""plot_geom.py - draw a Region's copper (F.Cu, In2, B.Cu), vias, ports and terminations, to check a model."""
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


def draw(R, path, layers=("F.Cu", "In2.Cu", "In3.Cu", "B.Cu")):
    fig, axs = plt.subplots(1, len(layers), figsize=(5 * len(layers), 7), sharey=True)
    for ax, l in zip(axs, layers):
        for g in R.shapes["layers"][l]:
            x, y = g.exterior.xy
            ax.fill(x, y, color="#c8902a", alpha=0.6, lw=0)
        vx = [v[0] for v in R.shapes["vias"]]
        vy = [v[1] for v in R.shapes["vias"]]
        ax.plot(vx, vy, ".", ms=1.5, color="k")
        for k, key in enumerate(R.ports, 1):
            x, y, _ = R.pad_xy(key)
            ax.plot(x, y, "o", color="C0", ms=5)
            ax.annotate("P%d" % k, (x, y), fontsize=7, color="C0")
        for key in R.terms:
            x, y, _ = R.pad_xy(key)
            ax.plot(x, y, "x", color="C3", ms=3)
        ax.set_title(l)
        ax.set_aspect("equal")
        ax.invert_yaxis()
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    print("wrote", path)
