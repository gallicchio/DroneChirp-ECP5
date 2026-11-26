#!/usr/bin/env python3
"""timing_budget.py - the chirp-start timing error budget against the RTK target, term by term and against tau.

docs/gnss_timing/FRONTEND.md section 5.  The terms are estimates with their sources in the table; the ones marked
"assumed" need a bench or flight measurement.  The product is the drone's chirp-start time minus the ground
receiver's clock (common view, single differences per satellite), the quantity the NF2FF phase needs.

Usage:  python3 sim/gnss_timing/timing_budget.py
Writes: build/gnss_timing/timing_budget.json, build/gnss_timing/timing_budget.md,
        docs/images/gnss_timing/timing_tdev.png
"""
import json, os
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
OUT = os.path.join(ROOT, "build", "gnss_timing")
PNG = os.path.join(ROOT, "docs", "images", "gnss_timing", "timing_tdev.png")
C = 299792458.0
F_L1 = 1575.42e6
LAM = C / F_L1
PS_PER_MM = 1e-3 / C * 1e12                 # 3.336 ps per mm

ZONE_C = 0.92                               # +- C, the zone's worst critical part (sim/THERMAL_LAYOUT.md, s84 layout)
N_SAT = 25                                  # L1 signals tracked in common view: GPS + Galileo + BeiDou + GLONASS, 15 deg mask
FLIGHT_DT_C = 10.0                          # antenna and cable temperature change over a 30-60 min flight (assumed)


def pll_sigma_mm(cn0_dbhz, bn_hz, t_int=0.02):
    """Carrier-phase thermal noise of a Costas/PLL, mm (Kaplan & Hegarty eq. 8.40 form)."""
    cn0 = 10 ** (cn0_dbhz / 10)
    s_rad = np.sqrt(bn_hz / cn0 * (1 + 1 / (2 * t_int * cn0)))
    return s_rad / (2 * np.pi) * LAM * 1e3


