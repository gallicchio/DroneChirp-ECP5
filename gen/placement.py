#!/usr/bin/env python3
"""Where every part goes: millimetres from the pod's top-left corner (gen/outline.py's frame: x across the 50 mm
width, y down the length from the connector end), rotation in degrees counter-clockwise (KiCad's), side F or B.

    python3 gen/placement.py          plan the placement from the netlist and the footprints:
                                      build/placement.json (what gen/board.py places) and
                                      build/view/placement.png (to look at)

The floorplan (gen/outline.py; docs/LAYOUT.md has the reasons):
  * the cold end (y 0-23): J1 underneath on the template's spot; on top the pMCU, the three regulators, the
    translators, the heater drivers, the LEDs and the Tag-Connect;
  * the regulated zone (y 26-84): each flip-flop near the cold slot at its edge (lane 0 in from the left bridge,
    lane 1 from the right), turned so D faces up, Q down, CLK inward; its balun below it; its RF line straight down
    the edge (x = 7, x = 43) through the filter, the stubs (pointing inward), the detector tap and the attenuator to
    the jack; the clock section in the middle: the fanout over the PLL, the reference buffer to its right, the
    squarer under it; the heaters along the cold slot, the edges and the SMA slot;
  * the jacks and the far holes beyond the SMA slot.

Each RF line is placed by walking its path in the netlist from the balun to the jack (chains()): every series part
on the line in order, turned so its upstream pad is up; every shunt, stub and branch at its junction on the inward
side; a trap's capacitor beside its inductor on the inward side.  Every chip, connector, heater and transistor is
placed by hand (ANCHORS).  The rest are hung off the pins they serve by CostasLink's rules (a shunt perpendicular
at its pin, outside the chip's courtyard; a series part between its two pads; anything else beside the part it
shares most nets with), then pushed apart until no courtyards overlap.  The report says what could not be placed.
"""
import collections, glob, json, math, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "sim"))
from sexp import parse, kids, kid, val, head
import board_info as BI
import outline as O
import revb_plan as RP

BOARD = dict(w=O.W, h=O.L, r=O.CORNER_R)
EDGE_KEEP = 1.0                      # no courtyard closer to the edge than this
GAP = 0.3                            # between courtyards
FAN_BAND = 1.2                       # kept clear round a fine-pitch chip for its fan-out
LINE_X = O.LINE_X
try:
    import rf_lines
    RF_W = rf_lines.RF_W
except Exception:
    RF_W = 0.29


def at(x, y, rot=0, side="F"):
    return (float(x), float(y), float(rot), side)


# keep-outs for parts (x0, y0, x1, y1): the slots, the holes, J1's alignment holes, the fiducials
FIDUCIALS = [(10.0, O.DIG_Y0 + 2.5), (O.W - 10.0, O.DIG_Y0 + 2.5), (O.W / 2, O.SMA_Y)]
KEEPOUTS = [(x0 - 0.3, y0 - 0.3, x1 + 0.3, y1 + 0.3) for (x0, y0, x1, y1) in O.SLOTS]
KEEPOUTS += [(x - r, y - r, x + r, y + r) for (x, y), r in zip(O.HOLES, O.HOLE_KEEP)]
KEEPOUTS += [(x0 - EDGE_KEEP, y0 - 1.0, x1 + EDGE_KEEP, y1 + EDGE_KEEP) for (x0, y0, x1, y1) in O.CUTAWAY]   # off the T
KEEPOUTS += [(x - 1.5, y - 1.5, x + 1.5, y + 1.5) for x, y in FIDUCIALS]
# (ECP5 layout agent 12, 2026-12-01: the rules audit, CLAUDE_PCB.md 5) two local fiducials within 6 mm of the courtyard of
# each BGA and 0.4 mm pitch part, on its face only: U1001 (the ECP5), U1505 (the eMMC), U1101 (the RTL8211, 0.4 mm).
# Each spot is a part-free 3 x 3 mm square on that face in hardware/placement.json (build/la12/place/fid_spots.py).
LOCAL_FIDUCIALS = [(29.45, -1.05, "F"), (53.2, -27.55, "F"), (13.95, -16.55, "F"), (34.45, -33.05, "F"),
                   (53.36, -45.59, "F"), (57.36, -49.34, "F")]

MARK_KEEP = []
# (Layout agent 11, 2026-12-01) the lacing holes and the layer numbers' strip (gen/outline.py)
KEEPOUTS += [(x - O.LACING_KEEP, y - O.LACING_KEEP, x + O.LACING_KEEP, y + O.LACING_KEEP) for x, y in getattr(O, "LACING", ())]
MARK_KEEP += [O.LADDER_BOX] if hasattr(O, "LADDER_BOX") else []
# the RF lines' corridors: only a part ON the line may stand in one (the line, its coplanar gaps)
LB_JUNCTION = 0.6                    # the row's length a junction takes (its shunts stand beside the next series part)
SNUG = 0.04                          # the courtyard spacing a hand-placed RF part keeps (gen/placement.ff_legs, compact_row)
ARM_GAP = 0.05                       # between the courtyards of a compact row's series parts and its arms, and within an arm
STUB_PITCH = 2.0                     # the printed stubs' pitch along the line (sim/filters.STUB_GAP_MM; sim/em_stubs/README.md)
CORRIDORS = []      # rev B: set below, once FF_Y and the banks' span are known (the column is empty between the switches)
# the filter banks, top side: nothing but the rows between the switches, and nothing on the throws' jogs (the placer
# had parked control-line capacitors between the rows and a 1206 on the high band's line).  The rows' arms reach
# 4.6 mm from the broadband row (gen/bank.py); the jogs run at the switches' throw pins, 0.75 mm either side of the
# switch's centre line
BANK_KEEP = []
BANK_Y0 = O.COLD_SLOT_Y + O.STRIP + 18.0                  # the rows' top (rev B: below the GNSS strip)
BANK_Y1 = O.COLD_SLOT_Y + O.STRIP + 47.8 + O.ROW_EXTRA    # their bottom (rev B: the longer rows A-D)
for _ch, _x in LINE_X.items():
    _s = 1.0 if _ch == "A" else -1.0
    _xs = sorted([_x - _s * 13.0, _x + _s * 17.6])          # rev B: row A's line at -10.7, row D's arms to +17.3
    _xj = sorted([_x - _s * 13.0, _x + _s * 14.1])
    BANK_KEEP += [(max(0.5, _xs[0]), BANK_Y0 + 2.7, min(O.W - 0.5, _xs[1]), BANK_Y1),               # the rows
                  (max(0.5, _xj[0]), BANK_Y0, min(O.W - 0.5, _xj[1]), BANK_Y0 + 2.7),               # SW1's jogs
                  (max(0.5, _xj[0]), BANK_Y1 + 1.3, min(O.W - 0.5, _xj[1]), BANK_Y1 + 4.0)]         # SW2's
CORRIDORS += BANK_KEEP
_FF_Y = O.COLD_SLOT_Y + O.STRIP + 6.3
CORRIDORS += [(x - 0.75, _FF_Y + 5.0, x + 0.75, BANK_Y0) for x in LINE_X.values()]          # balun to the incoming switch
CORRIDORS += [(x - 0.75, BANK_Y1 + 1.0, x + 0.75, O.SMA_SLOT_Y) for x in LINE_X.values()]   # the outgoing switch to the jack
# ... and on the bottom: the rows' arm vias, the lines' fences and the switches' fan-out vias go through the board, so no
# heater or other part pad under a bank but the switches' own support (gen/placement.bank_support) and the bank
# monitors (sim/thermal_layout.py takes these as heater keep-outs)
BANK_KEEP_BOTTOM = [(0.5, BANK_Y0 - 0.5, 33.0, BANK_Y1 + 5.2),
                    (O.W - 33.0, BANK_Y0 - 0.5, O.W - 0.5, BANK_Y1 + 5.2)]
# the stub sections' finger vias and outer fence (gen/routes.stub_finger_vias, stub_section_fence) and the column's
# fence down to the SMA slot: through-vias too (a 2512 heater under channel A's stubs met eleven of them)
for _ch, _x in LINE_X.items():
    _s = 1.0 if _ch == "A" else -1.0
    _xs = sorted([_x - _s * 1.5, _x + _s * 10.0])
    BANK_KEEP_BOTTOM += [(_xs[0], BANK_Y1 + 5.2, _xs[1], BANK_Y1 + 18.2),        # the stub section
                         (_x - 1.3, BANK_Y1 + 5.2, _x + 1.3, O.SMA_SLOT_Y)]           # the column's fence

FF_Y = O.COLD_SLOT_Y + O.STRIP + 6.3     # the flip-flops' centres (rev B: below the GNSS strip)
BALUN_Y = FF_Y + 7.3                 # the baluns' centres (pin 1 on the line, 1.715 below)
CX = O.W / 2                         # the body's centre line
ANCHORS = {
    # the connector, underneath, on the template's spot (pad 1 at the template's (17.75, 10.10) + OFF: check())
    "H1": at(*O.HOLES[0]), "H2": at(*O.HOLES[1]), "H3": at(*O.HOLES[2]), "H4": at(*O.HOLES[3]),
    "H5": at(*O.HOLES[4]), "H6": at(*O.HOLES[5]),
    # the jacks
    "J201": at(O.SMA_X["OUT_A"], O.SMA_Y, O.SMA_ROT), "J101": at(O.SMA_X["REF_IN"], O.SMA_Y, O.SMA_ROT),
    "J402": at(O.SMA_X["PPS_IN"], O.SMA_Y, O.SMA_ROT), "J301": at(O.SMA_X["OUT_B"], O.SMA_Y, O.SMA_ROT),
    # ---- the tongue and the cold end: power in, the translators, the regulators by the centre bridge ----
    "U401": at(CX + 1.0, 12.0, 0),    # TX_EN translator, by S0
    "U403": at(CX - 5.0, 17.0, 0),    # PPS translator, by S13
    "U404": at(CX + 5.0, 17.0, 0),    # +3V3_PLL
    "U405": at(CX + 12.0, 17.0, 0),   # +3V3_RF
    "U406": at(CX + 19.0, 17.0, 0),   # +2V5_CML
    "D402": at(15.5, 19.3, 0), "D403": at(19.0, 19.3, 0), "D404": at(22.5, 19.3, 0),     # LOCK, HEAT, TX: outside the cover
    # ---- the zone: flip-flops, baluns, gates ----
    "U201": at(LINE_X["A"] + 1.27, FF_Y, 270),     # D up, Q down (Q over the balun's pin 3), CLK out to the edge
    "T201": at(LINE_X["A"] + 1.27, BALUN_Y, 90),   # pins 5/3 up, pin 1 (the line) bottom-left
    "U301": at(LINE_X["B"] + 1.27, FF_Y, 270),
    "T301": at(LINE_X["B"] + 1.27, BALUN_Y, 90),
    "U202": at(LINE_X["A"] + 7.0, FF_Y + 5.2, 0),  # channel A's enable gate
    "U302": at(LINE_X["B"] - 5.5, FF_Y - 1.8, 0),
    # ---- the clock section, down the middle ----
    "U103": at(CX, FF_Y + 7.7, 90),   # fanout: CLK in below, Q0 left (to A), Q2 up then right (to B)
    "U102": at(CX, FF_Y + 18.2, 90),  # PLL: RFoutA up, RFoutB right, OSCin down
    "U104": at(CX + 10.0, FF_Y + 9.0, 0),          # reference buffer: IN0 below, OUT0/OUT1 right, up to J1 (rev B: 4.7 mm
                                                   # higher, clear of channel B's row D; 2026-11-24: 2 mm further right, so
                                                   # the fanout's Q3 runs out to sampler 1's CLK pins between them)
    "U101": at(CX + 1.5, FF_Y + 29.4, 90),         # squarer: OUT1 up (under OSCin, 4 mm below the PLL for OSCin's DC blocks), IN+ down
    # ---- the pMCU, its heater loops and SWD, low in the middle, by most of what they drive ----
    "U407": at(CX, 76.0, 0),
    "U501": at(CX, 64.5, 90),         # the heater op-amp, under the squarer
    "U502": at(CX - 6.0, 64.5, 0), "U503": at(CX - 6.0, 61.0, 0), "U504": at(CX - 6.0, 57.5, 0),     # the heater PWM gates
    "J403": at(CX + 8.5, 84.0, 0),   # Tag-Connect: in the zone, by the pMCU (the cover comes off to program it)
    # ---- temperature: the four loop sensors, sited by sim/thermal_layout.py (sim/THERMAL_LAYOUT.md, four groups at a
    # 6.5 W cap, 65 C: +-0.65 C over the 21 critical parts between lab and flight) ----
    # (s84, in the final frame: the zone y 27-108.8; build/thermal_layout_4g.json, sim/THERMAL_LAYOUT.md: 0.92 C worst,
    # every loop settles in every model variant, 1.81 C at a 4.75 V rail and 2.73 C at 4.5 V; every sensor 1.3 mm or
    # more from every RF line, ends included)
    "U505": at(53.0, 80.0, 0), "U506": at(28.0, 79.0, 0), "U507": at(28.0, 34.0, 0),
    "U508": at(56.0, 34.0, 0),        # loop 4's sensor
    # ---- heaters, on the bottom, sited by the same search, out of the banks' and stub sections' via fields ----
    "R507": at(52.0, 82.0, 0, "B"), "R508": at(35.5, 86.5, 90, "B"), "R509": at(10.0, 81.0, 90, "B"),
    "R510": at(19.5, 34.5, 0, "B"), "R511": at(26.5, 32.5, 90, "B"), "Q501": at(59.0, 99.0, 0, "B"),
    "R518": at(17.5, 94.0, 90, "B"), "R519": at(22.5, 94.0, 90, "B"), "R520": at(26.0, 82.0, 90, "B"),
    "R521": at(58.0, 92.0, 0, "B"), "R522": at(45.5, 43.0, 90, "B"), "Q502": at(8.0, 89.0, 0, "B"),
    "R529": at(26.0, 39.0, 0, "B"), "R530": at(3.0, 33.5, 90, "B"), "R531": at(15.5, 30.0, 0, "B"),
    "R532": at(39.0, 35.0, 0, "B"), "R533": at(69.5, 32.0, 90, "B"), "Q503": at(37.0, 42.0, 0, "B"),
    "R543": at(72.5, 84.0, 90, "B"), "R544": at(77.0, 85.0, 90, "B"), "R545": at(76.5, 34.5, 90, "B"),
    "R546": at(61.0, 35.0, 0, "B"), "R547": at(58.5, 30.5, 0, "B"), "Q504": at(36.0, 62.0, 0, "B"),
    # the drive resistors beside their BCP56s, nearest the pin each serves
    "R526": at(33.75, 46.5, 0, "B"),    # Q503's base (100)
    "R527": at(32.5, 36.75, 0, "B"),    # Q503's emitter sense (1 ohm, HEAT3_I)
    "R541": at(34.0, 56.75, 0, "B"),    # Q504's emitter sense (1 ohm, HEAT4_I)
    # ---- each flip-flop's enable gate, beside its feed chokes ----
    "U202": at(22.7, 35.3, 0), "U302": at(74.7, 35.3, 0),
    "R423": at(20.02, 40.8, 180), "R424": at(72.02, 40.8, 180),   # their enables' pull-downs, below the feeds (channel
                                                                   # B's had sat at the flip-flop's R pins and blocked their fan-out)
    "C531": at(21.0, 70.6, 0, "B"), "C532": at(59.0, 70.6, 0, "B"),     # the bank TMP1075s' decoupling
    # ---- telemetry: the INA3221s in the cold end by the regulators; the TMP1075s where the loops do not look ----
    # rev B (2026-11-24): U410 4.5 mm right, out from under the LDO U406 (top side, directly over it): the top layer
    # there is clear, so its sense pins and its paddle get vias (+3V3_PLL and SNS_SDA had been walled in at its pins in
    # half the routes, and its paddle's ground island had no room for a stitching via); its VS 100 nF below pin 16
    # and U411 1.5 mm right with its 100 nF, so the two monitors' facing pin rows are 3.4 mm apart, not 1.9 (the first
    # campaign with U410 moved walled ISNS_GNSS and +3V3_PLL in between them)
    "U410": at(64.4, 17.0, 0, "B"), "U411": at(71.5, 17.0, 0, "B"),     # under the cold end, beside the regulators
    "C490": at(62.2, 13.6, 0, "B"), "C491": at(75.3, 18.2, 90, "B"),    # their VS decoupling, at the VS pins
    # (C490 above U410's VS pin 4: below pin 16 it sat on pin 15's way out, ISNS_RF; 2026-11-24)
    # the CML LDO's feedback resistor where it stood before U410 moved (the placer then put it 1.7 mm lower, inside a
    # loop of U405's NR/SS line, and ISNS_CML was walled in at its pad; 2026-11-24)
    "R416": at(54.94, 20.08, 180),
    "R497": at(34.0, 2.6, 0),                        # the 5 V input's shunt, after the PTC
    "R498": at(46.5, 2.6, 0),                        # the 3.3 V input's shunt, before the ferrite's rail
    "U510": at(28.5, 15.8, 0),                       # the cold end
    "U511": at(21.0, 65.0, 0, "B"), "U512": at(59.0, 65.0, 0, "B"),     # under each filter bank, below the GHz rows' arms (their ground vias)
    "U513": at(5.0, O.L - 5.5, 0, "B"),              # the far end, the corner beside OUT A (outside the zone)
    # ---- the PPS input, by its jack ----
    "U402": at(O.SMA_X["PPS_IN"] + 3.5, O.SMA_SLOT_Y - 2.5, 0),
    "D401": at(O.SMA_X["PPS_IN"] - 1.0, O.SMA_SLOT_Y - 1.8, 90),   # the PPS input's ESD diode, inside the slot (it had
                                                                   # sat on the jack's leg)
}
# DroneChirp-ECP5: the digital region's chips and connectors (gen/place_digital.py)
import place_digital as _PD
ANCHORS.update(_PD.ANCHORS)
# the anchors above written in absolute y for the zone (the thermal search's sites, the pMCU and its neighbours) were
# found with the cold slot at y 21; they move with the zone
_ZONE_SHIFT = O.COLD_SLOT_Y - 21.0
for _r in ["U407", "U501", "U502", "U503", "U504", "J403", "U511", "U512"]:
    if _r in ANCHORS:
        _x, _y, _rot, _side = ANCHORS[_r]
        ANCHORS[_r] = (_x, _y + _ZONE_SHIFT, _rot, _side)
# rev B: every zone anchor written in absolute y (the thermal search's sites, the pMCU and its neighbours, the gates)
# moves with the GNSS strip and the longer banks (outline.revb_y); sim/thermal_layout.py re-sites the heaters
for _r in ["U505", "U506", "U507", "U508", "R507", "R508", "R509", "R510", "R511", "Q501", "R518", "R519", "R520",
           "R521", "R522", "Q502", "R529", "R530", "R531", "R532", "R533", "Q503", "R543", "R544", "R545", "R546",
           "R547", "Q504", "R526", "R527", "R541", "U202", "U302", "R423", "R424", "U407", "U501", "U502", "U503",
           "U504", "J403", "U511", "U512", "C531", "C532"]:
    if _r in ANCHORS:
        _x, _y, _rot, _side = ANCHORS[_r]
        ANCHORS[_r] = (_x, O.revb_y(_y), _rot, _side)
# ---- rev B: the loop sensors, heaters, BCP56s and drive resistors (sim/THERMAL_LAYOUT.md "Rev B": f953, four groups,
# 65 C, 7.2 W; build/thermal_layout_revb.json), in rev B's absolute frame: after the revb_y loop, overriding it ----
ANCHORS.update({
    "U505": at(69.0, 34.0, 0), "U506": at(48.0, 129.0, 0), "U507": at(76.0, 120.0, 0),
    "U508": at(3.0, 42.0, 0),         # loop 4's sensor
    # heaters, on the bottom (2026-11-25: R509, R529, R531, R532, Q502, Q503 and Q504 nudged 0.5-1 mm, which with
    # row D's LFCV-1450+ and channel B's row D 1 mm further in holds the thermal check's worst lab-to-flight swing at
    # 1.54 C: 1.88 C without them; docs/LAYOUT.md)
    "R507": at(62.5, 48.5, 90, "B"), "R508": at(67.5, 39.5, 90, "B"), "R509": at(66.5, 33.0, 0, "B"),
    "R510": at(63.0, 39.5, 90, "B"), "R511": at(39.0, 45.0, 90, "B"), "Q501": at(55.5, 58.0, 0, "B"),
    "R518": at(17.5, 126.5, 90, "B"), "R519": at(42.0, 126.0, 90, "B"), "R520": at(41.5, 116.5, 90, "B"),
    # (DroneChirp-ECP5, 2026-11-25: R519 and R520 are moved aside for the delay chip below the pMCU, at the end of
    # this block; the board agent re-sites every heater with sim/thermal_layout.py afterwards)
    "R521": at(36.5, 111.0, 90, "B"), "R522": at(38.5, 37.0, 90, "B"), "Q502": at(31.0, 135.5, 0, "B"),
    "R529": at(72.0, 135.5, 0, "B"), "R530": at(72.0, 124.0, 90, "B"), "R531": at(52.0, 114.0, 0, "B"),
    "R532": at(45.0, 93.0, 90, "B"), "R533": at(41.0, 53.0, 90, "B"), "Q503": at(56.5, 133.5, 0, "B"),
    "R543": at(11.0, 47.0, 0, "B"), "R544": at(17.5, 50.0, 90, "B"), "R545": at(15.0, 42.5, 0, "B"),
    "R546": at(17.5, 36.0, 90, "B"), "R547": at(13.0, 33.5, 90, "B"), "Q504": at(5.0, 118.5, 90, "B"),
    # the drive resistors on the bottom, beside their BCP56, nearest the pin each serves
    "R526": at(51.25, 135.75, 90, "B"),   # Q503's base (100, 0402), by its pin 1 (moved with Q503, 2026-11-25)
    "R527": at(50.5, 131.25, 90, "B"),    # Q503's emitter sense (1 ohm, 1206), by its pin 3 (moved with Q503)
    "R541": at(3.5, 125.0, 0, "B"),       # Q504's emitter sense (1 ohm, 1206), by its pin 3
    "R505": at(61.6, 58.0, 90, "B"),       # Q501's emitter sense (1 ohm), on the bottom by its BCP56 (THERMAL_LAYOUT.md
                                          # follow-up; on top the rules had put it on lane 1's sampler)
    # DroneChirp-ECP5: aside for the delay chip U105 (at (40, 123.5) on the bottom): R519 4.25 mm right, R520 0.5 mm up
    "R519": at(46.25, 126.0, 90, "B"), "R520": at(41.5, 116.0, 90, "B"),
})
# DroneChirp-ECP5: this board's own heater layout (sim/thermal_layout.py on its outline and parts), when it has one:
# gen/heaters_ecp5.py, written from the search's saved layout, replaces the pod's rev B sites above
import heaters_ecp5 as _HE  # noqa: E402
ANCHORS.update(_HE.ANCHORS)


