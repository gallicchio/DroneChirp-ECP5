"""The control sheet: what the pod's circuits need from the board around them (DroneChirp-ECP5: the SYZYGY connector,
its translators, R_GA and the DNA are gone): the FPGA's lines in (TX_EN, the pMCU's I2C and reset, ALERT_N), the PPS
input, the pod's three low-noise regulators (TPS7A9401), and the pMCU with its pulls, rail monitors, LEDs and
Tag-Connect.  References 4xx.

docs/INTERFACES.md is the pin map this sheet draws; the pMCU's I/O meet their circuits through net labels (local
for this sheet's own nets, hierarchical for the nets that leave it), as the CLAUDE_PCB.md rules allow for MCU I/O.
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))
sys.path.insert(0, HERE)
import sch_util as U
from sch_util import G, part, hpart, vpart, gnd, flag, W, J, label, note, title, box, series, down, up, chain

# the nets that leave this sheet, and which way: (name, shape as seen from this sheet)
SIGNAL_NETS = ["RX0_P", "RX0_N", "RX1_P", "RX1_N", "REFCLK_P", "REFCLK_N", "P2C_CLK_P", "P2C_CLK_N"]


def hier(x, y, name, shape, rot):
    U.S.hlabel(x, y, name, shape=shape, rot=rot)


def stub_label(px, py, name, side, kind, length=12.7, shape="bidirectional"):
    """A pin's stub `length` long to `side` (-1 left, +1 right) ending in a net label: kind "h" hierarchical, "l" local."""
    xe = px + side * length
    W((px, py), (xe, py))
    if kind == "h":
        hier(xe, py, name, shape, 180 if side < 0 else 0)
    else:
        label(xe, py, name, justify="right bottom" if side < 0 else "left bottom")
    return (xe, py)


# ------------------------------------------------------------------------------------- the FPGA's lines arrive here
def fpga_lines():
    """The pMCU's I2C (the FPGA is the master, where the Brain-1 was), its reset, ALERT_N, and TX_EN: each a hierarchical
    label from the FPGA sheet on a short wire, with the pulls the lines rely on when the FPGA is unconfigured."""
    x0, y0 = 30.48, 60.96
    title(20, y0 - 22, "From the FPGA: TX_EN, the pMCU's I2C and reset", size=2.0)
    # (2026-11-27, the coordinator's item 4, A1) ALERT_N is gone: the FPGA polls STATUS and ALERT_LATCH over the I2C.
    # Its row is kept empty and its 10 k pull-up's reference (R404) reserved, so nothing after it renumbers.
    rows = [("TX_EN", "input", "R 10k", "GND"), ("PMCU_SCL", "input", "R 4.7k", "+3V3"),
            ("PMCU_SDA", "bidirectional", "R 4.7k", "+3V3"), (None, None, "R 10k", "+3V3"),
            ("PMCU_NRST", "bidirectional", None, None)]
    for k, (net, shape, key, to) in enumerate(rows):
        y = y0 + k * 33.02
        if net is None:
            U.nref("R")
            continue
        W((x0, y), (x0 + 30.48, y))
        hier(x0, y, net, shape, 180)
        label(x0 + 30.48, y, net)
        if key and to == "GND":
            down(key, x0 + 17.78, y, text="right")
            J(x0 + 17.78, y)
        elif key:
            up(key, x0 + 17.78, y, to, text="right")
            J(x0 + 17.78, y)
        elif net == "PMCU_NRST":
            # (netlist rp14; item 8's check of the lines with the FPGA unconfigured) 2.2 k up.  An unconfigured ECP5
            # ball pulls down with 30-150 uA (DS FPGA-DS-02012 Table 3.7, IPD), which the STM32's own 25-55 k pull-up
            # (DS12232 Table 55) cannot hold above VIH (2.31 V): the pMCU sat in reset, or on the edge of it, whenever
            # the FPGA was blank or reloading.  2.2 k keeps NRST at 2.97 V against 150 uA.  A fixed reference
            up("R 2.2k", x0 + 17.78, y, "+3V3", text="right", ref="R460")
            J(x0 + 17.78, y)
    note(x0, y0 + 5 * 33.02 + 4, "TX_EN: the FPGA's, at 3.3 V, straight to the flip-flops' enable gates (signal sheet) and "
         "the pMCU (PA12); 10 k to ground, and the ECP5's own pull-downs while it configures: the flip-flops stay reset "
         "until the gateware says otherwise.  The pMCU's I2C (PB6/PB7, U407 pins 45/46): the FPGA is the master; "
         "4.7 k pull-ups here.  (ALERT_N went on 2026-11-27: the FPGA polls the pMCU's STATUS and ALERT_LATCH.)  PMCU_NRST: the pMCU's NRST, which the "
         "FPGA may pull low (open drain) and the Tag-Connect reaches too; 2.2 k up, so an FPGA that is blank or reloading "
         "(its balls then pull down with up to 150 uA) leaves the pMCU running.", cols=46)


