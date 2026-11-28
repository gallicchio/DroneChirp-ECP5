#!/usr/bin/env python3
"""analyse.py - turn em_lib's openEMS runs into Touchstone files, compact models, tables and figures.

    python sim/em_lib/analyse.py [launch] [vias] [footprints] [diffs]

Writes data/touchstone/*.sNp (50 ohm, the planes in each section of README.md), data/compact.json, and the figures in
docs/images/sim/em_lib_*.png.  A model whose runs are missing is skipped and listed.
"""
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import em3d  # noqa: E402
import plotstyle as P  # noqa: E402

TS = os.path.join(HERE, "data", "touchstone")
COMPACT = os.path.join(HERE, "data", "compact.json")
db = lambda x: 20 * np.log10(np.maximum(abs(x), 1e-12))


def have(name, ports):
    return all(os.path.exists(os.path.join(em3d.OUT, "%s_p%d.npz" % (name, k))) for k in ports)


def sym2(S):
    """Fill a two-port from one excitation by reciprocity and symmetry (S22 = S11, S12 = S21)."""
    S[:, 0, 1] = S[:, 1, 0]
    S[:, 1, 1] = S[:, 0, 0]
    return S


def pi_fit(f, S, z0=50.0, fmax=12e9, series_c=False):
    """Shunt C1 - series (L, or C if series_c) - shunt C2, plus a delay, at 50 ohm: the compact model."""
    from scipy.optimize import least_squares
    m = (f >= 0.4e9) & (f <= fmax)                     # (S1b: from 0.4 GHz, above the DC-free pulse's weak band)
    fm, Sm = f[m], S[m]
    w = 2 * np.pi * fm

    def model(x):
        C1, X, C2, tau = x
        y1, y2 = 1j * w * C1 * 1e-12, 1j * w * C2 * 1e-12
        zs = 1 / (1j * w * X * 1e-12) if series_c else 1j * w * X * 1e-9
        A, B = 1 + zs * y2, zs
        C, D = y1 + y2 + y1 * zs * y2, 1 + y1 * zs
        den = A + B / z0 + C * z0 + D
        ph = np.exp(-1j * w * tau * 1e-12)               # half the delay each side
        return ((A + B / z0 - C * z0 - D) / den * ph, 2 / den * ph, (-A + B / z0 - C * z0 + D) / den * ph)

    def res(x):
        a, b, c = model(x)
        e = np.concatenate([a - Sm[:, 0, 0], b - Sm[:, 1, 0], c - Sm[:, 1, 1]])
        return np.concatenate([e.real, e.imag])
    best = None
    for x0 in ([0.1, 0.5, 0.1, 5.0], [0.3, 0.1, 0.3, 1.0], [0.05, 1.5, 0.05, 10.0]):
        r = least_squares(res, x0, bounds=([0, 1e-4, 0, -30], [5, 20, 5, 100]))
        if best is None or r.cost < best.cost:
            best = r
    C1, X, C2, tau = best.x
    return {"C1_pF": round(C1, 4), ("Cs_pF" if series_c else "L_nH"): round(X, 4), "C2_pF": round(C2, 4),
            "tau_ps": round(tau, 2), "rms": round(float(np.sqrt(np.mean(best.fun ** 2))), 4)}


def save(name, f, S, comment):
    os.makedirs(TS, exist_ok=True)
    return em3d.write_touchstone(os.path.join(TS, name), f, S, comment)


def compact_store(key, val):
    d = json.load(open(COMPACT)) if os.path.exists(COMPACT) else {}
    d[key] = val
    json.dump(d, open(COMPACT, "w"), indent=1)


def band_worst(f, x, a, b):
    m = (f >= a) & (f <= b)
    return round(float(db(x[m]).max()), 2)


def checks(f, S, lo=0.25e9):
    """Passivity and reciprocity of an N-port (S1c; CLAUDE_PCB.md section 14): the largest singular value of S over
    lo-12 GHz (at most 1 if passive; a lossless solve reaches 1 only where every port's power leaves by the ports), and
    the largest |S_ij - S_ji| there (reciprocal: within about 1e-3)."""
    m = f >= lo
    sv = np.linalg.svd(S[m], compute_uv=False)[:, 0]
    rec = np.abs(S[m] - np.transpose(S[m], (0, 2, 1))).max(axis=(1, 2))
    b6 = f[m] <= 6e9
    return dict(max_sv=round(float(sv.max()), 4), max_sv_ghz=round(float(f[m][np.argmax(sv)] / 1e9), 2),
                max_sv_0_6=round(float(sv[b6].max()), 4),
                recip_err=round(float(rec.max()), 5), recip_err_ghz=round(float(f[m][np.argmax(rec)] / 1e9), 2),
                recip_err_0_6=round(float(rec[b6].max()), 5))


def chip_figure(f, S, ports, fig, title):
    """Reflections at every port, and every transfer (the lines into their pins near 0 dB, the rest leakage)."""
    figure, ax = P.axes(2, h=3.2)
    m = f >= 0.25e9
    for i in range(len(ports)):
        P.line(ax[0], f[m] / 1e9, db(S[m, i, i]), i, "S%d%d" % (i + 1, i + 1))
    k = 0
    for i in range(len(ports)):
        for j in range(i):
            P.line(ax[1], f[m] / 1e9, db(S[m, i, j]), k, "S%d%d" % (i + 1, j + 1))
            k += 1
    P.spec(ax[0], 0.25, 6, -20, "-20 dB (the land spec)")
    ax[0].set_ylim(-60, 0)
    ax[1].set_ylim(-120, 5)
    ax[0].set_xlim(0, 12)
    ax[0].set_ylabel("reflection, dB", color=P.INK)
    ax[1].set_ylabel("transfer, dB", color=P.INK)
    P.finish(figure, ax, fig, title)


