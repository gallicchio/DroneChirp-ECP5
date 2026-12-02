"""Helpers every sheet's generator uses (after GPiBridge's gen/schematic.py).

A sheet module calls begin(sch) and then places parts with part()/hpart()/vpart(),
draws wires with W(), and puts notes at nodes with note().  Coordinates are
millimetres, x right, y DOWN, on the 1.27 mm grid.

Reference designators are numbered by board, so the silkscreen says which board a
part belongs to: base 1-99, tree 101-199, perch 201-299, bat 301-399, the owl token
401-499, the cat token 501-599.
"""
import math, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, HERE)
import kisch
from parts import PARTS, LIB
kisch.POWER_LIB = LIB

G = 2.54
RC3 = 0                  # the netlist revision being drawn: 0 is RC2.1 (hardware/, never changed by RC3's work); N >= 1
#                          is RC3's netlist revision N, drawn into build/rc3/frozen_hw_rc3_N by `gen/schematic.py --rc3 N`.
#                          A sheet tests `U.RC3 >= n` round each change, with the item's number from docs/review/DECISIONS.md
NOTE = (255, 255, 194)
SIG = (214, 236, 255)          # the signal on a wire: frequency, level, bandwidth, DC (gen/levels.py)
S = None                 # the sheet being drawn
REFS = {}                # ref -> part key, across every sheet (one panel, one netlist)
_flags = None


_n = {}
_base = 0
ROLES = {}               # role -> ref: what each part is for, for the placement (gen/placement.py)
_tag = None


def tag(name):
    """Name the role of the next part placed (part(), down(), up(), series()...)."""
    global _tag
    assert name not in ROLES, "role %s used twice" % name
    _tag = name


WIRED = set()            # the sheets redrawn with wires (gen/schematic.py sets it): they take a part's name and value on
#                          two grid rows; a sheet not yet redrawn keeps the offsets it was laid out with
_two_rows = False


def begin(sch, ref_base=0):
    """Start drawing `sch`; its automatically numbered references (R, C, D, TP) start
    after ref_base (0 for the base board, 100 for the tree, 200 for the perch...)."""
    global S, _flags, _base
    global _two_rows
    S = sch
    _two_rows = sch.filename in WIRED
    _flags = iter("#FLG_%s%02d" % (sch.filename.split(".")[0], i) for i in range(1, 99))
    _base = ref_base
    _n.clear()


# Parts a prototype carries and a production build leaves off: the MMCX test jacks (CLAUDE_PCB.md section 9, "every
# test point a jack, unpopulated in production").  Each gets the field Production = DNP, which the netlist carries;
# mfg/make_release.py --production drops them from the BOM and the placement list.  production="fit" keeps one that
# uses the same part for a working output (TRIG OUT).
PRODUCTION_DNP = {"MMCX"}


def part(key, ref, x, y, rot=0, unit=1, value=None, mirror=None, text="auto", fsize=1.27, sym=None, production=None, **kw):
    """Place PARTS[key] as `ref`.  text: "auto" (reference above, value below), "right"
    (both to the right of a vertical part), "left", or "hide"."""
    assert ref not in REFS or REFS[ref] == key, "reference %s used twice" % ref
    p = dict(PARTS[key])
    if sym:
        p["sym"] = LIB + ":" + sym
    fields = {"MPN": p["mpn"]} if p.get("mpn") else {}
    if (key in PRODUCTION_DNP and production != "fit") or production == "dnp":
        fields["Production"] = "DNP"
    value = p["value"] if value is None else value
    if text == "right":
        dx = 2.8 if p["sym"].endswith(":C") or p["sym"].endswith(":C_Polarized") else (3.4 if p["sym"].endswith(":LED") or p["sym"].endswith(":D_TVS") or p["sym"].endswith(":Ferrite_Bead") else 1.9)
        kw.setdefault("ref_at", (x + dx, y - (1.27 if _two_rows else 0.3)))   # two grid rows: kisch snaps a field's anchor
        kw.setdefault("val_at", (x + dx, y + (0.0 if _two_rows else 0.3)))    # to 1.27 mm, and a name and a value on one anchor touch
    elif text == "left":
        dx = 2.8 if p["sym"].endswith(":C") or p["sym"].endswith(":C_Polarized") else 1.9
        kw.setdefault("ref_at", (x - dx, y - (1.27 if _two_rows else 0.3)))
        kw.setdefault("val_at", (x - dx, y + (0.0 if _two_rows else 0.3)))
        kw.setdefault("justify", "right")
    elif text == "hide":
        kw["hide_ref"] = kw["hide_value"] = True
    if p["fp"].split(":")[-1].startswith("Coil_"):
        kw.setdefault("in_bom", False)       # copper, not a part: as its footprint says
    pl = S.sym(p["sym"], x, y, rot=rot, ref=ref, value=value, footprint=p["fp"], unit=unit, mirror=mirror,
               lcsc=p["lcsc"], fields=fields, fsize=fsize, **kw)
    REFS[ref] = key
    global _tag
    if _tag:
        ROLES[_tag] = ref
        _tag = None
    return pl


