#!/bin/bash
# One openEMS job at a time (docs/SIMULATION_PLAN.md: S1's 8 cores): runs the lines of logs/queue.txt in order,
# re-reading it so jobs can be appended; logs/queue.done counts the lines done.  Stop by creating logs/queue.stop.
cd "$(dirname "$0")"
export EM_SCRATCH=${EM_SCRATCH:-/tmp/em}
mkdir -p "$EM_SCRATCH" logs
touch logs/queue.txt
n=$(cat logs/queue.done 2>/dev/null || echo 0)
while [ ! -e logs/queue.stop ]; do
  total=$(wc -l < logs/queue.txt)
  if [ "$n" -lt "$total" ]; then
    n=$((n + 1))
    cmd=$(sed -n "${n}p" logs/queue.txt)
    echo "$(date +%H:%M:%S) start $n: $cmd" >> logs/queue.log
    bash -c "$cmd" > "logs/job_$n.log" 2>&1; x=$?
    echo "$(date +%H:%M:%S) done  $n (exit $x)" >> logs/queue.log
    echo "$n" > logs/queue.done
  else
    sleep 20
  fi
done
