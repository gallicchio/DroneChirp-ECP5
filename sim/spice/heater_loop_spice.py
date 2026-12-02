#!/usr/bin/env python3
"""heater_loop_spice.py - the heater current loops in ngspice, against the hand-built loop models.

Shared by both boards (sim/spice; simulation agent S5, 2026-12-01).  The decks are heater_loop_ecp5.cir (TLV9064 on
+5V_HEAT, BSP295, R_G 220 ohm, a 7.5 ohm string, 0.50 A) and heater_loop_pod.cir (TLV9064 on +3V3, BCP56, R_B 47 ohm,
a 10 ohm string from +5V, 0.40 A).  The op-amp is TI's own macromodel; the pass devices are STAND-INS written from
their data sheets (standin_models.lib), because neither vendor's model is held (docs/TO_FETCH.md).

For each board and set point it gives
  - the operating point: the drive the op-amp must reach, and whether the loop still regulates there;
  - the loop gain T = -V(n)/V(inm), by a voltage probe at the inverting input: crossover, phase and gain margin;
  - the set point's closed-loop response to the sense node: peaking and -3 dB;
  - a 10 mV step of the set point: overshoot and 10-90 % rise;
and beside each, the hand-built nodal model (the pod's tools/podfix/heater_loop.py, the ECP5's build/la10/heater/
loop_pm*.py: one equation set) evaluated twice at the same device operating point:
  "hand"    with its own op-amp: 115 dB, 10 MHz, a second pole at 15 MHz (55 deg as a follower), Ro 100 ohm;
  "hand+TI" with TI's open-loop gain and output impedance as ngspice gives them (opamp()), so that what is left
            between it and ngspice is the nodal model's topology and the device's small-signal set.

    ~/.local/micromamba/envs/em/bin/python sim/spice/heater_loop_spice.py [--board ecp5|pod|both] [--out DIR]
Writes DIR/heater_loop_spice_<board>.json (default build/spice in this repository).
"""
import argparse
import json
import os
import re
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import ngspice_lib as NG  # noqa: E402

# the vendor models live in either repository's datasheets/spice (never committed)
MODEL_DIRS = [os.path.join(os.path.dirname(ROOT), r, "datasheets", "spice") for r in
              (os.path.basename(ROOT), "DroneChirp-ECP5", "DroneChirp-TXR")]
F = np.logspace(2, np.log10(2e8), 1400)
BOARDS = {
    "ecp5": dict(deck="heater_loop_ecp5.cir", dev="m1", kind="fet", full=0.50, sets=(0.01, 0.10, 0.25, 0.40, 0.50),
                 drive="rg", models=("BSP295_SI", "BSP295_SI_HI", "BSP295_SI_LO", "BSP295_SI_VTHI"),
                 supplies=dict(vheat=(5.0, 4.75, 5.5)), rstring="rstring"),
    "pod": dict(deck="heater_loop_pod.cir", dev="q1", kind="bjt", full=0.40, sets=(0.01, 0.10, 0.227, 0.40),
                drive="rb", models=("BCP56_SI", "BCP56_SI_LOW"), supplies=dict(v5=(5.0, 4.75, 5.25), v33=(3.3, 3.2)),
                rstring="rstring"),
}


def find_model(rel):
    for d in MODEL_DIRS:
        p = os.path.join(d, rel)
        if os.path.exists(p):
            return p
    raise FileNotFoundError("vendor model %s is not in any datasheets/spice (docs/TO_FETCH.md)" % rel)


# first guesses for the operating point (.nodeset): TI's macromodel in this loop does not find it from zero below
# about 0.2 A (gmin and source stepping fail, then the transient start).  (Vto, Kp) of each stand-in MOSFET, hFE of
# each stand-in BJT; a vendor model gets the first entry's
GUESS = {"BSP295_SI_VTHI": (1.95, 0.60), "fet": (1.25, 0.85), "BCP56_SI_LOW": 25.0, "bjt": 100.0}


