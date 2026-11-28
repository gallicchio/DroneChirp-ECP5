#!/usr/bin/env python3
"""The JLCPCB order files from the board: Gerbers and drill (zipped), the BOM and the placement lists (CPL), in
mfg/release/, and what was checked on the way.

    python3 mfg/make_release.py            (python3 mfg/make_release.py --refresh: re-fetch JLCPCB's land drawings)
    python3 mfg/make_release.py --label "rev B release candidate, 2026-11-25, awaiting Jason's review"
                                           (the release notes' status, in their title and first line; default DRAFT)

Since 2026-11-26 the pair-skew gate (sim/pair_skew.py --gate, PAIR_SKEW.txt) runs first.  Since 2026-11-25 it has the
ECP5-2ADC-2DAC board's placement gates (mfg/footprint_check.py, mfg/jlc_rotation.py,
mfg/preview_check.py, ported from there):

- every ordered code's EasyEDA land drawing (JLCPCB's) is laid on the board's footprint (FOOTPRINT_CHECK.txt); a part
  that wants a hole the board does not drill stops the release;
- the quarter turn that laid it there predicts the CPL rotation correction of every part nobody has read in a preview,
  and where their drawing's origin is not ours the upload CPL is moved to theirs (the datum);
- the board file's bottom-side convention is checked against the rule the rotations assume;
- the upload CPL is then placed, as JLCPCB will, against the board (PREVIEW_CHECK.txt): a pad off its land, a pin 1
  off our pad 1, a cathode on the anode or a body facing the wrong way stops the release.

DroneChirp-TXR_revB_cpl_jlcpcb_upload.csv is the one to upload; _cpl_kicad_native.csv is KiCad's own numbers.
PLACEMENT_CHECKS.txt lists every predicted, moved or unmodelled part for the preview.
"""
import collections, csv, json, math, os, re, shutil, subprocess, sys, zipfile
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for p in (os.path.join(ROOT, "tools"), os.path.join(ROOT, "gen"), HERE):
    sys.path.insert(0, p)
import kienv
import board_info as BI
from sexp import parse, kids, kid, val
import jlc_rotation
from jlc_rotation import cpl_rotation, checked
import footprint_check as FC
import preview_check

OUT = os.path.join(ROOT, "mfg", "release")
# every copper layer the board has (gen/board_info.PCB_LAYERS: the pod 4, the ECP5 board 6), then the rest
LAYERS = ",".join(["F.Cu"] + ["In%d.Cu" % k for k in range(1, getattr(BI, "PCB_LAYERS", 4) - 1)] + ["B.Cu"]
                  + "F.Paste,B.Paste,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts".split(","))


def netlist_parts():
    doc = parse(open(BI.NETLIST, encoding="utf-8").read())[0]
    out = {}
    for c in kids(kid(doc, "components"), "comp"):
        ref = val(kid(c, "ref"))
        fields = {}
        fl = kid(c, "fields")
        for f in kids(fl, "field") if fl else []:
            if len(f) > 2:
                fields[val(kid(f, "name"))] = val(f, 2)
        props = {val(kid(p, "name")) for p in kids(c, "property") if kid(p, "name")}
        out[ref] = dict(value=val(kid(c, "value")), fp=(val(kid(c, "footprint")) or "").split(":")[-1],
                        lcsc=fields.get("LCSC"), mpn=fields.get("MPN"), dnp="dnp" in props)
    return out


def blockers():
    """mfg/release_blockers.md (forked: each board its own), if the board has one: its "- " lines, each an open item the release notes list under
    "Not ready to order" (e.g. a BOM line whose part number nobody has confirmed; docs/TO_FETCH.md says why).  Added by
    Pod fix agent 6, 2026-11-27, for the pod's R418."""
    path = os.path.join(HERE, "release_blockers.md")
    if not os.path.exists(path):
        return []
    return [l.rstrip() for l in open(path) if l.startswith("- ")]


