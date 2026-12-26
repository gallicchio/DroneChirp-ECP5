#!/usr/bin/env python3
"""pair_skew.py - the intra-pair skew of every differential clock and data pair on the pod, as routed
(docs/SIMULATION_PLAN.md section 2, items 3-4; rule S2-4 in section 5: at most 2 % of the period or UI).

Each leg is followed from its driver's pin to its receiver's pin through its series parts (AC blocks, the loopback
taps' resistors) with sim/net_path.py, piece by piece on its own layer.  Delay per mm:
- F.Cu and B.Cu (0.2 mm lines over 0.2104 mm of 7628, solder mask, the pour 0.35 mm off): eps_eff 3.15, from S1's
  2D field solves (2026-11-26; 3.45 until then); 3.00-3.30 as the range;
- In2 and In3 (stripline in 7628): eps_eff = er = 4.4 at GHz (JLCPCB; 4.2-4.7 as the range);
- a via: its barrel between the two layers it joins, at er 4.4 (em_region.Z's plane heights);
- a series part: its pad-to-pad pitch at the outer eps_eff (the same parts on both legs, so it cancels).
Both legs of a pair share the board's eps_eff, so the skew's range comes from the outer/inner split only.

Through the RX muxes (S2's eye note, 2026-11-26): the loopback and sampler-output pairs and the RX pair after the mux
are one path into the GTP, so each sum (THROUGH) is checked against the same limit as a pair.

The uncoupled column (2026-12-09; docs/RC3_PLAN.md section 3 item 7): each leg's copper not beside its partner (the
coupling test of the delay above), its total and its longest stretch, with a summary line counting the pairs whose
longest stretch is over the board's planned target (UNCOUPLED_TARGET; the pod 1.5 mm).  Reported, never gated.

    python3 sim/pair_skew.py [--board PCB] [--out JSON] [--gate]         (the board: default hardware/<this repo>.kicad_pcb)
Writes build/pair_skew.json (and build/pair_skew.txt) and prints the table.  --gate exits 1 when any pair or sum is over
its limit, a leg cannot be followed, a pad on a leg's nets is joined to nothing (UNJOINED: a pull-down or tap off its
leg), or nothing was measured: mfg/make_release.py runs it on the board it releases, and gen/tune.py matches the legs
by the same measurement (one tool, so the two cannot disagree).  The eps_eff figures are sim/rf_lines.py's
(EEFF_OUTER, EEFF_INNER and their ranges).  The pair lists are per board (PAIRS_BY_BOARD, keyed by the repository's
name); a board with none fails the gate.
"""
import argparse
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import em_region as ER          # noqa: E402
import net_path as NP           # noqa: E402
import rf_lines as RL           # noqa: E402

C = RL.C_MM_PS                  # mm/ps
EOUT, EOUT_RANGE = RL.EEFF_OUTER, RL.EEFF_OUTER_RANGE
EIN, EIN_RANGE = RL.EEFF_INNER, RL.EEFF_INNER_RANGE
OUTER = RL.OUTER_LAYERS
# The default board is this repository's own.  Until 2026-12-01 (S5) it was build/tx_path_12g_board.kicad_pcb,
# tx_path_12g.py's working copy, which nothing refreshed: on the pod a copy from 2026-11-25 (17 rows failing where
# RC2.1 has none), on the ECP5 no file at all.  clock_paths, serdes_eye, gnss_chain and p28_options take theirs from here.
BOARD = os.path.join(ROOT, "hardware", os.path.basename(ROOT) + ".kicad_pcb")
OUT = os.path.join(ROOT, "build", "pair_skew.json")

# name, kind, frequency (Hz; a data pair: its bit rate), P leg, N leg; a leg: (first net, start ref, [series refs], end ref)
PAIRS = [
    ("TX clock, lane 0 (ADCLK944 Q0 to U201 CLK)", "clock", 3.75e9,
     ("CLK_Q0P", "U103", ["C203"], "U201"), ("Net-(U103-Q0_N)", "U103", ["C204"], "U201")),
    ("TX clock, lane 1 (Q2 to U301 CLK)", "clock", 3.75e9,
     ("CLK_Q2P", "U103", ["C303"], "U301"), ("Net-(U103-Q2_N)", "U103", ["C304"], "U301")),
    ("sampler clock, lane 0 (Q1 to U710 CLK)", "clock", 3.75e9,
     ("CLK_S0_P", "U103", ["C723"], "U710"), ("CLK_S0_N", "U103", ["C724"], "U710")),
    ("sampler clock, lane 1 (Q3 to U810 CLK)", "clock", 3.75e9,
     ("CLK_S1_P", "U103", ["C823"], "U810"), ("CLK_S1_N", "U103", ["C824"], "U810")),
    ("PLL RFoutA to ADCLK944 CLK", "clock", 3.75e9,
     ("Net-(U102-RFoutAP)", "U102", ["C123"], "U103"), ("Net-(U102-RFoutAM)", "U102", ["C124"], "U103")),
    ("PLL RFoutB to LMK1D1204 IN0", "clock", 117.1875e6,
     ("Net-(U102-RFoutBP)", "U102", ["C130"], "U104"), ("Net-(U102-RFoutBM)", "U102", ["C131"], "U104")),
    ("REFCLK (LMK1D1204 OUT0 to J1)", "clock", 117.1875e6,
     ("Net-(U104-OUT0_P)", "U104", ["C135"], "J1"), ("Net-(U104-OUT0_N)", "U104", ["C136"], "J1")),
    ("P2C_CLK (OUT1 to J1)", "clock", 117.1875e6,
     ("Net-(U104-OUT1_P)", "U104", ["C137"], "J1"), ("Net-(U104-OUT1_N)", "U104", ["C138"], "J1")),
    ("REFCLK2 (OUT2 to its test jack, N to its 49.9 ohm)", "clock", 117.1875e6,
     ("REFCLK2_P", "U104", ["C151"], "J104"), ("REFCLK2_N", "U104", ["C152"], "R142")),
    ("reference squarer to PLL OSCin (200 MHz, the top of REF IN's range)", "clock", 200e6,
     ("SQ_P", "U101", ["C105"], "U102"), ("SQ_N", "U101", ["C106"], "U102")),
    ("REF_OUT2 to the LVDS receiver (200 MHz)", "clock", 200e6,
     ("REF_OUT2P", "U101", [], "U105"), ("REF_OUT2N", "U101", [], "U105")),
    ("GTP TX0 (J1 to U201 D)", "data", 3.75e9,
     ("TX0_P", "J1", ["C202"], "U201"), ("TX0_N", "J1", ["C201"], "U201")),     # (P/N swapped at the DC blocks, 2026-11-26)
    ("GTP TX1 (J1 to U301 D)", "data", 3.75e9,
     ("TX1_P", "J1", ["C302"], "U301"), ("TX1_N", "J1", ["C301"], "U301")),     # (P/N swapped at the DC blocks)
    ("GTP RX0 (mux U711 to J1)", "data", 3.75e9,
     ("RX0_P", "U711", [], "J1"), ("RX0_N", "U711", [], "J1")),
    ("GTP RX1 (mux U811 to J1)", "data", 3.75e9,
     ("RX1_P", "U811", [], "J1"), ("RX1_N", "U811", [], "J1")),
    # (P28 option Y, 2026-11-26, the pod fix agent 2: each loopback tap reaches its RX mux through its own switch
    # U712 / U812, A to B; the pod's U?12 carries P on its n pins, which the follower does not see: nets, not pins)
    ("loopback, lane 0 (U201 Q to tap switch U712)", "data", 3.75e9,
     ("FFQ_A", "U201", ["R205", "C208"], "U712"), ("FFQB_A", "U201", ["R206", "C210"], "U712")),
    ("loopback, lane 1 (U301 Q to tap switch U812)", "data", 3.75e9,
     ("FFQ_B", "U301", ["R305", "C308"], "U812"), ("FFQB_B", "U301", ["R306", "C310"], "U812")),
    ("loop line, lane 0 (U712 B0 to mux U711 B0)", "data", 3.75e9,
     ("LOOP0_P", "U712", [], "U711"), ("LOOP0_N", "U712", [], "U711")),
    ("loop line, lane 1 (U812 B0 to mux U811 B0)", "data", 3.75e9,
     ("LOOP1_P", "U812", [], "U811"), ("LOOP1_N", "U812", [], "U811")),
    ("sampler 0 output to mux U711", "data", 3.75e9,
     ("G0_Q", "U710", ["C730"], "U711"), ("G0_QB", "U710", ["C731"], "U711")),
    ("sampler 1 output to mux U811", "data", 3.75e9,
     ("G1_Q", "U810", ["C830"], "U811"), ("G1_QB", "U810", ["C831"], "U811")),
    ("TX flip-flop A legs (U201 Q to the balun)", "data", 3.75e9,
     ("FFQ_A", "U201", ["C209"], "T201"), ("FFQB_A", "U201", ["C211"], "T201")),
    ("TX flip-flop B legs (U301 Q to the balun)", "data", 3.75e9,
     ("FFQ_B", "U301", ["C309"], "T301"), ("FFQB_B", "U301", ["C311"], "T301")),
]


