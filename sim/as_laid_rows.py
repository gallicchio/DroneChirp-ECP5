#!/usr/bin/env python3
"""as_laid_rows.py - rows A-D of both channels as routed, through sim/integrated_filters/chains.py's own part models,
against chains.py's planned evaluation of the same chains and values.  It changes no value: it reports.

The planned evaluation (chains.evaluate, results.json "span"): balun pin 1, 1.5 mm of line, SW1, the row's planned lines
(filters_bank.row_lines: the jog plus half the fill, each end, for the row's switch spacing D_MM 21.5 mm), the chain
with 1 mm of 50 ohm CPWG between neighbouring parts and each LC section lumped (filters_bank.ladder_abcd: 0.15 pF of
pads a series node, 0.15 nH of via under each shunt arm, 0.20 nH of land on each inductor), SW2, 1 mm of line and the
planned stub section (filters_bank.stub_section), into 50 ohm, at 65 C.

As laid (this script), the same part models (the LTCC parts' S-parameters, notch_model's B8666, filters_bank's LC part
models with the same lands, the same switch model) on the copper sim/extract_rf.py reads off the routed board:
- every track piece on the spine, SW1's throw pin to SW2's, as a CPWG of its own length (necks included);
- each LC part's pads as 0.075 pF an 0402 pad (half the planned node's 0.15 pF, which lumps two) and 0.15 pF an 0603;
  none for the integrated parts (their vendor data has the pads);
- the line BETWEEN an LC section's series parts (lumped in the plan), and between the chain's parts (1 mm in the plan);
- each shunt arm's own copper (the line from the spine to the arm's first pad, and between its parts) as CPWG, its
  pads, and each part to ground through its own via (the planned 0.15 nH each, where the board has a via within
  1.2 mm of the pad; a PCT tank's two parts therefore each through their own via, as laid, not through a shared one);
- the balun-to-SW1 and SW2-to-LS1 lines as laid, and the stub section as laid (its lines, its inductors' pads, the
  printed stubs' own lengths off the board).
The bends are not modelled (90-degree corners on a 0.29 mm line, a few fF each).

    ~/.local/micromamba/envs/em/bin/python sim/as_laid_rows.py [--mc 200] [--board PATH]

Writes build/as_laid_rows.json and prints the table (each row: planned, then as laid in channels A and B).
"""
import argparse
import json
import math
import os
import re
import shutil
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for p in (HERE, os.path.join(HERE, "integrated_filters"), os.path.join(ROOT, "gen")):
    sys.path.insert(0, p)
import extract_rf as X          # noqa: E402  (its board reader and walker: read only)
import bank as BK               # noqa: E402
import chains as CH             # noqa: E402  (read only: its models, masks and metrics)
import filters_bank as FB       # noqa: E402
import rfparts as rp            # noqa: E402
import notch_model as NM        # noqa: E402

BUILD = os.path.join(ROOT, "build")
OUT = os.path.join(BUILD, "as_laid_rows.json")
COPY = os.path.join(BUILD, "as_laid_board.kicad_pcb")
ROWS_FILE = os.path.join(BUILD, "filter_rows_revb.json")
ROWBAND = {"A": ("A", "A-1"), "B": ("B", "B-1"), "C": ("C650", "C-7"), "D": ("D1500", "D-7")}
CH_REF = {"A": "2", "B": "3"}
ROW_DIGIT = {"A": 1, "B": 2, "C": 3, "D": 4}
C_PAD = {"0402": FB.C_NODE / 2, "0603": FB.C_NODE}      # a pad: half the planned two-pad node; an 0603 pad twice an 0402's
GND_REACH = 1.2
T = CH.T_ZONE
F = CH.F
# A test point's pick-off on the balun-to-SW1 line (round seven: the pod's FF A/B, 1 k to an MMCX): the resistor in
# series with what lies beyond it, the jack left open as in flight (its centre pin, the trace to it and the resistor's
# far pad, about 0.5 pF), or a 50 ohm instrument on it (TAP_LOADED, the lab case).  2026-11-25: 470 ohm into a 50 ohm
# port had cost 0.41 dB; 1 k open costs 0.02 dB at 100 MHz and 0.2 dB at 1 GHz.
TAP_FAR_PF = 0.5
TAP_LOADED = False
# Row D's first LFCV-1450+ (FL?401) by S1c's openEMS footprint (S2e, 2026-11-26): sim/em_lib/data/touchstone/fp_lfcv.s4p,
# four lumped pad-to-In1 ports (1 C?407.2, 2 FL?402.1, 3 FL?401.1, 4 FL?401.2; channel A's copper, channel B's a copy),
# the vendor .s2p across 3-4.  It replaces the walk from C?407.2's pad to FL?402.1's.  LFCV_EM None: the walk and the
# vendor files alone (chains' PAD_C: the board's pads taken as the test board's).  Otherwise dict(mode=..., c_fix=F,
# c_pad=F): "pins" takes Mini-Circuits' planes at the part's pins (no fixture pads in the file), "deembed" takes c_fix of
# TB-526+'s pad inside the file at each port of both LFCVs and removes it; both add FL?402.2's board pad (c_pad), the
# only LFCV pad the EM model leaves out.
LFCV_EM = None
LFCV_S4P = os.path.join(HERE, "em_lib", "data", "touchstone", "fp_lfcv.s4p")
# With LFCV_EM set, LFCG_EM True also puts S1b's fp_lfcg.s4p (FL2101 as laid: line ports LFCG_PLANE_MM beyond each
# pad's outer edge, the pins 3-4) at the row's LFCG on the GE0805C land (FL?101 itself; a labelled stand-in for
# FL?201, FL?304 and FL?403: the same land and a straight line in and out), the vendor file across 3-4 with LFCV_EM's
# mode for its planes (LFCV_EM["c_fix_lfcg"]: its pads are about 0.10 pF, fp_lfcg's pi fits).  The walk loses
# LFCG_PLANE_MM of line each side (Row.lfcg_trim; any shortfall is recorded).
LFCG_EM = False
LFCG_S4P = os.path.join(HERE, "em_lib", "data", "touchstone", "fp_lfcg.s4p")
LFCG_PLANE_MM = 0.31            # compact.json line_planes_mm: 1.99 / 2.01 mm from FL2101's centre; pads' edges 1.69 mm
# The coordinator's settings (2026-11-26) for the fix board's rerun and the ECP5's job 3: both hooks on, "deembed" the
# nominal (closest to the walk), "pins" the bound (sim/lfcv_em.py; PATH_MODEL 11.11).
LTCC_EM_MODES = {"deembed": dict(mode="deembed", c_fix=0.30e-12, c_fix_lfcg=0.10e-12, c_pad=0.30e-12),
                 "pins": dict(mode="pins", c_fix=0.0, c_pad=0.30e-12)}
