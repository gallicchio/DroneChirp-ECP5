#!/usr/bin/env python3
"""onebit_gnss.py - what one-bit sampling at 3.75 GS/s costs GNSS signals, and what aliases onto them.

docs/gnss_timing/FRONTEND.md section 3 uses these numbers.

The pod's sampler (an NB7V52M flip-flop clocked by the 3.75 GHz bit clock) takes the sign of the amplified,
band-pass-filtered antenna signal at every clock edge: y[n] = sign(x(n / fs)).  Two independent methods:

1. **Arcsine law (exact for a weak signal in Gaussian noise).**  For a zero-mean Gaussian input with normalised
   autocorrelation rho[m], the hard-limited output has autocorrelation (2/pi) asin(rho[m]) (Van Vleck), and a weak
   signal passes with amplitude gain sqrt(2/pi)/sigma (Bussgang/Price).  So the loss in signal-to-noise density at
   frequency f is  L(f) = (2/pi) * Sx(f) / Sy(f)  with both PSDs normalised to unit variance, and a correlator
   matched to a signal of spectrum G(f) loses  int(G Sx) * (2/pi) / int(G Sy).  The analog PSD is folded at fs
   first, so aliasing (images, out-of-band leakage) is included.  Gaussian interference is included exactly; CW
   is not (use the Monte Carlo).
2. **Monte Carlo.**  Real noise, real filter, a GPS C/A-like BPSK(1) signal at 1575.42 MHz + 2 kHz Doppler,
   sampled at 3.75 GS/s, hard-limited, correlated over 1.12 ms blocks.  Signal gain from the paired difference
   (the same noise with and without the signal); noise from the correlator at all lags of the noise-only run.

Usage:  python3 sim/gnss_timing/onebit_gnss.py [--mc-blocks 24] [--no-mc]
Writes: build/gnss_timing/onebit_gnss.json, docs/images/gnss_timing/onebit_spectra.png
"""
import json, os, sys, time
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
OUT_JSON = os.path.join(ROOT, "build", "gnss_timing", "onebit_gnss.json")
OUT_PNG = os.path.join(ROOT, "docs", "images", "gnss_timing", "onebit_spectra.png")

FS = 3.75e9
NFFT = 1 << 20                  # analytic grid: 3.58 kHz bins over [0, fs)

# ---- the pod's GNSS SAW: Murata SAFFB1G56AC0F0A (datasheets/gnss_timing/murata_SAFFB1G56AC0F0A.txt), typical
# attenuation at 25 C, MHz -> dB.  Pass band 1559-1606 (1.1 dB at L1, 1.6 dB at the edges); the skirts between the
# data-sheet rows are interpolated, and the far stop band is extrapolated at 25 dB above 6 GHz.
SAW_L1 = [(1, 47), (960, 48), (1427, 49), (1463, 45), (1530, 30), (1548, 8), (1556, 2.5), (1559, 1.6), (1567, 1.2),
          (1575, 1.1), (1590, 1.3), (1602, 1.5), (1606, 1.6), (1612, 6), (1625, 30), (1640, 53), (1785, 55), (1980, 53),
          (2025, 52), (2315, 49), (2483, 45), (2570, 44), (3800, 33), (4200, 32), (5000, 30), (5950, 29), (8000, 25),
          (12000, 25)]
N_SAW = 4                      # SAW0 at the input, then one after each of the first three amplifiers (FRONTEND.md 2.3)
LEAK_DB = -90.0                # board leakage around the chain, relative to the pass band (a floor, not a part spec)


def saw_db(f_mhz, table, centre_shift=0.0, scale=1.0):
    """Attenuation (positive dB) of one SAW, optionally moved to another band by mapping its L1 shape."""
    fx = np.array([t[0] for t in table], float)
    ax = np.array([t[1] for t in table], float)
    g = 1575.42 + (np.abs(f_mhz) - (1575.42 + centre_shift)) / scale
    return np.interp(g, fx, ax)


def chain_power(f_hz, bands):
    """|H|^2 of the summed chains (one per band), linear.  bands: list of (shift MHz, width scale)."""
    f = np.abs(f_hz) / 1e6
    tot = np.zeros_like(f)
    for shift, scale in bands:
        db = -N_SAW * saw_db(f, SAW_L1, shift, scale)
        tot += 10 ** (np.maximum(db, LEAK_DB) / 10)
    return tot


