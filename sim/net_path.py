#!/usr/bin/env python3
"""net_path.py - the path between two pads of one net, as routed on every layer, from extract_rf.NetGraph (tracks,
T-joins, pads over tracks, vias on track middles): an ordered list of pieces, each on its own layer, and the vias
between them.  For the clock and SerDes legs (sim/pair_skew.py, sim/clock_paths.py), which change layer.

    from net_path import NetPaths
    N = NetPaths(board)
    p = N.path(net, ("U103", "15"), ("C203", "1"))
    p["pieces"]    [{"layer", "len_mm", "w_mm", "gap", "segs"} | {"via": True, "layers": [a, b]}] from the first pad on
                   (segs: each track's centre-line ends and its length outside the pads; pair_skew.Board.pair adds
                   "coupled_mm", the piece's length at the pair gap beside its partner leg)
    p["branches"]  [{"pad", "at_mm", "len_mm", "layers", "vias"}] every other pad on the net and where it hangs on
"""
import heapq
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import extract_rf as X          # noqa: E402


class NetPaths:
    def __init__(self, board):
        self.B = X.load(board)
        self.fills = {lay: X.Fill(self.B["fills"], lay) for lay in (self.B.get("cu") or X.NetGraph.LAYERS)}
        self.graphs = {}
        self.by_net = {}
        for k, p in self.B["pads"].items():
            self.by_net.setdefault(p["net"], {"pads": []})["pads"].append(k)

    def graph(self, net):
        if net not in self.graphs:
            self.graphs[net] = X.NetGraph(self.B, net, self.fills)
        return self.graphs[net]

    @staticmethod
    def _cost(G, i):
        e = G.edges[i]
        if e["kind"] == "line":
            return e.get("len", 0.0)
        if e["kind"] == "via":
            return 0.3 * e["span"]
        return 1e-6

    def _dijkstra(self, G, src, targets):
        dist, prev = {s: 0.0 for s in src}, {}
        h = [(0.0, s) for s in src]
        done = set()
        while h:
            d, n = heapq.heappop(h)
            if n in done:
                continue
            done.add(n)
            if n in targets:
                path, m = [], n
                while m in prev:
                    m, i = prev[m]
                    path.append(i)
                return n, path[::-1], dist
            for m, i in G.adj.get(n, []):
                nd = d + self._cost(G, i)
                if nd < dist.get(m, math.inf):
                    dist[m], prev[m] = nd, (n, i)
                    heapq.heappush(h, (nd, m))
        return None, None, dist

    def path(self, net, pa, pb):
        G = self.graph(net)
        src, dst = G.pad_node[tuple(pa)], G.pad_node[tuple(pb)]
        hit, edges, _ = self._dijkstra(G, [src], {dst})
        if hit is None:
            raise ValueError("%s: no copper from %s to %s" % (net, pa, pb))
        pieces, at, pos, cur = [], {src: 0.0}, 0.0, src
        for i in edges:
            e = G.edges[i]
            nxt = e["n"][1] if e["n"][0] == cur else e["n"][0]
            if e["kind"] == "line":
                pieces.append(dict(layer=e["layer"], len_mm=e["len"], w_mm=e["w"], gap=e.get("gap"),
                                   segs=[(tuple(e["a"]), tuple(e["b"]), e["len"])]))   # S2h: for pair coupling
                pos += e["len"]
            elif e["kind"] == "via":
                pieces.append(dict(via=True, layers=list(e["layers"]), span=e["span"]))
            at[nxt] = pos
            cur = nxt
        merged = []
        for q in pieces:
            if merged and not q.get("via") and not merged[-1].get("via") and merged[-1]["layer"] == q["layer"] \
                    and abs(merged[-1]["w_mm"] - q["w_mm"]) < 1e-6:
                merged[-1]["len_mm"] += q["len_mm"]
                merged[-1]["segs"] = merged[-1].get("segs", []) + q.get("segs", [])
            elif merged and q.get("via") and merged[-1].get("via"):
                a = merged[-1]["layers"][0]
                merged[-1] = dict(via=True, layers=[a, q["layers"][1]], span=merged[-1]["span"] + q["span"])
            else:
                merged.append(dict(q))
        branches = []
        on = set(at)
        for k in self.by_net[net]["pads"]:
            n = G.pad_node[k]
            if n in (src, dst):
                continue
            hit2, e2, _ = self._dijkstra(G, [n], on)
            if hit2 is None:
                continue
            L = sum(G.edges[i].get("len", 0.0) for i in e2 if G.edges[i]["kind"] == "line")
            lays = sorted({G.edges[i]["layer"] for i in e2 if G.edges[i]["kind"] == "line"})
            nv = sum(1 for i in e2 if G.edges[i]["kind"] == "via")
            branches.append(dict(pad=k, value=self.B["fps"][k[0]]["value"], at_mm=round(at[hit2], 3), len_mm=round(L, 3),
                                 layers=lays, vias=nv))
        by = {}
        for q in merged:
            if not q.get("via"):
                by[q["layer"]] = by.get(q["layer"], 0.0) + q["len_mm"]
        return dict(net=net, length_mm=round(pos, 3), pieces=merged, branches=sorted(branches, key=lambda b: b["at_mm"]),
                    by_layer={k: round(v, 3) for k, v in by.items()}, vias=sum(1 for q in merged if q.get("via")))
