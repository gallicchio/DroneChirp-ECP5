#!/usr/bin/env python3
"""sim/jacobs_requirements.py - the numbers and figures of docs/research/JACOBS_2026_REQUIREMENTS.md.

D. C. Jacobs, "Mapping Cosmological Signal Scales to Beam Calibration Requirements in 21cm Experiments and Implications
for Near-Field Measurement" (arXiv 2605.20518, docs/papers/2605.20518v1.pdf) states its requirements as spectral structure
by delay (50-1000 ns), as fractions (0.1 %, 3e-4, 1e-4) and as far-field distances 2 D^2 / lambda. This script puts the
pod's own figures in those terms:

1. k_par <-> delay at each redshift, and a check of the paper's Fig 10 and Table 2 far fields.
2. Far fields for the instruments this pod serves (Jacobs's method, extended to CHIME/HIRAX-type arrays).
3. The chosen filter chains (sim/integrated_filters: A-1, B-1, C-4, D-1, through chains.py, read only), on a 100 kHz
   grid at 65 C and 65.92 C (THERMAL_LAYOUT.md's worst flight - lab offset), transformed to delay with a
   Blackman-Harris window over an instrument's band: the shape itself and its lab-to-flight change.
4. The pod's one source of line-to-line (white in delay) change: the flip-flop's duty-cycle distortion (rising edges
   against falling ones), from the patterns (exact edge-sum formula, checked against an oversampled waveform).
5. Each whole chain's impulse response tail.

Writes build/jacobs_requirements.json and docs/images/research/jacobs_{delay_budget,far_field,phase_budget}.png.
Nothing here is measured. The vendor S-parameters (10-50 MHz steps) and the notch parts' digitised curves cannot show
structure finer than their sampling: in the 50-1000 ns window only the LC sections are modelled in full.

    ~/.local/micromamba/envs/em/bin/python sim/jacobs_requirements.py        # about a minute
"""
import json
import os
import sys

import numpy as np
from scipy.signal.windows import blackmanharris

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(HERE, "integrated_filters"))
sys.path.insert(0, HERE)
import chains as CH            # noqa: E402
import rfparts as rp           # noqa: E402

OUT_JSON = os.path.join(ROOT, "build", "jacobs_requirements.json")
IMG = os.path.join(ROOT, "docs", "images", "research")
RES = json.load(open(os.path.join(HERE, "integrated_filters", "results.json")))
C = 299792458.0
F21 = 1420.405751e6
OM, OL = 0.315, 0.685
FB = 3.75e9                    # bit rate
T0, DT = 65.0, 0.92            # zone set point; THERMAL_LAYOUT.md s84's worst flight - lab
DB = 20 / np.log(10)           # dB per neper: a fractional (field) ripple a is 8.686 a dB
TAUS = np.arange(0, 2000e-9, 2e-9)
CORE = (TAUS >= 100e-9) & (TAUS <= 500e-9)      # Jacobs Fig 7: 2-10 MHz
ENV = (TAUS >= 50e-9) & (TAUS <= 1000e-9)       # Jacobs section 5: 1-20 MHz
GPS = (1575.42e6, 1227.6e6, 1176.45e6)


# ---------------------------------------------------------------------------------------------------- 1, 2 cosmology
def E(z):
    return np.sqrt(OM * (1 + z) ** 3 + OL)


def k_per_s(z):
    """k_par [h/Mpc] per second of delay: 2 pi f21 H0 E(z) / (c (1+z)^2), H0 = 100 h km/s/Mpc."""
    return 2 * np.pi * F21 * 100e3 * E(z) / (C * (1 + z) ** 2)


def far(D, f):
    return 2 * D ** 2 / (C / f)