def part_at_pin(key, ref, pin, x, y, rot=0, **kw):
    """Place PARTS[key] so that its `pin` lands exactly at (x, y) (a chip whose RF pin must sit
    on a line that other parts share)."""
    lib_id = PARTS[key]["sym"] if not kw.get("sym") else LIB + ":" + kw["sym"]
    node, pins = kisch.SYMS.get(lib_id)
    unit = kw.get("unit", 1)
    for p in pins:
        if p["num"] == str(pin) and p["unit"] in (0, unit) and p.get("style", 0) in (0, kw.get("style", 1)):
            dx, dy = kisch._xform(p["x"], p["y"], rot, kw.get("mirror"))
            return part(key, ref, x - dx, y - dy, rot=rot, **kw)
    raise KeyError("pin %s not on %s" % (pin, lib_id))


def pin_at(key, pin, x, y, rot=0, mirror=None, unit=1, sym=None, style=1):
    """Where PARTS[key]'s `pin` lands if the part is placed at (x, y): for laying out round a part before it is drawn."""
    lib_id = PARTS[key]["sym"] if not sym else LIB + ":" + sym
    node, pins = kisch.SYMS.get(lib_id)
    for p in pins:
        if p["num"] == str(pin) and p["unit"] in (0, unit) and p.get("style", 0) in (0, style):
            dx, dy = kisch._xform(p["x"], p["y"], rot, mirror)
            return (x + dx, y + dy)
    raise KeyError("pin %s not on %s" % (pin, lib_id))


def _pins(pl):
    _, pins = kisch.SYMS.get(pl.lib_id)
    seen, out = set(), []
    for p in pins:
        if p["unit"] in (0, pl.unit) and p.get("style", 0) in (0, getattr(pl, "style", 1)):
            xy = pl.pin(p["num"])
            if xy not in seen:
                seen.add(xy)
                out.append(xy)
    return out


def hpart(key, ref, xc, y, **kw):
    """A two-pin part lying on a horizontal line; returns (left, right)."""
    pl = part(key, ref, xc, y, rot=90, **kw)
    a, b = sorted(_pins(pl), key=lambda q: q[0])
    return a, b


def vpart(key, ref, x, yc, **kw):
    """A two-pin part standing on a vertical line; returns (top, bottom)."""
    kw.setdefault("text", "right")
    if PARTS[key]["sym"].endswith(":D_TVS"):
        kw.setdefault("rot", 270)                    # KiCad draws diodes lying down; 270 stands it up with the cathode (pin 1) on top
    pl = part(key, ref, x, yc, **kw)
    a, b = sorted(_pins(pl), key=lambda q: q[1])
    return a, b


def gnd(x, y, net="GND"):
    return S.power(net, x, y)


def flag(net, x, y, **kw):
    return S.power(net, x, y, **kw)


WIRE_ORIGIN = {}         # (x0, y0, x1, y1) -> "file:line" of the call that drew it (for the checker)


def W(*pts):
    import inspect
    fr = inspect.stack()[1]
    where = "%s:%d" % (os.path.basename(fr.filename), fr.lineno)
    for a, b in zip(pts, pts[1:]):
        key = tuple(round(v, 2) for v in (a[0], a[1], b[0], b[1]))
        WIRE_ORIGIN[key] = where
        WIRE_ORIGIN[(key[2], key[3], key[0], key[1])] = where
    S.wires(*pts)


def J(x, y):
    S.junction(x, y)


def pwr_flag(x, y, rot=0):
    return S.sym(PARTS["PWR_FLAG"]["sym"], x, y, rot=rot, ref=next(_flags), value="PWR_FLAG", footprint="",
                 in_bom=False, on_board=False, hide_ref=True, hide_value=True)


def label(x, y, name, size=1.0, justify="left bottom"):
    """A net name on a wire (the wire carries on: nothing disappears)."""
    S.label(x, y, name, size=size, justify=justify)


PENDING = []             # notes wait until the sheet is drawn, then flush_notes() places them clear of everything


def note(x, y, text, cols=44, size=1.0):
    PENDING.append(("note", x, y, text, cols, size, NOTE))


def sig(x, y, text, cols=24, size=1.0):
    """A blue box stating what is on the wire beside it: frequency, level, bandwidth, DC offset
    (the strings come from gen/levels.py, i.e. from sim/budget.py)."""
    PENDING.append(("sig", x, y, text, cols, size, SIG))


def _note_box(x, y, text, cols, size):
    import math
    s = kisch.wrap(text, cols)
    ww = kisch.text_w(s, size) * 1.15 + 2.5
    h = kisch.text_h(s, size) * 1.05 + 2.4
    ww, h = math.ceil(ww / kisch.GRID) * kisch.GRID, math.ceil(h / kisch.GRID) * kisch.GRID
    return (x, y, x + ww, y + h)


