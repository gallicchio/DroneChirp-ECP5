"""The RF block's rework (the layout rework agent's RF fork, 2026-11-26), called from gen/placement.Plan.auto() right
after ecp5_rf_parts: every part it places here is fixed (chain_parts) before the rules hang the rest.

  1. The clock section's telemetry out from under U102 (HANDOFF_ROUTING.md 8.4 job 2).  On the bottom under the
     clock section every top chip's fan-out vias stand (their fan bands); a bottom chip there has no via spot for its
     own pins (U1407's ADC_FTUNE, SP7, VTUNE, SNS_SDA: pockets of 27-130 cells, every seed).  Each telemetry chip now
     stands where its courtyard is clear of every top chip's fan band and of the banks' bottom via fields:
       - the 5 GHz detector U1405 and the reference detector U1404 near their taps (R1429 at U103's Q3, R1425 at the
         squarer's input), each detector's 49.9 ohm and 10 nF straight off its RFIN pin (the rules had stood them
         11-13 mm away, so each 5 GHz tap ran 20 mm out and back);
       - the slow ADC U1407, the Vtune follower U1406 and the clock section's TMP1075 U1414 together west of the clock
         column, above channel A's bank, their filters at their pins, the ADC's three spare inputs' test pads beside it
         (they were 32 mm off in the test-pad grid at y 112);
       - R1435 (FTUNE's 10 k) at the delay chip's FTUNE node, so the long run is the isolated ADC side.
  2. P26 (gen/p26.py): each supply pin's 100 pF and 100 nF within 1 mm.  A top chip's capacitors stand on the bottom
     beneath the pin, the 100 pF's supply pad on a via 0.35 mm past the pin's tip (gen/revb_plan.p26_copper lays the
     pin's stub, the via and the bottom ties); U1403 (bottom) has its own beside the pin.  The 1 uF beside each
     NB7V52M wherever it fits nearest.
  3. The rails' test pads beside their rails (CLAUDE_PCB.md 46: a grid that gathered rails to one spot was a knot).
  4. The precision LDOs' current shunts beside their regulators' OUT pins (P25: ISNS_* short and wide).
  5. U105/U107's shadow: R517, R423, R515, R542 (top) off the bottom QFNs' footprints, so their pads have via spots.
"""
import math

import p26 as P26

_PL = None


def _pl():
    global _PL
    if _PL is None:
        import placement
        _PL = placement
    return _PL


VIA_R = 0.225 + 0.16          # a planned 0.45 mm via's copper and the grid's clearance


def _why(self, ref, pos, b_bands=True, extra=(), own_bands=False):
    """Why `ref` cannot stand at `pos`: blocked()'s reasons, and for any part (anchors too) the keep-outs, the planned
    copper, the banks' bottom via fields and, on the bottom, every top chip's fan band (its pins' via spots)."""
    PL = _pl()
    old = self.pos.get(ref)
    self.pos[ref] = pos
    try:
        why = self.blocked(ref, pos)
        if why:
            return why
        b = self.bbox(ref)
        side = pos[3]
        for kb in PL.KEEPOUTS:
            if PL.hit(b, kb):
                return "keep-out"
        for kb in getattr(self, "planned_keep", ()):
            if side in kb[4] and PL.hit(b, kb[:4]):
                return "planned copper"
        if side == "F" and ref in PL.ANCHORS:        # (blocked() leaves an anchor's fan-band check out)
            for cref, band in self.bands():
                if cref != ref and self.pos.get(cref, (0, 0, 0, "B"))[3] == "F" and PL.hit(b, band):
                    return cref + " fan band"
        if side == "B":
            q = _ep_clash(self, ref)
            if q:
                return q
            for kb in PL.BANK_KEEP_BOTTOM:
                if PL.hit(b, kb):
                    return "bank bottom"
            if b_bands:
                for cref, band in self.bands():
                    if cref != ref and self.pos.get(cref, (0, 0, 0, "B"))[3] == "F" and PL.hit(b, band):
                        return cref + " fan band"
        if own_bands:                                  # the same side's chips' fan bands (a bottom chip's own pins)
            for cref, band in self.bands():
                if cref != ref and self.pos.get(cref, (0, 0, 0, "X"))[3] == side and PL.hit(b, band):
                    return cref + " fan band (own side)"
        for kb in extra:
            if PL.hit(b, kb):
                return "extra"
        return None
    finally:
        if old is None:
            del self.pos[ref]
        else:
            self.pos[ref] = old


def _ep_points(self):
    """Where routing.ep_vias will put the top chips' paddle vias (a 0.8 mm grid, 0.45 mm in from the paddle's edges)."""
    if getattr(self, "_rf_ep", None) is None:
        PL = _pl()
        pts = []
        for ref, pos in self.pos.items():
            if pos[3] != "F" or ref[0] != "U" or "EP" not in self.fp(ref)["pads"]:
                continue
            px, py, w, h = self.fp(ref)["pads"]["EP"]
            cx, cy = PL.place_pt((px, py), pos)
            nx = max(1, int((w - 0.9) / 0.8) + 1)
            ny = max(1, int((h - 0.9) / 0.8) + 1)
            for i in range(nx):
                for j in range(ny):
                    pts.append((cx - (nx - 1) * 0.4 + i * 0.8, cy - (ny - 1) * 0.4 + j * 0.8))
        self._rf_ep = pts
    return self._rf_ep


def _ep_clash(self, ref):
    """A bottom part's pad of another net than ground within 0.6 mm of a top chip's paddle via."""
    PL = _pl()
    pos = self.pos[ref]
    for num, (px, py, w, h) in self.fp(ref)["pads"].items():
        if self.pin_net.get((ref, num), "").endswith("GND"):
            continue
        x, y = PL.place_pt((px, py), pos)
        for q in _ep_points(self):
            if abs(q[0] - x) < 0.6 + max(w, h) / 2 and abs(q[1] - y) < 0.6 + max(w, h) / 2:
                return "paddle via (%.2f, %.2f)" % q
    return None


