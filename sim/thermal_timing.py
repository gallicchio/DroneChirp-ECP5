#!/usr/bin/env python3
"""thermal_timing.py - the heated zone's lab-to-flight swing as timing drift (thermal agent 2, 2026-11-26).

The +-1.6 C acceptance stands in for a timing budget.  This puts the zone back in time: each timing-critical part's
delay tempco (ps/C: its data sheet, or the figures docs/gnss_timing/FRONTEND.md, sim/PATH_MODEL.md and
sim/power_paths.py use) times that part's own lab-to-flight temperature change (sim/thermal_layout.py's forward solve
of a layout, every case and model variant), summed along each timing path the calibration relies on, against a drift
budget per path (docs/THERMAL.md "Acceptance in time").

Each sum is a worst case: every tempco at its magnitude, every term adding (no part publishes a sign for its bound, so
none may cancel).  A path's drift in a case is  sum_k |tc_k| |T_k(flight) - T_k(lab)|.

The paths (both boards unless marked):
  P1  the chirp at the jack against REF IN (the lab calibration on the GPSDO's time): squarer, PLL, fan-out, the
      transmit flip-flop, the passive path (balun, band switches, the row, the attenuator).  Per channel and row.
  P2  the chirp against the GNSS samples (sampler A, FRONTEND.md 1.2/1.4): what the two do not share.  The transmit
      flip-flop's clock-to-Q against the sampler's aperture (measured in flight by the injection fold, FRONTEND.md 1.5),
      the fan-out's two outputs (DroneChirp-ECP5: and its second stage, U1401, on the samplers' side only), the passive
      path, and the lane's GNSS front end (four SAWs, four LNAs).  Lane 0 with channel A, lane 1 with B.
      P2f: the same with the fold, its term measured; P2: without it.
  P3  the data in the flip-flops' eye (the SerDes's reference against the flip-flops' clock): the REFCLK buffer
      (DroneChirp-ECP5: and the delay chip ahead of it) against the fan-out.  Past the margin the pattern slips a bit.
  P4  DroneChirp-ECP5's transmit monitor: its sampler's aperture and the second fan-out stage that clocks it.

    python3 sim/thermal_timing.py --show LAYOUT.json [--which 0] [--json OUT.json] [--variants nominal|search|all]
    python3 sim/thermal_timing.py --show placed            (build/placement.json, or $THERMAL_PLACEMENT)
    python3 sim/thermal_timing.py --tempcos                (the table, and the budgets)

After the paths, the TJ lines: the heater pass devices' junctions at their worst point, both heater strings, against
125 C (sim/thermal_passdev.py; THERMAL_POUR sets the drain pour, default 10 x 10 mm).

--level (Thermal agent T1, 2026-12-01; docs/THERMAL.md 12) adds the level paths, in dB, beside the timing paths:
  L   the output level at the jack, lab to flight, per channel and row: the sum over the level-setting parts of
      |dB/C| x that part's own temperature change (the transmit flip-flop's swing at its data-sheet BOUND, the tap
      switch, both band switches, the attenuator, the rest of the passive path) plus the +2V5_CML terms (the
      regulator's own drift where it sits, and the copper drop's tempco along the feed).
  Ls  the same with the flip-flop's swing at its sibling's published figure: every coefficient published or modelled.
  LM  the level monitor's own reading (the ADL5904 ahead of the attenuator).
  Lc  L after the swing term is corrected with the thermometer under each transmit flip-flop (an 0402 NTC on the
      bottom face, read by the 16-bit converter; the coordinator, 2026-12-01): what is left of it is the bound times
      (how far the thermometer's own change is from the flip-flop's, plus 0.1 C for the board's thickness).
Without --level every output is as it was.
--gate (implies --level) ends with the gate's verdict and exits 1 if it fails: P2f at or below its 4.6 ps and Ls at or
below 0.030 dB, each the worst over the variants (the coordinator, 2026-11-26 and 2026-12-01; docs/SIMULATION_PLAN.md 5).

The model is the layout file's own (its "model" record: each case's h and air, as searched), else thermal.CASES with
the lab fan.  --variants search (the default): the nominal and the file's --robust variants; all: --show's whole
sensitivity list.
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
import thermal_layout as TL   # noqa: E402
import thermal_passdev as PD   # noqa: E402  (the pass devices' Tj gate, docs/THERMAL.md 11)
TH = TL.TH

F_DEG = 1.5e9                  # phase is quoted at 1.5 GHz: 1 ps = 0.54 deg

# ---- delay tempcos, ps/C: (value, kind, source).  kind: "pub" a data sheet's typical, "bound" read from a data sheet's
# min/max limits over temperature (a bound, not a value), "proxy" a sibling part's published figure, "assumed",
# "model" this project's model.  Every one is used as a magnitude.
TEMPCO = {
    "LTC6957-1": (0.15, "pub", "datasheets/6957fb.pdf (LTC6957-1 table): dtPD/dT 0.15 ps/C at FILTB = H, FILTA = H, "
                               "the 10 MHz setting (0.10-0.11 at the others)"),
    "LMX2572": (2.5, "proxy", "unpublished; its sibling LMX2594 gives +2.5 ps/C REF to RFout (sim/consigned_parts/"
                              "lab_to_flight.py)"),
    "ADCLK944": (0.075, "pub", "datasheets/adclk944.pdf Table 2: tPD temperature coefficient 75 fs/C"),
    "NB7V52M": (1.2, "bound", "datasheets/nb7v52m.pdf Table 5: tPD 200 typ / 350 max ps over -40..85 C, no min: "
                              "(350 - 200) / 125 C (sim/power_paths.py); its sibling NBSG53A publishes 0.09 ps/C"),
    "LMK1D1204": (1.9, "bound", "datasheets/lmk1d1204.pdf 6.5: tPD 0.300-0.575 ns over -40..105 C and VDD +-5 %: "
                                "275 ps / 145 C, all of it charged to temperature (sim/power_paths.py)"),
    "MC100EP196B": (4.6, "pub", "datasheets/onsemi/mc100ep196b-d.pdf Table 11: SETMIN tPD 2500 / 2700 ps typ at 25 / "
                                "85 C (3.3 ps/C), and the D0 step 11 / 15 ps: at the eye's D of up to about 20 "
                                "(200 ps, one UI) +1.3 ps/C"),
    "SAW x4": (1.4, "assumed", "FRONTEND.md 2.8: four SAFFB1G56AC0F0A, 10 ns of group delay each (assumed), "
                               "-35 ppm/C (LiTaO3, assumed): the carrier-phase delay moves 1.4 ps/C"),
    "LNA x4": (0.14, "assumed", "FRONTEND.md 2.8: four BGA524N6 at about 0.035 ps/C each (SiGe, assumed)"),
    "passive": (0.3, "model", "sim/PATH_MODEL.md 5: the passive path per C of the zone, 95 % of the coefficient draws, "
                              "0.116 deg/C in the L band at about 1.2 GHz (0.27 ps/C; 0.13-0.18 in the high band and "
                              "broadband); the low band (row A, to 350 MHz) is 0.58 ps/C but 0.07 deg/C there"),
}

# ---- budgets, ps, lab to flight (docs/THERMAL.md "Acceptance in time": proposed, since FRONTEND.md states the terms at
# its +-0.92 C, not a thermal budget).  FRONTEND.md 4.2's worst-case sum is 30 ps against the target's 33 ps lower edge
# (RTK 1 cm): 3 ps of slack.
BUDGET = {
    "P1": (7.0, "the lab calibration's phase at the jack on the GPSDO's time: the 2.6-7 ps (1.4-3.8 deg at 1.5 GHz) the "
                "design has quoted lab to flight (sim/consigned_parts/README.md, docs/research/JACOBS_2026_REQUIREMENTS.md "
                "2.3); with GNSS the squarer, PLL and fan-out are common to the chirp and the samples and cancel"),
    "P2f": (4.6, "FRONTEND.md 4.2's in-zone terms at its +-0.92 C (front end 1.4, passive path 0.1, fan-out 0.1 ps) "
                 "plus the 3 ps of slack between its 30 ps worst-case sum and the 33 ps target"),
    "P2": (6.8, "P2f's 4.6 ps plus the flip-flop against the sampler's 2.2 ps thermal bound at +-0.92 C (FRONTEND.md "
                "1.4), for flights without the fold"),
    "P3": (None, "a third of the eye margin each side (21 ps at 5 Gb/s, sim/budget.py; 31.65 ps at 3.75 Gb/s on the pod's "
                 "copper as laid, sim/serdes_eye.py): the rest is "
                 "the rails' (power_paths.py: up to 27 %) and the FPGA's own SerDes outside the zone"),
    "P4": (1.5, "the monitor's own 1-2 ps (docs/THERMAL.md 3): its drift must not exceed what it measures to"),
}
# The pod's 31.65 ps (the coordinator, 2026-12-01): simulation agent S5's as-laid TX eye on RC2.1's copper, 63.3 ps of
# window for the flip-flop's clock edge (sim/serdes_eye.py: the routed channel's eye less the GTP's 0.30 UI of total
# jitter less 90 ps of setup and hold), so +-31.65 ps and a P3 target of 10.6 ps.  It was 43.0 (86 ps, sim/budget.py's
# pre-layout eye through 1 m of cable; a target of 14.3 ps).  The ECP5's +-21 ps is to be redone on its routed board.
EYE_MARGIN_PS = {"ecp5": 21.0, "pod": 31.65}

# ---- the level path (--level; Thermal agent T1, 2026-12-01; docs/review/STRATEGY_A.md A3 and A5) --------------------
LEVEL = bool(os.environ.get("THERMAL_LEVEL"))        # --level
DB_1E3 = 10 * math.log10(1.001)                      # 10^-3 in power: 0.0043 dB
NB_DB_PER_PCT = 0.03173        # NB7V52M swing against VCC: Table 4's typical chord (sim/consigned_parts/lab_to_flight.py)
CU_PER_C = 0.0034              # copper's resistance per C about 65 C (0.393 %/C at 20 C)
# +2V5_CML at the transmit flip-flops: the rail (V), each flip-flop's copper drop (mV; sim/pi's DC solve on the routed
# board), the regulator's worst drift (ppm/C of its own temperature: the TPS7A9401's I_NR/SS, 31.5 ppm/C typical over
# 25-40 C (build/power_paths.json "drift_per_c_ambient" tcr_0), plus the thin-film set resistor's 25 ppm/C limit).
# --cml-drop A,B replaces the drops (0,0: remote sense at the flip-flops, the pod's RC3).
CML = {
    "pod": dict(v=2.580, drop_mv={"A": 92.1, "B": 78.5}, reg_ppm=56.5,
                src="build/pi/dc_pod_fix21.json (RC2.1: U201 92.1 mV, U301 78.5 mV of copper)"),
    "ecp5": dict(v=2.517, drop_mv={"A": 21.7, "B": 15.2}, reg_ppm=56.5,
                 src="build/campaign/la10_k2/s2/gates/dc.json (U201 21.7 mV, U301 15.2 mV of copper)"),
}
CML_DROP = None                # --cml-drop: {"A": mV, "B": mV}
NTC_ALLOW_C = 0.1              # Lc: the allowance for the board's thickness between a flip-flop and the thermometer under
#                                it (the plate model has one temperature for both faces); the flip-flop's own power is
#                                constant, so its rise over the board is too
# ---- level coefficients, dB/C: (value, kind, source).  kind as TEMPCO's, and "measured" once board 1 has them (none
# is yet).  Every one is used as a magnitude.
LEVELCO = {
    "NB7V52M swing": (20 * math.log10(650.0 / 370.0) / 125.0, "bound",
                      "datasheets/nb7v52m.pdf Table 4: VOUTPP 370-650 mV at 2.5 V over -40..85 C and process, charged to "
                      "temperature: 4.89 dB / 125 C (sim/consigned_parts/lab_to_flight.py NB_SWING_BOUND)"),
    "NB7V52M swing, sibling": (abs(20 * math.log10(605.0 / 615.0)) / 110.0, "sibling",
                               "unpublished; its sibling NBSG53A's Table 10: VOUTPP 615 / 610 / 605 mV typ at -40 / 25 / "
                               "70 C, -0.0013 dB/C (sim/consigned_parts/README.md)"),
    "HD3SS3212": (0.021 * (8.0 - 5.0) / 125.0, "bound",
                  "the P28 tap switch in the level-setting node: 0.021 dB per ohm (50 // 25 // (20 + Ron + 49.9); "
                  "docs/review/STRATEGY_A.md A5) x RON 5 typ / 8 max ohm (datasheets/txt/hd3ss3212.txt 7.5), the 3 ohm "
                  "charged to 125 C"),
    "PE42540": (0.0012, "pub", "each band switch: +0.0010-0.0012 dB/C, its figure 6 (sim/consigned_parts/README.md row 6)"),
    "PE43711": (0.0038, "pub", "the attenuator: +0.0038 dB/C, its figure 6 (sim/PATH_MODEL.md 5; 0.0025-0.0042 over "
                               "frequency, sim/consigned_parts/README.md row 8)"),
    "passive rest": (0.0015 / 0.65, "model", "the balun, the row and the lines: 0.0015 dB over +-0.65 C (sim/"
                                             "consigned_parts/lab_to_flight.py 'rest of the passive path', from sim/"
                                             "PARTS_STABILITY.md 8); the balun's own tempco is unpublished"),
    "ADL5904": (0.4 / 125.0, "bound", "the level monitor: -0.2/+0.2 dB over -40..85 C at -15 dBm (datasheets/txt/"
                                      "adl5904.txt), charged to temperature; its tap is thin film (10-25 ppm/C)"),
}
# ---- the level gate, dB (the coordinator, 2026-12-01): Ls, worst over the variants.  LEVEL_BUDGET's Ls is its target.
LEVEL_GATE = {"Ls": (0.030, "the 0.03 dB lab to flight the README quotes and docs/research/JACOBS_2026_REQUIREMENTS.md "
                            "row 15 sets against 10^-3: Ls is the level if the swing behaves as its sibling does, so "
                            "this is the least that keeps the quoted figure true")}
# ---- budgets, dB, lab to flight (docs/THERMAL.md 12): L reported against its figure, Ls and LM targets
LEVEL_BUDGET = {
    "L": (0.030, "reported, not gated, until board 1 measures the swing's tempco: the 0.03 dB lab to flight the design "
                 "quotes (its in-zone terms at +-0.65 C: swing 0.0255, switches 0.0014, attenuator 0.0025, rest "
                 "0.0015 dB)"),
    "Ls": (0.013, "target (the gate is LEVEL_GATE's 0.030): the design's own published terms at +-0.65 C, 0.006 dB in "
                  "the zone and 0.006 dB of rail, three times 10^-3"),
    "LM": (0.0043, "10^-3: the monitor's own reading moves with its temperature, and it carries the flip-flop's level "
                   "from the lab into flight no better than this (it sits ahead of the attenuator)"),
    "Lc": (None, "reported beside L: what the thermometer under each transmit flip-flop buys, once board 1 has measured "
                 "the swing's tempco"),
}


def cml_coefs(bd=None):
    """The +2V5_CML terms' coefficients: {"regulator": dB per C of the regulator, "copper A"/"copper B": dB per C of the
    copper between the regulator and that flip-flop}."""
    c = CML[bd or board()]
    drop = CML_DROP or c["drop_mv"]
    db_per_mv = NB_DB_PER_PCT * 100.0 / (c["v"] * 1e3)
    out = {"regulator": (db_per_mv * c["v"] * 1e3 * c["reg_ppm"] * 1e-6, "bound",
                         "the TPS7A9401's drift where it sits, %.1f ppm/C worst (I_NR/SS typical curve plus the thin-film "
                         "set resistor's 25 ppm/C), through the swing's %.4f dB per %% of VCC" % (c["reg_ppm"], NB_DB_PER_PCT))}
    for ch in ("A", "B"):
        out["copper %s" % ch] = (db_per_mv * drop[ch] * CU_PER_C, "model",
                                 "%.1f mV of copper to the flip-flop (%s) x copper's %.2f %%/C, through the swing's "
                                 "%.4f dB per %% of VCC; the copper's temperature is the mean along a straight line "
                                 "from the regulator (assumed)" % (drop[ch], "--cml-drop" if CML_DROP else c["src"],
                                                                   100 * CU_PER_C, NB_DB_PER_PCT))
    return out


def level_coef(key):
    if key in LEVELCO:
        return LEVELCO[key]
    return cml_coefs()[key[len("+2V5_CML "):]]


def board():
    return "ecp5" if any(v.startswith("MC100EP196") for v in TH.VALUES.values()) else "pod"


def _refs(prefix, side=None):
    return sorted(r for r, v in TH.VALUES.items() if v.startswith(prefix) and r in TH.PLACE
                  and (side is None or TH.PLACE[r][3] == side))


def _lane(ref):
    return 0 if TH.PLACE[ref][0] < TL.O.W / 2 else 1


def parts():
    """The timing-critical parts: {name: [refs]} (a name's temperature is the mean over its refs' centres)."""
    out = {}
    nb = _refs("NB7V52")
    ff = {ch: min((r for r in nb if TH._channel(r) == ch), key=lambda r: abs(TH.PLACE[r][0] - TL.O.LINE_X[ch]))
          for ch in TL.O.LINE_X}
    samp = [r for r in nb if r not in ff.values() and TH.PLACE[r][3] == "F"]
    mon = [r for r in nb if TH.PLACE[r][3] == "B"]
    for ch, r in ff.items():
        out["TX flip-flop %s" % ch] = [r]
    for r in samp:
        out["GNSS sampler %d" % _lane(r)] = [r]
    if mon:
        out["monitor sampler"] = mon
    out["reference input"] = _refs("LTC6957")
    out["PLL"] = _refs("LMX2572")
    fan = sorted(_refs("ADCLK944"), key=lambda r: -TH.PLACE[r][1])      # the first stage nearest the PLL
    out["fan-out"] = fan[:1]
    if len(fan) > 1:
        out["fan-out, second stage"] = fan[1:]
    out["REFCLK buffer"] = _refs("LMK1D1204")
    if _refs("MC100EP196"):
        out["delay chip"] = _refs("MC100EP196")
    for lane in (0, 1):
        out["GNSS SAWs %d" % lane] = [r for r in _refs("SAFFB1G56") if _lane(r) == lane]
        out["GNSS LNAs %d" % lane] = [r for r in _refs("BGA524") if _lane(r) == lane]
    # each channel's passive path, per row: the balun, both band switches, the row's parts, the attenuator
    sw = {ch: [r for r in _refs("PE42540") if TH._channel(r) == ch and TH._band_switch(r)] if hasattr(TH, "_band_switch")
          else [r for r in _refs("PE42540") if TH._channel(r) == ch] for ch in TL.O.LINE_X}
    for (ch, band), rows in sorted(TH.ROWS.items()):
        out["passive %s.%s" % (ch, band)] = ([r for r in _refs("ETC1") if TH._channel(r) == ch] + sw[ch] + rows
                                             + [r for r in _refs("PE43711") if TH._channel(r) == ch])
    return {k: v for k, v in out.items() if v}


def paths(P):
    """[(path id, label, budget ps, [(term, tempco key, [part names])])]: a term's temperature change is the mean over
    its parts' (one part each, but the passive path's), counted as a magnitude."""
    out = []
    bd = board()
    rows = sorted(k for k in P if k.startswith("passive "))
    eye = BUDGET["P3"][0] if BUDGET["P3"][0] is not None else EYE_MARGIN_PS[bd] / 3.0
    for row in rows:
        ch = row.split()[1].split(".")[0]
        lane = 0 if ch == "A" else 1
        ff = "TX flip-flop %s" % ch
        out.append(("P1", "chirp vs REF IN, %s" % row[8:], BUDGET["P1"][0],
                    [("squarer", "LTC6957-1", ["reference input"]), ("PLL", "LMX2572", ["PLL"]),
                     ("fan-out", "ADCLK944", ["fan-out"]), ("flip-flop", "NB7V52M", [ff]),
                     ("passive path", "passive", [row])]))
        common = [("passive path", "passive", [row]), ("SAWs", "SAW x4", ["GNSS SAWs %d" % lane]),
                  ("LNAs", "LNA x4", ["GNSS LNAs %d" % lane]), ("fan-out skew", "ADCLK944", ["fan-out"])]
        if "fan-out, second stage" in P:
            common.append(("second fan-out", "ADCLK944", ["fan-out, second stage"]))
        out.append(("P2f", "chirp vs GNSS with the fold, %s, lane %d" % (row[8:], lane), BUDGET["P2f"][0], common))
        out.append(("P2", "chirp vs GNSS without the fold, %s, lane %d" % (row[8:], lane), BUDGET["P2"][0],
                    common + [("flip-flop", "NB7V52M", [ff]), ("sampler", "NB7V52M", ["GNSS sampler %d" % lane])]))
    for ch in sorted(TL.O.LINE_X):
        terms = [("REFCLK buffer", "LMK1D1204", ["REFCLK buffer"]), ("fan-out", "ADCLK944", ["fan-out"])]
        if "delay chip" in P:
            terms.insert(0, ("delay chip", "MC100EP196B", ["delay chip"]))
        out.append(("P3", "eye, channel %s (margin +-%.0f ps)" % (ch, EYE_MARGIN_PS[bd]), eye, terms))
    if "monitor sampler" in P:
        out.append(("P4", "transmit monitor", BUDGET["P4"][0],
                    [("monitor sampler", "NB7V52M", ["monitor sampler"]),
                     ("second fan-out", "ADCLK944", ["fan-out, second stage"])]))
    return out


def _solid(bx, by):
    """A board point on the plate (not in a slot or a cutaway, unless on a bridge)."""
    if any(TH.inside(by, bx, b[:4]) for b in TH.BRIDGES):
        return True
    return not any(TH.inside(by, bx, r) for r in TH.SLOTS + TH.NOT_BOARD)


def level_points():
    """The level-setting parts as board points: {name: [(x, y)]} (a name's temperature is the mean over its points)."""
    P = parts()
    out = {}

    def at(refs):
        return [tuple(TH.PLACE[r][:2]) for r in refs]
    reg = sorted({r for n, nodes in TH.NETS.items() if n == "+2V5_CML" or n.endswith("ISNS_CML") for r, _ in nodes
                  if TH.VALUES.get(r, "").startswith("TPS7A94") and r in TH.PLACE})
    if reg:
        out["CML regulator"] = at(reg[:1])
    for ch in sorted(TL.O.LINE_X):
        ff = P["TX flip-flop %s" % ch][0]
        out["flip-flop %s" % ch] = at([ff])
        # the thermometer under it: a placed part whose value names an NTC, or whose reference is THnnn, within 3 mm;
        # else the spot directly under the flip-flop on the bottom face (where it is to go)
        fx, fy = TH.PLACE[ff][:2]
        ntc = sorted((math.hypot(TH.PLACE[r][0] - fx, TH.PLACE[r][1] - fy), r) for r, v in TH.VALUES.items()
                     if r in TH.PLACE and ("NTC" in v.upper() or r.startswith("TH"))
                     and math.hypot(TH.PLACE[r][0] - fx, TH.PLACE[r][1] - fy) <= 3.0)
        out["NTC %s" % ch] = at([ntc[0][1]]) if ntc else [(fx, fy)]
        bal = [r for r in _refs("ETC1") if TH._channel(r) == ch]
        tap = sorted((r for r in _refs("HD3SS3212") if TH._channel(r) == ch),
                     key=lambda r: math.hypot(TH.PLACE[r][0] - TH.PLACE[bal[0]][0], TH.PLACE[r][1] - TH.PLACE[bal[0]][1]))
        if tap:
            out["tap switch %s" % ch] = at(tap[:1])
        sw = sorted((r for r in _refs("PE42540", "F") if TH._channel(r) == ch
                     and abs(TH.PLACE[r][0] - TL.O.LINE_X[ch]) < 6.0), key=lambda r: TH.PLACE[r][1])
        for k, r in enumerate(sw[:2]):
            out["band switch %s%d" % (ch, k + 1)] = at([r])
        out["attenuator %s" % ch] = at([r for r in _refs("PE43711") if TH._channel(r) == ch])
        det = sorted((r for r in _refs("ADL5904", "F") if TH._channel(r) == ch),
                     key=lambda r: abs(TH.PLACE[r][0] - TL.O.LINE_X[ch]))
        if det:
            out["detector %s" % ch] = at(det[:1])
        for (c2, band), rows in sorted(TH.ROWS.items()):
            if c2 == ch:
                out["rest %s.%s" % (ch, band)] = at(bal + rows)
        if reg:                                       # the feed: a straight line from the regulator, 1 mm steps
            (x0, y0), (x1, y1) = out["CML regulator"][0], out["flip-flop %s" % ch][0]
            n = max(2, int(math.hypot(x1 - x0, y1 - y0)))
            line = [(x0 + (x1 - x0) * k / n, y0 + (y1 - y0) * k / n) for k in range(n + 1)]
            out["CML copper %s" % ch] = [p for p in line if _solid(*p)]
    return {k: v for k, v in out.items() if v}


def level_paths(LP):
    """[(path id, label, budget dB, [(term, coefficient key, [point names])])], per channel and row."""
    out = []
    for name in sorted(k for k in LP if k.startswith("rest ")):
        chrow = name[5:]
        ch = chrow.split(".")[0]
        passive = [("tap switch", "HD3SS3212", ["tap switch %s" % ch])] if "tap switch %s" % ch in LP else []
        passive += [("band switch %d" % k, "PE42540", ["band switch %s%d" % (ch, k)]) for k in (1, 2)
                    if "band switch %s%d" % (ch, k) in LP]
        passive += [("attenuator", "PE43711", ["attenuator %s" % ch]), ("rest", "passive rest", [name])]
        supply = []
        if "CML regulator" in LP:
            supply = [("supply: regulator", "+2V5_CML regulator", ["CML regulator"]),
                      ("supply: copper", "+2V5_CML copper %s" % ch, ["CML copper %s" % ch])]
        ff = ["flip-flop %s" % ch]
        out.append(("L", "level at the jack, %s, swing at its bound" % chrow, LEVEL_BUDGET["L"][0],
                    [("swing", "NB7V52M swing", ff)] + supply + passive))
        out.append(("Ls", "level at the jack, %s, swing at its sibling's" % chrow, LEVEL_BUDGET["Ls"][0],
                    [("swing", "NB7V52M swing, sibling", ff)] + supply + passive))
        out.append(("Lc", "level at the jack, %s, swing corrected" % chrow, LEVEL_BUDGET["Lc"][0],
                    [("swing less its thermometer", "NB7V52M swing", ff + ["NTC %s" % ch])] + supply + passive))
    for ch in sorted(TL.O.LINE_X):
        if "detector %s" % ch in LP:
            out.append(("LM", "level monitor, channel %s" % ch, LEVEL_BUDGET["LM"][0],
                        [("detector", "ADL5904", ["detector %s" % ch])]))
    return out


def point_temps(T, LP):
    """Each level point set's temperature from a field (the mean over its points, each read at its cell)."""
    Tm = T.reshape(TL.NXM, TL.NYM)
    out = {}
    for name, pts in LP.items():
        out[name] = float(np.mean([Tm[int(np.argmin(np.abs(TL.XS - by))), int(np.argmin(np.abs(TL.YS - bx)))]
                                   for bx, by in pts]))
    return out


def level_drifts(LP, res):
    """Per level path, case and variant: the change (dB) and its terms."""
    out = []
    for pid, label, budget, terms in level_paths(LP):
        for vl, cases in res.items():
            lab = cases[TL.LAB]["ltemps"]
            for c, short in ((TL.WASH, "prop wash"), (TL.HOT, "hot day")):
                fl = cases[c]["ltemps"]
                tt = []
                for tname, key, names in terms:
                    if tname == "swing less its thermometer":      # Lc: the flip-flop's change less its thermometer's
                        dT = abs((fl[names[0]] - lab[names[0]]) - (fl[names[1]] - lab[names[1]])) + NTC_ALLOW_C
                    else:
                        dT = float(np.mean([fl[n] - lab[n] for n in names]))
                    tt.append((tname, key, round(dT, 3), round(abs(level_coef(key)[0] * dT), 5)))
                db = sum(t[3] for t in tt)
                out.append(dict(path=pid, label=label, budget_db=budget, variant=vl, case=short, db=round(db, 4),
                                x_1e3=round(db / DB_1E3, 2), frac=round(db / budget, 3) if budget else None, terms=tt))
    return out


def level_report(LP, res, lrows, rows):
    """The level paths beside the timing gate: the worst of each, and P2f, L and Ls for every variant."""
    lab_v = res["nominal"][TL.LAB]["ltemps"]
    print("level: 10^-3 in power is %.4f dB; each term |dB/C| x |flight - lab|, every term adding" % DB_1E3)
    print("%-28s %8s %9s %9s   (nominal; flight - lab, C)" % ("level part", "lab C", "wash", "hot"))
    for n in LP:
        if not n.startswith("rest "):
            print("%-28s %8.2f %+9.2f %+9.2f" % (n, lab_v[n], res["nominal"][TL.WASH]["ltemps"][n] - lab_v[n],
                                              res["nominal"][TL.HOT]["ltemps"][n] - lab_v[n]))
    worst = {}
    for r in lrows:
        for k in (r["path"], r["path"] + " " + r["label"].split(",")[1].split(".")[0].strip()[-1:]):
            if k not in worst or r["db"] > worst[k]["db"]:
                worst[k] = r
    nom = {}
    for r in lrows:
        if r["variant"] == "nominal" and (r["path"] not in nom or r["db"] > nom[r["path"]]["db"]):
            nom[r["path"]] = r
    print("%-5s %-44s %8s %8s %8s %8s   %s" % ("path", "worst of", "budget", "nominal", "worst", "of bud.",
                                                "where; terms (dT C, dB)"))
    for pid in ("L", "Lc", "Ls", "LM"):
        if pid not in worst:
            continue
        w, n = worst[pid], nom[pid]
        print("%-5s %-44s %8s %8.4f %8.4f %8s   %s, %s; %s" % (
            pid, w["label"][:44], ("%.3f" % w["budget_db"]) if w["budget_db"] else "-", n["db"], w["db"],
            ("%.0f%%" % (100 * w["frac"])) if w["frac"] is not None else "-", w["variant"], w["case"],
            ", ".join("%s %+.2f %.4f" % (t[0], t[2], t[3]) for t in w["terms"])))
    chans = sorted(TL.O.LINE_X)
    print("%-22s %7s  %s   (the worst over the rows and both flight cases; dB, and in units of 10^-3)" % (
        "variant", "P2f ps", "  ".join("%-16s %-16s %-16s" % ("L, channel " + c, "Lc, channel " + c, "Ls, channel " + c)
                                       for c in chans)))
    table = {}
    for vl in res:
        p2f = max(r["ps"] for r in rows if r["path"] == "P2f" and r["variant"] == vl)
        cells = {}
        for c in chans:
            for pid in ("L", "Lc", "Ls"):
                cells[pid + " " + c] = max(r["db"] for r in lrows if r["path"] == pid and r["variant"] == vl
                                           and r["label"].split(",")[1].strip().startswith(c + "."))
        table[vl] = dict(P2f_ps=p2f, **cells)
        print("%-22s %7.2f  %s" % (vl[:22], p2f, "  ".join(
            "%6.4f (%5.1f)   %6.4f (%5.1f)   %6.4f (%5.1f)  " % (
                cells["L " + c], cells["L " + c] / DB_1E3, cells["Lc " + c], cells["Lc " + c] / DB_1E3,
                cells["Ls " + c], cells["Ls " + c] / DB_1E3) for c in chans)))
    return worst, nom, table


# ----------------------------------------------------------------------------------------------------------------------
def part_temps(T, P):
    """Each timing part's temperature from a forward solve's field (thermal.py's frame: x along the board)."""
    Tm = T.reshape(TL.NXM, TL.NYM)
    out = {}
    for name, refs in P.items():
        v = []
        for r in refs:
            bx, by = TH.PLACE[r][:2]
            i = int(np.argmin(np.abs(TL.XS - by)))
            j = int(np.argmin(np.abs(TL.YS - bx)))
            v.append(Tm[i, j])
        out[name] = float(np.mean(v))
    return out


CAP_TOTAL = None                 # --cap-total W: the firmware's total cap, enforced (every group scaled down together)


def capped(el, nodes, tset, split, var, case, cap):
    """One case's field with the heaters' total held at `cap` as heater.c holds it: each group's power (the loops'
    steady state, thermal_layout.direct) scaled down by one factor when their sum exceeds it.  (T, P, scaled)"""
    r = TL.direct(el, nodes, tset, split, variant=var, cases=(case,))[case]
    P = np.array(r["P"], float)
    if P.sum() <= cap + 1e-9:
        return r["T"], P, False
    P = P * cap / P.sum()
    p = r["plate"]
    T = p.T0.copy()
    fr, fq, _, _ = TL.shares(P, split)
    lay = TL.Layout(el, [])
    for g in range(lay.ngroups()):
        qR = np.zeros(TL.NXM * TL.NYM)
        qQ = np.zeros(TL.NXM * TL.NYM)
        for kind, rot, I, J, gg in lay.el:
            if gg != g:
                continue
            v = TL.patch_vector(TL.KMAP[(kind, rot)], I, J)
            if kind == "R":
                qR += v / TL.N_R
            else:
                qQ += v
        T = T + fr[g] * p.solve(qR) + fq[g] * p.solve(qQ)
    return T, P, True


def evaluate(el, nodes, tset, split, variants):
    """{variant label: {case: {part: C}}} for the lab and both flight cases."""
    P = parts()
    LP = level_points() if LEVEL else None
    res = {}
    for label, var in variants:
        r = TL.direct(el, nodes, tset, split, variant=var)
        res[label] = {c: dict(temps=part_temps(r[c]["T"], P), P=[round(float(x), 3) for x in r[c]["P"]],
                              held=[k + 1 for k in r[c]["held"]]) for c in TL.CASES}
        if LEVEL:
            for c in TL.CASES:
                res[label][c]["ltemps"] = point_temps(r[c]["T"], LP)
        if CAP_TOTAL is not None:
            for c in TL.CASES:
                if sum(res[label][c]["P"]) > CAP_TOTAL + 1e-6:
                    T, Pc, _ = capped(el, nodes, tset, split, var, c, CAP_TOTAL)
                    res[label][c] = dict(temps=part_temps(T, P), P=[round(float(x), 3) for x in Pc],
                                         held=res[label][c]["held"] + ["total %.2f W" % CAP_TOTAL])
                    if LEVEL:
                        res[label][c]["ltemps"] = point_temps(T, LP)
    return P, res


def drifts(P, res):
    """Per path, case and variant: the drift (ps) and its terms."""
    PS = paths(P)
    out = []
    for pid, label, budget, terms in PS:
        for vl, cases in res.items():
            lab = cases[TL.LAB]["temps"]
            for c, short in ((TL.WASH, "prop wash"), (TL.HOT, "hot day")):
                fl = cases[c]["temps"]
                tt = []
                for tname, key, names in terms:
                    dT = float(np.mean([fl[n] - lab[n] for n in names]))
                    tt.append((tname, key, round(dT, 3), round(abs(TEMPCO[key][0] * dT), 3)))
                ps = sum(t[3] for t in tt)
                out.append(dict(path=pid, label=label, budget_ps=budget, variant=vl, case=short,
                                ps=round(ps, 2), deg_1g5=round(ps * 360 * F_DEG * 1e-12, 2),
                                frac=round(ps / budget, 3) if budget else None, terms=tt))
    return out


def summary(rows):
    """The worst of each path over its channels/rows, cases and variants."""
    best = {}
    for r in rows:
        k = r["path"]
        if k not in best or r["ps"] > best[k]["ps"]:
            best[k] = r
    return best


def report(P, res, rows, title):
    print("\n== %s" % title)
    lab_v = res["nominal"][TL.LAB]["temps"]
    print("%-28s %8s %9s %9s   (nominal; flight - lab, C)" % ("part", "lab C", "wash", "hot"))
    for n in P:
        if n.startswith("passive"):
            continue
        print("%-28s %8.2f %+9.2f %+9.2f" % (n, lab_v[n], res["nominal"][TL.WASH]["temps"][n] - lab_v[n],
                                          res["nominal"][TL.HOT]["temps"][n] - lab_v[n]))
    for n in sorted(k for k in P if k.startswith("passive")):
        print("%-28s %8.2f %+9.2f %+9.2f" % (n, lab_v[n], res["nominal"][TL.WASH]["temps"][n] - lab_v[n],
                                          res["nominal"][TL.HOT]["temps"][n] - lab_v[n]))
    for v, cases in res.items():
        held = {c.split(",")[1].strip(): cases[c]["held"] for c in TL.CASES if cases[c]["held"]}
        if held:
            print("  %s: loops held at a limit: %s" % (v, held))
    worst = summary(rows)
    nom = summary([r for r in rows if r["variant"] == "nominal"])
    print("%-5s %-44s %8s %8s %8s %8s   %s" % ("path", "worst of", "budget", "nominal", "worst", "of bud.", "where; terms (dT C, ps)"))
    for pid in ("P1", "P2f", "P2", "P3", "P4"):
        if pid not in worst:
            continue
        w, n = worst[pid], nom[pid]
        print("%-5s %-44s %8.2f %8.2f %8.2f %7.0f%%   %s, %s; %s" % (
            pid, w["label"][:44], w["budget_ps"], n["ps"], w["ps"], 100 * w["frac"], w["variant"], w["case"],
            ", ".join("%s %+.2f %.2f" % (t[0], t[2], t[3]) for t in w["terms"])))
    return worst, nom


def setup_model(d):
    """The layout file's own model (each case's inputs as searched) under every case and variant."""
    m = (d or {}).get("model")
    TL.BASE.clear()
    if not m:
        return "thermal.CASES (the lab fan; nominal h)"
    for name, vals in m["cases"].items():
        c = TL.LAB if name.startswith("lab") else name
        TL.BASE[c] = dict(vals)
    TL.H_SENS = m.get("h_sens", TL.H_SENS)
    return "the file's: " + "; ".join("%s h_zone %.2f h_rest %.0f" % (c.split(",")[1].strip(), v["h_zone"], v["h_rest"])
                                      for c, v in TL.BASE.items())


def variants_for(d, which):
    if which == "nominal":
        return [("nominal", {})]
    if which == "all":
        return TL.sensitivity_variants()
    labels = [lb for lb in (d or {}).get("robust", []) if lb != "nominal"] or \
        ["lab zone h -25 %", "lab zone h +25 %", "flight zone h -10 %", "flight zone h +10 %"]
    return [("nominal", {})] + [(lb, TL.variant_by_label(lb)) for lb in labels]


def run_layout(path, which=0, variants="search", tset=None, zone_h=None):
    if path == "placed":
        el = TL.placed_elems()
        ng = 1 + max(e[4] for e in el)
        snap_y = getattr(TL, "snap_y", TL.snap)           # (the pod's frame starts at y = 0)
        nodes = [(snap_y(TH.PLACE[r][1]), TL.snap(TH.PLACE[r][0])) for r in TL.SENSOR_REFS[:ng]]
        d, split, ts, title = None, "current", tset or 65.0, "placed (%s)" % os.path.relpath(TH.PLACEMENT, ROOT)
    else:
        d = json.load(open(path))
        lay, nodes = TL.layout_from_dict(d["layouts"][which])
        el, split, ts = lay.el, d.get("split", "current"), tset or d.get("tset", 65.0)
        title = "%s layout %d" % (os.path.relpath(path, ROOT), which + 1)
    model = setup_model(d)
    if zone_h:                                       # what-if: the cover's h over the zone, lab and flight
        hl, hf = zone_h
        for c in TL.CASES:
            TL.BASE[c] = dict(TL.BASE.get(c, {}), h_zone=hl if c == TL.LAB else hf)
        model += "; zone h %.2f / %.2f (--zone-h)" % (hl, hf)
    if d and d.get("p_total"):
        TL.P_TOTAL_CAP = d["p_total"]
    V = variants_for(d, variants)
    P, res = evaluate(el, nodes, ts, split, V)
    rows = drifts(P, res)
    worst, nom = report(P, res, rows, "%s; model %s; variants %s" % (title, model, [v for v, _ in V]))
    tj = PD.gate(el, nodes, ts)                      # the heater pass devices' junctions, both strings (nominal model)
    PD.report(tj)
    return _with_level(res, rows, dict(layout=title, model=model, variants=[v for v, _ in V], parts=P,
                temps={v: {c: x["temps"] for c, x in cs.items()} for v, cs in res.items()},
                powers={v: {c: x["P"] for c, x in cs.items()} for v, cs in res.items()},
                worst={k: v for k, v in worst.items()}, nominal={k: v for k, v in nom.items()}, tj=tj))


def _with_level(res, rows, out):
    """--level: the level paths' report, and their record in the layout's result."""
    if not LEVEL:
        return out
    LP = level_points()
    lrows = level_drifts(LP, res)
    worst, nom, table = level_report(LP, res, lrows, rows)
    out["level"] = dict(points=LP, temps={v: {c: x["ltemps"] for c, x in cs.items()} for v, cs in res.items()},
                        worst=worst, nominal=nom, by_variant=table)
    return out


def print_level():
    print("level coefficients (dB/C, used as magnitudes; 10^-3 in power is %.4f dB):" % DB_1E3)
    for k, (v, kind, src) in list(LEVELCO.items()) + [("+2V5_CML " + k, c) for k, c in cml_coefs().items()]:
        print("  %-22s %8.5f  %-7s %s" % (k, v, kind, src))
    print("level gate (dB, lab to flight, worst over the variants):")
    for k, (v, why) in LEVEL_GATE.items():
        print("  %-4s %.3f  %s" % (k, v, why))
    print("level targets and reported figures (dB, lab to flight):")
    for k, (v, why) in LEVEL_BUDGET.items():
        print("  %-4s %s  %s" % (k, ("%.4g" % v) if v else "-", why))


def print_tempcos():
    print("delay tempcos (ps/C, used as magnitudes):")
    for k, (v, kind, src) in TEMPCO.items():
        print("  %-12s %6.3f  %-7s %s" % (k, v, kind, src))
    print("budgets (ps, lab to flight; proposed):")
    for k, (v, why) in BUDGET.items():
        print("  %-4s %s  %s" % (k, ("%.1f" % v) if v else "margin/3 (%s)" % EYE_MARGIN_PS, why))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--show", nargs="+", help="layout files (or 'placed')")
    ap.add_argument("--which", type=int, default=0)
    ap.add_argument("--variants", choices=["nominal", "search", "all"], default="search")
    ap.add_argument("--tset", type=float)
    ap.add_argument("--json")
    ap.add_argument("--zone-h", metavar="LAB,FLIGHT", help="what-if: the cover's h over the zone (W/m2 K)")
    ap.add_argument("--cap-total", type=float, help="the heaters' total cap (W), enforced as the firmware does")
    ap.add_argument("--tempcos", action="store_true")
    ap.add_argument("--level", action="store_true", help="add the level paths L, Ls and LM (dB) beside the timing paths")
    ap.add_argument("--gate", action="store_true", help="the gate's verdict (P2f, and Ls with its 0.030 dB); exit 1 on a "
                                                        "failure; implies --level")
    ap.add_argument("--cml-drop", metavar="A,B", help="--level: +2V5_CML's copper drop to each transmit flip-flop, mV "
                                                      "(0,0: remote sense at the flip-flops)")
    a = ap.parse_args()
    global CAP_TOTAL, LEVEL, CML_DROP
    CAP_TOTAL = a.cap_total
    LEVEL = LEVEL or a.level or a.gate
    if a.cml_drop:
        CML_DROP = dict(zip("AB", (float(v) for v in a.cml_drop.split(","))))
    if a.tempcos or not a.show:
        print_tempcos()
        if LEVEL:
            print_level()
    out = []
    for f in a.show or []:
        out.append(run_layout(f, a.which, a.variants, a.tset,
                              tuple(float(v) for v in a.zone_h.split(",")) if a.zone_h else None))
    if a.json:
        os.makedirs(os.path.dirname(os.path.abspath(a.json)), exist_ok=True)
        rec = dict(board=board(), tempco=TEMPCO, budget=BUDGET, eye_margin_ps=EYE_MARGIN_PS, results=out)
        if LEVEL:
            rec.update(levelco=dict(LEVELCO, **{"+2V5_CML " + k: c for k, c in cml_coefs().items()}),
                       level_budget=LEVEL_BUDGET, db_1e3=DB_1E3)
        json.dump(rec, open(a.json, "w"), indent=1, default=float)
        print("wrote", a.json)
    if a.gate and out:
        ok = True
        for r in out:
            p2f, ls = r["worst"]["P2f"], r["level"]["worst"]["Ls"]
            v1, v2 = p2f["ps"] <= p2f["budget_ps"], ls["db"] <= LEVEL_GATE["Ls"][0]
            ok = ok and v1 and v2
            print("GATE  %s: P2f %.2f ps of %.1f %s; Ls %.4f dB of %.3f %s (targets: Ls %.3f, LM %.4f of %.4f dB; "
                  "reported: L %.4f, Lc %.4f dB)" % (
                      r["layout"], p2f["ps"], p2f["budget_ps"], "PASS" if v1 else "FAIL", ls["db"], LEVEL_GATE["Ls"][0],
                      "PASS" if v2 else "FAIL", LEVEL_BUDGET["Ls"][0], r["level"]["worst"]["LM"]["db"],
                      LEVEL_BUDGET["LM"][0], r["level"]["worst"]["L"]["db"], r["level"]["worst"]["Lc"]["db"]))
        if not ok:
            sys.exit(1)


if __name__ == "__main__":
    main()
