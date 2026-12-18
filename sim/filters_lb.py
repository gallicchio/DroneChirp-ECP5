#!/usr/bin/env python3
"""filters_lb.py - the switched low band (10-250 MHz) of each channel, and what the switches do to both bands.

Each channel's filter becomes two filters between two pSemi PE4259 SPDT switches (Jason's choice, 2026-11-22):

    balun pin 1 -> SW1 RFC
                   SW1 RF2 -> the high-band ladder of filters.py (C1 ... C12, its stubs moved out) -> SW2 RF2
                   SW1 RF1 -> the low-band ladder designed here                                    -> SW2 RF1
                   SW2 RFC -> the 4 printed stubs of filters.py (shared) -> 470 ohm detector tap -> PE43711 ...

The low band is for global 21-cm and low-frequency experiments: ALBATROS (1.2-125 MHz, science below 30 MHz),
MIST (25-105), PRIZM (30-200), EDGES (50-200), REACH (50-170), SARAS (43-88).  Its masks, through both switches and
the stubs:

  pass      10-250 MHz (10 MHz is the PE4259's rated minimum)
  reject    the AM broadcast band and below (0.53-1.7 MHz) by >= 30 dB, and as much more below 3 MHz as the parts give
  reject    290 MHz-3 GHz by >= 40 dB: the 1-bit pattern puts energy everywhere, and 300-1500 MHz would be junk here
  report    3-8 GHz (no mask: the PE4259 is rated to 3 GHz; the shared stubs clean it)

Topology: a 5th-order high-pass ladder (series C, shunt L) and a 7th-order elliptic low-pass ladder in its
minimum-capacitor form (series L; shunt series-L-C resonators at the three zeros; section 3 says why not filters.py's
form), fitted with the parts' parasitics and the switches in the loop, snapped to JLCPCB codes with >= 1000 in stock,
then checked across tolerances (Monte Carlo) and temperature.  The same script checks the high band through the
switches with the stubs moved behind SW2 and refits it if it has lost ground (build/filter_hb_switched.json).

The PE4259 is modelled from pSemi's de-embedded S-parameters (100 kHz-6 GHz; fetched into datasheets/pe4259_sparams/,
which git ignores) and its data sheet's RFC-to-off-port isolation (DOC-03694-5.01 figure 5); see section 1.  Its two
arms are mirror images in those data, so which RF port carries which band (the schematic sets it per channel, by
layout) does not change anything here.

Writes build/filter_lb_values.json (the stock table), build/filter_lb_design.json (filter_design.json's format, plus
"ladder", the topology in order for the schematic), build/filter_hb_switched.json and sim/low_band_s21.png;
sim/bias_lb.py reads filter_lb_design.json for its level budget.  The design and its numbers: sim/LOW_BAND.md.

    ~/.local/micromamba/envs/em/bin/python sim/filters_lb.py          (any python3 with numpy, scipy, matplotlib)
    ... sim/filters_lb.py --stock     re-read JLCPCB's stock into build/filter_lb_values.json first
    ... sim/filters_lb.py --quick     fewer restarts and Monte Carlo trials
"""
import argparse
import json
import math
import os
import re
import sys

import numpy as np
from scipy import optimize

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import rfparts as rp  # noqa: E402
import filters as hb  # noqa: E402   the high band: its ladder, stubs, stock table and tolerances

BUILD = os.path.join(ROOT, "build")

# ---- frequency grid: fine around the low-pass edge, where the elliptic's zeros are narrow ------------------------
F = np.unique(np.concatenate([np.geomspace(0.5e6, 10e6, 41), np.linspace(10e6, 400e6, 391),
                              np.linspace(400e6, 2.0e9, 321), np.linspace(1560e6, 1590e6, 31),
                              np.linspace(2.0e9, 8.0e9, 301)]))    # filters.py's 5 and 20 MHz steps above 400 MHz
MIN_STOCK = hb.MIN_STOCK          # 1000: JLCPCB's minimum buys

# ---- the board -------------------------------------------------------------------------------------------------------
C_NODE = hb.C_NODE                # 0.15 pF of pads at each ladder node
L_VIA = hb.L_VIA                  # 0.15 nH: each shunt part's ground via
ER_EFF = hb.ER_EFF                # 3.3, microstrip on 0.21 mm of 7628
LINE_SW_FILTER_MM = 1.0           # each switch's RF1 / RF2 pin to its ladder
LINE_BALUN_SW1_MM = 1.5           # balun pin 1 to SW1 RFC
LINE_SW2_STUB_MM = 1.5            # SW2 RFC to the first stub (with the switch's own leads: the 2-3 mm of the brief)
C_PAD_SW = 0.05e-12               # each SC-70 pin's pad over L2 at 0.21 mm, beyond what the data sheet's 0.7 mm
                                  # evaluation board already had in its curves (an estimate)


# =====================================================================================================================
# 1. The PE4259
# =====================================================================================================================
# pSemi's de-embedded S-parameters (psemi.com/pdf/zip/PE4259_de_embed_S2P.zip, 2006: 100 kHz-6 GHz in 30 MHz steps,
# the evaluation board removed) are the model: three 2-ports, each measured with the third port terminated in 50 ohm,
# which is what a 3-port S-matrix's entries are.
#   PE4259_RFC_RF1_de_embed.s2p   RFC-RF1, RF1 enabled          (the on path)
#   PE4259_RFC_RF2_de_embed.s2p   RFC-RF2, RF2 enabled
#   PE4259_RF1_RF2_de_embed.s2p   RF1-RF2, RF1 enabled, RFC terminated: the output-to-output isolation, and S22 =
#                                 the OFF port's reflection: 0.79 at 180 deg, a 6 ohm shunt (+ ~1 nH) to ground.  The
#                                 off port is a short, not an open: the switch has shunt FETs on its arms.
# Not measured: RFC to the off port.  The data sheet's figure 5 gives its magnitude (30 dB at 1 GHz, 6 dB less than
# RF1-RF2's); its phase is taken from RF1-RF2's, and above 3 GHz the 3 GHz ratio is kept.  Above 6 GHz every entry is
# held at its 6 GHz value (an extrapolation: the switch is already 10 dB down there).
SP_DIR = os.path.join(ROOT, "datasheets", "pe4259_sparams")
SP_URL = "https://psemi.com/pdf/zip/PE4259_de_embed_S2P.zip"
ISO_IO_DS = [(10, 72), (100, 57), (250, 46), (500, 37.5), (750, 33), (1000, 30), (1500, 25.5), (2000, 21),
             (2500, 17.5), (3000, 14)]           # data sheet figure 5 (25 C, VDD 3 V), MHz and dB
SW = dict(il_db=0.0, ph_deg=0.0, iso_db=0.0)     # perturbations of the measured part: extra loss, phase, isolation
C_PAD_SW = 0.08e-12                              # each SC-70 pin's pad over L2 at 0.21 mm (the S2P are de-embedded)


def fetch_sparams():
    if os.path.exists(os.path.join(SP_DIR, "PE4259_RFC_RF1_de_embed.s2p")):
        return
    import io
    import urllib.request
    import zipfile
    os.makedirs(SP_DIR, exist_ok=True)
    # a plain client: never a browser's identity (house rule), and no project or person in it (tools/jlc_api.py's)
    req = urllib.request.Request(SP_URL, headers={"User-Agent": "kicad-release-tooling/1.0 (Python-urllib)", "Accept": "*/*"})
    try:
        data = urllib.request.urlopen(req, timeout=60).read()
    except Exception as e:
        sys.exit("cannot fetch %s (%s): download it by hand and unzip it into %s" % (SP_URL, e, SP_DIR))
    zipfile.ZipFile(io.BytesIO(data)).extractall(SP_DIR)
    print("fetched %s into %s" % (SP_URL, SP_DIR))


