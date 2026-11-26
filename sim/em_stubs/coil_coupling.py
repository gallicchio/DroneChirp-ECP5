#!/usr/bin/env python3
"""Magnetic coupling of the stub section's 0402 wire-wound inductors (Murata LQW15AN): to each other (coaxial, 2.0 mm
apart on the line) and to the first millimetre of the stub root beside each, by Neumann's integral over filament
helices, with In1 as a perfect image plane (an image current reverses its horizontal components).

The winding: LQW15AN is 1.0 x 0.5 x 0.5 mm with 0.2 mm terminations (datasheets/lqw15an_8zd.pdf, page 8); the
winding is taken as a helix of radius 0.19 mm (on a ~0.38 mm core) over the middle 0.55 mm, its axis along the line
0.25 mm above the part's underside, the part standing on 35 um copper over 0.2104 mm prepreg: 0.50 mm above In1.

The coupling coefficient k = M / L of two such helices does not depend on the number of turns (M and L both go as
N^2), only on their shape and spacing; the mutual inductance is then k times the data sheet's L.  The radius and length
are estimates (Murata does not publish the winding): k goes roughly as the radius to the fourth over the spacing
cubed, so a 20 % error in the radius is about a factor 2 in k.

    ~/.local/micromamba/envs/em/bin/python sim/em_stubs/coil_coupling.py
"""
import numpy as np

MU0 = 4e-7 * np.pi
A, LEN, WIRE = 0.19e-3, 0.55e-3, 0.025e-3          # helix radius, length, wire radius (m)
Z_AXIS = (0.2104 + 0.035 + 0.25) * 1e-3          # the axis's height above In1
PITCH = 2.0e-3                                   # inductor centre to centre
H_STUB = (0.2104 + 0.0175) * 1e-3                # the stub's mid-copper height
TURNS = 4                                        # any: k does not depend on it


def helix(xc, turns=TURNS, n=100):
    """The winding at xc as `turns` closed circular loops spread along its length (the helix's solenoid part: its net
    current along the axis is the line's own current path, which the EM model of the line already carries; as a
    straight wire it would add a 1/d coupling between collinear coils that belongs to the line, not the coils)."""
    t = np.linspace(0, 2 * np.pi, n + 1)
    loops = []
    for xk in np.linspace(xc - LEN / 2, xc + LEN / 2, int(round(turns)) + 1)[:-1] + LEN / (2 * round(turns)):
        loops.append(np.stack([np.full_like(t, xk), A * np.sin(t), Z_AXIS + A * np.cos(t)], 1))
    return loops


def segs(p):
    if isinstance(p, list):
        ms, ds = zip(*(segs(q) for q in p))
        return np.concatenate(ms), np.concatenate(ds)
    return (p[1:] + p[:-1]) / 2, p[1:] - p[:-1]


def mirror(p):
    if isinstance(p, list):
        return [mirror(q) for q in p]
    q = p.copy()
    q[:, 2] *= -1
    return q


def neumann(p1, p2, r_min=0.0, plane=True):
    """Mutual (partial) inductance of two filament paths, with path 2's image in In1 if plane: the mirrored path's
    elements are (dx, dy, -dz); a PEC's image current is (-dx, -dy, +dz), the negative of that."""
    m1, d1 = segs(p1)
    out = 0.0
    for q, sgn in ((p2, 1.0), (mirror(p2), -1.0)) if plane else ((p2, 1.0),):
        m2, d2 = segs(q)
        r = np.sqrt(np.linalg.norm(m1[:, None, :] - m2[None, :, :], axis=2) ** 2 + r_min ** 2)
        out += sgn * MU0 / (4 * np.pi) * np.sum((d1 @ d2.T) / r)
    return out


def stub_root(xs, length=1.0e-3, n=60):
    """The first `length` of a stub root at x = xs, from the line's edge outward (+y), at mid-copper height."""
    y = np.linspace(0.145e-3, 0.145e-3 + length, n + 1)
    return np.stack([np.full_like(y, xs), y, np.full_like(y, H_STUB)], 1)


