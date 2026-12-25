#!/usr/bin/env python3
"""FABRICATION_NOTES.txt for a release folder: JLCPCB's order form as a list, field by field in the order the web form
shows them, each with the value to pick for THIS board, and what goes with the order.

    python3 mfg/fab_notes.py [--release DIR] [--board PCB] [--label TEXT]
                                    (default: mfg/release/ and the board in hardware/; mfg/make_release.py calls write())

(2026-12-01, the audit against CLAUDE_PCB.md section 8: the release wrote four "Order settings" bullets and nothing
else, so the form's defaults -- OSP, a 0.3 mm smallest via, no stack-up, Economic one-sided assembly -- were one tired
upload away.)  Jason, 2026-10-09: "To minimize error when I upload (over and over as we make changes)" and "so that I
don't accidentally pick up on the Default setting in a late-night or office-hours-is-about-to-start rush".

What it writes into the release folder:

- FABRICATION_NOTES.txt.  It opens with the form (PCB; PCB Specifications; High-spec Options; PCB Assembly and its
  advanced options).  A line marked ">>" is not JLCPCB's default and names the default to avoid; a line marked "!!"
  waits on a person.  Every dialog the form raises has its own line where it appears.  Then the board as read, the
  impedance table, the parts excluded from assembly, the files, and what a person must decide.
- IMPEDANCE_TABLE.txt, also put into the Gerber zip, when the order asks for impedance control ("+-10%" obliges a
  table: which nets, layer, width, gap, reference layer, target; without it the order waits on an engineering question).
- excluded_from_assembly.csv: the netlist's DNP parts (and, on a --production release, the parts left off it).

Nothing about a board is typed here.  Three sources:

- COMPUTED from the board file and the release: the size (the Edge.Cuts outline), the copper layers, the smallest via
  and so the form's "Min via hole size/diameter" option, the via holes that cut component pads and so the "Via Covering"
  value, the connectors that overhang or straddle an edge, which sides carry placed parts and how many, the BOM's
  lines, the track widths and gaps of each impedance row and the pour's distance as filled.
- The design's own tables: sim/em_lib/stacks.py (the stack-up's layers and its line geometries), sim/rf_lines.py and
  the released .kicad_pro's net classes (cross-checked against it), sim/pair_skew.py (which nets are pairs).
- The board's own CHOICES, from one optional dict gen/board_info.ORDER (ORDER_DEFAULTS below for a board with none).

JLCPCB's form is as it was on 2026-12-24 (~/pcbs/ai-pcb-design's tools/order_form/, read from Jason's screenshots of that
day; tools/check_order_notes.py holds the notes to it line by line).  The form changes: when Jason sends a screenshot, update FORM, JLC_DEFAULTS and FORM_DATE.
The board is read as text only (never opened with pcbnew or kicad-cli), so this can run on any copy.
"""
import collections, csv, datetime, fnmatch, hashlib, importlib.util, json, math, os, re, sys, textwrap, zipfile
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for p in (os.path.join(ROOT, "tools"), os.path.join(ROOT, "gen")):
    sys.path.insert(0, p)
import board_info as BI
from sexp import parse, kids, kid, val

FORM_DATE = "2026-12-24"
FORM_ORDER_DATE = "2026-12-24"           # the field order below follows Jason's screenshots of this day, as
                                         # tools/check_order_notes.py holds them (and checks the written notes)
WIDTH = 160                              # the notes' lines; a longer reason continues under its own column

# The board's own choices and their defaults (gen/board_info.ORDER overrides any of them).  None: decided from the board.
ORDER_DEFAULTS = dict(
    pcb_qty=5, pcba_qty=2,               # "he orders 5 PCBs and assembles 2" (CLAUDE_PCB.md section 8)
    product_type="Industrial/Consumer electronics",
    thickness="1.6mm", color="Green", silkscreen="White",
    material="FR4 TG170",                # High-Tg: two lead-free reflows on a multilayer board (JLCPCB multilayer guide)
    surface_finish="ENIG", gold_thickness='1 U"',   # the rules' finish for fine pitch, two sides or through-hole parts
    outer_copper="1 oz", inner_copper="0.5 oz",
    stackup=None,                        # None: the design's stack table's name for this board, else JLC<nn>161H-7628
    impedance_control=None,              # None: "+-10%" when the stack table gives line geometries, else "No requirement"
    impedance_for=("single", "pairs"),   # which rows the order binds JLCPCB to: the 50 ohm lines, the 100 ohm pairs
    impedance_note="If your own calculation needs another width or gap for a CONTROLLED row, send the proposed value "
                   "as an engineering question before changing it.  Change nothing else on any layer.",
    pcba_type=None,                      # None: Standard when the order has two sides or a specified stack-up
    depanel="Yes",                       # as ECP5-2ADC-2DAC's order (2026-10-09, $2.32): the boards come without rails
    edge_note="",                        # what holds the board by its edges, if anything does (the enclosure): one clause
    why={},                              # {form field: reason} in place of the generic one
    form={},                             # {form field: (value, reason)}: any other field of the form, set outright
    accepted=[],                         # [(text an item for a person contains, why it is accepted for this release)]:
                                         # the notes state it under ACCEPTED, not as open.  Quote the figure in the text
                                         # (a solve's ohms, a count), so that a changed figure is open again
)
TARGET_SINGLE, TARGET_PAIR = 50, 100     # ohm: what the stack table's "w50" and "pair" entries are solved for

# JLCPCB's form, field by field IN THE FORM'S OWN ORDER: (section, field, value, reason).  <name> is filled in fill().
# A field whose name starts with two spaces is a dialog or a notice the form raises at that point.
FORM = [
    ("Upload", "Add gerber file", "<zip>", "the form reads the size and the layer count from it"),
    ("PCB", "Base Material", "FR-4", ""),
    ("PCB", "Layers", "<layers>", "counted in the board file's layer table<hp>"),
    ("PCB", "Dimensions", "<dims>", "the Edge.Cuts outline's box<outline>; check the form shows it"),
    ("PCB", "PCB Qty", "<pcbs>", "<pcbas> of them assembled"),
    ("PCB", "Product Type", "<product>", "the true one of the three; the duty is the same whichever is chosen"),
    ("PCB Specifications", "Different Design", "1", ""),
    ("PCB Specifications", "Delivery Format", "Single PCB", "JLCPCB adds the assembly rails itself (Edge Rails below)"),
    ("PCB Specifications", "PCB Thickness", "<thickness>", "<thickness_why>"),
    ("PCB Specifications", "PCB Color", "<color>", ""),
    ("PCB Specifications", "Silkscreen", "<silk>", ""),
    ("PCB Specifications", "Material Type", "<material>", "<material_why>"),
    ("PCB Specifications", "Surface Finish", "<finish>", "<finish_why>"),
    ("PCB Specifications", "Gold Thickness", "<gold>", "appears under ENIG; 2 U\" is for gold fingers and wearing contacts"),
    ("High-spec Options", "Outer Copper Weight", "<outer>", "<copper_why>"),
    ("High-spec Options", "Inner Copper Weight", "<inner>", "<copper_why>"),
    ("High-spec Options", "Specify Layer Sequence (only if the form shows it)", "No", "the Gerber file names give the "
     "order (.gtl, .g1 ... .gbl); the 8-layer form of 2026-12-01 has no such row"),
    ("High-spec Options", "Specify Stackup", "<specify_stackup>", "<specify_stackup_why>"),
    ("High-spec Options", "Layer Stackup", "<stackup>", "<stackup_why>"),
    ("High-spec Options", "  then its Reminder dialog", "<reminder>", "<reminder_why>"),
    ("High-spec Options", "Impedance Control", "<impedance>", "<impedance_why>"),
    ("High-spec Options", "Impedance Test Report", "No", "a test coupon's report; the order binds the widths already"),
    ("High-spec Options", "Via Covering", "<covering>", "<covering_why>"),
    ("High-spec Options", "Via Plating Method (only if the form shows it)", "Not Specified", "left as the form opens"),
    ("High-spec Options", "Min via hole size/diameter", "<minvia>", "<minvia_why>"),
    ("High-spec Options", "  then its notice", "<kelvin>", "<kelvin_why>"),
    ("High-spec Options", "Board Outline Tolerance", "+-0.2mm (Regular)", ""),
    ("High-spec Options", "Confirm Production file", "Yes", "about $1: JLCPCB's production Gerbers come back to be "
     "compared with this release before they make it"),
    ("High-spec Options", "Mark on PCB", "Remove Mark", "<mark_why>"),
    ("High-spec Options", "Electrical Test", "Flying Probe Fully Test", ""),
    ("High-spec Options", "Gold Fingers", "No", ""),
    ("High-spec Options", "Castellated Holes", "No", ""),
    ("High-spec Options", "Press-Fit Hole", "No", ""),
    ("High-spec Options", "Edge Plating", "No", ""),
    ("High-spec Options", "Blind Slots", "No", ""),
    ("High-spec Options", "UL Marking", "No", ""),
    ("High-spec Options", "Backdrill", "No", ""),
    ("High-spec Options", "Humidity Indicator Card", "No", ""),
    ("High-spec Options", "PCB Remark", "<pcb_remark>", "<pcb_remark_why>"),
    ("PCB Assembly", "PCB Assembly", "On", ""),
    ("PCB Assembly", "PCBA Type", "<pcba_type>", "<pcba_why>"),
    ("PCB Assembly", "Assembly Side", "<sides>", "<sides_why>"),
    ("PCB Assembly", "PCBA Qty", "<pcbas>", ""),
    ("PCB Assembly", "Edge Rails/Fiducials", "Added by JLCPCB", "<rails_why>"),
    ("PCB Assembly", "Confirm Parts Placement", "Yes", "free: read the preview against PLACEMENT_CHECKS.txt<back>"),
    ("PCB Assembly", "Stencil Storage", "No", ""),
    ("PCB Assembly", "Fixture Storage", "No", ""),
    ("PCB Assembly", "Parts Selection", "By Customer (Self-Service)", "<bom_why>"),
    ("Advanced Options", "Bake Components", "No", ""),
    ("Advanced Options", "Photo Confirmation", "No", ""),
    ("Advanced Options", "Board Cleaning", "No", ""),
    ("Advanced Options", "Conformal Coating", "No", ""),
    ("Advanced Options", "Packaging", "Antistatic bubble film", ""),
    ("Advanced Options", "Special stencil", "No", ""),
    ("Advanced Options", "Depanel boards & edge rail before delivery", "<depanel>", "about $2 on ECP5-2ADC-2DAC's "
     "order: the boards come without JLCPCB's rails"),
    ("Advanced Options", "Solder Paste", "High temp.", "lead-free"),
    ("Advanced Options", "Flying Probe Test", "No", "the bare boards are already flying-probe tested"),
    ("Advanced Options", "Nitrogen reflow soldering", "No", ""),
    ("Advanced Options", "Function test", "No", ""),
    ("Advanced Options", "Assembly remark", "<remark>", "<remark_why>"),
    ("Stencil", "Stencil", "Off", "the assembly makes its own"),
    ("Files", "BOM", "<bom>", ""),
    ("Files", "CPL", "<cpl>", "not the _kicad_native one"),
]
# JLCPCB's defaults as the form opens (ECP5-2ADC-2DAC's screenshots of 2026-10-09).  "<...>" follows another field.
JLC_DEFAULTS = {
    "Layers": "2", "PCB Qty": "5", "Product Type": "Industrial/Consumer electronics", "Different Design": "1",
    "Delivery Format": "Single PCB", "PCB Thickness": "1.6mm", "PCB Color": "Green", "Silkscreen": "White",
    "Material Type": "FR4 TG135", "Surface Finish": "OSP", "Gold Thickness": "1 U\"", "Outer Copper Weight": "1 oz",
    "Inner Copper Weight": "0.5 oz", "Specify Layer Sequence": "No", "Specify Stackup": "No",
    "Impedance Control": "No requirement", "Via Covering": "<covering_default>",
    "Min via hole size/diameter": "0.3mm/(0.4/0.45mm)", "Board Outline Tolerance": "+-0.2mm (Regular)",
    "Confirm Production file": "No", "Mark on PCB": "Remove Mark", "Electrical Test": "Flying Probe Fully Test",
    "Gold Fingers": "No", "Castellated Holes": "No", "Press-Fit Hole": "No", "Edge Plating": "No", "Blind Slots": "No",
    "UL Marking": "No", "Backdrill": "No", "Humidity Indicator Card": "No", "Via Plating Method": "Not Specified", "PCB Remark": "none",
    "PCB Assembly": "Off", "PCBA Type": "Economic", "Assembly Side": "Top Side", "PCBA Qty": "<pcbs>",
    "Edge Rails/Fiducials": "Added by JLCPCB", "Confirm Parts Placement": "No", "Stencil Storage": "No",
    "Fixture Storage": "No", "Parts Selection": "By Customer (Self-Service)", "Bake Components": "No",
    "Photo Confirmation": "No", "Board Cleaning": "No", "Conformal Coating": "No", "Special stencil": "No",
    "Packaging": "Antistatic bubble film", "Depanel boards & edge rail before delivery": "No", "Solder Paste": "High temp.",
    "Flying Probe Test": "No", "Nitrogen reflow soldering": "No", "Function test": "No", "Assembly remark": "none",
    "Stencil": "Off",
}
# The form's "Min via hole size/diameter" options: (hole, (pad diameters)) in mm, largest first
VIA_OPTIONS = [(0.3, (0.4, 0.45)), (0.25, (0.35, 0.4)), (0.2, (0.3, 0.35)), (0.15, (0.25, 0.3)), (0.1, (0.2, 0.25))]
NEAR_PAD = 0.05                          # mm: a via hole this close to a pad's copper is listed as "nearly in it"
EP_RATIO = 2.5                           # a pad this many times its footprint's median pad area is an exposed pad
GAP_REACH = 0.6                          # mm: a partner leg further off than this is "apart", not a coupled pair
POUR_REACH = 1.5                         # mm: no pour within this of a line is "no pour beside it"
GAP_TOL = 0.02                           # mm: a gap as filled within this of the table's is "as designed"


def _wrap(text, width, **kw):
    """textwrap.wrap that never breaks a file or net name at a hyphen."""
    return textwrap.wrap(text, width, break_on_hyphens=False, break_long_words=False, **kw)


