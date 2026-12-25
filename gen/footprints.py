"""Footprints drawn for DroneChirp-TXR (the rest are KiCad's; the SMA and MMCX are CostasLink-PYNQ-Z2's).

SMA_BWSMA-KWE-Z001
    CostasLink's edge SMA (JLCPCB's drawing of C496551, renumbered so pad 1 is the centre pin, its pad on the
    outer layers only, its launch from CostasLink's field solve on this same stack, docs/LAUNCH.md there).
    Its CPL rotation (0) was read in JLCPCB's viewer on CostasLink rev A.

MMCX_BWMMCX-KE_Vertical
    CostasLink's monitor jack (C5137198), unpopulated in production (CLAUDE_PCB.md section 9).

Samtec_QTH-020-01-F-D-DP-A
    Opal Kelly's own footprint from their SYZYGY KiCad templates (github.com/SYZYGYfpga/pcb-templates, commit
    0a54cb2, lib/SYZYGY.pretty), checked against Samtec's "Recommended PCB layout for QTH-XXX-XX-X-D-DP-XXX"
    rev H by the pin-table transcription (docs/research/PIN_TABLES.md): 40 signal pads 0.30 x 1.45 at
    y = -+3.09, the ground blade's four pads numbered 0, the two -A alignment holes (NPTH 1.02 mm at
    (+-9.24, -2.03)).  The template's two plated "MH" holes (0.8 mm at (+-10.845, -0.5), on no net) are left
    out: Samtec's drawing has none there (its only plated holes are 1.73 mm, at other positions, for the -RT1
    retention option, which this part number does not have).  Placed on B.Cu by gen/board.py.

Balun_MACOM_ETC1-1-13
    MACOM's recommended land pattern (data sheet DS-ETC1-1-13 rev V12, page 3), read by the pin-table
    transcription: five pads 1.40 x 0.76 mm, two at x = -1.715 (pin 1 at y = -1.27, pin 2 at +1.27) and three
    at x = +1.715 (pin 5 at -1.27, 4 at 0, 3 at +1.27).  mfg/footprint_check.py compares it with JLCPCB's
    drawing of C2834808.

TMP117_WSON-6_2x2mm_P0.65mm_NoEP
    KiCad's WSON-6-1EP_2x2mm_P0.65mm_EP1x1.6mm without its exposed pad: TI's TMP117 data sheet says the
    thermal pad is not connected to ground and may be left unsoldered; with no pad there is no unconnected
    copper and nothing to wick solder from under the sensor.

Rev B (2026-11-23; docs/research/REVB_PARTS.md has every footprint's source, pad map and IN/OUT positions):

pSemi_LGA-32_5x5mm_P0.5mm_EP3.08x3.08mm
    PE42540: pSemi's recommended land pattern (DOC-77985-6.01, Figure 22): 32 pads 0.34 x 0.485 mm at 0.5 mm, outer
    extent 4.90 mm, exposed pad 3.08 mm square ("EP"; the router puts its via grid in it).

MiniCircuits_GE0805C_PL-429
    LFCG-360+/-1200+/-1800+: Mini-Circuits' PL-429 (the LFCG data sheets, page 4), read off the drawing at 160 px/mm:
    the six ground lands 0.36 x 0.98 mm (solder mask free), the RF lands 0.98 x 0.34 mm reaching 1.69 mm from the
    centre, 0.25 mm (".010") from the ground copper; the ground copper round them (under solder mask) and nine of
    PL-429's 0.33 mm ground vias, drawn here as 0.45/0.25 mm vias at PL-429's places nearest the part.  Pads renumbered
    for the Filter2 symbol: IN 1 (data sheet pad 8), OUT 2 (pad 4), GND 3 (pads 1, 2, 3, 5, 6, 7).  Paste only under
    the part's terminals.

MiniCircuits_JV1210C_PL-307
    LFCV-1450+ (2026-11-25, row D): Mini-Circuits' PL-307 (the LFCV-1450+ data sheet, page 4), read off the drawing at
    224 px/mm (the .050 in via pitch): the RF lands 0.71 x 1.50 mm (.028 x .059) from 1.15 to 2.65 mm out, the ground
    lands 1.50 x 3.25 mm (.059 x .128) from 0.725 to 2.225 mm out across the line (solder mask free), 0.37-0.38 mm
    (.015) between them; the copper round them under mask.  PL-307's line beyond the lands (0.965 mm on Rogers 0.020 in)
    is not drawn: our CPWG meets the land's tip.  Of its 24 vias, the four beside the RF lands' ends are drawn (0.45/0.25
    mm); its four plugged 0.33 mm vias inside the ground lands become four tented vias under the body, in the strip
    joining the ground lands.  Pads renumbered for the Filter2 symbol: IN 1 (data sheet pad 1), OUT 2 (pad 3), GND 3
    (pads 2 and 4).  Paste only under the part's terminals.

Knowles_DLI_N016MD9S_6.35x6.35mm, Knowles_DLI_N012ME9S_8.89x7.62mm
    Knowles publishes the part's underside only ("50 ohm trace dimensions are application specific.  Ensure adequate
    grounding beneath the part."): a ground land under the body with a notch round each RF pad, the RF lands
    running 0.45 mm past the body for a fillet, a 1.2 mm grid of ground vias, paste windows between them.  IN 1, OUT 2,
    GND 3.

RF360_SMD1713-10P_1.7x1.3mm
    B8666: RF360's land pattern as drawn (data sheet page 4): rows 0.25 x 0.275 mm with their centres 0.4625 mm from the
    middle, bars 0.6 and 0.5 x 0.25.  ANT 1, CELL 9, GNSS 4; the seven ground pads all 2.

Murata_SAW_1109-5_1.1x0.9mm
    SAFFB1G56AC0F0A: Murata's recommended land pattern (Rev. L, page 2): five 0.20 x 0.25 mm pads on 0.4 mm columns.
    KiCad's Filter_1109-5_1.1x0.9mm is close but not it (0.18 mm pads at 0.385 mm).

Texas_RKS0020A_VQFN-20-1EP_2.5x4.5mm_P0.5mm_EP1x3mm
    HD3SS3212: TI's RKS0020A example board layout and stencil (SLASE74F pages 21-22): 0.25 x 0.6 mm pads, 2.3 and 4.3 mm
    between pad centres, thermal pad 1 x 3 mm with two 0.95 x 1.31 mm paste windows.  KiCad's DHVQFN-20 has 0.825 mm pads.

Harwin_S03-15100300_Ring0.6mm, Harwin_S0911-46R
    The GNSS compartments' shield: Harwin's S03-15100300 can (15 x 10 x 3 mm, DRG-03105) clipped by hand onto six
    S0911-46R SMT clips (JLCPCB places and reflows the clips; nothing is hand soldered).  The can's footprint is a
    continuous 0.6 mm ground ring on the wall line, mask open and no paste, with no courtyard (the parts inside would
    overlap it) and the clips' places drawn on F.Fab (SHIELD["clips"]); each clip is its own part and footprint, its
    2.30 x 1.20 mm pad (Harwin's) on the ring.
"""
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
VENDORED = os.path.join(HERE, "vendored")
TEMPLATES = os.path.join(ROOT, "datasheets", "syzygy-github", "pcb-templates", "KiCAD", "lib", "SYZYGY.pretty")