def _area(a, b, pad=0.0):
    w = min(a[2], b[2]) - max(a[0], b[0]) - pad
    h = min(a[3], b[3]) - max(a[1], b[1]) - pad
    return w * h if (w > 0 and h > 0) else 0.0


def _cost(box, texts, items, segs, W, H):
    c = 0.0
    for t in texts:
        c += _area(box, t)
    for it in items:
        c += _area(box, it)
    x0, y0, x1, y1 = box[0] - 0.5, box[1] - 0.5, box[2] + 0.5, box[3] + 0.5
    for (a, b, cc, d) in segs:
        if (min(a, cc) < x1 and x0 < max(a, cc) and min(b, d) < y1 and y0 < max(b, d)):
            c += 30.0
    if x0 < 8 or y0 < 8 or x1 > W - 8 or y1 > H - 25:
        c += 1000.0
    if x1 > W - 110 and y1 > H - 48:                 # the title block (98 x 40 mm at the bottom right)
        c += 1000.0
    return c


def flush_notes(S, radius_x=50.0, radius_y=30.0):
    """Place every pending note at the nearest clear spot (texts, symbol bodies, wires, the page)
    within radius of where it was asked for, nearest first; returns the report lines."""
    report = []
    W, H = S.W, S.H
    steps_x = [0.0] + [s * d for s in (2.54, 5.08, 7.62, 10.16, 12.7, 15.24, 17.78, 20.32, 25.4, 30.48, 35.56, 40.64, 45.72, 50.8) if s <= radius_x for d in (1, -1)]
    steps_y = [0.0] + [s * d for s in (2.54, 5.08, 7.62, 10.16, 12.7, 15.24, 17.78, 20.32, 22.86, 25.4, 27.94, 30.48) if s <= radius_y for d in (1, -1)]
    cands = sorted(((dx, dy) for dx in steps_x for dy in steps_y), key=lambda d: (abs(d[0]) + abs(d[1]), abs(d[1]), abs(d[0])))
    for kind, x, y, text, cols, size, color in list(PENDING):
        box0 = _note_box(x, y, text, cols, size)
        win = (box0[0] - radius_x - 5, box0[1] - radius_y - 5, box0[2] + radius_x + 5, box0[3] + radius_y + 5)
        near = lambda b: b[0] < win[2] and b[2] > win[0] and b[1] < win[3] and b[3] > win[1]
        texts = [t for t in S.texts if near(t)]
        items = [it for it in S.items if not it[4].startswith("sheet:") and near(it)]
        segs = [sg for sg in S._segs if near((min(sg[0], sg[2]), min(sg[1], sg[3]), max(sg[0], sg[2]), max(sg[1], sg[3])))]
        best = None
        for dx, dy in cands:
            box = (box0[0] + dx, box0[1] + dy, box0[2] + dx, box0[3] + dy)
            c = _cost(box, texts, items, segs, W, H)
            if best is None or c < best[0]:
                best = (c, dx, dy)
            if c == 0:
                break
        c, dx, dy = best
        S.note(x + dx, y + dy, text, size=size, cols=cols, color=color)
        if c > 0:
            report.append("  note not clear (cost %.0f): %r at (%.0f,%.0f)" % (c, text[:40], x + dx, y + dy))
        elif abs(dx) + abs(dy) > 15:
            report.append("  note moved %.0f,%.0f: %r" % (dx, dy, text[:40]))
    PENDING.clear()
    return report


def title(x, y, text, size=2.0):
    return S.text(x, y, text, size=size, bold=True)


def box(x, y, w, h):
    """A dashed box round a block."""
    S.rect(x, y, w, h, style="dash", width=0.2)


def decouple(xpin, ypin, caps, refs, rail, gnd_net="GND", side=+1, dy=7.62, pitch=10.16, fsize=1.0):
    """Decoupling at a supply pin that points UP: a short riser to a junction, the rail's
    flag above, and each capacitor hanging to one side of the riser to its own ground.
    caps: part keys, nearest first; refs: their references; side: +1 right, -1 left."""
    yj = ypin - dy
    W((xpin, ypin), (xpin, yj))
    flag(rail, xpin, yj - 2.54)
    W((xpin, yj), (xpin, yj - 2.54))
    x = xpin
    for k, (key, ref) in enumerate(zip(caps, refs)):
        x2 = xpin + side * (k + 1) * pitch
        W((x, yj), (x2, yj))
        x = x2
        t, b = vpart(key, ref, x2, yj + 3.81, fsize=fsize, text="right" if side > 0 else "left")
        gnd(*b, net=gnd_net)
    J(xpin, yj)
    return yj


# ---- drawing helpers every sheet uses ----------------------------------------------
def nref(prefix):
    """The next free reference of a kind (R, C, D, TP), in the order the sheet is drawn,
    after this board's base (begin())."""
    _n[prefix] = _n.get(prefix, _base) + 1
    while "%s%d" % (prefix, _n[prefix]) in REFS:
        _n[prefix] += 1
    return "%s%d" % (prefix, _n[prefix])


