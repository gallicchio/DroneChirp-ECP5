#!/usr/bin/env python3
"""diff_models.py - the differential transitions in openEMS (em3d on synthetic boards built to the boards' numbers).

Shared by both boards (sim/em_lib; docs/SIMULATION_PLAN.md section 1.2).

  bga   The ECP5's DCU escape (gen/bga.py, DroneChirp-ECP5): a SerDes pair's two 0.4 mm ball lands at 0.8 mm pitch in
        row W, ground balls round them (each with its 0.3/0.15 mm via in pad to In1), 0.15 mm tracks out between the
        balls of row Y (W_SD), then the 0.20/0.15 mm coupled pair over In1 (DIFF_W, DIFF_GAP), the fill 0.35 mm off.
        Ports 1-2: the balls (vertical 50 ohm lumped ports, land to In1: the package side, whose own model is missing);
        ports 3-4: the pair's legs at the window's edge.
  qth   The pod's SYZYGY QTH-020 breakout as the copper has it for the lanes (J1 on B.Cu): two 0.30 x 1.45 mm pads at
        0.5 mm pitch, a 0.45/0.25 mm via 1.1 mm beyond each pad's outer end, the legs leaving on F.Cu as 0.20 mm tracks
        (the pod routes its lanes as uncoupled legs), In1-In4 planes with 0.325 mm antipads.  Ports 1-2: the pads
        (lumped, pad to In4: the connector's side; Samtec's model is not public, so the connector itself is the
        documented approximation of README section 2.5); ports 3-4: the legs on F.Cu at the window's edge.

    EM_SCRATCH=/tmp/em python diff_models.py run bga|qth|qth_ap425|qth_ap600|qth_ip|qth_ip_rel
  qth_ap425, qth_ap600: qth with the lane vias' In1-In4 clearances at 0.425 / 0.6 mm radius (S1c).
  qth_ip, qth_ip_rel: qth RE-PORTED (in-plane B.Cu ports, pad end to the fill), as built and with In4 relieved 0.2 mm
  round each pad (S1c): an A/B whose difference is the relief's effect.
The mixed-mode (differential and common) S-parameters come from analyse.py.
"""
import os
import sys

from shapely.geometry import box, Point, LineString

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from board_geom import SynthBoard  # noqa: E402
import em3d  # noqa: E402


def bga():
    S = SynthBoard()
    P = 0.8
    rect = (-2.4, -1.6, 2.4, 4.6)
    big = box(rect[0] - 4, rect[1] - 4, rect[2] + 4, rect[3] + 4)
    sig = {(-0.5, 0): "SP", (0.5, 0): "SN"}            # W4/W5: one row, adjacent columns (centred on the channel)
    balls = [((c - 0.5) * P, r * P) for r in (-1, 0, 1) for c in (-2, -1, 0, 1, 2, 3)]
    fillF = big
    for (x, y) in balls:
        key = (round(x / P, 2), round(y / P, 2))
        net = sig.get(key, None)
        shp = Point(x, y).buffer(0.2, 24)
        if net:
            S.pad("U", net, net, ["F.Cu"], shp, (x, y))
            fillF = fillF.difference(Point(x, y).buffer(0.2 + 0.1, 24))
        elif y > 0.5 * P and abs(x) < P:
            # row Y's two balls the pair passes between: unconnected sites, no land (Lattice's gaps in row Y)
            continue
        else:
            S.pad("U", "G%d" % len(S.items["pads"]), "GND", ["F.Cu"], shp, (x, y))
            S.via((x, y), "GND", size=0.3, drill=0.15, layers=("F.Cu", "In1.Cu"))
    # each ball's 0.15 mm track runs south between the balls, then the pair forms at y 1.6
    for (x0, net) in ((-0.4, "SP"), (0.4, "SN")):
        xb = x0 - 0.1 if net == "SP" else x0 + 0.1
        S.track("F.Cu", net, (xb, 0.0), (xb * 0.6, 0.6), 0.15)
        xp = -0.175 if net == "SP" else 0.175
        S.track("F.Cu", net, (xb * 0.6, 0.6), (xp, 1.2), 0.15)
        S.track("F.Cu", net, (xp, 1.2), (xp, 1.6), 0.20)
        S.track("F.Cu", net, (xp, 1.6), (xp, rect[3] + 5), 0.20)
        fillF = fillF.difference(LineString([(xb, 0.0), (xb * 0.6, 0.6), (xp, 1.2)]).buffer(0.075 + 0.1))
    fillF = fillF.difference(box(-0.375 - 0.35, 1.2, 0.375 + 0.35, rect[3] + 6))
    S.fill("F.Cu", "GND", fillF)
    S.fill("In1.Cu", "GND", big)
    M = em3d.Model(S, rect, z_floor="In1.Cu", layers=("F.Cu", "In1.Cu"), air=1.0, res_fine=0.035,
                   focus=[(-1.2, -0.8, 1.2, 2.0)])
    for n, (x, net) in ((1, (-0.4, "SP")), (2, (0.4, "SN"))):
        M.lumped_port(n, (x, 0.0, "F.Cu"), (x, 0.0, "In1.Cu"), width=0.2)
    M.line_port(3, "SP", "y1", length=1.0)
    M.line_port(4, "SN", "y1", length=1.0)
    return M, [1, 2, 3, 4]