HEAD = '''(footprint "%(name)s"
	(version 20240108)
	(generator "dronechirp")
	(generator_version "10.0")
	(layer "F.Cu")
	(descr "%(descr)s")
	(tags "%(tags)s")
	(attr %(attr)s)
	(property "Reference" "REF**" (at 0 %(refy)g 0) (layer "F.SilkS") (effects (font (size 1 1) (thickness 0.15))))
	(property "Value" "%(name)s" (at 0 %(valy)g 0) (layer "F.Fab") (effects (font (size 1 1) (thickness 0.15))))
'''


def _rect(x0, y0, x1, y1, layer, w):
    return ('\t(fp_rect (start %g %g) (end %g %g) (stroke (width %g) (type solid)) (fill no) (layer "%s"))'
            % (x0, y0, x1, y1, w, layer))


def _line(x0, y0, x1, y1, layer, w):
    return ('\t(fp_line (start %g %g) (end %g %g) (stroke (width %g) (type solid)) (layer "%s"))'
            % (x0, y0, x1, y1, w, layer))


def _smd(num, x, y, w, h, shape="roundrect"):
    rr = ' (roundrect_rratio 0.25)' if shape == "roundrect" else ''
    return ('\t(pad "%s" smd %s (at %g %g) (size %g %g) (layers "F.Cu" "F.Paste" "F.Mask")%s)'
            % (num, shape, x, y, w, h, rr))


def _tht(num, x, y, d, drill, shape="circle", zone_connect=None):
    return ('\t(pad "%s" thru_hole %s (at %g %g) (size %g %g) (drill %g) (layers "*.Cu" "*.Mask") (remove_unused_layers no)%s)'
            % (num, shape, x, y, d, d, drill, (" (zone_connect %d)" % zone_connect) if zone_connect is not None else ""))


def sma():
    """The ECP5 board's SMA footprint (JLCPCB's drawing of C496551, through easyeda2kicad), with
    its 3D model pointed at our library."""
    import re
    text = open(os.path.join(VENDORED, "SMA-TH_BWSMA-KWE-Z001.kicad_mod"), encoding="utf-8").read()
    text = text.replace('(footprint "SMA-TH_BWSMA-KWE-Z001"', '(footprint "SMA_BWSMA-KWE-Z001"', 1)
    # JLCPCB's drawing numbers the four legs 1-4 and the centre 5; the Conn_Coaxial symbol has pin 1 =
    # the centre conductor and pin 2 = the shield (Response 8: the netlist had the RF on a leg and the
    # centre pad with no net; tools/net_check.py now fails on any pad without a net)
    n = [0]
    def renum(m):
        n[0] += 1
        return '(pad "%s"' % ("1" if m.group(1) == "5" else "2")
    text = re.sub(r'\(pad "([1-5])"', renum, text)
    assert n[0] == 5, n
    # The centre pin's 2.0 mm ring on In1, In2 and B.Cu, where nothing connects to it, was 0.41 pF of excess
    # capacitance against the planes' antipads (review B, Prompt 31).  No copper there but the plated hole; the
    # planes themselves are kept 2.2 mm from the pin by gen/routes.rf_voids' rule areas (a DRC rule never reached
    # the gerbers, Prompt 33), and tools/launch_check.py measures that in the gerbers at every release.
    i = text.index('(pad "1" thru_hole circle')
    j = text.index('(remove_unused_layers no)', i)            # the vendored pad's own line (a second one would be dropped)
    text = text[:j] + '(remove_unused_layers yes)\n\t\t(keep_end_layers yes)' + text[j + len('(remove_unused_layers no)'):]
    # The launch geometry from the field solve (gen/rf_launch.py, docs/LAUNCH.md): the centre pad's diameter.  No
    # taper (a plain circle, symmetric under rotation): the solve put a 1 mm taper within 0.05 dB of none.
    import rf_launch as RL
    text = text.replace('(size 2 2)', '(size %g %g)' % (RL.LAUNCH_PAD_OD, RL.LAUNCH_PAD_OD), 1)
    # The pad's clearance to the top pour (LAUNCH_CLEAR) is NOT a pad property: KiCad applies that to every layer,
    # every SMA and every track, and the router does not know it (build 38a: 10 DRC items at the trigger and REF
    # jacks).  It is an F.Cu rule area round the five launch pins, from gen/routes.rf_voids, like the inner voids.
    return text


