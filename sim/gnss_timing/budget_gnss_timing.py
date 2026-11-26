#!/usr/bin/env python3
"""budget_gnss_timing.py - data rates, storage, resources and the timing-precision budget
for the one-bit GNSS timing receiver on the DroneChirp-TXR Brain-1 (docs/gnss_timing/GATEWARE.md).

Every number that is an assumption rather than a calculation is marked ASSUMED, with
where it comes from.  The one-bit, DDC and requantizer losses come from
sim_onebit_gnss.py (out/results.json) when it has been run, else from the defaults.

    python3 budget_gnss_timing.py          # prints the tables (Markdown) used in GATEWARE.md
"""
import os
import json
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
C = 299792458.0
FS = 3.75e9

# ------------------------------------------------------------------ simulated losses
# Defaults are the full runs' values; they are re-read from out/results_l1group.json (the
# L1-group lane, FRONTEND.md I6) when sim_onebit_gnss.py has been run.  One-bit losses are
# Bussgang (weak-signal, exact to first order), requantizer losses too.
LOSS = {"onebit": 0.55, "ddc_fixed": 0.0, "req2": 0.52, "req3": 0.16, "req4": 0.05, "req8": 0.0}
p = os.path.join(HERE, "out", "results_l1group.json")
if os.path.exists(p):
    r = json.load(open(p))
    rows = [x for x in r.get("loss", []) if x.get("frontend") == "L1g" and x.get("floor_db") == -40
            and "loss_1bit" in x]
    if rows:
        LOSS["onebit"] = float(np.mean([x["loss_1bit"] for x in rows if x["ch"] == "L1"]))
        ref = [x for x in rows if "requant" in x]
        LOSS["ddc_fixed"] = float(np.mean([x["loss_fixed_point"] for x in ref]))
        for b in (2, 3, 4, 8):
            LOSS[f"req{b}"] = float(np.mean([x["requant"][str(b)] for x in ref]))

# ------------------------------------------------------------------ 1. data rates
CH_RATE = {"L1": 6.25, "L2C": 6.25, "L5": 12.5, "B1I": 6.25, "G1": 12.5, "G2": 12.5, "L5w": 18.75}
PLANS = {
    "L1 only (GPS, Galileo, QZSS)": ["L1"],
    "L1 + B1I": ["L1", "B1I"],
    "L1 group (recommended)": ["L1", "B1I", "G1"],
    "rev-B tri-band (appendix)": ["L1", "B1I", "G1", "L2C", "L5"],
}
PATHS = {  # sustained write MB/s, ASSUMED ranges (to measure in phase 1, GATEWARE.md section 8)
    "microSD (SD 2.0 high speed, 25 MB/s bus)": (10, 18),
    "USB 2.0 host to an SSD (480 Mb/s)": (20, 30),
    "Gigabit Ethernet to a companion computer": (35, 60),
}


def rates_table():
    out = ["| Plan | Channels per lane (MS/s complex) | MS/s per lane | 2-bit, both lanes | 4-bit, both lanes | 8-bit (ibyte), both lanes | 30 min, 2-bit |",
           "|---|---|---|---|---|---|---|"]
    for name, chans in PLANS.items():
        msps = sum(CH_RATE[c] for c in chans)
        mb = {b: 2 * msps * 2 * b / 8 for b in (2, 4, 8)}   # 2 lanes, I+Q
        gb30 = mb[2] * 1800 / 1000
        desc = ", ".join(f"{c} {CH_RATE[c]:g}" for c in chans)
        out.append(f"| {name} | {desc} | {msps:g} | {mb[2]:.1f} MB/s | {mb[4]:.1f} MB/s | {mb[8]:.1f} MB/s | {gb30:.0f} GB |")
    raw = FS / 8 / 1e6
    out.append(f"| raw one-bit (tier a) | 3.75 GS/s real | - | {2*raw:.0f} MB/s | | | {2*raw*1800/1e3:.0f} GB |")
    return "\n".join(out)


