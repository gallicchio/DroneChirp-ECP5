#!/usr/bin/env python3
"""Compare the EM stub cluster (stubs_em.py's runs in out/) with filters.py's ideal stub model.

    ~/.local/micromamba/envs/em/bin/python sim/em_stubs/analyse.py [--mesh coarse] [--fix pitch2.0 ...]

Reference impedance: each run is renormalised to the line's own impedance (the thru run's port Z, 54-55 ohm in
the FDTD without solder mask), and every S21 is divided by the thru's, so what is left is the stubs alone, the
way filters.py's model sees them (stubs and line both 50 ohm, referenced to 50 ohm).

Curves:
  ideal          filters.stubs(): quarter waves of er_eff 3.3, Z0 50, at the layout's 1.19 mm pitch (STUB_GAP_MM
                 swapped for the pitch; filters.py's own 2.0 mm and a single node are tabulated too); lossless, and
                 with the FDTD's dielectric loss (tan d 0.02 x 5.5 GHz / f, filling factor) for notch depths
  ideal@EMline   the same circuit with the EM line's er_eff: how far the er_eff guess alone moves things
  EM uncoupled   each stub run alone at its own place (single1..4), its shunt admittance extracted, the four
                 cascaded with ideal 1.19 mm line sections: the real junctions, open ends and line, no coupling
  EM coupled     the four stubs as placed (placed): everything, coupling included
"""
import argparse
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "sim"))
sys.path.insert(0, HERE)
import filters as FL  # noqa: E402
import rfparts as rp  # noqa: E402

C0 = 299792458.0
OUT = os.path.join(HERE, "out")
PITCH = 1.19
TAND, F_KAPPA, ER = 0.02, 5.5e9, 4.4
L1 = 1575.42e6
F = np.arange(0.1e9, 9.5e9 + 1, 5e6)
VARIANT = ""                    # "_mask": the runs with solder mask (stubs_em.py --mask)


def load(case, mesh, loss):
    fn = os.path.join(OUT, "%s_%s_%s%s.npz" % (case.replace(":", "_").replace(",", "_").replace("+", "_"), mesh, "loss" if loss else "lossless", VARIANT))
    d = np.load(fn)
    return {k: d[k] for k in d.files if k != "info"} | {"info": json.loads(str(d["info"]))}


def sparams(d, zr):
    inc1 = 0.5 * (d["u1"] + d["i1"] * zr)
    inc2 = 0.5 * (d["u2"] + d["i2"] * zr)
    return (d["u1"] - inc1) / inc1, (d["u2"] - inc2) / inc1


class EM:
    """One mesh and loss setting: the thru, its line, and normalised stub responses."""

    def __init__(self, mesh, loss):
        self.mesh, self.loss = mesh, loss
        self.thru = load("thru", mesh, loss)
        self.f = self.thru["f"]
        self.zr = self.thru["z1"]                                   # the line's own impedance
        s11, s21 = sparams(self.thru, self.zr)
        self.t21 = s21
        L = (self.thru["info"]["plane2"] - self.thru["info"]["plane1"]) * 1e-3
        ph = -np.unwrap(np.angle(s21))
        self.eeff = (ph * C0 / (2 * np.pi * self.f * L)) ** 2      # from the thru's phase
        self.alpha = -np.log(np.abs(s21)) / L                       # Np/m

    def norm(self, case):
        d = load(case, self.mesh, self.loss)
        s11, s21 = sparams(d, self.zr)
        return s21 / self.t21, s11, d["info"]

    def shunt_y(self, case):
        """Normalised shunt admittance (y = Y Z_line) of a single stub, from S21 = 2 / (2 + y)."""
        t, _, info = self.norm(case)
        return 2.0 / t - 2.0, info

    def uncoupled(self, cases, offsets_mm):
        """Cascade of the single-stub admittances with EM line sections between them; S21 relative to the bare line."""
        gam = self.alpha + 1j * 2 * np.pi * self.f * np.sqrt(self.eeff) / C0
        m = None
        for k, (c, x) in enumerate(zip(cases, offsets_mm)):
            y, _ = self.shunt_y(c)
            sh = rp.shunt(y)
            if m is None:
                m = sh
            else:
                g = gam * (x - offsets_mm[k - 1]) * 1e-3
                m = rp.cascade(m, np.array([[np.cosh(g), np.sinh(g)], [np.sinh(g), np.cosh(g)]]), sh)
        span = (offsets_mm[-1] - offsets_mm[0]) * 1e-3
        s11, s21, _, _ = rp.s_params(m, 1.0)
        return s21 * np.exp(gam * span), s11


