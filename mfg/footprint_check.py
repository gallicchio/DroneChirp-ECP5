#!/usr/bin/env python3
"""Does the part you ORDERED fit the footprint that is ON THE BOARD?

    python3 mfg/footprint_check.py [BOM.csv] [--refresh] [--verbose]

(Ported to DroneChirp-TXR on 2026-11-25 from the ECP5-2ADC-2DAC board's mfg/footprint_check.py, which came from
GPiBridge and CostasLink-PYNQ-Z2; the method and its lessons below are theirs.  What changed here: the board and BOM
paths; BOM lines with no LCSC code (a consigned part JLCPCB lists under no code) are checked against MODEL_CODE's
stand-in, or listed for the preview; a code with no published land pattern is a soft "nofp", for the preview, not a
stop; read_board also keeps each footprint's courtyard for mfg/preview_check.py.)

Nothing else in this directory asks that question.  parts.py picks an LCSC
code by value and footprint NAME; jlc_api.py checks that the code is in stock;
jlc_rotation.py checks which way round it goes; pin1.py checks whether the
silkscreen says which way round it goes.  Every one of those is happy with a
part whose body does not physically fit the copper, because none of them ever
looks at the part's own land pattern.

Rev A found that out the expensive way.  SW1/SW2 are drawn for a
TS-1088-AR02016, a two-tab SMD tactile switch.  parts.py substituted a
TS-1088C-02026 -- same family, same 4 x 3 mm envelope, same two tabs -- and
left a note saying "check the footprint before ordering".  Nobody did, because
"check" was a sentence in a comment and not a thing that runs.  The C variant
carries two 0.9 mm locating posts on its underside that want two holes in the
board, the board has no holes there, the posts hold the part up off the
copper, and JLCPCB stopped the line and emailed to ask what to do about it.

The ECP5-2ADC-2DAC board (this copy) found out the cheap way.  Its first run
over build 24's BOM said the 2.2 pF 0402 capacitors' code, C1512, draws a 1206
with its pad centres a millimetre off ours: C1512 is a 180 kOhm resistor.  One
wrong code made the whole table suspect, and reading every code's JLCPCB
description back against its value (make_fab.code_value_check, now a release
gate) found seven more resistors that were other resistors -- the DAC's loads,
the PHY's bias, the negative rail's divider, the USB series pair.

THE TEST.  For every (LCSC code, board footprint) pair actually in the BOM,
fetch the land pattern JLCPCB will use -- the same one their reviewer was
looking at -- and ask three things of it:

    HOLE   does the part want a hole where the board has no drill?
    PADS   does it have pads the board has no copper for, or vice versa?
    LAND   does every pad of the part land on the copper meant for it?

A hole is a hard failure: it is mechanical, it cannot be fixed with paste, and
it is the one that bit us.  The other two are reported with the number so you
can decide; 0.04 mm of pad-centre drift is a different animal from 0.30 mm.

THE FOOTPRINT COMES FROM EASYEDA, not from the parts API that jlc_api.py
talks to.  That API returns stock and price and says nothing about geometry.
The land pattern lives at

    GET https://easyeda.com/api/products/<LCSC code>/svgs

which is what the "footprint" tab on the part page draws, which is what
JLCPCB's library holds, which is what their reviewer compared against the
drill file.  It is rendered as SVG in 10-mil units, and the two things worth
reading out of it are `c_partid="part_pad"` (a pad, with its centre, size and
whether it is plated) and `c_partid="part_hole"` (an unplated hole -- a
locating post, not a connection).

It has its own cache file, and the network call is here rather than in
jlc_api.py because jlc_api.py is maintained in GPSDO-PYNQ-Z2 and copied here;
adding an endpoint to the copy would fork it from the original.

NO pcbnew.  The other scripts here need KiCad's Python; this one deliberately
does not, because the moment you want it is the moment an email arrives from
the fab and you are not necessarily sitting at the machine with the AppImage
extracted.  The .kicad_pcb is an s-expression and the parts we need out of it
-- footprint placements, pad geometry, drills -- are read directly.
"""
import collections
import csv
import datetime
import json
import math
import os
import re
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "gen"))
import board_info as BI                       # noqa: E402  (paths only: it imports nothing but os)
PCB = BI.PCB

# A pad count that differs from JLCPCB's drawing ON PURPOSE: reported, softly, with the reason (DroneChirp-TXR).
PADS_BY_DESIGN = {"C699536": "TMP117 on TMP117_WSON-6_2x2mm_P0.65mm_NoEP: their drawing's exposed pad is left off by "
                             "design (TI: not connected, may be left unsoldered; gen/footprints.py)"}

