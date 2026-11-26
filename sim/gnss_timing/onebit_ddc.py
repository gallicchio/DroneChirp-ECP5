#!/usr/bin/env python3
"""onebit_ddc.py - bit-exact model of the one-bit polyphase DDC for the GTP RX lanes.

The receiver delivers one-bit samples at FS = 3.75 GS/s as 20-bit words at 187.5 MHz
(RXDATA[0] first in time).  Each DDC channel turns that stream into complex baseband
around one GNSS carrier:

  stage 1  distributed-arithmetic window (no multipliers).  For word t it forms
               P(t) = sum_{i=0}^{L-1} x[20(t-L/20+1) + i] * C[i],   x in {-1,+1}
           with fixed complex integer coefficients C[i] = round(A w[i] exp(-j w_c i)):
           the window w (a triangle: two 20-sample boxcars convolved, i.e. a
           2nd-order CIC with R = 20) times the LO, sampled exactly.  Because the
           input is one bit, the LO costs only ROM width: it is a 7-bit LO, not a
           square wave.  In hardware each group of 6 input bits addresses a 64-entry
           ROM (one LUT6 per output bit); 40 bits = 7 groups, per I and Q.
  rotate   P(t) * exp(-j w_c 20 (t-L/20+1)): one complex multiply per word by a
           32-bit phase accumulator and a 2^10-entry cos/sin table (DSP48s).
           Together with stage 1 this is an exact complex mix plus a decimation
           by 20, because the LO phase of every sample is (word phase) + (bit phase).
  CIC      order 4, decimation R2, at 187.5 MHz.
  FIR      CIC-droop-compensating low-pass, decimation F, 16-bit coefficients.
  requant  2, 3, 4 or 8 bits.  The 2-bit code matches GNSS-SDR's
           Two_Bit_Packed_File_Signal_Source: 00 -> +1, 01 -> +3, 10 -> -3, 11 -> -1,
           i.e. value = 2 v + 1 for the 2-bit two's-complement v = floor(y / T).

Everything below is integer arithmetic with numpy int64 (or float64 holding exact
integers below 2^53), so an RTL implementation that follows the same widths,
rounding and decimation phases reproduces it bit for bit.

Output sample m of a channel is aligned to input sample (TX bit) D*m, D = 20 K, so
when the input stream is aligned to the TX pattern (GATEWARE.md section 1) the
baseband lattice is locked to the chirp: with D dividing the 6000-bit period, every
(6000 / D)-th output sample starts a chirp.

    python3 onebit_ddc.py          # self-test: prints each channel's parameters

Part of docs/gnss_timing/GATEWARE.md (DroneChirp-TXR).
"""
import numpy as np
from scipy import signal

FS = 3.75e9            # sample (= TX bit) rate
W = 20                 # bits per RX word
FW = FS / W            # word clock, 187.5 MHz
TWO32 = 1 << 32


def rshift_round(x, s):
    """Arithmetic right shift by s with round-half-up (the RTL adds 2^(s-1) then shifts)."""
    if s <= 0:
        return x << (-s)
    return (x + (1 << (s - 1))) >> s