def mmcx():
    """BWMMCX-KE (LCSC C5137198, datasheets/BWMMCX-KE_C5137198.pdf): a vertical through-hole MMCX
    jack, 3.6 mm square, 500 matings.  The land pattern is JLCPCB's (its EasyEDA footprint through
    easyeda2kicad, Response 10, checked against the datasheet's drawing): four 1.6 mm legs on 1.1 mm
    drills at (+-1.25, +-1.25), the centre pin 1.52 mm on a 0.92 mm drill at the origin.  Pin 1 =
    the centre, 2 = the legs (the Conn_Coaxial symbol), as the SMA.  A trace leaves the centre
    along either axis, between two legs (0.9 mm between their pads)."""
    L = [HEAD % dict(name="MMCX_BWMMCX-KE_Vertical", descr="MMCX jack, vertical, through-hole: Bat Wireless BWMMCX-KE (LCSC C5137198), 0-6 GHz, 500 cycles",
                     tags="MMCX coaxial vertical", attr="through_hole", refy=-3.2, valy=3.2)]
    L.append('\t(pad "1" thru_hole circle (at 0 0) (size 1.52 1.52) (drill 0.92) (layers "*.Cu" "*.Mask"))')
    for x, y in ((-1.25, -1.25), (-1.25, 1.25), (1.25, 1.25), (1.25, -1.25)):
        L.append('\t(pad "2" thru_hole circle (at %g %g) (size 1.6 1.6) (drill 1.1) (layers "*.Cu" "*.Mask"))' % (x, y))
    # the legs' pads reach 2.05 from the centre: the silk square clears them, the courtyard holds both
    L.append(_rect(-2.45, -2.45, 2.45, 2.45, "F.CrtYd", 0.05))
    L.append(_rect(-1.8, -1.8, 1.8, 1.8, "F.Fab", 0.1))
    L.append(_rect(-2.25, -2.25, 2.25, 2.25, "F.SilkS", 0.12))
    L.append(")\n")
    return "\n".join(L)




def qth020():
    """Opal Kelly's QTH footprint (kept in gen/vendored so the build does not need the datasheets folder),
    converted to KiCad 10's syntax by the library step, minus the two plated MH holes."""
    text = open(os.path.join(VENDORED, "QTH-020-01-F-D-DP-A.kicad_mod"), encoding="utf-8").read()
    text = text.replace("(module QTH-020-01-F-D-DP-A", '(module "Samtec_QTH-020-01-F-D-DP-A"', 1)
    n0 = text.count("(pad MH ")
    text = re.sub(r"  \(pad MH thru_hole[^\n]*\n(    [^\n]*\n)*?(?=  \()", "", text)
    assert n0 == 2 and "(pad MH" not in text, n0
    return text


def balun_etc1():
    L = [HEAD % dict(name="Balun_MACOM_ETC1-1-13", descr="MACOM ETC1-1-13 1:1 transmission-line transformer, MACOM's land pattern (DS rev V12)",
                     tags="balun transformer MACOM", attr="smd", refy=-3.2, valy=3.2)]
    for num, x, y in (("1", -1.715, -1.27), ("2", -1.715, 1.27), ("5", 1.715, -1.27), ("4", 1.715, 0.0), ("3", 1.715, 1.27)):
        L.append(_smd(num, x, y, 1.40, 0.76))
    L.append(_rect(-1.92, -1.97, 1.92, 1.97, "F.Fab", 0.1))
    L.append(_rect(-2.7, -2.15, 2.7, 2.15, "F.CrtYd", 0.05))
    L.append(_line(-1.0, -2.1, 1.0, -2.1, "F.SilkS", 0.15))
    L.append(_line(-1.0, 2.1, 1.0, 2.1, "F.SilkS", 0.15))
    L.append('\t(fp_circle (center -2.75 -1.27) (end -2.6 -1.27) (stroke (width 0.15) (type solid)) (fill no) (layer "F.SilkS"))')
    L.append(")\n")
    return "\n".join(L)


def tmp117_noep(share):
    path = os.path.join(share, "footprints", "Package_SON.pretty", "WSON-6-1EP_2x2mm_P0.65mm_EP1x1.6mm.kicad_mod")
    text = open(path, encoding="utf-8").read()
    text = text.replace('(footprint "WSON-6-1EP_2x2mm_P0.65mm_EP1x1.6mm"', '(footprint "TMP117_WSON-6_2x2mm_P0.65mm_NoEP"', 1)
    out, skip = [], 0
    lines = text.split("\n")
    i = 0
    while i < len(lines):
        ln = lines[i]
        if re.match(r'\s*\(pad "7"', ln) or re.match(r'\s*\(pad ""', ln):      # the exposed pad and its paste-only pads
            depth = ln.count("(") - ln.count(")")
            i += 1
            while depth > 0 and i < len(lines):
                depth += lines[i].count("(") - lines[i].count(")")
                i += 1
            continue
        out.append(ln)
        i += 1
    text = "\n".join(out)
    assert '(pad "7"' not in text
    return text


