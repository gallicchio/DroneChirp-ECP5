#!/usr/bin/env python3
"""extract.py - dump a routed (or planned) board's copper for the power-integrity models (sim/pi/).

Runs under KiCad 10's own Python (it needs pcbnew; tools/kienv.py finds it):

    ~/.local/kicad10/AppDir/AppRun python3.11 sim/pi/extract.py BOARD.kicad_pcb build/pi/NAME.json

Writes, in millimetres in the design frame (tools/board_frame.py: the outline's corner at (25, 25)):
  layers    the copper layers in stack order (F.Cu, In1.Cu, ... B.Cu)
  outline   the board's outline polygons (Edge.Cuts), each [outline, hole, hole...]
  zones     each filled zone: net, layer, name, and its filled polygons, each [outline, hole, hole...]
  tracks    [net, layer, x1, y1, x2, y2, width]; arcs as three-point polylines split into chords
  vias      [net, x, y, drill, diameter, top layer, bottom layer]
  pads      ref, number, net, x, y, the copper layers it is on, drill, SMD or not, and its copper polygon
  fps       ref, value, footprint id, x, y, rotation, side

Nothing in gen/ or hardware/ is written.  The models read the JSON with plain numpy (sim/pi/geom.py).
"""
import json
import math
import os
import sys

import pcbnew

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "tools"))
import board_frame as BF        # noqa: E402  (2026-12-01) the board is opened in the design frame, as all of sim/ reads it

MM = 1e-6


def pts(chain):
    return [[round(chain.CPoint(i).x * MM, 4), round(chain.CPoint(i).y * MM, 4)] for i in range(chain.PointCount())]


def polyset(ps):
    out = []
    for i in range(ps.OutlineCount()):
        rings = [pts(ps.Outline(i))]
        for h in range(ps.HoleCount(i)):
            rings.append(pts(ps.Hole(i, h)))
        out.append(rings)
    return out


def main(pcb, dst):
    b = BF.load(pcb)             # in memory at the design frame's place, wherever the file's board sits on its page
    stack = list(b.GetEnabledLayers().CuStack())
    name = {l: b.GetLayerName(l) for l in stack}
    order = [name[l] for l in stack]

    outline = pcbnew.SHAPE_POLY_SET()
    try:
        b.GetBoardPolygonOutlines(outline)
    except TypeError:
        b.GetBoardPolygonOutlines(outline, True)
    data = dict(pcb=pcb, layers=order, outline=polyset(outline), zones=[], tracks=[], vias=[], pads=[], fps=[])

    for z in b.Zones():
        if not z.GetNetname() or z.GetIsRuleArea():
            continue
        for l in z.GetLayerSet().CuStack():
            if not z.IsFilled():
                continue
            fp = z.GetFilledPolysList(l)
            data["zones"].append(dict(net=z.GetNetname(), layer=name[l], name=z.GetZoneName(),
                                      priority=z.GetAssignedPriority(), polys=polyset(fp)))

    for t in b.GetTracks():
        if isinstance(t, pcbnew.PCB_VIA):
            data["vias"].append([t.GetNetname(), round(t.GetPosition().x * MM, 4), round(t.GetPosition().y * MM, 4),
                                 round(t.GetDrillValue() * MM, 4), round(t.GetWidth(pcbnew.F_Cu) * MM, 4),
                                 name.get(t.TopLayer(), "F.Cu"), name.get(t.BottomLayer(), "B.Cu")])
        elif isinstance(t, pcbnew.PCB_ARC):
            c, r = t.GetCenter(), t.GetRadius()
            a0 = math.atan2(t.GetStart().y - c.y, t.GetStart().x - c.x)
            a1 = math.atan2(t.GetEnd().y - c.y, t.GetEnd().x - c.x)
            am = math.atan2(t.GetMid().y - c.y, t.GetMid().x - c.x)
            # walk from a0 through am to a1
            def unwrap(a, ref):
                while a - ref > math.pi:
                    a -= 2 * math.pi
                while a - ref < -math.pi:
                    a += 2 * math.pi
                return a
            am = unwrap(am, a0)
            a1 = unwrap(a1, am)
            n = max(2, int(abs(a1 - a0) / (math.pi / 16)) + 1)
            prev = None
            for k in range(n + 1):
                a = a0 + (a1 - a0) * k / n
                p = (c.x + r * math.cos(a), c.y + r * math.sin(a))
                if prev:
                    data["tracks"].append([t.GetNetname(), name[t.GetLayer()], round(prev[0] * MM, 4),
                                           round(prev[1] * MM, 4), round(p[0] * MM, 4), round(p[1] * MM, 4),
                                           round(t.GetWidth() * MM, 4)])
                prev = p
        else:
            data["tracks"].append([t.GetNetname(), name[t.GetLayer()], round(t.GetStart().x * MM, 4),
                                   round(t.GetStart().y * MM, 4), round(t.GetEnd().x * MM, 4),
                                   round(t.GetEnd().y * MM, 4), round(t.GetWidth() * MM, 4)])

    for f in b.GetFootprints():
        side = "B" if f.GetLayer() == pcbnew.B_Cu else "F"
        data["fps"].append(dict(ref=f.GetReference(), value=f.GetValue(), fpid=f.GetFPIDAsString(),
                                x=round(f.GetPosition().x * MM, 4), y=round(f.GetPosition().y * MM, 4),
                                rot=f.GetOrientationDegrees(), side=side))
        for p in f.Pads():
            cu = [name[l] for l in p.GetLayerSet().CuStack() if l in name]
            if not cu:
                continue
            try:
                poly = p.GetEffectivePolygon(stack[stack.index(p.GetLayerSet().CuStack()[0])], pcbnew.ERROR_INSIDE)
                ring = pts(poly.Outline(0)) if poly.OutlineCount() else []
            except Exception:
                ring = []
            d = p.GetDrillSize()
            data["pads"].append(dict(ref=f.GetReference(), num=p.GetNumber(), net=p.GetNetname(),
                                     x=round(p.GetPosition().x * MM, 4), y=round(p.GetPosition().y * MM, 4),
                                     layers=cu, drill=[round(d.x * MM, 4), round(d.y * MM, 4)],
                                     smd=p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD, poly=ring))
    json.dump(data, open(dst, "w"))
    print("%s: %d zones, %d tracks, %d vias, %d pads, %d footprints -> %s" % (
        pcb, len(data["zones"]), len(data["tracks"]), len(data["vias"]), len(data["pads"]), len(data["fps"]), dst))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
