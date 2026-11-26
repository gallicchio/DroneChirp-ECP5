#!/usr/bin/env python3
"""The KiCad project file: design rules at least as strict as JLCPCB's for the JLC06161H-7628
6-layer stack-up (DroneChirp-ECP5; the pod's were for JLC04161H), the net classes, and the ERC settings.

    python3 gen/project.py      writes hardware/DroneChirp-TXR.kicad_pro and .kicad_dru

JLCPCB's limits for multilayer boards (capabilities page; ECP5-2ADC-2DAC gen/rules.py, the same stack-up, built and
working): track and space 0.09 mm, via 0.15 mm hole in a 0.25 mm pad, hole to hole 0.2 mm, copper to a routed edge
0.2 mm.  Ours are stricter everywhere but inside the FPGA's ball field, where the escape needs 0.1 mm and 0.3/0.15 mm
vias (the rule area BGA_FANOUT).  The RF class is the 50 ohm grounded coplanar line of
sim/rf_lines.py.
"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "sim"))
import board_info as BI
import rf_lines

LIMITS = {
    "min_clearance": 0.1,           # the BGA's escape only (rule area BGA_FANOUT); 0.15 elsewhere by the classes
    "min_track_width": 0.1,
    "min_via_diameter": 0.3,        # 0.3/0.15 in the ball field; 0.45/0.25 elsewhere
    "min_through_hole_diameter": 0.15,
    "min_via_annular_width": 0.075,
    "min_microvia_diameter": 0.3,
    "min_microvia_drill": 0.1,
    "min_hole_clearance": 0.2,
    "min_hole_to_hole": 0.25,
    "min_silk_clearance": 0.0,
    "min_text_height": 0.8,
    "min_text_thickness": 0.15,
    "min_copper_edge_clearance": 0.3,
    "min_connection": 0.0,
    "min_resolved_spokes": 1,
    "solder_mask_clearance": 0.0,
    "solder_mask_min_width": 0.0,
}

# name, track, clearance, via dia, via drill, diff-pair width, diff-pair gap
CLASSES = [
    ("Default", 0.15, 0.15, 0.45, 0.25, 0.15, 0.15),
    # 50 ohm CPWG on L1 over L2: the analog chain from each balun to its SMA, the reference input, the monitors
    ("RF", rf_lines.RF_W, 0.15, 0.45, 0.25, rf_lines.RF_W, rf_lines.RF_GAP),
    # 100 ohm pairs: TX0/TX1 in, RX0/RX1 back, the 3.75 GHz clocks, the flip-flops' outputs, REFCLK, P2C_CLK
    ("DIFF", rf_lines.DIFF_W, 0.15, 0.45, 0.25, rf_lines.DIFF_W, rf_lines.DIFF_GAP),
    ("Power", 0.5, 0.15, 0.6, 0.3, 0.5, 0.2),             # the 3.3 V and 2.5 V rails
    ("Power_5V", 0.8, 0.15, 0.6, 0.3, 0.8, 0.2),          # +5V: up to 2.6 A (pours carry the bulk)
    ("Heater", 0.6, 0.15, 0.6, 0.3, 0.6, 0.2),            # each heater string: 0.5 A (five 1.5 ohm)
    ("GND", 0.5, 0.15, 0.6, 0.3, 0.5, 0.2),
    # DroneChirp-ECP5's digital region (ECP5-2ADC-2DAC gen/rules.py: the same stack, the same parts)
    ("Power_VIN", 1.5, 0.2, 0.8, 0.4, 1.5, 0.2),          # the drone's 7-26 V: up to 4 A, 0.2 mm for 30 V
    ("Power_Heat", 1.0, 0.15, 0.6, 0.3, 1.0, 0.2),        # +5V_HEAT: 2.0 A (9 W cap at 4.5 V)
    ("Core", 0.6, 0.15, 0.6, 0.3, 0.6, 0.2),              # +1V2 (core, 1 A) and the SerDes' rails
    ("HS", 0.127, 0.15, 0.45, 0.25, 0.127, 0.15),         # SDRAM, RGMII, the microSD at 50 MHz
    ("USB", 0.2, 0.15, 0.45, 0.25, 0.2, 0.15),            # 90 ohm differential (ECP5-2ADC-2DAC's)
    ("MDI", 0.2, 0.15, 0.45, 0.25, 0.2, 0.2),             # 100 ohm differential, PHY to the jack's magnetics
]
PATTERNS = [
    ("GND", "GND"),
    # (a sheet's own nets are named "/<sheet>/<net>": each pattern takes the name after the last "/")
    # (layout agent 6, 2026-11-26) VIN_EN and VIN_OV are U1301's EN/OV divider taps (a few volts, microamps): signals,
    # not the input path; at Power_VIN's 0.2 mm clearance their lines could not pass between the divider rows (la6_t3)
    ("Power_VIN", "/(^|/)(VIN_(F|CD|DVDT|RAW)|\\+VIN)/"), ("Power_Heat", "/(^|/)(\\+5V_HEAT|ISNS_HEAT)/"),
    ("Core", "/^\\+1V2/"), ("Core", "/(^|/)ISNS_(1V2|VCCA)/"),
    ("HS", "/(^|/)SDRAM_/"), ("HS", "/(^|/)ETH_(TX|RX)/"), ("HS", "/(^|/)SD_(CLK|CMD|D[0-3])(_J)?$/"),
    # (the pairs by their netlist names: USB_DM/USB_DP and their _F sides, the PHY's MDI0_P..MDI3_N; "FTDI_D" had matched
    # FTDI_DTR_N and "ETH_MDI" the management line ETH_MDIO, and no pair)
    ("USB", "/(^|/)USB_D[MP](_F)?$/"), ("MDI", "/(^|/)MDI[0-3]_[PN]$/"),
    ("Power_5V", "/^\\+5V/"),
    ("Power", "/^\\+3V3/"), ("Power", "/^\\+2V5/"), ("Power", "VIO"),
    ("Heater", "/^HEAT[123]_(H|C)/"),
    # DroneChirp-ECP5: this board's strings, 0.5 A each (board agent, 2026-11-25): the emitter nodes and the BCP56s'
    # collectors (the pod's names above match none of them)
    ("Heater", "/(^|/)HEAT[1-4]_I$/"), ("Heater", "/^Net-\\(Q50[1-4]-C\\)$/"),
]
# The RF and DIFF classes bind their nets by name: gen/board.py lists the nets it lays as lines
# (build/netclasses.json), and the project is written again once it exists (CLAUDE_PCB.md section 10, gate 20).
CLASSES_JSON = os.path.join(BI.ROOT, "build", "netclasses.json")


def class_patterns():
    if not os.path.exists(CLASSES_JSON):
        return []
    named = json.load(open(CLASSES_JSON))
    return [(c, n) for c in ("RF", "DIFF") for n in named.get(c, [])]


DRU = '''(version 1)
# Written by gen/project.py.  Edit that, not this.
# DroneChirp-ECP5: inside the FPGA's and the eMMC's ball fields (the rule areas BGA_FANOUT, gen/board.rule_areas, over
# their bodies) JLCPCB accepts 3.5 mil and the escapes need 0.1 mm (gen/bga.py), with 0.3/0.15 mm vias in the pads
# (ECP5-2ADC-2DAC's gen/rules.py, the same stack-up, built and working).
(rule "BGA fanout"
    (constraint track_width (min 0.1mm))
    (constraint clearance (min 0.1mm))
    (condition "A.intersectsArea('BGA_FANOUT')"))
# The USB-C receptacle's locating pegs (NPTH) sit 0.19 mm from its own shell and ground pads (GCT's land pattern, as on
# ECP5-2ADC-2DAC: its gen/rules.py has the same rule for its J501/J502)
(rule "USB-C pegs to their own pads"
    (constraint hole_clearance (min 0.15mm))
    (condition "A.memberOfFootprint('J1201') && B.memberOfFootprint('J1201')"))
(rule "via-in-pad under the BGA"
    (constraint hole_size (min 0.15mm))
    (constraint via_diameter (min 0.3mm))
    (condition "A.Type == 'Via' && A.intersectsArea('BGA_FANOUT')"))
# (no silk_clearance rule: KiCad 10 then reports every designator against Fab text and
#  courtyards as a silkscreen overlap; its built-in silk checks stay on)
# The 50 ohm lines' CPWG gap: the ground pour keeps %.2f mm from every RF track and pad.
(rule "CPWG gap"
    (constraint clearance (min %.2fmm))
    (condition "A.NetClass == 'RF' && B.Type == 'Zone'"))
# The 100 ohm pairs are edge-coupled microstrip: the pour keeps further off so they are not coplanar.
(rule "Pair to pour"
    (constraint clearance (min %.2fmm))
    (condition "A.NetClass == 'DIFF' && B.Type == 'Zone'"))
# The SMA launches (review B, Prompt 31): the centre pin keeps no copper ring on the inner and back layers
# (gen/footprints.sma), and the planes there stay 1.35 mm from its 1.3 mm hole, a 4 mm antipad, so the
# pin's capacitance to ground through the board is a small fraction of what a 2.5 mm antipad allowed.
(rule "SMA launch antipad, inner"
    (constraint hole_clearance (min 1.35mm))
    (condition "A.Pad_Type == 'Through-hole' && A.NetClass == 'RF' && B.Type == 'Zone'")
    (layer inner))
(rule "SMA launch antipad, back"
    (constraint hole_clearance (min 1.35mm))
    (condition "A.Pad_Type == 'Through-hole' && A.NetClass == 'RF' && B.Type == 'Zone'")
    (layer "B.Cu"))
# Rev B: the RF360 B8666's own land pattern (1.7 x 1.3 mm, 10 pads) leaves 0.0625 mm between its ground and signal
# pads; gen/footprints trims it to 0.1025 mm, JLCPCB's minimum being 0.1 mm.  Between that part's own pads only.
(rule "B8666 pad to pad"
    (constraint clearance (min 0.10mm))
    (condition "A.Type == 'Pad' && B.Type == 'Pad' && @B8666_A@ && @B8666_B@"))
# (2026-11-24: its condition had been "A.Parent == B.Parent && A.Parent.Value == 'B8666'", which KiCad cannot read: it
# dropped this whole file, so the CPWG gap, the pair-to-pour gap and the SMA antipads above were never applied either,
# and every pour was filled 0.2 mm from the 50 ohm lines instead of 0.25.)  The planned line's 0.6 mm neck into ANT (1)
# and CELL (9) is the pad's own 0.25 mm width along the pad's axis, away from the part: it comes no nearer the ground
# bar beside it than the pad does, 0.1025 mm.  Tracks to a B8666's pads only.
(rule "B8666 necks"
    (constraint clearance (min 0.10mm))
    (condition "A.Type == 'Track' && B.Type == 'Pad' && @B8666_B@"))
''' % (rf_lines.RF_GAP, rf_lines.RF_GAP, rf_lines.DIFF_POUR)
# the B8666s by reference (row C's notch SAWs: gen/levels.row_items numbers them FL<channel>3<index>; since 2026-11-24
# chains C-6 and C-7, three a row, FL?301-FL?303, the LFCG-1800+ FL?304; row D's integrated parts are FL?401 (the
# LFCV-1450+, since 2026-11-25) and FL?402 (its LFCG-1800+), with no rule of their own: PL-307's and PL-429's gaps are
# over the board's 0.1 mm): KiCad's rules name a footprint only by memberOfFootprint()
B8666_REFS = ["FL?301", "FL?302", "FL?303"]
DRU = DRU.replace("@B8666_A@", "(" + " || ".join("A.memberOfFootprint('%s')" % r for r in B8666_REFS) + ")").replace(
    "@B8666_B@", "(" + " || ".join("B.memberOfFootprint('%s')" % r for r in B8666_REFS) + ")")


def write(hw):
    path = os.path.join(hw, BI.NAME + ".kicad_pro")
    pro = {}
    if os.path.exists(path):
        try:
            pro = json.load(open(path))
        except Exception:
            pro = {}
    pro["meta"] = {"filename": BI.NAME + ".kicad_pro", "version": 3}
    board = pro.setdefault("board", {})
    ds = board.setdefault("design_settings", {})
    ds.setdefault("defaults", {})
    ds["rules"] = LIMITS
    sev = ds.setdefault("rule_severities", {})
    for k in ("silk_over_copper", "silk_overlap", "silk_edge_clearance", "text_height", "text_thickness",
              "copper_edge_clearance", "holes_co_located", "solder_mask_bridge", "courtyards_overlap",
              "duplicate_footprints", "missing_footprint", "extra_footprint", "unresolved_variable",
              "net_conflict", "invalid_outline", "malformed_outline", "through_hole_pad_without_hole",
              "lib_footprint_mismatch"):
        sev[k] = "error"
    for k in ("lib_footprint_issues", "footprint_symbol_mismatch", "footprint_type_mismatch", "padstack"):
        sev[k] = "ignore"
    sev["isolated_copper"] = "warning"
    ds["drc_exclusions"] = []
    net = pro.setdefault("net_settings", {})
    net["classes"] = [{"name": n, "track_width": tw, "clearance": cl, "via_diameter": vd, "via_drill": vdr,
                       "diff_pair_width": dw, "diff_pair_gap": dg, "diff_pair_via_gap": dg, "bus_width": 12,
                       "wire_width": 6, "line_style": 0, "microvia_diameter": 0.3, "microvia_drill": 0.1,
                       "pcb_color": "rgba(0, 0, 0, 0.000)", "schematic_color": "rgba(0, 0, 0, 0.000)",
                       "priority": 2147483647 if n == "Default" else 0, "tuning_profile": ""}
                      for n, tw, cl, vd, vdr, dw, dg in CLASSES]
    net["netclass_patterns"] = [{"netclass": c, "pattern": p} for c, p in PATTERNS + class_patterns()]
    net.setdefault("meta", {"version": 4})
    sch = pro.setdefault("schematic", {})
    sch.setdefault("meta", {"version": 1})
    erc = sch.setdefault("erc", {})
    erc.setdefault("rule_severities", {})
    pro.setdefault("libraries", {"pinned_footprint_libs": [], "pinned_symbol_libs": []})
    pro.setdefault("pcbnew", {"last_paths": {}, "page_layout_descr_file": ""})
    pro.setdefault("sheets", [])
    pro["text_variables"] = {"REV": BI.REV, "DATE": BI.DATE}
    with open(path, "w") as f:
        json.dump(pro, f, indent=2)
    with open(os.path.join(hw, BI.NAME + ".kicad_dru"), "w") as f:
        f.write(DRU)
    return path


if __name__ == "__main__":
    print(write(BI.HW))
