"""sim/integrated_filters/cheaper_chains.py - rows C and D with fewer Knowles N016MD9S notches ($170.48 each, 6 a board).

2026-11-24, CLAUDE_CODE_CHAT.md Prompt 20. Each chain goes through chains.py's evaluate() (span at 65 C, 300 Monte Carlo
boards, seed 11), with the LC high-pass values of C-4 or D-1 from results.json, as the "+L2L5" chains do. Writes
cheaper_chains.json beside this file.

    ~/.local/micromamba/envs/em/bin/python sim/integrated_filters/cheaper_chains.py
"""
import json, os, sys
here = os.path.dirname(os.path.abspath(__file__))
root = os.path.dirname(os.path.dirname(here))
sys.path.insert(0, here)
os.chdir(root)
import chains as C
res = json.load(open("sim/integrated_filters/results.json"))
NEW = [
    ("C", dict(id="C-2", parts=[("lc", "hp900"), ("notch", "B8666"), ("notch", "N016MD9S"), ("ltcc", "LFCG-1800+")]), "C-4"),
    ("C", dict(id="C-5 (2 B8666, no N016)", parts=[("lc", "hp900"), ("notch", "B8666"), ("notch", "B8666"), ("ltcc", "LFCG-1800+")]), "C-4"),
    ("C", dict(id="C-6 (3 B8666, no N016)", parts=[("lc", "hp900"), ("notch", "B8666"), ("notch", "B8666"), ("notch", "B8666"), ("ltcc", "LFCG-1800+")]), "C-4"),
    ("C", dict(id="C-4 (as built)", parts=[("lc", "hp900"), ("notch", "B8666"), ("notch", "N016MD9S"), ("notch", "B8666"), ("ltcc", "LFCG-1800+")]), "C-4"),
    ("D", dict(id="D-3 (1 N016)", parts=[("lc", "hp200"), ("notch", "N016MD9S"), ("ltcc", "LFCG-1800+")]), "D-1"),
    ("D", dict(id="D-4 (no stop part)", parts=[("lc", "hp200"), ("ltcc", "LFCG-1800+")]), "D-1"),
    ("D", dict(id="D-1 (as built)", parts=[("lc", "hp200"), ("notch", "N016MD9S"), ("notch", "N016MD9S"), ("ltcc", "LFCG-1800+")]), "D-1"),
]
out = []
for band, ch, src_id in NEW:
    ch["note"] = ch["id"]
    lcs = {n: C.LC(n) for k, n in ch["parts"] if k == "lc"}
    src = [r for r in res["bands"][band] if r["id"] == src_id][0]
    for key, v in src["lc"].items():
        lcs[key].vals = dict(v["values"])
        lcs[key].parts = {n: C.FB.snap_one(n, lcs[key].fam[n], x, band="any") for n, x in v["values"].items()}
    r = C.evaluate(band, ch, lcs, 300)
    r.pop("_curves", None)
    sp, mc = r["span"], r["mc"]["span"]
    g = [i for i, m in enumerate(sp["masks"]) if m["band_mhz"] == [1559.0, 1610.0]][0]
    row = dict(id=ch["id"], gnss_nom=sp["masks"][g]["value"], gnss_worst=mc["masks"][g].get("worst"),
               gnss_p2_5=mc["masks"][g].get("p2_5"), hi_min=sp["hi_1400_1427"]["min"], hi_ptp=sp["hi_1400_1427"]["ptp"],
               p1450=sp["points"].get("1450"), mean=sp["mean_loss_db"], hi_ripple_p97_5=mc.get("hi_ripple_p97_5"))
    print(json.dumps(row), flush=True)
    out.append(row)
json.dump(out, open(os.path.join(here, "cheaper_chains.json"), "w"), indent=1)
