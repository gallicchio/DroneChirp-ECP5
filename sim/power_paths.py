#!/usr/bin/env python3
"""power_paths.py - DroneChirp-ECP5's copy (forked), ported from the pod's on 2026-12-09 (the consistency audit; the
pod repo's docs/review/DECISIONS.md "The audit's phase 2"): --board ecp5, the default here, models this board's three
precision TPS7A9401 rails from netlist rp17 and build/power_budget.json; the pod's paths (rc3, rc21) are kept as the
pod has them.  Until then this file was the pod's rev A model (SYZYGY's 5 V, the LTC6957-2, LTC5582s) and did not
describe this board.

The pod's three TPS7A9401 rails: what sets them, how far they wander (board to board and lab to
flight), whether every load stays inside its supply range, and what the wander does at the SMA jacks.

The rails (gen/sch_control.py, power(): ldo() calls; loads from gen/sch_signal.py):
  U404 +3V3_PLL  from +5V,  R_NR/SS 22 k   -> the LMX2572 (U102) only
  U405 +3V3_RF   from +5V,  R_NR/SS 22 k   -> LTC6957-2 squarer U101, LMK1D1204 U104, LTC5582 U203/U303,
                                              PE43711 U204/U304 (and the DNP PGA-103+ U205/U305 through its choke)
  U406 +2V5_CML  from +3V3, R_NR/SS 16.9 k -> NB7V52M U201/U301 (VCC, output chokes, VT bias dividers),
                                              ADCLK944 U103, the enable gates SN74LVC1G08 U202/U302
Each output passes a 50 mohm shunt (R494/R495/R496) after the node SNS senses, so the loads sit I x R below it.

The TPS7A94 has no feedback divider: VOUT = I_NR/SS x R_NR/SS - VOS (data sheet 7.3.1 p.28, 8.1.10 eq. 6 p.41),
I_NR/SS = 150 uA +-1 % and VOS +-2 mV over line, load and TJ -40..125 C (6.5 p.6).

Monte Carlo (default 20000 boards), two cases:
  spec : R at its part's tolerance (thin film RT0402BRD, +-0.1 %, where gen/sch_control.py names an "R ... TF" set
         resistor, as all three rails do since rev B and RC2; thick film 0402WGF, +-1 %, otherwise: Thermal agent T1,
         2026-12-01), I_NR/SS +-1 %, VOS +-2 mV, each a normal with 3 sigma = the limit, truncated
         at the limit; load current 0.8-1.2 x sim/budget.py's estimate (uniform), shunt +-1 %.
  typ  : the same resistor, but I_NR/SS and VOS from the data sheet's population histograms (figures 6-45, 6-46).
Corners: every tolerance at its limit (and, for flight, the resistor's +-100 ppm/C over -10..+40 C).
Lab to flight: the regulators sit at the pod's cold end, outside the 65 C zone, so they see ambient: lab 25 C,
flight -10..+40 C (assumed).  Junction = ambient + P x 46.1 C/W (the data sheet's JEDEC theta_JA, a high estimate).
Drift = I_NR/SS(TJ) from figure 6-51, VOS(TJ) from figure 6-52 (typical curves) and the resistor's TCR drawn uniform
in its part's limit (thin film +-25 ppm/C, thick film +-100 ppm/C; the sign of a given part is unknown).

At the jack: the NB7V52M's output current sets the level (its swing against VCC from data sheet table 4); the jack's
phase follows the clock path REF IN -> LTC6957-2 -> LMX2572 -> ADCLK944 -> NB7V52M clock-to-Q.  The LMK1D1204
(the GTP's reference) only moves the data's arrival at the flip-flop's D input: retimed, it reaches the jack only
as a loss of eye-centring margin.  Where a data sheet gives no sensitivity, the bound implied by its min/max (or
max - typ) limits, linearised over the specified range, is used and labelled "bound".

    python3 sim/power_paths.py [--board rc3|rc21] [--n 20000] [--json OUT]

Two boards (the consistency audit, 2026-12-09; docs/review/DECISIONS.md "Six questions from the consistency audit").
--board rc3, the default (RC3, the board to order; writes build/power_paths.json): the set resistors and shunts from the
frozen netlist build/rc3/frozen_hw_rc3_9m; the loads from build/budget.json "power" (no squarer: U101 DNP; the
BUK98150-55A pass devices, so no base current on +3V3; the TLV9064 on +5V); U404 and U405 fed from +5V_SZG, ahead of
F401 and R497; U406 fed from +3V3 through FB401 and R498, which carry the non-heater 3.3 V current only, since heater
group 1 takes its own net from J1 pin 40 (NT401, U517); +2V5_CML sensed remotely at R481 (SNS_CML), so R496 and the
trunk sit inside the loop and the loads see the set point less only the copper from the sense point (the DC solve's).
With no squarer nothing on +3V3_RF reaches the jack's phase.  --board rc21: RC2.1 as before (gen/sch_control.py's
ldo() calls, budget.json "power_rc21", local sense; writes build/power_paths_rc21.json).
"""
import argparse
import json
import math
import os
import re
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FREQS = (300e6, 1e9, 1.5e9)
T_LAB, T_FLIGHT = 25.0, (-10.0, 40.0)
ZONE_HOLD_C = 0.65


def rel(p):
    return os.path.join(ROOT, p)


# ---------------------------------------------------------------------------------------------------------------
# 0. the design, read from the generators (gen/ is read only here)
# ---------------------------------------------------------------------------------------------------------------
def line_of(text, pos):
    return text.count("\n", 0, pos) + 1


def read_ldos():
    """The ldo() calls in gen/sch_control.py: reference, input, rail, R_NR/SS, shunt reference; the shunt's value."""
    path = "gen/sch_control.py"
    t = open(rel(path)).read()
    # (2026-12-09) ldo(ref, x, rin, rout, r_ns, sref, ...) since RC3's revision 2 (gen/sch_control.py ldo()); rin is the
    # variable `feed` for U404 and U405 ("+5V" on RC2.1).  RC3's "R 16.7k TF 0603" does not match: RC2.1's call is read.
    rx = re.compile(r'ldo\("(U\d+)",\s*[-\d.]+,\s*(feed|"[^"]+"),\s*"([^"]+)",\s*"R ([\d.]+)k( TF)?",\s*"(R\d+)"')
    out = {}
    for m in rx.finditer(t):
        ref, vin, rail, rk, tf, sref = m.groups()
        vin = "+5V" if vin == "feed" else vin.strip('"')
        out[rail] = dict(ldo=ref, vin_rail=vin, r_set=float(rk) * 1e3, shunt_ref=sref, res=RES_THIN if tf else RES,
                         where="%s:%d" % (path, line_of(t, m.start())))
    m = re.search(r'series\("R ([\d.]+) SNS",\s*xo', t)
    r_sh = float(m.group(1)) if m else 0.05
    m2 = re.search(r"under (\d+) mV", t)
    claim = dict(text=m2.group(0), mv=float(m2.group(1)), where="%s:%d" % (path, line_of(t, m2.start()))) if m2 else None
    for v in out.values():
        v["r_shunt"] = r_sh if v["shunt_ref"] else 0.0
    return out, claim


BOARD = DEFAULT_BOARD = "ecp5" if os.path.basename(ROOT) == "DroneChirp-ECP5" else "rc3"   # main() sets it from --board


def _power():
    """The board's block of build/budget.json: RC3's "power", RC2.1's "power_rc21" (the pod's)."""
    b = json.load(open(rel("build/budget.json")))
    return b["power"] if BOARD == "rc3" else b.get("power_rc21", b["power"])


def read_loads():
    """sim/budget.py section 7's loads (name, rail, mA), as it writes them to build/budget.json (rev B: the
    flip-flops' VT bias dividers are among them); on the ECP5, sim/power_budget.py's rows (typical mA) on the three
    precision rails, from build/power_budget.json."""
    loads = []
    if BOARD == "ecp5":
        for r in json.load(open(rel("build/power_budget.json")))["loads"]:
            if r["rail"] in ("+3V3_PLL", "+3V3_RF", "+2V5_CML"):
                loads.append(dict(name=r["load"], rail=r["rail"], ma=r["typ_ma"],
                                  where="build/power_budget.json (sim/power_budget.py)"))
        return loads
    for d in _power()["loads"]:
        loads.append(dict(name=d["name"], rail=d["rail"], ma=d["ma"], where="build/budget.json (sim/budget.py section 7)"))
    return loads


def read_supply_a():
    """The pod's draw from the carrier's 5 V and 3.3 V (build/budget.json), and the 3.3 V draw without the heaters
    (RC3's group 1 takes its own net from J1 pin 40, so it does not pass FB401 and R498); on the ECP5, its +5V and +3V3
    rails' typical currents (build/power_budget.json's regulators)."""
    if BOARD == "ecp5":
        regs = {g["rail"]: g for g in json.load(open(rel("build/power_budget.json")))["regulators"]}
        return {"+5V": regs["+5V"]["typ_a"], "+3V3": regs["+3V3"]["typ_a"], "+3V3_no_heat": regs["+3V3"]["typ_a"]}
    w = _power()
    return {"+5V": w["from_5v_a"], "+3V3": w["from_3v3_a"],
            "+3V3_no_heat": w.get("from_3v3_without_heaters_a", w["from_3v3_a"])}


FROZEN_RC3 = "build/rc3/frozen_hw_rc3_9m/checks/netlist.net"


