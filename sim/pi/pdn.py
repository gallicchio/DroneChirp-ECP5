#!/usr/bin/env python3
"""pdn.py - each rail's impedance at its loads from 1 kHz to 1 GHz, as laid (SIMULATION_PLAN.md 3.1).

The rail's copper (network.NetModel at h mm: the pours as cells, tracks as lines, vias as barrels) becomes an RLGC
network over ideal ground planes:
  - a pour cell: series R + jwL to its neighbours (the nine-point stencil), L = mu0 h_eff a square, h_eff the parallel
    of its distances to the nearest ground layer above and below at that spot (In1, In3's fill, In4, the outer fills);
    shunt C = eps A (1/d_up + 1/d_dn) and G = wC tan(d);
  - a track: R (skin effect included), L' and C' of a microstrip at its height over the nearest ground;
  - a via segment: inside the rail's own plane cavity, a small spreading term; elsewhere the loop with the nearest
    ground via, (mu0 dz / pi) ln(s / r);
  - each capacitor: the vendor's Z(f) (parts.py) at its DC bias, plus its ground pad's mounting (pad to its nearest
    ground via, as microstrip) -- its power pad's via is in the copper above;
  - the regulator's output impedance at its OUT pins (parts.tps7a94_z), the shunt resistors and ferrites in series;
  - a load is a port: 1 A spread over its power pins' pads; Z11 is the rail's impedance there, Z21 the transfer to the
    other loads.
Ground is ideal: its own spreading and the loads' ground-pin inductance are left out (README: model gaps).

    python3 sim/pi/pdn.py --board pod [--h 0.15] [--only +2V5_CML]   (0.15 mm: every rail joined; 0.3 mm breaks thin links)
"""
import argparse
import json
import math
import os
import sys

import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spla
from scipy.spatial import cKDTree

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import parts as P  # noqa: E402
import stack as S  # noqa: E402
from geom import Board  # noqa: E402
from network import NetModel  # noqa: E402

FREQS = np.logspace(3, 9, 121)


def ms_lc(w, h):
    """Microstrip L' (H/m) and C' (F/m) of a w-wide strip h over a plane (Hammerstad; er from stack.ER)."""
    u = w / h
    if u <= 1:
        z0a = 60 * math.log(8 / u + u / 4)
    else:
        z0a = 120 * math.pi / (u + 1.393 + 0.667 * math.log(u + 1.444))
    ee = (S.ER + 1) / 2 + (S.ER - 1) / 2 / math.sqrt(1 + 12 / u)
    return z0a / S.C0, ee / (S.C0 * z0a)