def _search(self, ref, target, region, rots=(0, 90, 180, 270), side="B", step=0.25, b_bands=True, own_bands=False):
    """The free spot in region (x0, y0, x1, y1) nearest target, or None."""
    PL = _pl()
    x0, y0, x1, y1 = region
    cands = []
    nx, ny = int(round((x1 - x0) / step)), int(round((y1 - y0) / step))
    for i in range(nx + 1):
        for j in range(ny + 1):
            x, y = x0 + i * step, y0 + j * step
            cands.append((math.hypot(x - target[0], y - target[1]), x, y))
    cands.sort()
    for d, x, y in cands:
        for rot in rots:
            pos = PL.at(round(x, 3), round(y, 3), rot, side)
            if _why(self, ref, pos, b_bands, own_bands=own_bands) is None:
                return pos
    return None


def _two(self, ref, pads, side, check=True, b_bands=False, own_bands=False):
    """_put_two, kept only if the part is free there (check); returns True if it stands."""
    PL = _pl()
    old = self.pos.pop(ref, None)
    try:
        PL._put_two(self, ref, pads, side)
    except SystemExit:
        pass
    if ref not in self.pos:
        if old is not None:
            self.pos[ref] = old
        return False
    if check and _why(self, ref, self.pos[ref], b_bands, own_bands=own_bands) is not None:
        del self.pos[ref]
        if old is not None:
            self.pos[ref] = old
        return False
    return True


def _near_two(self, ref, net_a, xy, side="B", reach=(0.0, 3.5), b_bands=False, other=None, own_bands=False):
    """A two-pad part with its net_a pad as near xy as it is free (rings of 0.25 mm out to reach), its other pad on
    any of the four axes.  Returns True if placed."""
    nets = [self.pin_net.get((ref, n), "").split("/")[-1] for n in sorted(self.fp(ref)["pads"])]
    net_b = other or next(n for n in nets if n != net_a)
    (ax, ay, _, _), (bx, by, _, _) = [self.fp(ref)["pads"][n] for n in sorted(self.fp(ref)["pads"])[:2]]
    pitch = round(math.hypot(ax - bx, ay - by), 3)
    r = reach[0]
    while r <= reach[1] + 1e-9:
        k = max(1, int(round(2 * math.pi * r / 0.25))) if r > 0 else 1
        for i in range(k):
            a = 2 * math.pi * i / k
            x, y = xy[0] + r * math.cos(a), xy[1] + r * math.sin(a)
            for dx, dy in ((pitch, 0), (-pitch, 0), (0, pitch), (0, -pitch)):
                if _two(self, ref, {net_a: (round(x, 3), round(y, 3)), net_b: (round(x + dx, 3), round(y + dy, 3))},
                        side, b_bands=b_bands, own_bands=own_bands):
                    return True
        r += 0.25
    return False


def _planned_vias(self):
    return [((kb[0] + kb[2]) / 2, (kb[1] + kb[3]) / 2) for kb in getattr(self, "planned_keep", ()) if kb[4] == "FB"]


def _via_room(self, ref, r=0.9):
    """Each pad of a two-pad part has a via spot: no other part's pad of another net within r of it, either side."""
    for num in self.fp(ref)["pads"]:
        net = self.pin_net.get((ref, num), "").split("/")[-1]
        if _pads_near(self, self.pad_xy(ref, num), r, net, skip_ref=ref):
            return False
    return True


def _pads_near(self, xy, r, skip_net, sides="FB", skip_ref=None):
    """Any placed pad of another net within r of xy (edge distance, rectangles), on the given sides."""
    PL = _pl()
    x, y = xy
    for ref, pos in self.pos.items():
        if ref == skip_ref or (pos[3] not in sides and not self.fp(ref)["tht"]):
            continue
        if abs(pos[0] - x) > 12 or abs(pos[1] - y) > 12:
            continue
        for num, (px, py, w, h) in self.fp(ref)["pads"].items():
            net = self.pin_net.get((ref, num), "").split("/")[-1]
            if net == skip_net:
                continue
            cx, cy = PL.place_pt((px, py), pos)
            rot = pos[2] % 180
            hw, hh = (w / 2, h / 2) if abs(rot) < 1 else (h / 2, w / 2)
            dx, dy = max(abs(x - cx) - hw, 0.0), max(abs(y - cy) - hh, 0.0)
            if math.hypot(dx, dy) < r:
                return "%s.%s" % (ref, num)
    return None


# --------------------------------------------------------------------------------------------- 1. the telemetry
def _tap_xy(self, ref, line_net):
    """Where a detector's tap resistor stands, or (not placed yet) the nearest placed pad on the line it taps."""
    if ref in self.pos:
        return self.pos[ref][:2]
    full = next(k for k in self.nets if k.split("/")[-1] == line_net)
    pads = [self.pad_xy(r, n) for r, n in self.nets[full] if r in self.pos]
    return pads[0] if pads else (40.0, 88.0)


def telemetry(self, put):
    PL = _pl()
    rep = []
    tele = ("U1405", "U1404", "U1407", "U1406", "U1414")
    saved = {r: self.pos.pop(r) for r in tele if r in self.pos}
    self._rf_saved = saved
    self.__dict__.pop("_bands", None)                 # the fan bands are cached: drop the moved chips' old ones
    # (1a) the 5 GHz detector near its tap R1429 (U103's Q3, on top at the PLL's top-right corner), its RFIN pin
    tap = self.pad_xy("R1429", [n for n in self.fp("R1429")["pads"] if self.pin_net.get(("R1429", n), "").endswith("DCLK_T")][0])
    spots = {
        "U1405": (tap, (42.0, 58.5, 47.5, 68.0)),
        "U1404": (_tap_xy(self, "R1425", "REF_SQIN"), (33.0, 82.0, 38.5, 95.0)),
        "U1407": ((29.0, 63.5), (24.0, 55.5, 34.5, 67.8)),
        "U1406": ((32.5, 66.0), (24.0, 55.5, 34.5, 67.8)),
        "U1414": ((33.0, 62.0), (24.0, 55.5, 34.5, 67.8)),
    }
    for ref in tele:
        if ref == "U1405":
            continue                                  # (after P26: telemetry_u1405)
        target, region = spots[ref]
        pos = _search(self, ref, target, region)
        if pos is None:
            self.pos[ref] = saved[ref]
            rep.append("%s: no free spot clear of the fan bands in %s; left at %s" % (ref, region, saved[ref][:2]))
            continue
        self.pos[ref] = pos
        PL.ANCHORS[ref] = pos
        self.__dict__.pop("_bands", None)
        rep.append("%s %s -> (%.2f, %.2f) rot %g %s" % (ref, saved[ref][:2], pos[0], pos[1], pos[2], pos[3]))
    # (1b) each detector's 49.9 ohm and 10 nF straight off its RFIN pin, and its DECL/CRMS parts at their pins
    rep += _det_parts(self, put, (("U1404", "DREF_T", "DREF_IN", "R1426", "C1428"),))
    self.__dict__.pop("_bands", None)
    rep += _telemetry_rest(self, put)
    return rep


