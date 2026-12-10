"""cases_ecp5.py - DroneChirp-ECP5's rails for dc.py and pdn.py (the same conventions as cases_pod.py).

Currents: build/power_budget.json's maxima (sim/power_budget.py), split onto the pins that draw them.  The ECP5's rails
are judged against Lattice's guidance too (FPGA-TN-02038 2.1-2.2: +-5 % with noise, 3 % to the regulator, 2 % left
for noise and layout; 1 % peak noise on the SerDes rails, 0.25 % on the PLLs').  The core and SerDes rails take the
1 % DC limit (half of Lattice's 2 %, the rest left for noise).
Pins are found by net (every pin of the load on the rail's net), so the cases follow the routed seed's pin map.
"""
import json
import os

HEATER_A = 0.50


def _budget(root):
    p = os.path.join(root, "build", "power_budget.json")
    d = json.load(open(p))
    out = {}
    for l in d["loads"]:
        out.setdefault(l["rail"], []).append(l)
    return out


def _ma(bud, rail, key):
    return sum(l["max_ma"] for l in bud.get(rail, []) if key in l["load"]) / 1e3


def cases(root):
    bud = _budget(root)
    vt = 2.54 / (49.9 + 150.0)
    out = []
    # (rail, nets, regulator ref, its OUT pins, its sense (ref, pins) or None, series parts, v, limit, loads)
    # loads: (ref, None = every pin on the rail's last net, amps, name)
    core = _ma(bud, "+1V2", "core")
    out.append(dict(rail="+1V2", v=1.2, limit_pct=1.0, precision=True, nets=["ISNS_1V2", "+1V2"],
                    source=("L1303", ["2"]), sense=("R1325", ["1"]),
                    lumped=[(("R1324", "2"), ("R1324", "1"), 0.01, "R1324 shunt")],
                    sinks=[("U1001", None, core, "ECP5 VCC")]))
    vcca = _ma(bud, "+1V2_VCCA", "VCCA")
    htx = _ma(bud, "+1V2_VCCA", "VCCHTX")
    hrx = _ma(bud, "+1V2_VCCA", "VCCHRX")
    out.append(dict(rail="+1V2_VCCA", v=1.2, limit_pct=1.0, precision=True,
                    nets=["ISNS_VCCA", "+1V2_VCCA", "+1V2_HTX", "+1V2_HRX"],
                    source=("U1307", ["9", "10"]), sense=("U1307", ["8"]),
                    lumped=[(("R1331", "2"), ("R1331", "1"), 0.05, "R1331 shunt"),
                            (("FB1301", "1"), ("FB1301", "2"), 0.05, "FB1301 bead (DCR, assumed 50 mohm)"),
                            (("FB1302", "1"), ("FB1302", "2"), 0.05, "FB1302 bead (DCR, assumed 50 mohm)")],
                    sinks=[("U1001", "+1V2_VCCA", vcca, "ECP5 VCCA"), ("U1001", "+1V2_HTX", htx, "ECP5 VCCHTX"),
                           ("U1001", "+1V2_HRX", hrx, "ECP5 VCCHRX")]))
    aux = _ma(bud, "+2V5", "VCCAUX")
    auxa = _ma(bud, "+2V5", "VCCAUXA")
    out.append(dict(rail="+2V5", v=2.5, limit_pct=1.0, precision=True, nets=["ISNS_2V5", "+2V5", "+2V5_AUX", "+2V5_AUXA"],
                    source=("U1308", ["9", "10"]), sense=("U1308", ["8"]),
                    lumped=[(("R1335", "2"), ("R1335", "1"), 0.05, "R1335 shunt"),
                            (("FB1303", "1"), ("FB1303", "2"), 0.05, "FB1303 bead (DCR, assumed)"),
                            (("FB1304", "1"), ("FB1304", "2"), 0.05, "FB1304 bead (DCR, assumed)")],
                    sinks=[("U1001", "+2V5_AUX", aux - auxa if aux > auxa else aux, "ECP5 VCCAUX"),
                           ("U1001", "+2V5_AUXA", auxa, "ECP5 VCCAUXA")]))
    for rail, isns, ldo, sh, v, sinks in (
            ("+3V3_PLL", "ISNS_PLL", "U404", "R494", 3.29, [("U102", None, 0.230, "LMX2572")]),
            ("+3V3_RF", "ISNS_RF", "U405", "R495", 3.29,
             [("U104", None, 0.072, "LMK1D1204")] +       # (2026-12-09) U101, the LTC6957-1, DNP since rp17: no load
             # (2026-12-09, DECISIONS "The audit's phase 2") each ADL5904 at its operating input, from the data sheet
             # (Rev. B): 3.5 mA quiescent (p.7), rising with input level (p.16, Figure 40); the maxima of
             # sim/power_budget.py's rows: U1404 (DET_REF, about -4.6 dBm) 6.5 mA, U1405 (DET_CLK, at the pod's bit-clock
             # top) 7.0 mA, U203/U303 (about -18 dBm) 5.0 mA.  They were 22 mA each, uncited.
             [(u, None, a, "ADL5904 " + u) for u, a in (("U1404", 0.0065), ("U1405", 0.0070), ("U203", 0.0050),
                                                       ("U303", 0.0050))]),
            ("+3V3_DLY", "ISNS_DLY", "U106", "R179", 3.29, [("U105", None, 0.205, "MC100EP196B")]),
            ("+2V5_CML", "ISNS_CML", "U406", "R496", 2.517,
             [("U103", None, 0.139, "ADCLK944 (first)"), ("U201", None, 0.090, "NB7V52M U201"),
              ("U301", None, 0.090, "NB7V52M U301")] +
             [(l, None, 0.008, "output feed " + l) for l in ("L288", "L291", "L388", "L391")] +
             [(r, None, vt, "VT bias " + r) for r in ("R201", "R301")]),
            ("+2V5_SMP", "ISNS_SMP", "U1419", "R1404", 2.517,
             [("U1401", None, 0.139, "ADCLK944 (second)")] +
             [(u, None, 0.090, "NB7V52M " + u) for u in ("U710", "U810", "U1403")] +
             [(r, None, 0.008, "sampler pull-up " + r) for r in ("R715", "R716", "R815", "R816", "R1417", "R1418")] +
             [(r, None, vt, "VT bias " + r) for r in ("R710", "R810", "R1414")])):
        out.append(dict(rail=rail, v=v, limit_pct=1.0, precision=True, nets=[isns, rail],
                        source=(ldo, ["9", "10"]), sense=(ldo, ["8"]),
                        lumped=[((sh, "1" if rail not in ("+3V3_DLY", "+2V5_SMP") else "2"),
                                 (sh, "2" if rail not in ("+3V3_DLY", "+2V5_SMP") else "1"), 0.05, sh + " shunt")],
                        sinks=sinks))
    # (S3b) fault_a: the limiter's maximum current on the rail's path (SIMULATION_PLAN 5: 40 C at it): U1311's 31.6 k
    # ILIM 3.0-4.0 A, U1304's 18.7 k 4.6-5.8 A (gen/sch_power.py)
    out.append(dict(rail="+5V_HEAT", v=5.0, limit_pct=3.0, precision=False, fault_a=4.0, nets=["ISNS_HEAT", "+5V_HEAT"],
                    source=("U1311", ["1", "8"]), lumped=[(("R1344", "2"), ("R1344", "1"), 0.02, "R1344 shunt")],
                    sinks=[(r, ["2"], HEATER_A, "heater string " + r) for r in ("R511", "R522", "R533", "R547")]))
    out.append(dict(rail="+5V", v=5.0, limit_pct=3.0, precision=False, fault_a=5.8, nets=["ISNS_5V", "+5V"],
                    source=("U1304", ["1", "8"]), lumped=[(("R1318", "2"), ("R1318", "1"), 0.02, "R1318 shunt")],
                    sinks=[("U404", ["1", "2", "3"], 0.25, "U404 input"), ("U405", ["1", "2", "3"], 0.26, "U405 input"),
                           ("U106", ["1", "2", "3"], 0.22, "U106 input"), ("U1305", ["7", "8", "12"], 2.18, "LM61460 input")]))
    out.append(dict(rail="+3V3", v=3.3, limit_pct=3.0, precision=False, nets=["ISNS_3V3", "+3V3"],
                    source=("L1302", ["2"]), sense=("R1322", ["1"]),
                    lumped=[(("R1321", "2"), ("R1321", "1"), 0.01, "R1321 shunt")],
                    sinks=[("U1001", None, 0.100, "ECP5 VCCIO"), ("U1307", ["1", "2", "3"], 0.314, "VCCA LDO input"),
                           ("U1308", ["1", "2", "3"], 0.150, "VCCAUX LDO input"), ("U406", ["1", "2", "3"], 0.414, "+2V5_CML LDO input"),
                           ("U1419", ["1", "2", "3"], 0.548, "+2V5_SMP LDO input"), ("FB1101", ["1"], 0.194, "PHY 3.3 V and its switcher"),
                           ("FB1201", ["1"], 0.120, "FT2232H")]))
    out.append(dict(rail="heaters", strings={}, sense={}, amps=HEATER_A, v=5.0, limit_pct=3.0, precision=False))
    return out


