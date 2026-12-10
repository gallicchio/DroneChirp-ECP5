#!/usr/bin/env python3
"""pll_loop.py - the LMX2572's loop filter, and this board's 5.000 GHz clock's phase noise and jitter.

Third-order passive filter in TI's figure 179 (LMX2572 data sheet section 8.1.11): C1 at CPout, R2 + C2 from
CPout to ground, R3 from CPout to Vtune, C3 at Vtune (">= 1.5 nF ... the VCO phase noise will be close to the
best it can be").  The filter on this board is the pod's (DroneChirp-TXR), designed there for the worst reference,
10 MHz (N = 375 at 3.75 GHz, Kvco 42 MHz/V), loop bandwidth 100 kHz, phase margin 60 degrees (Banerjee's method,
gamma = 1, T31 = 0.4), snapped to stocked values and checked as fitted (gen/levels.py asserts the fitted values).
This script redoes that design at the pod's point, so its first two cases and the top-level keys are the design
record, at 3.75 GHz.  The cases named "ECP5 firmware: ..." are what this board runs: 5.000 GHz on VCO4 (Kvco
64.6 MHz/V) with the plans firmware/tools/lmx2572_regs.py programs, each at its own charge-pump step.

Noise, from the data sheet (section 6.5) and the GPSDO's figures (DroneSDR/GPSDO-comparison; docs/PRIOR_WORK.md):
  reference  LBE-1421 at 10 MHz: -72/-101/-128/-147/-156/-159/-164 dBc/Hz at 1 Hz ... 1 MHz, scaled by 20 log N
  PLL        flat -232 + 20 log N + 10 log fPD; flicker -123.5 at 10 kHz, 20 log(fOUT / 1 GHz), falling 10 dB/decade
  VCO        open loop at 3.75 GHz: -87.5 / -111 / -131 / -150 dBc/Hz at 10 k / 100 k / 1 M / 10 MHz
             (the ECP5 cases use these 3.75 GHz figures unscaled, as firmware/src/gen/lmx2572_regs.h's do; the data
             sheet's 5 GHz VCO noise is not in the model)
Integrated from 1 kHz to 20 MHz (the band a 1.6 us window and its 5 ms average care about is far narrower:
lower offsets are the GPSDO's and common to every line).  The flight reference is 125 MHz (docs/review/DECISIONS.md,
2026-12-01); its noise is the LBE-1421's measured 10 MHz figures scaled to the carrier, as for every case, since its
own 125 MHz noise is not measured (firmware/README.md).

    python3 sim/pll_loop.py [--json build/pll_loop.json]

(gen/levels.py and firmware/tools/lmx2572_regs.py read build/pll_loop.json; the consistency audit of 2026-12-09
wrote this version's output to build/audit/pll_loop_proposed.json instead, with its diff.)
"""
import argparse
import json
import math
import os

import numpy as np

# DroneChirp-ECP5 (2026-11-25): 5.000 GHz on VCO4. Table 135 and equation 4: KVCO = 50 + (73 - 50) x (5000 - 4650) /
# (5200 - 4650) = 64.6 MHz/V. (The pod, DroneChirp-TXR: 42 MHz/V at 3.75 GHz.) The loop filter stays the pod's design
# (its parts are on the board): design() redoes it at the pod's point, and the "ECP5 firmware" cases give the bandwidth
# and margin it gives here.  KVCO and F_VCO are this board's (firmware/tools/lmx2572_regs.py's loop_check uses them).
KVCO = 64.6e6        # Hz/V at 5.0 GHz
KVCO_POD = 42e6      # the value the loop filter was designed with (3.75 GHz, N = 375)
F_VCO_POD = 3.75e9   # the pod's VCO, the design point
ICP = 6.875e-3       # A, CPG = 15 (the largest)
F_VCO = 5.0e9
F_PD = 10e6
N = F_VCO / F_PD
N_POD = F_VCO_POD / F_PD     # 375, the design's N
BW = 100e3
PM = 60.0
C3_MIN = 1.5e-9
STOCKED = dict(C2=100e-9)

# stocked C0G / film values to snap to (0402/0603 C0G up to 10 nF; the big C2 is a 0805 C0G or a film part)
E12 = [1.0, 1.2, 1.5, 1.8, 2.2, 2.7, 3.3, 3.9, 4.7, 5.6, 6.8, 8.2]


def e12(x):
    d = 10 ** math.floor(math.log10(x))
    return min((v * d for v in E12 + [10.0]), key=lambda v: abs(math.log(v / x)))


