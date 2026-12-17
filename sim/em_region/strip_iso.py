#!/usr/bin/env python3
"""strip_iso.py - two region models through sim/em_region.py (docs/SIMULATION_PLAN.md section 2, items 5 and 3):

gnss    lane 0's GNSS strip and its neighbours: the input SMA J701 and its 24 mm line, both shield cans as PEC boxes
        (Harwin S03-15100300: 15 x 10 x 3.0 mm), the TX lane TX0 beside them, flip-flop U201 with its legs and the
        balun's pads, the 3.75 GHz clock leg from U103, the sampler U710.  The GNSS chain's parts are off, each signal
        pad 50 ohm to In1; C701 (33 pF) is a 1 ohm link, so the input line runs from the jack to the first SAW.
        Ports: 1 J701 pin (in-plane on F.Cu across its 0.2 mm ring gap to ground), 2 FL701 in (the SAW's input), 3/4 U201 Q/Qb,
        5/6 the TX0 lane at C201/C202 (its J1 side), 7/8 U103 Q0/Q0b, 9 U710 D (the sampler's input, after 73 dB
        of front end), 10 the balun's output T201.1.
gnss_e5 / gnss1_e5   the ECP5 board's lanes for P30 (--board required): ports 1 jack, 2 first SAW, 3 sampler D.
gnss_e5x / gnss1_e5x the same with the lane's DCU TX pair as ports 4 (TX?_P at C?02.1) and 5 (TX?_N at C?01.1), on the
        FPGA side of the blocks, for P29 (S4, 2026-11-27; the pod's gnss ports 5/6): run with --nb7 U?01 and the blocks
        C?01/C?02 and VT's C?07 as shorts (--rl ...=0.02,0.4), as S2h's RC2 P29.
gnss1   lane 1's mirror (S2e, 2026-11-26, parity item P29): J801 and its line to FL801, both lane-1 cans, the TX1 lane,
        flip-flop U301, the 3.75 GHz clock leg Q2 from U103, the sampler U810.  Ports: 1 J801 pin (in-plane, east side,
        away from its track), 2 FL801 in, 3/4 U301 Q/Qb, 5/6 the TX1 lane at C301/C302, 7/8 U103 Q2/Q2b, 9 U810 D,
        10 T301.1.  strip_analyse reads it as "gnss1" with the same port meanings.
gnss_r10 / gnss1_r10   (pod agent 24, 2026-12-11) RC3 netlist revision 10's lane on an RC3 board (--board required):
        the splitter, the UBLOX jack J?03 (port 11), the aggressors of the old models' ten ports, item 11's later chain
        stages (12-16) and on lane 1 P2C_CLK and REFCLK (17-20); excite 11, 1 and 2 (reciprocity).  gnss_r10's doc.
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

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SIM = os.path.dirname(HERE)
sys.path.insert(0, SIM)
import em_region as ER          # noqa: E402
import extract_rf as X          # noqa: E402

BOARD = os.path.join(os.path.dirname(SIM), "build", "tx_path_12g_board.kicad_pcb")
# (pod agent 24, 2026-12-12) DRONECHIRP_BULGE_W (gen/outline.BULGE_W, RC3's west bulge: lane 0's GNSS block and the west
# edge W mm further out over board y 33-66.7): gnss_r10's lane-0 window starts at the lobe's edge, board x -W
BULGE_W = float(os.environ.get("DRONECHIRP_BULGE_W", "0") or 0)


def jack_port(B, jk, blk):
    """A GNSS jack's in-plane F.Cu port: from its pin's edge (0.95 mm from the centre) across the void to the GND fill,
    on the side away from its track (towards its DC block blk).  The void is found on the board (S2h, 2026-11-26): the
    pod's RC1 has a 0.25 mm ring (ground at 1.25 mm; S2's fixed port ends), the pod's fix board (frz35) and the ECP5
    a 1.9-1.95 mm void.  Returns the port and the void's radius."""
    from shapely.geometry import Point, Polygon
    P = B["pads"]
    jx, jy = P[(jk, "1")]["x"], P[(jk, "1")]["y"]
    away = -1.0 if P[(blk, "1")]["x"] > jx else 1.0          # the jack's track runs to its DC block
    gnd = [Polygon(f["pts"]).buffer(0) for f in B["fills"] if f["layer"] == "F.Cu" and f["net"].split("/")[-1] == "GND"
           and Polygon(f["pts"]).buffer(0).distance(Point(jx, jy)) < 4]
    r = next(r for r in np.arange(1.0, 4.0, 0.05) if any(g.contains(Point(jx + away * r, jy)) for g in gnd))
    return dict(name="%s.1" % jk, a=(jx + away * 0.95, jy, "F.Cu"), b=(jx + away * (r + 0.05), jy, "F.Cu")), r


