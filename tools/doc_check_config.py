"""DroneChirp-ECP5's claims for tools/doc_check.py (forked; the checker is meant to be shared, PARITY item X1).

What the hand-written documents (README.md, PLAN.md, docs/INTERFACES.md, docs/HARNESS.md) and the generated
docs/POWER_BUDGET.md quote, checked against the sources they quote: the netlist (hardware/checks/netlist.net), the pin
plan (build/fpga_pins.json), the LPF (gateware/dronechirp_ecp5.lpf), the power budget (build/power_budget.json), the
harness map (tools/harness_config.py), the pMCU firmware's constants (firmware/src/config.h) and ERC
(hardware/checks/erc.json).  The checks that matter most here:

    the FPGA's pins: every row of docs/INTERFACES.md's pin map against the plan and the netlist, the resistor values
        its Use column quotes, and every "SIGNAL BALL" the prose names (a phase 2 bus permutation moves balls)
    the I2C map: each chip's address from its straps in the netlist (the datasheets' tables), each INA channel's
        rail and shunt, no address used twice, the free ones free
    the ADC's channels and the pMCU's changed pins, from the netlist
    the drone harness: docs/HARNESS.md's connectors and pin functions against this board's harness map
    the power budget's numbers, and its regulators against the netlist's
    the counts and values the status lines and the decisions quote

Written 2026-11-25 (the pod's 16 claims were the pod's documents').
"""
import json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(ROOT, "gen")]
from doc_check import num                          # noqa: E402
import net_check as NC                             # noqa: E402  (the netlist reader)
import net_check_config as NCC                     # noqa: E402  (the FPGA's tied balls)
import harness_config as HC                        # noqa: E402

DOCS = ["README.md", "PLAN.md", "docs/INTERFACES.md", "docs/POWER_BUDGET.md", "docs/HARNESS.md"]


def J(*path):
    return json.load(open(os.path.join(ROOT, *path)))


PLAN = J("build", "fpga_pins.json")
SIGS = PLAN["signals"]
BALLS = set(PLAN["balls"])
PB = J("build", "power_budget.json")
ERC = J("hardware", "checks", "erc.json")
LPF = open(os.path.join(ROOT, "gateware", "dronechirp_ecp5.lpf"), encoding="utf-8").read()
FREQ = {p: float(f) for p, f in re.findall(r'FREQUENCY PORT "([^"]+)" ([\d.]+) MHZ;', LPF)}
FW = open(os.path.join(ROOT, "firmware", "src", "config.h"), encoding="utf-8").read()
B = NC.Board(os.path.join(ROOT, "hardware", "checks", "netlist.net"))
short = NC.short
FPGA = "U1001"
WORDS = "zero one two three four five six seven eight nine ten eleven twelve".split()
ORDINAL = "zeroth first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth".split()


def fw(name):
    return int(re.search(r"#define %s\s+(\S+)" % name, FW).group(1), 0)


# ---- the netlist ----------------------------------------------------------------------------------------------------

def value(text):
    """A part's value or a document's as a number in ohms or farads: 10k, 4.7k, 0.05, 49.9, 100nF, 33pF."""
    m = re.match(r"^([\d.]+)\s*([kMmunp]?)", text.strip())
    if not m:
        return None
    return float(m.group(1)) * {"": 1, "k": 1e3, "M": 1e6, "m": 1e-3, "u": 1e-6, "n": 1e-9, "p": 1e-12}[m.group(2)]


def g(x):
    return "%g" % float("%.6g" % x)


def net(name):
    got = [n for n in B.nets if short(n) == name]
    return got[0] if len(got) == 1 else None


def pin_of(ref, func):
    """A pin by its function (the netlist's pinfunction, less KiCad's "_<pin>")."""
    got = [p for p in B.pads.get(ref, ()) if re.sub(r"_%s$" % re.escape(p), "", B.pins[(ref, p)][1]) == func]
    return got[0] if len(got) == 1 else None


def net_at(ref, func_or_pin):
    p = pin_of(ref, func_or_pin) or func_or_pin
    return B.pin_net.get((ref, p))


def ball_net(sig):
    return B.pin_net.get((FPGA, SIGS[sig]["ball"]))


def across(n):
    """[(ref, value, the other net)] for each fitted two-pin part on net n."""
    out = []
    for ref, pin in B.nets.get(n, ()):
        if B.two_pin(ref):
            other = [p for p in B.pads[ref] if p != pin][0]
            out.append((ref, value(B.comps[ref]["value"]), B.pin_net[(ref, other)]))
    return out


def series(n):
    """The values of the resistors in series on net n (the far side not a rail)."""
    return {v for r, v, o in across(n) if r.startswith("R") and not B.rail(o)}


def pulls(n):
    """{"up": {value}, "down": {value}, "up_to": {value: rail}}: resistors from net n, or from the far side of a series
    resistor on it, to GND (down) or to a rail or supply (up)."""
    out = {"up": set(), "down": set(), "up_to": {}}
    nets = [n] + [o for r, v, o in across(n) if r.startswith("R") and not B.rail(o)]
    for k in nets:
        for r, v, o in across(k):
            if not r.startswith("R"):
                continue
            if short(o) == "GND":
                out["down"].add(v)
            elif B.rail(o):
                out["up"].add(v)
                out["up_to"][v] = short(o)
    return out


def term(np_, nn):
    """A differential termination between nets np_ and nn: (each resistor's value, the centre's voltage)."""
    for r, v, mid in across(np_):
        if r.startswith("R") and any(o == nn for r2, v2, o in across(mid) if r2 != r):
            p = pulls(mid)
            up = [x for x in p["up"] if p["up_to"][x] == "+3V3"]
            if up and p["down"]:
                return v, 3.3 * min(p["down"]) / (min(p["down"]) + up[0])
            return v, None
    return None, None


def count(value_prefix):
    return sum(1 for r, c in B.comps.items() if c["value"].startswith(value_prefix) and not c["dnp"])


def jacks_from(n):
    """The connectors reached from net n through fitted two-pin parts (a DC block, a pick-off)."""
    seen, out, frontier = {n}, set(), [n]
    for _ in range(3):
        nxt = []
        for k in frontier:
            out |= {r for r, p in B.nets[k] if r.startswith("J")}
            for r, v, o in across(k):
                if o not in seen and not B.rail(o):
                    seen.add(o)
                    nxt.append(o)
        frontier = nxt
    return out


# ---- the I2C map (docs/INTERFACES.md 4) -----------------------------------------------------------------------------

CODE = {"GND": 0, "VS": 1, "SDA": 2, "SCL": 3}


def level(ref, func):
    n = net_at(ref, func)
    s = short(n) if n else None
    if s == "GND":
        return "GND"
    if s in ("SNS_SDA", "SNS_SCL"):
        return s[4:]
    if n and B.rail(n) and s.startswith("+"):
        return "VS"
    return s


