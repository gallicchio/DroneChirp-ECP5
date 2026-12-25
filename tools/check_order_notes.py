#!/usr/bin/env python3
"""check_order_notes.py - FABRICATION_NOTES.txt must follow JLCPCB's order form line by line, and its remarks must fit the form.

    python3 check_order_notes.py mfg/release/FABRICATION_NOTES.txt     exit 0: ok; 1: a FAIL is printed for each fault
    python3 check_order_notes.py --form                                the form's fields, in order
    python3 check_order_notes.py --self-test                           faults planted in a good file must be found

Jason, 2026-12-24, at the order form with a file of paragraphs beside it: "It's current format is very error prone. If it goes line by line, saying what
should be selected, I'm less likely to mess it up. ... The Remark can only be 200 characters. Make both of these pass criteria."

A release that does not pass is not a release: call check() from make_release.py and stop. It fails when
  - a field of the form is missing, has no value, stands twice, or stands out of the form's order;
  - a field that another choice opens is missing (Gold Thickness under ENIG, Beveling under Gold Fingers, Panel Format under a panel, ...);
  - Impedance Control is +-10% and the Gerber zip holds no impedance table (looked for when the zip's file names are given, or a *gerber*.zip lies beside the notes);
  - a remark is longer than 200 characters, or is not one line between double quotes: a wrapped remark carries its line breaks and indents into the box.
It cannot know whether a value is right for the board. A field that the form shows only for some boards and that the file leaves out is a NOTE.

A field's line: its name as the form writes it, then dots or at least two spaces or a colon, then the value. Marks before the name ("[ ]", ">>", "!!") are free.
      >> Surface Finish ............ ENIG        NOT the default OSP. (why)
      >> PCB Remark ................ "Gold fingers on the left edge; bevel that edge only."

FORM is the form of 2026-12-24 (a 6-layer customer panel with Standard assembly on both sides, from Jason's screenshots). When the form changes, change FORM here.
"""
import glob
import os
import re
import sys
import zipfile

FORM_DATE = "2026-12-24"
LIMIT = 200                             # characters; the box shows "200/200" and cuts the rest off (PCB Remark, seen 2026-12-24)
ALWAYS, SOME, ASM = "always", "some boards", "with assembly"
# (section, field, when it is there). "if": (another field, what its value must hold) opens it
FORM = [
    ("PCB", "Base Material", ALWAYS), ("PCB", "Layers", ALWAYS), ("PCB", "Dimensions", ALWAYS), ("PCB", "PCB Qty", ALWAYS), ("PCB", "Product Type", ALWAYS),
    ("PCB Specifications", "Different Design", ALWAYS), ("PCB Specifications", "Delivery Format", ALWAYS), ("PCB Specifications", "Panel Format", ("Delivery Format", r"^panel")),
    ("PCB Specifications", "PCB Thickness", ALWAYS), ("PCB Specifications", "PCB Color", ALWAYS), ("PCB Specifications", "Silkscreen", ALWAYS),
    ("PCB Specifications", "Material Type", ALWAYS), ("PCB Specifications", "Surface Finish", ALWAYS), ("PCB Specifications", "Gold Thickness", ("Surface Finish", r"^ENIG")),
    ("High-spec Options", "Outer Copper Weight", ALWAYS), ("High-spec Options", "Inner Copper Weight", SOME), ("High-spec Options", "Specify Layer Sequence", SOME),
    ("High-spec Options", "Specify Stackup", SOME), ("High-spec Options", "Layer Stackup", ("Specify Stackup", r"^yes")), ("High-spec Options", "Impedance Control", SOME),
    ("High-spec Options", "Impedance Test Report", SOME), ("High-spec Options", "Via Covering", ALWAYS), ("High-spec Options", "Via Plating Method", SOME), ("High-spec Options", "Min via hole size/diameter", ALWAYS),
    ("High-spec Options", "Board Outline Tolerance", ALWAYS), ("High-spec Options", "Confirm Production file", ALWAYS), ("High-spec Options", "Mark on PCB", ALWAYS),
    ("High-spec Options", "Electrical Test", ALWAYS), ("High-spec Options", "Gold Fingers", ALWAYS), ("High-spec Options", "Beveling", ("Gold Fingers", r"^yes")),
    ("High-spec Options", "Castellated Holes", ALWAYS), ("High-spec Options", "Press-Fit Hole", ALWAYS), ("High-spec Options", "Edge Plating", ALWAYS),
    ("High-spec Options", "Blind Slots", SOME), ("High-spec Options", "UL Marking", SOME), ("High-spec Options", "Backdrill", SOME), ("High-spec Options", "Humidity Indicator Card", SOME),
    ("High-spec Options", "PCB Remark", ALWAYS),
    ("PCB Assembly", "PCB Assembly", ALWAYS), ("PCB Assembly", "PCBA Type", ASM), ("PCB Assembly", "Assembly Side", ASM), ("PCB Assembly", "PCBA Qty", ASM),
    ("PCB Assembly", "Edge Rails/Fiducials", ASM), ("PCB Assembly", "Confirm Parts Placement", ASM), ("PCB Assembly", "Stencil Storage", ASM),
    ("PCB Assembly", "Fixture Storage", ASM), ("PCB Assembly", "Parts Selection", ASM),
    ("Advanced Options", "Bake Components", ASM), ("Advanced Options", "Photo Confirmation", ASM), ("Advanced Options", "Board Cleaning", ASM),
    ("Advanced Options", "Conformal Coating", ASM), ("Advanced Options", "Packaging", ASM), ("Advanced Options", "Special stencil", ASM),
    ("Advanced Options", "Depanel boards & edge rail before delivery", ASM), ("Advanced Options", "Solder Paste", ASM), ("Advanced Options", "Flying Probe Test", ASM),
    ("Advanced Options", "Nitrogen reflow soldering", ASM), ("Advanced Options", "Function test", ASM), ("Advanced Options", "Assembly remark", ASM),
    ("Stencil", "Stencil", ALWAYS),
    # the next page, Bill of Materials. A panel's files hold either one board ("Single Piece": JLCPCB repeats them) or the whole panel ("Complete File"):
    # the wrong one doubles every quantity of a panel of two and reports a shortage that is not there (RabbitEars, 2026-12-24)
    ("Bill of Materials", "BOM", ASM), ("Bill of Materials", "CPL", ASM), ("Bill of Materials", "Single Piece / Complete File", ("Delivery Format", r"^panel")),
]
ALSO = {"Panel Qty": "PCB Qty"}                                         # the form's name for a field when the order is a panel
REMARKS = ("PCB Remark", "Assembly remark")
NAMES = {f.lower(): f for _, f, _ in FORM}
NAMES.update({k.lower(): v for k, v in ALSO.items()})
LATER = {f for s, f, _ in FORM if s == "Bill of Materials"}
_ALT = "|".join(re.escape(n) for n in sorted(NAMES, key=len, reverse=True))
LINE = re.compile(r"^\s*(?:(?:\[[ xX]?\]|>>|!!|[*-]|\d+[.)])\s*)*(%s)(?:\s*\([^)]*\))?(?:\s*\.{2,}\s*|\s*:\s+|\s{2,}|\s*\|\s*)(\S.*)?$" % _ALT, re.I)
BARE = re.compile(r"^\s*(?:(?:\[[ xX]?\]|>>|!!)\s*)+(%s)[\s.:|]*$" % _ALT, re.I)         # marked as a line to set, and nothing to set