# ---- rev B: the GNSS strip (gen/outline.FRAMES; docs/REVB.md).  The frames, the jacks, the SAWs and LNAs on each
# compartment's centre line, the samplers and muxes by the flip-flops; their passives by the rules.  Lane 1 is lane 0
# turned about the board's centre line (each chip turned 180 degrees: its in and out pads swap sides with the flow).
def _gnss_anchors():
    out = {}
    for lane, h in ((0, 7), (1, 8)):
        f0, f1 = O.FRAMES[(lane, 0)], O.FRAMES[(lane, 1)]
        mx = (lambda x: x) if lane == 0 else (lambda x: O.W - x)
        mr = (lambda r: r) if lane == 0 else (lambda r: (r + 180) % 360)
        c0 = ((f0[0] + f0[2]) / 2, (f0[1] + f0[3]) / 2)
        c1 = ((f1[0] + f1[2]) / 2, (f1[1] + f1[3]) / 2)
        for k, (cx, cy) in enumerate((c0, c1)):
            out["SH%d%02d" % (h, k + 1)] = at(cx, cy, 0)
            for j, (dx, dy, rot) in enumerate(O.CLIPS[k]):
                out["SH%d%d%d" % (h, k + 1, j + 1)] = at(cx + dx, cy + dy, rot)
        # DroneChirp-ECP5 (Prompt 45): the GNSS input is an edge SMA, its barrel out of the side edge (gen/revb_plan.JACK_XY)
        out["J%d01" % h] = at(*RP.JACK_XY[lane], 180 if lane == 0 else 0)
        # the input can, from its inner end toward the edge (lane 0: right to left): SAW0, LNA1, SAW1, LNA2
        # (DroneChirp-ECP5: from its outer end when the lane enters there, gen/revb_plan.ENTRY)
        for ref in ("FL%d01", "U%d02", "FL%d02", "U%d03"):
            out[ref % h] = at(mx(RP.input_x(lane, ref)), c0[1], RP.SAW_ROT[(lane, 0)] if ref.startswith("FL") else RP.LNA_ROT[(lane, 0)])
        # the output can, back toward the middle (lane 0: left to right): the pad, SAW2, LNA3, SAW3, LNA4
        for ref, x in (("FL%d03", 25.0), ("U%d04", 28.0), ("FL%d04", 30.8), ("U%d05", 33.6)):
            out[ref % h] = at(mx(x), c1[1], RP.SAW_ROT[(lane, 1)] if ref.startswith("FL") else RP.LNA_ROT[(lane, 1)])
        # (2026-11-24: the places are the isolation design's; the LNAs were turned 180 degrees from these, each AI facing
        # away from the SAW feeding it, which no chain could be laid through)
        # the sampler, its CLK pins facing its own fanout output, and the RX mux beside it (gen/revb_plan.SAMPLER, MUX)
        out["U%d10" % h] = at(*RP.SAMPLER[lane])
        out["U%d11" % h] = at(*RP.MUX[lane])
    out["U901"] = at(*RP.U901_AT)                                               # the LNAs' LDO, in the corridor between the cans
    out["J901"] = at(O.W - 4.5, 18.5, 90)                                       # the F9P's PPS in, the cold end's corner
    return out


ANCHORS.update(_gnss_anchors())
# the cans' rings and clips: nothing else on them (the parts inside are the chains')
for (_lane, _c), (_x0, _y0, _x1, _y1) in O.FRAMES.items():
    _w = O.FRAME_LAND / 2 + 0.3 + 0.6                     # the ring, the clips' reach inside the wall line, the gap
    KEEPOUTS += [(_x0 - _w, _y0 - _w, _x1 + _w, _y0 + _w), (_x0 - _w, _y1 - _w, _x1 + _w, _y1 + _w),
                 (_x0 - _w, _y0 - _w, _x0 + _w, _y1 + _w), (_x1 - _w, _y0 - _w, _x1 + _w, _y1 + _w)]
# the bank monitors (TMP1075, top): below rows A and B's ends, above the outgoing switch's jog to row A
# (x between rows A's and B's lines, which run on down from the rows' ends to the outgoing switch's jogs)
ANCHORS["U511"] = at(LINE_X["A"] - 7.2, BANK_Y1 - 2.3, 0)
ANCHORS["U512"] = at(LINE_X["B"] + 7.2, BANK_Y1 - 2.3, 180)
ANCHORS["C531"] = at(LINE_X["A"] - 7.2, BANK_Y1 - 5.1, 0)
ANCHORS["C532"] = at(LINE_X["B"] + 7.2, BANK_Y1 - 5.1, 0)
# the clock section's parts the rules had placed in rev A, back where they were relative to it (the GNSS samplers'
# parts now crowd the strip above the fanout)
ANCHORS["C116"] = at(34.0, FF_Y + 11.59, 90)
ANCHORS["R420"] = at(44.8, FF_Y + 12.1, 0)      # PLL_CSB's pull-up: below the fanout's Q3 legs (2026-11-24)
# the PPS buffer 0.9 mm right of where the placer had it, 2.4 mm from the TX_EN translator U401 instead of 1.5: their
# facing pins' stubs left its input no room for a via (F9P_PPS_BUF unjoined in most routes; 2026-11-24)
ANCHORS["U902"] = at(45.1, 12.0, 0)
# rev B (2026-11-24): the heater op-amp 2 mm higher, its passives with it (the placer follows), and the band it frees
# above the pMCU kept free of parts.  The op-amp's south passives and their ground vias had stood 0.6-1 mm from the
# pMCU's outer fan-out vias, a wall its north-side lines could not pass (PLL_CE, PLL_MUXOUT, SPI_SCK, SZG_SCL,
# TX_EN_3V3 walled in at their vias in most routes).  The pMCU itself stays: 2 mm lower, tried first, put its north
# and south via rows on the drive resistors R521's and R520's pads underneath (B.Cu), and 13 of its 38 escape lines
# found no way out (none with it where it is).  Neither part is a heat source in sim/thermal_layout.py; its check was
# rerun (docs/LAYOUT.md).
OPAMP_RISE = float(os.environ.get("DRONECHIRP_OPAMP_RISE", "2.0"))
_x, _y, _rot, _side = ANCHORS["U501"]
ANCHORS["U501"] = (_x, _y - OPAMP_RISE, _rot, _side)
_px, _py = ANCHORS["U407"][:2]
KEEPOUTS.append((_px - 6.5, _py - 8.3, _px + 6.5, _py - 4.7))
# and a band below it (2026-11-24): its south escape lines (routes.escapes, 3 mm past the pins) had ended on the feedback
# resistors' row (R542, R506 at y 117.5-118.6), walling in their pads (U501D--, HEAT4_I unjoined in every route)
KEEPOUTS.append((_px - 6.5, _py + 3.65, _px + 6.5, _py + 7.4))
# the op-amp's south passives (its pins 1-7's parts) 0.25 mm further apart than the placer's usual courtyard gap: their
# own short lines, routed first, had walled in the row's other pads (U501A--, C501-Pad1, C506-Pad2 in every route)
LOOSE_GAP = 0.55
# the heater gates beside the TLV9064 sections they feed (gen/sch_heat.UNIT, 2026-11-25): loop 2 (section A, south-west)
# and loop 4 (D, north-west) west of the op-amp, at rev B's first gate sites; loop 1 (C, north-east) and loop 3 (B,
# south-east) the same distance east.  Until then loops 1-3 had the three west sites and loop 4's gate stood by the pMCU
_ox, _oy = ANCHORS["U501"][:2]
ANCHORS.update({"U503": at(_ox - 6.0, _oy + 2.0, 0), "U509": at(_ox - 6.0, _oy - 6.41, 0),
                "U502": at(_ox + 8.3, _oy - 6.41, 0), "U504": at(_ox + 8.3, _oy + 2.0, 0)})
#   (the east pair 8.3 mm out, not 6: at 6 they stood in the squarer's REF IN corridor (opamp_parts), and its
#   Net-(U101-IN+) failed in the RF stage of every route started so)
ANCHORS["C118"] = at(35.0, FF_Y + 22.2, 90)        # upright: row D's arms (channel A) reach x 32.6
ANCHORS["C122"] = at(CX + 5.6, FF_Y + 24.0, 90)    # the VCO supply's RC capacitor (1206), below the PLL's right corner

# ---- DroneChirp-ECP5 (2026-11-25): the RF block's anchors for this board's netlist (docs/TELEMETRY.md) ----------------
# The pod's anchors whose references are other parts here, or gone (the SYZYGY translators, the tongue's shunts): an
# anchor is keyed by reference, so each is dropped and its part, where there is one, anchored under its new number
# (the pod's R416, FB_PG's resistor, is R414 here; R420, PLL_CSB's pull-up, R418; R423/R424, the enables' pull-downs,
# R421/R422.  Here R416 is U406's NR/SS resistor, R420 ATTB_LE's pull-down, R423/R424 the detectors' 1 k to the pMCU)
for _r in ("U401", "U403", "R497", "R498", "R416", "R420", "R423", "R424"):
    ANCHORS.pop(_r, None)
