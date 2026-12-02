"""Gate: no planned-lane net in pieces (the coordinator, 2026-12-01: REFCLK and REFCLK1, U104's outputs, were open on
one leg each on la10_k2 s2 and la10_p1, among the router's leftovers; a fast pair that is a planned lane is whole on
the planned board, before any routing, or the build fails here).
    python3 tools/route_lane_gate.py PIECES.txt [LANES.json] [--all] [--board BOARD.kicad_pcb] [--json OUT]
PIECES.txt: tools/route_pieces.py's output for the board ("net groups pads" for every net in more than one group).
LANES.json: the lane table the board was built with (default gen/lanes.json beside this tools/).
Gated: every pair lane's two nets, the table's "pre" nets, and a single-net lane marked "whole": true; with --all (a
routed board) every lane's nets.  Exit 1 on any in pieces.  (Layout agent 11.)
(ECP5 layout agent 12's gates helper, 2026-12-01) and the table's "whole": [net, ...], nets planned outside the lanes
that must be whole on the planned board too (the short pairs after U104's DC blocks, when they are planned); a "pre"
that is not a list ("all": every late plan entry) names no net, and is said so, not read letter by letter (it had
gated the three "nets" a, l, l).
--board (the coordinator, 2026-12-01): both legs of every pair lane carry the same number of vias (gated); each leg's
vias are listed with their positions (board mm) and the layers they join, and each pair's layer changes are counted
(the aim on a planned lane is two: reported, not gated).  U104's OUT3 and OUT0 had come out 4/3 and 5/4."""
import sys, os, json
a = [x for i, x in enumerate(sys.argv) if i and not x.startswith("--") and sys.argv[i - 1] not in ("--board", "--json")]
here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
table = a[1] if len(a) > 1 else os.path.join(here, "gen", "lanes.json")
if not os.path.exists(table):
    print("lane gate: no lane table (%s): nothing gated" % os.path.relpath(table))
    sys.exit(0)
pieces = {}
for l in open(a[0]):
    f = l.split()
    if len(f) >= 3 and f[-1].isdigit() and f[-2].isdigit():
        pieces[" ".join(f[:-2])] = (int(f[-2]), int(f[-1]))
spec = json.load(open(table))
rows, bad = [], 0
for lane in spec["lanes"]:
    nets = lane["pair"] if "pair" in lane else [lane["net"]]
    gated = "pair" in lane or lane.get("whole") or "--all" in sys.argv
    for n in nets:
        g = pieces.get(n.split("/")[-1])
        st = "whole" if not g else "IN %d PIECES (%d pads)" % g
        if g and gated:
            bad += 1
        rows.append((lane["name"], n, st, gated))
pre = spec.get("pre", [])
if isinstance(pre, str):
    print("   pre: %r names no net (every late plan entry is laid before the lanes): its nets are gated only by name" % pre)
    pre = []
for key, names in (("pre", pre), ("whole", spec.get("whole", []))):
    for n in names:
        g = pieces.get(n.split("/")[-1])
        if g:
            bad += 1
        rows.append((key, n, "whole" if not g else "IN %d PIECES (%d pads)" % g, True))
for name, n, st, gated in rows:
    if st != "whole":
        print("   %-10s %-28s %s%s" % (name, n, st, "" if gated else "  (not gated: left to the local pass)"))
vbad, vrows = 0, []
if "--board" in sys.argv:
    # (ECP5 layout agent 12's gates helper) each pair lane's vias, leg by leg, from the board's own copper
    import math
    sys.path[:0] = [os.path.join(here, "sim"), os.path.join(here, "tools"), os.path.join(here, "gen")]
    import extract_rf as X
    import board_frame as BF
    import board_info as BI
    bpath = sys.argv[sys.argv.index("--board") + 1]
    B = X.load(bpath)
    ox, oy = BF.origin(bpath, BI)
    sx, sy = B.get("page_shift", (0.0, 0.0))
    shn = lambda n: (n or "").split("/")[-1]
    vias, segs = {}, {}
    for v in B["vias"]:
        vias.setdefault(shn(v["net"]), []).append(v)
    for s in B["segs"]:
        segs.setdefault(shn(s["net"]), []).append(s)
    padsby = {}
    for (ref, num), q in B["pads"].items():
        padsby.setdefault(shn(q.get("net")), []).append((q, B["fps"][ref]["layer"]))
    order = [L for L in ("F.Cu", "In1.Cu", "In2.Cu", "In3.Cu", "In4.Cu", "In5.Cu", "In6.Cu", "B.Cu")]

    def joined(v, net):
        r = v["size"] / 2 + 0.01
        J = {s["layer"] for s in segs.get(net, ()) for e in (s["a"], s["b"]) if math.hypot(e[0] - v["x"], e[1] - v["y"]) <= r}
        for q, lay in padsby.get(net, ()):
            if q.get("type", "smd") in ("smd", "connect") and abs(q["x"] - v["x"]) <= q["w"] / 2 + r and abs(q["y"] - v["y"]) <= q["h"] / 2 + r:
                J.add(lay)
        return sorted(J, key=lambda L: order.index(L) if L in order else 9)

    for lane in spec["lanes"]:
        if "pair" not in lane:
            continue
        legs = []
        for n in lane["pair"]:
            net = n.split("/")[-1]
            vs = sorted(vias.get(net, []), key=lambda v: (v["y"], v["x"]))
            legs.append((net, [(round(v["x"] + sx - ox, 2), round(v["y"] + sy - oy, 2), "-".join(L.split(".")[0] for L in joined(v, net)))
                               for v in vs]))
        counts = [len(vs) for _, vs in legs]
        changes = max(sum(1 for _, _, j in vs if "-" in j) for _, vs in legs)
        same = counts[0] == counts[1]
        vbad += 0 if same else 1
        vrows.append(dict(lane=lane["name"], counts=counts, changes=changes, legs=legs))
        print("   %-10s vias %d / %d%s; layer changes %d%s" % (lane["name"], counts[0], counts[1],
              "" if same else "  UNEQUAL", changes, "" if changes == 2 else " (the aim is 2)"))
        for net, vs in legs:
            print("      %-28s %s" % (net, "  ".join("(%.2f, %.2f) %s" % v for v in vs) or "no via"))
    print("lane gate, vias: %d pair lanes, %d with unequal via counts on their two legs -> %s" % (
        len(vrows), vbad, "FAIL" if vbad else "PASS"))
    bad += vbad
n_g = sum(1 for r in rows if r[3])
print("lane gate (%s): %d nets of %d lanes%s gated, %d in pieces%s -> %s" % (
    os.path.basename(table), n_g, len(spec["lanes"]), " and its \"whole\" list" if spec.get("whole") else "", bad - vbad,
    "" if "--board" not in sys.argv else "; %d pair lanes with unequal via counts" % vbad, "FAIL" if bad else "PASS"))
if "--json" in sys.argv:
    json.dump(dict(table=table, gated=n_g, bad=bad, rows=rows, vias=vrows), open(sys.argv[sys.argv.index("--json") + 1], "w"), indent=1)
sys.exit(1 if bad else 0)