def _det_parts(self, put, dets):
    rep = []
    for det, t, inn, r49, c10 in dets:
        p1 = self.pad_xy(det, "1")
        ok1 = _near_two(self, c10, inn, p1, "B", reach=(0.9, 3.0))
        if ok1:
            c_t = self.pad_xy(c10, next(n for n in self.fp(c10)["pads"] if self.pin_net.get((c10, n), "").endswith(t)))
            ok2 = _near_two(self, r49, t, c_t, "B", reach=(0.9, 3.0))
        else:
            ok2 = False
        for r_ in (c10, r49):
            if r_ in self.pos and (ok1 and (r_ == c10 or ok2)):
                put.append(r_)
        rep.append("%s's %s/%s at its RFIN: %s" % (det, c10, r49, "placed" if ok1 and ok2 else "LEFT TO THE RULES"))
        # its DECL (4.02 ohm, then 100 nF down), CRMS (100 nF from DECL) and VIN- (10 k up) parts at their pins
        name = t.split("_")[0]
        def part_on(a, b):
            fa = next((k for k in self.nets if k.split("/")[-1] == a), None)
            for r_, n_ in self.nets.get(fa, []):
                if r_ != det and len(self.fp(r_)["pads"]) == 2 and any(
                        self.pin_net.get((r_, m), "").split("/")[-1] == b for m in self.fp(r_)["pads"]):
                    return r_
            return None
        for a, b, at_ in ((name + "_DECL", name + "_DECLR", (det, "4")), (name + "_CRMS", name + "_DECL", (det, "9")),
                          (name + "_VINM", "+3V3_RF", (det, "16")), (name + "_DECLR", "GND", None)):
            r_ = part_on(a, b)
            if r_ is None:
                continue
            if at_ is None:                               # the DECLR capacitor at the 4.02 ohm's far pad
                rr = part_on(name + "_DECL", name + "_DECLR")
                if rr is None or rr not in self.pos:
                    continue
                xy = self.pad_xy(rr, next(m for m in self.fp(rr)["pads"] if self.pin_net[(rr, m)].endswith(name + "_DECLR")))
            else:
                xy = self.pad_xy(*at_)
            self.pos.pop(r_, None)
            if _near_two(self, r_, a, xy, "B", reach=(0.9, 3.5), other=b):
                put.append(r_)
            else:
                rep.append("%s (%s) left to the rules" % (r_, a))
    return rep


def _telemetry_rest(self, put):
    PL = _pl()
    rep = []
    # (1c) the ADC's filters and divider at its pins; the follower's input capacitor at its pin; the spare inputs'
    # test pads beside the ADC; the FTUNE 10 k at the delay chip's node
    pins = [("C1441", "ADC_VTUNE", ("U1407", "15")), ("R1434", "ADC_VTUNE", ("U1407", "15")),
            ("C1443", "ADC_DECAP", ("U1407", "8")), ("R1553", "TELEM_5V_S", ("U1407", "3")),
            ("R1554", "TELEM_5V_S", ("U1407", "3")), ("C1439", "VT_IN", ("U1406", "3"))]
    for ref, net, (chip, pin) in pins:
        if ref not in self.comps:
            continue
        self.pos.pop(ref, None)
        if _near_two(self, ref, net, self.pad_xy(chip, pin), "B", reach=(0.9, 5.0), own_bands=True):
            put.append(ref)
        else:
            rep.append("%s not placed at %s.%s (left to the rules)" % (ref, chip, pin))
    for tp, pin in (("TP1401", "4"), ("TP1402", "5"), ("TP1403", "6")):
        if tp not in self.comps:
            continue
        old = self.pos.pop(tp)
        px, py = self.pad_xy("U1407", pin)
        pos = _search(self, tp, (px, py), (px - 6, py - 6, px + 6, py + 6), rots=(0,), side="B", step=0.25,
                      own_bands=True)
        if pos:
            self.pos[tp] = pos
            PL.ANCHORS[tp] = pos
            rep.append("%s (ADC spare) %s -> (%.2f, %.2f) B" % (tp, old[:2], pos[0], pos[1]))
        else:
            self.pos[tp] = old
    # FTUNE's 10 k at the delay chip's FTUNE node (the node's 10 k / 10 k divider): the long run is then the ADC's side
    if "R1435" in self.comps:
        ftnet = next(self.pin_net[("R1435", n)] for n in self.fp("R1435")["pads"]
                     if not self.pin_net[("R1435", n)].endswith("ADC_FTUNE"))
        node = [(r, n) for r, n in self.nets[ftnet] if r != "R1435" and r in self.pos]
        if node:
            r0, n0 = min(node, key=lambda k: (0 if k[0] == "U105" else 1))
            self.pos.pop("R1435", None)
            if _near_two(self, "R1435", ftnet.split("/")[-1], self.pad_xy(r0, n0), self.pos[r0][3], reach=(0.9, 4.0)):
                put.append("R1435")
                rep.append("R1435 at %s.%s's FTUNE node" % (r0, n0))
    self.__dict__.pop("_bands", None)
    return rep


