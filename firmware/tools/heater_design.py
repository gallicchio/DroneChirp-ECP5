#!/usr/bin/env python3
"""heater_design.py - the four heater loops' PI gains, derived from the thermal model of the chosen heater layout.

DroneChirp-ECP5 (2026-11-25): the board's own thermal layout does not exist yet (the board agent lays it out in
phase 2).  Until it does:
  - the gains are the pod's, DroneChirp-TXR rev B's (its build/thermal_layout_revb.json, layout f953), kept in
    tools/pod_heater_gains.json: every number the headers need, taken by running this derivation on the pod's tree
    (`--snapshot-pod [~/pcbs/DroneChirp-TXR]`, which reads that tree and writes only the JSON here);
  - `make gen` renders src/gen/heater_params.h and test/gen/thermal_model.h from that file, and `--check` fails if
    they differ from it.
When build/thermal_layout_ecp5.json exists (LAYOUT_ECP5: the name to give sim/thermal_layout.py's --json for this
board), the script derives the gains from it instead, on this tree's sim/thermal.py and gen/outline.py; `--check` then
fails until `make gen` has been run, which is the point: the committed gains are for a board that no longer exists.
(2026-12-18) The layout is the frozen 8-layer placement's (hardware/placement.json), solved in the environment of the
routing record's thermal command (FROZEN_ENV: 8 layers, the bridges as measured on the 8-layer board wb_r1 read
"width", In4 0.3 on the centre bridge, the drain pours) and saved with it by --make-layout; the derivation applies the
environment the file records, or stops if the caller's differs, so `make check-gen` needs no environment.
The heat capacity scales with the zone's area (C_PER_MM2 x outline.ZONE), and the 7.2 W budget is checked against
the layout file's p_total.

Two heater strings (2026-11-27, STRINGS): the default five 1.5 ohm 2512s (0.50 A, 2.5 W a group;
build/thermal_layout_ecp5_frozen.json) and the opt-in five 1.2 ohm (DRONECHIRP_HEATER=1r2 in gen/ and sim/, the
firmware's HEATER_STRING_1R2: 0.60 A, 3.0 W; build/thermal_layout_ecp5_frozen_1r2.json, the same layout solved with
that string).  Every run derives both and writes both into the headers, the 1.2 ohm set under #if
defined(HEATER_STRING_1R2), so `make check-gen` does not depend on the setting.

Derivation (printed by the script, numbers from the model):
  1. Steady state.  sim/thermal_layout.py's plate (sim/thermal.py's assemble(): the outline, slots, bridges and zone
     from gen/outline.py, the parts from build/placement.json) with the layout's heaters and sensors patched in, as
     its --show does: for each case, every loop sensor's response to one watt in each group's five resistors (GR) and
     in its pass transistor (GQ; the BSP295, the BCP56 until 2026-11-27), K/W, and the no-heater temperatures T0.  A group's power P divides by current: the resistors
     take KR P^2 (KR = R_STRING / (5 V)^2: 7.5 ohm, 0.30 /W; the 1.2 ohm strings' 6.0, 0.24), the transistor the rest, so a sensor reads
     T0 + GR (KR P^2) + GQ (P - KR P^2).
     The loops' steady state (thermal_layout.clamped_powers: each loop at the set point, or held at 0 or P_GROUP_MAX)
     reproduces the layout file's powers_w as a check.  The incremental gain matrix at the operating point,
     G = GR 2 KR P + GQ (1 - 2 KR P), gives loop k's gain G_kk.
  2. Dynamics.  PLAN.md section 7: about 11 J/K of board and parts for the first board's zone; this zone has 2.4
     times its area (sim/THERMAL_LAYOUT.md "What limits it"), so 26.4 J/K (4.0 kJ/(m^2 K): 1.6 mm of FR4, its copper
     and the parts), split equally over the four sensor regions, C_k = 6.6 J/K.  The lumped model relaxes each node
     towards the plate's steady state for the lagged heater power: C dT/dt = L (T_ss(q) - T), L = Meq^-1, Meq =
     GR 5/6 + GQ/6 (the group's heat spread as equal sixths).  Heat reaches a sensor from its nearest heater element
     after a diffusion lag d^2/alpha (alpha = thermal.sheet() / the areal heat capacity).  Add the TMP117's sampling
     (250 ms cycle, 8 x 15.5 ms average), its package lag (~1 s, estimate) and the set-point filter: dead time theta.
  3. Tuning.  Skogestad's SIMC rule for a first-order plus dead-time plant, per loop, at the design case's
     operating point ("flight, prop wash, cover", where the groups run hardest):
         Kp = tau_k / (G_kk (tau_c + theta)),  Ti = min(tau_k, 4 (tau_c + theta)),  Ki = Kp / Ti
     with tau_k = C_k Meq_kk and a closed-loop time constant tau_c = 10 s.  Anti-windup is conditional integration
     (the integrator holds while the output is limited in the direction the error pushes), clamped to 0..P_GROUP_MAX.
     The script closes all four loops on the coupled nonlinear model (P_GROUP_MAX per group, P_TOTAL_MAX in all, the rate limit, the
     TMP117's quantisation) from cold and through a 10 C ambient drop; test/test_heater.c repeats that against the
     firmware's own controller code.  On the frozen placement prop wash cannot hold a further 10 C drop, either
     string: its four groups would need more than the 9 W (no loop regulates; the lab and the hot day hold it).
     Where a case cannot, the model says so and the test expects it.
     The heater current's set-point filter (16.9 k / 1 uF / 16.9 k / 1 uF || 7.5 k; its poles and lag as printed)
     adds its time constants to the dead time.

The cases are the layout search's: "lab, still air, cover" (the calibration: the cover is part of the design,
PLAN.md section 7), "flight, prop wash, cover" and "flight, hot day, cover".  "lab, still air, no cover" is left
out: in it this layout's loop 3 sits at 0 W and loop 1 near 2 W.

    python3 tools/heater_design.py           # writes src/gen/heater_params.h and test/gen/thermal_model.h
    python3 tools/heater_design.py --check   # fails if they are stale
    python3 tools/heater_design.py --make-layout   # re-solves both strings' layout files in FROZEN_ENV
"""
import argparse
import filecmp
import json
import math
import os
import re
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
FW = os.path.dirname(HERE)
ROOT = os.path.dirname(FW)
POD_ROOT = os.path.expanduser("~/pcbs/DroneChirp-TXR")                # the pod's tree, for --snapshot-pod only
POD_LAYOUT = os.path.join("build", "thermal_layout_revb.json")        # rev B: f953 (its sim/THERMAL_LAYOUT.md "Rev B")
# thermal agent 2 (2026-11-26): the layout as placed saved on the cover's model, the cover as built and the lab fan
# (sim/thermal_layout.py --show placed --json, which records its model, frozen placement and, from 2026-12-18, its
# environment; docs/THERMAL.md 10).  Thermal agent 3: t2 #1 as placed in pl_tap4 on 6 layers
# (build/thermal_layout_ecp5_cover.json and _cover_1r2.json, untracked, kept as the record).  (2026-12-18, the ECP5's
# resume: docs/THERMAL.md 11) the frozen 8-layer placement in FROZEN_ENV, tracked, written by --make-layout.
LAYOUT_ECP5 = os.path.join(ROOT, "build", "thermal_layout_ecp5_frozen.json")
LAYOUT_ECP5_1R2 = os.path.join(ROOT, "build", "thermal_layout_ecp5_frozen_1r2.json")
# the routing record's thermal command (docs/HANDOFF_ROUTING.md 17.3; Thermal agent T2's frozen-placement gate): wb_r1's
# measured bridges, tracked as build/thermal_bridges_ecp5_wb_r1.json (a copy of build/la8/long/bridges_wb_r1.json);
# every other variable of sim/thermal_layout.py's SOLVE_ENV unset
FROZEN_ENV = dict(DRONECHIRP_LAYERS="8", THERMAL_BRIDGE8="width", THERMAL_IN4_CENTRE="0.3",
                  THERMAL_BRIDGES="build/thermal_bridges_ecp5_wb_r1.json", THERMAL_PLACEMENT="hardware/placement.json",
                  THERMAL_POUR_GROUPS="9.95,10.05,2.02,1.38;7.95,15.80,0.02,0.00;11.95,7.55,1.27,-0.12;9.95,10.05,0.27,1.38")
