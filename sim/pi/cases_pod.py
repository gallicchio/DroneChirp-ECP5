"""cases_pod.py - DroneChirp-TXR's rails for the DC solve (dc.py) and the PDN model (pdn.py).

Each case: the nets the current crosses (the regulator's sense node, its copper to the telemetry shunt, the rail), the
lumped parts between them, the source (where the regulator holds its voltage: its SNS pin, or J1's pin), every sink
(ref, power pins, amps) and the drop limit (SIMULATION_PLAN.md 3.2: 1 % on the precision rails, 3 % on the rest).

The currents are build/budget.json's (sim/budget.py section 7), split onto the pins that draw them.  Since 2026-12-09
budget.json's "power" block is RC3's and "power_rc21" RC2.1's (the consistency audit); each path below reads its own.
  - an NB7V52M's 90 mA ICC into pin 12; its 16 mA output current through its two output pull-ups or feed chokes;
  - the flip-flops' VT bias, 2.54 V / 199.9 ohm, through each 49.9 ohm;
  - RC2.1: the heaters at 0.40 A a string (the coordinator's figure: 2.0 W a group; budget.json's 7.2 W cap is 0.36 A);
    RC3: see _rc3() below.
"""
import json
import os

HEATER_A = 0.40


def _load_ma(budget, name):
    for d in budget["power"]["loads"]:
        if d["name"].startswith(name):
            return d["ma"] / 1e3
    raise KeyError(name)


# (pod power helper, 2026-11-27) U404 (+3V3_PLL) and U406 (+2V5_CML) sense locally for RC2 (SNS on OUT).  Each keeps
# its 1 % limit here with a waiver (SIMULATION_PLAN 5, rule (b)): dc.py reports a drop up to the waiver's ceiling as
# WAIVED and fails past it.  U406's set point is 2.580 V (R418 17.2 k, raised from 2.535 V); v below is that less
# the drop sim/pi assumed before (18 mV).


def _power(b):
    """The board's own power block: RC3's "power", RC2.1's "power_rc21" (a budget.json older than 2026-12-09 has only
    "power", RC2.1's)."""
    return b["power"] if RC3 else b.get("power_rc21", b["power"])