class Channel:
    """One DDC channel.  K = input words per output sample = R2 * F."""

    def __init__(self, name, f_nom, K, F, pass_hz, cic_order=4, win_words=2,
                 coef_max=63, lut_bits=10, lut_amp=4095, rot_shift=12,
                 fir_taps=None, fir_bits=16, stop_db=60.0):
        assert K % F == 0
        self.name = name
        self.f_nom = f_nom
        self.K = K
        self.F = F
        self.R2 = K // F
        self.D = W * K                      # input samples per output sample
        self.fs_out = FS / self.D
        self.pass_hz = pass_hz
        self.N = cic_order
        self.win_words = win_words
        self.L = W * win_words
        self.coef_max = coef_max
        self.lut_bits = lut_bits
        self.lut_amp = lut_amp
        self.rot_shift = rot_shift
        # exact centre on the NCO's grid: 187.5 MHz / 2^32 = 0.0437 Hz
        self.Nc = int(round(f_nom / FW * TWO32))
        self.f_c = self.Nc * FW / TWO32
        self.dphi = self.Nc % TWO32         # per-word phase increment, 32 bits
        # stage-1 window: boxcar(20) convolved win_words times, padded to L taps
        w = np.ones(W)
        for _ in range(win_words - 1):
            w = np.convolve(w, np.ones(W))
        w = np.concatenate([w, np.zeros(self.L - len(w))]) / w.max()
        self.w = w
        i = np.arange(self.L)
        wc = 2 * np.pi * self.f_c / FS
        self.Cr = np.round(coef_max * w * np.cos(wc * i)).astype(np.int64)
        self.Ci = np.round(-coef_max * w * np.sin(wc * i)).astype(np.int64)
        k = np.arange(1 << lut_bits)
        self.lut_cos = np.round(lut_amp * np.cos(2 * np.pi * k / (1 << lut_bits))).astype(np.int64)
        self.lut_sin = np.round(lut_amp * np.sin(2 * np.pi * k / (1 << lut_bits))).astype(np.int64)
        # CIC gain R2^N, removed (to within a factor < 2) by a shift
        self.cic_shift = int(np.floor(self.N * np.log2(self.R2)))
        self.cic_gain = self.R2 ** self.N / 2.0 ** self.cic_shift
        # FIR: low-pass at the CIC output rate, compensating the CIC droop
        self.fs_cic = FW / self.R2
        self.fir_bits = fir_bits
        self.h = self._design_fir(fir_taps, stop_db)
        # stage-1 DC gain (sum of window) times CIC residual gain times FIR gain = overall
        self.s1_gain = coef_max * w.sum()

    # ---------------------------------------------------------------- design
    def cic_response(self, f):
        """Magnitude of the CIC (at 187.5 MHz input) at baseband frequency f, normalized to 1 at DC."""
        f = np.asarray(f, float)
        x = np.pi * f / FW
        with np.errstate(invalid="ignore", divide="ignore"):
            r = np.where(np.abs(x) < 1e-12, 1.0,
                         np.sin(self.R2 * x) / (self.R2 * np.sin(x)))
        return np.abs(r) ** self.N

    def s1_response(self, f):
        """Stage-1 window response (normalized) at baseband offset f from the LO."""
        f = np.atleast_1d(np.asarray(f, float))
        n = np.arange(self.L)
        H = np.exp(-2j * np.pi * np.outer(f, n) / FS) @ self.w
        return np.abs(H) / self.w.sum()

    def _design_fir(self, ntaps, stop_db):
        fs = self.fs_cic
        fo = self.fs_out
        fp = self.pass_hz
        fstop = fo - fp                      # first frequency that aliases into the passband
        if ntaps is None:
            # Kaiser/Harris estimate, then a margin for the droop compensation
            ntaps = int(np.ceil(stop_db / (22 * (fstop - fp) / fs))) + 8
            ntaps += ntaps % 2 == 0          # odd: linear phase, integer delay
        grid = np.linspace(0, fp, 32)
        # remez with piecewise-constant desired values approximating 1/H_cic in the passband
        edges = []
        des = []
        for a, b in zip(grid[:-1], grid[1:]):
            edges += [a, b]
            des.append(float(1.0 / self.cic_response(0.5 * (a + b))))
        edges += [fstop, fs / 2]
        des.append(0.0)
        wts = [1.0] * (len(des) - 1) + [30.0]
        # remez needs non-touching bands: shrink each passband piece slightly
        e = np.array(edges)
        for k in range(1, 2 * (len(des) - 1) - 1, 2):
            e[k] -= 1e-6 * fs
        h = signal.remez(ntaps, e, des, weight=wts, fs=fs, maxiter=200)
        h = h / h.sum()
        q = np.round(h * (1 << (self.fir_bits - 1))).astype(np.int64)
        return q

    def summary(self):
        return (f"{self.name:6s} f_c={self.f_c/1e6:11.6f} MHz  out {self.fs_out/1e6:7.4f} MS/s "
                f"(D={self.D}, K={self.K}={self.R2}x{self.F})  pass +-{self.pass_hz/1e6:.2f} MHz  "
                f"CIC N={self.N} R={self.R2} shift={self.cic_shift}  FIR {len(self.h)} taps  "
                f"dphi=0x{self.dphi:08x}")

    # ---------------------------------------------------------------- model
    def stage1(self, x):
        """x: +-1 samples (int8), length a multiple of 20.  Returns (Pr, Pi), one per word
        from word win_words-1 on (the first words have no full window)."""
        T = len(x) // W
        xw = x[:T * W].reshape(T, W).astype(np.float64)
        cols = [xw[j:T - self.win_words + 1 + j] for j in range(self.win_words)]
        X = np.hstack(cols)                                    # (T', L)
        Pr = (X @ self.Cr.astype(np.float64)).astype(np.int64)  # exact: |sum| < 2^53
        Pi = (X @ self.Ci.astype(np.float64)).astype(np.int64)
        return Pr, Pi

    def rotate(self, Pr, Pi, t0=0):
        """Multiply by exp(-j phi(t)), phi from the 32-bit accumulator; t0 = index of the
        first window's start word (the accumulator counts words since the lattice origin)."""
        t = np.arange(len(Pr), dtype=np.uint64) + np.uint64(t0)
        ph = (np.uint64(self.dphi) * t) & np.uint64(0xFFFFFFFF)
        k = (ph >> np.uint64(32 - self.lut_bits)).astype(np.int64)
        c = self.lut_cos[k]
        s = self.lut_sin[k]
        Yr = rshift_round(Pr * c + Pi * s, self.rot_shift)
        Yi = rshift_round(Pi * c - Pr * s, self.rot_shift)
        return Yr, Yi

    def cic(self, Yr, Yi):
        out = []
        for y in (Yr, Yi):
            v = y.copy()
            for _ in range(self.N):
                v = np.cumsum(v)
            v = v[self.R2 - 1::self.R2]
            for _ in range(self.N):
                v = np.diff(v, prepend=0)
            out.append(rshift_round(v, self.cic_shift))
        return out

    def fir(self, Zr, Zi):
        out = []
        n = len(self.h)
        for z in (Zr, Zi):
            v = np.convolve(z.astype(np.float64), self.h.astype(np.float64))  # exact integers
            v = v.astype(np.int64)[n - 1:len(z)]                  # fully overlapped outputs
            v = v[self.F - 1::self.F]
            out.append(rshift_round(v, self.fir_bits - 1))
        return out

    def run(self, x, t0=0):
        """Full integer chain.  Returns complex int output (as complex128) and the stages."""
        Pr, Pi = self.stage1(x)
        Yr, Yi = self.rotate(Pr, Pi, t0)
        Zr, Zi = self.cic(Yr, Yi)
        Or, Oi = self.fir(Zr, Zi)
        return Or + 1j * Oi

    # float twin: same filters, real-valued input (no 1-bit quantization), float LO
    def run_float(self, xf, t0=0):
        T = len(xf) // W
        xw = xf[:T * W].reshape(T, W)
        cols = [xw[j:T - self.win_words + 1 + j] for j in range(self.win_words)]
        X = np.hstack(cols)
        i = np.arange(self.L)
        wc = 2 * np.pi * self.f_c / FS
        P = X @ (self.coef_max * self.w * np.exp(-1j * wc * i))
        t = np.arange(len(P)) + t0
        ph = 2 * np.pi * ((self.dphi * t) % TWO32) / TWO32
        Y = P * np.exp(-1j * ph)
        v = Y
        for _ in range(self.N):
            v = np.cumsum(v)
        v = v[self.R2 - 1::self.R2]
        for _ in range(self.N):
            v = np.diff(v, prepend=0)
        v = v / 2.0 ** self.cic_shift
        h = self.h / (1 << (self.fir_bits - 1))
        n = len(h)
        v = np.convolve(v, h)[n - 1:len(v)]
        return v[self.F - 1::self.F]


