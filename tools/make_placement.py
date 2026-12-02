#!/usr/bin/env python3
"""The board's placement: the tracked base, then every later step, in order (HANDOFF_ROUTING.md 15.3; review B9).

    python3 tools/make_placement.py                 apply every step; write hardware/placement.json
    python3 tools/make_placement.py --check         the same, but only compare with hardware/placement.json (exit 1 if not equal)
    python3 tools/make_placement.py --upto NAME --out FILE     stop after step NAME and write FILE (a trial placement)
    python3 tools/make_placement.py --steps FILE.json --out FILE   the tracked steps, then FILE.json's (a list of steps): a trial
    python3 tools/make_placement.py --spot REF X0 Y0 X1 Y1 [SIDE [ROT]]   clash-free spots for REF in a box, nearest its centre

(Layout agent 11, 2026-12-01.)  hardware/placement_base.json is build/pl_tap19.json, the placement of campaigns la10_k2
and la11_b0 (md5 BASE_MD5).  How it came to be is the record in docs/HANDOFF_ROUTING.md (9 to 17: gen/placement.py's
output, then pl_tap1 to pl_tap19, each made from the one before by a script kept under build/); from here every change
is a step below, so the file in hardware/ can always be made again from tracked files alone.

A step: name, why, and any of
  moves   {ref: ((x, y, rot, side) as it stands, (x, y, rot, side) new)}: refused if the part is not where "as it stands" says
  add     {ref: (x, y, rot, side)}: a part new in the netlist
  drop    [ref, ...]: a part gone from the netlist
  like    {ref: other ref}: a new part's courtyard taken as another part's (until a board holds it)
  courts  {ref: [x0, y0, x1, y1]}: a new part's courtyard about its own centre, unrotated, as its footprint draws it
  recourts {ref: [x0, y0, x1, y1]}: as courts, for a kept part whose package changed (it replaces the dump's courtyard)
  pairs_ok [[ref, other], ...]: clashes this step accepts (other "-" for the edge: an edge-launch jack overhangs it)
  ic_ok   (ref, ...): the ICs, connectors and transistors this step may move (each needs the coordinator's word)
  keys    {key: value}: other records of the placement file to set (the planner's hand records)
Checks: courtyards 0.2 mm apart on a side (through-hole parts count on both), 1 mm from the board's edge, nothing in the
cold slot's band (tools/route_courtyards.py's dump of a current board, build/courtyards.json; without it the check is
skipped and says so).  The real gate is the planned build: gen/board.py --planned, then tools/pcb_check.py --placement.
Placement mm, y grows south (gen/outline.py)."""
import hashlib, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BASE = os.path.join(ROOT, "hardware", "placement_base.json")
BASE_MD5 = "d7a2b598049652036e5d2e6243a0ee03"
OUT = os.path.join(ROOT, "hardware", "placement.json")
CY = os.path.join(ROOT, "build", "courtyards.json")
MARGIN, EDGE, SLOT = 0.2, 1.0, (23.5, 27.5)
X1, Y0, Y1 = 80.0, -80.0, 155.5                       # the outline (gen/outline.py: W, DIG_Y0, L)
# never moved by a step without "frozen_ok": the heaters' anchors and loop sensors (the thermal layout), the shield
# cans, the P28 tap switches and the mux bias parts (planned copper is keyed to them)
FROZEN_PREFIX = ("SH",)
FROZEN = {"R717", "R718", "R817", "R818", "U712", "U812"}

