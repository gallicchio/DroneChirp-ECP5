#!/usr/bin/env python3
"""Is the netlist the same circuit as a baseline?  For redrawing a schematic without changing it.

    python3 tools/netlist_same.py [BASE.net [NEW.net]]
    python3 tools/netlist_same.py --parts [FILE.net]     every part by sheet: ref, value, pin=net (for redrawing by hand)

BASE defaults to the committed hardware/checks/netlist.net (git show HEAD:...), NEW to the file on disk.
Both are reduced to a canonical form and compared:

    components   ref -> value, footprint, every field, the properties (dnp, exclude_from_bom...),
                 the library part, the sheet's NAME
    nets         name -> the set of (ref, pin, pin function, pin type), and the net class
    libparts     lib:part -> the set of (pin number, name, type)

Left out on purpose: the date, net codes (an ordering), and the symbols' UUIDs ("tstamps"), which the
generator derives from where a symbol is drawn.  The board carries no symbol paths (no `(path "/...")`
in the .kicad_pcb), and KiCad's parity check matches footprints by reference.

Exit status 0 when identical, 1 with a list of every difference otherwise.
"""
import os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from sexp import parse, kids, kid, val


def canon(text):
    doc = parse(text)[0]
    comps = {}
    for c in kids(kid(doc, "components"), "comp"):
        ref = val(kid(c, "ref"))
        fields = {}
        fl = kid(c, "fields")
        for f in kids(fl, "field") if fl else []:
            fields[val(kid(f, "name"))] = val(f, 2) if len(f) > 2 else ""
        props = {}
        for p in kids(c, "property"):
            nm = kid(p, "name")
            if nm:
                props[val(nm)] = val(kid(p, "value")) if kid(p, "value") else ""
        ls, sp = kid(c, "libsource"), kid(c, "sheetpath")
        assert ref not in comps, "reference %s twice in the netlist" % ref
        comps[ref] = dict(value=val(kid(c, "value")), footprint=val(kid(c, "footprint")) if kid(c, "footprint") else "",
                          fields=tuple(sorted(fields.items())), props=tuple(sorted(props.items())),
                          lib=(val(kid(ls, "lib")), val(kid(ls, "part"))) if ls else None,
                          sheet=val(kid(sp, "names")) if sp else None,
                          units=len(kids(kid(c, "units"), "unit")) if kid(c, "units") else 0)
    nets = {}
    for n in kids(kid(doc, "nets"), "net"):
        name = val(kid(n, "name"))
        nodes = set()
        for x in kids(n, "node"):
            nodes.add((val(kid(x, "ref")), val(kid(x, "pin")),
                       val(kid(x, "pinfunction")) if kid(x, "pinfunction") else "",
                       val(kid(x, "pintype")) if kid(x, "pintype") else ""))
        assert name not in nets, "net %s twice in the netlist" % name
        nets[name] = (frozenset(nodes), val(kid(n, "class")) if kid(n, "class") else "")
    libs = {}
    for lp in kids(kid(doc, "libparts"), "libpart"):
        pins = kid(lp, "pins")
        libs[(val(kid(lp, "lib")), val(kid(lp, "part")))] = frozenset(
            (val(kid(p, "num")), val(kid(p, "name")), val(kid(p, "type"))) for p in (kids(pins, "pin") if pins else []))
    return comps, nets, libs


