#!/usr/bin/env python3
"""bank_leak.py - the EM leakage round each row of a channel's filter bank (docs/SIMULATION_PLAN.md section 2, item 2).

The bank's window (both PE42540s' pads, the four rows, their arms, the ground and the cover's roofs) from the routed
board through sim/em_region.py.  The rows' parts are taken off; each of their signal pads is a 50 ohm termination to
In1, so every row's copper ends matched on both sides of each part.  Ports (50 ohm, pad to In1): SW1's four throws,
then SW2's four throws, then SW1's and SW2's RFC.  A run excites one port; S(SW2 throw k, SW1 throw k) is what gets
round row k without passing its parts.  The decoupling capacitors (>= 1 nF, one pad on GND) are 1 ohm.

    ~/.local/micromamba/envs/em/bin/python sim/em_region/bank_leak.py --ch A --excite 1 2 3 4 9 [--setup-only]
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SIM = os.path.dirname(HERE)
ROOT = os.path.dirname(SIM)
for p in (SIM, os.path.join(SIM, "integrated_filters"), os.path.join(ROOT, "gen")):
    sys.path.insert(0, p)
import em_region as ER          # noqa: E402
import tx_path_12g as TP        # noqa: E402
import as_laid_rows as AL       # noqa: E402
import bank as BK               # noqa: E402

BOARD = os.path.join(ROOT, "build", "tx_path_12g_board.kicad_pcb")


def row_refs(row):
    refs = set()
    for e in row.els:
        if e["kind"] == "part":
            refs.update(e["refs"])
        if e["kind"] == "junction":
            stack = [s.get("tree") or {} for s in e["shunts"]]
            while stack:
                t = stack.pop()
                if t.get("ref"):
                    refs.add(t["ref"])
                stack += t.get("next") or []
    return refs


def model(ch, dxy=0.12):
    AL.F = TP.F12
    bd, res, rows_file, through = TP.setup(BOARD)
    h = AL.CH_REF[ch]
    rows = [AL.Row(bd, r, ch, res, rows_file, through) for r in BK.ORDER]
    sw1, sw2 = "U%s06" % h, "U%s07" % h
    ports = [(sw1, BK.CHANNELS[ch][r][0]) for r in BK.ORDER] + [(sw2, BK.CHANNELS[ch][r][1]) for r in BK.ORDER]
    ports += [(sw1, BK.SW_RFC), (sw2, BK.SW_RFC)]
    refs = set()
    for r in rows:
        refs |= row_refs(r)
    P = bd.B["pads"]
    terms = sorted(k for k in P if k[0] in refs and P[k]["net"] != "GND")
    xs = [P[k]["x"] for k in P if k[0] in refs | {sw1, sw2}]
    ys = [P[k]["y"] for k in P if k[0] in refs | {sw1, sw2}]
    win = (min(xs) - 1.5, min(ys) - 1.5, max(xs) + 1.5, max(ys) + 1.5)
    shorts = []
    for ref, fp in bd.B["fps"].items():
        if ref[0] != "C" or ref in refs or fp["dnp"]:
            continue
        pads = [k for k in P if k[0] == ref]
        if len(pads) != 2:
            continue
        x, y = P[pads[0]]["x"], P[pads[0]]["y"]
        if not (win[0] <= x <= win[2] and win[1] <= y <= win[3]):
            continue
        nets = [P[k]["net"] for k in pads]
        v = fp["value"].lower()
        big = v.endswith("nf") or v.endswith("uf") or v.endswith("u") or v.endswith("n")
        if "GND" in nets and nets[0] != nets[1] and big:
            shorts.append(tuple(pads))
    R = ER.Region(BOARD, win, ports=ports, terms=terms, shorts=shorts, dxy=dxy)
    return R, dict(ch=ch, window=win, ports=ports, refs=sorted(refs), nterms=len(terms), shorts=shorts)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--ch", default="A")
    ap.add_argument("--excite", type=int, nargs="+", default=[1])
    ap.add_argument("--dxy", type=float, default=0.12)
    ap.add_argument("--threads", type=int, default=5)
    ap.add_argument("--setup-only", action="store_true")
    ap.add_argument("--board", default=None, help="S2h: another board (a frozen copy); give it --tag too")
    ap.add_argument("--tag", default=None, help="S2h: the runs' name, out/<tag>_p<k>.npz (default bank<ch>; no '_p'). "
                    "bank_analyse --overlay <tag> reads it over the channel's own columns")
    a = ap.parse_args()
    if a.board:
        BOARD = os.path.abspath(a.board)
        if not a.tag:
            raise SystemExit("bank_leak: --board needs a --tag of its own, or it overwrites out/bank%s_p*.npz" % a.ch)
        # tx_path_12g.setup copies its board over TP.COPY (default build/tx_path_12g_board.kicad_pcb, the release
        # candidate every EM model reads): give it a working copy of its own beside the frozen board
        TP.COPY = os.path.join(os.path.dirname(BOARD), "bank_leak_copy_%s.kicad_pcb" % a.tag)
        for q in (TP.COPY, TP.COPY + ".pkl"):           # copy2 keeps a frozen board's read-only mode
            if os.path.exists(q):
                os.remove(q)
    R, meta = model(a.ch, a.dxy)
    print(json.dumps({k: v for k, v in meta.items() if k != "refs"}, default=str)[:900])
    for k in a.excite:
        r = R.run(excite=k, threads=a.threads, tag=a.tag or "bank%s" % a.ch, setup_only=a.setup_only)
        print(r if not a.setup_only else json.dumps(r[0])[:600], flush=True)
