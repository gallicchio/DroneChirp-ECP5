#!/usr/bin/env python3
"""strip_iso.py - two region models through sim/em_region.py (docs/SIMULATION_PLAN.md section 2, items 5 and 3):

gnss    lane 0's GNSS strip and its neighbours: the input SMA J701 and its 24 mm line, both shield cans as PEC boxes
        (Harwin S03-15100300: 15 x 10 x 3.0 mm), the TX lane TX0 beside them, flip-flop U201 with its legs and the
        balun's pads, the 3.75 GHz clock leg from U103, the sampler U710.  The GNSS chain's parts are off, each signal
        pad 50 ohm to In1; C701 (33 pF) is a 1 ohm link, so the input line runs from the jack to the first SAW.
        Ports: 1 J701 pin (in-plane on F.Cu across its 0.2 mm ring gap to ground), 2 FL701 in (the SAW's input), 3/4 U201 Q/Qb,
        5/6 the TX0 lane at C201/C202 (its J1 side), 7/8 U103 Q0/Q0b, 9 U710 D (the sampler's input, after 73 dB
        of front end), 10 the balun's output T201.1.
gnss1   lane 1's mirror (S2e, 2026-11-26, parity item P29): J801 and its line to FL801, both lane-1 cans, the TX1 lane,
        flip-flop U301, the 3.75 GHz clock leg Q2 from U103, the sampler U810.  Ports: 1 J801 pin (in-plane, east side,
        away from its track), 2 FL801 in, 3/4 U301 Q/Qb, 5/6 the TX1 lane at C301/C302, 7/8 U103 Q2/Q2b, 9 U810 D,
        10 T301.1.  strip_analyse reads it as "gnss1" with the same port meanings.
fanout  U103's neighbourhood: its four output pairs' first millimetres.  Ports at the eight output pins and at the
        sampler pairs' blocks (C723, C724, C823, C824).

    ~/.local/micromamba/envs/em/bin/python sim/em_region/strip_iso.py gnss --excite 3 5 7 9
    ... strip_iso.py gnss --board FROZEN.kicad_pcb --tag gnss_fix --excite 5 6      (another board: its own tag)
"""
import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SIM = os.path.dirname(HERE)
sys.path.insert(0, SIM)
import em_region as ER          # noqa: E402
import extract_rf as X          # noqa: E402

BOARD = os.path.join(os.path.dirname(SIM), "build", "tx_path_12g_board.kicad_pcb")


def gnss(dxy=0.13):
    B = X.load(BOARD)
    P = B["pads"]
    win = (28.0, 52.0, 68.0, 93.0)
    # J701 is a through-hole jack: its pin (2 mm pad) sits in a 0.2 mm ring gap to ground on F.Cu and B.Cu, and the
    # inner layers are void round it.  Its port is in-plane on F.Cu across that gap, on the side away from the track
    # (S2's port ran from the pin down to In3 inside the pin's own antipad, so it drove the pin's two halves).
    jack = dict(name="J701.1", a=(29.45, 56.1, "F.Cu"), b=(29.15, 56.1, "F.Cu"))
    ports = [jack, ("FL701", "1"), ("U201", "11"), ("U201", "10"), ("C201", "1"), ("C202", "1"),
             ("U103", "15"), ("U103", "14"), ("U710", "2"), ("T201", "1")]
    pk = {(p[0], p[1]) for p in ports if not isinstance(p, dict)} | {("J701", "1")}
    terms = []
    for (ref, num), p in P.items():
        if (ref, num) in pk or p["net"] in ("GND", "") or p["net"].startswith("+") or ref == "C701":
            continue
        x, y = p["x"], p["y"]
        if not (win[0] <= x <= win[2] and win[1] <= y <= win[3]):
            continue
        if re.match(r"^(FL|U|L|C|R|D)7\d\d$", ref) and ref not in ("U710", "U711"):
            terms.append((ref, num))
    terms += [("C209", "1"), ("C211", "1"), ("T201", "3"), ("T201", "5"), ("C203", "1"), ("C204", "1")]
    cans = [(45.5, 55.8, 60.5, 65.8, 3.0), (45.5, 67.4, 60.5, 77.4, 3.0)]
    R = ER.Region(BOARD, win, ports=ports, terms=sorted(set(terms)), shorts=[(("C701", "1"), ("C701", "2"))], cans=cans,
                  dxy=dxy)
    return R, dict(window=win, ports=ports, nterms=len(set(terms)), cans=cans)