POD_GAINS = os.path.join(HERE, "pod_heater_gains.json")
OUT_PARAMS = os.path.join(FW, "src", "gen", "heater_params.h")
OUT_MODEL = os.path.join(FW, "test", "gen", "thermal_model.h")
thermal = TL = outline = None                  # sim/thermal.py, sim/thermal_layout.py, gen/outline.py: derive() loads them


def frozen_placement(root, layout):
    """The frozen placement the layout file was searched on ("placement": {"frozen": path in the tree}), so the
    derivation solves the board the layout was made for; THERMAL_PLACEMENT, if set, comes first."""
    try:
        p = json.load(open(layout)).get("placement", {}).get("frozen")
    except (OSError, ValueError):
        return
    if p and not os.environ.get("THERMAL_PLACEMENT") and os.path.exists(os.path.join(root, p)):
        os.environ["THERMAL_PLACEMENT"] = os.path.join(root, p)


ENV_PATHS = ("THERMAL_BRIDGES", "THERMAL_PLACEMENT")    # sim/thermal_layout.py's SOLVE_ENV_PATHS: JSON[:MODE]


def solve_env(root, layout):
    """(2026-12-18) The environment the layout file was solved in ("env", which sim/thermal_layout.py --json records):
    a variable the caller left unset takes the file's value (a path from `root`); one the caller set to anything else
    (for a file: another file's bytes) stops the run, and so does a file the environment names that does not exist
    (the model would fall back to its tables, and the powers check would fail without saying why).  A file without
    "env" (the pod's) keeps frozen_placement()'s rule.  True if the file had one."""
    try:
        env = json.load(open(layout)).get("env")
    except (OSError, ValueError):
        return False
    if env is None:
        return False
    name = os.path.basename(layout)
    for k, v in sorted(env.items()):
        have = os.environ.get(k) or None
        want = v
        if v is not None and k in ENV_PATHS:
            p, sep, mode = v.partition(":")
            if not os.path.exists(os.path.join(root, p)):
                raise SystemExit("heater_design: %s was solved with %s=%s, which does not exist" % (name, k, v))
            want = os.path.join(root, p) + sep + mode
        if have is None:
            if want is not None:
                os.environ[k] = want
            continue
        if want is None:
            same = False
        elif k in ENV_PATHS:
            h, w = have.partition(":"), want.partition(":")
            same = os.path.isfile(h[0]) and filecmp.cmp(h[0], w[0], shallow=False) and h[2] == w[2]
        else:
            same = have == want
        if not same:
            raise SystemExit("heater_design: %s was solved with %s, the environment has %s=%s: unset it, or re-solve "
                             "the layout (--make-layout)" % (name, "%s=%s" % (k, v) if v is not None else k + " unset",
                                                             k, have))
    return True


