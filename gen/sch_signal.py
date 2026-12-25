"""The signal sheet (A1): the reference input and the PLL across the middle, the clock fanout, and the two
channels, A above and B below, each from its transceiver lane to its SMA:

    TX lane -> AC coupling -> NB7V52M flip-flop (clocked at 3.75 GHz) -> balun -> filter -> printed stubs
            -> detector tap -> PE43711 attenuator -> (optional amplifier) -> 10 dB pad -> ESD -> SMA
                               flip-flop outputs -> 22 ohm taps -> the lane's receiver (loopback)

References: the clock 1xx, channel A 2xx, channel B 3xx (the two channels are drawn by one function and differ
only in their names and hundreds).  Values chosen by a calculation come from build/budget.json,
build/filter_design.json and build/pll_loop.json through gen/levels.py.
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))
sys.path.insert(0, HERE)
import sch_util as U
from sch_util import G, part, hpart, vpart, gnd, flag, W, J, label, note, title, box, series, down, up, chain, pin_to
import levels as LV

Y_A, Y_CLK, Y_B = 101.6, 289.56, 424.18       # channel A's RF line, the clock row, channel B's RF line


def hier(S, x, y, name, shape, rot):
    S.hlabel(x, y, name, shape=shape, rot=rot)


def tap_up(x, y0, net):
    """The loopback tap standing on a line at (x, y0): 20 ohm (sim/bias_lb.py: 1.26 x the receiver's minimum at
    10 MHz), 100 nF, then the LOOP hierarchical label on top (rev B: to the RX mux on the GNSS sheet)."""
    vpart("R 20", U.nref("R"), x, y0 - G - 3.81, text="right", fsize=1.0)
    W((x, y0), (x, y0 - G))
    vpart("C 100nF", U.nref("C"), x, y0 - 2 * G - 7.62 - 3.81, text="right", fsize=1.0)
    W((x, y0 - G - 7.62), (x, y0 - 2 * G - 7.62))
    W((x, y0 - 2 * G - 15.24), (x, y0 - 3 * G - 15.24))
    U.S.hlabel(x, y0 - 3 * G - 15.24, net, shape="output", rot=90)


def feed(x, y0, d, refs, cap=None):
    """A flip-flop output's DC feed from the node (x, y0), going up (d = -1) or down (d = +1): 100 nH, then 330 nH
    with 680 ohm across it, then 10 uH with 680 ohm across it, to +2V5_CML (sim/bias_lb.py: >= 414 ohm from 10 MHz to
    1.5 GHz at every tolerance corner, no dips).  refs: the five references in that order; cap: the 100 nF at the
    rail end, to ground (one per channel)."""
    def stage(key, ref, yy):
        yc = yy + d * (G + 3.81)
        t, b = vpart(key, ref, x, yc, text="right", fsize=1.0)
        near, far = (b, t) if d < 0 else (t, b)
        W((x, yy), near)
        return near, far, yc
    near, far, _ = stage("L100N", refs[0], y0)
    yy = far[1]
    for lkey, lref, rref in (("L330N", refs[1], refs[2]), ("L10U", refs[3], refs[4])):
        near, far, yc = stage(lkey, lref, yy)
        rt, rb = vpart("R 680", rref, x - 5.08, yc, text="left", fsize=1.0)
        rn, rf = (rb, rt) if d < 0 else (rt, rb)
        W(near, rn)
        W(far, rf)
        J(*near)
        J(*far)
        yy = far[1]
    ye = yy + d * G
    W((x, yy), (x, ye))
    if d < 0:
        flag("+2V5_CML", x, ye)
    else:
        W((x, ye), (x - 2.54, ye))
        flag("+2V5_CML", x - 2.54, ye)
    if cap:
        J(x - 5.08, yy)
        W((x - 5.08, yy), (x - 17.78, yy))
        down("C 100nF", x - 17.78, yy, ref=cap, text="left")


def pulldown_h(x, y, side):
    """An LVPECL output's DC path drawn sideways off a vertical wire: 100 ohm lying to one side (+1 right,
    -1 left), its far end to ground."""
    J(x, y)
    a, b = series("R 100", x + side * 6.35, y, above=True)
    near, far = (a, b) if side > 0 else (b, a)
    W((x, y), near)
    gnd(*far)


def channel(S, ch, y, base):
    """One channel, its RF line on row y (the flip-flop's Q row continues through the balun into it).
    ch: "A" (lane 0) or "B" (lane 1).  Returns where its two clock legs end; fanout() draws the runs."""
    lane = {"A": "0", "B": "1"}[ch]
    h = base // 100
    U.block(base)
    title(20, y - 55, "Channel %s: transceiver lane %s, retimed, filtered, levelled, to OUT %s" % (ch, lane, ch), size=2.5)
    xff, yf = 250.0, y + 5.08
    ff = U.part("NB7V52M", "U%d01" % h, xff, yf)
    # --- data in: TXn from the connector sheet, AC-coupled (the SYZYGY spec: the pod couples).  The D leg's block rides
    # a row higher so each capacitor's name sits clear of the other leg.
    # (layout agent 7's swap helper, 2026-11-26, rp8: the twist check) P/N swapped at the blocks' entries: TXn_N into the
    # D block (C?01), TXn_P into the D-bar block (C?02), so the line from the balls (W4/W5, W8/W9) to the blocks runs
    # straight; the gateware inverts DCU0 CH0/CH1's TX polarity to match
    (dpx, dpy), (dnx, dny) = ff.pin("2"), ff.pin("3")
    xl, xc = xff - 50.8, xff - 33.02
    yr = dpy - 5.08
    a, b = series("C 100nF", xc, yr, above=True)
    W((xl, yr), a)
    W(b, (xff - 22.86, yr), (xff - 22.86, dpy), (dpx, dpy))
    hier(S, xl, yr, "TX%s_N" % lane, "input", 180)
    a, b = series("C 100nF", xc, dny, above=True)
    W((xl, dny), a)
    W(b, (dnx, dny))
    hier(S, xl, dny, "TX%s_P" % lane, "input", 180)
    note(xl - 2, dny + 8, "TX%s is wired P/N-swapped at its DC blocks (TX%s_N into D, TX%s_P into D-bar), so the pair runs "
         "straight from the FPGA's balls to the blocks: the gateware inverts DCU0 CH%s's TX polarity to match."
         % (lane, lane, lane, lane), cols=30)
    # --- the 3.75 GHz clock in: 100 pF C0G on each leg; the N leg rides a row lower.  The legs come from the fanout
    # (fanout() draws them): channel A's from below, P outermost; channel B's from above, N outermost.
    (cpx, cpy), (cnx, cny) = ff.pin("6"), ff.pin("7")
    a_p, b_p = series("C 100pF", xff - 30.48, cpy, above=False)
    W(b_p, (cpx, cpy))
    yn = cny + 5.08
    a_n, b_n = series("C 100pF", xff - 40.64, yn, above=True)
    W(b_n, (xff - 22.86, yn), (xff - 22.86, cny), (cnx, cny))
    xP, xN = (xff - 58.42, xff - 55.88) if ch == "A" else (xff - 71.12, xff - 73.66)
    W((xP, cpy), a_p)
    W((xN, yn), a_n)
    ends = {"P": (xP, cpy), "N": (xN, yn)}
    U.decouple(*ff.pin("12"), ["C 100pF", "C 100nF"], [U.nref("C"), U.nref("C")], "+2V5_CML")
    # (netlist rp13, 2026-12-01; strategy review A4/A5) the Kelvin tap of +2V5_CML at this flip-flop: 16.9 k thin film
    # from the VCC pin (its pad 1 stands on the pin's pad on the board, as the P26 capacitors do), the top half of a
    # 1:1 divider whose bottom half and 100 nF sit at the 16-bit converter (control sheet): 1.27 V there for 2.535 V
    (vx, vy) = ff.pin("12")
    yk, xk = vy - 5.08, vx - 12.7
    tap = part("R 16.9k TF", "R%d95" % h, xk, yk, rot=270, ref_at=(xk, yk - 4.3), val_at=(xk, yk - 3.9), fsize=1.0,
               justify="center")
    assert tap.pin("1")[0] > tap.pin("2")[0], "the tap's pad 1 must face the VCC pin"
    W((vx, yk), tap.pin("1"))
    J(vx, yk)
    W(tap.pin("2"), (xk - 8.89, yk))
    hier(S, xk - 8.89, yk, "CML_SNS_%s" % ch, "output", 180)
    # (netlist rp14, 2026-12-01; the coordinator's item 7, from thermal agent T1's study) the thermometer: an 0402 NTC
    # on the bottom directly under this flip-flop, both ends to its lane's converter (control sheet), which feeds it
    # about 11 uA through 100 k and reads it against a 200 k thin film.  No part of its network stands here
    xt, yt = xff - 27.94, yf - 35.56
    th = part("NTC 10k", "TH%d01" % h, xt, yt, rot=90, ref_at=(xt, yt - 4.3), val_at=(xt, yt - 3.9), fsize=1.0, justify="center")
    (tax, tay), (tbx, tby) = sorted((th.pin("1"), th.pin("2")), key=lambda q: q[0])
    assert th.pin("1")[0] < th.pin("2")[0]
    W((tax - 5.08, tay), (tax, tay))
    hier(S, tax - 5.08, tay, "FF_NTC_%s_P" % ch, "passive", 180)
    W((tbx, tby), (tbx + 5.08, tby))
    hier(S, tbx + 5.08, tby, "FF_NTC_%s_N" % ch, "passive", 0)
    U.S.text(xt - 14, yt + 5.5, "TH%d01: on the bottom, under U%d01" % (h, h), size=1.0)
    # --- the termination bias: VTD, VTD-bar, VTCLK, VTCLK-bar, VTR and R on one bar; 49.9 ohm over 150 ohm from
    # +2V5_CML, 1.88 V, 100 nF.  Stiff (37 ohm): six inputs' worst-case bias currents (+-250 uA each) move it 0.06 V.
    vt_pins = ["1", "4", "5", "8", "13", "14"]
    by = yf + 15.24
    xs = []
    for pn in vt_pins:
        px, py = ff.pin(pn)
        W((px, py), (px, by))
        xs.append(px)
    U.line(by, xs)
    for x in xs[:-1]:
        J(x, by)
    x1 = xs[0]
    ynode = yf + 30.48
    W((x1, by), (x1, ynode))
    J(x1, yf + 22.86)
    W((x1, yf + 22.86), (x1 + 5.08, yf + 22.86))
    down("C 100nF", x1 + 5.08, yf + 22.86, text="right", drop=0)
    J(x1, ynode)
    W((x1, ynode), (x1 - 5.08, ynode))
    up("R 49.9", x1 - 5.08, ynode, "+2V5_CML", text="left")
    down("R 150", x1, ynode, text="left")
    S.nc(*ff.pin("16"))                  # VTR-bar open: R-bar's internal 50 ohm carries no current
    for pin in ("9", "EP"):
        gnd(*ff.pin(pin))
    # --- the enable: R-bar pulled to +2V5_CML by 1 k (run), pulled to 1.36 V through 1.2 k when the AND of the
    # FPGA's TX_EN and the pMCU's FF_EN_x is low (reset); 545 ohm: R-bar's worst-case input current moves it 0.14 V
    rbx, rby = ff.pin("15")
    ypu, yg = yf + 22.86, yf + 60.96        # the gate below the Q-bar loop (yf + 40.64)
    W((rbx, rby), (rbx, yg))
    J(rbx, ypu)
    a, b = series("R 1k", rbx + 7.62, ypu, above=True)
    W((rbx, ypu), a)
    W(b, (b[0] + 2.54, ypu))
    flag("+2V5_CML", b[0] + 2.54, ypu)
    gate = U.part_at_pin("LVC1G08", "U%d02" % h, "4", xff + 27.94, yg, mirror="y")
    a, b = series("R 1.2k", (rbx + xff + 27.94) / 2, yg, above=False)
    W((rbx, yg), a)
    W(b, gate.pin("4"))
    for pin, net in (("1", "TX_EN"), ("2", "FF_EN_%s" % ch)):
        px, py = gate.pin(pin)
        W((px, py), (px + 7.62, py))
        hier(S, px + 7.62, py, net, "input", 0)
    # (netlist rp16, ECP5 layout agent 12) the gate's own 100 nF at its VCC pin (its nearest had been the feed's C?86)
    U.decouple(*gate.pin("5"), ["C 100nF"], ["C%d98" % h], "+2V5_CML", side=-1, pitch=7.62, dy=2.54, fsize=1.0)
    gnd(*gate.pin("3"))
    note(xff + 66, yg - 6, "OUT %s is silent unless BOTH the FPGA's TX_EN and the pMCU's FF_EN_%s are high: the gate's "
         "output low pulls R-bar to 1.36 V through 1.2 k against 1 k (R sits at the 1.88 V bias: reset, Q low); high, "
         "R-bar goes to 2.5 V (run).  VTR-bar is open, so the bias carries no reset current.  TX_EN is pulled down "
         "(10 k, control sheet): an FPGA that is unconfigured or configuring leaves OUT %s silent." % (ch, ch, ch), cols=44)
    # --- the outputs.  Q runs straight on along the RF row through its 1 nF to the balun, its choke to +2V5_CML and its
    # loopback tap (22 ohm, 100 nF, to RXn_P) standing above.  Q-bar dips into a loop below, its choke and tap
    # standing inside the loop, and comes back up into the balun's other input.
    (qx, qy), (nqx, nqy) = ff.pin("11"), ff.pin("10")
    bal = U.part_at_pin("ETC1-1-13", "T%d01" % h, "3", xff + 60.96, qy)
    yu = yf + 40.64                  # deep enough for Q-bar's three-stage feed to stand up inside the loop
    W((qx, qy), (xff + 30.48, qy))
    J(xff + 30.48, qy)
    feed(xff + 30.48, qy, -1, ["L%d86" % h, "L%d87" % h, "R%d87" % h, "L%d88" % h, "R%d88" % h], cap="C%d86" % h)
    W((xff + 30.48, qy), (xff + 40.64, qy))
    J(xff + 40.64, qy)
    tap_up(xff + 40.64, qy, "LOOP%s_T_P" % lane)   # (tap helper: P28 Y, via U?12)
    a, b = series("C 10nF C0G", xff + 53.34, qy, above=True)
    W((xff + 40.64, qy), a)
    W(b, bal.pin("3"))
    W((nqx, nqy), (xff + 25.4, nqy), (xff + 25.4, yu), (xff + 35.56, yu))
    J(xff + 35.56, yu)
    feed(xff + 35.56, yu, -1, ["L%d89" % h, "L%d90" % h, "R%d90" % h, "L%d91" % h, "R%d91" % h])
    # (netlist rp15, 2026-12-01; the rules audit's finding 5) the Q-bar feed's own 100 nF at its 10 uH choke's cold pad,
    # as the Q feed has C?86 at its L?88: a choke's cold end with no bypass beside it leaves the RF it passes on the
    # rail.  Named, not wired, until this sheet is redrawn; it stands at L?91's +2V5_CML pad on the board
    U.series_net("C 100nF", "C%d87" % h, xff - 5.08, yf + 78.74, "+2V5_CML", "GND")
    U.S.text(xff - 12.7, yf + 92.71, "C%d87: at L%d91's cold pad" % (h, h), size=1.0)
    W((xff + 35.56, yu), (xff + 45.72, yu))
    J(xff + 45.72, yu)
    tap_up(xff + 45.72, yu, "LOOP%s_T_N" % lane)   # (tap helper: P28 Y, via U?12)
    # the GNSS sampler's injection (the GNSS sheet; FRONTEND.md 1.5): 330 ohm at each output node, labelled across
    label(xff + 30.48, qy, "FFQ_%s" % ch)
    label(xff + 35.56, yu, "FFQB_%s" % ch)
    for k, (node, sfx) in enumerate((("FFQ_%s" % ch, "P"), ("FFQB_%s" % ch, "N"))):
        xi, yi = xff + 76.2, yf + 66.04 + 7.62 * k
        U.series_net("R 330", "R%d%02d" % (h, 84 + k), xi, yi, node, "INJ%s_%s" % (lane, sfx))
        W((xi + 6.35, yi), (xi + 15.24, yi))
        hier(S, xi + 15.24, yi, "INJ%s_%s" % (lane, sfx), "output", 0)
    a, b = series("C 10nF C0G", xff + 53.34, yu, above=False)
    W((xff + 45.72, yu), a)
    p5 = bal.pin("5")
    W(b, (xff + 58.42, yu), (xff + 58.42, p5[1]), p5)
    # (2026-12-24, a reviewer's finding) the balun's winding 1-5 hangs between this 10 nF and the filter rows' first capacitors, and the band
    # switch wants its RF ports at 0 V dc: 10 k from pin 5 holds BANK_x_IN too, through the winding (0.02 dB at 50 ohm)
    J(xff + 58.42, yu)
    W((xff + 58.42, yu), (xff + 68.58, yu))
    down("R 10k", xff + 68.58, yu, ref="R%d68" % h, text="right", fsize=1.27)
    gnd(*bal.pin("2"))
    gnd(*bal.pin("4"))
    sig_at = bal.pin("1")
    assert abs(sig_at[1] - y) < 0.01, (sig_at, y)
    U.sig(sig_at[0] + 2, sig_at[1] - 16, LV.txt("BALUN_OUT"), cols=26)
    # --- the filter, the stubs, the detector tap ---------------------------------------------------------------------
    x0, y0 = bal.pin("1")
    # --- the filter bank (the band sheet): out to it from the balun, back from it into the stubs ---------------------
    W((x0, y), (x0 + 10.16, y))
    hier(S, x0 + 10.16, y, "BANK_%s_IN" % ch, "output", 0)
    xb = x0 + 45.72
    hier(S, xb, y, "BANK_%s_OUT" % ch, "input", 180)
    U.S.text(x0 + 2.0, y - 12.0, "FILTER BANK (the band sheet): rows A 10-350, B 200-1100, C 650-1875 and D 200-1500 MHz "
             "(C with the GNSS stops; D LTCC-only, chain D-7), between two PE42540 switches", size=1.27, bold=True)
    # --- the printed stubs (every band), the detector tap -----------------------------------------------------------
    items = [("W", 2.54)] + LV.stub_items(base)
    xe, ye = chain(xb, y, items, pitch=12.7)
    # detector tap (rev B): 220 ohm down from the line to node T (49.9 ohm to ground there), 10 nF into the ADL5904
    # (sim/consigned_parts/README.md change 5: its range starts at -30 dBm; 470 ohm would have given -24 dBm at the
    # LTC5582's 40 MHz and no specification below; 220 ohm gives about -18 dBm, 0.36 dB more path loss)
    xt = xe + 10.16
    W((xe, y), (xt, y))
    J(xt, y)
    U.S.label(xt + 2.54, y, "POSTF_%s" % ch, size=0.8)   # the post-filter line: the monitor's and the OUT TP's taps
    ty = y + 45.72
    r, rb = down("R 220 TF", xt, y, net=None, text="right", drop=G)
    W(rb, (xt, ty))
    J(xt, ty)
    W((xt, ty), (xt - 7.62, ty))
    down("R 49.9 TF", xt - 7.62, ty, text="left")
    a, b = series("C 10nF C0G", xt + 7.62, ty)
    W((xt, ty), a)
    h_ = base // 100
    det = U.part("ADL5904", "U%d03" % h_, b[0] + 30.48, ty + 10.16)
    label(b[0], ty, "DETIN_%s" % ch, justify="left bottom")
    dn = lambda s_: "%s_%s" % (s_, ch)
    for pin, net in (("1", "DETIN_%s" % ch), ("2", "NC"), ("6", "NC"), ("8", "NC"), ("3", "NC"), ("12", "NC"),
                     ("13", "NC"), ("4", dn("DET_DECL")), ("9", dn("DET_CRMS")), ("5", "+3V3_RF"), ("15", "GND"),
                     ("16", dn("DET_VINM")), ("11", "GND"), ("EP", "GND")):
        pin_to(det, pin, net, length=20.32 if pin == "16" else 5.08)
    pin_to(det, "7", "+3V3_RF", length=12.7)          # VPOS's second pin and ENBL: their flags clear of pin 5's
    pin_to(det, "14", "+3V3_RF", length=20.32)
    ox, oy = det.pin("10")
    pin_to(det, "10", "DET_%s" % ch, shape="output")
    xd, yd = xt - 25.4, ty + 81.28                   # the detector's own parts, in a row below it
    U.series_net("R 4.02", "R%d93" % h_, xd, yd, dn("DET_DECL"), dn("DET_DECLR"))
    U.series_net("C 100nF", "C%d97" % h_, xd + 30.48, yd, dn("DET_DECLR"), "GND")
    U.series_net("C 100nF", "C%d92" % h_, xd + 60.96, yd, dn("DET_DECL"), dn("DET_CRMS"))
    U.series_net("R 10k", "R%d94" % h_, xd + 91.44, yd, "+3V3_RF", dn("DET_VINM"))
    U.series_net("C 100pF", U.nref("C"), xd + 106.68, yd, "+3V3_RF", "GND")
    U.series_net("C 100nF", U.nref("C"), xd + 121.92, yd, "+3V3_RF", "GND")
    note(xt - 36, ty - 95, "Level monitor (rev B): 220 ohm from the line into 49.9 ohm || the ADL5904's input (DC to 6 GHz, "
         "specified from 10 MHz; RMS out 36.5 mV/dB, intercept -35 dBm, -30 to +15 dBm: 0.19-1.83 V into the pMCU's ADC as "
         "DET_%s).  DECL through 4.02 ohm and 100 nF (its data sheet); CRMS 100 nF from DECL (a few ms of averaging: the "
         "pattern's noise-like crest is averaged).  The envelope comparator is unused: VIN- held at +3V3_RF through 10 k, "
         "RST low, Q and Q-bar open, VCAL open." % ch, cols=52)
    # --- the attenuator ---------------------------------------------------------------------------------------------
    dsa = U.part_at_pin("PE43711", "U%d04" % (base // 100), "5", xt + 66.04, y)
    W((xt, y), dsa.pin("5"))
    for pin, net in (("17", "SPI_SCK"), ("18", "SPI_MOSI"), ("16", "ATT%s_LE" % ch)):
        px, py = dsa.pin(pin)
        W((px, py), (px - 10.16, py))
        hier(S, px - 10.16, py, net, "input", 180)
    U.gnd_bar([dsa.pin(p) for p in ("1", "24", "23", "22", "21", "20", "19")], side=-1, dx=2.54)
    U.decouple(*dsa.pin("2"), ["C 100nF"], [U.nref("C")], "+3V3_RF", side=-1)
    flag("+3V3_RF", *dsa.pin("3"))
    U.gnd_bar([dsa.pin(p) for p in ("4", "6", "7", "8", "9", "10", "11", "12", "13", "15", "EP")], side=+1, dx=2.54)
    # --- the optional amplifier (Jason's "possibly amplification", for far-field flights): a 0 ohm on the line, the
    # amplifier's parts drawn above it, all DNP.  Its supply is +3V3_RF through the choke: the PGA-103+ is
    # characterised at VD = 3 V (15.8 dB at 1 GHz, P1dB +18.7 dBm) and at 5 V; the pod's 5 V is the SYZYGY rail's
    # +-10 %, outside the 5 V column's 4.8-5.2 V (the pin audit failed that when fitted)
    xa, ya = dsa.pin("14")
    xb = xa + 48.26
    a, b = series("R 0", (xa + xb) / 2, y, above=False)
    W((xa, ya), a)
    W(b, (xb, y))
    amp = U.part_at_pin("PGA-103", "U%d05" % (base // 100), "1", xa + 11.43, y - 17.78, dnp=True)
    ia, oa = amp.pin("1"), amp.pin("3")
    a2, b2 = series("C 1nF C0G", xa + 6.35, ia[1], dnp=True)
    W((xa + G, y), a2)
    W(b2, ia)
    xo = oa[0] + 2.54
    W(oa, (xo, oa[1]))
    J(xo, oa[1])
    up("L100N", xo, oa[1], "+3V3_RF", text="right", dnp=True)
    a3, b3 = series("C 1nF C0G", xo + 10.16, oa[1], above=False, dnp=True)
    W((xo, oa[1]), a3)
    W(b3, (xb - G, oa[1]), (xb - G, y))
    J(xa + G, y)
    J(xb - G, y)
    gnd(*amp.pin("2"))
    note((xa + xb) / 2 - 10, y - 40, "Optional output amplifier (PGA-103+, 16 dB): DNP with its DC blocks and choke; the 0 ohm on the line "
         "carries the signal.  To fit it: remove the 0 ohm, fit the amplifier, both 1 nF and the choke (its supply is "
         "+3V3_RF: VD 3.3 V, about 65 mA).  For the high band only: the PGA-103+ is specified from 50 MHz, and its 100 nH "
         "choke and 1 nF blocks would short and block the low band; with it fitted, select the high band.", cols=40)
    # --- the 10 dB pad, ESD, SMA --------------------------------------------------------------------------------------
    # (output helper, 2026-11-26; S2c's 300-board output match, docs/SIMULATION_PLAN.md 5) the pad at E96 values,
    # 95.3 / 71.5 / 95.3 ohm: 10.07 dB with 54 dB of return loss (100 / 75 / 100: 10.07 dB, 34 dB).  The shunts thin
    # film (ARG02FTC95R3, 1 %, 25 ppm/C, the GNSS pads' part), the series arm thick film 1 % (FRC0402F71R5TS: the 0402
    # thin film had 18 in stock).  With the shunts' arms within 0.3 mm of the line, the DNP blocks' pads on it and the
    # 0.15 mm jack feed, the pod's worst of 300 boards goes from -11.2 to -18.4 dB (row C)
    xe = chain(xb, y, [("P", "R 95.3 TF", None), ("S", "R 71.5", None), ("P", "R 95.3 TF", None), ("W", 5.08), ("P", "ESD", None), ("W", 5.08)], pitch=10.16)[0]
    j = U.part_at_pin("SMA", "J%d01" % (base // 100), "1", xe + 2.54, y, value="OUT %s" % ch)
    W((xe, y), j.pin("1"))
    gnd(*j.pin("2"))
    U.sig(xe - 30, y - 25, LV.txt("JACK"), cols=26)
    return ends


def ref_input(S, y):
    """REF IN on row y (OSCinP's row: the squarer's input and OUT1 share it): the SMA, ESD, a 6 dB pad (so a
    +16 dBm source still meets the LTC6957's 2 Vpp), 100 nF, the LTC6957-1 (rev B: 0.15 ps/C against the -2's 1.8;
    LVPECL out).  Returns the squarer."""
    # (2026-12-09, the consistency audit; docs/review/DECISIONS.md, Prompt 62 and "The audit's phase 2" in the pod repo:
    # one REF IN figure for both boards, +6 dBm, which the 125 MHz reference's REF_MON feed needs; rp18 carries it)
    j = U.part("SMA", "J101", 30.48, y, value="REF IN: 10-200 MHz, square, or sine +6 to +16 dBm", mirror="y",
               val_at=(12.7, y - 12.7), justify="left")
    gnd(*j.pin("2"))
    xs, ys = j.pin("1")
    xe = chain(xs, ys, [("W", 5.08), ("P", "ESD", None), ("W", 7.62), ("P", "R 150", None), ("S", "R 37.4", None), ("P", "R 37.4", None),
                        ("S", "C 100nF", None)], pitch=10.16)[0]
    # The pad is 150 / 37.4 / 37.4 ohm for the LTC6957's high-impedance (2 k) input: 150 || 74.8 = 50 ohm in, and -6 dB.
    # Until 2026-11-24 its output arm was 150 ohm, a 50 ohm pad's: into 2 k that gave 81 ohm in and no attenuation at all
    # (docs/gnss_timing/GPSDO_LESSONS.md section 2).
    # (netlist rp17, the coordinator on S6's study, sim/PATH_MODEL.md 11.17.9) no squarer: the flight GPSDO (an LBE-1421)
    # gives 3.3 V CMOS with fast edges, and the LTC6957-1 is in its last-time buy.  U101 stays drawn on its footprint,
    # not fitted (DNP), and the bypass links R180 / R181 are fitted
    sq = U.part_at_pin("LTC6957_1", "U101", "3", xe + 12.7, ys, dnp=True)
    W((xe, ys), sq.pin("3"))
    U.S.label(xe + 1.27, ys, "REF_SQIN", size=0.8)       # the squarer's input node: the REF detector's tap
    nx, ny = sq.pin("4")                 # IN-: the single-ended input's AC ground
    W((nx, ny), (nx - 5.08, ny))
    down("C 100nF", nx - 5.08, ny, text="left")
    U.S.label(nx - 4.6, ny, "REF_INM", size=0.8)         # named for the bypass link R181 (rp13)
    U.decouple(*sq.pin("2"), ["C 100nF", "C 1uF"], [U.nref("C"), U.nref("C")], "+3V3_RF", side=-1)
    # along the bottom: SD1 and GND to ground (OUT1 on), SD2 high (OUT2 off), FILTA and FILTB to the pMCU, 10 k up
    s1, g, s2 = sq.pin("12"), sq.pin("5"), sq.pin("7")
    W(s1, g)
    gnd(*g)
    W(s2, (s2[0], s2[1] + G), (s2[0] + 7.62, s2[1] + G))
    gnd(s2[0] + 7.62, s2[1] + G)                          # SD2 low: OUT2 on (REF_MON, the telemetry sheet)
    for pin, net, dx in (("8", "SQ2_P", 7.62), ("9", "SQ2_N", 5.08)):      # OUT2: down the right side, labels upright
        px, py = sq.pin(pin)
        yb = sq.pin("12")[1] + 2.54
        W((px, py), (px + dx, py), (px + dx, yb))
        U.S.label(px + dx, yb, net, rot=90, size=0.8, justify="left bottom")
    fa, fb = sq.pin("1"), sq.pin("6")
    ytee = fa[1] + 10.16
    xlab = fa[0] - 17.78
    for (px, py), net, side, yl in ((fa, "REF_FILTA", -1, fa[1] + 17.78), (fb, None, +1, None)):
        if net:                          # FILTA from the pMCU; FILTB strapped high by its 10 k (its pin went to BAND_B_V2)
            W((px, py), (px, yl), (xlab, yl))
            S.hlabel(xlab, yl, net, shape="input", rot=180)
            J(px, ytee)
        else:
            W((px, py), (px, ytee))
        a, b = series("R 10k", px + side * 8.89, ytee, above=False)
        near, far = (a, b) if side > 0 else (b, a)
        W((px, ytee), near)
        flag("+3V3_RF", *far)
    # (netlist rp13, 2026-12-01; strategy review A10) the LTC6957-1 is end of life (ADI PDN 23_0089) and JLCPCB's stock is
    # the last: two unfitted 0402 links carry the reference round it.  R180 joins IN+ (pin 3) to OUT1+ (pin 11), R181
    # joins IN- (pin 4, the 100 nF to ground) to OUT1- (pin 10).  With U101 off and both fitted, OSCinP is driven
    # through the two 100 nF and OSCinM is at AC ground through its own; with U101 on, a link fitted by mistake only
    # latches the squarer (no output is shorted to a rail)
    ox, oy = sq.pin("11")
    # (rp17) R180 and R181 fitted (U101 off); R182 carries the same node on to REF_MON (the telemetry sheet), which
    # OUT2 fed: into SQ2_N, the leg whose 100 nF reaches REF_MON_P, its 150 ohm pull-down unfitted (R1421) and REF_MON_P's
    # bias resistor 1 k (R1420), so the monitor does not load the reference
    for k, (ref, a_, b_) in enumerate((("R180", "REF_SQIN", "SQ_P"), ("R181", "REF_INM", "SQ_N"), ("R182", "SQ_P", "SQ2_N"))):
        U.series_net("R 0", ref, ox + 38.1, oy + 20.32 + 10.16 * k, a_, b_)
    note(ox + 22, oy + 54, "No squarer (rp17): U101 is not fitted and R180 and R181 (0 ohm) carry the reference round it.  "
         "It goes from the pad's 100 nF straight on to OSCinP's 100 nF, and OSCinM is at AC ground through its 100 nF and "
         "IN-'s.  The pad sees 49 ohm there (150 || 100 || the detector's 270), so OSCinP gets 0.33 x the source's 50 ohm "
         "voltage: 0.55 V p-p from a 3.3 V CMOS output through 50 ohm.  The LMX2572 takes 0.15-1.0 V p-p in its "
         "differential mode (R5 as now) and 0.3-3.6 V in its single-ended mode (IPBUF_TYPE = 1).  R182 takes the same node "
         "to REF_MON (AC-coupled, biased at 1.1 V through 1 k: the FPGA's counter).  To fit the LTC6957-1 again: remove "
         "R180, R181 and R182, fit R1421, and R1420 back to 49.9 ohm.", cols=46)
    note(xs, ys + 25, "REF IN takes the GPSDO's reference: 125 MHz in flight (the LBE-1421's 3.3 V CMOS square), 10 MHz "
         "or anything from 10 to 200 MHz in the lab, a square or a sine of +6 to +16 dBm into 50 ohm, through the 6 dB "
         "pad.  FILTA / FILTB, the squarer's input bandwidth, are idle while U101 is not fitted (rp17).", cols=46)
    return sq


def pll(S, sq, y):
    """The LMX2572: OSCin from the squarer, RFoutA (3.75 GHz) to the fanout, RFoutB (117.1875 MHz SYSREF) to the
    LVDS buffer, the loop filter of sim/pll_loop.py, the decoupling its data sheet asks for at each pin."""
    p = U.part("LMX2572", "U102", 250.0, y)
    # OSCin: 100 nF on each leg of OUT1; the P leg climbs a row, so the 100 ohm termination stands between the legs
    (o1x, o1y), (o2x, o2y) = sq.pin("11"), sq.pin("10")
    (ipx, ipy), (inx, iny) = p.pin("8"), p.pin("9")
    assert abs(o1y - ipy) < 0.01 and abs(o2y - iny) < 0.01, "squarer and PLL out of line"
    a1, b1 = series("C 100nF", o1x + 7.62, o1y, above=True)
    a2, b2 = series("C 100nF", o2x + 7.62, o2y, above=False)
    W((o1x, o1y), a1)
    W((o2x, o2y), a2)
    # the LTC6957-1's LVPECL outputs need their DC path: 150 ohm to ground on each leg, at the pins (its data sheet's
    # AC-coupled termination; docs/research/REVB_PARTS.md)
    for k, ((ox_, oy_), net) in enumerate((((o1x, o1y), "SQ_P"), ((o2x, o2y), "SQ_N"))):
        U.S.label(ox_ + 0.3, oy_, net, size=0.8)
        U.series_net("R 150", U.nref("R"), o1x + 2.54 + 12.7 * k, o1y + 30.48, net, "GND")
    xu, yu = b1[0] + G, o1y - 7.62 + (iny - o1y)
    xr, xd = xu + 7.62, ipx - 5.08
    W(b1, (xu, o1y), (xu, yu), (xd, yu), (xd, ipy), (ipx, ipy))
    W(b2, (inx, iny))
    vpart("R 100", U.nref("R"), xr, (yu + iny) / 2, text="right")
    J(xr, yu)
    J(xr, iny)
    # control (CE's pull-down and CSB's pull-up are drawn at the pMCU)
    for pin, net, shape in (("1", "PLL_CE", "input"), ("24", "PLL_CSB", "input"), ("16", "SPI_SCK", "input"), ("17", "SPI_MOSI", "input"),
                            ("20", "PLL_MUXOUT", "output"), ("5", "PLL_SYNC", "input"), ("28", "PLL_SYSREFREQ", "input")):
        px, py = p.pin(pin)
        W((px, py), (px - 17.78, py))
        S.hlabel(px - 17.78, py, net, shape=shape, rot=180)
    U.gnd_bar([p.pin("30"), p.pin("32")], side=-1, dx=G)          # RampClk, RampDir unused: ground
    # supplies along the top, each with the data sheet's capacitor
    for pin, cap in (("7", "C 100nF"), ("11", "C 100nF"), ("15", "C 1uF"), ("21", "C 100nF"), ("26", "C 1uF"), ("37", "C 1uF")):
        U.decouple(*p.pin(pin), [cap], [U.nref("C")], "+3V3_PLL", pitch=5.08)
    vx, vy = p.pin("10")                  # VregIN: 1 uF to ground (not a supply: no rail flag)
    W((vx, vy), (vx, vy - 7.62), (vx + 5.08, vy - 7.62))
    down("C 1uF", vx + 5.08, vy - 7.62, text="right", drop=0)
    # VCO bias and regulator pins along the bottom
    for pin, cap in (("3", "C 470nF"), ("27", "C 100nF"), ("29", "C 10uF"), ("33", "C 10uF"), ("36", "C 10uF"), ("38", "C 10nF")):
        bx, by = p.pin(pin)
        down(cap, bx, by, text="right", drop=G)
    gnd(*p.pin("EP"))
    U.gnd_bar([p.pin(n) for n in ("2", "4", "6", "13", "14", "25", "31", "34", "39", "40")], side=+1, dx=G)
    # the loop filter (sim/pll_loop.py): C3 at Vtune, R3 from Vtune up to CPout's row, C1 and R2 + C2 hanging from it
    ox = p.pin("12")[0]
    cpy, vty = p.pin("12")[1], p.pin("35")[1]
    xv = ox + 10.16
    W((ox, vty), (xv, vty))
    U.S.label(ox + 1.27, vty, "PLL_VTUNE", size=0.8)    # Vtune: 100 k to the telemetry sheet's follower
    J(xv, vty)
    down(LV.loop_key("C3"), xv, vty, text="right")
    a, b = series(LV.loop_key("R3"), xv + 7.62, vty, above=False)
    W((xv, vty), a)
    W(b, (b[0] + G, vty), (b[0] + G, cpy))
    J(b[0] + G, cpy)
    xc1, xr2 = ox + 30.48, ox + 40.64
    W((ox, cpy), (xr2, cpy))
    J(xc1, cpy)
    down(LV.loop_key("C1"), xc1, cpy, text="right")
    r2, r2b = down(LV.loop_key("R2"), xr2, cpy, net=None, text="right")
    down(LV.loop_key("C2"), r2b[0], r2b[1], text="right", drop=G)
    note(ox + 6, y + 32, LV.LOOP_NOTE, cols=40)
    return p


def fanout(S, p, ends_a, ends_b, y_ra, y_rb):
    """The ADCLK944: RFoutA (3.75 GHz) in through 100 pF, AC-coupled with VT tied to VREF (its data sheet,
    figure 20); Q0 to flip-flop A, Q2 to flip-flop B, Q1 and Q3 unused (open).  Each output's DC path
    is a 100 ohm pull-down at the driver (its figure 16, scaled to 2.5 V).  The runs to the flip-flops: channel
    A's on rows y_ra (N) and y_ra + 2.54 (P) below it, channel B's on y_rb (N) and y_rb + 2.54 (P) above it."""
    ox, ay = p.pin("23")
    fo = U.part_at_pin("ADCLK944", "U103", "1", ox + 127.0, ay)
    for opin, ipin, above in (("23", "1", True), ("22", "4", False)):
        (px, py), (ix, iy) = p.pin(opin), fo.pin(ipin)
        assert abs(py - iy) < 0.01
        a, b = series("C 100pF", ox + 76.2, py, above=above)
        W((px, py), a)
        W(b, (ix, iy))
    (vtx, vty), (vrx, vry) = fo.pin("2"), fo.pin("3")
    W((vtx, vty), (vtx - G, vty), (vrx - G, vry), (vrx, vry))
    J(vrx - G, vry)
    down("C 100nF", vrx - G, vry, text="left")
    for pin, side in (("8", -1), ("13", +1)):
        U.decouple(*fo.pin(pin), ["C 100pF", "C 100nF"], [U.nref("C"), U.nref("C")], "+2V5_CML", side=side)
    for n in ("5", "16", "EP"):
        gnd(*fo.pin(n))
    q0p, q0n, q1p, q1n, q2p, q2n = (fo.pin(n) for n in ("15", "14", "12", "11", "10", "9"))
    xo = q0p[0]
    xa_p, xa_n, xb_n, xb_p = xo + 7.62, xo + 10.16, xo + 12.7, xo + 15.24
    # channel A: up from the fanout, left below channel A, up into its capacitors
    (xPa, yPa), (xNa, yNa) = ends_a["P"], ends_a["N"]
    W(q0p, (xa_p, q0p[1]), (xa_p, y_ra + G), (xPa, y_ra + G), (xPa, yPa))
    W(q0n, (xa_n, q0n[1]), (xa_n, y_ra), (xNa, y_ra), (xNa, yNa))
    yt = ay - 27.94
    pulldown_h(xa_p, yt, -1)
    pulldown_h(xa_n, yt, +1)
    # channel B: down from the fanout, left above channel B, down into its capacitors
    (xPb, yPb), (xNb, yNb) = ends_b["P"], ends_b["N"]
    W(q2p, (xb_p, q2p[1]), (xb_p, y_rb + G), (xPb, y_rb + G), (xPb, yPb))
    W(q2n, (xb_n, q2n[1]), (xb_n, y_rb), (xNb, y_rb), (xNb, yNb))
    yb = fo.pin("16")[1] + 10.16
    pulldown_h(xb_n, yb, -1)
    pulldown_h(xb_p, yb, +1)
    # DroneChirp-ECP5 (docs/TELEMETRY.md item 10): Q1 feeds the second fan-out stage (the telemetry sheet), which clocks
    # all three samplers; Q3 is the monitor output (the 5 GHz detector, the CLK TP).  Each leg keeps its 100 ohm
    # pull-down at the driver.
    for (pp, pn), lane_ in ((("12", "11"), 0), (("7", "6"), 1)):
        for k, (pin, pol) in enumerate(((pp, "P"), (pn, "N"))):
            px, py = fo.pin(pin)
            net = ("CLK_FO2_%s", "CLK_MON_%s")[lane_] % pol
            W((px, py), (px + 20.32, py))
            label(px + 10.16, py, net, justify="left bottom")
            hier(S, px + 20.32, py, net, "output", 0)
            U.series_net("R 100", U.nref("R"), px + 45.72 + 15.24 * (2 * lane_ + k), py + 38.1, net, "GND")
    return fo


def refbuf(S, p):
    """The LMK1D1204: RFoutB (117.1875 MHz, SYSREF mode) AC-coupled into IN0, terminated 2 x 49.9 ohm to VAC_REF0;
    OUT0 to the GTP's REFCLK and OUT1 to the fabric's P2C_CLK (both AC-coupled; P2C_CLK's bias is at the
    connector), OUT2 and OUT3 terminated 100 ohm (its data sheet).  IN_SEL from the pMCU: left open the outputs
    are static (the SYZYGY rule: nothing out before VIO is good); driven low it selects IN0.  IN1 unused: 1 k to
    ground on each leg (its data sheet)."""
    (bpx, bpy), (bnx, bny) = p.pin("19"), p.pin("18")
    ox = bpx
    xN, xP = ox + 55.88, ox + 58.42
    buf = U.part_at_pin("LMK1D1204", "U104", "6", ox + 96.52, p.pin("23")[1] + 54.61)
    (ipx, ipy), (inx, iny), (vx, vy) = buf.pin("6"), buf.pin("7"), buf.pin("8")
    xt = ipx - 10.16
    # DroneChirp-ECP5: RFoutB (312.5 MHz, CHDIV 16) goes to the MC100EP196B delay chip (delay_chip() below) and the
    # chip's output comes back here, AC-coupled into IN0 as RFoutB was on the pod
    W((bpx, bpy), (bpx + 7.62, bpy))
    label(bpx + 7.62, bpy, "RFOUTB_P")
    W((bnx, bny), (bnx + 7.62, bny))
    label(bnx + 7.62, bny, "RFOUTB_N")
    label(xP, ipy, "DLY_OUT_P", justify="right bottom")
    label(xN, iny, "DLY_OUT_N", justify="right bottom")
    for (x0, yy), above in (((xP, ipy), True), ((xN, iny), True)):
        a, b = series("C 100nF", xt - 20.32, yy, above=above)
        W((x0, yy), a)
        W(b, (ipx if yy == ipy else inx, yy))
        J(xt, yy)
    t1, b1 = vpart("R 49.9", U.nref("R"), xt, vy - 3.81, text="right")
    W((xt, ipy), t1)
    t2, b2 = vpart("R 49.9", U.nref("R"), xt, iny - 3.81, text="right")
    W((xt, vy), t2)
    J(xt, vy)
    W((xt, vy), (vx, vy))
    a, b = series("C 100nF", xt - 7.62, vy, above=True)
    W(b, (xt, vy))
    gnd(*a)
    sx, sy = buf.pin("2")
    W((sx, sy), (sx - 17.78, sy))
    S.hlabel(sx - 17.78, sy, "REFBUF_SEL", shape="input", rot=180)
    for pin, dx in (("3", 12.7), ("4", G)):
        px, py = buf.pin(pin)
        W((px, py), (px - dx, py))
        down("R 1k", px - dx, py, text="left", drop=0 if pin == "3" else G)
    U.decouple(*buf.pin("5"), ["C 100nF", "C 1uF"], [U.nref("C"), U.nref("C")], "+3V3_RF", side=-1)
    gnd(*buf.pin("1"))
    gnd(*buf.pin("EP"))
    for k, (pp, pn), dx in (("REFCLK", ("9", "10"), 7.62), ("P2C_CLK", ("11", "12"), 17.78)):
        for pin, pol in ((pp, "P"), (pn, "N")):
            qx, qy = buf.pin(pin)
            a, b = series("C 100nF", qx + dx, qy, above=(pol == "P"))
            W((qx, qy), a)
            W(b, (qx + 25.4, qy))
            S.hlabel(qx + 25.4, qy, "%s_%s" % (k, pol), shape="output", rot=0)
    # OUT2: terminated, and an MMCX test point on its + leg through 470 ohm and 100 nF (a DC block: a scope's 50 ohm to ground
    # would load the LVDS driver's 1.2 V common mode); OUT3: DCU1's REFCLK, AC-coupled (the FPGA terminates it)
    U.across(buf.pin("13"), buf.pin("14"), buf.pin("13")[0] + 20.32, "R 100")
    qx, qy = buf.pin("13")
    label(qx, qy, "REFBUF_OUT2_P", size=0.8)            # at the pin; the tap is drawn in delay_chip()
    for pin, pol in (("15", "P"), ("16", "N")):
        qx, qy = buf.pin(pin)
        a, b = series("C 100nF", qx + 40.64, qy, above=(pol == "P"))
        W((qx, qy), a)
        W(b, (qx + 55.88, qy))
        S.hlabel(qx + 55.88, qy, "REFCLK1_%s" % pol, shape="output", rot=0)
    return buf


def delay_chip(S):
    """The MC100EP196B (coordinator's clock plan, PLAN.md 3.1): RFoutB in, AC-coupled and terminated 2 x 49.9 ohm to its
    VBB; its LVPECL output pulled down 150 ohm a leg and sent on to the LMK1D1204's IN0 (refbuf()).
    DroneChirp-ECP5 (2026-11-25, the coordinator: the word no longer crosses the cold slot's bridges): a TCA6416A beside
    it (U107, 0x20 on the FPGA-pMCU bus PMCU_SDA/SCL, which already crosses) drives its 10-bit word D0-D9 directly
    (LVCMOS mode, VCF and VEF open: VIH 2.0 V, VIL 0.8 V, Table 9; the expander's P ports on +3V3_DLY, the chip's own
    supply, its I2C side on +3V3) and LEN, SETMIN, SETMAX (ECL inputs) through 1 k with 2.2 k to ground: 0 / 3.3 V ->
    0 / 2.27 V (VIH 2.075-2.42 V; 0 V is the LOW the internal 75 k pull-down gives an open pin, Table 4 note 3).  At
    power-up the expander's ports are inputs: every D pin and LEN/SETMIN/SETMAX then read LOW (the chip's 75 k
    pull-downs; the 2.2 k), so the delay comes up transparent at D = 0, the minimum (Table 7), until the gateware
    writes it.  FTUNE at mid-supply (10 k / 10 k), or a spare expander port's level through a DNP 4.7 k.
    Its own TPS7A9401 makes +3V3_DLY from +5V (its 140-175 mA, Table 9's IEE, kept off the pod's +3V3_RF)."""
    from sch_gnss import Grid, two
    x0, y0 = 880.0, 60.96
    title(x0 - 10, y0 - 18, "Delay: MC100EP196B programmable delay (10 ps steps) between RFoutB and the reference buffer", size=2.0)
    d = U.part("MC100EP196B", "U105", x0 + 70, y0 + 45)
    g = Grid(x0, y0 + 90, 6)
    by = {"IN": "DLY_IN_P", "IN_N": "DLY_IN_N", "VBB": "DLY_VBB", "VEF": "NC", "VCF": "NC", "D10": "GND", "EN": "GND",
          "LEN": "DLY_LEN_E", "SETMIN": "DLY_SETMIN_E", "SETMAX": "DLY_SETMAX_E", "CASCADE": "NC", "CASCADE_N": "NC",
          "FTUNE": "DLY_FTUNE_A", "Q": "DLY_OUT_N", "Q_N": "DLY_OUT_P", "VCC": "+3V3_DLY", "VEE": "GND", "EP": "GND"}
    # (layout agent 7's swap helper, 2026-11-26, rp8: the twist check; U105 is on the bottom, mirrored) both its pairs
    # P/N-swapped, so each runs straight: RFoutB's legs cross at C150/C151's exits (RFOUTB_P into IN-bar), and Q-bar
    # drives DLY_OUT_P (C130, U104's IN0_P), each 150 ohm pull-down staying at its own pin (R152 at Q, R153 at Q-bar).
    # The two inversions cancel: U104 sees RFoutB's own polarity
    for k in range(10):
        by["D%d" % k] = "DLY_D%d" % k
    U.pins_to_bars(d, "MC100EP196B", by)
    # the expander (U107) driving the word, beside the chip
    x_e, y_e = x0 + 170, y0 + 45
    e = U.part("TCA6416A", "U107", x_e, y_e, value="TCA6416A")
    eby = {"P0%d" % k: "DLY_D%d" % k for k in range(8)}
    eby.update({"P10": "DLY_D8", "P11": "DLY_D9", "P12": "DLY_LEN", "P13": "DLY_SETMIN", "P14": "DLY_SETMAX",
                "P15": "DLY_FTUNE", "P16": "MON_SEL", "P17": "NC", "GND": "GND", "EP": "GND", "ADDR": "GND",
                "SCL": "PMCU_SCL", "SDA": "PMCU_SDA", "VCCP": "+3V3_DLY", "VCCI": "+3V3", "INT": "NC",
                "RESET": "DLY_EXP_RST_N"})
    # (2026-11-27, the coordinator's item 4, M1) P16 drives the monitor switch's V1 (MON_SEL, the telemetry sheet's
    # PE42540 U1402; its 10 k down holds channel A while the port is an input), so MON_SEL no longer crosses the slot
    U.pins_to_bars(e, "TCA6416A", eby)
    two(g, "C 100nF", "C150", "RFOUTB_P", "DLY_IN_N")         # (swap helper, rp8) crossed at the blocks' exits
    two(g, "C 100nF", "C151", "RFOUTB_N", "DLY_IN_P")
    two(g, "R 49.9", "R150", "DLY_IN_P", "DLY_VBB")
    two(g, "R 49.9", "R151", "DLY_IN_N", "DLY_VBB")
    two(g, "C 10nF", "C152", "DLY_VBB", "+3V3_DLY")
    two(g, "R 150", "R152", "DLY_OUT_N", "GND")                # (rp8) Q's pull-down: Q now drives DLY_OUT_N
    two(g, "R 150", "R153", "DLY_OUT_P", "GND")
    g.row()
    note(x0, y0 + 20, "U105 (on the bottom) is wired with both pairs P/N-swapped so each runs straight: RFOUTB_P enters "
         "IN-bar (C150 to DLY_IN_N) and Q-bar drives DLY_OUT_P into U104's IN0_P.  The two inversions cancel; the "
         "reference keeps RFoutB's polarity.", cols=40)
    two(g, "C 100nF", "C163", "+3V3_DLY", "GND")              # the expander's VCCP
    two(g, "C 100nF", "C164", "+3V3", "GND")                  # its VCCI
    two(g, "R 10k", "R154", "DLY_EXP_RST_N", "+3V3")          # RESET held high (VCCI's side)
    g.row()
    for k, sig in enumerate(("LEN", "SETMIN", "SETMAX")):
        two(g, "R 1k", "R%d" % (164 + 3 * k), "DLY_" + sig, "DLY_%s_E" % sig)
        two(g, "R 2.2k", "R%d" % (166 + 3 * k), "DLY_%s_E" % sig, "GND")
    two(g, "R 10k", "R173", "DLY_FTUNE_A", "+3V3_DLY")
    two(g, "R 10k", "R174", "DLY_FTUNE_A", "GND")
    two(g, "C 100nF", "C153", "DLY_FTUNE_A", "GND")
    two(g, "R 4.7k", "R175", "DLY_FTUNE", "DLY_FTUNE_A", dnp=True)
    g.row()
    for k, c in enumerate(["C 10uF", "C 100nF", "C 100nF", "C 100nF", "C 100nF"]):
        two(g, c, "C%d" % (154 + k), "+3V3_DLY", "GND")
    g.row()
    # its regulator: a TPS7A9401 as the pod's three (+5V in, EN_UV tied to IN, 10 k / 1 k on FB_PG, 22 k on NR/SS: 3.30 V)
    g.row()
    r = U.part("TPS7A94", "U106", x0 + 60, g.bottom() + 25)
    g.k += 2 * g.cols                      # two rows for the regulator, drawn by hand above
    U.pins_to(r, "TPS7A94", {"IN": "+5V", "EN_UV": "+5V", "PG": "NC", "FB_PG": "DLY_LDO_FB", "GND": "GND",
                              "NR/SS": "DLY_LDO_NR", "SNS": "ISNS_DLY", "OUT": "ISNS_DLY", "Thermal_pad": "GND"})
    two(g, "C 10uF", "C159", "+5V", "GND")
    two(g, "C 10uF", "C160", "ISNS_DLY", "GND")
    two(g, "R 10k", "R176", "ISNS_DLY", "DLY_LDO_FB")
    two(g, "R 1k", "R177", "DLY_LDO_FB", "GND")
    two(g, "R 22k TF", "R178", "DLY_LDO_NR", "GND")
    two(g, "C 4.7uF", "C161", "DLY_LDO_NR", "GND")
    two(g, "R 0.05 SNS", "R179", "ISNS_DLY", "+3V3_DLY")
    x, y = g.at()
    U.pwr_flag(x, y - 5.08)
    W((x, y - 5.08), (x, y))
    U.flag("+3V3_DLY", x, y)
    g.row()
    # the LMK1D1204's OUT2 test point (the GT refclk; docs/TELEMETRY.md item 9): an MMCX on its + leg through 470 ohm and
    # 100 nF (the DC block keeps a scope's 50 ohm off the LVDS driver's 1.2 V common mode)
    two(g, "R 470", U.nref("R"), "REFBUF_OUT2_P", "REFBUF_TPR")
    two(g, "C 100nF", "C162", "REFBUF_TPR", "REFBUF_TP")
    x, y = g.at()
    jt = U.part("MMCX", "J106", x, y, value="REFCLK TP")
    U.pin_to(jt, "1", "REFBUF_TP")
    U.pin_to(jt, "2", "GND")
    g.row()
    for net, shape in [("PMCU_SCL", "input"), ("PMCU_SDA", "bidirectional"), ("MON_SEL", "output"),
                                                                     ("ISNS_DLY", "output"), ("DLY_FTUNE_A", "output"),
                                                                     ("SQ2_P", "output"), ("SQ2_N", "output"),
                                                                     ("REF_SQIN", "output"), ("PLL_VTUNE", "output"),
                                                                     ("SQ_P", "output"), ("FFQ_A", "output"),
                                                                     ("FFQ_B", "output"), ("POSTF_A", "output"),
                                                                     ("POSTF_B", "output")]:
        x, y = g.at()
        W((x - 10.16, y), (x + 5.08, y))
        label(x - 10.16, y, net)
        S.hlabel(x + 5.08, y, net, shape=shape, rot=0)
    g.row()
    note(x0, g.bottom() + 2, "MC100EP196B (onsemi, QFN-32; datasheets/onsemi/mc100ep196b-d.txt): about 2.4 ns fixed plus "
         "D x 10 ps (to 10.23 ns); the gateware sweeps D against the loopback tap to put the SerDes' data in the "
         "flip-flops' eye, then raises LEN to hold it.  Its drift moves only where the data sits in the 200 ps eye: the "
         "output's timing is the flip-flops' clock, RFoutA.  1 k in each D line: the FPGA may drive before +3V3_DLY is up "
         "(the gateware holds them low until the pMCU reports the PLL locked).  An unconfigured FPGA leaves LEN, SETMIN "
         "and SETMAX at 1.98 V, between the ECL levels: harmless while TX_EN is low.  +3V3_DLY's 50 mohm shunt is read by "
         "the power sheet's INA3221 (0x43, channel 3).", cols=90)


def pulls(x0, y0):
    """100 k to ground on four lines from the pMCU that had no defined state with the pMCU blank, in reset or absent (the pod's RC3 has them; here
    since 2026-12-24, a reviewer's finding): SPI_SCK and SPI_MOSI (the PLL and both attenuators), PLL_SYNC and PLL_SYSREFREQ (the PLL)."""
    title(x0 - 12.7, y0 - 15.24, "Pulls: the pMCU's PLL and SPI lines held low before it runs", size=1.6)
    for k, (net, ref) in enumerate((("SPI_SCK", "R145"), ("SPI_MOSI", "R146"), ("PLL_SYNC", "R147"), ("PLL_SYSREFREQ", "R148"))):
        x = x0 + 35.56 * k
        W((x, y0), (x + 5.08, y0))
        hier(U.S, x, y0, net, "input", 180)
        down("R 100k", x + 5.08, y0, ref=ref, text="right", fsize=1.27)


def build(S):
    U.begin(S, ref_base=100)
    title(20, 18, "Signal: the GPSDO-locked clock, the retiming flip-flops and the two output chains", size=3.0)
    ends_a = channel(S, "A", Y_A, 200)
    ends_b = channel(S, "B", Y_B, 300)
    U.block(100)
    sq = ref_input(S, Y_CLK - 22.86)
    p = pll(S, sq, Y_CLK)
    fanout(S, p, ends_a, ends_b, 220.98, Y_B - 50.8)
    refbuf(S, p)
    pulls(660.4, 566.42)
    delay_chip(S)
