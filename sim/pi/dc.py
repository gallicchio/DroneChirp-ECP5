#!/usr/bin/env python3
"""dc.py - DC IR drop and current density in each rail's copper, as laid (SIMULATION_PLAN.md 3.2).

Each rail is solved as a resistive network (network.NetModel): zone fills, pads and via lands as square cells of h mm
(sheet resistance rho/t), tracks as line resistors, vias and plated pins as barrels (18 um plating), the lumped parts
in series (a shunt, the PTC, a ferrite).  The source is where the regulator holds its voltage; each load draws its
budget current from its own pins.

Limits:
  drop   1 % of the rail on the precision rails (the clock and RF LDO outputs), 3 % elsewhere, copper only (the
         shunts' and the fuse's drops are designed in and reported beside it);
  heat   IPC-2152 for a 10 C rise, through Brooks and Adam's fit to its baseline chart (no planes, the conservative
         case): dT = 215.3 I^2 W^-1.15 Th^-1 (I in A, W and Th in mils).  A pour is taken as the track that would carry
         its whole current at its peak sheet density (W_eff = I_total / K_max);
  vias   1.0 A a 0.25 mm barrel (the same fit with W = its circumference, Th = 18 um: 1.3 A; 1.0 A kept as margin);
  pins   (2026-12-09) a case with "pin_total" (its source pin's whole current: every sink of the case and the loads it
         names but does not draw, "extra") against that pin's limit; budget arithmetic, not a solve, so it is reported
         even when the rail's copper cannot be solved.
Copper at 70 C (the zone holds 65 C; its hottest parts run 80 C): rho x 1.197; the 20 C figures scale by 1/1.197.

    python3 sim/pi/dc.py --board pod [--h 0.1] [--temp 70] [--json build/pi/dc_pod.json] [--plots docs/images/sim]
"""
import argparse
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import stack as S  # noqa: E402
from circuit import Circuit  # noqa: E402
from geom import Board  # noqa: E402

MIL = 0.0254


def brooks_dt(i, w_mm, t_mm):
    return 215.3 * i ** 2 * (w_mm / MIL) ** -1.15 * (t_mm / MIL) ** -1.0


def brooks_imax(w_mm, t_mm, dt=10.0):
    return math.sqrt(dt * (w_mm / MIL) ** 1.15 * (t_mm / MIL) / 215.3)