def _read_s2p(name):
    rows = [ln.split() for ln in open(os.path.join(SP_DIR, name)) if ln.strip() and ln.strip()[0] not in "!#"]
    a = np.array(rows, float)
    return a[:, 0], [a[:, 1 + 2 * k] * np.exp(1j * np.radians(a[:, 2 + 2 * k])) for k in range(4)]


_SP = {}


def _interp(f, fm, x):
    """Log-magnitude and unwrapped phase, linear in frequency; held beyond the measured range."""
    mag = np.interp(f, fm, np.log(np.abs(x)))
    ph = np.interp(f, fm, np.unwrap(np.angle(x)))
    return np.exp(mag + 1j * ph)


def sw_s3(f, on, p=None):
    """3-port S-matrix (F, 3, 3) of one PE4259 at its pins [RFC, RF1, RF2] with arm `on` enabled, from the measured
    files (the two arms taken as mirror images for the entries measured on one side only)."""
    p = p or SW
    if not _SP:
        fetch_sparams()
        fm, on1 = _read_s2p("PE4259_RFC_RF1_de_embed.s2p")
        _, on2 = _read_s2p("PE4259_RFC_RF2_de_embed.s2p")
        _, oo = _read_s2p("PE4259_RF1_RF2_de_embed.s2p")
        _SP.update(fm=fm, on1=on1, on2=on2, oo=oo)
    fm = _SP["fm"]
    onp = _SP["on1"] if on == 1 else _SP["on2"]
    oo = _SP["oo"]
    iso_ds = np.interp(np.minimum(f, 3e9), [a * 1e6 for a, _ in ISO_IO_DS], [b for _, b in ISO_IO_DS])
    iso_oo = -rp.db(_interp(np.minimum(f, 3e9), fm, oo[1]))
    k_io = 10 ** ((iso_oo - iso_ds) / 20)                          # RFC-off port against RF1-RF2
    g_on = 10 ** (-p["il_db"] / 20) * np.exp(1j * np.radians(p["ph_deg"]))
    g_iso = 10 ** (-p["iso_db"] / 20)
    off = 2 if on == 1 else 1
    S = np.zeros((len(f), 3, 3), complex)
    S[:, 0, 0] = _interp(f, fm, onp[0])
    S[:, on, on] = _interp(f, fm, onp[3])
    S[:, on, 0] = _interp(f, fm, onp[1]) * g_on
    S[:, 0, on] = _interp(f, fm, onp[2]) * g_on
    S[:, off, off] = _interp(f, fm, oo[3])
    S[:, off, on] = _interp(f, fm, oo[1]) * g_iso
    S[:, on, off] = _interp(f, fm, oo[2]) * g_iso
    S[:, off, 0] = S[:, off, on] * k_io
    S[:, 0, off] = S[:, on, off] * k_io
    # pieced together from three measurements (one of them the data sheet's eval-board figure), the matrix is up to
    # 4 % active between 3 and 6 GHz: scale it back to passive there (at most 0.17 dB), or a resonance could feed on it
    sv = np.linalg.svd(S, compute_uv=False)[:, 0]
    return S / np.maximum(sv, 1.0)[:, None, None]


def _y_add(Y, a, b, y):
    """Add a branch of admittance y (array over frequency) between nodes a and b (-1 = ground)."""
    if a >= 0:
        Y[:, a, a] += y
    if b >= 0:
        Y[:, b, b] += y
    if a >= 0 and b >= 0:
        Y[:, a, b] -= y
        Y[:, b, a] -= y


def _reduce(Y, keep):
    """Kron reduction of a nodal admittance matrix (F, N, N) to the nodes in keep."""
    n = Y.shape[1]
    drop = [i for i in range(n) if i not in keep]
    if not drop:
        return Y[:, keep][:, :, keep]
    Ykk = Y[:, keep][:, :, keep]
    Ykd = Y[:, keep][:, :, drop]
    Ydk = Y[:, drop][:, :, keep]
    Ydd = Y[:, drop][:, :, drop]
    return Ykk - Ykd @ np.linalg.solve(Ydd, Ydk)


def s_to_y(S, z0=50.0):
    I = np.eye(S.shape[1])[None]
    return (I - S) @ np.linalg.inv(I + S) / z0


def y_to_s(Y, z0=50.0):
    n = Y.shape[1]
    I = np.eye(n)[None]
    return (I - z0 * Y) @ np.linalg.inv(I + z0 * Y)


_SW_CACHE = {}


def sw_y3(w, p, on, c_pad=C_PAD_SW):
    """Y-matrix (F, 3, 3) of one switch with its pads, remembered: the optimiser asks for it thousands of times."""
    p = p or SW
    key = (tuple(sorted(p.items())), on, c_pad, len(w), float(w[0]), float(w[-1]))
    if key not in _SW_CACHE:
        if len(_SW_CACHE) > 64:
            _SW_CACHE.clear()
        Y = s_to_y(sw_s3(w / (2 * np.pi), on, p))
        for k in range(3):
            Y[:, k, k] += 1j * w * c_pad
        _SW_CACHE[key] = Y
    return _SW_CACHE[key]


def sw_curves(p, f_mhz):
    """The switch alone (no pads), RF1 enabled: insertion loss, RFC return loss, both isolations, in dB."""
    S = sw_s3(np.asarray(f_mhz, float) * 1e6, 1, p)
    d = lambda x: -rp.db(x)
    return dict(il=d(S[:, 1, 0]), rl=d(S[:, 0, 0]), iso_io=d(S[:, 2, 0]), iso_oo=d(S[:, 2, 1]))


# =====================================================================================================================
# 2. Parts: what JLCPCB stocks for the low band, and models of each family
# =====================================================================================================================
STOCK_LB = os.path.join(BUILD, "filter_lb_values.json")
FAMILIES = {   # family: (kind, size, ESL or None)
    "GJM1555C1H": ("C", "0402", 0.30e-9),       # Murata C0G, +-0.05 pF below 10 pF (high-Q series)
    "GRM1555C1H": ("C", "0402", 0.30e-9),       # Murata C0G, +-1 % / +-2 % from 10 pF up
    "LQW15AN": ("L", "0402", None),             # Murata wire-wound, ceramic core (the high band's inductors)
    "LQW18AN": ("L", "0603", None),             # Murata wire-wound, ceramic core, +-2 %: Q 34 min at 150 MHz (R10)
    "LQW18CN": ("L", "0603", None),             # Murata wire-wound, thick wire: 0.1-0.5 ohm where LQW18AN has 1-7
}


def _murata_value(code, kind):
    """'1R0' -> 1.0, '331' -> 330 (pF); 'R10' -> 100, '47N' -> 47, '2N2' -> 2.2 (nH)."""
    if kind == "C":
        return float(code.replace("R", ".")) if "R" in code else int(code[:2]) * 10 ** int(code[2])
    if "N" in code:
        return float(code.replace("N", ".")) if not code.endswith("N") else float(code[:-1])
    return float("0" + code.replace("R", ".")) * 1000 if code.startswith("R") else float(code.replace("R", ".")) * 1000


