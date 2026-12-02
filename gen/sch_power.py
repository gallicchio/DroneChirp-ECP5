"""The power sheet: the drone's 7-26 V in, its protection, the 5 V buck, the ideal-diode mux with USB-C, the 3.3 V
buck, the FPGA's rails in their order, and the monitors that read every rail.  References 13xx.

    drone 7-26 V -> XT30 J1301 -> 8 A fuse (Littelfuse 0437008.WR) -> SMBJ28CA (bidirectional) -> LM74800 with two AO4262E (common drain):
      reverse polarity to -65 V, inrush limit (HGATE's dV/dt), off above 28.3 V, on above 6.0 V -> +VIN
    +VIN -> 10 mohm (INA226, 0x44) -> +VIN_BUCK -> LM76005 at 400 kHz -> 5.05 V -> 20 mohm (INA3221 0x43 ch2)
      -> +5V_BUCK -> TPS2121 IN1 (priority)
    USB-C VBUS -> 50 mohm (INA3221 0x42 ch1) -> VBUS_S -> TPS2121 IN2 (cut off above 6.0 V)
    TPS2121 OUT -> 20 mohm (the pod's U411 ch1) -> +5V: the heaters, the pod's three LDOs, the delay chip's, the 3.3 V buck
    +5V -> LM61460 at 1 MHz -> 10 mohm (U411 ch2; the feedback after it) -> +3V3: every bank's VCCIO, the PHY, the FTDI...
    +3V3 -> TLV62569 -> 10 mohm (0x42 ch2) -> +1V2: the core (VCC)
    +3V3 -> TPS7A9401 (SNS at its output, before the shunt) -> 50 mohm (0x42 ch3) -> +1V2_VCCA; beads to +1V2_HTX and +1V2_HRX
    +3V3 -> TPS7A9401, enabled by VCCA's power good -> 50 mohm (0x43 ch1) -> +2V5; beads to +2V5_AUX and +2V5_AUXA

The order the FPGA asks for (DS FPGA-DS-02012 3.5; TN-02038 4): VCCIO8 (+3V3) before VCC and VCCAUX, here by
construction (the core buck and both LDOs run from +3V3); VCCA before VCCAUXA (DS 3.5: "it is required to power up
VCCA, before VCCAUXA"): the 2.5 V regulator's EN_UV is VCCA's regulator's open-drain power good.

The drawing (docs/SCHEMATIC_STYLE.md; redrawn 2026-12-01 in the heat sheet's manner), A1, power flowing left to right in
three bands: at the top the drone's input (J1301, the fuse, the TVS, the two FETs on the line with the LM74800 under
them, +VIN's bulk capacitors, R1306 and its INA226), the main LM76005 and the main TPS2121 (+5V_BUCK straight from
R1311 into IN1); under them the heaters' LM76005 and TPS2121 (identical tiles; BUCK5_PG runs down a corridor from the
main buck's PGOOD into the heaters' EN); then the sensors' I2C as two rails from the left edge, every monitor tapping
them, and VBUS_S's trunk from R1312 up the left of both muxes; at the bottom +3V3's LM61460, the FPGA's rails stacked
(the core's TLV62569, VCCA's TPS7A9401, 2.5 V's TPS7A9401 enabled by VCCA's power good), and the two INA3221s right of
the shunts they read.  Rails pass from block to block by their flags; everything else is a wire.

Joined by name, on purpose (one net): ISNS_5V_BUCK, from the main buck's output (top band) to U1310's channel 2
(bottom right): a wire would cross the heaters' band, the bus and both INA3221s' other sense wires.

Wires that cross without joining (no junction), where a symbol's pin order makes it so: the LM74800 has C (VIN_CD)
above DGATE and CAP below OUT, so VIN_CD's row crosses DGATE's wire and its drop crosses HGATE's and OUT's; each
LM76005's SYNC/MODE pull-up from VCC runs over the chip and crosses the SW line (and, on the heaters' one, BUCK5_PG
into EN); each TPS2121's PR1 wire crosses VBUS_S's trunk (IN1 and PR1 on +5V_BUCK sit either side of IN2 and OV2 on
VBUS_S); U1307's PG crosses its FB_PG row; VBUS's and VBUS_S's sense wires cross once at U1309; the trunk crosses the
two I2C rails, and each SCL tap the SDA rail.
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import sch_util as U
from sch_util import G, part, gnd, flag, W, J, note, title, down, up
from sch_gnss import Grid, two


# ---- shared with the sheets not yet redrawn (sch_io, sch_eth, sch_usb, sch_telem import them) -------------------------
def pflag(g, net):
    """A PWR_FLAG on a rail driven through a passive (a shunt, a bead, an inductor): ERC's 'driven' mark."""
    x, y = g.at()
    U.pwr_flag(x, y - 5.08)
    W((x, y - 5.08), (x, y))
    if net.startswith("+"):
        flag(net, x, y)
    else:
        W((x, y), (x + 5.08, y))
        U.label(x + 5.08, y, net)


def hl(g, net, shape):
    x, y = g.at()
    W((x - 10.16, y), (x + 5.08, y))
    U.label(x - 10.16, y, net)
    U.S.hlabel(x + 5.08, y, net, shape=shape, rot=0)


def block(x0, y0, text):
    title(x0 - 10, y0 - 12, text, size=1.6)
    return Grid(x0, y0, 8)


# ---- this sheet's drawing -----------------------------------------------------------------------------------------------
HL = []                      # hierarchical labels, emitted at the end in the order the sheet always drew them


def hl_at(x, y, name, shape, rot):
    HL.append((x, y, name, shape, rot))


def hs(key, ref, xc, y, flip=False, above=True, off=0.0, **kw):
    """A two-pin part lying on row y, pin 1 on the left (flip: on the right), its reference and value stacked above
    it (or below; `off` further out).  Returns (left end, right end)."""
    ra, va = ((xc, y - 5.08 - off), (xc, y - 3.81 - off)) if above else ((xc, y + 3.81 + off), (xc, y + 5.08 + off))
    pl = part(key, ref, xc, y, rot=270 if flip else 90, ref_at=ra, val_at=va, fsize=1.27, justify="center", **kw)
    a, b = sorted(U._pins(pl), key=lambda q: q[0])
    return a, b


def vs(key, ref, x, yc, flip=False, text="right"):
    """A two-pin part standing on column x, pin 1 on top (flip: at the bottom).  Returns (top end, bottom end)."""
    return U.vpart(key, ref, x, yc, rot=180 if flip else 0, text=text, fsize=1.27)


def hang(key, ref, x, y, net="GND", text="right", drop=G):
    """A two-pin part hanging from the node (x, y), pin 1 on top, to ground (or nothing when net is None)."""
    return down(key, x, y, net=net, ref=ref, text=text, drop=drop, fsize=1.27)


def stand(key, ref, x, y, rail, text="right", rise=G):
    """A two-pin part standing on the node (x, y), pin 1 on top under `rail`'s flag (a pull-up)."""
    return up(key, x, y, rail, ref=ref, text=text, rise=rise, fsize=1.27)


def pwrflag(x, y, rise=5.08):
    """ERC's PWR_FLAG on the node (x, y), on a short riser."""
    W((x, y), (x, y - rise))
    U.pwr_flag(x, y - rise)


def rail_out(x, y, net, rise=0.0):
    """A rail leaving the block: its flag at (x, y) (on a riser when rise > 0)."""
    if rise:
        W((x, y), (x, y - rise))
    flag(net, x, y - rise)


