#!/usr/bin/env python3
"""heater_pm.py - the heater loops' phase margin with any pass device, sense and string, for each group type of both
boards (simulation agent S6, 2026-12-01; shared, sim/spice).

The loop is the boards' (gen/sch_heat.py): a TLV9064 section drives the pass FET's gate through R_G; the sense
resistor carries the set point as current; 1 k from the sense node to the inverting input, 1 nF C0G from the output to
it.  Here the string's supply and the op-amp's supply are separate sources, so the pod's 3.3 V group (its string on
3.3 V, its op-amp on the pod's +5V) is the same deck.  Two answers for each group type:

  ngspice   TI's TLV9062 macromodel (rev E) and the FET's data-sheet stand-in at its corners (heater_headroom.py's
            params(): typical, and the worst part pinned to the threshold and RDS(on) maxima; -20, 25 and 100 C), its
            capacitances at SA2's figures and at the high bracket (Cgs 330 pF, Cgd up to 560 pF: Nexperia's own model),
            and Nexperia's own BUK98150-55A model (typical, 25 C) where the file is held.  The operating point by a
            transient run to rest (SA2's walk_tran), then the loop gain by the probe at the inverting input
            (T = -V(n)/V(inm)), crossover, phase and gain margin, and the set point's closed-loop peaking.  A point
            whose op-amp is at its rail (the loop saturated: the low supply at full scale) has no loop to measure and is
            marked so.
  nodal     the cautious figure: heater_loop_spice.nodal() over corners of the op-amp (Aol 100/115 dB, GBW 7/10/13 MHz,
            second pole 1.0/1.43/2.0 x GBW: 45/55/63 deg as a follower, Zo 70/100/150 ohm) and of the device (gm from
            10 mA to the group's full scale cold, Cgs 200/330 pF, Cgd 40/150/400/560 pF), the group's own sense and
            string (Schematic agent 2's nodal_corners.py, with the sense and the string made the group's).

    ~/.local/micromamba/envs/em/bin/python sim/spice/heater_pm.py [--groups ecp5_5v,pod_5v,pod_3v3] [--rg 220]
        [--device BUK98150|BSP295] [--out DIR]
Writes DIR/heater_pm_<device>_rg<R>.json and .txt (default build/spice).
"""
import argparse
import itertools
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import heater_loop_spice as H      # noqa: E402  (ngspice_lib, find_model, pm_of, closed, nodal)
import heater_headroom as HH       # noqa: E402  (the device corners)

# group types: sense, string, the string's supplies and the op-amp's (paired low / nominal / high), set points (A)
GROUPS = {
    "ecp5_5v": dict(rs=1.0, rstr=7.5, sup=[(4.58, 4.59), (5.0, 5.0), (5.5, 5.5)], fs=0.553,
                    sets=(0.01, 0.10, 0.324, 0.50, 0.553), note="ECP5, each of four: 5 x 1.5 ohm, 1 ohm sense"),
    "pod_5v": dict(rs=0.5, rstr=7.5, sup=[(4.30, 4.31), (5.0, 5.0), (5.5, 5.5)], fs=0.553,
                   sets=(0.01, 0.10, 0.344, 0.50, 0.553), note="pod RC3, each of three on 5 V: 5 x 1.5 ohm, 0.5 ohm sense"),
    "pod_3v3": dict(rs=0.5, rstr=2.8, sup=[(3.115, 4.31), (3.3, 5.0), (3.465, 5.5)], fs=0.831,
                    sets=(0.01, 0.10, 0.40, 0.525, 0.75, 0.831),
                    note="pod RC3, the 3.3 V group: 5 x 0.56 ohm (T1's example), 0.5 ohm sense; op-amp on the pod's +5V"),
}
CAP_HI = dict(cgs=330e-12, cgdmax=560e-12)


def deck(dev_text, dev_inst, rs, rstr, vstr, vop, iset, rg, step=False):
    return "\n".join([
        "heater loop (heater_pm.py)",
        ".include " + H.find_model("TLV9062_ti/tlv9062.lib"),
        dev_text,
        "vstr sup 0 dc %g" % vstr,
        "vop opv 0 dc %g" % vop,
        "vset set 0 dc %g ac 0" % (iset * rs),
        "xu1 set inm opv 0 o TLV9062",
        "vinj n inm dc 0 ac 0",
        "cf o n 1n",
        "rf e n 1k",
        "rg o g %g" % rg,
        dev_inst,
        "rs e 0 %g" % rs,
        "rstr sup d %g" % rstr,
        ".end"])


