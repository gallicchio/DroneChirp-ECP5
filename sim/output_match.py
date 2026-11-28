#!/usr/bin/env python3
"""output_match.py - the transmit output's return loss in band at the jack, broken down by what causes it, and the fixes
(coordinator's question, 2026-11-26; S2c).

The jack drives a cable and antenna whose own mismatch (VSWR about 2, |G_ant| 0.33) makes a standing wave with the
board's S22: a static ripple of about 2 |G_board| |G_ant| that a calibration into 50 ohm does not see.

tx_path_12g's own path (nominal, the built line, S1b's launch), S22 at the jack with the source behind it, in each row's
pass band.  Variants, each changing one thing:
- launch ideal (no SMA launch: the walked copper to the pin, a perfect 50 ohm coax);
- no ESD diode (D?01);
- no DNP pads (the unfitted amplifier's blocks C?16 / C?17: their pads on 1.15 mm arms);
- no taps (POST R?40 + MMCX, DET R?07 / C?12 / R?08: before the PE43711);
- the pad ideal (96.25 / 71.15 / 96.25 ohm, no ESL, no pad arms);
- the PE43711 matched (its S11 and S22 zero, its S21 kept);
- behind the attenuator matched (a perfect 50 ohm source at the PE43711's input: the output section alone);
- the output section alone (a perfect 50 ohm source at the pad's input: R?10's junction onward).
And fixes: the PE43711 at higher attenuation (its S21 scaled down, S11/S22 kept), the pad at 12 / 15 dB, the
launch with voids tuned (if a model exists), the DNP pads removed, R?12's arm shortened.

    ~/.local/micromamba/envs/em/bin/python sim/output_match.py [--board PATH]
Writes build/output_match.json and docs/images/sim/output_match.png.
"""
import argparse
import copy
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for p in (HERE, os.path.join(HERE, "integrated_filters"), os.path.join(ROOT, "gen")):
    sys.path.insert(0, p)
import as_laid_rows as AL       # noqa: E402
import bank as BK               # noqa: E402
import filters_bank as FB       # noqa: E402
import path_model as PM         # noqa: E402
import rfparts as rp            # noqa: E402
import tx_path_12g as TP        # noqa: E402

F = TP.F12
G_ANT = 1 / 3.0                                       # VSWR 2
db = TP.db


def pi_pad(att_db, z0=50.0):
    k = 10 ** (att_db / 20)
    return z0 * (k + 1) / (k - 1), z0 * (k * k - 1) / (2 * k)      # shunt, series


def with_values(els, vals, arms=None):
    """A copy of the walked elements with parts' values replaced {ref: value} and shunt arms' copper {ref: mm}."""
    out = copy.deepcopy(els)
    for e in out:
        if e["kind"] == "part":
            e["values"] = [vals.get(r, v) for r, v in zip(e["refs"], e["values"])]
        if e["kind"] == "junction":
            for s in e["shunts"]:
                t = s.get("tree") or {}
                if t.get("ref") in vals:
                    t["value"] = vals[t["ref"]]
                if arms and t.get("ref") in arms:          # its own arm of that length, shared with nothing
                    s["copper_mm"] = arms[t["ref"]]
                    s["copper"] = []
    return out


def drop_shunts(els, refs):
    out = copy.deepcopy(els)
    for e in out:
        if e["kind"] == "junction":
            e["shunts"] = [s for s in e["shunts"] if (s.get("tree") or {}).get("ref") not in refs]
    return [e for e in out if not (e["kind"] == "junction" and not e["shunts"])]