def drone_input(x0, yL):
    """The drone's 7-26 V in: J1301, the 8 A fuse, the TVS and 100 nF on VIN_F; the two AO4262E back to back on the line
    (Q1301 the ideal diode, Q1302 the load switch, drains together on VIN_CD), the LM74800 under them; the bulk
    capacitors on +VIN; then R1306 (10 mohm) and its INA226 (U1302, 0x44), and +VIN_BUCK on to the bucks.
    The LM74800's symbol has C (VIN_CD) above DGATE on its right side while the line has Q1301's gate before VIN_CD, and
    CAP below OUT: VIN_CD's drop crosses the HGATE and OUT wires, and the VIN_CD row crosses DGATE's (three crossings,
    no junctions).  Returns the +VIN_BUCK node and the U1302's I2C pin ends."""
    xQ1 = x0 + 101.6                        # Q1301 (the line's S and D pins on top, its gate below)
    xQ2 = xQ1 + 30.48
    yQ = yL + 11.43
    xLM, yLM = xQ1 - 20.32, yQ + 45.72      # the LM74800 under the FETs
    x_p = xLM - 17.78                       # its left pins' ends
    x_en, x_ov = x_p - 2.54, x_p - 7.62     # EN, OV and SW go down to their dividers; A and VSNS out to VIN_F
    x_sw = x_ov - 10.16
    x_a = x_sw - 7.62
    x_cd = xQ1 + 15.24                      # VIN_CD's drop between the FETs
    x_g1, x_g2 = xQ1 + 8.89, xQ2 - 8.89     # the gates
    title(x0, yL - 27, "Drone input: 7-26 V (2S-6S), 8 A fuse, bidirectional TVS, reverse polarity, inrush and "
          "overvoltage (LM74800 with two AO4262E), the drone's current (INA226)", size=1.6)
    # the connector: turned so its pins face the line, pin 2 (+) on it, pin 1 (-) under it
    j = part("XT30PW", "J1301", x0, yL + 2.54, rot=180, value="DRONE 7-26V", ref_at=(x0 + 3.81, yL + 11.43),
             val_at=(x0 + 3.81, yL + 12.7), justify="center")
    pp, pm = j.pin("2"), j.pin("1")
    W(pm, (pm[0] + 2.54, pm[1]), (pm[0] + 2.54, pm[1] + 5.08), (pm[0] + 7.62, pm[1] + 5.08), (pm[0] + 15.24, pm[1] + 5.08))
    gnd(pm[0] + 2.54, pm[1] + 5.08)
    U.pwr_flag(pm[0] + 7.62, pm[1] + 5.08)                      # ground's PWR_FLAG (ERC)
    tp(pm[0] + 15.24, pm[1] + 5.08, "TP1308", "GND", rise=0)
    a, b = hs("FUSE8A", "F1301", x0 + 20.32, yL)
    assert x_a > b[0] + 2.54, "the fuse and the A/VSNS column"
    W(pp, a)
    U.name(pp[0] + 1.27, yL, "VIN_RAW")
    xd, xc1 = x_a + 10.16, x_a + 25.4                         # between the A/VSNS column and the FETs
    hang("SMBJ28CA", "D1301", xd, yL)
    hang("C 100nF 50V", "C1301", xc1, yL)
    U.name(x_a + 1.27, yL, "VIN_F")
    # the FETs: Q1301 mirrored (S on the left, D on the right), Q1302 as drawn (D left, S right); gates below
    q1 = part("AO4262E", "Q1301", xQ1, yQ, rot=90, mirror="y", ref_at=(xQ1, yL - 10.16), val_at=(xQ1, yL - 5.08),
              justify="center")
    q2 = part("AO4262E", "Q1302", xQ2, yQ, rot=90, ref_at=(xQ2, yL - 5.08), val_at=(xQ2, yL - 3.81), justify="center")
    s1 = sorted(q1.pin(n)[0] for n in ("1", "2", "3"))
    d1 = sorted(q1.pin(n)[0] for n in ("5", "6", "7", "8"))
    d2 = sorted(q2.pin(n)[0] for n in ("5", "6", "7", "8"))
    s2 = sorted(q2.pin(n)[0] for n in ("1", "2", "3"))
    assert abs(q1.pin("1")[1] - yL) < 0.01 and abs(q1.pin("4")[0] - x_g1) < 0.01 and abs(q2.pin("4")[0] - x_g2) < 0.01
    U.line(yL, [b[0], x_a, xd, xc1] + s1)                       # VIN_F
    U.line(yL, d1 + [x_cd] + d2)                                # VIN_CD
    pwrflag(x_cd, yL)
    # the LM74800
    lm = part("LM7480", "U1301", xLM, yLM, ref_at=(xLM + 3.81, yLM + 16.51), val_at=(xLM + 3.81, yLM + 17.78))
    P = lambda n: lm.pin(n)
    gnd(*P("7"))
    U.S.nc(*P("EP"))
    # A and VSNS: out to the column that comes down from VIN_F
    W(P("2"), (x_a, P("2")[1]))
    W(P("3"), (x_a, P("3")[1]))
    y_n = yLM + 25.4                                            # VIN_EN's row, under everything
    r_t, r_b = vs("R 39k", "R1303", x_a, y_n - 3.81, text="left")
    U.vline(x_a, [yL, P("2")[1], P("3")[1], r_t[1]])
    # SW -> 220 k -> VIN_OV -> 10 k: OV, 28.3 V; EN/UVLO: 39 k / 10 k from VIN_F, 6.0 V
    y1 = yLM + 7.62
    W(P("4"), (x_sw, P("4")[1]), (x_sw, y1))
    U.name(x_sw + 1.27, P("4")[1], "OV_TOP")
    a, b = hs("R 220k", "R1301", (x_sw + x_ov) / 2, y1)
    W((x_sw, y1), a)
    W(b, (x_ov, y1))
    W(P("5"), (x_ov, P("5")[1]), (x_ov, y1))
    U.name(x_ov + 1.27, P("5")[1], "VIN_OV")
    hang("R 10k", "R1302", x_ov, y1, text="left")
    W(P("6"), (x_en, P("6")[1]), (x_en, y_n), (x_ov, y_n), r_b)
    U.name(x_a + 1.27, y_n, "VIN_EN")
    hang("R 10k", "R1304", x_ov, y_n)
    # VS and C to VIN_CD: VS up to the VIN_CD row (its 100 nF hangs from it), C round the corner to it, and the row
    # on to the drop between the FETs
    y_vs = yLM - 25.4
    vx, vy = P("10")
    W((vx, vy), (vx, y_vs))
    cx, cy = P("12")
    W((cx, cy), (xQ1, cy), (xQ1, y_vs))
    U.line(y_vs, [xLM - 7.62, vx, xQ1, x_cd])
    hang("C 100nF 50V", "C1302", xLM - 7.62, y_vs, text="left", drop=0)
    U.name(vx + 1.27, y_vs, "VIN_CD")
    # CAP: 100 nF to VIN_CD, at the foot of the drop
    kx, ky = P("11")
    a, b = hs("C 100nF 50V", "C1303", x_cd - 5.08, ky, above=False)
    W((kx, ky), a)
    W(b, (x_cd, ky))
    U.name(kx + 1.27, ky, "LM_CAP")
    U.vline(x_cd, [yL, y_vs, ky])
    # the gates: DGATE up to Q1301's, HGATE up to Q1302's with HGATE's dV/dt: 100 ohm and 10 nF to ground
    gx, gy = P("1")
    W((gx, gy), (x_g1, gy), q1.pin("4"))
    U.name(gx + 1.27, gy, "Q1_G")
    hx, hy = P("8")
    y_t = yQ + 22.86
    W((hx, hy), (x_g2, hy), (x_g2, y_t), q2.pin("4"))
    U.name(hx + 1.27, hy, "Q2_G")
    a, b = hs("R 100", "R1305", x_g2 + 7.62, y_t)
    W((x_g2, y_t), a)
    x_dv = x_g2 + 22.86
    W(b, (x_dv, y_t))
    U.name(b[0] + 1.27, y_t, "VIN_DVDT")
    hang("C 10nF", "C1304", x_dv, y_t)
    # OUT up to +VIN
    # +VIN: the bulk capacitors right of Q1302, over the dV/dt network (the electrolytic after Q1301: never reversed)
    xc = [x_g2 + 25.4, x_g2 + 40.64, x_g2 + 53.34]
    hang("CBULK47", "C1305", xc[0], yL)
    hang("C 4.7uF 50V", "C1306", xc[1], yL)
    hang("C 4.7uF 50V", "C1307", xc[2], yL)
    x_vin = xc[2] + 12.7
    ox, oy = P("9")
    W((ox, oy), (x_vin, oy), (x_vin, yL))
    xf = x_vin + 7.62
    pwrflag(xf, yL)
    rail_out(xf + 5.08, yL, "+VIN", rise=0)
    xs = xf + 25.4                                              # R1306, the drone's 10 mohm
    a, b = hs("R 0.01 SNS", "R1306", xs, yL)
    U.line(yL, s2 + xc + [xc[2] + 6.35, x_vin, xf, xf + 5.08, xs - 6.35, a[0]])
    tp(xc[2] + 6.35, yL, "TP1301", "+VIN")
    # U1302 under the shunt, turned so its sense pins face up: IN+ straight up to +VIN, IN- and VBUS to +VIN_BUCK
    yu = yL + 27.94
    u = part("INA226", "U1302", xs, yu, rot=270, mirror="y", ref_at=(xs + 10.16, yu - 11.43),
             val_at=(xs + 10.16, yu - 6.35))
    ip, im, vb = u.pin("10"), u.pin("9"), u.pin("8")
    W(ip, (ip[0], yL))
    y_b = yL + 5.08
    x_rn = xs + 7.62
    W(im, (im[0], y_b), (vb[0], y_b), (x_rn, y_b), (x_rn, yL))
    W(vb, (vb[0], y_b))
    U.S.nc(*u.pin("3"))
    sx, sy = u.pin("6")                                          # VS (on the left): its 100 nF and +3V3
    W((sx, sy), (sx - 5.08, sy), (sx - 5.08, sy - 5.08))
    flag("+3V3", sx - 5.08, sy - 5.08)
    hang("C 100nF", "C1308", sx - 5.08, sy, text="left", drop=0)
    gx, gy = u.pin("7")
    W((gx, gy), (gx + 2.54, gy))
    gnd(gx + 2.54, gy)
    a0, a1 = u.pin("2"), u.pin("1")                             # 0x44: A1 to VS, A0 to GND
    W(a0, (a0[0], a0[1] + 2.54))
    gnd(a0[0], a0[1] + 2.54)
    W(a1, (a1[0], a1[1] + 2.54), (a1[0] + 7.62, a1[1] + 2.54))
    flag("+3V3", a1[0] + 7.62, a1[1] + 2.54)
    xb = x_rn + 12.7                                            # +VIN_BUCK: its flag, its PWR_FLAG
    U.line(yL, [b[0], x_rn, xb - 5.08, xb])
    flag("+VIN_BUCK", xb - 5.08, yL)
    pwrflag(xb, yL)
    return (xb, yL), u.pin("4"), u.pin("5")


BUCKS = {   # the two LM76005s, part for part: the main 5 V (U1303) and the heaters' (U1313)
    "main": dict(u="U1303", cin=["C1309", "C1310", "C1311", "C1312"], rt="R1307", ss="C1313", vcc="C1314",
                 sync="R1308", boot="C1315", l="L1301", fbt="R1309", fbb="R1310", cff="C1316", cbias="C1317",
                 cpoly="C1318", cout=["C1319", "C1320"], net="B5", out="ISNS_5V_BUCK", l_flip=False),
    "heat": dict(u="U1313", cin=["C1351", "C1352", "C1353", "C1354"], rt="R1345", ss="C1355", vcc="C1356",
                 sync="R1346", boot="C1357", l="L1304", fbt="R1347", fbb="R1348", cff="C1358", cbias="C1359",
                 cpoly="C1360", cout=["C1361", "C1362"], net="H5", out="+5V_HEAT_BUCK", l_flip=True),
}


