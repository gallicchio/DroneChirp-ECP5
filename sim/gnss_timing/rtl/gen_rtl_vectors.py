#!/usr/bin/env python3
"""gen_rtl_vectors.py - write the DDC's ROM files and a test bench, run Icarus, and check
gnss_ddc_ch.v against onebit_ddc.py bit for bit.

    python3 gen_rtl_vectors.py [--words 60000]      # writes build/, runs iverilog/vvp, compares

The input is the one-bit stream of sim_onebit_gnss.py's tri-band case (noise, three
test tones), so the check exercises realistic values, not only corner cases.
"""
import os
import sys
import argparse
import subprocess
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import onebit_ddc as dd                       # noqa: E402
import sim_onebit_gnss as sg                  # noqa: E402

BUILD = os.path.join(HERE, "build")


def s1_rom(Cvec):
    """7 groups x 64 entries: sum over the group's bits of (+C if bit else -C)."""
    out = []
    for g in range(7):
        idx = list(range(6 * g, min(6 * g + 6, 40)))
        for a in range(64):
            v = 0
            for b, i in enumerate(idx):
                v += Cvec[i] if (a >> b) & 1 else -Cvec[i]
            out.append(v)
    return out


def hexw(v, bits):
    return format(v & ((1 << bits) - 1), "0%dx" % ((bits + 3) // 4))


def write_mems(ch):
    for comp, C in (("i", ch.Cr), ("q", ch.Ci)):
        rom = s1_rom([int(c) for c in C])
        assert max(abs(v) for v in rom) < 2048
        with open(os.path.join(BUILD, f"{ch.name}_s1{comp}.mem"), "w") as f:
            f.write("\n".join(hexw(v, 12) for v in rom) + "\n")
    with open(os.path.join(BUILD, f"{ch.name}_fir.mem"), "w") as f:
        f.write("\n".join(hexw(int(v), 16) for v in ch.h) + "\n")
    assert np.abs(ch.h).max() < 32768


def write_nco(ch):
    with open(os.path.join(BUILD, "nco.mem"), "w") as f:
        for c, s in zip(ch.lut_cos, ch.lut_sin):
            f.write(hexw((int(c) & 0x1FFF) << 13 | (int(s) & 0x1FFF), 26) + "\n")


def instance(ch, k, thr):
    nmac = -(-((len(ch.h) + 1) // 2) // ch.K)
    return f"""
    wire v{k}; wire signed [15:0] oi{k}, oq{k}; wire [1:0] ci{k}, cq{k};
    gnss_ddc_ch #(.DPHI(32'h{ch.dphi:08x}), .R2({ch.R2}), .F({ch.F}), .NT({len(ch.h)}), .NMAC({nmac}),
        .CIC_SHIFT({ch.cic_shift}), .CIC_W(31),
        .S1I_FILE("{ch.name}_s1i.mem"), .S1Q_FILE("{ch.name}_s1q.mem"),
        .NCO_FILE("nco.mem"), .FIR_FILE("{ch.name}_fir.mem"))
      u{k} (.clk(clk), .rst(rst), .din(din), .thr(16'd{thr}), .out_valid(v{k}),
            .out_i(oi{k}), .out_q(oq{k}), .code_i(ci{k}), .code_q(cq{k}));
    integer f{k};
    initial f{k} = $fopen("out_{ch.name}.txt", "w");
    always @(posedge clk) if (v{k}) $fwrite(f{k}, "%0d %0d %0d %0d\\n", oi{k}, oq{k}, ci{k}, cq{k});
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--words", type=int, default=60000)
    args = ap.parse_args()
    os.makedirs(BUILD, exist_ok=True)
    chs = dd.channel_plan()
    rng = np.random.default_rng(7)
    n = dd.W * args.words
    tones = sg.tones_for(chs)
    xa = sg.shaped_noise(n, "L1g", -40, rng)
    xa = sg.add_tones(xa, 0, tones)
    x = np.where(xa >= 0, 1, -1).astype(np.int8)
    bits = (x > 0).astype(np.uint32).reshape(-1, dd.W)
    words = (bits << np.arange(dd.W, dtype=np.uint32)).sum(axis=1)
    with open(os.path.join(BUILD, "vec_words.mem"), "w") as f:
        f.write("\n".join(format(int(w), "05x") for w in words) + "\n")
    expected = {}
    thr = {}
    for ch in chs:
        write_mems(ch)
        y = ch.run(x)
        sig = np.sqrt(0.5 * np.mean(np.abs(y) ** 2))
        thr[ch.name] = int(round(sig))
        _, (ci, cq) = dd.requant(y, 2, thr[ch.name])
        expected[ch.name] = (y.real.astype(int), y.imag.astype(int), ci, cq)
    write_nco(chs[0])
    tb = f"""`timescale 1ns/1ps
module tb;
    reg clk = 1'b0;
    always #2.6667 clk = ~clk;
    reg rst = 1'b1;
    reg [19:0] mem [0:{len(words)-1}];
    integer t = 0;
    wire [19:0] din = (t < {len(words)}) ? mem[t] : 20'd0;
    initial $readmemh("vec_words.mem", mem);
    always @(posedge clk) if (!rst) t <= t + 1;
    initial begin
        repeat (5) @(posedge clk);
        #1 rst = 1'b0;
        repeat ({len(words) + 200}) @(posedge clk);
        $finish;
    end
{''.join(instance(ch, k, thr[ch.name]) for k, ch in enumerate(chs))}
endmodule
"""
    with open(os.path.join(BUILD, "tb_gnss_ddc.v"), "w") as f:
        f.write(tb)
    subprocess.run(["iverilog", "-g2012", "-o", "tb.vvp", "tb_gnss_ddc.v",
                    os.path.join(HERE, "gnss_ddc_ch.v")], cwd=BUILD, check=True)
    subprocess.run(["vvp", "-n", "tb.vvp"], cwd=BUILD, check=True, stdout=subprocess.DEVNULL)
    ok = True
    for ch in chs:
        got = np.loadtxt(os.path.join(BUILD, f"out_{ch.name}.txt"), dtype=np.int64, ndmin=2)
        ei, eq, eci, ecq = expected[ch.name]
        m = min(len(got), len(ei))
        d = (np.abs(got[:m, 0] - ei[:m]).max(), np.abs(got[:m, 1] - eq[:m]).max(),
             int((got[:m, 2] != eci[:m]).sum()), int((got[:m, 3] != ecq[:m]).sum()))
        good = m > 0.95 * len(ei) and max(d) == 0
        ok &= good
        print(f"{ch.name:4s}: model {len(ei)} outputs, RTL {len(got)}; compared {m}: "
              f"max |dI| {d[0]}, max |dQ| {d[1]}, code mismatches {d[2]} / {d[3]}  "
              f"-> {'BIT-EXACT' if good else 'MISMATCH'}")
        if not good and m:
            k = np.nonzero((got[:m, 0] != ei[:m]) | (got[:m, 1] != eq[:m]))[0][:5]
            print("   first mismatches at", k, got[k, :2].tolist(), list(zip(ei[k], eq[k])))
    write_synth_top()
    sys.exit(0 if ok else 1)



def write_synth_top():
    """build/ddc_lane3.v: one lane's three channels with registered ports, for synth_ooc.tcl."""
    chs = dd.channel_plan()
    B = BUILD
    inst = []
    for k, ch in enumerate(chs):
        nmac = -(-((len(ch.h) + 1) // 2) // ch.K)
        inst.append(f"""
    wire v{k}; wire signed [15:0] oi{k}, oq{k}; wire [1:0] ci{k}, cq{k};
    gnss_ddc_ch #(.DPHI(32'h{ch.dphi:08x}), .R2({ch.R2}), .F({ch.F}), .NT({len(ch.h)}), .NMAC({nmac}),
        .CIC_SHIFT({ch.cic_shift}), .CIC_W(31),
        .S1I_FILE("{B}/{ch.name}_s1i.mem"), .S1Q_FILE("{B}/{ch.name}_s1q.mem"),
        .NCO_FILE("{B}/nco.mem"), .FIR_FILE("{B}/{ch.name}_fir.mem"))
      u{k} (.clk(clk), .rst(rst_r), .din(din_r), .thr(thr), .out_valid(v{k}),
            .out_i(oi{k}), .out_q(oq{k}), .code_i(ci{k}), .code_q(cq{k}));
    always @(posedge clk) if (v{k}) begin ro{k} <= {{oi{k}, oq{k}}}; rc{k} <= {{ci{k}, cq{k}}}; end
    always @(posedge clk) rv{k} <= v{k};""")
    top = f"""// ddc_lane3.v - generated by gen_rtl_vectors.py: one lane: the injection fold and the
// three DDC channels of the L1-group plan (L1, B1I, G1)
`default_nettype none
module ddc_lane3 (
    input wire clk, input wire rst, input wire [19:0] din, input wire [15:0] thr,
    input wire fold_run, input wire fold_clr, input wire [8:0] rd_row, input wire [4:0] rd_bin,
    output wire [19:0] fold_data, output wire [39:0] ones,
    output reg [31:0] ro0, ro1, ro2, output reg [3:0] rc0, rc1, rc2, output reg rv0, rv1, rv2);
    reg [19:0] din_r; reg rst_r;
    always @(posedge clk) begin din_r <= din; rst_r <= rst; end
    wire [8:0] row_now;
    gnss_fold #(.PW(300), .CW(20)) uf (.clk(clk), .rst(rst_r), .din(din_r), .run(fold_run), .clr(fold_clr),
        .rd_row(rd_row), .rd_bin(rd_bin), .rd_data(fold_data), .row_now(row_now), .ones(ones));
{''.join(inst)}
endmodule
`default_nettype wire
"""
    with open(os.path.join(BUILD, "ddc_lane3.v"), "w") as f:
        f.write(top)


if __name__ == "__main__":
    main()
