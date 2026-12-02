#!/usr/bin/env python3
"""heater_headroom.py - what each heater group can actually deliver at the low supply corner (both boards).

Shared by both boards (sim/spice; simulation agent S6, 2026-12-01).  The heater loops (sim/spice/heater_loop_*.cir)
regulate the sense resistor's voltage to the set point.  At a low supply they can run out of room: the op-amp's
output reaches its rail (it is on the heaters' own 5 V, which droops with the heaters' current), and the pass FET is
then a resistor in its linear region.  This script finds, for each board and group type, the current and power a
group delivers with its loop saturated (the op-amp at its rail) and with every group asking for full scale at once
(a cold start), at:
  - the supply's low corner, through the chain to each string's top (fuse, shunts, switch, copper; all groups' current);
  - the pass FET at its typical and its data-sheet-worst corner (below);
  - the FET at -20 C (a cold start: the strings and the FET at the air's temperature) and at 100 C and 125 C (in
    regulation: the strings hot, the FET at the Tj gate's steady limit);
  - the op-amp's real output swing: its supply node less 20 mV (TLV9064 data sheet: 20 mV from the rail into 10 k at
    5.5 V; a gate is no DC load), checked against TI's own macromodel at the same supply.
P_zone is the group's whole draw, V(string top) x I: the string, the sense resistor and the FET are all in the heated
zone.  P_string is I^2 R of the string alone.

The pass FET.  No vendor BSP295 model is held (docs/TO_FETCH.md; Infineon's server answers automated clients with an
empty HTTP 202, and the Wayback Machine has no copy of a SIPMOS 60 V model file).  The stand-in is Schematic agent 2's
fit to the data sheet's typical curves (DroneChirp-ECP5 build/sa2_item6/fit_all.py, make_models.py: an ngspice VDMOS
with Mtriode and Theta), and its worst part is pinned here to BOTH of the data sheet's table maxima at 25 C:
  VGS(th) 1.80 V at 400 uA (VGS = VDS), and RDS(on) 0.50 ohm at VGS 4.5 V, 1.8 A
(the threshold by a shift of Vto, the on-resistance by one factor on Rd and 1/Kp), then moved to temperature by the
data sheet's normalised RDS(on) (0.78 at -40 C, 1.42 at 100 C; linear between and beyond) and the threshold's
-3.45 mV/K.  It is checked against the gate plateau's maximum (3.8 V at 1.8 A).  The candidate replacement
BUK98150-55A/CUF (C458219, the same SOT-223 pin order; gen/parts.py) is built the same way from SA2's fit to its data
sheet (VGS(th) 2.0 V max at 1 mA, 0.161 ohm max at 4.5 V, 5 A), and its typical part also from Nexperia's own model
(build/sa2_item6/models/, the Wayback Machine's copy of the maker's file) when that file is present.

    ~/.local/micromamba/envs/em/bin/python sim/spice/heater_headroom.py [--out DIR] [--quick]
Writes DIR/heater_headroom.json and .txt (default build/spice in this repository).
"""
import argparse
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import ngspice_lib as NG  # noqa: E402

RS_MODEL = 0.02                 # the stand-ins' fixed source resistance (SA2's fit_model.RS)
VOH_LOSS = 0.020                # TLV9064: output swing from the rail, 20 mV max into 10 k (VS 5.5 V)
TCR_STRING = 200e-6             # the 2512 heater resistors (FRC2512F1R50TS family): 200 ppm/K
TOL = 0.01                      # 1 % resistors, strings and sense
MODEL_DIRS = [os.path.join(os.path.dirname(ROOT), r, "build", "sa2_item6", "models") for r in ("DroneChirp-ECP5", "DroneChirp-TXR")]

