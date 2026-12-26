"""Storage and links (docs/TELEMETRY.md items 11-13, PLAN.md section 10; references 15xx): there is no companion
computer on the drone, so the board records the GNSS baseband itself and talks to the flight controller.

    item 11  the recorder's storage (docs/research/STORAGE_AND_F9P_LINK.md, Prompt 43): a microSD in a hinged-lid socket
             (Hirose DM3CS-SF; native 4-bit SD at 50 MHz, its own power switch, card detect, ESD); and the place for a
             128 GB eMMC, not fitted (EMMC_DNP below; 8 data bits routed, 4 used at first; HS52 at 3.3 V)
    item 12  each ZED-F9P's Qwiic I2C port (its UART1 is the Cube's, its UART2 the RTK cross-link): a JST-GH 6 and a
             TCA4307 hot-swap buffer per F9P, two I2C buses to the FPGA, and both TIMEPULSEs
    item 13  the Cube Orange's TELEM port: a Pixhawk-standard 6-pin JST-GH (1 5V, 2 TX, 3 RX, 4 CTS, 5 RTS, 6 GND, named
             from the autopilot's side; a 1:1 cable), 3.3 V UART with flow control, buffered both ways

ECP5-2ADC-2DAC rev A's microSD did not answer for five weeks (its bringup/BRINGUP_LOG 7.x).  Its circuit was good: the
bring-up gateware drove DAT0-DAT2 to 0 (yosys ties an input-only bit of an inout port to a constant), found and mended on
2026-12-24.  What this sheet changed while the cause was unknown stays, for its own sake: the socket is on the top at the
edge, slot outward; card detect (SD_CD_N) tells "no card" from "no answer"; the shell is on ground; every line has its
series resistor, and SD_VDD a test pad; the card has a supply switch of its own (SD_PWR_EN) that can reset it.

The drawing (docs/SCHEMATIC_STYLE.md; redrawn 2026-12-01 after the heat sheet): four blocks, each with the FPGA's
labels at its left and the outside world (socket, chip, connector) at its right, as on the Ethernet sheet.  Pins fan
out to rows far enough apart for a part to hang below, or stand above, its line.
  * microSD: the socket's pins fan out up (DAT2, DAT3, CMD) and down (CLK, VSS, DAT0, DAT1, DET) from VDD, whose row
    runs straight left to the TPS22918 between them.  Series resistors, the 47 k pulls to SD_VDD and the ESD on each
    line.  SD_VDD is one wire: a spine beside the pulls that crosses DAT3, CMD, CLK and DAT0 (the pulls sit on lines
    on both sides of the socket's VDD pin).
  * eMMC: the eleven used signal balls fan out downward (CLK straight), each pulled up to +3V3 at the eMMC (CLK not),
    22/33 ohm at the FPGA; VCC x4 and VCCQ x5 each on a bar with its own 4.7 uF and 100 nF.
  * The ZED-F9Ps' I2C: two identical tiles, A above B (A's connector is the GNSS sheet's J901: its lines are labels
    here; B's J902 and its TIMEPULSE buffer are drawn).  The TCA4307's EN takes the cable's 3.3 V round the FPGA side's
    labels; READY goes under the TCA4307 to its label.  The DNP 4.7 k on SCL_J crosses SDA_J to reach the cable's
    3.3 V (the connector has 3V3, SDA, SCL in that order).  J902's pin 4 ground is drawn sideways: pin 5 is 2.54 under it.
  * TELEM: the Cube's TX and RTS (pins 2, 5) go round the outside of the transmit buffer to the receive buffer, its RX
    and CTS (3, 4) come straight from the transmit buffer, so the transmit buffer's two labels sit inside the block.
Nothing on the sheet is joined by a net name.
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import sch_util as U
from sch_util import part, gnd, flag, W, J, note, title, down, up, hier, vpart

LBL = {}                                   # net -> (x, y, shape, rot): every hierarchical label, drawn last in the old order


def rs(key, ref, xc, y, pin1="left", above=True, off=0.0, **kw):
    """A two-pin part lying on the row y with its pin 1 on the side asked for, its name and value stacked above it (or
    below).  Returns (left end, right end)."""
    ra, va = ((xc, y - 5.08 - off), (xc, y - 3.81 - off)) if above else ((xc, y + 3.81 + off), (xc, y + 5.08 + off))
    pl = part(key, ref, xc, y, rot=90 if pin1 == "left" else 270, ref_at=ra, val_at=va, fsize=1.27,
              justify="center", **kw)
    a, b = sorted(U._pins(pl), key=lambda q: q[0])
    return a, b


def pin_of(pl, key, name):
    return pl.pin(U.pin_named(key, name))


def stand(key, ref, x, y, **kw):
    """A two-pin part standing on the node (x, y) with its pin 1 on the node and pin 2 on top (rot 180).  Returns the
    top pin."""
    t, b = vpart(key, ref, x, y - U.G - 3.81, rot=180, fsize=1.27, **kw)
    W(b, (x, y))
    return t


def hang(key, ref, x, y, **kw):
    """A two-pin part hanging from (x, y), pin 1 on top, nothing at its foot.  Returns the bottom pin."""
    t, b = vpart(key, ref, x, y + U.G + 3.81, fsize=1.27, **kw)
    W((x, y), t)
    return b


# ---------------------------------------------------------------------------------------------------------- microSD
XS, YS = 175.26, 120.65                    # the socket (its VDD pin's row runs left to the switch)


def microsd():
    j = part("MICROSD", "J1501", XS, YS, value="microSD", ref_at=(XS - 17.78, YS - 22.86), val_at=(XS - 17.78, YS - 21.59))
    xsl = XS - 22.86
    rows = {"DAT2": YS - 58.42, "DAT3/CD": YS - 40.64, "CMD": YS - 22.86, "CLK": YS + 17.78, "VSS": YS + 25.4,
            "DAT0": YS + 35.56, "DAT1": YS + 60.96, "DET": YS + 78.74}
    cols = {"DAT2": xsl - 2.54, "DAT3/CD": xsl - 5.08, "CMD": xsl - 7.62,            # up: the upper the nearer
            "DET": xsl - 2.54, "DAT1": xsl - 5.08, "DAT0": xsl - 7.62, "VSS": xsl - 10.16, "CLK": xsl - 12.7}
    for nm in rows:
        px, py = pin_of(j, "MICROSD", nm)
        W((px, py), (cols[nm], py), (cols[nm], rows[nm]))
    gnd(cols["VSS"], rows["VSS"])
    sx, sy = j.pin("SH")
    W((sx, sy), (sx + 2.54, sy))
    gnd(sx + 2.54, sy)
    x_e, x_p, x_sp, x_r, x_l = XS - 50.8, XS - 63.5, XS - 71.12, XS - 99.06, XS - 134.62
    spine = []
    for nm, net, ref, key, pref, eref in (("DAT2", "SD_D2", "R1507", "R 22", "R1512", "D1505"),
                                          ("DAT3/CD", "SD_D3", "R1508", "R 22", "R1513", "D1506"),
                                          ("CMD", "SD_CMD", "R1504", "R 22", "R1509", "D1502"),
                                          ("CLK", "SD_CLK", "R1503", "R 33", None, "D1501"),
                                          ("DAT0", "SD_D0", "R1505", "R 22", "R1510", "D1503"),
                                          ("DAT1", "SD_D1", "R1506", "R 22", "R1511", "D1504")):
        y, xc = rows[nm], cols[nm]
        a, b = rs(key, ref, x_r, y, pin1="left")
        W(a, (x_l, y))
        U.line(y, [b[0], x_p, x_e, xc])
        LBL[net] = (x_l, y, "input" if net == "SD_CLK" else "bidirectional", 180)
        J(x_e, y)
        down("ESD", x_e, y, ref=eref, fsize=1.27)
        if pref:
            J(x_p, y)
            if nm == "DAT1":                                   # its pull stands above it: SD_VDD ends there
                t = stand("R 47k", pref, x_p, y)
            else:
                t = hang("R 47k", pref, x_p, y)
            W(t, (x_sp, t[1]))
            spine.append(t[1])
        U.name(b[0] + 1.27, y, net + "_J")
    # the socket's VDD pin, straight left to the switch: SD_VDD
    vx, vy = pin_of(j, "MICROSD", "VDD")
    xo = x_sp - 7.62                                           # the TPS22918's VOUT
    tps = U.part_at_pin("TPS22918", "U1501", "6", xo, vy, ref_at=(xo - 17.78, vy - 8.89), val_at=(xo - 17.78, vy - 7.62))
    W((vx, vy), (xo, vy))
    spine.append(vy)
    U.vline(x_sp, spine)
    for y in sorted(spine)[1:-1]:
        J(x_sp, y)
    qx, qy = tps.pin("5")
    W((qx, qy), (qx + 2.54, qy), (qx + 2.54, vy))
    J(qx + 2.54, vy)
    U.S.nc(*tps.pin("4"))
    gnd(*tps.pin("2"))
    for x, ref, key in ((XS - 57.15, "C1502", "C 10uF"), (XS - 44.45, "C1503", "C 100nF")):
        J(x, vy)
        down(key, x, vy, ref=ref, fsize=1.27)
    xtp = XS - 38.1
    J(xtp, vy)
    part("TP", "TP1501", xtp, vy, value="SD_VDD", ref_at=(xtp - 1.9, vy - 5.08), val_at=(xtp - 1.9, vy - 3.81),
         justify="right")
    U.name(x_sp + 1.27, vy, "SD_VDD")
    # VIN: +3V3 with 1 uF; ON: SD_PWR_EN from the FPGA, 100 k down (off until the gateware asks)
    ix, iy = tps.pin("1")
    W((ix, iy), (ix - 5.08, iy), (ix - 5.08, iy - 12.7))
    flag("+3V3", ix - 5.08, iy - 12.7)
    J(ix - 5.08, iy - 10.16)
    W((ix - 5.08, iy - 10.16), (ix - 15.24, iy - 10.16))
    down("C 1uF", ix - 15.24, iy - 10.16, ref="C1501", text="left", drop=0, fsize=1.27)
    ox, oy = tps.pin("3")
    W((ox, oy), (x_l, oy))
    J(ox - 22.86, oy)
    down("R 100k", ox - 22.86, oy, ref="R1501", fsize=1.27)
    LBL["SD_PWR_EN"] = (x_l, oy, "input", 180)
    # DET: card detect, 10 k up, low with a card in
    y = rows["DET"]
    W((cols["DET"], y), (x_l, y))
    J(x_p, y)
    up("R 10k", x_p, y, "+3V3", ref="R1502", fsize=1.27)
    LBL["SD_CD_N"] = (x_l, y, "output", 180)
    title(x_l - 10, YS - 76.2, "microSD (item 11): native 4-bit SD at 50 MHz, its own switched supply, card detect, ESD",
          size=1.6)
    note(25, YS + 95, "Hirose DM3CS-SF (datasheets/DM3CS-SF_C202111.pdf page 7): a hinged metal lid slides to LOCK over "
         "the card, so vibration cannot walk it out; its card-detect switch closes to the shell's ground with a card in.  "
         "On the top side, the lid free to open.  SD high-speed (50 MHz, 3.3 V): 33 ohm on CLK and 22 ohm on CMD and "
         "DAT0-3 at the FPGA (source termination; the lines short and matched within a few mm in the layout), 47 k "
         "pull-ups on CMD and DAT0-3 to SD_VDD (the card's own supply: no back-feed while it is off; the spec's "
         "10-100 k), ESD 0.05 pF at the socket on every line.", cols=64, size=1.27)
    note(25, YS + 135, "TPS22918 load switch: SD_VDD from +3V3, on by SD_PWR_EN (100 k down: off until the gateware asks), "
         "quick discharge on (QOD to VOUT), so the gateware can power-cycle a card.  SD_CD_N (10 k up) is low with a "
         "card in.  The shell to ground.", cols=64, size=1.27)


# ------------------------------------------------------------------------------------------------------------- eMMC
XM, YM = 533.4, 90.17                    # the eMMC (BGA-153; its used balls)
# (the owner, 2026-12-25) the $126 chip is left off the order and its footprint stays: a 128 GB microSD card took 12.5 MB/s, the fastest
# recording, for 2 h 45 min without an error (docs/TELEMETRY.md item 11).  Its resistors and capacitors stay fitted (cents), so that
# the chip alone has to be added.  False fits it again; then the board file's U1505 and the release are made anew.
EMMC_DNP = True


def emmc():
    u = part("EMMC128", "U1505", XM, YM, value="eMMC 128GB", dnp=EMMC_DNP, ref_at=(XM + 3.81, YM + 30.48), val_at=(XM + 3.81, YM + 31.75))
    xml = XM - 20.32
    # the lines: CLK straight, the rest fanned out downward (the lower a ball, the nearer the eMMC its line turns down),
    # 17.78 apart so each pull-up stands on its own line
    lines = [("CLK", "EMMC_CLK", "R1515", "R 33", None, "input"), ("CMD", "EMMC_CMD", "R1516", "R 22", ("R 10k", "R1526"), "bidirectional")]
    lines += [("DAT%d" % k, "EMMC_D%d" % k, "R%d" % (1517 + k), "R 22", ("R 47k", "R%d" % (1527 + k)), "bidirectional") for k in range(8)]
    lines += [("RSTN", "EMMC_RST_N", "R1525", "R 22", ("R 47k", "R1535"), "input")]
    y0 = pin_of(u, "EMMC128", "CLK")[1]
    x_pu, x_r, x_l = xml - 38.1, xml - 63.5, xml - 86.36
    n = len(lines) + 1                                         # DS turns down nearest the eMMC
    for k, (ball, net, ref, key, pu, shape) in enumerate(lines):
        px, py = pin_of(u, "EMMC128", ball)
        y = y0 + 17.78 * k
        if k:
            xc = xml - 2.54 * (n - k)
            W((px, py), (xc, py), (xc, y))
        else:
            xc = px
        a, b = rs(key, ref, x_r, y, pin1="left")
        W(a, (x_l, y))
        W(b, (xc, y))
        LBL[net] = (x_l, y, shape, 180)
        if pu:
            J(x_pu, y)
            up(pu[0], x_pu, y, "+3V3", ref=pu[1], fsize=1.27)
        U.name(b[0] + 1.27, y, net + "_J")
    # DS: HS400 only, 47 k down
    px, py = pin_of(u, "EMMC128", "DS")
    y = y0 + 17.78 * (len(lines) - 1) + 10.16
    xc, xd = xml - 2.54, xml - 12.7
    W((px, py), (xc, py), (xc, y), (xd, y))
    down("R 47k", xd, y, ref="R1514", text="left", drop=0, fsize=1.27)
    U.name(xd + 1.27, y, "EMMC_DS", size=1.0)
    # VDDI: 1 uF; the right side's VSS
    vx, vy = pin_of(u, "EMMC128", "VDDI")
    W((vx, vy), (vx + 10.16, vy))
    down("C 1uF", vx + 10.16, vy, ref="C1504", drop=0, fsize=1.27)
    U.name(vx + 0.5, vy, "EMMC_VDDI", size=1.0)
    gnd(*u.pin("P6"))
    U.gnd_row([u.pin(b) for b in ("J5", "A6", "C4", "E7", "G5", "H10", "K8", "N2", "N5", "P4")])
    # VCC x4 and VCCQ x5: each group on a bar, its own 4.7 uF and 100 nF, one +3V3 flag
    for balls, side, c47, c01 in ((("E6", "F5", "J10", "K9"), -1, "C1505", "C1506"),
                                  (("C6", "M4", "N4", "P3", "P5"), +1, "C1507", "C1508")):
        pts = [u.pin(b) for b in balls]
        yb = pts[0][1] - 10.16
        for p in pts:
            W(p, (p[0], yb))
        xs = sorted(p[0] for p in pts)
        x_in = xs[0] if side < 0 else xs[-1]
        x1, x2, xf = x_in + side * 10.16, x_in + side * 22.86, x_in + side * 27.94
        U.line(yb, xs + [x1, x2, xf])
        for x in xs[1:-1] + [x_in, x1, x2]:
            J(x, yb)
        down("C 100nF BGA", x1, yb, ref=c01, text="left" if side < 0 else "right", drop=0, fsize=1.27)
        down("C 4.7uF", x2, yb, ref=c47, text="left" if side < 0 else "right", drop=0, fsize=1.27)
        flag("+3V3", xf, yb)
    title(x_l - 12, YM - 50.8, "eMMC (item 11): NOT FITTED, its place only; 8 data bits routed, HS52 at 3.3 V (VCC = VCCQ = +3V3)", size=1.6)
    note(XM - 118, YM + 192, "U1505 is not fitted (the owner, 2026-12-25): the microSD card is the recorder's storage.  The resistors and "
         "capacitors here are, so that the chip can be added by hand.  Its part: Foresee FEMDRW128G-88A19 (128 GB, -40 to 85 C; JLCPCB C719928, from rp16) on the JEDEC 153-ball map "
         "(datasheets/txt/femdrw128g.txt Table 2; the Kingston EMMC128-IY29-5B111 and Samsung KLMDG4UCTB-B041 share it).  "
         "VCC and VCCQ both +3V3 (VCCQ's 2.7-3.6 V range: 52 MHz SDR/DDR), each with its own 4.7 uF and 100 nF (its note "
         "3); VDDi 1 uF; CMD 10 k and DAT0-7 47 k up (Table 11: 4.7-100 k and 10-100 k); RST_N 47 k up (the FPGA "
         "drives it); DS 47 k down (HS400 only).  33 ohm on CLK and 22 ohm on CMD, DAT and RST_N at the FPGA.  The used "
         "balls sit at 0.5 mm pitch: via-in-pad, filled and capped (the order notes).  One LiteSDCard core drives this or "
         "the microSD through the gateware's pin mux; 4-bit at first (26 MB/s at HS52), 8-bit (52 MB/s) with a PHY "
         "change.", cols=60, size=1.27)


# ------------------------------------------------------------------------------------------------- the ZED-F9Ps' I2C
def f9p(ab, xt, yt, cref, refs):
    """One ZED-F9P's Qwiic port: the TCA4307 at (xt, yt), the FPGA's side at the left (SDA, SCL with 2.2 k up; READY
    with 10 k up, under the TCA4307 to its label), the cable's side at the right (SDA_J, SCL_J with ESD and the DNP
    4.7 k to the cable's 3.3 V); EN from the cable's 3.3 V through 10 k over 100 k, round the left of the labels.
    F9P A's cable side ends in labels (its connector is the GNSS sheet's J901); B's J902 is drawn, and its
    TIMEPULSE buffer."""
    n = lambda s_: "F9P%s_%s" % (ab, s_)
    r_en, r_end, r_rdy, r_sda, r_scl, r_sdaj, r_sclj, d_sda, d_scl = refs
    t = part("TCA4307", "U1506" if ab == "A" else "U1507", xt, yt, ref_at=(xt + 2.54, yt + 15.24), val_at=(xt + 2.54, yt + 16.51))
    U.decouple(*t.pin("8"), ["C 100nF"], [cref], "+3V3", pitch=7.62, dy=7.62, fsize=1.27)
    gnd(*t.pin("4"))
    x_lab = xt - 48.26
    # the FPGA's side: SDA up to its own row, SCL straight; a 2.2 k up on each
    sx, sy = t.pin("6")
    y_sda = yt - 21.59
    W((sx, sy), (xt - 16.51, sy), (xt - 16.51, y_sda), (x_lab, y_sda))
    J(xt - 35.56, y_sda)
    up("R 2.2k", xt - 35.56, y_sda, "+3V3", ref=r_sda, fsize=1.27)
    cx, cy = t.pin("3")
    W((cx, cy), (x_lab, cy))
    J(xt - 27.94, cy)
    up("R 2.2k", xt - 27.94, cy, "+3V3", ref=r_scl, fsize=1.27)
    LBL[n("SDA")] = (x_lab, y_sda, "bidirectional", 180)
    LBL[n("SCL")] = (x_lab, cy, "bidirectional", 180)
    # READY: under the TCA4307 to its label at the left, 10 k up (open drain)
    rx, ry = t.pin("5")
    y_rdy = yt + 22.86
    W((rx, ry), (rx + 2.54, ry), (rx + 2.54, y_rdy), (x_lab, y_rdy))
    J(xt - 35.56, y_rdy)
    up("R 10k", xt - 35.56, y_rdy, "+3V3", ref=r_rdy, fsize=1.27)
    LBL[n("READY")] = (x_lab, y_rdy, "output", 180)
    # EN: 100 k down at the pin, 10 k from the cable's 3.3 V, which comes round the left of the labels
    ex, ey = t.pin("1")
    x_f = x_lab - 30.48
    y_3v3 = yt - 45.72
    l, r = rs("R 10k", r_en, x_f + 10.16, ey, pin1="left", above=False)
    W((ex, ey), r)
    J(xt - 22.86, ey)
    down("R 100k", xt - 22.86, ey, ref=r_end, fsize=1.27)
    W(l, (x_f, ey), (x_f, y_3v3))
    U.name(xt - 20.32, ey, n("EN"), size=1.0)
    # the cable's side: SDA_J rises over a bump (room for its ESD under it), SCL_J straight; the DNP 4.7 k to 3V3
    ox, oy = t.pin("7")
    qx, qy = t.pin("2")
    x1, x2, xc = xt + 20.32, xt + 55.88, xt + 71.12
    y_b = yt - 19.05
    W((ox, oy), (x1, oy), (x1, y_b), (x2, y_b), (x2, oy), (xc, oy))
    W((qx, qy), (xc, qy))
    J(xt + 30.48, y_b)
    down("ESD", xt + 30.48, y_b, ref=d_sda, fsize=1.27)
    J(xt + 40.64, qy)
    down("ESD", xt + 40.64, qy, ref=d_scl, fsize=1.27)
    J(xt + 40.64, y_b)
    t1 = stand("R 4.7k", r_sdaj, xt + 40.64, y_b, dnp=True)
    J(xt + 48.26, qy)
    t2 = stand("R 4.7k", r_sclj, xt + 48.26, qy, dnp=True)
    W(t1, (t1[0], y_3v3))
    W(t2, (t2[0], y_3v3))
    if ab == "B":
        U.name(x1 + 1.27, y_b, n("SDA_J"))
        U.name(xt + 50.8, qy, n("SCL_J"))
    # the cable: A's lines end in labels; B's at J902
    if ab == "A":
        x_end = xc
        U.line(y_3v3, [x_f, t1[0], t2[0], x_end])
        LBL[n("3V3")] = (x_end, y_3v3, "bidirectional", 0)
        LBL[n("SDA_J")] = (xc, oy, "bidirectional", 0)
        LBL[n("SCL_J")] = (xc, qy, "bidirectional", 0)
    else:
        j = U.part_at_pin("GH6", "J902", "2", xc, oy, value="ZED-F9P B", ref_at=(xc + 6.35, oy - 7.62), val_at=(xc + 6.35, oy - 6.35))
        p1 = j.pin("1")
        U.line(y_3v3, [x_f, t1[0], t2[0], p1[0] - 2.54])
        W(p1, (p1[0] - 2.54, p1[1]), (p1[0] - 2.54, y_3v3))
        U.name(x_f + 1.27, y_3v3, n("3V3"))
        U.S.power("GND", *j.pin("4"), rot=270)                 # sideways: pin 5 is 2.54 under it
        gnd(*j.pin("6"))
        gnd(*j.pin("MP"))
        pps(j, x_lab)
    for x in (t1[0], t2[0]):
        J(x, y_3v3)
    return t


def pps(j, x_lab):
    """F9P B's TIMEPULSE, buffered as F9P A's on the GNSS sheet: 0.05 pF ESD, 100 ohm, 100 k down, a 74LVC1G17 on
    +3V3 (drawn mirrored: in from the right, as the line comes), 22 ohm to PPS_F9P_B."""
    px, py = j.pin("5")
    xv = px - 5.08
    y = py + 49.53
    W((px, py), (xv, py), (xv, y))
    U.name(xv, y - 7.62, "F9PB_PPS_J", size=1.0, rot=90)
    xd = xv - 5.08
    J(xd, y)
    down("ESD", xd, y, ref="D1511", fsize=1.27)
    l, r = rs("R 100", "R1550", xv - 17.78, y, pin1="right")
    W((xv, y), r)
    xb = l[0] - 12.7
    W(l, (xb, y))
    J(xb, y)
    down("R 100k", xb, y, ref="R1551", fsize=1.27)
    U.name(xb + 1.27, y, "F9PB_PPS_BUF", size=1.0)
    b = U.part_at_pin("LVC1G17", "U1508", "2", xb - 12.7, y, mirror="y", ref_at=(xb - 33.02, y + 11.43),
                      val_at=(xb - 33.02, y + 16.51))
    W((xb, y), b.pin("2"))
    U.S.nc(*b.pin("1"))
    gnd(*b.pin("3"))
    U.decouple(*b.pin("5"), ["C 100nF"], ["C1511"], "+3V3", pitch=7.62, dy=7.62, fsize=1.27)
    ox, oy = b.pin("4")
    l2, r2 = rs("R 22", "R1552", ox - 20.32, y, pin1="right")
    W((ox, oy), r2)
    U.name(r2[0] + 1.27, y, "F9PB_PPS_OUT", size=1.0)
    W(l2, (x_lab, y))
    LBL["PPS_F9P_B"] = (x_lab, y, "output", 180)


# ------------------------------------------------------------------------------------------------------------ TELEM
XJ_T, YJ_T = 210.82, 342.9                 # J1502 (its pins' ends at XJ_T - 5.08)


def telem():
    """The Cube Orange's TELEM port: the Cube's TX (pin 2) and RTS (pin 5) round the outside of U1504 to U1503 (100 ohm,
    100 k pulls, 74LVC2G17, out to the FPGA); the FPGA's TX and RTS through U1504 and 100 ohm to pins 3 and 4.  ESD at the
    connector on every line."""
    j = U.part_at_pin("GH6", "J1502", "3", XJ_T - 5.08, YJ_T, value="TELEM (Cube)", ref_at=(XJ_T + 1.27, YJ_T - 10.16),
                      val_at=(XJ_T + 1.27, YJ_T - 8.89))
    p2, p3, p4, p5 = j.pin("2"), j.pin("3"), j.pin("4"), j.pin("5")
    xe = p3[0]                                                 # the pins' ends
    U.S.nc(*j.pin("1"))
    gnd(*j.pin("6"))
    gnd(*j.pin("MP"))
    # U1504 (from the FPGA): 1Y on pin 3's row, 2Y on pin 4's
    x4 = xe - 69.85
    u4 = U.part_at_pin("LVC2G17", "U1504", "6", x4 + 11.43, p3[1], ref_at=(x4 + 2.54, p3[1] + 12.7), val_at=(x4 + 2.54, p3[1] + 13.97))
    U.decouple(*u4.pin("5"), ["C 100nF"], ["C1513"], "+3V3", pitch=7.62, dy=7.62, fsize=1.27)
    gnd(*u4.pin("2"))
    # TX_D -> 100 ohm -> over a bump (its ESD under it) -> pin 3; RTS_D -> 100 ohm -> pin 4, its ESD hanging
    a, b = rs("R 100", "R1559", xe - 43.18, p3[1], pin1="left")
    W(u4.pin("6"), a)
    U.name(u4.pin("6")[0] + 1.27, p3[1], "TELEM_TX_D", size=1.0)
    b1, b2, yb = xe - 35.56, xe - 13.97, p3[1] - 12.7
    W(b, (b1, p3[1]), (b1, yb), (b2, yb), (b2, p3[1]), p3)
    J(xe - 27.94, yb)
    down("ESD", xe - 27.94, yb, ref="D1513", fsize=1.27)
    U.name(b1 + 1.27, yb, "TELEM_P3", size=1.0)
    a, b = rs("R 100", "R1560", xe - 43.18, p4[1], pin1="left", above=False)
    W(u4.pin("4"), a)
    U.name(u4.pin("4")[0] + 1.27, p4[1], "TELEM_RTS_D", size=1.0)
    W(b, p4)
    J(xe - 27.94, p4[1])
    down("ESD", xe - 27.94, p4[1], ref="D1514", fsize=1.27)
    U.name(b[0] + 1.27, p4[1], "TELEM_P4", size=1.0)
    # U1503 (to the FPGA), mirrored: its inputs on the right
    x3 = x4 - 76.2
    u3 = U.part_at_pin("LVC2G17", "U1503", "1", x3 + 11.43, p3[1], mirror="y", ref_at=(x3 + 2.54, p3[1] + 12.7),
                       val_at=(x3 + 2.54, p3[1] + 17.78))
    U.decouple(*u3.pin("5"), ["C 100nF"], ["C1512"], "+3V3", pitch=7.62, dy=7.62, fsize=1.27)
    gnd(*u3.pin("2"))
    # pin 2 (the Cube's TX) over the top: ESD, 100 ohm, 100 k up (idle high), into 1A
    y2 = p3[1] - 27.94
    xa = xe - 10.16
    W(p2, (xa, p2[1]), (xa, y2))
    J(xe - 27.94, y2)
    W((xa, y2), (xe - 27.94, y2))
    down("ESD", xe - 27.94, y2, ref="D1512", fsize=1.27)
    a, b = rs("R 100", "R1555", xe - 83.82, y2, pin1="right")
    W((xe - 27.94, y2), b)
    U.name(xe - 26.67, y2, "TELEM_P2", size=1.0)
    i1 = u3.pin("1")
    xr = i1[0] + 12.7
    W(a, (xr, y2), (xr, i1[1]), i1)
    J(xr + 7.62, y2)
    up("R 100k", xr + 7.62, y2, "+3V3", ref="R1556", fsize=1.27)
    U.name(xr + 8.89, y2, "TELEM_RX_B", size=1.0)
    # pin 5 (the Cube's RTS) under the bottom: ESD, 100 ohm, 100 k down (clear to send), into 2A
    y5 = p3[1] + 25.4
    xb5 = xe - 12.7
    W(p5, (xb5, p5[1]), (xb5, y5))
    J(xe - 27.94, y5)
    W((xb5, y5), (xe - 27.94, y5))
    down("ESD", xe - 27.94, y5, ref="D1515", fsize=1.27)
    a, b = rs("R 100", "R1557", xe - 83.82, y5, pin1="right")
    W((xe - 27.94, y5), b)
    U.name(xe - 26.67, y5, "TELEM_P5", size=1.0)
    i2 = u3.pin("3")
    xr2 = i1[0] + 10.16
    W(a, (xr2, y5), (xr2, i2[1]), i2)
    J(xr2 + 10.16, y5)
    down("R 100k", xr2 + 10.16, y5, ref="R1558", fsize=1.27)
    U.name(xr2 + 11.43, y5, "TELEM_CTS_B", size=1.0)
    # U1503's outputs to the FPGA; U1504's inputs from it (their labels inside the block: pins 2 and 5 go round them)
    x_l = x3 - 30.48
    W(u3.pin("6"), (x_l, u3.pin("6")[1]))
    W(u3.pin("4"), (x_l, u3.pin("4")[1]))
    LBL["TELEM_RX"] = (x_l, u3.pin("6")[1], "output", 180)
    LBL["TELEM_CTS"] = (x_l, u3.pin("4")[1], "output", 180)
    xi = x4 - 30.48
    tx, ty = u4.pin("1")
    W((tx, ty), (xi, ty))
    J(tx - 7.62, ty)
    up("R 100k", tx - 7.62, ty, "+3V3", ref="R1561", fsize=1.27)
    rx_, ry_ = u4.pin("3")
    W((rx_, ry_), (xi, ry_))
    J(tx - 12.7, ry_)
    down("R 100k", tx - 12.7, ry_, ref="R1562", fsize=1.27)
    LBL["TELEM_TX"] = (xi, ty, "input", 180)
    LBL["TELEM_RTS"] = (xi, ry_, "input", 180)
    title(x_l - 10, y2 - 25.4, "The Cube Orange's TELEM port (item 13): Pixhawk-standard JST-GH 6-pin, a 1:1 cable", size=1.6)
    note(232, 334, "The Pixhawk connector standard's TELEM port, named from the autopilot (ArduPilot's Pixhawk "
         "overview: 1 5V, 2 TX, 3 RX, 4 CTS, 5 RTS, 6 GND; JST-GH, 1:1 cables, the crossing done in the pin names): so pin "
         "2 (the Cube's TX) is our RX, pin 3 its RX our TX, pin 4 its CTS our RTS, pin 5 its RTS our CTS.  Pin 1, the "
         "Cube's 5 V, is not used.  Inputs and outputs pass 74LVC2G17s (Ioff), 100 ohm and 0.05 pF ESD at the jack; "
         "with no cable the inputs idle high (RX) and low (CTS: clear to send).  The board speaks MAVLink to the Cube "
         "(its TELEM2, 3.3 V).", cols=72, size=1.27)


ORDER = ["SD_CLK", "SD_CMD", "SD_D0", "SD_D1", "SD_D2", "SD_D3", "SD_CD_N", "SD_PWR_EN", "EMMC_CLK", "EMMC_CMD",
         "EMMC_RST_N"] + ["EMMC_D%d" % k for k in range(8)] + \
        ["F9PA_3V3", "F9PA_SDA_J", "F9PA_SCL_J", "F9PA_SDA", "F9PA_SCL", "F9PA_READY", "F9PB_SDA", "F9PB_SCL",
         "F9PB_READY", "PPS_F9P_B", "TELEM_RX", "TELEM_CTS", "TELEM_TX", "TELEM_RTS"]
XT_F9P, YT_A, YT_B = 302.26, 101.6, 214.63


def build(S):
    U.begin(S, ref_base=1500)
    LBL.clear()
    title(20, 18, "Storage and links: the microSD (the GNSS baseband), the ZED-F9P's UART, the Cube Orange's TELEM port",
          size=3.0)
    microsd()
    emmc()
    f9p("A", XT_F9P, YT_A, "C1509", ("R1536", "R1537", "R1538", "R1539", "R1540", "R1541", "R1542", "D1507", "D1508"))
    f9p("B", XT_F9P, YT_B, "C1510", ("R1543", "R1544", "R1545", "R1546", "R1547", "R1548", "R1549", "D1509", "D1510"))
    telem()
    for net in ORDER:
        x, y, shape, rot = LBL[net]
        hier(x, y, net, shape, rot)
    title(XT_F9P - 110, YT_A - 66, "The ZED-F9Ps' Qwiic I2C ports (item 12): a TCA4307 for each, F9P B's JST-GH 6 and TIMEPULSE",
          size=1.6)
    note(225, 292, "docs/research/STORAGE_AND_F9P_LINK.md 3: each F9P's UART1 belongs to the Cube and UART2 to the RTK "
         "cross-link, so the board reads each one's Qwiic I2C port (its own message rates; 0x42 on each of two buses).  "
         "J901 (F9P A, the GNSS sheet) and J902 (F9P B), JST-GH 6: 1 the Qwiic cable's 3.3 V (sensed only), 2 SDA, 3 SCL, "
         "4 GND, 5 TIMEPULSE, 6 GND.  A TCA4307 hot-swap I2C buffer each (datasheets/txt/tca4307.txt): IN the FPGA's side "
         "(2.2 k up), OUT the cable's (its pull-ups DNP: the SparkFun board has them), EN from pin 1 through 10 k over "
         "100 k, so nothing back-feeds an unpowered F9P and a stuck bus is cleared on its side; READY (10 k up) to the "
         "FPGA.  TIMEPULSEs: A's on PPS_F9P (the GNSS sheet), B's here on PPS_F9P_B, each through 0.05 pF ESD, 100 ohm, "
         "100 k and a 74LVC1G17 on +3V3.  100 kHz.", cols=72, size=1.27)
