#!/usr/bin/env python3
"""test_netlist.py - the pMCU firmware's pins, addresses and board constants against KiCad's netlist (the pod's idea and
its test of 2026-12-24, written for this board).

The host tests (test/sim.c) and hw_stm32.c take the wiring from the same head: neither can see a net on another pin of the
pMCU, a sensor strapped to another address, or a shunt of another value.  This reads the numbers out of the sources and
holds each against ../hardware/checks/netlist.net:

    pins        every GPIO that hw_stm32.c names, by the pin number of the STM32G071CBU6's UFQFPN48 (DS12232, Table 12),
                is on the net of that function; every ADC channel in the scan order of config.h's enum is on its net
    addresses   the straps of every I2C part give the address its driver uses (tables of the parts' data sheets), the
                delay chip's expander in the gateware's firmware included
    values      shunts, heater sense resistors, dividers

Then it plants faults in memory, one at a time: every two neighbouring pins of the pMCU exchanged, every strap moved, every
checked value doubled.  Each has to be noticed, or the test fails.  NETLIST_TEST names another netlist."""
import copy, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
FW = os.path.dirname(HERE)
NETLIST = os.environ.get("NETLIST_TEST", os.path.join(FW, "..", "hardware", "checks", "netlist.net"))
# DS12232 Table 12, UFQFPN48: port -> package pin
PKG = {"C13": 1, "C14": 2, "C15": 3, "F0": 8, "F1": 9, "F2": 10, "A0": 11, "A1": 12, "A2": 13, "A3": 14, "A4": 15, "A5": 16,
       "A6": 17, "A7": 18, "B0": 19, "B1": 20, "B2": 21, "B10": 22, "B11": 23, "B12": 24, "B13": 25, "B14": 26, "B15": 27,
       "A8": 28, "A9": 29, "C6": 30, "C7": 31, "A10": 32, "A11": 33, "A12": 34, "A13": 35, "A14": 36, "A15": 37, "D0": 38,
       "D1": 39, "D2": 40, "D3": 41, "B3": 42, "B4": 43, "B5": 44, "B6": 45, "B7": 46, "B8": 47, "B9": 48}
ADC_IN = {0: "A0", 1: "A1", 2: "A2", 3: "A3", 4: "A4", 5: "A5", 6: "A6", 7: "A7", 8: "B0", 9: "B1", 10: "B2"}


def src(*p):
    return re.sub(r"/\*.*?\*/", " ", open(os.path.join(FW, *p), encoding="utf-8").read(), flags=re.S)


HW, CFG, MON, SENS = src("src", "target", "hw_stm32.c"), src("src", "config.h"), src("src", "monitor.c"), src("src", "sensors_config.h")
DELAY = src("..", "gateware", "firmware", "hw.h") + src("..", "gateware", "firmware", "delay.c")


def define(text, name):
    """The first definition: config.h gives the default board (BOARD_NETLIST 16) before the older ones."""
    return re.search(r"#define\s+%s\b\s+(.*)" % name, text).group(1).strip()


def hexes(text, name):
    return [int(x, 16) for x in re.findall(r"0x[0-9A-Fa-f]+", define(text, name))]


