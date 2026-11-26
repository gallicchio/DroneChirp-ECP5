"""plotstyle.py - one look for every em_lib figure (docs/images/sim/): the categorical order below, 2 px lines,
recessive grid and axes, a legend for two or more series, specs as grey dashed limits."""
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

SERIES = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300"]
INK, INK2, GRID, SPEC = "#1f1f1e", "#5c5b55", "#e4e3de", "#8a8983"
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
IMG = os.path.join(ROOT, "docs", "images", "sim")


def axes(n=1, w=7.5, h=3.6, sharex=True):
    fig, ax = plt.subplots(n, 1, figsize=(w, h * n), sharex=sharex, squeeze=False)
    for a in ax[:, 0]:
        a.grid(True, color=GRID, lw=0.8)
        a.set_axisbelow(True)
        for s in ("top", "right"):
            a.spines[s].set_visible(False)
        for s in ("left", "bottom"):
            a.spines[s].set_color(INK2)
        a.tick_params(colors=INK2, labelsize=9)
    return fig, ax[:, 0]


def line(a, x, y, k, label, **kw):
    a.plot(x, y, color=SERIES[k % len(SERIES)], lw=2, label=label, **kw)


def spec(a, x0, x1, y, label=None):
    a.plot([x0, x1], [y, y], color=SPEC, lw=1.2, ls="--")
    if label:
        a.text(x1, y, " " + label, color=INK2, fontsize=8, va="center")


def finish(fig, ax, name, title=None, xlabel="GHz"):
    ax[-1].set_xlabel(xlabel, color=INK)
    if title:
        ax[0].set_title(title, color=INK, fontsize=11, loc="left")
    for a in ax:
        if len(a.get_lines()) > 1 and a.get_legend_handles_labels()[1]:
            a.legend(frameon=False, fontsize=8, labelcolor=INK)
    fig.tight_layout()
    os.makedirs(IMG, exist_ok=True)
    p = os.path.join(IMG, name)
    fig.savefig(p, dpi=130, facecolor="white")
    plt.close(fig)
    return p
