#!/usr/bin/env python3
"""parts_stability.py - tolerance and temperature-coefficient audit of every part from the flip-flop output to the jack.

Jason (2026-11-22): "trying to find parts with reasonably tight tolerances and tight (or at least known) temperature
coefficients".  For each part in the signal path, in all four bands, this script records its value, tolerance and
temperature coefficient with the coefficient's source, and works out what each costs in each band's magnitude and
phase: one part at the edge of its tolerance, one part over 1 C at the ends of its coefficient's range, the zone's
total drift at representative frequencies, and the Monte Carlo spread of in-band magnitude and phase.

The chain, per channel:
    NB7V52M Q / Q-bar (50 ohm back-terminated) -> output feed (100 nH, 330 nH || 680, 10 uH || 680 to +2V5_CML),
    loopback tap (20 ohm + 100 nF to the GTP receiver's 50 ohm), 10 nF C0G block -> ETC1-1-13 balun -> SW1 ->
    the band's row (sim/filters_bank.py) -> SW2 -> stub section (LS1-LS5 and the four printed stubs) -> 470 ohm
    detector tap (49.9 ohm at the LTC5582) -> PE43711 -> 10 dB pad -> PESD0402V05 -> SMA
Everything up to the PE43711 sits in the heated zone (PLAN.md section 4); the SMA slot cuts the zone off from the jacks.

Writes build/part_tempco.json (read by the full-path Monte Carlo) and prints sim/PARTS_STABILITY.md's tables.

    ~/.local/micromamba/envs/em/bin/python sim/parts_stability.py --inventory     the parts table only (fast)
    ~/.local/micromamba/envs/em/bin/python sim/parts_stability.py                 the whole audit
"""
import argparse
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import rfparts as rp  # noqa: E402
import filters as hb  # noqa: E402
import filters_bank as fb  # noqa: E402

BUILD = os.path.join(ROOT, "build")
OUT = os.path.join(BUILD, "part_tempco.json")

# =====================================================================================================================
# 1. Temperature coefficients and their sources
# =====================================================================================================================
# tc: nominal ppm/C (the value used for the "best estimate"), and [lo, hi] the range used for the bound.
TC = {
    "C0G": dict(tc=0.0, lo=-30.0, hi=30.0, published=True,
                source="Murata GRM/GJM C0G (EIA C0G, Murata code 5C): 0 +-30 ppm/C, -55 to 125 C (catalog, temperature "
                       "characteristics); the sign of a given part is unknown, so the nominal is 0"),
    "X7R": dict(tc=-800.0, lo=-2000.0, hi=500.0, published=False,
                source="Samsung CL05B (X7R): +-15 % over -55 to 125 C (EIA X7R); no curve for this part: the slope near "
                       "65 C is assumed -800 ppm/C, between -2000 and +500, plus DC-bias loss"),
    "LQW_ceramic": dict(tc=100.0, lo=25.0, hi=125.0, published=False,
                        source="Murata publishes no inductance temperature coefficient for LQW15AN/LQW18AN (their specs give "
                               "pass/fail change limits only). Assumed from Coilcraft's published TCL for its ceramic-core "
                               "0402HP/0603HP: +25 to +125 ppm/C (filters.py used +100)"),
    "LQW18CN": dict(tc=100.0, lo=25.0, hi=150.0, published=False,
                    source="LQW18CN is wire-wound on a ferrite core (distributor listings); Murata publishes no coefficient. "
                           "Assumed from Coilcraft's ferrite-core 0402DF: +25 to +150 ppm/C"),
    "LQH2MC": dict(tc=300.0, lo=-500.0, hi=1000.0, published=False,
                   source="LQH2MC: NiZn ferrite drum; Murata publishes no coefficient. Assumed +300 ppm/C, -500 to +1000 "
                          "(a wide guess: an open-path drum dilutes the ferrite's own coefficient)"),
    "thick_film": dict(tc=0.0, lo=-100.0, hi=100.0, published=True,
                       source="UniOhm 0402WGF / FOJAN FRC0402 thick film: +-100 ppm/C (JLCPCB listing; maker's data sheet)"),
    "thin_film_25": dict(tc=0.0, lo=-25.0, hi=25.0, published=True,
                         source="Yageo RT0402 / Panasonic ERA-2AEB / Viking AR02 / Ever Ohms PTFR thin film: +-25 ppm/C "
                                "(JLCPCB listing; maker's data sheet)"),
    "thin_film_10": dict(tc=0.0, lo=-10.0, hi=10.0, published=True,
                         source="Ever Ohms PTFR0402B...N9 thin film: +-10 ppm/C (JLCPCB listing)"),
    "laminate_er": dict(tc=150.0, lo=50.0, hi=400.0, published=False,
                        source="JLC04161H-7628 (FR-4): JLCPCB publishes er 4.4 (4.6 at 1 MHz) and no temperature "
                               "coefficient. Assumed +150 ppm/C, +50 to +400 (RO4350B is +50; Rogers calls 150 high)"),
    "laminate_cte": dict(tc=14.0, lo=12.0, hi=18.0, published=False,
                         source="FR-4 x-y expansion, typically 12-18 ppm/C (not published for JLC04161H-7628); it lengthens "
                                "the lines and stubs"),
    "ptfe": dict(tc=-150.0, lo=-400.0, hi=0.0, published=False,
                 source="SMA (BWSMA-KWE-Z001): PTFE dielectric, no published figure. PTFE's er falls with temperature "
                        "(about -350 ppm/C near room, with its 19 C transition) and brass expands +19 ppm/C: electrical "
                        "length assumed -150 ppm/C, -400 to 0"),
}

