#!/bin/bash
# Every simulation and host test of the gateware, firmware and host tool; prints one line each and a total.
#   ./run_tests.sh          (sources env.sh itself; about 3 minutes)
cd "$(dirname "$0")"
. ./env.sh
fail=0
run() {
    name=$1; shift
    if "$@" > build/test_$name.log 2>&1; then echo "PASS  $name   $(grep -E '^tb_|^Ran|cases pass' build/test_$name.log | tail -1)"
    else echo "FAIL  $name   (build/test_$name.log)"; fail=1; fi
}
mkdir -p build
run patplayer $PYTHON sim/run_patplayer.py
run datapath  $PYTHON sim/run_datapath.py
run startctl  $PYTHON sim/run_startctl.py      # mode 3's registered compare against the old one
run polarity  $PYTHON sim/run_polarity.py      # the board's SerDes pair swaps (rp8), and the 45F SoC's bits
run gearbox   $PYTHON sim/run_gearbox.py
run memgate   $PYTHON sim/run_memgate.py     # the block RAMs on the DCU's clock are shut around every reset (some minutes)
run capture   $PYTHON sim/run_capture.py
run ddc       $PYTHON sim/run_ddc.py
run monitor   $PYTHON sim/run_monitor.py
run clkmon    $PYTHON sim/run_clkmon.py
run wdt       $PYTHON sim/run_wdt.py         # WDT_KICK's kicker: boot grace, lease, stop, free-run
run host      /usr/bin/python3 tools/test_dctx_ecp5.py     # the system Python: numpy, matplotlib
[ $fail = 0 ] && echo "all tests pass" || echo "SOME TESTS FAILED"
exit $fail