def pps_in():
    """PPS IN: the SMA, ESD, 100 k down (no cable: low), a 50 ohm option (DNP), 1 k into a 74LVC1G17 Schmitt
    buffer on 3.3 V: PPS_GPSDO, to the pMCU's TIM2 capture and an FPGA ball."""
    y = 236.22
    title(20, y - 22, "PPS input", size=2.0)
    jp = part("SMA", "J402", 30.48, y, value="PPS IN", mirror="y")
    gnd(*jp.pin("2"))
    xs, ys = jp.pin("1")
    xe = chain(xs, ys, [("W", 5.08), ("P", "ESD", None), ("W", 7.62)], pitch=10.16)[0]
    W((xe, ys), (xe + 5.08, ys))
    J(xe + 5.08, ys)
    down("R 49.9", xe + 5.08, ys, text="right", dnp=True) if False else None
    r50 = U.nref("R")
    t, b = vpart("R 49.9", r50, xe + 5.08, ys + G + 3.81, text="right", dnp=True)
    W((xe + 5.08, ys), t)
    gnd(*b)
    W((xe + 5.08, ys), (xe + 17.78, ys))
    J(xe + 17.78, ys)
    down("R 100k", xe + 17.78, ys, text="right")
    a, b2 = series("R 1k", xe + 27.94, ys)
    W((xe + 17.78, ys), a)
    buf = U.part_at_pin("LVC1G17", "U402", "2", b2[0] + 5.08, ys)
    W(b2, buf.pin("2"))
    U.S.nc(*buf.pin("1"))
    U.decouple(*buf.pin("5"), ["C 100nF"], [U.nref("C")], "+3V3", side=+1, pitch=7.62)
    gnd(*buf.pin("3"))
    yx, yy = buf.pin("4")
    W((yx, yy), (yx + 15.24, yy))
    J(yx + 7.62, yy)
    hier(yx + 15.24, yy, "PPS_GPSDO", "output", 0)
    W((yx + 7.62, yy), (yx + 7.62, yy + 10.16), (yx + 2.54, yy + 10.16))
    label(yx + 2.54, yy + 10.16, "PPS_GPSDO", justify="right bottom")
    note(xs, ys + 22, "PPS IN takes the GPSDO's 1PPS (3.3 V or 5 V CMOS, high impedance; fit the 49.9 ohm for a "
         "source that wants 50 ohm).  The Schmitt buffer squares it for the pMCU's timer capture and the FPGA's time "
         "tags (PPS_GPSDO, a general-routing clock ball).", cols=46)


# ------------------------------------------------------------------------------------------------------- power
def ldo(ref, x, y, rin, rout, r_ns, note_text, shunt=None):
    """A TPS7A9401 at (x, y): IN pins and EN_UV on the left (EN_UV tied to IN: it must not float), OUT and SNS on
    the right, FB_PG's 10 k / 1 k (current limit and power good; parallel < 12.5 k), NR/SS's resistor (Vout = 150 uA
    x R) and 4.7 uF below."""
    u = part("TPS7A94", ref, x, y)
    p1, p2, p3 = u.pin("1"), u.pin("2"), u.pin("3")
    xi = p1[0] - 5.08
    for p in (p1, p2, p3):
        W(p, (xi, p[1]))
    W((xi, p3[1]), (xi, p1[1] - 2.54 - 2.54))
    J(xi, p1[1])
    J(xi, p2[1])
    yt = p1[1] - 2.54
    J(xi, yt)
    flag(rin, xi, yt - 2.54)
    W((xi, yt), (xi - 7.62, yt))
    down("C 10uF", xi - 7.62, yt, text="left", drop=0)
    o9, o10, o8 = u.pin("9"), u.pin("10"), u.pin("8")
    xo = o9[0] + 5.08
    for p in (o9, o10, o8):
        W(p, (xo, p[1]))
    yo = o9[1] - 2.54
    J(xo, o9[1])
    J(xo, o10[1])
    if shunt:
        # the rail's current shunt after the output node (an INA3221 reads both ends: the rail's current and voltage);
        # SNS stays on the output node, so the rail sits I x R below the set voltage (about 10 mV on +3V3_PLL, 17 mV on
        # +2V5_CML at its 0.35 A: docs/POWER_BUDGET.md; the pod's correction of "under 10 mV", ported 2026-11-25)
        sref, slabel = shunt
        W((xo, o8[1]), (xo, yo))
        W((xo, yo), (xo + 12.7, yo))
        down("C 10uF", xo + 12.7, yo, text="right", drop=0)
        J(xo + 12.7, yo)
        W((xo + 12.7, yo), (xo + 17.78, yo))
        J(xo + 15.24, yo)
        W((xo + 15.24, yo), (xo + 15.24, yo - 7.62))
        label(xo + 15.24, yo - 7.62, slabel)
        a, b = series("R 0.05 SNS", xo + 21.59, yo, ref=sref)
        W((xo + 17.78, yo), a)
        W(b, (b[0] + 5.08, yo))
        flag(rout, b[0] + 5.08, yo)
        J(b[0] + 5.08, yo)
        W((b[0] + 5.08, yo), (b[0] + 10.16, yo))
        U.pwr_flag(b[0] + 10.16, yo)              # driven through the shunt (a passive): ERC needs the flag
    else:
        W((xo, o8[1]), (xo, o9[1] - 2.54 - 2.54))
        J(xo, yo)
        flag(rout, xo, yo - 2.54)
        W((xo, yo), (xo + 12.7, yo))
        down("C 10uF", xo + 12.7, yo, text="right", drop=0)
    # FB_PG: 10 k from OUT (standing on SNS's corner), 1 k down
    J(xo, o8[1])
    f5 = u.pin("5")
    t, b = vpart("R 10k", U.nref("R"), xo, o8[1] + 3.81, text="right")
    W(b, (xo, f5[1]))
    W(f5, (xo, f5[1]))
    J(xo, f5[1])
    down("R 1k", xo, f5[1], text="right")
    U.S.nc(*u.pin("4"))
    # NR/SS
    nx, ny = u.pin("7")
    yn = ny + 2.54
    W((nx, ny), (nx, yn))
    J(nx, yn)
    down(r_ns, nx, yn, text="right", drop=0)
    W((nx, yn), (nx - 7.62, yn))
    down("C 4.7uF", nx - 7.62, yn, text="left", drop=0)
    gnd(*u.pin("6"))
    gnd(*u.pin("EP"))
    note(x - 20, y + 32, note_text, cols=34)


