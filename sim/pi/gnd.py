#!/usr/bin/env python3
"""gnd.py - the ground's own DC drop (the rails' solves take it as ideal): every return current from its load's
ground pins to the carrier's ground pins (J1 on the pod), through all six layers' ground copper and its vias.

    python3 sim/pi/gnd.py --board pod [--h 0.25]
"""
import argparse
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from circuit import Circuit  # noqa: E402
from geom import Board  # noqa: E402

RETURNS = {"pod": dict(sink="J1", loads=[("R505", 0.40), ("R516", 0.40), ("R527", 0.40), ("R541", 0.40),
                                         ("U103", 0.139), ("U201", 0.106), ("U301", 0.106), ("U710", 0.106),
                                         ("U810", 0.106), ("U102", 0.190), ("U101", 0.041), ("U104", 0.060),
                                         ("U404", 0.020), ("U405", 0.018), ("U406", 0.031), ("U407", 0.008)])}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--board", default="pod")
    ap.add_argument("--h", type=float, default=0.25)
    a = ap.parse_args()
    root = os.path.dirname(os.path.dirname(HERE))
    B = Board(os.path.join(root, "build", "pi", "%s.json" % a.board))
    C = Circuit(B, ["GND"], h=a.h, temp_c=70.0)
    R = RETURNS[a.board]
    gp = [p["num"] for p in B.pads_by_ref[R["sink"]] if p["net"] == "GND"]
    src = C.pad_cells(R["sink"], gp)
    sinks = []
    for ref, amps in R["loads"]:
        nodes = C.pad_cells(ref, [p["num"] for p in B.pads_by_ref[ref] if p["net"] == "GND"])
        sinks.append((nodes, amps))
    v = C.solve(src, sinks)
    print("ground DC drop at 70 C, h %g mm, %d nodes, all return currents together (%.2f A):" % (a.h, C.n, sum(x for _, x in sinks)))
    for (ref, amps), (nodes, _) in zip(R["loads"], sinks):
        print("   %-6s %5.0f mA  %.2f mV above J1's ground" % (ref, 1e3 * amps, -1e3 * np.nanmin(v[nodes])))


if __name__ == "__main__":
    main()
