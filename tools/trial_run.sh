#!/bin/bash
# (the layout rework agent, 2026-11-26) One planned build with a DRONECHIRP_TRIAL, in its own session:
# TRIAL_FULL=1 in the caller's environment: a full build (autoroute; with DRONECHIRP_STOP_AFTER_BGA=1 or DRONECHIRP_FIRST_ONLY=1 it ends early)
#   tools/trial_run.sh <name> <placement json> [VAR=value ...]
# writes build/trials/<name>/{log.txt,pid,DroneChirp-ECP5.kicad_pcb}; the kept router settings (HANDOFF_ROUTING.md 8.5)
# are set unless the caller's VAR=value overrides them.  Stop one with kill -- -$(cat build/trials/<name>/pid).
set -e
name=$1; pl=$2; shift 2
ROOT=$(cd "$(dirname "$0")/.." && pwd)
d=$ROOT/build/trials/$name
rm -rf $d; mkdir -p $d
cd $ROOT
env OMP_NUM_THREADS=1 DRONECHIRP_HW_FROZEN=$ROOT/build/frozen_hw COSTASLINK_IN2_COST=1.6 DRONECHIRP_PAD_VIAS_ALL=1 DRONECHIRP_EXIT_LAYERS=F DRONECHIRP_SMALL_VIAS=sig,bb \
    DRONECHIRP_TRIAL=@bga DRONECHIRP_PLACEMENT=$ROOT/$pl DRONECHIRP_OUT=$d DRONECHIRP_SNAPSHOT=$d/trial.kicad_pcb DRONECHIRP_STAMPS=$d/stamps "$@" \
    setsid nohup python3 gen/board.py ${TRIAL_FULL:+} $([ -z "$TRIAL_FULL" ] && echo --planned) > $d/log.txt 2>&1 < /dev/null &
echo $! > $d/pid
echo "trial $name started (pid $(cat $d/pid))"
