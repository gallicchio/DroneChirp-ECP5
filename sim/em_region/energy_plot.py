#!/usr/bin/env python3
"""energy_plot.py - openEMS's energy trace (the "[@ ...] Timestep ... Energy" lines of a run's log) for one or more
logs, each run of a log a curve: the stability proof of the region model (PATH_MODEL.md section 11.8).

    ~/.local/micromamba/envs/em/bin/python sim/em_region/energy_plot.py OUT.png LABEL=LOG [LABEL=LOG ...]
"""
import re
import sys

import numpy as np


def runs(path):
    out, cur = [], []
    for line in open(path, errors="replace"):
        if "Running FDTD engine" in line and cur:
            out.append(cur)
            cur = []
        m = re.search(r"Timestep:\s+(\d+).*Energy: ~\s*([0-9.eE+-]+|inf|nan)", line)
        if m:
            e = float(m.group(2)) if m.group(2) not in ("inf", "nan") else np.inf
            cur.append((int(m.group(1)), e))
    if cur:
        out.append(cur)
    return [np.array(r) for r in out if len(r) > 2]


def main():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    png, items = sys.argv[1], [a.split("=", 1) for a in sys.argv[2:]]
    fig, ax = plt.subplots(figsize=(9, 4.5))
    for k, (lab, path) in enumerate(items):
        for n, r in enumerate(runs(path)):
            e = np.where(np.isfinite(r[:, 1]), r[:, 1], np.nan)
            m = np.fmax.accumulate(np.nan_to_num(e, nan=0.0, posinf=0.0))
            drop = np.where((e < 1e-2 * m) & (m > 0))[0]      # the pulse's peak: the running maximum when the
            ref = m[drop[0]] if len(drop) else np.nanmax(e)   # energy first falls 20 dB below it
            ax.plot(r[:, 0], 10 * np.log10(np.maximum(e / ref, 1e-12)), "C%d" % k, lw=1,
                    label=lab if n == 0 else None)
    ax.set_xlabel("timestep")
    ax.set_ylabel("field energy, dB re its early peak")
    ax.set_ylim(-90, 40)
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(png, dpi=110)
    print("wrote", png)


if __name__ == "__main__":
    main()