# A pad centre more than LAND_OK (0.15 mm) from JLCPCB's drawing fails the release unless ONE LINE here says why, by
# (code, footprint), with the largest miss it answers for.  Until 2026-12-24 such a miss was printed as "worth a look"
# and passed: six RF360 filters went into a release with their rows 0.125 mm off the terminals (0.222 mm in this file's
# own output), because the maker's 0.4625 mm to the row's CENTRE had been read as the distance to its outer edge.
# A line is written only after the maker's drawing has been looked at as a picture; it says where the terminal is.
_SOT23 = "their land %s mm out, KiCad's 0.48-1.80, the lead's foot about 0.9-1.4: on both"
_SC70 = "their land %s mm out, KiCad's 0.33-1.35, the lead's foot about 0.7-1.05: on both"
_LFCG = "Mini-Circuits' PL-429 has ground lands 0.98 mm long (0.40-1.38 out), JLCPCB's drawing 0.70 (0.35-1.05); terminal 0.33-0.63"
LAND_BY_DESIGN = {
    ("C29788849", "MiniCircuits_GE0805C_PL-429"): (0.19, _LFCG),
    ("C2683448", "MiniCircuits_GE0805C_PL-429"): (0.19, _LFCG),
    ("C4989717", "MiniCircuits_GE0805C_PL-429"): (0.19, _LFCG),
    ("C3174373", "MMCX_Samtec_MMCX-J-P-H-ST-SM1_Vertical"): (0.29, "our corner lands are polygons and this is their anchor, "
        "not their middle: Samtec's land is 0.68-1.98 mm out, JLCPCB's 0.85-1.95, the leg 0.93-1.73"),
    ("C133065", "JST_GH_SM06B-GHS-TB_1x06-1MP_P1.25mm_Horizontal"): (0.16, "the six leads fit to 0.001 mm; the two tabs' "
        "lands are 2.7 mm long here and 2.8 in their drawing, 0.15 mm apart along the tab"),
    ("C458219", "SOT-223-3_TabPin2"): (0.19, "their tab's land is 0.36 mm nearer the leads than KiCad's: with the body "
        "centred, leads and tab share it, 0.18 mm each along 2 mm lands"),
    ("C38204", "SOT-23-5"): (0.20, _SOT23 % "0.75-1.85"),
    ("C55266", "SOT-23-6"): (0.22, _SOT23 % "0.80-1.90"),
    ("C7832", "SOT-353_SC-70-5"): (0.32, _SC70 % "0.65-1.55"),
    ("C2869734", "SOT-363_SC-70-6"): (0.27, _SC70 % "0.68-1.53"),
    ("C603398", "QFN-16-1EP_3x3mm_P0.5mm_EP1.675x1.675mm"): (0.20, "their land is 1.23-2.08 mm out, KiCad's 1.04-1.88, "
        "the terminal 1.1-1.5: on both"),
    # (2026-12-25, the ECP5 board's first full run)
    ("C190271", "SOT-23-6"): (0.22, _SOT23 % "0.80-1.90"),
    ("C131941", "SOT-23-6"): (0.22, _SOT23 % "0.80-1.90"),
    ("C141836", "SOT-23-5"): (0.20, _SOT23 % "0.75-1.85"),
    ("C398363", "SOT-23-5"): (0.20, _SOT23 % "0.75-1.85"),
    ("C115825", "D_SMB"): (0.25, "their land 1.37-3.42 mm out, KiCad's 0.90-3.40; an SMB's lead ends 2.6-2.8 mm out and is 0.8-1.5 long: on both"),
    ("C845080", "L_Vishay_IHLP-4040"): (0.17, "ours is Vishay's own land, 0.230 in between the pads and 0.480 in over them; theirs is 3.15-5.55 mm "
        "out: both hold the terminal"),
    ("C2864505", "Texas_RJR0014A_VQFN-HR-14_4x3.5mm"): (0.23, "TI's four L-shaped corner pads (1, 5, 9, 11) are two rectangles each here and one "
        "large one there; the ten others fit to 0.03 mm"),
}

# Consigned parts that JLCPCB lists under no code of their own: the land pattern of a code for the same die in the
# same package stands in, for the fit, the rotation prediction and the datum.  JLCPCB's library entry for the
# consigned reel is theirs to choose, so these stay on the preview's list (mfg/make_release.py).
MODEL_CODE = {"NB7V52MMNTXG": ("C603398", "NB7V52MMNHTBG, the same QFN-16 3 x 3 mm part (another suffix), which "
                                          "JLCPCB lists (docs/research/REVB_PARTS.md)")}

# The quarter turn that laid each part's land pattern on our footprint, by
# (LCSC code, bottom side): check() fills it and make_fab.py reads a rotation
# prediction and the datum shift off it (the method GPiBridge confirmed on
# every part in its preview, 2026-10-06).
FITS = {}

# Parts ordered as a strip and snapped to length by the assembler (GPSDO was
# built that way): their drawing has more holes than the board, by design, so
# the HOLE check compares only the pads that match by number.
STRIPS = {"C2337": "2.54 mm 1x40 male strip, snapped", "C29952": "2.54 mm 2x40 male strip, snapped"}
CACHE = os.path.join(HERE, "jlc_footprint_cache.json")
URL = "https://easyeda.com/api/products/%s/svgs"
MAX_AGE_H = 24 * 30           # land patterns do not move the way stock does
UA = "kicad-release-tooling/1.0"    # a plain client: never a browser's identity (house rule), and
#                                                     no project or person in it (tools/jlc_api.py's; 2026-12-18)
#                                                     and no "Python-urllib" token: easyeda.com answers it with 403 (2026-12-18)

UNIT = 0.254                  # EasyEDA canvas unit: 10 mil, in mm
ORIGIN = 4000.0, 3000.0       # and its footprint origin, always this

# How far a pad centre may drift before we say something.  A tactile switch
# tab is over a millimetre across, so 0.15 mm is nothing and 0.50 mm means the
# land pattern is for a different part.
LAND_OK = 0.15
LAND_WARN = 0.50
HOLE_NEAR = 0.30              # a board drill this close counts as "that hole"
DATUM_OK = 0.10               # how far the two libraries' zeroes may differ