def power():
    title(220, 22, "Power: the pod's three low-noise regulators (the board's +5V and +3V3 come from the power sheet)", size=2.0)
    note(222, 40, "The board's +5V (the drone's buck or USB through the ideal-diode mux) and +3V3 are made on the power "
         "sheet, which measures both.  The heaters (up to 7.2 W) take +5V directly; these three regulators make the "
         "pod's quiet rails.", cols=40)
    ldo("U404", 330.2, 55.88, "+5V", "+3V3_PLL", "R 22k TF", shunt=("R494", "ISNS_PLL"), note_text=
        "+3V3_PLL for the LMX2572 only: 22 k on NR/SS sets 3.30 V; 4.7 uF gives the data sheet's lowest noise and a "
        "~100 ms soft start.")
    ldo("U405", 419.1, 55.88, "+5V", "+3V3_RF", "R 22k TF", shunt=("R495", "ISNS_RF"), note_text=
        "+3V3_RF: the squarer, the reference buffer, the detectors, the attenuators.  3.30 V.")
    ldo("U406", 508.0, 55.88, "+3V3", "+2V5_CML", "R 16.9k TF", shunt=("R496", "ISNS_CML"), note_text=
        "+2V5_CML: the flip-flops, the fanout, their gates and chokes (~0.35 A).  16.9 k sets 2.54 V; 0.76 V headroom "
        "from +3V3.")


# ------------------------------------------------------------------------------------------------------ the pMCU
LEFT = [("8", "FF_EN_A", "h", "output"), ("9", "FF_EN_B", "h", "output"), ("10", "PMCU_NRST", "l", None),
        ("38", "PLL_CSB", "h", "output"), ("39", "SPI_SCK", "h", "output"), ("40", "ATTA_LE", "h", "output"),
        ("41", "PLL_MUXOUT", "h", "input"), ("30", "REF_FILTA", "h", "output"), ("31", "BAND_B_V2", "h", "output"),
        ("1", "LED_LOCK", "l", None), ("2", "LED_HEAT", "l", None), ("3", "BAND_A_V2", "h", "output")]
# (2026-11-27, the coordinator's item 4) PA0/PA1 (11, 12) are free: the CC lines go to an ADS7128 by the USB-C (C2).
# (netlist rp14) PA1 (12) is HEAT_ARM: it feeds THERM_N's pull-up (heat sheet).  The ROM bootloader neither drives nor
# pulls PA0 or PA1 (AN2606 Rev 71 Table 108).
# PA6 (17, ADC IN6) reads the delay chip's FTUNE node through 10 k (ADC_FTUNE, F1), where ALERT_N was (A1).
# (netlist rp15) PA0 (11) is WDT_EN: it arms the configuration watchdog (fpga sheet; 10 k down there)
RIGHT = [("11", "WDT_EN", "h", "output"), ("12", "HEAT_ARM", "h", "output"), ("13", "DET_A_ADC", "l", None), ("14", "DET_B_ADC", "l", None),
         ("15", "MON_5V", "l", None), ("16", "HEAT4_I", "h", "input"), ("17", "ADC_FTUNE", "h", "input"),
         ("18", "MON_2V5_CML", "l", None), ("28", "HEAT1_SET", "h", "output"), ("33", "HEAT4_SET", "h", "output"),
         ("29", "HEAT2_SET", "h", "output"), ("34", "TX_EN", "l", None), ("32", "HEAT3_SET", "h", "output"),
         ("35", "SWDIO", "l", None), ("36", "SWCLK", "l", None), ("37", "PPS_GPSDO", "l", None),
         ("19", "HEAT1_I", "h", "input"), ("20", "HEAT2_I", "h", "input"), ("21", "HEAT3_I", "h", "input"),
         ("42", "ATTB_LE", "h", "output"), ("43", "PLL_CE", "h", "output"), ("44", "PLL_SYNC", "h", "output"),
         ("45", "PMCU_SCL", "l", None), ("46", "PMCU_SDA", "l", None), ("47", "PLL_SYSREFREQ", "h", "output"),
         ("48", "REFBUF_SEL", "h", "output"), ("25", "SNS_SCL", "h", "output"), ("26", "SNS_SDA", "h", "bidirectional"),
         ("27", "SPI_MOSI", "h", "output"), ("23", "THERM_N", "h", "input"), ("24", "BAND_A_V1", "h", "output"),
         ("22", "BAND_B_V1", "h", "output")]