def buck(which, xc, yc):
    """An LM76005 at (xc, yc), its circuit round it: +VIN_BUCK's flag on the PVIN bar with the four input capacitors;
    SYNC/MODE pulled up from VCC through 100 k by a wire over the chip's top (it crosses the SW line once); RT and SS
    under the left pins; BOOT's 470 nF up to the SW line; L to the output line, its capacitors hanging from it; BIAS,
    FB's divider and (main) PGOOD's pull-up hanging from a second output row under them.  Returns a dict of points."""
    b = BUCKS[which]
    n = lambda s: "%s_%s" % (b["net"], s)
    out = b["out"]
    u = part("LM76005", b["u"], xc, yc, ref_at=(xc - 15.24, yc - 26.67), val_at=(xc - 15.24, yc - 25.4))
    P = u.pin
    x_l, x_r = xc - 20.32, xc + 20.32
    for p in ("7", "23"):
        U.S.nc(*P(p))
    U.pins_bar(u, ["13", "14", "15", "24", "25", "26", "19", "27", "28", "29", "30", "EP"], "GND", length=2.54)
    # the input: PVIN's bar (EN on it for the main buck), +VIN_BUCK's flag on a riser, the four capacitors
    xb = x_l - 2.54
    for p in ("20", "21", "22"):
        W(P(p), (xb, P(p)[1]))
    ybot = P("18")[1] if which == "main" else P("22")[1]
    if which == "main":
        W(P("18"), (xb, P("18")[1]))
    U.vline(xb, [P("20")[1], P("21")[1], P("22")[1], ybot])
    y_cap = yc - 21.59
    W((xb, P("20")[1]), (xb, y_cap), (xb, yc - 26.67))
    flag("+VIN_BUCK", xb, yc - 26.67)
    xs = [xb - 10.16 * (k + 1) for k in range(4)]
    U.line(y_cap, [xb] + xs)
    for x, ref, key in zip(xs, b["cin"], ["C 4.7uF 50V", "C 4.7uF 50V", "C 100nF 50V", "C 100nF 50V"]):
        U.down(key, x, y_cap, ref=ref, text="right", fsize=1.0)
    # SS and RT under the left pins: SS's 22 nF nearest, RT's 100 k outside it
    sx, sy = P("11")
    W((sx, sy), (sx - 10.16, sy))
    hang("C 22nF", b["ss"], sx - 10.16, sy, text="left", drop=0)
    U.name(sx - 9.4, sy, n("SS"), size=1.0)
    rx, ry = P("10")
    W((rx, ry), (rx - 22.86, ry))
    hang("R 100k", b["rt"], rx - 22.86, ry, text="left", drop=0)
    U.name(rx - 22.1, ry, n("RT"), size=1.0)
    # BOOT: 470 nF up to the SW line
    for p in ("1", "2", "3", "4", "5"):
        W(P(p), (x_r + 2.54, P(p)[1]))
    U.vline(x_r + 2.54, [P(p)[1] for p in ("1", "2", "3", "4", "5")])
    y_sw = P("1")[1]
    x_bt = x_r + 7.62
    bx, by = P("6")
    W((bx, by), (x_bt, by))
    t, bm = vs("C 470nF", b["boot"], x_bt, by - 3.81, flip=True)
    W(t, (x_bt, y_sw))
    U.name(bx + 0.5, by, n("BOOT"), size=1.0)
    # VCC: 2.2 uF, and over the top to SYNC/MODE through 100 k (forced PWM)
    x_v = x_r + 20.32
    y_top = yc - 34.29
    vx, vy = P("8")
    sxx, syy = P("17")
    x_vl = xs[-1] - 7.62
    W((vx, vy), (x_v, vy), (x_v, y_top), (x_v - 10.16, y_top))
    a, bb = hs("R 100k", b["sync"], xc - 10.16, y_top, flip=True)
    W((x_v - 10.16, y_top), bb)
    W(a, (x_vl, y_top), (x_vl, syy), (sxx, syy))
    hang("C 2.2uF 25V", b["vcc"], x_v - 10.16, y_top, text="right", drop=0)
    U.name(vx + 0.5, vy, n("VCC"), size=1.0)
    U.name(x_vl + 1.27, syy, n("SYNC"))
    # the SW line, L, the output line and its capacitors
    xL = x_v + 10.16
    a, bb = hs({"main": "L6U8", "heat": "L6U8"}[which], b["l"], xL, y_sw, flip=b["l_flip"])
    U.line(y_sw, [x_r + 2.54, x_bt, a[0]])
    U.name(x_r + 2.54 + 0.5, y_sw, n("SW"), size=1.0)
    x_o = bb[0] + 5.08
    xo = [x_o, x_o + 12.7, x_o + 25.4, x_o + 40.64, x_o + 53.34]          # (the polymer's value is wide)
    for x, ref, key in zip(xo[1:], [b["cbias"], b["cpoly"]] + b["cout"], ["C 1uF", "CPOLY220", "C 47uF 1210", "C 47uF 1210"]):
        U.down(key, x, y_sw, ref=ref, text="right", fsize=1.0)
    x_end = xo[-1] + 12.7
    U.line(y_sw, [bb[0]] + xo + [x_end])
    # BIAS, FB and PGOOD: a second output row under the capacitors; the divider and the pull-up hang from it
    y_m = yc + 1.27
    ix, iy = P("9")
    W((ix, iy), (x_o, iy), (x_o, y_m))
    U.vline(x_o, [y_sw, y_m])
    fx, fy = P("12")
    x_f = x_o + 7.62
    W((fx, fy), (x_f, fy))
    t, bm = vs("R 100k", b["fbt"], x_f, (y_m + fy) / 2)
    W((x_f, y_m), t)
    W(bm, (x_f, fy))
    x_ff = x_f + 12.7
    t, bm = vs("C 47pF", b["cff"], x_ff, (y_m + fy) / 2)
    W((x_ff, y_m), t)
    W(bm, (x_ff, fy))
    W((x_f, fy), (x_ff, fy))
    a, bb = hs("R 24.9k", b["fbb"], x_ff + 7.62, fy, above=False)
    W((x_ff, fy), a)
    W(bb, (bb[0] + 2.54, fy))
    gnd(bb[0] + 2.54, fy)
    U.name(fx + 0.5, fy, n("FB"), size=1.0)
    pts = [x_o, x_f, x_ff]
    res = dict(u=u, y_sw=y_sw, x_end=x_end, y_top=y_top, x_vl=x_vl)
    gx, gy = P("16")
    if which == "main":                    # PGOOD under R1310's value, its pull-up from the output and 100 k down
        x_pg = x_ff + 22.86
        y_pg = gy + 5.08
        W((gx, gy), (gx + 2.54, gy), (gx + 2.54, y_pg), (x_pg, y_pg))
        t, bm = vs("R 56k", "R1337", x_pg, (y_m + y_pg) / 2)
        W((x_pg, y_m), t)
        W(bm, (x_pg, y_pg))
        hang("R 100k", "R1338", x_pg, y_pg)
        pts.append(x_pg)
        res["pg"] = (x_pg, y_pg)
    else:
        U.S.nc(gx, gy)
    U.line(y_m, pts)
    return res


def bucks(xc, yc, dy):
    """The two LM76005s, the main one above the heaters': +VIN_BUCK's flag on each; the main one's output through
    R1311 (20 mohm) to +5V_BUCK; BUCK5_PG from its PGOOD down a corridor between the two into the heaters' EN, and out
    to the FPGA.  Returns (the +5V_BUCK node, the +5V_HEAT_BUCK node, the ISNS_5V_BUCK sense point)."""
    m = buck("main", xc, yc)
    h = buck("heat", xc, yc + dy)
    ys = m["y_sw"]
    a, b = hs("R 0.02 SNS", "R1311", m["x_end"] + 7.62, ys, flip=True)
    W((m["x_end"], ys), a)
    U.name(m["x_end"] - 10.16, ys, "ISNS_5V_BUCK")
    pwrflag(m["x_end"] - 12.7, ys)
    # BUCK5_PG: out to the right (an FPGA ball) and down the corridor to U1313's EN
    px, py = m["pg"]
    W((px, py), (px + 7.62, py))
    hl_at(px + 7.62, py, "BUCK5_PG", "output", 0)
    gx = m["u"].pin("16")[0] + 7.62
    y_c = yc + 38.1
    ex, ey = h["u"].pin("18")
    x_d = h["x_vl"] - 5.08
    W((gx, py), (gx, y_c), (x_d, y_c), (x_d, ey), (ex, ey))
    hy = h["y_sw"]
    return (b[0], ys), (h["x_end"], hy), (m["x_end"], ys)


MUXES = {   # the two TPS2121s, wired alike (IN1 the buck, IN2 USB-C's VBUS_S): the main one (U1304) and the heaters'
    "main": dict(u="U1304", pr="R1313", prb="R1314", ov="R1315", ovb="R1316", ilim="R1317", ilim_v="R 18.7k",
                 ss="C1321", cin2=("C1322", "C 4.7uF"), cout=("C1324", "C 22uF"), sh="R1318", rail="+5V",
                 isns="ISNS_5V", pre="MUX", crail=["C1325", "C1326"], in1="+5V_BUCK"),
    "heat": dict(u="U1311", pr="R1339", prb="R1340", ov="R1341", ovb="R1342", ilim="R1343", ilim_v="R 31.6k",
                 ss="C1347", cin2=("C1365", "C 1uF"), cout=("C1348", "C 10uF"), sh="R1344", rail="+5V_HEAT",
                 isns="ISNS_HEAT", pre="HMUX", crail=["C1349"], in1="+5V_HEAT_BUCK"),
}


