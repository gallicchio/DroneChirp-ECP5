#!/usr/bin/env python3
"""sim_onebit_gnss.py - one-bit GNSS sampling at 3.75 GS/s through the DDC of onebit_ddc.py.

Band-limited Gaussian noise (shaped by a model of the analog front end), interferers,
the transmitter's own periodic leakage and GPS C/A signals are summed, sampled to one
bit at 3.75 GS/s (the sign, as the pod's sampler or the GTP slicer does), and passed
through the bit-exact DDC.  The same filters on the unquantized input ("float twin")
are the reference, so each loss is the one-bit sampler's, the requantizer's or the
interference's alone.

Losses are Bussgang's (weak-signal, exact to first order, no test tones):
    loss = S_y(f) / (g^2 S_n(f)),  g = E[2 p(-i)] = sqrt(2/pi)/sigma without interference,
averaged over the signals' main lobe; S_y is the one-bit output through the integer DDC,
S_n the unquantized noise through the same filters.  A single-tone measurement is run
as a cross-check.  (Several test tones in one record dither each other in the limiter
and make the loss look smaller: do not do that.)

Results (printed, and written to sim/gnss_timing/out/results_<plan>.json):
  1. the one-bit loss per channel, per front-end shape and broadband floor;
  2. the fixed-point DDC's loss (integer model against float twin, same one-bit input),
     and the extra loss of the 'XOR + popcount' sign-LO alternative;
  3. the requantizer's loss at 2, 3, 4 and 8 bits;
  4. the loss against interference power: a CW at 1590 MHz, the transmitter's leakage
     (designed pattern A, and an un-notched pattern) with and without the canceller;
  5. GPS C/A acquisition on the L1 channel, unquantized / one-bit / one-bit + 2-bit.
make_figures.py draws docs/images/gnss_timing/ from them.

    python3 sim_onebit_gnss.py                 # L1-group lane (FRONTEND.md I6), ~10 min on 32 cores
    python3 sim_onebit_gnss.py --plan tri      # the rev-B tri-band lane (GATEWARE.md Appendix A)
    python3 sim_onebit_gnss.py --quick         # fewer samples, a smoke test
"""
import os
import sys
import json
import argparse
import numpy as np
from scipy import signal

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import onebit_ddc as dd                                    # noqa: E402

FS = dd.FS
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
IMG = os.path.join(ROOT, "docs", "images", "gnss_timing")
OUT = os.path.join(HERE, "out")
os.makedirs(IMG, exist_ok=True)
os.makedirs(OUT, exist_ok=True)

BANDS = {  # the front end's pass bands (FRONTEND.md's assumption), MHz
    "L1": (1559.0, 1610.0),
    "L2": (1215.0, 1254.0),
    "L5": (1164.0, 1191.0),
}


# ------------------------------------------------------------------ front-end shapes
def bw_shape(f, lo, hi, order=6):
    fc, hb = 0.5 * (lo + hi), 0.5 * (hi - lo)
    return 1.0 / (1.0 + ((f - fc) / hb) ** (2 * order))


def mask(f_mhz, kind, floor_db):
    """|H|^2 of the front end at the comparator, in-band density 1."""
    if kind == "L1":
        m = bw_shape(f_mhz, *BANDS["L1"])
    elif kind == "L1g":
        # FRONTEND.md's lane: the L1 group 1559-1606 MHz through four SAWs (steep edges)
        m = bw_shape(f_mhz, 1559.0, 1606.0, order=12)
    elif kind == "tri":
        m = np.maximum.reduce([bw_shape(f_mhz, *BANDS[b]) for b in BANDS])
    elif kind == "wide":
        m = bw_shape(f_mhz, 1160.0, 1615.0, order=8)
    else:
        raise ValueError(kind)
    return m + 10 ** (floor_db / 10)


def shaped_noise(n, kind, floor_db, rng):
    """Real Gaussian noise, one-sided density 2/FS (white sigma=1 input) inside the bands."""
    w = rng.standard_normal(n)
    Wf = np.fft.rfft(w)
    f = np.fft.rfftfreq(n, 1 / FS) / 1e6
    Wf *= np.sqrt(mask(f, kind, floor_db))
    return np.fft.irfft(Wf, n)