# Devices with coefficients in dB, from their data sheets' figures
ADRF5040_TC = dict(source="ADRF5040 data sheet Rev. B, figure 12 (insertion loss at -40/25/85/105 C): +0.0017 dB/C at "
                          "10 MHz to +0.0025 dB/C at 2 GHz per switch (25 to 85 C); filters_bank.py's model follows it. "
                          "Phase against temperature: not published",
                   il_db_per_c={"0.01 GHz": 0.0017, "1 GHz": 0.0021, "2 GHz": 0.0023, "4 GHz": 0.0026})
PE43711_TC = dict(source="PE43711 data sheet DOC-84940-8.01, page 12 figure 6 (insertion loss, 0 dB state, -40/25/85/105 "
                         "C): +0.0025 dB/C near DC, +0.0037 at 1 GHz, +0.0042 at 2 GHz (25 to 85 C); page 14 figure 13: "
                         "attenuation error at 900 MHz moves about -0.003 dB/C at 16 dB; figure 12: relative phase of the "
                         "31.75 dB state moves -0.004 deg/C at 0.9 GHz. The 0 dB state's phase against temperature: not "
                         "published (assumed +-0.005 deg/C per GHz)",
                  il_db_per_c=[(0.0, 0.0025), (1e9, 0.0037), (2e9, 0.0042), (6e9, 0.0045)],
                  il_db=[(0.0, 1.0), (1e9, 1.2), (2e9, 1.45)], il_max_db_1ghz=1.5)
ETC_TC = dict(source="ETC1-1-13 data sheet (MACOM, rev V12): -55 to +85 C; 'full temperature plots available on request' -- "
                     "nothing published. Assumed +-0.001 dB/C and +-0.01 deg/C below 1.5 GHz, +-0.003 dB/C below 30 MHz "
                     "(its ferrite sets the low-frequency corner, 4.5 MHz); measure it",
              mag_db_per_c_bound=0.001, mag_db_per_c_bound_lf=0.003, phase_deg_per_c_bound=0.01)
ESD_TC = dict(source="PESD0402V05: 0.05 pF typical; no temperature figure published. Assumed +-1000 ppm/C of its 0.05 pF "
                     "(it makes no difference at that size)")
NB7V52M_NOTE = ("NB7V52M output swing (VOUTPP 300 min / 400 typ mV) and its 45-55 ohm back termination (data sheet table 5): "
                "no temperature coefficient published; it sets the level before any filter part and is what the "
                "LTC5582 detectors and the lab calibration track. Not a passive part; listed, not simulated")


# =====================================================================================================================
# 2. The parts outside the bank, as fitted on the schematic (gen/parts.py, read only)
# =====================================================================================================================
def tol_rel_of(e):
    return e.get("tol_rel", hb.tol_of(e["name"][0], e["value"], e["tol"]))


OUTSIDE = [   # stage, role, value, unit, tol text, tol_rel, tc key, mpn, lcsc, stock, package, in zone
    ("feed", "feed stage 1 (Q and Q-bar each), 100 nH", 100e-9, "H", "+-2 %", 0.02, "LQW_ceramic", "LQW18ANR10G00D", "C98088", 35379, "0603", True),
    ("feed", "feed stage 2, 330 nH", 330e-9, "H", "+-2 %", 0.02, "LQW_ceramic", "LQW18ANR33G00D", "C162651", 19132, "0603", True),
    ("feed", "stage 2 damper, 680 ohm", 680.0, "ohm", "+-1 %", 0.01, "thick_film", "0402WGF6800TCE", "C25130", 372738, "0402", True),
    ("feed", "feed stage 3, 10 uH", 10e-6, "H", "+-10 %", 0.10, "LQH2MC", "LQH2MCN100K02L", "C91613", 5291, "0806", True),
    ("feed", "stage 3 damper, 680 ohm", 680.0, "ohm", "+-1 %", 0.01, "thick_film", "0402WGF6800TCE", "C25130", 372738, "0402", True),
    ("block", "DC block, output to balun (Q and Q-bar), 10 nF C0G", 10e-9, "F", "+-5 %", 0.05, "C0G", "GRM1555C1H103JE01D", "C22400107", 36152, "0402", True),
    ("loopback", "loopback tap (Q and Q-bar), 20 ohm", 20.0, "ohm", "+-1 %", 0.01, "thick_film", "0402WGF200JTCE", "C25089", 354290, "0402", True),
    ("loopback", "loopback AC coupling, 100 nF X7R", 100e-9, "F", "+-10 %", 0.10, "X7R", "CL05B104KO5NNNC", "C1525", 32969673, "0402", True),
    ("balun", "balun ETC1-1-13 (1:1 transmission line)", None, "", "IL 0.32 dB below 1 GHz (typ)", None, "ETC", "ETC1-1-13TR", "C2834808", 1524, "SMD-5P", True),
    ("tap", "detector tap series, 470 ohm", 470.0, "ohm", "+-1 %", 0.01, "thick_film", "0402WGF4700TCE", "C25117", 2254636, "0402", True),
    ("tap", "detector termination, 49.9 ohm", 49.9, "ohm", "+-1 %", 0.01, "thick_film", "0402WGF499JTCE", "C25120", 1192379, "0402", True),
    ("dsa", "PE43711 step attenuator (0 dB state)", None, "", "IL 1.3 typ / 1.5 max dB to 1 GHz", None, "PE43711", "PE43711B-Z", "C470929", 1072, "QFN-24", True),
    ("pad", "10 dB pad, shunt arm, 95.3 ohm (two)", 95.3, "ohm", "+-1 %", 0.01, "thick_film", "FRC0402F95R3TS", "C5154018", 28178, "0402", True),
    ("pad", "10 dB pad, series arm, 71.5 ohm", 71.5, "ohm", "+-1 %", 0.01, "thick_film", "FRC0402F71R5TS", "C2998146", 45596, "0402", True),
    ("esd", "ESD diode PESD0402V05, 0.05 pF", 0.05e-12, "F", "typical only", 0.5, "ESD", "PESD0402V05", "C19626254", 258474, "0402", True),
    ("sma", "SMA jack BWSMA-KWE-Z001 (PTFE)", None, "", "", None, "ptfe", "BWSMA-KWE-Z001", "C496551", 126391, "THT", False),
]
# The tighter parts this audit proposes (section 5 of PARTS_STABILITY.md); swapped in by --tight
TIGHT_OUTSIDE = {
    "detector tap series, 470 ohm": (470.0, "+-0.1 %", 0.001, "thin_film_10", "PTFR0402B470RN9", "C351698", 6861),
    "detector termination, 49.9 ohm": (49.9, "+-0.1 %", 0.001, "thin_film_25", "ERA2AEB49R9X", "C490832", 14319),
    "10 dB pad, shunt arm, 95.3 ohm (two)": (100.0, "+-0.1 %", 0.001, "thin_film_25", "RT0402BRD07100RL", "C705627", 296153),
    "10 dB pad, series arm, 71.5 ohm": (75.0, "+-0.1 %", 0.001, "thin_film_25", "RT0402BRD0775RL", "C705639", 16323),
}


