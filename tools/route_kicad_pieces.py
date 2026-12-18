#!/usr/bin/env python3
"""route_kicad_pieces.py BOARD [--rules DIR] [--refill] [--json OUT] [--nets A,B] [--router REPORT] [--base JSON]

(Pod agent 24, 2026-12-18: the pod's tools/rc3/kicad_pieces.py, ported for the ECP5; forked under tools/route_*)

KiCad's own count of nets in pieces: kicad-cli's DRC on BOARD, staged in a scratch directory beside the .kicad_pro and
.kicad_dru from DIR (default BOARD's directory), so the fill and the rules are the run's.  Its unconnected items are
grouped by net.  The router's count (gen/board.py's route_report.json, "unrouted") is taken before tidy and the refill
and cannot see a link they make or remove; this one is the board as it will be made.  --refill fills the zones first
(a board saved before its fill: the router's first.kicad_pcb and neg.kicad_pcb).

Every net on BOARD's pads is counted from the file itself (tools/sexp.py), so the line says how many nets the DRC saw
and how many of them are in pieces.  KiCad's ratsnest is read too (its Python: the same connectivity, no limit), and
its count of links must equal the DRC's.  The DRC lists at most 499 unconnected items (KiCad's EXTENDED_ERROR_LIMIT;
la12q_v6h has more): then each net's count is KiCad's connectivity (its connected pieces, less one: on c3s1 this is
the DRC's count for every net but the two with zones), which counts the islands of one zone as one piece, and the line
says how many of the ratsnest's links that leaves to the zone nets.
A run that measured nothing fails (exit 1): no net on the board's pads, no DRC report, a report without unconnected
items or with them ignored, a link whose net is not one of the board's, no ratsnest, or a ratsnest that disagrees.

--router REPORT  compares with the router's own count: the nets only KiCad has in pieces, only the router has, and
                 those both have with different link counts (the router counts ratsnest links per net too).
--base JSON      an earlier run's --json: exit 3 when any net has more links now than then, or a new net is in pieces.
--json OUT       {"board", "nets", "nets_2pad", "total" (the ratsnest's links), "capped" (the DRC hit its limit),
                 "links": {net: links}, "in_pieces": {net: [[x, y, description], ...] per link the DRC listed}}

Exit status: 0 measured, 1 measured nothing, 2 usage, 3 worse than --base."""
import collections, json, os, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import kienv
from sexp import parse, kids, kid

NAME = "DroneChirp-ECP5"
DRC_LIMIT = 499     # KiCad's DRC stops listing unconnected items here (drc_engine.cpp's EXTENDED_ERROR_LIMIT)


def board_nets(board):
    """{net name: pads} for every net on BOARD's pads (KiCad 10 keeps no net table: each pad carries its net's name)"""
    doc = parse(open(board, encoding="utf-8").read())[0]
    n = collections.Counter()
    for f in kids(doc, "footprint"):
        for p in kids(f, "pad"):
            e = kid(p, "net")
            if e is not None and len(e) > 1 and e[-1][1]:
                n[e[-1][1]] += 1
    return n


_ESC = (("{slash}", "/"), ("{backslash}", "\\"), ("{lt}", "<"), ("{gt}", ">"), ("{colon}", ":"),
        ("{dblquote}", '"'), ("{quote}", "'"), ("{tab}", "\t"), ("{return}", "\n"), ("{brace}", "{"))


def _aliases(names):
    """{name as the DRC prints it: name as the file holds it}: the file escapes a net name's "/" as {slash} (and so
    on), the DRC's descriptions print it plain (la12q_v6h: Net-(U405-NR{slash}SS) is "[Net-(U405-NR/SS)]").  A plain
    form two nets share is left out (it would be ambiguous); the escaped form always maps to itself."""
    plain = collections.defaultdict(set)
    for n in names:
        u = n
        for a, b in _ESC:
            u = u.replace(a, b)
        plain[u].add(n)
    al = {u: next(iter(ns)) for u, ns in plain.items() if len(ns) == 1}
    al.update((n, n) for n in names)
    return al