def run_point(ng, dev_text, dev_inst, g, vstr, vop, iset, rg):
    t = deck(dev_text, dev_inst, g["rs"], g["rstr"], vstr, vop, iset, rg)
    ng.load(t)
    ng.cmd("tran 2u 5m uic")
    vals = {}
    for v in ng.vectors():
        if "#" in v or "@" in v or v in ("time", "set"):
            continue
        x = ng.vec(v)
        if len(x) and np.isfinite(x[-1].real):
            vals[v] = float(x[-1].real)
    if "e" not in vals:
        return dict(error="no transient")
    items = ["v(%s)=%.6g" % kv for kv in vals.items()]
    ns = "\n".join((".nodeset " if k == 0 else "+ ") + " ".join(items[k:k + 6]) for k in range(0, len(items), 6))
    ng.load(t.replace("\n.end", "\n" + ns + "\n.end"))
    ng.cmd("op")
    if not len(ng.vec("v(e)")):
        return dict(error="no operating point")
    ve, vo, vd = (float(ng.vec(n)[0].real) for n in ("v(e)", "v(o)", "v(d)"))
    r = dict(i=ve / g["rs"], v_opamp=vo, vds=vd - ve, regulates=bool(abs(ve - iset * g["rs"]) < 0.002 + 0.01 * iset * g["rs"]))
    if not r["regulates"] or vo > vop - 0.06:
        r["saturated"] = True
        return r
    ng.cmd("alter vinj ac=1")
    ng.cmd("ac dec 200 100 200meg")
    f = ng.vec("frequency").real
    T = -ng.vec("v(n)") / ng.vec("v(inm)")
    fc, pm, gmg = H.pm_of(f, T)
    ng.cmd("alter vinj ac=0")
    ng.cmd("alter vset ac=1")
    ng.cmd("ac dec 200 100 200meg")
    pk, bw = H.closed(f, ng.vec("v(e)"))
    r.update(fc_mhz=fc and fc / 1e6, pm=pm, gm_db=gmg, peak_db=pk, bw_khz=bw and bw / 1e3)
    return r


def devices(name, dvs):
    out = []
    for corner in ("TYP", "WC"):
        for T in (-20, 25, 100):
            p = HH.params(name, corner, T, dvs[name] if corner == "WC" else 0.0)
            out.append(("%s %s %d C" % (name, corner, T), HH.model_line("mdev", name, p), "m1 d g e mdev"))
    # the high capacitance bracket, worst part, cold (the highest gm with the most gate charge)
    d = dict(HH.DEV[name])
    HH.DEV[name] = dict(d, cgs=CAP_HI["cgs"], cgdmax=CAP_HI["cgdmax"])
    p = HH.params(name, "WC", -20, dvs[name])
    out.append(("%s WC -20 C, Cgs 330 / Cgd 560 pF" % name, HH.model_line("mdev", name, p), "m1 d g e mdev"))
    p = HH.params(name, "TYP", -20, 0.0)
    out.append(("%s TYP -20 C, Cgs 330 / Cgd 560 pF" % name, HH.model_line("mdev", name, p), "m1 d g e mdev"))
    HH.DEV[name] = d
    if name in HH.VENDOR:
        fn, sub = HH.VENDOR[name]
        path = next((os.path.join(dd, fn) for dd in HH.MODEL_DIRS if os.path.exists(os.path.join(dd, fn))), None)
        if path:
            out.append(("%s (Nexperia's model) 25 C" % name, ".include " + path, "x1 d g e " + sub))
    return out