def outside_parts(tight=False):
    out = []
    for stage, role, v, unit, tol, tr, tck, mpn, lcsc, st, pkg, zone in OUTSIDE:
        if tight and role in TIGHT_OUTSIDE:
            v, tol, tr, tck, mpn, lcsc, st = TIGHT_OUTSIDE[role]
            role = role.replace("95.3 ohm", "100 ohm").replace("71.5 ohm", "75 ohm")
        e = dict(stage=stage, role=role, value=v, unit=unit, tol=tol, tol_rel=tr, mpn=mpn, lcsc=lcsc, stock=st,
                 package=pkg, in_zone=zone)
        if tck in TC:
            e.update(tc_ppm_per_c=TC[tck]["tc"], tc_ppm_range=[TC[tck]["lo"], TC[tck]["hi"]],
                     tc_published=TC[tck]["published"], tc_source=TC[tck]["source"])
        elif tck == "ETC":
            e.update(tc_db_per_c_bound=ETC_TC["mag_db_per_c_bound"], tc_db_per_c_bound_below_30mhz=ETC_TC["mag_db_per_c_bound_lf"],
                     tc_deg_per_c_bound=ETC_TC["phase_deg_per_c_bound"], tc_published=False, tc_source=ETC_TC["source"])
        elif tck == "PE43711":
            e.update(il_db_per_c=[[f, v2] for f, v2 in PE43711_TC["il_db_per_c"]], tc_published=True, tc_source=PE43711_TC["source"])
        elif tck == "ESD":
            e.update(tc_ppm_per_c=0.0, tc_ppm_range=[-1000.0, 1000.0], tc_published=False, tc_source=ESD_TC["source"])
        out.append(e)
    return out


def family_tc(e):
    """The coefficient key for a bank part."""
    if e["name"][0] == "C":
        return "C0G"
    fam = e.get("family") or ""
    if fam == "LQW18CN" or e.get("mpn", "").startswith("LQW18CN"):
        return "LQW18CN"
    return "LQW_ceramic"


def bank_parts(bank):
    out = {}
    for b, x in bank["bands"].items():
        steps = [tuple(s) for s in x["ladder"]]
        rows = []
        for e in x["fitted"]:
            k = family_tc(e)
            rows.append(dict(name=e["name"], role=fb.role_of(steps, e["name"]), value=e["value"],
                             unit="H" if e["name"][0] == "L" else "F", tol=e["tol"], tol_text=fb.tol_text(e),
                             tol_rel=tol_rel_of(e), mpn=e["mpn"], lcsc=e["lcsc"], stock=e["stock"], package=e.get("package", "0402"),
                             tc_ppm_per_c=TC[k]["tc"], tc_ppm_range=[TC[k]["lo"], TC[k]["hi"]], tc_published=TC[k]["published"],
                             tc_key=k, in_zone=True))
        out[b] = rows
    st = []
    for e in bank["stubs"]["fitted"]:
        st.append(dict(name=e["name"], role="stub section series inductor", value=e["value"], unit="H", tol=e["tol"],
                       tol_text=fb.tol_text(e), tol_rel=e["tol_rel"], mpn=e["mpn"], lcsc=e["lcsc"], stock=e["stock"],
                       package=e["package"], tc_ppm_per_c=TC["LQW_ceramic"]["tc"],
                       tc_ppm_range=[TC["LQW_ceramic"]["lo"], TC["LQW_ceramic"]["hi"]], tc_published=False, tc_key="LQW_ceramic",
                       in_zone=True))
    return out, st


def inventory(bank, tight=False):
    bp, sp = bank_parts(bank)
    return dict(
        note="Every part from the flip-flop output to the jack, per channel (two channels double every count). Tolerances "
             "are the data sheets'; coefficients are ppm/C of the part's value unless given in dB/C. 'tc_ppm_range' is the "
             "range a Monte Carlo should draw from (uniform); 'tc_ppm_per_c' the best estimate. Unpublished figures are "
             "marked tc_published false, with the assumption in tc_source. Written by sim/parts_stability.py",
        zone=dict(set_point_c=fb.T_ZONE, hold_c=0.65,
                  inside="flip-flops to the PE43711, the pad and the ESD diode (PLAN.md section 4; docs/LAYOUT.md: the SMA "
                         "slot cuts the zone off from the jacks)", outside="the SMA jacks"),
        coefficients={k: dict(v) for k, v in TC.items()},
        flipflop=NB7V52M_NOTE,
        outside_bank=outside_parts(tight),
        switches=dict(part="ADRF5040BCPZ-R7", lcsc="C481900", stock=978, per_channel=2, il_tolerance_db=0.07,
                      il_tolerance_note="no spread published (typical curves only): +-0.07 dB assumed, as filters_bank.vary_sw",
                      **ADRF5040_TC),
        bank_ladders=bp,
        stub_section=dict(inductors=sp, stubs=dict(f_hz=bank["stubs"]["stub_f_hz"], length_mm=bank["stubs"]["stub_len_mm"],
                                                   z_ohm=bank["stubs"]["stub_z_ohm"], pitch_mm=bank["stubs"]["pitch_mm"])),
        laminate=dict(name="JLC04161H-7628 (FR-4)", er=4.4, er_range=[4.2, 4.7], tan_d=fb.TAN_D, h_mm=0.2104,
                      er_tc=TC["laminate_er"], cte_xy=TC["laminate_cte"],
                      note="er range is the project's (CLAUDE_PCB.md section 14), not JLCPCB's; the lines (CPWG 0.29/0.25 mm) "
                           "and the stubs follow it"),
    )


