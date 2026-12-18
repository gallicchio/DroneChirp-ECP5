#!/usr/bin/env python3
"""thermal_layout.py - where the heaters, their transistors and the loop sensors should go, so that the parts that
set the signal hold the temperature they had at the lab calibration when the pod flies.

The plate is sim/thermal.py's (its assemble(): the outline, slots, bridges and zone from gen/outline.py, the parts
from build/placement.json), kept as a matrix and factorised once per case.  The matrix is symmetric, so by
reciprocity the temperature at a point due to one watt anywhere is the field that one watt AT that point makes: one
solve per observation point (each critical part, every place a TMP117 fits) gives its response to a heater at every
place a heater fits (a box mean of that field over the heater's footprint, read off an integral image).  A layout is
then scored with no further solving.

What a layout is scored on (cases "lab, fan, cover" (the calibration), "flight, prop wash, cover", "flight, hot day, cover"):
  * each group's power solved so that the loop sensors read the set point (as thermal.run3 does);
  * the critical parts' change, flight minus lab, in prop wash and on the hot day: the worst |change| is the score
    (a ladder's temperature is the mean over its parts);
  * hard limits, as the firmware has them (firmware/src/config.h, heater.c): every group's power between 0 and
    2 W (0.4 A at 5 V) in every case, the groups together at most 5 W in prop wash;
  * the loops are single PI loops (sensor k drives group k): at every case's operating point each loop's own gain
    must be positive and the pairing must pass Niederlinski's test, with the relative gain array's diagonal positive;
  * each group's series string (from the centre bridge, where +5V and the drives cross, through its five
    resistors to its transistor; Manhattan, best order) no longer than --string-max;
  * no critical part above 85 C.

How a group's heat divides (--split): the circuit's (the default, "current"): the group's power is P = 5 V x I, the
five resistors take I^2 x R_STRING = KR P^2 (DroneChirp-ECP5's five 1.5 ohm: 0.30 P^2 / W, DRONECHIRP_HEATER=1r2's
1.2 ohm: 0.24; the pod's 2 ohm: 0.4), the pass transistor (the BSP295 since 2026-11-27, the BCP56 before; with its 1 ohm
sense resistor) the rest.
"equal" is thermal.py's sixths.

--groups 4 adds the fourth group (the TLV9064's fourth amplifier, Q504 and R543-R547) with U508 as its sensor (the
TMP117s have four I2C addresses, all used).

Rev B (2026-11-23, docs/REVB.md): the outline, zone and GNSS strip come from gen/outline.py as before; the critical
parts and their dissipations from sim/thermal.py (35 of them: the PLL, the fanout, two flip-flops and two GNSS
samplers, the baluns, the four PE42540s, the eight rows and their integrated parts, the attenuators, the ADL5904s,
the LTC6957-1, each lane's four SAWs).  A heater stays 1 mm off each GNSS can (gen/outline.FRAMES: the rings' ground
vias), and a sensor stays out of the cans, their rings and clips, and 1.3 mm from the GNSS lines outside them.
Set THERMAL_PLACEMENT to a frozen copy of build/placement.json to keep a long search on one placement.

Search: coordinate descent, vectorised over every place an element (one resistor, one transistor, one sensor) can
move to, with cross-group swaps and random kicks (basin hopping) from several starts; heaters on a 1 mm lattice,
polished on 0.5 mm.  Positions are in the BOARD frame (gen/outline.py: x across, y along from the connector end);
thermal.py's x is the board's y.  Results: sim/THERMAL_LAYOUT.md.

    python3 sim/thermal_layout.py --tset 65 [--groups 3] [--p-max 2] [--p-total 5] [--restarts 12] [--kicks 12]
                                  [--seed 1] [--json build/x.json]
    python3 sim/thermal_layout.py --show build/x.json [--which 0] [--png f.png] [--out f.json]
                                      re-solve a saved layout directly (forward, no reciprocity), with the loops'
                                      clamps; thermal.py's own run3() on it; the model's guesses and the 5 V rail
                                      moved one at a time; the air temperatures it regulates over
    python3 sim/thermal_layout.py --show placed --tset 65
                                      the same for the layout in build/placement.json
    python3 sim/thermal_layout.py ... --objective timing [--c-weight 0.25]
                                      search on time, not degrees (thermal agent 2, 2026-11-26): the score's main term
                                      is the worst timing path's drift against its budget (sim/thermal_timing.py: each
                                      timing part's ps/C times its own |flight - lab|, summed along the path), the
                                      critical parts' worst C at --c-weight beside it; every rule as before
"""
import argparse
import itertools
import json
import math
import os
import sys
import time

import numpy as np
from scipy import sparse
from scipy.sparse import linalg as spla

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import thermal as TH  # noqa: E402
import outline as O  # noqa: E402  (thermal.py put gen/ on the path)

# the lab case is the calibration's: with the fan on the cover (sim/PATH_MODEL.md 10.4; thermal agent, 2026-11-26).
# Until then it was "lab, still air, cover" (--lab-still).
LAB, WASH, HOT = "lab, fan, cover", "flight, prop wash, cover", "flight, hot day, cover"
LAB_STILL = "lab, still air, cover"
CASES = (LAB, WASH, HOT)
PITCH = TH.D * 1e3                                   # 0.5 mm
NXM, NYM = TH.grid()[0].shape                        # cells along the board (thermal.py's x), across
# DroneChirp-ECP5: the board starts at y = O.DIG_Y0 (the digital region), not 0: an along-board index I is at
# y = Y0 + I * PITCH (the pod's code had y = I * PITCH); the across index J is unchanged (x = J * PITCH)
Y0 = TH.BOARD[0]

# ---- the heater circuit (gen/sch_heat.py; firmware/src/config.h) ----
V_HEAT = 5.0
R_STRING = TH.R_STRING           # the string, ohm: thermal.py's, by DRONECHIRP_HEATER (default five 1.5 ohm, 7.5; "1r2"
                                 # five 1.2 ohm, 6.0; the pod's five 2 ohm: 10.0)
KR = R_STRING / V_HEAT ** 2      # P_resistors = KR P^2, P = V_HEAT I the group's power (the firmware's mW)
I_MAX = TH.I_MAX                 # a group's full-scale current, A (the set point on the 1 ohm emitter resistor: default
                                 # 0.50, "1r2" 0.60 (0.599 with gen/sch_heat.py's 7.5 k); the pod's 0.40)
P_GROUP_MAX = I_MAX * V_HEAT     # 2.5 W by default, 3.0 W with "1r2" (HEATER_GROUP_MAX_MW; the pod 2.0)
P_TOTAL_MAX = 9.0                # HEATER_MAX_MW_DEFAULT: the heaters' own buck (DroneChirp-ECP5; the pod's 5 V budget: 5.0)
P_MIN = 0.05                     # a margin above zero, so no loop sits on its floor
P_CAP = P_GROUP_MAX              # the search's ceilings per group and in total (prop wash): --p-max, --p-total
P_TOTAL_CAP = P_TOTAL_MAX
N_R = 5
HOT_WEIGHT = 1.0                 # --hot-weight: the hot day's swing in the score, against prop wash's
NG = 3                           # heater groups (and loops): --groups

# ---- placement rules (board frame, mm) ----
EDGE = 1.0                       # a heater's courtyard from the board's edge
SLOT_KEEP = 1.0                  # and from the slots
ZONE_X = (EDGE, O.W - EDGE)
ZONE_Y = (O.ZONE[2] + SLOT_KEEP, O.ZONE[3] - SLOT_KEEP)
EXIT_KEEP = [(TH.CENTRE_BRIDGE[0], O.ZONE[2], TH.CENTRE_BRIDGE[1], O.ZONE[2] + 6.0)]   # B.Cu below the centre exit
GAP = 0.3                                         # between courtyards (placement.py's GAP)
HALF = {("R", 0): (3.83, 1.93), ("R", 90): (1.93, 3.83),   # courtyard half-sizes (x, y): R_2512_6332Metric,
        ("Q", 0): (4.4, 3.6), ("Q", 90): (3.6, 4.4)}       # SOT-223-3_TabPin2
# where the heat goes in, in cells (along the board, across), centred on a node: a 2512's body and pads
# (6 x 3 mm, along its length), the SOT-223's tab and body (5 x 5 mm)
PATCH = {"R0": (6, 12), "R90": (12, 6), "Q": (10, 10)}
KMAP = {("R", 0): "R0", ("R", 90): "R90", ("Q", 0): "Q", ("Q", 90): "Q"}
ENTRY = (0.5 * (TH.CENTRE_BRIDGE[0] + TH.CENTRE_BRIDGE[1]), O.ZONE[2])   # +5V and the drives cross the centre bridge
STRING_MAX = 160.0
# the sensors (TMP117, top side): courtyard half-sizes, clearances
S_HALF = (1.33, 1.25)
S_GAP = 0.3                      # placement.py's GAP: the auto-placed passives round it make way as for any anchor
S_SPACING = 4.0                  # between two sensors' centres
RF_KEEP = 1.3 + 0.29 / 2         # 1.3 mm from an RF line's edge (the columns, the bank's rows and jogs: rf_lines())
CAN_KEEP = 1.0                   # rev B: no heater under a GNSS can (gen/outline.FRAMES) or within 1 mm of its wall line
# rev B: no TMP117 inside a GNSS can or on its ring and clips: the wall line grown by the ring's half width, the clips'
# reach and the gap (gen/placement.py's can keep-out), then the RF rule's 1.3 mm from the chain inside
CAN_SENSOR_KEEP = getattr(O, "FRAME_LAND", 0.6) / 2 + 0.3 + 0.6 + 1.3
HEATER_REFS = [["R507", "R508", "R509", "R510", "R511", "Q501"],
               ["R518", "R519", "R520", "R521", "R522", "Q502"],
               ["R529", "R530", "R531", "R532", "R533", "Q503"],
               ["R543", "R544", "R545", "R546", "R547", "Q504"],
               # --groups 5 (thermal agent 2, 2026-11-26: a what-if): a fifth group and loop, refs not yet in the
               # schematic (a fifth op-amp section and PWM, and a fifth sensor, a TMP1075 on the monitors' bus)
               ["R550", "R551", "R552", "R553", "R554", "Q505"]]
SENSOR_REFS = ["U505", "U506", "U507", "U508",   # loop k's sensor; U508 (by the PLL, logged) is loop 4's if there is one
               "U514" if "U514" not in TH.VALUES else "U516"]   # --groups 5's (new)

T_PART_MAX = 85.0                # the parts' rating: no critical part above it in any case
# The model's inputs per case are thermal.CASES' (2026-11-26: each case its own h over the zone, h outside it and the
# holes' path).  BASE (--model single-h: thermal.SINGLE_H, the model of the 2026-11-25 acceptance) goes under every
# variant.  A variant is {case name or "all": {thermal.assemble input: value}}.
BASE = {}
H_SENS = 0.25                    # the sensitivity: each h +-25 %


def base_case(name):
    c = dict(TH.CASES[name])
    c.update(BASE.get(name, {}))
    return c


def overrides(variant, case):
    o = dict(BASE.get(case, {}))
    o.update(variant.get("all", {}))
    o.update(variant.get(case, {}))
    return o


def _scaled(key, cases, f):
    return {c: {key: base_case(c)[key] * f} for c in cases}


def sensitivity_variants():
    """The model's guesses moved one at a time (--show; --robust picks from them): each h +-25 % (over the zone and
    outside it, in the lab and in flight; the zone's both together), the holes' path +-25 %, the SMAs' doubled, the
    connector's halved and doubled (where there is one).  [(label, variant)], "nominal" first."""
    out = [("nominal", {})]
    lo, hi = 1.0 - H_SENS, 1.0 + H_SENS
    for key, what in (("h_zone", "zone h"), ("h_rest", "h outside the zone")):
        for where, cs in (("lab", (LAB,)), ("flight", (WASH, HOT))):
            for f in (lo, hi):
                out.append(("%s %s %+.0f %%" % (where, what, (f - 1) * 100), _scaled(key, cs, f)))
    for f in (lo, hi):
        out.append(("zone h %+.0f %%, lab and flight" % ((f - 1) * 100), _scaled("h_zone", CASES, f)))
    for f in (lo, hi):
        out.append(("holes %+.0f %%" % ((f - 1) * 100), _scaled("g_standoff", CASES, f)))
    # what the cover's 1-D estimate rests on (thermal.h_cover), its inputs moved with the lab and flight together: the
    # foam's k; the outside air's h (on the shell and, the same air, outside the zone)
    h_outs = {c: TH.H_OUT_FLIGHT for c in CASES}
    h_outs[LAB] = TH.H_OUT_LAB if base_case(LAB)["h_rest"] == TH.CASES[LAB_STILL]["h_rest"] else TH.H_OUT_FAN
    h0 = {c: TH.h_cover(h_outs[c]) for c in CASES}
    for what in ("foam k", "outside h"):
        for f in (lo, hi):
            v = {}
            for c in CASES:
                h_out = h_outs[c]
                h = TH.h_cover(h_out * f) if what == "outside h" else TH.h_cover(h_out, k_foam=TH.COVER["k_foam"] * f)
                v[c] = dict(h_zone=base_case(c)["h_zone"] * h / h0[c])
                if what == "outside h":
                    v[c]["h_rest"] = base_case(c)["h_rest"] * f
            out.append(("cover: %s %+.0f %%" % (what, (f - 1) * 100), v))
    out.append(("SMA 0.016 W/K", {"all": dict(g_sma=2 * TH.G_SMA)}))
    if TH.G_CONNECTOR > 0:
        for f in (0.5, 2.0):
            out.append(("connector %.3g W/K" % (TH.G_CONNECTOR * f), {"all": dict(g_connector=TH.G_CONNECTOR * f)}))
    return out


