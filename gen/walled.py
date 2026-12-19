"""Negotiated rip-up for a set of contending nets: the pod's walled-set stage (the pod's gen/negotiate.py, Pod layout
agent 18, 2026-12-09), ported to the ECP5 by pod agent 24 (2026-12-18, E10) as gen/walled.py (the ECP5's own
gen/negotiate.py is layout agent 7's victim negotiation, a different stage).  PathFinder, McMurchie and Ebeling,
"PathFinder: a negotiation-based performance-driven router for FPGAs", FPGA '95.

The repair and the ECP5's negotiation route the walled net first and re-lay its victims on hard copper: two nets that
wall each other end with one of them in pieces, whichever goes first (E8 on rp18 seed 4: U412-AIN3 / CML_SNS_A,
PHY_RX_CTL / ETH_RXD2, SM_VT / R523-Pad1 swapped in every rework step).  Here every net of the set is routed again and
again, each time seeing the others' copper not as a wall but as a cost: a step onto a cell the others' copper occupies
costs (1 + hist) * (1 + pf * occupancy) times its usual (gen/router.Grid.route's `soft`).  The present factor pf grows
each round, and every cell still contested at the end of a round adds to its history, so the nets that can go
elsewhere give the contested cells up to the one that cannot.  It stops when no two of them overlap and each is whole,
or after its rounds; then everything is made hard again, a net still overlapping another is ripped and routed against
the rest as the router would, and the whole set is kept only if fewer of its nets end in pieces than before.

Only the router's own copper of the set is soft; pads, planned copper and every other net stay hard walls.  Nothing here
runs unless asked: DRONECHIRP_REWORK_WALLED=1 in a rework (gen/routes.walled_step, on the nets the step names).
Knobs: DRONECHIRP_WALLED_PF0 (0.5), DRONECHIRP_WALLED_PF_GROW (1.6), DRONECHIRP_WALLED_HF (0.5),
DRONECHIRP_WALLED_ROUNDS (12) (the pod's DRONECHIRP_NEG_PF0 / _PF_GROW / _HF / _ROUNDS, renamed: the ECP5's
negotiation reads DRONECHIRP_NEG_ROUNDS).
"""
import os
import time
from array import array

import router as RR
import routing as RT

PF0 = float(os.environ.get("DRONECHIRP_WALLED_PF0", "0.5"))       # the present factor in the first round
PF_GROW = float(os.environ.get("DRONECHIRP_WALLED_PF_GROW", "1.6"))   # ... times this each round
HF = float(os.environ.get("DRONECHIRP_WALLED_HF", "0.5"))         # history added to a cell contested at a round's end
ROUNDS = int(os.environ.get("DRONECHIRP_WALLED_ROUNDS", "12"))


class Soft:
    """The negotiated nets' copper, out of the hard grid: its obstacle stamps counted per (layer, class), its vias'
    hole-spacing bans counted, and each cell's history."""

    def __init__(self, R, nets):
        g = R.g
        self.R, self.nets = R, set(nets)
        self.occ = {(L, c): array("H", bytes(2 * g.n)) for L in range(RR.NL) for c in RR.CLS}
        self.vban = array("H", bytes(2 * g.n))
        self.hist = [array("f", bytes(4 * g.n)) for _ in range(RR.NL)]
        self.pf = PF0
        self.mine = {n: [] for n in nets}         # item indices of each net held soft
        self.paths = {n: [] for n in nets}        # (class, via class, [(L, k), ...], first item, end) as laid
        #                                           (routing.Router._soft_path)

    def args(self, net, cls, vcls="via"):
        if net not in self.nets:
            return None
        return ([self.occ[(L, cls)] for L in range(RR.NL)], self.hist, self.pf,
                [self.occ[(L, vcls)] for L in range(RR.NL)], self.vban)

    def _ban_cells(self, it):
        _, x, y, d = it.seg
        return self.R.g._disc(x, y, d / 2 + RT.VIA[1] / 2 + 0.25)     # routing.Router.via's hole-spacing ban

    def _occ(self, stamp, sign):
        for key, ks in stamp.items():
            a = self.occ[key]
            if sign > 0:
                for k in ks:
                    a[k] += 1
            else:
                for k in ks:
                    if a[k]:
                        a[k] -= 1

    def soften(self, net, i0):
        """The net's router copper laid since item i0: out of the hard grid, into the counts."""
        R = self.R
        for i in R.by_net.get(net, []):
            if i < i0:
                continue
            it = R.items[i]
            if not it.routed or it.what == "dead" or i in self.mine[net]:
                continue
            R.g.sub(it.stamp)
            self._occ(it.stamp, +1)
            if it.what == "via" and it.seg:
                vc = getattr(R, "_vcount", None)
                for k in self._ban_cells(it):
                    if vc is not None and vc[k]:
                        vc[k] -= 1
                        if not vc[k]:
                            R.g.novia[k] = R._nbase[k]
                    self.vban[k] += 1
            self.mine[net].append(i)

    def harden(self, net):
        R = self.R
        for i in self.mine[net]:
            it = R.items[i]
            if it.what == "dead":
                continue
            self._occ(it.stamp, -1)
            R.g.add(it.stamp)
            if it.what == "via" and it.seg:
                vc = getattr(R, "_vcount", None)
                for k in self._ban_cells(it):
                    if self.vban[k]:
                        self.vban[k] -= 1
                    R.g.novia[k] = 1
                    if vc is not None:
                        vc[k] += 1
        self.mine[net] = []
        self.paths[net] = []

    def rip(self, net):
        """Take the net's soft copper out of the board and the counts (routing.Router._kill without the grid)."""
        R = self.R
        for i in self.mine[net]:
            it = R.items[i]
            if it.what == "dead":
                continue
            self._occ(it.stamp, -1)
            if it.what == "via" and it.seg:
                for k in self._ban_cells(it):
                    if self.vban[k]:
                        self.vban[k] -= 1
            it.stamp, it.cells, it.inner = {}, {}, {}
            if it.obj is not None:
                R.board.Remove(it.obj)
                if it.what == "via":
                    R.n_vias -= 1
                else:
                    R.n_tracks -= 1
            it.what, it.obj, it.seg = "dead", None, None
        self.mine[net] = []
        self.paths[net] = []

    def conflicts(self, net):
        """The states of the net's laid paths that the other soft nets' copper occupies (its own taken out first)."""
        R = self.R
        own = [R.items[i] for i in self.mine[net] if R.items[i].what != "dead"]
        for it in own:
            self._occ(it.stamp, -1)
        vown = []
        for it in own:
            if it.what == "via" and it.seg:
                for k in self._ban_cells(it):
                    if self.vban[k]:
                        self.vban[k] -= 1
                        vown.append(k)
        bad = set()
        try:
            for cls, vcls, path, n0, n1 in self.paths[net]:
                if all(R.items[i].what == "dead" for i in range(n0, n1)):
                    continue                      # laid and taken back (route_power's next width)
                for j, (L, k) in enumerate(path):
                    if self.occ[(L, cls)][k]:
                        bad.add((L, k))
                    if j and path[j - 1][1] == k and path[j - 1][0] != L:      # a via here
                        if self.vban[k] or any(self.occ[(L2, vcls)][k] for L2 in range(RR.NL)):
                            bad.add((L, k))
                            bad.add((path[j - 1][0], k))
        finally:
            for it in own:
                self._occ(it.stamp, +1)
            for k in vown:
                self.vban[k] += 1
        return bad


