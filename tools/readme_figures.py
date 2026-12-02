#!/usr/bin/env python3
"""Regenerate the README's board renders, PCB close-ups and schematic excerpts (the README agents, 2026-11-26).

    python3 tools/readme_figures.py [--board PCB] [--only render,closeup,sch] [--fig NAME,...]
                                    [--quality high|basic] [--cores 2] [--list]

Shared by both DroneChirp boards (tools/* in tools/parity_manifest.json). Each board's figures are
CONFIG[board_info.NAME] below; edit your own board's entry, push with tools/parity_check.py --push.

Kinds of figure:
  render   kicad-cli pcb render of the whole board (top, bottom, or a turned 3D view), cropped to the board and
           flattened onto white. "turn" rotates the finished image (90: landscape, the board's top edge on the left).
  closeup  a window of the 3D render, given by "refs" (the parts' centres plus "margin" mm) or "box" (x0, y0, x1, y1)
           in the placement frame (the .kicad_pcb's page coordinates less gen/board_info.ORIGIN). kicad-cli has
           no window option, so the tool measures its camera first: two quick renders at zoom 0.8 give the scale
           (the board's width in pixels against its outline's) and what one unit of --pan moves; the close-up is then
           one render at the zoom that fits the window, cropped to it.
  sch      a window of one schematic sheet ("sheet": its file name), given by "refs" (the symbols' anchors plus
           "margin" mm) or "box" in sheet millimetres; exported once to PDF, then cropped with pdftoppm.

The board is --board, else the first of CONFIG[NAME]["boards"] that exists (relative to the repo). A board outside
hardware/ is staged in build/readme_figures/proj with a link to hardware/lib, since the footprints find their 3D
models through ${KIPRJMOD}/lib. Renders run on --cores CPUs (default 2) at nice 10. Output: CONFIG[NAME]["out"].
"""
import argparse, collections, os, re, shutil, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "gen"))
import kienv                      # noqa: E402
import board_info as BI           # noqa: E402