def paths_table():
    out = ["| Path | Sustained write (assumed) | L1 only, 2 lanes | L1 + B1I, 2 lanes | L1 group, 1 lane | L1 group, 2 lanes |",
           "|---|---|---|---|---|---|"]
    need = {"L1 2": 2 * 6.25 * 0.5, "l1b1 2": 2 * 12.5 * 0.5, "grp 1": 25 * 0.5, "grp 2": 2 * 25 * 0.5}
    for name, (lo, hi) in PATHS.items():
        cells = []
        for k, v in need.items():
            if v <= 0.6 * lo:
                cells.append(f"yes ({v:.1f})")
            elif v <= 0.8 * hi:
                cells.append(f"marginal ({v:.1f})")
            else:
                cells.append(f"no ({v:.1f})")
        out.append(f"| {name} | {lo}-{hi} MB/s | " + " | ".join(cells) + " |")
    return "\n".join(out)


# ------------------------------------------------------------------ 2. C/N0 chain
# FRONTEND.md section 2.5: C/N0 after the antenna, splitter, front end and its 0.56 dB one-bit
# loss, at zenith and at 15 deg elevation (minimum ICD power + 3 dB, 28 dB antenna).
FE_CN0 = {"GPS L1 C/A": (48.4, 42.4), "Galileo E1 B+C": (49.9, 43.9), "BeiDou B1I (MEO)": (43.8, 37.8),
          "GLONASS G1": (45.8, 39.8)}


def bpsk_inband(chip_hz, half_bw):
    f = np.linspace(-half_bw, half_bw, 40001)
    return np.trapezoid(np.sinc(f / chip_hz) ** 2 / chip_hz, f)


def boc11_inband(half_bw, fc=1.023e6):
    f = np.linspace(-half_bw, half_bw, 40001)
    x = np.pi * f / fc
    with np.errstate(invalid="ignore", divide="ignore"):
        p = np.where(np.abs(f) < 1, 0.0, (np.sin(x / 2) ** 2 / np.cos(x / 2) * np.sin(x) / x) ** 2 / fc)
    f2 = np.linspace(-60e6, 60e6, 1200001)
    x2 = np.pi * f2 / fc
    with np.errstate(invalid="ignore", divide="ignore"):
        p2 = np.where(np.abs(f2) < 1, 0.0, (np.sin(x2 / 2) ** 2 / np.cos(x2 / 2) * np.sin(x2) / x2) ** 2 / fc)
    return np.trapezoid(np.nan_to_num(p), f) / np.trapezoid(np.nan_to_num(p2), f2)


def cn0_table():
    BANDLIM = {"GPS L1 C/A": -10 * np.log10(bpsk_inband(1.023e6, 2.6e6)),
               "Galileo E1 B+C": -10 * np.log10(boc11_inband(2.6e6)),
               "BeiDou B1I (MEO)": -10 * np.log10(bpsk_inband(2.046e6, 2.6e6)),
               "GLONASS G1": -10 * np.log10(bpsk_inband(0.511e6, 0.8e6))}
    out = ["| Signal | After the front end and one-bit (FRONTEND.md 2.5), zenith / 15 deg | DDC pass band | 2-bit output | Recorded, zenith / 15 deg | with 4-bit output |",
           "|---|---|---|---|---|---|"]
    res = {}
    for s_, (z, lo) in FE_CN0.items():
        bl = BANDLIM[s_]
        d2 = bl + LOSS["ddc_fixed"] + LOSS["req2"]
        d4 = bl + LOSS["ddc_fixed"] + LOSS["req4"]
        res[s_] = (z - d2, lo - d2)
        out.append(f"| {s_} | {z:.1f} / {lo:.1f} | -{bl:.2f} | -{LOSS['req2']:.2f} | **{z-d2:.1f} / {lo-d2:.1f}** | {z-d4:.1f} / {lo-d4:.1f} |")
    return "\n".join(out), res


# ------------------------------------------------------------------ 3. timing precision
def pll_sigma_m(cn0_dbhz, lam, bl=10.0, T=1e-3):
    cn0 = 10 ** (cn0_dbhz / 10)
    return lam / (2 * np.pi) * np.sqrt(bl / cn0 * (1 + 1 / (2 * T * cn0)))