# --- the devices: SA2's typical fits (fit_all.py) and corner rules (make_models.py), with the threshold pinned here ---
DEV = {
    "BSP295": dict(vto=1.231, kp=0.896, mtr=1.572, rd=0.0965, theta=0.0327, tc=-0.00345,
                   f={-40: 0.78, 25: 1.0, 100: 1.42}, ron_spec=(4.5, 1.8, 0.50), vth_spec=(400e-6, 1.80),
                   plateau=(1.8, 24.0, 3.8), cgs=250e-12, cgdmin=45e-12, cgdmax=500e-12),
    "BUK98150": dict(vto=1.867, kp=7.718, mtr=1.721, rd=0.0787, theta=0.1177, tc=-0.0035,
                     f={-40: 0.78, 25: 1.0, 100: 1.45}, ron_spec=(4.5, 5.0, 0.161), vth_spec=(1e-3, 2.0),
                     plateau=None, cgs=215e-12, cgdmin=40e-12, cgdmax=400e-12),
}
VENDOR = {"BUK98150": ("BUK98150_55A_nexperia.txt", "BUK98150-55A")}   # Nexperia's own subcircuit (D G S), typical


def ids(vgs, vds, p):
    """ngspice's VDMOS level 1 DC with Mtriode and Theta, series Rd and Rs by iteration (SA2's fit_model.ids)."""
    vto, kp, mtr, rd, th = p
    i = 0.0
    for _ in range(200):
        vg, vd = vgs - i * RS_MODEL, vds - i * (rd + RS_MODEL)
        vgst = max(vg - vto, 0.0)
        beta = kp / (1 + th * vgst)
        i_new = beta * vgst * vgst / 2 if vgst <= vd * mtr else beta * (vd * mtr) * (vgst - vd * mtr / 2)
        i = 0.5 * i + 0.5 * max(i_new, 0.0)
    return i


def ron_at(vgs, i, p):
    lo, hi = 0.0, 50.0
    for _ in range(60):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if ids(vgs, mid, p) < i else (lo, mid)
    return hi / i


def ftemp(d, T):
    ks = sorted(d["f"])
    if T <= ks[1]:
        a, b = ks[0], ks[1]
    else:
        a, b = ks[1], ks[2]
    return d["f"][a] + (d["f"][b] - d["f"][a]) * (T - a) / (b - a)


def params(name, corner, T, dv=0.0):
    """VDMOS parameters of `name` at junction temperature T: corner TYP, or WC = Vto + dv with RDS(on) at the data
    sheet's test point set to its maximum by one factor s on Rd (and the model's Rs) and 1/Kp; then temperature."""
    d = DEV[name]
    vto, kp, rd = d["vto"], d["kp"], d["rd"]
    if corner == "WC":
        vto += dv
        v, i, rmax = d["ron_spec"]
        lo, hi = 0.5, 6.0
        for _ in range(60):
            s = (lo + hi) / 2
            r = ron_at(v, i, (vto, kp / s, d["mtr"], rd * s + RS_MODEL * (s - 1), d["theta"]))
            lo, hi = (s, hi) if r < rmax else (lo, s)
        kp, rd = kp / s, rd * s + RS_MODEL * (s - 1)
    f = ftemp(d, T)
    return dict(vto=vto + d["tc"] * (T - 25), kp=kp / f, rd=max((rd + RS_MODEL) * f - RS_MODEL, 1e-4), mtr=d["mtr"],
                theta=d["theta"])


def model_line(mname, name, p):
    d = DEV[name]
    return (".model %s VDMOS(Rg=5 Vto=%.4f Kp=%.4f Mtriode=%.4f Theta=%.4f Rd=%.4f Rs=%.3f Rb=0.1 Lambda=0.02 "
            "Ksubthres=0.08 Cgs=%.4g Cgdmin=%.4g Cgdmax=%.4g A=0.5 Cjo=60p Is=1p)"
            % (mname, p["vto"], p["kp"], p["mtr"], p["theta"], p["rd"], RS_MODEL, d["cgs"], d["cgdmin"], d["cgdmax"]))