# Each board's figures. Coordinates: the placement frame (board mm, y down); sheets: sheet mm.
CONFIG = {
    "DroneChirp-ECP5": {
        # unrouted (2026-11-26): the newest gated planned board (placement with the planned RF copper); at
        # release put hardware/DroneChirp-ECP5.kicad_pcb first
        "boards": ["build/trials/tap1b/DroneChirp-ECP5.kicad_pcb", "build/trials/gate_final2/DroneChirp-ECP5.kicad_pcb",
                   "hardware/DroneChirp-ECP5.kicad_pcb"],
        "out": "docs/images/ecp5/readme",
        "figs": [
            dict(name="board_iso", kind="render", side="top", rotate="-55,0,60", perspective=True, zoom=1.0,
                 size=(2000, 1250)),
            # zoom under 1 so the GNSS jacks standing past the long edges stay in the picture
            dict(name="board_top", kind="render", side="top", size=(1100, 3200), zoom=0.85, turn=90),
            dict(name="board_bottom", kind="render", side="bottom", size=(1100, 3200), zoom=0.85, turn=90),
            dict(name="closeup_clock_ff", kind="closeup", side="top", box=(4.0, 48.0, 76.0, 92.0), size=(2000, 1250)),
            dict(name="closeup_ff_legs_a", kind="closeup", side="top", box=(5.0, 51.0, 27.0, 69.0), size=(1600, 1300)),
            dict(name="closeup_bank_a", kind="closeup", side="top", box=(0.0, 66.0, 40.0, 152.0), size=(1000, 2100),
                 turn=90),
            dict(name="closeup_digital", kind="closeup", side="top", box=(0.0, -80.0, 80.0, 12.0), size=(1500, 1700)),
            dict(name="closeup_bga_bottom", kind="closeup", side="bottom", refs=["U1001"], margin=13.0,
                 size=(1500, 1500)),
            dict(name="sch_bank_a", kind="sch", sheet="bands.kicad_sch", refs=["U206", "U207", "FL2101", "FL2401"],
                 margin=(45.0, 30.0, 45.0, 26.0)),
            dict(name="sch_clock", kind="sch", sheet="signal.kicad_sch", refs=["J101", "U101", "U102", "U103", "U104"],
                 margin=(15.0, 32.0, 40.0, 26.0)),
            # the connector labels (the label helper, 2026-11-26; docs/HARNESS.md "Connector labels"): the planned build
            # on pl_tap5 with gen/silk.py's labels (the label fix helper's placer: each within 3 mm of its own jack);
            # drop "board" once a routed board carries them
            dict(name="closeup_labels_jacks", kind="closeup", side="top", box=(0.0, 128.0, 80.0, 157.5),
                 size=(2000, 700), board="build/trials/labels_tap5/DroneChirp-ECP5.kicad_pcb"),
            dict(name="closeup_labels_jacks_bottom", kind="closeup", side="bottom", box=(0.0, 128.0, 80.0, 157.5),
                 size=(2000, 700), board="build/trials/labels_tap5/DroneChirp-ECP5.kicad_pcb"),
            dict(name="closeup_labels_gnss_tp", kind="closeup", side="top", box=(0.0, 25.0, 80.0, 75.0),
                 size=(2000, 1250), board="build/trials/labels_tap5/DroneChirp-ECP5.kicad_pcb"),
            dict(name="closeup_labels_j402", kind="closeup", side="top", box=(37.0, 139.0, 57.0, 157.5),
                 size=(1400, 1300), board="build/trials/labels_tap5/DroneChirp-ECP5.kicad_pcb"),
            dict(name="closeup_labels_tx2", kind="closeup", side="top", box=(42.0, -1.0, 72.0, 15.0),
                 size=(1800, 960), board="build/trials/labels_tap5/DroneChirp-ECP5.kicad_pcb"),
        ],
    },
    "DroneChirp-TXR": {
        # the pod's README agent's choices (2026-11-26): hero renders and close-ups from RC1 (hardware/), the P27 legs
        # from RC2's first trial routing (fin1), which alone has them; at RC2's release drop that figure's "board"
        "boards": ["hardware/DroneChirp-TXR.kicad_pcb"],
        "out": "docs/images/readme",
        "figs": [
            # zoom under 1 so the GNSS jacks standing past the long edges stay in the picture
            dict(name="pod_iso", kind="render", side="top", rotate="-55,0,60", perspective=True, zoom=1.0,
                 size=(2000, 1250)),
            dict(name="pod_top", kind="render", side="top", size=(1100, 2200), zoom=0.85, turn=90),
            dict(name="pod_bottom", kind="render", side="bottom", size=(1100, 2200), zoom=0.85, turn=90),
            dict(name="closeup_legs_A", kind="closeup", side="top", box=(4.0, 50.0, 28.0, 72.0), size=(1500, 1400)),
            dict(name="closeup_rows_A", kind="closeup", side="top", box=(0.0, 66.0, 40.0, 114.0), size=(1300, 1550)),
            dict(name="closeup_out_A", kind="closeup", side="top", box=(0.0, 108.0, 34.0, 155.5), size=(1100, 1550)),
            dict(name="closeup_gnss_A", kind="closeup", side="top", box=(0.0, 20.0, 42.0, 54.0), size=(1600, 1300)),
            dict(name="sch_flipflop_A", kind="sch", sheet="signal.kicad_sch", box=(215.0, 62.0, 370.0, 180.0)),
            # the connector labels (the label helper, 2026-11-26; docs/HARNESS.md "Connector labels"): RC2's latest
            # routed board (build/podfix/boards/fin5) with gen/silk.py's labels laid; drop "board" once a release has them
            dict(name="closeup_labels_jacks", kind="closeup", side="top", box=(0.0, 128.0, 80.0, 157.5),
                 size=(2000, 700), board="build/labels/fin5_labels.kicad_pcb"),
            dict(name="closeup_labels_jacks_bottom", kind="closeup", side="bottom", box=(0.0, 128.0, 80.0, 157.5),
                 size=(2000, 700), board="build/labels/fin5_labels.kicad_pcb"),
            dict(name="closeup_labels_gnss_tp", kind="closeup", side="top", box=(0.0, 24.0, 80.0, 74.0),
                 size=(2000, 1250), board="build/labels/fin5_labels.kicad_pcb"),
            # (the label fix helper, Prompt 58: J402's label, now beside it on the top)
            dict(name="closeup_labels_j402", kind="closeup", side="top", box=(37.0, 139.0, 57.0, 157.5),
                 size=(1400, 1300), board="build/labels/fin5_labels.kicad_pcb"),
        ],
    },
}

WORK = os.path.join(ROOT, "build", "readme_figures")
CAL_ZOOM = 0.8
BG = (255, 255, 255)


# ---------------------------------------------------------------- the board file: outline and parts

