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
round them.  A label goes where the board can be read with the cover on (VISIBLE) if it can, on the jack's own face
first, else the other face; close to the jack; upright or turned 90 degrees; 1.0 mm and then 0.8 mm high; clear of
every exposed pad, every other silk, every part's courtyard and the board's edge.  A label with no room is left off
and reported.
"""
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
    "J101": ("REF IN NO DC", "-4..+16dBm"),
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
LABEL_REACH = 5.0                                   # mm: a label's box within this of its jack's courtyard
LABEL_STEP = 0.25                                   # mm, the search grid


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
    """The labels an earlier run of this step laid (the refill step can run on a board more than once): removed."""
    texts = {"%s\n%s" % v for v in LABELS.values()}
    n = 0
    for d in list(board.GetDrawings()):
        if d.Type() == pcbnew.PCB_TEXT_T and d.GetLayer() in (pcbnew.F_SilkS, pcbnew.B_SilkS):
            t = d.Cast() if hasattr(d, "Cast") else d
            if t.GetText() in texts:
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


def _gapmm(a, b):
    """The L-infinity gap between two boxes (IU), mm."""
    return pcbnew.ToMM(max(b[0] - a[2], a[0] - b[2], b[1] - a[3], a[1] - b[3], 0))


def place_labels(board, fields, outline, out=print):
    """LABELS laid as board text on the silkscreen (see the module's doc); each one's box added to `fields`.
    Returns {ref: ("F" / "B", size, angle, (x, y) in the board's frame, readable with the cover on) or None}."""
    import board_info as BI
    ox, oy = BI.ORIGIN
    fps = {fp.GetReference(): fp for fp in board.GetFootprints()}
    crt, own = _courtyards(board)
    probe = pcbnew.PCB_TEXT(board)
    done = {}
    for ref, lines in LABELS.items():
        fp = fps.get(ref)
        if fp is None:
            done[ref] = None
            out("   silk: %s is not on the board: no label" % ref)
            continue
        text = "%s\n%s" % lines
        ownl = pcbnew.B_SilkS if fp.IsFlipped() else pcbnew.F_SilkS
        sides = (ownl, pcbnew.F_SilkS if ownl == pcbnew.B_SilkS else pcbnew.B_SilkS)
        body = own[ref]
        others = {r2: (pcbnew.B_SilkS if fps[r2].IsFlipped() else pcbnew.F_SilkS, own[r2]) for r2 in LABELS
                  if r2 != ref and r2 in fps}
        cand = []
        step, reach = _mm(LABEL_STEP), _mm(LABEL_REACH)
        for si, layer in enumerate(sides):
            for zi, size in enumerate(SIZES):
                for ai, ang in enumerate((0, 90)):
                    probe.SetText(text)
                    probe.SetLayer(layer)
                    probe.SetTextSize(pcbnew.VECTOR2I(_mm(size), _mm(size)))
                    probe.SetTextThickness(_mm(THICK))
                    probe.SetTextAngleDegrees(ang)
                    probe.SetMirrored(layer == pcbnew.B_SilkS)
                    probe.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_CENTER)
                    probe.SetVertJustify(pcbnew.GR_TEXT_V_ALIGN_CENTER)
                    probe.SetPosition(pcbnew.VECTOR2I(0, 0))
                    rel = _box(probe.GetBoundingBox())
                    w, h = rel[2] - rel[0], rel[3] - rel[1]
                    nx = int((body[2] - body[0] + 2 * reach + w) // step) + 1      # every box within `reach`
                    ny = int((body[3] - body[1] + 2 * reach + h) // step) + 1
                    for i in range(nx):
                        x0 = body[0] - reach - w + i * step
                        for j in range(ny):
                            y0 = body[1] - reach - h + j * step
                            b = (x0, y0, x0 + w, y0 + h)
                            dx = max(body[0] - b[2], b[0] - body[2], 0)
                            dy = max(body[1] - b[3], b[1] - body[3], 0)
                            gap = pcbnew.ToMM(max(dx, dy))
                            mm = (pcbnew.ToMM(b[0]) - ox, pcbnew.ToMM(b[1]) - oy, pcbnew.ToMM(b[2]) - ox, pcbnew.ToMM(b[3]) - oy)
                            # nearer another labelled jack (on either face: the SMAs and most MMCXs go through the
                            # board) than its own: it would read as that one's
                            near = min([_gapmm(b, o) for r2, (l2, o) in others.items()] + [99.0])
                            key = (not _visible(mm), si, near < gap + 1.0, 0 if gap <= 1.5 else 1 if gap <= 3.5 else 2,
                                   zi, ai, round(gap, 2))
                            cand.append((key, layer, size, ang, b, rel))
        cand.sort(key=lambda c: c[0])
        best = None
        for key, layer, size, ang, b, rel in cand:          # (the fields' obstacles already stand MARGIN off)
            if fields[layer].free(b) and crt[layer].free(b) and _inside_all(outline, b):
                best = (key, layer, size, ang, b, rel)
                break
        if best is None:
            done[ref] = None
            out("   silk: no room for %s's label %r" % (ref, lines))
            continue
        key, layer, size, ang, b, rel = best
        t = pcbnew.PCB_TEXT(board)
        t.SetText(text)
        t.SetLayer(layer)
        t.SetTextSize(pcbnew.VECTOR2I(_mm(size), _mm(size)))
        t.SetTextThickness(_mm(THICK))
        t.SetTextAngleDegrees(ang)
        t.SetMirrored(layer == pcbnew.B_SilkS)
        t.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_CENTER)
        t.SetVertJustify(pcbnew.GR_TEXT_V_ALIGN_CENTER)
        t.SetPosition(pcbnew.VECTOR2I(int(b[0] - rel[0]), int(b[1] - rel[1])))
        board.Add(t)
        fields[layer].add(_box(t.GetBoundingBox(), MARGIN))
        p = t.GetPosition()
        done[ref] = ("F" if layer == pcbnew.F_SilkS else "B", size, ang, (round(pcbnew.ToMM(p.x) - ox, 2),
                     round(pcbnew.ToMM(p.y) - oy, 2)), not key[0])
    got = [r for r, v in done.items() if v]
    out("silk: %d of %d connector labels laid (%d where the cover leaves the board in view; %d on the far face)%s" % (
        len(got), len(LABELS), sum(1 for r in got if done[r][4]),
        sum(1 for r in got if (done[r][0] == "F") == fps[r].IsFlipped()),
        ("; NOT LAID: " + " ".join(r for r, v in done.items() if not v)) if len(got) < len(LABELS) else ""))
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
