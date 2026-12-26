#!/bin/bash
# Every gate on one routed seed (8 layers unless DRONECHIRP_LAYERS says otherwise):
#   tools/route_gates.sh SEED_DIR [PLACEMENT] [OUT_DIR]
# (Layout agent 11, 2026-12-01: Layout agent 10's build/la10/cgates.sh, moved into tools/ for HANDOFF_ROUTING.md 15.3.)
# Runs: pcb_check (DRC); launch_check --in2, --return-vias, --gnss-keepout; sim/pair_skew.py --gate (with the lane
# match); tools/pair_planes.py --gate --min-mm 2.0; route_kinds.py; the lane gate (route_pieces.py + route_lane_gate.py --all:
# no planned-lane net in pieces; --board: both legs of each pair lane with the same number of vias);
# sim/pi extract + dc.py --landing, route_power_paths.py; the board's own bridge copper (route_bridge_copper.py) into thermal_timing, both
# as measured and as the placement checks read it (route_bridges_wb_r1.json, the width step).
# (ECP5 layout agent 12's gates helper, 2026-12-01) and the copper rules of tools/rules_check.py as this board's gate
# (tools/route_rules_gate.py: ep_vias, gnd_pad_via, via_size, netclass, layer_marks, fiducials, launch_void, edge,
# fast_via_gnd, fast_se_via; via_in_pad listed for the order notes) and label_check (the RF jacks' silk labels: the
# release stops on it).  HW=FROZEN_DIR (else DRONECHIRP_HW_FROZEN, else hardware/checks/netlist.net): the rules' netlist.
# (2026-12-25) tools/under_metal.py and tools/detour_check.py, both 0; via_size by the solved current of every via (route_power_paths.py --barrels).
# tools/route_in2_gate.py beside launch_check --in2: the In2 lines by what the holes in their planes reflect, net by net.
# Writes OUT_DIR (default SEED_DIR/gates): one file a gate, summary.txt, and "done" last.
d=$(readlink -f $1); PL=${2:-$d/../placement.json}; B=$d/DroneChirp-ECP5.kicad_pcb; o=${3:-$d/gates}; mkdir -p $o
R=$(cd "$(dirname "$0")/.." && pwd)
KPY="$HOME/.local/kicad10/AppDir/AppRun python3.11"; EM=$HOME/.local/micromamba/envs/em/bin/python
PI=${PI:-$R/sim/pi}
cd $R; export DRONECHIRP_LAYERS=${DRONECHIRP_LAYERS:-8}
rm -f $o/done
python3 tools/pcb_check.py --board $B > $o/drc.txt 2>&1
# (pod agent 24, 2026-12-18, E5) the pod's rule 25 on pcb_check's report ($d/drc.json): copper shorts, crossings,
# clearance and hole-clearance errors, gated at 0 (tools/route_drc_gate.py)
python3 tools/route_drc_gate.py --report $d/drc.json --json $o/copper_short.json > $o/copper_short.txt 2>&1; echo "route_drc_gate exit $?" >> $o/copper_short.txt
python3 tools/launch_check.py --in2 $B > $o/in2.txt 2>&1
python3 tools/launch_check.py --return-vias $B > $o/return_vias.txt 2>&1
python3 tools/launch_check.py --gnss-keepout $B > $o/gnss.txt 2>&1
python3 sim/pair_skew.py --name DroneChirp-ECP5 --board $B --out $o/pair_skew.json --gate --plant-lanes > $o/pair_skew.txt 2>&1; echo "pair_skew exit $?" >> $o/pair_skew.txt
python3 tools/route_kinds.py $d --json $o/kinds.json > $o/kinds.txt 2>&1
# (S5's tools/pair_planes.py, shared; the coordinator, 2026-12-01: every pair stretch with no plane on a neighbouring
# layer, gated at 2 mm)
OMP_NUM_THREADS=1 $EM tools/pair_planes.py $B --name DroneChirp-ECP5 --gate --min-mm 2.0 --json $o/pair_planes.json > $o/pair_planes.txt 2>&1; echo "pair_planes exit $?" >> $o/pair_planes.txt
# (the coordinator, 2026-12-01: an open fast pair must not hide among the router's leftovers) every planned lane's
# nets whole on the routed board: tools/route_pieces.py, then tools/route_lane_gate.py --all (LANES=the table)
python3 tools/route_pieces.py $B > $o/pieces.txt 2>&1
python3 tools/route_lane_gate.py $o/pieces.txt ${LANES:-gen/lanes.json} --all --board $B > $o/lanes.txt 2>&1
mkdir -p $o/plots   # the pictures of a copy never overwrite the ones in docs/
$KPY $PI/extract.py $B $o/pi_extract.json > $o/extract.log 2>&1
OMP_NUM_THREADS=1 $EM $PI/dc.py --board ecp5 --pcb-json $o/pi_extract.json --landing --json $o/dc.json --plots $o/plots > $o/dc.txt 2>&1
# (2026-12-24) every net on a coil, fuse, ferrite, power FET, shunt, regulator output or supply jack, held against its current: a list made
# from the netlist, so a supply nobody listed fails (tools/route_power_paths.py)
OMP_NUM_THREADS=1 $EM tools/route_power_paths.py $o/pi_extract.json $o/dc.json --netlist ${HW:-${DRONECHIRP_HW_FROZEN:-hardware/checks}}/netlist.net --json $o/power_paths.json --barrels $o/barrels.json -v > $o/power_paths.txt 2>&1
$KPY tools/route_bridge_copper.py $B $o/bridges.json > $o/bridges.txt 2>&1
THERMAL_BRIDGES=$o/bridges.json THERMAL_PLACEMENT=$PL THERMAL_BRIDGE8=measured \
    python3 sim/thermal_timing.py --show placed --zone-h 4.30,4.30 --gate > $o/thermal.txt 2>&1