def ideal(f, pitch_mm=PITCH, er_eff=FL.ER_EFF, lossy=False, lengths_m=None, z0=FL.STUB_Z):
    """filters.py's stubs(): open stubs Y = tanh(gamma l) / Z0 with a line section of the pitch after each,
    referenced to the line; S21 relative to the bare line of the same length."""
    lengths_m = lengths_m or [FL.stub_len(fs) for fs in FL.STUB_F]
    q = (ER / er_eff) * (er_eff - 1) / (ER - 1)                        # dielectric filling factor
    tand = TAND * F_KAPPA / f * q if lossy else 0.0 * f               # the FDTD's fixed-conductivity loss
    gam = 1j * 2 * np.pi * f * np.sqrt(er_eff * (1 - 1j * tand)) / C0
    out = []
    for i, l in enumerate(lengths_m):
        out.append(rp.shunt(np.tanh(gam * l) / z0))
        if i < len(lengths_m) - 1 and pitch_mm > 0:
            g = gam * pitch_mm * 1e-3
            out.append(np.array([[np.cosh(g), z0 * np.sinh(g)], [np.sinh(g) / z0, np.cosh(g)]]))
    s11, s21, _, _ = rp.s_params(rp.cascade(*out), z0)
    span = pitch_mm * 1e-3 * (len(lengths_m) - 1)
    return s21 * np.exp(gam * span), s11


# ---------------------------------------------------------------------------------------------------------------
# The whole filter: filters.py's fitted lumped ladder (build/filter_design.json) with its stub section replaced by
# the EM cluster's 2-port.  ABCD straight from the two runs' total voltages and currents (port 1 driven, port 2
# driven), so no reference impedance enters; the line from each port plane to the outer stubs is de-embedded with
# the thru's own line.

def abcd_runs(case, mesh, loss):
    a = load(case, mesh, loss)
    b = _load_p2(case, mesh, loss)
    M1 = np.array([[a["u1"], b["u1"]], [a["i1"], b["i1"]]]).transpose(2, 0, 1)
    M2 = np.array([[a["u2"], b["u2"]], [-a["i2"], -b["i2"]]]).transpose(2, 0, 1)     # current out of port 2
    return a["f"], M1 @ np.linalg.inv(M2), a["info"]


def _load_p2(case, mesh, loss):
    fn = os.path.join(OUT, "%s_%s_%s%s_p2.npz" % (case.replace(":", "_").replace(",", "_").replace("+", "_"), mesh, "loss" if loss else "lossless", VARIANT))
    d = np.load(fn)
    return {k: d[k] for k in d.files if k != "info"}


def line_abcd(gam, z, l_m):
    g = gam * l_m
    return np.array([[np.cosh(g), z * np.sinh(g)], [np.sinh(g) / z, np.cosh(g)]]).transpose(2, 0, 1)


class Line:
    """The EM line, from the thru's measured ABCD: Z = sqrt(B/C), gamma from the S21 phase and loss."""

    def __init__(self, mesh, loss):
        f, T, info = abcd_runs("thru", mesh, loss)
        self.f = f
        self.z = np.sqrt(T[:, 0, 1] / T[:, 1, 0])
        em = EM(mesh, loss)
        self.gam = em.alpha + 1j * 2 * np.pi * f * np.sqrt(em.eeff) / C0
        self.em = em

    def deembed(self, M, d1_mm, d2_mm):
        L1i = np.linalg.inv(line_abcd(self.gam, self.z, d1_mm * 1e-3))
        L2i = np.linalg.inv(line_abcd(self.gam, self.z, d2_mm * 1e-3))
        return L1i @ M @ L2i


def cluster_abcd(case, mesh, loss, line):
    """The EM cluster from its first stub's centre line to its last's."""
    f, M, info = abcd_runs(case, mesh, loss)
    xs = [s["x"] for s in info["stubs"]]
    return line.deembed(M, min(xs) - info["plane1"], info["plane2"] - max(xs))


