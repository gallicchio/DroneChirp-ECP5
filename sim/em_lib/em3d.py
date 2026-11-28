#!/usr/bin/env python3
"""em3d.py - an openEMS model of a window of either board, as laid: every copper shape on every layer, the vias and
plated holes, the stack, the solder mask, parts as lumped elements on their pads (land_em.py's method: metallised end
caps on the pads, the element between them), and ports.

Shared by both boards (sim/em_lib; docs/SIMULATION_PLAN.md section 1.2 and section 2's paths).

    import em3d
    M = em3d.Model(board, (x0, y0, x1, y1), z_floor="In1.Cu")      # In1 solid under the window: it is the floor
    M.part("C214", "C", 100e-9)                                      # a part on its pads
    M.line_port(1, "BANK_A_IN", "y0")                                # a port where the net's track crosses an edge
    M.lumped_port(3, (x, y, "F.Cu"), (x2, y2, "F.Cu"))               # an internal port between two points
    r = M.run("name", excite=1)                                      # writes data/em3d/name_p1.npz
    S = em3d.smatrix(["name"], ports)                                # all ports' runs -> S (n, N, N) at 50 ohm

Copper: F.Cu and B.Cu 35 um thick (extruded polygons), the inner layers as sheets on their prepreg-side face (as
launch_sma.py); each shape is the board's own (zone fills as KiCad filled them, pads, tracks), clipped to the window
and simplified to 3 um.  The mask fills the outer copper's gaps (its 15 um over the copper is left out: a
15 um cell would set the time step).  Dielectrics lossless at their 6 GHz permittivity (xsec.ds_eps) by default: the line library
carries the loss.  The boundary: PML on the sides (8 cells), a PEC floor when z_floor names a solid plane (else PML),
an open (PML) top.
"""
import json
import math
import os
import shutil
import sys
import time

import numpy as np
from shapely.geometry import Polygon, box, LineString, Point
from shapely.ops import unary_union

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import xsec  # noqa: E402
import launch_sma as LS  # noqa: E402

OUT = os.path.join(HERE, "data", "em3d")
UNIT = 1e-3
NPML = 8
THREADS = int(os.environ.get("EM_THREADS", "7"))      # the queue's share of the machine (S1b: 7)
GRADE = True        # S2b's recipe (S1b, 2026-11-26): neighbouring cells within 1.3 both ways (launch_sma.grade), the
#                     PML on uniform cells beyond a grading zone, the copper crossing the window's edge extruded
#                     straight out through it, the mask over the whole domain.  False: S1's original mesh and PML.
Z = LS.Z
ZF0, ZF1, ZB0, ZB1 = LS.ZF0, LS.ZF1, LS.ZB0, LS.ZB1
ZPL = dict(LS.ZPL)
ER = LS.ER
MASK_T = LS.MASK_T
ORDER = ("F.Cu", "In1.Cu", "In2.Cu", "In3.Cu", "In4.Cu", "B.Cu")
# a line port's reference plane by its layer (the nearer plane), per stack
LINE_REF = {"F.Cu": "In1.Cu", "B.Cu": "In4.Cu", "In2.Cu": "In3.Cu", "In3.Cu": "In4.Cu"}
STACK_NAME = LS.STACK6


def set_stack(name):
    """Model on another stacks.py stack (P31; S4): launch_sma's planes and slabs, this module's layer order, its
    results in data/em3d/<name>/.  JLC06161H-7628 is the default and unchanged."""
    global Z, ZF0, ZF1, ZB0, ZB1, ZPL, ORDER, LINE_REF, STACK_NAME, OUT
    LS.set_stack(name)
    if name == STACK_NAME:
        return
    import stacks
    Z = LS.Z
    ZF0, ZF1, ZB0, ZB1 = LS.ZF0, LS.ZF1, LS.ZB0, LS.ZB1
    ZPL = dict(LS.ZPL)
    ORDER = tuple(stacks.copper(name))
    LINE_REF = {"F.Cu": "In1.Cu", "B.Cu": ORDER[-2]}
    if name == "JLC08161H-7628":         # the nearer plane: In2 0.2 mm (core) to In1, In5 0.2 mm (core) to In6
        LINE_REF.update({"In2.Cu": "In1.Cu", "In5.Cu": "In6.Cu"})
    STACK_NAME = name
    OUT = os.path.join(HERE, "data", "em3d") if name == LS.STACK6 else os.path.join(HERE, "data", "em3d", name)


if LS.STACK_NAME != STACK_NAME:          # this repository's stack (launch_sma set it: DroneChirp-ECP5 eight layers)
    set_stack(LS.STACK_NAME)
# part bodies (L x W x H mm, end-cap length): EIA 0402 and 0603
BODY = {"0402": (1.0, 0.5, 0.45, 0.25), "0603": (1.6, 0.8, 0.6, 0.35)}