def load_modules(root):
    """The thermal model of the tree at `root` (this one, or the pod's for a snapshot)."""
    global thermal, TL, outline, KR
    for m in ("thermal", "thermal_layout", "outline"):
        sys.modules.pop(m, None)
    sys.path.insert(0, os.path.join(root, "sim"))
    import thermal as _th  # noqa: E402
    import thermal_layout as _tl  # noqa: E402
    import outline as _ol  # noqa: E402  (thermal.py puts gen/ on the path)
    thermal, TL, outline, KR = _th, _tl, _ol, _tl.KR
CASES = ["lab, fan, cover", "flight, prop wash, cover", "flight, hot day, cover"]   # load_layout(): the file's
DESIGN_CASE = "flight, prop wash, cover"
NG = 4
T_SET = 65.0
C_PER_MM2 = 11.0 * 2.4 / 6544      # J/(K mm2): the pod's PLAN.md section 7's 11 J/K for the first board's zone, times 2.4
                                   # for rev A's 6544 mm2; the pod's rev B zone (9144 mm2) is 36.9 J/K.  C_TOTAL is this
                                   # times the zone's area (zone_area_m2(), outline.ZONE)
TAU_C = 10.0                   # s, closed-loop time constant
SENSOR_LAG = 1.0               # s, TMP117 package to the board (estimate)
T_SAMPLE = 0.25                # s, TMP117 CONV = 010, AVG = 01 (Table 7-7)
T_AVG = 8 * 0.0155             # s, eight 15.5 ms conversions
P_GROUP_MAX = 2.5              # W: the default string's 0.500 A at 5 V (HEATER_GROUP_MAX_MW); select_string() sets it
P_TOTAL_MAX = 9.0              # W: HEATER_MAX_MW default (this board's own heater buck; prop wash uses about 6.7-7.8 W on
                               # 6 layers, 7.5-8.8 W on 8, sim/thermal_layout.py, either string)
KR = None                      # the resistors' share: KR P^2 (thermal_layout.KR, set by load_modules)
# the heater current set point (schematic, gen/sch_heat.py): PWM 0-3.3 V -> R1 16.9 k -> C1 1 uF -> R2 16.9 k -> C2 1 uF
# || R3 6.81 k -> 0-0.553 V across the 1 ohm sense = 0-0.553 A (config.h HEATER_FS_MA_AT_3V3; rp15, design x 3.3 / 3.0:
# 6.04 k and 0.500 A before); select_string() sets R3
PWM_R1, PWM_C1, PWM_R2, PWM_C2, PWM_R3 = 16.9e3, 1e-6, 16.9e3, 1e-6, 6.81e3
RATE_W_PER_S = 0.2             # W/s per group
# The heater strings (DRONECHIRP_HEATER, the name gen/ and sim/ read; the firmware's HEATER_STRING_1R2): each one's
# group limit, set-point divider and layout file.  Every run derives both; the headers hold both, the default's under
# #else.  The 1r2 layout file is the default's layout re-saved with DRONECHIRP_HEATER=1r2 (sim/thermal_layout.py
# --show placed --json): the same heaters and sensors, the 1.2 ohm strings' heat split and limit.
STRINGS = {
    "1r5": dict(p_group_max=2.5, r3=6.81e3, layout=LAYOUT_ECP5,
                label="five 1.5 ohm 2512s, 0.50 A design (0.553 A full scale), 2.5 W a group (the default)"),
    "1r2": dict(p_group_max=3.0, r3=7.5e3, layout=LAYOUT_ECP5_1R2,
                label="five 1.2 ohm 2512s, 0.60 A full scale, 3.0 W a group (HEATER_STRING_1R2, opt-in)"),
}
STRING = "1r5"                 # the string being derived (select_string)


