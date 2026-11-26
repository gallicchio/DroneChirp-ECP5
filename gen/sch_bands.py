"""The band sheet: each channel's four filter rows between two PE42540 SP4T switches, and their control.

Rev B (2026-11-23, docs/REVB.md; gen/bank.py has the switches' geometry and codes).  For each channel (A, B): the
balun's output arrives as BANK_x_IN (from the signal sheet); SW1 (U?06, the incoming PE42540) sends it down one of four
rows, top to bottom on this sheet:

    row A  10-350 MHz            the LC low-pass (lpA) and a Mini-Circuits LFCG-360+
    row B  200-1100 MHz          an LC elliptic high-pass (hp200), an LC elliptic low-pass (lp1300), an LFCG-1200+
    row C  650-1875 MHz          an LC high-pass (hp650), three B8666, LFCG-1800+ (chain C-7)
    row D  200-1500 MHz          the LC high-pass (hp200), two Mini-Circuits LFCV-1450+, an LFCG-1800+ (chain D-7,
                                 2026-11-25: the LTCC-only row; D-6's LC GNSS arms, lpg4, detuned as laid on the pod)
    (until 2026-11-24 C had B8666, N016MD9S, B8666 and D two N016MD9S; until 2026-11-25 C's high-pass was hp900 and D had
    no LFCV-1450+: docs/REVB.md)
    (the L2 and L5 notches of the study's "+L2L5" chains are not fitted: docs/REVB.md)

and SW2 (U?07, the outgoing one) joins them into BANK_x_OUT (back to the signal sheet's stubs).  The rows' values and
parts come from build/filter_rows_revb.json (tools/make_rows_revb.py, from sim/integrated_filters) through
gen/levels.row_items().  Each row meets SW2 on the throw whose code is SW1's with V1 inverted (gen/bank.py): SW1 takes
the pMCU's BAND_x_V1 / BAND_x_V2, SW2 BAND_x_V1N (a 74LVC2G14 gate, U?08, on +3V3) and BAND_x_V2.  The switches' VDD
is +3V3; VSS_EXT is grounded (the internal negative generator: no -3.3 V rail).
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import sch_util as U
from sch_util import G, part, gnd, flag, W, J, label, note, title, box, series, down, up, chain, pin_to
import levels as LV
import bank as BK
ROW_PITCH = 50.8


def hier(x, y, name, shape, rot):
    U.S.hlabel(x, y, name, shape=shape, rot=rot)


def switch(ref, x, y, rfc_net, rfc_shape, throws, ctl):
    """A PE42540 at (x, y): its RFC to a hierarchical label, each throw to its row's label, VDD +3V3 with 100 nF,
    V1 / V2 to the control labels, VSS_EXT and every ground pin to ground."""
    sw = part("PE42540", ref, x, y)
    pin_to(sw, BK.SW_RFC, rfc_net, length=10.16, shape=rfc_shape)
    for pin, net in throws.items():
        pin_to(sw, pin, net, length=7.62)
    for pin in BK.SW_THROWS.values():
        if pin not in throws:
            pin_to(sw, pin, "NC")
    pin_to(sw, BK.SW_VDD, "+3V3", length=7.62)
    pin_to(sw, BK.SW_V1, ctl[0], length=15.24)
    pin_to(sw, BK.SW_V2, ctl[1], length=22.86)
    pin_to(sw, BK.SW_VSS, "GND", length=5.08)
    for pin in BK.SW_GND:
        pin_to(sw, pin, "GND", length=2.54)
    return sw


def bank(ch, h, y0):
    """One channel's bank; y0 is row A's row."""
    title(20, y0 - 30, "Channel %s: the filter bank (rows A-D between two PE42540 switches)" % ch, size=2.5)
    thr = BK.CHANNELS[ch]
    xs1, xr0 = 91.44, 152.4
    rows_in = {thr[r][0]: "ROW_%s%s_IN" % (ch, r) for r in BK.ORDER}
    rows_out = {thr[r][1]: "ROW_%s%s_OUT" % (ch, r) for r in BK.ORDER}
    sw1 = switch("U%d06" % h, xs1, y0 + 1.5 * ROW_PITCH, "BANK_%s_IN" % ch, "input", rows_in,
                 ("BAND_%s_V1" % ch, "BAND_%s_V2" % ch))
    ends = []
    for k, r in enumerate(BK.ORDER):
        yr = y0 + k * ROW_PITCH
        W((xr0 - 7.62, yr), (xr0, yr))
        label(xr0 - 7.62, yr, "ROW_%s%s_IN" % (ch, r))
        items = [("W", 2.54)] + LV.row_items(r, h) + [("W", 5.08)]
        xe, _ = chain(xr0, yr, items, pitch=15.24)
        label(xe, yr, "ROW_%s%s_OUT" % (ch, r))
        ends.append((xe, yr))
        box(xr0 + 1.0, yr - 19.0, xe - xr0 - 1.0, 45.0)
        U.S.text(xr0 + 3.0, yr - 16.0, BK.TITLES[r], size=1.27, bold=True)
    xq = max(x for x, _ in ends) + 40.64
    for k, r in enumerate(BK.ORDER):
        note(xq + 60.96, y0 + k * ROW_PITCH - 12.7, LV.row_note(r), cols=70)
    sw2 = switch("U%d07" % h, xq, y0 + 1.5 * ROW_PITCH, "BANK_%s_OUT" % ch, "output", rows_out,
                 ("BAND_%s_V1N" % ch, "BAND_%s_V2" % ch))
    for sw, ref in ((sw1, "C%d66" % h), (sw2, "C%d68" % h)):
        U.series_net("C 100nF", ref, sw.x + 15.24, sw.y - 25.4, "+3V3", "GND", rot=0)
    # the outgoing switch's V1: one 74LVC2G14 gate on +3V3 (the other gate's input grounded, its output open), and the
    # 100 pF on each control line
    xi, yi = xs1, y0 + 4 * ROW_PITCH + 25.4
    inv = U.part_at_pin("LVC2G14", "U%d08" % h, "1", xi, yi)
    px, py = inv.pin("1")
    W((px, py), (px - 20.32, py))
    hier(px - 20.32, py, "BAND_%s_V1" % ch, "input", 180)
    hier(px - 20.32, py + 20.32, "BAND_%s_V2" % ch, "input", 180)
    W((px - 20.32, py + 20.32), (px - 10.16, py + 20.32))
    label(px - 10.16, py + 20.32, "BAND_%s_V2" % ch)
    label(px - 7.62, py, "BAND_%s_V1" % ch)
    pin_to(inv, "6", "BAND_%s_V1N" % ch, length=12.7)
    pin_to(inv, "3", "GND", length=5.08)
    pin_to(inv, "4", "NC")
    U.decouple(*inv.pin("5"), ["C 100nF"], ["C%d70" % h], "+3V3", side=+1)
    gnd(*inv.pin("2"))
    for k, net in enumerate(("BAND_%s_V1" % ch, "BAND_%s_V2" % ch, "BAND_%s_V1N" % ch)):
        x = xi + 50.8 + k * 12.7
        W((x - 5.08, yi + 12.7), (x, yi + 12.7))
        label(x - 5.08, yi + 12.7, net, justify="right bottom")
        down("C 100pF", x, yi + 12.7, ref="C%d%02d" % (h, 93 + k))
    codes = ", ".join("row %s %s%s" % (r, *BK.BAND_CODE[ch][r]) for r in BK.ORDER)
    note(xi + 110, yi - 6, "Band select (PE42540 Table 5, V1 V2: RF1 L L, RF2 H L, RF3 L H, RF4 H H).  SW1 takes BAND_%s_V1 "
         "/ V2 from the pMCU (channel %s: %s); SW2, not turned on the board where SW1 is turned 180 degrees, meets each "
         "row on the throw whose code has V1 inverted: BAND_%s_V1N from the 74LVC2G14 and BAND_%s_V2 itself.  The pMCU's "
         "lines are pulled %s, so channel %s powers up on row %s.  100 pF on each control line.  VDD and the control lines "
         "share +3V3.  VSS_EXT grounded: the internal negative generator (spurs -159 dBm/Hz typical).  Every RF port "
         "sits at 0 V dc (the data sheet's note 1): each row starts on a capacitor, and the detector tap holds "
         "BANK_%s_OUT." % (ch, ch, codes, ch, ch, "up" if BK.PULL[ch] == "+3V3" else "down", ch,
                           "C" if BK.PULL[ch] == "+3V3" else "D", ch), cols=60)


def build(S):
    U.begin(S, 600)
    U.S.text(20, 20, "Bands: each channel's four filter rows A-D and their switches", size=3.0, bold=True)
    bank("A", 2, 63.5)
    bank("B", 3, 381.0)