def drc_state():
    """tools/pcb_check.py's last DRC of this board (hardware/checks/drc.json), if it is newer than the board: the text of
    the release notes' DRC item, or None when the board is clean."""
    path = os.path.join(BI.CHECKS, "drc.json")
    if not os.path.exists(path) or os.path.getmtime(path) < os.path.getmtime(BI.PCB):
        return "the board is DRC-clean: run `python3 tools/pcb_check.py` (its last result is older than the board);"
    d = json.load(open(path))
    v, u, p = (len(d.get(k, [])) for k in ("violations", "unconnected_items", "schematic_parity"))
    if not (v or u or p):
        return None
    return "the board is fully routed and DRC-clean (`python3 tools/pcb_check.py`: %d violations, %d unconnected, %d parity);" % (v, u, p)


def consignments():
    """Rev B: the parts JLCPCB stocks too few of (or none), bought from Digi-Key and consigned to its warehouse
    (gen/parts.py's `consign`), by MPN: {mpn: consign dict}.  Also the parts fitted by hand after assembly (no LCSC code,
    no consignment: the GNSS shield cans clip on); a part marked lcsc_pending is not one of them (it goes on the BOM as
    "LCSC PENDING <MPN>")."""
    from parts import PARTS
    cons, hand = {}, {}
    for k, p in PARTS.items():
        if p.get("consign") and p.get("mpn"):
            cons[p["mpn"]] = dict(p["consign"], key=k)
        elif not p.get("lcsc") and p.get("mpn") and p.get("fp") and not p.get("lcsc_pending"):
            hand[p["mpn"]] = k
    return cons, hand


def predicted_corrections(rows, fits):
    """Per model code, the correction JLCPCB's own drawing predicts, from the quarter turn that laid it on our
    footprint by pin number (GPiBridge, 2026-10-06: right on every part in its preview; ECP5-2ADC-2DAC's method).  A
    fit at d degrees predicts 360 - d on the top.  On the bottom this board stores KiCad's own top-to-bottom mirrored
    pads (jlc_rotation.BOTTOM_STORED_X_MIRRORED False), against which JLCPCB's mirrored view and BOTTOM_FLIP's
    180 - angle make the same 360 - d (ECP5-2ADC-2DAC's left-right file needed d + 180).  Two-pad parts carry no
    prediction: their polarity is a mark, not a pin number."""
    out = {}
    for code in sorted({r["model"] for r in rows if r["model"]}):
        ft, fb = fits.get((code, False)), fits.get((code, True))
        cands = []
        for fit, side in ((ft, "top"), (fb, "bottom")):
            if fit and fit.get("how") == "by name" and fit.get("n", 0) >= 3 and fit["worst"] <= FC.LAND_WARN:
                pred = (360 - fit["deg"]) % 360 if (side == "top" or not jlc_rotation.BOTTOM_STORED_X_MIRRORED) \
                    else (fit["deg"] + 180) % 360
                cands.append((pred, side, fit))
        if not cands:
            f = ft or fb
            out[code] = (None, "no prediction: " + ("no land drawing" if f is None else
                                                    "two pads, polarity is a mark" if f.get("n", 0) < 3 else
                                                    "no fit by pin number"))
        elif len(cands) == 2 and cands[0][0] != cands[1][0]:
            out[code] = (cands[0][0], "top-side fit says %d, bottom-side fit says %d: DISAGREE, the top one is used"
                         % (cands[0][0], cands[1][0]))
        else:
            pred, side, fit = cands[0]
            out[code] = (pred, "from the %s-side fit at %d deg, %d pads by number, worst %.2f mm%s"
                         % (side, fit["deg"], fit["n"], fit["worst"],
                            "" if len(cands) == 1 else "; the other side's fit says the same"))
    return out


def datum_shift(r, fits):
    """How far to move one placement in the JLCPCB CPL (x right, y up, mm).  JLCPCB puts THEIR drawing's origin at the
    CPL's position; where that is not ours, the part lands off its pads by the difference (every USB-C so far).
    footprint_check's fit says where their origin sits in our footprint's stored frame (dx, dy, y down); turned with
    the part it is the move on the board, on either side (the bottom's stored pads are already mirrored, and JLCPCB's
    mirrored view carries their origin to the same point).  Only past DATUM_OK and when the fit is good."""
    fit = fits.get((r["model"], r["side"] == "bottom"))
    if not fit or math.hypot(fit["dx"], fit["dy"]) <= FC.DATUM_OK or fit.get("all_worst", fit["worst"]) > FC.LAND_OK:
        return 0.0, 0.0
    a = math.radians(r["rot"])
    sx = fit["dx"] * math.cos(a) + fit["dy"] * math.sin(a)
    sy = -fit["dx"] * math.sin(a) + fit["dy"] * math.cos(a)
    return round(sx, 3), round(-sy, 3)                        # the CPL's y points up