# Band sets.  L1 group: the SAW as is (1559-1606).  L2 group (GPS L2C, GLONASS G2, Galileo E5b, BeiDou B2I,
# 1197-1257 MHz) and L5/E5a (1164-1191): the same SAW shape moved and scaled to those widths (stand-ins for an
# L2 SAW such as Kyocera SF11-1197M5UUB1 and an L5 SAW such as Abracon ABSTS5A2-210M011M).
B_L1 = (0.0, 1.0)
B_L2 = (1227.0 - 1582.5, 60.0 / 47.0)
B_L5 = (1177.5 - 1582.5, 27.0 / 47.0)
B_L1_NARROW = (0.0, 20.0 / 47.0)       # 1566-1586: C/A and E1's main lobes only, to see what bandwidth buys

# GNSS signals: (name, carrier MHz, kind, chip rate MHz).  Received powers are not needed for the loss.
SIGNALS = {
    "GPS L1 C/A": (1575.42, "bpsk", 1.023),
    "Galileo E1 (BOC(1,1))": (1575.42, "boc", 1.023),
    "BeiDou B1I": (1561.098, "bpsk", 2.046),
    "GLONASS G1 (k=0)": (1602.0, "bpsk", 0.511),
    "GPS L2C": (1227.60, "bpsk", 1.023),
    "Galileo E5b / BeiDou B2I": (1207.14, "bpsk", 10.23),
    "GPS L5 / Galileo E5a": (1176.45, "bpsk", 10.23),
}


def sig_psd(f_hz, carrier_mhz, kind, rc_mhz):
    """Two-sided PSD shape of a spread signal (both +-carrier), unnormalised."""
    out = np.zeros_like(f_hz)
    for s in (+1, -1):
        x = (f_hz - s * carrier_mhz * 1e6) / (rc_mhz * 1e6)
        p = np.sinc(x) ** 2
        if kind == "boc":
            p = p * np.tan(np.pi * x / 2) ** 2
            p[~np.isfinite(p)] = 0
        out += p
    return out


def folded(func, nfft=NFFT, zones=4):
    """Sample-domain PSD on [0, fs): the analog two-sided PSD func(f) summed over f + k fs, |k| <= zones."""
    f = np.arange(nfft) * FS / nfft
    acc = np.zeros(nfft)
    for k in range(-zones, zones + 1):
        acc += func(f + k * FS)
    return f, acc


def analytic_case(bands, interferers=()):
    """Return f, normalised input PSD, output PSD, and per-signal correlator losses (dB, negative = loss)."""
    def noise(fa):
        p = chain_power(fa, bands)
        for (lo, hi, i_over_n) in interferers:     # Gaussian interference, I/N relative to the in-band noise
            m = (np.abs(fa) >= lo * 1e6) & (np.abs(fa) <= hi * 1e6)
            p = p + m * 10 ** (i_over_n / 10) * chain_power(fa, bands)
        return p
    f, sx = folded(noise)
    sx = sx / sx.mean()                           # unit variance (mean of the PSD over [0, fs) = variance)
    r = np.fft.ifft(sx).real
    rho = np.clip(r / r[0], -1, 1)
    sy = np.fft.fft((2 / np.pi) * np.arcsin(rho)).real
    sy = np.maximum(sy, 1e-30)
    loss = {}
    for name, (fc, kind, rc) in SIGNALS.items():
        # the signal also passes the chain; only signals inside the chain's pass band are scored
        g = folded(lambda fa: sig_psd(fa, fc, kind, rc) * chain_power(fa, bands))[1]
        inband = chain_power(np.array([fc * 1e6]), bands)[0] > 0.1
        if not inband:
            continue
        val = (2 / np.pi) * np.sum(g * sx) / np.sum(g * sy)
        loss[name] = 10 * np.log10(val)
    # spectral loss at the band centres
    return f, sx, sy, loss


