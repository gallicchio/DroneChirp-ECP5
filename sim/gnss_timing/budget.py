#!/usr/bin/env python3
"""budget.py - the GNSS front end's level plan, and the drone's own transmitter against its GNSS receivers.

docs/gnss_timing/FRONTEND.md sections 2 and 4.  Everything here is arithmetic on stated assumptions; the inputs
that are guesses are marked "assumed" and are the things to measure first.

Sections (each printed as a markdown table and stored in build/gnss_timing/budget.json):
  1. level plan of one L1 lane: antenna -> splitter -> pod front end -> sampler, two antenna gains;
  2. C/N0 of typical satellites after the one-bit loss (build/gnss_timing/onebit_gnss.json);
  3. over-the-air isolation between the drone's transmit antenna and a GNSS antenna, three geometries;
  4. the transmitter's PSD at the jack in each GNSS group, per band, with today's and notched patterns, with and
     without the integrated-filter study's L2/L5 notches, and the C/N0 loss it causes at the GNSS antennas;
  5. on-pod isolation needed between the transmit flip-flops and the GNSS front-end input;
  6. the re-radiation loop (GNSS front end -> transmit jack -> air -> GNSS antenna) and the bias it causes;
  7. what aliases onto each GNSS band at 3.75 GS/s, and the chain's rejection there.

Usage:  python3 sim/gnss_timing/budget.py
Needs:  build/integrated_filters_curves.npz (sim/integrated_filters/chains.py), the pattern files in build/ and
        build/gnss_timing/ (sim/gnss_timing/pattern_notch_check.py), build/gnss_timing/onebit_gnss.json.
Writes: build/gnss_timing/budget.json, build/gnss_timing/budget.md, docs/images/gnss_timing/self_interference.png
"""
import json, os, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
import onebit_gnss as og  # noqa: E402

BUILD = os.path.join(ROOT, "build")
OUT = os.path.join(BUILD, "gnss_timing")
PNG = os.path.join(ROOT, "docs", "images", "gnss_timing", "self_interference.png")
K_DBM = -174.0                      # kT at 290 K, dBm/Hz
md = []                             # the markdown report


def table(head, rows):
    md.append("| " + " | ".join(head) + " |")
    md.append("|" + "---|" * len(head))
    for r in rows:
        md.append("| " + " | ".join(str(x) for x in r) + " |")
    md.append("")


def db(x):
    return 10 * np.log10(x)


# ---------------------------------------------------------------------------------------------------------------
# 1. Level plan
# ---------------------------------------------------------------------------------------------------------------
NF_SYS_ANT = 2.5      # dB, antenna system noise figure referred to the element incl. sky/ground temperature (assumed)
CABLE_SPLIT = [("cable antenna -> splitter, 0.5 m RG-316", -0.6), ("2-way GNSS splitter (DC-pass to F9P)", -3.7),
               ("cable splitter -> pod, 0.3 m RG-316", -0.4), ("connectors", -0.3)]
# Pod chain (FRONTEND.md 2.3).  (name, gain dB, NF dB, input P1dB dBm or None)
POD = [("jack, DC block, ESD", -0.2, 0.2, None),
       ("SAW0 SAFFB1G56AC0F0A", -1.3, 1.3, None),
       ("LNA1 BGA524N6", 19.6, 0.65, -12.0),
       ("SAW1", -1.3, 1.3, None),
       ("LNA2 BGA524N6", 19.6, 0.65, -12.0),
       ("pi-pad (set per antenna)", None, None, None),
       ("SAW2", -1.3, 1.3, None),
       ("LNA3 BGA524N6", 19.6, 0.65, -12.0),
       ("SAW3", -1.3, 1.3, None),
       ("LNA4 BGA524N6", 19.6, 0.65, -12.0),
       ("DC block, injection network", -0.5, 0.5, None)]
SAMPLER_TARGET_DBM = -10.0          # noise power at the sampler's D: sigma = 71 mV in 50 ohm (FRONTEND.md 2.4)


def enbw_hz():
    f = np.linspace(1.40e9, 1.75e9, 35001)
    h = og.chain_power(f, [og.B_L1])
    return np.trapezoid(h, f) / h.max()


