#!/usr/bin/env python3
"""Build DroneChirp-ECP5's cover: mech/board.scad from the placement, the three STLs from mech/cover.scad, the check
against the placement (mech/check_cover.txt; exit 1 on any interference), and the renders in docs/images/ecp5/mech/
(OpenSCAD's perspective views; mech/figures.py's plans and sections from the STLs).

    python3 mech/build.py                       # everything (MECH_PLACEMENT=... for another placement)
    python3 mech/build.py --no-renders
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
IMG = os.path.join(ROOT, "docs", "images", "ecp5", "mech")
SCAD = os.path.join(HERE, "cover.scad")

# name: (part, camera = translate x,y,z, rotate x,y,z, distance; the STL frame is the board's with y negated), size
RENDERS = {
    "cover_assembly.png": ('"both"', "40,-38,0,58,0,32,420", (1400, 1000)),
    "cover_bottom_view.png": ('"both"', "40,-38,-6,122,0,148,420", (1400, 1000)),
    "cover_top_end.png": ('"both"', "40,40,4,62,0,200,150", (1300, 900)),
    "cover_jack_end.png": ('"both"', "40,-140,4,62,0,20,150", (1300, 900)),
    "cover_caps.png": ('"caps"', "34,7,0,40,0,20,140", (900, 600)),
}
# the connector labels' close-ups (the label helper, 2026-11-26), into the README's images: part "labelled" (the built
# STLs, opaque, with the board and its parts); name: (camera, projection, size)
README_IMG = os.path.join(ROOT, "docs", "images", "ecp5", "readme")
LABEL_RENDERS = {
    "cover_labels_jack_end.png": ("40,-136,6,38,0,0,125", "p", (1600, 1100)),
    "cover_labels_roof.png": ("40,-38,0,15,0,0,620", "p", (1000, 2400)),
    "cover_labels_trig.png": ("80,-146,6,75,0,65,80", "p", (1400, 1000)),
    "cover_labels_gnss.png": ("12,-34,6,55,0,295,95", "p", (1400, 1000)),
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
        os.makedirs(README_IMG, exist_ok=True)
        for name, (cam, proj, (w, h)) in LABEL_RENDERS.items():
            out = os.path.join(README_IMG, name)
            run(["openscad", "-o", out, "-D", 'part="labelled"', "--imgsize=%d,%d" % (w, h), "--camera=" + cam,
                 "--projection=" + proj, "--colorscheme=Tomorrow", SCAD])
            print("wrote", os.path.relpath(out, ROOT))
        run([sys.executable, os.path.join(HERE, "figures.py")])
        print("wrote the plans and sections (mech/figures.py)")
    return chk.returncode


if __name__ == "__main__":
    sys.exit(main())
