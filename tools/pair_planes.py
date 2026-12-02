#!/usr/bin/env python3
"""pair_planes.py - a shim: the check now lives in tools/launch_check.py as --pair-planes (folded in by
simulation agent S6, 2026-12-01).  This file keeps the command line and the imports working unchanged:

    ~/.local/micromamba/envs/em/bin/python tools/pair_planes.py [board.kicad_pcb] [--name ...] [--gate] ...
    import pair_planes; pair_planes.Scan(pcb, name); pair_planes.solve_classes(names, stack, out)

are the same as

    tools/launch_check.py --pair-planes [board.kicad_pcb] [--name ...] [--gate] ...
    import launch_check; launch_check.Scan(...); launch_check.solve_classes(...)

The description (S5's) is in launch_check.py's --pair-planes section.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import launch_check as _LC  # noqa: E402

NAMES = ['STEP', 'MARGIN', 'MIN_MM', 'VIA_SKIP', 'SIDES', 'layer_z', 'gap_mm', 'Scan', 'class_name', 'class_geom', '_solve', 'solve_classes']
globals().update({_k: getattr(_LC, _k) for _k in NAMES})
main = _LC.main_pair_planes


if __name__ == "__main__":
    sys.exit(main())
