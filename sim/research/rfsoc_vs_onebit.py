#!/usr/bin/env python3
"""sim/research/rfsoc_vs_onebit.py - the numbers and figures of docs/research/RFSOC_VS_ONEBIT.md.

Compares, in band D (200-1875 MHz with the GNSS stops), the best one-bit pattern this pod can play against a 14-bit
RFSoC 4x2 DAC playing a Zadoff-Chu chirp over the same comb, and tabulates the two systems' timing and lab-to-flight
budgets and the scorecard.

1. Patterns. A 30,000-bit pattern (alias 8 us, the AccumulateAndDump limit's largest round number: 32,000 samples at
   4 GS/s) made by a one-bit sigma-delta modulator with an 11-zero notch NTF over the L5, L2 and L1 groups, driven by
   a chirp, then polished bit by bit with sim/onebit_spectra.design()'s cost (mean 1/p over the in-band lines plus
   w * the notch power). w sets the trade between notch depth and line evenness; three values are kept. Today's
   6000-bit band-D pattern (build/gnss_timing/pattern_D_200-1875_L1grp_L2grp_L5.txt) is the reference.
2. The pod's waveform at the flip-flop: ideal NRZ bits at 3.75 Gb/s, NB7V52M edges (35 ps 20-80 %: a Gaussian
   low-pass, -3 dB at 7 GHz), and two hardware floors the bits cannot design away:
   - duty-cycle distortion (DCD): every high bit shorter by delta, an impulse of area -delta at every transition (the
     sign does not change the floor). Its lines follow the transition sequence's spectrum, which has no notches. The NB7V52M does not publish DCD;
     1-3 ps is assumed;
   - random edge jitter, sigma 0.2-0.8 ps (NB7V52M typical and maximum): a white floor 8 sigma^2 rho fb.
3. The DAC: the same band's lines at 4.0 GS/s (32,000 samples, the same 125 kHz comb), GNSS bins empty, peak at 0.9 of
   full scale, a static polynomial set to the data sheet's distortion (HD2 = HD3 = -72 dBc at full scale, which gives
   IMD3 -74.5 dBc at -6 dBFS a tone: DS926 ZU4xDR Table 5 at 1.9 GHz, -74.2), 14-bit quantisation, NRZ hold (images
   at m fs +- f), a 6 GHz analog roll-off and NSD -160 dBm/Hz (DS926 Table 5: -158 to -164). Also at 8 GS/s
   (2x interpolation in the RF-DAC; the 4x2's -1 part allows 8.92 GS/s in modes 2-4).
4. Filters: the pod's chains D-1 and D-1+L2L5 (build/integrated_filters_curves.npz, sim/integrated_filters), and for
   the DAC the Mini-Circuits LFCG-1800+ alone (its own .s2p at +25 C; its -55 and +125 C files give its tempco).
5. Self-interference into the drone's ZED-F9Ps (FRONTEND.md section 3.2's method), the timing budgets
   (FRONTEND.md 4.2 against the RFSoC's), lab-to-flight stability and the scorecard.

Writes build/research/rfsoc_vs_onebit.json, build/research/pattern_D_sd30000_w*.txt (cached; --redesign remakes
them, about a minute) and docs/images/research/rfsoc_vs_onebit_{spectra,timing,stability,scorecard}.png.
Every number is simulated (S) or estimated (E) unless marked measured (M) or published (P); nothing here was measured
on a pod or on the RFSoC's DAC.

Needs (read only): build/integrated_filters_{curves.npz,grid.npy} (sim/integrated_filters/chains.py),
build/gnss_timing/pattern_D_200-1875_L1grp_L2grp_L5.txt (sim/gnss_timing/pattern_notch_check.py), Mini-Circuits'
LFCG-1800+ .s2p files in sim/integrated_filters/LFCG-1800+/, numba (the pattern design) and matplotlib.

    python3 sim/research/rfsoc_vs_onebit.py [--redesign]
"""
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SIM = os.path.dirname(HERE)
ROOT = os.path.dirname(SIM)
sys.path.insert(0, os.path.join(SIM, "integrated_filters"))
import chains as CH  # noqa: E402  (read_s2p only)

OUT = os.path.join(ROOT, "build", "research")
IMG = os.path.join(ROOT, "docs", "images", "research")
OUT_JSON = os.path.join(OUT, "rfsoc_vs_onebit.json")

FB = 3.75e9                      # pod bit rate
FS = 4.0e9                       # RFSoC 4x2 DAC and ADC rate as built (RFSoC-MTS-GPSDO.md)
BAND = (200e6, 1875e6)           # throw D
GROUPS = {"L5/E5a": (1164e6, 1191e6), "L2 group": (1197e6, 1257e6), "L1 group": (1559e6, 1610e6)}
N_POD = 30000                    # 8.0 us, 125 kHz comb; 32,000 samples at 4 GS/s
N_DAC = 32000                    # the same comb at 4 GS/s
EDGE_F3DB = 7e9                  # NB7V52M 35 ps 20-80 %: Gaussian, -3 dB at 7 GHz
DAC_BW = 6e9                     # DS926: 6 GHz full-power bandwidth
P_FF_DBM = -0.3                  # flip-flop output, ±1 waveform (FRONTEND.md 3.3)
P_FS_DAC_DBM = 1.0               # DAC full-scale sine at the SMA (E: DS926 allows -18.5..+6.5 dBm; 20 mA, balun)
NSD_DAC = -160.0                 # dBm/Hz (DS926 ZU4xDR Table 5: -158.2 at 32 mA, -163.5 at 6.4 mA, 1.9 GHz)
A2, A3 = 5.0e-4, 1.0e-3          # HD2 = a2/2, HD3 = a3/4 at full scale: -72 dBc each
N0 = -171.5                      # dBm/Hz at the GNSS antenna element (FRONTEND.md 3.2)
P_JACK_POD = -16.9               # dBm in band D at the jack, 0 dB attenuation (README)
ISOLATIONS = {"poor": 32.0, "typical": 55.0, "good": 80.0}   # FRONTEND.md 3.1 at 1.22 GHz


def masks(f):
    f = np.round(f)                  # line frequencies are exact multiples of fs/n; rfftfreq's rounding is not
    notch = np.zeros(len(f), bool)
    for lo, hi in GROUPS.values():
        notch |= (f >= lo) & (f <= hi)
    inb = (f >= BAND[0]) & (f <= BAND[1]) & ~notch
    return inb, notch


# ------------------------------------------------------------------------------------------------ 1 the patterns
def ntf(zeros_hz, r, fs=FB):
    B, A = np.array([1.0]), np.array([1.0])
    for fz in zeros_hz:
        w = 2 * np.pi * fz / fs
        B = np.convolve(B, [1, -2 * np.cos(w), 1])
        A = np.convolve(A, [1, -2 * r * np.cos(w), r * r])
    return B, A