def variant_by_label(label):
    """A sensitivity variant by its label; or any step on an h, e.g. 'flight zone h -10 %', 'lab h outside the zone
    +40 %', 'zone h -10 %, lab and flight'."""
    for lb, v in sensitivity_variants():
        if lb == label:
            return v
    import re
    m = re.match(r"^(lab |flight |)(zone h|h outside the zone) ([+-]?[0-9.]+) %(, lab and flight)?$", label)
    if m and (m.group(1) == "") == bool(m.group(4)):
        cs = {"lab ": (LAB,), "flight ": (WASH, HOT), "": CASES}[m.group(1)]
        return _scaled("h_zone" if m.group(2) == "zone h" else "h_rest", cs, 1.0 + float(m.group(3)) / 100.0)
    raise SystemExit("no variant %r; the variants: %s" % (label, [lb for lb, _ in sensitivity_variants()]))


I_LO, I_HI = int(round((O.ZONE[2] - Y0) / PITCH)), int(round((O.ZONE[3] - Y0) / PITCH))   # the node window every heater falls in
NI, NJ = I_HI - I_LO + 1, NYM + 1


# ----------------------------------------------------------------------------------------------
# the plate, factorised
# ----------------------------------------------------------------------------------------------
class Plate:
    """One case's plate (thermal.assemble), factorised."""

    def __init__(self, name, **over):
        case = dict(TH.CASES[name])     # the case's own inputs (h_zone, h_rest, t_air, dt_brain, g_standoff, ...),
        case.update(over)               # then the overrides (overrides(): BASE, then a variant)
        self.name, self.case = name, case
        self.A, self.rhs, X, Y, self.solid, self.links = TH.assemble(case)
        self.lu = spla.splu(self.A)
        self.T0 = self.lu.solve(self.rhs)

    def solve(self, q):
        return self.lu.solve(np.asarray(q, float))


# ----------------------------------------------------------------------------------------------
# observation points: the critical parts (the mean over their parts' centres, each read as thermal.at reads it) and
# the sensors (their 2 x 2 mm)
# ----------------------------------------------------------------------------------------------
XS = Y0 + (np.arange(NXM) + 0.5) * PITCH
YS = (np.arange(NYM) + 0.5) * PITCH
CRIT = [(name, TH.PART_POINTS[name]) for name, refs, w, c in TH.PART_SPECS if c]      # thermal.py's frame
NC = len(CRIT)
# the timing parts observed beside the critical parts (thermal agent 2, 2026-11-26; --objective timing): rows NC .. NO-1 of
# every observation matrix, each one of sim/thermal_timing.py's parts (the mean over its refs' centres); the loop sensors'
# rows follow from NO.  Without --objective timing there are none, and NO = NC.
EXTRA = []
NO = NC
TIMING = None                    # --objective timing: dict(W (paths, NO) |ps/C| a row, budget (paths,) ps, labels, ids)
C_WEIGHT = 0.25                  # --objective timing: the critical parts' worst |flight - lab| (C) counts at this weight
T_SCALE = 2.0                    # --objective timing: the worst path at its budget scores as 2 C does in the C objective


def cell(px, py):
    return int(np.argmin(np.abs(XS - px))), int(np.argmin(np.abs(YS - py)))


def sensor_cells(I, J):
    """A TMP117 centred on node (I, J) (board y = I/2, x = J/2): the 4 x 4 cells under it."""
    return [(i, j) for i in range(I - 2, I + 2) for j in range(J - 2, J + 2)]


def obs_matrix(sensor_nodes):
    """Rows: the critical parts, then each sensor node.  A sparse (n_obs, n) averaging matrix."""
    r, c, v = [], [], []
    for k, (n, pts) in enumerate(CRIT + EXTRA):
        for px, py in pts:
            i, j = cell(px, py)
            r.append(k); c.append(i * NYM + j); v.append(1.0 / len(pts))
    for k, (I, J) in enumerate(sensor_nodes):
        cells = sensor_cells(I, J)
        for i, j in cells:
            r.append(NO + k); c.append(i * NYM + j); v.append(1.0 / len(cells))
    return sparse.csr_matrix((v, (r, c)), shape=(NO + len(sensor_nodes), NXM * NYM)).tocsr()


# ----------------------------------------------------------------------------------------------
# where things may go
# ----------------------------------------------------------------------------------------------
def hits(a, b, gap=0.0):
    return a[0] < b[2] + gap and b[0] < a[2] + gap and a[1] < b[3] + gap and b[1] < a[3] + gap


def bbox(kind, rot, x, y):
    hx, hy = HALF[(kind, rot)]
    return (x - hx, y - hy, x + hx, y + hy)


_PL = None


def _placement():
    """gen/placement.py's footprints, netlist and anchors, and build/placement.json (read once)."""
    global _PL
    if _PL is None:
        import placement as PL
        fps = PL.load_footprints()
        comps, nets = PL.load_netlist()
        place = json.load(open(TH.PLACEMENT))["place"]
        _PL = (PL, fps, comps, nets, place)
    return _PL


def bottom_keep():
    """Through-board features in the zone a heater on the bottom must clear by 1 mm: the plated pads of through-hole
    parts and the holes of the rest (the Tag-Connect's three)."""
    PL, fps, comps, nets, place = _placement()          # (puts tools/ on the path)
    from sexp import parse, kids, kid, val
    import board_info as BI
    out = []
    for ref, pos in place.items():
        if ref not in comps:
            continue
        f = os.path.join(BI.HW, "lib", BI.LIB + ".pretty", comps[ref]["fp"] + ".kicad_mod")
        if not os.path.exists(f):
            continue
        node = parse(open(f, encoding="utf-8").read())[0]
        for p in kids(node, "pad"):
            if val(p, 2) not in ("np_thru_hole", "thru_hole"):
                continue
            a, s = kid(p, "at"), kid(p, "size")
            x, y = PL.place_pt((float(val(a)), float(val(a, 2))), tuple(pos))
            r = max(float(val(s)), float(val(s, 2))) / 2 + 1.0
            if O.ZONE[2] - r < y < O.ZONE[3] + r:
                out.append((ref, (x - r, y - r, x + r, y + r)))
    # and every other part on the bottom (the bottom-side TMP1075s, the switches' support, ...): its courtyard, GAP round
    # it; but not a heater group's own drive resistors, which move with their transistor (followers())
    heaters = {r for g in HEATER_REFS for r in g}
    follow = set(followers())
    for ref, pos in place.items():
        if ref in comps and pos[3] == "B" and ref not in heaters and ref not in follow:
            b = PL.bbox_of(fps[comps[ref]["fp"]]["court"], tuple(pos))
            if b[3] > O.ZONE[2] and b[1] < O.ZONE[3]:
                out.append((ref, (b[0] - GAP, b[1] - GAP, b[2] + GAP, b[3] + GAP)))
    # and the filter banks: their arm, fence and fan-out vias go through the board (gen/placement.BANK_KEEP_BOTTOM)
    for k, b in enumerate(getattr(PL, "BANK_KEEP_BOTTOM", [])):
        out.append(("bank %d" % (k + 1), tuple(b)))
    # and the GNSS cans (rev B, gen/outline.FRAMES): each ring's ground vias and the chain's inside it, 1 mm round
    for (lane, k), (x0, y0, x1, y1) in sorted(getattr(O, "FRAMES", {}).items()):
        out.append(("GNSS can %d.%d" % (lane, k), (x0 - CAN_KEEP, y0 - CAN_KEEP, x1 + CAN_KEEP, y1 + CAN_KEEP)))
    return out


def followers():
    """Each group's drive resistors on the bottom (gate/base, source/emitter sense: a two-pad part on one of its pass transistor's nets,
    other than ground or a supply): {ref: (transistor, its pin)}.  They move with the transistor."""
    PL, fps, comps, nets, place = _placement()
    out = {}
    qs = [g[-1] for g in HEATER_REFS]
    for net, nodes in nets.items():
        if net == "GND" or net.startswith(("+", "-")):
            continue
        qpins = [(r, p) for r, p in nodes if r in qs]
        if not qpins:
            continue
        for r, p in nodes:
            if r in place and place[r][3] == "B" and r in comps and len(fps[comps[r]["fp"]]["pads"]) == 2 \
                    and r not in {x for g in HEATER_REFS for x in g}:
                out[r] = qpins[0]
    return out


def place_followers(lay, reach=4.0):
    """Bottom-side spots for each group's drive resistors, their courtyard within `reach` mm of their transistor's:
    the free spot nearest the transistor pin each one connects to, clear of the heaters, the other bottom parts, the
    banks' keep-outs, 1 mm from the edges and slots.  {ref: (x, y, rot)}."""
    PL, fps, comps, nets, place = _placement()
    refs_of = {}
    for g, refs in enumerate(HEATER_REFS):
        refs_of[refs[-1]] = g
    boxes = [lay.box(e) for e in range(len(lay.el))]
    taken = []
    out = {}
    for ref, (q, pin) in sorted(followers().items()):
        g = refs_of.get(q)
        grp = [e for e in range(len(lay.el)) if lay.el[e][4] == g and lay.el[e][0] == "Q"] if g is not None else []
        if not grp:
            continue
        e = grp[0]
        kind, rot, I, J, _ = lay.el[e]
        qpos = (J * PITCH, Y0 + I * PITCH, rot, "B")
        qfp = fps[comps[q]["fp"]]
        px, py = PL.place_pt(qfp["pads"][pin][:2], qpos) if pin in qfp["pads"] else qpos[:2]
        court = fps[comps[ref]["fp"]]["court"]
        qb = lay.box(e)
        span = reach + 8.0
        best = None
        for dx in np.arange(-span, span + 1e-9, 0.25):
            for dy in np.arange(-span, span + 1e-9, 0.25):
                x, y = qpos[0] + dx, qpos[1] + dy
                for r in (0, 90):
                    b = PL.bbox_of(court, (x, y, r, "B"))
                    gap = max(qb[0] - b[2], b[0] - qb[2], qb[1] - b[3], b[1] - qb[3], 0.0)
                    if gap > reach:
                        continue
                    if (b[0] < ZONE_X[0] or b[2] > ZONE_X[1] or b[1] < ZONE_Y[0] or b[3] > ZONE_Y[1]
                            or any(hits(b, k, GAP) for k in boxes) or any(hits(b, k, GAP) for k in taken)
                            or any(hits(b, k) for _, k in BOTTOM_KEEP)):
                        continue
                    d = math.hypot(x - px, y - py)
                    if best is None or d < best[0]:
                        best = (d, x, y, r, b)
        if best is not None:
            out[ref] = (round(best[1], 2), round(best[2], 2), best[3])
            taken.append(best[4])
        else:
            out[ref] = None
    return out


BOTTOM_KEEP = []


def heater_ok(kind, rot, x, y):
    b = bbox(kind, rot, x, y)
    if b[0] < ZONE_X[0] - 1e-9 or b[2] > ZONE_X[1] + 1e-9 or b[1] < ZONE_Y[0] - 1e-9 or b[3] > ZONE_Y[1] + 1e-9:
        return False
    return not any(hits(b, k) for k in EXIT_KEEP) and not any(hits(b, k) for _, k in BOTTOM_KEEP)


def heater_candidates(step):
    """Every node (on a lattice of `step` nodes) where each kind of element fits: dict (kind, rot) -> arrays."""
    out = {}
    for key in HALF:
        Is, Js = [], []
        for I in range(I_LO, I_HI + 1):
            for J in range(0, NJ):
                if (I % step) or (J % step):
                    continue
                if heater_ok(key[0], key[1], J * PITCH, Y0 + I * PITCH):
                    Is.append(I); Js.append(J)
        Is, Js = np.array(Is, int), np.array(Js, int)
        hx, hy = HALF[key]
        x, y = Js * PITCH, Y0 + Is * PITCH
        out[key] = dict(I=Is, J=Js, x=x, y=y, box=np.stack([x - hx, y - hy, x + hx, y + hy], 1))
    return out


