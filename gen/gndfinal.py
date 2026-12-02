"""(Layout agent 7, ground-via helper, 2026-11-26) The final ground-via pass, ported from the pod (DroneChirp-TXR
gen/routes.py: pair_return_vias and autoroute's FINAL_RV_RIP, Pod fix agent 4) and run by routes.autoroute right after
return_vias with DRONECHIRP_GND_FINAL=1.

routes.return_vias lays a 0.3/0.15 mm ground via beside each fast via where one fits; on la7_c1 s3, 85 of 193 fast
vias found no spot, and some of the ground vias it found or kept stood inside another fast via's antipad
(gen/antipads.py), so a hole had to shrink below its floor (BELOW FLOOR) or the ground via joined no fill (GND VIA
UNJOINED).  This pass:

1. a fast via (return_vias' nets: the router's rf and bb kinds and routes.FAST_SIG_RE) is served when a ground via
   within REACH (1.0 mm) has its centre outside every fast via's hole at the hole's floor plus antipads.GND_CENTRE_OUT
   (hole_of: 0.75 mm from a via whose stub runs down, In4's 0.7 mm floor; 0.65 mm from a B-to-inner via, In1's 0.6):
   it then joins the In1, In3 and In4 fills and no hole need go below its floor for it.  The router's own ground vias
   (return_vias') standing inside a hole first come out (PRUNE): they join no fill there, and antipads.add shrank a hole
   below its floor for one where it was the only one within reach;
2. an unserved via gets a ground via at the best free spot of its ring (exact test, as routes._via_free; outside every
   hole at its target, 0.95 / 0.85 mm, where it can, so no hole shrinks; not where another net pours In3);
3. with no free spot: at the spot whose blockers are all router copper (never planned copper) of at most MAX_RIP slow
   signal nets (kind "sig", whole, not a pair leg, not FAST_SIG_RE, not fast), those nets' router copper is ripped up
   (routing.Router.rip), the ground via laid and the nets routed again with their autoroute spec; kept only if every one
   comes out whole, else everything is put back exactly (Router.restore, as routes.repair and gen/negotiate.py do);
4. a coupled pair's via (routes.ROUTE_PAIRS) still unserved: the coordinator's rule (a) accepts a ground via within
   PAIR_REACH (1.5 mm), or its partner's via served (pending the cavity check); the pass tries the 1.0-1.5 mm ring for it.
   Single-ended fast vias need REACH.

Knobs: DRONECHIRP_GND_FINAL=1 (routes.py: run it), DRONECHIRP_GND_FINAL_S (budget, s; 2400), DRONECHIRP_GND_FINAL_TRIES
(rip attempts a via; 6), DRONECHIRP_GND_FINAL_RIP (0: free spots only), DRONECHIRP_GND_FINAL_PRUNE (0: keep the in-hole
ground vias), DRONECHIRP_GND_FINAL_VERBOSE (1: a line a via),
trial(): gen/negotiate.py's DRONECHIRP_NEG_MODE=gnd on a parked first pass (routes._park): the counts with and
without the pass, no board (a forked copy of the router hung in KiCad's fill and in its save, twice: their thread pool
does not survive a fork; a board A/B is two builds of one seed, the knob on and off).
"""
import math, os, time
import router as RR
import routing as RT

E = os.environ.get
REACH = 1.0
PAIR_REACH = 1.5
MAX_RIP = 3
BUDGET = float(E("DRONECHIRP_GND_FINAL_S", "2400"))
TRIES = int(E("DRONECHIRP_GND_FINAL_TRIES", "6"))
RIP = E("DRONECHIRP_GND_FINAL_RIP", "1") == "1"
VERBOSE = E("DRONECHIRP_GND_FINAL_VERBOSE", "1") == "1"
PRUNE = E("DRONECHIRP_GND_FINAL_PRUNE", "1") == "1"
# (ECP5 layout agent 12's gates helper, 2026-12-01: the coordinator's via roles, SIMULATION_PLAN.md 5, rules_check
# via_size) a ground via beside a fast via outside a ball field is 0.45/0.25 or more; DRONECHIRP_RETURN_VIA_SIZE=small
# keeps the 0.3/0.15 mm ground via this pass laid before (as routes.return_vias did)
SV = RT.SMALL_VIA if E("DRONECHIRP_RETURN_VIA_SIZE", "class") == "small" else RT.VIA
NEED = SV[0] / 2 + RR.CLEAR                       # its pad's clearance from other nets' copper (routes._via_free)
MARGIN = 0.005


