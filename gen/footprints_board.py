"""Footprints drawn for DroneChirp-ECP5's own parts (gen/footprints.py holds the pod's and takes these in).

RJ45_Hanrun_HR911130A
    Hanrun's mounting pattern (datasheets/HR911130A_C54408.pdf page 2, "Component Side View"; a drawing with no text),
    read off a 300 dpi render at 23.6 px/mm and checked against its dimensions: the two 3.25 mm locating holes 11.43 mm
    apart on the y = 0 line; the ten 0.89 mm signal pins in two rows staggered by 1.27 mm (even pins 10-2 at y 6.35,
    odd pins 9-1 at y 8.89, 2.54 mm pitch, pin 5 0.635 mm right of the centre line, "0.64" on the drawing); the two
    1.63 mm shield pegs 15.49 mm apart at y 3.05; the four 1.02 mm LED pins at y -4.90, 2.54 mm apart in pairs (14, 13
    left; 12, 11 right), the outer two 13.25 mm apart: +-6.625 and +-4.085 mm.  (Until 2026-12-24 they stood at +-6.35 and
    +-3.81, 0.28 mm off: the 13.25 had not been read, and the release rehearsal's footprint check found it against
    JLCPCB's land for C54408, which has +-6.62 and +-4.08 with 1.10 mm holes.)  The drawing contradicts itself: it writes
    13.25 mm and draws 12.70, and its bottom view of the body has +-6.77 and +-4.48.  The 13.25 is taken: JLCPCB's land has
    it, and so has KiCad's footprint of the maker's HR911105A (+-6.625, +-4.085, the same posts and shell tabs).  A 1.2 mm
    hole gives the 0.5 mm square pin 0.25 mm of room there and still 0.02 mm at 12.70; at the bottom view's places the
    inner pins would lack 0.10 mm (2026-12-25; computed, no jack measured).
    The jack faces -y (the LED end is the jack's mouth).
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def hr911130a():
    from footprints import HEAD, _rect, _tht, _line
    name = "RJ45_Hanrun_HR911130A"
    L = [HEAD % dict(name=name, descr="Hanrun HR911130A RJ45 with magnetics and LEDs; pattern from its data sheet page 2 "
                                      "(gen/footprints_board.py): CHECK against JLCPCB's land before ordering",
                     tags="RJ45 magjack Hanrun", attr="through_hole", refy=-12.5, valy=12.5)]
    xs_even = {10: -5.715, 8: -3.175, 6: -0.635, 4: 1.905, 2: 4.445}
    xs_odd = {9: -4.445, 7: -1.905, 5: 0.635, 3: 3.175, 1: 5.715}
    for n, x in xs_even.items():
        L.append(_tht(str(n), x, 6.35, 1.4, 0.9, shape="rect" if n == 1 else "circle"))
    for n, x in xs_odd.items():
        L.append(_tht(str(n), x, 8.89, 1.4, 0.9, shape="rect" if n == 1 else "circle"))
    for n, x in ((14, -6.625), (13, -4.085), (12, 4.085), (11, 6.625)):
        L.append(_tht(str(n), x, -4.90, 1.8, 1.2))
    for n, x in (("SH1", -7.745), ("SH2", 7.745)):
        L.append(_tht(n, x, 3.05, 2.3, 1.63))
    for x in (-5.715, 5.715):
        L.append('\t(pad "" np_thru_hole circle (at %g 0) (size 3.25 3.25) (drill 3.25) (layers "*.Cu" "*.Mask"))' % x)
    L.append(_rect(-8.05, -10.92, 8.05, 10.5, "F.Fab", 0.1))
    L.append(_rect(-8.3, -11.2, 8.3, 10.8, "F.CrtYd", 0.05))
    # the outline, its sides broken round the shield pads SH1/SH2 (2.3 mm at x +-7.745, y 3.05) with 0.2 mm to spare: a
    # whole rectangle crossed them (DRC silk_over_copper; the routing agent, 2026-11-25)
    for x0, y0, x1, y1 in ((-8.15, -10.92, 8.15, -10.92), (-8.15, 10.5, 8.15, 10.5), (-8.15, -10.92, -8.15, 1.7),
                           (-8.15, 4.4, -8.15, 10.5), (8.15, -10.92, 8.15, 1.7), (8.15, 4.4, 8.15, 10.5)):
        L.append(_line(x0, y0, x1, y1, "F.SilkS", 0.12))
    L.append(")\n")
    return name, "\n".join(L)


def rjr0014a():
    """TI's RJR0014A (VQFN-HR-14, 4 x 3.5 mm): the LM61460.  Its 'Example board layout' (lm61460.pdf page 56, the land
    pattern at 25x), read off a 150 dpi render at 147.6 px/mm and checked against every dimension it prints; pin 1 at
    the top left in the top view (Figure 6-1).  Pins 1, 5, 9 and 11 are L-shaped: each is two rectangles with the same
    number.  Phase 2 compares it with JLCPCB's land for C2864505."""
    from footprints import HEAD, _rect
    name = "Texas_RJR0014A_VQFN-HR-14_4x3.5mm"
    L = [HEAD % dict(name=name, descr="TI RJR0014A VQFN-HR-14 (LM61460): TI's land pattern example, page 56 (gen/footprints_board.py)",
                     tags="VQFN-HR HotRod LM61460", attr="smd", refy=-3.0, valy=3.0)]

    def r(num, x0, y0, x1, y1):
        cx, cy, w, h = (x0 + x1) / 2, (y0 + y1) / 2, abs(x1 - x0), abs(y1 - y0)
        L.append('\t(pad "%s" smd roundrect (at %.4g %.4g) (size %.4g %.4g) (layers "F.Cu" "F.Paste" "F.Mask") (roundrect_rratio 0.1))'
                 % (num, cx, cy, w, h))
    # y down (top view: pin 1 at the top left, y negative)
    for num, sy in (("1", -1), ("5", 1)):                                   # BIAS, PGOOD: L-shapes on the left
        r(num, -1.85, sy * 0.95, -1.50, sy * 1.95)
        r(num, -2.20, sy * 0.95, -1.50, sy * 1.35)
    for num, y in (("2", -0.525), ("3", 0.0), ("4", 0.525)):                # VCC, AGND, FB
        h = 0.15 if num == "3" else 0.125                                   # TI: AGND 0.3 tall, "6X (0.25)" the others
        r(num, -2.20, y - h, -1.50, y + h)
    for num, x, sy in (("14", -1.125, -1), ("13", -0.625, -1), ("6", -1.125, 1), ("7", -0.625, 1)):   # CBOOT RBOOT / RT EN
        r(num, x - 0.125, sy * 1.25, x + 0.125, sy * 1.95)
    for num, sy in (("12", -1), ("8", 1)):                                  # VIN2, VIN1
        r(num, 0.25, sy * 0.95, 0.65, sy * 1.95)
    for num, sy in (("11", -1), ("9", 1)):                                  # PGND2, PGND1: L-shapes on the right
        r(num, 1.40, sy * 0.95, 1.80, sy * 1.95)
        r(num, 1.40, sy * 0.95, 2.20, sy * 1.35)
    r("10", -0.20, -0.20, 2.20, 0.20)                                       # SW
    L.append(_rect(-2.0, -1.75, 2.0, 1.75, "F.Fab", 0.1))
    L.append(_rect(-2.45, -2.2, 2.45, 2.2, "F.CrtYd", 0.05))
    L.append('\t(fp_circle (center -2.45 -2.45) (end -2.35 -2.45) (stroke (width 0.12) (type solid)) (fill yes) (layer "F.SilkS"))')
    L.append(")\n")
    return name, "\n".join(L)