def precision_table(cn0s):
    lam1 = C / 1575.42e6
    th = pll_sigma_m(cn0s["GPS L1 C/A"][1], lam1, bl=15.0)    # 15 deg elevation, 15 Hz drone loop
    th_ground = pll_sigma_m(47.0, lam1, bl=5.0)
    rows = []
    cases = [  # (label, drone multipath mm, ground multipath mm, satellites, signals per sat, rho between bands)
        ("L1 group, one lane: 25 satellites, 7 mm", 7.0, 3.0, 25, 1.0, 0.5),
        ("L1 group, two lanes averaged: 25 satellites, 7 mm, antennas independent", 7.0 / np.sqrt(2), 3.0, 25, 1.0, 0.5),
        ("L1 C/A + E1 only, one lane: 15 satellites, 7 mm", 7.0, 3.0, 15, 1.0, 0.5),
        ("poor: 10 satellites, 10 mm (airframe)", 10.0, 3.0, 10, 1.0, 0.5),
    ]
    out = ["| Case | Thermal per sat, drone / ground | N_eff | Clock term per epoch (1 s) | after 10 s smoothing |",
           "|---|---|---|---|---|"]
    for lab, mpd, mpg, ns, nb, rho in cases:
        neff = ns * nb / (1 + (nb - 1) * rho)
        per_sat = np.sqrt((th * 1e3) ** 2 + (th_ground * 1e3) ** 2 + mpd ** 2 + mpg ** 2)  # mm, single difference
        s1 = per_sat / np.sqrt(neff) / 1e3 / C * 1e12
        # multipath is slow (airframe, minutes): smoothing removes only the thermal part
        mp_only = np.sqrt(mpd ** 2 + mpg ** 2) / np.sqrt(neff) / 1e3 / C * 1e12
        th_only = np.sqrt((th * 1e3) ** 2 + (th_ground * 1e3) ** 2) / np.sqrt(neff * 10 * 2 * 10) / 1e3 / C * 1e12
        s10 = np.sqrt(mp_only ** 2 + th_only ** 2)
        rows.append((lab, s1, s10))
        out.append(f"| {lab} | {th*1e3:.2f} / {th_ground*1e3:.2f} mm | {neff:.1f} | {s1:.1f} ps | {s10:.1f} ps |")
    return "\n".join(out), rows, th


def rtk_projection_table():
    """How an RTK position error enters (a) the clock estimate and (b) the predicted arrival
    time of the chirp at the telescope, which is what the NF2FF uses."""
    rng = np.random.default_rng(1)
    # a sky: 14 satellites above 15 deg, uniform in azimuth, elevations spread
    el = np.deg2rad(np.array([17, 22, 28, 33, 38, 42, 47, 53, 58, 63, 69, 74, 80, 86]))
    az = rng.uniform(0, 2 * np.pi, len(el))
    e = np.stack([np.cos(el) * np.sin(az), np.cos(el) * np.cos(az), np.sin(el)], 1)
    ebar = e.mean(0)
    sig = np.array([0.7, 0.7, 1.8])   # cm, 1-sigma east, north, up: ASSUMED RTK fixed, 300 m baseline
    out = ["| Drone position, seen from the telescope | Clock term, e_bar . dr (ps rms) | Arrival-time term, (e_bar + u) . dr (ps rms) | Position alone, u . dr (ps rms) |",
           "|---|---|---|---|"]
    res = []
    for ang in (0, 30, 60):
        a = np.deg2rad(ang)
        u = np.array([np.sin(a), 0.0, -np.cos(a)])        # unit vector, drone -> telescope (below)
        clk = np.sqrt(np.sum((ebar * sig) ** 2)) / 100 / C * 1e12
        arr = np.sqrt(np.sum(((ebar + u) * sig) ** 2)) / 100 / C * 1e12
        pos = np.sqrt(np.sum((u * sig) ** 2)) / 100 / C * 1e12
        res.append((ang, clk, arr, pos))
        out.append(f"| {ang} deg from zenith | {clk:.0f} | {arr:.0f} | {pos:.0f} |")
    return "\n".join(out), res, ebar


