#!/usr/bin/env python3
"""lab_to_flight.py - the lab-to-flight budget at the jack, today and with the parts sim/consigned_parts/README.md
recommends, and the figure docs/images/consigned_parts/lab_to_flight_budget.png.

Every number is a data-sheet figure, a bound read from a data sheet's min/max limits, or a sibling part's published
figure standing in for an unpublished one; the kind is printed with it.  The zone and rail figures come from
build/power_paths.json (sim/power_paths.py) and sim/PATH_MODEL.md section 5; nothing here re-runs those models.

    python3 sim/consigned_parts/lab_to_flight.py [--png docs/images/consigned_parts/lab_to_flight_budget.png]

Conventions:
  phase in degrees at 1.5 GHz (1 ps = 0.54 deg); magnitude in dB; each term is its worst case over
  - the zone's hold, +-0.65 C (the brief's figure; sim/THERMAL_LAYOUT.md's s84 layout reaches 0.92 C at the
    reference input and 0.87 C at the PLL: multiply the zone terms by 1.4 for it);
  - the regulators' ambient, 25 C in the lab to -10 C in flight (they sit outside the zone).
"""
import argparse
import math
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
F = 1.5e9
ZONE_C = 0.65
AMB_C = 35.0                      # 25 C lab to -10 C flight


def deg(ps):
    return 360.0 * F * ps * 1e-12


# ---- rails (build/power_paths.json, per_rail; the worst drift is the thick-film set resistor's +-100 ppm/C plus the
#      TPS7A9401's I_NR/SS, figure 6-51; thin film is +-25 ppm/C, stocked at JLCPCB)
V_CML, V_RF = 2.517, 3.293
DRIFT_NOW = dict(cml=0.3333e-3, rf=0.4335e-3)              # V/C, worst (power_paths.json per_rail drift_mv_per_c_worst)
ISET_PPM = DRIFT_NOW["cml"] / V_CML * 1e6 - 100.0          # what is left once the resistor's 100 ppm/C is removed
DRIFT_TF = dict(cml=V_CML * (ISET_PPM + 25.0) * 1e-6, rf=V_RF * (ISET_PPM + 25.0) * 1e-6)
DRIFT_REF = 2.5 * 2e-6 + 0.5e-6                            # V/C: ADR4525B 2 ppm/C max + LT3045 VOS (its figure G03, ~0.5 uV/C)
NB_PS_PER_V = 164.0                                        # NB7V52M tPD vs VCC, bound (table 5: (350-200 ps)/(2.625-1.71 V))
ADCLK_PS_PER_V = 5.5                                       # ADCLK944, figure 5 slope (power_paths.py)
LTC2_PS_PER_V, LTC1_PS_PER_V = 60.0, 50.0                  # LTC6957-2 / -1 tPD vs V+, max (typ 5 / 4)
NB_DB_PER_PCT = 0.03173                                    # NB7V52M swing vs VCC, table 4 chord (typ)


def rail_phase(drift_v_per_c, ps_per_v):
    return deg(drift_v_per_c * AMB_C * ps_per_v)


def rail_level(drift_v_per_c, v):
    return NB_DB_PER_PCT * 100.0 * drift_v_per_c * AMB_C / v