# The freeze (ECP5 layout agent 12, 2026-12-01, netlist rp15; steps rp16_parts and rp17_parts for rp16 / rp17): T1's heater re-rank, the slow ADC group, rp14's and
# rp15's parts, the rules audit's decoupling and SMA spacing, the room for a planned via.  Every later change is a
# further step at the end (docs/HANDOFF_ROUTING.md §19).
STEPS = [{'name': 't1_heaters',
  'why': "thermal agent T1's re-rank for the level path (2026-12-01): six 2512 heater resistors' spots and two "
         "TMP117 loop sensors; group 2's five resistors re-assigned among its five spots for the shortest string; "
         "R505 (heater 1's sense resistor) 3.75 mm west and upright to clear R509's new spot; C510 and C511 follow "
         'their sensors',
  'ic_ok': ['U505', 'U506'],
  'moves': {'R510': [[5.0, 49.0, 0.0, 'B'], [41.5, 45.0, 90.0, 'B']],
            'R509': [[65.0, 49.0, 90.0, 'B'], [64.5, 42.5, 0.0, 'B']],
            'R522': [[40.0, 37.0, 90.0, 'B'], [40.5, 110.5, 0.0, 'B']],
            'R521': [[41.0, 48.0, 90.0, 'B'], [45.0, 134.0, 0.0, 'B']],
            'R520': [[40.5, 110.5, 0.0, 'B'], [53.5, 136.5, 0.0, 'B']],
            'R519': [[45.0, 134.0, 0.0, 'B'], [52.0, 130.0, 90.0, 'B']],
            'R518': [[52.0, 130.0, 90.0, 'B'], [56.5, 130.0, 90.0, 'B']],
            'R547': [[54.5, 56.0, 0.0, 'B'], [38.5, 37.0, 90.0, 'B']],
            'R545': [[10.5, 64.0, 90.0, 'B'], [6.0, 50.0, 0.0, 'B']],
            'U505': [[75.0, 29.0, 0.0, 'F'], [74.0, 33.0, 0.0, 'F']],
            'U506': [[51.0, 127.0, 0.0, 'F'], [58.0, 119.0, 0.0, 'F']],
            'R505': [[63.0, 41.25, 0.0, 'B'], [59.25, 41.25, 270.0, 'B']],
            'C510': [[76.04, 31.598, 0.0, 'F'], [75.04, 35.598, 0.0, 'F']],
            'C511': [[53.54, 127.65, 0.0, 'F'], [58.0, 117.0, 0.0, 'F']]}},
 {'name': 'adc_group',
  'why': "U1407 (ADS7128), the Vtune follower U1406 and their parts from under the fan-outs to the west pocket's B "
         "side beside U203 (review B3; the coordinator's ruling: the ADL5904s stay)",
  'ic_ok': ['U1407', 'U1406'],
  'moves': {'U1407': [[29.0, 63.5, 0.0, 'B'], [19.66, 121.1, 0.0, 'B']],
            'C1443': [[30.23, 59.642, 0.0, 'B'], [20.89, 117.242, 0.0, 'B']],
            'C1442': [[34.2, 58.49, 90.0, 'B'], [24.86, 116.09, 90.0, 'B']],
            'C1444': [[34.4, 60.74, 90.0, 'B'], [25.06, 118.34, 90.0, 'B']],
            'C1441': [[29.729, 67.305, 0.0, 'B'], [20.389, 124.905, 0.0, 'B']],
            'R1434': [[27.445, 67.485, 0.0, 'B'], [18.105, 125.085, 0.0, 'B']],
            'U1406': [[33.25, 64.0, 90.0, 'B'], [24.41, 121.6, 90.0, 'B']],
            'C1439': [[33.507, 66.893, 0.0, 'B'], [24.167, 124.493, 0.0, 'B']],
            'C1440': [[32.95, 61.04, 90.0, 'B'], [23.61, 118.265, 90.0, 'B']],
            'TP1401': [[22.293, 57.75, 0.0, 'B'], [11.453, 111.6, 0.0, 'B']],
            'TP1402': [[24.75, 67.25, 0.0, 'B'], [17.16, 127.35, 0.0, 'B']],
            'TP1403': [[21.75, 68.5, 0.0, 'B'], [9.16, 124.85, 0.0, 'B']]},
  'pairs_ok': [['U1407', 'U1407'],
               ['U1407', 'C1443'],
               ['U1407', 'C1442'],
               ['U1407', 'C1444'],
               ['U1407', 'C1441'],
               ['U1407', 'R1434'],
               ['U1407', 'U1406'],
               ['U1407', 'C1439'],
               ['U1407', 'C1440'],
               ['U1407', 'TP1401'],
               ['U1407', 'TP1402'],
               ['U1407', 'TP1403'],
               ['C1443', 'U1407'],
               ['C1443', 'C1443'],
               ['C1443', 'C1442'],
               ['C1443', 'C1444'],
               ['C1443', 'C1441'],
               ['C1443', 'R1434'],
               ['C1443', 'U1406'],
               ['C1443', 'C1439'],
               ['C1443', 'C1440'],
               ['C1443', 'TP1401'],
               ['C1443', 'TP1402'],
               ['C1443', 'TP1403'],
               ['C1442', 'U1407'],
               ['C1442', 'C1443'],
               ['C1442', 'C1442'],
               ['C1442', 'C1444'],
               ['C1442', 'C1441'],
               ['C1442', 'R1434'],
               ['C1442', 'U1406'],
               ['C1442', 'C1439'],
               ['C1442', 'C1440'],
               ['C1442', 'TP1401'],
               ['C1442', 'TP1402'],
               ['C1442', 'TP1403'],
               ['C1444', 'U1407'],
               ['C1444', 'C1443'],
               ['C1444', 'C1442'],
               ['C1444', 'C1444'],
               ['C1444', 'C1441'],
               ['C1444', 'R1434'],
               ['C1444', 'U1406'],
               ['C1444', 'C1439'],
               ['C1444', 'C1440'],
               ['C1444', 'TP1401'],
               ['C1444', 'TP1402'],
               ['C1444', 'TP1403'],
               ['C1441', 'U1407'],
               ['C1441', 'C1443'],
               ['C1441', 'C1442'],
               ['C1441', 'C1444'],
               ['C1441', 'C1441'],
               ['C1441', 'R1434'],
               ['C1441', 'U1406'],
               ['C1441', 'C1439'],
               ['C1441', 'C1440'],
               ['C1441', 'TP1401'],
               ['C1441', 'TP1402'],
               ['C1441', 'TP1403'],
               ['R1434', 'U1407'],
               ['R1434', 'C1443'],
               ['R1434', 'C1442'],
               ['R1434', 'C1444'],
               ['R1434', 'C1441'],
               ['R1434', 'R1434'],
               ['R1434', 'U1406'],
               ['R1434', 'C1439'],
               ['R1434', 'C1440'],
               ['R1434', 'TP1401'],
               ['R1434', 'TP1402'],
               ['R1434', 'TP1403'],
               ['U1406', 'U1407'],
               ['U1406', 'C1443'],
               ['U1406', 'C1442'],
               ['U1406', 'C1444'],
               ['U1406', 'C1441'],
               ['U1406', 'R1434'],
               ['U1406', 'U1406'],
               ['U1406', 'C1439'],
               ['U1406', 'C1440'],
               ['U1406', 'TP1401'],
               ['U1406', 'TP1402'],
               ['U1406', 'TP1403'],
               ['C1439', 'U1407'],
               ['C1439', 'C1443'],
               ['C1439', 'C1442'],
               ['C1439', 'C1444'],
               ['C1439', 'C1441'],
               ['C1439', 'R1434'],
               ['C1439', 'U1406'],
               ['C1439', 'C1439'],
               ['C1439', 'C1440'],
               ['C1439', 'TP1401'],
               ['C1439', 'TP1402'],
               ['C1439', 'TP1403'],
               ['C1440', 'U1407'],
               ['C1440', 'C1443'],
               ['C1440', 'C1442'],
               ['C1440', 'C1444'],
               ['C1440', 'C1441'],
               ['C1440', 'R1434'],
               ['C1440', 'U1406'],
               ['C1440', 'C1439'],
               ['C1440', 'C1440'],
               ['C1440', 'TP1401'],
               ['C1440', 'TP1402'],
               ['C1440', 'TP1403'],
               ['TP1401', 'U1407'],
               ['TP1401', 'C1443'],
               ['TP1401', 'C1442'],
               ['TP1401', 'C1444'],
               ['TP1401', 'C1441'],
               ['TP1401', 'R1434'],
               ['TP1401', 'U1406'],
               ['TP1401', 'C1439'],
               ['TP1401', 'C1440'],
               ['TP1401', 'TP1401'],
               ['TP1401', 'TP1402'],
               ['TP1401', 'TP1403'],
               ['TP1402', 'U1407'],
               ['TP1402', 'C1443'],
               ['TP1402', 'C1442'],
               ['TP1402', 'C1444'],
               ['TP1402', 'C1441'],
               ['TP1402', 'R1434'],
               ['TP1402', 'U1406'],
               ['TP1402', 'C1439'],
               ['TP1402', 'C1440'],
               ['TP1402', 'TP1401'],
               ['TP1402', 'TP1402'],
               ['TP1402', 'TP1403'],
               ['TP1403', 'U1407'],
               ['TP1403', 'C1443'],
               ['TP1403', 'C1442'],
               ['TP1403', 'C1444'],
               ['TP1403', 'C1441'],
               ['TP1403', 'R1434'],
               ['TP1403', 'U1406'],
               ['TP1403', 'C1439'],
               ['TP1403', 'C1440'],
               ['TP1403', 'TP1401'],
               ['TP1403', 'TP1402'],
               ['TP1403', 'TP1403']]},
 {'name': 'rp14_parts',
  'why': "netlist rp14's new parts, each beside the pin build/frozen_hw_rp14/README.txt names",
  'add': {'R295': [17.77, 59.9, 0.0, 'B'],
          'R395': [69.895, 59.9, 0.0, 'B'],
          'R180': [39.6, 85.325, 90.0, 'B'],
          'R181': [41.625, 89.2, 180.0, 'B'],
          'R444': [45.312, 108.75, 180.0, 'F'],
          'R445': [45.312, 107.5, 0.0, 'F'],
          'R460': [34.688, 113.25, 0.0, 'F'],
          'C460': [34.688, 112.0, 180.0, 'F'],
          'R548': [48.462, 88.824, 0.0, 'F'],
          'R549': [33.163, 96.859, 90.0, 'F'],
          'R550': [47.462, 96.859, 90.0, 'F'],
          'R551': [33.163, 88.449, 90.0, 'F'],
          'R552': [47.75, 123.195, 0.0, 'B'],
          'U1004': [27.5, -3.9, 180.0, 'B'],
          'C1088': [26.488, -6.75, 90.0, 'B'],
          'R1026': [28.637, -6.75, 90.0, 'B'],
          'R1027': [30.262, -2.425, 90.0, 'B'],
          'R1028': [24.238, -4.725, 180.0, 'B'],
          'U412': [10.75, 58.75, 90.0, 'B'],
          'TH201': [14.02, 56.8, 0.0, 'B'],
          'C440': [10.5, 55.312, 90.0, 'B'],
          'C441': [11.75, 55.312, 90.0, 'B'],
          'C447': [8.906, 55.906, 180.0, 'B'],
          'C446': [7.812, 58.75, 270.0, 'B'],
          'C442': [10.0, 62.188, 270.0, 'B'],
          'C444': [8.812, 62.0, 270.0, 'B'],
          'R447': [6.562, 58.75, 270.0, 'B'],
          'R442': [11.312, 62.25, 270.0, 'B'],
          'R446': [9.25, 54.312, 270.0, 'B'],
          'R440': [12.5, 62.438, 90.0, 'B'],
          'U413': [60.75, 48.75, 270.0, 'B'],
          'TH301': [66.02, 56.8, 0.0, 'B'],
          'C450': [61.5, 52.188, 270.0, 'B'],
          'C451': [59.75, 51.688, 180.0, 'B'],
          'C457': [63.594, 50.594, 90.0, 'B'],
          'C456': [63.688, 48.5, 90.0, 'B'],
          'C452': [62.0, 45.812, 0.0, 'B'],
          'C454': [64.188, 46.75, 0.0, 'B'],
          'R457': [64.938, 48.75, 90.0, 'B'],
          'R452': [64.188, 45.5, 0.0, 'B'],
          'R456': [64.25, 52.188, 180.0, 'B'],
          'R450': [59.25, 45.812, 0.0, 'B']},
  'courts': {'R295': [-0.93, -0.47, 0.93, 0.47],
             'R395': [-0.93, -0.47, 0.93, 0.47],
             'R180': [-0.93, -0.47, 0.93, 0.47],
             'R181': [-0.93, -0.47, 0.93, 0.47],
             'R444': [-0.93, -0.47, 0.93, 0.47],
             'R445': [-0.93, -0.47, 0.93, 0.47],
             'R460': [-0.93, -0.47, 0.93, 0.47],
             'C460': [-0.91, -0.46, 0.91, 0.46],
             'R548': [-0.93, -0.47, 0.93, 0.47],
             'R549': [-0.93, -0.47, 0.93, 0.47],
             'R550': [-0.93, -0.47, 0.93, 0.47],
             'R551': [-0.93, -0.47, 0.93, 0.47],
             'R552': [-0.93, -0.47, 0.93, 0.47],
             'U1004': [-2.05, -1.7, 2.05, 1.7],
             'C1088': [-0.91, -0.46, 0.91, 0.46],
             'R1026': [-0.93, -0.47, 0.93, 0.47],
             'R1027': [-0.93, -0.47, 0.93, 0.47],
             'R1028': [-0.93, -0.47, 0.93, 0.47],
             'U412': [-2.13, -2.13, 2.13, 2.13],
             'TH201': [-0.93, -0.47, 0.93, 0.47],
             'C440': [-0.91, -0.46, 0.91, 0.46],
             'C441': [-0.91, -0.46, 0.91, 0.46],
             'C447': [-0.91, -0.46, 0.91, 0.46],
             'C446': [-0.91, -0.46, 0.91, 0.46],
             'C442': [-0.91, -0.46, 0.91, 0.46],
             'C444': [-0.91, -0.46, 0.91, 0.46],
             'R447': [-0.93, -0.47, 0.93, 0.47],
             'R442': [-0.93, -0.47, 0.93, 0.47],
             'R446': [-0.93, -0.47, 0.93, 0.47],
             'R440': [-0.93, -0.47, 0.93, 0.47],
             'U413': [-2.13, -2.13, 2.13, 2.13],
             'TH301': [-0.93, -0.47, 0.93, 0.47],
             'C450': [-0.91, -0.46, 0.91, 0.46],
             'C451': [-0.91, -0.46, 0.91, 0.46],
             'C457': [-0.91, -0.46, 0.91, 0.46],
             'C456': [-0.91, -0.46, 0.91, 0.46],
             'C452': [-0.91, -0.46, 0.91, 0.46],
             'C454': [-0.91, -0.46, 0.91, 0.46],
             'R457': [-0.93, -0.47, 0.93, 0.47],
             'R452': [-0.93, -0.47, 0.93, 0.47],
             'R456': [-0.93, -0.47, 0.93, 0.47],
             'R450': [-0.93, -0.47, 0.93, 0.47]}},
 {'name': 'decap_at_pins',
  'why': 'the rules audit (2026-12-01): every IC supply pin with its own capacitor within 5 mm (CLAUDE_PCB.md, P26), '
         'each capacitor moved to the pin it serves (by the schematic: the TMP1075s C1447 / C1450, the pMCU C413 / '
         'C414, the FT2232 VREGOUT C1201, the LDOs and switches input and output capacitors, lane A detector U203 '
         'C214 / C215 and U204 C213), and C386 to L388 pad 1 (lane B Q feed); where no spot within 2.5 mm stood on '
         'the pin side, the capacitor stands under its pin on the other face',
  'moves': {'C1447': [[54.225, -48.69, 90.0, 'F'], [16.113, -42.975, 90.0, 'B']],
            'C1450': [[20.775, 55.11, 90.0, 'B'], [22.113, -54.275, 90.0, 'B']],
            'C159': [[29.32, 11.75, 180.0, 'F'], [34.99, 12.5, 90.0, 'F']],
            'C832': [[61.25, 54.29, 90.0, 'F'], [54.75, 54.75, 0.0, 'F']],
            'C1502': [[8.422, -14.925, 270.0, 'B'], [15.237, -14.45, 90.0, 'B']],
            'C1503': [[8.422, -17.47, 270.0, 'B'], [15.487, -14.45, 180.0, 'F']],
            'C1322': [[31.8, -30.7, 0.0, 'F'], [33.225, -35.35, 0.0, 'F']],
            'C1114': [[63.7, -41.19, 270.0, 'F'], [60.7, -46.263, 0.0, 'F']],
            'C1105': [[71.58, -52.0, 0.0, 'F'], [63.938, -54.5, 180.0, 'F']],
            'C491': [[75.3, 18.2, 90.0, 'B'], [68.237, 16.025, 180.0, 'B']],
            'C1201': [[43.5, -58.3, 270.0, 'B'], [49.675, -57.45, 0.0, 'B']],
            'C414': [[26.21, 110.25, 180.0, 'F'], [35.062, 109.75, 90.0, 'F']],
            'C413': [[33.46, 102.5, 180.0, 'F'], [33.312, 110.75, 180.0, 'F']],
            'C215': [[12.75, 123.19, 90.0, 'F'], [22.91, 124.043, 0.0, 'F']],
            'C214': [[11.5, 123.19, 90.0, 'F'], [20.66, 124.043, 180.0, 'F']],
            'C160': [[45.68, 20.25, 0.0, 'F'], [38.975, 16.0, 0.0, 'B']],
            'C833': [[61.25, 47.29, 90.0, 'F'], [54.75, 57.25, 0.0, 'B']],
            'C1324': [[31.8, -32.8, 0.0, 'F'], [35.725, -39.3, 90.0, 'F']],
            'C1403': [[40.93, 27.5, 0.0, 'F'], [38.975, 21.5, 0.0, 'B']],
            'C1401': [[25.87, 19.0, 180.0, 'F'], [35.24, 20.25, 90.0, 'B']],
            'C1404': [[26.44, 20.5, 180.0, 'F'], [32.85, 22.75, 0.0, 'B']],
            'C1350': [[75.6, -2.69, 270.0, 'F'], [77.6, -9.1, 90.0, 'B']],
            'C386': [[61.77, 67.59, 270.0, 'F'], [78.377, 60.771, 90.0, 'F']],
            'C213': [[11.75, 119.44, 90.0, 'F'], [15.0, 126.013, 90.0, 'B']]}},
 {'name': 'rp15_parts',
  'why': 'netlist rp15 (Schematic agent 4, 2026-12-01 19:33; build/frozen_hw_rp15/README.txt): its eleven new parts '
         'each at the pin it names, R1027 to U1005 pin 2 (its pads are now WDT_EN and GND), R1437 / R1438 at 1206 '
         '(0.25 W) at their driver U1417 (source series), C904 to U902 pin 5',
  'moves': {'R1027': [[30.262, -2.425, 90.0, 'B'], [24.113, -9.913, 90.0, 'B']],
            'R1437': [[7.0, -58.4, 90.0, 'B'], [16.9, -61.338, 0.0, 'B']],
            'R1438': [[8.5, -58.4, 90.0, 'B'], [9.6, -59.088, 180.0, 'B']],
            'C904': [[37.74, 43.7179, 180.0, 'F'], [12.438, 18.75, 0.0, 'B']]},
  'add': {'C534': [49.137, 90.074, 0.0, 'B'],
          'C535': [34.837, 98.484, 0.0, 'B'],
          'C536': [49.137, 97.234, 0.0, 'F'],
          'C537': [36.337, 89.574, 90.0, 'F'],
          'C1365': [77.675, -17.6, 0.0, 'B'],
          'C287': [9.072, 66.021, 0.0, 'B'],
          'C387': [60.172, 66.721, 0.0, 'B'],
          'U1005': [24.113, -7.075, 270.0, 'B'],
          'U1006': [30.887, -6.425, 270.0, 'B'],
          'C1089': [22.213, -6.238, 90.0, 'B'],
          'C1090': [32.887, -6.087, 90.0, 'B']},
  'courts': {'C534': [-0.935, -0.485, 0.935, 0.485],
             'C535': [-0.935, -0.485, 0.935, 0.485],
             'C536': [-0.935, -0.485, 0.935, 0.485],
             'C537': [-0.935, -0.485, 0.935, 0.485],
             'C1365': [-0.935, -0.485, 0.935, 0.485],
             'C287': [-0.935, -0.485, 0.935, 0.485],
             'C387': [-0.935, -0.485, 0.935, 0.485],
             'U1005': [-1.475, -1.125, 1.475, 1.125],
             'U1006': [-1.475, -1.125, 1.475, 1.125],
             'C1089': [-0.935, -0.485, 0.935, 0.485],
             'C1090': [-0.935, -0.485, 0.935, 0.485]},
  'recourts': {'R1437': [-2.305, -1.155, 2.305, 1.155], 'R1438': [-2.305, -1.155, 2.305, 1.155]},
  'ic_ok': ['U1005', 'U1006']},
 {'name': 'sma_spacing',
  'why': 'the rules audit (2026-12-01): SMA jacks 14 mm apart centre to centre (a wrench between them); J101 (REF '
         "IN) and J402 (PPS IN) each 1 mm outward, from 12 to 14 mm; the SMA slot's two middle bridges move with "
         'them (gen/outline.py); D101 (its ESD diode) and R101 (its 150 ohm) one above the other in the strip west '
         'of it, clear of the jack, H3 and the SMA slot',
  'ic_ok': ['J101', 'J402'],
  'pairs_ok': [['J101', '-'], ['J402', '-']],
  'moves': {'J101': [[34.0, 148.5, 270.0, 'F'], [33.0, 148.5, 270.0, 'F']],
            'J402': [[46.0, 148.5, 270.0, 'F'], [47.0, 148.5, 270.0, 'F']],
            'D101': [[29.5, 153.5258, 270.0, 'F'], [28.75, 150.1, 270.0, 'F']],
            'R101': [[28.25, 153.41, 90.0, 'F'], [28.75, 147.9, 90.0, 'F']]}},
 {'name': 'planned_via_room',
  'why': "R181 (rp13's unfitted link round the LTC6957-1, on the bottom) stood on the planned REF_SQIN via 1.2 mm "
         'past U101 pin 3 (gen/revb_plan.ref_sqin_via): 0.6 mm east and south, its pads 0.5 mm clear of the via',
  'moves': {'R181': [[41.625, 89.2, 180.0, 'B'], [41.975, 89.7, 90.0, 'B']]}},
 {'name': 'rp16_parts',
  'why': 'netlist rp16 (Schematic agent 4, 2026-12-01; build/frozen_hw_rp16): C298 / C398 at U202 / U302 pin 5 (the '
         "TX gates' own 100 nF); the heater-supply cut at the heaters' mux, U1314 (THERM_N to HEAT_OFF) with C1366 "
         'at its pin 5, D1304 by R1342 pad 1 (HMUX_OV2, the OV2 divider at U1311 pin 4), R1351 on HEAT_OFF',
  'add': {'C298': [25.037, 60.65, 90.0, 'F'],
          'C398': [75.538, 59.4, 90.0, 'F'],
          'U1314': [77.5, -19.9, 270.0, 'B'],
          'C1366': [75.5, -20.312, 90.0, 'B'],
          'R1351': [74.75, -17.4, 90.0, 'F'],
          'D1304': [76.75, -11.54, 180.0, 'B']},
  'courts': {'C298': [-0.935, -0.485, 0.935, 0.485],
             'C398': [-0.935, -0.485, 0.935, 0.485],
             'U1314': [-1.475, -1.125, 1.475, 1.125],
             'C1366': [-0.935, -0.485, 0.935, 0.485],
             'D1304': [-1.625, -0.975, 1.625, 0.975],
             'R1351': [-0.955, -0.495, 0.955, 0.495]},
  'ic_ok': ['U1314']},
 {'name': 'planned_copper_room_2',
  'why': "the frozen board's planned build refused two planned items on parts this freeze placed: C832 (U811's +3V3 "
         "decoupler, step decap_at_pins) stood on lane G1_MUX's planned F.Cu line south of U811, now on the bottom "
         "beside C833, 1.25 mm from U811 pin 6; R552 (rp14's HEAT_ARM 1 k) stood on R150.2's planned escape "
         '(DLY_VBB), now 0.4 mm north of it, still at R536 pad 1',
  'moves': {'C832': [[54.75, 54.75, 0.0, 'F'], [54.25, 56.0, 0.0, 'B']],
            'R552': [[47.75, 123.195, 0.0, 'B'], [47.25, 122.25, 90.0, 'B']]}},
 {'name': 'rp17_parts',
  'why': "netlist rp17 (Schematic agent 4, 2026-12-01: the squarer U101 unfitted, REF IN's bypass through R180 / "
         'R181 / R182): R182 (0 ohm, SQ_P to SQ2_N) at U101 pin 11 beside R180, clear of the planned REF_SQIN via',
  'add': {'R182': [37.775, 82.55, 180.0, 'B']},
  'courts': {'R182': [-0.955, -0.495, 0.955, 0.495]}}]