# PDN targets (the rule in cases_pod.py; Lattice's figures for the FPGA's rails):
TARGETS = {
    "+1V2": (0.02, 0.5, "Lattice's 2 % for noise and layout (TN-02038 2.2) over half the core's 1.0 A allowance"),
    "+1V2_VCCA": (0.01, 0.027, "Lattice's 1 % peak on the SerDes rails over 10 % of VCCA + HTX (273 mA, constant-current SerDes)"),
    "+2V5": (0.0025, 0.015, "Lattice's 0.25 % on the PLLs' supply over 10 % of VCCAUX + VCCAUXA (150 mA)"),
    "+3V3_PLL": (0.01, 0.050, "the LMX2572's RFoutB or SYSREF output switched"),
    "+3V3_RF": (0.01, 0.1 * 0.113 + 4 * 0.018, "10 % of the squarer and buffer + four ADL5904s to full signal"),
    "+3V3_DLY": (0.01, 0.1 * 0.205, "10 % of the MC100EP196B (ECL, constant current)"),
    "+2V5_CML": (0.01, 0.1 * 0.414 + 2 * 0.016, "10 % of the first fan-out and TX flip-flops + both TX outputs keyed"),
    "+2V5_SMP": (0.01, 0.1 * 0.548, "10 % of the second fan-out and three samplers"),
    "+5V_HEAT": (0.03, 0.50, "one heater string switched on"),
    "+5V": (0.03, 1.0, "the 3.3 V buck's input step"),
    "+3V3": (0.03, 1.5, "half the 3.3 V loads' 3.0 A maximum (SDRAM, IO, PHY, storage)"),
}

TARGET_FMAX = {"+1V2": 1e8, "+1V2_VCCA": 1e8, "+2V5": 1e8, "+3V3": 1e8, "+3V3_PLL": 1e7, "+3V3_RF": 1e7, "+3V3_DLY": 1e7,
               "+2V5_CML": 1e7, "+2V5_SMP": 1e7, "+5V_HEAT": 1e7, "+5V": 1e7}
