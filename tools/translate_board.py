#!/usr/bin/env python3
"""translate_board.py - move everything on a routed .kicad_pcb by one vector, and set its page (2026-12-01).

For putting a finished board where it belongs on its sheet without touching its copper: every footprint, track, via,
zone (outline and fill), drawing and text moves by the same whole number of nanometres, and so do the drill/place
origin and the grid origin.  The fab files are exported from the drill/place origin (mfg/make_release.py), so they come
out the same as before the move.  Nothing is refilled, re-routed or renumbered.

    translate_board.py --fit BOARD [--gap 1] [--grid 5]
        the sheet that hugs the board (below), then each standard sheet and orientation, smallest first: whether
        everything the board draws lies inside KiCad's default drawing frame and clear of its title block, and where
        its outline's top-left corner then goes
    translate_board.py IN OUT --hug                 a User page that hugs the board, and the board moved to its place
    translate_board.py IN OUT --by DX DY            move by (DX, DY) mm
    translate_board.py IN OUT --corner X Y          move the outline's top-left corner to (X, Y) on the page
    translate_board.py IN OUT --sheet               the move, page and title block from gen/board_info.SHEET
        with any of them:  --paper A4 [--portrait | --landscape]  or  --paper User W H
                           --title T --rev R --date D --company C --comment N TEXT   (the title block's fields)
    translate_board.py --check BOARD                exit 1 unless the board sits on the sheet that hugs it
    translate_board.py --verify A B                 prove B is A moved by one vector and nothing else (text only)

The sheet that hugs a board (tools/board_frame.hug_sheet, one rule for every board): as wide as the wider of the
board's whole drawing and the title block, plus the frame and 2 mm of air at each side, the drawing centred; as high
as the frame, 2 mm, the drawing, 3 mm, the title block and the frame, so the title block sits below the board; each
rounded up to a whole 5 mm, the outline's corner on a whole millimetre.  A generator needs the page and the origin
before it has a board, so gen/board_info.SHEET holds the rule's numbers (with rule="hug"), and --sheet refuses to
apply them once the board has outgrown them.

A move ends with --verify on its own result, and fails if anything but the coordinates, the page and the title block
differs.  IN is copied to a scratch directory first: pcbnew writes project files beside a board it loads, and a
project open in KiCad must not have them rewritten.  OUT may be IN.  Only the .kicad_pcb is written.

After a move, the tools that hold coordinates must still find the board: tools/board_frame.py says how (each tool
asks the file where its board is; none assumes it), and gen/board_info.ORIGIN must be where the board now is
(tools/pcb_check.py checks that).

Generic: it needs KiCad 10 (tools/kienv.py) and nothing of this repository but tools/board_frame.py; --sheet alone
reads gen/board_info.py.
"""
import argparse
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from decimal import Decimal

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import board_frame as BF       # noqa: E402

COORD, ORIGINS = BF.COORD, BF.ORIGINS       # which nodes hold a page position: tools/board_frame.py's rule


# ---------------------------------------------------------------------------------------------------------------------
# the page and the title block, as text
# ---------------------------------------------------------------------------------------------------------------------
def paper_line(name, portrait, size=None):
    if name == "User":
        return '\t(paper "User" %g %g)' % tuple(size)
    return '\t(paper "%s"%s)' % (name, " portrait" if portrait else "")


def set_paper(path, name, portrait, size=None):
    """Rewrite the file's (paper ...) line.  (pcbnew's Python has no PAGE_INFO, so this is done on the text.)"""
    if name != "User" and name not in BF.PAPER:
        raise SystemExit("translate_board: no paper called %s (%s, or User W H)" % (name, ", ".join(BF.PAPER)))
    text = open(path, encoding="utf-8").read()
    new, n = re.subn(r'^\t\(paper [^\n]*\)$', lambda m: paper_line(name, portrait, size), text, count=1, flags=re.M)
    if n != 1:
        raise SystemExit("translate_board: %s has no (paper ...) line" % path)
    if new != text:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(new)


# ---------------------------------------------------------------------------------------------------------------------
# the proof: B is A moved
# ---------------------------------------------------------------------------------------------------------------------
_TOKEN = re.compile(r'\(|\)|"(?:[^"\\]|\\.)*"|[^\s()"]+')
_SHEET = re.compile(r'^\t\(paper [^\n]*\)\n|^\t\(title_block\n.*?^\t\)\n', re.M | re.S)