class PDN:
    def __init__(self, B, case, h=0.15, temp_c=40.0):
        self.B, self.case, self.h = B, case, h
        self.nets = [B.net(n) for n in case["nets"]]
        self.models, self.off = {}, {}
        n = 0
        for net in self.nets:
            m = NetModel(B, net, h=h, temp_c=temp_c)
            self.models[net], self.off[net] = m, n
            n += m.n
        self.n = n
        g = self.g = next(iter(self.models.values())).g
        self.gnd = {l: B.mask(g, "GND", l, tracks=True) for l in S.LAYERS}
        gv = np.array([(x, y) for (x, y, dr, dia, t, b) in B.vias.get("GND", [])])
        self.gtree = cKDTree(gv)
        self._geometry()
        self.parts = []          # (node list a, node list b or None for ground, zfun(f), label)
        self.ports = {}

    # ---- geometry ----------------------------------------------------------------------------------------------
    def _dists(self, li, x, y):
        i, j = self.g.ij(x, y)
        i = min(max(i, 0), self.g.ny - 1)
        j = min(max(j, 0), self.g.nx - 1)
        up = dn = math.inf
        for k in range(li - 1, -1, -1):
            if self.gnd[S.LAYERS[k]][i, j]:
                up = S.gap(S.LAYERS[k], S.LAYERS[li])
                break
        for k in range(li + 1, len(S.LAYERS)):
            if self.gnd[S.LAYERS[k]][i, j]:
                dn = S.gap(S.LAYERS[li], S.LAYERS[k])
                break
        return up, dn

    def _geometry(self):
        A, Bn, R0, L0, RS = [], [], [], [], []           # R(f) = sqrt(R0^2 + (RS sqrt f)^2) + RS' sqrt f; L const
        cap = np.zeros(self.n)
        h = self.h
        mu0 = S.MU0
        for net, m in self.models.items():
            o = self.off[net]
            up = np.empty(m.n)
            dn = np.empty(m.n)
            for k in range(m.n):
                up[k], dn[k] = self._dists(int(m.li[k]), m.x[k], m.y[k])
            with np.errstate(divide="ignore"):
                heff = 1.0 / (1.0 / up + 1.0 / dn)          # mm
            heff = np.where(np.isfinite(heff), heff, 1.0)
            cells = np.arange(m.n) < m.n_cells
            cap[o:o + m.n] += np.where(cells, S.EPS0 * S.ER_LF * (h * 1e-3) ** 2 * (1 / up + 1 / dn) * 1e3, 0.0)
            for k in range(len(m.a)):
                a, b, kind = int(m.a[k]), int(m.b[k]), int(m.kind[k])
                rdc = 1.0 / m.gc[k]
                if kind == 0:
                    wgt = m.gc[k] * S.sheet_r(S.LAYERS[int(m.elayer[k])], m.temp_c)
                    he = 0.5 * (heff[a] + heff[b]) * 1e-3
                    L = mu0 * he / wgt
                    rs = math.sqrt(math.pi * mu0 * S.rho(m.temp_c)) / wgt
                elif kind == 1:
                    li = int(m.elayer[k])
                    xm, ym = 0.5 * (m.x[a] + m.x[b]), 0.5 * (m.y[a] + m.y[b])
                    u, d = self._dists(li, xm, ym)
                    hh = min(u, d)
                    if not math.isfinite(hh):
                        hh = 1.0
                    w = float(m.width[k])
                    lp, cp = ms_lc(w, hh)
                    ln = float(m.length[k]) * 1e-3
                    if math.isfinite(u) and math.isfinite(d):          # between two planes: the far one lowers L
                        lp *= 1.0 / (1.0 + min(u, d) / max(u, d))
                        cp *= 1.0 + min(u, d) / max(u, d)
                    L = lp * ln
                    cap[a + o] += cp * ln / 2
                    cap[b + o] += cp * ln / 2
                    rs = math.sqrt(math.pi * mu0 * S.rho(m.temp_c)) * ln / (w * 1e-3)
                else:
                    l1, l2 = divmod(int(m.elayer[k]), 10)
                    dz = abs(S.z_of(S.LAYERS[l2]) - S.z_of(S.LAYERS[l1])) * 1e-3
                    r = (float(m.width[k]) / 2 + S.VIA_PLATING) * 1e-3
                    s = min(self.gtree.query([m.x[a], m.y[a]])[0], 3.0) * 1e-3
                    s = max(s, 2.2 * r)
                    zc = np.r_[m.zone_cell, np.zeros(m.n - m.n_cells, bool)]
                    i, j = self.g.ij(m.x[a], m.y[a])
                    plane = (zc[a] and self.gnd[S.LAYERS[l2]][i, j]) or (zc[b] and self.gnd[S.LAYERS[l1]][i, j])
                    if plane and abs(l1 - l2) == 1:
                        L = mu0 * dz / (2 * math.pi) * 0.5          # the plane cavity's own spreading: in the cells
                    else:
                        L = mu0 * dz / math.pi * math.log(s / r)
                    rs = 0.0
                A.append(a + o); Bn.append(b + o); R0.append(rdc); L0.append(L); RS.append(rs)
        self.ea, self.eb = np.array(A), np.array(Bn)
        self.eR0, self.eL, self.eRS = np.array(R0), np.array(L0), np.array(RS)
        self.cap = cap

    # ---- parts -------------------------------------------------------------------------------------------------
    def cells(self, ref, nums):
        out = []
        for num in nums:
            for p in self.B.pads_by_ref[ref]:
                if p["num"] == str(num) and p["net"] in self.models:
                    m, o = self.models[p["net"]], self.off[p["net"]]
                    c = m.cells_of_pad(p)
                    if not len(c):
                        k = m.node_of_pad(p)
                        c = [k] if k is not None else []
                    out.extend(int(o + x) for x in c)
        return sorted(set(out))

    def add_part(self, a, b, zfun, label):
        self.parts.append((a, b, zfun, label))

    def gnd_mount_l(self, pad):
        """A part's ground pad to its nearest ground via: microstrip L of the pad's width over that distance."""
        d, _ = self.gtree.query([pad["x"], pad["y"]])
        xs = [q[0] for q in pad["poly"]] or [0, 0.5]
        ys = [q[1] for q in pad["poly"]] or [0, 0.5]
        w = max(0.2, min(max(xs) - min(xs), max(ys) - min(ys)))
        lay = S.LAYERS.index(pad["layers"][0])
        u, dn = self._dists(lay, pad["x"], pad["y"])
        hh = min(u, dn) if math.isfinite(min(u, dn)) else 0.21
        lp, _ = ms_lc(w, hh)
        run = max(0.0, d - 0.35)
        # the ground via's own loop share is in the power via's pair term; a ground pad inside an outer ground fill
        # runs wide (taken 1 mm)
        if self.gnd[pad["layers"][0]][self.g.ij(pad["x"], pad["y"])]:
            lp, _ = ms_lc(1.0, hh)
        return lp * run * 1e-3, d

    def add_caps(self, vbias):
        """Every two-pin part with one pad on these nets and the other on ground whose value is a capacitor."""
        seen = set()
        caps = []
        for net in self.nets:
            for p in self.B.pads.get(net, []):
                ref = p["ref"]
                if ref in seen or not ref.startswith("C"):
                    continue
                pads = self.B.pads_by_ref[ref]
                if len(pads) != 2 or not any(q["net"] == "GND" for q in pads):
                    continue
                val = P.cap_value(self.B.fps[ref]["value"])
                if val is None:
                    continue
                seen.add(ref)
                gp = [q for q in pads if q["net"] == "GND"][0]
                lm, d = self.gnd_mount_l(gp)
                node = self.cells(ref, [p["num"]])
                vb = vbias.get(net, 3.3)
                zf = (lambda f, val=val, vb=vb, lm=lm: P.cap_z(val, f, vb)[0] + 1j * 2 * np.pi * f * lm)
                self.add_part(node, None, zf, "%s %s" % (ref, val))
                caps.append(dict(ref=ref, value=val, net=net.split("/")[-1], side=self.B.fps[ref]["side"],
                                 gnd_via_mm=round(float(d), 2), gnd_mount_nH=round(lm * 1e9, 3)))
        self.caps = caps
        return caps

    # ---- solve -------------------------------------------------------------------------------------------------
    def solve(self, port_names, freqs=FREQS):
        """Z[f, i, j]: the voltage at port i (mean over its cells) for 1 A into port j."""
        names = list(port_names)
        P_ = len(names)
        Z = np.zeros((len(freqs), P_, P_), complex)
        n = self.n
        rho = S.rho(40.0)
        for fi, f in enumerate(freqs):
            w = 2 * np.pi * f
            rs = np.sqrt(f)
            R = np.sqrt(self.eR0 ** 2 + (self.eRS * rs) ** 2) + self.eRS * rs
            ye = 1.0 / (R + 1j * w * self.eL)
            rows = np.concatenate([self.ea, self.eb, self.ea, self.eb])
            cols = np.concatenate([self.ea, self.eb, self.eb, self.ea])
            vals = np.concatenate([ye, ye, -ye, -ye])
            diag = self.cap * (1j * w + w * S.TAND) + 1e-9      # 1 nS: keeps a floating land from making Y singular
            extra_r, extra_c, extra_v = [], [], []
            for a, b, zf, _ in self.parts:
                z = complex(zf(np.array([f]))[0])
                if b is None:                    # to ground, spread over its cells
                    y = 1.0 / z / len(a)
                    for k in a:
                        diag[k] += y
                else:                            # between two cell sets: through their first cells
                    y = 1.0 / z
                    ka, kb = a[0], b[0]
                    extra_r += [ka, kb, ka, kb]; extra_c += [ka, kb, kb, ka]; extra_v += [y, y, -y, -y]
            Y = sp.coo_matrix((np.concatenate([vals, diag, np.array(extra_v, complex)]),
                               (np.concatenate([rows, np.arange(n), np.array(extra_r, int)]),
                                np.concatenate([cols, np.arange(n), np.array(extra_c, int)]))), shape=(n, n)).tocsc()
            lu = spla.splu(Y)
            Iall = np.zeros((n, P_), complex)
            for j, nm in enumerate(names):
                c = self.ports[nm]
                Iall[c, j] = 1.0 / len(c)
            V = lu.solve(Iall)
            for i, nm in enumerate(names):
                Z[fi, i, :] = V[self.ports[nm], :].mean(axis=0)
        return Z