LTCC_EM = dict(mode="off")


def use_ltcc_em(mode):
    """mode "deembed" | "pins" | "off": the LFCV and LFCG footprint hooks (LFCV_EM, LFCG_EM)."""
    global LFCV_EM, LFCG_EM
    LFCV_EM = dict(LTCC_EM_MODES[mode]) if mode != "off" else None
    LFCG_EM = mode != "off"
    LTCC_EM.clear()
    LTCC_EM.update(mode=mode, lfcv=os.path.basename(LFCV_S4P) if LFCG_EM else None,
                   lfcg=os.path.basename(LFCG_S4P) + " (FL?101; a stand-in for FL?201/304/403)" if LFCG_EM else None,
                   **({k: v for k, v in LFCV_EM.items() if k != "mode"} if LFCV_EM else {}))
_LFCV = {}


def _lfcv_s4p(path=None):
    path = path or LFCV_S4P
    if path not in _LFCV:
        vals, unit = [], 1e9
        for ln in open(path):
            ln = ln.split("!")[0].strip()
            if not ln:
                continue
            if ln.startswith("#"):
                t = ln[1:].upper().split()
                unit = {"HZ": 1.0, "KHZ": 1e3, "MHZ": 1e6, "GHZ": 1e9}.get(t[0], 1e9)
                assert "RI" in t and abs(float(t[t.index("R") + 1]) - 50.0) < 1e-9, path
                continue
            vals += [float(x) for x in ln.split()]
        a = np.array(vals).reshape(-1, 33)
        _LFCV[path] = (a[:, 0] * unit, (a[:, 1::2] + 1j * a[:, 2::2]).reshape(-1, 4, 4))
    return _LFCV[path]


def lfcv_vendor_abcd(val, dd, deembed_c):
    """The vendor LFCV's ABCD (its draws' scale and ground L), less deembed_c at each port."""
    m = CH.ltcc(val).abcd(F, T, dd.get("scale", 0.0), dd.get("lg", 0.0), (0.0, 0.0))
    if deembed_c:
        y = rp.shunt(-1j * 2 * np.pi * F * deembed_c)
        m = rp.cascade(y, m, y)
    return m


def lfcv_em_abcd(val, dd, path=None, c_fix=None):
    """C?407.2 to FL?402.1: fp_lfcv.s4p with the vendor LFCV across its ports 3-4 (path: another chip's .s4p, its
    ports 3-4 the pins, its vendor part val)."""
    fs, S = _lfcv_s4p(path)
    Si = np.zeros((len(F), 4, 4), complex)
    for i in range(4):
        for j in range(4):
            Si[:, i, j] = np.interp(F, fs, S[:, i, j].real) + 1j * np.interp(F, fs, S[:, i, j].imag)
    c = LFCV_EM["c_fix"] if c_fix is None else c_fix
    mv = lfcv_vendor_abcd(val, dd, c if LFCV_EM["mode"] == "deembed" else 0.0)
    s11, s21, s12, s22 = rp.s_params(mv)
    G = np.zeros((len(F), 2, 2), complex)                 # the vendor part as the load on ports 3 and 4
    G[:, 0, 0], G[:, 0, 1], G[:, 1, 0], G[:, 1, 1] = s11, s12, s21, s22
    e, i = [0, 1], [2, 3]
    See, Sei, Sie, Sii = Si[:, e][:, :, e], Si[:, e][:, :, i], Si[:, i][:, :, e], Si[:, i][:, :, i]
    Sr = See + Sei @ G @ np.linalg.solve(np.eye(2)[None] - Sii @ G, Sie)
    return FB.s_to_abcd(Sr[:, 0, 0], Sr[:, 0, 1], Sr[:, 1, 0], Sr[:, 1, 1])


def _ohms(v):
    v = str(v).strip().lower().replace("ohm", "")
    m = {"k": 1e3, "m": 1e6}.get(v[-1:], 1.0)
    return float(v[:-1] if v[-1:] in "km" else v) * m


# what is taken as laid; each can be put back to the plan, for the attribution (which piece of copper moves what)
LAID = dict(ends="laid", between="laid", internal="laid", arms="laid", pads="laid", vias="laid", io="laid")
OPT = dict(LAID)
EFFECT = {"ends": "the row's ends (SW1 pin to the chain, the chain to SW2)", "between": "the lines between the chain's parts",
          "internal": "the lines inside the LC sections (lumped in the plan)", "arms": "the shunt arms' own copper",
          "pads": "the shunt parts' own pads (the plan has a node's two)", "vias": "a via for each tank part (the plan: one a tank)",
          "io": "balun to SW1, SW2 to the stubs and the stub section"}


def zin(m, zl):
    """The impedance looking into ABCD m loaded by zl."""
    return (m[0][0] * zl + m[0][1]) / (m[1][0] * zl + m[1][1])