def _is_num(t):
    return t[0] in "-0123456789." and t.replace(".", "", 1).lstrip("-").isdigit()


def verify(a_path, b_path, expect=None, quiet=False):
    """Compare two .kicad_pcb files token by token (KiCad re-wraps a point list when its numbers change length, so not
    line by line).  B is A moved by (dx, dy) when:
    - every page position in a top-level item (the COORD nodes of tracks, vias, zones and their fills, drawings, texts
      and dimensions) differs by exactly (dx, dy), none left behind;
    - each footprint's own (at ...) does, and so does a rule area drawn inside a footprint (KiCad stores a footprint's
      zone in page coordinates); nothing else inside a footprint differs (its pads, lines and texts are stored
      relative to it);
    - the drill/place origin and the grid origin do;
    - nothing else differs but the page and the title block.
    Returns (ok, (dx, dy), report lines)."""
    A = open(a_path, encoding="utf-8").read()
    B = open(b_path, encoding="utf-8").read()
    sa, sb = [" ".join(m.split()) for m in _SHEET.findall(A)], [" ".join(m.split()) for m in _SHEET.findall(B)]
    ta, tb = _TOKEN.findall(_SHEET.sub("", A)), _TOKEN.findall(_SHEET.sub("", B))
    rep, bad = [], []
    vec = tuple(Decimal(str(v)) for v in expect) if expect is not None else None
    moved, kept, n_fp = {}, 0, 0
    if len(ta) != len(tb):
        bad.append("the files differ in structure beyond the page and title block: %d and %d tokens" % (len(ta), len(tb)))
    stack, i, n = [], 0, min(len(ta), len(tb))
    while i < n and len(bad) <= 40:
        t, u = ta[i], tb[i]
        if t == "(":
            if u != "(":
                bad.append("token %d: structure differs under %s" % (i, "/".join(stack[1:3])))
                break
            head = ta[i + 1]
            stack.append(head)
            top = stack[1] if len(stack) > 1 else None
            if head in COORD or head in ORIGINS:
                if i + 3 < n and _is_num(ta[i + 2]) and _is_num(ta[i + 3]) and tb[i + 1] == head \
                        and _is_num(tb[i + 2]) and _is_num(tb[i + 3]):
                    absolute = ((top == "footprint" and len(stack) == 3 and head == "at") or
                                (top == "footprint" and len(stack) > 3 and stack[2] == "zone" and head in COORD) or
                                (top == "setup" and head in ORIGINS) or
                                (top not in ("footprint", "setup") and head in COORD))
                    dv = (Decimal(tb[i + 2]) - Decimal(ta[i + 2]), Decimal(tb[i + 3]) - Decimal(ta[i + 3]))
                    if absolute:
                        if vec is None:
                            vec = dv
                        if dv != vec:
                            bad.append("%s %s (%s, %s): moved by (%s, %s), not (%s, %s)"
                                       % ((top, head, ta[i + 2], ta[i + 3]) + dv + vec))
                        else:
                            key = top if len(stack) == 3 or top != "footprint" else "footprint zone"
                            moved[key] = moved.get(key, 0) + 1
                            n_fp += key == "footprint"
                    elif dv != (0, 0):
                        bad.append("%s (%s %s %s) -> (%s %s): differs where nothing should (it is stored relative)"
                                   % ("/".join(stack[1:]), head, ta[i + 2], ta[i + 3], tb[i + 2], tb[i + 3]))
                    else:
                        kept += top == "footprint"
                    i += 4
                    continue
            i += 1
            continue
        if t == ")":
            stack.pop()
        if t != u:
            bad.append("under %s: %s -> %s" % ("/".join(stack[1:4]), t[:60], u[:60]))
        i += 1
    if vec is None:
        vec = (Decimal(0), Decimal(0))
    rep.append("moved by (%s, %s) mm: %s" % (vec[0], vec[1], ", ".join("%s %d" % kv for kv in sorted(moved.items()))
                                             or "no position in the file"))
    rep.append("%d footprints, each moved by its own (at); the %d positions inside them unchanged (they are relative)"
               % (n_fp, kept))
    if sa != sb:
        rep.append("page and title block: %s -> %s" % (" ".join(sa) or "(none)", " ".join(sb) or "(none)"))
    rep += ["DIFFERS: " + b for b in bad[:40]]
    rep.append("verify: %s" % ("B is A moved; nothing else differs" if not bad else "FAILED, %d difference(s)" % len(bad)))
    if not quiet:
        for r in rep:
            print("  " + r)
    return not bad, (float(vec[0]), float(vec[1])), rep


