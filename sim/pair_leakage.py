#!/usr/bin/env python3
"""sim/pair_leakage.py - how much of each dual-polarisation pattern lands on the other's lines (CLAUDE_CODE_CHAT.md
Prompt 26; docs/research/ORTHOGONAL_PAIR.md).

sim/pattern_pair.py makes A = [p, p] (period N/2: even 625 kHz lines only) and B = [q, -q] (anti-periodic: odd lines
only). Any time-invariant distortion of A alone keeps its period N/2, so A stays on the even lines whatever the
flip-flop does. B's anti-periodicity survives only an odd-symmetric distortion. A rise/fall delay mismatch
(duty-cycle distortion) is even-order: it puts some of B on the even lines, which are A's.

The waveform is computed exactly as a sum of shifted steps (no sampling grid), with rising edges late by dcd/2 and
falling edges early by dcd/2. The NB7V52M's data sheet gives no rise/fall skew; measure it on the first board.

    python3 sim/pair_leakage.py
"""
import os
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
FB = 3.75e9
T = 1 / FB


def lines(bits, dcd):
    """One-sided line powers k = 1 .. N/2-1 of the periodic +-1 NRZ waveform with duty-cycle distortion dcd (s)."""
    b = np.array(bits, float)
    n = len(b)
    prev = np.roll(b, 1)
    i = np.nonzero(b != prev)[0]
    D = b[i] - prev[i]                                   # +2 a rise, -2 a fall
    t = i * T + np.where(D > 0, dcd / 2, -dcd / 2)
    k = np.arange(1, n // 2)
    f = k / (n * T)
    c = (np.exp(-2j * np.pi * np.outer(f, t)) @ D) / (2j * np.pi * f) / (n * T)
    return k, f, 2 * np.abs(c) ** 2


def main():
    read = lambda name: [1 if c == "1" else -1 for c in open(os.path.join(HERE, name)).read().strip()]
    for name, bits, own in (("A", read("pattern_A.txt"), 0), ("B", read("pattern_B.txt"), 1)):
        for dcd in (0.0, 0.5e-12, 1e-12, 2e-12, 5e-12, 10e-12):
            k, f, p = lines(bits, dcd)
            band = (f >= 300e6) & (f <= 1500e6)
            mine, other = band & (k % 2 == own), band & (k % 2 != own)
            print("%s, duty-cycle distortion %4.1f ps: on the other output's lines in 300-1500 MHz, mean %6.1f dB, "
                  "max %6.1f dB, over its own lines' mean" % (
                      name, dcd * 1e12, 10 * np.log10(p[other].mean() / p[mine].mean() + 1e-30),
                      10 * np.log10(p[other].max() / p[mine].mean() + 1e-30)))


if __name__ == "__main__":
    main()