def uncoupled_abcd(mesh, loss, line, singles, off):
    out = None
    for k, (c, x) in enumerate(zip(singles, off)):
        y, _ = line.em.shunt_y(c)
        sh = np.array(rp.shunt(y / line.em.zr)).transpose(2, 0, 1)
        out = sh if out is None else out @ line_abcd(line.gam, line.z, (x - off[k - 1]) * 1e-3) @ sh
    return out


def whole_filter(f, stub_section=None, gap_mm=None, vals=None):
    """filters.build() of the fitted values on grid f; stub_section an (nf, 2, 2) ABCD replacing filters.stubs()
    (followed, as there, by STUB_GAP_MM of 50 ohm line), or None for filters.py's own stubs with gap_mm."""
    if vals is None:
        vals = np.array([e["value"] for e in json.load(open(os.path.join(ROOT, "build", "filter_design.json")))["fitted"]])
    keep_F, keep_stubs, keep_gap = FL.F, FL.stubs, FL.STUB_GAP_MM
    try:
        FL.F = f
        if stub_section is not None:
            FL.stubs = lambda ff, er_scale=1.0: [stub_section.transpose(1, 2, 0), rp.tline(ff, 50.0, keep_gap * 1e-3, FL.ER_EFF)]
        elif gap_mm is not None:
            FL.STUB_GAP_MM = gap_mm
        m = FL.build(vals)
    finally:
        FL.F, FL.stubs, FL.STUB_GAP_MM = keep_F, keep_stubs, keep_gap
    s11, s21, _, _ = rp.s_params(m)
    return s21, s11


def filter_masks(f, s21, s11):
    out = {}
    g = db(s21)
    for (lo, hi), kind, t in FL.masks():
        sel = (f >= max(lo, f[0])) & (f <= hi)
        out["%s %.0f-%.0f MHz" % (kind, lo / 1e6, hi / 1e6)] = float(g[sel].min() if kind == "pass" else g[sel].max())
    for lo, hi in ((5.7e9, 6.5e9), (4.3e9, 7.5e9)):        # not filters.py masks: the gap above 5.7, and the brief's band
        sel = (f >= lo) & (f <= hi)
        out["worst %.0f-%.0f MHz" % (lo / 1e6, hi / 1e6)] = float(g[sel].max())
    sel = (f >= 320e6) & (f <= 1480e6)
    out["pass-band return loss"] = float(-db(s11[sel]).max())
    out["L1 1575 MHz"] = float(np.interp(L1, f, g))
    return out


def db(x):
    return 20 * np.log10(np.maximum(np.abs(x), 1e-12))


def notches(f, s21, lo=3.0e9, hi=9.0e9, prom=3.0):
    from scipy.signal import find_peaks
    sel = (f >= lo) & (f <= hi)
    g = -db(s21[sel])
    pk, pr = find_peaks(g, prominence=prom)
    ff = f[sel]
    out = []
    for p in pk:                                    # parabolic refinement of each minimum
        if 0 < p < len(g) - 1:
            a, b, c = g[p - 1], g[p], g[p + 1]
            den = a - 2 * b + c
            dp = 0.5 * (a - c) / den if den != 0 else 0.0
            fp = ff[p] + dp * (ff[1] - ff[0])
        else:
            fp = ff[p]
        out.append((fp, -g[p]))
    return out


def worst(f, s21, lo, hi):
    """The least rejection in a band: max |S21| in dB (a negative number)."""
    sel = (f >= lo) & (f <= hi)
    return float(db(s21[sel]).max())


def window_loss(f, s_test, s_ref, lo=4.3e9, hi=7.5e9, w=0.2e9, step=0.05e9):
    """Rejection lost, window by window: each 200 MHz window's worst |S21| (the floor between notches, what the
    filter has to live with), test minus reference.  Returns (max loss in dB, window centre)."""
    best = (-1e9, None)
    for c in np.arange(lo + w / 2, hi - w / 2 + 1, step):
        d = worst(f, s_test, c - w / 2, c + w / 2) - worst(f, s_ref, c - w / 2, c + w / 2)
        if d > best[0]:
            best = (d, c)
    return best


def il_at(f, s21, fq):
    return float(-db(np.interp(fq, f, np.abs(s21))))


def match(ref, test, tol=0.15):
    """Pair each reference notch with the nearest test notch within 15 %."""
    out = []
    for fr, dr in ref:
        cand = [(abs(ft - fr), ft, dt) for ft, dt in test if abs(ft - fr) / fr < tol]
        if cand:
            _, ft, dt = min(cand)
            out.append((fr, dr, ft, dt, 100 * (ft - fr) / fr))
        else:
            out.append((fr, dr, None, None, None))
    return out


