#!/bin/bash
# Routing campaign (the routing helper, 2026-11-25): one gen/board.py per seed, side by side, each writing its board, project
# files, route_report.json and log into its own directory (DRONECHIRP_OUT), all on one frozen copy of the placement.
#
#   tools/route_campaign.sh <tag> <repair_s> <pad_vias 0|1> <seed> [<seed> ...]
#
# Snapshots build/placement.json to build/campaign/<tag>/placement.json first (placement.json may be rewritten while the
# seeds run).  Each seed: build/campaign/<tag>/s<seed>/{DroneChirp-ECP5.kicad_pcb, route_report.json, log.txt}, about
# 60 min (first pass ~23 min, then 2 x repair_s, prune/widen, tidy, refill with tune.py and silk.py).  Mind the core
# budget: one core a seed.  Rank and install the best with tools/route_best.py; list first-pass failures with
# tools/route_fails.py.
set -e
tag=$1; rs=$2; pv=$3; shift 3
ROOT=$(cd "$(dirname "$0")/.." && pwd)
C=$ROOT/build/campaign/$tag
mkdir -p $C
cp ${DRONECHIRP_SRC_PLACEMENT:-$ROOT/build/placement.json} $C/placement.json
md5sum $C/placement.json
cd $ROOT
for k in "$@"; do
  d=$C/s$k
  rm -rf $d; mkdir -p $d
  # (the routing agent, 2026-11-25: each seed in a session of its own, its id in s<k>/pid, so a seed is stopped with
  # kill -- -$(cat s<k>/pid) and nothing is found by pattern.  Any DRONECHIRP_* set by the caller reaches every seed:
  # DRONECHIRP_FIRST_ONLY=1 ends each after its first pass, for A/B trials)
  snap=""; [ "$DRONECHIRP_SNAP" = 1 ] && snap="DRONECHIRP_SNAPSHOT=$d/first.kicad_pcb"   # (DRONECHIRP_SNAP=1: each seed's board
  #                                                                                    after its first pass, s<k>/first.kicad_pcb)
  # (layout agent 4, 2026-11-26: DRONECHIRP_STAMPS_ON=1: postage stamps of every failed search, s<k>/stamps/*.json,
  # gen/stamps.py; render or tabulate with tools/route_stamps.py)
  [ "$DRONECHIRP_STAMPS_ON" = 1 ] && snap="$snap DRONECHIRP_STAMPS=$d/stamps"
  env $snap DRONECHIRP_PLACEMENT=$C/placement.json DRONECHIRP_PAD_VIAS=$pv COSTASLINK_ROUTE_SEED=$k DRONECHIRP_REPAIR_S=$rs \
   DRONECHIRP_OUT=$d setsid nohup python3 gen/board.py > $d/log.txt 2>&1 < /dev/null &
  echo $! > $d/pid
done
echo "started $tag (pad vias $pv, repair $rs s): seeds $*  -> $C"