class Sim:
    def __init__(self):
        self.ng = NG.Ngspice()

    def vth(self, mline, mname, i):
        self.ng.load("vth\n%s\nig 0 g dc %g\nm1 g g 0 %s\n.nodeset v(g)=1.5\n.end" % (mline, i, mname))
        self.ng.cmd("op")
        return float(self.ng.vec("v(g)")[0].real)

    def vgs_sat(self, mline, mname, i, vds):
        self.ng.load("sat\n%s\nvd d 0 %g\nvg g 0 0\nm1 d g 0 %s\n.end" % (mline, vds, mname))
        self.ng.cmd("dc vg 0.5 8 0.002")
        vg, idd = self.ng.vec("v(g)").real, -self.ng.vec("i(vd)").real
        k = [j for j in range(len(idd)) if idd[j] >= i]
        return float(vg[k[0]]) if k else None

    def ron(self, mline, mname, vgs, i):
        self.ng.load("ron\n%s\nvg g 0 %g\nid 0 d %g\nm1 d g 0 %s\n.end" % (mline, vgs, i, mname))
        self.ng.cmd("op")
        return float(self.ng.vec("v(d)")[0].real) / i

    def solve(self, case, dev_text, dev_inst, gate="opamp"):
        """One board's heater network with every group saturated.  case: supplies (name -> V0, R_chain, R_copper),
        groups [(name, supply, n, Rstring, Rsense)], opsup (the supply whose string-top node feeds the op-amp).
        gate: "opamp" (the op-amp's node less VOH_LOSS) or a fixed voltage (e.g. 20 V: the headroom limit alone).
        Returns per group type: I, V at the string top, VDS, VGS."""
        L = ["heater network", dev_text]
        for s, (v0, rch, rcu) in case["supplies"].items():
            L += ["v_%s %s_0 0 dc %g" % (s, s, v0), "rch_%s %s_0 %s_1 %g" % (s, s, s, max(rch, 1e-6)),
                  "rcu_%s %s_1 %s_t %g" % (s, s, s, max(rcu, 1e-6))]
        if gate == "opamp":
            L.append("bg gd 0 v=v(%s_t)-%g" % (case["opsup"], VOH_LOSS))
        else:
            L.append("vgd gd 0 dc %g" % gate)
        ns = []
        for gname, sup, n, rstr, rs in case["groups"]:
            for k in range(n):
                tag = "%s%d" % (gname, k)
                L += ["rstr_%s %s_t d_%s %g" % (tag, sup, tag, rstr), "rg_%s gd g_%s 220" % (tag, tag),
                      dev_inst % ("d_" + tag, "g_" + tag, "e_" + tag, "m_" + tag), "rs_%s e_%s 0 %g" % (tag, tag, rs)]
                ns += ["v(e_%s)=%.3f" % (tag, 0.3 * rs), "v(d_%s)=%.3f" % (tag, 0.6)]
        L += [".nodeset " + " ".join(ns), ".end"]
        self.ng.load("\n".join(L))
        self.ng.cmd("op")
        out = {}
        for gname, sup, n, rstr, rs in case["groups"]:
            tag = gname + "0"
            ve = float(self.ng.vec("v(e_%s)" % tag)[0].real)
            vd = float(self.ng.vec("v(d_%s)" % tag)[0].real)
            vt = float(self.ng.vec("v(%s_t)" % sup)[0].real)
            vg = float(self.ng.vec("v(gd)")[0].real)
            i = ve / rs
            out[gname] = dict(i=i, v_top=vt, vds=vd - ve, vgs=vg - ve, vg=vg, p_zone=vt * i, p_string=i * i * rstr)
        out["opsup_v"] = float(self.ng.vec("v(%s_t)" % case["opsup"])[0].real)
        return out


def ti_swing(sim, vs):
    """TI's TLV9062 macromodel: the highest output at supply vs with no DC load (a gate), as a follower driven to the
    rail (heater_loop_spice.swing's method)."""
    import heater_loop_spice as H
    r = H.swing(sim.ng, vs, loads=(1e6, 10e3))
    return r


# --- the boards ---------------------------------------------------------------------------------------------------
def string_r(rnom, T):
    """A string at its worst for delivery: +1 % and its temperature."""
    return rnom * (1 + TOL) * (1 + TCR_STRING * (T - 25))


