#!/usr/bin/env python3
"""pll_loop.py - the LMX2572's loop filter, and the 3.75 GHz clock's phase noise and jitter.

Third-order passive filter in TI's figure 179 (LMX2572 data sheet section 8.1.11): C1 at CPout, R2 + C2 from
CPout to ground, R3 from CPout to Vtune, C3 at Vtune (">= 1.5 nF ... the VCO phase noise will be close to the
best it can be").  Designed for the worst reference, 10 MHz (N = 375), loop bandwidth 100 kHz, phase margin
60 degrees (Banerjee's method, gamma = 1, T31 = 0.4); snapped to stocked values and checked as fitted.  With a
faster reference the firmware scales the charge pump with N, so the loop's gain, bandwidth and margin stay put.

Noise, from the data sheet (section 6.5) and the GPSDO's figures (DroneSDR/GPSDO-comparison; docs/PRIOR_WORK.md):
  reference  LBE-1421 at 10 MHz: -72/-101/-128/-147/-156/-159/-164 dBc/Hz at 1 Hz ... 1 MHz, scaled by 20 log N
  PLL        flat -232 + 20 log N + 10 log fPD; flicker -123.5 at 10 kHz, 20 log(fOUT / 1 GHz), falling 10 dB/decade
  VCO        open loop at 3.75 GHz: -87.5 / -111 / -131 / -150 dBc/Hz at 10 k / 100 k / 1 M / 10 MHz
Integrated from 1 kHz to 20 MHz (the band a 1.6 us window and its 5 ms average care about is far narrower:
lower offsets are the GPSDO's and common to every line).

    python3 sim/pll_loop.py [--json build/pll_loop.json]
"""
import argparse
import json
import math
import os

import numpy as np

# DroneChirp-ECP5 (2026-11-25): 5.000 GHz on VCO4. Table 135 and equation 4: KVCO = 50 + (73 - 50) x (5000 - 4650) /
# (5200 - 4650) = 64.6 MHz/V. (The pod, DroneChirp-TXR: 42 MHz/V at 3.75 GHz.) The loop filter stays the pod's design
# (its parts are on the board); `check` shows the bandwidth and margin it gives here.
KVCO = 64.6e6        # Hz/V at 5.0 GHz
KVCO_POD = 42e6      # the value the loop filter was designed with (3.75 GHz, N = 375)
ICP = 6.875e-3       # A, CPG = 15 (the largest)
F_VCO = 5.0e9
F_PD = 10e6
N = F_VCO / F_PD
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
        fc, pmv = margins(v)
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


def loop(f, v, icp=ICP, n=N):
    g = icp * z_filter(f, v) * 2 * math.pi * KVCO / (2j * math.pi * f) / n
    return g


def margins(v, icp=ICP, n=N):
    f = np.logspace(2, 8, 4000)
    g = loop(f, v, icp, n)
    i = int(np.argmin(np.abs(np.abs(g) - 1)))
    ph = np.degrees(np.unwrap(np.angle(g)))
    return float(f[i]), float(180 + ph[i])


def phase_noise(v, f, icp=ICP, n=N, f_pd=F_PD):
    g = loop(f, v, icp, n)
    h_cl = g / (1 + g)                    # reference, PLL: low-pass
    h_vco = 1 / (1 + g)                   # VCO: high-pass
    ref_f = np.array([1, 10, 100, 1e3, 1e4, 1e5, 1e6])
    ref_l = np.array([-72, -101, -128, -147, -156, -159, -164]) + 20 * math.log10(F_VCO / 10e6)
    ref = np.interp(np.log10(f), np.log10(ref_f), ref_l)
    pll = 10 * np.log10(10 ** ((-232 + 20 * math.log10(n) + 10 * math.log10(f_pd)) / 10)
                        + 10 ** ((-123.5 + 20 * math.log10(F_VCO / 1e9) - 10 * np.log10(f / 1e4)) / 10))
    vco_f = np.array([1e4, 1e5, 1e6, 1e7, 1e8])
    vco_l = np.array([-87.5, -111, -131, -150, -160])
    vco = np.interp(np.log10(f), np.log10(vco_f), vco_l, left=-87.5 + 30 * math.log10(1e4 / max(f.min(), 1)))
    vco = np.where(f < 1e4, -87.5 + 30 * np.log10(1e4 / f), vco)
    tot = 10 * np.log10(10 ** ((ref + 20 * np.log10(np.abs(h_cl))) / 10) + 10 ** ((pll + 20 * np.log10(np.abs(h_cl))) / 10)
                        + 10 ** ((vco + 20 * np.log10(np.abs(h_vco))) / 10))
    return tot