def read_ldos_ecp5():
    """The ECP5's three precision TPS7A9401s (the pod's U404, U405, U406) from netlist rp17 (hardware/checks/netlist.net),
    each sensed locally, its 50 mohm shunt after the sense node."""
    global FROZEN_RC3
    save, FROZEN_RC3 = FROZEN_RC3, "hardware/checks/netlist.net"
    try:
        return read_ldos_rc3()
    finally:
        FROZEN_RC3 = save


def read_ldos_rc3():
    """RC3's three TPS7A9401s from the frozen netlist: each NR/SS resistor's value and part (thin film when its MPN is
    Yageo's RT0402BRD/RT0603BRD), its output shunt, and where SNS (pin 8) goes."""
    t = open(rel(FROZEN_RC3)).read()
    comp = {}
    for m in re.finditer(r'\(comp\s+\(ref "([^"]+)"\)\s+\(value "([^"]+)"\).*?\(name "MPN"\) "([^"]*)"', t, re.S):
        comp[m.group(1)] = (m.group(2), m.group(3))
    nets = {}
    for m in re.finditer(r'\(net\s+\(code "\d+"\)\s+\(name "([^"]+)"\)(.*?)\n\t\t\)', t, re.S):
        nets[m.group(1).split("/")[-1]] = re.findall(r'\(ref "([^"]+)"\)\s+\(pin "([^"]+)"\)', m.group(2))

    def val(v):
        v = v.replace("Ω", "")
        return float(v[:-1]) * 1e3 if v.endswith("k") else float(v)
    out = {}
    for ref, rail, vin, shunt in (("U404", "+3V3_PLL", "+5V", "R494"), ("U405", "+3V3_RF", "+5V", "R495"),
                                  ("U406", "+2V5_CML", "+3V3", "R496")):
        rs = [r for r, pin in nets["%s-NR{slash}SS)" % ("Net-(" + ref)] if r.startswith("R")]
        assert len(rs) == 1, (ref, rs)
        rv, mpn = comp[rs[0]]
        sns = [n for n, nodes in nets.items() if (ref, "8") in nodes][0]
        remote = not sns.startswith("ISNS")                  # local sense: SNS on OUT's net, ahead of the shunt
        thin = mpn.startswith(("RT0402BRD", "RT0603BRD"))
        out[rail] = dict(ldo=ref, vin_rail=vin, r_set=val(rv), shunt_ref=shunt, res=RES_THIN if thin else RES,
                         r_shunt=0.0 if remote else val(comp[shunt][0]), sense=("remote, SNS on %s" % sns) if remote else "local",
                         nrss=rs[0], where="%s: %s %s (%s), SNS on %s" % (FROZEN_RC3, rs[0], rv, mpn, sns))
    return out, None


def read_nrss_refs():
    """The NR/SS resistors' references from the current netlist (hardware/checks/netlist.net), if it is there."""
    p = rel("hardware/checks/netlist.net")
    refs = {}
    try:
        t = open(p).read()
    except OSError:
        return refs
    for m in re.finditer(r'\(name "Net-\((U\d+)-NR\{slash\}SS\)"\)(.*?)\n\t\t\)', t, re.S):
        rs = [r for r in re.findall(r'\(ref "(R\d+)"\)', m.group(2))]
        if rs:
            refs[m.group(1)] = rs[0]
    return refs


def read_eye_margin():
    try:
        return json.load(open(rel("build/budget.json")))["eye"]["margin_each_side_ps"]
    except (OSError, KeyError, ValueError):
        return 43.0


# ---------------------------------------------------------------------------------------------------------------
# 1. the regulator: data-sheet numbers (datasheets/tps7a94.pdf, TI SBVS336C)
# ---------------------------------------------------------------------------------------------------------------
TPS = dict(
    i_nrss=150e-6, i_tol=0.01,
    i_src=("6.5 Electrical Characteristics p.6: INR/SS 150 uA typ; -1 % / +1 % for 1.7 V <= VIN <= 5.5 V, "
           "1.2 V <= VOUT <= 5.1 V, 1 mA <= IOUT <= 1 A, over TJ -40..125 C (line, load and temperature)"),
    vos=2e-3,
    vos_src="6.5 p.6: VOS = VNR/SS - VOUT -2 / +-0.1 / +2 mV for 1.2 V <= VOUT <= 5.1 V, 1 mA <= IOUT <= 1 A",
    eq_src="7.3.1 p.28 (Figure 7-1) and 8.1.10 eq. 6 p.41: VOUT = INR/SS x RNR/SS (error amplifier at unity gain)",
    table83="8.1.10 Table 8-3 p.41 recommends 22.1 k (3.315 V) for 3.3 V and 16.5 k (2.475 V) for 2.5 V with 1 % parts",
    thin_film_note=("8.1.10 Note p.41: 'Because the set resistor is also placed on the NR/SS pin, consider using a "
                    "thin-film resistor and provide enough resistor temperature drift to ensure the targeted accuracy.'"),
    vdo_max=0.240, vdo_src="6.5 p.6: VDO 240 mV max at IOUT = 1 A, VIN >= 2.0 V (VOUT = 99 % of nominal)",
    ignd=15e-3, ignd_src="6.5 p.6: IGND 15 mA typ (VIN 5.7 V, IOUT 0.1 mA)",
    theta_ja=46.1, theta_src="p.1 Features: 'JEDEC RthetaJA: 46.1 C/W' (a high estimate on a board with planes)",
    vin_acc_max=5.5,
)
# Figure 6-45 p.15: INR/SS population, deviation from 150 uA; an Excel histogram (bars labelled by their upper edge;
# the first bar is '<= -100 nA').  VIN 5.7 V, IOUT 1 mA, 25 C.
FIG645_UPPER_NA = np.array([-100, -80, -60, -40, -20, 0, 20, 40, 60, 80], float)
FIG645_COUNT = np.array([4, 14, 481, 905, 1029, 795, 121, 4, 2, 0], float)
# Figure 6-46 p.15: VOS population at VOUT 5.1 V: almost all between 75 and 175 uV (peak 100-125 uV)
FIG646_VOS = dict(mean=0.11e-3, sd=0.035e-3)
# Figure 6-51 p.16: INR/SS vs VNR/SS and temperature, read at VNR/SS 2.5-3.3 V (uA)
FIG651 = np.array([(-55, 150.13), (-40, 150.13), (0, 150.11), (25, 150.06), (85, 149.78), (125, 149.34), (150, 148.88)])
# Figure 6-52 p.16: VOS vs VNR/SS and temperature, read at VNR/SS 2.5-3.3 V (mV)
FIG652 = np.array([(-55, 0.015), (-40, 0.033), (0, 0.068), (25, 0.090), (85, 0.152), (125, 0.188), (150, 0.232)])

RES = dict(tol=0.01, tcr=100e-6,
           src=("0402WGF (UniOhm thick film; gen/parts.py RES '22k' 0402WGF2202TCE, '16.9k' 0402WGF1692TCE): 1 %; "
                "TCR +-100 ppm/C assumed for thick film (build/part_tempco.json 'thick_film' gives the same bound)"))

# the set resistors fitted since rev B (+3V3_PLL, +3V3_RF: "22k TF") and RC2 (+2V5_CML: "17.2k TF"): each rail takes
# this model when gen/sch_control.py's ldo() call names an "R ... TF" part, and RES above otherwise
RES_THIN = dict(tol=0.001, tcr=25e-6,
                src=("RT0402BRD (Yageo thin film; gen/parts.py RES '22k TF' RT0402BRD0722KL, '17.2k TF' RT0402BRD0717K2L): "
                     "0.1 %, TCR +-25 ppm/C (its data sheet's limit)"))

# what feeds each regulator (SYZYGY v1.1.1 table: 5 V +-10 %, 3.3 V +-5 %); the PTC's and ferrite's resistances are
# not in the project's data: 0.15 ohm each assumed
def make_src():
    i = read_supply_a()
    if BOARD == "ecp5":
        # the ECP5's own supplies: +5V from an LM76005 (VFB 0.987 / 1.006 / 1.017 V, lm76005.txt 7.5) with a 1 %
        # divider (assumed), through the TPS2121 mux (56 mohm on, tps2121 7.5); +3V3 from an LM61460 (VFB_acc +-1 %,
        # lm61460.txt 7.5) with a 1 % divider (assumed); no PTC or ferrite in either path
        return {"+5V": dict(v_min=round(5.0 * 0.987 / 1.006 * 0.99, 3), v_max=round(5.0 * 1.017 / 1.006 * 1.01, 3),
                            i=i["+5V"], r_series=0.056,
                            src="LM76005 5.0 V (VFB -1.9 / +1.1 %%, a 1 %% divider assumed) through the TPS2121 mux, 56 mohm; "
                                "%.2f A typical (build/power_budget.json)" % i["+5V"]),
                "+3V3": dict(v_min=round(3.3 * 0.99 * 0.99, 3), v_max=round(3.3 * 1.01 * 1.01, 3), i=i["+3V3"], r_series=0.0,
                             src="LM61460 3.3 V (VFB +-1 %%, a 1 %% divider assumed); %.2f A typical (build/power_budget.json)"
                                 % i["+3V3"])}
    if BOARD == "rc3":       # U404/U405 on +5V_SZG ahead of F401 and R497; +3V3's FB401 and R498 carry no heater current
        return {"+5V": dict(v_min=4.5, v_max=5.5, i=i["+5V"], r_series=0.0,
                            src="SYZYGY spec 5 V +-10 %%; RC3's U404 and U405 on +5V_SZG, ahead of F401 and R497 (DECISIONS A11): "
                                "J1's copper only; %.2f A at the pin (budget.json)" % i["+5V"]),
                "+3V3": dict(v_min=3.135, v_max=3.465, i=i["+3V3_no_heat"], r_series=0.05 + 0.15,
                             src="SYZYGY spec 3.3 V +-5 %%; R498 50 mohm + ferrite (BLM18KG601SN1D, 0.15 ohm assumed) carrying "
                                 "%.2f A, the 3.3 V draw less heater group 1's own branch (%.2f A at the pin; budget.json)"
                                 % (i["+3V3_no_heat"], i["+3V3"]))}
    return {"+5V": dict(v_min=4.5, v_max=5.5, i=i["+5V"], r_series=0.02 + 0.15,
                        src="SYZYGY spec 5 V +-10 %%; R497 20 mohm + PTC (ASMD1206-200: 15-80 mohm; 0.15 ohm assumed); %.2f A (budget.json)" % i["+5V"]),
            "+3V3": dict(v_min=3.135, v_max=3.465, i=i["+3V3"], r_series=0.05 + 0.15,
                         src="SYZYGY spec 3.3 V +-5 %%; R498 50 mohm + ferrite (BLM18KG601SN1D, 0.15 ohm assumed); %.2f A (budget.json)" % i["+3V3"])}


