#!/usr/bin/env python3
"""The stub section as built (section_em.py's runs) against filters_bank.py's model of it.

    ~/.local/micromamba/envs/em/bin/python sim/em_stubs/section_analyse.py

Planes: SW2's RFC pad centre (x = 0) and 1.0 mm past LS5's outer pad edge (x = 11.672 mm).  The EM ports' lines are
de-embedded to them with the thru's own line (its Z and gamma), and the 2-port is taken at 50 ohm from the two runs'
voltages and currents (port 1 driven, port 2 driven).  filters_bank.py's model is evaluated between the same planes:
1.407 mm of its CPWG to LS1's first pad centre, stub_section(), 1.295 mm of CPWG.

The EM's inductors are lossless (L in parallel with the self-resonance C, section_em.py), so:
  pass band   the lossless EM run against the model made lossless the same way (lossless inductors, line and
              stubs): what is left is geometry.  The EM's estimate with the losses is the lossless EM plus the
              model's own loss (full model minus lossless model).
  stop band   the lossy EM run (the FDTD's tan d 0.02 at 5.5 GHz in prepreg and mask) against the model with the
              same loss in its stubs and its inductors' data-sheet Q.
Variants run from port 1 only (single stubs, no finger vias, a fence) are compared as |S21| against the thru.
"""
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "sim"))
import analyse as A  # noqa: E402
import filters_bank as FB  # noqa: E402
import rfparts as rp  # noqa: E402

OUT = os.path.join(HERE, "out")
PLANE1, PLANE2 = 0.0, 11.672                   # mm, local x
LEAD1, LEAD2 = 1.407, 1.295                    # the model's lines from the planes to LS1's / from LS5's pad centres
FQ = (0.5e9, 1.0e9, 1.5e9, 1.875e9, 2.5e9, 3.0e9, 3.7e9)
TARGET = {"TL201": 4.4e9, "TL202": 5.1e9, "TL203": 5.9e9, "TL204": 7.2e9}
LOSSLESS_Q = [(1e6, 1e9), (1e12, 1e9)]


def load(case, er=4.4, loss=True, p2=False):
    fn = "sec_%s_er%.2f_%s%s.npz" % (case.replace("+", "_"), er, "loss" if loss else "lossless", "_p2" if p2 else "")
    d = np.load(os.path.join(OUT, fn))
    return {k: d[k] for k in d.files if k != "info"} | {"info": json.loads(str(d["info"]))}


def abcd(a, b):
    M1 = np.array([[a["u1"], b["u1"]], [a["i1"], b["i1"]]]).transpose(2, 0, 1)
    M2 = np.array([[a["u2"], b["u2"]], [-a["i2"], -b["i2"]]]).transpose(2, 0, 1)
    return M1 @ np.linalg.inv(M2)


class Line:
    """The EM's line, from its thru: Z = sqrt(B/C) of the thru's ABCD, gamma from its S21."""

    def __init__(self, er=4.4, loss=True):
        a = load("thru", er, loss)
        self.f = a["f"]
        zr = a["z1"]
        s21 = (a["u2"] - 0.5 * (a["u2"] + a["i2"] * zr)) / (0.5 * (a["u1"] + a["i1"] * zr))
        self.t21, self.zr = s21, zr
        L = (a["info"]["plane2"] - a["info"]["plane1"]) * 1e-3
        self.gam = -np.log(np.abs(s21)) / L + 1j * (-np.unwrap(np.angle(s21))) / L
        try:
            T = abcd(a, load("thru", er, loss, p2=True))
            self.z = np.sqrt(T[:, 0, 1] / T[:, 1, 0])
        except FileNotFoundError:
            self.z = zr
        self.p1, self.p2 = a["info"]["plane1"], a["info"]["plane2"]

    def deembed(self, M):
        L1 = np.linalg.inv(A.line_abcd(self.gam, self.z, (PLANE1 - self.p1) * 1e-3))
        L2 = np.linalg.inv(A.line_abcd(self.gam, self.z, (self.p2 - PLANE2) * 1e-3))
        return L1 @ M @ L2

    def s21_norm(self, d):
        zr = self.zr
        s21 = (d["u2"] - 0.5 * (d["u2"] + d["i2"] * zr)) / (0.5 * (d["u1"] + d["i1"] * zr))
        return s21 / self.t21


def s_of(M, z0=50.0):
    """S11, S21, S22 of an (nf, 2, 2) ABCD."""
    s11, s21, s12, s22 = rp.s_params(M.transpose(1, 2, 0), z0)
    return s11, s21, s22


