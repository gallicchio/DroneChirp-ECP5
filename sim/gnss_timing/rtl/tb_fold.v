`timescale 1ns/1ps
module tb_fold;
  reg clk=0; always #2.6667 clk=~clk;
  reg rst=1, run=0, clr=0; reg [19:0] din=0; reg [8:0] rd_row=0; reg [4:0] rd_bin=0;
  wire [19:0] q; wire [8:0] rn; wire [39:0] ones;
  gnss_fold #(.PW(7), .CW(20)) u(.clk(clk),.rst(rst),.din(din),.run(run),.clr(clr),.rd_row(rd_row),.rd_bin(rd_bin),.rd_data(q),.row_now(rn),.ones(ones));
  integer w=0, i, k, r, seed=1, errs=0; reg [19:0] pat [0:6];
  initial begin
    for (k=0;k<7;k=k+1) pat[k] = $random(seed);
    // zero the memory: run the clear sweep, then accumulate 7000 words
    repeat(3) @(posedge clk); rst=0; @(posedge clk); clr=1; @(posedge clk); clr=0; repeat(12) @(posedge clk);
    // align: wait until the stream row is 0, then drive word k = pattern row k (bits flipped 20 % at random)
    while (u.w0 != 0) @(posedge clk);
    run=1;
    for (w=0; w<7000; w=w+1) begin
      din = pat[w%7]; for (i=0;i<20;i=i+1) if (($random(seed) & 255) < 51) din[i] = ~din[i];
      @(posedge clk); #0.1;
    end
    run=0; din=0; repeat(5) @(posedge clk);
    for (r=0;r<7;r=r+1) for (k=0;k<20;k=k+1) begin
      rd_row=r; rd_bin=k; repeat(3) @(posedge clk);
      // expected about 800 where the pattern bit is 1, about 200 where 0
      if (pat[r][k] ? (q < 700 || q > 900) : (q < 120 || q > 300)) errs=errs+1;
    end
    $display("fold test: %0d bins out of range of 140; ones counted %0d of %0d bits", errs, ones, 7000*20);
    $finish;
  end
endmodule
