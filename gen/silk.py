"""(2026-12-25: the pod's gen/silk.py of e158d18 with this board's tables; until then this board had its version of 2026-11-26,
without the board's own block, the names and the pin labels.)

The silkscreen made DRC-clean (2026-11-25, round five): every reference placed where it touches no other silk, no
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

What the board is, and the names of what is plugged in, watched and probed (2026-12-01, the audit against
CLAUDE_PCB.md: neither silkscreen said what the board is; the four cable connectors had no name, J901 not even its
reference; the LEDs printed only D402-D404 and the test pads only TP4xx).  IDENT is the board's own block (its name,
the copper's revision and date, the hardware's licence, where the design lives), from gen/board_info.py; NAMES the
short name beside each connector that is not an RF jack, each LED and each test pad, from the netlist.  place_names()
lays both after the connector labels and before the references, by the labels' rules, and what finds no room is left
off and reported: on a tight board the jacks' labels come first (Jason, Prompt 56, above) and the rest is cosmetic.
tools/podfix/silk_names.py adds them to a board that is already routed and labelled, and moves nothing.
"""
import bisect
import heapq
import math

import pcbnew

import board_info as BI

MARGIN = 0.12                 # mm between a reference and any obstacle
MARGIN_EDGE = 0.35            # mm between silk and the board's edge
SIZES = (1.0, 0.8)            # reference heights tried, mm (the rules' minimum is 0.8)
THICK = 0.15                  # stroke, mm (the rules' minimum)
CELL = 2.0                    # mm, the obstacle buckets

# (pod agent 24, 2026-12-16, the coordinator's silk order after the release dry run on s511, ~/OpticsPCBs/CLAUDE_PCB.md
# section 6; DRONECHIRP_SILK_FIX=1, off by default: with it off this file lays the silk exactly as before)
#  - every footprint and board silk line drawn under LINE_MIN wide is drawn LINE_MIN wide ("KiCad checks text height but
#    not the width of graphic lines: stock footprints draw 0.12 mm"), before anything is placed round it;
#  - a mounting hole's reference is not printed ("Leave out MountingHole and its reference");
#  - a reference is its own part's (REF_OWN): no other part on its face nearer its ink than its own part is, by more
#    than REF_SLACK (none at all where a spot allows); a spot that fails it is not taken, and a reference with no other
#    spot is hidden, as one with no room is (JLCPCB places by the CPL).  More spots are tried for it: nearer rings, and
#    each side's spots flush with the part's ends as well as centred;
#  - a test pad's name is measured to its pad, not its courtyard, and a part seen on a face it is not mounted on is
#    measured there by its copper on that face (a jack's legs, not its body on the far side): TP404's "SDA" was
#    refused for TP418's courtyard 0.9 mm off, TP412's "2V5 CML" for J702's courtyard on the face that has only its legs;
#  - each pin of PIN_LABELS' connectors labelled next to itself (_pin_word: the net on the pin), all one connector's
#    the same way: centred on the pin, in the strip outside the pads' ends, or past the body on the cable's side, or
#    behind the pins on the far face; a connector whose labels find no way laid whole has them on its fab layer.
import os as _os_fix
SILK_FIX = _os_fix.environ.get("DRONECHIRP_SILK_FIX", "1") == "1"      # (on by default on this board since 2026-12-25)
LINE_MIN = 0.15               # mm, the narrowest silk line JLCPCB prints
REF_SLACK = 0.5               # mm: a reference no nearer another part than its own by this much (the audit's line)
REF_OWN_TOL = 0.09            # mm: owned outright (the audit flags past 0.1; a spot on the 0.1 mm ring is at 0.1 exactly)
PIN_LABELS = ("J1502", "J901", "J902")              # the JST-GH ports: each pin named next to itself
PIN_REACH = 1.0               # mm: how far past the pads' ends (or the body) a pin label's row may start
# (agent 23f, 2026-12-16; fr5m silk costing) DRONECHIRP_SILK_FARPAD=1: a fourth way, "far face, pad side": on the other face,
# past the pads' ends, the labels' near ends in a line up to PIN_REACH out, as "pad side" (J406: its "far face" strip within
# 3 mm of the pins has R448 and U905 0.5 mm in the way; past the pad ends, 3.25-10.75 x 20.7-25.2, B is bare)
FARPAD = _os_fix.environ.get("DRONECHIRP_SILK_FARPAD") == "1"
def FARPAD_WAY(other, pad_end, sgn):
    return (("far face, pad side", other, pad_end, sgn, False),) if FARPAD else ()
TP_BOX = _os_fix.environ.get("DRONECHIRP_SILK_TP_BOX", "ring")    # a test pad's extent for its name: "ring" (its pad and
                                                    # its silk ring, what shows of it) or "pad"


def KEEP(ref):
    return ref.startswith("J") or ref in ("D402", "D403", "D404", "D1001", "D1002", "D1003", "D1004", "D1005", "SW1001")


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

# ---- what the board is, and the parts' names (2026-12-01, the audit against CLAUDE_PCB.md) ---------------------------
# The board's own lines, from gen/board_info.py and never typed here: what it calls itself, the revision and the date
# of the copper (the PCB sheet's title block has the same two), the hardware's licence, where the design lives.  One
# block of text; its last lines are left off where all have no room, down to IDENT_MIN (the URL goes first)
IDENT = (BI.TITLE, "rev %s %s" % (BI.SHEET["rev"], BI.SHEET["date"]), BI.LICENCE.split(",")[0].split()[-1], BI.URL)
IDENT_MIN = 3
# (RC3, the owner's request of 2026-12-01, Pod layout agent 12) the board's identity in HIS order of priority: (1) the
# date, YYYY-MM-DD, as the release build stamps it (a definite time and the revision's stand-in; DRONECHIRP_RELEASE_DATE
# sets it, else the day the silk is laid), (2) the board's name, (3) his name, (4) where the design lives, never with the
# bare name right beside the URL (the URL holds it), the licence only if room remains.  Each block is the fullest of
# IDENT_RC3 that fits; one on the top near the SMA slot (beside the four jacks), one on the back (turned 90 degrees, along
# the long axis, where that fits more).  The board's name comes from gen/board_info, so the ECP5's silk can do the same.
import os as _os, time as _time
RELEASE_DATE = _os.environ.get("DRONECHIRP_RELEASE_DATE") or _time.strftime("%Y-%m-%d")
OWNER = BI.AUTHORS.split(" and ")[0]                 # "Jason Gallicchio"
# (agent 13: the coordinator's order, all four where they fit; the name stands two lines from the URL, not beside it)
# (Pod layout agent 19, 2026-12-09; Jason's order via the coordinator, CostasLink Prompt 55) with room, top to bottom:
# the board's name, "Jason Gallicchio", the date, the URL (the licence after them where it fits); short of room the
# lines go from the bottom of the priority list (date, name, Jason, URL): the URL first, then Jason, then the board's
# name; the date goes last.  (The name's larger size is not done here: one block is one KiCad text, one size.)
IDENT_RC3 = [(BI.TITLE, OWNER, RELEASE_DATE, BI.URL, BI.LICENCE.split(",")[0].split()[-1]),
             (BI.TITLE, OWNER, RELEASE_DATE, BI.URL),
             (BI.TITLE, OWNER, RELEASE_DATE),
             (BI.TITLE, RELEASE_DATE),
             (RELEASE_DATE,)]
IDENT_TOP_Y = -80.0                                  # board mm: the top block below this: anywhere on this board
IDENT_STEP = 0.25                                   # mm, the cells the block's place is looked for on
IDENT_AIR = (0.5, 1.0)                              # mm: the clear room the block must have all round it, and the
                                                    # most that counts for more (it is the board's title, not a part's)