def cases(root):
    b = json.load(open(os.path.join(root, "build", "budget.json")))
    b = dict(b, power=_power(b))
    ldo = {d["rail"]: d for d in b["power"]["ldos"].values()}
    vt = 2.54 / (49.9 + 150.0)
    nb_icc, nb_out = 0.090, 0.016
    lmx = _load_ma(b, "LMX2572")
    adclk = _load_ma(b, "ADCLK944")
    ltc = _load_ma(b, "LTC6957")    # RC3: 0 (U101 DNP: no squarer), and _rc3() drops its sink
    lmk = _load_ma(b, "LMK1D1204")
    # (2026-12-09, DECISIONS "The audit's phase 2") each ADL5904 at its operating input, from the data sheet (Rev. B):
    # 3.5 mA quiescent with no signal (p.7), rising with input level (p.16, Figure 40, its +85 C curve): U203/U303 at
    # about -18 dBm 4.5 mA, U106 at REF IN's +16 dBm top (-7.6 dBm at the detector) 5.5 mA, U107 at the bit clock's
    # -1.6 dBm top 6.5 mA (sim/budget.py section 7 takes the same figures)
    adl = {"U106": 0.0055, "U107": 0.0065, "U203": 0.0045, "U303": 0.0045}
    pe = 0.00015
    lna = _load_ma(b, "BGA524N6") / 8
    out = []
    out.append(dict(
        rail="+2V5_CML", v=2.562, limit_pct=1.0, precision=True,
        waiver=("SIMULATION_PLAN 5 rule (b): local sense at 2.580 V, RC2", 5.0),
        nets=["ISNS_CML", "+2V5_CML"], source=("U406", ["9", "10"]), sense=("U406", ["8"]), lumped=[(("R496", "1"), ("R496", "2"), 0.05, "R496 shunt")],
        sinks=[("U103", ["8", "13"], adclk, "ADCLK944 fanout")] +
              [(u, ["12"], nb_icc, "NB7V52M %s ICC" % u) for u in ("U201", "U301", "U710", "U810")] +
              [(l, ["1"], nb_out / 2, "output feed") for l in ("L288", "L291", "L388", "L391")] +
              [(r, ["1"], nb_out / 2, "sampler output pull-up") for r in ("R715", "R716", "R815", "R816")] +
              [(r, ["1"], vt, "VT bias") for r in ("R201", "R301", "R710", "R810")] +
              [(u, ["5"], 0.0005, "LVC1G08") for u in ("U202", "U302")]))
    out.append(dict(
        rail="+3V3_PLL", v=3.290, limit_pct=1.0, precision=True,
        # (pod power helper, 2026-11-27) local sense for RC2 (no route for a sense line): over 1 % is waived up to 2.5 %
        waiver=("SIMULATION_PLAN 5 rule (b), RC2", 2.5),
        nets=["ISNS_PLL", "+3V3_PLL"], source=("U404", ["9", "10"]), sense=("U404", ["8"]), lumped=[(("R494", "1"), ("R494", "2"), 0.05, "R494 shunt")],
        sinks=[("U102", ["7", "11", "15", "21", "26", "37"], lmx, "LMX2572")]))
    out.append(dict(
        rail="+3V3_RF", v=3.293, limit_pct=1.0, precision=True,
        waiver=("SIMULATION_PLAN 5 rule (b): the long feed to the fanout's squarer and buffer, RC2", 1.5),
        nets=["ISNS_RF", "+3V3_RF"], source=("U405", ["9", "10"]), sense=("U405", ["8"]), lumped=[(("R495", "1"), ("R495", "2"), 0.05, "R495 shunt")],
        sinks=[("U101", ["2"], ltc, "LTC6957-1"), ("U104", ["5"], lmk, "LMK1D1204")] +
              [(u, ["5", "7", "14"], adl[u], "ADL5904 " + u) for u in ("U106", "U107", "U203", "U303")] +
              [(u, ["2", "3"], pe, "PE43711 " + u) for u in ("U204", "U304")]))
    out.append(dict(
        rail="+2V8_GNSS", v=2.80, limit_pct=1.0, precision=True,
        nets=["ISNS_GNSS", "+2V8_GNSS"], source=("U901", ["5"]), lumped=[(("R901", "2"), ("R901", "1"), 0.05, "R901 shunt")],
        sinks=[(f, ["1"], lna, "LNA feed " + f) for f in ("FB701", "FB702", "FB703", "FB704", "FB801", "FB802", "FB803", "FB804")]))
    i_u406 = ldo["+2V5_CML"]["out_a"] + ldo["+2V5_CML"]["ground_ma"] / 1e3
    out.append(dict(
        rail="+3V3", v=3.30, limit_pct=3.0, precision=False,
        nets=["+3V3_SZG", "ISNS_3V3", "+3V3"], source=("J1", ["40"]),
        lumped=[(("FB401", "1"), ("FB401", "2"), 0.025, "FB401 ferrite (DCR, data-sheet typ)"),
                (("R498", "1"), ("R498", "2"), 0.05, "R498 shunt")],
        sinks=[("U406", ["1", "2", "3"], i_u406, "U406 (+2V5_CML LDO) input"),
               ("U901", ["1"], 0.040, "U901 (GNSS LDO) input"),
               ("U407", ["4", "5", "6"], 0.008, "pMCU"),
               ("U501", ["4"], 0.0166, "TLV9064 and the heaters' base drive")]))
    i_u404 = ldo["+3V3_PLL"]["out_a"] + ldo["+3V3_PLL"]["ground_ma"] / 1e3
    i_u405 = ldo["+3V3_RF"]["out_a"] + ldo["+3V3_RF"]["ground_ma"] / 1e3
    out.append(dict(
        rail="+5V", v=5.0, limit_pct=3.0, precision=False,
        fault_a=3.5,          # (S3b) F401's trip (SIMULATION_PLAN 5: 40 C at a limiter's maximum current)
        nets=["+5V_SZG", "ISNS_5V", "+5V"], source=("J1", ["2"]),
        lumped=[(("F401", "1"), ("F401", "2"), 0.10, "F401 PTC (ASMD1206-200 R1max about 0.1 ohm: assumed)"),
                (("R497", "1"), ("R497", "2"), 0.02, "R497 shunt")],
        sinks=[("U404", ["1", "2", "3"], i_u404, "U404 (+3V3_PLL) input"),
               ("U405", ["1", "2", "3"], i_u405, "U405 (+3V3_RF) input")] +
              [(r, ["2"], HEATER_A, "heater string " + r) for r in ("R511", "R522", "R533", "R547")]))
    # each heater string: the links between its resistors, the collector, the emitter sense line
    strings = {1: ["R511", "R510", "R509", "R508", "R507", "Q501"], 2: ["R522", "R521", "R520", "R519", "R518", "Q502"],
               3: ["R533", "R532", "R531", "R530", "R529", "Q503"], 4: ["R547", "R546", "R545", "R544", "R543", "Q504"]}
    out.append(dict(rail="heaters", strings=strings, sense={1: "R505", 2: "R516", 3: "R527", 4: "R541"},
                    amps=HEATER_A, v=5.0, limit_pct=3.0, precision=False))
    if RC3:
        _rc3(out, adl, pe, b)
        _r10(out)
    return out