def line(f, mm, lossy=True, er_scale=1.0):
    if lossy:
        return FB.cpwg(f, mm, er_scale)
    z0, eeff, _, _ = FB.cpwg_params(er_scale)
    g = 1j * 2 * np.pi * f * np.sqrt(eeff) / 299792458.0 * mm * 1e-3
    return np.array([[np.cosh(g), z0 * np.sinh(g)], [np.sinh(g) / z0, np.cosh(g)]])


def model(f, line_loss=True, ind_q=True, stub_tand=None, c_node=None, c_pad1=None, er_scale=1.0):
    """filters_bank.stub_section() between this study's planes, its pieces switchable: line loss, the inductors'
    data-sheet Q (else lossless, keeping the self-resonance), the stubs' dielectric loss (tan d array, else lossless),
    and its node and end-pad capacitances."""
    c_node = FB.C_NODE if c_node is None else c_node
    c_pad1 = FB.C_PAD1 if c_pad1 is None else c_pad1
    w = 2 * np.pi * f
    er = FB.hb.ER_EFF * er_scale
    seg = (FB.STUB_PITCH_MM - FB.L0402_PAD_PITCH_MM) / 2
    if stub_tand is None:
        gam = 1j * w * np.sqrt(er) / 299792458.0
    else:
        q = (A.ER / er) * (er - 1) / (A.ER - 1)
        gam = 1j * w * np.sqrt(er * (1 - 1j * stub_tand * q)) / 299792458.0
    ind = lambda e: rp.series(rp.Inductor(e["value"], e["srf"], e["q"] if ind_q else LOSSLESS_Q).z(f))
    parts = FB.STUB_PARTS
    m = [line(f, LEAD1, line_loss, er_scale), rp.shunt(1j * w * c_pad1), ind(parts[0])]
    for k, fs in enumerate(FB.STUB_F):
        y = np.tanh(gam * FB.hb.stub_len(fs)) / FB.hb.STUB_Z
        m += [line(f, seg, line_loss, er_scale), rp.shunt(y + 1j * w * c_node), line(f, seg, line_loss, er_scale), ind(parts[k + 1])]
    m += [rp.shunt(1j * w * c_pad1), line(f, LEAD2, line_loss, er_scale)]
    return rp.cascade(*m).transpose(2, 0, 1)


def fdtd_tand(f):
    return A.TAND * A.F_KAPPA / np.maximum(f, 1.0)


def fit_caps(f, e11, e21, e22):
    """C_NODE and C_PAD1 that make the lossless model match the lossless EM (S11, S21, S22 at 50 ohm, 0.3-2.5 GHz)."""
    from scipy.optimize import least_squares
    sel = (f >= 0.3e9) & (f <= 2.5e9)
    fs = f[sel]

    def res(p):
        s11, s21, s22 = s_of(model(fs, False, False, None, p[0] * 1e-12, p[1] * 1e-12))
        d = np.concatenate([s11 - e11[sel], s21 - e21[sel], s22 - e22[sel]])
        return np.concatenate([d.real, d.imag])
    r = least_squares(res, [0.15, 0.08], bounds=([-0.5, -0.5], [1.5, 1.5]))
    return dict(c_node_pf=float(r.x[0]), c_pad1_pf=float(r.x[1]), rms=float(np.sqrt(np.mean(r.fun ** 2))))


def db(x):
    return 20 * np.log10(np.maximum(np.abs(x), 1e-12))


def summary(f, s11, s21, s22=None):
    sel = (f >= 0.3e9) & (f <= 2.0e9)
    out = dict(notches=[(round(a / 1e9, 3), round(b, 1)) for a, b in A.notches(f, s21, lo=3.5e9, hi=8.5e9)],
               s21={"%.3f" % (q / 1e9): float(np.interp(q, f, db(s21))) for q in FQ},
               s11={"%.3f" % (q / 1e9): float(np.interp(q, f, db(s11))) for q in FQ},
               rl_below_2ghz=float(-db(s11[sel]).max()),
               w4357=A.worst(f, s21, 4.3e9, 5.7e9), w658=A.worst(f, s21, 6.5e9, 8.0e9), w438=A.worst(f, s21, 4.3e9, 8.0e9))
    if s22 is not None:
        out["s22"] = {"%.3f" % (q / 1e9): float(np.interp(q, f, db(s22))) for q in FQ}
        out["rl2_below_2ghz"] = float(-db(s22[sel]).max())
    return out


def fmt(s):
    r = "  notches %s\n" % s["notches"]
    r += "  S21 %s dB\n" % " ".join("%s:%.3f" % (k, v) for k, v in s["s21"].items())
    r += "  S11 %s dB; RL <2 GHz %.1f dB" % (" ".join("%s:%.1f" % (k, v) for k, v in s["s11"].items()), s["rl_below_2ghz"])
    if "s22" in s:
        r += "; S22: RL <2 GHz %.1f dB" % s["rl2_below_2ghz"]
    r += "\n  worst 4.3-5.7 %.1f, 6.5-8 %.1f, 4.3-8 %.1f dB" % (s["w4357"], s["w658"], s["w438"])
    return r


