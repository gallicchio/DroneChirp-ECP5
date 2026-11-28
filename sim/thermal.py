#!/usr/bin/env python3
"""thermal.py - steady-state temperature of the pod: how much heater the regulated zone needs,
and how evenly it holds the parts that set the signal.

The pod is a 2D plate on a 0.5 mm grid.  Each cell conducts in-plane through its copper (the
sheet conductance k*t summed over the four layers, weighted by each layer's copper fraction) and
loses heat from both faces to the air (h per face, per case below).  The SYZYGY connector region
is tied to the Brain-1 (whose own temperature sits above the air because of its Zynq), the two
required mounting holes are tied to it through their standoffs, and each SMA loses heat down its
cable or barrel.  Slots (milled through every layer) cut the plate; bridges across them carry
only the copper their lines need.

The geometry comes from gen/outline.py (the T-shaped outline and its cutaways, the slots and their bridges, the
zone, the holes, the jacks), and the parts, heaters and sensors from where build/placement.json puts them, so a new
floorplan needs no edit here.  This file's frame is the board's turned: its x is the board's y (along the length,
from the connector end), its y the board's x (across).

Rev B (2026-11-23, docs/REVB.md): the 80 x 155.5 mm outline with the GNSS strip, four heater groups and four loop
sensors (U505-U508), and the parts that set the signal found by value in the netlist (hardware/checks/netlist.net):
the PLL, the fanout, both transmit flip-flops and both GNSS samplers (NB7V52M), the baluns, the four PE42540s, the
eight filter rows (walked through their integrated parts, gen/bank.INLINE_PARTS) and each row's integrated parts
alone, the attenuators, the ADL5904s, the LTC6957-1 and each lane's four SAWs.  Their dissipations, from the data
sheets, are listed above PART_SPECS.  $THERMAL_PLACEMENT names a frozen copy of build/placement.json.

Cases: still air in the lab, the drone's propeller wash, and either with a cover (a printed
shell lined with foam over both faces of the zone, open guards outside it; each case with its
own effective h, from mech/'s estimate: lab 3.17, flight 4.30 W/m^2K over the zone, CASES) or
without.  For each, the heater power that holds the zone's control sensor at the set point, and
the spread of temperature over the parts that matter.

How a heater group's power divides between its five resistors and its pass transistor (BSP295; BCP56 until 2026-11-27): split="equal" gives each of its parts a
sixth (the default here, which firmware/tools/heater_design.py's linear gains rely on); split="current" follows the
circuit (P = 5 V x I, the resistors take I^2 x R_STRING = 0.30 P^2 with the default 7.5 ohm string, 0.24 with
DRONECHIRP_HEATER=1r2's 6.0; the transistor and its 1 ohm the rest), which is what sim/thermal_layout.py optimises with.

    python3 sim/thermal.py [--json build/thermal.json] [--png docs/images/thermal.png]

Numbers that are estimates, not measurements: every h, the connector's and standoffs'
conductances, the SMAs', the Brain-1's temperature, the parts' dissipations (PLAN.md section 9).
"""
import argparse
import json
import os
import sys

import numpy as np
from scipy import sparse
from scipy.sparse import linalg as spla

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "gen"))
import outline as O  # noqa: E402

D = 0.5e-3                      # grid pitch, m
K_CU = 390.0                    # W/m K
OZ1, OZ05 = 35e-6, 15.2e-6      # JLC06161H-7628: 1 oz outer, 0.0152 mm inner (DroneChirp-ECP5; the pod: 17.5)


def _sheet6(fr_l1=0.6, fr_l2=1.0, fr_l3=0.6, fr_l4=0.6, fr_l5=0.5, fr_l6=1.0):
    """In-plane conductance per square, W/K.  DroneChirp-ECP5's six layers: l1 F.Cu, l2 In1 (ground), l3 In2, l4 B.Cu
    (the pod's four, their meaning kept), l5 In3 (signals and pours), l6 In4 (ground)."""
    return K_CU * (OZ1 * fr_l1 + OZ05 * (fr_l2 + fr_l3 + fr_l5 + fr_l6) + OZ1 * fr_l4) + 0.3 * 1.6e-3


# ---- the 8-layer study (docs/STACK_8LAYER_PLAN.md, option C; Layout agent 9, 2026-11-27): DRONECHIRP_LAYERS=8 --------
# JLC08161H-7628: F | In1 GND | In2 sig | In3 GND | In4 supplies | In5 sig | In6 GND | B (sim/em_lib/stacks.py).  The
# layer keys keep their names: l1 F.Cu, l2 In1, l3 In2, l4 B.Cu, l5 In3 (now a GND plane), l6 In4 (now the supplies'
# split plane), and two more, l7 In5 (signals), l8 In6 (GND).  Unset (or 6), nothing below changes the six-layer model.
NCU = 8 if os.environ.get("DRONECHIRP_LAYERS") == "8" else 6
BODY8 = dict(fr_l1=0.6, fr_l2=1.0, fr_l3=0.6, fr_l4=0.6, fr_l5=1.0, fr_l6=0.8, fr_l7=0.5, fr_l8=1.0)
if os.environ.get("THERMAL_BODY8"):            # e.g. "fr_l6=0.6,fr_l7=0.3": the zone's and the board's copper, changed
    BODY8.update({k: float(v) for k, v in (kv.split("=") for kv in os.environ["THERMAL_BODY8"].split(","))})


def sheet(**fr):
    """In-plane conductance per square, W/K: the six-layer sum (_sheet6), or with DRONECHIRP_LAYERS=8 the eight layers'
    (missing keys from BODY8, the board's copper away from the bridges)."""
    if NCU != 8:
        return _sheet6(**fr)
    f = dict(BODY8, **fr)
    return K_CU * (OZ1 * f["fr_l1"] + OZ05 * (f["fr_l2"] + f["fr_l3"] + f["fr_l5"] + f["fr_l6"] + f["fr_l7"] + f["fr_l8"])
                   + OZ1 * f["fr_l4"]) + 0.3 * 1.6e-3