def negotiate(R, nets, route, rounds=ROUNDS, log=print, tag="walled sets"):
    """Route `nets` (a list, in the order to try them) together.  route(net) routes one net as the router would (its
    widths and layer costs) and returns nothing that matters.  Returns (before, after): how many of them were in
    pieces before and after.  Their copper is put back exactly when the result is not better."""
    t0 = time.time()
    nets = [n for n in nets if n in R.by_net]
    if not nets:
        return 0, 0
    if getattr(R, "_vcount", None) is None:
        R.freeze_vias()                           # (a trial at the plan point: its vias' bans can be taken back)
    saved = {n: R.routed_copper(n) for n in nets}
    nfail = len(R.failed)
    before = sum(1 for n in nets if R.unrouted(n))
    if not before:
        return 0, 0
    for n in nets:
        R.rip(n)
    S = Soft(R, nets)
    R.soft = S
    done = False
    try:
        for rnd in range(rounds):
            S.pf = PF0 * PF_GROW ** rnd
            t = time.time()
            for n in nets:
                S.rip(n)
                i0 = len(R.items)
                R.region.pop(n, None)
                route(n)
                S.soften(n, i0)
            bad = {n: S.conflicts(n) for n in nets}
            over = [n for n in nets if bad[n]]
            pieces = [n for n in nets if R.unrouted(n)]
            ncells = len(set().union(*bad.values())) if over else 0
            log("   %s round %d (pf %.2f): %d of %d overlap another (%d cells), %d in pieces%s (%.0f s)" % (
                tag, rnd + 1, S.pf, len(over), len(nets), ncells, len(pieces),
                (": " + " ".join(n.split("/")[-1] for n in over + [p for p in pieces if p not in over]))
                if over or pieces else "", time.time() - t), flush=True)
            if not over and not pieces:
                done = True
                break
            if not over and rnd >= 2:
                break                             # what is left in pieces is walled by hard copper, not by the set
            for cells in bad.values():
                for (L, k) in cells:
                    S.hist[L][k] += HF
        # make it legal: every net that still overlaps another goes, the rest are made hard, and each one that went
        # is routed against them as the router would
        # (greedy: the net with the most contested cells goes first, and the rest are measured again, so a pair that
        # overlaps loses one net, not both)
        over = []
        while True:
            bad = {n: S.conflicts(n) for n in nets if n not in over}
            bad = {n: c for n, c in bad.items() if c}
            if not bad:
                break
            worst = max(bad, key=lambda n: (len(bad[n]), n))
            S.rip(worst)
            over.append(worst)
        for n in nets:
            S.harden(n)
    finally:
        R.soft = None
    for n in over:
        R.region.pop(n, None)
        route(n)
    after = sum(1 for n in nets if R.unrouted(n))
    if after >= before and not done:
        for n in nets:
            R.rip(n)
            R.restore(n, saved[n])
        R.failed = R.failed[:nfail]
        log("   %s: %d -> %d of %d in pieces: undone (%.0f s)" % (tag, before, after, len(nets), time.time() - t0),
            flush=True)
        return before, before
    R.failed = [f for f in R.failed if f[0] not in nets or R.unrouted(f[0])]
    log("   %s: %d -> %d of %d in pieces%s, kept (%.0f s)" % (
        tag, before, after, len(nets), "" if not after else " (" + " ".join(
            n.split("/")[-1] for n in nets if R.unrouted(n)) + ")", time.time() - t0), flush=True)
    return before, after