def select_string(name):
    """Derive for heater string `name`: its constants here, and DRONECHIRP_HEATER for sim/thermal.py (load_modules
    re-imports it)."""
    global STRING, P_GROUP_MAX, PWM_R3
    STRING = name
    P_GROUP_MAX, PWM_R3 = STRINGS[name]["p_group_max"], STRINGS[name]["r3"]
    os.environ["DRONECHIRP_HEATER"] = name


def config_define(name, string=None):
    """A #define's integer value from src/config.h (the full scale and the group limit the derivation checks), as
    heater string `string` (default: the one being derived) compiles it: config.h's #if defined(HEATER_STRING_1R2)
    block first, then the whole file."""
    txt = open(os.path.join(FW, "src", "config.h")).read()
    blk = re.search(r"#if defined\(HEATER_STRING_1R2\)(.*?)#else(.*?)#endif", txt, re.S)
    for t in ([blk.group(1) if (string or STRING) == "1r2" else blk.group(2)] if blk else []) + [txt]:
        m = re.search(r"#define\s+%s\s+(\d+)" % name, t)
        if m:
            return int(m.group(1))
    raise AssertionError("config.h has no %s" % name)


def load_layout(layout):
    d = json.load(open(layout))
    # the model the layout was searched and saved on (sim/thermal_layout.py's "model": each case's inputs; files
    # without one predate the per-case h of 2026-11-26 and were made on thermal.SINGLE_H, one h of 4 over the zone),
    # and its cases (the lab's: "lab, fan, cover" since then): responses() solves on them
    global CASES
    m = d.get("model")
    TL.BASE = dict(thermal.SINGLE_H) if m is None else {c: dict(v) for c, v in m["cases"].items()}
    CASES = list(d["layouts"][0]["powers_w"])
    lay = d["layouts"][0]
    el, nodes = TL.layout_from_dict(lay)
    return d, lay, el, nodes


def responses(el, nodes, name):
    """T0 (sensors, no heater), GR and GQ (sensors x groups, K/W) for one case, as thermal_layout.direct builds them."""
    p = TL.Plate(name, **TL.overrides({}, name))     # the case's own inputs, under the layout file's model
    W = TL.obs_matrix(nodes)
    fR, fQ = [], []
    for g in range(NG):
        qR = np.zeros(TL.NXM * TL.NYM)
        qQ = np.zeros(TL.NXM * TL.NYM)
        for kind, rot, I, J, gg in el.el:
            if gg != g:
                continue
            v = TL.patch_vector(TL.KMAP[(kind, rot)], I, J)
            if kind == "R":
                qR += v / TL.N_R
            else:
                qQ += v
        fR.append(p.solve(qR))
        fQ.append(p.solve(qQ))
    T0 = (W @ p.T0)[getattr(TL, "NO", TL.NC):]   # the sensors follow the observed parts
    GR = np.array([(W @ f)[getattr(TL, "NO", TL.NC):] for f in fR]).T
    GQ = np.array([(W @ f)[getattr(TL, "NO", TL.NC):] for f in fQ]).T
    return T0, GR, GQ


def steady(T0, GR, GQ):
    """The loops' steady state: powers, and which loops hold their sensor at the set point.  A loop held at 0 or
    2 W does not; if the groups together need more than the total limit the firmware scales them all down, and
    none does."""
    P, held = TL.clamped_powers(GR, GQ, T_SET - T0, "current")
    reg = [int(k not in held) for k in range(NG)]
    if P.sum() > P_TOTAL_MAX + 0.01:
        reg = [0] * NG
    return P, reg


def incremental(GR, GQ, P):
    return GR * (2 * KR * P)[None, :] + GQ * (1 - 2 * KR * P)[None, :]


def zone_area_m2():
    x0, x1, y0, y1 = outline.ZONE
    return (x1 - x0) * (y1 - y0) * 1e-6


def c_total():
    return C_PER_MM2 * zone_area_m2() * 1e6


def diffusion_lags(lay):
    """Each loop's sensor to its group's nearest heater element (board frame, mm), and d^2 / alpha."""
    alpha = thermal.sheet() / (c_total() / zone_area_m2())
    dist = []
    for k, s in enumerate(lay["sensors"]):
        dist.append(min(math.hypot(h["x"] - s["x"], h["y"] - s["y"]) for h in lay["heaters"] if h["group"] == k + 1))
    return [(d * 1e-3) ** 2 / alpha for d in dist], dist, alpha


def pwm_filter():
    """The set-point filter's DC gain and poles: C1 dv1/dt = (vin - v1)/R1 - (v1 - v2)/R2,
    C2 dv2/dt = (v1 - v2)/R2 - v2/R3."""
    a = np.array([[-1 / (PWM_R1 * PWM_C1) - 1 / (PWM_R2 * PWM_C1), 1 / (PWM_R2 * PWM_C1)],
                  [1 / (PWM_R2 * PWM_C2), -1 / (PWM_R2 * PWM_C2) - 1 / (PWM_R3 * PWM_C2)]])
    poles = np.sort(-np.linalg.eigvals(a).real)          # rad/s
    gain = PWM_R3 / (PWM_R1 + PWM_R2 + PWM_R3)
    return gain, poles


