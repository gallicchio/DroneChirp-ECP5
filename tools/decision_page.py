#!/usr/bin/env python3
"""The GNSS stop-band decision page (docs/decision/): its data, a copy that opens straight from disk, and a PNG of
every chart.

    python3 tools/decision_page.py

- docs/decision/index.html: the page itself (source of truth; hosted, it loads data.json beside it).
- docs/decision/data.json: build/decision_scenarios.json reduced (tools/decision_page_data.py).
- docs/decision/GNSS_stop_band_choice.html: the page with its data inlined; open it in any browser from the file.
- docs/decision/png/*.png: each block rendered on its own by headless Chromium (light theme), for the repo and for
  reading without a browser.
"""
import json, os, shutil, socket, subprocess, sys, threading, http.server, functools
from PIL import Image, ImageChops

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOC = os.path.join(ROOT, "docs", "decision")
PNG = os.path.join(DOC, "png")
VIEWS = [  # (file, hash, window height)
    ("a1_rowA_chains.png", "A.soloI", 1500),
    ("a2_rowB_chains.png", "B.soloI", 1500),
    ("a3_rowC_chains.png", "C.soloI", 1600),
    ("a4_rowD_chains.png", "D.soloI", 1500),
    ("a5_rowCD_L2L5_chains.png", "L25.soloI", 1400),
    ("a6_rowC_chains_full.png", "C.full.soloI", 1600),
    ("a7_consigned_parts.png", "soloK", 1500),
    ("a8_consignment_logistics.png", "soloG", 700),
    ("01_options_table.png", "soloT", 1100),
    ("02_near_stop_Lband_S1.png", "lband.S1.soloA", 900),
    ("03_near_stop_Lband_S3.png", "lband.S3.soloA", 900),
    ("04_near_stop_Lband_S4.png", "lband.S4.soloA", 900),
    ("05_near_stop_Lband_S5.png", "lband.S5.soloA", 900),
    ("06_near_stop_broadband_S1.png", "broad.S1.soloA", 900),
    ("07_near_stop_broadband_S5.png", "broad.S5.soloA", 900),
    ("08_phase_spread_Lband.png", "lband.S1.soloP", 600),
    ("09_every_band_S1.png", "S1.soloM", 1000),
    ("10_every_band_S5.png", "S5.soloM", 1000),
    ("11_who_uses_which_band.png", "soloC", 1400),
    ("12_options_compared.png", "soloO", 1500),
    ("13_recommendation.png", "soloR", 900),
    ("00_whole_page.png", "", 7600),
]


def chromium():
    for c in ("chromium-browser", "chromium", "google-chrome"):
        p = shutil.which(c)
        if p:
            return p
    raise SystemExit("decision page: no Chromium for the PNGs")


def trim(path, pad=24):
    im = Image.open(path).convert("RGB")
    bg = Image.new("RGB", im.size, im.getpixel((im.width - 2, im.height - 2)))
    box = ImageChops.difference(im, bg).getbbox()
    if box:
        im.crop((max(0, box[0] - pad), max(0, box[1] - pad), min(im.width, box[2] + pad), min(im.height, box[3] + pad))).save(path)


def main():
    subprocess.run([sys.executable, os.path.join(ROOT, "tools", "decision_page_data.py"), os.path.join(DOC, "data.json")], check=True)
    page = open(os.path.join(DOC, "index.html")).read()
    # figures from the repo, inlined (@@IMG:path@@), so the page stays one file
    import base64, re as _re
    page = _re.sub(r"@@IMG:([^@]+)@@", lambda mm: "data:image/png;base64," + base64.b64encode(open(os.path.join(ROOT, mm.group(1)), "rb").read()).decode(), page)
    data = open(os.path.join(DOC, "data.json")).read()
    head = ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">'
            '<style>:root{color-scheme:light}body{margin:0}img{max-width:100%}[hidden]{display:none!important}</style>'
            '</head><body>')
    open(os.path.join(DOC, "GNSS_stop_band_choice.html"), "w").write(
        head + "<script>window.DECISION_DATA=" + data + ";</script>\n" + page + "\n</body></html>\n")
    # the PNGs: serve docs/decision on a free local port, one headless screenshot per view
    os.makedirs(PNG, exist_ok=True)
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    handler = functools.partial(Quiet, directory=DOC)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        exe = chromium()
        for name, h, height in VIEWS:
            out = os.path.join(PNG, name)
            url = "http://127.0.0.1:%d/GNSS_stop_band_choice.html%s" % (port, ("#" + h) if h else "")
            subprocess.run([exe, "--headless=new", "--disable-gpu", "--no-sandbox", "--hide-scrollbars", "--force-device-scale-factor=1.5",
                            "--virtual-time-budget=6000", "--window-size=1200,%d" % height, "--screenshot=" + out, url],
                           capture_output=True, timeout=120)
            if os.path.exists(out):
                trim(out)
                print("   %s" % os.path.relpath(out, ROOT))
            else:
                print("   FAILED %s" % name)
    finally:
        srv.shutdown()
    print("decision page: docs/decision/GNSS_stop_band_choice.html and %d PNGs" % len(VIEWS))


if __name__ == "__main__":
    main()
