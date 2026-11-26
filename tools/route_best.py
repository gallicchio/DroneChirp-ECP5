#!/usr/bin/env python3
"""Rank a routing campaign's finished seeds and install the best (the routing helper, 2026-11-25).

    python3 tools/route_best.py build/campaign/<tag>             rank: nets left in pieces (GND aside), then tracks
    python3 tools/route_best.py build/campaign/<tag> --install   and copy the best to hardware/DroneChirp-ECP5.kicad_pcb,
                                                                 its route_report.json to build/, its log to
                                                                 build/route_<tag>_s<seed>.log, and write the project
                                                                 files (gen/project.py) to hardware/
Then: python3 tools/pcb_check.py (DRC) and python3 tools/launch_check.py --in2 (the In2 50 ohm lines over In3's fill).
"""
import glob, json, os, shutil, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
rows = []
for d in sorted(glob.glob(os.path.join(sys.argv[1], "s*"))):
    rp, log = os.path.join(d, "route_report.json"), os.path.join(d, "log.txt")
    if not (os.path.exists(rp) and os.path.exists(log)) or "board: " not in open(log).read().split("refill")[-1]:
        continue                                      # not finished (the refill step writes the last "board:" line)
    r = json.load(open(rp))
    left = sorted(n.split("/")[-1] for n in r["unrouted"] if n != "GND")
    rows.append((len(left), r["tracks"], d, r.get("seed"), r["vias"]))
for n, t, d, seed, v in sorted(rows):
    print("%3d nets in pieces  %5d tracks  %4d vias  seed %s  %s" % (n, t, v, seed, d))
if rows and "--install" in sys.argv:
    n, t, d, seed, v = sorted(rows)[0]
    shutil.copy(os.path.join(d, "DroneChirp-ECP5.kicad_pcb"), os.path.join(ROOT, "hardware", "DroneChirp-ECP5.kicad_pcb"))
    shutil.copy(os.path.join(d, "route_report.json"), os.path.join(ROOT, "build", "route_report.json"))
    shutil.copy(os.path.join(d, "log.txt"), os.path.join(ROOT, "build", "route_%s_s%s.log" % (os.path.basename(sys.argv[1].rstrip("/")), seed)))
    sys.path.insert(0, os.path.join(ROOT, "gen"))
    import project
    print("installed seed %s (%d nets in pieces) -> hardware/DroneChirp-ECP5.kicad_pcb; %s" % (seed, n, project.write(os.path.join(ROOT, "hardware"))))
