#!/usr/bin/env python3
"""board_frame.py - where a board sits on KiCad's page: the one place that knows (2026-12-01).

A point on a board has three sets of coordinates, all in mm, x right, y down:

  board    from the board's own (0, 0) (gen/outline.py; on the pod the outline's top-left corner).  The generator,
           the placement plan, tools/podfix's tables, mech/ and the docs' "board mm" use it.
  design   the page as it was while both DroneChirp boards were laid out and simulated: the outline's top-left corner
           at DESIGN_CORNER (25, 25).  Every tool that reads a routed board reads it in this frame, wherever the
           file's board sits, so sim/'s windows, ports and reports (and the docs that quote them) keep their numbers.
  page     KiCad's own: what the editor shows, what the .kicad_pcb stores and what DRC reports.

    page = design + shift(file) = board + gen/board_info.ORIGIN (for a board gen/board.py makes today)

Nothing here assumes where a file's board is: the file is asked (its Edge.Cuts outline, its drill/place origin).  So a
board from before a move and the same board after it give a tool the same numbers, to the bit.  How each kind of tool
reads a board:

  its text (tools/sexp.py)   parse(path): the tree with every page position moved into the design frame
                             (sim/extract_rf.load, sim/em_region, sim/em_lib/board_geom, tools/launch_check)
  with pcbnew                load(path) and save(board, path): a fresh load of a design-frame copy, saved back on
                             the file's own page (tools/podfix, sim/pi/extract.py)
  the generator's modules    place by gen/board_info.ORIGIN, so the file must sit there: need_generator_frame()
                             (gen/board.py --rework and --refill, tools/podfix/postfix.py and join_pass.py)
  a position to print        origin(path, BI): page - origin = board mm (tools/pcb_check.py, tools/readme_figures.py)

tools/translate_board.py is what moves a board, and proves that it did nothing else.

    python3 tools/board_frame.py BOARD.kicad_pcb ...     print each file's corner, shift, drill/place origin and paper
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

DESIGN_CORNER = (25.0, 25.0)        # the design frame: the outline's top-left corner, on both boards, until 2026-12-01

# KiCad's page sizes, mm, as it names them (landscape; "portrait" swaps them)
PAPER = {"A5": (210.0, 148.0), "A4": (297.0, 210.0), "A3": (420.0, 297.0), "A2": (594.0, 420.0), "A1": (841.0, 594.0),
         "A0": (1189.0, 841.0), "A": (279.4, 215.9), "B": (431.8, 279.4), "C": (558.8, 431.8), "D": (863.6, 558.8),
         "E": (1117.6, 863.6), "USLetter": (279.4, 215.9), "USLegal": (355.6, 215.9), "USLedger": (431.8, 279.4)}
# KiCad's default drawing sheet (no page_layout_descr_file in the project): 10 mm margins, the frame's two lines at the
# margin and 2 mm inside it (the grid letters between them), and the title block's box in the bottom-right corner,
# from 110 mm left and 34 mm up of the margin's corner to 2 mm inside it
MARGIN, FRAME_IN, TB_W, TB_H = 10.0, 2.0, 110.0, 34.0

# Which nodes of a .kicad_pcb hold a page position (x and y its first two values): every COORD node of a top-level item
# (a track, via, zone and its fill, drawing, text, dimension); a footprint's own (at ...) and the points of a rule area
# drawn inside a footprint (KiCad stores those in page coordinates); the two origins in (setup ...).  Everything else
# inside a footprint is stored relative to it.  tools/translate_board.py --verify holds a move to the same rule.
COORD = ("at", "start", "end", "mid", "center", "xy")
ORIGINS = ("aux_axis_origin", "grid_origin")

_ITEM = re.compile(r'\n\t\((gr_line|gr_rect|gr_arc|gr_poly|gr_circle|gr_curve)\b(.*?)\n\t\)', re.S)
_NUM2 = r'([-\d.]+) ([-\d.]+)'


def _head(path, n=20000):
    with open(path, encoding="utf-8") as fh:
        return fh.read(n)


def outline_box_of_text(text):
    """(x0, y0, x1, y1) on the page over the straight Edge.Cuts edges' ends (top-level gr_line and gr_rect; arcs only
    round corners off, so they never reach further).  None with no outline."""
    xs, ys = _edge_ends(text)
    return (min(xs), min(ys), max(xs), max(ys)) if xs else None


def corner_of_text(text):
    """The outline's top-left corner on the page.  None with no outline."""
    b = outline_box_of_text(text)
    return b[:2] if b else None


