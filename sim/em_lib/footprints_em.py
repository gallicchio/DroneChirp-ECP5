#!/usr/bin/env python3
"""footprints_em.py - the footprints of the parts on the RF lines in openEMS (em3d), DC-12 GHz.

Shared by both boards (sim/em_lib; docs/SIMULATION_PLAN.md section 1.2, "the parts on lines").  land_em.py's method:
the part sits on its pads as PEC end caps with the element between them.  Every model here has In1 as its floor (a
PEC boundary: In1 is solid under all of these parts on both boards; the ground vias end on it, their 0.21 mm being the
part of their inductance that matters) and an open top.

Series two-terminal footprints (synthetic, the boards' land patterns on the 0.29/0.25 mm CPWG):
    s0402_short / s0402_open     KiCad's C/R_0402_1005Metric as placed (0.54 x 0.64 mm pads at 1.02 mm), the pour
                                 0.25 mm off the pads; the part a short (0 ohm between its caps) or absent
    s0603_short / s0603_open     the rows' LQW18AN land (0.88 x 0.95 mm at 1.58 mm)
    s0402_short_rel, ... _rel    the same with In1 relieved under each pad (0.2 mm round it), In2 below (S1b)
  From the pair: each pad's shunt C, the body's series L (short) and the pads' coupling C (open): the compact model
  that any part's own model (Murata's S-parameters, de-embedded to the part) goes between.

Chips and taps, from the pod's copper as laid (the ECP5 board's RF block is the pod's, placed by the pod's code):
    pe43711    U204 (QFN-24 4x4): the lines into RF1 (pin 5) and RF2 (pin 14), internal ports at the two pins
    pe42540    U206 (LGA-32 5x5): the five RF lines, internal ports at RFC and RF1-RF4
    lfcg       FL2101 (LFCG-360+, PL-429): the lines and internal ports at IN and OUT
    lfcv       FL2401 (LFCV-1450+, PL-307): the same
    taps_fixed ATTIN_A's taps as re-placed: each resistor's pad 1 centred on the line, no branch (synthetic; S1b)
    taps       ATTIN_A with its two pick-offs (R140, 1 k, to the POST A MMCX; R207, 220 ohm, to the ADL5904 through
               C212): the main line's ports and one port on each pick-off's far pad
  Internal ports are vertical lumped ports, 50 ohm, from the pin's pad to In1 (the board's ground reference); a
  vendor model referenced to its pins goes across them.

    EM_SCRATCH=/tmp/em python footprints_em.py run CASE      # every port driven in turn
    python footprints_em.py fit [CASE ...]                   # Touchstone files, compact models
"""
import json
import os
import sys

import numpy as np
from shapely.geometry import box, Point, LineString
from shapely.ops import unary_union

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
from board_geom import Board, SynthBoard  # noqa: E402
import em3d  # noqa: E402

POD = os.path.join(ROOT, "build", "em_lib", "pod_board.kicad_pcb")
SER = {"0402": dict(pw=0.54, ph=0.64, pitch=1.02, body="0402"), "0603": dict(pw=0.88, ph=0.95, pitch=1.58, body="0603")}
L_LINE = 2.5


RELIEF_MARGIN = 0.2     # gen/rf_launch.VOID_MARGIN: In1 relieved this far beyond each pad (the ADL5611 pads' rule)


def series_board(size, part, relief=False):
    """A series footprint on the CPWG along x, centred at 0.  relief: In1 cut away under each pad (RELIEF_MARGIN
    round it), so the pads see In2 (S1b: the fix proposed for the pads' capacitance)."""
    g = SER[size]
    S = SynthBoard()
    xp = g["pitch"] / 2
    S.track("F.Cu", "SIG", (-xp - L_LINE - 5, 0), (-xp, 0), 0.29)
    S.track("F.Cu", "SIG2" if part == "open" else "SIG", (xp, 0), (xp + L_LINE + 5, 0), 0.29)
    for k, (sx, net) in enumerate(((-xp, "SIG"), (xp, "SIG2" if part == "open" else "SIG"))):
        S.pad("P1", str(k + 1), net, ["F.Cu"], box(sx - g["pw"] / 2, -g["ph"] / 2, sx + g["pw"] / 2, g["ph"] / 2), (sx, 0.0))
    rect = (-xp - L_LINE, -2.0, xp + L_LINE, 2.0)
    clear = LineString([(rect[0] - 5, 0), (rect[2] + 5, 0)]).buffer(0.145 + 0.25, cap_style=2)
    clear = clear.union(box(-xp - g["pw"] / 2 - 0.25, -g["ph"] / 2 - 0.25, xp + g["pw"] / 2 + 0.25, g["ph"] / 2 + 0.25))
    big = box(rect[0] - 4, rect[1] - 4, rect[2] + 4, rect[3] + 4)        # the fills run on into the PML
    S.fill("F.Cu", "GND", big.difference(clear))
    if relief:
        cut = box(-xp - g["pw"] / 2 - RELIEF_MARGIN, -g["ph"] / 2 - RELIEF_MARGIN, -xp + g["pw"] / 2 + RELIEF_MARGIN,
                  g["ph"] / 2 + RELIEF_MARGIN).union(box(xp - g["pw"] / 2 - RELIEF_MARGIN, -g["ph"] / 2 - RELIEF_MARGIN,
                                                         xp + g["pw"] / 2 + RELIEF_MARGIN, g["ph"] / 2 + RELIEF_MARGIN))
        S.fill("In1.Cu", "GND", big.difference(cut))
        S.fill("In2.Cu", "GND", big)
    else:
        S.fill("In1.Cu", "GND", big)
    # the line's fence (gen/routes: 0.45 mm vias at +-0.845 mm every 1.2 mm), clear of the pads' clearance
    x = rect[0] + 0.3
    while x < rect[2] - 0.3:
        if abs(x) > xp + g["pw"] / 2 + 0.25 + 0.3:
            for sy in (-1, 1):
                S.via((x, sy * 0.845), "GND")
        x += 1.2
    return S, rect


