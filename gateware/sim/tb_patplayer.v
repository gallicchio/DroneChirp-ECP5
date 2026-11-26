// Testbench for cores/patplayer.py (Verilog from Migen, build/sim/patplayer.v).  Driven by sim/run_patplayer.py:
//   mem.hex     the RAM image (40-bit words: the pattern's periodic extension)
//   params.hex  k, r, q0, s0, ncycles (to record), nmem (words to load), stop_at, restart_at  (cycle numbers)
// Writes out.txt: one line per dp cycle from the start pulse (cycle 0): "<running> <wrap> <pos> <out hex>".
`timescale 1ns/1ps
module tb;
    reg sys_clk = 0, dp_clk = 0, sys_rst = 1, dp_rst = 1;
    always #8 sys_clk = ~sys_clk;          // 62.5 MHz
    always #4 dp_clk  = ~dp_clk;           // 125 MHz
    reg  [13:0] k = 0, q0 = 0; reg [5:0] r = 0, s0 = 0;     // 14-bit addresses: depth 10240
    reg  start = 0, stop = 0, enable = 1; reg [1:0] source = 0;
    reg  we = 0; reg [13:0] adr = 0; reg [39:0] dat_w = 0;
    wire [39:0] out; wire running, wrap; wire [19:0] pos;
    patplayer dut(.sys_clk(sys_clk), .sys_rst(sys_rst), .dp_clk(dp_clk), .dp_rst(dp_rst),
        .k(k), .r(r), .q0(q0), .s0(s0), .start(start), .stop(stop), .enable(enable), .source(source),
        .prbs_config(2'd0), .fixed(40'd0), .we(we), .adr(adr), .dat_w(dat_w),
        .out(out), .running(running), .wrap(wrap), .pos(pos));
    reg [39:0] mem [0:16383];
    reg [31:0] prm [0:7];
    integer i, f, cyc = -1;
    reg go = 0;
    // start at cycle 0, stop and restart where params.hex says; everything on the falling edge
    always @(negedge dp_clk) if (go) begin
        cyc <= cyc + 1;
        start <= (cyc + 1 == 0) || (cyc + 1 == prm[7]);
        stop  <= (cyc + 1 == prm[6]);
    end
    always @(posedge dp_clk) if (go && cyc >= 0) begin
        #1 $fwrite(f, "%0d %0d %0d %010h\n", running, wrap, pos, out);
        if (cyc == prm[4] - 1) begin $fclose(f); $finish; end
    end
    initial begin
        $readmemh("params.hex", prm);
        $readmemh("mem.hex", mem, 0, prm[5] - 1);
        k = prm[0]; r = prm[1]; q0 = prm[2]; s0 = prm[3];
        repeat (4) @(posedge sys_clk);
        sys_rst = 0; dp_rst = 0;
        for (i = 0; i < prm[5]; i = i + 1) begin
            @(negedge sys_clk); we = 1; adr = i; dat_w = mem[i];
        end
        @(negedge sys_clk); we = 0;
        repeat (3) @(posedge dp_clk);
        f = $fopen("out.txt", "w");
        @(posedge dp_clk); go = 1;
    end
endmodule