def _net_of(desc, names):
    """the net in a DRC item's "[NET]": the first bracketed span that is one of the board's nets (a name may hold
    brackets of its own), as the board's file names it, else None.  names: _aliases' map"""
    for i, c in enumerate(desc):
        if c != "[":
            continue
        j = desc.find("]", i + 1)
        while j >= 0:
            if desc[i + 1:j] in names:
                return names[desc[i + 1:j]]
            j = desc.find("]", j + 1)
    return None


def helper(board, out, refill, pernet):
    """(run under KiCad's Python) KiCad's own connectivity on BOARD: the ratsnest's unconnected count and, with pernet,
    each net's connected pieces (all, and those holding a pad), as tidy's pad_pieces walks them"""
    import pcbnew
    b = pcbnew.LoadBoard(board)
    if refill:
        pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    b.BuildConnectivity()
    c = b.GetConnectivity()
    nets = {}
    if pernet:
        items = {}
        for fp in b.GetFootprints():
            for p in fp.Pads():
                if p.GetNetCode() > 0:
                    items.setdefault(p.GetNetname(), []).append(p)
        for t in b.GetTracks():
            if t.GetNetCode() > 0:
                items.setdefault(t.GetNetname(), []).append(t)
        for z in b.Zones():
            if not z.GetIsRuleArea() and z.GetNetCode() > 0 and z.IsFilled():
                items.setdefault(z.GetNetname(), []).append(z)
        uid = lambda o: o.m_Uuid.AsString()
        for net, its in items.items():
            seen, cl, pcl = set(), 0, 0
            for it in its:
                if uid(it) in seen:
                    continue
                cl += 1
                haspad, todo = False, [it]
                seen.add(uid(it))
                while todo:
                    x = todo.pop()
                    haspad = haspad or x.GetClass() == "PAD"
                    for q in c.GetConnectedItems(x):
                        if uid(q) not in seen:
                            seen.add(uid(q))
                            todo.append(q)
                pcl += haspad
            nets[net] = [cl, pcl]
    json.dump(dict(total=c.GetUnconnectedCount(False), nets=nets), open(out, "w"))


def drc(board, rules=None, refill=False):
    """(kicad-cli's DRC report on BOARD staged as DroneChirp-ECP5 with DIR's rules, or None when it wrote none, its exit
    status, KiCad's ratsnest from the staged copy, or None): per net only when the DRC hit its limit"""
    board = os.path.abspath(board)
    rules = os.path.abspath(rules or os.path.dirname(board))
    d = tempfile.mkdtemp(prefix="kpieces_")
    try:
        shutil.copy(board, os.path.join(d, NAME + ".kicad_pcb"))
        for ext in (".kicad_pro", ".kicad_dru"):
            src = sorted(f for f in os.listdir(rules) if f.endswith(ext))
            src = [f for f in src if f == NAME + ext] or src
            if src:
                shutil.copy(os.path.join(rules, src[0]), os.path.join(d, NAME + ext))
            elif refill:   # (the pod's coordinator, 2026-12-13) a refill under KiCad's default rules draws pours back by
                # mm and invents links: refuse rather than answer wrongly
                raise SystemExit("route_kicad_pieces: --refill needs the run's %s in %s" % (ext, rules))
        out = os.path.join(d, "drc.json")
        cmd = kienv.cli() + ["pcb", "drc", "--format", "json", "--severity-all", "--output", out] \
            + (["--refill-zones"] if refill else []) + [os.path.join(d, NAME + ".kicad_pcb")]
        r = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, check=False)
        try:
            rep = json.load(open(out))
        except (OSError, ValueError):
            sys.stderr.write((r.stderr or b"")[-2000:].decode("utf-8", "replace"))
            return None, r.returncode, None
        capped = len(rep.get("unconnected_items", [])) >= DRC_LIMIT
        rn_out = os.path.join(d, "ratsnest.json")
        h = subprocess.run(kienv.python() + [os.path.abspath(__file__), "--helper", os.path.join(d, NAME + ".kicad_pcb"),
                                             rn_out] + (["--refill"] if refill else []) + (["--pernet"] if capped else []),
                           stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, check=False)
        try:
            rn = json.load(open(rn_out))
        except (OSError, ValueError):
            sys.stderr.write((h.stderr or b"")[-2000:].decode("utf-8", "replace"))
            rn = None
        return rep, r.returncode, rn
    finally:
        shutil.rmtree(d, ignore_errors=True)


