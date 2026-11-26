"""The filter bank's table, in one place for the schematic (gen/sch_bands.py), the placement and the route plan.
No imports: KiCad's own Python reads it.

Rev B (2026-11-23, docs/REVB.md): four rows A-D (sim/integrated_filters/README.md; build/filter_rows_revb.json) between
two pSemi PE42540 SP4Ts a channel (datasheets/txt/pe42540.txt: 32-lead 5 x 5 mm LGA; RF4 pin 2 and RF2 pin 7 on the
left side, upper and lower; RFC pin 13 on the bottom; RF1 pin 18 and RF3 pin 23 on the right side, lower and upper;
VDD 27, V1 29, V2 30, VSS_EXT 31 on the top; Table 5, V1 V2: RF1 0 0, RF2 1 0, RF3 0 1, RF4 1 1).

The incoming switch (U?06) is turned 180 degrees (RFC up, to the balun): its left side has RF1 (upper) and RF3, its
right side RF2 (upper) and RF4.  The outgoing one (U?07) is not turned (RFC down, to the stubs): its left side has RF4
(upper) and RF2, its right side RF3 (upper) and RF1.  The upper throw of the incoming switch feeds a side's outer row
(its jog passes above the inner row's start); the outer row meets the outgoing switch on its lower throw (its jog
passes below the inner row's end).  So every row's outgoing code is the incoming one with V1 inverted and V2 the same:
one inverter a channel (a 74LVC2G14, one gate used), and no negative supply (the PE42540's own generator: VSS_EXT to
ground).

The two channels are mirror images on the board: row A (LC with 0603 inductors and the small LFCG-360+) at the
board's edge, row D (the longest: the lpg4's four GNSS arms, and since 2026-11-25 (chain D-6) an LFCV-1450+ ahead of
its LFCG-1800+) toward the middle.
"""
CHANNELS = {
    # row: (incoming throw, outgoing throw, row offset from the switch column in mm)
    "A": {"A": ("18", "7", -10.7), "B": ("23", "2", -3.5), "C": ("2", "23", 5.0), "D": ("7", "18", 12.0)},
    "B": {"A": ("7", "18", 10.7), "B": ("2", "23", 3.5), "C": ("23", "2", -4.5), "D": ("18", "7", -11.5)},
}
TITLES = {
    "A": "ROW A 10-350 MHz (LC + LFCG-360+)",
    "B": "ROW B 200-1100 MHz (LC + LFCG-1200+)",
    "C": "ROW C 650-1875 MHz, GNSS L1 stopped (LC + B8666 x 3 + LFCG-1800+)",
    "D": "ROW D 200-1500 MHz (LC high-pass + 2 x LFCV-1450+ + LFCG-1800+; chain D-7, the patterns notch GNSS)",
}
ORDER = ["A", "B", "C", "D"]                   # the sheet's rows, top to bottom
SW_RFC, SW_VDD, SW_V1, SW_V2, SW_VSS = "13", "27", "29", "30", "31"
SW_THROWS = {"RF1": "18", "RF2": "7", "RF3": "23", "RF4": "2"}
CODE = {"18": ("L", "L"), "7": ("H", "L"), "23": ("L", "H"), "2": ("H", "H")}   # a throw's V1 V2 (Table 5)
SW_GND = ["1", "3", "4", "5", "6", "8", "9", "10", "11", "12", "14", "15", "16", "17", "19", "20", "21", "22", "24",
          "25", "26", "28", "32", "EP"]