def address(ref):
    """The 7-bit address the straps give (each family's datasheet table), or None."""
    v, L = B.comps[ref]["value"], lambda f: level(ref, f)
    try:
        if v == "INA3221":                         # ina3221.txt Table 1: A0 to GND, VS, SDA, SCL
            return 0x40 + CODE[L("A0")]
        if v == "INA226":                          # ina226.txt Table 2: A1, A0
            return 0x40 + 4 * CODE[L("A1")] + CODE[L("A0")]
        if v == "TMP117":                          # tmp117.txt: ADD0 to GND, V+, SDA, SCL
            return 0x48 + CODE[L("ADD0")]
        if v == "TMP1075":                         # tmp1075.txt Table 7-2: A2 (GND, V+), A1 and A0 (GND, V+, SDA, SCL)
            a2, a1, a0 = L("A2"), L("A1"), L("A0")
            return (0x40 + 8 * (a0 in ("GND", "VS")) + 0x10 * (a1 in ("SDA", "SCL")) + 4 * (a2 == "VS")
                    + 2 * (a1 in ("VS", "SCL")) + (a0 in ("VS", "SCL")))
        if v == "ADS7128":                         # ads7128.txt Table 2: ADDR to DECAP 0x17, to GND 0x10
            a, d = net_at(ref, "ADDR"), net_at(ref, "DECAP")
            # (Layout agent 11, 2026-12-01) ADDR open is 0x10 too (Table 2's DNP / DNP row): U1204, the CC monitor
            return 0x17 if a == d else 0x10 if (short(a) == "GND" or not a or short(a).startswith("unconnected-")) else None
        if v == "ADS112C04":                       # ads112c04.txt Table 14 (line 2378): A1 and A0 to DGND, DVDD, SDA, SCL
            return 0x40 + 4 * CODE[L("A1")] + CODE[L("A0")]
        if v == "BME688":                          # bme688.txt: SDO to GND 0x76, VDDIO 0x77
            return {"GND": 0x76, "VS": 0x77}[L("SDO")]
        if v == "LSM6DSO":                         # lsm6dso.txt: SA0 to GND 0x6A, VDD 0x6B
            return {"GND": 0x6A, "VS": 0x6B}[L("SDO/SA0")]
    except KeyError:
        return None
    return None


I2C = {}                                           # ref -> (family, address): every chip on the sensors' bus
for _r, _p in B.nets[net("SNS_SCL")]:
    _f = re.sub(r"_%s$" % re.escape(_p), "", B.pins[(_r, _p)][1])
    if _f in ("SCL", "SCK") and _r.startswith("U") and _r != "U407":
        I2C[_r] = (B.comps[_r]["value"], address(_r))
FAMILIES = sorted({f for f, a in I2C.values()}, key=len, reverse=True)


def hexes(text):
    out = []
    for a, b in re.findall(r"0x([0-9A-F]{2})(?:-0x([0-9A-F]{2}))?", text):
        out += list(range(int(a, 16), int(b or a, 16) + 1))
    return out


def refs_in(text):
    out = []
    for a, b in re.findall(r"U(\d+)(?:-U(\d+))?", text):
        out += ["U%d" % k for k in range(int(a), int(b or a) + 1)]
    return out


def i2c_table(text):
    """docs/INTERFACES.md 4: each row's chip, address, straps, channels, rails and shunts against the netlist."""
    doc = text["docs/INTERFACES.md"]
    m = re.search(r"\| Chip \| Address \| Channel \| Rail \| Shunt \|\n\|[-|]+\|\n((?:\|.*\|\n)+)", doc)
    if not m:
        return 0, []
    rows, bad, seen, cur = 0, [], set(), None
    for line in m.group(1).splitlines():
        rows += 1
        c = [x.strip().replace("**", "") for x in line.strip().strip("|").split("|")]
        if c[0]:
            fam = [f for f in FAMILIES if f in c[0]]
            if not fam:
                bad.append("row '%s': no family of the bus's chips (%s)" % (c[0], ", ".join(FAMILIES)))
                cur = None
                continue
            fam, refs, addrs = fam[0], refs_in(c[0].split("(")[0]), hexes(c[1])
            if not refs:                                   # named by address alone: the one chip of the family there
                refs = [r for r, (f, a) in I2C.items() if f == fam and a in addrs]
                if len(refs) != len(addrs):
                    bad.append("%s at %s: the netlist has %s of that family there" % (fam, c[1], refs or "none"))
                    cur = None
                    continue
            if len(refs) != len(addrs):
                bad.append("%s %s: %d chips, %d addresses" % (fam, c[0], len(refs), len(addrs)))
            for r, a in zip(refs, addrs):
                seen.add(r)
                if r not in I2C:
                    bad.append("%s %s: not on the sensors' bus" % (fam, r))
                elif I2C[r] != (fam, a):
                    bad.append("%s %s: the row says 0x%02X, its straps give %s %s" % (fam, r, a, I2C[r][0],
                               "0x%02X" % I2C[r][1] if I2C[r][1] is not None else "no address"))
            for pins, lvl in [(x[0].split(", "), x[1]) for x in re.findall(r"((?:A\d|ADD0|SDO|SA0|ADDR)(?:, A\d)*) to (\w+)", c[1])]:
                for p in pins:
                    got = {"ADDR": "DECAP" if net_at(refs[0], "ADDR") == net_at(refs[0], "DECAP") else level(refs[0], "ADDR"),
                           "SA0": level(refs[0], "SDO/SA0")}.get(p) or level(refs[0], p)
                    if got != lvl:
                        bad.append("%s %s: the row says %s to %s, the netlist has %s" % (fam, refs[0], p, lvl, got))
            cur = (fam, refs[0])
        if cur is None or not c[2] or not c[2][0].isdigit():
            continue
        fam, ref = cur
        chans = [x.strip() for x in c[2].split(",")]
        rails = re.findall(r"(\+\w+|VBUS|the drone input)", c[3])
        mohm = re.findall(r"(\d+) mohm", c[4])
        if fam == "INA226":
            chans = [""]
        for k, ch in enumerate(chans):
            np_, nm = net_at(ref, "IN+" + ch), net_at(ref, "IN-" + ch)
            want = {"the drone input": "+VIN"}.get(rails[k] if k < len(rails) else None, rails[k] if k < len(rails) else None)
            if want not in (short(np_), short(nm)):
                bad.append("%s %s channel %s: the row says %s, the channel reads %s -> %s" % (fam, ref, ch or "-", want, short(np_), short(nm)))
            sh = [v for r, v, o in across(np_) if r.startswith("R") and o == nm]
            if mohm and (len(sh) != 1 or g(sh[0] * 1e3) != mohm[min(k, len(mohm) - 1)]):
                bad.append("%s %s channel %s: the row says %s mohm, the shunt is %s" % (fam, ref, ch or "-", mohm[min(k, len(mohm) - 1)],
                                                                                       " / ".join(g(v * 1e3) + " mohm" for v in sh) or "missing"))
    for r in sorted(set(I2C) - seen):
        bad.append("%s %s (0x%02X) is on the bus but not in the table" % (I2C[r][0], r, I2C[r][1] or 0))
    used = {}
    for r, (f, a) in I2C.items():
        used.setdefault(a, []).append(r)
    for a, rs in sorted(used.items(), key=lambda x: x[0] or 0):
        if a is None or len(rs) > 1:
            bad.append("%s: %s" % ("no address from the straps" if a is None else "0x%02X used twice" % a, ", ".join(rs)))
    fm = re.search(r"Free 7-bit\s+addresses on the bus: (.*?) and others", doc, re.S)
    if fm:
        rows += 1
        for a in hexes(fm.group(1)):
            if a in used:
                bad.append("'free' address 0x%02X is %s's" % (a, ", ".join(used[a])))
    return rows, bad


