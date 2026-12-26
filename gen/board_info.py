"""The board's identity, in one place: the schematic's title block, the silkscreen, the
release files and the firmware read it.  Every path a step reads or writes comes from here.
"""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

FAMILY = "DroneChirp"
NAME = "DroneChirp-ECP5"                # its files' name
TITLE = "DroneChirp-ECP5"               # what it calls itself
TAGLINE = "Two calibrated test signals from an ECP5-5G's 5 Gb/s transceivers, retimed, filtered and held at one temperature; powered from a drone"
REV = "A"
DATE = "2026-11-25"          # the design date; a release made before it is ordered is a DRAFT
AUTHORS = "Jason Gallicchio and Claude"
URL = "github.com/gallicchio/DroneChirp-ECP5"
LICENCE = "Hardware CERN-OHL-P-2.0, software MIT"

HW = os.path.join(ROOT, "hardware")
PCB = os.path.join(HW, NAME + ".kicad_pcb")
SCH = os.path.join(HW, NAME + ".kicad_sch")
CHECKS = os.path.join(HW, "checks")
NETLIST = os.path.join(CHECKS, "netlist.net")
RELEASE = os.path.join(ROOT, "mfg", "release")
IMAGE_PREFIX = ""
SCRATCH = os.path.join(ROOT, "build", NAME)
LIB = "DroneChirp"                      # the project library's nickname (hardware/lib/DroneChirp.*)
# the bare board, for mfg/cost_estimate.py (shared; the pod's 4-layer model where a field is missing)
# (Layout agent 10, 2026-11-27, P31) JLC08161H-7628 by default; DRONECHIRP_LAYERS=6 the JLC06161H-7628 (gen/stack.py)
PCB_LAYERS = 8 if os.environ.get("DRONECHIRP_LAYERS", "8") == "8" else 6
VIA_IN_PAD = True                       # filled, capped vias in pads: the FPGA's and eMMC's balls, and since 2026-12-24 any chip's (the owner: "Yes and
# yes." to 0.12 mm tracks and gaps "with more filled vias inside chip pads"; the smallest track and gap are gen/project.FINE).  Order as "Epoxy Filled & Capped"
OUTLINE_DESC = "an 80 x 236 mm rectangle with two shallow notches in its top edge, 14 x 1.5 mm at the XT30 and 19.2 x 1.28 mm at the RJ45"
# JLCPCB 6-layer, 1.6 mm, ENIG, 5 boards: about $2 a board for the first 100 cm2 at their 6-layer base, rising to about
# $0.06 a cm2 a board on large panels (their quote page, 2026); via-in-pad filled and capped: free on 6+ layers by
# their notice, $0-40 kept as the range until the cart says
PCB_MODEL = dict(ref_price=60.0, ref_area_cm2=100.0, per_m2_low=300.0, per_m2_high=900.0, enig_extra=(0.0, 25.0),
                 via_in_pad=(0.0, 40.0))
# The PCB's sheet (Layout agent 11, 2026-12-01; the owner: "Make the sheet of the PCB the correct size and move the PCB
# to fit just within the margins"): KiCad's page, where the board sits on it, and its title block, as ONE constant, by
# the rule both DroneChirp boards share (tools/board_frame.hug_sheet: the page hugs the whole drawing, 2 mm of air
# inside the frame, the title block below the board, each side rounded up to 5 mm, the outline's corner on a whole mm).
# gen/board.py makes a new board with it; `tools/translate_board.py IN OUT --sheet` moves a routed one to it;
# tools/pcb_check.py checks a board against it; `tools/translate_board.py --fit BOARD` prints the rule's numbers.
# - This board's whole drawing is 89.23 x 242.29 mm (the edge SMAs' bodies reach past the left and right edges): a
#   140 x 305 mm User page with the outline's top-left corner at (30, 17).
# - "origin" is where the generator's (0, 0) sits on the page.  On this board that is not the outline's corner: the
#   placement frame is the pod's, whose (0, 0) is the RF body's corner, 80 mm below the digital region's top edge
#   (gen/outline.DIG_Y0 = -80).  So the origin is (30, 17 + 80).
# - Until 2026-12-01 the corner was at (25, 25) and the origin at (25, 105) on an A4 page the board ran off
#   (gen/board.py asked pcbnew for an A3 page through PAGE_INFO, which KiCad 10's Python does not have, so the request
#   never took): tools/board_frame.py's design frame, in which every shared tool still reads any routed board.
SHEET = dict(paper="User", size=(140.0, 305.0), rule="hug", origin=(30.0, 97.0),
             title=TITLE, rev=REV, date=DATE, company=AUTHORS,
             comments=["One board: ECP5-5G, GNSS-timed chirp transmitter; 80 x 235.5 mm, 8 layers (JLC08161H-7628)",
                       LICENCE, "https://" + URL])
