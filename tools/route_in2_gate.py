#!/usr/bin/env python3
"""Holes in the ground planes over and under the In2 50 ohm lines, judged by what they reflect, net by net.

    EM_PYTHON tools/route_in2_gate.py BOARD.kicad_pcb [--json OUT] [--all]     exit 1 if a net reflects more than LIMIT_DB
    EM_PYTHON tools/route_in2_gate.py BOARD.kicad_pcb --plant                  the self-test: holes cut in the plane over a line are found
    EM_PYTHON tools/route_in2_gate.py --check                                  the hole's formula against the 2D field solver (sim/em_lib/xsec.py)

Why beside tools/launch_check.py --in2.  That check fails a line for one sample 0.59 mm off its centre without ground on ONE plane (3 line widths
past its edge).  That is the ground a 50 ohm line's width assumes, and right as a list; but the charge a line leaves on a plane falls as
exp(-pi x / b), b the 0.41 mm between the planes, so what lies 0.59 mm out carries 0.3 % of it.  Its 272 rows on the routed board could not say which
line is worse than which, and thirty holes along one net passed or failed one at a time.

The criterion (2026-12-25).  At every STEP along a net's In2 copper, f is the share of the line's return charge that would stand on missing ground,
both planes together (a line between two planes: sigma(x) ~ sin(pi y/b) / (cosh(pi x/b) -+ cos(pi y/b)), over the line's own width).  The line's
impedance there is taken as Z0 exp(SLOPE f), SLOPE 0.40: the upper edge of the 2D field solver's values for holes of 0.2 to 1.4 mm in one plane or
both, on the centre and beside it (--check solves them again: 51.0 ohm whole; f 0.31 gives 53.0 to 53.8, 0.49 gives 58.3, 0.96 gives 71.1).  A hole
is short and the solver's is endless, which errs on the same side.
The net's reflection is the sum along the net with its phases, the first-order theory of small reflections,
    G(F) = | k * sum( SLOPE f * exp(-2jks) ds ) |,  k = 2 pi F sqrt(EEFF) / c,  s along the copper from one end,
the largest over F up to FMAX, without loss.  A pair's legs are judged each on its own.  Limit: LIMIT_DB, what the coordinator accepted for one
crossing of a slot bridge on In2 (-25 dB to 5 GHz, 2026-12-01, tools/launch_check.py), here for all the holes of a net together.
Not counted, as in --in2: ground within a via's own antipad where the line ends on it (its own and its pair partner's), and In3 inside a "bridge"
area; those are transitions, not holes along a line.  A line whose own width's centre has no plane on EITHER side is a failure whatever it reflects.
"""
import argparse, collections, heapq, json, math, os, re, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
os.environ.setdefault("OMP_NUM_THREADS", "1")
sys.path[:0] = [HERE, os.path.join(ROOT, "gen"), os.path.join(ROOT, "sim"), os.path.join(ROOT, "sim", "em_lib")]

LIMIT_DB, FMAX, EEFF, STEP, REACH, DU, SLOPE = -25.0, 5.0e9, 4.5, 0.05, 1.0, 0.02, 0.40
short = lambda n: n.split("/")[-1]


def weights(w, h1, h2):
    """(offsets u, the share of the return charge at each on the plane above, below); the two sum to 1 over all u."""
    b = h1 + h2
    u = np.arange(-REACH, REACH + DU / 2, DU)
    src = np.linspace(-w / 2, w / 2, 9)
    d = u[:, None] - src[None, :]
    s, c, ch = math.sin(math.pi * h1 / b), math.cos(math.pi * h1 / b), np.cosh(np.pi * d / b)
    up, dn = (s / (ch - c)).mean(1), (s / (ch + c)).mean(1)         # (the plane h1 away, the plane h2 away)
    t = up.sum() + dn.sum()
    return u, up / t, dn / t