def mcu():
    x, y = 330.2, 266.7
    title(260, 196, "pMCU: STM32G071CBU6 (the PLL, attenuators, heaters, monitors; the FPGA's I2C slave)", size=2.0)
    m = part("STM32G071", "U407", x, y)
    for n, net, kind, shape in LEFT:
        stub_label(*m.pin(n), net, -1, kind, length=12.7, shape=shape or "bidirectional")
    for n, net, kind, shape in RIGHT:
        if kind == "nc":
            U.S.nc(*m.pin(n))
            continue
        stub_label(*m.pin(n), net, +1, kind, length=12.7, shape=shape or "bidirectional")

    # supplies: VDD (100 nF, 1 uF), VBAT joined to it, VREF+ from +3V3 with its own 100 nF and 1 uF
    U.decouple(*m.pin("6"), ["C 100nF", "C 1uF"], [U.nref("C"), U.nref("C")], "+3V3", side=+1)
    bx, by = m.pin("4")
    W((bx, by), (bx, by - 5.08), (m.pin("6")[0], by - 5.08))
    J(m.pin("6")[0], by - 5.08)
    rx, ry = m.pin("5")
    yc = ry - 10.16
    W((rx, ry), (rx - 5.08, ry), (rx - 5.08, ry - 17.78))
    J(rx - 5.08, yc)
    W((rx - 5.08, yc), (rx - 15.24, yc))
    down("C 100nF", rx - 15.24, yc, text="left", drop=0)
    W((rx - 15.24, yc), (rx - 25.4, yc))
    down("C 1uF", rx - 25.4, yc, text="left", drop=0)
    J(rx - 15.24, yc)
    flag("+3V3", rx - 5.08, ry - 17.78)
    gnd(*m.pin("7"))
    note(x - 28, y + 58, "The pMCU is the FPGA's I2C slave (PB6/PB7, the registers of docs/INTERFACES.md) and keeps the "
         "pod quiet until the FPGA asks: REFBUF_SEL stays high-impedance (no REFCLK, no P2C_CLK), FF_EN_A / FF_EN_B low "
         "(no RF), PLL_CE low.  PA0 is WDT_EN (arms the configuration watchdog, fpga sheet) and PA1 HEAT_ARM (heat sheet); the "
         "USB-C's CC1 and CC2 go to an ADS7128 by the connector (0x10 on SNS, USB sheet).  PA6 (ADC IN6) reads the MC100EP196B's FTUNE node through "
         "10 k (ADC_FTUNE).  Firmware: firmware/.", cols=46)
    return m


def telemetry():
    """Rail telemetry on the sensors' I2C bus (SNS_SDA/SNS_SCL, the pMCU's): two INA3221s.  U410 (0x40) reads each
    regulator's rail current through its 50 mohm shunt and the rail's voltage; U411 (0x41) the pod's 5 V input (20 mohm,
    heaters included) and 3.3 V input (50 mohm), and the GNSS LNAs' +2V8_GNSS (rev B: the -3.3 V monitor went with the
    ADRF5040s)."""
    x0, y0 = 114.3, 444.5
    title(x0 - 14, y0 - 22, "Telemetry: every rail's voltage and current (two INA3221 on the sensors' I2C bus)", size=1.6)
    chans = {"U410": [("ISNS_PLL", "+3V3_PLL"), ("ISNS_RF", "+3V3_RF"), ("ISNS_CML", "+2V5_CML")],
             "U411": [("ISNS_5V", "+5V"), ("ISNS_3V3", "+3V3"), ("ISNS_GNSS", "+2V8_GNSS")]}
    for k, (ref, a0) in enumerate((("U410", "GND"), ("U411", "+3V3"))):
        x = x0 + k * 101.6
        u = part("INA3221", ref, x, y0)
        for (pp, pn), (lp, ln) in zip((("12", "11"), ("15", "14"), ("2", "1")), chans[ref]):
            for pin, net in ((pp, lp), (pn, ln)):
                px, py = u.pin(pin)
                if net.startswith("+"):                # the rail's flag further out, clear of the label above it
                    W((px, py), (px - 33.02, py))
                    flag(net, px - 33.02, py)
                elif net in ("ISNS_GNSS", "ISNS_5V", "ISNS_3V3"):   # the GNSS sheet's shunt; the board's two main rails' (power sheet)
                    W((px, py), (px - 10.16, py))
                    hier(px - 10.16, py, net, "input", 180)
                else:
                    W((px, py), (px - 10.16, py))
                    label(px - 10.16, py, net, justify="right bottom")
        for pin, net in (("7", "SNS_SDA"), ("6", "SNS_SCL")):
            px, py = u.pin(pin)
            W((px, py), (px + 10.16, py))
            hier(px + 10.16, py, net, "bidirectional", 0)
        ax, ay = u.pin("5")
        W((ax, ay), (ax + 5.08, ay))
        if a0 == "GND":
            gnd(ax + 5.08, ay)
        else:
            flag(a0, ax + 5.08, ay)
        for pin in ("8", "9", "10", "13"):
            U.S.nc(*u.pin(pin))
        U.decouple(*u.pin("4"), ["C 100nF"], ["C%d" % (490 + k)], "+3V3", side=-1)
        vx, vy = u.pin("16")
        W((vx, vy), (vx, vy - 5.08))
        flag("+3V3", vx, vy - 5.08)
        gnd(*u.pin("3"))
        gnd(*u.pin("EP"))
    note(x0 - 10, y0 + 60, "INA3221 U410 (0x40): +3V3_PLL, +3V3_RF and +2V5_CML, each through its 50 mohm (1 %, 50 ppm/C) "
         "after the regulator: the rail's current (40 uV shunt LSB: 0.8 mA) and voltage (8 mV LSB).  U411 (0x41): the "
         "board's whole +5V through 20 mohm (2 mA LSB; heaters included) and +3V3 through 10 mohm (power sheet), and the GNSS "
         "LNAs' +2V8_GNSS through its 50 mohm on the GNSS sheet (1 mA LSB: eight LNAs of about 5 mA).  Their alert outputs are unused: the pMCU polls them.", cols=70)