def adc_table(text):
    """docs/INTERFACES.md 4.1: each ADS7128 channel's signal is the net on that AIN pin.  4.2 (Schematic agent 2,
    2026-12-01, netlist rp13): each ADS112C04 input's signal is the net on its AIN pin, or the net one series resistor
    before it (the detectors' 1 k)."""
    doc = text["docs/INTERFACES.md"]
    rows, bad = 0, []
    adc = [r for r, (f, a) in I2C.items() if f == "ADS7128" and r == "U1407"]   # (Layout agent 11, 2026-12-01: two
    #                                    ADS7128s since rp10; section 4.1's table is the telemetry ADC's, U1407)
    i41, i42, i5 = doc.find("### 4.1 "), doc.find("### 4.2 "), doc.find("## 5. ")
    sec41 = doc[i41:i42 if i42 > 0 else i5]
    sec42 = doc[i42:i5] if i42 > 0 else ""
    for m in re.finditer(r"^\| AIN(\d)(?:-(\d))? \| `(\w+?)(\d*)`(?:-`\w+?(\d+)`)? \|", sec41, re.M):
        a, b, stem, n0, n1 = m.groups()
        chans = range(int(a), int(b or a) + 1)
        names = [stem + str(int(n0) + i) for i in range(len(chans))] if b else [stem + n0]
        for ch, name in zip(chans, names):
            rows += 1
            got = short(net_at(adc[0], "AIN%d" % ch)) if adc else None
            if got != name:
                bad.append("AIN%d: the table says %s, the netlist has %s" % (ch, name, got))
    lvl = sorted((r for r, (f, a) in I2C.items() if f == "ADS112C04"), key=lambda r: I2C[r][1] or 0)   # by address: lane A, lane B
    for m in re.finditer(r"^\| AIN(\d) \| `(\w+)` \| `(\w+)` \|", sec42, re.M):
        ch = m.group(1)
        for u, name in zip(lvl, m.groups()[1:]):
            rows += 1
            n = net_at(u, "AIN" + ch)
            got = {short(n)} if n else set()
            for r, p in (B.nets.get(n, ()) if n else ()):      # one series resistor back
                if re.match(r"^R\d+$", r) and len(B.pads[r]) == 2:
                    got.add(short(B.pin_net[(r, [q for q in B.pads[r] if q != p][0])]))
            if name not in got:
                bad.append("4.2 %s AIN%s: the table says %s, the netlist has %s" % (u, ch, name, sorted(got)))
    if lvl and not sec42:
        bad.append("an ADS112C04 is on the bus and section 4.2 is missing")
    if len(lvl) != 2:
        bad.append("4.2 describes two ADS112C04s; the bus has %d" % len(lvl))
    return rows, bad


def pmcu_table(text):
    """docs/INTERFACES.md 3: each changed pMCU pin's port and net."""
    doc = text["docs/INTERFACES.md"]
    rows, bad = 0, []
    alias = {"NRST": "PF2"}                        # the STM32G071's pin 10 is PF2-NRST
    for m in re.finditer(r"^\| (\d+)(?:, (\d+))? \| ((?:P[A-F]\d+|NRST)(?:, P[A-F]\d+)?)[^|]*\| [^|]*\| ([^|]*)\|", doc, re.M):
        pins = [p for p in m.groups()[:2] if p]
        ports = [p.strip() for p in m.group(3).split(",")]
        nets = re.findall(r"`(\w+)`", m.group(4))
        if m.group(4).strip().startswith("unused"):    # (Layout agent 11, 2026-12-01: "unused (it read `MON_CC1` ...)")
            nets = [None] * len(pins)
        for pin, port, name in zip(pins, ports, nets):
            rows += 1
            f = re.sub(r"_%s$" % pin, "", B.pins.get(("U407", pin), ("", "", ""))[1])
            if alias.get(port, port) not in f.split("/"):
                bad.append("pin %s: the table says %s, the netlist's U407 has %s" % (pin, port, f))
            if name is None:
                if not (short(B.pin_net.get(("U407", pin))) or "unconnected-").startswith("unconnected-"):
                    bad.append("pin %s: the table says unused, the netlist has %s" % (pin, short(B.pin_net.get(("U407", pin)))))
            elif short(B.pin_net.get(("U407", pin))) != name:
                bad.append("pin %s: the table says %s, the netlist has %s" % (pin, name, short(B.pin_net.get(("U407", pin)))))
    return rows, bad


# ---- the FPGA's pins -----------------------------------------------------------------------------------------------