def jack_s22(P, k, opt, full=False):
    """S22 at the jack (the source behind it) for row k with the options in opt."""
    f = F
    rows = [P.row_abcd(i, {}, 1.0) for i in range(4)]
    Sb = TP.bank_s(rows, k, None, None)
    a = P.ends.line_in(1.0)
    b = P.ends.tail(1.0, None)
    taps = TP.els_abcd(P.bd, P.taps if not opt.get("no_taps") else [e for e in P.taps if e["kind"] != "junction"], f)
    pe = PM.pe_abcd(f, TP.T, {})
    if opt.get("pe_matched") or opt.get("pe_att_db"):
        s11, s21, s12, s22 = rp.s_params(pe)
        g = 10 ** (-opt.get("pe_att_db", 0.0) / 20)
        if opt.get("pe_matched"):
            s11, s22 = 0 * s11, 0 * s22
        pe = FB.s_to_abcd(s11, s12 * g, s21 * g, s22)
    post = post_variant(P, opt)          # jack_line (w, gap[, mm]), no_esd, no_dnp, pad values, arms
    pm = TP.els_abcd(P.bd, post, f) if not opt.get("pad_ideal") else None
    if opt.get("pad_ideal"):
        sh, se = pi_pad(10.0)
        i0 = P.pad_start
        pre = TP.els_abcd(P.bd, [e for e in post[:i0]], f)
        ideal = rp.cascade(rp.shunt(1 / sh + 0j * f), rp.series(se + 0j * f), rp.shunt(1 / sh + 0j * f))
        rest = TP.els_abcd(P.bd, drop_shunts(post[P.pad_end:], {P.pad_refs[-1]}), f)
        pm = rp.cascade(pre, ideal, rest)
    if opt.get("launch_ideal"):
        launch = rp.series(0j * f)
    else:
        launch = rp.cascade(TP.line(f, -TP.LAUNCH_PAD_MM), TP.launch_abcd(f, opt.get("launch", TP.LAUNCH_TX)))
    if opt.get("from_pad"):                            # a perfect source at the pad's input
        M = rp.cascade(TP.els_abcd(P.bd, post[P.pad_start:], f), launch)
        return rp.s_params(M)[3]
    if opt.get("from_pe"):                             # a perfect source at the PE43711's input
        M = rp.cascade(pe, pm, launch)
        return rp.s_params(M)[3]
    M = rp.cascade(a, TP.s2_to_abcd(Sb), b, taps, pe, pm, launch)
    s11, s21, s12, s22 = rp.s_params(M)
    vs, zs = P.source(f, 1.0, {})
    gs = (zs - 50) / (zs + 50)
    out = s22 + s12 * s21 * gs / (1 - s11 * gs)
    return (out, s21) if full else out


def alone(P, fq):
    """|reflection| (dB) of each piece of the output section on its own between 50 ohm ports, at the frequencies fq."""
    f = np.atleast_1d(np.asarray(fq, float))
    post = P.post
    g = lambda m: [round(float(x), 1) for x in db(rp.s_params(m)[3])]
    out = {}
    j = lambda ref: [e for e in post if e["kind"] == "junction" and any((x.get("tree") or {}).get("ref") == ref for x in e["shunts"])]
    out["launch (coax side)"] = [round(float(x), 1) for x in db(TP.launch_s(f, TP.LAUNCH_TX)[:, 0, 0])]
    out["ESD diode, its arm and pad"] = g(TP.els_abcd(P.bd, drop_shunts(j(P.esd), {P.pad_refs[2]}), f))
    out["R%s12 (pad, last shunt), its arm and pad" % P.h] = g(TP.els_abcd(P.bd, drop_shunts(j(P.pad_refs[2]), {P.esd}), f))
    out["ESD + R%s12 node, as laid" % P.h] = g(TP.els_abcd(P.bd, j(P.esd), f))
    out["the pad alone (R%s10 to R%s12, with its lines)" % (P.h, P.h)] = g(TP.els_abcd(P.bd, drop_shunts(post[P.pad_start:P.pad_end + 1], {P.esd}), f))
    sh, se = pi_pad(10.0)
    out["the pad's values alone (100/75/100, no parasitics)"] = g(rp.cascade(rp.shunt(1 / 100.0 + 0j * f), rp.series(75.0 + 0j * f), rp.shunt(1 / 100.0 + 0j * f)))
    for r in P.dnp:
        out["DNP %s pad and arm" % r] = g(TP.els_abcd(P.bd, j(r), f))
    out["the 7.7 mm line to the jack (52.9 ohm)"] = g(TP.els_abcd(P.bd, [e for e in post[P.pad_end + 1:] if e["kind"] == "line"], f))
    out["PE43711 output (its S22)"] = [round(float(x), 1) for x in db(rp.s_params(PM.pe_abcd(f, TP.T, {}))[3])]
    return out