class Row:
    """One row of one channel: its chain (results.json), its parts by reference, and its copper as walked."""

    def __init__(self, bd, row, ch, res, rows_file, through):
        self.row, self.ch, self.h = row, ch, CH_REF[ch]
        self.band, self.cid = ROWBAND[row]
        r = [c for c in res["bands"][self.band] if c["id"] == self.cid][0]
        self.result = r
        self.chain = dict(id=r["id"], parts=[tuple(p) for p in r["parts"]], note=r["note"])
        self.lcs = {}
        for key, v in r["lc"].items():
            lc = CH.LC(key, v["values"])
            lc.parts = {n: FB.snap_one(n, lc.fam[n], x, band="any") for n, x in v["values"].items()}
            self.lcs[key] = lc
        # references as gen/levels.row_items numbers them (four digits: kind, channel, row, index over the row)
        rf = rows_file["rows"][row]
        assert rf["chain_id"] == self.cid, (row, rf["chain_id"], self.cid)
        self.emap, idx = {}, {"C": 0, "L": 0}
        n = ROW_DIGIT[row]
        for part in rf["chain"]:
            if part["kind"] != "lc":
                continue
            for e in part["fitted"]:
                k = e["name"][0]
                idx[k] += 1
                ref = "%s%s%d%02d" % (k, self.h, n, idx[k])
                self.emap[ref] = (part["section"], e["name"])
                lc = self.lcs[part["section"]]
                if "as laid" in part.get("source", ""):          # refitted through this model (sim/as_laid_fit.py)
                    lc.vals[e["name"]] = e["value"]
                    lc.parts[e["name"]] = FB.snap_one(e["name"], lc.fam[e["name"]], e["value"], band="any")
                    continue
                want = lc.vals[e["name"]]
                assert abs(e["value"] - want) <= 1e-3 * want, (ref, e["value"], want)
        p1, p2, _ = BK.CHANNELS[ch][row]
        self.sw_ports = (p1, p2)
        walk = bd.walk(("U%s06" % self.h, p1), ("U%s07" % self.h, p2), through)
        self.els, _ = X.describe(bd, walk)
        self.check_refs(bd)
        # each spine line's place: before the chain, after it, between two of its parts, or inside an LC section
        unit = lambda r: self.emap[r][0] if r in self.emap else r
        parts = [i for i, e in enumerate(self.els) if e["kind"] == "part"]
        self.cat = {}
        for i, e in enumerate(self.els):
            if e["kind"] != "line":
                continue
            before = [j for j in parts if j < i]
            after = [j for j in parts if j > i]
            if not before:
                self.cat[i] = "pre"
            elif not after:
                self.cat[i] = "post"
            else:
                a, b = unit(self.els[before[-1]]["refs"][0]), unit(self.els[after[0]]["refs"][0])
                self.cat[i] = "internal" if a == b and a in self.lcs else "between"
        self.plan_ends = FB.row_lines(CH.ROW.get(self.band, self.band), CH.D_MM, CH.lad_len_for(self.band, self.chain, self.lcs))

    def check_refs(self, bd):
        """Every LC part met on the walk is one of this row's, with the value the chain gives it."""
        seen = set()
        for e in self.els:
            refs = e["refs"] if e["kind"] == "part" else []
            if e["kind"] == "junction":
                stack = [s.get("tree", {}) for s in e["shunts"]]
                while stack:
                    t = stack.pop()
                    if t.get("ref"):
                        refs = refs + [t["ref"]]
                    stack += t.get("next", [])
            for ref in refs:
                if ref[0] in "CL" and ref not in self.emap:
                    raise SystemExit("%s%s: %s on the row is not one of its chain's parts" % (self.ch, self.row, ref))
                seen.add(ref)
        missing = set(self.emap) - seen
        if missing:
            raise SystemExit("%s%s: the chain's %s were not met on the walk" % (self.ch, self.row, sorted(missing)))

    # ---- part impedances, with Monte Carlo draws -------------------------------------------------------------------
    def z_part(self, ref, d):
        key, name = self.emap[ref]
        lc = self.lcs[key]
        dd = d.get(key, {})
        v = lc.vals[name] * dd.get("scales", {}).get(name, 1.0)
        if name[0] == "L":
            v = (v + dd.get("land", CH.LAND_NOM)) * (1 + CH.L_TC * (T - 25.0))
        dcr = (lc.parts or {}).get(name, {}).get("dcr")
        return FB.part_model(name, lc.fam[name], dcr)(v).z(F)

    def pad_c(self, ref, d):
        key, name = self.emap[ref]
        size = "0603" if self.lcs[key].fam[name] in ("LQW18AN", "LQW18CN") else "0402"
        return C_PAD[size] * d.get(key, {}).get("pad", 1.0)

    def l_gnd(self, ref, vias, d):
        key, _ = self.emap[ref]
        near = [v for v in vias if v["edge_mm"] <= GND_REACH]
        if not near:
            self.no_via.add(ref)
        return FB.L_VIA * d.get(key, {}).get("via", 1.0)

    def z_tree(self, t, d, board, via=True):
        """A shunt arm from its first part's line-side pad: the part, then ground or the far net's parts."""
        w = 2 * np.pi * F
        ref = t["ref"]
        z = self.z_part(ref, d)
        pads = OPT["pads"] == "laid"
        if t.get("end") == "GND":
            z_beyond = 1j * w * self.l_gnd(ref, t.get("gnd_vias", []), d) if via else 0.0
        else:
            kids_ = t.get("next", [])
            shared = OPT["vias"] != "laid" and kids_ and all(c.get("end") == "GND" for c in kids_)
            y = 1j * w * self.pad_c(ref, d) * pads              # the part's far pad
            for c in kids_:                                      # the copper on to each next part, its pad, the part
                arm = 1.0 / (1j * w * self.pad_c(c["ref"], d) * pads + 1.0 / self.z_tree(c, d, board, via=not shared))
                y = y + 1.0 / zin(FB.cpwg(F, (c.get("copper_mm") or 0.0) * (OPT["arms"] == "laid"), board), arm)
            z_beyond = 1.0 / y + (1j * w * FB.L_VIA * d.get(self.emap[ref][0], {}).get("via", 1.0) if shared else 0.0)
        return z + z_beyond

    def lfcv_span(self):
        """(first index replaced, FL?401's index, FL?402's index) for LFCV_EM, or None if the row has no LFCV pair."""
        lf = [i for i, e in enumerate(self.els) if e["kind"] == "part" and e["values"][0] == "LFCV-1450+"]
        if len(lf) < 2:
            return None
        i1 = lf[0]
        i0 = max(j for j in range(i1) if self.els[j]["kind"] == "pad" and self.els[j]["ref"] != self.els[i1]["refs"][0])
        return i0, i1, lf[1]

    def lfcg_trim(self):
        """(the LFCG part's index, {line index: length left}, mm of model line the walk lacks) for LFCG_EM, or None."""
        lg = [i for i, e in enumerate(self.els) if e["kind"] == "part" and e["values"][0].startswith("LFCG-")]
        if not lg:
            return None
        i = lg[0]
        trims, short = {}, 0.0
        for step in (-1, 1):
            need, j = LFCG_PLANE_MM, i + 2 * step              # past the part's own pad
            while need > 1e-9 and 0 <= j < len(self.els) and self.els[j]["kind"] in ("line", "bend"):
                if self.els[j]["kind"] == "line":
                    cut = min(need, self.els[j]["len_mm"])
                    trims[j] = self.els[j]["len_mm"] - cut
                    need -= cut
                j += step
            short += need
        return i, trims, short

    def abcd(self, d=None, board=1.0):
        """SW1's throw pin to SW2's, as laid."""
        d = d or {}
        w = 2 * np.pi * F
        self.no_via = set()
        mats = []
        placed = False                                     # the plan's length already put in this gap between parts
        span = self.lfcv_span() if LFCV_EM else None
        lgt = self.lfcg_trim() if (LFCV_EM and LFCG_EM) else None
        if lgt:
            self.lfcg_short_mm = lgt[2]
        for i, e in enumerate(self.els):
            k = e["kind"]
            if lgt and abs(i - lgt[0]) <= 1:                # S2e: the LFCG and its pads by fp_lfcg.s4p
                if i == lgt[0]:
                    m = lfcv_em_abcd(e["values"][0], d.get(e["refs"][0], {}), LFCG_S4P,
                                     LFCV_EM.get("c_fix_lfcg", LFCV_EM["c_fix"]))
                    if lgt[2] > 1e-9:                          # model line the walk lacks: taken out again
                        m = rp.cascade(m, np.linalg.inv(FB.cpwg(F, lgt[2], board).transpose(2, 0, 1)).transpose(1, 2, 0))
                    mats.append(m)
                    placed = False
                continue
            if lgt and k == "line" and i in lgt[1]:
                mats.append(FB.cpwg(F, lgt[1][i], board))
                continue
            if span and span[0] <= i < span[2]:            # S2e: C?407.2 to FL?402.1 by fp_lfcv.s4p
                if i == span[0]:
                    fl = self.els[span[1]]
                    mats.append(lfcv_em_abcd(fl["values"][0], d.get(fl["refs"][0], {})))
                continue
            if span and i == span[2]:                      # FL?402: the vendor file (de-embedded), then its out pad
                dd = d.get(e["refs"][0], {})
                mats.append(lfcv_vendor_abcd(e["values"][0], dd,
                                             LFCV_EM["c_fix"] if LFCV_EM["mode"] == "deembed" else 0.0))
                mats.append(rp.shunt(1j * w * LFCV_EM["c_pad"]))
                placed = False
                continue
            if k == "part":
                placed = False
            if k == "line":
                c = self.cat[i]
                if OPT["ends" if c in ("pre", "post") else c] == "laid":
                    mats.append(FB.cpwg(F, e["len_mm"], board))
                elif c != "internal" and not placed:      # the plan's length, once a gap
                    L = self.plan_ends[0] if c == "pre" else self.plan_ends[1] if c == "post" else CH.LINE_MM
                    mats.append(FB.cpwg(F, L, board))
                    placed = True
            elif k == "pad" and e["ref"] in self.emap:
                mats.append(rp.shunt(1j * w * self.pad_c(e["ref"], d)))
            elif k == "junction":
                y = np.zeros(len(F), complex)
                for s in e["shunts"]:
                    t = s.get("tree")
                    if not t or t["ref"] not in self.emap:
                        continue
                    arm = 1.0 / (1j * w * self.pad_c(t["ref"], d) * (OPT["pads"] == "laid") + 1.0 / self.z_tree(t, d, board))
                    y = y + 1.0 / zin(FB.cpwg(F, (s.get("copper_mm") or 0.0) * (OPT["arms"] == "laid"), board), arm)
                mats.append(rp.shunt(y))
            elif k == "part":
                refs = e["refs"]
                if refs[0] in self.emap:
                    z = 1.0 / sum(1.0 / self.z_part(r, d) for r in refs)
                    mats.append(rp.series(z))
                else:
                    val = e["values"][0]
                    dd = d.get(refs[0], {})
                    if val == "B8666":
                        mats.append(CH.notch_abcd("B8666", F, T, dd))
                    else:
                        mats.append(CH.ltcc(val).abcd(F, T, dd.get("scale", 0.0), dd.get("lg", 0.0), dd.get("pads", (0.0, 0.0))))
            elif k in ("unrouted", "chip"):
                raise SystemExit("%s%s: %s on the row" % (self.ch, self.row, e))
        return rp.cascade(*mats)

    def geometry(self):
        """The row's copper against the plan's: lines before, between and after the chain's parts, inside the LC
        sections, the arms' copper and the shunt parts' vias."""
        parts = [i for i, e in enumerate(self.els) if e["kind"] == "part"]
        lines = lambda a, b: sum(e["len_mm"] for e in self.els[a:b] if e["kind"] == "line")
        pre, post = lines(0, parts[0]), lines(parts[-1], len(self.els))
        # between consecutive chain elements: an LC section is one element (its internal lines apart)
        units = []
        for i in parts:
            r = self.els[i]["refs"][0]
            u = self.emap[r][0] if r in self.emap else r
            if not units or units[-1][0] != u:
                units.append([u, i, i])
            else:
                units[-1][2] = i
        between = [round(lines(a[2], b[1]), 2) for a, b in zip(units, units[1:])]
        internal = {u: round(lines(a, b), 2) for u, a, b in units if u in self.lcs}
        arms, vias, nvia = [], [], 0
        for e in self.els:
            if e["kind"] == "junction":
                for s in e["shunts"]:
                    if s.get("tree", {}).get("ref") in self.emap:
                        arms.append(s.get("copper_mm") or 0.0)
                    stack = [s.get("tree", {})]
                    while stack:
                        t = stack.pop()
                        if t.get("end") == "GND":
                            nvia += 1
                            vias.append(min([v["edge_mm"] for v in t.get("gnd_vias", [])] or [None]))
                        stack += t.get("next", [])
        plan_a, plan_b = FB.row_lines(CH.ROW.get(self.band, self.band), CH.D_MM, CH.lad_len_for(self.band, self.chain, self.lcs))
        return dict(sw1_to_chain_mm=round(pre, 2), chain_to_sw2_mm=round(post, 2), between_parts_mm=between,
                    lc_internal_line_mm=internal, arm_copper_mm=[round(min(arms), 2), round(max(arms), 2)] if arms else None,
                    arms=len(arms), ground_pads=nvia, via_edge_mm=[round(min(v for v in vias if v is not None), 2),
                                                                   round(max(v for v in vias if v is not None), 2)] if vias else None,
                    bends=sum(1 for e in self.els if e["kind"] == "bend"),
                    total_line_mm=round(lines(0, len(self.els)), 2),
                    planned=dict(each_end_mm=round(plan_a, 2), between_parts_mm=CH.LINE_MM, lc_internal_line_mm=0.0,
                                 arm_copper_mm=0.0, total_line_mm=round(plan_a + plan_b + CH.LINE_MM * (len(self.chain["parts"]) - 1), 2)))


