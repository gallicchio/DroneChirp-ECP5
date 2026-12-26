"""The pod's geometry in one place: the outline, the holes, the SYZYGY connector, the slots round the regulated
zone and the bridges across them, the SMA positions, the RF lines.  gen/placement.py and gen/board.py lay the
board from it; sim/thermal.py models it.

Frame: millimetres from the outline's top-left corner, x across, y DOWN along the length, with the SYZYGY connector's
end at y = 0.

The shape is a T (2026-11-22, Jason: "On the Brain-1, the transceiver is only on one side, so no boards need to be
next to it ... this one on the drone has more flexibility in form factor"):
  - the TONGUE, x 15-65, y 0-13, is the SYZYGY transceiver pod's standard 50 mm width where it sits over the Brain-1
    (Opal Kelly's KiCad template SZG-TEMPLATE-TXR, read 2026-11-22: J1 on B.Cu 25.00 / 7.01 from the pod's left and
    connector-end edges, pad 1 at 17.75 / 10.10, the required M3 holes at 6.09 / 7.0 and 43.91 / 7.0; the carrier's
    edge 12 mm in).  The Brain-1's mechanical drawing (docs.opalkelly.com, Brain-1-MechanicalDrawing.pdf) puts Port B
    alone on its 75 mm edge, its pod holes at 18.59 and 56.41 (the pod centred on the edge), and the Brain-1's own
    corner holes (2.5 mm) 3 mm in from that edge at 3 and 72: 5.5 mm and 74.5 mm in this frame, under where a full
    80 mm width would sit.  So the pod keeps the standard width over the carrier;
  - the BODY, x 0-80 from y 13 (1 mm past the carrier's edge) to the far end, is wider than the standard pod: each
    channel's high-band and low-band filters run side by side, and the cold end and the centre have room to route.
    Ports A and C's pods (on the Brain-1's long edges, x 61.5-95.5 of the Brain-1) end about 14 mm short of it.
    80 mm since the four-band banks (2026-11-22: each channel's four filter rows beside its switch column).
The jacks are right-angle SMAs (JLCPCB C496551) on the far edge, barrels out.

The floorplan (docs/LAYOUT.md has the reasons):
  y 0-13         the tongue: J1 underneath; the 5 V PTC, the 3.3 V ferrite and the translators on top
  y 13-COLD      the cold end across the body: the regulators, the LEDs
  the cold slot  crossed by bridges: lane 0, the centre (clocks, supplies, control), lane 1, and the edges
  the zone       the flip-flops below the cold slot by each line, the clock section in the middle, the pMCU, each
                 channel's RF line straight down x = LINE_X through balun, switch, high band (with the low band beside
                 it, inward), switch, stubs (inward), detector tap and attenuator
  the SMA slot   crossed by one line per jack
  the far end    the jacks (OUT A, REF IN, PPS IN, OUT B), barrels out past the edge, and two M3 holes between them
"""
W = 80.0                       # the body's width
# rev B (2026-11-23, docs/REVB.md): the GNSS strip below the cold slot (FRONTEND.md 5: two front ends in shield frames),
# and the filter rows longer for their integrated filters and notch parts (sim/integrated_filters/README.md)
STRIP = 26.5                   # the GNSS strip, y 27-53.5: everything below it moves down by this (the cans: 22.2 mm a lane, the U.FL above)
ROW_EXTRA = 6.0                # what the rows A-D add to the banks' length over rev A's (gen/placement.py reports the rows' ends)
L = 123.0 + STRIP + ROW_EXTRA  # the length, connector end to the far edge (the jacks' barrels stand 4.6 mm past it)
REVA_BANK = (42.0, 71.8)       # rev A's bank rows (y): the stretch below maps rev A's zone coordinates to rev B's
CORNER_R = 1.0
TONGUE = (15.0, 65.0, 13.0)    # x0, x1, and the y where the body starts
OFF = TONGUE[0]                # the SYZYGY template's frame (pod-relative) to this one: x + OFF
CARRIER_EDGE_Y = 12.0          # the Brain-1 ends here: nothing taller than ~4 mm on the bottom side above it
CONNECTOR = (25.0 + OFF, 7.01) # QTH-020-01-F-D-DP-A, on B.Cu, the template's placement
J1_PIN1 = (17.75 + OFF, 10.10) # the template's pad 1 (docs/research/SYZYGY_TXR_FACTS.md section 3)
J1_PADS = {"1": J1_PIN1, "2": (17.75 + OFF, 3.92), "39": (31.75 + OFF, 10.10), "40": (31.75 + OFF, 3.92)}
# DroneChirp-ECP5 (2026-11-25): no SYZYGY connector.  The pod's body keeps its frame (y 13 to L); the digital region
# (the FPGA, its memory, Ethernet, USB, the power chain) stands above it, y DIG_Y0 to 13, the pod's tongue strip
# included.  One rectangle, 80 mm wide.  The RJ45, the USB-C and the XT30 on the top edge; the SMAs on the bottom edge.
DIG_Y0 = -80.0                 # the board's top edge
DIG = (0.0, W, DIG_Y0, TONGUE[2])
# (2026-12-24, a reviewer's finding) the XT30's mouth stands 1.5 mm and the RJ45's face 1.28 mm inside the top edge, so the
# board carried on under the plug's body and under the latch of an 8P8C plug (the jack's notch is about 0.3 mm above the
# board).  A way out that moves no part and no track: the edge steps back to each face, over the plug's width and 1 mm a side
# for the router's corner.  (x0, x1, depth).  Taken on 2026-12-25, when the owner asked to bring the board to completion: no copper
# but ground lies within 0.5 mm of either recess, and the screw H2's pad keeps 0.76 mm
PLUG_RECESS = [(12.0, 26.0, 1.5), (54.2, 73.4, 1.28)]
OUTLINE = ([(0.0, DIG_Y0)] + [q for x0, x1, d in PLUG_RECESS for q in ((x0, DIG_Y0), (x0, DIG_Y0 + d), (x1, DIG_Y0 + d), (x1, DIG_Y0))]
           + [(W, DIG_Y0), (W, L), (0.0, L)])                             # clockwise (y down)