def pin_map(text):
    """docs/INTERFACES.md 1 (tools/pin_doc.py's table): every signal once, on the plan's ball, bank, pad and direction
    and on the netlist's ball; the resistors its Use column quotes ("10 k down", "4.7 k up", "33 ohm at the FPGA",
    "2 x 49.9 ohm at 1.1 V") against the ball's net."""
    doc = text["docs/INTERFACES.md"]
    block = doc[doc.find("<!-- pinmap:begin -->"):doc.find("<!-- pinmap:end -->")]
    rows, bad, seen = 0, [], []
    tied = NCC.FPGA["tied"]
    for m in re.finditer(r"^\| ([^|]+) \| `(\w+)` \| (\w+) \| (\w+) \| ([^|]+) \| (\w+) \| ([^|]*) \|$", block, re.M):
        rows += 1
        grp, sig, ball, bank, pad, dirn, use = m.groups()
        seen.append(sig)
        d = SIGS.get(sig)
        if d is None:
            bad.append("%s: not in build/fpga_pins.json" % sig)
            continue
        want = (d["ball"], d["bank"], d["pad"] + ("/" + d["dual"] if d["dual"] not in ("", "-") else ""), d["direction"])
        if (ball, bank, pad, dirn) != want:
            bad.append("%s: the table says %s, the plan %s" % (sig, " ".join((ball, bank, pad, dirn)), " ".join(want)))
        n = B.pin_net.get((FPGA, ball))
        if sig in tied:
            if not re.search(tied[sig][0], n or ""):
                bad.append("%s: ball %s is on %s, wanted /%s/" % (sig, ball, short(n), tied[sig][0]))
            continue
        if short(n) != sig:
            bad.append("%s: ball %s is on %s in the netlist" % (sig, ball, short(n)))
            continue
        p = pulls(n)
        for v, way in re.findall(r"(?<!x )(\d+(?:\.\d+)?) k (up|down)", use):
            if float(v) * 1e3 not in p[way]:
                bad.append("%s: the Use column says %s k %s, the netlist has %s" % (sig, v, way, " / ".join(g(x / 1e3) + " k" for x in sorted(p[way])) or "none"))
        for v in re.findall(r"(?<!x )(?<![\d.])(\d+(?:\.\d+)?) ohm(?! across)", use):
            if float(v) not in series(n):
                bad.append("%s: the Use column says %s ohm in series, the netlist has %s" % (sig, v, " / ".join(g(x) for x in sorted(series(n))) or "none"))
        for v, volts in re.findall(r"2 x ([\d.]+) ohm at ([\d.]+) V", use):
            other = [s for s, e in SIGS.items() if d["diff"].endswith("_OF_" + e["pad"])]
            r, vc = term(n, ball_net(other[0])) if other else (None, None)
            if r is None or g(r) != v or vc is None or g(round(vc, 2)) != volts:
                bad.append("%s: the Use column says 2 x %s ohm at %s V, the netlist has %s at %s" % (sig, v, volts, r, vc))
    missing = sorted(set(SIGS) - set(seen))
    twice = sorted({s for s in seen if seen.count(s) > 1})
    if missing:
        bad.append("not in the table: " + ", ".join(missing))
    if twice:
        bad.append("in the table twice: " + ", ".join(twice))
    return rows, bad


def ball_list(s, i):
    """The balls at s[i:]: "B11", "H2/G1", "D5 E1 E3", "B2-B5" -> ([balls], end)."""
    m = re.compile(r"([A-Y]\d{1,2})\b").match(s, i)
    if not m or m.group(1) not in BALLS:
        return [], i
    out, j = [m.group(1)], m.end()
    while True:
        r = re.compile(r"-([A-Y])(\d{1,2})\b").match(s, j)
        if r and r.group(1) == out[-1][0]:
            out += [r.group(1) + str(k) for k in range(int(out[-1][1:]) + 1, int(r.group(2)) + 1)]
            j = r.end()
            continue
        n = re.compile(r"(?:/| )([A-Y]\d{1,2})\b").match(s, j)
        if n and n.group(1) in BALLS:
            out.append(n.group(1))
            j = n.end()
            continue
        return out, j


def ball_mentions(text):
    """Every "SIGNAL BALL" the prose names (docs/INTERFACES.md outside the pin map, PLAN.md): `CLK25` on B11,
    PPS_GPSDO L18, SD_D0-3 B2-B5, EMMC_D0-7 D5 E1 ..., IMU_INT1/2 (A3/A4), `P2C_CLK` on G2/F1 (a pair: P then N)."""
    hits, bad = 0, []
    for d in ("docs/INTERFACES.md", "PLAN.md"):
        s = text[d]
        a, b = s.find("<!-- pinmap:begin -->"), s.find("<!-- pinmap:end -->")
        if a >= 0:
            s = s[:a] + re.sub(r"[^\n]", " ", s[a:b]) + s[b:]          # the pin map is pin_map()'s; keep the lines
        for m in re.finditer(r"(?<![\w/])([A-Z][A-Z0-9]*(?:_[A-Z0-9]+)*)(?:([-/])(\d+))?", s):
            name, sep, last = m.groups()
            if name in SIGS:
                sigs = [name]
                if sep:
                    st = re.match(r"(.*?)(\d+)$", name)
                    sigs = [st.group(1) + str(k) for k in range(int(st.group(2)), int(last) + 1)] if st else []
                    if not all(x in SIGS for x in sigs):
                        continue
            elif name + "_P" in SIGS and name + "_N" in SIGS and not sep and s[m.start() - 1] in "`*" and s[m.end():m.end() + 1] in ("`", "*"):
                sigs = [name + "_P", name + "_N"]          # a pair named by its base, in backticks or bold only
            else:
                continue
            j = m.end()
            while j < len(s) and s[j] in "`*":
                j += 1
            k = re.compile(r" on | \(| ").match(s, j)
            if not k:
                continue
            balls, _ = ball_list(s, k.end())
            if not balls:
                continue
            hits += 1
            if len(balls) > len(sigs) or (sep and len(balls) != len(sigs)):
                bad.append("%s:%d: %s names %d balls (%s)" % (d, s.count("\n", 0, m.start()) + 1, name, len(balls), " ".join(balls)))
                continue
            for sig, bl in zip(sigs, balls):
                if SIGS[sig]["ball"] != bl:
                    bad.append("%s:%d: %s on %s, the plan has %s" % (d, s.count("\n", 0, m.start()) + 1, sig, bl, SIGS[sig]["ball"]))
    return hits, bad


# ---- the harness (docs/HARNESS.md) and the power budget ----------------------------------------------------------------

def harness(text):
    """docs/HARNESS.md's table against tools/harness_config.py (what build/harness.json is made from) and the netlist:
    each function's connector part, the JST-GH pins' functions, the ECP5 board's references the rows name."""
    doc = text["docs/HARNESS.md"]
    rows, bad = 0, []
    for line in doc.splitlines():
        c = [x.strip() for x in line.strip().strip("|").split("|")]
        if len(c) < 4 or not line.startswith("| "):
            continue
        funcs = [f for f in re.findall(r"\b[A-Z][A-Z0-9_]+\b", c[0]) if f in HC.CONNECTORS]
        if not funcs:
            continue
        rows += 1
        part = "SM06B-GHS-TB" if re.search(r"SM06B-GHS-TB|JST-GH 6", c[1]) else "BWSMA-KWE-Z001" if "BWSMA-KWE-Z001" in c[1] else "BWMMCX-KE" if "MMCX" in c[1] else None
        names = {p: n.strip().upper().replace(" ", "_") for p, n in re.findall(r"(?:^|, )(\d) ([^,(]+?)(?: \([^)]*\))?(?=,|$)", c[2])}
        refs = re.findall(r"the ECP5 board's (J\d+)(?:, (J\d+))?", c[1])
        refs = [r for t in refs for r in t if r]
        for k, f in enumerate(funcs):
            ref, hpart, pins = HC.CONNECTORS[f]
            if part != hpart:
                bad.append("%s: the table's connector is %s, the board's %s" % (f, part, hpart))
            if ref not in B.comps or hpart not in B.comps[ref]["fp"]:
                bad.append("%s: %s is not a %s in the netlist (%s)" % (f, ref, hpart, B.comps.get(ref, {}).get("fp")))
            if part == "SM06B-GHS-TB":
                got = {p: n for p, (rx, n) in pins.items()}
                if got != names:
                    bad.append("%s: the table's pins %s, the board's %s" % (f, names, got))
            if refs and (k >= len(refs) or refs[k] != ref):
                bad.append("%s: the table names %s, the board's is %s" % (f, refs[k] if k < len(refs) else "nothing", ref))
    return rows, bad