ZPL = None                 # (P31; S4) the loaded board's planes on an eight-layer board (extract_rf zplanes); else ER.Z


class Board:
    def __init__(self, path=BOARD):
        global ZPL
        self.N = NP.NetPaths(path)
        self.B = self.N.B
        ZPL = self.B.get("zplanes")
        self.full = {}
        for n in self.N.by_net:
            self.full.setdefault(n.split("/")[-1], n)

    def pad_on(self, ref, net):
        ks = [k for k in self.N.by_net[net]["pads"] if k[0] == ref]
        if not ks:
            raise ValueError("%s has no pad on %s" % (ref, net))
        return ks[0]

    def other(self, key):
        return next(k for k in self.B["pads"] if k[0] == key[0] and k != key)

    def hop(self, net, pa, pb):
        """net_path's path from pa to pb, with the net's other pads that no copper joins to it ("unjoined": a leg can be
        followed while its pull-down hangs off nothing, as CLK_S1_P's R1407 did in every ECP5 route to 2026-11-26)."""
        p = self.N.path(net, pa, pb)
        on = {tuple(pa), tuple(pb)} | {tuple(b["pad"]) for b in p["branches"]}
        return dict(p, net=net.split("/")[-1], unjoined=sorted("%s.%s" % k for k in self.N.by_net[net]["pads"]
                                                                 if tuple(k) not in on))

    def pair(self, p_spec, n_spec):
        """Both legs (leg), each line piece given "coupled_mm": its length at the pair gap beside the other leg (S2h,
        2026-11-27: the models had taken every leg alone, so a coupled pair counted as about 107 ohm on In2/In3, where
        Layout agent 9's 2D solves give 82-87 ohm)."""
        hp, hn = self.leg(p_spec), self.leg(n_spec)
        couple(hp, hn)
        if ANNOTATE:                             # (S5) tools/pair_planes.Scan.annotate: each piece's "runs"
            ANNOTATE(hp)
            ANNOTATE(hn)
        return hp, hn

    def leg(self, spec):
        net0, start, series, end = spec
        net = self.full[net0]
        cur = self.pad_on(start, net)
        hops = []
        for ref in series:
            tgt = self.pad_on(ref, net)
            hops.append(self.hop(net, cur, tgt))
            p, q = self.B["pads"][tgt], self.B["pads"][self.other(tgt)]
            hops.append(dict(part=ref, value=self.B["fps"][ref]["value"], pitch_mm=math.hypot(p["x"] - q["x"], p["y"] - q["y"])))
            cur = self.other(tgt)
            net = self.B["pads"][cur]["net"]
        if end is None:                          # every leg ends at its receiver, named (2026-11-26: the farthest
            raise ValueError("%s: no receiver named" % net0)     # pad had been taken, not always the receiver)
        hops.append(self.hop(net, cur, self.pad_on(end, net)))
        return hops


ANNOTATE = None          # (S5, 2026-12-01) set by clock_paths.use_planes: marks pair copper with no plane next to it
PAIR_GAP_MAX = 0.20      # mm, edge to edge: a leg this close to its partner, parallel, is a coupled pair (0.15 laid)
EOUT_ODD = 3.0           # the outer coupled pair's odd mode (em_lib pair_w0.2_g0.15_p0.35_m1: 3.0-3.08 at 1-6 GHz)


def _segs(hops):
    out = {}
    for h in hops:
        for q in h.get("pieces", []):
            if not q.get("via"):
                for a, b, lo in q.get("segs", []):
                    out.setdefault(q["layer"], []).append((a, b, q["w_mm"]))
    return out


def _coupled(a, b, lo, w, others, gap_max=PAIR_GAP_MAX):
    L = math.dist(a, b)
    if L < 1e-6:
        return 0.0
    ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
    tot = 0.0
    for c, d, w2 in others:
        M = math.dist(c, d)
        if M < 1e-6 or abs(ux * (d[0] - c[0]) / M + uy * (d[1] - c[1]) / M) < 0.996:
            continue
        if abs((c[0] - a[0]) * -uy + (c[1] - a[1]) * ux) - (w + w2) / 2 > gap_max:
            continue
        p0, p1 = (c[0] - a[0]) * ux + (c[1] - a[1]) * uy, (d[0] - a[0]) * ux + (d[1] - a[1]) * uy
        tot += max(0.0, min(L, max(p0, p1)) - max(0.0, min(p0, p1)))
    return min(tot, L) * (lo / L)                    # the share outside the pads