def chirp_lines(n, fs, amp=None):
    """A real periodic waveform of n samples: flat lines over band D less the GNSS groups, quadratic (chirp) phase."""
    f = np.fft.rfftfreq(n, 1 / fs)
    inb, _ = masks(f)
    k = np.where(inb)[0]
    X = np.zeros(len(f), complex)
    X[k] = np.exp(1j * np.pi * np.arange(len(k)) ** 2 / len(k))
    x = np.fft.irfft(X, n)
    return x / np.sqrt(np.mean(x ** 2)) * amp if amp else x


def design_patterns():
    from numba import njit

    @njit(cache=False)
    def sdm(u, c, a, periods):
        n, K = len(u), len(c)
        eh, fh, y = np.zeros(K), np.zeros(K), np.zeros(n)
        for _ in range(periods):
            for i in range(n):
                fsum = 0.0
                for k in range(K):
                    fsum += c[k] * eh[k] - a[k] * fh[k]
                w = u[i] + fsum
                yy = 1.0 if w >= 0 else -1.0
                for k in range(K - 1, 0, -1):
                    eh[k] = eh[k - 1]
                    fh[k] = fh[k - 1]
                eh[0] = yy - w
                fh[0] = fsum
                y[i] = yy
        return y

    @njit(cache=False)
    def polish(x, kb, kn, wb2, w_notch, passes, seed):
        n, Kb, Kn = len(x), len(kb), len(kn)
        np.random.seed(seed)
        cr = np.cos(-2 * np.pi * np.arange(n) / n)
        ci = np.sin(-2 * np.pi * np.arange(n) / n)
        Xbr, Xbi, Xnr, Xni = np.zeros(Kb), np.zeros(Kb), np.zeros(Kn), np.zeros(Kn)
        for i in range(n):
            for j in range(Kb):
                m = (kb[j] * i) % n
                Xbr[j] += x[i] * cr[m]
                Xbi[j] += x[i] * ci[m]
            for j in range(Kn):
                m = (kn[j] * i) % n
                Xnr[j] += x[i] * cr[m]
                Xni[j] += x[i] * ci[m]
        sc = 2.0 / n / n
        s1, s2 = 0.0, 0.0
        for j in range(Kb):
            s1 += 1.0 / ((Xbr[j] ** 2 + Xbi[j] ** 2) * wb2[j] * sc)
        for j in range(Kn):
            s2 += (Xnr[j] ** 2 + Xni[j] ** 2) * sc
        best = s1 / Kb / Kb + w_notch * s2 / Kn * Kb
        for _ in range(passes):
            flips = 0
            order = np.random.permutation(n)
            for ii in range(n):
                i = order[ii]
                d = -2.0 * x[i]
                t1, t2 = 0.0, 0.0
                for j in range(Kb):
                    m = (kb[j] * i) % n
                    a = Xbr[j] + d * cr[m]
                    b = Xbi[j] + d * ci[m]
                    t1 += 1.0 / ((a * a + b * b) * wb2[j] * sc)
                for j in range(Kn):
                    m = (kn[j] * i) % n
                    a = Xnr[j] + d * cr[m]
                    b = Xni[j] + d * ci[m]
                    t2 += (a * a + b * b) * sc
                c = t1 / Kb / Kb + w_notch * t2 / Kn * Kb
                if c < best:
                    best = c
                    flips += 1
                    for j in range(Kb):
                        m = (kb[j] * i) % n
                        Xbr[j] += d * cr[m]
                        Xbi[j] += d * ci[m]
                    for j in range(Kn):
                        m = (kn[j] * i) % n
                        Xnr[j] += d * cr[m]
                        Xni[j] += d * ci[m]
                    x[i] = -x[i]
            if flips == 0:
                break
        return x

    zeros = [1167e6, 1177.5e6, 1188e6, 1201e6, 1217e6, 1233e6, 1250e6, 1562e6, 1576e6, 1591e6, 1606e6]
    B, A = ntf(zeros, 0.96)
    u = chirp_lines(N_POD, FB, amp=0.45)
    raw = sdm(u, (B - A)[1:], A[1:], 8)
    f = np.fft.rfftfreq(N_POD, 1 / FB)
    inb, notch = masks(f)
    kb, kn = np.where(inb)[0].astype(np.int64), np.where(notch)[0].astype(np.int64)
    wb2 = np.sinc(f[kb] / FB) ** 2
    os.makedirs(OUT, exist_ok=True)
    save_bits(raw, "pattern_D_sd30000_raw.txt")
    for w in (30, 300, 3000):
        save_bits(polish(raw.copy(), kb, kn, wb2, float(w), 12, 1), "pattern_D_sd30000_w%d.txt" % w)


def save_bits(x, name):
    open(os.path.join(OUT, name), "w").write("".join("1" if b > 0 else "0" for b in x) + "\n")


def load_bits(path):
    s = open(path).read().strip()
    return np.array([1.0 if c == "1" else -1.0 for c in s])


# ------------------------------------------------------------------------------------------------ 2-3 the lines
def gauss_lp(f, f3):
    return np.exp(-np.log(2) / 2 * (f / f3) ** 2)


def pod_lines(bits, fmax, dcd_s=0.0):
    """Complex line amplitudes of the repeating NRZ waveform (±1), out to fmax, with the flip-flop's edges.
    dcd_s: every high bit shorter by dcd_s (an impulse of area -dcd_s at each transition)."""
    n = len(bits)
    X = np.fft.fft(bits) / n
    trans = (bits != np.roll(bits, 1)).astype(float)
    D = np.fft.fft(trans) / n
    k = np.arange(1, int(fmax * n / FB) + 1)
    f = k * FB / n
    h = gauss_lp(f, EDGE_F3DB)
    a = X[k % n] * np.sinc(f / FB) * np.exp(-1j * np.pi * f / FB) * h
    e = -(dcd_s * FB) * D[k % n] * h
    return f, a, e


def dac_samples(n, fs):
    x = chirp_lines(n, fs)
    x = 0.9 * x / np.max(np.abs(x))
    y = x + A2 * x ** 2 + A3 * x ** 3
    y = y - np.mean(y)
    return np.round(y * 8191) / 8191, x


def dac_lines(y, fs, fmax):
    n = len(y)
    Y = np.fft.fft(y) / n
    k = np.arange(1, int(fmax * n / fs) + 1)
    f = k * fs / n
    h = 1 / np.sqrt(1 + (f / DAC_BW) ** 4)            # 2-pole Butterworth magnitude, -3 dB at 6 GHz
    return f, Y[k % n] * np.sinc(f / fs) * np.exp(-1j * np.pi * f / fs) * h


def onesided(a):
    return 2 * np.abs(a) ** 2