def diff(a, b):
    out = []
    (ca, na, la), (cb, nb, lb) = a, b
    for r in sorted(set(ca) | set(cb)):
        if r not in cb:
            out.append("component %s: gone" % r)
        elif r not in ca:
            out.append("component %s: new" % r)
        elif ca[r] != cb[r]:
            for k in ca[r]:
                if ca[r][k] != cb[r][k]:
                    out.append("component %s: %s %r -> %r" % (r, k, ca[r][k], cb[r][k]))
    pin_net_a = {(n[0], n[1]): name for name, (nodes, _) in na.items() for n in nodes}
    pin_net_b = {(n[0], n[1]): name for name, (nodes, _) in nb.items() for n in nodes}
    for name in sorted(set(na) | set(nb)):
        if name not in nb:
            out.append("net %s: gone (its %d pins now on: %s)" % (name, len(na[name][0]), sorted({pin_net_b.get((n[0], n[1]), "(nothing)") for n in na[name][0]})[:4]))
        elif name not in na:
            out.append("net %s: new (its %d pins were on: %s)" % (name, len(nb[name][0]), sorted({pin_net_a.get((n[0], n[1]), "(nothing)") for n in nb[name][0]})[:4]))
        elif na[name] != nb[name]:
            gone, new = na[name][0] - nb[name][0], nb[name][0] - na[name][0]
            if gone or new:
                out.append("net %s: lost %s, gained %s" % (name, sorted("%s.%s" % n[:2] for n in gone)[:8], sorted("%s.%s" % n[:2] for n in new)[:8]))
            if na[name][1] != nb[name][1]:
                out.append("net %s: class %r -> %r" % (name, na[name][1], nb[name][1]))
    for p in sorted(set(la) | set(lb)):
        if la.get(p) != lb.get(p):
            out.append("libpart %s:%s: pins differ (%s)" % (p[0], p[1], sorted((la.get(p) or set()) ^ (lb.get(p) or set()))[:6]))
    return out


def parts(text):
    """Every part by sheet with the net on each pin: what a redraw must reproduce."""
    import re
    doc = parse(text)[0]
    pin = {}
    for n in kids(kid(doc, "nets"), "net"):
        nm = val(kid(n, "name")).split("/")[-1]
        for x in kids(n, "node"):
            pin.setdefault(val(kid(x, "ref")), {})[val(kid(x, "pin"))] = nm
    by = {}
    for c in kids(kid(doc, "components"), "comp"):
        by.setdefault(val(kid(kid(c, "sheetpath"), "names")), []).append((val(kid(c, "ref")), val(kid(c, "value"))))

    def key(r):
        m = re.match(r"([A-Za-z#_]+)(\d+)", r)
        return (int(m.group(2)) // 100, m.group(1), int(m.group(2))) if m else (0, r, 0)
    for sheet, lst in by.items():
        print("=== %s (%d parts)" % (sheet, len(lst)))
        for ref, v in sorted(lst, key=lambda t: key(t[0])):
            items = sorted(pin.get(ref, {}).items(), key=lambda t: (len(t[0]), t[0]))
            if len(items) <= 6:
                print("%-7s %-22s %s" % (ref, v, "  ".join("%s=%s" % kv for kv in items)))
            else:
                print("%-7s %-22s (%d pins)" % (ref, v, len(items)))
                for i in range(0, len(items), 8):
                    print("          " + "  ".join("%s=%s" % kv for kv in items[i:i + 8]))


def main():
    args = sys.argv[1:]
    if args and args[0] == "--parts":
        src = args[1] if len(args) > 1 else None
        text = open(src, encoding="utf-8").read() if src else subprocess.run(
            ["git", "-C", ROOT, "show", "HEAD:hardware/checks/netlist.net"], capture_output=True, text=True, check=True).stdout
        parts(text)
        return 0
    new = args[1] if len(args) > 1 else os.path.join(ROOT, "hardware", "checks", "netlist.net")
    if args:
        base = open(args[0], encoding="utf-8").read()
        base_name = args[0]
    else:
        base = subprocess.run(["git", "-C", ROOT, "show", "HEAD:hardware/checks/netlist.net"], capture_output=True, text=True, check=True).stdout
        base_name = "HEAD:hardware/checks/netlist.net"
    a, b = canon(base), canon(open(new, encoding="utf-8").read())
    d = diff(a, b)
    for m in d[:200]:
        print("  ", m)
    pins = sum(len(v[0]) for v in b[1].values())
    print("netlist_same: %d components, %d nets, %d pins on nets, %d library parts against %s: %s"
          % (len(b[0]), len(b[1]), pins, len(b[2]), base_name, "IDENTICAL" if not d else "%d DIFFERENCES" % len(d)))
    return 1 if d else 0


if __name__ == "__main__":
    sys.exit(main())
