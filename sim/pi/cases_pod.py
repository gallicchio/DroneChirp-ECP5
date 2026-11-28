"""cases_pod.py - DroneChirp-TXR's rails for the DC solve (dc.py) and the PDN model (pdn.py).

Each case: the nets the current crosses (the regulator's sense node, its copper to the telemetry shunt, the rail), the
lumped parts between them, the source (where the regulator holds its voltage: its SNS pin, or J1's pin), every sink
(ref, power pins, amps) and the drop limit (SIMULATION_PLAN.md 3.2: 1 % on the precision rails, 3 % on the rest).

The currents are build/budget.json's (sim/budget.py section 7), split onto the pins that draw them:
  - an NB7V52M's 90 mA ICC into pin 12; its 16 mA output current through its two output pull-ups or feed chokes;
  - the flip-flops' VT bias, 2.54 V / 199.9 ohm, through each 49.9 ohm;
  - the heaters at 0.40 A a string (the coordinator's figure: 2.0 W a group; budget.json's 7.2 W cap is 0.36 A).
"""
import json
import os

HEATER_A = 0.40


def _load_ma(budget, name):
    for d in budget["power"]["loads"]:
        if d["name"].startswith(name):
            return d["ma"] / 1e3
    raise KeyError(name)


# (pod power helper, 2026-11-26/27) U406 (+2V5_CML) senses remotely (gen/sch_control.ldo sense=): its SNS pin's own net
# runs to 100 ohm at the load (R481 on flip-flop B's pin-12 via, where the CML stem meets the bar), with 1 uF from SNS
# to OUT at the regulator (C480: the split sense, remote below 1.6 kHz), so the regulator holds the rail there at DC and
# the drop is taken from that resistor's rail pad.  U404 (+3V3_PLL) senses locally for RC2 (no route for its sense
# line); its 1 % stays the limit here and the excess is waived in SIMULATION_PLAN 5.  A board without
# them (before 2026-11-27) gives an empty sense node, and dc.py then measures from the OUT pin as it says.


def cases(root):
    b = json.load(open(os.path.join(root, "build", "budget.json")))
    ldo = {d["rail"]: d for d in b["power"]["ldos"].values()}
    vt = 2.54 / (49.9 + 150.0)
    nb_icc, nb_out = 0.090, 0.016
    lmx = _load_ma(b, "LMX2572")
    adclk = _load_ma(b, "ADCLK944")
    ltc = _load_ma(b, "LTC6957")
    lmk = _load_ma(b, "LMK1D1204")
    adl = 0.0035                    # adl5904 p.? quiescent 3.5 mA; four on the board (budget.json counts two)
    pe = 0.00015
    lna = _load_ma(b, "BGA524N6") / 8
    out = []
    out.append(dict(
        rail="+2V5_CML", v=2.517, limit_pct=1.0, precision=True,
        nets=["ISNS_CML", "+2V5_CML"], source=("U406", ["9", "10"]), sense=("R481", ["1"]), lumped=[(("R496", "1"), ("R496", "2"), 0.05, "R496 shunt")],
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
        nets=["ISNS_RF", "+3V3_RF"], source=("U405", ["9", "10"]), sense=("U405", ["8"]), lumped=[(("R495", "1"), ("R495", "2"), 0.05, "R495 shunt")],
        sinks=[("U101", ["2"], ltc, "LTC6957-1"), ("U104", ["5"], lmk, "LMK1D1204")] +
              [(u, ["5", "7", "14"], adl, "ADL5904 " + u) for u in ("U106", "U107", "U203", "U303")] +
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
    return out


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
