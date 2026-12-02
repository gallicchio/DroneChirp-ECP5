#!/bin/bash
# A frozen code tree for a campaign or a helper:  tools/route_tree.sh DIR [SRC]
# (SRC's gen/ and tools/ are copied; sim/'s code is always copied from this repo.)
# (Layout agent 11, 2026-12-01; the pattern of build/la8/c4tree.)  DIR gets copies of SRC's gen/ and tools/ (SRC
# defaults to this repo; pass another tree to copy its code instead) and symlinks to everything else in the repo, so
# a build started inside DIR writes to the real build/ but imports only DIR's own code.  A running build imports
# negotiate, pairs, gndfinal, antipads, tune, silk and tidy late, and its refill is a fresh process: edits to live
# gen/ reach a build already running from it.  Run campaigns from a tree; fold a tree's changes back with diff.
# tools/jlc_cache.json is linked, not copied (the data disk is small).  Prints the md5 of every copied file.
set -e
dst=$1; R=$(cd "$(dirname "$0")/.." && pwd); src=${2:-$R}
[ -e "$dst" ] && { echo "route_tree.sh: $dst exists"; exit 1; }
mkdir -p $dst
dst=$(cd $dst && pwd)                      # (absolute: the copies below run from inside SRC)
src=$(cd $src && pwd)
for f in $R/* $R/.git $R/.gitignore; do
  b=$(basename $f)
  case $b in gen|tools|sim) ;; *) ln -s $f $dst/$b;; esac
done
mkdir $dst/gen $dst/tools $dst/sim
# sim/ is shared code that other agents push into this repo while a campaign runs (2026-12-01: a pushed
# sim/extract_rf.py began importing tools/board_frame.py, which a tree made an hour earlier did not have, and
# gen/tune.py's measurement died).  So the Python a build reaches is copied too: sim/*.py, and the .py files of
# sim/pi, sim/em_lib and sim/em_region; their data and every other sim directory are linked.
( cd $R/sim && cp -p *.py $dst/sim/ 2>/dev/null
  for e in *; do
    [ -d "$e" ] || { [ -e $dst/sim/$e ] || ln -s $R/sim/$e $dst/sim/$e; continue; }
    case $e in
      pi|em_lib|em_region) mkdir -p $dst/sim/$e
        for g in $e/*; do case $g in *.py) cp -p $g $dst/sim/$e/;; */__pycache__) ;; *) ln -s $R/sim/$g $dst/sim/$g;; esac; done;;
      __pycache__) ;;
      *) ln -s $R/sim/$e $dst/sim/$e;;
    esac
  done )
( cd $src/gen && cp -p *.py *.json $dst/gen/ )
( cd $src/tools && for f in *; do case $f in __pycache__|jlc_cache.json) ;; *) cp -pr $f $dst/tools/;; esac; done )
[ -e $R/tools/jlc_cache.json ] && ln -s $R/tools/jlc_cache.json $dst/tools/jlc_cache.json
( cd $dst && md5sum gen/*.py gen/*.json tools/*.py tools/*.sh ) > $dst/code_md5.txt
echo "tree $dst from $src: $(ls $dst/gen | wc -l) gen files, $(ls $dst/tools | wc -l) tools files"