PULL = {"A": "+3V3", "B": "GND"}               # V1 / V2 pulls at power-up: channel A on row C (H H), B on row D (L L)
HANG = {"A": "in", "B": "in", "C": "split", "D": "split"}
#   every row's arms stand perpendicular at their nodes (gen/placement.compact_row), all on one side: rows A and B (the
#   edge side) toward the switch column, C and D (the middle side) away from it, toward the middle.  So the 6.35 mm
#   N016MD9S in C and D has the gap between B's arms and D's line to itself, and A's arms stay off the board's edge.
#   The integrated parts sit on their row's line like series parts.  Rows (x from the column; courtyards, measured
#   on the first rev B placement): A -10.7 (its LFCG-360+ 1.0 mm from the edge, its arms to -6.1), B -3.5 (its
#   LFCG-1200+ from -5.8, its arms to +1.1), C +5.0 (N016MD9S from +1.6, arms to +9.6), D +13.5 (N016MD9S from +10.1,
#   arms to +18.1).  2026-11-24, chains C-6 and D-5 (no N016MD9S): C's B8666s, terminations and LFCG-1800+ from +1.3,
#   its arms to +9.2; D 1.5 mm in, at +12.0: its LFCG-1800+ from +9.7, its arms (two at each lpg4 node, one below the
#   other: gen/placement.compact_row) to +17.3, 1.1 mm clear of the centre column, which carries the board's
#   north-south lines.  Channel B's C and D a further 0.5 mm in (-4.5, -11.5): its B8666s' terminations face row D, so
#   its row C has 0.36 mm to row B's arms there; and sim/thermal_layout.py's worst lab-to-flight swing (row B.D's
#   LFCG-1800+) is 1.56 C so, against 1.63 C with both channels at 5.0/12.0 and 1.86 C at 5.0/13.5 (limit 1.6 C).
#   2026-11-25, chain D-6 (an LFCV-1450+ ahead of the LFCG-1800+, the pair 3 mm further down): channel B's D 1 mm
#   further in (-10.5), with seven heater elements nudged 0.5-1 mm (gen/placement.ANCHORS): 1.54 C; at -11.5 the
#   same search reached 1.56-1.59 C only by moving the drive transistors and R521 under the pMCU (docs/LAYOUT.md)
SINGLE_IN = {}                                 # a compact row whose single arms stand toward the switch column
ROW_PAST = {}                                  # chain D-7 is short, nothing runs past (D-6 had {"D": 5.6}); the pod's round
#   seven (DroneChirp-TXR gen/bank.py), ported 2026-11-25 with channel B's row D back at -11.5 (D-7's LFCVs stand beside
#   row C's arms at -10.5: the first ECP5 trial overlapped FL3401 with C3302-C3306)
SW2_DROP = 3.6                                 # the outgoing switch this much further below the rows' ends, so its support
#   on the bottom (the inverter, pulls and decoupling, 7.2 mm above its centre) clears the rows' last parts (their LFCGs'
#   ground vias reach both sides): D-6's long row had put it there, D-7 does not (the first ECP5 trial overlapped FL2101
#   with R491, FL2201 with C268)
# (D-6's note, for the record) a row whose last parts may stand beside the outgoing switch, this far past
#   where the switch's top would otherwise have to be (gen/placement: the switch stands ROW_JOG below the longest row's
#   end, less this): since 2026-11-25 row D (chain D-6) has an LFCV-1450+ ahead of its LFCG-1800+, 5.5 mm longer, and
#   the switch and everything below it (the stubs, the attenuator, the jack's parts) stay where they were; row D is the
#   outer row on its side, meeting the switch on its lower throw, so its line leaves the LFCG-1800+'s out pad straight
#   down and turns into the throw below the LFCG's ground copper (gen/placement reports the clearance)
INLINE_SNUG = {"LFCV-1450+"}                   # integrated parts placed with their courtyards SNUG to their neighbours'
#   on the line (gen/placement), not GAP: 0.5 mm of row D's length
ROW_Y0 = {"B": 5.0, "C": 6.0}                 # a row's first part this much lower than the others' (its jog runs on down):
#   row B's LFCG-1200+ (its Mini-Circuits land pattern is 4.6 mm wide) then lies below row A's last arm, and row C's
#   N016MD9S below row B's last arm
BANDS = [(k, TITLES[k], CHANNELS["A"][k][0], CHANNELS["A"][k][1]) for k in ORDER]   # channel A, for older callers
ROW_DX = {k: CHANNELS["A"][k][2] for k in ORDER}                                     # channel A
# the firmware's band table: each row's V1 V2 at the incoming switch, per channel
BAND_CODE = {ch: {row: CODE[t[0]] for row, t in rows.items()} for ch, rows in CHANNELS.items()}
# the rows' integrated parts by their value (gen/parts.py's "value"; docs/research/REVB_PARTS.md): the pads a row's line
# passes through, in and out.  Here, with no imports, for KiCad's own Python (gen/placement.py, gen/routes.py)
INLINE_PARTS = {"LFCG-360+": ("1", "2"), "LFCG-1200+": ("1", "2"), "LFCG-1800+": ("1", "2"), "LFCV-1450+": ("1", "2"),
                "N016MD9S": ("1", "2"),
                "N012ME9S": ("1", "2"), "L5 notch": ("1", "2"), "B8666": ("1", "9")}
