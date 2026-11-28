# (layout agent 8, 2026-11-27: moved here from build/la7/pairs/rebuild.py, the pair-router helper's)
"""(Layout agent 7's pair-router helper) rebuild.py SNAPSHOT.kicad_pcb DUMP.json OUT.kicad_pcb: the snapshot's tracks and
vias replaced by a parked trial's dump (negotiate.trial's DRONECHIRP_NEG_DUMP; pcbnew's Save deadlocks in the forked
trial).  Run with KiCad's Python (tools/kienv.python())."""
import json, sys
import pcbnew

snap, dump, out = sys.argv[1:4]
b = pcbnew.LoadBoard(snap)
for t in list(b.GetTracks()):
    b.Remove(t)
_nc = {}
def net_of(n):
    if n not in _nc:
        _nc[n] = b.FindNet(n)
    return _nc[n]
items = json.load(open(dump))
nt = nv = 0
for it in items:
    if it[0] == "via":
        _, net, x, y, w, d = it
        v = pcbnew.PCB_VIA(b)
        v.SetPosition(pcbnew.VECTOR2I(x, y))
        v.SetWidth(w)
        v.SetDrill(d)
        v.SetViaType(pcbnew.VIATYPE_THROUGH)
        v.SetNet(net_of(net))
        b.Add(v)
        nv += 1
    elif it[0] == "arc":
        _, net, ax, ay, bx, by, w, L, mx, my = it
        t = pcbnew.PCB_ARC(b)
        t.SetStart(pcbnew.VECTOR2I(ax, ay))
        t.SetMid(pcbnew.VECTOR2I(mx, my))
        t.SetEnd(pcbnew.VECTOR2I(bx, by))
        t.SetWidth(w)
        t.SetLayer(L)
        t.SetNet(net_of(net))
        b.Add(t)
        nt += 1
    else:
        _, net, ax, ay, bx, by, w, L = it
        t = pcbnew.PCB_TRACK(b)
        t.SetStart(pcbnew.VECTOR2I(ax, ay))
        t.SetEnd(pcbnew.VECTOR2I(bx, by))
        t.SetWidth(w)
        t.SetLayer(L)
        t.SetNet(net_of(net))
        b.Add(t)
        nt += 1
b.Save(out)
print("rebuilt %s: %d tracks, %d vias from %s" % (out, nt, nv, dump))