def taps_fixed_board():
    """ATTIN_A's taps as re-placed (gen/placement.py, 2026-11-26, after fp_taps): R140 (1 k, POST) and R207 (220 ohm,
    DET) each lying across the line, its pad 1 centred on the line (the line running through it), pad 2 1.02 mm off,
    R207 1.24 mm along the line from R140 (build/placement.json).  The line is the 0.29/0.25 CPWG along y, its fence
    kept 0.3 mm clear of the pads' clearance.  Synthetic: the routed board follows."""
    g = SER["0402"]
    S = SynthBoard()
    y_r = (0.0, 1.24)
    rect = (-2.2, -3.0, 2.6, 4.24)
    S.track("F.Cu", "ATTIN_A", (0.0, rect[1] - 5), (0.0, rect[3] + 5), 0.29)
    pads = []
    for ref, y, net2 in (("R140", y_r[0], "TP_POST_A"), ("R207", y_r[1], "DET_TAP_A")):
        for num, x, net in (("1", 0.0, "ATTIN_A"), ("2", g["pitch"], net2)):
            shp = box(x - g["pw"] / 2, y - g["ph"] / 2, x + g["pw"] / 2, y + g["ph"] / 2)
            S.pad(ref, num, net, ["F.Cu"], shp, (x, y))
            pads.append(shp)
    clear = LineString([(0.0, rect[1] - 5), (0.0, rect[3] + 5)]).buffer(0.145 + 0.25, cap_style=2)
    for q in pads:
        clear = clear.union(q.buffer(0.25, join_style=2))
    big = box(rect[0] - 4, rect[1] - 4, rect[2] + 4, rect[3] + 4)
    S.fill("F.Cu", "GND", big.difference(clear))
    S.fill("In1.Cu", "GND", big)
    keep = unary_union([q.buffer(0.25 + 0.3 + 0.225) for q in pads])
    y = rect[1] + 0.3
    while y < rect[3] - 0.3:
        for sx in (-1, 1):
            if not keep.contains(Point(sx * 0.845, y)):
                S.via((sx * 0.845, y), "GND")
        y += 1.2
    return S, rect