def terms():
    """(group, term, ps per 1 s epoch, ps after 0.01-0.1 Hz smoothing, kind, note)"""
    t = []
    # ---- pod hardware: what is not common to the chirp-launching edges and the GNSS samples (sampler A)
    ff_temp = 2 * (350 - 200) / 125 * ZONE_C        # two flip-flops, NB7V52M tPD bound over -40..85 C
    ff_supply = 2 * 0.164 * 0.14e-3 * 35 * 1e3      # 164 ps/V bound, thin-film set resistor: 0.14 mV/C x 35 C
    t.append(("pod", "TX flip-flop clock-to-Q vs sampler aperture, unmeasured bound", ff_temp + ff_supply,
              ff_temp + ff_supply, "bound",
              "NB7V52M tPD 200 typ / 350 max ps over -40..85 C (1.2 ps/C bound) x 2 parts x %.2f C, plus 2 x 164 ps/V "
              "x 4.9 mV of +2V5_CML (sim/consigned_parts/README.md). The sibling NBSG53A suggests 13x less" % ZONE_C))
    t.append(("pod", "the same, measured by the injection fold (section 1.4)", 0.1, 0.1, "est.",
              "0.01-0.13 ps in 1 s of fold at -20 dB injection, by the sampler's phase (injection_tdc.py); 0.1 ps as a round figure"))
    t.append(("pod", "ADCLK944 output-to-output skew drift", 0.075 * ZONE_C, 0.075 * ZONE_C, "pub",
              "tPD tempco 75 fs/C (data sheet) as a bound on the skew's"))
    t.append(("pod", "sampler and clock jitter", 0.0, 0.0, "pub",
              "NB7V52M 0.2 typ / 0.8 max ps rms, ADCLK944 and LMX2572 about 0.1 ps: random per sample, it averages over "
              "the 3.75 M samples of each 1 ms correlation; as aperture jitter it limits SNR to 42-50 dB, far above GNSS"))
    saw = 4 * 10e-9 * 35e-6 * ZONE_C * 1e12
    t.append(("pod", "GNSS front end (4 SAWs, 4 LNAs) phase delay, in the zone", saw + 0.13, saw + 0.13, "assumed",
              "4 x 10 ns group delay x 35 ppm/C (LiTaO3 SAW, assumed) x %.2f C; LNAs 0.035 ps/C each (assumed)" % ZONE_C))
    t.append(("pod", "transmit chain after the flip-flop (balun to jack)", 1.0, 1.0, "model",
              "sim/PATH_MODEL.md: passive path 0.05 deg, jack 0.2-0.5 deg at 1.5 GHz"))
    # ---- off-pod GNSS path, drone
    ant = 25e-9 * 20e-6 * FLIGHT_DT_C * 1e12
    t.append(("drone RF", "GNSS antenna LNA and filters, phase-delay drift", ant, ant, "assumed",
              "25 ns group delay x 20 ppm/C x %.0f C over a flight (no vendor publishes it)" % FLIGHT_DT_C))
    cab = 0.42 * 0.8 * FLIGHT_DT_C
    t.append(("drone RF", "cables and splitter, 0.8 m", cab, cab, "pub",
              "-0.42 ps/C/m (Powers et al., USNO, PTTI 1998) x 0.8 m x %.0f C" % FLIGHT_DT_C))
    # ---- GNSS measurement, single differences drone - ground
    s_d = pll_sigma_mm(42.0, 15.0)
    s_g = pll_sigma_mm(45.0, 5.0)
    th = np.hypot(s_d, s_g) / np.sqrt(N_SAT) * PS_PER_MM
    t.append(("GNSS", "carrier thermal noise, after one-bit loss", th, th / np.sqrt(30), "calc",
              "drone 42 dB-Hz, 15 Hz PLL: %.2f mm; ground 45 dB-Hz, 5 Hz: %.2f mm; /sqrt(%d)" % (s_d, s_g, N_SAT)))
    mp = np.hypot(10.0, 5.0) / np.sqrt(N_SAT) * PS_PER_MM
    t.append(("GNSS", "carrier multipath (drone airframe 10 mm, ground 5 mm per satellite)", mp, mp / 2.5, "assumed",
              "/sqrt(%d); the drone's part decorrelates in 10-60 s as it moves and turns, the ground's in ~10 min" % N_SAT))
    t.append(("GNSS", "troposphere between ground and drone (0-120 m), after a model", 8.0, 8.0, "calc",
              "ZTD falls ~4-5 cm (130-170 ps) per 120 m; x ~1.6 mean mapping; hydrostatic part modelled to <1 %, wet "
              "part to ~20 % -> 5-15 ps, correlated with altitude"))
    t.append(("GNSS", "ionosphere", 0.0, 0.0, "calc", "< 0.01 mm at a 300 m baseline"))
    t.append(("GNSS", "satellite orbits and clocks", 0.0, 0.0, "calc", "cancel in single differences (< 1 fs)"))
    t.append(("GNSS", "antenna phase-centre variation with attitude", 3.0, 3.0, "assumed",
              "1 mm of PCV change for 15 deg of tilt; PCO handled by using the RTK phase-centre position consistently"))
    t.append(("GNSS", "interpolation between epochs (GPSDO between 1 Hz epochs)", 5.0, 1.0, "meas.",
              "LBE-1421 pair: 8.3 ps over 1 s (sky day 2026-09-01); 10 Hz epochs or a smoother make it ~1 ps"))
    t.append(("ground", "ground station antenna, cable and front end drift", 4.0, 4.0, "assumed",
              "as the drone's if shaded and insulated; 10-20 ps in sun"))
    return t


def tdev_plot(rss_epoch, floor):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    ink, ink2, grid = "#0b0b0b", "#52514e", "#e4e3df"
    c1, c2, c3 = "#2a78d6", "#eb6834", "#1baf7a"
    # GPSDO pair (drone LBE-1421 - ground LBE-1421), measured: phase difference rms over an interval
    # (Phase_Coherence_Schemes.md "Scheme 4 against measured wander"; sky-day-20260901-analysis.md sections 4-5)
    tau_g = np.array([1e-3, 1e-2, 1e-1, 1.0, 4.0, 35.0, 1800.0, 3600.0])
    ps_g = np.array([0.51, 0.15, 0.92, 8.3, 18.5, 670.0, 89e3, 172e3])
    tau = np.logspace(-1, np.log10(3600), 200)
    # GNSS estimate of the clock difference: white per-epoch noise averaging to a floor of slow terms
    white = rss_epoch / np.sqrt(np.maximum(tau, 1.0))
    gnss = np.sqrt(white ** 2 + floor ** 2)
    gnss[tau < 1.0] = np.nan
    fig, ax = plt.subplots(figsize=(8.5, 5.0))
    ax.axhspan(33, 67, color="#fbe3d6", zorder=0)
    ax.text(0.0013, 47, "RTK position target: 1-2 cm = 33-67 ps", fontsize=8.5, color=ink2, va="center")
    ax.loglog(tau_g, ps_g, "o-", color=c1, lw=2, ms=6, label="GPSDO pair alone, drone - ground (measured)")
    ax.loglog(tau, gnss, color=c2, lw=2, label="GNSS carrier-phase estimate of the difference (model, section 5)")
    comb = np.minimum(np.interp(tau, tau_g, ps_g), gnss)
    ax.loglog(tau, comb, color=c3, lw=1.5, ls="--", label="combined: GPSDO below ~2 s, GNSS above")
    ax.set_xlabel("interval or averaging time, s", color=ink2)
    ax.set_ylabel("timing error, ps (1 sigma)", color=ink2)
    ax.set_xlim(1e-3, 3600)
    ax.set_ylim(0.1, 3e5)
    ax.grid(True, which="major", color=grid, lw=0.6)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.tick_params(colors=ink2)
    ax.legend(loc="upper left", fontsize=8.5, frameon=False)
    ax.set_title("Drone - ground clock: the GPSDOs hold it for ~2 s, GNSS carrier phase beyond", loc="left",
                 fontsize=10.5, color=ink)
    fig.tight_layout()
    fig.savefig(PNG, dpi=130)


