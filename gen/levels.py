"""The numbers the schematic prints, from the design scripts' JSON (sim/budget.py, sim/filters.py,
sim/pll_loop.py), so a sheet's blue boxes and notes cannot drift from the arithmetic
(CLAUDE_PCB.md section 2, "One place for every parameter").  The build runs the scripts first."""
import json, os
HERE = os.path.dirname(os.path.abspath(__file__))
B = os.path.join(HERE, "..", "build")


def _load(name):
    p = os.path.join(B, name)
    if not os.path.exists(p):
        raise SystemExit("gen/levels.py: %s is missing: run sim/ first (python3 build.py)" % name)
    return json.load(open(p))


BUD = _load("budget.json")
FILT = _load("filter_hb_switched.json")      # the high band, refitted round the band switches (sim/filters_lb.py)
FILT_LB = _load("filter_lb_design.json")     # the low band (sim/filters_lb.py)
PLL = _load("pll_loop.json")
FILTER = FILT["fitted"]

import sys
sys.path.insert(0, os.path.join(HERE, "..", "sim"))
import filters as _FL
import stubs5g as _S5                      # the stub section retuned for 5 Gb/s (build/stubs_5g.json)
STUBS = [_S5.key(k) for k in range(4)]

FILTER_NOTE = ("Through both switches and the stubs, as fitted (sim/filters.py's ladder refitted by sim/filters_lb.py round the "
               "PE4259s' measured S-parameters; stocked values): %.1f dB in 320-1450 MHz, %.1f dB at "
               "GPS L1, %.0f dB at 2.5-3.7 GHz and %.0f dB at 4.3-5.7 GHz (what the ground's 4 GSPS sampling folds into the "
               "band); worst of 400 Monte Carlo boards %.0f dB at L1 and %.0f dB at 4.3-5.7 GHz.  Its phase moves %.2f deg per C: "
               "C0G capacitors, wire-wound inductors, in the regulated zone." % (
                   FILT["masks"]["pass 320-1450"], FILT["masks"]["stop 1563-1587"], FILT["masks"]["stop 2500-3700"],
                   FILT["masks"]["stop 4300-5700"], FILT["monte_carlo"]["stop 1563-1587"], FILT["monte_carlo"]["stop 4300-5700"],
                   FILT["per_degree"]["dphi_deg_max"]))


LB_TITLE = "10-250 MHz (ALBATROS, MIST, PRIZM, EDGES, REACH, SARAS): 5th-order high-pass, 7th-order elliptic low-pass"
LB_NOTE = ("Through both switches and the stubs, as fitted (sim/filters_lb.py, the PE4259s' measured S-parameters, stocked "
           "values): %.1f dB mean loss, %.1f dB worst in 10-250 MHz; %.0f dB at 1.7 MHz (AM broadcast); %.0f dB at 290 MHz-3 GHz "
           "and %.0f dB at 3-8 GHz.  Worst of 400 Monte Carlo boards: %.1f dB in band, %.0f dB at 290 MHz (on the skirt), %.0f dB "
           "from 300 MHz to 1.5 GHz.  Each shunt resonator is its inductor and capacitor in series to ground, the inductor on "
           "the line side." % (FILT_LB["mean_in_band_loss_db"]["lb"], FILT_LB["masks"]["pass 10-250 MHz"], FILT_LB["masks"]["at 1.7 MHz"],
                               FILT_LB["masks"]["stop 290-3000 MHz"], FILT_LB["masks"]["stop 3000-8000 MHz"],
                               FILT_LB["monte_carlo"]["pass 10-250 MHz"], FILT_LB["monte_carlo"]["stop 290-300 MHz"],
                               FILT_LB["monte_carlo"]["stop 300-1500 MHz"]))