def cascade(g_ant):
    """Return rows of the level plan for an antenna LNA gain g_ant (dB) and the pad chosen to hit the target."""
    bw = enbw_hz()
    n_ant = K_DBM + NF_SYS_ANT + g_ant              # PSD at the antenna's output, referred
    after_split = n_ant + sum(g for _, g in CABLE_SPLIT)
    active = sum(g for _, g, _, _ in POD if g is not None)
    pad = round(after_split + db(bw) + active - SAMPLER_TARGET_DBM)
    pad = max(0, pad)
    rows, psd, f_tot, g_tot = [], after_split, 1.0, 1.0
    # pod noise figure, Friis from the pod's input (antenna-referred later)
    for name, g, nf, p1 in POD:
        if g is None:
            g, nf = -pad, pad
        f_stage = 10 ** (nf / 10)
        f_tot += (f_stage - 1) / g_tot
        g_tot *= 10 ** (g / 10)
        psd += g
        p_node = psd + db(bw)
        head = "" if p1 is None else "%.0f" % (p1 - (p_node - g))
        rows.append((name, "%+.1f" % g, "%.2f" % nf, "%.1f" % psd, "%.1f" % p_node, head))
    nf_pod = db(f_tot)
    # system noise figure referred to the antenna element, Friis through antenna LNA and the cables
    g_after = g_ant + sum(g for _, g in CABLE_SPLIT)
    f_sys = 10 ** (NF_SYS_ANT / 10) + (10 ** (-sum(g for _, g in CABLE_SPLIT) / 10) * 10 ** (nf_pod / 10) - 1) / 10 ** (g_ant / 10)
    return dict(g_ant=g_ant, enbw_mhz=bw / 1e6, pad_db=pad, rows=rows, nf_pod=nf_pod, nf_sys=db(f_sys),
                psd_pod_in=after_split, p_pod_in=after_split + db(bw), p_sampler=psd + db(bw),
                sigma_mv=1e3 * np.sqrt(10 ** ((psd + db(bw)) / 10) * 1e-3 * 50))


# ---------------------------------------------------------------------------------------------------------------
# 3. Over-the-air isolation
# ---------------------------------------------------------------------------------------------------------------
GEOMS = [  # name, separation m, TX gain toward GNSS antenna dBi, GNSS gain toward TX dBic, polarisation dB, shadow dB
    ("poor: horizontal biconical broadside to a GNSS antenna on an arm, line of sight under the frame",
     0.5, 2.0, -6.0, 0.0, 0.0),
    ("typical: vertical biconical below the centre, GNSS antennas 0.3 m above the frame on the arms",
     0.6, -5.0, -12.0, 3.0, 5.0),
    ("good: vertical biconical on a 0.5 m mast, GNSS antennas on top with ground planes, battery between",
     0.8, -15.0, -20.0, 3.0, 10.0),
]


def isolation(f_hz, d, gt, gr, pol, sh):
    fspl = 20 * np.log10(4 * np.pi * d * f_hz / 299792458.0)
    return fspl - gt - gr + pol + sh


# ---------------------------------------------------------------------------------------------------------------
# 4. The transmitter in the GNSS groups
# ---------------------------------------------------------------------------------------------------------------
GROUPS = {"L1/E1 (+-12 MHz)": (1563.4e6, 1587.4e6), "B1I": (1559e6, 1563.4e6), "G1": (1597e6, 1610e6),
          "L5/E5a": (1164e6, 1191e6), "E5b/B2I": (1197e6, 1217e6), "L2C": (1215.6e6, 1239.6e6), "G2": (1242e6, 1251e6)}
USERS = {"L1/E1 (+-12 MHz)": "pod, F9P", "B1I": "pod, F9P", "G1": "pod, F9P", "L5/E5a": "tri-band pod only",
         "E5b/B2I": "F9P (L2 band)", "L2C": "F9P (L2 band)", "G2": "F9P (L2 band)"}