def simulate(T0, GR, GQ, C, lags, kp, ki, t_end, step_at=None, dt=0.05):
    """The coupled nonlinear 4-node model with heater-side lags, the firmware's PI with clamping anti-windup, group
    and total limits, rate limit, 0.25 s sampling and 7.8125 mC quantisation.  Returns (t, T sensors, P groups)."""
    L = np.linalg.inv(GR * 5 / 6 + GQ / 6)
    T = T0.copy()
    q = np.zeros(NG)
    P = np.zeros(NG)
    integ = np.zeros(NG)
    t_next = 0.0
    out_t, out_T, out_P = [], [], []
    Tamb = T0.copy()
    for i in range(int(t_end / dt)):
        t = i * dt
        if step_at is not None and t >= step_at:
            Tamb = T0 - 10.0
        if t >= t_next - 1e-9:
            t_next += T_SAMPLE
            meas = np.round(T / 0.0078125) * 0.0078125
            e = T_SET - meas
            u = kp * e + integ
            want = np.clip(u, 0, P_GROUP_MAX)
            tot = want.sum()
            if tot > P_TOTAL_MAX:
                want *= P_TOTAL_MAX / tot
            newP = np.clip(want, P - RATE_W_PER_S * T_SAMPLE, P + RATE_W_PER_S * T_SAMPLE)
            for k in range(NG):
                sat_hi = newP[k] < u[k] - 1e-9
                sat_lo = newP[k] > u[k] + 1e-9
                if not ((sat_hi and e[k] > 0) or (sat_lo and e[k] < 0)):
                    integ[k] = min(max(integ[k] + ki[k] * e[k] * T_SAMPLE, 0.0), P_GROUP_MAX)
            P = newP
        q += (P - q) * dt / np.array(lags)
        target = Tamb + GR @ (KR * q * q) + GQ @ (q - KR * q * q)
        T += dt * (L @ (target - T)) / C
        if i % int(1.0 / dt) == 0:
            out_t.append(t)
            out_T.append(T.copy())
            out_P.append(P.copy())
    return np.array(out_t), np.array(out_T), np.array(out_P)