def gnss1(dxy=0.13):
    """Lane 1's GNSS strip (the lane-0 model mirrored about x 65: J801 at 99.6 against J701 at 30.4)."""
    B = X.load(BOARD)
    P = B["pads"]
    win = (62.0, 52.0, 102.0, 93.0)
    jack = dict(name="J801.1", a=(100.55, 56.1, "F.Cu"), b=(100.85, 56.1, "F.Cu"))
    ports = [jack, ("FL801", "1"), ("U301", "11"), ("U301", "10"), ("C301", "1"), ("C302", "1"),
             ("U103", "10"), ("U103", "9"), ("U810", "2"), ("T301", "1")]
    pk = {(p[0], p[1]) for p in ports if not isinstance(p, dict)} | {("J801", "1")}
    terms = []
    for (ref, num), p in P.items():
        if (ref, num) in pk or p["net"] in ("GND", "") or p["net"].startswith("+") or ref == "C801":
            continue
        x, y = p["x"], p["y"]
        if not (win[0] <= x <= win[2] and win[1] <= y <= win[3]):
            continue
        if re.match(r"^(FL|U|L|C|R|D)8\d\d$", ref) and ref not in ("U810", "U811"):
            terms.append((ref, num))
    terms += [("C309", "1"), ("C311", "1"), ("T301", "3"), ("T301", "5"), ("C303", "1"), ("C304", "1")]
    cans = [(69.5, 55.8, 84.5, 65.8, 3.0), (69.5, 67.4, 84.5, 77.4, 3.0)]
    R = ER.Region(BOARD, win, ports=ports, terms=sorted(set(terms)), shorts=[(("C801", "1"), ("C801", "2"))], cans=cans,
                  dxy=dxy)
    return R, dict(window=win, ports=ports, nterms=len(set(terms)), cans=cans)


def fanout(dxy=0.08):
    win = (56.0, 80.0, 74.0, 98.0)
    ports = [("U103", n) for n in ("15", "14", "12", "11", "10", "9", "7", "6")] + \
            [("C723", "1"), ("C724", "1"), ("C823", "1"), ("C824", "1")]
    R = ER.Region(BOARD, win, ports=ports, dxy=dxy)
    return R, dict(window=win, ports=ports)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("model", choices=("gnss", "gnss1", "fanout"))
    ap.add_argument("--board", default=None, help="the board (default: build/tx_path_12g_board.kicad_pcb)")
    ap.add_argument("--excite", type=int, nargs="+", default=[1])
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--setup-only", action="store_true")
    ap.add_argument("--tag", default=None, help="the results' name, out/<tag>_p<k>.npz (default: the model's name). "
                    "A run on another board needs its own (S2f: gnss_fix, gnss1_fix), or it overwrites the release "
                    "candidate's and shares its scratch directory; strip_analyse --suffix reads it. No '_p' in it.")
    a = ap.parse_args()
    if a.tag and "_p" in a.tag:
        sys.exit("strip_iso: a tag may not contain '_p' (strip_analyse splits the excitation off at it)")
    if a.board:
        BOARD = os.path.abspath(a.board)
    R, meta = {"gnss": gnss, "gnss1": gnss1, "fanout": fanout}[a.model]()
    print(json.dumps(meta, default=str)[:700], flush=True)
    for k in a.excite:
        r = R.run(excite=k, threads=a.threads, tag=a.tag or a.model, setup_only=a.setup_only)
        print(r if not a.setup_only else json.dumps(r[0])[:500], flush=True)
