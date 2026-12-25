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

The drawing (docs/SCHEMATIC_STYLE.md): each channel left to right, BANK_x_IN at the left edge, SW1, the four rows as
four tiles, SW2 (mirrored: throws on the left), BANK_x_OUT at the right.  Each switch is drawn in the body style of the
PE42540's symbol (gen/symbols.py) whose throws stand in the rows' order, so the fan to the rows has no crossing.  The
control comes in from below: BAND_x_V1 along the bottom into SW1 and the inverter, BAND_x_V1N on along the bottom into
SW2, BAND_x_V2 as a rail under the rows into both.  Nothing on the sheet is joined by a net name.
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import sch_util as U
from sch_util import G, part, gnd, flag, W, J, label, note, title, box, series, down, up, chain, hier
import levels as LV
import bank as BK
ROW_PITCH = 50.8
X_IN = 30.48                                   # the left edge: BANK_x_IN, BAND_x_V1
X_SW1 = 134.62                                 # the incoming switch's centre
STYLE1 = ["18", "23", "2", "7"]                # the PE42540 symbol's throws, top to bottom, in body style 1 (style 2: reversed)


def style_for(throws):
    """The PE42540's body style whose throws, top to bottom, are `throws` (the rows' order, A to D)."""
    if throws == STYLE1:
        return 1
    assert throws == STYLE1[::-1], "rows meet this switch in an order neither body style draws: %s" % throws
    return 2


def switch(ref, x, y, throws, cref, mirror=None):
    """A PE42540 at (x, y) in the body style that puts `throws` (the rows' pins, A to D) top to bottom; mirrored for
    the outgoing switch (throws on the left, RFC on the right).  VDD to +3V3 with its 100 nF at the pin; VSS_EXT and
    the 24 ground pins on one bar to one ground, at the end away from the control pins."""
    # (a mirrored symbol's fields: kisch writes the reference "top" and the value "bottom", and KiCad then hangs the
    # reference below its anchor and stands the value on its own, so their anchors are set further apart)
    at = dict(ref_at=(x - 35.56, y - 20.32), val_at=(x - 35.56, y - 15.24)) if mirror else \
        dict(ref_at=(x - 35.56, y - 17.78), val_at=(x - 35.56, y - 16.51))
    sw = part("PE42540", ref, x, y, style=style_for(throws), mirror=mirror, **at)
    U.decouple(*sw.pin(BK.SW_VDD), ["C 100nF"], [cref], "+3V3", side=-1 if mirror else +1)
    U.gnd_row([sw.pin(BK.SW_VSS)] + [sw.pin(p) for p in BK.SW_GND], away_from=sw.pin(BK.SW_V1)[0])
    return sw