def couple(hp, hn):
    """Set each line piece's "coupled_mm" on both legs (in place)."""
    for mine, other in ((hp, hn), (hn, hp)):
        o = _segs(other)
        for h in mine:
            for q in h.get("pieces", []):
                if not q.get("via"):
                    q["coupled_mm"] = round(min(q["len_mm"], sum(_coupled(a, b, lo, q["w_mm"], o.get(q["layer"], []))
                                                                 for a, b, lo in q.get("segs", []))), 4)


# The uncoupled column (helper to Pod layout agent 20, 2026-12-09; docs/RC3_PLAN.md section 3 item 7, "Uncoupled
# stretches": planned copper "Lanes coupled pad to pad; breakouts under 1.5 mm a leg", gate "pair_skew's uncoupled
# column"; section 9 row 30).  Each leg's copper outside the pads that does not run beside its partner by _coupled's own
# test (same layer, within 5 deg of parallel, PAIR_GAP_MAX edge to edge): its total, and its stretches, each a run of
# such copper along the leg from where coupling stops to where it starts again (a via inside a run does not end it; a pad,
# the leg's ends and its series parts' pads, does).  Reported, not gated: the plan's gate column names the column and no
# limit, and its 1.5 mm is the planned copper's target (as item 8's 1 mm and 2 mm anchors are targets beside the 3 mm
# gate; section 9 note 3: tightening is a ruling).  Each board's target, where its plan gives one, is counted against
# each leg's longest stretch in the summary line; the ECP5 board's plan names none.
UNCOUPLED_TARGET = {"DroneChirp-TXR": 1.5}       # mm a leg, a stretch (RC3_PLAN section 3 item 7): reported


def _coupled_spans(a, b, w, others, gap_max=PAIR_GAP_MAX):
    """The parts of the segment a-b beside the other leg, by _coupled's test: merged [t0, t1] (mm along a-b)."""
    L = math.dist(a, b)
    if L < 1e-6:
        return []
    ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
    iv = []
    for c, d, w2 in others:
        M = math.dist(c, d)
        if M < 1e-6 or abs(ux * (d[0] - c[0]) / M + uy * (d[1] - c[1]) / M) < 0.996:
            continue
        if abs((c[0] - a[0]) * -uy + (c[1] - a[1]) * ux) - (w + w2) / 2 > gap_max:
            continue
        p0, p1 = (c[0] - a[0]) * ux + (c[1] - a[1]) * uy, (d[0] - a[0]) * ux + (d[1] - a[1]) * uy
        t0, t1 = max(0.0, min(p0, p1)), min(L, max(p0, p1))
        if t1 > t0:
            iv.append([t0, t1])
    iv.sort()
    out = []
    for s, e in iv:
        if out and s <= out[-1][1] + 1e-6:
            out[-1][1] = max(out[-1][1], e)
        else:
            out.append([s, e])
    return out


def uncoupled(mine, other, origin=(0.0, 0.0)):
    """One leg's uncoupled copper against its partner leg: (total mm, [stretches]), each stretch a dict of its length
    (mm), the layers it runs on and where it starts (x, y: board mm, the pads' frame less `origin`, the outline's
    corner).  A segment's share inside a
    pad (len_mm's "outside the pads" against its centre-line) is taken off its pad end: the first segment of a hop
    starts in a pad, the last ends in one; a segment between (a T-joined pad) loses half at each end."""
    o = _segs(other)
    runs, cur = [], None

    def close():
        nonlocal cur
        if cur and cur["mm"] > 1e-3:
            runs.append(dict(mm=round(cur["mm"], 3), layers=sorted(cur["layers"]), at=cur["at"]))
        cur = None

    def add(mm, layer, xy):
        nonlocal cur
        if mm <= 1e-6:
            return
        if cur is None:
            cur = dict(mm=0.0, layers=set(), at=(round(xy[0] - origin[0], 2), round(xy[1] - origin[1], 2)))
        cur["mm"] += mm
        cur["layers"].add(layer)

    for h in mine:
        if "part" in h:
            close()
            continue
        segs = [[q, tuple(s)] for q in h.get("pieces", []) if not q.get("via") for s in q.get("segs", [])]
        for k, s in enumerate(segs):                # net_path keeps each track's own end order: turn each the way
            a, b, lo = s[1]                         # the leg runs (from the joint with the one before, or the next)
            if k:
                pe = segs[k - 1][1][1]
                rev = math.dist(b, pe) < math.dist(a, pe)
            elif len(segs) > 1:
                na, nb = segs[1][1][0], segs[1][1][1]
                rev = min(math.dist(a, na), math.dist(a, nb)) < min(math.dist(b, na), math.dist(b, nb))
            else:
                rev = False
            if rev:
                s[1] = (b, a, lo)
        for k, (q, (a, b, lo)) in enumerate(segs):
            L = math.dist(a, b)
            if L < 1e-6:
                continue
            pad = max(0.0, L - lo)
            lo_t, hi_t = (pad, L) if k == 0 and len(segs) > 1 else (0.0, L - pad) if k == len(segs) - 1 and k > 0 \
                else (pad / 2, L - pad / 2)
            if hi_t <= lo_t:
                continue
            ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
            pos = lo_t
            for s, e in _coupled_spans(a, b, q["w_mm"], o.get(q["layer"], [])):
                s, e = max(s, lo_t), min(e, hi_t)
                if e <= s:
                    continue
                add(s - pos, q["layer"], (a[0] + ux * pos, a[1] + uy * pos))
                close()
                pos = e
            add(hi_t - pos, q["layer"], (a[0] + ux * pos, a[1] + uy * pos))
        close()                                     # a hop ends at a pad
    return round(sum(r["mm"] for r in runs), 3), runs


def delay(hops, eout=EOUT, ein=EIN):
    """ps; and the copper by layer (mm), the vias."""
    t, by, nv = 0.0, {}, 0
    for h in hops:
        if "part" in h:
            t += h["pitch_mm"] * math.sqrt(eout) / C
            continue
        for q in h["pieces"]:
            if q.get("via"):
                nv += 1
                Z = ZPL or ER.Z
                t += abs(Z[q["layers"][0]] - Z[q["layers"][1]]) * math.sqrt(ein) / C
                continue
            e = eout if q["layer"] in OUTER else ein
            c = q.get("coupled_mm", 0.0) if q["layer"] in OUTER else 0.0   # S2h: inner (stripline): odd eeff = line's
            t += (q["len_mm"] - c) * math.sqrt(e) / C + c * math.sqrt(EOUT_ODD * eout / EOUT) / C
            by[q["layer"]] = by.get(q["layer"], 0.0) + float(q["len_mm"])
    return t, {k: round(v, 2) for k, v in by.items()}, nv