def cosmology():
    out = {"k_to_delay": [], "fig10_check": [], "im_window": []}
    for z in (0.5, 1, 1.5, 2, 2.5, 5, 6, 8, 10, 13, 18, 20, 25):
        kps = k_per_s(z)
        out["k_to_delay"].append(dict(z=z, f_mhz=round(F21 / (1 + z) / 1e6, 1), k_per_ns=float(kps * 1e-9),
                                      tau_ns={str(k): round(k / kps * 1e9) for k in (0.05, 0.1, 0.2, 0.25)},
                                      k_at_1us=round(float(kps * 1e-6), 3)))
    for k in (0.25, 0.05):
        for z in (5, 10, 20, 25):
            tau = k / k_per_s(z)
            f = F21 / (1 + z)
            out["fig10_check"].append(dict(k=k, z=z, tau_ns=round(tau * 1e9), R_km_D_half=round(far(C * tau / 2, f) / 1e3, 2),
                                           R_km_D_full=round(far(C * tau, f) / 1e3, 2)))
    # the same method for intensity mapping (not in the paper): BAO-scale k_par 0.05-0.2 h/Mpc at z 0.8-2.5
    for z in (0.8, 1.0, 1.5, 2.0, 2.5):
        f = F21 / (1 + z)
        t1, t2 = 0.05 / k_per_s(z), 0.2 / k_per_s(z)
        out["im_window"].append(dict(z=z, f_mhz=round(f / 1e6), tau_ns=[round(t1 * 1e9), round(t2 * 1e9)],
                                     R_m_D_half=[round(far(C * t1 / 2, f)), round(far(C * t2 / 2, f))]))
    inst = [("HERA 14 m dish", 14, 50e6, 250e6), ("HERA Table 2: 100 m path, D = 50 m", 50, 50e6, 200e6),
            ("HERA core 300 m", 300, 50e6, 200e6), ("EDGES 1 MHz: 300 m path, D = 150 m", 150, 50e6, 200e6),
            ("EDGES3 ground plane 50 m", 50, 50e6, 200e6), ("MWA Phase II hex ~70 m", 70, 70e6, 300e6),
            ("CHIME cylinder, 20 m wide", 20, 400e6, 800e6), ("CHIME cylinder, 100 m long", 100, 400e6, 800e6),
            ("HIRAX / CHORD 6 m dish", 6, 400e6, 800e6), ("CHORD 6 m dish at 1.5 GHz", 6, 1500e6, 1500e6),
            ("HIRAX-256, 16 x 16 at 7 m (~112 m)", 112, 400e6, 800e6),
            ("BicoLOG 30100 (0.35 m), our probe", 0.35, 30e6, 1000e6)]
    out["far_field"] = [dict(name=n, D_m=D, f_mhz=[lo / 1e6, hi / 1e6], R_m=[round(far(D, lo), 1), round(far(D, hi), 1)])
                        for n, D, lo, hi in inst]
    return out


# ---------------------------------------------------------------------------------------------------- 3 the chains
def get_chain(band, cid):
    ch = [c for c in CH.ALT_CHAINS[band] if c["id"] == cid][0]
    r = [c for c in RES["bands"][band] if c["id"] == cid][0]
    lcs = {}
    for k, v in r["lc"].items():
        lc = CH.LC(k)
        lc.vals = dict(v["values"])
        lcs[k] = lc
    return ch, lcs


def s21(band, cid, f, T, only=None):
    ch, lcs = get_chain(band, cid)
    return rp.s_params(CH.chain_abcd(f, band, ch, lcs, T=T, only=only))[1]


def delay_tx(f, x, taus=TAUS):
    """2|X(tau)|, Blackman-Harris weighted: a ripple a cos(2 pi f tau0) reads a at tau0."""
    w = blackmanharris(len(f))
    return 2 * np.abs(np.exp(2j * np.pi * np.outer(taus, f)) @ (w * x)) / w.sum()