def order():
    """The board's own order choices: ORDER_DEFAULTS under gen/board_info.ORDER (optional)."""
    o = dict(ORDER_DEFAULTS)
    o.update(getattr(BI, "ORDER", {}) or {})
    return o


def g(x):
    """A length as the notes write it: no trailing zeros (0.25, 155.5, 80)."""
    return ("%.4f" % x).rstrip("0").rstrip(".")


# ---- the board file, as text ---------------------------------------------------------------------------------------
_FP = re.compile(r'\n\t\(footprint "([^"]*)"(.*?)\n\t\)', re.S)
_PAD = re.compile(r'\n\t\t\(pad "([^"]*)" (\w+) (\w+)(.*?)\n\t\t\)', re.S)
_AT = re.compile(r'\(at ([-\d.]+) ([-\d.]+)(?: ([-\d.]+))?\)')
_XY = re.compile(r'\((?:xy|start|end|center|mid) ([-\d.]+) ([-\d.]+)\)')
_SEG = re.compile(r'\n\t\(segment\s+\(start ([-\d.]+) ([-\d.]+)\)\s+\(end ([-\d.]+) ([-\d.]+)\)\s+\(width ([\d.]+)\)'
                  r'(?:\s+\(locked[^)]*\))?\s+\(layer "([^"]+)"\)(?:\s+\(locked[^)]*\))?\s+\(net "([^"]*)"\)')
_VIA = re.compile(r'\n\t\(via\b(.*?)\n\t\)', re.S)
_EDGE = re.compile(r'\n\t\((gr_line|gr_rect|gr_arc|gr_circle|gr_poly|gr_curve)\b(.*?)\n\t\)', re.S)


def _page(fx, fy, frot, dx, dy):
    """A footprint's own point on the page: KiCad stores a footprint's children unrotated, and turns them anticlockwise
    on a page whose y runs down (a back-side footprint's are stored already mirrored)."""
    a = math.radians(frot)
    return fx + dx * math.cos(a) + dy * math.sin(a), fy - dx * math.sin(a) + dy * math.cos(a)


B8666_FP = "RF360_SMD1713-10P_1.7x1.3mm"


def _ref_ranges(refs):
    """["FL2301", "FL2302", "FL2303", "FL3301"] -> "FL2301-FL2303, FL3301"."""
    import itertools
    key = lambda r: (re.match(r"\D*", r).group(0), int(re.search(r"\d+", r).group(0)))
    out = []
    for _p, grp in itertools.groupby(sorted(refs, key=key), key=lambda r: key(r)[0]):
        run = []
        for r in grp:
            if run and key(r)[1] != key(run[-1])[1] + 1:
                out.append(run[0] if len(run) == 1 else "%s-%s" % (run[0], run[-1])); run = []
            run.append(r)
        if run:
            out.append(run[0] if len(run) == 1 else "%s-%s" % (run[0], run[-1]))
    return ", ".join(out)


def b8666_remark(B, parts, dru_path):
    """(Pod layout agent 17, 2026-12-09, for the coordinator) (the references, a sentence on them) for the PCB Remark and
    the production file's check: the RF360 B8666 SAW extractors, when the board's own rules (.kicad_dru beside it) carry the "B8666 pad to pad" exception: the part's
    land leaves 0.10 mm between its own pads (the data sheet's 0.0625), so JLCPCB's review may flag them.  The copper
    gap and the mask dam are measured on the board's first B8666 (footprint-local pad positions, each pad's own
    solder_mask_margin, else the board's pad_to_mask_clearance).  "" when the rule or the part is absent."""
    try:
        dru = open(dru_path, encoding="utf-8").read()
    except OSError:
        return ""
    if '(rule "B8666 pad to pad"' not in dru:
        return ""
    refs = [r for r, p in parts.items() if p["fp"] == B8666_FP]
    m = re.search(r'\(footprint "(?:[^":]*:)?%s".*?\n\t\)\n' % re.escape(B8666_FP), B["text"], re.S)
    if not refs or not m:
        return ""
    g0 = re.search(r"\(pad_to_mask_clearance ([-\d.]+)\)", B["text"])
    board_margin = float(g0.group(1)) if g0 else 0.0
    pads = []
    for pm in re.finditer(r'\(pad "(\d+)" smd \w+\s*\(at ([-\d.]+) ([-\d.]+)[^)]*\)\s*\(size ([\d.]+) ([\d.]+)\)(.*?)\(uuid',
                          m.group(0), re.S):
        num, x, y, w, h, rest = pm.group(1), float(pm.group(2)), float(pm.group(3)), float(pm.group(4)), float(pm.group(5)), pm.group(6)
        mm_ = re.search(r"\(solder_mask_margin ([-\d.]+)\)", rest)
        pads.append((num, x, y, w, h, float(mm_.group(1)) if mm_ else board_margin))

    def gap(a, b, k):
        ra = (a[1] - a[3] / 2 - k * a[5], a[2] - a[4] / 2 - k * a[5], a[1] + a[3] / 2 + k * a[5], a[2] + a[4] / 2 + k * a[5])
        rb = (b[1] - b[3] / 2 - k * b[5], b[2] - b[4] / 2 - k * b[5], b[1] + b[3] / 2 + k * b[5], b[2] + b[4] / 2 + k * b[5])
        return math.hypot(max(0.0, max(ra[0], rb[0]) - min(ra[2], rb[2])), max(0.0, max(ra[1], rb[1]) - min(ra[3], rb[3])))
    rf = [p for p in pads if p[0] != "2"]
    gnd = [p for p in pads if p[0] == "2"]
    if not rf or not gnd:
        return ""
    cu = min(gap(a, b, 0) for a in rf for b in gnd)
    dam = min(gap(a, b, 1) for a in rf for b in gnd)
    smd = any(p[5] < 0 for p in pads)
    return _ref_ranges(refs), (
        "%s (RF360 B8666; %s mm between its own pads as the part's land pattern has it, the datasheet's own is 0.0625 mm; %s "
        "leave %s mm mask dams)" % (_ref_ranges(refs), g(round(cu, 4)),
                                    "the solder-mask-defined openings" if smd else "the openings", g(round(dam, 4))))


REMARK_MAX = 200                         # characters: the PCB Remark box stops there (Jason's screenshot, 2026-12-24)


def no_drawing(R):
    """The placed parts that JLCPCB can show no drawing of: no land drawing
    under the code, or a consigned part under no code (its library entry is made when the reel arrives).  The form's
    preview cannot show these, so the Assembly remark says where their pin 1 is."""
    import footprint_check as FC
    out = []
    for row in R["bom_rows"]:
        code = row["LCSC"].strip()
        if re.fullmatch(r"C\d+", code) and FC.land_pattern(code)[0]:
            continue
        out += [r.strip() for r in row["Designator"].split(",") if r.strip()]
    return out


def consigned_step(rel, R):
    """What to do on the form's BOM page about the parts that are sent in (the release's *_consigned.csv): "" when there are none.
    (a fresh reader, 2026-12-24: nothing in the form's walk said that four lines are the customer's own stock, and JLCPCB's own
    code on the line shows JLCPCB's shelf, which is short)"""
    import csv, glob
    rows = [r for p in glob.glob(os.path.join(rel, "*_consigned.csv")) for r in csv.DictReader(open(p))]
    if not rows:
        return ""
    code = lambda r: next((v for k, v in r.items() if k.startswith("JLCPCB code")), "") or r["MPN"]
    return (".  %d of the lines are SENT IN BY US (consigned: %s).  On the BOM page, after the upload, choose our own consigned stock for "
            "each of them, not JLCPCB's shelf: for one part JLCPCB does not mix the two (its consignment terms, read 2026-12-24).  The "
            "parts must have arrived and been booked in before the order is placed.  Accept no \"do not place\": all %d lines must "
            "show as placed" % (len(rows), ", ".join("%s %s, %s a board" % (code(r), r["MPN"], r["Qty per board"]) for r in rows), len(R["bom_rows"])))


def silk_marks(B):
    """{ref: True when the footprint draws a filled shape or a circle on its own silkscreen}: a pin 1 mark."""
    out = {}
    for m in _FP.finditer(B["text"]):
        body = m.group(2)
        ref = re.search(r'\(property "Reference" "([^"]*)"', body)
        if ref:
            out[ref.group(1)] = bool(re.search(r'\n\t\t\(fp_(?:circle|poly)\b(?:(?!\n\t\t\)).)*?\(layer "[FB]\.SilkS"\)', body, re.S))
    return out


def remarks(B, R, parts, P, edges, covering, b8666):
    """(PCB Remark, Assembly remark), each one line of at most REMARK_MAX characters, or "".  Everything in them is
    counted or looked up here: a part that has left the BOM, a mark that is not on the silkscreen or a line that has
    grown too long stops the release."""
    small = [v["drill"] for v in B["vias"]] + [p["drill"] for f in B["fps"] for p in f["pads"]
                                               if p["kind"] == "thru_hole" and 0 < p["drill"] <= 0.3 + 1e-6]
    sizes = sorted({round(d, 3) for d in small})
    pcb, asm = [], []
    if covering.startswith("Epoxy") and small:
        pcb.append("Fill and cap ALL %d plated holes of %s mm, in pads too." % (len(small), "/".join(g(d) for d in sizes)))
    if P:
        pcb.append("Rails on %s edges only: see PANEL_REQUEST.txt in the zip." % " and ".join(P["rails"]))
    if b8666:
        pcb.append("Keep pads and mask of %s as drawn." % b8666[0])
    marks = silk_marks(B)
    pins = {f["ref"]: len({p["num"] for p in f["pads"] if p["num"]}) for f in B["fps"]}
    blind = [r for r in no_drawing(R) if pins.get(r, 0) >= 3 and not r.startswith("J")]     # (a connector's pegs key it)
    bare = [r for r in blind if not marks.get(r)]
    if bare:
        raise SystemExit("FAILED: fab_notes: no pin 1 mark on the silkscreen of %s, which JLCPCB has no drawing of" % " ".join(bare))
    if blind:
        asm.append("Pin 1 is at the silkscreen mark (no drawing at JLCPCB): %s." % " ".join(
            sorted(blind, key=lambda r: (re.sub(r"\d+", "", r), int(re.sub(r"\D", "", r))))))
    past = sorted({k for e in edges for k, v in e[2].items() if v >= 1.0}) if edges else []
    if past:
        asm.append("Connectors overhang the %s edges: rails and tabs as in PANEL_REQUEST.txt." % ", ".join(past))
    out = []
    for name, t in (("PCB Remark", " ".join(pcb)), ("Assembly remark", " ".join(asm))):
        if len(t) > REMARK_MAX:
            raise SystemExit("FAILED: fab_notes: the %s is %d characters, and JLCPCB's box takes %d: %s" % (name, len(t), REMARK_MAX, t))
        out.append(t)
    return tuple(out)


def read_board(path):
    """What the notes need from a .kicad_pcb, read as text (KiCad 8-10 name every track's and via's net)."""
    text = open(path, encoding="utf-8").read()
    B = dict(path=path, md5=hashlib.md5(text.encode("utf-8")).hexdigest(), text=text)
    cu = set(re.findall(r'"((?:F|B|In\d+)\.Cu)"', re.search(r'\n\t\(layers\b(.*?)\n\t\)', text, re.S).group(1)))
    B["copper"] = ["F.Cu"] + sorted((c for c in cu if c.startswith("In")), key=lambda c: int(c[2:-3])) + ["B.Cu"]
    m = re.search(r'\(general\s+\(thickness ([\d.]+)\)', text)
    B["thickness"] = float(m.group(1)) if m else None
    m = re.search(r'\(tenting\s+\(front (\w+)\)\s+\(back (\w+)\)', text)
    old = re.search(r'\n\t\t\(tenting([^()]*)\)', text)
    B["tenting"] = (m.group(1) == "yes", m.group(2) == "yes") if m else \
        ("front" in old.group(1), "back" in old.group(1)) if old else (None, None)
    # the outline: the box over every Edge.Cuts item's points; what lies inside the box without touching it is a cut-out
    pts, items = [], collections.Counter()
    edge = [(m.group(1), [(float(x), float(y)) for x, y in _XY.findall(m.group(2))]) for m in _EDGE.finditer(text)
            if '(layer "Edge.Cuts")' in m.group(2)]
    for kind, p in edge:
        if kind == "gr_circle" and len(p) == 2:           # centre and a point on it
            r = math.dist(p[0], p[1])
            p = [(p[0][0] - r, p[0][1] - r), (p[0][0] + r, p[0][1] + r)]
        pts += p
    if not pts:
        raise SystemExit("FAILED: fab_notes: no Edge.Cuts outline in %s" % path)
    box = (min(x for x, y in pts), min(y for x, y in pts), max(x for x, y in pts), max(y for x, y in pts))
    slots = []                                            # each cut-out's narrow dimension, mm
    for kind, p in edge:
        if kind == "gr_circle" and len(p) == 2:
            r = math.dist(p[0], p[1])
            p = [(p[0][0] - r, p[0][1] - r), (p[0][0] + r, p[0][1] + r)]
        inner = kind in ("gr_rect", "gr_circle", "gr_poly") and all(
            box[0] + 1e-6 < x < box[2] - 1e-6 and box[1] + 1e-6 < y < box[3] - 1e-6 for x, y in p)
        items["cut-out" if inner else {"gr_line": "line", "gr_arc": "arc"}.get(kind, kind[3:])] += 1
        if inner:
            slots.append(min(max(x for x, y in p) - min(x for x, y in p), max(y for x, y in p) - min(y for x, y in p)))
    B["box"], B["edge_items"], B["slots"] = box, items, slots
    B["segs"] = [(float(a), float(b), float(c), float(d), float(w), lay, net)
                 for a, b, c, d, w, lay, net in _SEG.findall(text)]
    if text.count("\n\t(segment") != len(B["segs"]):
        raise SystemExit("FAILED: fab_notes: read %d of %d tracks in %s (a .kicad_pcb whose tracks do not name their "
                         "nets?)" % (len(B["segs"]), text.count("\n\t(segment"), path))
    B["vias"] = []
    for m in _VIA.finditer(text):
        v = m.group(1)
        at = _AT.search(v)
        net = re.search(r'\(net "([^"]*)"\)', v)
        B["vias"].append(dict(x=float(at.group(1)), y=float(at.group(2)), size=float(re.search(r'\(size ([\d.]+)\)', v).group(1)),
                              drill=float(re.search(r'\(drill ([\d.]+)\)', v).group(1)),
                              layers=re.findall(r'"([^"]+)"', re.search(r'\(layers ([^)]*)\)', v).group(1)),
                              net=net.group(1) if net else "", own_tenting="(tenting" in v))
    B["fps"] = []
    for m in _FP.finditer(text):
        body = m.group(2)
        ref = re.search(r'\(property "Reference" "([^"]*)"', body)
        at = _AT.search(body[body.index("(at "):])
        fx, fy, frot = float(at.group(1)), float(at.group(2)), float(at.group(3) or 0)
        f = dict(ref=ref.group(1) if ref else "?", name=m.group(1).split(":")[-1], x=fx, y=fy, rot=frot,
                 back='(layer "B.Cu")' in body[:200], pads=[], attr=(re.search(r'\n\t\t\(attr ([^)]*)\)', body) or [0, ""])[1])
        for pm in _PAD.finditer(body):
            pb = pm.group(4)
            pat = _AT.search(pb)
            size = re.search(r'\(size ([\d.]+) ([\d.]+)\)', pb)
            drill = re.search(r'\(drill (?:oval )?([\d.]+)', pb)
            net = re.search(r'\(net "([^"]*)"\)', pb)
            rr = re.search(r'\(roundrect_rratio ([\d.]+)\)', pb)
            x, y = _page(fx, fy, frot, float(pat.group(1)), float(pat.group(2)))
            f["pads"].append(dict(num=pm.group(1), kind=pm.group(2), shape=pm.group(3), x=x, y=y,
                                  rot=float(pat.group(3) or 0),      # a pad's angle is stored absolute
                                  w=float(size.group(1)), h=float(size.group(2)), drill=float(drill.group(1)) if drill else 0.0,
                                  layers=(re.search(r'\(layers ([^)]*)\)', pb) or [0, ""])[1], rr=float(rr.group(1)) if rr else 0.0,
                                  net=net.group(1) if net else ""))
        cy = []
        for gm in re.finditer(r'\n\t\t\((fp_line|fp_rect|fp_poly|fp_circle)\b(.*?)\n\t\t\)', body, re.S):
            if "CrtYd" not in gm.group(2):
                continue
            p = [(float(x), float(y)) for x, y in _XY.findall(gm.group(2))]
            if gm.group(1) == "fp_circle" and len(p) == 2:
                r = math.dist(p[0], p[1])
                p = [(p[0][0] - r, p[0][1] - r), (p[0][0] - r, p[0][1] + r), (p[0][0] + r, p[0][1] - r), (p[0][0] + r, p[0][1] + r)]
            elif gm.group(1) == "fp_rect" and len(p) == 2:
                p = [p[0], (p[0][0], p[1][1]), p[1], (p[1][0], p[0][1])]
            cy += [_page(fx, fy, frot, x, y) for x, y in p]
        f["yard"] = (min(x for x, y in cy), min(y for x, y in cy), max(x for x, y in cy), max(y for x, y in cy)) if cy else None
        B["fps"].append(f)
    B["jlc_text"] = text.count("JLCJLC")
    return B


