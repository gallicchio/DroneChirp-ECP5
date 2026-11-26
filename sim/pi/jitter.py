#!/usr/bin/env python3
"""jitter.py - the clock and RF rails' PDN (build/pi/pdn_BOARD.json) turned into timing: jitter, spurs and crosstalk
at the clock parts (SIMULATION_PLAN.md 3.1, second bullet).

Each clock part's delay moves with its supply by k ps/V (power_paths.py's sensitivities: the ADCLK944 -3 ps/V
typical, its figure 5 -5.5; the LTC6957 5 typ / 60 max; the NB7V52M not published, bounded at 164 ps/V by its tPD's
max - typ over its VCC span; the LMX2572 not published).  Three sources of supply noise at the part:
  1. the regulator's own noise: the TPS7A94's 0.46 uVrms (10 Hz-100 kHz) and about 2 nV/rtHz beyond, to 20 MHz
     (figure 6-21, read): about 9 uVrms to 20 MHz, a high figure;
  2. the carrier's switcher ripple on the LDO's input, through its PSRR (parts.psrr_db): assumed 20 mVpp at
     0.5-3 MHz (the Brain-1's and the ECP5 board's bucks; a model gap: not measured);
  3. a neighbour on the same rail: its supply current's modulation (1 mA assumed: a CML part's supply current is
     constant to first order; 1 mA is 6 % of a flip-flop's 16 mA output) times the transfer impedance Z21 from
     the PDN model.
Outputs: rms jitter from 1, the spur on a 1.5 GHz line from 2 (PM sidebands at 20 log(beta / 2), beta = 2 pi f k v),
and from 3 the delay modulation in fs per mA at 1, 10, 100 MHz and 1 GHz.
Proposed specs (SIMULATION_PLAN.md 5): supply-induced random jitter <= 50 fs rms a part (it adds 12 % in RSS to the
clock's 0.1 ps, FRONTEND.md); spurs <= -80 dBc on any comb line (the 1e-4 line of JACOBS_2026_REQUIREMENTS rows 4
and 18); neighbour crosstalk <= 23 fs pk per mA at the pattern's lines (a -80 dBc sideband at 1.5 GHz).

    python3 sim/pi/jitter.py --board pod
"""
import argparse
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import parts as P  # noqa: E402

SENS = {  # part prefix in the port name: (typ ps/V, bound ps/V, source)
    "ADCLK944": (3.0, 5.5, "adclk944 PSR -3 ps/V; figure 5 -5.5 ps/V (power_paths.ADCLK)"),
    "NB7V52M": (None, 164.0, "not published; bound (350 - 200 ps) / (2.625 - 1.71 V) (power_paths.NB_TPD_BOUND_PS_PER_V)"),
    "LTC6957": (5.0, 60.0, "6957fb: 5 ps/V typ, 60 max (power_paths.LTC6957)"),
    "LMK1D1204": (None, 833.0, "not published; bound (575 - 300 ps) / (3.465 - 3.135 V): moves REFCLK only (eye centring)"),
    "LMX2572": (None, None, "not published (integrated LDOs); not computed"),
    "MC100EP196": (None, None, "the delay chip: not published"),
}
LDO_NOISE_VRMS = 9e-6
RIPPLE_VPP = 0.020
RIPPLE_F = (0.5e6, 1e6, 2e6, 3e6)
I_AGG = 1e-3
F_LINE = 1.5e9


def part_of(port):
    for k in SENS:
        if k in port:
            return k
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--board", default="pod", choices=["pod", "ecp5"])
    ap.add_argument("--tag", default="", help="(S3b) reads pdn_<board>_<tag>.json, writes jitter_<board>_<tag>.json")
    a = ap.parse_args()
    lab = a.board + ("_" + a.tag if a.tag else "")
    root = os.path.dirname(os.path.dirname(HERE))
    pdn = json.load(open(os.path.join(root, "build", "pi", "pdn_%s.json" % lab)))
    out = []
    for r in pdn:
        f = np.array(r["freqs"])
        names = r["ports"]
        for i, nm in enumerate(names):
            pt = part_of(nm)
            if pt is None:
                continue
            kt, kb, src = SENS[pt]
            row = dict(rail=r["rail"], port=nm, part=pt, sens_typ_ps_per_v=kt, sens_bound_ps_per_v=kb, sens_source=src)
            for lab, k in (("typ", kt), ("bound", kb)):
                if k is None:
                    continue
                kk = k * 1e-12
                row["ldo_noise_jitter_fs_%s" % lab] = round(kk * LDO_NOISE_VRMS * 1e15, 3)
                spur = []
                for fr in RIPPLE_F:
                    vpk = RIPPLE_VPP / 2 * 10 ** (-P.psrr_db(fr) / 20)
                    beta = 2 * math.pi * F_LINE * kk * vpk
                    spur.append(round(20 * math.log10(beta / 2), 1))
                row["ripple_spur_dbc_%s" % lab] = dict(zip(["%g MHz" % (x / 1e6) for x in RIPPLE_F], spur))
                xt = {}
                for j, other in enumerate(names):
                    if j == i:
                        continue
                    z21 = np.array(r["z"][i][j])
                    xt[other] = {"%g MHz" % (fq / 1e6): round(kk * I_AGG * float(np.interp(fq, f, z21)) * 1e15, 2)
                                 for fq in (1e6, 1e7, 1e8, 1e9)}
                row["crosstalk_fs_per_mA_%s" % lab] = xt
            out.append(row)
    dst = os.path.join(root, "build", "pi", "jitter_%s.json" % lab)
    json.dump(out, open(dst, "w"), indent=1)
    for row in out:
        print("%-9s %-28s typ %s / bound %s ps/V" % (row["rail"], row["port"], row["sens_typ_ps_per_v"], row["sens_bound_ps_per_v"]))
        for lab in ("typ", "bound"):
            if "ldo_noise_jitter_fs_%s" % lab in row:
                xt = row["crosstalk_fs_per_mA_%s" % lab]
                worst = max(((v2, o, fq) for o, d in xt.items() for fq, v2 in d.items()), default=(0, "", ""))
                print("   %-5s LDO noise %.3f fs rms; ripple spurs %s dBc; worst neighbour %.2f fs/mA (%s at %s)" % (
                    lab, row["ldo_noise_jitter_fs_%s" % lab], row["ripple_spur_dbc_%s" % lab], worst[0], worst[1], worst[2]))
    print("->", dst)


if __name__ == "__main__":
    main()