def telemetry_u1405(self, put):
    """The 5 GHz detector after P26's capacitors stand: no spot near its tap is clear of every top chip's fan band, so
    the nearest free one to the tap, clear of the parts already placed (P26's included)."""
    PL = _pl()
    saved = self._rf_saved
    tap = self.pad_xy("R1429", [n for n in self.fp("R1429")["pads"] if self.pin_net.get(("R1429", n), "").endswith("DCLK_T")][0])
    pos = _search(self, "U1405", tap, (42.0, 63.0, 47.5, 74.0), b_bands=False)
    rep = []
    if pos is None:
        self.pos["U1405"] = saved["U1405"]
        rep.append("U1405: no free spot near its tap; left at %s" % (saved["U1405"][:2],))
    else:
        self.pos["U1405"] = pos
        PL.ANCHORS["U1405"] = pos
        rep.append("U1405 %s -> (%.2f, %.2f) rot %g %s, %.1f mm from its tap R1429" % (
            saved["U1405"][:2], pos[0], pos[1], pos[2], pos[3], math.hypot(pos[0] - tap[0], pos[1] - tap[1])))
    self.__dict__.pop("_bands", None)
    rep += _det_parts(self, put, (("U1405", "DCLK_T", "DCLK_IN", "R1430", "C1434"),))
    return rep


# --------------------------------------------------------------------------------------------- 2. P26
def _frame(self, chip, pin):
    """The pin's centre, its outward unit normal, its tangent, and its pad's half length along the normal."""
    px, py = self.pad_xy(chip, pin)
    nx, ny = self.side_normal(chip, pin)
    w, h = self.fp(chip)["pads"][pin][2:4]
    rot = self.pos[chip][2] % 180
    hw, hh = (w / 2, h / 2) if abs(rot) < 1 else (h / 2, w / 2)
    half = hw if nx else hh
    return (px, py), (nx, ny), (-ny, nx), half


def _planned_cu(self):
    """(RF corner helper, 2026-11-26) gen/revb_plan's copper as laid round the RF block (front ends, D feeds, clock legs,
    mux lines; as return_vias builds it), for the via checks below: planned_keep has the top tracks and the vias but not
    the In2 runs (U1401.8's first corner spot stood on Q2's In2 line)."""
    import revb_plan as RP
    pin = lambda r, n: self.pad_xy(r, n)
    chips = {r: self.pos[r][:2] for r in self.pos if r[:3] in ("FL7", "FL8", "U70", "U80")}
    cu = []
    try:
        for lane in (0, 1):
            parts, c, exit_ = RP.front_end(lane, chips)
            cu += c + RP.sampler_d(lane, exit_, pin("U%d10" % (7 + lane), "2"))
        cu += RP.clocks(pin)[1] + RP.mux_lines(pin)
    except KeyError:
        pass
    return cu


def _via_clear(self, q, net, cu, vias, gap=0.65):
    """Why a planned via of `net` cannot stand at q: another net's pad (either side) within VIA_R of its centre, another
    planned via nearer than `gap`, another net's planned track (any layer) within 0.385 mm of its edge; None if free."""
    why = _pads_near(self, q, VIA_R, net)
    if why:
        return why
    for v in vias:
        if math.hypot(q[0] - v[0], q[1] - v[1]) < gap:
            return "planned via (%.2f, %.2f)" % tuple(v)
    for c in cu:
        if c[1] == net:
            continue
        if c[0] == "via":
            if math.hypot(q[0] - c[2][0], q[1] - c[2][1]) < gap:
                return "planned %s via" % c[1]
        elif any(_seg_d(q, a, b) < 0.385 + c[4] / 2 for a, b in zip(c[3], c[3][1:])):
            return "planned %s track (L%d)" % (c[1], c[2])
    return None


def _corner_pin(self, chip, pin):
    """A pin at the end of its row (the next pin along the row is on the next side)."""
    p, n, t, half = _frame(self, chip, pin)
    for s in (1, -1):
        q = (p[0] + s * t[0] * 0.5, p[1] + s * t[1] * 0.5)
        if not any(math.hypot(q[0] - x, q[1] - y) < 0.1 for x, y in
                   (self.pad_xy(chip, k) for k in self.fp(chip)["pads"] if k != "EP")):
            return s
    return 0


def _corner_spots(self, chip, pin, p, n, t, half):
    """Via spots past a corner pin's row end: 0.45-0.6 mm along the row past the pin (0.5 first: U1401.8's 0.53 mm clear
    of Q2's In2 run), level with the pad; all within 0.85 mm of the pin's centre."""
    s = _corner_pin(self, chip, pin)
    out = []
    for along in (0.5, 0.55, 0.6, 0.45):
        for a_ in (0.0, 0.05, 0.1, -0.05, 0.15):
            out.append((round(p[0] + s * t[0] * along + n[0] * a_, 3), round(p[1] + s * t[1] * along + n[1] * a_, 3)))
    return out


