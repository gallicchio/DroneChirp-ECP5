#!/usr/bin/env python3
"""gnss_chain.py - the GNSS receive chains as routed at L1 (docs/SIMULATION_PLAN.md section 2, item 5, the circuit):
the input from the edge SMA to the first SAW (its copper from sim/net_path.py: the 24 mm on F.Cu, the In2 crossing
into the can, the vias, the ESD diode, the 33 pF block), the pod's noise figure with that loss in Friis
(sim/gnss_timing/budget.py's stages), and the system noise figure at the antenna element.

    ~/.local/micromamba/envs/em/bin/python sim/gnss_chain.py
Writes build/gnss_chain.json.
"""
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import clock_paths as CP        # noqa: E402
import pair_skew as PS          # noqa: E402
import rfparts as rp            # noqa: E402

OUT = os.path.join(ROOT, "build", "gnss_chain.json")
F = np.array([1164.45e6, 1176.45e6, 1227.6e6, 1559e6, 1575.42e6, 1602e6, 1610e6, 3.75e9])
SMA_C = 0.1e-12                  # the old launch (--launch cap)
# The GNSS SMA launch (S2c, 2026-11-26): S1b's openEMS models of J701/J801 (sim/em_lib/data/launch_sma, port 1 the coax,
# port 2 the CPWG at the pad's edge, 1.0 mm from the pin; tx_path_12g.launch_abcd).  "void": with the launch voids
# (gen/rf_launch.LAUNCH_SMAS), on the fine mesh; "built": the pod release candidate's
# jack as routed (no voids, the pour 0.2 mm off the pad: about 2 pF).
# "void" is each board's own: the pod's gnss_pod_void_f, the ECP5 board's gnss_ecp5_void_f (S1b), by repository.
LAUNCH = {"void": {"DroneChirp-TXR": "gnss_pod_void_f", "DroneChirp-ECP5": "gnss_ecp5_void_f"}[os.path.basename(ROOT)],
          "built": "pod_gnss_c", "void_pod": "gnss_pod_void_f", "void_ecp5": "gnss_ecp5_void_f",
          "void_e8": "JLC08161H-7628/e8_gnss_f"}
# (P31; S4) the ECP5 board on JLC08161H-7628: its own voided launch (em_lib launch_sma e8_gnss, fine mesh)
sys.path.insert(0, os.path.join(HERE, "em_lib"))
import stacks as _stacks         # noqa: E402
if _stacks.name_for() == "JLC08161H-7628":
    LAUNCH["void"] = LAUNCH["void_e8"]
LANES = {"lane 0": ("G0_JACK", "J701", ["C701"], "FL701"), "lane 1": ("G1_JACK", "J801", ["C801"], "FL801")}


def esd_y(f):
    w = 2 * np.pi * f
    return 1 / (1 / (1j * w * 0.05e-12) + 1j * w * 0.4e-9)


def input_net(f, hops, launch="void"):
    w = 2 * np.pi * f
    M = CP.leg_abcd(f, hops)
    # the ESD diode sits on the jack's net beside the pin (extract: D701.1 on G0_JACK, 3.2 mm along); put it at the jack
    if launch == "cap":
        return rp.cascade(rp.shunt(1j * w * SMA_C + esd_y(f)), M)
    TP = CP.TP
    return rp.cascade(TP.launch_abcd(f, LAUNCH[launch], from_board=False), rp.shunt(esd_y(f)),
                      TP.line(f, -TP.LAUNCH_PAD_MM), M)


def _gnss_budget():
    """sim/gnss_timing/budget.py (sim/budget.py, the power budget, has the same name)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("gnss_budget", os.path.join(HERE, "gnss_timing", "budget.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def friis(pre_db, g_ant=28.0, mismatch_db=0.0):
    """mismatch_db: the input's mismatch loss as a lossless stage of that transducer loss ahead of everything (F = 1 +
    (F_rest - 1) / G_T), the usual estimate when the SAW and LNA are matched to 50 ohm."""
    BG = _gnss_budget()
    stages = [("input mismatch", -mismatch_db, 0.0), ("input, as routed", -pre_db, pre_db)] + \
        [(n, g, nf) for n, g, nf, _ in BG.POD[1:]]
    pad = 10.0
    f_tot, g_tot = 1.0, 1.0
    for n, g, nf in stages:
        if g is None:
            g, nf = -pad, pad
        f_tot += (10 ** (nf / 10) - 1) / g_tot
        g_tot *= 10 ** (g / 10)
    nf_pod = 10 * math.log10(f_tot)
    loss_cab = -sum(g for _, g in BG.CABLE_SPLIT)
    f_sys = 10 ** (BG.NF_SYS_ANT / 10) + (10 ** (loss_cab / 10) * f_tot - 1) / 10 ** (g_ant / 10)
    return nf_pod, 10 * math.log10(f_sys), 10 * math.log10(g_tot)


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--board", default=PS.BOARD)
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--launch", choices=("void", "built", "cap", "void_pod", "void_ecp5", "void_e8"), default="void")
    ap.add_argument("--line", choices=("built", "design"), default="built")
    a = ap.parse_args()
    if a.line == "built":
        CP.TP.AL.use_built_line()
    bd = PS.Board(a.board)
    out = {}
    for lane, spec in LANES.items():
        hops = bd.leg(spec)
        M = input_net(F, hops, a.launch)
        s11, s21, _, _ = rp.s_params(M)
        i = list(F).index(1575.42e6)
        diss = 1 - abs(s11[i]) ** 2 - abs(s21[i]) ** 2
        pre = -10 * math.log10(1 - diss)                     # dissipative loss, dB (the NF it adds)
        ml = -10 * math.log10(1 - abs(s11[i]) ** 2)          # mismatch loss at the jack, dB
        nf_pod, nf_sys, g = friis(pre)
        nf_pod_m, nf_sys_m, _ = friis(pre, mismatch_db=ml)
        nf_pod0, nf_sys0, _ = friis(0.2)                     # budget.py's lumped 0.2 dB
        cu = {}
        for h in hops:
            for k, v in (h.get("by_layer") or {}).items():
                cu[k] = round(cu.get(k, 0.0) + v, 2)
        out[lane] = dict(copper=cu,
                         vias=sum(h["vias"] for h in hops if "net" in h),
                         s21_db={"%.2f MHz" % (x / 1e6): round(float(20 * np.log10(abs(y))), 3) for x, y in zip(F, s21)},
                         s11_db={"%.2f MHz" % (x / 1e6): round(float(20 * np.log10(abs(y))), 1) for x, y in zip(F, s11)},
                         dissipative_loss_L1_db=round(pre, 3), mismatch_loss_L1_db=round(ml, 3),
                         nf_pod_db=round(nf_pod, 3), nf_sys_db=round(nf_sys, 3),
                         nf_pod_with_mismatch_db=round(nf_pod_m, 3), nf_sys_with_mismatch_db=round(nf_sys_m, 3),
                         nf_pod_budget_py_db=round(nf_pod0, 3), nf_sys_budget_py_db=round(nf_sys0, 3), gain_db=round(g, 1))
        print(lane, json.dumps(out[lane]))
    out_board = os.path.abspath(a.board)
    json.dump(dict(out, board=out_board, launch=a.launch, line=a.line), open(a.out, "w"), indent=1)


if __name__ == "__main__":
    main()