def _edge_ends(text):
    xs, ys = [], []
    for m in _ITEM.finditer(text):
        if m.group(1) not in ("gr_line", "gr_rect") or '(layer "Edge.Cuts")' not in m.group(2):
            continue
        for key in ("start", "end"):
            q = re.search(r'\(%s %s\)' % (key, _NUM2), m.group(2))
            if q:
                xs.append(float(q.group(1)))
                ys.append(float(q.group(2)))
    return xs, ys


def outline_box(path):
    """outline_box_of_text() of a .kicad_pcb file."""
    with open(path, encoding="utf-8") as fh:
        b = outline_box_of_text(fh.read())
    if b is None:
        raise SystemExit("board_frame: %s has no Edge.Cuts outline" % path)
    return b


def corner(path):
    """corner_of_text() of a .kicad_pcb file."""
    with open(path, encoding="utf-8") as fh:
        c = corner_of_text(fh.read())
    if c is None:
        raise SystemExit("board_frame: %s has no Edge.Cuts outline" % path)
    return c


def _num(tok):
    if not isinstance(tok, tuple) or tok[0] != "atom":
        return False
    try:
        float(tok[1])
        return True
    except ValueError:
        return False


def _deep(node):
    todo = [node]
    while todo:
        n = todo.pop()
        for c in n:
            if isinstance(c, list) and c and isinstance(c[0], tuple):
                if c[0][1] in COORD and len(c) >= 3 and _num(c[1]) and _num(c[2]):
                    yield c
                else:
                    todo.append(c)


def page_nodes(root):
    """Every node of a parsed .kicad_pcb (tools/sexp.py) that holds a page position, by the rule above."""
    for top in root:
        if not (isinstance(top, list) and top and isinstance(top[0], tuple)):
            continue
        h = top[0][1]
        if h == "footprint":
            for c in top:
                if isinstance(c, list) and c and isinstance(c[0], tuple):
                    if c[0][1] == "at":
                        yield c
                    elif c[0][1] == "zone":
                        yield from _deep(c)
        elif h == "setup":
            for c in top:
                if isinstance(c, list) and c and isinstance(c[0], tuple) and c[0][1] in ORIGINS:
                    yield c
        else:
            yield from _deep(top)


def corner_of_tree(root):
    """corner_of_text()'s rule on a parsed file."""
    xs, ys = [], []
    for g in root:
        if not (isinstance(g, list) and g and isinstance(g[0], tuple) and g[0][1] in ("gr_line", "gr_rect")):
            continue
        if not any(isinstance(c, list) and len(c) > 1 and c[0][1] == "layer" and c[1][1] == "Edge.Cuts" for c in g):
            continue
        for c in g:
            if isinstance(c, list) and c and c[0][1] in ("start", "end"):
                xs.append(float(c[1][1]))
                ys.append(float(c[2][1]))
    return (min(xs), min(ys)) if xs else None


def parse(path):
    """(root, shift): the .kicad_pcb parsed with tools/sexp.py, every page position in it moved into the design frame,
    and the file's page - design.  A board whose outline corner is at DESIGN_CORNER comes back untouched; one that
    tools/translate_board.py has moved comes back with the very numbers it had before the move (each position less
    the shift, rounded to the file's 1e-6 mm, so the floats are the ones the old text parsed to).  Every tool that
    reads a board's text for its geometry reads it through here (sim/extract_rf.py, sim/em_region.py,
    tools/launch_check.py, ...), so none of them knows where the board sits on its page."""
    from sexp import parse as _parse
    with open(path, encoding="utf-8") as fh:
        root = _parse(fh.read())[0]
    c = corner_of_tree(root)
    s = shift_of(c) if c else (0.0, 0.0)
    if s != (0.0, 0.0):
        for n in page_nodes(root):
            n[1] = ("atom", repr(round(float(n[1][1]) - s[0], 6)))
            n[2] = ("atom", repr(round(float(n[2][1]) - s[1], 6)))
    return root, s


# ---------------------------------------------------------------------------------------------------------------------
# for the tools that open a board with pcbnew (KiCad's Python)
# ---------------------------------------------------------------------------------------------------------------------
def _move(board, dx, dy):
    import pcbnew
    v = pcbnew.VECTOR2I(pcbnew.FromMM(dx), pcbnew.FromMM(dy))
    board.Move(v)
    ds = board.GetDesignSettings()
    for get, put in ((ds.GetAuxOrigin, ds.SetAuxOrigin), (ds.GetGridOrigin, ds.SetGridOrigin)):
        o = get()
        put(pcbnew.VECTOR2I(o.x + v.x, o.y + v.y))