def rel_stats(f, p, extra=None):
    """Mean in-band line power, notch levels and evenness of one spectrum (powers per line)."""
    inb, notch = masks(f)
    ref = p[inb].mean()
    out = {"inband_fraction_of_total": float(p[inb].sum() / p.sum())}
    db = 10 * np.log10(np.maximum(p[inb], 1e-30) / ref)
    out["ripple_rms_db"] = float(db.std())
    out["weakest_db"] = float(db.min())
    out["effective_fraction"] = float(len(p[inb]) / np.sum(ref / np.maximum(p[inb], 1e-30)))
    for g, (lo, hi) in GROUPS.items():
        sel = (f >= lo) & (f <= hi)
        out["notch_mean_db_" + g] = float(10 * np.log10(p[sel].mean() / ref))
        out["notch_worst_line_db_" + g] = float(10 * np.log10(p[sel].max() / ref))
    out["notch_mean_db"] = float(np.mean([out["notch_mean_db_" + g] for g in GROUPS]))
    return out, ref


def binned(f, p, ref, df_line, lo, hi, width):
    """Lines summed into bins, as a density relative to the in-band mean density (ref per df_line)."""
    edges = np.arange(lo, hi + width, width)
    idx = np.digitize(f, edges) - 1
    ok = (idx >= 0) & (idx < len(edges) - 1)
    s = np.bincount(idx[ok], weights=p[ok], minlength=len(edges) - 1)
    dens = s / width
    return 0.5 * (edges[1:] + edges[:-1]), 10 * np.log10(np.maximum(dens / (ref / df_line), 1e-30))


# ------------------------------------------------------------------------------------------------ 4 filters
def filter_db(name, f):
    g = np.load(os.path.join(ROOT, "build", "integrated_filters_grid.npy"))
    d = np.load(os.path.join(ROOT, "build", "integrated_filters_curves.npz"))
    return np.interp(f, g, d[name], right=d[name][-1])


def lfcg1800():
    fd = os.path.join(SIM, "integrated_filters", "LFCG-1800+")
    out = {}
    for T, tag in ((-55, "Minus55"), (25, "Plus25"), (125, "Plus125")):
        f, S = CH.read_s2p(os.path.join(fd, "LFCG-1800+_%sdegC.s2p" % tag))
        out[T] = (f, S[:, 1, 0])
    return out


def lfcg_db(lf, f):
    f0, s = lf[25]
    return np.interp(f, f0, 20 * np.log10(np.abs(s)), right=-80.0)


def lfcg_tempco(lf):
    """Per degree C, from the vendor's -55 and +125 C files: worst in-band |S21| change and the phase at 1.5 GHz."""
    f0 = lf[25][0]
    sel = (f0 >= BAND[0]) & (f0 <= BAND[1])
    m = {T: 20 * np.log10(np.abs(lf[T][1])) for T in lf}
    ph = {T: np.unwrap(np.angle(lf[T][1])) for T in lf}
    dmag = np.max(np.abs(m[125][sel] - m[-55][sel])) / 180.0
    dph = (np.interp(1.5e9, f0, ph[125]) - np.interp(1.5e9, f0, ph[-55])) / 180.0
    return float(dmag), float(np.degrees(dph))


# ------------------------------------------------------------------------------------------------ 5 budgets
# Timing, drone chirp clock minus ground ADC clock, 1 sigma, ps, smoothed 10-100 s (FRONTEND.md 4.2 for the pod).
# (label, pod, rfsoc_as_written, rfsoc_best, kind) - kind: which column differs and why (see the .md).
TIMING = [
    ("chirp launch vs GNSS sample clock\n(non-common path)", 0.1, 15.0, 1.0),
    ("GNSS front end on the board", 1.4, 15.0, 2.0),
    ("transmit chain after the launch point", 1.0, 5.0, 1.0),
    ("ADCLK944 skew (pod only)", 0.1, 0.0, 0.0),
    ("GNSS antenna LNA (drone)", 5.0, 5.0, 5.0),
    ("cable and splitter (drone)", 3.4, 3.4, 3.4),
    ("carrier thermal noise", 0.1, 0.1, 0.1),
    ("carrier multipath", 3.0, 3.0, 2.1),
    ("troposphere, ground to drone", 8.0, 8.0, 8.0),
    ("antenna phase-centre variation", 3.0, 3.0, 3.0),
    ("interpolation between epochs", 1.0, 1.0, 1.0),
    ("ground station antenna, cable, front end", 4.0, 4.0, 4.0),
]
TIMING_RANGES = {   # the RFSoC as written: the low and high ends behind the middle values above (E)
    "chirp launch vs GNSS sample clock\n(non-common path)": (5.0, 45.0),
    "GNSS front end on the board": (5.0, 45.0),
    "transmit chain after the launch point": (2.0, 10.0),
}


def rss(v):
    return float(np.sqrt(np.sum(np.square(v))))


def stability(lf_tc):
    """Lab-to-flight change of the transmitted signal at 1.5 GHz: (label, phase ps (lo, mid, hi), mag dB (lo, mid, hi))."""
    dmag_c, dph_c = lf_tc                         # per C, the LFCG-1800+ (vendor data, P)
    ps_per_deg = 1e12 / (360 * 1.5e9)
    dT_board, dT_die = 15.0, 20.0                 # unheated RFSoC lab -> flight (E)
    unheated = {
        "LMX2594 (DAC) REF-to-output delay, 2.5 ps/C (P, TI)": ((2.5 * 10, 2.5 * dT_board, 2.5 * 25), None),
        "LMK04828 and its 160 MHz VCXO path, 0.5-2 ps/C (E)": ((0.5 * 10, 1.0 * dT_board, 2.0 * 25), None),
        "RF-DAC tile PLL and clock tree, 0.25-1 ps/C (E)": ((0.25 * 10, 0.5 * dT_die, 1.0 * 30), None),
        "RF-DAC output stage, 0.05-0.3 ps/C (E)": ((0.05 * 10, 0.15 * dT_die, 0.3 * 30), None),
        "RF-DAC full-scale current, 0.002-0.01 dB/C (E)": (None, (0.002 * 10, 0.004 * dT_die, 0.01 * 30)),
        "MABA-011118 balun, 0.05-0.15 ps/C, 0.001-0.003 dB/C (E)": ((0.5, 0.1 * dT_board, 0.15 * 25),
                                                                     (0.01, 0.002 * dT_board, 0.003 * 25)),
        "LFCG-1800+ image low-pass (P: vendor -55/+125 C data)": ((abs(dph_c) * ps_per_deg * 10,
                                                                    abs(dph_c) * ps_per_deg * dT_board,
                                                                    abs(dph_c) * ps_per_deg * 25),
                                                                   (dmag_c * 10, dmag_c * dT_board, dmag_c * 25)),
        "SMA, cable (as the pod's jack)": ((0.37, 0.6, 0.93), (0.001, 0.002, 0.004)),
    }

    def tot(terms, j):
        ph = [v[0][j] for v in terms.values() if v[0]]
        mg = [v[1][j] for v in terms.values() if v[1]]
        return rss(ph), rss(mg)

    lo, mid, hi = tot(unheated, 0), tot(unheated, 1), tot(unheated, 2)
    # Regulated: die held to +-2 C by a fan loop on SYSMON, board and analog chain in a box to +-2 C (E)
    reg = {k: (tuple(x * 2.0 / (dT_die if "RF-DAC" in k else dT_board) for x in (v[0][1], v[0][1], v[0][1]))
               if v[0] else None,
               tuple(x * 2.0 / (dT_die if "RF-DAC" in k else dT_board) for x in (v[1][1], v[1][1], v[1][1]))
               if v[1] else None) for k, v in unheated.items()}
    rmid = tot(reg, 1)
    configs = [
        # label, phase ps (lo, mid, hi), mag dB (lo, mid, hi), confidence
        ("One-bit pod, heated zone +-0.92 C", (1.1 / 360 / 1.5e9 * 1e12 * 1, 1.4 / 360 / 1.5e9 * 1e12,
                                               3.0 / 360 / 1.5e9 * 1e12), (0.027, 0.030, 0.050), "S/B"),
        ("RFSoC 4x2, unheated (die +-20 C, board +-15 C)", (lo[0], mid[0], hi[0]), (lo[1], mid[1], hi[1]), "E"),
        ("RFSoC 4x2, die and box regulated to +-2 C", (0.6 * rmid[0], rmid[0], 2.0 * rmid[0]),
         (0.6 * rmid[1], rmid[1], 2.0 * rmid[1]), "E"),
        ("RFSoC 4x2, unheated, with a DAC-to-ADC loopback\n(phase known; magnitude = ADC gain drift)",
         (1.0, 2.5, 4.0), (lo[1], mid[1], hi[1]), "E"),
    ]
    return unheated, configs, ps_per_deg