def top_obstacles(moving):
    """The top side's courtyards (and the fan-out bands round fine-pitch chips) a sensor must keep off, from
    build/placement.json and the footprints.  The loop sensors that move, and their own capacitors and pull-ups (a
    two-pad part on one of a sensor's nets, other than ground, within 4 mm of it), are left out: they move with
    them."""
    PL, fps, comps, nets, place = _placement()
    pin_nets = {}
    for net, nodes in nets.items():
        for ref, pin in nodes:
            pin_nets.setdefault(ref, set()).add(net)
    skip = set(moving)
    for s in moving:
        if s not in place:
            continue
        sx, sy = place[s][:2]
        for r, pos in place.items():
            if (r in comps and len(fps[comps[r]["fp"]]["pads"]) == 2 and r not in PL.ANCHORS
                    and pin_nets.get(r, set()) & (pin_nets.get(s, set()) - {"GND"})
                    and math.hypot(pos[0] - sx, pos[1] - sy) < 4.0):
                skip.add(r)
    obs, bands = [], []
    for ref, pos in place.items():
        if ref not in comps or ref in skip:
            continue
        fp = fps[comps[ref]["fp"]]
        if pos[3] != "F" and not fp["tht"]:
            continue
        b = PL.bbox_of(fp["court"], tuple(pos))
        obs.append((ref, b))
        if ref in PL.ANCHORS and len(fp["pads"]) >= 16 and ref[0] == "U" and pos[3] == "F":
            bands.append((ref, (b[0] - PL.FAN_BAND, b[1] - PL.FAN_BAND, b[2] + PL.FAN_BAND, b[3] + PL.FAN_BAND)))
    obs += [("bank keep-out", tuple(b)) for b in getattr(PL, "BANK_KEEP", [])]     # the banks' areas: nothing else on top
    w = CAN_SENSOR_KEEP - S_GAP                     # (obstacles are kept S_GAP clear as well)
    obs += [("GNSS can %d.%d" % k, (x0 - w, y0 - w, x1 + w, y1 + w))
            for k, (x0, y0, x1, y1) in sorted(getattr(O, "FRAMES", {}).items())]
    # every way, the ends too: a part diagonally past a row's end is as near the copper as one beside it
    rf = [(x0 - RF_KEEP, y0 - RF_KEEP, x1 + RF_KEEP, y1 + RF_KEEP) for x0, y0, x1, y1 in rf_lines()]
    return obs, bands, rf


def rf_lines():
    """The RF lines as segments (x0, y0, x1, y1), board frame: each channel's column (O.LINE_X) down the zone, its
    filter rows (gen/bank.py: the row offsets) between its switches, and the jogs at each switch's throw pads (their
    placed positions; rev B's PE42540 has them 1.25 mm either side of its centre) from the column out to the outer
    rows.  Rev B adds each GNSS lane's lines outside its cans (the cans themselves are kept out whole,
    top_obstacles()): its jack to the input can's first SAW, and the output can's last LNA to its sampler."""
    out = []
    PL, fps, comps, nets, place = _placement()
    try:
        import bank as BK
        chans, throws = BK.CHANNELS, list(BK.SW_THROWS.values())
    except Exception:
        chans, throws = {}, []
    for ch, x in O.LINE_X.items():
        out.append((x, O.ZONE[2], x, O.ZONE[3]))
        sw = [r for r in TH._by_value(*TH.SWITCH_PARTS) if TH._channel(r) == ch]
        if len(sw) < 2 or ch not in chans:
            continue
        ys = sorted(TH.PLACE[r][1] for r in sw)
        rows = [x + v[2] for v in chans[ch].values()]
        xs = sorted(rows + [x])
        for xr in rows:
            out.append((xr, ys[0] - 1.5, xr, ys[-1] + 1.5))
        for r in sw:
            yc = TH.PLACE[r][1]
            pads = fps[comps[r]["fp"]]["pads"] if r in comps else {}
            yjs = sorted({round(PL.place_pt(pads[p][:2], tuple(place[r]))[1], 3) for p in throws if p in pads})
            for yj in (yjs or [yc - 0.75, yc + 0.75]):
                out.append((xs[0], yj, xs[-1], yj))
    vals = {r: c["value"] for r, c in comps.items()}

    def on_lane(value, lane):
        return [r for r, v in vals.items() if v.startswith(value) and r in place and place[r][3] == "F"
                and (place[r][0] < O.W / 2) == (lane == 0)]

    for lane in (0, 1):
        jacks = [r for r in on_lane("GNSS", lane) if r.startswith("J")]
        saws = on_lane("SAFFB1G56", lane)
        lnas = on_lane("BGA524", lane)
        samp = [r for r in on_lane("NB7V52", lane) if all(abs(place[r][0] - lx) > 3.0 for lx in O.LINE_X.values())]
        if jacks and saws:
            j = jacks[0]
            s = min(saws, key=lambda r: math.hypot(place[r][0] - place[j][0], place[r][1] - place[j][1]))
            out.append((place[j][0], place[j][1], place[s][0], place[s][1]))
        if lnas and samp:
            sm = samp[0]
            l4 = min(lnas, key=lambda r: math.hypot(place[r][0] - place[sm][0], place[r][1] - place[sm][1]))
            out.append((place[l4][0], place[l4][1], place[sm][0], place[sm][1]))
    return [(min(a, c), min(b, d), max(a, c), max(b, d)) for a, b, c, d in out]


def sensor_candidates(moving, thin=0.9, anywhere=False):
    """Every node (0.5 mm lattice) where a TMP117 fits on top, thinned so no two are closer than `thin` mm (the
    1 mm lattice first, then any spot in a pocket it missed).  anywhere: ignore the parts already there (a what-if)."""
    obs, bands, rf = top_obstacles(moving)
    if anywhere:
        obs, bands = [], []
    out = []
    for I in range(I_LO, I_HI + 1):
        for J in range(0, NJ):
            x, y = J * PITCH, Y0 + I * PITCH
            b = (x - S_HALF[0], y - S_HALF[1], x + S_HALF[0], y + S_HALF[1])
            if b[0] < EDGE or b[2] > O.W - EDGE or b[1] < O.ZONE[2] + 0.3 or b[3] > O.ZONE[3] - 0.3:
                continue
            if any(hits(b, r) for r in rf):
                continue
            if any(hits(b, ob, S_GAP) for _, ob in obs) or any(hits(b, bb) for _, bb in bands):
                continue
            out.append((I, J))
    out.sort(key=lambda n: (n[0] % 2 + n[1] % 2, n))
    kept = []
    for I, J in out:
        if all((I - a) ** 2 + (J - b) ** 2 >= (thin / PITCH) ** 2 - 1e-9 for a, b in kept):
            kept.append((I, J))
    return sorted(kept)


# ----------------------------------------------------------------------------------------------
# responses
# ----------------------------------------------------------------------------------------------
def box_means(phi, patch):
    """phi: (m, NXM, NYM).  The mean of phi over a heater's patch centred on each node of the window: (m, NI, NJ)."""
    m = phi.shape[0]
    S = np.zeros((m, NXM + 1, NYM + 1))
    S[:, 1:, 1:] = phi.cumsum(1).cumsum(2)
    hi, hj = patch[0] // 2, patch[1] // 2
    I = np.arange(I_LO, I_HI + 1); J = np.arange(NJ)
    i0, i1 = np.clip(I - hi, 0, NXM), np.clip(I + hi, 0, NXM)
    j0, j1 = np.clip(J - hj, 0, NYM), np.clip(J + hj, 0, NYM)
    tot = (S[:, i1][:, :, j1] - S[:, i0][:, :, j1] - S[:, i1][:, :, j0] + S[:, i0][:, :, j0])
    area = np.maximum((i1 - i0)[:, None] * (j1 - j0)[None, :], 1)
    return tot / area


def patch_vector(kmap, I, J):
    """The heat-in vector for 1 W in element `kmap` centred on node (I, J)."""
    hi, hj = PATCH[kmap][0] // 2, PATCH[kmap][1] // 2
    q = np.zeros((NXM, NYM))
    q[I - hi:I + hi, J - hj:J + hj] = 1.0
    return (q / q.sum()).ravel()


class Model:
    """Every case's plate and, for every observation point, its response to a heater anywhere.  With several variants
    (--robust) the cases repeat per variant, variant-major: plate v * len(CASES) + c is CASES[c] under variants[v]
    (variant 0 the nominal), and the score is the worst over them."""

    def __init__(self, sensor_nodes, verbose=True, variants=None):
        t = time.time()
        self.sensor_nodes = list(sensor_nodes)
        self.variants = list(variants or [("nominal", {})])
        self.nvar = len(self.variants)
        self.plates = [Plate(c, **overrides(v, c)) for _, v in self.variants for c in CASES]
        self.ncase = len(self.plates)
        W = obs_matrix(self.sensor_nodes)
        self.nobs = W.shape[0]
        self.T0 = np.array([W @ p.T0 for p in self.plates])                  # (cases, O)
        self.maps = {k: np.zeros((self.ncase, self.nobs, NI, NJ), np.float32) for k in PATCH}
        Wt = W.T.tocsc()
        for c, p in enumerate(self.plates):
            for a in range(0, self.nobs, 64):
                rhs = Wt[:, a:a + 64].toarray()
                phi = p.solve(rhs).T.reshape(-1, NXM, NYM)
                for k, patch in PATCH.items():
                    self.maps[k][c, a:a + phi.shape[0]] = box_means(phi, patch)
        if verbose:
            print("model: %d critical parts, %d sensor spots, %d cases x %d variants (%s): %.1f s"
                  % (NC, len(self.sensor_nodes), len(CASES), self.nvar, ", ".join(lb for lb, _ in self.variants),
                     time.time() - t), flush=True)


# ----------------------------------------------------------------------------------------------
# a layout and its score
# ----------------------------------------------------------------------------------------------
class Layout:
    """Elements [kind, rot, I, J, group] (five resistors and a transistor per group) and one sensor per group
    (an index into the model's sensor spots; loop k = slot k)."""

    def __init__(self, elems, sens):
        self.el = [list(e) for e in elems]
        self.sens = list(sens)

    def copy(self):
        return Layout(self.el, self.sens)

    def ngroups(self):
        return 1 + max(e[4] for e in self.el)

    def xy(self, e):
        return self.el[e][3] * PITCH, Y0 + self.el[e][2] * PITCH

    def box(self, e):
        kind, rot, I, J, g = self.el[e]
        return bbox(kind, rot, J * PITCH, Y0 + I * PITCH)

    def groups(self):
        out = [dict(R=[], Q=None) for _ in range(self.ngroups())]
        for e, (kind, rot, I, J, g) in enumerate(self.el):
            if kind == "R":
                out[g]["R"].append(e)
            else:
                out[g]["Q"] = e
        return out

    def valid(self):
        for e in range(len(self.el)):
            kind, rot, I, J, g = self.el[e]
            if not heater_ok(kind, rot, J * PITCH, Y0 + I * PITCH):
                return False
            for f in range(e):
                if hits(self.box(e), self.box(f), GAP):
                    return False
        return True

    def string_order(self, g):
        grp = self.groups()[g]
        R = [self.xy(e) for e in grp["R"]]
        Q = self.xy(grp["Q"])
        best, order = 1e9, None
        for perm in itertools.permutations(range(len(R))):
            pts = [ENTRY] + [R[i] for i in perm] + [Q]
            L = sum(abs(a[0] - b[0]) + abs(a[1] - b[1]) for a, b in zip(pts, pts[1:]))
            if L < best:
                best, order = L, [grp["R"][i] for i in perm]
        return order, best

    def string_lengths(self):
        return [self.string_order(g)[1] for g in range(self.ngroups())]


def shares(P, split):
    """(resistors' share, transistor's share) of a group's power P, and their derivatives."""
    if split == "equal":
        o = np.ones_like(P)
        return P * N_R / (N_R + 1), P / (N_R + 1), o * N_R / (N_R + 1), o / (N_R + 1)
    PR = KR * P * P
    return PR, P - PR, 2 * KR * P, 1 - 2 * KR * P


def bsolve(A, b):
    """Batched solve (a singular matrix gives zeros and det 0 instead of an exception): x, det."""
    det = np.linalg.det(A)
    bad = ~np.isfinite(det) | (np.abs(det) < 1e-14)
    A2 = np.where(bad[..., None, None], np.eye(A.shape[-1]), A)
    b2 = np.broadcast_to(b, A2.shape[:-1])
    x = np.linalg.solve(A2, b2[..., None])[..., 0]
    return np.where(bad[..., None], 0.0, x), np.where(bad, 0.0, det)


def binv(A):
    det = np.linalg.det(A)
    bad = ~np.isfinite(det) | (np.abs(det) < 1e-14)
    A2 = np.where(bad[..., None, None], np.eye(A.shape[-1]), A)
    return np.linalg.inv(A2), np.where(bad, 0.0, det)


STEPS = np.array([1.0, 0.5, 0.25, 0.1, 0.03])
HARD_FOLD = False                # --hard-fold: wall off a layout whose loops have no steady state (rev A's search)


def _resid(GsR, GsQ, b, P, split):
    fR, fQ, dR, dQ = shares(P, split)
    return (GsR * fR[..., None, :] + GsQ * fQ[..., None, :]).sum(-1) - b


