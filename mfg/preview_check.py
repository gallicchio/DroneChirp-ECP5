#!/usr/bin/env python3
"""What JLCPCB's placement preview will show, computed: every placed part's EasyEDA land drawing (the one JLCPCB
places) put where the upload CPL says, at the angle it says, and compared with the board.  For each part: how far
each of their pads lands from the nearest of ours (a wrong position or a quarter turn shows here), whether their pin 1
lands on our pad 1 (a symmetric pad pattern turned half round shows only here), whether their marked pin of a diode
or LED lands on ours, and whether their silkscreen outline -- the body -- lies on the same side of the part as our
courtyard.

    python3 mfg/preview_check.py                  # the release's upload CPL; prints the parts that would look wrong
    python3 mfg/preview_check.py OTHER_CPL.csv    # the same for another CPL (KiCad's native one, to see it fail)

Ported to DroneChirp-TXR on 2026-11-25 from the ECP5-2ADC-2DAC board's mfg/preview_check.py (written for its build
34, when JLCPCB's preview showed the SMAs and Pmod sockets turned and no check had caught it, because every check
compared footprints, not placements).  Here it reads the board file itself (mfg/footprint_check.read_board), not a
placement plan, and it checks the BOTTOM side too: JLCPCB views the back mirrored left to right, which is what
jlc_rotation.BOTTOM_FLIP's 180 - angle is (with KiCad's top-to-bottom stored pads), so their pad p at CPL angle r lies
at the CPL point plus the x-mirror of p turned by r.  That rule was read in the Icepi Zero's preview, not this board's:
the bottom side's results are the model's, and the preview is still the authority.
"""
import csv, math, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "gen"))
import footprint_check as FC
import jlc_rotation
import board_info as BI

PAD_TOL = 0.35          # mm: a pad landing further than this from all of ours is wrong
BODY_MIN = 1.0          # mm: their outline's centre must be this far from the origin to say which way the body faces

# Our marked pin by footprint (KiCad's convention: a diode's or LED's cathode is pad 1).  JLCPCB's marked pin comes
# from their own symbol's pin names (K, A), so a library that numbers the cathode 2 is caught by where the pad lands,
# not by its number.
OURS_MARKED = {"LED_0603_1608Metric": ("K", "1"), "D_SOD-123": ("K", "1"), "D_SOD-323": ("K", "1")}
VIEWER_READ = {"C2843878": ("1", 0.0)}      # ECP5-2ADC-2DAC's 2835 LED: its "-" read in the viewer


def their_pin(code, name):
    """The pad number JLCPCB's symbol gives the pin called `name` (K, A), or None if the symbol names none."""
    if code in VIEWER_READ:
        return VIEWER_READ[code][0]
    res, ts = FC.svgs(code)
    for r in res:
        b = r.get("svg")
        if not isinstance(b, str):      # svg: false, a symbol with no drawing (C458219, 2026-12-18)
            continue
        if 'c_partid="part_pin"' not in b:
            continue
        texts = re.findall(r"<text[^>]*>([^<]{1,8})</text>", b)
        for a, n in zip(texts[0::2], texts[1::2]):          # name, number, name, number ...
            if a.strip().upper() in ({name.upper()} | ({"C", "-", "CATHODE"} if name == "K" else set())) and n.strip().isdigit():
                return n.strip()
    return None


def turn(x, y, deg):
    """A counter-clockwise turn as seen on the board (y down)."""
    a = math.radians(deg)
    return x * math.cos(a) + y * math.sin(a), -x * math.sin(a) + y * math.cos(a)


def their_point(p, r, bottom):
    """Where JLCPCB puts a point of their drawing, from the CPL point, in the board's top view (y down)."""
    x, y = turn(p[0], p[1], r)
    return (-x, y) if bottom else (x, y)