def gnss(dxy=0.13, extra_ports=(), extra_terms=()):
    B = X.load(BOARD)
    P = B["pads"]
    win = (28.0, 52.0, 68.0, 93.0)
    # J701 is a through-hole jack: its pin (2 mm pad) sits in a 0.2 mm ring gap to ground on F.Cu and B.Cu, and the
    # inner layers are void round it.  Its port is in-plane on F.Cu across that gap, on the side away from the track
    # (S2's port ran from the pin down to In3 inside the pin's own antipad, so it drove the pin's two halves).
    jack, rv = jack_port(B, "J701", "C701")              # RC1: (29.45, 56.1) -> (29.10, 56.1), S2's ends to 0.05 mm
    ports = [jack, ("FL701", "1"), ("U201", "11"), ("U201", "10"), ("C201", "1"), ("C202", "1"),
             ("U103", "15"), ("U103", "14"), ("U710", "2"), ("T201", "1")] + list(extra_ports)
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
    terms = [t for t in terms if t not in pk] + list(extra_terms)
    cans = [(45.5, 55.8, 60.5, 65.8, 3.0), (45.5, 67.4, 60.5, 77.4, 3.0)]
    R = ER.Region(BOARD, win, ports=ports, terms=sorted(set(terms)), shorts=[(("C701", "1"), ("C701", "2"))], cans=cans,
                  dxy=dxy)
    return R, dict(window=win, ports=ports, nterms=len(set(terms)), cans=cans, jack_void_mm=round(rv, 2))


def gnss1(dxy=0.13, extra_ports=(), extra_terms=()):
    """Lane 1's GNSS strip (the lane-0 model mirrored about x 65: J801 at 99.6 against J701 at 30.4)."""
    B = X.load(BOARD)
    P = B["pads"]
    win = (62.0, 52.0, 102.0, 93.0)
    jack, rv = jack_port(B, "J801", "C801")
    ports = [jack, ("FL801", "1"), ("U301", "11"), ("U301", "10"), ("C301", "1"), ("C302", "1"),
             ("U103", "10"), ("U103", "9"), ("U810", "2"), ("T301", "1")] + list(extra_ports)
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
    terms = [t for t in terms if t not in pk] + list(extra_terms)
    cans = [(69.5, 55.8, 84.5, 65.8, 3.0), (69.5, 67.4, 84.5, 77.4, 3.0)]
    R = ER.Region(BOARD, win, ports=ports, terms=sorted(set(terms)), shorts=[(("C801", "1"), ("C801", "2"))], cans=cans,
                  dxy=dxy)
    return R, dict(window=win, ports=ports, nterms=len(set(terms)), cans=cans, jack_void_mm=round(rv, 2))


def gnss_e5x(lane, dxy=0.13):
    """gnss_e5 plus the DCU TX pair's two pads on the FPGA side of its blocks as ports 4 (P) and 5 (N): P29 (S4)."""
    t = "23"[lane]
    R, meta = gnss_e5(lane, dxy, extra_ports=[("C%s02" % t, "1"), ("C%s01" % t, "1")])
    return R, meta


