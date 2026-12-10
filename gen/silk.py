"""The silkscreen made DRC-clean (2026-11-25, round five): every reference placed where it touches no other silk, no
exposed copper and stays inside the board, or hidden; footprint silk that runs off the board trimmed.

Each side on its own.  Obstacles: the pads exposed through that side's mask, every footprint's and the board's silk
graphics on that layer, the board's outline (its slots included) kept MARGIN_EDGE away, and the references already
placed.  A reference tries its own spot, then rings round its footprint (above, below, either side, the corners), at
1.0 mm and then at the rules' 0.8 mm (gen/project.LIMITS min_text_height), always upright; KEEP (the connectors and
jacks, the LEDs: the names docs/INTERFACES.md and the bring-up refer to) go first and try wider rings.  Any other
that fits nowhere is hidden: JLCPCB places by the CPL, not the silkscreen.  The footprints' own marks (pin 1, polarity)
are kept; only their silk lying outside the board is removed (the SMA jacks' barrels past the edge).
Runs in KiCad's Python, after the router (gen/board.py's refill step), so it changes no copper.

The connector labels (the label helper, 2026-11-26; Jason, Prompt 56: "Most important for the silk screen is labels on
the SMAs: what they are, whether they are inputs or outputs, and what voltage or power limits they need to respect"):
each RF jack gets LABELS' two lines, line 1 what it is and which way, line 2 the limit to respect.  docs/HARNESS.md
"Connector labels" derives every one from the parts.  They are placed before the references, so the references go
round them.  Each label is next to its own jack (the label fix helper, 2026-11-26, Prompt 58, "J402 seems to have no
label": it had gone 9 mm off, on the far face): within LABEL_NEAR (3 mm) of it, edge to edge, and nearer it than any
other labelled connector; on the jack's own face unless none of LABEL_WAYS finds room there; never on bare copper, a
courtyard or within MARGIN_EDGE of the edge.  A label with no spot on either face stops the step (LabelError).
place_labels() has the order of preference; it prints a table, one row per connector.
"""
import bisect
import math

import pcbnew

MARGIN = 0.12                 # mm between a reference and any obstacle
MARGIN_EDGE = 0.35            # mm between silk and the board's edge
SIZES = (1.0, 0.8)            # reference heights tried, mm (the rules' minimum is 0.8)
THICK = 0.15                  # stroke, mm (the rules' minimum)
CELL = 2.0                    # mm, the obstacle buckets


def KEEP(ref):
    return ref.startswith("J") or ref in ("D402", "D403", "D404")


# ---- the connector labels (docs/HARNESS.md "Connector labels" has each one's source) -----------------------------------
# ref: (line 1: what it is, and IN / OUT / TP; line 2: the limit to respect).  R/O: a test point, read only (probe it,
# never drive it).  The limits: RF OUT, the 10 dB pad's shunt by the jack (62.5 mW: +20 dBm) and the PE43711's 0 V DC;
# REF IN, the 6 dB pad (50 ohm to ground at DC) and the LTC6957-1's 0.2-2 Vpp; PPS IN, the ESD part's 5 V continuous;
# GNSS IN, LNA4's 0 dBm absolute maximum 43 dB of gain in, and no antenna bias (the 33 pF); TRIG OUT, the 74LVC2G17's
# two outputs through 68 ohm each (34 ohm: a short holds each output to 41 mA, under its 50 mA), never driven.
LABELS = {
    "J201": ("OUT A -16dBm", "NO DC,<20dBm"),
    "J301": ("OUT B -16dBm", "NO DC,<20dBm"),
    "J101": ("REF IN 10-200MHz", "SQR/SINE+6..16dBm"),     # (no squarer since rp17: a square, or a sine of +6 to +16 dBm;
                                                           # +4 until 2026-12-09, DECISIONS "The audit's phase 2")
    "J402": ("PPS IN CMOS", "0..+5V MAX"),
    "J701": ("GNSS IN 0 L1", "<-45dBm NO BIAS"),
    "J801": ("GNSS IN 1 L1", "<-45dBm NO BIAS"),
    "J1401": ("TRIG OUT 3V3", "34R NO DRIVE"),
    "J1003": ("TX2 P TP", "CML AC R/O"),
    "J1004": ("TX2 N TP", "CML AC R/O"),
    "J106": ("REFCLK TP", "470 -20dB R/O"),
    "J1402": ("REF TP", "1k -26dB R/O"),
    "J1403": ("CLK TP", "470 -20dB R/O"),
    "J1404": ("FF A TP", "1k -26dB R/O"),
    "J1405": ("FF B TP", "1k -26dB R/O"),
    "J1406": ("OUT A TP", "1k -26dB R/O"),
    "J1407": ("OUT B TP", "1k -26dB R/O"),
    "J702": ("GNSS0 TP", "1k -26dB R/O"),
    "J802": ("GNSS1 TP", "1k -26dB R/O"),
}
# where the board can be read with the cover on (mech/cover.scad), both faces, in the board's frame (mm): the shells
# cover the whole board; outside the zone each is an open guard, the roof (floor) cut away over x 3-77 at the jack end
# (y 145.5-152.5) and the digital end (y -77 to 21.3), but for a 6 mm circle round each hole (the bosses, the standoffs)
VISIBLE = [(3.0, 145.5, 77.0, 152.5), (3.0, -77.0, 77.0, 21.3)]
VISIBLE_HOLES = [(4.0, -76.0, 6.0), (76.0, -76.0, 6.0), (24.0, 150.5, 6.0), (56.0, 150.5, 6.0), (3.5, 6.5, 6.0),
                 (76.5, 6.5, 6.0)]