def p26(self, put):
    PL = _pl()
    rep = []
    vias = _planned_vias(self)
    later = []
    cu = _planned_cu(self)
    # (RF corner helper, 2026-11-26) each pin the placement satisfies: its via (or, a bottom chip's own side, its 100 pF's
    # supply pad) and the capacitors' side, for gen/revb_plan.p26_copper (placement JSON "p26"): it lays copper only at
    # these pins (it had laid stubs and vias to the as-near-as-they-fit capacitors too, through U103's pins and paddle)
    self.p26_vias = {}
    for (chip, pin), caps in P26.PINS.items():
        if chip not in self.pos or any(c not in self.comps for c in caps):
            continue
        p, n, t, half = _frame(self, chip, pin)
        rail = self.pin_net[(chip, pin)].split("/")[-1]
        small = [c for c in caps if self.comps[c]["value"] in ("100pF", "100nF")]
        bulk = [c for c in caps if c not in small]
        for c in caps:
            self.pos.pop(c, None)
        top = self.pos[chip][3] == "F"
        done = None
        whys = []
        for c in small:
            self.snug.add(c)                          # (hand-placed: SNUG from their neighbours, as on the rows)
        if top:
            # the via 0.35 mm past the pin's tip (or 0.6, or a quarter pitch along the row), the 100 pF's supply pad
            # on it; the 100 nF beside it
            for ext, sh in [(e, h) for e in (0.35, 0.6, 0.85, 1.1, 1.35) for h in (0.0, 0.25, -0.25, 0.5, -0.5)]:
                V = (round(p[0] + n[0] * (half + ext) + t[0] * sh, 3), round(p[1] + n[1] * (half + ext) + t[1] * sh, 3))
                # (RF corner helper, 2026-11-26: the planned tracks on every layer too, _via_clear)
                vwhy = _via_clear(self, V, rail, cu, vias, gap=0.75)
                if vwhy:
                    whys.append("via (%.2f, %.2f): %s" % (V[0], V[1], vwhy))
                    continue
                if _p26_top(self, small, rail, V, n, t, whys, cu=cu, vias=vias, chip_=chip, p_=p):
                    done = V
                    break
            if not done and _corner_pin(self, chip, pin):
                # (RF corner helper, 2026-11-26) a row's last pin (U1401.8: Q2's legs run in the band below its tip, so
                # no via fits there): the via past the row's end, at the chip's corner, within 0.85 mm of the pin
                for V in _corner_spots(self, chip, pin, p, n, t, half):
                    vwhy = _via_clear(self, V, rail, cu, vias, gap=0.65)
                    if vwhy:
                        whys.append("corner via (%.2f, %.2f): %s" % (V[0], V[1], vwhy))
                        continue
                    if _p26_top(self, small, rail, V, n, t, whys, cu=cu, vias=vias, chip_=chip, p_=p):
                        done = V
                        break

        else:
            # a bottom chip: the capacitors beside the pin on its own side, the 100 pF nearest
            for d, sh in [(d_, h) for d_ in (0.95, 1.15, 1.35, 1.6) for h in (0.0, 0.5, -0.5, 1.0, -1.0)]:
                for s in (1, -1):
                    ra = (p[0] + n[0] * (half + d) + t[0] * sh, p[1] + n[1] * (half + d) + t[1] * sh)
                    opt = [(ra, (ra[0] + s * t[0] * 0.96, ra[1] + s * t[1] * 0.96)),
                           ((ra[0] + n[0], ra[1] + n[1]), (ra[0] + n[0] + s * t[0] * 0.96, ra[1] + n[1] + s * t[1] * 0.96))]
                    ok = True
                    for c, (r_, g_) in zip(small, opt):
                        if not _two(self, c, {rail: r_, "GND": g_}, "B"):
                            ok = False
                            PL._put_two(self, c, {rail: r_, "GND": g_}, "B")
                            whys.append("%s: %s" % (c, _why(self, c, self.pos[c], False)))
                            del self.pos[c]
                            break
                    if ok:
                        done = ra
                        break
                    for c in small:
                        self.pos.pop(c, None)
                if done:
                    break
            if not done:
                # (layout agent 3, 2026-11-26) no room beside the pin on its own side (U1403.12: its Q block C1423 and
                # FL3403's courtyard): directly beneath it on the top, on a shared via 0.35 mm or more past the pin's
                # tip (SIMULATION_PLAN.md 5's "same side, or directly beneath on a shared via"); gen/revb_plan.p26_copper
                # reads the capacitors' side from the placement
                # straight out past the tip, or along the row past its end (the chip's corner: U1403.12 is its north
                # row's last pin, whose way out is its Q block's)
                # (RF corner helper, 2026-11-26) and beside the pin's own pad at the row's end (a_ -0.15..0.2, 0.4 along:
                # U1403.12's corner between its pins 12 and 13, 0.43 mm from the pin, the one spot its Q block, R1417 and
                # the SM_Q leg leave).  It had failed on "U1403 fan band": gen/placement.blocked holds every top part out
                # of every chip's fan band, the bottom chip's own included; _p26_top(bottom_chip) checks the top chips'
                # bands and the corridors itself, and the ground vias p26_copper will put at the capacitors' pads
                for a_, sh in [(a0, h) for a0 in (half + 0.35, half + 0.6, half + 0.85, half + 1.1, 0.2, 0.0, -0.15)
                               for h in (0.0, 0.25, -0.25, 0.4, -0.4, 0.5, -0.5, 0.75, -0.75, 0.9, -0.9, 1.05, -1.05)]:
                    V = (round(p[0] + n[0] * a_ + t[0] * sh, 3), round(p[1] + n[1] * a_ + t[1] * sh, 3))
                    vwhy = _via_clear(self, V, rail, cu, vias, gap=0.75)
                    if vwhy:
                        whys.append("top via (%.2f, %.2f): %s" % (V[0], V[1], vwhy))
                        continue
                    if _p26_top(self, small, rail, V, n, t, whys, side="F", bottom_chip=chip, cu=cu, vias=vias, p_=p):
                        done = V
                        top = True                     # (for the via's keep-out below)
                        break
        if done:
            put.extend(small)
            self.p26_vias["%s.%s" % (chip, pin)] = [done[0], done[1], self.pos[small[0]][3], bool(top)]
            if top:
                vias.append(done)
                self.planned_keep.append((done[0] - 0.45, done[1] - 0.45, done[0] + 0.45, done[1] + 0.45, "FB"))
                # (RF corner helper) and the ground vias p26_copper will lay at the capacitors' ground pads (not inward)
                for g in _p26_gnd_vias(self, chip, small, done):
                    vias.append(g)
                    self.planned_keep.append((g[0] - 0.3, g[1] - 0.3, g[0] + 0.3, g[1] + 0.3, "FB"))
            d = max(math.hypot(*(a - b for a, b in zip(self.pad_xy(c, k), p))) for c in small
                    for k in self.fp(c)["pads"] if self.pin_net[(c, k)].endswith(rail))
            rep.append("%s.%s: %s on %s, the farthest supply pad %.2f mm from the pin's centre" % (
                chip, pin, "/".join(small), ("the top" if self.pos[small[0]][3] == "F" else "the bottom")
                + (" on a via" if top else ""), d))
        else:
            later.append((chip, pin, small, rail, p, whys))
        # the 1 uF: as near the pin as it fits, either side
        for c in bulk:
            ok = False
            for side in ("B", "F"):
                if _near_two(self, c, rail, p, side, reach=(1.5, 5.0), b_bands=False):
                    ok = True
                    break
            if ok:
                put.append(c)
                bx, by = self.pad_xy(c, next(k for k in self.fp(c)["pads"] if self.pin_net[(c, k)].endswith(rail)))
                rep.append("   %s (1 uF) %.1f mm from %s.%s, %s" % (c, math.hypot(bx - p[0], by - p[1]), chip, pin, self.pos[c][3]))
            else:
                rep.append("   %s (1 uF) left to the rules" % c)
    # no via spot or room at these pins: each capacitor as near as it fits on the bottom (the router joins it), after
    # every pin that does fit, not wherever the rules would hang it (they had them 3-9 mm off)
    for chip, pin, small, rail, p, whys in later:
        near = []
        for c in small:
            if _near_two(self, c, rail, p, "B", reach=(0.75, 4.0), b_bands=False):
                put.append(c)
                near.append(c)
        rep.append("%s.%s: %s NOT within 1 mm (%s placed as near as they fit): %s" % (
            chip, pin, "/".join(small), "/".join(near) or "none", "; ".join(whys[:4])))
    return rep