def band():
    """The band selects: the pMCU's BAND_A_V1 (PB12), BAND_A_V2 (PC15), BAND_B_V1 (PB10), BAND_B_V2 (PC7).  Rev B
    (PE42540s, gen/bank.py): channel A's are pulled up 100 k (row C, H H), channel B's down (row D, L L).  The switches
    and the V1 inverters are on the band sheet."""
    x0, y0 = 114.3, 304.8
    title(x0 - 14, y0 - 30, "Band select: row A, B, C or D, per channel", size=1.6)
    import bank as BK
    for k, net in enumerate(("BAND_A_V1", "BAND_A_V2", "BAND_B_V1", "BAND_B_V2")):
        x = x0 + k * 25.4
        W((x - 10.16, y0), (x, y0))
        hier(x - 10.16, y0, net, "bidirectional", 180)
        if BK.PULL[net[5]] == "GND":                     # channel B: pulled down (row D, L L)
            down("R 100k", x, y0, text="right", ref="R%d" % (490 + k))
        else:
            up("R 100k", x, y0, "+3V3", text="right", ref="R%d" % (490 + k))      # fixed refs: added late (no renumbering)
    codes = lambda ch: ", ".join("%s %s %s" % (r, *BK.BAND_CODE[ch][r]) for r in BK.ORDER)
    note(x0 - 10, y0 + 20, "PE42540 Table 5 (V1 V2): L L RF1, H L RF2, L H RF3, H H RF4.  The first switch of each channel "
         "takes these, the second V1's inverse and V2 itself (the band sheet).  Channel A: %s (pulled up: row C).  Channel B "
         "(mirrored): %s (pulled down: row D).  PC15 and PC7 were LED_TX and REF_FILTB: the TX LED shows TX_EN_3V3 itself, "
         "and the LTC6957's FILTB stays high (only FILTA is ever switched)." % (codes("A"), codes("B")), cols=70)