def board_geometry(pcb):
    """(outline bbox in the placement frame, {ref: (x, y, side)}) read from the .kicad_pcb."""
    s = open(pcb).read()
    import board_frame                    # the file's own origin: a figure may name a board from before a move
    ox, oy = board_frame.origin(pcb, BI) if hasattr(BI, "BOARD_H") else getattr(BI, "ORIGIN", (0.0, 0.0))
    xs, ys = [], []
    for m in re.finditer(r'\(gr_(?:line|arc|rect|circle)\b(.*?)\(layer "Edge\.Cuts"\)', s, re.S):
        for x, y in re.findall(r'\((?:start|mid|end|center) ([-\d.]+) ([-\d.]+)\)', m.group(1)):
            xs.append(float(x) - ox)
            ys.append(float(y) - oy)
    if not xs:
        raise SystemExit("%s: no Edge.Cuts outline" % pcb)
    parts = {}
    for m in re.finditer(r'\(footprint "[^"]*"\s*\(layer "([FB])\.Cu"\)\s*(?:\(uuid "[^"]*"\)\s*)?'
                         r'\(at ([-\d.]+) ([-\d.]+)', s):
        r = re.search(r'\(property "Reference" "([^"]+)"', s[m.end():m.end() + 4000])
        if r:
            parts[r.group(1)] = (float(m.group(2)) - ox, float(m.group(3)) - oy, m.group(1))
    return (min(xs), min(ys), max(xs), max(ys)), parts


def stage(pcb, n=0):
    """A path kicad-cli can render with its 3D models: the board itself in hardware/, else a staged copy (n numbers
    the staging directories when a figure names its own board)."""
    if os.path.dirname(os.path.abspath(pcb)) == os.path.abspath(BI.HW):
        return pcb
    proj = os.path.join(WORK, "proj%d" % n if n else "proj")
    shutil.rmtree(proj, ignore_errors=True)
    os.makedirs(proj)
    os.symlink(os.path.abspath(pcb), os.path.join(proj, BI.NAME + ".kicad_pcb"))
    for ext in (".kicad_pro", ".kicad_dru"):
        src = os.path.splitext(pcb)[0] + ext
        if not os.path.exists(src):
            src = os.path.join(BI.HW, BI.NAME + ext)
        if os.path.exists(src):
            shutil.copy(src, os.path.join(proj, BI.NAME + ext))
    os.symlink(os.path.join(BI.HW, "lib"), os.path.join(proj, "lib"))
    return os.path.join(proj, BI.NAME + ".kicad_pcb")


# ---------------------------------------------------------------- kicad-cli pcb render

def render(pcb, out, side="top", size=(1600, 900), quality="high", zoom=1.0, pan=None, rotate=None,
           perspective=False):
    args = ["pcb", "render", "-o", out, "-w", str(int(size[0])), "-h", str(int(size[1])), "--side", side,
            "--quality", quality, "--background", "transparent", "--zoom", "%.4f" % zoom]
    if pan:
        args += ["--pan", "%.5f,%.5f,%.5f" % tuple(pan)]
    if rotate:
        args += ["--rotate", rotate]
    if perspective:
        args.append("--perspective")
    t = time.time()
    kienv.run_cli(args + [pcb])
    print("   render %s (%s, %s, zoom %.2f): %.0f s" % (os.path.basename(out), side, quality, zoom, time.time() - t))
    return out


def _alpha(path):
    import numpy as np
    from PIL import Image
    return np.array(Image.open(path).convert("RGBA"))[:, :, 3] > 0


def _mode(vals):
    return collections.Counter(int(v) for v in vals).most_common(1)[0][0]


def edges(path):
    """The board's edges in a render, in pixels: the commonest first and last opaque pixel of each row and column,
    so connectors standing past the edge don't move them."""
    import numpy as np
    a = _alpha(path)
    rows = [r for r in a if r.any()]
    cols = [c for c in a.T if c.any()]
    if not rows:
        raise SystemExit("%s: empty render" % path)
    xl = _mode(np.argmax(r) for r in rows)
    xr = _mode(len(r) - np.argmax(r[::-1]) for r in rows)
    yt = _mode(np.argmax(c) for c in cols)
    yb = _mode(len(c) - np.argmax(c[::-1]) for c in cols)
    return xl, xr, yt, yb, a.shape[1], a.shape[0]


