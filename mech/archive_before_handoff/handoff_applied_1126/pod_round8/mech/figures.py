#!/usr/bin/env python3
"""Figures of the cover from its STLs (docs/images/ecp5/mech/): the plan of each shell with the connectors named, and
sections through the regulated zone, the GNSS jack, the digital region and the board's length, with the board, the
parts the plane cuts, and the foam.

    python3 mech/figures.py
"""
import os
import sys

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt                       # noqa: E402
from matplotlib.path import Path                      # noqa: E402
from matplotlib.patches import PathPatch, Rectangle   # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import parts as M            # noqa: E402
import check_cover as C      # noqa: E402

O = M.O
IMG = os.environ.get("MECH_IMG") or os.path.join(M.ROOT, "docs", "images", "revb", "mech")
Y_TOP = getattr(O, "DIG_Y0", 0.0)          # the board's first edge
TOP_C, BOT_C, BOARD_C, PART_C, FOAM_C = "#e8a33d", "#4f7fb5", "#2e8b57", "#555555", "#dddddd"
TOP_H, BOT_H, FOAM_T, FOAM_B = 11.8, 8.0, 3.0, 6.0      # cover.scad's top_h, bot_h, foam_top, foam_bot
PC, PJ = O.COLD_SLOT_Y + 0.3, O.SMA_SLOT_Y + O.SLOT_W - 0.3 - 1.6