SRC = {}                         # main() fills it for the board

# the CML rail's flip-flop termination bias: 49.9 ohm up from +2V5_CML, 150 ohm down (gen/sch_signal.py channel()),
# one per flip-flop; not in budget.py's list
VT_DIV = (49.9, 150.0)

# ---------------------------------------------------------------------------------------------------------------
# 2. the loads' supply ranges (data sheets)
# ---------------------------------------------------------------------------------------------------------------
LOAD_LIMITS = {
    "+2V5_CML": [
        ("NB7V52M U201/U301", 1.71, 2.625, "nb7v52m.pdf Tables 4 and 5 (p.4-5): 'VCC = 1.71 V to 2.625 V' (a 1.8 V / 2.5 V part: "
                                          "not specified at 3.3 V; abs max 3.0 V, Table 3 p.3)"),
        ("ADCLK944 U103", 2.375, 3.63, "adclk944.pdf Table 3 p.4: VCC - VEE 2.375-3.63 V (2.5 V - 5 % to 3.3 V + 10 %)"),
        ("SN74LVC1G08 U202/U302", 1.65, 5.5, "sn74lvc1g08.pdf 5.3 Recommended Operating Conditions: VCC 1.65-5.5 V"),
    ],
    "+3V3_PLL": [
        ("LMX2572 U102", 3.0, 3.5, "lmx2572.pdf 6.5 Electrical Characteristics p.7: VCC 3.0 / 3.3 / 3.5 V (abs max 3.6 V)"),
    ],
    "+3V3_RF": [
        ("LTC6957-2 U101", 3.15, 3.45, "ltc6957 (6957fb) Electrical Characteristics LTC6957-2 p.6: V+ 3.15-3.45 V"),
        ("LMK1D1204 U104", 3.135, 3.465, "lmk1d1204.pdf 6.3 Recommended Operating Conditions p.8: 3.3 V supply 3.135-3.465 V"),
        # (2026-12-09) rev B's detectors are ADL5904s; this row named rev A's LTC5582 (3.1-3.5 V) until then
        ("ADL5904 U106/U107/U203/U303", 3.15, 3.45, "adl5904 Specifications, Power Supply Interface: VPOS 3.15 / 3.3 / 3.45 V"),
        ("PE43711 U204/U304", 2.3, 5.5, "pe43711.pdf Table 2 p.3: VDD 2.3-5.5 V"),
    ],
}
# RC3: no squarer on +3V3_RF; the converters and the tap switches added (the frozen netlist rc3_9m)
LOAD_LIMITS_ECP5 = {
    "+2V5_CML": [LOAD_LIMITS["+2V5_CML"][0], LOAD_LIMITS["+2V5_CML"][1]],
    "+3V3_PLL": LOAD_LIMITS["+3V3_PLL"],
    "+3V3_RF": [
        ("LMK1D1204 U104", 3.135, 3.465, "lmk1d1204.pdf 6.3 Recommended Operating Conditions p.8: 3.3 V supply 3.135-3.465 V"),
        ("ADL5904 U203/U303/U1404/U1405", 3.15, 3.45, "adl5904 Rev. B p.7, Power Supply Interface: VPOS 3.15 / 3.3 / 3.45 V"),
        ("PE43711 U204/U304", 2.3, 5.5, "pe43711.pdf Table 2 p.3: VDD 2.3-5.5 V"),
        ("ADS112C04 U412/U413", 2.3, 5.5, "ads112c04 Recommended Operating Conditions: AVDD and DVDD 2.3-5.5 V"),
        ("HD3SS3212 U712/U812", 2.7, 3.6, "hd3ss3212 Recommended Operating Conditions: VCC 2.7-3.6 V")]}
LOAD_LIMITS_RC3 = dict(LOAD_LIMITS, **{"+3V3_RF": [
    ("LMK1D1204 U104", 3.135, 3.465, "lmk1d1204.pdf 6.3 Recommended Operating Conditions p.8: 3.3 V supply 3.135-3.465 V"),
    ("ADL5904 U106/U107/U203/U303", 3.15, 3.45, "adl5904 Specifications, Power Supply Interface: VPOS 3.15 / 3.3 / 3.45 V"),
    ("PE43711 U204/U304", 2.3, 5.5, "pe43711.pdf Table 2 p.3: VDD 2.3-5.5 V"),
    ("ADS112C04 U416/U417", 2.3, 5.5, "ads112c04 Recommended Operating Conditions: AVDD to AVSS and DVDD to DGND 2.3-5.5 V"),
    ("HD3SS3212 U712/U812", 2.7, 3.6, "hd3ss3212 Recommended Operating Conditions: VCC 2.7-3.6 V"),
]})

# ---------------------------------------------------------------------------------------------------------------
# 3. sensitivities at the jack (data sheets).  ps_per_v: propagation delay per volt of the part's supply;
#    rel_per_v: fractional amplitude change per volt; *_per_c: per degree of the part's own temperature.
# ---------------------------------------------------------------------------------------------------------------
# NB7V52M table 4 p.4, VOH and VOL at VCC = 2.5 V and 1.8 V (typ): swing VOH - VOL = 490 mV and 440 mV
NB_SWING = dict(v1=1.8, s1=440.0, v2=2.5, s2=490.0)            # mV, typ; the min (320/370) and max (600/650) columns
NB_SLOPE = (NB_SWING["s2"] - NB_SWING["s1"]) / (NB_SWING["v2"] - NB_SWING["v1"])  # give the same 50 mV / 0.7 V


def nb_swing(v):
    return NB_SWING["s2"] + NB_SLOPE * (v - NB_SWING["v2"])


NB_TPD = dict(typ=200.0, max=350.0, vcc=(1.71, 2.625), t=(-40.0, 85.0))   # table 5 p.5, ps, no min
NB_TPD_BOUND_PS_PER_V = (NB_TPD["max"] - NB_TPD["typ"]) / (NB_TPD["vcc"][1] - NB_TPD["vcc"][0])
NB_TPD_BOUND_PS_PER_C = (NB_TPD["max"] - NB_TPD["typ"]) / (NB_TPD["t"][1] - NB_TPD["t"][0])
NB_SWING_T_BOUND_DB_PER_C = 20 * math.log10(650.0 / 370.0) / (NB_TPD["t"][1] - NB_TPD["t"][0])

ADCLK = dict(psr_ps_per_v=-3.0, fig5_ps_per_v=-5.5, tc_ps_per_c=0.075, swing_v_per_v=0.0932,
             swing_ref_v=(2.375, 1.404), swing_mv_per_c=-0.21, tpd_vs_vid_ps_per_v=3.5)
LTC6957 = dict(ps_per_v_typ=5.0, ps_per_v_max=60.0, tc_hh=1.8, tc_hl=0.7)
LMK = dict(tpd=(300.0, 575.0), vdd_span=(3.135, 3.465), t=(-40.0, 105.0), vod_mv_per_c=-0.138, vod_mv_per_v=1.3, vod=350.0)
PGA = dict(db_per_v=(16.2 - 15.8) / (5.0 - 3.0))


def tn(rng, n, sd, lim):
    """Normal(0, sd) truncated at +-lim (resampled)."""
    x = rng.normal(0.0, sd, n)
    bad = np.abs(x) > lim
    while bad.any():
        x[bad] = rng.normal(0.0, sd, bad.sum())
        bad = np.abs(x) > lim
    return x


def stats(x, scale=1.0, nd=4):
    x = np.asarray(x) * scale
    return dict(mean=round(float(x.mean()), nd), sd=round(float(x.std()), nd),
                p0_1=round(float(np.percentile(x, 0.1)), nd), p99_9=round(float(np.percentile(x, 99.9)), nd),
                min=round(float(x.min()), nd), max=round(float(x.max()), nd))


def deg(ps, f):
    return 360.0 * f * ps * 1e-12