def nodeset(board, model, P):
    b = BOARDS[board]
    i, rs = P["iset"], P["rs"]
    if b["kind"] == "fet":
        vto, kp = GUESS.get(model, GUESS["fet"])
        vo = i * rs + vto + (2 * i / kp) ** 0.5
        nodes = dict(e=i * rs, n=i * rs, inm=i * rs, g=vo, o=vo, d=max(P["vheat"] - i * P["rstring"], i * rs + 0.05))
    else:
        hfe = GUESS.get(model, GUESS["bjt"])
        vb = i * rs + 0.026 * np.log(max(i, 1e-6) / 5e-14) + i / hfe * 5.0
        nodes = dict(e=i * rs, n=i * rs, inm=i * rs, b=vb, o=min(vb + i / hfe * P["rb"], P["v33"] - 0.05),
                     c=max(P["v5"] - i * P["rstring"], i * rs + 0.1))
    return ".nodeset " + " ".join("v(%s)=%.4f" % kv for kv in nodes.items())


def deck(board, model=None, step=None, **params):
    """The board's deck as text: its .param values replaced, its includes made absolute, the pass device's model
    swapped, a .nodeset from the set point, and (step=(v0, dv)) the set point turned into a pulse for the transient."""
    b = BOARDS[board]
    t = open(os.path.join(HERE, b["deck"])).read()
    for k, v in params.items():
        t, n = re.subn(r"(\.param[^\n]*\b%s=)[^\s]+" % k, lambda m: m.group(1) + "%g" % v, t)
        assert n == 1, k
    t = re.sub(r"(?m)^\.include \.\./\.\./datasheets/spice/(\S+)", lambda m: ".include " + find_model(m.group(1)), t)
    t = t.replace(".include standin_models.lib", ".include " + os.path.join(HERE, "standin_models.lib"))
    if model:
        t = re.sub(r"(?m)^((?:M1|Q1)\s.*\s)\S+$", lambda m: m.group(1) + model, t)
    if step:
        v0, dv = step
        t = re.sub(r"(?m)^VSET .*$", "VSET set 0 dc %g ac 0 pulse(%g %g 20u 50n 50n 1 2)" % (v0, v0, v0 + dv), t)
    P = {k: float(v) for k, v in re.findall(r"(\w+)=([-+.\dek]+)", re.search(r"(?m)^\.param (.*)$", t).group(1).replace("1k", "1e3").replace("1n", "1e-9"))}
    return t.replace("\n.end", "\n" + nodeset(board, model or b["models"][0], P) + "\n.end")


def walk(ng, board, model, iset, **params):
    """The operating point at `iset` by continuation: a DC sweep of the set point up from 10 mA (which converges from
    the deck's own guess), then every node's voltage at its end, the op-amp's internal ones too, as the .nodeset.  A
    plain .op from the deck's guess fails at most set points with TI's macromodel (gmin and source stepping, then the
    transient start, all fail), even with the six outer nodes given exactly.  Returns the .nodeset lines, or None."""
    for dstep in (0.004, 0.0025, 0.007, 0.0013):          # another step if a sweep stops short
        ng.load(deck(board, model, **dict(params, iset=0.01)))
        if iset > 0.0101:
            n = max(2, int(round((iset - 0.01) / dstep)))
            ng.cmd("dc vset 0.01 %.6f %.8f" % (iset * 1.0000001, (iset - 0.01) / n))
        else:
            ng.cmd("op")
        names = [v for v in ng.vectors() if "#" not in v and "@" not in v and v not in ("v-sweep", "set")]
        vals = {}
        for v in names:
            x = ng.vec(v)
            if len(x) and np.isfinite(x[-1].real):
                vals[v] = float(x[-1].real)
        if "e" in vals and len(ng.vec("set")) and abs(ng.vec("set")[-1].real - iset) < 1e-6:
            break
    else:
        return None
    items = ["v(%s)=%.6g" % kv for kv in vals.items()]
    return "\n".join((".nodeset " if k == 0 else "+ ") + " ".join(items[k:k + 6]) for k in range(0, len(items), 6))


def with_nodeset(t, ns):
    return re.sub(r"(?m)^\.nodeset .*$", lambda m: ns, t) if ns else t