def solve_powers(GsR, GsQ, b, split, iters=16, P=None):
    """The groups' powers that put each sensor at the set point: GsR, GsQ (..., sensors, groups).  Damped Newton:
    each step the best of a few step lengths.  Returns P, det of the last Jacobian, and the residual (K, the worst
    sensor's miss): a solve that has not converged (the response folds over) shows there."""
    P0, det = bsolve(GsR * N_R / (N_R + 1) + GsQ / (N_R + 1), b)
    if split == "equal":
        return P0, det, np.zeros(P0.shape[:-1])
    shape, G = P0.shape[:-1], P0.shape[-1]
    gR = np.broadcast_to(GsR, shape + (G, G)).reshape(-1, G, G)
    gQ = np.broadcast_to(GsQ, shape + (G, G)).reshape(-1, G, G)
    bb = np.broadcast_to(b, shape + (G,)).reshape(-1, G)
    P = (P0 if P is None else np.broadcast_to(P, shape + (G,))).reshape(-1, G).copy()
    dets = det.reshape(-1).copy()

    def res(idx, Pi):
        fR, fQ, _, _ = shares(Pi, split)
        return (gR[idx] * fR[:, None, :] + gQ[idx] * fQ[:, None, :]).sum(-1) - bb[idx]

    F = res(np.arange(len(P)), P)
    nF = np.abs(F).max(-1)
    active = nF > 1e-9
    for _ in range(iters):                         # only the systems still converging
        idx = np.nonzero(active)[0]
        if len(idx) == 0:
            break
        Pa, na = P[idx], nF[idx]
        _, _, dR, dQ = shares(Pa, split)
        dP, dt = bsolve(gR[idx] * dR[:, None, :] + gQ[idx] * dQ[:, None, :], F[idx])
        dets[idx] = dt
        bestP, bestF, bestn = Pa.copy(), F[idx].copy(), na.copy()
        todo = np.arange(len(idx))
        for t in STEPS:                            # the full step first; shorter ones only where it fails
            Pn = np.clip(Pa[todo] - t * dP[todo], -5.0, 8.0)
            Fn = res(idx[todo], Pn)
            nn = np.abs(Fn).max(-1)
            take = nn < bestn[todo]
            k = todo[take]
            bestP[k], bestF[k], bestn[k] = Pn[take], Fn[take], nn[take]
            todo = todo[~take]
            if len(todo) == 0:
                break
        P[idx], F[idx], nF[idx] = bestP, bestF, bestn
        active[idx] = (bestn < na) & (bestn > 1e-9)
    return P.reshape(shape + (G,)), dets.reshape(shape), nF.reshape(shape)


class Scorer:
    def __init__(self, model, tset, split="current", hot=True, string_max=STRING_MAX, t_part_max=T_PART_MAX):
        self.m, self.tset, self.split, self.hot, self.string_max = model, tset, split, hot, string_max
        self.t_part_max = t_part_max
        self.used = [0, 1, 2] if hot else [0, 1]
        nc = len(CASES)                                  # the model's cases repeat per variant (Model, --robust)
        self.used_all = [v * nc + c for v in range(model.nvar) for c in self.used]
        self.wash_all = [v * nc + 1 for v in range(model.nvar)]

    def evaluate(self, GR, GQ, T0, Lstr, detail=False):
        """GR, GQ: (B, cases, NC + G, G) each group's response (per W in its resistors, per W in its transistor) at
        the critical parts and the G loop sensors; T0: (B or 1, cases, NC + G); Lstr: (B, G) string lengths.  The
        cases axis is the model's: CASES once per variant; every rule holds in each variant, the score is the worst."""
        B, G = GR.shape[0], GR.shape[-1]
        K, nc = self.m.nvar, len(CASES)
        GsR, GsQ = GR[:, :, NO:, :], GQ[:, :, NO:, :]
        b = self.tset - T0[:, :, NO:]
        P, det, miss = solve_powers(GsR, GsQ, b, self.split)
        fR, fQ, dR, dQ = shares(P, self.split)
        T = T0[:, :, :NO] + (GR[:, :, :NO, :] * fR[:, :, None, :] + GQ[:, :, :NO, :] * fQ[:, :, None, :]).sum(-1)
        Tk = T.reshape(B, K, nc, NO)
        d_all = Tk[:, :, 1:] - Tk[:, :, :1]              # (B, K, 2, NO): prop wash - lab, hot day - lab, per variant
        d = d_all[..., :NC]                              # the critical parts' (the C objective's)
        if not self.hot:
            d = d[:, :, :1]
        elif HOT_WEIGHT != 1.0:
            # DroneChirp-ECP5 (the coordinator's acceptance, 2026-11-25): lab to prop wash must hold +-1.5 C, the 40 C hot
            # day may run to about 2.0 C; the hot day's swing counts at this weight (0.75: 2.0 C there is 1.5 C here)
            d = d * np.array([1.0, HOT_WEIGHT])[None, None, :, None]
        worst_var = np.abs(d).max((2, 3))                # (B, K)
        worst = worst_var.max(1)
        rms = np.sqrt((d ** 2).mean((1, 2, 3)))
        main = worst
        tfrac = None
        if TIMING is not None:                           # --objective timing: each path's sum of |tempco| |dT|, ps
            dt = np.abs(d_all if self.hot else d_all[:, :, :1])
            tps = dt @ TIMING["W"].T                     # (B, K, cases, paths)
            tfrac = tps / TIMING["budget"]
            main = T_SCALE * tfrac.max((1, 2, 3)) + C_WEIGHT * worst
            if TIMING.get("wall") is not None:           # (--paths with L, Ls or LM: the timing paths hold their budgets)
                gm = sum(tfrac[..., g].max((1, 2, 3)) for g in TIMING["groups"] if g.any()) / len(TIMING["groups"])
                main = (T_SCALE * gm + C_WEIGHT * worst
                        + 20.0 * np.clip(tfrac[..., TIMING["wall"]].max((1, 2, 3)) - 1.0, 0, None))
        Pu = P[:, self.used_all]
        viol = (np.clip(P_MIN - Pu, 0, None).sum((1, 2)) + np.clip(Pu - P_CAP, 0, None).sum((1, 2))
                + np.clip(P[:, self.wash_all].sum(-1) - P_TOTAL_CAP, 0, None).sum(-1))
        tmax = T[:, self.used_all, :NC].max((1, 2))
        # the loops (sensor k on group k), at each case's operating point
        Gm = (GsR * dR[:, :, None, :] + GsQ * dQ[:, :, None, :])[:, self.used_all]
        dg = np.stack([Gm[..., k, k] for k in range(G)], -1)
        inv, detG = binv(Gm)
        prod = dg.prod(-1)
        nied = detG / np.where(np.abs(prod) < 1e-12, 1e-12, prod)
        rga = np.stack([Gm[..., k, k] * inv[..., k, k] for k in range(G)], -1)
        # bounded, so a bad pairing steers the search without swamping it: each loop's own gain positive (at
        # least 2 K/W), Niederlinski positive, the RGA's diagonal between 0.3 and 3
        pair = (np.clip((2.0 - dg) / 2.0, 0, 1).sum((1, 2)) + np.clip((0.1 - nied) / 0.1, 0, 1).sum(1)
                + np.clip((0.3 - rga) / 0.3, 0, 1).sum((1, 2)) + np.clip((rga - 3.0) / 3.0, 0, 1).sum((1, 2)))
        strp = np.clip(Lstr - self.string_max, 0, None).sum(-1) * 0.2
        hotp = np.clip(tmax - self.t_part_max, 0, None)
        # the loops' steady state not found: no layout.  Where it is because a group would need more than its string
        # can put where its sensor feels it (past about 2.5 W the transistor's share of the heat shrinks: the current
        # split folds over), the soft rule (the default) scores it by how far the sensor stays short, instead of
        # walling it off, so the search can cross such a layout on its way to a better one (rev B: four groups near
        # 2 W in prop wash, where most single moves met the wall)
        mu = miss[:, self.used_all].max(1)
        unconv = mu > 1e-3
        bad = ~np.isfinite(worst) | (np.abs(det[:, self.used_all]) < 1e-14).any(1) | (unconv & HARD_FOLD)
        score = (np.minimum(main, 50.0) + 0.05 * np.minimum(rms, 50.0) + 20 * np.minimum(viol, 20.0)
                 + 2 * pair + strp + 2 * np.minimum(hotp, 20.0)
                 + np.where(unconv, 5.0 + 5.0 * np.minimum(np.nan_to_num(mu, nan=20.0), 20.0), 0.0))
        score = np.where(bad | ~np.isfinite(score), 1e9, score)
        if detail:                                       # d, P, rga, gains: the nominal's first (variant 0)
            out = dict(score=score, worst=worst, worst_var=worst_var, rms=rms, P=P, T=T, d=d[:, 0], d_all=d,
                       viol=viol, pair=pair, strp=strp, rga=rga, nied=nied, gains=dg, tmax=tmax)
            if tfrac is not None:
                out.update(tfrac=tfrac, tps=tps)
            return out
        return score

    def rows(self, lay):
        return list(range(NO)) + [NO + s for s in lay.sens]

    def group_resp(self, lay, rows):
        """GR, GQ (cases, len(rows), G)."""
        G = lay.ngroups()
        GR = np.zeros((self.m.ncase, len(rows), G)); GQ = np.zeros((self.m.ncase, len(rows), G))
        for kind, rot, I, J, g in lay.el:
            v = self.m.maps[KMAP[(kind, rot)]][:, rows, I - I_LO, J]
            if kind == "R":
                GR[:, :, g] += v / N_R
            else:
                GQ[:, :, g] += v
        return GR, GQ

    def score_layouts(self, lays, detail=False):
        GR, GQ, T0, L = [], [], [], []
        for lay in lays:
            rows = self.rows(lay)
            a, b = self.group_resp(lay, rows)
            GR.append(a); GQ.append(b); T0.append(self.m.T0[:, rows]); L.append(lay.string_lengths())
        return self.evaluate(np.array(GR), np.array(GQ), np.array(T0), np.array(L), detail)


# ----------------------------------------------------------------------------------------------
# the search
# ----------------------------------------------------------------------------------------------
PERMS4 = list(itertools.permutations(range(4)))