def calibrate(pcb, side, size, outline):
    """The camera at this image size: pixels per mm at zoom 1, the board point at the image's centre, and the mm one
    unit of --pan moves the picture (x right, y down, signed)."""
    X0, Y0, X1, Y1 = outline
    p0 = render(pcb, os.path.join(WORK, "cal_%s_0.png" % side), side, size, "basic", CAL_ZOOM)
    p1 = render(pcb, os.path.join(WORK, "cal_%s_1.png" % side), side, size, "basic", CAL_ZOOM, pan=(1, 1, 0))
    xl, xr, yt, yb, W, H = edges(p0)
    xl1, _, yt1, _, _, _ = edges(p1)
    s = (xr - xl) / (X1 - X0)
    sy = (yb - yt) / (Y1 - Y0)
    if abs(sy / s - 1) > 0.03:
        print("   calibration: x and y scales differ (%.3f, %.3f px/mm); using x" % (s, sy))
    mirror = side == "bottom"
    cx = (X1 - (W / 2 - xl) / s) if mirror else (X0 + (W / 2 - xl) / s)
    cy = Y0 + (H / 2 - yt) / s
    return dict(s1=s / CAL_ZOOM, W=W, H=H, cx=cx, cy=cy, ux=(xl1 - xl) / s, uy=(yt1 - yt) / s, mirror=mirror)


def flatten(path, out, crop=None, turn=0, margin=12):
    """Onto white; crop to (x0, y0, x1, y1) px, or to the opaque pixels plus a margin; turn by `turn` degrees."""
    from PIL import Image
    im = Image.open(path).convert("RGBA")
    if crop is None:
        bb = im.getchannel("A").getbbox()
        if bb:
            crop = (bb[0] - margin, bb[1] - margin, bb[2] + margin, bb[3] + margin)
    if crop:
        crop = tuple(int(round(v)) for v in crop)
        crop = (max(0, crop[0]), max(0, crop[1]), min(im.size[0], crop[2]), min(im.size[1], crop[3]))
        im = im.crop(crop)
    bg = Image.new("RGB", im.size, BG)
    bg.paste(im, (0, 0), im)
    if turn:
        bg = bg.rotate(turn, expand=True)
    bg.save(out, optimize=True)
    return out


def window(fig, parts):
    if "box" in fig:
        return tuple(fig["box"])
    refs = [r for r in fig["refs"] if r in parts]
    if not refs:
        raise SystemExit("%s: none of %s on the board" % (fig["name"], fig["refs"]))
    m = fig.get("margin", 5.0)          # one value, (x, y), or (left, top, right, bottom)
    m = [m] * 4 if not isinstance(m, (tuple, list)) else list(m) * 2 if len(m) == 2 else list(m)
    xs = [parts[r][0] for r in refs]
    ys = [parts[r][1] for r in refs]
    return (min(xs) - m[0], min(ys) - m[1], max(xs) + m[2], max(ys) + m[3])


def do_closeup(fig, pcb, geo, cal_cache, quality, out):
    outline, parts = geo
    side = fig.get("side", "top")
    size = tuple(fig.get("size", (1800, 1400)))
    key = (pcb, side, size)
    if key not in cal_cache:
        cal_cache[key] = calibrate(pcb, side, size, outline)
    c = cal_cache[key]
    x0, y0, x1, y1 = window(fig, parts)
    bw, bh = x1 - x0, y1 - y0
    zoom = 0.97 * min(c["W"] / (bw * c["s1"]), c["H"] / (bh * c["s1"]))
    bx, by = (x0 + x1) / 2, (y0 + y1) / 2
    d = -1.0 if c["mirror"] else 1.0
    # the picture must move by -(offset of the window's centre from the image's) in each direction
    pan = (-(bx - c["cx"]) * d / c["ux"], -(by - c["cy"]) / c["uy"], 0.0)
    raw = render(pcb, os.path.join(WORK, fig["name"] + "_raw.png"), side, size, quality, zoom, pan=pan)
    k = c["s1"] * zoom
    W, H = c["W"], c["H"]
    crop = (W / 2 - bw / 2 * k, H / 2 - bh / 2 * k, W / 2 + bw / 2 * k, H / 2 + bh / 2 * k)
    return flatten(raw, out, crop=crop, turn=fig.get("turn", 0))


def do_render(fig, pcb, quality, out):
    raw = render(pcb, os.path.join(WORK, fig["name"] + "_raw.png"), fig.get("side", "top"),
                 fig.get("size", (1600, 900)), quality, fig.get("zoom", 1.0), rotate=fig.get("rotate"),
                 perspective=fig.get("perspective", False))
    return flatten(raw, out, turn=fig.get("turn", 0))


# ---------------------------------------------------------------- schematic excerpts

def sheet_symbols(sheet):
    s = open(os.path.join(BI.HW, sheet)).read()
    out = {}
    for m in re.finditer(r'\(symbol \(lib_id "[^"]+"\) \(at ([-\d.]+) ([-\d.]+)', s):
        r = re.search(r'\(property "Reference" "([^"]+)"', s[m.end():m.end() + 800])
        if r:
            out[r.group(1)] = (float(m.group(1)), float(m.group(2)), "F")
    return out