def pieces(board, rules=None, refill=False):
    """(nets, report, by, links, rn): the board's pad nets {name: pads}; the DRC's listing {net: [[x, y, description] per
    item] per link}; each net's links {net: n} (the DRC's, or KiCad's connectivity when the DRC hit its limit); and the
    ratsnest.  Raises SystemExit(1) when nothing was measured."""
    nets = board_nets(board)
    if not nets:
        raise SystemExit("route_kicad_pieces: %s: 0 nets on its pads: nothing measured" % board)
    rep, rc, rn = drc(board, rules, refill)
    if rep is None:
        raise SystemExit("route_kicad_pieces: kicad-cli wrote no DRC report (exit %s): nothing measured" % rc)
    if "unconnected_items" not in rep:
        raise SystemExit("route_kicad_pieces: the DRC report has no unconnected items list: nothing measured")
    if any(c.get("key") == "unconnected_items" for c in rep.get("ignored_checks", [])):
        raise SystemExit("route_kicad_pieces: the rules ignore unconnected items: nothing measured")
    by, unknown, al = collections.OrderedDict(), [], _aliases(nets)
    for it in rep["unconnected_items"]:
        items = it.get("items", [])
        # the first item that names a net of the board (q_base's listing once began with an "Arc on Edge.Cuts")
        net = next((n for n in (_net_of(i.get("description", ""), al) for i in items) if n is not None), None)
        if net is None:
            unknown.append(" | ".join(i.get("description", "") for i in items) or "(no items)")
            continue
        by.setdefault(net, []).append([[round(i["pos"]["x"], 2), round(i["pos"]["y"], 2), i.get("description", "")[:80]]
                                       for i in items])
    if unknown:
        raise SystemExit("route_kicad_pieces: %d links name no net of the board (first: %s): not measured" % (
            len(unknown), unknown[0]))
    if rn is None:
        raise SystemExit("route_kicad_pieces: KiCad's Python gave no ratsnest: not measured")
    listed = len(rep["unconnected_items"])
    links = collections.OrderedDict((n, len(v)) for n, v in by.items())
    if listed < DRC_LIMIT:
        if rn["total"] != listed:
            raise SystemExit("route_kicad_pieces: the DRC lists %d links, KiCad's ratsnest %d: not measured" % (
                listed, rn["total"]))
    else:
        # by net from KiCad's connectivity alone (one method for every net: the DRC's partial list is not mixed in;
        # la12q_v6h's GND has 23 links listed and 17 pieces less one, its islands)
        al = _aliases(nets)
        links = collections.OrderedDict()
        for n, (cl, _) in sorted(rn["nets"].items()):
            if cl > 1:
                links[al.get(n, n)] = cl - 1
        if sum(links.values()) > rn["total"]:
            raise SystemExit("route_kicad_pieces: %d links by net, more than the ratsnest's %d: not measured" % (
                sum(links.values()), rn["total"]))
    return nets, rep, by, links, rn


def short(n):
    return n.split("/")[-1] if n.startswith("/") else n


def compare(k, router):
    """(only KiCad, only the router, both with different counts): lists of (net, kicad links, router links)"""
    r = {n: (len(v) if isinstance(v, (list, tuple)) else int(v)) for n, v in router.items()}
    only_k = sorted((n, k[n], 0) for n in k if n not in r)
    only_r = sorted((n, 0, r[n]) for n in r if n not in k)
    diff = sorted((n, k[n], r[n]) for n in k if n in r and k[n] != r[n])
    return only_k, only_r, diff


