"""(Layout agent 8, 2026-11-27) The two hole rules the exact clearance tests must keep (gen/project.LIMITS):

- hole clearance, 0.2 mm from a drilled hole to other nets' copper.  On a layer where a via (or a plated pad) has no
  pad (the vias' UNCONNECTED_LAYER_MODE_REMOVE_EXCEPT_START_AND_END: In2/In3 for a through via), pcbnew's
  GetEffectiveShape(layer) is the bare hole, so a test of "clear of the shape by 0.15-0.16 mm" there is 0.04-0.05 mm
  short of KiCad's rule.  la7_c2 s2: tune.py's meander on G0_INJN's In3 run came 0.170 mm from G0_INJP's 0.15 mm hole
  (it kept PARTNER_GAP, 0.15, from the hole);
- hole to hole, 0.25 mm between drilled holes of any nets.  routes._via_free tested the grid's novia flag only at the
  candidate's nearest cell; an off-grid candidate (power_stitch's companions, return vias, the final ground-via pass)
  could stand 0.49 mm from a 0.25 mm via (la7_c2 s2: +3V3 at (35.17, 19.93), hole to hole 0.241 mm).

clear_to(it, layer, cl): the clearance (pcbnew units) to test `it` with on `layer`: at least HOLE_CL + MARGIN when the
layer shows only its hole.  hole_free(copper, net, x, y, pad_r): (x, y) at least the hole-to-hole rule from every via
in local_copper()'s F.Cu list.
"""
import math

HOLE_CL = 0.2            # mm, project.LIMITS min_hole_clearance
HOLE_TO_HOLE = 0.25      # mm, project.LIMITS min_hole_to_hole
MARGIN = 0.005           # mm, over each rule (pcbnew's integer nm and the files' 6 decimals)


def drill_of_pad(pad_d):
    """A via's drill from its pad (mm): the board's via sizes, 0.3/0.15 (routing.SMALL_VIA), 0.45/0.25 (routing.VIA)
    and (ECP5 layout agent 12, rails helper) the rails' trunk via 0.6/0.3 (gen/railplan.TRUNK_VIA)."""
    return 0.15 if pad_d < 0.4 else (0.30 if pad_d >= 0.59 else 0.25)


def hole_only(it, layer):
    """Does `it` (a PCB_VIA or a PAD) show only its hole on `layer`?"""
    try:
        cls = it.GetClass()
        if cls == "PCB_VIA":
            return not it.FlashLayer(layer)
        if cls == "PAD":
            return it.GetDrillSizeX() > 0 and not it.FlashLayer(layer)
    except Exception:
        pass
    return False


def clear_to(it, layer, cl):
    """cl (pcbnew units), raised to the hole clearance where `layer` shows only `it`'s hole."""
    if hole_only(it, layer):
        return max(int(cl), int(round((HOLE_CL + MARGIN) * 1e6)))
    return cl


def hole_free(copper, net, x, y, pad_r):
    """(x, y) for a via of pad radius pad_r: at least HOLE_TO_HOLE + MARGIN from every via's hole in `copper`
    (routes.local_copper's list for F.Cu, where every through via is).  A via of the same net at the same spot
    (within 0.01 mm) is the same hole, not a neighbour."""
    d0 = drill_of_pad(2 * pad_r)
    for n, kind, sh, bb, what in copper:
        if what != "via" or kind != "disc":
            continue
        dd = math.hypot(sh[0] - x, sh[1] - y)
        if dd < 0.01 and n == net:
            continue
        if dd < d0 / 2 + drill_of_pad(2 * sh[2]) / 2 + HOLE_TO_HOLE + MARGIN:
            return False
    return True