REGULATORS = ["TPS7A9401", "LM76005", "TPS2121", "LP5907", "TLV62569", "LM61460"]


def budget_regulators(text):
    """docs/POWER_BUDGET.md's regulator table covers every regulator on the board: as many rows of each part as the
    netlist has parts."""
    if "| Rail | From | Regulator |" not in text["docs/POWER_BUDGET.md"]:
        return 0, []
    bad = []
    for part in REGULATORS:
        rows = sum(1 for r in PB["regulators"] if r["part"].startswith(part))
        if rows != count(part):
            bad.append("%d rows of %s, the netlist has %d" % (rows, part, count(part)))
    return len(REGULATORS), bad


def reg(rail):
    return [r for r in PB["regulators"] if r["rail"] == rail][0]


def reg_row(m):
    r = [x for x in PB["regulators"] if x["rail"] == m.group(1)]
    if not r:
        return ["(no such rail in build/power_budget.json)"] + [None] * 8
    r = r[0]
    return [r["rail"], r["from_rail"], r["part"], "%.3f" % r["typ_a"], "%.3f" % r["max_a"], "%.2f" % r["rating_a"],
            "%.1f" % r["margin"], "%.3f" % r["input_max_a"], "%.2f" % r["loss_max_w"]]


# ---- the values the claims below read ---------------------------------------------------------------------------------

N_SHEETS = len(re.findall(r'"Sheetfile" "[^"]+"', open(os.path.join(ROOT, "hardware", "DroneChirp-ECP5.kicad_sch"), encoding="utf-8").read()))
N_ERC = sum(len(s["violations"]) for s in ERC["sheets"])
ALSO = re.findall(r"\b([A-Y]\d{1,2})\b", PLAN["also_fits"].split("balls")[1]) if "balls" in PLAN["also_fits"] else []
UNUSED_25F = (all(B.pin_net.get((FPGA, b), "").startswith("unconnected-") for b in ALSO)
              and not any(d["ball"] in ALSO for d in SIGS.values()))
TX2_JACKS = jacks_from(ball_net("TX2_P")) | jacks_from(ball_net("TX2_N"))
TX2_KIND = {("MMCXs" if "MMCX" in B.comps[j]["fp"] else "U.FLs" if "U.FL" in B.comps[j]["fp"] else B.comps[j]["fp"]) for j in TX2_JACKS}
F_REF = FREQ["p2c_clk_p"]                          # the LPF's fabric clock: the transceivers' reference too (LMK1D1204)
VCCIO = {short(B.pin_net[(FPGA, p)]) for p in B.pads[FPGA] if re.match(r"VCCIO\d", B.pins[(FPGA, p)][1])}


def tap_value(rf):
    """The monitor tap's resistor: from the switch's throw, through its 10 nF, the resistor to the post-filter line."""
    for r, v, mid in across(net_at("U1402", rf)):
        for r2, v2, o in across(mid):
            if r2.startswith("R") and short(o).startswith("POSTF"):
                return v2
    return None


def dly_divider():
    """The delay chip's LEN input: (series from its expander port, down) in ohms (since 2026-11-25 a TCA6416A, U107)."""
    s = [v for r, v, o in across(net_at("U107", "P12")) if r.startswith("R")]
    p = pulls(net_at("U105", "LEN"))
    return s, p


def numword(n):
    return WORDS[n] if n < len(WORDS) else str(n)