def kind(key):
    """The reference letter a part key takes."""
    if key.startswith(("PTC",)):
        return "F"
    if key.startswith(("FB",)):
        return "FB"
    if key.startswith(("ESD", "TVS", "LED", "D")):
        return "D"
    return "C" if key.startswith("C") else "L" if key.startswith("L") else "R"


def down(key, x, y, net="GND", text="right", ref=None, drop=G, fsize=1.0):
    """A two-pin part hanging from the node (x, y): a short drop, the part, then ground
    (or `net`'s flag, or nothing when net is None).  Returns (reference, bottom pin)."""
    ref = ref or nref(kind(key))
    t, b = vpart(key, ref, x, y + drop + 3.81, fsize=fsize, text=text)
    W((x, y), t)
    if net:
        gnd(*b, net=net)
    return ref, b


def up(key, x, y, rail, text="right", ref=None, rise=G, fsize=1.0, **kw):
    """A two-pin part standing on the node (x, y), `rail`'s flag on top (a pull-up).  kw go to part()."""
    ref = ref or nref(kind(key))
    t, b = vpart(key, ref, x, y - rise - 3.81, fsize=fsize, text=text, **kw)
    W(b, (x, y))
    flag(rail, *t)
    return ref, t


def series(key, xc, y, ref=None, above=True, fsize=1.0, **kw):
    """A two-pin part lying on a horizontal line, its name and value stacked above it
    (or below); returns (left, right).  kw go to part() (dnp=True)."""
    ref = ref or nref(kind(key))
    if above:
        r_, v_ = (5.08, 3.81) if _two_rows else (4.3, 3.9)
        return hpart(key, ref, xc, y, ref_at=(xc, y - r_), val_at=(xc, y - v_), fsize=fsize, justify="center", **kw)
    r_, v_ = (3.81, 5.08) if _two_rows else (3.9, 4.3)
    return hpart(key, ref, xc, y, ref_at=(xc, y + r_), val_at=(xc, y + v_), fsize=fsize, justify="center", **kw)


def tp(x, y, value, ref=None, key="TP"):
    """A test pad at (x, y), labelled with what it reads."""
    ref = ref or nref("TP")
    part(key, ref, x, y, value=value, ref_at=(x + 1.5, y - 3.6), val_at=(x + 1.5, y - 1.9), fsize=1.0)
    return ref


def line(y, xs):
    """A horizontal wire through the points xs on row y (pins, taps)."""
    xs = sorted(set(round(x, 3) for x in xs))
    for a, b in zip(xs, xs[1:]):
        W((a, y), (b, y))


def vline(x, ys):
    ys = sorted(set(round(y, 3) for y in ys))
    for a, b in zip(ys, ys[1:]):
        W((x, a), (x, b))


def diode(key, ref, xc, y):
    """A diode lying on a horizontal line, anode on the left; returns (anode, cathode)."""
    d = part(key, ref, xc, y, rot=180, ref_at=(xc, y - 3.0), val_at=(xc, y + 3.3), fsize=1.0)
    return d.pin("2"), d.pin("1")


def block(ref_base):
    """Restart automatic reference numbering at ref_base on the sheet being drawn (one sheet can hold several
    blocks whose references carry their block's hundreds: the clock 1xx, channel A 2xx, channel B 3xx)."""
    global _base
    _base = ref_base
    _n.clear()