def pm_of(f, T):
    """(crossover Hz, phase margin deg, gain margin dB) of a loop gain T(f)."""
    mag = np.abs(T)
    ph = np.degrees(np.unwrap(np.angle(T)))
    ph -= 360 * np.round(ph[0] / 360)
    i = np.where((mag[:-1] >= 1) & (mag[1:] < 1))[0]
    if not len(i):
        return None, None, None
    i = i[0]
    fc = float(np.exp(np.interp(0.0, -np.log(mag[i:i + 2]), np.log(f[i:i + 2]))))
    m = 180 + float(np.interp(np.log(fc), np.log(f), ph))
    j = np.where(ph < -180)[0]
    gm = float(-20 * np.log10(mag[j[0]])) if len(j) else float("inf")
    return fc, m, gm


def closed(f, H):
    """(peaking dB above the low-frequency value, -3 dB Hz) of a closed-loop response."""
    a = np.abs(H)
    pk = float(20 * np.log10(a.max() / a[0]))
    i = np.where(a < a[0] / np.sqrt(2))[0]
    return pk, (float(f[i[0]]) if len(i) else None)


# ---- the op-amp, as ngspice gives it -----------------------------------------------------------------------------
def opamp(ng, vs, vcm):
    """TI's open-loop gain and output impedance on F, at supply vs and common mode vcm (the heater loops' inputs sit
    at 0-0.6 V).  The loop is held closed at DC by 1 GH and opened for AC by 1 GF.  The gain is taken with the signal
    on the inverting input and the other input still, as the heater loop uses the amplifier: driven on the
    non-inverting input the macromodel's common-mode gain comes with it (7 deg less phase lag at 6 MHz)."""
    ng.load("""tlv9062 open loop
.include %s
vcc vcc 0 %g
vin inp 0 dc %g ac 0
x1 inp inn vcc 0 out TLV9062
lfb out inn 1g
cfb inn vx 1g
vx vx 0 dc 0 ac 1
iz 0 out dc 0 ac 0
rl out 0 1meg
.end""" % (find_model("TLV9062_ti/tlv9062.lib"), vs, vcm))
    ng.cmd("ac dec 200 100 200meg")
    f, a = ng.vec("frequency").real, -ng.vec("v(out)")
    ng.cmd("alter vx ac=0")
    ng.cmd("alter iz ac=1")
    ng.cmd("ac dec 200 100 200meg")
    z = ng.vec("v(out)")
    ip = lambda y: np.interp(np.log(F), np.log(f), y.real) + 1j * np.interp(np.log(F), np.log(f), y.imag)
    return ip(a), ip(z)


def swing(ng, vs, loads=(1e6, 330.0, 180.0, 120.0, 82.0)):
    """TI's output high level against the current it sources at supply vs (the base drive's ceiling; the data sheet
    has no 3.3 V curve): a follower's input swept up to the rail with a resistor on its output; the highest output
    and the current there, for each resistor."""
    out = []
    for rl in loads:
        ng.load("""tlv9062 output high
.include %s
vcc vcc 0 %g
vp inp 0 dc 0.3
x1 inp out vcc 0 out TLV9062
rl out 0 %g
.nodeset v(out)=0.3
.end""" % (find_model("TLV9062_ti/tlv9062.lib"), vs, rl))
        ng.cmd("dc vp 0.3 %g 0.02" % vs)
        v = ng.vec("v(out)").real
        if len(v):
            out.append(dict(r_ohm=rl, v=round(float(v.max()), 3), ma=round(float(v.max() / rl * 1e3), 1)))
    return out


def hand_opamp():
    A0, GBW, F2 = 10 ** (115 / 20), 10e6, 15e6
    s = 2j * np.pi * F
    return A0 / ((1 + s / (2 * np.pi * GBW / A0)) * (1 + s / (2 * np.pi * F2))), np.full(len(F), 100.0 + 0j)


