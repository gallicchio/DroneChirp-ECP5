#!/usr/bin/env python3
"""The JLCPCB order files from the board: Gerbers and drill (zipped), the BOM and the placement lists (CPL), in
mfg/release/, and what was checked on the way.

    python3 mfg/make_release.py            (python3 mfg/make_release.py --refresh: re-fetch JLCPCB's land drawings)
    python3 mfg/make_release.py --label "rev B release candidate, 2026-11-25, awaiting Jason's review"
                                           (the release notes' status, in their title and first line; default DRAFT)
    python3 mfg/make_release.py --production   (a production build: the MMCX test jacks, field Production = DNP, left off)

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

Since 2026-12-01 (the audit against CLAUDE_PCB.md sections 8 and 10):

- the release RUNS the gates that exist and stops on a failure (GATES below): tools/pcb_check.py (KiCad's DRC with
  schematic parity, run now, not read from an old drc.json), label_check, net_check, pin_audit, doc_check and
  detour_check before anything is written into mfg/release/, and tools/launch_check.py on the Gerbers once they are
  plotted.  A board switches a gate off, with its reason, in gen/board_info.RELEASE_GATES_OFF = {"name": "reason"};
  the release notes then list it as an open item;
- the BOM has one line per LCSC code (bom_lines): designators joined, the comment listing the distinct values;
- mfg/fab_notes.py writes FABRICATION_NOTES.txt (JLCPCB's order form field by field, each value off the default marked
  ">>"), IMPEDANCE_TABLE.txt (also put into the Gerber zip) and excluded_from_assembly.csv; the release notes' "Order
  settings" point at them.
"""
import collections, csv, json, math, os, re, shutil, subprocess, sys, tempfile, zipfile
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
import fab_notes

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
                        lcsc=fields.get("LCSC"), mpn=fields.get("MPN"),
                        # --production: the parts whose field Production is DNP (the MMCX test jacks, gen/sch_util.py
                        # PRODUCTION_DNP) are left off the BOM and the placement list, as the netlist's own DNP parts are
                        dnp="dnp" in props or ("--production" in sys.argv and fields.get("Production") == "DNP"))
        swap(out[ref], ref)
    return out


def bom_swap():
    """gen/parts.BOM_SWAP, optional: {the netlist's MPN: (JLCPCB code, MPN ordered, why)}: what the order takes instead."""
    import parts
    return getattr(parts, "BOM_SWAP", {})


def swap_ref():
    """gen/parts.BOM_SWAP_REF, optional: {reference: (JLCPCB code, MPN, value, why)}: one part ordered at another value."""
    import parts
    return getattr(parts, "BOM_SWAP_REF", {})


def swap(p, ref):
    """The part as ordered: BOM_SWAP's (or, for one reference, BOM_SWAP_REF's) code and MPN in place of the netlist's."""
    r = swap_ref().get(ref)
    if r:
        p["lcsc"], p["mpn"], p["value"], p["swapped"] = r[0], r[1], r[2], ref
        return p
    s = bom_swap().get(p["mpn"])
    if s:
        p["lcsc"], p["mpn"], p["swapped"] = s[0], s[1], p["mpn"]
        return p
    # the netlist carries the ordered part already (tools/fields_in_step.py): still named in the release notes
    p["swapped"] = next((old for old, (code, new, _w) in bom_swap().items() if (code, new) == (p["lcsc"], p["mpn"])), None)
    return p