def analyse(C, case, src_nodes, sinks, label, sense=None):
    """Solve one circuit; return the table rows and the per-net current figures.  The current leaves the first source
    pin (the others are its own copper); drops are taken from the sense node (the regulator's SNS pin: it holds that
    node, so copper between its OUT pins and SNS costs nothing at the loads)."""
    v = C.solve(src_nodes, [(n, a) for n, a, _ in sinks])
    if sense is not None:
        v = v - np.mean(v[np.atleast_1d(sense)])
        C.v = v
    lumped_drop = 0.0
    lumped = []
    for a, b, g, lab in C.extra:
        dv = abs(v[a] - v[b])
        lumped.append(dict(part=lab, mv=round(1e3 * dv, 2)))
        lumped_drop += dv
    rows = []
    sn0 = sense if sense is not None else src_nodes
    for nodes, amps, name in sinks:
        drop = -np.nanmin(v[np.atleast_1d(nodes)])
        # (S3b) only the series parts on this load's own path from the sense node: a regulator sensing after its shunt
        # (the +3V3 and +1V2 bucks' feedback, U1307/U1308's SNS on their outputs) holds the shunt inside its loop
        on_path = sum(mv for key, mv, ln in C.drop_path(sn0, nodes) if key[1] == "part") / 1e3
        cu = drop - on_path
        rows.append(dict(load=name, ma=round(1e3 * amps, 1), drop_mv=round(1e3 * drop, 2), copper_mv=round(1e3 * cu, 2),
                         copper_pct=round(100 * cu / case["v"], 3), parts_mv=round(1e3 * on_path, 2)))
    worst = max(range(len(sinks)), key=lambda k: -np.nanmin(v[np.atleast_1d(sinks[k][0])]))
    path = []
    if sense is not None or True:
        sn = sense if sense is not None else src_nodes
        for key, mv, ln in C.drop_path(sn, sinks[worst][0]):
            if mv >= 0.05:
                path.append(dict(net=key[0], what=key[1], layer=key[2], width_mm=key[3], length_mm=round(ln, 1),
                                 mv=round(mv, 2)))
    heat = []
    for net, m in C.models.items():
        I = np.abs(C.edge_currents(net))
        if not len(I):
            continue
        t_layer = np.array([S.CU_T[S.LAYERS[l % 10]] if k != 2 else 0 for l, k in zip(m.elayer, m.kind)])
        # tracks
        tr = m.kind == 1
        if tr.any():
            dts = np.array([brooks_dt(i, w, t) for i, w, t in zip(I[tr], m.width[tr], t_layer[tr])])
            k = int(np.argmax(dts))
            j = np.nonzero(tr)[0][k]
            heat.append(dict(net=net.split("/")[-1], what="track", amps=round(float(I[j]), 3), width_mm=float(m.width[j]),
                             layer=S.LAYERS[int(m.elayer[j])], dT_C=round(float(dts[k]), 2),
                             imax_10C=round(brooks_imax(m.width[j], t_layer[j]), 2),
                             at=(round(float(m.x[m.a[j]]), 2), round(float(m.y[m.a[j]]), 2))))
        zc = np.r_[m.zone_cell, np.zeros(m.n - m.n_cells, bool)]
        sh = (m.kind == 0) & zc[m.a] & zc[m.b]
        if sh.any():
            K = I[sh] / m.h                 # A per mm of width
            k = int(np.argmax(K))
            j = np.nonzero(sh)[0][k]
            lay = S.LAYERS[int(m.elayer[j])]
            # the current entering the pour: the largest edge-cut total is hard; take the net's whole current
            itot = sum(a for _, a, _ in sinks)
            weff = max(itot / K[k], m.h)
            heat.append(dict(net=net.split("/")[-1], what="pour", amps=round(itot, 3), K_A_per_mm=round(float(K[k]), 3),
                             layer=lay, w_eff_mm=round(weff, 2), dT_C=round(brooks_dt(itot, weff, S.CU_T[lay]), 2),
                             at=(round(float(m.x[m.a[j]]), 2), round(float(m.y[m.a[j]]), 2))))
        br = m.kind == 2
        if br.any():
            j = np.nonzero(br)[0][int(np.argmax(I[br]))]
            heat.append(dict(net=net.split("/")[-1], what="via", amps=round(float(I[j]), 3), drill_mm=float(m.width[j]),
                             limit_a=1.0, at=(round(float(m.x[m.a[j]]), 2), round(float(m.y[m.a[j]]), 2))))
    return dict(rail=label, v=case["v"], limit_pct=case["limit_pct"], loads=rows, lumped=lumped, heat=heat,
                worst_path=dict(load=sinks[worst][2], steps=path))


def resolve_pins(B, ref, pins, last_net):
    """None: every pin of the part on the rail's last net; a net name: every pin on that net; else the list."""
    if pins is None or isinstance(pins, str):
        net = B.net(pins) if isinstance(pins, str) else last_net
        return sorted(set(p["num"] for p in B.pads_by_ref[ref] if p["net"] == net))
    return pins