# ---- the floorplan, from gen/outline.py, in this file's frame: a board rectangle (x0, y0, x1, y1) becomes
# (y0, y1, x0, x1) ----
def _m(x0, y0, x1, y1):
    return (y0, y1, x0, x1)


# DroneChirp-ECP5: one rectangle, the digital region (y from O.DIG_Y0) above the pod's body; no Brain-1 under it
BOARD = (O.DIG_Y0, O.L, 0.0, O.W)
NOT_BOARD = [_m(*r) for r in O.CUTAWAY]          # (none)
CONNECTOR = (0.0, 0.0, 0.0, 0.0)                # no SYZYGY connector: no heat path to a carrier
HOLES = [(y, x) for x, y in O.HOLES]            # all six M3 holes: standoffs to the drone's frame, at air temperature
SMAS = [(O.SMA_Y, x) for x in O.SMA_X.values()]
ZONE = (O.ZONE[2], O.ZONE[3], O.ZONE[0], O.ZONE[1])   # the regulated zone
SLOTS = [_m(*r) for r in O.SLOTS]               # milled, every layer: the pieces between the bridges
# the copper a bridge keeps (In1 is whole across every bridge).  The bridges at the board's edges are plain board.
# DroneChirp-ECP5 (coordinator, 2026-11-25): on the slots' bridges In4's ground and the inner fills are cut (only In1
# crosses whole, the F.Cu lines' reference): less heat leaves the zone through them
LANE = dict(fr_l1=0.25, fr_l2=1.0, fr_l3=0.1, fr_l4=0.1, fr_l5=0.0, fr_l6=0.0)        # a high-speed lane: its pair and In1 under it
CENTRE = dict(fr_l1=0.35, fr_l2=1.0, fr_l3=0.4, fr_l4=0.35, fr_l5=0.1, fr_l6=0.0)     # clocks, supplies (In2), control; In1 whole
SMA_LINE = dict(fr_l1=0.2, fr_l2=1.0, fr_l3=0.0, fr_l4=0.0, fr_l5=0.0, fr_l6=0.0)     # one 50 ohm line and In1 under it


def _bridges():
    out = []
    inner = [b for b in O.COLD_BRIDGES if b[0] > 0.0 and b[1] < O.W]
    widest = max(inner, key=lambda b: b[1] - b[0])
    for b in inner:
        out.append((O.COLD_SLOT_Y, O.COLD_SLOT_Y + O.SLOT_W, b[0], b[1], CENTRE if b == widest else LANE))
    for b in O.SMA_BRIDGES:
        if b[0] > 0.0 and b[1] < O.W:
            out.append((O.SMA_SLOT_Y, O.SMA_SLOT_Y + O.SLOT_W, b[0], b[1], SMA_LINE))
    return out


BRIDGES = _bridges()                             # (x0, x1, y0, y1, copper fractions), this file's frame


def _measured(bridges, spec):
    """The bridges' copper fractions as measured on a routed board, in place of LANE/CENTRE/SMA_LINE (the coordinator,
    2026-11-27: the fixed tables missed the GND fills that spilled onto the bridges).  $THERMAL_BRIDGES = JSON[:MODE], the
    JSON from build/la8/long/bridge_copper.py (KiCad's python; a copy of DroneChirp-TXR's tools/podfix/bridge_copper.py
    in this board's frame), {"cold": [{"x0", "x1", "fr", "no_gnd_fill", ...}], "sma": [...]} in this file's layer names
    (l1 F.Cu, l2 In1, l3 In2, l4 B.Cu, l5 In3, l6 In4).  MODE "fr" (default): the copper as laid; "nofill_fb": F.Cu and
    B.Cu without their GND fills (a preview of no-fill rule areas there), the other layers as laid; "nofill_fb_in2": In2
    too.  Ported from DroneChirp-TXR's sim/thermal.py (Pod fix agent 6), the same function, so both boards read the same
    JSON; a bridge the JSON does not list keeps its table."""
    path, _, mode = spec.partition(":")
    J = json.load(open(path))
    out = []
    for y0, y1, x0, x1, fr in bridges:
        kind = "sma" if y0 > O.COLD_SLOT_Y + O.SLOT_W else "cold"
        m = [r for r in J[kind] if abs(r["x0"] - x0) < 1e-6 and abs(r["x1"] - x1) < 1e-6]
        if not m:
            out.append((y0, y1, x0, x1, fr))
            continue
        f = dict(m[0]["fr"])
        if mode in ("nofill_fb", "nofill_fb_in2"):
            f["fr_l1"], f["fr_l4"] = m[0]["no_gnd_fill"]["fr_l1"], m[0]["no_gnd_fill"]["fr_l4"]
        if mode == "nofill_fb_in2":
            f["fr_l3"] = m[0]["no_gnd_fill"]["fr_l3"]
        out.append((y0, y1, x0, x1, f))
    return out


if os.environ.get("THERMAL_BRIDGES"):
    BRIDGES = _measured(BRIDGES, os.environ["THERMAL_BRIDGES"])


def _bridges8(bridges, opt, in4_centre):
    """Each bridge's copper on 8 layers (STACK_8LAYER_PLAN.md 3, item 8), from its six-layer fractions (a table's, or
    as measured): F, In1 and B as they are; In5 and In6 cut; In4 carries the power feeds on the centre bridge only
    (fraction in4_centre); In2 the signal crossings, with either
      "strip": In3 kept as a strip under each In2 crossing, its fraction STRIP8 x In2's (a strip w + 0.8 mm under a
               0.15-0.22 mm track: x4.6-6.3; x6, the bound, as if no two crossings shared a strip), or
      "width": In3 cut, each In2 crossing widened from 0.15 to about 0.24 mm over In1 alone (In2 x 1.6).
    The six-layer In3/In4 fractions (signals, pours, a GND fill) are replaced.
    (Layout agent 10, 2026-11-27) "measured": an 8-layer board's own fractions as build/la10/tools/bridge_copper.py
      measures them (l5 In3, l6 In4, l7 In5, l8 In6 included) stand as laid; a bridge the JSON leaves out keeps the
      "width" reading of its table."""
    out = []
    for y0, y1, x0, x1, fr in bridges:
        f = dict(fr)
        if opt == "measured" and "fr_l7" in f:
            f.setdefault("fr_l8", 0.0)
            out.append((y0, y1, x0, x1, f))
            continue
        in2 = f.get("fr_l3", 0.0)
        centre = (y0 == O.COLD_SLOT_Y and (x0, x1) == tuple(CENTRE_BRIDGE[:2]))
        if opt == "strip":
            f["fr_l5"] = min(1.0, STRIP8 * in2)
        elif opt in ("width", "measured"):
            f["fr_l3"], f["fr_l5"] = min(1.0, 1.6 * in2), 0.0
        else:
            raise SystemExit("thermal: THERMAL_BRIDGE8 is strip or width, not %r" % opt)
        f["fr_l6"] = in4_centre if centre else 0.0
        f["fr_l7"] = f["fr_l8"] = 0.0
        out.append((y0, y1, x0, x1, f))
    return out