def zbuffer(v, up, res=0.2):
    """Height map of a shell seen from above (up) or below: the highest (lowest) z at each grid point, NaN if none."""
    x0, x1, y0, y1 = -3.0, O.W + 3.0, Y_TOP - 3.0, O.L + 3.0
    nx, ny = int((x1 - x0) / res) + 1, int((y1 - y0) / res) + 1
    Z = np.full((ny, nx), np.nan)
    for t in v:
        a, b, c = t
        det = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])
        if abs(det) < 1e-12:
            continue
        i0, i1 = int(np.floor((t[:, 0].min() - x0) / res)), int(np.ceil((t[:, 0].max() - x0) / res))
        j0, j1 = int(np.floor((t[:, 1].min() - y0) / res)), int(np.ceil((t[:, 1].max() - y0) / res))
        xs = x0 + res * np.arange(i0, i1 + 1)
        ys = y0 + res * np.arange(j0, j1 + 1)
        X, Y = np.meshgrid(xs, ys)
        l1 = ((X - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (Y - a[1])) / det
        l2 = ((b[0] - a[0]) * (Y - a[1]) - (X - a[0]) * (b[1] - a[1])) / det
        m = (l1 >= 0) & (l2 >= 0) & (l1 + l2 <= 1)
        if not m.any():
            continue
        z = a[2] + l1 * (b[2] - a[2]) + l2 * (c[2] - a[2])
        sub = Z[j0:j1 + 1, i0:i1 + 1]
        cur = np.where(np.isnan(sub), -np.inf if up else np.inf, sub)
        new = np.where(m, np.maximum(cur, z) if up else np.minimum(cur, z), cur)
        new[np.isinf(new)] = np.nan
        Z[j0:j1 + 1, i0:i1 + 1] = new
    return Z, (x0, x1, y0, y1)


def plan(shell, P, name, up):
    Z, ext = zbuffer(shell.v, up)
    fig, ax = plt.subplots(figsize=(5.2, 13.0), dpi=150)
    cmap = matplotlib.colormaps["Oranges" if up else "Blues"]
    zz = Z if up else -Z
    im = ax.imshow(zz, extent=(ext[0], ext[1], ext[3], ext[2]), cmap=cmap, vmin=np.nanmin(zz) - 4, vmax=np.nanmax(zz),
                   interpolation="nearest")
    ax.add_patch(Rectangle((0, O.ZONE[2]), O.W, O.ZONE[3] - O.ZONE[2], fill=False, ec="#b03030", lw=1.0, ls="--"))
    ax.text(O.W / 2, (O.ZONE[2] + O.ZONE[3]) / 2, "regulated zone\n(closed, foam-lined)", ha="center", va="center",
            fontsize=7, color="#b03030")
    for ref, p in P.items():
        if p["mate"] and (p["side"] == "F") == up:
            ax.text(p["x"], p["y"], ref, fontsize=4.5, ha="center", va="center", color="black")
    for x, y in O.HOLES:
        ax.plot(x, y, "+", color="k", ms=4, mew=0.6)
    ax.set_xlim(ext[0], ext[1])
    ax.set_ylim(ext[3], ext[2])
    if not up:
        ax.invert_xaxis()
    ax.set_aspect("equal")
    ax.set_xlabel("x, mm" + ("" if up else " (seen from below)"))
    ax.set_ylabel("y, mm (the board's frame)")
    ax.set_title(("Top shell from above" if up else "Bottom shell from below") + "\nshade: height; white: open", fontsize=9)
    fig.colorbar(im, ax=ax, shrink=0.35, label=("z above the board's top face, mm" if up else "depth below the board's top face, mm"))
    fig.tight_layout()
    fig.savefig(os.path.join(IMG, name))
    plt.close(fig)


def slice_loops(v, axis, at):
    """The closed loops where the plane (axis = at) cuts a shell, as arrays of (other-in-plane, z) points."""
    oth = 1 if axis == 0 else 0
    d = v[:, :, axis] - at
    d = np.where(np.abs(d) < 1e-7, 1e-7, d)
    segs = []
    for t, s in zip(v, d):
        pts = []
        for i, j in ((0, 1), (1, 2), (2, 0)):
            if (s[i] > 0) != (s[j] > 0):
                f = s[i] / (s[i] - s[j])
                p = t[i] + f * (t[j] - t[i])
                pts.append((p[oth], p[2]))
        if len(pts) == 2:
            segs.append(pts)
    key = lambda p: (round(p[0], 5), round(p[1], 5))
    adj = {}
    for a, b in segs:
        adj.setdefault(key(a), []).append(key(b))
        adj.setdefault(key(b), []).append(key(a))
    loops, seen = [], set()
    for s in list(adj):
        if s in seen:
            continue
        loop, prev, cur = [s], None, s
        seen.add(s)
        while True:
            nxt = [n for n in adj[cur] if n != prev and n not in seen]
            if not nxt:
                break
            prev, cur = cur, nxt[0]
            seen.add(cur)
            loop.append(cur)
        if len(loop) > 2:
            loops.append(np.array(loop))
    return loops


def fill(ax, loops, color, alpha=1.0):
    if not loops:
        return
    verts, codes = [], []
    for lp in loops:
        verts += list(lp) + [lp[0]]
        codes += [Path.MOVETO] + [Path.LINETO] * (len(lp) - 1) + [Path.CLOSEPOLY]
    ax.add_patch(PathPatch(Path(verts, codes), fc=color, ec="none", alpha=alpha))


def section(ax, top, bot, P, axis, at, lim, title):
    oth = 1 if axis == 0 else 0
    fill(ax, slice_loops(top.v, axis, at), TOP_C)
    fill(ax, slice_loops(bot.v, axis, at), BOT_C)
    # the board, with its slots where the plane crosses them
    lo, hi = (Y_TOP, O.L) if axis == 0 else (0.0, O.W)
    ax.add_patch(Rectangle((lo, -M.T), hi - lo, M.T, fc=BOARD_C, ec="none"))
    for s in O.SLOTS:
        if axis == 0 and s[0] <= at <= s[2]:
            ax.add_patch(Rectangle((s[1], -M.T), s[3] - s[1], M.T, fc="white", ec="none"))
        if axis == 1 and s[1] <= at <= s[3]:
            ax.add_patch(Rectangle((s[0], -M.T), s[2] - s[0], M.T, fc="white", ec="none"))
    # the foam over the zone
    if axis == 0 or O.ZONE[2] <= at <= O.ZONE[3]:
        a0, a1 = (PC + 1.6, PJ) if axis == 0 else (-0.25, O.W + 0.25)
        ax.add_patch(Rectangle((a0, TOP_H - FOAM_T), a1 - a0, FOAM_T, fc=FOAM_C, ec="#999999", lw=0.3, hatch="...."))
        ax.add_patch(Rectangle((a0, -M.T - BOT_H), a1 - a0, FOAM_B, fc=FOAM_C, ec="#999999", lw=0.3, hatch="...."))
    # the parts the plane cuts, and their plugs
    for ref, p in P.items():
        for b in p["boxes"]:
            if b[axis] <= at <= b[3 + axis]:
                ax.add_patch(Rectangle((b[oth], b[2]), b[3 + oth] - b[oth], b[5] - b[2], fc=PART_C, ec="none"))
        for kind, what, bl in p["mate"]:
            for b in bl:
                if b[axis] <= at <= b[3 + axis] and b[5] < 25:
                    ax.add_patch(Rectangle((b[oth], b[2]), b[3 + oth] - b[oth], b[5] - b[2], fc="none", ec="#7a1fa2",
                                           lw=0.5, ls="--"))
    ax.set_xlim(*lim)
    ax.set_ylim(-14, 16)
    ax.set_aspect("equal")
    ax.set_title(title, fontsize=8, loc="left")
    ax.tick_params(labelsize=6)


def main():
    top = C.Shell("top", C.load_stl(os.path.join(HERE, "cover_top.stl")))
    bot = C.Shell("bottom", C.load_stl(os.path.join(HERE, "cover_bottom.stl")))
    P = M.parts()
    os.makedirs(IMG, exist_ok=True)
    plan(top, P, "cover_top_plan.png", True)
    plan(bot, P, "cover_bottom_plan.png", False)

    fig, axs = plt.subplots(4, 1, figsize=(11, 9.0), dpi=160,
                            gridspec_kw=dict(height_ratios=[1, 1, 1, 1]))
    section(axs[0], top, bot, P, 0, 40.0, (Y_TOP - 4, O.L + 8),
            "Along the pod at x = 40 (y, mm): the cold end | the cold slot and its end wall | the regulated zone, foam "
            "top 3 mm and bottom 6 mm | the SMA slot and its end wall | the jacks")
    section(axs[1], top, bot, P, 1, 80.0, (-6, O.W + 6),
            "Across the zone at y = 80 (x, mm): the closed compartment; air gap 8.8 mm over the board, 2.0 mm under it")
    section(axs[2], top, bot, P, 1, 31.1, (-12, O.W + 12),
            "Across at y = 31.1: the GNSS jacks J701 and J801 (9.65 mm) under the 11.8 mm roof, their plugs' nuts "
            "(dashed) through the side walls' notches")
    section(axs[3], top, bot, P, 1, 65.2, (-6, O.W + 6),
            "Across at y = 65.2: the test-point ports, J202 through the roof and J103 through the floor (caps out)")
    for ax in axs:
        ax.set_ylabel("z, mm", fontsize=7)
    fig.text(0.01, 0.005, "orange: top shell; blue: bottom shell; green: the board (white: its slots); grey: parts the "
             "plane cuts; dotted: foam; purple dashed: mating plugs", fontsize=7)
    fig.tight_layout(rect=(0, 0.015, 1, 1))
    fig.savefig(os.path.join(IMG, "cover_sections.png"))
    plt.close(fig)
    print("wrote cover_top_plan.png, cover_bottom_plan.png, cover_sections.png in", os.path.relpath(IMG, M.ROOT))


if __name__ == "__main__":
    main()
