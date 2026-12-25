"""circuit.py - several nets' copper (network.NetModel) joined by lumped parts (a current shunt, a fuse, a ferrite),
solved for DC.  A rail is the regulator's sense node, the copper to its shunt, the shunt, and the rail's copper.

    C = Circuit(B, ["ISNS_CML", "+2V5_CML"], h=0.1)
    C.lumped(("R496", "1"), ("R496", "2"), 0.05)        # a part between two pads (ohms)
    v = C.solve(source=("U406", "8"), sinks=[(("U201", "12"), 0.09), ...])
"""
import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spla

from network import NetModel


class Circuit:
    def __init__(self, B, nets, h=0.1, temp_c=20.0):
        self.B = B
        self.models = {}
        self.off = {}
        n = 0
        for net in nets:
            m = NetModel(B, net, h=h, temp_c=temp_c)
            self.models[net] = m
            self.off[net] = n
            n += m.n
        self.n = n
        self.extra = []          # (a, b, g, label)

    def pad(self, ref, num):
        ps = [p for p in self.B.pads_by_ref[ref] if p["num"] == str(num)]
        if not ps:
            raise KeyError("%s.%s" % (ref, num))
        p = ps[0]
        m = self.models.get(p["net"])
        if m is None:
            raise KeyError("%s.%s is on %s, not in this circuit" % (ref, num, p["net"]))
        k = m.node_of_pad(p)
        if k is None:
            raise KeyError("%s.%s: no copper under the pad on %s" % (ref, num, p["net"]))
        return self.off[p["net"]] + k

    def pads(self, ref, nums):
        out = []
        for num in nums:
            for p in self.B.pads_by_ref[ref]:
                if p["num"] == str(num) and p["net"] in self.models:
                    k = self.models[p["net"]].node_of_pad(p)
                    if k is not None:
                        out.append(self.off[p["net"]] + k)
        return sorted(set(out))

    def pad_cells(self, ref, nums):
        """Every cell under the pads (the current enters a pad over its whole area, not at a point)."""
        out = []
        for num in nums:
            for p in self.B.pads_by_ref[ref]:
                if p["num"] != str(num) or p["net"] not in self.models:
                    continue
                m, o = self.models[p["net"]], self.off[p["net"]]
                k = m.node_of_pad(p)
                if k is None:
                    continue
                cells = m.cells_of_pad(p)
                out.extend((o + np.asarray(cells if len(cells) else [k])).tolist())
        return sorted(set(out))

    def lumped(self, pa, pb, r, label=""):
        self.extra.append((self.pad(*pa), self.pad(*pb), 1.0 / r, label or "%s.%s-%s.%s" % (pa + pb)))

    def matrix(self):
        rows, cols, vals = [], [], []
        for net, m in self.models.items():
            o = self.off[net]
            rows += [m.a + o, m.b + o, m.a + o, m.b + o]
            cols += [m.a + o, m.b + o, m.b + o, m.a + o]
            vals += [m.gc, m.gc, -m.gc, -m.gc]
        for a, b, g, _ in self.extra:
            rows += [np.array([a, b, a, b])]
            cols += [np.array([a, b, b, a])]
            vals += [np.array([g, g, -g, -g])]
        return sp.coo_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))),
                             shape=(self.n, self.n)).tocsr()

    def solve(self, source, sinks):
        """source: a node or a list of nodes held together (V = 0); sinks: [(node or [nodes], amps)], each drawing its
        current (split evenly over a list).  Returns the node voltages (volts, negative = below the source)."""
        G = self.matrix()
        src = np.atleast_1d(source)
        if len(src) > 1:                      # tie the source pad's cells to its first with near-shorts
            k = len(src) - 1
            tie = sp.coo_matrix((np.concatenate([np.full(k, 1e6), np.full(k, 1e6), np.full(k, -1e6), np.full(k, -1e6)]),
                                 (np.concatenate([src[:1].repeat(k), src[1:], src[:1].repeat(k), src[1:]]),
                                  np.concatenate([src[:1].repeat(k), src[1:], src[1:], src[:1].repeat(k)]))),
                                shape=G.shape).tocsr()
            G = G + tie
        source = int(src[0])
        I = np.zeros(self.n)
        # keep only the part connected to the source; a pin's twin pad that only the package joins is dropped
        from scipy.sparse.csgraph import connected_components
        nc, comp = connected_components(abs(G) > 0, directed=False)
        keep = comp == comp[source]
        self.dropped = []
        for nodes, amps in sinks:
            nodes = np.atleast_1d(nodes)
            ok = nodes[keep[nodes]]
            if not len(ok):
                raise RuntimeError("sink %s (%g A) not connected to the source" % (nodes, amps))
            if len(ok) < len(nodes):
                self.dropped.append(nodes[~keep[nodes]].tolist())
            for k in ok:
                I[k] -= amps / len(ok)
        idx = np.nonzero(keep)[0]
        idx = idx[idx != source]
        Gr = G[idx][:, idx]
        v = np.zeros(self.n)
        # A direct solve at every size.  (pod agent, 2026-12-24: above 300,000 nodes this used pyamg and never looked at the residual; on
        # the pod's +3V3 at 0.05 mm it came back with 0.66 A in a ferrite and 0.41 A in the shunt in series with it.)  The balance
        # is asked every time: what leaves the source is what the loads draw.
        A = Gr.tocsc()
        lu = spla.splu(A, permc_spec="MMD_AT_PLUS_A", diag_pivot_thresh=0.0, options=dict(SymmetricMode=True))
        x = lu.solve(I[idx])
        x += lu.solve(I[idx] - A @ x)
        v[idx] = x
        want = -float(I.sum())
        out = float((G[source] @ v)[0])
        if want > 0 and not abs(out - want) <= 1e-4 * want:
            raise RuntimeError("the solve does not balance: %.6g A leave the source, the loads draw %.6g A" % (out, want))
        v[~keep] = np.nan
        self.v = v
        return v

    def edge_currents(self, net, v=None):
        """Current in each edge of one net's model (amps, a -> b)."""
        v = self.v if v is None else v
        m, o = self.models[net], self.off[net]
        return np.nan_to_num(m.gc * (v[m.a + o] - v[m.b + o]))

    def drop_path(self, sense, sink):
        """The drop from the sense node to a sink along the path its current takes (from the sink, each step back
        along the edge bringing the most current in), summed by where it happens: each net's sheets per layer, its
        tracks per layer and width (with their length), its vias, and the lumped parts.  The steps sum to the drop."""
        import collections
        import stack as S
        v = self.v
        hi = float(np.mean(v[np.atleast_1d(sense)]))
        adj = collections.defaultdict(list)          # node -> [(other, current into node, key, length)]
        for net, m in self.models.items():
            o = self.off[net]
            I = self.edge_currents(net)               # a -> b
            short = net.split("/")[-1]
            for k in range(len(m.a)):
                if m.kind[k] == 0:
                    key = (short, "pour", S.LAYERS[m.elayer[k]], 0.0)
                elif m.kind[k] == 1:
                    key = (short, "track", S.LAYERS[m.elayer[k]], float(m.width[k]))
                else:
                    key = (short, "via", "", float(m.width[k]))
                a, b = m.a[k] + o, m.b[k] + o
                ln = float(m.length[k]) if m.kind[k] == 1 else 0.0
                adj[b].append((a, I[k], key, ln))
                adj[a].append((b, -I[k], key, ln))
        for a, b, g, lab in self.extra:
            i = g * (v[a] - v[b])
            adj[b].append((a, i, (lab, "part", "", 0.0), 0.0))
            adj[a].append((b, -i, (lab, "part", "", 0.0), 0.0))
        node = int(np.atleast_1d(sink)[int(np.nanargmin(v[np.atleast_1d(sink)]))])
        out = collections.defaultdict(lambda: [0.0, 0.0])
        seen = set()
        while v[node] < hi - 1e-9 and node not in seen:
            seen.add(node)
            cand = [c for c in adj[node] if c[1] > 0 and v[c[0]] > v[node]]
            if not cand:
                break
            nxt, i, key, ln = max(cand, key=lambda c: c[1])
            out[key][0] += min(v[nxt], hi) - v[node]
            out[key][1] += ln
            node = nxt
        return sorted(((k, 1e3 * d, ln) for k, (d, ln) in out.items()), key=lambda r: -r[1])

    def where_drop(self, top=12):
        """The elements with the largest voltage across them (tracks, barrels; sheets summed per net and layer)."""
        import stack as S
        rows = []
        for net, m in self.models.items():
            o = self.off[net]
            dv = np.nan_to_num(np.abs(self.v[m.a + o] - self.v[m.b + o]))
            I = np.abs(self.edge_currents(net))
            for k in np.argsort(-dv * (m.kind > 0))[:top]:
                if m.kind[k] == 0 or dv[k] == 0:
                    continue
                rows.append(dict(net=net.split("/")[-1], kind="track" if m.kind[k] == 1 else "via",
                                 layer=S.LAYERS[m.elayer[k]] if m.kind[k] == 1 else "%d-%d" % divmod(int(m.elayer[k]), 10),
                                 width=float(m.width[k]), length=round(float(m.length[k]), 2), amps=round(float(I[k]), 3),
                                 mv=round(1e3 * float(dv[k]), 2),
                                 at=(round(float(m.x[m.a[k]]), 2), round(float(m.y[m.a[k]]), 2)),
                                 to=(round(float(m.x[m.b[k]]), 2), round(float(m.y[m.b[k]]), 2))))
        rows.sort(key=lambda r: -r["mv"])
        return rows[:top]
