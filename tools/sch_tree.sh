#!/bin/bash
# sch_tree.sh NAME -- a private copy of the schematic generator to redraw one sheet in, while others redraw theirs.
#   build/sch_work/NAME/DroneChirp-ECP5/   gen/ and tools/ copied; hardware/ copied without the board (its lib linked);
#                                          build/ with the generator's inputs and the frozen netlists linked;
#                                          datasheets, gateware, sim, firmware, docs/*.md linked; docs/images/sch its own
#   build/sch_work/NAME/DroneChirp-TXR     a link to the pod's repo (the pin audit quotes its data sheets by that path)
# Work inside the copy with the same commands as in the repo (python3 gen/schematic.py; bash tools/sch_gates.sh).
# Nothing in the copy is read back automatically: hand the finished gen/sch_<sheet>.py to Schematic agent 2.
set -e
M=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)
N=${1:?name}
T=$M/build/sch_work/$N/DroneChirp-ECP5
if [ -e "$T" ]; then echo "$T exists"; exit 1; fi
mkdir -p $T/build $T/hardware $T/docs/images/sch
ln -s $(cd $M/.. && pwd)/DroneChirp-TXR $M/build/sch_work/$N/DroneChirp-TXR
cp -r $M/gen $T/
mkdir $T/tools
for f in $M/tools/*; do                                  # every tool but the parts cache (280 MB): that one is linked
  case $(basename $f) in __pycache__) ;; jlc_cache.json) ln -s $f $T/tools/ ;; *) cp -r $f $T/tools/ ;; esac
done
rm -rf $T/gen/__pycache__
for f in $M/hardware/*.kicad_sch $M/hardware/*.kicad_pro $M/hardware/*.kicad_dru $M/hardware/sym-lib-table $M/hardware/fp-lib-table; do cp $f $T/hardware/; done
cp -r $M/hardware/checks $T/hardware/
if [ "$LIB" = copy ]; then cp -r $M/hardware/lib $T/hardware/lib; else ln -s $M/hardware/lib $T/hardware/lib; fi   # LIB=copy: a library of
#                                                 its own, for a redraw that changes symbols (python3 gen/library.py in the copy)
for f in $M/build/*.json; do ln -s $f $T/build/; done
for d in $M/build/frozen_hw_rp*; do ln -s $d $T/build/; done
for d in datasheets gateware sim firmware mfg mech; do ln -s $M/$d $T/$d; done
for f in $M/docs/*.md; do ln -s $f $T/docs/; done
ln -s $M/docs/images/sch/before_rp12 $T/docs/images/sch/before_rp12
cp $M/build.py $T/ 2>/dev/null || true
echo $T
