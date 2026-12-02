#!/usr/bin/env python3
"""Freeze the schematic's netlist and library as a numbered revision for the layout, with its diff against the last.

    python3 tools/netlist_freeze.py rp14 rp13 ["one line saying what the revision is"]

Copies hardware/checks/netlist.net and hardware/lib/ (the symbols, footprints and 3D shapes) into
build/frozen_hw_<NEW>/, as the earlier revisions were made by hand, and writes beside them:

    <NEW>_vs_<OLD>.txt       parts removed and added (each new part with its value, footprint, LCSC code and every
                             pin's net), the pins of kept parts whose net changed, and the kept parts whose value,
                             footprint, DNP flag or fields changed
    netlist_same_full.txt    tools/netlist_same.py's whole comparison

It refuses to overwrite a revision that exists.  Run the gates first (tools/sch_gates.sh): this only copies and compares.
The README.txt (what the revision is for, and where each new part stands) is written by hand beside them.
"""
import os, re, shutil, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from sexp import parse, kids, kid, val


def read(path):
    doc = parse(open(path, encoding="utf-8").read())[0]
    comps = {}
    for c in kids(kid(doc, "components"), "comp"):
        f = {}
        fl = kid(c, "fields")
        for x in kids(fl, "field") if fl else []:
            f[val(kid(x, "name"))] = val(x, 2) if len(x) > 2 else ""
        props = [val(kid(q, "name")) for q in kids(c, "property")]
        comps[val(kid(c, "ref"))] = (val(kid(c, "value")), (val(kid(c, "footprint")) or "").split(":")[-1], f, "dnp" in props)
    pin = {}
    for n in kids(kid(doc, "nets"), "net"):
        for x in kids(n, "node"):
            pin[(val(kid(x, "ref")), val(kid(x, "pin")))] = val(kid(n, "name"))
    return comps, pin


def key(r):
    return (re.sub(r"\d", "", r), int(re.sub(r"\D", "", r) or 0))


def short(n):
    return n.split("/")[-1]


def diff(old, new, a_name, b_name, what):
    (a, pa), (b, pb) = read(old), read(new)
    out = ["%s against %s%s.  The full comparison is netlist_same_full.txt beside this file." % (b_name, a_name, ": " + what if what else ""), ""]
    gone, added = sorted(set(a) - set(b), key=key), sorted(set(b) - set(a), key=key)
    out.append("parts removed (%d): %s" % (len(gone), " ".join(gone) or "none"))
    out.append("parts added (%d): %s" % (len(added), " ".join(added) or "none"))
    out += ["", "new parts: reference, value, footprint, LCSC, fitted or not, and each pin's net"]
    for r in added:
        v, fp, f, dnp = b[r]
        pins = sorted(((p, n) for (rr, p), n in pb.items() if rr == r), key=lambda x: (len(x[0]), x[0]))
        out.append("  %-6s %-10s %-52s %-9s %s" % (r, v, fp, f.get("LCSC", ""), "DNP" if dnp else "fitted"))
        out.append("         " + "  ".join("%s=%s" % (p, short(n)) for p, n in pins))
    out += ["", "pins of kept parts whose net changed:"]
    k = 0
    for rp in sorted(pa, key=lambda x: (key(x[0]), x[1])):
        if rp in pb and pa[rp] != pb[rp]:
            out.append("  %s.%s: %s -> %s" % (rp[0], rp[1], short(pa[rp]), short(pb[rp])))
            k += 1
    out.append("%d pin changes on kept parts; %d -> %d pins on nets; %d -> %d parts" % (k, len(pa), len(pb), len(a), len(b)))
    out += ["", "kept parts whose value, footprint, DNP flag or fields changed:"]
    n = 0
    for r in sorted(set(a) & set(b), key=key):
        if a[r] != b[r]:
            n += 1
            d = [x for x in sorted(set(a[r][2]) | set(b[r][2])) if a[r][2].get(x) != b[r][2].get(x)]
            core = "" if a[r][:2] + (a[r][3],) == b[r][:2] + (b[r][3],) else "value/footprint/DNP %r -> %r" % (a[r][:2] + (a[r][3],), b[r][:2] + (b[r][3],))
            out.append("  %s (%s): %s" % (r, b[r][0], "; ".join([core] * bool(core) + ["field %s: %r -> %r" % (x, a[r][2].get(x), b[r][2].get(x)) for x in d])))
    if not n:
        out.append("  none")
    return "\n".join(out) + "\n"


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    new, old, what = argv[0], argv[1], (argv[2] if len(argv) > 2 else "")
    dn, do = (os.path.join(ROOT, "build", "frozen_hw_" + x) for x in (new, old))
    if os.path.exists(dn):
        print("%s exists: a frozen revision is not overwritten" % os.path.relpath(dn, ROOT))
        return 1
    os.makedirs(os.path.join(dn, "lib"))
    shutil.copy(os.path.join(ROOT, "hardware", "checks", "netlist.net"), os.path.join(dn, "netlist.net"))
    lib = os.path.join(ROOT, "hardware", "lib")
    for name in sorted(os.listdir(lib)):
        if name.endswith((".kicad_sym", ".pretty", ".3dshapes")):
            src = os.path.join(lib, name)
            (shutil.copytree if os.path.isdir(src) else shutil.copy)(src, os.path.join(dn, "lib", name))
    text = diff(os.path.join(do, "netlist.net"), os.path.join(dn, "netlist.net"), old, new, what)
    open(os.path.join(dn, "%s_vs_%s.txt" % (new, old)), "w").write(text)
    r = subprocess.run([sys.executable, os.path.join(HERE, "netlist_same.py"), os.path.join(do, "netlist.net"),
                        os.path.join(dn, "netlist.net")], capture_output=True, text=True)
    open(os.path.join(dn, "netlist_same_full.txt"), "w").write(r.stdout + r.stderr)
    md5 = subprocess.run(["md5sum", os.path.join(dn, "netlist.net")], capture_output=True, text=True).stdout[:8]
    print(text.split("\n\nnew parts")[0])
    print("frozen: %s (netlist.net md5 %s)" % (os.path.relpath(dn, ROOT), md5))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
