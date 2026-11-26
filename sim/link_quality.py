#!/usr/bin/env python3
"""link_quality.py - what the ground RFSoC measures from each kind of transmitter.

Compares, on the same footing, today's transmitter (a Zadoff-Chu chirp from the
RFSoC's 14-bit DAC at 4 GSPS) and a 1-bit transmitter (a designed 6000-bit
pattern from a transceiver at 3.75 Gb/s, designed_6000.txt), each through the
same analog output filter, a test channel, and a receiver that samples at
4 GSPS and folds its samples into a 6400-sample window. Everything repeats
every 1.6 us, so the calculation is done on the comb lines (625 kHz apart),
including the lines above 2 GHz that the receiver's sampling folds back.

The measurement is H = (received lines) / (lines received in a cabled
calibration run). Reported for each transmitter and filter choice:
  - in-band power and the per-line signal level
  - the error in H from noise (for equal noise density)
  - the error in H from aliasing: transmitter lines above 2 GHz that fold onto
    the band and see the channel at a different frequency
  - the crest factor at the receiver's ADC
  - sidelobes of the plain cross-correlation with the reference

Power scale (calculated, not measured): the DAC's full-scale sine is taken as
+1 dBm (20 mA into the board's balun); the transceiver's largest swing as
1.07 V peak to peak differential into 100 ohm, +4.6 dBm of square wave.

    python3 link_quality.py
"""
import os
import sys
import numpy as np
from scipy import signal

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "vendored"))   # zc.py, copied from DroneSDR/sequence_notebooks

FS_RX = 4.0e9                 # ground ADC rate
NWIN = 6400                   # ground window: 1.6 us
DF = FS_RX / NWIN             # 625 kHz comb
F_LO, F_HI = 300e6, 1500e6
KMAX = 4 * NWIN               # lines kept: up to 16 GHz
F = np.arange(KMAX) * DF
BAND = (F >= F_LO) & (F <= F_HI)
# lines within 12 MHz of GPS L2 and L5 are left out for both transmitters: the
# designed pattern is deliberately weak there (onebit_spectra.py)
for _fc in (1227.60e6, 1176.45e6):
    BAND &= np.abs(F - _fc) > 12e6
P_DAC_FS_SINE_DBM = 1.0       # assumed: see the docstring
P_GT_TOTAL_DBM = 4.6          # assumed


def dbm(p_mw):
    return 10 * np.log10(np.maximum(p_mw, 1e-30))


def lines_dac():
    """One-sided line amplitudes (sqrt mW) of the RFSoC DAC's chirp, with the
    zero-order hold of a 4 GSPS DAC (images included)."""
    import io
    import contextlib
    from zc import zc_signal
    with contextlib.redirect_stdout(io.StringIO()):
        x = zc_signal(sample_rate=FS_RX, nSamples=NWIN, u=1, q=0, f_start=F_LO, f_stop=F_HI)
    x = x / np.max(np.abs(x))                       # peak at full scale, as drone_run.py does
    x = np.round(x * 8191) / 8191                   # 14 bits
    X = np.fft.fft(x) / NWIN
    a = X[np.arange(KMAX) % NWIN] * np.sinc(F / FS_RX) * np.exp(-1j * np.pi * F / FS_RX)
    # scale: a full-scale sine (peak 1) carries P_DAC_FS_SINE_DBM; its line amplitude is 1/2 two-sided
    scale = np.sqrt(10 ** (P_DAC_FS_SINE_DBM / 10) / 0.5)
    amp = a * scale
    amp[1:] *= np.sqrt(2)                           # one-sided
    return amp, 10 * np.log10(np.max(x ** 2) / np.mean(x ** 2))


def lines_bits(path=os.path.join(HERE, "designed_6000.txt"), fb=3.75e9, edge_bw=4e9):
    """The same for a repeating bit pattern from a transceiver."""
    bits = np.array([1.0 if c == "1" else -1.0 for c in open(path).read().split()[0]])
    n = len(bits)
    assert abs(n / fb - NWIN / FS_RX) < 1e-15, "pattern period must equal the ground window"
    X = np.fft.fft(bits) / n
    a = X[np.arange(KMAX) % n] * np.sinc(F / fb) * np.exp(-1j * np.pi * F / fb) / (1 + 1j * F / edge_bw)
    amp = a * np.sqrt(10 ** (P_GT_TOTAL_DBM / 10))  # +-1 square wave carries the whole power
    amp[1:] *= np.sqrt(2)
    return amp, 0.0


def tx_filter(kind):
    """Analog output filter response on the comb lines."""
    w = 2 * np.pi * np.maximum(F, 1.0)
    if kind == "none":
        return np.ones(KMAX, complex)
    b, a = signal.cheby1(7, 0.1, 2 * np.pi * 1.6e9, btype="low", analog=True)
    g = signal.freqs(b, a, w)[1]
    if kind == "lowpass":
        return g
    if kind == "lowpass x2":                          # two such filters in series
        return g * g
    if kind == "bandpass":
        b2, a2 = signal.butter(5, 2 * np.pi * 250e6, btype="high", analog=True)
        return g * g * signal.freqs(b2, a2, w)[1]
    raise ValueError(kind)


def channel(tau=5.13e-9, rho=0.3):
    """Direct path plus one reflection 5.13 ns later at 30 % amplitude. The
    delay is deliberately not a whole number of 250 ps samples: a channel made
    only of whole-sample delays looks the same at f and at 4 GHz - f, and
    aliasing would then do no harm."""
    return 1 + rho * np.exp(-2j * np.pi * F * tau)