def noise_power(kind, floor_db):
    f = np.linspace(0, FS / 2, 400001)
    return np.trapezoid(mask(f / 1e6, kind, floor_db), f) * 2 / FS   # variance


def tone_amp(cn0_dbhz):
    """Amplitude of a real tone with the given C/N0 against one-sided N0 = 2/FS."""
    return np.sqrt(4 * 10 ** (cn0_dbhz / 10) / FS)


# ------------------------------------------------------------------ GPS C/A
G2TAPS = {1: (2, 6), 2: (3, 7), 3: (4, 8), 4: (5, 9), 5: (1, 9), 6: (2, 10), 7: (1, 8), 8: (2, 9),
          9: (3, 10), 10: (2, 3), 11: (3, 4), 12: (5, 6), 13: (6, 7), 14: (7, 8), 15: (8, 9),
          16: (9, 10), 17: (1, 4), 18: (2, 5), 19: (3, 6), 20: (4, 7), 21: (5, 8), 22: (6, 9),
          23: (1, 3), 24: (4, 6), 25: (5, 7), 26: (6, 8), 27: (7, 9), 28: (8, 10), 29: (1, 6),
          30: (2, 7), 31: (3, 8), 32: (4, 9)}


def ca_code(prn):
    g1 = [1] * 10
    g2 = [1] * 10
    out = []
    a, b = G2TAPS[prn]
    for _ in range(1023):
        out.append(g1[9] ^ g2[a - 1] ^ g2[b - 1])
        f1 = g1[2] ^ g1[9]
        f2 = g2[1] ^ g2[2] ^ g2[5] ^ g2[7] ^ g2[8] ^ g2[9]
        g1 = [f1] + g1[:9]
        g2 = [f2] + g2[:9]
    return np.array(out, np.int8)


assert "".join(map(str, ca_code(1)[:10])) == "1100100000"     # octal 1440 (IS-GPS-200)
assert "".join(map(str, ca_code(2)[:10])) == "1110010000"     # octal 1620


# ------------------------------------------------------------------ measurement
def cn0_tone(y, fs_out, fb, pass_hz, excl=60e3):
    """C/N0 (dB-Hz) of a tone at baseband fb in complex output y."""
    m = np.arange(len(y))
    ph = np.exp(-2j * np.pi * fb * m / fs_out)
    a = np.mean(y * ph)
    r = y - a * np.conj(ph)
    f, S = signal.welch(r, fs=fs_out, nperseg=4096, return_onesided=False, scaling="density")
    sel = (np.abs(f) < 0.8 * pass_hz) & (np.abs(f - fb) > excl)
    return 10 * np.log10(np.abs(a) ** 2 / np.mean(S[sel]))


def tones_for(chs, cn0=65.0):
    """One test tone per channel, offset from the centre (MHz offsets avoid the 625 kHz comb)."""
    offs = {"L1": 0.70e6, "L2C": 0.70e6, "L5": 1.30e6, "B1I": 0.70e6, "G1": 1.30e6, "L5w": 1.3e6}
    return [(ch.f_c + offs.get(ch.name, 0.7e6), offs.get(ch.name, 0.7e6), cn0) for ch in chs]


def add_tones(x, n0, tones, amp_scale=1.0):
    t = (np.arange(len(x)) + n0) / FS
    for f, _, cn0 in tones:
        x += amp_scale * tone_amp(cn0) * np.cos(2 * np.pi * f * t + 0.3)
    return x


def make_input(nchunks, chunk, kind, floor_db, rng, extra=None):
    """Analog input = shaped noise + tones (+ extra(x, n0) for interferers/signals)."""
    xs = []
    for c in range(nchunks):
        x = shaped_noise(chunk, kind, floor_db, rng)
        if extra is not None:
            x = extra(x, c * chunk)
        xs.append(x.astype(np.float32))
    return np.concatenate(xs)


def cic_float(v, ch):
    """The CIC as N boxcars of length R2 then decimation (numerically stable in float;
    identical to integrators + combs, which overflow float64 precision over long records)."""
    box = np.ones(ch.R2)
    for _ in range(ch.N):
        v = np.convolve(v, box)[:len(v)]
    return v[ch.R2 - 1::ch.R2]


