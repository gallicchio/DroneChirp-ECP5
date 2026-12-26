#!/usr/bin/env python3
"""fields_in_step.py - write the parts as they are ordered into the schematic and the board: value, JLCPCB code, maker's number, nothing else.

  python3 tools/fields_in_step.py [--write]

mfg/make_release.py orders some parts in place of the netlist's (gen/parts.BOM_SWAP by part number, BOM_SWAP_REF by reference).  This
puts the same values into the symbols (hardware/*.kicad_sch) and the footprints (the .kicad_pcb) as text edits of their "Value",
"LCSC" and "MPN" properties, so that no net, no pin, no place and no copper can move.  Without --write it only lists them.  Afterwards:
tools/sch_check.py (the netlist anew), tools/netlist_same.py (only these fields differ), and the release.  Run it again after every redraw
of the schematic: gen/schematic.py draws the values of gen/parts.PARTS.  Exit 1 if a reference has not
one symbol and one footprint.  Shared with the other board.
"""
import glob, os, re, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, "gen"), os.path.join(ROOT, "mfg")]
import board_info as BI
import parts as P

PROP = r'(\(property "%s" ")((?:[^"\\]|\\.)*)(")'


def blocks(text, word):
    """(start, end) of every top-level (word ...) of a KiCad file."""
    for m in re.finditer(r"\n[\t ]{1,2}\(%s\b" % word, text):
        i = text.index("(", m.start()); d = 0; j = i; q = False
        while True:
            c = text[j]
            if q:
                if c == "\\": j += 1
                elif c == '"': q = False
            elif c == '"': q = True
            elif c == "(": d += 1
            elif c == ")":
                d -= 1
                if not d: break
            j += 1
        yield i, j + 1


def prop(b, name):
    m = re.search(PROP % name, b)
    return m.group(2) if m else None


def edit(b, want):
    """The block with its properties set.  A property that is missing is added as a hidden copy of "MPN"'s (the LCSC code of a part
    that was to be consigned)."""
    for name, v in want.items():
        if v is None or prop(b, name) == v:
            continue
        if prop(b, name) is None:
            m = re.search(r'\n([\t ]*)\(property "MPN" "', b)
            i = b.index("(", m.start()); d = 0; j = i
            while True:
                d += {"(": 1, ")": -1}.get(b[j], 0); j += 1
                if not d: break
            one = b[i:j].replace('(property "MPN" "%s"' % prop(b, "MPN"), '(property "%s" "%s"' % (name, v), 1)
            u = re.search(r'\(uuid "([0-9a-f-]+)"\)', one)
            if u:                                       # a uuid of its own, made from the old one
                import uuid
                one = one.replace(u.group(1), str(uuid.uuid5(uuid.UUID(u.group(1)), name)))
            b = b[:m.start()] + "\n" + m.group(1) + one + b[m.start():]
        else:
            b = re.sub(PROP % name, lambda m: m.group(1) + v + m.group(3), b, count=1)
    return b


SWAP, SWAP_REF = getattr(P, "BOM_SWAP", {}), getattr(P, "BOM_SWAP_REF", {})


def wanted(ref, mpn):
    r = SWAP_REF.get(ref)
    if r:
        return dict(LCSC=r[0], MPN=r[1], Value=r[2])
    s = SWAP.get(mpn)
    return dict(LCSC=s[0], MPN=s[1]) if s else None         # (once written, a part carries the new number and is not listed again)


def main(write):
    seen, asked, n = {}, {}, 0                              # asked: what each symbol wants, so that a footprint written before is still known by it
    for path, word, kind in [(p, "symbol", "symbol") for p in sorted(glob.glob(os.path.join(ROOT, "hardware", "*.kicad_sch")))] + [(os.path.join(ROOT, BI.PCB), "footprint", "footprint")]:
        text = open(path, encoding="utf-8").read(); out, last = [], 0
        for a, z in blocks(text, word):
            b = text[a:z]; ref = prop(b, "Reference")
            w = (wanted(ref, prop(b, "MPN")) or (asked.get(ref) if kind == "footprint" else None)) if ref else None
            if not w:
                continue
            seen.setdefault(ref, []).append(kind)
            asked.setdefault(ref, w)
            new = edit(b, w)
            if new != b:
                n += 1
                print("%-6s %-9s %s: %s" % (ref, kind, os.path.basename(path), ", ".join("%s %s -> %s" % (k, prop(b, k), v) for k, v in w.items() if prop(b, k) != v)))
            out += [text[last:a], new]; last = z
        if write and out:
            open(path, "w", encoding="utf-8").write("".join(out) + text[last:])
    bad = {r: k for r, k in seen.items() if sorted(k) != ["footprint", "symbol"]}
    print("fields_in_step: %d parts, %d blocks %s%s" % (len(seen), n, "changed" if write else "to change", "; NOT ONE SYMBOL AND ONE FOOTPRINT: %s" % bad if bad else ""))
    lost = sorted(set(SWAP_REF) - set(seen))
    if lost:
        print("fields_in_step: NOT ON THE BOARD: %s" % " ".join(lost))
    return 1 if bad or lost else 0


if __name__ == "__main__":
    sys.exit(main("--write" in sys.argv))
