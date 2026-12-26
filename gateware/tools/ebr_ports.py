#!/usr/bin/env python3
"""Every block RAM of a build: which clock reads or writes each port, and what drives the port's enable.

    python3 tools/ebr_ports.py [build/45F_5g/gateware/dronechirp.json]        exit 1 if the rule below is broken

The rule (cores/memgate.py, README section 20): a port on the DCU's clock (dp) that only reads must have its enable (CEA,
CEB) driven by a flip-flop with an asynchronous clear, itself on dp: MemGate's.  An enable tied high is the fault of the
gateware before 2026-12-25.  Ports that write on dp (the capture FIFOs) hold nothing that outlives a reset.
Read from Yosys's netlist, so it is what was placed, not what the source says.  build.py runs it after each synthesis.
"""
import json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))


def ports(path):
    """[(memory, blocks, port, clock, enable driver, writes, preloaded)] of the top module."""
    mods = json.load(open(path))["modules"]
    top = next(m for m in mods.values() if m["attributes"].get("top"))
    names, driver = {}, {}
    for n, x in top["netnames"].items():
        for b in x["bits"]:
            if isinstance(b, int) and (b not in names or (x.get("hide_name", 0), len(n)) < names[b][0]):
                names[b] = ((x.get("hide_name", 0), len(n)), n)
    for c in top["cells"].values():
        if c["type"] == "TRELLIS_FF":
            driver[c["connections"]["Q"][0]] = c
    rows = {}
    for n, c in top["cells"].items():
        if c["type"] not in ("DP16KD", "PDPW16KD"):
            continue
        con, par = c["connections"], c["parameters"]
        name = re.sub(r"(\.\d+)+$", "", n)
        init = any("1" in str(v) for k, v in par.items() if k.startswith("INITVAL"))
        for p in "AB":
            clk, ce, we = con[f"CLK{p}"][0], con[f"CE{p}"][0], con[f"WE{p}"][0]
            if not isinstance(clk, int):
                continue                                                   # the port is not used
            if isinstance(ce, int):
                ff = driver.get(ce)
                gate = ff is not None and ff["parameters"].get("SRMODE") == "ASYNC" and ff["connections"]["CLK"][0] == clk
                en = names[ce][1] if not gate else "MemGate's flip-flop"
            else:
                en, gate = {"1": "always on", "0": "off"}.get(ce, ce), False
            key = (name, p, names[clk][1], en, we != "0", init, gate)
            rows[key] = rows.get(key, 0) + 1
    return rows


def problems(path):
    rows = ports(path)
    on_dp = [k for k in rows if k[2].endswith("dp_clk")]
    bad = [f"{k[0]} port {k[1]}: read on {k[2]}, enable {k[3]}" for k in on_dp if not k[4] and not k[6]]
    return bad if on_dp else ["no block RAM on dp found: the clock's name has changed"]


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "build", "45F_5g", "gateware", "dronechirp.json")
    print(f"{'memory':42s} {'port':4s} {'blocks':>6s}  {'clock':10s} {'':6s} {'loaded with':12s} enable")
    for (name, p, clk, en, wr, init, gate), n in sorted(ports(path).items(), key=lambda x: (x[0][2], x[0][0], x[0][1])):
        print(f"{name:42s} {p:4s} {n:6d}  {clk:10s} {'writes' if wr else 'reads':6s} {'the bitstream' if init else '':13s} {en}")
    bad = problems(path)
    print("\n".join("FAIL " + b for b in bad) or "PASS: every port that reads on dp has MemGate's enable")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