# (pod agent 24, 2026-12-11) RC3 netlist revision 10: each lane's antenna bias limiter (TPS2553, U750 / U850) on +3V3,
# its IN pins 1 and 3, at the antenna's 50 mA design point (docs/HARNESS.md's ANT row: the limiter itself trips at
# 110-150 mA, a fault, not a load).  "optional": dc.py skips them on a board without the parts (revision 9).
R10_ANT_A = 0.050


def _r10(out):
    v33 = {c["rail"]: c for c in out}["+3V3"]
    v33["optional"] = list(v33.get("optional", [])) + ["U750", "U850"]
    v33["sinks"] = v33["sinks"] + [(u, ["1", "3"], R10_ANT_A, "TPS2553 %s, antenna bias %s (50 mA)" % (u, lane))
                                   for u, lane in (("U750", "A"), ("U850", "B"))]


# ---- RC3 (DRONECHIRP_REV=rc3, gen/rev.py's switch; Pod layout agent 11, 2026-12-01) ---------------------------------
# The netlist rc3_6 (build/rc3/frozen_hw_rc3_6) against RC2.1:
#   - the heaters: 1.5 ohm strings at 0.50 A a group (sim/thermal_layout.I_GROUP), strings 2-4 on +5V through the
#     high-side switch U516 (+5V_HEAT); string 1 (five 0.56 ohm) at 0.75 A (2.5 W at 3.3 V) on its own path from J1.40,
#     the net tie NT401 (+3V3_HEAT), the switch U517 (+3V3_HTR), sharing no copper with +3V3 past J1's pin;
#   - U501.4 (the TLV9064 and the heaters' gate drive) on +5V, not +3V3; U404 and U405 fed ahead of F401 (+5V_SZG);
#   - +2V5_CML with remote sense: U406 pin 8 on SNS_CML, R481 100 ohm from +2V5_CML at the fanout; set point 2.505 V
#     there (R418 16.7 k); no waiver on any precision rail (docs/RC3_PLAN.md section 7);
#   - no squarer: U101 DNP (its 3.3 V load gone: budget.json's RC3 "power" carries it at 0 mA); the two ADS112C04
#     converters (U416, U417) and the two HD3SS3212 tap switches (U712, U812) on +3V3_RF.  The INA3221 U410 stays on
#     +3V3 (its VS, pin 4, in RC2.1 and RC3 alike); its pin 14 on +3V3_RF is IN-2, the rail's sense input, which draws
#     10 uA at most (ina3221 7.5: input bias current at IN-, 10 uA || 670 k).
def _rev_rc3():
    """gen/rev.py's switch, loaded by its path (docs/HANDOFF.md 3.8: every reader follows it).  A repo without
    gen/rev.py (DroneChirp-ECP5, which shares this file) keeps the variable's own rule."""
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, os.pardir, "gen", "rev.py")
    if not os.path.exists(p):
        return os.environ.get("DRONECHIRP_REV", "") == "rc3"
    import importlib.util
    spec = importlib.util.spec_from_file_location("_dronechirp_rev", p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.RC3


RC3 = _rev_rc3()
RC3_GROUP_A = 0.50                  # a 5 V group's design current (1.5 ohm strings, 2.5 W)
RC3_GROUP1_A = 0.75                 # the 3.3 V group (2.5 W at 3.3 V)
TPS22975_RON = 0.023                # TPS22975N on-resistance, ohm: 16 mohm typical at 5 V, the high-temperature maximum
NETTIE_R = 0.001                    # NT401's copper (a 0.5 mm pad pair): a token, so the solve sees a part
# (helper to Pod layout agent 20, 2026-12-09) RC3_PLAN section 3's second T row and section 9 rows 17, 57 and 71:
#   - J1's 3.3 V pin (pin 40, +3V3_SZG) at full heat, 1.6 A or less of SYZYGY's 2 A a pod (docs/review/DECISIONS.md
#     "The pod's RC3", Thermal (T1): "the 3.3 V pin's total at full heat is 1.6 A or less"; docs/THERMAL.md: "over the
#     1.6 A condition, under SYZYGY's 2 A").  The total (dc.py's pin row): every sink of the +3V3 case (U406's and
#     U901's inputs, the pMCU, string 1 at RC3_GROUP1_A) and the +3V3 loads build/budget.json lists that the case does
#     not draw (the RX muxes U711 and U811, the band switches, the sensors; RC3 moves U712, U812, U416 and U417 to
#     +3V3_RF, and the TLV9064 to +5V; build/budget.json's RC3 "power" has them on those rails since 2026-12-09).
#   - VIO (J1 pin 39, the carrier's; the DNA holds it at 3.3 V: docs/INTERFACES.md) as a rail of the DC solve, its drop
#     against SIMULATION_PLAN 3.2's 3 % ("3 % on the rest") as +3V3's: each chip's supply pin at its data sheet's maximum
#     (SN65LVDS2 ICC 7 mA, no load; TCA4307 4.5 mA, at 5.5 V; 74LVC1G17/2G17 10 uA; 74LVC1T45 ICCA 2 uA) and each pull-up
#     to VIO at VIO / R, its line held low (the bound).  The LVDS receiver's switching current into S_REF_MON is not in
#     its "no load" figure and is not counted.  No PDN target is ruled for VIO, so pdn.py skips it (pdn=False).
PIN33_LIMIT_A = 1.6                 # A, J1's 3.3 V pin at full heat (the condition of T1's 3.3 V string)
PIN33_OF_A = 2.0                    # A, SYZYGY's 3.3 V limit a pod
VIO_V = 3.3
VIO_ICS = [("U105", "1", 0.007, "SN65LVDS2 U105 (ICC max, no load)"),
           ("U903", "8", 0.0045, "TCA4307 U903"), ("U906", "8", 0.0045, "TCA4307 U906"),
           ("U902", "5", 10e-6, "74LVC1G17 U902"), ("U907", "5", 10e-6, "74LVC1G17 U907"),
           ("U904", "5", 10e-6, "74LVC2G17 U904"), ("U905", "5", 10e-6, "74LVC2G17 U905"),
           ("U401", "1", 2e-6, "74LVC1T45 U401 VCCA"), ("U403", "1", 2e-6, "74LVC1T45 U403 VCCA")]
VIO_PULLUPS = {"R151": 20e3, "R403": 20e3, "R426": 10e3, "R437": 10e3, "R448": 10e3, "R450": 10e3, "R914": 10e3,
               "R910": 4.7e3, "R911": 4.7e3, "R912": 4.7e3, "R913": 4.7e3, "R917": 4.7e3, "R918": 4.7e3}


def _rc3(out, adl, pe, b):
    by = {c["rail"]: c for c in out}
    for r in ("+2V5_CML", "+3V3_PLL", "+3V3_RF"):
        by[r].pop("waiver", None)
    cml = by["+2V5_CML"]
    cml.update(v=2.505, sense=("R481", ["2"]))
    rf = by["+3V3_RF"]
    rf["sinks"] = [s for s in rf["sinks"] if s[0] != "U101"] + \
        [(u, ["1", "10", "11", "16"], 0.002, "ADS112C04 %s (with its IDACs)" % u) for u in ("U416", "U417")] + \
        [(u, ["6"], 0.001, "HD3SS3212 tap switch " + u) for u in ("U712", "U812")] + \
        [("U410", ["14"], 10e-6, "INA3221 U410 IN-2 (the rail's sense input; its supply is on +3V3)")]
    v33 = by["+3V3"]
    v33["nets"] = ["+3V3_SZG", "ISNS_3V3", "+3V3", "+3V3_HEAT", "+3V3_HTR"]
    v33["lumped"] = v33["lumped"] + [(("NT401", "1"), ("NT401", "2"), NETTIE_R, "NT401 net tie"),
                                     (("U517", "1"), ("U517", "8"), TPS22975_RON, "U517 high-side switch")]
    v33["sinks"] = [s for s in v33["sinks"] if s[0] != "U501"] + [("R511", ["2"], RC3_GROUP1_A, "heater string R511 (3.3 V)")]
    v5 = by["+5V"]
    v5["nets"] = ["+5V_SZG", "ISNS_5V", "+5V", "+5V_HEAT"]
    v5["lumped"] = v5["lumped"] + [(("U516", "1"), ("U516", "8"), TPS22975_RON, "U516 high-side switch")]
    v5["sinks"] = [s for s in v5["sinks"] if not s[3].startswith("heater string")] + \
        [("U501", ["4"], 0.0166, "TLV9064 and the heaters' gate drive")] + \
        [(r, ["2"], RC3_GROUP_A, "heater string " + r) for r in ("R522", "R533", "R547")]
    h = by["heaters"]
    h["amps"] = {1: RC3_GROUP1_A, 2: RC3_GROUP_A, 3: RC3_GROUP_A, 4: RC3_GROUP_A}
    h["v"] = {1: 3.3, 2: 5.0, 3: 5.0, 4: 5.0}
    drawn = ("pMCU", "TLV9064")                    # a sink of the case; on +5V on RC3
    v33["pin_total"] = dict(
        pin="J1.40 (+3V3_SZG)", limit_a=PIN33_LIMIT_A, of_a=PIN33_OF_A, what="at full heat (string 1 at %.2f A)" % RC3_GROUP1_A,
        extra=[(d["ma"] / 1e3, d["name"]) for d in b["power"]["loads"] if d["rail"] == "+3V3" and not d["name"].startswith(drawn)])
    out.insert([c["rail"] for c in out].index("heaters"), dict(
        rail="VIO", v=VIO_V, limit_pct=3.0, precision=False, pdn=False,
        nets=["VIO"], source=("J1", ["39"]), lumped=[],
        sinks=[(u, [p], a, n) for u, p, a, n in VIO_ICS] +
              [(r, ["1"], VIO_V / ohm, "pull-up %s %gk (line low)" % (r, ohm / 1e3)) for r, ohm in sorted(VIO_PULLUPS.items())]))


# ---- the PDN model's sources, series parts and targets (pdn.py) -------------------------------------------------
# Target rule (proposed, SIMULATION_PLAN.md 5): Z_target = tolerance x V / dI, held from 1 kHz to 100 MHz, with
#   tolerance 1 % on the precision rails and 3 % elsewhere (the DC limits, reused for the dynamic part);
#   dI = 10 % of a current-steering load's current (CML, LVPECL, LVDS, the PLL: their supply current is constant to
#   within about 10 % between states), 50 % of a CMOS load's, plus any step the board makes on purpose (the TX
#   flip-flops' outputs keyed by TX_EN, the detectors' current with signal, a heater string switched on).
TARGETS = {
    # rail: (tolerance, dI amps, why)
    "+2V5_CML": (0.01, 0.1 * 0.615 + 2 * 0.016,
                 "10 % of 615 mA (ADCLK944, four NB7V52M, VT bias: current steering) + both TX outputs keyed (2 x 16 mA)"),
    "+3V3_PLL": (0.01, 0.050, "the LMX2572's RFoutB or SYSREF output switched (about 30-50 mA, lmx2572 6.5)"),
    "+3V3_RF": (0.01, 0.1 * 0.101 + 2 * 0.018,
                "10 % of the squarer and buffer (101 mA) + two ADL5904s from quiescent to full signal (about +18 mA each)"),
    "+2V8_GNSS": (0.01, 0.004, "10 % of eight LNAs (40 mA)"),
    "+3V3": (0.03, 0.5 * 0.036 + 0.093 + 0.004, "half the CMOS loads (36 mA) + the +2V5_CML LDO's input step (93 mA) + U901's"),
    "+5V": (0.03, 0.40 + 0.05, "one heater string switched on (0.40 A) + the two LDOs' input steps"),
}

# where the current-step target stops (pdn.port_fmax): the LDO-fed clock and RF rails' steps are enables and keying,
# microseconds; above 10 MHz the jitter and crosstalk specs (jitter.py) judge the PDN instead.  CMOS rails to 100 MHz.
TARGET_FMAX = {"+2V5_CML": 1e7, "+3V3_PLL": 1e7, "+3V3_RF": 1e7, "+2V8_GNSS": 1e7, "+3V3": 1e8, "+5V": 1e7}
