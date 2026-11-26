#!/usr/bin/env python3
"""(DroneChirp-TXR: the mech agent's port of DroneChirp-ECP5's mech/thermal_cover.py, 2026-11-26.)
The thermal acceptance re-run with the cover's numbers: no change to the model.

sim/thermal_layout.py's own forward solve (direct(), the same one its --show and its sensitivity table use) on the
accepted heater layout, with the acceptance's settings, and the model's guesses replaced through its own per-case
override mechanism (h_zone, h_rest, g_standoff: thermal.assemble's arguments).  The inputs come from mech/README.md
"Thermal": the cover's effective h over the zone by case, the vented guards' h outside the zone, the holes in PETG bosses.

    python3 mech/thermal_cover.py [--layout build/thermal_layout_ecp5.json] [--out mech/thermal_cover.txt]
"""
import argparse
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get("MECH_ROOT") or os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "sim"))
import thermal_layout as TL  # noqa: E402

LAB, WASH, HOT = TL.LAB, TL.WASH, TL.HOT
# the cover (mech/README.md "Thermal"): h over the zone by case; the guards' h outside it; each hole's path to the frame
H_ZONE = {LAB: 3.20, WASH: 4.35, HOT: 4.35}
H_REST = {LAB: 5.0, WASH: 15.0, HOT: 15.0}
G_HOLE = 0.005


def per_case(d, key):
    return {name: {key: v} for name, v in d.items()}


def merge(*vs):
    out = {}
    for v in vs:
        for k, o in v.items():
            out.setdefault(k, {}).update(o)
    return out


def rest(lab, flight):
    return per_case({LAB: lab, WASH: flight, HOT: flight}, "h_rest")


VARIANTS = [
    ("the model as it is (h 4 on the zone)", {}),
    ("round seven's cover, h by the same estimate (lab 3.87, flight 5.69)", per_case({LAB: 3.87, WASH: 5.69, HOT: 5.69}, "h_zone")),
    ("round eight's cover (lab 3.20, flight 4.35)", per_case(H_ZONE, "h_zone")),
]
# the pod's cover is the zone's alone: the rest of the pod stays bare (h 9 / 35) and its holes are the Brain-1's


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--layout", default=os.path.join(ROOT, "build", "thermal_layout_revb.json"))
    ap.add_argument("--p-min", type=float, default=0.15)
    ap.add_argument("--p-max", type=float, default=1.8)
    ap.add_argument("--p-total", type=float, default=7.2)
    ap.add_argument("--accept", type=float, default=1.6, help="the acceptance on |flight - lab|, C")
    ap.add_argument("--out", default=os.path.join(HERE, "thermal_cover.txt"))
    a = ap.parse_args()
    TL.P_MIN, TL.P_CAP, TL.P_TOTAL_CAP = a.p_min, a.p_max, a.p_total
    d = json.load(open(a.layout))
    lay, nodes = TL.layout_from_dict(d["layouts"][0])
    tset, split = d["tset"], d.get("split", "current")
    names = [n for n, _ in TL.CRIT]
    lines = ["mech/thermal_cover.py: sim/thermal_layout.py's forward solve on %s (layout 1), set point %.0f C, split %s, "
             "groups %.2f-%.2f W, %.1f W in all; acceptance |flight - lab| <= %.1f C"
             % (os.path.relpath(a.layout, ROOT), tset, split, a.p_min, a.p_max, a.p_total, a.accept), ""]
    for label, v in VARIANTS:
        res = TL.direct(lay.el, nodes, tset, split, variant=v)
        lab = res[LAB]["crit"]
        dw, dh = res[WASH]["crit"] - lab, res[HOT]["crit"] - lab
        kw, kh = int(np.abs(dw).argmax()), int(np.abs(dh).argmax())
        hot_c, hot_case = max((float(res[n]["crit"].max()), n) for n in TL.CASES)
        hot_part = names[int(res[hot_case]["crit"].argmax())]
        lines.append(label)
        lines.append("  lab to prop wash: %.2f C (%s %+.2f)   lab to hot day: %.2f C (%s %+.2f)   %s"
                     % (abs(dw[kw]), names[kw], dw[kw], abs(dh[kh]), names[kh], dh[kh],
                        "within the acceptance" if max(abs(dw[kw]), abs(dh[kh])) <= a.accept else
                        ("prop wash within it, hot day over" if abs(dw[kw]) <= a.accept else "OVER the acceptance")))
        lines.append("  hottest critical part: %.1f C (%s, %s)" % (hot_c, hot_part, hot_case))
        for n in TL.CASES:
            r = res[n]
            lines.append("  %-26s heaters %s = %.2f W of %.1f%s%s" % (
                n, " ".join("%.2f" % p for p in r["P"]), r["P"].sum(), a.p_total,
                ("   loops held at a limit: %s" % [k + 1 for k in r["held"]]) if r["held"] else "",
                "   NO STEADY STATE" if not r["steady"] else ""))
        lines.append("")
        print("\n".join(lines[-7:]), flush=True)
    open(a.out, "w").write("\n".join(lines) + "\n")
    print("wrote", os.path.relpath(a.out, ROOT))


if __name__ == "__main__":
    main()