def zrange(layer):
    """The copper's z extent in the model (sheets for the inner layers)."""
    if layer == "F.Cu":
        return ZF0, ZF1
    if layer == "B.Cu":
        return ZB0, ZB1
    return ZPL[layer], ZPL[layer]


def polys(g):
    if g.is_empty:
        return []
    if g.geom_type == "Polygon":
        return [g]
    return [q for q in getattr(g, "geoms", []) if q.geom_type == "Polygon"]


class Model:
    def __init__(self, B, rect, z_floor=None, z_ceiling=None, layers=None, mask=True, res_fine=0.05, res_mid=0.15,
                 res_far=0.4, air=1.0, lossless=True, f_er=6e9, focus=None, nets_only=None):
        cu = tuple(getattr(B, "cu", ORDER))
        if len(cu) != len(ORDER):                 # the board's own stack (P31): a six- or eight-layer board
            import stacks
            set_stack(stacks.BY_N_CU[len(cu)])
        layers = layers or ORDER
        self.B, self.rect = B, rect
        self.W = B.window(*rect)
        self.z_floor, self.z_ceiling = z_floor, z_ceiling
        self.layers = [l for l in layers if self._in_span(l)]
        self.mask = mask
        self.res = (res_fine, res_mid, res_far)
        self.air = air
        self.parts, self.ports = [], {}
        self.focus = focus or []           # [(x0, y0, x1, y1)] where the fine mesh applies (default: the parts, the ports)
        self.nets_only = nets_only
        self.extra = []                    # (kind, args) extra primitives

    def _in_span(self, l):
        i = ORDER.index(l)
        lo = ORDER.index(self.z_ceiling) if self.z_ceiling else 0
        hi = ORDER.index(self.z_floor) if self.z_floor else len(ORDER) - 1
        return lo <= i <= hi

    # ---- parts and ports ----------------------------------------------------------------------------------------
    def part(self, ref, kind, value, size="0402", c_par=0.0, l_ser=0.0):
        """A two-terminal part on its pads: PEC end caps on the pads' inner ends, the element between them.
        kind R, C or L (L as L || C_par: openEMS's series R-L went unstable in section_em.py); value in SI."""
        pads = [p for p in self.W.pads if p["ref"] == ref]
        if len(pads) != 2:
            raise ValueError("%s: %d pads in the window" % (ref, len(pads)))
        self.parts.append(dict(ref=ref, kind=kind, value=value, size=size, c_par=c_par, pads=pads))

    def line_port(self, n, net, edge, length=1.2, ref_layer=None):
        """A line port on the net's track where it crosses a window edge (x0, x1, y0, y1)."""
        x0, y0, x1, y1 = self.rect
        best = None
        for (l, nn, xa, ya, xb, yb, w) in self.B.items["tracks"]:
            if nn.split("/")[-1] != net.split("/")[-1] and nn != net:
                continue
            seg = LineString([(xa, ya), (xb, yb)])
            e = {"x0": LineString([(x0, y0), (x0, y1)]), "x1": LineString([(x1, y0), (x1, y1)]),
                 "y0": LineString([(x0, y0), (x1, y0)]), "y1": LineString([(x0, y1), (x1, y1)])}[edge]
            if seg.intersects(e):
                c = seg.intersection(e)
                best = (l, w, c.x, c.y, xa, ya, xb, yb)
        if best is None:
            raise ValueError("%s: no track crosses edge %s" % (net, edge))
        l, w, cx, cy, xa, ya, xb, yb = best
        axis = "x" if edge in ("x0", "x1") else "y"
        if axis == "x" and abs(ya - yb) > 1e-3 or axis == "y" and abs(xa - xb) > 1e-3:
            raise ValueError("%s: the track at edge %s is not perpendicular to it" % (net, edge))
        ref = ref_layer or LINE_REF[l]
        # the port's plane and its probes must sit on the uniform line, short of any pad (S1b: LFCV's plane had fallen
        # inside FL2401's pad, 0.73 mm of line before it, and the port measured a negative Z)
        pc = {"x0": (x0 + length, cy), "x1": (x1 - length, cy), "y0": (cx, y0 + length), "y1": (cx, y1 - length)}[edge]
        seg = LineString([(xa, ya), (xb, yb)])
        if seg.distance(Point(*pc)) > 1e-3:
            raise ValueError("%s: port %d's plane %s is off its track" % (net, n, pc))
        for p in self.W.pads:
            if p["net"].split("/")[-1] == net.split("/")[-1] and p["shape"].distance(Point(*pc)) < 0.15:
                raise ValueError("%s: port %d's plane %s is within 0.15 mm of pad %s.%s" % (net, n, pc, p["ref"], p["num"]))
        self.ports[n] = dict(kind="line", net=net, edge=edge, layer=l, w=w, c=(cx, cy), length=length, ref=ref)

    def lumped_port(self, n, a, b, R=50.0, width=0.2):
        """A lumped port between two points (x, y, layer): along z if they share x, y; else in the plane."""
        self.ports[n] = dict(kind="lumped", a=a, b=b, R=R, width=width)

    # ---- geometry ---------------------------------------------------------------------------------------------
    def _z_limits(self):
        top = (ZF1 + self.air) if "F.Cu" in self.layers else ZPL[self.layers[0]]
        bot = (ZB0 - self.air) if "B.Cu" in self.layers else ZPL[self.layers[-1]]
        if self.z_ceiling and self.z_ceiling != "F.Cu":
            top = ZPL[self.z_ceiling]
        if self.z_floor and self.z_floor != "B.Cu":
            bot = ZPL[self.z_floor]
        return bot, top

    def _via_pad(self, v, l):
        """KiCad's remove_unused_layers + keep_end_layers, set on every via of both boards: a pad on the via's end
        layers and where its net has copper (a track or a fill) at the via; none on the other layers, where the plane's
        clearance is to the hole (S1b, 2026-11-26: em3d had drawn a pad on every layer, 0.1 mm from In1/In3's planes)."""
        if l in (v["layers"][0], v["layers"][-1]):
            return True
        p = Point(v["x"], v["y"])
        r = v["size"] / 2
        for (L, net, xa, ya, xb, yb, w) in self.B.items["tracks"]:
            if L == l and net == v["net"] and LineString([(xa, ya), (xb, yb)] if (xa, ya) != (xb, yb) else
                                                         [(xa, ya), (xa + 1e-6, ya)]).distance(p) <= w / 2 + r:
                return True
        for (L, net, g) in self.B.items["fills"]:
            if L == l and net == v["net"] and g.distance(p) <= 1e-3:
                return True
        return False

    def _domain(self):
        """(X0, X1, Y0, Y1): the window, a zone outside it where the cells grade up to the PML's (GRADE), the PML."""
        rf, rm, rr = self.res
        x0, y0, x1, y1 = self.rect
        pml = NPML * rr if not GRADE else (NPML + 1) * rr + (rr - rf) / LS.GRADE_K + rr
        return x0 - pml, x1 + pml, y0 - pml, y1 + pml

    def build(self, CSX, FDTD, excite):
        rf, rm, rr = self.res
        x0, y0, x1, y1 = self.rect
        zb, zt = self._z_limits()
        pec = CSX.AddMetal("PEC")
        # dielectric slabs inside the span
        for k, (za, zb_, m) in enumerate(LS.SLABS):
            lo, hi = max(za, zb), min(zb_, zt)
            if hi > lo:
                CSX.AddMaterial("d%d" % k, epsilon=ER[m]).AddBox([x0, y0, lo], [x1, y1, hi], priority=1)
        if self.mask:
            if "F.Cu" in self.layers:
                mx0, my0, mx1, my1 = (self._domain()[0], self._domain()[2], self._domain()[1], self._domain()[3]) \
                    if GRADE else (x0, y0, x1, y1)
                CSX.AddMaterial("maskF", epsilon=ER["mask"]).AddBox([mx0, my0, ZF0], [mx1, my1, ZF1], priority=2)
            if "B.Cu" in self.layers:
                mx0, my0, mx1, my1 = (self._domain()[0], self._domain()[2], self._domain()[1], self._domain()[3]) \
                    if GRADE else (x0, y0, x1, y1)
                CSX.AddMaterial("maskB", epsilon=ER["mask"]).AddBox([mx0, my0, ZB0], [mx1, my1, ZB1], priority=2)
        # copper
        nshape = 0
        r = box(x0, y0, x1, y1)
        # the planes, pours and tracks that cross the window's edge run on through the PML (a line's port needs its
        # ground under it there); pads, vias and every other shape stop at the window (no small metal in the PML)
        X0, X1, Y0, Y1 = self._domain()
        rx = box(X0, Y0, X1, Y1) if not GRADE else r
        edge = r.exterior
        ext_union = {}
        for l in self.layers:
            za, zb2 = zrange(l)
            shapes = []
            for (L, net, xa, ya, xb, yb, w) in self.B.items["tracks"]:
                if L == l and LineString([(xa, ya), (xb, yb)]).buffer(w / 2).intersects(r):
                    shapes.append((LineString([(xa, ya), (xb, yb)]).buffer(w / 2, 8) if (xa, ya) != (xb, yb)
                                   else Point(xa, ya).buffer(w / 2, 8), net, True))
            for p in self.W.pads:
                if l in p["layers"]:
                    shapes.append((p["shape"], p["net"]))
            for v in self.W.vias:
                i0, i1 = sorted((ORDER.index(v["layers"][0]), ORDER.index(v["layers"][-1])))
                if i0 <= ORDER.index(l) <= i1 and self._via_pad(v, l):
                    shapes.append((Point(v["x"], v["y"]).buffer(v["size"] / 2, 16), v["net"]))
            for (L, net, g) in self.B.items["fills"]:
                if L == l and g.intersects(r):
                    shapes.append((g, net, True))
            shapes = [s_ if len(s_) == 3 else (s_[0], s_[1], False) for s_ in shapes]
            for g, net, ext in shapes:
                if self.nets_only and net.split("/")[-1] not in {q.split("/")[-1] for q in self.nets_only} \
                        and net != "GND":     # (the board's nets are hierarchical: "/Signal: .../ATTIN_A"; S1b)
                    continue
                clip = rx if ext and g.intersects(edge) else r
                if GRADE and ext and g.intersects(edge):
                    ext_union.setdefault(l, []).append(g.intersection(r))
                for q in polys(g.intersection(clip).simplify(0.003)):
                    if q.area < 1e-5:
                        continue
                    pts = np.array(q.exterior.coords)[:-1].T
                    pr = 12 if net != "GND" else 10
                    if za == zb2:
                        pec.AddPolygon([list(pts[0]), list(pts[1])], norm_dir="z", elevation=za, priority=pr)
                    else:
                        pec.AddLinPoly([list(pts[0]), list(pts[1])], norm_dir="z", elevation=za, length=zb2 - za,
                                       priority=pr)
                    for hole in q.interiors:          # (fills are fractured; a union's hole, if any, as dielectric)
                        hp = np.array(hole.coords)[:-1].T
                        CSX.AddMaterial("h%d" % nshape, epsilon=ER["mask"] if l in ("F.Cu", "B.Cu") else ER["prepreg"]) \
                            .AddLinPoly([list(hp[0]), list(hp[1])], norm_dir="z", elevation=za - 1e-4,
                                        length=zb2 - za + 2e-4, priority=pr + 1)
                    nshape += 1
        # the copper at the window's edges, extruded straight out to the domain's edge (uniform along each PML's
        # normal: no pad, via, track end or fill edge in a PML); the corners where the window's corner is copper
        for l, gs in ext_union.items():
            za, zb2 = zrange(l)
            u = unary_union(gs)
            for (a0, b0, a1, b1) in _edge_extrusions(u, (x0, y0, x1, y1), (X0, Y0, X1, Y1), self.res[0]):
                pec.AddBox([a0, b0, za], [a1, b1, zb2], priority=10)
        # barrels: vias and plated holes, over their span inside the model
        for d in self.W.drills:
            if not d["plated"]:
                continue
            if self.z_floor and self.z_floor != "B.Cu" and d["net"] != "GND":
                continue                      # a signal via would short to the PEC floor: it stops (is left out) here
            lays = d.get("layers", ("F.Cu", "B.Cu"))
            za = min(zrange(lays[-1])[0], zrange(lays[0])[0])
            zz = max(zrange(lays[0])[1], zrange(lays[-1])[1])
            za, zz = max(za, zb), min(zz, zt)
            if zz > za:
                pec.AddCylinder([d["x"], d["y"], za], [d["x"], d["y"], zz], radius=d["d"] / 2, priority=40)
        # parts
        mesh_feat_x, mesh_feat_y, zextra = [], [], []
        for k, pt in enumerate(self.parts):
            a, b = pt["pads"]
            (ax, ay), (bx, by) = a["xy"], b["xy"]
            Lb, Wb, Hb, Lc = BODY[pt["size"]]
            top = "F.Cu" in a["layers"]
            z0 = ZF1 if top else ZB0
            sg = 1 if top else -1
            cx, cy = (ax + bx) / 2, (ay + by) / 2
            ux = abs(bx - ax) > abs(by - ay)
            hl, hw = Lb / 2, Wb / 2
            for s in (-1, 1):
                if ux:
                    c0, c1 = sorted((cx + s * hl, cx + s * (hl - Lc)))
                    pec.AddBox([c0, cy - hw, z0], [c1, cy + hw, z0 + sg * Hb], priority=36)
                    mesh_feat_x += [c0, c1]
                else:
                    c0, c1 = sorted((cy + s * hl, cy + s * (hl - Lc)))
                    pec.AddBox([cx - hw, c0, z0], [cx + hw, c1, z0 + sg * Hb], priority=36)
                    mesh_feat_y += [c0, c1]
            g = hl - Lc
            kw = {}
            if pt["kind"] == "R":
                kw = dict(R=pt["value"])
                if pt["c_par"]:
                    kw["C"] = pt["c_par"]
            elif pt["kind"] == "C":
                kw = dict(C=pt["value"])
            else:
                kw = dict(L=pt["value"], C=pt["c_par"] or 1e-15)
            e = CSX.AddLumpedElement("E%d_%s" % (k, pt["ref"]), ny=0 if ux else 1, caps=True, LEtype=0, **kw)
            zz = sorted((z0 + sg * 0.05, z0 + sg * (Hb - 0.05)))
            if ux:
                e.AddBox([cx - g, cy - hw * 0.8, zz[0]], [cx + g, cy + hw * 0.8, zz[1]], priority=35)
                mesh_feat_x += [cx - g, cx + g]
                mesh_feat_y += [cy - hw * 0.8, cy + hw * 0.8, cy - hw, cy + hw]
            else:
                e.AddBox([cx - hw * 0.8, cy - g, zz[0]], [cx + hw * 0.8, cy + g, zz[1]], priority=35)
                mesh_feat_y += [cy - g, cy + g]
                mesh_feat_x += [cx - hw * 0.8, cx + hw * 0.8, cx - hw, cx + hw]
            zextra += [z0 + sg * 0.05, z0 + sg * (Hb - 0.05), z0 + sg * Hb]
        # ---- mesh: features of every pad, track, via; fine round the focus
        fx, fy = list(mesh_feat_x), list(mesh_feat_y)
        for p in self.W.pads:
            bx0, by0, bx1, by1 = p["shape"].bounds
            fx += [bx0, bx1]
            fy += [by0, by1]
        for (L, net, xa, ya, xb, yb, w) in self.B.items["tracks"]:
            if L in self.layers and LineString([(xa, ya), (xb, yb)]).intersects(r):
                if abs(ya - yb) < 1e-6:
                    fy += [ya - w / 2, ya + w / 2]
                if abs(xa - xb) < 1e-6:
                    fx += [xa - w / 2, xa + w / 2]
        for d in self.W.drills:
            fx += [d["x"] - d["d"] / 2, d["x"] + d["d"] / 2]
            fy += [d["y"] - d["d"] / 2, d["y"] + d["d"] / 2]
        foc = list(self.focus) or [pp["shape"].bounds for pt in self.parts for pp in pt["pads"]]
        for n, pp in self.ports.items():
            if pp["kind"] == "line":
                cx_, cy_ = pp["c"]
                foc.append((cx_ - 0.6, cy_ - 0.6, cx_ + 0.6, cy_ + 0.6))
        pad = 0.4

        def res_of(axis):
            def f(v):
                if GRADE and not (x0 <= v <= x1 if axis == "x" else y0 <= v <= y1):
                    return rr                            # outside the window: grade up to the PML's cell
                for (a0, b0, a1, b1) in foc:
                    lo, hi = (a0, a1) if axis == "x" else (b0, b1)
                    if lo - pad <= v <= hi + pad:
                        return rf
                return rm if (x0 <= v <= x1 if axis == "x" else y0 <= v <= y1) else rr
            return f
        mesher = (lambda ls, f, merge: LS.grade(ls, f, merge=merge)) if GRADE else \
            (lambda ls, f, merge: LS.fill(ls, f, merge=merge))
        # the dielectric and copper extend into the PML (the window's shapes are clipped at its edge: extend slabs)
        xs = mesher([v for v in fx if x0 <= v <= x1] + [x0, x1, X0, X1], res_of("x"), 0.4)
        ys = mesher([v for v in fy if y0 <= v <= y1] + [y0, y1, Y0, Y1], res_of("y"), 0.4)
        zs = [zb, zt] + [ZPL[l] for l in self.layers if l not in ("F.Cu", "B.Cu")]
        if "F.Cu" in self.layers:
            zs += [ZF0, ZF1]
        if "B.Cu" in self.layers:
            zs += [ZB0, ZB1]
        zres = lambda z: rf * 1.2 if ZB0 - 0.6 < z < ZF1 + 0.6 else 0.25
        if GRADE:                  # cells per slab as a resolution, not fixed lines (they would pin the grading)
            zres0 = zres
            zres = lambda z: min([zres0(z)] + [(zb_ - za) / (4 if m == "prepreg" else 5) for za, zb_, m in LS.SLABS
                                               if za - 1e-9 <= z <= zb_ + 1e-9])
        else:
            for za, zb_, m in LS.SLABS:
                if za >= zb - 1e-9 and zb_ <= zt + 1e-9:
                    zs += list(np.linspace(za, zb_, 5 if m == "prepreg" else 6))
        zs += [z for z in zextra if zb <= z <= zt]
        zpml = NPML * rr if not GRADE else (NPML + 1) * 0.25 + (0.25 - rf * 1.2) / LS.GRADE_K + 0.25
        zlo = zb - (zpml if not self.z_floor or self.z_floor == "B.Cu" else 0)
        zhi = zt + (zpml if not self.z_ceiling or self.z_ceiling == "F.Cu" else 0)
        zs = mesher(zs + [zlo, zhi], zres, 0.25)
        mesh = CSX.GetGrid()
        mesh.SetDeltaUnit(UNIT)
        mesh.SetLines("x", xs)
        mesh.SetLines("y", ys)
        mesh.SetLines("z", zs)
        # slabs into the PML so the dielectric is uniform there
        for k, (za, zb_, m) in enumerate(LS.SLABS):
            lo, hi = max(za, zb), min(zb_, zt)
            if hi > lo:
                CSX.AddMaterial("dp%d" % k, epsilon=ER[m]).AddBox([X0, Y0, lo], [X1, Y1, hi], priority=0)
        # ---- ports
        ports = {}
        for n, pp in sorted(self.ports.items()):
            ex = 1 if n == excite else 0
            if pp["kind"] == "line":
                cx_, cy_ = pp["c"]
                zs0, zs1 = zrange(pp["layer"])
                zref = zrange(pp["ref"])[0] if ORDER.index(pp["ref"]) > ORDER.index(pp["layer"]) else zrange(pp["ref"])[1]
                zstrip = zs0 if zref < zs0 else zs1
                e, L = pp["edge"], pp["length"]
                w = pp["w"]
                if e in ("x0", "x1"):
                    xa_, xb_ = (X0, x0 + L) if e == "x0" else (X1, x1 - L)
                    start, stop, d = [xa_, cy_ - w / 2, zstrip], [xb_, cy_ + w / 2, zref], "x"
                    shift = abs(xb_ - xa_)
                else:
                    ya_, yb_ = (Y0, y0 + L) if e == "y0" else (Y1, y1 - L)
                    start, stop, d = [cx_ - w / 2, ya_, zstrip], [cx_ + w / 2, yb_, zref], "y"
                    shift = abs(yb_ - ya_)
                feed = ((x0 - X0) if e == "x0" else (X1 - x1) if e == "x1" else (y0 - Y0) if e == "y0" else (Y1 - y1)) + 0.2
                prt = FDTD.AddMSLPort(n, pec, start, stop, d, "z", excite=ex, FeedShift=feed,
                                      MeasPlaneShift=shift, priority=50)
                if zs1 > zs0:                                  # thick strip: the current probes span it
                    for prop in prt.port_props:
                        if "_it" in prop.GetName():
                            for prim in prop.GetAllPrimitives():
                                a_, b_ = list(prim.GetStart()), list(prim.GetStop())
                                a_[2], b_[2] = zs0, zs1
                                prim.SetStart(a_)
                                prim.SetStop(b_)
                pp["plane"] = (x0 + L if e == "x0" else x1 - L) if d == "x" else (y0 + L if e == "y0" else y1 - L)
                ports[n] = prt
            else:
                (ax, ay, al), (bx, by, bl) = pp["a"], pp["b"]
                # each end on its copper's face toward the other end
                down = ORDER.index(bl) > ORDER.index(al)
                za_ = zrange(al)[0] if down else zrange(al)[1]
                zb_ = zrange(bl)[1] if down else zrange(bl)[0]
                hw = pp["width"] / 2
                if abs(ax - bx) < 1e-6 and abs(ay - by) < 1e-6:
                    start, stop, d = [ax - hw, ay - hw, za_], [ax + hw, ay + hw, zb_], "z"
                elif abs(ay - by) < 1e-6:
                    start, stop, d = [ax, ay - hw, za_], [bx, ay + hw, za_], "x"
                else:
                    start, stop, d = [ax - hw, ay, za_], [ax + hw, by, za_], "y"
                ports[n] = FDTD.AddLumpedPort(n, pp["R"], start, stop, d, excite=ex, priority=50)
        info = dict(nx=len(xs), ny=len(ys), nz=len(zs), cells=len(xs) * len(ys) * len(zs), shapes=nshape,
                    ports={n: {k: v for k, v in pp.items() if k in ("kind", "net", "edge", "layer", "w", "plane", "R")}
                           for n, pp in self.ports.items()}, parts=[(p["ref"], p["kind"], p["value"]) for p in self.parts],
                    rect=self.rect, z=(zb, zt), min_dx=float(min(np.diff(xs))), min_dy=float(min(np.diff(ys))),
                    min_dz=float(min(np.diff(zs))), grade=GRADE,
                    grading={a: [round(g_, 3) for g_ in LS.grade_check(v)] for a, v in (("x", xs), ("y", ys), ("z", zs))})
        return ports, info

    def run(self, name, excite, threads=None, f_max=12e9, end=3e-4, nrts=600000, dry=False):
        from CSXCAD import ContinuousStructure
        from openEMS import openEMS
        os.makedirs(OUT, exist_ok=True)
        scratch = os.path.join(os.environ.get("EM_SCRATCH", "/tmp"), "em3d_%s_p%d" % (name, excite))
        shutil.rmtree(scratch, ignore_errors=True)
        os.makedirs(scratch)
        FDTD = openEMS(NrTS=nrts, EndCriteria=end)
        FDTD.SetGaussExcite(f_max / 2, f_max / 2, dc_free=True)    # no DC: an isolated conductor keeps no static charge (S2b)
        bc = ["PML_%d" % NPML] * 6
        if self.z_floor and self.z_floor != "B.Cu":
            bc[4] = "PEC"
        if self.z_ceiling and self.z_ceiling != "F.Cu":
            bc[5] = "PEC"
        FDTD.SetBoundaryCond(bc)
        CSX = ContinuousStructure()
        FDTD.SetCSX(CSX)
        ports, info = self.build(CSX, FDTD, excite)
        print(name, "p%d" % excite, json.dumps({k: v for k, v in info.items() if k not in ("ports",)}), flush=True)
        if dry:
            CSX.Write2XML(os.path.join(scratch, "geom.xml"))
            return info
        t = time.time()
        FDTD.Run(scratch, cleanup=True, numThreads=threads or THREADS, verbose=0)
        f = np.linspace(0.01e9, f_max, 1200)
        out = dict(f=f)
        for n, prt in ports.items():
            if self.ports[n]["kind"] == "line":         # the line's own Z first (ref_impedance overrides Z_ref; S1b)
                prt.CalcPort(scratch, f)
                out["zm%d" % n] = np.array(prt.Z_ref, dtype=complex) * np.ones(len(f))
            prt.CalcPort(scratch, f, ref_impedance=50)
            out["a%d" % n], out["b%d" % n] = prt.uf_inc, prt.uf_ref
            out["v%d" % n], out["i%d" % n] = prt.uf_tot, prt.if_tot
            if hasattr(prt, "beta") and prt.beta is not None and self.ports[n]["kind"] == "line":
                out["beta%d" % n] = np.real(np.array(prt.beta, dtype=complex)) * np.ones(len(f))
                out["zl%d" % n] = np.array(prt.Z_ref, dtype=complex) * np.ones(len(f))
        info["seconds"] = round(time.time() - t)
        info["excite"] = excite
        out["info"] = json.dumps(info)
        np.savez_compressed(os.path.join(OUT, "%s_p%d.npz" % (name, excite)), **out)
        shutil.rmtree(scratch, ignore_errors=True)
        return info


