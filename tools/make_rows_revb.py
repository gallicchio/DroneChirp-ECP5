#!/usr/bin/env python3
"""Rev B's four filter rows from the integrated-filter study (sim/integrated_filters/results.json and chains.py):
each row's chain in order, every LC part with its fitted value and stocked code, and each integrated part by name.

    python3 tools/make_rows_revb.py        -> build/filter_rows_revb.json

Rows (CLAUDE_CODE_CHAT.md Prompt 13; sim/integrated_filters/README.md section 9; L2/L5 from docs/gnss_timing/FRONTEND.md
section 3.5):
    A  10-350 MHz            A-1        lpA (LC) -> LFCG-360+
    B  200-1100 MHz          B-1        hp200 (LC) -> lp1300 (LC) -> LFCG-1200+
    C  650-1875 MHz + GNSS   C-7        hp650 (LC) -> B8666 -> B8666 -> B8666 -> LFCG-1800+
    D  200-1500 MHz + GNSS   D-7        hp200 (LC) -> LFCV-1450+ -> LFCV-1450+ -> LFCG-1800+   (since 2026-11-25, Prompt 40:
                                         D-6's LC GNSS arms, lpg4, detuned ~150 MHz as laid; sim/as_laid_rows.py)

Rows C and D changed again on 2026-11-25 (CLAUDE_CODE_CHAT.md Prompt 32): D became CHORD's row (an LFCV-1450+ stops
1.7-2.9 GHz, which CHORD's 3.2 GS/s folds onto its band; D-5's LC values unchanged), and C's high-pass moved from 900
to 650 MHz so that one row still covers DSA-2000 (sim/integrated_filters/chains.py bands C650 and D1500).

Rows C and D changed on 2026-11-24 (CLAUDE_CODE_CHAT.md Prompts 20-21; docs/REVB.md): the Knowles N016MD9S notches
($170.48 each, six a board) went. C takes a third RF360 B8666; D takes rev A's LC GNSS arms, refitted over an ensemble
of boards around the LFCG-1800+.

The L2/L5 ceramic notches (the study's "+L2L5" chains) are not fitted in rev B (docs/REVB.md): no catalogue L5 part
exists, and the L2 one (Knowles DLI N012ME9S) is 8.9 x 7.6 mm, $100-170, 16 weeks, 20 dB only over 1222-1233 MHz and
3-6 dB of loss at 1300-1350 MHz, inside C and D (docs/research/REVB_PARTS.md).  C's and D's patterns notch the L2
group instead (docs/gnss_timing/FRONTEND.md 3.5, fix 1); the isolation measurement (ISOLATION_MEASUREMENT.md) decides
whether a custom notch is ever needed.
"""
import json, os, re, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "sim", "integrated_filters"))
R = json.load(open(os.path.join(ROOT, "sim", "integrated_filters", "results.json")))
# round seven: the LC values refitted through the rows as laid (sim/as_laid_fit.py), where they exist, in place of the
# lumped fit's (results.json): {chain id: {"sections": {section: {"values", "parts"}}}}
_ALF = os.path.join(ROOT, "build", "as_laid_fit.json")
AS_LAID = json.load(open(_ALF)) if os.path.exists(_ALF) else {}
src = open(os.path.join(ROOT, "sim", "integrated_filters", "chains.py")).read()


def steps_of(section):
    """The section's ladder steps, read from chains.py's table (no import: it needs numpy/scipy)."""
    m = re.search(r'"%s": dict\(steps=(\[.*?\]),\s*\n?\s*start' % re.escape(section), src, re.S)
    return [list(s) for s in eval(m.group(1))]


ROWS = {"A": ("A", "A-1", "10-350 MHz", "cosmic dawn, EoR and low-frequency arrays (EDGES, MIST, PRIZM, REACH, SARAS, LEDA, HERA, MWA, LOFAR, SKA-Low, OVRO-LWA, ALBATROS)"),
        "B": ("B", "B-1", "200-1100 MHz", "intensity mapping (CHIME, HIRAX, PUMA, MeerKAT UHF, Tianlai, SKA-Mid B1)"),
        "C": ("C650", "C-7", "650-1875 MHz, GNSS L1 stopped", "DSA-2000 and the L-band arrays (MeerKAT L, ASKAP, FAST, GBT L, DSA-110, uGMRT B5, VLA L, Parkes UWL's lower part)"),
        "D": ("D1500", "D-7", "200-1500 MHz, GNSS L1 reduced", "CHORD, and arrays to 1.5 GHz (BINGO, FAST, uGMRT, GBT UWBR's lower part)")}
NOTCH = {"N016MD9S": "N016MD9S", "N016MD9S@1177.5": "NOTCH_L5", "N016MD9S@1234.5": "NOTCH_L2", "B8666": "B8666"}
out = {"note": __doc__, "rows": {}}
for row, (band, cid, title, users) in ROWS.items():
    c = next(c for c in R["bands"][band] if c["id"] == cid)
    chain = []
    for kind, name in c["parts"]:
        if kind == "lc":
            sec = c["lc"][name]
            alf = AS_LAID.get(cid, {}).get("sections", {}).get(name)
            if alf:                                       # refitted as laid (sim/as_laid_fit.py)
                sec = dict(values=alf["values"], parts=alf["parts"])
            fitted = []
            for n, v in sec["values"].items():
                p = sec["parts"][n]
                mpn = p["mpn"]
                pkg = "0603" if mpn.startswith("LQW18") or mpn.startswith("GRM188") else "0402"
                fitted.append(dict(name=n, value=v, tol=p.get("tol"), mpn=mpn, lcsc=p.get("lcsc"), stock=p.get("stock"), package=pkg))
            chain.append(dict(kind="lc", section=name, ladder=steps_of(name), fitted=fitted,
                              source="build/as_laid_fit.json (as laid)" if alf else "results.json (lumped)"))
        elif kind == "ltcc":
            chain.append(dict(kind="ltcc", part=name))
        else:
            chain.append(dict(kind="notch", part=NOTCH[name], modelled_as=name))
    s = c["span"]
    out["rows"][row] = dict(title=title, users=users, chain_id=cid, chain=chain,
                            figures=dict(mean_loss_db=s.get("mean_loss_db"), hi_1400_1427=s.get("hi_1400_1427"),
                                         masks=s.get("masks"), skirts=s.get("skirts")))
p = os.path.join(ROOT, "build", "filter_rows_revb.json")
json.dump(out, open(p, "w"), indent=1)
for row, d in out["rows"].items():
    print(row, d["chain_id"], " -> ".join((e["section"] + "(%d)" % len(e["fitted"])) if e["kind"] == "lc" else e["part"] for e in d["chain"]))
