#!/usr/bin/env python3
"""under_metal.py - copper of another net under a part's metal body, with solder mask as the only insulation (a release gate).

  python3 tools/under_metal.py [board.kicad_pcb]              the list; exit 1 if one is not in gen/board_info.UNDER_METAL
  python3 tools/under_metal.py --plant [board.kicad_pcb]      the self-test: a via of another net put under each kind of body is found

Solder mask is a coat of paint, thinnest on a via's rim, and jacks and cans are pressed on by hands and cables (the rule: ai-pcb-design,
"No track of another net under a connector's metal shell").  BODY gives the metal that lies on the board, from the makers' drawings and
solid models, in the footprint's own axes; NEAR is how far a hand-fitted or reflowed body may sit off its place.  A body that stands
clear of the board on legs is not here (Samtec's MMCX-J-P-X-ST-SM1: 0.7 mm of air).  A line that leaves a jack's own pin has to pass
under the body's rim: it is listed ("its own line") and does not fail.  UNDER_METAL = {(ref, net's last part): why it is no danger}; an
entry that matches nothing fails too, and one that begins with "beside" accepts nothing that reaches under the metal.  Shared with the other board.
"""
import os, sys, subprocess
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(ROOT, "gen")]
if __name__ == "__main__" and "--inside" not in sys.argv:
    import kienv
    sys.exit(subprocess.call(kienv.python() + [os.path.abspath(__file__), "--inside"] + sys.argv[1:], cwd=ROOT))
import math
import pcbnew
import board_info as BI

NEAR = 0.20         # mm
# kind, face ("own": the part's side; "both"), what it is, and the metal: ("square", side, hole radius), ("frame", x, y, wall) or ("disc", radius, hole)
BODY = {
    "MMCX_BWMMCX-KE_Vertical": ("own", "jack body, flat on the board", ("square", 3.6, 1.15)),
    "SMA_BWSMA-KWE-Z001": ("own", "jack body, flat on the board", ("square", 6.0, 2.30)),
    "Harwin_S03-15100300_Ring0.6mm": ("own", "shield can's wall", ("frame", 15.0, 10.0, 0.15)),
    "MountingHole_3.2mm_M3_Pad_Via": ("both", "M3 washer or standoff, 7 mm", ("disc", 3.5, 1.6)),
    "MountingHole_2.2mm_M2_Pad_Via": ("both", "M2 washer or standoff, 5 mm", ("disc", 2.5, 1.1)),
}
MM = pcbnew.FromMM


def poly(points, c, ang):
    s = pcbnew.SHAPE_POLY_SET(); s.NewOutline()
    for x, y in points:
        p = pcbnew.VECTOR2I(MM(x), MM(y)); p = p.Rotate(ang) if hasattr(p, "Rotate") else p
        s.Append(int(c.x + p.x), int(c.y + p.y))
    return s


def ring(r, n=72):
    return [(r * math.cos(2 * math.pi * i / n), r * math.sin(2 * math.pi * i / n)) for i in range(n)]


def body(f, grow=0.0):
    """The metal on the board, `grow` mm larger all round, in the board's axes."""
    kind = BODY[str(f.GetFPID().GetLibItemName())][2]
    if kind[0] in ("square", "disc") and str(f.GetFPID().GetLibItemName()).startswith("SMA"):
        c = [p for p in f.Pads() if p.GetNumber() == "1"][0].GetPosition()      # the pin is the body's centre
    else:
        c = f.GetPosition()
    a = f.GetOrientation()
    if kind[0] == "frame":
        x, y, w = kind[1] / 2, kind[2] / 2, kind[3] / 2 + grow
        s = poly([(-x - w, -y - w), (x + w, -y - w), (x + w, y + w), (-x - w, y + w)], c, a)
        s.BooleanSubtract(poly([(-x + w, -y + w), (x - w, -y + w), (x - w, y - w), (-x + w, y - w)], c, a))
        return s
    out = kind[1] / 2 + grow if kind[0] == "square" else kind[1] + grow
    s = poly([(-out, -out), (out, -out), (out, out), (-out, out)] if kind[0] == "square" else ring(out), c, a)
    if kind[2] - grow > 0:
        s.BooleanSubtract(poly(ring(kind[2] - grow), c, a))
    return s