P_JACK = -15.0                       # dBm in band at the jack, attenuator at 0 dB (the brief's figure)
BANDS = {  # band: (pass band for the in-band PSD, bandwidth Hz, chain key, notched chain key, today's pattern, notched)
    "A 10-350": ((10e6, 350e6), 340e6, "A|A-1", None, "build/pattern_lb_6000.txt", "build/pattern_lb_6000.txt"),
    "B 200-1100": ((200e6, 1100e6), 900e6, "B|B-1", None, "build/gnss_timing/pattern_B_200-1100_no_notch.txt",
                   "build/gnss_timing/pattern_B_200-1100_notch_1164-1257_1559-1610.txt"),
    "C 900-1875": ((900e6, 1875e6), 924e6, "C|C-4", "L25|C-4+L2L5", "build/gnss_timing/pattern_C_900-1875_L1grp.txt",
                   "build/gnss_timing/pattern_C_900-1875_L1grp_L2grp.txt"),
    "D 200-1875": ((200e6, 1875e6), 1624e6, "D|D-1", "L25|D-1+L2L5", "build/gnss_timing/pattern_D_200-1875_L1grp.txt",
                   "build/gnss_timing/pattern_D_200-1875_L1grp_L2grp.txt"),
}
F_GRID = np.unique(np.concatenate([np.geomspace(0.5e6, 10e6, 41), np.linspace(10e6, 400e6, 391),
                                   np.linspace(400e6, 2.0e9, 321), np.linspace(1.40e9, 1.80e9, 401),
                                   np.linspace(2.0e9, 8.0e9, 301)]))      # sim/filters_bank.py's F
MEAN_LOSS = {"A|A-1": 1.98, "B|B-1": 2.41, "C|C-4": 4.27, "D|D-1": 2.80, "L25|C-4+L2L5": 5.44, "L25|D-1+L2L5": 4.85}


def pattern_rel(path, band):
    """Line powers of a pattern relative to its in-band mean (GNSS groups excluded), with the NRZ shape."""
    s = open(os.path.join(ROOT, path)).read().strip()
    b = np.array([1.0 if c == "1" else -1.0 for c in s if c in "01"])
    n = len(b)
    p = np.abs(np.fft.rfft(b)) ** 2
    f = np.fft.rfftfreq(n, 1 / 3.75e9)
    p = p * np.sinc(f / 3.75e9) ** 2
    inb = (f >= band[0]) & (f <= band[1])
    for lo, hi in list(GROUPS.values()) + [(1258e6, 1300e6)]:
        inb &= ~((f >= lo) & (f <= hi))
    frac = p[inb].sum() / p[1:].sum()
    return f, p / p[inb].mean(), frac


def filter_rel(curves, key):
    """Filter loss relative to the band's mean pass-band loss (span), positive dB = rejection, on F_GRID."""
    return -curves[key + "|span"] - MEAN_LOSS[key], -curves[key + "|p97_5"] - MEAN_LOSS[key]


def group_psd(f_line, p_rel, f_rej, lo, hi):
    """Mean (linear) of pattern level minus filter rejection over a group; dB relative to in-band PSD."""
    m = (f_line >= lo) & (f_line <= hi)
    rej = np.interp(f_line[m], F_GRID, f_rej)
    return db(np.mean(p_rel[m] * 10 ** (-rej / 10)))