def setup(pdn, case):
    """The regulator at the case's source, its series parts, every capacitor, and a port at each load."""
    from dc import resolve_pins
    B = pdn.B
    ref = case["source"][0]
    val = B.fps[ref]["value"]
    if "TPS7A94" in val:
        zf, lab = P.tps7a94_z, "TPS7A94 output (fitted)"
    elif "LP5907" in val:
        zf, lab = P.lp5907_z, "LP5907 output (assumed)"
    elif ref.startswith("J"):
        zf, lab = P.carrier_z, "the carrier's supply (assumed 10 mohm + 3 nH)"
    else:
        zf, lab = P.buck_z, "a buck or a power mux (assumed 5 mohm + 150 nH)"
    pdn.add_part(pdn.cells(ref, case["source"][1]), None, zf, "%s %s" % (ref, lab))
    for (ra, pa), (rb, pb), r, lb in case["lumped"]:
        if "ferrite" in lb or "bead" in lb:
            z = P.bead120_z if "FB13" in lb else P.bead600_z
        else:
            z = (lambda f, r=r: P.resistor_z(r, f, 0.6e-9))
        pdn.add_part(pdn.cells(ra, [pa]), pdn.cells(rb, [pb]), z, lb)
    pdn.add_caps({B.net(n): case["v"] for n in case["nets"]})
    ports = {}
    last = B.net(case["nets"][-1])
    for ref, pins, amps, name in case["sinks"]:
        if ref in case.get("optional", ()) and ref not in B.pads_by_ref:
            continue                                # (pod agent 24, 2026-12-11) a revision-10 load on an older board
        c = pdn.cells(ref, resolve_pins(B, ref, pins, last))
        if c:
            ports["%s %s" % (ref, name.replace("(", "").replace(")", ""))] = (c, amps)
    return ports


