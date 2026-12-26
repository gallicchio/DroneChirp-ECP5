#!/bin/bash
# install.sh ROUTED.kicad_pcb [TREE]: a routed copy made into the finished board of TREE (default: this repository's hardware/).
# The sheets are drawn again and the ordered values written into them; the copy's fields brought up to their netlist; the outline of gen/outline.py cut;
# the pours filled; the silkscreen laid; then KiCad's check with the schematic's parity.  Lines, vias and places stay the copy's.  Run on an own copy first.
# Wants KICAD_PYTHON ("AppRun python3.11") and KICAD_CLI, as judge.sh; TMPDIR of its own.
set -e
H=$(cd "$(dirname "$0")" && pwd); IN=$(realpath "$1"); T=$(realpath "${2:-$H/../..}"); cd "$T"; W=$(mktemp -d "${TMPDIR:-/tmp}/install.XXXX"); N=hardware/DroneChirp-ECP5
K="nice -n 10 ${KICAD_PYTHON:-python3}"
cp $N.kicad_pro $N.kicad_dru $W/          # first: drawing the sheets writes the project file anew, with the generator's 0.2 mm rules
date "+%T sheets"; python3 gen/schematic.py > $W/sch.log 2>&1 || { tail -5 $W/sch.log; exit 1; }
cp $W/DroneChirp-ECP5.kicad_pro $W/DroneChirp-ECP5.kicad_dru hardware/
python3 tools/fields_in_step.py --write | tail -1; python3 tools/sch_check.py | tail -2
date "+%T fields"; cp "$IN" $W/a.kicad_pcb
$K tools/route_onenet/netin.py $W/a.kicad_pcb hardware/checks/netlist.net - - $W/DroneChirp-ECP5.kicad_pcb | tail -3
date "+%T outline"; $K tools/route_onenet/edge.py $W/DroneChirp-ECP5.kicad_pcb | tail -1
for e in pro dru; do cp $N.kicad_$e $W/DroneChirp-ECP5.kicad_$e; done
date "+%T fill"; ${KICAD_CLI:-kicad-cli} pcb drc --refill-zones --save-board --format json -o $W/refill.json $W/DroneChirp-ECP5.kicad_pcb > /dev/null
date "+%T silk"; $K tools/route_onenet/silk_only.py $W/DroneChirp-ECP5.kicad_pcb $W/s.kicad_pcb > $W/silk.log; tail -1 $W/silk.log; grep 'NO ROOM' $W/silk.log || true
cp $W/s.kicad_pcb $N.kicad_pcb
date "+%T check"; python3 tools/pcb_check.py | tail -8; md5sum $N.kicad_pcb; echo "logs in $W"