class Ends:
    """A channel's balun-to-SW1 line and SW2-to-LS5 stub section, as laid."""

    def __init__(self, bd, ch):
        h = CH_REF[ch]
        self.ch = ch
        self.in_els, _ = X.describe(bd, bd.walk(("T%s01" % h, "1"), ("U%s06" % h, BK.SW_RFC), {}))
        att = "U%s04" % h
        stop = next(((att, n) for (r, n) in bd.B["pads"] if r == att and n in ("5", "14")
                     and bd.net((att, n)) != "GND" and any(k[0].startswith("R") for k in bd.of[bd.net((att, n))])), None)
        tail = bd.walk(("U%s07" % h, BK.SW_RFC), stop, {})
        els, _ = X.describe(bd, tail)
        ls = [i for i, e in enumerate(els) if e["kind"] == "part" and e["refs"][0].startswith("L")][:5]
        self.ls_refs = [els[i]["refs"][0] for i in ls]
        self.tail_els = els[:ls[-1] + 2]                     # through LS5's far pad, as the plan's section ends
        self.stubs = []
        for e in self.tail_els:
            if e["kind"] == "junction":
                for s in e["shunts"]:
                    if s.get("stub"):
                        self.stubs.append(dict(ref=s["stub"]["ref"], len_mm=s["stub"]["len_mm"], w_mm=s["stub"]["w_mm"],
                                               copper_mm=s.get("copper_mm")))

    def line_in(self, board=1.0):
        """The line, and any resistive pick-off hung on it (a test point's tap), as TAP_FAR_PF / TAP_LOADED say."""
        w = 2 * np.pi * F
        out = []
        for e in self.in_els:
            if e["kind"] == "line":
                out.append(FB.cpwg(F, e["len_mm"], board))
            elif e["kind"] == "junction":
                for s in e.get("shunts") or []:
                    t = s.get("tree") or {}
                    jack = any(k in str(n.get("footprint", "")) for n in t.get("next") or [] for k in ("MMCX", "U.FL", "SMA"))
                    if str(t.get("ref", "")).startswith("R") and t.get("value") and jack:   # a resistor to a test jack
                        far = 50.0 + 0j * w if TAP_LOADED else 1 / (1j * w * TAP_FAR_PF * 1e-12)
                        out.append(rp.shunt(1 / (_ohms(t["value"]) + far)))
        return rp.cascade(*out)

    def tail(self, board=1.0, sec=None):
        sec = sec or {}
        w = 2 * np.pi * F
        b = FB.board_of(board)
        z_n, e_n, _, _ = FB.cpwg_params(1.0)
        z_b, e_b, _, _ = FB.cpwg_params(b)
        er = FB.hb.ER_EFF * e_b / e_n
        z_stub = FB.hb.STUB_Z * z_b / z_n
        dl = b["etch_mm"] * 1e-3
        beta = 2 * np.pi * F * np.sqrt(er) / 299792458.0
        parts = {r: FB.STUB_PARTS[k] for k, r in enumerate(self.ls_refs)}
        mats = []
        for e in self.tail_els:
            k = e["kind"]
            if k == "line":
                mats.append(FB.cpwg(F, e["len_mm"], board))
            elif k == "pad" and e["ref"] in parts:
                mats.append(rp.shunt(1j * w * C_PAD["0402"] * sec.get("pad", 1.0)))
            elif k == "part" and e["refs"][0] in parts:
                p = parts[e["refs"][0]]
                v = p["value"] * (sec.get("scales") or {}).get(p["name"], 1.0)
                mats.append(rp.series(rp.Inductor(v, p["srf"], p["q"]).z(F)))
            elif k == "junction":
                y = np.zeros(len(F), complex)
                for s in e["shunts"]:
                    if s.get("stub"):
                        ys = FB.stub_y(F, s["stub"]["len_mm"] * 1e-3 + dl, beta, z_stub)
                        y = y + 1.0 / zin(FB.cpwg(F, s.get("copper_mm") or 0.0, board), 1.0 / ys)
                mats.append(rp.shunt(y))
        return rp.cascade(*mats)

    def geometry(self):
        ls = [i for i, e in enumerate(self.tail_els) if e["kind"] == "part"]
        first = ls[0]
        return dict(balun_to_sw1_mm=round(sum(e["len_mm"] for e in self.in_els if e["kind"] == "line"), 2),
                    sw2_to_ls1_mm=round(sum(e["len_mm"] for e in self.tail_els[:first] if e["kind"] == "line"), 2),
                    stubs=[dict(s, planned_len_mm=round(FB.hb.stub_len(fs) * 1e3, 2)) for s, fs in zip(self.stubs, FB.STUB_F)],
                    planned=dict(balun_to_sw1_mm=FB.LINE_BALUN_SW1_MM, sw2_to_ls1_mm=FB.LINE_SW2_LS1_MM))