def _p26_gnd_vias(self, chip, small, V):
    """The ground vias gen/revb_plan.p26_copper lays for these capacitors (standing at via V): none when they stand
    inward under a top chip (their grounds go to its paddle's vias on B.Cu), else one at the 100 pF's ground pad and one
    at the 100 nF's unless the two ground pads are within 1.3 mm (then a tie)."""
    gnd = lambda c: self.pad_xy(c, next(k for k in self.fp(c)["pads"] if self.pin_net[(c, k)].endswith("GND")))
    g0, g1 = gnd(small[0]), gnd(small[1])
    if self.pos[chip][3] == "F":
        ep = self.pad_xy(chip, "EP")
        if math.hypot(ep[0] - g0[0], ep[1] - g0[1]) < math.hypot(ep[0] - V[0], ep[1] - V[1]):
            return []
    return [g0] if math.hypot(g0[0] - g1[0], g0[1] - g1[1]) < 1.3 else [g0, g1]


def _p26_top(self, small, rail, V, n, t, whys, side="B", bottom_chip=None, cu=(), vias=(), chip_=None, p_=None):
    """The two capacitors on `side` (the bottom for a top chip) at via V: inward (grounds under the chip), outward, or
    along the row.  (RF corner helper, 2026-11-26) Each arrangement's ground vias (p26_copper's) must be free too; on the
    top over a bottom chip (bottom_chip), the parts are judged without the bottom chip's fan band (blocked() applies
    every chip's band to top parts) but against the top chips' bands and the RF corridors other than the banks' top
    keep-out (U1403 stands under channel B's BANK_KEEP west margin, x 48.4-52.2, where no row part stands; the router
    closes it after the planned copper, which these ties are); and the 100 nF may stand on either side of the 100 pF
    across the row (V - n: U1403.12's corner)."""
    PL = _pl()
    opts = []
    for sg in (1, -1):
        opts.append([(V, (V[0] - n[0] * 0.96, V[1] - n[1] * 0.96)),
                     ((V[0] + sg * t[0], V[1] + sg * t[1]), (V[0] + sg * t[0] - n[0] * 0.96, V[1] + sg * t[1] - n[1] * 0.96))])
    for sg in (1, -1):
        opts.append([(V, (V[0] + n[0] * 0.96, V[1] + n[1] * 0.96)),
                     ((V[0] + sg * t[0], V[1] + sg * t[1]), (V[0] + sg * t[0] + n[0] * 0.96, V[1] + sg * t[1] + n[1] * 0.96))])
    for sg in (1, -1):
        for sn in (1, -1):
            opts.append([(V, (V[0] + sg * t[0] * 0.96, V[1] + sg * t[1] * 0.96)),
                         ((V[0] + sn * n[0], V[1] + sn * n[1]),
                          (V[0] + sn * n[0] + sg * t[0] * 0.96, V[1] + sn * n[1] + sg * t[1] * 0.96))])
    if p_:                   # (RF corner helper) an arrangement whose 100 nF stands over 1.3 mm from the pin after the rest
        opts.sort(key=lambda o: math.hypot(o[1][0][0] - p_[0], o[1][0][1] - p_[1]) > 1.3)
    for opt in opts:
        ok = True
        for c, (ra, ga) in zip(small, opt):
            if bottom_chip:
                self.chain_parts.add(c)            # (blocked() skips the fan bands and corridors: checked below)
            try:
                placed = _two(self, c, {rail: ra, "GND": ga}, side)
                if placed and bottom_chip:
                    b = self.bbox(c)
                    hit = next((cref + " fan band" for cref, band in self.bands()
                                if self.pos.get(cref, (0, 0, 0, "B"))[3] == "F" and PL.hit(b, band)), None) or \
                        next(("RF corridor" for kb in PL.CORRIDORS if kb not in PL.BANK_KEEP and PL.hit(b, kb)), None)
                    if hit:
                        whys.append("%s: %s" % (c, hit))
                        del self.pos[c]
                        placed = False
            finally:
                if bottom_chip:
                    self.chain_parts.discard(c)
            if not placed:
                ok = False
                if not (whys and whys[-1].startswith(c + ": ") and whys[-1].endswith(("fan band", "RF corridor"))):
                    try:
                        PL._put_two(self, c, {rail: ra, "GND": ga}, side)
                        whys.append("%s: %s" % (c, _why(self, c, self.pos[c], False)))
                        del self.pos[c]
                    except SystemExit:
                        pass
                break
        if ok:
            chip = bottom_chip or chip_
            gw = None
            if chip:
                for g in _p26_gnd_vias(self, chip, small, V):
                    gw = _via_clear(self, g, "GND", cu, list(vias) + [V], gap=0.65)
                    if gw:
                        whys.append("ground via (%.2f, %.2f): %s" % (g[0], g[1], gw))
                        break
            if not gw:
                return True
        for c in small:
            self.pos.pop(c, None)
    return False