def pulls_and_monitors():
    """The pulls the pMCU's reset state relies on, the rail monitors its ADC reads, the LEDs, the Tag-Connect."""
    x0, y0 = 411.48, 213.36
    title(x0 - 4, y0 - 17, "Pulls (the state before the pMCU runs), rail monitors, LEDs, SWD", size=1.6)
    pulls = [("PLL_CE", "h", "R 100k", "GND"), ("PLL_CSB", "h", "R 10k", "+3V3_PLL"), ("ATTA_LE", "h", "R 10k", "GND"),
             ("ATTB_LE", "h", "R 10k", "GND"), ("FF_EN_A", "h", "R 100k", "GND"), ("FF_EN_B", "h", "R 100k", "GND"),
             ]
    for k, (net, kind, key, to) in enumerate(pulls):
        x = x0 + k * 22.86
        y = y0 + (12.7 if to == "GND" else 0)
        W((x - 10.16, y), (x, y))
        if kind == "h":
            hier(x - 10.16, y, net, "bidirectional", 180)
        else:
            label(x - 10.16, y, net, justify="right bottom")
        if to == "GND":
            down(key, x, y, text="right")
        else:
            up(key, x, y, to, text="right")
    # the detectors' outputs into the ADC through 1 k: the STM32's bootloader drives PA2 as USART2 TX, and 1 k keeps
    # that from pushing more than 3 mA into a detector's output (rev B: the ADL5904's VRMS)
    yd = y0 + 38.1
    for k, (net, adc) in enumerate((("DET_A", "DET_A_ADC"), ("DET_B", "DET_B_ADC"))):
        x = x0 + k * 45.72
        hier(x - 10.16, yd, net, "input", 180)
        a, b = series("R 1k", x, yd)
        W((x - 10.16, yd), a)
        W(b, (b[0] + 7.62, yd))
        label(b[0] + 7.62, yd, adc)
    # rail monitors: each rail through its divider into a label the ADC reads
    mons = [("+5V", "R 20k", "MON_5V"), ("+3V3_PLL", "R 10k", "MON_3V3_PLL"), ("+3V3_RF", "R 10k", "MON_3V3_RF"),
            ("+2V5_CML", "R 10k", "MON_2V5_CML")]
    ym = y0 + 76.2
    for k, (rail, rtop, net) in enumerate(mons):
        x = x0 + k * 30.48
        if rail in ("+3V3_PLL", "+3V3_RF"):
            # their pMCU pins went to the fourth heater loop (HEAT4_I on PA5) and S_ALERT_N (PA6, whose pin PA11 is
            # TIM1_CH4: HEAT4_SET); the two references are kept unused so that nothing after them renumbers
            U.nref("R"), U.nref("R")
            continue
        up(rtop, x, ym, rail, text="left")
        down("R 10k", x, ym, text="left")
        J(x, ym)
        W((x, ym), (x + 12.7, ym))
        label(x + 12.7, ym, net)
    note(x0 - 4, ym + 26, "Rail monitors: +5V through 20 k / 10 k, +2V5_CML through 10 k / 10 k, into the pMCU's "
         "ADC (3.3 V reference).  Out of range: STATUS bit 6 and ALERT_N.  +3V3_PLL and +3V3_RF are no longer monitored "
         "(their pins drive the fourth heater loop); the PLL's lock and the detectors show either failing.", cols=60)
    # LEDs.  LOCK and HEAT are on the pMCU's PC13 and PC14, which are fed through its backup-domain switch and "must
    # not be used as current sources (for example to drive a LED)" (DS12232, note 1 of the pin table; 3 mA in all for
    # PC13-PC15).  So since netlist rp14 each LED hangs from +3V3 through 1 k and the pin SINKS its 1.4 mA: lit when the
    # pin is LOW.  TX shows TX_EN itself, sourced by the FPGA's ball: lit when high
    yl = ym + 48.26
    for k, (net, what) in enumerate((("LED_LOCK", "LOCK"), ("LED_HEAT", "HEAT"), ("TX_EN", "TX"))):
        y = yl + k * 10.16
        a, b = series("R 1k", x0 + 5.08, y)
        an, ca = U.diode("LED_R", U.nref("D"), b[0] + 7.62, y)
        W(b, an)
        if net == "TX_EN":
            W((x0 - 10.16, y), (x0, y), a)
            label(x0 - 10.16, y, net, justify="right bottom")
            W(ca, (ca[0] + 2.54, y))
            gnd(ca[0] + 2.54, y)
            U.S.text(ca[0] + 6, y + 0.5, what + " (lit when high)", size=1.27)
        else:
            W((x0 - 5.08, y), a)
            flag("+3V3", x0 - 5.08, y)
            W(ca, (ca[0] + 7.62, y))
            label(ca[0] + 7.62, y, net)
            U.S.text(ca[0] + 20, y + 0.5, what + " (lit when low)", size=1.27)
    # Tag-Connect TC2030 (SWD) and NRST
    xt, yt = x0 + 101.6, yl + 2.54
    tg = part("TAGCONNECT", "J403", xt, yt, value="TC2030 SWD")
    p1, p3, p5 = tg.pin("1"), tg.pin("3"), tg.pin("5")
    W(p1, (p1[0] - 7.62, p1[1]))
    flag("+3V3", p1[0] - 7.62, p1[1])
    W(p3, (p3[0] - 15.24, p3[1]))
    label(p3[0] - 15.24, p3[1], "PMCU_NRST", justify="right bottom")
    W(p5, (p5[0] - 2.54, p5[1]))
    gnd(p5[0] - 2.54, p5[1])
    for n, net in (("2", "SWDIO"), ("4", "SWCLK")):
        px, py = tg.pin(n)
        W((px, py), (px + 10.16, py))
        label(px + 10.16, py, net)
    U.S.nc(*tg.pin("6"))
    J(p3[0] - 10.16, p3[1])
    down("C 100nF", p3[0] - 10.16, p3[1], text="left", ref="C460")     # (rp14) NRST's 100 nF (DS12232 Figure 23), at the pMCU


# The level converters' parts, by lane (netlist rp14): U, its two supply capacitors, the detector's R and C, the rail
# tap's R and C, the thermometer's feed resistor, reference resistor and two 10 nF.  Lane A's are 44x, lane B's 45x.
LEVEL = {"A": dict(u="U412", x=392.43, strap="dvdd", addr="0x47", c_a="C440", c_d="C441", r_det="R440", c_det="C442",
                   r_cml="R442", c_cml="C444", r_top="R446", r_ref="R447", c_ref="C446", c_pair="C447"),
         "B": dict(u="U413", x=595.63, strap="scl", addr="0x4F", c_a="C450", c_d="C451", r_det="R450", c_det="C452",
                   r_cml="R452", c_cml="C454", r_top="R456", r_ref="R457", c_ref="C456", c_pair="C457")}


