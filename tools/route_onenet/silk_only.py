#!/usr/bin/env python3
"""tools/route_onenet/silk_only.py IN.kicad_pcb OUT.kicad_pcb: the silkscreen of a routed board laid again by gen/silk.py (the jacks' labels, the board's own
block, the names of connectors, lights and test pads, the pins of the JST-GH ports, the references), and nothing else.

KiCad's Python.  No track, via, pad, pour, footprint place or rule is touched; it counts them before and after and stops at any difference.
Run it last, after tools/route_onenet/edge.py: labels keep clear of the outline as it is."""
import os, sys
M = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path[:0] = [M + "/gen", M + "/tools"]
import pcbnew                                                                 # noqa: E402
import silk                                                                   # noqa: E402


def copper(b):
    t = sorted((x.GetClass(), x.GetNetname(), x.GetLayer(), x.GetStart().x, x.GetStart().y, x.GetEnd().x, x.GetEnd().y, x.GetWidth() if
                x.GetClass() != "PCB_VIA" else x.GetDrillValue()) for x in b.GetTracks())
    p = sorted((f.GetReference(), q.GetNumber(), q.GetPosition().x, q.GetPosition().y, q.GetNetname()) for f in b.GetFootprints() for q in f.Pads())
    z = sorted((z.GetNetname(), z.GetZoneName(), z.GetFilledArea()) for z in b.Zones())
    return t, p, z


src, dst = sys.argv[1:3]
b = pcbnew.LoadBoard(src)
before = copper(b)
pcbnew.KIID.SeedGenerator(20261225)
# drawing texts that are not printed, kept inside the sheet that hugs the board (tools/pcb_check.py): the stack-up note stands on the board's own area,
# and a value longer than the board has room for beside its part is not shown on the assembly drawing
for d in b.GetDrawings():
    if d.GetClass() == "PCB_TEXT" and d.GetText().startswith("STACK-UP"):
        d.SetPosition(pcbnew.VECTOR2I_MM(32.0, 60.0))
for f in b.GetFootprints():
    if len(f.GetValue()) > 30:
        f.Value().SetVisible(False)
silk.tidy_silk(b)
if copper(b) != before:
    raise SystemExit("silk_only: the copper changed: not saved")
b.Save(dst)
print("silk_only: copper the same (%d tracks and vias, %d pads, %d pours)" % tuple(map(len, before)))
