#!/usr/bin/env python3
"""bias_lb.py - the flip-flops' output DC feed and DC blocks for the switched low band (10 MHz-1.5 GHz), and
budget.py's loopback and level checks re-run across that band.

Each NB7V52M output (Q, Q-bar) has today a 100 nH wire-wound choke (LQW18ANR10G00D) to +2V5_CML as its DC path,
and a 1 nF C0G block into the balun.  100 nH is 6.3 ohm at 10 MHz: it shorts the low band's node.  The brief:
|Z| >= about 200 ohm from 10 MHz to 1.5 GHz (>= 3.2 uH at 10 MHz), no resonance dips, stocked parts (>= 1000),
about 16 mA a leg into +2V5_CML.

The feed here is a string of stages in series, the 100 nH nearest the output (it keeps everything above 300 MHz as
it was), then larger chokes, each a parallel resonance above which it turns into its winding capacitance.  Where one
stage's capacitance meets the inductance of the stages nearer the output there is a series resonance, a dip; a
resistor across each larger choke damps it.  The script searches the stocked parts and the E12/E24 resistors for the
string whose worst |Z| (over the parts' tolerances and their self-capacitance from half to 1.4 x its data-sheet
bound) is largest from 10 MHz to 1.5 GHz, and then re-runs budget.py's sections 2 and 3 at each frequency.

Models (data-sheet numbers; Murata gives typical curves only for the 100 nH):
  LQW18ANR10G00D   100 nH +-2 %, 0.68 ohm, SRF >= 1.8 GHz (filters_lb.WireWound, Cp 0.085 pF)
  LQW18AN R33/R47  330/470 nH +-2 %, 5.5/7 ohm, SRF >= 0.8 GHz at 390 nH (Cp 0.085-0.10 pF)
  LQW18CNR47J      470 nH +-5 %, 0.45 ohm, Cp about 0.2 pF (filters_lb's estimate)
  LQH2MCN100K02L   10 uH +-10 %, 1.2 ohm, SRF >= 48 MHz: Cp <= 1.1 pF; ferrite drum, Q taken as 15
  LQH2MCN4R7M02L   4.7 uH +-20 %, 0.8 ohm, SRF >= 60 MHz: Cp <= 1.5 pF
  the node between two stages carries 0.15 pF of pads to ground, which adds to the far stage's Cp

    python3 sim/bias_lb.py [--json build/bias_lb.json]
"""
import argparse
import itertools
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import rfparts as rp  # noqa: E402
import budget as B    # noqa: E402   sections 2 and 3: the flip-flop's current, the node, the tap, the balun
from filters_lb import WireWound  # noqa: E402

F = np.unique(np.concatenate([np.geomspace(1e6, 10e6, 21), np.geomspace(10e6, 1.5e9, 400), np.geomspace(1.5e9, 4e9, 60)]))
BAND = (10e6, 1.5e9)
C_PAD = 0.15e-12                  # each junction between two stages: two pads over L2


class Choke:
    """L with DCR and a flat core-loss Q, across Cp."""

    def __init__(self, l, cp, dcr, q=15.0):
        self.l, self.cp, self.dcr, self.q = l, cp, dcr, q

    def z(self, f, scale=1.0, cp_scale=1.0):
        w = 2 * np.pi * f
        l = self.l * scale
        zl = 1j * w * l + self.dcr + w * l / self.q
        return 1 / (1 / zl + 1j * w * self.cp * cp_scale)


class WW:
    """A filters_lb.WireWound with a tolerance and a self-capacitance scale."""

    def __init__(self, l, fam, dcr):
        self.l, self.fam, self.dcr = l, fam, dcr

    def z(self, f, scale=1.0, cp_scale=1.0):
        p = WireWound(self.l * scale, self.fam, self.dcr)
        p.cp *= cp_scale
        return p.z(f)