# ------------------------------------------------------------------------------------------------ figures
def style():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    SURF, INK, INK2, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3df"
    plt.rcParams.update({"figure.facecolor": SURF, "axes.facecolor": SURF, "savefig.facecolor": SURF,
                         "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2, "ytick.color": INK2,
                         "text.color": INK, "font.size": 11, "axes.titlesize": 12, "axes.grid": True,
                         "grid.color": GRID, "grid.linewidth": 0.8, "axes.spines.top": False,
                         "axes.spines.right": False, "lines.linewidth": 1.6, "legend.frameon": False})
    return plt, SURF, INK, INK2


BLUE, ORANGE, AQUA, LORANGE, DORANGE, LBLUE = "#2a78d6", "#eb6834", "#1baf7a", "#f4a98a", "#a8441c", "#8fb8ea"


def fig_spectra(S, path):
    plt, SURF, INK, INK2 = style()
    fig = plt.figure(figsize=(14, 13))
    gs = fig.add_gridspec(2, 2, height_ratios=[1, 1.05], hspace=0.45, wspace=0.22)
    ax = fig.add_subplot(gs[0, :])
    for lo, hi in GROUPS.values():
        ax.axvspan(lo / 1e9, hi / 1e9, color="#efeee9", lw=0, zorder=0)
    ax.axvspan(BAND[0] / 1e9, BAND[1] / 1e9, color="#f6f5f1", lw=0, zorder=0)
    ax.plot(S["wide"]["dac_f"], S["wide"]["dac_out"], color=BLUE, lw=1.4, label="14-bit DAC chirp at 4.0 GS/s, DAC output")
    ax.plot(S["wide"]["dac8_f"], S["wide"]["dac8_out"], color=LBLUE, lw=1.2,
            label="the same at 8.0 GS/s (2x interpolation)")
    ax.plot(S["wide"]["pod_f"], S["wide"]["pod_out"], color=ORANGE, lw=1.4,
            label="one-bit pattern (30,000 bits) at the flip-flop")
    ax.plot(S["wide"]["dac_f"], S["wide"]["dac_jack"], color=BLUE, lw=1.4, ls="--",
            label="DAC (4 GS/s) after an LFCG-1800+ low-pass")
    ax.plot(S["wide"]["pod_f"], S["wide"]["pod_jack"], color=DORANGE, lw=1.4, ls="--",
            label="pattern after the pod's D-1+L2L5 chain")
    ax.set_xlim(0, 8.5)
    ax.set_ylim(-110, 8)
    ax.set_xlabel("frequency (GHz)")
    ax.set_ylabel("dB relative to the in-band mean density\n(10 MHz bins)")
    ax.set_title("(a) Band D, 200-1875 MHz with the GNSS groups notched: everything out to 8.5 GHz", loc="left")
    bb = dict(boxstyle="round,pad=0.2", fc=SURF, ec="none", alpha=0.9)
    ax.text(1.04, 4, "band D", ha="center", fontsize=9.5, color=INK2)
    ax.annotate("pattern images (3.75 GHz - f)", xy=(2.45, -4), xytext=(2.75, 4.5), fontsize=9.5, color=DORANGE,
                bbox=bb, arrowprops=dict(arrowstyle="-", color=DORANGE, lw=0.8))
    ax.annotate("DAC images (4 GHz - f)", xy=(3.3, -12), xytext=(3.35, -33), fontsize=9.5, color=BLUE,
                bbox=bb, arrowprops=dict(arrowstyle="-", color=BLUE, lw=0.8))
    ax.annotate("DAC images at 8 GS/s (8 GHz - f)", xy=(7.0, -20), xytext=(6.3, -6), fontsize=9.5, color=BLUE,
                bbox=bb, arrowprops=dict(arrowstyle="-", color=BLUE, lw=0.8))
    ax.annotate("pattern images (3.75 GHz + f)", xy=(4.9, -17), xytext=(4.3, -50), fontsize=9.5, color=DORANGE,
                bbox=bb, arrowprops=dict(arrowstyle="-", color=DORANGE, lw=0.8))
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.13), fontsize=9.5, ncol=3)

    ax = fig.add_subplot(gs[1, 0])
    z = S["zoom"]
    for lo, hi in GROUPS.values():
        ax.axvspan(lo / 1e6, hi / 1e6, color="#efeee9", lw=0, zorder=0)
    ax.plot(z["f"], z["pod6000"], color=LORANGE, lw=1.2, label="one-bit, today's 6,000 bits")
    ax.plot(z["f"], z["pod_w3000"], color=ORANGE, lw=1.4, label="one-bit, 30,000 bits sigma-delta (w 3000)")
    ax.plot(z["f"], z["pod_w3000_dcd2"], color=ORANGE, lw=1.0, ls=":",
            label="  the same with 2 ps of duty-cycle distortion")
    ax.plot(z["f"], z["pod_w3000_l2l5"], color=DORANGE, lw=1.4, ls="--",
            label="  the same after D-1+L2L5 (ceramic notches)")
    ax.plot(z["f"], z["dac"], color=BLUE, lw=1.4, label="14-bit DAC, digital notch")
    ax.axhline(S["floors"]["dac_nsd_rel_db"], color=BLUE, lw=1.0, ls=":")
    ax.text(1290, S["floors"]["dac_nsd_rel_db"] + 1.2, "DAC noise floor, NSD -160 dBm/Hz", fontsize=9, color=BLUE)
    for sig, lab in ((0.5, "0.5"),):
        v = S["floors"]["pod_jitter_rel_db"][lab]
        ax.axhline(v, color=ORANGE, lw=1.0, ls="-.")
        ax.text(1290, v + 1.2, "pod: edge jitter %s ps rms (white)" % lab, fontsize=9, color=DORANGE)
    for g, (lo, hi) in GROUPS.items():
        ax.text((lo + hi) / 2e6 + (-12 if g.startswith("L5") else 8 if g.startswith("L2") else 0), 4,
                g.replace("/E5a", ""), ha="center", fontsize=9, color=INK2)
    ax.set_xlim(1100, 1700)
    ax.set_ylim(-105, 10)
    ax.set_xlabel("frequency (MHz)")
    ax.set_ylabel("dB relative to the in-band mean density (1 MHz bins)")
    ax.set_title("(b) The GNSS notches, at the converter (filters where marked)", loc="left")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.13), fontsize=9, ncol=2)

    ax = fig.add_subplot(gs[1, 1])
    T = S["tradeoff"]
    xs = [t["effective_fraction"] for t in T]
    ys = [t["notch_mean_db"] for t in T]
    for t in T:
        col = BLUE if t["kind"] == "dac" else ORANGE
        ax.plot(t["effective_fraction"], t["notch_mean_db"], "o", ms=9, color=col, mec=SURF, mew=2, zorder=3)
        ax.annotate(t["label"], (t["effective_fraction"], t["notch_mean_db"]), textcoords="offset points",
                    xytext=t.get("off", (8, 4)), fontsize=9.5, color=INK)
    pts = [(t["effective_fraction"], t["notch_mean_db"]) for t in T if t["kind"] == "sd"]
    pts.sort()
    ax.plot([p[0] for p in pts], [p[1] for p in pts], color=ORANGE, lw=1.2, alpha=0.6, zorder=2)
    lo, hi = S["floors"]["pod_dcd_rel_db"]["3"], S["floors"]["pod_dcd_rel_db"]["1"]
    ax.axhspan(lo, hi, color=LORANGE, alpha=0.25, lw=0)
    ax.text(0.03, (lo + hi) / 2, "pod floor: 1-3 ps duty-cycle distortion\n(unpublished for the NB7V52M)",
            fontsize=9, color=DORANGE, va="center")
    ax.axhline(S["floors"]["dac_nsd_rel_db"], color=BLUE, lw=1.0, ls=":")
    ax.text(0.03, S["floors"]["dac_nsd_rel_db"] - 3.5, "DAC noise floor (NSD): what a GNSS receiver sees",
            fontsize=9, color=BLUE)
    d = [t for t in T if t["kind"] == "dac"][0]
    ax.plot([d["effective_fraction"]] * 2, [d["notch_mean_db"], S["floors"]["dac_nsd_rel_db"]], color=BLUE, lw=1.2)
    ax.set_xscale("log")
    ax.set_xlim(0.02, 1.6)
    ax.set_ylim(-80, -5)
    ax.set_xlabel("effective in-band fraction (harmonic mean of the line powers; 1 = flat)")
    ax.set_ylabel("mean notch level over L5, L2 and L1 groups (dB)")
    ax.set_title("(c) Notch depth against line evenness", loc="left")
    fig.suptitle("One-bit pattern against a 14-bit DAC chirp, band D (simulated; filters from vendor data)",
                 x=0.01, ha="left", fontsize=13.5, fontweight="bold")
    fig.savefig(path, dpi=130, bbox_inches="tight")
    plt.close(fig)