def vias():
    import via_models as V
    out = {}
    fig, ax = P.axes(1)
    k = 0
    for case in ("f2in2", "f2in2_ap", "f2in2_ap8", "f2in2_nognd", "f2in2_2gnd", "f2b", "b2in2", "b2in2_ap", "b2in2_ap8",
                 "q2", "q2_ap", "q2_ap1", "q2_abut_ap1", "f2in2_ap8g95", "f2in2_ap8cut"):
        name = "via_" + case
        if not have(name, [1, 2]):
            continue
        # the port planes sit 1.2 mm inside the window: move them to 0.6 mm from the via's centre
        f, S = em3d.smatrix(name, [1, 2], deembed={1: V.L_IN - 1.2 - 0.6, 2: V.L_OUT - 1.2 - 0.6})
        S = em3d.low_band(f, S)
        p = save(name, f, S, "em_lib via transition %s (via_models.py): ports at +-0.6 mm from the via, 50 ohm" % case)
        fit = pi_fit(f, S)
        out[case] = dict(s11_worst_0_6=band_worst(f, S[:, 0, 0], F_LO, 6e9), s11_worst_6_12=band_worst(f, S[:, 0, 0], 6e9, 12e9),
                         s11_at={("%g" % g): round(float(np.interp(g * 1e9, f, db(S[:, 0, 0]))), 2) for g in (1.875, 3.75, 5, 6, 12)},
                         s22_at={("%g" % g): round(float(np.interp(g * 1e9, f, db(S[:, 1, 1]))), 2) for g in (1.875, 3.75, 5, 6, 12)},
                         s21_at={("%g" % g): round(float(np.interp(g * 1e9, f, db(S[:, 1, 0]))), 3) for g in (0.1, 1.875, 3.75, 5, 6)},
                         s21_6=round(float(np.interp(6e9, f, db(S[:, 1, 0]))), 3), s21_12=round(float(np.interp(12e9, f, db(S[:, 1, 0]))), 3),
                         fit=fit, touchstone=os.path.relpath(p, HERE))
        P.line(ax[0], f / 1e9, db(S[:, 0, 0]), k, case)
        k += 1
    if out:
        P.spec(ax[0], 0, 6, -20, "-20 dB")
        ax[0].set_ylabel("S11, dB", color=P.INK)
        P.finish(fig, ax, "em_lib_vias.png", "Via transitions: return loss at the via (+-0.6 mm planes)")
    compact_store("vias", out)
    return out


def footprints():
    import footprints_em as FE
    out = {}
    for size in ("0402", "0603"):
        r = {}
        for part in ("short", "open", "short_rel", "open_rel"):
            name = "fp_s%s_%s" % (size, part)
            if not have(name, [1]):
                continue
            g = FE.SER[size]
            dl = FE.L_LINE - 1.2 - g["pw"] / 2   # the planes: 1.2 mm inside the window -> the pads' outer edges
            #                                       (S1b: was L_LINE - 1.2, which put them at the pads' centres)
            # one excitation, the land symmetric (S22 = S11, S12 = S21): b1 = S11 a1 + S21 a2, b2 = S21 a1 + S11 a2,
            # solved exactly (S1b: S1's b/a took port 2 as a 50 ohm load; it is the model line's own 51.4 ohm)
            f, runs, A, B, zline = em3d.waves(name, [1, 2], deembed={1: dl, 2: dl})
            a1, a2, b1, b2 = A[1][1], A[1][2], B[1][1], B[1][2]
            den = a1 ** 2 - a2 ** 2
            S2 = np.zeros((len(f), 2, 2), complex)
            S2[:, 0, 0] = (a1 * b1 - a2 * b2) / den
            S2[:, 1, 0] = (a1 * b2 - a2 * b1) / den
            S2 = em3d.low_band(f, sym2(S2))
            p = save(name, f, S2, "em_lib %s series land, part %s (footprints_em.py), planes at the pads' outer edges" % (size, part))
            r[part] = dict(fit=pi_fit(f, S2, series_c=part.startswith("open")), touchstone=os.path.relpath(p, HERE),
                           s11_6=round(float(np.interp(6e9, f, db(S2[:, 0, 0]))), 2),
                           s11_12=round(float(np.interp(12e9, f, db(S2[:, 0, 0]))), 2),
                           s11_worst_0_6=band_worst(f, S2[:, 0, 0], F_LO, 6e9),
                           s11_worst_6_12=band_worst(f, S2[:, 0, 0], 6e9, 12e9),
                           s21_6=round(float(np.interp(6e9, f, db(S2[:, 1, 0]))), 3),
                           passivity_6=round(float(np.interp(6e9, f, abs(S2[:, 0, 0]) ** 2 + abs(S2[:, 1, 0]) ** 2)), 3))
            LANDS[(size, part)] = (f, S2)
        if r:
            out[size] = r
    for case, ports in (("pe43711", [1, 2, 3, 4]), ("lfcg", [1, 2, 3, 4]), ("lfcv", [1, 2, 3, 4]),
                        ("pe42540", [1, 2, 6, 7]), ("taps", [1, 2, 3, 4]), ("taps_fixed", [1, 2, 3, 4])):
        name = "fp_" + case
        done = [k for k in ports if os.path.exists(os.path.join(em3d.OUT, "%s_p%d.npz" % (name, k)))]
        if len(done) < len(ports):
            out[case] = "runs %s of %s done" % (done, ports)
            continue
        f, S = em3d.smatrix(name, ports)
        S = em3d.low_band(f, S)
        p = save(name, f, S, "em_lib %s footprint as laid on the pod (footprints_em.py): line ports at the window's "
                             "edges (planes 0.4-1.2 mm in), internal ports pin-to-In1, 50 ohm" % case)
        # S_ij labels are the Touchstone file's port order (index i+1 of `ports`), not the model's port numbers
        sw = lambda a, b: {"S%d%d" % (i + 1, j + 1): band_worst(f, S[:, i, j], a, b)
                           for i in range(len(ports)) for j in range(len(ports)) if i >= j}
        out[case] = dict(touchstone=os.path.relpath(p, HERE), ports=ports, s_worst_0_6=sw(0.05e9, 6e9),
                         s_worst_3g7_12=sw(3.7e9, 12e9), s_worst_gnss=sw(1.16e9, 1.61e9), checks=checks(f, S))
        # each through path (a line or pad into its pin, |S| > -2 dB at 0.4-1 GHz), the rest at 50 ohm: shunt C -
        # series L - shunt C plus delay, fitted 0.4-6 GHz (S1c: README 5.2's pin compact models)
        #   A path the lossless C-L-C cannot describe (rms over 0.02: e.g. the taps' main line, loaded by its resistive
        #   pick-offs) is stored as such, and the Touchstone file is the model.  (The line-to-pin paths fit only with
        #   em3d.waves' lumped-port polarity; before it they read -1 at DC.)
        lb = (f >= 0.4e9) & (f <= 1e9)
        fits = {"%d-%d" % (j + 1, i + 1): pi_fit(f, S[:, [j, i]][:, :, [j, i]], fmax=6e9)
                for i in range(len(ports)) for j in range(i) if np.abs(S[lb, i, j]).min() > 0.8}
        out[case]["pi_fits"] = {k: (v if v["rms"] <= 0.02 else dict(rms=v["rms"], note="not a lossless C-L-C: use "
                                    "the Touchstone file")) for k, v in fits.items()}
        if case in CHIP_PORTS:
            out[case]["port_names"] = CHIP_PORTS[case]
            # where each line port's plane is on the pod (mm, board coordinates): cut the walked copper there.  The
            # pins' 0.25 mm necks start 0.01-0.14 mm inside some of these planes.
            Mc, _ = FE.model(case)
            x0, y0, x1, y1 = Mc.rect
            out[case]["line_planes_mm"] = {
                str(k + 1): [round(v, 3) for v in {"x0": (x0 + q["length"], q["c"][1]), "x1": (x1 - q["length"], q["c"][1]),
                                                   "y0": (q["c"][0], y0 + q["length"]),
                                                   "y1": (q["c"][0], y1 - q["length"])}[q["edge"]]]
                for k, n in enumerate(ports) for q in [Mc.ports[n]] if q["kind"] == "line"}
            chip_figure(f, S, ports, "em_lib_fp_%s.png" % case, "%s footprint as laid (openEMS, 50 ohm)\n%s" % (
                case, ", ".join("%d %s" % (k + 1, n) for k, n in enumerate(CHIP_PORTS[case]))))
        if case == "pe42540":
            out[case]["offthrow_leak"] = offthrow_leak(name, ports)
        if case in ("taps", "taps_fixed"):
            out[case].update(taps_eval(f, S, "em_lib_%s.png" % case,
                                       "ATTIN_A pick-offs %s (R140 1 k to the POST A MMCX, R207 220 ohm to the detector)"
                                       % ("as laid on a 0.4 mm branch" if case == "taps" else "re-placed, pads on the line")))
    if LANDS:
        fig, ax = P.axes(1, h=3.8)
        shorts = [(key, v) for key, v in sorted(LANDS.items()) if key[1].startswith("short")]
        for k, ((size, part), (f, S2)) in enumerate(shorts):
            m = f >= F_LO
            P.line(ax[0], f[m] / 1e9, db(S2[m, 0, 0]), k, "%s land, part shorted%s" % (
                size, ", In1 relieved under the pads" if part.endswith("_rel") else ""))
        P.spec(ax[0], 0, 6, -20, "-20 dB to 6 GHz")
        ax[0].set_xlim(0, 12)
        ax[0].set_ylim(-60, 0)
        ax[0].set_ylabel("S11 at the pads' outer edges, dB", color=P.INK)
        P.finish(fig, ax, "em_lib_lands.png", "0402 / 0603 series lands on the 0.29/0.25 CPWG (openEMS, 50 ohm)")
        out["pad_c_pF"] = {"%s%s" % (sz, " relieved" if pt.endswith("_rel") else ""): out_r["fit"]["C1_pF"]
                           for sz, rr in out.items() if sz in ("0402", "0603") for pt, out_r in rr.items()
                           if pt.startswith("open")}
    compact_store("footprints", out)
    return out


