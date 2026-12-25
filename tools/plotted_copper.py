#!/usr/bin/env python3
"""The plotted copper laid over the copper that was simulated: every layer, the whole board, both ways.

    ~/.local/micromamba/envs/em/bin/python tools/plotted_copper.py [GERBER FOLDER] [BOARD.kicad_pcb]
                                                    default mfg/release/gerbers and the board of gen/board_info

The fab gets the gerbers; every field solve, drop and capacitance came from the board file through
sim/em_lib/board_geom.py.  This reads the gerbers with a parser of its own (flashes, strokes, regions, KiCad's
RoundRect and free-polygon macros), takes the solver's copper from board_geom, subtracts each from the other and forgives
0.02 mm along every edge.  What is left over is listed with its place.  Copper lettering and drawings (no net: aperture
function NonConductor), unplated holes and the bridge inside a net tie are the only things excused.  Exit 1 if
anything is left.

2026-12-24, after ai-pcb-design's verification/gates.md, rule 34."""
import glob
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [os.path.join(ROOT, "gen"), HERE, os.path.join(ROOT, "sim", "em_lib")]
import board_geom                                                                          # noqa: E402
import board_info as BI                                                                    # noqa: E402
from shapely import affinity                                                               # noqa: E402
from shapely.geometry import LineString, Point, Polygon, box                               # noqa: E402
from shapely.ops import unary_union                                                        # noqa: E402

LAYERS = ("F.Cu", "In1.Cu", "In2.Cu", "In3.Cu", "In4.Cu", "B.Cu")
FORGIVE = 0.02


def aperture(kind, par, macros):
    p = [float(x) for x in par.split("X")] if par else []
    if kind == "C":
        return Point(0, 0).buffer(p[0] / 2, 24)
    if kind == "R":
        return box(-p[0] / 2, -p[1] / 2, p[0] / 2, p[1] / 2)
    if kind == "O":
        w, h = p[0], p[1]
        r = min(w, h) / 2
        a = LineString([(-(w / 2 - r), 0), (w / 2 - r, 0)]) if w > h else LineString([(0, -(h / 2 - r)), (0, h / 2 - r)])
        return a.buffer(r, 24)
    if kind == "RoundRect":
        q = [(p[i], p[i + 1]) for i in range(1, 9, 2)]
        return unary_union([Polygon(q).buffer(0)] + [LineString([q[i], q[(i + 1) % 4]]).buffer(p[0], 24) for i in range(4)])
    out = []
    for body in macros[kind]:                                  # KiCad's free polygons: outline primitives with one angle
        f = body.split(",")
        if f[0] != "4":
            raise ValueError("macro %s: primitive %s is not read" % (kind, f[0]))
        n = int(f[2])
        xy = [float(x) for x in f[3:3 + 2 * (n + 1)]]
        out.append(affinity.rotate(Polygon(list(zip(xy[::2], xy[1::2]))).buffer(0), p[0] if p else 0, origin=(0, 0)))
    return unary_union(out)


def read_gerber(path):
    """(copper with a net's function, copper of lettering and drawings): two geometries, y down as the board file has it."""
    text = open(path, encoding="utf-8", errors="replace").read()
    if re.search(r"%LPC\*%", text):
        raise ValueError(path + ": clear polarity is not read")
    scale = 10 ** int(re.search(r"%FSLAX\d(\d)Y", text).group(1))
    macros, ap, func, fn = {}, {}, {}, ""
    for m in re.finditer(r"%AM(\w+)\*\n(.*?)%", text, re.S):
        macros[m.group(1)] = [b.replace("\n", "") for b in m.group(2).split("*") if b.strip() and not b.strip().startswith("0 ")]
    copper, marks, cur, poly, x, y, region = [], [], None, [], 0.0, 0.0, False
    for line in text.splitlines():
        if line.startswith("%TA.AperFunction"):
            fn = line.split(",")[1].rstrip("*%")
        elif line.startswith("%TD"):
            fn = ""
        elif line.startswith("%ADD"):
            m = re.match(r"%ADD(\d+)(\w+?),?([-\d.X]*)\*%", line)
            ap[m.group(1)] = aperture(m.group(2), m.group(3), macros)
            func[m.group(1)] = fn
        elif re.fullmatch(r"D\d+\*", line):
            cur = line[1:-1]
        elif line == "G36*":
            region, poly = True, []
        elif line == "G37*":
            region = False
            if len(poly) > 2:
                copper.append(Polygon(poly).buffer(0))
        elif line.startswith(("G02", "G03", "G75")) and "D01" in line:
            raise ValueError(path + ": arcs are not read")
        else:
            m = re.match(r"(?:X(-?\d+))?(?:Y(-?\d+))?D0([123])\*", line)
            if not m:
                continue
            nx = int(m.group(1)) / scale if m.group(1) else x
            ny = -int(m.group(2)) / scale if m.group(2) else y
            if region:
                if m.group(3) == "2" and len(poly) > 2:
                    copper.append(Polygon(poly).buffer(0))
                poly = [(nx, ny)] if m.group(3) == "2" else poly + [(nx, ny)]
            elif m.group(3) != "2":
                a = ap[cur]
                into = marks if func[cur] == "NonConductor" else copper
                if m.group(3) == "3":
                    into.append(affinity.translate(affinity.scale(a, 1, -1, origin=(0, 0)), nx, ny))
                else:
                    into.append(LineString([(x, y), (nx, ny)]).buffer((a.bounds[2] - a.bounds[0]) / 2, 16))
            x, y = nx, ny
    return unary_union(copper), unary_union(marks)


