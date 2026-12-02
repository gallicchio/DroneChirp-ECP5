#!/bin/bash
# sch_pages.sh [OUTDIR] [DPI] -- the schematic as Jason reads it: one PDF of every sheet and a PNG of each page, named
# after its sheet file (root, signal, control, ...), into docs/images/sch/ (docs/SCHEMATIC_STYLE.md).
# Works in either DroneChirp repo: the names come from each page's title block ("File: signal.kicad_sch").
M=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd); cd $M
O=${1:-docs/images/sch}; D=${2:-100}; mkdir -p $O
PDF=$(python3 - "$O" <<'PY'
import sys, os
sys.path.insert(0, "tools"); sys.path.insert(0, "gen")
import kienv, board_info as BI
pdf = os.path.join(sys.argv[1], BI.NAME + "_schematic.pdf")
kienv.run_cli(["sch", "export", "pdf", "-o", pdf, BI.SCH])
print(pdf)
PY
)
PDF=$(echo "$PDF" | tail -1)
n=$(pdfinfo "$PDF" | awk '/^Pages:/ {print $2}')
for i in $(seq 1 $n); do
  f=$(pdftotext -f $i -l $i "$PDF" - | sed -n 's/^File: \(.*\)\.kicad_sch$/\1/p' | head -1)
  if [ $i = 1 ] || [ -z "$f" ]; then f=root; fi
  pdftoppm -r $D -f $i -l $i -png -singlefile "$PDF" "$O/$f"
  echo "$O/$f.png"
done
echo "$PDF"