def mux(which, xm, ym, x_t):
    """A TPS2121 at (xm, ym).  Left: IN1 (the buck), IN2 from VBUS_S's trunk (the column x_t, which runs past both
    muxes), PR1's 33 k / 10 k from IN1's rail (its wire crosses the trunk), OV2's 47 k from the trunk / 10 k, CP2 and
    OV1 to ground.  Right: the output up to a row over the chip, its capacitor, the 20 mohm shunt and the rail; ILIM,
    SS and (main) ST fanned out below.  Returns a dict of points."""
    m = MUXES[which]
    pre = m["pre"]
    u = part("TPS2121", m["u"], xm, ym, ref_at=(xm - 11.43, ym - 15.24), val_at=(xm + 2.54, ym + 22.86))
    P = u.pin
    x_ml, x_mr = xm - 16.51, xm + 16.51
    i1, i2, pr, ov, cp, o1 = P("7"), P("2"), P("6"), P("4"), P("3"), P("5")
    W((x_t, i2[1]), i2)                                         # IN2 from the trunk
    x_n = x_ml - 12.7                                           # OV2: 47 k from the trunk, 10 k down
    if which == "main":
        a, b = hs("R 47k", m["ov"], (x_t + x_n) / 2, ov[1], above=False)
    else:                                   # (rp16) its name and value side by side above it: R1342's below, D1304 right
        xc_ = (x_t + x_n) / 2
        pl_ = part("R 47k", m["ov"], xc_, ov[1], rot=90, ref_at=(xc_ + 0.0, ov[1] - 2.54), val_at=(xc_ + 6.35, ov[1] - 2.54),
                   fsize=1.0, justify="center")
        a, b = sorted(U._pins(pl_), key=lambda q: q[0])
    assert abs(a[0] - x_t - 1.27) < 0.01, "OV2's resistor between the trunk and its node"
    W((x_t, ov[1]), a)
    W(b, (x_n, ov[1]), ov)
    hang("R 10k", m["ovb"], x_n, ov[1], text="right" if which == "main" else "left")   # (rp16) clear of D1304's column
    if which == "main":
        U.name(x_n + 1.27, ov[1], pre + "_OV2", size=1.0)     # (the heaters' one is named on D1304's column, heat_cut())
    if which == "main":                                         # CP2 and OV1 to ground
        xg = x_ml - 2.54
        W(cp, (xg, cp[1]))
        W(o1, (xg, o1[1]))
        U.vline(xg, [cp[1], o1[1], o1[1] + 2.54])
        gnd(xg, o1[1] + 2.54)
    else:                                   # (netlist rp16) CP2 alone to ground; OV1 is HEAT_OFF, down to heat_cut()
        xg = x_ml - 5.08
        W(cp, (xg, cp[1]))
        gnd(xg, cp[1])
    gnd(*P("12"))
    x_R = x_t - 12.7                                            # PR1's divider, left of the trunk
    W(pr, (x_R, pr[1]))
    U.name(x_ml - 10.16, pr[1], pre + "_PR1", size=1.0)
    hang("R 10k", m["prb"], x_R, pr[1], drop=0)
    if which == "main":                     # 33 k hangs from IN1's line (+5V_BUCK), which comes in from the left
        t, bm = vs("R 33k", m["pr"], x_R, (i1[1] + pr[1]) / 2)
        W((x_R, i1[1]), t)
        W(bm, (x_R, pr[1]))
    else:                                   # the heaters' mux: IN1 and the 33 k each under +5V_HEAT_BUCK's flag
        stand("R 33k", m["pr"], x_R, pr[1], m["in1"])
        W(i1, (i1[0] - 5.08, i1[1]))
        flag(m["in1"], i1[0] - 5.08, i1[1])
    # the output: up to a row over the chip, the capacitor, the shunt (pin 1 on the rail), the rail
    oa, ob = P("1"), P("8")
    xo = x_mr + 2.54
    W(oa, (xo, oa[1]))
    W(ob, (xo, ob[1]))
    y_o = ym - 21.59
    U.vline(xo, [ob[1], oa[1], y_o])
    x_c = xo + 15.24
    hang(m["cout"][1], m["cout"][0], x_c, y_o)
    x_s = x_c + (22.86 if which == "main" else 45.72)
    a, b = hs("R 0.02 SNS", m["sh"], x_s, y_o, flip=True)
    # ILIM, SS and ST below the output, fanned out: ILIM outermost
    lx, ly = P("10")
    x_il = x_mr + 22.86
    W((lx, ly), (x_il, ly))
    hang(m["ilim_v"], m["ilim"], x_il, ly, drop=0)
    U.name(lx + 3.81, ly, pre + "_ILM", size=1.0)
    sx, sy = P("11")
    x_ss = x_mr + 10.16
    W((sx, sy), (x_ss, sy))
    hang("C 10nF", m["ss"], x_ss, sy, drop=0)
    U.name(sx + 0.5, sy, pre + "_SS", size=1.0)
    res = dict(u=u, i1=i1, i2=i2, ov=ov, o1=o1, x_ml=x_ml, xm=xm, ym=ym, y_o=y_o, x_s=x_s, sh=(a, b), x_c=x_c, xo=xo)
    if which == "main":                     # ISNS_5V leaves for the pod's U411 (control sheet) on a riser
        x_h = xo + 7.62
        W((x_h, y_o), (x_h, y_o - 10.16), (x_h + 2.54, y_o - 10.16))
        hl_at(x_h + 2.54, y_o - 10.16, "ISNS_5V", "output", 0)
        U.line(y_o, [xo, x_h, x_c, a[0]])
    else:
        U.name(xo + 1.27, y_o, m["isns"])
        U.line(y_o, [xo, x_c, x_s - 6.35, a[0]])
    x_r = b[0] + 7.62
    xs_ = [x_r + 12.7 * (k + 1) for k in range(len(m["crail"]))]
    for x, ref in zip(xs_, m["crail"]):
        hang("C 22uF", ref, x, y_o)
    if which == "main":                     # +5V's LED and test pad
        led(xs_[-1] + 12.7, y_o, "R1349", "D1302", "+5V", "LED_5V")
        tp(xs_[-1] + 30.48, y_o, "TP1302", "+5V")
        xs_ += [xs_[-1] + 12.7, xs_[-1] + 30.48]
    x_f = xs_[-1] + 10.16
    pwrflag(x_f, y_o)
    U.line(y_o, [b[0], x_r] + xs_ + [x_f, x_f + 7.62])
    flag(m["rail"], x_f + 7.62, y_o)
    res.update(x_r=x_r, x_end=x_f + 7.62)
    if which == "heat":                     # U1312 (INA226, 0x46: A1 to VS, A0 to SDA) under R1344, turned as U1302
        xs, (sa, sb) = x_s, (a, b)
        yu = y_o + 25.4
        v = part("INA226", "U1312", xs, yu, rot=270, mirror="y", ref_at=(xs + 10.16, yu - 11.43),
                 val_at=(xs + 10.16, yu - 6.35))
        ip, im, vb = v.pin("10"), v.pin("9"), v.pin("8")
        W(ip, (ip[0], y_o))
        y_b = y_o + 5.08
        x_rn = xs + 7.62
        W(im, (im[0], y_b), (vb[0], y_b), (x_rn, y_b), (x_rn, y_o))
        W(vb, (vb[0], y_b))
        U.S.nc(*v.pin("3"))
        sx_, sy_ = v.pin("6")
        W((sx_, sy_), (sx_ - 5.08, sy_), (sx_ - 5.08, sy_ - 5.08))
        flag("+3V3", sx_ - 5.08, sy_ - 5.08)
        hang("C 100nF", "C1350", sx_ - 5.08, sy_, text="left", drop=0)
        gx_, gy_ = v.pin("7")
        W((gx_, gy_), (gx_ + 2.54, gy_))
        gnd(gx_ + 2.54, gy_)
        a1 = v.pin("1")
        W(a1, (a1[0], a1[1] + 2.54), (a1[0] + 7.62, a1[1] + 2.54))
        flag("+3V3", a1[0] + 7.62, a1[1] + 2.54)
        res.update(sda=v.pin("4"), scl=v.pin("5"), a0=v.pin("2"))
        assert abs(x_rn - b[0] - 3.81) < 0.01
    tx, ty = P("9")
    if which == "main":                     # ST: open drain, 10 k up, to an FPGA ball (PWR_ST)
        y_st = ym + 17.78
        W((tx, ty), (tx + 2.54, ty), (tx + 2.54, y_st), (x_mr + 38.1, y_st), (x_mr + 50.8, y_st))
        stand("R 10k", "R1336", x_mr + 38.1, y_st, "+3V3", rise=0)
        hl_at(x_mr + 50.8, y_st, "PWR_ST", "output", 0)
    else:
        U.S.nc(tx, ty)
    return res