def io(ends, board, sec):
    if OPT["io"] == "laid":
        return ends.line_in(board), ends.tail(board, sec)
    return FB.cpwg(F, FB.LINE_BALUN_SW1_MM, board), FB.tail_abcd(F, board, sec)


def span_laid(row, ends, d=None, board=1.0, sw1=None, sw2=None, sec=None):
    band = CH.ROW.get(row.band, row.band)
    a, b = io(ends, board, sec)
    return rp.cascade(a, FB.sw_on_abcd(F, FB.ROWS[band][1], sw1, 1, T), row.abcd(d, board),
                      FB.sw_on_abcd(F, FB.ROWS[band][2], sw2, 2, T), b)


def base_laid(row, ends, board=1.0, sw1=None, sw2=None, sec=None):
    """The same path with the row all line: SW1's pin to SW2's as long as the row's copper and parts' pitch."""
    band = CH.ROW.get(row.band, row.band)
    L = sum(e["len_mm"] for e in row.els if e["kind"] == "line") + sum(e.get("pitch_mm") or 0.0 for e in row.els
                                                                          if e["kind"] == "part")
    if all(OPT[k] != "laid" for k in ("ends", "between", "internal")):
        L = None                                          # the plan's own base (chains.base_span's row all line)
    if L is None and OPT["io"] != "laid":
        return CH.base_span(F, row.band, CH.lad_len_for(row.band, row.chain, row.lcs), sw1, sw2, board, sec)
    if L is None:
        a_, b_ = row.plan_ends
        L = a_ + b_ + CH.lad_len_for(row.band, row.chain, row.lcs)
    a, b = io(ends, board, sec)
    return rp.cascade(a, FB.sw_on_abcd(F, FB.ROWS[band][1], sw1, 1, T), FB.cpwg(F, L, board),
                      FB.sw_on_abcd(F, FB.ROWS[band][2], sw2, 2, T), b)