SUB = [("hera", "A", "A-1", 100e6, 200e6, "HERA-like EoR, 100-200 MHz (throw A, chain A-1)"),
       ("cd", "A", "A-1", 50e6, 100e6, "cosmic dawn / EDGES-low, 50-100 MHz (throw A)"),
       ("lwa", "A", "A-1", 15e6, 85e6, "OVRO-LWA-like, 15-85 MHz (throw A)"),
       ("chime_B", "B", "B-1", 400e6, 800e6, "CHIME/HIRAX, 400-800 MHz (throw B, chain B-1)"),
       ("chime_D", "D", "D-1", 400e6, 800e6, "CHIME/HIRAX, 400-800 MHz (throw D, chain D-1)"),
       ("hiim_C", "C", "C-4", 950e6, 1420e6, "HI intensity mapping, 950-1420 MHz (throw C, chain C-4)"),
       ("hi_C", "C", "C-4", 1400e6, 1427e6, "HI line 1400-1427 MHz (throw C)"),
       ("hi_D", "D", "D-1", 1400e6, 1427e6, "HI line 1400-1427 MHz (throw D)")]


def chains_by_delay(curves):
    out = {}
    for key, band, cid, lo, hi, label in SUB:
        f = np.arange(lo, hi + 1, 0.1e6)
        h0, h1 = s21(band, cid, f, T0), s21(band, cid, f, T0 + DT)
        eps = h1 / h0 - 1
        mag = 20 * np.log10(np.abs(h0))
        gd = -np.gradient(np.unwrap(np.angle(h0)), 2 * np.pi * f)
        habs = h0 * np.exp(2j * np.pi * f * np.mean(gd))
        habs = habs / np.mean(habs) - 1
        d_abs, d_chg = delay_tx(f, habs), delay_tx(f, eps)
        curves[key + "_abs"], curves[key + "_chg"] = d_abs, d_chg
        dm = 20 * np.log10(np.abs(h1 / h0))
        out[key] = dict(label=label, chain=cid, main_lobe_ns=round(4 / (hi - lo) * 1e9, 1),
                        ripple_pp_db=round(float(np.ptp(mag)), 3), tilt_db=round(float(mag[-1] - mag[0]), 3),
                        gd_mean_ns=round(float(gd.mean() * 1e9), 2), gd_pp_ns=round(float(np.ptp(gd) * 1e9), 2),
                        change_max_db=float(np.max(np.abs(dm))), change_pp_db=float(np.ptp(dm)),
                        change_tilt_db=float(dm[-1] - dm[0]),
                        change_max_deg=float(np.max(np.abs(np.degrees(np.angle(h1 / h0))))),
                        change_db_in_core=float(DB * d_chg[CORE].max()), change_db_in_env=float(DB * d_chg[ENV].max()),
                        shape_db_in_core=float(DB * d_abs[CORE].max()), shape_db_in_env=float(DB * d_abs[ENV].max()))
    # where C-4's modelled change comes from (one part at a time)
    f = np.arange(950e6, 1420e6 + 1, 0.1e6)
    parts = {}
    for only, name in (([0, 4], "LC high-pass + LFCG-1800+"), ([1], "B8666 (model)"), ([2], "N016MD9S (model)")):
        e = s21("C", "C-4", f, T0 + DT, only) / s21("C", "C-4", f, T0, only) - 1
        d = DB * delay_tx(f, e)
        parts[name] = dict(core=float(d[CORE].max()), env=float(d[ENV].max()))
    out["hiim_C"]["by_part"] = parts
    return out