def _manh(a, b):
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class Search:
    def __init__(self, scorer, cands, rng):
        self.sc, self.cands, self.rng = scorer, cands, rng
        self.m = scorer.m
        self.sxy = np.array([(J * PITCH, Y0 + I * PITCH) for I, J in self.m.sensor_nodes])
        self._sub = {}

    def string_for(self, lay, e, cx, cy):
        """Group g's string length with element e moved to each of the points (cx, cy)."""
        kind, rot, I, J, g = lay.el[e]
        grp = lay.groups()[g]
        if kind == "Q":
            R = [lay.xy(f) for f in grp["R"]]
            best = np.full(cx.shape, 1e9)
            for last in range(len(R)):
                rest = [R[i] for i in range(len(R)) if i != last]
                c = min(_manh(ENTRY, rest[p[0]]) + sum(_manh(rest[p[k]], rest[p[k + 1]]) for k in range(3))
                        + _manh(rest[p[3]], R[last]) for p in PERMS4)
                best = np.minimum(best, c + np.abs(cx - R[last][0]) + np.abs(cy - R[last][1]))
            return best
        others = [lay.xy(f) for f in grp["R"] if f != e]
        Q = lay.xy(grp["Q"])
        best = np.full(cx.shape, 1e9)
        for p in PERMS4:
            pts = [ENTRY] + [others[i] for i in p] + [Q]
            segs = [_manh(a, b) for a, b in zip(pts, pts[1:])]
            tot = sum(segs)
            for slot in range(5):
                a, b = pts[slot], pts[slot + 1]
                L = tot - segs[slot] + np.abs(cx - a[0]) + np.abs(cy - a[1]) + np.abs(cx - b[0]) + np.abs(cy - b[1])
                best = np.minimum(best, L)
        return best

    def sub(self, lay, key):
        ck = (key, tuple(lay.sens))
        if ck not in self._sub:
            if len(self._sub) > 24:
                self._sub.clear()
            c = self.cands[key]
            M = self.m.maps[KMAP[key]][:, self.sc.rows(lay)]
            self._sub[ck] = M[:, :, c["I"] - I_LO, c["J"]]          # (cases, rows, n)
        return self._sub[ck]

    def move_elem(self, lay, e, cur):
        kind, rot, I, J, g = lay.el[e]
        rows = self.sc.rows(lay)
        GR, GQ = self.sc.group_resp(lay, rows)
        own = self.m.maps[KMAP[(kind, rot)]][:, rows, I - I_LO, J]
        if kind == "R":
            GR = GR.copy(); GR[:, :, g] -= own / N_R
        else:
            GQ = GQ.copy(); GQ[:, :, g] -= own
        Lnow = lay.string_lengths()
        others = np.array([lay.box(f) for f in range(len(lay.el)) if f != e])
        best = (cur, None)
        for r in (0, 90):
            key = (kind, r)
            c = self.cands[key]
            bx = c["box"]
            clash = ((bx[:, None, 0] < others[None, :, 2] + GAP) & (others[None, :, 0] < bx[:, None, 2] + GAP)
                     & (bx[:, None, 1] < others[None, :, 3] + GAP) & (others[None, :, 1] < bx[:, None, 3] + GAP)).any(1)
            ok = np.nonzero(~clash)[0]
            if len(ok) == 0:
                continue
            S = self.sub(lay, key)[:, :, ok]
            n = len(ok)
            GRb = np.repeat(GR[None], n, 0); GQb = np.repeat(GQ[None], n, 0)
            if kind == "R":
                GRb[:, :, :, g] += np.moveaxis(S, 2, 0) / N_R
            else:
                GQb[:, :, :, g] += np.moveaxis(S, 2, 0)
            L = np.repeat(np.array(Lnow)[None], n, 0)
            L[:, g] = self.string_for(lay, e, c["x"][ok], c["y"][ok])
            sc = self.sc.evaluate(GRb, GQb, self.m.T0[None, :, rows], L)
            k = int(np.argmin(sc))
            if sc[k] < best[0] - 1e-6:
                best = (float(sc[k]), (r, int(c["I"][ok[k]]), int(c["J"][ok[k]])))
        if best[1] is not None:
            lay.el[e][1:4] = list(best[1])
        return best[0]

    def move_sensor(self, lay, s, cur):
        G = lay.ngroups()
        GRall, GQall = self.sc.group_resp(lay, list(range(self.m.nobs)))
        L = np.array(lay.string_lengths())
        far = np.ones(len(self.sxy), bool)
        for o in (lay.sens[k] for k in range(G) if k != s):
            far &= np.hypot(*(self.sxy - self.sxy[o]).T) >= S_SPACING
        cand = np.nonzero(far)[0]
        n = len(cand)
        rows = np.zeros((n, NO + G), int)
        rows[:, :NO] = np.arange(NO)
        for k in range(G):
            rows[:, NO + k] = NO + (cand if k == s else lay.sens[k])
        GR = np.moveaxis(GRall[:, rows, :], 1, 0)
        GQ = np.moveaxis(GQall[:, rows, :], 1, 0)
        T0 = np.moveaxis(self.m.T0[:, rows], 1, 0)
        sc = self.sc.evaluate(GR, GQ, T0, np.repeat(L[None], n, 0))
        k = int(np.argmin(sc))
        if sc[k] < cur - 1e-6:
            lay.sens[s] = int(cand[k])
            return float(sc[k])
        return cur

    def permute_sensors(self, lay, cur):
        lays = []
        for p in itertools.permutations(range(len(lay.sens))):
            l2 = lay.copy(); l2.sens = [lay.sens[i] for i in p]; lays.append(l2)
        sc = self.sc.score_layouts(lays)
        k = int(np.argmin(sc))
        if sc[k] < cur - 1e-6:
            lay.sens = lays[k].sens
            return float(sc[k])
        return cur

    def swaps(self, lay, cur):
        """Swap two resistors' groups, or a transistor with a resistor's spot."""
        lays = []
        n = len(lay.el)
        for a in range(n):
            for b in range(a + 1, n):
                ea, eb = lay.el[a], lay.el[b]
                if ea[4] == eb[4] and ea[0] == eb[0]:
                    continue
                l2 = lay.copy()
                if ea[0] == eb[0]:
                    l2.el[a][4], l2.el[b][4] = eb[4], ea[4]
                else:
                    ok = False
                    for ra in (0, 90):
                        for rb in (0, 90):
                            l2.el[a][1:4] = [ra, eb[2], eb[3]]
                            l2.el[b][1:4] = [rb, ea[2], ea[3]]
                            if l2.valid():
                                ok = True
                                break
                        if ok:
                            break
                    if not ok:
                        continue
                lays.append(l2)
        if not lays:
            return cur
        sc = self.sc.score_layouts(lays)
        k = int(np.argmin(sc))
        if sc[k] < cur - 1e-6:
            lay.el = lays[k].el
            return float(sc[k])
        return cur

    def descend(self, lay, cur, max_sweeps=30):
        for sweep in range(max_sweeps):
            start = cur
            order = list(range(len(lay.el)))
            self.rng.shuffle(order)
            for e in order:
                cur = self.move_elem(lay, e, cur)
            for s in range(len(lay.sens)):
                cur = self.move_sensor(lay, s, cur)
            cur = self.permute_sensors(lay, cur)
            cur = self.swaps(lay, cur)
            if cur > start - 1e-4:
                break
        return cur

    def kick(self, lay, n=3):
        """Move n random elements: half the time anywhere, half the time within 6 mm of where they are."""
        l2 = lay.copy()
        local = self.rng.random() < 0.5
        for e in self.rng.choice(len(l2.el), n, replace=False):
            kind = l2.el[e][0]
            x0, y0 = l2.xy(e)
            for _ in range(200):
                r = int(self.rng.choice([0, 90]))
                c = self.cands[(kind, r)]
                if local:
                    near = np.nonzero(np.hypot(c["x"] - x0, c["y"] - y0) <= 6.0)[0]
                    if len(near) == 0:
                        continue
                    k = int(self.rng.choice(near))
                else:
                    k = int(self.rng.integers(len(c["I"])))
                old = list(l2.el[e])
                l2.el[e][1:4] = [r, int(c["I"][k]), int(c["J"][k])]
                if l2.valid():
                    break
                l2.el[e] = old
        if self.rng.random() < 0.5:
            s = int(self.rng.integers(len(l2.sens)))
            far = np.ones(len(self.sxy), bool)
            for o in (l2.sens[k] for k in range(len(l2.sens)) if k != s):
                far &= np.hypot(*(self.sxy - self.sxy[o]).T) >= S_SPACING
            l2.sens[s] = int(self.rng.choice(np.nonzero(far)[0]))
        return l2

    def repair(self, lay):
        """Move any element that is off the zone or on another one to its best free spot."""
        for _ in range(3):
            bad = [e for e in range(len(lay.el))
                   if not heater_ok(lay.el[e][0], lay.el[e][1], lay.el[e][3] * PITCH, Y0 + lay.el[e][2] * PITCH)
                   or any(hits(lay.box(e), lay.box(f), GAP) for f in range(len(lay.el)) if f != e)]
            if not bad:
                return
            for e in bad:
                self.move_elem(lay, e, 1e18)

    def run(self, lay, kicks=20, label=""):
        self.repair(lay)
        cur = float(self.sc.score_layouts([lay])[0])
        cur = self.descend(lay, cur)
        best, best_sc = lay.copy(), cur
        for k in range(kicks):
            l2 = self.kick(best, n=int(self.rng.integers(2, 5)))
            s2 = float(self.sc.score_layouts([l2])[0])
            s2 = self.descend(l2, s2)
            if s2 < best_sc - 1e-4:
                best, best_sc = l2.copy(), s2
        print("  %-14s score %.3f" % (label, best_sc), flush=True)
        return best, best_sc


# ----------------------------------------------------------------------------------------------
# starts
# ----------------------------------------------------------------------------------------------
def nearest_sensor(model, x, y):
    d = [math.hypot(J * PITCH - x, Y0 + I * PITCH - y) for I, J in model.sensor_nodes]
    return int(np.argmin(d))


def snap(v):
    return int(round(v / PITCH))


def snap_y(v):
    """An along-board position (board y) to its index."""
    return int(round((v - Y0) / PITCH))


def placed_elems():
    """The heater groups as build/placement.json has them."""
    place = TH.PLACE
    el = []
    for g, refs in enumerate(HEATER_REFS):
        if not all(r in place for r in refs):
            continue
        for ref in refs:
            x, y, rot, side = place[ref]
            el.append(["Q" if ref[0] == "Q" else "R", int(rot) % 180, snap_y(y), snap(x), g])
    return el


def add_random_group(lay, g, cands, rng, home=None):
    """Place group g's five resistors and transistor at random free spots round a random home."""
    home = home or (rng.uniform(5, O.W - 5), rng.uniform(ZONE_Y[0] + 4, ZONE_Y[1] - 4))
    n0 = len(lay.el)
    for kind in ["Q"] + ["R"] * N_R:
        for t in range(1200):
            r = int(rng.choice([0, 90]))
            c = cands[(kind, r)]
            if t < 400:                                   # near the home first, then anywhere free
                d = np.hypot(c["x"] - home[0], c["y"] - home[1])
                w = np.exp(-d / 10.0); w /= w.sum()
                k = int(rng.choice(len(w), p=w))
            else:
                k = int(rng.integers(len(c["I"])))
            lay.el.append([kind, r, int(c["I"][k]), int(c["J"][k]), g])
            e = len(lay.el) - 1                           # this one fits (the start's others are repaired later)
            if heater_ok(kind, r, c["x"][k], c["y"][k]) and not any(hits(lay.box(e), lay.box(f), GAP) for f in range(e)):
                break
            lay.el.pop()
        else:
            del lay.el[n0:]
            return False
    return True


def placed_layout(model, cands, rng, ng):
    el = [e for e in placed_elems() if e[4] < ng]
    lay = Layout(el, [])
    for g in range(1 + max(e[4] for e in el), ng):
        if not add_random_group(lay, g, cands, rng):
            raise RuntimeError("no room for group %d" % (g + 1))
    sens = []
    for r in SENSOR_REFS[:ng]:
        x, y = TH.PLACE[r][:2]
        sens.append(nearest_sensor(model, x, y))
    lay.sens = sens
    return lay


def seed_random(model, cands, rng, ng):
    for _ in range(300):
        lay = Layout([], [])
        homes = sorted([(rng.uniform(5, O.W - 5), rng.uniform(ZONE_Y[0] + 4, ZONE_Y[1] - 4)) for _ in range(ng)],
                       key=lambda h: h[1])
        if all(add_random_group(lay, g, cands, rng, homes[g]) for g in range(ng)):
            lay.sens = [int(v) for v in rng.choice(len(model.sensor_nodes), ng, replace=False)]
            return lay
    raise RuntimeError("no random start fits")


# ----------------------------------------------------------------------------------------------
# reports
# ----------------------------------------------------------------------------------------------
def layout_dict(model_nodes, lay):
    """The layout with refs: each group's resistors follow its string from +5V (the netlist runs +5V -> R511 -> R510
    -> ... -> R507 -> Q501, and the same in each group), so the one nearest +5V's entry takes the group's last ref."""
    out = {"heaters": [], "sensors": []}
    groups = lay.groups()
    for g in range(lay.ngroups()):
        order, _ = lay.string_order(g)
        for k, e in enumerate(order[::-1] + [groups[g]["Q"]]):
            kind, rot, I, J, gg = lay.el[e]
            out["heaters"].append(dict(ref=HEATER_REFS[g][k], group=g + 1, kind=kind, x=J * PITCH, y=Y0 + I * PITCH,
                                       rot=rot, side="B"))
    for k, s in enumerate(lay.sens):
        I, J = model_nodes[s] if not isinstance(s, tuple) else s
        out["sensors"].append(dict(ref=SENSOR_REFS[k], loop=k + 1, x=J * PITCH, y=Y0 + I * PITCH))
    out["string_mm"] = [round(v, 1) for v in lay.string_lengths()]
    return out


def layout_from_dict(d):
    el = [[h["kind"], int(h["rot"]), snap_y(h["y"]), snap(h["x"]), int(h["group"]) - 1] for h in d["heaters"]]
    return Layout(el, []), [(snap_y(s["y"]), snap(s["x"])) for s in d["sensors"]]


def clamped_powers(GsR, GsQ, b, split):
    """The loops' steady state with the firmware's clamps (0 .. 2 W per group): each loop either holds its sensor
    at the set point with its power inside the limits, or sits at 0 W with its sensor above the set point, or at
    2 W with it below.  Every combination tried; the one with the most loops regulating wins.
    Returns (P, {loop: limit it is held at})."""
    G = GsR.shape[-1]
    best = None
    P0, _, _ = solve_powers(GsR[None], GsQ[None], b[None], split, iters=40)
    P0 = np.nan_to_num(P0[0])
    starts = [np.clip(P0, 0.0, P_GROUP_MAX), np.full(G, 0.3), np.full(G, 1.0), np.full(G, 1.7)]

    def free_solve(state, act, P):
        """Newton on the free loops' sensors (each step the best of a few lengths)."""
        def res(P):
            fr, fq, dr, dq = shares(P, split)
            return (GsR * fr + GsQ * fq).sum(-1) - b
        F = res(P)
        for _ in range(60):
            n = np.abs(F[act]).max(initial=0)
            if n < 1e-9 or not act:
                break
            fr, fq, dr, dq = shares(P, split)
            Jm = GsR * dr + GsQ * dq
            try:
                step = np.linalg.solve(Jm[np.ix_(act, act)], F[act])
            except np.linalg.LinAlgError:
                return None, None
            best = (n, P, F)
            for t in STEPS:
                Pn = P.copy(); Pn[act] -= t * step
                Fn = res(Pn)
                if np.abs(Fn[act]).max() < best[0]:
                    best = (np.abs(Fn[act]).max(), Pn, Fn)
            if best[0] >= n:
                break
            _, P, F = best
        return P, F

    for state in itertools.product((None, 0.0, P_GROUP_MAX), repeat=G):
        act = [k for k in range(G) if state[k] is None]
        if best is not None and len(act) < best[0]:
            continue
        found = None
        for s0 in starts:
            P = np.array([s0[k] if v is None else v for k, v in enumerate(state)])
            P, F = free_solve(state, act, P)
            if P is not None and np.abs(F[act]).max(initial=0) <= 1e-6:
                found = (P, F)
                break
        if found is None and act:                  # Newton stalled: scipy's hybrid method from the same starts
            from scipy.optimize import root

            def res_act(pa, state=state, act=act):
                P = np.array([0.0 if v is None else v for v in state])
                P[act] = pa
                fr, fq, _, _ = shares(P, split)
                return ((GsR * fr + GsQ * fq).sum(-1) - b)[act]
            for s0 in starts:
                sol = root(res_act, np.asarray(s0)[act], method="hybr")
                if sol.success and np.abs(res_act(sol.x)).max() <= 1e-6:
                    P = np.array([0.0 if v is None else v for v in state])
                    P[act] = sol.x
                    fr, fq, _, _ = shares(P, split)
                    found = (P, (GsR * fr + GsQ * fq).sum(-1) - b)
                    break
        if found is None:
            continue
        P, F = found
        if any(P[k] < -1e-9 or P[k] > P_GROUP_MAX + 1e-9 for k in act):
            continue
        if any((state[k] == 0.0 and F[k] < -1e-9) or (state[k] == P_GROUP_MAX and F[k] > 1e-9) for k in range(G)):
            continue
        if best is None or len(act) > best[0]:
            best = (len(act), P.copy(), {k: state[k] for k in range(G) if state[k] is not None})
    if best is None:                 # nothing consistent (the response folds over): no steady state; every loop held
        return np.clip(P0, 0.0, P_GROUP_MAX), {k: "none" for k in range(G)}
    return best[1], best[2]


