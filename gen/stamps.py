"""Postage stamps of the router's obstacle grid at the moment a connection fails (layout agent 4, 2026-11-26;
HANDOFF_ROUTING.md 10.4, ~/OpticsPCBs/CLAUDE_PCB.md's router lessons: "look at postage stamps of the router's own
obstacle grid around one failed connection ... take them the moment the net fails").

DRONECHIRP_STAMPS=<dir> turns it on.  routing.Router.route_net calls capture() wherever a piece of a net fails (walled
in, out of search budget, or no cell to start or end on).  Each capture is one JSON file <dir>/<net>__<n>.json holding,
for a window round the failed piece (the walled-in region's box and a margin, or 8 mm round the start):

- per routing layer, every cell's state for the failing search's own width class: free, the net's own copper, blocked
  by an item (its index in `owners`: net, pad / planned / routed copper), a keep-out, another net's pour, or blocked
  with no item found (the board edge's band, a bare obstacle);
- the cells the search explored (when it was walled in: router.last_region), its start and goal cells;
- the walls: the owners of blocked cells next to explored cells, with their cell counts, per layer (also printed as
  one STAMP line in the log).

tools/stamps.py renders the files as PNGs (one row of four layer panels a net, coloured by owner) and tabulates the
walls of the nets that fail in every seed.  Pure Python (KiCad's interpreter has no numpy): arrays are zlib'd uint16.
"""
import base64, json, os, time, zlib
from array import array

DIR = os.environ.get("DRONECHIRP_STAMPS", "")
ON = bool(DIR)
PER_NET = int(os.environ.get("DRONECHIRP_STAMPS_PER_NET", "6"))
MAX_MM = 16.0                                   # largest window side
MIN_MM = 5.0
FREE, OWN, KEEP, POUR, BARE = 0, 1, 2, 3, 4     # cell codes; an owner is FIRST + its index in `owners`
FIRST = 8
_count = {}
_bbox_cache = {}
_seq = [0]
phase = "build"                                 # routes.py may set "first", "repair" ... (labels only)


def _short(net):
    return net.split("/")[-1]