def run_chain(ch, xa, quantize=True, blocks=8):
    """Stage 1 in blocks (memory), then the rest on the whole record."""
    if quantize:
        x = np.where(xa >= 0, 1, -1).astype(np.int8)
    else:
        x = xa.astype(np.float64)
    T = len(x) // dd.W
    nb = max(1, blocks)
    edges = np.linspace(0, T, nb + 1).astype(int)
    parts_r, parts_i = [], []
    ov = ch.win_words - 1
    for a, b in zip(edges[:-1], edges[1:]):
        a0 = max(0, a - ov)
        seg = x[a0 * dd.W:b * dd.W]
        if quantize:
            Pr, Pi = ch.stage1(seg)
        else:
            Tn = len(seg) // dd.W
            xw = seg.reshape(Tn, dd.W)
            cols = [xw[j:Tn - ch.win_words + 1 + j] for j in range(ch.win_words)]
            X = np.hstack(cols)
            i = np.arange(ch.L)
            wc = 2 * np.pi * ch.f_c / FS
            P = X @ (ch.coef_max * ch.w * np.exp(-1j * wc * i))
            Pr, Pi = P.real, P.imag
        drop = (a - a0) - ov if a > 0 else 0
        parts_r.append(Pr[drop:])
        parts_i.append(Pi[drop:])
    Pr = np.concatenate(parts_r)
    Pi = np.concatenate(parts_i)
    if quantize:
        Yr, Yi = ch.rotate(Pr, Pi)
        Zr, Zi = ch.cic(Yr, Yi)
        Or, Oi = ch.fir(Zr, Zi)
        return Or + 1j * Oi
    # float twin from here
    P = Pr + 1j * Pi
    t = np.arange(len(P))
    ph = 2 * np.pi * ((ch.dphi * t) % dd.TWO32) / dd.TWO32
    v = cic_float(P * np.exp(-1j * ph), ch) / 2.0 ** ch.cic_shift
    h = ch.h / (1 << (ch.fir_bits - 1))
    v = np.convolve(v, h)[len(h) - 1:len(v)]
    return v[ch.F - 1::ch.F]


def run_signlo(ch, xa):
    """'XOR + popcount' alternative: x times a sign LO (sign(cos), -sign(sin)), 20-sample
    boxcar (1st-order CIC, R=20), then the same CIC and FIR (float)."""
    x = np.where(xa >= 0, 1.0, -1.0)
    n = np.arange(len(x))
    ph = 2 * np.pi * ((ch.f_c / FS * n) % 1.0)
    y = x * (np.sign(np.cos(ph)) - 1j * np.sign(np.sin(ph)))
    T = len(y) // dd.W
    v = y[:T * dd.W].reshape(T, dd.W).sum(axis=1)
    v = cic_float(v, ch)
    h = ch.h / (1 << (ch.fir_bits - 1))
    v = np.convolve(v, h)[len(h) - 1:len(v)]
    return v[ch.F - 1::ch.F]


def drop_edges(y, ch):
    k = 8 + len(ch.h) // ch.F
    return y[k:-k] if len(y) > 2 * k else y


def band_psd(y, fs, half_bw):
    f, S = signal.welch(y, fs=fs, nperseg=4096, return_onesided=False, scaling="density", detrend=False)
    return float(np.mean(S[np.abs(f) <= half_bw]))


def sig_half_bw(ch):
    """Where the signals' main lobes sit in each channel: the band the loss is averaged over
    (GLONASS: the FDMA carriers' span)."""
    return {"L5": 4.0e6, "G1": 3.7e6, "B1I": 2.0e6}.get(ch.name, 1.0e6)


def bussgang_gain(xn, xi=None):
    """Weak-signal gain of the comparator sign(n + i + s): d E[y | s] / ds = E[2 p(-i)], for
    Gaussian noise n of standard deviation sigma and a known interference i (Bussgang)."""
    sig = float(np.std(xn))
    if xi is None:
        return np.sqrt(2 / np.pi) / sig
    return float(np.mean(2 * np.exp(-0.5 * (xi / sig) ** 2) / np.sqrt(2 * np.pi))) / sig