def direct(lay_el, sensor_nodes, tset, split, variant=None, cases=CASES):
    """A layout solved forward, no reciprocity: per case the groups' powers and the field, a loop that would need
    less than nothing (or more than 2 W) held at its limit and the others re-solved.  {case: dict(P, T, crit, sens,
    held, plate, G)}."""
    lay = Layout(lay_el, [])
    G = lay.ngroups()
    W = obs_matrix(sensor_nodes)
    out = {}
    for name in cases:
        p = Plate(name, **overrides(variant or {}, name))
        fR, fQ = [], []
        for g in range(G):
            qR = np.zeros(NXM * NYM); qQ = np.zeros(NXM * NYM)
            for kind, rot, I, J, gg in lay.el:
                if gg != g:
                    continue
                v = patch_vector(KMAP[(kind, rot)], I, J)
                if kind == "R":
                    qR += v / N_R
                else:
                    qQ += v
            fR.append(p.solve(qR)); fQ.append(p.solve(qQ))
        obs = W @ p.T0
        GsR = np.array([W @ f for f in fR]).T[NO:]
        GsQ = np.array([W @ f for f in fQ]).T[NO:]
        P, held = clamped_powers(GsR, GsQ, tset - obs[NO:], split)
        fr, fq, dr, dq = shares(P, split)
        T = p.T0 + sum(fr[g] * fR[g] + fq[g] * fQ[g] for g in range(G))
        out[name] = dict(P=P.copy(), T=T, crit=(W @ T)[:NC], sens=(W @ T)[NO:], held=sorted(held), plate=p,
                         G=GsR * dr + GsQ * dq, steady=not any(v == "none" for v in held.values()))
    return out


def bridge_flows(p, T):
    """Heat (W) leaving the zone through the cold slot's bridges and through the SMA slot's."""
    Tm = T.reshape(NXM, NYM)
    out = {}
    a, b, g = p.links[0]                              # the links along the board
    for name, x_edge, inward in (("cold bridges", O.ZONE[2], +1), ("SMA bridges", O.ZONE[3], -1)):
        i_in = int(np.argmin(np.abs(XS - (x_edge + 0.25 * inward))))
        i_out = i_in - inward
        sel = (a // NYM == min(i_in, i_out))
        out[name] = float((g[sel] * (Tm[i_in, :] - Tm[i_out, :])).sum())
    return out


def envelope(el, sensor_nodes, tset, split):
    """The air temperatures the loops hold over, flying with the cover: the warmest air (the hot day's conditions)
    at which no group has dropped to 0 W, and the coldest (prop wash) at which no group needs more than 2 W and all
    together no more than 5 W.  Also the coldest air at which no group needs more than 2 W whatever the total."""
    def ok_hot(t):
        r = direct(el, sensor_nodes, tset, split, variant={HOT: dict(t_air=t)}, cases=(HOT,))[HOT]
        return not r["held"]

    def ok_cold(t, total=None):                   # within the budget (--p-total, or the saved layout's)
        r = direct(el, sensor_nodes, tset, split, variant={WASH: dict(t_air=t)}, cases=(WASH,))[WASH]
        return not r["held"] and r["P"].sum() <= (P_TOTAL_CAP if total is None else total) + 1e-6

    def edge(ok, lo, hi):                 # ok(lo) true, ok(hi) false: the boundary
        if not ok(lo):
            return None
        if ok(hi):
            return hi
        for _ in range(9):
            m = 0.5 * (lo + hi)
            lo, hi = (m, hi) if ok(m) else (lo, m)
        return round(0.5 * (lo + hi), 1)

    lo = 40.0                                     # from the hot day up (cold air can run a group out of power); if a
    while lo > 0.0 and not ok_hot(lo):            # loop already sits at 0 W on the hot day (rev B at 65 C), from
        lo -= 5.0                                 # below it
    top = edge(ok_hot, lo, 70.0) if lo > 0.0 else None
    start = min(40.0, top - 0.5) if top is not None else 20.0
    bottom = edge(ok_cold, start, -40.0)
    bottom_groups = edge(lambda t: ok_cold(t, 1e9), start, -40.0)
    print("envelope (flight, cover): every loop regulating from %s C to %s C air within %.1f W (%s C with no total "
          "limit)" % (bottom, top, P_TOTAL_CAP, bottom_groups))
    return dict(coldest_air_c=bottom, warmest_air_c=top, coldest_air_no_total_limit_c=bottom_groups,
                budget_w=P_TOTAL_CAP)


def sensitivity(el, sensor_nodes, tset, split, hot=True):
    """The same layout with one of the model's guesses changed (sensitivity_variants()), and the 5 V rail at +-5 %."""
    global KR, P_GROUP_MAX
    out = {}

    def one(label, res):
        lab = res[LAB]["crit"]
        wash = np.abs(res[WASH]["crit"] - lab).max()
        hotd = np.abs(res[HOT]["crit"] - lab).max()
        worst = max(wash, hotd) if hot else wash
        Pmin = min(res[n]["P"].min() for n in CASES[:3 if hot else 2])
        Pw = res[WASH]["P"].sum()
        tmax = max(res[n]["crit"].max() for n in CASES)
        held = {n.split(",")[1].strip(): [k + 1 for k in res[n]["held"]] for n in CASES if res[n]["held"]}
        unsteady = [n.split(",")[1].strip() for n in CASES if not res[n]["steady"]]
        out[label] = dict(worst_c=None if unsteady else round(float(worst), 2), wash_c=round(float(wash), 2),
                          hot_c=round(float(hotd), 2), hottest_c=round(float(tmax), 2),
                          min_group_w=round(float(Pmin), 2), wash_total_w=round(float(Pw), 2), held=held,
                          no_steady_state=unsteady)
        if unsteady:
            print("  %-34s no steady state found in %s (a loop's response folds over)" % (label, unsteady), flush=True)
            return
        print("  %-34s worst %.2f C (prop wash %.2f, hot day %.2f), hottest %.1f C, smallest group %.2f W, prop-wash "
              "total %.2f W%s" % (label, worst, wash, hotd, tmax, Pmin, Pw,
                                  ("   loops held at a limit: %s" % held) if held else ""), flush=True)

    for label, v in sensitivity_variants()[1:]:
        one(label, direct(el, sensor_nodes, tset, split, variant=v))
    save = (KR, P_GROUP_MAX)
    for v in (4.75, 5.25):
        try:
            KR, P_GROUP_MAX = R_STRING / v ** 2, I_MAX * v
            res = direct(el, sensor_nodes, tset, split)
        finally:
            KR, P_GROUP_MAX = save
        one("5 V rail at %.2f V" % v, res)
    return out


def thermal_py_check(el, sensor_nodes, tset):
    """thermal.run3() itself on these positions (patched in, not edited): its patches, at(); equal and current split."""
    save = (TH.HEATER_GROUPS, TH.HEATER_ROTS, TH.HEATERS, TH.SENSORS, TH.T_SET)
    out = {}
    try:
        lay = Layout(el, [])
        G = lay.ngroups()
        groups = [[] for _ in range(G)]
        rots = [[] for _ in range(G)]
        for kind, rot, I, J, g in sorted(el, key=lambda e: (e[4], e[0] == "Q")):
            groups[g].append((Y0 + I * PITCH, J * PITCH)); rots[g].append(rot)
        TH.HEATER_GROUPS, TH.HEATER_ROTS = groups, rots
        TH.HEATERS = [h for g in groups for h in g]
        TH.SENSORS = [(Y0 + I * PITCH, J * PITCH) for I, J in sensor_nodes]
        TH.T_SET = tset
        for split in ("equal", "current"):
            r = {name: TH.run3(TH.CASES[name], split)[0] for name in CASES}
            lab = r[LAB]["crit"]
            worst = max(abs(r[n]["crit"][k] - lab[k]) for n in (WASH, HOT) for k in lab)
            out[split] = dict(worst_c=round(worst, 2), groups_w={n: r[n]["groups_w"] for n in CASES})
            print("thermal.py's run3 on the same positions (%s split, its patches): worst %.2f C; groups W %s" %
                  (split, worst, "; ".join("%s %s" % (n.split(",")[1].strip(), r[n]["groups_w"]) for n in CASES)))
    finally:
        TH.HEATER_GROUPS, TH.HEATER_ROTS, TH.HEATERS, TH.SENSORS, TH.T_SET = save
    return out


def show(el, sensor_nodes, tset, split, png=None, label="", robust=True, hot=True):
    """Forward re-solve and print: the per-part table, powers, hottest part, heat through the bridges, the loops'
    gains; thermal.py's own run3() on the same positions; the model's guesses moved one at a time; the envelope."""
    res = direct(el, sensor_nodes, tset, split)
    lab = res[LAB]
    print("\n%s: forward solve, set point %.0f C, split %s" % (label, tset, split))
    print("%-26s %s %6s %9s  %-24s %s" % ("case", " ".join("%6s" % ("G%d W" % (k + 1)) for k in range(len(lab["P"]))),
                                         "total", "max part", "bridges out W", "loops RGA diag"))
    rows = {}
    for name in CASES:
        r = res[name]
        fl = bridge_flows(r["plate"], r["T"])
        G = r["G"]
        rga = np.diag(G) * np.diag(np.linalg.inv(G)) if not r["held"] else np.full(len(r["P"]), np.nan)
        print("%-26s %s %6.2f %9.1f  cold %.2f, SMA %.2f   %s%s" % (
            name, " ".join("%6.2f" % v for v in r["P"]), r["P"].sum(), r["crit"].max(), fl["cold bridges"],
            fl["SMA bridges"], np.array2string(rga, precision=2),
            ("   loops held at a limit: %s" % [k + 1 for k in r["held"]]) if r["held"] else ""))
        rows[name] = dict(P=[round(float(v), 3) for v in r["P"]], max_part_c=round(float(r["crit"].max()), 2),
                          bridges_w={k: round(v, 3) for k, v in fl.items()}, held=[k + 1 for k in r["held"]],
                          sensors_c=[round(float(v), 2) for v in r["sens"]],
                          loop_gain_k_per_w=[round(float(G[k, k]), 2) for k in range(len(r["P"]))],
                          rga_diag=[round(float(v), 2) for v in rga])
    print("%-24s %9s %9s %9s" % ("part", "lab C", "wash-lab", "hot-lab"))
    table = []
    for k, (n, _) in enumerate(CRIT):
        a = res[WASH]["crit"][k] - lab["crit"][k]
        b = res[HOT]["crit"][k] - lab["crit"][k]
        table.append(dict(part=n, lab_c=round(float(lab["crit"][k]), 2), wash_minus_lab=round(float(a), 2),
                          hot_minus_lab=round(float(b), 2)))
        print("%-24s %9.2f %+9.2f %+9.2f" % (n, lab["crit"][k], a, b))
    worst_wash = max(abs(t["wash_minus_lab"]) for t in table)
    worst_hot = max(abs(t["hot_minus_lab"]) for t in table)
    worst = max(worst_wash, worst_hot) if hot else worst_wash
    print("worst |flight - lab| %.2f C (prop wash %.2f C, hot day %.2f C%s)" %
          (worst, worst_wash, worst_hot, "" if hot else ": not counted"))
    for name in CASES:
        print("  sensors in %-26s %s" % (name, np.array2string(res[name]["sens"], precision=2)))
    th = thermal_py_check(el, sensor_nodes, tset)
    out = dict(cases=rows, table=table, worst_c=round(float(worst), 2), worst_wash_c=round(float(worst_wash), 2),
               worst_hot_c=round(float(worst_hot), 2), thermal_py=th)
    out["envelope"] = envelope(el, sensor_nodes, tset, split)
    if robust:
        out["sensitivity"] = sensitivity(el, sensor_nodes, tset, split, hot)
    if png:
        draw(res, el, sensor_nodes, png, "%s, set point %.0f C" % (label, tset))
    return out


COLORS = ["#00e5ff", "#7CFC00", "#ff00ff", "#ffa500"]


def draw(res, el, sensor_nodes, png, title):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle
    fig, axs = plt.subplots(1, 3, figsize=(14, 7.2))
    solid = res[LAB]["plate"].solid
    ext = (0, O.W, O.L, Y0)                       # the plate runs from Y0 (DroneChirp-ECP5: the digital region's top)
    panels = [(res[LAB]["T"], LAB + " (C)", "inferno"),
              (res[WASH]["T"] - res[LAB]["T"], "prop wash minus lab (C)", "coolwarm"),
              (res[HOT]["T"] - res[LAB]["T"], "hot day minus lab (C)", "coolwarm")]
    for ax, (T, ttl, cmap) in zip(axs, panels):
        Tm = np.where(solid, T.reshape(NXM, NYM), np.nan)
        if cmap == "coolwarm":
            v = min(np.nanmax(np.abs(Tm[I_LO:I_HI, :])), 6.0)
            im = ax.imshow(Tm, extent=ext, cmap=cmap, vmin=-v, vmax=v, interpolation="nearest")
        else:
            im = ax.imshow(Tm, extent=ext, cmap=cmap, interpolation="nearest")
        fig.colorbar(im, ax=ax, shrink=0.6)
        for kind, rot, I, J, g in el:
            x0, y0, x1, y1 = bbox(kind, rot, J * PITCH, Y0 + I * PITCH)
            ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fill=False, ec=COLORS[g],
                                   lw=1.2 if kind == "R" else 2.0, ls="-" if kind == "R" else "--"))
        for k, (I, J) in enumerate(sensor_nodes):
            ax.plot(J * PITCH, Y0 + I * PITCH, "s", mfc="none", mec=COLORS[k], ms=8, mew=2)
            ax.annotate(SENSOR_REFS[k], (J * PITCH, Y0 + I * PITCH), fontsize=7, color="k", xytext=(4, 4),
                        textcoords="offset points")
        for n, pts in CRIT:
            for px, py in (pts if len(pts) == 1 else [(np.mean([p[0] for p in pts]), np.mean([p[1] for p in pts]))]):
                ax.plot(py, px, "k+", ms=7)
        ax.set_title(ttl, fontsize=9)
        ax.set_xlabel("board x (mm)")
        ax.set_ylim(O.ZONE[3] + 4, O.ZONE[2] - 4)
    axs[0].set_ylabel("board y (mm)")
    fig.suptitle(title + "  (groups 1 cyan, 2 green, 3 magenta, 4 orange; dashed = the pass transistor; squares = loop sensors; "
                 "+ = critical parts)", fontsize=9)
    fig.tight_layout()
    os.makedirs(os.path.dirname(os.path.abspath(png)), exist_ok=True)
    fig.savefig(png, dpi=110)
    print("wrote", png)