def bank(ch, h, y0):
    """One channel's bank; y0 is row A's row."""
    title(20, y0 - 33, "Channel %s: the filter bank (rows A-D between two PE42540 switches)" % ch, size=2.5)
    thr = BK.CHANNELS[ch]
    yc = y0 + 1.5 * ROW_PITCH
    rows_y = [y0 + k * ROW_PITCH for k in range(4)]
    # --- SW1: BANK_x_IN from the left edge into RFC; its throws fan out to the rows, the outer rows turning first
    sw1 = switch("U%d06" % h, X_SW1, yc, [thr[r][0] for r in BK.ORDER], "C%d66" % h)
    cx, cy = sw1.pin(BK.SW_RFC)
    W((X_IN, cy), (cx, cy))
    hier(X_IN, cy, "BANK_%s_IN" % ch, "input", 180)
    xt = sw1.pin(thr["A"][0])[0]
    xr0 = xt + 25.4
    ends = []
    for k, r in enumerate(BK.ORDER):
        yr = rows_y[k]
        px, py = sw1.pin(thr[r][0])
        xcol = xt + (5.08 if k in (0, 3) else 10.16)
        W((px, py), (xcol, py), (xcol, yr), (xr0, yr))
        U.name(xcol + 1.27, yr, "ROW_%s%s_IN" % (ch, r), size=1.0)
        items = [("W", 2.54)] + LV.row_items(r, h) + [("W", 5.08)]
        xe, _ = chain(xr0, yr, items, pitch=17.78, fsize=1.27)
        ends.append((xe, yr))
        box(xr0 + 1.0, yr - 21.0, xe - xr0 - 1.0, 44.0)
        U.S.text(xr0 + 3.0, yr - 17.5, BK.TITLES[r], size=1.27, bold=True)
    # --- SW2, mirrored: the rows fan in to its throws, RFC out to the right edge
    xq = max(x for x, _ in ends) + 15.24 + 40.64 + 25.4
    sw2 = switch("U%d07" % h, xq, yc, [thr[r][1] for r in BK.ORDER], "C%d68" % h, mirror="y")
    xt2 = sw2.pin(thr["A"][1])[0]
    for k, r in enumerate(BK.ORDER):
        xe, yr = ends[k]
        px, py = sw2.pin(thr[r][1])
        xcol = xt2 - (5.08 if k in (0, 3) else 10.16)
        W((xe, yr), (xcol, yr), (xcol, py), (px, py))
        U.name(xe + 1.27, yr, "ROW_%s%s_OUT" % (ch, r), size=1.0)
    rx, ry = sw2.pin(BK.SW_RFC)
    W((rx, ry), (rx + 25.4, ry))
    hier(rx + 25.4, ry, "BANK_%s_OUT" % ch, "output", 0)
    for k, r in enumerate(BK.ORDER):
        note(rx + 50.8, rows_y[k] - 12.7, LV.row_note(r), cols=70, size=1.27)
    # --- the control, from below.  Three lines, none crossing another:
    #   BAND_x_V1  along the top row of the band from the left edge, up into SW1's V1; a branch down to the inverter
    #   BAND_x_V1N from the inverter along the bottom row, up into SW2's V1
    #   BAND_x_V2  enters right of the inverter and runs between the two as a rail, up into both switches' V2
    ya = rows_y[3] + 38.1
    yv2, yinv = ya + 7.62, ya + 27.94
    (x1, y1), (x2, y2) = sw1.pin(BK.SW_V1), sw1.pin(BK.SW_V2)
    (x1n, y1n), (x2n, y2n) = sw2.pin(BK.SW_V1), sw2.pin(BK.SW_V2)
    xj = X_IN + 17.78
    W((X_IN, ya), (xj, ya), (x1, ya), (x1, y1))
    hier(X_IN, ya, "BAND_%s_V1" % ch, "input", 180)
    U.name(xj + 2.54, ya, "BAND_%s_V1" % ch)
    J(X_IN + 7.62, ya)
    down("C 100pF", X_IN + 7.62, ya, ref="C%d93" % h, fsize=1.27)
    inv = U.part_at_pin("LVC2G14", "U%d08" % h, "1", xj + 12.7, yinv, val_at=(xj + 12.7 + 13.97, yinv + 8.89))
    J(xj, ya)
    W((xj, ya), (xj, yinv), inv.pin("1"))
    ax, ay = inv.pin("3")                              # the second gate's input: grounded (its output open)
    W((ax, ay), (ax - 2.54, ay))
    gnd(ax - 2.54, ay)
    U.S.nc(*inv.pin("4"))
    U.decouple(*inv.pin("5"), ["C 100nF"], ["C%d70" % h], "+3V3", side=+1)
    gnd(*inv.pin("2"))
    ox, oy = inv.pin("6")
    xc95 = ox + 20.32
    W((ox, oy), (xc95, oy), (x1n, oy), (x1n, y1n))
    U.name(ox + 2.54, oy, "BAND_%s_V1N" % ch)
    J(xc95, oy)
    down("C 100pF", xc95, oy, ref="C%d95" % h, fsize=1.27)
    xl2 = x2 - 7.62                                    # BAND_x_V2 enters here: right of the inverter, left of SW1's V2
    hier(xl2, yv2, "BAND_%s_V2" % ch, "input", 180)
    xc94 = x2 + 12.7
    W((xl2, yv2), (x2, yv2), (xc94, yv2), (x2n, yv2), (x2n, y2n))
    W((x2, yv2), (x2, y2))
    J(x2, yv2)
    U.name(xc94 + 5.08, yv2, "BAND_%s_V2" % ch)
    J(xc94, yv2)
    down("C 100pF", xc94, yv2, ref="C%d94" % h, fsize=1.27)
    codes = ", ".join("row %s %s%s" % (r, *BK.BAND_CODE[ch][r]) for r in BK.ORDER)
    note(rx + 50.8, rows_y[3] + 30.48, "PE42540: SP4T absorptive RF switch, 10 Hz to 8 GHz.  Band select (its Table 5, V1 V2: RF1 L L, "
         "RF2 H L, RF3 L H, RF4 H H).  SW1 takes BAND_%s_V1 "
         "/ V2 from the pMCU (channel %s: %s); SW2, not turned on the board where SW1 is turned 180 degrees, meets each "
         "row on the throw whose code has V1 inverted: BAND_%s_V1N from the 74LVC2G14 (Schmitt inverter, one gate used) "
         "and BAND_%s_V2 itself.  The pMCU's "
         "lines are pulled %s, so channel %s powers up on row %s.  100 pF on each control line.  VDD and the control lines "
         "share +3V3.  VSS_EXT grounded: the internal negative generator (spurs -159 dBm/Hz typical).  Every RF port "
         "sits at 0 V dc (the data sheet's note 1): each row starts on a capacitor, R%d68 (10 k, at the balun) holds BANK_%s_IN and the "
         "detector tap BANK_%s_OUT." % (ch, ch, codes, ch, ch, "up" if BK.PULL[ch] == "+3V3" else "down", ch,
                           "C" if BK.PULL[ch] == "+3V3" else "D", h, ch, ch), cols=64, size=1.27)


def build(S):
    U.begin(S, 600)
    U.S.text(20, 20, "Bands: each channel's four filter rows A-D and their switches", size=3.0, bold=True)
    # (DroneChirp-ECP5, A1: the two channels a page's half each; the switch's note beside the row notes, at the right)
    bank("A", 2, 60.96)
    bank("B", 3, 60.96 + 271.78)
