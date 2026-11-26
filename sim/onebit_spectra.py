#!/usr/bin/env python3
"""onebit_spectra.py - what a raw gigabit-transceiver bit stream puts into 300-1500 MHz.

A serial transceiver is a 1-bit DAC: it can only send +1 or -1, one value per
bit time. This compares repeating bit patterns as probe signals for the drone
beam-mapping measurement, against today's RFSoC waveform (a Zadoff-Chu chirp
from a 14-bit DAC at 4 GSPS, sequence_notebooks/zc.py).

The ground RFSoC folds its 4 GSPS samples into a window that must hold exactly
one period of the transmitted signal, and the window is a multiple of 16
samples. So a pattern of N bits at bit rate fb is usable only if
N / fb * 4e9 is a multiple of 16. At 3.75 Gb/s that means N a multiple of 15:
    4095 bits (a 12-bit LFSR's full period) = 4368 samples = 1.092 us
    6000 bits (any designed pattern)        = 6400 samples = 1.6 us (today's window)

Patterns compared, all as ideal rectangular bits (the transceiver's finite
edge speed is applied as a 4 GHz one-pole low-pass):
    lfsr12     12-bit LFSR, one chip per bit, plain NRZ
    lfsr12tog  the same XORed with a toggling bit. For a full-rate LFSR this
               changes nothing: the bits are still white and the bit shape is
               the same. A toggle only moves the spectrum if the chips are
               slower than the toggle, as in the next one.
    lfsr12sub  12-bit LFSR at 1.25 Gchip/s (3 bits per chip) times a 937.5 MHz
               square wave (period 4 bits): BPSK on a subcarrier, by bits alone
    signzc     sign() of today's chirp, sampled at the bit rate
    designed   6000 bits found by search: flat in band, notches at GPS L1/L2/L5

    python3 onebit_spectra.py            # prints the table, writes onebit_spectra.png
"""
import sys
import os
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendored"))   # zc.py, from DroneSDR/sequence_notebooks

FB = 3.75e9                     # bit rate: the Brain-1 GTP's maximum
F_LO, F_HI = 300e6, 1500e6      # CHORD band
GPS = {"L1": 1575.42e6, "L2": 1227.60e6, "L5": 1176.45e6}
NOTCH_HALF = 12e6               # half-width of the band to protect around each GPS carrier
EDGE_BW = 4e9                   # one-pole model of the transmitter's edge speed


def lfsr(taps, n):
    """Fibonacci LFSR, taps as exponents of the polynomial, one period."""
    state = [1] * n
    out = []
    for _ in range(2 ** n - 1):
        out.append(state[-1])
        fb = 0
        for t in taps:
            fb ^= state[t - 1]
        state = [fb] + state[:-1]
    return np.array(out) * 2.0 - 1.0


def line_spectrum(bits, fb=FB):
    """Complex amplitude of each comb line of the repeating NRZ waveform made
    of these +-1 bits: frequencies k * fb / N for k = 0 .. many N.
    Returns (freq, amplitude) out to 4 * fb, including the rectangular bit
    shape (sinc) and the edge-speed low-pass. Normalized so that the sum of
    |amplitude|^2 over all lines, both signs of frequency, is the mean square
    of the waveform (1 for ideal square bits)."""
    n = len(bits)
    x = np.fft.fft(bits) / n                       # one period of the bit-rate samples
    k = np.arange(0, 4 * n)                        # lines out to 4 fb
    f = k * fb / n
    amp = x[k % n] * np.sinc(f / fb) * np.exp(-1j * np.pi * f / fb)
    amp = amp / (1 + 1j * f / EDGE_BW)
    return f, amp