LANDS = {}
# PE42540's undriven line ports (footprints_em.model): the other rows' lines, their outgoing waves b only.  Their pins'
# lumped ports (8-10) are left out (S1c): em3d extrudes rows AA and AB straight out through the PML side by side, a
# semi-infinite coupled pair the board does not have (AB turns away 0.4 mm past the window), whose saturated near-end
# crosstalk brings a flat -58.2 dB of row AA's wave back in on row AB; row AB's pin absorbs it, so its reading holds
# that artefact.  S = B A^-1 over driven ports is immune (the coupling lies beyond the planes and its wave is part of the
# measured a), as is each line's outgoing b; an undriven pin's reading is not.  README section 2.
OFFTHROW = {3: "line ROW_AB_IN", 4: "line ROW_AD_IN", 5: "line ROW_AC_IN"}


def offthrow_leak(name, ports):
    """PE42540 (S1c): the EM coupling from the driven ports (the bank's line and RFC; row AA's line and pin) into the
    off rows' lines and pins, which the 4-port file leaves out.  From the four runs, b_m = S_m,driven a_driven (each
    undriven port loaded as in the run: the lines in their own Z, the pins 50 ohm).  Worst in the transmit band and at
    3.7-12 GHz (S2-1's band); the switch's own isolation is the vendor model's."""
    f, runs, A, B, _ = em3d.waves(name, ports)
    N = len(ports)
    Am = np.zeros((len(f), N, N), complex)
    for j, k in enumerate(ports):
        for i, m in enumerate(ports):
            Am[:, i, j] = A[k][m]
    Ai = np.linalg.inv(Am)
    out = {}
    for m, lab in OFFTHROW.items():
        if any(m not in B[k] for k in ports):
            continue
        bm = np.stack([B[k][m] for k in ports], axis=1)            # (nf, runs)
        Sm = np.einsum("fj,fji->fi", bm, Ai)                        # (nf, driven ports)
        out[lab] = {"from %s" % CHIP_PORTS["pe42540"][i]: dict(tx_band=band_worst(f, Sm[:, i], F_LO, 1.875e9),
                                                               s3g7_12=band_worst(f, Sm[:, i], 3.7e9, 12e9))
                    for i in range(N)}
    return out


# the chips' Touchstone ports in order (footprints_em.model): "line" = a line port, the rest lumped pin-to-In1
CHIP_PORTS = {"lfcv": ["C2407.2", "FL2402.1", "FL2401.1 (IN)", "FL2401.2 (OUT)"],
              "lfcg": ["line Net-(FL2101-IN)", "line ROW_AA_OUT", "FL2101.1 (IN)", "FL2101.2 (OUT)"],
              "pe43711": ["line ATTIN_A", "line Net-(U204-RF2)", "U204.5 (RF1)", "U204.14 (RF2)"],
              "pe42540": ["line BANK_A_IN", "line ROW_AA_IN", "U206.13 (RFC)", "U206.18 (RF1, row AA)"]}


