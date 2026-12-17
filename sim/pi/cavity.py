#!/usr/bin/env python3
"""cavity.py - the cavities between ground layers, 1-12 GHz (SIMULATION_PLAN.md 3.3).

Wherever two ground layers face each other with no other net's zone between them (In1 and In2's ground fill, In2's
fill and In3's, In3's fill and In4, In1 and In4 where In2 and In3 are bare, the outer fills against In1 and In4) they
make a parallel-plate cavity.  Its walls are the ground vias that join the two (shorts) and its copper's edges (open).
A fast signal's via through the cavity drives it: its return current has to change plane, and where no ground via
stands close a cavity mode near the signal's frequency rings.

For each cavity (a finite-difference parallel-plate model on h-mm cells: L = mu0 d a square, C = eps A / d, the ground
vias as shorts, the open edges as magnetic walls):
  - its modes near each clock harmonic (shift-invert eigen solve), where each sits (centroid, extent), and how hard
    each fast via drives it (the mode's |V| at the via against its peak);
  - the driven impedance at every fast via from 1 to 12 GHz, with FR-4's loss (tan d) and the copper's.
Flag: a mode within +-5 % of a clock harmonic that a fast via drives at more than 30 % of its peak.

    python3 sim/pi/cavity.py --board pod [--h 0.25]

--supply (S4, P31: the ECP5's In4 supply plane on eight layers) adds, for the record, the cavities between a ground
layer and a facing supply zone (In3-In4 and In4-In6 there), one per rail.  They are solved with no shorts: a decoupling
capacitor's 0.4-1 nH is j13-63 ohm at 5-10 GHz, so the supply plane's edges and its capacitors are taken as open
(conservative).  They are reported under "supply_cavities" and not judged by the ground-cavity flag (S3's spec (f)).
--plots DIR and --json PATH send the figures and the JSON elsewhere (defaults as before).
"""
import argparse
import json
import math
import os
import re
import sys

import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spla

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import stack as S  # noqa: E402
from geom import Board  # noqa: E402

CLOCKS = {"pod": [3.75e9, 7.5e9, 11.25e9], "ecp5": [5.0e9, 10.0e9]}
FAST = re.compile(r"(CLK_Q|U103-Q|U1401-Q|TX\d_|RX\d_|REFCLK|P2C_CLK|G\d_N1|INJ\d|LOOP\d|CLK_FO|CLK_SM|SQ_|RFOUT|"
                  r"DCU|HDOUT|HDIN|SD_|CLK_5G|LMX)", re.I)


def cavities(B, g):
    """[(upper layer, lower layer, region mask)] of facing ground copper with no other net's zone between."""
    gnd = {l: B.mask(g, "GND", l, pads=False, vias=False) for l in S.LAYERS}
    other = {l: np.zeros((g.ny, g.nx), bool) for l in S.LAYERS}
    for (net, l), polys in B.zones.items():
        if net != "GND":
            other[l] |= B.raster_polys(g, polys)
    out = []
    for i, la in enumerate(S.LAYERS):
        for lb in S.LAYERS[i + 1:]:
            # facing: both ground here, and every layer between has neither ground nor another zone
            m = gnd[la] & gnd[lb]
            for lm in S.LAYERS[i + 1:S.LAYERS.index(lb)]:
                m &= ~gnd[lm] & ~other[lm]
            if m.sum() > 50:
                out.append((la, lb, m))
    return out


def supply_cavities(B, g):
    """[(ground layer, supply layer, region mask, net)]: each non-GND zone against the nearest ground layer above and
    below it with no copper zone between (S4)."""
    gnd = {l: B.mask(g, "GND", l, pads=False, vias=False) for l in S.LAYERS}
    zone = {}
    anyz = {l: np.zeros((g.ny, g.nx), bool) for l in S.LAYERS}
    for (net, l), polys in B.zones.items():
        m = B.raster_polys(g, polys)
        anyz[l] |= m
        if net != "GND":
            zone[(net, l)] = zone.get((net, l), np.zeros((g.ny, g.nx), bool)) | m
    out = []
    for (net, l), zm in sorted(zone.items()):
        i = S.LAYERS.index(l)
        for step in (-1, 1):
            k = i + step
            between = np.zeros_like(zm)
            while 0 <= k < len(S.LAYERS):
                lg = S.LAYERS[k]
                m = zm & gnd[lg] & ~between
                if m.sum() > 50:
                    out.append((lg, l, m, net) if k < i else (l, lg, m, net))
                    break
                between |= anyz[lg]
                k += step
    return out