def write(d):
    os.makedirs(BUILD, exist_ok=True)
    json.dump(d, open(OUT, "w"), indent=1, default=float)
    print("wrote %s" % OUT)


# =====================================================================================================================
# 3. The chain as a circuit: node (feed, block, loopback tap), bank path, tail (tap, PE43711, pad, ESD, SMA)
# =====================================================================================================================
import bias_lb as BL  # noqa: E402

FEED = [("LQW18ANR10G00D", None), ("LQW18ANR33G00D", 680.0), ("LQH2MCN100K02L", 680.0)]
R_TAP_LOOP, C_TAP_LOOP, R_RX = 20.0, 100e-9, 50.0
Z_DET = 200.0                        # LTC5582 input, single-ended, below 1 GHz (data sheet: 220 - j63 ohm at 40 MHz)
SMA_MM, SMA_ER = 10.0, 2.1           # the jack's PTFE section, as a 50 ohm line
REP = {"hband": [320, 500, 750, 1000, 1250, 1450], "lowband": [10, 20, 50, 100, 150, 200, 250],
       "lband": [650, 800, 1000, 1200, 1400, 1800, 1950], "broad": [10, 30, 100, 300, 700, 1000, 1400, 1800, 1875]}


def nominal_state():
    return dict(lad=None, sec=None, board=dict(fb.BOARD_NOM), cn=fb.C_NODE, lv=fb.L_VIA, jit=None, sw1=None, sw2=None,
                dT_sw=0.0, node={}, tail={}, pe_dT=0.0, pe_unit_db=0.0, pe_ph=0.0, sma_dT=0.0, lam_dT=0.0, lam_tc=None)


def node_gain(f, st):
    """The flip-flop's output current into the node, to the balun's 25 ohm side (bias_lb.node, with each part scaled)."""
    sc = st["node"]
    w = 2 * np.pi * f
    z = np.zeros(len(f), complex)
    keys = [("L1", None), ("L2", "R2"), ("L3", "R3")]
    for i, ((name, r), (kl, kr)) in reversed(list(enumerate(zip(FEED, keys)))):
        zs = BL.PARTS[name][0].z(f, sc.get(kl, 1.0))
        if r:
            zs = 1 / (1 / zs + 1 / rp.Resistor(r * sc.get(kr, 1.0)).z(f))
        z = z + zs
        if i > 0:
            z = 1 / (1 / z + 1j * w * BL.C_PAD)
    zb = rp.Capacitor(10e-9 * sc.get("Cb", 1.0), esl=0.30e-9, tand=1e-3).z(f) + 25.0
    zt = rp.Resistor(R_TAP_LOOP * sc.get("Rt", 1.0)).z(f) + rp.Capacitor(C_TAP_LOOP * sc.get("Ct", 1.0), esl=0.30e-9, tand=0.025).z(f) + R_RX
    zn = 1 / (1 / 50.0 + 1 / z + 1 / zb + 1 / zt)
    return zn * 25.0 / zb


def tail_abcd2(f, st, pad_vals):
    """After the stub section: the detector tap, the PE43711 (0 dB), the 10 dB pad, the ESD diode, the SMA."""
    sc = st["tail"]
    w = 2 * np.pi * f
    z49 = rp.Resistor(49.9 * sc.get("R49", 1.0)).z(f)
    ztap = rp.Resistor(470.0 * sc.get("R470", 1.0)).z(f) + 1 / (1 / z49 + 1 / Z_DET)
    il = np.interp(f, [x for x, _ in PE43711_TC["il_db"]], [y for _, y in PE43711_TC["il_db"]])
    il_tc = np.interp(f, [x for x, _ in PE43711_TC["il_db_per_c"]], [y for _, y in PE43711_TC["il_db_per_c"]])
    a = 10 ** (-(il + il_tc * st["pe_dT"] + st["pe_unit_db"]) / 20) * np.exp(1j * np.radians(st["pe_ph"] * f / 1e9))
    zero = np.zeros(len(f), complex)
    pe = fb.s_to_abcd(zero, a, a, zero)
    rsh1, rse, rsh2 = pad_vals
    pad = [rp.shunt(1 / rp.Resistor(rsh1 * sc.get("Rsh1", 1.0)).z(f)), rp.series(rp.Resistor(rse * sc.get("Rse", 1.0)).z(f)),
           rp.shunt(1 / rp.Resistor(rsh2 * sc.get("Rsh2", 1.0)).z(f))]
    esd = rp.shunt(1j * w * 0.05e-12 * sc.get("Cesd", 1.0))
    tl = TC["ptfe"]
    sma = rp.tline(f, 50.0, SMA_MM * 1e-3, SMA_ER * (1 + 2 * tl["tc"] * 1e-6 * st["sma_dT"]))
    return rp.cascade(rp.shunt(1 / ztap), pe, *pad, esd, sma)


