#!/usr/bin/env python3
"""Simulate the in-flight monitor (cores/monitor.py, MonitorCore) in Icarus and check it three ways:

  1. bit for bit: the RTL's averaged record (every acc_i[k], acc_q[k]) equals tools/monlib.py's model, for the
     monitor stream and for the TX reference, after loading all 640 window-ROM entries through the write port;
  2. the function: a pattern of five tones on the line grid (N = 25,600 bits, as CHORD_5g), one bit, goes through a
     modelled filter (a resonator, Q 30, 1.3 MHz off the centre, and a 37-bit delay), noise, and a one-bit quantiser
     (the fifth sampler).  The line-by-line ratio monitor / reference must give the filter back: every strong
     line's amplitude within 0.5 dB and phase within 3 degrees of the model filter's, after one common complex
     factor (the quantiser's gain);
  3. the bookkeeping: `misaligned` stays clear with the right period and is set with a wrong one; `saturated` clear;
     `done` after M periods.
"""
import os, subprocess, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
GW = os.path.normpath(os.path.join(HERE, ".."))
sys.path.insert(0, GW)
sys.path.insert(0, os.path.join(GW, "tools"))
import monlib as ML

OUT = os.path.join(GW, "build", "sim", "monitor")
FS = 5e9
N = 25600                     # bits a period (CHORD_5g's length): P = 640 words, L = 64 samples, lines 195.3 kHz apart
P = N // 40
M = 16
SHIFT = 12
TONES = [-23, -11, 2, 13, 26]  # lines (m: f = f_c + m fs / N), chosen so no third-order product lands on another
F0_OFF, Q, DELAY = 1.3e6, 30.0, 37
SIGMA = 1.5                   # the sampler's input noise, relative to the filtered signal's rms


def build():
    from migen import Module, Signal, Cat
    from migen.fhdl.verilog import convert
    from cores.monitor import MonitorCore
    s_mon, s_tx = Signal(40, name="s_mon"), Signal(40, name="s_tx")
    wrap0 = Signal(name="wrap0")
    z1, z2, z4, w1 = Signal(40, name="z1"), Signal(40, name="z2"), Signal(40, name="z4"), Signal(name="w1")
    core = MonitorCore([s_mon, z1, z2, s_tx, z4], [wrap0, w1], FS, fd=150e6)
    w = Module()
    w.submodules.core = core
    ios = {s_mon, s_tx, wrap0}
    def port(sig, name, src):
        p = Signal(len(sig), name=name)
        w.comb += (sig.eq(p) if src else p.eq(sig))
        ios.add(p)
    ddc, avg = core.ddc, core.avg
    for sig, name in [(core.src, "src"), (core.P, "period"), (core.start, "start"), (core.stop, "stop"),
                      (avg.periods, "periods"), (avg.shift, "shift"), (ddc.dtheta, "dtheta"),
                      (ddc.csum_i, "csum_i"), (ddc.csum_q, "csum_q"), (ddc.rom_we, "rom_we"),
                      (ddc.rom_adr, "rom_adr"), (ddc.rom_dat, "rom_dat"), (avg.rd_adr, "rd_adr")]:
        port(sig, name, True)
    for sig, name in [(avg.rd_i, "rd_i"), (avg.rd_q, "rd_q"), (avg.done, "done"), (avg.running, "running"),
                      (core.misaligned, "misaligned"), (avg.saturated, "saturated"), (avg.seen, "seen")]:
        port(sig, name, False)
    os.makedirs(OUT, exist_ok=True)
    cwd = os.getcwd()
    os.chdir(OUT)                       # migen writes the memories' .init files into the working directory
    try:
        convert(w, ios=ios, name="monwrap").write(os.path.join(OUT, "monwrap.v"))
    finally:
        os.chdir(cwd)


