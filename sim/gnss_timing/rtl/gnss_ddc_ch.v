// gnss_ddc_ch.v - one channel of the one-bit polyphase DDC (docs/gnss_timing/GATEWARE.md, section 2).
//
// Bit-exact with sim/gnss_timing/onebit_ddc.py (Channel.run): the same coefficients,
// widths, rounding (add 2^(s-1), arithmetic shift) and decimation phases.
// gen_rtl_vectors.py writes the .mem files and checks this RTL against the model.
//
// One RX word per clock (RXUSRCLK, 187.5 MHz), bit 0 first in time, already aligned
// so that the word after rst falls is lattice word 0 (section 1).
//
//   stage 1   window of words t-1 and t (40 one-bit samples) -> 7 groups of <= 6 bits,
//             each a 64-entry ROM of signed partial sums (distributed arithmetic), adder tree
//   rotate    32-bit phase accumulator, 1024-entry cos/sin ROM (13-bit), 4 multipliers
//   CIC       order 4, decimation R2, CIC_W-bit wrapping integrators and combs
//   FIR       NT taps (odd, symmetric), decimation F; NMAC pre-add-multiply-accumulates per
//             component, time-shared (DSP48 pre-adder: z[s-u] + z[s-(NT-1-u)], times h[u])
//   requant   2-bit codes for GNSS-SDR's Two_Bit_Packed source (00 +1, 01 +3, 10 -3, 11 -1)
`default_nettype none
module gnss_ddc_ch #(
    parameter [31:0] DPHI      = 32'h66f9335d,   // per-word phase increment (L1)
    parameter integer R2       = 15,
    parameter integer F        = 2,
    parameter integer NT       = 41,             // FIR taps
    parameter integer NMAC     = 1,              // ceil(((NT+1)/2) / (R2*F)): symmetric taps
    parameter integer CIC_SHIFT = 15,
    parameter integer CIC_W    = 31,
    parameter S1I_FILE  = "L1_s1i.mem",          // 7 x 64 x 12-bit
    parameter S1Q_FILE  = "L1_s1q.mem",
    parameter NCO_FILE  = "nco.mem",             // 1024 x {cos[12:0], sin[12:0]}
    parameter FIR_FILE  = "L1_fir.mem"           // NT x 16-bit
)(
    input  wire              clk,
    input  wire              rst,
    input  wire [19:0]       din,
    input  wire [15:0]       thr,                // 2-bit requantizer threshold T
    output reg               out_valid,
    output reg signed [15:0] out_i,
    output reg signed [15:0] out_q,
    output reg  [1:0]        code_i,
    output reg  [1:0]        code_q
);
    localparam integer K   = R2 * F;
    localparam integer S0  = NT + F - 2;          // z index of the first FIR output
    localparam integer NB  = 64;                  // FIR sample buffer (>= NT)
    localparam integer NU  = (NT + 1) / 2;            // unique taps (odd, symmetric FIR)
    localparam integer NIS = (NU + NMAC - 1) / NMAC;  // issue cycles per output

    // ------------------------------------------------------------ stage 1
    (* rom_style = "distributed" *) reg signed [11:0] s1i [0:7*64-1];
    (* rom_style = "distributed" *) reg signed [11:0] s1q [0:7*64-1];
    initial begin
        $readmemh(S1I_FILE, s1i);
        $readmemh(S1Q_FILE, s1q);
    end

    reg  [19:0] prev;
    reg         have_prev;
    wire [39:0] win = {din, prev};
    reg  [31:0] acc;                              // phase of the window that starts at word t-1

    reg  signed [11:0] gi [0:6];
    reg  signed [11:0] gq [0:6];
    reg  [31:0] ph1;
    reg         v1;
    integer g;
    always @(posedge clk) begin
        if (rst) begin
            prev <= 20'd0; have_prev <= 1'b0; acc <= 32'd0; v1 <= 1'b0;
        end else begin
            prev <= din;
            have_prev <= 1'b1;
            v1 <= have_prev;
            if (have_prev) begin
                for (g = 0; g < 6; g = g + 1) begin
                    gi[g] <= s1i[g*64 + win[6*g +: 6]];
                    gq[g] <= s1q[g*64 + win[6*g +: 6]];
                end
                gi[6] <= s1i[6*64 + {2'b00, win[36 +: 4]}];
                gq[6] <= s1q[6*64 + {2'b00, win[36 +: 4]}];
                ph1 <= acc;
                acc <= acc + DPHI;
            end
        end
    end

    // adder tree: 7 -> 4 -> 2 -> 1
    reg signed [12:0] ai [0:3], aq [0:3];
    reg signed [13:0] bi [0:1], bq [0:1];
    reg signed [14:0] pi_, pq_;
    reg [31:0] ph2, ph3, ph4;
    reg v2, v3, v4;
    always @(posedge clk) begin
        v2 <= v1 & ~rst; v3 <= v2 & ~rst; v4 <= v3 & ~rst;
        ai[0] <= gi[0] + gi[1]; ai[1] <= gi[2] + gi[3]; ai[2] <= gi[4] + gi[5]; ai[3] <= gi[6];
        aq[0] <= gq[0] + gq[1]; aq[1] <= gq[2] + gq[3]; aq[2] <= gq[4] + gq[5]; aq[3] <= gq[6];
        bi[0] <= ai[0] + ai[1]; bi[1] <= ai[2] + ai[3];
        bq[0] <= aq[0] + aq[1]; bq[1] <= aq[2] + aq[3];
        pi_ <= bi[0] + bi[1];
        pq_ <= bq[0] + bq[1];
        ph2 <= ph1; ph3 <= ph2; ph4 <= ph3;
    end

    // ------------------------------------------------------------ rotation
    reg [25:0] nco [0:1023];
    initial $readmemh(NCO_FILE, nco);
    // align P with its phase: P leaves the tree with v4, its phase is ph4
    reg [25:0] cs5;
    reg signed [14:0] pi5, pq5;
    reg v5;
    always @(posedge clk) begin
        v5  <= v4 & ~rst;
        cs5 <= nco[ph4[31:22]];
        pi5 <= pi_; pq5 <= pq_;
    end
    wire signed [12:0] c5 = cs5[25:13];
    wire signed [12:0] s5 = cs5[12:0];
    // four products (DSP48: A/B registered, M registered), then sums
    reg signed [27:0] m_rc, m_is, m_ic, m_rs;
    reg signed [14:0] pi6, pq6;
    reg signed [12:0] c6, s6;
    reg v6, v7;
    always @(posedge clk) begin
        v6 <= v5 & ~rst; v7 <= v6 & ~rst;
        pi6 <= pi5; pq6 <= pq5; c6 <= c5; s6 <= s5;
        m_rc <= pi6 * c6; m_is <= pq6 * s6;
        m_ic <= pq6 * c6; m_rs <= pi6 * s6;
    end
    reg signed [28:0] yr8, yi8;
    reg v8;
    always @(posedge clk) begin
        v8  <= v7 & ~rst;
        yr8 <= m_rc + m_is + 29'sd2048;            // round, then >>> 12
        yi8 <= m_ic - m_rs + 29'sd2048;
    end
    wire signed [16:0] yr = yr8 >>> 12;
    wire signed [16:0] yi = yi8 >>> 12;

    // ------------------------------------------------------------ CIC (order 4)
    // Pipelined integrators: after the clock that takes y[n], i0 = I0[n], i1 = I1[n-1],
    // i2 = I2[n-2], i3 = I3[n-3] (Ik = k+1-fold running sums, as numpy's cumsum).  So the
    // model's decimation point I3[jR2 + R2-1] is in i3 after sample n = jR2 + R2 + 2:
    // the comb takes it when n mod R2 == 2 (and n >= R2 + 2).
    reg signed [CIC_W-1:0] i0r, i1r, i2r, i3r, i0i, i1i, i2i, i3i;
    reg [7:0]  dcnt;                 // n mod R2 for the sample entering now
    reg [15:0] ncnt;                 // samples taken, saturating
    reg signed [CIC_W-1:0] d0r, d1r, d2r, d3r, d0i, d1i, d2i, d3i;
    reg signed [CIC_W-1:0] c0r, c1r, c2r, c0i, c1i, c2i;
    reg signed [CIC_W-1:0] cor, coi;
    reg vdec, vc1, vc2, vc3, vc4;
    always @(posedge clk) begin
        if (rst) begin
            i0r <= 0; i1r <= 0; i2r <= 0; i3r <= 0; i0i <= 0; i1i <= 0; i2i <= 0; i3i <= 0;
            d0r <= 0; d1r <= 0; d2r <= 0; d3r <= 0; d0i <= 0; d1i <= 0; d2i <= 0; d3i <= 0;
            dcnt <= 0; ncnt <= 0; vdec <= 0; vc1 <= 0; vc2 <= 0; vc3 <= 0; vc4 <= 0;
        end else begin
            vdec <= 1'b0;
            if (v8) begin
                i0r <= i0r + yr;  i1r <= i1r + i0r;  i2r <= i2r + i1r;  i3r <= i3r + i2r;
                i0i <= i0i + yi;  i1i <= i1i + i0i;  i2i <= i2i + i1i;  i3i <= i3i + i2i;
                dcnt <= (dcnt == R2 - 1) ? 8'd0 : dcnt + 1'b1;
                if (ncnt != 16'hFFFF) ncnt <= ncnt + 1'b1;
                if (dcnt == 2 && ncnt >= R2 + 2) vdec <= 1'b1;
            end
            // combs at the decimated rate, one stage per clock
            vc1 <= vdec; vc2 <= vc1; vc3 <= vc2; vc4 <= vc3;
            if (vdec) begin c0r <= i3r - d0r; d0r <= i3r; c0i <= i3i - d0i; d0i <= i3i; end
            if (vc1)  begin c1r <= c0r - d1r; d1r <= c0r; c1i <= c0i - d1i; d1i <= c0i; end
            if (vc2)  begin c2r <= c1r - d2r; d2r <= c1r; c2i <= c1i - d2i; d2i <= c1i; end
            if (vc3)  begin cor <= c2r - d3r; d3r <= c2r; coi <= c2i - d3i; d3i <= c2i; end
        end
    end
    wire signed [CIC_W-1:0] zr_full = (cor + (1 <<< (CIC_SHIFT - 1))) >>> CIC_SHIFT;
    wire signed [CIC_W-1:0] zi_full = (coi + (1 <<< (CIC_SHIFT - 1))) >>> CIC_SHIFT;
    wire signed [15:0] zr = zr_full[15:0];
    wire signed [15:0] zi = zi_full[15:0];

    // ------------------------------------------------------------ FIR
    (* ram_style = "distributed" *) reg signed [15:0] zbr [0:NB-1];
    (* ram_style = "distributed" *) reg signed [15:0] zbi [0:NB-1];
    (* rom_style = "distributed" *) reg signed [15:0] hc  [0:NT-1];
    initial $readmemh(FIR_FILE, hc);
    reg [5:0]  wp;
    reg [15:0] zcnt;
    reg [7:0]  phs;                 // z samples since the last output (mod F)
    reg        busy;
    reg [7:0]  is;                  // issue step
    reg [5:0]  base;                // write position of the newest sample of this output
    always @(posedge clk) begin
        if (rst) begin
            wp <= 0; zcnt <= 0; busy <= 0; is <= 0; phs <= 0;
        end else begin
            if (busy) begin
                if (is == NIS - 1) busy <= 1'b0;
                is <= is + 1'b1;
            end
            // a new output's trigger wins over the end of the previous one (NIS may equal K)
            if (vc4) begin
                zbr[wp] <= zr; zbi[wp] <= zi;
                wp <= wp + 1'b1;
                if (zcnt != 16'hFFFF) zcnt <= zcnt + 1'b1;
                if (zcnt == S0 || (zcnt > S0 && phs == F - 1)) begin
                    busy <= 1'b1; is <= 0; base <= wp; phs <= 0;
                end else if (zcnt > S0) phs <= phs + 1'b1;
            end
        end
    end
    // NMAC lanes; lane m does unique taps u = m + NMAC*is: (z[s-u] + z[s-(NT-1-u)]) * h[u]
    reg  signed [15:0] xr_a [0:NMAC-1], xi_a [0:NMAC-1], yr_a [0:NMAC-1], yi_a [0:NMAC-1];
    reg  signed [15:0] h_a  [0:NMAC-1];
    reg  signed [16:0] sr_p [0:NMAC-1], si_p [0:NMAC-1];
    reg  signed [15:0] h_p  [0:NMAC-1];
    reg  signed [32:0] pr_m [0:NMAC-1], pim [0:NMAC-1];
    reg  signed [39:0] accr [0:NMAC-1], acci [0:NMAC-1];
    reg first_a, last_a, first_p, last_pp, first_m, last_m, last_p;
    integer m;
    always @(posedge clk) begin
        first_a <= busy && is == 0;
        last_a  <= busy && is == NIS - 1;
        for (m = 0; m < NMAC; m = m + 1) begin
            // first operand z[s-u]; second z[s-(NT-1-u)], zero for the middle tap and padding
            xr_a[m] <= ((m + NMAC * is) < NU) ? zbr[(base - (m + NMAC * is)) & (NB - 1)] : 16'sd0;
            xi_a[m] <= ((m + NMAC * is) < NU) ? zbi[(base - (m + NMAC * is)) & (NB - 1)] : 16'sd0;
            yr_a[m] <= ((m + NMAC * is) < NU - 1) ? zbr[(base - (NT - 1 - (m + NMAC * is))) & (NB - 1)] : 16'sd0;
            yi_a[m] <= ((m + NMAC * is) < NU - 1) ? zbi[(base - (NT - 1 - (m + NMAC * is))) & (NB - 1)] : 16'sd0;
            h_a[m]  <= ((m + NMAC * is) < NU) ? hc[m + NMAC * is] : 16'sd0;
        end
        // pre-add (DSP48 AD register), multiply (M), accumulate (P)
        first_p <= first_a; last_pp <= last_a;
        for (m = 0; m < NMAC; m = m + 1) begin
            sr_p[m] <= xr_a[m] + yr_a[m];
            si_p[m] <= xi_a[m] + yi_a[m];
            h_p[m]  <= h_a[m];
        end
        first_m <= first_p; last_m <= last_pp;
        for (m = 0; m < NMAC; m = m + 1) begin
            pr_m[m] <= sr_p[m] * h_p[m];
            pim[m]  <= si_p[m] * h_p[m];
        end
        last_p <= last_m;
        for (m = 0; m < NMAC; m = m + 1) begin
            // (first ? 0 : P) + M: one DSP48 (M register, P accumulator, Z-mux load)
            accr[m] <= (first_m ? 40'sd0 : accr[m]) + pr_m[m];
            acci[m] <= (first_m ? 40'sd0 : acci[m]) + pim[m];
        end
    end
    // sum the lanes (two registered levels), round, >>> 15, then requantize (registered)
    localparam integer NP = (NMAC + 1) / 2;
    (* use_dsp = "no" *) reg signed [39:0] p1r [0:NP-1], p1i [0:NP-1];
    (* use_dsp = "no" *) reg signed [39:0] sr, si;
    reg signed [15:0] yo_i, yo_q;
    reg vp1, vs, vo;
    integer q;
    always @(posedge clk) begin
        vp1 <= last_p & ~rst;
        for (q = 0; q < NP; q = q + 1) begin
            p1r[q] <= (2*q + 1 < NMAC) ? accr[2*q] + accr[2*q + 1] : accr[2*q];
            p1i[q] <= (2*q + 1 < NMAC) ? acci[2*q] + acci[2*q + 1] : acci[2*q];
        end
        vs <= vp1;
        if (vp1) begin
            sr <= (NP > 1) ? p1r[0] + p1r[NP-1] + 40'sd16384 : p1r[0] + 40'sd16384;
            si <= (NP > 1) ? p1i[0] + p1i[NP-1] + 40'sd16384 : p1i[0] + 40'sd16384;
        end
        vo <= vs;
        if (vs) begin
            yo_i <= sr >>> 15;
            yo_q <= si >>> 15;
        end
        out_valid <= vo;
        if (vo) begin
            out_i <= yo_i;
            out_q <= yo_q;
            code_i <= yo_i >= $signed({1'b0, thr}) ? 2'b01 : yo_i >= 0 ? 2'b00 :
                      yo_i >= -$signed({1'b0, thr}) ? 2'b11 : 2'b10;
            code_q <= yo_q >= $signed({1'b0, thr}) ? 2'b01 : yo_q >= 0 ? 2'b00 :
                      yo_q >= -$signed({1'b0, thr}) ? 2'b11 : 2'b10;
        end
    end
endmodule
`default_nettype wire
