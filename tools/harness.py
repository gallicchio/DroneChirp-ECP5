#!/usr/bin/env python3
"""harness.py - write build/harness.json (docs/PARITY.md section 4, item P22) from this board's netlist.

    python3 tools/harness.py

Each drone-facing connector is named by its function (tools/parity_manifest.json "harness_connectors"); its pins
carry function names from our board's side.  The board-specific part, which reference and which net is which function,
is tools/harness_config.py (forked); this file is the same in both repos.  Every pin's net is checked against the
config's pattern, so a renumbered or rewired schematic fails here rather than writing a wrong harness.
"""
import json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import pin_audit as PA
import harness_config as HC


def main():
    comps, nets, pins = PA.read_netlist(os.path.join(ROOT, HC.NETLIST))
    out, problems = {}, []
    for func, (ref, part, want) in HC.CONNECTORS.items():
        if ref not in comps:
            problems.append("%s: %s is not in the netlist" % (func, ref))
            continue
        got = {p: n.split("/")[-1] for (r, p), (n, f, t) in pins.items() if r == ref}
        row = {}
        for pin, (pattern, name) in want.items():
            net = got.get(pin)
            if net is None or not re.search(pattern, net):
                problems.append("%s: %s pin %s is on %s, wanted /%s/" % (func, ref, pin, net, pattern))
            row[pin] = name
        out[func] = dict(refdes=ref, part=part, pins=row)
    if problems:
        print("\n".join("harness: " + p for p in problems))
        return 1
    path = os.path.join(ROOT, "build", "harness.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    json.dump({"connectors": out}, open(path, "w"), indent=1, sort_keys=True)
    print("harness: %d connectors -> build/harness.json" % len(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
