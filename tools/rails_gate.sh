#!/bin/bash
# The rail plan's gate on a planned board, before any routing (Layout agent 11's long-nets and rails helper, 2026-12-01;
# the coordinator's decision on review B2: "dc.py and cavity must pass on the planned board, before any routing";
# adapted by ECP5 layout agent 12's rails helper: outputs under build/la12/rails/gates_NAME, the rules auditor's
# tools/rules_check.py --gate and the lane gate added):
#   tools/rails_gate.sh TRIAL_NAME [BASE_GATES_DIR]      -> build/la12/rails/gates_TRIAL_NAME/summary.txt
# Run from the repo root (the shared tools and sim/ as they stand there).  Steps: pcb_check --placement (and its
# drc.json's unconnected items on the rails and GND, tools/rails_unconnected.py), launch_check --in2 / --gnss-keepout /
# --return-vias, sim/pi extract + dc.py --landing, sim/pi/cavity.py --supply, the In4 census (zones and track length a
# rail), tools/rails_rules.py, tools/rules_check.py --gate (the copper rules), the lane gate (no planned-lane net in
# pieces).  BASE_GATES_DIR (default build/la11/long/gates_la11l_base): the planned base's results, quoted beside.
# CAVITY=0 skips the cavity solve (about 10 min).  GATES=<dir> overrides the output directory's parent.
R=$(cd "$(dirname "$0")/.." && pwd); HERE=$(dirname "$(readlink -f "$0")")
cd ${ROOT:-$HOME/pcbs/DroneChirp-ECP5}
T=$1; BASE=${2:-build/la11/long/gates_la11l_base}; B=build/trials/$T/DroneChirp-ECP5.kicad_pcb; o=${GATES:-build/la12/rails}/gates_$T; mkdir -p $o
KPY="$HOME/.local/kicad10/AppDir/AppRun python3.11"; EM=$HOME/.local/micromamba/envs/em/bin/python
HWD=${HW:-$(if grep -q 'sine +6 to +16 dBm' $B; then echo build/frozen_hw_rp18; elif grep -q '(property "Reference" "C298"' $B; then echo build/frozen_hw_rp16; elif grep -q '(property "Reference" "C287"' $B; then echo build/frozen_hw_rp15; else echo build/frozen_hw_rp14; fi)}   # rp16 has C298, rp15 C287
export DRONECHIRP_LAYERS=8 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
python3 tools/pcb_check.py --placement --board $B > $o/pcb_check.txt 2>&1
python3 $HERE/rails_unconnected.py build/trials/$T/drc.json > $o/rails_unconnected.txt 2>&1
python3 tools/launch_check.py --in2 $B > $o/in2.txt 2>&1
python3 tools/launch_check.py --gnss-keepout $B > $o/gnss.txt 2>&1
python3 tools/launch_check.py --return-vias $B > $o/rv.txt 2>&1
$KPY sim/pi/extract.py $B $o/pi_extract.json > $o/extract.log 2>&1
$EM sim/pi/dc.py --board ecp5 --pcb-json $o/pi_extract.json --landing --json $o/dc.json --plots $o/dcplots > $o/dc.txt 2>&1
rm -rf $o/dcplots
if [ "${CAVITY:-1}" = 1 ]; then
  mkdir -p $o/cavplots; $EM sim/pi/cavity.py --board ecp5 --pcb-json $o/pi_extract.json --supply --tag $T --json $o/cavity.json --plots $o/cavplots > $o/cavity.txt 2>&1
