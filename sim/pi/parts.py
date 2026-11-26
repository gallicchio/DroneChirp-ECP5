"""parts.py - the lumped parts of the PDN models: capacitors, regulators, ferrites, shunts.

Capacitors: Samsung's own characterisation (weblib.samsungsem.com, the fitted parts' Precise series-thru s2p files and
EC data sheets, datasheets/caps/raw/), reduced to C, ESR at SRF and ESL (from the SRF); mounting is separate (pdn.py).
The small-signal C at 0 V is 74-87 % of nominal (Samsung, 1 kHz); DC bias from Samsung's curves.  The FH 100 pF C0G
uses Samsung's CL05C101JB5NNN (and Murata GRM1555C1H101JA01's ESL, the larger, 0.37 nH).

    value   part               C(0 V)    C(V) % of C(0 V) at 0/1.2/2.5/3.3/5 V    SRF       ESR(SRF)  ESL
    100nF   CL05B104KO5NNNC    87.2 nF   100/100/98.2/96.1/90.5                   32.8 MHz  23.3 mohm 0.29 nH
    1uF     CL05A105KA5NQNC    0.838 uF  100/95.8/82.4/72.9/55.2                  9.56 MHz  10.5      0.36
    10uF    CL10A106MA8NRNC    7.54 uF   100/94.2/77.4/66.0/47.2                  2.30 MHz  4.4       0.67
    22uF    CL21A226MAQNNNE    16.5 uF   100/96.8/79.3/67.7/48.7                  1.53 MHz  3.9       0.70
    4.7uF   CL10A475KO8NNNC    3.46 uF   100/94.4/79.8/69.6/50.1                  3.88 MHz  6.6       0.55
    100pF   0402CG101J500NT    101 pF    flat (C0G)                               0.82-0.99 GHz 0.13-0.16 ohm 0.37
"""
import numpy as np

BIAS_V = np.array([0.0, 1.2, 2.5, 3.3, 5.0])
CAPS = {
    # value: (C at 0 V, bias % at BIAS_V, ESR at SRF, ESL, dissipation factor for the low-frequency ESR rise, part)
    "100nF": (87.2e-9, [100, 100, 98.2, 96.1, 90.5], 0.0233, 0.29e-9, 0.05, "CL05B104KO5NNNC"),
    "1uF": (0.838e-6, [100, 95.8, 82.4, 72.9, 55.2], 0.0105, 0.36e-9, 0.05, "CL05A105KA5NQNC"),
    "10uF": (7.54e-6, [100, 94.2, 77.4, 66.0, 47.2], 0.0044, 0.67e-9, 0.05, "CL10A106MA8NRNC"),
    "22uF": (16.5e-6, [100, 96.8, 79.3, 67.7, 48.7], 0.0039, 0.70e-9, 0.05, "CL21A226MAQNNNE"),
    "4.7uF": (3.46e-6, [100, 94.4, 79.8, 69.6, 50.1], 0.0066, 0.55e-9, 0.05, "CL10A475KO8NNNC"),
    "100pF": (101e-12, [100] * 5, 0.15, 0.37e-9, 0.001, "0402CG101J500NT (Samsung CL05C101 / Murata GRM1555C1H101 data)"),
    "10nF": (9.5e-9, [100, 99, 97, 95, 90], 0.08, 0.30e-9, 0.03, "CL05B103KB5NNNC (estimated from the 100 nF's family)"),
    "2.2uF": (1.8e-6, [100, 90, 70, 60, 45], 0.008, 0.36e-9, 0.05, "CL05A225MQ5NSNC (estimated)"),
    "470nF": (0.42e-6, [100, 97, 88, 80, 65], 0.012, 0.33e-9, 0.05, "GRM155R71C474KE01D (estimated)"),
    "33pF": (33e-12, [100] * 5, 0.25, 0.37e-9, 0.001, "0402CG330J500NT (C0G, estimated)"),
}


def cap_value(value):
    """'100nF' from a footprint value such as '100nF', '100nF C0G', 'C 100nF'."""
    v = value.replace("C ", "").split()[0] if value else ""
    return v if v in CAPS else None


S2P = {"100nF": "CL05B104KO5NNN", "1uF": "CL05A105KA5NQN", "10uF": "CL10A106MA8NRN", "22uF": "CL21A226MAQNNN",
       "4.7uF": "CL10A475KO8NNN", "100pF": "CL05C101JB5NNN"}
_S2P_CACHE = {}


def _s2p_z(value):
    """The vendor's series-thru Z(f) (Z = 100 (1 - S21) / S21), or None if the file is not vendored."""
    import os
    if value in _S2P_CACHE:
        return _S2P_CACHE[value]
    out = None
    if value in S2P:
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        p = os.path.join(root, "datasheets", "caps", "raw", "samsung", "s2p_precise_series",
                         "%s_Series_Precise_DC0V_25degC.s2p" % S2P[value])
        if os.path.exists(p):
            import skrf
            n = skrf.Network(p)
            s21 = n.s[:, 1, 0]
            out = (n.f, 100.0 * (1 - s21) / s21)
    _S2P_CACHE[value] = out
    return out