def run_rail(B, case, h, temp, landing=False):
    nets = [B.net(n) for n in case["nets"]]
    C = Circuit(B, nets, h=h, temp_c=temp)
    for pa, pb, r, lab in case["lumped"]:
        C.lumped(pa, pb, r, lab)
    src = C.pad_cells(case["source"][0], case["source"][1])
    sense = C.pads(*case["sense"]) if "sense" in case else None
    keep = _reach(C, src)
    sense_note = None
    if sense is not None and not keep[np.atleast_1d(np.asarray(sense, dtype=int))].any():
        # (pod power helper, 2026-11-27: an int cast, so a sense part absent from the board, an empty list, lands here)
        # (S3b) the SNS pin not yet joined to the OUT pins' copper (a planned board): the drop is taken from the OUT pin
        sense, sense_note = None, "SNS pin not joined; drop from the OUT pin"
    sinks, landed = [], {}
    for ref, pins, amps, name in case["sinks"]:
        if ref in case.get("optional", ()) and ref not in B.pads_by_ref:
            continue                                # (pod agent 24, 2026-12-11) a revision-10 load on an older board
        own = [B.net(pins)] if isinstance(pins, str) else [B.net(n) for n in case["nets"]]   # (S3b) its own net
        pins = resolve_pins(B, ref, pins, nets[-1])
        nodes = C.pad_cells(ref, pins)
        if not nodes:
            raise KeyError("%s %s: no node" % (ref, pins))
        if landing and not keep[np.asarray(nodes)].any():
            # (S3b) a planned board: the power-class hop lands on the load's decoupling or pour within 6 mm (gen/routes
            # route_pads); the last link to the chip's pins is the router's.  Draw the load's current there instead.
            prox, where = _landing(B, C, keep, ref, own)
            if not prox:
                landed[name] = "not joined"
                continue
            nodes, landed[name] = prox, where
        sinks.append((nodes, amps, name))
    if not sinks:
        raise RuntimeError("no load joined to the source")
    res = analyse(C, case, src, sinks, case["rail"], sense=sense)
    for r in res["loads"]:
        if r["load"] in landed:
            r["landing"] = landed[r["load"]]
    for name, why in landed.items():
        if why == "not joined":
            res["loads"].append(dict(load=name, ma=0.0, drop_mv=float("nan"), copper_mv=float("nan"),
                                     copper_pct=float("nan"), landing="not joined"))
    itot = sum(a for _, a, _ in sinks)
    res["hot"] = hot_spots(C, fault_scale=(case["fault_a"] / itot) if case.get("fault_a") and itot > 0 else None)
    res["via_currents"] = via_currents(C)
    if case.get("fault_a"):
        res["fault_a"] = case["fault_a"]
    if sense_note:
        res["sense_note"] = sense_note
    if case.get("waiver"):                    # (pod power helper, 2026-11-27) a recorded waiver: (note, ceiling %)
        res["waiver"] = dict(note=case["waiver"][0], ceiling_pct=case["waiver"][1])
    return res, C


def _reach(C, src):
    """Nodes joined to the source (bool per node).  Every source pin counts (Circuit.solve ties them: a regulator's OUT
    pins 9 and 10 are one node inside the part), as the solve does."""
    from scipy.sparse.csgraph import connected_components
    nc, comp = connected_components(abs(C.matrix()) > 0, directed=False)
    return np.isin(comp, np.unique(comp[np.atleast_1d(src)]))


def _landing(B, C, keep, ref, nets, reach=6.0):
    """The joined pads of two-pad parts on the rail's nets within `reach` mm of `ref` (where gen/routes.route_pads lands a
    whole chip's hop), nearest first; ([nodes], "C123.1 at 2.1 mm, ...")."""
    f = B.fps.get(ref)
    if f is None:
        return [], ""
    cand = []
    for net in nets:
        for p in B.pads.get(net, []):
            if p["ref"] == ref or len(B.pads_by_ref[p["ref"]]) != 2:
                continue
            d = math.hypot(p["x"] - f["x"], p["y"] - f["y"])
            if d >= reach:
                continue
            nodes = [n for n in C.pad_cells(p["ref"], [p["num"]]) if keep[n]]
            if nodes:
                cand.append((d, p["ref"] + "." + p["num"], nodes))
    cand.sort()
    out = [n for _, _, ns in cand for n in ns]
    return sorted(set(out)), ", ".join("%s at %.1f mm" % (w, d) for d, w, _ in cand[:4])


def via_currents(C, floor_a=0.0):
    """(the coordinator, 2026-12-10) every via's barrel current, the largest over its layer pieces: [{net, at, drill_mm,
    amps}] for each over floor_a (all of them by default: a modelled via at 0 A differs from one not modelled), so tools/rc3/power_vias_dc.py can judge checks.py's power_vias items by the solved
    current, not by the rail's whole current shared among its neighbours."""
    out = []
    for net, m in C.models.items():
        I = np.abs(C.edge_currents(net))
        if not len(I):
            continue
        seen = {}
        for j in np.nonzero(m.kind == 2)[0]:
            xy = (round(float(m.x[m.a[j]]), 2), round(float(m.y[m.a[j]]), 2))
            if xy not in seen or I[j] > seen[xy][0]:
                seen[xy] = (float(I[j]), float(m.width[j]))
        out += [dict(net=net.split("/")[-1], at=xy, drill_mm=d, amps=round(a, 3))
                for xy, (a, d) in seen.items() if a >= floor_a]
    return sorted(out, key=lambda r: -r["amps"])