THERMAL_BRIDGES=tools/route_bridges_wb_r1.json THERMAL_PLACEMENT=$PL THERMAL_BRIDGE8=width THERMAL_IN4_CENTRE=0.3 \
    python3 sim/thermal_timing.py --show placed --zone-h 4.30,4.30 --gate > $o/thermal_wb.txt 2>&1
HWD=${HW:-$DRONECHIRP_HW_FROZEN}
python3 tools/route_rules_gate.py $B $o/rules ${HWD:+--hw $HWD} --barrels $o/barrels.json > $o/rules_gate.txt 2>&1
[ -e $o/rules/rules.json ] && python3 tools/route_rules_gate.py --plant $o/rules/rules.json $o/barrels.json >> $o/rules_gate.txt 2>&1
# (2026-12-25) the two gates that a release rehearsal found missing here: copper under metal bodies, and an RF net laid the long way round
python3 tools/under_metal.py $B > $o/under_metal.txt 2>&1; echo "under_metal exit $?" >> $o/under_metal.txt
python3 tools/detour_check.py $B > $o/detour.txt 2>&1; echo "detour_check exit $?" >> $o/detour.txt
# (2026-12-25) the holes in In1 and In3 over and under the In2 lines, by what each net reflects (tools/route_in2_gate.py); launch_check --in2 stays as the list
OMP_NUM_THREADS=1 $EM tools/route_in2_gate.py $B --json $o/in2_reflect.json > $o/in2_reflect.txt 2>&1; OMP_NUM_THREADS=1 $EM tools/route_in2_gate.py $B --plant >> $o/in2_reflect.txt 2>&1
python3 tools/label_check.py --board $B --json $o/labels.json > $o/labels.txt 2>&1; echo "label_check exit $?" >> $o/labels.txt
{ echo "== $d ($DRONECHIRP_LAYERS layers)"; grep -h "in pieces" $d/log.txt | tail -3
  tail -1 $o/drc.txt; grep -h "^route_drc_gate" $o/copper_short.txt; grep -h "launch_check" $o/in2.txt $o/return_vias.txt $o/gnss.txt | tail -6
  grep -h "ANTIPAD SHRUNK" $d/log.txt | tail -1 | cut -c1-70
  grep -cE "FAIL|ERROR" $o/pair_skew.txt | sed 's/^/pair_skew FAIL or ERROR rows: /'; tail -1 $o/pair_skew.txt
  grep -h "lane match" $o/pair_skew.txt | cut -c1-200; echo "pair_planes (no plane beside a pair for 2 mm or more): $(tail -1 $o/pair_planes.txt)"
  tail -1 $o/lanes.txt; grep "IN .* PIECES" $o/lanes.txt | cut -c1-110; grep -E "^lane gate, vias|UNEQUAL" $o/lanes.txt | cut -c1-110
  echo "dc: $(grep -c -- '-> PASS' $o/dc.txt) PASS, $(grep -c -- '-> FAIL' $o/dc.txt) FAIL"; grep -- '-> FAIL' $o/dc.txt | cut -c1-100
  grep -E '^FAIL' $o/power_paths.txt | cut -c1-170; tail -1 $o/power_paths.txt
  echo "thermal, measured bridges:"; grep -E '^P2f|^P3 |^P4 |^L[csM]? +level|^GATE' $o/thermal.txt | cut -c1-150
  echo "thermal, wb_r1 width step:"; grep -E '^P2f|^P3 |^P4 |^L[csM]? +level|^GATE' $o/thermal_wb.txt | cut -c1-150; tail -12 $o/kinds.txt
  grep -h '^under_metal: ' $o/under_metal.txt; grep -h '^route_in2_gate' $o/in2_reflect.txt; echo "detour_check: $(tail -2 $o/detour.txt | head -1)"; grep -h '^plant-lanes' $o/pair_skew.txt; grep -h '^route_rules_gate --plant' $o/rules_gate.txt
  echo "copper rules (tools/route_rules_gate.py; rows in rules/rules.txt, holes in pads in rules/order_via_in_pad.txt):"
  grep -E '^[a-z_]+ +(FAIL|PASS|LIST)|^rules gate' $o/rules_gate.txt | cut -c1-170
  grep -E '^label_check: [0-9]' $o/labels.txt; grep -c 'FAIL:' $o/labels.txt | sed 's/^/label_check failures: /'; } > $o/summary.txt 2>&1
echo done > $o/done
