#!/usr/bin/env python3
"""decision_s6.py - decision scenario S6: the PCT GNSS tanks' inductor and capacitor replaced by one ceramic coaxial
resonator (Trans-Tech SR8800-class: a shorted quarter-wave line, Z0 9.5 ohm, Q 300), the rest of S1's values kept.

Each resonator's length (its quarter-wave frequency) is set so that its arm's transmission zero stays where S1 puts it:
at the zero, the resonator's reactance cancels the coupling capacitor's, less the arm's other series reactance (the
capacitor's 0.3 nH ESL, the lands, the ground via).  Near its resonance the resonator's reactance rises steeply
(tens of ohms per MHz), so a land error of 0.1-0.2 nH (1-2 ohm) moves the zero 1-3 MHz instead of 20-40.

Nominal curves only, at lands 0.10 / 0.20 / 0.31 nH, appended to build/decision_scenarios.json as "S6".  No Monte
Carlo: the resonators' own frequency tolerance (+-0.5 % "A", +-1 % "B": +-8-16 MHz) would need trimming anyway.

    PATH_MODEL_TIE=1 ~/.local/micromamba/envs/em/bin/python sim/decision_s6.py
"""
import json
import math
import os
import sys

import numpy as np
from scipy.optimize import brentq

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import path_model as M  # noqa: E402
import filters_bank as FB  # noqa: E402
import rfparts as rp  # noqa: E402
import decision_scenarios as D  # noqa: E402

Z0_RES, Q_RES = 9.5, 300.0
L_VIA_EST = 0.13e-9          # an arm's ground via (path_model's one-via figure)


def resonator(f_res):
    def z(f, scale=1.0):
        bl = math.pi / 2 * f / (f_res * scale)
        return Z0_RES * np.tanh((bl / (2 * Q_RES) + 1j * bl))
    return z


def arm_zero(cc, ztank, lands):
    """The arm's series resonance: Cc (with 0.3 nH) + the tank + lands + via = 0; the zero crossing (from capacitive
    to inductive, not through a pole) nearest 1.58 GHz, found on a scan and refined."""
    def x(f):
        w = 2 * math.pi * f
        return (-1 / (w * cc) + w * (0.3e-9 + lands + L_VIA_EST) + ztank(np.atleast_1d(f))[0].imag)
    fs = np.linspace(1.0e9, 2.6e9, 1601)
    xs = np.array([x(f) for f in fs])
    cand = [i for i in range(len(fs) - 1) if xs[i] < 0 <= xs[i + 1] and abs(xs[i + 1] - xs[i]) < 200]
    if not cand:
        return float("nan")
    i = min(cand, key=lambda k: abs(fs[k] - 1.58e9))
    return brentq(x, fs[i], fs[i + 1])


