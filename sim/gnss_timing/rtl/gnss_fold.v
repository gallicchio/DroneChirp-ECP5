// gnss_fold.v - the injection fold (FRONTEND.md I7; GATEWARE.md section 1.4): a histogram of the
// received one-bit stream modulo the transmit pattern's period, one counter per pattern bit.
//
// The transmit flip-flop's output is injected about 20 dB under the GNSS noise at the sampler.
// The GNSS noise does not repeat every 1.6 us, the pattern does, so the counts converge to the
// injected waveform as the sampler sees it.  Software reads the 6000 counters once a window
// (default 1 s) and correlates them against the pattern: the lag is the receive-to-transmit
// bit alignment (K - K_tx), the sign the polarity, the shape the sub-bit TDC
// (sim/gnss_timing/injection_tdc.py).  The sum of all counters is the bit balance.
//
// Memory: PW words (pattern words of 20 bits) x 20 counters x CW bits, read-modify-write once
// per RX word (RXUSRCLK).  Word w of the stream adds its 20 bits to row (w mod PW).  The row
// read at cycle t is written back at t+2; the next access to it is PW cycles later.
`default_nettype none
module gnss_fold #(
    parameter integer PW = 300,                 // pattern length in words (6000 bits)
    parameter integer CW = 20                   // counter width: 2^20 > 625,000 samples per bin per second
)(
    input  wire              clk,               // RXUSRCLK
    input  wire              rst,
    input  wire [19:0]       din,               // RX word as received (not yet aligned)
    input  wire              run,               // accumulate while high
    input  wire              clr,               // pulse: zero the next PW rows written (sweep)
    input  wire [8:0]        rd_row,            // readout while run is low
    input  wire [4:0]        rd_bin,
    output reg  [CW-1:0]     rd_data,
    output reg  [8:0]        row_now,           // the row the stream is at (its phase reference)
    output reg  [39:0]       ones               // bit balance: ones counted while running
);
    (* ram_style = "block" *) reg [20*CW-1:0] mem [0:PW-1];
    reg [8:0]  w0, w1, w2;
    reg [19:0] d1, d2;
    reg        v1, v2, c1, c2;
    reg [20*CW-1:0] q1;
    reg [20*CW-1:0] sum2;
    reg [8:0]  clr_left;
    integer b;
    // read port
    always @(posedge clk) begin
        q1 <= mem[run ? w0 : rd_row];
    end
    // stream position and pipeline
    always @(posedge clk) begin
        if (rst) begin
            w0 <= 0; v1 <= 0; v2 <= 0; clr_left <= 0; ones <= 0;
        end else begin
            w0 <= (w0 == PW - 1) ? 9'd0 : w0 + 1'b1;
            row_now <= w0;
            w1 <= w0; d1 <= din; v1 <= run; c1 <= (clr_left != 0);
            if (clr) clr_left <= PW; else if (clr_left != 0) clr_left <= clr_left - 1'b1;
            w2 <= w1; d2 <= d1; v2 <= v1 | c1; c2 <= c1;
            if (run) ones <= ones + $countones(din);
        end
    end
    // add this word's bits to the row's 20 counters
    always @(posedge clk) begin
        for (b = 0; b < 20; b = b + 1)
            sum2[b*CW +: CW] <= (c1 ? {CW{1'b0}} : q1[b*CW +: CW]) + (v1 & d1[b]);
    end
    always @(posedge clk) if (v2) mem[w2] <= sum2;
    // readout (software reads with run low): register the row, then select the bin
    reg [20*CW-1:0] q1r;
    always @(posedge clk) begin
        q1r <= q1;
        rd_data <= q1r[rd_bin*CW +: CW];
    end
endmodule
`default_nettype wire