# What gets a name beside it (_names() reads the netlist): every connector that is not an RF jack (those have LABELS)
# by its value, but for NAME_NOT; every LED by the net that lights it; every test pad by its value (the rail or the
# net it is on).  NAME_AS is the explicit table, {reference: name}, for a part whose value is not a good label.
NAME_NOT = ()
# (2026-12-25) this board's jacks carry sentences as values; its switch and its five FPGA lights get a name too (NAME_ALSO)
NAME_AS = {"J1301": "7-26V IN", "J1201": "USB 5V", "J1101": "GbE", "J1202": "JTAG", "J403": "SWD", "J901": "F9P A", "J902": "F9P B",
           "J1501": "microSD", "J1502": "TELEM",
           "D402": "LOCK", "D403": "HEAT",                  # (lit from +3V3 by the pMCU's pin: _names() would read the supply's name)
           }
NAME_ALSO = ("SW1001",)
# (2026-12-25) parts in a row too tight for the names' rule (own part clearly nearest): one word under each, all on one line, `dy` mm below the parts
ROWS = [(("D1302", "D1303", "D1001", "D1002", "D1003", "D1004", "D1005"), ("5V", "3V", "DN", "0", "1", "2", "3"), 4.4)]
NAME_NEAR = LABEL_NEAR                              # mm: a name's ink at most this from its own part, edge to edge
NAME_TIGHT = 1.0                                    # mm: within this it stands against its part: no other named part
                                                    # may be that near it; beyond it, no other part at all may be nearer
NAME_GAP = 0.6                                      # mm: and this clear of any other word along its own line (a
                                                    # space's width: "R512" and "GND" end to end read as one word)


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
    _all = list(LABELS.values())
    texts = {"%s\n%s" % v for v in _all}
    firsts = {v[0] for v in _all}
    pieces = firsts | {v[1] for v in _all}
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


NAME_SCALE = 1.5                 # (RC3, Jason's order: the board's name the largest line of its identity block)
NAME_GAP_K = 0.25                # the gap between the name and the lines under it, in the lines' text height


def _ident_block(board, lines, layer, size, ang):
    """(Pod layout agent 20, 2026-12-09) an identity block of IDENT_RC3's lines as KiCad texts: the board's name (its
    first line) NAME_SCALE times the others' size, as its own text, the rest one text under it (for a block turned 90
    degrees, beside it on the side a second line would take).  Returns the block's box relative to its own origin and
    [(text, size, the text's own box at the origin, its box in the block)]."""
    if len(lines) < 2 or lines[0] != BI.TITLE:
        t = _text(board, "\n".join(lines), layer, size, ang)
        r = _box(t.GetBoundingBox())
        return r, [("\n".join(lines), size, r, r)]
    s1 = round(size * NAME_SCALE, 2)
    t1 = _text(board, lines[0], layer, s1, ang)
    t2 = _text(board, "\n".join(lines[1:]), layer, size, ang)
    r1, r2 = _box(t1.GetBoundingBox()), _box(t2.GetBoundingBox())
    gap = _mm(size * NAME_GAP_K)
    if ang == 0:     # the next line lies below (+y): the rest's box top under the name's box bottom
        d = (0, r1[3] + gap - r2[1])
    else:            # turned 90 degrees counter-clockwise: the next line lies at +x
        d = (r1[2] + gap - r2[0], 0)
    r2s = (r2[0] + d[0], r2[1] + d[1], r2[2] + d[0], r2[3] + d[1])
    u = (min(r1[0], r2s[0]), min(r1[1], r2s[1]), max(r1[2], r2s[2]), max(r1[3], r2s[3]))
    return u, [(lines[0], s1, r1, r1), ("\n".join(lines[1:]), size, r2, r2s)]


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


def _short(net):
    """A net's name as a person says it: its last element, without the LED_ in front or the level (_3V3) behind, spaces
    for underscores ("/Control: connector, power, pMCU/TX_EN_3V3": "TX EN")."""
    s = net.split("/")[-1]
    s = s[4:] if s.startswith("LED_") else s
    s = s[:-4] if s.endswith("_3V3") else s
    return s.replace("_", " ")


def _names(path=None):
    """NAMES, from the netlist (gen/board_info.NETLIST), in the order they matter: the connectors, the LEDs, the test
    pads.  A connector's and a test pad's name is its value (J406 "TELEM", TP410 "3V3 PLL").  An LED's value says only
    "LED": its name is the net that lights it, found through the one part in series with it (D402: R439's other end,
    LED_LOCK, so "LOCK"); an LED lit any other way gets a name only from NAME_AS, which overrides them all."""
    import os
    import sys
    tools = os.path.join(BI.ROOT, "tools")
    if tools not in sys.path:
        sys.path.append(tools)
    from sexp import parse, kids, kid, val
    doc = parse(open(path or BI.NETLIST, encoding="utf-8").read())[0]
    value = {val(kid(c, "ref")): val(kid(c, "value")) for c in kids(kid(doc, "components"), "comp")}
    nets = {val(kid(n, "name")): [val(kid(x, "ref")) for x in kids(n, "node")] for n in kids(kid(doc, "nets"), "net")}
    of = {}
    for net, refs in nets.items():
        for r in refs:
            of.setdefault(r, set()).add(net)

    def lit_by(ref):
        for net in sorted(of.get(ref, ())):
            series = sorted(set(nets[net]) - {ref})
            if net.startswith("Net-(") and len(series) == 1:
                far = sorted(of[series[0]] - {net})
                if len(far) == 1:
                    return _short(far[0])
        return None

    kinds = ([], [], [])
    for ref in sorted(value):
        if ref.startswith("J") and ref not in LABELS and ref not in NAME_NOT:
            kinds[0].append((ref, value[ref]))
        elif value[ref] == "LED":
            kinds[1].append((ref, lit_by(ref)))
        elif ref in NAME_ALSO:
            kinds[1].append((ref, value[ref]))
        elif ref.startswith("TP"):
            kinds[2].append((ref, value[ref]))
    return {ref: NAME_AS.get(ref, name) for kind in kinds for ref, name in kind if NAME_AS.get(ref, name)}


NAMES = _names()                                    # {reference: the short name printed beside it}


def _rev_rc3():
    return True                                     # this board has the owner's identity block (the pod's rev.RC3)


def _drop_names(board):
    """The board's block and the names an earlier run laid: removed, as _drop_labels() removes the labels (the refill
    step can run on a board more than once; the labels are then laid as on a board that never had the names).  The
    block is known by its first line (the board's name; its other lines change with the revision), a name by its
    whole text."""
    words = set(NAMES.values()) | {w for _r, ws, _d in ROWS for w in ws}
    n = 0
    for d in list(board.GetDrawings()):
        if SILK_FIX and d.Type() == pcbnew.PCB_TEXT_T and d.GetLayer() in (pcbnew.F_Fab, pcbnew.B_Fab) and \
                (d.Cast() if hasattr(d, "Cast") else d).GetText() in words:
            board.Remove(d)                         # (a name an earlier SILK_FIX run left on the fab layer)
            _KEEP.append(d)
            n += 1
            continue
        if d.Type() == pcbnew.PCB_TEXT_T and d.GetLayer() in (pcbnew.F_SilkS, pcbnew.B_SilkS):
            t = d.Cast() if hasattr(d, "Cast") else d
            ls = t.GetText().split("\n")
            import re as _re                        # (RC3: the owner's blocks start with the date)
            if (len(ls) > 1 and ls[0] == IDENT[0]) or (len(ls) == 1 and ls[0] in words) or \
                    _re.match(r"^\d{4}-\d{2}(-\d{2})?$", ls[0]) or \
                    (_rev_rc3() and (t.GetText() == IDENT[0] or (len(ls) > 1 and ls[0] == OWNER))):
                # (agent 20: RC3's block is two texts, the board's name alone and the lines under it from OWNER's)
                board.Remove(d)
                _KEEP.append(d)
                n += 1
    return n


