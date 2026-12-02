"""Symbols for the parts DroneChirp-ECP5 adds (gen/symbols.py holds the pod's; its CUSTOM and STOCK take these in).

Pin numbers, names and types come from gen/pintables_board.py (and, for the ECP5, from Lattice's CSV through gen/fpga.py);
a symbol only says which side each pin sits on.
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))
sys.path.insert(0, HERE)
import kisch
from kisch import _hdr, _pin, _rect
import pintables as PT

G = 2.54
KIND = {"power_in": "power_in", "power_out": "power_out", "ground": "power_in", "input": "input", "output": "output",
        "bidir": "bidirectional", "passive": "passive", "nc": "no_connect", "analog": "passive"}


def _tab(key):
    return {p["num"]: p for p in PT.PINS[key]["pins"]}


def grid(v):
    return round(round(v / 1.27) * 1.27, 2)


def multi_symbol(name, ref, units, keywords, value=None, check_key=None):
    """A multi-unit box symbol.  units: list of dicts with left/right/top/bottom (lists of pin numbers or None for a
    gap), w (width), and optional top_pitch/bottom_pitch.  Each pin's name and type come from PT.PINS[check_key].
    Every pin of the table is placed exactly once (asserted)."""
    tab = _tab(check_key)
    used = [n for u in units for side in ("left", "right", "top", "bottom") for n in u.get(side, []) if n]
    missing = set(tab) - set(used)
    extra = [n for n in used if n not in tab]
    dup = {n for n in used if used.count(n) > 1}
    assert not missing and not extra and not dup, (name, "missing", sorted(missing)[:10], "extra", extra[:10], "dup", dup)
    body, maxtop = [], 0.0
    for ui, u in enumerate(units, 1):
        Lf, Rt, Tp, Bt = (u.get(k, []) for k in ("left", "right", "top", "bottom"))
        rows = max(len(Lf), len(Rt), 1)
        hh = rows * G / 2.0 + G / 2.0
        hw = u["w"] / 2.0
        tpitch, bpitch = u.get("top_pitch", G), u.get("bottom_pitch", G)
        maxtop = max(maxtop, hh + 5.08)
        body.append('(symbol "%s_%d_1"' % (name, ui))
        body.append(_rect(-hw, hh, hw, -hh))
        if u.get("title"):
            body.append('(text "%s" (at 0 %.2f 0) (effects (font (size 1.27 1.27) (bold yes))))' % (u["title"], hh - 1.6))
        y0 = hh - G
        for i, n in enumerate(Lf):
            if n:
                p = tab[n]
                body.append(_pin(n, p["name"], -hw - 5.08, y0 - i * G, 0, 5.08, KIND[p["kind"]]))
        for i, n in enumerate(Rt):
            if n:
                p = tab[n]
                body.append(_pin(n, p["name"], hw + 5.08, y0 - i * G, 180, 5.08, KIND[p["kind"]]))
        for i, n in enumerate(Tp):
            if n:
                x = grid(-(len(Tp) - 1) * tpitch / 2.0 + i * tpitch)
                p = tab[n]
                body.append(_pin(n, p["name"], x, hh + 5.08, 270, 5.08, KIND[p["kind"]]))
        for i, n in enumerate(Bt):
            if n:
                x = grid(-(len(Bt) - 1) * bpitch / 2.0 + i * bpitch)
                p = tab[n]
                body.append(_pin(n, p["name"], x, -hh - 5.08, 90, 5.08, KIND[p["kind"]]))
        body.append(')')
    out = _hdr(name, ref, value or name, maxtop, keywords=keywords) + body + ['(embedded_fonts no)', ')']
    return "\n".join(out), {}


# ---- the ECP5 -------------------------------------------------------------------------------------------------------
def ecp5_units():
    """The ECP5's units, in this order (gen/sch_fpga.py names them): bank 0, 1, 2, 3, 6, 7; bank 8 with configuration and
    JTAG; DCU0; DCU1; core supplies; ground."""
    import fpga as F
    B = F.BALLS

    def io(bank):
        return sorted((b for b, d in B.items() if d["io"] and d["bank"] == str(bank)),
                      key=lambda b: (B[b]["func"][:2], int(''.join(c for c in B[b]["func"][2:] if c.isdigit())), B[b]["func"][-1]))

    def vio(bank):
        return F.by_func("VCCIO%d" % bank)

    units = []
    for bank in (0, 1, 2, 3, 6, 7):
        pins = io(bank)
        half = (len(pins) + 1) // 2
        units.append(dict(left=pins[:half], right=pins[half:], top=vio(bank), w=66.04, top_pitch=7.62, title="BANK %d" % bank))
    cfg = ["U3", "U4", "T4", "R4", "W3", "V3", "Y3"]                     # CCLK CFG_0 CFG_1 CFG_2 PROGRAMN INITN DONE
    jtag = ["T5", "U5", "R5", "V4"]                                      # TCK TMS TDI TDO
    units.append(dict(left=cfg + [None] + jtag, right=io(8), top=vio(8), w=66.04, top_pitch=7.62, title="BANK 8 / CONFIG"))
    for d in (0, 1):
        f = lambda p: F.by_func(p)
        left = f("REFCLKP_D%d" % d) + f("REFCLKN_D%d" % d) + [None] + \
            f("HDRXP0_D%dCH0" % d) + f("HDRXN0_D%dCH0" % d) + [None] + f("HDRXP0_D%dCH1" % d) + f("HDRXN0_D%dCH1" % d)
        right = f("HDTXP0_D%dCH0" % d) + f("HDTXN0_D%dCH0" % d) + [None] + f("HDTXP0_D%dCH1" % d) + f("HDTXN0_D%dCH1" % d)
        top = f("VCCA%d" % d) + [None] + f("VCCAUXA%d" % d) + [None] + f("VCCHTX0_D%dCH0" % d) + \
            f("VCCHTX1_D%dCH1" % d) + [None] + f("VCCHRX0_D%dCH0" % d) + f("VCCHRX1_D%dCH1" % d)
        bottom = ["W10", "W11"] if d == 0 else []                       # RESERVED (DCU0's ATST pair): no connection
        units.append(dict(left=left, right=right, top=top, bottom=bottom, w=76.2, top_pitch=5.08, bottom_pitch=7.62,
                          title="SERDES DCU%d" % d))
    units.append(dict(top=F.balls_of("vcc") + [None, None] + F.balls_of("vccaux"), w=132.08, top_pitch=5.08, left=[], right=[],
                      title="CORE 1.2 V AND VCCAUX 2.5 V"))
    gnd = F.balls_of("gnd")
    half = (len(gnd) + 1) // 2
    units.append(dict(left=gnd[:half], right=gnd[half:] + [None, "K16", "K17"], w=20.32, title="GND"))
    return units


def ecp5():
    return multi_symbol("LFE5UM5G-45F-8BG381C", "U", ecp5_units(),
                        "Lattice ECP5-5G FPGA, 44k LUTs, 4 SerDes channels to 5 Gb/s, caBGA-381 (also fits the -25F: no DCU1)",
                        check_key="LFE5UM5G-45F")


def mc100ep196b():
    return multi_symbol("MC100EP196B", "U", [dict(
        left=["4", "5", "6", None, "10", "11", "12", "16", None, "7", "8", "3", None, "17"],
        right=["21", "20", None, "15", "14", None, "23", "25", "26", "27", "29", "30", "31", "32", "1", "2"],
        top=["13", "18", "19", "22"], bottom=["9", "24", "28", "EP"], w=35.56, top_pitch=5.08, bottom_pitch=5.08)],
        "onsemi MC100EP196B 3.3 V ECL programmable delay, 10 ps steps, 2.2-12.4 ns, FTUNE, QFN-32", check_key="MC100EP196B")


def w9825g6kh():
    t = _tab("W9825G6KH")
    addr = ["23", "24", "25", "26", "29", "30", "31", "32", "33", "34", "22", "35", "36", None, "20", "21", None, "38", "37",
            "19", "18", "17", "16", None, "15", "39"]
    dq = ["2", "4", "5", "7", "8", "10", "11", "13", "42", "44", "45", "47", "48", "50", "51", "53", None, "40"]
    return multi_symbol("W9825G6KH", "U", [dict(left=addr, right=dq, top=["1", "14", "27", "3", "9", "43", "49"],
                                                 bottom=["28", "41", "54", "6", "12", "46", "52"], w=27.94)],
                        "Winbond W9825G6KH 256 Mbit (32 MB) SDR SDRAM, 16 bits, 166 MHz, TSOP-II 54", check_key="W9825G6KH")


def rtl8211f():
    left = ["20", "19", "18", "17", "16", "15", None, "27", "26", "25", "24", "23", "22", None, "13", "14", "31", "12", None,
            "36", "37", "35"]
    right = ["1", "2", "4", "5", "6", "7", "9", "10", None, "32", "33", "34", None, "30", "39"]
    top = ["11", "40", "29", "28", "3", "8", "38", "21"]
    return multi_symbol("RTL8211F", "U", [dict(left=left, right=right, top=top, bottom=["EP"], w=35.56, top_pitch=5.08)],
                        "Realtek RTL8211FI-CG 10/100/1000 Ethernet PHY, RGMII, internal 1.0 V switcher, QFN-40", check_key="RTL8211F")


def hr911130a():
    return multi_symbol("HR911130A", "J", [dict(left=["2", "3", "4", "7", "5", "6", "8", "9", None, "1", None, "11", "14", None, "12", "13"],
                                                 right=["10", None, "SH1", "SH2"], w=22.86)],
                        "Hanrun HR911130A RJ45 with 1000BASE-T magnetics, Bob Smith termination and two LEDs", check_key="HR911130A")


def ina226():
    return multi_symbol("INA226", "U", [dict(left=["10", "9", None, "8"], right=["4", "5", "3", None, "2", "1"],
                                             top=["6"], bottom=["7"], w=20.32)],
                        "TI INA226 36 V current and bus voltage monitor, I2C, VSSOP-10", check_key="INA226")


def osc4():
    return multi_symbol("OSC4", "X", [dict(left=["1"], right=["3"], top=["4"], bottom=["2"], w=12.7)],
                        "4-pad crystal oscillator, CMOS output, enable", check_key="OSC25")


def lm7480():
    return multi_symbol("LM7480", "U", [dict(left=["2", "3", None, "4", "5", "6"], right=["12", None, "1", None, "8", None, "9", None, "11"],
                                             top=["10"], bottom=["7", "EP"], w=25.4)],
                        "TI LM74800 ideal diode and load switch controller, back-to-back N-FETs, 3-65 V, WSON-12", check_key="LM7480")


def lm61460():
    return multi_symbol("LM61460", "U", [dict(left=["7", "6", None, "1", "2"], right=["10", "14", "13", None, "4", "5"],
                                              top=["8", "12"], bottom=["3", "9", "11"], w=25.4)],
                        "TI LM61460 36 V 6 A synchronous buck, internal compensation, VQFN-HR-14", check_key="LM61460")


def lm76005():
    return multi_symbol("LM76005", "U", [dict(left=["20", "21", "22", None, "18", "17", None, "10", "11"],
                                              right=["1", "2", "3", "4", "5", None, "6", None, "8", "9", None, "12", None, "16"],
                                              top=["7", "23"], bottom=["13", "14", "15", "24", "25", "26", "19", "27", "28", "29", "30", "EP"],
                                              w=30.48)],
                        "TI LM76005 60 V 5 A synchronous buck, internal compensation, WQFN-30 (RNP)", check_key="LM76005")


def ads7128():
    return multi_symbol("ADS7128", "U", [dict(left=["15", "16", "1", "2", "3", "4", "5", "6"], right=["14", "13", None, "12", None, "11"],
                                              top=["7", "10", "8"], bottom=["9", "EP"], w=22.86)],
                        "TI ADS7128 8-channel 12-bit I2C ADC with GPIOs, WQFN-16", check_key="ADS7128")


def tlv9001():
    return multi_symbol("TLV9001", "U", [dict(left=["3", "4"], right=["1"], top=["5"], bottom=["2"], w=12.7)],
                        "TI TLV9001 rail-to-rail CMOS op amp, 1 MHz, SOT-23-5", check_key="TLV9001")


def bme688():
    return multi_symbol("BME688", "U", [dict(left=["3", "4", "2", "5"], right=[], top=["8", "6"], bottom=["1", "7"], w=15.24)],
                        "Bosch BME688 pressure, humidity, temperature (and gas) sensor, I2C, LGA-8", check_key="BME688")


def lsm6dso():
    return multi_symbol("LSM6DSO", "U", [dict(left=["14", "13", "12", "1"], right=["4", "9", None, "10", "11"], top=["8", "5"],
                                              bottom=["6", "7", "2", "3"], w=20.32)],
                        "ST LSM6DSO 6-axis IMU, I2C, LGA-14", check_key="LSM6DSO")


def lvc2g17():
    return multi_symbol("74LVC2G17", "U", [dict(left=["1", "3"], right=["6", "4"], top=["5"], bottom=["2"], w=12.7)],
                        "dual Schmitt-trigger buffer, SC-70-6", check_key="LVC2G17")


def tps22918():
    return multi_symbol("TPS22918", "U", [dict(left=["1", "3"], right=["6", "5", "4"], bottom=["2"], w=15.24)],
                        "TI TPS22918 5.5 V 2 A load switch, SOT-23-6", check_key="TPS22918")


def emmc153():
    return multi_symbol("EMMC153", "U", [dict(left=["M6", "M5", None, "A3", "A4", "A5", "B2", "B3", "B4", "B5", "B6", None, "K5", "H5"],
                                              right=["C2", None, "P6"], top=["E6", "F5", "J10", "K9", None, "C6", "M4", "N4", "P3", "P5"],
                                              bottom=["J5", "A6", "C4", "E7", "G5", "H10", "K8", "N2", "N5", "P4"], w=30.48)],
                        "eMMC 5.1, JEDEC FBGA-153 (only the used balls drawn)", check_key="EMMC153")


def tca4307():
    return multi_symbol("TCA4307", "U", [dict(left=["6", "3", None, "1"], right=["7", "2", None, "5"], top=["8"], bottom=["4"],
                                              w=17.78)],
                        "TI TCA4307 hot-swap I2C buffer with stuck-bus recovery, VSSOP-8", check_key="TCA4307")


def tca6416a():
    return multi_symbol("TCA6416A", "U", [dict(left=["20", "19", None, "24", None, "22", None, None, "18"],
                                               right=["1", "2", "3", "4", "5", "6", "7", "8", None,
                                                      "10", "11", "12", "13", "14", "15", "16", "17"],
                                               top=["23", "21"], bottom=["9", "EP"], w=20.32)],
                        "TI TCA6416A 16-bit I2C I/O expander, two supplies, WQFN-24", check_key="TCA6416A")


def tps2121():
    return multi_symbol("TPS2121", "U", [dict(left=["7", None, "2", None, "6", None, "4", None, "3", "5"], right=["1", "8", None, "10", None, "11", None, "9"],
                                              bottom=["12"], w=22.86)],
                        "TI TPS2121 priority power mux, 2.8-22 V, 4.5 A, VQFN-HR-12", check_key="TPS2121")


def ads112c04():
    # drawn like a multiplexer, each input on its own line into its pin (rp14: one converter a lane): the thermistor's
    # pair on AIN0 / AIN1 with REFP beside AIN1 (they share a net) and REFN, then the rail tap, then the detector.  On
    # the right RESET and A1 (the straps to DVDD), SCL with A0 under it, SDA, DRDY
    return multi_symbol("ADS112C04", "U", [dict(left=["9", None, None, None, "8", "7"] + [None] * 6 + ["6", None, "5"] + [None] * 6 + ["4"],
                                                right=["1", "16", None, None, "14", "15", None, "13", None, None, "12"],
                                                top=["10", "11"], bottom=["3", "2", "EP"], w=22.86)],
                        "TI ADS112C04 16-bit delta-sigma I2C ADC, 2.048 V reference, 4 inputs, WQFN-16", check_key="ADS112C04")


def max6369():
    return multi_symbol("MAX6369", "U", [dict(left=["1", None, "6", "5", "4"], right=["7", None, None, None, "3"], top=["8"],
                                              bottom=["2"], w=15.24)],
                        "Maxim MAX6369 pin-selectable watchdog timer, open-drain output, SOT23-8", check_key="MAX6369")


def tlv62569():
    return multi_symbol("TLV62569", "U", [dict(left=["4", "1"], right=["3", "5"], bottom=["2"], w=15.24)],
                        "TI TLV62569 2 A synchronous buck, SOT-23-5", check_key="TLV62569")


def ao4262e():
    return multi_symbol("NMOS_SO8", "Q", [dict(left=["4"], right=["5", "6", "7", "8", None, "1", "2", "3"], w=12.7)],
                        "N-channel MOSFET, SOIC-8: 1-3 source, 4 gate, 5-8 drain", check_key="AO4262E")


CUSTOM = {"ADS112C04": ads112c04, "MAX6369": max6369, "OSC4": osc4, "LM7480": lm7480, "LM61460": lm61460, "LM76005": lm76005, "ADS7128": ads7128, "TLV9001": tlv9001, "BME688": bme688, "LSM6DSO": lsm6dso, "74LVC2G17": lvc2g17, "TPS22918": tps22918, "EMMC153": emmc153, "TCA4307": tca4307, "TCA6416A": tca6416a, "TPS2121": tps2121, "TLV62569": tlv62569, "NMOS_SO8": ao4262e, "LFE5UM5G-45F-8BG381C": ecp5, "MC100EP196B": mc100ep196b, "W9825G6KH": w9825g6kh, "RTL8211F": rtl8211f,
          "HR911130A": hr911130a, "INA226": ina226}

STOCK = {
    "FT2232HL": "Interface_USB:FT2232HL",
    "W25Q128JVS": "Memory_Flash:W25Q128JVS",
    "93LCxxBxxOT": "Memory_EEPROM:93LCxxBxxOT",
    "USB_C_Receptacle_USB2.0_16P": "Connector:USB_C_Receptacle_USB2.0_16P",
    "USBLC6-2SC6": "Power_Protection:USBLC6-2SC6",
    "TPD2E2U06DRL": "Power_Protection:TPD2E2U06DRL",
    "Crystal_GND24": "Device:Crystal_GND24",
    "Q_NMOS_GSD": "Transistor_FET:2N7002",
    "SW_Push": "Switch:SW_Push",
    "D_Schottky": "Device:D_Schottky",
    "Conn_01x02": "Connector_Generic:Conn_01x02",
    "Conn_01x02_MountingPin": "Connector_Generic_MountingPin:Conn_01x02_MountingPin",
    "Conn_01x04_MountingPin": "Connector_Generic_MountingPin:Conn_01x04_MountingPin",
    "Conn_01x06_MountingPin": "Connector_Generic_MountingPin:Conn_01x06_MountingPin",
    "Micro_SD_Card_Det2": "Connector:Micro_SD_Card_Det2",
    "Micro_SD_Card_Det1": "Connector:Micro_SD_Card_Det1",
    "Fuse": "Device:Fuse",
    "C_Polarized": "Device:C_Polarized",
    "Thermistor_NTC": "Device:Thermistor_NTC",          # rp14: the flip-flop thermometers
}