# name: (part, tolerance, LCSC, stock on 2026-11-22, package)
PARTS = {
    "LQW18ANR10G00D": (WW(100e-9, "LQW18AN", 0.68), 0.02, "C98088", 35379, "0603"),
    "LQW18ANR33G00D": (WW(330e-9, "LQW18AN", 5.5), 0.02, "C162651", 19132, "0603"),
    "LQW18ANR47G00D": (WW(470e-9, "LQW18AN", 7.0), 0.02, "C113132", 12401, "0603"),
    "LQW18CNR47J00D": (WW(470e-9, "LQW18CN", 0.45), 0.05, "C341701", 19685, "0603"),
    "LQH2MCN100K02L": (Choke(10e-6, 1.1e-12, 1.2), 0.10, "C91613", 5291, "0806"),
    "LQH2MCN4R7M02L": (Choke(4.7e-6, 1.5e-12, 0.8), 0.20, "C91615", 1309, "0806"),
}
RES = {"none": None, 220: "C25091", 240: "C25094", 270: "C25099", 330: "C25104", 470: "C25117", 680: "C25130",
       1000: "C11702"}                   # 0402 1 % thick film, JLCPCB Basic or Preferred except 240 and 270


def feed_z(f, stages, corner=None):
    """|Z| of a string of stages [(part name, damping R or None)], nearest the output first.  corner: per-stage
    (L scale, Cp scale).  Each junction carries C_PAD to ground; the far end is +2V5_CML (AC ground)."""
    corner = corner or [(1.0, 1.0)] * len(stages)
    z = np.zeros(len(f), complex)                     # impedance looking from the output towards the rail
    for (name, r), (ls, cs) in reversed(list(zip(stages, corner))):
        zs = PARTS[name][0].z(f, ls, cs)
        if r:
            zs = 1 / (1 / zs + 1 / rp.Resistor(r).z(f))
        z = z + zs
        if (name, r) != stages[0]:
            z = 1 / (1 / z + 1j * 2 * np.pi * f * C_PAD)
    return z


def corners(stages):
    """Every part at either end of its tolerance, its self-capacitance at 0.5 x and 1.4 x its bound."""
    per = [[(1 - PARTS[n][1], 0.5), (1 + PARTS[n][1], 0.5), (1 - PARTS[n][1], 1.4), (1 + PARTS[n][1], 1.4), (1.0, 1.0)]
           for n, _ in stages]
    return list(itertools.product(*per))


def worst_z(stages, band=BAND):
    sel = (F >= band[0]) & (F <= band[1])
    w = np.inf
    for c in corners(stages):
        w = min(w, np.abs(feed_z(F, stages, c))[sel].min())
    return w


def search():
    """Two- and three-stage strings, the 100 nH first; the damping resistors from RES."""
    big = ["LQH2MCN100K02L", "LQH2MCN4R7M02L"]
    mid = ["LQW18ANR33G00D", "LQW18ANR47G00D", "LQW18CNR47J00D"]
    rs = [r for r in RES if r != "none"]
    out = []
    for b in big:
        for rb in rs + [None]:
            st = [("LQW18ANR10G00D", None), (b, rb)]
            out.append((worst_z(st), st))
            for m in mid:
                for rm in rs + [None]:
                    st3 = [("LQW18ANR10G00D", None), (m, rm), (b, rb)]
                    out.append((worst_z(st3), st3))
    out.sort(key=lambda t: -t[0])
    return out


# ---- budget.py's sections 2 and 3 across frequency ----------------------------------------------------------------
def node(f, z_feed, c_block=10e-9, block_esl=0.30e-9, block_tand=1e-3):
    """Each output's node: the chip's 50 ohm, the feed, the DC block into the balun's 25 ohm, the 22 ohm tap and
    100 nF into the receiver's 50 ohm.  Returns (node impedance, gain to the balun side, gain to the receiver)
    with the flip-flop's output current as the source."""
    zb = rp.Capacitor(c_block, esl=block_esl, tand=block_tand).z(f) + B.R_BALUN_SIDE
    zt = rp.Resistor(B.R_TAP).z(f) + rp.Capacitor(100e-9, esl=0.30e-9, tand=0.025).z(f) + B.R_RX_SIDE
    y = 1 / B.RT_OUT + 1 / z_feed + 1 / zb + 1 / zt
    zn = 1 / y
    return zn, zn * B.R_BALUN_SIDE / zb, zn * B.R_RX_SIDE / zt


