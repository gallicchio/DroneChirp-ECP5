#!/bin/bash
# Every gate on one planned build (planned copper only, before any routing):
#   tools/route_gates_planned.sh NAME PLACEMENT [BASE]      NAME: build/trials/NAME; BASE: another gated trial to diff against
# (Layout agent 11, 2026-12-01: Layout agent 10's build/la10/gates.sh, moved into tools/ for HANDOFF_ROUTING.md 15.3.)
# Runs: the log's refusals (planned copper, the hop plan, the lanes, the branch rule); pcb_check --placement; launch_check
# --in2 / --gnss-keepout / --return-vias; sim/pi extract + dc.py --landing; the planned copper's pieces
# (tools/route_pieces.py), diffed against BASE's; the lane gate (tools/route_lane_gate.py: no planned-lane net in pieces,
# and --board: both legs of each pair lane with the same number of vias;
# LANES=the table, default gen/lanes.json); thermal_timing on PLACEMENT (wb_r1's bridges, the width step).
# (ECP5 layout agent 12's gates helper, 2026-12-01) and the copper rules of tools/rules_check.py as this board's gate
# (tools/route_rules_gate.py: ep_vias, gnd_pad_via, via_size, netclass, layer_marks, fiducials, launch_void, edge,
# fast_via_gnd, fast_se_via; via_in_pad listed for the order notes), label_check (the RF jacks' silk labels: the release
# stops on it), and pair_planes as route_gates.sh runs it.  HW=FROZEN_DIR (else DRONECHIRP_HW_FROZEN, else
# hardware/checks/netlist.net) is the netlist the rules read.
# Writes build/trials/NAME/gates/: one file a gate, summary.txt, and "done" last.
T=$1; PL=$2; BASE=$3
R=$(cd "$(dirname "$0")/.." && pwd); cd $R
B=build/trials/$T/DroneChirp-ECP5.kicad_pcb; L=build/trials/$T/log.txt; o=build/trials/$T/gates; mkdir -p $o; rm -f $o/done
PI=${PI:-sim/pi}
KPY="$HOME/.local/kicad10/AppDir/AppRun python3.11"; EM=$HOME/.local/micromamba/envs/em/bin/python
export DRONECHIRP_LAYERS=${DRONECHIRP_LAYERS:-8}
python3 tools/pcb_check.py --placement --board $B > $o/pcb_check.txt 2>&1
python3 tools/launch_check.py --in2 $B > $o/in2.txt 2>&1
python3 tools/launch_check.py --gnss-keepout $B > $o/gnss.txt 2>&1
python3 tools/launch_check.py --return-vias $B > $o/rv.txt 2>&1
$KPY $PI/extract.py $B $o/pi_extract.json > $o/extract.log 2>&1
OMP_NUM_THREADS=1 $EM $PI/dc.py --board ecp5 --pcb-json $o/pi_extract.json --landing --json $o/dc.json > $o/dc.txt 2>&1
python3 tools/route_pieces.py $B > $o/pieces.txt 2>&1
[ -n "$BASE" ] && [ -e build/trials/$BASE/gates/pieces.txt ] && diff build/trials/$BASE/gates/pieces.txt $o/pieces.txt > $o/pieces_diff.txt
python3 tools/route_lane_gate.py $o/pieces.txt ${LANES:-gen/lanes.json} --board $B > $o/lanes.txt 2>&1
THERMAL_BRIDGES=tools/route_bridges_wb_r1.json THERMAL_PLACEMENT=$PL THERMAL_BRIDGE8=width THERMAL_IN4_CENTRE=0.3 \
    python3 sim/thermal_timing.py --show placed --zone-h 4.30,4.30 --gate > $o/thermal.txt 2>&1
HWD=${HW:-$DRONECHIRP_HW_FROZEN}
python3 tools/route_rules_gate.py $B $o/rules ${HWD:+--hw $HWD} > $o/rules_gate.txt 2>&1
python3 tools/label_check.py --board $B --json $o/labels.json > $o/labels.txt 2>&1; echo "label_check exit $?" >> $o/labels.txt
OMP_NUM_THREADS=1 $EM tools/pair_planes.py $B --name DroneChirp-ECP5 --gate --min-mm 2.0 --json $o/pair_planes.json > $o/pair_planes.txt 2>&1; echo "pair_planes exit $?" >> $o/pair_planes.txt
{ echo "== $T planned-build gates (placement $PL${BASE:+, base $BASE})"
  echo "planned copper refused or in conflict: $(grep -c 'PLANNED COPPER REFUSED\|PLANNED COPPER CONFLICT' $L)"
  echo "power hop plan refused: $(grep -c 'PLAN REFUSED' $L); lanes refused: $(grep -c 'LANE REFUSED' $L); branches over 1 mm: $(grep -c 'BRANCH OVER' $L)"
  grep "rev B's GNSS" $L | cut -c1-120; grep "planned lanes laid" $L | cut -c1-160
  tail -1 $o/pcb_check.txt; tail -1 $o/in2.txt; tail -1 $o/gnss.txt; tail -1 $o/rv.txt
  echo "dc: $(grep -c -- '-> PASS' $o/dc.txt) PASS, $(grep -c -- '-> FAIL' $o/dc.txt) FAIL"
  grep -E '^\+3V3_(PLL|RF|DLY)|^\+2V5_(CML|SMP)' $o/dc.txt | cut -c1-110; grep -- '-> FAIL' $o/dc.txt | cut -c1-110
  tail -1 $o/lanes.txt; grep "IN .* PIECES" $o/lanes.txt | grep -v "not gated" | cut -c1-110
  grep -E "^lane gate, vias|UNEQUAL" $o/lanes.txt | cut -c1-110
  echo "pieces: $(grep -c . $o/pieces.txt) nets in more than one group${BASE:+; diff lines against $BASE: $(grep -c '^[<>]' $o/pieces_diff.txt 2>/dev/null)}"
  grep -E '^P2f|^P3 |^P4 |^L[csM]? +level|^GATE' $o/thermal.txt | cut -c1-150
  echo "copper rules (tools/route_rules_gate.py; rows in rules/rules.txt, holes in pads in rules/order_via_in_pad.txt):"
  grep -E '^[a-z_]+ +(FAIL|PASS|LIST)|^rules gate' $o/rules_gate.txt | cut -c1-170
  grep -E '^label_check: [0-9]' $o/labels.txt; grep -c 'FAIL:' $o/labels.txt | sed 's/^/label_check failures: /'
  echo "pair_planes (no plane beside a pair for 2 mm or more): $(tail -1 $o/pair_planes.txt)"; } > $o/summary.txt 2>&1
echo done > $o/done
cat $o/summary.txt
