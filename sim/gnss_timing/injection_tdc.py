#!/usr/bin/env python3
"""injection_tdc.py - the transmit flip-flop's output, injected 20 dB under the GNSS noise at the sampler, as a
built-in time-difference monitor between the chirp's edges and the GNSS samples.

docs/gnss_timing/FRONTEND.md section 1.4.  The sampler takes sign(gnss + inj) at every 3.75 GHz edge, where inj is
the same channel's transmit flip-flop output, through a resistor network and a one-pole low-pass (tau 130 ps).  Folding
the one-bit stream modulo the pattern length averages the GNSS noise away (it does not repeat every 1.6 us) and
leaves a scaled copy of inj sampled at the sampler's phase within each bit.  At the pattern's transitions that
value depends on where the sampler's aperture sits on the transmit edge: a time-difference measurement between the
transmit flip-flop and the sampler, which are the only parts of the clock path the chirp and the GNSS samples do not
share.

The model: band-pass GNSS noise (the 4-SAW L1 chain of onebit_gnss.py) at unit variance, plus inj = a * (the NRZ
pattern through a one-pole low-pass), sampled at phase phi + delta, hard-limited, folded.  delta is recovered by a
least-squares fit of the fold to the known pattern and pulse shape, plus a constant (the threshold offset).
Reports the scatter of delta per 10 ms of data, scaled to 1 s, the fit's slope (bias), the error a threshold offset
makes with and without the constant, and the loss the injection costs the GNSS signal.

Usage:  python3 sim/gnss_timing/injection_tdc.py [--runs 12]
Writes: build/gnss_timing/injection_tdc.json
"""
import json, os, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
import onebit_gnss as og  # noqa: E402

FS = 3.75e9
T = 1 / FS
PATTERN = os.path.join(ROOT, "build", "gnss_timing", "pattern_D_200-1875_L1grp_L2grp.txt")
A_INJ = 0.10            # injection amplitude re. the GNSS noise sigma: -20 dB in power
TAU = 130e-12           # one-pole time constant: 10-90 % rise 2.2 tau = 286 ps, about a bit (slope at every phase)
PHI = 0.62 * T          # the sampler's (unknown, fixed) phase after the transmit edge


def inj_wave(bits, phase):
    """The low-passed NRZ at times k T + phase, 0 <= phase < T, for one period (periodic steady state)."""
    # one-pole response to a periodic NRZ: v(kT+phase) = b_k + (v(kT) - b_k) exp(-phase/tau), with
    # v((k+1)T) = b_k + (v(kT) - b_k) exp(-T/tau); iterate twice round the period for the steady state
    key = bits.tobytes()
    if key not in _VK:
        e1, v, vk = np.exp(-T / TAU), 0.0, np.zeros(len(bits))
        for _ in range(2):
            for k in range(len(bits)):
                vk[k] = v
                v = bits[k] + (v - bits[k]) * e1
        _VK[key] = vk
    return bits + (_VK[key] - bits) * np.exp(-phase / TAU)


_VK = {}


def run(bits, delta, n_periods, rng, h):
    n = len(bits)
    v = A_INJ * inj_wave(bits, PHI + delta)
    block = n * 640                                    # 3.84 M samples, 1.02 ms
    nb = n_periods // 640
    acc = np.zeros(n)
    for _ in range(nb):
        w = np.fft.irfft(np.fft.rfft(rng.standard_normal(block)) * h, block)
        w /= np.std(w)
        y = np.sign(w + np.tile(v, 640))
        acc += y.reshape(640, n).sum(axis=0)
    return acc / (nb * 640)