def stub(name, length, width):
    """A printed open stub: one pad whose copper IS the stub, from the line's edge (the pad's origin) along -y for
    `length` mm, `width` wide; copper only (under the solder mask), no paste, not placed (exclude_from_pos_files)."""
    L = [HEAD % dict(name=name, descr="open stub, %.2f mm long, %.2f mm wide: a quarter wave on the board, not a part" % (length, width),
                     tags="stub printed", attr="smd exclude_from_pos_files exclude_from_bom", refy=1.5, valy=2.5)]
    L.append('\t(pad "1" smd custom (at 0 0) (size %g %g) (layers "F.Cu")\n\t\t(options (clearance outline) (anchor rect))\n'
             '\t\t(primitives (gr_poly (pts (xy %g 0) (xy %g 0) (xy %g %g) (xy %g %g)) (width 0) (fill yes))))'
             % (width, width, -width / 2, width / 2, width / 2, -length, -width / 2, -length))
    # the courtyard starts 0.4 mm out from the line's edge: the stub taps the node between two of the stub section's
    # 0402 inductors (sim/filters_bank.py), whose courtyards reach 0.47 mm from the line's centre; the copper there is
    # all one net
    L.append(_rect(-width / 2 - 0.3, -length - 0.3, width / 2 + 0.3, -0.4, "F.CrtYd", 0.05))
    L.append(")\n")
    return "\n".join(L)


def stubs():
    import sys
    sys.path.insert(0, os.path.join(ROOT, "sim"))
    import filters as FL
    import rf_lines
    import stubs5g as S5                        # the 5 Gb/s retune (build/stubs_5g.json), its lengths checked against stub_len
    S5.check_lengths(FL.stub_len)
    return {S5.footprint(k): stub(S5.footprint(k), S5.STUB_LEN_MM[k], rf_lines.RF_W) for k in range(4)}


# ======================================================================================================================
# Rev B
# ======================================================================================================================
def _custom(num, polys, at=(0.0, 0.0), layers='"F.Cu" "F.Mask"', anchor=0.1):
    """A custom SMD pad whose copper is the union of the polygons `polys` (footprint coordinates), anchored by a small
    square at `at`, which must lie inside the copper."""
    ax, ay = at
    prims = "".join("(gr_poly (pts %s) (width 0) (fill yes))" % " ".join("(xy %g %g)" % (x - ax, y - ay) for x, y in pts)
                    for pts in polys)
    return ('\t(pad "%s" smd custom (at %g %g) (size %g %g) (layers %s)\n\t\t(options (clearance outline) (anchor rect))\n'
            '\t\t(primitives %s))' % (num, ax, ay, anchor, anchor, layers, prims))


def _smd_l(num, x, y, w, h, layers, shape="rect"):
    rr = ' (roundrect_rratio 0.25)' if shape == "roundrect" else ''
    return '\t(pad "%s" smd %s (at %g %g) (size %g %g) (layers %s)%s)' % (num, shape, x, y, w, h, layers, rr)


def _via(num, x, y, d=0.45, drill=0.25):
    """A ground via drawn in the footprint: copper on every layer, tented (no mask opening)."""
    return '\t(pad "%s" thru_hole circle (at %g %g) (size %g %g) (drill %g) (layers "*.Cu") (remove_unused_layers no))' % (num, x, y, d, d, drill)


def _paste(x, y, w, h):
    return '\t(pad "" smd roundrect (at %g %g) (size %g %g) (layers "F.Paste") (roundrect_rratio 0.25))' % (x, y, w, h)


def _pin1_dot(x, y, r=0.12):
    return '\t(fp_circle (center %g %g) (end %g %g) (stroke (width 0.1) (type solid)) (fill yes) (layer "F.SilkS"))' % (x, y, x + r, y)


def _fab_box(hw, hh, chamfer=0.0, bottom=False):
    """The body on F.Fab, pin 1's corner chamfered: top left, or bottom left with bottom=True."""
    c = chamfer
    pts = [(-hw + c, -hh), (hw, -hh), (hw, hh), (-hw, hh), (-hw, -hh + c)]
    if bottom:
        pts = [(-hw, -hh), (hw, -hh), (hw, hh), (-hw + c, hh), (-hw, hh - c)]
    out = []
    for a, b in zip(pts, pts[1:] + pts[:1]):
        out.append(_line(a[0], a[1], b[0], b[1], "F.Fab", 0.1))
    return out


def pe42540():
    """pSemi LGA-32 5 x 5 mm, the PE42540's recommended land pattern (Figure 22): pads 0.34 wide, 0.485 long, outer
    edge 2.45 mm from the centre, 0.5 mm pitch; EP 3.08 mm square, paste 3 x 3 windows (about 60 %)."""
    name = "pSemi_LGA-32_5x5mm_P0.5mm_EP3.08x3.08mm"
    L = [HEAD % dict(name=name, descr="pSemi 32-lead 5x5 mm LGA (PE42540), pSemi's recommended land pattern (DOC-77985 Figure 22)",
                     tags="LGA-32 pSemi PE42540", attr="smd", refy=-3.6, valy=3.6)]
    c = 2.45 - 0.485 / 2
    for n in range(1, 33):
        k = (n - 1) % 8
        off = -1.75 + 0.5 * k
        if n <= 8:
            x, y, w, h = -c, off, 0.485, 0.34
        elif n <= 16:
            x, y, w, h = off, c, 0.34, 0.485
        elif n <= 24:
            x, y, w, h = c, -off, 0.485, 0.34
        else:
            x, y, w, h = -off, -c, 0.34, 0.485
        L.append(_smd(str(n), x, y, w, h))
    L.append('\t(pad "EP" smd rect (at 0 0) (size 3.08 3.08) (layers "F.Cu" "F.Mask"))')
    for i in (-1, 0, 1):
        for j in (-1, 0, 1):
            L.append(_paste(i * 1.0, j * 1.0, 0.78, 0.78))
    L += _fab_box(2.5, 2.5, 0.6)
    # silk: the corners outside the pads, pin 1's dot beside pad 1
    for sx in (-1, 1):
        for sy in (-1, 1):
            L.append(_line(sx * 2.6, sy * 2.15, sx * 2.6, sy * 2.6, "F.SilkS", 0.12))
            L.append(_line(sx * 2.15, sy * 2.6, sx * 2.6, sy * 2.6, "F.SilkS", 0.12))
    L.append(_pin1_dot(-2.95, -1.75))
    L.append(_rect(-2.75, -2.75, 2.75, 2.75, "F.CrtYd", 0.05))
    L.append(")\n")
    return name, "\n".join(L)