def level_adc(lane):
    """Netlist rp13 and rp14 (2026-12-01; strategy review A4 and the coordinator's item 7): one lane's 16-bit converter,
    beside that lane's transmit flip-flop in the heated zone, on the sensors' bus.  It reads the flip-flop's
    thermometer (an NTC under the chip), a Kelvin tap of +2V5_CML at the flip-flop's VCC pin, and the lane's output
    detector.  The pMCU's 12-bit readings stay (DET_A and DET_B on PA2/PA3, MON_2V5_CML on PA7).  Drawn last, with
    fixed references, so nothing earlier renumbers; the two lanes are one drawing."""
    d = LEVEL[lane]
    x, y = d["x"], 452.12
    u = part("ADS112C04", d["u"], x, y, ref_at=(x + 3.81, y - 31.75), val_at=(x + 5.08, y + 31.75))
    U.S.text(x - 85, y - 58, "Lane %s: %s at %s" % (lane, d["u"], d["addr"]), size=1.6, bold=True)
    (px, yp), (_, yn), (rpx, yr), (rnx, yrn) = u.pin("9"), u.pin("8"), u.pin("7"), u.pin("6")
    xl = px - 60.96
    # ---- the thermometer: +3V3_RF, 100 k, the NTC (under the flip-flop), 200 k thin film to ground.  AIN0 and AIN1
    # across the NTC, REFP and REFN across the 200 k: the reading is R_ntc / 200 k, whatever the current
    W((xl, yp), (px, yp))
    hier(xl, yp, "FF_NTC_%s_P" % lane, "passive", 180)
    J(px - 43.18, yp)
    up("R 100k", px - 43.18, yp, "+3V3_RF", text="left", ref=d["r_top"])
    W((xl, yn), (px, yn))
    hier(xl, yn, "FF_NTC_%s_N" % lane, "passive", 180)
    xc = px - 15.24                                         # 10 nF across the pair, at the pins
    U.vpart("C 10nF C0G", d["c_pair"], xc, (yp + yn) / 2, text="right", fsize=1.0)
    W((xc, yp), (xc, (yp + yn) / 2 - 3.81))
    W((xc, (yp + yn) / 2 + 3.81), (xc, yn))
    J(xc, yp)
    J(xc, yn)
    W((rpx, yr), (rpx - 5.08, yr), (rpx - 5.08, yn))        # REFP on the pair's lower line
    J(rpx - 5.08, yn)
    J(px - 30.48, yn)
    down("R 200k TF", px - 30.48, yn, text="right", ref=d["r_ref"])
    J(px - 45.72, yn)
    down("C 10nF C0G", px - 45.72, yn, text="left", ref=d["c_ref"])
    W((rnx, yrn), (rnx - 5.08, yrn))                        # REFN: ground
    gnd(rnx - 5.08, yrn)
    # ---- the Kelvin tap of +2V5_CML: 16.9 k at the flip-flop's VCC pin (signal sheet) into 16.9 k and 100 nF here
    cx, cy = u.pin("5")
    W((xl, cy), (cx, cy))
    hier(xl, cy, "CML_SNS_%s" % lane, "input", 180)
    J(cx - 38.1, cy)
    down("R 16.9k TF", cx - 38.1, cy, text="right", ref=d["r_cml"])
    J(cx - 25.4, cy)
    down("C 100nF", cx - 25.4, cy, text="right", ref=d["c_cml"])
    # ---- the detector's RMS output through 1 k, 100 nF at the pin
    dx_, dy_ = u.pin("4")
    a, b = series("R 1k", dx_ - 49.53, dy_, ref=d["r_det"])
    W((xl, dy_), a)
    hier(xl, dy_, "DET_%s" % lane, "input", 180)
    W(b, (dx_, dy_))
    J(dx_ - 25.4, dy_)
    down("C 100nF", dx_ - 25.4, dy_, text="right", ref=d["c_det"])
    # ---- supplies: AVDD and DVDD on +3V3_RF, 100 nF at each; RESET (and on lane A A1) strapped to DVDD
    (ax, ay), (vx, vy) = u.pin("10"), u.pin("11")
    yb = ay - 10.16
    (rsx, rsy), (a1x, a1y) = u.pin("1"), u.pin("16")
    xs = rsx + 12.7
    W((ax, ay), (ax, yb))
    W((vx, vy), (vx, yb))
    xf = (ax + vx) / 2
    W((ax - 15.24, yb), (ax, yb), (xf, yb), (vx, yb), (xs, yb), (xs, rsy), (rsx, rsy))
    for jx, jy in ((ax, yb), (vx, yb), (xf, yb)):
        J(jx, jy)
    W((xf, yb), (xf, yb - 2.54))
    flag("+3V3_RF", xf, yb - 2.54)
    down("C 100nF", ax - 15.24, yb, text="left", ref=d["c_a"], drop=0)
    J(vx + 10.16, yb)
    down("C 100nF", vx + 10.16, yb, text="right", ref=d["c_d"], drop=0)
    U.gnd_row([u.pin(n) for n in ("3", "2", "EP")])
    # ---- the bus, and the address: A0 on SCL; A1 on DVDD (lane A, 100 0111) or on SCL too (lane B, 100 1111)
    (sx, sy), (a0x, a0y), (dax, day) = u.pin("14"), u.pin("15"), u.pin("13")
    W((sx, sy), (sx + 22.86, sy))
    hier(sx + 22.86, sy, "SNS_SCL", "bidirectional", 0)
    W((dax, day), (dax + 22.86, day))
    hier(dax + 22.86, day, "SNS_SDA", "bidirectional", 0)
    W((a0x, a0y), (a0x + 7.62, a0y), (a0x + 7.62, sy))
    J(a0x + 7.62, sy)
    if d["strap"] == "dvdd":
        W((a1x, a1y), (xs, a1y))
        W((xs, rsy), (xs, a1y))
        J(xs, rsy)
    else:
        W((a1x, a1y), (a1x + 5.08, a1y), (a1x + 5.08, sy))
        J(a1x + 5.08, sy)
    U.S.nc(*u.pin("12"))