STRIP8 = float(os.environ.get("THERMAL_STRIP8", "6.0"))
CENTRE_BRIDGE = max((b for b in O.COLD_BRIDGES if 0.0 < b[0] and b[1] < O.W), key=lambda b: b[1] - b[0])
if NCU == 8:
    BRIDGES = _bridges8(BRIDGES, os.environ.get("THERMAL_BRIDGE8", "strip"),
                        float(os.environ.get("THERMAL_IN4_CENTRE", "0.3")))

# ---- the parts, from build/placement.json (or a frozen copy named by $THERMAL_PLACEMENT, so a long search is not
# moved under its feet by a re-run of gen/placement.py) ----
PLACEMENT = os.environ.get("THERMAL_PLACEMENT") or os.path.join(ROOT, "build", "placement.json")
_PL = json.load(open(PLACEMENT))
PLACE = _PL["place"]
CHAIN = set(_PL.get("chain_parts", []))


def xy(ref):
    """A placed part's centre in this file's frame."""
    x, y = PLACE[ref][:2]
    return (y, x)


def _netlist():
    """(ref -> value, net -> [(ref, pin)]), from the netlist (gen/placement.load_netlist)."""
    import placement as PLM
    comps, nets = PLM.load_netlist()
    return {r: c["value"] for r, c in comps.items()}, nets


VALUES, NETS = _netlist()
SWITCH_PARTS = ("PE42540",)                      # a channel's band switches (rev B): after its balun, before its stubs
import bank as BK  # noqa: E402  (gen/bank.py: the rows' offsets, the switches' throws, the rows' integrated parts)


def _by_value(*prefixes):
    """The placed top-side refs whose value starts with one of prefixes, in order down the board."""
    return sorted((r for r, v in VALUES.items() if r in PLACE and PLACE[r][3] == "F" and v.startswith(prefixes)),
                  key=lambda r: (PLACE[r][1], PLACE[r][0]))


def _channel(ref):
    return "A" if PLACE[ref][0] < O.W / 2 else "B"


def _band_switch(ref):
    """DroneChirp-ECP5: a channel's band switches sit on its switch column; the monitor switch (U1402, near the
    centre line, after both channels' filters) is not one, and would end channel B's row walk if it were."""
    return abs(PLACE[ref][0] - O.LINE_X[_channel(ref)]) <= 6.0


def _per_channel(name, prefixes, watts, keep=lambda r: True):
    """One critical part per placed ref of these values: 'name A', or 'name A1', 'name A2' ... down the board."""
    out = []
    for ch in sorted(O.LINE_X):
        refs = [r for r in _by_value(*prefixes) if _channel(r) == ch and keep(r)]
        for k, r in enumerate(refs):
            out.append(("%s %s%s" % (name, ch, k + 1 if len(refs) > 1 else ""), [r], watts, True))
    return out


def _filter_rows():
    """Each channel's filter rows, one per band (gen/bank.py: rows A-D): from each throw of the channel's first switch,
    every part reached on the way to its last switch through two-terminal parts and through the rows' integrated parts
    (bank.INLINE_PARTS: an LFCG, a notch part, a B8666, passed from its in pad to its out pad only), never across
    ground or a supply.  Returns {(channel, band): refs}, the band read from the row's offset from the switch column
    (bank.CHANNELS)."""
    pins, refs_on, pin_net = {}, {}, {}
    for net, nodes in NETS.items():
        for ref, pin in nodes:
            pins.setdefault(ref, set()).add(pin)
            refs_on.setdefault(ref, set()).add(net)
            pin_net[(ref, pin)] = net

    def rail(n):                                  # ground and the supplies
        return n == "GND" or n.startswith(("+", "-")) or n.endswith("VBUS")

    def through(ref):
        """The nets a row passes on through this part, or None if it stops there."""
        inline = BK.INLINE_PARTS.get(VALUES.get(ref))
        if inline:
            return [pin_net[(ref, p)] for p in inline if (ref, p) in pin_net]
        if len(pins.get(ref, ())) == 2:
            return list(refs_on[ref])
        return None

    out = {}
    for ch, line in sorted(O.LINE_X.items()):
        sw = [r for r in _by_value(*SWITCH_PARTS) if _channel(r) == ch and _band_switch(r)]
        if len(sw) < 2:
            continue
        first, last = sw[0], sw[-1]
        throws = set(BK.SW_THROWS.values())
        for start in sorted({pin_net[(first, p)] for p in throws if (first, p) in pin_net}):
            if rail(start):
                continue
            seen_nets, seen, todo, reached = {start}, set(), [start], False
            while todo:
                for ref, pin in NETS[todo.pop()]:
                    if ref == last:
                        reached = True
                    if ref in (first, last) or ref in seen:
                        continue
                    nxt = through(ref)
                    if nxt is None:
                        continue
                    seen.add(ref)
                    for n2 in nxt:
                        if n2 not in seen_nets and not rail(n2):
                            seen_nets.add(n2); todo.append(n2)
            placed = [r for r in sorted(seen) if r in PLACE]
            if not (reached and len(placed) >= 3):
                continue
            dx = np.mean([PLACE[r][0] for r in placed if VALUES.get(r) in BK.INLINE_PARTS] or
                         [PLACE[r][0] for r in placed]) - line
            band = min(BK.CHANNELS[ch], key=lambda b: abs(BK.CHANNELS[ch][b][2] - dx))
            out[(ch, band)] = placed
    return out