def fig_timing(path):
    plt, SURF, INK, INK2 = style()
    labels = [t[0] for t in TIMING]
    cols = [("One-bit pod, sampler A (FRONTEND.md 4.2)", ORANGE, 1),
            ("RFSoC 4x2, Scheme 4 as written (E)", LBLUE, 2),
            ("RFSoC 4x2, best version (E)", BLUE, 3)]
    fig, ax = plt.subplots(figsize=(13, 9))
    y = np.arange(len(labels))[::-1]
    h = 0.26
    for j, (lab, col, idx) in enumerate(cols):
        v = np.array([t[idx] for t in TIMING])
        ax.barh(y + (1 - j) * h, v, height=h - 0.03, color=col, label=lab)
        if idx == 2:
            for i, t in enumerate(TIMING):
                if t[0] in TIMING_RANGES:
                    a, b = TIMING_RANGES[t[0]]
                    ax.plot([a, b], [y[i] + (1 - j) * h] * 2, color=INK2, lw=1.2)
    ax.set_yticks(y)
    ax.set_yticklabels(labels, fontsize=10)
    ax.set_xlabel("1 sigma, ps (drone chirp clock minus ground ADC clock, smoothed 10-100 s)")
    ax.set_xlim(0, 62)
    tot = [(lab, rss([t[idx] for t in TIMING]), sum(t[idx] for t in TIMING)) for lab, col, idx in cols]
    txt = "\n".join("%s: RSS %.1f ps, sum %.0f ps" % (lab.split(" (")[0], r, s) for lab, r, s in tot)
    ax.text(61, y[3] + 0.2, txt, ha="right", va="top", fontsize=10, color=INK,
            bbox=dict(boxstyle="round,pad=0.4", fc=SURF, ec="#d0cfc9"))
    ax.axvspan(33, 67, color="#efeee9", lw=0, zorder=0)
    ax.text(47.5, y[0] + 0.62, "RTK position error alone,\n1-2 cm: 33-67 ps", ha="center", va="bottom",
            fontsize=9.5, color=INK2)
    ax.set_ylim(y[-1] - 0.6, y[0] + 1.25)
    ax.legend(loc="lower right", fontsize=10, facecolor=SURF, framealpha=1, frameon=True, edgecolor="#d0cfc9")
    ax.set_title("Timing budgets side by side: the off-board terms are the same; the board terms decide", loc="left")
    fig.savefig(path, dpi=130, bbox_inches="tight")
    plt.close(fig)
    return tot