# ---- the hand-built nodal model (heater_loop.py / loop_pm_fet.py), on any op-amp and device set ---------------------
def nodal(aol, zo, rdrive, rl, gm, cin, cfb, gin=0.0, go=0.0, rf=1e3, cf=1e-9, rs=1.0):
    """T(f) and the set point's response at the sense node.  Nodes O (the op-amp's output behind zo), B (base or
    gate), E (sense), N (inverting input), C (collector or drain).  cin B-E, cfb B-C, gin B-E, go C-E."""
    s = 2j * np.pi * F
    n = len(F)
    Y = np.zeros((n, 5, 5), complex)
    I = np.zeros((n, 5), complex)
    O, B, E, N, C = range(5)

    def g(a, b, y):
        Y[:, a, a] += y
        if b is not None:
            Y[:, b, b] += y
            Y[:, a, b] -= y
            Y[:, b, a] -= y
    g(O, None, 1 / zo)
    I[:, O] = 1 / zo
    g(O, N, s * cf)
    g(E, N, 1 / rf)
    g(E, None, 1 / rs)
    g(C, None, 1 / rl)
    g(O, B, 1 / rdrive)
    g(B, E, gin + s * cin)
    g(B, C, s * cfb)
    g(C, E, go)
    Y[:, E, B] -= gm
    Y[:, E, E] += gm
    Y[:, C, B] += gm
    Y[:, C, E] -= gm
    V = np.linalg.solve(Y, I[:, :, None])[:, :, 0]
    T = aol * V[:, N]
    return T, aol * V[:, E] / (1 + T)


def step_of(H, t):
    """The unit-step response of H (on F) at times t, by the inverse Fourier sine/cosine integral on a dense grid."""
    fl = np.linspace(0.0, 1.0e8, 100001)[1:]
    Hl = np.interp(fl, F, H.real, left=H.real[0]) + 1j * np.interp(fl, F, H.imag, left=0.0)
    # y(t) = H(0)/2 + (1/pi) Int [Re H sin(wt) + Im H cos(wt)] / w dw  (a causal, stable H)
    w = 2 * np.pi * fl
    win = 0.5 * (1 + np.cos(np.pi * fl / fl[-1]))
    trapz = getattr(np, "trapezoid", None) or np.trapz
    y = [H.real[0] / 2 + trapz((Hl.real * np.sin(w * tt) + Hl.imag * np.cos(w * tt)) / w * win, w) / np.pi for tt in t]
    return np.array(y)


def step_metrics(t, y, y0, y1):
    u = (y - y0) / (y1 - y0)
    over = float(max(u.max() - 1, 0) * 100)
    t10, t90 = t[np.argmax(u >= 0.1)], t[np.argmax(u >= 0.9)]
    return over, float(t90 - t10)


# ---- one board -------------------------------------------------------------------------------------------------------
def dev_op(ng, b):
    d = b["dev"]
    v = lambda q: float(ng.vec("@%s[%s]" % (d, q))[0])
    if b["kind"] == "fet":
        return dict(i=v("id"), vctl=v("vgs"), vout=v("vds"), gm=v("gm"), go=v("gds"), cin=v("cgs"), cfb=v("cgd"), gin=0.0)
    return dict(i=v("ic"), ib=v("ib"), vctl=v("vbe"), vout=float(ng.vec("v(c)")[0] - ng.vec("v(e)")[0]), gm=v("gm"),
                go=v("go"), gin=v("gpi"), cin=v("cpi"), cfb=v("cmu"), hfe=v("ic") / v("ib"))