def _edge_extrusions(u, win, dom, dmin):
    """Boxes (x0, y0, x1, y1) carrying the copper u at the window's edges straight out to the domain's edges, and the
    corner squares where the window's corner is copper (em_region's rule, S2b)."""
    x0, y0, x1, y1 = win
    X0, Y0, X1, Y1 = dom
    e = 1e-3
    out = []

    def spans(a, b, ax):
        seg = LineString([a, b]).intersection(u)
        if seg.is_empty:
            return []
        parts = list(seg.geoms) if hasattr(seg, "geoms") else [seg]
        res = []
        for q in parts:
            if q.geom_type == "LineString" and q.length > 0.5 * dmin:
                cs = [c[ax] for c in q.coords]
                res.append((min(cs), max(cs)))
        return res
    for lo, hi in spans((x0 + e, y0), (x0 + e, y1), 1):
        out.append((X0, lo, x0 + e, hi))
    for lo, hi in spans((x1 - e, y0), (x1 - e, y1), 1):
        out.append((x1 - e, lo, X1, hi))
    for lo, hi in spans((x0, y0 + e), (x1, y0 + e), 0):
        out.append((lo, Y0, hi, y0 + e))
    for lo, hi in spans((x0, y1 - e), (x1, y1 - e), 0):
        out.append((lo, y1 - e, hi, Y1))
    for cx, cy, sq in ((x0, y0, (X0, Y0, x0, y0)), (x1, y0, (x1, Y0, X1, y0)), (x0, y1, (X0, y1, x0, Y1)),
                       (x1, y1, (x1, y1, X1, Y1))):
        if u.contains(Point(cx + (e if cx == x0 else -e), cy + (e if cy == y0 else -e))):
            out.append(sq)
    return out


