#!/usr/bin/env python3
"""Reduce build/decision_scenarios.json (sim/decision_scenarios.py) to the decision page's data file: per band and
scenario the nominal response at the jack, the Monte Carlo percentiles, the land-inductance sweep and the phase spread,
rounded to 0.1 dB / 0.1 deg, plus the summary numbers.

    python3 tools/decision_page_data.py OUT.json
"""
import json, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
d = json.load(open(os.path.join(ROOT, "build", "decision_scenarios.json")))
r1 = lambda xs: [None if x is None else round(x, 1) for x in xs]
out = {"grid": d["grid_mhz"], "scenarios": {}, "bands": {}, "summary": d["summary"], "readme": d["readme"]}
for k, s in d["scenarios"].items():
    out["scenarios"][k] = {kk: s[kk] for kk in ("title", "lands", "asked_mhz", "bands", "notch") if kk in s}
for band, per in d["bands"].items():
    out["bands"][band] = {}
    for sc, v in per.items():
        out["bands"][band][sc] = {
            "nom": r1(v["nominal_db"]), "span": r1(v["span_nominal_db"]),
            "pct": {p: r1(v["pct_db"][p]) for p in v["pct_db"]} if v.get("pct_db") else None,
            "lands": {l: r1(v["lands_db"][l]) for l in v["lands_db"]},
            "ph": r1(v["phase_hw16_84_deg"]) if v.get("phase_hw16_84_deg") else None,
        }
# the integrated-filter chains (sim/integrated_filters/chains.py): curves on filters_bank's grid up to 4 GHz, and each
# chain's summary from results.json
import numpy as np
npz = os.path.join(ROOT, "build", "integrated_filters_curves.npz")
res = os.path.join(ROOT, "sim", "integrated_filters", "results.json")
if os.path.exists(npz) and os.path.exists(res):
    z = np.load(npz)
    F = np.load(os.path.join(ROOT, "build", "integrated_filters_grid.npy")) if os.path.exists(os.path.join(ROOT, "build", "integrated_filters_grid.npy")) else None
    R = json.load(open(res))
    if F is not None:
        keep = F <= 4.0e9
        out["chain_grid"] = [round(f / 1e6, 3) for f in F[keep]]
        out["chains"] = {}
        for throw, lst in R["bands"].items():
            out["chains"][throw] = []
            for c in lst:
                cid = c["id"]
                cur = {k: r1(z["%s|%s|%s" % (throw, cid, k)][keep].tolist()) for k in ("span", "p2_5", "p97_5", "base")
                       if "%s|%s|%s" % (throw, cid, k) in z}
                mc = (c.get("mc") or {}).get("span", {})
                masks = []
                for m, w in zip(c["span"]["masks"], mc.get("masks", [{}] * len(c["span"]["masks"]))):
                    masks.append({"band": m["band_mhz"], "kind": m["kind"], "asked": m.get("asked"), "nom": m.get("value"),
                                  "worst": w.get("worst"), "p2_5": w.get("p2_5"), "abs_min": m.get("abs_min"), "abs_min_worst": w.get("abs_min_worst")})
                out["chains"][throw].append({"id": cid, "note": c.get("note", ""), "parts": c.get("parts", []),
                    "mean_loss": c["span"].get("mean_loss_db"), "hi": c["span"].get("hi_1400_1427"),
                    "hi_p97": (c.get("mc") or {}).get("alone", {}).get("hi_ripple_p97_5"),
                    "skirts": c["span"].get("skirts"), "points": c["span"].get("points"), "masks": masks, "curves": cur})
json.dump(out, open(sys.argv[1], "w"), separators=(",", ":"))
print("decision page data: %d scenarios, %d KB" % (len(out["scenarios"]), os.path.getsize(sys.argv[1]) // 1024))