def refresh_stock():
    """Sweep JLCPCB for the five families (tools/jlc_api.py, cached a day) into build/filter_lb_values.json:
    {"L"|"C": {"family|value|tol": [stock, mpn, lcsc, family, dcr_ohm]}}, the most-stocked code of each."""
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import jlc_api
    out = {"L": {}, "C": {}, "fetched": None}
    for fam, (kind, size, _) in FAMILIES.items():
        rows, ts, total = jlc_api.sweep(fam, page_size=500, max_pages=10, stockFlag=True)
        out["fetched"] = out["fetched"] or ts
        for r in rows:
            mpn = r.get("componentModelEn") or ""
            m = re.match(fam + r"([0-9RN]{3})([A-Z])", mpn)
            if not m:
                continue
            try:
                v = _murata_value(m.group(1), kind)
            except ValueError:
                continue
            desc = r.get("describe") or ""
            dm = re.search(r"([\d.]+)\s*(m?)Ω", desc)
            dcr = (float(dm.group(1)) * (1e-3 if dm.group(2) else 1.0)) if dm else None
            key = "%s|%g|%s" % (fam, v, m.group(2))
            stock = int(r.get("stockCount") or 0)
            if key not in out[kind] or stock > out[kind][key][0]:
                out[kind][key] = [stock, mpn, r["componentCode"], fam, dcr]
    os.makedirs(BUILD, exist_ok=True)
    json.dump(out, open(STOCK_LB, "w"), indent=0)
    print("stock: %d inductor and %d capacitor codes into %s (%s)" % (len(out["L"]), len(out["C"]), STOCK_LB, out["fetched"]))


_STOCK = []


def stocked_lb():
    if _STOCK:
        return _STOCK[0]
    d = json.load(open(STOCK_LB))
    out = []
    for kind in ("L", "C"):
        for key, (stock, mpn, code, fam, dcr) in d[kind].items():
            _, v, t = key.split("|")
            v = float(v) * (1e-9 if kind == "L" else 1e-12)
            out.append(dict(kind=kind, value=v, tol=t, mpn=mpn, lcsc=code, stock=stock, fam=fam, dcr=dcr))
    _STOCK.append(out)
    return out


def tol_of(kind, v, t):
    return hb.tol_of(kind, v, t)


# --- inductor models -------------------------------------------------------------------------------------------------
CP = {"LQW18AN": 0.085e-12,     # from Murata's minimum self-resonances: R10 1.8 GHz, R15 1.4 GHz, R39 0.8 GHz
      "LQW18CN": 0.20e-12}      # R16 0.9 GHz (JLCPCB's listing); an estimate for the larger values
Q_AC = {"LQW18AN": [(1e7, 60), (1e8, 45), (1.5e8, 45), (3e8, 55), (1e9, 75), (3e9, 60)],   # fitted so that with
        "LQW18CN": [(1e7, 60), (1e8, 50), (3e8, 45), (1e9, 35), (3e9, 30)]}                  # the DCR, R10 reads Q 34
DCR_DEFAULT = {"LQW18AN": lambda l: 0.68 * (l / 100e-9) ** 1.25,                            # at 150 MHz (chart 2017/06)
               "LQW18CN": lambda l: 0.5 * (l / 650e-9)}


class WireWound:
    """L in series with R(f) = DCR + wL/Q_ac(f), across Cp (self-resonance); generic 0402 parts use filters.py's."""

    def __init__(self, l, fam, dcr=None):
        self.l, self.fam = l, fam
        self.dcr = dcr if dcr else DCR_DEFAULT[fam](l)
        self.cp = CP[fam]
        pts = sorted(Q_AC[fam])
        self.qf = np.log([a for a, _ in pts])
        self.qv = np.log([b for _, b in pts])

    def z(self, f, scale=1.0):
        w = 2 * np.pi * np.maximum(f, 1.0)
        l = self.l * scale
        q_ac = np.exp(np.interp(np.log(np.maximum(f, 1.0)), self.qf, self.qv))
        zl = 1j * w * l + self.dcr + w * l / q_ac
        return 1.0 / (1.0 / zl + 1j * w * self.cp)


def inductor(l, fam, dcr=None):
    if fam == "LQW15AN":
        return hb.generic_inductor(l)
    return WireWound(l, fam, dcr)


# =====================================================================================================================
# 3. The ladders
# =====================================================================================================================
# The low band: the same 5th-order high-pass, then a 7th-order elliptic low-pass in its MINIMUM-CAPACITOR form (series
# L; shunt series-L-C resonators at the three zeros).  The minimum-inductor form that filters.py uses was tried first:
# its trap capacitors are 8-13 pF here, and above 2 GHz they and the shunt capacitors' mounted inductance make a
# high-pass, so 3-8 GHz came back at -5 dB.  In this form the series inductors are a few tenths of a pF above their
# self-resonance and the shunt resonators' capacitors do not reach the line except through their inductors.
LB_NAMES = ["C1", "L2", "C3", "L4", "C5", "L6", "L7", "C7", "L8", "L9", "C9", "L10", "L11", "C11", "L12"]
LB_FAM = {"C1": "GRM1555C1H", "L2": "LQW18CN", "C3": "GRM1555C1H", "L4": "LQW18CN", "C5": "GRM1555C1H",
          "L6": "LQW18AN", "L7": "LQW18AN", "C7": "C0402", "L8": "LQW18AN", "L9": "LQW18AN", "C9": "C0402",
          "L10": "LQW18AN", "L11": "LQW18AN", "C11": "C0402", "L12": "LQW18AN"}  # C0402: GJM below 10 pF, GRM above
LB_BOUNDS = {"C1": (47e-12, 1000e-12), "L2": (100e-9, 650e-9), "C3": (47e-12, 1000e-12), "L4": (100e-9, 650e-9),
             "C5": (47e-12, 1000e-12)}
for _n in ("L6", "L8", "L10", "L12"):
    LB_BOUNDS[_n] = (5e-9, 100e-9)
for _n in ("L7", "L9", "L11"):
    LB_BOUNDS[_n] = (2.2e-9, 82e-9)
for _n in ("C7", "C9", "C11"):
    LB_BOUNDS[_n] = (1.0e-12, 82e-12)


def ladder(f, names, vals, models, scales=None, c_node=C_NODE, l_via=L_VIA):
    """ABCD of a 15-element ladder.  models[i](v) returns a part with .z(f); shunt parts reach ground through l_via;
    each node carries c_node of pads.  No stubs: they sit behind SW2 now.
      filters.py's shape (names = hb.NAMES): C1 s, L2 sh, C3 s, L4 sh, C5 s, C6 sh, (L7||C7) s, C8 sh, (L9||C9) s,
          C10 sh, (L11||C11) s, C12 sh
      the low band's (names = LB_NAMES): C1 s, L2 sh, C3 s, L4 sh, C5 s, L6 s, (L7+C7) sh, L8 s, (L9+C9) sh, L10 s,
          (L11+C11) sh, L12 s"""
    if scales is None:
        scales = np.ones(len(vals))
    w = 2 * np.pi * f
    z = [models[i](vals[i] * scales[i]).z(f) for i in range(len(names))]
    sh = lambda i: rp.shunt(1.0 / (z[i] + 1j * w * l_via))
    node = rp.shunt(1j * w * c_node)
    hp = [rp.series(z[0]), node, sh(1), rp.series(z[2]), node, sh(3), rp.series(z[4]), node]
    if names[5] == "L6":
        res = lambda a, b: rp.shunt(1.0 / (z[a] + z[b] + 1j * w * l_via))
        return rp.cascade(*hp, rp.series(z[5]), node, res(6, 7), rp.series(z[8]), node, res(9, 10), rp.series(z[11]),
                          node, res(12, 13), rp.series(z[14]), node)
    trap = lambda a, b: rp.series(1.0 / (1.0 / z[a] + 1.0 / z[b]))
    return rp.cascade(*hp, sh(5), trap(6, 7), node, sh(8), trap(9, 10), node, sh(11), trap(12, 13), node, sh(14))


