#!/usr/bin/env python3
"""The connector labels on DroneChirp-ECP5's cover (the label helper, 2026-11-26; Jason, Prompt 56).

Each RF connector's label (gen/silk.py's LABELS: the same two lines as on the silkscreen; docs/HARNESS.md "Connector
labels" has each one's source) is debossed into the cover's outer face beside the connector's opening:

  - the SMAs through the jack-end wall (J201, J101, J402, J301) (and TRIG OUT J1401 until 2026-11-27, when it moved to
    the digital end's guard and takes that guard's rule below): on
    the roof behind the jack (the rim over the notches is too narrow for two lines);
  - the GNSS jacks J701/J801 (their notches in the side walls): on the roof by the notch;
  - the bench SerDes jacks J1003/J1004 in the digital end's open guard: on the roof by the guard;
  - the zone's test points' capped ports: on the roof beside the cap's flange (10 mm).

Debossed, not raised: the shells print roof (floor) down, and raised letters on that face would hold the shell off
the bed.  DEPTH 0.4 mm into the 1.6 mm roof, Liberation Sans Bold, SIZE 2.5 mm capitals (the regular width: its
0.5 mm stems are wider than the narrow face's, for a 0.4 mm nozzle).  A cut-in label cannot reach into an opening's
or a part's clearance; each one also stays MARGIN clear of every port's cap flange or opening, the zip-tie grooves,
the guards' openings, the faces' edges and the other labels.  Placed nearest its connector, read from that face,
upright or turned 90 degrees; never nearer another labelled connector than its own.

    python3 mech/labels.py        # list where each label goes (mech/board_scad.py writes them into board.scad)
"""
import ast
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get("MECH_ROOT") or os.path.dirname(HERE)
FONT_FILE = "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"
FONT = "Liberation Sans:style=Bold"
SIZE = 2.5                    # mm, OpenSCAD's text size: the capitals' height
PITCH = 3.6                   # mm between the two lines' centres
DEPTH = 0.4                   # mm, debossed
EM = 1.36                     # OpenSCAD's em per unit of size (Liberation Sans Bold: "NO DC <+20dBm" at 2.5 is 26.76 mm)
MARGIN = 1.0                  # mm clear of a flange, a groove, an edge
APART = 3.0                   # mm between two labels, so that each reads as its own
FLANGE = {"MMCX": (10.0, 10.0), "TC2030": (14.6, 11.0)}     # the caps' flanges (cover.scad's cap())
REACH = 14.0                  # mm: a label's box no further than this from its target
STEP = 0.5


def labels():
    """gen/silk.py's LABELS, read without pcbnew."""
    src = open(os.path.join(ROOT, "gen", "silk.py")).read()
    m = re.search(r"^LABELS = (\{.*?^\})", src, re.S | re.M)
    return ast.literal_eval(m.group(1))


def scad(name, path=os.path.join(HERE, "cover.scad")):
    m = re.search(r"\b%s\s*=\s*([-\d.]+|\[[^\]]*\])\s*;" % name, open(path).read())
    return ast.literal_eval(m.group(1))


_W = {}


def width(s):
    """The ink width of `s` in mm at SIZE (from the font's metrics; OpenSCAD renders the same glyphs)."""
    if not _W:
        from fontTools.ttLib import TTFont
        f = TTFont(FONT_FILE)
        _W.update(cmap=f.getBestCmap(), hmtx=f["hmtx"], glyf=f["glyf"], upem=f["head"].unitsPerEm)
    cm, hm, gl = _W["cmap"], _W["hmtx"], _W["glyf"]
    adv = sum(hm[cm[ord(c)]][0] for c in s)
    lsb = hm[cm[ord(s[0])]][1]
    last = cm[ord(s[-1])]
    rsb = hm[last][0] - getattr(gl[last], "xMax", hm[last][0])
    return (adv - lsb - rsb) / float(_W["upem"]) * EM * SIZE


def box_of(lines, rot):
    """The label's (half width along x, half height along y) in the board's frame."""
    w = max(width(s) for s in lines) / 2.0 + 0.2
    h = (PITCH + SIZE) / 2.0 + 0.2
    return (w, h) if rot == 0 else (h, w)


def _gap_pt(b, x, y):
    return max(b[0] - x, x - b[2], b[1] - y, y - b[3], 0.0)


def _gap_box(a, b):
    return max(b[0] - a[2], a[0] - b[2], b[1] - a[3], a[1] - b[3], 0.0)