# DroneChirp-ECP5's pairs (the pair-skew helper, 2026-11-26, from hardware/checks/netlist.net): the same RF block as the
# pod's at 5 GHz (LMX2572 RFoutA to the ADCLK944 U103; Q0/Q2 to the flip-flops, Q1 to the second fan-out U1401 that
# clocks the GNSS samplers U710/U810 and the monitor sampler U1403), the ECP5-5G's DCU lanes at 5 Gb/s in place of the
# GTPs (TX0/TX1 to the flip-flops' D, TX2 to its two MMCX jacks, RX0/RX1 from the muxes, RX2 from the monitor sampler),
# the reference buffer U104's 312.5 MHz outputs (REFCLK, REFCLK1, P2C_CLK; OUT2 into its 100 ohm R123, the test jack's
# tap), the delay line's legs (RFoutB to U105, U105 to U104 IN0) at 312.5 MHz, and the squarer U101's two LVPECL outputs
# (OSCin, REF_MON) at REF IN's 200 MHz top, as the pod's.  Not pairs at their loads, so not listed: CLK_MON (U103 Q3:
# P to the clock detector U1405, N to the test jack J1403), the monitor sampler's D input (single-ended from the switch
# U1402; D_N on C1417 to ground), the FFQ test taps (R1441/R1442, single-ended), MDI0-3 and USB (not LVDS/CML)
ECP5_PAIRS = [
    ("PLL RFoutA to ADCLK944 U103 CLK", "clock", 5e9,
     ("Net-(U102-RFoutAP)", "U102", ["C123"], "U103"), ("Net-(U102-RFoutAM)", "U102", ["C124"], "U103")),
    ("TX clock, lane 0 (U103 Q0 to U201 CLK)", "clock", 5e9,
     ("Net-(U103-Q0)", "U103", ["C203"], "U201"), ("Net-(U103-Q0_N)", "U103", ["C204"], "U201")),
    ("TX clock, lane 1 (U103 Q2 to U301 CLK)", "clock", 5e9,
     ("Net-(U103-Q2)", "U103", ["C303"], "U301"), ("Net-(U103-Q2_N)", "U103", ["C304"], "U301")),
    ("CLK_FO2 (U103 Q1 to the second fan-out U1401)", "clock", 5e9,
     ("CLK_FO2_P", "U103", ["C1405"], "U1401"), ("CLK_FO2_N", "U103", ["C1406"], "U1401")),
    ("sampler clock, lane 0 (U1401 Q0 to U710 CLK)", "clock", 5e9,
     ("CLK_S0_P", "U1401", ["C723"], "U710"), ("CLK_S0_N", "U1401", ["C724"], "U710")),
    ("sampler clock, lane 1 (U1401 Q1 to U810 CLK)", "clock", 5e9,
     ("CLK_S1_P", "U1401", ["C823"], "U810"), ("CLK_S1_N", "U1401", ["C824"], "U810")),
    ("CLK_SM (U1401 Q2 to the monitor sampler U1403 CLK)", "clock", 5e9,
     ("CLK_SM_P", "U1401", ["C1422"], "U1403"), ("CLK_SM_N", "U1401", ["C1421"], "U1403")),   # (rp8: swapped at the blocks)
    ("RFoutB to the delay line U105 IN", "clock", 312.5e6,
     ("RFOUTB_P", "U102", ["C150"], "U105"), ("RFOUTB_N", "U102", ["C151"], "U105")),
    ("delay line U105 Q to the reference buffer U104 IN0", "clock", 312.5e6,
     ("DLY_OUT_P", "U105", ["C130"], "U104"), ("DLY_OUT_N", "U105", ["C131"], "U104")),
    ("REFCLK (U104 OUT0 to DCU0 REFCLK Y11/Y12)", "clock", 312.5e6,
     ("Net-(U104-OUT0_P)", "U104", ["C135"], "U1001"), ("Net-(U104-OUT0_N)", "U104", ["C136"], "U1001")),
    ("REFCLK1 (U104 OUT3 to DCU1 REFCLK Y19/W20)", "clock", 312.5e6,
     ("Net-(U104-OUT3_P)", "U104", ["C139"], "U1001"), ("Net-(U104-OUT3_N)", "U104", ["C140"], "U1001")),
    ("P2C_CLK (U104 OUT1 to PCLKT6_1 G2/F1)", "clock", 312.5e6,
     ("Net-(U104-OUT1_P)", "U104", ["C137"], "U1001"), ("Net-(U104-OUT1_N)", "U104", ["C138"], "U1001")),
    ("REFCLK test output (U104 OUT2 into its 100 ohm R123)", "clock", 312.5e6,
     ("REFBUF_OUT2_P", "U104", [], "R123"), ("Net-(U104-OUT2_N)", "U104", [], "R123")),
    ("reference squarer U101 OUT1 to PLL OSCin (200 MHz, the top of REF IN's range)", "clock", 200e6,
     ("SQ_P", "U101", ["C105"], "U102"), ("SQ_N", "U101", ["C106"], "U102")),
    ("REF_MON (U101 OUT2 to the FPGA's PCLK pair, 200 MHz)", "clock", 200e6,     # (L20/M20 since the 02:00 re-plan)
     ("SQ2_P", "U101", ["C1425"], "U1001"), ("SQ2_N", "U101", ["C1426"], "U1001")),
    ("DCU0 TX0 (U1001 W4/W5 to U201 D)", "data", 5e9,
     ("TX0_P", "U1001", ["C202"], "U201"), ("TX0_N", "U1001", ["C201"], "U201")),   # (rp8: swapped at the blocks)
    ("DCU0 TX1 (U1001 W8/W9 to U301 D)", "data", 5e9,
     ("TX1_P", "U1001", ["C302"], "U301"), ("TX1_N", "U1001", ["C301"], "U301")),   # (rp8: swapped at the blocks)
    ("DCU1 TX2 (U1001 W13/W14 to MMCX J1003/J1004)", "data", 5e9,
     ("TX2_P", "U1001", ["C1002"], "J1003"), ("TX2_N", "U1001", ["C1003"], "J1004")),
    ("DCU0 RX0 (mux U711 A0 to U1001 Y5/Y6)", "data", 5e9,
     ("G0_MUX_P", "U711", ["C734"], "U1001"), ("G0_MUX_N", "U711", ["C735"], "U1001")),
    ("DCU0 RX1 (mux U811 A0 to U1001 Y7/Y8)", "data", 5e9,
     ("G1_MUX_P", "U811", ["C834"], "U1001"), ("G1_MUX_N", "U811", ["C835"], "U1001")),
    ("DCU1 RX2 (monitor sampler U1403 Q to U1001 Y14/Y15)", "data", 5e9,
     ("SM_Q", "U1403", ["C1423"], "U1001"), ("SM_QB", "U1403", ["C1424"], "U1001")),
    # (P28 option Y, the switch helper, 2026-11-26, as the pod's rows: each loopback tap reaches its RX mux through its
    # own switch U712 / U812, A to B; U?12's channel is wired P/N-swapped on this board too, which the follower does not
    # see: nets, not pins)
    ("loopback, lane 0 (U201 Q to tap switch U712)", "data", 5e9,
     ("FFQ_A", "U201", ["R205", "C208"], "U712"), ("FFQB_A", "U201", ["R206", "C210"], "U712")),
    ("loopback, lane 1 (U301 Q to tap switch U812)", "data", 5e9,
     ("FFQ_B", "U301", ["R305", "C308"], "U812"), ("FFQB_B", "U301", ["R306", "C310"], "U812")),
    ("loop line, lane 0 (U712 B0 to mux U711 B0)", "data", 5e9,
     ("LOOP0_P", "U712", [], "U711"), ("LOOP0_N", "U712", [], "U711")),
    ("loop line, lane 1 (U812 B0 to mux U811 B0)", "data", 5e9,
     ("LOOP1_P", "U812", [], "U811"), ("LOOP1_N", "U812", [], "U811")),
    ("sampler 0 output (U710 Q to mux U711 C0)", "data", 5e9,
     ("G0_Q", "U710", ["C730"], "U711"), ("G0_QB", "U710", ["C731"], "U711")),
    ("sampler 1 output (U810 Q to mux U811 C0)", "data", 5e9,
     ("G1_Q", "U810", ["C830"], "U811"), ("G1_QB", "U810", ["C831"], "U811")),
    ("TX flip-flop A legs (U201 Q to the balun T201)", "data", 5e9,
     ("FFQ_A", "U201", ["C209"], "T201"), ("FFQB_A", "U201", ["C211"], "T201")),
    ("TX flip-flop B legs (U301 Q to the balun T301)", "data", 5e9,
     ("FFQ_B", "U301", ["C309"], "T301"), ("FFQB_B", "U301", ["C311"], "T301")),
    ("injection, lane 0 (U201 Q through INJ0 to sampler U710 D)", "data", 5e9,
     ("FFQ_A", "U201", ["R284", "C725", "R713"], "U710"), ("FFQB_A", "U201", ["R285", "C726", "R714"], "U710")),
    ("injection, lane 1 (U301 Q through INJ1 to sampler U810 D)", "data", 5e9,
     ("FFQ_B", "U301", ["R384", "C825", "R813"], "U810"), ("FFQB_B", "U301", ["R385", "C826", "R814"], "U810")),
]
# the pod's pairs (above) and the ECP5 board's by each repository's name
PAIRS_BY_BOARD = {"DroneChirp-TXR": PAIRS, "DroneChirp-ECP5": ECP5_PAIRS}
# (Pod layout agent 11, 2026-12-01) the pod from netlist rc3_6 on has no squarer (U101 DNP on its land, the bypass links
# R143/R144 fitted; docs/review/DECISIONS.md "No squarer"): the OSCin pair runs from the links, and REF_OUT2 is no longer a
# pair (REF_OUT2P is fed from SQ_P through C153 and R149, REF_OUT2N is held at REF_MON_BIAS by R153).  A board with R149
# placed takes these rows instead of the two squarer rows.
POD_NO_SQUARER = {
    "reference squarer to PLL OSCin (200 MHz, the top of REF IN's range)":
        ("bypass links R143/R144 to PLL OSCin (200 MHz, the top of REF IN's range)", "clock", 200e6,
         ("SQ_P", "R143", ["C105"], "U102"), ("SQ_N", "R144", ["C106"], "U102")),
    "REF_OUT2 to the LVDS receiver (200 MHz)": None,
}


