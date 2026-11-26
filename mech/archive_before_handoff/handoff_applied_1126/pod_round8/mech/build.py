#!/usr/bin/env python3
"""(DroneChirp-TXR: the mech agent's port of DroneChirp-ECP5's mech/build.py, 2026-11-26.)
Build the pod's cover: mech/board.scad from the placement, the three STLs from mech/cover.scad, the check
against the placement (mech/check_cover.txt; exit 1 on any interference), and the renders in docs/images/revb/mech/
(OpenSCAD's perspective views; mech/figures.py's plans and sections from the STLs).

    python3 mech/build.py                       # everything (MECH_PLACEMENT=... for another placement)
    python3 mech/build.py --no-renders
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get("MECH_ROOT") or os.path.dirname(HERE)
IMG = os.environ.get("MECH_IMG") or os.path.join(ROOT, "docs", "images", "revb", "mech")
SCAD = os.path.join(HERE, "cover.scad")

# name: (part, camera = translate x,y,z, rotate x,y,z, distance; the STL frame is the board's with y negated), size
RENDERS = {
    "cover_assembly.png": ('"both"', "40,-84,0,58,0,32,330", (1400, 1000)),
    "cover_gnss1_side.png": ('"both"', "0,-31,4,70,0,280,120", (1300, 900)),
    "cover_underside.png": ('"both"', "40,-84,-6,122,0,148,330", (1400, 1000)),
    "cover_caps.png": ('"caps"', "34,7,0,40,0,20,140", (900, 600)),
}


def run(cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode:
        sys.stdout.write(r.stdout[-3000:] + r.stderr[-3000:])
        raise SystemExit("failed: " + " ".join(cmd))
    return r


def main():
    run([sys.executable, os.path.join(HERE, "board_scad.py")])
    for part in ("top", "bottom", "caps"):
        out = os.path.join(HERE, "cover_%s.stl" % part)
        r = run(["openscad", "-o", out, "-D", 'part="%s"' % part, SCAD])
        if "may not be a valid 2-manifold" in r.stderr:
            raise SystemExit("cover_%s.stl is not a closed solid" % part)
        print("wrote", os.path.relpath(out, ROOT))
    chk = subprocess.run([sys.executable, os.path.join(HERE, "check_cover.py")], capture_output=True, text=True)
    last = [l for l in chk.stdout.splitlines() if l.startswith(("PASS", "FAIL"))]
    print("check:", last[-1] if last else chk.stdout[-500:])
    if "--no-renders" not in sys.argv:
        os.makedirs(IMG, exist_ok=True)
        for name, (part, cam, (w, h)) in RENDERS.items():
            out = os.path.join(IMG, name)
            run(["openscad", "-o", out, "-D", "part=%s" % part, "--imgsize=%d,%d" % (w, h), "--camera=" + cam,
                 "--projection=o" if part in ('"top"', '"bottom"', '"section"') else "--projection=p", "--colorscheme=Tomorrow", SCAD])
            print("wrote", os.path.relpath(out, ROOT))
        run([sys.executable, os.path.join(HERE, "figures.py")])
        print("wrote the plans and sections (mech/figures.py)")
    return chk.returncode


if __name__ == "__main__":
    sys.exit(main())