class Chain:
    def __init__(self, bank, tight_outside=False):
        self.bank = bank
        self.fitted = {b: [dict(e, tol_rel=tol_rel_of(e)) for e in x["fitted"]] for b, x in bank["bands"].items()}
        self.lens = {b: bank["geometry"]["rows"][b]["ladder_mm"] for b in fb.BANDS}
        self.d = bank["geometry"]["d_mm"]
        self.pad = (100.0, 75.0, 100.0) if tight_outside else (95.3, 71.5, 95.3)
        self.tight = tight_outside
        self._nodenom = {}

    def board_T(self, st):
        """The board at the laminate's temperature offset: er x (1 + TCDk dT) and the lengths' expansion, the latter as
        an equivalent er change (eeff moves 0.89 x er's; phase goes as length x sqrt(eeff))."""
        b = dict(st["board"])
        if st["lam_dT"]:
            tck = st["lam_tc"] or (TC["laminate_er"]["tc"], TC["laminate_cte"]["tc"])
            b["er"] *= 1 + (tck[0] + 2 * tck[1] / 0.89) * 1e-6 * st["lam_dT"]
        return b

    def s21(self, band, f, st):
        B = fb.BANDS[band]
        vals = {e["name"]: e["value"] for e in self.fitted[band]}
        models = fb.models_for(B, self.fitted[band])
        lad = fb.ladder_abcd(f, B["steps"], vals, models, st["lad"], st["cn"], st["lv"], st["jit"])
        b = self.board_T(st)
        m = fb.path_abcd(f, band, lad, self.d, self.lens[band], st["sw1"], st["sw2"], b, True, fb.T_ZONE + st["dT_sw"],
                         dict(scales=st["sec"], pad=st["cn"] / fb.C_NODE))
        s21 = rp.s_params(rp.cascade(m, tail_abcd2(f, st, self.pad)))[1]
        key = (band, len(f), float(f[0]), float(f[-1]))
        if key not in self._nodenom:
            self._nodenom[key] = node_gain(f, nominal_state())
        return s21 * node_gain(f, st) / self._nodenom[key]


def passband_f(band):
    B = fb.BANDS[band]
    sel = np.zeros(len(fb.F), bool)
    for lo, hi in B["mean_bands"]:
        sel |= (fb.F >= lo) & (fb.F <= hi)
    return np.unique(np.concatenate([fb.F[sel][::2], np.array(REP[band], float) * 1e6]))


# =====================================================================================================================
# 4. Sensitivities: each part at the edge of its tolerance, and per degree C at the ends of its coefficient's range
# =====================================================================================================================
def params_for(chain, band):
    """(key, label, group, tol_rel, (tc_lo, tc_nom, tc_hi) ppm/C or None, setter(st, x))."""
    out = []
    for e in chain.fitted[band]:
        k = family_tc(e)
        out.append(("lad:" + e["name"], "%s %s %s" % (e["name"], fb.fmt_v(e), e["mpn"]), "ladder", e["tol_rel"],
                    (TC[k]["lo"], TC[k]["tc"], TC[k]["hi"]), (lambda st, x, n=e["name"]: st.__setitem__("lad", {n: 1 + x}))))
    for e in fb.STUB_PARTS:
        k = "LQW_ceramic"
        out.append(("sec:" + e["name"], "%s %s %s" % (e["name"], fb.fmt_v(e), e["mpn"]), "stub section", e["tol_rel"],
                    (TC[k]["lo"], TC[k]["tc"], TC[k]["hi"]), (lambda st, x, n=e["name"]: st.__setitem__("sec", {n: 1 + x}))))
    node = [("L1", "feed 100 nH LQW18ANR10G00D", 0.02, "LQW_ceramic"), ("L2", "feed 330 nH LQW18ANR33G00D", 0.02, "LQW_ceramic"),
            ("R2", "feed damper 680 ohm", 0.01, "thick_film"), ("L3", "feed 10 uH LQH2MCN100K02L", 0.10, "LQH2MC"),
            ("R3", "feed damper 680 ohm", 0.01, "thick_film"), ("Cb", "DC block 10 nF C0G", 0.05, "C0G"),
            ("Rt", "loopback tap 20 ohm", 0.01, "thick_film"), ("Ct", "loopback 100 nF X7R", 0.10, "X7R")]
    for k, lab, tr, tck in node:
        out.append(("node:" + k, lab, "output feed and blocks", tr, (TC[tck]["lo"], TC[tck]["tc"], TC[tck]["hi"]),
                    (lambda st, x, k=k: st.__setitem__("node", {k: 1 + x}))))
    tf = "thin_film_25" if chain.tight else "thick_film"
    tf470 = "thin_film_10" if chain.tight else "thick_film"
    trr = 0.001 if chain.tight else 0.01
    tail = [("R470", "detector tap 470 ohm", trr, tf470), ("R49", "detector termination 49.9 ohm", trr, tf),
            ("Rsh1", "pad shunt %.1f ohm (input)" % chain.pad[0], trr, tf), ("Rse", "pad series %.1f ohm" % chain.pad[1], trr, tf),
            ("Rsh2", "pad shunt %.1f ohm (output)" % chain.pad[2], trr, tf), ("Cesd", "ESD diode 0.05 pF", 0.5, "ESD")]
    for k, lab, tr, tck in tail:
        rng_ = (TC[tck]["lo"], TC[tck]["tc"], TC[tck]["hi"]) if tck in TC else (-1000.0, 0.0, 1000.0)
        out.append(("tail:" + k, lab, "tap, pad, ESD", tr, rng_, (lambda st, x, k=k: st.__setitem__("tail", {k: 1 + x}))))
    return out


def dmag_dphase(a, b):
    r = b / a
    return rp.db(r), np.degrees(np.angle(r))