CUTAWAY = []
# M3 at the four corners (the far end's two as the pod's, between the jacks), and two on the long edges between the
# digital region and the cold end, so the 236 mm board is held at its middle as well
HOLES = [(4.0, DIG_Y0 + 4.0), (W - 4.0, DIG_Y0 + 4.0), (24.0, L - 5.0), (56.0, L - 5.0), (3.5, 6.5), (W - 3.5, 6.5)]
HOLE_KEEP = [3.4] * len(HOLES)   # radius kept clear round each hole (M3: head 5.5, pad 6)
# (Layout agent 11, 2026-12-01; strategy review B, "Robust and remote": the XT30 has no latch and the board had no
# tie-down for any cable) three lacing holes at the north edge, plain 3.0 mm holes for a cable tie or lacing cord: by
# the XT30 and TRIG OUT, between the USB-C and the RJ45, and east of the RJ45.  Each stands where the planned board
# of pl_tap19 has nothing on any layer for 2.2 mm round its centre.
LACING = [(6.0, DIG_Y0 + 11.0), (52.0, DIG_Y0 + 4.2), (76.5, DIG_Y0 + 15.0)]
LACING_D = 3.0
LACING_KEEP = 2.2                # radius kept clear of parts, tracks and vias round each
# (review B12; CLAUDE_PCB.md 5) the copper layer numbers: "1" on F.Cu down to "8" on B.Cu, one under the other along the
# west edge of the digital region, each in copper on its own layer in a strip no layer fills, so the stack's order can
# be read on the bare board and on an X-ray.  (x centre, the first digit's y, the pitch, the digit's height)
LADDER = (2.0, DIG_Y0 + 9.5, 1.5, 1.1)
LADDER_BOX = (0.9, DIG_Y0 + 8.5, 3.1, DIG_Y0 + 9.5 + 1.5 * 7 + 1.0)

# the regulated zone and the slots that cut it off
SLOT_W = 3.0
COLD_SLOT_Y = 24.0             # y 24-27 (21-24 until the regulators' telemetry shunts needed room)
SMA_SLOT_Y = L - 14.2          # 0.55 mm from the jacks' leg pads
ZONE = (0.0, W, COLD_SLOT_Y + SLOT_W, SMA_SLOT_Y)
# bridges: the board left whole across a slot, x ranges.  The slot pieces are what is left between them.
COLD_BRIDGES = [(0.0, 1.5), (11.0, 18.0), (30.0, 50.0), (62.0, 69.0), (78.5, 80.0)]
#   11-18 lane 0 (TX0, RX0); 30-50 REFCLK, P2C_CLK, the supplies, the SYZYGY I2C, TX_EN, PPS, the heaters' 5 V;
#   62-69 lane 1
# (ECP5 layout agent 12, 2026-12-01: the rules audit, SMA jacks 14 mm apart) REF IN and PPS IN 1 mm outward each, and
# their two bridges with them
SMA_BRIDGES = [(0.0, 1.5), (12.0, 16.0), (31.0, 35.0), (45.0, 49.0), (64.0, 68.0), (78.5, 80.0)]


