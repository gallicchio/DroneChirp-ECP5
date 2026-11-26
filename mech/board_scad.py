#!/usr/bin/env python3
"""Write mech/board.scad: where the board's outline, slots, holes and connectors are, for mech/cover.scad.

Only positions come from here (the placement, gen/outline.py): what each opening's size is, cover.scad says, and
mech/check_cover.py checks the printed shapes against the plugs' envelopes in mech/parts.py.

    python3 mech/board_scad.py            # (MECH_PLACEMENT=... to use another placement)
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import parts as M  # noqa: E402

O = M.O
KIND = {"SMA_BWSMA-KWE-Z001": "SMA", "JST_GH_SM06B-GHS-TB_1x06-1MP_P1.25mm_Horizontal": "GH",
        "AMASS_XT30PW-M_1x02_P2.50mm_Horizontal": "XT30", "USB_C_Receptacle_GCT_USB4105-xx-A_16P_TopMnt_Horizontal": "USBC",
        "RJ45_Hanrun_HR911130A": "RJ45", "MMCX_BWMMCX-KE_Vertical": "MMCX",
        "Tag-Connect_TC2030-IDC-NL_2x03_P1.27mm_Vertical": "TC2030", "microSD_Hirose_DM3CS-SF": "SD",
        "SW_Push_1P1T_XKB_TS-1187A": "BTN"}
EDGE = {"left": 0, "right": 1, "top": 2, "bottom": 3}


def f(v):
    return ("%.3f" % v).rstrip("0").rstrip(".")


def label_rows(P=None):
    """The connector labels' places on the cover (mech/labels.py; the label helper, 2026-11-26), all on the roof's solid
    part (the zone's roof and the strips to the guards' openings): each zone test point's beside its port's flange, each
    edge SMA's by its notch (the jack end's behind the jack, the rim over the notches being too narrow), TRIG OUT's and
    the bench SerDes jacks' by their guard's edge."""
    import labels as LB
    P = P or M.parts()
    LBL = LB.labels()
    wall, gap, clr = LB.scad("wall"), LB.scad("gap"), LB.scad("slot_clr")
    X0, X1 = -wall - gap, O.W + gap + wall
    PC = O.COLD_SLOT_Y + clr                                    # cover.scad's PC, PJ and the guards' openings
    PJ = O.SMA_SLOT_Y + O.SLOT_W - clr - wall
    YA, YB = PC - 3.0, PJ + wall + 1.5                          # the roof is whole from y 21.3 to 145.5
    targets, keep = {}, {"F": [], "B": []}
    for r, p in sorted(P.items()):
        k = KIND.get(p["fp"])
        if not k:
            continue
        e = M.edge_of(p)
        if e == "roof":
            capped = O.ZONE[2] <= p["y"] <= O.ZONE[3] and k in LB.FLANGE
            fw, fh = LB.FLANGE[k] if capped else {"MMCX": (7.0, 7.0), "TC2030": (11.6, 8.0)}.get(k, (0.0, 0.0))
            if fw:
                keep["F"].append(("circle", p["x"], p["y"], fw / 2.0) if k == "MMCX" else
                                 (p["x"] - fw / 2.0, p["y"] - fh / 2.0, p["x"] + fw / 2.0, p["y"] + fh / 2.0))
            if r in LBL:
                if capped:
                    targets[r] = ("F", p["x"], p["y"], k, 0, "")
                elif p["y"] > YB:                               # in the jack end's open guard: by it, else the wall
                    targets[r] = ("FR" if p["x"] > O.W / 2 else "FL", p["x"], YB, k, 0, "end")
                else:                                           # in the digital end's: by that guard's edge
                    targets[r] = ("F", p["x"], YA, k, 0, "")
        elif e in ("left", "right") and r in LBL:
            bl = p["mate"][0][2]
            targets[r] = ("F", X0 if e == "left" else X1, (min(x[1] for x in bl) + max(x[4] for x in bl)) / 2.0, k, 0, "")
        elif e == "bottom" and r in LBL:                        # the jack end: behind the jack, in rows
            targets[r] = ("F", p["x"], YB, k, 0, "end")
    for t in LB.scad("TIES"):
        keep["F"].append((X0 - 5.0, t - LB.scad("tie_w") / 2.0, X1 + 5.0, t + LB.scad("tie_w") / 2.0))
    regions = {"F": [(X0, YA, X1, YB)], "B": [(X0, YA, X1, YB)]}
    # the side walls' outsides, in (y, z): the top shell's, from the skirt to the roof; less each notch and tie groove
    Y0, Y1 = O.DIG_Y0 - gap - wall, O.L + gap + wall
    ZT = LB.scad("top_h") + wall
    for face, edge in (("L", "left"), ("R", "right")):
        regions[face] = [(Y0, -M.T / 2.0, Y1, ZT)]
        keep[face] = [(t - LB.scad("tie_w") / 2.0, -5.0, t + LB.scad("tie_w") / 2.0, ZT + 5.0) for t in LB.scad("TIES")]
        for r, p in P.items():
            k = KIND.get(p["fp"])
            if k in ("SMA", "GH", "XT30", "USBC") and M.edge_of(p) == edge:
                bl = p["mate"][0][2]
                a = (min(x[1] for x in bl) + max(x[4] for x in bl)) / 2.0
                hw = {"SMA": 5.2, "GH": 6.0, "XT30": 5.75, "USBC": 6.7}[k]
                keep[face].append((a - hw, -5.0, a + hw, LB.scad("top_h")))
    return LB.place(targets, regions, keep, walls={"L": X0, "R": X1})


def main():
    P = M.parts()
    zone_y0, zone_y1 = O.ZONE[2], O.ZONE[3]
    edge, roof, leds, show = [], [], [], []
    for r, p in sorted(P.items()):
        k = KIND.get(p["fp"])
        if k:
            e = M.edge_of(p)
            bl = p["mate"][0][2]
            b = [min(x[i] for x in bl) for i in range(3)] + [max(x[i] for x in bl) for i in range(3, 6)]
            cx, cy = (b[0] + b[3]) / 2, (b[1] + b[4]) / 2
            if e == "roof":
                zone = zone_y0 <= p["y"] <= zone_y1
                roof.append('["%s", "%s", %s, %s, %s, %s]' % (r, k, f(p["x"]), f(p["y"]), f(p["rot"]), "true" if zone else "false"))
            else:
                along = cy if e in ("left", "right") else cx
                edge.append('["%s", "%s", %d, %s]' % (r, k, EDGE[e], f(along)))
        if p["fp"].startswith("LED_"):
            leds.append("[%s, %s]" % (f(p["x"]), f(p["y"])))
        if p["height"] >= 1.5 or k:
            for bx in p["boxes"]:
                show.append("[%s]" % ", ".join(f(v) for v in bx))
    rj = [p for p in P.values() if p["fp"] == "RJ45_Hanrun_HR911130A"][0]
    rjb = [min(b[i] for b in rj["boxes"]) for i in range(3)] + [max(b[i] for b in rj["boxes"]) for i in range(3, 6)]
    L = []
    L.append("// generated by mech/board_scad.py from %s and gen/outline.py; do not edit" % os.path.relpath(M.PLACEMENT, M.ROOT))
    L.append("// the board's frame: x across (0-W), y down its length (Y_TOP at the RJ45/USB-C/XT30 edge, L at the jacks'), z up")
    L.append("W = %s;  Y_TOP = %s;  L = %s;  T = %s;" % (f(O.W), f(O.DIG_Y0), f(O.L), f(M.T)))
    L.append("COLD_SLOT_Y = %s;  SMA_SLOT_Y = %s;  SLOT_W = %s;  ZONE_Y0 = %s;  ZONE_Y1 = %s;"
             % (f(O.COLD_SLOT_Y), f(O.SMA_SLOT_Y), f(O.SLOT_W), f(zone_y0), f(zone_y1)))
    L.append("SLOTS = [%s];" % ", ".join("[%s]" % ", ".join(f(v) for v in s) for s in O.SLOTS))
    L.append("HOLES = [%s];" % ", ".join("[%s, %s]" % (f(x), f(y)) for x, y in O.HOLES))
    L.append("// connectors whose plug leaves by an edge: [ref, kind, edge (0 left x=0, 1 right x=W, 2 top y=Y_TOP, 3 jacks' y=L),")
    L.append("//   the plug's axis along that edge]")
    L.append("EDGE_CONN = [\n    %s];" % ",\n    ".join(edge))
    L.append("// connectors reached through the roof: [ref, kind, x, y, rotation, in the regulated zone]")
    L.append("ROOF_CONN = [\n    %s];" % ",\n    ".join(roof))
    L.append("RJ45_BODY = [%s];   // [x0, y0, z0, x1, y1, z1]" % ", ".join(f(v) for v in rjb))
    L.append("LEDS = [%s];" % ", ".join(leds))
    L.append("// parts 1.5 mm tall or more, and the connectors: their solids' boxes, for the assembly view only")
    L.append("PARTS_SHOW = [\n    %s];" % ",\n    ".join(show))
    import labels as LB
    rows, miss = label_rows(P)
    L.append("// the connector labels, debossed in the cover's outer face (mech/labels.py; gen/silk.py's LABELS):")
    L.append("// [ref, line 1, line 2, x, y, rotation (90: reading up the board, from the jacks' end), face (F roof, B floor)]")
    L.append('LABEL_FONT = "%s";  LABEL_SIZE = %s;  LABEL_PITCH = %s;  LABEL_DEPTH = %s;' % (LB.FONT, f(LB.SIZE),
                                                                                        f(LB.PITCH), f(LB.DEPTH)))
    L.append("LABELS = [\n    %s];" % ",\n    ".join(LB.scad_rows(rows)))
    for r in miss:
        print("   board.scad: no room on the cover for %s's label" % r)
    out = os.path.join(HERE, "board.scad")
    open(out, "w").write("\n".join(L) + "\n")
    print("wrote %s: %d edge connectors, %d roof connectors, %d LEDs, %d part boxes, %d labels" % (
        os.path.relpath(out, M.ROOT), len(edge), len(roof), len(leds), len(show), len(rows)))


if __name__ == "__main__":
    main()