# ---- courtyards (Layout agent 9's cyck.py) ---------------------------------------------------------------------------
def _rect(cy, rec, at, rot, side):
    x0, y0, x1, y1 = cy
    if side != rec["side"]:
        x0, x1 = -x1, -x0
    for _ in range(int(round(((rot - rec["rot"]) % 360) / 90.0)) % 4):
        x0, y0, x1, y1 = -y1, x0, -y0, x1
    return (at[0] + x0, at[1] + y0, at[0] + x1, at[1] + y1)


def boxes_of(rec, at, rot, side):
    out = []
    for nm, cy in rec["cy"].items():
        own = side if nm == rec["side"] else ("B" if side == "F" else "F")
        r = _rect(cy, rec, at, rot, side)
        out += [("F", r), ("B", r)] if rec["tht"] else [(own, r)]
    return out


def clashes(place, ref, cys, margin=MARGIN):
    """[(why, other ref, gap)] for ref where `place` stands it."""
    v = place[ref]
    out = []
    for s, r in boxes_of(cys[ref], (v[0], v[1]), v[2], v[3]):
        if r[0] < EDGE or r[2] > X1 - EDGE or r[1] < Y0 + EDGE or r[3] > Y1 - EDGE:
            out.append(("edge", "-", 0.0))
        if r[1] < SLOT[1] and r[3] > SLOT[0]:
            out.append(("slot", "-", 0.0))
        for o, w in place.items():
            if o == ref or o not in cys:
                continue
            for so, ro in boxes_of(cys[o], (w[0], w[1]), w[2], w[3]):
                if so != s:
                    continue
                gap = max(max(ro[0] - r[2], r[0] - ro[2]), max(ro[1] - r[3], r[1] - ro[3]))
                if gap < margin - 1e-6:
                    out.append(("courtyard %s" % s, o, round(gap, 3)))
    return out


