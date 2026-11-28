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
VIA_IN_PAD = True                       # the FPGA's and eMMC's balls: filled, capped vias in pads
OUTLINE_DESC = "an 80 x 236 mm rectangle"
# JLCPCB 6-layer, 1.6 mm, ENIG, 5 boards: about $2 a board for the first 100 cm2 at their 6-layer base, rising to about
# $0.06 a cm2 a board on large panels (their quote page, 2026); via-in-pad filled and capped: free on 6+ layers by
# their notice, $0-40 kept as the range until the cart says
PCB_MODEL = dict(ref_price=60.0, ref_area_cm2=100.0, per_m2_low=300.0, per_m2_high=900.0, enig_extra=(0.0, 25.0),
                 via_in_pad=(0.0, 40.0))
ORIGIN = (25.0, 105.0)                  # the pod frame's (0, 0) on KiCad's page: the digital region's top edge (y -80) at 25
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
