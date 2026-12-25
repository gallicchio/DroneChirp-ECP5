"""The USB sheet: the USB-C that programs the board, gives it a serial console and powers it on the bench, and the
FT2232H behind it (ported from ECP5-2ADC-2DAC's gen/sheet_usb.py, with its rev A faults fixed).  References 12xx.

Rev A's faults (ECP5-2ADC-2DAC bringup/REVB.md) and what this sheet does about each:
  * row 12: VPHY (4) and VPLL (9) were fed 1.8 V from VREGOUT; the data sheet asks 3.0-3.6 V.  Here they are +3V3
    through a 600 ohm bead (+3V3_FTPHY, the LC filter the data sheet recommends); VREGOUT feeds only VCORE.
  * row 13: D+ and D- were swapped at the chip (`dmp, dpp = u.pin("8"), u.pin("7")`, and pin 7 is DM).  Here every
    FT2232H pin is found by its NAME (DP, DM) from KiCad's symbol, and tools/pin_audit.py walks the pair from the
    USB-C's D+ through the USBLC6-2SC6's I/O1 (1 to 6) to the chip's DP.
  * row 6: the host can reload and watch the FPGA: ADBUS7 drives PROGRAMN through 1 k (the PROG button still wins),
    ADBUS5 reads DONE and ADBUS6 INITN.
  * row 2 (power-cycling from the PC): not fixed here; the power sheet's ideal-diode mux keeps drone power first.

Channel A is MPSSE JTAG (ADBUS0-3: TCK, TDI, TDO, TMS; openFPGALoader -c ft2232), channel B the serial console
(BDBUS0 TXD to the FPGA's UART_RX, BDBUS1 RXD from UART_TX, RTS# and DTR# as FPGA inputs).

The drawing (docs/SCHEMATIC_STYLE.md; redrawn 2026-12-01 after the heat sheet): the USB-C at the left edge, the
FT2232H in the middle, the FPGA's lines leaving at the right.  The receptacle's right side, top to bottom, is VBUS,
CC1, CC2, D-, D+, so the CC lines' block (5.1 k Rd, ESD, 10 k, the ADS7128 and its I2C) sits between VBUS, which climbs
over it to the USBLC6's VBUS pin and its label, and the data pair under it.  The pair crosses itself twice, both the
circuit's: D+ goes through the USBLC6's I/O1 (its upper channel; the layout's choice, rp8) while the receptacle and the
FT2232H both have D- above D+.  The FT2232H's supply pins fan out to the right along its top, each to its own column
with its 100 nF where it meets its rail (+3V3_FTPHY from the bead, +1V8_FTDI, +3V3); its left pins below the pair fan
out downward to REF, RESET#, the EEPROM and the crystal; its right pins fan out downward to the 33 ohm (1 k on
PROGRAMN) and the labels.  The Tag-Connect sits between the JTAG lines: its pin order (TMS, TCK, TDI on one side, TDO
on the other) against ADBUS0-3's (TCK, TDI, TDO, TMS) costs four crossings, all inside its block.  Nothing on the
sheet is joined by a net name.
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import sch_util as U
from sch_util import part, gnd, flag, W, J, note, title, down, up, hier

# ---- where things are (mm, on the 1.27 grid) ------------------------------------------------------------------------
XF, YF = 330.2, 200.66                 # the FT2232H
XFL, XFR = XF - 30.48, XF + 30.48      # its left and right pin ends
YT = YF - 55.88                        # its top (supply) pin ends
XU, YU = 30.48, YF - 27.94             # the USB-C (its D- and D+ meet the USBLC6's I/O2 and I/O1)
XUR = XU + 15.24                       # its pin ends
XE = 203.2                             # the USBLC6 (I/O1 at YU)
Y_VB = 76.2                            # VBUS's row over the CC block
XA, YA = 148.59, 127.0                 # the ADS7128
Y_CC1, Y_CC2 = 96.52, 147.32           # the CC lines' rows
X_R = 411.48                           # the right side's series resistors
X_HL = 469.9                           # the right side's hierarchical labels
Y_RAIL = YT - 33.02                    # the FT2232H's supply rails


def rs(key, ref, xc, y, pin1="left", above=True, off=0.0, **kw):
    """A two-pin part lying on the row y with its pin 1 on the side asked for, its name and value stacked above it (or
    below; `off` further out).  Returns (left end, right end)."""
    ra, va = ((xc, y - 5.08 - off), (xc, y - 3.81 - off)) if above else ((xc, y + 3.81 + off), (xc, y + 5.08 + off))
    pl = part(key, ref, xc, y, rot=90 if pin1 == "left" else 270, ref_at=ra, val_at=va, fsize=1.27,
              justify="center", **kw)
    a, b = sorted(U._pins(pl), key=lambda q: q[0])
    return a, b


def pin_of(pl, key, name):
    return pl.pin(U.pin_named(key, name))


# --------------------------------------------------------------------------------------------- the receptacle and ESD
def receptacle():
    """J1201 and the USBLC6: VBUS over the CC block to the USBLC6's VBUS pin and on to its label; D- and D+ (each two
    pins on the receptacle, joined at it) crossing once into the USBLC6 (D+ through I/O1, pins 1 to 6)."""
    j = part("USBC", "J1201", XU, YU, value="USB-C PROG / SERIAL / 5V", ref_at=(XU - 10.16, YU - 21.59),
             val_at=(XU - 10.16, YU - 20.32))
    gnd(*pin_of(j, "USBC", "GND"))                         # the four GND pins (stacked)
    sx, sy = j.pin("SH")
    W((sx, sy), (sx, sy + 2.54))
    gnd(sx, sy + 2.54)
    U.S.nc(*j.pin("A8"))
    U.S.nc(*j.pin("B8"))
    # D- (A7, B7) and D+ (A6, B6): each pair joined by a short bar at the receptacle
    a7, b7, a6, b6 = j.pin("A7"), j.pin("B7"), j.pin("A6"), j.pin("B6")
    xm, xp = XUR + 2.54, XUR + 5.08
    W(a7, (xm, a7[1]), (xm, b7[1]), b7)
    W(a6, (xp, a6[1]), (xp, b6[1]), b6)
    e = part("USBLC6", "U1201", XE, YU, ref_at=(XE + 2.54, YU - 8.89), val_at=(XE + 2.54, YU - 7.62))
    # the first crossing: D- (upper at the receptacle) down to I/O2 (pin 3, lower), D+ up to I/O1 (pin 1)
    x3, x4 = XE - 17.78, XE - 12.7
    W((xm, a7[1]), (x3, a7[1]), (x3, e.pin("3")[1]), e.pin("3"))
    W((xp, b6[1]), (x4, b6[1]), (x4, e.pin("1")[1]), e.pin("1"))
    J(xm, a7[1])
    J(xp, b6[1])
    U.name(xp + 7.62, a7[1], "USB_DM")
    U.name(xp + 7.62, b6[1], "USB_DP")
    gnd(*e.pin("2"))
    # VBUS: over the CC block to the USBLC6's VBUS pin, and on to the power sheet's mux
    vx, vy = j.pin("A4")
    xv = XUR + 10.16
    W((vx, vy), (xv, vy), (xv, Y_VB), (XE, Y_VB), e.pin("5"))
    J(XE, Y_VB)
    W((XE, Y_VB), (XE + 15.24, Y_VB))
    return j, e


def to_ft(e, u):
    """The second crossing: the USBLC6's I/O1 (D+, its upper channel) down to the FT2232H's DP, I/O2 up to DM."""
    (p6x, p6y), (p4x, p4y) = e.pin("6"), e.pin("4")
    (dmx, dmy), (dpx, dpy) = pin_of(u, "FT2232HL", "DM"), pin_of(u, "FT2232HL", "DP")
    x1, x2 = XE + 17.78, XE + 22.86
    W((p6x, p6y), (x1, p6y), (x1, dpy), (dpx, dpy))
    W((p4x, p4y), (x2, p4y), (x2, dmy), (dmx, dmy))
    U.name(x2 + 2.54, dmy, "USB_DM_F", size=1.0)
    U.name(x2 + 22.86, dpy, "USB_DP_F", size=1.0)


def cc_block(j):
    """CC1 and CC2 climb into the block: 5.1 k Rd down on each, the TPD2E2U06 between them, 10 k each to the ADS7128's
    AIN0 and AIN1 (MON_CC1, MON_CC2); the ADC's I2C leaves for the pMCU's sensors bus."""
    c1, c2 = j.pin("A5"), j.pin("B5")
    xc1, xc2 = XUR + 12.7, XUR + 15.24
    W(c1, (xc1, c1[1]), (xc1, Y_CC1))
    W(c2, (xc2, c2[1]), (xc2, Y_CC2))
    xr = XUR + 22.86                                       # the Rd: 5.1 k down from each line
    for y, ref in ((Y_CC1, "R1201"), (Y_CC2, "R1202")):
        J(xr, y)
        down("R 5.1k", xr, y, ref=ref, fsize=1.27)
    # the TPD2E2U06 between the lines: CC1 down into its pin 3, CC2 up into pin 5
    xt, yt = XUR + 55.88, 121.92
    t = part("TPD2E2U06", "U1205", xt, yt, value="TPD2E2U06", ref_at=(xt - 5.08, yt - 10.16), val_at=(xt - 5.08, yt - 8.89))
    xb1, xb2 = xt - 12.7, xt - 15.24
    W((xb1, Y_CC1), (xb1, t.pin("3")[1]), t.pin("3"))
    W((xb2, Y_CC2), (xb2, t.pin("5")[1]), t.pin("5"))
    gnd(*t.pin("4"))
    U.S.nc(*t.pin("1"))
    U.S.nc(*t.pin("2"))
    # 10 k each into the ADC's AIN0 and AIN1
    a = part("ADS7128", "U1204", XA, YA, value="ADS7128", ref_at=(XA + 3.81, YA + 13.97), val_at=(XA + 3.81, YA + 15.24))
    for y, ref, ain, net, xj, xb, xc, cc in ((Y_CC1, "R1205", "AIN0", "MON_CC1", XA - 26.67, xb1, xc1, "USB_CC1"),
                                             (Y_CC2, "R1206", "AIN1", "MON_CC2", XA - 24.13, xb2, xc2, "USB_CC2")):
        l, r = rs("R 10k", ref, XA - 43.18, y, pin1="left", above=(y == Y_CC1))
        U.line(y, [xc, xr, xb, l[0]])
        J(xb, y)
        px, py = pin_of(a, "ADS7128", ain)
        W(r, (xj, y), (xj, py), (px, py))
        U.name(xr + 1.27, y, cc)
        U.name(r[0] + 1.27, y, net)
    for nm in ("AIN2", "AIN3", "AIN4", "AIN5", "AIN6", "AIN7", "ALERT", "ADDR"):
        U.S.nc(*pin_of(a, "ADS7128", nm))
    U.gnd_row([pin_of(a, "ADS7128", "GND"), a.pin("EP")])
    # supplies on top: AVDD 1 uF and DVDD 100 nF (both +3V3, one flag), DECAP 1 uF to ground
    (avx, avy), (dvx, dvy), (dcx, dcy) = (pin_of(a, "ADS7128", n) for n in ("AVDD", "DVDD", "DECAP"))
    ya1, ya2 = avy - 7.62, avy - 12.7
    W((avx, avy), (avx, ya2 - 2.54))
    flag("+3V3", avx, ya2 - 2.54)
    J(avx, ya1)
    W((avx, ya1), (avx - 10.16, ya1))
    down("C 1uF", avx - 10.16, ya1, ref="C1217", text="left", drop=0, fsize=1.27)
    W((dvx, dvy), (dvx, ya2), (avx, ya2))
    J(avx, ya2)
    J(dvx, ya2)
    W((dvx, ya2), (dvx + 27.94, ya2))
    down("C 100nF", dvx + 27.94, ya2, ref="C1219", drop=0, fsize=1.27)
    W((dcx, dcy), (dcx, ya1), (dcx + 12.7, ya1))
    down("C 1uF", dcx + 12.7, ya1, ref="C1218", drop=0, fsize=1.27)
    U.name(dcx + 1.27, ya1, "CC_ADC_DECAP", size=1.0)
    return a


# ------------------------------------------------------------------------------------------------------ the FT2232H
def ft_supplies(u):
    """The nine supply pins fan out to the right along the top, one column each, each with its 100 nF where it meets its
    rail: VPHY and VPLL on +3V3_FTPHY (from +3V3 through the bead, 4.7 uF at its output), VCORE x3 on +1V8_FTDI,
    VCCIO x4 on +3V3.  VREGIN (+3V3, 4.7 uF and 100 nF) and VREGOUT (+1V8_FTDI, 4.7 uF) on the left side."""
    pins = [("4", "+3V3_FTPHY", "C1212"), ("9", "+3V3_FTPHY", "C1213"), ("12", "+1V8_FTDI", "C1202"),
            ("37", "+1V8_FTDI", "C1203"), ("64", "+1V8_FTDI", "C1204"), ("20", "+3V3", "C1206"), ("31", "+3V3", "C1207"),
            ("42", "+3V3", "C1208"), ("56", "+3V3", "C1209")]
    xcol = u.pin("4")[0]
    rails = {}
    for k, (n, rail, ref) in enumerate(pins):
        px, py = u.pin(n)
        if k:
            h = YT - 2.54 * (9 - k)                       # the outermost pin turns lowest and goes furthest
            W((px, py), (px, h), (xcol, h), (xcol, Y_RAIL))
        else:
            W((px, py), (xcol, Y_RAIL))
        rails.setdefault(rail, []).extend([xcol, xcol + 5.08])
        down("C 100nF", xcol + 5.08, Y_RAIL, ref=ref, drop=0, fsize=1.27)
        xcol += 16.51 if k == 0 else 15.24
    # +3V3_FTPHY: +3V3 through the 600 ohm bead, its flag, 4.7 uF and the ERC's PWR_FLAG, then the rail
    xs = rails["+3V3_FTPHY"]
    xb = xs[0] - 35.56
    a, b = rs("FB600", "FB1201", xb, Y_RAIL, pin1="left", above=False, off=1.27)
    W(a, (a[0] - 2.54, Y_RAIL))
    flag("+3V3", a[0] - 2.54, Y_RAIL)
    xfl, xc, xpf = b[0] + 5.08, b[0] + 12.7, b[0] + 25.4
    W(b, (xfl, Y_RAIL))
    flag("+3V3_FTPHY", xfl, Y_RAIL)
    down("C 4.7uF", xc, Y_RAIL, ref="C1211", drop=0, fsize=1.27)
    U.pwr_flag(xpf, Y_RAIL - 5.08)
    W((xpf, Y_RAIL - 5.08), (xpf, Y_RAIL))
    xs = [xfl, xc, xpf] + xs
    U.line(Y_RAIL, xs)
    for x in xs[:-1]:
        J(x, Y_RAIL)
    for rail in ("+1V8_FTDI", "+3V3"):                     # their flags at the rails' left ends
        xs = rails[rail]
        U.line(Y_RAIL, [xs[0] - 2.54] + xs)
        for x in xs[:-1]:
            J(x, Y_RAIL)
        flag(rail, xs[0] - 2.54, Y_RAIL)
    # VREGIN: up to +3V3, its 100 nF and 4.7 uF hanging to the left
    px, py = pin_of(u, "FT2232HL", "VREGIN")
    xi, yj = px - 2.54, py - 7.62
    W((px, py), (xi, py), (xi, yj - 2.54))
    flag("+3V3", xi, yj - 2.54)
    J(xi, yj)
    W((xi, yj), (xi - 12.7, yj), (xi - 25.4, yj))
    J(xi - 12.7, yj)
    down("C 100nF", xi - 12.7, yj, ref="C1210", text="left", drop=0, fsize=1.27)
    down("C 4.7uF", xi - 25.4, yj, ref="C1205", text="left", drop=0, fsize=1.27)
    # VREGOUT: the 1.8 V regulator's output, 4.7 uF, +1V8_FTDI (the rail over VCORE)
    px, py = pin_of(u, "FT2232HL", "VREGOUT")
    xo = px - 10.16
    W((px, py), (xo, py), (px - 38.1, py))
    J(xo, py)
    down("C 4.7uF 0402", xo, py, ref="C1201", fsize=1.27)
    flag("+1V8_FTDI", px - 38.1, py)


# the left pins below the pair fan out downward (the lower a pin, the nearer the FT2232H its line turns down)
LEFT = [("REF", 195.58), ("~{RESET}", 213.36), ("EECS", 228.6), ("EECLK", 261.62), ("EEDATA", 289.56),
        ("OSCI", 297.18), ("OSCO", 307.34)]
LCOL = {nm: XFL - 5.08 - 2.54 * k for k, (nm, y) in enumerate(reversed(LEFT))}


def ft_left(u):
    """REF (12 k down), RESET# (10 k up, a test pad), the EEPROM (93LC56B: CS over its top, DI from EEDATA, DO back
    through 2.2 k, 10 k up on DO), the 12 MHz crystal with 27 pF each side, TEST to ground."""
    rows = {}
    for nm, y in LEFT:
        px, py = pin_of(u, "FT2232HL", nm)
        W((px, py), (LCOL[nm], py), (LCOL[nm], y))
        rows[nm] = (LCOL[nm], y)
    gnd(*pin_of(u, "FT2232HL", "TEST"))
    # REF: 12 k 1 % down
    x0, y = rows["REF"]
    xr = x0 - 7.62
    W((x0, y), (xr, y))
    down("R 12k", xr, y, ref="R1203", text="left", fsize=1.27)
    U.name(xr + 1.27, y, "FT_REF", size=1.0)
    # RESET#: 10 k up, a test pad (ground it to free JTAG for the Tag-Connect)
    x0, y = rows["~{RESET}"]
    xpu, xtp = x0 - 25.4, x0 - 38.1
    W((x0, y), (xpu, y), (xtp, y))
    J(xpu, y)
    up("R 10k", xpu, y, "+3V3", ref="R1204", fsize=1.27)
    part("TP", "TP1201", xtp, y, value="FT_RESET#", ref_at=(xtp - 1.9, y - 3.81), val_at=(xtp - 1.9, y - 2.54),
         justify="right")
    U.name(xpu + 1.27, y, "FT_RESET_N", size=1.0)
    # the EEPROM
    ex, ey = 236.22, 264.16
    ee = part("93LC56B", "U1203", ex, ey, ref_at=(ex - 7.62, ey + 7.62), val_at=(ex - 7.62, ey + 8.89), justify="right")
    U.decouple(*ee.pin("6"), ["C 100nF"], ["C1216"], "+3V3", pitch=7.62, dy=7.62, fsize=1.27)
    gnd(*ee.pin("2"))
    x0, y = rows["EECS"]                                   # CS: along over the EEPROM and down its left side
    cx, cy = ee.pin("5")
    W((x0, y), (cx - 5.08, y), (cx - 5.08, cy), (cx, cy))
    U.name(x0 - 17.78, y, "EE_CS")
    x0, y = rows["EECLK"]
    W((x0, y), ee.pin("4"))
    U.name(x0 - 17.78, y, "EE_CLK")
    # EEDATA: along its own row, up to DI; DO back to it through 2.2 k.  The 10 k to +3V3 stands on DO, the memory's side of
    # the 2.2 k (FT2232H data sheet, table 3.4, EEDATA): on EEDATA itself it would hold a zero from the memory at 0.77 V or
    # more, and the chip takes 0.8 V at most as a zero
    x0, y = rows["EEDATA"]
    dx_, dy_ = ee.pin("3")
    xd = ex + 30.48
    W((x0, y), (xd, y), (xd, dy_), (dx_, dy_))
    ox, oy = ee.pin("1")
    yo = oy + 5.08
    l, r = rs("R 2.2k", "R1208", ex + 24.13, yo, pin1="left")
    W((ox, oy), (ox + 2.54, oy), (ox + 2.54, yo), l)
    J(ox + 2.54, yo)
    a, b = rs("R 10k", "R1207", ox - 7.62, yo + 10.16, pin1="left", above=False)
    W(b, (ox + 2.54, yo + 10.16), (ox + 2.54, yo))
    W(a, (a[0] - 5.08, a[1]))
    flag("+3V3", a[0] - 5.08, a[1])
    W(r, (xd, yo))
    J(xd, yo)
    U.name(ox + 3.81, yo, "EE_DO", size=1.0)
    U.name(xd + 12.7, y, "EE_DATA")
    # the crystal: OSCI over its top to pin 1, OSCO to pin 3; 27 pF each
    xx = 271.78
    y_ = part("XTAL12", "Y1201", xx, rows["OSCO"][1], value="12MHz", ref_at=(xx + 5.08, rows["OSCO"][1] - 6.35),
              val_at=(xx + 5.08, rows["OSCO"][1] - 5.08))
    x0, y = rows["OSCO"]
    xn = xx + 8.89
    W((x0, y), (xn, y), y_.pin("3"))
    J(xn, y)
    down("C 27pF", xn, y, ref="C1215", fsize=1.27)
    x0, y = rows["OSCI"]
    xn = xx - 8.89
    p1 = y_.pin("1")
    W((x0, y), (xn, y), (xn, p1[1]), p1)
    J(xn, p1[1])
    down("C 27pF", xn, p1[1], ref="C1214", text="left", fsize=1.27)
    gnd(*y_.pin("2"))
    U.name(xx + 12.7, y, "FT_OSCI", size=1.0)
    U.name(xx + 10.16, rows["OSCO"][1], "FT_OSCO", size=1.0)


# the right pins: (pin, its row, the 33 ohm (1 k), the FT side's name, the label, its shape)
RIGHT = [("ADBUS0", 152.4, "R1209", "R 33", "FT_TCK", "JTAG_TCK", "output"),
         ("ADBUS1", 167.64, "R1210", "R 33", "FT_TDI", "JTAG_TDI", "output"),
         ("ADBUS2", 198.12, "R1212", "R 33", "FT_TDO", "JTAG_TDO", "input"),
         ("ADBUS3", 213.36, "R1211", "R 33", "FT_TMS", "JTAG_TMS", "output"),
         # ADBUS7, not ADBUS4, since 2026-12-24 (a reviewer's finding): in serial mode ADBUS4 is DTR#, an output, so a program that opened
         # this port as a serial port pulled PROGRAMN low and unloaded the FPGA; ADBUS7 is RI#, an input
         ("ADBUS5", 228.6, "R1217", "R 33", "FT_DONE", "DONE", "bidirectional"),
         ("ADBUS6", 243.84, "R1218", "R 33", "FT_INITN", "INITN", "bidirectional"),
         ("ADBUS7", 259.08, "R1219", "R 1k", "FT_PROGRAMN", "PROGRAMN", "bidirectional"),
         ("BDBUS0", 274.32, "R1213", "R 33", "FT_TXD", "UART_RX", "output"),
         ("BDBUS1", 289.56, "R1214", "R 33", "FT_RXD", "UART_TX", "input"),
         ("BDBUS2", 304.8, "R1215", "R 33", "FT_RTS_N", "FTDI_RTS_N", "output"),
         ("BDBUS4", 320.04, "R1216", "R 33", "FT_DTR_N", "FTDI_DTR_N", "output")]
RCOL = {r[0]: XFR + 2.54 + 2.54 * k for k, r in enumerate(reversed(RIGHT[1:]))}
RROW = {r[5]: r[1] for r in RIGHT}


def ft_right(u):
    """The used pins fan out downward to their rows (ADBUS0 straight), 33 ohm on each at the FT2232H (1 k on
    PROGRAMN: the PROG button still wins), on to the labels; the unused pins marked."""
    for pn, y, ref, key, ftnet, net, shape in RIGHT:
        px, py = pin_of(u, "FT2232HL", pn)
        x0 = RCOL.get(pn)
        if x0 is None:
            x0 = px
        else:
            W((px, py), (x0, py), (x0, y))
        l, r = rs(key, ref, X_R, y, pin1="left")
        W((x0, y), l)
        if net not in ("JTAG_TCK", "JTAG_TDI", "JTAG_TDO", "JTAG_TMS"):
            W(r, (X_HL, y))
        U.name(XFR + 29.21, y, ftnet)
    for pn in ["ADBUS4"] + ["ACBUS%d" % k for k in range(8)] + ["BDBUS3", "BDBUS5", "BDBUS6", "BDBUS7"] + \
              ["BCBUS%d" % k for k in range(8)] + ["~{PWREN}", "~{SUSPEND}"]:
        U.S.nc(*pin_of(u, "FT2232HL", pn))


def tag_connect():
    """J1202, a TC2030 for an external JTAG programmer (copper only), between TDI's row and TDO's: TDO into its pin 3
    from below, TDI and TCK down its right side from above, TMS up round them from below (four crossings: its pin order
    against ADBUS0-3's).  +3V3 on pin 1, ground on pin 5."""
    xt, yt = 431.8, 182.88
    tc = part("TAGCONNECT", "J1202", xt, yt, value="TC2030 JTAG", ref_at=(xt + 1.27, yt + 6.35), val_at=(xt + 1.27, yt + 7.62))
    xr = X_R + 3.81
    p1, p3, p5 = tc.pin("1"), tc.pin("3"), tc.pin("5")
    W(p1, (p1[0] - 2.54, p1[1]))
    flag("+3V3", p1[0] - 2.54, p1[1])
    W(p5, (p5[0] - 2.54, p5[1]))
    gnd(p5[0] - 2.54, p5[1])
    ytdo = RROW["JTAG_TDO"]
    xo = p3[0] - 7.62
    W((xr, ytdo), (xo, ytdo), (X_HL, ytdo))
    J(xo, ytdo)
    W((xo, ytdo), (xo, p3[1]), p3)
    for net, pn, xv in (("JTAG_TCK", "4", xt + 10.16), ("JTAG_TDI", "6", xt + 12.7), ("JTAG_TMS", "2", xt + 15.24)):
        y = RROW[net]
        W((xr, y), (xv, y), (X_HL, y))
        J(xv, y)
        px, py = tc.pin(pn)
        W((xv, y), (xv, py), (px, py))


def labels():
    """The hierarchical labels, in the order the sheet first drew them (the root's sheet pins follow it)."""
    hier(XE + 15.24, Y_VB, "VBUS", "output", 0)
    for net in ("JTAG_TCK", "JTAG_TDI", "JTAG_TMS", "JTAG_TDO", "UART_RX", "UART_TX", "FTDI_RTS_N", "FTDI_DTR_N",
                "PROGRAMN", "DONE", "INITN"):
        hier(X_HL, RROW[net], net, next(r[6] for r in RIGHT if r[5] == net), 0)
    for nm, net, shape in (("SCL", "SNS_SCL", "input"), ("SDA", "SNS_SDA", "bidirectional")):
        px, py = pin_of(ADC[0], "ADS7128", nm)
        W((px, py), (px + 7.62, py))
        hier(px + 7.62, py, net, shape, 0)


ADC = []


def build(S):
    U.begin(S, ref_base=1200)
    title(20, 18, "USB: the USB-C (programming, serial console, bench power) and the FT2232H", size=3.0)
    j, e = receptacle()
    ADC[:] = [cc_block(j)]
    u = part("FT2232HL", "U1202", XF, YF, ref_at=(XF - 26.67, YF + 60.96), val_at=(XF - 26.67, YF + 62.23))
    to_ft(e, u)
    ft_supplies(u)
    ft_left(u)
    ft_right(u)
    U.gnd_row([pin_of(u, "FT2232HL", "AGND")] + [u.pin(n) for n in U.pins_named("FT2232HL", "GND")])
    tag_connect()
    labels()
    note(20, 210, "USB-C: a device (5.1 k Rd on CC1 and CC2), USB 2.0 full/high speed.  Its VBUS goes to the power "
         "sheet's ideal-diode mux, which takes it only when the drone input is absent.  ESD: USBLC6-2SC6, D+ through "
         "I/O1 (pins 1 to 6), D- through I/O2 (pins 3 to 4): the channels chosen so both pairs run straight on the "
         "board (USB cannot be inverted).", cols=60, size=1.27)
    note(110, 26, "The CC lines' ADC: an ADS7128 (8-channel 12-bit I2C ADC) at 0x10 on the pMCU's sensors bus (SNS), "
         "AVDD = +3V3 its reference; ADDR open.  AIN0 MON_CC1, AIN1 MON_CC2, each CC through 10 k; AIN2-AIN7 unused.  "
         "The source's current limit across the 5.1 k Rd: 0.2-0.66 V default USB, 0.66-1.23 V 1.5 A, above that "
         "3 A, so the heaters stay within it on the bench.  TPD2E2U06: CC ESD, 5.5 V working, 1.5 pF.",
         cols=60, size=1.27)
    note(240, 26, "FT2232H (FTDI, LQFP-64), dual USB to UART/JTAG: VREGIN on +3V3; its 1.8 V regulator (VREGOUT) feeds "
         "VCORE x3 only, 4.7 uF at VREGOUT and 100 nF a pin; VCCIO x4 on +3V3, 100 nF a pin; VPHY and VPLL on +3V3 "
         "through a 600 ohm bead, 4.7 uF and 100 nF each (DS_FT2232H: \"+3.3V input ... It is recommended that this "
         "supply is filtered using an LC filter\").", cols=60, size=1.27)
    note(488, 140, "Channel A, MPSSE JTAG: ADBUS0-3 TCK, TDI, TDO, TMS (openFPGALoader -c ft2232); ADBUS7 drives "
         "PROGRAMN through 1 k (the PROG button still wins), ADBUS5 reads DONE, ADBUS6 INITN.  Channel B, the serial "
         "console: BDBUS0 TXD to the FPGA's UART_RX, BDBUS1 RXD from UART_TX, RTS# and DTR# as FPGA inputs.  33 ohm at "
         "each line, at the FT2232H.", cols=44, size=1.27)
    note(488, 175, "J1202, TC2030 Tag-Connect (copper only): an external JTAG programmer on the FPGA's JTAG.  Hold "
         "RESET# low at its test pad first: the FT2232H's outputs then float.", cols=44, size=1.27)
    note(150, 335, "93LC56B EEPROM: optional (a blank one enumerates; ftdi_eeprom names the board).  DO joins DI through "
         "2.2 k, 10 k up on DATA.  12 k 1 % on REF; 12 MHz crystal, 27 pF loads; RESET# 10 k up.", cols=60, size=1.27)