def bom_codes(bom):
    """Designator -> the code whose land pattern JLCPCB will use (a consigned part's stand-in, mfg/footprint_check)."""
    out = {}
    for row in csv.DictReader(open(bom, encoding="utf-8")):
        code = (row.get("LCSC") or "").strip()
        if not re.fullmatch(r"C\d+", code):
            mpn = code.split()[-1] if code else ""
            code = FC.MODEL_CODE.get(mpn, (None,))[0]
        for ref in row["Designator"].split(","):
            if ref.strip():
                out[ref.strip()] = code
    return out


def check(cpl_path, bom_path, pcb_path=None, out=print):
    """(wrong lines, counts): every CPL placement against the board."""
    fps, drills = FC.read_board(pcb_path or FC.PCB)
    by_ref = {f["ref"]: f for f in fps}
    t = open(pcb_path or FC.PCB, encoding="utf-8").read()
    m = re.search(r"\(aux_axis_origin ([-\d.]+) ([-\d.]+)\)", t)
    ox, oy = (float(m.group(1)), float(m.group(2))) if m else (0.0, 0.0)
    codes = bom_codes(bom_path)
    bad, counts = [], dict(ok=0, top=0, bottom=0, skipped=0, pin1=0, polar=0, body=0)
    polar_unread = []
    lp_cache, silk_cache = {}, {}
    for row in csv.DictReader(open(cpl_path)):
        ref = row["Designator"]
        f = by_ref.get(ref)
        code = codes.get(ref)
        if f is None or not code:
            counts["skipped"] += 1
            continue
        if code not in lp_cache:
            lp_cache[code] = FC.land_pattern(code)[0]
            silk_cache[code] = FC.body_centre(code)
        lp = lp_cache[code]
        if not lp or not lp["pads"]:
            counts["skipped"] += 1
            continue
        bottom = row["Layer"].lower().startswith("b")
        if code in jlc_rotation.VIEWER_HALF_TURN:                       # as the viewer draws it: a half turn about the body
            bx, by = FC.body_centre(code)
            lp = dict(lp, pads=[dict(p, x=2 * bx - p["x"], y=2 * by - p["y"]) for p in lp["pads"]])
        cx, cy = float(row["Mid X"].rstrip("m")) + ox, oy - float(row["Mid Y"].rstrip("m"))
        r = float(row["Rotation"])
        ours = [dict(num=p["number"], xy=FC.to_board(p["x"], p["y"], f["at"], f["layer"])) for p in f["pads"]
                if p["type"] != "np_thru_hole"]
        if not ours:
            counts["skipped"] += 1
            continue
        counts["bottom" if bottom else "top"] += 1

        def land(p):
            dx, dy = their_point((p["x"], p["y"]), r, bottom)
            return cx + dx, cy + dy

        ournums = {str(q["num"]) for q in ours}
        theirs = [p for p in lp["pads"] if p["layer"] in (1, 2, 11)
                  and not (code in FC.PADS_BY_DESIGN and str(p.get("number")) not in ournums)]   # a pad we left off
        worst = max((min(math.hypot(land(p)[0] - q["xy"][0], land(p)[1] - q["xy"][1]) for q in ours) for p in theirs),
                    default=0.0)

        def near(xy, num):
            """How far a point lands from the nearest of our pads with that number (a land may be in pieces)."""
            return min((math.hypot(xy[0] - q["xy"][0], xy[1] - q["xy"][1]) for q in ours if str(q["num"]) == num),
                       default=None)
        msg = []
        fit = FC.FITS.get((code, bottom)) or FC.FITS.get((code, not bottom)) or {}
        numbers_differ = fit.get("how") == "by position" or code in jlc_rotation.JLC_ROTATION_BY_PART and \
            "number" in jlc_rotation.JLC_ROTATION_BY_PART[code][2] and "differ" in jlc_rotation.JLC_ROTATION_BY_PART[code][2]
        if f["short"] in OURS_MARKED:                                    # polarity: their marked pad on ours
            name, our_num = OURS_MARKED[f["short"]]
            tn = their_pin(code, name)
            tp = [p for p in lp["pads"] if str(p.get("number")) == tn] if tn else []
            d = near(land(tp[0]), our_num) if tp else None
            if d is None:
                polar_unread.append(ref)
            else:
                if d > PAD_TOL:
                    msg.append("their %s (pad %s) lands %.2f mm from our %s (pad %s): %s"
                               % (name, tn, d, name, our_num, "REVERSED" if d > 1.0 else "shifted"))
                else:
                    counts["polar"] += 1
        if not numbers_differ and len(lp["pads"]) >= 3:                 # pin 1: their purple dot on our pad 1
            t1 = [p for p in lp["pads"] if str(p.get("number")) == "1"]
            d1 = near(land(t1[0]), "1") if t1 else None
            if d1 is not None:
                lx, ly = land(t1[0])
                if d1 > PAD_TOL:
                    on = min(ours, key=lambda q: math.hypot(lx - q["xy"][0], ly - q["xy"][1]))["num"]
                    msg.append("their pin 1 lands on our pad %s, not pad 1" % on)
                else:
                    counts["pin1"] += 1
        if worst > PAD_TOL:
            msg.append("a pad lands %.2f mm from ours" % worst)
        sc = silk_cache[code]
        if sc and math.hypot(*sc) > BODY_MIN and f["crtyd"]:
            jx, jy = their_point(sc, r, bottom)                         # their body's side, from the CPL point
            pts = [FC.to_board(x, y, f["at"], f["layer"]) for x, y in f["crtyd"]]
            kx = (min(p[0] for p in pts) + max(p[0] for p in pts)) / 2 - cx
            ky = (min(p[1] for p in pts) + max(p[1] for p in pts)) / 2 - cy
            if math.hypot(kx, ky) > BODY_MIN:
                cosang = (jx * kx + jy * ky) / (math.hypot(jx, jy) * math.hypot(kx, ky))
                if cosang < 0.7:
                    msg.append("their body faces %.0f deg away from our courtyard"
                               % math.degrees(math.acos(max(-1, min(1, cosang)))))
                else:
                    counts["body"] += 1
        if msg:
            bad.append("%-7s %-10s %-6s %-40s rot %-6s %s" % (ref, code, "bottom" if bottom else "top", f["short"][:40],
                                                             row["Rotation"], "; ".join(msg)))
        else:
            counts["ok"] += 1
    counts["polar_unread"] = polar_unread
    return bad, counts