def hb_models(dcr=None):
    """The high band's parts exactly as filters.py models them (generic 0402 wire-wound, 0402 C0G)."""
    return [(lambda v: hb.generic_inductor(v)) if n[0] == "L" else (lambda v: rp.Capacitor(v)) for n in hb.NAMES]


def lb_models(fitted=None):
    out = []
    for i, n in enumerate(LB_NAMES):
        if n[0] == "C":
            out.append(lambda v: rp.Capacitor(v))
        else:
            fam = LB_FAM[n]
            dcr = fitted[i].get("dcr") if fitted else None
            out.append(lambda v, fam=fam, dcr=dcr: inductor(v, fam, dcr))
    return out


def abcd_to_y(m):
    a, b, c, d = m[0, 0], m[0, 1], m[1, 0], m[1, 1]
    Y = np.empty((len(a), 2, 2), complex)
    Y[:, 0, 0] = d / b
    Y[:, 0, 1] = -(a * d - b * c) / b
    Y[:, 1, 0] = -1 / b
    Y[:, 1, 1] = a / b
    return Y


def y_to_abcd(Y):
    y11, y12, y21, y22 = Y[:, 0, 0], Y[:, 0, 1], Y[:, 1, 0], Y[:, 1, 1]
    dy = y11 * y22 - y12 * y21
    return np.array([[-y22 / y21, -1 / y21], [-dy / y21, -y11 / y21]])


def line(f, mm, er_scale=1.0):
    return rp.tline(f, 50.0, mm * 1e-3, ER_EFF * er_scale)


# =====================================================================================================================
# 4. The switched filter: SW1, both ladders, SW2, the shared stubs
# =====================================================================================================================
HB_PORT, LB_PORT = 2, 1      # the high band on RF2 (CTRL low: the power-up default with CTRL pulled down), the low on RF1


def composite(f, band, hb_abcd, lb_abcd, sw1=None, sw2=None, er_scale=1.0, stubs=True, drop_other=False):
    """ABCD of balun pin 1 -> line -> SW1 -> {HB ladder on RF2, LB ladder on RF1} -> SW2 -> line -> the stubs.
    band "hb" or "lb" sets both switches.  drop_other removes the unselected ladder (its switch ports left open):
    the difference to the full circuit is what the other path does (leakage around it and its loading)."""
    w = 2 * np.pi * f
    sw1 = sw1 or SW
    sw2 = sw2 or SW
    on = HB_PORT if band == "hb" else LB_PORT
    nf = len(f)
    # nodes: 0 SW1 RFC, 1 SW1 RF1, 2 SW1 RF2, 3 SW2 RF1, 4 SW2 RF2, 5 SW2 RFC
    Y = np.zeros((nf, 6, 6), complex)
    Y[:, :3, :3] += sw_y3(w, sw1, on)         # SW1's pins [RFC, RF1, RF2] are nodes 0, 1, 2
    s2 = sw_y3(w, sw2, on)                    # pins [RFC, RF1, RF2] -> nodes [5, 3, 4]
    idx = [5, 3, 4]
    for i in range(3):
        for j in range(3):
            Y[:, idx[i], idx[j]] += s2[:, i, j]
    lw = lambda m: rp.cascade(line(f, LINE_SW_FILTER_MM, er_scale), m, line(f, LINE_SW_FILTER_MM, er_scale))
    for port, m, sel in ((HB_PORT, hb_abcd, "hb"), (LB_PORT, lb_abcd, "lb")):
        if drop_other and sel != band:
            continue
        y2 = abcd_to_y(lw(m))
        a, b = port, 2 + port                 # SW1 RFk -> SW2 RFk
        Y[:, a, a] += y2[:, 0, 0]
        Y[:, a, b] += y2[:, 0, 1]
        Y[:, b, a] += y2[:, 1, 0]
        Y[:, b, b] += y2[:, 1, 1]
    # an open switch port with nothing on it would leave a floating node: tie it down with a femtofarad
    Y[:, range(6), range(6)] += 1j * w[:, None] * 1e-15
    m = y_to_abcd(_reduce(Y, [0, 5]))
    tail = [line(f, LINE_SW2_STUB_MM, er_scale)] + (hb.stubs(f, er_scale) if stubs else [])
    return rp.cascade(line(f, LINE_BALUN_SW1_MM, er_scale), m, *tail)


def s_of(m):
    s11, s21, _, s22 = rp.s_params(m)
    return s11, s21, s22


# =====================================================================================================================
# 5. Low-band design
# =====================================================================================================================
def lb_masks():
    """(band, kind, target dB) for the optimiser: the asked-for limits less margins for the tolerances."""
    return [
        ((10e6, 240e6), "pass", -1.3),           # both switches (0.6 dB) included
        ((240e6, 250e6), "pass", -2.5),
        ((0.5e6, 1.7e6), "stop", -45.0),         # AM broadcast and below: 30 asked
        ((1.7e6, 3.0e6), "stop", -35.0),
        ((290e6, 3.0e9), "stop", -47.0),         # 40 asked, 7 kept for the tolerances (a first fit kept 5: 7 % of
                                                 # its Monte Carlo boards fell under 40 dB at 290 MHz)
        ((3.0e9, 8.0e9), "stop", -30.0),         # no mask asked; a soft target so that nothing comes back
    ]


# The stop bands above 290 MHz are also fitted at two corners of the board (pads +-30 %, vias x0.7 and x1.5), where
# the first fit's Monte Carlo found its 2 GHz spikes
CORNERS = [(1.3, 1.5), (0.7, 0.7)]


REPORT_LB = [((10e6, 250e6), "pass"), ((10e6, 11e6), "pass"), ((240e6, 250e6), "pass"),
             ((0.5e6, 1.7e6), "stop"), ((1.7e6, 3.0e6), "stop"), ((3.0e6, 5.0e6), "stop"),
             ((290e6, 300e6), "stop"), ((290e6, 3.0e9), "stop"), ((300e6, 1.5e9), "stop"), ((3.0e9, 8.0e9), "stop")]
RL_BAND_LB = (10e6, 250e6)


# the optimiser's grid: every point to 400 MHz (the low-pass edge needs its 1 MHz steps), every third above
F_OPT = np.concatenate([F[F <= 400e6], F[F > 400e6][::3]])


def lb_residuals(logv, hb_abcd, models, masks=None, f=None, corners=True):
    f = F if f is None else f
    vals = np.exp(logv)
    m = composite(f, "lb", hb_abcd, ladder(f, LB_NAMES, vals, models))
    s11, s21, _ = s_of(m)
    g = rp.db(s21)
    r = []
    for (lo, hi), kind, t in (masks or lb_masks()):
        sel = (f >= lo) & (f <= hi)
        if kind == "pass":
            r.append(np.minimum(g[sel] - t, 0) * 3)
            r.append(np.minimum(-12 - rp.db(s11[sel]), 0) * 0.5)
        else:
            wgt = 0.3 if lo >= 3e9 else 1.0
            r.append(np.maximum(g[sel] - t, 0) * wgt)
    for cn, lv in (CORNERS if corners else []):
        gc = rp.db(s_of(composite(f, "lb", hb_abcd, ladder(f, LB_NAMES, vals, models, None, C_NODE * cn, L_VIA * lv)))[1])
        for (lo, hi), kind, t in (masks or lb_masks()):
            if kind == "stop" and lo >= 290e6 and hi <= 3e9:
                sel = (f >= lo) & (f <= hi)
                r.append(np.maximum(gc[sel] - (t + 4.0), 0) * 0.7)      # 4 dB less margin at the corners
    return np.concatenate(r)