ROWS = _filter_rows()


def _rows():
    """One critical part per row ('row A.C': channel A's band C), its temperature the mean over the row's parts; and
    one per row for its integrated parts alone ('row A.C ICs'), which carry most of the row's group delay."""
    out = []
    for (ch, band), refs in sorted(ROWS.items()):
        out.append(("row %s.%s" % (ch, band), refs, 0.0, True))
        ics = [r for r in refs if VALUES.get(r) in BK.INLINE_PARTS]
        if ics:
            out.append(("row %s.%s ICs" % (ch, band), ics, 0.0, True))
    return out


def _flip_flops(watts):
    """The NB7V52Ms: each channel's transmit flip-flop (the one on its switch column) and the GNSS sampler beside it
    (rev B: lane 0 on channel A's side)."""
    out = []
    for ch in sorted(O.LINE_X):
        refs = sorted((r for r in _by_value("NB7V52") if _channel(r) == ch),
                      key=lambda r: abs(PLACE[r][0] - O.LINE_X[ch]))
        for k, r in enumerate(refs):
            out.append((("flip-flop %s" % ch) if k == 0 else ("GNSS sampler %s%s" % (ch, k if len(refs) > 2 else "")),
                        [r], watts, True))
    return out


def _per_lane(name, prefixes, watts, matters):
    """One entry per GNSS lane (lane 0 left of the centre line), over all its parts of these values."""
    out = []
    for lane in (0, 1):
        refs = [r for r in _by_value(*prefixes) if (PLACE[r][0] < O.W / 2) == (lane == 0)]
        out.append(("%s %d" % (name, lane), refs, watts * len(refs), matters))
    return out


# (name, refs, watts, matters), found by part value so a new floorplan or numbering needs no edit here: a part's heat
# goes in over a 4 x 4 mm patch at each of its refs, shared evenly; a critical part's temperature is the mean over its
# refs' centres (one for a chip, every part of a filter row).  Rev B (2026-11-23, docs/REVB.md); the dissipations,
# from the data sheets (datasheets/txt/):
#   LMX2572     0.65 W   sim/budget.py's 190 mA at 3.3 V (both outputs, SYSREF on; lmx2572 6.5 gives 75-86 mA for
#                        one output at 0 dBm, so this is the high side)
#   ADCLK944    0.35 W   IVCC 139 mA at 2.5 V with all four LVPECL outputs loaded (adclk944 Table 3): rev A's 0.30 W
#                        plus the samplers' Q1 and Q3 (FRONTEND.md 2.9: about 50 mW)
#   NB7V52M     0.265 W  each of four: ICC 90 mA typ / 110 max at 2.5 V (nb7v52m Table 4) plus about 16 mA of output
#                        current (sim/budget.py): 0.25-0.28 W (FRONTEND.md 2.9)
#   LTC6957-1   0.12 W   LVPECL: 20 mA x 3.3 V inside, plus one output pair's load current through its emitter
#                        resistors beside it (6957fb p.26: 58 mA with all four outputs loaded; OUT2 is unused)
#   LMK1D1204   0.20 W   IDD 60 mA typ at 100 MHz, 3.3 V (lmk1d1204 6.5); in the zone, but not critical (the GTP's
#                        reference: it moves the eye, not the jack's phase).  Missing from rev A's model
#   ADL5904     0.012 W  3.5 mA at 3.3 V (adl5904: quiescent current)
#   PE42540, PE43711     90 uA and 150 uA: none
#   BGA524N6    0.014 W  each of eight: FRONTEND.md 2.9's 5 mA at 2.8 V (the data sheet's Table 5: 2.6 typ, 3.6 max)
#   LP5907-2.8  0.02 W   0.5 V across it at the LNAs' 20-40 mA
#   the SAWs, the integrated filters, the baluns, the rows: no heat (the signal's milliwatts)
PART_SPECS = [p for p in (
    [("LMX2572 PLL", _by_value("LMX2572"), 0.65, True),
     ("clock fanout", _by_value("ADCLK944"), 0.35 * len(_by_value("ADCLK944")), True)]     # DroneChirp-ECP5: two stages
    + _flip_flops(0.265)
    + _per_channel("balun", ("ETC1-1-13",), 0.0)
    + _per_channel("switch", SWITCH_PARTS, 0.0, _band_switch)
    + _rows()
    + _per_channel("attenuator", ("PE43711",), 0.0)
    + _per_channel("detector", ("ADL5904",), 0.012)
    + [("reference input", _by_value("LTC6957"), 0.12, True)]
    + _per_lane("GNSS SAWs", ("SAFFB1G56AC0F0A",), 0.0, True)        # the mean over a lane's four: their delays add
    + _per_lane("GNSS LNAs", ("BGA524N6",), 0.014, False)
    + [("REFCLK buffer", _by_value("LMK1D1204"), 0.20, False),
       ("GNSS LDO", _by_value("LP5907"), 0.02, False),
       ("LDOs", [r for r in ("U404", "U405", "U406") if r in PLACE], 0.60, False),   # the pod's three, at the cold end
       # DroneChirp-ECP5 (docs/POWER_BUDGET.md's typical currents; each regulator's drop times its current):
       # DroneChirp-ECP5's transmit monitor (sch_telem: POSTF_A/B -> PE42540 -> NB7V52M -> SerDes RX2): reported, not
       # scored (it measures the outputs; the coordinator's critical set is the pod's 35)
       ("monitor switch", [r for r in _by_value(*SWITCH_PARTS) if not _band_switch(r)], 0.0, False),
       ("monitor sampler", [r for r in VALUES if r in PLACE and VALUES[r].startswith("NB7V52") and PLACE[r][3] == "B"],
        0.265, False),
       # each its own entry: a spec's watts are shared evenly over its refs, and U105 is in the zone, U106 in the cold
       # end (166 mA typ: 0.55 W in the chip and its pull-downs, 0.35 W across the LDO)
       ("delay chip", [r for r in ("U105",) if r in PLACE], 0.55, False),
       ("delay chip's LDO", [r for r in ("U106",) if r in PLACE], 0.35, False),
       ("samplers' LDO", [r for r in ("U1419",) if r in PLACE], 0.37, False),
       ("SerDes LDOs", [r for r in ("U1307", "U1308") if r in PLACE], 0.49 + 0.05, False),
       ("FPGA", [r for r in ("U1001",) if r in PLACE], 1.5, False),        # the ECP5-45 with its SerDes at 5 Gb/s
       ("SDRAM", [r for r in ("U1002",) if r in PLACE], 0.15, False),
       ("Ethernet PHY", [r for r in ("U1101",) if r in PLACE], 0.5, False),
       ("FT2232H", [r for r in ("U1202",) if r in PLACE], 0.3, False),
       ("main 5 V buck", [r for r in ("U1303", "L1301") if r in PLACE], 1.0, False),
       ("heaters' buck", [r for r in ("U1313", "L1304") if r in PLACE], 0.4, False),
       ("3.3 V buck", [r for r in ("U1305", "L1302") if r in PLACE], 0.6, False),
       ("core buck", [r for r in ("U1306", "L1303") if r in PLACE], 0.15, False),
       ("MCU", _by_value("STM32"), 0.04, False)]) if p[1]]
