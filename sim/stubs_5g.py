#!/usr/bin/env python3
"""The stub section retuned for 5 Gb/s (2026-11-25, DroneChirp-ECP5 PLAN.md section 3.3; coordinator).

DroneChirp-TXR's stub section (sim/filters_bank.py section 8 of its FILTER_BANK.md): SW2 RFC -> LS1 -> stub -> LS2 ->
stub -> LS3 -> stub -> LS4 -> stub -> LS5, four open quarter-wave stubs (4.4/5.1/5.9/7.2 GHz) and 0402 LQW15AN
inductors, a 50 ohm image-impedance low-pass near 7 GHz with the stubs' zeros in its stop band. It was tuned for
3.75 Gb/s: 4.3-8 GHz, the images fb + f and 2 fb - f.

At 5 Gb/s the section must cover the 5.0 GHz clock line and fb + f = 5.2-6.9 GHz and 2 fb - f = 8.1-9.8 GHz (the rows'
LTCC low-passes take fb - f = 3.1-4.8 GHz). CHORD has no anti-alias filter of its own (Hendricksen's thesis), so
everything that leaves the jack below about 10 GHz can fold into its band.

This uses filters_bank.py's own model (stub_section: the board's CPWG, the stubs, the pads, the inductors' SRF and Q)
imported from DroneChirp-TXR, and searches the four stub frequencies and the inductor values for the best worst-case
rejection over 4.9-10 GHz (the rows' LTCC low-passes take 3.1-4.8 GHz; a four-stub section cannot also cover
3-4.9 GHz without losing in band: the first run, asked for 3-10 GHz, stopped at -15 dB with its bounds hit), holding S21 at 1.875 GHz to the 3.75 Gb/s design's and S11 below 2 GHz under -15 dB.
Then it snaps the inductors to the LQW15AN values JLCPCB stocks and checks 400 boards.

    python3 sim/stubs_5g.py          -> build/stubs_5g.json and a table
"""
import json, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TXR = os.path.join(os.path.dirname(ROOT), "DroneChirp-TXR", "sim")
sys.path.insert(0, TXR)
import filters_bank as FB
import rfparts as rp

F_IN = np.array([0.5, 1.0, 1.5, 1.875]) * 1e9
F_STOP = np.linspace(3.0e9, 12.0e9, 361)
F = np.concatenate([F_IN, F_STOP])
# Murata LQW15AN 8ZD series (datasheets/lqw15an_8zd.pdf in DroneChirp-TXR): the values it offers up to 3.3 nH and their
# minimum self-resonance. There is no 1.0-1.2 or 2.0 nH. 3.9 nH self-resonates at 10 GHz, in the stop band, so stop at 3.3.
SRF_GHZ = {1.3: 18.0, 1.5: 18.0, 1.6: 18.0, 1.7: 18.0, 2.2: 15.5, 2.3: 15.5, 2.4: 15.5, 2.5: 15.5, 2.6: 14.5,
           2.7: 14.0, 2.8: 14.0, 2.9: 14.0, 3.0: 12.5, 3.3: 14.0}
LQW15AN_NH = sorted(SRF_GHZ)


def parts_for(l_end, l_mid):
    """LS1 = LS5 = l_end, LS2-LS4 = l_mid (nH). SRF scaled from the data sheet's 2.2 nH 15.5 GHz as 1/sqrt(L)."""
    out = []
    for name, l in (("LS1", l_end), ("LS2", l_mid[0]), ("LS3", l_mid[1]), ("LS4", l_mid[2]), ("LS5", l_end)):
        srf = SRF_GHZ.get(round(l, 1), float(np.interp(l, sorted(SRF_GHZ), [SRF_GHZ[k] for k in sorted(SRF_GHZ)]))) * 1e9
        out.append(dict(name=name, value=l * 1e-9, tol_rel=0.1 / l,             # Murata B grade, +-0.1 nH (JLCPCB stocks 2N4B80D, 3N0B80D, 3N3B80D)
                        
                        srf=srf, q=FB.Q_LQW15_2N2 if l >= 2 else FB.Q_LQW15_1N3))
    return out


