"""(Layout agent 10) Re-lay a routed board's antipads with live gen/antipads.py (the 8-layer rule, 2026-11-27) and refill:
    KiCad python: reantipad.py IN.kicad_pcb OUT.kicad_pcb
Antipads are fill-only rule areas laid after routing (gen/board.py), so the copper is unchanged; the fills follow."""
import os, sys
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path[:0] = [os.path.join(ROOT, "gen"), os.path.join(ROOT, "tools")]
import pcbnew
import antipads
import routes, bga                 # (imported before the board is loaded: importing them after it crashed KiCad 10)
src, dst = sys.argv[1:3]
b = pcbnew.LoadBoard(src)
# the old antipads out, saved and the board loaded again: removing zones from a loaded board and going on with it
# crashed KiCad 10's python later (the removed zones' wrappers); antipads.add then finds none to remove
_old = [z for z in b.Zones() if z.GetIsRuleArea() and z.GetZoneName().startswith(antipads.NAME)]
for z in _old:
    b.Remove(z)
b.Save(dst)
b = pcbnew.LoadBoard(dst)
nv, na = antipads.add(b)
print("reantipad: %d fast vias, %d rule areas; below floor %s" % (nv, na, antipads.LAST.get("below_floor")))
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
antipads.gnd_check(b)
b.Save(dst)
print("reantipad: saved %s" % dst)