def fills(text, layers):
    """{layer: [(net, [(x, y), ...])]}: every filled polygon of every zone on those layers (the pours as saved)."""
    out = {l: [] for l in layers}
    for m in re.finditer(r'\n\t\(zone\b(.*?)\n\t\)', text, re.S):
        z = m.group(1)
        if "(filled_polygon" not in z:
            continue
        net = re.search(r'\(net "([^"]*)"\)', z)
        for fm in re.finditer(r'\(filled_polygon\s+\(layer "([^"]+)"\)(.*?)\n\t\t\)', z, re.S):
            if fm.group(1) in out:
                out[fm.group(1)].append((net.group(1) if net else "",
                                         [(float(x), float(y)) for x, y in re.findall(r'\(xy ([-\d.]+) ([-\d.]+)\)', fm.group(2))]))
    return out


# ---- via holes against component pads -------------------------------------------------------------------------------
def pad_clear(px, py, p):
    """From a point to a pad's copper, mm, 0 or less inside it: the pad as its own shape (a rectangle, a rounded one,
    a circle, an oval), turned by its stored angle; a custom pad as its anchor's box."""
    th = math.radians(p["rot"])
    dx, dy = px - p["x"], py - p["y"]
    lx, ly = dx * math.cos(th) - dy * math.sin(th), dx * math.sin(th) + dy * math.cos(th)
    w, h = p["w"], p["h"]
    r = min(w, h) / 2 if p["shape"] in ("circle", "oval") else p["rr"] * min(w, h) if p["shape"] == "roundrect" else 0.0
    return math.hypot(max(abs(lx) - (w / 2 - r), 0.0), max(abs(ly) - (h / 2 - r), 0.0)) - r