# ---------------------------------------------------------------------------------------------------------------------
# inside KiCad's Python
# ---------------------------------------------------------------------------------------------------------------------
def _extent(board):
    """(everything the board draws, its outline's top-left corner), mm on the page."""
    import pcbnew
    bb = board.ComputeBoundingBox(False)
    mm = pcbnew.ToMM
    return (mm(bb.GetLeft()), mm(bb.GetTop()), mm(bb.GetRight()), mm(bb.GetBottom()))


def _inside_extent(path):
    """Print the drawing's box on the page, for the caller."""
    import pcbnew
    print("EXTENT %r %r %r %r" % _extent(pcbnew.LoadBoard(path)))
    return 0


def _inside_fit(path, gap, grid):
    import pcbnew
    ext = _extent(pcbnew.LoadBoard(path))
    c = BF.corner(path)
    left, top = c[0] - ext[0], c[1] - ext[1]                     # how far the drawing reaches past the corner
    w, h = ext[2] - ext[0], ext[3] - ext[1]
    print("%s: everything drawn is %.3f x %.3f mm (%.3f left of and %.3f above the outline's corner)"
          % (os.path.basename(path), w, h, left, top))
    W, H, cx, cy = BF.hug_sheet(w, h, left, top)
    name, portrait, pw, ph = BF.paper(path)
    print("  %-9s %-9s corner at (%g, %g), drawing x %.2f-%.2f, y %.2f-%.2f   <- the sheet that hugs it (--hug)%s"
          % ("User", "%g x %g" % (W, H), cx, cy, cx - left, cx - left + w, cy - top, cy - top + h,
             "; the board is on it" if BF.hugs(ext, pw, ph) else ""))
    rows = []
    for name, (pw, ph) in BF.PAPER.items():
        if name in ("A", "USLedger"):                            # the same sizes as USLetter and B
            continue
        for portrait in (False, True):
            W, H = (ph, pw) if portrait else (pw, ph)
            fr, tb = BF.sheet_boxes(W, H)
            snap = lambda v: math.ceil(round(v / grid, 9)) * grid
            cx, cy = snap(fr[0] + gap + left), snap(fr[1] + gap + top)
            e = (cx - left, cy - top, cx - left + w, cy - top + h)
            rows.append((pw * ph, name, portrait, BF.fits(e, W, H), cx, cy, e))
    first = True
    # smallest first; of a sheet's two orientations, the one shaped like the board first
    for area, name, portrait, ok, cx, cy, e in sorted(rows, key=lambda r: (r[0], r[2] != (h > w))):
        note = ""
        if ok and first:
            note, first = "   <- the smallest that fits", False
        print("  %-9s %-9s %s%s" % (name, "portrait" if portrait else "landscape",
                                    ("fits: corner at (%g, %g), drawing x %.2f-%.2f, y %.2f-%.2f" % ((cx, cy) + (e[0], e[2], e[1], e[3])))
                                    if ok else "no", note))
        if area > 4 * 297 * 210:
            break
    return 0


def _inside_move(src, dst, dx, dy, tb):
    import pcbnew
    board = pcbnew.LoadBoard(src)
    v = pcbnew.VECTOR2I(pcbnew.FromMM(dx), pcbnew.FromMM(dy))
    if pcbnew.ToMM(v.x) != dx or pcbnew.ToMM(v.y) != dy:
        raise SystemExit("translate_board: (%r, %r) mm is not a whole number of nanometres" % (dx, dy))
    board.Move(v)
    ds = board.GetDesignSettings()
    for get, put in ((ds.GetAuxOrigin, ds.SetAuxOrigin), (ds.GetGridOrigin, ds.SetGridOrigin)):
        o = get()
        put(pcbnew.VECTOR2I(o.x + v.x, o.y + v.y))
    t = board.GetTitleBlock()
    for key, put in (("title", t.SetTitle), ("rev", t.SetRevision), ("date", t.SetDate), ("company", t.SetCompany)):
        if tb.get(key) is not None:
            put(tb[key])
    for n, text in tb.get("comments", {}).items():
        t.SetComment(int(n) - 1, text)
    board.SetTitleBlock(t)
    board.Save(dst)
    return 0