def terminate(S, keep, gam):
    """The keep-ports' S (nf, k, k) with every other port terminated in gam[port] (a reflection, scalar or per f)."""
    N = S.shape[1]
    t = [i for i in range(N) if i not in keep]
    Spp = S[:, keep][:, :, keep]
    Spt = S[:, keep][:, :, t]
    Stp = S[:, t][:, :, keep]
    Stt = S[:, t][:, :, t]
    nf = S.shape[0]
    G = np.zeros((nf, len(t), len(t)), complex)
    for j, i in enumerate(t):
        G[:, j, j] = gam[i]
    inv = np.linalg.inv(np.eye(len(t))[None] - Stt @ G)
    return Spp + Spt @ G @ inv @ Stp


def taps_eval(f, S, fig="em_lib_taps.png", title="ATTIN_A pick-offs"):
    """ATTIN_A's two pick-offs (ports 1-2 the main line; 3 R140's far pad, the POST A MMCX; 4 R207's far pad, the
    detector's 49.9 ohm || ADL5904 behind C212): the main line's insertion and return loss to 6 GHz, the MMCX jack
    terminated (50 ohm, bench) or open (flight: open, or the jack's about 0.4 pF), the detector port at 50 ohm as built
    or open (the MMCX pick-off's own share).  Spec (SIMULATION_PLAN.md section 5): IL <= 0.3 dB, RL >= 25 dB to 6 GHz."""
    w = 2 * np.pi * f
    zc = 1 / (1j * w * 0.4e-12)
    g04 = (zc - 50) / (zc + 50)
    cases = {"jack 50 ohm, detector 50 ohm (bench, as built)": {2: 0.0, 3: 0.0},
             "jack open, detector 50 ohm (flight, as built)": {2: 1.0, 3: 0.0},
             "jack 0.4 pF, detector 50 ohm": {2: g04, 3: 0.0},
             "jack 50 ohm, detector open (the MMCX pick-off alone)": {2: 0.0, 3: 1.0},
             "jack open, detector open (the MMCX pick-off alone)": {2: 1.0, 3: 1.0}}
    res = {}
    figure, ax = P.axes(2, h=3.0)
    m = (f >= 0.01e9) & (f <= 6e9)
    for k, (lab, gam) in enumerate(cases.items()):
        S2 = terminate(S, [0, 1], gam)
        il = -db(S2[:, 1, 0])
        rl = -np.maximum(db(S2[:, 0, 0]), db(S2[:, 1, 1]))
        mb = (f >= 0.01e9) & (f <= 1.875e9)
        res[lab] = dict(il_max_band=round(float(il[mb].max()), 3), rl_min_band=round(float(rl[mb].min()), 2),
                        il_max_0_6=round(float(il[m].max()), 3), il_10M=round(float(np.interp(0.01e9, f, il)), 3),
                        il_6=round(float(np.interp(6e9, f, il)), 3), rl_min_0_6=round(float(rl[m].min()), 2),
                        rl_6=round(float(np.interp(6e9, f, rl)), 2))
        P.line(ax[0], f / 1e9, il, k, lab)
        P.line(ax[1], f / 1e9, -rl, k, lab)
    P.spec(ax[0], 0, 6, 0.3, "0.3 dB")
    P.spec(ax[1], 0, 6, -25, "-25 dB")
    ax[0].set_ylabel("main line IL, dB", color=P.INK)
    ax[1].set_ylabel("main line S11/S22, dB", color=P.INK)
    ax[0].set_xlim(0, 12)
    P.finish(figure, ax, fig, title)
    return dict(taps=res)


MM = np.array([[1, -1, 0, 0], [0, 0, 1, -1], [1, 1, 0, 0], [0, 0, 1, 1]]) / np.sqrt(2)
DIFF_TITLE = {"bga": "ECP5 DCU ball escape (SYNTHETIC: gen/bga.py's numbers, no package model)",
              "qth": "pod SYZYGY QTH lane breakout (SYNTHETIC: pod's pads and vias, no connector model)",
              "qth_ap425": "QTH lane breakout, via clearances 0.425 mm on In1-In4 (SYNTHETIC, no connector model)",
              "qth_ap600": "QTH lane breakout, via clearances 0.6 mm on In1-In4 (SYNTHETIC, no connector model)",
              "qth_ip": "QTH breakout as built, RE-PORTED (in-plane B.Cu ports; SYNTHETIC, no connector model)",
              "qth_ip_rel": "QTH breakout, In4 relieved under the pads, RE-PORTED (SYNTHETIC, no connector model)"}