# ---------------------------------------------------------------------------
# the board
# ---------------------------------------------------------------------------
def sexp(text):
    """Parse an s-expression into nested lists.  Atoms stay strings."""
    out, stack, i, n = [], [], 0, len(text)
    while i < n:
        c = text[i]
        if c == "(":
            new = []
            (stack[-1] if stack else out).append(new)
            stack.append(new)
            i += 1
        elif c == ")":
            stack.pop()
            i += 1
        elif c == '"':
            j = i + 1
            buf = []
            while text[j] != '"':
                if text[j] == "\\":
                    buf.append(text[j + 1])
                    j += 2
                else:
                    buf.append(text[j])
                    j += 1
            stack[-1].append("".join(buf))
            i = j + 1
        elif c.isspace():
            i += 1
        else:
            j = i
            while j < n and not text[j].isspace() and text[j] not in '()"':
                j += 1
            stack[-1].append(text[i:j])
            i = j
    return out


def kids(node, tag):
    return [c for c in node if isinstance(c, list) and c and c[0] == tag]


def kid(node, tag):
    g = kids(node, tag)
    return g[0] if g else None


def nums(node, k=None):
    v = [float(x) for x in node[1:] if _isnum(x)]
    return v if k is None else (v + [0.0] * k)[:k]


def _isnum(s):
    try:
        float(s)
        return True
    except (TypeError, ValueError):
        return False


def read_board(path):
    """Footprint placements with their pads, plus every drill on the board."""
    with open(path, encoding="utf-8") as f:
        tree = sexp(f.read())[0]

    fps, drills = [], []
    for fp in kids(tree, "footprint"):
        lib = fp[1]
        short = lib.split(":")[-1]
        at = nums(kid(fp, "at"), 3)
        layer = kid(fp, "layer")[1]
        ref = ""
        for pr in kids(fp, "property"):
            if len(pr) > 2 and pr[1] == "Reference":
                ref = pr[2]
        pads = []
        cy = []
        for g in kids(fp, "fp_line") + kids(fp, "fp_rect") + kids(fp, "fp_poly") + kids(fp, "fp_circle"):
            ly = kid(g, "layer")
            if not ly or not str(ly[1]).endswith("CrtYd"):
                continue
            for t in ("start", "end", "center"):
                if kid(g, t):
                    cy.append(tuple(nums(kid(g, t), 2)))
            pts = kid(g, "pts")
            if pts:
                cy += [tuple(nums(xy, 2)) for xy in kids(pts, "xy")]
        for p in kids(fp, "pad"):
            number, ptype, shape = p[1], p[2], p[3]
            pat = nums(kid(p, "at"), 3)
            size = nums(kid(p, "size"), 2)
            dr = kid(p, "drill")
            layers = kid(p, "layers")
            pads.append(dict(number=number, type=ptype, shape=shape,
                             x=pat[0], y=pat[1], rot=pat[2],
                             w=size[0], h=size[1],
                             drill=(nums(dr, 1)[0] if dr else 0.0),
                             layers=[str(s) for s in (layers[1:] if layers
                                                      else [])]))
            if dr:
                bx, by = to_board(pat[0], pat[1], at, layer)
                drills.append((bx, by, nums(dr, 1)[0]))
        fps.append(dict(ref=ref, short=short, lib=lib, at=at, layer=layer,
                        pads=pads, crtyd=cy))

    for v in kids(tree, "via"):
        vat = nums(kid(v, "at"), 2)
        d = kid(v, "drill")
        drills.append((vat[0], vat[1], nums(d, 1)[0] if d else 0.0))
    return fps, drills


def to_board(lx, ly, at, layer):
    """Footprint-local mm -> board mm, honouring rotation and side.

    KiCad stores a bottom-side footprint's pads in local coordinates that are
    already mirrored, so the side does not enter here -- only the rotation,
    which KiCad applies counter-clockwise in a y-down world.
    """
    a = math.radians(at[2] if len(at) > 2 else 0.0)
    ca, sa = math.cos(a), math.sin(a)
    return at[0] + lx * ca + ly * sa, at[1] - lx * sa + ly * ca


# ---------------------------------------------------------------------------
# the part, as JLCPCB's library holds it
# ---------------------------------------------------------------------------
def _cache_load():
    if os.path.exists(CACHE):
        try:
            return json.load(open(CACHE, encoding="utf-8"))
        except Exception:
            pass
    return {}


_cache = _cache_load()


def _cache_save():
    tmp = CACHE + ".tmp"
    json.dump(_cache, open(tmp, "w", encoding="utf-8"), indent=1,
              sort_keys=True)
    os.replace(tmp, CACHE)