def lb_start(f_hp=8.0e6, f_lp=255e6, zeros=(292e6, 330e6, 480e6)):
    """A starting point: a 5th-order 0.1 dB Chebyshev high-pass, and the minimum-capacitor elliptic low-pass: the
    dual of filters.start()'s, its series inductors from the shunt capacitors' normalised values and its three
    resonators on zeros just above the band (the first one at the 290 MHz corner)."""
    w_h = 2 * np.pi * f_hp
    g = [1.1468, 1.3712, 1.9750, 1.3712, 1.1468]
    hp = [1 / (g[0] * 50 * w_h), 50 / (g[1] * w_h), 1 / (g[2] * 50 * w_h), 50 / (g[3] * w_h), 1 / (g[4] * 50 * w_h)]
    w = 2 * np.pi * f_lp
    l_se = [0.9 * 50 / w, 1.6 * 50 / w, 1.6 * 50 / w, 0.9 * 50 / w]
    c_res = [1.15 / (50 * w), 1.2 / (50 * w), 1.0 / (50 * w)]
    zs = [zeros[1], zeros[0], zeros[2]]
    l_res = [1 / ((2 * np.pi * z) ** 2 * c) for z, c in zip(zs, c_res)]
    lp = [l_se[0], l_res[0], c_res[0], l_se[1], l_res[1], c_res[1], l_se[2], l_res[2], c_res[2], l_se[3]]
    return np.array(hp + lp)


def lb_bounds():
    lo = np.log([LB_BOUNDS[n][0] for n in LB_NAMES])
    hi = np.log([LB_BOUNDS[n][1] for n in LB_NAMES])
    return lo, hi


def lb_design(hb_vals, restarts=6, seed=3, masks=None, start=None):
    rng = np.random.default_rng(seed)
    models = lb_models()
    hab = ladder(F_OPT, hb.NAMES, hb_vals, hb_models())
    lo, hi = lb_bounds()
    best = None
    s0 = lb_start() if start is None else start
    for k in range(restarts + 1):
        x0 = np.log(s0 * (np.exp(rng.normal(0, 0.2, len(LB_NAMES))) if k else 1.0))
        x0 = np.clip(x0, lo + 1e-3, hi - 1e-3)
        r = optimize.least_squares(lb_residuals, x0, bounds=(lo, hi), args=(hab, models, masks, F_OPT), max_nfev=1000)
        c = float(np.sum(r.fun ** 2))
        if best is None or c < best[0]:
            best = (c, np.exp(r.x))
    return best[1]


def lb_candidates(name):
    """The stocked codes an element may use: its family, >= MIN_STOCK where any code of that value has it."""
    st = stocked_lb()
    fam = LB_FAM[name]
    kind = name[0]
    if fam == "C0402":
        c = [e for e in st if e["kind"] == "C" and ((e["fam"] == "GJM1555C1H" and e["value"] < 10e-12) or
                                                    (e["fam"] == "GRM1555C1H" and e["value"] >= 10e-12))]
    else:
        c = [e for e in st if e["kind"] == kind and e["fam"] == fam]
    return [e for e in c if e["stock"] >= MIN_STOCK]


def lb_snap(vals):
    out = []
    for name, v in zip(LB_NAMES, vals):
        cands = lb_candidates(name)
        best = min(cands, key=lambda c: (abs(math.log(c["value"] / v)), tol_of(name[0], c["value"], c["tol"])))
        same = [c for c in cands if abs(c["value"] - best["value"]) < 1e-15]
        pick = min(same, key=lambda c: (tol_of(name[0], c["value"], c["tol"]), -c["stock"]))
        out.append(dict(name=name, value=pick["value"], tol=pick["tol"], tol_rel=tol_of(name[0], pick["value"], pick["tol"]),
                        mpn=pick["mpn"], lcsc=pick["lcsc"], stock=pick["stock"], family=pick["fam"],
                        size=FAMILIES[pick["fam"]][1], dcr=pick["dcr"]))
    return out


def lb_refine(fitted, hb_abcd, rounds=3, masks=None):
    """Coordinate search over each element's neighbouring stocked values (filters.refine_discrete's method)."""
    vals = np.array([e["value"] for e in fitted])

    def cost(v):
        r = lb_residuals(np.log(v), hb_abcd, lb_models(lb_snap(v)), masks)
        return float(np.sum(r ** 2))
    best = cost(vals)
    for _ in range(rounds):
        improved = False
        for i, name in enumerate(LB_NAMES):
            vs = sorted(set(c["value"] for c in lb_candidates(name)))
            j = int(np.argmin([abs(math.log(x / vals[i])) for x in vs]))
            for k in range(max(0, j - 3), min(len(vs), j + 4)):
                trial = vals.copy()
                trial[i] = vs[k]
                c = cost(trial)
                if c < best - 1e-9:
                    best, vals, improved = c, trial, True
        if not improved:
            break
    return lb_snap(vals)


def evaluate_lb(fitted, hb_abcd, scales=None, c_node=C_NODE, l_via=L_VIA, er_scale=1.0, sw1=None, sw2=None,
                drop_other=False, band="lb"):
    vals = np.array([e["value"] for e in fitted])
    m = composite(F, band, hb_abcd, ladder(F, LB_NAMES, vals, lb_models(fitted), scales, c_node, l_via),
                  sw1, sw2, er_scale, drop_other=drop_other)
    s11, s21, s22 = s_of(m)
    g = rp.db(s21)
    res = {}
    for (lo, hi), kind in REPORT_LB:
        sel = (F >= lo) & (F <= hi)
        res["%s %g-%g MHz" % (kind, lo / 1e6, hi / 1e6)] = float(g[sel].min() if kind == "pass" else g[sel].max())
    sel = (F >= RL_BAND_LB[0]) & (F <= RL_BAND_LB[1])
    res["return loss in 10-250 MHz"] = float(-rp.db(s11[sel]).max())
    res["output return loss in 10-250 MHz"] = float(-rp.db(s22[sel]).max())
    i17 = np.argmin(abs(F - 1.7e6))
    res["at 1.7 MHz"] = float(g[i17])
    return res, s21, s11


def vary_sw(rng, p=None):
    """Another PE4259: +-0.05 dB and +-1 deg on the on path (the data sheet's spread over -40 to 85 C is 0.07 dB),
    +-3 dB on the isolations."""
    return dict(il_db=rng.uniform(-0.05, 0.05), ph_deg=rng.uniform(-1, 1), iso_db=rng.uniform(-3, 3))


def monte_carlo_lb(fitted, hb_fitted, n=400, seed=1):
    """filters.monte_carlo's spreads (every tolerance, pads +-30 %, vias x0.7-1.5, er 4.2-4.7) plus +-15 % on each
    switch (vary_sw), independently, and the other ladder's tolerances."""
    rng = np.random.default_rng(seed)
    tols = np.array([e["tol_rel"] for e in fitted])
    htols = np.array([e["tol_rel"] for e in hb_fitted])
    hvals = np.array([e["value"] for e in hb_fitted])
    worst = {}
    for _ in range(n):
        cn, lv, er = C_NODE * rng.uniform(0.7, 1.3), L_VIA * rng.uniform(0.7, 1.5), rng.uniform(4.2 / 4.4, 4.7 / 4.4)
        hsc = 1 + rng.uniform(-1, 1, len(hvals)) * htols
        hab = ladder(F, hb.NAMES, hvals, hb_models(), hsc, cn, lv)
        sc = 1 + rng.uniform(-1, 1, len(tols)) * tols
        r, _, _ = evaluate_lb(fitted, hab, sc, cn, lv, er, vary_sw(rng), vary_sw(rng))
        for k, v in r.items():
            if k.startswith("pass") or "return loss" in k:
                worst[k] = min(worst.get(k, 1e9), v)
            else:
                worst[k] = max(worst.get(k, -1e9), v)
    return worst