def fig_stability(configs, ps_per_deg, path):
    plt, SURF, INK, INK2 = style()
    fig, axs = plt.subplots(1, 2, figsize=(14, 5.6), sharey=True)
    y = np.arange(len(configs))[::-1]
    colors = [ORANGE, LBLUE, BLUE, AQUA]
    for i, (lab, ph, mg, conf) in enumerate(configs):
        for ax, v, scale in ((axs[0], mg, 1.0), (axs[1], ph, 1 / ps_per_deg)):
            lo, mid, hi = (x * scale for x in v)
            ax.barh(y[i], mid, height=0.55, color=colors[i])
            ax.plot([lo, hi], [y[i], y[i]], color=INK, lw=1.4)
            ax.text(hi * 1.15, y[i], ("%.3f dB" % mid if ax is axs[0] else "%.1f deg (%.0f ps)" % (mid, v[1]))
                    + "  " + conf, va="center", fontsize=9.5, color=INK)
    for ax, lines in ((axs[0], [(0.0043, "1e-3 (0.0043 dB)"), (0.00043, "1e-4")]),
                      (axs[1], [(0.057, "1e-3 (0.057 deg)"), (0.0057, "1e-4"), (22.5, "22.5 deg rule")])):
        ax.set_xscale("log")
        for v, lab in lines:
            ax.axvline(v, color=INK2, lw=1.0, ls="--")
            ax.text(v * 1.08, y[0] + 0.42, lab, fontsize=8.5, color=INK2, rotation=0, va="bottom", ha="left")
    axs[0].set_ylim(y[-1] - 0.5, y[0] + 0.75)
    axs[0].set_xlim(2e-4, 3)
    axs[1].set_xlim(3e-3, 400)
    axs[0].set_yticks(y)
    axs[0].set_yticklabels([c[0] for c in configs], fontsize=10)
    axs[0].set_xlabel("magnitude, lab to flight (dB, RSS; bar = range)")
    axs[1].set_xlabel("phase at 1.5 GHz, lab to flight (degrees, RSS; bar = range)")
    fig.suptitle("Lab-to-flight change of the transmitted signal (Jacobs levels apply to changes within a map)",
                 x=0.01, ha="left", fontsize=13, fontweight="bold")
    fig.tight_layout()
    fig.savefig(path, dpi=130, bbox_inches="tight")
    plt.close(fig)


SCORE = [
    # axis, pod (best), rfsoc (best), winner, margin text, confidence
    ("Noise outside the band, at the converter", "0 to -25 dB of the in-band density (band-dependent); "
     "the filters take 40-60 dB more", "-63 dB (NSD -160 dBm/Hz); distortion -75 dB", "R", "40-60 dB", "S"),
    ("Waveform flexibility", "binary only; any comb; long (1.2 Mbit BRAM) or noise-shaped",
     "any 14-bit waveform, every line's amplitude and phase set; 32k-sample player today", "R", "qualitative",
     "-"),
    ("GNSS notch depth, waveform alone", "-16 dB today (6,000 bits); -20 to -35 dB with 30,000 bits, paid in "
     "line SNR; floor -44 to -54 dB (DCD 1-3 ps)", "-63 dB (noise floor), sharp to one 125 kHz line",
     "R", "30-45 dB", "S/E"),
    ("GNSS stop needs analog parts?", "yes: +22-32 dB of consigned ceramic/SAW notches; HI tilt, 1100-1300 MHz lost",
     "no: one image low-pass (LFCG-1800+)", "R", "no notch parts", "S"),
    ("Line evenness (noise on H)", "effective fraction 0.63 today, 0.16-0.54 at 30,000 bits",
     "0.95 at 4 GS/s, 1.0 at 8 GS/s", "R", "2-8 dB of line SNR", "S"),
    ("Spectrum known", "digital, but edges (DCD) set the lines; DCD drift is white in delay",
     "digital, distortion -70 dBc, its drift unmeasured", "=", "both need per-line lab calibration", "E"),
    ("Coverage", "10 MHz-1.875 GHz (all four throws); nothing above", "10 MHz (balun edge) to ~4 GHz at 8-9 GS/s",
     "R", "above 1.875 GHz only", "P"),
    ("Level at the jack, 10 dB pad", "-16 to -19 dBm", "about -16 dBm at 20 mA; ~-10 dBm at 32 mA (E)", "=",
     "0-6 dB; both far above need", "S/E"),
    ("Lab to flight, magnitude", "0.03 dB RSS (heated zone)", "0.1 dB unheated (0.04-0.3); 0.01 dB if regulated",
     "P", "3x unheated", "S/E"),
    ("Lab to flight, phase at 1.5 GHz", "1.4 deg RSS (2.6 ps)", "22 deg unheated (14-46); ~1.4 deg known with a "
     "loopback ADC", "P", "15x unheated; tie with loopback", "S/E"),
    ("GNSS clock = chirp edges?", "yes: sampler A; 3.8 ps bound, the fold measures it to 0.05 ps",
     "no: separate LMX2594s and tile PLLs (5-45 ps); yes with a loopback ADC", "P",
     "tie once the loopback exists", "E"),
    ("GNSS capture", "L1 group, one bit: 1.1 dB of C/N0 lost", "tri-band, multi-bit, linear, cancels its own "
     "chirp", "R", "< 1 ps of timing", "S"),
    ("Timing budget, drone - ground", "12 ps RSS, 30 ps worst-case sum", "12 ps RSS best; ~25 ps (14-65) as Scheme 4 "
     "is written", "=", "the same when both done right", "S/E"),
    ("Self-interference into the F9Ps", "L2: 14.5 dB lost at poor isolation today; 0.4 dB with the ceramic "
     "notches", "0.0 dB at poor isolation, no notch parts", "R", "the notch parts", "S"),
    ("Mass and size", "~0.3 kg; Brain-1 + 80 x 123 mm pod", "~1.1 kg payload; 200 x 180 mm, heat sink, fan",
     "P", "3-4x", "E"),
    ("Power", "~15-24 W: Brain-1, pod with heater, GNSS front ends, GPSDO, companion computer",
     "~28-40 W: > 20 W in the chip, board, GPSDO, GNSS LNAs, SSD (E)", "P", "~1.5-2x", "E"),
    ("Cost of what flies", "~\\$1,500 (pod \\$700, Brain-1, GPSDO)", "~\\$3,000 (4x2 \\$2,499, GPSDO, filters)",
     "P", "~2x", "E"),
    ("Heat and vibration", "regulated zone from -0.4 to 41.6 C air; no fan", "fan-cooled > 20 W; VCXO "
     "microphonics; over-temperature reset", "P", "qualitative", "E"),
    ("Maturity", "rev A in layout; gateware untested; never flown", "flown 2025-07-16; A&D works; GNSS not yet "
     "recorded on it", "R", "6-12 months", "M/E"),
]