def lb_items(base):
    """The low-band ladder for gen/sch_util.chain(), in the order sim/filters_lb.py fitted it (its "ladder"), with
    references x71 upward (clear of the high band's x51-x65 and the switches' x66-x68)."""
    names = [e["name"] for e in FILT_LB["fitted"]]
    ref = lambda n: "%s%d%02d" % (n[0], base // 100, 71 + names.index(n))
    out = []
    for step in FILT_LB["ladder"]:
        kind = step[0]
        if kind in ("S", "P"):
            out.append((kind, "LBF " + step[1], ref(step[1])))
        elif kind == "PS":
            out.append(("PS", "LBF " + step[1], ref(step[1]), "LBF " + step[2], ref(step[2])))
        else:
            raise SystemExit("gen/levels.py: low-band ladder step %r" % (step,))
    return out


BANK_KEY = {"hb": "hband", "lb": "lowband", "lband": "lband", "bb": "broad"}   # gen/bank.py's keys -> sim/filters_bank.py's
BANK_FILE = "filter_bank_layout.json" if os.path.exists(os.path.join(B, "filter_bank_layout.json")) else "filter_bank.json"
_BANK = _load(BANK_FILE) if os.path.exists(os.path.join(B, BANK_FILE)) else {}   # the as-laid refit first (gen/parts.py)
BANK = {k: _BANK["bands"][v] for k, v in BANK_KEY.items() if v in _BANK.get("bands", {})}


def _hb_items(base):
    order = ["C1", "L2", "C3", "L4", "C5", "C6", "L7", "C7", "C8", "L9", "C9", "C10", "L11", "C11", "C12"]
    ref = lambda n: "%s%d%02d" % (n[0], base, 51 + order.index(n))     # x51-x65: clear of the automatic numbers
    return [("S", "FILT C1", ref("C1")), ("P", "FILT L2", ref("L2")), ("S", "FILT C3", ref("C3")), ("P", "FILT L4", ref("L4")),
            ("S", "FILT C5", ref("C5")), ("P", "FILT C6", ref("C6")), ("T", "FILT L7", ref("L7"), "FILT C7", ref("C7")),
            ("P", "FILT C8", ref("C8")), ("T", "FILT L9", ref("L9"), "FILT C9", ref("C9")), ("P", "FILT C10", ref("C10")),
            ("T", "FILT L11", ref("L11"), "FILT C11", ref("C11")), ("P", "FILT C12", ref("C12"))]


def _ladder_items(design, prefix, ref):
    out = []
    for step in design["ladder"]:
        kind = step[0]
        if kind in ("S", "P"):
            out.append((kind, prefix + " " + step[1], ref(step[1])))
        elif kind in ("PS", "T", "PP"):
            out.append((kind, prefix + " " + step[1], ref(step[1]), prefix + " " + step[2], ref(step[2])))
        elif kind == "PCT":
            out.append((kind, prefix + " " + step[1], ref(step[1]), prefix + " " + step[2], ref(step[2]),
                        prefix + " " + step[3], ref(step[3])))
        else:
            raise SystemExit("gen/levels.py: ladder step %r" % (step,))
    return out


def bank_items(key, h):
    """A band's ladder for gen/sch_util.chain(), channel h (2 or 3).  References: the high band x51-x65, the low band
    x71-x85 (as before the bank); the L band h1xx, the broadband path h2xx (four digits: 1101-..., clear of the rest).
    From build/filter_bank.json when it exists (sim/filters_bank.py), else the two-band files."""
    if key == "hb" and "hb" not in BANK:
        return _hb_items(h)
    if key == "lb" and "lb" not in BANK:
        return lb_items(h * 100)
    if key not in BANK:
        return []                                         # not designed yet: a plain line
    d = BANK[key]
    names = [e["name"] for e in d["fitted"]]
    pre = {"hb": "FILT", "lb": "LBF", "lband": "LBD", "bb": "BBF"}[key]
    if key == "hb":
        order = ["C1", "L2", "C3", "L4", "C5", "C6", "L7", "C7", "C8", "L9", "C9", "C10", "L11", "C11", "C12"]
        ref = lambda n: "%s%d%02d" % (n[0], h, 51 + order.index(n)) if n in order else "%s%d%02d" % (n[0], h, 51 + names.index(n))
    elif key == "lb":
        ref = lambda n: "%s%d%02d" % (n[0], h, 71 + names.index(n))
    else:
        ref = lambda n: "%s%d%d%02d" % (n[0], h, 1 if key == "lband" else 2, 1 + names.index(n))
    if key == "hb" and "ladder" not in d:
        return _hb_items(h)
    return _ladder_items(d, pre, ref)


def stub_items(base):
    """The shared stub section after the outgoing switch, for gen/sch_util.chain(): series inductors between the four
    printed stubs (gen/stubs5g.py: the 5 Gb/s retune; references x92-x96, the stubs TLx01-TLx04)."""
    out = []
    for step in _S5.ORDER:
        if isinstance(step, int):
            out.append(("U", STUBS[step], "TL%d%02d" % (base // 100, step + 1)))
        else:
            out.append(("S", "STBL " + step, "L%d%02d" % (base // 100, 92 + int(step[2:]) - 1)))
    return out


def bank_title(key):
    return {"hb": "5th-order high-pass, 7th-order elliptic low-pass", "lb": LB_TITLE,
            "lband": "band-pass with a GNSS stop band", "bb": "high-pass at ~6 MHz, low-pass above 1.875 GHz, GNSS stop band"}[key] \
        + ("" if key in BANK or key in ("hb", "lb") else " (not yet designed: sim/filters_bank.py)")


def bank_note(key):
    if key in BANK and "masks" in BANK[key]:
        d = BANK[key]
        m = ", ".join("%s %.1f dB" % (k, v) for k, v in list(d["masks"].items())[:8])
        mc = ", ".join("%s %.1f dB" % (k, v) for k, v in list(d.get("monte_carlo", {}).items())[:8])
        return "As fitted through both ADRF5040s and the stubs (sim/filters_bank.py): %s.  Worst of 400 Monte Carlo boards: %s." % (m, mc)
    return {"hb": FILTER_NOTE, "lb": LB_NOTE}.get(key, "To be designed (sim/filters_bank.py).")


def txt(what):
    """The blue box for a node."""
    ff = BUD["flipflop"]
    ch = BUD["chain"]
    if what == "BALUN_OUT":
        return "5 Gb/s retimed bits, %.1f dBm (typ) into the balun (of the pod's 3.75 Gb/s pattern 69.5 %% lies in 300-1500 MHz) | 0 V dc" % ff["p_into_balun_dbm"]["typ"]
    if what == "JACK":
        return "300-1500 MHz | %.1f dBm in band at 0 dB, %.1f dBm at 31.75 dB | 50 ohm, AC" % (
            ch["out_inband_dbm_dsa0"]["typ"], ch["out_inband_dbm_dsamax"]["typ"])
    raise KeyError(what)


LOOP_PART = {"C1": ("C 330pF", 330e-12), "C2": ("C 100nF C0G", 100e-9), "C3": ("C 2.2nF C0G", 2.2e-9), "R2": ("R 150", 150.0), "R3": ("R 150", 150.0)}


def loop_key(name):
    """The parts table key for a loop-filter part, asserting that what is fitted is what sim/pll_loop.py analysed."""
    key, val = LOOP_PART[name]
    got = PLL["fitted"][name]
    assert abs(got - val) / val < 0.01, (name, got, val)
    return key


# (2026-12-09, DECISIONS "The audit's phase 2") this board's own loop at 5.0 GHz (Kvco 64.6 MHz/V), as the firmware
# programs it (firmware/tools/lmx2572_regs.py PLANS; sim/pll_loop.py's "ECP5 firmware" cases); the filter itself is
# the pod's, whose values LOOP_PART asserts (2026-12-24: with the loop gain corrected; until then 2 pi too high)
_E125 = [v for k, v in PLL["cases"].items() if k.startswith("ECP5 firmware: 125 MHz")][0]
_E10 = [v for k, v in PLL["cases"].items() if k.startswith("ECP5 firmware: 10 MHz")][0]
LOOP_NOTE = ("Loop filter (sim/pll_loop.py), at 5.0 GHz (Kvco 64.6 MHz/V): the 125 MHz flight reference (fPD 62.5 MHz, "
             "N' 80, charge pump 3.75 mA) gives a %.0f kHz loop, %.0f deg of phase margin and %.0f fs rms of jitter "
             "(1 kHz-20 MHz); a 10 MHz lab reference %.0f kHz, %.0f deg, %.0f fs.  C3 >= 1.5 nF at Vtune, as the "
             "LMX2572's data sheet asks.  The pMCU sets the charge pump for each reference." % (
                 _E125["bw_khz"], _E125["pm_deg"], _E125["jitter_fs"], _E10["bw_khz"], _E10["pm_deg"], _E10["jitter_fs"]))


# ---- rev B: the four rows A-D (build/filter_rows_revb.json, tools/make_rows_revb.py; docs/REVB.md) ------------------
ROWS_FILE = os.path.join(B, "filter_rows_revb.json")
ROWS = _load("filter_rows_revb.json")["rows"] if os.path.exists(ROWS_FILE) else {}
ROW_DIGIT = {"A": 1, "B": 2, "C": 3, "D": 4}


def row_prefix(row, k):
    """The PARTS-key prefix of a row's k-th LC section: "RA1", "RB1", "RB2" ... (gen/parts.py revb_row_parts)."""
    return "R%s%d" % (row, k)


def row_items(row, h):
    """Row `row` (A-D) of channel h (2 or 3) for gen/sch_util.chain(): its LC sections' steps, then each integrated part
    as ("X", key, ref), the B8666 as ("X3", key, ref, termination key, termination ref).  References are four digits,
    kind, channel, row, index: C2101 ... for channel A's row A; integrated parts FL2301 ...; terminations R2391 ..."""
    d = ROWS[row]
    n = ROW_DIGIT[row]
    out, idx, k, fl, term = [], {"C": 0, "L": 0}, 0, 0, 0
    for part in d["chain"]:
        if part["kind"] == "lc":
            k += 1
            pre = row_prefix(row, k)
            names = {}
            for e in part["fitted"]:
                kind = e["name"][0]
                idx[kind] += 1
                names[e["name"]] = "%s%d%d%02d" % (kind, h, n, idx[kind])
            out += _ladder_items(part, pre, lambda nm, names=names: names[nm])
        elif part["part"] == "B8666":
            fl += 1
            term += 1
            out.append(("X3", "B8666", "FL%d%d%02d" % (h, n, fl), "R 49.9 TF", "R%d%d%02d" % (h, n, 90 + term)))
        else:
            fl += 1
            out.append(("X", part["part"], "FL%d%d%02d" % (h, n, fl)))
    return out


def row_title(row):
    return "%s %s" % (row, ROWS[row]["title"]) if row in ROWS else row


def row_note(row):
    """A row's note for the schematic: what it is for and what it does, from the integrated-filter study."""
    d = ROWS[row]
    fig = d.get("figures", {})
    chain = " -> ".join(("LC " + e["section"]) if e["kind"] == "lc" else e["part"] for e in d["chain"])
    hi = fig.get("hi_1400_1427")
    s = "Row %s, %s, for %s.  Chain %s: %s.  Mean loss %.2f dB (balun to stubs, simulated)." % (
        row, d["title"], d["users"], d["chain_id"], chain, fig.get("mean_loss_db") or 0)
    if hi:
        s += "  HI 1400-1427 MHz: %.2f dB, %.2f dB ripple." % (hi["min"], hi["ptp"])
    stops = [m for m in fig.get("masks", []) if m["kind"] == "stop" and m.get("asked")]
    if stops:
        s += "  Stop bands (nominal): " + "; ".join("%g-%g MHz %.1f dB (%g asked)" % (m["band_mhz"][0], m["band_mhz"][1], m["value"], m["asked"]) for m in stops) + "."
    return s + "  sim/integrated_filters/README.md; docs/REVB.md."