def hole_out():
    import antipads as AP
    return max(AP.ANTIPAD_R_MIN, AP.ANTIPAD_R_MIN_IN4, AP.R8_F2IN2_MIN if AP.ST.L8 else 0.0) + AP.GND_CENTRE_OUT   # (8 layers: the F-In2 floor)


def hole_good():
    import antipads as AP
    return max(AP.ANTIPAD_R, AP.ANTIPAD_R_IN4) + AP.GND_CENTRE_OUT


def _short(n):
    return n.split("/")[-1]


def hole_of(R, net, x, y):
    """The antipads gen/antipads.py will give the fast via of `net` at (x, y), as (centre-out radius a joined ground
    via needs at the floor, and at the target), or None: an inner exit (a track on In2 or In3 ends at it) holes In4 when
    the stub runs down (joined on F, or on both outer layers: the branch rule, or on neither), In1 alone when it runs up
    (joined on B and not F)."""
    import antipads as AP
    J = set()
    for i in R.by_net.get(net, []):
        it = R.items[i]
        s = it.seg
        if s and s[0] != "via" and len(s) == 4 and hasattr(s[1], "__len__"):
            if any(abs(e[0] - x) < 0.05 and abs(e[1] - y) < 0.05 for e in (s[1], s[2])):
                J.add(s[0])
    if not J & {1, 3, 4}:                         # (8 layers: In4 is index 4)
        return None
    c = AP.GND_CENTRE_OUT
    r8 = AP.rule8_router(J)                       # (Layout agent 10: the 8-layer rule, S4's via models)
    if r8 is not None:
        return r8[1] + c, r8[0] + c
    if 2 in J and 0 not in J:                     # B to an inner layer: the stub runs up, In1 is the ground layer holed
        return AP.ANTIPAD_R_MIN + c, AP.ANTIPAD_R + c
    return max(AP.ANTIPAD_R_MIN, AP.ANTIPAD_R_MIN_IN4) + c, max(AP.ANTIPAD_R, AP.ANTIPAD_R_IN4) + c