def svgs(code, refresh=False):
    ent = _cache.get(code)
    if ent and not refresh:
        if (time.time() - ent["fetched_epoch"]) / 3600.0 < MAX_AGE_H:
            return ent["result"], ent["fetched"]
    req = urllib.request.Request(URL % code, headers={
        "User-Agent": UA, "Accept": "application/json",
        "Referer": "https://easyeda.com/"})
    last = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=40) as r:
                d = json.loads(r.read().decode("utf-8", "replace"))
            if not d.get("success") and d.get("code") in (404, 422):
                # 422 "原理图未绘制" (no drawing made) / 404: EasyEDA holds no land pattern for this code.  An
                # answer, not a failure: cached like one (DroneChirp-TXR, 2026-11-25), and land_pattern() says None
                now = datetime.datetime.now().astimezone()
                _cache[code] = dict(result=[], none=d.get("message", ""), fetched=now.isoformat(timespec="seconds"),
                                    fetched_epoch=time.time())
                _cache_save()
                time.sleep(0.35)
                return [], _cache[code]["fetched"]
            if not d.get("success"):
                raise RuntimeError("easyeda said no for %s" % code)
            now = datetime.datetime.now().astimezone()
            _cache[code] = dict(result=d["result"],
                                fetched=now.isoformat(timespec="seconds"),
                                fetched_epoch=time.time())
            _cache_save()
            time.sleep(0.35)                      # be polite to their server
            return d["result"], _cache[code]["fetched"]
        except Exception as e:                    # noqa: BLE001
            last = e
            time.sleep(2.0 * (attempt + 1))
    raise RuntimeError("cannot fetch footprint for %s: %s" % (code, last))


def _attrs(tag):
    """Attributes of one SVG start tag.  EasyEDA writes `plated ="Y"`."""
    return {k: v for k, v in re.findall(r'([\w-]+)\s*=\s*"([^"]*)"', tag)}


def land_pattern(code, refresh=False):
    """{package, origin, pads[], holes[]} in mm, footprint-local, y down.

    The origin is NOT always the canvas centre.  Most footprints are drawn at
    (4000, 3000), but plenty are not -- the 0805 inductor sits at
    (4002.365, 3014.213) and the ECP5's BGA is drawn at (400, 300) entirely --
    and assuming the centre puts a 256-ball package a metre away from where it
    really is.  The outer <g> carries `c_origin`, and that is the footprint's
    own zero; everything below is measured from it.
    """
    result, ts = svgs(code, refresh)
    body = None
    for r in result:
        s = r.get("svg")
        if not isinstance(s, str):      # a symbol with no drawing comes back as svg: false (C458219, 2026-12-18)
            continue
        b = s.split("</style>", 1)[-1]
        if 'c_partid="part_pad"' in b or 'c_partid="part_hole"' in b:
            body = b
            break
    if body is None:
        return None, ts

    top = re.search(r"<g [^>]*c_origin=\"([-\d.]+),([-\d.]+)\"[^>]*>", body)
    ox, oy = ((float(top.group(1)), float(top.group(2))) if top else ORIGIN)
    pkg = re.search(r"package`([^`]*)`", body)

    pads, holes = [], []
    for m in re.finditer(r"<g ([^>]*c_partid=\"part_(?:pad|hole)\"[^>]*)>",
                         body):
        a = _attrs(m.group(1))
        cx, cy = a.get("c_origin", "0,0").split(",")
        x = (float(cx) - ox) * UNIT
        y = (float(cy) - oy) * UNIT
        if a.get("c_partid") == "part_hole":
            # An unplated hole: a locating post, not a connection.  Its size
            # is the radius of the circle immediately inside the group.
            c = re.search(r"<circle[^>]*r=\"([\d.]+)\"", body[m.end():])
            holes.append(dict(x=x, y=y,
                              d=2 * float(c.group(1)) * UNIT if c else 0.0))
            continue
        # A pad.  c_padhole gives the drill; r="0" means there is not one.
        h = re.search(r"<circle[^>]*c_padhole=\"1\"[^>]*r=\"([\d.]+)\"",
                      body[m.end():m.end() + 800])
        # some of their connectors number the pins P1, P2 ... where KiCad has 1, 2 (the RJ45 C54408, 2026-12-24)
        pads.append(dict(number=re.sub(r"^P(?=\d+$)", "", a.get("number", "")),
                         layer=int(a.get("layerid") or 0),
                         plated=a.get("plated", "Y") == "Y",
                         x=x, y=y,
                         w=float(a.get("c_width") or 0) * UNIT,
                         h=float(a.get("c_height") or 0) * UNIT,
                         rot=float(a.get("c_rotation") or 0),
                         shape=a.get("c_shape", "?"),
                         drill=2 * float(h.group(1)) * UNIT if h else 0.0))
    return dict(package=pkg.group(1) if pkg else "?", origin=(ox, oy),
                pads=pads, holes=holes), ts


# ---------------------------------------------------------------------------
# the comparison
# ---------------------------------------------------------------------------
def body_centre(code):
    """Centre of the bounding box of JLCPCB's top silkscreen (layer 3) -- the part's body as they draw it -- in mm
    from their footprint origin, y down; None if the drawing has no silkscreen.  Their placement viewer turns some
    parts a half turn about this point (jlc_rotation.VIEWER_HALF_TURN), so it decides where the CPL point goes."""
    res, ts = svgs(code)
    for r in res:
        b = r.get("svg")
        if not isinstance(b, str):      # svg: false, a symbol with no drawing (C458219)
            continue
        if 'c_partid="part_pad"' not in b and 'c_partid="part_hole"' not in b:
            continue
        body = b.split("</style>", 1)[-1]
        m = re.search(r'<g [^>]*c_origin="([-\d.]+),([-\d.]+)"', body)
        ox, oy = (float(m.group(1)), float(m.group(2))) if m else ORIGIN
        xs, ys = [], []
        for pl in re.finditer(r'<polyline points="([^"]+)"[^>]*layerid="3"', body):
            v = [float(t) for t in pl.group(1).split()]
            xs += v[0::2]; ys += v[1::2]
        if not xs:
            return None
        return ((min(xs) + max(xs)) / 2 - ox) * UNIT, ((min(ys) + max(ys)) / 2 - oy) * UNIT
    return None