def hot_spots(C, dt=10.0, via_a=1.0, short_mm=3.0, fault_scale=None, dt_fault=40.0):
    """Every track run over IPC-2152's 10 C rise and every barrel over 1.0 A (spec (c), (d)).  A run is the joined
    pieces of one net, layer and width over the limit; under 3 mm it is flagged short.  fault_scale (the limiter's
    maximum over the rail's load current): each run is also judged at its current scaled by it, against 40 C
    (SIMULATION_PLAN 5, the fault-case limit; short runs are judged by it, long ones by both)."""
    if fault_scale:
        dt_sel = min(dt, dt_fault / fault_scale ** 2)     # a run under 10 C can still pass 40 C at the fault
    import collections
    out = []
    for net, m in C.models.items():
        I = np.abs(C.edge_currents(net))
        if not len(I):
            continue
        short = net.split("/")[-1]
        tr = np.nonzero(m.kind == 1)[0]
        sel = dt_sel if fault_scale else dt
        bad = [j for j in tr if brooks_dt(I[j], m.width[j], S.CU_T[S.LAYERS[int(m.elayer[j])]]) > sel]
        # join over-limit pieces sharing a node, per layer and width
        par = {}
        def find(u):
            while par.setdefault(u, u) != u:
                par[u] = par[par[u]]
                u = par[u]
            return u
        for j in bad:
            key = (int(m.elayer[j]), float(m.width[j]))
            par[find((key, int(m.a[j])))] = find((key, int(m.b[j])))
        runs = collections.defaultdict(list)
        for j in bad:
            runs[find(((int(m.elayer[j]), float(m.width[j])), int(m.a[j])))].append(j)
        for js in runs.values():
            j0 = max(js, key=lambda j: I[j])
            lay = S.LAYERS[int(m.elayer[j0])]
            ln = float(sum(m.length[j] for j in js))
            row = dict(net=short, what="track", layer=lay, width_mm=float(m.width[j0]), amps=round(float(I[j0]), 3),
                       length_mm=round(ln, 2), dT_C=round(brooks_dt(I[j0], m.width[j0], S.CU_T[lay]), 1),
                       imax_10C=round(brooks_imax(m.width[j0], S.CU_T[lay]), 2), short=ln < short_mm,
                       at=(round(float(m.x[m.a[j0]]), 2), round(float(m.y[m.a[j0]]), 2)))
            row["fail_op"] = (not row["short"]) and row["dT_C"] > dt
            if fault_scale:
                row["fault_amps"] = round(float(I[j0]) * fault_scale, 2)
                row["dT_fault_C"] = round(brooks_dt(I[j0] * fault_scale, m.width[j0], S.CU_T[lay]), 1)
                row["fail_fault"] = row["dT_fault_C"] > dt_fault
                row["imax_fault_40C"] = round(brooks_imax(m.width[j0], S.CU_T[lay], dt_fault), 2)
            if row["fail_op"] or row.get("fail_fault") or row["dT_C"] > dt:
                out.append(row)
        br = np.nonzero(m.kind == 2)[0]
        seen = {}
        for j in br:
            if I[j] <= via_a + 1e-3:            # the 1.0 A limit itself passes
                continue
            xy = (round(float(m.x[m.a[j]]), 2), round(float(m.y[m.a[j]]), 2))
            if xy not in seen or I[j] > seen[xy][0]:
                seen[xy] = (float(I[j]), float(m.width[j]))
        for xy, (a, d) in seen.items():
            out.append(dict(net=short, what="via", drill_mm=d, amps=round(a, 3), limit_a=via_a, at=xy))
    out.sort(key=lambda r: -(r.get("dT_C", 0) + 10 * r["amps"] * (r["what"] == "via")))
    return out