LABEL_NEAR = 3.0                                    # mm: a label's box at most this from its own jack, edge to edge
LABEL_OWN = 0.5                                     # mm: and nearer its own jack than any other labelled one by this
LABEL_SMALL = 0.7                                   # mm: the last resort's height (under the rules' 0.8: text_height)
LABEL_STEP = 0.25                                   # mm, the search grid
# the label fix helper (2026-11-26, Prompt 58, "J402 seems to have no label": its label had gone to the far face 9 mm
# off).  The ways tried, in order, on the jack's own face and then on the far face; the first that finds a spot wins:
# (name; "whole", "split" (line 1 and line 2 each on its own spot) or "across" (line 1, what it is and which way, on the
# jack's own face, line 2, the limit, on the far face: own face only); heights; may it lie over other parts' silk).
# The first three leave the rules' DRC clean; "over silk" is a silk_overlap, "small" a text_height (both cosmetic)
LABEL_WAYS = (("clear", "whole", SIZES, False), ("split", "split", SIZES, False), ("across", "across", SIZES, False),
              ("over silk", "whole", SIZES, True), ("split over silk", "split", SIZES, True),
              ("small", "whole", (LABEL_SMALL,), False), ("small split", "split", (LABEL_SMALL,), False),
              ("small over silk", "whole", (LABEL_SMALL,), True),
              ("small split over silk", "split", (LABEL_SMALL,), True))


def _mm(v):
    return pcbnew.FromMM(v)


def _box(bb, grow=0.0):
    g = _mm(grow)
    return (bb.GetX() - g, bb.GetY() - g, bb.GetRight() + g, bb.GetBottom() + g)