def resources_table():
    """(name, LUT, FF, BRAM36, DSP, per, tiers).  'measured' rows: Vivado 2024.1 out-of-context
    place and route on xc7z012sclg485-1 at 187.5 MHz (rtl/synth_ooc.tcl: WNS +0.186 ns,
    WHS +0.070 ns); the rest are estimates."""
    return [
        ("injection fold: 6000 x 20-bit counters, bit balance (measured)", 617, 924, 6.0, 0, "lane", "abc"),
        ("DDC, three channels L1 + B1I + G1 (measured: 1028 + 908 + 964 LUT, 7 + 7 + 9 DSP)", 2900, 4025, 2.0, 23, "lane", "bc"),
        ("lane front: alignment shift, G1 group-delay line (180 words), lag tracker, counters", 350, 500, 0.5, 0, "lane", "abc"),
        ("TX-synchronous canceller, 3 channels (one DSP48 each, time-shared)", 750, 1050, 0.0, 3, "lane", "bc"),
        ("packer and async FIFO to the DMA clock", 200, 300, 1.0, 0, "lane", "bc"),
        ("AXI DMA writer (S2MM, HP0), descriptors from software", 1500, 2000, 2.0, 0, "design", "abc"),
        ("snapshot path: raw RX words of both lanes to the DMA writer", 300, 400, 2.0, 0, "design", "abc"),
        ("register file additions, F9P PPS tagger on S11, PPS-latched counters", 600, 900, 0.0, 0, "design", "abc"),
        ("tier c: correlator engines, 3 per lane (L1 30 slots, B1I 30, G1 15), estimate", 2000, 2500, 2.0, 1, "engine", "c"),
    ]


TOTAL = {"LUT": 34400, "FF": 68800, "BRAM36": 72, "DSP": 120}
USED = {"LUT": 3953, "FF": 7444, "BRAM36": 5, "DSP": 0}


def tier_totals(tier, n_lanes=2):
    tot = dict(LUT=0, FF=0, BRAM36=0.0, DSP=0)
    for name, lut, ff, bram, dsp, per, tiers in resources_table():
        if tier not in tiers:
            continue
        mult = {"lane": n_lanes, "design": 1, "engine": 3 * n_lanes}[per]
        for k, v in zip(("LUT", "FF", "BRAM36", "DSP"), (lut, ff, bram, dsp)):
            tot[k] += mult * v
    return tot


def resources_report():
    lines = ["| Tier | adds LUT | FF | BRAM36 | DSP48 | today's gateware + this, of the XC7Z012S |", "|---|---|---|---|---|---|"]
    for lab, tier in (("(a) snapshot + fold", "a"), ("(b) recording, 2 lanes x 3 channels", "b"),
                      ("(c) = (b) + 6 correlator engines (about 120 tracking channels)", "c")):
        t = tier_totals(tier)
        tot = {k: USED[k] + t[k] for k in t}
        pct = ", ".join(f"{k} {100*tot[k]/TOTAL[k]:.0f} %" for k in ("LUT", "FF", "BRAM36", "DSP"))
        lines.append(f"| {lab} | {t['LUT']:,} | {t['FF']:,} | {t['BRAM36']:.1f} | {t['DSP']} | {pct} |")
    return "\n".join(lines)


def main():
    print("## Losses used\n", json.dumps({k: round(v, 3) for k, v in LOSS.items()}), "\n")
    print("## Data rates\n" + rates_table() + "\n")
    print("## Storage paths\n" + paths_table() + "\n")
    t, cn0s = cn0_table()
    print("## C/N0 chain\n" + t + "\n")
    t, rows, th = precision_table(cn0s)
    print("## Clock precision (drone minus ground, single difference)\n" + t + "\n")
    t, res, ebar = rtk_projection_table()
    print(f"## RTK position error into timing (e_bar = {np.round(ebar, 2)})\n" + t + "\n")
    print("## Resources\n" + resources_report() + "\n")
    for name, lut, ff, bram, dsp, per, tiers in resources_table():
        print(f"| {name} | {lut:,} | {ff:,} | {bram:g} | {dsp} | per {per} | {', '.join(tiers)} |")
    # slip arithmetic
    print("\n## A one-bit slip as a carrier-phase step")
    for nm, f in (("L1", 1575.42e6), ("L2", 1227.60e6), ("L5", 1176.45e6)):
        cyc = f / FS
        print(f"{nm}: {cyc:.5f} cycles per bit ({360*cyc:.1f} deg); 12 bits = {12*cyc:.4f} cycles")
    json.dump(dict(loss=LOSS, cn0=cn0s, precision=[(a, b, c) for a, b, c in rows],
                   rtk=[list(map(float, r)) for r in res]),
              open(os.path.join(HERE, "out", "budget.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