def _edge_cells(outline, x0, y0, nx, ny, g):
    """The board as rows of g-wide cells from (x0, y0): 1 where a cell is not wholly on the board and MARGIN_EDGE in
    from its edge and its slots (the outline drawn in by MARGIN_EDGE and one cell, and each cell's centre asked)."""
    ol = pcbnew.SHAPE_POLY_SET(outline)
    ol.Deflate(_mm(MARGIN_EDGE) + g, pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, _mm(0.01))
    return [[0 if ol.Contains(pcbnew.VECTOR2I(int(x0 + i * g + g // 2), int(y0 + j * g + g // 2))) else 1
             for i in range(nx)] for j in range(ny)]


class _Map:
    """One face as cells: marked where anything stands (a box of one of `fields` touches the cell, or `edge` marks it:
    _edge_cells()), and summed, so that whether a rectangle of cells is clear is four look-ups.  The board's block is
    placed on it: a block 30 mm long has too many spots on a whole face to ask the fields box by box."""

    def __init__(self, fields, edge, x0, y0, g):
        self.ny, self.nx = len(edge), len(edge[0])
        rows = [r[:] for r in edge]
        for f in fields:
            for b in {b for bs in f.cells.values() for b in bs}:
                i0, i1 = max(0, int((b[0] - x0) // g)), min(self.nx - 1, int((b[2] - x0) // g))
                if i1 < i0:
                    continue
                for j in range(max(0, int((b[1] - y0) // g)), min(self.ny - 1, int((b[3] - y0) // g)) + 1):
                    rows[j][i0:i1 + 1] = [1] * (i1 - i0 + 1)
        self.s = [[0] * (self.nx + 1)]
        for r in rows:
            acc, prev, line = 0, self.s[-1], [0]
            for i, v in enumerate(r):
                acc += v
                line.append(prev[i + 1] + acc)
            self.s.append(line)

    def clear(self, i0, j0, i1, j1):
        """No marked cell in columns i0 to i1 - 1 of rows j0 to j1 - 1 (False where that leaves the board's box)."""
        if i0 < 0 or j0 < 0 or i1 > self.nx or j1 > self.ny:
            return False
        s = self.s
        return s[j1][i1] - s[j0][i1] - s[j1][i0] + s[j0][i0] == 0


def place_rows(board, fields, outline, out=print):
    """ROWS' words, each centred under its part, where it lies on no pad, body or silk; what has no room is left out and reported."""
    hard, soft = _label_obstacles(board)
    fps = {fp.GetReference(): fp for fp in board.GetFootprints()}
    for refs, ws, dy in ROWS:
        laid, bad = [], []
        for r, w in zip(refs, ws):
            fp = fps[r]
            layer = pcbnew.B_SilkS if fp.IsFlipped() else pcbnew.F_SilkS
            t = _text(board, w, layer, SIZES[-1], 0)
            p = fp.GetPosition()
            t.SetPosition(pcbnew.VECTOR2I(p.x, p.y + _mm(dy)))
            b = _box(t.GetEffectiveTextShape().BBox())
            if hard[layer].free(b) and soft[layer].free(b) and fields[layer].free(b) and _inside_all(outline, b):
                laid.append((t, b, layer))
            else:
                bad.append(w)
        for t, b, layer in laid:
            board.Add(t)
            fields[layer].add(_box_grow(b, MARGIN))
        out("silk: the row %s under %s: %s" % (" ".join(ws), " ".join(refs), "laid" if not bad else "laid but for %s" % " ".join(bad)))


def place_names(board, fields, outline, out=print, texts=None):
    """IDENT and NAMES laid as board text on the silkscreen (2026-12-01, the audit against CLAUDE_PCB.md); each one's
    box added to `fields` (tidy_silk()'s references, placed after, go round them).

    `fields`, {silk layer: _Field}, is what the caller has standing on each face: tidy_silk()'s pads, footprint silk
    and connector labels; tools/podfix/silk_names.py's are a routed board's as it is, its printed references too.
    `texts`, the same shape or None, is the words among them that the board's own drawings do not hold (those
    references).  Nothing that is there is moved.  A text never lies on bare copper (a pad, a mask window), on a
    part's courtyard, on other silk, or within MARGIN_EDGE of the edge or a slot: the labels' rules, none of them
    relaxed (there is no "over silk" and no 0.7 mm here).  It is 1.0 mm tall, or the rules' 0.8; upright or turned.

    The board's block first: IDENT's lines as one text, anywhere on either face with IDENT_AIR[0] mm clear all round
    it.  The order of preference: all the lines before the last is left off (down to IDENT_MIN); 1.0 mm before 0.8;
    where the cover leaves the board in view (VISIBLE: with every line at 1.0 mm it has to be under the cover on
    rev B, the tongue's bottom has room for three lines at 0.8); upright; more room round it (to IDENT_AIR[1]); out of
    the reach of the parts still to be named; centred across the board; nearest the tongue's end.

    Then each of NAMES, in their order (the connectors, the LEDs, the test pads), on its own part's face.  A name is
    its part's when: its ink is within NAME_NEAR of the part (its pads and courtyard, edge to edge); no other named or
    labelled part seen on that face is within NAME_TIGHT of it, or less than LABEL_OWN further off than its own; no
    other word is within NAME_GAP of it along its line; and, where it is more than NAME_TIGHT from its part, no other
    part's courtyard and no other word but its part's own reference is nearer it than its part is ("3V3 PLL" under
    "TP410" reads; "SDA" 3 mm from its pad beside "C420" does not).  The order of preference is the labels': nearest
    (within 1, 2, 3 mm); out of the other named parts' reach (they may need the room, and a name there stands
    between two parts); the larger height; upright; nearest (by the half mm); centred on its part.  The spots tried
    are the labels' too: a 0.25 mm grid and flush against every obstacle.

    What finds no spot is left off and reported with what stood in its way; nothing is raised (the jacks' labels are
    what the board must have, these are the cosmetics a tight board goes without).  Prints a table, one row per text.
    Returns {"board" or the part's reference: (face "F"/"B", size, angle, (x, y) in the board's frame, readable with
    the cover on, text), or None where it found no spot}."""
    F, B = pcbnew.F_SilkS, pcbnew.B_SilkS
    ox, oy = BI.ORIGIN
    fps = {fp.GetReference(): fp for fp in board.GetFootprints()}
    crt, own = _courtyards(board)
    hard, soft = _label_obstacles(board)
    laid = {F: _Field(), B: _Field()}
    words = {F: _Field(), B: _Field()}              # every word a name must not run into: the board's texts so far
    for d in board.GetDrawings():
        if d.Type() == pcbnew.PCB_TEXT_T and d.GetLayer() in words:
            words[d.GetLayer()].add(_box(d.GetBoundingBox()))
    part = {}                                       # each named or labelled part: its pads and its courtyard
    for ref in list(NAMES) + list(LABELS):
        if ref in fps:
            b = own[ref]
            for p in fps[ref].Pads():
                q = _box(p.GetBoundingBox())
                b = (min(b[0], q[0]), min(b[1], q[1]), max(b[2], q[2]), max(b[3], q[3]))
            part[ref] = b
            if SILK_FIX and ref.startswith("TP") and len(fps[ref].Pads()):   # (a test pad: what shows of it, its
                sl = B if fps[ref].IsFlipped() else F                          # pad and its own silk ring)
                ps = [_box(p.GetBoundingBox()) for p in fps[ref].Pads()]
                if TP_BOX == "ring":
                    ps += [_box(it.GetBoundingBox()) for it in fps[ref].GraphicalItems()
                           if it.GetLayer() == sl and not isinstance(it, pcbnew.PCB_TEXT)]
                part[ref] = (min(q[0] for q in ps), min(q[1] for q in ps), max(q[2] for q in ps), max(q[3] for q in ps))

    def face(ref):
        return B if fps[ref].IsFlipped() else F

    def legs(r, cu):
        """(SILK_FIX) a part seen on the face it is not mounted on: its copper there (a jack's legs)."""
        ps = [_box(p.GetBoundingBox()) for p in fps[r].Pads() if p.IsOnLayer(cu)]
        return (min(q[0] for q in ps), min(q[1] for q in ps), max(q[2] for q in ps), max(q[3] for q in ps))

    # the named parts a person sees on each face: those mounted there and those with copper there (a jack's legs)
    seen = {layer: {r: (b if face(r) == layer or not SILK_FIX else legs(r, cu)) for r, b in part.items()
                    if face(r) == layer or any(p.IsOnLayer(cu) for p in fps[r].Pads())}
            for layer, cu in ((F, pcbnew.F_Cu), (B, pcbnew.B_Cu))}
    # (SILK_FIX) the parts a name must stand clear of, each by its own boxes: on the far face a jack is its legs, one by
    # one (the box round four corner legs is mostly empty board); and a test pad has no body over its courtyard, so a
    # name may stand at its pad, MARGIN off
    near_boxes = {layer: [(r, b) for r, b in seen[layer].items()] for layer in (F, B)}
    if SILK_FIX:
        # a part seen on the face it is not mounted on is a named neighbour there only where its label stands on that
        # face too (J404's "TRIG OUT 3V3" on B): elsewhere that face shows its legs and no name, and a test pad's name
        # beside them is read as the test pad's
        named_on = {F: set(), B: set()}
        for d in board.GetDrawings():
            if d.Type() == pcbnew.PCB_TEXT_T and d.GetLayer() in named_on:
                txt = (d.Cast() if hasattr(d, "Cast") else d).GetText()
                for r, lab in LABELS.items():
                    if txt.split("\n")[0] in lab:
                        named_on[d.GetLayer()].add(r)
        for layer, cu in ((F, pcbnew.F_Cu), (B, pcbnew.B_Cu)):
            near_boxes[layer] = [(r, b) for r, b in seen[layer].items() if face(r) == layer] + \
                [(r, _box(p.GetBoundingBox())) for r in seen[layer] if face(r) != layer and r in named_on[layer]
                 for p in fps[r].Pads() if p.IsOnLayer(cu)]
        tp = {own[r] for r in fps if r.startswith("TP")}
        for layer in (F, B):
            c2 = _Field()
            c2.cells = {k: [b for b in v if b not in tp] for k, v in crt[layer].cells.items()}
            crt[layer] = c2
    bodies = {layer: [(r, own[r]) for r in fps if face(r) == layer] for layer in (F, B)}    # every part's courtyard
    step, near = _mm(LABEL_STEP), _mm(NAME_NEAR)
    ob_ = outline.BBox()
    rim = (ob_.GetX() + _mm(MARGIN_EDGE) + 1000, ob_.GetY() + _mm(MARGIN_EDGE) + 1000,
           ob_.GetRight() - _mm(MARGIN_EDGE) - 1000, ob_.GetBottom() - _mm(MARGIN_EDGE) - 1000)

    def frame(b):
        return (pcbnew.ToMM(b[0]) - ox, pcbnew.ToMM(b[1]) - oy, pcbnew.ToMM(b[2]) - ox, pcbnew.ToMM(b[3]) - oy)

    def stands(layer, b, ang):
        """What the text box `b` would lie on or run into on that face; None where it is clear."""
        if not hard[layer].free(b):
            return "bare copper"
        if not crt[layer].free(b):
            return "a part's body"
        if not (soft[layer].free(b) and fields[layer].free(b) and laid[layer].free(b)):
            return "other silk"
        e = _mm(NAME_GAP)
        along = (b[0] - e, b[1], b[2] + e, b[3]) if ang == 0 else (b[0], b[1] - e, b[2], b[3] + e)
        if not (words[layer].free(along) and (texts is None or texts[layer].free(along))):
            return "another word on its line"
        if not _inside_all(outline, b):
            return "the edge"
        return None

    rows, done = [], {}

    def lay(what, text, layer, size, ang, b, rel):
        t = _text(board, text, layer, size, ang)
        t.SetPosition(pcbnew.VECTOR2I(int(b[0] - rel[0]), int(b[1] - rel[1])))
        board.Add(t)
        tb = _box(t.GetBoundingBox())
        for f in (fields, laid):
            f[layer].add(_box_grow(tb, MARGIN))
        words[layer].add(tb)
        p = t.GetPosition()
        at = (round(pcbnew.ToMM(p.x) - ox, 2), round(pcbnew.ToMM(p.y) - oy, 2))
        vis = _visible(frame(tb))
        done[what] = ("F" if layer == F else "B", size, ang, at, vis, text)
        ib = t.GetEffectiveTextShape().BBox()
        bi = (ib.GetX(), ib.GetY(), ib.GetRight(), ib.GetBottom())
        if what in part:                            # (as laid, the distances are measured again on the ink)
            gap = _dist(bi, part[what])
            o = min([(_dist(bi, jb), r2) for r2, jb in seen[layer].items() if r2 != what] + [(99.0, "-")])
            dist = "%7.2f  %-6s %6.2f" % (gap, o[1], o[0])
        else:
            dist = "%7s  %-6s %6s" % ("-", "-", "-")
        ls = text.split("\n")                       # (the block's row shows its first line; the summary has them all)
        rows.append("   %-6s %-38s %s %4.1f %4d  (%6.2f, %6.2f) %s   %s" % (
            what, ls[0] + (" (and %d more lines)" % (len(ls) - 1) if len(ls) > 1 else ""), done[what][0], size, ang,
            at[0], at[1], dist, "yes" if vis else "no"))

    # ---- the board's own block: on a map of each face, since it may go anywhere
    g = _mm(IDENT_STEP)
    x0, y0 = ob_.GetX(), ob_.GetY()
    nx, ny = int(-(-ob_.GetWidth() // g)), int(-(-ob_.GetHeight() // g))
    edge = _edge_cells(outline, x0, y0, nx, ny, g)
    maps, reach = {}, {}
    for layer in (F, B):
        maps[layer] = _Map((fields[layer], hard[layer], crt[layer], soft[layer]), edge, x0, y0, g)
        f = _Field()
        for r in NAMES:
            if r in part and face(r) == layer:
                f.add(_box_grow(part[r], NAME_NEAR))
        reach[layer] = _Map((f,), [[0] * nx for _ in range(ny)], x0, y0, g)
    a0, a1 = [int(round(a / IDENT_STEP)) for a in IDENT_AIR]
    if _rev_rc3():                                    # (the owner's request: a block on each face, his order of lines)
        for what, layer in (("board", F), ("board B", B)):
            done[what] = None
            m, mr = maps[layer], reach[layer]
            jtop = int((_mm(IDENT_TOP_Y + oy) - y0) // g) if layer == F else 0
            got = None
            for vi, lines in enumerate(IDENT_RC3):
                text = "\n".join(lines)
                cands = []
                for zi, size in enumerate(SIZES):
                    for ai, ang in enumerate((0, 90)):
                        rel, parts = _ident_block(board, lines, layer, size, ang)
                        w, h = rel[2] - rel[0], rel[3] - rel[1]
                        cw, ch = int(-(-w // g)), int(-(-h // g))
                        for j in range(max(a0, jtop), ny - ch - a0 + 1):
                            for i in range(a0, nx - cw - a0 + 1):
                                if not m.clear(i - a0, j - a0, i + cw + a0, j + ch + a0):
                                    continue
                                air = a0
                                while air < a1 and m.clear(i - air - 1, j - air - 1, i + cw + air + 1, j + ch + air + 1):
                                    air += 1
                                bx, by = x0 + i * g + (cw * g - w) // 2, y0 + j * g + (ch * g - h) // 2
                                bb = (bx, by, bx + w, by + h)
                                # top: nearest the SMA slot (the bottom); back: the larger text, more room, centred
                                key = (zi, a1 - air, not mr.clear(i, j, i + cw, j + ch),
                                       (ny - j - ch) if layer == F else abs(2 * i + cw - nx), ai if layer == F else 0, j)
                                cands.append((key, size, ang, bb, rel, parts))
                for key, size, ang, bb, rel, parts in sorted(cands, key=lambda c: c[0])[:400]:
                    if stands(layer, bb, ang) is None:
                        got = (text, size, ang, bb, rel, parts)
                        break
                if got:
                    break
            if got:
                # (Pod layout agent 20) the block's texts: the board's name the larger one, the rest below it (the
                # first line's side for a turned block); each laid where its own box lies in the block's box
                text, size, ang, bb, rel, parts = got
                for k, (ptext, psize, prel, pr) in enumerate(parts):
                    pb = (bb[0] + pr[0] - rel[0], bb[1] + pr[1] - rel[1], bb[0] + pr[2] - rel[0], bb[1] + pr[3] - rel[1])
                    lay(what if k == len(parts) - 1 else what + " name", ptext, layer, psize, ang, pb, prel)
            else:
                rows.append("   %-6s %-38s did not fit on the %s face" % (what, RELEASE_DATE, "F" if layer == F else "B"))
    best = []
    for drop in range(len(IDENT) - IDENT_MIN + 1) if not _rev_rc3() else ():
        text = "\n".join(IDENT[:len(IDENT) - drop])
        for layer in (F, B):
            m, mr = maps[layer], reach[layer]
            for zi, size in enumerate(SIZES):
                for ai, ang in enumerate((0, 90)):
                    t = _text(board, text, layer, size, ang)
                    rel = _box(t.GetBoundingBox())
                    w, h = rel[2] - rel[0], rel[3] - rel[1]
                    cw, ch = int(-(-w // g)), int(-(-h // g))
                    found = []
                    for j in range(a0, ny - ch - a0 + 1):
                        for i in range(a0, nx - cw - a0 + 1):
                            if not m.clear(i - a0, j - a0, i + cw + a0, j + ch + a0):
                                continue
                            air = a0
                            while air < a1 and m.clear(i - air - 1, j - air - 1, i + cw + air + 1, j + ch + air + 1):
                                air += 1
                            bx, by = x0 + i * g + (cw * g - w) // 2, y0 + j * g + (ch * g - h) // 2
                            b = (bx, by, bx + w, by + h)
                            key = (drop, zi, not _visible(frame(b)), ai, a1 - air, not mr.clear(i, j, i + cw, j + ch),
                                   abs(2 * i + cw - nx), j)
                            found.append((key, text, layer, size, ang, b, rel))
                    best += heapq.nsmallest(4, found, key=lambda c: c[0])
    if not _rev_rc3():
        done["board"] = None
    for key, text, layer, size, ang, b, rel in sorted(best, key=lambda c: c[0]):
        if stands(layer, b, ang) is None:           # (the map is the coarser test; this is the labels' own)
            lay("board", text, layer, size, ang, b, rel)
            break
    if done["board"] is None and not _rev_rc3():
        rows.append("   %-6s %-38s did not fit: no clear rectangle on either face for %d lines at %.1f mm with %.1f mm "
                    "round them" % ("board", " / ".join(IDENT[:IDENT_MIN]), IDENT_MIN, SIZES[-1], IDENT_AIR[0]))

    # ---- the parts' names: each beside its own part
    def edges(layer, win):
        """The x and the y edges of every obstacle in `win` on that face, and the board's (MARGIN_EDGE in): a name may
        stand flush against any of them, as a label may."""
        xs, ys, seen_ = {rim[0], rim[2]}, {rim[1], rim[3]}, set()
        c = int(_mm(CELL))
        for f in (hard[layer], crt[layer], soft[layer], fields[layer], laid[layer]):
            for cx in range(int(win[0] // c), int(win[2] // c) + 1):
                for cy in range(int(win[1] // c), int(win[3] // c) + 1):
                    for o in f.cells.get((cx, cy), ()):
                        if o not in seen_:
                            seen_.add(o)
                            xs.update((o[0], o[2]))
                            ys.update((o[1], o[3]))
        return xs, ys

    def spots(ref, text, layer):
        """Every box for `text` whose ink is within NAME_NEAR of its part, best first: [(key, size, angle, box, rel,
        its ink's box, its distance)]; and how many more had another named part too near (within NAME_TIGHT, or not
        LABEL_OWN further than its own)."""
        body = part[ref]
        res, nearer = [], 0
        for zi, size in enumerate(SIZES):
            for ai, ang in enumerate((0, 90)):
                t = _text(board, text, layer, size, ang)
                rel = _box(t.GetBoundingBox())
                w, h = rel[2] - rel[0], rel[3] - rel[1]
                ib = t.GetEffectiveTextShape().BBox()
                ink = (ib.GetX() - rel[0], ib.GetY() - rel[1], rel[2] - ib.GetRight(), rel[3] - ib.GetBottom())
                win = (body[0] - near - w, body[1] - near - h, body[2] + near + w, body[3] + near + h)
                ex, ey = edges(layer, win)
                nbr = [(r2, jb) for r2, jb in near_boxes[layer]
                       if r2 != ref and _dist(jb, win) < NAME_NEAR + LABEL_OWN + 0.1]
                xs = {body[0] - near - w + i * step for i in range(int((win[2] - win[0] - w) // step) + 1)}
                ys = {body[1] - near - h + j * step for j in range(int((win[3] - win[1] - h) // step) + 1)}
                xs |= {e for e in ex} | {e - w for e in ex}
                ys |= {e for e in ey} | {e - h for e in ey}
                if SILK_FIX:                    # (the ink flush with every obstacle edge, as KiCad's DRC measures it)
                    xs |= {e - ink[0] for e in ex} | {e - w + ink[2] for e in ex}
                    ys |= {e - ink[1] for e in ey} | {e - h + ink[3] for e in ey}
                xs = sorted(x for x in xs if win[0] <= x <= win[2] - w)
                ys = sorted(y for y in ys if win[1] <= y <= win[3] - h)
                for bx in xs:
                    dx = max(body[0] - bx - w, bx - body[2], 0)
                    if dx > near:
                        continue
                    dy = math.sqrt(near * near - dx * dx)
                    for by in ys[bisect.bisect_left(ys, body[1] - h - dy):bisect.bisect_right(ys, body[3] + dy)]:
                        b = (bx, by, bx + w, by + h)
                        bi = (bx + ink[0], by + ink[1], bx + w - ink[2], by + h - ink[3])
                        gap = _dist(bi, body)
                        if gap > NAME_NEAR:
                            continue
                        o = min([_dist(bi, jb) for r2, jb in nbr] + [99.0])
                        if o < max(gap + LABEL_OWN, NAME_TIGHT):
                            nearer += 1
                            continue
                        cd = math.hypot((b[0] + b[2] - body[0] - body[2]) / 2.0,
                                        (b[1] + b[3] - body[1] - body[3]) / 2.0)
                        # (o < NAME_NEAR: the spot is within another named part's reach too, which may need it, and
                        # a name there stands between two parts)
                        res.append(((0 if gap <= 1.0 else 1 if gap <= 2.0 else 2, o < NAME_NEAR, zi, ai,
                                     round(gap * 2) / 2.0, round(cd / step)), size, ang, b, rel, bi, gap))
        res.sort(key=lambda c: c[0])
        return res, nearer

    def within(f, b, reach):
        """The boxes of the field `f` in the cells within `reach` mm of the box `b`."""
        c, e, got = int(_mm(CELL)), _mm(reach), set()
        for cx in range(int((b[0] - e) // c), int((b[2] + e) // c) + 1):
            for cy in range(int((b[1] - e) // c), int((b[3] + e) // c) + 1):
                got.update(f.cells.get((cx, cy), ()))
        return got

    for ref, text in NAMES.items():
        done[ref] = None
        if ref not in fps:
            rows.append("   %-6s %-38s did not fit: %s is not on the board" % (ref, text, ref))
            continue
        layer = face(ref)
        mine = _box(fps[ref].Reference().GetBoundingBox())     # (its own reference may stand between: "TP407 PPS")
        cands, nearer = spots(ref, text, layer)
        why = {"too near another named part": nearer} if nearer else {}
        for key, size, ang, b, rel, bi, gap in cands:
            r = stands(layer, bi if SILK_FIX else b, ang)   # (SILK_FIX: the ink, KiCad's DRC's measure)
            if r is None and gap > NAME_TIGHT:
                if any(_dist(bi, o) < gap for r2, o in bodies[layer] if r2 != ref):
                    r = "nearer another part"
                elif any(_dist(bi, o) < gap for f in (words[layer],) + ((texts[layer],) if texts else ())
                         for o in within(f, bi, gap) if o != mine):
                    r = "nearer another word"
            if r is None:
                lay(ref, text, layer, size, ang, b, rel)
                break
            why[r] = why.get(r, 0) + 1
        if done[ref] is None and SILK_FIX:   # ("A label that will not fit goes to F.Fab, not on top of something")
            fab = pcbnew.B_Fab if layer == B else pcbnew.F_Fab
            t = _text(board, text, fab, SIZES[-1], 0)
            t.SetLayer(fab)
            t.SetMirrored(fab == pcbnew.B_Fab)
            t.SetPosition(pcbnew.VECTOR2I(int((part[ref][0] + part[ref][2]) // 2), int((part[ref][1] + part[ref][3]) // 2)))
            board.Add(t)
        if done[ref] is None:
            rows.append("   %-6s %-38s did not fit: of %d spots within %.1f mm on the %s face, %s" % (
                ref, text, len(cands) + nearer, NAME_NEAR, "F" if layer == F else "B",
                ", ".join("%d %s%s" % (n, "" if "near" in r else "on ", r)
                          for r, n in sorted(why.items(), key=lambda x: -x[1]))))
    out("silk: the board's block and the parts' names (each name's ink's distance, edge to edge, to its own part's "
        "pads and courtyard, and to the nearest other named or labelled part's):")
    out("   %-6s %-38s %s %4s %4s  %-16s %7s  %-13s   %s" % ("what", "text", "f", "mm", "deg", "at, board mm", "own mm",
                                                              "nearest other", "cover shows it"))
    for r in rows:
        out(r)
    got = [r for r in NAMES if done[r]]
    if _rev_rc3():
        out("silk: the identity blocks: %s; %d of %d names laid (%d where the cover leaves the board in view)" % (
            "; ".join("%s %s" % (w, ("on %s, %.1f mm, %d deg: %s" % (done[w][0], done[w][1], done[w][2],
                                                                     " / ".join(([done[w + " name"][5] + " (%.1f mm)" % done[w + " name"][1]]
                                                                                 if done.get(w + " name") else []) +
                                                                                done[w][5].split("\n"))))
                                 if done.get(w) else "NOT LAID") for w in ("board", "board B")),
            len(got), len(NAMES), sum(1 for r in got if done[r][4])))
        missed = [r for r in NAMES if not done[r]]
        if missed:
            out("silk: NO ROOM FOR THE NAME OF %s%s" % (", ".join("%s %r" % (r, NAMES[r]) for r in missed),
                                                       " (on the fab layer instead)" if SILK_FIX else ""))
        return done
    lines = len(done["board"][5].split("\n")) if done["board"] else 0
    out("silk: the board's block %s; %d of %d names laid (%d where the cover leaves the board in view)"
        % ("laid, %d of its %d lines, on the %s face (%s)" % (lines, len(IDENT), done["board"][0],
                                                              " / ".join(IDENT[:lines])) if lines else "NOT LAID",
           len(got), len(NAMES), sum(1 for r in got if done[r][4])))
    missed = [r for r in NAMES if not done[r]]
    if missed:
        out("silk: NO ROOM FOR THE NAME OF %s" % ", ".join("%s %r" % (r, NAMES[r]) for r in missed))
    return done


def _is_hole(fp):
    """A mounting hole (its library's MountingHole_*): no reference printed (SILK_FIX)."""
    return "MountingHole" in str(fp.GetFPID().GetLibItemName())


def _part_boxes(board):
    """(SILK_FIX) each footprint's box as the release audit measures a reference's owner: its body (no texts) and its
    pads, {ref: box}, and an index of them by face and CELL, {flipped: {cell: [(box, ref)]}}."""
    boxes, index, c = {}, {False: {}, True: {}}, int(_mm(CELL))
    for fp in board.GetFootprints():
        bb = fp.GetBoundingBox(False)
        b = _box(bb)
        for p in fp.Pads():
            q = _box(p.GetBoundingBox())
            b = (min(b[0], q[0]), min(b[1], q[1]), max(b[2], q[2]), max(b[3], q[3]))
        r = fp.GetReference()
        boxes[r] = b
        for cx in range(int(b[0] // c), int(b[2] // c) + 1):
            for cy in range(int(b[1] // c), int(b[3] // c) + 1):
                index[fp.IsFlipped()].setdefault((cx, cy), []).append((b, r))
    return boxes, index


def _owned(box, ref, flipped, boxes, index):
    """(SILK_FIX) how much nearer the text box `box` (IU) is to the nearest other part on its face than to its own part,
    mm (<= 0: its own part is the nearest)."""
    own = _dist(box, boxes[ref])
    c, e = int(_mm(CELL)), _mm(own + 0.01)
    near = 99.0
    seen_ = set()
    for cx in range(int((box[0] - e) // c), int((box[2] + e) // c) + 1):
        for cy in range(int((box[1] - e) // c), int((box[3] + e) // c) + 1):
            for b, r in index[flipped].get((cx, cy), ()):
                if r != ref and r not in seen_:
                    seen_.add(r)
                    near = min(near, _dist(box, b))
    return own - near


PIN_STRIP = (("F9PA_", "F9PB_", "F9P_"), ("_C", "_IN", "_J"))   # a net's owner and level, left off a pin's word
# (2026-12-25) TELEM's nets are named by pin number at the jack: the flight controller's own words, as on the pod (docs/HARNESS.md: a 1:1 cable)
PIN_AS = {"TELEM_P2": "FC TX", "TELEM_P3": "FC RX", "TELEM_P4": "FC CTS", "TELEM_P5": "FC RTS"}


def _pin_word(net):
    """A pin's label from the net on it (CLAUDE_PCB.md: "Take each choice's text from the net on that pin"): its last
    element without the GNSS port's owner (the connector's name says it) or the level shifter's _C and _IN, spaces for
    underscores; a pin on no net is NC.  The flight controller's UART keeps its owner: "FC TX" is the line the
    flight controller sends on (docs/HARNESS.md: a 1:1 cable, its pin 2 its TX), never this board's TX."""
    s = net.split("/")[-1]
    if not s or s.startswith("unconnected-"):
        return "NC"
    if s in PIN_AS:
        return PIN_AS[s]
    for p in PIN_STRIP[0]:
        if s.startswith(p):
            s = s[len(p):]
            break
    for p in PIN_STRIP[1]:
        if s.endswith(p):
            s = s[:-len(p)]
            break
    return s.replace("_", " ")


def _drop_pins(board):
    """(SILK_FIX) the pin labels an earlier run laid: a silk or fab text, on the board, whose text is a pin word of a
    PIN_LABELS connector and which stands within PIN_REACH + 8 mm of it."""
    fps = {fp.GetReference(): fp for fp in board.GetFootprints()}
    near = []
    for ref in PIN_LABELS:
        if ref in fps:
            words = {_pin_word(p.GetNetname()) for p in fps[ref].Pads()}
            near.append((words, _box(fps[ref].GetBoundingBox(False), PIN_REACH + 8.0)))
    n = 0
    for d in list(board.GetDrawings()):
        if d.Type() == pcbnew.PCB_TEXT_T and d.GetLayer() in (pcbnew.F_SilkS, pcbnew.B_SilkS, pcbnew.F_Fab,
                                                              pcbnew.B_Fab):
            t = d.Cast() if hasattr(d, "Cast") else d
            p = t.GetPosition()
            if any(t.GetText() in w and b[0] <= p.x <= b[2] and b[1] <= p.y <= b[3] for w, b in near):
                board.Remove(d)
                _KEEP.append(d)
                n += 1
    return n


def place_pins(board, fields, outline, out=print):
    """(SILK_FIX) each pin of PIN_LABELS' connectors labelled next to itself (CLAUDE_PCB.md section 6, "Header pins" and
    the screw terminals: "Centre each label under its pin, in the strip just outside the terminal's outline"; "Rotate
    the labels with the header"; "A label that will not fit goes to F.Fab, not on top of something").  A connector's
    labels go one way, all of them: the way is the first of
      - "pad side": on its own face, past its pads' ends, the near ends of the labels in a line up to PIN_REACH out;
      - "cable side": on its own face, past its body on the side the cable comes in, the same;
      - "far face": on the other face, behind the pins (a label's centre within 3 mm of its pin along the pin's axis);
    at 1.0 mm, then the rules' 0.8, where every label is clear of bare copper, every other part's body, other silk and
    the edge, each centred on its pin, turned to run along it.  A connector with no way has them on its own face's fab
    layer at the pad side, and is reported."""
    F, B = pcbnew.F_SilkS, pcbnew.B_SilkS
    crt, own = _courtyards(board)
    hard, soft = _label_obstacles(board)
    fps = {fp.GetReference(): fp for fp in board.GetFootprints()}

    def clear(layer, b, skip):
        if not (hard[layer].free(b) and soft[layer].free(b) and fields[layer].free(b) and _inside_all(outline, b)):
            return False
        c = int(_mm(CELL))
        for cx in range(int(b[0] // c), int(b[2] // c) + 1):
            for cy in range(int(b[1] // c), int(b[3] // c) + 1):
                for o in crt[layer].cells.get((cx, cy), ()):
                    if o != skip and _hit(b, o):
                        return False
        return True

    rows = []
    for ref in PIN_LABELS:
        if ref not in fps:
            rows.append("   %-6s not on the board" % ref)
            continue
        fp = fps[ref]
        pins = [p for p in fp.Pads() if p.GetNumber() and p.GetNumber()[0].isdigit()]
        if len(pins) < 2:
            continue
        mine = B if fp.IsFlipped() else F
        other = F if mine == B else B
        xs = [p.GetPosition().x for p in pins]
        ys = [p.GetPosition().y for p in pins]
        along_x = max(xs) - min(xs) > max(ys) - min(ys)          # the pins in a row along x: their labels run along y
        ax = 1 if along_x else 0                                  # the box coordinate the labels run along (y: 1)
        body = own[ref]
        bc = (body[ax] + body[ax + 2]) / 2.0
        pc = sum(ys if along_x else xs) / float(len(pins))
        sgn = 1 if pc > bc else -1                                # the pads' side of the body
        pb = [_box(p.GetBoundingBox()) for p in pins]
        pad_end = max(b[ax + 2] for b in pb) if sgn > 0 else min(b[ax] for b in pb)
        fb = _box(fp.GetBoundingBox(False))
        body_end = fb[ax] if sgn > 0 else fb[ax + 2]              # the body's far edge, the cable's side
        ang = 90 if along_x else 0
        words = [(p, _pin_word(p.GetNetname())) for p in sorted(pins, key=lambda p: int(p.GetNumber())
                                                                    if p.GetNumber().isdigit() else 0)]

        def boxes(layer, size, start, s, centre=False):
            """Each pin's label box with its near end at `start` (IU along the pins' axis), going the way `s`; or its
            centre there (centre=True)."""
            res = []
            for p, w in words:                  # (the ink's box: a 0.8 mm text's box is 1.46 mm tall, over the pitch)
                t = _text(board, w, layer, size, ang)
                ib = t.GetEffectiveTextShape().BBox()
                ln = ib.GetHeight() if along_x else ib.GetWidth()
                c0 = start if centre else start + s * ln / 2.0
                q = p.GetPosition()
                if along_x:
                    t.SetPosition(pcbnew.VECTOR2I(int(q.x), int(c0)))
                else:
                    t.SetPosition(pcbnew.VECTOR2I(int(c0), int(q.y)))
                ib = t.GetEffectiveTextShape().BBox()          # (the strokes' width included: 0.8 + 0.15)
                res.append((t, (ib.GetX(), ib.GetY(), ib.GetRight(), ib.GetBottom())))
            return res

        def apart(bs):
            return all(not _hit(_box_grow(a[1], MARGIN), b[1]) for i, a in enumerate(bs) for b in bs[i + 1:])

        got = None
        step = _mm(0.1)
        for way, layer, base, s, centred in (("pad side", mine, pad_end, sgn, False),
                                             ("cable side", mine, body_end, -sgn, False),
                                             ("far face", other, (pc if along_x else pc), sgn, True)) + FARPAD_WAY(other, pad_end, sgn):
            for size in SIZES:
                if way == "far face":
                    offs = sorted(range(-12, 13), key=lambda k: (abs(k), -k))
                    starts = [base + k * _mm(0.25) for k in offs]
                else:
                    starts = [base + s * (_mm(MARGIN) + k * step) for k in range(int(PIN_REACH / 0.1) + 1)]
                for st in starts:
                    bs = boxes(layer, size, st, s, centred)
                    if apart(bs) and all(clear(layer, b, own[ref] if layer == mine else None) for _, b in bs):
                        got = (way, layer, size, bs)
                        break
                if got:
                    break
            if got:
                break
        if got:
            way, layer, size, bs = got
        else:
            way, layer, size = "FAB (no room)", pcbnew.B_Fab if mine == B else pcbnew.F_Fab, SIZES[-1]
            bs = boxes(layer, size, pad_end + sgn * _mm(MARGIN), sgn)
        for t, b in bs:
            t.SetLayer(layer)
            t.SetMirrored(layer in (pcbnew.B_SilkS, pcbnew.B_Fab))
            board.Add(t)
            if layer in fields:
                fields[layer].add(_box_grow(b, MARGIN))
                e = _mm(NAME_GAP)                   # (and a space's width clear along its line: "GND D901" read as one)
                fields[layer].add((b[0], b[1] - e, b[2], b[3] + e) if along_x else (b[0] - e, b[1], b[2] + e, b[3]))
        rows.append("   %-6s %-12s %-14s %.1f mm  %s" % (ref, way, pcbnew.LayerName(layer) if hasattr(pcbnew, "LayerName")
                                                         else layer, size,
                                                         " ".join("%s:%s" % (p.GetNumber(), w) for p, w in words)))
    out("silk: the connectors' pin labels (way, layer, height, pin:label):")
    for r in rows:
        out(r)


def tidy_silk(board, out=print):
    _drop_labels(board)
    _drop_names(board)
    if SILK_FIX:
        _drop_pins(board)
    outline = pcbnew.SHAPE_POLY_SET()
    board.GetBoardPolygonOutlines(outline, True)
    silk = {pcbnew.F_SilkS: pcbnew.F_Mask, pcbnew.B_SilkS: pcbnew.B_Mask}
    if SILK_FIX:                                    # the printable width first: everything below goes round the result
        widened = {}
        items = [it for fp in board.GetFootprints() for it in fp.GraphicalItems()] + list(board.GetDrawings())
        for it in items:
            if it.GetLayer() in silk and isinstance(it, pcbnew.PCB_SHAPE) and 0 < it.GetWidth() < _mm(LINE_MIN) - 1:
                w = round(pcbnew.ToMM(it.GetWidth()), 3)
                widened[w] = widened.get(w, 0) + 1
                it.SetWidth(_mm(LINE_MIN))
        out("silk: silk lines widened to %.2f mm: %s" % (LINE_MIN, ", ".join(
            "%d from %.3f" % (n, w) for w, n in sorted(widened.items())) or "none"))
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
                if it.GetLayer() == layer and not isinstance(it, pcbnew.PCB_TEXT):
                    f.add(_box(it.GetBoundingBox(), MARGIN))
        for d in board.GetDrawings():
            if d.GetLayer() in (layer, mask):
                f.add(_box(d.GetBoundingBox(), MARGIN))
    place_labels(board, fields, outline, out)       # the connector labels first: the references go round them
    # then the board's block and the parts' names (2026-12-01, the audit against CLAUDE_PCB.md), before the references,
    # which go round them too: a pad's net name is worth more than "TP408", an LED's more than "D402".  Everything above
    # this line is as it was (_drop_names() takes off nothing on a board without them), so the labels land where they
    # did.  The references below now find these texts in `fields`: A BEHAVIOUR CHANGE FOR THE NEXT FULL BUILD, not yet
    # seen in one.  Tried on a copy of RC2.1 (this function alone, in memory; gen/board.py not run): the 16 labels to
    # the nanometre where the old code lays them, the block and all 23 names laid, 367 references printed against 385
    # (19 give way, J902's among them: "F9P B" stands where it stood; one gains a spot; 16 move).  RC2.1 itself got
    # its names from tools/podfix/silk_names.py, which moves no reference and so found room for only 17 of the 23
    if SILK_FIX:                                    # the pins' labels before the names: they stand at the pins
        place_pins(board, fields, outline, out)
    place_rows(board, fields, outline, out)
    place_names(board, fields, outline, out)
    fps = sorted(board.GetFootprints(), key=lambda fp: (not KEEP(fp.GetReference()), fp.GetReference()))
    placed = hidden = kept_miss = 0
    holes = not_own = slack = 0
    if SILK_FIX:
        pboxes, pindex = _part_boxes(board)
    for fp in fps:
        ref = fp.GetReference()
        t = fp.Reference()
        layer = pcbnew.B_SilkS if fp.IsFlipped() else pcbnew.F_SilkS
        t.SetLayer(layer)
        if SILK_FIX and _is_hole(fp):
            t.SetVisible(False)
            holes += 1
            continue
        if not t.IsVisible() and not KEEP(ref):
            pass                                      # hidden earlier (a run of this step before): tried again below
        f = fields[layer]
        body = fp.GetBoundingBox(False)
        cx, cy = body.Centre().x, body.Centre().y
        hw, hh = body.GetWidth() / 2.0, body.GetHeight() / 2.0
        home = t.GetPosition()
        spots = []
        rings = (0.25, 0.7, 1.3, 2.0, 3.0) if KEEP(ref) else (0.25, 0.7)
        if SILK_FIX:
            rings = (0.1, 0.25, 0.45, 0.7, 1.0, 1.3, 2.0, 3.0) if KEEP(ref) else (0.1, 0.25, 0.45, 0.7)
        best = None
        fallback = None                               # (SILK_FIX) the first free spot within REF_SLACK of owned
        refused = False                               # (SILK_FIX) a free spot turned down as another part's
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
                cand += [(cx, cy - hh - g - th), (cx, cy + hh + g + th), (cx - hw - g - tw, cy), (cx + hw + g + tw, cy)]
                if SILK_FIX:                          # flush with the part's ends, above and below, and either side
                    x0, x1, y0, y1 = cx - hw + tw, cx + hw - tw, cy - hh + th, cy + hh - th
                    cand += [(x0, cy - hh - g - th), (x1, cy - hh - g - th), (x0, cy + hh + g + th),
                             (x1, cy + hh + g + th), (cx - hw - g - tw, y0), (cx - hw - g - tw, y1),
                             (cx + hw + g + tw, y0), (cx + hw + g + tw, y1)]
                cand += [(cx - hw - g - tw, cy - hh - g - th), (cx + hw + g + tw, cy - hh - g - th),
                         (cx - hw - g - tw, cy + hh + g + th), (cx + hw + g + tw, cy + hh + g + th)]
            for x, y in cand:
                t.SetPosition(pcbnew.VECTOR2I(int(x), int(y)))
                box = _box(t.GetBoundingBox())
                if f.free(box) and _inside(outline, box):
                    if SILK_FIX:
                        d = _owned(box, ref, fp.IsFlipped(), pboxes, pindex)
                        if d > REF_OWN_TOL:           # another part nearer than its own (the audit's 0.1 mm)
                            if d < REF_SLACK and fallback is None:
                                fallback = (size, int(x), int(y), box)
                            refused = True
                            continue
                    best = (size, int(x), int(y), box)
                    break
            if best:
                break
        if SILK_FIX and not best and fallback:
            best = fallback
            slack += 1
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
            not_own += 1 if refused else 0
            if KEEP(ref):
                kept_miss += 1
                out("   silk: no %s for %s's reference: hidden" % ("spot of its own" if refused else "room", ref))
    out("silk: %d references placed, %d hidden (no room clear of pads and other silk), %d footprint silk items "
        "off the board trimmed" % (placed, hidden, trimmed))
    if SILK_FIX:
        out("silk: (SILK_FIX) of the hidden, %d had room only nearer another part than their own; %d placed within "
            "%.1f mm of owned (no spot owned outright); %d mounting holes' references hidden" % (
                not_own, slack, REF_SLACK, holes))
    return placed, hidden, trimmed