def place(targets, regions, keepout, walls=None, order=None):
    """targets: {ref: (faces, x, y, kind, rot, group)}: where each label is wanted (its connector, or its opening's
    edge), the faces it may go on in order ("F" the roof, "B" the floor, "L" / "R" the left / right wall's outside),
    the rotation it reads best in, and its group ("end": the jacks along the jack end, told apart by x alone);
    regions: {face: [boxes]} the flat outer faces a label may lie in, (x0, y0, x1, y1) on the roof and floor and
    (y0, z0, y1, z1) on a wall; keepout: {face: [box or ("circle", x, y, r)]}; walls: {"L": x, "R": x}.
    Returns [(ref, line 1, line 2, x, y, rot, face, gap, z)] (z: a wall label's centre) and the refs with no room."""
    L = labels()
    walls = walls or {}
    out, miss = [], []
    taken = {f: [] for f in "FBLR"}
    for ref in (order or [r for r in L if r in targets]):
        faces, tx, ty, _, prot, grp = targets[ref]
        lines = L[ref]
        cand = []

        def ambiguous(b, g, cx):
            """Nearer another labelled connector than its own: it would read as that one's."""
            if grp == "end":
                ends = [abs(cx - t[1]) for r2, t in targets.items() if r2 != ref and t[5] == "end"]
                if ends and min(ends) < abs(cx - tx):
                    return True
                others = [_gap_pt(b, t[1], t[2]) for r2, t in targets.items() if r2 != ref and t[5] != "end"]
            else:
                others = [_gap_pt(b, t[1], t[2]) for r2, t in targets.items() if r2 != ref]
            return min(others + [99.0]) < g + 2.0

        for fi, face in enumerate(faces):
            if face in "LR":                                   # a wall: along it, the two lines one over the other
                hw, hh = box_of(lines, 0)
                xw = walls[face]
                for (y0, z0, y1, z1) in regions.get(face, []):
                    zc = (z0 + z1) / 2.0
                    n = int((y1 - y0) / STEP) + 1
                    for i in range(n):
                        yc = y0 + i * STEP
                        fb = (xw - 0.5, yc - hw, xw + 0.5, yc + hw)
                        g = _gap_pt(fb, tx, ty)
                        if g > REACH:
                            continue
                        key = (ambiguous(fb, g, xw), 0 if g <= 3.0 else 1 if g <= 8.0 else 2, fi, False, round(g, 1),
                               round(abs(yc - ty), 1))
                        cand.append((key, yc, zc, 0, (yc - hw, zc - hh, yc + hw, zc + hh), g, face))
                continue
            for rot in (0, 90):
                hw, hh = box_of(lines, rot)
                n = int(2 * (REACH + max(hw, hh)) / STEP) + 1
                for i in range(n):
                    cx = tx - REACH - hw + i * STEP
                    for j in range(n):
                        cy = ty - REACH - hh + j * STEP
                        b = (cx - hw, cy - hh, cx + hw, cy + hh)
                        g = _gap_pt(b, tx, ty)
                        if g > REACH:
                            continue
                        key = (ambiguous(b, g, cx), 0 if g <= 3.0 else 1 if g <= 8.0 else 2, fi, rot != prot,
                               round(g, 1), round(abs(cx - tx) + abs(cy - ty), 1))
                        cand.append((key, cx, cy, rot, b, g, face))
        cand.sort(key=lambda c: c[0])
        got = None
        for key, cx, cy, rot, b, g, face in cand:
            if not any(r[0] + MARGIN <= b[0] and r[1] + MARGIN <= b[1] and b[2] <= r[2] - MARGIN and b[3] <= r[3] - MARGIN
                       for r in regions[face]):
                continue
            bad = False
            for k in keepout.get(face, []) + [("label",) + t for t in taken[face]]:
                if k[0] == "circle":
                    _, x, y, r = k
                    nx, ny = min(max(x, b[0]), b[2]), min(max(y, b[1]), b[3])
                    bad = (nx - x) ** 2 + (ny - y) ** 2 < (r + MARGIN) ** 2
                else:
                    m = APART if k[0] == "label" else MARGIN
                    k = k[1:] if k[0] == "label" else k
                    bad = not (b[2] <= k[0] - m or k[2] <= b[0] - m or b[3] <= k[1] - m or k[3] <= b[1] - m)
                if bad:
                    break
            if not bad:
                got = (cx, cy, rot, b, g, face)
                break
        if got is None:
            miss.append(ref)
            continue
        cx, cy, rot, b, g, face = got
        taken[face].append(b)
        if face in "LR":                                       # (x, y) the wall's outside at the label's centre; z
            out.append((ref, lines[0], lines[1], walls[face], cx, 0, face, g, cy))
        else:
            out.append((ref, lines[0], lines[1], cx, cy, rot, face, g, 0.0))
    return out, miss


def scad_rows(rows):
    """board.scad's LABELS: [ref, line 1, line 2, x, y, rotation, face, z (a wall label's centre)]."""
    f = lambda v: ("%.2f" % v).rstrip("0").rstrip(".")
    return ["[%s]" % ", ".join(['"%s"' % r, '"%s"' % a, '"%s"' % b, f(x), f(y), str(rot), '"%s"' % face, f(z)])
            for r, a, b, x, y, rot, face, _, z in rows]


def main():
    import board_scad
    rows, miss = board_scad.label_rows()
    for r in rows:
        print("%-6s %s  (%6.2f, %6.2f%s) rot %3d  %d mm from its connector: %s | %s" % (
            r[0], r[6], r[3], r[4], ", z %.1f" % r[8] if r[6] in "LR" else "", r[5], r[7], r[1], r[2]))
    if miss:
        print("NO ROOM: " + " ".join(miss))


if __name__ == "__main__":
    sys.path.insert(0, HERE)
    main()