def line_z(runs, m):
    """The model line's own impedance at line port m (S1b).  Where port m is not driven, its line runs on into the PML
    (matched), so -V/I there is the line's Z; the median over such runs.  Else the stored measurement (zm, runs since
    S1b), else that of another line port of the same run (the series lands: one line), else the stored zl (50: the
    reference CalcPort was given, not the line's)."""
    zs = [-d["v%d" % m] / d["i%d" % m] for k, d in runs.items() if k != m and ("v%d" % m) in d]
    if zs:
        return np.median(np.real(zs), axis=0) + 1j * np.median(np.imag(zs), axis=0)
    d = runs[m]
    if ("zm%d" % m) in d:
        return d["zm%d" % m]
    others = [q for q in range(1, 64) if q != m and ("beta%d" % q) in d and ("v%d" % q) in d]
    if others:
        q = others[0]
        return -d["v%d" % q] / d["i%d" % q]
    return d["zl%d" % m]


def waves(name, ports, deembed=None):
    """(f, runs, a, b): 50 ohm power waves a[k][m], b[k][m] at port m's plane in the run that drives port k, after the
    optional de-embedding ({port: mm} toward the structure along the port's own line: measured beta and line_z)."""
    runs = {k: dict(np.load(os.path.join(OUT, "%s_p%d.npz" % (name, k)))) for k in ports
            if os.path.exists(os.path.join(OUT, "%s_p%d.npz" % (name, k)))}
    f = runs[list(runs)[0]]["f"]
    allp = sorted(set(ports) | {int(q[1:]) for d in runs.values() for q in d if q.startswith("v")})
    zline = {m: line_z(runs, m) for m in allp if any(("beta%d" % m) in d for d in runs.values())}
    A, B = {}, {}
    for k, d in runs.items():
        A[k], B[k] = {}, {}
        kinds = json.loads(str(d["info"])).get("ports", {}) if "info" in d else {}
        for m in allp:
            if ("v%d" % m) not in d:
                continue
            V, I = d["v%d" % m], d["i%d" % m]          # I flows into the structure for openEMS ports
            if kinds.get(str(m), {}).get("kind") == "lumped":
                # (S1c, 2026-11-26) openEMS's LumpedPort reads U = V(stop) - V(start) (its probe has weight -1; its
                # examples put start on ground), and build() gives start = a (the pad), stop = b (the plane), so the
                # run stores -V(pad) and the matching current.  Negated here, a lumped port is V(a) - V(b), as a line
                # port is V(strip) - V(ref).  Before this every line-to-pin transfer read -1 at DC.  |S|, the pins'
                # reflections and any cascade that joins a model across a pair of lumped ports (D S D, D = -1 on
                # both) were right already; the signs of the line-to-pin entries were not.
                V, I = -V, -I
            if deembed and m in deembed and ("beta%d" % m) in d:
                L = deembed[m] * 1e-3
                be, zl = d["beta%d" % m], zline[m]
                Ipx = -I
                cb, sb = np.cos(be * L), np.sin(be * L)
                V, Ipx = V * cb + 1j * zl * Ipx * sb, Ipx * cb + 1j * V / zl * sb
                I = -Ipx
            A[k][m] = (V + 50 * I) / (2 * np.sqrt(50))
            B[k][m] = (V - 50 * I) / (2 * np.sqrt(50))
    return f, runs, A, B, zline