TC = hb.TC
SW_IL_TC_DB = (0.34 - 0.27) / 125.0      # the PE4259's insertion loss from -40 to 85 C below 500 MHz (figure 4), per C


def temperature_lb(fitted, hb_abcd, dT=1.0, band=(10e6, 250e6)):
    vals = np.array([e["value"] for e in fitted])
    sc = np.array([1 + TC[n[0]] * dT for n in LB_NAMES])
    _, a, _ = evaluate_lb(fitted, hb_abcd)
    _, b, _ = evaluate_lb(fitted, hb_abcd, scales=sc)
    sel = (F >= band[0]) & (F <= band[1])
    dphi = np.degrees(np.angle(b[sel] / a[sel]))
    damp = rp.db(b[sel]) - rp.db(a[sel])
    return dict(dphi_deg_max=float(np.abs(dphi).max()), damp_db_max=float(np.abs(damp).max()),
                switches_db_per_c=2 * SW_IL_TC_DB)


# =====================================================================================================================
# 6. The high band through the switches
# =====================================================================================================================
HB_DESIGN = os.path.join(BUILD, "filter_design.json")


def hb_eval(hb_fitted, lb_abcd, scales=None, c_node=C_NODE, l_via=L_VIA, er_scale=1.0, sw1=None, sw2=None,
            switched=True, drop_other=False):
    """filters.py's masks, evaluated on this grid: switched (SW1, ladder, SW2, stubs) or as filters.py has it."""
    hv = np.array([e["value"] for e in hb_fitted])
    hab = ladder(F, hb.NAMES, hv, hb_models(), scales, c_node, l_via)
    if switched:
        m = composite(F, "hb", hab, lb_abcd, sw1, sw2, er_scale, drop_other=drop_other)
    else:
        m = rp.cascade(hab, *hb.stubs(F, er_scale))
    s11, s21, s22 = s_of(m)
    g = rp.db(s21)
    res = {}
    for (lo, hi), kind, t in hb.masks():
        sel = (F >= lo) & (F <= hi)
        res["%s %.0f-%.0f" % (kind, lo / 1e6, hi / 1e6)] = float(g[sel].min() if kind == "pass" else g[sel].max())
    sel = (F >= 320e6) & (F <= 1480e6)
    res["return loss"] = float(-rp.db(s11[sel]).max())
    return res, s21, s11


def hb_residuals(logv, lb_abcd, f=None):
    f = F if f is None else f
    vals = np.exp(logv)
    hab = ladder(f, hb.NAMES, vals, hb_models())
    s11, s21, _ = s_of(composite(f, "hb", hab, lb_abcd))
    g = rp.db(s21)
    r = []
    for (lo, hi), kind, t in hb.masks():
        sel = (f >= lo) & (f <= hi)
        if kind == "pass":
            r.append(np.minimum(g[sel] - t, 0) * 3)
            r.append(np.minimum(-10 - rp.db(s11[sel]), 0) * 0.5)
        else:
            r.append(np.maximum(g[sel] - t, 0))
    return np.concatenate(r)


def hb_refit(hb_fitted, lb_fitted):
    """filters.py's least squares from the present values, then its snap and a coordinate search, with the switches
    and the moved stubs in the loop."""
    lv = np.array([e["value"] for e in lb_fitted])
    lab_opt = ladder(F_OPT, LB_NAMES, lv, lb_models(lb_fitted))
    lb_abcd = ladder(F, LB_NAMES, lv, lb_models(lb_fitted))
    x0 = np.log([e["value"] for e in hb_fitted])
    lo = np.log(np.array([1.0e-12 if n[0] == "C" else 2.2e-9 for n in hb.NAMES]))
    hi = np.log(np.array([47e-12 if n[0] == "C" else 47e-9 for n in hb.NAMES]))
    x0 = np.clip(x0, lo + 1e-3, hi - 1e-3)
    best = None
    rng = np.random.default_rng(5)
    for k in range(4):
        xs = x0 + (rng.normal(0, 0.1, len(x0)) if k else 0)
        r = optimize.least_squares(hb_residuals, np.clip(xs, lo + 1e-3, hi - 1e-3), bounds=(lo, hi), args=(lab_opt, F_OPT), max_nfev=1000)
        c = float(np.sum(r.fun ** 2))
        if best is None or c < best[0]:
            best = (c, np.exp(r.x))
    fitted = hb.snap(best[1])
    vals = np.array([e["value"] for e in fitted])
    st = hb.stocked()

    def cost(v):
        return float(np.sum(hb_residuals(np.log(v), lb_abcd) ** 2))
    bc = cost(vals)
    for _ in range(3):
        improved = False
        for i, name in enumerate(hb.NAMES):
            vs = sorted(set(c[0] for c in st[name[0]] if c[4] >= MIN_STOCK))
            j = int(np.argmin([abs(math.log(x / vals[i])) for x in vs]))
            for kk in range(max(0, j - 3), min(len(vs), j + 4)):
                t = vals.copy()
                t[i] = vs[kk]
                c = cost(t)
                if c < bc - 1e-9:
                    bc, vals, improved = c, t, True
        if not improved:
            break
    return hb.snap(vals)


def monte_carlo_hb(hb_fitted, lb_fitted, n=400, seed=1):
    rng = np.random.default_rng(seed)
    tols = np.array([e["tol_rel"] for e in hb_fitted])
    ltols = np.array([e["tol_rel"] for e in lb_fitted])
    lvals = np.array([e["value"] for e in lb_fitted])
    worst = {}
    for _ in range(n):
        cn, lv, er = C_NODE * rng.uniform(0.7, 1.3), L_VIA * rng.uniform(0.7, 1.5), rng.uniform(4.2 / 4.4, 4.7 / 4.4)
        lab = ladder(F, LB_NAMES, lvals, lb_models(lb_fitted), 1 + rng.uniform(-1, 1, len(lvals)) * ltols, cn, lv)
        sc = 1 + rng.uniform(-1, 1, len(tols)) * tols
        r, _, _ = hb_eval(hb_fitted, lab, sc, cn, lv, er, vary_sw(rng), vary_sw(rng))
        for k, v in r.items():
            if k.startswith("pass") or k == "return loss":
                worst[k] = min(worst.get(k, 1e9), v)
            else:
                worst[k] = max(worst.get(k, -1e9), v)
    return worst


# =====================================================================================================================
# 7. What each path does to the other
# =====================================================================================================================
def interaction(hb_fitted, lb_fitted, sw=None):
    """For each band: the response with the other ladder present minus the response with it removed.
    'ripple' is the largest change of |S21| in the selected band's pass band; 'other path' is |S21 with - S21
    without| (the leakage around the off ladder plus its loading), against frequency."""
    sw = sw or SW
    hv = np.array([e["value"] for e in hb_fitted])
    lv = np.array([e["value"] for e in lb_fitted])
    hab = ladder(F, hb.NAMES, hv, hb_models())
    lab = ladder(F, LB_NAMES, lv, lb_models(lb_fitted))
    out = {}
    for band, pb in (("lb", (10e6, 250e6)), ("hb", (320e6, 1480e6))):
        _, a, _ = s_of(composite(F, band, hab, lab, sw, sw))
        _, b, _ = s_of(composite(F, band, hab, lab, sw, sw, drop_other=True))
        d = rp.db(a - b)
        sel = (F >= pb[0]) & (F <= pb[1])
        rip = rp.db(a[sel]) - rp.db(b[sel])
        out[band] = dict(f=F, with_other=a, without=b, other_path_db=d,
                         ripple_db=float(np.abs(rip).max()), ripple_phase_deg=float(np.abs(np.degrees(np.angle(a[sel] / b[sel]))).max()))
    return out