def heat_cut(h):
    """(netlist rp16, the coordinator on thermal agent T2's shorted-pass-device study) THERM_N low takes +5V_HEAT away at
    the heaters' mux: HEAT_OFF = NOT THERM_N (U1314, one gate of a 74LVC2G14, mirrored so its output faces the mux)
    straight into OV1, and through D1304 (anode HEAT_OFF, cathode the OV2 node) beside OV2's own VBUS divider.  Both
    OVx above VREF (1.01-1.10 V): both inputs off, the output Hi-Z (TPS2121 Table 9-3), no fall-back to VBUS.  R1351
    holds HEAT_OFF low while +3V3 is absent.  Drawn under the mux: OV1 down its own column, the OV2 node down through
    the diode, the HEAT_OFF row along the bottom, THERM_N in from the right."""
    x_ml, xm, ym = h["x_ml"], h["xm"], h["ym"]
    ovx, ovy = h["ov"]
    x_o1 = x_ml - 2.54
    x_a = x_ml - 7.62                       # the diode's column, off the OV2 row between its 10 k and the pin
    y_h = ym + 33.02                        # the HEAT_OFF row
    J(x_a, ovy)
    yc = ym + 24.13
    # the diode standing, pin 1 (K) on top on the OV2 node: rot 270 (kisch._xform puts Device:D's pin 1 above)
    d = part("D 1N4148WS", "D1304", x_a, yc, rot=270, ref_at=(x_a - 2.54, yc - 0.635), val_at=(x_a - 2.54, yc + 1.905),
             fsize=1.27, justify="right")
    t, bm = d.pin("1"), d.pin("2")
    assert abs(t[0] - x_a) < 0.01 and t[1] < bm[1], (t, bm)
    W((x_a, ovy), t)
    W(bm, (x_a, y_h))
    U.name(x_a, ym + 17.78, "HMUX_OV2", size=1.0, rot=90)
    W(h["o1"], (x_o1, h["o1"][1]), (x_o1, y_h))
    x_out = xm + 2.54
    inv = U.part_at_pin("LVC2G14", "U1314", "6", x_out, y_h, mirror="y",
                        ref_at=(x_out + 3.81, y_h + 13.97), val_at=(x_out + 3.81, y_h + 19.05))
    W((x_a, y_h), (x_o1, y_h), inv.pin("6"))
    J(x_o1, y_h)
    U.name(x_o1 + 1.27, y_h, "HEAT_OFF", size=1.0)
    x_r = x_out - 7.62
    J(x_r, y_h)
    hang("R 100k", "R1351", x_r, y_h)
    px, py = inv.pin("1")
    W((px, py), (px + 10.16, py))
    hl_at(px + 10.16, py, "THERM_N", "input", 0)
    ax, ay = inv.pin("3")                   # the second gate: input grounded, output open
    W((ax, ay), (ax + 2.54, ay))
    gnd(ax + 2.54, ay)
    U.S.nc(*inv.pin("4"))
    U.decouple(*inv.pin("5"), ["C 100nF"], ["C1366"], "+3V3", side=+1, pitch=7.62)
    gnd(*inv.pin("2"))


def muxes(x5, y5, dy, y_vb):
    """Both TPS2121s: the main one with IN1 on +5V_BUCK's line from R1311 (its 10 uF and PR1's 33 k hang from it), the
    heaters' one dy below; VBUS_S's trunk down the left of both, from R1312 at y_vb (where VBUS comes in from the USB
    sheet) up to the main mux's IN2.  Returns (the main mux's points, the heaters' mux's points, the trunk's x)."""
    xm = x5 + 82.55
    ym = y5 + 11.43
    x_ml = xm - 16.51
    x_t = x_ml - 22.86
    mm = mux("main", xm, ym, x_t)
    hm = mux("heat", xm, ym + dy, x_t)
    heat_cut(hm)
    x_R = x_t - 12.7
    x_c = x_R - 10.16
    pwrflag(x5 + 5.08, y5)
    flag("+5V_BUCK", x5 + 12.7, y5)
    hang("C 10uF", "C1323", x_c, y5, text="left")
    U.line(y5, [x5, x5 + 5.08, x5 + 12.7, x_c, x_R, mm["i1"][0]])
    # VBUS_S's trunk: each mux's IN2 and OV2, and each one's input capacitor on a stub to the left
    ys = [mm["i2"][1], mm["ov"][1], hm["i2"][1], hm["ov"][1]]
    for r, cref, ckey in ((mm, "C1322", "C 4.7uF"), (hm, "C1365", "C 1uF")):
        yc = r["ov"][1] + 12.7
        W((x_t, yc), (x_t - 7.62, yc))
        hang(ckey, cref, x_t - 7.62, yc, text="left", drop=0)
        ys.append(yc)
    U.vline(x_t, ys + [y_vb])
    return mm, hm, x_t


def buck33(xc, yc):
    """+3V3: the LM61460 (U1305) at 1 MHz from +5V.  +5V's flag on the VIN pins' riser, EN/SYNC up to the input
    capacitors' branch; RT, BIAS and VCC fanned out down the left; SW up to the SW line, CBOOT's 100 nF up to it, RBOOT's
    0 ohm into CBOOT; FB's 100 k and 22 pF from +3V3's flag, 43.2 k down; BIAS takes the output (ISNS_3V3) by a wire
    under the chip.  Then L1302, the output capacitors, U411's 10 mohm (R1321) and +3V3.  Returns the +3V3 node."""
    u = part("LM61460", "U1305", xc, yc, ref_at=(xc + 3.81, yc + 21.59), val_at=(xc + 3.81, yc + 22.86))
    P = u.pin
    x_l, x_r = xc - 17.78, xc + 17.78
    v1, v2 = P("8"), P("12")
    yb = v1[1] - 2.54
    W(v1, (v1[0], yb))
    W(v2, (v2[0], yb))
    W((v1[0], yb), (v2[0], yb))
    y_cb = yc - 19.05
    W((v1[0], yb), (v1[0], y_cb), (v1[0], yc - 24.13))
    flag("+5V", v1[0], yc - 24.13)
    ex, ey = P("7")                                             # EN/SYNC: to +5V (no sync)
    W((ex, ey), (x_l - 2.54, ey), (x_l - 2.54, y_cb))
    xs = [x_l - 12.7 - 10.16 * k for k in range(4)]
    U.line(y_cb, [v1[0], x_l - 2.54] + xs)
    for x, ref, key in zip(xs, ["C1327", "C1328", "C1329", "C1330"], ["C 10uF", "C 10uF", "C 100nF", "C 100nF"]):
        U.down(key, x, y_cb, ref=ref, text="right", fsize=1.0, drop=0)
    rx, ry = P("6")                                             # RT: 13 k
    W((rx, ry), (x_l - 7.62, ry))
    hang("R 13k", "R1319", x_l - 7.62, ry, text="left", drop=0)
    U.name(x_l - 6.35, ry, "B3_RT", size=1.0)
    cx, cy = P("2")                                             # VCC: 1 uF
    W((cx, cy), (x_l - 2.54, cy))
    hang("C 1uF", "C1331", x_l - 2.54, cy, drop=7.62)
    U.name(x_l - 2.54, cy + 7.12, "B3_VCC", size=1.0, rot=90)
    U.pins_bar(u, ["3", "9", "11"], "GND", length=2.54)
    U.S.nc(*P("5"))
    # SW up to the SW line; CBOOT's 100 nF up to it; RBOOT's 0 ohm along RBOOT's row and up into CBOOT's
    sx, sy = P("10")
    y_sw = yc - 16.51
    W((sx, sy), (x_r + 2.54, sy), (x_r + 2.54, y_sw))
    kx, ky = P("14")
    x1, x3 = x_r + 27.94, x_r + 17.78
    t, bm = vs("C 100nF", "C1332", x1, ky - 3.81, flip=True)
    W(t, (x1, y_sw))
    rb_y = P("13")[1]                     # (its name and value side by side under it: CBOOT's row is just above)
    pl = part("R 0", "R1320", x_r + 12.7, rb_y, rot=90, ref_at=(x_r + 9.53, rb_y + 3.81), val_at=(x_r + 17.15, rb_y + 2.03),
              fsize=1.27)
    a, b = sorted(U._pins(pl), key=lambda q: q[0])
    W(P("13"), a)
    W(b, (x3, b[1]), (x3, ky))
    U.line(ky, [kx, x3, x1])
    U.name(x3 + 0.5, ky, "B3_CBOOT", size=1.0)
    U.name(P("13")[0] + 0.5, P("13")[1], "B3_RBOOT", size=1.0)
    U.name(x_r + 3.81, y_sw, "B3_SW", size=1.0)
    # FB: 100 k (on FB's row) and 22 pF (under it) from +3V3's flag, 43.2 k down
    fx, fy = P("4")
    x_fb = x_r + 33.02
    x_fe = x_fb + 12.7
    W((fx, fy), (x_fb, fy))
    U.name(fx + 0.5, fy, "B3_FB", size=1.0)
    a, b = hs("R 100k", "R1322", (x_fb + x_fe) / 2, fy, flip=True)
    W((x_fb, fy), a)
    W(b, (x_fe, fy))
    y_c = fy + 5.08
    a, b = hs("C 22pF", "C1337", (x_fb + x_fe) / 2, y_c, flip=True, above=False)
    W((x_fb, y_c), a)
    W(b, (x_fe, y_c))
    U.vline(x_fb, [fy, y_c])
    U.vline(x_fe, [fy, y_c])
    flag("+3V3", x_fe, fy)
    hang("R 43.2k", "R1323", x_fb, y_c, text="left", drop=0)
    # L, the output line; BIAS's wire from it, down the right, under the chip, up to BIAS
    x_L = x1 + 10.16
    a, b = hs("L2U2", "L1302", x_L, y_sw)
    x_br = x_fe + 10.16
    xo = [x_br + 12.7 * (k + 1) for k in range(4)]
    for x, ref, key in zip(xo, ["C1333", "C1334", "C1335", "C1336"], ["C 1uF", "C 22uF", "C 22uF", "C 22uF"]):
        hang(key, ref, x, y_sw)
    x_pf = xo[-1] + 10.16
    pwrflag(x_pf, y_sw)
    x_h = x_pf + 5.08                                           # ISNS_3V3 leaves for U411 (control sheet)
    W((x_h, y_sw), (x_h, y_sw - 10.16), (x_h + 2.54, y_sw - 10.16))
    hl_at(x_h + 2.54, y_sw - 10.16, "ISNS_3V3", "output", 0)
    a2, b2 = hs("R 0.01 SNS", "R1321", x_h + 12.7, y_sw, flip=True)
    U.line(y_sw, [x_r + 2.54, x1, a[0]])
    U.line(y_sw, [b[0], x_br] + xo + [x_pf, x_h, a2[0]])
    bx, by = P("1")
    y_bias = yc + 25.4
    W((bx, by), (x_l - 5.08, by), (x_l - 5.08, y_bias), (x_br, y_bias), (x_br, y_sw))
    return (b2[0], y_sw)


