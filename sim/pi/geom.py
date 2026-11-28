"""geom.py - the board's copper (from sim/pi/extract.py's JSON) as rasters and lists, for sim/pi/'s models.

    B = Board("build/pi/pod.json")
    g = B.grid(0.1)                      # cells of 0.1 mm over the outline's box
    m = B.mask(g, "GND", "In3.Cu")       # bool [ny, nx]: that net's zone fill (and its pads, via lands) on that layer
"""
import collections
import json
import math

import numpy as np
from PIL import Image, ImageDraw

import stack as S


class Grid:
    def __init__(self, x0, y0, nx, ny, h):
        self.x0, self.y0, self.nx, self.ny, self.h = x0, y0, nx, ny, h

    def px(self, x, y):
        """Board mm -> pixel coordinates (cell centres at integers)."""
        return (x - self.x0) / self.h - 0.5, (y - self.y0) / self.h - 0.5

    def ij(self, x, y):
        """The cell (row, column) holding board point (x, y)."""
        return int(math.floor((y - self.y0) / self.h)), int(math.floor((x - self.x0) / self.h))

    def xy(self, i, j):
        return self.x0 + (j + 0.5) * self.h, self.y0 + (i + 0.5) * self.h

    def inside(self, i, j):
        return 0 <= i < self.ny and 0 <= j < self.nx


class Board:
    def __init__(self, path):
        d = json.load(open(path))
        self.d = d
        self.layers = d["layers"]
        S.use(self.layers)                                  # the board's own stack (P31: six or eight layers)
        o = np.array([p for poly in d["outline"] for p in poly[0]])
        self.bbox = (o[:, 0].min(), o[:, 1].min(), o[:, 0].max(), o[:, 1].max())
        self.zones = collections.defaultdict(list)          # (net, layer) -> [poly]
        for z in d["zones"]:
            self.zones[(z["net"], z["layer"])].extend(z["polys"])
        self.tracks = collections.defaultdict(list)          # net -> [(layer, x1, y1, x2, y2, w)]
        for n, l, x1, y1, x2, y2, w in d["tracks"]:
            self.tracks[n].append((l, x1, y1, x2, y2, w))
        self.vias = collections.defaultdict(list)            # net -> [(x, y, drill, dia, top, bot)]
        for n, x, y, dr, dia, t, b in d["vias"]:
            self.vias[n].append((x, y, dr, dia, t, b))
        self.pads = collections.defaultdict(list)            # net -> [pad dict]
        self.pads_by_ref = collections.defaultdict(list)
        for p in d["pads"]:
            self.pads[p["net"]].append(p)
            self.pads_by_ref[p["ref"]].append(p)
        self.fps = {f["ref"]: f for f in d["fps"]}
        self.netnames = set(self.pads) | set(self.tracks) | set(self.vias) | set(n for n, l in self.zones)

    def net(self, name):
        """A net by its full name or its last path component ("ISNS_CML" for "/Control: .../ISNS_CML")."""
        if name in self.netnames:
            return name
        hits = [n for n in self.netnames if n.split("/")[-1] == name]
        if len(hits) != 1:
            raise KeyError("net %s: %s" % (name, hits or "not found"))
        return hits[0]

    def grid(self, h, margin=0.5):
        x0, y0, x1, y1 = self.bbox
        x0, y0 = x0 - margin, y0 - margin
        return Grid(x0, y0, int(math.ceil((x1 - x0 + margin) / h)), int(math.ceil((y1 - y0 + margin) / h)), h)

    # ---- rasters -------------------------------------------------------------------------------------------------
    @staticmethod
    def _poly(draw, g, ring, fill):
        pts = [g.px(x, y) for x, y in ring]
        if len(pts) >= 3:
            draw.polygon(pts, fill=fill, outline=fill)

    def raster_polys(self, g, polys):
        acc = np.zeros((g.ny, g.nx), bool)
        for rings in polys:
            im = Image.new("1", (g.nx, g.ny), 0)
            dr = ImageDraw.Draw(im)
            self._poly(dr, g, rings[0], 1)
            for hole in rings[1:]:
                self._poly(dr, g, hole, 0)
            acc |= np.asarray(im, bool)
        return acc

    def raster_outline(self, g):
        return self.raster_polys(g, self.d["outline"])

    def pad_on(self, p, layer):
        return layer in p["layers"]

    def mask(self, g, net, layer, zones=True, pads=True, vias=True, tracks=False, min_track=0.0):
        """Copper of one net on one layer.  Tracks are left out unless asked (the DC and AC models carry them as
        lines); min_track rasterises only tracks at least that wide."""
        im = Image.new("1", (g.nx, g.ny), 0)
        dr = ImageDraw.Draw(im)
        acc = np.zeros((g.ny, g.nx), bool)
        if zones and (net, layer) in self.zones:
            acc |= self.raster_polys(g, self.zones[(net, layer)])
        if pads:
            for p in self.pads.get(net, []):
                if self.pad_on(p, layer) and p["poly"]:
                    self._poly(dr, g, p["poly"], 1)
        if vias:
            li = S.LAYERS.index(layer)
            for x, y, drl, dia, t, b in self.vias.get(net, []):
                if S.LAYERS.index(t) <= li <= S.LAYERS.index(b):
                    cx, cy = g.px(x, y)
                    r = dia / 2 / g.h
                    dr.ellipse([cx - r, cy - r, cx + r, cy + r], fill=1)
        if tracks:
            for l, x1, y1, x2, y2, w in self.tracks.get(net, []):
                if l == layer and w >= min_track:
                    a, b = g.px(x1, y1), g.px(x2, y2)
                    dr.line([a, b], fill=1, width=max(1, int(round(w / g.h))))
                    r = w / 2 / g.h
                    for c in (a, b):
                        dr.ellipse([c[0] - r, c[1] - r, c[0] + r, c[1] + r], fill=1)
        acc |= np.asarray(im, bool)
        return acc

    def any_copper(self, g, layer, nets=None, tracks=True):
        """Every net's copper on a layer (for what a plane's cavity sees)."""
        acc = np.zeros((g.ny, g.nx), bool)
        names = set(n for (n, l) in self.zones if l == layer) | set(self.tracks) | set(self.pads)
        for n in (nets or names):
            acc |= self.mask(g, n, layer, tracks=tracks)
        return acc

    # ---- parts ---------------------------------------------------------------------------------------------------
    def parts_on(self, net):
        out = collections.defaultdict(list)
        for p in self.pads.get(net, []):
            out[p["ref"]].append(p)
        return out

    def two_pin(self, ref):
        """A two-terminal part's pads: {net: pad}."""
        return {p["net"]: p for p in self.pads_by_ref[ref]}