ORIGIN = SHEET["origin"]                # the placement frame's (0, 0) on KiCad's page
BUDGET = os.path.join(ROOT, "build", "budget.json")
FILTER = os.path.join(ROOT, "build", "filter_hb_switched.json")   # the high band as refitted round the band switches
                                                                    # (sim/filters_lb.py; sim/filters.py's unswitched fit is
                                                                    # build/filter_design.json, its starting point)
# tools/pcb_check.py (shared): parts whose pads without a net are expected, {ref: (how many, why)}.  The eMMC's footprint
# has all 153 JEDEC balls; its symbol names the 33 with a function (P6, the eleventh VSS, since 2026-11-25), and the other
# 120 are the package's NC/RFU balls, soldered for strength and left unconnected (the routing agent, 2026-11-25)
NO_NET_OK = {"U1505": (120, "the eMMC's JEDEC NC/RFU balls")}
# tools/launch_check.py (shared) in gerber mode: the gerbers' origin is the aux origin, the board's bottom-left corner
# (gen/board.py setup: P(0, outline.L)), so a board point's gerber y is BOARD_H - y with BOARD_H = outline.L (the pod's
# rule).  The digital region's negative y makes no difference: gerber y runs 0 to outline.L - DIG_Y0 = 235.5
BOARD_H = 155.5                         # = gen/outline.L (the routing agent, 2026-11-25)
# sim/pair_skew.py's lane match on this board (2026-12-25).  What must agree from lane to lane is the PHASE at which each flip-flop's clock samples
# its data; whole bits do not matter to the eye.  Lane 0's data less its clock is one bit (200 ps) more than lane 1's, by the lengths of the copper
# as laid, so output A plays each bit one clock later than its flip-flop would with lane 1's lengths.  That is a fixed number: each lane has a start
# position in steps of one bit (gateware/cores/datapath.py, laneN_start), and the loopback lag of each lane is measured after every reset, since the
# transceiver's own FIFO moves by whole words then (gateware/README.md, "The TX FIFO's latency changes at each TX reset").  Nothing sets the start
# position to undo it by default.  LANE_CORNER_PS: how far the difference may leave the whole bit over the range of the board's dielectric; it comes
# off the 80 ps that the budget leaves for the transceiver's lane skew and drift (docs/HANDOFF_ROUTING.md, "The lane match is a gate").
LANE_WHOLE_BITS = {"lane 0": 1}
LANE_CORNER_PS = 40.0

# The holes in the ground planes beside the In2 50 ohm lines (tools/launch_check.py, own_in2_gate; 2026-12-25).  The shared rule fails a line for one
# point 0.59 mm off its centre without ground on one plane; 0.3 % of the return charge stands there.  This board's own test adds up what all the holes
# along a net reflect: at most -25 dB to 5 GHz.  Its formula was checked against the 2D field solver (--check: an upper bound in 11 cases).
IN2_GATE = "tools/route_in2_gate.py"
