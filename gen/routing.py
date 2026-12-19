import os
"""Copper on the board, inside KiCad's Python: fixed copper (zones, tracks
and vias given as coordinates), ground fan-out vias, and the grid router for
everything else.  Called by gen/board.py through gen/routes.py.

Every pad, track, via and zone is an *item*: its cells on the routing grid
and the obstacle it stamps for other nets.  A net is complete when its items
form one group, where items join if they share a cell on a common layer, and
every via or through-hole pad of GND joins the others through In1, the
unbroken ground plane; a via of a supply net inside its In2 pour joins the pour.
Routing a net joins its groups one at a time, the smallest first, with A* from
that group to all the others; a piece that cannot be joined is set aside and the
rest go on.  What the router laid can be taken back out (rip-up: rip(), restore())
and the nets that walled a search in can be named (walls()), for gen/routes.repair().

Board millimetres throughout (board.P / board.B convert).  The routing grid's
layers: 0 = F.Cu, 1 = In2.Cu, 2 = B.Cu, 3 = In3.Cu; In1.Cu and In4.Cu are the ground planes (DroneChirp-ECP5).
(GPiBridge's routing.py, with OWLternating Current's rip-up and widening.)
"""
import math
from array import array
import pcbnew
import router as R
import stamps                       # (layout agent 4, 2026-11-26) postage stamps of a failed search: DRONECHIRP_STAMPS=<dir>
import coarse as CM                 # (Layout agent 11's long-nets helper) the long searches' map: DRONECHIRP_LONG_MAP

# (Layout agent 10, 2026-11-27, P31) gen/stack.py's router layers: 8 layers F, In2, B, In5, In4; 6 layers F, In2, B, In3
import stack as ST
LAYERS = list(ST.pcb_layers(ST.ROUTER))
LIDX = {L: i for i, L in enumerate(LAYERS)}
VIA = (0.45, 0.25)                 # pad, drill: JLCPCB's standard 4-layer via
HOLE_MERGE = os.environ.get("DRONECHIRP_HOLE_MERGE", "1") == "1"   # (layout agent 8: Router.lay)
SMALL_VIA = tuple(float(v) for v in __import__("os").environ.get("DRONECHIRP_SVIA", "0.3,0.15").split(","))   # (DRONECHIRP_SVIA) the rules' minimum (gen/project.LIMITS), the BGA's and the fan-outs' (router "svia")
TAB_MIN = 0.75                     # a chip's ground pad this wide or more is a paddle or tab (vias inside it)
# Planes: a via or through-hole pad of the net, inside the polygon (board
# mm; None = everywhere), is joined through that plane.  GND is In1.Cu, solid;
# routes.py adds the In2 supply pours (their real outlines, inset by a margin).
PLANES = {"GND": None}
PLANE_MARGIN = 0.6                 # a via this far inside a pour's outline is on it
# rev B: a net may have several pours (+3V3: the cold end and the centre column), each a list of polygons; a via joins
# the pour it stands in, and two pours of one net are separate pieces until the router joins them
# DroneChirp-ECP5: PLANE_GROUP[net] numbers the polygons of PLANES[net] (parallel list): polygons with one number are one
# pour (the rectangles of a pour with holes cut in it, gen/routes.dig_pours), and a via standing in several pours (an
# In2 pour and an In3 pour of one net) joins them all
PLANE_GROUP = {}


class Holed(list):
    """A pour's outline (a list of points, as every polygon here) with holes cut in it (.holes, lists of points): a via
    or a cell in a hole is not in the pour (DroneChirp-ECP5: the eMMC's In3 escape's end in the +3V3 pour)."""
    def __init__(self, pts, holes=(), margin=PLANE_MARGIN):
        list.__init__(self, pts)
        self.holes = [list(h) for h in holes]
        self.margin = margin


def plane_polys(net):
    """The net's pour polygons as a list (None for a plane everywhere, [] for none)."""
    poly = PLANES.get(net, False)
    if poly is False:
        return []
    if poly is None:
        return None
    return poly if poly and isinstance(poly[0][0], (list, tuple)) else [poly]


def ring_bars(fp, B):
    """A shield can's land ring (Harwin S03 on S0911 clips, gen/footprints): its custom pad as the four bars it is,
    (x0, y0, x1, y1) in board mm.  Its bounding box would be the can's whole inside, and every chain part in it would
    be walled in by ground (the first rev B routes: every GNSS chain net failed in 0 steps)."""
    if not str(fp.GetFPID().GetLibItemName()).startswith("Harwin_S03"):
        return None
    cx, cy = B(fp.GetPosition())
    hw, hh, t = 7.5, 5.0, 0.3
    return [(cx - hw - t, cy - hh - t, cx + hw + t, cy - hh + t), (cx - hw - t, cy + hh - t, cx + hw + t, cy + hh + t),
            (cx - hw - t, cy - hh - t, cx - hw + t, cy + hh + t), (cx + hw - t, cy - hh - t, cx + hw + t, cy + hh + t)]


class Item:
    """cells: {layer: grid cells its copper covers}, for joining items;
    inner: where a routed track may end on it (a pad's cells far enough
    inside that a track ending there crosses the pad's edge at full width;
    any cell of a track, via or zone); obj, seg: a track's or via's pcbnew
    object and (layer, start, end, width) / ("via", x, y, drill); pour: a zone's pour number (plane_group)."""
    __slots__ = ("net", "cells", "stamp", "plane", "what", "inner", "obj", "seg", "routed", "shape", "pour")

    def __init__(self, net, cells, stamp, plane, what, inner=None):
        self.net, self.cells, self.stamp, self.plane, self.what = net, cells, stamp, plane, what
        self.inner = inner if inner is not None else cells
        self.obj = self.seg = None
        self.routed = False                       # laid by the router (rip-up may take it back)
        self.shape = None                         # its copper (router.covers): None for a pour, whose fill backs off
        self.pour = None