def tb(name, nwords, src, period, dth, csum_i, csum_q, roms, start_cycle, end_cycle):
    rom_lines = "\n".join(f"    rom_adr = {(g << 4) | e}; rom_dat = {v & 0x3ff}; rom_we = 1; @(posedge dp_clk); #1;"
                          for g, e, v in roms)
    f = os.path.join(OUT, f"tb_{name}.v")
    open(f, "w").write(f"""`timescale 1ns/1ps
module tb;
  reg dp_clk = 0, dp_rst = 1; always #4 dp_clk = ~dp_clk;
  reg [39:0] wm [0:{nwords - 1}]; reg [39:0] wt [0:{nwords - 1}]; reg wr [0:{nwords - 1}];
  reg [39:0] s_mon = 0, s_tx = 0; reg wrap0 = 0;
  reg [2:0] src = {src}; reg [15:0] period = {period}; reg start = 0, stop = 0; reg [15:0] periods = {M};
  reg [4:0] shift = {SHIFT}; reg [31:0] dtheta = {dth}; reg [15:0] csum_i = {csum_i & 0xffff}, csum_q = {csum_q & 0xffff};
  reg rom_we = 0; reg [9:0] rom_adr = 0; reg [9:0] rom_dat = 0; reg [9:0] rd_adr = 0;
  wire [35:0] rd_i, rd_q; wire done, running, misaligned, saturated; wire [15:0] seen;
  monwrap dut(.dp_clk(dp_clk), .dp_rst(dp_rst), .s_mon(s_mon), .s_tx(s_tx), .wrap0(wrap0), .src(src),
    .period(period), .start(start), .stop(stop), .periods(periods), .shift(shift), .dtheta(dtheta),
    .csum_i(csum_i), .csum_q(csum_q), .rom_we(rom_we), .rom_adr(rom_adr), .rom_dat(rom_dat), .rd_adr(rd_adr),
    .rd_i(rd_i), .rd_q(rd_q), .done(done), .running(running), .misaligned(misaligned), .saturated(saturated),
    .seen(seen));
  integer c, k, f;
  initial begin
    $readmemh("{name}_mon.hex", wm); $readmemh("{name}_tx.hex", wt); $readmemh("{name}_wrap.hex", wr);
    f = $fopen("{name}_out.txt", "w");
    @(posedge dp_clk); #1 dp_rst = 0;
    fork
      begin
        for (c = 0; c < {nwords}; c = c + 1) begin
          s_mon = wm[c]; s_tx = wt[c]; wrap0 = wr[c];
          start = (c == {start_cycle});
          @(posedge dp_clk); #1;
        end
      end
      begin
{rom_lines}
        rom_we = 0;
      end
    join
    $fwrite(f, "S %0d %0d %0d %0d %0d\\n", done, running, misaligned, saturated, seen);
    for (k = 0; k < {period // 10}; k = k + 1) begin
      rd_adr = k; @(posedge dp_clk); #1; @(posedge dp_clk); #1;
      $fwrite(f, "A %0d %0d %0d\\n", k, $signed(rd_i), $signed(rd_q));
    end
    $fclose(f); $finish;
  end
endmodule
""")
    vvp = os.path.join(OUT, f"tb_{name}.vvp")
    subprocess.check_call(["iverilog", "-g2012", "-o", vvp, f, os.path.join(OUT, "monwrap.v")])
    subprocess.check_call(["vvp", "-n", vvp], cwd=OUT, stdout=subprocess.DEVNULL)
    st, acc = None, []
    for l in open(os.path.join(OUT, f"{name}_out.txt")):
        p = l.split()
        if p[0] == "S":
            st = dict(zip(("done", "running", "misaligned", "saturated", "seen"), map(int, p[1:])))
        else:
            acc.append((int(p[2]), int(p[3])))
    return st, np.array([a for a, _ in acc]), np.array([b for _, b in acc])


def to_words(bits):
    b = np.asarray(bits, dtype=np.uint64).reshape(-1, 40)
    return [int(v) for v in (b << np.arange(40, dtype=np.uint64)[None, :]).sum(axis=1)]


def write_hex(fn, vals, digits):
    open(os.path.join(OUT, fn), "w").write("".join(f"{v:0{digits}x}\n" for v in vals))