def annotate(P):
    """The output section's parts: the ESD diode, the DNP blocks, the pad's three resistors and where they are."""
    h = P.h
    P.esd = "D%s01" % h
    P.dnp = [r for r in ("C%s16" % h, "C%s17" % h) if P.bd.B["fps"].get(r, {}).get("dnp")]
    P.pad_refs = ["R%s10" % h, "R%s11" % h, "R%s12" % h]
    idx = [i for i, e in enumerate(P.post) if e["kind"] == "junction" and any((s.get("tree") or {}).get("ref") == P.pad_refs[0]
                                                                         for s in e["shunts"])]
    P.pad_start = idx[0]
    idx = [i for i, e in enumerate(P.post) if e["kind"] == "junction" and any((s.get("tree") or {}).get("ref") == P.pad_refs[2]
                                                                         for s in e["shunts"])]
    P.pad_end = idx[0]


VARIANTS = [
    ("as laid", {}),
    ("launch ideal", dict(launch_ideal=True)),
    ("no ESD diode", dict(no_esd=True)),
    ("no DNP pads", dict(no_dnp=True)),
    ("no taps", dict(no_taps=True)),
    ("pad ideal (96.25/71.15/96.25, no ESL, no arms)", dict(pad_ideal=True)),
    ("PE43711 matched", dict(pe_matched=True)),
    ("source at the PE43711's input matched", dict(from_pe=True)),
    ("source at the pad's input matched (the output section alone)", dict(from_pad=True)),
    ("output section alone, launch ideal", dict(from_pad=True, launch_ideal=True)),
]


def fixes(P):
    h = P.h
    sh12, se12 = pi_pad(12.0)
    sh15, se15 = pi_pad(15.0)
    r = P.pad_refs
    tight = {r[0]: 0.3, r[2]: 0.3, P.esd: 0.3}
    e96 = {r[0]: "95.3", r[1]: "71.5", r[2]: "95.3"}
    out = [
        ("ESD and R%s12 each on the line (arms 0)" % h, dict(arms={r[2]: 0.0, P.esd: 0.0})),
        ("R%s10, R%s12 and the ESD at 0.3 mm from the line" % (h, h), dict(arms=tight)),
        ("tight (0.3 mm) + no DNP pads", dict(arms=tight, no_dnp=True)),
        ("tight + no DNP pads + E96 values", dict(arms=tight, no_dnp=True, pad=e96)),
        ("tight + no DNP pads + E96 + launch key35_c", dict(arms=tight, no_dnp=True, pad=e96, launch="key35_c")),
        ("tight + no DNP pads + 12 dB pad", dict(arms=tight, no_dnp=True, pad={r[0]: "82.5", r[1]: "88.7", r[2]: "82.5"})),
        ("tight + no DNP pads + E96 + no ESD", dict(arms=tight, no_dnp=True, pad=e96, no_esd=True)),
        ("jack line 0.20 mm (62 ohm) for its 7.7 mm", dict(jack_line=(0.20, 0.25))),
        ("jack line 0.15 mm for its 7.7 mm", dict(jack_line=(0.15, 0.25))),
        ("jack line 0.15 mm for 3 mm at the jack", dict(jack_line=(0.15, 0.25, 3.0))),
        ("tight + no DNP + E96 + jack line 0.20 mm", dict(arms=tight, no_dnp=True, pad=e96, jack_line=(0.20, 0.25))),
        ("tight + no DNP + E96 + jack line 0.15 mm", dict(arms=tight, no_dnp=True, pad=e96, jack_line=(0.15, 0.25))),
        ("PE43711 at +3 dB attenuation", dict(pe_att_db=3.0)),
        ("PE43711 at +6 dB attenuation", dict(pe_att_db=6.0)),
        ("pad 12 dB (E96: 82.5 / 88.7 / 82.5)", dict(pad={r[0]: "82.5", r[1]: "88.7", r[2]: "82.5"})),
        ("pad 10 dB, E96 exact (95.3 / 71.5 / 95.3)", dict(pad={r[0]: "95.3", r[1]: "71.5", r[2]: "95.3"})),
        ("R%s12's arm 1.745 -> 0.3 mm" % h, dict(arms={r[2]: 0.3})),
        ("R%s10 and R%s12 arms 0.3 mm" % (h, h), dict(arms={r[0]: 0.3, r[2]: 0.3})),
        ("no DNP pads, arms 0.3 mm", dict(no_dnp=True, arms={r[0]: 0.3, r[2]: 0.3})),
    ]
    for name in ("pod_built_tuned_c", "key35_c"):
        if os.path.exists(os.path.join(TP.LAUNCH_DIR, name + ".s2p")):
            out.append(("launch %s" % name, dict(launch=name)))
    return out


