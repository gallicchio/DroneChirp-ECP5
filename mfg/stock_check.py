#!/usr/bin/env python3
"""stock_check.py - is every line of the released BOM on JLCPCB's shelf now, for the boards to be assembled?

    python3 mfg/stock_check.py [--release DIR] [--boards N] [--out FILE] [--hours 1]

Reads the BOM that is uploaded (mfg/release/<board>_bom.csv) and the consigned list beside it, asks JLCPCB's parts search
again for every code whose answer is older than an hour (tools/jlc_api.fresh), and prints when it asked.  A line is
  SHORT   less in stock than the boards need with JLCPCB's attrition, or less than its smallest purchase;
  THIN    enough today, and less than THIN times the need: it can be gone by the day of the order;
  ENOUGH  the rest.
"In stock" is the free count, jlc_api.free_stock: the smaller of the shelf's and what others' orders leave of it.
A consigned line is bought elsewhere, so its stock here only says whether it still has to be.  A short line that is not
consigned stops the release (exit 1), unless gen/parts.STOCK_PLAN says what is done about it: {code: what}.
A stock of yesterday is no stock (~/pcbs/ai-pcb-design/guide/parts/sourcing-and-choosing.md, 2026-12-24)."""
import argparse, csv, datetime, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for p in (os.path.join(ROOT, "tools"), os.path.join(ROOT, "gen"), HERE):
    if p not in sys.path:
        sys.path.insert(0, p)
import board_info as BI
import jlc_api

THIN = 25                      # times the need: a hundred of an RF filter went in a week (LFCG-1800+, 50 to 1, 2026-12-18)


def lines_of(rel):
    """[(code, designators, comment)] of the uploaded BOM, and {mpn: row} of the consigned list."""
    name = os.path.join(rel, "%s_rev%s" % (BI.NAME, BI.REV))
    bom = [(r["LCSC"].strip(), [x.strip() for x in r["Designator"].split(",") if x.strip()], r["Comment"])
           for r in csv.DictReader(open(name + "_bom.csv", encoding="utf-8"))]
    cons = {}
    if os.path.exists(name + "_consigned.csv"):
        cons = {r["MPN"]: r for r in csv.DictReader(open(name + "_consigned.csv", encoding="utf-8"))}
    return bom, cons


def survey(rel, boards, hours=1.0):
    """[dict(code, mpn, refs, value, need, loss, buy, stock, state, unit, consigned, plan)], and how many were asked now."""
    import parts
    plan = getattr(parts, "STOCK_PLAN", {})
    bom, cons = lines_of(rel)
    theirs = {r["Designators"]: m for m, r in cons.items()}
    codes = [c for c, _r, _v in bom if re.fullmatch(r"C\d+", c)]
    asked = jlc_api.fresh(codes, hours)
    out = []
    for code, refs, value in bom:
        mpn = theirs.get(",".join(refs))
        part = jlc_api.by_code(code)[0] if re.fullmatch(r"C\d+", code) else None
        need = len(refs) * boards
        loss = int((part or {}).get("lossNumber") or 0)
        least = int((part or {}).get("minPurchaseNum") or 1)
        stock = jlc_api.free_stock(part)              # not stockCount: others' orders have a part of that
        buy = max(need + loss, least)
        state = "SHORT" if stock < buy else "THIN" if stock < THIN * need else "ENOUGH"
        out.append(dict(code=code, mpn=mpn or (part or {}).get("componentModelEn") or value, refs=refs, value=value, need=need,
                        loss=loss, buy=buy, stock=stock, state=state, unit=jlc_api.unit_price(part, buy) if part else None,
                        consigned=bool(mpn), plan=plan.get(code)))
    return out, asked


def table(rows, boards, when, asked):
    order = {"SHORT": 0, "THIN": 1, "ENOUGH": 2}
    stop = [r for r in rows if r["state"] == "SHORT" and not r["consigned"] and not r["plan"]]
    L = ["# %s rev %s: is every part there? (%d assembled boards)" % (BI.NAME, BI.REV, boards), "",
         "JLCPCB's parts search, asked %s for all %d lines (`python3 mfg/stock_check.py`; %d answers were new).  \"Needed\" "
         "is with JLCPCB's attrition or its smallest purchase.  Thin: under %d times what the boards use." % (
             when, len(rows), asked, THIN), "",
         "| state | code | part | references | needed | free | what is done |", "|---|---|---|---|---:|---:|---|"]
    for r in sorted(rows, key=lambda r: (order[r["state"]], not r["consigned"], r["stock"] / max(1.0, r["need"]))):
        if r["state"] == "ENOUGH" and not r["consigned"]:
            continue
        refs = ", ".join(r["refs"][:6]) + (" ... (%d)" % len(r["refs"]) if len(r["refs"]) > 6 else "")
        what = ("CONSIGNED: bought elsewhere and sent to JLCPCB" if r["consigned"] else r["plan"] or
                ("**NOTHING YET: this stops the release**" if r["state"] == "SHORT" else "reserve or buy it into JLCPCB's parts library first"))
        L.append("| %s | %s | %s | %s | %d | %s | %s |" % (r["state"], r["code"], r["mpn"], refs, r["buy"], "{:,}".format(r["stock"]), what))
    n = {k: sum(1 for r in rows if r["state"] == k) for k in order}
    L += ["", "The other %d lines are there with at least %d times the need." % (
        sum(1 for r in rows if r["state"] == "ENOUGH" and not r["consigned"]), THIN)]
    return L, stop, n


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--release", default=os.path.join(ROOT, "mfg", "release"))
    ap.add_argument("--boards", type=int, default=(getattr(BI, "ORDER", None) or {}).get("pcba_qty", 2))
    ap.add_argument("--hours", type=float, default=1.0)
    ap.add_argument("--out", default=None)
    a = ap.parse_args(argv)
    rows, asked = survey(a.release, a.boards, a.hours)
    if not rows:
        print("stock_check: FAILED: no line on the BOM")
        return 1
    when = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    L, stop, n = table(rows, a.boards, when, asked)
    if a.out:
        open(a.out, "w", encoding="utf-8").write("\n".join(L) + "\n")
    print("\n".join(L))
    for r in stop:
        print("  SHORT %s %s (%s): %d in stock, %d needed" % (r["code"], r["mpn"], ",".join(r["refs"][:6]), r["stock"], r["buy"]))
    print("stock_check: %s: %d boards, asked %s: %d lines enough, %d thin, %d short (%d of them consigned, %d with a plan, %d with none)" % (
        "FAILED" if stop else "ok", a.boards, when, n["ENOUGH"], n["THIN"], n["SHORT"],
        sum(1 for r in rows if r["state"] == "SHORT" and r["consigned"]),
        sum(1 for r in rows if r["state"] == "SHORT" and not r["consigned"] and r["plan"]), len(stop)))
    return 1 if stop else 0


if __name__ == "__main__":
    sys.exit(main())
