"""in4_dump.py BOARD OUT.json (KiCad python): zones, tracks, vias and pads of a board in the placement frame, for
tools/in4_plan_fill.py and for measuring what stands on In4 (Layout agent 11, long-nets and rails helper)."""
import sys, json, collections, pcbnew
b = pcbnew.LoadBoard(sys.argv[1])
out = sys.argv[2]
# (ECP5 layout agent 12, rails helper) the placement frame's (0, 0) asked of the file (tools/board_frame.origin): boards
# from trees with the 2026-12-01 sheet sit at (30, 97), older ones at (25, 105)
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "gen"))
import board_frame as BF, board_info as BI
ox, oy = BF.origin(sys.argv[1], BI)
mm = pcbnew.ToMM
zones = []
for z in b.Zones():
    if z.GetIsRuleArea():
        continue
    o = z.Outline()
    pts = [(round(mm(o.CVertex(i).x) - ox, 2), round(mm(o.CVertex(i).y) - oy, 2)) for i in range(o.TotalVertices())]
    for lid in z.GetLayerSet().Seq():
        try:
            area = z.GetFilledPolysList(lid).Area() / 1e12
        except Exception:
            area = -1
        zones.append(dict(net=z.GetNetname(), layer=b.GetLayerName(lid), name=z.GetZoneName(), prio=z.GetAssignedPriority(),
                          pts=pts, area=round(area, 2)))
tr = collections.defaultdict(float)
segs = []
vias = []
for t in b.GetTracks():
    if t.GetClass() == "PCB_VIA":
        p = t.GetPosition()
        vias.append((round(mm(p.x) - ox, 3), round(mm(p.y) - oy, 3), mm(t.GetWidth(pcbnew.F_Cu)), mm(t.GetDrill()), t.GetNetname()))
        continue
    a, e = t.GetStart(), t.GetEnd()
    L = b.GetLayerName(t.GetLayer())
    ln = mm(t.GetLength())
    tr[(t.GetNetname(), L)] += ln
    segs.append((L, round(mm(a.x) - ox, 3), round(mm(a.y) - oy, 3), round(mm(e.x) - ox, 3), round(mm(e.y) - oy, 3), mm(t.GetWidth()), t.GetNetname()))
pads = []
for fp in b.GetFootprints():
    for p in fp.Pads():
        c = p.GetPosition()
        bb = p.GetBoundingBox()
        pads.append((fp.GetReference(), p.GetNumber(), round(mm(c.x) - ox, 3), round(mm(c.y) - oy, 3), p.GetNetname(),
                     "B" if fp.GetLayer() == pcbnew.B_Cu else "F", round(mm(bb.GetWidth()), 3), round(mm(bb.GetHeight()), 3),
                     p.GetPinType(), p.GetPinFunction(), fp.GetValue(), int(p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH)))
json.dump(dict(zones=zones, tracks={"%s|%s" % k: round(v, 2) for k, v in tr.items()}, segs=segs, vias=vias, pads=pads), open(out, "w"))
print(len(zones), "zone-layers", len(segs), "tracks", len(vias), "vias", len(pads), "pads")
