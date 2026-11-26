#!/usr/bin/env python3
"""decision_scenarios.py - plot data for the GNSS-stop-band versus pass-edge decision, on the planned board.

Each scenario is a set of ladder values for the L band and broadband rows (the high and low bands keep the planned
board's refit, build/filter_bank_layout.json) and a land inductance for the 0402 inductors. Every band is run through
path_model.py's circuit of the board as laid (build/rf_extract.json of build/planned_final.kicad_pcb):
- the flip-flop's legs and the balun;
- the row;
- the stub section;
- the tap, the PE43711, the pad, the ESD diode and the SMA launch.

    S1  robust (today's): refit at 0.20 nH lands, range-fitted to 0.10 and 0.31 (build/filter_bank_layout.json)
    S2  edges in: as S1 with the asked pass edges next to the GNSS stop band at 1400 / 1800 MHz
    S3  full band: refit for the 1450 / 1750 edges at 0.20 nH only, not range-robust
    S4a, S4b  measured-then-refit: refit at a land value known from a measurement, 0.15 or 0.25 nH, evaluated at
        that value and +-0.03 nH
    S5  notch part: a SAW / ceramic GNSS notch in series at the row's end before SW2, the PCT tanks removed and the
        row refitted (sim/notch_parts; only if a ranked candidate with an .s2p exists)

Writes build/decision_scenarios.json (its "readme" key explains every field).

    PATH_MODEL_TIE=1 ~/.local/micromamba/envs/em/bin/python sim/decision_scenarios.py [--n 500] [--only S1 S2]
"""
import argparse
import json
import math
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import path_model as M  # noqa: E402
import filters_bank as FB  # noqa: E402
import rfparts as rp  # noqa: E402

BUILD = os.path.join(ROOT, "build")
OUT = os.path.join(BUILD, "decision_scenarios.json")
DEC = os.path.join(BUILD, "decision")
GNSS = (1559e6, 1610e6)
SPOTS = [1400e6, 1420.4e6, 1450e6, 1700e6, 1750e6]
PCTS = [2.5, 16, 50, 84, 97.5]
GRID = np.unique(np.round(np.concatenate([np.geomspace(1e6, 300e6, 160), np.arange(300e6, 1350e6, 5e6),
                                          np.arange(1350e6, 1800.5e6, 1e6), np.arange(1805e6, 2000.5e6, 5e6),
                                          [1420.4e6, 1575.42e6]]), 0))
ASKED = {"hband": [(320e6, 1450e6), (1450e6, 1500e6)], "lowband": [(10e6, 250e6)],
         "lband": [(650e6, 1450e6), (1750e6, 1950e6)], "broad": [(10e6, 1450e6), (1750e6, 1875e6)]}
ASKED_IN = {"lband": [(650e6, 1400e6), (1800e6, 1950e6)], "broad": [(10e6, 1400e6), (1800e6, 1875e6)]}


def _refit(path, key):
    d = json.load(open(path))
    r = d["refits"][key] if "refits" in d else d["layout_refit"]["refits"][key]
    return {b: r[b]["fitted"] for b in r}