def label(fx):
    """A short name for a fix case."""
    base, *mods = fx.split("+")
    head, _, lens = base.partition(":")
    out = {"placed": "1.19 mm pitch", "retune": "1.19 mm pitch"}.get(head, head.replace("pitch", "") + " mm pitch")
    if lens:
        out += ", retuned"
    if "fv" in mods:
        out += ", finger vias"
    if "nof" in mods:
        out += ", no fingers"
    return out


def pitch_of(fx):
    """(pitch in mm, lengths overridden?) of a fix case."""
    head, _, lens = fx.split("+")[0].partition(":")
    p = float(head[5:]) if head.startswith("pitch") else PITCH
    return p, bool(lens)


def summary(label, f, s21):
    return dict(label=label,
                notches=[(round(a / 1e9, 3), round(b, 1)) for a, b in notches(f, s21)],
                rej_2p5_3p7=worst(f, s21, 2.5e9, 3.7e9), rej_4p3_5p7=worst(f, s21, 4.3e9, 5.7e9),
                rej_5p7_7p5=worst(f, s21, 5.7e9, 7.5e9), rej_4p3_7p5=worst(f, s21, 4.3e9, 7.5e9),
                il={"%.3f" % (q / 1e9): il_at(f, s21, q) for q in (0.3e9, 1.0e9, 1.5e9, L1)})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mesh", default="coarse")
    ap.add_argument("--mask", action="store_true", help="use the solder-mask runs")
    ap.add_argument("--fix", nargs="*", default=[], help="extra coupled cases to tabulate, e.g. pitch2.0 alt")
    ap.add_argument("--plot", default=os.path.join(HERE, "s21_coupled_vs_ideal.png"))
    ap.add_argument("--json", default=os.path.join(OUT, "summary_%s.json"))
    ap.add_argument("--modes", default="lossless,loss", help="which runs to use: lossless,loss")
    ap.add_argument("--plot-fix", nargs="*", default=None, help="the fixes to draw (default: all of --fix)")
    a = ap.parse_args()
    global VARIANT
    VARIANT = "_mask" if a.mask else ""

    off = [0.0, PITCH, 2 * PITCH, 3 * PITCH]
    singles = ["single1", "single2", "single3", "single4"]
    res = {}
    curves = {}
    for loss in [m == "loss" for m in a.modes.split(",")]:
        em = EM(a.mesh, loss)
        f = em.f
        k = "loss" if loss else "lossless"
        cpl, _, _ = em.norm("placed")
        unc, _ = em.uncoupled(singles, off)
        idl, _ = ideal(f, lossy=loss)
        idl_em, _ = ideal(f, lossy=loss, er_eff=float(np.interp(5.5e9, f, em.eeff)))
        idl_node, _ = ideal(f, pitch_mm=0.0, lossy=loss)
        idl_design, _ = ideal(f, pitch_mm=FL.STUB_GAP_MM, lossy=loss)
        curves[k] = dict(f=f, coupled=cpl, uncoupled=unc, ideal=idl, ideal_em=idl_em, ideal_node=idl_node)
        res[k] = dict(
            line=dict(z_line=float(np.interp(5.5e9, f, em.zr.real)), eeff=float(np.interp(5.5e9, f, em.eeff))),
            coupled=summary("EM coupled, as placed", f, cpl),
            uncoupled=summary("EM uncoupled (singles cascaded)", f, unc),
            ideal=summary("ideal, er_eff 3.3, 1.19 mm pitch", f, idl),
            ideal_em=summary("ideal, EM line er_eff, 1.19 mm pitch", f, idl_em),
            ideal_node=summary("ideal, er_eff 3.3, one node", f, idl_node),
            ideal_design=summary("ideal, er_eff 3.3, filters.py's 2.0 mm", f, idl_design),
            window_loss_vs_uncoupled=window_loss(f, cpl, unc),
            window_loss_vs_ideal=window_loss(f, cpl, idl),
        )
        # single-stub resonances (EM) against filters.py's targets
        sg = []
        for c, fs in zip(singles, FL.STUB_F):
            t, _, _ = em.norm(c)
            n = notches(f, t, lo=0.8 * fs, hi=1.25 * fs)
            sg.append(dict(target=fs / 1e9, em=[(round(a_ / 1e9, 3), round(b_, 1)) for a_, b_ in n]))
        res[k]["singles"] = sg
        targets = [(fs, 0.0) for fs in FL.STUB_F]
        res[k]["coupled"]["vs_target"] = match(targets, notches(f, cpl))
        res[k]["coupled"]["vs_uncoupled"] = match(notches(f, unc), notches(f, cpl))
        for fx in a.fix:
            try:
                t, _, info = em.norm(fx)
            except FileNotFoundError:
                continue
            curves[k][fx] = t
            r_ = res[k][fx] = summary("EM coupled, " + label(fx), f, t)
            r_["stubs"] = info["stubs"]
            r_["vs_target"] = match(targets, notches(f, t))
            p, retuned = pitch_of(fx)
            if not retuned:                            # the same stubs alone, cascaded at this pitch
                u, _ = em.uncoupled(singles, [i * p for i in range(4)])
                r_["uncoupled_same_pitch"] = summary("EM uncoupled at %.2f mm" % p, f, u)
                r_["window_loss_vs_uncoupled"] = window_loss(f, t, u)
                r_["vs_uncoupled"] = match(notches(f, u), notches(f, t))
        # the whole filter: the fitted lumped ladder followed by each stub section
        try:
            line = Line(a.mesh, loss)
        except FileNotFoundError:
            continue
        sel = f <= 8.0e9
        ff = f[sel]
        wf = {"filters.py as designed (ideal stubs, 2.0 mm)": whole_filter(ff, gap_mm=FL.STUB_GAP_MM),
              "ideal stubs at the 1.19 mm pitch": whole_filter(ff, gap_mm=PITCH),
              "EM stubs, uncoupled": whole_filter(ff, uncoupled_abcd(a.mesh, loss, line, singles, off)[sel])}
        for name, fx in [("EM stubs, as placed (coupled)", "placed")] + [("EM stubs, " + label(x), x) for x in a.fix]:
            try:
                wf[name] = whole_filter(ff, cluster_abcd(fx, a.mesh, loss, line)[sel])
            except FileNotFoundError:
                pass                                   # no port-2 run for this one
        res[k]["whole_filter"] = {name: filter_masks(ff, *v) for name, v in wf.items()}
        curves[k]["whole_f"] = ff
        curves[k]["whole"] = {name: v[0] for name, v in wf.items()}
    json.dump(res, open(a.json % (a.mesh + VARIANT), "w"), indent=1, default=float)
    report(res, a.mesh, a.fix)
    plot(curves, a.plot, a.fix if a.plot_fix is None else a.plot_fix, a.mesh)