def placed(pts, deg, mirror):
    """Rotate a set of footprint-local points, and mirror them for the back.

    KiCad stores a flipped footprint's pads already mirrored in y -- SW1 and
    SW2 sit on B.Cu and their pads carry B.Cu/B.Mask/B.Paste in the board file
    -- while EasyEDA always draws the part seen from the top.  So a
    bottom-side placement is compared against the part's mirror image.
    """
    a = math.radians(deg)
    ca, sa = math.cos(a), math.sin(a)
    s = -1.0 if mirror else 1.0
    return [(x * ca - y * sa, s * (x * sa + y * ca)) for x, y in pts]


def best_fit(jpads, kpads, mirror, by_name, hint=(0.0, 0.0)):
    """Which quarter turn lines the part up with the footprint, and how well.

    JLCPCB's zero for a footprint need not be KiCad's -- that is the whole
    subject of jlc_rotation.py -- so a straight coordinate comparison would
    flag every part whose library draws it sideways.  Try all four turns.

    PADS ARE MATCHED BY NAME where the two libraries agree on names, which
    they do for anything with real pin numbers.  Nearest-neighbour matching is
    the obvious thing and it is wrong on exactly the parts that matter: on a
    256-ball BGA every ball is 0.8 mm from four others, so a whole package can
    be a pitch out of position and still score zero.  Names are only dropped
    when there is no overlap at all -- two-pad passives whose libraries call
    them 1/2 versus A/K, and the like.

    A TRANSLATION IS FITTED TOO, and the two numbers that come out mean
    different things.  The residual after the best translation is shape: does
    this land pattern have the same pads in the same places as that one.  The
    translation itself is datum: the two libraries measured from different
    zeroes.  The USB-C is the example -- its pads and its two locating holes
    are all exactly 1.305 mm out in y, together, which is not a part that
    fails to fit but a library that calls a different point the origin.  Only
    the residual can tell you the part is wrong.
    """
    kby = collections.defaultdict(list)
    for p in kpads:
        kby[p["number"]].append((p["x"], p["y"]))
    named = [p for p in jpads if p["number"] in kby]
    if by_name and len(named) < 2:
        return None
    use = named if by_name else jpads

    def pair(p, x, y):
        cands = kby[p["number"]] if by_name else [(q["x"], q["y"])
                                                  for q in kpads]
        return min(cands, key=lambda c: math.hypot(x - c[0], y - c[1]))

    kc = (sum(p["x"] for p in kpads) / len(kpads),
          sum(p["y"] for p in kpads) / len(kpads))
    best = None
    for deg in (0, 90, 180, 270):
        moved = placed([(p["x"], p["y"]) for p in use], deg, mirror)
        jc = (sum(x for x, _ in moved) / len(moved),
              sum(y for _, y in moved) / len(moved))
        # Pair, shift by the mean error, pair again.  That is plain ICP and,
        # like all ICP, it settles into whatever basin it starts in -- which
        # is why it is started from more than one place.  With the microSD the
        # two libraries are 3.4 mm apart, further than the pads are from each
        # other, so starting at zero pairs every finger with the wrong one and
        # the mean of eighteen wrong pairings is nonsense.  Starting from the
        # centroids, or from where matching the NAMES said the part was, both
        # land in the right basin.
        for seed in {(0.0, 0.0), (kc[0] - jc[0], kc[1] - jc[1]), tuple(hint)}:
            dx, dy = seed
            for _ in range(5):
                pairs = [(pair(p, x + dx, y + dy), (x, y))
                         for p, (x, y) in zip(use, moved)]
                ndx = sum(k[0] - j[0] for k, j in pairs) / len(pairs)
                ndy = sum(k[1] - j[1] for k, j in pairs) / len(pairs)
                if abs(ndx - dx) < 1e-9 and abs(ndy - dy) < 1e-9:
                    break
                dx, dy = ndx, ndy
            worst, total, at = 0.0, 0.0, ""
            for p, (k, j) in zip(use, pairs):
                d = math.hypot(j[0] + dx - k[0], j[1] + dy - k[1])
                total += d
                if d > worst:
                    worst, at = d, p["number"]
            if best is None or total < best["total"]:
                best = dict(deg=deg, worst=worst, total=total, at=at,
                            n=len(use), dx=dx, dy=dy,
                            how="by name" if by_name else "by position")
    return best


def solderable(p):
    """A land JLCPCB's drawing can have: copper with a mask opening (not a tented via, not mask-covered copper, not a
    paste-only aperture, not an unplated hole)."""
    return (p["type"] != "np_thru_hole" and any(l.endswith(".Cu") for l in p["layers"])
            and any(l.endswith(".Mask") for l in p["layers"]))