ANCHORS["R414"] = at(54.94, 20.08, 180)              # the CML LDO's FB_PG resistor, where the pod's R416 stood
ANCHORS["R421"] = at(20.02, O.revb_y(40.8 + _ZONE_SHIFT), 180)     # FF_EN_A's pull-down, where the pod's R423 stood
ANCHORS["R422"] = at(72.02, O.revb_y(40.8 + _ZONE_SHIFT), 180)     # FF_EN_B's (the pod's R424)
# The second fan-out stage (gen/sch_telem.py: U103's Q1 feeds U1401, whose Q0, Q1 and Q2 clock sampler 0, sampler 1 and
# the monitor sampler U1403; docs/TELEMETRY.md section 2).  The two GNSS samplers' CLK legs leave U1401 on the top layer
# without crossing and nearly the same length (gen/tune.py matches them):
#   - U1401 at rot 0 between the two GNSS samplers, just above the first fan-out: CLK in on its left (U103's Q1 comes
#     up beside it), Q0 up and left to U710's CLK pins (which face down), Q1 right and up into U810's, Q2 right to two
#     vias and down the centre column on In2 to U1403;
#   - U103 2.2 mm lower than the pod had it, so U1401's Q0 pair passes between U710's CLK pins and U1401's own top pins,
#     and U103's Q1 (CLK_FO2) and Q2 run left and right in the 0.95 mm between the two chips' pin tips (gen/revb_plan.
#     clocks lays them: P on the lower lane, N on the upper).  The bit clock's blocks C123/C124 stand between U103 and
#     the PLL, C123 straight over RFoutAP (gen/placement.clock_parts);
#   - U1403 (NB7V52M, 0.265 W) on the bottom mid-zone, not under the clock section (2026-11-25, the board agent's thermal
#     check: there the fan-outs reached 85.3 C, over the 85 C limit; with it mid-zone, 83-85 C, sim/thermal_layout.py).
#     The board agent's (46, 106) is the pMCU's: its north escape vias' band (KEEPOUTS, y 103.2-106.8) and its In2/B.Cu
#     escapes (x <= 46.4, y 105-118), and west of x 47 below y 103 stand the op-amp's bottom groups and the heater R532.
#     The nearest free square is east of them and north of the band, 3.4 mm west of channel B's fence vias (x 53.66):
#     at rot 90 its D faces south (the switch's RFC line comes up from U1402 at y 131), Q north (RX2 to DCU1), CLK west,
#     each pair straight out of its pins into its blocks (gen/revb_plan.clocks, clock_vias).
# The pod sent U103's Q1 and Q3 straight to the samplers.  A second stage between them fits no other way on the top
# layer: at rot 90 (CLK in from below) its Q1 and Q2 both leave the top edge and sampler 1's leg would cross the
# monitor's; every other turn wants its input from a side U103 is not on.
U103_DROP = 2.2
_x, _y, _rot, _side = ANCHORS["U103"]
ANCHORS["U103"] = (_x, _y + U103_DROP, _rot, _side)
ANCHORS["U1401"] = at(40.6, FF_Y + 5.2, 0)
ANCHORS["U1403"] = at(49.8, 100.5, 90, "B")
# The rest of the telemetry sheet's chips and jacks (gen/sch_telem.py, sch_signal.delay_chip, sch_gnss), each at the free
# spot nearest its target that the placer's own blocked() allows both ways (scratch find.py, as the pod's round seven did),
# with room kept round each chip for its passives.  The clock section's top is full, so its new low-frequency chips go on
# the bottom under it, clear of the banks' bottom keep-outs (BANK_KEEP_BOTTOM), their passives with them (SIDE_HOSTS).
ANCHORS.update({
    # the delay chip (MC100EP196B, 0.5 W) on the bottom of the centre column below the pMCU (2026-11-25, the board agent:
    # in the clock corner the thermal model put the fan-out at 85-88 C).  Not at (40, 115), right under the pMCU: its
    # top pin row would stand under the pMCU's exposed-pad vias (to y 114.3) and in the band its south escape vias take
    # (KEEPOUTS, y 115.15-118.9), so 8.5 mm lower.  RFoutB (from C150/C151) and DLY_OUT (to C130/C131) are now 312.5 MHz
    # pairs of about 50 mm; its 14 series resistors stand in two rows on the bottom west of it
    "U105": at(40.0, 123.5, 180, "B"),      # D pins north, IN east, OUT and FTUNE west, LEN/SETMIN/SETMAX south
    "U1405": at(44.0, 71.5, 0, "B"),        # the 5 GHz detector, its tap at U103's Q3 (C1433, R1429 by the pull-down)
    "U1414": at(36.5, 71.0, 0, "B"),        # TMP1075, the clock section: under the PLL's top-left corner
    "U1406": at(35.4, 75.25, 0, "B"),       # Vtune's follower, under the PLL's left side (its 100 k at pin 35's node)
    "U1407": at(42.5, 82.0, 0, "B"),        # the slow ADC, between its inputs: the detectors, Vtune, FTUNE
    "U1404": at(38.0, 87.5, 0, "B"),        # the reference detector, under the squarer (its tap at REF_SQIN)
    # outside the zone, by the cold end's regulators: the delay chip's LDO (0.3 W, kept out of the heated zone) and the
    # samplers' +2V5_SMP LDO with its INA226
    "U106": at(37.0, 16.5, 0), "U1419": at(37.0, 22.0, 0), "U1420": at(30.75, 21.0, 0),
    # the F9P connectors (JST-GH 6), one on each long edge of the cold end, mouths out (14 mm of edge between the M3 hole
    # and the cold slot holds one; a second side by side would reach into the slot or the digital region), their ESD at
    # their pins (below), F9P A's TIMEPULSE buffer by its connector
    "J901": at(4.5, 17.5, 270), "J902": at(75.5, 17.5, 90), "U902": at(11.6, 19.4, 0),
    # the monitor switch midway between the two post-filter taps (x 14 and 66), a little below their height: with the
    # absorptive PE42540 every tap line is terminated whichever throw is selected, so their lengths no longer matter;
    # there the switch needs two 24 mm tap lines and one 35 mm run (RFC to U1403, up the centre column past the pMCU's
    # east side; 60 mm until U1403 moved mid-zone), where beside U1403 it would need two long tap lines and one short one
    "U1402": at(40.5, 131.0, 180),
    #   the PE42540 (absorptive since 2026-11-25): at rot 180 RF1 faces channel A's tap (left), RF2 channel B's (right),
    #   RFC up the centre column toward U1403, V1-VDD down; its exposed-pad vias clear of U105's pads below
    # TRIG OUT at the far end's right corner (the pod's spot: outside the zone, room), its buffer beside it
    "J1401": at(75.5, 151.5, 0), "U1417": at(71.25, 146.5, 90),
    # four parts the rules had placed, held where they stood before U1403 and its RX2 blocks left the clock section
    # and the GNSS strip (2026-11-25): without these the placer re-hung them 4-11 mm off (C1403, the +2V5_SMP LDO's
    # 10 uF, 9.5 mm from its OUT pin instead of 5.8; sampler 1's injection couplers 6-12 mm off and apart)
    "C1403": at(40.93, 27.5, 0), "C826": at(52.52, 54.86, 180), "C827": at(57.97, 54.83, 180),
    "C828": at(50.27, 54.61, 180), "C825": at(59.34, 59.25, 180),
    "R418": at(49.0, 71.45, 0),              # PLL_CSB's pull-up (the pod's R420 spot is now U103's): above channel B's rows,
    #                                          below IN0_N's planned line from R120 back to C131 (gen/revb_plan.clocks)
    # the MMCX test points (THT: both sides clear), each its pick-off at its line and a 50 ohm run to it:
    "J702": at(26.5, 56.5, 0),               # sampler 0's input, 6 mm from its D
    "J802": at(75.5, 55.0, 0),               # sampler 1's input: the right edge, 30 mm (no 5 mm square free nearer)
    "J106": at(56.5, 64.5, 0),               # the LMK1D1204's OUT2 (REFCLK), right of it
    "J1403": at(5.0, 55.0, 0),               # the 5 GHz monitor (CLK TP): the left edge, 37 mm on In2 (none nearer)
    "J1402": at(31.0, 107.0, 0),             # REF after the squarer: below channel A's bank, 25 mm
    "J1404": at(5.5, 62.5, 0), "J1405": at(75.75, 65.75, 0),      # each flip-flop's Q, the long edges by the flip-flops
    "J1406": at(5.0, 129.0, 0), "J1407": at(75.0, 130.75, 0),     # each post-filter tap, the long edges by the attenuators
    # the telemetry sheet's test pads (the ADC's spares, the buses, PPS, the RF rails), three columns at 2.85 mm in the
    # free block below channel A's bank, clear of its stubs (the pod's grid is below its pMCU, where the monitor switch
    # stands here); TP1417-TP1422 (the digital region's rails) are the digital helper's
    **{"TP%d" % (1401 + k): at(26.0 + 2.85 * (k % 3), 112.0 + 2.85 * (k // 3), 0) for k in range(16)},
})
GROUP_OF = {}
SIDE_HOSTS = {"U1403", "U105", "U107", "U1405", "U1414", "U1406", "U1407", "U1404"}   # DroneChirp-ECP5: chips on the bottom, whose passives go there too
BELOW_KIDS = {"U1401", "U710", "U810", "U103"}               # top-side chips whose rule-placed passives go on the bottom under them: the second
#   fan-out's decoupling, VREF capacitor and six output pull-downs (its pins' surroundings on top are its legs' and blocks');
#   the GNSS samplers' decoupling and sampler 0's VT bias (the rules had put C721 in the RX mux's fan band, R711 on J702);
#   the first fan-out's decoupling and VREF capacitor (its right side is the 5 GHz monitor's taps now)


# ---- CostasLink's placement engine (gen/placement.py there), its LO blocks and label strips removed ----
def turn(x, y, rot):
    """A footprint-local point turned by KiCad's rotation (counter-clockwise on the screen)."""
    c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    return (x * c + y * s, -x * s + y * c)


def place_pt(local, pos):
    x, y, rot, side = pos
    lx, ly = local
    if side == "B":
        ly = -ly                                   # pcbnew's Flip() mirrors y (measured in gen/board.py's check)
    tx, ty = turn(lx, ly, rot)
    return (x + tx, y + ty)


def bbox_of(court, pos):
    x0, y0, x1, y1 = court
    pts = [place_pt(p, pos) for p in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
    return (min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts))


def hit(a, b, gap=0.0):
    return a[0] < b[2] + gap and b[0] < a[2] + gap and a[1] < b[3] + gap and b[1] < a[3] + gap


# ----------------------------------------------------------------------------------------------
# inputs: footprints and the netlist
# ----------------------------------------------------------------------------------------------
def load_footprints():
    """name -> dict(pads={num: (x, y, w, h)}, court=(x0, y0, x1, y1), tht=bool)."""
    out = {}
    pretty = os.path.join(BI.HW, "lib", BI.LIB + ".pretty")
    for f in sorted(glob.glob(os.path.join(pretty, "*.kicad_mod"))):
        node = parse(open(f, encoding="utf-8").read())[0]
        name = os.path.basename(f)[:-10]
        pads, tht = {}, False
        for p in kids(node, "pad"):
            num, kind = val(p), val(p, 2)
            a = kid(p, "at")
            sz = kid(p, "size")
            if kind == "thru_hole":
                tht = True
            lay = kid(p, "layers")
            if kind == "np_thru_hole" or not lay:
                continue
            layers = [val(lay, i) for i in range(1, len(lay))]
            if not any(l in ("F.Cu", "*.Cu") for l in layers):
                continue                           # paste-only windows
            if num not in pads:
                pads[num] = (float(val(a)), float(val(a, 2)), float(val(sz)), float(val(sz, 2)))
        xs, ys = [], []
        for it in node:
            if isinstance(it, list) and head(it) in ("fp_line", "fp_rect", "fp_circle", "fp_poly", "fp_arc"):
                lay = kid(it, "layer")
                if lay and val(lay) in ("F.CrtYd", "B.CrtYd"):
                    if head(it) == "fp_circle":
                        c, e = kid(it, "center"), kid(it, "end")
                        r = math.hypot(float(val(e)) - float(val(c)), float(val(e, 2)) - float(val(c, 2)))
                        xs += [float(val(c)) - r, float(val(c)) + r]; ys += [float(val(c, 2)) - r, float(val(c, 2)) + r]
                        continue
                    for k in ("start", "end"):
                        q = kid(it, k)
                        if q:
                            xs.append(float(val(q))); ys.append(float(val(q, 2)))
                    pts = kid(it, "pts")
                    if pts:
                        for xy in kids(pts, "xy"):
                            xs.append(float(val(xy))); ys.append(float(val(xy, 2)))
        if xs:
            court = (min(xs), min(ys), max(xs), max(ys))
        else:                                      # a test point: its pad
            x, y, w, h = next(iter(pads.values()))
            court = (x - w / 2, y - h / 2, x + w / 2, y + h / 2)
        if name.startswith("ShieldCan") or "S03-15100300" in name:   # rev B: a can's ring holds the GNSS chain inside; nothing collides
            court = (-0.05, 4.95, 0.05, 5.05)      # with the can itself: a speck on its ring's bottom wall (KEEPOUTS keep the ring clear)
        out[name] = dict(pads=pads, court=court, tht=tht)
    return out


def load_netlist():
    doc = parse(open(os.path.join(os.environ["DRONECHIRP_HW_FROZEN"], "netlist.net") if os.environ.get("DRONECHIRP_HW_FROZEN")
                     else BI.NETLIST, encoding="utf-8").read())[0]
    comps = {}
    for c in kids(kid(doc, "components"), "comp"):
        ref = val(kid(c, "ref"))
        fp = val(kid(c, "footprint"))
        if not fp or fp.endswith(":"):
            continue                               # PWR_FLAGs
        props = {}
        for p in kids(c, "property"):
            nm, vl = kid(p, "name"), kid(p, "value")
            props[val(nm) if nm else "?"] = val(vl) if vl else ""
        comps[ref] = dict(value=val(kid(c, "value")), fp=fp.split(":")[-1], dnp="dnp" in props)
    nets = {}
    for n in kids(kid(doc, "nets"), "net"):
        nets[val(kid(n, "name"))] = [(val(kid(x, "ref")), val(kid(x, "pin"))) for x in kids(n, "node")]
    return comps, nets


def load_sch_positions():
    """ref -> (sheet file, x, y): where the schematic drew each symbol.  A capacitor between a rail
    and ground belongs to the chip it was drawn beside (gen/sch_blocks.supply_bar draws one per pin)."""
    out = {}
    for f in sorted(glob.glob(os.path.join(BI.HW, "*.kicad_sch"))):
        doc = parse(open(f, encoding="utf-8").read())[0]
        for s in kids(doc, "symbol"):
            a = kid(s, "at")
            ref = None
            for p in kids(s, "property"):
                if val(p) == "Reference":
                    ref = val(p, 2)
            if ref and a and not ref.startswith("#") and ref not in out:
                out[ref] = (os.path.basename(f), float(val(a)), float(val(a, 2)))
    return out


def is_rail(net):
    return net == "GND" or net.startswith("+") or net.endswith("VBUS")


def refkey(ref):
    m = re.match(r"([A-Z]+)(\d+)", ref)
    return (m.group(1), int(m.group(2))) if m else (ref, 0)


# ----------------------------------------------------------------------------------------------
# the plan
# ----------------------------------------------------------------------------------------------


class Plan:
    def __init__(self):
        self.fps = load_footprints()
        self.comps, self.nets = load_netlist()
        self.pos = {}                              # ref -> (x, y, rot, side)
        self.want = {}                             # ref -> (nx, ny): the direction to push it if it collides
        self.b_kids = set()                        # passives put below by host_side (the pod's round seven, ported)
        self.pin_net = {}
        for net, nodes in self.nets.items():
            for ref, pin in nodes:
                self.pin_net[(ref, pin)] = net
        self.report = []
        self.sch = load_sch_positions()
        self.group = {}                            # ref -> the silkscreen block it belongs to
        self.on_line = set()                       # series parts on an RF chain line: they move along it only
        self.tight = set()                         # parts placed together on purpose (the stub section): no spacing between them
        self.snug = set()                          # parts placed by hand at RF nodes: SNUG from their neighbours, not GAP
        # the heater op-amp's south passives (two-pad parts on its pins 1-7's nets, ground and rails aside): LOOSE_GAP
        rails = {"GND"} | {n for n in self.nets if n.lstrip("/").startswith(("+3V3", "+5V", "+2V5"))}
        self.loose = {r for pin in "1234567" for r, _ in self.nets.get(self.pin_net.get(("U501", pin), ""), [])
                      if r != "U501" and r[0] in "RC" and self.pin_net.get(("U501", pin)) not in rails}
        for ref, p in ANCHORS.items():
            if ref in self.comps:
                self.pos[ref] = p
                if ref in GROUP_OF:
                    self.group[ref] = GROUP_OF[ref]
            else:
                self.report.append("anchor %s is not in the netlist" % ref)
        self.strips = []
        self.chain_parts = set()
        self.arm_list = []                         # compact rows' arms: (kind, refs, side)

    # ---- geometry of a placed part -------------------------------------------------------
    def fp(self, ref):
        return self.fps[self.comps[ref]["fp"]]

    def pad_xy(self, ref, num):
        x, y, w, h = self.fp(ref)["pads"][num]
        return place_pt((x, y), self.pos[ref])

    def centre(self, ref):
        return self.pos[ref][:2]

    def bbox(self, ref, pos=None):
        return bbox_of(self.fp(ref)["court"], pos or self.pos[ref])

    def side_normal(self, ref, num):
        """The outward direction from the chip's centre through the pad, snapped to an axis
        (a 2-terminal part: along its own axis, away from the other pad)."""
        px, py = self.pad_xy(ref, num)
        pads = self.fp(ref)["pads"]
        if len(pads) == 2:
            other = next(n for n in pads if n != num)
            ox, oy = self.pad_xy(ref, other)
            dx, dy = px - ox, py - oy
        else:
            cx, cy = self.centre(ref)
            dx, dy = px - cx, py - cy
        if abs(dx) >= abs(dy):
            return (1.0 if dx >= 0 else -1.0, 0.0)
        return (0.0, 1.0 if dy >= 0 else -1.0)

    def anchors_on(self, net, exclude):
        """Placed pads on `net` (ref, pin, x, y), chips first."""
        out = []
        for ref, pin in self.nets.get(net, []):
            if ref == exclude or ref not in self.pos:
                continue
            x, y = self.pad_xy(ref, pin)
            out.append((ref, pin, x, y))
        def prio(t):
            ref = t[0]
            if ref.startswith("TP"):
                return 4                                   # a test pad hosts nothing (the pod's round seven)
            if ref in SIDE_HOSTS:
                return 1.5                                 # the new chips below: after the chips that were there
            if ref[0] in "UQYTD":
                return 0
            if ref.startswith(("JP", "J3")):
                return 2
            if ref[0] == "J":
                return 3
            return 1
        out.sort(key=lambda t: (prio(t), t[0]))
        return out

    def host_side(self, ref):
        """The side a chip's passives go on: the bottom for the chips SIDE_HOSTS puts there (the top is full round them),
        else the top, as always.  A passive put below by this rule passes it on to the next one hung off it (the pod's
        round seven, ported 2026-11-25: an ADL5904's 4.02 ohm hangs off its DECL capacitor, not the chip)."""
        if ref in BELOW_KIDS:
            return "B"
        return self.pos[ref][3] if ref in SIDE_HOSTS or ref in self.b_kids else "F"

    def _kid(self, ref):
        if self.pos[ref][3] == "B":
            self.b_kids.add(ref)

    def place_two_terminal(self, ref):
        pads = self.fp(ref)["pads"]
        nums = sorted(pads, key=lambda n: (len(n), n))
        n1, n2 = nums[0], nums[1]
        net1, net2 = self.pin_net.get((ref, n1)), self.pin_net.get((ref, n2))
        a1 = self.anchors_on(net1, ref) if net1 and not is_rail(net1) else []
        a2 = self.anchors_on(net2, ref) if net2 and not is_rail(net2) else []
        half = abs(pads[n2][0] - pads[n1][0]) / 2 or abs(pads[n2][1] - pads[n1][1]) / 2
        court = self.fp(ref)["court"]
        clen = (court[2] - court[0]) / 2
        # a shunt: one end on a signal pad, the other on a rail or ground
        if (a1 and not a2 and (net2 is None or is_rail(net2))) or (a2 and not a1 and (net1 is None or is_rail(net1))):
            sig_pin, anchors = (n1, a1) if a1 else (n2, a2)
            aref, apin, ax, ay = anchors[0]
            nx, ny = self.side_normal(aref, apin)
            abox = self.bbox(aref)
            gap = GAP + self.escape(aref)
            # stand it outside the anchor's courtyard, the signal pad nearest the chip
            if nx:
                edge = abox[2] if nx > 0 else abox[0]
                cx = edge + nx * (gap + clen)
                cy = ay
                rot = 0 if (nx > 0) == (pads[sig_pin][0] < pads[n2 if sig_pin == n1 else n1][0]) else 180
            else:
                edge = abox[3] if ny > 0 else abox[1]
                cy = edge + ny * (gap + clen)
                cx = ax
                # at rot 90 local +x lands at -y (up), so pad 1 (local -x) lands BELOW: a part below the
                # chip (ny > 0) whose signal pad is pad 1 wants rot 270 (Response 9: every shunt above or
                # below a chip had its signal pad on the far side until this was turned round)
                rot = 270 if (ny > 0) == (pads[sig_pin][0] < pads[n2 if sig_pin == n1 else n1][0]) else 90
            self.pos[ref] = at(cx, cy, rot, self.host_side(aref))      # on its chip's side
            self._kid(ref)
            self.want[ref] = (nx, ny)
            self.group[ref] = self.group.get(aref)
            return True
        # a series part: between the nearest pair of anchors
        if a1 and a2:
            best = min(((math.hypot(p[2] - q[2], p[3] - q[3]), p, q) for p in a1 for q in a2), key=lambda t: t[0])
            _, p, q = best
            mx, my = (p[2] + q[2]) / 2, (p[3] + q[3]) / 2
            dx, dy = q[2] - p[2], q[3] - p[3]
            L = math.hypot(dx, dy) or 1.0
            # two chip pins that are not in line (the LO pair's blocks between two QFNs, the I/Q
            # series resistors): the part stands straight out of the finer chip's pin, so the planned
            # line leaves the pad along its axis and the bend comes after the part, not in front of
            # the pins beside it (Response 9)
            big = [t for t in (p, q) if t[0][0] in "UT" and len(self.fp(t[0])["pads"]) >= 5]
            # the line from the chip pin to the far end: is it along the pin's own axis?
            def along(t):
                nx, ny = self.side_normal(t[0], t[1])
                o = q if t is p else p
                ox, oy = o[2] - t[2], o[3] - t[3]
                Lo = math.hypot(ox, oy) or 1.0
                return (ox * nx + oy * ny) / Lo > 0.87            # within 30 degrees
            if big and (p[0] == q[0] or not all(along(t) for t in big)):
                if p[0] == q[0]:
                    # both ends on one chip (a loop filter's R3 from CP_OUT to TUNE): off the pin whose
                    # net has the fewer members, never across the chip
                    host = p if len(self.nets[net1]) <= len(self.nets[net2]) else q
                else:
                    host = max(big, key=lambda t: len(self.fp(t[0])["pads"]))
                near = n1 if host is p else n2
                self.place_shunt(ref, near, host[0], host[1])
                self.group[ref] = self.group.get(host[0])
                self.stagger(ref, host[0], host[1])
                return True
            if abs(dx) >= abs(dy):
                rot = 0 if (dx > 0) == (pads[n1][0] < pads[n2][0]) else 180
            else:
                rot = 270 if (dy > 0) == (pads[n1][0] < pads[n2][0]) else 90
            # pushed ALONG its line when it collides (sideways would bend the RF chains: Response 8)
            self.want[ref] = (dx / L, dy / L) if math.hypot(p[2] - mx, p[3] - my) < 4.0 else (-dx / L, -dy / L)
            self.pos[ref] = at(mx, my, rot, "B" if self.host_side(p[0]) == self.host_side(q[0]) == "B" else "F")
            self._kid(ref)
            if any(abs(p[2] - cx) < 0.4 and abs(q[2] - cx) < 0.4 for cx in LINE_X.values()):
                self.on_line.add(ref)
            self.group[ref] = self.group.get(p[0]) or self.group.get(q[0])
            return True
        # one end known, the other end's net has nothing placed yet: hang it off the known pad
        # along the chip's side, its free end outward (the next part of the chain follows it)
        if a1 or a2:
            known_pin, anchors = (n1, a1) if a1 else (n2, a2)
            aref, apin, ax, ay = anchors[0]
            nx, ny = self.side_normal(aref, apin)
            abox = self.bbox(aref)
            gap = GAP + self.escape(aref)
            if nx:
                cx = (abox[2] if nx > 0 else abox[0]) + nx * (gap + clen)
                cy = ay
                rot = 0 if (nx > 0) == (pads[known_pin][0] < pads[n2 if known_pin == n1 else n1][0]) else 180
            else:
                cy = (abox[3] if ny > 0 else abox[1]) + ny * (gap + clen)
                cx = ax
                rot = 270 if (ny > 0) == (pads[known_pin][0] < pads[n2 if known_pin == n1 else n1][0]) else 90
            self.pos[ref] = at(cx, cy, rot, self.host_side(aref))
            self._kid(ref)
            self.want[ref] = (nx, ny)
            self.group[ref] = self.group.get(aref)
            return True
        return False

    def place_other(self, ref):
        """Anything else: beside the placed part it shares most nets with."""
        count = collections.Counter()
        for num in self.fp(ref)["pads"]:
            net = self.pin_net.get((ref, num))
            if not net or is_rail(net):
                continue
            for oref, _ in self.nets[net]:
                if oref != ref and oref in self.pos:
                    count[oref] += 1
        if not count:
            return False
        host = count.most_common(1)[0][0]
        hb = self.bbox(host)
        court = self.fp(ref)["court"]
        self.pos[ref] = at(hb[2] + GAP + (court[2] - court[0]) / 2, (hb[1] + hb[3]) / 2, 0, self.host_side(host))
        self._kid(ref)
        self.want[ref] = (1.0, 0.0)
        self.group[ref] = self.group.get(host)
        return True

    def rail_caps(self):
        """Parts between two rails (a decoupling capacitor, a bulk capacitor): at the rail pad of the
        chip the schematic drew them beside, one per pad in the schematic's left-to-right order."""
        groups = collections.defaultdict(list)
        for ref in sorted(self.comps, key=refkey):
            if ref in self.pos:
                continue
            pads = self.fp(ref)["pads"]
            if len(pads) != 2:
                continue
            nums = sorted(pads, key=lambda n: (len(n), n))
            nets = [self.pin_net.get((ref, n)) for n in nums]
            if not all(nets) or not all(is_rail(n) for n in nets):
                continue
            rail = next((n for n in nets if n != "GND"), None)
            if rail is None or ref not in self.sch:
                continue
            sheet, sx, sy = self.sch[ref]
            best = None
            for oref, opin in self.nets[rail]:
                if oref == ref or oref not in self.pos or len(self.fp(oref)["pads"]) <= 2 or oref not in self.sch:
                    continue
                osheet, ox, oy = self.sch[oref]
                if osheet != sheet:
                    continue
                d = math.hypot(ox - sx, oy - sy)
                if best is None or d < best[0]:
                    best = (d, oref)
            if best is None:                       # no chip on this sheet: the nearest hand-placed part on the rail
                for oref, opin in self.nets[rail]:
                    if oref == ref or oref not in ANCHORS or oref not in self.sch:
                        continue
                    osheet, ox, oy = self.sch[oref]
                    d = math.hypot(ox - sx, oy - sy) + (0.0 if osheet == sheet else 1000.0)
                    if best is None or d < best[0]:
                        best = (d, oref)
            if best is None:
                continue
            groups[(best[1], rail)].append((sx, ref, nums, nets))
        for (owner, rail), caps in groups.items():
            pads = sorted([(self.pad_xy(owner, n)[0], n) for n in self.fp(owner)["pads"] if self.pin_net.get((owner, n)) == rail])
            caps.sort()
            for k, (sx, ref, nums, nets) in enumerate(caps):
                px, pnum = pads[k % len(pads)]
                sig_pin = nums[0] if nets[0] == rail else nums[1]
                self.place_shunt(ref, sig_pin, owner, pnum)

    def place_shunt(self, ref, sig_pin, aref, apin):
        pads = self.fp(ref)["pads"]
        nums = sorted(pads, key=lambda n: (len(n), n))
        other = nums[1] if sig_pin == nums[0] else nums[0]
        court = self.fp(ref)["court"]
        clen = (court[2] - court[0]) / 2
        ax, ay = self.pad_xy(aref, apin)
        nx, ny = self.side_normal(aref, apin)
        abox = self.bbox(aref)
        gap = GAP + self.escape(aref)
        if nx:
            cx = (abox[2] if nx > 0 else abox[0]) + nx * (gap + clen)
            cy = ay
            rot = 0 if (nx > 0) == (pads[sig_pin][0] < pads[other][0]) else 180
        else:
            cy = (abox[3] if ny > 0 else abox[1]) + ny * (gap + clen)
            cx = ax
            rot = 270 if (ny > 0) == (pads[sig_pin][0] < pads[other][0]) else 90
        self.pos[ref] = at(cx, cy, rot, self.host_side(aref))      # on its chip's side
        self._kid(ref)
        self.want[ref] = (nx, ny)
        self.group[ref] = self.group.get(aref)

    def stagger(self, ref, chip, pin):
        """A second series part straight out of the pin beside one that has one already (the I and Q
        pairs' resistors, the LO blocks): 2.2 mm further out and 0.7 mm to the side, away from the
        first, so neither line runs through the other's part (Response 9)."""
        used = self.__dict__.setdefault("pin_series", {})
        px, py = self.pad_xy(chip, pin)
        nx, ny = self.side_normal(chip, pin)
        for (c, q), (qx, qy, qref) in list(used.items()):
            if c != chip or math.hypot(qx - px, qy - py) > 0.6:
                continue
            L = math.hypot(px - qx, py - qy) or 1.0
            ux, uy = (px - qx) / L, (py - qy) / L                  # along the row, away from the first pin
            x, y, rot, side = self.pos[ref]
            self.pos[ref] = at(x + nx * 2.2 + ux * 0.7, y + ny * 2.2 + uy * 0.7, rot, side)
            break
        used[(chip, pin)] = (px, py, ref)

    def escape(self, ref):
        """Room left between a fine-pitch chip's courtyard and the parts at its pins, so a 0.15 mm
        track can leave the pin beside a part (CLAUDE_PCB.md section 5: a capacitor straight in
        front of a signal pin blocks it and both neighbours)."""
        return FAN_BAND if len(self.fp(ref)["pads"]) >= 16 else 0.0

    def bands(self):
        """The fan-out band round every fine-pitch chip (courtyard grown by FAN_BAND): no part
        may stand in it (gen/routes.fan puts the pins' vias there; a capacitor straight in front
        of a signal pin blocks it and both neighbours)."""
        if not hasattr(self, "_bands"):
            self._bands = []
            for ref in self.pos:
                if ref in ANCHORS and len(self.fp(ref)["pads"]) >= 16 and ref[0] == "U":
                    x0, y0, x1, y1 = self.bbox(ref)
                    self._bands.append((ref, (x0 - FAN_BAND, y0 - FAN_BAND, x1 + FAN_BAND, y1 + FAN_BAND)))
        return self._bands

    def auto(self):
        self.chains()
        self.clock_parts()
        self.ff_legs()
        self.bank_support()
        self.revb_parts()
        ecp5_rf_parts(self)
        import place_rf                          # (the layout rework agent's RF fork, 2026-11-26: telemetry, P26, test
        place_rf.rework(self)                    # pads, shunts, U105's shadow; gen/place_rf.py)
        if hasattr(_PD, "hand_place"):          # DroneChirp-ECP5: the digital region's parts by hand (gen/place_digital.py)
            _PD.hand_place(self)
        self.rail_caps()
        todo = [r for r in sorted(self.comps, key=refkey) if r not in self.pos]
        for _ in range(8):
            left = []
            for ref in todo:
                pads = self.fp(ref)["pads"]
                ok = self.place_two_terminal(ref) if len(pads) == 2 else self.place_other(ref)
                if not ok:
                    left.append(ref)
            if not left or len(left) == len(todo):
                todo = left
                break
            todo = left
        for ref in todo:                           # nowhere to hang it: park it, and say so
            self.report.append("%s (%s) has no placed neighbour: parked" % (ref, self.comps[ref]["value"]))
            self.pos[ref] = at(100.0 + 3.0 * (len(self.report) % 5), 82.0, 0)
            self.want[ref] = (0.0, 1.0)

    # ---- pushing apart ---------------------------------------------------------------------
    def fixed(self, ref):
        return ref in ANCHORS or ref in self.chain_parts

    def blocked(self, ref, pos):
        """Why a part at `pos` cannot be there: another courtyard, the edge, the socket's pads."""
        b = bbox_of(self.fp(ref)["court"], pos)
        side = pos[3]
        W, H = BOARD["w"], BOARD["h"]
        if not ("SMA" in self.comps[ref]["fp"] or "USB" in self.comps[ref]["fp"]):
            if b[0] < EDGE_KEEP or b[1] < O.DIG_Y0 + EDGE_KEEP or b[2] > W - EDGE_KEEP or b[3] > H - EDGE_KEEP:
                return "edge"
        for kb in KEEPOUTS:
            if ref not in ANCHORS and hit(b, kb, 0.0):
                return "keep-out"
        for kb in MARK_KEEP:
            if hit(b, kb, 0.0):
                return "a fiducial or the layer marks"
        if ref not in ANCHORS and ref not in self.chain_parts:
            for kb in getattr(self, "planned_keep", ()):      # gen/revb_plan's copper: its vias (both sides), its tracks
                if side in kb[4] and hit(b, kb[:4], 0.0):
                    return "planned copper"
        if side == "F" and ref not in ANCHORS:
            for owner, strip in self.strips:
                if owner != ref and hit(b, strip, 0.0):
                    return owner + " label"
        if side == "F" and ref not in ANCHORS and ref not in self.on_line and ref not in self.chain_parts:
            for cref, band in self.bands():
                if hit(b, band, 0.0):
                    return cref + " fan band"
            if True:
                for c in CORRIDORS:
                    if hit(b, c, 0.0):
                        return "RF corridor"
        for oref, opos in self.pos.items():
            if oref == ref:
                continue
            if ref in self.tight and oref in self.tight:
                continue                               # the stub section: placed together, by design
            if opos[3] != side and not (self.fp(oref)["tht"] or self.fp(ref)["tht"]):
                continue
            gap = SNUG if (ref in self.snug or oref in self.snug) else GAP
            if ref in self.loose and oref in self.loose:
                gap = LOOSE_GAP
            if hit(b, self.bbox(oref), gap):
                return oref
            # a vendored courtyard can be smaller than its pads (the SMA's legs): test the pads too
            if self.fp(oref)["tht"]:
                for num, (px, py, w, h) in self.fp(oref)["pads"].items():
                    x, y = place_pt((px, py), opos)
                    r = max(w, h) / 2
                    if hit(b, (x - r, y - r, x + r, y + r), 0.2):
                        return oref + " pad " + num
        return None

    def resolve(self, passes=40):
        movable = [r for r in self.pos if not self.fixed(r)]
        for _ in range(passes):
            moved = 0
            for ref in movable:
                why = self.blocked(ref, self.pos[ref])
                if why is None:
                    continue
                x, y, rot, side = self.pos[ref]
                nx, ny = self.want.get(ref, (0.0, 1.0))
                found = None
                # straight outward first (two parts at adjacent pins then stagger along their axes,
                # which keeps a planned line straight: Response 9), then sideways, then a spiral
                for d in [k * 0.25 for k in range(1, 13)]:
                    if self.blocked(ref, (x + nx * d, y + ny * d, rot, side)) is None:
                        found = (x + nx * d, y + ny * d)
                        break
                    if ref in self.on_line and self.blocked(ref, (x - nx * d, y - ny * d, rot, side)) is None:
                        found = (x - nx * d, y - ny * d)
                        break
                if ref in self.on_line and found is None:
                    continue                       # never sideways off an RF line: reported below
                for d in ([] if found else [k * 0.25 for k in range(1, 40)]):
                    cands = [(x + nx * d, y + ny * d), (x + ny * d, y - nx * d), (x - ny * d, y + nx * d),
                             (x + nx * d + ny * d, y + ny * d - nx * d), (x + nx * d - ny * d, y + ny * d + nx * d)]
                    for cx, cy in cands:
                        if self.blocked(ref, (cx, cy, rot, side)) is None:
                            found = (cx, cy)
                            break
                    if found:
                        break
                if found is None:
                    for d in [k * 0.5 for k in range(1, 30)]:
                        for ang in range(0, 360, 30):
                            cx, cy = x + d * math.cos(math.radians(ang)), y + d * math.sin(math.radians(ang))
                            if self.blocked(ref, (cx, cy, rot, side)) is None:
                                found = (cx, cy)
                                break
                        if found:
                            break
                if found:
                    self.pos[ref] = at(found[0], found[1], rot, side)
                    moved += 1
            if not moved:
                break
        bad = []
        for ref in self.pos:
            why = self.blocked(ref, self.pos[ref])
            if why:
                bad.append((ref, why))
        return bad

    # ---- checks -------------------------------------------------------------------------

# ----------------------------------------------------------------------------------------------
# the RF lines
# ----------------------------------------------------------------------------------------------
THROUGH = {"PE43711": ("5", "14")}          # multi-pin parts a line passes through: (in, out)
# rev B: the rows' integrated parts, by their value (gen/parts.py; docs/research/REVB_PARTS.md): the two-port filters'
# IN 1 and OUT 2 (their ground pads all 3); the B8666's ANT 1 and CELL 9 (on one edge, 0.65 mm apart: it stands beside
# the line, the line broken between them)
import bank as _BK                                   # no imports there: KiCad's Python has no numpy (CLAUDE_PCB.md)
THROUGH.update(_BK.INLINE_PARTS)
INLINE = set(v for v in THROUGH if v != "PE43711")   # placed on a row's line by their in and out pads
CHAIN_END_Y = O.SMA_SLOT_Y - 0.9             # the last part on a line (its ESD) stands just above the SMA slot
# (output helper, 2026-11-26; S2c, docs/SIMULATION_PLAN.md 5: "R?10, R?12 and D?01 pads within 0.3 mm of the line, each
# on its own short arm") an output shunt's line-side pad edge from the line's centre: the arm copper sim/extract_rf
# measures (pad edge to the line's centre line), which S2c's model took as 0.3 mm
OUT_ARM = 0.28


def _two_pads(P, ref):
    pads = P.fp(ref)["pads"]
    nums = sorted(pads, key=lambda n: (len(n), n))
    return nums[0], nums[1], abs(pads[nums[1]][0] - pads[nums[0]][0]) / 2 or abs(pads[nums[1]][1] - pads[nums[0]][1]) / 2


import bank as BK                                                     # each channel's throws, row offsets, hang rules
ROW_JOG = 1.6                                                         # from a switch's courtyard to its rows' first part


SWITCHES = ("ADRF5040", "PE42540")


def is_switch(P, ref):
    return P.comps[ref]["value"] in SWITCHES


def line_path(P, start, goal, rows=False):
    """The nets and parts from start (ref, pin) to goal (ref, pin): breadth-first over two-pin parts that touch no
    rail, and the parts in THROUGH; an ADRF5040 passes between its common port (3) and its high-band throw (the
    incoming switch's RF4, the outgoing one's RF1), unless `rows` (a band's row: two-pin parts only).
    Returns [(ref, pin_in, pin_out)]."""
    n0, n1 = P.pin_net[start], P.pin_net[goal]
    edges = collections.defaultdict(list)
    for ref, c in P.comps.items():
        pads = P.fp(ref)["pads"]
        if is_switch(P, ref):
            if rows:
                continue
            hb1, hb2, _ = BK.CHANNELS["A" if ref[1] == "2" else "B"][BK.ORDER[0]]
            t = hb1 if ref.endswith("06") else hb2
            pairs = [(BK.SW_RFC, t), (t, BK.SW_RFC)]
        elif c["value"] in THROUGH:
            a, b = THROUGH[c["value"]]
            pairs = [(a, b)]
        elif len(pads) == 2:
            a, b, _ = _two_pads(P, ref)
            pairs = [(a, b), (b, a)]
        else:
            continue
        for a, b in pairs:
            na, nb = P.pin_net.get((ref, a)), P.pin_net.get((ref, b))
            if na and nb and not is_rail(na) and not is_rail(nb):
                edges[na].append((nb, ref, a, b))
    prev = {n0: None}
    q = collections.deque([n0])
    while q:
        n = q.popleft()
        if n == n1:
            break
        for nb, ref, a, b in edges[n]:
            if nb not in prev:
                prev[nb] = (n, ref, a, b)
                q.append(nb)
    if n1 not in prev:
        raise SystemExit("no path from %s to %s" % (start, goal))
    out, n = [], n1
    while prev[n]:
        pn, ref, a, b = prev[n]
        out.append((ref, a, b))
        n = pn
    return out[::-1]


def _court_half(P, ref):
    """Half the courtyard along the part's own pad axis and across it (unturned)."""
    c = P.fp(ref)["court"]
    return (c[2] - c[0]) / 2, (c[3] - c[1]) / 2


def chains(self):
    """Each channel's line, balun to jack, straight down its switch column x = LINE_X: see the module's docstring.  The
    filter bank: the incoming ADRF5040 (RFC up) under the balun, the four bands' rows beside the column (ROW_DX), the
    outgoing ADRF5040 (RFC down) under the longest row, then the stubs, detector tap, attenuator, pad, ESD, jack.  Parts
    are spaced by their courtyards and GAP; a shunt's courtyard starts `stand_off` from its row's centre."""
    self.chain_parts = set()
    for ch, h in (("A", 2), ("B", 3)):
        x = LINE_X[ch]
        inward = +1.0 if ch == "A" else -1.0
        stand_off = 1.0                        # a shunt's courtyard starts this far from the line's centre
        all_out = False                        # a bank row: every part hanging off it goes outward, away from the column
        side_free = {+1: 0.0, -1: 0.0}         # on a bank row: where each side is free again
        path = line_path(self, ("T%d01" % h, "1"), ("J%d01" % h, "1"))
        on_path = {r for r, a, b in path}
        bx, by = self.pad_xy("T%d01" % h, "1")
        assert abs(bx - x) < 0.02, "balun %s's pin 1 at x %.2f, not on the line %.2f" % ("T%d01" % h, bx, x)
        k_dsa = next(i for i, (r, a, b) in enumerate(path) if self.comps[r]["value"] in THROUGH and self.comps[r]["value"] not in INLINE)
        top, bottom = path[:k_dsa + 1], path[k_dsa + 1:]
        path_nets = [self.pin_net[("T%d01" % h, "1")]] + [self.pin_net[(r, b)] for r, a, b in path]

        def junction(net, y, upward=False, tight=False):
            """Place what hangs on a line net from height y (down, or up when upward): stubs and branches inward,
            shunts to ground outward (on a bank row, everything outward).  Returns the length of line used.
            tight (the output section, after the attenuator): see out_tight()."""
            nonlocal side_free
            used = {+1: 0.0, -1: 0.0}
            sgn = -1.0 if upward else 1.0
            y_in = y
            if all_out and not upward:                 # a bank row: the side it hangs on may still hold the stack above
                y = max(y, side_free[-inward])
            if tight:
                return out_tight(net, y, sgn)
            for ref, pin in sorted(self.nets[net], key=lambda t: t[0]):
                if ref in self.pos or ref in on_path:
                    continue
                pads = self.fp(ref)["pads"]
                if len(pads) == 1:                         # a printed stub: its origin on the line's inward edge
                    pitch = STUB_PITCH                 # sim/em_stubs: 1.19 mm coupled the stubs and lost 12 dB near 5 GHz
                    self.pos[ref] = at(x + inward * RF_W / 2, y + sgn * (used[1] + pitch / 2), 270 if inward > 0 else 90)
                    self.chain_parts.add(ref)
                    used[1] += pitch
                elif len(pads) == 2:
                    a, b, d = _two_pads(self, ref)
                    other = b if pin == a else a
                    onet = self.pin_net.get((ref, other))
                    if any(path_nets[i] == net and path_nets[i + 1] == onet for i in range(len(path_nets) - 1)):
                        continue                         # a trap's capacitor: place_series() puts it beside its inductor
                    k = -1 if (onet == "GND" or all_out) else +1   # shunts outward, branches inward
                    side = inward * k
                    hl, hw = _court_half(self, ref)
                    cx = x + side * (stand_off + hl)
                    sig_left = self.fp(ref)["pads"][pin][0] < self.fp(ref)["pads"][other][0]
                    rot = 0 if (side > 0) == sig_left else 180
                    pitch = 2 * hw + GAP
                    if k > 0 and used[k] == 0.0:
                        used[k] = GAP / 2                # clear of a trap capacitor beside the part above
                    cy = y + sgn * (used[k] + pitch / 2)
                    self.pos[ref] = at(cx, cy, rot)
                    self.want[ref] = (side, 0.0)
                    self.chain_parts.add(ref)
                    used[k] += pitch
                    # a shunt series resonator: its capacitor under its inductor, the same way round (its pad toward the
                    # inductor's far pad), so the pair reaches no further out than the inductor alone
                    # (and a tapped resonator's tank, its L and C both to ground: each under the one before)
                    if onet != "GND":
                        nxt = sorted(r for r, p in self.nets.get(onet, []) if r != ref and r not in self.pos and len(self.fp(r)["pads"]) == 2)
                        if 1 <= len(nxt) <= 2:
                            for c in nxt:
                                c1, c2, _ = _two_pads(self, c)
                                if "GND" not in (self.pin_net.get((c, c1)), self.pin_net.get((c, c2))):
                                    continue
                                chl, chw = _court_half(self, c)
                                cin = c1 if self.pin_net.get((c, c1)) == onet else c2
                                c_left = self.fp(c)["pads"][cin][0] < self.fp(c)["pads"][c2 if cin == c1 else c1][0]
                                ccx = cx + side * (hl - chl)                  # flush with the branch's outer end
                                self.pos[c] = at(ccx, y + sgn * (used[k] + GAP / 2 + chw), 0 if (side < 0) == c_left else 180)
                                self.chain_parts.add(c)
                                used[k] += 2 * chw + GAP
            if all_out and not upward:
                if used[-1] > 0:
                    side_free[-inward] = y + used[-1]
                return max(0.0, y + max(used.values()) - y_in) if max(used.values()) > 0 else 0.0
            return max(used.values())

        def out_tight(net, y, sgn):
            """(output helper, 2026-11-26; S2c's output match, docs/SIMULATION_PLAN.md 5) the output section's two-pad
            parts on `net`, stacked along the line from y one slot at a time (sgn -1: upward):
              - each shunt to ground (the 10 dB pad's R?10 and R?12, the ESD diode D?01) on its own arm: across the
                line, its line-side pad's edge OUT_ARM from the line's centre (gen/routes.out_arms draws the arm).  Two
                on one net (R?12 and D?01) share a slot, one each side: the resistor outward, the diode inward, so
                neither's arm runs through the other's pad;
              - each branch (the unfitted amplifier's DC blocks C?16, C?17) with its line-side pad centred on the
                line (the line runs through it), its body inward (on the attenuator's RF2 node: away from the
                attenuator's control pins), in a slot of its own after the shunts.
            Returns the length of line used."""
            parts = []
            for ref, pin in sorted(self.nets[net], key=lambda t: t[0]):
                if ref in self.pos or ref in on_path or len(self.fp(ref)["pads"]) != 2:
                    continue
                a, b, d = _two_pads(self, ref)
                other = b if pin == a else a
                parts.append((ref, pin, other, d, self.pin_net.get((ref, other))))
            shunts = sorted((t for t in parts if t[4] == "GND"), key=lambda t: (not t[0].startswith("R"), t[0]))
            slots = [shunts[i:i + 2] for i in range(0, len(shunts), 2)] + [[t] for t in parts if t[4] != "GND"]
            run = 0.0
            for slot in slots:
                hw = max(_court_half(self, t[0])[1] for t in slot)
                cy = y + sgn * (run + hw + GAP / 2)
                for k, (ref, pin, other, d, onet) in enumerate(slot):
                    pads = self.fp(ref)["pads"]
                    if onet == "GND":
                        side = -inward if k == 0 else inward
                        cx = x + side * (OUT_ARM + pads[pin][2] / 2 + d)
                    else:
                        side = inward
                        dsa = "U%d04" % h
                        if self.pin_net.get((dsa, "14")) == net and dsa in self.pos:
                            # (gate_final: C216's body under U204's LE pin walled ATTA_LE in) on the attenuator's RF2
                            # node the block lies away from the attenuator's control pins (16-18), as C316 does
                            side = -1.0 if self.pad_xy(dsa, "16")[0] > x else 1.0
                        cx = x + side * d
                    sig_left = pads[pin][0] < pads[other][0]
                    self.pos[ref] = at(cx, cy, 0 if (side > 0) == sig_left else 180)
                    self.want[ref] = (side, 0.0)
                    self.chain_parts.add(ref)
                    self.snug.add(ref)              # the two of a slot sit 0.2 mm apart across the line
                run += 2 * hw + GAP
            return run

        def place_series(ref, a, y, upward=False):
            """A series part with pad `a` toward the source (up), its courtyard starting at y (going down, or
            ending at y going up); returns the far edge of its courtyard."""
            sgn = -1.0 if upward else 1.0
            if is_switch(self, ref):
                # RFC (3) up on the incoming switch (rot 270), down on the outgoing one (rot 90), on the column
                # rev B (PE42540, RFC on the package's bottom edge): turned so RFC faces up on the incoming switch,
                # down on the outgoing one
                pads = self.fp(ref)["pads"]
                rfc = BK.SW_RFC
                want_up = ref.endswith("06")
                rot = next(r for r in (0, 90, 180, 270)
                           if (turn(pads[rfc][0], pads[rfc][1], r)[1] < -0.5) == want_up
                           and abs(turn(pads[rfc][0], pads[rfc][1], r)[1]) > 0.5)
                tx, ty = turn(pads[rfc][0], pads[rfc][1], rot)
                hl = max(_court_half(self, ref))
                cy = y + sgn * (hl + GAP / 2)
                self.pos[ref] = at(x - tx, cy, rot)
                self.chain_parts.add(ref)
                return cy + sgn * (hl + GAP / 2)
            if self.comps[ref]["value"] in INLINE:
                # an integrated filter or notch: turned so its in pad is up and its out pad below it, both on the line
                # (the in pad is the one toward the source: `a` when the walk runs that way)
                pin_in = a
                pin_out = [q for q in THROUGH[self.comps[ref]["value"]] if q != a][0]
                pads = self.fp(ref)["pads"]
                best = None
                for rot in (0, 90, 180, 270):
                    ix, iy = turn(pads[pin_in][0], pads[pin_in][1], rot)
                    ox, oy = turn(pads[pin_out][0], pads[pin_out][1], rot)
                    if oy - iy > 0.1 and (best is None or abs(ox - ix) < best[0]):
                        best = (abs(ox - ix), rot, ix, ox)
                _, rot, ix, ox = best
                xc = x - (ix + ox) / 2
                c = self.fp(ref)["court"]
                ys = [turn(px, py, rot)[1] for px, py in ((c[0], c[1]), (c[2], c[1]), (c[2], c[3]), (c[0], c[3]))]
                top_, bot_ = (min(ys), max(ys)) if sgn > 0 else (-max(ys), -min(ys))
                snug = self.comps[ref]["value"] in getattr(BK, "INLINE_SNUG", ())
                g = (SNUG + 0.01 - GAP / 2) if snug else GAP / 2   # the previous part's end already has GAP / 2
                # two snug parts in a row (chain D-7's two LFCV-1450+; the pod's round seven, ported): the first one's end
                # is already GAP / 2 - SNUG - 0.01 inside its courtyard, so the second one starts GAP / 2 on, SNUG + 0.01 clear
                lead = GAP / 2 if (snug and getattr(self, "_snug_end", None) == y) else g
                cy = y + sgn * (-top_ + lead)
                if snug:
                    self.snug.add(ref)
                self.pos[ref] = at(xc, cy, rot)
                self.chain_parts.add(ref)
                self.on_line.add(ref)
                if self.comps[ref]["value"] == "B8666" and "4" in pads:
                    # its GNSS port's 49.9 ohm termination: at the port's pad, lying away from the line, its ground
                    # end outward (sim/notch_parts/README.md: the extractor's third port terminated)
                    gx, gy = turn(pads["4"][0], pads["4"][1], rot)
                    gx, gy = xc + gx, cy + gy
                    d = 1.0 if gx > x else -1.0
                    for tref, tpin in self.nets.get(self.pin_net.get((ref, "4")), []):
                        if tref == ref or tref in self.pos or len(self.fp(tref)["pads"]) != 2:
                            continue
                        hl, hw = _court_half(self, tref)
                        sig_left = self.fp(tref)["pads"][tpin][0] < self.fp(tref)["pads"][[q for q in self.fp(tref)["pads"] if q != tpin][0]][0]
                        trot = 0 if (d > 0) == sig_left else 180
                        cx_ = [turn(px, py, rot)[0] for px, py in ((c[0], c[1]), (c[2], c[1]), (c[2], c[3]), (c[0], c[3]))]
                        edge = xc + (max(cx_) if d > 0 else min(cx_))
                        self.pos[tref] = at(edge + d * (hl + SNUG), gy, trot)     # just past the extractor's courtyard
                        self.chain_parts.add(tref)
                        self.snug.add(tref)
                end = cy + sgn * (bot_ + g)
                self._snug_end = end if snug else None
                return end
            if self.comps[ref]["value"] in THROUGH:
                hl = max(_court_half(self, ref))
                cy = y + sgn * (hl + GAP / 2)
                self.pos[ref] = at(x + 0.75, cy, 270)      # RF1 (5) up, RF2 (14) down, both 0.75 left of centre
                self.chain_parts.add(ref)
                return cy + sgn * (hl + GAP / 2)
            p1, p2, d = _two_pads(self, ref)
            rot = 270 if a == p1 else 90                   # at 270 pad "1" (local -x) is up
            hl, hw = _court_half(self, ref)
            cy = y + sgn * (hl + GAP / 2)
            self.pos[ref] = at(x, cy, rot)
            self.chain_parts.add(ref)
            self.on_line.add(ref)
            na, nb = self.pin_net[(ref, a)], self.pin_net[(ref, p2 if a == p1 else p1)]
            for oref in sorted(set(r for r, _ in self.nets[na]) & set(r for r, _ in self.nets[nb])):
                if oref == ref or oref in self.pos or len(self.fp(oref)["pads"]) != 2:
                    continue                               # a trap: its capacitor beside it (outward on a bank row)
                q1, q2, _ = _two_pads(self, oref)
                orot = 270 if self.pin_net[(oref, q1)] == na else 90
                tside = -inward if all_out else inward
                self.pos[oref] = at(x + tside * (hw + GAP + _court_half(self, oref)[1]), cy, orot)
                self.chain_parts.add(oref)
            return cy + sgn * (hl + GAP / 2)

        def row_arms(net):
            """What hangs on a row's node, as arms: ("P", [part]) a part to ground; ("PS", [L, C]) a series
            resonator to ground; ("PCT", [Cc, t1, t2]) a coupling capacitor into a tank of two parts to ground.  A
            trap's capacitor (both pads on consecutive row nets) is the series part's, not an arm."""
            arms = []
            for ref, pin in sorted(self.nets[net], key=lambda t: t[0]):
                if ref in self.pos or ref in on_path or len(self.fp(ref)["pads"]) != 2:
                    continue
                a, b, _ = _two_pads(self, ref)
                other = b if pin == a else a
                onet = self.pin_net.get((ref, other))
                if any(path_nets[i] == net and path_nets[i + 1] == onet for i in range(len(path_nets) - 1)):
                    continue
                if onet == "GND":
                    arms.append(("P", [(ref, pin)]))
                    continue
                nxt = sorted((r, p) for r, p in self.nets[onet] if r != ref and r not in self.pos)
                for r, p in nxt:
                    q1, q2, _ = _two_pads(self, r)
                    far = q2 if p == q1 else q1
                    assert self.pin_net.get((r, far)) == "GND", "%s: arm part %s does not end on ground" % (net, r)
                if len(nxt) == 1:
                    arms.append(("PS", [(ref, pin), nxt[0]]))
                elif len(nxt) == 2:
                    nxt.sort(key=lambda t: 0 if t[0].startswith("L") else 1)
                    arms.append(("PCT", [(ref, pin)] + nxt))
                else:
                    raise SystemExit("%s: arm %s has %d parts beyond it" % (net, ref, len(nxt)))
            return arms

        def place_arm(arm, yn, side, so):
            """One arm, perpendicular to the row and centred on its node at yn, on `side`, its courtyard from `so`
            off the row's centre: each part's pad on the net nearer the row toward the row (sim/PATH_MODEL.md)."""
            kind, parts = arm

            def put(ref, pin, xin, yc):
                hl, hw = _court_half(self, ref)
                sig_left = self.fp(ref)["pads"][pin][0] < self.fp(ref)["pads"][[p for p in self.fp(ref)["pads"] if p != pin][0]][0]
                rot = 0 if (side > 0) == sig_left else 180
                self.pos[ref] = at(x + side * (xin + hl), yc, rot)
                self.chain_parts.add(ref)
                self.snug.add(ref)
                return xin + 2 * hl
            (r0, p0) = parts[0]
            xo = put(r0, p0, so, yn)
            if kind == "PS":
                put(parts[1][0], parts[1][1], xo + ARM_GAP, yn)
            elif kind == "PCT":
                hw = max(_court_half(self, r)[1] for r, _ in parts[1:])
                for k, (r, p) in enumerate(parts[1:]):
                    put(r, p, xo + ARM_GAP, yn + (-1 if k == 0 else 1) * (hw + ARM_GAP / 2))
            self.arm_list.append((kind, [r for r, _ in parts], side))

        key_now = [None]

        def compact_row(rp, mode, away, y0):
            """A row whose arms stand at their nodes: the series parts at their courtyards' pitch, each node's arms
            perpendicular beside the gap between two series parts.  split (the high band): every arm away from the
            column, each trap's capacitor beside its inductor toward it.  alt: one arm on alternate sides node by
            node; a node with two (a PS and a PCT) one on each side, the PCT's side alternating."""
            assert not row_arms(path_nets[0]), "a row starting with an arm on the switch's throw"
            yy = y0
            s = away if mode == "split" else -away
            for i, (r, a, b) in enumerate(rp):
                yy = place_series(r, a, yy)
                self.snug.add(r)
                for oref in list(self.pos):
                    if oref not in self.snug and oref in self.chain_parts and self.comps[oref]["value"] not in SWITCHES:
                        if abs(self.pos[oref][1] - self.pos[r][1]) < 0.01 and abs(self.pos[oref][0] - x) < 2.5:
                            self.snug.add(oref)                # the trap's capacitor beside it
                arms = row_arms(path_nets[i + 1])
                if not arms:
                    continue
                nb = rp[i + 1][0] if i + 1 < len(rp) else r        # the last node: the outgoing switch's throw
                so = max(_court_half(self, r)[1], _court_half(self, nb)[1]) + ARM_GAP
                if i + 1 == len(rp):
                    yy += max(_court_half(self, p)[1] for p, _ in arms[0][1]) + ARM_GAP / 2
                if mode in ("split", "in"):
                    side_ = away if mode == "split" else -away
                    if len(arms) == 1:
                        place_arm(arms[0], yy, side_, so)
                        continue
                    # rev B (2026-11-24): a node with two arms (row D's lpg4: a PS and a PCT at each of four nodes) puts
                    # them one below the other on the same side, the PCT first, its Cc's signal pad at the node and the
                    # PS's beside the next series part's node-side pad (the line's copper is the node's there too); the
                    # node is stretched by what that takes.  Placed on top of each other, as before, they overlapped,
                    # and on both sides (rev A's way, "alt") the row would not fit between row C and the centre column.
                    arms.sort(key=lambda t: 0 if t[0] == "PCT" else 1)

                    def reach(arm):
                        kind, parts = arm
                        if kind == "PCT":
                            hw = max(_court_half(self, r)[1] for r, _ in parts[1:])
                            return 2 * hw + ARM_GAP / 2
                        return max(_court_half(self, r)[1] for r, _ in parts)
                    yc = yy
                    for k, arm in enumerate(arms):
                        if k:
                            yc += reach(arms[k - 1]) + reach(arm) + ARM_GAP
                        place_arm(arm, yc, side_, so)
                    yy = max(yy, yc - 0.2 - GAP / 2)
                    continue
                if len(arms) == 1 and BK.SINGLE_IN.get(key_now[0]):
                    place_arm(arms[0], yy, -away, so)          # toward the switch column (gen/bank.SINGLE_IN)
                    continue
                if len(arms) == 1:
                    place_arm(arms[0], yy, s, so)
                else:
                    arms.sort(key=lambda t: 0 if t[0] == "PCT" else 1)
                    place_arm(arms[0], yy, s, so)
                    for arm in arms[1:]:
                        place_arm(arm, yy, -s, so)
                s = -s
            return yy

        past = []                                      # rows that run past the outgoing switch's top (BK.ROW_PAST)

        def bank(sw1, sw2, y0):
            """The four bands' rows from y0 down; returns where the longest ends."""
            nonlocal x, inward, on_path, path_nets, stand_off, all_out, side_free
            save = (x, inward, on_path, path_nets, stand_off, all_out)
            ends = []
            past[:] = []
            for key in BK.ORDER:
                p1, p2, dx = BK.CHANNELS[ch][key]
                rp = line_path(self, (sw1, p1), (sw2, p2), rows=True)
                x = LINE_X[ch] + dx
                away = -1.0 if dx < 0 else 1.0             # the side away from the switch column
                inward = -away                             # junction() hangs parts on -inward
                mode = BK.HANG[key]
                all_out = mode != "split"                  # split: the high band, traps toward the column, shunts away
                stand_off = 0.85                           # the low band's arms: 0.1 mm off its 0603s' courtyards
                on_path = {r for r, a, b in rp}
                path_nets = [self.pin_net[(sw1, p1)]] + [self.pin_net[(r, b)] for r, a, b in rp]
                yy = y0 + BK.ROW_Y0.get(key, 0.0)
                side_free = {+1: yy, -1: yy}
                if mode in ("split", "alt", "in"):
                    all_out = False
                    key_now[0] = key
                    yy = compact_row(rp, mode, away, yy)
                    ends.append(yy - BK.ROW_PAST.get(key, 0.0))
                    self.report.append("channel %s: the %s row ends at y %.1f" % (ch, key, yy))
                    if key in BK.ROW_PAST:
                        past.append((key, None, yy))
                    continue
                before = set(self.pos)
                yy += min(junction(path_nets[0], yy), LB_JUNCTION)
                for i, (r, a, b) in enumerate(rp):
                    yy = place_series(r, a, yy)
                    yy += min(junction(path_nets[i + 1], yy), LB_JUNCTION)
                self.snug |= set(self.pos) - before
                ends.append(max([yy] + (list(side_free.values()) if all_out else [])))
                self.report.append("channel %s: the %s row ends at y %.1f (its hanging parts at %.1f)" % (ch, key, yy, ends[-1]))
            x, inward, on_path, path_nets, stand_off, all_out = save
            return max(ends)

        # top down from under the balun
        y = self.bbox("T%d01" % h)[3] + GAP
        y += junction(path_nets[0], y)
        sw1 = "U%d06" % h
        sw2 = "U%d07" % h
        i = 0
        stub_l = ["L%d%02d" % (h, 92 + j) for j in range(5)]
        while i < len(top):
            r, a, b = top[i]
            if r == stub_l[0] and all(l in self.comps for l in stub_l):
                # the stub section (sim/filters_bank.py): its five 0402 inductors on the line at STUB_PITCH, each stub
                # tapping the node between two of them; their courtyards nearly touch, all one net at each node
                hl0 = _court_half(self, r)[0]
                ys = y + hl0 + GAP / 2
                for j, lref in enumerate(stub_l):
                    k = next(kk for kk, (rr, aa, bb) in enumerate(top) if rr == lref)
                    p1, p2, _ = _two_pads(self, lref)
                    self.pos[lref] = at(x, ys + STUB_PITCH * j, 270 if top[k][1] == p1 else 90)
                    self.chain_parts.add(lref)
                    self.on_line.add(lref)
                    self.tight.add(lref)
                for j in range(4):
                    tl = "TL%d%02d" % (h, j + 1)
                    self.pos[tl] = at(x + inward * RF_W / 2, ys + STUB_PITCH * (j + 0.5), 270 if inward > 0 else 90)
                    self.chain_parts.add(tl)
                    self.tight.add(tl)
                y = ys + STUB_PITCH * 4 + hl0 + GAP / 2
                i = next(kk for kk, (rr, aa, bb) in enumerate(top) if rr == stub_l[-1])
                y += junction(path_nets[i + 1], y)
                i += 1
                continue
            if r == sw1:
                y = place_series(r, a, y)
                y = bank(sw1, sw2, y + ROW_JOG) + ROW_JOG + getattr(BK, "SW2_DROP", 0.0)
                i = next(j for j, (rr, aa, bb) in enumerate(top) if rr == sw2)   # the high band's parts: placed in its row
                continue
            y = place_series(r, a, y)
            y += junction(path_nets[i + 1], y, tight=(i == k_dsa))     # (output helper) the attenuator's RF2 net: C?16
            i += 1
        for key, _, yy in past:
            # its last part's courtyard against the line that turns into its throw (pin y)
            p2 = BK.CHANNELS[ch][key][1]
            ty = self.pad_xy(sw2, p2)[1]
            last = [r for r, _ in self.nets.get(self.pin_net[(sw2, p2)], []) if r != sw2]
            cb = max(self.bbox(r)[3] for r in last) if last else yy
            self.report.append("channel %s: the %s row runs %.1f mm past the outgoing switch's top; its last part's "
                               "courtyard ends %.2f mm above the throw's line (y %.2f)" % (ch, key, yy - self.bbox(sw2)[1], ty - cb, ty))
        self.report.append("channel %s: the attenuator's courtyard ends at y %.1f" % (ch, y))
        det = "U%d03" % h
        taps = [r for r in self.pos if self.comps[r]["value"] == "470" and r.startswith("R%d" % h)]
        if taps and det not in self.pos:
            # below the stubs (the tap shares their junction), clear of the attenuator
            ty = max(self.pos[r][1] for r in self.pos if r.startswith("TL%d" % h))
            self.pos[det] = at(x + inward * 8.0, ty + 2.6, 0 if inward > 0 else 180)
            self.chain_parts.add(det)
        # bottom up from just above the SMA slot: the jack's net first, then each part above it
        yb = CHAIN_END_Y
        nets_b = path_nets[k_dsa + 1:]
        # (output helper, 2026-11-26) the attenuator's output to the jack: every shunt on its own short arm, the DNP
        # blocks' pads on the line (out_tight)
        for j in range(len(bottom) - 1, -1, -1):
            r, a, b = bottom[j]
            yb -= junction(nets_b[j + 1], yb, upward=True, tight=True)
            yb = place_series(r, a, yb, upward=True)
        yb -= junction(nets_b[0], yb, upward=True, tight=True)
        amp = "U%d05" % h
        if amp in self.comps and amp not in self.pos:
            r0 = next((r for r, a, b in bottom if self.comps[r]["value"] in ("0", "0R")), None)
            if r0:
                self.pos[amp] = at(x + inward * 7.5, self.pos[r0][1], 90 if inward > 0 else 270)
                self.chain_parts.add(amp)
        if yb < y:
            self.report.append("channel %s: the line's bottom group (%.1f) runs into its top (%.1f)" % (ch, yb, y))


def _orient(P, ref, toward_net, axis):
    """Rotation of a two-pad part lying along `axis` ("x" or "y") with its pad on `toward_net` at the smaller
    coordinate (left, or up)."""
    a, b, _ = _two_pads(P, ref)
    first = P.pin_net.get((ref, a)) == toward_net          # pad a (local -x) is on the net
    if axis == "x":
        return 0 if first else 180
    return 270 if first else 90                             # at 270 local -x is up


def clock_parts(self):
    """The clock paths' passives by hand (the rules parked the bit clock's blocks 9 mm off its path and the
    flip-flops' clock blocks beside the fanout):
      - the 100 pF blocks between the PLL's RFoutA pins and the fanout's CLK pins, one per leg, in line;
      - each flip-flop's two 100 pF clock blocks at its CLK pins (the legs' DC blocks belong at the receiver);
      - the fanout's 100 ohm pull-downs (each output's DC path) beside the pins they serve, off the pairs' way out."""
    put = {}
    # the bit clock: RFoutAP (U102.23) -> C123 -> CLK (U103.1); RFoutAM (22) -> C124 -> CLK_N (4).  Each block stands
    # upright in the gap between the PLL and the fanout.  DroneChirp-ECP5 (2026-11-25): C123 straight over RFoutAP (its
    # pad 0.15 mm left of the pin's axis, so AM's straight run up beside it clears it) and C124 0.45 mm right of RFoutAM,
    # over the PLL's corner pin.  With U103 2.2 mm lower than the pod's, the pod's places (C123 over the fanout's CLK,
    # C124 over AM, 1.1 mm nearer the PLL here) left RFoutAP no way out: C124's pad over it, AM's run on its right and
    # PLL_CSB's fan-out via on its left (walled in even with nothing else routed).  Each pair line (routes.PAIR_PATHS
    # "CLK +"/"CLK -") now runs the pin's straight 1.4 mm into its block's pad; from the blocks CLK runs left under the
    # fanout's VREF and CLK_N pins and CLK_N right over C123 and down, the two legs within 0.1 mm of each other
    (xa_p, ya), (xa_m, _) = self.pad_xy("U102", "23"), self.pad_xy("U102", "22")
    (xb_p, yb), _ = self.pad_xy("U103", "1"), self.pad_xy("U103", "4")
    ym = (ya + yb) / 2
    put["C123"] = at(xa_p - 0.15, ym, _orient(self, "C123", self.pin_net[("U103", "1")], "y"))
    put["C124"] = at(xa_m + 0.45, ym, _orient(self, "C124", self.pin_net[("U103", "4")], "y"))
    # the reference into the PLL: OUT1+ (U101.11) -> C105 -> OSCinP (U102.8); OUT1- (10) -> C106 -> OSCinM (9), the
    # same way in the gap below the PLL
    (xo_p, yo), (xo_m, _) = self.pad_xy("U101", "11"), self.pad_xy("U101", "10")
    (xi_p, yi), (xi_m, _) = self.pad_xy("U102", "8"), self.pad_xy("U102", "9")
    ym = (yo + yi) / 2
    put["C105"] = at(xi_p - 0.95, ym, _orient(self, "C105", self.pin_net[("U102", "8")], "y"))
    put["C106"] = at(xi_m + 0.25, ym, _orient(self, "C106", self.pin_net[("U102", "9")], "y"))
    # the reference buffer's input: RFoutBP (U102.19) -> C130 -> IN0_P (U104.6); RFoutBM (18) -> C131 -> IN0_N (7):
    # lying between the PLL's right edge and the buffer, staggered; the 49.9 ohm terminations and VAC_REF's 100 nF
    # under the buffer's input pins
    (xr, yr), _ = self.pad_xy("U102", "19"), self.pad_xy("U102", "18")
    (x6, y6), (x7, _), (x8, _) = self.pad_xy("U104", "6"), self.pad_xy("U104", "7"), self.pad_xy("U104", "8")
    xc = xr + 2.4                                  # rev B: hugging the PLL's right edge (the buffer is above, not beside)
    put["C130"] = at(xc, yr - 0.75, _orient(self, "C130", self.pin_net[("U102", "19")], "x"))
    # C131 in line with RFoutBM's pin and 1.4 mm further out than C130 (2026-11-24), not 1.4 mm below it: the line to
    # it had crossed in front of the PLL's SPI pins (16, 17), and SPI_SCK and SPI_MOSI were walled in at the pins in
    # most rev B routes (in the planned build too)
    put["C131"] = at(xc + 1.4, yr + 0.5, _orient(self, "C131", self.pin_net[("U102", "18")], "x"))
    # (the terminations are R119 and R120 since the GNSS sheet's parts were numbered; until 2026-11-24 these lines
    # placed "R113" and "R114", now the fanout's Q2 pull-downs, here, and the terminations went where the rules put them)
    # (2026-11-24: 1.2 mm higher and R120 0.45 mm in, with the buffer 2 mm right: clear of channel B's jogs' keep-out)
    put["R119"] = at(x6 - 1.1, y6 + 2.0, _orient(self, "R119", self.pin_net[("U104", "6")], "y"))
    put["R120"] = at(x8 + 0.55, y6 + 2.0, _orient(self, "R120", self.pin_net[("U104", "7")], "y"))
    put["C132"] = at(x7 - 0.25, y6 + 3.45, _orient(self, "C132", self.pin_net[("U104", "8")], "x"))
    # each flip-flop's clock blocks, horizontal, left of its CLK pins (on its left side at rot 270)
    for ff, cp, cn in (("U201", "C203", "C204"), ("U301", "C303", "C304")):
        (x6, y6), (x7, y7) = self.pad_xy(ff, "6"), self.pad_xy(ff, "7")
        put[cp] = at(x6 - 2.1, y6 - 0.38, _orient(self, cp, self.pin_net[(ff, "6")], "x") + 180)
        put[cn] = at(x7 - 2.1, y7 + 0.38, _orient(self, cn, self.pin_net[(ff, "7")], "x") + 180)
    # the fanout's pull-downs: Q0 / Q0_N leave left (to A, via In2), Q2 / Q2_N up then right (to B), Q1 / Q1_N up
    # then left (the monitor jack, unfitted): each leg's resistor beside its pin on the side away from the pair
    q = {n: self.pad_xy("U103", n) for n in ("15", "14", "12", "11", "10", "9")}
    def pull(pin):
        return next(r for r, p in self.nets[self.pin_net[("U103", pin)]] if self.comps[r]["value"] == "100")
    x15, y15 = q["15"]; x14, y14 = q["14"]
    put[pull("14")] = at(x14 - 1.6, y14 - 1.25, _orient(self, pull("14"), self.pin_net[("U103", "14")], "y") + 180)   # above the pair, its signal pad down
    put[pull("15")] = at(x15 - 1.6, y15 + 1.25, _orient(self, pull("15"), self.pin_net[("U103", "15")], "y"))         # below, signal pad up
    x12, y12 = q["12"]; x11, y11 = q["11"]; x10, y10 = q["10"]; x9, y9 = q["9"]
    put[pull("9")] = at(x9 + 1.25, y9 - 1.6, _orient(self, pull("9"), self.pin_net[("U103", "9")], "x"))               # right of Q2_N
    for ref, pos in put.items():
        self.pos[ref] = pos
        self.chain_parts.add(ref)
    self.snug.update(("C123", "C124"))                   # 0.18 mm apart, side by side (SNUG)
    self.report.append("clock parts placed by hand: " + " ".join(sorted(put, key=refkey)))


def check(self):
    probs = []
    for ref, num, x_want in (("T201", "1", LINE_X["A"]), ("U204", "5", LINE_X["A"]), ("U204", "14", LINE_X["A"]), ("J201", "1", LINE_X["A"]),
                             ("T301", "1", LINE_X["B"]), ("U304", "5", LINE_X["B"]), ("U304", "14", LINE_X["B"]), ("J301", "1", LINE_X["B"])):
        if ref in self.pos:
            xx, yy = self.pad_xy(ref, num)
            if abs(xx - x_want) > 0.05:
                probs.append("%s.%s at x %.2f, wanted %.2f (on the line)" % (ref, num, xx, x_want))
    # the connector against the SYZYGY template (CLAUDE_PCB.md gate 3, the planned side; gen/board.py checks pcbnew's)
    # (DroneChirp-ECP5 has no SYZYGY connector)
    # the flip-flops' Q over the baluns' pin 3, Q-bar over pin 5 (no crossing): x order
    for ff, bal in (("U201", "T201"), ("U301", "T301")):
        q, qb = self.pad_xy(ff, "11")[0], self.pad_xy(ff, "10")[0]
        p3, p5 = self.pad_xy(bal, "3")[0], self.pad_xy(bal, "5")[0]
        if (q > qb) != (p3 > p5):
            probs.append("%s's Q/Q-bar cross on the way to %s's pins 3/5" % (ff, bal))
    return probs


TAP_PIN_RUN = 1.4          # (tap helper, 2026-11-26) the pins' straight run, routes.PIN_RUN: routes.pair_lines_by_plan lays
#                            the leg as its L (pin run, outward, down to the block) through the corner the hook puts there
TAP_W = 0.29               # (tap helper, 2026-11-26) the legs' line (routes.RF_W)
TAP_LOOP_DX = 1.40         # (tap helper, 2026-11-26) each loopback tap 1.40 mm out from the chip's centre line (2.80 mm apart):
#                            its pad, centred on the line, clears U?01.12's P26 via (0.75 mm out, 0.77 mm below the pins) by
#                            0.26 mm (at 1.18 the via was refused in gate tap1)
TAP_VIA_DY = 0.40          # (tap helper, 2026-11-26) the loopback tap's F-B via, its centre this far below the far pad's centre
TAP_CHOKE_DY = 0.14        # (tap helper, 2026-11-26) the corner choke's centre below the line (its courtyard clears U?02's)
# (switch helper, 2026-11-26; P28 option Y) the tap switch U?12 under the balun (ff_legs' switch()):
SW_ROW_DY = 0.75           # the blocks' row below the loopback vias (Q's T pad, east of its via, clears the via's ground via)
SW_GAP = 0.15              # the clearance between the switch's planned lines and pads
SW_W = 0.25                # the T legs and the dummies' ties (the switch's 0.25 mm pins, as the pod's LEG_SW_W)
SW_VDD_W = 0.2             # VCC to its 100 nF; the 100 nF's ground via
SW_SEL_W = 0.15            # SEL's stub


def _plen(pts):
    return sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts, pts[1:]))


def ff_legs(self):
    """(tap helper, 2026-11-26: the coordinator's tap rule, his option (a) and PARITY P27/P28; docs/HANDOFF_ROUTING.md
    10.9t.  Before: build/tap1/placement_before_tap.py.)  Each flip-flop's two outputs into its balun, every tap's
    line-side pad on its line (none on a branch), mirrored about the chip's centre line so the legs' delays match:
      - each pin's straight run (TAP_PIN_RUN), then the line runs OUTWARD under the chip's courtyard and turns down past
        the outer taps to the DC block, which lies across the balun's pin row pointing inward (routes.leg_ties lays it);
      - the loopback tap R?05 / R?06 hangs down INSIDE, 0.65 mm out from the centre line, its pad centred on the line
        nearest the pin; its far pad takes an F-B through via (TAP_VIA_DY below) to its DC block C?08 / C?10 on the
        bottom, so the two loop lines start 1.30 mm apart (P28: a short open stub with the loopback off);
      - the injection tap R?84 / R?85 and (Q only) the 1 k TP R14?1 stand on the chip's side of the outward run, beside
        the chip's courtyard, their line pad's edge on the line (the pod's TAP_PAD style), far ends up;
      - the feed choke L?86 / L?89 at the outer corner, outside, its pad against the corner; the rest of the feed
        (330 nH || 680, 10 uH || 680): Q's on the bottom east by a via at the choke's far pad (the top there is U?02's),
        Q-bar's on top below its choke."""
    put, bottom = [], {}
    self.tap_hook = {}
    net_ = lambda ref, num: self.pin_net.get((ref, num), "")
    last = lambda n: n.split("/")[-1]

    def two(ref, want, side="F"):
        """want: {pad number: (x, y)} -> _put_two by the pads' nets"""
        _put_two(self, ref, {last(net_(ref, n)): xy for n, xy in want.items()}, side)
        put.append(ref)
        pending.discard(ref)
        if side == "B":
            bottom[ref] = True

    def pads2(ref, node):
        """(the pad on `node`, the other pad)"""
        a, b = sorted(self.fp(ref)["pads"], key=lambda n: (len(n), n))[:2]
        return (a, b) if net_(ref, a) == node else (b, a)

    def pitch(ref):
        p = list(self.fp(ref)["pads"].values())
        return abs(p[0][0] - p[1][0]) + abs(p[0][1] - p[1][1]), p[0][2] / 2      # pad to pad, pad half along the axis
    R1 = set()
    for h in (2, 3):
        R1 |= {"R%d05" % h, "R%d06" % h, "C%d08" % h, "C%d10" % h, "C%d09" % h, "C%d11" % h, "R%d84" % h, "R%d85" % h,
               "R14%02d" % (39 + h)} | {"L%d%d" % (h, k) for k in range(86, 92)} | {"R%d%d" % (h, k) for k in (87, 88, 90, 91)}
    pending = set(R1)                                     # placed before (stale) until the hook places them
    boxes = []                                            # the legs' lines: no searched part's courtyard on them
    bboxes = []                                           # (switch helper) the tap switch's planned bottom copper, likewise

    def clear(ref, pos, lines=True):
        b = bbox_of(self.fp(ref)["court"], pos)
        if b[0] < EDGE_KEEP or b[2] > BOARD["w"] - EDGE_KEEP:        # (switch helper) on the board
            return False
        for r, q in self.pos.items():
            # (switch helper) a through-hole part (an MMCX's legs) stands on both sides, as Plan.blocked has it: the
            # Q feed searched round U812 had put L388 over J1405's ground legs on the bottom
            if r != ref and (q[3] == pos[3] or self.fp(r)["tht"]) and r not in pending and hit(b, self.bbox(r), SNUG - 1e-6):
                return False
        if pos[3] == "B":
            return not any(hit(b, x) for x in bboxes)
        return not any(hit(b, x) for x in boxes) if pos[3] == "F" and lines else True

    def switch(h, xc, y1, pr, pc, xsP):
        """(switch helper, 2026-11-26; PARITY P28 option Y; docs/HANDOFF_ROUTING.md 10.9s.  Before:
        build/tap2/placement_before_sw.py.)  The loopback taps' own switch U?12 (HD3SS3212, gen/sch_gnss.py: A from the
        taps' blocks, B on to the loop line, C into the 49.9 ohm dummies) on the bottom under the balun, east of the
        loopback vias, and its parts; returns the planned bottom copper for routes.leg_ties (None without option Y):
          - the two blocks C?08 / C?10 lie in one row SW_ROW_DY below the loopback vias, each node pad under its via and
            its T pad east (Q's block outward, Q-bar's inward: so the balun's pin-4 ground via moves up between the taps'
            far pads, ff_legs' pin4_gnd);
          - the switch turned 270 (mirrored: A0p 0.5 mm west of A0n, which is why sch_gnss wires its channel P/N-swapped,
            as the pod's), its A pins under the row: each T leg drops from its pad to a run SW_GAP below the row and along
            it into its pin; the switch as far west as matches the two legs (A0n / A0p equally far from the two T pads),
            else (a bottom part in the way: lane 1's heater R547) the first place east that clears, and the P leg, then
            the shorter, gets a U east along the row first so the two match;
          - VCC (pin 6) one run lower, east under the row past the P leg to its 100 nF C?37 in the row, whose ground pad
            takes a via; SEL (pin 9) a stub east, the router's from there;
          - C0n / C0p (pins 14 / 15) straight down into the 49.9 ohm dummies R?20 / R?21 lying below the switch, the
            west one pointing west, the east one east (clear of the B pins' way south);
          - the B pins (18 / 19, LOOP?_P / N): gen/revb_plan.mux_lines takes each to a via of its own."""
        g = h + 5
        sw = "U%d12" % g
        if sw not in self.comps:
            return None
        lnet = lambda ref, n: net_(ref, n).split("/")[-1]
        yv = y1 + pr + TAP_VIA_DY
        yr = yv + SW_ROW_DY                                  # the blocks' row
        cP, cN = "C%d08" % h, "C%d10" % h
        ph = self.fp(cP)["pads"]["1"][3] / 2                  # a block's pad, half across the row
        pa = self.fp(cP)["pads"]["1"][2] / 2                  # and along it
        yT = yr + ph + SW_GAP + SW_W / 2                      # the T legs' runs
        yV = yT + SW_W / 2 + SW_GAP + SW_VDD_W / 2            # VCC's run
        cy = yV + SW_VDD_W / 2 + SW_GAP + 1.45                # the switch's top pin row: its pads 0.15 below VCC's run
        xN, xP = xc - TAP_LOOP_DX, xc + TAP_LOOP_DX
        # the blocks: node pad (the tap's far net) under the via, T pad east
        tblk = {}
        for blk, tap, x in ((cN, "R%d06" % h, xN), (cP, "R%d05" % h, xP)):
            tn = {net_(tap, n) for n in self.fp(tap)["pads"]}
            a, b = sorted(self.fp(blk)["pads"], key=lambda n: (len(n), n))[:2]
            nd, tp_ = (a, b) if net_(blk, a) in tn else (b, a)
            two(blk, {nd: (x, yr), tp_: (x + pc, yr)}, "B")
            tblk[blk] = net_(blk, tp_)
        xNT, xPT = xN + pc, xP + pc
        cx = xc + pc + 1.0                                     # A0p, A0n 1.25 / 0.75 west of the centre: legs equal
        while not clear(sw, at(cx, cy, 270, "B")):
            cx += 0.05
            if cx > xc + 8:
                raise SystemExit("placement (switch): no room for %s east of the taps" % sw)
        self.pos[sw] = at(cx, cy, 270, "B")
        put.append(sw)
        bottom[sw] = True
        pin = lambda n: self.pad_xy(sw, n)
        on = lambda net: next(n for n in self.fp(sw)["pads"] if net_(sw, n) == net)
        sN, sP = on(tblk[cN]), on(tblk[cP])
        (aNx, aNy), (aPx, aPy) = pin(sN), pin(sP)
        if not aNx < aPx:
            raise SystemExit("placement (switch): %s.%s (Q-bar's T leg) is east of %s.%s (Q's): the legs would cross; wire "
                             "the switch's channel P/N-swapped (gen/sch_gnss.py)" % (sw, sN, sw, sP))
        legN = [(xNT, yr), (xNT, yT), (aNx, yT), (aNx, aNy)]
        legP = [(xPT, yr), (xPT, yT), (aPx, yT), (aPx, aPy)]
        D = _plen(legN) - _plen(legP)
        if D > 0.01:                                           # the P leg the shorter: a U east along the row first
            legP = [(xPT, yr), (xPT + D / 2, yr), (xPT + D / 2, yT), (aPx, yT), (aPx, aPy)]
        elif D < -0.01:
            raise SystemExit("placement (switch): %s's N T leg is %.2f mm the shorter" % (sw, -D))
        # VCC and its 100 nF in the row, east of Q's block and of the P leg
        c37 = "C%d37" % g
        p6 = pin("6")
        vnet = net_(sw, "6")
        hc37 = _court_half(self, c37)[0]
        xcv = max(p6[0], xP + pc / 2 + _court_half(self, cP)[0] + SNUG + hc37 - pc / 2,
                  max(x for x, _ in legP) + SW_W / 2 + SW_GAP + pa)
        nv, gv_ = pads2(c37, vnet)
        two(c37, {nv: (xcv, yr), gv_: (xcv + pc, yr)}, "B")
        # its ground via above the ground pad, clear of Q's line on the top (its down-run at xsP): inside the hook when
        # the pad is, else outside
        xg = xcv + pc
        clr = TAP_W / 2 + SW_GAP + 0.225 + 0.02
        gvia = (min(xg - 0.54, xsP - clr), yr - 0.976) if xg < xsP else (max(xg + 0.1, xsP + clr), yr - 0.976)
        vdd = [p6, (p6[0], yV), (xcv, yV), (xcv, yr)]
        p9 = pin("9")
        sel = [p9, (cx + 2.95, p9[1])]
        # the dummies under the switch: the west one pointing west, the east one east
        ru = sorted(("R%d20" % g, "R%d21" % g), key=lambda r: pin(on(net_(r, pads2(r, "GND")[1])))[0])
        hr_ = _court_half(self, ru[0])
        prr, _ = pitch(ru[0])
        yR = cy + 1.7 + SNUG + hr_[1]
        dummies = []
        xw = None
        for k, r in enumerate(ru):
            gnd_, nd = pads2(r, "GND")
            px, py = pin(on(net_(r, nd)))
            if k == 0:
                xn = xw = px + 0.06
                two(r, {nd: (xn, yR), gnd_: (xn - prr, yR)}, "B")
            else:
                xn = max(px, xw + 2 * hr_[0] + SNUG - prr)
                two(r, {nd: (xn, yR), gnd_: (xn + prr, yR)}, "B")
            dummies.append((lnet(r, nd), [(px, py), (px, yR)] if abs(xn - px) < 0.2 else
                            [(px, py), (px, py + 0.45), (xn, py + 0.45 + abs(xn - px)), (xn, yR)]))
        tracks = [(tblk[cN].split("/")[-1], 2, legN, SW_W),
                  (tblk[cP].split("/")[-1], 2, legP, SW_W),
                  (vnet.split("/")[-1], 2, vdd, SW_VDD_W),
                  ("GND", 2, [(xcv + pc, yr), gvia], SW_VDD_W),
                  (lnet(sw, "9"), 2, sel, SW_SEL_W)] + \
                 [(n, 2, pts, SW_W) for n, pts in dummies]
        for _, _, pts, w in tracks:
            for (ax_, ay_), (bx_, by_) in zip(pts, pts[1:]):
                e = w / 2 + SW_GAP
                bboxes.append((min(ax_, bx_) - e, min(ay_, by_) - e, max(ax_, bx_) + e, max(ay_, by_) + e))
        e = 0.225 + SW_GAP
        bboxes.append((gvia[0] - e, gvia[1] - e, gvia[0] + e, gvia[1] + e))
        self.report.append("tap switch %s at (%.2f, %.2f): T legs %.2f / %.2f mm (N / P), VCC %.2f mm to %s" % (
            sw, cx, cy, _plen(legN), _plen(legP), _plen(vdd), c37))
        return dict(sw=sw, at=[cx, cy], row=yr, tracks=[[n, L, [list(p) for p in pts], w] for n, L, pts, w in tracks],
                    vias=[["GND", list(gvia)]], legs={"N": _plen(legN), "P": _plen(legP)})

    def snap(ref, node, target, side="F", far_target=None, min_d=0.0, r_max=4.0):
        """the nearest spot (0.05 mm grid, any of four turns) where `ref`'s pad on `node` lands by `target` (and its other
        pad by far_target), its courtyard clear"""
        a, b = pads2(ref, node)
        cands = []
        n = int(r_max / 0.05)
        for rot in (0, 90, 180, 270):
            pa_ = place_pt(self.fp(ref)["pads"][a][:2], (0, 0, rot, side))
            pb_ = place_pt(self.fp(ref)["pads"][b][:2], (0, 0, rot, side))
            for ix in range(-n, n + 1):
                for iy in range(-n, n + 1):
                    ax_, ay_ = target[0] + ix * 0.05, target[1] + iy * 0.05
                    d = math.hypot(ax_ - target[0], ay_ - target[1])
                    if d > r_max or d < min_d:
                        continue
                    cx, cy = ax_ - pa_[0], ay_ - pa_[1]
                    sc = d + (math.hypot(cx + pb_[0] - far_target[0], cy + pb_[1] - far_target[1]) if far_target else 0)
                    cands.append((sc, rot, cx, cy))
        cands.sort()
        best = next(((sc, at(cx, cy, rot, side)) for sc, rot, cx, cy in cands if clear(ref, at(cx, cy, rot, side))), None)
        if best is None:
            raise SystemExit("placement (tap hook): no spot for %s near %s" % (ref, target))
        self.pos[ref] = best[1]
        pending.discard(ref)
        put.append(ref)
        if side == "B":
            bottom[ref] = True
        return best[1]
    for h in (2, 3):
        ff, bal = "U%d01" % h, "T%d01" % h
        xc = self.pos[ff][0]
        yq = self.pad_xy(ff, "11")[1]
        y1 = yq + TAP_PIN_RUN
        yB = self.pad_xy(bal, "3")[1]
        fb = self.bbox(ff)
        hr = _court_half(self, "R%d84" % h)
        pr, ra = pitch("R%d84" % h)
        pl_, la = pitch("L%d86" % h)
        hl = _court_half(self, "L%d86" % h)
        pc, _ = pitch("C%d09" % h)
        d84 = max(fb[2] - xc, xc - fb[0]) + SNUG + hr[1]                  # the injection tap, beside the chip's courtyard
        dtp = d84 + 2 * hr[1] + SNUG                                       # the TP beside it
        ds = dtp + hr[1] + SNUG - (TAP_W / 2 + la + pl_ / 2 - hl[0])      # the corner: the choke's courtyard clears the TP's
        yc = y1 + TAP_CHOKE_DY
        bq = next(r for r, p in self.nets[self.pin_net[(ff, "11")]] if r.startswith("C") and r != ff)
        bn = next(r for r, p in self.nets[self.pin_net[(ff, "10")]] if r.startswith("C") and r != ff)
        swg = switch(h, xc, y1, pr, pc, xc + ds)            # (switch helper) P28 option Y: U?12 and its parts first
        legs = []
        for sgn, pin, blk, tap, lblk, inj, l1, l2, r2, l3, r3 in (
                (+1, "11", bq, "R%d05" % h, "C%d08" % h, "R%d84" % h, "L%d86" % h, "L%d87" % h, "R%d87" % h, "L%d88" % h, "R%d88" % h),
                (-1, "10", bn, "R%d06" % h, "C%d10" % h, "R%d85" % h, "L%d89" % h, "L%d90" % h, "R%d90" % h, "L%d91" % h, "R%d91" % h)):
            node = self.pin_net[(ff, pin)]
            X = lambda d: xc + sgn * d
            xs, xp = X(ds), X(0.25 if pin == "11" else 0.25)
            # the block across the pin row, its node pad at the corner's x, pointing inward
            nb, fb_ = pads2(blk, node)
            two(blk, {nb: (xs, yB), fb_: (xs - sgn * pc, yB)})
            # the loopback tap inside, pad centred on the line; its far pad's via; its block on the bottom under that
            nt, ft = pads2(tap, node)
            xl = X(TAP_LOOP_DX)
            two(tap, {nt: (xl, y1), ft: (xl, y1 + pr)})
            yv = y1 + pr + TAP_VIA_DY
            fnet = net_(tap, ft)
            # the outer taps on the chip's side of the outward run, line pad edge on the line
            yt = y1 - TAP_W / 2 - ra
            ni, fi = pads2(inj, node)
            two(inj, {ni: (X(d84), yt), fi: (X(d84), yt - pr)})
            taps = [(inj, X(d84))]
            if sgn > 0:
                tp = "R14%02d" % (39 + h)
                nT, fT = pads2(tp, node)
                two(tp, {nT: (X(dtp), yt), fT: (X(dtp), yt - pr)})
                taps.append((tp, X(dtp)))
            # the legs' lines as keep-outs for the searched parts' courtyards (0.2 mm either side of the centre line)
            xb2 = self.pad_xy(bal, "3" if sgn > 0 else "5")[0]
            for (ax_, ay_), (bx_, by_) in (((xp, yq), (xp, y1)), ((xp, y1), (xs, y1)), ((xs, y1), (xs, yB)), ((xs, yB), (xb2, yB))):
                boxes.append((min(ax_, bx_) - 0.2, min(ay_, by_) - 0.2, max(ax_, bx_) + 0.2, max(ay_, by_) + 0.2))
            # the loopback block on the bottom, its pad by the via (0.62 mm or more off it)
            n8, f8 = pads2(lblk, fnet)
            if swg is None:                                  # (with option Y switch() laid it in its row)
                snap(lblk, fnet, (xl, yv + 0.62), "B", far_target=(xl, yv + 1.6), r_max=1.5)
            # the feed choke on the down-run's outer side, as high as it clears (Q: the corner, beside U?02)
            nl, fl = pads2(l1, node)
            x2 = xs + sgn * (TAP_W / 2 + la)
            yc = None
            for k in range(0, 40):
                y_ = y1 + TAP_CHOKE_DY + 0.05 * k
                if y_ > yB - 1.2:
                    break
                pos_ = None
                for rot in (0, 180):
                    q_ = at(x2 + sgn * pl_ / 2, y_, rot)
                    if math.hypot(place_pt(self.fp(l1)["pads"][nl][:2], q_)[0] - x2, place_pt(self.fp(l1)["pads"][nl][:2], q_)[1] - y_) < 0.06:
                        pos_ = q_
                if pos_ and clear(l1, pos_, lines=False):
                    yc = y_
                    break
            if yc is None:
                raise SystemExit("placement (tap hook): no spot for %s on its line" % l1)
            two(l1, {nl: (x2, yc), fl: (x2 + sgn * pl_, yc)})
            n1 = net_(l1, fl)
            x1 = x2 + sgn * pl_
            n2a, n2b = pads2(l2, n1)
            n2 = net_(l2, n2b)
            n3a, n3b = pads2(l3, n2)
            if sgn > 0:
                # Q: on the bottom, by a via 0.66 mm past the choke's far pad (the top beside it is U?02's)
                feed_via = (x1 + 0.66, yc)
                side_ = "B"
                q2 = snap(l2, n1, (feed_via[0] - 0.3, feed_via[1] + 0.75), side_, r_max=3.0)
            else:
                feed_via = None
                side_ = "F"
                q2 = snap(l2, n1, (x1 + sgn * 0.15, yc + 1.2), side_, r_max=4.0)      # biased outward: R?90 beside it
            a2 = self.pad_xy(l2, n2a)
            b2 = self.pad_xy(l2, n2b)
            done = False
            if sgn < 0:
                # Q-bar: the 680 ohm parallel to its choke on the line's side, node pads level, if it clears
                xr_ = self.pos[l2][0] - sgn * (_court_half(self, l2)[1] + SNUG + hr[1])
                ra_, rb_ = pads2(r2, n1)
                for rot in (90, 270):
                    q_ = at(xr_, a2[1] + pr / 2, rot)
                    pa_ = place_pt(self.fp(r2)["pads"][ra_][:2], q_)
                    if abs(pa_[1] - a2[1]) < 0.06 and clear(r2, q_):
                        self.pos[r2] = q_
                        pending.discard(r2)
                        put.append(r2)
                        done = True
                        break
            if not done:
                snap(r2, n1, a2, side_, far_target=b2, r_max=3.0)
            snap(l3, n2, (b2[0], b2[1] + 1.0), side_, r_max=4.0)
            a3, b3 = self.pad_xy(l3, n3a), self.pad_xy(l3, n3b)
            snap(r3, n2, a3, side_, far_target=b3, r_max=3.0)
            ar = self.pad_xy(r3, pads2(r3, n2)[0])
            if swg is not None and sgn > 0 and math.hypot(ar[0] - a3[0], ar[1] - a3[1]) > 1.6:
                # (switch helper) beside the tap switch there may be no room for the last stage side by side (lane 0:
                # R288 went below L288, its node pad cut off by L288's rail pad): then R?88 first, its node pad by the
                # stage's node, and L?88's node pad by R?88's, its rail end away (each rail pad takes its own rail via)
                for r_ in (l3, r3):
                    pending.add(r_)
                # the stage's lower node pad; R?88 lying under it, node pad straight below, rail end east (away from
                # the switch); L?88 standing under R?88, node end up
                an = max((self.pad_xy(l2, n2b), self.pad_xy(r2, pads2(r2, n2)[0])), key=lambda q: q[1])
                snap(r3, n2, (an[0] + 0.15, an[1] + 1.05), side_, far_target=(an[0] + 1.17, an[1] + 1.05), r_max=4.0)
                ar = self.pad_xy(r3, pads2(r3, n2)[0])
                snap(l3, n2, (ar[0] + 0.6, ar[1] + 1.6), side_, far_target=(ar[0] + 0.6, ar[1] + 3.3), r_max=4.0)
            legs.append(dict(net=node, pin=(xp, yq), corner=(xs, y1), block=(xs, yB), block_far=(xs - sgn * pc, yB),
                             balun=self.pad_xy(bal, "3" if sgn > 0 else "5"), loop=(xl, y1), loop_far=(xl, y1 + pr),
                             loop_via=(xl, yv), loop_gnd=(X(TAP_LOOP_DX + 0.95), yv), loop_blk=(xl, swg["row"] if swg else yv + 0.78),
                             taps=[(r, x, yt) for r, x in taps], choke=(x2, yc), choke_far=(x1, yc), feed_via=feed_via))
        # (switch helper) with option Y the row of blocks lies where the pin-4 via was: it moves up, level with the taps'
        # far pads, midway between them
        self.tap_hook[h] = dict(legs=legs, pin4_gnd=(xc, y1 + pr) if swg else (xc, y1 + pr + TAP_VIA_DY + 0.27))
        if swg:
            self.tap_hook[h]["sw"] = swg
        # the clock blocks at the flip-flop's left side, as before (0.55 mm left and 0.6 mm up)
        for c in ("C%d03" % h, "C%d04" % h):
            x, y, rot, side = self.pos[c]
            self.pos[c] = (x - 0.55, y - 0.6, rot, side)
    for ref in put:
        self.chain_parts.add(ref)
        self.snug.add(ref)
    self.report.append("flip-flop legs placed by hand (tap helper's hook): " + " ".join(sorted(set(put), key=refkey)))


def bank_support(self):
    """Each switch's supply and control parts, on the bottom under its control edge.  Rev B: the PE42540's VDD (27),
    V1 (29), V2 (30) and VSS_EXT (31) are on the package's top edge, opposite RFC, so they face into the bank (the
    incoming switch is turned 180 degrees, the outgoing one not).  They leave by fan-out vias, and their 100 nF and
    100 pF stand on the bottom right under them.  The inverter that feeds the outgoing switch's V1, its decoupling and
    the control lines' pulls sit on the bottom beside that switch's control edge."""
    put = {}
    for h, ch in ((2, "A"), (3, "B")):
        sw1, sw2 = "U%d06" % h, "U%d07" % h
        x1 = sum(self.pad_xy(sw1, p)[0] for p in ("27", "31")) / 2
        y1 = self.pad_xy(sw1, "27")[1]
        for k, ref in enumerate(("C%d66" % h, "C%d93" % h, "C%d94" % h)):                 # VDD, V1, V2
            put[ref] = at(x1 - 1.0 + k, y1 + 3.6, 90, "B")
        x2 = sum(self.pad_xy(sw2, p)[0] for p in ("27", "31")) / 2
        y2 = self.pad_xy(sw2, "27")[1]
        for k, ref in enumerate(("C%d68" % h, "C%d95" % h)):                               # VDD, V1N
            put[ref] = at(x2 - 0.5 + k, y2 - 3.1, 90, "B")
        # rev B: toward the board's edge, between rows A and B's ends and the switch's jogs (the LFCGs' ground vias
        # are through the board, so nothing on the bottom under the rows C and D's ends)
        e = -1.0 if ch == "A" else 1.0
        put["U%d08" % h] = at(x2 + e * 4.5, y2 - 5.0, 0, "B")
        put["C%d70" % h] = at(x2 + e * 2.0, y2 - 5.0, 90, "B")
        pulls = ("R490", "R491") if ch == "A" else ("R492", "R493")
        put[pulls[0]] = at(x2 + e * 7.0, y2 - 5.0, 90, "B")
        put[pulls[1]] = at(x2 + e * 8.0, y2 - 5.0, 90, "B")
    for ref, pos in put.items():
        if ref not in self.comps:
            continue
        self.pos[ref] = pos
        self.chain_parts.add(ref)
        self.snug.add(ref)
    self.report.append("switch support placed by hand: " + " ".join(sorted((r for r in put if r in self.comps), key=refkey)))


def _put_two(self, ref, pads, side="F"):
    """A two-pad part where gen/revb_plan says its pads go: pads {net (last path component): (x, y)}, on the top or
    (side "B") the bottom.  Refuses if the part's nets are not the plan's (CLAUDE_PCB.md section 5: a hand anchor keyed
    by reference follows the number)."""
    if ref not in self.comps:                        # DroneChirp-ECP5: a pod part this board does not have
        self.report.append("hand plan: %s is not on this board (skipped)" % ref)
        return
    # DroneChirp-ECP5: the plan's net names where this board renamed the net (the samplers' rail, the squarer's input)
    alias = {"+2V5_CML": "+2V5_SMP", "Net-(U101-IN+)": "REF_SQIN", "S_GNSS_EN": "GNSS_EN"}
    # (Layout agent 10, 2026-11-27: the heater pass devices became BSP295 MOSFETs, their base/collector nets gate/drain)
    alias.update({"Net-(Q50%d-B)" % k: "Net-(Q50%d-G)" % k for k in range(1, 5)})
    alias.update({"Net-(Q50%d-C)" % k: "Net-(Q50%d-D)" % k for k in range(1, 5)})
    nets_here = {self.pin_net.get((ref, n), "").split("/")[-1] for n in self.fp(ref)["pads"]}
    pads = {(alias[k] if k in alias and k not in nets_here and alias[k] in nets_here else k): v for k, v in pads.items()}
    fpp = self.fp(ref)["pads"]
    nums = sorted(fpp, key=lambda n: (len(n), n))
    want = {}
    for n in nums:
        net = self.pin_net.get((ref, n), "").split("/")[-1]
        if net not in pads:
            msg = "placement: %s.%s is on %s; gen/revb_plan.py has %s there" % (ref, n, net, sorted(pads))
            if os.environ.get("PLACE_LENIENT"):          # list every mismatch in one run (DroneChirp-ECP5's port)
                print(msg)
                return
            raise SystemExit(msg)
        want[n] = pads[net]
    cx = sum(p[0] for p in want.values()) / 2
    cy = sum(p[1] for p in want.values()) / 2
    for rot in (0, 90, 180, 270):
        got = {n: place_pt(fpp[n][:2], (cx, cy, rot, side)) for n in nums}
        if all(math.hypot(got[n][0] - want[n][0], got[n][1] - want[n][1]) < 0.06 for n in nums):
            self.pos[ref] = at(cx, cy, rot, side)
            return
    raise SystemExit("placement: no rotation of %s puts its pads where gen/revb_plan.py says" % ref)


# the heater op-amp's sections (TLV9064, gen/sch_heat.UNIT): out, inverting and + pins, outer end inward
OPAMP_SECTIONS = {"A": ("1", "2", "3"), "B": ("7", "6", "5"), "C": ("8", "9", "10"), "D": ("14", "13", "12")}


def opamp_parts(self):
    """The heater op-amp's passives, each section's under its own pins (2026-11-25, with the gate swap; until then a
    row of nine on the south side, where pin 3's + net crossed pins 1 and 2's lines and was unjoined in every route).
    Every section has its + pin innermost, beside the supply pins, and its output outermost, so on the top layer:
      - its 1 nF lies along the row under the output and inverting pins, one pad under each (each line drops straight
        onto its pad; routes.row_pad_vias gives both pads a via on the far side, where the lines leave for the 100 ohm
        and the 1 k, which the placer places);
      - the op-amp's 100 nF stands under its +3V3 pin 4.
    and on the bottom, under the chip, its + group (the 4.7 k to ground under the + pin, the 1 uF beside it, the second
    16.9 k outermost so its other end leads away), reached from the pin by a stub inward and a via under the body
    (routes.plus_vias).  Section C's 1 uF stands one step further north, on the chip's centre line: the heater R532
    lies beside the group.
    Returns the references placed."""
    xo, yo = self.pos["U501"][:2]
    nm = lambda ref, pin: self.pin_net.get((ref, pin), "")
    short = lambda n: n.split("/")[-1]
    on = lambda net: [r for r, _ in self.nets.get(net, []) if r != "U501"]
    put = []
    for sec, (po, pm, pp) in OPAMP_SECTIONS.items():
        (xa, ya), (xm, ym) = self.pad_xy("U501", po), self.pad_xy("U501", pm)
        s = 1.0 if ya > yo else -1.0                       # the row's side: +1 south (pins 1-7), -1 north
        no, nmi, npl = nm("U501", po), nm("U501", pm), nm("U501", pp)
        c1n = [r for r in on(no) if r in on(nmi)][0]
        fpp = self.fp(c1n)["pads"]
        d = math.hypot(*[a - b for a, b in zip(*[fpp[k][:2] for k in sorted(fpp)][:2])])
        k = 1.0 if xa > xm else -1.0
        mx = (xa + xm) / 2 + k * 0.2                       # 0.2 mm outward: clear of the 100 nF under pin 4
        _put_two(self, c1n, {short(no): (mx + k * d / 2, yo + s * 4.65), short(nmi): (mx - k * d / 2, yo + s * 4.65)})
        put.append(c1n)
        # the + group on the bottom
        xp, _ = self.pad_xy("U501", pp)
        out = 1.0 if xp > xo else -1.0                     # outward along the row
        grp = on(npl)
        other = lambda r: [self.pin_net.get((r, q)) for q in self.fp(r)["pads"] if self.pin_net.get((r, q)) != npl][0]
        r47 = [r for r in grp if r[0] == "R" and other(r) == "GND"][0]
        cap = [r for r in grp if r[0] == "C"][0]
        r2 = [r for r in grp if r not in (r47, cap)][0]
        slots = [(r47, xp, 2.9), (cap, xp + out * 1.27, 2.9), (r2, xp + out * 2.54, 2.9)]
        if sec == "C":                                     # R532 (a heater, bottom) 0.7 mm east of its 16.9 k
            # its 1 uF one step further north, on the chip's centre line: between the north row's far vias
            # (row_pad_vias), which go through the board; under one of them it had taken that via's spot
            slots = [(r47, xp, 2.9), (r2, xp + out * 1.27, 2.9), (cap, xo, 5.1)]
        for ref, x, dy in slots:
            fpp = self.fp(ref)["pads"]
            d = math.hypot(*[a - b for a, b in zip(*[fpp[k][:2] for k in sorted(fpp)][:2])])
            _put_two(self, ref, {short(npl): (x, yo + s * (dy - d / 2)), short(other(ref)): (x, yo + s * (dy + d / 2))}, "B")
            put.append(ref)
            self.loose.discard(ref)                        # LOOSE_GAP is for the top rows' lines
        if sec == "D":
            # loop 4's first 1 uF (its node between the two 16.9 k) beside the second 16.9 k, on the bottom, its node pad
            # level with that one's: on top, among the gate U509's fan-out and its line to the first 16.9 k, the planned
            # build found its pad walled in
            n1 = other(r2)
            c1 = [r for r in on(n1) if r[0] == "C" and r != r2][0]
            x2 = xp + out * 2.54
            fpp = self.fp(c1)["pads"]
            d = math.hypot(*[a - b for a, b in zip(*[fpp[k][:2] for k in sorted(fpp)][:2])])
            _put_two(self, c1, {short(n1): (x2 + out * 1.27, yo + s * (2.9 + d / 2)), "GND": (x2 + out * 1.27, yo + s * (2.9 - d / 2))}, "B")
            put.append(c1)
    # the squarer's input parts where rev B's placement had them (2026-11-24): with the op-amp's north row and the east
    # gates in, the placer had moved C101 4 mm from the LTC6957's IN+ pin and R104 among the row's vias, and
    # Net-(U101-IN+) failed in the RF stage of every route started so (2026-11-25)
    _put_two(self, "C101", {"Net-(C101-Pad1)": (44.425, 91.02), "Net-(U101-IN+)": (44.425, 90.06)})
    _put_two(self, "C102", {"Net-(U101-IN-)": (44.825, 93.06), "GND": (44.825, 94.02)})
    _put_two(self, "R103", {"Net-(C101-Pad1)": (44.175, 95.17), "GND": (44.175, 96.19)})
    _put_two(self, "R104", {"+3V3_RF": (45.625, 96.82), "REF_FILTA": (45.625, 95.8)})
    put += ["C101", "C102", "R103", "R104"]
    # loop 1's 100 ohm (section C's output to Q501's base, 30 mm north) just north-east of its section, on its way:
    # left to the placer it went 20 mm north into the clock section and pushed C112, C121, R107 and C828 off their
    # places (2026-11-25)
    _put_two(self, "R504", {short(self.pin_net[("U501", "8")]): (48.5, 87.51), short(self.pin_net[("Q501", "1")]): (48.5, 86.49)})
    put.append("R504")
    # the pMCU's south resistors where rev B's placement had them (2026-11-24): with the op-amp's feedback 1 k moved,
    # the placer had shuffled them, and DET_A and DET_B were walled in at R427 and R428 in every route's first pass
    # (DroneChirp-ECP5: the same six parts are R423-R426, R431, R432 here: the pod's numbers are other parts, R435 on
    # TX_EN's LED; the spots are the pod's, keyed by these parts' own nets)
    _put_two(self, "R423", {"DET_A": (39.5, 120.82), "DET_A_ADC": (39.5, 119.8)})
    _put_two(self, "R424", {"DET_B": (35.0, 121.32), "DET_B_ADC": (35.0, 120.3)})
    _put_two(self, "R425", {"+5V": (38.25, 123.07), "MON_5V": (38.25, 122.05)})
    _put_two(self, "R432", {"MON_2V5_CML": (39.75, 122.05), "GND": (39.75, 123.07)})
    _put_two(self, "R426", {'MON_5V': (42.75, 122.05), 'GND': (42.75, 123.07)})
    _put_two(self, "R431", {'+2V5_CML': (44.0, 122.82), 'MON_2V5_CML': (44.0, 121.8)})
    _put_two(self, "R536", {'+3V3': (47.0, 123.32), 'THERM_N': (47.0, 122.3)})
    _put_two(self, "R506", {'Net-(U501C--)': (45.25, 123.57), 'HEAT1_I': (45.25, 122.55)})
    _put_two(self, "R517", {'Net-(U501A--)': (41.45, 123.02), 'HEAT2_I': (41.45, 122.0)})
    _put_two(self, "R528", {'Net-(U501B--)': (41.95, 120.77), 'HEAT3_I': (41.95, 119.75)})
    _put_two(self, "R542", {'Net-(U501D--)': (33.75, 123.57), 'HEAT4_I': (33.75, 122.55)})
    _put_two(self, "R515", {'Net-(C506-Pad2)': (36.285, 120.227), 'Net-(Q502-B)': (36.285, 121.247)})
    put += ["R423", "R424", "R425", "R432", "R426", "R431", "R536", "R506", "R517", "R528", "R542", "R515"]
    for r in ("R506", "R517", "R528", "R542", "R515"):
        self.loose.discard(r)                          # LOOSE_GAP is for the rows by the chip
    # its 100 nF under the +3V3 pin: C514 (gen/sch_heat.opamp_rest draws it after loops 1-3's nine capacitors and the
    # sensors' C510-C513; the placer had parked it 33 mm away, beside U508's own); _put_two checks its nets
    x4, _ = self.pad_xy("U501", "4")
    fpp = self.fp("C514")["pads"]
    d = math.hypot(*[a - b for a, b in zip(*[fpp[k][:2] for k in sorted(fpp)][:2])])
    _put_two(self, "C514", {"+3V3": (x4, yo + 5.1 - d / 2), "GND": (x4, yo + 5.1 + d / 2)})
    put.append("C514")
    return put


def revb_parts(self):
    """Rev B's GNSS front ends, the samplers' clocks and the fanout's pull-downs by hand (gen/revb_plan.py).  The rules
    had left two chain inductors and the 10 dB pad's series arm outside the cans, a sampler output block inside one,
    and the clock blocks and pull-downs off their paths.  Also the LDO's shunt and capacitors beside it, the reference
    buffer's spare outputs' terminations over their pins, and the keep-outs that hold every other part off the planned
    copper."""
    put = []
    chips = {r: self.pos[r][:2] for r in self.pos if r[:3] in ("FL7", "FL8", "U70", "U80")}
    cu_all = []
    for lane in (0, 1):
        h = 7 + lane
        parts, cu, exit_ = RP.front_end(lane, chips)
        refs = dict(D_IN="D%d01" % h, C_IN="C%d01" % h, R_P1="R%d01" % h, R_P2="R%d02" % h, R_P3="R%d03" % h,
                    C_OUT="C%d02" % h)
        for k in range(4):
            refs.update({"L%d" % k: "L%d0%d" % (h, k + 1), "FB%d" % k: "FB%d0%d" % (h, k + 1),
                         "CB%d" % k: "C%d%d" % (h, 10 + 2 * k), "CA%d" % k: "C%d%d" % (h, 11 + 2 * k)})
        for role, pads in parts.items():
            _put_two(self, refs[role], pads)
            put.append(refs[role])
        cu_all += cu + RP.sampler_d(lane, exit_, self.pad_xy("U%d10" % h, "2"))
    parts, cu = RP.clocks(lambda r, n: self.pad_xy(r, n))
    for ref, pads in parts.items():
        _put_two(self, ref, pads)
        put.append(ref)
    cu_all += cu
    # the LDO's output: its 1 uF at OUT, the 50 mohm telemetry shunt (U411 channel 3) and the rail's 1 uF beside it, all
    # in the corridor (the rules had put them at the cold end, 25 mm away, the rail running there and back)
    _put_two(self, "R901", {"ISNS_GNSS": (42.2, 43.61), "+2V8_GNSS": (42.2, 41.79)})
    _put_two(self, "C902", {"ISNS_GNSS": (40.2, 44.18), "GND": (40.2, 43.22)})
    _put_two(self, "C903", {"+2V8_GNSS": (40.73, 41.3), "GND": (39.77, 41.3)})
    # the reference buffer's unused OUT2 and OUT3: each 100 ohm right over its two pins
    x13, y13 = self.pad_xy("U104", "13")
    x15, _ = self.pad_xy("U104", "15")
    _put_two(self, "R123", {"REFBUF_OUT2_P": (x13 + 0.76, y13 - 1.18), "Net-(U104-OUT2_N)": (x13 - 0.26, y13 - 1.18)})
    # DroneChirp-ECP5: OUT3 is DCU1's REFCLK (AC-coupled, no termination here); R124 is OUT2's 470 ohm test pick-off
    # flip-flop A's loopback blocks at their taps (the series rule put them midway to the mux, 25 mm off): LOOP0_P's
    # above the Q tap, beside the flip-flop's courtyard; LOOP0_N's left of the Q-bar tap, under the clock blocks' lines
    # (each flip-flop: its Q tap's block right of the tap's far end, below R_N's straight exit to its 1 k; its Q-bar
    # tap's block left of that tap, under the clock blocks; the 330 ohm injection taps beside their nodes: the rules had
    # put them 8 mm off, on the far side of the legs)
    for h in (2, 3):
        if h in getattr(self, "tap_hook", {}):          # (tap helper, 2026-11-26) ff_legs' hook placed these four
            continue
        xa, ya = self.pad_xy("R%d05" % h, "1")
        _put_two(self, "C%d08" % h, {"Net-(C%d08-Pad2)" % h: (xa + 1.01, ya + 0.06), "LOOP%d_P" % (h - 2): (xa + 1.97, ya + 0.06)})
        xb_, yb_ = self.pad_xy("R%d06" % h, "1")
        _put_two(self, "C%d10" % h, {"Net-(C%d10-Pad2)" % h: (xb_ - 0.95, yb_ + 0.36), "LOOP%d_N" % (h - 2): (xb_ - 1.91, yb_ + 0.36)})
        fx = self.pos["U%d01" % h][0]
        q, qb = ("FFQ_A", "FFQB_A") if h == 2 else ("FFQ_B", "FFQB_B")
        _put_two(self, "R%d84" % h, {q: (fx + 5.33, ya + 1.41), "INJ%d_P" % (h - 2): (fx + 5.33, ya + 2.43)})
        _put_two(self, "R%d85" % h, {qb: (fx - 5.07, ya + 1.31), "INJ%d_N" % (h - 2): (fx - 5.07, ya + 2.33)})
        put += ["C%d08" % h, "C%d10" % h, "R%d84" % h, "R%d85" % h]
    # the LDO's input capacitor and enable divider at its pins; each mux's decoupling either side of its VCC pin (on
    # top); each sampler's R-bar resistor over its pin 15 (the resolver had pushed all of these 10-25 mm off)
    _put_two(self, "C901", {"+3V3": (37.25, 44.97), "GND": (37.25, 45.93)})
    _put_two(self, "R903", {"GNSS_LDO_EN": (37.25, 47.09), "GND": (37.25, 48.11)})
    _put_two(self, "R902", {"GNSS_LDO_EN": (37.25, 49.29), "S_GNSS_EN": (37.25, 50.31)})
    xv, yv = self.pad_xy("U711", "6")
    _put_two(self, "C732", {"+3V3": (xv - 1.75, yv - 2.57), "GND": (xv - 1.75, yv - 3.53)})
    _put_two(self, "C733", {"+3V3": (xv - 0.75, yv - 1.02), "GND": (xv - 0.75, yv - 1.98)})   # over the two unused pins: A0 (right) and SEL (left) keep their ways up
    for h in (7, 8):
        xr, yr = self.pad_xy("U%d10" % h, "15")
        _put_two(self, "R%d12" % h, {"G%d_RB" % (h - 7): (xr - 0.24, yr - 1.39), "+2V5_CML": (xr - 1.26, yr - 1.39)})
    # each sampler's CML outputs: the 49.9 ohm pull-ups at the pins (Q's above its leg, Q-bar's below), then the 100 nF
    # blocks toward the mux; sampler 1's VT bias over its top pins (the resolver had stacked three of these on one spot)
    for h, (xq, yq), sgn in ((7, self.pad_xy("U710", "11"), 1), (8, self.pad_xy("U810", "11"), 1)):
        l = h - 7
        xr = xq + (1.19 if l == 0 else 1.19 + 0.0)
        _put_two(self, "R%d15" % h, {"G%d_Q" % l: (xr, yq - 0.27), "+2V5_CML": (xr, yq - 1.29)})
        _put_two(self, "R%d16" % h, {"G%d_QB" % l: (xr, yq + 0.77), "+2V5_CML": (xr, yq + 1.79)})
    xq, yq = self.pad_xy("U710", "11")
    _put_two(self, "C730", {"G0_Q": (xq + 2.21, yq + 0.1), "G0_MQ": (xq + 3.17, yq + 0.1)})
    _put_two(self, "C731", {"G0_QB": (xq + 2.21, yq + 1.15), "G0_MQB": (xq + 3.17, yq + 1.15)})
    xq, yq = self.pad_xy("U810", "11")
    _put_two(self, "C830", {"G1_Q": (xq + 2.19, yq - 0.87), "G1_MQ": (xq + 2.19, yq - 1.83)})
    _put_two(self, "C831", {"G1_QB": (xq + 2.19, yq + 1.12), "G1_MQB": (xq + 2.19, yq + 2.08)})
    _put_two(self, "R810", {"G1_VT": (44.0, 56.41), "+2V5_CML": (44.0, 55.39)})
    _put_two(self, "C822", {"G1_VT": (47.42, 55.75), "GND": (48.38, 55.75)})
    _put_two(self, "R811", {"G1_VT": (47.39, 54.5), "GND": (48.41, 54.5)})
    # the P2C clock termination's midpoint bypass beside its resistors (R401, R402, R404: 2026-11-24), not 6 mm off
    # among flip-flop B's taps, where it and INJ1_P's block (C825) shut each other in (every rev B route)
    # (the pod's C401 hand spot is not this board's C401, a +3V3 decoupling capacitor: left to the rules)
    put += opamp_parts(self)
    # the reference buffer's unused IN1 pins' 1 k to ground, underneath its left pins (no room beside them on top); its
    # supply's 100 nF and 1 uF below its lower-left corner (the rules stacked both on one spot in the bank's keep-out)
    self.pos["R121"] = at(47.2, 67.3, 90, "B")
    self.pos["R122"] = at(46.2, 67.3, 90, "B")
    # The buffer's input pair (from C130/C131 at the PLL's edge) reaches pins 6/7 from below-left, above channel B's
    # bank keep-out (y < 71.2): the terminations stand either side of it (R119 left of IN0_P, R120 right of IN0_N), and
    # VAC_REF's 100 nF and VDD's 100 nF and 1 uF go underneath (the first rev B route failed the pair on them).
    x5, y5 = self.pad_xy("U104", "5")
    x6, y6 = self.pad_xy("U104", "6")
    x8, _ = self.pad_xy("U104", "8")
    _put_two(self, "R119", {"Net-(U104-IN0_P)": (x6 - 0.27, y6 + 1.49), "Net-(U104-VAC_REF0)": (x6 - 1.29, y6 + 1.49)})
    # (R120, IN0_N's: right under pins 7 and 8 since 2026-11-25, gen/revb_plan.clocks places it with IN0_N's line)
    self.pos["C132"] = at(x8 + 0.55, y5 - 0.26, 90, "B")
    self.pos["C133"] = at(x5 - 0.05, y5 - 0.26, 90, "B")
    self.pos["C134"] = at(x5 - 1.05, y5 - 0.26, 90, "B")
    _put_two(self, "C111", {"+3V3_PLL": (44.32, 70.4), "GND": (45.28, 70.4)})
    put += ["C133", "C134", "C132", "R119", "R120", "C111"]
    # each flip-flop's VT bias (49.9 ohm up, 150 ohm and 100 nF down) up-left of it, clear of the column its D and D-bar
    # take up to the TX lane (R201 had stood over D-bar's pin: Net-(U201-D_N) failed in every route)
    # and its TX pair's DC blocks at the receiver, upright, straddling D and D-bar 2.05 mm apart as the Q blocks do
    # (the rules had put them halfway along the 30 mm line, at the strip's top edge, where the pair met the cold slot)
    for ff, r1, r2, c, txp, txn in (("U201", "R201", "R202", "C207", "C201", "C202"),
                                    ("U301", "R301", "R302", "C307", "C301", "C302")):
        fx, fy = self.pos[ff][:2]
        net = "Net-(%s-R)" % ff
        _put_two(self, r1, {net: (fx - 2.35, fy - 3.09), "+2V5_CML": (fx - 2.35, fy - 4.11)})
        _put_two(self, r2, {net: (fx - 3.35, fy - 3.09), "GND": (fx - 3.35, fy - 4.11)})
        _put_two(self, c, {net: (fx - 4.35, fy - 3.12), "GND": (fx - 4.35, fy - 4.08)})
        lane = "0" if ff == "U201" else "1"
        _put_two(self, txp, {"Net-(%s-D)" % ff: (fx + 1.03, fy - 3.82), "TX%s_P" % lane: (fx + 1.03, fy - 4.78)})
        _put_two(self, txn, {"Net-(%s-D_N)" % ff: (fx - 1.03, fy - 3.82), "TX%s_N" % lane: (fx - 1.03, fy - 4.78)})
        put += [r1, r2, c, txp, txn]
    # each sampler's injection resistors beside its D (on the D via's line) and D-bar pins
    for h in (7, 8):
        xd, yd = self.pad_xy("U%d10" % h, "2")
        l = h - 7
        # (the clock-skew helper, pl_tap5: lane 1's two 0.05 / 0.09 mm north, RP.D_ROW_NORTH, for R1407 below them)
        n13, n14 = RP.D_ROW_NORTH.get(l, (0.0, 0.0))
        _put_two(self, "R%d13" % h, {"G%d_D" % l: (xd - 1.94, yd - n13), "G%d_INJP" % l: (xd - 2.96, yd - n13)})
        # (DroneChirp-ECP5: 1.0 below D, not 1.2: lane 1's stood 0.05 mm into U1401's courtyard, the second fan-out)
        _put_two(self, "R%d14" % h, {"G%d_DB" % l: (xd - 1.94, yd + 1.0 - n14),
                                     "G%d_INJN" % l: (xd - 2.96, yd + 1.0 - n14)})
        put += ["R%d13" % h, "R%d14" % h]
    # the stub sections' outer fence (gen/routes.stub_section_fence: ground vias 1.0 mm out from the line, on the side
    # away from the stubs): no part on its line (the detectors' 100 pF and a 10 k had blocked four of its vias)
    for h, ch in ((2, "A"), (3, "B")):
        ys = [self.pad_xy("L%d%02d" % (h, 92 + j), p)[1] for j in range(5) for p in ("1", "2")]
        xf = LINE_X[ch] - (1.0 if ch == "A" else -1.0)
        CORRIDORS.append((xf - 0.45, min(ys) - 0.6, xf + 0.45, max(ys) + 0.6))
    put += ["R901", "C902", "C903", "R123", "C901", "R902", "R903", "C732", "C733", "R712", "R812",
            "R715", "R716", "R815", "R816", "C730", "C731", "C830", "C831", "R810", "C822", "R811", "R121", "R122",
            "R539", "C503"]
    for ref in put:
        self.chain_parts.add(ref)
        self.snug.add(ref)
    self.planned_keep = RP.keepouts(None, cu_all)
    # inside the cans only the chains' own parts (the rules had parked a sampler's bias resistor, a mux's decoupling and
    # the LDO's enable divider in them)
    for (_l, _c), (x0, y0, x1, y1) in O.FRAMES.items():
        self.planned_keep.append((x0 + 0.3, y0 + 0.3, x1 - 0.3, y1 - 0.3, "F"))
    self.report.append("rev B strip and clocks placed by hand (gen/revb_plan.py): %d parts, %d keep-outs for planned copper"
                       % (len(put), len(self.planned_keep)))


def ecp5_rf_parts(self):
    """DroneChirp-ECP5's RF-block parts by hand (docs/TELEMETRY.md; the clock stage's reasons at ANCHORS["U1401"]).  Each
    part by where its pads go, as revb_parts does (_put_two checks its nets)."""
    put = []

    def lay(ref, net_a, xy_a, axis, side="F", toward=+1):
        """A two-pad part with its pad on net_a at xy_a and its other pad one pitch along axis ("x" or "y") in the
        direction toward."""
        if ref not in self.comps:
            self.report.append("hand plan: %s is not on this board (skipped)" % ref)
            return
        fpp = self.fp(ref)["pads"]
        a, b = sorted(fpp, key=lambda n: (len(n), n))[:2]
        d = math.hypot(fpp[a][0] - fpp[b][0], fpp[a][1] - fpp[b][1])
        net_b = [self.pin_net.get((ref, n), "").split("/")[-1] for n in (a, b) if self.pin_net.get((ref, n), "").split("/")[-1] != net_a]
        if not net_b:
            raise SystemExit("placement: %s has no pad off %s" % (ref, net_a))
        x, y = xy_a
        xy_b = (x + toward * d, y) if axis == "x" else (x, y + toward * d)
        _put_two(self, ref, {net_a: (x, y), net_b[0]: xy_b}, side)
        put.append(ref)
    # ---- the reference into the delay chip: RFoutB's two 100 nF where the pod's RFoutB blocks hugged the PLL's right
    # edge (C130/C131 there, which now carry the delay chip's output to the LMK1D1204: below)
    (xr, yr), (_, yr_n) = self.pad_xy("U102", "19"), self.pad_xy("U102", "18")
    xc = xr + 2.4
    lay("C150", "RFOUTB_P", (xc - 0.48, yr - 0.75), "x")
    lay("C151", "RFOUTB_N", (xc + 1.4 - 0.48, yr_n + 0.5), "x")
    # (the delay chip's output pair's blocks C130/C131, U1401's input blocks C1405/C1406 and sampler 0's clock blocks
    # C723/C724 are gen/revb_plan.clocks' parts since 2026-11-25, placed with the legs it lays)
    # ---- U103's Q2 pull-downs: (RF corner helper, 2026-11-26) with the rest at the vias below (clock_vias "AT"), beside
    # the moved vias; under the old ones R114's ground pad had taken U103.8's P26 via spot
    # ---- the bottom's parts at the vias gen/revb_plan.clocks lays (2026-11-25): the 100 ohm pull-downs of U103's Q1
    # (CLK_FO2: R115, R116) and of U1401's Q0 and Q2 (CLK_S0: R1405, R1406; CLK_SM: R1409, R1410), each its pad 0.66 mm
    # off its via along a planned stub, and the fanout's VREF capacitor C125 at the VREF via its blocks now need (the
    # rules had put it 8 mm off, under the PLL's corner)
    cv = RP.clock_vias(lambda r, n: self.pad_xy(r, n))
    for ref, (net, _via, pad, axis, toward) in cv["AT"].items():
        lay(ref, net, pad, axis, "B", toward)
    # ---- sampler 1's clock blocks (U1401 Q1, routed)
    x12, y12 = self.pad_xy("U1401", "12")
    lay("C823", "CLK_S1_P", (x12 + 1.16, y12 - 0.1), "x")           # S1: right along y 61.15 / 61.65, then up into U810
    lay("C824", "CLK_S1_N", (x12 + 3.06, y12 + 0.6), "x")
    # (the clock-skew helper, pl_tap5) and their pull-downs R1407 / R1408 on the top at the blocks' driver-side pads
    # (gen/revb_plan.s1_pulldowns lays their stubs and ground vias; they had stood on the bottom 5-8 mm off)
    for ref, pads_ in RP.s1_pulldowns(lambda r, n: self.pad_xy(r, n))[0].items():
        _put_two(self, ref, pads_, "F")
        put.append(ref)
    # ---- the monitor sampler U1403 (on the bottom mid-zone, ANCHORS): its CLK blocks straight out of its CLK pins (west)
    # 1.2 mm apart, P's the lower as CLK's pin is; D-bar's 10 nF below D-bar; Q's and Q-bar's 100 nF blocks to DCU1 (RX2)
    # straight up out of them 1.2 mm apart, each 49.9 ohm pull-up beside its block, outward (the series rule had put the
    # blocks midway to the FPGA, 35 mm off, and the pull-ups with them, on top)
    lay("C1421", "SM_CK", (cv["SM_BLK"], cv["SM_P1y"]), "x", "B", -1)
    lay("C1422", "SM_CKB", (cv["SM_BLK"], cv["SM_N1y"]), "x", "B", -1)
    lay("C1417", "SM_DB", (cv["DB_CAP"][0], cv["DB_CAP"][1] - 0.48), "y", "B")
    for blk, pu, net, k in (("C1423", "R1417", "SM_Q", "Q"), ("C1424", "R1418", "SM_QB", "QB")):
        xb_, yb_ = cv[k + "_BLK"]
        lay(blk, net, (xb_, yb_ + 0.48), "y", "B", -1)
        lay(pu, net, (cv[k + "_PU"][0], yb_ + 0.48), "y", "B", -1)
    # its VT bias (49.9 ohm up, 150 ohm and 100 nF down) and R-bar's 1 k up in the strip east and south-east of it, at its
    # VT and R-bar pins: the rules had stood them on channel B's row D output fence (through vias at x 53.66, which the
    # placer does not see) and on FL3403's courtyard, which counts on both sides
    p13, p15, p1 = self.pad_xy("U1403", "13"), self.pad_xy("U1403", "15"), self.pad_xy("U1403", "1")
    xe = p13[0] + 1.3
    lay("C1420", "SM_VT", (xe, p13[1] + 0.25), "y", "B", -1)
    lay("R1416", "SM_RB", (xe, p15[1] + 0.5), "y", "B")
    lay("R1414", "SM_VT", (xe, p1[1] + 1.33), "y", "B")
    lay("R1415", "SM_VT", (p1[0] + 0.75, p1[1] + 1.33), "y", "B")
    # ---- the 5 GHz monitor output (U103's Q3, gen/revb_plan.clocks lays its start): on P the detector's 100 pF block
    # just past the pull-down and its 220 ohm tap turning down beside it (the 49.9 and the 10 nF hang off its far end, the
    # ADL5904 under them on the bottom); on N the CLK TP's 470 ohm right past N's pull-down
    p7, p6 = self.pad_xy("U103", "7"), self.pad_xy("U103", "6")
    # (tap helper, 2026-11-26: S2d's CLK_MON_P branch, -13.4 dB at 6 GHz as planned) C1433 lies on R117.1's row right
    # past the pull-down, 0.34 mm of track pad to pad (courtyards SNUG), and R1429 stands down from C1433.2 the same way:
    # -24.7 dB to 6 GHz (sim/tap_branches.clkmon_p_tree, l1 = l2 = 0.34); revb_plan.clocks lays both ties
    lay("C1433", "CLK_MON_P", (p7[0] + 3.03, p7[1] - 0.65), "x")
    lay("R1429", "DCLK_AC", (p7[0] + 3.99, p7[1] + 0.27), "y")
    lay("R1440", "CLK_MON_N", (p6[0] + 2.54, p6[1] + 0.55), "y")
    # ---- each post-filter node (the stubs' last inductor to the attenuator's RF1, gen/placement.chains): the
    # detector's tap first, as the pod had it, the monitor's 220 ohm below it on the same side (toward the switch in the
    # middle), the OUT TP's 470 ohm on the outer side (toward its jack on the long edge)
    # (output helper, 2026-11-26, the coordinator's tap rule from the pod's 3D tap model: every tap's line-side pad on
    # its line, the line running into it; never on a branch, never two taps on one arm.  The pod's ATTIN_A taps on a
    # shared 0.4 mm branch put 0.55 pF on the line: 1.06 dB and 16 dB return loss, against 0.3 dB and 25 dB) each tap's
    # POSTF pad centred on the line (gen/routes.rf_lines_by_plan runs the line through it), one tap a row: the OUT TP's
    # 1 k (outward, where it stood), then the detector's 220 ohm and the monitor's 470 ohm (inward); the three rows fit
    # the three slots chains() keeps on this node above the attenuator, clear of the parts the rules stand round them
    for ch, h, tp, mon in (("A", 2, "R1443", "R1411"), ("B", 3, "R1444", "R1412")):
        x = LINE_X[ch]
        k = 1.0 if ch == "A" else -1.0                     # inward
        ya = self.pad_xy("L%d96" % h, "2")[1] + 1.36
        lay(tp, "POSTF_" + ch, (x, ya), "x", "F", -k)
        lay("R%d07" % h, "POSTF_" + ch, (x, ya + 1.24), "x", "F", k)
        lay(mon, "POSTF_" + ch, (x, ya + 2.48), "x", "F", k)
    # the detectors (ADL5904) and the parts round them where the rules had stood them with the taps beside the line
    # (build/pl_out2.json, every gate to gate_out2): with the taps on the line the rules, which follow the taps' far
    # pads, scattered them (U203 2 mm, R293's DECL 4.02 ohm 7 mm from its chip, R1206 12 mm).  All clear of the taps
    # (R1206, USB_CC2's monitor resistor, is left to the rules: anchored here it drew R1202 from the USB-C to the zone)
    for ref, (x_, y_, r_) in (("U203", (22.16, 121.105, 0)), ("C212", (18.07, 120.605, 0)), ("C213", (11.75, 119.44, 90)),
                              ("C215", (12.75, 123.19, 90)), ("C292", (29.2, 125.105, 180)), ("C297", (10.71, 125.855, 180)),
                              ("R293", (16.85, 123.355, 180)), ("R294", (21.41, 116.545, 270)), ("C214", (11.5, 123.19, 90)),
                              ("C1461", (8.28, 125.0525, 270)),
                              ("U303", (71.27, 115.105, 0)), ("C312", (61.43, 120.605, 180)), ("C313", (71.5, 123.19, 90)),
                              ("C314", (71.5, 118.69, 90)), ("C315", (70.25, 119.94, 90)), ("C392", (69.81, 122.105, 180)),
                              ("C397", (58.57, 121.855, 180)), ("R393", (60.71, 121.855, 180)), ("R394", (68.02, 116.545, 270)),
                              ("C1462", (71.72, 125.9275, 270))):
        if ref in self.comps and ref not in self.pos:
            self.pos[ref] = at(x_, y_, r_)
            put.append(ref)
    # ---- the monitor switch's ports: each 10 nF C0G block right under its throw, RFC's 10 nF right over it (RFC must sit
    # at 0 V and the sampler's D at its 1.88 V bias, docs/TELEMETRY.md; from there the 50 ohm line runs up to U1403)
    r1, r2, rc = self.pad_xy("U1402", "18"), self.pad_xy("U1402", "7"), self.pad_xy("U1402", "13")
    lay("C1412", "MON_RF1", (r1[0] - 1.02, r1[1]), "x", "F", -1)
    lay("C1413", "MON_RF2", (r2[0] + 1.02, r2[1]), "x")
    lay("C1416", "MON_RFC", (rc[0], rc[1] - 1.02), "y", "F", -1)
    xv, yv = self.pad_xy("U1402", "29")
    lay("R1413", "MON_SEL", (xv, yv + 1.02), "y")                 # V1's 10 k down (an unconfigured FPGA: RF2)
    # ---- each flip-flop's Q TP pick-off (470 ohm) at its Q node, lying beside the 330 ohm injection tap's node pad (the
    # node's outer end), its far end outward
    for h in (2, 3):
        if h in getattr(self, "tap_hook", {}):          # (tap helper, 2026-11-26) ff_legs' hook placed it on the Q line
            continue
        xq, yq = self.pad_xy("R%d84" % h, "1")
        lay("R14%02d" % (39 + h), "FFQ_" + ("A" if h == 2 else "B"), (xq + 1.0, yq), "x")
    # ---- the F9P connectors' ESD diodes at their pins (SDA, SCL, TIMEPULSE), each signal pad toward its pin
    for j, side, diodes in (("J901", 1.0, (("2", "D1507"), ("3", "D1508"), ("5", "D901"))),
                            ("J902", -1.0, (("2", "D1509"), ("3", "D1510"), ("5", "D1511")))):
        for pin, d in diodes:
            px, py = self.pad_xy(j, pin)
            lay(d, self.pin_net[(j, pin)].split("/")[-1], (px + side * 1.85, py), "x", "F", side)
    # ---- the delay chip's word from its I2C expander U107 (TCA6416A; 2026-11-25, the coordinator: the word no longer
    # crosses the cold slot): on the bottom west of U105, where the FPGA lines' series rows stood (they had every via
    # spot under the telemetry test pads on top); its decoupling, RESET pull-up and the LEN/SETMIN/SETMAX networks hang
    # off its and U105's pins by the rules (SIDE_HOSTS: on the bottom)
    if "U107" in self.comps:
        self.pos["U107"] = at(30.5, 121.5, float(os.environ.get("DRONECHIRP_U107_ROT", "0")), "B")   # (routing agent: a trial knob)
        put.append("U107")
    o_p, o_n = self.pad_xy("U105", "21"), self.pad_xy("U105", "20")
    # (layout agent 7's swap helper, rp8: U105's Q pair is wired P/N-swapped, Q on DLY_OUT_N) each pull-down at its pin
    q_net = self.pin_net[("U105", "21")].split("/")[-1]
    qb_net = self.pin_net[("U105", "20")].split("/")[-1]
    lay("R152", q_net, (o_p[0] - 1.16, o_p[1]), "x", "B", -1)                  # the outputs' 150 ohm, at the pins
    lay("R153", qb_net, (o_n[0] - 1.16, o_n[1] + 0.6), "x", "B", -1)
    # ---- REF_MON's blocks under the squarer's OUT2 pins (the rules stood them at the FPGA), the F9P PPS buffer's 22 ohm
    # at its output (it had gone to the FPGA's balls)
    lay("C1425", "SQ2_P", (43.1, 85.5), "x", "B")
    lay("C1426", "SQ2_N", (43.1, 86.5), "x", "B")
    lay("R1419", "SQ2_P", (42.1, 85.5), "x", "B", -1)          # OUT2's 150 ohm DC paths beside them (the top round the
    lay("R1421", "SQ2_N", (42.1, 86.5), "x", "B", -1)          # squarer's pins is full: the rules had pushed them 8 mm)
    # the REFCLK TP's 470 ohm at OUT2+, in line with its 100 ohm across the pair (the rules had pushed it 10 mm off)
    x13, y13 = self.pad_xy("U104", "13")
    lay("R124", "REFBUF_OUT2_P", (x13 + 1.78, y13 - 1.18), "x")
    xo, yo = self.pad_xy("U902", "4")
    lay("R906", "F9P_PPS_OUT", (xo, yo + 1.0), "y")
    # ---- the GNSS samplers' input TP pick-offs (470 ohm) at D, above each one's injection 1.8 k; lane 1's 33 pF at its
    # jack (the run to the right edge is 30 mm, the block anywhere on it)
    for h in (7, 8):
        xd, yd = self.pad_xy("U%d10" % h, "2")
        lay("R%d19" % h, "G%d_D" % (h - 7), (xd - 1.94, yd - 1.0), "x", "F", -1)
    xj, yj = self.pad_xy("J802", "1")
    lay("C836", "G1_TP", (xj - 2.92, yj), "x", "F", -1)
    # ---- (the routing agent, 2026-11-25) loop sensor U507's 100 nF at its V+ pin, as C510 stands by U505's: the rules
    # had parked it 9 mm away at (19.5, 105), on channel A's planned ROW_AC_OUT line (a short in the placement gate)
    if "C512" in self.comps and "U507" in self.pos:
        xv, yv = self.pad_xy("U507", "5")
        _put_two(self, "C512", {"+3V3": (xv - 0.33, yv + 2.6), "GND": (xv + 0.63, yv + 2.6)})
        put.append("C512")
    for ref in put:
        self.chain_parts.add(ref)
        self.snug.add(ref)
        self._kid(ref)                                   # a part hung off one placed below goes below too
    self.report.append("DroneChirp-ECP5 RF parts placed by hand: %d" % len(put))


def plan():
    Plan.revb_parts = revb_parts
    Plan.bank_support = bank_support
    Plan.chains = chains
    Plan.clock_parts = clock_parts
    Plan.ff_legs = ff_legs
    Plan.check = check
    P = Plan()
    P.auto()
    bad = P.resolve()
    # (the routing agent, 2026-11-25) TRIG OUT's R1437, as the rules and resolve() leave it at x 66.6: its pad 0.135 mm
    # from channel B's planned D301-A1 line at x 66.0 (the placement gate's one clearance fault); 0.15 mm east, same row
    if "R1437" in P.pos and abs(P.pos["R1437"][0] - 66.6) < 0.05:
        x, y, rot, side = P.pos["R1437"]
        P.pos["R1437"] = at(x + 0.15, y, rot, side)
    import place_rf                              # (the RF fork, 2026-11-26: the fast vias' return vias, now every part stands)
    place_rf.return_vias(P)
    probs = P.check()
    for ref, why in bad:
        P.report.append("%s (%s) still overlaps %s" % (ref, P.comps[ref]["value"], why))
    P.report += probs
    return P


def write(P):
    os.makedirs(os.path.join(ROOT, "build"), exist_ok=True)
    out = {ref: list(P.pos[ref]) for ref in sorted(P.pos, key=refkey)}
    name = os.environ.get("PLACE_OUT", "placement")           # DroneChirp-ECP5: a trial's own output (PLACE_OUT=trial_x)
    json.dump(dict(board=BOARD, place=out, report=P.report, chain_parts=sorted(P.chain_parts, key=refkey),
                   return_vias=getattr(P, "rf_return", []),            # (gen/place_rf.return_vias)
                   p26=getattr(P, "p26_vias", {})),                    # (RF corner helper, 2026-11-26: place_rf.p26's
              #                                                          record, read by gen/revb_plan.p26_copper)
              open(os.path.join(ROOT, "build", name + ".json"), "w"), indent=1)


def draw(P, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle, Circle
    W, H = BOARD["w"], BOARD["h"]
    fig, ax = plt.subplots(figsize=(W / 5.0, (O.L - O.DIG_Y0) / 5.0), dpi=220)
    from matplotlib.patches import Polygon
    ax.add_patch(Polygon(O.OUTLINE, closed=True, fill=False, lw=1.0, color="k"))
    ax.add_patch(Rectangle((0, O.ZONE[2]), W, O.ZONE[3] - O.ZONE[2], color="#fff3e0", lw=0))
    for (x0, y0, x1, y1) in O.SLOTS:
        ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, color="#444444", lw=0))
    for x, y in O.HOLES:
        ax.add_patch(Circle((x, y), 1.6, color="#888888", lw=0))
    for x in LINE_X.values():
        ax.plot([x, x], [BALUN_Y, O.SMA_Y], color="#e67e22", lw=0.6)
    for ref, pos in P.pos.items():
        b = P.bbox(ref)
        big = len(P.fp(ref)["pads"]) > 2 or ref.startswith(("J", "TP", "H", "TL"))
        back = pos[3] == "B"
        col = "#c0392b" if ref in ANCHORS else ("#27ae60" if ref in P.chain_parts else ("#2980b9" if not P.comps[ref]["dnp"] else "#95a5a6"))
        ax.add_patch(Rectangle((b[0], b[1]), b[2] - b[0], b[3] - b[1], fill=big, alpha=0.2 if big else 1.0,
                               lw=0.3, ec=col, fc=col, ls="--" if back else "-"))
        cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
        ax.text(cx, cy, ref, ha="center", va="center", fontsize=2.6 if big else 1.3, color="k")
    ax.set_xlim(-1, W + 1); ax.set_ylim(O.L + 1, O.DIG_Y0 - 1); ax.set_aspect("equal"); ax.axis("off")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fig.savefig(path, bbox_inches="tight", pad_inches=0.05)
    plt.close(fig)


def main():
    P = plan()
    write(P)
    draw(P, os.path.join(ROOT, "build", "view", os.environ.get("PLACE_OUT", "placement") + ".png"))
    for line in P.report:
        print("  " + line)
    print("placement: %d parts placed, %d report lines" % (len(P.pos), len(P.report)))


if __name__ == "__main__":
    main()
