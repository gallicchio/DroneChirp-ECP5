"""DroneChirp-ECP5's heater layout: the four groups' 2512 heaters and BCP56s (bottom) and the loop sensors (top), as
sim/thermal_layout.py found them for this board, and the BCP56s' emitter-sense and base resistors beside them.

    python3 gen/heaters_ecp5.py build/tl_ecp5_X.json [which]    rewrites LAYOUT below from a search's saved layout

gen/placement.py takes ANCHORS after the pod's rev B heater block (which this replaces).  build/thermal_layout_ecp5.json
is the layout firmware/tools/heater_design.py derives the loops' gains from (sim/thermal_layout.py --show ... --out).
"""
import json, math, os, re, sys

# ---- the layout (written by main(); board millimetres, the pod's frame, y down) ----
SOURCE = 'tl_ecp5_rf_w65.json layout 0 (searched with --hot-weight 0.75): prop wash 1.43 C, hot day 1.91 C, hottest 84.8 C'
LAYOUT = {
    'Q501': (65.0, 32.0, 0.0, 'B'),
    'Q502': (73.0, 124.0, 0.0, 'B'),
    'Q503': (24.0, 132.0, 0.0, 'B'),
    'Q504': (15.0, 43.0, 0.0, 'B'),
    'R507': (72.0, 32.0, 90.0, 'B'),
    'R508': (62.5, 40.0, 90.0, 'B'),
    'R509': (38.5, 45.0, 90.0, 'B'),
    'R510': (38.5, 37.0, 90.0, 'B'),
    'R511': (14.0, 33.0, 90.0, 'B'),
    'R518': (45.5, 131.5, 0.0, 'B'),
    'R519': (40.0, 118.0, 0.0, 'B'),
    'R520': (43.0, 111.0, 0.0, 'B'),
    'R521': (43.0, 105.0, 0.0, 'B'),
    'R522': (36.5, 105.5, 90.0, 'B'),
    'R529': (10.0, 125.0, 90.0, 'B'),
    'R530': (10.5, 117.0, 90.0, 'B'),
    'R531': (29.5, 112.0, 0.0, 'B'),
    'R532': (45.0, 93.0, 90.0, 'B'),
    'R533': (41.0, 53.0, 90.0, 'B'),
    'R543': (3.5, 40.5, 90.0, 'B'),
    'R544': (8.0, 41.5, 90.0, 'B'),
    'R545': (15.0, 49.0, 0.0, 'B'),
    'R546': (59.5, 59.0, 0.0, 'B'),
    'R547': (63.5, 65.0, 0.0, 'B'),
    'U505': (77.0, 32.0, 0.0, 'F'),
    'U506': (48.0, 128.0, 0.0, 'F'),
    'U507': (10.0, 112.0, 0.0, 'F'),
    'U508': (3.0, 37.0, 0.0, 'F'),
}
# ---- end of the layout ----

# each BCP56's resistors: (emitter sense 1206 by pin 3, base 0402 by pin 1); None: left where gen/placement.py puts it
DRIVE = {"Q501": ("R505", None), "Q502": (None, None), "Q503": ("R527", "R526"), "Q504": ("R541", None)}
# SOT-223-3_TabPin2: pins 1-3 at local x -3.15, y -2.3 / 0 / +2.3 (the library footprint)
_PIN = {"1": (-3.15, -2.3), "3": (-3.15, 2.3)}


def _place(local, pos):
    """gen/placement.place_pt without importing it (it imports this file)."""
    x, y, rot, side = pos
    lx, ly = local
    if side == "B":
        ly = -ly
    c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    return (x + lx * c + ly * s, y - lx * s + ly * c)


def _drive(q, pos):
    """The anchors of q's emitter-sense and base resistors: centred on their pin's line, 2.85 mm (1206) or 2.1 mm
    (0402) past the pin row, outward from the transistor, turned along the row."""
    out = {}
    cx, cy = pos[:2]
    p2 = _place((-3.15, 0.0), pos)
    ux, uy = p2[0] - cx, p2[1] - cy
    n = math.hypot(ux, uy)
    ux, uy = ux / n, uy / n
    rot = 90 if abs(ux) > abs(uy) else 0
    for ref, pin, d in zip(DRIVE.get(q, (None, None)), ("3", "1"), (2.85, 2.1)):
        if ref:
            px, py = _place(_PIN[pin], pos)
            out[ref] = (round(px + ux * d, 3), round(py + uy * d, 3), float(rot), pos[3])
    return out


# a drive resistor whose spot beside its pin meets a heater of this layout: by hand (gen/placement.py reports it)
OVERRIDE = {
    "R541": (21.0, 41.0, 90.0, "B"),   # Q504's emitter sense: past the BCP56's tab (R544 stands beside its pins, R511 above)
}


def anchors():
    out = {}
    for ref, pos in LAYOUT.items():
        out[ref] = tuple(pos)
        if ref.startswith("Q"):
            out.update(_drive(ref, tuple(pos)))
    out.update({r: v for r, v in OVERRIDE.items() if r in out})
    return out


ANCHORS = anchors()


def main():
    path = sys.argv[1]
    which = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    lay = json.load(open(path))["layouts"][which]
    new = {}
    for h in lay["heaters"]:
        new[h["ref"]] = (float(h["x"]), float(h["y"]), float(h["rot"]), h.get("side", "B"))
    for s in lay["sensors"]:
        new[s["ref"]] = (float(s["x"]), float(s["y"]), 0.0, "F")
    me = os.path.abspath(__file__)
    text = open(me).read()
    body = "SOURCE = %r\nLAYOUT = {\n%s}\n" % (
        "%s layout %d: worst %.2f C, hottest %.1f C" % (os.path.basename(path), which, lay["worst_c"],
                                                         lay["hottest_part_c"]),
        "".join("    %r: %r,\n" % (r, new[r]) for r in sorted(new, key=lambda r: (r[0], int(r[1:])))))
    text = re.sub(r"(# ---- the layout .*?\n)(.*?)(# ---- end of the layout ----)", lambda m: m.group(1) + body + m.group(3),
                  text, flags=re.S)
    open(me, "w").write(text)
    print("gen/heaters_ecp5.py: %d anchors from %s" % (len(new), body.splitlines()[0]))


if __name__ == "__main__":
    main()
