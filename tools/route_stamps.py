#!/usr/bin/env python3
"""Render and tabulate the router's postage stamps (gen/stamps.py; DRONECHIRP_STAMPS=<dir> in a build).

    tools/route_stamps.py render <stamp dir> <png dir> [--log LOG] [--nets A,B,...] [--all]
        one PNG a failed net (its last capture; --all: every capture): four layer panels, each cell coloured by
        whose copper blocks it for the failing search's width class, the explored cells shaded, start and goal marked.
        --log: only the nets the log's FIRST PASS lines name (the nets still in pieces after the first pass).
    tools/route_stamps.py walls <campaign dir> [--min-seeds N] [--out FILE]
        for each net in pieces after the first pass in at least N seeds (default: all), the walls round its pocket in
        each seed (from the captures), so a cause that repeats shows.

System python3 (numpy, matplotlib).  Board mm, x right, y down.  (layout agent 4, 2026-11-26)
"""
import base64, collections, glob, json, os, re, sys, zlib

LN = ("F.Cu", "In2.Cu", "B.Cu", "In3.Cu", "In4.Cu", "In5.Cu")
FREE, OWN, KEEP, POUR, BARE, FIRST = 0, 1, 2, 3, 4, 8


def load(fn):
    r = json.load(open(fn))
    import numpy as np
    r["arr"] = {int(L): np.frombuffer(zlib.decompress(base64.b64decode(v)), dtype=np.uint16).reshape(r["H"], r["W"])
                for L, v in r["codes"].items()}
    if "vias" in r:
        r["via_arr"] = np.frombuffer(zlib.decompress(base64.b64decode(r["vias"])), dtype=np.uint8).reshape(r["H"], r["W"])
    return r


def failed_in_log(log):
    out = set()
    for l in open(log, errors="replace"):
        m = re.match(r"\s+FIRST PASS (\S+):", l)
        if m:
            out.add(m.group(1))
    return out


def captures(d):
    by = collections.defaultdict(list)
    for fn in glob.glob(os.path.join(d, "*.json")):
        try:
            r = json.load(open(fn))
        except Exception:
            continue
        by[r["short"]].append((r["seq"], fn, r))
    for k in by:
        by[k].sort()
    return by