def metrics(name, bits, fb=FB, lines=None):
    """lines=(m, r) keeps only comb lines k with k % m == r. The subcarrier
    pattern has two interleaved combs: the wanted one, centred on the
    subcarrier, and its weak mirror image; only the first is measured with."""
    f, a = line_spectrum(bits, fb)
    p = np.abs(a) ** 2
    p[1:] *= 2                                     # one-sided power of each line
    total = 1.0                                    # mean square of ideal +-1 bits
    notch = np.zeros(len(f), bool)
    for fc in GPS.values():
        notch |= np.abs(f - fc) <= NOTCH_HALF
    band = (f >= F_LO) & (f <= F_HI)
    exists = p > p.max() * 1e-12                   # a pattern XORed with a toggle has every other line empty
    if lines is not None:
        exists &= (np.arange(len(f)) % lines[0]) == lines[1]
    used = band & ~notch & exists                  # lines we measure with
    pin = p[band].sum()
    db = 10 * np.log10(p[used] / p[used].mean())
    # Effective fraction: the noise of the measured transfer function at line k
    # goes as 1/p_k, so the average noise goes as mean(1/p). A flat signal with
    # in-band power K / sum(1/p_k) would do equally well: that is the harmonic
    # mean of the line powers times the number of lines.
    eff = len(p[used]) ** 2 / np.sum(1.0 / p[used])
    spacing = np.diff(f[used]).min()
    out = {"name": name, "bits": len(bits), "period_us": len(bits) / fb * 1e6,
           "ground_samples": len(bits) / fb * 4e9, "comb_khz": spacing / 1e3,
           "in_band_fraction": pin / total, "effective_fraction": eff / total,
           "ripple_pp_db": db.max() - db.min(), "ripple_rms_db": db.std(),
           "weakest_db": db.min(), "f": f, "p": p, "used": used}
    dens = p[used].mean()                          # mean power per line in the used band
    for g, fc in GPS.items():
        sel = np.abs(f - fc) <= NOTCH_HALF
        out[g] = 10 * np.log10(max(p[sel].mean(), 1e-30) / dens)
    # crest factor after an ideal 300-1500 MHz band-pass (what a linear PA would see)
    nper = 16 * len(bits)
    spec = np.zeros(nper, complex)
    kk = np.arange(len(f))
    keep = band & (kk < nper // 2)
    spec[kk[keep]] = a[keep]
    spec[-kk[keep]] = np.conj(a[keep])
    w = np.fft.ifft(spec).real * nper
    out["papr_db"] = 10 * np.log10(np.max(w ** 2) / np.mean(w ** 2))
    return out


def design(n=6000, fb=FB, seed=1, passes=60, w_notch=3.0, verbose=False):
    """Search for n bits that make the best probe: as much power as possible in
    the in-band lines, as evenly as possible, and little in the GPS notches.

    Cost = (mean of 1/p over the in-band lines at the transmitter output)
           + w_notch * (mean notch power), both scaled to the total power.
    The first term is what sets the average noise of the measured transfer
    function (see metrics()); it punishes a weak line much more than it
    rewards a strong one. Method: alternate between "flat in band, nothing in
    the notches" and "+-1 bits" for a start, then flip one bit at a time
    whenever that lowers the cost, until no single flip helps."""
    rng = np.random.default_rng(seed)
    f = np.fft.rfftfreq(n, 1 / fb)
    shape = np.abs(np.sinc(f / fb) / (1 + 1j * f / EDGE_BW))
    notch = np.zeros(len(f), bool)
    for fc in GPS.values():
        notch |= np.abs(f - fc) <= NOTCH_HALF
    band = (f >= F_LO) & (f <= F_HI) & ~notch
    kb, kn = np.where(band)[0], np.where(notch)[0]
    wb2 = shape[kb] ** 2
    scale = 2.0 / n ** 2                            # |rfft|^2 -> one-sided line power of a +-1 pattern

    def cost(Xb, Xn):
        pb = np.abs(Xb) ** 2 * wb2 * scale          # in-band line powers at the output
        pn = np.abs(Xn) ** 2 * scale                # notch line powers
        # 1 / (effective in-band fraction)  +  w * (notch line power / a flat in-band line's power)
        return np.sum(1.0 / pb) / len(kb) ** 2 + w_notch * np.mean(pn) * len(kb)

    # start: alternating projections
    target = np.zeros(len(f))
    target[band] = 1 / shape[band]
    x = np.sign(np.fft.irfft(target * np.exp(2j * np.pi * rng.random(len(f))), n))
    x[x == 0] = 1
    best_x, best_c = x.copy(), np.inf
    for it in range(200):
        X = np.fft.rfft(x)
        c = cost(X[kb], X[kn])
        if c < best_c:
            best_c, best_x = c, x.copy()
        Y = 0.3 * X                                  # out of band: mostly let go
        a = np.mean(np.abs(X[band]) * shape[band])
        Y[band] = a * target[band] * np.exp(1j * np.angle(X[band]))
        Y[notch] = 0
        x = np.sign(np.fft.irfft(Y, n))
        x[x == 0] = 1
    x = best_x
    if verbose:
        print("  design: after projections, cost %.4f" % best_c, file=sys.stderr)
    X = np.fft.rfft(x)
    Xb, Xn = X[kb].copy(), X[kn].copy()
    best = cost(Xb, Xn)
    eb = np.exp(-2j * np.pi * np.outer(np.arange(n), kb) / n) if n * len(kb) < 2e7 else None
    for p in range(passes):
        flips = 0
        for i in rng.permutation(n):
            db = -2 * x[i] * (eb[i] if eb is not None else np.exp(-2j * np.pi * kb * i / n))
            dn = -2 * x[i] * np.exp(-2j * np.pi * kn * i / n)
            c = cost(Xb + db, Xn + dn)
            if c < best:
                best = c
                Xb += db
                Xn += dn
                x[i] = -x[i]
                flips += 1
        if verbose and (p % 10 == 9 or flips == 0):
            print("  design pass %d: %d flips, cost %.4f" % (p + 1, flips, best), file=sys.stderr)
        if flips == 0:
            break
    return x


def main():
    from zc import zc_signal
    import io
    import contextlib
    cands = []
    m12 = lfsr([12, 11, 10, 4], 12)                 # x^12 + x^11 + x^10 + x^4 + 1
    assert len(set(tuple(np.roll(m12, k)[:12]) for k in range(len(m12)))) == 4095, "not a maximal sequence"
    cands.append(metrics("lfsr12", m12))
    cands.append(metrics("lfsr12tog", m12 * np.where(np.arange(len(m12)) % 2, -1.0, 1.0) if len(m12) % 2 == 0
                         else np.tile(m12, 2) * np.where(np.arange(2 * len(m12)) % 2, -1.0, 1.0)))
    nsub = 3 * 4 * len(m12)                         # lcm of the chip pattern (3 x 4095) and the subcarrier (4)
    i = np.arange(nsub)
    # chip pattern lines sit at k = 4j; the +fb/4 subcarrier image moves them to k = 4j + 12285, i.e. k % 4 == 1
    cands.append(metrics("lfsr12sub", m12[(i // 3) % len(m12)] * np.where((i % 4) < 2, 1.0, -1.0), lines=(4, 1)))
    with contextlib.redirect_stdout(io.StringIO()):
        zc = zc_signal(sample_rate=FB, nSamples=6000, u=1, q=0, f_start=F_LO, f_stop=F_HI)
    cands.append(metrics("signzc", np.sign(zc)))
    cache = os.path.join(os.path.dirname(os.path.abspath(__file__)), "designed_6000.txt")
    if os.path.exists(cache):
        d = np.array([1.0 if c == "1" else -1.0 for c in open(cache).read().split()[0]])
    else:
        d = design(verbose=True)
        with open(cache, "w") as fh:
            fh.write("".join("1" if v > 0 else "0" for v in d) + "\n")
    cands.append(metrics("designed", d))

    print("bit rate %.3f Gb/s; band %d-%d MHz; in-band lines exclude +-%d MHz around GPS L1/L2/L5" %
          (FB / 1e9, F_LO / 1e6, F_HI / 1e6, NOTCH_HALF / 1e6))
    print("%-10s %6s %8s %8s %8s %8s %10s %10s %8s %8s %7s %7s %7s %6s" %
          ("pattern", "bits", "period", "ground", "comb", "in band", "effective", "ripple p-p", "rms", "weakest", "L1", "L2", "L5", "crest"))
    print("%-10s %6s %8s %8s %8s %8s %10s %10s %8s %8s %7s %7s %7s %6s" %
          ("", "", "us", "samples", "kHz", "%", "%", "dB", "dB", "dB", "dBc", "dBc", "dBc", "dB"))
    for c in cands:
        print("%-10s %6d %8.3f %8.1f %8.2f %8.1f %10.1f %10.2f %8.2f %8.2f %7.1f %7.1f %7.1f %6.1f" %
              (c["name"], c["bits"], c["period_us"], c["ground_samples"], c["comb_khz"], 100 * c["in_band_fraction"],
               100 * c["effective_fraction"], c["ripple_pp_db"], c["ripple_rms_db"], c["weakest_db"],
               c["L1"], c["L2"], c["L5"], c["papr_db"]))
    # today's waveform for reference: all power in band, flat, crest factor from the samples
    with contextlib.redirect_stdout(io.StringIO()):
        z4 = zc_signal(sample_rate=4e9, nSamples=6400, u=1, q=0, f_start=F_LO, f_stop=F_HI)
    print("%-10s %6s %8.3f %8.1f %8.2f %8.1f %10.1f %10.2f %8.2f %8.2f %7s %7s %7s %6.1f   (14-bit DAC, for reference)" %
          ("zc (DAC)", "-", 1.6, 6400, 625.0, 100.0, 100.0, 0.0, 0.0, 0.0, "none", "in band", "in band",
           10 * np.log10(np.max(z4 ** 2) / np.mean(z4 ** 2))))

    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return
    cands = [c for c in cands if c["name"] != "lfsr12tog"]      # identical to lfsr12: not worth a panel
    fig, axes = plt.subplots(len(cands), 1, figsize=(9, 2.3 * len(cands)), sharex=True)
    titles = {"lfsr12": "12-bit LFSR, plain NRZ (4095 bits)",
              "lfsr12tog": "12-bit LFSR XOR toggling bit (8190 bits): no different",
              "lfsr12sub": "12-bit LFSR at 1.25 Gchip/s x 937.5 MHz square subcarrier (49140 bits)",
              "signzc": "sign of today's chirp (6000 bits)",
              "designed": "designed 6000-bit pattern: flat in band, notches at GPS L1, L2, L5"}
    for ax, c in zip(axes, cands):
        f, p = c["f"], c["p"]
        ref = p[c["used"]].mean()
        sel = (f > 0) & (f < 4e9)
        ax.plot(f[sel] / 1e6, 10 * np.log10(np.maximum(p[sel], 1e-30) / ref), lw=0.5, color="#2a78d6")
        ax.axvspan(F_LO / 1e6, F_HI / 1e6, color="#2a78d6", alpha=0.08)
        for g, fc in GPS.items():
            ax.axvline(fc / 1e6, color="#b54708", lw=0.8, ls=":")
            ax.text(fc / 1e6, 4, g, fontsize=7, ha="center", color="#b54708")
        ax.set_ylim(-50, 8)
        ax.set_ylabel("line power, dB\n(0 = in-band mean)", fontsize=8)
        ax.set_title("%s:  %.0f %% of the power in band, %.0f %% effective, ripple %.1f dB p-p" %
                     (titles[c["name"]], 100 * c["in_band_fraction"], 100 * c["effective_fraction"],
                      c["ripple_pp_db"]), fontsize=9, loc="left")
        ax.grid(alpha=0.25)
    axes[-1].set_xlabel("frequency, MHz (comb lines of the repeating pattern at 3.75 Gb/s; shaded: 300-1500 MHz)")
    fig.tight_layout()
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs", "images", "onebit_spectra.png")
    fig.savefig(out, dpi=130)
    print("wrote", out)


if __name__ == "__main__":
    main()