def fig645_stats():
    centres = np.append(FIG645_UPPER_NA[0] - 10.0, FIG645_UPPER_NA[1:] - 10.0)
    w = FIG645_COUNT / FIG645_COUNT.sum()
    mu = float((w * centres).sum())
    sd = float(math.sqrt((w * (centres - mu) ** 2).sum()))
    return mu * 1e-9, sd * 1e-9, int(FIG645_COUNT.sum())


def g_inrss(tj):
    return np.interp(tj, FIG651[:, 0], FIG651[:, 1]) * 1e-6


def h_vos(tj):
    return np.interp(tj, FIG652[:, 0], FIG652[:, 1]) * 1e-3


# ---------------------------------------------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=20000)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--board", choices=("ecp5", "rc3", "rc21"), default=DEFAULT_BOARD)
    ap.add_argument("--json", default=None, help="default build/power_paths.json (rc3), build/power_paths_rc21.json (rc21)")
    a = ap.parse_args()
    global BOARD, SRC, LOAD_LIMITS
    BOARD = a.board
    SRC = make_src()
    if BOARD == "rc3":
        LOAD_LIMITS = LOAD_LIMITS_RC3
    elif BOARD == "ecp5":
        LOAD_LIMITS = LOAD_LIMITS_ECP5
    a.json = a.json or rel("build/power_paths_rc21.json" if BOARD == "rc21" else "build/power_paths.json")
    rng = np.random.default_rng(a.seed)
    N = a.n

    ldos, shunt_claim = (read_ldos_ecp5() if BOARD == "ecp5" else read_ldos_rc3() if BOARD == "rc3" else read_ldos())
    loads = read_loads()
    nrss_refs = ({d["ldo"]: d["nrss"] for d in ldos.values()} if BOARD in ("rc3", "ecp5") else read_nrss_refs())
    eye_margin = read_eye_margin()
    assert set(ldos) == {"+3V3_PLL", "+3V3_RF", "+2V5_CML"}, ldos
    mu_i, sd_i, n_hist = fig645_stats()

    # ---- rails: nominal, currents, self-heating ------------------------------------------------------------------
    rails = {}
    for name, d in ldos.items():
        cur = [l for l in loads if l["rail"] == name]
        i_nom = sum(l["ma"] for l in cur) / 1e3
        extra = []
        v_set = TPS["i_nrss"] * d["r_set"]
        if name == "+2V5_CML" and not any("VT bias" in l["name"] for l in cur):   # rev A's budget left them out
            i_vt = 2 * v_set / sum(VT_DIV)
            i_nom += i_vt
            extra.append(dict(name="flip-flop VT bias dividers (49.9 + 150 ohm) x2", ma=round(1e3 * i_vt, 1),
                              where="gen/sch_signal.py channel(): up('R 49.9') / down('R 150') at the VT node"))
        src = SRC[d["vin_rail"]]
        vin_nom = (5.0 if d["vin_rail"] == "+5V" else 3.3) - src["i"] * src["r_series"]
        p_diss = (vin_nom - v_set) * i_nom + vin_nom * TPS["ignd"]
        rails[name] = dict(d, i_nom=i_nom, loads_budget=cur, loads_extra=extra, v_set=v_set,
                           v_load_nom=v_set - i_nom * d["r_shunt"], p_diss=p_diss,
                           self_heat=p_diss * TPS["theta_ja"], nrss_ref=nrss_refs.get(d["ldo"]))

    # ---- Monte Carlo, board to board, and lab to flight ----------------------------------------------------------
    mc = {}
    for name, r in rails.items():
        rr = r["res"]                                  # this rail's set resistor: thin or thick film
        R = r["r_set"] * (1 + tn(rng, N, rr["tol"] / 3, rr["tol"]))
        I_spec = TPS["i_nrss"] * (1 + tn(rng, N, TPS["i_tol"] / 3, TPS["i_tol"]))
        vos_spec = tn(rng, N, TPS["vos"] / 3, TPS["vos"])
        I_typ = TPS["i_nrss"] + rng.normal(mu_i, sd_i, N)
        vos_typ = rng.normal(FIG646_VOS["mean"], FIG646_VOS["sd"], N)
        iload = r["i_nom"] * rng.uniform(0.8, 1.2, N)
        rsh = r["r_shunt"] * (1 + rng.uniform(-0.01, 0.01, N))
        tcr = rng.uniform(-rr["tcr"], rr["tcr"], N)
        tj_lab = T_LAB + r["self_heat"]
        out = {}
        for case, I, vos in (("spec", I_spec, vos_spec), ("typ", I_typ, vos_typ)):
            v_sns = I * R - vos
            v_load = v_sns - iload * rsh

            def v_at(T, I=I, vos=vos):
                tj = T + r["self_heat"]
                i_t = I * g_inrss(tj) / g_inrss(tj_lab)
                r_t = R * (1 + tcr * (T - T_LAB))
                vos_t = vos + h_vos(tj) - h_vos(tj_lab)
                return i_t * r_t - vos_t - iload * rsh
            v25 = v_at(T_LAB)
            dv = {T: v_at(T) - v25 for T in T_FLIGHT}
            out[case] = dict(v_sns=v_sns, v_load=v_load, dv=dv)
        out["tcr"] = tcr
        mc[name] = out

        # drift per degree (ambient at the regulator): the typical curves alone, and with the resistor's +-100 ppm/C
        def v_typ(T, tc):
            tj = T + r["self_heat"]
            return TPS["i_nrss"] * g_inrss(tj) / g_inrss(tj_lab) * r["r_set"] * (1 + tc * (T - T_LAB)) - (h_vos(tj) - h_vos(tj_lab))
        drift = {}
        for lbl, (t0, t1) in (("lab_to_hot_25_40C", (25.0, 40.0)), ("cold_to_lab_-10_25C", (-10.0, 25.0))):
            row = {}
            ppm = "%.0fppm" % (1e6 * rr["tcr"])
            for tlbl, tc in (("tcr_0", 0.0), ("tcr_+" + ppm, rr["tcr"]), ("tcr_-" + ppm, -rr["tcr"])):
                s = (v_typ(t1, tc) - v_typ(t0, tc)) / (t1 - t0)
                row[tlbl] = dict(mv_per_c=round(1e3 * float(s), 4), ppm_per_c=round(1e6 * float(s) / r["v_set"], 1))
            drift[lbl] = row
        r["drift_per_c"] = drift

        # corners: every tolerance at its limit; flight adds the resistor's TCR over -10..+40 C (the INR/SS and VOS
        # limits already cover temperature)
        corners = {}
        for lbl, dt in (("board_to_board_25C", 0.0), ("with_flight_-10_40C", 35.0)):
            vmin = (TPS["i_nrss"] * (1 - TPS["i_tol"]) * r["r_set"] * (1 - rr["tol"]) * (1 - rr["tcr"] * dt)
                    - TPS["vos"] - 1.2 * r["i_nom"] * r["r_shunt"] * 1.01)
            vmax = (TPS["i_nrss"] * (1 + TPS["i_tol"]) * r["r_set"] * (1 + rr["tol"]) * (1 + rr["tcr"] * dt)
                    + TPS["vos"] - 0.8 * r["i_nom"] * r["r_shunt"] * 0.99)
            corners[lbl] = dict(v_load_min=round(vmin, 4), v_load_max=round(vmax, 4))
        r["corners"] = corners
        r["v_sns_max_flight"] = corners["with_flight_-10_40C"]["v_load_max"] + 0.8 * r["i_nom"] * r["r_shunt"] * 0.99

        # load ranges: pass/fail at the flight corners and at the MC's 0.1 / 99.9 %
        vmin_c, vmax_c = corners["with_flight_-10_40C"]["v_load_min"], corners["with_flight_-10_40C"]["v_load_max"]
        vl = out["spec"]["v_load"]
        p_lo, p_hi = np.percentile(vl, 0.1), np.percentile(vl, 99.9)
        checks = []
        for part, lo, hi, src in LOAD_LIMITS[name]:
            checks.append(dict(load=part, v_min=lo, v_max=hi, source=src,
                               margin_low_mv_corner=round(1e3 * (vmin_c - lo), 1),
                               margin_high_mv_corner=round(1e3 * (hi - vmax_c), 1),
                               margin_low_mv_mc=round(1e3 * (p_lo - lo), 1), margin_high_mv_mc=round(1e3 * (hi - p_hi), 1),
                               ok=bool(vmin_c >= lo and vmax_c <= hi)))
        r["load_checks"] = checks
        # headroom: the lowest input against the highest set point and the data sheet's dropout
        s = SRC[r["vin_rail"]]
        vin_min = s["v_min"] - s["i"] * s["r_series"]
        r["headroom"] = dict(vin_min=round(vin_min, 3), v_sns_max=round(r["v_sns_max_flight"], 4),
                             headroom_v=round(vin_min - r["v_sns_max_flight"], 3), vdo_max=TPS["vdo_max"],
                             ok=bool(vin_min - r["v_sns_max_flight"] >= TPS["vdo_max"]), source=s["src"] + "; " + TPS["vdo_src"],
                             vin_max=s["v_max"], vin_within_inrss_spec=bool(s["v_max"] <= TPS["vin_acc_max"] + 1e-9))

    # ---- the per-part sensitivities -------------------------------------------------------------------------------
    vc = rails["+2V5_CML"]["v_load_nom"]
    vr = rails["+3V3_RF"]["v_load_nom"]
    pct_c, pct_r = 0.01 * vc, 0.01 * vr
    drift_typ_c = rails["+2V5_CML"]["drift_per_c"]["lab_to_hot_25_40C"]["tcr_0"]["mv_per_c"] * 1e-3
    drift_typ_r = rails["+3V3_RF"]["drift_per_c"]["lab_to_hot_25_40C"]["tcr_0"]["mv_per_c"] * 1e-3
    drift_wc_c = max(abs(v["mv_per_c"]) for k in rails["+2V5_CML"]["drift_per_c"].values() for v in k.values()) * 1e-3
    drift_wc_r = max(abs(v["mv_per_c"]) for k in rails["+3V3_RF"]["drift_per_c"].values() for v in k.values()) * 1e-3

    def phase_row(ps):
        return {"%g_MHz" % (f / 1e6): round(deg(ps, f), 5) for f in FREQS}

    nb_db_per_pct = 20 * math.log10(nb_swing(vc + pct_c) / nb_swing(vc))
    sens = [
        dict(part="NB7V52M U201/U301", rail="+2V5_CML", quantity="output swing (VOUTPP) vs VCC", kind="derived (typ)",
             value="%.1f mV/V on %.0f mV (%.3f /V)" % (NB_SLOPE, nb_swing(vc), NB_SLOPE / nb_swing(vc)),
             reaches_jack=True, jack_db_per_pct_rail=round(nb_db_per_pct, 5),
             jack_db_per_c_ambient_via_rail=dict(typ=round(nb_db_per_pct * drift_typ_c / pct_c, 6),
                                                 worst=round(nb_db_per_pct * drift_wc_c / pct_c, 6)),
             source=("nb7v52m.pdf Table 4 p.4: VOH VCC-10 mV typ and VOL VCC-500 mV (VCC 2.5 V) / VCC-450 mV (VCC 1.8 V) "
                     "typ, i.e. 490 and 440 mV swing (50 ohm to VCC); the min (370/320) and max (650/600) columns move "
                     "by the same 50 mV.  Chord between the two specified VCCs: typical, not guaranteed.  Here the "
                     "outputs feed chokes, so the swing follows the same output current")),
        dict(part="NB7V52M U201/U301", rail="(chip temperature)", quantity="output swing vs temperature", kind="bound",
             value="no coefficient; min/max over -40..85 C (and process) 370-650 mV at 2.5 V: <= %.3f dB/C linearised" % NB_SWING_T_BOUND_DB_PER_C,
             reaches_jack=True, jack_db_per_c_chip_bound=round(NB_SWING_T_BOUND_DB_PER_C, 4),
             jack_db_zone_hold_bound=round(NB_SWING_T_BOUND_DB_PER_C * ZONE_HOLD_C, 4),
             source="not given; bound from Table 4 p.4 VOH/VOL min/max (and Table 5 p.5 VOUTPP 300 min / 400 typ, no max)"),
        dict(part="NB7V52M U201/U301", rail="+2V5_CML", quantity="clock-to-Q delay tPD vs VCC", kind="bound",
             value="no coefficient; tPD 200 typ / 350 max ps over VCC 1.71-2.625 V and -40..85 C, no min: (max-typ)/VCC span "
                   "= %.0f ps/V" % NB_TPD_BOUND_PS_PER_V,
             reaches_jack=True, ps_per_pct_rail_bound=round(NB_TPD_BOUND_PS_PER_V * pct_c, 3),
             deg_per_pct_rail_bound=phase_row(NB_TPD_BOUND_PS_PER_V * pct_c),
             deg_per_c_ambient_via_rail_bound=phase_row(NB_TPD_BOUND_PS_PER_V * drift_wc_c),
             source="not given; bound from nb7v52m.pdf Table 5 p.5 (tPLH/tPHL CLK to Q, @1 GHz): typ 200, max 350 ps"),
        dict(part="NB7V52M U201/U301", rail="(chip temperature)", quantity="clock-to-Q delay vs temperature", kind="bound",
             value="no coefficient; (max-typ)/(-40..85 C) = %.2f ps/C" % NB_TPD_BOUND_PS_PER_C,
             reaches_jack=True, ps_per_c_chip_bound=round(NB_TPD_BOUND_PS_PER_C, 3),
             deg_per_c_chip_bound=phase_row(NB_TPD_BOUND_PS_PER_C),
             deg_zone_hold_bound=phase_row(NB_TPD_BOUND_PS_PER_C * ZONE_HOLD_C),
             source="not given; bound from Table 5 p.5"),
        dict(part="NB7V52M U201/U301", rail="+2V5_CML (via the ADCLK944's swing)", quantity="clock-to-Q delay vs clock input swing",
             kind="not given, no bound",
             value=("tPD is specified only with a 400 mV VINPP clock (Table 5 note 10); the ADCLK944's swing moves "
                    "%.2f mV (diff) per %% of +2V5_CML (%.3f dB at the flip-flop's clock input)"
                    % (1e3 * ADCLK["swing_v_per_v"] * pct_c,
                       20 * math.log10(1 + ADCLK["swing_v_per_v"] * pct_c / (ADCLK["swing_ref_v"][1] + ADCLK["swing_v_per_v"] * (vc - ADCLK["swing_ref_v"][0]))))),
             reaches_jack=True, source="nb7v52m.pdf Table 5 p.5 note 10; no figure of tPD against VINPP"),
        dict(part="ADCLK944 U103", rail="+2V5_CML", quantity="propagation delay vs VCC", kind="data sheet (typ)",
             value="%.0f ps/V (Table 3); figure 5 (2.5 V against 3.3 V curves) implies about %.1f ps/V" % (ADCLK["psr_ps_per_v"], ADCLK["fig5_ps_per_v"]),
             reaches_jack=True, ps_per_pct_rail=round(ADCLK["psr_ps_per_v"] * pct_c, 4),
             deg_per_pct_rail=phase_row(ADCLK["psr_ps_per_v"] * pct_c),
             deg_per_pct_rail_fig5=phase_row(ADCLK["fig5_ps_per_v"] * pct_c),
             deg_per_c_ambient_via_rail=phase_row(ADCLK["psr_ps_per_v"] * drift_typ_c),
             source="adclk944.pdf Table 3 p.4 'Power Supply Rejection PSRVCC -3 ps/V (change in tPD per change in VCC)'; Figure 5 p.7"),
        dict(part="ADCLK944 U103", rail="(chip temperature)", quantity="propagation delay vs temperature", kind="data sheet (typ)",
             value="75 fs/C", reaches_jack=True, ps_per_c_chip=ADCLK["tc_ps_per_c"],
             deg_per_c_chip=phase_row(ADCLK["tc_ps_per_c"]), deg_zone_hold=phase_row(ADCLK["tc_ps_per_c"] * ZONE_HOLD_C),
             source="adclk944.pdf Table 2 p.3: tPD 70/100/130 ps, 'Temperature Coefficient 75 fs/C'"),
        dict(part="ADCLK944 U103", rail="+2V5_CML", quantity="output swing vs VCC", kind="data sheet (typ figure)",
             value=("%.4f V/V differential (figure 7, 25 C: 1.404 V at 2.375 V to 1.521 V at 3.63 V); table 3 gives 28 dB "
                    "output-swing supply rejection (0.040 V/V)" % ADCLK["swing_v_per_v"]),
             reaches_jack=False,
             note=("drives the flip-flop's clock input only: the flip-flop regenerates, so no level reaches the jack; "
                   "it reaches the jack's phase only through the NB7V52M's tPD against clock swing (not given)"),
             source="adclk944.pdf Table 3 p.4 (28 dB); Figure 7 p.7"),
        dict(part="ADCLK944 U103", rail="(chip temperature)", quantity="output swing vs temperature", kind="data sheet (typ figure)",
             value="%.2f mV/C (figure 7, 25 to 85 C at 2.4 V: 1.404 to 1.391 V)" % ADCLK["swing_mv_per_c"],
             reaches_jack=False, source="adclk944.pdf Figure 7 p.7"),
        dict(part="ADCLK944 U103", rail="+3V3_PLL (via the LMX2572's RFoutA swing)", quantity="propagation delay vs input swing",
             kind="data sheet (typ figure); chain not closed",
             value=("about +%.1f ps/V of input swing at 2.5 V (figure 5, 0.5-0.9 V); the LMX2572's output power against "
                    "VCC is not given, so the +3V3_PLL -> RFoutA -> ADCLK944 path cannot be quantified" % ADCLK["tpd_vs_vid_ps_per_v"]),
             reaches_jack=True, source="adclk944.pdf Figure 5 p.7; lmx2572.pdf 6.5 p.8 gives POUT only at 3.3 V"),
        dict(part="LTC6957-2 U101 (REF IN squarer)", rail="+3V3_RF", quantity="propagation delay vs V+", kind="data sheet (typ / max)",
             value=("5 ps/V typ, 60 ps/V max (specified for FILTB = FILTA = L only; the pod's 10 MHz default is FILTA = FILTB = H, "
                    "for which no supply coefficient is given)"),
             reaches_jack=True,
             note="a delay in the PLL's reference path reappears as the same delay at the 3.75 GHz clock, so at the jack",
             ps_per_pct_rail=dict(typ=round(LTC6957["ps_per_v_typ"] * pct_r, 4), max=round(LTC6957["ps_per_v_max"] * pct_r, 4)),
             deg_per_pct_rail_typ=phase_row(LTC6957["ps_per_v_typ"] * pct_r),
             deg_per_pct_rail_max=phase_row(LTC6957["ps_per_v_max"] * pct_r),
             deg_per_c_ambient_via_rail_max=phase_row(LTC6957["ps_per_v_max"] * drift_wc_r),
             source="ltc6957 (6957fb) Electrical Characteristics LTC6957-2 p.6: dtPD/dV 5 typ, 60 max ps/V (FILTB = L, FILTA = L)"),
        dict(part="LTC6957-2 U101 (REF IN squarer)", rail="(chip temperature)", quantity="propagation delay vs temperature",
             kind="data sheet (typ)",
             value="1.8 ps/C (FILTA = FILTB = H, the 10 MHz default); 0.7 ps/C (FILTB = H, FILTA = L, 100 MHz and up)",
             reaches_jack=True, ps_per_c_chip=LTC6957["tc_hh"], deg_per_c_chip=phase_row(LTC6957["tc_hh"]),
             deg_zone_hold=phase_row(LTC6957["tc_hh"] * ZONE_HOLD_C),
             source="ltc6957 (6957fb) LTC6957-2 p.6: dtPD/dT 0.5 / 0.6 / 0.7 / 1.8 ps/C by FILTB, FILTA"),
        dict(part="LMX2572 U102", rail="+3V3_PLL", quantity="RFoutA phase and power vs VCC", kind="not given, no bound",
             value="no supply coefficient, no reference-to-output delay limits (POUT only at 3.3 V typ)",
             reaches_jack=True, source="lmx2572.pdf 6.5 p.7-8"),
        dict(part="LMK1D1204 U104 (GTP REFCLK buffer)", rail="+3V3_RF", quantity="VOD vs VDD", kind="data sheet (typ figure)",
             value=("< %.1f mV/V: figure 6-2 (LMK1D1208, 'applicable to LMK1D1204'), 100 MHz: the 1.8, 2.5 and 3.3 V traces "
                    "agree within about 2 mV at each temperature; |VOD| 250/350/450 mV over VDD +-5 %% and -40..105 C" % LMK["vod_mv_per_v"]),
             reaches_jack=False, note="feeds the GTP's reference input only: no path to the jack's level",
             source="lmk1d1204.pdf Figure 6-2 p.13; 6.5 p.10 |VOD|"),
        dict(part="LMK1D1204 U104 (GTP REFCLK buffer)", rail="(chip temperature)", quantity="VOD vs temperature", kind="data sheet (typ figure)",
             value="about %.2f mV/C at 100 MHz (figure 6-2: ~360 mV at -40 C, ~351 at 25 C, ~340 at 105 C)" % LMK["vod_mv_per_c"],
             reaches_jack=False, source="lmk1d1204.pdf Figure 6-2 p.13"),
        dict(part="LMK1D1204 U104 (GTP REFCLK buffer)", rail="+3V3_RF", quantity="propagation delay vs VDD and temperature", kind="bound",
             value=("no coefficient; tPD 0.3-0.575 ns over VDD 3.3 V +-5 %% and -40..105 C: 275 ps; linearised over the VDD span "
                    "%.0f ps/V (%.1f ps per %% of rail), over temperature %.2f ps/C"
                    % ((LMK["tpd"][1] - LMK["tpd"][0]) / (LMK["vdd_span"][1] - LMK["vdd_span"][0]),
                       (LMK["tpd"][1] - LMK["tpd"][0]) / (LMK["vdd_span"][1] - LMK["vdd_span"][0]) * pct_r,
                       (LMK["tpd"][1] - LMK["tpd"][0]) / (LMK["t"][1] - LMK["t"][0]))),
             reaches_jack=False,
             note=("moves the GTP's data against the flip-flop's clock (retimed): no phase at the jack, only eye-centring "
                   "margin (see rf_effects.eye_margin)"),
             source="not given; bound from lmk1d1204.pdf 6.5 p.10 tPD 0.3 min / 0.575 max ns"),
        dict(part="PE43711 U204/U304", rail="+3V3_RF", quantity="insertion loss, attenuation and phase vs VDD", kind="not given, no bound",
             value="RF specifications only at VDD = 3.3 V, 25 C (Table 3 p.4); no VDD dependence published",
             reaches_jack=True, source="pe43711.pdf Table 3 p.4"),
        dict(part="ADL5904 U106/U107/U203/U303", rail="+3V3_RF", quantity="detector output vs VPOS", kind="not given",
             value="specified at VPOS 3.3 V only; a monitor on a tap, not in the jack's path (matters only if firmware levels on it)",
             reaches_jack=False, source="adl5904 Specifications (VPOS = 3.3 V)"),
        dict(part="PGA-103+ U205/U305 (DNP)", rail="+3V3_RF", quantity="gain vs VD (if fitted)", kind="derived (typ)",
             value="%.2f dB/V at 1 GHz (15.8 dB at 3 V, 16.2 dB at 5 V)" % PGA["db_per_v"], reaches_jack=True,
             jack_db_per_pct_rail=round(PGA["db_per_v"] * pct_r, 5),
             source="pga-103+.pdf Electrical Specifications at 25 C, the VD = 5 V and VD = 3 V typ columns (chord)"),
    ]

    if BOARD in ("rc3", "ecp5"):       # no squarer: U101 DNP, its rows do not apply
        sens = [s for s in sens if not s["part"].startswith("LTC6957")]

    # ---- the rails' MC through the sensitivities -------------------------------------------------------------------
    K_CML_TYP = ADCLK["psr_ps_per_v"]                                     # NB7V52M excluded: not given
    K_RF_TYP = LTC6957["ps_per_v_typ"] if BOARD not in ("rc3", "ecp5") else 0.0         # RC3: nothing on +3V3_RF in the phase path
    K_CML_BOUND = NB_TPD_BOUND_PS_PER_V + abs(ADCLK["fig5_ps_per_v"])      # signs unknown: added
    K_RF_BOUND = LTC6957["ps_per_v_max"] if BOARD not in ("rc3", "ecp5") else 0.0

    def jack(dv_c, dv_r, v_c):
        db = 20 * np.log10(nb_swing(v_c) / nb_swing(vc))
        ps_typ = K_CML_TYP * dv_c + K_RF_TYP * dv_r
        ps_bnd = K_CML_BOUND * dv_c + K_RF_BOUND * dv_r
        res = dict(level_db=stats(db), phase_ps_typ=stats(ps_typ, nd=3), phase_ps_bound=stats(ps_bnd, nd=3))
        for f in FREQS:
            res["phase_deg_typ_%g_MHz" % (f / 1e6)] = stats(deg(ps_typ, f))
            res["phase_deg_bound_%g_MHz" % (f / 1e6)] = stats(deg(ps_bnd, f))
        return res

    rf = dict(model=dict(
        level="NB7V52M swing against +2V5_CML (table 4 chord); +3V3_RF/+3V3_PLL loads add nothing known to the level "
              "(PE43711: not given; PGA-103+ is DNP)",
        phase_typ=("ADCLK944 %.0f ps/V on +2V5_CML + LTC6957-2 %+.0f ps/V on +3V3_RF (data-sheet typicals); NB7V52M and LMX2572 not given, left out" % (K_CML_TYP, K_RF_TYP)
                   if BOARD not in ("rc3", "ecp5") else "ADCLK944 %.0f ps/V on +2V5_CML (data-sheet typical); RC3 has no squarer, so nothing on +3V3_RF; NB7V52M and LMX2572 not given, left out" % K_CML_TYP),
        phase_bound=("NB7V52M (max-typ)/VCC-span %.0f ps/V + ADCLK944 figure-5 %.1f ps/V on +2V5_CML, LTC6957-2 %.0f ps/V (max) on +3V3_RF; signs unknown, added" % (NB_TPD_BOUND_PS_PER_V, abs(ADCLK["fig5_ps_per_v"]), K_RF_BOUND)
                     if BOARD not in ("rc3", "ecp5") else "NB7V52M (max-typ)/VCC-span %.0f ps/V + ADCLK944 figure-5 %.1f ps/V on +2V5_CML; signs unknown, added" % (NB_TPD_BOUND_PS_PER_V, abs(ADCLK["fig5_ps_per_v"]))),
        reference="phase relative to REF IN (the GPSDO); A against B on one board is common mode except the two flip-flops' own tPD"))
    for case in ("spec", "typ"):
        mcc, mcr = mc["+2V5_CML"][case], mc["+3V3_RF"][case]
        dv_c = mcc["v_load"] - vc
        dv_r = mcr["v_load"] - vr
        rf["board_to_board_" + case] = jack(dv_c, dv_r, mcc["v_load"])
        l2f = {}
        for T in T_FLIGHT:
            d_c, d_r = mcc["dv"][T], mcr["dv"][T]
            l2f["%+g_C" % T] = jack(d_c, d_r, vc + d_c)
        rf["lab_to_flight_" + case] = l2f

    # the zone's own +-0.65 C at the chips (not a rail effect; listed for scale)
    zone = dict(
        NB7V52M_level_db_bound=round(NB_SWING_T_BOUND_DB_PER_C * ZONE_HOLD_C, 4),
        NB7V52M_tpd_ps_bound=round(NB_TPD_BOUND_PS_PER_C * ZONE_HOLD_C, 3),
        ADCLK944_tpd_ps=round(ADCLK["tc_ps_per_c"] * ZONE_HOLD_C, 4),
        LTC6957_2_tpd_ps_FILT_HH=round(LTC6957["tc_hh"] * ZONE_HOLD_C, 3) if BOARD not in ("rc3", "ecp5") else 0.0,
        deg_typ=phase_row((ADCLK["tc_ps_per_c"] + (LTC6957["tc_hh"] if BOARD not in ("rc3", "ecp5") else 0.0)) * ZONE_HOLD_C),
        deg_bound=phase_row((ADCLK["tc_ps_per_c"] + (LTC6957["tc_hh"] if BOARD not in ("rc3", "ecp5") else 0.0) + NB_TPD_BOUND_PS_PER_C) * ZONE_HOLD_C),
        note="+-0.65 C of zone at the chips themselves; the regulators are outside the zone, so the rails do not see it")
    rf["zone_hold_at_chips"] = zone

    # eye-centring margin: the LMK1D1204 (data path) against the ADCLK944 (clock path), lab to flight
    lmk_ps_per_v = (LMK["tpd"][1] - LMK["tpd"][0]) / (LMK["vdd_span"][1] - LMK["vdd_span"][0])
    eye = {}
    for T in T_FLIGHT:
        d_r = mc["+3V3_RF"]["spec"]["dv"][T]
        d_c = mc["+2V5_CML"]["spec"]["dv"][T]
        skew = lmk_ps_per_v * np.abs(d_r) + abs(ADCLK["fig5_ps_per_v"]) * np.abs(d_c)
        eye["%+g_C" % T] = dict(skew_ps_bound=stats(skew, nd=3))
    worst = max(v["skew_ps_bound"]["p99_9"] for v in eye.values())
    zone_skew = (LMK["tpd"][1] - LMK["tpd"][0]) / (LMK["t"][1] - LMK["t"][0]) * ZONE_HOLD_C + ADCLK["tc_ps_per_c"] * ZONE_HOLD_C
    b2b_skew = lmk_ps_per_v * np.abs(mc["+3V3_RF"]["spec"]["v_load"] - vr) + abs(ADCLK["fig5_ps_per_v"]) * np.abs(mc["+2V5_CML"]["spec"]["v_load"] - vc)
    rf["eye_margin"] = dict(
        margin_each_side_ps=eye_margin, lab_to_flight=eye, zone_hold_skew_ps_bound=round(zone_skew, 2),
        board_to_board_skew_ps_bound=stats(b2b_skew, nd=3),
        worst_lab_to_flight_ps_bound=round(worst, 2), fraction_of_margin=round(worst / eye_margin, 3),
        note=("LMK1D1204 tPD bound %.0f ps/V (275 ps over VDD +-5 %%, all of it charged to VDD) plus ADCLK944 %.1f ps/V; "
              "the LTC6957-2 moves data and clock together (both come from the LMX2572); the NB7V52M's tPD acts after the "
              "sampling. Board to board is calibrated away if the SYSREF delay is set per board." % (lmk_ps_per_v, abs(ADCLK["fig5_ps_per_v"]))))

    # ---- findings ---------------------------------------------------------------------------------------------------
    findings = []
    for name, r in rails.items():
        for c in r["load_checks"]:
            if not c["ok"]:
                findings.append("FAIL: %s at a flight corner is outside %s's %.3f-%.3f V (%s)" % (name, c["load"], c["v_min"], c["v_max"], r["where"]))
        if not r["headroom"]["ok"]:
            findings.append("FAIL: %s headroom %.3f V < dropout %.3f V" % (name, r["headroom"]["headroom_v"], TPS["vdo_max"]))
    if shunt_claim:
        for name, r in rails.items():
            drop_mv = 1e3 * r["i_nom"] * r["r_shunt"]
            if drop_mv > shunt_claim["mv"]:
                findings.append("comment: %s says the rail sits '%s' below the set point; %s draws %.0f mA through %.0f mohm: "
                                "%.1f mV (%.1f mV at 1.2 x)" % (shunt_claim["where"], shunt_claim["text"], name, 1e3 * r["i_nom"],
                                                                  1e3 * r["r_shunt"], drop_mv, 1.2 * drop_mv))
    for name, r in rails.items():
        if r["res"] is RES:
            findings.append("note: %s; %s uses 0402WGF thick film (+-100 ppm/C), which is %.0fx the INR/SS's own ~31 ppm/C "
                            "near 25-85 C (figure 6-51) and sets most of the lab-to-flight drift" % (
                                TPS["thin_film_note"], name, RES["tcr"] / 31e-6))
    thin = [name for name, r in rails.items() if r["res"] is RES_THIN]
    if thin:
        findings.append("note: %s; %s use thin film (0.1 %%, +-25 ppm/C), under the INR/SS's own ~31 ppm/C near 25-85 C "
                        "(figure 6-51)" % (TPS["thin_film_note"], ", ".join(thin)))
    findings.append("note: NB7V52M is a 1.8 V / 2.5 V part (VCC 1.71-2.625 V), not specified at 3.3 V; +2V5_CML at "
                    "%.3f V nominal sits %.0f mV under its 2.625 V maximum" % (rails["+2V5_CML"]["v_load_nom"], 1e3 * (2.625 - rails["+2V5_CML"]["v_load_nom"])))
    missing = [s["part"] + ": " + s["quantity"] + " (" + s["kind"] + ")" for s in sens
               if s["kind"].startswith("not given") or s["kind"] == "bound" or "not closed" in s["kind"]]
    if BOARD not in ("rc3", "ecp5"):
        missing.append("LTC6957-2 U101: propagation delay vs V+ at FILTA = FILTB = H (the 10 MHz default): only FILTA = FILTB = L "
                       "is specified (5 typ / 60 max ps/V), used here")

    # ---- per rail: what 1 % of the rail, and 1 C of the regulator's ambient, does at the jack ---------------------
    per_rail = {}
    for name, pct, kt, kb, db_pct in (("+2V5_CML", pct_c, K_CML_TYP, K_CML_BOUND, nb_db_per_pct),
                                      ("+3V3_RF", pct_r, K_RF_TYP, K_RF_BOUND, 0.0),
                                      ("+3V3_PLL", 0.01 * rails["+3V3_PLL"]["v_load_nom"], None, None, None)):
        d = rails[name]["drift_per_c"]["lab_to_hot_25_40C"]
        dtyp = d["tcr_0"]["mv_per_c"] * 1e-3
        dwc = max(abs(v["mv_per_c"]) for k in rails[name]["drift_per_c"].values() for v in k.values()) * 1e-3
        row = dict(one_pct_mv=round(1e3 * pct, 2), drift_mv_per_c_typ=round(1e3 * dtyp, 4), drift_mv_per_c_worst=round(1e3 * dwc, 4))
        if kt is None:
            row["note"] = "LMX2572 only: no supply sensitivity published (level or phase); ADCLK944's tPD vs input swing chain not closed"
        else:
            row.update(level_db_per_pct=round(db_pct, 5), level_db_per_c_typ=round(db_pct * dtyp / pct, 6),
                       level_db_per_c_worst=round(db_pct * dwc / pct, 6),
                       phase_deg_per_pct_typ=phase_row(kt * pct), phase_deg_per_pct_bound=phase_row(kb * pct),
                       phase_deg_per_c_typ=phase_row(kt * dtyp), phase_deg_per_c_bound=phase_row(kb * dwc))
            if name == "+3V3_RF":
                row["level_note"] = "no published level sensitivity on this rail (PE43711 not given); with the DNP PGA-103+ fitted: %.4f dB/%%" % (PGA["db_per_v"] * pct)
        per_rail[name] = row
    rf["per_rail"] = per_rail

    # ---- JSON ---------------------------------------------------------------------------------------------------------
    def rail_json(name, r):
        out = {k: r[k] for k in ("ldo", "nrss_ref", "vin_rail", "shunt_ref", "where")}
        out["sense"] = r.get("sense", "local")
        out.update(
            r_set_ohm=r["r_set"], r_tol=r["res"]["tol"], r_tcr_ppm_bound=1e6 * r["res"]["tcr"],
            r_set_part=r["res"]["src"], r_shunt_ohm=r["r_shunt"],
            equation="V_SNS = I_NR/SS x R_NR/SS - VOS;  V_load = V_SNS - I_load x R_shunt",
            v_set_nominal=round(r["v_set"], 4), i_load_nominal_a=round(r["i_nom"], 4),
            v_load_nominal=round(r["v_load_nom"], 4), loads_budget=r["loads_budget"], loads_extra=r["loads_extra"],
            p_diss_w=round(r["p_diss"], 3), tj_minus_ambient_c=round(r["self_heat"], 1),
            mc_spec=dict(v_sns=stats(mc[name]["spec"]["v_sns"]), v_load=stats(mc[name]["spec"]["v_load"]),
                         v_load_pct_of_nominal=stats((mc[name]["spec"]["v_load"] / r["v_load_nom"] - 1) * 100, nd=3)),
            mc_typ=dict(v_sns=stats(mc[name]["typ"]["v_sns"]), v_load=stats(mc[name]["typ"]["v_load"]),
                        v_load_pct_of_nominal=stats((mc[name]["typ"]["v_load"] / r["v_load_nom"] - 1) * 100, nd=3)),
            lab_to_flight_mv={case: {"%+g_C" % T: stats(1e3 * mc[name][case]["dv"][T], nd=3) for T in T_FLIGHT} for case in ("spec", "typ")},
            drift_per_c_ambient=r["drift_per_c"], corners=r["corners"], load_checks=r["load_checks"], headroom=r["headroom"],
            ok=bool(all(c["ok"] for c in r["load_checks"]) and r["headroom"]["ok"]))
        return out

    J = dict(
        script="sim/power_paths.py", board={"rc3": "RC3 (build/rc3/frozen_hw_rc3_9m)", "rc21": "RC2.1", "ecp5": "DroneChirp-ECP5 (netlist rp17)"}[BOARD], boards=N, seed=a.seed,
        assumptions=[
            "resistor tolerance 1 %, I_NR/SS 1 %, VOS 2 mV: normal, 3 sigma = limit, truncated at the limit (spec case)",
            "typ case: I_NR/SS from figure 6-45 (mean %.0f nA, sd %.0f nA, n = %d), VOS from figure 6-46 (%.2f +- %.3f mV)" % (mu_i * 1e9, sd_i * 1e9, n_hist, 1e3 * FIG646_VOS["mean"], 1e3 * FIG646_VOS["sd"]),
            "thick-film TCR +-100 ppm/C (assumed), drawn uniform per board for lab-to-flight",
            "regulators see ambient (outside the 65 C zone): lab 25 C, flight -10..+40 C; TJ = ambient + P x 46.1 C/W",
            "load currents from sim/budget.py section 7 (+ the flip-flops' VT dividers on +2V5_CML), drawn 0.8-1.2 x",
            "PTC and ferrite series resistances 0.15 ohm each (not in the project's data), for the headroom check only",
            ("copper drop from the shunt (local sense) or from the sense point (RC3's +2V5_CML, remote sense at R481) to the "
             "loads not included: the DC solve (sim/pi/dc.py) carries it")] +
            (["RC3: U404 and U405 on +5V_SZG ahead of F401 and R497 (no series resistance); FB401 and R498 carry the 3.3 V "
              "draw less heater group 1's own branch"] if BOARD == "rc3" else []),
        regulator=dict(part="TPS7A9401DSCR", sources=dict(equation=TPS["eq_src"], inrss=TPS["i_src"], vos=TPS["vos_src"],
                                                          table_8_3=TPS["table83"], thin_film=TPS["thin_film_note"],
                                                          dropout=TPS["vdo_src"], ignd=TPS["ignd_src"], theta=TPS["theta_src"],
                                                          inrss_distribution="figure 6-45 p.15", inrss_vs_t="figure 6-51 p.16",
                                                          vos_vs_t="figure 6-52 p.16"),
                       inrss_vs_t_points_uA=FIG651.tolist(), vos_vs_t_points_mV=FIG652.tolist(), resistor="; ".join(sorted({r["res"]["src"] for r in rails.values()}))),
        rails={name: rail_json(name, r) for name, r in rails.items()},
        sensitivities=sens, rf_effects=rf, findings=findings, missing_sensitivities=missing)
    os.makedirs(os.path.dirname(a.json), exist_ok=True)
    with open(a.json, "w") as fh:
        json.dump(J, fh, indent=1)

    # ---- summary ------------------------------------------------------------------------------------------------------
    print("power_paths.py: %d boards, seed %d -> %s" % (N, a.seed, os.path.relpath(a.json, ROOT)))
    print("\nRAILS (V at the loads, after the 50 mohm shunt; spec case)")
    print("%-9s %-5s %-5s %7s %8s %8s %8s %8s | %8s %8s | %s" % ("rail", "LDO", "Rset", "Vset", "Vload", "sd mV", "p0.1", "p99.9", "corner-", "corner+", "drift mV/C (typ; TCR at its limits)"))
    for name, r in rails.items():
        s = mc[name]["spec"]["v_load"]
        c = r["corners"]["with_flight_-10_40C"]
        d = r["drift_per_c"]["lab_to_hot_25_40C"]
        print("%-9s %-5s %-5s %7.4f %8.4f %8.2f %8.4f %8.4f | %8.4f %8.4f | %+.3f (%+.3f..%+.3f)" % (
            name, r["ldo"], r["nrss_ref"] or "?", r["v_set"], r["v_load_nom"], 1e3 * s.std(), np.percentile(s, 0.1),
            np.percentile(s, 99.9), c["v_load_min"], c["v_load_max"], d["tcr_0"]["mv_per_c"], min(v["mv_per_c"] for v in d.values()), max(v["mv_per_c"] for v in d.values())))
        st = mc[name]["typ"]["v_load"]
        print("%-9s %-5s %-5s %7s %8s %8.2f %8.4f %8.4f   (typ case: figure 6-45/6-46 reference)" % ("", "", "", "", "", 1e3 * st.std(), np.percentile(st, 0.1), np.percentile(st, 99.9)))
    print("\nLOAD RANGES (margins in mV at the flight corners)")
    for name, r in rails.items():
        for c in r["load_checks"]:
            print("  %-9s %-24s %5.3f-%5.3f V  low %+6.1f  high %+6.1f  %s" % (name, c["load"], c["v_min"], c["v_max"],
                                                                         c["margin_low_mv_corner"], c["margin_high_mv_corner"], "ok" if c["ok"] else "FAIL"))
        h = r["headroom"]
        print("  %-9s headroom VIN_min %.3f - V_SNS_max %.3f = %.3f V (dropout <= %.2f V) %s" % (name, h["vin_min"], h["v_sns_max"], h["headroom_v"], h["vdo_max"], "ok" if h["ok"] else "FAIL"))
    print("\nSENSITIVITIES")
    for s in sens:
        print("  %-34s %-26s %-28s %s" % (s["part"][:34], s["quantity"][:26], s["kind"][:28], s["value"][:110]))
    print("\nPER RAIL at the jack: per 1 % of the rail, and per C of the regulator's ambient (typ / bound)")
    for name, row in per_rail.items():
        if "level_db_per_pct" not in row:
            print("  %-9s 1 %% = %.1f mV: %s" % (name, row["one_pct_mv"], row["note"]))
            continue
        print("  %-9s 1 %% = %.1f mV: level %.4f dB/%%; phase typ %s deg/%%; bound %s deg/%%" % (
            name, row["one_pct_mv"], row["level_db_per_pct"], row["phase_deg_per_pct_typ"], row["phase_deg_per_pct_bound"]))
        print("  %-9s per C ambient: level %.6f (worst %.6f) dB/C; phase typ %s; bound %s deg/C" % (
            "", row["level_db_per_c_typ"], row["level_db_per_c_worst"], row["phase_deg_per_c_typ"], row["phase_deg_per_c_bound"]))
    print("\nAT THE JACK (rails only)")
    for key in ("board_to_board_spec", "board_to_board_typ"):
        b = rf[key]
        print("  %-21s level p0.1..p99.9 %+.4f..%+.4f dB (sd %.4f) | phase typ 1 GHz %+.3f..%+.3f deg, 1.5 GHz %+.3f..%+.3f | bound 1 GHz %+.2f..%+.2f, 1.5 GHz %+.2f..%+.2f deg" % (
            key, b["level_db"]["p0_1"], b["level_db"]["p99_9"], b["level_db"]["sd"],
            b["phase_deg_typ_1000_MHz"]["p0_1"], b["phase_deg_typ_1000_MHz"]["p99_9"], b["phase_deg_typ_1500_MHz"]["p0_1"], b["phase_deg_typ_1500_MHz"]["p99_9"],
            b["phase_deg_bound_1000_MHz"]["p0_1"], b["phase_deg_bound_1000_MHz"]["p99_9"], b["phase_deg_bound_1500_MHz"]["p0_1"], b["phase_deg_bound_1500_MHz"]["p99_9"]))
    for key in ("lab_to_flight_spec",):
        for T, b in rf[key].items():
            print("  lab->%-16s level %+.4f..%+.4f dB | phase typ 1 GHz %+.4f..%+.4f, 1.5 GHz %+.4f..%+.4f deg | bound 1 GHz %+.3f..%+.3f, 1.5 GHz %+.3f..%+.3f deg" % (
                T, b["level_db"]["p0_1"], b["level_db"]["p99_9"],
                b["phase_deg_typ_1000_MHz"]["p0_1"], b["phase_deg_typ_1000_MHz"]["p99_9"], b["phase_deg_typ_1500_MHz"]["p0_1"], b["phase_deg_typ_1500_MHz"]["p99_9"],
                b["phase_deg_bound_1000_MHz"]["p0_1"], b["phase_deg_bound_1000_MHz"]["p99_9"], b["phase_deg_bound_1500_MHz"]["p0_1"], b["phase_deg_bound_1500_MHz"]["p99_9"]))
    print("  zone +-0.65 C at the chips: typ %s deg; bound %s deg" % (zone["deg_typ"], zone["deg_bound"]))
    e = rf["eye_margin"]
    print("  eye: lab->flight data/clock skew bound <= %.2f ps (p99.9) of %.0f ps each side; zone +-0.65 C bound %.2f ps" % (e["worst_lab_to_flight_ps_bound"], e["margin_each_side_ps"], e["zone_hold_skew_ps_bound"]))
    print("\nFINDINGS")
    for f in findings:
        print("  - " + f)
    print("\nMISSING (not given in the data sheets; bounds used where min/max exist)")
    for m in missing:
        print("  - " + m)


if __name__ == "__main__":
    main()