fi
$KPY $HERE/in4_dump.py $B $o/dump.json > $o/dump.log 2>&1
python3 $HERE/in4_census.py $o/dump.json > $o/in4.txt 2>&1
python3 $HERE/rails_rules.py $o/dump.json > $o/rails_rules.txt 2>&1
python3 $HERE/supply_vias.py $o/dump.json --list --netlist $HWD/netlist.net > $o/supply_vias.txt 2>&1
python3 $HERE/lane_ref_check.py $o/dump.json ${LANES:-$R/gen/lanes.json} --list > $o/lane_ref.txt 2>&1
python3 $HERE/via_roles.py $o/dump.json build/trials/$T/rail_plan.json > $o/via_roles.txt 2>&1
python3 $HERE/drain_pours.py $o/dump.json > $o/drain_pours.txt 2>&1
python3 tools/rules_check.py $B --netlist $HWD/netlist.net --gate --json $o/rules.json --cache $o > $o/rules.txt 2>&1; echo "rules_check --gate exit $?" >> $o/rules.txt
python3 tools/route_pieces.py $B > $o/pieces.txt 2>&1
python3 tools/route_lane_gate.py $o/pieces.txt ${LANES:-$R/gen/lanes.json} > $o/lanes.txt 2>&1
rm -f $o/pi_extract.json.gz; gzip -f $o/pi_extract.json 2>/dev/null
{ echo "== rail plan gate: $T (base $BASE)"
  grep -h "IN4 PLAN\|RAIL PLAN:\|RAIL PLAN ground\|LANE REFUSED\|lanes laid\|PLANNED COPPER REFUSED" build/trials/$T/log.txt | cut -c1-230
  echo "IN4 PLAN REFUSED lines: $(grep -c 'IN4 PLAN REFUSED' build/trials/$T/log.txt); spine lines left: $(grep -c 'spine .*: no way\|spine .*: point' build/trials/$T/log.txt); planned refused/conflict: $(grep -c 'PLANNED COPPER REFUSED\|PLANNED COPPER CONFLICT' build/trials/$T/log.txt)"
  echo "router's net list: rails and GND off with DRONECHIRP_RAILS_PLANNED=1 (routes.autoroute skips heat_and_rails, rail priority nets and the GND pass: $(grep -c 'RP.ON' $R/gen/routes.py) RP.ON guards in routes.py); this build: RAILS_PLANNED $(grep -c 'RAIL PLAN' build/trials/$T/log.txt) RAIL PLAN lines"
  tail -n 1 $o/pcb_check.txt | cut -c1-200
  head -n 3 $o/rails_unconnected.txt | cut -c1-300
  for f in in2 gnss rv; do echo "$(tail -n 1 $o/$f.txt | cut -c1-110)   [base: $(tail -n 1 $BASE/$f.txt 2>/dev/null | cut -c1-80)]"; done
  echo "dc: $(grep -c -- '-> PASS' $o/dc.txt) PASS, $(grep -c -- '-> FAIL' $o/dc.txt) FAIL   [base: $(grep -c -- '-> PASS' $BASE/dc.txt) PASS, $(grep -c -- '-> FAIL' $BASE/dc.txt) FAIL]"
  grep -- '-> PASS\|-> FAIL\|-> WAIVED' $o/dc.txt | cut -c1-120
  [ -e $o/cavity.txt ] && { echo "cavity: $(grep -c '^   FLAG' $o/cavity.txt) flagged modes (a mode within 5 % of a clock harmonic a fast via drives over 30 %) [base: $(grep -c '^   FLAG' $BASE/cavity.txt 2>/dev/null)]"; grep "flagged" $o/cavity.txt | grep -v " 0 flagged" | cut -c1-160; grep "^   FLAG" $o/cavity.txt | cut -c1-200 | head -n 12; }
  cat $o/in4.txt | cut -c1-200
  echo "rails_rules:"; grep -v "^ " $o/rails_rules.txt | cut -c1-200 | head -n 12
  echo "rules_check:"; grep "^decap\|^choke_bypass\|^ep_vias\|^via_in_pad\|^fast_via_gnd\|^gnd_pad_via\|^via_size\|^netclass\|exit" $o/rules.txt | cut -c1-200
  echo "$(head -n 1 $o/supply_vias.txt | cut -c1-250)"
  echo "$(head -n 1 $o/lane_ref.txt | cut -c1-200)"
  echo "via rule by role:"; cut -c1-200 $o/via_roles.txt
  echo "heater drain pours (T2: 120 mm2, 0.5 mm):"; cut -c1-200 $o/drain_pours.txt
  grep -h "RAIL PLAN ground vias\|RAIL PLAN supply\|RAIL PLAN trunk\|RAIL PLAN FET\|EP VIAS SHORT\|TAB VIAS SHORT\|LANE GUARD\|IN4 JUMPER" build/trials/$T/log.txt | cut -c1-200
  echo "lanes: $(tail -n 1 $o/lanes.txt | cut -c1-160)"; } > $o/summary.txt 2>&1
echo done > $o/done
cat $o/summary.txt