def fig_scorecard(path):
    plt, SURF, INK, INK2 = style()
    fig, ax = plt.subplots(figsize=(16, 12.5))
    ax.axis("off")
    hdr = ["Axis", "One-bit pod, best version", "RFSoC 4x2, best version", "Wins", "By", "Conf."]
    widths = [0.17, 0.29, 0.29, 0.06, 0.14, 0.05]
    rows = [hdr] + [[r[0], r[1], r[2], {"R": "RFSoC", "P": "pod", "=": "tie"}[r[3]], r[4], r[5]] for r in SCORE]
    import textwrap
    wrapw = [24, 44, 44, 6, 20, 5]
    nlines = [max(len(textwrap.wrap(c, w)) or [1] for c, w in zip(r, wrapw)) for r in rows]
    nlines = [max(len(textwrap.wrap(c, w)) if c else 1 for c, w in zip(r, wrapw)) for r in rows]
    total = sum(nlines) + 0.6 * len(rows)
    yy = 1.0
    for i, r in enumerate(rows):
        hgt = (nlines[i] + 0.6) / total
        x = 0.0
        win = None if i == 0 else SCORE[i - 1][3]
        for j, (c, w) in enumerate(zip(r, widths)):
            fc = "#ecebe6" if i == 0 else SURF
            if j == 3 and i > 0:
                fc = {"R": "#d6e6f8", "P": "#fbdccd", "=": "#ecebe6"}[win]
            ax.add_patch(plt.Rectangle((x, yy - hgt), w, hgt, fc=fc, ec="#d0cfc9", lw=0.8, transform=ax.transAxes))
            ax.text(x + 0.005, yy - hgt / 2, "\n".join(textwrap.wrap(c, wrapw[j])), va="center", ha="left",
                    fontsize=10 if i else 10.5, fontweight="bold" if (i == 0 or j == 0) else "normal",
                    transform=ax.transAxes, color=INK)
            x += w
        yy -= hgt
    ax.set_title("Scorecard: the best one-bit pod against the best RFSoC 4x2 drone system   "
                 "(S simulated, E estimated, P published, M measured)", loc="left", fontsize=13, fontweight="bold")
    fig.savefig(path, dpi=120, bbox_inches="tight")
    plt.close(fig)