def main(a):
    if a[:1] == ["--helper"]:
        helper(a[1], a[2], "--refill" in a, "--pernet" in a)
        return 0
    if not a or a[0].startswith("-"):
        print(__doc__)
        return 2
    opt = lambda f: a[a.index(f) + 1] if f in a else None
    only = set(opt("--nets").split(",")) if opt("--nets") else None
    try:
        nets, rep, by, links, rn = pieces(a[0], opt("--rules"), "--refill" in a)
    except SystemExit as e:
        print(e, file=sys.stderr)
        return 1
    capped = len(rep["unconnected_items"]) >= DRC_LIMIT
    if only:
        keep = lambda n: short(n) in only or n in only
        by = collections.OrderedDict((n, v) for n, v in by.items() if keep(n))
        links = collections.OrderedDict((n, v) for n, v in links.items() if keep(n))
    two = sum(1 for c in nets.values() if c >= 2)
    if not capped:
        print("%s: %d nets on its pads (%d with two or more); %d in pieces, %d links (KiCad's DRC; its ratsnest %d)" % (
            os.path.basename(a[0]), len(nets), two, len(links), sum(links.values()), rn["total"]))
    else:
        print("%s: %d nets on its pads (%d with two or more); %d in pieces, %d links by net (KiCad's connectivity: the "
              "DRC stopped at its limit, %d); the ratsnest %d links, %d of them between islands of one zone" % (
                  os.path.basename(a[0]), len(nets), two, len(links), sum(links.values()), DRC_LIMIT, rn["total"],
                  rn["total"] - sum(links.values())))
    for n, k in links.items():
        v = by.get(n)
        print("  %-36s %3d  %s" % (short(n)[:36], k, "(%.2f, %.2f)" % (v[0][0][0], v[0][0][1]) if v else "(beyond the DRC's list)"))
    if opt("--json"):
        json.dump(dict(board=os.path.abspath(a[0]), nets=len(nets), nets_2pad=two, total=rn["total"], capped=capped,
                       links=links, in_pieces=by), open(opt("--json"), "w"), indent=1)
    if opt("--router"):
        rr = json.load(open(opt("--router")))
        al = _aliases(nets)
        router = {al.get(n, n): v for n, v in rr.get("unrouted", {}).items()}
        if only:
            router = {n: v for n, v in router.items() if short(n) in only or n in only}
        ok_, or_, df = compare(links, router)
        not_on_board = sorted(n for n in router if n not in nets)
        print("router (%s): %d in pieces, %d links; KiCad: %d, %d" % (
            os.path.basename(opt("--router")), len(router),
            sum((len(v) if isinstance(v, (list, tuple)) else int(v)) for v in router.values()),
            len(links), sum(links.values())))
        print("  in both, same links: %d; only KiCad's: %d; only the router's: %d; different links: %d; "
              "router nets not on the board's pads: %d" % (len(set(links) & set(router)) - len(df), len(ok_), len(or_),
                                                          len(df), len(not_on_board)))
        for tag, rows in (("only KiCad", ok_), ("only router", or_), ("links differ", df)):
            for n, kk, r in rows:
                print("  %-12s %-36s KiCad %3d  router %3d" % (tag, short(n)[:36], kk, r))
    if opt("--base"):
        base = json.load(open(opt("--base")))
        b = base.get("links") or {n: len(v) for n, v in base.get("in_pieces", {}).items()}
        worse = sorted((n, b.get(n, 0), k) for n, k in links.items() if k > b.get(n, 0))
        bt = base.get("total", sum(b.values()))
        print("against %s: %d nets in pieces then, %d now; %d links then, %d now (the ratsnest %d, %d); %d nets worse" % (
            os.path.basename(opt("--base")), len(b), len(links), sum(b.values()), sum(links.values()), bt, rn["total"],
            len(worse)))
        for n, x, y in worse:
            print("  WORSE %-36s %3d -> %3d" % (short(n)[:36], x, y))
        if worse or rn["total"] > bt:
            return 3
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