def sensitivities(chain, band):
    f = passband_f(band)
    base = chain.s21(band, f, nominal_state())
    rep_idx = [int(np.argmin(abs(f - x * 1e6))) for x in REP[band]]
    rows = []
    for key, lab, grp, tr, tcr, setter in params_for(chain, band):
        st = nominal_state()
        setter(st, tr)
        dm, dp = dmag_dphase(base, chain.s21(band, f, st))
        st = nominal_state()
        setter(st, 1e-3)                                   # a 1000 ppm step: the per-ppm slope, linear
        sm, sp = dmag_dphase(base, chain.s21(band, f, st))
        sm, sp = sm / 1e3, sp / 1e3                        # per ppm
        lo, nom, hi = tcr
        rows.append(dict(key=key, part=lab, group=grp, tol_rel=tr, tc_ppm=[lo, nom, hi],
                         tol_mag_db=float(np.abs(dm).max()), tol_phase_deg=float(np.abs(dp).max()),
                         per_c_mag_db_nom=[float(sm[i] * nom) for i in rep_idx],
                         per_c_phase_deg_nom=[float(sp[i] * nom) for i in rep_idx],
                         per_c_mag_db_bound=[float(max(abs(sm[i] * lo), abs(sm[i] * hi))) for i in rep_idx],
                         per_c_phase_deg_bound=[float(max(abs(sp[i] * lo), abs(sp[i] * hi))) for i in rep_idx],
                         per_c_mag_db_bound_max=float(np.max(np.maximum(abs(sm * lo), abs(sm * hi)))),
                         per_c_phase_deg_bound_max=float(np.max(np.maximum(abs(sp * lo), abs(sp * hi))))))
    # the devices and the board, per degree C
    specials = []
    st = nominal_state(); st["dT_sw"] = 1.0
    sm, sp = dmag_dphase(base, chain.s21(band, f, st))
    specials.append(("switches (2 x ADRF5040), data-sheet curve", sm, sp, 0.3))   # their figure +-30 %
    st = nominal_state(); st["pe_dT"] = 1.0
    sm, sp = dmag_dphase(base, chain.s21(band, f, st))
    specials.append(("PE43711 (0 dB state), figure 6", sm, sp + 0.005 * f / 1e9 * 0, 0.2))
    for lab, tck in (("laminate er and expansion (lines, stubs), assumed", None),):
        lo_t = (TC["laminate_er"]["lo"], TC["laminate_cte"]["lo"])
        hi_t = (TC["laminate_er"]["hi"], TC["laminate_cte"]["hi"])
        res = []
        for tc in (lo_t, None, hi_t):
            st = nominal_state(); st["lam_dT"] = 1.0; st["lam_tc"] = tc
            res.append(dmag_dphase(base, chain.s21(band, f, st)))
        specials.append((lab, res[1][0], res[1][1], (res[0], res[2])))
    dev = []
    for lab, sm, sp, unc in specials:
        if isinstance(unc, tuple):
            bm = np.maximum(abs(unc[0][0]), abs(unc[1][0]))
            bp = np.maximum(abs(unc[0][1]), abs(unc[1][1]))
        else:
            bm = abs(sm) * (1 + unc)
            bp = abs(sp) * (1 + unc)
        if lab.startswith("PE43711"):
            bp = bp + 0.005 * f / 1e9                       # its 0 dB state's phase: unpublished, +-0.005 deg/C per GHz
        dev.append(dict(key="dev:" + lab.split()[0], part=lab, group="devices and board",
                        per_c_mag_db_nom=[float(sm[i]) for i in rep_idx], per_c_phase_deg_nom=[float(sp[i]) for i in rep_idx],
                        per_c_mag_db_bound=[float(bm[i]) for i in rep_idx], per_c_phase_deg_bound=[float(bp[i]) for i in rep_idx],
                        per_c_mag_db_bound_max=float(bm.max()), per_c_phase_deg_bound_max=float(bp.max())))
    # the balun: nothing published; its assumed bound
    bm = np.where(f < 30e6, ETC_TC["mag_db_per_c_bound_lf"], ETC_TC["mag_db_per_c_bound"])
    bp = np.full(len(f), ETC_TC["phase_deg_per_c_bound"])
    dev.append(dict(key="dev:balun", part="ETC1-1-13 balun (unpublished, assumed bound)", group="devices and board",
                    per_c_mag_db_nom=[0.0] * len(rep_idx), per_c_phase_deg_nom=[0.0] * len(rep_idx),
                    per_c_mag_db_bound=[float(bm[i]) for i in rep_idx], per_c_phase_deg_bound=[float(bp[i]) for i in rep_idx],
                    per_c_mag_db_bound_max=float(bm.max()), per_c_phase_deg_bound_max=float(bp.max())))
    # outside the zone: the SMA, per degree C of the air
    st = nominal_state(); st["sma_dT"] = 1.0
    sm, sp = dmag_dphase(base, chain.s21(band, f, st))
    lo, nom, hi = TC["ptfe"]["lo"], TC["ptfe"]["tc"], TC["ptfe"]["hi"]
    sma = dict(key="out:sma", part="SMA jack (PTFE), per C of the air outside the zone",
               per_c_mag_db_nom=[float(sm[i]) for i in rep_idx], per_c_phase_deg_nom=[float(sp[i]) for i in rep_idx],
               per_c_phase_deg_bound=[float(abs(sp[i]) * max(abs(lo), abs(hi)) / abs(nom)) for i in rep_idx])
    return dict(f_rep_mhz=REP[band], parts=rows, devices=dev, outside_zone=[sma])


def zone_drift(sens):
    """Per degree C of the whole zone, at the representative frequencies: the best estimate (every coefficient at its
    nominal), the RSS of the bounds (independent signs) and the worst case (every bound adding)."""
    rows = sens["parts"] + sens["devices"]
    n = len(sens["f_rep_mhz"])
    out = {}
    for q in ("mag_db", "phase_deg"):
        nom = np.zeros(n)
        b2 = np.zeros(n)
        bw = np.zeros(n)
        for r in rows:
            nom += np.array(r["per_c_%s_nom" % q])
            bb = np.array(r["per_c_%s_bound" % q])
            b2 += bb ** 2
            bw += bb
        out[q] = dict(best=nom.tolist(), rss=np.sqrt(b2).tolist(), worst=bw.tolist())
    return out