def chain(x, y, items, pitch=10.16, fsize=1.0):
    """Draw a left-to-right ladder on the line y, starting at the node (x, y).  items:
        ("S", key, ref)            a series part on the line
        ("P", key, ref)            a shunt part hanging to ground from a junction on the line
        ("T", lkey, lref, ckey, cref)   a parallel trap: L on the line, C bridging it from above
        ("PS", lkey, lref, ckey, cref)  a shunt series resonator: L down from the line, C on down to ground
        ("U", key, ref, text)      a part hanging from the line with one pin (a printed stub)
        ("W", dx)                  just wire
    fsize: the size of every reference and value in the ladder (1.27 where the pitch gives room).
    Returns the end node (x, y)."""
    xc = x
    for it in items:
        k = it[0]
        if k == "S":
            a, b = series(it[1], xc + pitch / 2, y, ref=it[2], fsize=fsize)
            W((xc, y), a)
            xc = b[0]
        elif k == "P":
            xn = xc + pitch / 2
            W((xc, y), (xn, y))
            J(xn, y)
            down(it[1], xn, y, ref=it[2], fsize=fsize)
            xc = xn
        elif k == "T":
            a, b = series(it[1], xc + pitch / 2, y, ref=it[2], above=True, fsize=fsize)
            W((xc, y), a)
            yt = y - 10.16                       # the bridging capacitor's row: clear of the inductor's name and value
            ca, cb = hpart(it[3], it[4], (a[0] + b[0]) / 2, yt, ref_at=((a[0] + b[0]) / 2, yt - 5.08),
                           val_at=((a[0] + b[0]) / 2, yt - 3.81), fsize=fsize, justify="center")
            W(a, (a[0], yt), ca)
            W(b, (b[0], yt), cb)
            J(*a)
            J(*b)
            xc = b[0]
        elif k == "PS":                  # a shunt series resonator: L from the line, C on to ground
            xn = xc + pitch / 2
            W((xc, y), (xn, y))
            J(xn, y)
            t, b = down(it[1], xn, y, net=None, ref=it[2], text="left", fsize=fsize)
            down(it[3], b[0], b[1], ref=it[4], text="left", fsize=fsize)
            xc = xn
        elif k == "PP":                  # a shunt parallel L-C: both from one node to ground, side by side
            xn = xc + pitch / 2
            W((xc, y), (xn, y))
            J(xn, y)
            down(it[1], xn, y, ref=it[2], text="left", fsize=fsize)
            W((xn, y), (xn + 5.08, y))
            down(it[3], xn + 5.08, y, ref=it[4], fsize=fsize)
            xc = xn + 5.08
        elif k == "PCT":                 # Cc down from the line to a node; L and C from the node to ground, side by side
            xn = xc + pitch / 2 + 5.08       # room for the tank inductor's label beside the step before
            W((xc, y), (xn, y))
            J(xn, y)
            t, b = down(it[1], xn, y, net=None, ref=it[2], text="left", fsize=fsize)
            J(*b)
            down(it[3], b[0], b[1], ref=it[4], text="left", fsize=fsize)
            W(b, (b[0] + 7.62, b[1]))
            down(it[5], b[0] + 7.62, b[1], ref=it[6], fsize=fsize)
            W((xn, y), (xn + 7.62, y))       # the line carries on over the tank
            xc = xn + 7.62
        elif k == "U":
            xn = xc + pitch
            W((xc, y), (xn, y))
            J(xn, y)
            p = part(it[1], it[2], xn, y + 2.54, rot=0, value=it[3] if len(it) > 3 else None,
                     ref_at=(xn + 1.5, y + 4.5), val_at=(xn + 1.5, y + 6.0), fsize=1.0)
            W((xn, y), p.pin("1"))
            xc = xn
        elif k in ("X", "X3"):           # an integrated filter or notch: IN on the line, OUT carries it on, grounds below;
            key, ref = it[1], it[2]      # X3 (the B8666): ANT in, CELL out, its GNSS port to a 49.9 ohm termination
            nin = pin_named(key, "ANT" if k == "X3" else "IN")
            nout = pin_named(key, "CELL" if k == "X3" else "OUT")
            xin = xc + pitch / 2
            W((xc, y), (xin, y))
            p = part_at_pin(key, ref, nin, xin, y, text="hide")
            ox, oy = p.pin(nout)
            assert abs(oy - y) < 0.01, "%s: IN and OUT not on one line in its symbol" % key
            gnd_row([p.pin(g) for g in pins_named(key, "GND")])
            if k == "X3":
                gx, gy = p.pin(pin_named(key, "GNSS"))
                down(it[3], gx, gy, ref=it[4], text="right")
            _, (_, by0, _, by1) = None, kisch._body_bbox(kisch.SYMS.get(p.lib_id)[0], 1, with_pins=False)
            S.text((xin + ox) / 2, y - by1 - 1.7 - 1.5 * fsize, ref, size=fsize, justify="bottom")   # above the body
            S.text((xin + ox) / 2, y - by1 - 1.7, PARTS[key]["value"], size=fsize, justify="bottom")
            xc = ox
        elif k == "W":
            W((xc, y), (xc + it[1], y))
            xc += it[1]
    return (xc, y)


def pins_named(key, name, sym=None):
    """The pin numbers of PARTS[key]'s symbol named `name`, in order."""
    lib_id = PARTS[key]["sym"] if not sym else LIB + ":" + sym
    node, pins = kisch.SYMS.get(lib_id)
    out = []
    for p in pins:                                   # (once each: a symbol with two body styles lists its pins twice)
        if p.get("name") == name and p["num"] not in out:
            out.append(p["num"])
    return out


def pin_named(key, name, sym=None):
    out = pins_named(key, name, sym)
    if not out:
        raise KeyError("no pin %s on %s" % (name, key))
    return out[0]


def gnd_row(pins, away_from=None):
    """Pins along a part's bottom edge to one horizontal bar 2.54 below them, one ground symbol at the bar's end (the end
    away from x = away_from, if given, else the right)."""
    if not pins:
        return
    yb = max(p[1] for p in pins) + 2.54
    xs = sorted(set(p[0] for p in pins))
    for p in pins:
        W(p, (p[0], yb))
    for a, b in zip(xs, xs[1:]):
        W((a, yb), (b, yb))
    right = True if away_from is None else abs(xs[-1] - away_from) > abs(xs[0] - away_from)
    xend = xs[-1] if right else xs[0]
    for x in xs:
        if x != xend:
            J(x, yb)
    xg = xend + (2.54 if right else -2.54)
    W((xend, yb), (xg, yb))
    if len(xs) > 1:
        J(xend, yb)
    gnd(xg, yb)