def post_variant(P, opt):
    """P.post with an option set's layout changes (jack_line, no_esd, no_dnp, pad values, arms)."""
    post = P.post
    if opt.get("jack_line"):
        post = copy.deepcopy(post)
        i = max(i for i, e in enumerate(post) if e["kind"] == "line")
        w_, g_ = opt["jack_line"][:2]
        L = post[i]["len_mm"]
        part = opt["jack_line"][2] if len(opt["jack_line"]) > 2 else L
        new = [dict(post[i], len_mm=L - part)] if L - part > 1e-6 else []
        new.append(dict(post[i], len_mm=part, w_mm=w_, gap_mm=[g_, g_]))
        post = post[:i] + new + post[i + 1:]
    if opt.get("no_esd"):
        post = drop_shunts(post, {P.esd})
    if opt.get("no_dnp"):
        post = drop_shunts(post, set(P.dnp))
    if opt.get("pad") or opt.get("arms"):
        post = with_values(post, opt.get("pad") or {}, opt.get("arms"))
    return post


def mc_s22(P, k, opt, n):
    """S22 at the jack in row k's band on tx_path_12g's own Monte Carlo boards (same seeds and draws), with the layout
    option set opt in place of the walked output section."""
    import filters_bank as FB_
    row = BK.ORDER[k]
    lo, hi = TP.PASS[row]
    ps = (F >= lo) & (F <= hi)
    keep = P.post
    P.post = post_variant(P, opt)
    rng = np.random.default_rng(100 + k + (0 if P.ch == "A" else 50))
    out = []
    try:
        for _ in range(n):
            board = FB_.vary_board(rng)
            d = {r_.row: AL.draws(rng, r_) for r_ in P.rows}
            sw = (TP.vary_pe(rng), TP.vary_pe(rng))
            sec = FB_.vary_section(rng, board["pad_board"])
            var = dict(pe=dict(il_db=rng.uniform(-0.1, 0.1), ph_deg=rng.uniform(-1, 1)),
                       balun=dict(lm=rng.uniform(0.8, 1.2), il_db=rng.uniform(-0.1, 0.1), ph_deg=rng.uniform(-2, 2)),
                       rt_q=rng.uniform(45, 55), rt_qb=rng.uniform(45, 55), sma=rng.uniform(0.9, 1.1))
            x = P.response(k, board, d, sw, sec, var)
            out.append(float(np.max(db(x["s22"])[ps])))
    finally:
        P.post = keep
    out = np.array(out)
    return dict(worst_db=round(float(out.max()), 1), p95_db=round(float(np.percentile(out, 95)), 1),
                median_db=round(float(np.median(out)), 1), n=n)


