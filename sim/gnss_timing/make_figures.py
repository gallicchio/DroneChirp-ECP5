#!/usr/bin/env python3
"""make_figures.py - the figures of docs/gnss_timing/GATEWARE.md from sim/gnss_timing/out/.

Run sim_onebit_gnss.py and budget_gnss_timing.py first.
"""
import os
import sys
import json
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy import signal

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import onebit_ddc as dd                      # noqa: E402

OUT = os.path.join(HERE, "out")
IMG = os.path.join(HERE, "..", "..", "docs", "images", "gnss_timing")
os.makedirs(IMG, exist_ok=True)

# reference palette (light mode), categorical slots in fixed order
S = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948"]
SURF, INK, INK2, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3de"
plt.rcParams.update({
    "figure.facecolor": SURF, "axes.facecolor": SURF, "savefig.facecolor": SURF,
    "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2, "ytick.color": INK2,
    "text.color": INK, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6,
    "axes.spines.top": False, "axes.spines.right": False, "font.size": 9.5,
    "axes.titlesize": 10.5, "axes.titleweight": "bold", "legend.frameon": False,
    "lines.linewidth": 2.0,
})


def save(fig, name):
    p = os.path.join(IMG, name)
    fig.savefig(p, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("wrote", p)


def fig_raw_spectrum():
    fig, axs = plt.subplots(2, 1, figsize=(8.8, 6.4), sharex=True)
    panels = (("rawspec_L1g.npz", "l1group", "(a) the L1-group lane (FRONTEND.md: four SAWs, 1559-1606 MHz)",
               ((1559, 1606),)),
              ("rawspec_tri.npz", "tri", "(b) a tri-band lane (rev B, Appendix A)",
               ((1164, 1191), (1215, 1254), (1559, 1610))))
    for ax, (fn, plan, title, bands) in zip(axs, panels):
        z = np.load(os.path.join(OUT, fn))
        f, S1, Sa = z["f"] / 1e6, z["S1"], z["Sa"]
        sel = (f > 1565) & (f < 1600)
        a = 10 * np.log10(Sa / np.median(Sa[sel]))
        b = 10 * np.log10(S1 / np.median(S1[sel]))
        k = 8
        n = len(f) // k * k
        fs, a, b = f[:n].reshape(-1, k).mean(1), a[:n].reshape(-1, k).mean(1), b[:n].reshape(-1, k).mean(1)
        for lo, hi in bands:
            ax.axvspan(lo, hi, color="#eceae4", lw=0, zorder=0)
        ax.plot(fs, a, color=S[0], lw=1.1, label="analog input (front-end model)")
        ax.plot(fs, b, color=S[1], lw=1.1, label="after the one-bit sampler")
        chs = dd.channel_plan(plan)
        offs = {"L1": (0, 4.5), "B1I": (-60, -6), "G1": (52, -6), "L5": (-22, 4.5), "L2C": (26, 4.5)}
        for ch in chs:
            ax.axvline(ch.f_c / 1e6, color=INK2, lw=0.7, ls=(0, (2, 2)))
            dx, yy = offs[ch.name]
            ax.text(ch.f_c / 1e6 + dx, yy, ch.name, ha="center", va="bottom", fontsize=8.2, color=INK2)
        for fa in (1387.92, 1200.42, 1012.92):
            ax.plot([fa], [-40], marker="v", ms=5, color=INK2)
        ax.set_ylim(-62, 10)
        ax.set_ylabel("density (dB, L1 = 0)")
        ax.set_title(title, loc="left", fontsize=9.8)
    axs[0].annotate("the L1 channel's stage-1 alias points (1575.42 - 187.5 k MHz, -74 dB and beyond)",
                    xy=(1387.9, -40), xytext=(150, -55), fontsize=8, color=INK2,
                    arrowprops=dict(arrowstyle="-", color=INK2, lw=0.6))
    axs[0].legend(loc="upper left", fontsize=8.2)
    axs[1].set_xlim(0, 1875)
    axs[1].set_xlabel("frequency (MHz), first Nyquist zone of 3.75 GS/s")
    fig.suptitle("One-bit sampling at 3.75 GS/s: the bands survive, the limiter's products fill the rest",
                 fontsize=10.5, fontweight="bold", y=1.0)
    fig.tight_layout()
    save(fig, "raw_onebit_spectrum.png")


def fig_ddc_spectra():
    fig, axs = plt.subplots(1, 3, figsize=(10.5, 3.3), sharey=True)
    for ax, ch in zip(axs, dd.channel_plan("l1group")):
        series = []
        for nm, lab, col in (("float", "unquantized input", S[0]), ("1bit", "one-bit", S[1]),
                             ("2bit", "one-bit, 2-bit output", S[2])):
            p = os.path.join(OUT, f"spec_l1group_{ch.name}_{nm}.npy")
            if not os.path.exists(p):
                continue
            y = np.load(p)
            f, P = signal.welch(y, fs=ch.fs_out, nperseg=2048, return_onesided=False, scaling="density",
                                detrend=False)
            o = np.argsort(f)
            f, P = f[o] / 1e6, P[o]
            ref = np.median(P[np.abs(f) < 0.5 * ch.pass_hz / 1e6])
            series.append((f, 10 * np.log10(P / ref), lab, col))
        for f, P, lab, col in series:
            ax.plot(f, P, color=col, lw=1.1, label=lab)
        ax.axvspan(-ch.pass_hz / 1e6, ch.pass_hz / 1e6, color="#eceae4", lw=0, zorder=0)
        ax.set_title(f"{ch.name}: {ch.fs_out/1e6:g} MS/s around {ch.f_c/1e6:.2f} MHz", fontsize=9.5)
        ax.set_xlabel("baseband frequency (MHz)")
        ax.set_xlim(-ch.fs_out / 2e6, ch.fs_out / 2e6)
        ax.set_ylim(-45, 32)
    axs[0].set_ylabel("density (dB, pass band = 0)")
    axs[0].legend(loc="lower center", fontsize=7.8)
    axs[1].annotate("65 dB-Hz test tone", xy=(0.70, 27), xytext=(-2.6, 26), fontsize=8, color=INK2,
                    arrowprops=dict(arrowstyle="-", color=INK2, lw=0.6))
    fig.suptitle("Decimated spectra of the L1-group channels: shading = pass band; the three curves nearly coincide",
                 fontsize=10.5, fontweight="bold", y=1.02)
    save(fig, "ddc_output_spectra.png")


def fig_interference():
    r = json.load(open(os.path.join(OUT, "results_l1group.json")))["interference"]
    fig, axs = plt.subplots(1, 3, figsize=(10.5, 3.4), sharey=True)
    for ax, chn in zip(axs, ("L1", "B1I", "G1")):
        def pick(case, key):
            rows = sorted([x for x in r if x["case"] == case and x["ch"] == chn], key=lambda x: x["inr_db"])
            return [x["inr_db"] for x in rows], [x[key] for x in rows]
        ser = [("CW at 1590 MHz", "cw1590", "loss", S[0]),
               ("TX leakage, notched pattern A", "tx_leak_A", "loss", S[1]),
               ("TX leakage, un-notched", "tx_leak_prbs", "loss", S[2]),
               ("un-notched, canceller on", "tx_leak_prbs", "loss_cancelled", S[3])]
        for lab, case, key, col in ser:
            x, y = pick(case, key)
            ax.plot(x, y, color=col, marker="o", ms=4, label=lab)
        ax.set_title(f"{chn} channel")
        ax.set_yscale("symlog", linthresh=1.0)
        ax.set_yticks([0, 0.5, 1, 2, 5, 10])
        ax.set_yticklabels(["0", "0.5", "1", "2", "5", "10"])
        ax.set_ylim(0, 16)
    axs[0].set_ylabel("C/N0 loss (dB), one-bit loss included")
    axs[2].legend(loc="upper left", fontsize=7.8)
    fig.supxlabel("interference power / noise power at the comparator (dB)", fontsize=9.5, y=-0.02)
    fig.suptitle("The one-bit sampler against interference: keep it 10 dB under the noise, or cancel it if it is the TX's own",
                 fontsize=10.5, fontweight="bold", y=1.02)
    save(fig, "interference_loss.png")


def fig_acquisition():
    z = np.load(os.path.join(OUT, "acq_prn7_l1group.npz"))
    fig, ax = plt.subplots(figsize=(7.5, 3.2))
    names = [("float", "unquantized input", S[0]), ("1bit", "one-bit", S[1]), ("1bit+2bit", "one-bit, 2-bit output", S[2])]
    ip = int(np.argmax(z["float"]))
    n = len(z["float"])
    idx = (np.arange(-60, 61) + ip) % n
    for k, lab, col in names:
        ax.plot(np.arange(-60, 61) / 6.11, 10 * np.log10(z[k][idx]), color=col, lw=1.6, label=lab)
    ax.set_xlabel("code phase from the peak (chips)")
    ax.set_ylabel("correlation / noise floor (dB)")
    ax.set_title("GPS PRN 7 at 45 dB-Hz on the L1 channel: 1 ms coherent x 11 non-coherent")
    ax.legend(loc="upper right", fontsize=8)
    save(fig, "acquisition_prn7.png")


def fig_budget():
    b = json.load(open(os.path.join(OUT, "budget.json")))
    prec = b["precision"]
    rtk = b["rtk"]
    items = [
        ("carrier thermal noise, 25 satellites", 0.7, 0),
        ("GNSS clock, L1 group, one lane (25 sats, 7 mm multipath)", prec[0][2], 0),
        ("GNSS clock, both lanes averaged", prec[1][2], 0),
        ("GNSS clock, poor sky (10 sats, 10 mm)", prec[3][2], 0),
        ("all terms of FRONTEND.md 4.2, RSS, smoothed", 11.8, 1),
        ("all terms of FRONTEND.md 4.2, worst-case sum", 30.0, 1),
        ("RTK error in the clock estimate alone (1.8 cm up)", rtk[0][1], 2),
        ("RTK error in the arrival time at the telescope, overhead", rtk[0][2], 2),
        ("RTK error in the arrival time, 60 deg off zenith", rtk[2][2], 2),
    ]
    fig, ax = plt.subplots(figsize=(8.6, 3.9))
    y = np.arange(len(items))[::-1]
    cols = [S[c] for c in (0, 0, 0, 0, 2, 2, 1, 1, 1)]
    ax.barh(y, [v for _, v, _ in items], color=[S[c] for _, _, c in [(0, 0, k) for k in (0, 0, 0, 0, 2, 2, 1, 1, 1)]],
            height=0.55)
    for yi, (lab, v, _) in zip(y, items):
        ax.text(v + 0.8, yi, f"{v:.0f} ps", va="center", fontsize=8.5, color=INK)
    ax.set_yticks(y)
    ax.set_yticklabels([lab for lab, _, _ in items], fontsize=8.3)
    ax.axvspan(33, 67, color="#eceae4", lw=0, zorder=0)
    ax.text(50, len(items) - 0.4, "the RTK position\nerror itself, 33-67 ps", ha="center", va="top", fontsize=8,
            color=INK2)
    ax.set_xlim(0, 75)
    ax.set_axisbelow(True)
    ax.set_xlabel("1-sigma timing error (ps), drone chirp clock against the ground ADC clock")
    ax.set_title("Timing budget: the clock measurement sits under the RTK error it has to beat")
    ax.grid(axis="y", visible=False)
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(color=S[0], label="this document's GNSS clock terms"),
                       Patch(color=S[2], label="with every term (FRONTEND.md)"),
                       Patch(color=S[1], label="RTK position error, projected")],
              loc="lower right", fontsize=7.8)
    save(fig, "timing_budget.png")


if __name__ == "__main__":
    fig_raw_spectrum()
    fig_ddc_spectra()
    fig_interference()
    fig_acquisition()
    fig_budget()
