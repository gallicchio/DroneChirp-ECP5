#!/bin/bash
# refill.sh BOARD: fills the zones by the project's own rules (the .kicad_pro and .kicad_dru beside it) and saves
nice -n 19 ${KICAD_CLI:-kicad-cli} pcb drc --refill-zones --save-board --format json -o ${1%_pcb}_refill.json "$1"