def setup_nocopy(board):
    """tx_path_12g.setup without its copy onto TP.COPY (the EM region models' board)."""
    import extract_rf as X
    bd = X.Board(board)
    res = json.load(open(os.path.join(HERE, "integrated_filters", "results.json")))
    rows_file = json.load(open(AL.ROWS_FILE))
    through = {}
    for ref, fp in bd.B["fps"].items():
        if fp["value"] in BK.INLINE_PARTS:
            i, o = BK.INLINE_PARTS[fp["value"]]
            through[ref] = {i: o, o: i}
    return bd, res, rows_file, through


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--board", default=TP.COPY)
    ap.add_argument("--mc", type=int, default=0, help="Monte Carlo boards for the as-laid output and the proposed fixes")
    ap.add_argument("--pads", choices=("em", "design"), default="em")
    ap.add_argument("--launch", default=None, help="(S4) the SMA launch, a data/launch_sma model (default "
                    "tx_path_12g.LAUNCH_TX; an eight-layer board: JLC08161H-7628/e8_out_c)")
    ap.add_argument("--out", default=None, help="(S4) the JSON written (default as before)")
    ap.add_argument("--img", default=None, help="(S4) the figure written (default as before)")
    a = ap.parse_args()
    if a.launch:
        TP.LAUNCH_TX = a.launch
    AL.use_built_line()
    if a.pads == "em":
        AL.use_em_pads()
    AL.F = F
    bd, res, rows_file, through = setup_nocopy(a.board)
    if not a.launch and bd.B["stack"] == "JLC08161H-7628":          # (P31; S4) the eight-layer launch
        TP.LAUNCH_TX = "JLC08161H-7628/e8_out_c"
    out = dict(board=os.path.abspath(a.board), launch=TP.LAUNCH_TX, g_ant=G_ANT, channels={})
    curves = {}
    for ch in "AB":
        P = TP.Path(bd, ch, res, rows_file, through)
        annotate(P)
        out["channels"][ch] = {}
        for k, row in enumerate(BK.ORDER):
            lo, hi = TP.PASS[row]
            ps = (F >= lo) & (F <= hi)
            r = {}
            for name, opt in VARIANTS + fixes(P):
                s = jack_s22(P, k, opt)
                w = float(np.max(db(s)[ps]))
                r[name] = dict(s22_max_db=round(w, 1), at_mhz=round(float(F[ps][np.argmax(db(s)[ps])] / 1e6)),
                               ripple_pm_db=round(float(20 * np.log10(1 + 2 * 10 ** (w / 20) * G_ANT)), 2))
                if name in ("as laid", "source at the pad's input matched (the output section alone)", "launch ideal",
                            "jack line 0.15 mm for its 7.7 mm", "tight + no DNP + E96 + jack line 0.15 mm"):
                    curves[(ch, row, name)] = db(s)
            out["channels"][ch][row] = r
            if a.mc:
                rr = P.pad_refs
                tight = {rr[0]: 0.3, rr[2]: 0.3, P.esd: 0.3}
                e96 = {rr[0]: "95.3", rr[1]: "71.5", rr[2]: "95.3"}
                r["_mc"] = {name: mc_s22(P, k, opt, a.mc) for name, opt in (
                    ("as laid", {}), ("jack line 0.15 mm", dict(jack_line=(0.15, 0.25))),
                    ("jack line 0.20 mm", dict(jack_line=(0.20, 0.25))),
                    ("jack line 0.15 mm + tight + no DNP + E96", dict(jack_line=(0.15, 0.25), arms=tight, no_dnp=True, pad=e96)))}
                print(ch, row, "MC", json.dumps(r["_mc"]), flush=True)
            r["_alone_at_worst"] = dict(mhz=r["as laid"]["at_mhz"], **{n: v[0] for n, v in alone(P, [r["as laid"]["at_mhz"] * 1e6]).items()})
            print(ch, row, json.dumps({n: (v["s22_max_db"] if "s22_max_db" in v else v) for n, v in r.items()}), flush=True)
    json.dump(out, open(a.out or os.path.join(ROOT, "build", "output_match.json"), "w"), indent=1)
    plot(curves, a.img)


def plot(curves, img=None):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(10, 5))
    for i, row in enumerate(BK.ORDER):
        lo, hi = TP.PASS[row]
        ps = (F >= lo) & (F <= hi)
        ax.plot(F[ps] / 1e9, curves[("A", row, "as laid")][ps], "C%d-" % i, lw=1.5, label="row %s, as laid (channel A)" % row)
    sel = F <= 2.2e9
    ax.plot(F[sel] / 1e9, curves[("A", "C", "source at the pad's input matched (the output section alone)")][sel], "k:", lw=1,
            label="the output section alone (pad, ESD, line, launch)")
    ax.plot(F[sel] / 1e9, curves[("A", "C", "launch ideal")][sel], "C3--", lw=1, label="row C with the launch ideal")
    for i, row in enumerate(BK.ORDER):
        lo, hi = TP.PASS[row]
        ps = (F >= lo) & (F <= hi)
        ax.plot(F[ps] / 1e9, curves[("A", row, "jack line 0.15 mm for its 7.7 mm")][ps], "C%d:" % i, lw=1.5,
                label="row %s, the jack line at 0.15 mm (the proposed fix)" % row if row == "C" else None)
    ax.axhline(-20, color="k", ls="--", lw=0.8, label="proposed: -20 dB (+-0.56 dB ripple at VSWR 2)")
    ax.set_xlim(0, 2.2)
    ax.set_ylim(-50, -5)
    ax.grid(alpha=0.3)
    ax.set_xlabel("GHz")
    ax.set_ylabel("S22 at the jack, dB")
    ax.set_title("Transmit output: return loss at the jack in each row's pass band (nominal, built line, S1b's launch)")
    ax.legend(fontsize=8)
    fig.tight_layout()
    p = img or os.path.join(ROOT, "docs", "images", "sim", "output_match.png")
    fig.savefig(p, dpi=110)
    print("wrote", os.path.relpath(p, ROOT))


if __name__ == "__main__":
    main()