def sch_pdf():
    pdf = os.path.join(WORK, "schematic.pdf")
    if not os.path.exists(pdf) or os.path.getmtime(pdf) < max(
            os.path.getmtime(p) for p in [os.path.join(BI.HW, f) for f in os.listdir(BI.HW) if f.endswith(".kicad_sch")]):
        kienv.run_cli(["sch", "export", "pdf", "-o", pdf, BI.SCH])
    return pdf


def pdf_page(pdf, sheet):
    """The PDF page whose title block names the sheet's file and no other (the root page names them all)."""
    n = int(re.search(r"Pages:\s+(\d+)", subprocess.run(["pdfinfo", pdf], capture_output=True, text=True).stdout).group(1))
    for p in range(1, n + 1):
        t = subprocess.run(["pdftotext", "-f", str(p), "-l", str(p), pdf, "-"], capture_output=True, text=True).stdout
        if set(re.findall(r"[\w.-]+\.kicad_sch", t)) == {sheet}:
            return p
    raise SystemExit("%s: no page of %s names it" % (sheet, pdf))


def do_sch(fig, out, dpi=200):
    pdf = sch_pdf()
    page = pdf_page(pdf, fig["sheet"])
    x0, y0, x1, y1 = window(fig, sheet_symbols(fig["sheet"]))
    k = dpi / 25.4
    base = os.path.join(WORK, fig["name"] + "_raw")
    subprocess.run(["pdftoppm", "-r", str(dpi), "-f", str(page), "-l", str(page), "-x", str(int(x0 * k)),
                    "-y", str(int(y0 * k)), "-W", str(int((x1 - x0) * k)), "-H", str(int((y1 - y0) * k)), "-png",
                    "-singlefile", pdf, base], check=True)
    return flatten(base + ".png", out, crop=(0, 0, 10 ** 6, 10 ** 6), turn=fig.get("turn", 0))


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--board", help="the .kicad_pcb to render (default: CONFIG's first that exists)")
    ap.add_argument("--only", help="kinds, comma separated: render, closeup, sch")
    ap.add_argument("--fig", help="figure names, comma separated")
    ap.add_argument("--quality", default="high", choices=["high", "basic"])
    ap.add_argument("--cores", type=int, default=2)
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args()
    if BI.NAME not in CONFIG:
        raise SystemExit("no CONFIG entry for %s" % BI.NAME)
    cfg = CONFIG[BI.NAME]
    figs = cfg["figs"]
    if a.only:
        figs = [f for f in figs if f["kind"] in a.only.split(",")]
    if a.fig:
        figs = [f for f in figs if f["name"] in a.fig.split(",")]
    board = a.board or next((os.path.join(ROOT, b) for b in cfg["boards"] if os.path.exists(os.path.join(ROOT, b))),
                            None)
    if a.list:
        print("board:", board)
        for f in figs:
            print("  %-22s %-8s %s" % (f["name"], f["kind"], {k: v for k, v in f.items() if k not in ("name", "kind")}))
        return
    if board is None and any(f["kind"] != "sch" for f in figs):
        raise SystemExit("no board: give --board")
    cpus = sorted(os.sched_getaffinity(0))[:max(1, a.cores)]
    os.sched_setaffinity(0, cpus)
    os.nice(10)
    os.makedirs(WORK, exist_ok=True)
    out_dir = os.path.join(ROOT, cfg["out"])
    os.makedirs(out_dir, exist_ok=True)
    staged, geos, cal = {}, {}, {}
    print("readme_figures: %s, %d figures, CPUs %s" % (BI.NAME, len(figs), cpus))
    for f in figs:
        out = os.path.join(out_dir, f["name"] + ".png")
        if f["kind"] == "sch":
            do_sch(f, out)
        else:
            src = os.path.join(ROOT, f["board"]) if f.get("board") and not a.board else board
            if not os.path.exists(src):
                print("   %s: skipped, no board %s" % (f["name"], src))
                continue
            if src not in staged:
                staged[src] = stage(src, len(staged))
                geos[src] = board_geometry(src)
            if f["kind"] == "render":
                do_render(f, staged[src], a.quality, out)
            elif f["kind"] == "closeup":
                do_closeup(f, staged[src], geos[src], cal, a.quality, out)
            else:
                raise SystemExit("%s: unknown kind %s" % (f["name"], f["kind"]))
        print("%s  (%s)" % (os.path.relpath(out, ROOT), f["kind"]))


if __name__ == "__main__":
    main()
