#!/usr/bin/env python3
"""pattern_pair.py - two orthogonal 6000-bit patterns, one per output, for a dual-polarised antenna.

The ground receiver folds 6400 samples at 4 GSPS, a 1.6 us window: lines every 625 kHz.  Give output A the
EVEN lines and output B the ODD lines, and one receiver separates the two polarisations by frequency, with no
leakage between them in a periodic steady state:
  A = [p, p]    p a 3000-bit pattern: period 0.8 us, lines on the even multiples of 625 kHz only
  B = [q, -q]   anti-periodic: the second half inverted, lines on the odd multiples only
Each pattern then has half the lines at twice the power each; each polarisation's response is measured on a
1.25 MHz grid, the two interleaved.

The search is onebit_spectra.design()'s (the harmonic-mean cost, the GPS notches, single-bit flips), on a line
grid shifted by half a bin for B.

    python3 sim/pattern_pair.py        writes sim/pattern_A.txt, sim/pattern_B.txt and prints their metrics
"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import onebit_spectra as OB  # noqa: E402


def design_grid(n, delta, seed=1, passes=40, w_notch=3.0):
    """A +-1 pattern of n bits optimised on the lines f = (k + delta) fb / n (delta 0 or 0.5)."""
    rng = np.random.default_rng(seed)
    fb = OB.FB
    kmax = n // 2
    k = np.arange(kmax)
    f = (k + delta) * fb / n
    shape = np.abs(np.sinc(f / fb) / (1 + 1j * f / OB.EDGE_BW))
    notch = np.zeros(len(f), bool)
    for fc in OB.GPS.values():
        notch |= np.abs(f - fc) <= OB.NOTCH_HALF
    band = (f >= OB.F_LO) & (f <= OB.F_HI) & ~notch
    kb, kn = np.where(band)[0], np.where(notch)[0]
    i = np.arange(n)
    eb = np.exp(-2j * np.pi * np.outer(i, k[kb] + delta) / n)
    en = np.exp(-2j * np.pi * np.outer(i, k[kn] + delta) / n)
    wb2 = shape[kb] ** 2
    scale = 2.0 / n ** 2

    def cost(Xb, Xn):
        pb = np.abs(Xb) ** 2 * wb2 * scale
        pn = np.abs(Xn) ** 2 * scale
        return np.sum(1.0 / pb) / len(kb) ** 2 + w_notch * np.mean(pn) * len(kb)

    mod = np.exp(-1j * np.pi * 2 * delta * i / n)       # shifts the DFT grid by delta bins

    def spec(x):
        return np.fft.fft(x * mod)[:kmax]

    target = np.zeros(kmax)
    target[band] = 1 / shape[band]
    best_x, best_c = None, np.inf
    x = np.sign(np.real(np.fft.ifft(np.concatenate([target, np.zeros(n - kmax)]) * np.exp(2j * np.pi * rng.random(n))) / mod))
    x[x == 0] = 1
    for it in range(200):
        X = spec(x)
        c = cost(X[kb], X[kn])
        if c < best_c:
            best_c, best_x = c, x.copy()
        Y = 0.3 * X
        a = np.mean(np.abs(X[band]) * shape[band])
        Y[band] = a * target[band] * np.exp(1j * np.angle(X[band]))
        Y[notch] = 0
        full = np.zeros(n, complex)
        full[:kmax] = Y
        x = np.sign(np.real(np.fft.ifft(full) / mod))
        x[x == 0] = 1
    x = best_x
    X = spec(x)
    Xb, Xn = X[kb].copy(), X[kn].copy()
    best = cost(Xb, Xn)
    for p in range(passes):
        flips = 0
        for j in rng.permutation(n):
            db = -2 * x[j] * eb[j]
            dn = -2 * x[j] * en[j]
            c = cost(Xb + db, Xn + dn)
            if c < best:
                best, Xb, Xn = c, Xb + db, Xn + dn
                x[j] = -x[j]
                flips += 1
        if flips == 0:
            break
    return x


def line_powers(bits):
    """One-sided powers of the 6000-bit pattern's lines at 625 kHz, with the NRZ shape (as onebit_spectra)."""
    n = len(bits)
    X = np.fft.rfft(bits) / n
    f = np.fft.rfftfreq(n, 1 / OB.FB)
    p = 2 * np.abs(X) ** 2 * np.sinc(f / OB.FB) ** 2
    return f, p


def main():
    p = design_grid(3000, 0.0, seed=11)
    q = design_grid(3000, 0.5, seed=12)
    A = np.concatenate([p, p])
    B = np.concatenate([q, -q])
    f, pa = line_powers(A)
    _, pb = line_powers(B)
    inb = (f >= OB.F_LO) & (f <= OB.F_HI)
    k = np.arange(len(f))
    for name, pw, own in (("A (even lines)", pa, k % 2 == 0), ("B (odd lines)", pb, k % 2 == 1)):
        gps = np.zeros(len(f), bool)
        for fc in OB.GPS.values():
            gps |= np.abs(f - fc) <= OB.NOTCH_HALF
        sel = inb & own & ~gps                               # the measured lines: the GPS notches are left out
        other = inb & ~own
        frac = pw[inb].sum()
        eff = sel.sum() ** 2 / np.sum(1 / pw[sel])          # K^2 / sum(1/p): onebit_spectra's effective fraction
        leak = pw[other].max() if other.any() else 0
        notches = []
        for g, fc in OB.GPS.items():
            m = own & (np.abs(f - fc) <= OB.NOTCH_HALF)
            notches.append("%s %.1f" % (g, 10 * np.log10(pw[m].mean() / pw[sel].mean())))
        print("%-16s %4d lines in band, %.1f %% of the power in band, effective %.1f %%; GPS dBc %s; the other output's lines: %s"
              % (name, sel.sum(), 100 * frac, 100 * eff, ", ".join(notches),
                 "none (%.1e)" % leak if leak < 1e-20 else "%.1e" % leak))
    for name, x in (("A", A), ("B", B)):
        with open(os.path.join(HERE, "pattern_%s.txt" % name), "w") as fh:
            fh.write("".join("1" if b > 0 else "0" for b in x) + "\n")
    print("wrote sim/pattern_A.txt, sim/pattern_B.txt (6000 bits each, first bit first on the wire)")


if __name__ == "__main__":
    main()