def main():
    res, curves = {}, {}
    ln = Line()
    f = ln.f
    full = s_of(model(f))
    res["model (filters_bank.py, as fitted)"] = summary(f, *full)
    curves["model"] = full
    lossless = s_of(model(f, False, False, None))
    res["model, lossless (inductors, line, stubs)"] = summary(f, *lossless)
    stop = s_of(model(f, True, True, fdtd_tand(f)))
    res["model, stubs with the FDTD's loss"] = summary(f, *stop)
    curves["model, stubs lossy"] = stop
    # the EM: the stop band (lossy run)
    try:
        D = ln.deembed(abcd(load("built"), load("built", p2=True)))
        e = s_of(D)
        res["EM as built, lossy (stop band)"] = summary(f, *e)
        curves["EM lossy"] = e
    except FileNotFoundError:
        pass
    # the EM: the pass band (lossless run; its thru for the line)
    try:
        ll = Line(loss=False)
        b = load("built", loss=False)
        try:
            D = ll.deembed(abcd(b, load("built", loss=False, p2=True)))
            e = s_of(D)
        except FileNotFoundError:
            zr = ll.zr
            t = ll.s21_norm(b)
            e11 = (b["u1"] - 0.5 * (b["u1"] + b["i1"] * zr)) / (0.5 * (b["u1"] + b["i1"] * zr))
            e = (e11, t, None)
        res["EM as built, lossless"] = summary(f, *e)
        # with the model's losses added: the EM's S21 times the model's full / lossless S21
        est21 = e[1] * full[1] / lossless[1]
        res["EM as built, with the model's losses added"] = summary(f, e[0], est21, e[2])
        curves["EM lossless"] = e
        curves["EM with losses"] = (e[0], est21, e[2])
        if e[2] is not None:
            res["EM as built, lossless"]["fitted_caps"] = fit_caps(f, *e)
    except FileNotFoundError:
        pass
    # variants
    var = {}
    for case in ("built", "built+nofv", "built+fv085", "built+fence", "built+stitch", "built+fence+L4=5.14", "nostubs",
                 "single1", "single4", "plainsingle1", "plainsingle4"):
        try:
            d = load(case)
        except FileNotFoundError:
            continue
        t = ln.s21_norm(d)
        var[case] = dict(notches=[(round(a_ / 1e9, 3), round(b_, 1)) for a_, b_ in A.notches(f, t, lo=3.5e9, hi=8.5e9)],
                         w4357=A.worst(f, t, 4.3e9, 5.7e9), w658=A.worst(f, t, 6.5e9, 8.0e9), w438=A.worst(f, t, 4.3e9, 8.0e9))
        curves["var " + case] = (None, t, None)
    res["variants"] = var
    for er in (4.2, 4.7):
        try:
            lx = Line(er)
            eeff = (np.interp(5e9, f, lx.gam.imag) * 299792458.0 / (2 * np.pi * 5e9)) ** 2
            res.setdefault("line er_eff", {})["%.1f" % er] = float(eeff)
        except FileNotFoundError:
            pass
    res.setdefault("line er_eff", {})["4.4"] = float((np.interp(5e9, f, ln.gam.imag) * 299792458.0 / (2 * np.pi * 5e9)) ** 2)
    res["line Z at 1.875 GHz"] = float(np.interp(1.875e9, f, ln.z.real))
    json.dump(res, open(os.path.join(OUT, "section_summary.json"), "w"), indent=1, default=float)
    report(res)
    plot(f, curves)


def report(res):
    for k, v in res.items():
        if k == "variants":
            print("\n== variants, |S21| against the thru line")
            for n, s in v.items():
                print("  %-20s notches %s; worst 4.3-5.7 %.1f, 6.5-8 %.1f dB" % (n, s["notches"], s["w4357"], s["w658"]))
        elif isinstance(v, dict) and "notches" in v:
            print("\n== " + k)
            print(fmt(v))
            if "fitted_caps" in v:
                c = v["fitted_caps"]
                print("  the lossless model fitted to it (0.3-2.5 GHz): C_NODE %.3f pF (model 0.15), C_PAD1 %.3f pF (model 0.08),"
                      " rms %.4f" % (c["c_node_pf"], c["c_pad1_pf"], c["rms"]))
        else:
            print("\n== %s: %s" % (k, v))
    singles(res["variants"])