def simulated(B, layer):
    """(the solver's copper, the rings of it that KiCad does not plot).  Vias and through pads whose footprint says "remove
    unused layers" keep a ring on an inner layer only where other copper of their net meets it.  The solver's windows draw
    every via's ring on every layer (board_geom.Window), so they see a little more capacitance at a via than the board has."""
    from shapely.strtree import STRtree
    copper = [(t[1], LineString([(t[2], t[3]), (t[4], t[5])]).buffer(t[6] / 2, 16)) for t in B.items["tracks"] if t[0] == layer]
    copper += [(f[1], f[2]) for f in B.items["fills"] if f[0] == layer]
    for p in B.items["pads"]:
        hole = p[5] and Point(p[7]).buffer(p[5][0] / 2 + 0.001, 24)
        if layer in p[3] and not (p[6] == "np_thru_hole" and hole.contains(p[4])):         # a hole with no ring of its own
            copper.append((p[2], p[4]))
    tree = STRtree([g for _, g in copper])
    rings, bare = [], []
    for v in B.items["vias"]:
        ring = Point(v[0], v[1]).buffer(v[2] / 2, 24)
        if layer in ("F.Cu", "B.Cu") or any(copper[i][0] == v[4] and copper[i][1].intersects(ring) for i in tree.query(ring)):
            rings.append(ring)
        else:
            bare.append(ring)
    return unary_union([g for _, g in copper] + rings), len(bare)


def net_ties(B, pcb):
    """The places inside a net tie, between its pads: copper that belongs to the footprint and to no net."""
    text = open(pcb, encoding="utf-8").read()
    refs = {re.search(r'"Reference" "([^"]*)"', f).group(1) for f in text.split("\n\t(footprint ")[1:]
            if "(net_tie_pad_groups" in f.split("\n\t)")[0]}
    return unary_union([unary_union([p[4] for p in B.items["pads"] if p[0] == r]).convex_hull for r in refs]) if refs else Point(0, 0).buffer(0)


def main(argv):
    folder = argv[0] if argv else os.path.join(ROOT, "mfg", "release", "gerbers")
    pcb = argv[1] if len(argv) > 1 else BI.PCB
    B, bad, total, unused = board_geom.Board(pcb), 0, 0.0, 0
    ties = net_ties(B, pcb)
    for layer in LAYERS:
        f = glob.glob(os.path.join(folder, "*-%s.g*" % layer.replace(".", "_")))
        if len(f) != 1:
            print("  FAULT no one file for %s in %s" % (layer, folder))
            return 1
        plot, marks = read_gerber(f[0])
        sim, bare = simulated(B, layer)
        unused += bare
        a, b = plot.bounds, sim.bounds
        dx, dy = round(b[0] - a[0], 3), round(b[1] - a[1], 3)          # the drill origin: the plot counts from the board's corner
        plot, marks = (affinity.translate(g, dx, dy) for g in (plot, marks))
        total += plot.area
        for name, one, other in (("plotted, not simulated", plot, unary_union([sim, marks, ties])), ("simulated, not plotted", sim, plot)):
            left = one.difference(other.buffer(FORGIVE)).buffer(-0.001)
            for g in getattr(left, "geoms", [left]):
                if g.area > 1e-4:
                    bad += 1
                    c = g.representative_point()
                    if bad <= 40:
                        print("  FAULT %s: %s, %.4f mm2 at (%.2f, %.2f)" % (layer, name, g.area, c.x, c.y))
    if total < 1000:
        print("  FAULT only %.0f mm2 of copper read" % total)
        bad += 1
    print("plotted copper: %d layers, %.0f mm2 plotted, %d places differ by more than %.2f mm; %d unused via rings are left "
          "out of the plot, which the solver's windows draw" % (len(LAYERS), total, bad, FORGIVE, unused))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