def gnd_bar(pins, side=+1, dx=5.08, net="GND"):
    """Join several pins on one side of a chip to one bar and one ground symbol below the lowest:
    each pin a short wire `dx` outward (side +1 right, -1 left) to a vertical bar."""
    xs = [p[0] for p in pins]
    xb = (max(xs) + dx) if side > 0 else (min(xs) - dx)
    for p in pins:
        W(p, (xb, p[1]))
    ys = sorted(set(p[1] for p in pins))
    vline(xb, ys + [ys[-1] + 2.54])
    for y in ys[1:]:
        J(xb, y)                                   # every pin that meets the bar mid-way or at its lower end
    gnd(xb, ys[-1] + 2.54, net=net)
    return xb


def across(p_pt, n_pt, x_r, key="R 100", ref=None, text="right"):
    """A two-pin part across a pair whose P row is just above its N row (2.54 apart), standing at x_r to the
    right of both points: P steps up to the part's top pin, N down to its bottom pin, so neither wire touches
    the part's body.  Returns the part."""
    ref = ref or nref(kind(key))
    (xp, yp), (xn, yn) = p_pt, n_pt
    assert yn > yp, "across(): P must be above N"
    yc = (yp + yn) / 2
    t, b = vpart(key, ref, x_r, yc, text=text)
    W((xp, yp), (x_r - 5.08, yp), (x_r - 5.08, t[1]), t)
    W((xn, yn), (x_r - 2.54, yn), (x_r - 2.54, b[1]), b)
    return ref


def pin_dir(pl, n):
    """Where pin n of the placed part pl is, and the unit step pointing away from the body on the sheet."""
    _, pins = kisch.SYMS.get(pl.lib_id)
    p = next(q for q in pins if q["num"] == str(n) and q["unit"] in (0, pl.unit or 1)
             and q.get("style", 0) in (0, getattr(pl, "style", 1)))
    a = math.radians(p["angle"])
    ox, oy = -math.cos(a), -math.sin(a)                        # library y up: from the pin's end, away from the body
    dx, dy = kisch._xform(ox, oy, pl.at[2], pl.mirror)
    return pl.pin(n), (round(dx), round(dy))


def pin_to(pl, n, net, length=5.08, shape=None, rail_len=None):
    """A short wire straight out of pin n, ending in `net`: "GND" (a ground), a rail starting "+" (its flag), "NC" (a
    no-connect mark on the pin), a hierarchical label when `shape` is given, else a local label.  For chips whose
    pins are best joined by name (the GNSS sheet): every net stays a name, nothing depends on the symbol's layout."""
    (x, y), (dx, dy) = pin_dir(pl, n)
    if net == "NC":
        S.nc(x, y)
        return (x, y)
    if rail_len and dx and _is_rail(net):          # a side pin's flag or ground clear of its neighbours' labels
        length = rail_len
    xe, ye = x + dx * length, y + dy * length
    W((x, y), (xe, ye))
    if net == "GND" or net.startswith("GND"):
        gnd(xe, ye, net=net)                              # at the stub's end: never stepped aside onto a neighbour's
    elif net.startswith("+") or net in ("VIO",):
        flag(net, xe, ye)
    elif shape:
        S.hlabel(xe, ye, net, shape=shape, rot={(-1, 0): 180, (1, 0): 0, (0, -1): 90, (0, 1): 270}[(dx, dy)])
    else:
        rot = {(-1, 0): 0, (1, 0): 0, (0, -1): 90, (0, 1): 90}[(dx, dy)]
        just = "right bottom" if dx < 0 or dy > 0 else "left bottom"
        S.label(xe, ye, net, rot=rot, justify=just, size=1.0)
    return (xe, ye)


def pins_to(pl, key, by_name, default=None):
    """pin_to() for every pin of PARTS[key] by its name: by_name {pin name: net}; pins not named get `default` (an
    error when None).  A name shared by several pins (GND) joins them all."""
    _, pins = kisch.SYMS.get(pl.lib_id)
    done = set()
    for p in pins:
        if p["unit"] not in (0, pl.unit or 1) or p.get("style", 0) not in (0, getattr(pl, "style", 1)):
            continue
        net = by_name.get(p["name"], default)
        if net is None:
            raise SystemExit("%s %s: pin %s (%s) has no net" % (pl.ref, key, p["num"], p["name"]))
        xy = tuple(round(v, 2) for v in pl.pin(p["num"]))
        if xy in done:                 # stacked pins (a USB-C's four VBUS): one stub serves them all
            continue
        done.add(xy)
        pin_to(pl, p["num"], net)


def _is_rail(net):
    return net == "GND" or net.startswith("GND") or net.startswith("+") or net == "VIO"


