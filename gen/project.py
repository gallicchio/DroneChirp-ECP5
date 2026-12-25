#!/usr/bin/env python3
"""The KiCad project file: design rules at least as strict as JLCPCB's for the JLC08161H-7628 8-layer stack-up
(DroneChirp-ECP5 since 2026-11-27, parity P31; gen/stack.py, DRONECHIRP_LAYERS=6 the JLC06161H-7628 it was built on until
then; the pod's were for JLC04161H), the net classes, and the ERC settings.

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
import stack as ST

# The smallest track and gap outside the ball fields: 0.12 mm since 2026-12-24; it was 0.15 mm.  The owner was asked "may tracks and gaps go down to
# 0.12 mm (now 0.15), with more filled vias inside chip pads?" and answered "Yes and yes." (2026-12-24).  JLCPCB makes 0.09 mm on 8 layers, and its
# price of 2026-12-01 was read for 0.10-0.12 mm with filled and capped vias (mfg/price_check_8layer/), so it costs nothing more.  Keep 0.15 mm or more where nothing
# forces less: gen/'s own steps still lay 0.15 mm; tools/route_onenet/one.py goes down to FINE for the last nets.
FINE = 0.12

LIMITS = {
    "min_clearance": 0.1,           # the BGA's escape only (rule area BGA_FANOUT); FINE or more elsewhere by the classes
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
    # (E7, 2026-12-18) KiCad's connection_width at the pod's 0.127 mm (its gen/project.py since 60db4db, after C447.1's
    # 0.064 mm neck): same-net copper narrower than this where the current crosses (a track end short of a pad's or a
    # via's middle, two vias' overlap, a pour's pinch) is a DRC item; the BGA escapes' and their exit lines' own 0.1 mm
    # by the "BGA escapes and exits" rule below (E7b: over BGA_EXITS, gen/board.rule_areas).  The routing steps read none of it (no gen/ code reads min_connection or runs KiCad's DRC,
    # and pcbnew's zone fill hashes the same at 0.0 and 0.127 on la12q_v6h): only the checks see it.
    # tools/route_fix_necks.py clears the items it can and lists the rest.  FINE since 2026-12-24, as the smallest track.
    "min_connection": FINE,
    "min_resolved_spokes": 1,
    "solder_mask_clearance": 0.0,
    "solder_mask_min_width": 0.0,
}

# name, track, clearance, via dia, via drill, diff-pair width, diff-pair gap.  The 50 ohm lines, the pairs, USB, MDI and the drone's input (25 V) keep
# 0.15 mm from everything; the slow signals and the low-voltage supplies may come as near as FINE.
CLASSES = [
    ("Default", 0.15, FINE, 0.45, 0.25, 0.15, 0.15),
    # 50 ohm CPWG on L1 over L2: the analog chain from each balun to its SMA, the reference input, the monitors
    ("RF", rf_lines.RF_W, 0.15, 0.45, 0.25, rf_lines.RF_W, rf_lines.RF_GAP),
    # 100 ohm pairs: TX0/TX1 in, RX0/RX1 back, the 3.75 GHz clocks, the flip-flops' outputs, REFCLK, P2C_CLK
    ("DIFF", rf_lines.DIFF_W, 0.15, 0.45, 0.25, rf_lines.DIFF_W, rf_lines.DIFF_GAP),
    ("Power", 0.5, FINE, 0.6, 0.3, 0.5, 0.2),             # the 3.3 V and 2.5 V rails
    ("Power_5V", 0.8, FINE, 0.6, 0.3, 0.8, 0.2),          # +5V: up to 2.6 A (pours carry the bulk)
    ("Heater", 0.6, FINE, 0.6, 0.3, 0.6, 0.2),            # each heater string: 0.5 A (five 1.5 ohm; 0.6 A with the 1.2 ohm option)
    ("GND", 0.5, FINE, 0.6, 0.3, 0.5, 0.2),
    # DroneChirp-ECP5's digital region (ECP5-2ADC-2DAC gen/rules.py: the same stack, the same parts)
    # the drone's 6-25.2 V (2S sagging to 6S full, docs/POWER_BUDGET.md): up to 4.5 A.  Clearance 0.15 mm (coordinator,
    # 2026-11-27): IPC-2221B Table 6-1, B2 (external conductors, uncoated, to 3050 m), 16-30 V asks 0.1 mm; the 0.2 mm
    # carried over from ECP5-2ADC-2DAC was not derived, and it bound nothing until the patterns were fixed (it then
    # failed U1302's own 0.15 mm pin gaps and three router-laid 0.17-0.195 mm gaps on wb_r1)
    ("Power_VIN", 1.5, 0.15, 0.8, 0.4, 1.5, 0.2),
    ("Power_Heat", 1.0, FINE, 0.6, 0.3, 1.0, 0.2),        # +5V_HEAT: 2.0 A (9 W cap at 4.5 V)
    ("Core", 0.6, FINE, 0.6, 0.3, 0.6, 0.2),              # +1V2 (core, 1 A) and the SerDes' rails
    # the converters' switch nodes, up to 2.7 A (a reviewer's finding, 2026-12-24: no pattern named them, so they fell to
    # Default and the router gave B5_SW one 0.2 mm track).  gen/board.switch_areas lays a filled area on each
    ("Switch", 0.8, FINE, 0.6, 0.3, 0.8, 0.2),
    ("HS", 0.127, FINE, 0.45, 0.25, 0.127, 0.15),         # SDRAM, RGMII, the microSD at 50 MHz
    ("USB", 0.2, 0.15, 0.45, 0.25, 0.2, 0.15),            # 90 ohm differential (ECP5-2ADC-2DAC's)
    ("MDI", 0.2, 0.15, 0.45, 0.25, 0.2, 0.2),             # 100 ohm differential, PHY to the jack's magnetics
]
# KiCad anchors a net class pattern to the whole net name, sheet path included, and reads it as a wildcard (* and ?),
# or as a regular expression only when written ^...$: a "/regex/" never matches.  (Layout agent 9, 2026-11-27, from the
# pod release agent's finding: on this board every class below but GND had resolved to Default in kicad-cli's DRC since
# it was written, shown by probe rules on wb_r1 (build/la9/netclass/); the wildcards bind exactly the nets the old
# regexes meant, checked against the netlist, and no net matches two classes.)  A sheet's own nets are "/<sheet>/<net>",
# hence the "*/".
PATTERNS = [
    ("GND", "GND"),
    # (layout agent 6, 2026-11-26) VIN_EN and VIN_OV are U1301's EN/OV divider taps (a few volts, microamps): signals,
    # not the input path; at Power_VIN's 0.2 mm clearance their lines could not pass between the divider rows (la6_t3)
    ("Power_VIN", "+VIN"), ("Power_VIN", "+VIN_BUCK"), ("Power_VIN", "*/VIN_F"), ("Power_VIN", "*/VIN_CD"),
    ("Power_VIN", "*/VIN_DVDT"), ("Power_VIN", "*/VIN_RAW"),
    ("Power_Heat", "+5V_HEAT"), ("Power_Heat", "+5V_HEAT_BUCK"), ("Power_Heat", "*/ISNS_HEAT"),
    ("Switch", "*/B5_SW"), ("Switch", "*/B3_SW"), ("Switch", "*/C_SW"), ("Switch", "*/H5_SW"), ("Switch", "*/PHY_REG_OUT"),
    ("Core", "+1V2*"), ("Core", "*/ISNS_1V2"), ("Core", "*/ISNS_VCCA"),
    ("HS", "*/SDRAM_*"), ("HS", "*/ETH_TX*"), ("HS", "*/ETH_RX*"),
    ("HS", "*/SD_CLK"), ("HS", "*/SD_CMD"), ("HS", "*/SD_D?"), ("HS", "*/SD_CLK_J"), ("HS", "*/SD_CMD_J"),
    ("HS", "*/SD_D?_J"),
    # (the pairs by their netlist names: USB_DM/USB_DP and their _F sides, the PHY's MDI0_P..MDI3_N; "FTDI_D" had matched
    # FTDI_DTR_N and "ETH_MDI" the management line ETH_MDIO, and no pair)
    ("USB", "*/USB_DM"), ("USB", "*/USB_DP"), ("USB", "*/USB_DM_F"), ("USB", "*/USB_DP_F"),
    ("MDI", "*/MDI?_P"), ("MDI", "*/MDI?_N"),
    ("Power_5V", "+5V"), ("Power_5V", "+5V_BUCK"),
    ("Power", "+3V3*"), ("Power", "+2V5*"), ("Power", "VIO"),
    # DroneChirp-ECP5: this board's strings, 0.5 A each, 0.6 A with DRONECHIRP_HEATER=1r2 (board agent, 2026-11-25): the emitter nodes and the BCP56s'
    # collectors (the pod's HEAT[123]_H/C names match none of them)
    ("Heater", "*/HEAT?_I"), ("Heater", "Net-(Q50?-C)"), ("Heater", "Net-(Q50?-D)"),
    # (Schematic agent 4, netlist rp15, the rules audit's net-class finding, 2026-12-01; agreed with ECP5 layout agent 12)
    # five rails that sat in Default; VBUS / VBUS_S carry up to 3 A from a USB-C charger (+5V's class)
    ("Power", "+1V0_PHY"), ("Power", "+1V8_FTDI"), ("Power", "+2V8_GNSS"),
    ("Power_5V", "*/VBUS"), ("Power_5V", "*/VBUS_S"),
    # each regulator's output up to its current-sense shunt carries the whole rail: the rail's class (ISNS_1V2 / VCCA
    # are Core's and ISNS_HEAT is Power_Heat's above)
    ("Power_5V", "*/ISNS_5V_BUCK"), ("Power_5V", "*/ISNS_5V"),
    ("Power", "*/ISNS_3V3"), ("Power", "*/ISNS_2V5"), ("Power", "*/ISNS_SMP"), ("Power", "*/ISNS_DLY"),
    ("Power", "*/ISNS_PLL"), ("Power", "*/ISNS_RF"), ("Power", "*/ISNS_CML"), ("Power", "*/ISNS_GNSS"),
    # the heater strings' four inner nodes a group (rp15 names them HEATn_S1..S4 on the heat sheet; not HEATn_SET)
    ("Heater", "*/HEAT?_S?"),
    # (rp16, ECP5 layout agent 12's gates helper) the eMMC's lines with the SDRAM, RGMII and SD lines; EMMC_VDDI (its
    # internal regulator's 1 uF) is not a line and stays out
    ("HS", "*/EMMC_CLK"), ("HS", "*/EMMC_CLK_J"), ("HS", "*/EMMC_CMD"), ("HS", "*/EMMC_CMD_J"), ("HS", "*/EMMC_D?"),
    ("HS", "*/EMMC_D?_J"), ("HS", "*/EMMC_RST_N"), ("HS", "*/EMMC_RST_N_J"),
]
# The RF and DIFF classes bind their nets by name: gen/board.py lists the nets it lays as lines
# (build/netclasses.json), and the project is written again once it exists (CLAUDE_PCB.md section 10, gate 20).
CLASSES_JSON = os.path.join(BI.ROOT, "build", "netclasses.json")


def class_patterns():
    if not os.path.exists(CLASSES_JSON):
        return []
    named = json.load(open(CLASSES_JSON))
    return [(c, n) for c in ("RF", "DIFF") for n in named.get(c, [])]


# The pairs' fill gap, "Pair to pour" (Layout agent 9, 2026-11-27, the coordinator's derivation; it had been
# rf_lines.DIFF_POUR's 0.35 mm, never derived, and bound no net until write_classes wrote DIFF).  2D solves as built at
# 1 GHz, Zdiff against the fill's gap p from the pair's outer edges (sim/em_lib/data/lines_JLC0[68]161H-7628.json, tag
# pour_*; sim/em_lib/stacks.py pour-table):
#   F/B, 0.20 mm legs at 0.15 (the pair router's width, 87 % of the outer pair length on wb_r1): 90.4 (p 0.10), 94.2
#     (0.15), 96.1 (0.20), 97.1 (0.25), 98.0 (0.35), 98.7 (no fill): a fill only lowers it, so no gap gives 100 ohm;
#   F/B, 0.15 mm legs (the fallback width): 100 ohm at p 0.107; 103.6 (0.15), 105.8 (0.20), 108.0 (0.35);
#   8 layers, In2/In5, the 0.12 / 0.15 pair: 100 ohm at p 0.195 (100.1 at 0.20, 101.0 at 0.35);
#   6 layers, In2/In3, the routed 0.15-0.22 mm legs: 78.6-97.1 ohm at any p (the fill moves it 3-6 ohm; the width sets it).
# 0.20 mm: on the outer layers the two routed widths' worst deviation is least near there (96.1 / 105.8, both within
# +-6 %), and it is the 8-layer stripline's 100 ohm gap.  F/B are the same solve on both stacks.
PAIR_POUR = 0.20

DRU = '''(version 1)
# Written by gen/project.py.  Edit that, not this.
# The narrowest track outside the ball fields and their exits (the owner's 0.12 mm of 2026-12-24, gen/project.FINE; the board setup's own minimum is the
# escapes' 0.1 mm).  A later rule wins in KiCad, so the ball fields' rule below stays in force there.
(rule "Smallest track"
    (constraint track_width (min 0.12mm))
    (condition "A.Type == 'Track' && !A.intersectsArea('BGA_EXITS')"))
# DroneChirp-ECP5: inside the FPGA's and the eMMC's ball fields (the rule areas BGA_FANOUT, gen/board.rule_areas, over
# their bodies) JLCPCB accepts 3.5 mil and the escapes need 0.1 mm (gen/bga.py), with 0.3/0.15 mm vias in the pads
# (ECP5-2ADC-2DAC's gen/rules.py, the same stack-up, built and working).
(rule "BGA fanout"
    (constraint track_width (min 0.1mm))
    (constraint clearance (min 0.1mm))
    (condition "A.intersectsArea('BGA_FANOUT')"))
# The board setup's min_connection (0.127 mm) at the escapes' own 0.1 mm over the ball fields and the band round them
# where the escapes end and their exit lines run (BGA_EXITS, gen/board.rule_areas: BGA_FANOUT grown 5 mm; gen/bga.W,
# gen/routes.exit_stacks), for tracks, vias and pads; the pours keep 0.127.  (E7: without it KiCad reads 144 of
# la12q_v6h's 162 items on the escapes; E7b: 77 of rp18's first route's 99 on the exit lines past BGA_FANOUT.)
(rule "BGA escapes and exits"
    (constraint connection_width (min 0.1mm))
    (condition "A.Type != 'Zone' && A.intersectsArea('BGA_EXITS')"))
@INNER@# U1302 (the drone input's INA226 shunt monitor): its pads 0.15 mm apart (as DRC measures them), +VIN, +VIN_BUCK and
# GND side by side (coordinator, 2026-11-27: a footprint rule at the part's own pin gap, as for the USB-C pegs)
(rule "U1302 pin to pin"
    (constraint clearance (min 0.15mm))
    (condition "A.memberOfFootprint('U1302') && B.memberOfFootprint('U1302')"))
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
# The pairs' fill gap, derived from the 2D solves (sim/em_lib/stacks.py --set pour; gen/project.py's PAIR_POUR).
(rule "Pair to pour"
    (constraint clearance (min %.2fmm))
    (condition "A.NetClass == 'DIFF' && B.Type == 'Zone'"))
# The SMA launches (review B, Prompt 31): the centre pin keeps no copper ring on the inner and back layers
# (gen/footprints.sma), and the planes there stay 1.35 mm from its 1.3 mm hole, a 4 mm antipad, so the
# pin's capacitance to ground through the board is a small fraction of what a 2.5 mm antipad allowed.
(rule "SMA launch antipad, inner"
    (constraint hole_clearance (min 1.35mm))
    (condition "A.Pad_Type == 'Through-hole' && A.NetClass == 'RF' && B.Type == 'Zone' && @SMAS@")
    (layer inner))
(rule "SMA launch antipad, back"
    (constraint hole_clearance (min 1.35mm))
    (condition "A.Pad_Type == 'Through-hole' && A.NetClass == 'RF' && B.Type == 'Zone' && @SMAS@")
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
''' % (rf_lines.RF_GAP, rf_lines.RF_GAP, PAIR_POUR)
# the B8666s by reference (row C's notch SAWs: gen/levels.row_items numbers them FL<channel>3<index>; since 2026-11-24
# chains C-6 and C-7, three a row, FL?301-FL?303, the LFCG-1800+ FL?304; row D's integrated parts are FL?401 (the
# LFCV-1450+, since 2026-11-25) and FL?402 (its LFCG-1800+), with no rule of their own: PL-307's and PL-429's gaps are
# over the board's 0.1 mm): KiCad's rules name a footprint only by memberOfFootprint()
B8666_REFS = ["FL?301", "FL?302", "FL?303"]
# (Layout agent 10, 2026-11-27, P31) the inner signal layers' own geometries on 8 layers (sim/em_lib/stacks.py's 2D
# solves, as built): the In2/In5 50 ohm stripline 0.17 mm (0.28 mm over a slot bridge, where In3-In6 are cut: gen/routes
# lays it) and the 100 ohm pairs 0.12 / 0.15 mm (the F/B pairs keep the class's 0.20 / 0.15).  Preferred values only
# (opt): the BGA escapes' 0.1 mm and the planned copper's own widths stay legal
INNER8 = """# The inner layers' controlled geometries on JLC08161H-7628 (gen/stack.py; sim/em_lib/stacks.py's 2D solves).
(rule "Pairs on the inner layers"
    (layer inner)
    (constraint track_width (opt %.2fmm))
    (constraint diff_pair_gap (opt %.2fmm))
    (condition "A.NetClass == 'DIFF'"))
(rule "50 ohm on the inner layers"
    (layer inner)
    (constraint track_width (opt %.2fmm))
    (condition "A.NetClass == 'RF'"))
""" % (ST.PAIR_INNER[0], ST.PAIR_INNER[1], ST.W_IN2_50) if ST.L8 else ""
# (Layout agent 10, 2026-11-27) the SMA antipad rules by the SMAs' references (rf_launch.LAUNCH_SMAS): the TX2 MMCX
# direct ports' lines joined the RF class for their CPWG gap, and their pins have their own 1.6 mm voids (rf_launch)
import rf_launch as _RFL
DRU = DRU.replace("@SMAS@", "(" + " || ".join("A.memberOfFootprint('%s')" % r for r in _RFL.LAUNCH_SMAS) + ")")
DRU = DRU.replace("@INNER@", INNER8).replace("@B8666_A@", "(" + " || ".join("A.memberOfFootprint('%s')" % r for r in B8666_REFS) + ")").replace(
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