# --------------------------------------------------------------------------------------------- 3, 4, 5
def rails_tps(self, put):
    """The rails' test pads beside their rails (the parent's list: TP1412 +2V5_SMP, TP1414 +3V3_PLL, TP1416 +2V8_GNSS)."""
    PL = _pl()
    rep = []
    for tp, net in (("TP1412", "+2V5_SMP"), ("TP1414", "+3V3_PLL"), ("TP1416", "+2V8_GNSS")):
        if tp not in self.comps:
            continue
        old = self.pos.pop(tp)
        full = next((k for k in self.nets if k.split("/")[-1] == net), None)
        # the rail's pads in the zone or the cold end, nearest the regulator's output first
        pads = [(r, n) for r, n in self.nets.get(full, []) if r in self.pos and r != tp and self.pos[r][1] > 12.0]
        best = None
        # the regulator's end first (the cold end, y 13-26: its output capacitors), then the rest nearest the cold end
        for r, n in sorted(pads, key=lambda k: (0 if 12.0 < self.pad_xy(*k)[1] < 26.0 else 1, self.pad_xy(*k)[1])):
            xy = self.pad_xy(r, n)
            for side in ("B", "F"):
                pos = _search(self, tp, xy, (xy[0] - 4.0, xy[1] - 4.0, xy[0] + 4.0, xy[1] + 4.0), rots=(0,), side=side,
                              step=0.5, b_bands=True)
                if pos:
                    d = math.hypot(pos[0] - xy[0], pos[1] - xy[1])
                    if best is None or d < best[0]:
                        best = (d, pos, r)
            if best and best[0] < 2.5:
                break
        if best:
            self.pos[tp] = best[1]
            PL.ANCHORS[tp] = best[1]
            rep.append("%s (%s) %s -> (%.2f, %.2f) %s, %.1f mm from %s" % (tp, net, old[:2], best[1][0], best[1][1],
                                                                          best[1][3], best[0], best[2]))
        else:
            self.pos[tp] = old
            rep.append("%s (%s): no spot near its rail; left" % (tp, net))
    return rep


def shunts(self, put):
    """P25: each precision LDO's 50 mohm shunt beside the regulator's OUT pins (ISNS_* a short, wide hop)."""
    rep = []
    for sh, ldo in (("R494", "U404"), ("R495", "U405"), ("R179", "U106"), ("R496", "U406")):
        if sh not in self.comps or ldo not in self.pos:
            continue
        isns = next(self.pin_net[(sh, n)] for n in self.fp(sh)["pads"] if "ISNS" in self.pin_net[(sh, n)])
        outs = [n for n in self.fp(ldo)["pads"] if self.pin_net.get((ldo, n)) == isns]
        if not outs:
            continue
        old = self.pos.pop(sh, None)
        xs = [self.pad_xy(ldo, n) for n in outs]
        xy = (sum(p[0] for p in xs) / len(xs), sum(p[1] for p in xs) / len(xs))
        if _near_two(self, sh, isns.split("/")[-1], xy, "F", reach=(1.2, 4.5), b_bands=False):
            put.append(sh)
            rep.append("%s (%s) %s -> (%.2f, %.2f) beside %s's OUT" % (sh, isns.split("/")[-1], old[:2] if old else "(rules)",
                                                                      self.pos[sh][0], self.pos[sh][1], ldo))
        else:
            if old:
                self.pos[sh] = old
            rep.append("%s: no spot beside %s; left to the rules" % (sh, ldo))
    return rep


def shadow(self, put):
    """R517, R423, R515, R542 (top) off U105's and U107's footprints (bottom): a pad over a bottom QFN has no via spot,
    and the QFN's pins none under it."""
    PL = _pl()
    rep = []
    boxes = [self.bbox(u) for u in ("U105", "U107") if u in self.pos]
    grown = [(b[0] - 0.4, b[1] - 0.4, b[2] + 0.4, b[3] + 0.4) for b in boxes]
    # the rules' parts keep off it on top too (gen/placement.blocked reads planned_keep for every part not by hand)
    for g in grown:
        self.planned_keep.append(g + ("F",))
    for r in ("R517", "R423", "R515", "R542"):
        if r not in self.pos:
            continue
        if not any(PL.hit(self.bbox(r), g) for g in grown):
            continue
        old = self.pos.pop(r)
        n0 = sorted(self.fp(r)["pads"])[0]
        net0 = self.pin_net[(r, n0)].split("/")[-1]
        # its first net's other pads: stand next to the nearest one, off the shadow
        target = old[:2]
        placed = False
        rr_ = 0.5
        while rr_ <= 5.0 and not placed:
            k = max(8, int(2 * math.pi * rr_ / 0.3))
            for i in range(k):
                a = 2 * math.pi * i / k
                x, y = target[0] + rr_ * math.cos(a), target[1] + rr_ * math.sin(a)
                for rot in (0, 90):
                    pos = PL.at(round(x, 2), round(y, 2), rot, "F")
                    self.pos[r] = pos
                    if any(PL.hit(self.bbox(r), g) for g in grown) or _why(self, r, pos, False) is not None or \
                            not _via_room(self, r):
                        del self.pos[r]
                        continue
                    placed = True
                    break
                if placed:
                    break
            rr_ += 0.25
        if not placed:
            # (layout agent 3, 2026-11-26) none near its old spot (R515, Q502's base resistor): beside its nets' other
            # pads instead (the transistor's base first: a base resistor belongs at the base), either side
            others = [(rr, k) for k in sorted(self.fp(r)["pads"], reverse=True)
                      for rr, k in self.nets[self.pin_net[(r, k)]] if rr != r and rr in self.pos]
            for rr, k in others:
                tx, ty = self.pad_xy(rr, k)
                for side in (self.pos[rr][3], "F" if self.pos[rr][3] == "B" else "B"):
                    rr_ = 0.9
                    while rr_ <= 3.0 and not placed:
                        kk = max(8, int(2 * math.pi * rr_ / 0.3))
                        for i in range(kk):
                            a_ = 2 * math.pi * i / kk
                            for rot in (0, 90):
                                pos = PL.at(round(tx + rr_ * math.cos(a_), 2), round(ty + rr_ * math.sin(a_), 2), rot, side)
                                self.pos[r] = pos
                                if any(PL.hit(self.bbox(r), g) for g in grown) or _why(self, r, pos, False) is not None or \
                                        not _via_room(self, r):
                                    del self.pos[r]
                                    continue
                                placed = True
                                break
                            if placed:
                                break
                        rr_ += 0.25
                    if placed:
                        break
                if placed:
                    break
        if placed:
            put.append(r)
            rep.append("%s %s -> (%.2f, %.2f), off U105/U107's shadow" % (r, old[:2], self.pos[r][0], self.pos[r][1]))
        else:
            self.pos[r] = old
            rep.append("%s: no spot off the shadow within 4 mm; left" % r)
    return rep