# kind: "pub" data sheet (typ), "bound" from a data sheet's limits, "proxy" a sibling part's published figure,
#       "model" this project's model, "assumed"
NB_SWING_BOUND = 20 * math.log10(650.0 / 370.0) / 125.0 * ZONE_C      # table 4 min/max over -40..85 C
PHASE = [
    # name, today (value, kind), recommended (value, kind), ceiling (value, kind), what changes
    ("LMX2572 PLL, REF to RFout*", (deg(2.5 * ZONE_C), "proxy"), (deg(2.5 * ZONE_C), "proxy"),
     (deg(0.03 * ZONE_C), "pub"), "not in today's budget; LMX2594 +2.5 ps/C | ceiling: ADF4377 0.03 ps/C"),
    ("LTC6957-2 squarer (10 MHz sine)", (deg(1.8 * ZONE_C), "pub"), (deg(0.15 * ZONE_C), "pub"),
     (deg(0.15 * ZONE_C), "pub"), "LTC6957-1: 0.15 ps/C, not 1.8"),
    ("NB7V52M clock-to-Q", (deg(1.2 * ZONE_C), "bound"), (deg(1.2 * ZONE_C), "bound"),
     (deg(1.2 * ZONE_C), "bound"), "no part publishes it; NBSG53A sibling ~0.09 ps/C"),
    ("ADCLK944 fanout", (deg(0.075 * ZONE_C), "pub"), (deg(0.075 * ZONE_C), "pub"), (deg(0.075 * ZONE_C), "pub"),
     "keep"),
    ("+2V5_CML rail (NB7V52M, ADCLK944)", (rail_phase(DRIFT_NOW["cml"], NB_PS_PER_V + ADCLK_PS_PER_V), "bound"),
     (rail_phase(DRIFT_TF["cml"], NB_PS_PER_V + ADCLK_PS_PER_V), "bound"),
     (rail_phase(DRIFT_REF, NB_PS_PER_V + ADCLK_PS_PER_V), "bound"),
     "thin-film NR/SS resistor | ceiling: LT3045 + ADR4525B"),
    ("+3V3_RF rail (squarer)", (rail_phase(DRIFT_NOW["rf"], LTC2_PS_PER_V), "bound"),
     (rail_phase(DRIFT_TF["rf"], LTC1_PS_PER_V), "bound"), (rail_phase(DRIFT_REF, LTC1_PS_PER_V), "bound"),
     "thin-film NR/SS, LTC6957-1 | ceiling: LT3045 + ADR4525B"),
    ("passive path in the zone", (0.05, "model"), (0.05, "model"), (0.05, "model"), "keep"),
    ("SMA jack outside the zone", (0.2, "assumed"), (0.2, "assumed"), (0.2, "assumed"),
     "keep; foam (0.5 at -400 ppm/C)"),
]
MAG = [
    ("NB7V52M output swing", (NB_SWING_BOUND, "bound"), (NB_SWING_BOUND, "bound"), (NB_SWING_BOUND, "bound"),
     "no part publishes it; NBSG53A sibling ~0.0008 dB"),
    ("+2V5_CML rail (NB7V52M swing)", (rail_level(DRIFT_NOW["cml"], V_CML), "pub"),
     (rail_level(DRIFT_TF["cml"], V_CML), "pub"), (rail_level(DRIFT_REF, V_CML), "pub"),
     "thin-film NR/SS resistor | ceiling: LT3045 + ADR4525B"),
    ("2 band switches per channel", (2 * 0.0023 * ZONE_C, "pub"), (2 * 0.0023 * ZONE_C, "pub"),
     (2 * 0.0011 * ZONE_C, "pub"), "keep ADRF5040 | ceiling: PE42540 (+0.0010-0.0012 dB/C each)"),
    ("step attenuator", (0.0038 * ZONE_C, "pub"), (0.0038 * ZONE_C, "pub"), (0.0038 * 0.84 * ZONE_C, "pub"),
     "keep PE43711 | ceiling: PE43704 (0.84 x its slope)"),
    ("rest of the passive path", (0.0015, "model"), (0.0015, "model"), (0.0015, "model"), "keep"),
]
# sibling estimates for the two NB7V52M bounds (NBSG53A table 10: tPD 205/210/215 ps, VOUTPP 615/610/605 mV at
# -40/25/70 C, typ)
NB_SIBLING = dict(phase=deg(10.0 / 110.0 * ZONE_C), level=abs(20 * math.log10(605.0 / 615.0)) / 110.0 * ZONE_C)
# the PLL with a published coefficient: ADF4382A 0.06 ps/C, ADF4377 0.03 ps/C
PLL_ALT = dict(adf4382a=deg(0.06 * ZONE_C), adf4377=deg(0.03 * ZONE_C))


SCEN = ((1, "today"), (2, "recommended"), (3, "ceiling"))


def totals(rows, which):
    v = [r[which][0] for r in rows]
    return sum(v), math.sqrt(sum(x * x for x in v))


def report():
    print("phase at 1.5 GHz (deg), worst case per term; zone +-%.2f C, regulators %g C of ambient" % (ZONE_C, AMB_C))
    print("  %-36s %8s %-6s %8s %-6s %8s %-6s  %s" % ("term", "today", "", "recomm.", "", "ceiling", "", "change"))
    for name, a, b, c, what in PHASE:
        print("  %-36s %8.3f %-6s %8.3f %-6s %8.3f %-6s  %s" % (name, a[0], a[1], b[0], b[1], c[0], c[1], what))
    for which, label in SCEN:
        s, r = totals(PHASE, which)
        print("  %-12s sum %.2f deg, RSS %.2f deg" % (label + ":", s, r))
    s, r = totals(PHASE[1:], 1)
    print("  today without the PLL (the budget as PATH_MODEL.md states it): sum %.2f, RSS %.2f" % (s, r))
    for which, label in SCEN:
        print("  zone chips only (PLL, squarer, fanout, flip-flop), %s: %.2f deg; without the PLL %.2f deg"
              % (label, sum(r[which][0] for r in PHASE[0:4]), sum(r[which][0] for r in PHASE[1:4])))
    print("\nmagnitude (dB)")
    for name, a, b, c, what in MAG:
        print("  %-36s %8.4f %-6s %8.4f %-6s %8.4f %-6s  %s" % (name, a[0], a[1], b[0], b[1], c[0], c[1], what))
    for which, label in SCEN:
        s, r = totals(MAG, which)
        print("  %-12s sum %.4f dB, RSS %.4f dB" % (label + ":", s, r))
    print("\nif the two unpublished NB7V52M figures are at its sibling's (NBSG53A): %.3f deg, %.4f dB"
          % (NB_SIBLING["phase"], NB_SIBLING["level"]))
    for which, label in SCEN:
        ph = [r[which][0] for r in PHASE]
        ph[2] = NB_SIBLING["phase"]
        mg = [r[which][0] for r in MAG]
        mg[0] = NB_SIBLING["level"]
        print("  %-12s phase sum %.2f (RSS %.2f) deg; magnitude sum %.4f (RSS %.4f) dB"
              % (label + ":", sum(ph), math.sqrt(sum(x * x for x in ph)), sum(mg), math.sqrt(sum(x * x for x in mg))))
    print("PLL with a published coefficient: ADF4382A %.3f deg, ADF4377 %.3f deg"
          % (PLL_ALT["adf4382a"], PLL_ALT["adf4377"]))