def _scratch(path):
    """A scratch directory with the board's own rules in it (its .kicad_pro and .kicad_dru under the board's name: a
    refill needs them), removed when the tool ends."""
    import atexit
    import shutil
    import tempfile
    d = tempfile.mkdtemp(prefix="design_frame_")
    atexit.register(shutil.rmtree, d, True)
    stem = os.path.splitext(path)[0]
    for ext in (".kicad_pro", ".kicad_dru"):
        if os.path.exists(stem + ext):
            shutil.copyfile(stem + ext, os.path.join(d, os.path.basename(stem) + ext))
    return d


def load(path):
    """pcbnew.LoadBoard(path) in the design frame.  A board that sits there already (one never moved) is loaded as it
    is.  One that tools/translate_board.py moved is first written, moved back by the same whole number of nanometres,
    to a scratch file, and THAT file is loaded: its text is the board's from before the move (but for the page and the
    title block), so pcbnew builds from it exactly the board it built then, and a tool does on it exactly what it did
    then, fills included.  (Moving the loaded board in memory is not enough: pcbnew's connectivity is built at load, and
    a refill after an in-memory move connected vias to other layers' fills than a fresh load does; 2026-12-01.)
    The file itself is untouched.  A tool that saves the board saves it with save(), which puts it back on its page."""
    import pcbnew
    s = shift(path)
    if s == (0.0, 0.0):
        board = pcbnew.LoadBoard(path)
    else:
        d = _scratch(path)
        moved = pcbnew.LoadBoard(path)
        _move(moved, -s[0], -s[1])
        copy = os.path.join(d, os.path.basename(path))
        pcbnew.SaveBoard(copy, moved, True)             # (True: the board alone, no project files)
        board = pcbnew.LoadBoard(copy)
    board.page_shift, board.page_file = s, os.path.abspath(path)
    return board


def save(board, path):
    """Save a board that load() opened, on the page its file came from.  In memory it stays in the design frame."""
    import shutil
    import pcbnew
    s = board.page_shift
    if s == (0.0, 0.0):
        board.Save(path)
        return
    d = _scratch(board.page_file)
    mid = os.path.join(d, os.path.basename(path))
    stem = os.path.splitext(board.page_file)[0]
    for ext in (".kicad_pro", ".kicad_dru"):            # under the saved file's own name too
        if os.path.exists(stem + ext):
            shutil.copyfile(stem + ext, os.path.splitext(mid)[0] + ext)
    pcbnew.SaveBoard(mid, board, True)
    back = pcbnew.LoadBoard(mid)
    _move(back, s[0], s[1])
    os.makedirs(os.path.join(d, "out"))
    out = os.path.join(d, "out", os.path.basename(path))
    pcbnew.SaveBoard(out, back, True)
    shutil.copyfile(out, path)


def shift_of(c):
    """page - design, for a board whose outline corner is at c on its page."""
    return (round(c[0] - DESIGN_CORNER[0], 6), round(c[1] - DESIGN_CORNER[1], 6))


def shift(path):
    """page - design for this file: add it to a design-frame point to find it in KiCad."""
    return shift_of(corner(path))


def aux(path):
    """The file's drill/place origin (setup's aux_axis_origin): where the Gerbers', the drill files' and the placement
    list's (0, 0) is, since mfg/make_release.py exports all three from it.  (0, 0) when the file sets none."""
    m = re.search(r'\(aux_axis_origin %s\)' % _NUM2, _head(path))
    return (float(m.group(1)), float(m.group(2))) if m else (0.0, 0.0)


def off_generator(path, BI):
    """How far the file's board is from where the generator (gen/board_info: ORIGIN, BOARD_H) puts its own: (dx, dy),
    (0, 0) when it is there.  gen/board.py setup() puts the drill/place origin at the board's (0, BOARD_H), so the
    file's origin is compared with ORIGIN + (0, BOARD_H).  The generator's own modules (gen/stitch.py, gen/silk.py,
    gen/drcfix.py) turn page into board coordinates with ORIGIN, so a tool that runs them on a file checks this first."""
    a = aux(path)
    return (round(a[0] - BI.ORIGIN[0], 6), round(a[1] - (BI.ORIGIN[1] + BI.BOARD_H), 6))


def origin(path, BI):
    """Where this file's board (0, 0) is on its page: BI.ORIGIN for a board the generator makes today, and the same
    point of the board for any other file (its drill/place origin less (0, BOARD_H)).  page - origin = board mm."""
    a = aux(path)
    return (a[0], round(a[1] - BI.BOARD_H, 6))