def core12(xc, yc):
    """+1V2, the FPGA's core: the TLV62569 (U1306) from +3V3, 2.2 uH, 2 x 22 uF, U1309's 10 mohm (R1324), and FB's
    10 k / 10 k taken after it.  Returns (the +1V2 node, the shunt's two ends)."""
    u = part("TLV62569", "U1306", xc, yc, ref_at=(xc - 7.62, yc - 6.35), val_at=(xc + 2.54, yc + 7.62))
    P = u.pin
    x_l, x_r = xc - 12.7, xc + 12.7
    vi, en = P("4"), P("1")
    xb = x_l - 2.54
    W(vi, (xb, vi[1]))
    W(en, (xb, en[1]))
    y_in = yc - 10.16
    U.vline(xb, [en[1], vi[1], y_in, y_in - 5.08])
    flag("+3V3", xb, y_in - 5.08)
    W((xb, y_in), (xb - 7.62, y_in))
    hang("C 10uF", "C1338", xb - 7.62, y_in, text="left", drop=0)
    gnd(*P("2"))
    sx, sy = P("3")
    a, b = hs("L2U2", "L1303", x_r + 10.16, sy)
    W((sx, sy), a)
    U.name(sx + 0.5, sy, "C_SW", size=1.0)
    xc1, xc2 = b[0] + 12.7, b[0] + 25.4
    hang("C 22uF", "C1339", xc1, sy)
    hang("C 22uF", "C1340", xc2, sy)
    xpf = xc2 + 10.16
    pwrflag(xpf, sy)
    a2, b2 = hs("R 0.01 SNS", "R1324", xpf + 15.24, sy, flip=True)
    U.line(sy, [b[0], xc1, xc2, xpf, xpf + 7.62, a2[0]])
    U.name(b[0] + 1.27, sy, "ISNS_1V2")
    x_v = b2[0] + 5.08
    x_f = x_v + 17.78
    pwrflag(x_f, sy)
    U.line(sy, [b2[0], x_v, x_v + 5.08, x_f, x_f + 5.08])
    tp(x_v + 5.08, sy, "TP1304", "+1V2")
    flag("+1V2", x_f + 5.08, sy)
    # FB after the shunt: 10 k from +1V2's drop, 10 k down
    fx, fy = P("5")
    y_fb = yc + 17.78
    x_n = x_r + 20.32
    W((fx, fy), (x_r + 2.54, fy), (x_r + 2.54, y_fb), (x_n, y_fb))
    U.name(x_r + 3.81, y_fb, "C_FB", size=1.0)
    a3, b3 = hs("R 10k", "R1325", x_n + 7.62, y_fb, flip=True, above=False)
    W((x_n, y_fb), a3)
    W(b3, (x_v, y_fb), (x_v, sy))
    hang("R 10k", "R1326", x_n, y_fb, text="left", drop=0)
    return (x_f + 5.08, sy), (xpf + 7.62, sy), (x_v, sy)


LDOS = {    # the two TPS7A9401s: VCCA (U1307) and 2.5 V (U1308), enabled by VCCA's power good
    "vcca": dict(u="U1307", cin="C1341", rnr=("R 8.06k", "R1327"), cnr="C1342", rhi=("R 4.7k", "R1328"),
                 rlo=("R 1.2k", "R1329"), cout="C1343", sh="R1331", isns="ISNS_VCCA", rail="+1V2_VCCA", pre="VA", tp="TP1305",
                 beads=[("FB1301", "+1V2_HTX"), ("FB1302", "+1V2_HRX")]),
    "2v5": dict(u="U1308", cin="C1344", rnr=("R 16.9k TF", "R1332"), cnr="C1345", rhi=("R 10k", "R1333"),
                rlo=("R 1k", "R1334"), cout="C1346", sh="R1335", isns="ISNS_2V5", rail="+2V5", pre="V25", tp="TP1306",
                beads=[("FB1303", "+2V5_AUX"), ("FB1304", "+2V5_AUXA")]),
}


def ldo(which, xc, yc):
    """A TPS7A9401 at (xc, yc): +3V3's flag on the IN pins' bar and its 10 uF; OUT and SNS joined (SNS at the output
    capacitor, before the 50 mohm shunt) up to the output row; FB_PG's divider from the output; NR/SS's resistor and
    4.7 uF; then the shunt, the rail, and its two 120 ohm beads.  Returns a dict of points."""
    d = LDOS[which]
    u = part("TPS7A94", d["u"], xc, yc, ref_at=(xc - 8.89, yc - 10.16), val_at=(xc + 7.62, yc + 12.7))
    P = u.pin
    x_l, x_r = xc - 13.97, xc + 13.97
    xb = x_l - 2.54
    for p in ("1", "2"):
        W(P(p), (xb, P(p)[1]))
    y_in = yc - 13.97
    ys = [P("1")[1], P("2")[1], y_in, y_in - 5.08]
    if which == "vcca":                     # EN_UV on +3V3
        W(P("3"), (xb, P("3")[1]))
        ys.append(P("3")[1])
    U.vline(xb, ys)
    flag("+3V3", xb, y_in - 5.08)
    W((xb, y_in), (xb - 7.62, y_in))
    hang("C 10uF", d["cin"], xb - 7.62, y_in, text="left", drop=0)
    # OUT, OUT, SNS to the output row
    xo = x_r + 2.54
    for p in ("9", "10", "8"):
        W(P(p), (xo, P(p)[1]))
    y_o = yc - 16.51
    U.vline(xo, [P("8")[1], P("10")[1], P("9")[1], y_o])
    x_c = xo + 30.48
    hang("C 10uF", d["cout"], x_c, y_o)
    a, b = hs("R 0.05 SNS", d["sh"], x_c + 17.78, y_o, flip=True)
    # FB_PG: 4.7 k (10 k) from the output row, 1.2 k (1 k) down
    fx, fy = P("5")
    x_fp = x_r + 20.32
    W((fx, fy), (x_fp, fy))
    t, bm = vs(d["rhi"][0], d["rhi"][1], x_fp, (y_o + fy) / 2)
    W((x_fp, y_o), t)
    W(bm, (x_fp, fy))
    hang(d["rlo"][0], d["rlo"][1], x_fp, fy, drop=0)
    U.name(fx + 0.5, fy, d["pre"] + "_FBPG", size=1.0)
    U.line(y_o, [xo, x_fp, x_c, a[0] - 3.81, a[0]])
    U.name(xo + 1.27, y_o, d["isns"])
    # NR/SS: the resistor sets the output (150 uA x R), 4.7 uF beside it
    nx, ny = P("7")
    yn = ny + 2.54
    W((nx, ny), (nx, yn), (nx - 7.62, yn))
    hang(d["rnr"][0], d["rnr"][1], nx, yn, drop=0)
    hang("C 4.7uF", d["cnr"], nx - 7.62, yn, text="left", drop=0)
    U.name(nx - 6.85, yn, d["pre"] + "_NR", size=1.0)
    gx, gy = P("6")
    ex, ey = P("EP")
    W((gx, gy), (gx, yn), (ex, yn), (ex, ey))
    W((ex, yn), (ex + 2.54, yn))
    gnd(ex + 2.54, yn)
    # the rail: its test pad, PWR_FLAG and flag; then the two beads
    x_r1 = b[0] + 7.62
    x_tp, x_pf = x_r1 + 5.08, x_r1 + 17.78
    pwrflag(x_pf, y_o)
    (f1, n1), (f2, n2) = d["beads"]
    a1, b1 = hs("FB120", f1, x_pf + 25.4, y_o, off=1.27)
    U.line(y_o, [b[0], x_r1, x_tp, x_pf, x_pf + 7.62, a1[0]])
    tp(x_tp, y_o, d["tp"], d["rail"])
    flag(d["rail"], x_pf + 7.62, y_o)
    W(b1, (b1[0] + 12.7, y_o))
    pwrflag(b1[0] + 2.54, y_o)
    flag(n1, b1[0] + 12.7, y_o)
    y2 = y_o + 12.7
    a2, b2 = hs("FB120", f2, x_pf + 25.4, y2, off=1.27)
    W((x_r1, y_o), (x_r1, y2), a2)
    W(b2, (b2[0] + 12.7, y2))
    pwrflag(b2[0] + 2.54, y2)
    flag(n2, b2[0] + 12.7, y2)
    return dict(u=u, pg=P("4"), en=P("3"), y_o=y_o, sh=(a, b), xs_minus=x_r1, x_fp=x_fp, sp=a[0] - 3.81)


def ina3221(ref, x, y, a0, cref):
    """An INA3221 at (x, y), its sense inputs facing left (the shunts), its I2C on the right: VS and VPU on +3V3 with
    100 nF, its ground pins to one ground, the alert outputs open.  A0 to `a0` (GND, SNS_SDA or SNS_SCL: the address).
    Returns the part."""
    u = part("INA3221", ref, x, y, ref_at=(x - 7.62, y - 19.05), val_at=(x + 5.08, y + 22.86))
    P = u.pin
    vs_, vp = P("4"), P("16")
    yb = vs_[1] - 2.54
    W(vs_, (vs_[0], yb))
    W(vp, (vp[0], yb))
    W((vs_[0], yb), (vp[0], yb))
    U.decouple(vp[0], yb, ["C 100nF"], [cref], "+3V3", side=+1, pitch=7.62, dy=5.08, fsize=1.27)
    U.gnd_row([P("3"), P("EP")])
    for n in ("8", "9", "10", "13"):
        U.S.nc(*P(n))
    return u


