"""The in-flight monitor's host side (cores/monitor.py): the window coefficients for a centre frequency, the NCO
step on the coherent grid, a bit-exact model of the gateware's averaged record, and the lines from a record.

Written without migen (the host tool imports it), from the same definitions as cores/ddc.py; sim/run_monitor.py
checks that the two agree bit for bit (the RTL against `model`).

    the record     acc[k], k = 0 .. L-1 (L = P / 10 = N / 400): the sum over M periods of the baseband sample k
    the lines      X[m] = sum_k acc[k] e^(-j 2 pi m k / L) / (M L),  m = -L/2 .. L/2 - 1,  at f_c + m fs / N
"""
import math
import numpy as np

A, GROUPS, NCO_BITS, NCO_AMP, CIC_R, CIC_N = 63, 20, 10, 8191, 10, 4
Y_W, ACC_W, DEPTH = 20, 36, 1024


def window():
    return [min(i + 1, 79 - i) for i in range(80)]


def coefficients(fs, fd):
    w = 2 * math.pi * fd / fs
    h = window()
    return ([round(A * h[i] / 40 * math.cos(-w * i)) for i in range(80)],
            [round(A * h[i] / 40 * math.sin(-w * i)) for i in range(80)])


def group_rom(c, g):
    return [sum(c[4 * g + k] for k in range(4) if (e >> k) & 1) for e in range(16)]


def cos_table():
    n = 1 << NCO_BITS
    return [round(NCO_AMP * math.cos(2 * math.pi * k / n)) for k in range(n)]


def dtheta_of(fs, fc):
    return round(((40 * fc / fs) % 1.0) * (1 << 32)) & 0xffffffff


def snap(fs, n_bits, fc):
    """The nearest f_c whose NCO step turns a whole number of times in one period (P = N / 40 words):
    dtheta * P = 0 mod 2^32.  Returns (f_c, dtheta, grid_hz)."""
    assert n_bits % 40 == 0
    P = n_bits // 40
    g = math.gcd(P, 1 << 32)
    unit = (1 << 32) // g                              # dtheta must be a multiple of this
    d = round(dtheta_of(fs, fc) / unit) * unit & 0xffffffff
    grid = fs / 40 * unit / (1 << 32)
    # f_c = (integer turns + d / 2^32) fs / 40: keep the requested f_c's whole-turn part
    turns = math.floor(40 * fc / fs)
    f = (turns + d / (1 << 32)) * fs / 40
    if abs(f - fc) > grid:                               # d wrapped to 0 from just below a whole turn
        f = (turns + 1 + d / (1 << 32)) * fs / 40 if f < fc else (turns - 1 + d / (1 << 32)) * fs / 40
    return f, d, grid


def sext(v, bits):
    v = np.asarray(v, dtype=np.int64) & ((1 << bits) - 1)
    return np.where(v >> (bits - 1), v - (1 << bits), v)


def bits_of_words(words):
    """words: a sequence of 40-bit ints (bit 0 first) -> an (n, 40) array of 0/1."""
    w = np.asarray([int(x) for x in words], dtype=np.uint64)
    return ((w[:, None] >> np.arange(40, dtype=np.uint64)[None, :]) & np.uint64(1)).astype(np.int8)


