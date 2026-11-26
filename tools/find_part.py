#!/usr/bin/env python3
"""Find the best stocked JLCPCB code for a passive or a named part: Basic first, then stock.

    python3 tools/find_part.py "10kΩ 0402" "100nF 0402" ...      free-text queries
Each query's words must all appear in the part's description or model (case-insensitive); prints the top rows.
Used while writing gen/parts.py; the release re-checks every code against its description.
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jlc_api


def best(query, n=4, must=None):
    words = (must or query).lower().split()
    rows, ts, total = jlc_api.sweep(query, page_size=100, max_pages=2, slim=False)
    ok = []
    for it in rows:
        text = " ".join(str(it.get(k) or "") for k in ("describe", "componentModelEn", "componentSpecificationEn")).lower()
        if all(w in text for w in words) and (it.get("stockCount") or 0) > 0:
            ok.append(it)
    ok.sort(key=lambda it: (jlc_api.library_type(it) == "Extended", -(it.get("stockCount") or 0)))
    return ok[:n], ts


if __name__ == "__main__":
    for q in sys.argv[1:]:
        must = None
        if "|" in q:
            q, must = q.split("|", 1)
        rows, ts = best(q, must=must)
        print("== %s%s" % (q, (" [" + must + "]") if must else ""))
        for it in rows:
            print("  %-10s %-8s %-28s %-12s %8d $%-7.4f %s" % (it["componentCode"], jlc_api.library_type(it),
                  (it.get("componentModelEn") or "")[:28], (it.get("componentSpecificationEn") or "")[:12],
                  it.get("stockCount") or 0, jlc_api.unit_price(it, 50), (it.get("describe") or "")[:70]))