def smatrix(name, ports, deembed=None):
    """S (nf, N, N) at 50 ohm from one run per port (name_p<k>.npz).  deembed: {port: mm} moves a line port's plane
    toward the structure by that length, with the port's own measured line (V, I transfer, lossless).

    The undriven line ports are not 50 ohm loads: their lines run on into the PML, terminated in the model line's own Z
    (about 51.4 ohm for the 0.29/0.25 CPWG here), so a wave comes back into the structure from each.  With every port
    driven once, S = B A^-1 is exact whatever the terminations (S1b, 2026-11-26; S1's b/a ignored that wave, about
    0.014 of it: +-1.4 dB at -20 dB).  With some runs missing, b/a as before."""
    f, runs, A, B, _ = waves(name, ports, deembed)
    N = len(ports)
    S = np.zeros((len(f), N, N), complex)
    if all(k in runs for k in ports):
        Am = np.zeros((len(f), N, N), complex)
        Bm = np.zeros((len(f), N, N), complex)
        for j, k in enumerate(ports):
            for i, m in enumerate(ports):
                Am[:, i, j] = A[k][m]
                Bm[:, i, j] = B[k][m]
        return f, Bm @ np.linalg.inv(Am)
    for j, k in enumerate(ports):
        if k not in runs:
            continue
        for i, m in enumerate(ports):
            S[:, i, j] = B[k][m] / A[k][k]
    return f, S