# =====================================================================================================================
# 5. Monte Carlo spreads of in-band magnitude and phase, by source
# =====================================================================================================================
GROUPS = ["parts", "laminate", "etch", "copper", "mask", "pads and vias", "all"]
BOARD_GROUP = {"er": "laminate", "h_scale": "laminate", "tan_d": "laminate", "etch_mm": "etch", "t_cu_mm": "copper",
               "rough_um": "copper", "mask_t_gap_mm": "mask", "mask_er": "mask", "pad_board": "pads and vias",
               "via": "pads and vias"}
UNIT = dict(pe_db=0.2, balun_db=0.1)     # flat unit-to-unit spreads assumed: PE43711 1.3 typ / 1.5 max dB; balun unknown


def draw(chain, band, rng, group):
    st = nominal_state()
    if group in ("parts", "all"):
        st["lad"] = {e["name"]: 1 + rng.uniform(-1, 1) * e["tol_rel"] for e in chain.fitted[band]}
        st["sec"] = {e["name"]: 1 + rng.uniform(-1, 1) * e["tol_rel"] for e in fb.STUB_PARTS}
        st["sw1"], st["sw2"] = fb.vary_sw(rng), fb.vary_sw(rng)
        for key, lab, grp, tr, tcr, setter in params_for(chain, band):
            if key.startswith("node:") or key.startswith("tail:"):
                k = key.split(":")[1]
                st[key.split(":")[0]][k] = 1 + rng.uniform(-1, 1) * tr
        st["pe_unit_db"] = rng.uniform(-1, 1) * UNIT["pe_db"] + rng.uniform(-1, 1) * UNIT["balun_db"]
    b = fb.vary_board(rng)
    bd = dict(fb.BOARD_NOM)
    for k, v in b.items():
        if group == "all" or BOARD_GROUP.get(k) == group:
            bd[k] = v
    st["board"] = bd
    st["cn"] = fb.C_NODE * bd["pad_board"] / bd["h_scale"]
    st["lv"] = fb.L_VIA * bd["via"]
    if group in ("pads and vias", "all"):
        B = fb.BANDS[band]
        st["jit"] = rng.uniform(fb.BOARD["pad_node"]["lo"], fb.BOARD["pad_node"]["hi"], fb.n_nodes(B))
    return st