def cases(T_dev, T_res, pod_f401=0.080, pod_cu=0.0368, pod_33path=0.025, ecp5_cu=0.0388, ecp5_v0=4.872, pod_v5=4.50,
          pod_v33=3.135, pod_3v3_string=2.8, pod_3v3_sense=0.5, pod_5v_sense=1.0, pod_vdda=3.08, ecp5_vdda=3.24,
          pod_sw5=0.0, pod_sw33=0.0):
    """The two boards at the low supply corner.  Every number's source:
    ECP5: +5V_HEAT_BUCK's minimum 4.872 V, then U1311 (TPS2121) and R1344 (20 mohm), 105 mohm together (Schematic
      agent 2: 4.67 V at 1.93 A; copper not included), then the trunk copper to the worst string: 77.5 mV at 2.0 A on
      the last routed board (build/pi/dc_ecp5_pwr7.json, string R522), lumped as 38.8 mohm carrying every group's
      current.  Four groups of five 1.5 ohm 2512 and a 1 ohm sense (0.50 A).  The op-amp U501 on +5V_HEAT.
    Pod RC3: SYZYGY's 5 V at J1.2 at its -10 % (4.50 V; SYZYGY spec 1.1.1), then F401 (ASMD1206-200, R1max 0.080 ohm
      one hour after reflow; sim/pi/dc.py lumps 0.1 ohm) and R497 (20 mohm), then copper: 58.9 mV to the worst string
      at 1.6 A on RC2.1 (build/pi/dc_pod_fix21.log), 36.8 mohm.  RC3 feeds U404 and U405 ahead of F401 (list N8), so
      F401 carries only the heaters and U501.  Three groups of five 1.5 ohm and a 1 ohm sense (0.50 A); one group from
      SYZYGY's 3.3 V at J1.40 at its -5 % (3.135 V) through its own path (25 mohm assumed: not yet laid), T1's
      example string of five 0.56 ohm with a 0.5 ohm sense (0.75 A; the values are Schematic agent 3's to choose).
      U501 on the pod's +5V (after R497).
    The op-amp's supply is taken at the worst string's top (conservative by the copper's share, 40-80 mV).
    The set point's ceiling: each loop's full scale is its ladder's share of the 74LVC1G08's high level, i.e. of +3V3
    (the firmware scales by the measured VDDA).  Drawn for the design current at 3.3 V, it caps the command at
    design x VDDA / 3.3: on the pod +3V3 is SYZYGY's 3.135 V less FB401 (25 mohm, sim/pi's typical) and R498 (50 mohm)
    at 0.72 A and its copper, about 3.08 V (pin_audit: 3.117 V before R498); on the ECP5 its LM61460, 3.24 V taken
    (2 % low).
    pod_sw5, pod_sw33: a high-side switch's on-resistance in the pod's 5 V heater bus (after F401 and R497, all three
    5 V groups' current) and in group 1's +3V3_HEAT branch (the coordinator, 2026-12-01: switches enabled by THERM_N)."""
    e5 = dict(board="ecp5", supplies={"h": (ecp5_v0, 0.105, ecp5_cu)}, opsup="h",
              groups=[("5V", "h", 4, string_r(7.5, T_res), 1.0 * (1 + TOL))],
              design={"5V": (0.50, 2.5)}, vdda=ecp5_vdda)
    pod = dict(board="pod", supplies={"p5": (pod_v5, pod_f401 + 0.020 + pod_sw5, pod_cu), "p3": (pod_v33, pod_sw33, pod_33path)},
               opsup="p5",
               groups=[("5V", "p5", 3, string_r(7.5, T_res), pod_5v_sense * (1 + TOL)),
                       ("3V3", "p3", 1, string_r(pod_3v3_string, T_res), pod_3v3_sense * (1 + TOL))],
               design={"5V": (0.50, 2.5), "3V3": (0.75, 2.48)}, vdda=pod_vdda)
    return e5, pod


def build_devices(sim, out):
    """The corner models: TYP and WC (pinned to both table maxima) for each device and temperature."""
    devs = {}
    rep = {}
    for name, d in DEV.items():
        # the threshold shift that puts VGS(th) at its table maximum at 25 C (the RDS(on) pin moves with it)
        i_th, v_th = d["vth_spec"]
        lo, hi = 0.0, 1.5
        for _ in range(30):
            dv = (lo + hi) / 2
            p = params(name, "WC", 25, dv)
            v = sim.vth(model_line("mx", name, p), "mx", i_th)
            lo, hi = (dv, hi) if v < v_th else (lo, dv)
        dv = (lo + hi) / 2
        r = dict(dv=round(dv, 3))
        for corner in ("TYP", "WC"):
            p = params(name, corner, 25, dv if corner == "WC" else 0.0)
            ml = model_line("mx", name, p)
            r[corner] = dict(vth=round(sim.vth(ml, "mx", i_th), 3), ron_spec=round(sim.ron(ml, "mx", *d["ron_spec"][:2]), 3),
                             vgs_05a_vds5=round(sim.vgs_sat(ml, "mx", 0.5, 5.0), 3))
            if d["plateau"]:
                ip, vp, vmax = d["plateau"]
                r[corner]["vgs_plateau"] = round(sim.vgs_sat(ml, "mx", ip, vp), 3)
        rep[name] = r
        devs[name] = dv
    out["devices"] = rep
    return devs


