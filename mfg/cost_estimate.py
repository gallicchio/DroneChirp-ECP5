#!/usr/bin/env python3
"""What an order of this board costs at JLCPCB ("5 PCBs, 2 assembled" by default), from the netlist's BOM and
JLCPCB's live prices (tools/jlc_api.py, cached with the time asked).  Shared by both DroneChirp boards (docs/PARITY.md
rule 4): the board's own numbers come from gen/board_info.py (PCB_LAYERS, PCB_MODEL, VIA_IN_PAD, OUTLINE_DESC; the pod's
4-layer defaults where a field is missing) and the outline's area from gen/outline.OUTLINE.

    python3 mfg/cost_estimate.py [--boards 5] [--assembled 2] [--refresh]

The fees are JLCPCB's cart as CostasLink-PYNQ-Z2's estimate calibrated them (ECP5-2ADC-2DAC's order, 2026-10-09;
CLAUDE_PCB.md section 8): components x 1.0066; feeder loading $2.70 per Extended code; SMT $0.0017 a pad + $1.50 a
board; through-hole $0.0157 a joint; Standard PCBA setup $51.50, stencil $16.54 (both sides), packaging $0.51.  This
board is assembled on both sides (every part build/placement.json puts on B.Cu): a second side's setup is an estimate
($25).  The bare boards are a model with a range until the cart gives the number.  Writes build/COST_ESTIMATE.md.
"""
import argparse, collections, datetime, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for p in (os.path.join(ROOT, "tools"), os.path.join(ROOT, "gen")):
    sys.path.insert(0, p)
import jlc_api
import board_info as BI
from sexp import parse, kids, kid, val

FEES = dict(parts_markup=1.0066, feeder_per_extended=2.70, smt_per_pad=0.0017, smt_per_board=1.50, tht_per_joint=0.0157,
            setup=51.50, second_side_setup=25.0, stencil_both=16.54, packaging=0.51, confirm_production=1.05, duty=0.35)
# the bare-board model: the board's own (gen/board_info.PCB_MODEL) or the pod's 4-layer one
PCB_MODEL = getattr(BI, "PCB_MODEL", None) or dict(ref_price=24.80, ref_area_cm2=15.3, per_m2_low=70.6, per_m2_high=350.0,
                                                  enig_extra=(0.0, 20.0), via_in_pad=(0.0, 0.0))
PCB_LAYERS = getattr(BI, "PCB_LAYERS", 4)
SHIPPING = (25.0, 40.0)


def bom():
    """[(ref, value, footprint, lcsc, dnp)] from the netlist."""
    doc = parse(open(BI.NETLIST, encoding="utf-8").read())[0]
    out = []
    for c in kids(kid(doc, "components"), "comp"):
        ref = val(kid(c, "ref"))
        fp = val(kid(c, "footprint")) or ""
        fields = {}
        fl = kid(c, "fields")
        for f in kids(fl, "field") if fl else []:
            if len(f) > 2:
                fields[val(kid(f, "name"))] = val(f, 2)
        props = {val(kid(p, "name")): 1 for p in kids(c, "property") if kid(p, "name")}
        out.append((ref, val(kid(c, "value")), fp.split(":")[-1], fields.get("LCSC"), "dnp" in props))
    return out


def pads_of():
    """footprint name -> (SMD pads, through-hole joints), from the board's library."""
    import glob, re
    out = {}
    for f in glob.glob(os.path.join(BI.HW, "lib", BI.LIB + ".pretty", "*.kicad_mod")):
        t = open(f, encoding="utf-8").read()
        smd = len(re.findall(r'\(pad "[^"]+" smd', t))
        tht = len(re.findall(r'\(pad "[^"]+" thru_hole', t))
        out[os.path.basename(f)[:-10]] = (smd, tht)
    return out