# ---------------------------------------------------------------------------------------------------------------------
def _kicad(args, cwd=None, quiet=False):
    import kienv
    r = subprocess.run(kienv.python() + [os.path.abspath(__file__), "--inside"] + args, cwd=cwd, text=True,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    out = "\n".join(l for l in r.stdout.split("\n") if "swig" not in l and "Debug" not in l and "Font '" not in l)
    if out.strip() and not quiet:
        print(out.rstrip())
    if r.returncode:
        raise SystemExit("translate_board: the step inside KiCad's Python failed" + ("\n" + out if quiet else ""))
    return out


def drawing(path):
    """(x0, y0, x1, y1) on the page of everything the board draws, measured by pcbnew on a scratch copy of the file
    (pcbnew writes project files beside a board it loads)."""
    work = tempfile.mkdtemp(prefix="translate_board_")
    try:
        tmp = os.path.join(work, os.path.basename(path))
        shutil.copyfile(path, tmp)
        out = _kicad(["extent", tmp], cwd=work, quiet=True)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    m = re.search(r"EXTENT (\S+) (\S+) (\S+) (\S+)", out)
    if not m:
        raise SystemExit("translate_board: could not measure %s" % path)
    return tuple(float(v) for v in m.groups())


def hug_of(path):
    """(W, H, cx, cy, on_it) for a board file: board_frame.hug_sheet() of its drawing, and whether it is on that sheet
    there already."""
    ext, c = drawing(path), BF.corner(path)
    W, H, cx, cy = BF.hug_sheet(ext[2] - ext[0], ext[3] - ext[1], c[0] - ext[0], c[1] - ext[1])
    _, _, pw, ph = BF.paper(path)
    on = abs(pw - W) < 1e-6 and abs(ph - H) < 1e-6 and abs(c[0] - cx) < 1e-6 and abs(c[1] - cy) < 1e-6
    return W, H, cx, cy, on


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["--inside"]:
        import json
        if argv[1] == "fit":
            return _inside_fit(argv[2], float(argv[3]), float(argv[4]))
        if argv[1] == "extent":
            return _inside_extent(argv[2])
        return _inside_move(argv[2], argv[3], float(argv[4]), float(argv[5]), json.loads(argv[6]))
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0], epilog="See the file's docstring for the rest.")
    ap.add_argument("boards", nargs="*", help="IN OUT for a move; A B for --verify; BOARD for --fit")
    ap.add_argument("--fit", action="store_true")
    ap.add_argument("--check", action="store_true", help="exit 1 unless BOARD sits on the sheet that hugs it")
    ap.add_argument("--hug", action="store_true", help="a User page that hugs the board, and the board moved onto it")
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("--by", nargs=2, type=float, metavar=("DX", "DY"))
    ap.add_argument("--corner", nargs=2, type=float, metavar=("X", "Y"))
    ap.add_argument("--sheet", action="store_true", help="the move, page and title block from gen/board_info.SHEET")
    ap.add_argument("--paper", nargs="+", metavar="NAME", help="A4, A3, ... or: User W H")
    ap.add_argument("--portrait", action="store_true")
    ap.add_argument("--landscape", action="store_true")
    ap.add_argument("--title")
    ap.add_argument("--rev")
    ap.add_argument("--date")
    ap.add_argument("--company")
    ap.add_argument("--comment", nargs=2, action="append", metavar=("N", "TEXT"), default=[])
    ap.add_argument("--gap", type=float, default=1.0, help="--fit: mm between the drawing and the frame (default 1)")
    ap.add_argument("--grid", type=float, default=5.0, help="--fit: the corner lands on a multiple of this (default 5 mm)")
    a = ap.parse_args(argv)

    if a.fit:
        if len(a.boards) != 1:
            ap.error("--fit BOARD")
        work = tempfile.mkdtemp(prefix="translate_board_")       # a copy: pcbnew writes project files beside a board
        try:
            tmp = os.path.join(work, os.path.basename(a.boards[0]))
            shutil.copyfile(a.boards[0], tmp)
            _kicad(["fit", tmp, str(a.gap), str(a.grid)], cwd=work)
        finally:
            shutil.rmtree(work, ignore_errors=True)
        return 0
    if a.check:
        if len(a.boards) != 1:
            ap.error("--check BOARD")
        W, H, cx, cy, on = hug_of(os.path.abspath(a.boards[0]))
        name, _, pw, ph = BF.paper(a.boards[0])
        c = BF.corner(a.boards[0])
        print("translate_board --check: %s is on %s %g x %g mm with its outline's corner at (%g, %g); the sheet that "
              "hugs it is %g x %g mm with the corner at (%g, %g): %s"
              % (os.path.basename(a.boards[0]), name, pw, ph, c[0], c[1], W, H, cx, cy, "the same" if on else "NOT THE SAME"))
        return 0 if on else 1
    if len(a.boards) != 2:
        ap.error("two board files are needed")
    src, dst = (os.path.abspath(p) for p in a.boards)
    if a.verify:
        ok, _, _ = verify(src, dst, expect=a.by)
        return 0 if ok else 1

    name, portrait, w, h = BF.paper(src)
    size = (w, h) if name == "User" else None
    tb = dict(title=a.title, rev=a.rev, date=a.date, company=a.company, comments={n: t for n, t in a.comment})
    vec = a.by
    if a.sheet:
        sys.path.insert(0, os.path.join(os.path.dirname(HERE), "gen"))
        import board_info as BI
        S = BI.SHEET
        name, portrait, size = S["paper"], bool(S.get("portrait")), S.get("size")
        for k in ("title", "rev", "date", "company"):
            tb[k] = tb[k] if tb[k] is not None else S.get(k)
        tb["comments"] = {**{str(i + 1): t for i, t in enumerate(S.get("comments", []))}, **tb["comments"]}
        ax = BF.aux(src)                                         # gen/board.py setup(): the board's (0, BOARD_H)
        vec = vec or (round(S["origin"][0] - ax[0], 6), round(S["origin"][1] + BI.BOARD_H - ax[1], 6))
        if S.get("rule") == "hug":                               # the generator's numbers must still be the rule's
            W, H, cx, cy, _ = hug_of(src)
            c = BF.corner(src)
            got = (size[0], size[1], round(c[0] + vec[0], 6), round(c[1] + vec[1], 6))
            if any(abs(p - q) > 1e-6 for p, q in zip(got, (W, H, cx, cy))):
                raise SystemExit("translate_board: gen/board_info.SHEET (%g x %g mm, the outline's corner at (%g, %g)) "
                                 "is not the sheet that hugs this board (%g x %g mm, corner at (%g, %g)): correct "
                                 "SHEET's size and origin" % (got + (W, H, cx, cy)))
    if a.hug:
        W, H, cx, cy, _ = hug_of(src)
        c = BF.corner(src)
        name, portrait, size = "User", False, (W, H)
        vec = (round(cx - c[0], 6), round(cy - c[1], 6))
    if a.corner:
        c = BF.corner(src)
        vec = (round(a.corner[0] - c[0], 6), round(a.corner[1] - c[1], 6))
    if vec is None:
        ap.error("one of --hug, --by, --corner or --sheet says how far")
    if a.paper:
        name = a.paper[0]
        size = (float(a.paper[1]), float(a.paper[2])) if name == "User" else None
    if a.portrait or a.landscape:
        portrait = a.portrait
    dx, dy = float(vec[0]), float(vec[1])

    import json
    work = tempfile.mkdtemp(prefix="translate_board_")
    try:
        base = os.path.splitext(src)[0]
        tmp_in = os.path.join(work, os.path.basename(src))
        shutil.copyfile(src, tmp_in)
        for ext in (".kicad_pro", ".kicad_dru"):                 # its own rules beside the copy, never the originals
            if os.path.exists(base + ext):
                shutil.copyfile(base + ext, os.path.splitext(tmp_in)[0] + ext)
        tmp_out = os.path.join(work, "out", os.path.basename(src))
        os.makedirs(os.path.dirname(tmp_out))
        _kicad(["move", tmp_in, tmp_out, repr(dx), repr(dy), json.dumps(tb)], cwd=work)
        set_paper(tmp_out, name, portrait, size)
        print("translate_board: %s -> %s" % (os.path.basename(src), dst))
        ok, got, _ = verify(src, tmp_out, expect=(dx, dy))
        if not ok:
            keep = dst + ".rejected"
            shutil.copyfile(tmp_out, keep)
            raise SystemExit("translate_board: the result is not a pure move; kept as %s, %s not written"
                             % (keep, os.path.basename(dst)))
        _, _, W, H = BF.paper(tmp_out)
        c = BF.corner(tmp_out)
        print("  outline corner (%g, %g), drill/place origin (%g, %g), on %s%s (%g x %g mm)"
              % (c + BF.aux(tmp_out) + (name, " portrait" if portrait else "", W, H)))
        shutil.copyfile(tmp_out, dst)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
