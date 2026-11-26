#!/usr/bin/env python3
"""window_diff.py - does a new board change the copper inside an EM region model's window?  (S2c, 2026-11-26)

The region models (bank_leak.py's banks, strip_iso.py's GNSS strip and fan-out) are built from one board.  When a board
is re-routed, the EM runs need repeating only where the copper they saw has changed.  For each window, plus em_region's
2 mm buffer (copper there is in the model as laid), this compares two boards:
- tracks (layer, net, both ends, width), vias (position, size, net), pads (every pad, em_region.dropped_pads's too:
  position, size, net);
- the zone fills, per layer: the area of their symmetric difference inside the window (mm^2).

    ~/.local/micromamba/envs/em/bin/python sim/em_region/window_diff.py OLD.kicad_pcb NEW.kicad_pcb [--pod]
Prints a table and writes build/window_diff.json.
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SIM = os.path.dirname(HERE)
ROOT = os.path.dirname(SIM)
for p in (HERE, SIM, os.path.join(SIM, "integrated_filters"), os.path.join(ROOT, "gen")):
    sys.path.insert(0, p)
import em_region as ER          # noqa: E402
import extract_rf as X          # noqa: E402

BUFFER = 2.0
LAYERS = ["F.Cu", "In1.Cu", "In2.Cu", "In3.Cu", "In4.Cu", "B.Cu"]


def pod_windows(board):
    """The pod's windows as its region models compute them (bank_leak.model's, strip_iso's)."""
    import as_laid_rows as AL
    import bank as BK
    import bank_leak as BL
    import tx_path_12g as TP
    AL.F = TP.F12
    bd, res, rows_file, through = TP.setup_cached(board) if os.path.abspath(board) == os.path.abspath(TP.COPY) else \
        _setup_nocopy(TP, board)
    out = {}
    for ch in "AB":
        h = AL.CH_REF[ch]
        rows = [AL.Row(bd, r, ch, res, rows_file, through) for r in BK.ORDER]
        refs = set()
        for r in rows:
            refs |= BL.row_refs(r)
        P = bd.B["pads"]
        sw = {"U%s06" % h, "U%s07" % h}
        xs = [P[k]["x"] for k in P if k[0] in refs | sw]
        ys = [P[k]["y"] for k in P if k[0] in refs | sw]
        out["bank" + ch] = (min(xs) - 1.5, min(ys) - 1.5, max(xs) + 1.5, max(ys) + 1.5)
    out["gnss"] = (28.0, 52.0, 68.0, 93.0)
    out["fanout"] = (56.0, 80.0, 74.0, 98.0)
    return out


def _setup_nocopy(TP, board):
    """tx_path_12g.setup without its copy to TP.COPY (the EM models' board must not be replaced)."""
    import bank as BK
    import as_laid_rows as AL
    bd = X.Board(board)
    res = json.load(open(os.path.join(SIM, "integrated_filters", "results.json")))
    rows_file = json.load(open(AL.ROWS_FILE))
    through = {}
    for ref, fp in bd.B["fps"].items():
        if fp["value"] in BK.INLINE_PARTS:
            i, o = BK.INLINE_PARTS[fp["value"]]
            through[ref] = {i: o, o: i}
    return bd, res, rows_file, through


def items(path, win):
    from shapely.geometry import Polygon, box
    from shapely.ops import unary_union
    B = X.load(path)
    x0, y0, x1, y1 = win[0] - BUFFER, win[1] - BUFFER, win[2] + BUFFER, win[3] + BUFFER
    inside = lambda x, y: x0 <= x <= x1 and y0 <= y <= y1
    r = lambda v: round(float(v), 3)
    segs = {(s["layer"], s["net"], tuple(sorted(((r(s["a"][0]), r(s["a"][1])), (r(s["b"][0]), r(s["b"][1]))))), r(s["w"]))
            for s in B["segs"] if inside(*s["a"]) or inside(*s["b"])}
    vias = {(r(v["x"]), r(v["y"]), r(v["size"]), v["net"]) for v in B["vias"] if inside(v["x"], v["y"])}
    pads = {(k[0], k[1], r(p["x"]), r(p["y"]), r(p["w"]), r(p["h"]), p["net"]) for k, p in B["pads"].items()
            if inside(p["x"], p["y"])}
    try:
        for k, p in ER.dropped_pads(path).items():
            if inside(p["x"], p["y"]):
                pads.add((k[0], k[1], r(p["x"]), r(p["y"]), r(p.get("w", 0)), r(p.get("h", 0)), p.get("net")))
    except Exception as e:                                    # the dropped pads are copper the models add back
        print("window_diff: dropped_pads(%s) failed: %s" % (os.path.basename(path), e))
    clip = box(x0, y0, x1, y1)
    fills = {}
    for la in LAYERS:
        polys = []
        for z in B["fills"]:
            if z["layer"] != la:
                continue
            p = Polygon(z["pts"])
            if not p.is_valid:
                p = p.buffer(0)
            if p.intersects(clip):
                polys.append(p.intersection(clip))
        fills[la] = unary_union(polys) if polys else Polygon()
    return dict(segs=segs, vias=vias, pads=pads, fills=fills)


def compare(old, new, windows):
    out = {}
    for name, win in windows.items():
        a, b = items(old, win), items(new, win)
        d = dict(window=win)
        for k in ("segs", "vias", "pads"):
            d[k] = dict(removed=len(a[k] - b[k]), added=len(b[k] - a[k]), same=len(a[k] & b[k]))
        d["fill_xor_mm2"] = {la: round(float(a["fills"][la].symmetric_difference(b["fills"][la]).area), 3) for la in LAYERS}
        d["changed"] = any(d[k]["removed"] or d[k]["added"] for k in ("segs", "vias", "pads")) or \
            any(v > 0.01 for v in d["fill_xor_mm2"].values())
        nets = sorted({s[1] for s in (a["segs"] ^ b["segs"])} | {v[3] for v in (a["vias"] ^ b["vias"])})
        d["nets_touched"] = [n.split("/")[-1] for n in nets][:40]
        out[name] = d
        print("%-7s %s  tracks -%d/+%d  vias -%d/+%d  pads -%d/+%d  fill xor %s  nets %s" % (
            name, "CHANGED" if d["changed"] else "same   ", d["segs"]["removed"], d["segs"]["added"], d["vias"]["removed"],
            d["vias"]["added"], d["pads"]["removed"], d["pads"]["added"],
            {k: v for k, v in d["fill_xor_mm2"].items() if v > 0.01}, d["nets_touched"][:8]), flush=True)
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("old")
    ap.add_argument("new")
    ap.add_argument("--out", default=os.path.join(ROOT, "build", "window_diff.json"))
    a = ap.parse_args()
    wins = pod_windows(a.old)
    res = compare(a.old, a.new, wins)
    json.dump(dict(old=os.path.abspath(a.old), new=os.path.abspath(a.new), buffer_mm=BUFFER, windows=res),
              open(a.out, "w"), indent=1, default=str)