def report(cpl_path, bom_path, pcb_path=None):
    bad, c = check(cpl_path, bom_path, pcb_path)
    L = ["  WRONG  " + b for b in bad]
    L.append("%d placements land on their pads with their bodies the right way (%d top, %d bottom checked); %d look "
             "wrong; %d not checked (no land drawing, or no code)" % (c["ok"], c["top"], c["bottom"], len(bad), c["skipped"]))
    L.append("pin 1: %d parts of three or more pads with JLCPCB's pin 1 on ours; body: %d parts whose drawing's outline "
             "faces our courtyard's way" % (c["pin1"], c["body"]))
    L.append("polarity: %d diodes and LEDs with JLCPCB's marked pin on ours%s" % (c["polar"], "" if not c["polar_unread"] else
             "; %d whose JLCPCB symbol names no pin: %s" % (len(c["polar_unread"]), " ".join(c["polar_unread"]))))
    L.append("(the bottom side by jlc_rotation.BOTTOM_FLIP's model of JLCPCB's mirrored view: the preview is the authority)")
    return len(bad), L


def main():
    rel = os.path.join(ROOT, "mfg", "release")
    cpl = sys.argv[1] if len(sys.argv) > 1 else os.path.join(rel, "%s_rev%s_cpl_jlcpcb_upload.csv" % (BI.NAME, BI.REV))
    bom = os.path.join(rel, "%s_rev%s_bom.csv" % (BI.NAME, BI.REV))
    FC.report(bom)                            # fills FC.FITS (which parts number their pins unlike ours)
    n, L = report(cpl, bom)
    print("\n".join(L))
    return 1 if n else 0


if __name__ == "__main__":
    sys.exit(main())
