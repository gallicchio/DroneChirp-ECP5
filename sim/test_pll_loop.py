#!/usr/bin/env python3
"""test_pll_loop.py - the loop model held against the textbook sum, written out apart from it.

A charge pump gives Icp / 2 pi amperes a radian, the VCO 2 pi Kvco radians a second a volt: the two 2 pi cancel, and the open-loop gain is
Icp Z(s) Kvco / (s N) with Kvco in Hz/V.  Until 2026-12-24 sim/pll_loop.py left the first one out, so every bandwidth it printed was about five
times too wide (a reviewer's finding).  A plain 2nd-order filter has a closed form for the crossover that this test uses as well.
    python3 sim/test_pll_loop.py"""
import cmath
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import pll_loop as P

bad = 0


def check(what, got, want, tol):
    global bad
    ok = abs(got - want) <= tol * abs(want)
    bad += not ok
    print("%s  %-62s %.5g (wanted %.5g)" % ("ok  " if ok else "FAIL", what, got, want))


V = dict(C1=330e-12, C2=100e-9, C3=2.2e-9, R2=150.0, R3=150.0)       # as fitted
for f, icp, n, kvco in ((1e3, 1.875e-3, 160, 64.6e6), (2e4, 1.875e-3, 160, 64.6e6), (1e5, 6.875e-3, 375, 42e6)):
    s = 2j * math.pi * f
    y3 = 1 / (V["R3"] + 1 / (s * V["C3"]))                           # node A's admittances, by hand
    za = 1 / (s * V["C1"] + 1 / (V["R2"] + 1 / (s * V["C2"])) + y3)
    z = za * y3 / (s * V["C3"])
    want = (icp / (2 * math.pi)) * z * (2 * math.pi * kvco / s) / n
    got = complex(np.atleast_1d(P.loop(np.array([f]), V, icp, n, kvco))[0])
    check("|open-loop gain| at %g Hz, Icp %g mA, N' %d" % (f, icp * 1e3, n), abs(got), abs(want), 1e-6)
    check("  its phase, degrees", math.degrees(cmath.phase(got)), math.degrees(cmath.phase(want)), 1e-6)
# a resistor alone above its zero: the loop crosses 1 at Icp R Kvco / (2 pi N) hertz
W = dict(C1=1e-18, C2=1.0, C3=1e-18, R2=150.0, R3=1e-3)
fc, _ = P.margins(W, 1.875e-3, 160, 64.6e6)
check("crossover of a plain resistor loop, Hz", fc, 1.875e-3 * 150 * 64.6e6 / (2 * math.pi * 160), 5e-3)
print("test_pll_loop: %s" % ("%d FAILED" % bad if bad else "all pass"))
sys.exit(bool(bad))