PART_POINTS = {name: [xy(r) for r in refs] for name, refs, w, c in PART_SPECS}
# (name, x, y, watts, matters) with x, y the mean of its refs' centres: the form the other scripts read
PARTS = [(name, float(np.mean([p[0] for p in PART_POINTS[name]])), float(np.mean([p[1] for p in PART_POINTS[name]])),
          w, c) for name, refs, w, c in PART_SPECS]

SENSOR_REFS = ["U505", "U506", "U507", "U508"]   # loops 1-4 (firmware sensors 0-3)
SENSOR = PART_POINTS["clock fanout"][0]          # the single-loop variant's sensor: at the fanout
SENSORS = [xy(r) for r in SENSOR_REFS if r in PLACE]
LOGGED = None
# the heater groups as placed: five 2512s and the pass transistor each (the transistor last)
HEATER_REFS = [["R507", "R508", "R509", "R510", "R511", "Q501"],
               ["R518", "R519", "R520", "R521", "R522", "Q502"],
               ["R529", "R530", "R531", "R532", "R533", "Q503"],
               ["R543", "R544", "R545", "R546", "R547", "Q504"]]
HEATER_GROUPS = [[xy(r) for r in g] for g in HEATER_REFS if all(r in PLACE for r in g)]
HEATER_ROTS = [[int(PLACE[r][2]) % 180 for r in g] for g in HEATER_REFS if all(r in PLACE for r in g)]
HEATERS = [h for g in HEATER_GROUPS for h in g]
COLD_END = (O.COLD_SLOT_Y - 5.0, O.W / 2)        # where "cold end C" is read

# Each case carries its own h over the zone (h_zone), h elsewhere (h_rest) and each hole's path to the frame (g_standoff,
# W/K): thermal agent, 2026-11-26.  A passive cover's h follows the outside air, so it is lower in still air than in prop
# wash, and one h for every case (the model until then: 4.0) cannot be right in both.  The cover's values are mech/'s
# (mech/README.md "Thermal"), all estimates:
#   h_zone   check_cover.py's 1-D h_eff(): board -> the air gap (conduction, Ra < 1708, plus radiation at e 0.9) -> PE foam
#            (k 0.038; 3 mm roof, 6 mm floor) -> 1.6 mm PETG (k 0.20) -> the outside air (h 9 still, 35 prop wash), the two
#            faces' mean: lab 3.17 (top 3.33, bottom 3.01), flight 4.30 (top 4.58, bottom 4.01).  No air exchange (the
#            gaskets and glands fitted), no side walls, no 2-D spreading in the shell.
#   h_rest   the open guards outside the zone (a 3 mm rim and the bosses over bare board): 8 in the lab, 30 in flight,
#            against the bare board's 9 / 35
#   holes    six M3 x 10 brass standoffs to the frame (mech/README.md: about 0.1 W/K; its runs 0.08), the frame at air
# sim/thermal_layout.py's VARIANTS move each h +-25 %; SINGLE_H is the model the 2026-11-25 layout was accepted on.
H_ZONE_LAB, H_ZONE_FLIGHT = 3.17, 4.30
H_REST_LAB, H_REST_FLIGHT = 8.0, 30.0           # DroneChirp-ECP5's open guards (the pod: its bare board's 9 / 35)
G_HOLE = 0.08                                   # W/K a hole: the brass standoffs (DroneChirp-ECP5; the pod's 0.04 to the Brain-1)
CASES = {
    #                     h top, h bottom (W/m^2 K) over the zone; elsewhere;  air C;  Brain-1 C over air;  W/K a hole
    "lab, still air, no cover":        dict(h_zone=9.0, h_rest=9.0, t_air=22.0, dt_brain=18.0, g_standoff=G_HOLE),
    "flight, prop wash, no cover":     dict(h_zone=35.0, h_rest=35.0, t_air=0.0, dt_brain=10.0, g_standoff=G_HOLE),
    "flight, prop wash, cover":        dict(h_zone=H_ZONE_FLIGHT, h_rest=H_REST_FLIGHT, t_air=0.0, dt_brain=10.0,
                                            g_standoff=G_HOLE),
    "flight, hot day, cover":          dict(h_zone=H_ZONE_FLIGHT, h_rest=H_REST_FLIGHT, t_air=40.0, dt_brain=10.0,
                                            g_standoff=G_HOLE),
    "lab, still air, cover":           dict(h_zone=H_ZONE_LAB, h_rest=H_REST_LAB, t_air=22.0, dt_brain=18.0,
                                            g_standoff=G_HOLE),
    # the calibration (sim/PATH_MODEL.md 10.4, docs/THERMAL.md): in the lab with the fan on the cover, which makes the
    # lab's h flight's; only the air differs.  sim/thermal_layout.py's lab case.  Still air is the bring-up's other
    # measurement (docs/THERMAL.md "Bring-up").
    "lab, fan, cover":                 dict(h_zone=H_ZONE_FLIGHT, h_rest=H_REST_FLIGHT, t_air=22.0, dt_brain=18.0,
                                            g_standoff=G_HOLE),
}
# The cover's cross-section over the zone, each face's (air gap, foam) in mm (DroneChirp-ECP5's mech/check_cover.txt: roof 11.8 mm, floor 8.4 mm deep (the pod's: 8.0)), and mech/
# check_cover.py's 1-D estimate on it.  H_ZONE_* are its values as mech/ published them; h_cover() is there for the
# sensitivity to its inputs (sim/thermal_layout.py: "cover: foam k", "cover: outside h"), scaled about them.
COVER = dict(top=(8.8, 3.0), bottom=(2.4, 6.0), wall=1.6, k_foam=0.038, k_wall=0.20, emissivity=0.9, t_mean=55.0)
H_OUT_LAB, H_OUT_FLIGHT = 9.0, 35.0             # the outside air's h on the shell: the bare board's, still and prop wash
H_OUT_FAN = H_OUT_FLIGHT                        # the calibration fan's (sim/PATH_MODEL.md 10.4): set to flight's