def led(x, y, rref, dref, rail, net):
    """A status LED on `rail` hanging from the node (x, y): 1 k down, along, then the LED (anode up) to ground."""
    _, b = hang("R 1k", rref, x, y, net=None)
    xl = x + 12.7
    t, bm = U.vpart("LED_R", dref, xl, b[1] + 3.81, rot=90, value=rail, text="right", fsize=1.27)
    W(b, (xl, b[1]))
    gnd(*bm)
    U.name(x + 2.54, b[1], net, size=1.0)
    return b


def tp(x, y, ref, value, rise=G):
    """A test pad on a short riser from the node (x, y), its name and what it reads to the right."""
    W((x, y), (x, y - rise))
    part("TP", ref, x, y - rise, value=value, ref_at=(x + 1.9, y - rise - 3.81), val_at=(x + 1.9, y - rise - 2.54),
         fsize=1.27)


def kelvin(plus, minus, pin_p, pin_m, c_p, c_m):
    """An INA3221 channel's two sense wires from a shunt's ends (plus left of minus, both on the shunt's row) to IN+ and
    IN- on the chip's left: IN+'s up to the row 12.7 over the shunt, IN-'s to the row 10.16 over it, each along to its
    own column (c_p, c_m), to its pin's row, and in.  When the pins are above those rows IN+ takes the outer column (the
    left one), when below the inner one: then the two never cross."""
    y = plus[1]
    W(plus, (plus[0], y - 12.7), (c_p, y - 12.7), (c_p, pin_p[1]), pin_p)
    W(minus, (minus[0], y - 10.16), (c_m, y - 10.16), (c_m, pin_m[1]), pin_m)


ORDER = ["BUCK5_PG", "VBUS", "ISNS_5V", "ISNS_3V3", "ISNS_DLY", "PWR_ST", "SNS_SCL", "SNS_SDA", "THERM_N"]   # (rp16: THERM_N)



# ---- the notes (the design's record; each beside its block) ----------------------------------------------------------
N_INPUT = ("J1301 is an XT30 (Jason, 2026-11-25), right-angle PCB male: pad 2 + and pad 1 -, as KiCad's AMASS footprint marks them; the silkscreen says so beside it.  The 8 A fuse (Littelfuse 437) is the last resort.  SMBJ28CA, "
     "bidirectional, ahead of the reverse-polarity FET (the LM7480 data sheet: a unidirectional TVS there would carry a "
     "reversed battery): 28 V standoff (6S full is 25.2 V), 45.4 V clamp.  LM74800 (TI; datasheets/lm7480.pdf): Q1301 "
     "the ideal diode (reverse polarity to -65 V, reverse current blocked), Q1302 the load switch, drains together on "
     "VS.  HGATE rises at 55 uA / 10 nF: about 0.4 A into +VIN's 70 uF for 5 ms at 26 V.  OV: 220 k / 10 k, off above "
     "28.3 V (27.5-29.1 V).  EN/UVLO: 39 k / 10 k, on above 6.0 V.  Its exposed pad (RTN) floats, as its data sheet "
     "says.  The electrolytic sits after Q1301: never reversed.")
N_BUCK = ("LM76005 (TI; datasheets/lm76005.pdf; the coordinator's choice, 2026-11-25: 60 V operating, 65 V "
     "absolute, so a transient on the drone's bus does not rely on the LM74800's cut-off).  Table 8-1's row for 5 V at "
     "400 kHz: 6.8 uH, 180 uF out, 100 k / 24.9 k (VFB 1.006 V: 5.05 V).  RT 100 k: 398 kHz.  L: Vishay IHLP-4040 "
     "6.8 uH, 13.5 A saturation: the peak is 3.3 A (2.55 A, the budget's maximum without the heaters, which have their "
     "own buck, plus half of 1.5 A of ripple at 26 V), 4.1 x, and above the LM76005's 7.8 A high-side limit as 8.2.2.5 "
     "asks.  Out: 220 uF polymer (21 mohm) and 2 x 47 uF "
     "X7R, about 280 uF in use (equation 20 asks 115 uF for a 2.6 A step within 0.15 V; under the 800 uF limit); CFF 47 pF "
     "(its example).  In: 2 x 4.7 uF 50 V and 2 x 100 nF (the TVS clamps at 45 V, the LM74800 cuts off above 29 V).  "
     "Soft start 22 nF: 11 ms.  CBOOT 470 nF, VCC 2.2 uF, BIAS from the output with 1 uF.  SYNC/MODE high from VCC "
     "through 100 k: forced PWM, a fixed frequency for the RF side.  EN tied to PVIN (the LM74800 holds the UVLO).  "
     "PGOOD (open drain) pulled up from the buck's own output, 56 k over 100 k: 3.2 V when good, 0 V when out or off "
     "(an unpowered LM76005 cannot pull it down): BUCK5_PG to an FPGA ball.  Pins 7 and 23 float; 19 and 27-30 go to "
     "ground copper.  The INA226 reads the drone's voltage and current (10 mohm: 0.25 mA a step).")
N_HEATBUCK = ("The heaters' 5 V (coordinator, 2026-11-25: the heaters' 7.2 W stays, so they get their own "
     "buck): a second LM76005, the main one's circuit part for part (398 kHz, IHLP-4040 6.8 uH, 220 uF polymer + 2 x "
     "47 uF, 22 nF soft start, forced PWM), from +VIN_BUCK (after the INA226's shunt: the drone's whole current is "
     "still read there).  2.0 A of its 5 A (2.5 x).  EN from the main buck's power good (BUCK5_PG, 3.2 V when good; "
     "its threshold 1.2 V): it starts once the board's 5 V is in regulation, and stops with it.  Its own PGOOD is "
     "not used: the INA226 at 0x46 reads +5V_HEAT.  Placed apart from U1303 (each on its own copper).")
N_MUX = ("TPS2121 (TI; datasheets/tps2121.pdf): IN1, the drone buck, has priority whenever it is above "
     "4.56 V (PR1: 33 k / 10 k against 1.06 V); otherwise IN2, USB-C.  IN2 is cut off above 6.04 V (OV2: 47 k / 10 k), "
     "so a source that offers more than 5 V does no harm.  Current limit 18.7 k: 4.6-5.8 A, above the board's 3.7 A worst case (its continuous rating is 4.5 A).  ST (open drain, 10 k "
     "up) tells the FPGA which source is on (PWR_ST).  VBUS carries 5.7 uF (C1322 and, at the heaters' mux, C1365; USB "
     "allows 10 uF).  On USB alone the board takes up to 2.6 A without the heaters (docs/POWER_BUDGET.md): a 3 A USB-C "
     "charger, not a computer's port.  The heaters are not on +5V: they have their own mux below.")
N_HEATMUX = ("The heaters (up to 2.0 A: the pMCU's 9 W HEATER_MAX_MW cap at 4.5 V; four groups at %s without it) leave the "
     "main mux, which now carries at most 2.6 A of its 4.5 A (1.7 x).  Their own TPS2121, wired as U1304: their own buck's "
     "+5V_HEAT_BUCK first (PR1 33 k / 10 k), USB-C's VBUS_S otherwise (OV2 47 k / 10 k), current limit 31.6 k: 3.0-4.0 A.  "
     "IN2 is taken after VBUS's 50 mohm, so the INA3221 0x42 channel 1 still sees all of USB's current (the "
     "firmware's USB limiter).  +5V_HEAT's own 20 mohm and INA226 (0x46: A1 to VS, A0 to SDA) read the heaters "
     "alone; the INA3221 0x41 channel 1 now reads +5V without them.  THERM_N low cuts +5V_HEAT (rp16): any TMP117 "
     "over its limit, or the pMCU disarmed (HEAT_ARM low: blank, in reset or in its bootloader), raises HEAT_OFF "
     "(U1314) onto OV1 and, through D1304, OV2, so both inputs are off and the output is Hi-Z: a shorted pass "
     "device cannot run on.  Off within microseconds of THERM_N falling; back on through the 10 nF soft start, a few "
     "ms after it rises.")
N_33 = ("+3V3: the second LM61460, its Table 9-2 row for 3.3 V at 1 MHz (RT 13 k, 2.2 uH, 100 k / 43.2 k: "
     "3.315 V, 22 pF, 3 x 22 uF), the feedback taken after U411's 10 mohm so +3V3 itself is regulated; up to 2.2 A of "
     "its 6 A.  +1V2: TLV62569 (ECP5-2ADC-2DAC's core regulator), 10 k / 10 k: 1.20 V after its shunt, up to 1.0 A of "
     "2 A.  Both run from rails that are up first, so VCCIO8 (+3V3) leads VCC, as DS FPGA-DS-02012 3.5 asks.")
N_VCCA = ("VCCA: a TPS7A9401 of its own (TN-02038 2.3.2: \"VCCA quiet and isolated\"), 8.06 k on NR/SS: "
     "1.209 V; SNS at its output capacitor, before the 50 mohm shunt (its 15 mV is designed drop), and no bead (its drop "
     "would eat the +-3 %: DS FPGA-DS-02012 Table 3.2, 1.164-1.236 V); about 0.31 A at most (3 channels at 5 Gb/s, Table 3.10).  VCCHTX and VCCHRX hang from it through "
     "120 ohm beads (TN-02038 Figure 3.1).  +2V5: the same regulator, 16.9 k (2.535 V), held off by EN_UV until VCCA's "
     "power good rises (10 k up): VCCA before VCCAUXA (DS 3.5).  VCCAUX and VCCAUXA through 120 ohm beads.")
