#!/usr/bin/env python3
"""section_12g.py - section_em.py's stub-section model (2.5D over In1, 35 um copper, solder mask, the board's own
ground vias, MSL ports) on either board's routed or planned copper, to 12 GHz (docs/SIMULATION_PLAN.md section 2,
item 6; and the pod's section above the 9 GHz section_em.py went to).

Each board's section is placed by its own SW2 RFC pad (the origin) and its inductors' values (the ECP5 board's from
build/stubs_5g.json via gen/stubs5g.py: 2.4, 3.3, 3.3, 3.0, 2.4 nH, LQW15AN SRFs from sim/stubs_5g.py's table).

    ~/.local/micromamba/envs/em/bin/python sim/em_stubs/section_12g.py --board ecp5 --case built --excite 1
Writes sim/em_stubs/out/s12_<board>_<case>[_p2].npz; analyse with --analyse.
"""
import argparse
import json
import math
import os
import shutil
import sys
import tempfile
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SIM = os.path.dirname(HERE)
ROOT = os.path.dirname(SIM)
sys.path[:0] = [HERE, SIM]
import section_em as SEC        # noqa: E402

BOARDS = {
    # origin: the SW2 RFC pad's centre (board y along the line) and the line's x; inductors: (L, SRF min, Q at 1.875)
    "ecp5": dict(path=os.path.join(os.path.dirname(ROOT), "DroneChirp-ECP5", "hardware", "DroneChirp-ECP5.kicad_pcb"),
                 ox=214.488, oy=39.0,
                 ind={"L292": (2.4e-9, 15.5e9, 54.0), "L293": (3.3e-9, 14.0e9, 54.0), "L294": (3.3e-9, 14.0e9, 54.0),
                      "L295": (3.0e-9, 12.5e9, 54.0), "L296": (2.4e-9, 15.5e9, 54.0)}),
    "pod": dict(path=os.path.join(ROOT, "hardware", "DroneChirp-TXR.kicad_pcb"), ox=None, oy=None, ind=None),
    # (agent 23f, 2026-12-16; row 5) channel B: U307's RFC pad, L392-L396 (the same parts as L292-L296), TL301-TL304,
    # read mirrored (section_em.MIRROR): its stubs point the other way across the board
    "podB": dict(path=os.path.join(ROOT, "hardware", "DroneChirp-TXR.kicad_pcb"), ox=None, oy=None, ind=None,
                 sw="U307", pre=("L39", "TL30"), mirror=True),
}
OUT = os.path.join(HERE, "out")


def configure(name, board_file=None):
    """Set section_em's origin and parts for a board; returns the board file to read.  (agent 23f, 2026-12-17; row 5)
    The pod's origin, its switch's RFC pad, is read from the board that is modelled (board_file when given): it was read
    from hardware/, whose U207 sits 6 mm short of RC3's (y 135.877 against s514's 141.877), which put s511's and s514's
    sections 6 mm along the domain, L?95, L?96 and TL?04 inside port 2's span and the x PML (every run diverged)."""
    b = BOARDS[name]
    ox, oy = b["ox"], b["oy"]
    if ox is None:                                   # the pod: its U207 RFC pad (podB: U307's)
        import extract_rf as X
        B = X.load(board_file or b["path"])
        p = B["pads"][(b.get("sw", "U207"), "13")]
        ox, oy = p["y"], p["x"]
    SEC.OX, SEC.OY = ox, oy
    if b["ind"]:
        SEC.IND = dict(b["ind"])
    if b.get("pre"):                                 # channel B (podB): its parts, the same values as channel A's
        SEC.L_PRE, SEC.TL_PRE = b["pre"]
        SEC.MIRROR = bool(b.get("mirror"))
        SEC.IND = {b["pre"][0] + k[3:]: v for k, v in SEC.IND.items()}
    return board_file or b["path"]


def check_span(B):
    """(23f) Refuse a section that reaches port 2's span (section_em.X_HI - XP): its run would be meaningless."""
    lim = SEC.X_HI - SEC.XP
    far = max([d["x"] + SEC.PAD_PITCH / 2 + SEC.PAD_L / 2 for d in B["inductors"]] +
              [d["x"] + d["w"] / 2 for d in B["stubs"]] + [-1e9])
    if far > lim:
        raise SystemExit("section_12g: the section reaches x %.2f, past port 2's span from %.2f (origin %.3f, %.3f)"
                         % (far, lim, SEC.OX, SEC.OY))


