"""Pin tables for the parts DroneChirp-ECP5 adds to the pod's (gen/pintables.py holds the pod's; this file's PINS are
merged into it). Same format: num, name, kind, function; and for every supply pin vmin, vmax and the data sheet's own
line quoted, as "file:line" into datasheets/txt/ (or datasheets/lattice/, datasheets/onsemi/), which tools/pin_audit
reads.

The ECP5's table is not typed: it is made from Lattice's pinout CSV by gen/fpga.py, and its supply ranges from the
family data sheet's Table 3.2.

Transcribed 2026-11-25 by the board agent. Pin numbers read from each data sheet's pin figure and its pin table, the
two compared; where a part was used on ECP5-2ADC-2DAC (the SDRAM, flash, PHY, FT2232H, EEPROM, ESD array) its pin list
there, proven on a working rev A board, was a third source.
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

PINS = {}
L = "datasheets/lattice/FPGA-DS-02012-3-4-ECP5-ECP5G-Family-Data-Sheet.txt"


def P(num, name, kind, function, vmin=None, vmax=None, quote=None, note=None):
    d = dict(num=str(num), name=name, kind=kind, function=function)
    if kind == "power_in":
        assert vmin is not None and vmax is not None and quote, (num, name)
        d.update(vmin=vmin, vmax=vmax, quote=quote)
    if note:
        d["note"] = note
    return d


# ---- LFE5UM5G-45F-8BG381C, from the CSV -----------------------------------------------------------------------------
ECP5_RANGE = {
    "vcc": (1.14, 1.26, L + ":2877 \"VCC2 Core Supply Voltage ... ECP5-5G 1.14 1.26 V\""),
    "vccaux": (2.375, 2.625, L + ":2878 \"VCCAUX2, 4 Auxiliary Supply Voltage — 2.375 2.625 V\""),
    "vccio": (1.14, 3.465, L + ":2879 \"VCCIO2, 3 I/O Driver Supply Voltage — 1.14 3.465 V\""),
    "vcca": (1.164, 1.236, L + ":2886 \"VCCA SerDes Analog Power Supply ECP5-5G 1.164 1.236 V\""),
    "vccauxa": (2.374, 2.625, L + ":2887 \"VCCAUXA SerDes Auxiliary Supply Voltage — 2.374 2.625 V\""),
    "vcchrx": (0.30, 1.26, L + ":2890 \"VCCHRX6 SerDes Input Buffer Power Supply ECP5-5G 0.30 1.26 V\""),
    "vcchtx": (1.14, 1.26, L + ":2893 \"VCCHTX SerDes Output Buffer Power Supply ECP5-5G 1.14 1.26 V\""),
}


def ecp5_table():
    import fpga as F
    pins = []
    for b, d in sorted(F.BALLS.items(), key=lambda kv: (kv[1]["row"], kv[1]["col"])):
        k, f = d["kind"], d["func"]
        if k == "io":
            name = f + ("/" + d["dual"] if d["dual"] not in ("", "-") else "")
            pins.append(P(b, name, "bidir", "bank %s I/O %s" % (d["bank"], f)))
        elif k == "gnd":
            pins.append(P(b, "GND", "ground", "ground"))
        elif k in ECP5_RANGE:
            lo, hi, q = ECP5_RANGE[k]
            pins.append(P(b, f, "power_in", f, lo, hi, q))
        elif k == "nc":
            pins.append(P(b, f, "nc", "NC: no connection" if f == "NC" else
                          "RESERVED: \"should not be connected to anything on the board\" (" + L + ":5513)"))
        elif k == "serdes":
            kind = "output" if f.startswith("HDTX") else "input"
            pins.append(P(b, f, kind, "SerDes " + f))
        else:                                           # configuration and JTAG
            kind = {"TDO": "output", "DONE": "bidir", "INITN": "bidir", "CCLK": "bidir"}.get(f, "input")
            pins.append(P(b, f, kind, "sysCONFIG / JTAG " + f))
    return pins


PINS["LFE5UM5G-45F"] = dict(part="LFE5UM5G-45F-8BG381C", lcsc=None, package="caBGA-381, 17 x 17 mm, 0.8 mm pitch",
                            source="datasheets/lattice/ECP5UM5G-45Pinout.csv (Lattice), via gen/fpga.py; ranges " + L,
                            pins=ecp5_table())

# ---- MC100EP196B (onsemi, QFN-32 5 x 5, MN suffix) --------------------------------------------------------------------
EP = "datasheets/onsemi/mc100ep196b-d.txt"
EP_VCC = EP + ":49 \"PECL Mode Operating Range: VCC = 3.0 V to 3.6 V with VEE = 0 V\""
PINS["MC100EP196B"] = dict(
    part="MC100EP196BMNG", lcsc="C897392", package="QFN-32 5 x 5 mm, 0.5 mm pitch, exposed pad",
    source=EP + " (Rev. 3, January 2024): Figure 2 (QFN-32 top view) p.2, Table 1 p.3, Table 9 p.8",
    pins=[P(23, "D0", "input", "delay word bit 0 (10 ps); LVCMOS with VCF and VEF open; 75 k to VEE"),
          P(25, "D1", "input", "delay word bit 1"), P(26, "D2", "input", "delay word bit 2"), P(27, "D3", "input", "delay word bit 3"),
          P(29, "D4", "input", "delay word bit 4"), P(30, "D5", "input", "delay word bit 5"), P(31, "D6", "input", "delay word bit 6"),
          P(32, "D7", "input", "delay word bit 7"), P(1, "D8", "input", "delay word bit 8"), P(2, "D9", "input", "delay word bit 9 (5.12 ns)"),
          P(3, "D10", "input", "CASCADE control (unused here: to VEE)"),
          P(4, "IN", "input", "differential clock input +, LVPECL or LVDS; 75 k to VEE"),
          P(5, "IN_N", "input", "differential clock input -"),
          P(6, "VBB", "analog", "ECL reference output (VCC - 1.425 V); re-biases AC-coupled inputs; 0.5 mA max, 10 nF to VCC"),
          P(7, "VEF", "analog", "reference for ECL mode: open for LVCMOS on D[10:0]"),
          P(8, "VCF", "analog", "D[10:0] input mode select: open for LVCMOS"),
          P(9, "VEE", "ground", "negative supply (0 V in PECL mode)"), P(24, "VEE", "ground", "negative supply"),
          P(28, "VEE", "ground", "negative supply"),
          P(10, "LEN", "input", "D latch: low transparent, high hold; ECL input; 75 k to VEE"),
          P(11, "SETMIN", "input", "minimum delay; ECL input; 75 k to VEE"),
          P(12, "SETMAX", "input", "maximum delay; ECL input; 75 k to VEE"),
          P(13, "VCC", "power_in", "positive supply", 3.0, 3.6, EP_VCC),
          P(14, "CASCADE_N", "output", "cascade output, inverted (unused: open)"),
          P(15, "CASCADE", "output", "cascade output (unused: open)"),
          P(16, "EN", "input", "output enable, low = on; ECL input; 75 k to VEE"),
          P(17, "FTUNE", "analog", "fine tune, VEE to VCC: 0-60 ps"),
          P(18, "VCC", "power_in", "positive supply", 3.0, 3.6, EP_VCC),
          P(19, "VCC", "power_in", "positive supply", 3.0, 3.6, EP_VCC),
          P(20, "Q_N", "output", "differential output -, LVPECL"),
          P(21, "Q", "output", "differential output +, LVPECL"),
          P(22, "VCC", "power_in", "positive supply", 3.0, 3.6, EP_VCC),
          P("EP", "EP", "ground", "exposed pad: to VEE (0 V)")])

# ---- W9825G6KH-6I SDRAM (Winbond, TSOP-II 54) ---------------------------------------------------------------------------
SD = "datasheets/txt/W9825G6KH-6_C62246.txt"
SD_VDD = SD + ":647 \"Power Supply Voltage VDD 3.0 3.3 3.6 V\""
SD_VDDQ = SD + ":648 \"I/O Buffer Supply Voltage VDDQ 3.0 3.3 3.6 V\""
_sd = [(23, "A0"), (24, "A1"), (25, "A2"), (26, "A3"), (29, "A4"), (30, "A5"), (31, "A6"), (32, "A7"), (33, "A8"), (34, "A9"),
       (22, "A10/AP"), (35, "A11"), (36, "A12"), (20, "BA0"), (21, "BA1"), (38, "CLK"), (37, "CKE"), (19, "CS_N"), (18, "RAS_N"),
       (17, "CAS_N"), (16, "WE_N"), (15, "LDQM"), (39, "UDQM")]
_dq = [(2, 0), (4, 1), (5, 2), (7, 3), (8, 4), (10, 5), (11, 6), (13, 7), (42, 8), (44, 9), (45, 10), (47, 11), (48, 12), (50, 13),
       (51, 14), (53, 15)]
PINS["W9825G6KH"] = dict(
    part="W9825G6KH-6I", lcsc="C97572", package="TSOP-II 54, 400 mil",
    source=SD + " (Winbond W9825G6KH): pin figure and pin table (lines 120-230); DC operating conditions line 640-650",
    pins=[P(n, nm, "input", "address / command / mask " + nm) for n, nm in _sd] +
         [P(n, "DQ%d" % k, "bidir", "data %d" % k) for n, k in _dq] +
         [P(40, "NC", "nc", "no connection")] +
         [P(n, "VDD", "power_in", "core supply", 3.0, 3.6, SD_VDD) for n in (1, 14, 27)] +
         [P(n, "VDDQ", "power_in", "I/O supply", 3.0, 3.6, SD_VDDQ) for n in (3, 9, 43, 49)] +
         [P(n, "VSS", "ground", "ground") for n in (28, 41, 54)] +
         [P(n, "VSSQ", "ground", "I/O ground") for n in (6, 12, 46, 52)])

# ---- W25Q128JVSIQ (Winbond, SOIC-8 208 mil; KiCad's Memory_Flash:W25Q128JVS) ----------------------------------------------
FL = "datasheets/txt/W25Q128JVSIQ_C97521.txt"
PINS["W25Q128JVS"] = dict(
    part="W25Q128JVSIQ", lcsc="C97521", package="SOIC-8 208 mil",
    source=FL + ": pin figure (SOIC 208-mil); 9.2 Operating Ranges line 3058-3062",
    pins=[P(1, "/CS", "input", "chip select"), P(2, "DO(IO1)", "bidir", "data out / IO1"), P(3, "/WP(IO2)", "bidir", "write protect / IO2"),
          P(4, "GND", "ground", "ground"), P(5, "DI(IO0)", "bidir", "data in / IO0"), P(6, "CLK", "input", "clock"),
          P(7, "/HOLD(IO3)", "bidir", "hold / IO3"),
          P(8, "VCC", "power_in", "supply", 3.0, 3.6, FL + ":3061 \"Supply Voltage(1) VCC ... FR = 133MHz, fR = 50MHz 3.0 3.6 V\"")])

# ---- RTL8211FI-CG (Realtek, QFN-40 5 x 5) -------------------------------------------------------------------------------
RT = "datasheets/txt/RTL8211F-CG-Datasheet.txt"
RT33 = RT + ":2514 \"Supply Voltage VDD DVDD33, AVDD33 2.97 3.3 3.63 V\""
RT10 = RT + ":2515 \"AVDD10, DVDD10 0.95 1.0 1.05 V\""
PINS["RTL8211F"] = dict(
    part="RTL8211FI-CG", lcsc="C717681", package="QFN-40 5 x 5 mm, exposed pad (pin 41, GND)",
    source=RT + ": pin assignments and tables 5.x (lines 440-625); 10.2 Recommended Operating Conditions (line 2510)",
    pins=[P(1, "MDIP0", "bidir", "MDI pair 0 +"), P(2, "MDIN0", "bidir", "MDI pair 0 -"),
          P(3, "AVDD10", "power_in", "analog 1.0 V", 0.95, 1.05, RT10),
          P(4, "MDIP1", "bidir", "MDI pair 1 +"), P(5, "MDIN1", "bidir", "MDI pair 1 -"),
          P(6, "MDIP2", "bidir", "MDI pair 2 +"), P(7, "MDIN2", "bidir", "MDI pair 2 -"),
          P(8, "AVDD10", "power_in", "analog 1.0 V", 0.95, 1.05, RT10),
          P(9, "MDIP3", "bidir", "MDI pair 3 +"), P(10, "MDIN3", "bidir", "MDI pair 3 -"),
          P(11, "AVDD33", "power_in", "analog 3.3 V", 2.97, 3.63, RT33),
          P(12, "PHYRSTB", "input", "hardware reset, active low"), P(13, "MDC", "input", "management clock"),
          P(14, "MDIO", "bidir", "management data"),
          P(15, "TXD3", "input", "RGMII TXD3"), P(16, "TXD2", "input", "RGMII TXD2"), P(17, "TXD1", "input", "RGMII TXD1"),
          P(18, "TXD0", "input", "RGMII TXD0"), P(19, "TXCTL", "input", "RGMII TX_CTL"), P(20, "TXC", "input", "RGMII TXC"),
          P(21, "DVDD10", "power_in", "digital core 1.0 V", 0.95, 1.05, RT10),
          P(22, "RXD3/PHYAD0", "output", "RGMII RXD3; strap PHYAD0 (internal pull-up)"),
          P(23, "RXD2/PLLOFF", "output", "RGMII RXD2; strap PLLOFF"),
          P(24, "RXD1/TXDLY", "output", "RGMII RXD1; strap TXDLY"),
          P(25, "RXD0/RXDLY", "output", "RGMII RXD0; strap RXDLY (internal pull-up)"),
          P(26, "RXCTL/PHYAD2", "output", "RGMII RX_CTL; strap PHYAD2"),
          P(27, "RXC/PHYAD1", "output", "RGMII RXC; strap PHYAD1"),
          P(28, "DVDD_RG", "power_in", "RGMII I/O pad supply (3.3 V here: CFG_EXT 1, CFG_LDO 00)", 2.97, 3.63, RT33),
          P(29, "DVDD33", "power_in", "digital 3.3 V (the 1.0 V switcher's input)", 2.97, 3.63, RT33),
          P(30, "REG_OUT", "power_out", "1.0 V switching regulator output: to DVDD10 and AVDD10 only, through 2.2 uH"),
          P(31, "INTB/PMEB", "output", "interrupt, open drain"),
          P(32, "LED0/CFG_EXT", "bidir", "LED0; strap CFG_EXT"), P(33, "LED1/CFG_LDO0", "bidir", "LED1; strap CFG_LDO0"),
          P(34, "LED2/CFG_LDO1", "bidir", "LED2; strap CFG_LDO1"),
          P(35, "CLKOUT", "output", "125/25 MHz reference out (unused)"), P(36, "XTAL_IN", "input", "25 MHz crystal in"),
          P(37, "XTAL_OUT", "output", "25 MHz crystal out"),
          P(38, "AVDD10", "power_in", "analog 1.0 V", 0.95, 1.05, RT10),
          P(39, "RSET", "analog", "reference resistor, 2.49 k 1 % to ground"),
          P(40, "AVDD33", "power_in", "analog 3.3 V", 2.97, 3.63, RT33),
          P("EP", "GND", "ground", "exposed pad: ground (pin 41)")])

# ---- FT2232HL (FTDI, LQFP-64; KiCad's Interface_USB:FT2232HL): supply pins only, for the audit ------------------------
FT = "datasheets/txt/DS_FT2232H.txt"
PINS["FT2232HL"] = dict(
    part="FT2232HL", lcsc="C27882", package="LQFP-64 10 x 10 mm",
    source=FT + ": 3.3 pin table (lines 665-690); Table 5.2 (3210-3225) and 5.4 (3315-3330)",
    supply_only=True,
    pins=[P(n, "VCORE", "power_in", "+1.8 V core (from VREGOUT)", 1.62, 1.98, FT + ":3215 \"VCORE 1.62 1.80 1.98 V\"") for n in (12, 37, 64)] +
         [P(n, "VCCIO", "power_in", "+3.3 V I/O", 2.97, 3.63, FT + ":3217-3218 \"VCCIO Operating Supply ... 2.97 3.30 3.63 V\"") for n in (20, 31, 42, 56)] +
         [P(9, "VPLL", "power_in", "+3.3 V PHY PLL (ECP5-2ADC-2DAC rev A had 1.8 V here: REVB 12)", 3.0, 3.6,
            FT + ":3321 \"VPHY, VPLL PHY Operating Supply Voltage 3.0 3.3 3.6 V\""),
          P(4, "VPHY", "power_in", "+3.3 V USB PHY (rev A: 1.8 V, REVB 12)", 3.0, 3.6,
            FT + ":3321 \"VPHY, VPLL PHY Operating Supply Voltage 3.0 3.3 3.6 V\""),
          P(50, "VREGIN", "power_in", "+3.3 V into the 1.8 V regulator", 3.0, 3.6, FT + ":3221 \"VREGIN 3.00 3.30 3.60 V\""),
          P(49, "VREGOUT", "power_out", "+1.8 V out: to VCORE with 3.3 uF")] +
         [P(n, "GND", "ground", "ground") for n in (1, 5, 11, 15, 25, 35, 47, 51)] + [P(10, "AGND", "ground", "analog ground")])

# ---- 93LC56BT-I/OT (Microchip, SOT-23-6; KiCad's Memory_EEPROM:93LCxxBxxOT) ---------------------------------------------
EE = "datasheets/txt/93LC56BT-I_OT_C190271.txt"
PINS["93LC56B"] = dict(part="93LC56BT-I/OT", lcsc="C190271", package="SOT-23-6",
                       source=EE + ": SOT-23 pin figure; DC characteristics line 99",
                       pins=[P(1, "DO", "output", "data out"), P(2, "VSS", "ground", "ground"), P(3, "DI", "input", "data in"),
                             P(4, "CLK", "input", "clock"), P(5, "CS", "input", "chip select"),
                             P(6, "VCC", "power_in", "supply", 2.5, 5.5, EE + ":99-100 \"Industrial (I): TA = -40C to +85C, VCC = +1.8V to +5.5V\" (2.5 V taken: the 93LC's own floor)")])

# ---- USBLC6-2SC6 (ST, SOT-23-6) -----------------------------------------------------------------------------------------
PINS["USBLC6-2SC6"] = dict(part="USBLC6-2SC6", lcsc="C2827654", package="SOT-23-6",
                           source="datasheets/txt/USBLC6-2SC6_C2827654.txt: figure 1 (pin configuration)",
                           pins=[P(1, "I/O1", "passive", "line 1 (pass-through to pin 6)"), P(2, "GND", "ground", "ground"),
                                 P(3, "I/O2", "passive", "line 2 (pass-through to pin 4)"), P(4, "I/O2", "passive", "line 2"),
                                 P(5, "VBUS", "power_in", "rail reference: VBUS", 0.0, 5.5,
                                   "datasheets/txt/USBLC6-2SC6_C2827654.txt: VRWM 5.25 V (abs max 6 V); the USB-C's VBUS, 4.75-5.5 V"),
                                 P(6, "I/O1", "passive", "line 1")])

# ---- INA226 (TI, VSSOP-10): the drone input's voltage and current ---------------------------------------------------------
IN = "datasheets/txt/ina226.txt"
PINS["INA226"] = dict(part="INA226AIDGSR", lcsc="C49851", package="VSSOP-10",
                      source=IN + " (SBOS547C): Table 4-1 Pin Functions (line 121-134); 5.1 abs max (148-153)",
                      pins=[P(1, "A1", "input", "address"), P(2, "A0", "input", "address"), P(3, "ALERT", "output", "alert, open drain"),
                            P(4, "SDA", "bidir", "I2C data"), P(5, "SCL", "input", "I2C clock"),
                            P(6, "VS", "power_in", "supply 2.7-5.5 V", 2.7, 5.5, IN + ":134 \"VS 6 Analog Power supply, 2.7V to 5.5V.\""),
                            P(7, "GND", "ground", "ground"),
                            P(8, "VBUS", "analog", "bus voltage input, 0-36 V (abs max 40 V, line 153)"),
                            P(9, "IN-", "analog", "shunt, load side"), P(10, "IN+", "analog", "shunt, supply side")])

# ---- HR911130A (Hanrun RJ45 with 1000BASE-T magnetics and two LEDs) -------------------------------------------------------
PINS["HR911130A"] = dict(
    part="HR911130A", lcsc="C54408", package="RJ45 through-hole, 16.10 mm wide",
    source="datasheets/HR911130A_C54408.pdf (a drawing, no text): page 1 'Schematics' (P1-P10, LEDs 11-14), page 2 the mounting pattern",
    pins=[P(1, "TCT", "passive", "the four chip-side centre taps, joined inside"),
          P(2, "MDI0+", "passive", "pair 0 +"), P(3, "MDI0-", "passive", "pair 0 -"),
          P(4, "MDI1+", "passive", "pair 1 +"), P(7, "MDI1-", "passive", "pair 1 -"),
          P(5, "MDI2+", "passive", "pair 2 +"), P(6, "MDI2-", "passive", "pair 2 -"),
          P(8, "MDI3+", "passive", "pair 3 +"), P(9, "MDI3-", "passive", "pair 3 -"),
          P(10, "BS", "passive", "Bob Smith node: the line-side taps' 4 x 75 ohm meet a 1000 pF 2 kV to this pin: to ground"),
          P(11, "LEDG_A", "passive", "green LED anode (left LED)"), P(12, "LEDG_K", "passive", "green LED cathode"),
          P(14, "LEDY_A", "passive", "yellow LED anode (right LED)"), P(13, "LEDY_K", "passive", "yellow LED cathode"),
          P("SH1", "SHIELD", "passive", "shield peg"), P("SH2", "SHIELD", "passive", "shield peg")])


# ---- the 25 MHz oscillator (4-pin 3.2 x 2.5 mm, 3.3 V CMOS): the common pinout, confirmed against the chosen part's
# data sheet in gen/parts_board.py's note ----
PINS["OSC25"] = dict(part="CO32H4-25.000-33JDTSN", lcsc="C2925590", package="3.2 x 2.5 mm, 4 pads",
                     source="datasheets/CO32H4-25.000-33JDTSN_C2925590.pdf (HCI CO32H4, one page): its pad table (1 E/D or N.C., "
                            "2 ground, 3 output, 4 Vcc) and specifications (the 3.3 V column)",
                     pins=[P(1, "EN", "input", "tri-state: high or floating = on (70 % of VDD min), low = off"),
                           P(2, "GND", "ground", "ground"), P(3, "OUT", "output", "CMOS output, 15 pF"),
                           P(4, "VDD", "power_in", "supply", 1.8, 3.465, "datasheets/CO32H4-25.000-33JDTSN_C2925590.pdf: supply voltage columns 1.8 / 2.5 / 3.3 V, the -33 part is the 3.3 V version "
                             "(no tolerance printed; 3.3 V + 5 % taken, the coordinator's decision 2026-11-25)")])

# ---- the power chain (2026-11-25; data sheets from ti.com and aosmd.com in datasheets/, text in datasheets/txt/) -------
LM = "datasheets/txt/lm7480.txt"
PINS["LM7480"] = dict(
    part="LM74800MDRRR", lcsc="C7216630", package="WSON-12 (DRR) 3 x 3 mm, 0.5 mm pitch; exposed pad RTN left floating",
    source=LM + " (SNOSDD8, December 2022): Table 6-1 Pin Functions (lines 141-176); 7.3 ROC (228-237)",
    pins=[P(1, "DGATE", "output", "the ideal diode FET's gate (Q1)"), P(2, "A", "analog", "anode: Q1's source, the input"),
          P(3, "VSNS", "analog", "voltage sensing input (tied to SW and VS here)"),
          P(4, "SW", "analog", "top of the OV and UVLO ladders"), P(5, "OV", "input", "overvoltage threshold, 1.231 V rising"),
          P(6, "EN/UVLO", "input", "enable and undervoltage threshold, 1.231 V rising"), P(7, "GND", "ground", "ground"),
          P(8, "HGATE", "output", "the load switch FET's gate (Q2), dV/dt set by CdVdT"),
          P(9, "OUT", "analog", "Q2's source: the protected output"),
          P(10, "VS", "power_in", "supply: the FETs' common drains", 0.0, 65.0, LM + ":232 \"VS to GND 0 65 V\""),
          P(11, "CAP", "analog", "charge pump output: 100 nF to VS"),
          P(12, "C", "analog", "cathode: the FETs' common drains"),
          P("EP", "RTN", "nc", "exposed pad: \"Leave exposed pad floating. Do Not connect to GND plane.\" (line 176)")])
LMV = "datasheets/txt/lm61460.txt"
PINS["LM61460"] = dict(
    part="LM61460AANRJRR", lcsc="C2864505", package="VQFN-HR-14 (RJR0014A), 4 x 3.5 mm",
    source=LMV + " (SNVSBD5D, July 2022): Figure 6-1 and Table 6-1 (page 3); 7.2 ROC (line 251)",
    pins=[P(1, "BIAS", "analog", "internal LDO input: the output rail (below 12 V)"),
          P(2, "VCC", "power_out", "internal LDO output, 1 uF to AGND, no load"),
          P(3, "AGND", "ground", "analog ground"), P(4, "FB", "analog", "feedback, 1 V reference"),
          P(5, "PGOOD", "output", "power good, open drain"), P(6, "RT", "analog", "frequency set to AGND"),
          P(7, "EN/SYNC", "input", "enable (to VIN for always on) / sync"),
          P(8, "VIN1", "power_in", "input", 3.0, 36.0, LMV + ":251 \"Input voltage range after start-up 3 36 V\""),
          P(9, "PGND1", "ground", "power ground"), P(10, "SW", "output", "switch node"),
          P(11, "PGND2", "ground", "power ground"),
          P(12, "VIN2", "power_in", "input", 3.0, 36.0, LMV + ":251 \"Input voltage range after start-up 3 36 V\""),
          P(13, "RBOOT", "analog", "to CBOOT through 0 ohm (SW rise time)"), P(14, "CBOOT", "analog", "100 nF to SW")])
LMS = "datasheets/txt/lm76005.txt"
_PV = ('PVIN', 3.5, 60.0, LMS + ':285 "PVIN to PGND 3.5 60" (ROC; 65 V absolute, line 252)')
PINS["LM76005"] = dict(
    part="LM76005RNPR", lcsc="C2866241", package="WQFN-30 (RNP0030B), 4 x 6 mm",
    source=LMS + " (SNVSBK5A, July 2020): Figure 5-1 and Pin Functions (lines 131-247); 6.3 ROC (lines 282-306)",
    pins=[P(1, "SW", "output", "switch node")] + [P(n, "SW", "passive", "switch node (more pins: passive for ERC)") for n in (2, 3, 4, 5)] +
         [P(6, "BOOT", "analog", "470 nF to SW"),
          P(7, "NC", "nc", "not connected: left floating (\"Leave pins 7 and 23 floating\")"),
          P(8, "VCC", "power_out", "internal bias LDO output: 2.2 uF to GND, no load"),
          P(9, "BIAS", "power_in", "the VCC LDO's optional input: the 5 V output", 0.0, 24.0, LMS + ':292 "BIAS input used 0 Lower of (VIN + 0.3) or 24" (lines 292-294)'),
          P(10, "RT", "analog", "frequency: RT to AGND"), P(11, "SS/TRK", "analog", "soft start capacitor"),
          P(12, "FB", "analog", "feedback, 1.006 V"), P(13, "AGND", "ground", "analog ground"),
          P(14, "AGND", "ground", "analog ground"), P(15, "AGND", "ground", "analog ground"),
          P(16, "PGOOD", "output", "power good, open drain (20 V max)"),
          P(17, "SYNC/MODE", "input", "high: forced PWM; low: PFM at light load"),
          P(18, "EN", "input", "precision enable (to VIN allowed)"),
          P(19, "NC", "passive", "not connected inside: to ground copper (its pin table)"),
          P(20, "PVIN", "power_in", "input", *_PV[1:]), P(21, "PVIN", "power_in", "input", *_PV[1:]),
          P(22, "PVIN", "power_in", "input", *_PV[1:]),
          P(23, "NC", "nc", "not connected: left floating (distance from PVIN to ground)"),
          P(24, "PGND", "ground", "power ground"), P(25, "PGND", "ground", "power ground"), P(26, "PGND", "ground", "power ground")] +
         [P(n, "NC", "passive", "not connected inside: to ground copper (its pin table)") for n in (27, 28, 29, 30)] +
         [P("EP", "DAP", "ground", "exposed pad: ground, thermal vias")])
# ---- the telemetry sheet (docs/TELEMETRY.md, 2026-11-25) --------------------------------------------------------------
ADS = "datasheets/txt/ads7128.txt"
PINS["ADS7128"] = dict(
    part="ADS7128IRTER", lcsc="C2867992", package="WQFN-16 (RTE0016C), 3 x 3 mm, 1.68 mm pad",
    source=ADS + " (SBAS868A, May 2020): pin figure and Pin Functions (lines 180-235); Table 2, the ADDR resistors (lines 1018-1036)",
    pins=[P(15, "AIN0", "analog", "channel 0"), P(16, "AIN1", "analog", "channel 1"), P(1, "AIN2", "analog", "channel 2"),
          P(2, "AIN3", "analog", "channel 3"), P(3, "AIN4", "analog", "channel 4"), P(4, "AIN5", "analog", "channel 5"),
          P(5, "AIN6", "analog", "channel 6"), P(6, "AIN7", "analog", "channel 7"),
          P(7, "AVDD", "power_in", "analog supply and the ADC's reference", 2.35, 5.5, ADS + ' 6.3 ROC: "AVDD 2.35 5.5 V"'),
          P(8, "DECAP", "power_out", "the internal supply's 1 uF"),
          P(9, "GND", "ground", "ground"),
          P(10, "DVDD", "power_in", "digital I/O supply", 1.65, 5.5, ADS + ' 6.3 ROC: "DVDD 1.65 5.5 V"'),
          P(11, "ADDR", "analog", "address: to DECAP (R1 = 0 ohm): 0x17"), P(12, "ALERT", "output", "open drain"),
          P(13, "SCL", "input", "I2C clock"), P(14, "SDA", "bidir", "I2C data"),
          P("EP", "PAD", "ground", "thermal pad: ground")])
TLVO = "datasheets/txt/tlv9001.txt"
PINS["TLV9001"] = dict(
    part="TLV9001IDBVR", lcsc="C398363", package="SOT-23-5 (DBV)",
    source=TLVO + ": the DBV pin figure and table (OUT 1, V- 2, IN+ 3, IN- 4, V+ 5); ROC 1.8-5.5 V",
    pins=[P(1, "OUT", "output", "output"), P(2, "V-", "power_in", "negative supply: ground", 0.0, 0.0, TLVO + ": single supply, V- at ground"),
          P(3, "+", "input", "non-inverting input"), P(4, "-", "input", "inverting input"),
          P(5, "V+", "power_in", "supply", 1.8, 5.5, TLVO + ' ROC: "Supply voltage, VS = (V+) - (V-) 1.8 5.5 V"')])
BME = "datasheets/txt/bme688.txt"
PINS["BME688"] = dict(
    part="BME688", lcsc="C3664478", package="LGA-8, 3 x 3 x 0.93 mm",
    source=BME + " (Bosch BST-BME688-DS000): pin table (lines 2719-2738); I2C address 0x76 with SDO to GND (line 2350)",
    pins=[P(1, "GND", "ground", "ground"), P(2, "CSB", "input", "chip select: to VDDIO for I2C"),
          P(3, "SDI", "bidir", "I2C SDA"), P(4, "SCK", "input", "I2C SCL"),
          P(5, "SDO", "input", "address LSB: GND = 0x76"),
          P(6, "VDDIO", "power_in", "interface supply", 1.2, 3.6, BME + ':228 "VDDIO 1.2 1.6 3.6 V"'),
          P(7, "GND", "ground", "ground"),
          P(8, "VDD", "power_in", "supply", 1.71, 3.6, BME + ":225 \"VDD ripple max. 50 mVpp 1.71 1.8 3.6 V\"")])
LSM = "datasheets/txt/lsm6dso.txt"
PINS["LSM6DSO"] = dict(
    part="LSM6DSOTR", lcsc="C2655100", package="LGA-14, 2.5 x 3 x 0.83 mm",
    source=LSM + " (DS12140 Rev 2): Table 1, pin description (lines 274-335); address 110101xb, SA0 to GND: 0x6A (line 864)",
    pins=[P(1, "SDO/SA0", "input", "address LSB: GND = 0x6A"), P(2, "SDX", "input", "aux SPI: to VDDIO or GND (GND)"),
          P(3, "SCX", "input", "aux SPI: to VDDIO or GND (GND)"), P(4, "INT1", "output", "interrupt 1"),
          P(5, "VDDIO", "power_in", "I/O supply", 1.62, 3.6, LSM + ":20 \"Independent IO supply (1.62 V)\"; VDDIO to 3.6 V"),
          P(6, "GND", "ground", "ground"), P(7, "GND", "ground", "ground"),
          P(8, "VDD", "power_in", "supply", 1.71, 3.6, LSM + ":524 \"Vdd Supply voltage 1.71 1.8 3.6 V\""),
          P(9, "INT2", "output", "interrupt 2"), P(10, "OCS_AUX", "nc", "leave unconnected"),
          P(11, "SDO_AUX", "nc", "leave unconnected"), P(12, "CS", "input", "to VDDIO: I2C"),
          P(13, "SCL", "input", "I2C clock"), P(14, "SDA", "bidir", "I2C data")])
LV2 = "datasheets/txt/sn74lvc2g17.txt"
PINS["LVC2G17"] = dict(
    part="SN74LVC2G17DCKR", lcsc="C50714", package="SC-70-6 (DCK)",
    source=LV2 + ": DCK pin figure (1A 1, GND 2, 2A 3, 2Y 4, VCC 5, 1Y 6); ROC 1.65-5.5 V, +-24 mA at 3.3 V",
    pins=[P(1, "1A", "input", "input 1"), P(2, "GND", "ground", "ground"), P(3, "2A", "input", "input 2"),
          P(4, "2Y", "output", "output 2"), P(5, "VCC", "power_in", "supply", 1.65, 5.5, LV2 + ' ROC: "VCC Supply voltage 1.65 5.5 V"'),
          P(6, "1Y", "output", "output 1")])
TSW = "datasheets/txt/tps22918.txt"
PINS["TPS22918"] = dict(
    part="TPS22918DBVR", lcsc="C131941", package="SOT-23-6 (DBV)",
    source=TSW + ": pin figure and Pin Functions (lines 150-180); 7.3 ROC (lines 216-220)",
    pins=[P(1, "VIN", "power_in", "switch input", 0.0, 5.5, TSW + ':218 "VIN Input voltage 0 5.5 V"'),
          P(2, "GND", "ground", "ground"), P(3, "ON", "input", "active high, do not float"),
          P(4, "CT", "analog", "slew rate capacitor (or open)"), P(5, "QOD", "analog", "quick output discharge: to VOUT"),
          P(6, "VOUT", "power_out", "switch output")])
EMC = "datasheets/txt/femdrw128g.txt"
_VCC = (2.7, 3.6, EMC + ':780 "Power of VCC VCC 2.7V 3.3V 3.6V"')
_VCCQ = (2.7, 3.6, EMC + ':782 "Power of VCCQ (Low Perf.) VCCQ 2.7V 3.3V 3.6V 52MHz CLK SDR/DDR"')
PINS["EMMC153"] = dict(
    part="FEMDRW128G-88A19 (Foresee, 128 GB, -40 to 85 C; the JEDEC 153-ball map; rp16, the Kingston EMMC128-IY29-5B111 before)", lcsc="C719928",
    package="FBGA-153, 11.5 x 13 mm, 0.5 mm pitch (KiCad LFBGA-153_11.5x13mm_Layout14x14_P0.5mm)",
    source=EMC + " (Foresee FEMDRW128G-88A19, the same JEDEC ball map): Table 2, the ball array (lines 240-330: P6, the eleventh VSS, is on the next page); Table 11 "
           "(lines 775-795): pull-ups, series resistors, capacitors.  Only the balls used here are drawn; the rest are NC/RFU",
    pins=[P("A3", "DAT0", "bidir", "data 0"), P("A4", "DAT1", "bidir", "data 1"), P("A5", "DAT2", "bidir", "data 2"),
          P("B2", "DAT3", "bidir", "data 3"), P("B3", "DAT4", "bidir", "data 4"), P("B4", "DAT5", "bidir", "data 5"),
          P("B5", "DAT6", "bidir", "data 6"), P("B6", "DAT7", "bidir", "data 7"), P("M5", "CMD", "bidir", "command"),
          P("M6", "CLK", "input", "clock"), P("K5", "RSTN", "input", "hardware reset, active low"),
          P("H5", "DS", "output", "HS400 data strobe: unused at HS52"),
          P("C2", "VDDI", "power_out", "internal node: 1 uF to ground")] +
         [P(b, "VCCQ", "power_in", "host interface supply (3.3 V: HS52)", *_VCCQ) for b in ("C6", "M4", "N4", "P3", "P5")] +
         [P(b, "VCC", "power_in", "flash supply", *_VCC) for b in ("E6", "F5", "J10", "K9")] +
         [P(b, "VSS", "ground", "ground") for b in ("J5", "A6", "C4", "E7", "G5", "H10", "K8", "N2", "N5", "P4", "P6")])
T16 = "datasheets/txt/tca6416a.txt"
PINS["TCA6416A"] = dict(
    part="TCA6416ARTWR", lcsc="C182336", package="WQFN-24 (RTW) 4 x 4 mm, exposed pad",
    source=T16 + " (SCPS194F, January 2023): Table 5-1 Pin Functions, the QFN (RTW) column (lines 225-260); 6.3 ROC; "
                 "RθJC(bot) 10.7 C/W: the RTW's exposed pad (line 354), to ground",
    pins=[P(k + 1, "P0%d" % k, "bidir", "port 0 bit %d (push-pull; an input at power-on)" % k) for k in range(8)] +
         [P(9, "GND", "ground", "ground")] +
         [P(10 + k, "P1%d" % k, "bidir", "port 1 bit %d (push-pull; an input at power-on)" % k) for k in range(8)] +
         [P(18, "ADDR", "input", "address: GND 0x20, VCCP 0x21"),
          P(19, "SCL", "input", "I2C clock (pulled up to VCCI)"), P(20, "SDA", "bidir", "I2C data (pulled up to VCCI)"),
          P(21, "VCCP", "power_in", "the P ports' supply", 1.65, 5.5, T16 + ": 6.3 ROC VCCP 1.65-5.5 V"),
          P(22, "INT", "output", "interrupt, open drain"),
          P(23, "VCCI", "power_in", "the I2C side's supply", 1.65, 5.5, T16 + ": 6.3 ROC VCCI 1.65-5.5 V"),
          P(24, "RESET", "input", "active-low reset (pulled up)"),
          P("EP", "EP", "ground", "exposed pad: ground")])
TCA = "datasheets/txt/tca4307.txt"
PINS["TCA4307"] = dict(
    part="TCA4307DGKR", lcsc="C880333", package="VSSOP-8 (DGK)",
    source=TCA + " (SCPS270B): the DGK pin figure and Pin Functions (lines 98-140); ROC VCC 2.3-5.5 V (line 190)",
    pins=[P(1, "EN", "input", "active-high enable"), P(2, "SCLOUT", "bidir", "the card side (the F9P's cable)"),
          P(3, "SCLIN", "bidir", "the backplane side (the FPGA)"), P(4, "GND", "ground", "ground"),
          P(5, "READY", "output", "open drain: connected when high (10 k up)"),
          P(6, "SDAIN", "bidir", "the backplane side (the FPGA)"), P(7, "SDAOUT", "bidir", "the card side"),
          P(8, "VCC", "power_in", "supply", 2.3, 5.5, TCA + ':190 "VCC Supply voltage 2.3 5.5"')])
# (2026-12-25) ordered in the TCA4307's place (gen/parts.BOM_SWAP_REF): TI draws the same DGK pins, pin by pin
TCA9 = "datasheets/txt/tca9511a.txt"
PINS["TCA9511A"] = dict(
    part="TCA9511ADGKR", lcsc="C1855780", package="VSSOP-8 (DGK)",
    source=TCA9 + " (SCPS272C): figure 5-1 and table 5-1 (lines 113-153); ROC VCC 2.3-5.5 V (line 200)",
    pins=[P(1, "EN", "input", "active-high enable, 0.7 x VCC at least (line 267)"), P(2, "SCLOUT", "bidir", "the card side (the F9P's cable)"),
          P(3, "SCLIN", "bidir", "the backplane side (the FPGA)"), P(4, "GND", "ground", "ground"),
          P(5, "READY", "output", "open drain: connected when high (10 k up)"),
          P(6, "SDAIN", "bidir", "the backplane side (the FPGA)"), P(7, "SDAOUT", "bidir", "the card side"),
          P(8, "VCC", "power_in", "supply", 2.3, 5.5, TCA9 + ':200 "VCC Supply voltage 2.3 5.5"')])
TPM = "datasheets/txt/tps2121.txt"
PINS["TPS2121"] = dict(
    part="TPS2121RUXR", lcsc="C485916", package="VQFN-HR-12 (RUX) 2 x 2.5 mm",
    source=TPM + " (SLVSEA3F, August 2020): Pin Functions (lines 157-198); 7.3 ROC (243-258)",
    pins=[P(1, "OUT", "power_out", "output"), P(8, "OUT", "passive", "output (the second OUT pin: passive, so ERC does not see two drivers)"),
          P(7, "IN1", "power_in", "source 1 (priority): the drone buck's 5 V", 2.8, 22.0, TPM + ":246 \"VIN1 , VIN2 Input Voltage Range(1) IN1, IN2 2.8 22 V\""),
          P(2, "IN2", "power_in", "source 2: USB-C VBUS", 2.8, 22.0, TPM + ":246 \"VIN1 , VIN2 Input Voltage Range(1) IN1, IN2 2.8 22 V\""),
          P(3, "CP2", "input", "comparator input: GND (not used)"), P(4, "OV2", "input", "IN2 overvoltage, 1.06 V"),
          P(5, "OV1", "input", "IN1 overvoltage: GND (not used)"), P(6, "PR1", "input", "priority: IN1 valid above 1.06 V"),
          P(9, "ST", "output", "status: GND (not used)"), P(10, "ILIM", "analog", "current limit resistor"),
          P(11, "SS", "analog", "soft start capacitor"), P(12, "GND", "ground", "ground")])
TLV = "datasheets/txt/tlv62569.txt"
PINS["TLV62569"] = dict(
    part="TLV62569DBVR", lcsc="C141836", package="SOT-23-5 (DBV)",
    source=TLV + ": Pin Functions (lines 182-196); ROC line 244",
    pins=[P(1, "EN", "input", "enable"), P(2, "GND", "ground", "ground"), P(3, "SW", "output", "switch node"),
          P(4, "VIN", "power_in", "input", 2.5, 5.5, TLV + ":244 \"VIN Input voltage 2.5 5.5 V\""),
          P(5, "FB", "analog", "feedback, 0.6 V")])
PINS["AO4262E"] = dict(
    part="AO4262E", lcsc="C431178", package="SOIC-8",
    source="datasheets/txt/AO4262E.txt (AOS): SOIC-8 top view, the standard MOSFET pinout (1-3 S, 4 G, 5-8 D); 60 V, +-20 V VGS, 6.5 mohm",
    pins=[P(n, "S", "passive", "source") for n in (1, 2, 3)] + [P(4, "G", "input", "gate")] +
         [P(n, "D", "passive", "drain") for n in (5, 6, 7, 8)])
# ---- netlist rp13 (2026-12-01): the level converter and the configuration watchdog --------------------------------------
A112 = "datasheets/txt/ads112c04.txt"
PINS["ADS112C04"] = dict(
    part="ADS112C04IRTER", lcsc="C2670434", package="WQFN-16 (RTE0016D), 3 x 3 mm, 0.8 mm pad",
    source=A112 + " (SBAS894A, October 2018): the RTE pin figure (lines 166-193) and Pin Functions (196-220), the two "
           "compared; Table 14, the address pins (2378-2395; line 2387: 0x47); 9.1.3, unused pins (3152-3162); the RTE0016D drawing (4715-4775)",
    pins=[P(1, "RESET", "input", "reset, active low: to DVDD when unused (9.1.3)"),
          P(2, "DGND", "ground", "digital ground"),
          P(3, "AVSS", "ground", "negative analog supply: ground (unipolar)"),
          P(4, "AIN3", "analog", "analog input 3"), P(5, "AIN2", "analog", "analog input 2"),
          P(6, "REFN", "analog", "negative reference input: unused, left floating (9.1.3)"),
          P(7, "REFP", "analog", "positive reference input: unused, left floating (9.1.3)"),
          P(8, "AIN1", "analog", "analog input 1"), P(9, "AIN0", "analog", "analog input 0"),
          P(10, "AVDD", "power_in", "positive analog supply", 2.3, 5.5,
            A112 + ':263 "Unipolar analog power supply AVDD to AVSS 2.3 5.5"'),
          P(11, "DVDD", "power_in", "positive digital supply", 2.3, 5.5, A112 + ':269 "Digital power supply DVDD to DGND 2.3 5.5"'),
          P(12, "DRDY", "output", "data ready, active low: unused, left open (9.1.3)"),
          P(13, "SDA", "bidir", "I2C data"), P(14, "SCL", "input", "I2C clock"),
          P(15, "A0", "input", "address select 0: to SCL (with A1 on DVDD: 100 0111, 0x47)"),
          P(16, "A1", "input", "address select 1: to DVDD"),
          P("EP", "PAD", "ground", "thermal pad: to AVSS (its pin table)")])
M636 = "datasheets/txt/max6369.txt"
PINS["MAX6369"] = dict(
    part="MAX6369KA+T", lcsc="C128613", package="SOT23-8 (KA)",
    source=M636 + " (MAX6369-MAX6374, 19-1676): the pin figure (lines 297-309) and Pin Description (315-330), the two "
           "compared; Table 1 and the electrical table, the SET codes (153-184); tWDO 100-300 ms, open drain",
    pins=[P(1, "WDI", "input", "watchdog input: any edge clears the timer; 100 k or less to ground if it can be undriven"),
          P(2, "GND", "ground", "ground"),
          P(3, "N.C.", "nc", "not connected: make no connection"),
          P(4, "SET0", "input", "timing select 0"), P(5, "SET1", "input", "timing select 1"),
          P(6, "SET2", "input", "timing select 2 (SET2 SET1 SET0 = 011: disabled; 110: 10-30 s)"),
          P(7, "WDO", "output", "watchdog output, open drain: low for 100-300 ms on a time-out"),
          P(8, "VCC", "power_in", "supply", 2.5, 5.5, M636 + ':116 "Operating Voltage Range VCC 2.5 5.5 V"')])
# the power chain's tables, by the value the netlist carries (tools/pin_audit_config.py reads this)
POWER_TABLES = {"LM7480": "LM74800", "LM61460": "LM61460", "LM76005": "LM76005", "ADS7128": "ADS7128", "TLV9001": "TLV9001",
                "BME688": "BME688", "LSM6DSO": "LSM6DSO", "LVC2G17": "74LVC2G17", "TPS22918": "TPS22918", "EMMC153": "eMMC 128GB",
                "TCA4307": "TCA4307", "TCA9511A": "TCA9511A", "TPS2121": "TPS2121", "TLV62569": "TLV62569", "TCA6416A": "TCA6416A",
                "ADS112C04": "ADS112C04", "MAX6369": "MAX6369"}


def merge(into):
    import pintables as _pt
    _pt.POWER_TABLES = {v: k for k, v in POWER_TABLES.items()}      # value -> table key, for the audit
    for k, v in PINS.items():
        assert k not in into, "pin table %s defined twice" % k
        into[k] = v