def print_result(model, lay, sc, tset, split, title=""):
    det = sc.score_layouts([lay], detail=True)
    d = layout_dict(model.sensor_nodes, lay)
    print("\n== %s  set point %.0f C, %d groups, split %s: worst |flight - lab| %.2f C (score %.3f), hottest part "
          "%.1f C" % (title, tset, lay.ngroups(), split, det["worst"][0], det["score"][0], det["tmax"][0]), flush=True)
    for h in d["heaters"]:
        print("   %-5s group %d  %s  x %5.2f  y %5.2f  rot %3d  B" % (h["ref"], h["group"], h["kind"], h["x"], h["y"],
                                                                     h["rot"]))
    for s in d["sensors"]:
        print("   %-5s loop %d  x %5.2f  y %5.2f  F" % (s["ref"], s["loop"], s["x"], s["y"]))
    print("   strings (mm): %s" % d["string_mm"])
    P = det["P"][0]
    for c, name in enumerate(CASES):
        print("   %-26s groups W %s  total %.2f" % (name, np.array2string(P[c], precision=2), P[c].sum()))
    dd = det["d"][0]
    for k, (n, _) in enumerate(CRIT):
        print("   %-24s %+9.2f %9s" % (n, dd[0, k], ("%+.2f" % dd[1, k]) if dd.shape[0] > 1 else "-"))
    print("   loop gains G_kk (K/W) per case: %s; RGA diag: %s; Niederlinski: %s" %
          (np.array2string(det["gains"][0][:len(sc.used)], precision=1),
           np.array2string(det["rga"][0][:len(sc.used)], precision=2),
           np.array2string(det["nied"][0][:len(sc.used)], precision=2)), flush=True)
    if model.nvar > 1:
        print("   worst per variant: %s" % "; ".join("%s %.2f" % (lb, w) for (lb, _), w in
                                                       zip(model.variants, det["worst_var"][0])), flush=True)
    if TIMING is not None:
        tw = timing_worst(det)
        d["timing"] = tw
        print("   timing (worst over the variants and cases, against each path's budget): worst %.0f %% of budget; %s"
              % (100 * tw["worst_frac"], "; ".join(("%s %.4f dB (%.0f %%)" if k.startswith("L") else
                                                    "%s %.2f ps (%.0f %%)") % (k, v["ps"], 100 * v["frac"])
                                                   for k, v in tw["paths"].items())), flush=True)
    return det, d


def timing_worst(det):
    """--objective timing: each path id's worst drift (ps) over its rows, the variants and the cases, for layout 0."""
    tps, tf = det["tps"][0], det["tfrac"][0]                 # (K, cases, paths)
    out = {}
    for i, pid in enumerate(TIMING["ids"]):
        ps, fr = float(tps[..., i].max()), float(tf[..., i].max())
        if pid not in out or fr > out[pid]["frac"]:
            out[pid] = dict(ps=round(ps, 4 if pid.startswith("L") else 2), frac=round(fr, 3), budget_ps=float(TIMING["budget"][i]),
                            label=TIMING["labels"][i])
    return dict(worst_frac=round(float(tf.max()), 3), paths=out)


def setup_timing(only=None):
    """--objective timing: sim/thermal_timing.py's parts as extra observation rows (EXTRA), its paths as weights (only:
    the path ids to score, e.g. P2f, P3, P4; all if None)."""
    global EXTRA, NO, TIMING
    sys.modules.setdefault("thermal_layout", sys.modules[__name__])     # (run as a script: one module, not two)
    import thermal_timing as TT
    P = TT.parts()
    names = list(P)
    EXTRA = [(n, [TH.xy(r) for r in P[n]]) for n in names]
    # (Thermal agent T1, 2026-12-01) the level paths, only when --paths names them (L, Ls): sim/thermal_timing.py's
    # level points as further rows, each path's weights in dB/C and its budget in dB.  The timing paths then become
    # walls as well (TIMING["wall"]): a layout may not buy level with a timing path over its budget.
    lev = [i for i in (only or ()) if i in TT.LEVEL_BUDGET and TT.LEVEL_BUDGET[i][0]]
    LP = TT.level_points() if lev else {}
    lnames = list(LP)
    EXTRA += [("level " + n, [(by, bx) for bx, by in LP[n]]) for n in lnames]
    NO = NC + len(EXTRA)
    PS = [p for p in TT.paths(P) if not only or p[0] in only]
    LS = [p for p in TT.level_paths(LP) if p[0] in lev]
    W = np.zeros((len(PS) + len(LS), NO))
    for i, (pid, label, budget, terms) in enumerate(PS):
        for tname, key, ns in terms:
            for n in ns:
                W[i, NC + names.index(n)] += abs(TT.TEMPCO[key][0]) / len(ns)
    for i, (pid, label, budget, terms) in enumerate(LS):
        for tname, key, ns in terms:
            for n in ns:
                W[len(PS) + i, NC + len(names) + lnames.index(n)] += abs(TT.level_coef(key)[0]) / len(ns)
    PS = PS + LS
    TIMING = dict(W=W, budget=np.array([b for _, _, b, _ in PS], float), labels=[lb for _, lb, _, _ in PS],
                  ids=[pid for pid, _, _, _ in PS])
    if LS:
        TIMING["wall"] = np.array([pid not in lev for pid, _, _, _ in PS])
        # the score's main term is then the mean of each group's worst fraction (the timing paths together, and each
        # level id), so the search works on every one of them, not only on whichever is furthest over
        TIMING["groups"] = [TIMING["wall"]] + [np.array([pid == i for pid, _, _, _ in PS]) for i in lev]
        print("level objective: %d level points, %d level paths (%s; budgets %s dB); the timing paths are walls at "
              "their budgets" % (len(lnames), len(LS), ", ".join(lev),
                                 ", ".join("%g" % TT.LEVEL_BUDGET[i][0] for i in lev)), flush=True)
    print("timing objective: %d parts observed beside the %d critical ones, %d paths (%s); score = %.2f x the worst "
          "path's drift / budget + %.2f x the worst C" % (len(EXTRA), NC, len(PS), ", ".join(sorted(set(TIMING["ids"]))),
                                                          T_SCALE, C_WEIGHT), flush=True)