def impulse_tails():
    fgrid = np.arange(0.1e6, 8000e6, 0.1e6)
    out = {}
    for band, cid in (("A", "A-1"), ("B", "B-1"), ("C", "C-4"), ("D", "D-1")):
        h = s21(band, cid, fgrid, T0)
        n = 2 * (len(fgrid) + 1)
        spec = np.zeros(n // 2 + 1, complex)
        spec[1:len(fgrid) + 1] = h
        ir = np.fft.irfft(spec, n)
        dt = 1 / (n * 0.1e6)
        env = np.abs(ir)
        pk = int(np.argmax(env))
        lim = pk + int(5e-6 / dt)
        r = {"after_%dns" % x: float(env[pk + int(round(x * 1e-9 / dt)):lim].max() / env[pk]) for x in (20, 50, 100, 200, 500)}
        r["model_floor"] = float(env[n - int(2e-6 / dt):].max() / env[pk])     # its acausal part: the model's own floor
        out[cid] = r
    return out


# ---------------------------------------------------------------------------------------------------- 4 duty cycle
def lines(bits, dcd):
    """Complex amplitude (to a constant) of comb line k = 1..N/2 of the periodic NRZ waveform, ideal steps, with rising
    edges dcd/2 late and falling edges dcd/2 early. Exact: c_k ~ (1/k) sum_j sigma_j exp(-2 pi i k t_j / N)."""
    b = np.array([int(c) for c in bits.strip()])
    N = len(b)
    idx = np.where(b != np.roll(b, 1))[0]
    sig = np.where(b[idx] == 1, 1.0, -1.0)
    tj = idx + sig * (dcd * FB) / 2
    k = np.arange(1, N // 2)
    return k * FB / N, (np.exp(-2j * np.pi * np.outer(k, tj) / N) @ sig) / k


PATS = {"lb": os.path.join(ROOT, "build", "pattern_lb_6000.txt"), "designed": os.path.join(HERE, "designed_6000.txt"),
        "polA": os.path.join(HERE, "pattern_A.txt")}


def duty_cycle(curves):
    pats = {k: open(p).read() for k, p in PATS.items() if os.path.exists(p)}
    dcd = 0.1e-12
    out = {}
    for key, pn, lo, hi in (("hera", "lb", 100e6, 200e6), ("cd", "lb", 50e6, 100e6), ("chime_B", "designed", 400e6, 800e6),
                            ("hiim_C", "designed", 950e6, 1420e6), ("chime_polA", "polA", 400e6, 800e6)):
        if pn not in pats:
            continue
        f, c0 = lines(pats[pn], 0.0)
        _, c1 = lines(pats[pn], dcd)
        use = (f >= lo) & (f <= hi) & (np.abs(c0) > 1e-9 * np.abs(c0).max())
        for g in GPS:
            use &= np.abs(f - g) > 12e6
        eps = c1[use] / c0[use] - 1
        d = delay_tx(f[use], eps)
        curves["dcd_" + key] = d
        y = np.abs(c0[use]) / np.mean(np.abs(c0[use])) - 1          # the pattern's own line structure (magnitude)
        dp = delay_tx(f[use], y)
        curves["pattern_" + key] = dp
        rms_env = float(DB * np.sqrt(np.mean(d[ENV] ** 2)))
        out[key] = dict(pattern=pn, n_lines=int(use.sum()), spacing_khz=float(np.diff(f[use]).min() / 1e3),
                        alias_us=float(1e6 / np.diff(f[use]).min()),
                        per_line_rms_db=float(DB * np.sqrt(np.mean(np.abs(eps) ** 2))),
                        per_line_over_dcd_T=float(np.sqrt(np.mean(np.abs(eps) ** 2)) / (dcd * FB)),
                        delay_rms_db_env=rms_env, delay_max_db_env=float(DB * d[ENV].max()),
                        dcd_ps_at_1e4_line_rms=float(0.1 * 1e-4 * 4.343 / rms_env),
                        pattern_line_rms_db=float(np.std(20 * np.log10(np.abs(c0[use])))),
                        pattern_delay_rms_db_core=float(DB * np.sqrt(np.mean(dp[CORE] ** 2))))
    # check the formula against an oversampled waveform (duty-cycle distortion of 2 samples in 32 a bit)
    if "designed" in pats:
        bits = np.array([int(c) for c in pats["designed"].strip()])
        os_ = 32
        w = np.repeat(np.where(bits == 1, 1.0, -1.0), os_)
        w2 = w.copy()
        for i in np.where(bits != np.roll(bits, 1))[0]:
            if bits[i] == 1:
                w2[i * os_] = -1.0
            else:
                w2[i * os_ - 1] = -1.0
        k = np.arange(1, 3000)
        eb = np.fft.rfft(w2)[k] / np.fft.rfft(w)[k] - 1
        f, c0 = lines(pats["designed"], 0.0)
        _, c1 = lines(pats["designed"], 2 / os_ / FB)
        out["formula_check_rms_diff"] = float(np.sqrt(np.mean(np.abs(eb - (c1 / c0 - 1)) ** 2)))
    return out


# ---------------------------------------------------------------------------------------------------- 5 figures
def figures(curves):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    SURF, INK, INK2, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3df"
    S = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4"]
    plt.rcParams.update({"figure.facecolor": SURF, "axes.facecolor": SURF, "savefig.facecolor": SURF,
                         "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2, "ytick.color": INK2,
                         "text.color": INK, "font.size": 11, "axes.titlesize": 12, "axes.grid": True,
                         "grid.color": GRID, "grid.linewidth": 0.8, "axes.spines.top": False,
                         "axes.spines.right": False, "lines.linewidth": 2.0, "legend.frameon": False})
    os.makedirs(IMG, exist_ok=True)
    taus = TAUS * 1e9
    REQ = [(0.1 * 4.343 / 100, "0.1 % power ripple: already a leading systematic (Lanman & Pober, §2.2.2)"),
           (3e-4 * 4.343, "'a few hundredths of a percent' beam accuracy (§4), 3e-4"),
           (1e-4 * 4.343, "spectral dynamic range 10^4 (abstract, §1)")]
    # -- delay budget
    panels = [("hera", "HERA-like EoR, 100-200 MHz (throw A, chain A-1)", 100e6),
              ("chime_B", "CHIME/HIRAX, 400-800 MHz (throw B, chain B-1)", 400e6),
              ("hiim_C", "HI intensity mapping, 950-1420 MHz (throw C, chain C-4)", 470e6)]
    fig, axs = plt.subplots(3, 1, figsize=(10.5, 13.5), sharex=True)
    for ax, (key, title, bw) in zip(axs, panels):
        ax.axvspan(50, 1000, color="#efeee9", lw=0, zorder=0)
        ax.axvspan(100, 500, color="#dddcd5", lw=0, zorder=0)
        ml = 4 / bw * 1e9
        ax.axvspan(0, ml, facecolor="none", edgecolor="#b9b8b1", hatch="///", lw=0, zorder=0)
        ax.semilogy(taus, DB * curves["pattern_" + key], color=S[2], lw=1.2,
                    label="the bit pattern's own line-to-line structure (known exactly; divided out)")
        ax.semilogy(taus, DB * curves[key + "_abs"], color=S[0], lw=2, alpha=0.45,
                    label="the filter chain's shape, its mean delay removed (lab-calibrated; divided out)")
        ax.semilogy(taus, np.maximum(DB * curves[key + "_chg"], 1e-12), color=S[0], lw=2,
                    label="lab-to-flight change of the filter chain, +0.92 C (model)")
        ax.semilogy(taus, DB * curves["dcd_" + key], color=S[1], lw=1.2,
                    label="per-line change from 0.1 ps of flip-flop duty-cycle drift")
        for (v, lab), ls in zip(REQ, ["-", "--", ":"]):
            ax.axhline(v, color=INK, lw=1.3, ls=ls)
            if key == "hera":
                ax.text(1570, v * 1.15, lab, ha="right", va="bottom", fontsize=8.5, color=INK)
        ax.set_ylim(1e-8, 3)
        ax.set_xlim(0, 1650)
        ax.set_title(title, loc="left")
        ax.set_ylabel("equivalent ripple amplitude (dB)")
        for x in (800, 1600):
            ax.axvline(x, color=INK2, lw=1, ls="-.")
        if key == "hera":
            ax.text(805, 2e-8, "0.8 us: dual-pol alias", color=INK2, fontsize=8.5, rotation=90, va="bottom")
            ax.text(1590, 2e-8, "1.6 us: 6000-bit alias", color=INK2, fontsize=8.5, rotation=90, va="bottom", ha="right")
            ax.text(300, 1.2, "Fig 7 core window\n100-500 ns (2-10 MHz)", ha="center", va="top", fontsize=9, color=INK2)
            ax.text(750, 1.2, "summary envelope\n50-1000 ns (1-20 MHz)", ha="center", va="top", fontsize=9, color=INK2)
        if key == "hiim_C":
            ax.annotate("B8666 model artefact\n(its minimum-phase grid)", xy=(690, 1.2e-4), xytext=(230, 1.4e-8),
                        fontsize=8.5, color=INK2, arrowprops=dict(arrowstyle="-", color=INK2, lw=0.8))
        ax.text(ml + 8, 3e-8, "window main lobe\n(4/B = %.0f ns)" % ml, fontsize=8.5, color=INK2, va="bottom")
    h, l = axs[0].get_legend_handles_labels()
    axs[2].set_xlabel("delay (ns)    [path length = 0.3 m/ns x delay; reflector distance = half that]")
    fig.legend(h, l, loc="lower center", ncol=2, fontsize=9, bbox_to_anchor=(0.5, 0.0))
    fig.suptitle("Spectral structure of the transmitted signal, by delay, against Jacobs (2026)'s levels", x=0.06,
                 ha="left", fontsize=14)
    fig.tight_layout(rect=(0, 0.06, 1, 0.97))
    fig.savefig(os.path.join(IMG, "jacobs_delay_budget.png"), dpi=130)
    plt.close(fig)
    # -- far field
    D = np.logspace(0, np.log10(600), 300)
    fig, ax = plt.subplots(figsize=(10.5, 7))
    for (fq, lab), col in zip([(50e6, "50 MHz"), (150e6, "150 MHz"), (400e6, "400 MHz"), (800e6, "800 MHz"),
                               (1420e6, "1420 MHz")], S):
        R = far(D, fq)
        ax.loglog(D, R, color=col, lw=2, label=lab)
        ax.text(D[-1] * 1.03, R[-1], lab, color=INK, fontsize=9, va="center")
    ax.axhline(121, color=INK, lw=1.3, ls="--")
    ax.text(1.1, 85, "US legal ceiling, 121 m (400 ft)", fontsize=9, va="top")
    ax.axhline(5000, color=INK2, lw=1.3, ls=":")
    ax.text(1.1, 5800, "best commercial drones' ceiling, about 5 km (paper)", fontsize=9, color=INK2)
    ax.axhspan(100, 270, color="#efeee9", lw=0, zorder=0)
    ax.text(1.1, 290, "shaded: our flight envelope: <= 122 m up, <= 244 m out, slant range up to ~270 m", fontsize=8.5,
            color=INK2, va="bottom")
    for x, lab, y in [(6, "HIRAX/CHORD 6 m dish", 3.2e6), (14, "HERA 14 m dish", 6e5),
                      (50, "50 m: HERA's 3 MHz scale\n(Table 2) and EDGES3's\nground plane", 3.2e6),
                      (100, "100 m: CHIME\ncylinder length", 3.0e5), (150, "150 m: a 1 MHz\nripple (EDGES,\nTable 2)", 3.0e4),
                      (300, "300 m:\nHERA core", 3.2e6)]:
        ax.axvline(x, color=INK2, lw=0.9, ls="-.")
        ax.text(x * 1.04, y, lab, fontsize=8.3, color=INK2, va="top")
    ax.set_xlim(1, 900)
    ax.set_ylim(1, 4e6)
    ax.set_xlabel("effective size D (m): the aperture, or the reflection scale that must be measured")
    ax.set_ylabel("far-field distance 2 D^2 / lambda (m)")
    ax.set_title("Far-field distance against the size that must be characterised (Jacobs eq. 1)", loc="left")
    fig.tight_layout()
    fig.savefig(os.path.join(IMG, "jacobs_far_field.png"), dpi=130)
    plt.close(fig)
    # -- timing and position as phase
    f = np.logspace(np.log10(10e6), np.log10(1.9e9), 300)

    def deg(dt):
        return 360 * f * dt
    fig, ax = plt.subplots(figsize=(10.5, 7))
    ax.loglog(f / 1e6, deg(66.7e-12), color=S[0], lw=2, label="RTK position 2 cm (66.7 ps)")
    ax.loglog(f / 1e6, deg(33.4e-12), color=S[0], lw=2, ls="--", label="RTK position 1 cm (33.4 ps)")
    ax.fill_between(f / 1e6, deg(3e-12), deg(17e-12), color=S[1], alpha=0.35, lw=0,
                    label="GNSS carrier-phase clock residual, 3-17 ps (predicted)")
    ax.fill_between(f / 1e6, deg(2.6e-12), deg(7.0e-12), color=S[2], alpha=0.45, lw=0,
                    label="this pod, lab to flight, whole chain: RSS 1.4 to worst-case sum 3.8 deg at 1.5 GHz (2.6-7.0 ps)")
    ax.loglog(f / 1e6, np.full_like(f, 0.05), color=S[3], lw=2,
              label="this pod's passive path (filters, switches, pad), lab to flight: <= 0.05 deg in band")
    for v, lab, ls in ((22.5, "22.5 deg: 'usually accepted' (Jacobs §3.3, after Makhija 2024)", "-"),
                       (10, "10 deg: the NF2FF target in Phase_Coherence_Schemes.md", "--"),
                       (np.degrees(3e-4), "0.017 deg = 3e-4 rad: 'a few hundredths of a percent', per sample", ":")):
        ax.axhline(v, color=INK, lw=1.3, ls=ls)
        ax.text(10.5, v * 1.12, lab, fontsize=8.5)
    for (lo, hi, lab), y in zip([(10, 350, "A 10-350"), (200, 1100, "B 200-1100"), (900, 1875, "C 900-1875"),
                                 (200, 1875, "D 200-1875")], [9000, 4500, 9000, 2200]):
        ax.plot([lo, hi], [y, y], color=INK2, lw=5, solid_capstyle="butt")
        ax.text(np.sqrt(lo * hi), y * 1.25, "throw " + lab + " MHz", ha="center", fontsize=8.5, color=INK2)
    ax.set_xlim(10, 1900)
    ax.set_ylim(5e-3, 3e4)
    ax.set_xlabel("frequency (MHz)")
    ax.set_ylabel("phase error (deg)")
    ax.set_title("Timing and position errors as phase, against the paper's and our own criteria", loc="left")
    ax.legend(loc="upper left", bbox_to_anchor=(0.0, 0.79), fontsize=8.8, facecolor=SURF, framealpha=1, frameon=True,
              edgecolor=SURF)
    fig.tight_layout()
    fig.savefig(os.path.join(IMG, "jacobs_phase_budget.png"), dpi=130)
    plt.close(fig)


def main():
    curves = {}
    out = {"cosmology": cosmology(), "chains": chains_by_delay(curves), "impulse": impulse_tails(),
           "duty_cycle": duty_cycle(curves)}
    os.makedirs(os.path.dirname(OUT_JSON), exist_ok=True)
    json.dump(out, open(OUT_JSON, "w"), indent=1)
    if "--no-plots" not in sys.argv:
        figures(curves)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