def diffs():
    """The differential transitions (diff_models.py; S1c): ports 1-2 the pair's P/N at the package or connector side
    (lumped, 50 ohm each), 3-4 its legs at the window's edge (planes 1.0 mm in, not de-embedded).  Mixed-mode S at
    100 ohm differential / 25 ohm common: Sdd, Scd (P first in each pair).  SYNTHETIC approximations (README 2.5): they
    describe the board's escape, not the package or the connector.  Judged against the via spec (<= -20 dB to 6 GHz,
    <= -15 dB to 12 GHz) as the nearest approved one."""
    out = {}
    for case in DIFF_TITLE:
        name = "diff_" + case
        done = [k for k in (1, 2, 3, 4) if os.path.exists(os.path.join(em3d.OUT, "%s_p%d.npz" % (name, k)))]
        if len(done) < 4:
            out[case] = "runs %s of [1, 2, 3, 4] done" % done
            continue
        f, S = em3d.smatrix(name, [1, 2, 3, 4])
        S = em3d.low_band(f, S)
        p = save(name, f, S, "em_lib %s differential transition, SYNTHETIC (diff_models.py): ports 1/2 P/N lumped at "
                             "the package/connector side, 3/4 P/N legs, 50 ohm single-ended" % case)
        Smm = MM[None] @ S @ MM.T[None]
        dd, cd, cc = Smm[:, :2, :2], Smm[:, 2:, :2], Smm[:, 2:, 2:]
        at = lambda x, g: round(float(np.interp(g * 1e9, f, db(x))), 2)
        gs = (1.25, 1.875, 2.5, 3.75, 5, 5.625, 6, 12)
        out[case] = dict(synthetic=True, touchstone=os.path.relpath(p, HERE), checks=checks(f, S),
                         sdd11_worst_0_6=band_worst(f, dd[:, 0, 0], F_LO, 6e9),
                         sdd11_worst_6_12=band_worst(f, dd[:, 0, 0], 6e9, 12e9),
                         sdd22_worst_0_6=band_worst(f, dd[:, 1, 1], F_LO, 6e9),
                         sdd22_worst_6_12=band_worst(f, dd[:, 1, 1], 6e9, 12e9),
                         sdd11_at={"%g" % g: at(dd[:, 0, 0], g) for g in gs},
                         sdd22_at={"%g" % g: at(dd[:, 1, 1], g) for g in gs},
                         sdd21_at={"%g" % g: round(float(np.interp(g * 1e9, f, db(dd[:, 1, 0]))), 3) for g in gs},
                         scd21_worst_0_6=band_worst(f, cd[:, 1, 0], F_LO, 6e9),
                         scd11_worst_0_6=band_worst(f, cd[:, 0, 0], F_LO, 6e9),
                         scd21_worst_6_12=band_worst(f, cd[:, 1, 0], 6e9, 12e9),
                         scc11_worst_0_6=band_worst(f, cc[:, 0, 0], F_LO, 6e9))
        fig, ax = P.axes(2, h=3.2)
        m = f >= F_LO
        for k, (x, lab) in enumerate(((dd[:, 0, 0], "Sdd11 (package/connector side)"), (dd[:, 1, 1], "Sdd22 (board side)"))):
            P.line(ax[0], f[m] / 1e9, db(x[m]), k, lab)
        P.spec(ax[0], 0, 6, -20, "-20 dB")
        P.spec(ax[0], 6, 12, -15, "-15 dB")
        for k, (x, lab) in enumerate(((dd[:, 1, 0], "Sdd21"), (cd[:, 1, 0], "Scd21 (mode conversion)"),
                                      (cd[:, 0, 0], "Scd11"))):
            P.line(ax[1], f[m] / 1e9, db(x[m]), k, lab)
        ax[0].set_ylim(-60, 0)
        ax[1].set_ylim(-70, 2)
        ax[0].set_xlim(0, 12)
        ax[0].set_ylabel("differential reflection, dB", color=P.INK)
        ax[1].set_ylabel("transfer, dB", color=P.INK)
        P.finish(fig, ax, "em_lib_diff_%s.png" % case, DIFF_TITLE[case])
        if case.startswith("qth"):
            QTH_CURVES[case] = (f, dd[:, 0, 0], cd[:, 1, 0])
    import diff_models as DM
    if all(c in QTH_CURVES for c in ("qth", "qth_ip", "qth_ip_rel")):
        out["qth_relief_ab"] = relief_ab()
    clear = {k: v for k, v in QTH_CURVES.items() if k in DM.QTH_AP}
    if len(clear) > 1:
        fig, ax = P.axes(2, h=3.2)
        for k, (case, (f, s, c)) in enumerate(sorted(clear.items(), key=lambda q: DM.QTH_AP[q[0]])):
            m = f >= F_LO
            lab = "lane vias' In1-In4 clearance %.3g mm%s" % (DM.QTH_AP[case], " (as modelled)" if case == "qth" else "")
            P.line(ax[0], f[m] / 1e9, db(s[m]), k, lab)
            P.line(ax[1], f[m] / 1e9, db(c[m]), k, lab)
        P.spec(ax[0], 0, 6, -20, "-20 dB")
        P.spec(ax[0], 6, 12, -15, "-15 dB")
        ax[0].set_ylim(-50, 0)
        ax[1].set_ylim(-70, 0)
        ax[0].set_xlim(0, 12)
        ax[0].set_ylabel("Sdd11 (connector side), dB", color=P.INK)
        ax[1].set_ylabel("Scd21, dB", color=P.INK)
        P.finish(fig, ax, "em_lib_diff_qth_clearance.png",
                 "QTH lane breakout against the vias' plane clearance (SYNTHETIC, no connector model)")
    compact_store("diffs", out)
    return out


QTH_CURVES = {}


def relief_ab():
    """In4 relief under the QTH pads (S1c, coordinator 12:40): qth_ip and qth_ip_rel are the same model RE-PORTED
    (in-plane B.Cu ports, pad end to the fill), as built and relieved.  Their difference in |Sdd11| (dB, per frequency)
    is the relief's effect; added to qth's (the vertical-port model the clearance cases used, -18.5 dB worst to 6 GHz)
    it gives the relieved estimate.  Adding dB differences treats the relief as acting alone; the two re-ported
    absolutes are kept beside it."""
    f, s0, c0 = QTH_CURVES["qth"]
    fa, sa, ca = QTH_CURVES["qth_ip"]
    fb, sb, cb = QTH_CURVES["qth_ip_rel"]
    delta = db(sb) - db(sa)                                      # the relief's change, re-ported model
    est = db(s0) + np.interp(f, fa, delta)
    gs = (1.875, 3.75, 5.625, 6, 12)
    bw = lambda x, lo, hi: round(float(x[(f >= lo) & (f <= hi)].max()), 2)
    res = dict(synthetic=True, re_ported=True,
               delta_db_at={"%g" % g: round(float(np.interp(g * 1e9, fa, delta)), 2) for g in gs},
               baseline_qth_at={"%g" % g: round(float(np.interp(g * 1e9, f, db(s0))), 2) for g in gs},
               relieved_estimate_at={"%g" % g: round(float(np.interp(g * 1e9, f, est)), 2) for g in gs},
               relieved_estimate_worst_0_6=bw(est, F_LO, 6e9), relieved_estimate_worst_6_12=bw(est, 6e9, 12e9),
               re_ported_as_built={"worst_0_6": band_worst(fa, sa, F_LO, 6e9), "worst_6_12": band_worst(fa, sa, 6e9, 12e9),
                                   "scd21_worst_0_6": band_worst(fa, ca, F_LO, 6e9),
                                   "scd21_worst_6_12": band_worst(fa, ca, 6e9, 12e9)},
               re_ported_relieved={"worst_0_6": band_worst(fb, sb, F_LO, 6e9), "worst_6_12": band_worst(fb, sb, 6e9, 12e9),
                                   "scd21_worst_0_6": band_worst(fb, cb, F_LO, 6e9),
                                   "scd21_worst_6_12": band_worst(fb, cb, 6e9, 12e9)})
    fig, ax = P.axes(2, h=3.2)
    m = f >= F_LO
    P.line(ax[0], f[m] / 1e9, db(s0[m]), 0, "as modelled (vertical ports): the baseline")
    P.line(ax[0], f[m] / 1e9, est[m], 1, "baseline + the relief's change: the estimate")
    P.spec(ax[0], 0, 6, -20, "-20 dB")
    P.spec(ax[0], 6, 12, -15, "-15 dB")
    ma = fa >= F_LO
    P.line(ax[1], fa[ma] / 1e9, db(sa[ma]), 0, "re-ported, as built")
    P.line(ax[1], fb[fb >= F_LO] / 1e9, db(sb[fb >= F_LO]), 1, "re-ported, In4 relieved 0.2 mm round each pad")
    for a in ax:
        a.set_ylim(-50, 0)
    ax[0].set_xlim(0, 12)
    ax[0].set_ylabel("Sdd11, dB", color=P.INK)
    ax[1].set_ylabel("Sdd11 (re-ported), dB", color=P.INK)
    P.finish(fig, ax, "em_lib_diff_qth_relief.png", "QTH breakout: In4 relief under the pads (SYNTHETIC, no connector)")
    return res