def _item_box(R, i, it):
    b = R._bbox(it)
    if b is not None:
        return b
    if i in _bbox_cache:
        return _bbox_cache[i]
    g = R.g
    b = None
    for (L, c), ks in it.stamp.items():          # a pour or bare obstacle: the box of its widest class's cells
        if ks:
            nx = g.nx
            iis = [k % nx for k in ks]
            jjs = [k // nx for k in ks]
            xa, ya = g.pos(min(jjs) * nx + min(iis))
            xb, yb = g.pos(max(jjs) * nx + max(iis))
            b = (xa, ya, xb, yb) if b is None else (min(b[0], xa), min(b[1], ya), max(b[2], xb), max(b[3], yb))
            break
    _bbox_cache[i] = b
    return b


def capture(R, net, cls, src, starts, goals, layers, why):
    """Called from routing.Router.route_net on a failure, with the grid as it is (the net's own items dropped back)."""
    if not ON:
        return
    n_ = _count.get(net, 0) % PER_NET            # the last PER_NET captures a net kept (each overwrites its oldest)
    _count[net] = _count.get(net, 0) + 1
    t0 = time.time()
    g = R.g
    nx, n = g.nx, g.n
    region = list(getattr(g, "last_region", None) or []) if why.startswith("walled") else []
    # the window: the start piece's cells (its centre), the explored region's box, a margin
    sc = [k for (_, k) in starts] or [k for i in src for ks in R.items[i].cells.values() for k in ks]
    if not sc:
        return
    cx = sum(k % nx for k in sc) / float(len(sc))
    cy = sum(k // nx for k in sc) / float(len(sc))
    half = int(MIN_MM / 2 / 0.1)
    i0, i1, j0, j1 = int(cx) - half, int(cx) + half, int(cy) - half, int(cy) + half
    lim = int(MAX_MM / 2 / 0.1)
    for st in region:
        k = st % n
        i, j = k % nx, k // nx
        if abs(i - cx) <= lim and abs(j - cy) <= lim:
            i0, i1, j0, j1 = min(i0, i), max(i1, i), min(j0, j), max(j1, j)
    m = 10
    i0, j0 = max(0, i0 - m), max(0, j0 - m)
    i1, j1 = min(nx - 1, i1 + m), min(g.ny - 1, j1 + m)
    W, H = i1 - i0 + 1, j1 - j0 + 1
    xa, ya = g.pos(j0 * nx + i0)
    xb, yb = g.pos(j1 * nx + i1)
    # owners: every live item whose stamp for this class reaches the window
    owners, okey = [], {}
    NLg = len(g.keep)                            # the grid's routing layers (4; 6 in the 8-layer trial)
    codes = {L: array("H", bytes(2 * W * H)) for L in range(NLg)}
    me = R.nid(net) if hasattr(R, "nid") else 0
    for L in range(NLg):
        gl, kl, zl, a = g.g[(L, cls)], g.keep[L], g.zone[L], codes[L]
        for j in range(j0, j1 + 1):
            base = j * nx
            row = (j - j0) * W
            for i in range(i0, i1 + 1):
                k = base + i
                if kl[k]:
                    a[row + i - i0] = KEEP
                elif gl[k]:
                    a[row + i - i0] = BARE
                elif zl[k] and zl[k] != me:
                    a[row + i - i0] = POUR
    # where a via could stand for this net's via class (0), barred by a drill's or a pad's no-via cells (1), or by
    # another net's copper on some layer (2)
    vk = R.via_kind.get(net, "via") if hasattr(R, "via_kind") else "via"
    vgs = [g.g[(L, vk)] for L in range(NLg)]
    vias = bytearray(W * H)
    for j in range(j0, j1 + 1):
        for i in range(i0, i1 + 1):
            k = j * nx + i
            p = (j - j0) * W + i - i0
            if g.novia[k]:
                vias[p] = 1
            elif any(v[k] for v in vgs):
                vias[p] = 2
    pad_of = {}
    for i, it in enumerate(R.items):
        if it.what == "dead" or not it.stamp:
            continue
        b = _item_box(R, i, it)
        if b is None or b[2] < xa - 1.0 or b[0] > xb + 1.0 or b[3] < ya - 1.0 or b[1] > yb + 1.0:
            continue
        own = it.net == net
        if own:
            cat = "own"
        elif it.routed:
            cat = "routed"
        elif it.what in ("track", "via", "copper"):
            cat = "planned " + it.what
        else:
            cat = "pad" if "." in it.what else (it.what or "item")
        key = (it.net, cat)
        for (L, c), ks in it.stamp.items():
            if c != cls or L >= NLg:
                continue
            a = codes[L]
            for k in ks:
                i_, j_ = k % nx, k // nx
                if i0 <= i_ <= i1 and j0 <= j_ <= j1:
                    p = (j_ - j0) * W + i_ - i0
                    cur = a[p]
                    if own:
                        if cur in (FREE, BARE):
                            a[p] = OWN
                        continue
                    if cur in (FREE, BARE, POUR) or (cur >= FIRST and owners[cur - FIRST][1] == "pad" and cat == "routed"):
                        if key not in okey:
                            okey[key] = len(owners)
                            owners.append(key)
                        a[p] = FIRST + okey[key]
                        if cat == "pad":
                            pad_of.setdefault(key, set()).add(it.what)
    # explored, starts, goals inside the window
    def local(states):
        out = []
        for st in states:
            if isinstance(st, tuple):
                L, k = st
            else:
                L, k = divmod(st, n)
            i_, j_ = k % nx, k // nx
            if i0 <= i_ <= i1 and j0 <= j_ <= j1:
                out.append((L, (j_ - j0) * W + i_ - i0))
        return out
    reg = local(region)
    sts = local(starts)
    gls = local(goals)
    # walls: owners of blocked cells 8-next to explored cells, per layer
    walls = {}
    regset = {}
    for L, p in reg:
        regset.setdefault(L, set()).add(p)
    for L, ps in regset.items():
        a = codes[L]
        cnt = {}
        seen = set()
        for p in ps:
            pi, pj = p % W, p // W
            for di in (-1, 0, 1):
                for dj in (-1, 0, 1):
                    qi, qj = pi + di, pj + dj
                    if 0 <= qi < W and 0 <= qj < H:
                        q = qj * W + qi
                        if q in ps or q in seen:
                            continue
                        c = a[q]
                        if c != FREE:
                            seen.add(q)
                            lab = ("own" if c == OWN else "keep-out" if c == KEEP else "pour" if c == POUR else
                                   "bare/edge" if c == BARE else "%s(%s)" % (_short(owners[c - FIRST][0]),
                                                                            owners[c - FIRST][1]))
                            cnt[lab] = cnt.get(lab, 0) + 1
        walls[L] = sorted(cnt.items(), key=lambda t: -t[1])
    _seq[0] += 1
    rec = {"net": net, "short": _short(net), "cls": cls, "why": why, "phase": phase, "seq": _seq[0],
           "seed": os.environ.get("COSTASLINK_ROUTE_SEED", ""), "layers": list(layers),
           "win": [i0, j0, i1, j1], "W": W, "H": H, "x0": xa, "y0": ya, "pitch": 0.1,
           "vias": base64.b64encode(zlib.compress(bytes(vias), 6)).decode(), "via_cls": vk,
           "codes": {str(L): base64.b64encode(zlib.compress(codes[L].tobytes(), 6)).decode() for L in range(NLg)},
           "owners": [[_short(o[0]), o[1], sorted(pad_of.get(o, ()))[:6]] for o in owners],
           "region": reg, "starts": sts, "goals": gls[:4000], "n_goals": len(goals),
           "walls": {str(L): w[:12] for L, w in walls.items()},
           "src": sorted({R.items[i].what for i in src if R.items[i].what not in ("track", "via")})[:8],
           "t": round(time.time() - t0, 3)}
    try:
        os.makedirs(DIR, exist_ok=True)
        fn = os.path.join(DIR, "%s__%d.json" % (_short(net).replace("(", "_").replace(")", "_").replace("/", "_"), n_))
        with open(fn, "w") as f:
            json.dump(rec, f, separators=(",", ":"))
    except OSError as e:
        print("stamps: could not write (%s)" % e, flush=True)
        return
    import stack as _ST                           # (Layout agent 10: the router's layer names, 8 layers F In2 B In5 In4)
    LN = tuple(n.split(".")[0] for n in _ST.ROUTER) + ("?",) * 4
    print("   STAMP %s [%s] %s from %s: %s" % (_short(net), cls, why[:40], ",".join(rec["src"][:3]) or "a track", "; ".join(
        "%s %s" % (LN[L], ", ".join("%s %d" % t for t in walls[L][:4])) for L in sorted(walls)) or "no region"),
          flush=True)