def main():
    os.makedirs(OUT, exist_ok=True)
    res = {}
    # ---- 1. level plan
    md.append("## 1. Level plan, one L1 lane\n")
    lv = {}
    for g in (28.0, 35.0):
        c = cascade(g)
        lv[g] = c
        md.append("Antenna LNA gain %.0f dB, system NF %.1f dB at the element; splitter and cables %.1f dB; pod input "
                  "noise %.1f dBm/Hz (%.1f dBm in the chain's %.1f MHz noise bandwidth); pad %d dB; pod NF %.2f dB; "
                  "system NF with the pod %.3f dB; sampler noise %.1f dBm (sigma %.0f mV)\n" %
                  (g, NF_SYS_ANT, sum(x for _, x in CABLE_SPLIT), c["psd_pod_in"], c["p_pod_in"], c["enbw_mhz"],
                   c["pad_db"], c["nf_pod"], c["nf_sys"], c["p_sampler"], c["sigma_mv"]))
        table(["stage", "gain dB", "NF dB", "noise PSD out dBm/Hz", "noise power out dBm", "input P1dB headroom dB"],
              c["rows"])
    res["level_plan"] = {str(k): {kk: vv for kk, vv in v.items() if kk != "rows"} for k, v in lv.items()}

    # ---- 2. C/N0 of typical satellites
    ob = json.load(open(os.path.join(OUT, "onebit_gnss.json")))
    loss1 = ob["cases"]["L1 group only (1559-1606 MHz)"]["analytic_loss_db"]
    sats = [("GPS L1 C/A", -128.5, "GPS L1 C/A"), ("Galileo E1 B+C", -127.0, "Galileo E1 (BOC(1,1))"),
            ("BeiDou B1I (MEO)", -133.0, "BeiDou B1I"), ("GLONASS G1", -131.0, "GLONASS G1 (k=0)")]
    md.append("## 2. C/N0 at the pod's processing, after the one-bit loss\n")
    md.append("Minimum received power at 0 dBic from each system's ICD; typical is the minimum + 3 dB. "
              "Antenna gain +3 dBic at zenith, -3 dBic at 15 deg elevation (assumed). N0 from the system NF with the "
              "pod, 28 dB antenna.\n")
    n0 = K_DBM + lv[28.0]["nf_sys"]
    rows = []
    for name, pmin, key in sats:
        l1b = loss1[key]
        rows.append((name, "%.1f" % pmin, "%.1f" % (pmin + 3 + 3 - n0 + l1b), "%.1f" % (pmin + 3 - 3 - n0 + l1b),
                     "%.2f" % l1b))
    table(["signal", "min. power dBm", "C/N0 zenith dB-Hz", "C/N0 15 deg dB-Hz", "one-bit loss dB"], rows)
    res["cn0_rows"] = rows

    # ---- 3. isolation
    md.append("## 3. Over-the-air isolation, drone transmit antenna to a GNSS antenna (free-space estimate)\n")
    rows, iso = [], {}
    for name, d, gt, gr, pol, sh in GEOMS:
        i12, i16 = isolation(1.22e9, d, gt, gr, pol, sh), isolation(1.58e9, d, gt, gr, pol, sh)
        iso[name.split(":")[0]] = i12
        rows.append((name, d, gt, gr, pol, sh, "%.0f" % i12, "%.0f" % i16))
    table(["geometry", "d m", "G_tx dBi", "G_gnss dBic", "pol. dB", "shadow dB", "iso 1.22 GHz", "iso 1.58 GHz"], rows)
    res["isolation_db"] = iso

    # ---- 4. self-interference
    curves = np.load(os.path.join(BUILD, "integrated_filters_curves.npz"))
    n0_el = K_DBM + NF_SYS_ANT
    md.append("## 4. The drone's transmitter at its own GNSS antennas\n")
    md.append("PSD at the jack in each group = %.0f dBm spread over the band, times the pattern's level there "
              "(relative to its in-band mean), times the filter's rejection (relative to its pass band). "
              "I/N at the antenna element against N0 = %.1f dBm/Hz; 'C/N0 loss' = 10 log(1 + I/N). Isolations: poor "
              "%.0f, typical %.0f, good %.0f dB at 1.22 GHz.\n" % (P_JACK, n0_el, iso["poor"], iso["typical"],
                                                                 iso["good"]))
    si = {}
    rows = []
    for bname, (pb, bw, ck, ck_n, pat_today, pat_notch) in BANDS.items():
        p_in = P_JACK - db(bw)
        for variant, pat, key in (("today's pattern", pat_today, ck), ("GNSS-notched pattern", pat_notch, ck),
                                  ("notched pattern + L2/L5 analog notches", pat_notch, ck_n)):
            if key is None:
                continue
            fl, pr, frac = pattern_rel(pat, pb)
            rej_typ, rej_worst = filter_rel(curves, key)
            for g, (lo, hi) in GROUPS.items():
                rel = group_psd(fl, pr, rej_typ, lo, hi)
                rel_w = group_psd(fl, pr, rej_worst, lo, hi)
                psd = p_in + rel
                cn = {k: db(1 + 10 ** ((psd - v - n0_el) / 10)) for k, v in iso.items()}
                req = psd - (n0_el - 10)
                si.setdefault(bname, {}).setdefault(variant, {})[g] = dict(
                    psd_jack=round(psd, 1), psd_jack_worst_board=round(p_in + rel_w, 1), rel_db=round(rel, 1),
                    cn0_loss_db={k: round(v, 2) for k, v in cn.items()}, iso_needed_db=round(req, 1))
                rows.append((bname, variant, g, USERS[g], "%.1f" % rel, "%.0f" % psd, "%.1f" % cn["poor"],
                             "%.1f" % cn["typical"], "%.1f" % cn["good"], "%.0f" % req))
    table(["band", "pattern / filter", "group", "who uses it", "PSD re. in-band dB", "PSD at jack dBm/Hz",
           "C/N0 loss, poor iso", "typical iso", "good iso", "iso for I/N = -10 dB"], rows)
    res["self_interference"] = si

    # ---- 5. on-pod: TX flip-flop output into the front-end input
    md.append("## 5. On the pod: transmit flip-flop output to the GNSS front-end input\n")
    p_ff = -0.3                                   # dBm, the flip-flop's output into the balun (PLAN.md section 5)
    rows = []
    onpod = {}
    for bname, (pb, bw, ck, ck_n, pat_today, pat_notch) in BANDS.items():
        for variant, pat in (("today's pattern", pat_today), ("GNSS-notched pattern", pat_notch)):
            fl, pr, frac = pattern_rel(pat, pb)
            p_in = p_ff + db(frac) - db(bw)       # the flip-flop's in-band PSD (no filter yet)
            for g in ("L1/E1 (+-12 MHz)", "G1", "L5/E5a", "E5b/B2I"):
                lo, hi = GROUPS[g]
                m = (fl >= lo) & (fl <= hi)
                psd = p_in + db(np.mean(pr[m]))
                need = {}
                for ga in (28.0, 35.0):
                    need[ga] = psd - (lv[ga]["psd_pod_in"] - 10)
                onpod.setdefault(bname, {}).setdefault(variant, {})[g] = dict(psd_ff=round(psd, 1),
                                                                             iso_needed={str(k): round(v, 1) for k, v in need.items()})
                rows.append((bname, variant, g, "%.0f" % psd, "%.0f" % need[28.0], "%.0f" % need[35.0]))
    table(["band", "pattern", "group", "flip-flop PSD dBm/Hz", "isolation needed, 28 dB antenna",
           "35 dB antenna"], rows)
    res["on_pod"] = onpod

    # ---- 6. re-radiation loop
    md.append("## 6. Re-radiation: GNSS front end -> transmit jack -> air -> GNSS antenna\n")
    md.append("Loop gain G = (antenna LNA gain - splitter/cables) + S21(pod GNSS input -> TX jack) - isolation. "
              "The loop returns a delayed copy of every satellite's signal with relative amplitude a = 10^(G/20); "
              "its carrier-phase bias is at most atan(a) / (2 pi f_L1), common to all satellites.\n")
    rows = []
    for gl in (-10, -20, -30, -40):
        a = 10 ** (gl / 20)
        bias = np.degrees(np.arctan(a))
        rows.append(("%d" % gl, "%.3f" % a, "%.2f" % bias, "%.1f" % (bias / 360 / 1575.42e6 * 1e12)))
    table(["loop gain dB", "a", "max carrier bias deg", "max bias ps"], rows)
    rows = []
    loop = {}
    for ga in (28.0, 35.0):
        for k, v in iso.items():
            s21 = -30 - (ga + sum(x for _, x in CABLE_SPLIT)) + isolation(1.58e9, *[g for g in GEOMS if g[0].startswith(k)][0][1:])
            internal = s21 - (lv[ga]["p_sampler"] - lv[ga]["p_pod_in"])
            loop["%s_%d" % (k, ga)] = dict(s21_max_db=round(s21, 1), internal_coupling_max_db=round(internal, 1))
            rows.append(("%.0f" % ga, k, "%.0f" % s21, "%.0f" % internal, "%.0f" % (internal - 8)))
    table(["antenna gain dB", "isolation case", "S21 pod GNSS in -> TX jack, max dB (G = -30 dB)",
           "coupling from the sampler's input node to the jack, max dB",
           "from the sampler's output (one-bit, +8 dB in band), max dB"], rows)
    res["loop"] = loop

    # ---- 7. aliases
    md.append("## 7. What folds onto each GNSS band at 3.75 GS/s (to 8 GHz)\n")
    fs = 3.75e9
    rows = []
    emitters = [(2110e6, 2200e6, "cellular downlink (B1, B4/B66, AWS)"), (2400e6, 2483.5e6, "2.4 GHz ISM: RC link, Wi-Fi"),
                (2496e6, 2690e6, "LTE B7/B41, NR n41"), (4900e6, 5000e6, "4.9 GHz public safety"),
                (5150e6, 5350e6, "5 GHz Wi-Fi U-NII-1/2"), (5650e6, 5945e6, "5.8 GHz FPV video, U-NII-3, DSRC"),
                (6100e6, 6500e6, "Wi-Fi 6E")]
    for gname, (lo, hi), bset in (("L1 group", (1559e6, 1610e6), [og.B_L1]), ("L2 group", (1197e6, 1257e6), [og.B_L2]),
                                  ("L5/E5a", (1164e6, 1191e6), [og.B_L5])):
        for k in (1, 2, 3):
            for s in (-1, 1):
                a_, b_ = sorted((k * fs + s * lo, k * fs + s * hi))
                if b_ > 8e9:
                    continue
                rej = -db(og.chain_power(np.array([(a_ + b_) / 2]), bset)[0])
                who = "; ".join(e[2] for e in emitters if e[0] < b_ and e[1] > a_) or "-"
                rows.append((gname, "%.0f-%.0f" % (a_ / 1e6, b_ / 1e6), "%d fs %s f" % (k, "+" if s > 0 else "-"),
                             who, "%.0f" % rej))
    table(["band", "source range MHz", "fold", "emitters there", "chain rejection dB (4 SAWs, 90 dB leak floor)"], rows)

    json.dump(res, open(os.path.join(OUT, "budget.json"), "w"), indent=1, default=float)
    open(os.path.join(OUT, "budget.md"), "w").write("\n".join(md) + "\n")
    print("\n".join(md))
    plot(curves, iso, n0_el)