def spots(place, cys, ref, box, side=None, rot=None, step=0.25, n=8):
    """Clash-free positions for ref inside box (x0, y0, x1, y1), nearest the box's centre first."""
    v = list(place[ref])
    side = side or v[3]
    rot = v[2] if rot is None else rot
    cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    found = []
    y = box[1]
    while y <= box[3] + 1e-9:
        x = box[0]
        while x <= box[2] + 1e-9:
            p = dict(place)
            p[ref] = [x, y, rot, side]
            if not clashes(p, ref, cys):
                found.append(((x - cx) ** 2 + (y - cy) ** 2, round(x, 3), round(y, 3)))
            x += step
        y += step
    return [(x, y, rot, side) for _, x, y in sorted(found)[:n]]


# ---- the steps -------------------------------------------------------------------------------------------------------
def _is_ic(ref):
    return ref[0] in "UJQYXT" and not ref.startswith("TP") and not ref.startswith("TL")


def build(upto=None, quiet=False, extra=()):
    raw = open(BASE, "rb").read()
    if hashlib.md5(raw).hexdigest() != BASE_MD5:
        raise SystemExit("make_placement: %s is not the base this script names (md5)" % os.path.relpath(BASE, ROOT))
    d = json.loads(raw)
    place = d["place"]
    cys = json.load(open(CY)) if os.path.exists(CY) else None
    if cys is None and not quiet:
        print("make_placement: no build/courtyards.json (tools/route_courtyards.py BOARD): courtyards not checked")
    say = (lambda *a: None) if quiet else print
    for st in list(STEPS) + list(extra):
        name = st["name"]
        ic_ok = set(st.get("ic_ok", ()))
        for ref in st.get("drop", ()):
            place.pop(ref)
        for ref, new in st.get("add", {}).items():
            if ref in place:
                raise SystemExit("make_placement: step %s adds %s, which is placed already" % (name, ref))
            place[ref] = list(new)
        for ref, (old, new) in st.get("moves", {}).items():
            x, y, rot, side = place[ref][:4]
            if abs(x - old[0]) > 0.02 or abs(y - old[1]) > 0.02 or abs((rot - old[2] + 180) % 360 - 180) > 0.5 or side != old[3]:
                raise SystemExit("make_placement: step %s: %s stands at (%.3f, %.3f) rot %.0f %s, not %s" % (
                    name, ref, x, y, rot, side, list(old)))
            if _is_ic(ref) and ref not in ic_ok:
                raise SystemExit("make_placement: step %s moves %s, an IC, connector or transistor, without ic_ok" % (name, ref))
            if (ref in FROZEN or ref.startswith(FROZEN_PREFIX)) and ref not in st.get("frozen_ok", ()):
                raise SystemExit("make_placement: step %s moves %s, which planned copper or the thermal layout is keyed to" % (name, ref))
            place[ref] = list(new)
        if cys is not None:
            for ref, like in st.get("like", {}).items():
                cys.setdefault(ref, dict(cys[like]))
            for ref, c in st.get("courts", {}).items():
                cys.setdefault(ref, {"at": [0.0, 0.0], "rot": 0.0, "side": "F", "tht": False, "cy": {"F": list(c)}})
            for ref, c in st.get("recourts", {}).items():    # (ECP5 layout agent 12) a package change
                cys[ref] = {"at": [0.0, 0.0], "rot": 0.0, "side": "F", "tht": False, "cy": {"F": list(c)}}
            bad = []
            for ref in list(st.get("moves", {})) + list(st.get("add", {})) + [r for r in st.get("recourts", {}) if r not in st.get("moves", {})]:
                if ref not in cys:
                    bad.append((ref, "no courtyard: name one in the step's 'like'"))
                    continue
                cl = [c for c in clashes(place, ref, cys) if (ref, c[1]) not in {tuple(p) for p in st.get("pairs_ok", ())}]
                if cl:
                    bad.append((ref, cl))
            if bad:
                raise SystemExit("make_placement: step %s: %s" % (name, bad))
        for k, v in st.get("keys", {}).items():
            d[k] = v
        d.setdefault("report", []).append("tools/make_placement.py step %s: %s" % (name, st["why"]))
        say("step %-18s %d moved, %d added, %d dropped" % (name, len(st.get("moves", {})), len(st.get("add", {})), len(st.get("drop", ()))))
        if upto == name:
            break
    else:
        if upto:
            raise SystemExit("make_placement: no step called %s" % upto)
    return d, cys