CLAIMS = [
    # README's status lines
    ("the pin plan's size (build/fpga_pins.json)", r"(\d+) signals in build/fpga_pins\.json", ["README.md"], ["%d" % len(SIGS)]),
    ("the I/O balls checked against Trellis", r"checked against Trellis on all (\d+) I/O balls", ["README.md"],
     ["%d" % sum(1 for b in PLAN["balls"].values() if b.get("io"))]),
    ("the balls the -25F lacks, unused (fpga_pins also_fits, the netlist)", r"avoids the (\w+) balls the -25F lacks", ["README.md"],
     [numword(len(ALSO)) if UNUSED_25F else "(some are used)"]),
    ("the -25F's missing balls", r"leaves (\w+) I/O balls unconnected \(([A-Z0-9,\s]+)\), none of which this plan uses", ["docs/INTERFACES.md"],
     lambda m: [numword(len(ALSO)), m.group(2) if re.findall(r"[A-Y]\d+", m.group(2)) == ALSO and UNUSED_25F else ", ".join(ALSO)]),
    ("the schematic's size (the root sheet, the netlist)", r"Schematic \((\w+) sheets, ([\d,]+) parts, ([\d,]+) nets\)", ["README.md"],
     [numword(N_SHEETS), "{:,}".format(int(round(len(B.comps), -2))), "{:,}".format(int(round(len(B.nets), -2)))]),
    ("ERC (hardware/checks/erc.json)", r"\*\*ERC (\d+)\*\* \(KiCad ([\d.]+)", ["README.md"], ["%d" % N_ERC, ERC["kicad_version"]]),
    ("the power budget in the README (build/power_budget.json)", r"generated by sim/power_budget\.py: ([\d.]+) W typical, ([\d.]+) W at every maximum",
     ["README.md"], ["%.1f" % PB["input"]["vin_typ_w"], "%.1f" % PB["input"]["vin_max_w"]]),
    ("DCU1's connectors (from the TX2 balls)", r"brings\s+one more transmit channel to (\w+) (U\.FLs|MMCXs)", ["README.md"],
     [numword(len(TX2_JACKS)), "/".join(sorted(TX2_KIND))]),
    ("DCU1's port", r"it has no DCU1 \(the (U\.FL|MMCX) (?:test )?port", ["docs/INTERFACES.md"], ["/".join(sorted(TX2_KIND))[:-1]]),
    # docs/POWER_BUDGET.md (sim/power_budget.py writes it from build/power_budget.json: regenerated?)
    ("a regulator's row (build/power_budget.json)",
     r"(?m)^\| (\+\w+) \| (\+\w+) \| ([^|]+?) \| ([\d.]+) \| ([\d.]+) \| ([\d.]+) \| ([\d.]+)x \| ([\d.]+) \| ([\d.]+) \|$",
     ["docs/POWER_BUDGET.md"], reg_row),
    ("the drone's input power", r"\*\*From the drone:\*\* ([\d.]+) W typical, ([\d.]+) W at every maximum \(heaters at their ([\d.]+) W cap\): "
     r"([\d.]+) A at\s+6\.0 V \(2S sagging\), ([\d.]+) A at 12 V, ([\d.]+) A at 25\.2 V", ["docs/POWER_BUDGET.md"],
     ["%.1f" % PB["input"]["vin_typ_w"], "%.1f" % PB["input"]["vin_max_w"], g(fw("HEATER_MAX_MW_LIMIT") / 1e3),
      "%.2f" % PB["input"]["at_6v_max_a"], "%.2f" % PB["input"]["at_12v_max_a"], "%.2f" % PB["input"]["at_25v_max_a"]]),
    ("USB-C without the heaters", r"with the heaters off the board takes ([\d.]+) A typical, ([\d.]+) A at every\s+maximum",
     ["docs/POWER_BUDGET.md"], ["%.2f" % PB["usb"]["no_heaters_typ_a"], "%.2f" % PB["usb"]["no_heaters_max_a"]]),
    ("USB-C without the heaters, in the plan", r"without the heaters the board takes up to ([\d.]+) A \(docs/POWER_BUDGET\.md\)", ["PLAN.md"],
     ["%.2f" % PB["usb"]["no_heaters_max_a"]]),
    ("the GNSS LNAs (the netlist)", r"\| (\w+) BGA524N6 \|", ["docs/POWER_BUDGET.md"], [numword(count("BGA524N6"))]),
    # (Schematic agent 2, 2026-12-01, netlist rp13) the tap switches U712/U812 moved to +3V3_RF: the RX muxes stay on +3V3
    ("the +3V3 switches (the netlist)", r"HD3SS3212 x(\d) \(the RX muxes\), PE42540 x(\d)", ["docs/POWER_BUDGET.md"],
     ["%d" % sum(1 for r, c in B.comps.items() if c["value"] == "HD3SS3212" and net_at(r, "VCC") == net("+3V3")),
      "%d" % count("PE42540")]),
    ("the tap switches on +3V3_RF (the netlist)", r"tap switches U712/U812 \(HD3SS3212 x(\d)\)", ["docs/POWER_BUDGET.md"],
     ["%d" % sum(1 for r, c in B.comps.items() if c["value"] == "HD3SS3212" and net_at(r, "VCC") == net("+3V3_RF"))]),
    ("the samplers' rail (the netlist: what is on +2V5_SMP)", r"ADCLK944 \(second stage\), samplers x(\d), VT dividers( \| |, PE\w+ \|)",
     ["docs/POWER_BUDGET.md"],
     ["%d" % sum(1 for r, c in B.comps.items() if c["value"] == "NB7V52M" and net_at(r, "VCC") == net("+2V5_SMP")),
      (", %s |" % [B.comps[r]["value"] for r, c in B.comps.items() if c["value"].startswith("PE4") and any(B.pin_net.get((r, p)) == net("+2V5_SMP") for p in B.pads[r])][0])
      if any(c["value"].startswith("PE4") and any(B.pin_net.get((r, p)) == net("+2V5_SMP") for p in B.pads[r]) for r, c in B.comps.items())
      else " | "]),
    ("the delay chip's regulator (build/power_budget.json)", r"has its own (TPS7A9401) \((\+3V3_DLY), from (\+5V)\)", ["PLAN.md"],
     [reg("+3V3_DLY")["part"].split(" ")[0], "+3V3_DLY", reg("+3V3_DLY")["from_rail"]]),
    ("the TPS7A9401s (the netlist)", r"\+2V5_SMP\*\*, a (\w+) TPS7A9401", ["PLAN.md"], [ORDINAL[count("TPS7A9401")]]),
    # the clocks (the LPF's FREQUENCY constraints)
    ("the transceiver reference (the LPF's p2c_clk_p)", r"transceiver reference \| \*\*([\d.]+) MHz\*\* = (\d+) / (\d+)", ["docs/INTERFACES.md"],
     lambda m: [num(F_REF), num(F_REF * int(m.group(3))), m.group(3)]),
    ("the reference's copies (the LPF)", r"\| (?:DCU0 REFCLK|fabric clock|DCU1 REFCLK|test point) \| ([\d.]+) MHz \|", ["docs/INTERFACES.md"], [num(F_REF)]),
    ("the line rate", r"DCU x(\d+) = \*\*(\d+) Gb/s\*\*", ["docs/INTERFACES.md"], lambda m: [m.group(1), num(F_REF * int(m.group(1)) / 1e3)]),
    ("the system clock (the LPF's clk25)", r"\| system clock \| (\d+) MHz \| oscillator (X\d+) \|", ["docs/INTERFACES.md"],
     [num(FREQ["clk25"]), [r2 for r, v, o in across(ball_net("CLK25")) for r2, p in B.nets[o] if r2.startswith("X")][0]]),
    ("the PHY's clock (the LPF's eth_rxc)", r"\| Ethernet \| (\d+) MHz \(RGMII RXC\)", ["docs/INTERFACES.md"], [num(FREQ["eth_rxc"])]),
    ("the banks' VCCIO (the netlist)", r"Every bank's VCCIO is (\+\w+)", ["docs/INTERFACES.md", "PLAN.md"], ["/".join(sorted(VCCIO))]),
    # the pMCU and the sensors (the firmware, the I2C map)
    ("the pMCU's I2C address (firmware/src/config.h)", r"fixed 7-bit \*\*(0x[0-9A-F]+)\*\* \(`HOST_I2C_ADDR`\)", ["docs/INTERFACES.md"],
     ["0x%02X" % fw("HOST_I2C_ADDR")]),
    ("the pMCU's I2C pull-ups", r"(\d+(?:\.\d)?) k pull-ups to \+3V3 on the board", ["docs/INTERFACES.md"],
     [g(max(pulls(ball_net("PMCU_SCL"))["up"]) / 1e3)]),
    ("TX_EN's pull-down", r"`TX_EN`, the FPGA's ball directly \((\d+) k down\)", ["docs/INTERFACES.md"], [g(min(pulls(ball_net("TX_EN"))["down"]) / 1e3)]),
    # (Layout agent 11, 2026-12-01: the ALERT_N row is gone with the net (rp10, 2026-11-27): its ball lookup raised
    # KeyError and the whole check crashed.  INTERFACES.md says the pin is gone; nothing is left to compare.)
    ("the CC lines' resistors", r"`MON_CC1`, `MON_CC2`: the USB-C's CC1/CC2 through (\d+) k", ["docs/INTERFACES.md"],
     ["/".join(sorted({g(v / 1e3) for k in "12" for r, v, o in across(net("MON_CC" + k)) if "CC" in short(o)}))]),
    ("the ADC's address and step", r"The ADS7128's channels \((0x[0-9A-F]+); AVDD = (\+\w+) is its reference: ([\d.]+) mV a step\)",
     ["docs/INTERFACES.md"], [("0x%02X" % I2C["U1407"][1]), short(net_at("U1407", "AVDD")),
                              "%.2f" % (3300 / 4096)]),
    ("the new sensors' addresses (the straps)", r"(?s)an ADS7128 at (0x[0-9A-F]+) .*?seven TMP1075s \((0x[0-9A-F]+)-(0x[0-9A-F]+)\), a BME688 \((0x[0-9A-F]+);"
     r".*?an LSM6DSO \((0x[0-9A-F]+)\)", ["PLAN.md"],
     ["0x%02X" % I2C["U1407"][1],
      # (Schematic agent 2, netlist rp14) the telemetry sheet's seven are U14xx; the pod's fourth, U513, is at 0x5F too now
      "0x%02X" % min(a for r, (f, a) in I2C.items() if f == "TMP1075" and r.startswith("U14")),
      "0x%02X" % max(a for r, (f, a) in I2C.items() if f == "TMP1075" and r.startswith("U14")),
      "0x%02X" % [a for f, a in I2C.values() if f == "BME688"][0], "0x%02X" % [a for f, a in I2C.values() if f == "LSM6DSO"][0]]),
    ("the heaters' INA226 (the straps)", r"measured by an INA226\s+at (0x[0-9A-F]+)", ["PLAN.md"],
     ["0x%02X" % [a for r, (f, a) in I2C.items() if f == "INA226" and net_at(r, "IN-") == net("+5V_HEAT")][0]]),
    ("the two new INA3221s (the straps)", r"two more INA3221s \((0x[0-9A-F]+), (0x[0-9A-F]+)\)", ["PLAN.md"],
     ["0x%02X" % a for a in sorted(a for r, (f, a) in I2C.items() if f == "INA3221" and r not in ("U410", "U411"))]),
    # the resistors the prose quotes (the netlist)
    ("the microSD's series resistors", r"The board terminates each line at the FPGA \((\d+) ohm\s+CLK, (\d+) ohm the rest\)", ["docs/INTERFACES.md"],
     [g(min(series(ball_net("SD_CLK")))), "/".join(sorted({g(v) for s in ("SD_CMD", "SD_D0", "SD_D1", "SD_D2", "SD_D3") for v in series(ball_net(s))}))]),
    ("SD_PWR_EN's pull-down", r"drive SD_PWR_EN high to power the\s+card \((\d+) k down\)", ["docs/INTERFACES.md"],
     [g(min(pulls(ball_net("SD_PWR_EN"))["down"]) / 1e3)]),
    ("the eMMC's resistors", r"(\d+) ohm on CLK, (\d+) ohm on the rest at the FPGA; CMD (\d+) k and DAT0-7 (\d+) k up;\s+RST_N (\d+) k up",
     ["docs/INTERFACES.md"],
     [g(min(series(ball_net("EMMC_CLK")))), "/".join(sorted({g(v) for s in ["EMMC_CMD", "EMMC_RST_N"] + ["EMMC_D%d" % k for k in range(8)] for v in series(ball_net(s))})),
      g(min(pulls(ball_net("EMMC_CMD"))["up"]) / 1e3), "/".join(sorted({g(v / 1e3) for k in range(8) for v in pulls(ball_net("EMMC_D%d" % k))["up"]})),
      g(min(pulls(ball_net("EMMC_RST_N"))["up"]) / 1e3)]),
    ("the eMMC, fitted or not (the netlist's DNP; the owner, 2026-12-25)", r"\*\*The eMMC, (not fitted|fitted)", ["docs/INTERFACES.md"],
     ["not fitted" if B.comps["U1505"]["dnp"] else "fitted"]),
    ("the eMMC's size (its part)", r"\): (\d+) GB, HS52 at", ["docs/INTERFACES.md"], [re.search(r"(\d+)GB", B.comps["U1505"]["value"]).group(1)]),
    ("the F9P buses' pull-ups", r"(\d+(?:\.\d)?) k up on the FPGA's side", ["docs/INTERFACES.md"],
     ["/".join(sorted({g(v / 1e3) for s in ("F9PA_SDA", "F9PA_SCL", "F9PB_SDA", "F9PB_SCL") for v in pulls(ball_net(s))["up"]}))]),
    # (Layout agent 11, 2026-12-01: MON_SEL left the FPGA with rp10 (U107's P16), so its net is read by name, not by ball)
    ("MON_SEL's pull-down", r"\*\*MON_SEL\*\* \(since 2026-11-27 U107's P16[^)]*\): low \((\d+) k down\)", ["docs/INTERFACES.md"],
     [g(min(pulls(net("MON_SEL"))["down"]) / 1e3)]),
    ("TRIG_OUT's pull-down", r"\*\*TRIG_OUT\*\* \(A2\): drive it \((\d+) k down while unconfigured\)", ["docs/INTERFACES.md"],
     [g(min(pulls(ball_net("TRIG_OUT"))["down"]) / 1e3)]),
    ("the monitor taps", r"Each channel's (\d+) ohm\s+tap always sees 50 ohm", ["docs/INTERFACES.md"], [g(tap_value("RF1"))]),
    ("the monitor switch and its tap (the netlist)", r"\*\*the fifth sampler\*\* into DCU1 ch0 RX through an? (?:absorptive )?(\w+)\s+from either channel's post-filter line \((\d+) ohm",
     ["PLAN.md"], [B.comps["U1402"]["value"], g(tap_value("RF1"))]),
    ("the terminations at the FPGA (P2C_CLK, REF_MON)", r"`(P2C_CLK|REF_MON)` on \w+/\w+ \([^)]*\), LVDS, terminated 2 x ([\d.]+) ohm at ([\d.]+) V", ["docs/INTERFACES.md"],
     lambda m: [m.group(1)] + [g(x) if x is not None else "?" for x in (lambda t: (t[0], round(t[1], 2) if t[1] else None))(term(ball_net(m.group(1) + "_P"), ball_net(m.group(1) + "_N")))]),
    ("P2C_CLK's termination in the plan", r"2 x ([\d.]+) ohm across the pair, the centre at ([\d.]+) V \((\d+) k / (\d+) k\s+from \+3V3\)", ["PLAN.md"],
     (lambda t, p: [g(t[0]), g(round(t[1], 2)), g(max(p["up"]) / 1e3), g(min(p["down"]) / 1e3)])(
         term(ball_net("P2C_CLK_P"), ball_net("P2C_CLK_N")),
         pulls([o for r, v, o in across(ball_net("P2C_CLK_P")) if r.startswith("R")][0]))),
    ("the REFCLK test point", r"MMCX (J\d+) \(REFCLK TP\) through (\d+) ohm and (\d+) nF", ["docs/INTERFACES.md"],
     (lambda j: [j, g([v for r, v, o in across(net_at("U104", "OUT2_P")) if r.startswith("R") and not B.rail(o) and o != net_at("U104", "OUT2_N")][0]),
                 g([v for r, v, o in across(B.pin_net[(j, "1")]) if r.startswith("C")][0] * 1e9)])(sorted(jacks_from(net_at("U104", "OUT2_P")))[0])),
    # (netlist rp17, no squarer) REF_MON fed from REF IN's bypass node: the link from SQ_P and the leg's DC block
    ("REF_MON's feed and DC blocks", r"REF IN's bypass node through (R\d+) \(rp17: no squarer\), (\d+) nF a leg", ["docs/INTERFACES.md"],
     [[r for r, v, o in across(B.pin_net[("R180", "2")]) if r.startswith("R") and o == B.pin_net[("C1426", "1")]][0],
      g([v for r, v, o in across(B.pin_net[("C1426", "1")]) if r.startswith("C")][0] * 1e9)]),
    ("the delay chip's ECL inputs", r"each reaches its expander port through ([\d.]+) k with\s+([\d.]+) k down", ["PLAN.md"],
     (lambda s, p: [g(s[0] / 1e3), g(min(p["down"]) / 1e3)])(*dly_divider())),
    ("the delay chip's D lines, straight from the expander", r"(?s)D0-D9 take LVCMOS .{0,80}?(straight) from the expander's ports",
     ["PLAN.md"],
     ["straight" if all(net_at("U105", "D%d" % k) == net_at("U107", ("P0%d" % k) if k < 8 else ("P1%d" % (k - 8)))
                        for k in range(10)) else "(a D line is not straight from U107)"]),
    ("FTUNE's divider and trim resistor", r"FTUNE is held at mid-supply by (\d+) k / (\d+) k\*\*.*?with a DNP ([\d.]+) k from a\s+spare expander port", ["PLAN.md"],
     (lambda p: [g(max(p["up"]) / 1e3), g(min(p["down"]) / 1e3),
                 g([value(B.comps[r]["value"]) for r, pin in B.nets[net_at("U107", "P15")] if r.startswith("R") and B.comps[r]["dnp"]][0] / 1e3)])(
         pulls(net_at("U105", "FTUNE")))),
    ("the RX muxes' bias", r"\*\*(\d+) k a leg to ground\s+on the mux's side\*\*", ["PLAN.md"],
     ["/".join(sorted({g(v / 1e3) for u in ("U711", "U811") for f in ("A0p", "A0n") for v in pulls(net_at(u, f))["down"]}))]),
    ("TRIG OUT's resistors", r"TRIG OUT \(both\s+halves of a 74LVC2G17 through (\d+) ohm each", ["PLAN.md"],
     ["/".join(sorted({g(v) for f in ("1Y", "2Y") for v in series(net_at("U1417", f))}))]),
    ("the RX lanes' muxes", r"ch0 RX <- RX mux (U\d+), ch1 RX <- (U\d+)", ["PLAN.md"],
     [[r2 for r, v, o in across(ball_net(s)) for r2, p in B.nets[o] if B.comps[r2]["value"] == "HD3SS3212"][0] for s in ("RX0_P", "RX1_P")]),
]

