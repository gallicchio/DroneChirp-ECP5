#!/bin/bash
# One rip-and-rework step on the frozen board (step 5 of the method, docs/HANDOFF_ROUTING.md §18.0 / §19), recorded in the
# tracked recipe tools/route_rework_recipe.json.  (ECP5 layout agent 12, 2026-12-01; gen/rework.py, ported from the pod.)
#   TREE=<frozen tree> tools/route_rework.sh NAME SRC.kicad_pcb NET,NET,... [VAR=value ...]   start a step
#   tools/route_rework.sh --record NAME                                                       its result into the recipe
# NAME's board, log and pid go to build/rework/NAME/.  SRC is a routed board (a seed's, or an earlier step's).  NETS: 15 or
# fewer (a pair counts once; name either leg).  The kept settings of tools/route_campaign8.sh are set; VAR=value adds or
# overrides (DRONECHIRP_RAILS_PLANNED=1 and the rest of the planned board's knobs must match SRC's build).  The placement
# is hardware/placement.json, the netlist HW (default build/frozen_hw_rp16).  Stop with kill -- -$(cat build/rework/NAME/pid).
set -e
R=$(cd "$(dirname "$0")/.." && pwd); cd $R
REC=$R/tools/route_rework_recipe.json
[ -e $REC ] || echo '{"_doc": "the rework steps in order (tools/route_rework.sh): each step SRC, the nets ripped, the settings, the code and its result", "steps": []}' > $REC
if [ "$1" = "--record" ]; then
  name=$2; d=$R/build/rework/$name; B=$d/DroneChirp-ECP5.kicad_pcb
  [ -e $B ] || { echo "route_rework: no board in $d"; exit 1; }
  pieces=$(grep -h 'in pieces' $d/log.txt | tail -1 | cut -c1-160)
  python3 - "$REC" "$name" "$(md5sum $B | cut -c1-12)" "$pieces" <<'EOF'
import json, sys
rec, name, md5, pieces = sys.argv[1:5]
d = json.load(open(rec))
for st in d["steps"]:
    if st["name"] == name:
        st["result_md5"], st["result"] = md5, pieces
json.dump(d, open(rec, "w"), indent=1)
EOF
  echo "recorded $name: $pieces"; exit 0
fi
name=$1; src=$(readlink -f $2); nets=$3; shift 3
T=$(readlink -f ${TREE:-$R}); HW=${HW:-$R/build/frozen_hw_rp16}
d=$R/build/rework/$name; [ -e $d ] && { echo "route_rework: $d exists"; exit 1; }; mkdir -p $d
n=$(python3 -c "import sys; ns=[x for x in sys.argv[1].split(',') if x]; print(len({x[:-2] if x.endswith(('_P','_N')) else x for x in ns}))" "$nets")
[ "$n" -le 15 ] || { echo "route_rework: $n nets (pairs once): the rule is 15 or fewer a step"; exit 1; }
cp $R/hardware/placement.json $d/placement.json
python3 - "$REC" "$name" "$src" "$(md5sum $src | cut -c1-12)" "$nets" "$(md5sum $d/placement.json | cut -c1-12)" "$T" "$HW" "$*" <<'EOF'
import json, sys, time
rec, name, src, smd5, nets, pmd5, tree, hw, extra = sys.argv[1:10]
d = json.load(open(rec))
d["steps"].append({"name": name, "src": src, "src_md5": smd5, "rip": [n for n in nets.split(",") if n],
                   "placement_md5": pmd5, "tree": tree, "hw": hw, "settings": extra,
                   "started": time.strftime("%Y-%m-%d %H:%M")})
json.dump(d, open(rec, "w"), indent=1)
EOF
( cd $T && md5sum gen/*.py gen/*.json ) > $d/code_md5.txt
cd $T
env OMP_NUM_THREADS=1 COSTASLINK_IN2_COST=1.6 DRONECHIRP_EXIT_LAYERS=F DRONECHIRP_HW_FROZEN=$HW DRONECHIRP_PAD_VIAS_ALL=1 \
    DRONECHIRP_PAD_VIAS=1 DRONECHIRP_POWER_CLASS=1 DRONECHIRP_SMALL_VIAS=sig,bb DRONECHIRP_GND_FINAL=1 DRONECHIRP_PAIR_ROUTER=pairs \
    DRONECHIRP_PLACEMENT=$d/placement.json DRONECHIRP_OUT=$d DRONECHIRP_STAMPS=$d/stamps "$@" \
    setsid nohup nice -n 15 python3 gen/board.py --rework $src --rip "$nets" > $d/log.txt 2>&1 < /dev/null &
echo $! > $d/pid
echo "rework $name started (pgid $(cat $d/pid)): $src less $nets -> $d"