def main():
    c0 = helix(0.0)
    l_free = neumann(c0, c0, WIRE, plane=False)
    l_img = neumann(c0, c0, WIRE)
    print("winding, radius %.2f mm over %.2f mm, %d turns: %.3f nH alone, %.3f nH over In1"
          % (A * 1e3, LEN * 1e3, TURNS, l_free * 1e9, l_img * 1e9))
    out = {}
    for name, d in (("neighbours (2 mm)", PITCH), ("next but one (4 mm)", 2 * PITCH)):
        c1 = helix(d)
        k = neumann(c0, c1) / l_img
        out[name] = k
        print("%-20s coaxial: k %+.5f over In1 (free space %+.5f); with 2.2 nH, M = %.4f nH"
              % (name, k, neumann(c0, c1, plane=False) / l_free, abs(k) * 2.2))
    m_root = neumann(c0, stub_root(PITCH / 2)) / l_img * 2.2e-9
    out["m_root"] = m_root
    print("a 2.2 nH coil to the first 1 mm of the stub root beside it (1.0 mm from its centre): M %.4f nH" % (m_root * 1e9))
    print("  against that millimetre's own inductance, about %.2f nH (53 ohm, er_eff 3.4)" % (53 * np.sqrt(3.4) / 299792458 * 1e-3 * 1e9))
    return out


def effect(k, m_root):
    """What the couplings do to filters_bank.py's section: each inductor's L raised by k per neighbour (the neighbours'
    currents run the same way through the pass band, so their mutuals add); and m_root as a series inductance in each
    stub's root (at a notch the stub takes the upstream inductor's current, so the coupled voltage is j w M I there)."""
    import os
    import sys
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
    import filters_bank as FB
    import rfparts as rp
    f = np.arange(0.01e9, 9e9 + 1, 2e6)
    db = lambda x: 20 * np.log10(np.abs(x))

    def section(parts=None, root_l=0.0):
        parts = parts or FB.STUB_PARTS
        w = 2 * np.pi * f
        er = FB.hb.ER_EFF
        seg = (FB.STUB_PITCH_MM - FB.L0402_PAD_PITCH_MM) / 2
        beta = 2 * np.pi * f * np.sqrt(er) / 299792458.0
        ind = lambda e: rp.series(rp.Inductor(e["value"], e["srf"], e["q"]).z(f))
        m = [rp.shunt(1j * w * FB.C_PAD1), ind(parts[0])]
        for i, fs in enumerate(FB.STUB_F):
            zs = -1j * FB.hb.STUB_Z / np.tan(beta * FB.hb.stub_len(fs)) + 1j * w * root_l
            m += [FB.cpwg(f, seg), rp.shunt(1 / zs + 1j * w * FB.C_NODE), FB.cpwg(f, seg), ind(parts[i + 1])]
        m.append(rp.shunt(1j * w * FB.C_PAD1))
        return rp.s_params(rp.cascade(*m), 50.0)

    def report(name, s):
        s11, s21 = s[0], s[1]
        from scipy.signal import find_peaks
        sel = (f > 3.5e9) & (f < 8.5e9)
        pk, _ = find_peaks(-db(s21[sel]), prominence=3)
        w1 = lambda lo, hi: db(s21[(f >= lo) & (f <= hi)]).max()
        print("  %-38s S21 1/1.875 GHz %.3f/%.3f dB, S11 1.875 GHz %.1f dB, worst 4.3-5.7 %.1f, 6.5-8 %.1f dB, notches %s"
              % (name, np.interp(1e9, f, db(s21)), np.interp(1.875e9, f, db(s21)), np.interp(1.875e9, f, db(s11)),
                 w1(4.3e9, 5.7e9), w1(6.5e9, 8e9), ", ".join("%.3f" % (f[sel][p] / 1e9) for p in pk)))
    print("effect on filters_bank.py's section:")
    report("as modelled", section())
    up = [dict(e, value=e["value"] * (1 + k * (1 if i in (0, 4) else 2))) for i, e in enumerate(FB.STUB_PARTS)]
    report("L raised by the neighbours' mutuals", section(up))
    report("and %.4f nH in each stub root" % (m_root * 1e9), section(up, m_root))


if __name__ == "__main__":
    r = main()
    effect(r["neighbours (2 mm)"], r["m_root"])