def scenarios():
    s1 = _refit(os.path.join(BUILD, "filter_bank_layout.json"), "0.20")
    S = {
        "S1": dict(title="robust (today's): refit at 0.20 nH, range-fitted to 0.10 and 0.31", values=s1, lands=0.20,
                   asked=ASKED, source="build/filter_bank_layout.json"),
    }
    for name, path, key, lands, asked, title in (
            ("S2", "S2_refit.json", "0.20", 0.20, dict(ASKED, **ASKED_IN), "edges in: as S1 with the asked pass edges at 1400 / 1800 MHz"),
            ("S3", "S3_refit.json", "0.20", 0.20, ASKED, "full band: refit at 0.20 nH only, 1450 / 1750 edges, not range-robust"),
            ("S4a", "S4a_refit.json", "0.15", 0.15, ASKED, "measured-then-refit: lands measured 0.15 nH, refit there"),
            ("S4b", "S4b_refit.json", "0.25", 0.25, ASKED, "measured-then-refit: lands measured 0.25 nH, refit there"),
            ("S4c", "S4c_refit.json", "0.15", 0.15, ASKED,
             "measured-then-refit as it would be used: lands measured 0.15 nH, refit range-fitted over 0.12-0.18"),
            ("S4d", "S4d_refit.json", "0.25", 0.25, ASKED,
             "measured-then-refit as it would be used: lands measured 0.25 nH, refit range-fitted over 0.22-0.28")):
        p = os.path.join(DEC, path)
        if os.path.exists(p):
            try:
                S[name] = dict(title=title, values=dict(s1, **_refit(p, key)), lands=lands, asked=asked,
                               source=os.path.relpath(p, ROOT))
            except KeyError:
                pass
    for name, path, band, parts, title in (
            ("S5a", "S5a_refit.json", "lband", ["B8666", "N016MD9S"],
             "notch part: B8666 SAW extractor then N016MD9S ceramic notch at the row's end before SW2; the PCT tanks off, the row refit"),
            ("S5b", "S5b_refit.json", "broad", ["N016MD9S"],
             "notch part: N016MD9S ceramic notch at the row's end before SW2; the PCT tanks off, the row refit")):
        p = os.path.join(DEC, path)
        if os.path.exists(p):
            d = json.load(open(p))
            r = d["refits"]["0.20"][band]
            drop = set()
            for ch in ("A", "B"):
                for ref, (bb, n, e) in M.ref_map(ch).items():
                    if bb == band and n in r.get("removed", []):
                        drop.add(ref)
            S[name] = dict(title=title, values=dict(s1, **{band: r["fitted"]}), lands=0.20, asked=ASKED,
                           source=os.path.relpath(p, ROOT), bands=[band],
                           notch=dict(bands=[band], parts=parts, drop=sorted(drop)), removed=r.get("removed", []))
    return S


# =====================================================================================================================
# One band of one scenario: nominal, lands, Monte Carlo
# =====================================================================================================================
_W = {}


def _init(X):
    _W["X"] = X


def _channel(values, notch=None):
    """notch: None, or dict(bands, parts, drop): the notch parts at the row's end and the parts taken off."""
    keep = dict(M.FIT)
    M.FIT.update(values)
    M.DROP_REFS.clear()
    if notch:
        M.DROP_REFS.update(notch["drop"])
    try:
        chn = M.Channel(_W["X"], "A")
    finally:
        M.FIT.clear()
        M.FIT.update(keep)
    if notch:
        import notch_model as NM
        chn.notch = dict(bands=notch["bands"], abcd=lambda f, pv, T, parts=notch["parts"]: NM.abcd(parts, f, pv, T))
    return chn


def _eval(job):
    """job: (values, band, lands, seeds or None, notch) -> list of (H, span S21) on GRID."""
    values, band, lands, seeds, notch = job
    M.CAL["l_term"] = lands * 1e-9
    chn = _channel(values, notch)
    LM = M.LineModel("built")
    out = []
    if seeds is None:
        H, s21, _ = M.path_response(chn, GRID, dict(M.NOMINAL), {}, LM, band)
        return [(H, s21)]
    for sd in seeds:
        rng = np.random.default_rng(sd)
        b = M.draw_board(rng)
        pv = M.draw_parts(rng, chn)
        if notch:
            import notch_model as NM
            pv["_notch"] = NM.draw(rng, notch["parts"])
        H, s21, _ = M.path_response(chn, GRID, b, pv, LM, band)
        out.append((H, s21))
    return out


def r2(a):
    return [round(float(x), 2) for x in a]