def singles(var):
    out = []
    for k, ref in ((1, "TL201"), (4, "TL204")):
        s, p = var.get("single%d" % k), var.get("plainsingle%d" % k)
        if not s or not s["notches"]:
            continue
        fn = min(s["notches"], key=lambda n: abs(n[0] * 1e9 - TARGET[ref]))[0] * 1e9
        line = "  %s alone in the section %.3f GHz (%+.2f %% vs %.1f GHz)" % (ref, fn / 1e9, 100 * (fn / TARGET[ref] - 1), TARGET[ref] / 1e9)
        if p and p["notches"]:
            fp = min(p["notches"], key=lambda n: abs(n[0] * 1e9 - fn))[0] * 1e9
            L = FB.hb.stub_len(TARGET[ref]) * 1e3
            line += "; off a plain line %.3f GHz: the pads raise it %+.2f %%, as if %.3f mm shorter" % (
                fp / 1e9, 100 * (fn / fp - 1), L * (1 - fp / fn))
        b = var.get("built")
        if b and b["notches"]:
            fb = min(b["notches"], key=lambda n: abs(n[0] * 1e9 - fn))[0] * 1e9
            line += "; with the other three %.3f GHz (%+.2f %%)" % (fb / 1e9, 100 * (fb / fn - 1))
        out.append(line)
    if out:
        print("\n== each stub's notch: alone in the section, off a plain line (same mesh), with the others")
        print("\n".join(out))


def plot(f, curves):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    ink, ink2, grid = "#0b0b0b", "#52514e", "#e4e3df"
    c1, c2, c3 = "#2a78d6", "#eb6834", "#1baf7a"
    plt.rcParams.update({"font.size": 9, "axes.edgecolor": ink2, "axes.labelcolor": ink, "xtick.color": ink2,
                         "ytick.color": ink2, "axes.spines.top": False, "axes.spines.right": False})
    fig, (ax, bx) = plt.subplots(2, 1, figsize=(9, 8.2), gridspec_kw=dict(height_ratios=[1.6, 1]))
    fig.patch.set_facecolor("#fcfcfb")
    g = f / 1e9
    sel = f <= 8.0e9
    for a_ in (ax, bx):
        a_.set_facecolor("#fcfcfb")
        a_.grid(True, color=grid, lw=0.6)
    for lo, hi in ((4.3, 5.7), (6.5, 8.0)):
        ax.axvspan(lo, hi, color="#f0efec", zorder=0)
    ax.plot(g[sel], db(curves["model, stubs lossy"][1])[sel], color=c3, lw=2,
            label="filters_bank.py's model (stubs given the FDTD's loss)")
    if "EM lossy" in curves:
        ax.plot(g[sel], db(curves["EM lossy"][1])[sel], color=c1, lw=2, label="openEMS, as built (solder mask, tan d 0.02)")
    if "var built+fence" in curves:
        ax.plot(g[sel], db(curves["var built+fence"][1])[sel], color=c2, lw=1.2,
                label="openEMS, with a via fence along the outer side")
    if "var built+fence+L4=5.14" in curves:
        ax.plot(g[sel], db(curves["var built+fence+L4=5.14"][1])[sel], color="#6250d6", lw=1.2,
                label="openEMS, fence and TL204 at 5.14 mm")
    ax.set_xlim(0.01, 8.0)
    ax.set_ylim(-90, 3)
    ax.set_ylabel("|S21| (dB)")
    ax.legend(loc="lower left", frameon=False, fontsize=8)
    ax.set_title("Stub section behind SW2 (L292-L296, TL201-TL204), 50 ohm: openEMS vs filters_bank.py",
                 color=ink, fontsize=10, loc="left")
    s2 = f <= 4.0e9
    bx.plot(g[s2], db(curves["model"][0])[s2], color=c3, lw=2, label="model |S11|")
    bx.plot(g[s2], db(curves["model"][1])[s2] * 10, color=c3, lw=1, ls="--", label="model |S21| x 10")
    key = "EM with losses" if "EM with losses" in curves else ("EM lossy" if "EM lossy" in curves else None)
    if key:
        bx.plot(g[s2], db(curves[key][0])[s2], color=c1, lw=2, label="openEMS |S11|")
        bx.plot(g[s2], db(curves[key][1])[s2] * 10, color=c1, lw=1, ls="--", label="openEMS |S21| x 10 (lossless run + the model's losses)")
    bx.set_xlim(0.01, 4.0)
    bx.set_ylim(-40, 0)
    bx.set_ylabel("dB")
    bx.set_xlabel("GHz")
    bx.legend(loc="lower left", frameon=False, fontsize=8)
    fig.tight_layout()
    out = os.path.join(HERE, "section_s21_s11.png")
    fig.savefig(out, dpi=130, facecolor=fig.get_facecolor())
    print("plot:", out)


if __name__ == "__main__":
    main()