# =====================================================================================================================
def mask_table(res, title):
    print("  %s" % title)
    for k, v in res.items():
        print("    %-34s %8.2f dB" % (k, v))


def plot(hb_fitted, lb_fitted, hb_orig, path, inter):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    hv = np.array([e["value"] for e in hb_fitted])
    lv = np.array([e["value"] for e in lb_fitted])
    hab = ladder(F, hb.NAMES, hv, hb_models())
    lab = ladder(F, LB_NAMES, lv, lb_models(lb_fitted))
    _, s_lb, _ = s_of(composite(F, "lb", hab, lab))
    _, s_hb, _ = s_of(composite(F, "hb", hab, lab))
    _, s_orig, _ = s_of(rp.cascade(ladder(F, hb.NAMES, np.array([e["value"] for e in hb_orig]), hb_models()), *hb.stubs(F)))
    ink, muted, grid = "#0b0b0b", "#52514e", "#e4e3df"           # the dataviz skill's reference palette: slots 1-3
    c_lb, c_hb, c_ref, c_leak = "#2a78d6", "#eb6834", "#8a8984", "#1baf7a"
    fig, axes = plt.subplots(2, 1, figsize=(9.0, 8.2), gridspec_kw=dict(height_ratios=[3, 2]))
    ax = axes[0]
    ax.semilogx(F / 1e6, rp.db(s_lb), color=c_lb, lw=1.8, label="low band selected (SW1, 10-250 MHz ladder, SW2, stubs)")
    ax.semilogx(F / 1e6, rp.db(s_hb), color=c_hb, lw=1.8, label="high band selected (SW1, 300-1500 MHz ladder, SW2, stubs)")
    ax.semilogx(F / 1e6, rp.db(s_orig), color=c_ref, lw=1.0, ls="--", label="high band as filters.py has it (no switches)")
    ax.semilogx(F / 1e6, inter["lb"]["other_path_db"], color=c_leak, lw=1.0, ls=":",
                label="low band: what the high-band path adds (leak + loading)")
    for x0, x1 in ((10, 250), (300, 1500)):
        ax.axvspan(x0, x1, color="#eef2f6", zorder=0)
    ax.plot([290, 3000], [-40, -40], color=c_lb, lw=0.8, ls="-.")
    ax.plot([0.5, 1.7], [-30, -30], color=c_lb, lw=0.8, ls="-.")
    ax.set_xlim(0.5, 8000)
    ax.set_ylim(-120, 5)
    ax.set_ylabel("S21 (dB)", color=ink)
    ax.set_title("DroneChirp-TXR channel filter, both bands through two PE4259 switches", color=ink, fontsize=11, loc="left")
    ax.legend(loc="lower left", fontsize=7.5, frameon=False)
    ax.grid(True, which="both", color=grid, lw=0.5)
    ax = axes[1]
    sel = (F >= 5e6) & (F <= 2000e6)
    ax.semilogx(F[sel] / 1e6, rp.db(s_lb[sel]), color=c_lb, lw=1.8, label="low band")
    ax.semilogx(F[sel] / 1e6, rp.db(s_hb[sel]), color=c_hb, lw=1.8, label="high band")
    ax.semilogx(F[sel] / 1e6, rp.db(s_orig[sel]), color=c_ref, lw=1.0, ls="--", label="high band, no switches")
    ax.set_ylim(-6, 0.5)
    ax.set_xlim(5, 2000)
    ax.set_xlabel("frequency (MHz)", color=ink)
    ax.set_ylabel("S21 (dB), pass bands", color=ink)
    ax.grid(True, which="both", color=grid, lw=0.5)
    ax.legend(loc="lower center", fontsize=7.5, frameon=False, ncol=3)
    for a in axes:
        a.tick_params(colors=muted)
        for s in a.spines.values():
            s.set_color(grid)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    print("plot: %s" % path)


def strip(fitted):
    keys = ["name", "value", "tol", "tol_rel", "mpn", "lcsc", "stock", "family", "size", "dcr"]
    return [dict({k: e[k] for k in keys if k in e}, package=e.get("size", "0402")) for e in fitted]