def loss_bussgang(ch, xn, xi=None, cancel=False, yn=None):
    """C/N0 loss (dB) of a weak signal through the one-bit sampler and the integer DDC,
    against the same DDC on the unquantized noise alone: S_y(f) / (g^2 S_n(f)), averaged over
    the signals' main lobe.  Exact to first order in the signal; no test tones needed."""
    u = xn if xi is None else xn + xi
    g = bussgang_gain(xn, xi)
    yq = drop_edges(run_chain(ch, u, quantize=True), ch)
    if cancel:
        yq, _ = canceller(yq, ch)
    if yn is None:
        yn = drop_edges(run_chain(ch, xn, quantize=False), ch)
    hb = sig_half_bw(ch)
    return 10 * np.log10(band_psd(yq, ch.fs_out, hb) / (g ** 2 * band_psd(yn, ch.fs_out, hb))), yq, yn


def requant_loss(y, ch):
    """Bussgang at baseband: q = requant(y); loss = S_q / (g_q^2 S_y), g_q = Re E[y* q] / E|y|^2."""
    sig = np.sqrt(0.5 * np.mean(np.abs(y) ** 2))
    hb = sig_half_bw(ch)
    Sy = band_psd(y, ch.fs_out, hb)
    res = {}
    for bits, step in ((2, 1.0), (3, 0.586), (4, 0.335), (8, 0.04)):
        q, _ = dd.requant(y, bits, step * sig)
        gq = float(np.real(np.mean(np.conj(y) * q)) / np.mean(np.abs(y) ** 2))
        res[bits] = 10 * np.log10(band_psd(q, ch.fs_out, hb) / (gq ** 2 * Sy))
    return res


def signlo_chain(ch, x):
    """The 'XOR + popcount' alternative, linear in its +-1 input x."""
    n = np.arange(len(x))
    ph = 2 * np.pi * ((ch.f_c / FS * n) % 1.0)
    y = x * (np.sign(np.cos(ph)) - 1j * np.sign(np.sin(ph)))
    T = len(y) // dd.W
    v = cic_float(y[:T * dd.W].reshape(T, dd.W).sum(axis=1), ch)
    h = ch.h / (1 << (ch.fir_bits - 1))
    v = np.convolve(v, h)[len(h) - 1:len(v)]
    return v[ch.F - 1::ch.F]


def chain_gain(ch, chain, f_off, n):
    """Complex gain of a linear chain at baseband offset f_off: a noiseless unit tone through it."""
    t = np.arange(n) / FS
    y = drop_edges(chain(np.cos(2 * np.pi * (ch.f_c + f_off) * t)), ch)
    m = np.arange(len(y))
    return np.abs(np.mean(y * np.exp(-2j * np.pi * f_off * m / ch.fs_out)))