def firmware_pins():
    """[(port, net, where)]: what the sources say."""
    out = []
    full = {n: p + q for n, p, q in re.findall(r"#define\s+(\w+)\s+\{\s*GPIO(\w)\s*,\s*(\d+)\s*\}", HW)}
    m = re.search(r"out_pins\s*\[[^\]]*\]\s*=\s*\{(.*?)\};", HW, re.S).group(1)
    for name, val in re.findall(r"\[PIN_(\w+)\]\s*=\s*(\{[^}]*\}|\w+)", m):
        g = re.search(r"GPIO(\w)\s*,\s*(\d+)", val)
        out.append((g.group(1) + g.group(2) if g else full[val], name, "out_pins"))
    assert len(out) >= 16, "out_pins not read"
    out += [(full["HOST_SCL"], "PMCU_SCL", "I2C1"), (full["HOST_SDA"], "PMCU_SDA", "I2C1"), (full["REFBUF"], "REFBUF_SEL", "REFBUF")]
    for fn, net in (("hw_pll_muxout", "PLL_MUXOUT"), ("hw_tx_en", "TX_EN"), ("hw_therm_n", "THERM_N")):
        g = re.search(r"%s\(void\)\s*\{\s*return\s*\(GPIO(\w)->IDR\s*>>\s*(\d+)\)" % fn, HW)
        out.append((g.group(1) + g.group(2), net, fn))
    af = {("D", 1, 1): "SPI_SCK", ("B", 15, 0): "SPI_MOSI", ("A", 8, 2): "HEAT1_SET", ("A", 9, 2): "HEAT2_SET",
          ("A", 10, 2): "HEAT3_SET", ("A", 11, 2): "HEAT4_SET", ("A", 15, 2): "PPS_GPSDO", ("B", 13, 6): "SNS_SCL", ("B", 14, 6): "SNS_SDA"}
    seen = {(p, int(n), int(f)) for p, n, f in re.findall(r"pin_af\(GPIO(\w)\s*,\s*(\d+)\s*,\s*(\d+)\)", HW)} & set(af)
    assert seen == set(af), "alternate functions changed: %s" % sorted(set(af) - seen)
    out += [(p + str(n), af[(p, n, f)], "pin_af") for p, n, f in sorted(seen)]
    bits = int(re.search(r"CHSELR\s*=\s*0x([0-9A-Fa-f]+)", HW).group(1), 16)
    names = [x.strip().split(" ")[0] for x in re.search(r"enum\s*\{\s*(ADC_DET_A.*?)\}", CFG, re.S).group(1).split(",")]
    want = {"ADC_DET_A": "DET_A_ADC", "ADC_DET_B": "DET_B_ADC", "ADC_MON_5V": "MON_5V", "ADC_FTUNE": "ADC_FTUNE", "ADC_HEAT4_I": "HEAT4_I",
            "ADC_MON_2V5_CML": "MON_2V5_CML", "ADC_HEAT1_I": "HEAT1_I", "ADC_HEAT2_I": "HEAT2_I", "ADC_HEAT3_I": "HEAT3_I"}
    chans = [b for b in range(19) if bits >> b & 1]
    assert len(chans) == len(names) - 1 and chans[-1] == 13, "CHSELR %x against %s" % (bits, names)
    return out + [(ADC_IN[c], want[n], "ADC IN%d" % c) for c, n in zip(chans, names) if n != "ADC_VREFINT"]


def read_netlist(path):
    t = open(path, encoding="utf-8").read()
    val = dict(re.findall(r'\(comp\s+\(ref "([^"]+)"\)\s+\(value "([^"]*)"', t))
    net = {}
    for b in re.split(r"\(net\s+\(code", t)[1:]:
        n = re.search(r'\(name "([^"]*)"', b).group(1).split("/")[-1]
        for r, p in re.findall(r'\(node\s+\(ref "([^"]+)"\)\s+\(pin "([^"]+)"', b):
            net[(r, p)] = n
    return val, net


def number(v):
    m = re.match(r"\s*([\d.]+)\s*([kKmMR]?)", v)
    return float(m.group(1)) * {"k": 1e3, "K": 1e3, "M": 1e6, "m": 1e-3}.get(m.group(2), 1)


def level(n):
    return {"GND": "0", "SNS_SDA": "D", "SNS_SCL": "C", "ADC_DECAP": "R"}.get(n, "1" if n.startswith("+3V3") else "open" if n.startswith("unconn") else "?")


# part: its strap pins, {levels: address}, from the data sheets' address tables
TMP = {}
for i, (a2, a1) in enumerate(((x, y) for x in "01" for y in "01")):                       # TMP1075: A2 A1 A0, all 32
    TMP.update({a2 + a1 + "D": 0x40 + 2 * i, a2 + a1 + "C": 0x41 + 2 * i, a2 + a1 + "0": 0x48 + 2 * i, a2 + a1 + "1": 0x49 + 2 * i})
for i, (a2, a1) in enumerate((("0", "D"), ("0", "C"), ("1", "D"), ("1", "C"))):
    TMP.update({a2 + a1 + "D": 0x50 + 2 * i, a2 + a1 + "C": 0x51 + 2 * i, a2 + a1 + "0": 0x58 + 2 * i, a2 + a1 + "1": 0x59 + 2 * i})