def requant(y, bits, T):
    """Mid-rise quantizer: v = clip(floor(y/T)), value 2v+1.  Returns (values, codes).
    bits=2 gives GNSS-SDR's Two_Bit_Packed mapping (code = v & 3)."""
    lo, hi = -(1 << (bits - 1)), (1 << (bits - 1)) - 1
    out = []
    for comp in (y.real, y.imag):
        v = np.clip(np.floor(comp / T), lo, hi).astype(np.int64)
        out.append(v)
    vals = (2 * out[0] + 1) + 1j * (2 * out[1] + 1)
    return vals, (out[0] & ((1 << bits) - 1), out[1] & ((1 << bits) - 1))


def pack_two_bit_iq(codes_i, codes_q):
    """Pack 2-bit I/Q codes, four 2-bit items per byte, item order I0 Q0 I1 Q1, first item
    in the least significant bits (GNSS-SDR big_endian_bytes=false; check against a known
    file before relying on it)."""
    items = np.empty(2 * len(codes_i), np.uint8)
    items[0::2] = codes_i
    items[1::2] = codes_q
    pad = (-len(items)) % 4
    items = np.concatenate([items, np.zeros(pad, np.uint8)]).reshape(-1, 4)
    return (items[:, 0] | (items[:, 1] << 2) | (items[:, 2] << 4) | (items[:, 3] << 6)).astype(np.uint8)