def checks(z_feed, label, c_block=10e-9, block_tand=1e-3):
    zn, gb, gr = node(F, z_feed, c_block, block_tand=block_tand)
    flat_b = B.r_node                          # budget.py: the node with an ideal feed, all resistive
    flat_r = B.r_node * B.R_RX_SIDE / (B.R_TAP + B.R_RX_SIDE)
    d_bal = rp.db(gb / flat_b)
    d_rx = rp.db(gr / flat_r)
    sel = (F >= BAND[0]) & (F <= BAND[1])
    v_rx_worst = B.R["flipflop"]["v_rx_worst_mvppd"] * 10 ** (d_rx / 20)
    p_bal = {k: B.dbm(B.p_balun[k]) + d_bal for k in ("min", "typ")}
    i = np.argmin(v_rx_worst[sel])
    res = dict(label=label,
               feed_min_ohm=float(np.abs(z_feed[sel]).min()), feed_min_at_mhz=float(F[sel][np.argmin(np.abs(z_feed[sel]))] / 1e6),
               node_dev_db=[float(d_bal[sel].min()), float(d_bal[sel].max())],
               into_balun_dbm_min_part=[float(p_bal["min"][sel].min()), float(p_bal["min"][sel].max())],
               into_balun_dbm_typ_part=[float(p_bal["typ"][sel].min()), float(p_bal["typ"][sel].max())],
               loopback_worst_mvppd=float(v_rx_worst[sel].min()), loopback_worst_at_mhz=float(F[sel][i] / 1e6),
               loopback_over_150=float(v_rx_worst[sel].min() / 150.0),
               loopback_check_1p25=bool(v_rx_worst[sel].min() >= 1.25 * 150.0),
               loopback_check_1p0=bool(v_rx_worst[sel].min() >= 150.0))
    for fm in (10, 20, 50, 100, 300, 1000, 1500):
        j = np.argmin(abs(F - fm * 1e6))
        res["at %d MHz" % fm] = dict(feed_ohm=float(abs(z_feed[j])), into_balun_db=float(d_bal[j]), loopback_mvppd=float(v_rx_worst[j]))
    return res


def dips(z, band=BAND):
    """Local minima of |Z| inside the band (a resonance dip shows as one)."""
    a = np.abs(z)
    sel = np.where((F >= band[0]) & (F <= band[1]))[0]
    out = []
    for k in sel[1:-1]:
        if a[k] < a[k - 1] and a[k] < a[k + 1]:
            out.append((float(F[k] / 1e6), float(a[k])))
    return out


def tap_variant(z_feed, r_tap):
    """The loopback's worst part with another tap resistor (budget.py chose 22 ohm for the ideal feed)."""
    r0 = B.R_TAP
    try:
        B.R_TAP = r_tap
        r_node = B.par(B.RT_OUT, B.R_BALUN_SIDE, r_tap + B.R_RX_SIDE)
        v_flat = 2 * B.I_FF["min"] * r_node * B.R_RX_SIDE / (r_tap + B.R_RX_SIDE) * 10 ** (-B.LOSS_TO_RX_DB / 20)
        zn, gb, gr = node(F, z_feed)
        flat_r = r_node * B.R_RX_SIDE / (r_tap + B.R_RX_SIDE)
        sel = (F >= BAND[0]) & (F <= BAND[1])
        v = 1e3 * v_flat * np.abs(gr[sel]) / flat_r
        return dict(r_tap=r_tap, loopback_worst_mvppd=float(v.min()), over_150=float(v.min() / 150),
                    into_balun_db_vs_22=float(20 * np.log10(r_node / B.r_node)))
    finally:
        B.R_TAP = r0


# ---- levels at the jack, both bands (budget.py section 3, with the switched filters' own loss) ------------------------
def lb_pattern(n=6000, band=(10e6, 250e6)):
    """A 6000-bit pattern for the low band by onebit_spectra.design() (no GPS notches: none is in band); returns
    its fraction of power in band, the high band's equivalent of budget.PAT["frac_in_band"]."""
    import onebit_spectra as ob
    lo, hi = ob.F_LO, ob.F_HI
    try:
        ob.F_LO, ob.F_HI = band
        x = ob.design(n=n, seed=1, passes=60, w_notch=0.0)
        m = ob.metrics("low band", x)
    finally:
        ob.F_LO, ob.F_HI = lo, hi
    runs, k = [], 1
    for i in range(1, 2 * n):
        if x[i % n] == x[(i - 1) % n]:
            k += 1
        else:
            runs.append(k)
            k = 1
    return dict(frac_in_band=float(m["in_band_fraction"]), lines=int(m["used"].sum()), ripple_pp_db=float(m["ripple_pp_db"]),
                longest_run_bits=int(max(runs)), bits="".join("1" if v > 0 else "0" for v in x))