def h_cover(h_out, **change):
    """check_cover.py's h_eff() over the zone, the two faces' mean (W/m^2 K): board -> the air gap (conduction, k 0.028,
    plus radiation) -> foam -> the shell -> the outside air (h_out).  change: any of COVER's keys."""
    c = dict(COVER, **change)
    t = 273.15 + c["t_mean"]
    h_rad = 4 * 5.67e-8 * t ** 3 / (2.0 / c["emissivity"] - 1.0)
    hs = [1.0 / (1.0 / (0.028 / (gap * 1e-3) + h_rad) + foam * 1e-3 / c["k_foam"] + c["wall"] * 1e-3 / c["k_wall"]
                 + 1.0 / h_out) for gap, foam in (c["top"], c["bottom"])]
    return sum(hs) / len(hs)


# the model of the 2026-11-25 acceptance (one h of 4 over the zone in every cover case, the bare board's 9 / 35 outside
# it, 0.04 W/K a hole), as per-case overrides: sim/thermal_layout.py --model single-h reproduces that acceptance
SINGLE_H = {
    "lab, still air, cover":           dict(h_zone=4.0, h_rest=9.0, g_standoff=0.04),
    "lab, fan, cover":                 dict(h_zone=4.0, h_rest=9.0, g_standoff=0.04),    # (then calibrated in still air)
    "flight, prop wash, cover":        dict(h_zone=4.0, h_rest=35.0, g_standoff=0.04),
    "flight, hot day, cover":          dict(h_zone=4.0, h_rest=35.0, g_standoff=0.04),
}
G_CONNECTOR = 0.0       # DroneChirp-ECP5: no Brain-1 (the pod's 0.25 W/K through the QTH/QSH pins)
G_STANDOFF = 0.04       # W/K each, M3 standoff to the drone's frame: a case's g_standoff, if it has one, comes first
G_SMA = 0.008           # W/K each, down the barrel and cable
T_SET = 65.0
# The heater strings (gen/sch_heat.py, firmware/src/config.h): DRONECHIRP_HEATER selects them everywhere they live.
# Unset or "1r5" (the default): five 1.5 ohm 2512s, 0.50 A full scale, 2.5 W a group.  "1r2" (opt-in, 2026-11-27,
# docs/STACK_8LAYER_PLAN.md 3 item 17; not for release, docs/THERMAL.md 11): five 1.2 ohm, 0.60 A, 3.0 W.  The pod's: 10.0,
# 0.40.
HEATER_STRINGS = {"1r5": (7.5, 0.50), "1r2": (6.0, 0.60)}     # R_STRING (ohm), I_MAX (A)
HEATER_STRING = os.environ.get("DRONECHIRP_HEATER") or "1r5"
if HEATER_STRING not in HEATER_STRINGS:
    raise SystemExit("DRONECHIRP_HEATER=%s: expected one of %s" % (HEATER_STRING, ", ".join(HEATER_STRINGS)))
V_HEAT = 5.0                                     # a group's supply
R_STRING, I_MAX = HEATER_STRINGS[HEATER_STRING]  # the five resistors in series; the full-scale current
P_GROUP_MAX = I_MAX * V_HEAT                     # W, a group's limit (firmware HEATER_GROUP_MAX_MW; the pod's 2.0)


def inside(x, y, r):
    return (x >= r[0]) & (x <= r[1]) & (y >= r[2]) & (y <= r[3])


def grid():
    x0, x1, y0, y1 = BOARD
    nx, ny = int(round((x1 - x0) / (D * 1e3))), int(round((y1 - y0) / (D * 1e3)))
    xs = x0 + (np.arange(nx) + 0.5) * D * 1e3
    ys = y0 + (np.arange(ny) + 0.5) * D * 1e3
    X, Y = np.meshgrid(xs, ys, indexing="ij")
    return X, Y


