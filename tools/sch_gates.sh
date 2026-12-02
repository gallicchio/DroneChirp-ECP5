#!/bin/bash
# sch_gates.sh [--parity] -- regenerate the schematic and run the gates a redraw must pass (docs/SCHEMATIC_STYLE.md):
#   the generator's own checks (accidental touches, net merges, overlaps, wires through symbols or text),
#   ERC 0 (tools/sch_check.py),
#   the netlist identical to the committed one (tools/netlist_same.py; BASE_NET=file compares with another),
#   pin_audit PASS, net_check all paths ok,
#   and with --parity KiCad's schematic parity on hardware/'s board, staged in build/sch_parity/ so that nothing in
#   hardware/ is written (the pod's tools/podfix/parity.sh where there is one).
# Works in either DroneChirp repo: the board's name comes from gen/board_info.py.
M=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd); cd $M
N=$(python3 -c "import sys; sys.path.insert(0, 'gen'); import board_info as BI; print(BI.NAME)")
mkdir -p build
python3 gen/schematic.py | grep -v '^  note moved' | tail -${GEN_TAIL:-16} || true
python3 tools/sch_check.py | tail -4
python3 tools/netlist_same.py ${BASE_NET:-} | tail -12
python3 tools/pin_audit.py tools/pin_audit_config.py > build/pin_audit_sch.out 2>&1; tail -1 build/pin_audit_sch.out
python3 tools/net_check.py | tail -1
if [ "$1" = "--parity" ]; then
  if [ -f tools/podfix/parity.sh ]; then
    bash tools/podfix/parity.sh hardware/$N.kicad_pcb sch | tail -4
  else
    P=build/sch_parity; rm -rf $P; mkdir -p $P
    for f in hardware/*.kicad_sch hardware/sym-lib-table hardware/fp-lib-table hardware/lib; do ln -s $M/$f $P/; done
    cp hardware/$N.kicad_pro hardware/$N.kicad_dru hardware/$N.kicad_pcb $P/
    python3 tools/pcb_check.py --board $P/$N.kicad_pcb 2>&1 | tail -4
  fi
fi