ORDER = "01DC"                                                                            # GND, VS, SDA, SCL
STRAPS = {"INA3221": (("5",), {k: 0x40 + i for i, k in enumerate(ORDER)}),
          "INA226": (("1", "2"), {a + b: 0x40 + 4 * i + j for i, a in enumerate(ORDER) for j, b in enumerate(ORDER)}),
          "TMP117": (("4",), {k: 0x48 + i for i, k in enumerate(ORDER)}), "TMP1075": (("5", "6", "7"), TMP),
          "ADS112C04": (("16", "15"), {a + b: 0x40 + 4 * i + j for i, a in enumerate(ORDER) for j, b in enumerate(ORDER)}),
          "ADS7128": (("11",), {"open": 0x10, "R": 0x17}), "BME688": (("5",), {"0": 0x76, "1": 0x77}), "LSM6DSO": (("1",), {"0": 0x6A, "1": 0x6B}),
          "TCA6416A": (("18",), {"0": 0x20, "1": 0x21})}


def addresses():
    d = lambda n: hexes(CFG, n)[0]
    a = {"U410": d("MON_INA_U410_ADDR"), "U411": d("MON_INA_U411_ADDR"), "U1309": d("MON_INA_U1309_ADDR"), "U1310": d("MON_INA_U1310_ADDR"),
         "U1302": d("MON_INA226_ADDR"), "U1420": d("MON_INA226_SMP_ADDR"), "U1312": d("MON_INA226_HEAT_ADDR"), "U513": d("MON_TMP1075_U513_ADDR"),
         "U1407": hexes(SENS, "SENS_ADC_ADDR")[0], "U1204": hexes(SENS, "SENS_CC_ADDR")[0], "U1415": hexes(SENS, "SENS_ENV_ADDR")[0],
         "U1416": hexes(SENS, "SENS_IMU_ADDR")[0]}
    a.update({"U%d" % (505 + k): d("TMP117_ADDR0") + k for k in range(4)})
    a.update({"U%d" % (510 + k): d("MON_TMP1075_ADDR0") + k for k in range(3)})
    a.update(zip(("U412", "U413"), hexes(SENS, "ADC16_ADDRS")))
    a.update(zip(["U%d" % (1408 + k) for k in range(7)], hexes(SENS, "SENS_TMPX_ADDRS")))
    a["U107"] = int(re.search(r"#define\s+\w*ADDR\w*\s+(0x[0-9A-Fa-f]+)", DELAY).group(1), 16)
    return a


INA = {"U410": ("+3V3_PLL", "+3V3_RF", "+2V5_CML"), "U411": ("+5V", "+3V3", "+2V8_GNSS"), "U1309": ("VBUS_S", "+1V2", "+1V2_VCCA"),
       "U1310": ("+2V5", "+5V_BUCK", "+3V3_DLY"), "U1302": ("+VIN_BUCK",), "U1420": ("+2V5_SMP",), "U1312": ("+5V_HEAT",)}
INA_CH = {"INA3221": (("12", "11"), ("15", "14"), ("2", "1")), "INA226": (("10", "9"),)}   # IN+, IN- of each channel


def shunts():
    """{INA: [ohm a channel]} of monitor.c's table"""
    return {u: [int(x) / 1000 for x in s.split(",")] for u, s in
            re.findall(r"\[MON_(U\d+)\]\s*=\s*\{[^{}]*T_INA\w+\s*,\s*\d\s*,\s*\{([^}]*)\}", MON)}


FW_PINS, FW_ADDR, FW_SHUNT = firmware_pins(), addresses(), shunts()
assert set(FW_SHUNT) == set(INA), FW_SHUNT


