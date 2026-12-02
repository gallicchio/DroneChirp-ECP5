#!/usr/bin/env python3
"""Run KiCad's DRC on the board at every severity, with schematic parity,
and summarise it by kind.

    python3 tools/pcb_check.py [--list KIND] [--max N] [--placement] [--board PATH]

Writes drc.json beside the netlist (hardware/checks/, the Lite's in
hardware/checks/lite/; GPIBRIDGE_VARIANT=lite selects it).  Exit status 1 if anything is reported.
--list KIND prints each item of that kind (e.g. clearance) with where it is,
in board millimetres from the top-left corner.

--placement is the gate before a routing campaign (2026-11-25, DroneChirp-TXR round seven: a full campaign had run on
a placement with parts on planned lines and pads over the edge and the slots): run it on the board built with its
planned copper only (gen/board.py --planned).  Unconnected items are expected there (nothing is routed) and are not
counted, nor track ends that the router will continue (track_dangling); every other DRC item (schematic parity's
included) is a placement or plan fault, and the exit status is 1 while there is one.  --board PATH checks
another board file (a scratch copy) and writes its drc.json beside it.
"""
import collections, json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "gen"))
import kienv
import board_info as BI
import board_frame as BF

PCB = BI.PCB
OUT = os.path.join(BI.CHECKS, "drc.json")
ORIGIN = BI.ORIGIN                       # gen/board.py puts the board's corner here (main() asks the file itself)


def sheet_faults(pcb):
    """(2026-12-01, after the board was moved on its sheet with tools/translate_board.py)  Where the board sits:
    - the drill/place origin is the outline's bottom-left corner: the Gerbers, the drill files and the placement list
      are all exported from it (mfg/make_release.py), and tools/launch_check.py reads the Gerbers that way;
    - the board in hardware/ is where gen/board_info.ORIGIN says, since the generator's own modules and this check's
      positions turn page into board coordinates with it.  (A scratch copy from before a move may sit elsewhere;
      tools/board_frame.py finds it.)
    Returns (the faults, a line to print)."""
    box, a = BF.outline_box(pcb), BF.aux(pcb)
    name, portrait, w, h = BF.paper(pcb)
    faults = []
    if abs(a[0] - box[0]) > 1e-6 or abs(a[1] - box[3]) > 1e-6:
        faults.append("SHEET: the drill/place origin (%g, %g) is not the outline's bottom-left corner (%g, %g): the fab "
                      "files' origin has moved off the board" % (a + (box[0], box[3])))
    off = BF.off_generator(pcb, BI)
    if os.path.abspath(pcb) == os.path.abspath(BI.PCB) and off != (0.0, 0.0):
        faults.append("SHEET: the board sits (%+g, %+g) mm from gen/board_info.ORIGIN (%g, %g): move it with "
                      "tools/translate_board.py, or correct ORIGIN" % (off + tuple(BI.ORIGIN)))
    S = getattr(BI, "SHEET", {})
    if os.path.abspath(pcb) == os.path.abspath(BI.PCB) and S.get("rule") == "hug":
        # the page hugs the board by one rule (tools/board_frame.hug_sheet): the board must not have outgrown it
        import translate_board
        W, H, cx, cy, on = translate_board.hug_of(pcb)
        if not on:
            faults.append("SHEET: the board is not on the sheet that hugs it (%g x %g mm, the outline's corner at "
                          "(%g, %g)): tools/translate_board.py IN OUT --hug, and gen/board_info.SHEET to match"
                          % (W, H, cx, cy))
    return faults, "sheet: %s%s, outline corner at (%g, %g), drill/place origin (%g, %g)" % (
        "%s %g x %g mm" % (name, w, h) if name == "User" else name, " portrait" if portrait else "", box[0], box[1],
        a[0], a[1])