def cap_z(value, f, vbias):
    """A capacitor's impedance (body only) at its DC bias: the vendor's Z(f) with its capacitive part rescaled for the
    bias, or the RLC of the table where no file is vendored.  -> (Z, C at bias)."""
    C0, pct, esr, esl, df, _ = CAPS[value]
    k = np.interp(vbias, BIAS_V, pct) / 100.0
    C = C0 * k
    w = 2 * np.pi * f
    v = _s2p_z(value)
    if v is not None:
        fv, zv = v
        lf = np.log(np.clip(f, fv[0], fv[-1]))
        z = np.interp(lf, np.log(fv), zv.real) + 1j * np.interp(lf, np.log(fv), zv.imag)
        below = f < fv[0]
        z = np.where(below, esr + df / (w * C0) + 1.0 / (1j * w * C0), z)
        return z + (1.0 / (1j * w * C) - 1.0 / (1j * w * C0)), C
    r = esr + df / (w * C)
    return r + 1j * w * esl + 1.0 / (1j * w * C), C


# TPS7A94 output impedance, fitted to its load-transient figures (datasheet 6-25, 6-26: VOUT 3.3 V, COUT 10 uF,
# 100 -> 500 mA and 100 mA -> 1 A at 1 A/us: -12 / -23 mV spikes, about 0.5 us wide, settling to -3 / -5 mV):
# a 30 mohm characteristic impedance against the 10 uF at 3.3 V (6.6 uF) gives 4.5 nH; 2 mohm at DC (load regulation
# 0.03 mV + the NR/SS current's -3.6 nA x R), 6 mohm in the 10-100 kHz settling.  The output capacitors are separate.
def tps7a94_z(f):
    w = 2 * np.pi * f
    r = 0.002 + 0.004 * (f / 5e4) / (1 + f / 5e4)
    zl = 1j * w * 4.5e-9
    return r + zl * 1.0 / (zl + 1.0)          # the loop gives out above a few MHz: at most about 1 ohm open loop


# LP5907: 250 mA LDO, about 1 MHz loop; no output-impedance figure: 10 mohm + 30 nH (a model gap)
def lp5907_z(f):
    w = 2 * np.pi * f
    zl = 1j * w * 30e-9
    return 0.010 + zl * 2.0 / (zl + 2.0)


# A switching or carrier-side source (the Brain-1's 5 V and 3.3 V through J1; unknown): 10 mohm + 3 nH of connector
def carrier_z(f):
    return 0.010 + 1j * 2 * np.pi * f * 3e-9


# 600 ohm at 100 MHz 0603 bead (BLM18KG601SN1-class): DCR 25 mohm, about 1 uH below 30 MHz, 600 ohm peak, 1 pF
def bead600_z(f):
    w = 2 * np.pi * f
    zl = 1j * w * 1.0e-6
    zp = 1.0 / (1.0 / zl + 1.0 / 600.0 + 1j * w * 1e-12)
    return 0.025 + zp


def resistor_z(r, f, esl=0.5e-9):
    return r + 1j * 2 * np.pi * f * esl


# TPS7A94 PSRR, VOUT 3.3 V, 100-250 mA, 0.5 V headroom (datasheet figure 6-3, read off the plot; more headroom is
# better, figure 6-6): dB at Hz.  Used for the carrier's ripple on the LDO inputs.
TPS7A94_PSRR = (np.array([1e2, 1e3, 1e4, 1e5, 3e5, 1e6, 2e6, 5e6, 1e7]),
                np.array([100, 100, 88, 75, 70, 62, 50, 52, 42]))


def psrr_db(f):
    return np.interp(np.log10(f), np.log10(TPS7A94_PSRR[0]), TPS7A94_PSRR[1])


# A buck's closed-loop output impedance, its output capacitors apart: a few mohm and the loop's equivalent inductance
# 1 / ((2 pi fc)^2 Cout) with fc about a tenth of the switching frequency (LM61460 1 MHz, TLV62569 1.5 MHz,
# LM76005 400 kHz) and Cout about 44 uF: 150 nH.  No vendor curve: a model gap.
def buck_z(f):
    return 0.005 + 1j * 2 * np.pi * f * 150e-9


# 120 ohm at 100 MHz bead (the ECP5's SerDes and VCCAUX beads; BLM18-class): DCR 50 mohm, about 0.3 uH low down
def bead120_z(f):
    w = 2 * np.pi * f
    zl = 1j * w * 0.3e-6
    zp = 1.0 / (1.0 / zl + 1.0 / 150.0 + 1j * w * 0.8e-12)
    return 0.05 + zp