def gnss_e5(lane, dxy=0.13, extra_ports=()):
    """The ECP5 board's GNSS strip, lane 0 or 1, for P30 (S2g, 2026-11-26): the pod's gnss/gnss1 window, cans and
    terminations moved to the ECP5's frame (+80 mm in y; the cans from its SH?1x clip pads), ports 1 the jack pin
    (in-plane on F.Cu from the pin's edge across its void to the GND fill, on the side away from its track), 2 the
    first SAW's input, 3 the sampler's D (excitation 3 = the pod's 9).  The TX lanes, flip-flops and clock legs are not
    ports (the ECP5's P29 waits for its routed board)."""
    from shapely.geometry import Point, Polygon
    B = X.load(BOARD)
    P = B["pads"]
    d = "78"[lane]
    jk, saw, smp, blk = "J%s01" % d, "FL%s01" % d, "U%s10" % d, "C%s01" % d
    win = ((28.0, 132.0, 68.0, 173.0), (62.0, 132.0, 102.0, 173.0))[lane]
    jack, r = jack_port(B, jk, blk)
    ports = [jack, (saw, "1"), (smp, "2")] + list(extra_ports)
    pk = {(saw, "1"), (smp, "2"), (jk, "1")} | set(extra_ports)
    terms = []
    for (ref, num), p in P.items():
        if (ref, num) in pk or p["net"] in ("GND", "") or p["net"].startswith("+") or ref == blk:
            continue
        if not (win[0] <= p["x"] <= win[2] and win[1] <= p["y"] <= win[3]):
            continue
        if re.match(r"^(FL|U|L|C|R|D)%s\d\d$" % d, ref) and ref not in ("U%s10" % d, "U%s11" % d):
            terms.append((ref, num))
    t = "23"[lane]
    terms += [k for k in (("C%s09" % t, "1"), ("C%s11" % t, "1"), ("T%s01" % t, "3"), ("T%s01" % t, "5"),
                          ("C%s03" % t, "1"), ("C%s04" % t, "1")) if k in P]
    x0 = (45.5, 69.5)[lane]
    cans = [(x0, 135.8, x0 + 15.0, 145.8, 3.0), (x0, 147.4, x0 + 15.0, 157.4, 3.0)]
    clips = [(p["x"], p["y"]) for (ref, n), p in P.items() if ref.startswith("SH%s" % d) and p["w"] > 1]
    for (cx, cy) in clips:                                 # every clip pad on its can's wall line
        assert any((abs(cy - c[1]) < 0.01 or abs(cy - c[3]) < 0.01) and c[0] <= cx <= c[2] or
                   (abs(cx - c[0]) < 0.01 or abs(cx - c[2]) < 0.01) and c[1] <= cy <= c[3] for c in cans), (cx, cy)
    R = ER.Region(BOARD, win, ports=ports, terms=sorted(set(terms)), shorts=[((blk, "1"), (blk, "2"))], cans=cans,
                  dxy=dxy)
    return R, dict(window=win, ports=ports, nterms=len(set(terms)), cans=cans, jack_void_mm=round(r, 2))


