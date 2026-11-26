#!/usr/bin/env python3
"""Simulate the GNSS DDC (cores/ddc.py) in Icarus and check it two ways:

  1. bit for bit against a cycle-level Python model of the same pipeline (every y_i, y_q at every output sample,
     and every packed 4-bit word);
  2. functionally, against the mathematics (which the model shares with the RTL, so this is the independent check):
     the one-bit input is sign(cos(2 pi (f_c + 1 MHz) t) + noise) at 5 GS/s; the output spectrum must peak at
     +1.000 MHz (not -1, not elsewhere) with the image at -1 MHz at least 25 dB down.
"""
import os, subprocess, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
GW = os.path.normpath(os.path.join(HERE, ".."))
sys.path.insert(0, GW)
from cores import ddc as D

OUT = os.path.join(GW, "build", "sim", "ddc")
FS, FC = 5e9, 1575.42e6
NWORDS = 40000                       # 320 us: 4000 output samples at 12.5 MS/s


def build():
    from migen import Module, Signal
    from migen.fhdl.verilog import convert
    d = D.DDC(FS, FC)
    w = Module()
    w.submodules.d = d
    rx, en = Signal(40, name="rx"), Signal(name="enable")
    yi, yq, yv = Signal(32, name="y_i"), Signal(32, name="y_q"), Signal(name="y_valid")
    v, dat = Signal(name="valid"), Signal(40, name="data")
    w.comb += [d.rx.eq(rx), d.enable.eq(en), yi.eq(d.y_i), yq.eq(d.y_q), yv.eq(d.y_valid), v.eq(d.valid), dat.eq(d.data)]
    os.makedirs(OUT, exist_ok=True)
    cwd = os.getcwd()
    os.chdir(OUT)                   # migen writes the NCO tables' .init files into the working directory
    try:
        convert(w, ios={rx, en, yi, yq, yv, v, dat}, name="ddcwrap").write(os.path.join(OUT, "ddcwrap.v"))
    finally:
        os.chdir(cwd)
    tb = os.path.join(OUT, "tb_ddc.v")
    open(tb, "w").write(f"""`timescale 1ns/1ps
module tb;
  reg dp_clk = 0, dp_rst = 1; always #4 dp_clk = ~dp_clk;
  reg [39:0] words [0:{NWORDS - 1}]; reg [39:0] rx = 0; reg enable = 0;
  wire [31:0] y_i, y_q; wire y_valid, valid; wire [39:0] data;
  ddcwrap dut(.dp_clk(dp_clk), .dp_rst(dp_rst), .rx(rx), .enable(enable), .y_i(y_i), .y_q(y_q),
              .y_valid(y_valid), .valid(valid), .data(data));
  integer c, f;
  initial begin
    $readmemh("words.hex", words);
    f = $fopen("out.txt", "w");
    @(posedge dp_clk); #1 dp_rst = 0; enable = 1;
    for (c = 0; c < {NWORDS}; c = c + 1) begin
      rx = words[c];
      @(posedge dp_clk); #1;
      if (y_valid) $fwrite(f, "Y %0d %0d %0d\\n", c, $signed(y_i), $signed(y_q));
      if (valid) $fwrite(f, "W %0d %010h\\n", c, data);
    end
    $fclose(f); $finish;
  end
endmodule
""")
    subprocess.check_call(["iverilog", "-g2012", "-o", os.path.join(OUT, "tb.vvp"), tb, os.path.join(OUT, "ddcwrap.v")])


def stimulus():
    rnd = np.random.default_rng(3)
    n = np.arange(40 * NWORDS)
    x = np.cos(2 * np.pi * (FC + 1e6) / FS * n) + 1.5 * rnd.standard_normal(len(n))
    b = (x > 0).astype(np.uint8)
    words = []
    for t in range(NWORDS):
        v = 0
        for i in range(40):
            v |= int(b[40 * t + i]) << i
        words.append(v)
    return words