def levels(feed_dev_db):
    """In-band power at the jack at 0 dB of attenuation, as budget.py computes it, for the high band through the
    switches and for the low band; the filter's loss is the switched filter's mean in-band loss from
    build/filter_lb_design.json (filters_lb.py), the feed's from this script."""
    d = json.load(open(os.path.join(HERE, "..", "build", "filter_lb_design.json")))
    il_lb = d["mean_in_band_loss_db"]["lb"]
    il_hb = d["mean_in_band_loss_db"]["hb"]
    pat = lb_pattern()
    il_other = B.IL["balun"] + B.IL["coupler"] + B.IL["dsa"] + B.IL["esd_and_line"]
    out = {}
    for band, frac, il_f, dev in (("hb as budget.py has it", B.PAT["frac_in_band"], B.IL["filter"], 0.0),
                                  ("hb through the switches", B.PAT["frac_in_band"], il_hb, 0.0),
                                  ("lb", pat["frac_in_band"], il_lb, feed_dev_db)):
        o = {}
        for k in ("min", "typ"):
            p0 = B.dbm(B.p_balun[k]) + dev + B.db10(frac) - il_other - il_f - B.PAD_DB
            o[k] = dict(jack_dbm_dsa0=p0, jack_dbm_dsamax=p0 - B.DSA_RANGE[1],
                        detector_dbm=B.dbm(B.p_balun[k]) + dev - B.IL["balun"] - il_f + B.db10(min(frac + 0.02, 1.0)) - B.COUPLING_DB)
        o["filter_loss_db"] = il_f
        o["frac_in_band"] = frac
        out[band] = o
    out["lb"]["lines"] = pat["lines"]
    out["lb"]["per_line_dbm_dsa0_typ"] = out["lb"]["typ"]["jack_dbm_dsa0"] - B.db10(pat["lines"])
    out["lb"]["pattern_longest_run_bits"] = pat["longest_run_bits"]
    out["lb"]["pattern_ripple_pp_db"] = pat["ripple_pp_db"]
    open(os.path.join(HERE, "..", "build", "pattern_lb_6000.txt"), "w").write(pat["bits"] + "\n")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", default=os.path.join(HERE, "..", "build", "bias_lb.json"))
    a = ap.parse_args()
    ranked = search()
    print("feed strings, worst |Z| from 10 MHz to 1.5 GHz over the corners (best first):")
    for wz, st in ranked[:12]:
        print("  %6.0f ohm  %s" % (wz, "  +  ".join("%s%s" % (n, (" || %d" % r) if r else "") for n, r in st)))
    two = [t for t in ranked if len(t[1]) == 2]
    print("  best two-stage: %6.0f ohm  %s" % (two[0][0], two[0][1]))
    choice = ranked[0][1]
    # prefer the best string that uses Basic or Preferred resistors only, if it gives up less than 5 %
    basic = [t for t in ranked if all(r in (None, 220, 330, 470, 680, 1000, 100) for _, r in t[1])]   # no setup fee
    if basic and basic[0][0] >= 0.95 * ranked[0][0]:
        choice = basic[0][1]
    z_new = feed_z(F, choice)
    z_old = PARTS["LQW18ANR10G00D"][0].z(F)
    print("\nchosen: %s" % "  +  ".join("%s%s" % (n, (" || %d ohm" % r) if r else "") for n, r in choice))
    print("  nominal |Z|: " + ", ".join("%g MHz %.0f" % (fm, abs(np.interp(fm * 1e6, F, np.abs(z_new)))) for fm in (1, 3, 10, 20, 50, 100, 200, 300, 500, 1000, 1500, 2000, 3000)))
    print("  worst |Z| 10 MHz-1.5 GHz over the corners: %.0f ohm; dips (local minima) at nominal: %s" % (worst_z(choice), dips(z_new)))
    print("  DC: %.2f ohm of winding, %.0f mV at 16 mA" % (sum(PARTS[n][0].dcr for n, _ in choice), 16 * sum(PARTS[n][0].dcr for n, _ in choice)))
    res = {}
    for label, z, cb, td in (("today: 100 nH, 1 nF C0G", z_old, 1e-9, 1e-3),
                             ("new feed, 10 nF C0G blocks", z_new, 10e-9, 1e-3),
                             ("new feed, 100 nF X7R blocks", z_new, 80e-9, 0.025)):
        r = checks(z, label, cb, td)
        res[label] = r
        print("\n  %s" % label)
        print("    feed |Z| min %.0f ohm at %.0f MHz; into the balun %.2f to %.2f dB against budget.py's flat node"
              % (r["feed_min_ohm"], r["feed_min_at_mhz"], r["node_dev_db"][0], r["node_dev_db"][1]))
        print("    into the balun: min part %.2f to %.2f dBm, typ %.2f to %.2f dBm"
              % (*r["into_balun_dbm_min_part"], *r["into_balun_dbm_typ_part"]))
        print("    loopback, worst part after %.1f dB of line: %.0f mVppd at %.0f MHz = %.2f x 150 (budget.py asks 1.25 x): %s"
              % (B.LOSS_TO_RX_DB, r["loopback_worst_mvppd"], r["loopback_worst_at_mhz"], r["loopback_over_150"],
                 "ok" if r["loopback_check_1p25"] else ("FAIL (above the receiver's 150 minimum)" if r["loopback_check_1p0"] else "FAIL")))
        for fm in (10, 20, 50, 100, 300, 1000, 1500):
            x = r["at %d MHz" % fm]
            print("      %5d MHz: feed %6.0f ohm, balun side %+.2f dB, loopback %.0f mVppd" % (fm, x["feed_ohm"], x["into_balun_db"], x["loopback_mvppd"]))
    tv = [tap_variant(z_new, rt) for rt in (22.0, 20.0)]
    for t in tv:
        print("  loopback tap %.0f ohm with the new feed: worst part %.0f mVppd = %.2f x 150; into the balun %+.2f dB"
              % (t["r_tap"], t["loopback_worst_mvppd"], t["over_150"], t["into_balun_db_vs_22"]))
    sel = (F >= 10e6) & (F <= 250e6)
    zn, gb, gr = node(F, z_new)
    dev = float(np.mean(rp.db(gb[sel] / B.r_node)))
    lv = None
    if os.path.exists(os.path.join(HERE, "..", "build", "filter_lb_design.json")):
        lv = levels(dev)
        print("\nlevels at the jack, 0 dB of attenuation (min / typ part), and at the detector:")
        for band, o in lv.items():
            print("  %-26s filter %.2f dB, %.1f %% in band: %.1f / %.1f dBm (%.1f / %.1f at 31.75 dB); detector %.1f / %.1f dBm"
                  % (band, o["filter_loss_db"], 100 * o["frac_in_band"], o["min"]["jack_dbm_dsa0"], o["typ"]["jack_dbm_dsa0"],
                     o["min"]["jack_dbm_dsamax"], o["typ"]["jack_dbm_dsamax"], o["min"]["detector_dbm"], o["typ"]["detector_dbm"]))
        print("  low band: %d lines, %.1f dBm a line (typ, 0 dB); the pattern's longest run %d bits"
              % (lv["lb"]["lines"], lv["lb"]["per_line_dbm_dsa0_typ"], lv["lb"]["pattern_longest_run_bits"]))
    out = dict(levels=lv, tap_variants=tv, feed_mean_dev_db_10_250=dev,
               stages=[dict(part=n, damping_ohm=r, lcsc=PARTS[n][2], stock=PARTS[n][3], package=PARTS[n][4],
                            damping_lcsc=RES.get(r) if r else None) for n, r in choice],
               worst_feed_ohm=float(worst_z(choice)), dips_mhz_ohm=dips(z_new),
               feed_ohm_nominal={("%g MHz" % fm): float(abs(np.interp(fm * 1e6, F, np.abs(z_new)))) for fm in (1, 3, 10, 20, 50, 100, 200, 300, 500, 1000, 1500, 2000, 3000)},
               checks=res, ranked=[dict(worst_ohm=float(w), stages=s) for w, s in ranked[:12]])
    os.makedirs(os.path.dirname(os.path.abspath(a.json)), exist_ok=True)
    json.dump(out, open(a.json, "w"), indent=1)
    print("\nwrote %s" % a.json)
    return out


if __name__ == "__main__":
    main()