def gnss_r10(lane, dxy=0.13, extra_terms=()):
    """(pod agent 24, 2026-12-11) RC3 netlist revision 10's lane (the on-board splitter and the UBLOX jack, gen/rc3_split)
    on an RC3 board, design frame (board mm + 25): the window from the board's edge to U103's clock leg, both cans
    (from the SH?1x clip pads: walls at board x 20.5 / 35.5 and 44.5 / 59.5, y 36.8-46.8 and 48.4-58.4, 3 mm high).
    The lane's parts are off, each signal pad 50 ohm to In1, but C?01 (the pod's DC block) and C?55 (the receiver's)
    are links, so port 2 sees the pod's output line from the splitter to the first SAW and port 11 the receiver's
    branch from the splitter's SU node to the UBLOX jack.  Ports: 1 the ANT jack J?01 (in-plane, outward), 2 FL?01 in,
    3/4 the flip-flop's Q/Qb, 5/6 the TX lane at its blocks, 7/8 U103's clock leg, 9 the sampler's D, 10 the balun's
    T?01.1 (the old models' ten), 11 the UBLOX jack J?03 (in-plane, outward), 12/13 the chain's LNA3 and LNA4 outputs,
    14 the injection node (R?13.1), 15/16 the sampler's Q/Qb (item 11's later stages, with 9), and on lane 1 only 17/18
    P2C_CLK at C137.2 / C138.2 (117.1875 MHz LVDS beside the splitter) and 19/20 REFCLK at C135.2 / C136.2.
    Excite the victims (11, 1, 2): the structure is reciprocal, so S(k, 11) is the coupling from every aggressor k
    into the receiver's branch."""
    B = X.load(BOARD)
    P = B["pads"]
    d = "78"[lane]
    t = "23"[lane]
    jk, ub, saw, blk, ublk = "J%s01" % d, "J%s03" % d, "FL%s01" % d, "C%s01" % d, "C%s55" % d
    win = ((25.0, 52.0, 68.5, 98.5), (61.5, 52.0, 105.0, 98.5))[lane]
    if lane == 0 and BULGE_W:      # (pod agent 24, 2026-12-12: the west bulge) lane 0's window from the lobe's edge
        win = (25.0 - BULGE_W,) + win[1:]
    src = (ub, "1") not in P      # (23:44) a board before revision 10 (the dry runs' SRC): no UBLOX jack and no C?55,
    jack, r = jack_port(B, jk, blk)  # so port 11 is left out and ports 12-20 come one earlier (excitations 1, 2 alike)
    if not src:
        jack2, r2 = jack_port(B, ub, ublk)
        jack2["name"] = "%s.1" % ub
    q = ("15", "14") if lane == 0 else ("10", "9")
    ports = [jack, (saw, "1"), ("U%s01" % t, "11"), ("U%s01" % t, "10"), ("C%s01" % t, "1"), ("C%s02" % t, "1"),
             ("U103", q[0]), ("U103", q[1]), ("U%s10" % d, "2"), ("T%s01" % t, "1")] + ([] if src else [jack2]) + [
             ("U%s04" % d, "3"), ("U%s05" % d, "3"), ("R%s13" % d, "1"), ("U%s10" % d, "11"), ("U%s10" % d, "10")]
    if lane == 1:
        ports += [("C137", "2"), ("C138", "2"), ("C135", "2"), ("C136", "2")]
    x0, y0, x1, y1 = win
    for p in list(ports):
        if not isinstance(p, dict) and not (x0 <= P[p]["x"] <= x1 and y0 <= P[p]["y"] <= y1):
            raise ValueError("port %s.%s at (%.2f, %.2f) outside the window" % (p[0], p[1], P[p]["x"], P[p]["y"]))
    pk = {(p[0], p[1]) for p in ports if not isinstance(p, dict)} | {(jk, "1"), (ub, "1")}
    terms = []
    for (ref, num), p in P.items():
        if (ref, num) in pk or p["net"] in ("GND", "") or p["net"].startswith("+") or ref in (blk, ublk):
            continue
        if not (x0 <= p["x"] <= x1 and y0 <= p["y"] <= y1):
            continue
        if re.match(r"^(FL|U|L|C|R|D|Q|FB)%s\d\d$" % d, ref) and ref not in ("U%s10" % d, "U%s11" % d):
            terms.append((ref, num))
    terms += [k for k in (("C%s09" % t, "1"), ("C%s11" % t, "1"), ("T%s01" % t, "3"), ("T%s01" % t, "5"),
                          ("C%s03" % t, "1"), ("C%s04" % t, "1")) if k in P]
    terms = [k for k in terms if k not in pk] + [k for k in extra_terms if k not in pk]   # (00:42) --terms
    cx = (20.5, 44.5)[lane] + 25.0
    cans = [(cx, 61.8, cx + 15.0, 71.8, 3.0), (cx, 73.4, cx + 15.0, 83.4, 3.0)]
    clips = [(p["x"], p["y"]) for (ref, n), p in P.items() if re.match(r"^SH%s[12]\d$" % d, ref) and p["w"] > 1]
    for (qx, qy) in clips:                                 # every clip pad on its can's wall line
        assert any((abs(qy - c[1]) < 0.01 or abs(qy - c[3]) < 0.01) and c[0] <= qx <= c[2] or
                   (abs(qx - c[0]) < 0.01 or abs(qx - c[2]) < 0.01) and c[1] <= qy <= c[3] for c in cans), (qx, qy)
    R = ER.Region(BOARD, win, ports=ports, terms=sorted(set(terms)),
                  shorts=[((blk, "1"), (blk, "2"))] + ([] if src else [((ublk, "1"), (ublk, "2"))]), cans=cans, dxy=dxy)
    return R, dict(window=win, ports=[p if not isinstance(p, dict) else p["name"] for p in ports],
                   nterms=len(set(terms)), cans=cans, jack_void_mm=[round(r, 2), None if src else round(r2, 2)],
                   clips=len(clips), src=src)