def lfcg_pl429():
    """Mini-Circuits GE0805C-2 (LFCG-xxx+) on PL-429, Filter2 numbering (IN 1, OUT 2, GND 3)."""
    name = "MiniCircuits_GE0805C_PL-429"
    L = [HEAD % dict(name=name, descr="Mini-Circuits GE0805C-2 LTCC filter (LFCG), suggested layout PL-429 with its ground vias; "
                     "IN 1 (pad 8), OUT 2 (pad 4), GND 3 (pads 1-3, 5-7)", tags="LTCC filter Mini-Circuits LFCG GE0805C PL-429",
                     attr="smd", refy=-2.6, valy=2.6)]
    F = '"F.Cu" "F.Mask"'
    # RF lands: 0.98 x 0.34, from 0.71 to 1.69 mm out; paste under the terminal only
    for num, sx in (("1", -1), ("2", 1)):
        L.append(_smd_l(num, sx * 1.20, 0, 0.98, 0.34, F))
        L.append(_paste(sx * 0.88, 0, 0.40, 0.30))
    # ground lands (mask free) and the copper joining them (under mask), the centre strip, PL-429's vias
    for sy in (-1, 1):
        for x in (-0.65, 0.0, 0.65):
            L.append(_smd_l("3", x, sy * 0.885, 0.36, 0.98, F))
            L.append(_paste(x, sy * 0.55, 0.30, 0.40))
        L.append(_smd_l("3", 0, sy * 1.335, 3.0, 1.43, '"F.Cu"'))
        for x, y in ((-0.45, 1.79), (0.45, 1.79), (-1.23, 1.04), (1.23, 1.04)):
            L.append(_via("3", x, sy * y))
    L.append(_smd_l("3", 0, 0, 0.92, 1.24, '"F.Cu"'))
    L.append(_via("3", 0, 0))
    L += _fab_box(1.0, 0.625, 0.3)
    L.append(_line(-1.95, -0.45, -1.75, -0.45, "F.SilkS", 0.12))     # IN's side: a tick above the input land
    L.append(_pin1_dot(-1.85, -0.75, 0.1))
    L.append(_rect(-1.95, -2.3, 1.95, 2.3, "F.CrtYd", 0.05))
    L.append(")\n")
    return name, "\n".join(L)


def lfcv_pl307():
    """Mini-Circuits JV1210C (LFCV-1450+) on PL-307, Filter2 numbering (IN 1, OUT 2, GND 3); the RF axis along x."""
    name = "MiniCircuits_JV1210C_PL-307"
    L = [HEAD % dict(name=name, descr="Mini-Circuits JV1210C LTCC filter (LFCV), suggested layout PL-307's lands; IN 1 (pad 1), "
                     "OUT 2 (pad 3), GND 3 (pads 2, 4)", tags="LTCC filter Mini-Circuits LFCV JV1210C PL-307",
                     attr="smd", refy=-3.0, valy=3.0)]
    F = '"F.Cu" "F.Mask"'
    # RF lands 1.50 x 0.71 (.059 x .028), 1.15 to 2.65 mm from the centre; paste under the terminal (1.26-1.60) only
    for num, sx in (("1", -1), ("2", 1)):
        L.append(_smd_l(num, sx * 1.90, 0, 1.50, 0.71, F))
        L.append(_paste(sx * 1.45, 0, 0.55, 0.50))
    # ground lands 3.25 x 1.50 (.128 x .059), 0.725 to 2.225 mm from the centre across (mask free); paste in two windows
    # under each side terminal; the copper under mask: the strip under the body joining them, and beyond the lands' ends
    # beside the RF lands (0.37 mm from them, PL-307's channel), with PL-307's four vias there
    for sy in (-1, 1):
        L.append(_smd_l("3", 0, sy * 1.475, 3.25, 1.50, F))
        for x in (-0.75, 0.75):
            L.append(_paste(x, sy * 1.15, 1.1, 0.55))
        for sx in (-1, 1):
            L.append(_smd_l("3", sx * 2.125, sy * 1.475, 1.05, 1.50, '"F.Cu"'))
            L.append(_via("3", sx * 2.26, sy * 1.46))
    L.append(_smd_l("3", 0, 0, 1.54, 1.60, '"F.Cu"'))
    # PL-307's four 0.33 mm vias inside the ground lands must be plugged; JLCPCB's vias here are tented, not plugged, so
    # they move under the body into the strip instead (mask over them)
    for sx in (-1, 1):
        for sy in (-1, 1):
            L.append(_via("3", sx * 0.42, sy * 0.38))
    L += _fab_box(1.60, 1.245, 0.3)
    L.append(_line(-2.85, -0.55, -2.65, -0.55, "F.SilkS", 0.12))     # IN's side: a tick above the input land's tip
    L.append(_pin1_dot(-2.75, -0.8, 0.1))
    L.append(_rect(-2.9, -2.5, 2.9, 2.5, "F.CrtYd", 0.05))
    L.append(")\n")
    return name, "\n".join(L)