def nodal_sweep(g, rg, gms):
    s = 2j * np.pi * H.F
    by, pk_max, pk_at, n = {}, -1.0, None, 0
    rls = (g["rstr"] * 0.98, g["rstr"] * 1.03)
    for A0db, gbw, r2, ro, gm, cgs, cgd, rl in itertools.product((100, 115), (7e6, 10e6, 13e6), (1.0, 1.43, 2.0),
                                                               (70, 100, 150), gms, (200e-12, 330e-12),
                                                               (40e-12, 150e-12, 400e-12, 560e-12), rls):
        A0 = 10 ** (A0db / 20)
        aol = A0 / ((1 + s / (2 * np.pi * gbw / A0)) * (1 + s / (2 * np.pi * r2 * gbw)))
        T, Hc = H.nodal(aol, np.full(len(s), ro + 0j), rg, rl, gm, cgs, cgd, rs=g["rs"])
        fc, m, _ = H.pm_of(H.F, T)
        pk = H.closed(H.F, Hc)[0]
        by.setdefault(r2, []).append(m)
        n += 1
        if pk > pk_max:
            pk_max, pk_at = pk, dict(gm=gm, cgs_pf=round(cgs * 1e12), cgd_pf=round(cgd * 1e12), rl=round(rl, 2),
                                     gbw_mhz=gbw / 1e6, ro=ro)
    return dict(corners=n, min_pm_by_follower={"45": min(by[1.0]), "55": min(by[1.43]), "63": min(by[2.0])},
                worst_peaking_db=pk_max, at=pk_at)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--groups", default="ecp5_5v,pod_5v,pod_3v3")
    ap.add_argument("--rg", type=float, default=220.0)
    ap.add_argument("--device", default="BUK98150")
    ap.add_argument("--out", default=os.path.join(ROOT, "build", "spice"))
    a = ap.parse_args()
    sim = HH.Sim()
    dvs = HH.build_devices(sim, {})                 # each device's threshold shift for its worst part
    ng = sim.ng
    res = dict(device=a.device, rg=a.rg, groups={})
    lines = []
    for gname in a.groups.split(","):
        g = GROUPS[gname]
        pts = []
        for dname, dtext, dinst in devices(a.device, dvs):
            for vstr, vop in g["sup"]:
                for iset in g["sets"]:
                    try:
                        r = run_point(ng, dtext, dinst, g, vstr, vop, iset, a.rg)
                    except Exception as e:  # noqa: BLE001
                        r = dict(error=str(e)[:100])
                    r.update(device=dname, vstr=vstr, vop=vop, iset=iset)
                    pts.append(r)
        ok = [p for p in pts if "pm" in p and p["pm"] is not None]
        # the nodal sweep's gm range: from the operating points (dI/dVgs at the device is not printed by a subcircuit;
        # the stand-ins' gm at 10 mA and at full scale cold bound it)
        gm_lo, gm_hi = 0.02, 4.0 if g["fs"] > 0.6 else 3.2
        gms = (gm_lo, 0.2, 1.0, 2.2, gm_hi) if gm_hi < 3.5 else (gm_lo, 0.2, 1.0, 2.2, 3.2, gm_hi)
        nod = nodal_sweep(g, a.rg, gms)
        res["groups"][gname] = dict(note=g["note"], points=pts, nodal=nod,
                                    spice_min_pm=min(p["pm"] for p in ok) if ok else None,
                                    spice_max_peak_db=max(p["peak_db"] for p in ok) if ok else None)
        lines.append("== %s (%s), R_G %g ohm, %s" % (gname, g["note"], a.rg, a.device))
        lines.append("   ngspice (TI's op-amp): %d points with a loop, %d saturated, %d failed; phase margin %.1f-%.1f deg, "
                     "gain margin >= %.1f dB, peaking <= %.2f dB" % (
                         len(ok), sum(1 for p in pts if p.get("saturated")), sum(1 for p in pts if "error" in p),
                         min(p["pm"] for p in ok), max(p["pm"] for p in ok),
                         min(p["gm_db"] for p in ok if p["gm_db"] is not None), max(p["peak_db"] for p in ok)))
        w = min(ok, key=lambda p: p["pm"])
        lines.append("   its worst point: %s, string %.3f V, op-amp %.2f V, %.3f A: PM %.1f deg at %.2f MHz" % (
            w["device"], w["vstr"], w["vop"], w["iset"], w["pm"], w["fc_mhz"]))
        for dn in sorted(set(p["device"] for p in ok)):
            q = [p for p in ok if p["device"] == dn]
            lines.append("     %-44s PM %.1f-%.1f, peaking <= %.2f dB" % (dn, min(p["pm"] for p in q), max(p["pm"] for p in q),
                                                                     max(p["peak_db"] for p in q)))
        for p in pts:
            if "error" in p:
                lines.append("     FAILED: %s %.3f V %.3f A: %s" % (p["device"], p["vstr"], p["iset"], p["error"]))
        lines.append("   nodal (cautious), %d corners: min PM %.1f / %.1f / %.1f deg at the op-amp's 45 / 55 / 63 deg; worst "
                     "peaking %.2f dB at %s" % (nod["corners"], nod["min_pm_by_follower"]["45"], nod["min_pm_by_follower"]["55"],
                                                nod["min_pm_by_follower"]["63"], nod["worst_peaking_db"], nod["at"]))
    os.makedirs(a.out, exist_ok=True)
    base = os.path.join(a.out, "heater_pm_%s_rg%d" % (a.device, a.rg))
    json.dump(res, open(base + ".json", "w"), indent=1, default=float)
    open(base + ".txt", "w").write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