def fields(text):
    """[(field, value, line number)] from the form's first field to its last."""
    out = []
    for n, line in enumerate(text.splitlines(), 1):
        m = LINE.match(line) or BARE.match(line)
        if not m:
            continue
        name = NAMES[m.group(1).lower()]
        value = (m.group(2) or "").strip() if m.re is LINE else ""
        if not out and name != FORM[0][1]:
            continue                                                    # the form has not begun
        if out and out[-1][0] in LATER | {"Stencil"} and name not in LATER:
            continue                                                    # the form has ended: these are other lists
        out.append((name, value, n))
        if name == FORM[-1][1]:
            break
    return out


def remark(value):
    """(the text to paste, a fault or None). "No" and "none" mean an empty box."""
    if re.match(r"(no|none|empty|leave empty)\b", value, re.I) and '"' not in value.split("NOT the default")[0]:
        return "", None
    m = re.search(r'"(.*?)"(?=\s|$)', value)
    if not m:
        return value, 'is not one line between double quotes (write the text to paste as "...", or none)'
    n = len(m.group(1).encode("utf-16-le")) // 2                        # as the web page counts
    return m.group(1), "has %d characters, the box takes %d: it would be cut after \"...%s\"" % (n, LIMIT, m.group(1)[LIMIT - 25:LIMIT]) if n > LIMIT else None


def check(text, zipped=None):
    """(faults, notes) of a FABRICATION_NOTES.txt. zipped: the names of the files in the Gerber zip, if they are to be looked at too."""
    got, bad, notes = fields(text), [], []
    if not got:
        return ["no order form in this file: no line begins with \"%s\"" % FORM[0][1]], []
    order = [f for _, f, _ in FORM]
    value, last = {}, None
    for name, v, n in got:
        if name in value:
            bad.append("line %d: %s stands twice" % (n, name)); continue
        value[name] = v
        if not v:
            bad.append("line %d: %s has no value" % (n, name))
        if last and order.index(name) < order.index(last):
            bad.append("line %d: %s stands after %s; the form has it before" % (n, name, last))
        else:
            last = name
    assembled = not re.match(r"(off|no)\b", value.get("PCB Assembly", "off"), re.I)
    for _, f, when in FORM:
        if f in value:
            continue
        if when == ALWAYS or (when == ASM and assembled):
            bad.append("%s is missing" % f)
        elif when == SOME:
            notes.append("%s is not in the file: right only if the form does not show it for this board" % f)
        elif f == "Panel Format" and re.match(r"([2-9]|1\d)\b", value.get("Different Design", "")):
            continue                                                    # different boards on one panel: the form has no such row (Hertz to Heart, 9 designs, 2026-12-24)
        elif isinstance(when, tuple) and re.search(when[1], value.get(when[0], ""), re.I) and (f != FORM[-1][1] or assembled):
            bad.append("%s is missing: \"%s: %s\" opens it" % (f, when[0], value[when[0]][:40]))
    if zipped is not None and re.match(r"(\+-|\+/-|±)", value.get("Impedance Control", "")) and not any("imped" in z.lower() for z in zipped):
        bad.append("Impedance Control is %s and the Gerber zip has no impedance table (net or width, layer, gap, reference, ohms): the order waits on a question" % value["Impedance Control"].split()[0])
    for f in REMARKS:
        if value.get(f):
            fault = remark(value[f])[1]
            if fault:
                bad.append("%s %s" % (f, fault))
    return bad, notes