def spreads(chain, band, n=300, seed=7):
    f = passband_f(band)
    base = chain.s21(band, f, nominal_state())
    rep_idx = [int(np.argmin(abs(f - x * 1e6))) for x in REP[band]]
    out = {}
    for g in GROUPS:
        rng = np.random.default_rng(seed)
        M, P = [], []
        for _ in range(n if g == "all" else max(n // 2, 100)):
            dm, dp = dmag_dphase(base, chain.s21(band, f, draw(chain, band, rng, g)))
            M.append(dm)
            P.append(dp)
        M, P = np.array(M), np.array(P)
        r95 = lambda X: np.percentile(X, 97.5, axis=0) - np.percentile(X, 2.5, axis=0)
        # the shape: magnitude less its mean over the band (a flat offset is calibrated with the level)
        Ms = M - M.mean(axis=1, keepdims=True)
        mr, pr, msr = r95(M), r95(P), r95(Ms)
        out[g] = dict(mag_db_95=float(mr.max()), phase_deg_95=float(pr.max()), shape_db_95=float(msr.max()),
                      mag_db_95_rep=[float(mr[i]) for i in rep_idx], phase_deg_95_rep=[float(pr[i]) for i in rep_idx],
                      mag_db_std_max=float(M.std(axis=0).max()), phase_deg_std_max=float(P.std(axis=0).max()))
    return out


def audit(bank, tight_outside, n_mc=300):
    chain = Chain(bank, tight_outside)
    out = {}
    for band in fb.BANDS:
        sens = sensitivities(chain, band)
        out[band] = dict(sensitivity=sens, zone_drift=zone_drift(sens), spreads=spreads(chain, band, n_mc))
        print("  %s: done" % band, flush=True)
    return out


# =====================================================================================================================
# 6. Tables for PARTS_STABILITY.md
# =====================================================================================================================
def fmt_val(v, unit):
    if v is None:
        return "-"
    if unit == "H":
        return "%g nH" % round(v * 1e9, 3) if v < 1e-6 else "%g uH" % round(v * 1e6, 3)
    if unit == "F":
        return "%g pF" % round(v * 1e12, 3) if v < 1e-9 else "%g nF" % round(v * 1e9, 3)
    if unit == "ohm":
        return "%g ohm" % v
    return str(v)


def tc_text(e):
    if "tc_ppm_range" in e:
        lo, hi = e["tc_ppm_range"]
        t = "%+g to %+g ppm/C" % (lo, hi) if lo != -hi else "0 +-%g ppm/C" % hi
        return t + ("" if e.get("tc_published") else " (assumed)")
    if "il_db_per_c" in e:
        return "IL +0.0025 (DC) to +0.0042 (2 GHz) dB/C"
    if "tc_db_per_c_bound" in e:
        return "+-%g dB/C, +-%g deg/C (assumed)" % (e["tc_db_per_c_bound"], e["tc_deg_per_c_bound"])
    return "-"


def md(rows, head):
    return fb.md_table(rows, head)


def tables(path=OUT):
    d = json.load(open(path))
    print("## parts outside the bank\n")
    rows = [[e["stage"], e["role"], fmt_val(e["value"], e["unit"]), e["tol"], tc_text(e), e["mpn"], e["lcsc"], "{:,}".format(e["stock"]),
             "yes" if e["in_zone"] else "no"] for e in d["outside_bank"]]
    print(md(rows, ["stage", "part", "value", "tol.", "temp. coeff.", "part number", "LCSC", "stock", "in zone"]) + "\n")
    print("## stub section\n")
    rows = [[e["name"], fmt_val(e["value"], "H"), e["tol_text"], tc_text(e), e["mpn"], e["lcsc"], "{:,}".format(e["stock"])]
            for e in d["stub_section"]["inductors"]]
    print(md(rows, ["#", "value", "tol.", "temp. coeff.", "part number", "LCSC", "stock"]) + "\n")
    for b, lst in d["bank_ladders"].items():
        print("## ladder: %s\n" % b)
        rows = [[e["name"], e["role"], fmt_val(e["value"], e["unit"]), e["tol_text"], tc_text(e), e["mpn"], e["lcsc"],
                 "{:,}".format(e["stock"])] for e in lst]
        print(md(rows, ["#", "role", "value", "tol.", "temp. coeff.", "part number", "LCSC", "stock"]) + "\n")
    print("## board\n")
    rows = [[k, "%g" % v["nom"], "%g to %g" % (v["lo"], v["hi"]), v["src"]] for k, v in d["board"].items()]
    print(md(rows, ["parameter", "nominal", "range", "source"]) + "\n")
    for tag, key in (("as fitted now", "audit"), ("before tightening", "audit_before_tightening")):
        if key not in d:
            continue
        A = d[key]
        print("## %s: tolerance and per-degree effects, largest five per band\n" % tag)
        for b, x in A.items():
            ps_ = sorted(x["sensitivity"]["parts"], key=lambda r: -r["tol_mag_db"])[:5]
            rows = [[r["part"], "%.3f" % r["tol_mag_db"], "%.2f" % r["tol_phase_deg"], "%.5f" % r["per_c_mag_db_bound_max"],
                     "%.4f" % r["per_c_phase_deg_bound_max"]] for r in ps_]
            print("### %s\n" % b)
            print(md(rows, ["part (at its tolerance's edge)", "dB, worst in band", "deg", "dB/C bound", "deg/C bound"]) + "\n")
            dv = x["sensitivity"]["devices"]
            rows = [[r["part"], "%.5f" % r["per_c_mag_db_bound_max"], "%.4f" % r["per_c_phase_deg_bound_max"]] for r in dv]
            print(md(rows, ["device / board, per C", "dB/C bound, worst in band", "deg/C bound"]) + "\n")
        print("## %s: zone drift per degree C (best estimate / RSS / worst case)\n" % tag)
        for b, x in A.items():
            z = x["zone_drift"]
            fr = x["sensitivity"]["f_rep_mhz"]
            rows = [["%g" % fm, "%+.4f / %.4f / %.4f" % (z["mag_db"]["best"][i], z["mag_db"]["rss"][i], z["mag_db"]["worst"][i]),
                     "%+.3f / %.3f / %.3f" % (z["phase_deg"]["best"][i], z["phase_deg"]["rss"][i], z["phase_deg"]["worst"][i]),
                     "%.4f" % (0.65 * z["mag_db"]["worst"][i]), "%.3f" % (0.65 * z["phase_deg"]["worst"][i]),
                     "%.4f" % abs(x["sensitivity"]["outside_zone"][0]["per_c_phase_deg_nom"][i])]
                    for i, fm in enumerate(fr)]
            print("### %s\n" % b)
            print(md(rows, ["MHz", "dB/C", "deg/C", "+-0.65 C: dB (worst)", "deg (worst)", "SMA deg per C of air"]) + "\n")
        print("## %s: Monte Carlo 95 %% ranges, worst in band (magnitude dB / shape dB / phase deg)\n" % tag)
        rows = []
        for b, x in A.items():
            sp = x["spreads"]
            rows.append([b] + ["%.2f / %.2f / %.1f" % (sp[g]["mag_db_95"], sp[g]["shape_db_95"], sp[g]["phase_deg_95"]) for g in GROUPS])
        print(md(rows, ["band"] + GROUPS) + "\n")
        rows = []
        for b, x in A.items():
            sp = x["spreads"]
            fr = x["sensitivity"]["f_rep_mhz"]
            for g in ("parts", "all"):
                rows.append([b, g] + ["%.2f / %.1f" % (sp[g]["mag_db_95_rep"][i], sp[g]["phase_deg_95_rep"][i]) for i in range(len(fr))])
        print("at the representative frequencies (dB / deg), per band in order: " +
              "; ".join("%s %s MHz" % (b, ",".join("%g" % v for v in A[b]["sensitivity"]["f_rep_mhz"])) for b in A) + "\n")
        for r in rows:
            print("  " + " | ".join(r))
        print()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--inventory", action="store_true")
    ap.add_argument("--before", help="the bank's JSON before tightening (its parts, thick-film pad and tap)")
    ap.add_argument("--n", type=int, default=300)
    ap.add_argument("--tables", action="store_true")
    a = ap.parse_args()
    if a.tables:
        tables()
        sys.exit(0)
    bank = json.load(open(fb.OUT_JSON))
    tight = True                # the thin-film pad and detector tap are adopted (PARTS_STABILITY.md section 5)
    inv = inventory(bank, tight)
    if a.inventory:
        inv["status"] = "provisional: inventory only, no sensitivities yet"
        write(inv)
        sys.exit(0)
    inv["board"] = {k: dict(v) for k, v in fb.BOARD.items()}
    inv["board_note"] = bank.get("board_note")
    inv["representative_mhz"] = REP
    print("auditing the bank as fitted (%s) ..." % ("tight" if tight else "as before"))
    inv["audit"] = audit(bank, tight, a.n)
    if a.before:
        print("auditing the bank before tightening ...")
        inv["audit_before_tightening"] = audit(json.load(open(a.before)), False, a.n)
    inv["status"] = "final"
    write(inv)