def assemble(case, g_connector=None, g_standoff=None, g_sma=None):
    """The plate's conductance matrix and its right-hand side with the parts' heat (no heaters): A (csc), rhs, X, Y,
    solid, and the in-plane links [(a, b, g) along x, across].  sim/thermal_layout.py factorises it once per case.
    The conductances: an argument, else the case's own (g_connector, g_standoff, g_sma), else the module's."""
    g_connector = case.get("g_connector", G_CONNECTOR) if g_connector is None else g_connector
    g_standoff = case.get("g_standoff", G_STANDOFF) if g_standoff is None else g_standoff
    g_sma = case.get("g_sma", G_SMA) if g_sma is None else g_sma
    X, Y = grid()
    nx, ny = X.shape
    s = np.full((nx, ny), sheet())
    solid = np.ones((nx, ny), bool)
    for r in SLOTS + NOT_BOARD:
        solid[inside(X, Y, r)] = False
    for b in BRIDGES:
        m = inside(X, Y, b[:4])
        solid[m] = True
        s[m] = sheet(**b[4])
    s[~solid] = 1e-9
    h = np.where(inside(X, Y, ZONE), case["h_zone"], case["h_rest"]) * 2     # both faces
    g_air = np.where(solid, h * D * D, 1e-9)
    t_air = case["t_air"]
    t_brain = t_air + case["dt_brain"]

    n = nx * ny
    idx = np.arange(n).reshape(nx, ny)
    rows, cols, vals, links = [], [], [], []
    diag = g_air.ravel().copy()
    rhs = (g_air * t_air).ravel().copy()
    # in-plane links (harmonic mean of the two cells' sheets)
    for (sl1, sl2) in (((slice(0, nx - 1), slice(None)), (slice(1, nx), slice(None))),
                       ((slice(None), slice(0, ny - 1)), (slice(None), slice(1, ny)))):
        a = idx[sl1].ravel(); b = idx[sl2].ravel()
        sa = s.ravel()[a]; sb = s.ravel()[b]
        g = 2 * sa * sb / (sa + sb)
        rows += [a, b]; cols += [b, a]; vals += [-g, -g]
        np.add.at(diag, a, g); np.add.at(diag, b, g)
        links.append((a, b, g))

    def tie(region_mask, g_total, t):
        cells = idx[region_mask & solid]
        g = g_total / max(len(cells), 1)
        diag[cells] += g; rhs[cells] += g * t

    tie(inside(X, Y, CONNECTOR), g_connector, t_brain)
    for hx, hy in HOLES:
        tie((X - hx) ** 2 + (Y - hy) ** 2 <= 1.6 ** 2, g_standoff, t_air)
    for sx, sy in SMAS:
        tie((np.abs(X - sx) <= 1.0) & (np.abs(Y - sy) <= 2.5), g_sma, t_air)
    q = np.zeros((nx, ny))
    for name, refs, w, _ in PART_SPECS:
        for px, py in PART_POINTS[name]:
            m = (np.abs(X - px) <= 2.0) & (np.abs(Y - py) <= 2.0)
            q[m] += w / len(refs) / m.sum()
    rhs += q.ravel()
    rows.append(np.arange(n)); cols.append(np.arange(n)); vals.append(diag)
    A = sparse.coo_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), shape=(n, n)).tocsc()
    return A, rhs, X, Y, solid, links


def heater_patch(X, Y, hx, hy, rot):
    """A heater's 3 x 1.6 mm patch, along the part's length (rot 90 on the board: along this file's x)."""
    ax, ay = (1.5, 0.8) if rot == 90 else (0.8, 1.5)
    return (np.abs(X - hx) <= ax) & (np.abs(Y - hy) <= ay)


def shares(p, split):
    """(resistors' share, transistor's share) of a group's power p."""
    if split == "equal":
        return p * 5.0 / 6.0, p / 6.0
    pr = R_STRING / V_HEAT ** 2 * p * p
    return pr, p - pr


def heat(X, Y, groups, split="equal"):
    """The heaters' heat-in per cell for each group's power."""
    q = np.zeros(X.shape)
    for gw, g, rots in zip(groups, HEATER_GROUPS, HEATER_ROTS):
        pr, pq = shares(gw, split)
        for k, ((hx, hy), rot) in enumerate(zip(g, rots)):
            m = heater_patch(X, Y, hx, hy, rot)
            w = pq if k == len(g) - 1 else pr / (len(g) - 1)
            q[m] += w / m.sum()
    return q


def solve(case, heater_w, groups=None, split="equal"):
    A, rhs, X, Y, solid, _ = assemble(case)
    if groups is None:
        groups = [heater_w * len(g) / len(HEATERS) for g in HEATER_GROUPS]
    rhs = rhs + heat(X, Y, groups, split).ravel()
    T = spla.spsolve(A, rhs).reshape(X.shape)
    return X, Y, T, solid


def at(X, Y, T, x, y):
    i = np.argmin(np.abs(X[:, 0] - x)); j = np.argmin(np.abs(Y[0, :] - y))
    return T[i, j]


def part_temp(X, Y, T, name):
    """A part's temperature: the mean over its refs' centres."""
    return float(np.mean([at(X, Y, T, px, py) for px, py in PART_POINTS[name]]))


def run3(case, split="equal"):
    """The loops: each heater group's power chosen so that every loop sensor reads T_SET (Newton for the current
    split, whose heat is not linear in the power)."""
    A, rhs, X, Y, solid, _ = assemble(case)
    lu = spla.splu(A)
    T0 = lu.solve(rhs).reshape(X.shape)
    ng = len(HEATER_GROUPS)
    fR, fQ = [], []                               # each group's field: 1 W in its resistors, 1 W in its transistor
    for k in range(ng):
        gR = np.zeros(X.shape); gQ = np.zeros(X.shape)
        for j, ((hx, hy), rot) in enumerate(zip(HEATER_GROUPS[k], HEATER_ROTS[k])):
            m = heater_patch(X, Y, hx, hy, rot)
            if j == len(HEATER_GROUPS[k]) - 1:
                gQ[m] += 1.0 / m.sum()
            else:
                gR[m] += 1.0 / (len(HEATER_GROUPS[k]) - 1) / m.sum()
        fR.append(lu.solve(gR.ravel()).reshape(X.shape)); fQ.append(lu.solve(gQ.ravel()).reshape(X.shape))
    sens = SENSORS[:ng]
    MR = np.array([[at(X, Y, fR[k], *s) for k in range(ng)] for s in sens])
    MQ = np.array([[at(X, Y, fQ[k], *s) for k in range(ng)] for s in sens])
    b = np.array([T_SET - at(X, Y, T0, *s) for s in sens])
    p = np.linalg.solve(MR * 5.0 / 6.0 + MQ / 6.0, b)
    if split == "current":                        # damped Newton: each step the best of a few lengths
        kr = R_STRING / V_HEAT ** 2

        def resid(p):
            pr, pq = shares(p, split)
            return MR @ pr + MQ @ pq - b
        F = resid(p)
        for _ in range(60):
            J = MR * (2 * kr * p)[None, :] + MQ * (1 - 2 * kr * p)[None, :]
            dp = np.linalg.solve(J, F)
            cand = [(np.abs(resid(p - t * dp)).max(), t) for t in (1.0, 0.5, 0.25, 0.1, 0.03)]
            n, t = min(cand)
            if n >= np.abs(F).max():
                break
            p = p - t * dp
            F = resid(p)
    pr, pq = shares(p, split)
    T = T0 + sum(pr[k] * fR[k] + pq[k] * fQ[k] for k in range(ng))
    crit = {name: part_temp(X, Y, T, name) for name, refs, w, c in PART_SPECS if c}
    return dict(heater_w=float(p.sum()), groups_w=[round(float(v), 2) for v in p],
                self_heating_c=float(at(X, Y, T0, *SENSOR) - case["t_air"]),
                crit={k: round(float(v), 2) for k, v in crit.items()},
                spread_c=float(max(crit.values()) - min(crit.values())),
                cold_end_c=float(at(X, Y, T, *COLD_END))), (X, Y, T, solid)