def figure(path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch

    INK, MUTED, GRID, SURF = "#0b0b0b", "#52514e", "#e4e3df", "#fcfcfb"
    COLS = ("#2a78d6", "#eb6834", "#1baf7a")    # the reference palette's categorical slots 1-3
    HATCH = {"bound": "////", "proxy": "....", "assumed": "xx"}

    fig, axes = plt.subplots(1, 2, figsize=(12.5, 7.0), gridspec_kw=dict(width_ratios=[1.15, 1]))
    fig.patch.set_facecolor(SURF)
    for ax, rows, unit, title in ((axes[0], PHASE, "deg at 1.5 GHz", "Phase, lab to flight"),
                                  (axes[1], MAG, "dB", "Magnitude, lab to flight")):
        ax.set_facecolor(SURF)
        n = len(rows)
        h = 0.27
        for i, (name, a, b, c, what) in enumerate(rows):
            y = n - 1 - i
            for off, (val, kind), col in ((+h + 0.015, a, COLS[0]), (0.0, b, COLS[1]), (-h - 0.015, c, COLS[2])):
                ax.barh(y + off, val, height=h, color=col, edgecolor=SURF, linewidth=0.0,
                        hatch=HATCH.get(kind), zorder=3)
                ax.text(val, y + off, " %.2g" % val, va="center", ha="left", fontsize=7, color=MUTED, zorder=4)
        ax.set_yticks(range(n))
        ax.set_yticklabels([r[0] for r in rows][::-1], fontsize=8.5, color=INK)
        ax.set_xlabel(unit, fontsize=8.5, color=MUTED)
        ax.set_title(title, loc="left", fontsize=10, color=INK)
        ax.grid(True, axis="x", color=GRID, lw=0.6, zorder=0)
        ax.tick_params(colors=MUTED, labelsize=8)
        for sp in ax.spines.values():
            sp.set_color(GRID)
        xmax = max(max(r[1][0], r[2][0], r[3][0]) for r in rows)
        ax.set_xlim(0, xmax * 1.25)
        fmt = "%.2f" if unit.startswith("deg") else "%.3f"
        lines = ["%-11s sum %s / RSS %s" % (lab, fmt % totals(rows, w)[0], fmt % totals(rows, w)[1]) for w, lab in SCEN]
        ax.text(0.98, 0.03, "\n".join(lines), transform=ax.transAxes, ha="right", va="bottom", fontsize=8,
                color=INK, family="monospace")
    handles = [Patch(facecolor=COLS[0], label="today"), Patch(facecolor=COLS[1], label="recommended changes"),
               Patch(facecolor=COLS[2], label="ceiling: everything consignment buys"),
               Patch(facecolor=SURF, edgecolor=MUTED, hatch="////", label="bound from data-sheet limits"),
               Patch(facecolor=SURF, edgecolor=MUTED, hatch="....", label="sibling part's published figure"),
               Patch(facecolor=SURF, edgecolor=MUTED, hatch="xx", label="assumed")]
    fig.legend(handles=handles, loc="lower center", ncol=3, frameon=False, fontsize=8, labelcolor=INK)
    fig.suptitle("DroneChirp-TXR: what reaches the jack between lab and flight, per term (zone +-0.65 C, "
                 "regulators 25 to -10 C)", x=0.01, ha="left", fontsize=11, color=INK)
    fig.text(0.01, 0.925, "* not in today's budget (sim/PATH_MODEL.md); its sibling LMX2594 publishes +2.5 ps/C. "
             "Hatched bars are not published figures: bounds from data-sheet limits, a sibling's figure, or assumed.",
             fontsize=8, color=MUTED)
    fig.tight_layout(rect=(0, 0.1, 1, 0.91))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fig.savefig(path, dpi=120, facecolor=SURF)
    print("\nwrote", os.path.relpath(path, ROOT))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--png", default=os.path.join(ROOT, "docs", "images", "consigned_parts", "lab_to_flight_budget.png"))
    ap.add_argument("--no-png", action="store_true")
    args = ap.parse_args()
    report()
    if not args.no_png:
        figure(args.png)