def vias_in_pads(B):
    """The via holes that cut a component pad's copper on an outer layer (Pod agent 8's audit, 2026-12-01: the method of
    its build/pod8/audit/C/geo2.py, with each pad's own shape).  A hole in a pad, open or merely tented, wicks the
    pad's solder down it; whose net the via is on makes no difference.  Returns (cut, exposed, near):
      cut      [(ref, pad, side, how far the hole reaches into the pad, x, y, the via's net is the pad's)] on ordinary pads
      exposed  {ref: holes} in a footprint's exposed or other large pad (EP_RATIO times its median pad: thermal vias)
      near     how many more holes come within NEAR_PAD of an ordinary pad without cutting it."""
    pads, grid = [], collections.defaultdict(list)
    for f in B["fps"]:
        smd = [p for p in f["pads"] if p["kind"] == "smd" and ".Cu" in p["layers"]]
        areas = sorted(p["w"] * p["h"] for p in smd)
        med = areas[len(areas) // 2] if areas else 0.0
        for p in smd:
            side = "back" if '"B.Cu"' in p["layers"] and '"F.Cu"' not in p["layers"] else "front"
            grid[(int(p["x"] // 3), int(p["y"] // 3))].append(len(pads))
            pads.append((f["ref"], p, side, len(areas) > 2 and p["w"] * p["h"] >= EP_RATIO * med))
    cut, exposed, near = [], collections.Counter(), 0
    for v in B["vias"]:
        gx, gy = int(v["x"] // 3), int(v["y"] // 3)
        for i in {i for a in (-1, 0, 1) for b in (-1, 0, 1) for i in grid.get((gx + a, gy + b), [])}:
            ref, p, side, big = pads[i]
            if ("B.Cu" if side == "back" else "F.Cu") not in v["layers"]:
                continue
            d = pad_clear(v["x"], v["y"], p) - v["drill"] / 2
            if d < 0 and big:
                exposed[ref] += 1
            elif d < 0:
                cut.append((ref, p["num"], side, -d, v["x"] - B["box"][0], v["y"] - B["box"][1], v["net"] == p["net"]))
            elif d < NEAR_PAD and not big:
                near += 1
    return sorted(cut), exposed, near


# ---- connectors at the board's edges --------------------------------------------------------------------------------
def edge_parts(B):
    """The parts whose courtyard reaches past the outline's box: [(ref, footprint, {edge: mm past it}, pads, clamps)].
    `clamps`: the footprint has surface pads on BOTH faces, so it straddles the board (an end-launch SMA, a card-edge
    socket) and the board's thickness must fit its slot; a through-hole or one-face part does not care."""
    x0, y0, x1, y1 = B["box"]
    out = []
    for f in B["fps"]:
        if not f["yard"]:
            continue
        a, b, c, d = f["yard"]
        over = {k: v for k, v in (("left", x0 - a), ("top", y0 - b), ("right", c - x1), ("bottom", d - y1)) if v > 0.05}
        if not over:
            continue
        th = sum(1 for p in f["pads"] if p["kind"] == "thru_hole")
        front = sum(1 for p in f["pads"] if p["kind"] == "smd" and '"F.Cu"' in p["layers"])
        back = sum(1 for p in f["pads"] if p["kind"] == "smd" and '"B.Cu"' in p["layers"])
        pads = ", ".join(t for t in ("%d through-hole" % th if th else "", "%d surface on the front" % front if front else "",
                                     "%d surface on the back" % back if back else "") if t) + " pads"
        out.append((f["ref"], f["name"], over, pads, bool(front and back)))
    return sorted(out)


# ---- what JLCPCB's own pages say (read plainly, 2026-12-01; the notes quote them) -----------------------------------
JLC_READ = "2026-12-01"
JLC_SAID = dict(
    fill=("jlcpcb.com/capabilities/pcb-capabilities", "Epoxy Filled & Capped: \"Vias are filled with epoxy resin or copper "
          "paste and then plated over to achieve an opaque and smooth finish ... This process is the default for 6-layer and "
          "above multilayer boards.  Compatible with via diameters from 0.15 to 0.55 mm\""),
    plug=("jlcpcb.com/capabilities/pcb-capabilities", "Plugged (filled with solder mask): \"Filled vias must not have "
          "soldermask openings on either side\" and \"should have >= 0.35 mm clearance from other soldermask openings "
          "(e.g. pads)\""),
    free=("jlcpcb.com/news/free-via-in-pad-6-20-layer-pcbs-pofv (2026-11-30)", "via-in-pad on 6-20 layer boards is "
          "\"upgraded to POFV\" (plated over filled via), and \"its costs will no longer be added to the total price\"; "
          "\"POFV for 4-layer PCBs still requires charges\"; \"Via hole size: 0.2 to 0.5 mm\""),
    minvia=("cart.jlcpcb.com/quote and jlcpcb.com/capabilities/pcb-capabilities", "\"Additional charges will apply when "
            "the via hole<0.3mm and the via diameter<=0.4mm\"; \"For multi-layer boards, if the via diameter>=0.45mm, the "
            "0.2mm hole is also without an extra charge\"; \"0.2mm or 0.25mm hole size with via diameter less than 0.45mm, "
            "will cost more\""),
    panel=("jlcpcb.com/capabilities/pcb-capabilities", "\"For SMT assembly at JLCPCB, use 5 mm tooling edges\"; mouse "
           "bites: \"Panel board spacing: 1.6 or 2 mm\", \"The minimum width of breakaway tab is 4mm\""),
)
RAIL_W = 5.0                             # mm: JLCPCB's tooling edge for SMT (JLC_SAID["panel"])
PANEL_GAP = 2.0                          # mm: the routed gap where nothing overhangs (mouse-bite spacing, JLC_SAID["panel"])
JACK_CLEAR = 1.0                         # mm: the gap is the overhang plus this, and a tab stays this far from a jack's body
TAB_MIN = 4.0                            # mm: the narrowest breakaway tab JLCPCB makes (JLC_SAID["panel"])
BRIDGE_KEEP = 3.0                        # mm: no tab this close to a narrow edge bridge beside a cut-out


def via_covering(B, n_cu, cut, exposed, declared, own_tent):
    """The form's "Via Covering": (value, reason, [items for a person]).
    Since 2026-12-01 (the coordinator, on the audit's 12 via holes in pads): a board with ANY via hole in a pad's copper
    is ordered Epoxy Filled & Capped, never Plugged.  Plugging fills the hole with solder mask, and JLCPCB's own rule
    keeps a plugged via 0.35 mm from any mask opening, so a plugged hole in a pad is outside its process; an open or
    tented hole wicks the pad's solder.  Filled and capped (epoxy, then plated over) leaves the pad flat copper."""
    where = "; ".join("%s.%s" % (r, p) for r, p, *_ in cut[:14]) + (" ..." if len(cut) > 14 else "")
    sizes = sorted({(v["drill"], v["size"]) for v in B["vias"]})
    owner = []
    if declared or cut or exposed:
        what = ("%d via holes cut component pads (%s)" % (len(cut), where) if cut else "no via hole cuts an ordinary pad") + \
               ("%s%d more sit in exposed pads (thermal vias)" % (" and " if cut else "; ", sum(exposed.values())) if exposed else "") + \
               (" (the design declares vias in pads: gen/board_info.VIA_IN_PAD)" if declared else "")
        why = (what + ".  A hole in a pad, open or tented, wicks the pad's solder; Plugged is solder mask in the hole, and "
               "JLCPCB keeps a plugged via 0.35 mm from any mask opening, so it cannot be used in a pad (%s, read %s: %s).  "
               "Filled and capped leaves the pad flat copper (%s: %s).  Price: %s" % (
                   JLC_SAID["plug"][0], JLC_READ, JLC_SAID["plug"][1], JLC_SAID["fill"][0], JLC_SAID["fill"][1],
                   ("free on %d layers (%s: %s)" % (n_cu, JLC_SAID["free"][0], JLC_SAID["free"][1])) if 6 <= n_cu <= 20
                   else "CHARGED on %d layers (%s): read the price panel" % (n_cu, JLC_SAID["free"][0])))
        bad = [(d, s) for d, s in sizes if not (0.15 - 1e-6 <= s <= 0.55 + 1e-6 and 0.2 - 1e-6 <= d <= 0.5 + 1e-6)]
        if bad:
            theirs = [v for v in B["vias"] if (round(v["drill"], 3), round(v["size"], 3)) in {(round(d, 3), round(q, 3)) for d, q in bad}]
            c2, e2, _n = vias_in_pads(dict(B, vias=theirs))
            in_pads = sorted({"%s.%s" % (r, p) for r, p, *_ in c2}) + ["%s (exposed pad)" % r for r in e2]
            owner.append("vias outside JLCPCB's filled-and-capped range (0.15-0.55 mm diameter, 0.2-0.5 mm hole): %d of %s.  The order asks "
                         "for every via filled.  If JLCPCB's engineer says that these cannot be, tented is good enough for them%s" % (
                             len(theirs), ", ".join("%s/%s mm" % (g(d), g(q)) for d, q in bad),
                             "" if not in_pads else ", but not for the %d in component pads (%s): those must be filled, so do not "
                             "agree to an open or a tented hole there" % (len(in_pads), " ".join(in_pads))))
        if cut:
            owner.append("%d via holes cut component pads (THE BOARD AS READ lists them): the order fills and caps every "
                         "via; look at those pads in JLCPCB's production file before confirming" % len(cut))
        return "Epoxy Filled & Capped", why, owner
    why = "no via must stay open and none is in a pad (%d vias; the board file tents %s; %d override it)" % (
        len(B["vias"]), "both faces" if all(B["tenting"]) else "front %s, back %s" % B["tenting"], own_tent)
    if n_cu >= 6:
        return "Epoxy Filled & Capped", why + ": the form's default on %d layers, which costs nothing there (%s)" % (
            n_cu, JLC_SAID["free"][0]), owner
    return "Tented", why + "; Tented is the form's default here", owner


def via_option_cost(small, n_cu):
    """What JLCPCB's published rule says the board's smallest via adds: (text, expected free?).  The rule is read off
    JLCPCB's pages (JLC_SAID["minvia"]); the cart's own price panel is the proof, so a person confirms it."""
    if not small:
        return "the board has no vias", True
    pad, hole = small
    if hole >= 0.3 - 1e-6 and pad >= 0.4 - 1e-6:
        free = True
    elif hole >= 0.2 - 1e-6 and pad >= 0.45 - 1e-6 and n_cu > 2:
        free = True
    else:
        free = False
    return ("%s mm hole in a %s mm pad on %d layers: %s by JLCPCB's published rule (%s, read %s: %s)" % (
        g(hole), g(pad), n_cu, "no extra charge" if free else "AN EXTRA CHARGE", JLC_SAID["minvia"][0], JLC_READ,
        JLC_SAID["minvia"][1]), free)


def edge_runs(B):
    """The outline's straight runs ON its box: {edge: [(a, b)]}, a and b along the edge (x for top/bottom, y for
    left/right) in mm from the box's top-left corner.  The corners' arcs are not runs, so a run ends where its arc
    starts.  A T's top edge is its tongue only."""
    x0, y0, x1, y1 = B["box"]
    out = {"left": [], "right": [], "top": [], "bottom": []}
    for m in _EDGE.finditer(B["text"]):
        if m.group(1) != "gr_line" or '(layer "Edge.Cuts")' not in m.group(2):
            continue
        (ax, ay), (bx, by) = [(float(x), float(y)) for x, y in _XY.findall(m.group(2))][:2]
        for edge, on, a, b in (("top", abs(ay - y0) < 1e-3 and abs(by - y0) < 1e-3, ax - x0, bx - x0),
                               ("bottom", abs(ay - y1) < 1e-3 and abs(by - y1) < 1e-3, ax - x0, bx - x0),
                               ("left", abs(ax - x0) < 1e-3 and abs(bx - x0) < 1e-3, ay - y0, by - y0),
                               ("right", abs(ax - x1) < 1e-3 and abs(bx - x1) < 1e-3, ay - y0, by - y0)):
            if on:
                out[edge].append((min(a, b), max(a, b)))
    return {k: sorted(v) for k, v in out.items()}


def edge_bridges(B):
    """The narrow stretches of board between a cut-out and the outline's box: [(edge, a, b, width)], a-b along the
    edge.  A tab there would break the bridge, not itself."""
    x0, y0, x1, y1 = B["box"]
    out = []
    for m in _EDGE.finditer(B["text"]):
        if m.group(1) not in ("gr_rect", "gr_poly") or '(layer "Edge.Cuts")' not in m.group(2):
            continue
        p = [(float(x), float(y)) for x, y in _XY.findall(m.group(2))]
        a, b, c, d = min(x for x, y in p), min(y for x, y in p), max(x for x, y in p), max(y for x, y in p)
        if not (x0 < a and c < x1 and y0 < b and d < y1):
            continue
        for edge, w, lo, hi in (("left", a - x0, b - y0, d - y0), ("right", x1 - c, b - y0, d - y0),
                                ("top", b - y0, a - x0, c - x0), ("bottom", y1 - d, a - x0, c - x0)):
            if w < 5.0:
                out.append((edge, lo, hi, w))
    return out


def panel_plan(B, edges):
    """The panel request: which pair of opposite edges takes JLCPCB's process rails, the routed gap along each, and
    where tabs may go.  (2026-12-01, the coordinator: the pod's SMAs overhang three edges of its T by 4.6-6.2 mm, and
    JLCPCB's rails must not land on them.)
    - Along a rail, the routed gap is PANEL_GAP, and the overhang plus JACK_CLEAR wherever a part overhangs that edge
      (the gap is drawn that wide over the whole edge: one milled width, and the jack never meets the rail).
    - The rails go on the pair of opposite edges that needs the smaller gap; on a tie, the longer pair.  A pair with
      an edge that has no tab window is not used.
    - Tab windows: the outline's straight runs on that edge less JACK_CLEAR round each overhanging part's body and
      BRIDGE_KEEP round a narrow edge bridge, each at least TAB_MIN long.
    Returns dict(rails, gap {edge: mm}, windows {edge: [(a, b)]}, over {edge: [(ref, mm, a, b)]}, size, why)."""
    x0, y0, x1, y1 = B["box"]
    W, H = x1 - x0, y1 - y0
    over = {k: [] for k in ("left", "right", "top", "bottom")}
    yard = {f["ref"]: f["yard"] for f in B["fps"]}
    for ref, _name, ov, _pads, _cl in edges:
        a, b, c, d = yard[ref]
        for k, mm in ov.items():
            lo, hi = (b - y0, d - y0) if k in ("left", "right") else (a - x0, c - x0)
            over[k].append((ref, mm, lo, hi))
    runs, bridges = edge_runs(B), edge_bridges(B)

    def gap(k):
        return max([PANEL_GAP] + [math.ceil((mm + JACK_CLEAR) * 10 - 1e-6) / 10 for _r, mm, _a, _b in over[k]])

    def windows(k):
        cut = [(a - JACK_CLEAR, b + JACK_CLEAR) for _r, _mm, a, b in over[k]] + \
              [(a - BRIDGE_KEEP, b + BRIDGE_KEEP) for e, a, b, _w in bridges if e == k]
        out = []
        for a, b in runs[k]:
            segs = [(a, b)]
            for c, d in cut:
                segs = [s for lo, hi in segs for s in ((lo, min(hi, c)), (max(lo, d), hi)) if s[1] - s[0] > 1e-6]
            out += [(round(lo, 2), round(hi, 2)) for lo, hi in segs if hi - lo >= TAB_MIN]
        return out
    cands = []
    for pair, length in ((("left", "right"), H), (("top", "bottom"), W)):
        need = max(gap(k) for k in pair)
        ok = all(windows(k) for k in pair)
        cands.append((not ok, need, -length, pair))
    cands.sort()
    bad, need, _l, rails = cands[0]
    other = cands[1]
    why = "the %s edges need a %s mm gap at most, the %s edges %s mm%s" % (
        " and ".join(rails), g(need), " and ".join(other[3]), g(other[1]),
        "; the other pair has an edge with no room for a tab" if other[0] else "")
    if bad:
        why += ".  NEITHER PAIR HAS ROOM FOR A TAB ON BOTH EDGES"
    gaps = {k: gap(k) for k in rails}
    size = (W + sum(gaps[k] + RAIL_W for k in rails), H) if rails == ("left", "right") else \
           (W, H + sum(gaps[k] + RAIL_W for k in rails))
    return dict(rails=rails, gap=gaps, windows={k: windows(k) for k in rails}, over=over, bridges=bridges, runs=runs,
                size=size, why=why, ok=not bad)


def panel_text(P, B):
    """The panel request as text: PANEL_REQUEST.txt (into the zip, beside IMPEDANCE_TABLE.txt) and the notes' section.
    Positions are mm from the outline's top-left corner, x across and y down, as the drawing has them."""
    x0, y0, x1, y1 = B["box"]
    along = {"left": "y", "right": "y", "top": "x", "bottom": "x"}
    name = {"left": "the left edge (x = 0)", "right": "the right edge (x = %s)" % g(x1 - x0), "top": "the top edge (y = 0)",
            "bottom": "the bottom edge (y = %s)" % g(y1 - y0)}
    L = ["%s rev %s -- PANEL REQUEST for JLCPCB (Edge Rails/Fiducials: Added by JLCPCB)" % (BI.NAME, BI.REV), "",
         "Board %s x %s mm%s.  Positions in mm from the outline's top-left corner, x across, y down.  A "
         "drawing of the same is kept with the order papers." % (g(x1 - x0), g(y1 - y0), (", " + BI.OUTLINE_DESC) if getattr(BI, "OUTLINE_DESC", "") else ""), ""]
    L += ["1. Process rails (%s mm) on %s ONLY.  No rail on the other two edges.  Why: %s." % (
        g(RAIL_W), " and ".join(name[k] for k in P["rails"]), P["why"])]
    for i, k in enumerate(P["rails"]):
        o = P["over"][k]
        L.append("%d. Routed gap between the board and the rail on %s: at least %s mm over the whole edge%s." % (
            2 + i, name[k], g(P["gap"][k]),
            (" (%s overhang%s it by up to %s mm; the gap is that plus %s mm)" % (
                ", ".join(r for r, *_ in o), "s" if len(o) == 1 else "", g(round(max(mm for _r, mm, *_ in o), 1)), g(JACK_CLEAR)))
            if o else " (nothing overhangs it)"))
    n = 2 + len(P["rails"])
    L.append("%d. Tabs (mouse bites, at least %s mm wide) only inside these windows, %s from the corner:" % (
        n, g(TAB_MIN), "/".join(sorted({along[k] for k in P["rails"]}))))
    for k in P["rails"]:
        L.append("     %s: %s" % (name[k], ", ".join("%s %s-%s" % (along[k], g(a), g(b)) for a, b in P["windows"][k]) or "NONE"))
    L.append("   No tab within %s mm of an overhanging part%s." % (
        g(JACK_CLEAR), (" or within %s mm of a narrow edge bridge beside a cut-out (%s)" % (g(BRIDGE_KEEP), "; ".join(
            "%s %s %s-%s, %s mm wide" % (e, along[e], g(round(a, 2)), g(round(b, 2)), g(round(w, 2))) for e, a, b, w in P["bridges"])))
         if P["bridges"] else ""))
    rest = [(k, o) for k, o in P["over"].items() if o and k not in P["rails"]]
    L.append("%d. Parts that overhang the edges WITHOUT a rail (nothing may be put there: no frame, no tab):" % (n + 1)
             if rest else "%d. No part overhangs an edge without a rail." % (n + 1))
    for k, o in rest:
        L.append("     %s: %s" % (name[k], ", ".join("%s %s mm at %s %s-%s" % (r, g(round(mm, 1)), along[k], g(round(a, 1)),
                                                                             g(round(b, 1))) for r, mm, a, b in o)))
    L.append("%d. The panel is then about %s x %s mm.  Depanel before delivery; the tabs are milled or cut, not snapped%s." % (
        n + 2, g(round(P["size"][0], 1)), g(round(P["size"][1], 1)),
        ", because the edge bridges beside the cut-outs are narrow" if P["bridges"] else ""))
    L += ["", "JLCPCB's rule for the rails and tabs (%s, read %s): %s." % (JLC_SAID["panel"][0], JLC_READ, JLC_SAID["panel"][1])]
    return L


def draw_panel(P, B, path):
    """PANEL_REQUEST.png: the outline and cut-outs, the overhanging parts' bodies, the rails and gaps, the tab windows."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle
    x0, y0, x1, y1 = B["box"]
    W, H = x1 - x0, y1 - y0
    fig, ax = plt.subplots(figsize=(7.5, 10.5), dpi=150)
    for m in _EDGE.finditer(B["text"]):
        if '(layer "Edge.Cuts")' not in m.group(2):
            continue
        p = [(float(x) - x0, float(y) - y0) for x, y in _XY.findall(m.group(2))]
        if m.group(1) == "gr_line":
            ax.plot([p[0][0], p[1][0]], [p[0][1], p[1][1]], color="black", lw=1.2)
        elif m.group(1) == "gr_arc" and len(p) == 3:
            (sx, sy), (mx, my), (ex, ey) = p
            d = 2 * (sx * (my - ey) + mx * (ey - sy) + ex * (sy - my))
            if abs(d) < 1e-9:
                continue
            ux = ((sx * sx + sy * sy) * (my - ey) + (mx * mx + my * my) * (ey - sy) + (ex * ex + ey * ey) * (sy - my)) / d
            uy = ((sx * sx + sy * sy) * (ex - mx) + (mx * mx + my * my) * (sx - ex) + (ex * ex + ey * ey) * (mx - sx)) / d
            r = math.hypot(sx - ux, sy - uy)
            a0, am, a1 = (math.atan2(y - uy, x - ux) for x, y in ((sx, sy), (mx, my), (ex, ey)))
            span = (a1 - a0) % (2 * math.pi)
            if not ((am - a0) % (2 * math.pi) < span):
                span -= 2 * math.pi
            ts = [a0 + span * i / 24 for i in range(25)]
            ax.plot([ux + r * math.cos(t) for t in ts], [uy + r * math.sin(t) for t in ts], color="black", lw=1.2)
        elif m.group(1) in ("gr_rect",) and len(p) == 2:
            ax.add_patch(Rectangle(p[0], p[1][0] - p[0][0], p[1][1] - p[0][1], fill=False, color="black", lw=1.0))
        elif m.group(1) == "gr_poly":
            ax.fill([q[0] for q in p], [q[1] for q in p], fill=False, edgecolor="black", lw=1.0)
    yard = {f["ref"]: f["yard"] for f in B["fps"]}
    for k, o in P["over"].items():
        for ref, mm, a, b in o:
            c = yard[ref]
            ax.add_patch(Rectangle((c[0] - x0, c[1] - y0), c[2] - c[0], c[3] - c[1], facecolor="#d62728", alpha=0.35,
                                   edgecolor="#d62728", lw=0.8))
            tx, ty = ((c[0] + c[2]) / 2 - x0, (c[1] + c[3]) / 2 - y0)
            ax.text(tx, ty, "%s\n%s mm" % (ref, g(round(mm, 1))), ha="center", va="center", fontsize=6)
    for k in P["rails"]:
        gp = P["gap"][k]
        if k == "left":
            r = (-gp - RAIL_W, -0.0, RAIL_W, H)
        elif k == "right":
            r = (W + gp, 0.0, RAIL_W, H)
        elif k == "top":
            r = (0.0, -gp - RAIL_W, W, RAIL_W)
        else:
            r = (0.0, H + gp, W, RAIL_W)
        ax.add_patch(Rectangle(r[:2], r[2], r[3], facecolor="#7f7f7f", alpha=0.45, edgecolor="#404040", lw=0.8))
        ax.text(r[0] + r[2] / 2, r[1] + r[3] / 2, "process rail %s mm" % g(RAIL_W), ha="center", va="center", fontsize=7)
        for a, b in P["windows"][k]:
            if k in ("top", "bottom"):
                yy = 0.0 if k == "top" else H
                yr = -gp if k == "top" else H + gp
                ax.add_patch(Rectangle((a, min(yy, yr)), b - a, abs(yr - yy), facecolor="#2ca02c", alpha=0.35, lw=0))
            else:
                xx = 0.0 if k == "left" else W
                xr = -gp if k == "left" else W + gp
                ax.add_patch(Rectangle((min(xx, xr), a), abs(xr - xx), b - a, facecolor="#2ca02c", alpha=0.35, lw=0))
        lab = "gap %s mm" % g(gp)
        if k in ("top", "bottom"):
            ax.annotate("", xy=(W + 3, 0.0 if k == "top" else H), xytext=(W + 3, -gp if k == "top" else H + gp),
                        arrowprops=dict(arrowstyle="<->", lw=0.8))
            ax.text(W + 4, -gp / 2 if k == "top" else H + gp / 2, lab, va="center", fontsize=7)
        else:
            ax.annotate("", xy=(0.0 if k == "left" else W, H + 3), xytext=(-gp if k == "left" else W + gp, H + 3),
                        arrowprops=dict(arrowstyle="<->", lw=0.8))
            ax.text(-gp / 2 if k == "left" else W + gp / 2, H + 6, lab, ha="center", fontsize=7)
    for e, a, b, w in P["bridges"]:
        if e in ("left", "right"):
            ax.plot([0.0 if e == "left" else W] * 2, [a, b], color="#ff7f0e", lw=3)
        else:
            ax.plot([a, b], [0.0 if e == "top" else H] * 2, color="#ff7f0e", lw=3)
    ax.set_aspect("equal")
    ax.invert_yaxis()
    pad = max(RAIL_W + max(P["gap"].values()), 8) + 4
    ax.set_xlim(-pad, W + pad + 10)
    ax.set_ylim(H + pad + 6, -pad)
    ax.set_xlabel("x, mm from the outline's top-left corner")
    ax.set_ylabel("y, mm (down)")
    ax.set_title("%s rev %s: panel request for JLCPCB\nrails on the %s edges; red: parts past the outline; green: where tabs "
                 "may go;\norange: narrow edge bridges (no tab within %s mm)" % (BI.NAME, BI.REV, " and ".join(P["rails"]),
                                                                                g(BRIDGE_KEEP)), fontsize=8)
    ax.tick_params(labelsize=7)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


# ---- the release folder and the netlist -----------------------------------------------------------------------------
def read_release(rel):
    name = "%s_rev%s" % (BI.NAME, BI.REV)
    R = dict(dir=rel, name=name, bom=name + "_bom.csv", cpl=name + "_cpl_jlcpcb_upload.csv", zip=name + "_gerbers.zip")
    for k in ("bom", "cpl", "zip"):
        if not os.path.exists(os.path.join(rel, R[k])):
            raise SystemExit("FAILED: fab_notes: %s is not in %s (run mfg/make_release.py first)" % (R[k], rel))
    R["bom_rows"] = list(csv.DictReader(open(os.path.join(rel, R["bom"]), encoding="utf-8")))
    R["bom_refs"] = {r.strip() for row in R["bom_rows"] for r in row["Designator"].split(",") if r.strip()}
    codes = collections.Counter(row["LCSC"] for row in R["bom_rows"])
    R["dup_codes"] = sorted(c for c, n in codes.items() if n > 1)
    R["no_code"] = sorted(row["LCSC"] for row in R["bom_rows"] if not re.fullmatch(r"C\d+", row["LCSC"].strip()))
    cpl = list(csv.DictReader(open(os.path.join(rel, R["cpl"]), encoding="utf-8")))
    R["sides"] = collections.Counter(r["Layer"].strip().lower() for r in cpl)
    R["cpl_refs"] = {r["Designator"] for r in cpl}
    R["zip_names"] = zipfile.ZipFile(os.path.join(rel, R["zip"])).namelist()
    hand = os.path.join(rel, name + "_by_hand.csv")
    R["by_hand"] = {r.strip() for row in csv.DictReader(open(hand, encoding="utf-8")) for r in row["Designators"].split(",")} \
        if os.path.exists(hand) else set()
    notes = os.path.join(rel, "RELEASE_NOTES.md")
    m = re.match(r"# .* release notes \((.*)\)\s*$", open(notes, encoding="utf-8").readline()) if os.path.exists(notes) else None
    R["label"] = m.group(1) if m else None
    return R


def netlist():
    """{ref: value, footprint, LCSC, MPN, dnp, production} from the netlist (as mfg/make_release.netlist_parts)."""
    doc = parse(open(BI.NETLIST, encoding="utf-8").read())[0]
    out = collections.OrderedDict()
    for c in kids(kid(doc, "components"), "comp"):
        fields = {}
        fl = kid(c, "fields")
        for f in kids(fl, "field") if fl else []:
            if len(f) > 2:
                fields[val(kid(f, "name"))] = val(f, 2)
        props = {val(kid(p, "name")) for p in kids(c, "property") if kid(p, "name")}
        out[val(kid(c, "ref"))] = dict(value=val(kid(c, "value")), fp=(val(kid(c, "footprint")) or "").split(":")[-1],
                                       lcsc=fields.get("LCSC") or "", mpn=fields.get("MPN") or "", dnp="dnp" in props,
                                       production=fields.get("Production") == "DNP")
    return out


def excluded(parts, R, B):
    """The parts JLCPCB does not fit: (rows for excluded_from_assembly.csv, {why: refs} of the rest).  A row is a part
    the schematic marks DNP, or one a --production release left off (its field Production = DNP): its pads are on the
    board, bare.  The rest have nothing to order: fitted by hand, or copper only (a test pad, a hole, a printed stub)."""
    side = {f["ref"]: "Bottom" if f["back"] else "Top" for f in B["fps"]}
    rows, rest = [], collections.OrderedDict()
    for ref in sorted(parts, key=lambda r: (re.sub(r"\d+", "", r), int(re.sub(r"\D", "", r) or 0))):
        p = parts[ref]
        if ref in R["bom_refs"]:
            continue
        why = "DNP in the schematic" if p["dnp"] else "Production = DNP: left off this production release" if p["production"] \
            else None
        if why:
            rows.append([ref, p["value"], p["fp"], p["lcsc"], p["mpn"], side.get(ref, "not on the board"), why])
        else:
            rest.setdefault("fitted by hand (%s_by_hand.csv)" % R["name"] if ref in R["by_hand"] else
                            "no part to fit (copper only)" if not (p["lcsc"] or p["mpn"]) else
                            "NOT ON THE BOM though it has a part number", []).append(ref)
    return rows, rest


# ---- the stack-up and the impedance table ---------------------------------------------------------------------------
def _by_path(path, name):
    if not os.path.exists(path):
        return None
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(m)
    except Exception as e:                   # a table that cannot be read is no table; the notes say so
        sys.stderr.write("fab_notes: %s: %s\n" % (os.path.relpath(path, ROOT), e))
        return None
    return m


def stack_table(B, name):
    """The design's own table for the stack-up `name` (sim/em_lib/stacks.py STACKS: its layers top-down and the line
    geometries solved on it), or None.  `name` None: the table's stack for this board file."""
    st = _by_path(os.path.join(ROOT, "sim", "em_lib", "stacks.py"), "_fab_notes_stacks")
    if not st or not hasattr(st, "STACKS"):
        return None
    name = name or st.for_board(B["path"], BI.NAME)
    S = st.STACKS.get(name)
    return S if S and S.get("n_cu") == len(B["copper"]) else None


def net_classes(B):
    """(classes {name: dict}, a function net -> class name) from the .kicad_pro beside the board (the released rules).
    KiCad reads a pattern as the whole net name, with wildcards."""
    pro = os.path.splitext(B["path"])[0] + ".kicad_pro"
    if not os.path.exists(pro):
        return {}, lambda net: "Default"
    ns = json.load(open(pro)).get("net_settings", {})
    pats = [(x["netclass"], x["pattern"]) for x in ns.get("netclass_patterns", [])]
    exact = {p: c for c, p in pats if not any(ch in p for ch in "*?[")}
    wild = [(c, p) for c, p in pats if any(ch in p for ch in "*?[")]

    def of(net):
        if net in exact:
            return exact[net]
        return next((c for c, p in wild if fnmatch.fnmatchcase(net, p)), "Default")
    return {c["name"]: c for c in ns.get("classes", [])}, of


def pair_nets(B, out=None):
    """[(name, P leg's nets, N leg's nets)] with the board's full net names: every pair sim/pair_skew.py follows on this
    board (its list is the board's: PAIRS_BY_BOARD), each leg through its series parts.  [] where there is none."""
    sim = os.path.join(ROOT, "sim")
    sys.path.insert(0, sim)                  # only while it is read: sim/ must not shadow gen/ or tools/ for the caller
    try:
        import pair_skew as PS
        rows = PS.measure(B["path"], BI.NAME, out=lambda t: None)
    except Exception as e:
        if out:
            out("  (sim/pair_skew.py could not follow the pairs: %s)" % e)
        return []
    finally:
        sys.path.remove(sim)
    full = collections.defaultdict(list)
    for n in {s[6] for s in B["segs"]}:
        full[n.split("/")[-1]].append(n)
    return [(r["pair"], [f for n in r["p_nets"] for f in full.get(n, [])], [f for n in r["n_nets"] for f in full.get(n, [])])
            for r in rows if r.get("p_nets") and r.get("n_nets")]


def _pt_seg(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 < 1e-12 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L2))
    return math.hypot(px - ax - t * dx, py - ay - t * dy)


def _merged(cover):
    """[(lo, hi, ...)] as disjoint stretches [(lo, hi)]."""
    out = []
    for lo, hi, *_ in sorted(cover):
        if out and lo <= out[-1][1]:
            out[-1][1] = max(out[-1][1], hi)
        else:
            out.append([lo, hi])
    return out


class Pours:
    """The pours of some layers as saved in the board file, for "how far is the nearest pour from this track's edge"."""

    def __init__(self, text, layers):
        self.grid = {}
        for lay, polys in fills(text, layers).items():
            G = self.grid[lay] = collections.defaultdict(list)
            for net, pts in polys:
                for (ax, ay), (bx, by) in zip(pts, pts[1:] + pts[:1]):
                    for cx in range(int(min(ax, bx)), int(max(ax, bx)) + 1):
                        for cyy in range(int(min(ay, by)), int(max(ay, by)) + 1):
                            G[(cx, cyy)].append((ax, ay, bx, by, net))

    def gaps(self, segs, step=0.25):
        """For tracks [(x1, y1, x2, y2, w, layer, net)]: each sample point's distance from the track's edge to the
        nearest pour of another net on its layer, mm (None: no pour within POUR_REACH)."""
        out = []
        for x1, y1, x2, y2, w, lay, net in segs:
            G = self.grid.get(lay, {})
            n = max(1, int(math.hypot(x2 - x1, y2 - y1) / step))
            for k in range(n + 1):
                px, py = x1 + (x2 - x1) * k / n, y1 + (y2 - y1) * k / n
                best = None
                for cx in range(int(px - POUR_REACH), int(px + POUR_REACH) + 1):
                    for cyy in range(int(py - POUR_REACH), int(py + POUR_REACH) + 1):
                        for ax, ay, bx, by, fnet in G.get((cx, cyy), ()):
                            if fnet != net:
                                d = _pt_seg(px, py, ax, ay, bx, by)
                                if best is None or d < best:
                                    best = d
                out.append(None if best is None or best - w / 2 > POUR_REACH else best - w / 2)
        return out


def _gap_text(gaps, want=None):
    """How the pour sits beside a set of sample points: (median, '0.25 mm as filled (76 % of its length within 0.02 of
    0.25, least 0.25)').  `want`: the gap the design assumes; else the share is counted round the median."""
    have = sorted(x for x in gaps if x is not None)
    if not have:
        return None, "no pour within %s mm on its layer" % g(POUR_REACH)
    med = have[len(have) // 2]
    ref = med if want is None else want
    share = 100.0 * sum(1 for x in have if abs(x - ref) <= GAP_TOL) / len(gaps)
    return med, "%.2f mm as filled (%d %% of its length within %s of %.2f, least %.2f%s)" % (
        med, round(share), g(GAP_TOL), ref, have[0],
        "" if round(100.0 * (len(gaps) - len(have)) / len(gaps)) == 0 else "; %d %% has no pour within %s mm" % (
            round(100.0 * (len(gaps) - len(have)) / len(gaps)), g(POUR_REACH)))


def pair_buckets(segs, pairs):
    """{(layer, leg width, gap or None): mm of leg} over `segs`, the pair legs' tracks, each against its partner leg's
    on the same layer: parallel and no further than GAP_REACH edge to edge is coupled at that gap; the rest of the leg
    runs apart (None)."""
    partner = collections.defaultdict(set)
    for _name, P, N in pairs:
        for a in P:
            partner[a].update(N)
        for b in N:
            partner[b].update(P)
    by = collections.defaultdict(list)
    for s in segs:
        by[(s[6], s[5])].append(s)
    out = collections.Counter()
    for (net, lay), mine in by.items():
        others = [o for pn in partner[net] for o in by.get((pn, lay), [])]
        for x1, y1, x2, y2, w, _l, _n in mine:
            L = math.hypot(x2 - x1, y2 - y1)
            if L < 1e-6:
                continue
            ux, uy = (x2 - x1) / L, (y2 - y1) / L
            cover = []
            for a, b, c, d, w2, _l2, _n2 in others:
                M = math.hypot(c - a, d - b)
                if M < 1e-6 or abs(ux * (c - a) / M + uy * (d - b) / M) < 0.996:
                    continue
                gap = abs((a - x1) * -uy + (b - y1) * ux) - (w + w2) / 2
                if gap > GAP_REACH or gap < -0.01:
                    continue
                p0, p1 = (a - x1) * ux + (b - y1) * uy, (c - x1) * ux + (d - y1) * uy
                lo, hi = max(0.0, min(p0, p1)), min(L, max(p0, p1))
                if hi > lo:
                    cover.append((lo, hi, round(gap, 2)))
            done = 0.0
            for lo, hi, gap in sorted(cover):            # each stretch of the leg once, at its first partner piece
                lo = max(lo, done)
                if hi > lo:
                    out[(lay, w, gap)] += hi - lo
                    done = hi
            apart = L - sum(hi - lo for lo, hi in _merged(cover))
            if apart > 1e-6:
                out[(lay, w, None)] += apart
    return out


def _len(segs):
    return sum(math.hypot(s[2] - s[0], s[3] - s[1]) for s in segs)


def impedance(B, S, o, out=None):
    """The impedance table's text (a list of lines), what a person must look at ([text]) and a summary, from the stack
    table's line geometries, the released project's net classes and the board's own copper.
    - A 50 ohm line is a track of a net in the class whose width is the stack table's 50 ohm width, laid at that
      width on a layer the table solves.  The same nets' track at any other width is listed, never controlled.
    - A pair is what sim/pair_skew.py follows on this board (and any net bound to the project's pair class)."""
    L, owner = [], []
    lines = {("F.Cu" if k == "F" else "B.Cu" if k == "B" else k + ".Cu"): v for k, v in S.get("lines", {}).items()}
    lines = {k: v for k, v in lines.items() if k in B["copper"]}
    cu = B["copper"]
    num = {l: "L%d" % (i + 1) for i, l in enumerate(cu)}
    classes, cls_of = net_classes(B)
    w50s = {v["w50"] for v in lines.values() if "w50" in v}
    prs = {tuple(v["pair"][:2]) for v in lines.values() if "pair" in v}
    se_cls = sorted(n for n, c in classes.items() if n != "Default" and any(abs(c.get("track_width", 0) - w) < 1e-6 for w in w50s))
    pr_cls = sorted(n for n, c in classes.items() if n != "Default" and n not in se_cls and
                    (c.get("diff_pair_width"), c.get("diff_pair_gap")) in prs)
    pairs = pair_nets(B, out)
    nets = {s[6] for s in B["segs"]}
    in_pr_cls = {n for n in nets if cls_of(n) in pr_cls}
    pnets = {n for _nm, P, N in pairs for n in P + N} | in_pr_cls
    se_nets = {n for n in nets if cls_of(n) in se_cls}
    control = o["impedance_control"]
    asked = set(o["impedance_for"]) if control != "No requirement" else set()

    def is_line(s):
        ln = lines.get(s[5], {})
        return s[6] in se_nets and "w50" in ln and abs(s[4] - ln["w50"]) < 1e-6

    def refs(lay):
        r = lines.get(lay, {}).get("ref")
        if not r:                                        # the copper layers next to it
            i = cu.index(lay)
            r = [cu[j] for j in (i - 1, i + 1) if 0 <= j < len(cu)]
        return " and ".join("%s %s" % (num[x], x) for x in r)

    def wrap(text, indent="  "):
        return _wrap(text, 118, initial_indent=indent, subsequent_indent=indent + "  ")

    line_segs = collections.defaultdict(list)            # layer -> the 50 ohm lines' tracks
    other = collections.defaultdict(list)                # (layer, width) -> the 50 ohm nets' other track
    leg_segs = []                                        # the pair legs' track that is not a 50 ohm line
    for s in B["segs"]:
        if is_line(s):
            line_segs[s[5]].append(s)
        elif s[6] in pnets:
            leg_segs.append(s)
        elif s[6] in se_nets:
            other[(s[5], s[4])].append(s)
    pours = Pours(B["text"], sorted(set(line_segs) | {s[5] for s in leg_segs}))
    L += ["%s rev %s -- IMPEDANCE TABLE for JLCPCB" % (BI.NAME, BI.REV), ""]
    L += wrap("Order: stack-up %s, Impedance Control %s.  Written %s by mfg/fab_notes.py from %s (md5 %s), the design's "
              "stack table (sim/em_lib/stacks.py) and the released project's net classes.  Lengths and widths in mm."
              % (S["name"], control, datetime.date.today().isoformat(), os.path.basename(B["path"]), B["md5"][:12]), "")
    L += ["", "Layers, top to bottom (%s mm):" % g(S.get("total_mm") or sum(l[2] for l in S["layers"]))]
    for nm, kind, t, mat, _f in S["layers"]:
        L.append("  %-10s %-8s %-7s%s" % ((num[nm] + " " + nm) if kind == "cu" else "", "copper" if kind == "cu" else mat,
                                          g(t), ("   " + S.get("roles", {}).get(nm, "")) if kind == "cu" else ""))
    L += [""] + wrap(o["impedance_note"], "") + [""]
    # the single-ended lines
    L.append("CONTROLLED: hold each row to its target within %s." % control if "single" in asked else
             "NOT CONTROLLED (the order's Impedance Control binds none of these).  The 50 ohm lines, for the record:")
    L.append("  %-4s %-10s %-36s %-7s %-7s %-24s %-8s %-8s %s" % ("row", "layer", "kind", "width", "gap", "reference",
                                                                 "target", "length", "nets"))
    rows = []
    for lay in [l for l in cu if l in line_segs]:
        ln, segs = lines[lay], line_segs[lay]
        med, gt = _gap_text(pours.gaps(segs), ln.get("s"))
        names = sorted({s[6].split("/")[-1] for s in segs})
        n = len(rows) + 1
        rows.append((n, lay, med, gt, names))
        L.append("  %-4d %-10s %-36s %-7s %-7s %-24s %-8s %-8s %d" % (
            n, num[lay] + " " + lay, "single-ended coplanar, ground below" if lay in (cu[0], cu[-1]) else
            "single-ended coplanar stripline", g(ln["w50"]), g(round(med, 2)) if med is not None else "none", refs(lay),
            "%d ohm" % TARGET_SINGLE, "%.1f" % _len(segs), len(names)))
    if not rows:
        L.append("  (no track has the 50 ohm width on a layer the stack table solves)")
    for n, lay, med, gt, names in rows:
        ln = lines[lay]
        L.append("")
        L += wrap("row %d: the pour beside it: %s.  The stack table's %d ohm line here is %s mm wide with the pour %s mm "
                  "off%s." % (n, gt, TARGET_SINGLE, g(ln["w50"]), g(ln.get("s", 0)),
                              ("; its own solve of that, as built: %s ohm" % g(ln["z"])) if "z" in ln else ""))
        stray = collections.Counter()
        for s in B["segs"]:
            if s[5] == lay and abs(s[4] - ln["w50"]) < 1e-6 and s[6] not in se_nets:
                stray[s[6].split("/")[-1]] += math.hypot(s[2] - s[0], s[3] - s[1])
        if stray:
            t = "%.1f mm of other nets' track on %s is also %s mm wide (%s)" % (
                sum(stray.values()), lay, g(ln["w50"]), ", ".join(sorted(stray)[:8]) + (" ..." if len(stray) > 8 else ""))
            L += wrap("  " + t + ": not part of this row.", "  ")
            if sum(stray.values()) >= 5.0:
                owner.append("impedance row %d: %s: a fab that picks lines by width would take it too" % (n, t))
        L += wrap("nets: " + ", ".join(names), "    ")
        if med is not None and ln.get("s") is not None and abs(med - ln["s"]) > GAP_TOL:
            owner.append("impedance row %d (%s, %s mm): the pour sits %.2f mm from the line as filled, and the stack "
                         "table's solve (%s ohm) is for %s mm" % (n, lay, g(ln["w50"]), med, g(ln.get("z", 0)), g(ln["s"])))
        if "z" in ln and "single" in asked and abs(ln["z"] - TARGET_SINGLE) > 0.05 * TARGET_SINGLE:
            owner.append("impedance row %d (%s, %s mm): the design's own solve of the line as drawn is %s ohm against "
                         "the %d ohm target: inside %s, but JLCPCB's calculator decides whether it asks to change the "
                         "width" % (n, lay, g(ln["w50"]), g(ln["z"]), TARGET_SINGLE, control))
    for lay in [l for l in cu if "w50" in lines.get(l, {}) and l not in line_segs]:
        L.append("  (%s %s: the table's %d ohm width is %s mm; no track of the 50 ohm nets has it there)"
                 % (num[lay], lay, TARGET_SINGLE, g(lines[lay]["w50"])))
    # where the numbers come from
    rl = _by_path(os.path.join(ROOT, "sim", "rf_lines.py"), "_fab_notes_rf_lines")
    src = ["sim/em_lib/stacks.py %s" % ", ".join("%s %s/%s" % (k.split(".")[0], g(lines[k]["w50"]), g(lines[k].get("s", 0)))
                                                 for k in cu if "w50" in lines.get(k, {}))]
    if rl:
        src.append("sim/rf_lines.py RF_W %s, RF_GAP %s, IN2_W %s, pairs %s/%s" % tuple(
            g(getattr(rl, k, 0)) for k in ("RF_W", "RF_GAP", "IN2_W", "DIFF_W", "DIFF_GAP")))
    src.append("the project's classes " + ", ".join(
        "%s %s (pairs %s/%s)" % (n, g(classes[n].get("track_width", 0)), g(classes[n].get("diff_pair_width", 0)),
                                 g(classes[n].get("diff_pair_gap", 0))) for n in se_cls + pr_cls))
    L += [""] + wrap("Where the widths and gaps come from (they must agree): " + "; ".join(src) + ".", "")
    top = lines.get(cu[0], {})
    if rl and "w50" in top and (abs(getattr(rl, "RF_W", 0) - top["w50"]) > 1e-6 or abs(getattr(rl, "RF_GAP", 0) - top.get("s", 0)) > 1e-6):
        owner.append("the stack table's top-layer %d ohm line (%s/%s mm) is not sim/rf_lines.py's RF_W/RF_GAP (%s/%s): one of "
                     "the two is stale" % (TARGET_SINGLE, g(top["w50"]), g(top.get("s", 0)), g(rl.RF_W), g(rl.RF_GAP)))
    # the pairs
    pk = pair_buckets(leg_segs, pairs) if pairs else {}
    yes = "pairs" in asked
    L += [""] + wrap(("CONTROLLED PAIRS: hold each coupled row to %d ohm differential within %s." % (TARGET_PAIR, control)) if yes
                     else "NOT CONTROLLED, build exactly as drawn: the differential pairs.  %d ohm is the design's aim; the "
                     "widths and gaps below are what was laid and simulated." % TARGET_PAIR, "")
    L.append("  %d pairs, each followed leg by leg (sim/pair_skew.py's list for this board).  Lengths are mm of LEG: a pair "
             "counts twice." % len(pairs))
    L.append("  %-10s %-10s %-24s %-24s %-8s %s" % ("layer", "leg width", "gap between the legs", "reference", "length", "note"))
    groups = collections.defaultdict(dict)
    for (lay, w, gap), mm_ in pk.items():
        groups[(lay, w)][gap] = mm_
    for lay, w in sorted(groups, key=lambda k: (cu.index(k[0]), k[1])):
        gaps, ln = groups[(lay, w)], lines.get(lay, {})
        main = sorted(gp for gp, v in gaps.items() if gp is not None and v >= 10.0)
        rest = {gp: v for gp, v in gaps.items() if gp is not None and gp not in main}
        for gp in main:
            note = "no solve of this geometry in the stack table"
            if "pair" in ln and abs(w - ln["pair"][0]) < 1e-6 and abs(gp - ln["pair"][1]) < 0.011:
                note = "the stack table's pair (%s/%s with the pour %s off): %s ohm as built" % (
                    g(ln["pair"][0]), g(ln["pair"][1]), g(ln["pair"][2]), g(ln.get("zdiff", 0)))
            L.append("  %-10s %-10s %-24s %-24s %-8s %s" % (num[lay] + " " + lay, g(w), g(gp), refs(lay), "%.1f" % gaps[gp], note))
        if sum(rest.values()) >= 0.5:
            L.append("  %-10s %-10s %-24s %-24s %-8s %s" % (num[lay] + " " + lay, g(w), g(min(rest)) if len(rest) == 1 else "%s to %s (in all)" % (g(min(rest)), g(max(rest))),
                                                          refs(lay), "%.1f" % sum(rest.values()), "the legs closing in or parting"))
        if gaps.get(None, 0) >= 0.5:
            L.append("  %-10s %-10s %-24s %-24s %-8s %s" % (num[lay] + " " + lay, g(w), "apart", refs(lay), "%.1f" % gaps[None],
                                                          "each leg alone, over %s mm from its partner" % g(GAP_REACH)))
    by_lw = collections.defaultdict(list)
    for s in leg_segs:
        by_lw[(s[5], s[4])].append(s)
    near = []
    for lay, w in sorted(by_lw, key=lambda k: (cu.index(k[0]), k[1])):
        if _len(by_lw[(lay, w)]) >= 10.0:
            have = sorted(x for x in pours.gaps(by_lw[(lay, w)], 0.5) if x is not None)
            if have:
                near.append("%s %s mm legs: nearest %.2f, median %.2f" % (lay, g(w), have[0], have[len(have) // 2]))
    if near:
        L += wrap("The pour beside the legs, as filled (mm from the leg's edge): " + "; ".join(near) + ".")
    if pr_cls and not in_pr_cls:
        L += wrap("The project's pair class (%s) binds no net in this release, so its pour rule in the .kicad_dru applies "
                  "to nothing: the pours beside the pairs stand at the zones' own clearance, as measured above."
                  % ", ".join(pr_cls))
    if not pairs:
        L.append("  (no pair list for this board in sim/pair_skew.py: nothing followed)")
    if pairs and not yes and control != "No requirement":
        owner.append("the %d differential pairs are NOT in the impedance order (gen/board_info.ORDER impedance_for): they "
                     "are built as drawn and simulated; adding \"pairs\" would let JLCPCB resize them toward %d ohm"
                     % (len(pairs), TARGET_PAIR))
    # what else the 50 ohm nets carry
    if other:
        L += [""] + wrap("NOT CONTROLLED, build exactly as drawn: the 50 ohm nets' track at other widths (necks into pins, "
                         "ties, feeds): " + "; ".join("%s %s mm wide, %.1f mm" % (lay, g(w), _len(other[(lay, w)]))
                                                      for lay, w in sorted(other, key=lambda k: (cu.index(k[0]), k[1]))) + ".", "")
    return L, owner, dict(rows=len(rows), pairs=len(pairs), se_classes=se_cls, pair_classes=pr_cls)


def into_zip(zpath, name, data):
    """Put one file into the Gerber zip, replacing an earlier copy (so a second run leaves one), every other member
    byte for byte with its own date."""
    tmp = zpath + ".tmp"
    with zipfile.ZipFile(zpath) as zin, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
        for info in zin.infolist():
            if info.filename != name:
                zout.writestr(info, zin.read(info.filename), zipfile.ZIP_DEFLATED)
        if data is not None:
            zout.writestr(name, data)
    os.replace(tmp, zpath)


# ---- the notes ------------------------------------------------------------------------------------------------------
def write(release=None, board=None, label=None, out=print):
    """Write FABRICATION_NOTES.txt, IMPEDANCE_TABLE.txt (and into the Gerber zip) and excluded_from_assembly.csv into
    `release`.  Returns a dict: `changes` (fields off JLCPCB's default), `owner` (what a person must decide: the
    release notes list them), `excluded`, `impedance_rows`, `bom_lines`."""
    rel = os.path.abspath(release or os.path.join(ROOT, "mfg", "release"))
    o = order()
    B = read_board(os.path.abspath(board or BI.PCB))
    R = read_release(rel)
    parts = netlist()
    b8666 = b8666_remark(B, parts, os.path.splitext(B["path"])[0] + ".kicad_dru")   # (for the PCB Remark)
    label = label or R["label"] or "DRAFT"
    owner = []
    n_cu = len(B["copper"])
    x0, y0, x1, y1 = B["box"]
    S = stack_table(B, o["stackup"])
    stack_name = o["stackup"] or (S["name"] if S else "JLC%02d161H-7628" % n_cu if n_cu > 2 else "No")
    total = (S.get("total_mm") or sum(l[2] for l in S["layers"])) if S else None
    m = re.match(r"JLC(\d\d)(\d\d)", stack_name)
    if m and (int(m.group(1)) != n_cu or abs(int(m.group(2)) / 10.0 - float(o["thickness"].rstrip("m"))) > 1e-6):
        raise SystemExit("FAILED: fab_notes: the order's stack-up %s is not a %d-layer %s one (gen/board_info.ORDER "
                         "against the board file)" % (stack_name, n_cu, o["thickness"]))
    control = o["impedance_control"] or ("+-10%" if S and S.get("lines") else "No requirement")
    o["impedance_control"] = control
    # vias and holes
    kinds = collections.Counter((v["size"], v["drill"]) for v in B["vias"])
    th = [p["drill"] for f in B["fps"] for p in f["pads"] if p["kind"] == "thru_hole" and p["drill"] > 0]
    small = min(kinds, key=lambda k: (k[1], k[0])) if kinds else None      # (pad, drill) of the smallest via
    import cost_estimate as CE
    n_holes, area_cm2 = len(B["vias"]) + sum(1 for f in B["fps"] for p in f["pads"] if p["drill"] > 0), CE.board_area()
    if n_holes / (area_cm2 * 1e-4) > CE.HOLES_FREE:
        owner.append("%s holes in %.0f cm2 are about %s a square metre, and JLCPCB charges extra above %s: read the charge "
                     "off its quotation" % ("{:,}".format(n_holes), area_cm2, "{:,}".format(int(round(n_holes / (area_cm2 * 1e-4), -3))),
                                            "{:,}".format(CE.HOLES_FREE)))
    hole = min(([small[1]] if small else []) + th) if (small or th) else None
    if small:
        opt = next(((h, d) for h, d in VIA_OPTIONS if h <= hole + 1e-6 and d[0] <= small[0] + 1e-6), VIA_OPTIONS[-1])
    else:
        opt = VIA_OPTIONS[0]
    minvia = "%smm/(%s/%smm)" % (g(opt[0]), g(opt[1][0]), g(opt[1][1]))
    cut, exposed, near = vias_in_pads(B)
    own_tent = sum(1 for v in B["vias"] if v["own_tenting"])
    declared = bool(getattr(BI, "VIA_IN_PAD", False))
    cov_default = "Epoxy Filled & Capped" if n_cu >= 6 else "Tented"
    covering, cov_why, cov_owner = via_covering(B, n_cu, cut, exposed, declared, own_tent)
    owner += cov_owner
    minvia_cost = via_option_cost(small, n_cu)
    # the edges
    edges = edge_parts(B)
    clamps = [e for e in edges if e[4]]
    not_rect = B["edge_items"].get("line", 0) + B["edge_items"].get("arc", 0) > 8 or B["edge_items"].get("line", 0) > 4
    by_fp = collections.OrderedDict()
    for ref, name, over, pads, cl in edges:
        by_fp.setdefault((name, pads, cl), []).append((ref, over))
    edge_txt = "; ".join("%s (%s): %s, %s" % (" ".join(r for r, _ in v), k[0], k[1], "STRADDLES the edge" if k[2]
                                              else "on one face, nothing grips the board") for k, v in by_fp.items())
    reminder = "Yes"
    if total is None:
        rem_why = "if the form says the stack-up's actual thickness is not %s: no stack table here gives it; check any " \
                  "connector or slot that grips the board's edge before answering" % o["thickness"]
    else:
        rem_why = "it says 'The actual thickness of this stackup is %smm (tolerance +-10%%), not %s ... Do you still want " \
                  "to select this stackup?' (seen for JLC06161H-7628 on %s).  " % (g(total), o["thickness"], "2026-10-09")
        if clamps:
            reminder = "OWNER: check first"
            rem_why += "NOT YET: %s straddle%s the board's edge.  Read the connector's data sheet for the board thickness its " \
                       "slot takes and compare %s mm (+-10 %%) before answering Yes" % (
                           ", ".join(e[0] for e in clamps), "s" if len(clamps) == 1 else "", g(total))
            owner.append("the stack-up builds %s mm, not %s: %s straddle%s the edge (%s); its board-thickness range decides "
                         "the Reminder dialog's answer" % (g(total), o["thickness"], ", ".join(e[0] for e in clamps),
                                                           "s" if len(clamps) == 1 else "", clamps[0][1]))
        else:
            rem_why += "YES: no connector clamps the board's edge%s%s, and the impedances depend on the dielectric under " \
                       "each line, not on the total" % (
                           (" (at the edges: " + edge_txt + ")") if edges else " (no part reaches past the outline)",
                           ("; " + o["edge_note"]) if o["edge_note"] else "")
    # assembly
    sides = [s for s in ("top", "bottom") if R["sides"].get(s)]
    both = len(sides) == 2
    pcba_type = o["pcba_type"] or ("Standard" if both or stack_name != "No" else "Economic")
    ex_rows, ex_rest = excluded(parts, R, B)
    over_edges = sorted({k for e in edges for k in e[2]})
    # the impedance table
    imp_lines, imp_info = [], dict(rows=0, pairs=0)
    if S and S.get("lines"):
        imp_lines, imp_owner, imp_info = impedance(B, S, o, out)
        owner += imp_owner
    if control != "No requirement" and not imp_info["rows"]:
        raise SystemExit("FAILED: fab_notes: the order asks for Impedance Control %s, which obliges an impedance table, and "
                         "there is none to write: %s" % (control, "no track has the stack table's 50 ohm width" if S else
                                                         "no stack table for %s in sim/em_lib/stacks.py" % stack_name))
    table = control != "No requirement"
    if table:
        open(os.path.join(rel, "IMPEDANCE_TABLE.txt"), "w").write("\n".join(imp_lines) + "\n")
        into_zip(os.path.join(rel, R["zip"]), "IMPEDANCE_TABLE.txt", "\n".join(imp_lines) + "\n")
    else:
        if os.path.exists(os.path.join(rel, "IMPEDANCE_TABLE.txt")):
            os.remove(os.path.join(rel, "IMPEDANCE_TABLE.txt"))
        if "IMPEDANCE_TABLE.txt" in R["zip_names"]:
            into_zip(os.path.join(rel, R["zip"]), "IMPEDANCE_TABLE.txt", None)
    # the panel request (2026-12-01): written whenever a part overhangs the outline, so JLCPCB's rails and tabs miss it
    P = panel_plan(B, edges) if edges else None
    panel_lines = panel_text(P, B) if P else []
    for f in ("PANEL_REQUEST.txt", "PANEL_REQUEST.png"):
        if os.path.exists(os.path.join(rel, f)):
            os.remove(os.path.join(rel, f))
    if P:
        open(os.path.join(rel, "PANEL_REQUEST.txt"), "w").write("\n".join(panel_lines) + "\n")
        into_zip(os.path.join(rel, R["zip"]), "PANEL_REQUEST.txt", "\n".join(panel_lines) + "\n")
        draw_panel(P, B, os.path.join(rel, "PANEL_REQUEST.png"))
        owner.append("JLCPCB's production file shows the panel: check its rails are on the %s edges only, the routed gaps "
                     "(%s) and no tab at a jack, against PANEL_REQUEST.png, before confirming" % (
                         " and ".join(P["rails"]), ", ".join("%s %s mm" % (k, g(v)) for k, v in P["gap"].items())))
        if not P["ok"]:
            owner.append("the panel request has no edge pair with room for tabs on both edges: ask JLCPCB how to hold it")
    elif "PANEL_REQUEST.txt" in R["zip_names"]:
        into_zip(os.path.join(rel, R["zip"]), "PANEL_REQUEST.txt", None)
    with open(os.path.join(rel, "excluded_from_assembly.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["Designator", "Value", "Footprint", "LCSC", "MPN", "Side", "Why"])
        w.writerows(ex_rows)
    # the form's values
    # a leg's hole is over 0.4 mm; the 0.25 mm holes in a filter's ground pad are vias drawn as pads
    n_th = sum(1 for f in B["fps"] if f["ref"] in R["cpl_refs"] and any(p["kind"] == "thru_hole" and p["drill"] > 0.4 for p in f["pads"]))
    prepreg = next((l[2] for l in S["layers"] if l[1] == "d"), None) if S else None
    # (2026-12-24) the form's two remark boxes take one line of REMARK_MAX characters each and cut off the rest, so each
    # asks for the most in the fewest words; PANEL_REQUEST.txt (in the zip) and the items for a person carry the rest
    pcb_remark, asm_remark = remarks(B, R, parts, P, edges, covering, b8666)
    if b8666:
        owner.append("the production file keeps the pads and the mask openings of %s" % b8666[1])
    subs = {
        "<zip>": R["zip"], "<bom>": R["bom"], "<cpl>": R["cpl"],
        "<layers>": "%d%s" % (n_cu, " (High Precision PCB)" if n_cu >= 6 else ""), "<hp>": "",
        "<dims>": "%s x %s mm" % (g(x1 - x0), g(y1 - y0)),
        "<outline>": (" (%s)" % BI.OUTLINE_DESC) if getattr(BI, "OUTLINE_DESC", "") else "",
        "<pcbs>": str(o["pcb_qty"]), "<pcbas>": str(o["pcba_qty"]), "<product>": o["product_type"],
        "<thickness>": o["thickness"],
        "<thickness_why>": ("the form's nominal; the stack-up below builds %s mm" % g(total)) if total else "",
        "<color>": o["color"], "<silk>": o["silkscreen"], "<material>": o["material"],
        "<material_why>": "the form's default" if o["material"] == JLC_DEFAULTS["Material Type"] else (
            "High-Tg: two lead-free reflow passes on a multilayer board (JLCPCB's multilayer design guidelines, "
            "2026-11-24)" if "170" in o["material"] else ""),
        "<finish>": o["surface_finish"],
        "<finish_why>": "%d placements%s%s: OSP is used up by each reflow and by the hand soldering" % (
            len(R["cpl_refs"]), " on two sides" if both else "", ", %d of them through-hole" % n_th if n_th else ""),
        "<gold>": o["gold_thickness"], "<outer>": o["outer_copper"], "<inner>": o["inner_copper"],
        "<copper_why>": "the stack-up's" if stack_name != "No" else "",
        "<specify_stackup>": "Yes" if stack_name != "No" else "No",
        "<specify_stackup_why>": "the Layer Stackup row appears below it" if stack_name != "No" else "",
        "<stackup>": stack_name if stack_name != "No" else "No requirement",
        "<kelvin>": ("'4-Wire Kelvin Test' is selected by the form itself" if small and small[1] <= 0.15 + 1e-6 else
                     "none (only 0.15 mm holes raise it)"),
        "<kelvin_why>": ("High-precision PCBs with 0.15 mm holes get it automatically (about $17.79 on the 8-layer quote of "
                         "2026-12-01, on top of about $37.76 for the hole size); holes of 0.2 mm or more avoid both"
                         if small and small[1] <= 0.15 + 1e-6 else ""),
        "<stackup_why>": "" if stack_name == "No" else "%sif the form does not offer it, STOP and ask.  A 'special stackup': "
                         "Standard PCBA only" % ("every line of the impedance table is drawn for its %s mm of prepreg under "
                                                 "each outer layer; " % g(prepreg) if prepreg else ""),
        "<reminder>": reminder, "<reminder_why>": rem_why,
        "<impedance>": control,
        "<impedance_why>": ("appears once a stack-up is chosen.  It binds JLCPCB to IMPEDANCE_TABLE.txt, which is in the "
                            "Gerber zip (%d controlled row%s%s); without the table the order waits on an engineering question"
                            % (imp_info["rows"], "" if imp_info["rows"] == 1 else "s",
                               ", the pairs too" if "pairs" in o["impedance_for"] and imp_info["pairs"] else
                               "; the %d pairs are built as drawn" % imp_info["pairs"] if imp_info["pairs"] else ""))
        if table else "width and spacing are still held to +-20 %, and a specified stack-up fixes the dielectric",
        "<covering>": covering, "<covering_why>": cov_why, "<covering_default>": cov_default,
        "<minvia>": minvia,
        "<minvia_why>": ("the board's smallest via is %s mm drill in a %s mm pad (%d vias, %s)%s.  Price: %s.  Read the price "
                         "panel after setting it: the cart's figure is the proof (docs/TO_FETCH.md)" % (
                             g(small[1]), g(small[0]), len(B["vias"]),
                             "all alike" if len(kinds) == 1 else "%d sizes" % len(kinds),
                             "" if not th or min(th) >= small[1] else "; the smallest plated hole is a pad's, %s mm" % g(min(th)),
                             minvia_cost[0]))
        if small else "the board has no vias",
        "<mark_why>": "no order number is printed.  " + ("The board carries no JLCJLCJLCJLC text (searched)" if not B["jlc_text"]
                                                        else "THE BOARD CARRIES A JLCJLCJLCJLC TEXT (%d): it would print as "
                                                        "plain text; take it off" % B["jlc_text"]),
        "<pcba_type>": pcba_type,
        "<pcba_why>": "Economic takes neither %s" % " nor ".join(t for t in ("a special stack-up" if stack_name != "No" else "",
                                                                         "parts on two sides" if both else "") if t)
        if pcba_type == "Standard" and (both or stack_name != "No") else "",
        "<sides>": "Both Sides" if both else "Top Side" if sides == ["top"] else "Bottom Side",
        "<sides_why>": "the upload CPL places %s" % " and ".join("%d on the %s" % (R["sides"][s], s) for s in sides),
        "<rails_why>": "two %s mm rails for the line" % g(RAIL_W) + (", round an outline that is not a rectangle" if not_rect else "") + (
            ".  Parts reach past the %s edge%s (%s), so the order carries a PANEL REQUEST (below, PANEL_REQUEST.txt in the "
            "zip, the drawing PANEL_REQUEST.png): rails on the %s edges only, routed gaps %s" % (
                ", ".join(over_edges), "" if len(over_edges) == 1 else "s",
                ", ".join("%s %s mm" % (e[0], g(round(max(e[2].values()), 1))) for e in edges[:12]) + (" ..." if len(edges) > 12 else ""),
                " and ".join(P["rails"]), ", ".join("%s %s mm" % (k, g(v)) for k, v in P["gap"].items())) if P else ""),
        "<back>": (", BOTH sides (the back has %d parts)" % R["sides"]["bottom"]) if both else "",
        "<bom_why>": "the BOM is %d lines, one per LCSC code%s" % (
            len(R["bom_rows"]), "" if not R["no_code"] else "; %d without a JLCPCB code yet (%s): RELEASE_NOTES.md says what "
            "each waits on" % (len(R["no_code"]), "; ".join(R["no_code"]))) + consigned_step(rel, R),
        "<depanel>": o["depanel"],
        "<pcb_remark>": '"%s"' % pcb_remark if pcb_remark else "none",
        "<pcb_remark_why>": "%d characters of the box's %d; paste the text between the quotes, on one line" % (
            len(pcb_remark), REMARK_MAX) if pcb_remark else "",
        "<remark>": '"%s"' % asm_remark if asm_remark else "none",
        "<remark_why>": ("%d characters of the box's %d; paste the text between the quotes, on one line.  " % (
            len(asm_remark), REMARK_MAX) if asm_remark else "") +
                        "The BOM and the CPL already leave out the %d part%s of excluded_from_assembly.csv" % (
                            len(ex_rows), "" if len(ex_rows) == 1 else "s"),
    }
    if R["dup_codes"]:
        owner.append("the BOM repeats %d LCSC code%s on more than one line (%s): JLCPCB wants one line a code" % (
            len(R["dup_codes"]), "" if len(R["dup_codes"]) == 1 else "s", ", ".join(R["dup_codes"])))
    if R["bom_refs"] != R["cpl_refs"]:
        owner.append("the BOM's designators and the upload CPL's differ: %s" % ", ".join(sorted(R["bom_refs"] ^ R["cpl_refs"])[:20]))
    if "NOT ON THE BOM though it has a part number" in ex_rest:
        owner.append("parts with a part number that are neither on the BOM nor marked DNP: %s" % " ".join(
            ex_rest["NOT ON THE BOM though it has a part number"]))

    def fill(s):
        for _ in range(2):                                   # a default may itself name another field's value
            for k, v in subs.items():
                s = s.replace(k, v)
        return s
    form_lines, n_change, n_owner = [], 0, 0
    last = None
    for sec, field, value, why in FORM:
        key = field.strip()
        if field in o["form"]:
            value, why = o["form"][field]
        v, why = fill(value), fill(why)
        if key in o["why"]:                                  # the board's own reason first, then the computed one
            why = o["why"][key] + ("; " + why if why else "")
        if key == "Gold Thickness" and o["surface_finish"] != "ENIG":
            continue
        if key == "Inner Copper Weight" and n_cu <= 2:
            continue
        if field.startswith("  ") and stack_name == "No":
            continue
        if sec != last:
            form_lines.append("  %s" % sec)
            last = sec
        d = fill(JLC_DEFAULTS[key]) if key in JLC_DEFAULTS else None
        waits = v.startswith("OWNER")
        change = d is not None and v != d and not waits
        n_change += change
        n_owner += waits
        tail = ("NOT the default %s.  " % d if change else "") + why
        head = "  %s %-46s %-28s  " % ("!!" if waits else ">>" if change else "  ", field + " " + "." * max(2, 44 - len(field)), v)
        if not tail:
            form_lines.append(head.rstrip())
            continue
        pad = max(len(head), 82)
        if key in ("PCB Remark", "Assembly remark") and v.startswith('"'):     # one line, however long; the reason below it
            form_lines.append(head.rstrip())
            form_lines += [" " * 82 + t for t in _wrap(tail, WIDTH - 82)]
            continue
        wrapped = _wrap(tail, max(40, WIDTH - pad))
        form_lines.append((head.ljust(pad) + wrapped[0]).rstrip())
        form_lines += [" " * pad + t for t in wrapped[1:]]
    N = ["%s rev %s -- FABRICATION NOTES (%s)" % (BI.NAME, BI.REV, label),
         "Written %s by mfg/fab_notes.py from %s (md5 %s) and this folder's files." % (
             datetime.date.today().isoformat(), os.path.relpath(B["path"], ROOT), B["md5"][:12]),
         "Nothing is ordered or uploaded.", "",
         "JLCPCB ORDER FORM -- set it top to bottom; the fields are in the form's own order (as it was on %s)." % FORM_ORDER_DATE,
         "A line marked >> is NOT JLCPCB's default: change it, and do not leave the default named on its right.",
         ("A line marked !! waits on a person: see the end of these notes.  " if n_owner else "") + "An indented field is a dialog the form raises there.",
         "%d fields differ from JLCPCB's defaults%s." % (n_change, "; %d wait on a person" % n_owner if n_owner else ""), ""]
    N += form_lines
    # the board as read
    N += ["", "THE BOARD AS READ (%s)" % os.path.basename(B["path"]),
          "  outline: %s x %s mm (%s%s)%s" % (
              g(x1 - x0), g(y1 - y0), ", ".join("%d %s%s" % (n, k, "" if n == 1 else "s") for k, n in sorted(B["edge_items"].items())),
              "; not a plain rectangle" if not_rect else "",
              (".  The %d cut-outs are drawn on Edge.Cuts, the narrowest %s mm across: routed through the board, not plated"
               % (len(B["slots"]), g(round(min(B["slots"]), 3)))) if B["slots"] else ""),
          "  copper layers: %d (%s); the file's nominal thickness %s mm" % (n_cu, ", ".join(B["copper"]), g(B["thickness"] or 0)),
          "  vias: %d: %s.  Smallest plated hole on the board: %s mm.  Form option: %s" % (
              len(B["vias"]), "; ".join("%d of %s mm drill in a %s mm pad" % (n, g(k[1]), g(k[0])) for k, n in sorted(kinds.items())),
              g(hole) if hole else "-", minvia),
          "  via tenting in the file: front %s, back %s; vias with their own setting: %d" % (
              "yes" if B["tenting"][0] else "no", "yes" if B["tenting"][1] else "no", own_tent),
          "  via holes that cut a component pad's copper (pad shape against the drilled hole, either face, any net): %d in "
          "ordinary pads," % len(cut),
          "    %d in exposed pads (thermal vias: %s); %d more come within %s mm of a pad without cutting it"
          % (sum(exposed.values()), ", ".join("%s %d" % kv for kv in sorted(exposed.items())) or "none", near, g(NEAR_PAD))]
    for ref, pad, side, deep, bx, by_, same in cut:
        N.append("    %-6s pad %-3s %-5s at (%.2f, %.2f) mm from the outline's top-left corner: the hole reaches %.2f mm into "
                 "the pad%s" % (ref, pad, side, bx, by_, deep, "" if same else " (ANOTHER net's via)"))
    N.append("  JLCJLCJLCJLC text on the board: %s" % ("none" if not B["jlc_text"] else "%d: TAKE IT OFF" % B["jlc_text"]))
    N.append("  parts that reach past the outline (courtyard against the outline's box)%s" % (
        ": none" if not edges else "; in JLCPCB's placement preview each must point off its edge:"))
    for (name, pads, cl), v in by_fp.items():
        N += _wrap("%s: %s: %s.  %s" % (
            name, pads, "STRADDLES THE EDGE (pads on both faces): its slot must take the board's thickness" if cl else
            "sits on one face; the board's thickness does not matter to it",
            ", ".join("%s %s" % (r, "/".join("%s %s" % (k, g(round(x, 1))) for k, x in ov.items())) for r, ov in v)),
            WIDTH - 4, initial_indent="    ", subsequent_indent="      ")
    job = next((n for n in R["zip_names"] if n.endswith(".gbrjob")), None)
    if job and S:
        j = json.loads(zipfile.ZipFile(os.path.join(rel, R["zip"])).read(job))
        die = [x.get("Thickness") for x in j.get("MaterialStackup", []) if x.get("Type") == "Dielectric"]
        want = [l[2] for l in S["layers"] if l[1] == "d"]
        if die and [round(x or 0, 4) for x in die] != [round(x, 4) for x in want]:
            N += _wrap("the Gerber job file (%s) carries the board file's stack-up, which is KiCad's default (dielectrics "
                               "%s mm), not the order's (%s mm): the form's stack-up governs.  The board file has no stack-up "
                               "of its own" % (job, "/".join(g(x or 0) for x in die), "/".join(g(x) for x in want)),
                               WIDTH - 2, initial_indent="  ", subsequent_indent="    ")
            owner.append("the zip's job file states KiCad's default dielectrics, not %s's (THE BOARD AS READ): say so if JLCPCB "
                         "asks which stack-up is meant; the generator should write the stack-up into the board file" % stack_name)
    # the impedance table
    N += [""]
    if table:
        N += ["IMPEDANCE TABLE (IMPEDANCE_TABLE.txt, the same text, is in %s)" % R["zip"], ""] + ["  " + l for l in imp_lines[2:]]
    else:
        N += ["IMPEDANCE: the order asks for no impedance control, so no table is sent."]
    # the panel request
    if P:
        N += ["", "PANEL REQUEST (PANEL_REQUEST.txt, the same text, is in %s; the drawing is PANEL_REQUEST.png)" % R["zip"], ""]
        N += sum((_wrap(l, WIDTH - 2, initial_indent="  ", subsequent_indent="     ") if l else [""] for l in panel_lines[2:]), [])
    # the parts not fitted
    N += ["", "PARTS EXCLUDED FROM ASSEMBLY (excluded_from_assembly.csv): %d.  Their pads are on the board and stay bare; "
          "they are on neither the BOM nor the CPL." % len(ex_rows)]
    for r in ex_rows:
        N.append("  %-7s %-16s %-28s %-10s %-7s %s" % (r[0], r[1][:16], r[2][:28], r[3], r[5], r[6]))
    for why, refs in ex_rest.items():
        N += _wrap("also not fitted by JLCPCB, %s: %d (%s)" % (why, len(refs), " ".join(refs)), WIDTH - 2,
                           initial_indent="  ", subsequent_indent="    ")
    # the files
    in_zip = zipfile.ZipFile(os.path.join(rel, R["zip"])).namelist()
    extra = [n for n in ("IMPEDANCE_TABLE.txt", "PANEL_REQUEST.txt") if n in in_zip]
    N += ["", "FILES IN THIS FOLDER",
          "  upload: %s (%d files%s); %s (%d lines); %s (%d placements: %s)" % (
              R["zip"], len(in_zip), (", " + " and ".join(extra) + " among them") if extra else "", R["bom"],
              len(R["bom_rows"]), R["cpl"], len(R["cpl_refs"]), ", ".join("%d %s" % (R["sides"][s], s) for s in sides)),
          "  read with the order: RELEASE_NOTES.md (what is still open), PLACEMENT_CHECKS.txt (the preview, both sides), "
          "excluded_from_assembly.csv%s" % (", PANEL_REQUEST.png (the panel)" if P else ""),
          "  for reference, not uploaded: %s_cpl_kicad_native.csv, FOOTPRINT_CHECK.txt, PREVIEW_CHECK.txt, the gerbers/ folder"
          % R["name"]]
    # what the board has accepted for this release (gen/board_info.ORDER["accepted"]: [(text the item contains, why)]):
    # stated here with the reason, not left open.  The text names the figure, so a changed figure is open again.
    accepted, still = [], []
    for t in owner:
        why = next((w for k, w in o["accepted"] if k in t), None)
        (accepted if why else still).append((t, why))
    owner = [t for t, _w in still]
    if accepted:
        N += ["", "ACCEPTED FOR THIS RELEASE (stated here, not open; gen/board_info.ORDER[\"accepted\"])"]
        N += sum((_wrap("- %s: ACCEPTED, %s;" % (t, w), WIDTH - 2, initial_indent="  ", subsequent_indent="    ")
                  for t, w in accepted), [])
    N += ["", "FOR A PERSON TO DECIDE OR CHECK BEFORE ORDERING (RELEASE_NOTES.md lists these with the rest)"]
    N += sum((_wrap("- " + t + ";", WIDTH - 2, initial_indent="  ", subsequent_indent="    ") for t in owner), []) or ["  (nothing)"]
    N = [t for l in N for t in ([l] if len(l) <= WIDTH or re.match(r"  >> (PCB Remark|Assembly remark) ", l) else _wrap(l.strip(), WIDTH, initial_indent=" " * (len(l) - len(l.lstrip())),
                                                                  subsequent_indent=" " * (len(l) - len(l.lstrip()) + 2)))]
    open(os.path.join(rel, "FABRICATION_NOTES.txt"), "w").write("\n".join(N) + "\n")
    out("fab notes: %d form fields off JLCPCB's defaults, via covering %s, min via option %s, %d impedance rows, %d parts "
        "excluded, %d items for a person -> %s" % (n_change, covering, minvia, imp_info["rows"] if table else 0, len(ex_rows),
                                                 len(owner), os.path.relpath(os.path.join(rel, "FABRICATION_NOTES.txt"), ROOT)))
    return dict(changes=n_change, owner=owner, excluded=len(ex_rows), impedance_rows=imp_info["rows"] if table else 0,
                bom_lines=len(R["bom_rows"]), covering=covering, minvia=minvia, minvia_cost=minvia_cost[0],
                minvia_free=minvia_cost[1], vias_in_pads=len(cut), accepted=[(t, w) for t, w in accepted],
                panel=dict(rails=P["rails"], gap=P["gap"], size=P["size"]) if P else None)


def main(argv):
    def arg(name):
        return argv[argv.index(name) + 1] if name in argv else None
    write(arg("--release"), arg("--board"), arg("--label"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