def rework(self):
    put = []
    rep = []
    # the RX muxes' planned lines (gen/revb_plan.mux_lines) are not in revb_parts' keep-outs: their vias too, so no part
    # hangs on one (U1405's DECL resistor had stood on G1_MQ's via)
    import revb_plan as RP
    try:
        for c in RP.mux_lines(lambda r, n: self.pad_xy(r, n)):
            if c[0] == "via":
                x, y = c[2]
                self.planned_keep.append((x - 0.3, y - 0.3, x + 0.3, y + 0.3, "FB"))
    except KeyError:
        pass
    # (RF corner helper, 2026-11-26) sampler 1's planned clock legs (C823/C824 into U810's CLK pins) and the squarer's
    # input via kept clear of parts
    try:
        self.planned_keep += RP.keepouts(None, RP.g1_clock_legs(lambda r, n: self.pad_xy(r, n)) +
                                         RP.ref_sqin_via(lambda r, n: self.pad_xy(r, n)))
    except KeyError:
        pass
    rep += telemetry(self, put)
    rep += p26(self, put)
    rep += telemetry_u1405(self, put)
    rep += rails_tps(self, put)
    rep += shunts(self, put)
    rep += shadow(self, put)
    for ref in put:
        self.chain_parts.add(ref)
        self.snug.add(ref)
    for line in rep:
        self.report.append("RF rework: " + line)
    self.report.append("RF rework (gen/place_rf.py): %d parts placed by hand" % len(put))


# --------------------------------------------------------------------------------------------- 6. return vias
# (RF corner helper, 2026-11-26) and the squarer's input via (revb_plan.ref_sqin_via): the reference sine, no clock edge
FAST_SKIP = ("Net-(U103-VREF)", "G0_VT", "G1_VT", "REF_SQIN")


def _seg_d(p, a, b):
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 < 1e-12 else max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / L2))
    return math.hypot(p[0] - ax - t * dx, p[1] - ay - t * dy)


def return_vias(self):
    """S3's rule (SIMULATION_PLAN.md 5 (f), the coordinator 2026-11-26): every fast signal via has a ground via within
    1.0 mm.  For each planned via of a clock leg, a sampler's D or a GNSS crossing (gen/revb_plan) with no planned
    ground via that near, a ground via 0.75-1.0 mm off it where no other net's pad (either side) comes within 0.385 mm,
    no planned track within 0.385 mm of its edge, no other planned via within 0.75 mm, and not under a chip.  Run once
    every part stands (gen/placement.plan, after resolve()); the list goes into the placement's JSON
    ("return_vias") and gen/revb_plan.u104_supply lays them with the rest of the planned copper."""
    import revb_plan as RP
    pin = lambda r, n: self.pad_xy(r, n)
    cu = []
    chips = {r: self.pos[r][:2] for r in self.pos if r[:3] in ("FL7", "FL8", "U70", "U80")}
    try:
        for lane in (0, 1):
            parts, c, exit_ = RP.front_end(lane, chips)
            cu += c + RP.sampler_d(lane, exit_, pin("U%d10" % (7 + lane), "2"))
        # (RF corner helper, 2026-11-26) P26's copper as this placement stands it (its own record, not the JSON's, which
        # is another placement's while this one runs), and sampler 1's clock legs
        cu += RP.clocks(pin)[1] + RP.mux_lines(pin) + RP.p26_copper(pin, getattr(self, "p26_vias", None)) + \
            RP.g1_clock_legs(pin) + RP.ref_sqin_via(pin)
    except KeyError as e:
        self.report.append("RF rework: return vias skipped (%s)" % e)
        self.rf_return = []
        return
    vias = [(c[1], c[2]) for c in cu if c[0] == "via"]
    tracks = [(c[1], c[3], c[4]) for c in cu if c[0] == "track"]
    gnd = [q for n, q in vias if n == "GND"]
    chip_boxes = [self.bbox(r) for r, pos in self.pos.items() if r[0] == "U" and len(self.fp(r)["pads"]) >= 6]
    out, miss = [], []
    for net, v in vias:
        if net == "GND" or net.startswith("+") or net in FAST_SKIP:
            continue
        if any(math.hypot(v[0] - q[0], v[1] - q[1]) <= 1.0 for q in gnd):
            continue
        best = None
        # (layout agent 3, 2026-11-26: down to 0.65 mm centre to centre, the 0.45 mm via pads' 0.2 mm gap, where 0.75 mm
        # left CLK_FO2_N and CLK_S0_P without one; 36 directions)
        # (RF corner helper, 2026-11-26: 0.95 at most, not 1.0: a spot at 1.0 rounded to 0.01 mm came out 1.005 off)
        for r in (0.8, 0.9, 0.95, 0.75, 0.7, 0.65):
            for k in range(36):
                a = 2 * math.pi * k / 36
                q = (round(v[0] + r * math.cos(a), 2), round(v[1] + r * math.sin(a), 2))
                if any(math.hypot(q[0] - w[1][0], q[1] - w[1][1]) < 0.65 for w in vias if w[1] != v) or \
                        math.hypot(q[0] - v[0], q[1] - v[1]) < 0.64:
                    continue
                if any(_seg_d(q, a_, b_) < 0.385 + w / 2 for n_, pts, w in tracks if n_ != "GND"
                       for a_, b_ in zip(pts, pts[1:])):
                    continue
                if any(b[0] < q[0] < b[2] and b[1] < q[1] < b[3] for b in chip_boxes):
                    continue
                if _pads_near(self, q, 0.385, "GND"):
                    continue
                best = q
                break
            if best:
                break
        if best:
            out.append((net, best[0], best[1]))
            gnd.append(best)
            vias.append(("GND", best))
        else:
            miss.append("%s (%.2f, %.2f)" % (net, v[0], v[1]))
    self.rf_return = out
    self.report.append("RF rework: %d return vias planned beside fast vias; none found for %s" % (
        len(out), ", ".join(miss) or "none"))