def write_cpls(rows, fits, preds, outdir):
    """Two CPLs: the one to upload (JLCPCB's conventions: the bottom-side mirror, the corrections read in previews or
    predicted from their drawings, the datum shifts) and KiCad's native numbers for reference."""
    unchecked = collections.OrderedDict()                     # model code -> placements never seen right in a preview
    moved = []
    for name, corrected in (("%s_rev%s_cpl_jlcpcb_upload.csv" % (BI.NAME, BI.REV), True),
                            ("%s_rev%s_cpl_kicad_native.csv" % (BI.NAME, BI.REV), False)):
        with open(os.path.join(outdir, name), "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
            for r in rows:
                x, y = r["x"], r["y"]
                if corrected:
                    pred = preds.get(r["model"], (None, ""))[0]
                    rot = cpl_rotation(r["rot"], r["side"], r["fpshort"], r["model"] or "", pred)
                    if not checked(r["fpshort"], r["model"] or ""):
                        unchecked.setdefault(r["model"] or r["mpn"], []).append(r)
                    dx, dy = datum_shift(r, fits)
                    if r["model"] in jlc_rotation.VIEWER_HALF_TURN:
                        # JLCPCB's viewer turns this part's drawing a half turn about its body's centre B; every pad
                        # then lands 2B (turned with the part) away, so the CPL point goes back by that (x right, y up)
                        if r["side"] != "top":
                            raise SystemExit("FAILED: %s: a viewer half turn on the bottom side is not handled" % r["ref"])
                        bc = FC.body_centre(r["model"])
                        a = math.radians(rot)
                        tx = 2 * bc[0] * math.cos(a) + 2 * bc[1] * math.sin(a)
                        ty = -2 * bc[0] * math.sin(a) + 2 * bc[1] * math.cos(a)
                        dx, dy = round(dx - tx, 3), round(dy + ty, 3)
                    if dx or dy:
                        moved.append((r, dx, dy))
                        x, y = x + dx, y + dy
                else:
                    rot = r["rot"] % 360.0
                w.writerow([r["ref"], "%.4f" % x, "%.4f" % y, "Top" if r["side"] == "top" else "Bottom", "%g" % rot])
    return unchecked, moved


def placement_checks(rows, unchecked, fits, preds, moved, outdir, conv, conv_fp):
    """What to look at in JLCPCB's 'Confirm parts placement' preview, part by part (PLACEMENT_CHECKS.txt).  Returns
    {code: refs} of the parts JLCPCB holds no land drawing for: the preview is the only check of those."""
    nowhere = collections.OrderedDict()
    for r in rows:
        f = fits.get((r["model"], r["side"] == "bottom")) or fits.get((r["model"], r["side"] != "bottom"))
        if f is None and r["fpshort"] not in jlc_rotation.ROTATION_NA:
            nowhere.setdefault(r["model"] or "consigned " + r["mpn"], []).append(r["ref"])
    L = ["%s rev %s: PLACEMENT CHECKS for JLCPCB's preview" % (BI.NAME, BI.REV), "",
         "Bottom-side convention: the board file stores its back-side pads mirrored %s (checked on %s), as "
         "jlc_rotation.BOTTOM_STORED_X_MIRRORED = %s assumes." % (conv, conv_fp, jlc_rotation.BOTTOM_STORED_X_MIRRORED), ""]
    if moved:
        L += ["MOVED in the upload CPL to where JLCPCB's library puts the part's origin (their drawing's zero is not ours;",
              "FOOTPRINT_CHECK.txt's 'datum').  In the preview each should sit squarely on its pads.  If one sits off them",
              "by about the same distance the other way, their library has changed: say so.", ""]
        for r, dx, dy in moved:
            L.append("  %-6s %-6s %-10s %-44s moved (%+.3f, %+.3f) mm (x right, y up)"
                     % (r["ref"], r["side"], r["model"], r["fpshort"][:44], dx, dy))
        L.append("")
    if nowhere:
        L += ["NO LAND DRAWING at JLCPCB (EasyEDA holds none for the code): nothing here can compute these; the preview",
              "decides their rotation and position.  Check each against the board's silkscreen and pin-1 mark:", ""]
        for code, refs in nowhere.items():
            r0 = next(r for r in rows if r["ref"] == refs[0])
            L.append("  %-12s %-44s %s (%s)" % (code, r0["fpshort"][:44], " ".join(refs), r0["side"]))
        L.append("")
    L += ["The CPL's rotations are the board file's stored angles plus mfg/jlc_rotation.py: the bottom-side mirror, then",
          "the per-part correction -- read in a preview where somebody has, else PREDICTED from JLCPCB's own drawing of",
          "the part turned until its pads lie on ours by pin number (or, where they number the pins otherwise, read off",
          "the drawing into JLC_ROTATION_BY_PART).  Every predicted part is listed below: in the preview check its pin 1",
          "or polarity mark (JLCPCB's dot) against the board, and write what it shows into jlc_rotation.py.", ""]
    bottom = sorted({r["ref"] for r in rows if r["side"] == "bottom" and r["fpshort"] not in jlc_rotation.ROTATION_NA})
    if bottom:
        L += ["LOOK HARDEST at the bottom side, where BOTTOM_FLIP (read on the Icepi Zero's preview) meets this board for",
              "the first time:", "  " + " ".join(bottom), ""]
    L.append("Not yet seen right in a preview:")
    for code, group in unchecked.items():
        fp = group[0]["fpshort"]
        pred, why = preds.get(code, (None, ""))
        corr, conf, cwhy = jlc_rotation.correction(fp, code)
        L.append("  %-30s %-12s %s" % (", ".join(g["ref"] for g in group)[:30], code, fp))
        L.append("      value %s; %s" % ("/".join(dict.fromkeys(g["value"] for g in group)),
                                         ("correction %d (%s): %s" % (corr, conf, cwhy[:150])) if conf != "none" else
                                         ("predicted correction %d, %s" % (pred, why)) if pred is not None else why))
    if not unchecked:
        L.append("  (none)")
    L += ["", "The method against the readings on file (its prediction must equal the correction somebody saw, on the",
          "footprint this board uses):"]
    seen = set()
    for r in rows:
        corr, conf, why = jlc_rotation.correction(r["fpshort"], r["model"])
        if conf in ("none", "predicted", "derived", "symmetric") or (r["model"], r["fpshort"]) in seen:
            continue
        seen.add((r["model"], r["fpshort"]))
        pred, pwhy = preds.get(r["model"], (None, ""))
        L.append("  %-10s %-40s read %3d, predicted %s: %s" % (r["model"], r["fpshort"][:40], corr,
                                                               "%3d" % pred if pred is not None else "  -",
                                                               "AGREES" if pred == corr else
                                                               ("DISAGREES -- " + pwhy if pred is not None else "no prediction")))
    L += ["", "No orientation to get wrong (two pads, or symmetric): " +
          ", ".join(sorted({r["fpshort"] for r in rows if r["fpshort"] in jlc_rotation.ROTATION_NA})), ""]
    open(os.path.join(outdir, "PLACEMENT_CHECKS.txt"), "w").write("\n".join(L) + "\n")
    standin = collections.OrderedDict()
    for r in rows:
        if not r["lcsc"] and r["model"]:
            standin.setdefault(r["mpn"], []).append(r["ref"])
    if standin:
        L += ["CONSIGNED UNDER NO JLCPCB CODE, computed against a stand-in's drawing (mfg/footprint_check.MODEL_CODE):",
              "JLCPCB's library entry for the consigned reel is theirs to choose, so confirm these in the preview:"]
        for mpn, refs in standin.items():
            L.append("  %-14s %s: as %s (%s)" % (mpn, " ".join(refs), FC.MODEL_CODE[mpn][0], FC.MODEL_CODE[mpn][1]))
        L.append("")
        open(os.path.join(outdir, "PLACEMENT_CHECKS.txt"), "w").write("\n".join(L) + "\n")
    for mpn, refs in standin.items():
        nowhere["%s (consigned, modelled on %s)" % (mpn, FC.MODEL_CODE[mpn][0])] = refs
    return nowhere


def parity_gate():
    """docs/PARITY.md rule 5: tools/parity_check.py is a release gate for both boards, beside DRC, ERC, net_check and
    doc_check.  build/harness.json is written first from this board's netlist (tools/harness.py), so the check
    compares the harness as the schematic now stands."""
    for tool in ("harness.py", "parity_check.py"):
        path = os.path.join(ROOT, "tools", tool)
        r = subprocess.run([sys.executable, path], cwd=ROOT, capture_output=True, text=True)
        if r.returncode:
            raise SystemExit("FAILED: tools/%s (docs/PARITY.md):\n%s%s" % (tool, r.stdout, r.stderr))


def skew_gate():
    """docs/SIMULATION_PLAN.md section 5 (2026-11-26): every differential pair's legs within 2 % of its period or UI in
    delay, at every eps_eff corner, and each path through an RX mux the same (sim/pair_skew.py --gate on the board
    released; its pair list is the board's, PAIRS_BY_BOARD, and a board with none fails).  Its table goes into the
    release as PAIR_SKEW.txt.  Returns the summary line."""
    js = os.path.join(OUT, "PAIR_SKEW.json")
    r = subprocess.run([sys.executable, os.path.join(ROOT, "sim", "pair_skew.py"), "--board", BI.PCB, "--name", BI.NAME,
                        "--out", js, "--gate"], cwd=ROOT, capture_output=True, text=True)
    if r.returncode:
        raise SystemExit("FAILED: sim/pair_skew.py --gate (a pair over its skew limit, or nothing measured):\n%s%s"
                         % (r.stdout[-4000:], r.stderr[-2000:]))
    os.remove(js)
    return [l for l in r.stdout.splitlines() if "pairs and sums measured" in l][-1]


def main():
    parity_gate()
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    gdir = os.path.join(OUT, "gerbers")
    os.makedirs(gdir)
    skew = skew_gate()
    kienv.run_cli(["pcb", "export", "gerbers", "--layers", LAYERS, "--use-drill-file-origin", "-o", gdir + "/", BI.PCB])
    kienv.run_cli(["pcb", "export", "drill", "--format", "excellon", "--excellon-separate-th", "--drill-origin", "plot",
                   "--excellon-units", "mm", "-o", gdir + "/", BI.PCB])
    zpath = os.path.join(OUT, "%s_rev%s_gerbers.zip" % (BI.NAME, BI.REV))
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(os.listdir(gdir)):
            z.write(os.path.join(gdir, f), f)
    parts = netlist_parts()
    # BOM, JLCPCB's columns: Comment, Designator, Footprint, LCSC
    lines = collections.OrderedDict()
    cons, hand = consignments()
    from parts import PARTS as _PARTS
    pending = {q["mpn"] for q in _PARTS.values() if q.get("lcsc_pending") and q.get("mpn")}
    consigned, by_hand = collections.OrderedDict(), collections.OrderedDict()
    for ref, p in sorted(parts.items()):
        if p["dnp"]:
            continue
        if p["mpn"] in cons:                     # consigned: on the BOM under JLCPCB's code where it has one (stock 0)
            c = cons[p["mpn"]]
            p["lcsc"] = c.get("lcsc") or ""
            p["consigned"] = True
            consigned.setdefault(p["mpn"], []).append(ref)
            lines.setdefault((p["lcsc"] or "CONSIGNED " + p["mpn"], p["value"], p["fp"]), []).append(ref)
            continue
        if not p["lcsc"]:
            if p["mpn"] in hand:
                by_hand.setdefault(p["mpn"], []).append(ref)
            elif p["mpn"] in pending:            # assembled by JLCPCB, its LCSC number not yet confirmed (parts' lcsc_pending)
                p["pending"] = True                 # (placed in the CPL too)
                lines.setdefault(("LCSC PENDING " + p["mpn"], p["value"], p["fp"]), []).append(ref)
            continue
        lines.setdefault((p["lcsc"], p["value"], p["fp"]), []).append(ref)
    with open(os.path.join(OUT, "%s_rev%s_consigned.csv" % (BI.NAME, BI.REV)), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["MPN", "Designators", "Qty per board", "Digi-Key", "JLCPCB code (stock 0)", "Unit price seen", "Seen"])
        for mpn, refs in consigned.items():
            c = cons[mpn]
            w.writerow([mpn, ",".join(refs), len(refs), c.get("digikey"), c.get("lcsc") or "", c.get("dk_unit"), c.get("seen")])
    with open(os.path.join(OUT, "%s_rev%s_by_hand.csv" % (BI.NAME, BI.REV)), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["MPN", "Designators", "Qty per board", "Note"])
        for mpn, refs in by_hand.items():
            w.writerow([mpn, ",".join(refs), len(refs), "fitted by hand after assembly, no solder (docs/research/REVB_PARTS.md)"])
    with open(os.path.join(OUT, "%s_rev%s_bom.csv" % (BI.NAME, BI.REV)), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["Comment", "Designator", "Footprint", "LCSC"])
        for (code, value, fp), refs in lines.items():
            w.writerow([value, ",".join(refs), fp, code])
    # CPLs from KiCad's placement file (its angle is the file's stored one, on both sides), corrected for JLCPCB
    bom = os.path.join(OUT, "%s_rev%s_bom.csv" % (BI.NAME, BI.REV))
    conv, conv_fp = jlc_rotation.verify_bottom_convention(BI.PCB)      # stops the release if the rule does not hold
    nbad, fc_text = FC.report(bom, refresh="--refresh" in sys.argv)
    open(os.path.join(OUT, "FOOTPRINT_CHECK.txt"), "w").write("\n".join(fc_text) + "\n")
    holes = [l.strip() for l in fc_text if l.startswith("       HOLE")]
    if holes:
        raise SystemExit("FAILED: a part wants a hole the board does not have:\n  " + "\n  ".join(holes))
    fc_hard = [l.strip() for l in fc_text if re.match(r"       (PADS|LAND|NET|REF) ", l)]
    pos = os.path.join(OUT, "kicad_pos.csv")
    kienv.run_cli(["pcb", "export", "pos", "--format", "csv", "--units", "mm", "--side", "both", "--use-drill-file-origin",
                   "-o", pos, BI.PCB])
    rows = []
    for row in csv.DictReader(open(pos)):
        p = parts.get(row["Ref"])
        if not p or p["dnp"] or not (p["lcsc"] or p.get("consigned") or p.get("pending")):
            continue
        model = p["lcsc"] or FC.MODEL_CODE.get(p["mpn"], (None,))[0]    # the code whose land drawing JLCPCB will use
        rows.append(dict(ref=row["Ref"], value=p["value"], fpshort=p["fp"], lcsc=p["lcsc"] or "", model=model,
                         mpn=p["mpn"], side="top" if row["Side"].lower().startswith("top") else "bottom",
                         x=float(row["PosX"]), y=float(row["PosY"]), rot=float(row["Rot"])))
    os.remove(pos)
    preds = predicted_corrections(rows, FC.FITS)
    unread = sorted({r["model"] for r in rows if r["model"] and preds.get(r["model"], (None, ""))[0] is None
                     and "no fit by pin number" in preds[r["model"]][1]
                     and r["model"] not in jlc_rotation.JLC_ROTATION_BY_PART and not checked(r["fpshort"], r["model"])})
    if unread:
        # ECP5-2ADC-2DAC build 34: a part of three or more pads that numbers its pins unlike KiCad gets no prediction,
        # and went out at KiCad's angle (its SMAs lay along the edge in the preview)
        raise SystemExit("FAILED: no rotation for %s: their pins are numbered unlike ours, so nothing predicts how "
                         "JLCPCB's drawing sits; read it off the land drawing into mfg/jlc_rotation.JLC_ROTATION_BY_PART"
                         % unread)
    unchecked, moved = write_cpls(rows, FC.FITS, preds, OUT)
    upload = os.path.join(OUT, "%s_rev%s_cpl_jlcpcb_upload.csv" % (BI.NAME, BI.REV))
    nwrong, pv_text = preview_check.report(upload, bom)
    open(os.path.join(OUT, "PREVIEW_CHECK.txt"), "w").write("\n".join(pv_text) + "\n")
    nowhere = placement_checks(rows, unchecked, FC.FITS, preds, moved, OUT, conv, conv_fp)
    if nwrong:
        raise SystemExit("FAILED: %d placements of the upload CPL would sit wrong (mfg/release/PREVIEW_CHECK.txt):\n  %s"
                         % (nwrong, "\n  ".join(l for l in pv_text if l.startswith("  WRONG"))))
    n_pred = sum(1 for r in rows if not checked(r["fpshort"], r["model"] or "") and r["model"] not in nowhere)
    label = sys.argv[sys.argv.index("--label") + 1] if "--label" in sys.argv else "DRAFT"
    layers = getattr(BI, "PCB_LAYERS", 4)
    stack = "JLC06161H-7628" if layers == 6 else "JLC04161H-7628"
    notes = ["# %s rev %s release notes (%s)" % (BI.NAME, BI.REV, label), "",
             "**Status: %s.**  Nothing is ordered or uploaded." % label, "",
             "Made by `python3 mfg/make_release.py`.  **Not ready to order** until every item below is done:", "",
             ] + (["- " + drc_state()] if drc_state() else []) + blockers() + [
             ] + (["- footprint_check's problems are resolved (FOOTPRINT_CHECK.txt): " + "; ".join(fc_hard) + ";"]
                  if fc_hard else []) + [
             "- **in JLCPCB's placement preview, confirm the parts with no land drawing of theirs** (no model to "
             "compute against; PLACEMENT_CHECKS.txt): " + ", ".join("%s (%s)" % (k, ", ".join(v)) for k, v in nowhere.items())
             + ";",
             "- **the consigned parts are \"In Warehouse\" at JLCPCB** before the order (%s_rev%s_consigned.csv: Digi-Key part "
             "numbers and quantities a board; JLCPCB charges 2 %%, at least $10, and takes 2-5 weeks);" % (BI.NAME, BI.REV),
             "- the parts fitted by hand after assembly (%s_rev%s_by_hand.csv: the GNSS shield cans, clipped on) are bought;"
             % (BI.NAME, BI.REV),
             "- the filter values are the refit through the as-laid model (sim/as_laid_fit.py, build/as_laid_fit.json; the "
             "as-laid table on the routed board: sim/as_laid_rows.py, build/as_laid_rows.json), not the lumped design's;", "",
             "Pair skew, computed (not a to-do): %s, every one within 2 %% of its period or UI at every eps_eff "
             "corner (sim/pair_skew.py --gate; PAIR_SKEW.txt)." % skew, "",
             "Placement, computed (not a to-do): the upload CPL's rotations and origins come from JLCPCB's own land "
             "drawings (FOOTPRINT_CHECK.txt); %d placements carry a predicted or table correction nobody has read in a "
             "preview yet, and PREVIEW_CHECK.txt places every modelled part as JLCPCB will: %s.  Read the preview "
             "against PLACEMENT_CHECKS.txt all the same (the bottom side's rule was read on another board), and write what "
             "it shows into mfg/jlc_rotation.py." % (n_pred, pv_text[-4].split(";")[0] if len(pv_text) >= 4 else ""), "",
             "Order settings (sim/PARTS_STABILITY.md: in the high band the board's etch and laminate spread rivals all the "
             "parts):", "",
             "- %d layers, 1.6 mm, stack-up %s (gen/board.STACKUP; gen/project.py's rules and sim/rf_lines.py assume it);"
             % (layers, stack),
             "- **impedance control: yes**, 50 ohm coplanar waveguide with ground on F.Cu over In1: 0.29 mm line, 0.25 mm gaps"
             + ("; and 50 ohm stripline on In2, 0.22 mm, 0.2028 mm above In3's ground (sim/rf_lines.IN2_W)" if layers == 6
                else "") + ";",
             "- outer copper 1 oz, inner 0.5 oz; ENIG (flat pads for the 0.5 mm-pitch QFNs and the 0402 RF parts); green mask;",
             "- vias tented; PCBA on both sides (J1, the heaters, the switches' support parts and the monitors are on the bottom)."]
    open(os.path.join(OUT, "RELEASE_NOTES.md"), "w").write("\n".join(notes) + "\n")
    print("release: %s, %d BOM lines; CPL: %d placements moved to JLCPCB's origin, %d predicted, %d part numbers with no "
          "JLCPCB drawing (confirm in preview) -> %s" % (os.path.basename(zpath), len(lines), len(moved), n_pred,
                                                         len(nowhere), os.path.relpath(OUT, ROOT)))


if __name__ == "__main__":
    main()