def design(bw=BW, pm=PM, c3=2.2e-9, t3_ratio=4.0):
    """Numerical design: C3 fixed at or above the data sheet's 1.5 nF, the third pole t3_ratio times the
    bandwidth (rejecting the 10 MHz reference's spurs), and C1, C2, R2, R3 chosen for the bandwidth and the
    phase margin.  Phase margin is read from the unwrapped open-loop phase."""
    from scipy import optimize

    def unpack(x):
        c1, c2, r2, r3 = np.exp(x)
        return dict(C1=c1, C2=c2, C3=c3, R2=r2, R3=r3)

    def cost(x):
        v = unpack(x)
        fc, pmv = margins(v, ICP, N_POD, KVCO_POD)
        t3 = v["R3"] * v["C3"]
        f3 = 1 / (2 * math.pi * t3)
        return [(fc - bw) / bw * 10, (pmv - pm) / 5, math.log(f3 / (t3_ratio * bw))]
    x0 = np.log([220e-12, 6.8e-9, 820.0, 200.0])
    r = optimize.least_squares(cost, x0, bounds=(np.log([10e-12, 0.5e-9, 50, 10]), np.log([10e-9, 1e-6, 20e3, 20e3])))
    return unpack(r.x)


def z_filter(f, v):
    """Transimpedance of the filter, Vtune / Icp, and the loop's open-loop gain."""
    s = 2j * math.pi * f
    zc = lambda c: 1 / (s * c)
    z2 = v["R2"] + zc(v["C2"])
    # node A (CPout): C1 || (R2 + C2) || (R3 + C3); Vtune = V_A * zc(C3) / (R3 + zc(C3))
    za = 1 / (1 / zc(v["C1"]) + 1 / z2 + 1 / (v["R3"] + zc(v["C3"])))
    return za * zc(v["C3"]) / (v["R3"] + zc(v["C3"]))


def loop(f, v, icp=ICP, n=N, kvco=KVCO):
    g = icp * z_filter(f, v) * 2 * math.pi * kvco / (2j * math.pi * f) / n
    return g


def margins(v, icp=ICP, n=N, kvco=KVCO):
    f = np.logspace(2, 8, 4000)
    g = loop(f, v, icp, n, kvco)
    i = int(np.argmin(np.abs(np.abs(g) - 1)))
    ph = np.degrees(np.unwrap(np.angle(g)))
    return float(f[i]), float(180 + ph[i])


def phase_noise(v, f, icp=ICP, n=N, f_pd=F_PD, kvco=KVCO, f_vco=F_VCO):
    g = loop(f, v, icp, n, kvco)
    h_cl = g / (1 + g)                    # reference, PLL: low-pass
    h_vco = 1 / (1 + g)                   # VCO: high-pass
    ref_f = np.array([1, 10, 100, 1e3, 1e4, 1e5, 1e6])
    ref_l = np.array([-72, -101, -128, -147, -156, -159, -164]) + 20 * math.log10(f_vco / 10e6)
    ref = np.interp(np.log10(f), np.log10(ref_f), ref_l)
    pll = 10 * np.log10(10 ** ((-232 + 20 * math.log10(n) + 10 * math.log10(f_pd)) / 10)
                        + 10 ** ((-123.5 + 20 * math.log10(f_vco / 1e9) - 10 * np.log10(f / 1e4)) / 10))
    vco_f = np.array([1e4, 1e5, 1e6, 1e7, 1e8])
    vco_l = np.array([-87.5, -111, -131, -150, -160])
    vco = np.interp(np.log10(f), np.log10(vco_f), vco_l, left=-87.5 + 30 * math.log10(1e4 / max(f.min(), 1)))
    vco = np.where(f < 1e4, -87.5 + 30 * np.log10(1e4 / f), vco)
    tot = 10 * np.log10(10 ** ((ref + 20 * np.log10(np.abs(h_cl))) / 10) + 10 ** ((pll + 20 * np.log10(np.abs(h_cl))) / 10)
                        + 10 ** ((vco + 20 * np.log10(np.abs(h_vco))) / 10))
    return tot