def figures(band, g, base):
    m = CH.metrics(F, band, g, base=base)
    sel = CH.sel
    out = dict(mean_loss_db=m["mean_loss_db"], flatness_db=m["flatness_db"], hi=m.get("hi_1400_1427"),
               masks=[dict(band_mhz=x["band_mhz"], kind=x["kind"], asked=x["asked"], value=x["value"]) for x in m["masks"]],
               points=m["points"])
    return out


def draws(rng, row):
    """A board's draws, as chains.draw_chain makes them, by section key (LC) and by reference (integrated parts)."""
    d = {key: lc.draw(rng) for key, lc in row.lcs.items()}
    for e in row.els:
        if e["kind"] == "part" and e["refs"][0] not in row.emap:
            ref, val = e["refs"][0], e["values"][0]
            if val == "B8666":
                x = NM.draw(rng, ["B8666"])["B8666"]
                x["refl"] = 0.0
                lo, hi = CH.NOTCH_TC["B8666"]
                x["df"] += (rng.uniform(lo, hi) - NM.PARTS["B8666"]["tcf_ppm"]) * 1e-6 * (T - 25.0) * 1590.0
                d[ref] = x
            else:
                sg = CH.PART_SIGMA.get(val, CH.LTCC_SIGMA)
                d[ref] = dict(scale=float(np.clip(rng.normal(0, sg), -2.5 * sg, 2.5 * sg)), lg=rng.uniform(0, CH.LG_MAX),
                              pads=(rng.uniform(*CH.PAD_C), rng.uniform(*CH.PAD_C)))
    return d


def mc(row, ends, n, seed=11):
    rng = np.random.default_rng(seed)
    rows = []
    for _ in range(n):
        d = draws(rng, row)
        board = FB.vary_board(rng)
        sw1, sw2 = FB.vary_sw(rng), FB.vary_sw(rng)
        sec = FB.vary_section(rng, board["pad_board"])
        g = CH.db(rp.s_params(span_laid(row, ends, d, board, sw1, sw2, sec))[1])
        b = CH.db(rp.s_params(base_laid(row, ends, board, sw1, sw2, sec))[1])
        rows.append(CH.metrics(F, row.band, g, base=b))
    out = []
    for k in range(len(rows[0]["masks"])):
        v = np.array([r["masks"][k]["value"] for r in rows])
        out.append(dict(p2_5=round(float(np.percentile(v, 2.5)), 2), worst=round(float(np.min(v)), 2)))
    ml = np.array([r["mean_loss_db"] for r in rows])
    return dict(n=n, masks=out, mean_loss_db=[round(float(np.percentile(ml, 2.5)), 2), round(float(np.percentile(ml, 97.5)), 2)])


LINE = dict(model="design")


def use_built_line():
    """Every CPWG piece on the as-built line (S2b, 2026-11-26): path_model.LineModel("built"), scaled to sim/em_lib's
    field solve with JLCPCB's mask (52.9 ohm, eeff 3.22 at 3 GHz) with er(f) and each board's spreads, in place of
    filters_bank's design line (rf_lines' closed form, which moved when S1 corrected cpwg_z0 on 2026-11-26).  It
    replaces filters_bank's cpwg, cpwg_params and cpwg_alpha_db_m for this process, so the planned spans recomputed
    here (chains.py) and tx_path_12g.py use it too; results.json keeps the design-time figures."""
    import path_model as PM
    import rf_lines
    LM = PM.LineModel("built")
    f_ref = np.array([PM.LIB["f"]])

    def full(x):
        b = dict(PM.NOMINAL)
        if isinstance(x, dict):
            b.update({k: v for k, v in x.items() if k in b})
        else:
            b["er"] = rf_lines.ER * x
        return b

    def cpwg(f, mm, er_scale=1.0):
        f = np.atleast_1d(np.asarray(f, float))
        z, g = LM.zg(f, FB.CPW_W, FB.CPW_S, full(er_scale))
        gl = g * mm * 1e-3
        ch, sh = np.cosh(gl), np.sinh(gl)
        return np.array([[ch, z * sh], [sh / z, ch]])

    def cpwg_params(x=1.0):
        b = full(x)
        z, g = LM.zg(f_ref, FB.CPW_W, FB.CPW_S, b)
        za, q, dz = PM.geo(FB.CPW_W + 2 * b["etch_mm"], FB.CPW_S - 2 * b["etch_mm"], rf_lines.H * b["h_scale"], b["t_cu_mm"])
        return float(z[0].real), float((g[0].imag * PM.C0 / (2 * np.pi * f_ref[0])) ** 2), b["er"], dz

    def cpwg_alpha_db_m(f, x=1.0):
        z, g = LM.zg(np.atleast_1d(np.asarray(f, float)), FB.CPW_W, FB.CPW_S, full(x))
        return 8.686 * g.real

    FB.cpwg, FB.cpwg_params, FB.cpwg_alpha_db_m = cpwg, cpwg_params, cpwg_alpha_db_m
    LINE.update(model="built", z_3ghz=PM.LIB["z"], eeff_3ghz=PM.LIB["eeff"], src=PM.LIB["src"])
    if STUB_LOSS:
        use_stub_loss()