def check(val, net, used=None):
    bad, two, at = [], {}, {}
    for (r, p), n in net.items():
        two.setdefault(r, {})[p] = n
    for r, d in two.items():
        if len(d) == 2 and re.match(r"R\d", r):
            for n in d.values():
                at.setdefault(n, []).append(r)

    def between(a, b):
        r = [r for r in at.get(a, []) if set(two[r].values()) == {a, b}]
        if used is not None: used.update(r)
        return r

    for port, want, where in FW_PINS:
        have = net.get(("U407", str(PKG[port])))
        if have != want:
            bad.append("P%s (pin %d, %s) is on %s, the firmware wants %s" % (port, PKG[port], where, have, want))
    for ref, addr in FW_ADDR.items():
        pins, table = STRAPS.get(val.get(ref), ((), {}))
        lv = "".join(level(net.get((ref, p), "none")) for p in pins)
        if "?" in lv:                                                                     # a strap through a resistor
            lv = "".join(l if l != "?" else next((level(b) for b in ("GND", "+3V3") if between(net.get((ref, p)), b)), "?")
                         for l, p in zip(lv, pins))
        if table.get(lv) != addr:
            bad.append("%s (%s) answers at %s (straps %s), the firmware asks at 0x%02X" % (ref, val.get(ref), table.get(lv) and hex(table[lv]), lv, addr))
    for u, ohms in FW_SHUNT.items():
        for (p, m), rail, ohm in zip(INA_CH[val[u]], INA[u], ohms):
            hi, lo = net.get((u, p)), net.get((u, m))
            r = between(hi, lo)
            got = 1 / sum(1 / number(val[x]) for x in r) if r else None
            if lo != rail or got is None or abs(got - ohm) > 1e-3 * ohm:
                bad.append("%s pins %s and %s: %s ohm to %s, the firmware reckons with %g ohm to %s" % (u, p, m, got, lo, ohm, rail))
    ohm = int(define(CFG, "HEATER_SENSE_MOHM")) / 1000
    for i in range(1, 5):
        r = between("HEAT%d_I" % i, "GND")
        if not r or abs(1 / sum(1 / number(val[x]) for x in r) - ohm) > 1e-3 * ohm:
            bad.append("HEAT%d_I has %s to ground, the firmware reckons with %g ohm" % (i, [(x, val[x]) for x in r], ohm))
    for pin, rail, k in (("MON_5V", "+5V", "DIV_5V"), ("MON_2V5_CML", "+2V5_CML", "DIV_RAIL")):
        up, dn = between(rail, pin), between(pin, "GND")
        want = int(define(CFG, k + "_NUM")) / int(define(CFG, k + "_DEN"))
        got = number(val[dn[0]]) / (number(val[dn[0]]) + number(val[up[0]])) if len(up) == len(dn) == 1 else None
        if got is None or abs(got - want) > 1e-3:
            bad.append("%s is %s of %s, the firmware reckons with %.4f" % (pin, got, rail, want))
    return bad


def main():
    val, net = read_netlist(NETLIST)
    used = set()
    bad = check(val, net, used)
    for b in bad:
        print("  FAIL", b)
    planted = missed = 0

    def plant(name, v, n):
        nonlocal planted, missed
        planted += 1
        if not [b for b in check(v, n) if b not in bad]:
            missed += 1
            print("  FAIL planted and not noticed: " + name)

    pins = sorted({PKG[p] for p, _, _ in FW_PINS})
    for a, b in zip(pins, pins[1:]):
        n = dict(net)
        n[("U407", str(a))], n[("U407", str(b))] = net[("U407", str(b))], net[("U407", str(a))]
        plant("U407 pins %d and %d exchanged" % (a, b), val, n)
    for ref in FW_ADDR:
        for p in STRAPS[val[ref]][0]:
            n = dict(net)
            n[(ref, p)] = "+3V3" if level(net[(ref, p)]) == "0" else "GND"
            plant("%s pin %s on %s" % (ref, p, n[(ref, p)]), val, n)
    for r in sorted(used):
        v = copy.copy(val)
        v[r] = "%g" % (2 * number(val[r]))
        plant("%s doubled" % r, v, net)
    print("netlist: %d pins, %d addresses, %d resistors: %d fault(s); %d faults planted, %d missed"
          % (len(FW_PINS), len(FW_ADDR), len(used), len(bad), planted, missed))
    return 1 if bad or missed or not used else 0


if __name__ == "__main__":
    sys.exit(main())