def jitter(tot, f, lo=1e3, hi=20e6, f_vco=F_VCO):
    sel = (f >= lo) & (f <= hi)
    p = np.trapezoid(10 ** (tot[sel] / 10), f[sel]) * 2
    return math.sqrt(p) / (2 * math.pi * f_vco)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json")
    a = ap.parse_args()
    v = design()
    fitted = {k: e12(x) for k, x in v.items()}
    # the stocked C0G parts (gen/parts.py): C2 is a 100 nF C0G 1206 (82 nF C0G is not stocked), C3 a 2.2 nF C0G 0402
    fitted.update(STOCKED)
    fc0, pm0 = margins(v, ICP, N_POD, KVCO_POD)
    fc1, pm1 = margins(fitted, ICP, N_POD, KVCO_POD)
    print("design (the pod's: 10 MHz reference, %.2f GHz, N = %.0f, Icp %.3f mA, Kvco %.0f MHz/V): %s" % (
        F_VCO_POD / 1e9, N_POD, ICP * 1e3, KVCO_POD / 1e6, ", ".join("%s %s" % (k, ("%.3g pF" % (x * 1e12)) if k[0] == "C" else ("%.3g ohm" % x)) for k, x in v.items())))
    print("  as designed: bandwidth %.1f kHz, phase margin %.1f deg" % (fc0 / 1e3, pm0))
    print("fitted (E12): %s" % ", ".join("%s %s" % (k, ("%.3g pF" % (x * 1e12)) if k[0] == "C" else ("%.3g ohm" % x)) for k, x in fitted.items()))
    print("  as fitted:   bandwidth %.1f kHz, phase margin %.1f deg; C3 %s 1.5 nF" % (fc1 / 1e3, pm1, ">=" if fitted["C3"] >= C3_MIN else "<"))
    f = np.logspace(0, 7.5, 3000)
    out = {}
    # The first two cases are the pod's design record at 3.75 GHz, Kvco 42 MHz/V, with the charge pump scaled exactly
    # with N (gen/levels.py prints the first on the schematic).  The rest are this board at 5.000 GHz, Kvco 64.6 MHz/V,
    # with the plans the firmware programs (firmware/tools/lmx2572_regs.py PLANS and firmware/src/gen/lmx2572_regs.h:
    # SYNC mode needs N = N'/2 an integer, and Table 2's charge-pump steps are coarse), the 125 MHz flight reference
    # first (the owner, 2026-12-01; docs/review/DECISIONS.md).  N' = fVCO / fPD, as the loop sees it.
    ecp5 = []
    for name, fpd, icp_fixed, f_vco, kvco in (
            ("10 MHz reference", 10e6, None, F_VCO_POD, KVCO_POD),
            ("100 MHz reference (fPD 125 MHz via the doubler is not used; fPD 50 MHz)", 50e6, None, F_VCO_POD, KVCO_POD),
            ("ECP5 firmware: 125 MHz flight reference, fPD 31.25 MHz (R 4), N' 160, PLL_N 80, CPG 3 = 1.875 mA",
             31.25e6, 1.875e-3, F_VCO, KVCO),
            ("ECP5 firmware: 10 MHz lab reference, fPD 10 MHz (R 1), N' 500, PLL_N 250, CPG 14 = 6.25 mA",
             10e6, 6.25e-3, F_VCO, KVCO),
            ("ECP5 firmware: 25 MHz reference, fPD 25 MHz (R 1), N' 200, PLL_N 100, CPG 4 = 2.5 mA",
             25e6, 2.5e-3, F_VCO, KVCO),
            ("ECP5 firmware: 50 or 100 MHz reference, fPD 50 MHz (R 1 or 2), N' 100, PLL_N 50, CPG 2 = 1.25 mA",
             50e6, 1.25e-3, F_VCO, KVCO)):
        n = f_vco / fpd
        icp = ICP * n / N_POD if icp_fixed is None else icp_fixed
        fc, pm = margins(fitted, icp, n, kvco)
        tot = phase_noise(fitted, f, icp, n, fpd, kvco, f_vco)
        j = jitter(tot, f, f_vco=f_vco)
        out[name] = dict(n=n, icp_ma=icp * 1e3, bw_khz=fc / 1e3, pm_deg=pm, jitter_fs=j * 1e15,
                         pn={"%g" % x: float(np.interp(math.log10(x), np.log10(f), tot)) for x in (1e2, 1e3, 1e4, 1e5, 1e6, 1e7)})
        if icp_fixed is not None:
            out[name].update(f_vco_hz=f_vco, kvco_hz_per_v=kvco, f_pd_hz=fpd)
            ecp5.append((fc, pm))
        print("%s: N %.1f, Icp %.3f mA, bandwidth %.1f kHz, margin %.1f deg; %.2f GHz phase noise %s dBc/Hz at 100 Hz..10 MHz; "
              "jitter %.0f fs rms (1 kHz-20 MHz)" % (name, n, icp * 1e3, fc / 1e3, pm, f_vco / 1e9,
                                                     "/".join("%.0f" % x for x in out[name]["pn"].values()), j * 1e15))
    ok = 50 <= pm1 <= 70 and 70e3 <= fc1 <= 130e3 and fitted["C3"] >= C3_MIN
    # the same targets for every plan this board runs
    ok_ecp5 = all(50 <= pm <= 70 and 70e3 <= fc <= 130e3 for fc, pm in ecp5)
    if a.json:
        os.makedirs(os.path.dirname(os.path.abspath(a.json)), exist_ok=True)
        json.dump(dict(designed=v, fitted=fitted, bw_hz=fc1, pm_deg=pm1, cases=out, ok=ok, ok_ecp5=ok_ecp5),
                  open(a.json, "w"), indent=1)
    if not ok:
        raise SystemExit("pll_loop: the fitted filter is outside its targets")
    if not ok_ecp5:
        raise SystemExit("pll_loop: a plan this board's firmware programs is outside the targets")


if __name__ == "__main__":
    main()