def derive(root, layout):
    """The whole derivation on the tree at `root` for the layout file `layout`: every number the two headers need."""
    solve_env(root, layout) or frozen_placement(root, layout)     # before thermal.py reads its environment
    load_modules(root)
    d, lay, el, nodes = load_layout(layout)
    assert d["groups"] == NG and d["split"] == "current", "expected the four-group, current-split layout"
    assert abs(d["tset"] - T_SET) < 1e-9 and abs(d["p_total"] - P_TOTAL_MAX) < 1e-9
    assert root != ROOT or abs(d.get("r_string", TL.R_STRING) - TL.R_STRING) < 1e-9, \
        "%s was saved for a %s ohm string, not this one's %s ohm" % (os.path.basename(layout), d.get("r_string"), TL.R_STRING)
    res = {}
    print("1. steady state (%s, layout '%s', model %s): sensor rows, group columns" % (
        os.path.relpath(layout, root), lay["label"], d.get("model", {}).get("name", "single-h")))
    for name in CASES:
        T0, GR, GQ = responses(el, nodes, name)
        P, reg = steady(T0, GR, GQ)
        Pd, regd = steady(T0 - 10.0, GR, GQ)
        res[name] = dict(T0=T0, GR=GR, GQ=GQ, P=P, reg=reg, P_drop=Pd, reg_drop=regd)
        want = lay["powers_w"][name]
        print("  %-26s T0 %s C; P for 65 C %s W (layout file %s); 10 C colder: %s W, regulating %s" % (
            name, np.round(T0, 2), np.round(P, 3), want, np.round(Pd, 2), regd))
        assert np.allclose(P, want, atol=0.02), "the model does not reproduce %s's powers" % os.path.basename(layout)
    M = res[DESIGN_CASE]
    G = incremental(M["GR"], M["GQ"], M["P"])
    Meq = M["GR"] * 5 / 6 + M["GQ"] / 6
    print("   %s: loop gains G_kk %s K/W (GR %s, GQ %s)" % (DESIGN_CASE, np.round(np.diag(G), 2),
                                                          np.round(np.diag(M["GR"]), 2), np.round(np.diag(M["GQ"]), 2)))
    C = np.full(NG, c_total() / NG)
    L = np.linalg.inv(Meq)
    ev = np.linalg.eigvals(np.diag(1 / C) @ L)
    assert (ev.real > 0).all(), "the lumped model is unstable"
    lags, dist, alpha = diffusion_lags(lay)
    fgain, fpoles = pwm_filter()
    t_filter = float(np.sum(1 / fpoles))                 # the filter's lags add to the dead time (sum of time constants)
    ripple = fgain * 4 / math.pi * 1.65 * np.prod(fpoles / (2 * math.pi * 16e6 / 4096))   # fundamental at 3.9 kHz
    print("   PWM set-point filter: gain %.4f (3.3 V -> %.1f mV = %.1f mA), poles %.1f and %.1f Hz (time constants %.1f "
          "and %.1f ms: %.3f s of the dead time); ripple at 3.9 kHz %.1f uA" % (
              fgain, 3300 * fgain, 3300 * fgain, fpoles[0] / 2 / math.pi, fpoles[1] / 2 / math.pi,
              1e3 / fpoles[0], 1e3 / fpoles[1], t_filter, ripple * 1e6))
    fs_ma, gmax_mw = config_define("HEATER_FS_MA_AT_3V3"), config_define("HEATER_GROUP_MAX_MW")
    assert abs(3300 * fgain - fs_ma) < 1, "the filter's DC gain must give config.h's HEATER_FS_MA_AT_3V3 (%d mA)" % fs_ma
    assert abs(gmax_mw - P_GROUP_MAX * 1e3) < 0.5, "P_GROUP_MAX must be config.h's HEATER_GROUP_MAX_MW (%d mW)" % gmax_mw
    # the thermal model's I_MAX is the most a group carries: the firmware's cap, the design current (HEATER_GROUP_MAX_MA),
    # which rp15's ladder no longer equals (its full scale is the design x 3.3 / 3.0)
    design_ma = config_define("HEATER_GROUP_MAX_MA")
    assert design_ma <= fs_ma + 1, "the design current must be within the ladder's full scale"
    assert root != ROOT or (abs(TL.I_MAX * 1e3 - design_ma) < 2 and abs(TL.P_GROUP_MAX - P_GROUP_MAX) < 1e-9), \
        "sim/thermal_layout.py's I_MAX / P_GROUP_MAX must match the design current and P_GROUP_MAX"
    theta = [lg + SENSOR_LAG + T_SAMPLE / 2 + T_AVG / 2 + t_filter for lg in lags]
    print("2. dynamics: C_k = %.2f J/K (%.0f J/(m^2 K) over %.0f mm^2); time constants %s s; diffusivity %.2e m^2/s; "
          "nearest heater %s mm; diffusion lags %s s; dead time theta %s s" % (
              C[0], c_total() / zone_area_m2(), zone_area_m2() * 1e6, np.round(np.sort(1 / ev.real)[::-1], 1), alpha,
              np.round(dist, 1), np.round(lags, 1), np.round(theta, 1)))
    kp, ki, ti, tau = [], [], [], []
    for k in range(NG):
        tk = C[k] * Meq[k, k]
        kpk = tk / (G[k, k] * (TAU_C + theta[k]))
        tik = min(tk, 4 * (TAU_C + theta[k]))
        tau.append(tk)
        kp.append(kpk)
        ti.append(tik)
        ki.append(kpk / tik)
    print("3. SIMC, tau_c %.0f s: tau_k %s s, Kp %s mW/C, Ti %s s, Ki %s mW/(C s)" % (
        TAU_C, np.round(tau, 1), np.round(np.array(kp) * 1e3, 1), np.round(ti, 1), np.round(np.array(ki) * 1e3, 3)))
    kp_a, ki_a = np.array(kp), np.array(ki)
    for name in CASES:
        r = res[name]
        t, Ts, Ps = simulate(r["T0"], r["GR"], r["GQ"], C, lags, kp_a, ki_a, 4 * 3600, step_at=2 * 3600)
        settled = Ts[(t > 6000) & (t < 7200)]
        regd = np.array(r["reg_drop"], bool)
        after = Ts[t > 3 * 3600][:, regd] if regd.any() else np.zeros((1, 1)) + T_SET
        print("   %-26s overshoot %+.2f C, last 20 min before the step within %.4f C, after the 10 C drop: %s, "
              "peak power %.2f W" % (name, (Ts.max() - T_SET), np.abs(settled - T_SET).max(),
                                      ("final within %.4f C" % np.abs(after - T_SET).max()) if regd.any()
                                      else "no loop can hold (the %.1f W budget is spent)" % P_TOTAL_MAX,
                                      Ps.sum(1).max()))
    lst = lambda a: [float(x) for x in np.ravel(a)]   # noqa: E731
    return dict(layout=os.path.relpath(layout, root), label=lay["label"], kr=float(KR), pwm_r3=PWM_R3, kp=lst(kp),
                ki=lst(ki), ti=lst(ti),
                tau=lst(tau), theta=lst(theta), lags=lst(lags), G_diag=lst(np.diag(G)), C=lst(C),
                cases={name: dict(T0=lst(r["T0"]), GR=[lst(row) for row in r["GR"]], GQ=[lst(row) for row in r["GQ"]],
                                  P=lst(r["P"]), P_drop=lst(r["P_drop"]), reg=[int(x) for x in r["reg"]],
                                  reg_drop=[int(x) for x in r["reg_drop"]]) for name, r in res.items()})


