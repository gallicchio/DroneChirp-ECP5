#!/usr/bin/env python3
"""Draw a window of a board's copper, layer by layer, with the nets named (layout agent 4, 2026-11-26).

    python3 tools/route_view.py BOARD X0 Y0 X1 Y1 OUT.png [--layers F,In2,B,In3] [--hl NET,NET...] [--labels]

Board mm in the placement's frame (a .kicad_pcb's page coordinates less gen/board_info.ORIGIN), x right, y down.
Pads are filled (ground green, supplies red, others tan), tracks drawn at width (highlighted nets in colour, the rest
grey; --hl takes short names or regexes), vias as rings.  One panel a layer.  KiCad's Python dumps the geometry
(this script relaunched inside it), the system Python draws it.
"""
import json, os, re, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "gen"))

LAYER = {"F": "F.Cu", "In1": "In1.Cu", "In2": "In2.Cu", "In3": "In3.Cu", "In4": "In4.Cu", "In5": "In5.Cu",
         "In6": "In6.Cu", "B": "B.Cu"}


def dump(board, box, out):
    import pcbnew
    import board_info as BI
    import board_frame as BF        # (2026-12-01: the file says where its board sits on its page)
    ox, oy = BF.origin(board, BI)
    x0, y0, x1, y1 = box
    b = pcbnew.LoadBoard(board)
    mm = pcbnew.ToMM

    def inb(x, y, m=1.0):
        return x0 - m <= x <= x1 + m and y0 - m <= y <= y1 + m
    tr, vi, pa = [], [], []
    for t in b.GetTracks():
        if t.GetClass() == "PCB_VIA":
            p = t.GetPosition()
            x, y = mm(p.x) - ox, mm(p.y) - oy
            if inb(x, y):
                vi.append((x, y, mm(t.GetWidth(pcbnew.F_Cu)), t.GetNetname()))
            continue
        a, e = t.GetStart(), t.GetEnd()
        xa, ya, xb, yb = mm(a.x) - ox, mm(a.y) - oy, mm(e.x) - ox, mm(e.y) - oy
        if inb(xa, ya) or inb(xb, yb):
            tr.append((b.GetLayerName(t.GetLayer()), xa, ya, xb, yb, mm(t.GetWidth()), t.GetNetname()))
    for fp in b.GetFootprints():
        p = fp.GetPosition()
        if not inb(mm(p.x) - ox, mm(p.y) - oy, 6.0):
            continue
        for pad in fp.Pads():
            c = pad.GetPosition()
            x, y = mm(c.x) - ox, mm(c.y) - oy
            if not inb(x, y):
                continue
            bb = pad.GetBoundingBox()
            w, h = mm(bb.GetWidth()), mm(bb.GetHeight())
            lays = [n for n in LAYER.values() if pad.IsOnLayer(b.GetLayerID(n))]
            pa.append((x, y, w, h, lays, pad.GetNetname(), "%s.%s" % (fp.GetReference(), pad.GetNumber())))
    json.dump({"tracks": tr, "vias": vi, "pads": pa}, open(out, "w"))


def main():
    a = sys.argv[1:]
    if a and a[0] == "--dump":
        dump(a[1], tuple(map(float, a[2:6])), a[6])
        return
    board, box, out = a[0], tuple(map(float, a[1:5])), a[5]
    layers = (a[a.index("--layers") + 1] if "--layers" in a else "F,In2,B,In3").split(",")
    hl = [re.compile(h) for h in (a[a.index("--hl") + 1].split(",") if "--hl" in a else [])]
    labels = "--labels" in a
    import kienv
    tmp = tempfile.NamedTemporaryFile(suffix=".json", delete=False).name
    subprocess.run(kienv.python() + [os.path.abspath(__file__), "--dump", os.path.abspath(board)] + list(map(str, box))
                   + [tmp], cwd=ROOT, check=True)
    d = json.load(open(tmp))
    os.unlink(tmp)
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle, Circle
    x0, y0, x1, y1 = box
    n = len(layers)
    sc = 7.0 / max(1.0, (y1 - y0))
    fig, axs = plt.subplots(1, n, figsize=(max(4.0, (x1 - x0) * sc) * n + 1, 7.5), squeeze=False)
    pal = ["#d62728", "#1f77b4", "#9467bd", "#ff7f0e", "#17becf", "#e377c2", "#8c564b", "#bcbd22"]

    def short(nn):
        return nn.split("/")[-1]

    def col(nn):
        s = short(nn)
        for i, h in enumerate(hl):
            if h.search(s):
                return pal[i % len(pal)]
        return None
    for ax, ln in zip(axs[0], layers):
        L = LAYER[ln]
        for x, y, w, h, lays, net, name in d["pads"]:
            if L not in lays:
                continue
            c = col(net) or ("#7fbf7f" if short(net) == "GND" else "#f08080" if short(net).startswith("+") else "#e0c8a0")
            ax.add_patch(Rectangle((x - w / 2, y - h / 2), w, h, color=c, alpha=0.8, lw=0))
            if labels:
                ax.text(x, y, name, fontsize=3, ha="center", va="center")
        for lay, xa, ya, xb, yb, w, net in d["tracks"]:
            if lay != L:
                continue
            c = col(net) or "#909090"
            ax.plot([xa, xb], [ya, yb], color=c, lw=max(0.3, w * 72 * sc * 1.0 / 1.0 * 0.9), solid_capstyle="round",
                    alpha=0.9)
        for x, y, w, net in d["vias"]:
            c = col(net) or "#404040"
            ax.add_patch(Circle((x, y), w / 2, fill=False, ec=c, lw=0.6))
        ax.set_xlim(x0, x1)
        ax.set_ylim(y1, y0)
        ax.set_aspect("equal")
        ax.set_title(L, fontsize=9)
        ax.tick_params(labelsize=7)
    if hl:
        import matplotlib.patches as mp
        fig.legend(handles=[mp.Patch(color=pal[i % len(pal)], label=h.pattern) for i, h in enumerate(hl)],
                   loc="lower center", ncol=min(8, len(hl)), fontsize=7)
    fig.suptitle("%s  (%.1f, %.1f)-(%.1f, %.1f)" % (os.path.basename(os.path.dirname(os.path.abspath(board))) + "/"
                 + os.path.basename(board), x0, y0, x1, y1), fontsize=9)
    fig.savefig(out, dpi=140, bbox_inches="tight")
    print("route_view: %s" % out)


if __name__ == "__main__":
    main()