def knowles_notch(name, w, h, gnd_hw, gnd_hh, notch_hh, notch_x, rf_h, rf_in, rf_out, descr):
    """A Knowles DLI surface-mount notch: body w x h, a ground land under it (half sizes gnd_hw, gnd_hh) with a notch
    (half height notch_hh, cut back to |x| = notch_x) round each RF land (rf_h tall, |x| from rf_in to rf_out).
    IN 1 left, OUT 2 right, GND 3."""
    L = [HEAD % dict(name=name, descr=descr, tags="notch filter Knowles DLI ceramic", attr="smd", refy=-(h / 2 + 1.0), valy=h / 2 + 1.0)]
    gx, gy, nx, ny = gnd_hw, gnd_hh, notch_x, notch_hh
    pts = [(-gx, -gy), (gx, -gy), (gx, -ny), (nx, -ny), (nx, ny), (gx, ny), (gx, gy), (-gx, gy), (-gx, ny), (-nx, ny), (-nx, -ny), (-gx, -ny)]
    L.append(_custom("3", [pts]))
    for num, sx in (("1", -1), ("2", 1)):
        L.append(_smd_l(num, sx * (rf_in + rf_out) / 2, 0, rf_out - rf_in, rf_h, '"F.Cu" "F.Paste" "F.Mask"'))
    # vias on a 1.2 mm grid inside the land, clear of the notches; paste windows between them
    p = 1.2
    xs = [i * p - (int((2 * (nx - 0.4)) / p) * p) / 2 for i in range(int((2 * (nx - 0.4)) / p) + 1)]
    ys = [j * p - (int((2 * (gy - 0.4)) / p) * p) / 2 for j in range(int((2 * (gy - 0.4)) / p) + 1)]
    for x in xs:
        for y in ys:
            L.append(_via("3", x, y))
    for x0, x1 in zip(xs, xs[1:]):
        for y0, y1 in zip(ys, ys[1:]):
            L.append(_paste((x0 + x1) / 2, (y0 + y1) / 2, 0.75, 0.75))
    L += _fab_box(w / 2, h / 2)
    m = 0.15
    for sy in (-1, 1):
        L.append(_line(-w / 2 - m, sy * (h / 2 + m), w / 2 + m, sy * (h / 2 + m), "F.SilkS", 0.12))
    L.append(_pin1_dot(-rf_out - 0.2, -rf_h / 2 - 0.35, 0.12))       # IN's side
    cx, cy = max(w / 2, rf_out) + 0.25, h / 2 + 0.25
    L.append(_rect(-cx, -cy, cx, cy, "F.CrtYd", 0.05))
    L.append(")\n")
    return name, "\n".join(L)


def n016md9s():
    # body 6.35 mm; ground 0.225 in wide (+-2.858), notch 0.052 in tall cut 0.015 in further in (2.48 mm from the centre);
    # RF pads 0.024 in tall, 0.013 in deep at the edges; the lands run from 2.75 to 3.65 mm out
    return knowles_notch("Knowles_DLI_N016MD9S_6.35x6.35mm", 6.35, 6.35, 2.85, 2.95, 0.66, 2.48, 0.6, 2.75, 3.65,
                         "Knowles DLI N016MD9S 1575 MHz ceramic notch, 6.35 x 6.35 mm; land from the part's underside "
                         "(data sheet June 2020 p.2): IN 1, OUT 2, GND 3")


def n012me9s():
    # body 0.350 x 0.300 in; ground pulled back 0.005 in; RF pads 0.028 in along the 0.300 in ends, 0.013 in deep; the
    # ground's cut-out 0.052 in wide, 0.022 in deep (the subagent's reading of the March 2019 drawing)
    return knowles_notch("Knowles_DLI_N012ME9S_8.89x7.62mm", 8.89, 7.62, 4.15, 3.6, 0.70, 3.76, 0.7, 4.0, 4.9,
                         "Knowles DLI N012ME9S 1227 MHz ceramic notch, 8.89 x 7.62 mm; land from the part's underside "
                         "(data sheet March 2019): IN 1, OUT 2, GND 3")


def b8666():
    """RF360 SMD1713-10P (B39162B8666L210), top view: 9 8 7 6 along the top, 10 left and 5 right in the middle, 1 2 3 4
    along the bottom.  ANT 1, CELL 9, GNSS 4; ground pads 2, 3, 5, 6, 7, 8, 10 all numbered 2."""
    name = "RF360_SMD1713-10P_1.7x1.3mm"
    L = [HEAD % dict(name=name, descr="RF360 1.7x1.3 mm 10-pad SAW (B8666); RF360's land pattern as drawn (data sheet of "
                     "September 2016, page 4); ANT 1, CELL 9, GNSS 4, every ground 2",
                     tags="SAW extractor RF360 B8666", attr="smd", refy=-1.5, valy=1.5)]
    F = '"F.Cu" "F.Paste" "F.Mask"'
    # RF360's 0.4625 mm goes from the middle of the part to the CENTRE of each row.  Until 2026-12-24 it was read as the rows' outer
    # edge, so they stood 0.125 mm too far in (the pod's agent and the coordinator, each on the drawing)
    ys = 0.4625
    xs = (-0.675, -0.225, 0.225, 0.675)
    bottom = ("1", "2", "2", "4")                 # data sheet 1 ANT, 2 GND, 3 GND, 4 GNSS
    top = ("9", "2", "2", "2")                    # data sheet 9 CELL, 8, 7, 6 GND
    for x, nb, nt in zip(xs, bottom, top):
        L.append(_smd_l(nb, x, ys, 0.25, 0.275, F))
        L.append(_smd_l(nt, x, -ys, 0.25, 0.275, F))
    L.append(_smd_l("2", -0.5, 0, 0.6, 0.25, F))   # pad 10
    L.append(_smd_l("2", 0.55, 0, 0.5, 0.25, F))   # pad 5
    L += _fab_box(0.85, 0.65, 0.2, bottom=True)    # RF360's dot marks pad 1 (ANT), bottom left
    L.append(_pin1_dot(-1.05, 0.65, 0.1))
    for sy in (-1, 1):
        L.append(_line(-0.3, sy * 0.78, 0.3, sy * 0.78, "F.SilkS", 0.1))
    L.append(_rect(-1.1, -0.85, 1.1, 0.85, "F.CrtYd", 0.05))
    L.append(")\n")
    return name, "\n".join(L)


