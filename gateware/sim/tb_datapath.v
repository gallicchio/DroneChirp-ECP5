// Testbench for cores/datapath.py (both lanes, the timebase, the lag checkers), Verilog from Migen
// (build/sim/datapath/dpwrap.v, written by sim/run_datapath.py).  It runs a script of events and logs, for Python to
// check (sim/run_datapath.py):
//   mem0.hex, mem1.hex   the two lanes' RAM images        params.hex  see below
//   log.txt              one line per dp cycle: count start l0run l0pos l1run l1pos l0tx l1tx
//   events.txt           PPS edges and the phase-register records, lag checker results
`timescale 1ns/1ps
module tb;
    reg sys_clk = 0, dp_clk = 0, sys_rst = 1, dp_rst = 1;
    always #8 sys_clk = ~sys_clk;
    always #4 dp_clk  = ~dp_clk;
    // params.hex: k0 r0 q00 s00 k1 r1 q01 s01 nmem0 nmem1 delay0 delay1 pps_cycle pps_quarter period ncycles
    reg [31:0] prm [0:15];
    reg [39:0] mem0 [0:10239], mem1 [0:10239];
    reg [3:0] samp0 = 0, samp1 = 0;
    reg enable = 1, arm = 0, cancel = 0; reg [1:0] mode = 1; reg [47:0] target = 0;
    reg [31:0] holdoff = 1000; reg [1:0] falling = 0; reg [1:0] pclear = 0;
    reg [13:0] k0, k1, q00, q01; reg [5:0] r0, r1, s00, s01;
    reg we0 = 0, we1 = 0; reg [13:0] adr = 0; reg [39:0] dat_w = 0;
    reg [1:0] lag_restart = 0, lag_clear = 0; reg [1:0] rxpol = 0;
    wire [39:0] tx0, tx1; reg [39:0] rx0, rx1;
    wire run0, run1, start; wire [19:0] pos0, pos1; wire [47:0] count, start_count;
    wire edge0, edge1; wire [47:0] ec0, ec1, det0, det1; wire [1:0] eq0, eq1; wire [39:0] iv0, iv1;
    wire [31:0] ne0, ne1; wire [20:0] pp00, pp01, pp10, pp11;
    wire [1:0] ls0, ls1; wire [15:0] lag0, lag1; wire li0, li1; wire [47:0] lb0, lb1, le0, le1;
    dpwrap dut(.sys_clk(sys_clk), .sys_rst(sys_rst), .dp_clk(dp_clk), .dp_rst(dp_rst),
        .samp0(samp0), .samp1(samp1), .enable(enable), .arm(arm), .cancel(cancel), .mode(mode), .target(target),
        .holdoff(holdoff), .falling(falling), .pclear(pclear),
        .k0(k0), .r0(r0), .q00(q00), .s00(s00), .k1(k1), .r1(r1), .q01(q01), .s01(s01),
        .we0(we0), .we1(we1), .adr(adr), .dat_w(dat_w), .lag_restart(lag_restart), .lag_clear(lag_clear),
        .rxpol(rxpol), .rx0(rx0), .rx1(rx1),
        .tx0(tx0), .tx1(tx1), .run0(run0), .run1(run1), .pos0(pos0), .pos1(pos1), .start(start),
        .count(count), .start_count(start_count),
        .edge0(edge0), .edge1(edge1), .ec0(ec0), .ec1(ec1), .eq0(eq0), .eq1(eq1), .iv0(iv0), .iv1(iv1),
        .ne0(ne0), .ne1(ne1), .det0(det0), .det1(det1), .pp00(pp00), .pp01(pp01), .pp10(pp10), .pp11(pp11),
        .ls0(ls0), .ls1(ls1), .lag0(lag0), .lag1(lag1), .li0(li0), .li1(li1), .lb0(lb0), .lb1(lb1),
        .le0(le0), .le1(le1));

    // Loopback: rx = tx delayed by `delay` bits (a bit-level delay line over the last NW words), optional flips.
    localparam NW = 40;
    reg [40*NW-1:0] h0 = 0, h1 = 0;
    reg [31:0] d0, d1;
    reg [39:0] flip0 = 0, flip1 = 0;
    always @(posedge dp_clk) begin
        h0 <= {tx0, h0[40*NW-1:40]};
        h1 <= {tx1, h1[40*NW-1:40]};
    end
    always @(*) begin
        rx0 = h0[40*(NW-1) - d0 +: 40] ^ flip0;
        rx1 = h1[40*(NW-1) - d1 +: 40] ^ flip1;
    end

    integer i, f, fe, cyc = 0;
    reg [31:0] next_pps0, next_pps1;
    reg [31:0] pps_left0 = 0, pps_left1 = 0;
    reg [31:0] glitch_at;
    // PPS stimulus: an edge on input 0 at cycle next_pps0 in quarter prm[13], then every prm[14] cycles, the line
    // high for 2000 cycles; input 1 (F9P) the same, 1234 cycles and one quarter later.  A 2-cycle glitch on input 0
    // at glitch_at (must be ignored).
    always @(negedge dp_clk) begin
        cyc <= cyc + 1;
        if (cyc == next_pps0) begin samp0 <= 4'b1111 << prm[13]; pps_left0 <= 2000; next_pps0 <= next_pps0 + prm[14]; end
        else if (pps_left0 > 1) begin samp0 <= 4'b1111; pps_left0 <= pps_left0 - 1; end
        else if (cyc == glitch_at) begin samp0 <= 4'b0011; end
        else if (cyc == glitch_at + 1) begin samp0 <= 4'b1111; end
        else begin samp0 <= 0; pps_left0 <= 0; end
        if (cyc == next_pps1) begin samp1 <= 4'b1111 << ((prm[13] + 1) & 3); pps_left1 <= 2000; next_pps1 <= next_pps1 + prm[14]; end
        else if (pps_left1 > 1) begin samp1 <= 4'b1111; pps_left1 <= pps_left1 - 1; end
        else begin samp1 <= 0; pps_left1 <= 0; end
    end
    always @(posedge dp_clk) begin
        #1;
        if (cyc > 0 && cyc < prm[15])
            $fwrite(f, "%0d %0d %0d %0d %0d %0d %010h %010h %0d %0d %0d %0d\n", count, start, run0, pos0, run1, pos1, tx0, tx1, ls0, lag0, ls1, lag1);
        if (edge0) $fwrite(fe, "EDGE 0 %0d ec=%0d q=%0d iv=%0d n=%0d\n", cyc, ec0, eq0, iv0, ne0);
        if (edge1) $fwrite(fe, "EDGE 1 %0d ec=%0d q=%0d iv=%0d n=%0d\n", cyc, ec1, eq1, iv1, ne1);
    end
    // the phase registers, one cycle after each edge
    reg e0d = 0, e1d = 0;
    always @(posedge dp_clk) begin
        e0d <= edge0; e1d <= edge1;
        #2;
        if (e0d) $fwrite(fe, "REC 0 det=%0d p0=%0d r0=%0d p1=%0d r1=%0d\n", det0, pp00[19:0], pp00[20], pp01[19:0], pp01[20]);
        if (e1d) $fwrite(fe, "REC 1 det=%0d p0=%0d r0=%0d p1=%0d r1=%0d\n", det1, pp10[19:0], pp10[20], pp11[19:0], pp11[20]);
    end
    task dp_pulse_arm; begin @(negedge dp_clk); arm = 1; @(negedge dp_clk); arm = 0; end endtask

    initial begin
        $readmemh("params.hex", prm);
        $readmemh("mem0.hex", mem0, 0, prm[8] - 1);
        $readmemh("mem1.hex", mem1, 0, prm[9] - 1);
        k0 = prm[0]; r0 = prm[1]; q00 = prm[2]; s00 = prm[3];
        k1 = prm[4]; r1 = prm[5]; q01 = prm[6]; s01 = prm[7];
        d0 = prm[10]; d1 = prm[11];
        next_pps0 = prm[12]; next_pps1 = prm[12] + 1234; glitch_at = prm[12] - 3000;
        f = $fopen("log.txt", "w"); fe = $fopen("events.txt", "w");
        repeat (4) @(posedge sys_clk);
        sys_rst = 0; dp_rst = 0;
        for (i = 0; i < prm[8]; i = i + 1) begin @(negedge sys_clk); we0 = 1; adr = i; dat_w = mem0[i]; end
        @(negedge sys_clk); we0 = 0;
        for (i = 0; i < prm[9]; i = i + 1) begin @(negedge sys_clk); we1 = 1; adr = i; dat_w = mem1[i]; end
        @(negedge sys_clk); we1 = 0;
        // arm a start on the GPSDO PPS (mode 1)
        mode = 1; dp_pulse_arm;
        $fwrite(fe, "ARMED %0d\n", cyc);
        // wait for the start and a few seconds of PPS, then check the lag checkers
        wait (cyc == prm[12] + 2 * prm[14] + 500);
        $fwrite(fe, "LAG %0d s0=%0d lag0=%0d inv0=%0d b0=%0d e0=%0d s1=%0d lag1=%0d inv1=%0d b1=%0d e1=%0d\n",
                cyc, ls0, lag0, li0, lb0, le0, ls1, lag1, li1, lb1, le1);
        // 5 single-bit errors on lane 0, then count again
        @(negedge dp_clk); lag_clear = 2'b11; @(negedge dp_clk); lag_clear = 0;
        repeat (1000) @(negedge dp_clk);
        for (i = 0; i < 5; i = i + 1) begin flip0 = 40'h1 << (i * 7); @(negedge dp_clk); flip0 = 0; repeat (50) @(negedge dp_clk); end
        repeat (1000) @(negedge dp_clk);
        $fwrite(fe, "ERR %0d s0=%0d b0=%0d e0=%0d s1=%0d b1=%0d e1=%0d\n", cyc, ls0, lb0, le0, ls1, lb1, le1);
        // invert lane 1's loop: it must lose lock and re-lock inverted
        flip1 = 40'hFFFFFFFFFF;
        @(negedge dp_clk); lag_restart = 2'b10; @(negedge dp_clk); lag_restart = 0;
        repeat (prm[14] / 2) @(negedge dp_clk);
        @(negedge dp_clk); lag_clear = 2'b11; @(negedge dp_clk); lag_clear = 0;
        repeat (3000) @(negedge dp_clk);
        $fwrite(fe, "INV %0d s1=%0d lag1=%0d inv1=%0d b1=%0d e1=%0d\n", cyc, ls1, lag1, li1, lb1, le1);
        // a start in mode 3 (count == target)
        mode = 3; target = count + 5000; dp_pulse_arm;
        $fwrite(fe, "TARGET %0d %0d\n", cyc, target);
        repeat (6000) @(negedge dp_clk);
        $fwrite(fe, "STARTCOUNT %0d %0d\n", cyc, start_count);
        $fclose(f); $fclose(fe);
        $finish;
    end
endmodule