def _hit(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


class _Field:
    def __init__(self):
        self.cells = {}

    def add(self, box):
        c = int(_mm(CELL))
        for cx in range(int(box[0] // c), int(box[2] // c) + 1):
            for cy in range(int(box[1] // c), int(box[3] // c) + 1):
                self.cells.setdefault((cx, cy), []).append(box)

    def free(self, box):
        c = int(_mm(CELL))
        for cx in range(int(box[0] // c), int(box[2] // c) + 1):
            for cy in range(int(box[1] // c), int(box[3] // c) + 1):
                for b in self.cells.get((cx, cy), []):
                    if _hit(box, b):
                        return False
        return True


def _inside(outline, box):
    g = _mm(MARGIN_EDGE)
    x0, y0, x1, y1 = box
    pts = [(x0 - g, y0 - g), (x1 + g, y0 - g), (x1 + g, y1 + g), (x0 - g, y1 + g), ((x0 + x1) // 2, y0 - g),
           ((x0 + x1) // 2, y1 + g), (x0 - g, (y0 + y1) // 2), (x1 + g, (y0 + y1) // 2)]
    return all(outline.Contains(pcbnew.VECTOR2I(int(x), int(y))) for x, y in pts)


_KEEP = []                                          # removed items stay referenced (KiCad 10's SWIG: gen/tidy.py)


def _drop_labels(board):
    """The labels an earlier run of this step laid (the refill step can run on a board more than once): removed.  A
    label is known by its whole text, by a two-line text whose first line is a label's (a label whose limit has since
    changed: J404's), or by one line of a label laid split."""
    texts = {"%s\n%s" % v for v in LABELS.values()}
    firsts = {v[0] for v in LABELS.values()}
    pieces = firsts | {v[1] for v in LABELS.values()}
    n = 0
    for d in list(board.GetDrawings()):
        if d.Type() == pcbnew.PCB_TEXT_T and d.GetLayer() in (pcbnew.F_SilkS, pcbnew.B_SilkS):
            t = d.Cast() if hasattr(d, "Cast") else d
            s = t.GetText()
            ls = s.split("\n")
            if s in texts or (len(ls) == 2 and ls[0] in firsts) or (len(ls) == 1 and s in pieces):
                board.Remove(d)
                _KEEP.append(d)
                n += 1
    return n


def _inside_all(outline, box):
    """`box` and MARGIN_EDGE round it wholly on the board: its edges sampled every 0.4 mm (a label is long: _inside's
    eight points can miss a slot crossing it), and no corner of the outline or of a slot inside it."""
    g = _mm(MARGIN_EDGE)
    x0, y0, x1, y1 = box[0] - g, box[1] - g, box[2] + g, box[3] + g
    n = max(2, int(max(x1 - x0, y1 - y0) // _mm(0.4)) + 1)
    for k in range(n + 1):
        f = k / float(n)
        for x, y in ((x0 + f * (x1 - x0), y0), (x0 + f * (x1 - x0), y1), (x0, y0 + f * (y1 - y0)), (x1, y0 + f * (y1 - y0))):
            if not outline.Contains(pcbnew.VECTOR2I(int(x), int(y))):
                return False
    for i in range(outline.OutlineCount()):
        chains = [outline.Outline(i)] + [outline.Hole(i, j) for j in range(outline.HoleCount(i))]
        for c in chains:
            for k in range(c.PointCount()):
                p = c.CPoint(k)
                if x0 < p.x < x1 and y0 < p.y < y1:
                    return False
    return True


def _visible(b):
    """Can the board's frame box b (mm) be read with the cover on?"""
    x0, y0, x1, y1 = b
    if not any(a <= x0 and c <= y0 and x1 <= e and y1 <= f for a, c, e, f in VISIBLE):
        return False
    for cx, cy, r in VISIBLE_HOLES:
        nx, ny = min(max(cx, x0), x1), min(max(cy, y0), y1)
        if (nx - cx) ** 2 + (ny - cy) ** 2 < r * r:
            return False
    return True


def _courtyards(board):
    """Each face's part bodies, as boxes: every footprint's courtyard on that face (its whole box where it has none),
    {silk layer: _Field}, and each footprint's own courtyard box on its own face, {ref: box}."""
    fields = {pcbnew.F_SilkS: _Field(), pcbnew.B_SilkS: _Field()}
    own = {}
    for fp in board.GetFootprints():
        boxes = {}
        for it in fp.GraphicalItems():
            if it.GetLayer() in (pcbnew.F_CrtYd, pcbnew.B_CrtYd):
                b, o = _box(it.GetBoundingBox()), boxes.get(it.GetLayer())
                boxes[it.GetLayer()] = b if o is None else (min(o[0], b[0]), min(o[1], b[1]), max(o[2], b[2]), max(o[3], b[3]))
        if not boxes:
            boxes[pcbnew.B_CrtYd if fp.IsFlipped() else pcbnew.F_CrtYd] = _box(fp.GetBoundingBox(False))
        for crt, silk in ((pcbnew.F_CrtYd, pcbnew.F_SilkS), (pcbnew.B_CrtYd, pcbnew.B_SilkS)):
            if crt in boxes:
                fields[silk].add(boxes[crt])
        mine = pcbnew.B_CrtYd if fp.IsFlipped() else pcbnew.F_CrtYd
        own[fp.GetReference()] = boxes.get(mine) or list(boxes.values())[0]
    return fields, own


def _box_grow(b, grow):
    """A box (IU) grown by `grow` mm on every side."""
    g = _mm(grow)
    return (b[0] - g, b[1] - g, b[2] + g, b[3] + g)


def _dist(a, b):
    """The edge-to-edge distance between two boxes (IU), mm: 0 where they touch or overlap."""
    dx = max(b[0] - a[2], a[0] - b[2], 0)
    dy = max(b[1] - a[3], a[1] - b[3], 0)
    return math.hypot(dx, dy) / pcbnew.FromMM(1.0)


def _label_obstacles(board):
    """Each face's obstacles for a label, two {silk layer: _Field}: hard, the copper that face's mask leaves bare (every
    pad on it, and every footprint's and the board's drawings on the mask layer: the fiducials' windows; the vias are
    tented); soft, every footprint's silk on that face (its graphics and its own visible texts, not its fields) and the
    board's other drawings on the silk layer, which only the "over silk" ways may cover."""
    hard = {pcbnew.F_SilkS: _Field(), pcbnew.B_SilkS: _Field()}
    soft = {pcbnew.F_SilkS: _Field(), pcbnew.B_SilkS: _Field()}
    for layer, mask in ((pcbnew.F_SilkS, pcbnew.F_Mask), (pcbnew.B_SilkS, pcbnew.B_Mask)):
        for fp in board.GetFootprints():
            for p in fp.Pads():
                if p.IsOnLayer(mask):
                    hard[layer].add(_box(p.GetBoundingBox(), MARGIN))
            for it in fp.GraphicalItems():
                if it.GetLayer() == mask:
                    hard[layer].add(_box(it.GetBoundingBox(), MARGIN))
                elif it.GetLayer() == layer and (not isinstance(it, pcbnew.PCB_TEXT) or
                                                 (it.Type() != pcbnew.PCB_FIELD_T and it.IsVisible())):
                    soft[layer].add(_box(it.GetBoundingBox(), MARGIN))
        for d in board.GetDrawings():
            if d.GetLayer() == mask:
                hard[layer].add(_box(d.GetBoundingBox(), MARGIN))
            elif d.GetLayer() == layer:
                soft[layer].add(_box(d.GetBoundingBox(), MARGIN))
    return hard, soft


def _text(board, text, layer, size, ang):
    t = pcbnew.PCB_TEXT(board)
    t.SetText(text)
    t.SetLayer(layer)
    t.SetTextSize(pcbnew.VECTOR2I(_mm(size), _mm(size)))
    t.SetTextThickness(_mm(THICK))
    t.SetTextAngleDegrees(ang)
    t.SetMirrored(layer == pcbnew.B_SilkS)
    t.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_CENTER)
    t.SetVertJustify(pcbnew.GR_TEXT_V_ALIGN_CENTER)
    t.SetPosition(pcbnew.VECTOR2I(0, 0))
    return t


class LabelError(RuntimeError):
    """A connector's label found no spot by any of LABEL_WAYS on either face."""


def place_labels(board, fields, outline, out=print):
    """LABELS laid as board text on the silkscreen; each one's box added to `fields` (the references go round them).

    Every label (the label fix helper, 2026-11-26) is next to its own jack: its ink within LABEL_NEAR of the jack's
    footprint (its pads and courtyard, edge to edge) and nearer that jack than any other labelled connector, on either
    face, by LABEL_OWN.  It never lies on bare copper (a pad, a mask window), on another label, on a part's courtyard
    or within MARGIN_EDGE of the board's edge.  The jack's own face is tried first by every one of LABEL_WAYS (whole and
    clear; split, line 1 and line 2 each on its own spot; across, line 1 here and line 2 on the far face; over other
    parts' silk, a cosmetic silk_overlap; 0.7 mm, under the rules' 0.8: text_height), then the far face.  Within a
    way: where the cover leaves the board in view (VISIBLE); nearest (within 1, 2, 3 mm); not within another labelled
    jack's LABEL_NEAR (it may need the room); the larger height; upright; nearest (by the half mm); centred on its
    jack.  The spots tried are a 0.25 mm grid and every spot flush against an obstacle's edge.  The labels with the
    least room go first; any that comes out worse than whole and clear on its own face (or finds no spot) is moved to
    the front and all are laid again, the best set kept; if one still finds no spot, LabelError names it (a connector
    in LABELS that is not on the board is only reported).
    Prints a table, one row per connector.  Returns {ref: [(face "F"/"B", size, angle, (x, y) in the board's frame,
    readable with the cover on, text), ...] (one piece, or two if split)}."""
    import board_info as BI
    ox, oy = BI.ORIGIN
    fps = {fp.GetReference(): fp for fp in board.GetFootprints()}
    crt, own = _courtyards(board)
    hard, soft = _label_obstacles(board)
    jack = {}                                       # each labelled connector's footprint: its pads and its courtyard
    for ref in LABELS:
        if ref in fps:
            b = own[ref]
            for p in fps[ref].Pads():
                q = _box(p.GetBoundingBox())
                b = (min(b[0], q[0]), min(b[1], q[1]), max(b[2], q[2]), max(b[3], q[3]))
            jack[ref] = b
    missing = [r for r in LABELS if r not in fps]
    for r in missing:
        out("   silk: %s is not on the board: no label" % r)
    step, near = _mm(LABEL_STEP), _mm(LABEL_NEAR)
    ob_ = outline.BBox()
    rim = (ob_.GetX() + _mm(MARGIN_EDGE) + 1000, ob_.GetY() + _mm(MARGIN_EDGE) + 1000,
           ob_.GetRight() - _mm(MARGIN_EDGE) - 1000, ob_.GetBottom() - _mm(MARGIN_EDGE) - 1000)
    cache = {}

    def frame(b):
        return (pcbnew.ToMM(b[0]) - ox, pcbnew.ToMM(b[1]) - oy, pcbnew.ToMM(b[2]) - ox, pcbnew.ToMM(b[3]) - oy)

    def edges(layer, win):
        """The x and the y edges of every obstacle in `win` on that face, and the board's (MARGIN_EDGE in): a label
        may stand flush against any of them (a 0.25 mm grid alone misses a 2.75 mm label in a 2.76 mm gap)."""
        xs, ys, seen = {rim[0], rim[2]}, {rim[1], rim[3]}, set()
        c = int(_mm(CELL))
        for f in (hard[layer], crt[layer], soft[layer]):
            for cx in range(int(win[0] // c), int(win[2] // c) + 1):
                for cy in range(int(win[1] // c), int(win[3] // c) + 1):
                    for o in f.cells.get((cx, cy), ()):
                        if o not in seen:
                            seen.add(o)
                            xs.update((o[0], o[2]))
                            ys.update((o[1], o[3]))
        return xs, ys

    def spots(ref, text, layer, size, ang):
        """Every box for `text` within LABEL_NEAR of its jack (on the grid, or flush against an obstacle's edge), not
        on the jack itself on its own face, and nearer it than any other labelled connector by LABEL_OWN, best first:
        [(key, box, rel, gap, (nearest other, its gap))]."""
        k = (ref, text, layer, size, ang)
        if k in cache:
            return cache[k]
        t = _text(board, text, layer, size, ang)
        rel = _box(t.GetBoundingBox())
        w, h = rel[2] - rel[0], rel[3] - rel[1]
        # the distances are the ink's (its strokes' box, about 0.2 mm inside the text's box at 0.8 mm); the clearances
        # the text box's
        ib = t.GetEffectiveTextShape().BBox()
        ink = (ib.GetX() - rel[0], ib.GetY() - rel[1], rel[2] - ib.GetRight(), rel[3] - ib.GetBottom())
        body = jack[ref]
        win = (body[0] - near - w, body[1] - near - h, body[2] + near + w, body[3] + near + h)
        ex, ey = edges(layer, win)
        # the labelled connectors that can be within LABEL_NEAR + LABEL_OWN of a spot here (the rest are further)
        nbr = [(r2, jb) for r2, jb in jack.items() if r2 != ref and _dist(jb, win) < LABEL_NEAR + LABEL_OWN + 0.1]
        xs = {body[0] - near - w + i * step for i in range(int((win[2] - win[0] - w) // step) + 1)}
        ys = {body[1] - near - h + j * step for j in range(int((win[3] - win[1] - h) // step) + 1)}
        xs |= {e for e in ex} | {e - w for e in ex}
        ys |= {e for e in ey} | {e - h for e in ey}
        xs = sorted(x for x in xs if win[0] <= x <= win[2] - w)
        ys = sorted(y for y in ys if win[1] <= y <= win[3] - h)
        onj = layer == (pcbnew.B_SilkS if fps[ref].IsFlipped() else pcbnew.F_SilkS)
        res = []
        for x0 in xs:
            dx = max(body[0] - x0 - w, x0 - body[2], 0)
            if dx > near:
                continue
            dy = math.sqrt(near * near - dx * dx)
            for y0 in ys[bisect.bisect_left(ys, body[1] - h - dy):bisect.bisect_right(ys, body[3] + dy)]:
                b = (x0, y0, x0 + w, y0 + h)
                if onj and _hit(b, body):
                    continue
                bi = (x0 + ink[0], y0 + ink[1], x0 + w - ink[2], y0 + h - ink[3])
                gap = _dist(bi, body)
                if gap > LABEL_NEAR:
                    continue
                o = min([(_dist(bi, jb), r2) for r2, jb in nbr] + [(99.0, "-")])
                if o[0] < gap + LABEL_OWN:
                    continue
                cd = math.hypot((b[0] + b[2] - body[0] - body[2]) / 2.0, (b[1] + b[3] - body[1] - body[3]) / 2.0)
                # (o[0] < LABEL_NEAR: the spot is within another labelled jack's reach too, which may need it)
                res.append(((not _visible(frame(b)), 0 if gap <= 1.0 else 1 if gap <= 2.0 else 2, o[0] < LABEL_NEAR,
                             round(gap * 2) / 2.0, round(cd / step)), b, rel, gap, (o[1], o[0])))
        res.sort(key=lambda c: c[0])
        cache[k] = res
        return res

    def find(ref, text, layer, sizes, over, laid, avoid=None):
        """The best spot for `text` by one way: (key, size, angle, box, rel, gap, (nearest other, its gap)) or None."""
        best = None
        for zi, size in enumerate(sizes):
            for ai, ang in enumerate((0, 90)):
                for key, b, rel, gap, o in spots(ref, text, layer, size, ang):
                    k2 = key[:3] + (zi, ai) + key[3:]
                    if best is not None and k2 >= best[0]:
                        break                       # (sorted: nothing later in this list beats the best)
                    if (hard[layer].free(b) and laid[layer].free(b) and crt[layer].free(b) and
                            (over or soft[layer].free(b)) and (avoid is None or not _hit(b, avoid)) and
                            _inside_all(outline, b)):
                        best = (k2, size, ang, b, rel, gap, o)
                        break
        return best

    def ownface(ref):
        return pcbnew.B_SilkS if fps[ref].IsFlipped() else pcbnew.F_SilkS

    def place(ref, laid):
        """One connector's label: (badness, way, [(layer, text, size, angle, box, rel, gap, other)]) or None; badness
        0 is whole and clear on its own face."""
        lines = LABELS[ref]
        ownl = ownface(ref)
        farl = pcbnew.F_SilkS if ownl == pcbnew.B_SilkS else pcbnew.B_SilkS
        for fi, layer in enumerate((ownl, farl)):
            for wi, (way, how, sizes, over) in enumerate(LABEL_WAYS):
                bad = fi * len(LABEL_WAYS) + wi
                if how == "whole":
                    text = "%s\n%s" % lines
                    s = find(ref, text, layer, sizes, over, laid)
                    if s:
                        return bad, way, [(layer, text) + s[1:]]
                    continue
                if how == "across" and fi:
                    continue
                a = find(ref, lines[0], layer, sizes, over, laid)
                if not a:
                    continue
                l2 = farl if how == "across" else layer
                b = find(ref, lines[1], l2, sizes, over, laid, avoid=_box_grow(a[3], MARGIN) if l2 == layer else None)
                if b:
                    return bad, way, [(layer, lines[0]) + a[1:], (l2, lines[1]) + b[1:]]
        return None

    def room(ref):
        """How many spots a whole label has, clear, on its own face, before any other label is laid."""
        layer, n = ownface(ref), 0
        for size in SIZES:
            for ang in (0, 90):
                for key, b, rel, gap, o in spots(ref, "%s\n%s" % LABELS[ref], layer, size, ang):
                    if hard[layer].free(b) and crt[layer].free(b) and soft[layer].free(b):
                        n += 1
        return n

    order = sorted([r for r in LABELS if r in fps], key=room)
    tried, best = set(), None
    for attempt in range(len(order) + 1):
        tried.add(tuple(order))
        laid = {pcbnew.F_SilkS: _Field(), pcbnew.B_SilkS: _Field()}
        got, failed = {}, []
        for ref in order:
            p = place(ref, laid)
            if p is None:
                failed.append(ref)
                continue
            got[ref] = p
            for layer, text, size, ang, b, rel, gap, o in p[2]:
                laid[layer].add(_box_grow(b, MARGIN))
        # worse than whole and clear on its own face: no spot first, then the far face, then the other ways
        worse = failed + sorted([r for r in order if r in got and got[r][0] > 0], key=lambda r: -got[r][0])
        score = (len(failed), sum(got[r][0] for r in got), sum(x[6] for r in got for x in got[r][2]))
        if best is None or score < best[0]:
            best = (score, got, failed, attempt + 1)
        if not worse:
            break
        nxt = worse + [r for r in order if r not in worse]
        if tuple(nxt) in tried:
            break
        order = nxt
    score, got, failed, which = best
    out("silk: connector labels laid in %d tries (try %d kept: %d with no spot, %d not whole and clear on their own "
        "face)" % (len(tried), which, score[0], sum(1 for r in got if got[r][0] > 0)))
    done = {r: None for r in missing}
    rows = []
    for ref in LABELS:
        if ref not in got:
            continue
        way, pieces = got[ref][1:]
        done[ref] = []
        for layer, text, size, ang, b, rel, gap, o in pieces:
            t = _text(board, text, layer, size, ang)
            t.SetPosition(pcbnew.VECTOR2I(int(b[0] - rel[0]), int(b[1] - rel[1])))
            board.Add(t)
            fields[layer].add(_box(t.GetBoundingBox(), MARGIN))
            p = t.GetPosition()
            face = "F" if layer == pcbnew.F_SilkS else "B"
            done[ref].append((face, size, ang, (round(pcbnew.ToMM(p.x) - ox, 2), round(pcbnew.ToMM(p.y) - oy, 2)),
                              _visible(frame(b)), text))
            ib = t.GetEffectiveTextShape().BBox()
            bi = (ib.GetX(), ib.GetY(), ib.GetRight(), ib.GetBottom())
            gap = _dist(bi, jack[ref])
            o = min([(_dist(bi, jb), r2) for r2, jb in jack.items() if r2 != ref] + [(99.0, "-")])
            if gap > LABEL_NEAR + 0.01 or o[0] < gap + LABEL_OWN - 0.01:
                failed.append(ref)                  # (as laid, the limits are checked again on the ink)
            ownf = (layer == pcbnew.B_SilkS) == fps[ref].IsFlipped()
            rows.append((ref, text.replace("\n", " / "), face, "own" if ownf else "FAR", size, ang, gap, o[0], o[1],
                         way))
    out("silk: connector labels (each one's ink's distance, edge to edge, to its own jack's pads and courtyard, and to "
        "the nearest other labelled connector's):")
    out("   %-6s %-32s %-6s %4s %4s %7s  %-15s %s" % ("jack", "label", "face", "mm", "deg", "own mm", "nearest other",
                                                     "way"))
    for ref, text, face, side, size, ang, gap, og, orf, way in rows:
        out("   %-6s %-32s %s %-4s %4.1f %4d %7.2f  %-6s %6.2f   %s" % (ref, text, face, side, size, ang, gap, orf, og,
                                                                       way))
    n = len(got)
    mine = {r: [(x[0] == "B") == fps[r].IsFlipped() for x in done[r]] for r in got}
    out("silk: %d of %d connector labels laid (%d on their jack's own face, %d with line 1 there and line 2 on the far "
        "face, %d on the far face; %d where the cover leaves the board in view)"
        % (n, len(LABELS), sum(1 for r in got if all(mine[r])), sum(1 for r in got if mine[r] == [True, False]),
           sum(1 for r in got if not any(mine[r])), sum(1 for r in got if all(x[4] for x in done[r]))))
    if missing:
        out("silk: NOT ON THE BOARD, so not labelled: %s" % " ".join(missing))
    if failed:
        raise LabelError("silk: NO SPOT FOR THE LABEL OF %s (within %.1f mm of its own jack, nearer it than any other, "
                         "clear of bare copper and the edge, on either face)" % (", ".join(
                             "%s %r" % (r, LABELS[r]) for r in failed), LABEL_NEAR))
    return done


def tidy_silk(board, out=print):
    _drop_labels(board)
    outline = pcbnew.SHAPE_POLY_SET()
    board.GetBoardPolygonOutlines(outline, True)
    silk = {pcbnew.F_SilkS: pcbnew.F_Mask, pcbnew.B_SilkS: pcbnew.B_Mask}
    # footprint silk that lies off the board (or within MARGIN_EDGE of its edge): trimmed
    trimmed = 0
    for fp in board.GetFootprints():
        for it in list(fp.GraphicalItems()):
            if it.GetLayer() in silk and it.Type() != pcbnew.PCB_FIELD_T and not isinstance(it, pcbnew.PCB_TEXT):
                if not _inside(outline, _box(it.GetBoundingBox())):
                    fp.Remove(it)
                    _KEEP.append(it)
                    trimmed += 1
    # footprint silk lines that run over another part's exposed pad (a shield can's outline over the clips of the can
    # beside it): cut round the pad, MARGIN clear; a slanted line that does is removed.  Pin-1 dots and other marks
    # are not lines and stay
    cut = 0
    for layer, mask in silk.items():
        pads = []                                  # (box, the footprint it belongs to)
        for fp in board.GetFootprints():
            for p in fp.Pads():
                if p.IsOnLayer(mask):
                    pads.append((_box(p.GetBoundingBox(), 0.05), fp.GetReference()))
        for fp in board.GetFootprints():
            own = fp.GetReference()
            for it in list(fp.GraphicalItems()):
                if it.GetLayer() != layer or isinstance(it, pcbnew.PCB_TEXT) or it.GetShape() != pcbnew.SHAPE_T_SEGMENT:
                    continue
                w2 = it.GetWidth() // 2
                box = _box(it.GetBoundingBox())
                hits = [b for b, r in pads if r != own and _hit(box, b)]
                if not hits:
                    continue
                s, e = it.GetStart(), it.GetEnd()
                if s.x != e.x and s.y != e.y:
                    fp.Remove(it); _KEEP.append(it); cut += 1
                    continue
                horiz = s.y == e.y
                lo, hi = sorted((s.x, e.x) if horiz else (s.y, e.y))
                gaps = sorted({((b[0] - w2, b[2] + w2) if horiz else (b[1] - w2, b[3] + w2)) for b in hits})
                pieces, at = [], lo
                for g0, g1 in gaps + [(hi, hi)]:
                    if g0 - at > _mm(0.3):
                        pieces.append((at, min(g0, hi)))
                    at = max(at, g1)
                for a, b in pieces:
                    seg = pcbnew.PCB_SHAPE(fp)
                    seg.SetShape(pcbnew.SHAPE_T_SEGMENT)
                    if horiz:
                        seg.SetStart(pcbnew.VECTOR2I(int(a), s.y)); seg.SetEnd(pcbnew.VECTOR2I(int(b), s.y))
                    else:
                        seg.SetStart(pcbnew.VECTOR2I(s.x, int(a))); seg.SetEnd(pcbnew.VECTOR2I(s.x, int(b)))
                    seg.SetWidth(it.GetWidth())
                    seg.SetLayer(layer)
                    fp.Add(seg)
                fp.Remove(it); _KEEP.append(it); cut += 1
    if cut:
        out("silk: %d footprint silk lines cut round other parts' pads" % cut)
    fields = {pcbnew.F_SilkS: _Field(), pcbnew.B_SilkS: _Field()}
    for layer, mask in silk.items():
        f = fields[layer]
        for fp in board.GetFootprints():
            for p in fp.Pads():
                if p.IsOnLayer(mask):
                    f.add(_box(p.GetBoundingBox(), MARGIN))
            for it in fp.GraphicalItems():
                # (a footprint's own silk text, such as the XT30's polarity marks, counts as an obstacle too: C1305's
                # reference had been set on J1301's "-"; DroneChirp-ECP5's routing agent, 2026-11-25)
                if it.GetLayer() == layer and (not isinstance(it, pcbnew.PCB_TEXT) or
                                               (it.Type() != pcbnew.PCB_FIELD_T and it.IsVisible())):
                    f.add(_box(it.GetBoundingBox(), MARGIN))
        for d in board.GetDrawings():
            if d.GetLayer() in (layer, mask):
                f.add(_box(d.GetBoundingBox(), MARGIN))
    place_labels(board, fields, outline, out)       # the connector labels first: the references go round them
    fps = sorted(board.GetFootprints(), key=lambda fp: (not KEEP(fp.GetReference()), fp.GetReference()))
    placed = hidden = kept_miss = 0
    for fp in fps:
        ref = fp.GetReference()
        t = fp.Reference()
        layer = pcbnew.B_SilkS if fp.IsFlipped() else pcbnew.F_SilkS
        t.SetLayer(layer)
        if not t.IsVisible() and not KEEP(ref):
            pass                                      # hidden earlier (a run of this step before): tried again below
        f = fields[layer]
        body = fp.GetBoundingBox(False)
        cx, cy = body.Centre().x, body.Centre().y
        hw, hh = body.GetWidth() / 2.0, body.GetHeight() / 2.0
        home = t.GetPosition()
        spots = []
        rings = (0.25, 0.7, 1.3, 2.0, 3.0) if KEEP(ref) else (0.25, 0.7)
        best = None
        for size in SIZES:
            t.SetTextSize(pcbnew.VECTOR2I(_mm(size), _mm(size)))
            t.SetTextThickness(_mm(THICK))
            t.SetTextAngleDegrees(0)
            t.SetPosition(pcbnew.VECTOR2I(cx, cy))
            tb = t.GetBoundingBox()
            tw, th = tb.GetWidth() / 2.0, tb.GetHeight() / 2.0
            cand = [(home.x, home.y)]
            for r in rings:
                g = _mm(r)
                cand += [(cx, cy - hh - g - th), (cx, cy + hh + g + th), (cx - hw - g - tw, cy), (cx + hw + g + tw, cy),
                         (cx - hw - g - tw, cy - hh - g - th), (cx + hw + g + tw, cy - hh - g - th),
                         (cx - hw - g - tw, cy + hh + g + th), (cx + hw + g + tw, cy + hh + g + th)]
            for x, y in cand:
                t.SetPosition(pcbnew.VECTOR2I(int(x), int(y)))
                box = _box(t.GetBoundingBox())
                if f.free(box) and _inside(outline, box):
                    best = (size, int(x), int(y), box)
                    break
            if best:
                break
        if best:
            size, x, y, box = best
            t.SetTextSize(pcbnew.VECTOR2I(_mm(size), _mm(size)))
            t.SetTextThickness(_mm(THICK))
            t.SetTextAngleDegrees(0)
            t.SetPosition(pcbnew.VECTOR2I(x, y))
            t.SetVisible(True)
            f.add(box)
            placed += 1
        else:
            t.SetVisible(False)
            hidden += 1
            if KEEP(ref):
                kept_miss += 1
                out("   silk: no room for %s's reference: hidden" % ref)
    out("silk: %d references placed, %d hidden (no room clear of pads and other silk), %d footprint silk items "
        "off the board trimmed" % (placed, hidden, trimmed))
    return placed, hidden, trimmed