def model(words, j0, P, M, fs, fc, shift=12, ci=None, cq=None, dth=None):
    """The gateware's record (acc_i, acc_q, L, saturated) for the stream `words` (the source after the mux and the
    inversion: words[c] is on the DDC's input in cycle c), with the arming sync at word j0 (the first word of a
    period).  Groups are words j0 + 10 g .. + 9; periods 1 .. M after the first (skipped) are accumulated."""
    if ci is None:
        ci, cq = coefficients(fs, fc)
    if dth is None:
        dth = dtheta_of(fs, fc)
    assert P % CIC_R == 0, "the monitor wants a period of whole decimation groups (N a multiple of 400 bits)"
    L = P // CIC_R
    n_need = j0 + (M + 1) * P + 1
    B = bits_of_words(words[:n_need])
    n = len(B)
    x = 2 * B.astype(np.int64) - 1
    win = np.zeros((n, 80), dtype=np.int64)
    win[1:, :40], win[:, 40:] = x[:-1], x                      # window (x_{c-1}, x_c)
    win[0, :40] = -1                                           # (word -1 = 0 bits)
    Pi, Pq = win @ np.asarray(ci, dtype=np.int64), win @ np.asarray(cq, dtype=np.int64)
    c = np.arange(n)
    rel = np.where(c >= j0, (c - j0) % P, 0)
    phase = (rel.astype(np.uint64) * np.uint64(dth)) & np.uint64(0xffffffff)
    a = (phase >> np.uint64(32 - NCO_BITS)).astype(np.int64)
    ct = np.asarray(cos_table(), dtype=np.int64)
    cs, sn = ct[a], ct[(a - (1 << (NCO_BITS - 2))) % (1 << NCO_BITS)]
    qi = sext((Pi * cs + Pq * sn) >> 13, 18)
    qq = sext((Pq * cs - Pi * sn) >> 13, 18)
    qi[c < j0], qq[c < j0] = 0, 0                              # (history before the sync: in the skipped period)

    def cic(q):
        # registered integrators: s1[t] = sum_{tau < t} u[tau], ... ; u[t] = q of word t - 11.  The decimated
        # sample of group g is s4 at cycle d_g = j0 + 24 + 10 g (it holds the words up to j0 + 10 g + 9).
        T = n + 40
        u = np.zeros(T, dtype=np.int64)
        u[11:11 + n] = q
        s = u
        for _ in range(CIC_N):
            s = np.concatenate([[0], np.cumsum(s)[:-1]]) & 0xffffffff
        G = (M + 2) * L
        d = j0 + 24 + 10 * np.arange(G)
        d = d[d < T]
        v = s[d]
        y = v.copy()
        for _ in range(CIC_N):                                # combs: y_n = v_n - v_{n-1}, four times
            y = (y - np.concatenate([[0], y[:-1]])) & 0xffffffff
        return sext(y, 32)
    yi, yq = cic(qi), cic(qq)
    lim = (1 << (Y_W - 1)) - 1

    def sat(y):
        z = y >> shift
        return np.clip(z, -lim - 1, lim), np.any((z > lim) | (z < -lim - 1))
    zi, s1 = sat(yi)
    zq, s2 = sat(yq)
    g = np.arange(len(zi))
    per, k = g // L, g % L
    use = (per >= 1) & (per <= M)
    acc_i = np.zeros(L, dtype=np.int64)
    acc_q = np.zeros(L, dtype=np.int64)
    np.add.at(acc_i, k[use], zi[use])
    np.add.at(acc_q, k[use], zq[use])
    sat_used = bool(np.any(((zi == lim) | (zi == -lim - 1) | (zq == lim) | (zq == -lim - 1))[use]))
    return acc_i, acc_q, L, sat_used


def lines(acc_i, acc_q, M, fs, n_bits, fc):
    """The record's lines: (f_hz, X) for m = -L/2 .. L/2 - 1, X = DFT / (M L)."""
    a = np.asarray(acc_i, dtype=np.float64) + 1j * np.asarray(acc_q, dtype=np.float64)
    L = len(a)
    X = np.fft.fftshift(np.fft.fft(a)) / (M * L)
    m = np.arange(-(L // 2), L - L // 2)
    return fc + m * fs / n_bits, X, m


def rom_entries(ci, cq):
    """(group, entry, value) for the 640 ROM entries, and the two sums: what the firmware writes."""
    out = []
    for k, c in enumerate((ci, cq)):
        for g in range(GROUPS):
            for e, v in enumerate(group_rom(c, g)):
                out.append((k * GROUPS + g, e, v))
    return out, sum(ci), sum(cq)