def pairs_for(board_name, bd):
    rows = PAIRS_BY_BOARD.get(board_name, [])
    if board_name == "DroneChirp-TXR" and any(k[0] == "R149" for k in bd.B["pads"]):
        rows = [POD_NO_SQUARER.get(r[0], r) for r in rows if POD_NO_SQUARER.get(r[0], r) is not None]
    return rows
# the paths into the GTP through each RX mux (the HD3SS3212 passes P to P): each sum's skew against the data limit
THROUGH = {"DroneChirp-TXR": [
    ("loopback 0 + RX0 (U201 Q to J1 through U712, U711)", "data", 3.75e9,
     ["loopback, lane 0 (U201 Q to tap switch U712)", "loop line, lane 0 (U712 B0 to mux U711 B0)",
      "GTP RX0 (mux U711 to J1)"]),
    ("loopback 1 + RX1 (U301 Q to J1 through U812, U811)", "data", 3.75e9,
     ["loopback, lane 1 (U301 Q to tap switch U812)", "loop line, lane 1 (U812 B0 to mux U811 B0)",
      "GTP RX1 (mux U811 to J1)"]),
    ("sampler 0 + RX0 (U710 Q to J1 through U711)", "data", 3.75e9,
     ["sampler 0 output to mux U711", "GTP RX0 (mux U711 to J1)"]),
    ("sampler 1 + RX1 (U810 Q to J1 through U811)", "data", 3.75e9,
     ["sampler 1 output to mux U811", "GTP RX1 (mux U811 to J1)"]),
], "DroneChirp-ECP5": [
    # the same two muxes into DCU0's RX0/RX1.  The DCU TX path (TX0/TX1 through C201-C302 to the flip-flops' D) and the
    # monitor path (U1403 Q through C1423/C1424 to RX2) pass only series DC blocks, which their pair entries follow,
    # so each is one entry above; the clock fan-outs U103/U1401 regenerate the edge (a skew in is not a skew out)
    ("loopback 0 + RX0 (U201 Q to U1001 Y5/Y6 through U712, U711)", "data", 5e9,
     ["loopback, lane 0 (U201 Q to tap switch U712)", "loop line, lane 0 (U712 B0 to mux U711 B0)",
      "DCU0 RX0 (mux U711 A0 to U1001 Y5/Y6)"]),
    ("loopback 1 + RX1 (U301 Q to U1001 Y7/Y8 through U812, U811)", "data", 5e9,
     ["loopback, lane 1 (U301 Q to tap switch U812)", "loop line, lane 1 (U812 B0 to mux U811 B0)",
      "DCU0 RX1 (mux U811 A0 to U1001 Y7/Y8)"]),
    ("sampler 0 + RX0 (U710 Q to U1001 Y5/Y6 through U711)", "data", 5e9,
     ["sampler 0 output (U710 Q to mux U711 C0)", "DCU0 RX0 (mux U711 A0 to U1001 Y5/Y6)"]),
    ("sampler 1 + RX1 (U810 Q to U1001 Y7/Y8 through U811)", "data", 5e9,
     ["sampler 1 output (U810 Q to mux U811 C0)", "DCU0 RX1 (mux U811 A0 to U1001 Y7/Y8)"]),
]}
BOARD_NAME = os.path.basename(ROOT)