# ------------------------------------------------------------------------------------------------ main
def main(argv):
    os.makedirs(OUT, exist_ok=True)
    os.makedirs(IMG, exist_ok=True)
    if "--redesign" in argv or not os.path.exists(os.path.join(OUT, "pattern_D_sd30000_w300.txt")):
        print("designing the 30,000-bit patterns (about a minute)", flush=True)
        design_patterns()
    pats = {"pod6000": load_bits(os.path.join(ROOT, "build", "gnss_timing", "pattern_D_200-1875_L1grp_L2grp_L5.txt"))}
    for w in ("raw", "w30", "w300", "w3000"):
        pats["pod_" + w] = load_bits(os.path.join(OUT, "pattern_D_sd30000_%s.txt" % w))
    res = {"patterns": {}, "floors": {}}
    fmax = 8.5e9
    lines = {}
    for name, bits in pats.items():
        f, a, e = pod_lines(bits, fmax)
        p = onesided(a)
        st, ref = rel_stats(f, p)
        st["bits"] = len(bits)
        st["alias_us"] = len(bits) / FB * 1e6
        st["transition_density"] = float(np.mean(bits != np.roll(bits, 1)))
        res["patterns"][name] = st
        lines[name] = (f, a, p, ref)
        print("%-10s %s" % (name, {k: round(v, 2) for k, v in st.items()}), flush=True)
    # DCD floor and jitter floor for the chosen pattern
    bits = pats["pod_w3000"]
    f, a, _ = pod_lines(bits, fmax)
    _, ref = rel_stats(f, onesided(a))
    res["floors"]["pod_dcd_rel_db"] = {}
    for d in (1, 2, 3):
        _, _, e = pod_lines(bits, fmax, dcd_s=d * 1e-12)
        inb, notch = masks(f)
        res["floors"]["pod_dcd_rel_db"][str(d)] = float(10 * np.log10(onesided(e)[notch].mean() / ref))
    rho = float(np.mean(bits != np.roll(bits, 1)))
    inb, notch = masks(f)
    p = onesided(a)
    dens_in = p[inb].sum() / (inb.sum() * FB / len(bits))      # per Hz, in units of the ±1 waveform's power
    res["floors"]["pod_jitter_rel_db"] = {"%g" % s: float(10 * np.log10(8 * (s * 1e-12) ** 2 * rho * FB / dens_in))
                                          for s in (0.2, 0.5, 0.8)}
    # the DAC
    y, x = dac_samples(N_DAC, FS)
    papr = float(10 * np.log10(np.max(x ** 2) / np.mean(x ** 2)))
    fd, ad = dac_lines(y, FS, fmax)
    pd = onesided(ad)
    std, refd = rel_stats(fd, pd)
    std["papr_db"] = papr
    p_in_dbm = float(P_FS_DAC_DBM + 10 * np.log10(pd[masks(fd)[0]].sum() / 0.5))
    std["inband_power_dbm_at_sma"] = p_in_dbm
    b_used = masks(fd)[0].sum() * FS / N_DAC
    std["inband_psd_dbm_hz"] = float(p_in_dbm - 10 * np.log10(b_used))
    res["floors"]["dac_nsd_rel_db"] = float(NSD_DAC - std["inband_psd_dbm_hz"])
    res["dac_4gsps"] = std
    print("DAC 4 GS/s", {k: round(v, 2) for k, v in std.items()}, flush=True)
    y8, _ = dac_samples(2 * N_DAC, 2 * FS)
    fd8, ad8 = dac_lines(y8, 2 * FS, fmax)
    std8, refd8 = rel_stats(fd8, onesided(ad8))
    res["dac_8gsps"] = std8
    # image levels (dB relative to the in-band mean density) in the first image zone of each
    def zone(fz, pz, refz, df, lo, hi):
        sel = (fz >= lo) & (fz <= hi)
        return float(10 * np.log10(pz[sel].mean() / refz))
    res["images"] = {
        "pod_2.0-3.55GHz": zone(*lines["pod_w300"][0:1], lines["pod_w300"][2], lines["pod_w300"][3], 0, 2.0e9, 3.55e9),
        "dac4_2.125-3.8GHz": zone(fd, pd, refd, 0, 2.125e9, 3.8e9),
        "dac8_6.125-7.8GHz": zone(fd8, onesided(ad8), refd8, 0, 6.125e9, 7.8e9),
    }
    # filters
    lf = lfcg1800()
    tc = lfcg_tempco(lf)
    res["lfcg1800_tempco"] = {"max_inband_db_per_C": tc[0], "phase_deg_per_C_at_1.5GHz": tc[1]}
    fp, ap_, pp, refp = lines["pod_w300"]
    d1 = filter_db("D|D-1|span", fp)
    d1l = filter_db("L25|D-1+L2L5|span", fp)
    # wide panel
    def wide(fz, pz, refz, df, filt_db=None):
        pz2 = pz * 10 ** (filt_db / 10) if filt_db is not None else pz
        return binned(fz, pz2, refz, df, 0, fmax, 10e6)
    S = {"wide": {}, "zoom": {}, "floors": res["floors"]}
    bf, v = wide(fp, pp, refp, FB / N_POD)
    S["wide"]["pod_f"], S["wide"]["pod_out"] = bf / 1e9, v
    # normalise the filtered curves to the filtered in-band mean, so a flat loss does not move them
    pf = pp * 10 ** (d1l / 10)
    _, reff = rel_stats(fp, pf)
    S["wide"]["pod_jack"] = binned(fp, pf, reff, FB / N_POD, 0, fmax, 10e6)[1]
    bf, v = wide(fd, pd, refd, FS / N_DAC)
    S["wide"]["dac_f"], S["wide"]["dac_out"] = bf / 1e9, v
    pdf = pd * 10 ** (lfcg_db(lf, fd) / 10)
    _, refdf = rel_stats(fd, pdf)
    S["wide"]["dac_jack"] = binned(fd, pdf, refdf, FS / N_DAC, 0, fmax, 10e6)[1]
    bf, v = wide(fd8, onesided(ad8), refd8, 2 * FS / (2 * N_DAC))
    S["wide"]["dac8_f"], S["wide"]["dac8_out"] = bf / 1e9, v
    # zoom
    zl, zh, zw = 1100e6, 1700e6, 1e6
    f6, a6, p6, r6 = lines["pod6000"]
    S["zoom"]["f"] = binned(f6, p6, r6, FB / 6000, zl, zh, zw)[0] / 1e6
    S["zoom"]["pod6000"] = binned(f6, p6, r6, FB / 6000, zl, zh, zw)[1]
    f3, a3, p3, r3 = lines["pod_w3000"]
    S["zoom"]["pod_w3000"] = binned(f3, p3, r3, FB / N_POD, zl, zh, zw)[1]
    _, _, e2 = pod_lines(pats["pod_w3000"], fmax, dcd_s=2e-12)
    S["zoom"]["pod_w3000_dcd2"] = binned(f3, onesided(a3 + e2), r3, FB / N_POD, zl, zh, zw)[1]
    p3f = p3 * 10 ** (filter_db("L25|D-1+L2L5|span", f3) / 10)
    _, r3f = rel_stats(f3, p3f)
    S["zoom"]["pod_w3000_l2l5"] = binned(f3, p3f, r3f, FB / N_POD, zl, zh, zw)[1]
    S["zoom"]["dac"] = binned(fd, pd, refd, FS / N_DAC, zl, zh, zw)[1]
    # notch levels after the pod's filters, for the self-interference table
    notch_after = {}
    for name, filt in (("pod6000", None), ("pod_w300", None), ("pod_w3000", None),
                       ("pod6000+D-1+L2L5", "L25|D-1+L2L5|span"), ("pod_w3000+D-1+L2L5", "L25|D-1+L2L5|span"),
                       ("pod_w3000+DCD2ps+D-1+L2L5", "L25|D-1+L2L5|span")):
        base = name.split("+")[0]
        fz, az, pz, _ = lines[base]
        if "DCD2ps" in name:
            pz = onesided(az + pod_lines(pats[base], fmax, dcd_s=2e-12)[2])
        if filt:
            pz = pz * 10 ** (filter_db(filt, fz) / 10)
        st, _ = rel_stats(fz, pz)
        notch_after[name] = {g: st["notch_mean_db_" + g] for g in GROUPS}
    pdl = pd * 10 ** (lfcg_db(lf, fd) / 10)
    st, _ = rel_stats(fd, pdl)
    notch_after["dac+LFCG-1800+"] = {g: st["notch_mean_db_" + g] for g in GROUPS}
    res["notch_after_filters_db"] = notch_after
    # self-interference: C/N0 loss at the F9P's antenna, each group, each isolation
    b_pod = BAND[1] - BAND[0] - sum(hi - lo for lo, hi in GROUPS.values())
    psd_pod = P_JACK_POD - 10 * np.log10(b_pod)
    p_jack_dac = p_in_dbm - 10.0 - 1.0          # the same 10 dB pad, ~1 dB for the LFCG and lines
    psd_dac = p_jack_dac - 10 * np.log10(b_pod)
    si = {}
    for name, lv in notch_after.items():
        psd0 = psd_dac if name.startswith("dac") else psd_pod
        si[name] = {g: {iso: float(10 * np.log10(1 + 10 ** ((psd0 + lv[g] - v - N0) / 10)))
                        for iso, v in ISOLATIONS.items()} for g in GROUPS}
    res["self_interference"] = {"psd_inband_jack_dbm_hz": {"pod": float(psd_pod), "dac": float(psd_dac)},
                                "p_jack_dbm": {"pod": P_JACK_POD, "dac": float(p_jack_dac)},
                                "cn0_loss_db": si}
    # trade-off points
    tr = [{"label": "today, 6,000 bits", "kind": "6000", **res["patterns"]["pod6000"], "off": (8, 6)},
          {"label": "sigma-delta, unpolished", "kind": "sd", **res["patterns"]["pod_raw"], "off": (8, -12)},
          {"label": "polished, w 3000", "kind": "sd", **res["patterns"]["pod_w3000"], "off": (8, -4)},
          {"label": "w 300", "kind": "sd", **res["patterns"]["pod_w300"], "off": (8, -4)},
          {"label": "w 30", "kind": "sd", **res["patterns"]["pod_w30"], "off": (8, 4)},
          {"label": "14-bit DAC", "kind": "dac", **res["dac_4gsps"], "off": (-70, 8)}]
    S["tradeoff"] = tr
    fig_spectra(S, os.path.join(IMG, "rfsoc_vs_onebit_spectra.png"))
    tot = fig_timing(os.path.join(IMG, "rfsoc_vs_onebit_timing.png"))
    res["timing"] = {"terms": [{"term": t[0].replace("\n", " "), "pod": t[1], "rfsoc_as_written": t[2],
                                "rfsoc_best": t[3]} for t in TIMING],
                     "totals": [{"config": a, "rss_ps": b, "sum_ps": c} for a, b, c in tot]}
    unheated, configs, ppd = stability(tc)
    res["stability"] = {"unheated_terms": {k: {"phase_ps": v[0], "mag_db": v[1]} for k, v in unheated.items()},
                        "configs": [{"config": c[0].replace("\n", " "), "phase_ps": c[1],
                                     "phase_deg_1p5GHz": [x / ppd for x in c[1]], "mag_db": c[2], "conf": c[3]}
                                    for c in configs]}
    fig_stability(configs, ppd, os.path.join(IMG, "rfsoc_vs_onebit_stability.png"))
    fig_scorecard(os.path.join(IMG, "rfsoc_vs_onebit_scorecard.png"))
    # AccumulateAndDump compatibility: 4 GS/s, period a multiple of 16 samples and at most 32,768
    res["accumulate_and_dump"] = {str(n): {"samples": n * 16 / 15, "ok": (n * 16 / 15) % 16 == 0 and n * 16 / 15 <= 32768,
                                           "comb_khz": FB / n / 1e3, "alias_us": n / FB * 1e6}
                                  for n in (6000, 9600, 15000, 19200, 30000, 30720, 60000)}
    json.dump(res, open(OUT_JSON, "w"), indent=1, default=float)
    print(json.dumps({k: res[k] for k in ("floors", "images", "lfcg1800_tempco", "notch_after_filters_db",
                                          "self_interference")}, indent=1, default=float))
    print(json.dumps(res["timing"]["totals"], indent=1))
    print(json.dumps(res["stability"]["configs"], indent=1, default=float))


if __name__ == "__main__":
    main(sys.argv[1:])