def restore_env(env):
    for k in set(os.environ) - set(env):
        del os.environ[k]
    os.environ.update(env)


def make_layout():
    """Both strings' layout files: sim/thermal_layout.py --show placed --json on the frozen placement in FROZEN_ENV (the
    caller's THERMAL_* and DRONECHIRP_LAYERS replaced), which records that environment in the file."""
    import subprocess
    for name in ("1r5", "1r2"):
        env = {k: v for k, v in os.environ.items() if not k.startswith("THERMAL_") and k != "DRONECHIRP_LAYERS"}
        env.update(FROZEN_ENV, DRONECHIRP_HEATER=name)
        out = os.path.relpath(STRINGS[name]["layout"], ROOT)
        cmd = [sys.executable, os.path.join("sim", "thermal_layout.py"), "--groups", "%d" % NG, "--tset", "%g" % T_SET,
               "--show", "placed", "--json", out]
        print("== heater string %s: %s" % (name, " ".join(cmd)))
        r = subprocess.run(cmd, cwd=ROOT, env=env)
        if r.returncode:
            raise SystemExit("heater_design: sim/thermal_layout.py exit %d" % r.returncode)
        d = json.load(open(os.path.join(ROOT, out)))
        d["source"] = ("firmware/tools/heater_design.py --make-layout: the frozen 8-layer placement (%s) on the cover's "
                       "model, in FROZEN_ENV (the routing record's thermal command, docs/HANDOFF_ROUTING.md 17.3)"
                       % FROZEN_ENV["THERMAL_PLACEMENT"])
        json.dump(d, open(os.path.join(ROOT, out), "w"), indent=1)
        print("wrote %s (env %s)" % (out, d["env"]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--snapshot-pod", nargs="?", const=POD_ROOT, metavar="POD_ROOT",
                    help="derive the pod's gains on its tree (read only) and write tools/pod_heater_gains.json")
    ap.add_argument("--make-layout", action="store_true",
                    help="re-solve both strings' layout files (the frozen placement, FROZEN_ENV) with sim/thermal_layout.py")
    a = ap.parse_args()
    if a.snapshot_pod:
        r = derive(a.snapshot_pod, os.path.join(a.snapshot_pod, POD_LAYOUT))
        r["source"] = "the pod's %s (DroneChirp-TXR rev B; tools/pod_heater_gains.json)" % r["layout"]
        json.dump(r, open(POD_GAINS, "w"), indent=1)
        print("wrote %s" % os.path.relpath(POD_GAINS, FW))
        return
    if a.make_layout:
        make_layout()
        return
    env = dict(os.environ)
    rs = {}
    for name in ("1r5", "1r2"):
        restore_env(env)                         # each string's derivation starts from the caller's environment
        select_string(name)
        layout = STRINGS[name]["layout"]
        print("== heater string %s: %s" % (name, STRINGS[name]["label"]))
        if os.path.exists(layout):
            r = derive(ROOT, layout)
            r["source"] = "this board's %s" % r["layout"]
        elif name == "1r5":
            r = json.load(open(POD_GAINS))
            r.setdefault("pwm_r3", PWM_R3)
            print("heater_design: %s does not exist yet: the pod's gains, from %s (%s)" % (
                os.path.relpath(layout, ROOT), os.path.relpath(POD_GAINS, FW), r["source"]))
            print("   Kp %s mW/C, Ki %s mW/(C s), Ti %s s" % (np.round(np.array(r["kp"]) * 1e3, 1),
                                                             np.round(np.array(r["ki"]) * 1e3, 4), np.round(r["ti"], 1)))
        else:
            raise SystemExit("heater_design: %s is missing: solve it with tools/heater_design.py --make-layout"
                             % os.path.relpath(layout, ROOT))
        r["string"] = STRINGS[name]["label"]
        rs[name] = r
    restore_env(env)
    params = render_params(rs)
    model = render_model(rs)
    if a.check:
        stale = [p for p, txt in ((OUT_PARAMS, params), (OUT_MODEL, model)) if not os.path.exists(p) or open(p).read() != txt]
        if stale:
            raise SystemExit("stale: %s (run make gen)" % ", ".join(stale))
        print("heater_design: outputs up to date")
        return
    os.makedirs(os.path.dirname(OUT_PARAMS), exist_ok=True)
    os.makedirs(os.path.dirname(OUT_MODEL), exist_ok=True)
    open(OUT_PARAMS, "w").write(params)
    open(OUT_MODEL, "w").write(model)
    print("wrote %s, %s" % (os.path.relpath(OUT_PARAMS, FW), os.path.relpath(OUT_MODEL, FW)))


def fmt4(fmt, v):
    return ", ".join(fmt % x for x in v)


def render_params(rs):
    """heater_params.h: each heater string's gains, HEATER_STRING_1R2's first and the default's under #else."""
    def body(r):
        G = r["G_diag"]
        return [" * %s: %s," % (r["string"], r["source"]),
                " * layout '%s'." % r["label"],
                " * Design case \"%s\": loop gains G_kk %s K/W; C_k %.2f J/K;" % (DESIGN_CASE, fmt4("%.2f", G), r["C"][0]),
                " * tau_k = C_k Meq_kk %s s;" % fmt4("%.1f", r["tau"]),
                " * diffusion lags %s s; dead time %s s." % (fmt4("%.1f", r["lags"]), fmt4("%.1f", r["theta"])),
                " */",
                "#define HEATER_KP_MW_PER_C   { %s }" % fmt4("%.1ff", [k * 1e3 for k in r["kp"]]),
                "#define HEATER_KI_MW_PER_CS  { %s }" % fmt4("%.4ff", [k * 1e3 for k in r["ki"]]),
                "#define HEATER_TI_S          { %s }" % fmt4("%.1ff", r["ti"])]
    L = ["/* heater_params.h - GENERATED by tools/heater_design.py from the thermal model of the heater layout, one set of",
         " * gains per heater string (config.h HEATER_STRING_1R2, or the default).  See the script's docstring.  Do not",
         " * edit: change the script and run `make gen`.",
         " * SIMC with tau_c = %.0f s: Kp = tau_k / (G_kk (tau_c + theta)), Ti = min(tau_k, 4 (tau_c + theta))." % TAU_C,
         " */",
         "#ifndef HEATER_PARAMS_H", "#define HEATER_PARAMS_H", "",
         "#if defined(HEATER_STRING_1R2)", "/*"] + body(rs["1r2"]) + ["#else", "/*"] + body(rs["1r5"]) + [
         "#endif",
         "#define HEATER_RATE_MW_PER_S %.1ff" % (RATE_W_PER_S * 1e3),
         "#define HEATER_SAMPLE_S      %.3ff" % T_SAMPLE,
         "", "#endif", ""]
    return "\n".join(L)


def render_model(rs):
    """thermal_model.h: each heater string's lumped model, HEATER_STRING_1R2's first and the default's under #else."""
    def body(r):
        L = ["/* %s: from %s */" % (r["string"], r["source"]),
             "#define TM_KR_PER_W %.4f" % r["kr"],
             "static const double tm_C[TM_NG] = { %s };" % fmt4("%.4f", r["C"]),
             "static const double tm_lag_s[TM_NG] = { %s };" % fmt4("%.3f", r["lags"]),
             "/* the heater set-point filter (schematic): R1, C1, R2, C2, R3 */",
             "static const double tm_pwm_filter[5] = { %g, %g, %g, %g, %g };" % (PWM_R1, PWM_C1, PWM_R2, PWM_C2,
                                                                                r["pwm_r3"]),
             "static const struct {",
             "    const char *name;",
             "    double T0[TM_NG], GR[TM_NG][TM_NG], GQ[TM_NG][TM_NG];",
             "    double p_w[TM_NG], p_drop_w[TM_NG];",
             "    int reg[TM_NG], reg_drop[TM_NG];",
             "} tm_cases[TM_NCASES] = {"]
        for name in CASES:
            c = r["cases"][name]
            L.append("    { \"%s\"," % name)
            L.append("      { %s }," % fmt4("%.4f", c["T0"]))
            L.append("      { " + ", ".join("{ %s }" % fmt4("%.5f", row) for row in c["GR"]) + " },")
            L.append("      { " + ", ".join("{ %s }" % fmt4("%.5f", row) for row in c["GQ"]) + " },")
            L.append("      { %s }, { %s }," % (fmt4("%.4f", c["P"]), fmt4("%.4f", c["P_drop"])))
            L.append("      { %s }, { %s } }," % (fmt4("%d", c["reg"]), fmt4("%d", c["reg_drop"])))
        return L + ["};"]
    L = ["/* thermal_model.h - GENERATED by tools/heater_design.py: the lumped 4-node model of the regulated zone for",
         " * test/test_heater.c, one per heater string (config.h HEATER_STRING_1R2, or the default).",
         " * Each node relaxes towards the plate's steady state for the lagged group powers q: C dT/dt = L (T_ss(q) - T),",
         " * L = Meq^-1, Meq = GR 5/6 + GQ/6, T_ss(q) = T0 + GR (KR q^2) + GQ (q - KR q^2) (the resistors take KR q^2, the",
         " * pass transistor the rest).  Per case: T0, GR, GQ (sensor rows, group columns, K/W), the steady-state powers and which",
         " * loops regulate, at the case's air and 10 C colder. */",
         "#ifndef THERMAL_MODEL_H", "#define THERMAL_MODEL_H", "",
         "#define TM_NG %d" % NG,
         "#define TM_NCASES %d" % len(CASES),
         "#define TM_P_TOTAL_MAX_MW %.0f" % (P_TOTAL_MAX * 1e3),
         "#if defined(HEATER_STRING_1R2)"] + body(rs["1r2"]) + ["#else"] + body(rs["1r5"]) + ["#endif", "", "#endif", ""]
    return "\n".join(L)


if __name__ == "__main__":
    main()