def lands(kpads, fp_rot=0.0):
    """The footprint's solderable lands: copper pads with a mask opening, overlapping pieces counted once.
    (DroneChirp-TXR, 2026-11-25: its generated footprints carry tented ground vias and mask-covered ground copper as
    pads of the ground net, and the TPS7A94's leads are two overlapping pads each; none of those is a land JLCPCB
    draws.  ECP5-2ADC-2DAC counted every copper pad position, which on KiCad's stock footprints is the same.)"""
    boxes, circ = [], []
    for p in kpads:
        if not solderable(p):
            continue
        a = math.radians((p["rot"] - fp_rot) % 180)         # the file stores a pad's angle with the footprint's in it
        hw = abs(p["w"] * math.cos(a)) / 2 + abs(p["h"] * math.sin(a)) / 2
        hh = abs(p["w"] * math.sin(a)) / 2 + abs(p["h"] * math.cos(a)) / 2
        boxes.append([p["x"] - hw, p["y"] - hh, p["x"] + hw, p["y"] + hh])
        # a round pad overlaps another round one only within the sum of their radii, not wherever their boxes meet
        # (DroneChirp-ECP5, 2026-11-25: the BWMMCX-KE's four 1.6 mm legs 1.77 mm from its 1.52 mm centre pin
        # counted as one land with it)
        circ.append((p["x"], p["y"], p["w"] / 2) if p.get("shape") == "circle" else None)
    parent = list(range(len(boxes)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            a, b = boxes[i], boxes[j]
            if a[0] < b[2] + 1e-6 and b[0] < a[2] + 1e-6 and a[1] < b[3] + 1e-6 and b[1] < a[3] + 1e-6:
                if circ[i] and circ[j] and math.hypot(circ[i][0] - circ[j][0], circ[i][1] - circ[j][1]) \
                        >= circ[i][2] + circ[j][2] - 1e-6:
                    continue
                parent[root(i)] = root(j)
    return len({root(i) for i in range(len(boxes))})


def check(code, insts, board_drills, refresh=False, verbose=False):
    """One (board footprint, ordered part, side) group.  Returns problems."""
    lp, ts = land_pattern(code, refresh)
    if lp is None:
        return [("nofp", "no land pattern published for %s: confirm in the preview" % code)], None, ts
    kpads_all = insts[0]["pads"]
    # fitted against the lands only: a nearest-pad fit that may pair their pad with our paste aperture, tented via or
    # mask-covered copper finds a fit that is not there (DroneChirp-TXR's LFCG footprint, 2026-11-25)
    kpads = [p for p in kpads_all if solderable(p)] or kpads_all
    mirror = insts[0]["layer"].startswith("B.")
    out = []

    # Fit by pad name first.  If that fits, it is the answer and it is the
    # strong one -- it says this pad is that pad.  If it does not fit, try
    # again ignoring names: a land pattern that lines up perfectly once the
    # names are dropped is not a part that does not fit, it is two libraries
    # that number the pins differently, and J6's microSD is exactly that.
    fit = best_fit(lp["pads"], kpads, mirror, by_name=True) if lp["pads"] \
        else None
    renamed = None
    if fit is None or fit["worst"] > LAND_WARN:
        loose = best_fit(lp["pads"], kpads, mirror, by_name=False,
                         hint=(fit["dx"], fit["dy"]) if fit else (0.0, 0.0)) \
            if lp["pads"] else None
        if loose and (fit is None or loose["worst"] <= LAND_OK
                      or (loose["worst"] <= LAND_WARN and loose["worst"] < 0.5 * fit["worst"])):
            renamed, fit = fit, loose
    if fit is None:
        fit = dict(deg=0, worst=0.0, at="", n=0, dx=0.0, dy=0.0, how="")
    deg, dx, dy = fit["deg"], fit["dx"], fit["dy"]
    # every land of theirs against the nearest of ours, after the fit: a fit by name may rest on some of the pads only
    # (the SOT-223's three leads; its tab is their 4 and our second 2), and its translation is then the leads' alone,
    # not the part's.  DroneChirp-TXR's Q501-Q504: the leads fit to 0.001 mm with their origin 0.315 mm toward them,
    # but the tab is then 0.63 mm off ours -- the two libraries space the tab differently and both centre the body.
    allw = 0.0
    for p in lp["pads"]:
        if p["layer"] not in (1, 2, 11):
            continue
        x, y = placed([(p["x"], p["y"])], deg, mirror)[0]
        allw = max(allw, min(math.hypot(x + dx - q["x"], y + dy - q["y"]) for q in kpads))
    fit["all_worst"] = allw
    # Is the CPL moved to their origin?  When that leaves every land at least as near its copper as leaving it does.
    # Until 2026-12-24 the test was all_worst <= LAND_OK alone, which left the JST GH 0.176 mm off for a tab's 0.1502.
    skip = {p["number"] for p in lp["pads"]} - {q["number"] for q in kpads} if code in PADS_BY_DESIGN else set()

    def off(sx, sy):
        """(worst centre miss, its pad) of their lands on ours, with their origin (sx, sy) from ours."""
        w = (0.0, "")
        for p in lp["pads"]:
            if p["layer"] not in (1, 2, 11) or p["number"] in skip:
                continue
            x, y = placed([(p["x"], p["y"])], deg, mirror)[0]
            w = max(w, (min(math.hypot(x + sx - q["x"], y + sy - q["y"]) for q in kpads), p["number"]))
        return w
    moved, still = off(dx, dy), off(0.0, 0.0)
    fit["move"] = bool(math.hypot(dx, dy) > DATUM_OK and allw <= LAND_WARN and moved[0] < still[0] - 0.02)
    fit["placed"], fit["placed_at"] = moved if fit["move"] else still
    FITS[(code, mirror)] = dict(fit)

    # ---- HOLE: the part wants a hole and the board has no drill -----------
    wants = ([dict(h, what="%.2f mm hole" % h["d"]) for h in lp["holes"]]
             + [dict(p, d=p["drill"],
                     what="%.2f mm through-hole pad %s" % (p["drill"],
                                                           p["number"]))
                for p in lp["pads"] if p["drill"] > 0])
    if code in STRIPS:                                    # a snapped strip: only the pads the board has
        have = {p["number"] for p in kpads}
        wants = [w for w in wants if w.get("number") in have]
    for h in wants:
        hx, hy = placed([(h["x"], h["y"])], deg, mirror)[0]
        hx, hy = hx + dx, hy + dy
        for inst in insts:
            bx, by = to_board(hx, hy, inst["at"], inst["layer"])
            near = min((math.hypot(bx - ox, by - oy)
                        for ox, oy, _ in board_drills), default=1e9)
            if near > HOLE_NEAR:
                out.append(("HOLE",
                            "%s wants a %s at (%+.2f, %+.2f) in the footprint; "
                            "nearest drill on the board is %.2f mm away"
                            % (inst["ref"], h["what"], hx, hy, near)))

    # ---- PADS: different numbers of them ----------------------------------
    # Counted as DISTINCT POSITIONS, not as pads.  KiCad draws the USB-C's
    # shorted A1/B12 pairs as two pads on one piece of copper and calls all
    # four shell tabs S1; counting pad records would say 22 against 16 and
    # mean nothing.  Unplated holes are not pads and are left out -- they are
    # the HOLE test's business.
    def spots(items):
        return {(round(x, 2), round(y, 2)) for x, y in items}
    n_j = len(spots((p["x"], p["y"]) for p in lp["pads"]
                    if p["layer"] in (1, 2, 11)))
    n_k = lands(kpads_all, insts[0]["at"][2] if len(insts[0]["at"]) > 2 else 0.0)
    if n_j != n_k:
        if code in PADS_BY_DESIGN:
            out.append(("pads", "part has %d pad position(s), footprint has %d: %s" % (n_j, n_k, PADS_BY_DESIGN[code])))
        else:
            out.append(("PADS", "part has %d pad position(s), footprint has %d"
                                % (n_j, n_k)))

    # ---- LAND: every pad of the part sitting on the copper meant for it ---
    miss, at = max((fit["placed"], fit["placed_at"]), (fit["worst"], fit["at"]))
    if lp["pads"] and miss > LAND_OK:
        why = LAND_BY_DESIGN.get((code, insts[0]["short"]))
        text = "worst pad-centre miss %.3f mm (pad %s) at %d deg, %d pad(s) matched %s" % (
            miss, at or "?", deg, fit["n"], fit["how"])
        if why and miss <= why[0]:
            out.append(("land", "%s: %s" % (text, why[1])))
        else:
            out.append(("LAND", "%s: over %.2f mm and %s" % (text, LAND_OK, "no line in LAND_BY_DESIGN explains it" if not why
                                                             else "more than the %.2f mm its line answers for" % why[0])))
    if renamed:
        out.append(("names", "the land pattern fits to %.3f mm but the two "
                             "libraries number the pins differently -- by name "
                             "the worst miss is %.2f mm at pad %s.  Placement "
                             "is fine; the NET on each pin is the thing to "
                             "look at"
                             % (fit["worst"], renamed["worst"], renamed["at"])))
    # ---- datum: the two libraries measure from different zeroes ----------
    if fit["move"]:
        out.append(("datum", "their origin sits at (%+.3f, %+.3f) mm in our "
                             "footprint; the JLCPCB CPL is moved there"
                             % (dx, dy)))
    elif math.hypot(dx, dy) > DATUM_OK:
        out.append(("shape", "the fit puts their origin (%+.3f, %+.3f) mm from ours, but on part of the pads only: "
                             "with all of them a land is %.2f mm off, so the two drawings differ in shape and the "
                             "CPL is NOT moved (each library's origin taken as the body's centre)" % (dx, dy, allw)))
    if verbose:
        print("    %-34s origin (%g, %g), fetched %s"
              % (lp["package"], lp["origin"][0], lp["origin"][1], ts))
        print("    fitted at %d deg%s, shifted (%+.3f, %+.3f), %d pad(s) %s, "
              "worst residual %.3f mm"
              % (deg, ", mirrored" if mirror else "", dx, dy, fit["n"],
                 fit["how"], fit["worst"]))
        for p in lp["pads"]:
            x, y = placed([(p["x"], p["y"])], deg, mirror)[0]
            print("      part %-4s (%+7.3f,%+7.3f) %5.2f x %5.2f %-9s%s"
                  % (p["number"], x + dx, y + dy, p["w"], p["h"], p["shape"],
                     "  drill %.2f" % p["drill"] if p["drill"] else ""))
        for h in lp["holes"]:
            x, y = placed([(h["x"], h["y"])], deg, mirror)[0]
            print("      HOLE      (%+7.3f,%+7.3f) dia %.2f"
                  % (x + dx, y + dy, h["d"]))
        for p in kpads_all:
            print("      brd  %-4s (%+7.3f,%+7.3f) %5.2f x %5.2f %-9s %s"
                  % (p["number"] or "-", p["x"], p["y"], p["w"], p["h"],
                     p["type"], ",".join(p["layers"])))
    return out, lp, ts


def report(bom, refresh=False, verbose=False):
    """The whole check, as (hard_failure_count, lines).

    make_release.py calls this and writes the lines into the release beside
    PLACEMENT_CHECKS.txt, so that what was checked ships with what was sent.
    """
    fps, drills = read_board(PCB)
    by_ref = {f["ref"]: f for f in fps}
    L = ["FOOTPRINT vs ORDERED PART -- does the part fit the copper?",
         "=========================================================",
         "",
         "board  %s" % os.path.relpath(PCB, HERE),
         "BOM    %s" % os.path.relpath(bom, HERE),
         "run    %s" % datetime.datetime.now().astimezone()
         .isoformat(timespec="seconds"),
         "%d footprint(s) placed, %d drill(s) on the board"
         % (len(fps), len(drills)), ""]

    bad = collections.Counter()
    for row in csv.DictReader(open(bom, encoding="utf-8")):
        code = (row.get("LCSC") or row.get("LCSC Part #") or "").strip()      # JLCPCB BOM column name as this board writes it
        refs = [r.strip() for r in row["Designator"].split(",") if r.strip()]
        if not re.fullmatch(r"C\d+", code):          # consigned under no JLCPCB code: its stand-in, or the preview
            mpn = code.split()[-1] if code else ""
            if mpn in MODEL_CODE:
                L.append("  --  %-11s %s: no JLCPCB code; checked against %s (%s)"
                         % (mpn, ",".join(refs), MODEL_CODE[mpn][0], MODEL_CODE[mpn][1]))
                code = MODEL_CODE[mpn][0]
            else:
                L.append("  --  %-11s %s: no JLCPCB code and no stand-in: confirm in the preview" % (code, ",".join(refs)))
                bad["nocode"] += 1
                continue
        insts = [by_ref[r] for r in refs if r in by_ref]
        if not insts:
            L.append("  ?  %-11s %s: no such reference on the board"
                     % (code, ",".join(refs)))
            bad["REF"] += 1
            continue
        # One BOM line can hold both sides of the board, and the two are not
        # the same comparison, so split them.
        groups = collections.defaultdict(list)
        for i in insts:
            groups[(i["short"], i["layer"].startswith("B."))].append(i)
        for (fpname, back), g in sorted(groups.items()):
            try:
                probs, lp, _ = check(code, g, drills, refresh, verbose)
            except RuntimeError as e:
                L.append("  ?  %-11s %-44s %s" % (code, fpname[:44], e))
                bad["NET"] += 1
                continue
            head = "%-11s %-44s %-18s %d placement(s)%s" % (
                code, fpname[:44], (lp or {}).get("package", "?")[:18],
                len(g), " bottom" if back else "")
            L.append(("  !! " if probs else "  ok ") + head)
            for tag, msg in probs:
                bad[tag] += 1
                L.append("       %-5s %s" % (tag, msg))

    hard = {k: v for k, v in bad.items() if k.isupper()}
    soft = {k: v for k, v in bad.items() if not k.isupper()}
    L.append("")
    if soft:
        L.append("worth a look: " + ", ".join("%s x%d" % kv
                                              for kv in sorted(soft.items())))
        L.append("  land  a pad centre more than %.2f mm from JLCPCB's drawing, explained (LAND_BY_DESIGN)" % LAND_OK)
        L.append("  datum the two libraries measure from different zeroes, and")
        L.append("        JLCPCB places THEIR zero where the CPL says: the JLCPCB")
        L.append("        CPL is moved by it (make_fab.py), the native one not")
        L.append("  names the pads line up but the pin NUMBERS disagree")
        L.append("  pads  a pad count unlike JLCPCB's drawing on purpose (PADS_BY_DESIGN says why)")
        L.append("  shape the drawings differ in shape, so the fit's offset is not a datum: the CPL is not moved")
        L.append("  nofp  JLCPCB publishes no land pattern for the code: the preview decides")
        L.append("  nocode a consigned part with no JLCPCB code and no stand-in: the preview decides")
    if not hard:
        L.append("")
        L.append("every ordered part fits the footprint it is going on.")
        return 0, L
    L += ["", "PROBLEMS: " + ", ".join("%s x%d" % kv
                                       for kv in sorted(hard.items())),
          "",
          "HOLE is a stop-the-order problem: the part cannot sit down on the",
          "copper at all, and no amount of paste fixes it.  PADS and LAND want",
          "a human with the two drawings side by side."]
    return sum(hard.values()), L


def main(argv):
    refresh = "--refresh" in argv
    verbose = "--verbose" in argv or "-v" in argv
    pos = [a for a in argv if not a.startswith("-")]
    bom = pos[0] if pos else default_bom()
    if bom is None:
        raise SystemExit("no BOM given and none found; pass one explicitly")
    nbad, lines = report(bom, refresh, verbose)
    print("\n".join(lines))
    return 1 if nbad else 0


def default_bom():
    """The BOM to check when none is named.

    `release/` if it exists -- that is the one being worked on.  Otherwise the
    last `release_*` archive, so that after a rev is sent off and its folder
    renamed, running this with no arguments still checks what went out.
    """
    def bom(d):
        p = os.path.join(HERE, d, "%s_rev%s_bom.csv" % (BI.NAME, BI.REV))
        return p if os.path.exists(p) else None

    return bom("release") or next(
        (b for d in sorted(os.listdir(HERE), reverse=True)
         if d.startswith("release_") for b in [bom(d)] if b), None)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