def low_band(f, S, f_lo=0.25e9, f_hi=0.40e9, f_fit=1.5e9, order=3):
    """The DC-free pulse leaves too little energy below about 0.25 GHz for the FDTD's S-parameters (a land's S21 read
    +0.97 dB at 10 MHz; S1b, 2026-11-26).  There, each S_ij is replaced by a polynomial in j omega with real
    coefficients (S(-w) = S(w)*, so the response stays real at DC) fitted over f_hi-f_fit, cross-faded in over
    f_lo-f_hi.  The structures are electrically small there (under 0.03 wavelengths at 0.4 GHz)."""
    S = np.array(S, dtype=complex)
    m = (f >= f_hi) & (f <= f_fit)
    x = 2j * np.pi * f / (2 * np.pi * 1e9)                # j omega, in units of 2 pi GHz
    V = np.stack([x[m] ** k for k in range(order + 1)], axis=1)
    Vr = np.concatenate([V.real, V.imag])
    Vall = np.stack([x ** k for k in range(order + 1)], axis=1)
    w = np.clip((f - f_lo) / (f_hi - f_lo), 0, 1)
    w = 0.5 - 0.5 * np.cos(np.pi * w)
    out = S.copy()
    for i in range(S.shape[1]):
        for j in range(S.shape[2]):
            y = S[m, i, j]
            c, *_ = np.linalg.lstsq(Vr, np.concatenate([y.real, y.imag]), rcond=None)
            out[:, i, j] = w * S[:, i, j] + (1 - w) * (Vall @ c)
    return out


def write_touchstone(path, f, S, comment=""):
    """S (nf, N, N) at 50 ohm to a Touchstone file (scikit-rf); path without the .sNp extension."""
    import skrf
    nw = skrf.Network(frequency=skrf.Frequency.from_f(f, unit="hz"), s=S, z0=50, comments=comment)
    nw.write_touchstone(path, skrf_comment=False)
    return path + ".s%dp" % S.shape[1]