# ------------------------------------------------------------------ experiments
def exp_loss(chs, args, rng):
    """One-bit loss per front end and floor (Bussgang, no tones); fixed point; sign-LO
    alternative; requantizer.  Then a single-tone cross-check per channel."""
    rows = []
    if args.plan == "tri":
        cases = [("L1", -80), ("L1", -30), ("tri", -80), ("tri", -40), ("tri", -30), ("tri", -20), ("wide", -30)]
    else:
        cases = [("L1g", -80), ("L1g", -40), ("L1g", -30), ("L1g", -20)]
    REF = args.ref
    for kind, floor_db in cases:
        xn = make_input(args.chunks, args.chunk, kind, floor_db, rng)
        for ch in chs:
            if kind in ("L1", "L1g") and ch.name not in ("L1", "B1I", "G1"):
                continue
            loss, yq, yn = loss_bussgang(ch, xn)
            row = dict(frontend=kind, floor_db=floor_db, ch=ch.name, loss_1bit=loss,
                       pnoise=noise_power(kind, floor_db))
            if (kind, floor_db) == REF:
                hb = sig_half_bw(ch)
                xq = np.where(xn >= 0, 1.0, -1.0).astype(np.float32)
                yqf = drop_edges(run_chain(ch, xq, quantize=False), ch)
                row["loss_fixed_point"] = 10 * np.log10(band_psd(yq, ch.fs_out, hb) / band_psd(yqf, ch.fs_out, hb))
                ysl = drop_edges(signlo_chain(ch, xq.astype(np.float64)), ch)
                gsl = chain_gain(ch, lambda v: signlo_chain(ch, v), 0.3e6, 200 * ch.D)
                gda = chain_gain(ch, lambda v: run_chain(ch, v, quantize=False), 0.3e6, 200 * ch.D)
                row["loss_signlo_extra"] = 10 * np.log10((band_psd(ysl, ch.fs_out, hb) / gsl ** 2) /
                                                         (band_psd(yqf, ch.fs_out, hb) / gda ** 2))
                row["requant"] = requant_loss(yq, ch)
                row["out_sigma"] = float(np.sqrt(0.5 * np.mean(np.abs(yq) ** 2)))
            rows.append(row)
            print(json.dumps({k: (round(v, 3) if isinstance(v, float) else v) for k, v in row.items()
                              if k != "requant"}), row.get("requant", ""), flush=True)
        if (kind, floor_db) == REF:
            xq = np.where(xn[:8_000_000] >= 0, 1.0, -1.0)
            f, S = signal.welch(xq, fs=FS, nperseg=1 << 16)
            fa, Sa = signal.welch(xn[:8_000_000].astype(np.float64), fs=FS, nperseg=1 << 16)
            np.savez(os.path.join(OUT, f"rawspec_{kind}.npz"), f=f, S1=S, Sa=Sa)
            print("1-bit balance (fraction of ones):", float(np.mean(xn >= 0)))
    # cross-check: one weak tone per run, in its own channel only (several tones in one record
    # act as out-of-band dither for each other and lower the apparent loss)
    for ch, tone in zip(chs, tones_for(chs)):
        xa = make_input(args.chunks, args.chunk, REF[0], REF[1], rng, extra=lambda x, n0: add_tones(x, n0, [tone]))
        yf = drop_edges(run_chain(ch, xa, quantize=False), ch)
        yq = drop_edges(run_chain(ch, xa, quantize=True), ch)
        cf = cn0_tone(yf, ch.fs_out, tone[1], ch.pass_hz)
        cq = cn0_tone(yq, ch.fs_out, tone[1], ch.pass_hz)
        row = dict(frontend=REF[0], floor_db=REF[1], ch=ch.name, check="single tone", cn0_float=cf, cn0_1bit=cq,
                   loss_tone=cf - cq)
        rows.append(row)
        print(json.dumps({k: (round(v, 3) if isinstance(v, float) else v) for k, v in row.items()}), flush=True)
        np.save(os.path.join(OUT, f"spec_{args.plan}_{ch.name}_float.npy"), yf[:60000].astype(np.complex64))
        np.save(os.path.join(OUT, f"spec_{args.plan}_{ch.name}_1bit.npy"), yq[:60000].astype(np.complex64))
        v2, _ = dd.requant(yq, 2, np.sqrt(0.5 * np.mean(np.abs(yq) ** 2)))
        np.save(os.path.join(OUT, f"spec_{args.plan}_{ch.name}_2bit.npy"), v2[:60000].astype(np.complex64))
    return rows


def leakage_wave(n, n0, pattern_bits, kind, floor_db, stop_extra_db=-30.0):
    """The transmitter's periodic signal as it reaches the comparator: the 6000-bit
    pattern (+-1, one value per sample, synchronous: sampler A) through the front end
    (its pass bands, where the pattern carries only its own notches, plus a stop-band
    floor).  Periodic with period len(pattern) samples exactly."""
    P = len(pattern_bits)
    per = 2.0 * pattern_bits - 1.0
    F = np.fft.rfft(per)
    f = np.fft.rfftfreq(P, 1 / FS) / 1e6
    F *= np.sqrt(mask(f, kind, floor_db) + 10 ** (stop_extra_db / 10))
    wave = np.fft.irfft(F, P)
    idx = (np.arange(n) + n0) % P
    return wave[idx]