def blockers(limits=False):
    """mfg/release_blockers.md (forked: each board its own), if the board has one: its "- " lines, each an open item the release notes list under
    "Not ready to order" (e.g. a BOM line whose part number nobody has confirmed; docs/TO_FETCH.md says why).  Added by
    Pod fix agent 6, 2026-11-27, for the pod's R418.
    Since 2026-12-01 a section headed "## Known limits" holds what is true of the board as ordered and is NOT a reason to
    hold the order (first power with the cover off, a heater that falls short at a low supply): blockers(limits=True)
    returns its "- " lines, which the notes list under their own heading.  "- " lines under any other "## " heading
    count as blockers, as before.
    A section headed "## Changes since the freeze" lists what differs from the board as frozen (a part's value or code
    with the copper unchanged): blockers(limits="changes") returns its lines, which the notes list under their own heading."""
    path = os.path.join(HERE, "release_blockers.md")
    if not os.path.exists(path):
        return []
    want = "changes" if limits == "changes" else "limits" if limits else "blockers"
    out, sec = [], "blockers"
    for l in open(path):
        if l.startswith("## "):
            h = l[3:].lower()
            sec = "limits" if h.startswith("known limits") else "changes" if h.startswith("changes since the freeze") \
                else "blockers"
        elif l.startswith("- ") and sec == want:
            out.append(l.rstrip())
    return out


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
        if p.get("mpn") in bom_swap():
            continue                             # ordered from JLCPCB's shelf under another code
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
    mirrored view carries their origin to the same point).  Only past DATUM_OK, and when the
    move leaves the worst land nearer its copper than no move does (footprint_check.check, fit["move"])."""
    fit = fits.get((r["model"], r["side"] == "bottom"))
    if not fit or not fit["move"]:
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


def bom_lines(parts):
    """The BOM's lines, ONE PER LCSC CODE, and who else supplies parts: (lines, consigned, by_hand).
    - lines: {code: dict(refs, values, fps)} in the order of each code's first reference.  A code is JLCPCB's
      (C12345), or "CONSIGNED <MPN>" for a consigned part JLCPCB has no code for, or "LCSC PENDING <MPN>" for a part
      whose code nobody has confirmed (parts' lcsc_pending).
    - Until 2026-12-01 a line was keyed by (code, value, footprint), so connectors that carry their jack's name as
      their value repeated a code (the pod's C496551 on 6 lines, C3174373 and C5137198 on 5, C133065 on 3; the audit
      against CLAUDE_PCB.md section 8: "BOM (one line per LCSC code)").  JLCPCB loads a feeder a line.
    - Marks each part consigned or pending as it goes: the placement list keeps every part that has a line here.
    - consigned: {mpn: refs}, the parts bought elsewhere and sent to JLCPCB; by_hand: {mpn: refs}, fitted afterwards."""
    cons, hand = consignments()
    from parts import PARTS as _PARTS
    pending = {q["mpn"] for q in _PARTS.values() if q.get("lcsc_pending") and q.get("mpn")}
    lines, consigned, by_hand = collections.OrderedDict(), collections.OrderedDict(), collections.OrderedDict()

    def add(code, ref, p):
        l = lines.setdefault(code, dict(refs=[], values=[], fps=[]))
        l["refs"].append(ref)
        for k, v in (("values", p["value"]), ("fps", p["fp"])):
            if v not in l[k]:
                l[k].append(v)
    for ref, p in sorted(parts.items()):
        if p["dnp"]:
            continue
        if p["mpn"] in cons:                     # consigned: on the BOM under JLCPCB's code where it has one (stock 0)
            p["lcsc"] = cons[p["mpn"]].get("lcsc") or ""
            p["consigned"] = True
            consigned.setdefault(p["mpn"], []).append(ref)
            add(p["lcsc"] or "CONSIGNED " + p["mpn"], ref, p)
        elif p["lcsc"]:
            add(p["lcsc"], ref, p)
        elif p["mpn"] in hand:
            by_hand.setdefault(p["mpn"], []).append(ref)
        elif p["mpn"] in pending:                # assembled by JLCPCB, its LCSC number not yet confirmed (parts'
            p["pending"] = True                  # lcsc_pending); placed in the CPL too
            add("LCSC PENDING " + p["mpn"], ref, p)
    return lines, consigned, by_hand


def write_bom(lines, path):
    """JLCPCB's columns: Comment, Designator, Footprint, LCSC.  One line a code: the comment lists the distinct
    values that share it (the six SMAs' jack names), the footprint column the footprints (one, unless a code was put
    on two: mfg/footprint_check.py then says which does not fit)."""
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["Comment", "Designator", "Footprint", "LCSC"])
        for code, l in lines.items():
            w.writerow([" / ".join(l["values"]), ",".join(l["refs"]), " / ".join(l["fps"]), code])


# The gates the release runs itself, in order: (name, when, the command after python3 from the repo's root, what passes).
# (2026-12-01, the audit against CLAUDE_PCB.md section 10, "a gate that exists must be called by the release": until
# then only the harness, the parity check, pair_skew and the footprint and preview checks were; DRC was read from
# whatever drc.json lay in hardware/checks/, and added a line to the notes.)  Each passes on exit status 0 and its last
# line goes into the release notes.  "board": before anything is written into mfg/release/.  "gerbers": on the Gerbers
# just plotted, before they are zipped (<gerbers> is their folder).  "notes": on the order notes just written.  Not here: tools/sch_check.py, which rewrites the
# netlist (run it with tools/sch_gates.sh before a release); tools/parity_check.py and sim/pair_skew.py --gate have
# their own functions above and below.
GATES = [
    ("pcb_check", "board", ["tools/pcb_check.py"],
     "KiCad's DRC at every severity with schematic parity, run now: no violation, unconnected item or parity item, no "
     "copper pad without a net, the board on its sheet"),
    ("label_check", "board", ["tools/label_check.py"], "every RF jack's two silkscreen lines printed, by its own jack"),
    ("net_check", "board", ["tools/net_check.py"], "every signal path walked end to end in the netlist, no one-pin net"),
    ("pin_audit", "board", ["tools/pin_audit.py", "tools/pin_audit_config.py"],
     "every supply pin's rail inside its data-sheet range, pair polarity, rails joined, diodes"),
    ("doc_check", "board", ["tools/doc_check.py"], "every number the documents quote is the build's"),
    ("detour_check", "board", ["tools/detour_check.py"], "no RF net routed far round its shortest tree"),
    ("under_metal", "board", ["tools/under_metal.py"],
     "no copper of another net under a jack's, a can's or a screw's metal, but for what gen/board_info.UNDER_METAL explains"),
    ("plug_check", "board", ["mech/plug_check.py"], "every connector's mated plug clear of the board's own parts"),
    ("launch_check", "gerbers", ["tools/launch_check.py", "<gerbers>"],
     "every RF launch and relieved pad as designed in the plotted copper; about 2.5 minutes"),
    ("paste_check", "gerbers", ["tools/paste_check.py", "<gerbers>"],
     "solder paste is plotted once on every opening of a fitted part and on nothing else"),
    ("order_notes", "notes", ["tools/check_order_notes.py", "<release>/FABRICATION_NOTES.txt"],
     "FABRICATION_NOTES.txt follows JLCPCB's order form line by line, and each remark fits its box"),
    ("stock_check", "notes", ["mfg/stock_check.py", "--release", "<release>", "--out", "<release>/PARTS_STOCK.md"],
     "every BOM line is on JLCPCB's shelf now, asked within the hour, or is consigned, or has a plan"),
]
GATE_NAMES = [x[0] for x in GATES] + ["bom_cpl", "gate_proofs"]   # bom_cpl: the BOM's designators are the placement
# list's (main); gate_proofs: every gate the release runs has a planted-fault proof on record (proof_check)


def gates_off():
    """gen/board_info.RELEASE_GATES_OFF, optional: {"gate name": "why this board's release runs without it"}.  A name
    that is no gate stops the release: a typing slip must not leave a gate off, or on, unnoticed."""
    off = dict(getattr(BI, "RELEASE_GATES_OFF", {}) or {})
    bad = sorted(set(off) - set(GATE_NAMES))
    if bad or any(not str(v).strip() for v in off.values()):
        raise SystemExit("FAILED: gen/board_info.RELEASE_GATES_OFF: %s; the gates are %s, each with its reason"
                         % ("no such gate: " + ", ".join(bad) if bad else "a gate is switched off without a reason",
                            ", ".join(GATE_NAMES)))
    return off


def gate_command(name, gerbers=None, board=None, scratch=None):
    """The gate's command, as the release runs it.  board and scratch are for trying the gates on a COPY of the board
    (a test, never the release): the gates that open the board then take that file and write beside it or into
    scratch, not into hardware/checks/."""
    cmd = [a.replace("<gerbers>", gerbers or os.path.join(OUT, "gerbers")).replace("<release>", OUT)
           for a in next(g[2] for g in GATES if g[0] == name)]
    if name == "paste_check" and "--production" in sys.argv:
        cmd.append("--production")
    if board:
        cmd += {"pcb_check": ["--board", board], "detour_check": [board],
                "label_check": ["--board", board, "--json", os.path.join(scratch or os.path.dirname(board), "labels.json")]
                }.get(name, [])
    return cmd


def run_gate(name, cmd):
    """Run one gate from the repo's root: (exit status, its last line, everything it printed)."""
    r = subprocess.run([sys.executable] + cmd, cwd=ROOT, capture_output=True, text=True)
    text = r.stdout + r.stderr
    last = next((l.strip() for l in reversed(text.splitlines()) if l.strip()), "(it printed nothing)")
    return r.returncode, last, text


def release_gates(when, gerbers=None, board=None, scratch=None, stop=True, say=print):
    """Run every gate of that stage ("board" or "gerbers") that the board has not switched off: [(name, state, text)],
    state "pass" (text: the gate's last line), "FAIL" (stop=False only), "off" (text: the board's reason) or "absent"
    (this repository has no such tool or config).  Every gate of the stage runs, so one release attempt shows every
    failure; then any failure stops the release."""
    off, log, failed = gates_off(), [], []
    for name, stage, cmd, _what in GATES:
        if stage != when:
            continue
        if name in off:
            log.append((name, "off", off[name]))
            continue
        gone = [a for a in cmd if a.endswith(".py") and not os.path.exists(os.path.join(ROOT, a))]
        if gone:
            log.append((name, "absent", "%s is not in this repository" % ", ".join(gone)))
            continue
        rc, last, text = run_gate(name, gate_command(name, gerbers, board, scratch))
        log.append((name, "pass" if rc == 0 else "FAIL", last))
        say("gate %-13s %s  %s" % (name, "pass" if rc == 0 else "FAIL (exit %d)" % rc, last[:150]))
        if rc:
            failed.append("tools/%s.py, exit %d:\n%s" % (name, rc, text[-3000:]))
    if failed and stop:
        raise SystemExit("FAILED: %d release gate%s (gen/board_info.RELEASE_GATES_OFF = {\"name\": \"reason\"} switches "
                         "one off for a board that cannot pass it yet, and the release notes then say so):\n\n%s"
                         % (len(failed), "" if len(failed) == 1 else "s", "\n\n".join(failed)))
    return log


def proof_check():
    """(2026-12-01; ~/OpticsPCBs/CLAUDE_PCB.md: "Plant a bug or two to prove the test can fail") every gate this release
    will run has a planted-fault proof on record: mfg/gate_proofs.py ran it on a scratch copy of the repository, once
    unbroken (it passed) and once with a fault of its kind planted (it failed, naming the fault), with the gate's checker
    as it is now (its md5).  A gate with no such proof stops the release before anything is written: run
    `python3 mfg/gate_proofs.py GATE`.  Returns the proofs' one-line summaries for the notes."""
    off = gates_off()
    names = [n for n, _st, cmd, _w in GATES if n not in off and
             not [a for a in cmd if a.endswith(".py") and not os.path.exists(os.path.join(ROOT, a))]] + ["pair_skew"]   # skew_gate
    if "gate_proofs" in off:
        return ["the planted-fault proofs were not checked (gen/board_info.RELEASE_GATES_OFF: %s)" % off["gate_proofs"]]
    try:
        import gate_proofs
    except ImportError:
        raise SystemExit("FAILED: mfg/gate_proofs.py is not in this repository, so no gate's planted-fault proof can be "
                         "checked (gen/board_info.RELEASE_GATES_OFF = {\"gate_proofs\": \"reason\"} releases without)")
    missing, lines = gate_proofs.check(names)
    if missing:
        raise SystemExit("FAILED: %d release gate%s with no valid planted-fault proof (none on record, or the checker "
                         "changed since): %s.  Run `python3 mfg/gate_proofs.py %s`" % (
                             len(missing), "" if len(missing) == 1 else "s", ", ".join(missing), " ".join(missing)))
    return lines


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


def plot(gdir, pcb=None):
    """The Gerbers and the drill files, as the release sends them.  The two paste layers come from a copy of the board
    without the openings of the parts nobody fits (2026-12-24: KiCad 10 plots a do-not-fit part's paste; tools/
    paste_check.py reads the result)."""
    import paste_check
    pcb = pcb or BI.PCB
    kienv.run_cli(["pcb", "export", "gerbers", "--layers", LAYERS, "--use-drill-file-origin", "-o", gdir + "/", pcb])
    kienv.run_cli(["pcb", "export", "drill", "--format", "excellon", "--excellon-separate-th", "--drill-origin", "plot",
                   "--excellon-units", "mm", "-o", gdir + "/", pcb])
    text, gone = paste_check.without_paste(open(pcb, encoding="utf-8").read(), paste_check.fitted("--production" in sys.argv))
    if gone:
        tmp = tempfile.mkdtemp(prefix="paste_")
        try:
            bare = os.path.join(tmp, os.path.basename(pcb))
            open(bare, "w", encoding="utf-8").write(text)
            os.makedirs(os.path.join(tmp, "out"))
            kienv.run_cli(["pcb", "export", "gerbers", "--layers", "F.Paste,B.Paste", "--use-drill-file-origin", "-o",
                           os.path.join(tmp, "out") + "/", bare])
            for f in sorted(os.listdir(os.path.join(tmp, "out"))):
                if "_Paste." in f:
                    shutil.copyfile(os.path.join(tmp, "out", f), os.path.join(gdir, f))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    print("plotted: the paste of %d openings on %d parts not fitted left off (%s)" % (sum(gone.values()), len(gone), " ".join(gone)))


def write_parts(outdir):
    """The BOM as uploaded, the consigned list and the by-hand list into outdir (mfg/gate_proofs.py writes them the same
    way into its copy).  -> (parts, lines, consigned, by_hand, the BOM's path)"""
    parts = netlist_parts()
    # the BOM, one line per LCSC code (bom_lines); JLCPCB's columns: Comment, Designator, Footprint, LCSC
    cons, _hand = consignments()
    lines, consigned, by_hand = bom_lines(parts)
    with open(os.path.join(outdir, "%s_rev%s_consigned.csv" % (BI.NAME, BI.REV)), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["MPN", "Designators", "Qty per board", "Digi-Key", "JLCPCB code", "Unit price seen", "Seen"])
        for mpn, refs in consigned.items():
            c = cons[mpn]
            w.writerow([mpn, ",".join(refs), len(refs), c.get("digikey"), c.get("lcsc") or "", c.get("dk_unit"), c.get("seen")])
    with open(os.path.join(outdir, "%s_rev%s_by_hand.csv" % (BI.NAME, BI.REV)), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["MPN", "Designators", "Qty per board", "Note"])
        for mpn, refs in by_hand.items():
            w.writerow([mpn, ",".join(refs), len(refs), "fitted by hand after assembly, no solder (docs/research/REVB_PARTS.md)"])
    bom = os.path.join(outdir, "%s_rev%s_bom.csv" % (BI.NAME, BI.REV))
    write_bom(lines, bom)
    return parts, lines, consigned, by_hand, bom


def private_paths(folder):
    """The repository is public: stop if a text file of the release names a folder of this computer (2026-12-24: a gate's
    last line had carried one into RELEASE_NOTES.md)."""
    bad, seen = [], 0
    for d, _dirs, files in os.walk(folder):
        for f in files:
            if f.endswith((".md", ".txt", ".csv", ".gbrjob", ".drl")):
                seen += 1
                bad += ["%s: %s" % (f, m) for m in re.findall(r"/(?:home|tmp|Users|root)/\S*", open(os.path.join(d, f), encoding="utf-8", errors="replace").read())]
    if bad or not seen:
        raise SystemExit("FAILED: private_paths: " + ("; ".join(bad) if bad else "no text file in %s" % folder))


def main():
    parity_gate()
    proofs = proof_check()                     # every gate below has been shown to fail on a planted fault
    gate_log = release_gates("board")          # before anything in mfg/release/ is touched: a failure leaves it as it was
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    gdir = os.path.join(OUT, "gerbers")
    os.makedirs(gdir)
    skew = skew_gate()
    plot(gdir)
    gate_log += release_gates("gerbers", gerbers=gdir)   # before the zip: a release that fails here has nothing to upload
    zpath = os.path.join(OUT, "%s_rev%s_gerbers.zip" % (BI.NAME, BI.REV))
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(os.listdir(gdir)):
            z.write(os.path.join(gdir, f), f)
    parts, lines, consigned, by_hand, bom = write_parts(OUT)
    # CPLs from KiCad's placement file (its angle is the file's stored one, on both sides), corrected for JLCPCB
    conv, conv_fp = jlc_rotation.verify_bottom_convention(BI.PCB)      # stops the release if the rule does not hold
    nbad, fc_text = FC.report(bom, refresh="--refresh" in sys.argv)
    open(os.path.join(OUT, "FOOTPRINT_CHECK.txt"), "w").write("\n".join(fc_text) + "\n")
    holes = [l.strip() for l in fc_text if l.startswith("       HOLE")]
    if holes:
        raise SystemExit("FAILED: a part wants a hole the board does not have:\n  " + "\n  ".join(holes))
    fc_hard = [l.strip() for l in fc_text if re.match(r"       (PADS|LAND|NET|REF) ", l)]
    off = [l for l in fc_hard if l.startswith("LAND")]
    if off:                                                # (2026-12-24: such a line was a remark, and a release went out with it)
        raise SystemExit("FAILED: a part's pads miss its land, and no line in footprint_check.LAND_BY_DESIGN says why:\n  "
                         + "\n  ".join(off))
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
    # (2026-12-01; CLAUDE_PCB.md section 10 gate 17) every part on the BOM is placed and every placement is on the BOM:
    # true by construction while both come from one netlist filter, checked because JLCPCB charges for one and fits the other
    odd = sorted({r for l in lines.values() for r in l["refs"]} ^ {r["ref"] for r in rows})
    if odd and "bom_cpl" in gates_off():
        gate_log.append(("bom_cpl", "off", gates_off()["bom_cpl"]))
    elif odd:
        raise SystemExit("FAILED: on the BOM or on the placement list, but not on both (a footprint kept out of position "
                         "files, or a part with no footprint on the board): %s" % ", ".join(odd))
    else:
        gate_log.append(("bom_cpl", "pass", "%d designators on the BOM, the same %d on the placement list" % (len(rows), len(rows))))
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
    # the order form, the impedance table (into the zip) and the parts left off, from the board and the files just
    # written (mfg/fab_notes.py); what it leaves to a person joins the open items below
    fab = fab_notes.write(OUT, label=label)
    gate_log += release_gates("notes")
    # (2026-12-01, the coordinator) what the order costs at 1, 2, 5 and 20 boards: COST_ESTIMATE.md, from the same parts
    # prices as build/COST_ESTIMATE.md (tools/jlc_api.py's cache, refreshed when older than a day)
    import cost_estimate
    cost_estimate.write(out=os.path.join(OUT, "COST_ESTIMATE.md"), say=lambda t: None)
    _ct = open(os.path.join(OUT, "COST_ESTIMATE.md")).read().split("## By order size")[-1].split("\n")
    cost_cols = [l for l in _ct if l.startswith(("| | ", "|---", "| bare boards ordered", "| **total**", "| per assembled"))] + \
        [""] + [l for l in _ct if l.startswith("- short at JLCPCB")]
    gates_open = ["- **the release gate `%s` was not run** (%s): %s;" % (
        n, "switched off in gen/board_info.RELEASE_GATES_OFF" if st == "off" else "absent", t) for n, st, t in gate_log if st != "pass"]
    notes = ["# %s rev %s release notes (%s)" % (BI.NAME, BI.REV, label), "",
             "**Status: %s.**  Nothing is ordered or uploaded." % label, "",
             "Made by `python3 mfg/make_release.py`.  **Not ready to order** until every item below is done:", "",
             ] + (["- " + drc_state()] if drc_state() else []) + blockers() + gates_open + [
             ] + (["- footprint_check's problems are resolved (FOOTPRINT_CHECK.txt): " + "; ".join(fc_hard) + ";"]
                  if fc_hard else []) + [
             "- **in JLCPCB's placement preview, confirm the parts with no land drawing of theirs** (no model to "
             "compute against; PLACEMENT_CHECKS.txt): " + ", ".join("%s (%s)" % (k, ", ".join(v)) for k, v in nowhere.items())
             + ";",
             ] + (["- **the consigned parts are \"In Warehouse\" at JLCPCB** before the order (%s_rev%s_consigned.csv: Digi-Key part "
             "numbers and quantities a board; JLCPCB charges 2 %%, at least $10, and takes 2-5 weeks): %s;" % (
                 BI.NAME, BI.REV, ", ".join(consigned))] if consigned else []) + [
             "- the parts fitted by hand after assembly (%s_rev%s_by_hand.csv: the GNSS shield cans, clipped on) are bought;"
             % (BI.NAME, BI.REV),
             "",
             "Filter values, computed (not a to-do): the LC rows' values are the refit through the as-laid model "
             "(sim/as_laid_fit.py, build/as_laid_fit.json, with any later single change it records; the as-laid table on the "
             "routed board: sim/as_laid_rows.py, build/as_laid_rows.json), not the lumped design's.", "",
             "Pair skew, computed (not a to-do): %s, every one within 2 %% of its period or UI at every eps_eff "
             "corner (sim/pair_skew.py --gate; PAIR_SKEW.txt)." % skew, "",
             "Placement, computed (not a to-do): the upload CPL's rotations and origins come from JLCPCB's own land "
             "drawings (FOOTPRINT_CHECK.txt); %d placements carry a predicted or table correction nobody has read in a "
             "preview yet, and PREVIEW_CHECK.txt places every modelled part as JLCPCB will: %s.  Read the preview "
             "against PLACEMENT_CHECKS.txt all the same (the bottom side's rule was read on another board), and write what "
             "it shows into mfg/jlc_rotation.py." % (n_pred, pv_text[-4].split(";")[0] if len(pv_text) >= 4 else ""), "",
             "Gates, run by this release (not a to-do; each one's own last line): " + "; ".join(
                 "`%s` %s" % (n, t) for n, st, t in gate_log if st == "pass") + ".", "",
             "Order settings: **FABRICATION_NOTES.txt** is JLCPCB's order form, field by field in the form's order, each "
             "value computed from the board and this folder or taken from gen/board_info.ORDER; %d fields differ from "
             "JLCPCB's defaults, each marked `>>` with the default to avoid (via covering: %s; smallest-via option: %s). "
             " IMPEDANCE_TABLE.txt (%d controlled rows) is in the Gerber zip; excluded_from_assembly.csv lists the %d parts "
             "left off the BOM and the placement list.%s" % (
                 fab["changes"], fab["covering"], fab["minvia"], fab["impedance_rows"], fab["excluded"],
                 "  For a person to decide or check before ordering (FABRICATION_NOTES.txt's last section):" if fab["owner"]
                 else ""), ""] + ["- " + t + ";" for t in fab["owner"]] + ([
             "", "Accepted for this release, stated in FABRICATION_NOTES.txt with the reason (not open): " + "; ".join(
                 t.split(":")[0] for t, _w in fab.get("accepted", [])) + "."] if fab.get("accepted") else []) + ([
             "", "Panel: PANEL_REQUEST.txt (also in the Gerber zip) and its drawing PANEL_REQUEST.png ask JLCPCB for its "
             "process rails on the %s edges only, with routed gaps of %s, because parts overhang the outline; the Assembly "
             "remark field carries it (FABRICATION_NOTES.txt)." % (" and ".join(fab["panel"]["rails"]), ", ".join(
                 "%s mm on the %s edge" % (fab_notes.g(v), k) for k, v in fab["panel"]["gap"].items()))] if fab.get("panel") else []) + [
             "", "Stock: PARTS_STOCK.md (mfg/stock_check.py asks JLCPCB again for every code when the release is made)."] + ([
             "", "**Ordered in place of the part first chosen** (gen/parts.BOM_SWAP; the same pads, so no copper and no drawing "
             "changes; tools/fields_in_step.py writes them into the schematic):", ""] + ["- %s: %s %s for %s: %s;" % (", ".join(r for r in sorted(parts) if parts[r].get("swapped") == old
                                                                        and not parts[r]["dnp"]), code, new, old, why)
                                 for old, (code, new, why) in bom_swap().items()] + [
                                 "- %s: %s %s, %s: %s;" % (r, code, mpn, v, why)
                                 for r, (code, mpn, v, why) in swap_ref().items()] if bom_swap() or swap_ref() else []) + [
             "", "Cost: COST_ESTIMATE.md (tools/jlc_api.py's prices; the bare boards a model with a range), by the number "
             "of assembled boards wanted:", ""] + cost_cols + ([
             "", "## Known limits of this release (not order blockers; mfg/release_blockers.md)", ""] + blockers(limits=True)
             if blockers(limits=True) else []) + ([
             "", "## Changes since the freeze (mfg/release_blockers.md)", ""] + blockers(limits="changes")
             if blockers(limits="changes") else []) + [
             "", "Planted-fault proofs, on record (mfg/gate_proofs.py; hardware/checks/gate_proofs.txt): each gate above "
             "failed on a scratch copy with a fault of its kind planted, and passed unbroken:", ""] + ["- " + t for t in proofs]
    open(os.path.join(OUT, "RELEASE_NOTES.md"), "w").write("\n".join(notes) + "\n")
    private_paths(OUT)
    print("release: %s, %d BOM lines; CPL: %d placements moved to JLCPCB's origin, %d predicted, %d part numbers with no "
          "JLCPCB drawing (confirm in preview) -> %s" % (os.path.basename(zpath), len(lines), len(moved), n_pred,
                                                         len(nowhere), os.path.relpath(OUT, ROOT)))


if __name__ == "__main__":
    main()