QTH_AP = {"qth": 0.325, "qth_ap425": 0.425, "qth_ap600": 0.6}
# S1c (coordinator's approval, 11:40): the lane vias' plane clearances (radius, mm) on In1-In4.  The pod's as modelled
# is 0.325; 0.425 is the passing F-to-B via's (via_models AP, In2); 0.6 the larger try.  F.Cu and B.Cu stay 0.425.
QTH_IP = {"qth_ip": False, "qth_ip_rel": True}
# S1c (coordinator's approval, 12:40): an A/B on In4 relief under the QTH pads, both RE-PORTED identically.  Relief
# removes In4 under the pads, where qth's vertical ports land, and a port down to In3 would be 0.64 mm tall against
# 0.21 (about 0.2 nH more a leg), so both cases use an in-plane port on B.Cu from each pad's outer end across the 0.2 mm
# gap to the ground fill.  The a/b difference is the result; the absolute numbers are the re-ported model's.
RELIEF_MARGIN = 0.2      # In4 cut this far beyond each pad (footprints_em.RELIEF_MARGIN, gen/rf_launch.VOID_MARGIN)


def qth(ap_inner=0.325, inplane=False, relief_in4=False):
    S = SynthBoard()
    rect = (-2.0, -2.2, 2.0, 5.0)
    big = box(rect[0] - 4, rect[1] - 4, rect[2] + 4, rect[3] + 4)
    fills = {l: big for l in ("F.Cu", "In1.Cu", "In2.Cu", "In3.Cu", "In4.Cu", "B.Cu")}
    for x, net in ((-0.25, "SP"), (0.25, "SN")):
        S.pad("J1", net, net, ["B.Cu"], box(x - 0.15, -0.725, x + 0.15, 0.725), (x, 0.0))
        fills["B.Cu"] = fills["B.Cu"].difference(box(x - 0.15 - 0.2, -0.925, x + 0.15 + 0.2, 0.925))
        if relief_in4:
            m = RELIEF_MARGIN
            fills["In4.Cu"] = fills["In4.Cu"].difference(box(x - 0.15 - m, -0.725 - m, x + 0.15 + m, 0.725 + m))
    # the vias stagger out of the 0.5 mm pitch: P 1.1 mm beyond the pad's end, N 1.9 mm (as J1's TX0 escape)
    for x, net, yv in ((-0.25, "SP", 1.85), (0.25, "SN", 2.65)):
        xv = x - 0.3 if net == "SP" else x + 0.3
        S.track("B.Cu", net, (x, 0.725), (x, yv - 0.35), 0.2)
        S.track("B.Cu", net, (x, yv - 0.35), (xv, yv), 0.2)
        fills["B.Cu"] = fills["B.Cu"].difference(LineString([(x, 0.7), (x, yv - 0.35), (xv, yv)]).buffer(0.3))
        S.via((xv, yv), net)
        for l, ap in (("F.Cu", 0.425), ("In1.Cu", ap_inner), ("In2.Cu", ap_inner), ("In3.Cu", ap_inner),
                      ("In4.Cu", ap_inner), ("B.Cu", 0.425)):
            fills[l] = fills[l].difference(Point(xv, yv).buffer(ap, 24))
        S.track("F.Cu", net, (xv, yv), (xv, rect[3] + 5), 0.2)
        fills["F.Cu"] = fills["F.Cu"].difference(LineString([(xv, yv), (xv, rect[3] + 5)]).buffer(0.1 + 0.2))
    for l, g in fills.items():
        S.fill(l, "GND", g)
    # the connector's ground blade pads (pad 0) 2.8 mm off, and stitching between the lanes
    for x in (-1.6, 1.6):
        S.via((x, 1.0), "GND")
        S.via((x, 3.2), "GND")
    M = em3d.Model(S, rect, air=0.6, res_fine=0.04, focus=[(-1.0, -1.0, 1.0, 3.2)])
    for n, (x, net) in ((1, (-0.25, "SP")), (2, (0.25, "SN"))):
        if inplane:      # pad's outer end -> the B.Cu fill across the 0.2 mm gap (S1c's re-ported A/B)
            M.lumped_port(n, (x, -0.725, "B.Cu"), (x, -0.925, "B.Cu"), width=0.2)
        else:
            M.lumped_port(n, (x, 0.0, "B.Cu"), (x, 0.0, "In4.Cu"), width=0.2)
    M.line_port(3, "SP", "y1", length=1.0)
    M.line_port(4, "SN", "y1", length=1.0)
    return M, [1, 2, 3, 4]


def model(case):
    if case == "bga":
        return bga()
    if case in QTH_IP:
        return qth(inplane=True, relief_in4=QTH_IP[case])
    return qth(QTH_AP[case])


def run(case, threads=None):
    M, ps = model(case)
    for ex in ps:
        if not os.path.exists(os.path.join(em3d.OUT, "diff_%s_p%d.npz" % (case, ex))):
            M.run("diff_" + case, ex, threads=threads)


if __name__ == "__main__":
    if sys.argv[1] == "run":
        for c in sys.argv[2:]:
            run(c)
    else:
        for c in sys.argv[2:]:
            M, ps = model(c)
            M.run("diff_" + c, ps[0], dry=True)