def read(pcb):
    """The board parsed once for this gate, through launch_check's own cache of parsed boards.  The pours of the layers that nothing here looks at are left
    out of the text first: they are more than half of the file.  They are taken out by the indentation KiCad writes; a file laid out otherwise loses
    nothing and only takes longer."""
    import tempfile, launch_check as LC, board_frame as BF
    text = open(pcb, encoding="utf-8").read()
    skip = lambda m: m[0] if m[1] in ("In1.Cu", "In3.Cu") else ""
    text = re.sub(r'\n\t\t\(filled_polygon\n\t\t\t\(layer "([^"\n]+)"\)(?:\n\t\t\t[^\n]*)*\n\t\t\)(?=\n)', skip, text)
    with tempfile.TemporaryDirectory(prefix="route_in2_gate_") as d:
        q = os.path.join(d, os.path.basename(pcb))
        with open(q, "w", encoding="utf-8") as f: f.write(text)
        doc = BF.parse(q)[0]
    LC._DOC.clear(); LC._DOC[(os.path.abspath(pcb), os.path.getmtime(pcb))] = doc
    return doc


class Lines:
    def __init__(self, pcb):
        import launch_check as LC, stacks
        read(pcb)
        from shapely.geometry import Polygon
        from shapely import union_all, prepare
        self.LC = LC; doc = LC._doc(pcb); kids, kid, num, val = LC.kids, LC.kid, LC.num, LC.val
        z = LC.layer_z(stacks.for_board(pcb)); self.h = (LC.gap_mm(z, "In1.Cu", "In2.Cu"), LC.gap_mm(z, "In2.Cu", "In3.Cu"))
        nn = {str(val(n, 1)): str(val(n, 2)) for n in kids(doc, "net") if len(n) > 2}
        name = lambda q: (lambda v: nn.get(str(v), str(v)))(val(kid(q, "net"), 1)) if kid(q, "net") is not None else ""
        self.width = {w: refs for w, refs in LC.board_stack(pcb)[2]}
        self.tracks, self.vias, polys, self.bridge = collections.defaultdict(list), collections.defaultdict(list), {"In1.Cu": [], "In3.Cu": []}, []
        for s in kids(doc, "segment"):
            a, b = kid(s, "start"), kid(s, "end")
            self.tracks[name(s)].append(((num(a, 1), num(a, 2)), (num(b, 1), num(b, 2)), num(kid(s, "width"), 1), str(val(kid(s, "layer"), 1))))
        for v in kids(doc, "via"):
            at = kid(v, "at"); self.vias[name(v)].append((num(at, 1), num(at, 2), num(kid(v, "size"), 1)))
        self.anti = []
        for q in kids(doc, "zone"):
            t = kid(q, "name"); t = str(val(t, 1)) if t is not None else ""
            lay = kid(q, "layer") if kid(q, "layer") is not None else kid(q, "layers"); lay = [str(val(lay, i)) for i in range(1, len(lay))] if lay is not None else []
            if kid(q, "keepout") is not None and kid(q, "polygon") is not None:
                pts = [(num(p, 1), num(p, 2)) for p in kids(kid(kid(q, "polygon"), "pts"), "xy")]
                if t.startswith("bridge ") and "In3.Cu" in lay: self.bridge.append(Polygon(pts).buffer(0.06))
                if t.startswith("ANTIPAD:"): self.anti.append((t[8:], Polygon(pts).buffer(0.05)))
                continue
            if short(name(q)) != "GND": continue
            for f in kids(q, "filled_polygon"):
                L = str(val(kid(f, "layer"), 1))
                if L in polys: polys[L].append(Polygon([(num(p, 1), num(p, 2)) for p in kids(kid(f, "pts"), "xy")]).buffer(0))
        if not all(polys.values()): raise SystemExit("route_in2_gate: no ground fill on In1 or In3 in %s (an unfilled board?)" % os.path.basename(pcb))
        self.fill = {L: union_all(p) for L, p in polys.items()}; [prepare(g) for g in self.fill.values()]
        self.mate = {}
        import pair_skew as PS
        for row in PS.PAIRS_BY_BOARD.get("DroneChirp-ECP5", []):
            a, b = row[3][0], row[4][0]; self.mate[short(a)], self.mate[short(b)] = short(b), short(a)
        for n in list(self.tracks):
            m = re.sub(r"_P(?=\)?$)", "_N", short(n)); k = re.sub(r"_N(?=\)?$)", "_P", short(n))
            for q in (m, k):
                if q != short(n): self.mate.setdefault(short(n), q)

    def along(self, net):
        """Every In2 50 ohm track of the net with the distance of its two ends from one end of the net's copper."""
        T = self.tracks[net]; nodes, adj = [], collections.defaultdict(list)

        def node(p):
            for i, q in enumerate(nodes):
                if math.dist(p, q) < 0.06: return i
            nodes.append(p); return len(nodes) - 1
        E = []
        for a, b, w, L in T:
            i, j = node(a), node(b); d = math.dist(a, b); adj[i].append((j, d)); adj[j].append((i, d)); E.append((i, j, a, b, w, L))
        for x, y, d in self.vias[net]:                                  # (whatever ends inside a via's pad is joined there)
            near = [i for i, q in enumerate(nodes) if math.dist(q, (x, y)) <= d / 2 + 0.01]
            for i in near[1:]: adj[near[0]].append((i, 0.0)); adj[i].append((near[0], 0.0))

        def far(s):
            D, Q = {s: 0.0}, [(0.0, s)]
            while Q:
                d, i = heapq.heappop(Q)
                if d > D[i]: continue
                for j, l in adj[i]:
                    if d + l < D.get(j, 1e9): D[j] = d + l; heapq.heappush(Q, (d + l, j))
            return D
        out, left = [], {i for e in E for i in e[:2]}
        while left:                                                     # (a net in several pieces, series parts between: each by itself)
            s = min(left); D = far(s); s = max(D, key=D.get); D = far(s); left -= set(D)
            out += [(D[i], D[j], a, b, w) for i, j, a, b, w, L in E if i in D and L == "In2.Cu" and any(abs(w - q) < 0.003 for q in self.width)]
        return out

    def net(self, net, cut=None):
        """dict(db, mm, worst: the places with the largest f) of one net; None without In2 50 ohm copper."""
        from shapely import contains_xy
        own = [(x, y, d / 2 + 0.25) for x, y, d in self.vias[net]]; m = self.mate.get(short(net)); q = re.sub(r"_[PN](?=\)?$)", "", short(net))
        for k, v in self.vias.items():
            if m and short(k) == m: own += [(x, y, d / 2 + 0.25) for x, y, d in v]
        holes = [g for n, g in self.anti if n == net or re.sub(r"_[PN](?=\)?$)", "", short(n)) == q]
        S, bare = [], 0
        for s0, s1, a, b, w in self.along(net):
            L = math.dist(a, b)
            if L < 1e-6: continue
            refs = next(r for k, r in self.width.items() if abs(k - w) < 0.003); n = max(1, int(round(L / STEP))); t = (np.arange(n) + .5) / n
            x, y = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t; nx, ny = -(b[1] - a[1]) / L, (b[0] - a[0]) / L
            u, up, dn = weights(w, *self.h); X, Y = (x[:, None] + nx * u).ravel(), (y[:, None] + ny * u).ravel(); f, mid = np.zeros(n), np.zeros((2, n), bool)
            skip = np.zeros(len(X), bool)
            for ox, oy, r in own: skip |= (X - ox) ** 2 + (Y - oy) ** 2 < r * r
            for g in holes: skip |= contains_xy(g, X, Y)
            for k, (P, W) in enumerate((("In1.Cu", up), ("In3.Cu", dn))):
                if P not in refs: continue
                miss = ~contains_xy(self.fill[P], X, Y) & ~skip
                if cut is not None and P == cut[0]: miss |= contains_xy(cut[1], X, Y) & ~skip
                if P == "In3.Cu":
                    for g in self.bridge: miss &= ~contains_xy(g, X, Y)
                M = miss.reshape(n, -1); f += (M * W).sum(1); mid[k] = M[:, len(u) // 2]
            if len(refs) == 2: bare = max(bare, int((mid[0] & mid[1]).sum()))
            S.append(np.c_[s0 + (s1 - s0) * t, np.full(n, L / n), f, x, y])
        if not S: return None
        S = np.vstack(S); r = SLOPE * S[:, 2]; F = np.arange(0.05e9, FMAX + 1, 0.05e9); k = 2 * np.pi * F * math.sqrt(EEFF) / 2.99792458e11
        G = np.abs(k * (np.exp(-2j * k[:, None] * S[:, 0]) * r * S[:, 1]).sum(1)); i = int(G.argmax()); P = np.argsort(-S[:, 2]); top = []
        for j in P:
            if S[j, 2] < 0.02 or len(top) == 3: break
            if all(math.dist(S[j, 3:5], q[1:]) > 1.0 for q in top): top.append((round(float(S[j, 2]), 2), round(float(S[j, 3]), 2), round(float(S[j, 4]), 2)))
        return dict(net=short(net), mm=round(float(S[:, 1].sum()), 1), db=round(20 * math.log10(max(float(G[i]), 1e-6)), 1), at_ghz=round(float(F[i]) / 1e9, 2), touched_mm=round(float((S[:, 1] * (S[:, 2] > 0.02)).sum()), 1), bare_mm=round(bare * STEP, 2), worst=top)

    def nets(self):
        return [n for n, T in sorted(self.tracks.items()) if n and any(L == "In2.Cu" and any(abs(w - q) < 0.003 for q in self.width) for _, _, w, L in T) and self.gated(n)]

    def gated(self, net):
        """A 0.12 mm line on In2 is a fast pair's leg or a slow line that is just as narrow: only the nets with controlled impedance count."""
        return self.fast is None or net in self.fast

    fast = None


def fast_nets(pcb, M):
    """The nets of launch_check's own list of fast copper (sim/pair_skew.py's pairs through their parts, the injection lines) and of the classes RF and DIFF.
    (2026-12-25) The nets of a leg are read off the pads, part by part, in the order pair_skew.Board.leg walks them, without walking the copper between: the
    same names on a board with nothing open, and an open leg's nets are judged too."""
    import pair_skew as PS
    doc = M.LC._doc(pcb); kids, kid, val = M.LC.kids, M.LC.kid, M.LC.val; pads, on, out = {}, {}, set()
    for fp in kids(doc, "footprint"):
        ref = {val(p, 1): val(p, 2) for p in kids(fp, "property")}.get("Reference", "?")
        for p in kids(fp, "pad"):
            q = kid(p, "net"); pads.setdefault((ref, val(p, 1)), val(q, 1) if q is not None else "")
    for k, n in pads.items(): on.setdefault(short(n), []).append(k)
    for p in PS.PAIRS_BY_BOARD["DroneChirp-ECP5"]:
        for net, start, series, end in p[3:5]:
            got = {net}
            try:
                for ref in series:
                    k = next(k for k in on[net] if k[0] == ref); net = short(pads[next(q for q in pads if q[0] == ref and q != k)]); got.add(net)
                next(k for k in on[net] if k[0] == end); out |= got
            except (KeyError, StopIteration): pass
    pro = pcb[:-len("kicad_pcb")] + "kicad_pro"
    d = json.load(open(pro))["net_settings"]; import fnmatch
    pats = [(p["pattern"], p["netclass"]) for p in d.get("netclass_patterns", [])]; asg = d.get("netclass_assignments") or {}
    full = set(M.tracks)
    for n in full:
        c = asg.get(n) or [k for q, k in pats if fnmatch.fnmatch(n, q)]
        if any(k in ("RF", "DIFF") for k in ([c] if isinstance(c, str) else c)) or "INJ" in n: out.add(n)
    return out | {n for n in full if short(n) in {short(q) for q in out}}


CASES = [(None, None), ((-.15, .15), None), ((-.45, .45), None), ((-.7, .7), None), (None, (-.45, .45)), ((.085, .985), (.085, .985)), ((-.1, .8), (-.1, .8)),
         ((-.225, .225), (-.225, .225)), ((-.45, .45), (-.1, .8)), ((-.45, .45), (-.45, .45)), ((-.7, .7), (-.7, .7))]


def _case(c):
    import xsec, stacks, launch_check as LC
    st = "JLC08161H-7628"; z = LC.layer_z(st); u, up, dn = weights(.17, LC.gap_mm(z, "In1.Cu", "In2.Cu"), LC.gap_mm(z, "In2.Cu", "In3.Cu")); F = np.array([5e8, 1e9, 2e9])
    X = xsec.Section(mask=True, span=("F.Cu", "In5.Cu"), half_width=3.0, stack=stacks.xsec_stack(st)); X.trace("In2.Cu", -.085, .085, "S1"); f = 0.0
    for layer, g, W, beyond in (("In1.Cu", c[0], up, "F.Cu"), ("In3.Cu", c[1], dn, "In5.Cu")):
        if g is None: X.plane(layer)
        else: X.trace(layer, -3., g[0], "GND").trace(layer, g[1], 3., "GND").plane(beyond); f += W[(u > g[0]) & (u < g[1])].sum()    # (what shows through the hole: the next layer's pour)
    return c, float(f), float(np.interp(1e9, F, np.real(X.solve(F, h_cu=0.008).mode["se"]["z0"])))


def check():
    """The impedance of a 0.17 mm line on In2 with holes in In1 and In3, solved in two dimensions, against Z0 exp(SLOPE f)."""
    from multiprocessing import Pool
    with Pool(4) as P: R = P.map(_case, CASES, chunksize=1)
    Z0, ok = R[0][2], True
    for c, f, Z in R:
        B = Z0 * math.exp(SLOPE * f); ok &= B >= Z - 0.1
        print("  In1 open %-16s In3 open %-16s f %.3f, solved %.1f ohm, taken %.1f ohm%s" % (c[0] or "nowhere", c[1] or "nowhere", f, Z, B, "" if B >= Z - 0.1 else "  NOT A BOUND"))
    print("route_in2_gate --check: %s" % ("the slope is an upper bound in every case" if ok else "FAILED")); return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("board", nargs="?"); ap.add_argument("--json"); ap.add_argument("--all", action="store_true"); ap.add_argument("--plant", action="store_true"); ap.add_argument("--check", action="store_true"); a = ap.parse_args()
    if a.check: return check()
    M = Lines(a.board); M.fast = fast_nets(a.board, M); bad = lambda r: r["db"] > LIMIT_DB or r["bare_mm"] > 0
    if a.plant:
        from shapely.geometry import LineString
        from shapely import union_all
        N = sorted(((r, n) for n in M.nets() for r in [M.net(n)] if r and r["mm"] > 12 and not bad(r)), key=lambda q: q[0]["db"]); r0, net = N[0]; T = max((t for t in M.along(net)), key=lambda t: math.dist(t[2], t[3])); got = []
        p = lambda s: [T[2][i] + (T[3][i] - T[2][i]) * s / math.dist(T[2], T[3]) for i in (0, 1)]
        for what, cut in (("a slot 4 mm long over the line in In1", LineString([p(1), p(5)]).buffer(.6)), ("five antipads of 0.9 mm in In1 in a row over the line", union_all([LineString([p(1 + k), p(1.001 + k)]).buffer(.45) for k in range(5)]))):
            r = M.net(net, ("In1.Cu", cut)); got.append(bad(r)); print("  %-56s on %s: %.1f dB (was %.1f): %s" % (what, r["net"], r["db"], r0["db"], "found" if got[-1] else "MISSED"))
        print("route_in2_gate --plant: %d of %d planted faults found" % (sum(got), len(got))); return 0 if all(got) else 1
    R = sorted((r for r in (M.net(n) for n in M.nets()) if r), key=lambda r: -r["db"]); n = sum(map(bad, R))
    for r in R:
        if bad(r) or a.all or r in R[:5]:
            print("%s %-18s %6.1f dB at %.2f GHz  %5.1f mm on In2, %.1f mm of it with over 2 %% of its return charge on missing ground%s; worst %s" % ("FAIL" if bad(r) else "ok  ", r["net"], r["db"], r["at_ghz"], r["mm"], r["touched_mm"], ", %.1f mm bare on both sides" % r["bare_mm"] if r["bare_mm"] else "", " ".join("%.0f %% at (%.2f, %.2f)" % (100 * f, x, y) for f, x, y in r["worst"]) or "-"))
    if a.json: json.dump(R, open(a.json, "w"), indent=1)
    print("route_in2_gate: %d nets with In2 50 ohm copper, %d reflect more than %.0f dB to %.0f GHz from the holes in their planes (or run bare): %s" % (len(R), n, LIMIT_DB, FMAX / 1e9, "FAIL" if n or not R else "PASS"))
    return 1 if n or not R else 0


if __name__ == "__main__":
    sys.exit(main())