def receive(lines):
    """Fold the lines the way 4 GSPS sampling does: line k of the window is the
    sum of every transmitted line that aliases onto it."""
    y = np.zeros(NWIN // 2 + 1, complex)
    k = np.arange(NWIN // 2 + 1)
    for z in range(KMAX // NWIN):                     # Nyquist-zone pairs
        up = z * NWIN + k                             # f = z*fs + f_k
        dn = (z + 1) * NWIN - k                       # f = (z+1)*fs - f_k
        y += lines[up]
        ok = dn < KMAX
        y[ok] += np.conj(lines[dn[ok]])
    return y


def crest_db(y):
    spec = np.zeros(NWIN, complex)
    spec[1:NWIN // 2] = y[1:NWIN // 2] / np.sqrt(2)
    spec[-(NWIN // 2 - 1):] = np.conj(spec[1:NWIN // 2][::-1])
    w = np.fft.ifft(spec).real
    return 10 * np.log10(np.max(w ** 2) / np.mean(w ** 2))


def main():
    kb = np.where(BAND[:NWIN // 2 + 1])[0]
    hch = channel()
    one = np.ones(KMAX, complex)
    rows = []
    for name, maker in (("RFSoC DAC, Zadoff-Chu", lines_dac), ("transceiver, designed bits", lines_bits)):
        amp, _ = maker()
        for filt in ("none", "lowpass", "lowpass x2", "bandpass"):
            g = tx_filter(filt)
            sent = amp * g
            p_in = np.sum(np.abs(sent[BAND]) ** 2)
            p_all = np.sum(np.abs(sent) ** 2)
            p_above = np.sum(np.abs(sent[F > 2e9]) ** 2)
            y_cal = receive(sent * one)                 # cabled calibration: H = 1
            y = receive(sent * hch)                     # through the test channel
            h_est = y[kb] / y_cal[kb]
            h_true = hch[kb]
            err = h_est - h_true
            alias_db = 10 * np.log10(np.mean(np.abs(err / h_true) ** 2) + 1e-30)
            alias_deg = np.degrees(np.sqrt(np.mean(np.angle(h_est / h_true) ** 2)))
            # noise: same density for every case; reference it to the DAC case below
            pl = np.abs(y_cal[kb]) ** 2                 # received calibration line powers
            rows.append(dict(name=name, filt=filt, p_in=dbm(p_in), p_all=dbm(p_all), p_above=dbm(p_above),
                             line=dbm(np.mean(pl)), eff=dbm(len(kb) ** 2 / np.sum(1 / pl) / len(kb)),
                             alias_db=alias_db, alias_deg=alias_deg, crest=crest_db(y), pl=pl, y=y_cal[kb]))
    ref = [r for r in rows if r["name"].startswith("RFSoC") and r["filt"] == "bandpass"][0]
    print("power scale: DAC full-scale sine %+.1f dBm, transceiver total %+.1f dBm (both assumed; see the docstring)"
          % (P_DAC_FS_SINE_DBM, P_GT_TOTAL_DBM))
    print("%-27s %-11s %8s %9s %10s %9s %9s %11s %9s %7s" %
          ("transmitter", "TX filter", "in band", "above 2G", "mean line", "effective", "vs DAC", "alias error", "alias", "crest"))
    print("%-27s %-11s %8s %9s %10s %9s %9s %11s %9s %7s" %
          ("", "", "dBm", "dBm", "dBm", "dBm/line", "dB", "dB", "deg rms", "dB"))
    for r in rows:
        print("%-27s %-11s %8.1f %9.1f %10.1f %9.1f %9.1f %11.1f %9.3f %7.1f" %
              (r["name"], r["filt"], r["p_in"], r["p_above"], r["line"], r["eff"], r["eff"] - ref["eff"],
               r["alias_db"], r["alias_deg"], r["crest"]))
    print()
    print("'effective' is the flat line level that would give the same average noise on H;")
    print("'vs DAC' compares it with the DAC through the band-pass. 'alias error' is the rms error in H")
    print("from lines above 2 GHz folding into the band, for a channel with a 30 % reflection 5.13 ns late.")

    # plain cross-correlation with the reference (what HDF5_quicklook does), no noise
    print()
    print("cross-correlation of one received window with the reference, band-pass case:")
    for r in [x for x in rows if x["filt"] == "bandpass"]:
        for label, spec in (("matched (received x conj(reference))", np.abs(r["y"]) ** 2),
                            ("equalized (received / reference)", np.ones(len(kb)))):
            full = np.zeros(NWIN, complex)
            full[kb] = spec
            c = np.abs(np.fft.ifft(full))
            c /= c.max()
            main_w = 4                                   # samples either side of the peak: the main lobe
            side = np.r_[c[main_w:NWIN // 2], c[NWIN // 2:-main_w]]
            far = np.r_[c[40:NWIN // 2], c[NWIN // 2:-40]]
            print("  %-27s %-38s highest sidelobe %6.1f dB, beyond 10 ns %6.1f dB peak, %6.1f dB rms" %
                  (r["name"], label, 20 * np.log10(side.max()), 20 * np.log10(far.max()),
                   10 * np.log10(np.mean(far ** 2))))

    print()
    print("loss of a line's coherent amplitude to random timing jitter, exp(-(2 pi f sigma)^2 / 2):")
    for sig in (1e-12, 3e-12, 10e-12):
        print("  sigma %4.0f ps: %.3f dB at 300 MHz, %.3f dB at 1500 MHz; the scattered power is %5.1f dBc at 1500 MHz"
              % (sig * 1e12, *[20 * np.log10(np.exp(-(2 * np.pi * f * sig) ** 2 / 2)) for f in (300e6, 1500e6)],
                 10 * np.log10((2 * np.pi * 1500e6 * sig) ** 2)))


if __name__ == "__main__":
    main()