class Pass:
    def __init__(self, R, spec, order, kinds, route_power, log):
        import routes as RS
        self.RS, self.R, self.spec, self.kinds, self.route_power, self.log = RS, R, spec, kinds, route_power, log
        self.rank = {n: i for i, n in enumerate(order)}
        g = R.g
        self.nbase = getattr(R, "_nbase", None) or bytes(g.novia)
        self.gnd_nid = R.nid("GND")
        # the fast vias, as return_vias picks them
        self.fast, self.holed = [], []
        for net, k in kinds.items():
            if k not in ("rf", "bb") and not RS.FAST_SIG_RE.search(net):
                continue
            for i in R.by_net.get(net, []):
                it = R.items[i]
                if it.what != "via" or not it.seg:
                    continue
                _, x, y, _d = it.seg
                h = hole_of(R, net, x, y) if RS.is_fast(R, net) else None
                self.fast.append((net, x, y, h is not None))
                if h:
                    self.holed.append((x, y) + h)
        self.fast.sort()
        # the coupled pairs' partners (ROUTE_PAIRS), by full net name
        full = {_short(n): n for n in kinds}
        self.partner = {}
        for p in RS.ROUTE_PAIRS:
            a, b = full.get(p[0]), full.get(p[1])
            if a and b:
                self.partner[a], self.partner[b] = b, a
        legs = {_short(x) for p in RS.ROUTE_PAIRS for x in p[:2]} | set(RS.PAIR_LEGS)
        self.soft = set()
        for n, k in kinds.items():
            s = _short(n)
            if k != "sig" or n == "GND" or RS.FAST_SIG_RE.search(n) or s in legs or RS.is_fast(R, n) or \
                    any(s.startswith(x + "_") for x in RS.PAIR_CLASS) or R.unrouted(n):
                continue
            self.soft.add(n)
        # the pads and footprint copper (local_copper less its tracks and vias), bucketed by 1 mm cell, once
        box = (g.x0, g.y0, g.x0 + g.w, g.y0 + g.h)
        self.static = []
        for L in range(RR.NL):
            b = {}
            for e in RS.local_copper(R, L, box):
                if e[4] in ("via", "track"):
                    continue
                bb = e[3]
                for i in range(int(math.floor(bb[0])), int(math.floor(bb[2])) + 1):
                    for j in range(int(math.floor(bb[1])), int(math.floor(bb[3])) + 1):
                        b.setdefault((i, j), []).append(e)
            self.static.append(b)
        self.gnd = self._gnd_vias()
        # (spot_ok tests the router's items; where the board holds tracks or vias they do not, local_copper's scan too)
        n_board = sum(1 for t in R.board.GetTracks())
        n_items = sum(1 for it in R.items if it.seg and it.what != "dead" and it.obj is not None)
        self.board_extra = n_board != n_items
        log("GND FINAL: %d tracks and vias on the board, %d router items%s" % (
            n_board, n_items, "" if not self.board_extra else ": local_copper's exact test as well"))
        self.stats = dict(free=0, ripped=0, undone=0, pair_free=0, pair_ripped=0, nets=[], tries=0)

    # ---- the state ---------------------------------------------------------------------------------------------
    def _gnd_vias(self):
        R = self.R
        return [(R.items[i].seg[1], R.items[i].seg[2]) for i in R.by_net.get("GND", [])
                if R.items[i].what == "via" and R.items[i].seg]

    def slack(self, qx, qy):
        """How far (qx, qy) stands outside the holes it must clear: (at their floors, at their targets)."""
        so = sg = 9.0
        for hx, hy, ro, rg in self.holed:
            if abs(qx - hx) < 1.5 and abs(qy - hy) < 1.5:
                d = math.hypot(qx - hx, qy - hy)
                so, sg = min(so, d - ro), min(sg, d - rg)
        return so, sg

    def joinable(self, gx, gy):
        return self.slack(gx, gy)[0] >= -1e-6

    def served(self, x, y, reach=REACH):
        return any(math.hypot(gx - x, gy - y) <= reach and self.joinable(gx, gy) for gx, gy in self.gnd)

    def pair_ok(self, net, x, y):
        """The coordinator's rule (a) for a coupled pair's via: a ground via within PAIR_REACH or its partner's via
        (within PAIR_REACH) served."""
        if self.served(x, y) or (net in self.partner and self.served(x, y, PAIR_REACH)):
            return True
        p = self.partner.get(net)
        return bool(p) and any(n == p and math.hypot(px - x, py - y) <= PAIR_REACH and self.served(px, py)
                               for n, px, py, _ in self.fast)

    def count(self):
        strict = [v for v in self.fast if not self.served(v[1], v[2])]
        relaxed = [v for v in strict if not (v[0] in self.partner and self.pair_ok(v[0], v[1], v[2]))]
        # (a holed via whose ground vias within reach all stand inside a hole: antipads.add would shrink below the floor)
        floor = sum(1 for n, x, y, h in self.fast if h and not self.served(x, y) and
                    any(math.hypot(gx - x, gy - y) <= REACH for gx, gy in self.gnd))
        return len(self.fast), len(strict), len(relaxed), floor

    def prune_in_hole(self):
        """Take out the router's own ground vias (return_vias': laid after freeze_vias, no ground track at them) whose
        centre stands inside a fast via's hole at its floor: such a via joins no fill on that layer and so serves no
        fast via (gen/antipads.gnd_check, launch_check --return-vias), and antipads.add shrinks the hole below its floor
        for it (BELOW FLOOR) when it is the only one within reach; its room may hold one that joins.  Returns how many."""
        R = self.R
        vc = getattr(R, "_vcount", None)
        if vc is None:
            return 0
        gt = [R.items[i].seg for i in R.by_net.get("GND", []) if R.items[i].seg and R.items[i].seg[0] != "via"
              and R.items[i].what != "dead"]
        n = 0
        for i in list(R.by_net.get("GND", [])):
            it = R.items[i]
            if it.what != "via" or not it.seg:
                continue
            _, x, y, _d = it.seg
            if self.joinable(x, y) or not vc[R.g.k(x, y)]:
                continue
            if any(any(abs(e[0] - x) < 0.05 and abs(e[1] - y) < 0.05 for e in (t[1], t[2])) for t in gt):
                continue
            R._kill(i)
            n += 1
            if VERBOSE:
                self.log("   GND FINAL in-hole ground via at (%.2f, %.2f) taken out" % (x, y))
        self.gnd = self._gnd_vias()
        return n

    # ---- spots ------------------------------------------------------------------------------------------------
    def _near_items(self, x, y, r):
        """The live tracks and vias of nets other than GND near (x, y), and the GND vias: [(i, geom)]."""
        R = self.R
        out = []
        for i, it in enumerate(R.items):
            s = it.seg
            if not s or it.what == "dead":
                continue
            if s[0] == "via":
                if abs(s[1] - x) > r or abs(s[2] - y) > r:
                    continue
                pr = it.shape[3] if it.shape and it.shape[0] == "disc" else RT.VIA[0] / 2
                out.append((i, ("v", s[1], s[2], pr, s[3])))
            else:
                L, a, b, w = s
                if min(a[0], b[0]) - r > x or max(a[0], b[0]) + r < x or min(a[1], b[1]) - r > y or \
                        max(a[1], b[1]) + r < y:
                    continue
                out.append((i, ("t", L, a, b, w / 2)))
        return out

    def _static_ok(self, qx, qy):
        RS = self.RS
        i0, j0 = int(math.floor(qx)), int(math.floor(qy))
        for L in range(RR.NL):
            near, seen = [], set()
            for i in (i0 - 1, i0, i0 + 1):
                for j in (j0 - 1, j0, j0 + 1):
                    for e in self.static[L].get((i, j), ()):
                        if id(e) not in seen:
                            seen.add(id(e))
                            near.append(e)
            if not RS._clear_of(near, "GND", (qx, qy), (qx, qy), NEED):
                return False
        return True

    def probe(self, qx, qy, items):
        """What stands in the way of a ground via at (qx, qy) among `items` (_near_items): (None, nets to rip) if only
        rippable router copper, else (what, None)."""
        R = self.R
        need = set()
        for i, ge in items:
            it = R.items[i]
            if it.what == "dead" or not it.seg:
                continue
            if ge[0] == "v":
                c = math.hypot(qx - ge[1], qy - ge[2])
                hit = c - ge[3] < NEED or c < ge[4] / 2 + RT.VIA[1] / 2 + 0.25 + 0.06
            else:
                hit = RT.pt_seg((qx, qy), ge[2], ge[3]) - ge[4] < NEED
            if not hit or (it.net == "GND" and ge[0] == "t"):
                continue
            if it.net == "GND" or not it.routed or it.net not in self.soft:
                return "%s %s%s" % ("router" if it.routed else "planned", _short(it.net), " via" if ge[0] == "v" else ""), None
            need.add(it.net)
        return None, need

    def grid_ok(self, qx, qy, base_only=True):
        g = self.R.g
        if not (g.x0 + 1.0 <= qx < g.x0 + g.w - 1.0 and g.y0 + 1.0 <= qy < g.y0 + g.h - 1.0):
            return False
        # (no track keep-out test, as return_vias: a via ban sets the grid's novia too; the keep-only cells are In3's
        # under the In2 lines, where a ground via is stitching)
        return not (self.nbase if base_only else g.novia)[g.k(qx, qy)]

    def cands(self, net, x, y, rmin, rmax):
        """The spots round (x, y) between rmin and rmax: [(score, (qx, qy), nets to rip)], best first; a spot whose
        blockers include anything but rippable router copper is left out."""
        R = self.R
        items = self._near_items(x, y, rmax + 1.2)
        out, lens = [], {}
        nr = max(1, int(round((rmax - rmin) / 0.04)))
        radii = sorted({round(rmin + (rmax - rmin) * t / nr, 3) for t in range(nr + 1)})
        for r in radii:
            for a in range(36):
                qx, qy = round(x + r * math.cos(a * math.pi / 18), 3), round(y + r * math.sin(a * math.pi / 18), 3)
                d = math.hypot(qx - x, qy - y)
                if d > rmax:
                    continue
                so, sg = self.slack(qx, qy)
                if so < MARGIN or not self.grid_ok(qx, qy) or not self._static_ok(qx, qy):
                    continue
                bad, need = self.probe(qx, qy, items)
                if bad or len(need) > MAX_RIP:
                    continue
                for n in need:
                    if n not in lens:
                        lens[n] = sum(math.hypot(s[2][0] - s[1][0], s[2][1] - s[1][1]) for s in R.routed_copper(n)
                                      if s[0] != "via")
                in3 = R.g.zone[3][R.g.k(qx, qy)] not in (0, self.gnd_nid)
                out.append(((len(need), 0 if sg >= MARGIN else 1, int(in3),
                             round(sum(lens[n] for n in need), 1), round(d, 3)), (qx, qy), tuple(sorted(need))))
        out.sort()
        return out

    def spot_ok(self, qx, qy):
        """The exact test before a ground via is laid: the grid (no via ban, no keep-out), the pads and footprint
        copper, every live track and via (routes._via_free's clearance), and local_copper's board scan as well where the
        board holds tracks the router's items do not."""
        RS, R = self.RS, self.R
        if not self.grid_ok(qx, qy, base_only=False) or not self._static_ok(qx, qy):
            return False
        if not RS.in2_via_ok(R, "GND", qx, qy, SV[0] / 2):
            return False
        for i, ge in self._near_items(qx, qy, 1.5):
            it = R.items[i]
            if it.net == "GND":
                continue
            if ge[0] == "v":
                if math.hypot(qx - ge[1], qy - ge[2]) - ge[3] < NEED:
                    return False
            elif RT.pt_seg((qx, qy), ge[2], ge[3]) - ge[4] < NEED:
                return False
        if self.board_extra:
            box = (qx - 1.5, qy - 1.5, qx + 1.5, qy + 1.5)
            copper = {L: RS.local_copper(R, L, box) for L in range(RR.NL)}
            return RS._via_free(R, copper, "GND", qx, qy, r=SV[0] / 2)
        return True

    def lay(self, qx, qy):
        self.R.via("GND", qx, qy, size=SV)
        self.gnd.append((qx, qy))
        return len(self.R.items) - 1

    def spec_of(self, n):
        if n in self.spec:
            w, kw = self.spec[n]
            return w, dict(kw)
        RS, pads = self.RS, self.R.pads
        dig = all(pads.xy[k][1] < RS._O.TONGUE[2] for k in pads.of.get(n, []) if k in pads.xy)
        return (RS.SIG_W,), dict(layer_cost=RS.DIG_SIG if dig else RS.BOT, bbox_margin=20.0 * RS.SIG_POP,
                                 max_pop=int(3 * 400000 * RS.SIG_POP))

    def attempt(self, q, need):
        """Rip `need`, lay the ground via at q, route them again; kept only if each is whole, else all put back."""
        R = self.R
        saved = {n: R.routed_copper(n) for n in need}
        nf = len(R.failed)
        gi, ok = None, False
        self.stats["tries"] += 1
        try:
            for n in need:
                R.rip(n)
            if self.spot_ok(*q):
                gi = self.lay(*q)
                for n in sorted(need, key=lambda n: self.rank.get(n, 1 << 30)):
                    R.region.pop(n, None)
                    w, kw = self.spec_of(n)
                    self.route_power(R, n, w, **kw)
                ok = all(not R.unrouted(n) for n in need)
        finally:
            if not ok:
                if gi is not None:
                    R._kill(gi)
                    self.gnd.remove(q)
                for n in need:
                    R.rip(n)
                    R.restore(n, saved[n])
                    R.region.pop(n, None)
                R.failed = R.failed[:nf]
        return ok

    # ---- the passes -------------------------------------------------------------------------------------------
    def serve(self, v, rmin, rmax, rip, t_end, tag):
        """One via: a free spot, else (rip) up to TRIES rip-ups.  Returns what it did or why not."""
        net, x, y, holed = v
        cs = self.cands(net, x, y, rmin, rmax)
        for sc, q, need in cs:
            if need:
                break
            if self.spot_ok(*q):
                self.lay(*q)
                self.stats["pair_free" if tag == "pair" else "free"] += 1
                return "free spot (%.2f, %.2f) %.2f mm out" % (q[0], q[1], sc[4])
        if not rip:
            return None
        tried, failed = 0, {}
        for sc, q, need in cs:
            if not need or time.time() > t_end or tried >= TRIES:
                continue
            if failed.get(need, 0) >= 2:              # (the same nets twice in vain: another spot's nets next)
                continue
            tried += 1
            if self.attempt(q, need):
                self.stats["pair_ripped" if tag == "pair" else "ripped"] += 1
                self.stats["nets"] += [n for n in need if n not in self.stats["nets"]]
                return "ripped %s for (%.2f, %.2f) %.2f mm out, routed again whole" % (
                    " ".join(_short(n) for n in need), q[0], q[1], sc[4])
            failed[need] = failed.get(need, 0) + 1
            self.stats["undone"] += 1
        return None

    def why(self, v, rmin, rmax):
        """Why a via has no spot: the commonest blocker class round its ring (for the log)."""
        net, x, y, _ = v
        n_hole = n_base = n_static = n_hard = n_many = n_band = 0
        base_why = {}
        items = self._near_items(x, y, rmax + 1.2)
        hard = {}
        for r in (rmin, (rmin + rmax) / 2, rmax):
            for a in range(36):
                qx, qy = x + r * math.cos(a * math.pi / 18), y + r * math.sin(a * math.pi / 18)
                if self.slack(qx, qy)[0] < MARGIN:
                    n_hole += 1
                    continue
                if not self.grid_ok(qx, qy):
                    gap = self.pad_gap(qx, qy)
                    vd = [(self.R.items[i].net == "GND", self.R.items[i].routed) for i, ge in items if ge[0] == "v" and
                          math.hypot(qx - ge[1], qy - ge[2]) < ge[4] / 2 + RT.VIA[1] / 2 + 0.25 + 0.06]
                    if vd:
                        key = "gnd via" if any(a for a, _ in vd) else "via"
                    elif gap < NEED - 0.01:
                        key = "in pad"
                    elif gap < RT.VIA[0] / 2 + RR.CLEAR + 0.12:
                        key = "pad band"
                        n_band += 1               # (banned only by the router's 0.45 mm via margin round a pad?)
                    else:
                        key = "other"
                    base_why[key] = base_why.get(key, 0) + 1
                    n_base += 1
                    continue
                if not self._static_ok(qx, qy):
                    n_static += 1
                    continue
                bad, need = self.probe(qx, qy, items)
                if bad:
                    n_hard += 1
                    hard[bad] = hard.get(bad, 0) + 1
                elif len(need) > MAX_RIP:
                    n_many += 1
        top = sorted(hard.items(), key=lambda t: -t[1])[:3]
        return ("spots in holes %d, no-via %d (%s), pads %d, "
                "unrippable copper %d (%s), >%d nets %d" % (n_hole, n_base, " ".join("%s %d" % t for t in sorted(
                    base_why.items())), n_static, n_hard,
                                                            ", ".join("%s x%d" % t for t in top), MAX_RIP, n_many))

    def pad_gap(self, qx, qy):
        """The distance from (qx, qy) to the nearest pad or footprint copper edge, any net."""
        i0, j0 = int(math.floor(qx)), int(math.floor(qy))
        best = 9.0
        for L in range(RR.NL):
            for i in (i0 - 1, i0, i0 + 1):
                for j in (j0 - 1, j0, j0 + 1):
                    for n, kind, sh, bb, what in self.static[L].get((i, j), ()):
                        if kind == "disc":
                            d = math.hypot(qx - sh[0], qy - sh[1]) - sh[2]
                        elif kind == "seg":
                            d = RT.pt_seg((qx, qy), sh[0], sh[1]) - sh[2]
                        else:
                            d = math.hypot(max(0.0, sh[0] - qx, qx - sh[2]), max(0.0, sh[1] - qy, qy - sh[3]))
                        best = min(best, d)
        return best

    def run(self):
        t0 = time.time()
        t_end = t0 + BUDGET
        log = self.log
        b = self.count()
        log("GND FINAL: %d fast vias (%d with antipads); %d with no joinable ground via within %.1f mm, %d of them "
            "pair vias not met by rule (a) either; %d holed vias whose ground vias within reach all stand in a hole; "
            "%d nets rippable" % (b[0], len(self.holed), b[1], REACH, b[2], b[3], len(self.soft)))
        if PRUNE:
            np_ = self.prune_in_hole()
            log("GND FINAL: %d of the router's ground vias inside a fast via's hole taken out (they joined no fill there)"
                % np_)
        lo = 0.55
        # 1, 2: free spots, then rip-ups, for every via with no joinable ground via within REACH
        for rip in ((False, True) if RIP else (False,)):
            for v in self.fast:
                if self.served(v[1], v[2]):
                    continue
                what = self.serve(v, lo, REACH - MARGIN, rip, t_end, "strict")
                if what and VERBOSE:
                    log("   GND FINAL %s (%.2f, %.2f): %s" % (_short(v[0]), v[1], v[2], what))
        # 3: the coupled pairs' vias left: rule (a)'s 1.5 mm
        for v in self.fast:
            if v[0] not in self.partner or self.pair_ok(v[0], v[1], v[2]):
                continue
            what = self.serve(v, REACH, PAIR_REACH - MARGIN, RIP, t_end, "pair")
            if what and VERBOSE:
                log("   GND FINAL %s (%.2f, %.2f) [pair, 1.5 mm]: %s" % (_short(v[0]), v[1], v[2], what))
        for v in self.fast:
            if not self.served(v[1], v[2]) and VERBOSE:
                ok = v[0] in self.partner and self.pair_ok(v[0], v[1], v[2])
                log("   GND FINAL LEFT %s (%.2f, %.2f)%s%s: %s" % (
                    _short(v[0]), v[1], v[2], " holed" if v[3] else "", " (pair: met by rule (a))" if ok else "",
                    self.why(v, lo, REACH - MARGIN)))
        self.R.failed = [f for f in self.R.failed if self.R.unrouted(f[0])]
        a = self.count()
        st = self.stats
        log("GND FINAL: %d free spots, %d by rip-up (%d nets ripped and routed again whole: %s), %d rip-ups undone, "
            "pairs at 1.0-1.5 mm %d free + %d ripped; %d tries, %.0f s" % (
                st["free"], st["ripped"], len(st["nets"]), " ".join(_short(n) for n in st["nets"]), st["undone"],
                st["pair_free"], st["pair_ripped"], st["tries"], time.time() - t0))
        log("GND FINAL: unserved within %.1f mm %d -> %d; not met by rule (a) %d -> %d; holed vias with only in-hole "
            "ground vias %d -> %d" % (REACH, b[1], a[1], b[2], a[2], b[3], a[3]))
        return b, a


