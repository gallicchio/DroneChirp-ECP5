#!/usr/bin/env python3
"""notch_model.py - the GNSS notch parts of sim/notch_parts as 2-ports, from their digitised data-sheet curves.

The parts have no S-parameters; the curves were digitised to CSV, magnitude only. Each part is modelled as follows:
- **S21:** the digitised |S21| on a dense grid, given the minimum phase that magnitude implies (the real cepstrum's
  folding), so the group delay round the notch is realistic.
- **S11 = S22:** the N016MD9S's digitised return loss. The B8666's extractor path is absorptive and has no published
  S11, so it is taken matched at 16 dB return loss. The phase of a reflection is unknown: 0 deg nominal, uniform over
  +-180 deg in the Monte Carlo.
- **Outside the digitised range:** the B8666 below 250 MHz is held at its 250 MHz attenuation, and above 6 GHz at
  6 GHz's. The N016MD9S below 800 MHz is held at 0.22 dB and RL 17.8 dB, and above 1950 MHz at 0.5 dB and 15.6 dB.
  The data sheet shows it passing to 3 GHz.
- **Temperature:** the B8666 at -30 ppm/C, a typical LiTaO3 SAW (not published). At the zone's 65 C it sits 1.9 MHz
  lower than at 25 C, where it was measured. The N016MD9S is ceramic and taken as temperature stable (0 ppm/C).
- **Monte Carlo:**
  - each part's frequency moves by its tolerance: B8666 +-1 MHz, N016MD9S +-3 MHz (assumed; neither is published);
  - its notch depth moves +-1.5 dB, the coordinator's "datasheet-typical" spread for the unknown interaction with the
    ladder, scaled in where the attenuation passes 3 dB;
  - its reflections' phase is drawn over +-180 deg.
"""
import csv
import math
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
DIR = os.path.join(HERE, "notch_parts")
T_MEAS = 25.0
T_ZONE = 65.0
PARTS = {
    "B8666": dict(csv=os.path.join(DIR, "rf360_B8666_extractor", "B8666_ANT-CELL_S21_digitised.csv"), tcf_ppm=-30.0,
                  tol_mhz=1.0, rl_db=16.0, s11_col=None),
    "N016MD9S": dict(csv=os.path.join(DIR, "knowles_N016MD9S", "N016MD9S_S21_S11_digitised.csv"), tcf_ppm=0.0,
                     tol_mhz=3.0, rl_db=None, s11_col="s11_rl_dB"),
}
DEPTH_DB = 1.5
_CACHE = {}


def _read(name):
    p = PARTS[name]
    rows = [r for r in csv.reader(l for l in open(p["csv"]) if not l.startswith("#"))]
    head, rows = rows[0], rows[1:]
    col = {h: i for i, h in enumerate(head)}
    f = np.array([float(r[col["f_MHz"]]) for r in rows]) * 1e6
    if "s21_loss_dB" in col:
        att = np.array([float(r[col["s21_loss_dB"]]) for r in rows])
    else:
        att = np.array([(float(r[col["att_min_dB"]]) + float(r[col["att_max_dB"]])) / 2 for r in rows])
    rl = np.array([float(r[col[p["s11_col"]]]) for r in rows]) if p["s11_col"] else None
    o = np.argsort(f)
    f, att = f[o], att[o]
    if rl is not None:
        rl = rl[o]
    keep = np.concatenate([[True], np.diff(f) > 0])
    return f[keep], att[keep], (rl[keep] if rl is not None else None)


def _build(name):
    """The part's S21 (minimum phase) and |S11| on a uniform grid 0-12 GHz at 25 C."""
    if name in _CACHE:
        return _CACHE[name]
    f, att, rl = _read(name)
    if name == "N016MD9S":
        f = np.concatenate([[0.0], f, [3.0e9]])
        att = np.concatenate([[0.22], att, [0.5]])
        rl = np.concatenate([[17.8], rl, [15.6]])
    else:
        f = np.concatenate([[0.0], f])
        att = np.concatenate([[att[0]], att])
    N = 1 << 15
    fs = 24e9
    grid = np.arange(N // 2 + 1) * fs / N                  # 0-12 GHz, 0.73 MHz steps
    a = np.interp(grid, f, att)
    logm = -a / 20 * math.log(10)
    full = np.concatenate([logm, logm[-2:0:-1]])
    c = np.fft.ifft(full).real
    fold = np.zeros(N)
    fold[0] = c[0]
    fold[1:N // 2] = 2 * c[1:N // 2]
    fold[N // 2] = c[N // 2]
    hmin = np.exp(np.fft.fft(fold))[:N // 2 + 1]
    s11 = 10 ** (-np.interp(grid, f, rl) / 20) if rl is not None else np.full(len(grid), 10 ** (-PARTS[name]["rl_db"] / 20))
    _CACHE[name] = (grid, hmin, s11, a)
    return _CACHE[name]


def s_params(name, f, T=T_ZONE, df_mhz=0.0, depth_db=0.0, refl_deg=0.0):
    """S21 and S11 (= S22) of a part at f, at temperature T, moved by df_mhz, its notch deepened by depth_db (scaled in
    above 3 dB of attenuation), its reflections turned by refl_deg."""
    grid, hmin, s11, att = _build(name)
    p = PARTS[name]
    shift = p["tcf_ppm"] * 1e-6 * (T - T_MEAS)                  # the response moves with frequency by this fraction
    fq = f / (1 + shift) - df_mhz * 1e6
    s21 = np.interp(fq, grid, hmin.real) + 1j * np.interp(fq, grid, hmin.imag)
    if depth_db:
        a = np.interp(fq, grid, att)
        s21 = s21 * 10 ** (-depth_db * np.clip((a - 3.0) / 10.0, 0, 1) / 20)
    r = np.interp(fq, grid, s11) * np.exp(1j * math.radians(refl_deg))
    # keep it passive: |S11|^2 + |S21|^2 <= 1
    k = np.maximum(1.0, np.sqrt(np.abs(r) ** 2 + np.abs(s21) ** 2))
    return s21 / k, r / k


def abcd(names, f, pv=None, T=0.0):
    """ABCD of the parts in series (names in order), for path_model.Channel.pieces: pv may carry each part's draws
    as pv["_notch"][name] = dict(df=MHz, depth=dB, refl=deg); T is the zone's offset from its 65 C."""
    import rfparts as rp
    import filters_bank as FB
    ms = []
    for n in names:
        d = (pv or {}).get("_notch", {}).get(n, {})
        s21, s11 = s_params(n, f, T_ZONE + T, d.get("df", 0.0), d.get("depth", 0.0), d.get("refl", 0.0))
        ms.append(FB.s_to_abcd(s11, s21, s21, s11))
    return rp.cascade(*ms)


def draw(rng, names):
    return {n: dict(df=rng.uniform(-1, 1) * PARTS[n]["tol_mhz"], depth=rng.uniform(-DEPTH_DB, DEPTH_DB),
                    refl=rng.uniform(-180, 180)) for n in names}


if __name__ == "__main__":
    f = np.array([600, 1000, 1400, 1420.4, 1450, 1500, 1559, 1575.42, 1590, 1610, 1700, 1750, 1950, 2500]) * 1e6
    for n in PARTS:
        s21, s11 = s_params(n, f)
        print(n, " ".join("%.0f:%.1f" % (a / 1e6, 20 * np.log10(abs(b))) for a, b in zip(f, s21)))
