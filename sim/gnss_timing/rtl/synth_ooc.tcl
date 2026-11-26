# synth_ooc.tcl - out-of-context synthesis, placement and routing of one lane's receiver
# (build/ddc_lane3.v: the injection fold and three gnss_ddc_ch instances) on the Brain-1's XC7Z012S-1, RXUSRCLK 187.5 MHz.
#   python3 gen_rtl_vectors.py                 # writes build/ (ROMs, wrapper) and checks bit-exactness
#   cd <scratch dir>; RTL=<this dir> vivado -mode batch -nojournal -source $RTL/synth_ooc.tcl
set rtl $::env(RTL)
read_verilog -sv [list $rtl/gnss_ddc_ch.v $rtl/gnss_fold.v $rtl/build/ddc_lane3.v]
synth_design -top ddc_lane3 -part xc7z012sclg485-1 -mode out_of_context
create_clock -name rxusrclk -period 5.333 [get_ports clk]
opt_design
place_design
route_design
report_utilization -file util_impl.rpt
report_utilization -hierarchical -file util_hier.rpt
report_timing_summary -file timing.rpt
report_timing -max_paths 10 -nworst 1 -file paths.rpt
set f [open dsps.txt w]
foreach c [get_cells -hier -filter {REF_NAME==DSP48E1}] { puts $f $c }
close $f