def dm3cs():
    """Hirose DM3CS-SF, the hinged-lid microSD socket (datasheets/DM3CS-SF_C202111.pdf page 7: the recommended PCB
    mounting pattern).  The pads as JLCPCB's land for C202111 (mfg/footprint_check.land_pattern, EasyEDA
    "TF-SMD_DM3CS-SF"), which agree with Hirose's drawing: the eight contacts 0.7 x 2.0 mm at 1.1 mm pitch on the y = +6.35
    row, #1 (DAT2) on the right; the card-detect switch's pad (1.2 mm square, top right: the switch closes to the
    shell's ground with a card in) numbered 9 here; the four shell tabs SH.  The lid hinges at the top (y -7), the card
    lies under it; nothing tall within 3 mm of the top edge, so the lid can open."""
    from footprints import HEAD, _rect, _smd
    name = "microSD_Hirose_DM3CS-SF"
    L = [HEAD % dict(name=name, descr="Hirose DM3CS-SF hinged-lid microSD socket, card detect (C202111): JLCPCB's land, Hirose's drawing",
                     tags="microSD hinge DM3CS", attr="smd", refy=-8.5, valy=8.5)]
    xs = [3.124, 2.024, 0.924, -0.178, -1.275, -2.375, -3.475, -4.575]
    for k, x in enumerate(xs):
        L.append(_smd(str(k + 1), x, 6.35, 0.7, 2.0, shape="rect"))
    L.append(_smd("9", 4.775, -6.35, 1.2, 1.2, shape="rect"))
    for x, y, w, h in ((1.724, -6.35, 2.7, 1.4), (6.675, 5.85, 1.7, 2.6), (-6.676, 5.85, 1.0, 2.6), (-3.175, -6.35, 2.7, 1.4)):
        L.append(_smd("SH", x, y, w, h, shape="rect"))
    L.append(_rect(-6.9, -7.05, 6.9, 7.05, "F.Fab", 0.1))
    L.append(_rect(-7.6, -7.6, 7.6, 7.6, "F.CrtYd", 0.05))
    L.append(")\n")
    return name, "\n".join(L)