def run_point(ng, board, iset, model, ti, **params):
    b = BOARDS[board]
    P = dict(iset=iset, **params)
    n0 = len(ng.log)
    ns = walk(ng, board, model, iset, **params)
    ng.load(with_nodeset(deck(board, model, **P), ns))
    ng.cmd("op")
    if not len(ng.vec("v(e)")):
        return dict(iset=iset, model=model, params=params, error="no operating point: " + "; ".join(ng.errors(n0)[-2:]))
    ve, vo = float(ng.vec("v(e)")[0]), float(ng.vec("v(o)")[0])
    d = dev_op(ng, b)
    r = dict(iset=iset, model=model, params=params, v_sense=ve, v_opamp_out=vo, regulates=bool(abs(ve - iset) < 0.002 + 0.01 * iset),
             dev={k: (round(x, 5) if abs(x) > 1e-3 else float("%.4g" % x)) for k, x in d.items()})
    ng.cmd("alter vinj ac=1")
    ng.cmd("ac dec 200 100 200meg")
    f = ng.vec("frequency").real
    T = -ng.vec("v(n)") / ng.vec("v(inm)")
    T = np.interp(np.log(F), np.log(f), T.real) + 1j * np.interp(np.log(F), np.log(f), T.imag)
    fc, m, gmg = pm_of(F, T)
    ng.cmd("alter vinj ac=0")
    ng.cmd("alter vset ac=1")
    ng.cmd("ac dec 200 100 200meg")
    H = ng.vec("v(e)")
    H = np.interp(np.log(F), np.log(f), H.real) + 1j * np.interp(np.log(F), np.log(f), H.imag)
    pk, bw = closed(F, H)
    r["spice"] = dict(crossover_mhz=fc and round(fc / 1e6, 3), pm_deg=m and round(m, 1), gm_db=gmg and round(gmg, 1),
                      peaking_db=round(pk, 2), bw_khz=bw and round(bw / 1e3, 1))
    # the hand model at this device operating point
    rdrive = params.get(b["drive"], 220.0 if board == "ecp5" else 47.0) + (0.0 if b["kind"] == "fet" else 5.0)
    rl = params.get("rstring", 7.5 if board == "ecp5" else 10.0)
    for name, (aol, zo), full in (("hand", hand_opamp(), False), ("hand_ti", ti, True)):
        Th, Hh = nodal(aol, zo, rdrive + (5.0 if (full and b["kind"] == "fet") else 0.0), rl, d["gm"], d["cin"], d["cfb"],
                       gin=d["gin"], go=d["go"] if full else 0.0)
        fch, mh, gh = pm_of(F, Th)
        pkh, bwh = closed(F, Hh)
        r[name] = dict(crossover_mhz=fch and round(fch / 1e6, 3), pm_deg=mh and round(mh, 1), gm_db=gh and round(gh, 1),
                       peaking_db=round(pkh, 2), bw_khz=bwh and round(bwh / 1e3, 1))
        if name == "hand":
            Hhand = Hh
    # the 10 mV step
    ng.load(with_nodeset(deck(board, model, step=(iset * 1.0, 0.010 if iset + 0.010 <= b["full"] + 1e-9 else -0.010), **P), ns))
    ng.cmd("tran 20n 120u 0 20n")
    t, y = ng.vec("time").real, ng.vec("v(e)").real
    k = t >= 19.9e-6
    y0, y1 = float(y[np.argmin(abs(t - 19e-6))]), float(y[-1])
    ov, tr = step_metrics(t[k] - 20e-6, y[k], y0, y1)
    r["spice"].update(step_overshoot_pct=round(ov, 1), step_rise_us=round(tr * 1e6, 2), step_final_mv=round((y1 - y0) * 1e3, 2))
    th = np.linspace(1e-7, 100e-6, 400)
    yh = step_of(Hhand, th)
    ovh, trh = step_metrics(th, yh, 0.0, float(Hhand.real[0]))
    r["hand"].update(step_overshoot_pct=round(ovh, 1), step_rise_us=round(trh * 1e6, 2))
    r["messages"] = [l for l in ng.errors(n0) if "stepping" not in l][:4]
    return r