def section(f, stub_f, parts, er_scale=1.0, sec=None):
    sec = sec or {}
    return rp.cascade(FB.cpwg(f, FB.LINE_SW2_LS1_MM, er_scale),
                      FB.stub_section(f, er_scale, sec.get("scales"), sec.get("pad", 1.0), stub_f=list(stub_f), parts=parts))


def metrics(m):
    s11, s21, _, _ = rp.s_params(m)
    g = rp.db(s21)
    gi, gs = g[:len(F_IN)], g[len(F_IN):]
    return dict(s21_1875=float(gi[-1]), s11_in_max=float(rp.db(s11)[:len(F_IN)].max()),
                worst_3_10=float(gs[F_STOP <= 10e9].max()), worst_4p9_10=float(gs[(F_STOP >= 4.9e9) & (F_STOP <= 10e9)].max()),
                worst_3_4p9=float(gs[F_STOP < 4.9e9].max()), at_5g=float(np.interp(5e9, F_STOP, gs)),
                worst_10_12=float(gs[F_STOP > 10e9].max()))


def cost(x, snap=False):
    stub_f = np.sort(x[:4]) * 1e9
    l_end, l_mid = x[4], x[5:8]
    if snap:
        q = lambda v: min(LQW15AN_NH, key=lambda a: abs(a - v))
        l_end, l_mid = q(l_end), [q(v) for v in l_mid]
    m = metrics(section(F, stub_f, parts_for(l_end, l_mid)))
    pen = 50 * max(0.0, -0.42 - m["s21_1875"]) + 2 * max(0.0, m["s11_in_max"] + 15)
    return m["worst_4p9_10"] + pen, m


def search():
    from scipy.optimize import differential_evolution
    b = [(4.6, 11.0)] * 4 + [(1.3, 2.5)] + [(1.3, 3.3)] * 3
    r = differential_evolution(lambda x: cost(x)[0], b, seed=7, maxiter=300, popsize=30, tol=1e-7, polish=True)
    return r.x


def mc(stub_f, parts, n=400):
    rng = np.random.default_rng(3)
    worst = None
    for _ in range(n):
        bd = FB.vary_board(rng)
        sec = dict(scales={e["name"]: 1 + rng.uniform(-1, 1) * e["tol_rel"] for e in parts}, pad=bd["pad_board"] / bd["h_scale"])
        m = metrics(section(F, stub_f, parts, bd, sec))
        if worst is None:
            worst = m
        else:
            worst = {k: (min(worst[k], m[k]) if k == "s21_1875" else max(worst[k], m[k])) for k in m}
    return worst


def main():
    ref_f = list(FB.STUB_F)
    ref = metrics(section(F, ref_f, FB.STUB_PARTS))
    x = search()
    _, raw = cost(x)
    q = lambda v: min(LQW15AN_NH, key=lambda a: abs(a - v))
    stub_f = list(np.sort(x[:4]) * 1e9)
    l_end, l_mid = q(x[4]), [q(v) for v in x[5:8]]
    parts = parts_for(l_end, l_mid)
    snapped = metrics(section(F, stub_f, parts))
    out = dict(readme=__doc__.split("\n\n")[0],
               txr_3g75=dict(stub_f_ghz=[v / 1e9 for v in ref_f], inductors_nh=[1.3, 2.2, 2.2, 2.2, 1.3], nominal=ref,
                             worst_400=mc(ref_f, FB.STUB_PARTS)),
               ecp5_5g=dict(stub_f_ghz=[round(v / 1e9, 3) for v in stub_f],
                            stub_len_mm=[round(FB.hb.stub_len(v) * 1e3, 2) for v in stub_f],
                            inductors_nh=[l_end] + l_mid + [l_end], unsnapped=dict(x=list(map(float, x)), metrics=raw),
                            nominal=snapped, worst_400=mc(stub_f, parts)))
    os.makedirs(os.path.join(ROOT, "build"), exist_ok=True)
    json.dump(out, open(os.path.join(ROOT, "build", "stubs_5g.json"), "w"), indent=1)
    for k in ("txr_3g75", "ecp5_5g"):
        o = out[k]
        print(k, "stubs", o["stub_f_ghz"], "L", o["inductors_nh"])
        for w in ("nominal", "worst_400"):
            print("   %-9s" % w, {a: round(b, 2) for a, b in o[w].items()})


if __name__ == "__main__":
    main()