def saffb_1109():
    """Murata 1109 5-pad SAW (SAFFB1G56AC0F0A), Murata's recommended land, top view: pad 1 left middle, 5 and 4 top,
    2 and 3 bottom; IN 1, OUT 4."""
    name = "Murata_SAW_1109-5_1.1x0.9mm"
    L = [HEAD % dict(name=name, descr="Murata SAW 1.1x0.9 mm, 5 pads (SAFFB1G56AC0F0A), Murata's recommended land pattern (Rev. L)",
                     tags="SAW filter Murata 1109", attr="smd", refy=-1.2, valy=1.2)]
    F = '"F.Cu" "F.Paste" "F.Mask"'
    for num, x, y in (("1", -0.4, 0), ("5", 0, -0.25), ("4", 0.4, -0.25), ("2", 0, 0.25), ("3", 0.4, 0.25)):
        L.append(_smd_l(num, x, y, 0.2, 0.25, F))
    L += _fab_box(0.55, 0.45, 0.15)
    L.append(_pin1_dot(-0.75, 0.0, 0.08))
    L.append(_line(-0.2, -0.6, 0.6, -0.6, "F.SilkS", 0.1))
    L.append(_line(-0.2, 0.6, 0.6, 0.6, "F.SilkS", 0.1))
    L.append(_rect(-0.85, -0.7, 0.8, 0.7, "F.CrtYd", 0.05))
    L.append(")\n")
    return name, "\n".join(L)


def rks0020a():
    """TI RKS0020A (HD3SS3212): pin 1 top left on the short end, 2-9 down the left, 10-11 the bottom end, 12-19 up the
    right, 20 top right."""
    name = "Texas_RKS0020A_VQFN-20-1EP_2.5x4.5mm_P0.5mm_EP1x3mm"
    L = [HEAD % dict(name=name, descr="TI RKS0020A VQFN-20 2.5x4.5 mm, 0.5 mm pitch, thermal pad 1x3 mm (HD3SS3212); TI's example "
                     "board layout and stencil (SLASE74F)", tags="VQFN-20 RKS0020A HD3SS3212", attr="smd", refy=-3.2, valy=3.2)]
    for n, x, y, w, h in (("1", -0.25, -2.15, 0.25, 0.6), ("20", 0.25, -2.15, 0.25, 0.6),
                          ("10", -0.25, 2.15, 0.25, 0.6), ("11", 0.25, 2.15, 0.25, 0.6)):
        L.append(_smd(n, x, y, w, h))
    for i in range(8):
        y = -1.75 + 0.5 * i
        L.append(_smd(str(2 + i), -1.15, y, 0.6, 0.25))
        L.append(_smd(str(19 - i), 1.15, y, 0.6, 0.25))
    L.append('\t(pad "EP" smd rect (at 0 0) (size 1 3) (layers "F.Cu" "F.Mask"))')
    L.append(_paste(0, -0.76, 0.95, 1.31))
    L.append(_paste(0, 0.76, 0.95, 1.31))
    L += _fab_box(1.25, 2.25, 0.4)
    for sx in (-1, 1):
        L.append(_line(sx * 1.35, -2.35, sx * 1.35, -2.05, "F.SilkS", 0.12))
        L.append(_line(sx * 1.35, 2.35, sx * 1.35, 2.05, "F.SilkS", 0.12))
    L.append(_line(0.55, -2.35, 1.35, -2.35, "F.SilkS", 0.12))
    L.append(_line(-1.35, 2.35, -0.55, 2.35, "F.SilkS", 0.12))
    L.append(_line(0.55, 2.35, 1.35, 2.35, "F.SilkS", 0.12))
    L.append(_pin1_dot(-0.75, -2.65, 0.12))
    L.append(_rect(-1.7, -2.7, 1.7, 2.7, "F.CrtYd", 0.05))
    L.append(")\n")
    return name, "\n".join(L)


SHIELD = dict(a=15.0, b=10.0, ring=0.6, height=3.15,            # Harwin S03-15100300: wall centrelines, our land, height
              clips=[(-4.5, -5.0, 0), (4.5, -5.0, 0), (-4.5, 5.0, 0), (4.5, 5.0, 0), (-7.5, 0.0, 90), (7.5, 0.0, 90)])