def run(R, spec, order, kinds, route_power, log=print):
    """routes.autoroute's call (DRONECHIRP_GND_FINAL=1), after return_vias.  Never raises: a failure is logged and the
    build goes on with the board as the last whole attempt left it."""
    try:
        return Pass(R, spec, order, kinds, route_power, log).run()
    except Exception:
        import traceback
        log("GND FINAL: failed, the build goes on: " + traceback.format_exc().replace("\n", " | ")[-1500:])
        return None


# ---- the parked first pass's trial (gen/negotiate.py, DRONECHIRP_NEG_MODE=gnd) ------------------------------------
def trial(R, spec, order, kinds, log=print):
    """On a forked copy of a parked first pass (routes._park): DRONECHIRP_GND_PRE=none|old|neg|both first (the old
    repair, negotiate, or both, as negotiate.trial), then autoroute's stages after the repair (prune, widening, power
    stitching, necks, return_vias) and the pass if DRONECHIRP_GND_FINAL=1 (else its counts only).  No board: see the
    module's docstring."""
    import routes as RS
    import negotiate as NEG
    pre = E("DRONECHIRP_GND_PRE", "none")
    t0 = time.time()

    def in_pieces():
        return sum(1 for n in R.by_net if not n.startswith("<") and R.unrouted(n))
    log("gnd trial: %d in pieces at the start (pre %s, final pass %s)" % (in_pieces(), pre, E("DRONECHIRP_GND_FINAL")))
    if pre in ("neg", "both"):
        NEG.negotiate(R, spec, order, kinds, RS.route_power, log=log)
    if pre in ("old", "both"):
        RS.repair(R, spec, order)
        if in_pieces():
            RS.repair(R, spec, order, rounds=2, most=12, depth=2)
    pads = R.pads
    R.failed = [f for f in R.failed if R.unrouted(f[0])]
    log("router: %d in pieces after the repair" % in_pieces())
    nv = nt = 0
    for net in list(R.by_net):
        if net.startswith("<"):
            continue
        v, t = R.prune(net)
        nv += v
        nt += t
    wide = 0
    fine = set(RS.fine_chips(pads))
    pins = [xy for (ref, num), xy in pads.xy.items() if ref in fine]
    pamps = RS.power_amps(R, pads) if RS.POWER_CLASS else {}
    for net, k in kinds.items():
        cw = ((1.5, 1.0, 0.6) if RS.POWER_CLASS else ())
        cw = tuple(w for w in cw if w <= RS.power_w(pamps.get(net, 0.3)) + 1e-9)
        if k == "pwr5" or net == RS.HEAT_HEAD:
            wide += R.fatten(net, tuple(sorted(set(cw + RS.RAILS_5V), reverse=True)), keep_narrow=pins)[0]
        elif k == "vin":
            wide += R.fatten(net, RS.RAILS_VIN, keep_narrow=pins)[0]
        elif k == "pwr":
            wide += R.fatten(net, tuple(sorted(set(cw + RS.RAILS_3V3), reverse=True)), keep_narrow=pins)[0]
    if RS.POWER_CLASS:
        na, ns_ = RS.power_stitch(R, pads, RS.power_amps(R, pads))
        log("router: %d companion vias on the power class's routed layer changes; %d short of their count" % (na, ns_))
    nn, nl = RS.neck_clear(R)
    if RS.RETURN_VIAS:
        a_, h_, n_ = RS.return_vias(R, kinds)
        log("router: return vias: %d ground vias added beside fast-net vias, %d had one within 1.0 mm, %d without a "
            "spot" % (a_, h_, n_))
    P = Pass(R, spec, order, kinds, RS.route_power, log)
    if E("DRONECHIRP_GND_FINAL") == "1":
        P.run()
    else:
        b = P.count()
        log("GND FINAL (not run): %d fast vias; %d unserved within 1.0 mm; %d not met by rule (a); %d holed with "
            "only in-hole ground vias" % b)
    log("gnd trial: %d in pieces at the end (%.0f s)" % (in_pieces(), time.time() - t0))