def fit_delta(fold, bits, grid):
    """Least squares over a fine grid of delta: fold ~ c * inj_wave(PHI + delta) + b; returns delta.

    The constant b is required (2026-11-24, docs/gnss_timing/GPSDO_LESSONS.md): a sampler threshold offset theta adds
    about sqrt(2/pi) theta / sigma to every bin of the fold, and the injection's 1 nF coupling removes the pattern's own
    DC.  Fitted without b, an offset of 0.1 sigma moves delta by -3.1 ps with today's pattern (its DC is 0.97 %), and
    the error scales with theta / sigma, so it drifts with the GNSS chain's gain.  With b it is gone (offset_check)."""
    best = None
    one = np.ones(len(bits))
    for d in grid:
        m = inj_wave(bits, PHI + d)
        A = np.vstack([m, one]).T
        coef = np.linalg.lstsq(A, fold, rcond=None)[0]
        r = np.sum((fold - A @ coef) ** 2)
        if best is None or r < best[0]:
            best = (r, d)
    return best[1]


def offset_check(bits, grid):
    """The fold's expected value, E[sign(w + v + theta)] = erf((v + theta) / sqrt 2) for unit-variance noise, fitted
    with and without the constant: the delay error a threshold offset makes, noise-free."""
    from math import erf, sqrt
    verf = np.vectorize(erf)
    v = A_INJ * inj_wave(bits, PHI)
    out = {}
    for theta in (0.0, 0.03, 0.1, 0.3):
        f = verf((v + theta) / sqrt(2))
        with_b = fit_delta(f, bits, grid)
        best = None
        for d in grid:                                  # the old fit, c * m alone
            m = inj_wave(bits, PHI + d)
            c = np.dot(f, m) / np.dot(m, m)
            r = np.sum((f - c * m) ** 2)
            if best is None or r < best[0]:
                best = (r, d)
        out["theta_%.2f_sigma" % theta] = dict(with_constant_ps=float(with_b * 1e12), without_ps=float(best[1] * 1e12))
        print("threshold offset %.2f sigma: delta error %+.2f ps with the constant, %+.2f ps without" %
              (theta, with_b * 1e12, best[1] * 1e12), flush=True)
    return out


def main(argv):
    runs = int(argv[argv.index("--runs") + 1]) if "--runs" in argv else 12
    s = open(PATTERN).read().strip()
    bits = np.array([1.0 if c == "1" else -1.0 for c in s])
    n = len(bits)
    block = n * 640
    fr = np.fft.rfftfreq(block, T)
    h = np.sqrt(og.chain_power(fr, [og.B_L1]))
    rng = np.random.default_rng(3)
    n_periods = 640 * 10                               # 10.2 ms of data per estimate
    grid = np.linspace(-4e-12, 4e-12, 161)             # 0.05 ps steps
    out = {"a_inj": A_INJ, "tau_s": TAU, "phi_s": PHI, "ms_per_estimate": n_periods * n * T * 1e3,
           "pattern_dc": float(bits.mean())}
    out["offset_check"] = offset_check(bits, np.linspace(-12e-12, 4e-12, 321))
    for delta in (0.0, 2e-12):
        est = []
        for r in range(runs):
            fold = run(bits, delta, n_periods, rng, h)
            est.append(fit_delta(fold, bits, grid))
        est = np.array(est)
        out["delta_%.0fps" % (delta * 1e12)] = dict(mean_ps=float(est.mean() * 1e12), std_ps=float(est.std(ddof=1) * 1e12))
        print("true delta %.1f ps: estimate %.3f +- %.3f ps per %.1f ms (-> %.4f ps in 1 s)" %
              (delta * 1e12, est.mean() * 1e12, est.std(ddof=1) * 1e12, out["ms_per_estimate"],
               est.std(ddof=1) * 1e12 * np.sqrt(out["ms_per_estimate"] / 1e3)), flush=True)
    # what the injection costs the GNSS signal: the arcsine-law loss with a deterministic -20 dB square wave is not
    # Gaussian; bound it by the total-power argument: the one-bit gain falls as 1/sqrt(1 + a^2)
    out["gnss_loss_bound_db"] = float(10 * np.log10(1 + A_INJ ** 2))
    print("GNSS loss bound from the added power: %.3f dB" % out["gnss_loss_bound_db"])
    json.dump(out, open(os.path.join(ROOT, "build", "gnss_timing", "injection_tdc.json"), "w"), indent=1)


if __name__ == "__main__":
    main(sys.argv[1:])