def price_at(part, qty):
    best = None
    for pr in part.get("componentPrices") or []:
        if qty >= (pr.get("startNumber") or 0):
            best = pr.get("productPrice")
    if best is None and part.get("componentPrices"):
        best = part["componentPrices"][0].get("productPrice")
    return float(best or 0.0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--boards", type=int, default=5)
    ap.add_argument("--assembled", type=int, default=2)
    ap.add_argument("--refresh", action="store_true")
    a = ap.parse_args()
    rows = bom()
    fp_pads = pads_of()
    lines = collections.OrderedDict()
    smd_pads = tht = 0
    import json
    _pl = os.path.join(ROOT, "build", "placement.json")
    bottom = ({r for r, v in json.load(open(_pl))["place"].items() if v[3] == "B"} if os.path.exists(_pl) else
              {"J1"} | {r for r, v, fp, l, d in rows if fp.startswith(("R_2512", "SOT-223"))})
    # rev B: consigned parts (gen/parts.py `consign`: bought at Digi-Key, consigned to JLCPCB's warehouse, 2 % at least
    # $10) and parts fitted by hand (the GNSS cans), by MPN from the netlist
    from parts import PARTS
    cons = {p["mpn"]: p["consign"] for p in PARTS.values() if p.get("consign") and p.get("mpn")}
    hand = {p["mpn"]: p for p in PARTS.values() if not p.get("lcsc") and not p.get("consign") and p.get("mpn") and p.get("fp")}
    mpn_of = {}
    doc = parse(open(BI.NETLIST, encoding="utf-8").read())[0]
    for c in kids(kid(doc, "components"), "comp"):
        fl = kid(c, "fields")
        for f in kids(fl, "field") if fl else []:
            if len(f) > 2 and val(kid(f, "name")) == "MPN":
                mpn_of[val(kid(c, "ref"))] = val(f, 2)
    consigned = collections.Counter()
    by_hand = collections.Counter()
    for ref, value, fp, lcsc, dnp in rows:
        if dnp:
            continue
        m = mpn_of.get(ref)
        if m in cons:
            consigned[m] += 1
            s, t = fp_pads.get(fp, (0, 0))
            smd_pads += s
            tht += t
            continue
        if not lcsc and m in hand:
            by_hand[m] += 1
    for ref, value, fp, lcsc, dnp in rows:
        if dnp or not lcsc or mpn_of.get(ref) in cons:
            continue
        s, t = fp_pads.get(fp, (0, 0))
        smd_pads += s
        tht += t
        lines.setdefault(lcsc, dict(refs=[], value=value, fp=fp))["refs"].append(ref)
    parts_total, extended, missing, short = 0.0, 0, [], []
    detail = []
    for code, ln in lines.items():
        part, ts = jlc_api.by_code(code, refresh=a.refresh)
        n = len(ln["refs"]) * a.assembled
        if part is None:
            missing.append(code)
            continue
        loss = int(part.get("lossNumber") or 0)
        mn = int(part.get("minPurchaseNum") or 1)
        buy = max(n + loss, mn)
        unit = price_at(part, buy)
        cost = buy * unit
        parts_total += cost
        lib = jlc_api.library_type(part)
        if lib == "Extended":
            extended += 1
        stock = int(part.get("stockCount") or 0)
        if stock < buy:
            short.append("%s %s (%s): %d in stock, %d needed" % (code, part.get("componentModelEn"), ",".join(ln["refs"][:4]), stock, buy))
        detail.append((cost, code, part.get("componentModelEn") or "", ln["value"], len(ln["refs"]), buy, unit, lib, stock))
    detail.sort(reverse=True)
    import outline as O
    pts = O.OUTLINE
    area = abs(sum(pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1] for i in range(len(pts)))) / 2 / 100.0   # cm2
    vip = PCB_MODEL.get("via_in_pad", (0.0, 0.0)) if getattr(BI, "VIA_IN_PAD", False) else (0.0, 0.0)
    pcb_lo = PCB_MODEL["ref_price"] * max(1.0, area / PCB_MODEL["ref_area_cm2"]) * 0.6 + PCB_MODEL["enig_extra"][0] + vip[0]
    pcb_hi = PCB_MODEL["ref_price"] + area * 1e-4 * PCB_MODEL["per_m2_high"] * a.boards + PCB_MODEL["enig_extra"][1] + vip[1]
    pcb_lo, pcb_hi = sorted((pcb_lo, pcb_hi))
    asm = (FEES["setup"] + FEES["second_side_setup"] + FEES["stencil_both"] + FEES["packaging"] + FEES["confirm_production"]
           + FEES["feeder_per_extended"] * extended + (FEES["smt_per_board"] + FEES["smt_per_pad"] * smd_pads
           + FEES["tht_per_joint"] * tht) * a.assembled)
    cons_lines = []
    cons_total = 0.0
    for m, n in consigned.items():
        c = cons[m]
        q = n * a.assembled + 1                          # one spare a line
        unit = float(c.get("dk_unit") or 0.0)
        cons_total += q * unit
        cons_lines.append((q * unit, m, n, q, unit, c.get("digikey"), c.get("seen")))
    cons_lines.sort(reverse=True)
    cons_fee = max(10.0, 0.02 * cons_total) if cons_total else 0.0
    hand_total = 0.0
    for m, n in by_hand.items():
        hand_total += n * a.assembled * 1.03             # the Harwin S03 cans at Digi-Key, about $1.03 at 10
    parts = parts_total * FEES["parts_markup"] + cons_total + cons_fee + hand_total
    sub_lo = pcb_lo + asm + parts
    sub_hi = pcb_hi + asm + parts
    tot_lo = sub_lo * (1 + FEES["duty"]) + SHIPPING[0]
    tot_hi = sub_hi * (1 + FEES["duty"]) + SHIPPING[1]
    when = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    L = ["# %s: what an order costs" % BI.NAME, "",
         "%d boards, %d assembled; prices from JLCPCB's parts API (%s); `python3 mfg/cost_estimate.py`." % (a.boards, a.assembled, when), "",
         "| | low | high |", "|---|---:|---:|",
         "| bare boards (%d layers, %s, %.0f cm2%s, model) | $%.0f | $%.0f |" % (
             PCB_LAYERS, getattr(BI, "OUTLINE_DESC", "a %.0f x %.0f mm T" % (O.W, O.L)), area,
             ", via-in-pad" if getattr(BI, "VIA_IN_PAD", False) else "", pcb_lo, pcb_hi),
         "| assembly fees (two sides, %d Extended codes at $%.2f, %d SMD pads and %d through-hole joints a board) | $%.0f | $%.0f |"
         % (extended, FEES["feeder_per_extended"], smd_pads, tht, asm, asm),
         "| parts at JLCPCB (%d lines, attrition and minimum buys included) | $%.0f | $%.0f |" % (len(lines), parts_total * FEES["parts_markup"], parts_total * FEES["parts_markup"]),
         "| consigned parts (Digi-Key, one spare a line; %d lines) and JLCPCB's consignment fee (2 %%, at least $10) | $%.0f | $%.0f |" % (len(cons_lines), cons_total + cons_fee, cons_total + cons_fee),
         "| parts fitted by hand (the GNSS shield cans) | $%.0f | $%.0f |" % (hand_total, hand_total),
         "| duty (35 %%) and shipping | $%.0f | $%.0f |" % (sub_lo * FEES["duty"] + SHIPPING[0], sub_hi * FEES["duty"] + SHIPPING[1]),
         "| **total** | **$%.0f** | **$%.0f** |" % (tot_lo, tot_hi),
         "| per assembled board | $%.0f | $%.0f |" % (tot_lo / a.assembled, tot_hi / a.assembled), "",
         "## The parts that cost the most", "", "| code | part | value | refs | bought | unit | type | stock |", "|---|---|---|---:|---:|---:|---|---:|"]
    for cost, code, mpn, value, nref, buy, unit, lib, stock in detail[:15]:
        L.append("| %s | %s | %s | %d | %d | $%.3f | %s | %d |" % (code, mpn, value, nref, buy, unit, lib, stock))
    if cons_lines:
        L += ["", "## Consigned parts (Digi-Key, to JLCPCB's warehouse)", "", "| MPN | a board | bought | unit | line | Digi-Key | seen |",
              "|---|---:|---:|---:|---:|---|---|"]
        for cost, m, n, q, unit, dk, seen in cons_lines:
            L.append("| %s | %d | %d | $%.2f | $%.0f | %s | %s |" % (m, n, q, unit, cost, dk, seen))
    if short:
        L += ["", "## Short at JLCPCB on the day", ""] + ["- " + s for s in short]
    if missing:
        L += ["", "## Codes the API did not return", ""] + ["- " + m for m in missing]
    os.makedirs(os.path.join(ROOT, "build"), exist_ok=True)
    out = os.path.join(ROOT, "build", "COST_ESTIMATE.md")
    open(out, "w").write("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