def plot(curves, iso, n0_el):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    ink, ink2, grid = "#0b0b0b", "#52514e", "#e4e3df"
    cols = {"A 10-350": "#2a78d6", "B 200-1100": "#eb6834", "C 900-1875": "#1baf7a", "D 200-1875": "#eda100"}
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.6), sharey=True)
    for ax, variant, title in ((axes[0], 0, "(a) today's patterns and filters"),
                               (axes[1], 1, "(b) GNSS-group notches in the pattern, + L2/L5 analog notches in C, D")):
        for bname, (pb, bw, ck, ck_n, pat_today, pat_notch) in BANDS.items():
            pat = pat_today if variant == 0 else pat_notch
            key = ck if (variant == 0 or ck_n is None) else ck_n
            fl, pr, frac = pattern_rel(pat, pb)
            rej, _ = filter_rel(curves, key)
            m = (fl >= 1.10e9) & (fl <= 1.65e9)
            lev = P_JACK - db(bw) + db(pr[m]) - np.interp(fl[m], F_GRID, rej) - iso["typical"]
            k = 8                                       # smooth over 5 MHz of lines for display
            lev_s = db(np.convolve(10 ** (lev / 10), np.ones(k) / k, "same"))
            ax.plot(fl[m] / 1e6, lev_s, color=cols[bname], lw=1.6, label=bname)
        ax.axhline(n0_el, color=ink, lw=1.2, ls="--")
        ax.axhline(n0_el - 10, color=ink2, lw=0.8, ls=":")
        ax.text(1300, n0_el + 1, "thermal noise N0 at the antenna", fontsize=8, color=ink, va="bottom")
        ax.text(1300, n0_el - 9, "N0 - 10 dB (0.4 dB C/N0 loss)", fontsize=8, color=ink2, va="bottom")
        for lo, hi, lab, y in ((1164, 1191, "L5\nE5a", -132), (1197, 1217, "E5b\nB2I", -132), (1215.6, 1239.6, "L2C", -141),
                               (1242, 1251, "G2", -132), (1559, 1610, "L1 E1\nB1I G1", -132)):
            ax.axvspan(lo, hi, color=grid, zorder=0)
            ax.text((lo + hi) / 2, y, lab, ha="center", va="top", fontsize=6.5, color=ink2)
        ax.set_xlim(1100, 1650)
        ax.set_ylim(-225, -130)
        ax.set_title(title, loc="left", fontsize=9.5, color=ink)
        ax.set_xlabel("MHz", color=ink2)
        ax.grid(True, color=grid, lw=0.6)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
    axes[0].set_ylabel("drone TX PSD at a GNSS antenna, dBm/Hz (%.0f dB isolation)" % iso["typical"], color=ink2)
    axes[0].legend(loc="lower left", fontsize=8, frameon=False, title="band at -15 dBm", title_fontsize=8)
    fig.suptitle("The drone's own transmitter at its GNSS antennas, typical isolation", x=0.01, ha="left",
                 fontsize=11, color=ink)
    fig.tight_layout()
    fig.savefig(PNG, dpi=130)
    print("wrote", PNG)


if __name__ == "__main__":
    main()