def render_one(r, out):
    import numpy as np
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import ListedColormap
    W, H, p = r["W"], r["H"], r["pitch"]
    ext = [r["x0"] - p / 2, r["x0"] + (W - 0.5) * p, r["y0"] + (H - 0.5) * p, r["y0"] - p / 2]
    owners = r["owners"]
    # owners ranked by their cells in the window over all layers; the top 14 get colours
    cnt = collections.Counter()
    for a in r["arr"].values():
        u, c = np.unique(a, return_counts=True)
        for v, n in zip(u, c):
            if v >= FIRST:
                cnt[int(v)] += int(n)
    wallc = collections.Counter()
    for L, ws in r.get("walls", {}).items():
        for lab, n in ws:
            wallc[lab] += n
    def label(v):
        o = owners[v - FIRST]
        pads = (" " + ",".join(o[2][:2])) if o[2] else ""
        return "%s (%s%s)" % (o[0], o[1], pads)
    rank = sorted(cnt, key=lambda v: (-wallc.get("%s(%s)" % (owners[v - FIRST][0], owners[v - FIRST][1]), 0), -cnt[v]))
    top = rank[:14]
    pal = ["#1f77b4", "#ff7f0e", "#d62728", "#9467bd", "#8c564b", "#e377c2", "#17becf", "#bcbd22", "#7f7f7f",
           "#aec7e8", "#ffbb78", "#ff9896", "#c5b0d5", "#c49c94"]
    base = {FREE: "#ffffff", OWN: "#2ca02c", KEEP: "#404040", POUR: "#f3e6a0", BARE: "#000000"}
    NLr = len(r["arr"])
    fig, axs = plt.subplots(1, NLr + 1, figsize=(4.2 * (NLr + 1), 5.0), constrained_layout=True)
    for L in range(NLr):
        a = r["arr"][L]
        rgb = np.ones((H, W, 3))
        def hx(c):
            return [int(c[i:i + 2], 16) / 255.0 for i in (1, 3, 5)]
        for v, c in base.items():
            rgb[a == v] = hx(c)
        other = (a >= FIRST)
        rgb[other] = hx("#d9d9d9")
        for t, v in enumerate(top):
            rgb[a == v] = hx(pal[t])
        reg = np.zeros((H, W), bool)
        for LL, q in r["region"]:
            if LL == L:
                reg[q // W, q % W] = True
        rgb[reg & (a == FREE)] = hx("#b8f0ff")
        ax = axs[L]
        ax.imshow(rgb, extent=ext, interpolation="nearest")
        st = [q for LL, q in r["starts"] if LL == L]
        go = [q for LL, q in r["goals"] if LL == L]
        if st:
            ax.plot([r["x0"] + (q % W) * p for q in st], [r["y0"] + (q // W) * p for q in st], "s", ms=2.0,
                    color="#00ff00", mec="none")
        if go:
            ax.plot([r["x0"] + (q % W) * p for q in go], [r["y0"] + (q // W) * p for q in go], "s", ms=2.0,
                    color="#ff00ff", mec="none")
        lay = "" if L in r["layers"] else " (not allowed)"
        ax.set_title("%s%s: %d explored" % (LN[L], lay, int(reg.sum())), fontsize=9)
        ax.set_xlabel("x (board mm)", fontsize=8)
        ax.tick_params(labelsize=7)
    if "via_arr" in r:                            # the fifth panel: where this net's via could stand
        va = r["via_arr"]
        rgb = np.ones((H, W, 3))
        rgb[va == 0] = [0.75, 0.95, 0.75]
        rgb[va == 1] = [0.35, 0.35, 0.35]
        rgb[va == 2] = [0.85, 0.85, 0.85]
        st = [q for LL, q in r["starts"]]
        axs[NLr].imshow(rgb, extent=ext, interpolation="nearest")
        if st:
            axs[NLr].plot([r["x0"] + (q % W) * p for q in st], [r["y0"] + (q // W) * p for q in st], "s", ms=2.0,
                        color="#00aa00", mec="none")
        axs[NLr].set_title("via spots (%s): green free, dark no-via, grey copper" % r.get("via_cls", "via"), fontsize=9)
        axs[NLr].tick_params(labelsize=7)
    axs[0].set_ylabel("y (board mm)", fontsize=8)
    import matplotlib.patches as mp
    hs = [mp.Patch(color=pal[t], label=label(v)) for t, v in enumerate(top)]
    hs += [mp.Patch(color=base[OWN], label="own net"), mp.Patch(color=base[KEEP], label="keep-out"),
           mp.Patch(color=base[POUR], label="another net's pour"), mp.Patch(color=base[BARE], label="edge band / bare"),
           mp.Patch(color="#d9d9d9", label="other owners"), mp.Patch(color="#b8f0ff", label="explored"),
           mp.Patch(color="#00ff00", label="start"), mp.Patch(color="#ff00ff", label="goal")]
    fig.legend(handles=hs, loc="lower center", ncol=6, fontsize=7, bbox_to_anchor=(0.5, -0.17))
    fig.suptitle("%s  [%s class]  %s  from %s  (seed %s, capture %d)" % (r["short"], r["cls"], r["why"],
                 ",".join(r["src"][:3]) or "a track", r.get("seed", ""), r["seq"]), fontsize=10)
    fig.savefig(out, dpi=110, bbox_inches="tight")
    plt.close(fig)


def cmd_render(argv):
    d, outd = argv[0], argv[1]
    log = argv[argv.index("--log") + 1] if "--log" in argv else None
    nets = set(argv[argv.index("--nets") + 1].split(",")) if "--nets" in argv else None
    allc = "--all" in argv
    want = failed_in_log(log) if log else None
    os.makedirs(outd, exist_ok=True)
    by = captures(d)
    n = 0
    for net, lst in sorted(by.items()):
        if want is not None and net not in want:
            continue
        if nets is not None and net not in nets:
            continue
        for seq, fn, _ in (lst if allc else lst[-1:]):
            r = load(fn)
            safe = re.sub(r"[^A-Za-z0-9_+.-]", "_", net)
            out = os.path.join(outd, "%s%s.png" % (safe, ("_%d" % seq) if allc else ""))
            render_one(r, out)
            n += 1
    print("route_stamps: %d PNGs in %s" % (n, outd))


def cmd_walls(argv):
    C = argv[0]
    seeds = sorted(glob.glob(os.path.join(C, "s*")))
    seeds = [s for s in seeds if os.path.isfile(os.path.join(s, "log.txt"))]
    fails = {s: failed_in_log(os.path.join(s, "log.txt")) for s in seeds}
    need = int(argv[argv.index("--min-seeds") + 1]) if "--min-seeds" in argv else len(seeds)
    tally = collections.Counter(n for f in fails.values() for n in f)
    nets = sorted([n for n, c in tally.items() if c >= need], key=lambda n: (-tally[n], n))
    lines = ["# walls of the nets in pieces after the first pass in >= %d of %d seeds (%s)" % (need, len(seeds), C),
             "# per seed: the capture's reason, then the owners of blocked cells next to the explored cells (layer: owner"
             " cells)"]
    for net in nets:
        lines.append("%s  [%d/%d seeds]" % (net, tally[net], len(seeds)))
        for s in seeds:
            if net not in fails[s]:
                continue
            by = captures(os.path.join(s, "stamps"))
            lst = by.get(net, [])
            if not lst:
                lines.append("   %s: no capture" % os.path.basename(s))
                continue
            r = lst[-1][2]
            ws = "; ".join("%s %s" % (LN[int(L)].split(".")[0], ", ".join("%s %d" % (a, b) for a, b in w[:4]))
                           for L, w in sorted(r.get("walls", {}).items()))
            lines.append("   %s: %s from %s | %s" % (os.path.basename(s), r["why"], ",".join(r["src"][:3]) or "track",
                                                     ws or "no region (budget or no start cell)"))
    txt = "\n".join(lines) + "\n"
    if "--out" in argv:
        open(argv[argv.index("--out") + 1], "w").write(txt)
    sys.stdout.write(txt)


if __name__ == "__main__":
    if len(sys.argv) < 3 or sys.argv[1] not in ("render", "walls"):
        sys.exit(__doc__)
    {"render": cmd_render, "walls": cmd_walls}[sys.argv[1]](sys.argv[2:])