# Lane match (2026-12-01; strategy review A, finding A1; DroneChirp-ECP5 Layout agent 11).  Both transmit flip-flops are
# clocked through one delay setting, so what must agree from lane to lane is each lane's data delay less its clock
# delay at its flip-flop (each the mean of its pair's two legs, on the copper, from the rows above).  Whatever the lanes
# differ by comes straight off the window the one delay setting can centre.  Per board: the limit, whether the row is
# gated, and each lane's (name, data row, clock row).  The limit is 5 ps of copper, 2.5 % of the ECP5's 200 ps UI; the
# parts' own lane-to-lane terms are on top of it and are not on the board's copper: the fan-out's output-to-output skew
# (ADCLK944: 15 ps maximum) and the transceiver's lane-to-lane output skew (measured on the bench; the data sheets bound
# it only for whole protocols).  The pod's row is gated from RC3 on (docs/RC3_PLAN.md D6, item 2): "ungated" names the
# revisions (the board's title-block rev) whose copper is frozen and released, reported only: RC2.1 measures 45.2 ps.
LANES = {"DroneChirp-TXR": dict(limit_ps=5.0, gate=True, ungated=("B RC2.1",), lanes=[
    ("lane 0", "GTP TX0 (J1 to U201 D)", "TX clock, lane 0 (ADCLK944 Q0 to U201 CLK)"),
    ("lane 1", "GTP TX1 (J1 to U301 D)", "TX clock, lane 1 (Q2 to U301 CLK)")]),
         "DroneChirp-ECP5": dict(limit_ps=5.0, gate=True, lanes=[
    ("lane 0", "DCU0 TX0 (U1001 W4/W5 to U201 D)", "TX clock, lane 0 (U103 Q0 to U201 CLK)"),
    ("lane 1", "DCU0 TX1 (U1001 W8/W9 to U301 D)", "TX clock, lane 1 (U103 Q2 to U301 CLK)")])}
LANE_ROW = "lane match (data minus clock at the flip-flops, lane to lane)"
# (2026-12-25, the coordinator)  What a flip-flop's eye needs is the PHASE at which its clock samples its data, so lanes that differ by whole bits
# are as good as equal ones, if somebody has said so: a whole bit nobody knows of plays one lane's pattern a bit late.  A board states it in its
# gen/board_info.py:
#   LANE_WHOLE_BITS = {"lane 0": 1}   lane 0's data less its clock is one bit longer than the other lanes'
#   LANE_CORNER_PS = 40.0             how far the difference may then leave the whole bits over the dielectric range (lanes a bit apart differ in
#                                     length, so their difference moves with the dielectric; it comes off the transceiver's own allowance)
# The stated bits are taken off before the limit is applied, never found by rounding: no statement, the wrong lane, the wrong sign or the wrong
# number fails, and so does a lane name that the table above does not have (--plant-lanes tries each).  A board that states nothing is held to
# limit_ps on both counts, as before.


def lane_statement(board_name):
    """(LANE_WHOLE_BITS, LANE_CORNER_PS) of this repository's gen/board_info.py; ({}, None) for another board or none stated."""
    if board_name != BOARD_NAME:
        return {}, None
    sys.path.insert(0, os.path.join(ROOT, "gen"))
    try:
        import board_info as BI
    except ImportError:
        return {}, None
    finally:
        sys.path.pop(0)
    return dict(getattr(BI, "LANE_WHOLE_BITS", None) or {}), getattr(BI, "LANE_CORNER_PS", None)


def find_pair(kind=None, p_net=None, start=None, end=None, board_name=None):
    """The one row of a board's PAIRS_BY_BOARD list (default this repo's) whose P leg matches: its net (p_net), its
    first part (start), its receiver (end; a str or a tuple of names), its kind ("clock"/"data").  For callers that
    need a row by role, never by index: the lists grow (S2f, 2026-11-26: the pod's loopback rows split in two moved
    the sampler outputs from 17/18 to 19/20).  KeyError unless exactly one row matches."""
    pairs = PAIRS_BY_BOARD.get(board_name or BOARD_NAME, [])
    ends = (end,) if isinstance(end, str) else end
    hit = [r for r in pairs if (kind is None or r[1] == kind) and (p_net is None or r[3][0] == p_net)
           and (start is None or r[3][1] == start) and (ends is None or r[3][3] in ends)]
    if len(hit) != 1:
        raise KeyError("find_pair(kind=%r, p_net=%r, start=%r, end=%r) on %s: %d rows" % (
            kind, p_net, start, end, board_name or BOARD_NAME, len(hit)))
    return hit[0]


def _verdict(r, kind, f, sk, rng):
    if f:
        per = 1e12 / f
        r["limit_ps"] = round(0.02 * per, 2)
        r["pass"] = bool(abs(sk) <= r["limit_ps"] and max(abs(x) for x in rng) <= r["limit_ps"])
        # at the fundamental (a clock) or the Nyquist frequency (data): differential left, common mode made
        fx = f if kind == "clock" else f / 2
        ph = math.pi * fx * abs(sk) * 1e-12
        r["diff_factor_db"] = round(20 * math.log10(max(math.cos(ph), 1e-6)), 2)
        r["cm_over_diff"] = round(math.tan(ph) / 2, 3)          # |Vcm| / |Vdiff| at fx
        r["skew_ui_pct"] = round(100 * abs(sk) / per, 2)
    return r


def measure(path=BOARD, board_name=BOARD_NAME, out=print):
    """Every pair of the board (and each sum through a mux) on the board file `path`: a list of rows (dicts).  A row
    with "error" could not be followed."""
    return _measure(path, board_name, out)[0]


def board_rev(path):
    """The board file's title-block revision ("B RC2.1"), or None."""
    import re
    try:
        with open(path, encoding="utf-8") as f:
            m = re.search(r'\(title_block.*?\(rev "([^"]*)"\)', f.read(200000), re.S)
        return m.group(1) if m else None
    except OSError:
        return None