def fanout(dxy=0.08):
    win = (56.0, 80.0, 74.0, 98.0)
    ports = [("U103", n) for n in ("15", "14", "12", "11", "10", "9", "7", "6")] + \
            [("C723", "1"), ("C724", "1"), ("C823", "1"), ("C824", "1")]
    R = ER.Region(BOARD, win, ports=ports, dxy=dxy)
    return R, dict(window=win, ports=ports)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("model", choices=("gnss", "gnss1", "fanout", "gnss_e5", "gnss1_e5", "gnss_e5x", "gnss1_e5x",
                                      "gnss_r10", "gnss1_r10"))
    ap.add_argument("--board", default=None, help="the board (default: build/tx_path_12g_board.kicad_pcb)")
    ap.add_argument("--excite", type=int, nargs="+", default=[1])
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--setup-only", action="store_true")
    ap.add_argument("--tag", default=None, help="the results' name, out/<tag>_p<k>.npz (default: the model's name). "
                    "A run on another board needs its own (S2f: gnss_fix, gnss1_fix), or it overwrites the release "
                    "candidate's and shares its scratch directory; strip_analyse --suffix reads it. No '_p' in it.")
    ap.add_argument("--f0", type=float, default=None, help="the pulse's centre, Hz (em_region.PULSE, default 6 GHz). "
                    "P30's excitation 9 is judged at L1 below -95 dB: use --f0 1.6e9 --fc 1.5e9 --end-crit 1e-6 and a "
                    "tag of its own (the pulse covers 0.1-3.1 GHz only), as S2g's p30_diag runs")
    ap.add_argument("--fc", type=float, default=None, help="the pulse's 20 dB half-width, Hz")
    ap.add_argument("--end-crit", type=float, default=1e-5, help="openEMS's energy end criterion (1e-5: -50 dB)")
    ap.add_argument("--fband", type=float, nargs=3, default=None, metavar=("LO", "HI", "STEP"),
                    help="(pod agent 24) the frequencies the ports are evaluated at, Hz (default 0.05-12 GHz in 25 MHz "
                         "steps): e.g. 1.0e9 1.8e9 2.5e6 for the GNSS band's continuous sweep (with --f0 1.6e9 --fc 1.5e9)")
    ap.add_argument("--short", nargs="*", default=[], help="S2h: extra pad-to-pad PEC shorts, REF.PAD:REF.PAD (a "
                    "decoupling capacitor at RF, as em_region's shorts; the two pads should face each other)")
    ap.add_argument("--nb7", nargs="*", default=[], help="S2h: NB7V52M refs (U?10, U?01) whose internal 50 ohm input "
                    "terminations (D-VTD 2-1, D-bar-VTD-bar 3-4, CLK-VTCLK 6-5, CLK-bar 7-8, R-VTR 14-13, R-bar 15-16; "
                    "data sheet's pin table) go in as lumped 50 ohm pad to pad, where both pads are on different nets")
    ap.add_argument("--rl", nargs="*", default=[], help="S2h: a decoupling capacitor's impedance at RF, pad to pad, as "
                    "REF.PAD:REF.PAD=R_ohm,L_nH (100 pF: 1,0.5; 100 nF: 0.02,0.4); its pads leave the terms. Below "
                    "0.5 ohm it goes in as a PEC short (a near-lossless series L can make the run unstable)")
    ap.add_argument("--dump", action="store_true", help="S2h: E-field maps at L1 on p30_diag's four planes, kept in "
                    "build/em_runs/p30_dumps/<tag>_p30_E_<plane>.h5 (p30_diag --fieldmap-tag reads them)")
    ap.add_argument("--ports", nargs="*", default=[], metavar="REF.PAD", help="S5 (the pod's gnss / gnss1): more ports "
                    "after the model's ten, numbered 11 on: P30 from the sampler's outputs is U?10.11 U?10.10 (Q, Q-bar) "
                    "and the RX pair at the mux, U?11.4 U?11.3 (strategy review A, finding A6)")
    ap.add_argument("--drop-nets", nargs="*", default=[], metavar="NET", help="(pod agent 24, 2026-12-12) a diagnostic: "
                    "these nets' tracks, vias and zone fills left out of the model (their pads stay); a name or its "
                    "last path part")
    ap.add_argument("--keep-nets", nargs="*", default=[], metavar="PATTERN", help="(pod agent 24, 2026-12-12) the "
                    "bracket diagnostic: every net's tracks, vias and zone fills left out of the model (their pads stay) "
                    "but GND's and the nets matching a PATTERN: an fnmatch pattern on the name or its last path part, or "
                    "own:REGEX, a net whose every pad is on a part whose reference matches REGEX (own:^[A-Z]+8[0-9][0-9]$)")
    ap.add_argument("--terms", nargs="*", default=[], metavar="REF.PAD", help="S5: more pads ended in 50 ohm (the mux's "
                    "inputs U?11.15 U?11.14, which the models leave open)")
    ap.add_argument("--seam", action="store_true", help="S5 (gnss): the cans as clip-mounted cans, p30_diag.seam_cans "
                    "(each wall one cell off F.Cu, touching at its clips; S2g's variant c on any board)")
    a = ap.parse_args()
    if a.f0:
        ER.PULSE = (a.f0, a.fc or a.f0)
    if a.tag and "_p" in a.tag:
        sys.exit("strip_iso: a tag may not contain '_p' (strip_analyse splits the excitation off at it)")
    if a.board:
        BOARD = os.path.abspath(a.board)
    xp, xt = ([tuple(q.split(".", 1)) for q in v] for v in (a.ports, a.terms))
    if (xp or xt) and a.model not in ("gnss", "gnss1") and not (a.model in ("gnss_r10", "gnss1_r10") and not xp):
        sys.exit("strip_iso: --ports and --terms are the pod's gnss / gnss1 models' (the ECP5's take extra_ports; "
                 "gnss_r10 / gnss1_r10 take --terms, 2026-12-12)")
    R, meta = {"gnss": lambda: gnss(extra_ports=xp, extra_terms=xt) if (xp or xt) else gnss(),
               "gnss1": lambda: gnss1(extra_ports=xp, extra_terms=xt) if (xp or xt) else gnss1(), "fanout": fanout,
               "gnss_e5": lambda: gnss_e5(0),
               "gnss1_e5": lambda: gnss_e5(1), "gnss_e5x": lambda: gnss_e5x(0), "gnss1_e5x": lambda: gnss_e5x(1),
               "gnss_r10": lambda: gnss_r10(0, extra_terms=xt), "gnss1_r10": lambda: gnss_r10(1, extra_terms=xt)}[a.model]()
    if a.drop_nets:          # (pod agent 24, 2026-12-12, revision 10's f5: which floating net bridges TX1 to the pod line)
        dn = set(a.drop_nets)
        nb = {k: len(R.B[k]) for k in ("segs", "vias", "fills")}
        for k in nb:
            R.B[k] = [q for q in R.B[k] if not (q.get("net", "") in dn or q.get("net", "").split("/")[-1] in dn)]
        R.shapes = R._collect()
        meta["drop_nets"] = sorted(dn)
        meta["dropped"] = {k: nb[k] - len(R.B[k]) for k in nb}
        print("drop-nets %s: %s left out" % (" ".join(sorted(dn)), meta["dropped"]), flush=True)
    if a.keep_nets:          # (pod agent 24, 2026-12-12, revision 10's f5: the bracket, every floating net out at once)
        import fnmatch
        pats = [q for q in a.keep_nets if not q.startswith("own:")]
        owns = [re.compile(q[4:]) for q in a.keep_nets if q.startswith("own:")]
        refs = {}
        for (ref, num), p in R.B["pads"].items():
            refs.setdefault(p["net"], set()).add(ref)

        def _keep(n):
            if n.split("/")[-1] == "GND" or any(fnmatch.fnmatchcase(n, q) or fnmatch.fnmatchcase(n.split("/")[-1], q)
                                                 for q in pats):
                return True
            r = refs.get(n, ())
            return bool(r) and any(all(o.search(q) for q in r) for o in owns)
        nb = {k: len(R.B[k]) for k in ("segs", "vias", "fills")}
        kept = sorted({q.get("net", "") for k in nb for q in R.B[k] if _keep(q.get("net", ""))})
        for k in nb:
            R.B[k] = [q for q in R.B[k] if _keep(q.get("net", ""))]
        R.shapes = R._collect()
        meta["keep_nets"] = sorted(a.keep_nets)
        meta["kept"] = [n.split("/")[-1] for n in kept]
        meta["dropped"] = {k: nb[k] - len(R.B[k]) for k in nb}
        print("keep-nets %s: kept %s; %s left out" % (" ".join(a.keep_nets), " ".join(meta["kept"]), meta["dropped"]),
              flush=True)
    R.elements = []
    NB7_PAIRS = (("2", "1"), ("3", "4"), ("6", "5"), ("7", "8"), ("14", "13"), ("15", "16"))
    for ref in a.nb7:
        for pa, pb in NB7_PAIRS:
            ka, kb = (ref, pa), (ref, pb)
            P_ = R.B["pads"]
            if ka in P_ and kb in P_ and P_[ka]["net"] != P_[kb]["net"]:
                R.elements.append((ka, kb, 50.0, 0.0))
    for sp in a.rl:
        pads_, val = sp.split("=")
        ka, kb = (tuple(q.split(".", 1)) for q in pads_.split(":"))
        rv, lv = (float(q) for q in val.split(","))
        R.terms = [t for t in R.terms if tuple(t[:2]) not in (ka, kb)]
        if rv < 0.5 and lv > 0:
            # a near-lossless series L went unstable on the pod's mesh (S2h, gnssL1fixN, 2026-11-27: the energy fell to
            # -55 dB at 16k steps, then grew 10x every 5k steps); a 100 nF at L1 (j4 ohm) goes in as a PEC short instead
            R.shorts.append((ka, kb))
            print("rl %s: R %.2g ohm < 0.5, a PEC short instead of R + L (stability)" % (sp, rv), flush=True)
            continue
        R.elements.append((ka, kb, rv, lv * 1e-9))
    if R.elements:
        print("elements:", [("%s.%s" % e[0], "%s.%s" % e[1], e[2], e[3]) for e in R.elements], flush=True)
        meta["elements"] = [["%s.%s" % e[0], "%s.%s" % e[1], e[2], e[3]] for e in R.elements]
    for sp in a.short:
        ka, kb = (tuple(q.split(".", 1)) for q in sp.split(":"))
        R.shorts.append((ka, kb))
        print("short:", ka, kb, flush=True)
    print(json.dumps(meta, default=str)[:700], flush=True)
    if a.dump:
        import p30_diag as PD
        orig = R.build

        def build(CSX, FDTD, excite):
            ports, info = orig(CSX, FDTD, excite)
            g = CSX.GetGrid()
            xl, yl = g.GetLines("x"), g.GetLines("y")
            for name, z in PD.dump_planes(R.Z).items():
                CSX.AddDump("p30_E_" + name, dump_type=10, dump_mode=0, file_type=1, frequency=[PD.DUMP_F]).AddBox(
                    [xl[0], yl[0], z], [xl[-1], yl[-1], z])
            info.update(dump_f=PD.DUMP_F, dump_planes=PD.dump_planes(R.Z))
            return ports, info
        R.build = build
        PD.keep_dumps(a.tag or a.model)
    if a.seam:
        if a.model != "gnss":
            sys.exit("strip_iso: --seam is lane 0's (p30_diag.seam_cans reads the SH7xx clips)")
        import p30_diag as PD
        PD.seam_cans(R, a.tag or a.model)
    for k in a.excite:
        fr = np.arange(a.fband[0], a.fband[1] + 1.0, a.fband[2]) if a.fband else None
        r = R.run(excite=k, threads=a.threads, tag=a.tag or a.model, setup_only=a.setup_only, end_crit=a.end_crit, f=fr)
        print(r if not a.setup_only else json.dumps(r[0])[:500], flush=True)