def main():
    os.makedirs(OUT, exist_ok=True)
    t = terms()
    md = ["| group | term | ps, 1 s epoch | ps, smoothed | kind | basis |", "|---|---|---|---|---|---|"]
    for g, name, e, s, k, note in t:
        md.append("| %s | %s | %.1f | %.1f | %s | %s |" % (g, name, e, s, k, note))
    use = [x for x in t if "unmeasured bound" not in x[1]]
    rss_e = np.sqrt(sum(x[2] ** 2 for x in use))
    rss_s = np.sqrt(sum(x[3] ** 2 for x in use))
    sum_s = sum(x[3] for x in use)
    md.append("| | **RSS (fold measured)** | **%.1f** | **%.1f** | | worst-case sum, smoothed: %.1f ps |" %
              (rss_e, rss_s, sum_s))
    alt = [x for x in t if "measured by the injection" not in x[1]]
    md.append("| | RSS without the injection fold (bound instead) | %.1f | %.1f | | |" %
              (np.sqrt(sum(x[2] ** 2 for x in alt)), np.sqrt(sum(x[3] ** 2 for x in alt))))
    # how an RTK position error enters (not an extra term: section 5.3)
    md.append("")
    md.append("RTK position error dr enters the NF2FF phase as (e - u).dr, e the unit vector from telescope to drone, "
              "u the mean unit vector to the satellites (clock solved with the same position):")
    md.append("")
    md.append("| drone seen from the telescope | e | u (mean, 15 deg mask) | vertical error 2 cm -> | horizontal 1 cm (along e) -> |")
    md.append("|---|---|---|---|---|")
    u = np.array([0.0, 0.62])                      # mean of sin(el) over a uniform sky above 15 deg, ~0.6
    for el in (90, 60, 30):
        e = np.array([np.cos(np.radians(el)), np.sin(np.radians(el))])
        v = abs((e - u)[1]) * 20 * PS_PER_MM
        h = abs((e - u)[0]) * 10 * PS_PER_MM
        md.append("| %d deg elevation | (%.2f, %.2f) | (0, %.2f) | %.0f ps (position alone: %.0f) | %.0f ps (alone: %.0f) |" %
                  (el, e[0], e[1], u[1], v, abs(e[1]) * 20 * PS_PER_MM, h, abs(e[0]) * 10 * PS_PER_MM))
    open(os.path.join(OUT, "timing_budget.md"), "w").write("\n".join(md) + "\n")
    json.dump({"terms": [dict(group=g, term=n, ps_epoch=round(e, 2), ps_smoothed=round(s, 2), kind=k, basis=b)
                         for g, n, e, s, k, b in t], "rss_epoch_ps": round(rss_e, 1), "rss_smoothed_ps": round(rss_s, 1),
               "sum_smoothed_ps": round(sum_s, 1)}, open(os.path.join(OUT, "timing_budget.json"), "w"), indent=1)
    print("\n".join(md))
    floor = np.sqrt(sum(x[3] ** 2 for x in use if "multipath" not in x[1] and "thermal" not in x[1]))
    tdev_plot(np.sqrt(sum(x[2] ** 2 for x in use if "multipath" in x[1] or "thermal" in x[1] or "interp" in x[1])),
              floor)
    print("wrote", PNG)


if __name__ == "__main__":
    main()