def main():
    a = sys.argv[1:]
    if "--spot" in a:
        i = a.index("--spot")
        ref, box = a[i + 1], tuple(float(v) for v in a[i + 2:i + 6])
        side = a[i + 6] if len(a) > i + 6 else None
        rot = float(a[i + 7]) if len(a) > i + 7 else None
        d, cys = build(quiet=True)
        for s in spots(d["place"], cys, ref, box, side, rot):
            print(ref, s)
        return
    upto = a[a.index("--upto") + 1] if "--upto" in a else None
    out = a[a.index("--out") + 1] if "--out" in a else OUT
    extra = json.load(open(a[a.index("--steps") + 1])) if "--steps" in a else ()
    if extra and out == OUT:
        raise SystemExit("make_placement: --steps is for trials: give --out, hardware/placement.json takes the tracked steps only")
    d, _ = build(upto, extra=extra)
    text = json.dumps(d, indent=1)
    if "--check" in a:
        same = os.path.exists(OUT) and open(OUT).read() == text
        print("hardware/placement.json %s base + %d steps" % ("equals" if same else "DIFFERS from", len(STEPS)))
        sys.exit(0 if same else 1)
    open(out, "w").write(text)
    print("wrote %s: %d parts (base %s + %d steps%s), md5 %s" % (
        os.path.relpath(out, ROOT), len(d["place"]), BASE_MD5[:8], len(STEPS), (" up to " + upto) if upto else "",
        hashlib.md5(text.encode()).hexdigest()[:8]))


if __name__ == "__main__":
    main()