def main():
    os.makedirs(OUT, exist_ok=True)
    build()
    fc, dth, grid = ML.snap(FS, N, 200e6)
    ci, cq = ML.coefficients(FS, fc)
    roms, csi, csq = ML.rom_entries(ci, cq)
    rng = np.random.default_rng(11)
    n = np.arange(N)
    x = sum(np.cos(2 * np.pi * (fc + m * FS / N) / FS * n + rng.uniform(0, 2 * np.pi)) for m in TONES)
    tx = (x > 0).astype(np.uint8)                                  # the 1-bit pattern
    # the analog path on the 5 GS/s grid: a resonator and a delay, applied around the period (it is periodic)
    f = np.fft.rfftfreq(N, 1 / FS)
    f0 = fc + F0_OFF
    with np.errstate(divide="ignore", invalid="ignore"):
        H = 1 / (1 + 1j * Q * (f / f0 - f0 / np.where(f == 0, 1, f)))
    H[0] = 0
    H *= np.exp(-2j * np.pi * f * DELAY / FS)
    a = np.fft.irfft(np.fft.rfft(2.0 * tx - 1) * H, N)
    a /= np.sqrt(np.mean(a ** 2))
    j0w = 2 * P                                                    # the input word of the arming wrap (a period start)
    nper = (j0w + (M + 3) * P) // P + 2
    nwords = nper * P
    txs = np.tile(tx, nper)
    mon = (np.tile(a, nper) + SIGMA * rng.standard_normal(nper * N) > 0).astype(np.uint8)   # new noise each period
    w_tx, w_mon = to_words(txs), to_words(mon)
    wraps = [1 if (c % P == 0) else 0 for c in range(nwords)]
    ok = True
    results = {}
    for name, src, words in (("mon", 0, w_mon), ("ref", 3, w_tx)):
        write_hex(f"{name}_mon.hex", w_mon, 10)
        write_hex(f"{name}_tx.hex", w_tx, 10)
        write_hex(f"{name}_wrap.hex", wraps, 1)
        st, ri, rq = tb(name, nwords, src, P, dth, csi, csq, roms, start_cycle=j0w - 100, end_cycle=nwords)
        mi, mq, L, msat = ML.model(words, j0w, P, M, FS, fc, SHIFT, ci, cq, dth)
        exact = len(ri) == L and np.array_equal(ri, mi) and np.array_equal(rq, mq)
        ok &= exact
        print(("PASS" if exact else "FAIL") + f"  bit-exact ({name}): {L} complex accumulators of the RTL equal the "
              f"model's after {M} periods" + ("" if exact else f"; first diff at {np.argmax((ri != mi) | (rq != mq))}"))
        flags = st["done"] == 1 and st["misaligned"] == 0 and st["saturated"] == 0 and st["seen"] == M + 2
        ok &= flags
        print(("PASS" if flags else "FAIL") + f"  status ({name}): done {st['done']}, misaligned {st['misaligned']}, "
              f"saturated {st['saturated']}, periods seen {st['seen']} (M + 2 = {M + 2})")
        results[name] = (ri, rq)
    # the function: the filter back from the line ratio
    fm, Xm, m = ML.lines(*results["mon"], M, FS, N, fc)
    _, Xr, _ = ML.lines(*results["ref"], M, FS, N, fc)
    strong = np.abs(Xr) > 0.25 * np.abs(Xr).max()
    Hest = Xm[strong] / Xr[strong]
    Htrue = np.array([1 / (1 + 1j * Q * (ff / f0 - f0 / ff)) * np.exp(-2j * np.pi * ff * DELAY / FS) for ff in fm[strong]])
    r = Hest / Htrue
    g = np.median(r.real) + 1j * np.median(r.imag)
    r /= g
    db, deg = 20 * np.log10(np.abs(r)), np.degrees(np.angle(r))
    fit = bool(np.all(np.abs(db) < 0.5) and np.all(np.abs(deg) < 3))
    ok &= fit and set(m[strong]) >= set(TONES)
    print(("PASS" if fit else "FAIL") + f"  filter recovered on {strong.sum()} strong lines (the tones {TONES} among "
          f"them: {set(m[strong]) >= set(TONES)}): amplitude within {np.abs(db).max():.2f} dB, phase within "
          f"{np.abs(deg).max():.2f} deg of the model (|H| spans {20 * np.log10(np.abs(Htrue).max() / np.abs(Htrue).min()):.1f} dB, "
          f"its phase {np.degrees(np.ptp(np.unwrap(np.angle(Htrue)))):.0f} deg); f_c {fc / 1e6:.4f} MHz "
          f"(grid {grid / 1e3:.1f} kHz)")
    # bookkeeping: a wrong period must be caught
    write_hex("bad_mon.hex", w_mon, 10)
    write_hex("bad_tx.hex", w_tx, 10)
    write_hex("bad_wrap.hex", wraps, 1)
    st, _, _ = tb("bad", nwords, 0, P - 10, dth, csi, csq, roms[:1], start_cycle=j0w - 100, end_cycle=nwords)
    caught = st["misaligned"] == 1
    ok &= caught
    print(("PASS" if caught else "FAIL") + f"  a period register 10 words short sets `misaligned` ({st['misaligned']})")
    print("tb_monitor: " + ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