class _Inst(str):
    """The pass device's instance line for Sim.solve: (drain, gate, source, name) -> an M line on model mdev."""
    def __mod__(self, a):
        d, g, s, n = a
        return "%s %s %s %s mdev" % (n, d, g, s)


class _VendorInst(str):
    """A vendor subcircuit (D G S) in place of the M line."""
    def __new__(cls, sub):
        o = str.__new__(cls, sub)
        o.sub = sub
        return o

    def __mod__(self, a):
        d, g, s, n = a
        return "x%s %s %s %s %s" % (n, d, g, s, self.sub)


TEMPS = [("cold start", -20, -20), ("25 C", 25, 25), ("in regulation", 100, 100), ("in regulation, Tj gate", 125, 100)]


def delivered(case, g, x):
    """The current a group delivers with every group at full command: the loop's limit, the design current, and the
    set point's ceiling (drawn: design x VDDA / 3.3; 'fs raised': the ladder's full scale set high enough that the
    ceiling does not bind, the firmware capping at the design current); at it, the string top and the heat split."""
    ides = case["design"][g][0]
    _, sup, n, rstr, rs = next(c for c in case["groups"] if c[0] == g)
    v0, rch, rcu = case["supplies"][sup]
    ceil = ides * case["vdda"] / 3.3
    out = {}
    for tag, lim in (("drawn", min(x["i"], ides, ceil)), ("fs_raised", min(x["i"], ides))):
        vt = v0 - n * lim * (rch + rcu)
        out[tag] = dict(i=round(lim, 4), v_top=round(vt, 4), p_zone=round(vt * lim, 3), p_string=round(lim * lim * rstr, 3),
                        p_sense=round(lim * lim * rs, 3), p_fet=round(lim * (vt - lim * (rstr + rs)), 3),
                        limit=("set point" if lim == ceil else "design" if lim == ides else "loop (saturated)"))
    out["ceiling"] = round(ceil, 4)
    return out


def run(out_dir, quick=False, **kw):
    sim = Sim()
    res = dict(voh_loss_v=VOH_LOSS, assumptions=cases.__doc__, overrides=kw)
    dvs = build_devices(sim, res)
    res["ti_output_high"] = {"%.2f V" % vs: ti_swing(sim, vs) for vs in (4.20, 4.50, 4.67)}
    temps = [TEMPS[0], TEMPS[2]] if quick else TEMPS
    rows = []
    devlist = [("BSP295", "TYP"), ("BSP295", "WC"), ("BUK98150", "TYP"), ("BUK98150", "WC")]
    for dname, corner in devlist:
        for label, T_dev, T_res in temps:
            p = params(dname, corner, T_dev, dvs[dname] if corner == "WC" else 0.0)
            dev_text = model_line("mdev", dname, p)
            for case in cases(T_dev, T_res, **kw):
                r = sim.solve(case, dev_text, _Inst())
                h = sim.solve(case, dev_text, _Inst(), gate=20.0)        # the headroom alone (a gate at 20 V)
                opsup = r.pop("opsup_v")
                rows.append(dict(device=dname, corner=corner, temp=label, t_dev=T_dev, t_res=T_res, board=case["board"],
                                 opsup_v=round(opsup, 4), design=case["design"],
                                 groups={g: dict({k: round(v, 4) for k, v in x.items()}, i_headroom=round(h[g]["i"], 4),
                                                 delivered=delivered(case, g, x)) for g, x in r.items()}))
    # the vendor's typical BUK98150-55A (Nexperia's own subcircuit), 25 C only (the file has no temperature terms used here)
    for dname, (fn, sub) in VENDOR.items():
        path = next((os.path.join(d, fn) for d in MODEL_DIRS if os.path.exists(os.path.join(d, fn))), None)
        if not path:
            continue
        for case in cases(25, 25, **kw):
            r = sim.solve(case, ".include " + path, _VendorInst(sub))
            rows.append(dict(device=dname + " (Nexperia's model)", corner="TYP", temp="25 C", t_dev=25, t_res=25,
                             board=case["board"], opsup_v=round(r.pop("opsup_v"), 4), design=case["design"],
                             groups={g: {k: round(v, 4) for k, v in x.items()} for g, x in r.items()}))
    res["rows"] = rows
    os.makedirs(out_dir, exist_ok=True)
    json.dump(res, open(os.path.join(out_dir, "heater_headroom.json"), "w"), indent=1)
    return res