def band_data(pool, values, band, lands, asked, n, eval_lands=(0.10, 0.20, 0.31), notch=None):
    seeds = list(range(5000, 5000 + n))
    chunks = [seeds[k::28] for k in range(28)]
    nom = _eval((values, band, lands, None, notch))[0]
    H0, S0 = nom
    lands_nom = {l: pool.apply_async(_eval, ((values, band, l, None, notch),)) for l in sorted(set(list(eval_lands) + [lands]))}
    mc = {}
    for l in sorted(set(list(eval_lands) + [lands])):
        mc[l] = [pool.apply_async(_eval, ((values, band, l, ch, notch),)) for ch in chunks]
    lands_nom = {l: r.get()[0] for l, r in lands_nom.items()}
    mc = {l: [x for r in rs for x in r.get()] for l, rs in mc.items()}
    f = GRID
    H = np.array([h for h, s in mc[lands]])
    Sx = np.array([s for h, s in mc[lands]])
    mag = rp.db(H)
    pct = {("%g" % p): r2(np.percentile(mag, p, axis=0)) for p in PCTS}
    # phase against the nominal, less each board's own delay and offset (a straight line in f over the asked bands)
    dp = np.degrees(np.unwrap(np.angle(H / H0), axis=1))
    sel = np.zeros(len(f), bool)
    for lo, hi in asked:
        sel |= (f >= lo) & (f <= hi)
    A = np.vstack([np.ones(sel.sum()), f[sel] / 1e9]).T
    coef = np.linalg.lstsq(A, dp[:, sel].T, rcond=None)[0]
    dpl = dp - (np.vstack([np.ones(len(f)), f / 1e9]).T @ coef).T
    hw = (np.percentile(dpl, 84, axis=0) - np.percentile(dpl, 16, axis=0)) / 2
    gd = M.gd(f, H0) * 1e9
    g = (f >= GNSS[0]) & (f <= GNSS[1])
    gnss = {}
    for l in sorted(mc):
        sp = np.array([s for h, s in mc[l]])
        worst = rp.db(sp[:, g]).max(axis=1)              # each board's least rejection over 1559-1610 MHz
        gnss["%.2f" % l] = dict(nominal=round(float(-rp.db(lands_nom[l][1][g]).max()), 2), worst=round(float(-worst.max()), 2),
                                p2_5=round(float(-np.percentile(worst, 97.5)), 2))
    i1420 = int(np.argmin(abs(f - 1420.4e6)))
    dips = []
    for lo, hi in asked:
        q = (f >= lo) & (f <= hi)
        dips.append(dict(band_mhz=[lo / 1e6, hi / 1e6], span_min_db=round(float(rp.db(S0[q]).min()), 2),
                         at_mhz=round(float(f[q][np.argmin(rp.db(S0[q]))] / 1e6), 1),
                         jack_min_db=round(float(rp.db(H0[q]).min()), 2)))
    wf = np.gradient(f)                                   # the grid is not uniform: weight each point by its share
    msel = np.zeros(len(f), bool)
    for lo, hi in asked:
        msel |= (f >= lo) & (f <= hi)
    summary = dict(
        gnss_rejection_db=gnss,
        at_1420_4_mhz=dict(nominal=round(float(rp.db(H0[i1420])), 2), p2_5=round(float(np.percentile(mag[:, i1420], 2.5)), 2),
                           p97_5=round(float(np.percentile(mag[:, i1420], 97.5)), 2),
                           span_nominal=round(float(rp.db(S0[i1420])), 2)),
        at_mhz={"%g" % (x / 1e6): dict(jack=round(float(np.interp(x, f, rp.db(H0))), 2), span=round(float(np.interp(x, f, rp.db(S0))), 2))
                for x in SPOTS},
        mean_in_band_loss_db=dict(span=round(float(-10 * np.log10(np.sum(np.abs(S0[msel]) ** 2 * wf[msel]) / np.sum(wf[msel]))), 2),
                                  jack=round(float(-10 * np.log10(np.sum(np.abs(H0[msel]) ** 2 * wf[msel]) / np.sum(wf[msel]))), 2)),
        deepest_dip=dips,
        boards=len(H))
    data = dict(nominal_db=r2(rp.db(H0)), span_nominal_db=r2(rp.db(S0)), pct_db=pct,
                lands_db={"%.2f" % l: r2(rp.db(v[0])) for l, v in lands_nom.items()},
                phase_hw16_84_deg=r2(hw), gd_ns=r2(gd))
    return data, summary


