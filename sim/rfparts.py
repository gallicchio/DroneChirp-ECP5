#!/usr/bin/env python3
"""rfparts.py - circuit models of the chip parts the RF path is built from, and ABCD cascades.

Everything here is in plain numpy: two-port ABCD matrices on a frequency grid, cascaded and
converted to S-parameters in a 50 ohm system (Pozar, ch. 4).  The parts are modelled from their
data sheets' numbers, not from vendor S-parameter files (which are not downloaded):

  inductor  L in series with R(f) = 2 pi f L / Q(f), all across a parallel C that resonates with
            L at the data sheet's minimum self-resonant frequency; Q(f) from a few data-sheet
            points, interpolated in log-log
  capacitor C in series with its mounted ESL (0402: 0.30 nH, 0603: 0.45 nH, pads and via
            included, CLAUDE_PCB.md section 14) and ESR from tan(delta) of C0G (1e-3)
  resistor  R in series with 0.4 nH, across 0.03 pF

Used by filters.py and the attenuator and coupler studies.
"""
import numpy as np

Z0 = 50.0


def series(z):
    """ABCD of a series impedance, z an array over frequency."""
    one = np.ones_like(z)
    zero = np.zeros_like(z)
    return np.array([[one, z], [zero, one]])


def shunt(y):
    """ABCD of a shunt admittance."""
    one = np.ones_like(y)
    zero = np.zeros_like(y)
    return np.array([[one, zero], [y, one]])


def cascade(*ms):
    out = ms[0]
    for m in ms[1:]:
        out = np.einsum("ijf,jkf->ikf", out, m)
    return out


def s_params(m, z0=Z0):
    """S11, S21, S12, S22 of an ABCD on a frequency grid (equal real reference impedances)."""
    a, b, c, d = m[0, 0], m[0, 1], m[1, 0], m[1, 1]
    den = a + b / z0 + c * z0 + d
    s11 = (a + b / z0 - c * z0 - d) / den
    s21 = 2.0 / den
    s12 = 2.0 * (a * d - b * c) / den
    s22 = (-a + b / z0 - c * z0 + d) / den
    return s11, s21, s12, s22


def tline(f, z, length_m, eps_eff, loss_db_per_m_at_1ghz=0.0):
    """ABCD of a uniform line: impedance z, physical length, effective permittivity."""
    beta = 2 * np.pi * f * np.sqrt(eps_eff) / 299792458.0
    alpha = loss_db_per_m_at_1ghz / 8.686 * np.sqrt(np.maximum(f, 1.0) / 1e9)
    g = (alpha + 1j * beta) * length_m
    ch, sh = np.cosh(g), np.sinh(g)
    return np.array([[ch, z * sh], [sh / z, ch]])


class Inductor:
    """A chip inductor: nominal L (H), self-resonance (Hz), Q at reference frequencies."""

    def __init__(self, l, srf, q_points, name=""):
        self.l = l
        self.srf = srf
        self.q_points = sorted(q_points)      # [(f, Q), ...]
        self.name = name
        self.cp = 1.0 / ((2 * np.pi * srf) ** 2 * l)

    def q(self, f):
        fs = np.log([p[0] for p in self.q_points])
        qs = np.log([p[1] for p in self.q_points])
        return np.exp(np.interp(np.log(np.maximum(f, 1.0)), fs, qs))

    def z(self, f, scale=1.0):
        l = self.l * scale
        w = 2 * np.pi * f
        zl = 1j * w * l + w * l / self.q(f)
        return 1.0 / (1.0 / zl + 1j * w * self.cp)


class Capacitor:
    def __init__(self, c, esl=0.30e-9, tand=1e-3, name=""):
        self.c = c
        self.esl = esl
        self.tand = tand
        self.name = name

    def z(self, f, scale=1.0):
        w = 2 * np.pi * np.maximum(f, 1.0)
        c = self.c * scale
        return 1.0 / (1j * w * c) + self.tand / (w * c) + 1j * w * self.esl


class Resistor:
    def __init__(self, r, esl=0.4e-9, cp=0.03e-12):
        self.r, self.esl, self.cp = r, esl, cp

    def z(self, f, scale=1.0):
        w = 2 * np.pi * np.maximum(f, 1.0)
        zs = self.r * scale + 1j * w * self.esl
        return 1.0 / (1.0 / zs + 1j * w * self.cp)


def ideal_l(l):
    return lambda f, scale=1.0: 1j * 2 * np.pi * f * l * scale


def ideal_c(c):
    return lambda f, scale=1.0: 1.0 / (1j * 2 * np.pi * np.maximum(f, 1.0) * c * scale)


def db(x):
    return 20 * np.log10(np.maximum(np.abs(x), 1e-15))