def run(case):
    X, Y, T0, solid = solve(case, 0.0)
    _, _, T1, _ = solve(case, 1.0)
    s0, s1 = at(X, Y, T0, *SENSOR), at(X, Y, T1, *SENSOR)
    p = (T_SET - s0) / (s1 - s0)
    T = T0 + p * (T1 - T0)
    crit = {name: part_temp(X, Y, T, name) for name, refs, w, c in PART_SPECS if c}
    return dict(heater_w=float(p), self_heating_c=float(s0 - case["t_air"]),
                crit={k: round(float(v), 2) for k, v in crit.items()},
                spread_c=float(max(crit.values()) - min(crit.values())),
                cold_end_c=float(at(X, Y, T, *COLD_END))), (X, Y, T, solid)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json")
    ap.add_argument("--png")
    a = ap.parse_args()
    out = {}
    fields = None
    parts_w = sum(p[3] for p in PARTS)
    print("board %.0f x %.0f mm, zone y %.1f-%.1f; set point %.0f C at the sensor (%.1f, %.1f) mm (board x, y); the "
          "parts dissipate %.2f W" % (O.W, O.L, ZONE[0], ZONE[1], T_SET, SENSOR[1], SENSOR[0], parts_w))
    print("%-32s %10s %12s %10s %10s" % ("case", "heater W", "self-heat C", "spread C", "cold end C"))
    for name, case in CASES.items():
        r, fld = run(case)
        out[name] = r
        flag = "" if r["heater_w"] >= 0 else "   <- cannot regulate: the parts alone run above the set point"
        print("%-32s %10.2f %12.1f %10.2f %10.1f%s" % (name, r["heater_w"], r["self_heating_c"], r["spread_c"], r["cold_end_c"], flag))
    res3 = {}
    for split in ("equal", "current"):
        out3 = {}
        print("\n%d loops, the heaters and sensors as placed, %s split:" % (len(HEATER_GROUPS), split))
        print("%-32s %10s %28s %10s" % ("case", "heater W", "per group W", "spread C"))
        for name, case in CASES.items():
            r, fld = run3(case, split)
            out3[name] = r
            if name == "flight, prop wash, cover" and split == "equal":   # linear: sane even where a group
                fields = fld                                               # would need negative power
            bad = "   <- a group would need negative power" if min(r["groups_w"]) < 0 else ""
            bad += ("   <- a group would need more than %g W" % P_GROUP_MAX) if max(r["groups_w"]) > P_GROUP_MAX else ""
            print("%-32s %10.2f %28s %10.2f%s" % (name, r["heater_w"], r["groups_w"], r["spread_c"], bad))
        res3[split] = out3
    for label, res in (("one loop", out), ("loops, equal split", res3["equal"]), ("loops, current split", res3["current"])):
        _report(label, res)
    if a.json:
        os.makedirs(os.path.dirname(os.path.abspath(a.json)), exist_ok=True)
        json.dump({"one_loop": out, "three_loops": res3["equal"], "three_loops_current_split": res3["current"]},
                  open(a.json, "w"), indent=1)
    if a.png and fields is not None:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        X, Y, T, solid = fields
        Tm = np.where(solid, T, np.nan)
        fig, ax = plt.subplots(figsize=(9, 6))
        im = ax.pcolormesh(Y, X, Tm, shading="auto", cmap="inferno")
        fig.colorbar(im, ax=ax, label="temperature (C)")
        for name, px, py, w, c in PARTS:
            ax.plot(py, px, "c+" if c else "w+")
            ax.annotate(name, (py, px), fontsize=6, color="w", xytext=(2, 2), textcoords="offset points")
        for sn in SENSORS:
            ax.plot(sn[1], sn[0], "go")
        for hx, hy in HEATERS:
            ax.plot(hy, hx, "rs", ms=3)
        ax.set_aspect("equal"); ax.invert_yaxis()
        ax.set_xlabel("board x (mm)"); ax.set_ylabel("board y from the connector end (mm)")
        ax.set_title("Pod temperature, loops as placed: flight, prop wash, cover, 0 C air (estimate)")
        fig.tight_layout(); fig.savefig(a.png, dpi=130)


def _report(label, out):
    ref = out["lab, still air, no cover"]["crit"]
    print("\n%s: each part's temperature against the lab calibration (lab, still air, no cover), sensors at %.0f C:" % (label, T_SET))
    print("%-32s " % "case" + " ".join("%8s" % "".join(w[:4] for w in k.split()[:2])[:8] for k in ref))
    for name, r in out.items():
        print("%-32s " % name + " ".join("%+8.2f" % (r["crit"][k] - ref[k]) for k in ref))


if __name__ == "__main__":
    main()
