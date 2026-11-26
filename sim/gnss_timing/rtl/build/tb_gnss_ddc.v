`timescale 1ns/1ps
module tb;
    reg clk = 1'b0;
    always #2.6667 clk = ~clk;
    reg rst = 1'b1;
    reg [19:0] mem [0:59999];
    integer t = 0;
    wire [19:0] din = (t < 60000) ? mem[t] : 20'd0;
    initial $readmemh("vec_words.mem", mem);
    always @(posedge clk) if (!rst) t <= t + 1;
    initial begin
        repeat (5) @(posedge clk);
        #1 rst = 1'b0;
        repeat (60200) @(posedge clk);
        $finish;
    end

    wire v0; wire signed [15:0] oi0, oq0; wire [1:0] ci0, cq0;
    gnss_ddc_ch #(.DPHI(32'h66f9335d), .R2(15), .F(2), .NT(41), .NMAC(1),
        .CIC_SHIFT(15), .CIC_W(31),
        .S1I_FILE("L1_s1i.mem"), .S1Q_FILE("L1_s1q.mem"),
        .NCO_FILE("nco.mem"), .FIR_FILE("L1_fir.mem"))
      u0 (.clk(clk), .rst(rst), .din(din), .thr(16'd325), .out_valid(v0),
            .out_i(oi0), .out_q(oq0), .code_i(ci0), .code_q(cq0));
    integer f0;
    initial f0 = $fopen("out_L1.txt", "w");
    always @(posedge clk) if (v0) $fwrite(f0, "%0d %0d %0d %0d\n", oi0, oq0, ci0, cq0);

    wire v1; wire signed [15:0] oi1, oq1; wire [1:0] ci1, cq1;
    gnss_ddc_ch #(.DPHI(32'h536b4c7f), .R2(15), .F(2), .NT(41), .NMAC(1),
        .CIC_SHIFT(15), .CIC_W(31),
        .S1I_FILE("B1I_s1i.mem"), .S1Q_FILE("B1I_s1q.mem"),
        .NCO_FILE("nco.mem"), .FIR_FILE("B1I_fir.mem"))
      u1 (.clk(clk), .rst(rst), .din(din), .thr(16'd301), .out_valid(v1),
            .out_i(oi1), .out_q(oq1), .code_i(ci1), .code_q(cq1));
    integer f1;
    initial f1 = $fopen("out_B1I.txt", "w");
    always @(posedge clk) if (v1) $fwrite(f1, "%0d %0d %0d %0d\n", oi1, oq1, ci1, cq1);

    wire v2; wire signed [15:0] oi2, oq2; wire [1:0] ci2, cq2;
    gnss_ddc_ch #(.DPHI(32'h8b439581), .R2(5), .F(3), .NT(47), .NMAC(2),
        .CIC_SHIFT(9), .CIC_W(31),
        .S1I_FILE("G1_s1i.mem"), .S1Q_FILE("G1_s1q.mem"),
        .NCO_FILE("nco.mem"), .FIR_FILE("G1_fir.mem"))
      u2 (.clk(clk), .rst(rst), .din(din), .thr(16'd307), .out_valid(v2),
            .out_i(oi2), .out_q(oq2), .code_i(ci2), .code_q(cq2));
    integer f2;
    initial f2 = $fopen("out_G1.txt", "w");
    always @(posedge clk) if (v2) $fwrite(f2, "%0d %0d %0d %0d\n", oi2, oq2, ci2, cq2);

endmodule
