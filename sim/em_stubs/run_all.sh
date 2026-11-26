#!/bin/bash
# The runs the README's tables use, NPAR (1) at a time with NTHREAD (16) threads: openEMS's threads spin, and two
# jobs sharing the 16 cores ran ~30x slower than one.
#   sim/em_stubs/run_all.sh                         thru, placed, single1-4 (coarse mesh, no solder mask)
#   OPTS=--mask sim/em_stubs/run_all.sh             the same with solder mask (the board as built)
#   OPTS=--mask sim/em_stubs/run_all.sh pitch2.0    a fix (any stubs_em.py case)
#   MESHES=fine LOSSES=0.02 sim/em_stubs/run_all.sh thru placed single1 single4     the convergence check
# Each case runs lossy (tan d 0.02) and lossless (LOSSES); everything but the single stubs is also driven from
# port 2, for the full 2-port analyse.py cascades with the lumped low-pass.  Finished runs (out/*.npz) are skipped
# (FORCE=1 reruns them).
cd "$(dirname "$0")"
PY=${PY:-$HOME/.local/micromamba/envs/em/bin/python}
NPAR=${NPAR:-1}
NTHREAD=${NTHREAD:-16}
MESHES=${MESHES:-coarse}
LOSSES=${LOSSES:-"0.02 0"}
OPTS=${OPTS:-}
CASES=${*:-"thru placed single1 single2 single3 single4"}
suffix=$(case "$OPTS" in *--sparse*) printf _sparse;; esac; case "$OPTS" in *--mask*) printf _mask;; esac)
export EM_SCRATCH=${EM_SCRATCH:-/tmp}
jobs=()
for m in $MESHES; do for t in $LOSSES; do for c in $CASES; do
  tagloss=$([ "$t" = "0" ] && echo lossless || echo loss)
  base="out/$(echo "$c" | tr ':,+' '___')_${m}_${tagloss}${suffix}"
  [ -f "$base.npz" ] && [ -z "$FORCE" ] || jobs+=("$c --mesh $m --tand $t $OPTS")
  case "$c" in single*) continue;; esac
  [ -f "${base}_p2.npz" ] && [ -z "$FORCE" ] || jobs+=("$c --mesh $m --tand $t $OPTS --excite 2")
done; done; done
[ ${#jobs[@]} -eq 0 ] && exit 0
printf '%s\n' "${jobs[@]}" | xargs -P "$NPAR" -I{} sh -c "$PY stubs_em.py {} --threads $NTHREAD 2>&1 | grep -E 'cells,|rror'"