def find(b):
    """[(ref, layer, net, kind, x, y, mm2 under the body as drawn, mm2 with NEAR, bare)], and how many bodies were looked at."""
    out, n = [], 0
    for f in b.GetFootprints():
        name = str(f.GetFPID().GetLibItemName())
        if name not in BODY:
            continue
        own = {p.GetNetname() for p in f.Pads()} - {""}
        side = pcbnew.B_Cu if f.IsFlipped() else pcbnew.F_Cu
        for lay in ((pcbnew.F_Cu, pcbnew.B_Cu) if BODY[name][0] == "both" else (side,)):
            n += 1
            m0, m1 = body(f), body(f, NEAR)
            jack = "jack" in BODY[name][1]
            metal = {p.GetNetname() for p in f.Pads() if p.GetNumber() != "1"} if jack else own
            pin = {p.GetNetname() for p in f.Pads() if p.GetNumber() == "1"} if jack else set()

            def look(item, net, kind, at, bare):
                if net in metal or not net:
                    return
                s = pcbnew.SHAPE_POLY_SET(); item(s)
                a1 = pcbnew.SHAPE_POLY_SET(s); a1.BooleanIntersection(m1)
                if a1.Area() < 1e3:
                    return
                s.BooleanIntersection(m0)
                out.append((f.GetReference(), b.GetLayerName(lay), net, kind, round(at.x / 1e6, 3), round(at.y / 1e6, 3),
                            s.Area() / 1e12, a1.Area() / 1e12, bare, net in pin))
            for t in b.GetTracks():
                via = t.Type() == pcbnew.PCB_VIA_T
                if (via or t.GetLayer() == lay) and t.GetBoundingBox().Intersects(m1.BBox()):
                    look(lambda s: t.TransformShapeToPolygon(s, lay, 0, 5000, pcbnew.ERROR_OUTSIDE), t.GetNetname(), "via" if via else "track", t.GetPosition(), False)
            for z in b.Zones():
                if z.IsOnLayer(lay) and not z.GetIsRuleArea() and z.HasFilledPolysForLayer(lay):
                    look(lambda s: s.BooleanAdd(z.GetFilledPolysList(lay)), z.GetNetname(), "pour", f.GetPosition(), False)
            for g in b.GetFootprints():
                for p in g.Pads():
                    if g is not f and g.GetReference() != f.GetReference() and p.IsOnLayer(lay) and p.GetBoundingBox().Intersects(m1.BBox()):
                        look(lambda s: p.TransformShapeToPolygon(s, lay, 0, 5000, pcbnew.ERROR_OUTSIDE), p.GetNetname(),
                             "pad %s.%s" % (g.GetReference(), p.GetNumber()), p.GetPosition(), True)
    return out, n


def main():
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    b = pcbnew.LoadBoard(a[0] if a else os.path.join(ROOT, BI.PCB))
    if "--plant" in sys.argv:
        kinds, missed, n = {}, [], 0
        for f in b.GetFootprints():
            kinds.setdefault(str(f.GetFPID().GetLibItemName()), f)
        net = [x for x in b.GetNetsByName().values() if x.GetNetname() not in ("", "GND")][0]
        for name in BODY:
            if name in kinds:
                m = body(kinds[name]); o = m.Outline(0); p = o.CPoint(0)      # a corner of the metal, moved a little inwards
                c = m.BBox().Centre()
                v = pcbnew.PCB_VIA(b); v.SetPosition(pcbnew.VECTOR2I(int(p.x + 0.05 * (c.x - p.x)), int(p.y + 0.05 * (c.y - p.y))))
                v.SetDrill(MM(0.25)); v.SetWidth(MM(0.45)); v.SetNet(net); b.Add(v); n += 1
                if not [r for r in find(b)[0] if r[0] == kinds[name].GetReference() and r[2] == net.GetNetname() and r[3] == "via"]:
                    missed.append(name)
                b.Delete(v)
        print("under_metal --plant: %d kinds of body, a via of another net under each: %s" % (n, "MISSED " + " ".join(missed) if missed else "all found" if n else "NOTHING PLANTED"))
        return 1 if missed or not n else 0
    rows, n = find(b)
    ok, used, bad = getattr(BI, "UNDER_METAL", {}), set(), []
    for r in sorted(rows):
        key = (r[0], r[2].split("/")[-1])
        why = "its own line" if r[9] and not r[8] else "accepted: " + ok[key] if key in ok else "NOT ACCEPTED"
        if why.startswith("accepted: beside") and r[6] > 0.0005:
            why = "NOT ACCEPTED: its entry allows it beside the metal only"
        used.add(key)
        bad += [r] if why.startswith("NOT ACCEPTED") else []
        print("%-5s %-5s %-14s %-12s at (%.2f, %.2f)  %.3f mm2 under it, %.3f within %.1f mm%s  %s" % (
            r[0], r[1], key[1], *r[3:8], NEAR, "  BARE" if r[8] else "", why))
    stale = sorted(k for k in ok if k not in used)
    if stale and not a:
        print("UNDER_METAL names what is not there: %s" % stale)
    print("under_metal: %d metal faces, %d pieces of other copper under or within %.1f mm of them: %d jacks' own lines, %d accepted, %d not: %s" % (
        n, len(rows), NEAR, sum(1 for r in rows if r[9] and not r[8]), len(rows) - len(bad) - sum(1 for r in rows if r[9] and not r[8]), len(bad),
        "FAILED" if bad or not n or (stale and not a) else "ok"))
    return 1 if bad or not n or (stale and not a) else 0


if __name__ == "__main__":
    sys.exit(main())
