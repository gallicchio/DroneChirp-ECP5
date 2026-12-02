#!/usr/bin/env python3
"""(Layout agent 8, 2026-11-27) tools/route_kinds.py <seed dir> [<seed dir> ...] [--json OUT]

The nets a routed board leaves in pieces, by kind, as the Plan B analyst's mechanism.json (build/la7/planb/table.md):
  R  a rail (+*, GND)
  Pr a pair leg (_P/_N, U103-Q0/Q2 and their _N)
  L  long: a DRC gap over 30 mm (budget-limited, or walled far from its pads)
  P  pin-walled: the first pass walled it within 300 steps of its own pad, or it is HARD in negotiation with gaps
     under 5 mm
  C  churn / pocket contention: whole in some negotiation round and ripped later as a victim, or not P/L
Per net: kind, cluster (build/la7/planb/clusters.py's boxes), longest gap (mm), first-pass line, last neg line.
Input: <seed>/drc.json (or <seed>/gates/drc.json), <seed>/log.txt.  Board frame = KiCad page less the seed board's own origin (tools/board_frame.py).
"""
import collections, json, math, os, re, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "gen"))
import board_info as BI
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import board_frame as BF            # (Layout agent 11, 2026-12-01: each board file is asked where it sits on its page)


def _origin(d):
    pcb = next((p for p in (os.path.join(d, "DroneChirp-ECP5.kicad_pcb"), os.path.join(os.path.dirname(d), "DroneChirp-ECP5.kicad_pcb"))
                if os.path.exists(p)), None)
    return BF.origin(pcb, BI) if pcb else BI.ORIGIN
BOXES = [
    ("USB", 30, -80, 58, -55), ("PHY/RJ45", 58, -80, 80, -44), ("W power chain", 0, -80, 30, -29),
    ("W power chain", 30, -60, 35.5, -34), ("FPGA under BGA", 33.5, -22, 48.5, -7),
    ("FPGA N / SDRAM river", 33.5, -55, 56, -22), ("FPGA W / eMMC / TELEM", 0, -34, 33.5, 13),
    ("FPGA S / SerDes", 30, -7, 56, 13), ("E face power", 48.5, -44, 80, 13), ("cold end", 0, 13, 80, 24),
    ("cold slot", 0, 24, 80, 27), ("GNSS strip / FF row", 0, 27, 80, 62.5), ("clock column", 26, 62.5, 54, 141.3),
    ("zone banks / RF", 0, 62.5, 80, 141.3), ("far end", 0, 141.3, 80, 160)]
PAIR_RE = re.compile(r"(_[PN]\)?$)|(-Q[0-9](_N)?\)?$)")


def box(x, y):
    for name, x0, y0, x1, y1 in BOXES:
        if x0 <= x < x1 and y0 <= y < y1:
            return name
    return "?"


def short(n):
    return n.split("/")[-1]


def net_of(desc):
    m = re.search(r"\[([^\]]*)\]", desc)
    return short(m.group(1)) if m else "?"


def one(d):
    ORG = _origin(d)
    drc = next((p for p in (os.path.join(d, "drc.json"), os.path.join(d, "gates", "drc.json")) if os.path.exists(p)), None)
    gaps = collections.defaultdict(list)
    if drc:
        for u in json.load(open(drc)).get("unconnected_items", []):
            it = u["items"]
            if len(it) < 2:
                continue
            n = net_of(it[0]["description"])
            a = (it[0]["pos"]["x"] - ORG[0], it[0]["pos"]["y"] - ORG[1])
            b = (it[1]["pos"]["x"] - ORG[0], it[1]["pos"]["y"] - ORG[1])
            gaps[n].append((math.hypot(a[0] - b[0], a[1] - b[1]), a, b))
    pcb = os.path.join(d, "DroneChirp-ECP5.kicad_pcb")
    nets = set(short(x) for x in re.findall(r'\(net (?:\d+ )?"([^"]*)"\)', open(pcb).read())) if os.path.exists(pcb) else set()

    def is_pair(n):
        m = re.match(r"(.*)_([PN])(\)?)$", n)
        if m:
            return (m.group(1) + "_" + ("N" if m.group(2) == "P" else "P") + m.group(3)) in nets
        m = re.match(r"(.*-Q[0-9])(_N)?(\)?)$", n)
        if m:
            return (m.group(1) + ("" if m.group(2) else "_N") + m.group(3)) in nets
        return False
    log = open(os.path.join(d, "log.txt"), errors="replace").read().splitlines()
    first, neg, whole_once, final = {}, {}, set(), None
    for l in log:
        m = re.match(r"\s+FIRST PASS (\S+): (.*)", l)
        if m:
            first[short(m.group(1))] = m.group(2)
        m = re.search(r"neg (\S+): (whole|in pieces)(.*)", l)
        if m:
            n = short(m.group(1))
            neg[n] = m.group(2) + m.group(3)
            if m.group(2) == "whole":
                whole_once.add(n)
        m = re.search(r"(\d+) in pieces(?: after| at the end|$|;)", l)
        if m and l.startswith("router:"):
            final = int(m.group(1))
    rows = []
    for n, g in gaps.items():
        L = max(x[0] for x in g)
        mid = max(g)[1]
        cl = box(*mid)
        fp = first.get(n, "")
        st = re.search(r"walled in \((\d+) steps\)", fp)
        if n.startswith("+") or n == "GND":
            k = "R"
        elif is_pair(n):
            k = "Pr"
        elif L > 30:
            k = "L"
        elif n in whole_once:
            k = "C"
        elif (st and int(st.group(1)) <= 300) or ("HARD" in neg.get(n, "") and L < 5):
            k = "P"
        else:
            k = "C"
        rows.append((k, cl, n, round(L, 1), len(g), fp[:60], neg.get(n, "")[:70]))
    return final, sorted(rows)


def main():
    a = sys.argv[1:]
    out = None
    if "--json" in a:
        i = a.index("--json"); out = a[i + 1]; del a[i:i + 2]
    allr = {}
    for d in a:
        final, rows = one(d)
        allr[d] = rows
        c = collections.Counter(r[0] for r in rows)
        sig = sum(v for k, v in c.items() if k != "R")
        print("== %s: %d nets with DRC gaps (log: %s in pieces); signals %d: P %d, C %d, L %d, pairs %d; rails %d" %
              (d, len(rows), final, sig, c["P"], c["C"], c["L"], c["Pr"], c["R"]))
        bycl = collections.defaultdict(list)
        for r in rows:
            bycl[r[1]].append("%s:%s" % (r[0], r[2]))
        for cl, v in sorted(bycl.items(), key=lambda kv: -len(kv[1])):
            print("   %-22s %2d  %s" % (cl, len(v), " ".join(v)))
    if out:
        json.dump(allr, open(out, "w"), indent=0)


if __name__ == "__main__":
    main()