CHECKS = [
    ("docs/INTERFACES.md 1, the pin map", pin_map),
    ("balls named in the prose", ball_mentions),
    ("docs/INTERFACES.md 3, the pMCU's pins", pmcu_table),
    ("docs/INTERFACES.md 4, the I2C map", i2c_table),
    ("docs/INTERFACES.md 4.1, the ADC's channels", adc_table),
    ("docs/HARNESS.md, the connectors", harness),
    ("docs/POWER_BUDGET.md, the regulators", budget_regulators),
]


# ---- docs/CAMPAIGN.md (shared; Thermal agent T2, 2026-12-01): the firmware's set-point limits and status criteria
# (firmware/src/config.h), and this board's own set-point window (sim/thermal_window.py's run behind CAMPAIGN.md) ------
DOCS.append("docs/CAMPAIGN.md")
_CFG = {m.group(1): int(m.group(2)) for m in re.finditer(r"^#define (\w+) \(?(-?\d+)\)?", open(os.path.join(
    ROOT, "firmware", "src", "config.h"), encoding="utf-8").read(), re.M)}
_WIN = json.load(open(os.path.join(ROOT, "build", "thermal_t1", "window_pl_t1.json")))["ranges"]
_c = lambda k: "%.2f" % (_CFG[k] / 100.0)
_w = lambda k: ["%.1f" % v for v in _WIN[k]]
CLAIMS += [
    ("CAMPAIGN: the set point's limits", r"a commanded set point between ([\d.]+) and ([\d.]+) C", ["docs/CAMPAIGN.md"],
     [_c("SETPOINT_MIN_C100"), _c("SETPOINT_MAX_C100")]),
    ("CAMPAIGN: the calibration's set-point tolerance", r"the firmware flags a\s+difference of more than ([\d.]+) C",
     ["docs/CAMPAIGN.md"], [_c("SETPOINT_CAL_TOL_C100")]),
    ("CAMPAIGN: ready to map, 10^-3", r"changed by less than (\d+) mW over the last (\d+) s", ["docs/CAMPAIGN.md"],
     [str(_CFG["HEATER_READY_MW"]), str(_CFG["HEATER_READY_S"])]),
    ("CAMPAIGN: ready to map, 3 x 10^-4", r"tighter criterion is (\d+) mW over the last (\d+) s", ["docs/CAMPAIGN.md"],
     [str(_CFG["HEATER_READY2_MW"]), str(_CFG["HEATER_READY2_S"])]),
    ("CAMPAIGN: a loop at its floor or limit", r"stayed under (\d+) mW, or over (\d+) % of\s+its group's limit, or the "
     r"heaters' total over (\d+) % of the cap, for (\d+) s", ["docs/CAMPAIGN.md"],
     [str(_CFG["HEATER_FLOOR_MW"]), str(_CFG["HEATER_LIMIT_PCT"]), str(_CFG["HEATER_LIMIT_PCT"]),
      str(_CFG["HEATER_LIMIT_HOLD_MS"] // 1000)]),
    ("CAMPAIGN: the over-temperature levels", r"stay at (\d+) C \(trip\) and (\d+) C \(clear\)", ["docs/CAMPAIGN.md"],
     [str(_CFG["HEATER_OVERTEMP_C100"] // 100), str(_CFG["HEATER_OVERTEMP_CLEAR_C100"] // 100)]),
    ("CAMPAIGN: the ECP5's flight band", r"\| Flight band(?: of \(set point - air\))?, ECP5[^|]*\| ([\d.]+) to ([\d.]+) C \|",
     ["docs/CAMPAIGN.md"], _w("flight")),
    ("CAMPAIGN: the ECP5's calibration band", r"\| Calibration band, ECP5 \| ([\d.]+) to ([\d.]+) C \|", ["docs/CAMPAIGN.md"],
     _w("lab")),
]