LABEL = {"pod_built_c":"pod as built: voids 2.2 mm (F 1.9), In3/In4 absent", "pod_gnss_c": "GNSS as built: no voids",
         "key35_c": "pod, keyhole 3.5 mm on In1/In2", "key50_c": "pod, keyhole 5.0 mm on In1/In2",
         "void30_c": "pod, voids 3.0 mm", "ecp5_built_c": "ECP5 as built: voids 2.2 mm on In1-In4 and B",
         "pinclip_c": "pod, centre pin clipped to 0.3 mm", "ecp5_void30_c": "ECP5, voids 3.0 mm on In1-In4 and B",
         "gnss_pod_void_f": "pod GNSS, LAUNCH_SMAS voids (fine mesh)",
         "gnss_ecp5_void_f": "ECP5 GNSS, LAUNCH_SMAS voids (fine mesh)",
         "ecp5_key35_c": "ECP5, keyhole 3.5 mm on In1/In2", "ecp5_key50_c": "ECP5, keyhole 5.0 mm on In1/In2",
         "ecp5_pinclip_c": "ECP5, centre pin clipped to 0.3 mm", "pod_built_f": "pod as built (fine mesh)"}
# the approved specs (SIMULATION_PLAN.md section 5, S1's as revised): -20 dB over each jack's band
# The transmit bands start at 10 MHz; the DC-free pulse carries 30 dB less below 0.2 GHz than at its peak, and there
# the FDTD's S11 is noise, so the band's worst is taken from F_LO up.  Below F_LO the launch is a lumped C-L-C much
# smaller than a wavelength: its reflection only falls toward DC (the compact model's), so the band's worst is at its top.
F_LO = 0.25e9
# The transmit band is the rows' pass band on both boards (coordinator, 04:00); 2.5 GHz is kept for the record.
BANDS = {"tx": (F_LO, 1.875e9), "tx_to_2g5": (F_LO, 2.5e9), "gnss": (1.16e9, 1.61e9)}
Z_BUILT = 52.9                       # the 0.29/0.25 CPWG as built (section 1.2); the 3D model's own line is about 50


def launch():
    """Every launch_sma run: the Touchstone file, the compact model, and the worst S11 in each approved band: s50, the
    launch alone (50 ohm on both sides, launch_sma.two_port); z52_9, port 2 in the board's line as built (52.9 ohm);
    line, port 2 in the model's own line (what the run simulated).
    Figures: em_lib_sma_launch.png (the transmit jacks), em_lib_sma_gnss.png (J701/J801)."""
    import launch_sma as LS
    names = sorted(x[:-4] for x in os.listdir(LS.OUT) if x.endswith(".npz"))
    out, curves = {}, {}
    for n in names:
        r = LS.analyse(n)
        d = LS.load(n)
        f, s11, s21, s22, zl = LS.two_port(d)
        m11 = LS.terminated(s11, s21, s22, np.real(zl))
        mb = LS.terminated(s11, s21, s22, Z_BUILT * np.ones(len(f)))
        curves[n] = (f, s11, mb)
        o = {q: r[q] for q in ("worst_s11_line_0_6", "worst_s11_line_6_12", "s11_line", "s11_50", "fit",
                                "z_line_6g", "passivity_6g", "cells")}
        o["bands"] = {k: dict(s50=band_worst(f, s11, lo, hi), z52_9=band_worst(f, mb, lo, hi),
                              line=band_worst(f, m11, lo, hi)) for k, (lo, hi) in BANDS.items()}
        o["params"] = {k: r["params"].get(k) for k in ("r_void", "r_f", "key_len", "key_hw", "pin_below", "solder_h",
                                                         "fence", "res_fine", "grade")}
        out[n] = o
    # transmit jacks: the pod's variants, the ECP5's, both in band; then the whole span
    fig, ax = P.axes(3, h=3.3, sharex=False)
    pod = [n for n in ("pod_built_c", "pod_built_f", "key35_c", "key50_c", "void30_c", "pinclip_c") if n in curves]
    ecp = [n for n in ("ecp5_built_c", "ecp5_key35_c", "ecp5_key50_c", "ecp5_void30_c", "ecp5_pinclip_c") if n in curves]
    for a, group, (lo, hi), lab in ((ax[0], pod, BANDS["tx"], "pod band, 10 MHz-1.875 GHz"),
                                    (ax[1], ecp, BANDS["tx"], "ECP5 band, 10 MHz-1.875 GHz")):
        for k, n in enumerate(group):
            f, m11, mb = curves[n]
            m = (f <= 3.5e9) & (f >= F_LO)
            P.line(a, f[m] / 1e9, db(m11[m]), k, LABEL.get(n, n))
        P.spec(a, 0.01, hi / 1e9, -20, "-20 dB, " + lab)
        a.set_xlim(0, 3.5)
        a.set_ylim(-50, -10)
        a.set_ylabel("S11, dB", color=P.INK)
    for k, n in enumerate([q for q in ("pod_built_c", "ecp5_built_c") if q in curves]):
        f, m11, mb = curves[n]
        m = f >= F_LO
        P.line(ax[2], f[m] / 1e9, db(m11[m]), k, LABEL.get(n, n))
    ax[2].set_xlim(0, 12)
    ax[2].set_ylim(-45, 0)
    ax[2].set_ylabel("S11, dB (whole span)", color=P.INK)
    P.finish(fig, ax, "em_lib_sma_launch.png", "BWSMA-KWE-Z001 transmit launch (OUT A/B): S11, 50 ohm both sides (openEMS)")
    g = [n for n in ("pod_gnss_c", "pod_built_c", "gnss_pod_void_f", "gnss_ecp5_void_f") if n in curves]
    if g:
        fig, ax = P.axes(1, h=3.8)
        for k, n in enumerate(g):
            f, m11, mb = curves[n]
            m = (f <= 3.0e9) & (f >= F_LO)
            lab = LABEL.get(n, n) if n != "pod_built_c" else "OUT A's launch (sweep mesh), for reference"
            P.line(ax[0], f[m] / 1e9, db(m11[m]), k, lab)
        P.spec(ax[0], BANDS["gnss"][0] / 1e9, BANDS["gnss"][1] / 1e9, -20, "-20 dB, L5-L1")
        ax[0].set_xlim(0, 3.0)
        ax[0].set_ylim(-50, 0)
        ax[0].set_ylabel("S11, 50 ohm both sides, dB", color=P.INK)
        P.finish(fig, ax, "em_lib_sma_gnss.png", "GNSS SMA launch (J701/J801): as built and with LAUNCH_SMAS voids")
    compact_store("launch_sma", out)
    return out