def report(res, mesh, fixes):
    for k in [k for k in ("lossless", "loss") if k in res]:
        r = res[k]
        print("\n==== %s mesh, %s (line %.1f ohm, er_eff %.3f)" % (mesh, k, r["line"]["z_line"], r["line"]["eeff"]))
        print("  single stubs alone (EM): " + "; ".join("%.1f GHz -> %s" % (s["target"], s["em"]) for s in r["singles"]))
        for key in ["ideal_design", "ideal_node", "ideal", "ideal_em", "uncoupled", "coupled"] + [x for x in fixes if x in r]:
            s = r[key]
            print("  %-42s notches %s" % (s["label"], s["notches"]))
            print("  %-42s worst |S21| 2.5-3.7 %6.1f  4.3-5.7 %6.1f  5.7-7.5 %6.1f dB;  IL %s"
                  % ("", s["rej_2p5_3p7"], s["rej_4p3_5p7"], s["rej_5p7_7p5"],
                     ", ".join("%s GHz %.2f" % (q, v) for q, v in s["il"].items())))
        print("  rejection lost by coupling (200 MHz windows, 4.3-7.5 GHz): vs uncoupled %.1f dB at %.2f GHz; vs ideal %.1f dB at %.2f GHz"
              % (r["window_loss_vs_uncoupled"][0], r["window_loss_vs_uncoupled"][1] / 1e9,
                 r["window_loss_vs_ideal"][0], r["window_loss_vs_ideal"][1] / 1e9))
        for x in fixes:
            if x not in r:
                continue
            print("  fix %s (%s):" % (x, label(x)))
            if "window_loss_vs_uncoupled" in r[x]:
                u = r[x]["uncoupled_same_pitch"]
                print("    uncoupled at its pitch: notches %s, worst 4.3-5.7 %.1f, 5.7-7.5 %.1f dB"
                      % (u["notches"], u["rej_4p3_5p7"], u["rej_5p7_7p5"]))
                print("    window loss vs uncoupled at its pitch %.1f dB at %.2f GHz" % (r[x]["window_loss_vs_uncoupled"][0], r[x]["window_loss_vs_uncoupled"][1] / 1e9))
                for fr, dr, ft, dt, pc in r[x]["vs_uncoupled"]:
                    print("      vs uncoupled %.3f -> %s" % (fr / 1e9, "%.3f GHz (%.1f dB), %+.1f %%" % (ft / 1e9, dt, pc) if ft else "none"))
            for fr, dr, ft, dt, pc in r[x]["vs_target"]:
                print("      vs STUB_F %.1f -> %s" % (fr / 1e9, "%.3f GHz (%.1f dB), %+.1f %%" % (ft / 1e9, dt, pc) if ft else "none"))
        print("  coupled (as placed) vs STUB_F: " + "; ".join("%.1f -> %s" % (fr / 1e9, "%.3f (%+.1f %%)" % (ft / 1e9, pc) if ft else "none")
                                                         for fr, dr, ft, dt, pc in r["coupled"]["vs_target"]))
        print("  notch shifts, coupled vs uncoupled:")
        for fr, dr, ft, dt, pc in match(notches_from(r["uncoupled"]), notches_from(r["coupled"])):
            print("    %.3f GHz (%.1f dB) -> %s" % (fr, dr, "%.3f GHz (%.1f dB), %+.1f %%" % (ft, dt, pc) if ft else "none"))
        print("  notch shifts, coupled vs ideal (er_eff 3.3, pitch):")
        for fr, dr, ft, dt, pc in match(notches_from(r["ideal"]), notches_from(r["coupled"])):
            print("    %.3f GHz (%.1f dB) -> %s" % (fr, dr, "%.3f GHz (%.1f dB), %+.1f %%" % (ft, dt, pc) if ft else "none"))
        if "whole_filter" in r:
            print("  the whole filter (lumped ladder + stubs), worst in each of filters.masks():")
            names = list(r["whole_filter"])
            for n in names:
                print("    %-62s " % n + "  ".join("%s %.1f" % (q.split(" ")[0][0] + q.split(" ")[1].split("-")[0] if " " in q else q, v)
                                                   for q, v in r["whole_filter"][n].items()))