def model(case):
    if case.startswith("s0"):
        size, part = case[1:5], case[6:].replace("_rel", "")
        rel = case.endswith("_rel")
        S, rect = series_board(size, part, relief=rel)
        M = em3d.Model(S, rect, z_floor="In2.Cu" if rel else "In1.Cu",
                       layers=("F.Cu", "In1.Cu", "In2.Cu") if rel else ("F.Cu", "In1.Cu"), air=1.0,
                       focus=[(-SER[size]["pitch"] / 2 - 0.6, -0.8, SER[size]["pitch"] / 2 + 0.6, 0.8)], res_fine=0.04)
        if part == "short":
            M.part("P1", "R", 1e-3, size=SER[size]["body"])
        M.line_port(1, "SIG", "x0", ref_layer="In1.Cu")
        M.line_port(2, "SIG2" if part == "open" else "SIG", "x1", ref_layer="In1.Cu")
        return M, [1, 2]
    if case == "taps_fixed":
        S, rect = taps_fixed_board()
        M = em3d.Model(S, rect, z_floor="In1.Cu", layers=("F.Cu", "In1.Cu"), air=1.0, res_fine=0.04,
                       focus=[(-0.7, -0.7, 1.7, 1.94)])
        M.line_port(1, "ATTIN_A", "y0")
        M.line_port(2, "ATTIN_A", "y1")
        M.part("R140", "R", 1000.0)
        M.part("R207", "R", 220.0)
        for n, (x, y) in ((3, (SER["0402"]["pitch"], 0.0)), (4, (SER["0402"]["pitch"], 1.24))):
            M.lumped_port(n, (x, y, "F.Cu"), (x, y, "In1.Cu"), width=0.2)
        return M, [1, 2, 3, 4]
    B = Board(POD)
    if case == "pe43711":
        M = em3d.Model(B, (37.4, 149.6, 42.1, 156.4), z_floor="In1.Cu", layers=("F.Cu", "In1.Cu"), air=1.0, res_fine=0.05,
                       focus=[(37.5, 151.0, 41.9, 155.7)])
        M.line_port(1, "ATTIN_A", "y0")
        M.line_port(2, "Net-(U204-RF2)", "y1", length=0.45)
        _pin_ports(M, B, "U204", ["5", "14"], 3)
        return M, [1, 2, 3, 4]
    if case == "lfcg":
        M = em3d.Model(B, (26.6, 119.6, 30.0, 125.2), z_floor="In1.Cu", layers=("F.Cu", "In1.Cu"), air=1.0, res_fine=0.04,
                       focus=[(27.0, 120.5, 29.6, 124.3)])
        M.line_port(1, "Net-(FL2101-IN)", "y0", length=0.8)
        M.line_port(2, "ROW_AA_OUT", "y1", length=0.8)
        _pin_ports(M, B, "FL2101", ["1", "2"], 3)
        return M, [1, 2, 3, 4]
    if case == "lfcv":
        # FL2401 sits 0.45 mm of line from C2407's pad and 0.55 mm from FL2402's: no room for a line port (S1b).  Ports
        # 1 and 2 are lumped, pad to In1, at C2407.2 and FL2402.1: where those parts' own models attach.
        M = em3d.Model(B, (48.8, 108.3, 53.2, 116.5), z_floor="In1.Cu", layers=("F.Cu", "In1.Cu"), air=1.0, res_fine=0.04,
                       focus=[(49.2, 108.4, 52.8, 116.4)])
        _pin_ports(M, B, "C2407", ["2"], 1)
        _pin_ports(M, B, "FL2402", ["1"], 2)
        _pin_ports(M, B, "FL2401", ["1", "2"], 3)
        return M, [1, 2, 3, 4]
    if case == "pe42540":
        # U206 (SW1, channel A): RFC (pin 13) from BANK_A_IN, RF to the rows AA (18), AB (23), AD (7), AC (2).  The
        # PE42540 is absorptive: its off throws are 50 ohm, as the unexcited lumped ports are.
        M = em3d.Model(B, (35.9, 92.85, 43.6, 99.3), z_floor="In1.Cu", layers=("F.Cu", "In1.Cu"), air=1.0, res_fine=0.05,
                       focus=[(36.6, 93.8, 41.9, 99.0)])
        M.line_port(1, "BANK_A_IN", "y0", length=0.6)
        M.line_port(2, "ROW_AA_IN", "x0", length=0.4)
        M.line_port(3, "ROW_AB_IN", "x0", length=0.4)
        M.line_port(4, "ROW_AD_IN", "x1", length=1.2)
        M.line_port(5, "ROW_AC_IN", "x1", length=1.2)
        _pin_ports(M, B, "U206", ["13", "18", "23", "7", "2"], 6)
        return M, [1, 2, 6, 7]
    if case == "taps":
        # ATTIN_A between the outgoing switch's stub section and the attenuator: R140 (1 k to the POST A MMCX) and
        # R207 (the detector's tap) on a 0.4 mm branch; ports 3 and 4 at their far pads
        M = em3d.Model(B, (37.6, 146.5, 42.6, 150.5), z_floor="In1.Cu", layers=("F.Cu", "In1.Cu"), air=1.0, res_fine=0.04,
                       focus=[(38.5, 146.9, 42.0, 149.3)], nets_only={"ATTIN_A", "TP_POST_A", "Net-(C212-Pad1)"})
        M.line_port(1, "ATTIN_A", "y0", length=0.5)
        M.line_port(2, "ATTIN_A", "y1", length=1.0)
        M.part("R140", "R", 1000.0)
        M.part("R207", "R", 220.0)          # 220 ohm as placed (REVB.md: the ADL5904's tap went from 470 to 220; S1b)
        for n, (ref, pin) in ((3, ("R140", "2")), (4, ("R207", "2"))):
            p = [q for q in B.footprint(ref) if q["num"] == pin][0]
            x, y = p["shape"].centroid.x, p["shape"].centroid.y
            M.lumped_port(n, (x, y, "F.Cu"), (x, y, "In1.Cu"), width=0.2)
        return M, [1, 2, 3, 4]
    raise KeyError(case)


def _pin_ports(M, B, ref, pins, n0):
    for k, pin in enumerate(pins):
        p = [q for q in B.footprint(ref) if q["num"] == pin][0]
        x, y = p["shape"].centroid.x, p["shape"].centroid.y
        M.lumped_port(n0 + k, (x, y, "F.Cu"), (x, y, "In1.Cu"), width=0.2)


def run(case, threads=None, ports=None):
    M, ps = model(case)
    for ex in (ports or ps):
        if case.endswith(("_short", "_open", "_short_rel", "_open_rel")) and ex == 2:
            continue                                          # symmetric: S22 = S11, S12 = S21
        if not os.path.exists(os.path.join(em3d.OUT, "fp_%s_p%d.npz" % (case, ex))):
            M.run("fp_" + case, ex, threads=threads)


if __name__ == "__main__":
    if sys.argv[1] == "run":
        for c in sys.argv[2:]:
            run(c)
    elif sys.argv[1] == "dry":
        for c in sys.argv[2:]:
            M, ps = model(c)
            M.run("fp_" + c, ps[0], dry=True)