class Router:
    def __init__(self, board, P, B, w, h, x0=0.0, y0=0.0):
        self.board, self.P, self.B = board, P, B
        self.g = R.Grid(w, h, x0=x0, y0=y0)          # DroneChirp-ECP5: the grid starts at the board's top edge, y -80
        self.items = []
        self.by_net = {}
        self.nets = {}
        for name, ni in board.GetNetsByName().items():
            if str(name):
                self.nets[str(name)] = ni
        self.failed = []
        self.region = {}                          # net -> (class, cells) of a walled-in search
        self.n_tracks = self.n_vias = 0
        # DroneChirp-ECP5: nets whose class asks more than the grid's clearance (Power_VIN, 0.2 mm for the drone's 26 V;
        # gen/project.py): their copper stamps that clearance, and their own searches run a class wider by the difference
        # (set before load_pads, so their pads stamp it too)
        self.net_clear = {}
        self.net_no = {}                          # net -> its number in the grid's pour map (router.Grid.zone)
        self.via_kind = {}                        # net -> "svia": its routed vias 0.3/0.15 mm (SMALL_VIA), else VIA

    def nid(self, net):
        if net not in self.net_no:
            self.net_no[net] = len(self.net_no) + 1
        return self.net_no[net]

    def extra(self, net):
        """How much wider than its track a net's search must be (its class clearance over the grid's)."""
        return max(0.0, self.net_clear.get(net, R.CLEAR) - R.CLEAR)

    def cls_for(self, net, width):
        return R.width_class(width + 2 * self.extra(net))

    # ---- items ----------------------------------------------------------------
    def _item(self, net, shape, layers, plane=False, clear=R.CLEAR, what="", inner=None):
        clear = max(clear, self.net_clear.get(net, 0.0))
        c0 = self.g.shape_cells(shape, 0.0)
        cells = {L: set(c0) for L in layers}
        stamp = self.g.obstacle(shape, layers, clear)
        self.g.add(stamp)
        it = Item(net, cells, stamp, plane, what, {L: set(inner) for L in layers} if inner is not None else None)
        it.shape = shape
        self.items.append(it)
        self.by_net.setdefault(net, []).append(len(self.items) - 1)
        return it

    def lift(self, net):
        for i in self.by_net.get(net, []):
            self.g.sub(self.items[i].stamp)

    def lift_near(self, net, x, y, r):
        """Lift the net's items whose copper comes within r of (x, y); returns them, for drop_ids()."""
        out = []
        for i in self.by_net.get(net, []):
            it = self.items[i]
            if not it.stamp:
                continue
            b = self._bbox(it)
            if b is None or (b[0] - r <= x <= b[2] + r and b[1] - r <= y <= b[3] + r):
                self.g.sub(it.stamp)
                out.append(i)
        return out

    def drop_ids(self, ids):
        for i in ids:
            self.g.add(self.items[i].stamp)

    @staticmethod
    def _bbox(it):
        sh = it.shape
        if not sh:
            return None
        if sh[0] == "disc":
            return (sh[1] - sh[3], sh[2] - sh[3], sh[1] + sh[3], sh[2] + sh[3])
        if sh[0] == "seg":
            return (min(sh[1], sh[3]) - sh[5], min(sh[2], sh[4]) - sh[5], max(sh[1], sh[3]) + sh[5], max(sh[2], sh[4]) + sh[5])
        r = math.hypot(sh[3], sh[4])
        return (sh[1] - r, sh[2] - r, sh[1] + r, sh[2] + r)

    def drop(self, net):
        for i in self.by_net.get(net, []):
            self.g.add(self.items[i].stamp)

    @staticmethod
    def pad_shape(pad, B):
        """("disc", x, y, r), ("seg", x0, y0, x1, y1, r) for an oval (the
        segment between its end circles' centres), or ("rect", x, y, hw, hh,
        angle) for the rest (a rounded rectangle's corners count as square)."""
        x, y = B(pad.GetPosition())
        sz = pad.GetSize(pcbnew.F_Cu)
        w, h = pcbnew.ToMM(sz.x), pcbnew.ToMM(sz.y)
        kind = pad.GetShape(pcbnew.F_Cu)
        ang = -pad.GetOrientationDegrees()
        if kind == pcbnew.PAD_SHAPE_CIRCLE or (kind == pcbnew.PAD_SHAPE_OVAL and abs(w - h) < 1e-6):
            return ("disc", x, y, w / 2)
        if kind == pcbnew.PAD_SHAPE_CUSTOM:        # the SOT-89's tab: its anchor is not its outline
            bb = pad.GetBoundingBox()
            x0, y0 = B(pcbnew.VECTOR2I(bb.GetX(), bb.GetY()))
            x1, y1 = B(pcbnew.VECTOR2I(bb.GetRight(), bb.GetBottom()))
            return ("rect", (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2, (y1 - y0) / 2, 0.0)
        if kind == pcbnew.PAD_SHAPE_OVAL:
            # the long axis in the pad's frame, turned onto the board (the
            # inverse of the turn shape_cells applies to a rect)
            ca, sa = math.cos(math.radians(ang)), math.sin(math.radians(ang))
            if h > w:
                L = (h - w) / 2
                dx, dy = -L * sa, L * ca
            else:
                L = (w - h) / 2
                dx, dy = L * ca, L * sa
            return ("seg", x - dx, y - dy, x + dx, y + dy, min(w, h) / 2)
        return ("rect", x, y, w / 2, h / 2, ang)

    @staticmethod
    def pad_layers(pad):
        if pad.GetAttribute() == pcbnew.PAD_ATTRIB_PTH:
            return list(ST.ALL)
        return [LIDX[l] for l in LAYERS if pad.IsOnLayer(l)]

    def load_pads(self):
        """Every pad becomes an item; drills (plated or not) forbid vias nearby; a footprint's
        rule areas (the U.FL's "no tracks under me") are keep-outs; its own copper graphics (the
        coupler's lines) are obstacles; an exposed pad (1.5 mm or more) is remembered for ep_vias()."""
        self.eps = []
        self.ep_refs = set()
        self.ep_shape = {}
        self.tabs = []                                 # a chip's smaller ground paddle or tab: vias inside it (tab_vias)
        n_rules = 0
        for fp in self.board.GetFootprints():
            for it in fp.GraphicalItems():
                if it.GetClass() == "PCB_SHAPE" and it.GetLayer() in LIDX and it.GetShape() == pcbnew.SHAPE_T_SEGMENT:
                    a, b = self.B(it.GetStart()), self.B(it.GetEnd())
                    w = pcbnew.ToMM(it.GetWidth())
                    shape = ("seg", a[0], a[1], b[0], b[1], w / 2)
                    # a coupler's line is the net of the pad it ends in (a foreign name walled the
                    # coupled and isolated ports in: Response 9)
                    for net, p0, p1 in copper_split(fp, a, b, self.B):
                        self._item(net, ("seg", p0[0], p0[1], p1[0], p1[1], w / 2), [LIDX[it.GetLayer()]], what="copper")
                    self._novia_shape(shape, VIA[0] / 2 + R.CLEAR)
            for z in fp.Zones():
                n_rules += 1
                if not z.GetIsRuleArea():
                    continue
                bb = z.GetBoundingBox()
                x0, y0 = self.B(pcbnew.VECTOR2I(bb.GetX(), bb.GetY()))
                x1, y1 = self.B(pcbnew.VECTOR2I(bb.GetRight(), bb.GetBottom()))
                layers = [LIDX[l] for l in LAYERS if z.IsOnLayer(l)]
                m = VIA[0] / 2 + 0.2                   # a via centred just outside the area still overlaps it
                # tracks: the area as drawn (grown, a U.FL's area covered its own centre pad and
                # walled it in); vias: grown by their radius
                if z.GetDoNotAllowTracks() and layers:
                    self.keepout(x0 - 0.15, y0 - 0.15, x1 + 0.15, y1 + 0.15, layers, via=False)   # a track's half width and a little
                if z.GetDoNotAllowVias():
                    self.keepout(x0 - m, y0 - m, x1 + m, y1 + m, [], via=True)
            bars = ring_bars(fp, self.B)
            # (ECP5 layout agent 12, rails helper) an exposed pad drawn as one big pad and smaller copper pads of the
            # same net inside it (Texas DSC0010J, the TPS7A94s: twelve more "EP" pads within its 1.65 x 2.4 mm): the
            # smaller ones are the paddle too, so they must not ban vias in it (they did: no via in any TPS7A94's
            # paddle, rules_check ep_vias)
            big_eps = [p for p in fp.Pads() if p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD and p.GetNetname() == "GND"
                       and min(pcbnew.ToMM(p.GetSize(pcbnew.F_Cu).x), pcbnew.ToMM(p.GetSize(pcbnew.F_Cu).y)) >= 1.5]

            def in_big_ep(pad):
                if not big_eps or pad.GetNetname() != "GND" or pad.GetAttribute() != pcbnew.PAD_ATTRIB_SMD:
                    return False
                bb = pad.GetBoundingBox()
                corners = [pcbnew.VECTOR2I(bb.GetX() + 1, bb.GetY() + 1), pcbnew.VECTOR2I(bb.GetRight() - 1, bb.GetY() + 1),
                           pcbnew.VECTOR2I(bb.GetX() + 1, bb.GetBottom() - 1),
                           pcbnew.VECTOR2I(bb.GetRight() - 1, bb.GetBottom() - 1)]
                return any(e is not pad and e.GetLayerSet().Contains(pad.GetLayer()) and all(e.HitTest(c) for c in corners)
                           for e in big_eps)
            for pad in fp.Pads():
                if bars is not None:
                    # the can's ring: four bars of ground; vias may stand inside the can, not on the ring
                    for (x0, y0, x1, y1) in bars:
                        sh = ("rect", (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2, (y1 - y0) / 2, 0.0)
                        self._item(pad.GetNetname() or "GND", sh, [0], what="%s.%s" % (fp.GetReference(), pad.GetNumber()),
                                   inner=self._inner_cells(sh))
                        self._novia_shape(sh, VIA[0] / 2 + R.CLEAR)
                    continue
                shape = self.pad_shape(pad, self.B)
                x, y = shape[1], shape[2]
                att = pad.GetAttribute()
                if att in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH):
                    d = pcbnew.ToMM(pad.GetDrillSize().x)
                    # no via drill within 0.25 mm of this drill (hole to hole), any net
                    self._novia(x, y, d / 2 + VIA[1] / 2 + 0.25)
                if att == pcbnew.PAD_ATTRIB_NPTH:
                    bb = pad.GetBoundingBox()
                    x0, y0 = self.B(pcbnew.VECTOR2I(bb.GetX(), bb.GetY()))
                    x1, y1 = self.B(pcbnew.VECTOR2I(bb.GetRight(), bb.GetBottom()))
                    self._item("<npth>", ("rect", (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2, (y1 - y0) / 2, 0.0), list(ST.ALL), clear=0.3, what="npth")
                    self._novia_shape(("rect", (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2, (y1 - y0) / 2, 0.0), 0.5)
                    continue
                layers = self.pad_layers(pad)
                if not layers:
                    continue
                net = pad.GetNetname() or "<nc:%s.%s>" % (fp.GetReference(), pad.GetNumber())
                self._item(net, shape, layers, plane=(att == pcbnew.PAD_ATTRIB_PTH),
                           what="%s.%s" % (fp.GetReference(), pad.GetNumber()), inner=self._inner_cells(shape))
                sz = pad.GetSize(pcbnew.F_Cu)
                if att == pcbnew.PAD_ATTRIB_SMD and shape[0] == "rect" and min(pcbnew.ToMM(sz.x), pcbnew.ToMM(sz.y)) >= 1.5 and net == "GND":
                    self.eps.append((net, shape, fp.GetReference()))       # an exposed pad: vias go INSIDE it
                    self.ep_refs.add(fp.GetReference())
                    self.ep_shape[fp.GetReference()] = shape
                    continue
                if in_big_ep(pad):
                    continue                               # a piece of an exposed pad (above): vias may stand in it
                # a chip's ground paddle or tab under 1.5 mm (the SKY65404's 1.3 x 0.8, the SOT-89's tab:
                # a custom pad, judged by its outline): vias inside it too, where they fit (the design
                # review: the LNA's paddle had none and the gain blocks' tabs none)
                if (att == pcbnew.PAD_ATTRIB_SMD and net == "GND" and fp.GetReference().startswith("U") and shape[0] == "rect"
                        and min(shape[3], shape[4]) * 2 >= TAB_MIN):
                    self.tabs.append((pad, shape, fp.GetReference()))
                    continue
                # no vias inside any other pad (SMD or through hole), nor touching it
                self._novia_shape(shape, VIA[0] / 2 + R.CLEAR)
        self.n_tab_vias = self.tab_vias()          # first, before any fence or fan-out via can stand in a tab
        print("copper: %d footprint rule areas, %d exposed pads, %d vias in %d smaller paddles and tabs"
              % (n_rules, len(self.eps), self.n_tab_vias, len(self.tabs)), flush=True)

    def ep_vias(self, pitch=0.8, inset=0.45, four=False, keep=()):
        """A grid of ground vias inside every exposed pad (CLAUDE_PCB.md section 5: many vias in an
        RF chip's paddle; they also join the paddle to the plane, so the chip's ground pins can be
        tied to it with short tracks instead of a via in front of each, which walled its
        neighbours in).  At 0.8 mm a 2.6 mm paddle takes 3 x 3, the ADL5380's and ADL5375's
        datasheet pattern (1.0 mm gave 2 x 2: the design review); then the smaller paddles and
        tabs (tab_vias, made with the pads).  Returns the number made."""
        n = 0
        for net, shape, ref in self.eps:
            _, cx, cy, hw, hh, ang = shape
            nx = max(1, int((2 * hw - 2 * inset) / pitch) + 1)
            ny = max(1, int((2 * hh - 2 * inset) / pitch) + 1)
            px = py = pitch
            if four and nx * ny < 4 and ref not in keep:
                # (Layout agent 11's long-nets helper; the coordinator's rule, 2026-12-01: at least four ground vias
                # under every exposed pad that can take them) the fewest of 2 x 2, 1 x 4, 2 x 3 that fit, at the widest
                # pitch from 0.8 down to 0.55 mm that keeps the 0.45 mm vias 0.05 mm inside the pad (0.55: 0.30 mm
                # between holes, over the rules' 0.25).  `keep`: chips left as they are (U201, U301: one centre via)
                best = None
                for p_ in (0.8, 0.75, 0.7, 0.65, 0.6, 0.55):
                    for ax, ay in ((2, 2), (1, 4), (4, 1), (2, 3), (3, 2)):
                        if (ax - 1) * p_ + VIA[0] + 0.1 <= 2 * hw + 1e-9 and (ay - 1) * p_ + VIA[0] + 0.1 <= 2 * hh + 1e-9:
                            best = (ax, ay, p_)
                            break
                    if best:
                        break
                if best:
                    nx, ny, px = best
                    py = px
            # (ECP5 layout agent 12, rails helper) the grid in the pad's own frame, turned onto the board as the router
            # turns a rect (shape_cells: a pad turned 90 degrees had its grid laid along the wrong axis), and a point
            # whose cell is banned tried again up to 0.15 mm off in the pad's frame, keeping the via 0.05 mm inside it
            ca, sa = math.cos(math.radians(ang)), math.sin(math.radians(ang))
            got = 0
            for i in range(nx):
                for j in range(ny):
                    ux = -(nx - 1) * px / 2 + i * px
                    uy = -(ny - 1) * py / 2 + j * py
                    for ex, ey in ((0, 0), (0.1, 0), (-0.1, 0), (0, 0.1), (0, -0.1), (0.15, 0.15), (-0.15, 0.15),
                                   (0.15, -0.15), (-0.15, -0.15)):
                        vx, vy = ux + ex, uy + ey
                        if abs(vx) + VIA[0] / 2 + 0.05 > hw + 1e-9 or abs(vy) + VIA[0] / 2 + 0.05 > hh + 1e-9:
                            continue
                        x, y = cx + vx * ca - vy * sa, cy + vx * sa + vy * ca
                        if self.g.novia[self.g.k(x, y)]:
                            continue
                        self.via(net, x, y)
                        n += 1
                        got += 1
                        break
            if got < min(nx * ny, 4 if (four and ref not in keep) else 1):
                print("   EP VIAS SHORT %s: %d of %d in its %.2f x %.2f mm paddle" % (ref, got, nx * ny, 2 * hw, 2 * hh),
                      flush=True)
        return n

    def tab_vias(self, spacing=0.75, margin=0.05):
        """Vias inside each smaller ground paddle or tab: as many along each axis as fit `spacing`
        apart (0.5 mm of drill to drill at the least), each wholly inside the pad's copper (its
        outline tested, so the SOT-89's tab takes them and its narrow lead does not)."""
        n = 0
        r = VIA[0] / 2 + margin
        for pad, shape, ref in self.tabs:
            _, cx, cy, hw, hh, ang = shape
            # (ECP5 layout agent 12, rails helper) the offsets are in the pad's frame: turned onto the board as the
            # router turns a rect (a tab turned 90 degrees, the HD3SS3212s' 1 x 3 mm paddles, had them across its short
            # axis, every one outside the pad: no via in any of the four), the other turn tried if that misses; and
            # where an end via meets a pin's via ban, the row drawn in (to 75 %, never under 0.6 mm apart)
            ca, sa = math.cos(math.radians(ang)), math.sin(math.radians(ang))
            best = None
            for f in (1.0, 0.9, 0.8, 0.75):
                pos, fits = [], True
                for half in (hw, hh):
                    span = max(0.0, 2 * (half - r))
                    k = 1 + int(span / spacing + 1e-9)
                    sp = span * f
                    if k > 1 and sp / (k - 1) < 0.6 - 1e-9:
                        fits = False
                    pos.append([0.0] if k == 1 else [-sp / 2 + i * sp / (k - 1) for i in range(k)])
                if not fits:
                    break
                pts = []
                for dx in pos[0]:
                    for dy in pos[1]:
                        for sgn in (1, -1):
                            x, y = cx + dx * ca - dy * sa * sgn, cy + dx * sa * sgn + dy * ca
                            ring = [(x, y)] + [(x + r * math.cos(a), y + r * math.sin(a)) for a in [i * math.pi / 4 for i in range(8)]]
                            if all(pad.HitTest(self.P(px, py)) for px, py in ring):
                                break
                        else:
                            continue
                        if not self.g.novia[self.g.k(x, y)]:
                            pts.append((x, y))
                if best is None or len(pts) > len(best[0]):
                    best = (pts, pos)
                if len(pts) == len(pos[0]) * len(pos[1]):
                    break
            pts, pos = best
            got = 0
            for x, y in pts:
                if self.g.novia[self.g.k(x, y)]:
                    continue
                self.via("GND", x, y)
                n += 1
                got += 1
            if got < min(4, len(pos[0]) * len(pos[1])):
                print("   TAB VIAS SHORT %s.%s: %d of %d in its %.2f x %.2f mm pad" % (
                    ref, pad.GetNumber(), got, len(pos[0]) * len(pos[1]), 2 * hw, 2 * hh), flush=True)
            self._novia_shape(shape, VIA[0] / 2 + R.CLEAR)     # then no other via in it, nor touching it
        return n

    def _inner_cells(self, shape, m=0.075):
        """A pad's cells at least m inside its edge (half a 0.15 mm track), so
        a track ending there never meets the pad at a corner only (KiCad's
        connection-width check); a pad too small for that offers its centre."""
        if shape[0] == "disc":
            _, x, y, rad = shape
            cells = self.g._disc(x, y, rad - m) if rad > m else []
            cx, cy = x, y
        elif shape[0] == "seg":
            _, x0, y0, x1, y1, hw = shape
            cells = self.g.shape_cells(("seg", x0, y0, x1, y1, max(hw - m, 0.0)), 1e-4)
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        else:
            _, cx, cy, hw, hh, ang = shape
            cells = self.g.shape_cells(("rect", cx, cy, max(hw - m, 0.0), max(hh - m, 0.0), ang), 1e-4)
        return set(cells) or {self.g.k(cx, cy)}

    def _novia(self, x, y, r):
        for k in self.g._disc(x, y, r):
            self.g.novia[k] = 1

    def _novia_shape(self, shape, r):
        for k in self.g.shape_cells(shape, r):
            self.g.novia[k] = 1

    def keepout(self, x0, y0, x1, y1, layers, via=True):
        self.g.keepout(x0, y0, x1, y1, layers, via)

    # ---- adding copper ----------------------------------------------------------
    def track(self, net, L, a, b, width, stamp=True):
        t = pcbnew.PCB_TRACK(self.board)
        t.SetStart(self.P(*a)); t.SetEnd(self.P(*b))
        t.SetWidth(pcbnew.FromMM(width)); t.SetLayer(LAYERS[L])
        t.SetNet(self.nets[net])
        self.board.Add(t)
        self.n_tracks += 1
        if stamp:
            it = self._item(net, ("seg", a[0], a[1], b[0], b[1], width / 2), [L], what="track")
            it.obj, it.seg = t, (L, a, b, width)
        return t

    def polyline(self, net, L, pts, width):
        for a, b in zip(pts, pts[1:]):
            if math.hypot(b[0] - a[0], b[1] - a[1]) > 1e-6:
                self.track(net, L, a, b, width)

    def via(self, net, x, y, size=VIA):
        if os.environ.get("DEBUG_VIA"):
            qx, qy = map(float, os.environ["DEBUG_VIA"].split(","))
            if abs(x - qx) < 0.5 and abs(y - qy) < 0.5:
                import traceback
                print("DEBUG_VIA %s at (%.2f, %.2f):" % (net, x, y), " <- ".join("%s:%d" % (f.name, f.lineno) for f in traceback.extract_stack()[-6:-1]))
        v = pcbnew.PCB_VIA(self.board)
        v.SetPosition(self.P(x, y))
        v.SetWidth(pcbnew.FromMM(size[0])); v.SetDrill(pcbnew.FromMM(size[1]))
        v.SetViaType(pcbnew.VIATYPE_THROUGH)
        # no pad on an inner layer the via does not connect on: the ground plane
        # then comes 0.2 mm from the drill instead of from a pad, and two vias
        # that touch on a layer they do not use make no narrow copper there
        v.Padstack().SetUnconnectedLayerMode(pcbnew.UNCONNECTED_LAYER_MODE_REMOVE_EXCEPT_START_AND_END)
        v.SetNet(self.nets[net])
        self.board.Add(v)
        self.n_vias += 1
        it = self._item(net, ("disc", x, y, size[0] / 2), list(ST.ALL), plane=True, what="via")
        it.obj, it.seg = v, ("via", x, y, size[1])
        self._novia(x, y, size[1] / 2 + VIA[1] / 2 + 0.25)
        if getattr(self, "_vcount", None) is not None:
            for k in self.g._disc(x, y, size[1] / 2 + VIA[1] / 2 + 0.25):
                self._vcount[k] += 1
        return v

    def void(self, layer, pts, name=None):
        """A rule area on `layer` where no copper fill is laid (tracks, vias and pads stay allowed): the RF
        launches' antipads and the ground relief under RF pads (gen/routes.rf_voids)."""
        z = pcbnew.ZONE(self.board)
        z.SetLayer(layer)
        z.SetIsRuleArea(True)
        for setter, val in (("SetDoNotAllowZoneFills", True), ("SetDoNotAllowCopperPour", True)):
            if hasattr(z, setter):
                getattr(z, setter)(val)
                break
        for setter in ("SetDoNotAllowVias", "SetDoNotAllowTracks", "SetDoNotAllowPads", "SetDoNotAllowFootprints"):
            if hasattr(z, setter):
                getattr(z, setter)(False)
        if name:
            z.SetZoneName(name)
        ol = z.Outline()
        ol.NewOutline()
        for x, y in pts:
            ol.Append(self.P(x, y))
        self.board.Add(z)
        return z

    def zone(self, net, layer, pts, priority=0, clearance=0.15, min_width=0.15, connect="thermal",
             name=None, item=True, spoke=0.25, gap=0.2, block_vias=True, pour=None):
        """A copper pour.  With item=True its outline's inside is also a
        routing item: other nets keep clear of it on its layer, its own net may
        join it.  block_vias=False lets other nets' vias pass through it (the
        fill backs off round them), which a supply pour on an inner layer must
        allow or nothing can change layer under it."""
        z = pcbnew.ZONE(self.board)
        z.SetLayer(layer)
        z.SetNet(self.nets[net])
        z.SetAssignedPriority(priority)
        z.SetLocalClearance(pcbnew.FromMM(clearance))
        z.SetMinThickness(pcbnew.FromMM(min_width))
        z.SetPadConnection({"thermal": pcbnew.ZONE_CONNECTION_THERMAL,
                            "solid": pcbnew.ZONE_CONNECTION_FULL}[connect])
        z.SetThermalReliefGap(pcbnew.FromMM(gap))
        z.SetThermalReliefSpokeWidth(pcbnew.FromMM(spoke))
        if name:
            z.SetZoneName(name)
        ol = z.Outline()
        ol.NewOutline()
        for x, y in pts:
            ol.Append(self.P(x, y))
        # (Holed: the holes cut in the pour; zone_holes, when set, the ones the KiCad zone itself has: the bridges' voids
        # are the router's holes only, gen/routes._clip_voids)
        for h in getattr(pts, "zone_holes", getattr(pts, "holes", None)) or []:
            hi = ol.NewHole()
            for x, y in h:
                v = self.P(x, y)
                ol.Append(v.x, v.y, -1, hi)
        self.board.Add(z)
        if item and layer in LIDX:
            self._poly_item(net, LIDX[layer], pts, block_vias, pour)
        return z

    def _poly_item(self, net, L, pts, block_vias=True, pour=None):
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        i0, j0 = self.g.cell(min(xs), min(ys))
        i1, j1 = self.g.cell(max(xs), max(ys))
        inside = []
        for j in range(max(0, j0), min(self.g.ny - 1, j1) + 1):
            for i in range(max(0, i0), min(self.g.nx - 1, i1) + 1):
                if point_in_poly(*self.g.pos(j * self.g.nx + i), pts):
                    inside.append(j * self.g.nx + i)
        stamp = {}
        inset = set(inside)
        # the pour's cells in the grid's owner map (router.Grid.zone), not its class grids: tracks of other nets keep
        # out, its own net goes in; only a pour that bars vias stamps the via class as before
        zl, me, clash = self.g.zone[L], self.nid(net), 0
        for k in inside:
            if zl[k] and zl[k] != me:
                clash += 1
            zl[k] = me
        if clash:
            print("   routing: the %s pour on %s overlaps another net's pour (%d cells)" % (net, R.LAYERS[L], clash))
        for c in R.CLS:
            if c != "via" or not block_vias:
                continue
            r = R.CLEAR + R.CLASSES[c]
            n = int(math.ceil(r / R.PITCH))
            grown = set()
            # only the border cells need growing
            for k in inside:
                i, j = k % self.g.nx, k // self.g.nx
                if all(((j + dj) * self.g.nx + i + di) in inset for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1))):
                    grown.add(k)
                    continue
                for di in range(-n, n + 1):
                    for dj in range(-n, n + 1):
                        if (di * di + dj * dj) * R.PITCH * R.PITCH <= r * r:
                            ii, jj = i + di, j + dj
                            if 0 <= ii < self.g.nx and 0 <= jj < self.g.ny:
                                grown.add(jj * self.g.nx + ii)
            stamp[(L, c)] = list(grown)
        self.g.add(stamp)
        # a track joining the pour ends at least 0.3 mm inside its outline (one that ended on the
        # edge met fill that had backed off from a neighbour and stayed unconnected)
        nx = self.g.nx
        deep = {k for k in inset if all(k + d in inset for d in (3, -3, 3 * nx, -3 * nx))}
        it = Item(net, {L: inset}, stamp, False, "zone", inner={L: deep or inset})
        it.pour = pour                            # (the pour's number, as on_planes gives a via in it)
        self.items.append(it)
        self.by_net.setdefault(net, []).append(len(self.items) - 1)

    # ---- connectivity ---------------------------------------------------------
    def on_plane(self, net, it):
        """Is this via or through-hole pad on the net's plane (GND: everywhere; a supply:
        at least PLANE_MARGIN inside its pour's outline)?  Returns the pour's number (1, 2, ...: truthy), or False."""
        p = self.on_planes(net, it)
        return p[0] if p else False

    def on_planes(self, net, it):
        """Every pour of the net this via or through-hole pad stands in: [number, ...] (GND's plane: [1])."""
        polys = plane_polys(net)
        if not it.plane or polys == []:
            return []
        if polys is None:
            return [1]
        cells = next(iter(it.cells.values()), None)
        if not cells:
            return []
        x, y = self.g.pos(next(iter(cells)))
        grp = PLANE_GROUP.get(net) or list(range(len(polys)))
        # (a pour may set its own margin: the islands under the FPGA's core, whose ring balls are 0.35 mm inside them)
        return sorted({grp[i] + 1 for i, poly in enumerate(polys)
                       if inside_margin(x, y, poly, getattr(poly, "margin", PLANE_MARGIN))})

    def groups(self, net):
        ids = [i for i in self.by_net.get(net, []) if self.items[i].what != "dead"]
        parent = {i: i for i in ids}

        def find(a):
            while parent[a] != a:
                parent[a] = parent[parent[a]]
                a = parent[a]
            return a

        def union(a, b):
            ra, rb = find(a), find(b)
            if ra != rb:
                parent[ra] = rb

        owner = {}
        first_plane = {}
        zones = []
        for i in ids:
            it = self.items[i]
            # a via in its pours, and a zone item in its own: the rectangles of one pour are one piece (dig_pours)
            for pl in ([it.pour] if it.pour is not None else self.planes_of(net, i)):
                if pl not in first_plane:
                    first_plane[pl] = i
                else:
                    union(i, first_plane[pl])
            if it.what == "zone":
                zones.append(i)                   # (tested by membership below, not put in the owner map)
                continue
            for L, cells in it.cells.items():
                for k in cells:
                    o = owner.get((L, k))
                    if o is None:
                        owner[(L, k)] = i
                    else:
                        union(i, o)
        # DroneChirp-ECP5: a zone joins whatever has a cell in it on its layer.  Its cells went into the owner map before,
        # and the In3 +3V3 pour alone is some 600,000 of them, on every call (the fan-out's test of each pad, each join)
        for zi in zones:
            for L, zc in self.items[zi].cells.items():
                for i in ids:
                    if i == zi:
                        continue
                    c = self.items[i].cells.get(L)
                    if c and not zc.isdisjoint(c):
                        union(zi, i)
        out = {}
        for i in ids:
            out.setdefault(find(i), []).append(i)
        return list(out.values())

    def planes_of(self, net, i):
        """on_planes(), remembered per item (a via does not move; supply_pours clears it when the pours are set)."""
        c = self.__dict__.setdefault("_onpl", {})
        if i not in c:
            c[i] = self.on_planes(net, self.items[i])
        return c[i]

    def _owners(self, ids):
        """The owner map of these items' cells, zones left out (their cells are tested by membership: _zone_touch)."""
        owner, zones = {}, []
        for i in ids:
            it = self.items[i]
            if it.what == "zone":
                zones.append(it)
                continue
            for L, cells in it.cells.items():
                for k in cells:
                    owner.setdefault((L, k), set()).add(i)
        return owner, zones

    @staticmethod
    def _zone_touch(zones, L, cells):
        return any(L in z.cells and not z.cells[L].isdisjoint(cells) for z in zones)

    def cells_of(self, ids, layers=None, inner=False):
        s = set()
        for i in ids:
            for L, cells in (self.items[i].inner if inner else self.items[i].cells).items():
                if layers is None or L in layers:
                    for k in cells:
                        s.add((L, k))
        return s

    def unrouted(self, net):
        return len(self.groups(net)) - 1

    # ---- routing --------------------------------------------------------------
    def own_via_guard(self, net):
        """No new via of `net` within a hole's spacing of one it has (the rules' 0.25 mm hole to hole): the net's own
        copper is lifted while it is routed, so a second join could drop its via a cell from the first's (two +5V and
        two HEAT3_I vias 0.0-0.03 mm apart, hole to hole, 2026-11-24).  Sets the grid's via ban there and returns what
        to put back (restore_novia)."""
        saved = []
        for i in self.by_net.get(net, []):
            it = self.items[i]
            if it.what != "via" or not it.seg:
                continue
            _, x, y, drill = it.seg
            for k in self.g._disc(x, y, drill + 0.25 + 0.05):
                saved.append((k, self.g.novia[k]))
                self.g.novia[k] = 1
        # (layout agent 6, 2026-11-26) a per-net via ban the caller sets (gen/routes.fast_via_cells: the fast nets' vias
        # 1.39 mm from the other nets' In2 lines, for their full antipads)
        hook = self.__dict__.get("via_ban_of")
        if hook is not None:
            nv = self.g.novia
            for k in hook(net):
                if not nv[k]:
                    saved.append((k, 0))
                    nv[k] = 1
        # P29 (layout agent 7, 2026-11-26, from the pod): a net's own keep-out zones (gen/routes.gnss_keepouts: the fast
        # lines kept off the GNSS inputs and jacks), set for its own searches only; entries (array, cell, old value)
        z = self.__dict__.get("zone_keep", {}).get(net)
        if z:
            nv = self.g.novia
            keep_by_layer, novia_cells = z
            for L, cells in keep_by_layer.items():
                arr = self.g.keep[L]
                for k in cells:
                    if not arr[k]:
                        saved.append((arr, k, 0))
                        arr[k] = 1
            for k in novia_cells:
                if not nv[k]:
                    saved.append((k, 0))
                    nv[k] = 1
        return saved

    def restore_novia(self, saved):
        nv = self.g.novia
        for e in reversed(saved):
            if len(e) == 3:
                e[0][e[1]] = e[2]
            else:
                nv[e[0]] = e[1]

    def fit_cells(self, ids, layers, cls):
        """The cells of these items a track of class `cls` may start or end on.  A cell where another net's clearance
        for that class reaches is one only if the track's end there lies wholly inside the item's own copper
        (router.covers): it adds no copper there.  (2026-11-24: the search had entered any cell of its goal, so
        HEAT4_SET's 0.2 mm line ended on the end of its own 0.15 mm stub, 0.12 mm from SWDIO's via; a pour's cells
        never qualify, its fill backing off.)  A pad smaller than a 0.15 mm line's end keeps its centre for the
        thinnest classes.  Call with the net lifted."""
        thin = R.CLASSES[cls] <= R.CLASSES["thin"] + 1e-9
        out = set()
        for i in ids:
            it = self.items[i]
            for L, cells in it.inner.items():
                if layers is None or L in layers:
                    tiny = thin and len(cells) == 1 and "." in it.what
                    out.update((L, k) for k in R.fit(self.g, L, cells, it.shape, cls, tiny))
        return out

    def route_net(self, net, width, layers=ST.ALL, layer_cost=None, via_cost=R.VIA_COST,
                  max_pop=1500000, allow_via=True, bbox_margin=None, hug=None, corridor=None):
        """Join the net's pieces, the smallest to the rest each time.  A piece that cannot
        be joined is set aside (the others may still reach it) and the rest go on: one
        blocked pad does not leave the whole net unrouted.  True if it ends in one piece.
        hug: grid states where a step is cheap (router.HUG; a pair's second leg, routes.pair_hug)."""
        cls = self.cls_for(net, width)
        tries = 0
        stuck = set()                                 # items of pieces that failed as a start
        shut = set()                                  # items of pieces whose own search was walled in
        ok = True
        while True:
            groups = self.groups(net)
            if len(groups) < 2:
                return ok
            groups.sort(key=lambda g: len(self.cells_of(g)))
            free = [g for g in groups if not stuck.intersection(g)]
            if not free:
                return False
            src = free[0]
            others = [i for g in groups if g is not src for i in g]
            if all(i in shut for i in others):
                # every other piece is shut in a pocket of its own: no search from here can reach one (2026-11-24: each
                # such try had run to its full budget, 1.5 million steps, some 15 s, in the first pass and the repair)
                return False
            if not self.cells_of(src, layers, inner=True) or not self.cells_of(others, layers, inner=True):
                self.failed.append((net, "no cells on the allowed layers"))
                return False
            self.lift(net)
            try:
                starts = self.fit_cells(src, layers, cls)
                goals = self.fit_cells(others, layers, cls)
                path = None
                if starts and goals:
                    bbox = None
                    if bbox_margin is not None:
                        pts = [self.g.pos(k) for _, k in list(starts) + list(goals)]
                        m = bbox_margin
                        bbox = self.g.box(min(p[0] for p in pts) - m, min(p[1] for p in pts) - m,
                                          max(p[0] for p in pts) + m, max(p[1] for p in pts) + m)
                    guard = self.own_via_guard(net)
                    try:
                        # (Layout agent 11's long-nets helper) a join over DRONECHIRP_LONG_MAP mm is searched with
                        # gen/coarse.py's map as its estimate; DRONECHIRP_MAP_RESCUE: so is one out of its budget
                        vk = self.via_kind.get(net, "via")
                        # (pod agent 24, 2026-12-18, E10) gen/walled.py's negotiated nets: the others' copper a cost
                        soft = self.soft.args(net, cls, vk) if getattr(self, "soft", None) is not None else None
                        mapped = None
                        if CM.LONG_MM > 0 and corridor is None and hug is None and \
                                CM.apart(starts, goals, self.g.nx) >= CM.LONG_MM:
                            mapped = "long"
                        while True:
                            hm = None
                            if mapped:
                                hm = CM.map(self.g, starts, goals, cls, layers=layers, layer_cost=layer_cost,
                                            via_cost=via_cost, own=self.nid(net), via_cls=vk, allow_via=allow_via)
                                if CM.VERBOSE:
                                    print("   MAP %s (%s): %d nodes, cost %s%s, %.1f s" % (
                                        net.split("/")[-1], mapped, hm.nodes, "%.0f" % hm.cost if hm.cost is not None
                                        else "-", ", shut" if hm.shut else "", hm.secs), flush=True)
                                if hm.shut:
                                    # no way at all on these layers for this class: the fine search would only spend
                                    # its budget (or find the same in a small pocket: that one is cheap, and its
                                    # cells are what the repair reads, so it still runs, bounded)
                                    path = self.g.route(starts, goals, cls, layers=layers, allow_via=allow_via,
                                                        max_pop=min(max_pop, R.REGION), bbox=bbox, via_cost=via_cost,
                                                        layer_cost=layer_cost, own=self.nid(net), via_cls=vk,
                                                        via_extra=self.__dict__.get("via_extra", {}).get(net),
                                                        soft=soft)
                                    if path is None and not self.g.last_why.startswith("walled"):
                                        self.g.last_why = "walled in (the map: no way for a %s line)" % cls
                                        self.g.last_region = []
                                    break
                            path = self.g.route(starts, goals, cls, layers=layers, allow_via=allow_via, max_pop=max_pop,
                                                bbox=None if hm is not None else bbox, via_cost=via_cost,
                                                layer_cost=layer_cost, own=self.nid(net),
                                                via_cls=vk, hug=hug, corridor=corridor, hmap=hm,
                                                via_extra=self.__dict__.get("via_extra", {}).get(net), soft=soft)
                            if CM.VERBOSE and hm is not None:
                                print("   MAP %s: fine search %s, %d steps" % (net.split("/")[-1], "found" if path else
                                      self.g.last_why, self.g.last_pops), flush=True)
                            if path is None and not mapped and CM.RESCUE and corridor is None and hug is None \
                                    and self.g.last_why.startswith("search budget"):
                                mapped = "rescue"
                                continue
                            break
                    finally:
                        self.restore_novia(guard)
            finally:
                self.drop(net)
            if not starts or not goals:
                what = ",".join(sorted(self.items[i].what for i in src if self.items[i].what not in ("track", "via")))
                self.failed.append((net, "from %s: no cell a %s line may %s on, clear of the other nets" % (
                    what or "a track", cls, "start" if not starts else "end")))
                if stamps.ON:
                    stamps.capture(self, net, cls, src, starts or set(), goals or set(), layers,
                                   "no cell to %s" % ("start" if not starts else "end"))
                stuck.update(src)
                ok = False
                continue
            if path is None:
                if self.g.last_region:
                    self.region[net] = (cls, self.g.last_region)
                what = ",".join(sorted(self.items[i].what for i in src if self.items[i].what not in ("track", "via")))
                self.failed.append((net, "from %s: %s" % (what or "a track", getattr(self.g, "last_why", "?"))))
                if stamps.ON:
                    stamps.capture(self, net, cls, src, starts, goals, layers, getattr(self.g, "last_why", "?"))
                stuck.update(src)
                if getattr(self.g, "last_why", "").startswith("walled"):
                    shut.update(src)
                ok = False
                continue
            self.lay(net, path, width)
            tries += 1
            if tries > 200:
                self.failed.append((net, "too many pieces"))
                return False

    def pad_points(self, group):
        """{(ref, pad): (x, y)} for the pads among a piece's items (a piece of only tracks has none)"""
        out = {}
        for i in group:
            w = self.items[i].what
            if "." in w and w not in ("track", "via"):
                ref, num = w.rsplit(".", 1)
                xy = self.pads.xy.get((ref, num)) if getattr(self, "pads", None) else None
                if xy is not None:
                    out[(ref, num)] = xy
        return out

    def route_between(self, net, ga, gb, width, layers=ST.ALL, layer_cost=None, allow_via=True,
                      max_pop=100000, margin=2.0):
        """Join two given pieces of a net, searching only round them (margin mm): one short
        connection, without the rest of the net's pull.  True if laid; a failure is not recorded."""
        cls = self.cls_for(net, width)
        self.lift(net)
        try:
            starts = self.fit_cells(ga, layers, cls)
            goals = self.fit_cells(gb, layers, cls)
            path = None
            if starts and goals:
                pts = [self.g.pos(k) for _, k in list(starts) + list(goals)]
                bbox = self.g.box(min(p[0] for p in pts) - margin, min(p[1] for p in pts) - margin,
                                  max(p[0] for p in pts) + margin, max(p[1] for p in pts) + margin)
                guard = self.own_via_guard(net)
                try:
                    vk = self.via_kind.get(net, "via")
                    path = self.g.route(starts, goals, cls, layers=layers, allow_via=allow_via, max_pop=max_pop,
                                        bbox=bbox, via_cost=R.VIA_COST, layer_cost=layer_cost, own=self.nid(net),
                                        via_cls=vk, via_extra=self.__dict__.get("via_extra", {}).get(net),
                                        soft=self.soft.args(net, cls, vk) if getattr(self, "soft", None) is not None
                                        else None)
                finally:
                    self.restore_novia(guard)
        finally:
            self.drop(net)
        if path is None:
            return False
        self.lay(net, path, width)
        return True

    def lay(self, net, path, width):
        merged = self._merge_close_vias(net, path, width) if HOLE_MERGE else None
        if merged is not None:
            n0 = len(self.items)
            for it in merged:
                if it[0] == "seg":
                    self.track(net, it[1], (it[2], it[3]), (it[4], it[5]), it[6])
                else:
                    self.via(net, it[1], it[2], size=SMALL_VIA if self.via_kind.get(net) == "svia" else VIA)
            for it in self.items[n0:]:
                it.routed = True
            self._soft_path(net, path, width, n0)
            return
        segs, vias = R.simplify(path, self.g.nx, self.g.x0, self.g.y0)
        n0 = len(self.items)
        for (L, x0, y0, x1, y1) in segs:
            self.track(net, L, (x0, y0), (x1, y1), width)
        for (x, y) in vias:
            self.via(net, x, y, size=SMALL_VIA if self.via_kind.get(net) == "svia" else VIA)
        for it in self.items[n0:]:
            it.routed = True
        self._soft_path(net, path, width, n0)

    def _soft_path(self, net, path, width, n0):
        """(pod agent 24, 2026-12-18, E10; the pod's Router.lay hook) a negotiated net's path as laid, for
        gen/walled.Soft.conflicts: (class, via class, cells, its first item, the item after its last)."""
        if getattr(self, "soft", None) is not None and net in self.soft.nets:
            self.soft.paths[net].append((self.cls_for(net, width), self.via_kind.get(net, "via"), list(path), n0,
                                         len(self.items)))

    def _merge_close_vias(self, net, path, width):
        """(layout agent 8, 2026-11-27) Two layer changes of one path closer than the hole-to-hole rule (0.25 mm between
        drills: 0.505 mm centre to centre for the 0.45/0.25 via) become one via: the short run between them goes onto the
        layer after (or before) as a straight neck at the widest class that is free there, down from the path's own.
        The search keeps no memory of its last via, so a power hop came out F -> In2 -> B with its vias 0.2 mm apart
        (p30g/p30h: +3V3_RF at board (67.0, 119.9), drills overlapping), F and B being too full there for its width.
        Returns [("seg", L, x0, y0, x1, y1, w) | ("via", x, y)] in path order; a pair it cannot merge is left and named
        ("HOLE PAIR LEFT")."""
        g, nx = self.g, self.g.nx
        P = R.PITCH
        items, L_at = [], []
        pts = [(L, g.x0 + (k % nx) * P, g.y0 + (k // nx) * P) for L, k in path]
        segs, vias = R.simplify(path, nx, g.x0, g.y0)
        # the same walk as router.simplify, keeping the order
        i = 0
        while i < len(pts) - 1:
            L, x, y = pts[i]
            if pts[i + 1][0] != L:
                items.append(("via", x, y, L, pts[i + 1][0]))
                i += 1
                continue
            dx, dy = round((pts[i + 1][1] - x) / P), round((pts[i + 1][2] - y) / P)
            j = i + 1
            while j + 1 < len(pts) and pts[j + 1][0] == L and \
                    (round((pts[j + 1][1] - pts[j][1]) / P), round((pts[j + 1][2] - pts[j][2]) / P)) == (dx, dy):
                j += 1
            items.append(("seg", L, x, y, pts[j][1], pts[j][2], width))
            i = j
        size = SMALL_VIA if self.via_kind.get(net) == "svia" else VIA
        need = size[1] + 0.25 + 0.005
        vi = [n for n, it in enumerate(items) if it[0] == "via"]
        close = [(p_, q_) for p_, q_ in zip(vi, vi[1:])
                 if math.hypot(items[p_][1] - items[q_][1], items[p_][2] - items[q_][2]) < need]
        if not close:
            return None
        own = self.nid(net)
        c0 = self.cls_for(net, width)
        classes = [c for c in R.CLS if c not in ("via", "svia", "pair") and R.CLASSES[c] <= R.CLASSES[c0] + 1e-9]
        classes.sort(key=lambda c: -R.CLASSES[c])
        self.lift(net)
        try:
            drop = set()
            add = {}
            for p_, q_ in close:
                if p_ in drop or q_ in drop:
                    continue
                (_, xa, ya, L0, _), (_, xb, yb, _, L2) = items[p_], items[q_]
                n_ = max(1, int(math.ceil(math.hypot(xb - xa, yb - ya) / (P / 2))))
                line = [(xa + (xb - xa) * t / n_, ya + (yb - ya) * t / n_) for t in range(n_ + 1)]
                done = None
                for Lt in ((L2, L0) if L2 != L0 else (L0,)):
                    for c in classes:
                        ok = True
                        for x, y in line:
                            k = g.k(x, y)
                            z = g.zone[Lt][k]
                            if g.g[(Lt, c)][k] or g.keep[Lt][k] or (z and z != own):
                                ok = False
                                break
                        if ok:
                            done = (Lt, c)
                            break
                    if done:
                        break
                if not done:
                    print("   HOLE PAIR LEFT %s at (%.2f, %.2f): vias %.2f mm apart, no layer free for a neck" %
                          (net.split("/")[-1], xa, ya, math.hypot(xb - xa, yb - ya)), flush=True)
                    continue
                Lt, c = done
                for n in range(p_ + 1, q_):
                    drop.add(n)                   # the short run between them
                if L2 == L0:
                    drop.update((p_, q_))         # a dip: no via at all
                elif Lt == L2:
                    drop.add(q_)                  # one via at the first spot, the neck on the layer after
                else:
                    drop.add(p_)                  # one via at the second spot, the neck on the layer before
                add[q_] = ("seg", Lt, xa, ya, xb, yb, min(width, 2 * R.CLASSES[c]))
                print("   hole pair merged %s at (%.2f, %.2f): one via, a %.2f mm neck on %s" %
                      (net.split("/")[-1], xa, ya, add[q_][6], R.LAYERS[Lt]), flush=True)
            out = []
            for n, it in enumerate(items):
                if n not in drop:
                    out.append(it)
                if n in add:
                    out.append(add[n])
            return out
        finally:
            self.drop(net)

    # ---- rip-up -------------------------------------------------------------------
    def freeze_vias(self):
        """From here on a via the router lays can be taken back out: remember where vias
        may not go before it (the planned copper), and count the router's own."""
        self._nbase = bytes(self.g.novia)
        self._vcount = array("H", bytes(2 * len(self.g.novia)))

    def routed_copper(self, net):
        """The router's tracks and vias of `net`, to put back exactly (restore())."""
        return [it.seg for i in self.by_net.get(net, []) for it in [self.items[i]] if it.routed and it.seg]

    def rip(self, net):
        """Take every track and via the router laid for `net` back out."""
        for i in self.by_net.get(net, []):
            it = self.items[i]
            if not it.routed or it.what == "dead":
                continue
            self._kill(i)

    def restore(self, net, copper):
        for seg in copper:
            if seg[0] == "via":                  # (seg[3]: its drill, which tells a 0.3/0.15 mm via from a 0.45)
                self.via(net, seg[1], seg[2], size=SMALL_VIA if abs(seg[3] - SMALL_VIA[1]) < 1e-6 else VIA)
            else:
                L, a, b, w = seg
                self.track(net, L, a, b, w)
            self.items[-1].routed = True

    def _kill(self, i):
        """Take a track or via out of the board and of the router (its item stays, empty)."""
        it = self.items[i]
        if it.what == "via" and it.seg and getattr(self, "_vcount", None) is not None:
            _, x, y, d = it.seg
            for k in self.g._disc(x, y, d / 2 + VIA[1] / 2 + 0.25):
                if self._vcount[k]:               # (a via from before freeze_vias() stays marked)
                    self._vcount[k] -= 1
                    if not self._vcount[k]:
                        self.g.novia[k] = self._nbase[k]
        self.g.sub(it.stamp)
        it.stamp = {}
        it.cells = {}
        it.inner = {}
        if it.obj is not None:
            self.board.Remove(it.obj)
            if it.what == "via":
                self.n_vias -= 1
            else:
                self.n_tracks -= 1
        it.what = "dead"
        it.obj = None
        it.seg = None

    def walls(self, net, cls, region, planned=False):
        """The nets whose router-laid copper bounds `region` (a walled-in search's cells,
        router.last_region): the ones to rip up so `net` can get out."""
        n = self.g.nx * self.g.ny
        nx = self.g.nx
        edge = {}
        for st in region:
            L, k = divmod(st, n)
            g, kl = self.g.g[(L, cls)], self.g.keep[L]
            for dk in (1, -1, nx, -nx, nx + 1, nx - 1, -nx + 1, -nx - 1):
                kk = k + dk
                if 0 <= kk < n and (g[kk] or kl[kk]):
                    edge.setdefault(L, set()).add(kk)
        out = []
        for other, ids in self.by_net.items():
            if other == net:
                continue
            for i in ids:
                it = self.items[i]
                if (it.routed or planned) and it.what != "dead" and any(
                        edge.get(L) and not edge[L].isdisjoint(ks)
                        for (L, c), ks in it.stamp.items() if c == cls):
                    out.append(other if not planned else "%s:%s%s" % (other, it.what, "" if it.routed else "(planned)"))
                    if not planned:
                        break
        if planned:
            kept = sum(1 for L, ks in edge.items() for k in ks if self.g.keep[L][k])
            out.append("keep:%d cells; layers %s" % (kept, sorted(edge)))
        return out

    # ---- after routing --------------------------------------------------------------
    def prune(self, net):
        """Take out the net's vias that change no layer (a fan-out via the router never used:
        KiCad reports it dangling) and every track with a loose end, each removal verified: the
        net must have no more pieces afterwards than before, or the item goes straight back.
        Ground is left alone (its fence and paddle vias carry no track by design).  Returns
        (vias, tracks) removed."""
        if net == "GND":
            return 0, 0
        if os.environ.get("DRONECHIRP_SWEEP_FAST", "1") == "1":   # (sweep helper: the same, incremental: gen/sweep_fast.py;
            import sweep_fast                                        # =0 the old code below)
            return sweep_fast.prune(self, net)
        base = self.unrouted(net)
        nv = nt = 0
        keep = set()                                      # segs that proved necessary
        while True:
            ids = [i for i in self.by_net.get(net, []) if self.items[i].what != "dead"]
            owner, zones = self._owners(ids)
            killed = False
            for i in ids:
                it = self.items[i]
                if it.what == "dead" or not it.seg or it.seg in keep:
                    continue
                if it.what == "via":
                    used = {L for L in it.cells if any(j != i for k in it.cells[L] for j in owner.get((L, k), ()))
                            or self._zone_touch(zones, L, it.cells[L])}
                    if self.on_plane(net, it):
                        if used:
                            continue
                    elif len(used) >= 2:
                        continue
                elif it.what == "track":
                    L, a, b, w = it.seg
                    loose = False
                    for p in (a, b):
                        near = self.g._disc(p[0], p[1], max(w / 2, 0.1))
                        if not any(j != i for kk in near for j in owner.get((L, kk), ())) and \
                                not self._zone_touch(zones, L, near):
                            loose = True
                    if not loose:
                        continue
                else:
                    continue
                seg, routed = it.seg, it.routed
                self._kill(i)
                if self.unrouted(net) > base:              # it was carrying the net after all
                    if seg[0] == "via" and len(used) == 1:
                        # a junction only: the tracks that met at the via, joined by a short track
                        # on that layer instead (KiCad calls a via used on one layer dangling)
                        L = next(iter(used))
                        x, y = seg[1], seg[2]
                        ends = []
                        for j in self.by_net.get(net, []):
                            jt = self.items[j]
                            if jt.what == "track" and jt.seg and jt.seg[0] == L:
                                for p in (jt.seg[1], jt.seg[2]):
                                    if math.hypot(p[0] - x, p[1] - y) <= VIA[0] / 2 + 0.01:
                                        ends.append((p, jt.seg[3], jt.routed))
                        for p, w, r in ends:
                            if math.hypot(p[0] - x, p[1] - y) > 1e-6:
                                self.track(net, L, (x, y), p, w)
                                self.items[-1].routed = r
                        if self.unrouted(net) <= base:
                            nv += 1
                            killed = True
                            break
                        for p, w, r in ends:
                            if math.hypot(p[0] - x, p[1] - y) > 1e-6:
                                self._kill(len(self.items) - 1)
                    if seg[0] == "via":
                        self.via(net, seg[1], seg[2], size=SMALL_VIA if abs(seg[3] - SMALL_VIA[1]) < 1e-6 else VIA)
                    else:
                        self.track(net, seg[0], seg[1], seg[2], seg[3])
                    self.items[-1].routed = routed
                    keep.add(seg)
                    continue
                if seg[0] == "via":
                    nv += 1
                else:
                    nt += 1
                killed = True
                break                                     # the owner map is stale: rebuild it
            if not killed:
                return nv, nt

    def sweep(self, net, reach=0.25):
        """The last word on loose ends: a track with an end that touches nothing of its net within
        `reach` carries nothing (KiCad reports it dangling); taken out, and again until none is
        left.  Returns how many."""
        if os.environ.get("DRONECHIRP_SWEEP_FAST", "1") == "1":   # (sweep helper: the same, incremental, and it ends where
            import sweep_fast                                        # this one never does: gen/sweep_fast.py; =0 this)
            return sweep_fast.sweep(self, net, reach)
        n = 0
        keep = set()
        while True:
            ids = [i for i in self.by_net.get(net, []) if self.items[i].what != "dead"]
            owner, zones = self._owners(ids)
            hit = None
            for i in ids:
                it = self.items[i]
                if it.what != "track" or not it.seg or it.seg in keep:
                    continue
                L, a, b, w = it.seg
                for p in (a, b):
                    near = self.g._disc(p[0], p[1], max(w / 2, reach))
                    if not any(j != i for kk in near for j in owner.get((L, kk), ())) and \
                            not self._zone_touch(zones, L, near):
                        hit = i
                        break
                if hit is not None:
                    break
            if hit is None:
                return n
            it = self.items[hit]
            seg, routed, base = it.seg, it.routed, self.unrouted(net)
            L, a, b, w = seg
            # which end is loose
            loose_end = None
            for p in (a, b):
                near = self.g._disc(p[0], p[1], max(w / 2, reach))
                if not any(j != hit for kk in near for j in owner.get((L, kk), ())) and \
                        not self._zone_touch(zones, L, near):
                    loose_end = p
            self._kill(hit)
            if self.unrouted(net) > base:
                # it carries the net through copper it crosses on the way (a pad of its own net under
                # it) and runs on past: trim it back to the last point that touches something
                far, nearp = (a, b) if loose_end == a else (b, a)
                Ln = math.hypot(far[0] - nearp[0], far[1] - nearp[1])
                cut = None
                steps = max(1, int(Ln / 0.05))
                for k in range(steps, -1, -1):
                    t = k / float(steps)
                    q = (nearp[0] + (far[0] - nearp[0]) * t, nearp[1] + (far[1] - nearp[1]) * t)
                    cells = self.g._disc(q[0], q[1], sweep_trim_r(w, reach))
                    if any(j != hit for kk in cells for j in owner.get((L, kk), ())) or self._zone_touch(zones, L, cells):
                        cut = q
                        break
                if cut is not None and math.hypot(cut[0] - nearp[0], cut[1] - nearp[1]) > 0.05:
                    self.track(net, L, nearp, cut, w)
                    self.items[-1].routed = routed
                    if self.unrouted(net) <= base:
                        n += 1
                        continue
                    self._kill(len(self.items) - 1)
                self.track(net, L, a, b, w)
                self.items[-1].routed = routed
                keep.add(seg)
                continue
            n += 1

    def fatten(self, net, widths, split=1.5, keep_narrow=()):
        """Widen the net's tracks toward `widths` (the widest first) wherever the copper
        round them leaves room: the router laid them at a width every pin they reach can
        take, and a power line is wide only where it can be.  Long tracks are first cut
        `split` from each end, so the part beside a fine pin stays narrow and the rest
        widens.  Returns (tracks widened, tracks in all)."""
        ids = [i for i in self.by_net.get(net, []) if self.items[i].what == "track" and self.items[i].seg]
        for i in ids:
            L, a, b, w = self.items[i].seg
            routed = self.items[i].routed
            n = math.hypot(b[0] - a[0], b[1] - a[1])
            if n <= 2 * split + 0.5:
                continue
            ux, uy = (b[0] - a[0]) / n, (b[1] - a[1]) / n
            p1 = (a[0] + ux * split, a[1] + uy * split)
            p2 = (b[0] - ux * split, b[1] - uy * split)
            self._kill(i)
            for q0, q1 in ((a, p1), (p1, p2), (p2, b)):
                self.track(net, L, q0, q1, w)
                self.items[-1].routed = routed
        self.lift(net)
        done = total = 0
        import railplan as RP_                            # (E9 p7) the net's copper by layer, gathered when first needed
        ents, segs_ = {}, [self.items[i].seg for i in self.by_net.get(net, [])
                           if self.items[i].what == "track" and self.items[i].seg]   # (a via's seg is (L, x, y, d))
        box = (min(min(s[1][0], s[2][0]) for s in segs_) - 2, min(min(s[1][1], s[2][1]) for s in segs_) - 2,
               max(max(s[1][0], s[2][0]) for s in segs_) + 2, max(max(s[1][1], s[2][1]) for s in segs_) + 2) if segs_ else (0, 0, 0, 0)
        try:
            for i in list(self.by_net.get(net, [])):
                it = self.items[i]
                if it.what != "track" or not it.seg or not it.routed:
                    continue                      # a planned line (a fan-out stub at a pin) stays as drawn
                total += 1
                L, a, b, w = it.seg
                if any(math.hypot(a[0] - x, a[1] - y) < 1.0 or math.hypot(b[0] - x, b[1] - y) < 1.0 for x, y in keep_narrow):
                    continue                      # at a fine-pitch pin: the pad's width is the rule
                for wn in widths:
                    if wn <= w + 1e-6:
                        break
                    cls = self.cls_for(net, wn)
                    # (E9 p7, agent 23f, 2026-12-18) no width at which the line barely meets the net's other copper
                    # (gen/railplan.py _seg_apart_or_merged, p6's rule for a via grown in _grow)
                    if L not in ents:
                        import routes as RS_
                        ents[L] = [e for e in RS_.local_copper(self, L, box) if e[0] == net]
                    own = next((e for e in ents[L] if e[1] == "seg" and
                                {(round(e[2][0][0], 3), round(e[2][0][1], 3)), (round(e[2][1][0], 3), round(e[2][1][1], 3))}
                                == {(round(a[0], 3), round(a[1], 3)), (round(b[0], 3), round(b[1], 3))}), None)
                    if not RP_._seg_apart_or_merged(ents[L], own, a, b, wn / 2):
                        continue
                    # the centre line's cells: sampled with half a pitch of reach, since a line laid at
                    # pad coordinates lies between grid nodes and a radius-0 query found no cell at all
                    # (Response 9: fan-out stubs at QFN pins widened to 0.8 mm and shorted their neighbours)
                    cells = self.g.shape_cells(("seg", a[0], a[1], b[0], b[1], 0.0), R.PITCH * 1.01)
                    g, kl, zl, me = self.g.g[(L, cls)], self.g.keep[L], self.g.zone[L], self.nid(net)
                    if any(g[k] or kl[k] or (zl[k] and zl[k] != me) for k in cells):
                        continue
                    # (E9, agent 23f, 2026-12-18) and no fiducial's circle under the new width (gen/routes.plan_and_route,
                    # R.g.fid): rp18's plan had +5V widened to 1.5 mm 0.05 mm into a local fiducial's rule area
                    fid = getattr(self.g, "fid", {}).get(L)
                    if fid and any(k in fid for k in self.g.shape_cells(("seg", a[0], a[1], b[0], b[1], 0.0), wn / 2)):
                        continue
                    it.obj.SetWidth(pcbnew.FromMM(wn))
                    it.seg = (L, a, b, wn)
                    it.stamp = self.g.obstacle(("seg", a[0], a[1], b[0], b[1], wn / 2), [L], max(R.CLEAR, self.net_clear.get(net, 0.0)))
                    done += 1
                    if own is not None:                   # (E9 p7) the widened line, for the next line's test
                        h_ = wn / 2
                        ents[L][ents[L].index(own)] = (net, "seg", (own[2][0], own[2][1], h_),
                                                        (min(a[0], b[0]) - h_, min(a[1], b[1]) - h_,
                                                         max(a[0], b[0]) + h_, max(a[1], b[1]) + h_), "track")
                    break
        finally:
            self.drop(net)
        return done, total

    # ---- fan-out vias ----------------------------------------------------------------
    def fanout(self, net, pad_items=None, reach=1.6, width=0.25, skip=(), skip_refs=(), vcls="via"):
        """A via beside every SMD pad of `net` that does not already reach
        it through copper: a short track from the pad to the nearest spot where
        a via fits.  For GND every via joins In1.  Pads of the parts in skip_refs
        (chips with an exposed pad) are left to the router, which ties them to
        the paddle."""
        made = 0
        # DroneChirp-ECP5: the net's pieces worked out once, not once a pad (GND's thousands of pads, each a groups() of
        # the whole net, took minutes): a via laid on the plane makes its pad's piece reach it; a piece merged by a new
        # track is not followed (at worst a second via for a pad already joined)
        gl = self.groups(net) if plane_polys(net) != [] else []
        of = {i: gi for gi, g in enumerate(gl) for i in g}
        reached = [any(self.on_plane(net, self.items[j]) for j in g) for g in gl]
        for i in list(self.by_net.get(net, [])):
            it = self.items[i]
            if it.plane or it.what in ("track", "via", "zone", "copper", "dead") or not it.what:
                continue
            if pad_items is not None and it.what not in pad_items:
                continue
            if any(it.what.startswith(p) for p in skip):
                continue
            if it.what.split(".")[0] in skip_refs:
                continue
            if i in of and reached[of[i]]:
                continue
            # (Layout agent 11's long-nets helper) vcls="svia": the rules' 0.3/0.15 mm via, for a pad with no spot
            # for the 0.45 mm one (gen/railplan.py's second pass); on its pour only (no `anywhere` try)
            spot = self._via_spot(net, it, reach, width, vcls=vcls)
            if spot is None and plane_polys(net) and vcls == "via":
                spot = self._via_spot(net, it, reach, width, anywhere=True)   # off its pour: the router joins it on In2
            if spot is None:
                continue                          # the router joins it to the net later
            path, (x, y) = spot
            if len(path) > 1:
                self.lay(net, path, width)
            self.via(net, x, y, size=SMALL_VIA if vcls == "svia" else VIA)
            made += 1
            if i in of and self.on_plane(net, self.items[-1]):
                reached[of[i]] = True
        return made

    def _reaches_plane(self, net, i):
        if plane_polys(net) == []:
            return False
        for g in self.groups(net):
            if i in g:
                return any(self.on_plane(net, self.items[j]) for j in g)
        return False

    def _via_spot(self, net, it, reach, width, anywhere=False, vcls="via"):
        """Breadth-first from the pad's cells on its layer to the nearest cell
        where a via of `net` fits (on the net's plane, if it has one, unless `anywhere`);
        returns (path, (x, y))."""
        cls = R.width_class(width)
        L = min(it.cells)
        # only the net's items near the pad lifted (DroneChirp-ECP5: GND's thousands, lifted and dropped whole for each
        # pad, took most of the fan-out's time); the search stays within `reach` of the pad
        c0 = self.g.pos(next(iter(it.cells[L])))
        lifted = self.lift_near(net, c0[0], c0[1], reach + 2.0)
        zl, me = self.g.zone[L], self.nid(net)
        try:
            gl = self.g.g[(L, cls)]
            vg = [self.g.g[(LL, vcls)] for LL in range(R.NL)]
            start = [k for k in it.cells[L] if not self.g.keep[L][k]]     # never from inside a rule area
            if not start:                          # a pad off the grid (past the edge): nothing to fan out
                return None
            sx = sum(self.g.pos(k)[0] for k in start) / len(start)
            sy = sum(self.g.pos(k)[1] for k in start) / len(start)
            par = {k: None for k in start}
            frontier = list(start)
            nx = self.g.nx
            maxd = reach / R.PITCH
            polys = None if anywhere else plane_polys(net)
            # (Layout agent 11's gates helper) routes.gnd_halo_ok: no ground via with its centre inside a fast via's hole
            spot_ok = self.__dict__.get("gnd_spot_ok") if net == "GND" else None
            while frontier:
                nxt = []
                # nearest-first inside a ring: sort by distance from the pad centre
                frontier.sort(key=lambda k: (self.g.pos(k)[0] - sx) ** 2 + (self.g.pos(k)[1] - sy) ** 2)
                for k in frontier:
                    if k not in it.cells[L] and not self.g.novia[k] and all(not v[k] for v in vg) \
                            and not any(self.g.keep[LL][k] for LL in range(R.NL)) \
                            and (not polys or any(inside_margin(*self.g.pos(k), pl, PLANE_MARGIN) for pl in polys)) \
                            and (spot_ok is None or spot_ok(*self.g.pos(k))):
                        path = []
                        c = k
                        while c is not None:
                            path.append((L, c))
                            c = par[c]
                        path.reverse()
                        # start the track at the pad's centre cell (unless that lies in a rule area)
                        ck = self.g.k(sx, sy)
                        if ck in it.cells[L] and path[0][1] != ck and not self.g.keep[L][ck]:
                            path.insert(0, (L, ck))
                        return path, self.g.pos(k)
                for k in frontier:
                    i, j = k % nx, k // nx
                    for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
                        ii, jj = i + di, j + dj
                        if not (0 <= ii < nx and 0 <= jj < self.g.ny):
                            continue
                        kk = jj * nx + ii
                        if kk in par or gl[kk] or self.g.keep[L][kk] or (zl[kk] and zl[kk] != me):
                            continue
                        if di and dj and (self.g.keep[L][j * nx + ii] or self.g.keep[L][jj * nx + i]):
                            continue                      # a diagonal step clips the corner cell (a rule area)
                        if (ii - (sx - self.g.x0) / R.PITCH) ** 2 + (jj - (sy - self.g.y0) / R.PITCH) ** 2 > maxd * maxd:
                            continue
                        par[kk] = k
                        nxt.append(kk)
                frontier = nxt
        finally:
            self.drop_ids(lifted)
        return None


def sweep_trim_r(w, reach):
    """(Layout agent 7, sweep helper, 2026-11-27) The radius of Router.sweep's trim test, how far round a point on a
    loose track something of its net must be for the track to end there.  It was w/2 + 0.01 against the loose test's
    max(w/2, reach): on a track over 2 x (reach - 0.01) = 0.48 mm wide it reached further than the loose test, so the
    trim could stop at the loose end itself and put the same track back, found loose again, for ever (la7_c1 seeds 1
    and 2).  DRONECHIRP_SWEEP_TRIM_R: wide (the default) never further than the loose test: w/2 on a wide track, so
    both tests use one radius there, and a narrow track's w/2 + 0.01 as before; one: max(w/2, reach) for both, a
    narrow track's trim then stopping up to reach - w/2 past the copper it touches; old: w/2 + 0.01."""
    m = os.environ.get("DRONECHIRP_SWEEP_TRIM_R", "wide")
    if m == "old":
        return w / 2 + 0.01
    if m == "one":
        return max(w / 2, reach)
    return min(w / 2 + 0.01, max(w / 2, reach))


def copper_split(fp, a, b, B):
    """A footprint's copper segment as (net, start, end) pieces: a line that joins two pads of
    different nets (a coupler's coupled line, a net tie) is half each, so neither end's pad is
    walled in by its own line under the other net's name."""
    na = _pad_net_at(fp, a, B)
    nb = _pad_net_at(fp, b, B)
    if na and nb and na != nb:
        m = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        return [(na, a, m), (nb, m, b)]
    return [(na or nb or "<cu:%s>" % fp.GetReference(), a, b)]


def _pad_net_at(fp, p, B):
    for pad in fp.Pads():
        x, y = B(pad.GetPosition())
        sz = pad.GetSize(pcbnew.F_Cu)
        r = max(pcbnew.ToMM(sz.x), pcbnew.ToMM(sz.y)) / 2 + 0.05
        if math.hypot(p[0] - x, p[1] - y) <= r and pad.GetNetname():
            return pad.GetNetname()
    return None


def copper_net(fp, a, b, B):
    """The net of the pad of `fp` that either end of the segment a-b lies in, or None."""
    for pad in fp.Pads():
        x, y = B(pad.GetPosition())
        sz = pad.GetSize(pcbnew.F_Cu)
        r = max(pcbnew.ToMM(sz.x), pcbnew.ToMM(sz.y)) / 2 + 0.05
        for p in (a, b):
            if math.hypot(p[0] - x, p[1] - y) <= r and pad.GetNetname():
                return pad.GetNetname()
    return None


def stamp(R, net, width, x0, y0, x1, y1):
    """The router's view of a window, for looking at why a net failed: per
    layer, 0 free, 1 blocked for this net's track width, 2 the net's own
    copper; and where a via would fit."""
    import router as RR
    cls = RR.width_class(width)
    i0, j0 = R.g.cell(x0, y0)
    i1, j1 = R.g.cell(x1, y1)
    own = R.cells_of(R.by_net.get(net, []))
    R.lift(net)
    try:
        layers = []
        for L in range(RR.NL):
            g = R.g.g[(L, cls)]
            rows = []
            for j in range(j0, j1 + 1):
                row = []
                for i in range(i0, i1 + 1):
                    k = j * R.g.nx + i
                    row.append(2 if (L, k) in own else (1 if (g[k] or R.g.keep[L][k] or
                                                               R.g.zone[L][k] not in (0, R.nid(net))) else 0))
                rows.append(row)
            layers.append(rows)
        via = []
        vg = [R.g.g[(L, "via")] for L in range(RR.NL)]
        for j in range(j0, j1 + 1):
            via.append([0 if (not R.g.novia[j * R.g.nx + i] and all(not v[j * R.g.nx + i] for v in vg)) else 1
                        for i in range(i0, i1 + 1)])
    finally:
        R.drop(net)
    return dict(net=net, width=width, x0=R.g.x0 + i0 * RR.PITCH, y0=R.g.y0 + j0 * RR.PITCH, pitch=RR.PITCH, layers=layers,
                via=via)


def point_in_poly(x, y, pts):
    if getattr(pts, "holes", None):
        return _in_outline(x, y, pts) and not any(_in_outline(x, y, h) for h in pts.holes)
    return _in_outline(x, y, pts)


def _in_outline(x, y, pts):
    inside = False
    n = len(pts)
    for i in range(n):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % n]
        if (y0 > y) != (y1 > y):
            xc = x0 + (y - y0) * (x1 - x0) / (y1 - y0)
            if x < xc:
                inside = not inside
    return inside


def pt_seg(p, a, b):
    ax, ay = b[0] - a[0], b[1] - a[1]
    n = ax * ax + ay * ay
    t = 0.0 if n == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * ax + (p[1] - a[1]) * ay) / n))
    return math.hypot(p[0] - a[0] - t * ax, p[1] - a[1] - t * ay)


def inside_margin(x, y, pts, m):
    """Inside the polygon and at least m from every edge (an L-shaped pour's bounding box
    says nothing: Response 8's two dangling vias sat in the notch of the +3V3_ANA pour)."""
    if not point_in_poly(x, y, pts):
        return False
    for ring in [pts] + list(getattr(pts, "holes", None) or []):
        n = len(ring)
        if not all(pt_seg((x, y), ring[i], ring[(i + 1) % n]) >= m for i in range(n)):
            return False
    return True