def series_net(key, ref, x, y, a, b, rot=None, **kw):
    """A two-pin part at (x, y), its two ends in nets a and b (labels, rails or ground), drawn by pin_to().  With a
    rail or ground at either end it stands upright, the rail on top and ground below, its name and value to the right;
    between two signals it lies on its side, the names at its ends.  `rot` is ignored (kept for older callers)."""
    kw.pop("hide", None)
    if _is_rail(a) or _is_rail(b):
        top, bot = (a, b)
        if (bot.startswith("+") or bot == "VIO") or (top == "GND" and bot != "GND"):
            top, bot = bot, a
        t, bm = vpart(key, ref, x, y, **kw)
        for (px, py), net, d in ((t, top, -1), (bm, bot, +1)):
            ye = py + d * 2.54
            W((px, py), (px, ye))
            if net == "GND" or net.startswith("GND"):
                gnd(px, ye, net=net)
            elif _is_rail(net):
                flag(net, px, ye)
            else:
                S.label(px, ye, net, rot=90, justify="left bottom" if d < 0 else "right bottom", size=1.0)
        return ref
    l, r = series(key, x, y, ref=ref, **kw)
    for (px, py), net, d in ((l, a, -1), (r, b, +1)):
        xe = px + d * 2.54
        W((px, py), (xe, py))
        S.label(xe, py, net, justify="right bottom" if d < 0 else "left bottom", size=1.0)
    return ref