def main():
    X = json.load(open(M.EXTRACT))
    M.calibrate(X)
    S = D.scenarios()
    s1 = S["S1"]["values"]
    out = json.load(open(D.OUT))
    out["scenarios"]["S6"] = dict(title="ceramic coaxial resonators (SR8800-class, Z0 9.5 ohm, Q 300) as the PCT GNSS tanks, "
                                        "S1's other values; nominal and land sweep only", lands=0.20,
                                  source="sim/decision_s6.py", asked_mhz={b: [[lo / 1e6, hi / 1e6] for lo, hi in v]
                                                                          for b, v in D.ASKED.items()}, resonators={})
    lands0 = 0.20e-9
    for band in ("lband", "broad"):
        B = FB.BANDS[band]
        vals = {e["name"]: e["value"] for e in s1[band]}
        refs = {n: r for r, (b, n, e) in M.ref_map("A").items() if b == band}
        M.Z_OVERRIDE.clear()
        M.DROP_REFS.clear()
        res = {}
        for st in B["steps"]:
            if st[0] != "PCT":
                continue
            cc, l, c = st[1:]
            w = lambda f: 2 * math.pi * f
            # the tank node carries three 0402 pads (Cc's far pad, L's and C's): about 0.33 pF with the arm's copper;
            # with the resonator, two pads (0.22 pF)
            lc = lambda f, la, L=vals[l], C=vals[c]: 1 / (1 / (1j * w(f) * (L + la)) + 1j * w(f) * C / (1 - w(f) ** 2 * C * 0.3e-9)
                                                        + 1j * w(f) * 0.33e-12)
            rs = lambda fr: (lambda f: 1 / (1 / resonator(fr)(f) + 1j * w(f) * 0.22e-12))
            fz = arm_zero(vals[cc], lambda f: lc(f, lands0), lands0)
            frs = np.linspace(fz * 1.0005, fz * 1.8, 400)
            zs = np.array([arm_zero(vals[cc], rs(fr), lands0) for fr in frs])
            fres = float(frs[np.nanargmin(abs(zs - fz))])
            fres = brentq(lambda fr: arm_zero(vals[cc], rs(fr), lands0) - fz, fres * 0.999, fres * 1.001) \
                if np.sign(arm_zero(vals[cc], rs(fres * 0.999), lands0) - fz) != np.sign(arm_zero(vals[cc], rs(fres * 1.001), lands0) - fz) else fres
            res[l] = dict(zero_mhz=round(fz / 1e6, 2), f_quarter_wave_mhz=round(fres / 1e6, 1),
                          zero_at_lands_mhz={"%.2f" % la: round(arm_zero(vals[cc], rs(fres), la * 1e-9) / 1e6, 2)
                                             for la in (0.10, 0.20, 0.31)},
                          lc_tank_zero_at_lands_mhz={"%.2f" % la: round(arm_zero(vals[cc], lambda f, la=la: lc(f, la * 1e-9),
                                                                                  la * 1e-9) / 1e6, 2) for la in (0.10, 0.20, 0.31)})
            M.Z_OVERRIDE[refs[l]] = resonator(fres)
            M.Z_OVERRIDE[refs[c]] = lambda f, s=1.0: np.full(len(f), 1e12 + 0j)   # the tank capacitor off (its pads stay)
        # the zeros above come from the arm alone; on the board the arms' pads, copper and vias and the ladder move
        # them, so the resonators' frequencies are then tuned in the whole circuit (nominal parts, lands 0.20 nH):
        # the least worst-case GNSS rejection, with the pass edges at 1400-1450 and 1750-1950 MHz held near -4 dB
        D._init(X)
        from scipy.optimize import minimize
        chn = D._channel(s1, None)
        LMb = M.LineModel("built")
        M.CAL["l_term"] = lands0
        ft = np.unique(np.concatenate([np.linspace(1.30e9, 2.0e9, 141), np.linspace(1.559e9, 1.610e9, 27)]))
        lrefs = [refs[st[2]] for st in B["steps"] if st[0] == "PCT"]
        f0 = np.array([res[st[2]]["f_quarter_wave_mhz"] * 1e6 for st in B["steps"] if st[0] == "PCT"])
        gsel = (ft >= D.GNSS[0]) & (ft <= D.GNSS[1])
        esel = ((ft >= 1.35e9) & (ft <= 1.45e9)) | ((ft >= 1.75e9) & (ft <= 1.95e9 if band == "lband" else ft <= 1.875e9))

        def cost(x):
            for r, fr in zip(lrefs, np.exp(x)):
                M.Z_OVERRIDE[r] = resonator(fr)
            s21 = rp.s_params(M.span_abcd(chn.pieces(ft, dict(M.NOMINAL), {}, LMb, band)))[1]
            g = rp.db(s21)
            return float(g[gsel].max() + 0.5 * np.mean(np.maximum(0, -4.0 - g[esel]) ** 2))
        best = min((minimize(cost, np.log(f0 * k), method="Nelder-Mead", options=dict(maxiter=300, xatol=1e-4, fatol=0.01))
                    for k in (0.9, 0.95, 1.0)), key=lambda r: r.fun)
        for st, r, fr in zip([st for st in B["steps"] if st[0] == "PCT"], lrefs, np.exp(best.x)):
            M.Z_OVERRIDE[r] = resonator(fr)
            res[st[2]]["f_quarter_wave_tuned_mhz"] = round(fr / 1e6, 1)
            cc = st[1]
            rs2 = lambda f, fr=fr: 1 / (1 / resonator(fr)(f) + 1j * 2 * math.pi * f * 0.22e-12)
            res[st[2]]["arm_zero_tuned_at_lands_mhz"] = {"%.2f" % la: round(arm_zero(vals[cc], rs2, la * 1e-9) / 1e6, 2)
                                                         for la in (0.10, 0.20, 0.31)}
        out["scenarios"]["S6"]["resonators"][band] = res
        data = {}
        for la in (0.10, 0.20, 0.31):
            H, s21 = D._eval((s1, band, la, None, None))[0]
            data["%.2f" % la] = (H, s21)
        H0, S0 = data["0.20"]
        f = D.GRID
        g = (f >= D.GNSS[0]) & (f <= D.GNSS[1])
        out["bands"].setdefault(band, {})["S6"] = dict(nominal_db=D.r2(rp.db(H0)), span_nominal_db=D.r2(rp.db(S0)),
                                                       lands_db={k: D.r2(rp.db(v[0])) for k, v in data.items()},
                                                       pct_db=None, phase_hw16_84_deg=None, gd_ns=D.r2(M.gd(f, H0) * 1e9))
        wf = np.gradient(f)
        sel = np.zeros(len(f), bool)
        for lo, hi in D.ASKED[band]:
            sel |= (f >= lo) & (f <= hi)
        out["summary"].setdefault("S6", {})[band] = dict(
            gnss_rejection_db={k: dict(nominal=round(float(-rp.db(v[1][g]).max()), 2), worst=None) for k, v in data.items()},
            at_1420_4_mhz=dict(nominal=round(float(np.interp(1420.4e6, f, rp.db(H0))), 2), p2_5=None, p97_5=None,
                               span_nominal=round(float(np.interp(1420.4e6, f, rp.db(S0))), 2)),
            at_mhz={"%g" % (x / 1e6): dict(jack=round(float(np.interp(x, f, rp.db(H0))), 2), span=round(float(np.interp(x, f, rp.db(S0))), 2))
                    for x in D.SPOTS},
            mean_in_band_loss_db=dict(span=round(float(-10 * np.log10(np.sum(np.abs(S0[sel]) ** 2 * wf[sel]) / np.sum(wf[sel]))), 2),
                                      jack=round(float(-10 * np.log10(np.sum(np.abs(H0[sel]) ** 2 * wf[sel]) / np.sum(wf[sel]))), 2)),
            deepest_dip=[dict(band_mhz=[lo / 1e6, hi / 1e6], span_min_db=round(float(rp.db(S0[(f >= lo) & (f <= hi)]).min()), 2),
                              at_mhz=round(float(f[(f >= lo) & (f <= hi)][np.argmin(rp.db(S0[(f >= lo) & (f <= hi)]))] / 1e6), 1),
                              jack_min_db=round(float(rp.db(H0[(f >= lo) & (f <= hi)]).min()), 2)) for lo, hi in D.ASKED[band]],
            boards=0)
        print(band, json.dumps(res), {k: v["nominal"] for k, v in out["summary"]["S6"][band]["gnss_rejection_db"].items()})
    M.Z_OVERRIDE.clear()
    M.DROP_REFS.clear()
    json.dump(out, open(D.OUT, "w"), separators=(",", ":"))
    print("wrote", D.OUT)


if __name__ == "__main__":
    main()
