#!/usr/bin/env python3
"""Make DroneChirp-ECP5's schematic and everything phase 1 derives from it, in order, stopping at the first failure.

    python3 build.py             the pin plan, the LPF, the library, the schematic, the project, ERC and the netlist,
                                 the pin audit, the power budget, the pin map in docs/INTERFACES.md
    python3 build.py --clean     remove what this makes (hardware/, the generated build/ files, the LPF)

Phase 2 adds placement, routing, DRC and the release (gen/placement.py, gen/board.py, mfg/).
"""
import os, shutil, subprocess, sys

ROOT = os.path.dirname(os.path.abspath(__file__))
STEPS = [
    ("pin plan", ["gen/fpga.py"]),
    ("LPF", ["gen/lpf.py"]),
    ("library", ["gen/library.py"]),
    ("schematic", ["gen/schematic.py"]),
    ("project", ["gen/project.py"]),
    ("ERC and netlist", ["tools/sch_check.py"]),
    ("pin audit", ["tools/pin_audit.py", "tools/pin_audit_config.py"]),
    ("power budget", ["sim/power_budget.py"]),
    ("pin map", ["tools/pin_doc.py"]),
    ("harness", ["tools/harness.py"]),                      # build/harness.json (docs/PARITY.md 4, item P22)
    ("parity", ["tools/parity_check.py"]),                  # the two boards in step (docs/PARITY.md 1.5: a release gate)
]
MADE = ["hardware", "build/power_budget.json", "build/pin_audit.out", "gateware/dronechirp_ecp5.lpf"]


def main(argv):
    if "--clean" in argv:
        for p in MADE:
            p = os.path.join(ROOT, p)
            if os.path.isdir(p):
                shutil.rmtree(p)
            elif os.path.exists(p):
                os.remove(p)
        print("cleaned: " + ", ".join(MADE))
        return 0
    for name, cmd in STEPS:
        log = os.path.join(ROOT, "build", "build_%s.log" % name.replace(" ", "_"))
        r = subprocess.run([sys.executable] + cmd, cwd=ROOT, capture_output=True, text=True)
        open(log, "w").write(r.stdout + r.stderr)
        tail = (r.stdout + r.stderr).strip().splitlines()[-1:] or [""]
        print("%-16s %s   %s" % (name, "ok" if r.returncode == 0 else "FAIL (%d)" % r.returncode, tail[0][:100]))
        if name == "pin audit":
            open(os.path.join(ROOT, "build", "pin_audit.out"), "w").write(r.stdout)
        if r.returncode != 0:
            print("stopped: see %s" % os.path.relpath(log, ROOT))
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