def level_adcs():
    title(290, 388, "Level telemetry: a 16-bit converter with its own reference beside each transmit flip-flop "
          "(ADS112C04; the sensors' bus)", size=1.6)
    for lane in ("A", "B"):
        level_adc(lane)
    note(662, 400, "ADS112C04: a 16-bit delta-sigma converter with a 2.048 V reference of its own (5 ppm/C typical, "
         "30 at most; 110 ppm in 1000 h) and a reference input.  One stands beside each transmit flip-flop, in the "
         "heated zone; the pMCU reads both on the sensors' bus.\n"
         "AIN0 - AIN1, the flip-flop's thermometer (MUX 0000, PGA on, external reference): 10.9 uA from +3V3_RF "
         "through 100 k, the 10 k NTC under the chip (2.56 k at 65 C, 0.30 uW: 0.3 mK of self-heating) and 200 k "
         "thin film, with REFP and REFN across the 200 k.  The reading is R_ntc / 200 k x gain: at gain 64 (59 C "
         "and up) one code is 1.24 mK.  Nothing switches: the current is DC and always on.\n"
         "AIN2, +2V5_CML at the flip-flop's VCC pin (MUX 1010): 16.9 k thin film at the pin and 16.9 k here, 1.27 V.  "
         "One code is 125 uV at the rail, 0.00015 dB of output level.\n"
         "AIN3, the lane's ADL5904 (MUX 1011): 36.5 mV/dB, about 0.63 V at the nominal level, through 1 k with "
         "100 nF at the pin.  One code is 62.5 uV, 0.0017 dB (the pMCU's 12 bits gave 0.022 dB); the reference over "
         "the zone's +-2 C moves it 0.0002 dB typically, 0.001 dB at most.\n"
         "RESET is tied to DVDD and DRDY is open (its section 9.1.3); the pMCU polls the ready bit.", cols=58)


def boot_strap():
    """Netlist rp13 (strategy review B8): the FPGA's strap on the pMCU's PA14-BOOT0 (pin 36, shared with SWCLK)."""
    x, y = 579.12, 340.36
    title(x - 22, y - 12, "Boot strap: the FPGA can start the pMCU's ROM bootloader", size=1.6)
    hier(x - 17.78, y, "PMCU_BOOT0", "input", 180)
    a, b = series("R 1k", x - 7.62, y, ref="R444")
    W((x - 17.78, y), a)
    W(b, (x + 12.7, y))
    J(x + 2.54, y)
    down("R 10k", x + 2.54, y, text="right", ref="R445")
    label(x + 12.7, y, "SWCLK")
    note(x - 22, y + 20, "PA14 is SWCLK and BOOT0.  With the option bit nBOOT_SEL at 0 (the firmware clears it once; the "
         "factory value is 1, RM0444 Table 17), BOOT0 is sampled at every rising edge of NRST (RM0444 2.5): the FPGA "
         "drives PMCU_BOOT0 high, pulses PMCU_NRST, and the pMCU starts its ROM bootloader, which answers on PB6/PB7, "
         "the FPGA's own I2C (PMCU_SCL, PMCU_SDA).  10 k holds BOOT0 low whenever the FPGA is unconfigured or lets "
         "go; 1 k keeps an ST-LINK on the Tag-Connect in charge of SWCLK (3.0 V of 3.3 V reach PA14 from the FPGA; "
         "VIH is 2.31 V).", cols=56)


def mounting():
    for k in range(6):
        h = part("HOLE", "H%d" % (k + 1), 30.48 + k * 12.7, 368.3, value="M3")
        gnd(*h.pin("1"))
    U.S.text(22, 358, "Mounting holes, plated and grounded: six M3 (the four corners and two at the middle; gen/outline.HOLES)", size=1.27)


def build(S):
    U.begin(S, ref_base=400)
    title(20, 18, "Control: the FPGA's lines to the pod, the PPS input, the pod's regulators and its microcontroller", size=3.0)
    fpga_lines()
    pps_in()
    power()
    mcu()
    pulls_and_monitors()
    band()
    telemetry()
    mounting()
    level_adcs()                # rp13, rp14: drawn after everything else, with fixed references
    boot_strap()
    U.pwr_flag(84.0, 162.0) if False else None
