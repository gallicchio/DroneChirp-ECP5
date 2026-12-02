"""The Ethernet sheet: an RTL8211FI-CG gigabit PHY on RGMII and an RJ45 with its magnetics (Hanrun HR911130A).  Ported
from ECP5-2ADC-2DAC's gen/sheet_eth.py (whose PHY and RGMII worked on its rev A: 858 Mbit/s, no packet lost), with an
integrated-magnetics jack in place of its G2406S and plain jack.  References 11xx.

Straps (Realtek's data sheet, 7.8; sampled at reset, while the FPGA may still be configuring with its I/O pulled down,
so every strap that must read 1 has its own 4.7 k, CLAUDE_PCB.md section 4):
  * RXD3/PHYAD0 = 1 (4.7 k up): PHY address 1 (as on ECP5-2ADC-2DAC).
  * RXD1/TXDLY = 1 and RXD0/RXDLY = 1 (4.7 k up): both 2 ns RGMII delays inside the PHY.
  * LED0/CFG_EXT = 1 (4.7 k up: the I/O pads on an external 3.3 V at DVDD_RG); LED1/CFG_LDO0 = 0 and LED2/CFG_LDO1 = 0
    (4.7 k down): 3.3 V pads.  LED1 and LED2 drive the jack's two LEDs (active high, through 1 k).
22 ohm in series on every RGMII line, at its driver: TX's at the FPGA end in layout (drawn here beside the label), RX's
at the PHY.

The drawing (docs/SCHEMATIC_STYLE.md; redrawn 2026-12-01 after the heat sheet): the FPGA's side at the left edge, the
PHY in the middle, the jack at the right.  The PHY's left pins fan out downward, each line to its own row (the lower a
pin, the nearer the PHY its line turns down), the rows far enough apart for a strap's pull-up to stand on its line:
RGMII TX, RX, the management lines; XTAL_IN and XTAL_OUT turn down nearest the PHY, to the crystal under it.  The eight
MDI lines run straight across to the jack (its pins in the PHY's order and pitch).  LED0-2, REG_OUT and RSET fan out
downward on the right in the same way.  The supply pins along the top fan out to the right, one column each, each
column with its 100 nF where it meets its rail: +3V3_ETH from the bead at the left, then +1V0_PHY.  The one crossing
is the circuit's: LED1 drives the jack's lower LED pin and LED2 its upper one.  Nothing is joined by a net name.
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import sch_util as U
from sch_util import part, gnd, flag, W, J, note, title, down, up, hier

# ---- where things are (mm, on the 1.27 grid) ------------------------------------------------------------------------
XP, YP = 177.8, 93.98                  # the PHY
XL, XR = XP - 22.86, XP + 22.86        # its left and right pin ends
YT = YP - 34.29                        # its top (supply) pin ends
XH = 25.4                              # the hierarchical labels at the left edge
X_TXR = 43.18                          # the TX lines' 22 ohm (beside the labels: at the FPGA on the board)
X_RXR = 66.04                          # the RX lines' 22 ohm and RST_N's 330 ohm (at the PHY on the board)
X_PU = 88.9                            # the left side's pull-ups
XJ, YJ = XP + 116.84, YP - 7.62        # the jack (its MDI0+ level with the PHY's MDIP0)
XJL = XJ - 16.51                       # its left pin ends
Y_RAIL = YT - 30.48                    # the supply rails over the PHY


def rs(key, ref, xc, y, pin1="left", above=True, off=0.0, **kw):
    """A two-pin part lying on the row y with its pin 1 on the side asked for, its name and value stacked above it (or
    below; `off` further out, for a fat body).  Returns (left end, right end)."""
    ra, va = ((xc, y - 5.08 - off), (xc, y - 3.81 - off)) if above else ((xc, y + 3.81 + off), (xc, y + 5.08 + off))
    pl = part(key, ref, xc, y, rot=90 if pin1 == "left" else 270, ref_at=ra, val_at=va, fsize=1.27,
              justify="center", **kw)
    a, b = sorted(U._pins(pl), key=lambda q: q[0])
    return a, b


# the PHY's left pins, top to bottom, and the row each one's line runs on: 10.16 apart (a 22 ohm's name and value
# nearer its own line than the one above), 16.51 above a line with a pull-up standing on it
LEFT = [("TXC", YP - 26.67), ("TXCTL", YP - 16.51), ("TXD0", YP - 6.35), ("TXD1", YP + 3.81), ("TXD2", YP + 13.97),
        ("TXD3", YP + 24.13),
        ("RXC/PHYAD1", YP + 34.29), ("RXCTL/PHYAD2", YP + 44.45), ("RXD0/RXDLY", YP + 60.96), ("RXD1/TXDLY", YP + 77.47),
        ("RXD2/PLLOFF", YP + 87.63), ("RXD3/PHYAD0", YP + 104.14),
        ("MDC", YP + 111.76), ("MDIO", YP + 128.27), ("INTB/PMEB", YP + 144.78), ("PHYRSTB", YP + 161.29)]
ROW = dict(LEFT)
X_XO, X_XI = XL - 2.54, XL - 17.78     # XTAL_OUT's and XTAL_IN's columns: the crystal between them
# the column each line turns down in: PHYRSTB's nearest the PHY (left of the crystal), TXCTL's furthest; TXC's straight
COL = {nm: X_XI - 12.7 - 2.54 * k for k, (nm, y) in enumerate(reversed(LEFT[1:]))}
COL["TXC"] = None


def left_line(u, name):
    """From the PHY's pin `name` out to its column and down it to its row.  Returns the row's y and where on it the
    line arrives."""
    px, py = u.pin(U.pin_named("RTL8211F", name))
    y, xc = ROW[name], COL[name]
    if xc is None:
        return y, px
    W((px, py), (xc, py), (xc, y))
    return y, xc


def rgmii(u):
    """The twelve RGMII lines, 22 ohm on each: TX in from the FPGA (pin 1 at the FPGA), RX out to it (pin 1 at the PHY);
    the three RX straps' 4.7 k up on the PHY's side."""
    for nm, net, ref in (("TXC", "ETH_TXC", "R1101"), ("TXCTL", "ETH_TX_CTL", "R1102"), ("TXD0", "ETH_TXD0", "R1103"),
                         ("TXD1", "ETH_TXD1", "R1104"), ("TXD2", "ETH_TXD2", "R1105"), ("TXD3", "ETH_TXD3", "R1106")):
        y, x0 = left_line(u, nm)
        a, b = rs("R 22", ref, X_TXR, y, pin1="left")
        W((x0, y), b)
        W(a, (XH, y))
        U.name(b[0] + 1.27, y, "PHY_" + net[4:])
    for nm, net, ref, pu in (("RXC/PHYAD1", "ETH_RXC", "R1107", None), ("RXCTL/PHYAD2", "ETH_RX_CTL", "R1108", None),
                             ("RXD0/RXDLY", "ETH_RXD0", "R1109", "R1115"), ("RXD1/TXDLY", "ETH_RXD1", "R1110", "R1114"),
                             ("RXD2/PLLOFF", "ETH_RXD2", "R1111", None), ("RXD3/PHYAD0", "ETH_RXD3", "R1112", "R1113")):
        y, x0 = left_line(u, nm)
        a, b = rs("R 22", ref, X_RXR, y, pin1="right")
        W((x0, y), b)
        W(a, (XH, y))
        U.name(b[0] + 1.27, y, "PHY_" + net[4:])
        if pu:                                             # the strap: 4.7 k up (RXDLY, TXDLY, PHYAD0 = 1)
            J(X_PU, y)
            up("R 4.7k", X_PU, y, "+3V3_ETH", ref=pu, fsize=1.27)


def management(u):
    """MDC, MDIO (4.7 k up), INTB (open drain, 4.7 k up) and the reset (330 ohm from the FPGA, 4.7 k up, 1 uF down)."""
    y, x0 = left_line(u, "MDC")
    W((x0, y), (XH, y))
    for nm, ref in (("MDIO", "R1119"), ("INTB/PMEB", "R1120")):
        y, x0 = left_line(u, nm)
        W((x0, y), (XH, y))
        J(X_PU, y)
        up("R 4.7k", X_PU, y, "+3V3_ETH", ref=ref, fsize=1.27)
    y, x0 = left_line(u, "PHYRSTB")
    a, b = rs("R 330", "R1121", X_RXR, y, pin1="left")
    W((x0, y), b)
    W(a, (XH, y))
    U.name(b[0] + 1.27, y, "PHY_RST_N")
    J(X_PU, y)
    up("R 4.7k", X_PU, y, "+3V3_ETH", ref="R1122", fsize=1.27)
    J(X_PU + 7.62, y)
    down("C 1uF", X_PU + 7.62, y, ref="C1101", fsize=1.27)


def labels():
    """The lines' hierarchical labels at the left edge, in the order the sheet first drew them (the root's sheet pins
    follow that order)."""
    for net, nm, shape in (("ETH_TXC", "TXC", "input"), ("ETH_TX_CTL", "TXCTL", "input"), ("ETH_TXD0", "TXD0", "input"),
                           ("ETH_TXD1", "TXD1", "input"), ("ETH_TXD2", "TXD2", "input"), ("ETH_TXD3", "TXD3", "input"),
                           ("ETH_RXC", "RXC/PHYAD1", "output"), ("ETH_RX_CTL", "RXCTL/PHYAD2", "output"),
                           ("ETH_RXD0", "RXD0/RXDLY", "output"), ("ETH_RXD1", "RXD1/TXDLY", "output"),
                           ("ETH_RXD2", "RXD2/PLLOFF", "output"), ("ETH_RXD3", "RXD3/PHYAD0", "output"),
                           ("ETH_MDC", "MDC", "input"), ("ETH_MDIO", "MDIO", "bidirectional"),
                           ("ETH_RST_N", "PHYRSTB", "input"), ("ETH_INT_N", "INTB/PMEB", "output")):
        hier(XH, ROW[nm], net, shape, 180)


def crystal(u):
    """The 25 MHz crystal under the PHY: XTAL_IN's line to its pin 1 (left), XTAL_OUT's to pin 3; 18 pF to ground at
    each; CLKOUT unused."""
    yc = YP + 45.72
    xc = (X_XI + X_XO) / 2
    y = part("XTAL25", "Y1101", xc, yc, value="25MHz", ref_at=(xc - 3.81, yc - 6.35), val_at=(xc - 3.81, yc - 5.08))
    for nm, x, cref, side in (("XTAL_IN", X_XI, "C1103", "left"), ("XTAL_OUT", X_XO, "C1104", "right")):
        px, py = u.pin(U.pin_named("RTL8211F", nm))
        W((px, py), (x, py), (x, yc))
        W((x, yc), y.pin("1" if nm == "XTAL_IN" else "3"))
        J(x, yc)
        down("C 18pF", x, yc, ref=cref, text=side, drop=5.08, fsize=1.27)
    gnd(*y.pin("2"))
    U.name(X_XI + 1.27, u.pin("36")[1], "PHY_XI")
    U.name(X_XO, yc - 5.08, "PHY_XO", rot=90)
    U.S.nc(*u.pin("35"))


def supplies(u):
    """The eight supply pins fan out to the right, one column each, every column with its 100 nF where it meets its
    rail; DVDD33's column has the switcher's 10 uF too.  +3V3_ETH comes from +3V3 through the bead at the left."""
    pins = [("11", "+3V3_ETH", ["C1107"]), ("40", "+3V3_ETH", ["C1108"]), ("29", "+3V3_ETH", ["C1109", "C1105"]),
            ("28", "+3V3_ETH", ["C1110"]), ("3", "+1V0_PHY", ["C1112"]), ("8", "+1V0_PHY", ["C1113"]),
            ("38", "+1V0_PHY", ["C1114"]), ("21", "+1V0_PHY", ["C1115"])]
    widths = [17.78, 15.24, 27.94, 15.24, 15.24, 15.24, 15.24]
    xcol = u.pin("11")[0]
    rails = {"+3V3_ETH": [], "+1V0_PHY": []}
    for k, (n, rail, caps) in enumerate(pins):
        px, py = u.pin(n)
        if k:
            h = YT - 2.54 * (8 - k)                       # the outermost pin turns lowest and goes furthest
            W((px, py), (px, h), (xcol, h), (xcol, Y_RAIL))
        else:
            W((px, py), (xcol, Y_RAIL))
        rails[rail].append(xcol)
        offs = [7.62] if k == 0 else [5.08, 17.78][:len(caps)]
        for ref, dx in zip(caps, offs):
            down("C 10uF" if ref == "C1105" else "C 100nF", xcol + dx, Y_RAIL, ref=ref, drop=0, fsize=1.27)
            rails[rail].append(xcol + dx)
        if k < 7:
            xcol += widths[k]
    # +3V3_ETH: +3V3 through the 600 ohm bead, the rail's flag, 10 uF and the ERC's PWR_FLAG at its output, then the rail
    xb = rails["+3V3_ETH"][0] - 35.56
    a, b = rs("FB600", "FB1101", xb, Y_RAIL, pin1="left", above=False, off=1.27)
    W(a, (a[0] - 2.54, Y_RAIL))
    flag("+3V3", a[0] - 2.54, Y_RAIL)
    xfl, xc6, xpf = b[0] + 5.08, b[0] + 12.7, b[0] + 25.4
    W(b, (xfl, Y_RAIL))
    flag("+3V3_ETH", xfl, Y_RAIL)
    down("C 10uF", xc6, Y_RAIL, ref="C1106", drop=0, fsize=1.27)
    U.pwr_flag(xpf, Y_RAIL - 5.08)
    W((xpf, Y_RAIL - 5.08), (xpf, Y_RAIL))
    xs = [xfl, xc6, xpf] + rails["+3V3_ETH"]
    U.line(Y_RAIL, xs)
    for x in xs[:-1]:
        J(x, Y_RAIL)
    # +1V0_PHY: its flag at the rail's left end (the rail comes from REG_OUT's inductor, below right)
    xs = rails["+1V0_PHY"]
    x0 = xs[0] - 2.54
    U.line(Y_RAIL, [x0] + xs)
    for x in xs[:-1]:
        J(x, Y_RAIL)
    flag("+1V0_PHY", x0, Y_RAIL)


def right_side(u):
    """The MDI lines straight across to the jack; LED0-2, REG_OUT and RSET fanned out downward: LED0's strap up, LED1
    and LED2 down (each 4.7 k) and on through 1 k to the jack's LEDs, REG_OUT through 2.2 uH to +1V0_PHY, RSET 2.49 k
    down.  The jack's centre taps to ground through 100 nF; its LED cathodes, Bob Smith termination and shield to
    ground."""
    jk = part("HR911130A", "J1101", XJ, YJ, value="RJ45 GbE", ref_at=(XJ - 11.43, YJ - 25.4),
              val_at=(XJ - 11.43, YJ - 24.13))
    pin = lambda nm: u.pin(U.pin_named("RTL8211F", nm))
    jp = lambda nm: jk.pin(U.pin_named("HR911130A", nm))
    for pp, jn in (("MDIP0", "MDI0+"), ("MDIN0", "MDI0-"), ("MDIP1", "MDI1+"), ("MDIN1", "MDI1-"), ("MDIP2", "MDI2+"),
                   ("MDIN2", "MDI2-"), ("MDIP3", "MDI3+"), ("MDIN3", "MDI3-")):
        a, b = pin(pp), jp(jn)
        assert abs(a[1] - b[1]) < 0.01, "PHY and jack out of line"
        W(a, b)
        U.name(XR + 1.27, a[1], "MDI%s_%s" % (pp[-1], pp[3]), size=1.0)
    # the jack's grounds: BS and the shield on the right, the LED cathodes on the left
    U.gnd_bar([jp("BS"), jk.pin("SH1"), jk.pin("SH2")], side=+1, dx=2.54)
    U.gnd_bar([jp("LEDG_K"), jp("LEDY_K")], side=-1, dx=2.54)
    # the centre taps: 100 nF to ground
    tx, ty = jp("TCT")
    xt = XJL - 16.51
    W((tx, ty), (xt, ty))
    down("C 100nF", xt, ty, ref="C1102", text="left", fsize=1.27)
    U.name(xt + 1.27, ty, "ETH_TCT")
    # RSET: 2.49 k down
    rx_, ry_ = pin("RSET")
    xr = XR + 12.7
    W((rx_, ry_), (xr, ry_))
    down("R 2.49k", xr, ry_, ref="R1125", text="left", fsize=1.27)
    U.name(XR + 1.27, ry_, "PHY_RSET", size=1.0)
    # the fan: REG_OUT nearest the PHY and lowest, then LED2, LED1, LED0
    rows = {}
    for nm, col, y in (("REG_OUT", XR + 17.78, YP + 62.23), ("LED2/CFG_LDO1", XR + 20.32, YP + 44.45),
                       ("LED1/CFG_LDO0", XR + 22.86, YP + 26.67), ("LED0/CFG_EXT", XR + 25.4, YP + 19.05)):
        px, py = pin(nm)
        W((px, py), (col, py), (col, y))
        rows[nm] = (col, y)
    # LED0: the CFG_EXT strap, 4.7 k up
    col, y = rows["LED0/CFG_EXT"]
    W((col, y), (XR + 38.1, y))
    up("R 4.7k", XR + 38.1, y, "+3V3_ETH", ref="R1116", fsize=1.27)
    U.name(col + 1.27, y, "PHY_LED0")
    # LED1 (100M, the yellow LED) and LED2 (1000M, green): the CFG_LDO straps 4.7 k down, then 1 k to the jack.  LED2's
    # way up to its pin (the upper one) crosses LED1's row: the jack has its LEDs the other way round from the PHY
    xa, xb = XJL - 8.89, XJL - 6.35
    for nm, pd, rser, net, xcol, jn in (("LED1/CFG_LDO0", "R1117", "R1123", "ETH_LEDY_A", xb, "LEDY_A"),
                                        ("LED2/CFG_LDO1", "R1118", "R1124", "ETH_LEDG_A", xa, "LEDG_A")):
        col, y = rows[nm]
        J(XR + 30.48, y)
        down("R 4.7k", XR + 30.48, y, ref=pd, fsize=1.27)
        a, b = rs("R 1k", rser, XR + 50.8, y, pin1="left")
        W((col, y), a)
        jx, jy = jp(jn)
        W(b, (xcol, y), (xcol, jy), (jx, jy))
        U.name(XR + 33.02, y, "PHY_LED%s" % nm[3])
        U.name(b[0] + 1.27, y, net)
    # REG_OUT: 2.2 uH (pin 1 on +1V0_PHY) to the 1.0 V rail, 10 uF and the ERC's PWR_FLAG there
    col, y = rows["REG_OUT"]
    a, b = rs("L2U2", "L1101", XR + 40.64, y, pin1="right")
    W((col, y), a)
    U.name(col + 1.27, y, "PHY_REG_OUT")
    xn, xf = b[0] + 7.62, b[0] + 15.24
    W(b, (xn, y), (xf, y))
    J(xn, y)
    down("C 10uF", xn, y, ref="C1111", fsize=1.27)
    flag("+1V0_PHY", xf, y)
    U.pwr_flag(xn, y - 7.62)
    W((xn, y - 7.62), (xn, y))


def build(S):
    U.begin(S, ref_base=1100)
    title(20, 18, "Ethernet: RTL8211FI-CG gigabit PHY (RGMII, 3.3 V) and an RJ45 with magnetics", size=3.0)
    u = part("RTL8211F", "U1101", XP, YP, ref_at=(XP + 3.81, YP + 33.02), val_at=(XP + 3.81, YP + 34.29))
    gnd(*u.pin("EP"))
    rgmii(u)
    management(u)
    labels()
    crystal(u)
    supplies(u)
    right_side(u)
    U.S.text(XH + 2.54, ROW["TXC"] - 7.62, "RGMII: 125 MHz DDR, 3.3 V", size=1.0)
    note(20, 26, "RTL8211FI-CG, gigabit Ethernet PHY (industrial, -40 to +85 C): RGMII to the FPGA, 1000BASE-T to the "
         "jack.  22 ohm in series on every RGMII line, at its driver: the TX lines' at the FPGA (drawn here beside the "
         "labels), the RX lines' at the PHY.  Both 2 ns RGMII delays are inside the PHY (TXDLY = RXDLY = 1), so the "
         "gateware adds none.", cols=64, size=1.27)
    note(132, 200, "Straps, sampled at reset while the FPGA may still be configuring with its I/O pulled down, so each "
         "1 has its own 4.7 k: RXD3/PHYAD0 = 1 (PHY address 1), RXD1/TXDLY = 1 and RXD0/RXDLY = 1 (both delays).  MDIO "
         "4.7 k up; INTB (open drain) 4.7 k up.  Reset: 330 ohm from the FPGA, 4.7 k up and 1 uF: about 5 ms after "
         "power even with the FPGA unconfigured.", cols=56, size=1.27)
    note(318, 26, "Supplies.  +3V3_ETH is +3V3 through a 600 ohm bead, for AVDD33 x2, DVDD33 and DVDD_RG: 100 nF at "
         "each pin, 10 uF at the bead and at DVDD33 (Realtek 9.x: the switcher's input caps within 5 mm of DVDD33).  "
         "REG_OUT through 2.2 uH (a power inductor: 600 mA) is +1V0_PHY, for DVDD10 and AVDD10 x3 only: 10 uF at the "
         "inductor, 100 nF at each pin.", cols=56, size=1.27)
    note(318, 112, "HR911130A: an RJ45 with the magnetics, the line side's Bob Smith termination (to pin 10, grounded "
         "here) and two LEDs.  The chip-side centre taps (pin 1, joined inside) get 100 nF to ground: the RTL8211F's MDI "
         "is a voltage-mode driver (no centre-tap supply).", cols=56, size=1.27)
    note(318, 150, "LED0/CFG_EXT = 1 (4.7 k up): the I/O pads on an external 3.3 V at DVDD_RG.  LED1/CFG_LDO0 = 0 and "
         "LED2/CFG_LDO1 = 0 (4.7 k down): 3.3 V pads.  LED1 (100M) lights the jack's yellow LED and LED2 (1000M) its "
         "green one, active high, through 1 k.", cols=56, size=1.27)
    note(132, 172, "25 MHz crystal, 18 pF loads.  RSET 2.49 k 1 %: the line drivers' current reference.  CLKOUT "
         "unused.", cols=56, size=1.27)