# =====================================================================================================================
# Main
# =====================================================================================================================
README = {
    "what": "The planned board (build/planned_final.kicad_pcb, build/rf_extract.json) through sim/path_model.py's "
            "as-laid circuit, channel A, for each scenario of the GNSS-stop-band / pass-edge trade. sim/decision_scenarios.py.",
    "grid_mhz": "the common frequency grid: log 1-300 MHz, 5 MHz to 1350, 1 MHz from 1350 to 1800, 5 MHz to 2000, plus "
                "1420.4 and 1575.42",
    "bands": "bands[band][scenario]: the L band and broadband for each scenario; the high and low bands under 'common' "
             "(the same values in every scenario)",
    "nominal_db": "|S21| at the jack, nominal parts and board, at the scenario's land inductance, in dB relative to "
                  "budget.py's flat node (1 A differential into 50 || 25 || 72 ohm a side, into 50 ohm): add "
                  "budget.py's p_balun in dBm for the jack's level. The chain's fixed losses (balun, switches, tap, "
                  "PE43711 at 0 dB, 10 dB pad, launch) are in it",
    "span_nominal_db": "|S21| from balun pin 1 to LS5 in 50 ohm (the masks' convention, filters_bank.py), nominal",
    "pct_db": "percentiles (2.5, 16, 50, 84, 97.5 %) of |S21| at the jack over the Monte Carlo boards (parts and board "
              "variation, path_model.draw_board / draw_parts), at the scenario's land inductance",
    "lands_db": "|S21| at the jack, nominal parts, at each 0402-inductor land inductance (nH) evaluated",
    "phase_hw16_84_deg": "half the 16-84 % width of each board's phase against the nominal, after removing each board's "
                         "own delay and offset (a straight line in f fitted over the band's asked pass bands)",
    "gd_ns": "group delay of the nominal at the jack, ns",
    "summary.gnss_rejection_db": "per land inductance: rejection over 1559-1610 MHz (the smallest, i.e. -max |S21| in dB, "
                                 "of the span balun pin 1 to LS5) nominal, at the worst board, and at the 2.5 % board",
    "summary.at_1420_4_mhz": "the hydrogen line: |S21| at the jack nominal and its 2.5-97.5 % range; span nominal",
    "summary.at_mhz": "|S21| nominal at 1400, 1420.4, 1450, 1700 and 1750 MHz, at the jack and of the span",
    "summary.mean_in_band_loss_db": "-10 log10 of the mean |S21|^2 over the asked pass bands (uniform in frequency), span and jack",
    "summary.deepest_dip": "the lowest nominal |S21| inside each asked pass band (span and jack) and where",
    "units": "dB, deg, ns; floats rounded to 0.01",
    "S5 notch parts (sim/notch_model.py)": "no S-parameters exist: each part is its digitised |S21| (data-sheet typical "
        "curves) given the minimum phase that magnitude implies; S11 = S22 is the N016MD9S's digitised return loss and an "
        "assumed 16 dB for the absorptive B8666, phase 0 nominal and uniform +-180 deg in the Monte Carlo (their "
        "interaction with the ladder is unknown); the B8666 at -30 ppm/C (typical LiTaO3, not published): 1.9 MHz lower at "
        "65 C than at 25 C; the N016MD9S taken temperature stable; Monte Carlo: frequency +-1 MHz (B8666) / +-3 MHz "
        "(N016MD9S), notch depth +-1.5 dB; the PCT tanks' parts and pads off the row, the rest of the ladder refit through "
        "the layout with filters_bank's masks (sim/refit_layout.py --notch)",
    "S4c/S4d": "the measure-then-refit flow as it would be used: the lands measured on a first board (0.15 or 0.25 nH), "
               "the ladder refit range-fitted over that value +-0.03 nH (as S1 is over 0.10-0.31); the summary's "
               "gnss_rejection_db also carries those three land values",
    "S6 coaxial resonators (sim/decision_s6.py)": "each PCT tank's inductor and capacitor replaced by one shorted "
               "quarter-wave ceramic resonator (SR8800-class: Z0 9.5 ohm, Q 300, on the inductor's pads, the capacitor "
               "left off), S1's other values; each resonator's quarter-wave frequency tuned in-circuit (nominal parts, "
               "lands 0.20 nH) for the least worst-case GNSS rejection with the 1350-1450 / 1750-1950 MHz edges held "
               "near -4 dB; nominal curves and the land sweep only: no Monte Carlo (pct_db, phase_hw16_84_deg, the "
               "worst board and the 1420.4 MHz range are null), the resonators' own +-0.5 % frequency tolerance "
               "(+-8 MHz) would need trimming; scenarios.S6.resonators gives each arm's zero at the three land values "
               "against the LC tank's",
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=504)
    ap.add_argument("--only", nargs="+")
    ap.add_argument("--jobs", type=int, default=28)
    a = ap.parse_args()
    t0 = time.time()
    X = json.load(open(M.EXTRACT))
    M.calibrate(X)
    _init(X)
    import multiprocessing as mp
    pool = mp.get_context("fork").Pool(a.jobs, initializer=_init, initargs=(X,))
    S = scenarios()
    prev = json.load(open(OUT)) if os.path.exists(OUT) else {}
    out = dict(readme=README, grid_mhz=r2(GRID / 1e6), board=X["board"], scenarios=prev.get("scenarios", {}), bands=prev.get("bands", {}),
               summary=prev.get("summary", {}))
    for name, sc in S.items():
        out["scenarios"][name] = {k: v for k, v in sc.items() if k not in ("values",)}
        out["scenarios"][name]["asked_mhz"] = {b: [[lo / 1e6, hi / 1e6] for lo, hi in v] for b, v in sc["asked"].items()}
        del out["scenarios"][name]["asked"]
    todo = [s for s in S if not a.only or s in a.only]
    if not a.only or "common" in a.only:
        for band in ("hband", "lowband"):
            d, s = band_data(pool, S["S1"]["values"], band, 0.20, ASKED[band], a.n)
            out["bands"].setdefault(band, {})["common"] = d
            out["summary"].setdefault("common", {})[band] = s
            print("common %s (%.0f s)" % (band, time.time() - t0), flush=True)
    for name in todo:
        sc = S[name]
        ev = (0.10, 0.20, 0.31) if not name.startswith("S4") else (0.10, 0.20, 0.31, sc["lands"] - 0.03, sc["lands"] + 0.03)
        for band in sc.get("bands", ("lband", "broad")):
            d, s = band_data(pool, sc["values"], band, sc["lands"], sc["asked"][band], a.n, ev, sc.get("notch"))
            out["bands"].setdefault(band, {})[name] = d
            out["summary"].setdefault(name, {})[band] = s
            g = s["gnss_rejection_db"]
            print("%s %s: GNSS worst %s; 1420.4 %.2f; mean loss %.2f (%.0f s)" % (
                name, band, ", ".join("%s %.1f" % (k, v["worst"]) for k, v in g.items()), s["at_1420_4_mhz"]["nominal"],
                s["mean_in_band_loss_db"]["span"], time.time() - t0), flush=True)
        json.dump(out, open(OUT, "w"), separators=(",", ":"))
    pool.close()
    json.dump(out, open(OUT, "w"), separators=(",", ":"))
    print("wrote %s (%.0f s)" % (OUT, time.time() - t0))


if __name__ == "__main__":
    main()