def port_fmax(name, rail_fmax):
    """The highest frequency a port's current-step target applies to: an active part's supply pins to the rail's
    limit; a regulator's input to 1 MHz (its PSRR takes over); a heater string to 10 kHz (its loop is seconds); a
    passive bias part (a resistor, a choke, a bead) is not judged (None)."""
    ref = name.split()[0]
    if "heater" in name:
        return 1e4
    if "input" in name or "LDO" in name:
        return 1e6
    if ref.startswith("U"):
        return rail_fmax
    return None


def judge(res, case, cs):
    """Each port's worst |Z| up to its own limit against the target (see port_fmax)."""
    f = np.array(res["freqs"])
    rail_fmax = getattr(cs, "TARGET_FMAX", {}).get(case["rail"], 1e7)
    active = [nm for nm in res["ports"] if port_fmax(nm, rail_fmax)]
    for i, nm in enumerate(res["ports"]):
        fm = port_fmax(nm, rail_fmax) if active else rail_fmax
        z = np.array(res["z"][i][i])
        r = res["loads"][i]
        if fm is None:
            r["judged"] = False
            continue
        sel = f <= fm * 1.0001
        k = int(np.argmax(z[sel]))
        r.update(judged=True, fmax_hz=fm, worst=dict(ohm=round(float(z[sel][k]), 4), at_hz=float(f[sel][k])),
                 target_ohm=res["target_ohm"], **{"pass": bool(z[sel].max() <= res["target_ohm"])},
                 margin_db=round(20 * math.log10(res["target_ohm"] / z[sel].max()), 1),
                 z_at_100MHz=round(float(np.interp(1e8, f, z)), 3), z_at_1GHz=round(float(np.interp(1e9, f, z)), 3))
    return res