# ------------------------------------------------------------------ the channel plan
GNSS = {
    "L1": 1575.42e6, "B1I": 1561.098e6, "G1": 1602.0e6,
    "L2C": 1227.60e6, "G2": 1246.0e6, "L5": 1176.45e6, "E5b": 1207.14e6,
}


def channel_plan(plan="l1group"):
    """Channels per lane (2-bit I/Q).
    'l1group' (FRONTEND.md I6: one antenna's L1 group, 1559-1606 MHz, per lane; the default):
        L1  1575.42 MHz, 6.25 MS/s, +-2.6 MHz: GPS L1 C/A, Galileo E1 B/C, QZSS L1, BDS-3 B1C main lobes
        B1I 1561.098 MHz, 6.25 MS/s, +-2.6 MHz: BeiDou B1I (2.046 Mchip/s main lobe)
        G1  1602.000 MHz, 12.5 MS/s, +-4.9 MHz: GLONASS L1OF, FDMA k = -7..+6 (1598.06-1605.38 MHz)
    'tri' (a rev-B tri-band lane): L1, plus
        L2C 1227.60 MHz, 6.25 MS/s, +-2.6 MHz: GPS L2C (CM+CL, 1.023 Mchip/s combined)
        L5  1176.45 MHz, 12.5 MS/s, +-5.2 MHz: GPS L5, Galileo E5a, QZSS L5, BDS B2a (half the main lobe)"""
    L1 = Channel("L1", GNSS["L1"], K=30, F=2, pass_hz=2.6e6)
    if plan == "tri":
        return [L1, Channel("L2C", GNSS["L2C"], K=30, F=2, pass_hz=2.6e6),
                Channel("L5", GNSS["L5"], K=15, F=3, pass_hz=5.2e6)]
    return [L1, Channel("B1I", GNSS["B1I"], K=30, F=2, pass_hz=2.6e6),
            Channel("G1", 1602.0e6, K=15, F=3, pass_hz=4.9e6)]


def optional_channels():
    return [Channel("L5w", GNSS["L5"], K=10, F=2, pass_hz=7.8e6)]      # 18.75 MS/s, wider L5


if __name__ == "__main__":
    for ch in channel_plan() + channel_plan("tri")[1:] + optional_channels():
        print(ch.summary())
        # alias points of stage 1 and the CIC, and the rejection there
        for k in (1, 2):
            fa = k * FW
            r1 = ch.s1_response([fa - ch.pass_hz, fa + ch.pass_hz]).min()
            print(f"        stage-1 rejection near +-{fa/1e6:.1f} MHz (+-pass): "
                  f"{20*np.log10(r1):6.1f} dB  -> alias sources "
                  f"{(ch.f_c - fa)/1e6:.2f} and {(ch.f_c + fa)/1e6:.2f} MHz")
        fa = ch.fs_cic
        rc = ch.cic_response(fa - ch.pass_hz)
        print(f"        CIC rejection at {(fa - ch.pass_hz)/1e6:.2f} MHz: {20*np.log10(rc):6.1f} dB; "
              f"FIR droop comp at band edge {1/ch.cic_response(ch.pass_hz):.3f}")