# ---- JLC08161H-7628 (P31, the ECP5 board; simulation agent S4, 2026-11-27) ----------------------------------------
E8 = "JLC08161H-7628"
COMPACT8 = os.path.join(HERE, "data", "compact_%s.json" % E8)
TS8 = os.path.join(TS, E8)
IMG8 = os.path.join(os.path.dirname(os.path.dirname(HERE)), "docs", "images", "ecp5", "sim")
E8_VIAS = ("e8_f2in2", "e8_f2in2_ap", "e8_f2in2_ap8", "e8_f2in2_g6", "e8_f2in2_g8", "e8_f2in2_g8i4g",
           "e8_f2in5", "e8_f2in5_ap", "e8_f2in5_ap8", "e8_f2in5_g6", "e8_f2in5_g8", "e8_f2b", "e8_f2b_ap",
           "e8_in2in5", "e8_in2in5_ap", "e8_in2in5_g6", "e8_in2in5_g8", "e8_b2in5", "e8_b2in5_g8", "e8_b2in2",
           "e8_b2in2_g8", "e8_f2in2_a60", "e8_f2in2_a70", "e8_f2in2_a80", "e8_f2in5_a60", "e8_f2in5_a70",
           "e8_in2in5_a60", "e8_in2in5_a70", "e8_b2in5_a60", "e8_b2in2_a60", "e8_b2in2_a80", "e8_f2in5_r8",
           "e8_b2in2_r8", "e8_b2in5_r8", "e8_f2in2_a80i4g", "e8_in2in5_r8")
E8_LABEL = {"": "as built (planes 0.2 mm off: 0.325 / 0.425)", "ap": "antipads 0.6 (In4 0.7)",
            "ap8": "antipads 0.8 (In4 0.9)", "g6": "gen's floor: stub 0.6 (In6 0.7)",
            "g8": "gen's target: stub 0.8 (In6 0.9)", "r8": "rule8 (gen/antipads, 16:25)"}


def compact8_store(key, val):
    d = json.load(open(COMPACT8)) if os.path.exists(COMPACT8) else {}
    d[key] = val
    json.dump(d, open(COMPACT8, "w"), indent=1, sort_keys=True)


def vias8():
    """The eight-layer via transitions (via_models e8_*): Touchstone files in data/touchstone/JLC08161H-7628/, compact
    models and band figures in data/compact_JLC08161H-7628.json, docs/images/ecp5/sim/em_lib_vias_8L.png.  Judged as
    the six-layer vias (S1: -20 dB to 6 GHz, -15 dB at 6-12 GHz; the coordinator's -21 dB at 3.75 / 5 GHz)."""
    import via_models as V
    em3d.set_stack(E8)
    os.makedirs(TS8, exist_ok=True)
    out = {}
    fig, ax = P.axes(2, h=3.3)
    k = 0
    for case in E8_VIAS:
        name = "via_" + case
        if not have(name, [1, 2]):
            continue
        f, S = em3d.smatrix(name, [1, 2], deembed={1: V.L_IN - 1.2 - 0.6, 2: V.L_OUT - 1.2 - 0.6})
        S = em3d.low_band(f, S)
        p = em3d.write_touchstone(os.path.join(TS8, name), f, S, "em_lib via transition %s on %s (via_models.py): "
                                  "ports at +-0.6 mm from the via, 50 ohm" % (case, E8))
        fit = pi_fit(f, S)
        worst = np.maximum(db(S[:, 0, 0]), db(S[:, 1, 1]))
        out[case] = dict(s11_worst_0_6=band_worst(f, S[:, 0, 0], F_LO, 6e9), s22_worst_0_6=band_worst(f, S[:, 1, 1], F_LO, 6e9),
                         worst_0_6=round(float(worst[(f >= F_LO) & (f <= 6e9)].max()), 2),
                         worst_6_12=round(float(worst[(f > 6e9) & (f <= 12e9)].max()), 2),
                         worst_at={("%g" % g): round(float(np.interp(g * 1e9, f, worst)), 2) for g in (1.875, 3.75, 5, 6, 12)},
                         s21_at={("%g" % g): round(float(np.interp(g * 1e9, f, db(S[:, 1, 0]))), 3) for g in (0.1, 1.875, 3.75, 5, 6, 12)},
                         antipads=V.e8_antipads(case), gnd_via_mm=V.E8_GND_VIA, lines=V.E8_LINE,
                         fit=fit, checks=checks(f, S), touchstone=os.path.relpath(p, HERE))
        o = out[case]
        o["pass"] = dict(to6=o["worst_0_6"] <= -20.0, to12=o["worst_6_12"] <= -15.0,
                         at3g75_5=max(o["worst_at"]["3.75"], o["worst_at"]["5"]) <= -21.0)
        a, b, ap = V.e8_parse(case)
        lab = E8_LABEL.get(ap) or ("every passed layer %.1f mm (In6 %.1f)" % (int(ap[1:]) / 100, int(ap[1:]) / 100 + 0.1)
                                   if ap[:1] == "a" and ap[1:].isdigit() else "stub layers %.1f mm (In6 %.1f)" % (int(ap[1:]) / 100,
                                                                                            int(ap[1:]) / 100 + 0.1))
        P.line(ax[0 if ap == "" else 1], f[f >= F_LO] / 1e9, worst[f >= F_LO], k, "%s-%s, %s%s" % (
            a[:-3], b[:-3], lab, ", In4 GND" if case.endswith("i4g") else ""))
        k += 1
    if out:
        for a in ax:
            P.spec(a, 0, 6, -20, "-20 dB to 6 GHz")
            P.spec(a, 6, 12, -15, "-15 dB")
            a.set_ylim(-50, 0)
            a.set_ylabel("worst of S11, S22, dB", color=P.INK)
        ax[0].set_xlim(0, 12)
        os.makedirs(IMG8, exist_ok=True)
        P.finish(fig, ax, os.path.join(IMG8, "em_lib_vias_8L.png"),
                 "Via transitions on JLC08161H-7628 (openEMS): as built (top), with antipads (bottom)")
        compact8_store("vias", out)
    return out