def pads_without_net(path):
    """Copper pads that carry no net in the board file: an exposed or thermal pad the symbol never named (DroneChirp-ECP5's
    fork review, 2026-11-25: gen/library.EP_PAD had missed three footprints, so two bucks' and an ADC's paddles had no
    net), or any other pad the netlist left out.  A plated pad with no number (a mounting tab's or paste-only pad) and
    np_thru_hole holes are not pads of a net.  KiCad's DRC and its schematic parity report neither: both sides agree."""
    text = open(path, encoding="utf-8").read()
    out = []
    for fm in re.finditer(r'\n\t\(footprint "([^"]*)"(.*?)\n\t\)', text, re.S):
        body = fm.group(2)
        ref = re.search(r'\(property "Reference" "([^"]*)"', body)
        ref = ref.group(1) if ref else "?"
        for pm in re.finditer(r'\n\t\t\(pad "([^"]*)" (\w+)(.*?)\n\t\t\)', body, re.S):
            num, kind, pbody = pm.group(1), pm.group(2), pm.group(3)
            if kind == "np_thru_hole" or not num:
                continue
            layers = re.search(r'\(layers ([^)]*)\)', pbody)
            if not layers or ".Cu" not in layers.group(1):
                continue
            if not re.search(r'\(net "[^"]+"\)|\(net \d+ "[^"]+"\)', pbody):
                out.append("%s pad %s (%s)" % (ref, num, fm.group(1).split(":")[-1]))
    return out


def expected_no_net(nonet):
    """Split pads_without_net's list by the board's gen/board_info.NO_NET_OK ({ref: (count, reason)}: a part whose
    unconnected balls are no pin of its symbol, such as a JEDEC eMMC's NC balls; DroneChirp-ECP5, 2026-11-25).  A part
    listed there passes only with exactly that many pads without a net, so a real pad that loses its net still fails.
    Returns (faults, notes)."""
    ok = getattr(BI, "NO_NET_OK", {})
    by = collections.Counter(p.split(" ")[0] for p in nonet)
    faults = [p for p in nonet if p.split(" ")[0] not in ok or by[p.split(" ")[0]] != ok[p.split(" ")[0]][0]]
    notes = ["%s: %d pads without a net, as expected (%s)" % (r, by[r], ok[r][1]) for r in sorted(ok) if by[r] == ok[r][0]]
    return faults, notes


PLACEMENT_IGNORE = ("unconnected_items", "track_dangling")   # --placement: what a board with no routing has anyway


def main():
    args = sys.argv[1:]
    placement = "--placement" in args
    pcb, out = PCB, OUT
    if "--board" in args:
        pcb = os.path.abspath(args[args.index("--board") + 1])
        out = os.path.join(os.path.dirname(pcb), "drc.json")
    nonet, notes = expected_no_net(pads_without_net(pcb))
    ORIGIN = BF.origin(pcb, BI)          # this file's own (a scratch copy may be from before a move)
    sheet, sheet_line = sheet_faults(pcb)
    for f in sheet:
        print("  " + f)
    for p in nonet:
        print("  PAD WITH NO NET: " + p)
    for n in notes:
        print("  (" + n + ")")
    kienv.run_cli(["pcb", "drc", "--format", "json", "--severity-all", "--units", "mm", "--schematic-parity",
                   "-o", out, pcb], ok=(0, 5))
    d = json.load(open(out))
    items = []
    for key in ("violations", "unconnected_items", "schematic_parity"):
        for v in d.get(key, []):
            v["_group"] = key
            if placement and (key in PLACEMENT_IGNORE or v.get("type") in PLACEMENT_IGNORE):
                continue
            items.append(v)
    kinds = collections.Counter(v.get("type", "?") for v in items)
    for k, n in kinds.most_common():
        print("  %-32s %d" % (k, n))
    if "--list" in args:
        want = args[args.index("--list") + 1]
        nmax = int(args[args.index("--max") + 1]) if "--max" in args else 40
        for v in [v for v in items if v.get("type") == want][:nmax]:
            where = []
            for it in v.get("items", []):
                p = it.get("pos", {})
                where.append("(%.2f, %.2f) %s" % (p.get("x", 0) - ORIGIN[0], p.get("y", 0) - ORIGIN[1],
                                                  it.get("description", "")[:70]))
            print("   - %s" % v.get("description", ""))
            for w in where:
                print("       %s" % w)
    print("  (%s%s)" % (sheet_line, "" if not sheet else "; %d SHEET fault(s) above" % len(sheet)))
    print("DRC%s: %d items (%d violations, %d unconnected, %d parity); %d copper pads with no net"
          % (" (placement gate: planned copper only, unconnected items and track ends not counted)" if placement else "",
             len(items), sum(1 for v in items if v["_group"] == "violations"),
             sum(1 for v in items if v["_group"] == "unconnected_items"),
             sum(1 for v in items if v["_group"] == "schematic_parity"), len(nonet)))
    return 1 if items or nonet or sheet else 0


if __name__ == "__main__":
    sys.exit(main())