def self_test():
    good, section = [], None
    special = {"Delivery Format": "Panel by Customer", "Surface Finish": "ENIG", "Specify Stackup": "Yes", "Gold Fingers": "Yes", "PCB Assembly": "On", "PCB Remark": '"%s"' % ("x" * LIMIT), "Assembly remark": "No"}
    for s, f, _ in FORM:
        if s != section:
            good.append("  " + s); section = s
        good.append("   >> %s %s %s" % (f, "." * (45 - len(f)), special.get(f, "value")))
    at = {f: next(i for i, l in enumerate(good) if l.startswith("   >> %s ." % f)) for _, f, _ in FORM}

    def but(f, line):
        return "\n".join(good[:at[f]] + ([line] if line is not None else []) + good[at[f] + 1:])
    swapped = list(good); a, b = at["PCB Color"], at["Silkscreen"]; swapped[a], swapped[b] = swapped[b], swapped[a]
    cases = [("the good file", "\n".join(good), 0), ("a field out of order", "\n".join(swapped), 1), ("no Surface Finish", but("Surface Finish", None), 1), ("no value", but("Via Covering", "   >> Via Covering ......"), 1),
             ("a remark of 201", but("PCB Remark", '   >> PCB Remark ... "%s"' % ("x" * (LIMIT + 1))), 1), ("a wrapped remark", but("PCB Remark", '   >> PCB Remark ... "one\n      two"'), 1),
             ("fingers without a bevel", but("Beveling", None), 1), ("a panel without the choice of file", but("Single Piece / Complete File", None), 1), ("no rails", but("Edge Rails/Fiducials", None), 1),
             ("one board, its rails said to make a panel", but("Delivery Format", "   >> Delivery Format ... Single PCB (JLCPCB makes the panel)"), 0), ("another list after the form", "\n".join(good) + "\n   Surface Finish ... as above", 0),
             ("a field twice", but("Layers", good[at["Layers"]] + "\n" + good[at["Layers"]]), 1), ("paragraphs", "BOARD\n  Layers 6. Size 70 x 70 mm. Remark: 'x'", 1)]
    wrong = 0
    cases = [(*c, None) for c in cases]
    several = but("Panel Format", None).replace(good[at["Different Design"]], "   >> Different Design ... 9")
    cases += [("a panel with no Panel Format", but("Panel Format", None), 1, None), ("nine designs, no Panel Format", several, 0, None)]
    controlled = but("Impedance Control", "   >> Impedance Control ... +-10%")
    cases += [("+-10% and no table in the zip", controlled, 1, ["a-F_Cu.gbr"]), ("+-10% and a table", controlled, 0, ["a-F_Cu.gbr", "IMPEDANCE_TABLE.txt"]),
              ("no requirement, no table", but("Impedance Control", "   Impedance Control ... No requirement (+-10% would oblige a table)"), 0, ["a-F_Cu.gbr"])]
    for what, text, want, zipped in cases:
        bad = check(text, zipped)[0]
        ok = bool(bad) == bool(want) and len(bad) <= 1
        wrong += not ok
        print("%-6s %-36s %s" % ("ok" if ok else "WRONG", what, "; ".join(bad) or "passes"))
    return wrong


def main(argv):
    if argv == ["--self-test"]:
        return 1 if self_test() else 0
    if argv == ["--form"]:
        section = None
        for s, f, when in FORM:
            if s != section:
                print(s); section = s
            print("    %-46s %s" % (f, when if isinstance(when, str) else "if %s is %s" % (when[0], when[1].strip("^\\b"))))
        return 0
    if len(argv) != 1:
        print(__doc__); return 2
    zips = [z for z in glob.glob(os.path.join(os.path.dirname(os.path.abspath(argv[0])), "*.zip")) if "gerber" in os.path.basename(z).lower()]
    bad, notes = check(open(argv[0], encoding="utf-8").read(), [n for z in zips for n in zipfile.ZipFile(z).namelist()] if zips else None)
    for x in notes:
        print("NOTE  " + x)
    for x in bad:
        print("FAIL  " + x)
    print("%s: %s" % (os.path.basename(argv[0]), "%d faults against JLCPCB's form of %s" % (len(bad), FORM_DATE) if bad else "ok, JLCPCB's form of %s line by line" % FORM_DATE))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