def run(name, case, excite=1, tand=SEC.SE.TAND, threads=4, nrts=600_000, end_crit=1e-5, tag="", ideal_l=False,
        f_kappa=None, dump_ghz=None, board_file=None):
    """S2d's options (defaults = the runs so far): ideal_l, each inductor as L alone (no SRF C; name + _idealL);
    f_kappa, the frequency (Hz) where the 7628's and mask's fixed conductivity gives tan d (default stubs_em.F_KAPPA,
    5.5 GHz; name + _k<GHz>); dump_ghz, frequency-domain E-field dumps (hdf5) at these GHz in two planes, mid-7628
    and 0.05 mm above the mask, copied to build/em_dumps/<name>/ before the scratch folder is removed; board_file, a
    frozen copy of the board in place of BOARDS[name]["path"]."""
    from CSXCAD import ContinuousStructure
    from openEMS import openEMS
    board = configure(name, board_file)
    B = SEC.read_board(board)
    check_span(B)
    G = SEC.layout(B, case)
    SEC.IND_IDEAL = bool(ideal_l)
    if f_kappa:
        SEC.SE.F_KAPPA = f_kappa
    f = np.arange(0.05e9, 12.0e9 + 1, 10e6)
    FDTD = openEMS(NrTS=nrts, EndCriteria=end_crit)
    FDTD.SetGaussExcite(6.0e9, 6.0e9)
    FDTD.SetBoundaryCond(["PML_%d" % SEC.NPML, "PML_%d" % SEC.NPML, "PMC", "PML_%d" % SEC.NPML, "PEC", SEC.TOP])
    CSX = ContinuousStructure()
    FDTD.SetCSX(CSX)
    ports, info = SEC.build(CSX, FDTD, G, tand, 4.4, excite)
    auto = ("_idealL" if ideal_l else "") + ("_k%.2f" % (f_kappa / 1e9) if f_kappa else "")
    t = "s12_%s_%s%s%s%s%s" % (name, case.replace("+", "_"), "" if tand > 0 else "_lossless", "_p2" if excite == 2 else "",
                               auto, tag)
    if dump_ghz:
        g = CSX.GetGrid()
        xs, ys = g.GetLines("x"), g.GetLines("y")
        for nm, z in (("mid7628", SEC.H / 2), ("above", SEC.H + SEC.T + SEC.SE.MASK_T + 0.05)):
            dmp = CSX.AddDump("E_" + nm, dump_type=10, dump_mode=2, file_type=1, frequency=[x * 1e9 for x in dump_ghz])
            dmp.AddBox([xs[0], ys[0], z], [xs[-1], ys[-1], z])
    sim = os.path.join(os.environ.get("EM_SCRATCH", tempfile.gettempdir()), "em_" + t)
    os.makedirs(sim, exist_ok=True)
    t0 = time.time()
    FDTD.Run(sim, cleanup=True, numThreads=threads, verbose=0)
    if dump_ghz:
        dd = os.path.join(ROOT, "build", "em_dumps", t)
        os.makedirs(dd, exist_ok=True)
        for fn in os.listdir(sim):
            if fn.startswith("E_") and fn.endswith(".h5"):
                shutil.copy2(os.path.join(sim, fn), dd)
        json.dump(dict(dump_ghz=list(dump_ghz), planes={"mid7628": SEC.H / 2, "above": SEC.H + SEC.T + SEC.SE.MASK_T + 0.05}),
                  open(os.path.join(dd, "dumps.json"), "w"))
    res = {}
    for k, p in enumerate(ports, 1):
        p.CalcPort(sim, f)
        res["u%d" % k], res["i%d" % k] = np.array(p.uf_tot), np.array(p.if_tot)
        res["z%d" % k], res["beta%d" % k] = np.array(p.Z_ref), np.array(p.beta)
        res["uinc%d" % k], res["uref%d" % k] = np.array(p.uf_inc), np.array(p.uf_ref)
    # S2c: an aborted run is marked (the old queue's watchdog carried its lowest energy from 'built' into 'thru' and
    # aborted the ECP5 thru after 3,408 steps; its npz looked like a result)
    info.update(ideal_l=bool(ideal_l), f_kappa=SEC.SE.F_KAPPA, dump_ghz=dump_ghz, board_file=board)
    info.update(board=name, case=case, excite=excite, tand=tand, wall_s=time.time() - t0, ox=SEC.OX, oy=SEC.OY,
                ind={k: list(v) for k, v in SEC.IND.items()}, aborted=os.path.exists(os.path.join(sim, "ABORT")))
    os.makedirs(OUT, exist_ok=True)
    out = os.path.join(OUT, t + ".npz")
    np.savez(out, f=f, info=json.dumps(info, default=str), **res)
    shutil.rmtree(sim, ignore_errors=True)
    print("%s: %d x %d x %d cells, %.0f s" % (t, info["nx"], info["ny"], info["nz"], time.time() - t0), flush=True)
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--board", default="ecp5", choices=sorted(BOARDS))
    ap.add_argument("--case", nargs="+", default=["built"])
    ap.add_argument("--excite", type=int, nargs="+", default=[1])
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--check", action="store_true", help="read the board and print the section's geometry only")
    ap.add_argument("--tag", default="", help="appended to the output's name (S2c's reruns: _s2c)")
    ap.add_argument("--ideal-l", action="store_true", help="S2d: each inductor as L alone, no self-resonance C")
    ap.add_argument("--kappa-at", type=float, default=None, help="S2d: GHz where the fixed conductivity gives tan d 0.02")
    ap.add_argument("--dump-ghz", type=float, nargs="*", default=None, help="S2d: E-field FD dumps at these GHz")
    ap.add_argument("--board-file", default=None, help="S2d: a frozen copy of the board (default BOARDS[board]['path'])")
    a = ap.parse_args()
    if a.check:
        path = configure(a.board, a.board_file)         # sets SEC.OX / OY, which read_board uses
        B = SEC.read_board(path)
        check_span(B)
        print(json.dumps(dict(inductors=B["inductors"], stubs=B["stubs"], nvias=len(B["vias"]), IND=SEC.IND), default=str)[:1500])
        sys.exit(0)
    for c in a.case:
        for e in a.excite:
            run(a.board, c, e, threads=a.threads, tag=a.tag, ideal_l=a.ideal_l,
                f_kappa=a.kappa_at * 1e9 if a.kappa_at else None, dump_ghz=a.dump_ghz, board_file=a.board_file)
