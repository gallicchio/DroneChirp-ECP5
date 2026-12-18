#!/bin/bash
# A routing campaign with the kept settings, load-gated, each seed gated as it ends:
#   tools/route_campaign8.sh TAG PLACEMENT SEED [SEED ...]        (PLACEMENT relative to the repo, e.g. build/pl_tap19.json)
# (Layout agent 11, 2026-12-01: Layout agent 10's build/la10/campaign.sh, moved into tools/ for HANDOFF_ROUTING.md 15.3.)
# The kept settings are gen/routes.py's defaults since 2026-12-01; they are still passed here so a campaign's log
# shows them.  Any VAR=value in the caller's environment reaches every seed (tools/route_campaign.sh).
# HW (default build/frozen_hw_rp18, the frozen netlist since 2026-12-18; rp12 before) is the frozen netlist and library; LOAD_MAX (default 24) the 1-min load to wait for.
# Each seed runs in its own session: build/campaign/TAG/s<k>/pid holds its process-group id (stop one with
# kill -- -$(cat .../pid)).  A waiter (its PGID in build/campaign/TAG/wait.pid) runs tools/route_gates.sh on each seed
# when its build ends and logs to build/campaign/TAG/campaign.log.
tag=$1; pl=$2; shift 2
R=$(cd "$(dirname "$0")/.." && pwd); cd $R
C=$R/build/campaign/$tag; mkdir -p $C
# TREE (default 1): the seeds run from a frozen copy of gen/ and tools/ in build/campaign/TAG/tree (tools/route_tree.sh),
# so later edits to live gen/ cannot reach them.  TREE=0 runs from this tree's own gen/; TREE=<dir> from that tree.
T=$R
case ${TREE:-1} in 0) ;; 1) [ -e $C/tree ] || tools/route_tree.sh $C/tree $R >> $C/campaign.log; T=$C/tree;; *) T=$(readlink -f $TREE);; esac
HW=${HW:-$R/build/frozen_hw_rp18}
while :; do l=$(cut -d' ' -f1 /proc/loadavg); awk -v l=$l -v m=${LOAD_MAX:-24} 'BEGIN{exit !(l < m)}' && break; sleep 60; done
env OMP_NUM_THREADS=1 COSTASLINK_IN2_COST=1.6 DRONECHIRP_EXIT_LAYERS=F DRONECHIRP_HW_FROZEN=$HW DRONECHIRP_PAD_VIAS_ALL=1 \
    DRONECHIRP_POWER_CLASS=1 DRONECHIRP_SMALL_VIAS=sig,bb DRONECHIRP_SNAP=1 DRONECHIRP_GND_FINAL=1 \
    DRONECHIRP_PAIR_ROUTER=pairs DRONECHIRP_SRC_PLACEMENT=$R/$pl $T/tools/route_campaign.sh $tag ${REPAIR_S:-600} 1 "$@" >> $C/campaign.log 2>&1
( cd $T && md5sum gen/*.py gen/*.json tools/launch_check.py sim/pair_skew.py ) > $C/code_md5.txt
echo "$(date +%F_%T) load $l: launched $tag ($pl, hw $(basename $HW), code $T, seeds $*: $(for s in "$@"; do echo -n "s$s $(cat $C/s$s/pid) "; done))" >> $C/campaign.log
cat > $C/wait.sh <<EOW
#!/bin/bash
left="$*"
while [ -n "\$left" ]; do
  next=""
  for s in \$left; do
    d=$C/s\$s
    if kill -0 -- -\$(cat \$d/pid) 2>/dev/null; then next="\$next \$s"; continue; fi
    $R/tools/route_gates.sh \$d
    echo "\$(date +%T) gated $tag/s\$s: \$(grep -h 'in pieces' \$d/log.txt | tail -1 | cut -c1-120)" >> $C/campaign.log
  done
  left=\$next; [ -n "\$left" ] && sleep 120
done
echo "\$(date +%T) $tag all gated" >> $C/campaign.log
EOW
chmod +x $C/wait.sh
setsid nohup $C/wait.sh > $C/wait.log 2>&1 < /dev/null &
echo $! > $C/wait.pid
tail -1 $C/campaign.log
