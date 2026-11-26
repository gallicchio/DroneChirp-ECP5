#!/usr/bin/env python3
"""Export the schematic PDF and crop a region of one page, in sheet millimetres, to a PNG to look at.

    python3 tools/sch_crop.py PAGE X0 Y0 W H [OUT.png] [--dpi 150] [--no-export]
"""
import os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(ROOT, "gen"))
import kienv, board_info as BI

args = [a for a in sys.argv[1:] if not a.startswith("--")]
dpi = 150
if "--dpi" in sys.argv:
    dpi = int(sys.argv[sys.argv.index("--dpi") + 1]); args.remove(str(dpi))
page, x0, y0, w, h = int(args[0]), float(args[1]), float(args[2]), float(args[3]), float(args[4])
out = args[5] if len(args) > 5 else os.path.join(ROOT, "build", "view", "crop.png")
pdf = os.path.join(ROOT, "build", "view", "sch.pdf")
os.makedirs(os.path.dirname(pdf), exist_ok=True)
if "--no-export" not in sys.argv:
    kienv.run_cli(["sch", "export", "pdf", "-o", pdf, BI.SCH])
k = dpi / 25.4
base = out[:-4]
subprocess.run(["pdftoppm", "-r", str(dpi), "-f", str(page), "-l", str(page), "-x", str(int(x0 * k)), "-y", str(int(y0 * k)),
                "-W", str(int(w * k)), "-H", str(int(h * k)), "-png", "-singlefile", pdf, base], check=True)
print(out)