C0402_BGA_CRT = (0.775, 0.375)     # half sizes: 1.55 x 0.75 mm (ECP5-2ADC-2DAC's 1.56 x 0.76, 0.01 mm under on each side)


def c0402_bga():
    """KiCad's C_0402_1005Metric with its courtyard trimmed from 1.82 x 0.92 mm to 1.55 x 0.75 mm, for the FPGA's and the
    eMMC's 100 nF on the bottom (ECP5-2ADC-2DAC's library/ours.pretty C_0402_1005Metric_BGA, built and assembled at
    JLCPCB): each capacitor stands on two adjacent ball vias 0.8 mm apart, and with KiCad's courtyard no two could stand
    on neighbouring rows or two balls apart in a row.  Pads 0.54 x 0.62 mm round-rect (ratio 0.25) at +-0.47 mm: KiCad's
    0402 (0.56 at +-0.48) with 0.02 mm off each pad's outer end, so two capacitors in line on the same column, 1.6 mm
    apart, keep 0.12 mm of copper between them (KiCad's pads left 0.08 mm, under the ball field's 0.1 mm rule: the
    router's first trial, 2026-11-25); the inner edges are unchanged.  Paste, mask and fab as KiCad's.  No silkscreen (under a package it cannot be read, and KiCad's two
    ticks would stand 0.07 mm from a neighbour's pad).  JLCPCB's land for C1525 (mfg/footprint_check.land_pattern, its C0402)
    is 0.50 x 0.54 mm at +-0.419 mm (copper 0.169-0.669 mm out), inside these pads (0.20-0.74 mm out) but for 0.03 mm at
    the inner edge, the same as every other 0402 on the board.  Neighbours on 0.8 mm rows keep 0.05 mm between courtyards (the placer's snug
    gap is 0.04).  The pads' copper stays 0.18 mm apart across rows (ECP5-2ADC-2DAC's assembled spacing)."""
    from footprints import HEAD, _rect
    name = "C_0402_1005Metric_BGA"
    hw, hh = C0402_BGA_CRT
    L = [HEAD % dict(name=name, descr="Capacitor 0402 (1005 Metric), KiCad's pads, courtyard trimmed to %.2f x %.2f mm so it "
                                      "can stand on two adjacent 0.8 mm BGA ball vias (gen/footprints_board.py)" % (2 * hw, 2 * hh),
                     tags="capacitor 0402 BGA", attr="smd", refy=-1.16, valy=1.16)]
    for num, x in (("1", -0.47), ("2", 0.47)):
        L.append('\t(pad "%s" smd roundrect (at %g 0) (size 0.54 0.62) (layers "F.Cu" "F.Paste" "F.Mask") '
                 '(roundrect_rratio 0.25))' % (num, x))
    L.append(_rect(-0.5, -0.25, 0.5, 0.25, "F.Fab", 0.1))
    L.append(_rect(-hw, -hh, hw, hh, "F.CrtYd", 0.05))
    L.append(")\n")
    return name, "\n".join(L)


def generated():
    out = {}
    for fn in (hr911130a, rjr0014a, dm3cs, c0402_bga):
        name, text = fn()
        out[name] = text
    # the trimmed 0402 wears KiCad's 0402 model (gen/library.py takes a generated footprint's model from footprints.MODELS)
    import footprints
    footprints.MODELS.setdefault("C_0402_1005Metric_BGA", ("C_0402_1005Metric.step", "Capacitor_SMD"))
    # (mech agent, 2026-11-26) stand-in boxes for parts with no 3D model (gen/library.py: ("box", (w, l, h), colour, centre))
    for name, model in {
            "RJ45_Hanrun_HR911130A":            # HR911130A data sheet p. 2: B 16.04, A 21.30, C 13.50; the mouth at y -10.92
                ("RJ45_HR911130A_box.wrl", ("box", (16.04, 21.30, 13.5), (0.75, 0.75, 0.72), (0.0, -0.27))),
            "microSD_Hirose_DM3CS-SF":          # Hirose DM3CS-SF drawing: 13.8 x 14.1, 1.83 tall
                ("DM3CS_box.wrl", ("box", (13.8, 14.1, 1.83), (0.75, 0.75, 0.78), (0.0, 0.0))),
            "Harwin_S03-15100300_Ring0.6mm": ("Harwin_S03_box.wrl", ("box", (15.0, 10.0, 3.15), (0.7, 0.7, 0.72), (0.0, 0.0))),
            "Balun_MACOM_ETC1-1-13": ("ETC1-1-13_box.wrl", ("box", (3.94, 3.83, 2.95), (0.92, 0.92, 0.9), (0.0, 0.0)))}.items():
        footprints.MODELS.setdefault(name, model)
    return out
