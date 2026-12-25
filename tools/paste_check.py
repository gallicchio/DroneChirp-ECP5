#!/usr/bin/env python3
"""paste_check.py - solder paste is printed for the parts that are fitted, and for no other (the plotted paste layers).

    python3 tools/paste_check.py [gerber directory]        default mfg/release/gerbers
    options: --board FILE (default the project's), --production (as mfg/make_release.py --production leaves parts off)

KiCad 10 plots the paste of a part that is marked "do not fit".  Reflowed with no part on it the paste stands as a dome on
each land, may bridge two lands of an option (a 0 ohm that selects something is then "fitted"), and spoils the land for a
later hand fit (~/pcbs/ai-pcb-design/guide/manufacturing/fab-package-and-order.md, 2026-12-24).  mfg/make_release.py plots
the two paste layers from a copy of the board without those openings (without_paste below); this reads the plotted files:

  - every paste opening the board file gives a FITTED part is flashed once, at its place;
  - no other flash is there: none on a part left off, none that belongs to nothing.

"Fitted" is the netlist's word (not DNP, and a part number to fit), not the board file's attributes, which KiCad's parity
check does not compare.  Exit 1 on any difference, and when nothing was measured.
"""
import collections, math, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for p in (HERE, os.path.join(ROOT, "gen"), os.path.join(ROOT, "mfg")):
    if p not in sys.path:
        sys.path.insert(0, p)
TOL = 0.002                    # mm: a flash against the pad's centre (the files carry 1 nm)
_FP = re.compile(r'\n\t\(footprint "([^"]*)"(.*?)\n\t\)', re.S)
_PAD = re.compile(r'\n\t\t\(pad "([^"]*)" (\w+) (\w+)(.*?)\n\t\t\)', re.S)
_LAYERS = re.compile(r'(\(layers )([^)]*)(\))')


def fitted(production=False):
    """The references JLCPCB fits: on the netlist, not DNP, with a part to order."""
    import fab_notes
    return {r for r, p in fab_notes.netlist().items()
            if not p["dnp"] and not (production and p["production"]) and (p["lcsc"] or p["mpn"])}


def without_paste(text, keep):
    """The board file's text with the paste openings of every footprint not in `keep` taken off: (text, {ref: openings})."""
    gone = collections.OrderedDict()

    def one(m):
        ref = re.search(r'\(property "Reference" "([^"]*)"', m.group(2))
        ref = ref.group(1) if ref else "?"
        if ref in keep:
            return m.group(0)

        def pad(pm):
            lay = _LAYERS.search(pm.group(4))
            names = re.findall(r'"([^"]*)"', lay.group(2)) if lay else []
            rest = [n for n in names if not n.endswith(".Paste")]
            if len(rest) == len(names):
                return pm.group(0)
            gone[ref] = gone.get(ref, 0) + 1
            if not rest:
                return ""                                             # a paste-only opening
            s, e = lay.span()
            body = pm.group(4)[:s] + "(layers %s)" % " ".join('"%s"' % n for n in rest) + pm.group(4)[e:]
            return '\n\t\t(pad "%s" %s %s%s\n\t\t)' % (pm.group(1), pm.group(2), pm.group(3), body)
        return _PAD.sub(pad, m.group(0))
    return _FP.sub(one, text), gone


def openings(B, side):
    """[(ref, pad, x, y)] on the page: every paste opening of the board file on that side ("F" or "B")."""
    return [(f["ref"], p["num"], p["x"], p["y"]) for f in B["fps"] for p in f["pads"]
            if '"%s.Paste"' % side in p["layers"] or '"*.Paste"' in p["layers"]]


def flashes(path):
    """[(x, y)] of a paste Gerber's flashes; a region or a drawn line is not expected and stops the check."""
    t = open(path, encoding="utf-8").read()
    fs = re.search(r"%FSLAX(\d)(\d)Y\d\d\*%", t)
    if not fs or "%MOMM*%" not in t:
        raise SystemExit("paste_check: FAILED: %s: not a metric Gerber as KiCad writes it" % path)
    sc = 10.0 ** int(fs.group(2))
    if "G36*" in t or re.search(r"D01\*", t):
        raise SystemExit("paste_check: FAILED: %s holds regions or drawn lines: teach this check to read them" % path)
    return [(int(a) / sc, int(b) / sc) for a, b in re.findall(r"X(-?\d+)Y(-?\d+)D03\*", t)]


def check(gdir, board=None, production=False, out=print):
    import board_info as BI
    import fab_notes
    B = fab_notes.read_board(board or BI.PCB)
    m = re.search(r"\(aux_axis_origin ([-\d.]+) ([-\d.]+)\)", B["text"])
    ox, oy = (float(m.group(1)), float(m.group(2))) if m else (0.0, 0.0)
    fit = fitted(production)
    bad, n_ok = [], 0
    for side, tag in (("F", "F_Paste"), ("B", "B_Paste")):
        names = [f for f in sorted(os.listdir(gdir)) if tag in f]
        if len(names) != 1:
            raise SystemExit("paste_check: FAILED: the %s Gerber in %s: %s" % (tag, gdir, names or "none"))
        left = collections.defaultdict(list)
        for x, y in flashes(os.path.join(gdir, names[0])):
            left[(round(x, 1), round(y, 1))].append((x, y))

        def take(px, py):
            for i in (-1, 0, 1):
                for j in (-1, 0, 1):
                    k = (round(px + 0.1 * i, 1), round(py + 0.1 * j, 1))
                    for q in left.get(k, ()):
                        if math.hypot(q[0] - px, q[1] - py) < TOL:
                            left[k].remove(q)
                            return True
            return False
        op = openings(B, side)
        for ref, num, x, y in op:
            if ref in fit:
                if take(x - ox, oy - y):
                    n_ok += 1
                else:
                    bad.append("%s pad %s (%s): fitted, and no paste is plotted on it" % (ref, num or "(window)", side))
        for ref, num, x, y in op:
            if ref not in fit and take(x - ox, oy - y):
                bad.append("%s pad %s (%s): the part is not fitted, and paste is plotted on it" % (ref, num or "(window)", side))
        for l in left.values():
            bad += ["a flash at (%.3f, %.3f) of %s belongs to no pad" % (x, y, names[0]) for x, y in l]
    for b in bad[:60]:
        out("  " + b)
    if not n_ok:
        bad.append("nothing measured")
    unfit = sorted({r for s in "FB" for r, _n, _x, _y in openings(B, s) if r not in fit})
    out("paste_check: %s: %d openings of fitted parts plotted once each; %d parts not fitted (%s); %d wrong" % (
        "FAILED" if bad else "ok", n_ok, len(unfit), " ".join(unfit) or "none", len(bad)))
    return bad


def main(argv):
    a = [x for x in argv if x != "--production"]
    board = a[a.index("--board") + 1] if "--board" in a else None
    pos = [x for i, x in enumerate(a) if not x.startswith("--") and (i == 0 or a[i - 1] != "--board")]
    gdir = pos[0] if pos else os.path.join(ROOT, "mfg", "release", "gerbers")
    return 1 if check(gdir, board, "--production" in argv) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