def pins_bar(pl, pins, net, length=5.08):
    """Several pins on one edge of a part (top or bottom) that share a rail or ground: each a stub `length` out to one
    bar, and one flag (or ground) at the bar's end, so adjacent flags' names never collide (DroneChirp-ECP5)."""
    pts = []
    for n in pins:
        (x, y), (dx, dy) = pin_dir(pl, n)
        pts.append((x, y, dx, dy))
    _, _, dx, dy = pts[0]
    assert all((p[2], p[3]) == (dx, dy) for p in pts), "pins_bar: pins on different edges"
    if dx:                                         # a side edge: one stub each, as pin_to does
        for n in pins:
            pin_to(pl, n, net, length=length)
        return
    yb = pts[0][1] + dy * length
    xs = sorted(p[0] for p in pts)
    for x, y, _, _ in pts:
        W((x, y), (x, yb))
    for a, b in zip(xs, xs[1:]):
        W((a, yb), (b, yb))
    for x in xs[1:-1]:
        J(x, yb)
    xm = xs[len(xs) // 2] if len(xs) % 2 else round(round((xs[len(xs) // 2 - 1] + xs[len(xs) // 2]) / 2.0 / 1.27) * 1.27, 2)
    if len(xs) > 1 and xm not in xs:
        J(xm, yb)
    if net == "GND" or net.startswith("GND"):
        gnd(xm, yb, net=net)
    else:
        flag(net, xm, yb)


def pins_to_bars(pl, key, by_name, default=None, rail_len=None):
    """pins_to(), but the pins on the part's top and bottom edges that go to the same rail or ground are joined by
    pins_bar(): one flag a rail."""
    _, pins = kisch.SYMS.get(pl.lib_id)
    groups, seen = {}, set()
    for p in pins:
        if p["unit"] not in (0, pl.unit or 1):
            continue
        net = by_name.get("#" + p["num"], by_name.get(p["name"], default))     # "#7": a pin by number first
        if net is None:
            raise SystemExit("%s %s: pin %s (%s) has no net" % (pl.ref, key, p["num"], p["name"]))
        if net == "SKIP":                                  # the caller draws this pin itself
            continue
        (x, y), (dx, dy) = pin_dir(pl, p["num"])
        xy = (round(x, 2), round(y, 2))
        if xy in seen:
            continue
        seen.add(xy)
        if dy and _is_rail(net):
            groups.setdefault((dy, net), []).append(p["num"])
        else:
            pin_to(pl, p["num"], net, rail_len=rail_len)
    # neighbouring groups' flags alternate between two heights, so their names cannot meet
    order = sorted(groups.items(), key=lambda kv: (kv[0][0], min(pl.pin(n)[0] for n in kv[1])))
    for k, ((dy, net), nums) in enumerate(order):
        pins_bar(pl, nums, net, length=5.08 if k % 2 == 0 else 10.16)


def bead(x, y, key, ref, rail_in, rail_out):
    """A ferrite bead (or any two-pin part) lying on a short wire between two rails' flags."""
    a, b = series(key, x, y, ref=ref, above=False)
    W(a, (a[0] - 2.54, y))
    flag(rail_in, a[0] - 2.54, y)
    W(b, (b[0] + 2.54, y))
    flag(rail_out, b[0] + 2.54, y)


# ---- drawing with wires (docs/SCHEMATIC_STYLE.md) --------------------------------------------------------------------
def take(spec):
    """Reserve references in the order an earlier drawing numbered them ("R C R R"), before anything is drawn: the
    block can then be drawn in any order, at any place, and no reference moves (the board is placed by reference)."""
    return [nref(p) for p in spec.split()]


def hier(x, y, name, shape, rot):
    """A hierarchical label: where a net leaves the sheet.  rot 180: the flag points left (an input at the left edge)."""
    S.hlabel(x, y, name, shape=shape, rot=rot)


def name(x, y, net, justify="left bottom", size=1.27, rot=0):
    """Name the wire through (x, y).  A name is put on a net once per sheet, on its wire: it does not join anything."""
    S.label(x, y, net, rot=rot, justify=justify, size=size)


def tap(pin, x, y_rail):
    """From a pin sideways to the column x, then up or down to a horizontal rail at y_rail (the rail's own wire makes
    the junction).  Returns the point on the rail."""
    W(pin, (x, pin[1]), (x, y_rail))
    return (x, y_rail)


def _groups(S):
    """Union-find over the sheet's wires alone (no names, no pins): {point -> group id}, and a function giving the
    group of any point on a wire (None off every wire).  Wires join where an end of one lies on another, or at a
    junction that was asked for."""
    segs = list(S._segs)
    parent = list(range(len(segs)))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def on(sg, p, ends=True):
        x0, y0, x1, y1 = sg
        px, py = p
        if abs(x0 - x1) < 1e-6 and abs(px - x0) < 1e-6:
            return min(y0, y1) - 1e-6 <= py <= max(y0, y1) + 1e-6
        if abs(y0 - y1) < 1e-6 and abs(py - y0) < 1e-6:
            return min(x0, x1) - 1e-6 <= px <= max(x0, x1) + 1e-6
        return False
    js = list(S._manual_j)
    for i, a in enumerate(segs):
        for j in range(i + 1, len(segs)):
            b = segs[j]
            if (on(b, a[:2]) or on(b, a[2:]) or on(a, b[:2]) or on(a, b[2:])
                    or any(on(a, q) and on(b, q) for q in js)):
                ra, rb = find(i), find(j)
                if ra != rb:
                    parent[ra] = rb

    def group(p):
        for i, sg in enumerate(segs):
            if on(sg, p):
                return find(i)
        return None
    return group


def joined_by_name(S):
    """The nets a sheet joins by NAME instead of by wire: {name: pieces}, for every local or hierarchical label name
    that sits on two or more separate pieces of wire.  Call before the sheet is saved."""
    group = _groups(S)
    pieces = {}
    for k, (x, y, nm, kind) in enumerate(S.labelpts):
        g = group((x, y))
        pieces.setdefault(nm, set()).add(("lone", k) if g is None else g)
    return {nm: len(v) for nm, v in pieces.items() if len(v) > 1}


def wire_faults(S):
    """Wires drawn through a symbol's body or through text (a reference, a value, a net name, a title): the things a
    drawing joined by wires gets wrong and one joined by names never does.  Returns messages; call before saving."""
    msgs = []

    def hits(sg, box, m):
        a, b, c, d = sg
        x0, y0, x1, y1 = box[0] + m, box[1] + m, box[2] - m, box[3] - m
        if x1 <= x0 or y1 <= y0:
            return False
        return min(a, c) < x1 and x0 < max(a, c) and min(b, d) < y1 and y0 < max(b, d) or \
            (a == c and x0 < a < x1 and min(b, d) < y1 and y0 < max(b, d)) or \
            (b == d and y0 < b < y1 and min(a, c) < x1 and x0 < max(a, c))
    pins = {}
    for (px, py, ref, num, pw) in S.pinpts:
        pins.setdefault(ref, set()).add((round(px, 2), round(py, 2)))

    def own_pin(sg, it):
        """A wire that ends on one of the symbol's own pins and reaches under 1 mm into its box: a symbol whose box
        overhangs a pin (the LED's runs 0.76 mm past its cathode), not a wire through the part."""
        ends = {(round(sg[0], 2), round(sg[1], 2)), (round(sg[2], 2), round(sg[3], 2))}
        if not ends & pins.get(it[4], set()):
            return False
        inside = min(max(sg[0], sg[2]), it[2]) - max(min(sg[0], sg[2]), it[0]) if abs(sg[1] - sg[3]) < 1e-6 else \
            min(max(sg[1], sg[3]), it[3]) - max(min(sg[1], sg[3]), it[1])
        return inside < 1.0
    for sg in S._segs:
        if abs(sg[0] - sg[2]) > 1e-6 and abs(sg[1] - sg[3]) > 1e-6:
            msgs.append("diagonal wire (%.1f,%.1f)-(%.1f,%.1f): two points that were meant to share a row or a column" % tuple(sg))
        for it in S.items:
            if it[4].startswith("sheet:"):
                continue
            if hits(sg, it, 0.3 if it[4] != "#gnd" else 0.6) and not own_pin(sg, it):
                msgs.append("wire through %s: wire (%.1f,%.1f)-(%.1f,%.1f)" % ((it[4],) + tuple(sg)))
        for t in S.texts:
            if t[4].startswith("note:"):
                continue                               # kisch.overlaps() has those
            if hits(sg, t, 0.25):
                msgs.append("wire through text %r: wire (%.1f,%.1f)-(%.1f,%.1f)" % ((t[4][:24],) + tuple(sg)))
    return msgs