def lane_rows(by, board_name=BOARD_NAME, out=print, rev=None, stated=None):
    """The lane match (LANES) from _measure's per-pair table: [] for a board with no lanes listed, else one row:
    each lane's data, clock and data-minus-clock delays (ps), the spread over the lanes (mismatch_ps, and its range
    over the eps_eff corners, every line of the board moving together), the limit, "gated" and "pass".  rev: the
    board's title-block revision; a revision in the board's "ungated" list is reported, not gated.  Whole bits that the
    board states (lane_statement; `stated` in its place for the self-test) are taken off first."""
    cfg = LANES.get(board_name)
    if not cfg:
        return []
    r = dict(row=LANE_ROW, limit_ps=cfg["limit_ps"], gated=bool(cfg["gate"]) and rev not in cfg.get("ungated", ()),
             lanes=[])
    miss = [n for _, d, c in cfg["lanes"] for n in (d, c) if n not in by]
    if miss:
        r["error"] = "not measured: " + "; ".join(miss)
        r["pass"] = False
        out("%-48s  ERROR %s%s" % (LANE_ROW, r["error"], "" if r["gated"] else "  (reported, not gated)"))
        return [r]
    nom, cor = [], {}
    bits, corner = lane_statement(board_name) if stated is None else stated
    names = [x[0] for x in cfg["lanes"]]
    if any(n not in names or not isinstance(v, int) for n, v in bits.items()):
        r["error"] = "LANE_WHOLE_BITS %r: whole numbers of bits for %s only" % (bits, ", ".join(names))
        r["pass"] = False
        out("%-48s  ERROR %s%s" % (LANE_ROW, r["error"], "" if r["gated"] else "  (reported, not gated)"))
        return [r]
    ui = {lane: 1e12 / by[d][0]["f_hz"] for lane, d, _ in cfg["lanes"]}          # ps a bit
    for lane, d, c in cfg["lanes"]:
        td, tc = by[d][3], by[c][3]
        nom.append(td - tc - bits.get(lane, 0) * ui[lane])
        r["lanes"].append(dict(lane=lane, data=d, clock=c, data_ps=round(td, 2), clock_ps=round(tc, 2),
                               data_minus_clock_ps=round(td - tc, 2)))
        for k in by[d][2]:
            cor.setdefault(k, []).append(by[d][2][k] - by[c][2][k] - bits.get(lane, 0) * ui[lane])
    mm = max(nom) - min(nom)
    rng = [max(v) - min(v) for v in cor.values()]
    r.update(mismatch_ps=round(mm, 2), mismatch_range_ps=[round(min(rng), 1), round(max(rng), 1)],
             short_lane=cfg["lanes"][nom.index(min(nom))][0], long_lane=cfg["lanes"][nom.index(max(nom))][0],
             **{"pass": bool(mm <= cfg["limit_ps"] and max(rng) <= (corner if any(bits.values()) and corner else cfg["limit_ps"]))})
    if any(bits.values()):
        r.update(whole_bits=bits, corner_limit_ps=corner or cfg["limit_ps"])
    verdict = ("limit %.1f%s %s" % (r["limit_ps"], ", over the dielectric range %.1f" % r["corner_limit_ps"] if "whole_bits" in r else "",
                                    "PASS" if r["pass"] else "FAIL") if r["gated"] else
               "limit %.1f, gated from the next revision (%s: reported, not gated)" % (r["limit_ps"], rev))
    out("%-48s %s  mismatch %5.1f ps [%.1f, %.1f]  %s" % (
        LANE_ROW, "  ".join("%s %.1f ps (data %.1f, clock %.1f)" % (x["lane"], x["data_minus_clock_ps"], x["data_ps"],
                                                                    x["clock_ps"]) for x in r["lanes"]),
        mm, min(rng), max(rng), verdict) + ("  after the whole bits the board states: %s" % ", ".join(
            "%s %+d" % kv for kv in sorted(bits.items())) if "whole_bits" in r else ""))
    return [r]


def plant_lanes(by, board_name=BOARD_NAME, out=print):
    """The lane match's self-test on the measured board: with its own statement as the gate finds it, and with no statement, the bit on every
    other lane, the sign turned, a bit more, half a bit and a lane that is not there.  True when only the board's own passes."""
    bits, corner = lane_statement(board_name)
    names = [x[0] for x in LANES.get(board_name, dict(lanes=[]))["lanes"]]
    q = lambda *a: None
    run = lambda b: lane_rows(by, board_name, q, stated=(b, corner))[0]["pass"]
    if not any(bits.values()):
        out("plant-lanes: %s states no whole bits: nothing to plant" % board_name)
        return True
    k = next(n for n in bits if bits[n])
    tries = [("no statement", {})] + [("on %s" % n, {n: bits[k]}) for n in names if n != k] + [
        ("the sign turned", {k: -bits[k]}), ("a bit more", {k: bits[k] + 1}), ("half a bit", {k: 0.5}), ("a lane that is not there", {"lane 9": bits[k]})]
    own, let = run(bits), [w for w, b in tries if run(b)]
    out("plant-lanes: as stated %s: %s; %d false statements: %s" % (bits, "passes" if own else "FAILS", len(tries),
                                                                   "let through: " + ", ".join(let) if let else "each fails"))
    return own and not let


