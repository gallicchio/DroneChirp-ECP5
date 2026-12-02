"""(Layout agent 10) pour_frames.py BOARD: each heater pass device's drain pour in its own frame (W along pins->tab, H
across, DX/DY of the pour's centre from the tab's), as sim/thermal_passdev.py's THERMAL_POUR takes it.  KiCad python."""
import sys, pcbnew
b = pcbnew.LoadBoard(sys.argv[1]); mm = pcbnew.ToMM
zones = {z.GetZoneName().split()[-1]: z for z in b.Zones() if "collector pour" in z.GetZoneName()}
out = []
for ref in ("Q501", "Q502", "Q503", "Q504"):
    fp = b.FindFootprintByReference(ref)
    pads = list(fp.Pads())
    tab = max(pads, key=lambda p: p.GetBoundingBox().GetWidth() * p.GetBoundingBox().GetHeight())
    tx, ty = mm(tab.GetPosition().x), mm(tab.GetPosition().y)
    cx, cy = mm(fp.GetPosition().x), mm(fp.GetPosition().y)
    ax = 0 if abs(tx - cx) >= abs(ty - cy) else 1
    sg = 1.0 if (tx - cx, ty - cy)[ax] > 0 else -1.0
    z = zones.get(ref)
    if z is None:
        out.append("none"); print(ref, "no pour"); continue
    bb = z.GetBoundingBox()
    x0, y0, x1, y1 = mm(bb.GetX()), mm(bb.GetY()), mm(bb.GetRight()), mm(bb.GetBottom())
    zc = ((x0 + x1) / 2, (y0 + y1) / 2)
    W, H = ((x1 - x0), (y1 - y0)) if ax == 0 else ((y1 - y0), (x1 - x0))
    DX = sg * (zc[ax] - (tx, ty)[ax])
    DY = zc[1 - ax] - (tx, ty)[1 - ax]
    s = "%.2f,%.2f,%.2f,%.2f" % (W, H, DX, DY)
    out.append(s); print(ref, s)
print("THERMAL_POUR_GROUPS=" + ";".join(out))