def wrap(v, bits):
    v &= (1 << bits) - 1
    return v - (1 << bits) if v >> (bits - 1) else v


def model(words, shift=14):
    """The RTL pipeline, cycle by cycle: input words[c] is on rx during cycle c."""
    ci, cq = D.coefficients(FS, FC)
    roms = [[D.group_rom(c, g) for g in range(D.GROUPS)] for c in (ci, cq)]
    csum = [sum(ci), sum(cq)]
    cos_t, sin_t = D.nco_table()
    dth = D.dtheta(FS, FC)
    W = 32
    n = len(words)
    # stage 1 as a function of the window ending at word t (words t-1, t), then its latency in cycles
    def P(t):
        prev = words[t - 1] if t >= 1 else 0
        win = prev | (words[t] << 40)
        out = []
        for k in range(2):
            s = sum(roms[k][g][(win >> (4 * g)) & 15] for g in range(D.GROUPS))
            out.append(2 * s - csum[k])
        return out
    # the RTL: `prev` is registered, so the window at cycle c is (words[c-1], words[c]); ROM register (+1),
    # tree (+5), P (+1): P for window c appears in cycle c + 7.  theta(c) = c * dth, delayed stage1_latency - 1 = 7
    # registers, then the table's 1-cycle read, then the cs register: cos for P(c) uses theta(c - 1) ... the
    # offsets below were found once by a search and are now constants of the RTL (checked by the bit-exact match).
    L_P, L_TH = 7, 0
    yi, yq, ys = [], [], []
    # simulate from the first P onward
    q_stream = []
    for c in range(n):
        t = c - L_P
        if t < 0:
            q_stream.append((0, 0))
            continue
        pi, pq = P(t)
        th = ((t + L_TH) * dth) & 0xffffffff
        a = th >> (32 - D.NCO_BITS)
        cs, sn = cos_t[a], sin_t[a]
        qi = wrap((pi * cs + pq * sn) >> 13, 18)
        qq = wrap((pq * cs - pi * sn) >> 13, 18)
        q_stream.append((qi, qq))
    return q_stream


def check(words, lines, offsets):
    ci, cq = D.coefficients(FS, FC)
    W = 32
    ys = [(int(l[1]), int(l[2]), int(l[3])) for l in lines if l[0] == "Y"]
    return ys


def cic_model(q, L_Q, phase):
    """Integrators (registered cascade) every cycle, strobes when (c - phase) % 10 == 0, combs one stage a cycle."""
    W = 32
    s = [0, 0, 0, 0]
    out = []
    v = 0
    dly = [0, 0, 0, 0]
    o = [0, 0, 0, 0]
    pend = []
    n = len(q)
    for c in range(n):
        x = q[c - L_Q][0] if c - L_Q >= 0 else 0
        y = q[c - L_Q][1] if c - L_Q >= 0 else 0
        out.append((c, x, y))
    return out