def canceller(y, ch, pat_len=6000):
    """TX-synchronous canceller: a comb notch at the pattern's lines (FS/pat_len = 625 kHz).
    At baseband the lines sit at k*625 kHz - (f_c mod 625 kHz), so the output is first
    de-rotated by delta = f_c mod 625 kHz, then the mean over all periods (pat_len/D
    samples) is the template, subtracted after rotating back.  In hardware: one small
    NCO, an exponential average per lattice phase, two complex multiplies at the output
    rate (or put f_c on the 625 kHz grid, which makes the de-rotation 1)."""
    period = pat_len // ch.D
    fl = FS / pat_len
    delta = ch.f_c - np.round(ch.f_c / fl) * fl
    m = np.arange(len(y))
    rot = np.exp(2j * np.pi * delta * m / ch.fs_out)
    u = y * rot
    M = (len(u) // period) * period
    uu = u[:M].reshape(-1, period)
    tmpl = uu.mean(axis=0)
    out = y.copy()
    out[:M] = ((uu - tmpl).reshape(-1)) * np.conj(rot[:M])
    return out, tmpl


def exp_interference(chs, args, rng):
    """Loss against interference power at the comparator (Bussgang with a known interferer):
    a CW in the L1 band, the TX's notched pattern A, an un-notched pattern; canceller off/on."""
    kind, floor_db = args.ref
    pn = noise_power(kind, floor_db)
    patA = np.array([int(c) for c in open(os.path.join(ROOT, "sim", "pattern_A.txt")).read().strip()], float)
    patR = np.random.default_rng(6000).integers(0, 2, 6000).astype(float)   # no GNSS notches
    p_unit = {}
    for nm, pat in (("A", patA), ("R", patR)):
        lw = leakage_wave(len(pat) * 4, 0, pat, kind, floor_db)
        p_unit[nm] = np.mean(lw ** 2)
    rows = []
    inrs = [-30, -20, -15, -10, -5, 0, 5, 10]
    n = args.chunks_int * args.chunk
    t = np.arange(n) / FS
    for inr in inrs:
        a_cw = np.sqrt(2 * pn * 10 ** (inr / 10))
        gA = np.sqrt(pn * 10 ** (inr / 10) / p_unit["A"])
        gR = np.sqrt(pn * 10 ** (inr / 10) / p_unit["R"])
        cases = (("cw1590", lambda: a_cw * np.cos(2 * np.pi * 1590.0e6 * t)),
                 ("tx_leak_A", lambda: gA * leakage_wave(n, 0, patA, kind, floor_db)),
                 ("tx_leak_prbs", lambda: gR * leakage_wave(n, 0, patR, kind, floor_db)))
        for label, mk in cases:
            xn = make_input(args.chunks_int, args.chunk, kind, floor_db, rng)
            xi = mk().astype(np.float32)
            for ch in chs:
                loss, yq, yn = loss_bussgang(ch, xn, xi)
                row = dict(case=label, inr_db=inr, ch=ch.name, loss=loss)
                if label.startswith("tx_leak"):
                    yc, tmpl = canceller(yq, ch)
                    hb = sig_half_bw(ch)
                    g = bussgang_gain(xn, xi)
                    row["loss_cancelled"] = 10 * np.log10(band_psd(yc, ch.fs_out, hb) / (g ** 2 * band_psd(yn, ch.fs_out, hb)))
                    row["template_rms_over_noise"] = float(np.sqrt(np.mean(np.abs(tmpl) ** 2) /
                                                                   np.mean(np.abs(yq) ** 2)))
                rows.append(row)
                print(json.dumps({k: (round(v, 3) if isinstance(v, float) else v)
                                  for k, v in row.items()}), flush=True)
    return rows


def exp_acquisition(chs, args, rng):
    """GPS C/A on L1: PCPS acquisition, 1 ms coherent x N non-coherent."""
    ch = chs[0]
    kind, floor_db = args.ref
    sats = [(3, 48.0, 1250.0, 100.3), (7, 45.0, -2730.0, 311.7), (11, 45.0, 3480.0, 801.2),
            (19, 42.0, -820.0, 555.5), (24, 40.0, 410.0, 23.9), (30, 38.0, 2210.0, 960.1)]
    codes = {p: ca_code(p) for p in range(1, 33)}
    data_bits = {p: rng.choice([-1, 1], size=100) for p, *_ in sats}
    fl1 = dd.GNSS["L1"]

    def extra(x, n0):
        t = (np.arange(len(x)) + n0) / FS
        for prn, cn0, fd, chip0 in sats:
            fchip = 1.023e6 * (1 + fd / fl1)
            cp = chip0 + t * fchip
            c = 2.0 * codes[prn][np.floor(cp).astype(np.int64) % 1023] - 1.0
            d = data_bits[prn][(np.floor(cp / 1023 / 20).astype(np.int64)) % 100]
            x += tone_amp(cn0) * c * d * np.cos(2 * np.pi * (fl1 + fd) * t + 0.1 * prn)
        return x

    xa = make_input(args.chunks_acq, args.chunk, kind, floor_db, rng, extra=extra)
    outs = {"float": run_chain(ch, xa, quantize=False), "1bit": run_chain(ch, xa, quantize=True)}
    sig = np.sqrt(0.5 * np.mean(np.abs(outs["1bit"]) ** 2))
    outs["1bit+2bit"] = dd.requant(outs["1bit"], 2, sig)[0]
    fo = ch.fs_out
    nms = int(round(fo * 1e-3))           # 6250 samples per ms
    nnc = len(outs["float"]) // nms - 1
    res = []
    peaks = {}
    for prn, cn0, fd, chip0 in sats + [(5, None, 0.0, 0.0)]:
        m = np.arange(nms)
        rep = 2.0 * codes[prn][np.floor(m / fo * 1.023e6).astype(int) % 1023] - 1.0
        Rf = np.conj(np.fft.fft(rep))
        best = {}
        for name, y in outs.items():
            dgrid = np.arange(-5000, 5001, 250.0) if cn0 is None else np.array([fd - 250, fd, fd + 250])
            bestv = None
            for dop in dgrid:
                acc = np.zeros(nms)
                for k in range(nnc):
                    seg = y[k * nms:(k + 1) * nms]
                    seg = seg * np.exp(-2j * np.pi * dop * (m + k * nms) / fo)
                    acc += np.abs(np.fft.ifft(np.fft.fft(seg) * Rf)) ** 2
                pk = acc.max()
                if bestv is None or pk > bestv[0]:
                    bestv = (pk, acc, dop)
            pk, acc, dop = bestv
            ip = int(np.argmax(acc))
            far = np.abs(((np.arange(nms) - ip + nms // 2) % nms) - nms // 2) > 20
            noise = np.mean(acc[far])
            est = 10 * np.log10(max(pk / noise - 1, 1e-9) / 1e-3)
            best[name] = dict(peak_over_floor_db=10 * np.log10(pk / noise), cn0_est=est, dop=dop)
            if prn == 7:
                peaks[name] = acc / noise
        row = dict(prn=prn, cn0_true=cn0, **{f"{k}_{q}": round(v[q], 2) for k, v in best.items()
                                              for q in ("peak_over_floor_db", "cn0_est")})
        res.append(row)
        print(json.dumps(row), flush=True)
    np.savez(os.path.join(OUT, f"acq_prn7_{args.plan}.npz"), **peaks)
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--only", default="loss,interf,acq")
    ap.add_argument("--plan", default="l1group", choices=["l1group", "tri"])
    args = ap.parse_args()
    args.chunk = dd.W * (1 << 18)                 # 5,242,880 samples = 1.398 ms
    args.chunks = 3 if args.quick else 12         # 16.8 ms per case
    args.chunks_int = 2 if args.quick else 6
    args.chunks_acq = 4 if args.quick else 9      # 12.6 ms: 11 non-coherent ms
    rng = np.random.default_rng(20261123)
    chs = dd.channel_plan(args.plan)
    args.ref = ("tri", -30) if args.plan == "tri" else ("L1g", -40)
    for ch in chs:
        print(ch.summary())
    results = {}
    if "loss" in args.only:
        results["loss"] = exp_loss(chs, args, rng)
    if "interf" in args.only:
        results["interference"] = exp_interference(chs, args, rng)
    if "acq" in args.only:
        results["acquisition"] = exp_acquisition(chs, args, rng)
    name = f"results_{args.plan}_quick.json" if args.quick else f"results_{args.plan}.json"
    old = {}
    p = os.path.join(OUT, name)
    if os.path.exists(p):
        old = json.load(open(p))
    old.update(results)
    json.dump(old, open(p, "w"), indent=1, default=float)
    print("wrote", p)


if __name__ == "__main__":
    main()