def run_case(B, case, cs, h, out_dir, board):
    pdn = PDN(B, case, h=h)
    ports = setup(pdn, case)
    pdn.ports = {k: v[0] for k, v in ports.items()}
    names = list(ports)
    Z = pdn.solve(names)
    tol, dI, why = cs.TARGETS[case["rail"]]
    zt = tol * case["v"] / dI
    rows = []
    bands = [(1e3, 1e5), (1e5, 1e7), (1e7, 1e8), (1e8, 1e9)]
    for i, nm in enumerate(names):
        z = np.abs(Z[:, i, i])
        r = dict(load=nm, z_by_band={"%g-%g" % b: round(float(z[(FREQS >= b[0]) & (FREQS <= b[1])].max()), 4) for b in bands})
        inb = FREQS <= 1e8
        k = int(np.argmax(z[inb]))
        r["worst_to_100MHz"] = dict(ohm=round(float(z[inb][k]), 4), at_hz=float(FREQS[inb][k]))
        r["target_ohm"] = round(zt, 4)
        r["pass"] = bool(z[inb].max() <= zt)
        r["margin_db"] = round(20 * math.log10(zt / z[inb].max()), 1)
        rows.append(r)
    res = dict(rail=case["rail"], h_mm=h, target_ohm=round(zt, 4), target_why="%g %% of %g V over %g A: %s" % (
        100 * tol, case["v"], dI, why), loads=rows, caps=pdn.caps, n_nodes=pdn.n,
               freqs=FREQS.tolist(), z=[[np.abs(Z[:, i, j]).round(5).tolist() for j in range(len(names))] for i in range(len(names))],
               phase=[np.angle(Z[:, i, i]).round(4).tolist() for i in range(len(names))], ports=names)
    judge(res, case, cs)
    if out_dir:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(figsize=(8, 5))
        for i, nm in enumerate(names):
            ax.loglog(FREQS, np.abs(Z[:, i, i]), lw=1.2, label=nm)
        ax.axhline(zt, color="k", ls="--", lw=1, label="target %.3g ohm (to 100 MHz)" % zt)
        ax.axvline(1e8, color="0.6", ls=":", lw=0.8)
        ax.set_xlabel("frequency (Hz)")
        ax.set_ylabel("|Z| at the load (ohm)")
        ax.set_title("%s PDN impedance at its loads, as laid (%s)" % (case["rail"], board))
        ax.grid(True, which="both", alpha=0.3)
        ax.legend(fontsize=6, ncol=2)
        p = os.path.join(out_dir, "pi_pdn_%s_%s.png" % (board, case["rail"].replace("+", "").lower()))
        fig.tight_layout()
        fig.savefig(p, dpi=130)
        plt.close(fig)
        res["plot"] = p
    return res, pdn, Z


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--board", default="pod", choices=["pod", "ecp5"])
    ap.add_argument("--h", type=float, default=0.15)
    ap.add_argument("--only", default=None)
    ap.add_argument("--plots", default=None)
    ap.add_argument("--pcb-json", default=None, help="the board's JSON (default build/pi/<board>.json)")
    ap.add_argument("--tag", default="", help="(S3b) named into the plots and JSON: <board>_<tag>")
    a = ap.parse_args()
    lab = a.board + ("_" + a.tag if a.tag else "")
    root = os.path.dirname(os.path.dirname(HERE))
    if a.board == "pod":
        import cases_pod as CS
        plots = a.plots or os.path.join(root, "docs", "images", "sim")
    else:
        import cases_ecp5 as CS
        plots = a.plots or os.path.join(root, "docs", "images", "ecp5", "sim")
    B = Board(a.pcb_json or os.path.join(root, "build", "pi", "%s.json" % a.board))
    out = []
    for case in CS.cases(root):
        if case["rail"] == "heaters" or (a.only and case["rail"] != a.only):
            continue
        if case.get("pdn") is False:            # (2026-12-09) a rail for the DC solve only: no target ruled for it
            print("%s: DC solve only (no PDN target ruled), not modelled here" % case["rail"])
            continue
        res, pdn, Z = run_case(B, case, CS, a.h, plots, lab)
        out.append(res)
        print("%s: target %.3f ohm (%s); %d nodes, %d caps" % (res["rail"], res["target_ohm"], res["target_why"], res["n_nodes"],
                                                            len(res["caps"])))
        for r in res["loads"]:
            print("   %-34s worst %.3f ohm at %.3g Hz -> %s (%+.1f dB); bands %s" % (
                r["load"], r["worst_to_100MHz"]["ohm"], r["worst_to_100MHz"]["at_hz"], "PASS" if r["pass"] else "FAIL",
                r["margin_db"], r["z_by_band"]))
    dst = os.path.join(root, "build", "pi", "pdn_%s%s.json" % (lab, "_" + a.only.replace("+", "") if a.only else ""))
    json.dump(out, open(dst, "w"))
    print("->", dst)


if __name__ == "__main__":
    main()
