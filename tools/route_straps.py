#!/usr/bin/env python3
"""route_straps.py [NETLIST] [--plant]: every configuration strap of the FPGA against its limit (gen/parts.STRAPS, from Lattice's
configuration guide TN-02039, 4.6.1), with the values the ORDER takes (gen/parts.BOM_SWAP_REF).  --plant tries it on three faults.
A strap's limit is in the configuration guide, not in the pin's logic levels: 1 k to ground had passed every level check."""
import os, re, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, "tools"), os.path.join(ROOT, "gen")]
import parts
from sexp import parse, kids, kid, val


def ohm(v):
    m = re.match(r"([\d.]+)\s*([kKmMrR]?)(\d*)", v); u = m[2].lower()
    return float(m[1] + ("." + m[3] if m[3] else "")) * {"k": 1e3, "m": 1e6}.get(u, 1.0)


def read(path):
    d = parse(open(path, encoding="utf-8").read())[0]
    value = {val(kid(c, "ref")): val(kid(c, "value")) for c in kids(kid(d, "components"), "comp")}
    return value, {val(kid(n, "name")): [(val(kid(x, "ref")), val(kid(x, "pin"))) for x in kids(n, "node")] for n in kids(kid(d, "nets"), "net")}


def check(value, nets, straps, swap):
    bad = []
    for s, (rail, most) in straps.items():
        name = [n for n in nets if n.split("/")[-1] == s]
        rs = [r for n in name for r, _ in nets[n] if r[0] == "R"]
        far = [n for r in rs for n in nets if n not in name and any(x == r for x, _ in nets[n])]
        v = [ohm(swap[r][2] if r in swap else value[r]) for r in rs]
        ok = len(rs) == 1 and far == [rail] and v[0] <= most
        print("%s %s: %s to %s, %s ohm (at most %g to %s)" % ("PASS" if ok else "FAIL", s, " ".join(rs) or "no resistor", " ".join(far) or "nothing", " ".join("%g" % x for x in v) or "-", most, rail))
        bad += [] if ok else [s]
    return bad


def main(a):
    value, nets = read(next((x for x in a if not x.startswith("-")), os.path.join(ROOT, "hardware", "checks", "netlist.net")))
    if "--plant" in a:
        faults = [("the netlist's own 1 k", parts.STRAPS, {}), ("a strap to the wrong rail", dict(parts.STRAPS, CFG1=("GND", 4700)), parts.BOM_SWAP_REF),
                  ("a strap that is not there", dict(parts.STRAPS, CFG9=("GND", 500)), parts.BOM_SWAP_REF)]
        r = [(w, bool(check(value, nets, s, x))) for w, s, x in faults]
        for w, seen in r: print("planted: %s: %s" % (w, "refused" if seen else "NOT SEEN"))
        return 0 if all(s for _, s in r) else 1
    bad = check(value, nets, parts.STRAPS, parts.BOM_SWAP_REF)
    print("route_straps: %s" % ("FAIL " + " ".join(bad) if bad else "PASS, %d straps" % len(parts.STRAPS)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