N_MON = ("INA3221 0x42 (A0 to SDA): VBUS, +1V2, +1V2_VCCA.  0x43 (A0 to SCL): +2V5, +5V_BUCK, +3V3_DLY.  "
     "The pod's U410 (0x40) and U411 (0x41) are on the control sheet; U411 reads +5V and +3V3 through the shunts drawn "
     "here (ISNS_5V, ISNS_3V3).  Every bus voltage is read at IN-, the rail itself (docs/INTERFACES.md 4).")


def build(S):
    """The sheet (A1): three bands.  Top: the drone's input, the main 5 V buck, the main mux, left to right.  Middle: the
    heaters' buck and mux under them.  Between the middle and the bottom bands, the sensors' I2C (two rails from the
    left edge) and VBUS_S's trunk.  Bottom: +3V3's buck, the FPGA's rails stacked (core, VCCA, 2.5 V), and the two
    INA3221s that read them."""
    U.begin(S, ref_base=1300)
    HL.clear()
    title(20, 18, "Power: the drone's 7-26 V, its protection, 5 V, USB-C, 3.3 V, the FPGA's rails in order, every "
          "rail measured", size=3.0)
    (xb, yb), sda1, scl1 = drone_input(17.78, 58.42)
    XB, YB, DY = 340.36, 78.74, 83.82
    title(XB - 76.2, YB - 48.26, "5 V: the main LM76005 (60 V, 400 kHz, 5.05 V), the heaters' one under it, started by "
          "its power good", size=1.6)
    (x5, y5), (xh, yh), sns5 = bucks(XB, YB, DY)
    W((xh, yh), (xh + 12.7, yh))
    pwrflag(xh, yh)
    flag("+5V_HEAT_BUCK", xh + 12.7, yh)
    Y_TR, Y_SDA, Y_SCL = 246.38, 251.46, 256.54
    mm, hm, x_t = muxes(x5, y5, DY, Y_TR)
    # ---------------------------------------------------------------- the bottom band
    x3 = buck33(81.28, 330.2)
    U.line(x3[1], [x3[0], x3[0] + 7.62, x3[0] + 15.24, x3[0] + 30.48, x3[0] + 45.72])
    pwrflag(x3[0] + 7.62, x3[1])
    led(x3[0] + 15.24, x3[1], "R1350", "D1303", "+3V3", "LED_3V3")
    tp(x3[0] + 30.48, x3[1], "TP1303", "+3V3")
    flag("+3V3", x3[0] + 45.72, x3[1])
    XS = 320.04                                                 # the FPGA's rails, stacked
    c12, s12p, s12m = core12(XS, 302.26)
    va = ldo("vcca", XS, 375.92)
    v25 = ldo("2v5", XS, 459.74)
    # VCCA's power good: 10 k up, down under U1307 and into U1308's EN_UV (VCCA before VCCAUXA)
    gx, gy = va["pg"]
    x_pg = gx + 10.16
    y_pgr = va["u"].y + 33.02
    ex, ey = v25["en"]
    x_pgl = ex - 26.67
    W((gx, gy), (x_pg, gy), (x_pg, y_pgr), (x_pgl, y_pgr), (x_pgl, ey), (ex, ey))
    stand("R 10k", "R1330", x_pg, gy, "+3V3")
    U.name(x_pgl + 1.27, y_pgr, "VCCA_PG")
    U.S.nc(*v25["pg"])
    # the INA3221s
    XI = 500.38
    u09 = ina3221("U1309", XI, 302.26, "SNS_SDA", "C1363")
    u10 = ina3221("U1310", XI, 421.64, "SNS_SCL", "C1364")
    # U1309 channel 2: +1V2 (from above: IN+ takes the inner column)
    kelvin(s12p, s12m, u09.pin("15"), u09.pin("14"), 447.04, 441.96)
    # channel 3: VCCA (from below: IN+ the outer column)
    a, b = va["sh"]
    kelvin((va["sp"], va["y_o"]), (va["xs_minus"], va["y_o"]), u09.pin("2"), u09.pin("1"), 452.12, 457.2)
    # U1310 channel 1: +2V5, from below and round into the pins from above (channels 2 and 3 are names and flags)
    ip, im = u10.pin("12"), u10.pin("11")
    W((v25["sp"], v25["y_o"]), (v25["sp"], ip[1] - 5.08), (452.12, ip[1] - 5.08), (452.12, ip[1]), ip)
    W((v25["xs_minus"], v25["y_o"]), (v25["xs_minus"], ip[1] - 2.54), (447.04, ip[1] - 2.54), (447.04, im[1]), im)
    # channel 2: the main buck's shunt, by name (it is at the top of the sheet); channel 3: the delay chip's, off-sheet
    p2, m2 = u10.pin("15"), u10.pin("14")
    W(p2, (p2[0] - 15.24, p2[1]))
    U.name(p2[0] - 15.24, p2[1], "ISNS_5V_BUCK", size=1.0)
    W(m2, (m2[0] - 27.94, m2[1]))
    flag("+5V_BUCK", m2[0] - 27.94, m2[1])
    p3, m3 = u10.pin("2"), u10.pin("1")
    W(p3, (p3[0] - 5.08, p3[1]))
    hl_at(p3[0] - 5.08, p3[1], "ISNS_DLY", "input", 180)
    W(m3, (m3[0] - 27.94, m3[1]))
    flag("+3V3_DLY", m3[0] - 27.94, m3[1])
    # VBUS in from the USB sheet, R1312 (50 mohm, U1309 channel 1), VBUS_S's trunk up to the muxes
    y_r = 279.4
    xr = 461.01
    a, b = hs("R 0.05 SNS", "R1312", xr, y_r)
    W((a[0] - 7.62, y_r), a)
    hl_at(a[0] - 7.62, y_r, "VBUS", "input", 180)
    x_s = b[0] + 2.54
    W(b, (x_s, y_r))
    ip, im = u09.pin("12"), u09.pin("11")
    W((a[0] - 2.54, y_r), (a[0] - 2.54, ip[1]), ip)             # (VBUS's and VBUS_S's sense wires cross once)
    W((x_s, y_r), (x_s, im[1]), im)
    U.vline(x_s, [y_r, y_r - 5.08, Y_TR])
    U.line(Y_TR, [x_s, x_s + 5.08, x_t])
    pwrflag(x_s + 5.08, Y_TR)
    U.name(x_s + 7.62, Y_TR, "VBUS_S")
    W((x_s, y_r - 5.08), (x_s + 5.08, y_r - 5.08))
    tp(x_s + 5.08, y_r - 5.08, "TP1307", "VBUS_S")
    # the sensors' I2C: two rails from the left edge, every monitor tapping them
    W((22.86, Y_SDA), (hm["a0"][0], Y_SDA))
    W((22.86, Y_SCL), (hm["scl"][0], Y_SCL))
    hl_at(22.86, Y_SCL, "SNS_SCL", "input", 180)
    hl_at(22.86, Y_SDA, "SNS_SDA", "bidirectional", 180)
    for pt, y in ((sda1, Y_SDA), (scl1, Y_SCL), (hm["sda"], Y_SDA), (hm["scl"], Y_SCL), (hm["a0"], Y_SDA)):
        W(pt, (pt[0], y))
    for u, c0, a0y in ((u09, 5.08, Y_SDA), (u10, 12.7, Y_SCL)):   # right, then up: lower pins further out
        for n, dc, y in (("7", 0.0, Y_SDA), ("6", 2.54, Y_SCL), ("5", 5.08, a0y)):
            px, py = u.pin(n)
            W((px, py), (px + c0 + dc, py), (px + c0 + dc, y))
    fs = "0.60 A, 2.4 A," if os.environ.get("DRONECHIRP_HEATER") == "1r2" else "0.50 A, 2.0 A,"   # sch_heat.py's strings

    # ---------------------------------------------------------------- titles and notes, beside what they describe
    title(mm["i1"][0] - 80.01, 30.48, "The ideal-diode muxes (TPS2121): the 5 V buck first, USB-C's VBUS when it is absent; the "
          "heaters' own under it, measured (INA226 0x46)", size=1.6)
    title(17.78, 292.1, "+3V3: the LM61460 at 1 MHz from +5V (U411 reads it through R1321)", size=1.6)
    title(XS - 33.02, 269.24, "The FPGA's rails: the core's +1V2 (TLV62569), VCCA, then 2.5 V (TPS7A9401) once VCCA is good",
          size=1.6)
    title(548.64, 289.56, "Monitors on the sensors' I2C bus: INA3221 0x42 and 0x43", size=1.6)
    U.S.text(30.48, Y_SDA - 1.27, "the sensors' I2C bus (the pMCU reads every monitor on it)", size=1.27)
    note(22.86, 160.02, N_INPUT, cols=84, size=1.27)
    note(269.24, 196.85, N_BUCK, cols=92, size=1.27)
    note(386.08, 196.85, N_HEATBUCK, cols=70, size=1.27)
    note(698.5, 40.64, N_MUX, cols=62, size=1.27)
    note(698.5, 124.46, N_HEATMUX % (fs,), cols=62, size=1.27)
    note(22.86, 370.84, N_33, cols=84, size=1.27)
    note(287.02, 500.38, N_VCCA, cols=84, size=1.27)
    note(548.64, 294.64, N_MON, cols=60, size=1.27)
    for (x_, y_, n_, s_, r_) in sorted(HL, key=lambda h: ORDER.index(h[2])):
        U.S.hlabel(x_, y_, n_, shape=s_, rot=r_)