def run_heaters(B, case, h, temp):
    """Each link of each string, pad to pad, at the string's current; then the emitter line to its sense resistor."""
    out = []
    for s, parts in case["strings"].items():
        chain = parts + [case["sense"][s]]
        for p, q in zip(chain[:-1], chain[1:]):
            shared = set(x["net"] for x in B.pads_by_ref[p]) & set(x["net"] for x in B.pads_by_ref[q])
            shared -= {B.net("+5V"), "GND"}
            for net in shared:
                C = Circuit(B, [net], h=h, temp_c=temp)
                pa = [x for x in B.pads_by_ref[p] if x["net"] == net]
                pb = [x for x in B.pads_by_ref[q] if x["net"] == net]
                na = C.pad_cells(p, [x["num"] for x in pa])
                nb = C.pad_cells(q, [x["num"] for x in pb])
                # (Pod layout agent 11, 2026-12-01) amps and v may be per string ({string: value}): RC3's 3.3 V group
                amps, v = (case[k][s] if isinstance(case[k], dict) else case[k] for k in ("amps", "v"))
                fake = dict(v=v, limit_pct=case["limit_pct"])
                try:
                    r = analyse(C, fake, na, [(nb, amps, "%s -> %s" % (p, q))],
                                "heater %d %s" % (s, net.split("/")[-1]))
                    r["via_currents"] = via_currents(C)   # (the coordinator, 2026-12-11) for power_vias_dc.py
                except RuntimeError as e:
                    r = dict(rail="heater %d %s" % (s, net.split("/")[-1]), error=str(e),
                             loads=[dict(load="%s -> %s" % (p, q), drop_mv=float("nan"))], heat=[])
                    print("MODEL GAP:", r["rail"], e)
                out.append(r)
    return out


def plot_rail(C, res, path, title):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.collections import LineCollection
    v = C.v * 1e3
    lays = []
    for net, m in C.models.items():
        for li in sorted(set(m.li.tolist())):
            if li not in lays:
                lays.append(li)
    lays = sorted(lays)
    fig, axs = plt.subplots(1, len(lays), figsize=(3.2 * len(lays) + 1.2, 6.0), squeeze=False)
    vmin = np.nanmin(v)
    # (S3b) the rail's own copper, 3 mm round it (the whole board made a 1 mm island a dot)
    xs = np.concatenate([m.x for m in C.models.values()])
    ys = np.concatenate([m.y for m in C.models.values()])
    bx0, by0, bx1, by1 = C.B.bbox
    x0, y0 = max(bx0, xs.min() - 3), max(by0, ys.min() - 3)
    x1, y1 = min(bx1, xs.max() + 3), min(by1, ys.max() + 3)
    for ax, li in zip(axs[0], lays):
        for net, m in C.models.items():
            o = C.off[net]
            sel = (m.li == li) & (np.arange(m.n) < m.n_cells)
            if sel.any():
                ms = max(0.3, (m.h * 4.5 * 72 / max(x1 - x0, y1 - y0)) ** 2)
                sc = ax.scatter(m.x[sel], m.y[sel], c=v[o:o + m.n][sel], s=ms, marker="s", cmap="viridis_r",
                                vmin=vmin, vmax=0, linewidths=0)
            tr = (m.kind == 1) & (m.elayer == li)
            if tr.any():
                seg = np.stack([np.c_[m.x[m.a[tr]], m.y[m.a[tr]]], np.c_[m.x[m.b[tr]], m.y[m.b[tr]]]], axis=1)
                lc = LineCollection(seg, array=0.5 * (v[m.a[tr] + o] + v[m.b[tr] + o]), cmap="viridis_r",
                                    linewidths=1.2)
                lc.set_clim(vmin, 0)
                ax.add_collection(lc)
        ax.set_xlim(x0, x1)
        ax.set_ylim(y1, y0)
        ax.set_aspect("equal")
        ax.set_title(S.LAYERS[li], fontsize=9)
        ax.tick_params(labelsize=7)
    sm = matplotlib.cm.ScalarMappable(cmap="viridis_r", norm=matplotlib.colors.Normalize(vmin, 0))
    cb = fig.colorbar(sm, ax=axs[0].tolist(), shrink=0.8)
    cb.set_label("mV from the source")
    fig.suptitle(title, fontsize=10)
    fig.savefig(path, dpi=130)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--board", default="pod", choices=["pod", "ecp5"])
    ap.add_argument("--pcb-json", default=None)
    ap.add_argument("--h", type=float, default=0.1)
    ap.add_argument("--apart", action="store_true", help="keep separate pieces of one net apart, however near (network.APART)")
    ap.add_argument("--temp", type=float, default=70.0)
    ap.add_argument("--json", default=None)
    ap.add_argument("--plots", default=None)
    ap.add_argument("--only", default=None)
    ap.add_argument("--widen", action="append", default=[],
                    help="what-if: NET:W[:LAYER] sets that net's tracks of 0.35 mm or wider (not the pin necks) to at "
                         "least W mm (on LAYER only if given); repeatable")
    ap.add_argument("--tag", default="", help="named into the plots and JSON (pi_dc_<board>_<tag>_<rail>.png)")
    ap.add_argument("--landing", action="store_true",
                    help="planned boards: a load whose pins the hops have not reached draws its current at the hop's "
                         "landing (its decoupling within 6 mm)")
    a = ap.parse_args()
    root = os.path.dirname(os.path.dirname(HERE))
    if a.board == "pod":
        import cases_pod as CS
        js = a.pcb_json or os.path.join(root, "build", "pi", "pod.json")
        plots = a.plots or os.path.join(root, "docs", "images", "sim")
    else:
        import cases_ecp5 as CS
        js = a.pcb_json or os.path.join(root, "build", "pi", "ecp5.json")
        plots = a.plots or os.path.join(root, "docs", "images", "ecp5", "sim")
    os.makedirs(plots, exist_ok=True)
    B = Board(js)
    import network
    network.APART = a.apart
    for spec in a.widen:
        f = spec.split(":")
        net, w = B.net(f[0]), float(f[1])
        lay = f[2] if len(f) > 2 else None
        B.tracks[net] = [(l, x1, y1, x2, y2, max(ww, w) if ww >= 0.35 and (lay is None or l == lay) else ww)
                         for (l, x1, y1, x2, y2, ww) in B.tracks[net]]
    out = dict(board=a.board, pcb=B.d["pcb"], h_mm=a.h, copper_c=a.temp, rails=[], heaters=[], pins=[], widen=a.widen)
    for case in CS.cases(root):
        if a.only and case["rail"] != a.only:
            continue
        if case.get("pin_total"):
            out["pins"].append(pin_total(case, B))
        if case["rail"] == "heaters":
            out["heaters"] = run_heaters(B, case, a.h, a.temp)
            continue
        try:
            res, C = run_rail(B, case, a.h, a.temp, landing=a.landing)
        except (RuntimeError, KeyError) as e:
            print("MODEL GAP: %s: %s" % (case["rail"], str(e)[:200]))
            out["rails"].append(dict(rail=case["rail"], error=str(e)[:400]))
            continue
        out["rails"].append(res)
        if plots:
            p = os.path.join(plots, "pi_dc_%s_%s%s.png" % (a.board, a.tag + "_" if a.tag else "",
                                                          case["rail"].replace("+", "").lower()))
            plot_rail(C, res, p, "%s DC drop at %g C copper (%s)" % (case["rail"], a.temp, a.board))
            res["plot"] = os.path.relpath(p, root)
    report(out)
    if a.json or True:
        dst = a.json or os.path.join(root, "build", "pi", "dc_%s%s.json" % (a.board, "_" + a.tag if a.tag else ""))
        # (power helper 2 of DroneChirp-ECP5, 2026-11-26) numpy scalars (the IPC rows' bools and float64s) as Python's:
        # the dump stopped at the first np.bool_ on pw2_2 and wrote no JSON
        json.dump(out, open(dst, "w"), indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o))
        print("->", dst)