# the eight-layer launches' bands: S1's, and (coordinator, 2026-11-27) the direct MMCX ports' to 3.75 GHz (the 5 Gb/s
# TX2 test port's band; S11 <= -10 dB there)
BANDS8 = dict(BANDS, to_3g75=(F_LO, 3.75e9))
LABEL8 = {"e8_out_c": "OUT A/B: voids 2.2 mm on In1-In6 and B (F 1.9)", "e8_gnss_f": "GNSS: voids 2.2 mm (fine mesh)",
          "e8_gnss_novoid_c": "GNSS with no voids", "e8_gnss_v13_c": "GNSS: voids on In1-In3 and B only",
          "e8_mmcx_r_c": "MMCX as on the A/B board: pads on every layer, planes 0.10 mm off",
          "e8_mmcx_void_r_c": "MMCX, voids 1.6 mm on In1-In6 and B",
          "e8_mmcx_v16f12_c": "MMCX, voids 1.6 mm and the F pour 1.2 mm off",
          "e8_mmcx_n12_c": "MMCX, v16f12 + a 0.12 mm neck 1.0 mm long",
          "e8_mmcx_clip_c": "MMCX, v16f12 + the pin clipped 0.3 mm below the board",
          "e8_mmcx_n12clip_c": "MMCX, v16f12 + the neck + the pin clipped",
          "e8_mmcx_f15_c": "MMCX, voids 1.6 mm and the F pour 1.5 mm off",
          "e8_mmcx_w20_c": "MMCX, v16f12 with the TX2 legs' 0.20 mm line"}


def launch8():
    """The eight-layer launches (launch_sma presets e8_*, data/launch_sma/JLC08161H-7628/): as launch(), into
    data/compact_JLC08161H-7628.json and docs/images/ecp5/sim/em_lib_launch_8L.png."""
    import launch_sma as LS
    LS.set_stack(E8)
    names = sorted(x[:-4] for x in os.listdir(LS.OUT) if x.endswith(".npz")) if os.path.isdir(LS.OUT) else []
    out, curves = {}, {}
    for n in names:
        r = LS.analyse(n)
        d = LS.load(n)
        f, s11, s21, s22, zl = LS.two_port(d)
        m11 = LS.terminated(s11, s21, s22, np.real(zl))
        mb = LS.terminated(s11, s21, s22, Z_BUILT * np.ones(len(f)))
        curves[n] = (f, s11, mb)
        o = {q: r[q] for q in ("worst_s11_line_0_6", "worst_s11_line_6_12", "s11_line", "s11_50", "fit",
                                "z_line_6g", "passivity_6g", "cells")}
        o["bands"] = {k: dict(s50=band_worst(f, s11, lo, hi), z52_9=band_worst(f, mb, lo, hi),
                              line=band_worst(f, m11, lo, hi)) for k, (lo, hi) in BANDS8.items()}
        o["params"] = {k: r["params"].get(k) for k in ("part", "r_void", "r_f", "pin_below", "solder_h", "fence",
                                                         "res_fine", "grade")}
        out[n] = o
    if curves:
        fig, ax = P.axes(2, h=3.3, sharex=False)
        for k, n in enumerate(sorted(curves)):
            f, s11, mb = curves[n]
            m = (f <= 3.5e9) & (f >= F_LO)
            P.line(ax[0], f[m] / 1e9, db(s11[m]), k, LABEL8.get(n, n))
            m = f >= F_LO
            P.line(ax[1], f[m] / 1e9, db(s11[m]), k, LABEL8.get(n, n))
        P.spec(ax[0], 0.01, 1.875, -20, "-20 dB, transmit band")
        P.spec(ax[0], 1.16, 1.61, -20, "-20 dB, L5-L1")
        ax[0].set_xlim(0, 3.5)
        ax[0].set_ylim(-50, -5)
        ax[1].set_xlim(0, 12)
        ax[1].set_ylim(-45, 0)
        for a in ax:
            a.set_ylabel("S11, 50 ohm both sides, dB", color=P.INK)
        os.makedirs(IMG8, exist_ok=True)
        P.finish(fig, ax, os.path.join(IMG8, "em_lib_launch_8L.png"),
                 "SMA and MMCX launches on JLC08161H-7628 (openEMS): in band (top), the whole span (bottom)")
        compact8_store("launch_sma", out)
    return out


if __name__ == "__main__":
    what = sys.argv[1:] or ["vias", "footprints"]
    for w in what:
        print(w, json.dumps({"vias": vias, "footprints": footprints, "launch": launch, "diffs": diffs, "vias8": vias8,
                             "launch8": launch8}[w](), indent=1)[:3000])