def need_generator_frame(path, BI, who="board_frame"):
    d = off_generator(path, BI)
    if d != (0.0, 0.0):
        raise SystemExit("%s: %s sits (%+g, %+g) mm from where gen/board_info.ORIGIN puts the board: move it first "
                         "(tools/translate_board.py IN OUT --sheet), or run this from the tree whose gen/ made it"
                         % ((who, os.path.basename(path)) + d))


def paper(path):
    """(name, portrait, width, height) of the file's page; a "User" page gives its own size."""
    m = re.search(r'\(paper "([^"]+)"((?: [-\d.]+){2})?( portrait)?\)', _head(path))
    if not m:
        return ("A4", False) + PAPER["A4"]
    if m.group(2):
        w, h = (float(v) for v in m.group(2).split())
    else:
        w, h = PAPER[m.group(1)]
    if m.group(3):
        w, h = h, w
    return (m.group(1), bool(m.group(3)), w, h)


def sheet_boxes(w, h):
    """The default drawing sheet on a w x h page: (frame, title block), each (x0, y0, x1, y1).  A board must lie inside
    the frame's inner line and off the title block."""
    f = MARGIN + FRAME_IN
    return (f, f, w - f, h - f), (w - MARGIN - TB_W, h - MARGIN - TB_H, w - f, h - f)


# The sheet that hugs a board (the owner, 2026-12-01: "make the sheet of the PCB the correct size"): a User page just
# large enough for the drawing with the title block below it, by one rule for both DroneChirp boards.
HUG_AIR, HUG_GAP, HUG_GRID = 2.0, 3.0, 5.0      # mm: air round the drawing; drawing to title block; the page's step


def hug_sheet(w, h, left, top):
    """(W, H, cx, cy): the page that hugs a board whose whole drawing is w x h mm and reaches `left` mm left of and
    `top` mm above its outline's top-left corner, and where that corner goes on it.
    - W = the wider of the drawing and the title block, + the frame at each side + HUG_AIR each side; the drawing
      centred across it.
    - H = the frame + HUG_AIR + the drawing + HUG_GAP + the title block + the frame: the title block below the board.
    - W and H are rounded up to whole HUG_GRID (5 mm); the outline's corner lands on a whole millimetre."""
    import math
    f = MARGIN + FRAME_IN
    tbw, tbh = TB_W - FRAME_IN, TB_H - FRAME_IN
    up = lambda v: math.ceil(round(v / HUG_GRID, 9)) * HUG_GRID
    W = up(max(w, tbw) + 2 * f + 2 * HUG_AIR)
    H = up(f + HUG_AIR + h + HUG_GAP + tbh + f)
    cx = float(round((W - w) / 2 + left))
    cy = float(math.ceil(round(f + HUG_AIR + top, 9)))
    while cy - top + h > H - f - tbh - HUG_GAP + 1e-9:      # the corner's rounding used up the gap: one more step
        H += HUG_GRID
    return W, H, cx, cy


def hugs(extent, w, h):
    """Does a drawing (x0, y0, x1, y1 on the page) sit on a w x h page as hug_sheet() would put it?"""
    c = (extent[0], extent[1])
    W, H, cx, cy = hug_sheet(extent[2] - extent[0], extent[3] - extent[1], 0.0, 0.0)
    # (with left = top = 0 the "corner" is the drawing's own; allow the whole-millimetre snap of the outline's)
    return abs(W - w) < 1e-6 and abs(H - h) < 1e-6 and abs(c[0] - cx) <= 0.5 + 1e-6 and -1e-6 <= c[1] - cy < 1.0


def fits(extent, w, h, gap=0.0):
    """Does the box extent (x0, y0, x1, y1: everything the board draws) lie inside the frame and clear of the title
    block, each by gap?"""
    fr, tb = sheet_boxes(w, h)
    x0, y0, x1, y1 = extent
    inside = x0 >= fr[0] + gap and y0 >= fr[1] + gap and x1 <= fr[2] - gap and y1 <= fr[3] - gap
    clear = x1 <= tb[0] - gap or y1 <= tb[1] - gap
    return inside and clear


if __name__ == "__main__":
    for p in sys.argv[1:]:
        c = corner(p)
        name, port, w, h = paper(p)
        print("%s\n  outline corner (%g, %g); page - design (%g, %g); drill/place origin (%g, %g); paper %s%s, %g x %g mm"
              % ((p,) + c + shift_of(c) + aux(p) + (name, " portrait" if port else "", w, h)))
