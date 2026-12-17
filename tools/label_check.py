#!/usr/bin/env python3
"""Check the RF connectors' labels on the written board, independently of the code that placed them.

    python3 tools/label_check.py [--board PATH] [--json OUT]

Jason (Prompt 56): "Most important for the silk screen is labels on the SMAs: what they are, whether they are inputs
or outputs, and what voltage or power limits they need to respect."  gen/silk.py's LABELS gives each RF jack two
lines (what it is and which way; the limit to respect) and lays them.  This reads the board file that came out, with
KiCad's own text boxes, and for every RF jack (an SMA, MMCX, U.FL or BNC footprint) checks that:
  * it has a label in LABELS, and every jack in LABELS is on the board;
  * both lines are printed: visible text on a silkscreen layer;
  * each line's ink is within silk.LABEL_NEAR (3 mm) of its own jack (its pads and courtyard, edge to edge), and
    nearer that jack than any other labelled one by silk.LABEL_OWN (0.5 mm), so it can't be read as a neighbour's;
  * the text is at least silk.LABEL_SMALL (0.7 mm) tall and lies inside the board's outline.
Noted, not failed (a crowded board's cosmetics): a line under the rules' 0.8 mm; a line on the far face from its
jack; a label the cover hides (silk.VISIBLE); jacks in a row (one footprint, lined up) whose labels are not laid
alike.  KiCad's DRC (tools/pcb_check.py) is what checks that no silk lies on bare copper or over the edge.

Writes hardware/checks/labels.json for the board in hardware/ (or --json OUT); exit status 1 on any failure.
The board is read from a scratch copy: pcbnew may write project files beside a board it opens.

2026-12-01: rewritten for the DroneChirp boards.  Until then this file was CostasLink-PYNQ-Z2's check, which needs
that board's gen/label_rows.py and its one-word labels; it had never run on either DroneChirp board.
"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "gen"))

if "--inside" not in sys.argv:
    import shutil, subprocess, tempfile, kienv
    import board_info as BI
    args = sys.argv[1:]
    pcb = os.path.abspath(args[args.index("--board") + 1]) if "--board" in args else BI.PCB
    out = os.path.abspath(args[args.index("--json") + 1]) if "--json" in args else (
        os.path.join(BI.CHECKS, "labels.json") if pcb == BI.PCB else "")
    work = tempfile.mkdtemp(prefix="label_check_")
    try:
        tmp = os.path.join(work, os.path.basename(pcb))
        shutil.copyfile(pcb, tmp)
        r = subprocess.run(kienv.python() + [os.path.abspath(__file__), "--inside", tmp, out, os.path.relpath(pcb, ROOT)],
                           cwd=work, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    sys.stdout.write("".join(l + "\n" for l in r.stdout.splitlines()
                             if "Font '" not in l and "swig" not in l and "Debug" not in l))
    sys.exit(r.returncode)

import math
import pcbnew
import board_info as BI
import board_frame as BF
import silk as SK

RF_JACK = ("SMA", "MMCX", "U.FL", "UFL", "BNC")       # in the footprint's name
MIN_H = 0.8                                           # the rules' text height (gen/project.py); under it is a note
ROW_TOL = 0.5                                         # mm: jacks this well lined up are a row


def box(bb):
    return (bb.GetX(), bb.GetY(), bb.GetRight(), bb.GetBottom())


def union(a, b):
    return b if a is None else (min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3]))


def dist(a, b):
    """Edge to edge between two boxes, mm; 0 where they touch or overlap."""
    dx = max(b[0] - a[2], a[0] - b[2], 0)
    dy = max(b[1] - a[3], a[1] - b[3], 0)
    return math.hypot(dx, dy) / pcbnew.FromMM(1.0)


def jack_box(fp):
    """The jack as the label must be near it: its courtyard (either face) and its pads."""
    b = None
    for it in fp.GraphicalItems():
        if it.GetLayer() in (pcbnew.F_CrtYd, pcbnew.B_CrtYd):
            b = union(b, box(it.GetBoundingBox()))
    for p in fp.Pads():
        b = union(b, box(p.GetBoundingBox()))
    return b if b is not None else box(fp.GetBoundingBox(False))


def main(pcb, out, shown):
    board = pcbnew.LoadBoard(pcb)
    ox, oy = BF.origin(pcb, BI)
    mm = pcbnew.ToMM
    fps = {fp.GetReference(): fp for fp in board.GetFootprints()}
    is_rf = lambda fp: any(k in str(fp.GetFPID().GetLibItemName()).upper() for k in RF_JACK)
    rf = sorted(r for r, fp in fps.items() if is_rf(fp))
    if "J703" in fps and hasattr(SK, "R10_LABELS"):  # (RC3 netlist revision 10, pod agent 24: the splitter's jacks and
        SK.LABELS.update(SK.R10_LABELS)              # names, as gen/silk.py lays them on a board with J703)
    jack = {r: jack_box(fps[r]) for r in set(rf) | (set(SK.LABELS) & set(fps))}
    edge = box(board.GetBoardEdgesBoundingBox())
    texts = []
    for d in board.GetDrawings():
        if d.GetClass() == "PCB_TEXT" and d.GetLayer() in (pcbnew.F_SilkS, pcbnew.B_SilkS):
            try:
                ink = box(d.GetEffectiveTextShape().BBox())
            except Exception:
                ink = box(d.GetBoundingBox())
            texts.append(dict(lines=d.GetText().split("\n"), face="F" if d.GetLayer() == pcbnew.F_SilkS else "B",
                              ink=ink, h=mm(d.GetTextHeight()), ang=d.GetTextAngleDegrees(), visible=d.IsVisible(),
                              used=set()))
    fails, notes, rows, report = [], [], [], {}
    for r in rf:
        if r not in SK.LABELS:
            fails.append("%s (%s, %s) is an RF jack with no label in gen/silk.py's LABELS"
                         % (r, fps[r].GetValue(), fps[r].GetFPID().GetLibItemName()))
    for r in SK.LABELS:
        if r not in fps:
            fails.append("%s is in gen/silk.py's LABELS and not on the board" % r)
    labelled = [r for r in SK.LABELS if r in fps]
    for r in sorted(labelled):
        own_face = "B" if fps[r].IsFlipped() else "F"
        report[r] = dict(value=fps[r].GetValue(), face=own_face, lines=[])
        for k, line in enumerate(SK.LABELS[r]):
            # a text is one jack's: a line shared by several jacks' labels (a limit) is printed once for each
            cands = [t for t in texts if line in t["lines"] and not any(u[0] != r for u in t["used"])]
            cands.sort(key=lambda t: dist(t["ink"], jack[r]))
            if not cands:
                fails.append("%s: its line %d, %r, is not printed on the board" % (r, k + 1, line))
                report[r]["lines"].append(dict(text=line, found=False))
                continue
            t = cands[0]
            t["used"].add((r, k))
            gap = dist(t["ink"], jack[r])
            other = min([(dist(t["ink"], jack[q]), q) for q in labelled if q != r] + [(99.0, "-")])
            c = ((t["ink"][0] + t["ink"][2]) / 2, (t["ink"][1] + t["ink"][3]) / 2)
            vis = SK._visible((mm(t["ink"][0]) - ox, mm(t["ink"][1]) - oy, mm(t["ink"][2]) - ox, mm(t["ink"][3]) - oy))
            if not t["visible"]:
                fails.append("%s: %r is on the board but hidden" % (r, line))
            if gap > SK.LABEL_NEAR + 0.01:
                fails.append("%s: %r is %.2f mm from its jack (the limit is %.1f)" % (r, line, gap, SK.LABEL_NEAR))
            if other[0] < gap + SK.LABEL_OWN - 0.01:
                fails.append("%s: %r is %.2f mm from its own jack and %.2f from %s's: it can be read as %s's"
                             % (r, line, gap, other[0], other[1], other[1]))
            if t["h"] < SK.LABEL_SMALL - 1e-6:
                fails.append("%s: %r is %.2f mm tall (under %.1f)" % (r, line, t["h"], SK.LABEL_SMALL))
            elif t["h"] < MIN_H - 1e-6:
                notes.append("%s: %r is %.2f mm tall, under the rules' %.1f" % (r, line, t["h"], MIN_H))
            if t["ink"][0] < edge[0] or t["ink"][1] < edge[1] or t["ink"][2] > edge[2] or t["ink"][3] > edge[3]:
                fails.append("%s: %r reaches past the board's outline" % (r, line))
            if t["face"] != own_face:
                notes.append("%s: %r is on the far face (%s) from its jack" % (r, line, t["face"]))
            if not vis:
                notes.append("%s: %r is under the cover" % (r, line))
            side = ("right" if c[0] > jack[r][2] else "left" if c[0] < jack[r][0] else
                    "below" if c[1] > jack[r][3] else "above" if c[1] < jack[r][1] else "over")
            report[r]["lines"].append(dict(text=line, found=True, face=t["face"], height=round(t["h"], 2),
                                           angle=t["ang"], gap_mm=round(gap, 2), nearest_other=other[1],
                                           nearest_other_mm=round(other[0], 2), side=side, cover_shows=bool(vis),
                                           at=[round(mm(c[0]) - ox, 2), round(mm(c[1]) - oy, 2)]))
            rows.append((r, fps[r].GetValue(), line, t["face"], "own" if t["face"] == own_face else "FAR", t["h"],
                         t["ang"], gap, other[1], other[0], side, "yes" if vis else "no"))
    # rows of jacks: one footprint, one face, lined up along x or y; their line 1s should be laid alike
    seen = set()
    for r in labelled:
        fp = fps[r]
        key = (str(fp.GetFPID().GetLibItemName()), fp.IsFlipped())
        p = fp.GetPosition()
        for axis in (0, 1):
            row = tuple(sorted(q for q in labelled if (str(fps[q].GetFPID().GetLibItemName()), fps[q].IsFlipped()) == key
                               and abs(mm((fps[q].GetPosition().x, fps[q].GetPosition().y)[axis] - (p.x, p.y)[axis])) <= ROW_TOL))
            if len(row) < 2 or row in seen:
                continue
            seen.add(row)
            how = {q: tuple((l.get("face"), l.get("angle"), l.get("side")) for l in report[q]["lines"][:1]) for q in row}
            if len(set(how.values())) > 1:
                notes.append("row %s: the labels are not laid alike (%s)" % (" ".join(row), "; ".join(
                    "%s %s" % (q, "/".join(str(v) for v in how[q][0]) if how[q] else "-") for q in row)))
    print("label_check: %s: %d RF jacks, %d in gen/silk.py's LABELS" % (shown, len(rf), len(SK.LABELS)))
    print("   %-5s %-9s %-16s %-4s %-4s %4s %4s %6s  %-14s %-6s %s"
          % ("jack", "value", "line", "face", "", "mm", "deg", "gap mm", "nearest other", "side", "cover shows it"))
    for r, val, line, face, ownf, h, ang, gap, oq, og, side, vis in rows:
        print("   %-5s %-9s %-16s %-4s %-4s %4.1f %4d %6.2f  %-5s %7.2f  %-6s %s"
              % (r, val[:9], line, face, ownf, h, ang, gap, oq, og, side, vis))
    for n in notes:
        print("   note: " + n)
    for f in fails:
        print("   FAIL: " + f)
    print("label_check: %d line(s) of %d checked, %d failure(s), %d note(s)"
          % (len(rows), 2 * len(labelled), len(fails), len(notes)))
    if out:
        os.makedirs(os.path.dirname(out), exist_ok=True)
        json.dump(dict(board=shown, jacks=report, failures=fails, notes=notes), open(out, "w"), indent=1)
    return 1 if fails else 0


if __name__ == "__main__":
    i = sys.argv.index("--inside")
    sys.exit(main(sys.argv[i + 1], sys.argv[i + 2], sys.argv[i + 3]))