def _measure(path=BOARD, board_name=BOARD_NAME, out=print):
    """measure()'s rows, and the per-pair table {name: (row, skew by corner, mean delay by corner, mean delay)}."""
    bd = Board(path)
    rows, by = [], {}
    for name, kind, f, P, N in pairs_for(board_name, bd):
        try:
            hp, hn = bd.pair(P, N)
        except (ValueError, KeyError, StopIteration) as e:
            rows.append(dict(pair=name, error=str(e)))
            out("%-48s  ERROR %s" % (name, e))
            continue
        tp, lp, vp = delay(hp)
        tn, ln, vn = delay(hn)
        sk = tp - tn
        corners, means = {}, {}
        for eo in EOUT_RANGE:
            for ei in EIN_RANGE:
                cp_, cn_ = delay(hp, eo, ei)[0], delay(hn, eo, ei)[0]
                corners[(eo, ei)] = cp_ - cn_
                means[(eo, ei)] = (cp_ + cn_) / 2          # (the lane match: the pair's own delay at this corner)
        rng = list(corners.values())
        r = dict(pair=name, kind=kind, f_hz=f, p_ps=round(tp, 2), n_ps=round(tn, 2), skew_ps=round(sk, 2),
                 skew_range_ps=[round(min(rng), 1), round(max(rng), 1)], p_layers=lp, n_layers=ln, p_vias=vp, n_vias=vn,
                 p_len_mm=round(sum(lp.values()), 2), n_len_mm=round(sum(ln.values()), 2),
                 p_nets=[h.get("net", "") for h in hp if "part" not in h], n_nets=[h.get("net", "") for h in hn if "part" not in h])
        _verdict(r, kind, f, sk, rng)
        # (helper to Pod layout agent 20, 2026-12-09) the uncoupled column: each leg's total and its longest stretch
        org = bd.B.get("origin") or (0.0, 0.0)
        up, sp = uncoupled(hp, hn, org)
        un_, sn = uncoupled(hn, hp, org)
        r.update(p_uncoupled_mm=up, n_uncoupled_mm=un_, p_stretch_mm=max([x["mm"] for x in sp] or [0.0]),
                 n_stretch_mm=max([x["mm"] for x in sn] or [0.0]), uncoupled_stretches=dict(p=sp, n=sn))
        # (layout agent 7's clock-skew helper, 2026-11-26) a pad on a leg's nets that no copper joins (a pull-down, a
        # tap) fails the row: its skew is the bare leg's, not the loaded one's (sim/clock_paths.py: CLK_S1 with R1407
        # off its leg and R1408 on a 4.6 mm stub, 0.0 ps here, 12 ps there)
        un = [u for h in hp + hn for u in h.get("unjoined", [])]
        if un:
            r["unjoined"] = un
            r["pass"] = False
        by[name] = (r, corners, means, (tp + tn) / 2)
        rows.append(r)
        out("%-48s P %6.1f ps (%s, %d vias)  N %6.1f ps (%s, %d vias)  skew %+6.1f ps [%+.1f, %+.1f]%s%s"
            "  uncoupled P %.1f mm (longest %.1f), N %.1f mm (longest %.1f)" % (
            name, tp, lp, vp, tn, ln, vn, sk, min(rng), max(rng),
            "  limit %.1f %s; diff %.2f dB, CM/diff %.2f" % (r["limit_ps"], "PASS" if r["pass"] else "FAIL",
                                                             r["diff_factor_db"], r["cm_over_diff"]) if f else "",
            ("  UNJOINED " + " ".join(un)) if un else "", up, r["p_stretch_mm"], un_, r["n_stretch_mm"]))
    for name, kind, f, parts in THROUGH.get(board_name, []):
        if any(p not in by for p in parts):
            rows.append(dict(pair=name, error="a part of the path was not measured"))
            out("%-48s  ERROR a part of the path was not measured" % name)
            continue
        sk = sum(by[p][0]["skew_ps"] for p in parts)
        rng = [sum(by[p][1][c] for p in parts) for c in by[parts[0]][1]]
        r = _verdict(dict(pair=name, kind=kind, f_hz=f, through=parts, skew_ps=round(sk, 2),
                          skew_range_ps=[round(min(rng), 1), round(max(rng), 1)]), kind, f, sk, rng)
        rows.append(r)
        out("%-48s through the mux: skew %+6.1f ps [%+.1f, %+.1f]  limit %.1f %s" % (
            name, sk, min(rng), max(rng), r["limit_ps"], "PASS" if r["pass"] else "FAIL"))
    return rows, by


def uncoupled_summary(rows, board_name=BOARD_NAME, out=print):
    """The uncoupled column's one line: every followed pair's legs, their total uncoupled copper and longest stretch,
    and (where the board's plan gives a target, UNCOUPLED_TARGET) the pairs with a leg's stretch over it.  Reported:
    it never enters --gate's verdict."""
    got = [r for r in rows if "p_uncoupled_mm" in r]
    tgt = UNCOUPLED_TARGET.get(board_name)
    over = sorted(([r["pair"], max(r["p_stretch_mm"], r["n_stretch_mm"])] for r in got
                   if tgt is not None and max(r["p_stretch_mm"], r["n_stretch_mm"]) > tgt), key=lambda x: -x[1])
    worst = max(got, key=lambda r: max(r["p_stretch_mm"], r["n_stretch_mm"]), default=None)
    s = dict(pairs=len(got), target_mm=tgt, gated=False, over=over,
             total_mm=round(sum(r["p_uncoupled_mm"] + r["n_uncoupled_mm"] for r in got), 2),
             longest_mm=round(max(worst["p_stretch_mm"], worst["n_stretch_mm"]), 2) if worst else None,
             longest_pair=worst["pair"] if worst else None)
    out("uncoupled column (reported, not gated): %d pairs' legs, %.1f mm of copper not beside the partner leg; longest "
        "stretch %s%s" % (s["pairs"], s["total_mm"], ("%.2f mm (%s)" % (s["longest_mm"], s["longest_pair"])) if worst else "-",
                          ("; %d of %d pairs with a leg's stretch over the plan's %.1f mm target (RC3_PLAN section 3 item 7; "
                           "no gate limit is ruled)%s" % (len(over), len(got), tgt, (": " + "; ".join(
                               "%s %.1f" % (n, v) for n, v in over[:6]) + (" ..." if len(over) > 6 else "")) if over else ""))
                          if tgt is not None else "; no target named for %s" % board_name))
    return s


def _plain(o):
    if hasattr(o, "item"):
        return o.item()
    return str(o)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--board", default=BOARD, help="the .kicad_pcb to measure (default: %(default)s)")
    ap.add_argument("--out", default=OUT, help="the JSON written (a .txt of the table beside it)")
    ap.add_argument("--name", default=BOARD_NAME, help="whose pair list (default: this repository's)")
    ap.add_argument("--gate", action="store_true", help="exit 1 unless every pair and sum passes")
    ap.add_argument("--plant-lanes", action="store_true", help="also try false statements of the lanes' whole bits: each must fail")
    a = ap.parse_args()
    if not os.path.exists(a.board):
        sys.exit("pair_skew: no board at %s (name one with --board)" % a.board)
    lines = []

    def out(t):
        print(t)
        lines.append(t)
    out("pair skew on %s (eps_eff outer %.2f [%.2f-%.2f], inner %.2f [%.2f-%.2f]; limit 2 %% of the period or UI)" % (
        os.path.relpath(os.path.abspath(a.board), ROOT), EOUT, EOUT_RANGE[0], EOUT_RANGE[1], EIN, EIN_RANGE[0], EIN_RANGE[1]))
    rows, by = _measure(a.board, a.name, out)
    bad = [r["pair"] for r in rows if "error" in r or not r.get("pass", True)]
    lanes = lane_rows(by, a.name, out, rev=board_rev(a.board))
    bad += [r["row"] for r in lanes if r["gated"] and not r.get("pass", True)]
    if a.plant_lanes and not plant_lanes(by, a.name, out):
        bad.append("plant-lanes")
    unc = uncoupled_summary(rows, a.name, out)
    out("%d pairs and sums measured; %d over the limit or not followed%s" % (
        len(rows), len(bad), (": " + "; ".join(bad)) if bad else ""))
    if not rows:
        out("pair skew: no pairs listed for %s (PAIRS_BY_BOARD): nothing measured, which is a failure" % a.name)
    json.dump(dict(board=os.path.abspath(a.board), eout=EOUT, ein=EIN, eout_range=EOUT_RANGE, ein_range=EIN_RANGE,
                   pairs=rows, lanes=lanes, uncoupled=unc, failed=bad), open(a.out, "w"), indent=1, default=_plain)
    open(os.path.splitext(a.out)[0] + ".txt", "w").write("\n".join(lines) + "\n")
    print("wrote", os.path.relpath(a.out, ROOT))
    if a.gate and (bad or not rows):
        sys.exit(1)


if __name__ == "__main__":
    main()