# the low band's ladder in order from SW1 to SW2, for the schematic: S series, P shunt to ground, PS a shunt arm of
# the two parts in series (inductor on the line side) to ground
LB_LADDER = [["S", "C1"], ["P", "L2"], ["S", "C3"], ["P", "L4"], ["S", "C5"], ["S", "L6"], ["PS", "L7", "C7"],
             ["S", "L8"], ["PS", "L9", "C9"], ["S", "L10"], ["PS", "L11", "C11"], ["S", "L12"]]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stock", action="store_true", help="re-read JLCPCB's stock first")
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--lo", type=float, default=10e6, help="low edge of the low band (20e6 for the first brief)")
    a = ap.parse_args()
    if a.stock or not os.path.exists(STOCK_LB):
        refresh_stock()
    sw_c = sw_curves(SW, [10, 100, 250, 500, 1000, 1500, 2000, 3000, 4000, 5000, 6000])
    print("PE4259 (pSemi's de-embedded S-parameters; RFC to the off port from the data sheet's figure 5):")
    for k in ("il", "rl", "iso_io", "iso_oo"):
        print("  %-7s %s" % (k, " ".join("%6.2f" % v for v in sw_c[k])) + "   at 10, 100, 250, 500 MHz, 1, 1.5, 2, 3, 4, 5, 6 GHz")
    restarts = 2 if a.quick else 6
    n_mc = 100 if a.quick else 400

    hb_orig = json.load(open(HB_DESIGN))["fitted"]
    hv0 = np.array([e["value"] for e in hb_orig])
    hab0 = ladder(F, hb.NAMES, hv0, hb_models())

    # --- the low band ---------------------------------------------------------------------------------------------
    masks = lb_masks()
    if a.lo != 10e6:          # the first brief: 20-250 MHz, high-pass near 15 MHz, rejection below 10 MHz
        masks = [((a.lo, 240e6), "pass", -1.3), ((240e6, 250e6), "pass", -2.5), ((0.5e6, 10e6), "stop", -33.0),
                 ((290e6, 3.0e9), "stop", -45.0), ((3.0e9, 8.0e9), "stop", -30.0)]
        REPORT_LB[0] = ((a.lo, 250e6), "pass")
        REPORT_LB[1] = ((a.lo, a.lo * 1.1), "pass")
        REPORT_LB[5] = ((3.0e6, 10.0e6), "stop")
        RL_BAND = (a.lo, 250e6)
        globals()["RL_BAND_LB"] = RL_BAND
    start = lb_start(f_hp=8.0e6 * a.lo / 10e6)
    vals = lb_design(hv0, restarts=restarts, masks=masks, start=start)
    print("\n== low band, optimised (continuous values, the parts' models, both switches and the stubs in the loop)")
    for n, v in zip(LB_NAMES, vals):
        print("  %-4s %9.3f %s" % (n, v * (1e9 if n[0] == "L" else 1e12), "nH" if n[0] == "L" else "pF"))
    fitted = lb_snap(vals)
    r0, _, _ = evaluate_lb(fitted, hab0)
    fitted = lb_refine(fitted, hab0, masks=masks)
    rf, s21_lb, s11_lb = evaluate_lb(fitted, hab0)
    print("\n== low band, fitted (stocked values)")
    for e in fitted:
        u = 1e9 if e["name"][0] == "L" else 1e12
        print("  %-4s %8.2f %s  %-20s %-10s %-5s %7d  tol %s (%.1f %%)" % (e["name"], e["value"] * u, "nH" if e["name"][0] == "L" else "pF",
              e["mpn"], e["lcsc"], e["size"], e["stock"], e["tol"], 100 * e["tol_rel"]))
    print("  masks, snapped then refined (snapped only):")
    for k in rf:
        print("    %-34s %8.2f dB   (%8.2f)" % (k, rf[k], r0[k]))

    # --- the high band through the switches -------------------------------------------------------------------------
    lab = ladder(F, LB_NAMES, np.array([e["value"] for e in fitted]), lb_models(fitted))
    hb_plain, _, _ = hb_eval(hb_orig, lab, switched=False)
    hb_sw, _, _ = hb_eval(hb_orig, lab)
    print("\n== high band: filters.py's values, as fitted (stubs behind C12) and through the switches (stubs behind SW2)")
    worse = {}
    for k in hb_plain:
        d = hb_sw[k] - hb_plain[k]
        worse[k] = (-d if (k.startswith("pass") or k == "return loss") else d)
        print("    %-22s %8.2f -> %8.2f dB" % (k, hb_plain[k], hb_sw[k]))
    refit = max(worse.values()) > 0.5
    hb_final = hb_orig
    if refit:
        print("  lost more than 0.5 dB on a mask: refitting the high band with the switches in the loop")
        hb_final = hb_refit(hb_orig, fitted)
        hb_new, _, _ = hb_eval(hb_final, lab)
        for e0, e1 in zip(hb_orig, hb_final):
            u = 1e9 if e0["name"][0] == "L" else 1e12
            print("    %-4s %7.2f -> %7.2f %s  %-20s %s" % (e0["name"], e0["value"] * u, e1["value"] * u, "nH" if e0["name"][0] == "L" else "pF", e1["mpn"], e1["lcsc"]))
        for k in hb_new:
            print("    %-22s %8.2f (was %8.2f through the switches, %8.2f in filters.py)" % (k, hb_new[k], hb_sw[k], hb_plain[k]))
    hb_mc = monte_carlo_hb(hb_final, fitted, n=n_mc)
    hb_final_res, _, _ = hb_eval(hb_final, lab)
    mask_table(hb_mc, "high band through the switches, Monte Carlo (%d boards), worst:" % n_mc)
    if refit:
        out = os.path.join(BUILD, "filter_hb_switched.json")
        # filters.temperature() works on filters.py's own build (stubs behind C12): this is the same test, switched
        sc = np.array([1 + TC[n[0]] for n in hb.NAMES])
        _, a0, _ = hb_eval(hb_final, lab)
        _, a1, _ = hb_eval(hb_final, lab, scales=sc)
        sel = (F >= 300e6) & (F <= 1500e6)
        json.dump(dict(fitted=hb_final, masks=hb_final_res, monte_carlo=hb_mc,
                       per_degree=dict(dphi_deg_max=float(np.abs(np.degrees(np.angle(a1[sel] / a0[sel]))).max()),
                                       damp_db_max=float(np.abs(rp.db(a1[sel]) - rp.db(a0[sel])).max())),
                       note="filters.py's ladder refitted by sim/filters_lb.py with two PE4259s around it and the 4 stubs "
                            "moved behind SW2; compare build/filter_design.json"),
                  open(out, "w"), indent=1)
        print("  wrote %s" % out)

    # --- the low band: tolerance, temperature, the other path ---------------------------------------------------------
    hab = ladder(F, hb.NAMES, np.array([e["value"] for e in hb_final]), hb_models())
    rf, s21_lb, s11_lb = evaluate_lb(fitted, hab)
    mc = monte_carlo_lb(fitted, hb_final, n=n_mc)
    mask_table(mc, "low band, Monte Carlo (%d boards: tolerances, pads, vias, er, each switch varied), worst:" % n_mc)
    t = temperature_lb(fitted, hab)
    print("  per degree C of every part: phase %.4f deg, amplitude %.5f dB across the band; the two switches %.4f dB"
          % (t["dphi_deg_max"], t["damp_db_max"], t["switches_db_per_c"]))
    inter = interaction(hb_final, fitted)
    pess = dict(SW, iso_db=-10.0)                           # isolation 10 dB worse than measured, everywhere
    inter_p = interaction(hb_final, fitted, pess)
    iso = sw_curves(SW, F / 1e6)["iso_io"]
    inter_summary = {}
    for band, d in (("lb", inter), ("lb_pessimistic", inter_p)):
        x = d["lb"]
        inter_summary[band] = dict(
            ripple_in_band_db=x["ripple_db"], ripple_phase_deg=x["ripple_phase_deg"],
            hb_mode_ripple_db=d["hb"]["ripple_db"],
            other_path_db_at={("%g MHz" % (f / 1e6)): float(np.interp(f, F, x["other_path_db"])) for f in (100e6, 250e6, 300e6, 500e6, 1e9, 1.5e9, 2.5e9)},
            lb_mode_rejection_floor_db_300_1500=float(x["other_path_db"][(F >= 300e6) & (F <= 1500e6)].max()),
            hb_mode_other_path_max_db_50_200=float(d["hb"]["other_path_db"][(F >= 50e6) & (F <= 200e6)].max()))
    print("\n== what each path does to the other (other ladder present minus removed)")
    for k, v in inter_summary.items():
        print("  %s: low-band ripple %.2e dB / %.2e deg; high-band ripple %.2e dB; low-band stop-band floor from the high "
              "path (300-1500 MHz) %.1f dB; in high-band mode the low path adds at most %.1f dB in 50-200 MHz"
              % (k, v["ripple_in_band_db"], v["ripple_phase_deg"], v["hb_mode_ripple_db"], v["lb_mode_rejection_floor_db_300_1500"],
                 v["hb_mode_other_path_max_db_50_200"]))
        print("     other path at " + ", ".join("%s %.1f" % kv for kv in v["other_path_db_at"].items()))
    print("  switch isolation (model): " + ", ".join("%g MHz %.1f dB" % (f, np.interp(f * 1e6, F, iso)) for f in (10, 100, 250, 1000, 1500, 3000)))

    # mean in-band loss of each band through both switches and the stubs (bias_lb.py's level budget reads it)
    _, s21_hb_final, _ = hb_eval(hb_final, lab)
    sel_l, sel_h = (F >= a.lo) & (F <= 250e6), (F >= 320e6) & (F <= 1480e6)
    mean_il = dict(lb=float(-10 * np.log10(np.mean(np.abs(s21_lb[sel_l]) ** 2))),
                   hb=float(-10 * np.log10(np.mean(np.abs(s21_hb_final[sel_h]) ** 2))))
    print("mean in-band loss through the switches and stubs: low band %.2f dB, high band %.2f dB" % (mean_il["lb"], mean_il["hb"]))
    out = os.path.join(BUILD, "filter_lb_design.json")
    json.dump(dict(fitted=strip(fitted), ladder=LB_LADDER, masks=rf, monte_carlo=mc, per_degree=t, mean_in_band_loss_db=mean_il,
                   band=[a.lo, 250e6], switch_model=SW, switch_ports=dict(high_band="RF2 (CTRL low)", low_band="RF1 (CTRL high)"),
                   interaction=inter_summary, high_band_switched=dict(masks=hb_final_res, monte_carlo=hb_mc, refitted=refit,
                                                                      as_filters_py=hb_plain, filters_py_values_switched=hb_sw)),
              open(out if a.lo == 10e6 else out.replace(".json", "_%.0fMHz.json" % (a.lo / 1e6)), "w"), indent=1)
    print("wrote %s" % (out if a.lo == 10e6 else out.replace(".json", "_%.0fMHz.json" % (a.lo / 1e6))))
    if a.lo == 10e6:
        plot(hb_final, fitted, hb_orig, os.path.join(HERE, "low_band_s21.png"), inter)


if __name__ == "__main__":
    main()