def mc(bands, n_blocks=24, nblk=1 << 22, cn0_dbhz=50.0, offset_sigma=0.0, seed=7):
    """Monte Carlo: GPS C/A-like signal at L1, float vs one-bit; returns the SNR loss in dB and its +- estimate."""
    rng = np.random.default_rng(seed)
    t = np.arange(nblk) / FS
    fc = 1575.42e6 + 2000.0
    code = rng.choice([-1.0, 1.0], 1023)
    chips = code[(np.floor(t * 1.023e6).astype(np.int64)) % 1023]
    n0 = 2.0 / FS                                    # one-sided PSD of unit-variance white noise at fs
    a = np.sqrt(2 * n0 * 10 ** (cn0_dbhz / 10))
    s = a * chips * np.cos(2 * np.pi * fc * t)
    fr = np.fft.rfftfreq(nblk, 1 / FS)
    h = np.sqrt(chain_power(fr, bands))
    S = np.fft.rfft(s) * h
    sf = np.fft.irfft(S, nblk)
    ref = chips * np.exp(-2j * np.pi * fc * t)       # the correlator's replica, lag 0
    REF = np.conj(np.fft.fft(ref))
    res = {"float": [[], []], "onebit": [[], []]}
    for b in range(n_blocks):
        w = rng.standard_normal(nblk)
        nf = np.fft.irfft(np.fft.rfft(w) * h, nblk)
        sig_n = np.std(nf)
        thr = offset_sigma * sig_n
        for kind in ("float", "onebit"):
            if kind == "float":
                yn, ys = nf, nf + sf
            else:
                yn, ys = np.sign(nf - thr), np.sign(nf + sf - thr)
            d = np.dot(ys - yn, ref)                 # signal contribution (paired)
            res[kind][0].append(d)
            # noise: correlator over all circular lags of the noise-only run
            zc = np.fft.ifft(np.fft.fft(yn * np.exp(-2j * np.pi * fc * t)) * np.conj(np.fft.fft(chips)))
            res[kind][1].append(np.mean(np.abs(zc) ** 2) / 2)   # per real component
    out = {}
    for kind in res:
        d = np.array(res[kind][0])
        sig = np.abs(np.mean(d)) ** 2
        var = np.mean(res[kind][1])
        out[kind] = (sig / var, np.std(np.abs(d)) / np.sqrt(len(d)) / np.abs(np.mean(d)))
    loss = 10 * np.log10(out["onebit"][0] / out["float"][0])
    err = 20 * np.log10(1 + out["onebit"][1] + out["float"][1])
    snr_f = 10 * np.log10(out["float"][0])
    return loss, err, snr_f


def main(argv):
    n_blocks = 24
    do_mc = "--no-mc" not in argv
    if "--mc-blocks" in argv:
        n_blocks = int(argv[argv.index("--mc-blocks") + 1])
    cases = {
        "L1 group only (1559-1606 MHz)": dict(bands=[B_L1]),
        "L1 narrow (1566-1586 MHz)": dict(bands=[B_L1_NARROW]),
        "tri-band summed (L1 + L2 group + L5)": dict(bands=[B_L1, B_L2, B_L5]),
        "tri-band, drone TX in the L2 group at I/N = +10 dB": dict(bands=[B_L1, B_L2, B_L5],
                                                                  interferers=[(1197, 1257, 10.0)]),
        "tri-band, drone TX in the L2 group at I/N = +20 dB": dict(bands=[B_L1, B_L2, B_L5],
                                                                  interferers=[(1197, 1257, 20.0)]),
        "L1 only, drone TX at G1/B1I edges I/N = 0 dB (L1-stop leak)": dict(bands=[B_L1],
                                                                          interferers=[(1559, 1563.4, 0.0),
                                                                                       (1597, 1606, 0.0)]),
    }
    results = {"fs_hz": FS, "n_saw": N_SAW, "leak_db": LEAK_DB, "cases": {}}
    spectra = {}
    for name, c in cases.items():
        f, sx, sy, loss = analytic_case(c["bands"], c.get("interferers", ()))
        results["cases"][name] = {"analytic_loss_db": {k: round(v, 3) for k, v in loss.items()}}
        spectra[name] = (f, sx, sy)
        print("%-62s %s" % (name, "  ".join("%s %.2f" % (k.split(" (")[0], v) for k, v in loss.items())))
    # the ideal limits, for reference: Nyquist-rate one-bit 2/pi (-1.96 dB)
    results["reference_nyquist_rate_onebit_db"] = round(10 * np.log10(2 / np.pi), 3)
    if do_mc:
        t0 = time.time()
        for name, bands, off in (("L1 group only", [B_L1], 0.0), ("L1 group only, offset 0.1 sigma", [B_L1], 0.1),
                                 ("L1 group only, offset 0.3 sigma", [B_L1], 0.3),
                                 ("tri-band summed", [B_L1, B_L2, B_L5], 0.0)):
            loss, err, snr = mc(bands, n_blocks=n_blocks, offset_sigma=off)
            results.setdefault("monte_carlo", {})[name] = {"ca_loss_db": round(loss, 3), "pm_db": round(err, 3),
                                                            "float_snr_db_per_block": round(snr, 2),
                                                            "blocks": n_blocks, "block_ms": (1 << 22) / FS * 1e3}
            print("MC %-40s C/A loss %.2f +- %.2f dB (float SNR %.1f dB per %.2f ms block)  [%.0f s]" %
                  (name, loss, err, snr, (1 << 22) / FS * 1e3, time.time() - t0))
    os.makedirs(os.path.dirname(OUT_JSON), exist_ok=True)
    json.dump(results, open(OUT_JSON, "w"), indent=1)
    plot(spectra)
    print("wrote", OUT_JSON, OUT_PNG)