def shield_can(a=SHIELD["a"], b=SHIELD["b"], ring=SHIELD["ring"]):
    """Harwin S03-15100300 (15 x 10 x 3 mm, 0.15 mm nickel silver; DRG-03105: A and B from the material's centre) held by
    six S0911-46R clips: a continuous ground ring `ring` wide centred on the wall line, mask open, no paste (the can
    only touches it; the clips are soldered).  Pad 1.  The clips' places on F.Fab.  No courtyard (the parts inside would
    overlap one; the placer keeps off the ring itself); origin at the centre."""
    name = "Harwin_S03-15100300_Ring%.1fmm" % ring
    hw, hh, r = a / 2 + ring / 2, b / 2 + ring / 2, ring
    L = [HEAD % dict(name=name, descr="Harwin S03-15100300 shield can on six S0911-46R clips: %.1f mm ground ring on the %.1f x %.1f "
                     "mm wall line; inner clear %.1f x %.1f mm (0.3 mm from the land); can %.2f mm tall"
                     % (ring, a, b, a - 2 * ring - 0.6, b - 2 * ring - 0.6, SHIELD["height"]),
                     tags="shield can Harwin S03 clip", attr="smd exclude_from_pos_files exclude_from_bom", refy=-(hh + 1.0), valy=hh + 1.0)]

    def box(x0, y0, x1, y1):
        return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    bars = [box(-hw, -hh, hw, -hh + r), box(-hw, hh - r, hw, hh), box(-hw, -hh, -hw + r, hh), box(hw - r, -hh, hw, hh)]
    L.append(_custom("1", bars, at=(-hw + r / 2, 0.0), layers='"F.Cu" "F.Mask"'))
    L.append(_rect(-a / 2, -b / 2, a / 2, b / 2, "F.Fab", 0.1))                     # the can's wall
    for x, y, rot in SHIELD["clips"]:
        w, h = (2.3, 1.2) if rot == 0 else (1.2, 2.3)
        L.append(_rect(x - w / 2, y - h / 2, x + w / 2, y + h / 2, "F.Fab", 0.05))
    # the outline on the silkscreen, broken where a clip's pad crosses it (the clips stand on the wall line, their pads
    # reaching 0.6 mm either side: drawn whole, the outline lay on all 24 clips' copper; the pod's round five,
    # 2026-11-25, ported by the fork review, docs/PARITY.md X4)
    pads = [(x - w / 2 - 0.25, y - h / 2 - 0.25, x + w / 2 + 0.25, y + h / 2 + 0.25)
            for x, y, rot in SHIELD["clips"] for w, h in [(2.3, 1.2) if rot == 0 else (1.2, 2.3)]]
    e = 0.15
    sides = [((-hw - e, -hh - e), (hw + e, -hh - e)), ((-hw - e, hh + e), (hw + e, hh + e)),
             ((-hw - e, -hh - e), (-hw - e, hh + e)), ((hw + e, -hh - e), (hw + e, hh + e))]
    for (x0, y0), (x1, y1) in sides:
        horiz = y0 == y1
        lo, hi = (x0, x1) if horiz else (y0, y1)
        cuts = sorted((p[0], p[2]) if horiz else (p[1], p[3]) for p in pads
                      if (p[1] <= y0 <= p[3] if horiz else p[0] <= x0 <= p[2]))
        at = lo
        for c0, c1 in cuts + [(hi, hi)]:
            if c0 - at > 0.3:
                L.append(_line(at, y0, c0, y0, "F.SilkS", 0.12) if horiz else _line(x0, at, x0, c0, "F.SilkS", 0.12))
            at = max(at, c1)
    L.append(")\n")
    return name, "\n".join(L)


def shield_clip():
    """Harwin S0911-46R compact RFI shield clip (DRG S0911-46R): recommended pad 2.30 x 1.20 mm, the can's wall along the
    2.30 mm axis (x at rotation 0) through the pad's centre.  Pad 1 = GND."""
    name = "Harwin_S0911-46R"
    L = [HEAD % dict(name=name, descr="Harwin S0911-46R SMT shield clip for 0.15-0.20 mm walls; Harwin's recommended pad 2.30 x 1.20 mm",
                     tags="shield clip Harwin", attr="smd", refy=-1.4, valy=1.4)]
    L.append(_smd_l("1", 0, 0, 2.3, 1.2, '"F.Cu" "F.Paste" "F.Mask"'))
    L.append(_rect(-1.15, -0.6, 1.15, 0.6, "F.Fab", 0.1))
    L.append(_line(-1.15, 0, 1.15, 0, "F.Fab", 0.1))                                 # the wall line
    L.append(_rect(-1.4, -0.85, 1.4, 0.85, "F.CrtYd", 0.05))
    L.append(")\n")
    return name, "\n".join(L)


def generated(share=None):
    out = {"SMA_BWSMA-KWE-Z001": sma(), "MMCX_BWMMCX-KE_Vertical": mmcx(),
           "Samtec_QTH-020-01-F-D-DP-A": qth020(), "Balun_MACOM_ETC1-1-13": balun_etc1()}
    if share:
        out["TMP117_WSON-6_2x2mm_P0.65mm_NoEP"] = tmp117_noep(share)
    for fn in (pe42540, lfcg_pl429, lfcv_pl307, n016md9s, n012me9s, b8666, saffb_1109, rks0020a, shield_can, shield_clip):     # rev B
        name, text = fn()
        out[name] = text
    out.update(stubs())
    import footprints_board                         # DroneChirp-ECP5's own (the RJ45 with magnetics)
    out.update(footprints_board.generated())
    return out


# 3D models for these: (file in gen/vendored or KiCad's set, library or None for vendored)
MODELS = {
    "SMA_BWSMA-KWE-Z001": ("SMA-TH_5P-L14.5-W6.0-H9.6_BWSMA-KWE-Z001.wrl", None),
    "MMCX_BWMMCX-KE_Vertical": ("MMCX-TH_BWMMCX-KE.wrl", None),
    "Samtec_QTH-020-01-F-D-DP-A": ("QTH-020-01-F-D-DP-A.stp", None),
}
MODEL_ROT = {}