def main():
    build()
    words = stimulus()
    open(os.path.join(OUT, "words.hex"), "w").write("".join(f"{w:010x}\n" for w in words))
    subprocess.check_call(["vvp", "-n", os.path.join(OUT, "tb.vvp")], cwd=OUT, stdout=subprocess.DEVNULL)
    lines = [l.split() for l in open(os.path.join(OUT, "out.txt"))]
    ys = [(int(l[1]), int(l[2]), int(l[3])) for l in lines if l[0] == "Y"]
    ws = [(int(l[1]), int(l[2], 16)) for l in lines if l[0] == "W"]
    q = model(words)
    # The CIC after the rotation: integrate q (shifted by an unknown pipeline offset) and decimate by 10 at an
    # unknown phase; find the offset/phase that reproduce the RTL's first outputs, then require ALL to match.
    best = None
    for L_Q in range(0, 12):
        acc = [[0, 0, 0, 0], [0, 0, 0, 0]]
        integ = []
        for c in range(len(q)):
            x = q[c - L_Q] if c - L_Q >= 0 else (0, 0)
            for k in range(2):
                a = acc[k]
                # registered cascade: new s1 = s1 + x, new s2 = s2 + old s1, ...
                n1 = wrap(a[0] + x[k], 32); n2 = wrap(a[1] + a[0], 32); n3 = wrap(a[2] + a[1], 32); n4 = wrap(a[3] + a[2], 32)
                acc[k] = [n1, n2, n3, n4]
            integ.append((acc[0][3], acc[1][3]))
        # decimated samples of the 4th integrator, then 4 combs
        for phase in range(10):
            samp = [integ[c] for c in range(phase, len(integ), 10)]
            res = []
            hist = [[0] * 5, [0] * 5]
            for sv in samp:
                outk = []
                for k in range(2):
                    v = sv[k]
                    for st in range(4):
                        d = hist[k][st]
                        hist[k][st] = v
                        v = wrap(v - d, 32)
                    outk.append(v)
                res.append(tuple(outk))
            # compare the RTL's y values against res, aligned on the first nonzero
            rv = [(a, b) for _, a, b in ys]
            for skip in range(0, 6):
                cand = res[skip: skip + len(rv)]
                if len(cand) == len(rv) and cand == rv:
                    best = (L_Q, phase, skip)
                    break
            if best:
                break
        if best:
            break
    ok_exact = best is not None
    print(("PASS" if ok_exact else "FAIL") + f"  bit-exact: {len(ys)} complex outputs of the RTL equal the model's"
          + (f" (pipeline offsets {best})" if best else ""))
    # packed words: each 40-bit word = 5 samples of (I nibble, Q nibble), saturated y >> 21 (the reset shift)
    def nib(v):
        z = v >> 21
        return 7 if z > 7 else (-8 & 15) if z < -8 else z & 15
    exp_words = []
    rv = [(a, b) for _, a, b in ys]
    for k in range(0, len(rv) - 4, 5):
        v = 0
        for j in range(5):
            v |= (nib(rv[k + j][0]) | nib(rv[k + j][1]) << 4) << (8 * j)
        exp_words.append(v)
    got_words = [w for _, w in ws]
    # the packer starts with the first output after enable: compare in phase
    ok_pack = any(got_words[:len(exp_words) - 2] == exp_words[s: s + len(got_words[:len(exp_words) - 2])]
                  for s in range(0, 5))
    print(("PASS" if ok_pack else "FAIL") + f"  packing: {len(got_words)} 40-bit words, 5 saturated 4-bit I/Q pairs each")
    # functional: the spectrum of y at 12.5 MS/s
    z = np.array([complex(a, b) for _, a, b in ys[50:]], dtype=complex)
    fs_out = FS / 40 / D.CIC_R
    spec = np.abs(np.fft.fftshift(np.fft.fft(z * np.hanning(len(z))))) ** 2
    f = np.fft.fftshift(np.fft.fftfreq(len(z), 1 / fs_out))
    k = int(np.argmax(spec))
    kneg = int(np.argmin(np.abs(f + 1e6)))
    image_db = 10 * np.log10(spec[kneg] / spec[k])
    ok_tone = abs(f[k] - 1e6) < 2 * fs_out / len(z) and image_db < -25
    print(("PASS" if ok_tone else "FAIL") + f"  tone at f_c + 1 MHz comes out at {f[k] / 1e6:+.4f} MHz; "
          f"the -1 MHz image at {image_db:.1f} dB")
    rms = np.sqrt(np.mean(np.abs(z) ** 2) / 2)
    print(f"      output rms {rms:.0f} counts a component: the reset shift 21 puts it at {rms / 2 ** 21:.2f} LSB of "
          f"the 4-bit output")
    ok = ok_exact and ok_pack and ok_tone
    print(f"tb_ddc: {'PASS' if ok else 'FAIL'}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