# S2d (approved 2026-11-26): the printed stubs are pieces of the built line, so they take its dielectric loss with it.
# Every post-layout model calls use_built_line(); set STUB_LOSS = False before it to compare with the lossless stubs.
STUB_LOSS = True


def use_stub_loss(tand=None):
    """The stubs' dielectric loss on (filters_bank.STUB_TAND = STUB_TAND_BUILT, 0.018): FB.stub_section and Ends.tail
    take it through FB.stub_y."""
    FB.STUB_TAND = FB.STUB_TAND_BUILT if tand is None else tand
    LINE.update(stub_tand=FB.STUB_TAND)


# S2d (2026-11-26): the stub section's inductors follow the board.  The pod's (filters_bank.STUB_PARTS, 3.75 Gb/s:
# 1.3/2.2/2.2/2.2/1.3 nH) or the ECP5 board's 5 Gb/s set (DroneChirp-ECP5 sim/stubs_5g.py and build/stubs_5g.json:
# 2.4/3.3/3.3/3.0/2.4 nH, stubs at 4.97/6.82/6.82/8.18 GHz).  Ends.tail takes the stubs' lengths off the board, but the
# inductors' values from FB.STUB_PARTS, so a run on the ECP5 board's copper must switch them (use_stub_parts).
_POD_STUBS = (list(FB.STUB_PARTS), list(FB.STUB_F))
STUBS = dict(set="pod")


def stub_set_of(board_path):
    """'ecp5' if the board's printed stubs are the 5 Gb/s set (footprint Stub_4.97GHz ...), 'pod' if the 3.75 Gb/s
    set (Stub_4.4GHz ...); read from the footprints' names."""
    fs = set(re.findall(r'footprint "(?:[^":]*:)?Stub_([\d.]+)GHz"', open(board_path).read()))
    if fs and fs <= {"4.97", "6.82", "8.18"}:
        return "ecp5"
    if fs and fs <= {"4.4", "5.1", "5.9", "7.2"}:
        return "pod"
    raise ValueError("%s: stub footprints %s match neither set" % (board_path, sorted(fs)))


def use_stub_parts(which):
    """Put the stub section's inductors (and planned stub frequencies) in place: 'pod' or 'ecp5'.  FB.STUB_PARTS and
    FB.STUB_F are set in place, so Ends.tail, FB.stub_section and FB.vary_section (the Monte Carlo's tolerances) take
    them."""
    if which == "pod":
        FB.STUB_PARTS[:], FB.STUB_F[:] = _POD_STUBS[0], _POD_STUBS[1]
    elif which == "ecp5":
        root = ROOT if os.path.basename(ROOT) == "DroneChirp-ECP5" else os.path.join(os.path.dirname(ROOT), "DroneChirp-ECP5")
        sys.path.insert(0, os.path.join(root, "sim"))
        import stubs_5g as S5
        d = json.load(open(os.path.join(root, "build", "stubs_5g.json")))["ecp5_5g"]
        FB.STUB_PARTS[:] = S5.parts_for(d["inductors_nh"][0], d["inductors_nh"][1:4])
        FB.STUB_F[:] = [x * 1e9 for x in d["stub_f_ghz"]]
    else:
        raise ValueError(which)
    STUBS.update(set=which, inductors_nh=[round(e["value"] * 1e9, 2) for e in FB.STUB_PARTS],
                 stub_f_ghz=[round(x / 1e9, 3) for x in FB.STUB_F])


PADS = dict(model="design", c_0402_pf=C_PAD["0402"] * 1e12, c_0603_pf=C_PAD["0603"] * 1e12)


