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
    "P3": (None, "a third of the eye margin each side (21 ps at 5 Gb/s, 43 ps at 3.75 Gb/s; sim/budget.py): the rest is "
                 "the rails' (power_paths.py: up to 27 %) and the FPGA's own SerDes outside the zone"),
    "P4": (1.5, "the monitor's own 1-2 ps (docs/THERMAL.md 3): its drift must not exceed what it measures to"),
}
EYE_MARGIN_PS = {"ecp5": 21.0, "pod": 43.0}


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
    res = {}
    for label, var in variants:
        r = TL.direct(el, nodes, tset, split, variant=var)
        res[label] = {c: dict(temps=part_temps(r[c]["T"], P), P=[round(float(x), 3) for x in r[c]["P"]],
                              held=[k + 1 for k in r[c]["held"]]) for c in TL.CASES}
        if CAP_TOTAL is not None:
            for c in TL.CASES:
                if sum(res[label][c]["P"]) > CAP_TOTAL + 1e-6:
                    T, Pc, _ = capped(el, nodes, tset, split, var, c, CAP_TOTAL)
                    res[label][c] = dict(temps=part_temps(T, P), P=[round(float(x), 3) for x in Pc],
                                         held=res[label][c]["held"] + ["total %.2f W" % CAP_TOTAL])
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
    return dict(layout=title, model=model, variants=[v for v, _ in V], parts=P,
                temps={v: {c: x["temps"] for c, x in cs.items()} for v, cs in res.items()},
                powers={v: {c: x["P"] for c, x in cs.items()} for v, cs in res.items()},
                worst={k: v for k, v in worst.items()}, nominal={k: v for k, v in nom.items()}, tj=tj)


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
    a = ap.parse_args()
    global CAP_TOTAL
    CAP_TOTAL = a.cap_total
    if a.tempcos or not a.show:
        print_tempcos()
    out = []
    for f in a.show or []:
        out.append(run_layout(f, a.which, a.variants, a.tset,
                              tuple(float(v) for v in a.zone_h.split(",")) if a.zone_h else None))
    if a.json:
        os.makedirs(os.path.dirname(os.path.abspath(a.json)), exist_ok=True)
        json.dump(dict(board=board(), tempco=TEMPCO, budget=BUDGET, eye_margin_ps=EYE_MARGIN_PS, results=out),
                  open(a.json, "w"), indent=1, default=float)
        print("wrote", a.json)


if __name__ == "__main__":
    main()