def shorts(B, g, la, lb, region):
    """Cells of the region holding a ground via or plated ground pin that spans both layers."""
    s = np.zeros_like(region)
    ia, ib = S.LAYERS.index(la), S.LAYERS.index(lb)
    pts = [(x, y) for (x, y, dr, dia, t, b) in B.vias.get("GND", []) if S.LAYERS.index(t) <= ia and S.LAYERS.index(b) >= ib]
    pts += [(p["x"], p["y"]) for p in B.pads.get("GND", []) if p["drill"][0] > 0]
    for x, y in pts:
        i, j = g.ij(x, y)
        if g.inside(i, j) and region[i, j]:
            s[i, j] = True
    return s


def fast_vias(B, la, lb):
    ia, ib = S.LAYERS.index(la), S.LAYERS.index(lb)
    out = []
    for net, vs in B.vias.items():
        if not FAST.search(net):
            continue
        for (x, y, dr, dia, t, b) in vs:
            if S.LAYERS.index(t) <= ia and S.LAYERS.index(b) >= ib:
                out.append((net.split("/")[-1], x, y))
    return out


def solve_cavity(B, g, la, lb, region, clocks, freqs, no_shorts=False):
    d = S.gap(la, lb) * 1e-3
    h = g.h * 1e-3
    sh = shorts(B, g, la, lb, region) if not no_shorts else np.zeros(region.shape, bool)
    live = region & ~sh
    idx = -np.ones(region.shape, np.int64)
    n = int(live.sum())
    idx[live] = np.arange(n)
    ii, jj = np.nonzero(live)
    # stiffness: 1/L between live neighbours; a live cell next to a short loses that link to ground (Dirichlet)
    rows, cols, vals = [], [], []
    diag = np.zeros(n)
    Lsq = S.MU0 * d
    for di, dj in ((0, 1), (1, 0), (0, -1), (-1, 0)):
        i2, j2 = ii + di, jj + dj
        ok = (i2 >= 0) & (i2 < g.ny) & (j2 >= 0) & (j2 < g.nx)
        a = np.nonzero(ok)[0]
        nb = idx[i2[a], j2[a]]
        lv = nb >= 0
        rows.append(a[lv]); cols.append(nb[lv]); vals.append(np.full(lv.sum(), -1.0 / Lsq))
        diag[a[lv]] += 1.0 / Lsq
        tos = sh[i2[a], j2[a]]
        diag[a[tos]] += 1.0 / Lsq            # the via's cell is ground: a link to it is a link to ground
    K = sp.coo_matrix((np.concatenate(vals + [diag]), (np.concatenate(rows + [np.arange(n)]),
                                                       np.concatenate(cols + [np.arange(n)]))), shape=(n, n)).tocsc()
    C = S.EPS0 * S.ER * h * h / d
    vias = fast_vias(B, la, lb)
    vnodes = []
    for name, x, y in vias:
        i, j = g.ij(x, y)
        if g.inside(i, j) and live[i, j]:
            vnodes.append(("%s@%.1f,%.1f" % (name, x, y), x, y, int(idx[i, j])))
    res = dict(cavity="%s-%s" % (la, lb), d_mm=round(d * 1e3, 4), area_mm2=round(float(region.sum()) * g.h ** 2, 1),
               ground_vias=int(sh.sum()), fast_vias=len(vnodes), modes=[], driven={}, flags=[], nearest_gnd_mm={})
    gpts = np.array([(x, y) for (x, y, dr, dia, t, b) in B.vias.get("GND", [])
                     if S.LAYERS.index(t) <= S.LAYERS.index(la) and S.LAYERS.index(b) >= S.LAYERS.index(lb)])
    if len(gpts):
        from scipy.spatial import cKDTree
        tr = cKDTree(gpts)
        for nm, x, y, _ in vnodes:
            res["nearest_gnd_mm"][nm] = round(float(tr.query([x, y])[0]), 2)
    if n < 10:
        return res
    for fc in clocks:
        w2 = (2 * math.pi * fc) ** 2
        try:
            k = min(int(os.environ.get("DRONECHIRP_CAVITY_K", "24")), n - 2)   # (pod agent 24, 2026-12-16) DRONECHIRP_CAVITY_K: modes per clock (K=24 finds REFCLK2_P's 11.11 GHz mode, s504/s507); default 24 from Phase 2 (2026-12-17; was 8, DRONECHIRP_CAVITY_K=8 for the old)
            ev, V = spla.eigsh(K, k=k, M=sp.identity(n, format="csc") * C, sigma=w2, which="LM")
        except Exception as e:  # noqa: BLE001
            res["modes"].append(dict(near_hz=fc, error=str(e)))
            continue
        for e, v in zip(ev, V.T):
            if e <= 0:
                continue
            f = math.sqrt(e) / (2 * math.pi)
            if abs(f / fc - 1) > 0.08:
                continue
            a = np.abs(v)
            pk = a.max()
            hot = a > 0.5 * pk
            cx, cy = g.xy(ii[hot].mean(), jj[hot].mean())
            ext = (round(float(hot.sum()) * g.h ** 2, 1))
            drive = sorted(((float(a[k_] / pk), nm, x, y) for nm, x, y, k_ in vnodes), reverse=True)[:3]
            m = dict(f_ghz=round(f / 1e9, 3), near_ghz=fc / 1e9, centroid=(round(cx, 1), round(cy, 1)),
                     extent_mm2=ext, strongest_fast_vias=[(nm, round(r, 2), (x, y)) for r, nm, x, y in drive])
            res["modes"].append(m)
            if abs(f / fc - 1) <= 0.05 and drive and drive[0][0] > 0.3:
                img = np.zeros(region.shape)
                img[ii, jj] = a / pk
                m["_img"] = img
                res["flags"].append(m)
    # driven impedance at each fast via (loss: tan d and the plates' surface resistance)
    if vnodes:
        Lap = K * Lsq                                     # unit Laplacian (with the shorts)
        zs = {nm: [] for nm, _, _, _ in vnodes}
        for f in freqs:
            w = 2 * math.pi * f
            rs = 2 * math.sqrt(math.pi * f * S.MU0 * S.RHO_CU)
            zsq = rs + 1j * w * Lsq
            Y = Lap / zsq + sp.identity(n, format="csc") * (1j * w * C * (1 - 1j * S.TAND))
            lu = spla.splu(Y.tocsc())
            rhs = np.zeros((n, len(vnodes)), complex)
            for k_, (nm, x, y, node) in enumerate(vnodes):
                rhs[node, k_] = 1.0
            Vv = lu.solve(rhs)
            for k_, (nm, x, y, node) in enumerate(vnodes):
                zs[nm].append(abs(Vv[node, k_]))
        res["driven"] = {nm: [round(z, 3) for z in v] for nm, v in zs.items()}
    return res