def notches_from(s):
    return [(a, b) for a, b in s["notches"]]


def plot(curves, path, fixes, mesh):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    ink, ink2, grid = "#0b0b0b", "#52514e", "#e4e3df"
    c1, c2, c3, c7 = "#2a78d6", "#eb6834", "#1baf7a", "#6250d6"
    plt.rcParams.update({"font.size": 9, "axes.edgecolor": ink2, "axes.labelcolor": ink, "xtick.color": ink2,
                         "ytick.color": ink2, "axes.spines.top": False, "axes.spines.right": False})
    whole = "whole" in curves.get("loss", {})
    if whole:
        fig, (ax, bx, cx) = plt.subplots(3, 1, figsize=(9, 11.5), gridspec_kw=dict(height_ratios=[2.2, 1, 1.6]))
    else:
        fig, (ax, bx) = plt.subplots(2, 1, figsize=(9, 8.2), gridspec_kw=dict(height_ratios=[2.2, 1]))
    fig.patch.set_facecolor("#fcfcfb")
    L = curves.get("loss", curves.get("lossless"))
    LL = curves.get("lossless", L)
    f = L["f"] / 1e9
    for a_ in (ax, bx):
        a_.set_facecolor("#fcfcfb")
        a_.grid(True, color=grid, lw=0.6)
    for lo, hi, lab in ((2.5, 3.7, "2.5-3.7 GHz"), (4.3, 5.7, "4.3-5.7 GHz")):
        ax.axvspan(lo, hi, color="#f0efec", zorder=0)
        ax.text((lo + hi) / 2, 1.5, lab, ha="center", va="bottom", color=ink2, fontsize=8)
    for fs in FL.STUB_F:
        ax.axvline(fs / 1e9, color=ink2, lw=0.6, ls=":", zorder=1)
    ax.plot(f, db(L["ideal"]), color=c3, lw=2, label="ideal: filters.py stubs (er_eff 3.3), 1.19 mm pitch, same loss")
    ax.plot(f, db(L["uncoupled"]), color=c2, lw=2, label="EM, each stub alone, cascaded (no coupling)")
    ax.plot(f, db(L["coupled"]), color=c1, lw=2, label="EM, four stubs as placed (coupled)")
    fixcol = ["#6250d6", "#e87ba4", "#eda100"]
    for i, fx in enumerate([x for x in fixes if x in L]):
        ax.plot(f, db(L[fx]), color=fixcol[i % 3], lw=2, label="EM, " + label(fx))
    ax.set_xlim(0.3, 9.0)
    ax.set_ylim(-60, 3)
    ax.set_ylabel("|S21| of the stubs alone (dB)")
    ax.set_xlabel("GHz   (dotted: filters.py's STUB_F, 4.4 / 5.1 / 5.9 / 7.2 GHz)")
    ax.legend(loc="lower left", frameon=False, fontsize=8)
    ax.set_title("Stub cluster TL201-TL204: openEMS (%s mesh, tan d 0.02%s) vs filters.py's model"
                 % (mesh, ", solder mask" if VARIANT else ", no solder mask"), color=ink, fontsize=10, loc="left")
    g = LL["f"] / 1e9
    sel = g <= 2.0
    bx.plot(g[sel], db(LL["ideal"])[sel], color=c3, lw=2, label="ideal (er_eff 3.3, Z0 50)")
    bx.plot(g[sel], db(LL["uncoupled"])[sel], color=c2, lw=2, label="EM uncoupled")
    bx.plot(g[sel], db(LL["coupled"])[sel], color=c1, lw=2, label="EM coupled")
    bx.axvline(L1 / 1e9, color=ink2, lw=0.6, ls=":")
    bx.text(L1 / 1e9, 0.05, " GPS L1", color=ink2, fontsize=8, va="bottom")
    bx.set_xlim(0.3, 2.0)
    bx.set_ylabel("|S21| (dB), %s" % ("lossless" if "lossless" in curves else "tan d 0.02"))
    bx.set_xlabel("GHz: the pass band, where the stubs are a shunt capacitance the low-pass absorbs")
    bx.legend(loc="lower left", frameon=False, fontsize=8)
    if whole:
        cx.set_facecolor("#fcfcfb")
        cx.grid(True, color=grid, lw=0.6)
        wf, W_ = L["whole_f"] / 1e9, L["whole"]
        for lo, hi in ((2.5, 3.7), (4.3, 5.7)):
            cx.axvspan(lo, hi, color="#f0efec", zorder=0)
        cx.axhline(-50, color=ink2, lw=0.8, ls="--")
        cx.text(8.0, -50, "-50 dB mask ", color=ink2, fontsize=8, ha="right", va="bottom")
        cx.plot(wf, db(W_["filters.py as designed (ideal stubs, 2.0 mm)"]), color=ink2, lw=1, ls="--",
                label="filters.py as designed (ideal stubs, 2.0 mm apart)")
        style = {"ideal stubs at the 1.19 mm pitch": (c3, "ideal stubs (filters.py), 1.19 mm pitch"),
                 "EM stubs, uncoupled": (c2, "EM stubs, uncoupled"),
                 "EM stubs, as placed (coupled)": (c1, "EM stubs, as placed")}
        for n, (col, lab) in style.items():
            if n in W_:
                cx.plot(wf, db(W_[n]), color=col, lw=2, label=lab)
        for i, fx in enumerate([x for x in fixes if "EM stubs, " + label(x) in W_]):
            cx.plot(wf, db(W_["EM stubs, " + label(fx)]), color=fixcol[i % 3], lw=2, label="EM stubs, " + label(fx))
        cx.set_xlim(0.3, 8.0)
        cx.set_ylim(-110, 3)
        cx.set_ylabel("|S21| whole filter (dB)")
        cx.set_xlabel("GHz: filters.py's fitted lumped ladder followed by each stub section (lossy EM)")
        cx.legend(loc="lower left", frameon=False, fontsize=8)
    fig.tight_layout()
    fig.savefig(path, dpi=130, facecolor=fig.get_facecolor())
    print("plot:", path)


if __name__ == "__main__":
    main()