def show(res):
    L = []
    L.append("The pass devices at 25 C (VGS(th) at the data sheet's test current; RDS(on) at its test point; VGS for 0.5 A "
             "at VDS 5 V; the plateau point):")
    for name, r in res["devices"].items():
        for c in ("TYP", "WC"):
            L.append("  %-9s %-3s %s" % (name, c, ", ".join("%s %s" % kv for kv in r[c].items())))
        L.append("  %-9s WC: Vto shift %.3f V" % (name, r["dv"]))
    L.append("TI's TLV9062 model, output high (no load ~ a gate; 10 k): " + "; ".join(
        "%s: %s" % (k, ", ".join("%.3f V at %g ohm" % (x["v"], x["r_ohm"]) for x in v)) for k, v in res["ti_output_high"].items()))
    L.append("")
    L.append("| board | group | device | temp (FET / strings, C) | op-amp supply, V | I max, A (headroom alone) | design, A | "
             "V string top | VDS | VGS | P zone at I max, W (design) | P string, W | delivered as drawn: A, W zone (limit) | "
             "delivered, full scale raised: A, W zone / string / sense / FET |")
    L.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for row in res["rows"]:
        for g, x in row["groups"].items():
            ides, pdes = row["design"][g]
            flag = "" if x["i"] >= ides - 1e-4 else " **short %.1f %%**" % (100 * (1 - x["i"] / ides))
            L.append("| %s | %s | %s %s | %s (%g / %g) | %.3f | %.3f%s (%s) | %.2f | %.3f | %.3f | %.3f | %.2f (%.2f) | %.2f |" % (
                row["board"], g, row["device"], row["corner"], row["temp"], row["t_dev"], row["t_res"], row["opsup_v"],
                x["i"], flag, ("%.3f" % x["i_headroom"]) if "i_headroom" in x else "-", ides, x["v_top"], x["vds"], x["vgs"],
                x["p_zone"], pdes, x["p_string"]) + (" %.3f, %.2f (%s) | %.3f, %.2f / %.2f / %.2f / %.2f |" % (
                x["delivered"]["drawn"]["i"], x["delivered"]["drawn"]["p_zone"], x["delivered"]["drawn"]["limit"],
                x["delivered"]["fs_raised"]["i"], x["delivered"]["fs_raised"]["p_zone"], x["delivered"]["fs_raised"]["p_string"],
                x["delivered"]["fs_raised"]["p_sense"], x["delivered"]["fs_raised"]["p_fet"]) if "delivered" in x else " - | - |"))
    return "\n".join(L)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(ROOT, "build", "spice"))
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--set", nargs="*", default=[], help="overrides of cases(): NAME=VALUE (pod_f401, pod_cu, pod_33path, "
                    "ecp5_cu, ecp5_v0, pod_v5, pod_v33, pod_3v3_string, pod_3v3_sense, pod_5v_sense, pod_vdda, ecp5_vdda, pod_sw5, pod_sw33), "
                    "and voh_loss (the op-amp's output high below its supply, V)")
    a = ap.parse_args()
    kw = {k: float(v) for k, v in (s.split("=") for s in a.set)}
    VOH_LOSS = kw.pop("voh_loss", VOH_LOSS)          # e.g. 0.051: TI's macromodel's own high level (no load) at 4.5 V
    res = run(a.out, a.quick, **kw)
    txt = show(res)
    open(os.path.join(a.out, "heater_headroom.txt"), "w").write(txt + "\n")
    print(txt)
