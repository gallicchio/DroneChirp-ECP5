#!/usr/bin/env python3
"""pattern_notch_check.py - how deep can a 6000-bit pattern notch the drone's own GNSS bands, band by band?

docs/gnss_timing/FRONTEND.md section 4.  A quick check with sim/onebit_spectra.py's design() search, not the
pattern study: for the chosen bands B, C and D it designs a pattern with notches over whole GNSS groups (not just
+-12 MHz around the three GPS carriers), and reports the mean level in each group relative to the in-band mean.

Groups notched:
  L1 group 1559-1610 MHz (GPS L1, Galileo E1, BeiDou B1I/B1C, GLONASS G1): the pod's sampler and the ZED-F9P;
  L2 group 1197-1257 MHz (Galileo E5b, BeiDou B2I, GPS L2C, GLONASS G2): the ZED-F9P's second band;
  optionally L5/E5a 1164-1191 MHz (only a tri-band pod front end or an L1/L5 receiver needs it).

Usage:  python3 sim/gnss_timing/pattern_notch_check.py [--passes 25]
Writes: build/gnss_timing/pattern_notch_check.json and the patterns as build/gnss_timing/pattern_<case>.txt
"""
import json, os, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "sim"))
import onebit_spectra as ob  # noqa: E402

OUT = os.path.join(ROOT, "build", "gnss_timing")
GROUPS = {"L5/E5a": (1164e6, 1191e6), "E5b/B2I": (1197e6, 1217e6), "L2C": (1215.6e6, 1239.6e6),
          "G2": (1242e6, 1251e6), "E6/B3": (1258e6, 1300e6), "B1I": (1559e6, 1563.4e6),
          "L1/E1": (1563.4e6, 1587.4e6), "G1": (1597e6, 1610e6)}


def centres(ranges, step=2e6):
    """Notch centres every 2 MHz with a 1.5 MHz half-width: covers each range with no gaps."""
    out = {}
    for lo, hi in ranges:
        for i, c in enumerate(np.arange(lo + 1e6, hi, step)):
            out["%.0f" % c] = c
    return out


def levels(bits, band):
    n = len(bits)
    X = np.fft.rfft(bits)
    f = np.fft.rfftfreq(n, 1 / ob.FB)
    p = np.abs(X) ** 2 * np.sinc(f / ob.FB) ** 2
    inb = (f >= band[0]) & (f <= band[1])
    for lo, hi in GROUPS.values():
        inb &= ~((f >= lo) & (f <= hi))
    ref = p[inb].mean()
    frac = p[inb].sum() / p[1:].sum()
    res = {g: round(10 * np.log10(p[(f >= lo) & (f <= hi)].mean() / ref), 1) for g, (lo, hi) in GROUPS.items()}
    return res, round(float(frac), 3)


def main(argv):
    passes = int(argv[argv.index("--passes") + 1]) if "--passes" in argv else 25
    cases = {
        "B_200-1100_no_notch": ((200e6, 1100e6), []),
        "B_200-1100_notch_1164-1257_1559-1610": ((200e6, 1100e6), [(1164e6, 1257e6), (1559e6, 1610e6)]),
        "C_900-1875_L1grp": ((900e6, 1875e6), [(1559e6, 1610e6)]),
        "C_900-1875_L1grp_L2grp": ((900e6, 1875e6), [(1559e6, 1610e6), (1197e6, 1257e6)]),
        "D_200-1875_L1grp": ((200e6, 1875e6), [(1559e6, 1610e6)]),
        "D_200-1875_L1grp_L2grp": ((200e6, 1875e6), [(1559e6, 1610e6), (1197e6, 1257e6)]),
        "D_200-1875_L1grp_L2grp_L5": ((200e6, 1875e6), [(1559e6, 1610e6), (1197e6, 1257e6), (1164e6, 1191e6)]),
    }
    os.makedirs(OUT, exist_ok=True)
    out = {}
    for name, (band, notches) in cases.items():
        ob.F_LO, ob.F_HI = band
        ob.GPS = centres(notches) if notches else {"spare": 1872e6}   # design() needs one notch
        ob.NOTCH_HALF = 1.5e6
        bits = ob.design(n=6000, passes=passes, w_notch=3.0)
        lv, frac = levels(bits, band)
        out[name] = {"band_hz": band, "notched": notches, "in_band_fraction": frac, "group_level_db": lv}
        open(os.path.join(OUT, "pattern_%s.txt" % name), "w").write("".join("1" if b > 0 else "0" for b in bits) + "\n")
        print("%-28s in band %.2f  %s" % (name, frac, "  ".join("%s %+.1f" % kv for kv in lv.items())), flush=True)
    json.dump(out, open(os.path.join(OUT, "pattern_notch_check.json"), "w"), indent=1)


if __name__ == "__main__":
    main(sys.argv[1:])
