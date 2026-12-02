#!/usr/bin/env python3
"""Every footprint's courtyard boxes, from a board file, for tools/make_placement.py's overlap check.

    KiCad's Python:  tools/route_courtyards.py BOARD.kicad_pcb [OUT.json]      (default OUT: build/courtyards.json)

(Layout agent 11, 2026-12-01; Layout agent 8's long-nets helper's build/la8/long/dump_courtyards.py, moved into tools/.)
{ref: {"at": [x, y], "rot": deg, "side": "F"|"B", "tht": bool, "cy": {"F": [x0, y0, x1, y1], "B": [...]}}}, placement
mm, each box relative to the footprint's position as it stands.  The board's place on its page is asked of the file
(tools/board_frame.py), not assumed."""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(ROOT, "gen")]
import pcbnew
import board_frame as BF
import board_info as BI

src = sys.argv[1]
dst = sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, "build", "courtyards.json")
ox, oy = BF.origin(src, BI)
b = pcbnew.LoadBoard(src)
out = {}
for fp in b.GetFootprints():
    p = fp.GetPosition()
    x, y = pcbnew.ToMM(p.x) - ox, pcbnew.ToMM(p.y) - oy
    rec = {"at": [x, y], "rot": fp.GetOrientationDegrees(), "side": "B" if fp.IsFlipped() else "F",
           "tht": bool(fp.GetAttributes() & pcbnew.FP_THROUGH_HOLE), "cy": {}}
    for nm, L in (("F", pcbnew.F_CrtYd), ("B", pcbnew.B_CrtYd)):
        c = fp.GetCourtyard(L)
        if c.OutlineCount():
            bb = c.BBox()
            rec["cy"][nm] = [pcbnew.ToMM(bb.GetX()) - ox - x, pcbnew.ToMM(bb.GetY()) - oy - y,
                             pcbnew.ToMM(bb.GetRight()) - ox - x, pcbnew.ToMM(bb.GetBottom()) - oy - y]
    out[fp.GetReference()] = rec
json.dump(out, open(dst, "w"))
print("%d footprints' courtyards from %s -> %s" % (len(out), os.path.basename(src), os.path.relpath(dst, ROOT)))