def run(board, out):
    b = BOARDS[board]
    ng = NG.Ngspice()
    vs = 5.0 if board == "ecp5" else 3.3
    ti = opamp(ng, vs, 0.25)
    fu, mu, _ = pm_of(F, ti[0])
    res = dict(board=board, opamp=dict(model="TI TLV9062 PSpice model rev E (the TLV906x family's)", vs=vs,
                                       aol_db_100hz=round(float(20 * np.log10(abs(ti[0][0]))), 1), unity_mhz=round(fu / 1e6, 2),
                                       follower_pm_deg=round(mu, 1), zo_ohm_1mhz=round(float(abs(np.interp(1e6, F, abs(ti[1])))), 1),
                                       hand=dict(aol_db=115, unity_mhz=round(pm_of(F, hand_opamp()[0])[0] / 1e6, 2),
                                                 follower_pm_deg=round(pm_of(F, hand_opamp()[0])[1], 1), zo_ohm=100)),
               points=[])
    res["opamp"]["output_high_v"] = swing(ng, vs)
    for model in b["models"]:
        for iset in b["sets"]:
            res["points"].append(run_point(ng, board, iset, model, ti))
    # the supplies' corners at full scale and mid scale, on the first model
    for key, vals in b["supplies"].items():
        for v in vals[1:]:
            for iset in (b["sets"][2], b["full"]):
                res["points"].append(run_point(ng, board, iset, b["models"][0], ti, **{key: v}))
    os.makedirs(out, exist_ok=True)
    json.dump(res, open(os.path.join(out, "heater_loop_spice_%s.json" % board), "w"), indent=1)
    return res


def show(res):
    o = res["opamp"]
    print("%s: TI's op-amp model at %.1f V: Aol %.1f dB, unity gain %.2f MHz, %.1f deg as a follower, Zo %.0f ohm at 1 MHz "
          "(the hand model: %d dB, %.2f MHz, %.1f deg, %d ohm)" % (
              res["board"], o["vs"], o["aol_db_100hz"], o["unity_mhz"], o["follower_pm_deg"], o["zo_ohm_1mhz"],
              o["hand"]["aol_db"], o["hand"]["unity_mhz"], o["hand"]["follower_pm_deg"], o["hand"]["zo_ohm"]))
    print("    its output high level sourcing current at %.1f V: %s" % (o["vs"], ", ".join(
        "%.2f V at %.1f mA" % (x["v"], x["ma"]) for x in o.get("output_high_v", []))))
    print("| device model | set, A | corner | op-amp out, V | regulates | gm, S | ngspice: fc MHz / PM / GM dB | hand+TI: fc / PM | "
          "hand: fc / PM | peaking dB: ngspice / hand | -3 dB kHz: ngspice / hand | step overshoot % / rise us: ngspice | hand |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    fm = lambda x, n=1: "-" if x is None else ("%." + str(n) + "f") % x
    for p in res["points"]:
        if "error" in p:
            print("| %s | %.3f | %s | %s |" % (p["model"], p["iset"], ", ".join("%s %g" % kv for kv in p["params"].items()) or "nominal",
                                               p["error"][:120]))
            continue
        s, h, t = p["spice"], p["hand"], p["hand_ti"]
        print("| %s | %.3f | %s | %.3f | %s | %.3g | %s / %s / %s | %s / %s | %s / %s | %s / %s | %s / %s | %s / %s | %s / %s |" % (
            p["model"], p["iset"], ", ".join("%s %g" % kv for kv in p["params"].items()) or "nominal", p["v_opamp_out"],
            "yes" if p["regulates"] else "NO (%.3f V)" % p["v_sense"], p["dev"]["gm"],
            fm(s["crossover_mhz"], 2), fm(s["pm_deg"]), fm(s["gm_db"]), fm(t["crossover_mhz"], 2), fm(t["pm_deg"]),
            fm(h["crossover_mhz"], 2), fm(h["pm_deg"]), fm(s["peaking_db"], 2), fm(h["peaking_db"], 2), fm(s["bw_khz"], 0),
            fm(h["bw_khz"], 0), fm(s.get("step_overshoot_pct")), fm(s.get("step_rise_us"), 2), fm(h.get("step_overshoot_pct")),
            fm(h.get("step_rise_us"), 2)))
        if p["messages"]:
            print("    ngspice:", p["messages"])


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--board", default="both", choices=("ecp5", "pod", "both"))
    ap.add_argument("--out", default=os.path.join(ROOT, "build", "spice"))
    a = ap.parse_args()
    for bd in (("ecp5", "pod") if a.board == "both" else (a.board,)):
        show(run(bd, a.out))