def slot_pieces(y0, bridges):
    """The milled rectangles (x0, y0, x1, y1) of a slot at y0 between its bridges."""
    out = []
    for (a0, a1), (b0, b1) in zip(bridges, bridges[1:]):
        if b0 - a1 > 0.5:
            out.append((a1, y0, b0, y0 + SLOT_W))
    return out


SLOTS = slot_pieces(COLD_SLOT_Y, COLD_BRIDGES) + slot_pieces(SMA_SLOT_Y, SMA_BRIDGES)

# the jacks on the far end, left to right as seen from the top: OUT A, REF IN, PPS IN, OUT B
SMA_Y = L - 7.0                # the jacks' centre pins: rot 270, the barrel 4.6 mm past the edge (body to 11.63)
SMA_ROT = 270
SMA_X = {"OUT_A": 14.0, "REF_IN": 33.0, "PPS_IN": 47.0, "OUT_B": 66.0}
LINE_X = {"A": 14.0, "B": 66.0}  # each channel's RF line (its switch column), straight down to its jack


# ---- rev B: the GNSS strip and the stretch from rev A's coordinates ----------------------------------------------------
GNSS_STRIP = (COLD_SLOT_Y + SLOT_W, COLD_SLOT_Y + SLOT_W + STRIP)      # y 27-49
# the two front ends' shields, one a compartment (docs/research/REVB_PARTS.md): a Harwin S03-15100300R can (15 x 10 mm
# wall lines, 3.15 mm tall, clipped on by hand onto six machine-placed S0911-46R clips, JLCPCB C3308714); its land a
# 0.6 mm ring on the wall line, 1 mm between two rings.  FRAMES gives each can's wall-line rectangle (x0, y0, x1, y1).
# Lane 0 (channel A's side): the input can above, its chain running from the U.FL over its inner end toward the edge;
# through the wall (on In2) into the output can, back toward the middle; out at its inner end to sampler 0.  Lane 1
# the mirror image.
FRAME_W, FRAME_H, FRAME_LAND, FRAME_GAP = 15.0, 10.0, 0.6, 1.0
FRAME_PITCH = FRAME_H + FRAME_LAND + FRAME_GAP          # 11.6: one can's wall line to the next's
# each can's six clips, from its centre (Harwin's spacing, both long walls and both ends); the lower can's top-wall
# clips sit nearer its middle, so they do not face the upper can's bottom-wall clips across the 1 mm gap
CLIPS = {0: [(-4.5, -5.0, 0), (4.5, -5.0, 0), (-6.0, 5.0, 0), (6.0, 5.0, 0), (-7.5, 0.0, 90), (7.5, 0.0, 90)],
         1: [(-2.0, -5.0, 0), (2.0, -5.0, 0), (-4.5, 5.0, 0), (4.5, 5.0, 0), (-7.5, 0.0, 90), (7.5, 0.0, 90)]}
FRAMES = {}
for _lane, _xc in ((0, 28.0), (1, W - 28.0)):
    _yc = GNSS_STRIP[0] + 3.5 + FRAME_LAND / 2 + FRAME_H / 2    # the U.FL above the input can's inner end
    for _k in (0, 1):
        _y = _yc + _k * FRAME_PITCH
        FRAMES[(_lane, _k)] = (_xc - FRAME_W / 2, _y - FRAME_H / 2, _xc + FRAME_W / 2, _y + FRAME_H / 2)


def revb_y(y):
    """A zone position (y) written for rev A, moved for rev B: below the cold slot by the strip, through the banks
    stretched by the rows' extra length, below them by all of it."""
    if y <= COLD_SLOT_Y + SLOT_W:
        return y
    a, b = REVA_BANK
    t = min(1.0, max(0.0, (y - a) / (b - a)))
    return y + STRIP + ROW_EXTRA * t