def jitter(tot, f, lo=1e3, hi=20e6):
    sel = (f >= lo) & (f <= hi)
    p = np.trapezoid(10 ** (tot[sel] / 10), f[sel]) * 2
    return math.sqrt(p) / (2 * math.pi * F_VCO)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json")
    a = ap.parse_args()
    v = design()
    fitted = {k: e12(x) for k, x in v.items()}
    # the stocked C0G parts (gen/parts.py): C2 is a 100 nF C0G 1206 (82 nF C0G is not stocked), C3 a 2.2 nF C0G 0402
    fitted.update(STOCKED)
    fc0, pm0 = margins(v)
    fc1, pm1 = margins(fitted)
    print("design (10 MHz reference, N = %.0f, Icp %.3f mA, Kvco %.0f MHz/V): %s" % (
        N, ICP * 1e3, KVCO / 1e6, ", ".join("%s %s" % (k, ("%.3g pF" % (x * 1e12)) if k[0] == "C" else ("%.3g ohm" % x)) for k, x in v.items())))
    print("  as designed: bandwidth %.1f kHz, phase margin %.1f deg" % (fc0 / 1e3, pm0))
    print("fitted (E12): %s" % ", ".join("%s %s" % (k, ("%.3g pF" % (x * 1e12)) if k[0] == "C" else ("%.3g ohm" % x)) for k, x in fitted.items()))
    print("  as fitted:   bandwidth %.1f kHz, phase margin %.1f deg; C3 %s 1.5 nF" % (fc1 / 1e3, pm1, ">=" if fitted["C3"] >= C3_MIN else "<"))
    f = np.logspace(0, 7.5, 3000)
    out = {}
    for name, fpd in (("10 MHz reference", 10e6), ("100 MHz reference (fPD 125 MHz via the doubler is not used; fPD 50 MHz)", 50e6)):
        n = F_VCO / fpd
        icp = ICP * n / N
        fc, pm = margins(fitted, icp, n)
        tot = phase_noise(fitted, f, icp, n, fpd)
        j = jitter(tot, f)
        out[name] = dict(n=n, icp_ma=icp * 1e3, bw_khz=fc / 1e3, pm_deg=pm, jitter_fs=j * 1e15,
                         pn={"%g" % x: float(np.interp(math.log10(x), np.log10(f), tot)) for x in (1e2, 1e3, 1e4, 1e5, 1e6, 1e7)})
        print("%s: N %.1f, Icp %.2f mA, bandwidth %.0f kHz, margin %.0f deg; 3.75 GHz phase noise %s dBc/Hz at 100 Hz..10 MHz; "
              "jitter %.0f fs rms (1 kHz-20 MHz)" % (name, n, icp * 1e3, fc / 1e3, pm, "/".join("%.0f" % x for x in out[name]["pn"].values()), j * 1e15))
    ok = 50 <= pm1 <= 70 and 70e3 <= fc1 <= 130e3 and fitted["C3"] >= C3_MIN
    if a.json:
        os.makedirs(os.path.dirname(os.path.abspath(a.json)), exist_ok=True)
        json.dump(dict(designed=v, fitted=fitted, bw_hz=fc1, pm_deg=pm1, cases=out, ok=ok), open(a.json, "w"), indent=1)
    if not ok:
        raise SystemExit("pll_loop: the fitted filter is outside its targets")


if __name__ == "__main__":
    main()