def use_em_pads():
    """Each pad at S1b's openEMS value (S2c, 2026-11-26): sim/em_lib/data/compact.json "footprints", the series lands
    with the part absent, de-embedded to the pads' outer edges (where extract_rf's lines stop): 0.102 pF an 0402 pad,
    0.222 pF an 0603 (In1 0.21 mm below, the pour 0.25 mm off, mask), against the design's 0.075 / 0.15.  C_PAD is
    changed in place, so every user of it (the rows, the stub section, tx_path_12g's walked pads) takes it."""
    d = json.load(open(os.path.join(HERE, "em_lib", "data", "compact.json")))["footprints"]
    C_PAD["0402"] = d["0402"]["open"]["fit"]["C1_pF"] * 1e-12
    C_PAD["0603"] = d["0603"]["open"]["fit"]["C1_pF"] * 1e-12
    PADS.update(model="em (sim/em_lib/data/compact.json footprints, open)", c_0402_pf=C_PAD["0402"] * 1e12,
                c_0603_pf=C_PAD["0603"] * 1e12)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mc", type=int, default=200)
    ap.add_argument("--pads", choices=("em", "design"), default="em",
                    help="em: S1b's openEMS pad capacitance (use_em_pads); design: C_NODE / 2 an 0402 pad")
    ap.add_argument("--board", default=os.path.join(ROOT, "hardware", "DroneChirp-TXR.kicad_pcb"))
    ap.add_argument("--rows-file", default=ROWS_FILE, help="the rows' values (default: tools/make_rows_revb.py's)")
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--copy", default=None, help="(S4) the working copy of --board (default build/as_laid_board."
                    "kicad_pcb, the shared default: give a run on another board its own)")
    ap.add_argument("--line", choices=("built", "design"), default="built",
                    help="built: S1's field-solved line (path_model.LineModel); design: filters_bank's closed form")
    ap.add_argument("--ltcc-em", choices=("deembed", "pins", "off"), default="deembed",
                    help="the LTCC filters by their openEMS footprints (S2e; coordinator: deembed nominal, pins bound)")
    a = ap.parse_args()
    use_ltcc_em(a.ltcc_em)
    if a.line == "built":
        use_built_line()
    if a.pads == "em":
        use_em_pads()
    global COPY
    if a.copy:
        COPY = os.path.abspath(a.copy)
    shutil.copy2(a.board, COPY)
    bd = X.Board(COPY)
    import path_model
    path_model.set_stack(bd.B["stack"])             # (P31; S4) the vias' barrels on the board's own stack
    res = json.load(open(os.path.join(HERE, "integrated_filters", "results.json")))
    rows_file = json.load(open(a.rows_file))
    through = {}
    for ref, fp in bd.B["fps"].items():
        if fp["value"] in BK.INLINE_PARTS:
            i, o = BK.INLINE_PARTS[fp["value"]]
            through[ref] = {i: o, o: i}
    ends = {ch: Ends(bd, ch) for ch in ("A", "B")}
    out = dict(board=os.path.relpath(a.board, ROOT), board_mtime=os.path.getmtime(a.board), ltcc_em=dict(LTCC_EM),
               note=__doc__.split("\n\n")[0],
               line=dict(LINE), pads=dict(PADS),
               ends={ch: e.geometry() for ch, e in ends.items()}, rows={})
    for row in BK.ORDER:
        entry = {}
        for ch in ("A", "B"):
            R = Row(bd, row, ch, res, rows_file, through)
            if ch == "A":
                # the planned evaluation, recomputed here (chains.evaluate's nominal span) and as results.json has it
                lad = CH.lad_len_for(R.band, R.chain, R.lcs)
                m = CH.chain_abcd(F, R.band, R.chain, R.lcs)
                g = CH.db(rp.s_params(CH.span_abcd(F, R.band, m, lad))[1])
                base = CH.db(rp.s_params(CH.base_span(F, R.band, lad))[1])
                entry["planned"] = figures(R.band, g, base)
                entry["planned_results_json"] = dict(mean_loss_db=R.result["span"]["mean_loss_db"],
                                                     masks=[x["value"] for x in R.result["span"]["masks"]],
                                                     mc_worst=[x["worst"] for x in R.result["mc"]["span"]["masks"]],
                                                     mc_p2_5=[x["p2_5"] for x in R.result["mc"]["span"]["masks"]])
                entry["chain"] = R.cid
                entry["band"] = R.band
            if ch == "A":                     # attribution: the plan through this code, then each piece as laid alone
                attr = {}
                for name in ["none"] + list(LAID):
                    OPT.update({k: "plan" for k in LAID})
                    if name != "none":
                        OPT[name] = "laid"
                    g = CH.db(rp.s_params(span_laid(R, ends[ch]))[1])
                    b = CH.db(rp.s_params(base_laid(R, ends[ch]))[1])
                    attr[name] = figures(R.band, g, b)
                OPT.update(LAID)
                entry["attribution_A"] = attr
            g = CH.db(rp.s_params(span_laid(R, ends[ch]))[1])
            b = CH.db(rp.s_params(base_laid(R, ends[ch]))[1])
            fig = figures(R.band, g, b)
            fig["geometry"] = R.geometry()
            fig["no_via_near"] = sorted(R.no_via)
            if a.mc:
                fig["mc"] = mc(R, ends[ch], a.mc)
            entry["laid_" + ch] = fig
            print("row %s ch %s done" % (row, ch), flush=True)
        out["rows"][row] = entry
    out["rows_file"] = os.path.relpath(a.rows_file, ROOT)
    json.dump(out, open(a.out, "w"), indent=1, default=float)
    report(out)
    print("wrote", os.path.relpath(a.out, ROOT))


def report(out):
    for row, e in out["rows"].items():
        print("\nrow %s (%s, %s)" % (row, e["chain"], e["band"]))
        cols = [("planned", e["planned"], None)] + [("laid " + ch, e["laid_" + ch], e["laid_" + ch].get("mc")) for ch in "AB"]
        for name, f, m in cols:
            hi = f.get("hi")
            print("  %-8s mean loss %5.2f dB  flatness %s  HI %s" % (name, f["mean_loss_db"], f["flatness_db"],
                                                                    "%.2f dB min, %.3f ptp" % (hi["min"], hi["ptp"]) if hi else "-"))
            for k, x in enumerate(f["masks"]):
                extra = ""
                if m:
                    extra = "   MC worst %.2f, p2.5 %.2f" % (m["masks"][k]["worst"], m["masks"][k]["p2_5"])
                elif name == "planned":
                    pr = e["planned_results_json"]
                    extra = "   results.json %.2f, MC worst %.2f, p2.5 %.2f" % (pr["masks"][k], pr["mc_worst"][k], pr["mc_p2_5"][k])
                print("      %-5s %7.1f-%-7.1f MHz %7.2f dB%s%s" % (x["kind"], x["band_mhz"][0], x["band_mhz"][1], x["value"],
                                                                 " (asked %g)" % x["asked"] if x["asked"] is not None else "", extra))
        at = e.get("attribution_A")
        if at:
            print("  attribution (channel A; the plan through this code, then one piece as laid with the rest as planned):")
            for name, f in at.items():
                print("      %-9s mean %5.2f  flat %-14s %s  %s" % (name, f["mean_loss_db"], f["flatness_db"],
                                                         " ".join("%7.2f" % x["value"] for x in f["masks"]),
                                                         EFFECT.get(name, "everything as planned")))
        for ch in "AB":
            print("  geometry %s: %s" % (ch, json.dumps(e["laid_" + ch]["geometry"])))


if __name__ == "__main__":
    main()
