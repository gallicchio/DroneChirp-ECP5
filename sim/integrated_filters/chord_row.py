"""sim/integrated_filters/chord_row.py - row D with a CHORD top edge: an LFCV-1450+ low-pass added (2026-11-24,
CLAUDE_CODE_CHAT.md Prompt 32).

CHORD samples 300-1500 MHz at 3.2 GS/s, so 1.7-2.9 GHz folds onto its band. Row D (D-5) passes to 1875 MHz.
sim/pattern_inst_rate.py found the fold of row D's own pass band, not the bit rate, limits a CHORD pattern; there it
cascaded an LFCV-1450+ as |S21|^2 alone. This puts it in the chain properly: chains.py's evaluate() (both switches, the
stub path, the span at 65 C, 300 Monte Carlo boards, seed 11), with D-5's LC values from results.json.

    ~/.local/micromamba/envs/em/bin/python sim/integrated_filters/chord_row.py

Writes chord_row.json beside this file.
"""
import json, os, sys
import numpy as np
here = os.path.dirname(os.path.abspath(__file__))
root = os.path.dirname(os.path.dirname(here))
sys.path.insert(0, here)
os.chdir(root)
import chains as C

res = json.load(open("sim/integrated_filters/results.json"))
NEW = [
    dict(id="D-5 (as built)", parts=[("lc", "hp200"), ("lc", "lpg4"), ("ltcc", "LFCG-1800+")]),
    dict(id="D-6 (+ LFCV-1450+)", parts=[("lc", "hp200"), ("lc", "lpg4"), ("ltcc", "LFCV-1450+"), ("ltcc", "LFCG-1800+")]),
    dict(id="D-6b (LFCV-1450+ for LFCG-1800+)", parts=[("lc", "hp200"), ("lc", "lpg4"), ("ltcc", "LFCV-1450+")]),
]
F = C.F
PTS = [300, 700, 1000, 1400, 1450, 1500, 1600, 1700, 1750, 1800, 1875, 2000, 2300, 2600, 2900, 3500, 5000, 8000]


def band_stats(g, lo, hi):
    m = (F >= lo * 1e6) & (F <= hi * 1e6)
    return dict(mean=round(float(-np.mean(g[m])), 2), worst=round(float(-np.min(g[m])), 2), ptp=round(float(np.ptp(g[m])), 2))


def stop_stats(g, lo, hi):
    m = (F >= lo * 1e6) & (F <= hi * 1e6)
    return round(float(-np.max(g[m])), 1)


out = []
for ch in NEW:
    ch["note"] = ch["id"]
    lcs = {n: C.LC(n) for k, n in ch["parts"] if k == "lc"}
    src = [r for r in res["bands"]["D"] if r["id"] == "D-5"][0]
    for key, v in src["lc"].items():
        lcs[key].vals = dict(v["values"])
        lcs[key].parts = {n: C.FB.snap_one(n, lcs[key].fam[n], x, band="any") for n, x in v["values"].items()}
    r = C.evaluate("D", ch, lcs, 300)
    cv = r.pop("_curves")
    nom, lo97, hi97 = cv["span"], cv["p2_5"], cv["p97_5"]      # dB of S21 (negative = loss)
    row = dict(id=ch["id"],
               chord_band_300_1500=band_stats(nom, 300, 1500),
               chord_band_300_1500_mc_worst_db=round(float(-np.min(lo97[(F >= 300e6) & (F <= 1500e6)])), 2),
               l1_1559_1610_nominal_db=stop_stats(nom, 1559, 1610),
               # the fold region: what CHORD maps onto 300-1500 MHz
               fold_1700_2900_nominal_db=stop_stats(nom, 1700, 2900),
               fold_1700_2900_mc_worst_db=stop_stats(hi97, 1700, 2900),
               fold_1750_1875_nominal_db=stop_stats(nom, 1750, 1875),
               points_db={str(p): round(float(-np.interp(p * 1e6, F, nom)), 1) for p in PTS if p * 1e6 <= F[-1]},
               mean_loss_db_span=r["span"]["mean_loss_db"])
    print(json.dumps(row), flush=True)
    out.append(row)
json.dump(out, open(os.path.join(here, "chord_row.json"), "w"), indent=1)