def plot(spectra):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    ink, ink2, grid = "#0b0b0b", "#52514e", "#e4e3df"
    c1, c2, c3 = "#2a78d6", "#eb6834", "#1baf7a"
    fig, axes = plt.subplots(2, 1, figsize=(10, 7.2), sharex=True)
    show = [("L1 group only (1559-1606 MHz)", "(a) one lane, L1 group only"),
            ("tri-band, drone TX in the L2 group at I/N = +10 dB",
             "(b) one lane, L1 + L2 group + L5 summed, with the drone's band-D signal in the L2 group, I/N = +10 dB")]
    for ax, (key, title) in zip(axes, show):
        f, sx, sy = spectra[key]
        half = len(f) // 2
        fm = f[:half] / 1e6
        # smooth to 1 MHz for display
        k = int(1e6 / (FS / len(f)))
        ker = np.ones(k) / k
        sxs = np.convolve(sx[:half], ker, "same")
        sys_ = np.convolve(sy[:half], ker, "same")
        lin = (2 / np.pi) * sxs
        ax.plot(fm, 10 * np.log10(np.maximum(sxs, 1e-30)), color=c1, lw=2, label="input (filtered), unit variance")
        ax.plot(fm, 10 * np.log10(np.maximum(sys_, 1e-30)), color=c2, lw=2, label="one-bit output, unit variance")
        ax.plot(fm, 10 * np.log10(np.maximum(sys_ - lin, 1e-30)), color=c3, lw=1.5,
                label="output minus its linear part: what the limiter adds")
        for lo, hi, lab, x, ha in ((1559, 1610, "L1/E1/B1/G1", 1584, "center"), (1197, 1257, "L2 group", 1262, "left"),
                                   (1164, 1191, "L5/E5a", 1159, "right")):
            ax.axvspan(lo, hi, color=grid, zorder=0)
            ax.text(x, 33, lab, ha=ha, va="top", fontsize=8, color=ink2)
        ax.set_ylim(-60, 35)
        ax.set_xlim(0, 1875)
        ax.set_ylabel("PSD, dB re. average", color=ink2)
        ax.set_title(title, loc="left", fontsize=10, color=ink)
        ax.grid(True, color=grid, lw=0.6)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        ax.tick_params(colors=ink2)
    axes[0].legend(loc="lower left", fontsize=8, frameon=False)
    axes[1].set_xlabel("frequency in the first Nyquist zone at 3.75 GS/s, MHz", color=ink2)
    fig.suptitle("One-bit sampling at 3.75 GS/s: the limiter spreads part of the noise power across the zone",
                 x=0.01, ha="left", fontsize=11, color=ink)
    fig.tight_layout()
    os.makedirs(os.path.dirname(OUT_PNG), exist_ok=True)
    fig.savefig(OUT_PNG, dpi=130)


if __name__ == "__main__":
    main(sys.argv[1:])