def plot_mode(B, g, r, m, root, board, plots=None):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    img = m.pop("_img")
    fig, ax = plt.subplots(figsize=(4.2, 7.2))
    x0, y0, x1, y1 = B.bbox
    ax.imshow(np.ma.masked_equal(img, 0), extent=(g.x0, g.x0 + g.nx * g.h, g.y0 + g.ny * g.h, g.y0), cmap="magma_r",
              vmin=0, vmax=1, interpolation="nearest")
    gv = np.array([(x, y) for (x, y, dr, dia, t, b) in B.vias.get("GND", [])])
    ax.plot(gv[:, 0], gv[:, 1], ".", ms=0.8, color="0.5")
    for nm, rr, (x, y) in m["strongest_fast_vias"]:
        ax.plot(x, y, "c+", ms=6)
        ax.annotate(nm.split("@")[0], (x, y), fontsize=6, color="c")
    ax.set_xlim(x0, x1)
    ax.set_ylim(y1, y0)
    ax.set_title("%s mode %.3f GHz (near %.2f)" % (r["cavity"], m["f_ghz"], m["near_ghz"]), fontsize=8)
    out = os.path.join(plots or os.path.join(root, "docs", "images", "sim" if board.split("_")[0] == "pod" else "ecp5/sim"),
                       "pi_cavity_%s_%s_%.2fGHz.png" % (board, r["cavity"].replace(".Cu", "").replace(":", "_"),
                                                        m["f_ghz"]))
    fig.tight_layout()
    fig.savefig(out, dpi=140)
    plt.close(fig)
    m["plot"] = os.path.relpath(out, root)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--board", default="pod", choices=["pod", "ecp5"])
    ap.add_argument("--h", type=float, default=0.25)
    ap.add_argument("--pcb-json", default=None, help="the board's JSON (default build/pi/<board>.json)")
    ap.add_argument("--tag", default="", help="(S3b) named into the plots and JSON: <board>_<tag>")
    ap.add_argument("--supply", action="store_true", help="(S4) also the ground-to-supply-zone cavities, no shorts")
    ap.add_argument("--plots", default=None, help="(S4) the flagged modes' figures here (default docs/images/...)")
    ap.add_argument("--json", default=None, help="(S4) the JSON here (default build/pi/cavity_<board>[_tag].json)")
    a = ap.parse_args()
    lab = a.board + ("_" + a.tag if a.tag else "")
    root = os.path.dirname(os.path.dirname(HERE))
    B = Board(a.pcb_json or os.path.join(root, "build", "pi", "%s.json" % a.board))
    g = B.grid(a.h)
    freqs = np.linspace(1e9, 12e9, 111)
    out = dict(board=a.board, h_mm=a.h, freqs=freqs.tolist(), cavities=[])
    for la, lb, region in cavities(B, g):
        r = solve_cavity(B, g, la, lb, region, CLOCKS[a.board], freqs)
        out["cavities"].append(r)
        print("%s: d %.3f mm, %.0f mm2, %d ground-via cells, %d fast vias; %d modes near clocks, %d flagged" % (
            r["cavity"], r["d_mm"], r["area_mm2"], r["ground_vias"], r["fast_vias"], len(r["modes"]), len(r["flags"])))
        for m in r["flags"]:
            plot_mode(B, g, r, m, root, lab, a.plots)
            print("   FLAG", m)
        for nm, z in r["driven"].items():
            zz = np.array(z)
            k = int(np.argmax(zz))
            print("   via %-18s |Z| max %.2f ohm at %.2f GHz; at the clocks %s" % (
                nm, zz[k], freqs[k] / 1e9, ", ".join("%.2f" % np.interp(fc, freqs, zz) for fc in CLOCKS[a.board])))
    if a.supply:
        out["supply_cavities"] = []
        for la, lb, region, net in supply_cavities(B, g):
            r = solve_cavity(B, g, la, lb, region, CLOCKS[a.board], freqs, no_shorts=True)
            r["cavity"] = "%s-%s:%s" % (la, lb, net.split("/")[-1])
            r["supply_net"] = net
            for m in r["flags"]:
                m.pop("_img", None)
            out["supply_cavities"].append(r)
            zmax = max((max(z) for z in r["driven"].values()), default=0.0)
            print("supply %s: d %.3f mm, %.0f mm2, %d fast vias; %d modes near clocks, %d driven > 30 %% within 5 %%; "
                  "worst driven |Z| %.2f ohm" % (r["cavity"], r["d_mm"], r["area_mm2"], r["fast_vias"],
                                                 len(r["modes"]), len(r["flags"]), zmax))
    dst = a.json or os.path.join(root, "build", "pi", "cavity_%s.json" % lab)
    json.dump(out, open(dst, "w"))
    print("->", dst)


if __name__ == "__main__":
    main()
