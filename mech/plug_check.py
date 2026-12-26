#!/usr/bin/env python3
"""plug_check.py - every connector's plug against the parts of our own board.

(The pod's, 2026-12-25; the pod also tests the gap to its carrier.)  mech/check_cover.py tests the plugs against the cover and the foam.  Nothing tested them against the board's own parts, and a
capacitor stood in the mouth of a JST-GH header until a reviewer saw it (C424 at J406, 2026-12-24).  Read from the released board
file, not from a placement file: where each fitted part is, on which side, and whether it is fitted.  A part's height is its 3D
model's or its data sheet's (mech/parts.py) plus SOLDER.  Fails if a part comes within CLEAR of a plug's body, if a connector has
no plug here, or if nothing was compared.

    python3 mech/plug_check.py [board.kicad_pcb]       exit 1 on a fault
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import parts as M  # noqa: E402

BOARD = os.path.join(M.ROOT, "hardware", "DroneChirp-ECP5.kicad_pcb")
SOLDER = 0.05         # mm of solder under a part
CLEAR = 0.15          # mm of air wanted between a part and a plug's body
b = M._b

# The plug's body beyond the header, in the footprint's frame; z is the height of its underside above the board.
# JST-GH side entry, from JST's drawing eGH p. 2 "Assembly layout" (scaled from its 4.35 and 7.15 mm): from the header's face
# (v 2.45) the housing's underside is 0.39 mm up for 2.0 mm, then its rim 0.15 mm up to 3.1 mm; B is 8.75 mm (p. 3).  Then wires.
PLUG = {"JST_GH_SM06B-GHS-TB_1x06-1MP_P1.25mm_Horizontal": [
    ("GHR-06V-S housing", b(-4.375, 2.45, 0.39, 4.375, 4.45, 4.25)), ("GHR-06V-S rim", b(-4.375, 4.45, 0.15, 4.375, 5.55, 4.25)),
    ("its wires", b(-3.8, 5.55, 0.9, 3.8, 14.45, 2.0))],
    # the programming cable's head, held by hand or by a clip: the outline is the footprint's courtyard, not the maker's drawing, which is
    # not at hand; mech/parts.py's 10 x 5.2 mm for the cover is a guess on the wide side, and R435's corner is 0.3 mm inside that one
    "Tag-Connect_TC2030-IDC-NL_2x03_P1.27mm_Vertical": [("TC2030 head, the courtyard's outline", b(-3.5, -2.0, 0.0, 3.5, 2.0, 40.0))],
    # the lid of the card socket, open.  Hirose's drawing (DM3 catalogue p. 7, the side view, scaled from its 1.83 mm): the pivot is 1.0 mm inside the
    # socket's end (v -6.05) and 1.26 mm above the board; the lid's own end turns within 1.15 mm of it (to v -7.2), and behind that the lid is never
    # lower than the pivot.  mech/parts.py's box for the cover reaches 2.45 mm behind the socket from the board up, which is for the roof
    "microSD_Hirose_DM3CS-SF": [("the lid's end as it turns", b(-6.9, -7.25, 0.0, 6.9, 7.05, 35.0)), ("the open lid leaning back", b(-6.9, -9.5, 1.2, 6.9, -7.25, 35.0))]}
# heights of footprints without a 3D model (mm), as the largest of their makers' data sheets
HEIGHT = {"R_0603_1608Metric": 0.55}
OTHER = {}            # connectors that take no plug: none here


def read(path):
    s = open(path, encoding="utf-8").read()
    out = {}
    for m in re.finditer(r'\n\t\(footprint "([^"]+)"(.*?)\n\t\)', s, re.S):
        t = m.group(2)
        ref = re.search(r'"Reference" "([^"]*)"', t).group(1)
        at = [float(v) for v in re.search(r"\n\t\t\(at ([^)]+)\)", t).group(1).split()]
        attr = re.search(r"\n\t\t\(attr ([^)]*)\)", t)
        out[ref] = dict(fp=m.group(1).split(":")[-1], x=at[0], y=at[1], rot=at[2] if len(at) > 2 else 0.0,
                        side="B" if '(layer "B.Cu")' in t[:200] else "F", dnp=bool(attr and "dnp" in attr.group(1).split()))
    return out


def main(path):
    P = read(path)
    boxes, bare = {}, []
    for r, p in P.items():
        if p["dnp"] or re.match(r"(TP|H|FID|KT|NT)\d", r):
            continue
        try:
            loc, _ = M.local_solids(p["fp"])
        except SystemExit:
            fp = M.footprint(p["fp"]); bb = fp["fab"] or fp["crtyd"]
            if p["fp"] not in HEIGHT or bb is None:
                bare.append(r); continue
            loc = [b(bb[0], bb[1], 0.0, bb[2], bb[3], HEIGHT[p["fp"]])]
        boxes[r] = [M.to_board(q, p["x"], p["y"], p["rot"], p["side"]) for q in loc]
    if bare:
        print("no height known for: %s (give one in HEIGHT)" % " ".join(sorted(bare)))
    bad, n, jacks = list(bare), 0, 0
    for r, p in sorted(P.items()):
        if not re.match(r"J\d", r) or p["dnp"]:
            continue
        plug = PLUG.get(p["fp"]) or [(w, q) for k, w, bl in M.MATE.get(p["fp"], []) for q in bl]
        if not plug:
            print("%-5s %s" % (r, OTHER.get(p["fp"], "NO PLUG KNOWN")))
            if p["fp"] not in OTHER:
                bad.append(r)
            continue
        jacks += 1; near = (99.0, "")
        for what, q in plug:
            z = q[2]
            g = M.to_board(q, p["x"], p["y"], p["rot"], p["side"])
            for o, bl in boxes.items():
                if o == r or P[o]["side"] != p["side"]:
                    continue
                for k in bl:
                    n += 1
                    dx = max(g[0] - k[3], k[0] - g[3], 0.0); dy = max(g[1] - k[4], k[1] - g[4], 0.0)
                    top = (k[5] if p["side"] == "F" else -M.T - k[2]) + SOLDER
                    d = (dx * dx + dy * dy) ** 0.5
                    gap = max(d, z - top) if d else z - top
                    if gap < near[0]:
                        near = (gap, "%s (%s, top at %.2f mm) and %s (%.2f mm up)" % (o, P[o]["fp"][:24], top, what, z))
        ok = near[0] >= CLEAR - 1e-9
        print("%-5s %-4s nearest %.2f mm: %s" % (r, "ok" if ok else "BAD", near[0], near[1]))
        if not ok:
            bad.append(r)
    print("plug_check: %d connectors, %d pairs of boxes" % (jacks, n))
    if not n or not jacks:
        print("plug_check: FAIL: nothing was compared"); return 1
    print("plug_check: %s" % ("FAIL: %s" % " ".join(bad) if bad else "ok"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else BOARD))