def pin_total(case, B=None):
    """(helper to Pod layout agent 20, 2026-12-09) The whole current through a case's source pin: its sinks (all of
    them, joined or not: this is the budget) and its "extra" loads, against the pin's limit.  (pod agent 24) An
    "optional" sink whose part is not on the board B is left out, as run_rail leaves it."""
    pt = case["pin_total"]
    opt = set(case.get("optional", ()))
    rows = [dict(load=n, ma=round(1e3 * a, 2)) for r, _, a, n in case["sinks"]
            if not (r in opt and B is not None and r not in B.pads_by_ref)] + \
        [dict(load=n, ma=round(1e3 * a, 2), drawn=False) for a, n in pt.get("extra", [])]
    amps = sum(r["ma"] for r in rows) / 1e3
    return dict(rail=case["rail"], pin=pt["pin"], what=pt.get("what", ""), amps=round(amps, 4), limit_a=pt["limit_a"],
                of_a=pt.get("of_a"), loads=rows, verdict="PASS" if amps <= pt["limit_a"] + 1e-9 else "FAIL")


def report(out):
    print("DC drop at %g C copper, h = %g mm (%s)" % (out["copper_c"], out["h_mm"], out["pcb"]))
    for r in out["rails"]:
        if "error" in r:
            print("\n%s: NOT SOLVED (%s)" % (r["rail"], r["error"][:120]))
            continue
        worst = max((d for d in r["loads"] if d["copper_pct"] == d["copper_pct"]), key=lambda d: d["copper_pct"])
        ok = worst["copper_pct"] <= r["limit_pct"]
        verdict = "PASS" if ok else "FAIL"
        wv = r.get("waiver")                  # (pod power helper) over the limit but within a recorded waiver's ceiling
        if wv and not ok and worst["copper_pct"] <= wv["ceiling_pct"]:
            verdict = "WAIVED (%.1f %% <= %g %%; %s)" % (worst["copper_pct"], wv["ceiling_pct"], wv["note"])
        elif wv and not ok:
            verdict = "FAIL (past the waiver's %g %% ceiling; %s)" % (wv["ceiling_pct"], wv["note"])
        r["verdict"] = verdict.split(" ")[0]
        if r.get("sense_note"):
            print("\n(%s: %s)" % (r["rail"], r["sense_note"]), end="")
        print("\n%s (limit %g %% copper): worst %s %.2f mV copper = %.3f %% -> %s; lumped %s" % (
            r["rail"], r["limit_pct"], worst["load"], worst["copper_mv"], worst["copper_pct"], verdict,
            ", ".join("%s %.1f mV" % (d["part"], d["mv"]) for d in r["lumped"])))
        for d in r["loads"]:
            print("   %-32s %6.1f mA  total %7.2f mV  copper %7.2f mV (%.3f %%)%s" % (
                d["load"], d["ma"], d["drop_mv"], d["copper_mv"], d["copper_pct"],
                "  [at the hop's landing: %s]" % d["landing"] if "landing" in d else ""))
        for st in r["worst_path"]["steps"]:
            print("   path to %s: %-10s %-5s %-6s w %.2f  %6.1f mm  %6.2f mV" % (
                r["worst_path"]["load"], st["net"][:10], st["what"], st["layer"], st["width_mm"], st["length_mm"], st["mv"]))
        for hh in r["heat"]:
            if hh.get("dT_C", 0) > 10 or hh.get("amps", 0) > hh.get("limit_a", 9):
                print("   HOT:", hh)
        for hh in r.get("hot", []):
            if hh["what"] == "track":
                fl = ("FAIL" if hh.get("fail_op") or hh.get("fail_fault") else "ok  ")
                ft = (" | fault %.2f A: %5.1f C (40 C at %.2f A)%s" % (hh["fault_amps"], hh["dT_fault_C"], hh["imax_fault_40C"],
                      " FAIL" if hh["fail_fault"] else "")) if "dT_fault_C" in hh else ""
                print("   %s IPC: %-10s %-5s w %.2f  %.3f A  %5.1f mm%s  dT %5.1f C (10 C at %.2f A)%s at %s" % (
                    fl, hh["net"][:10], hh["layer"], hh["width_mm"], hh["amps"], hh["length_mm"],
                    " (short)" if hh["short"] else "", hh["dT_C"], hh["imax_10C"], ft, hh["at"]))
            else:
                print("   via over 1.0 A: %-10s drill %.2f  %.3f A at %s" % (hh["net"][:10], hh["drill_mm"], hh["amps"],
                                                                         hh["at"]))
    for p in out.get("pins", []):
        big = sorted(p["loads"], key=lambda d: -d["ma"])
        print("\n%s pin %s (limit %g A %s%s): total %.3f A -> %s; %s" % (
            p["rail"], p["pin"], p["limit_a"], p["what"], (", of %g A" % p["of_a"]) if p.get("of_a") else "", p["amps"],
            p["verdict"], ", ".join("%s %.1f mA%s" % (d["load"], d["ma"], "" if d.get("drawn", True) else " (not drawn)")
                                    for d in big)))
    if out["heaters"]:
        print("\nheater links:")
        for r in out["heaters"]:
            hh = max((x for x in r["heat"] if "dT_C" in x), key=lambda x: x["dT_C"], default=None)
            print("   %-28s %s drop %.2f mV; hottest %s" % (r["rail"], r["loads"][0]["load"], r["loads"][0]["drop_mv"], hh))


if __name__ == "__main__":
    main()