# ----------------------------------------------------------------------------------------------
def optimise(a):
    rng = np.random.default_rng(a.seed)
    moving = SENSOR_REFS[:NG]
    snodes = sensor_candidates(moving, thin=1.4 if a.sensors_anywhere else 0.9, anywhere=a.sensors_anywhere)
    model = Model(snodes, variants=robust_variants(a.robust))
    sc = Scorer(model, a.tset, a.split, hot=not a.no_hot, string_max=a.string_max, t_part_max=a.t_part_max)
    coarse = heater_candidates(2)
    fine = heater_candidates(1)
    print("%d groups; heater spots (1 mm lattice): %s; bottom keep-outs %s" % (
        NG, {"%s%d" % k: len(v["I"]) for k, v in coarse.items()}, [r for r, _ in BOTTOM_KEEP]), flush=True)
    S = Search(sc, coarse, rng)
    starts = []
    if a.start:
        for f in a.start:
            for k, d in enumerate(json.load(open(f))["layouts"]):
                lay, _ = layout_from_dict(d)
                if lay.ngroups() > NG:
                    continue
                for g in range(lay.ngroups(), NG):       # --groups 5 from a four-group file: the fifth at random
                    if not add_random_group(lay, g, coarse, rng):
                        raise RuntimeError("no room for group %d" % (g + 1))
                lay.sens = [nearest_sensor(model, s["x"], s["y"]) for s in d["sensors"]][:NG]
                sxy = np.array([(J * PITCH, I * PITCH) for I, J in model.sensor_nodes])
                while len(lay.sens) < NG:                # (and its sensor: a random spot clear of the others)
                    far = np.ones(len(sxy), bool)
                    for o in lay.sens:
                        far &= np.hypot(*(sxy - sxy[o]).T) >= S_SPACING
                    lay.sens.append(int(rng.choice(np.nonzero(far)[0])))
                starts.append(("%s #%d" % (os.path.basename(f)[:-5], k + 1), lay))
    else:
        starts.append(("placed", placed_layout(model, coarse, rng, NG)))
    for k in range(a.restarts):
        starts.append(("random %d" % k, seed_random(model, coarse, rng, NG)))
    found = []
    t = time.time()
    for label, lay in starts:
        best, s = S.run(lay, kicks=a.kicks, label=label)
        found.append((s, label, best))
    print("search: %.0f s" % (time.time() - t), flush=True)
    found.sort(key=lambda f: f[0])
    F = Search(sc, fine, rng)
    polished, seen = [], []
    for s, label, lay in found:
        sig = sorted((e[0], e[2] // 4, e[3] // 4) for e in lay.el)
        if any(sig == o for o in seen):
            continue
        seen.append(sig)
        s2 = F.descend(lay, s, max_sweeps=10)
        polished.append((s2, label, lay))
        if len(polished) >= a.keep:
            break
    polished.sort(key=lambda f: f[0])
    results = []
    for rank, (s, label, lay) in enumerate(polished):
        det, d = print_result(model, lay, sc, a.tset, a.split, "layout %d (from %s)" % (rank + 1, label))
        d.update(label=label, score=round(float(s), 3), worst_c=round(float(det["worst"][0]), 2),
                 hottest_part_c=round(float(det["tmax"][0]), 2),
                 powers_w={n: [round(float(v), 3) for v in det["P"][0][c]] for c, n in enumerate(CASES)},
                 rga_diag=[[round(float(v), 2) for v in row] for row in det["rga"][0][:len(sc.used)]],
                 worst_by_variant={lb: round(float(w), 2) for (lb, _), w in zip(model.variants, det["worst_var"][0])},
                 table=[dict(part=n, wash_minus_lab=round(float(det["d"][0][0, k]), 2),
                             hot_minus_lab=(round(float(det["d"][0][1, k]), 2) if det["d"].shape[1] > 1 else None))
                        for k, (n, _) in enumerate(CRIT)])
        results.append(d)
    out = dict(model=model_info(a.model), robust=[lb for lb, _ in model.variants], objective=a.objective,
               c_weight=C_WEIGHT if TIMING is not None else None, t_scale=T_SCALE if TIMING is not None else None,
               tset=a.tset, groups=NG, split=a.split, hot=not a.no_hot, string_max=a.string_max,
               t_part_max=a.t_part_max, seed=a.seed, exit_keep=EXIT_KEEP, p_min=P_MIN, p_max=P_CAP, r_string=R_STRING, i_max=I_MAX,
               p_total=P_TOTAL_CAP, layouts=results)
    if a.json:
        os.makedirs(os.path.dirname(os.path.abspath(a.json)), exist_ok=True)
        json.dump(out, open(a.json, "w"), indent=1)
        print("wrote", a.json, flush=True)


def robust_variants(labels):
    """The nominal and the --robust variants (labels from sensitivity_variants())."""
    return [("nominal", {})] + [(lb, variant_by_label(lb)) for lb in (labels or [])]


def model_info(name):
    """The model's inputs per case, and any what-if, for the result file."""
    moved = {n: TH.PART_POINTS[n][0][::-1] for n, refs, w, c in TH.PART_SPECS
             if TH.PART_POINTS[n] != [TH.xy(r) for r in refs]}
    return dict(name=name, cases={c: base_case(c) for c in CASES}, h_sens=H_SENS, parts_moved=moved)


# (2026-12-18) The environment the plate was built in: every variable sim/thermal.py reads for the board (the layers,
# the bridges' copper and its 8-layer reading, In4 on the centre bridge, the body copper, the placement), and the pass
# devices' drain pours (sim/thermal_passdev.py's; T2's runs set them).  --json records it as "env" (paths relative to
# the tree, None for unset), and firmware/tools/heater_design.py applies it, or stops, when it derives the gains from
# the file.  DRONECHIRP_HEATER is not in it: the file's r_string records the string.
SOLVE_ENV = ("DRONECHIRP_LAYERS", "THERMAL_BRIDGES", "THERMAL_BRIDGE8", "THERMAL_STRIP8", "THERMAL_IN4_CENTRE",
             "THERMAL_BODY8", "THERMAL_PLACEMENT", "THERMAL_POUR_GROUPS")
SOLVE_ENV_PATHS = ("THERMAL_BRIDGES", "THERMAL_PLACEMENT")     # JSON[:MODE], a path from the working directory


def solve_env():
    out = {}
    for k in SOLVE_ENV:
        v = os.environ.get(k) or None
        if v and k in SOLVE_ENV_PATHS:
            p, sep, mode = v.partition(":")
            v = os.path.relpath(os.path.abspath(p), ROOT) + sep + mode
        out[k] = v
    return out


def main():
    global P_MIN, P_CAP, P_TOTAL_CAP, NG, BOTTOM_KEEP, HARD_FOLD, R_STRING, I_MAX, KR, P_GROUP_MAX, HOT_WEIGHT, BASE, H_SENS, C_WEIGHT
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--tset", type=float, help="set point, C (default 65; --show: the file's)")
    ap.add_argument("--groups", type=int, default=3, choices=[3, 4, 5])
    ap.add_argument("--split", choices=["current", "equal"], default="current")
    ap.add_argument("--no-hot", action="store_true", help="leave the hot day out of the score")
    ap.add_argument("--hot-weight", type=float, default=1.0,
                    help="the hot day's swing counts at this weight in the score (0.75: 2.0 C there scores as 1.5 C)")
    ap.add_argument("--restarts", type=int, default=10, help="random starts beside the placed layout")
    ap.add_argument("--kicks", type=int, default=12)
    ap.add_argument("--keep", type=int, default=3)
    ap.add_argument("--string-max", type=float, default=STRING_MAX)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--json")
    ap.add_argument("--show", help="a saved layout file (its layouts), or 'placed'")
    ap.add_argument("--which", type=int, default=0, help="--show: which layout in the file (0 = best)")
    ap.add_argument("--png")
    ap.add_argument("--no-robust", action="store_true", help="--show: skip the sensitivity check")
    ap.add_argument("--t-part-max", type=float, default=T_PART_MAX)
    ap.add_argument("--out", help="--show: write what it found as JSON")
    ap.add_argument("--p-min", type=float, default=P_MIN, help="the least power any group may run at, W")
    ap.add_argument("--heater", metavar="R_STRING,I_MAX",
                    help="the heater circuit, if not DRONECHIRP_HEATER's (R_STRING, I_MAX: default 7.5,0.5, five 1.5 ohm"
                         " at 0.50 A; 1r2 6.0,0.6; the pod's 2 ohm 10,0.4); sets the hardware limit per group"
                         " (I_MAX x 5 V) and the resistors' share of a group's power (R_STRING / 25 V^2)")
    ap.add_argument("--p-max", type=float, help="the search's ceiling per group, W (default: the hardware's, I_MAX x 5 V)")
    ap.add_argument("--p-total", type=float, default=P_TOTAL_MAX, help="the search's ceiling in prop wash, W")
    ap.add_argument("--start", nargs="+", help="start from the layouts in these saved files (with --restarts 0)")
    ap.add_argument("--exit-keep", help="the centre exit's keep-out as x0,y0,x1,y1 (default %s)" % (EXIT_KEEP,))
    ap.add_argument("--keep-bottom", action="append", default=[], metavar="x0,y0,x1,y1",
                    help="one more bottom keep-out for the heaters (board frame, mm); repeat for more (e.g. the transmit "
                         "lanes' via fences in the GNSS strip, if they are fenced)")
    ap.add_argument("--hard-fold", action="store_true",
                    help="score a layout with no steady state as unusable (rev A's rule), not by how far it misses")
    ap.add_argument("--sensors-anywhere", action="store_true",
                    help="what-if: a sensor may sit anywhere on top, the parts already there ignored")
    ap.add_argument("--model", choices=["cover", "single-h"], default="cover",
                    help="the model's inputs per case: thermal.CASES (the cover's per-case h, the default), or "
                         "single-h (thermal.SINGLE_H: one h of 4 over the zone, the 2026-11-25 acceptance's model)")
    ap.add_argument("--robust", nargs="+", metavar="LABEL",
                    help="search for the worst over the nominal and these variants (labels as --show's sensitivity "
                         "prints them, e.g. 'flight zone h -25 %%'); every rule holds in each")
    ap.add_argument("--list-variants", action="store_true", help="print the sensitivity's variants and stop")
    ap.add_argument("--h-sens", type=float, default=H_SENS * 100,
                    help="the sensitivity's step on each h, %%%% (default %.0f); --robust's labels follow it" % (H_SENS * 100))
    ap.add_argument("--zone-h", metavar="LAB,FLIGHT",
                    help="what-if: the cover's h over the zone, lab and flight (W/m2 K), in place of thermal.CASES'")
    ap.add_argument("--part-at", action="append", default=[], metavar="NAME@x,y",
                    help="what-if: a part's heat (a thermal.PART_SPECS name, e.g. 'REFCLK buffer') at board (x, y), e.g. "
                         "out of the zone; repeat for more")
    ap.add_argument("--objective", choices=["temp", "timing"], default="temp",
                    help="what the search minimises: temp, the critical parts' worst |flight - lab| (C); timing "
                         "(thermal agent 2), the worst timing path's drift against its budget (sim/thermal_timing.py: each "
                         "part's ps/C times its own |flight - lab|, summed along the path), plus --c-weight x the C worst")
    ap.add_argument("--c-weight", type=float, default=C_WEIGHT, help="--objective timing: the C worst's weight")
    ap.add_argument("--paths", help="--objective timing: score only these path ids, comma-separated (e.g. P2f,P3,P4)")
    ap.add_argument("--lab-still", action="store_true",
                    help="what-if: the lab calibration in still air (the procedure until 2026-11-26), not with the fan")
    a = ap.parse_args()
    H_SENS = a.h_sens / 100.0
    BASE = dict(TH.SINGLE_H) if a.model == "single-h" else {}
    if a.zone_h:
        hl, hf = (float(v) for v in a.zone_h.split(","))
        for c in CASES:
            BASE[c] = dict(BASE.get(c, {}), h_zone=hl if c == LAB else hf)
    if a.lab_still:
        BASE[LAB] = dict(BASE.get(LAB, {}), h_zone=TH.CASES[LAB_STILL]["h_zone"], h_rest=TH.CASES[LAB_STILL]["h_rest"])
    for item in a.part_at:
        nm, at = item.split("@")
        x, y = (float(v) for v in at.split(","))
        TH.PART_POINTS[nm] = [(y, x)] * len(TH.PART_POINTS[nm])      # thermal.py's frame: (board y, board x)
        print("what-if: %s's heat at board (%.1f, %.1f)" % (nm, x, y))
    if a.list_variants:
        for lb, v in sensitivity_variants():
            print("%-36s %s" % (lb, v))
        return
    if a.heater:
        R_STRING, I_MAX = (float(v) for v in a.heater.split(","))
        KR, P_GROUP_MAX = R_STRING / V_HEAT ** 2, I_MAX * V_HEAT
        TH.R_STRING = R_STRING
    P_MIN, P_CAP, P_TOTAL_CAP = a.p_min, (a.p_max if a.p_max is not None else P_GROUP_MAX), a.p_total
    HARD_FOLD = a.hard_fold
    HOT_WEIGHT = a.hot_weight
    if a.exit_keep:
        EXIT_KEEP[:] = [tuple(float(v) for v in a.exit_keep.split(","))]
    BOTTOM_KEEP = bottom_keep() + [("--keep-bottom %d" % (k + 1), tuple(float(v) for v in r.split(",")))
                                   for k, r in enumerate(a.keep_bottom)]
    if a.show and a.show != "placed" and a.tset is None:
        a.tset = json.load(open(a.show))["tset"]
    if a.tset is None:
        a.tset = 65.0
    if a.show:
        if a.show == "placed":
            el = placed_elems()
            ng = 1 + max(e[4] for e in el)
            nodes = [(snap_y(TH.PLACE[r][1]), snap(TH.PLACE[r][0])) for r in SENSOR_REFS[:ng]]
            r = show(el, nodes, a.tset, a.split, a.png, "placed (build/placement.json)", robust=not a.no_robust,
                     hot=not a.no_hot)
            if a.json:                   # the placed layout in the search's file format (a --start, heater_design.py)
                heaters = []
                for g, refs in enumerate(HEATER_REFS[:ng]):
                    for ref in refs:
                        x, y, rot, side = TH.PLACE[ref]
                        heaters.append(dict(ref=ref, group=g + 1, kind="Q" if ref[0] == "Q" else "R", x=snap(x) * PITCH,
                                            y=Y0 + snap_y(y) * PITCH, rot=int(rot) % 180, side="B"))
                sensors = [dict(ref=s, loop=k + 1, x=I_J[1] * PITCH, y=Y0 + I_J[0] * PITCH)
                           for k, (s, I_J) in enumerate(zip(SENSOR_REFS[:ng], nodes))]
                lay = Layout(el, [])
                c = r["cases"]
                entry = dict(heaters=heaters, sensors=sensors, string_mm=[round(v, 1) for v in lay.string_lengths()],
                             label="placed (build/placement.json)", worst_c=r["worst_c"],
                             hottest_part_c=max(v["max_part_c"] for v in c.values()),
                             powers_w={n: c[n]["P"] for n in CASES}, table=r["table"], check=r)
                json.dump(dict(model=model_info(a.model), placement=dict(frozen=os.path.relpath(TH.PLACEMENT, ROOT)),
                               env=solve_env(), tset=a.tset, groups=ng, split=a.split, hot=not a.no_hot,
                               string_max=a.string_max,
                               t_part_max=a.t_part_max, exit_keep=EXIT_KEEP, p_min=P_MIN, p_max=P_CAP, r_string=R_STRING, i_max=I_MAX,
                               p_total=P_TOTAL_CAP, layouts=[entry]), open(a.json, "w"), indent=1)
                print("wrote", a.json)
        else:
            d = json.load(open(a.show))
            if a.p_total == P_TOTAL_MAX and d.get("p_total"):          # the budget the layout was searched for
                P_TOTAL_CAP = d["p_total"]
            lay, nodes = layout_from_dict(d["layouts"][a.which])
            r = show(lay.el, nodes, a.tset, d.get("split", a.split), a.png,
                     "%s layout %d" % (os.path.basename(a.show), a.which + 1), robust=not a.no_robust,
                     hot=d.get("hot", True) and not a.no_hot)
            r["layout"] = d["layouts"][a.which]
        if a.out:
            r["tset"] = a.tset
            json.dump(r, open(a.out, "w"), indent=1)
            print("wrote", a.out)
        return
    NG = a.groups
    if a.objective == "timing":
        C_WEIGHT = a.c_weight
        setup_timing(a.paths.split(",") if a.paths else None)
    optimise(a)


if __name__ == "__main__":
    main()
