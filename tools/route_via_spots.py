"""(Layout agent 10) via_spots.py BOARD X Y R0 R1 [PAD DRILL] [--near X2 Y2 R2a R2b]: GND via spots clear of every other
net's copper (pads, tracks, vias on every copper layer; 0.15 mm, the hole rule 0.25 mm), R0-R1 mm from (X, Y) (and
R2a-R2b from (X2, Y2)).  KiCad python.  Board frame = KiCad - board_info.ORIGIN."""
import math, os, sys
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path[:0] = [os.path.join(ROOT, "gen")]
import pcbnew
import board_info as BI
a = sys.argv[1:]
near = None
if "--near" in a:
    i = a.index("--near"); near = [float(v) for v in a[i + 1:i + 5]]; a = a[:i]
B = a[0]; X, Y, R0, R1 = map(float, a[1:5]); PAD = float(a[5]) if len(a) > 5 else 0.45; DR = float(a[6]) if len(a) > 6 else 0.25
sys.path.insert(0, os.path.join(ROOT, "tools"))
import board_frame as BF            # (2026-12-01: the file says where its board sits on its page)
b = pcbnew.LoadBoard(B); ox, oy = BF.origin(B, BI); F = pcbnew.FromMM
cu = [b.GetLayerID(n) for n in ("F.Cu", "In1.Cu", "In2.Cu", "In3.Cu", "In4.Cu", "In5.Cu", "In6.Cu", "B.Cu") if b.GetLayerID(n) >= 0]
items = []
box = pcbnew.BOX2I(pcbnew.VECTOR2I(F(X + ox - 3), F(Y + oy - 3)), pcbnew.VECTOR2I(F(6), F(6)))
for t in b.GetTracks():
    if t.GetNetname() == "GND" or not t.GetBoundingBox().Intersects(box):
        continue
    items.append(t)
pads = [p for fp in b.GetFootprints() for p in fp.Pads() if p.GetNetname() != "GND" and p.GetBoundingBox().Intersects(box)]
drills = [(pcbnew.ToMM(t.GetPosition().x) - ox, pcbnew.ToMM(t.GetPosition().y) - oy, pcbnew.ToMM(t.GetDrillValue()) / 2)
          for t in b.GetTracks() if t.GetClass() == "PCB_VIA" and t.GetBoundingBox().Intersects(box)]
drills += [(pcbnew.ToMM(p.GetPosition().x) - ox, pcbnew.ToMM(p.GetPosition().y) - oy, pcbnew.ToMM(p.GetDrillSize().x) / 2)
           for fp in b.GetFootprints() for p in fp.Pads() if p.GetDrillSize().x > 0 and p.GetBoundingBox().Intersects(box)]
out = []
for i in range(-110, 111):
    for j in range(-110, 111):
        x, y = X + i * 0.01, Y + j * 0.01
        d = math.hypot(x - X, y - Y)
        if not (R0 <= d <= R1):
            continue
        if near and not (near[2] <= math.hypot(x - near[0], y - near[1]) <= near[3]):
            continue
        if any(math.hypot(x - dx, y - dy) - dr - DR / 2 < 0.25 for dx, dy, dr in drills):
            continue
        c = pcbnew.SHAPE_CIRCLE(pcbnew.VECTOR2I(F(x + ox), F(y + oy)), F(PAD / 2))
        bad = False
        for L in cu:
            for t in items:
                if t.IsOnLayer(L):
                    s = t.GetEffectiveShape(L); s = s.get() if hasattr(s, "get") else s
                    if s.Collide(c, F(0.15)):
                        bad = True; break
            if bad:
                break
            for p in pads:
                if p.IsOnLayer(L) and p.FlashLayer(L):
                    s = p.GetEffectiveShape(L); s = s.get() if hasattr(s, "get") else s
                    if s.Collide(c, F(0.15)):
                        bad = True; break
            if bad:
                break
        if not bad:
            out.append((round(x, 3), round(y, 3), round(d, 3), round(math.hypot(x - near[0], y - near[1]), 3) if near else None))
print("%d spots" % len(out))
for o in sorted(out, key=lambda o: -(min(o[2], o[3] or 9)))[:15]:
    print(o)
