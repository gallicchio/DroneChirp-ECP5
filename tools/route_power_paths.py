#!/usr/bin/env python3
"""Every net that can carry amperes, held against its current: the gate behind "0 open, 0 errors", which say nothing about width.

    python3 tools/route_power_paths.py EXTRACT.json DC.json [--netlist hardware/checks/netlist.net] [--json OUT.json] [--barrels OUT.json] [-v]
        EXTRACT is sim/pi/extract.py's, DC sim/pi/dc.py's of the same board; needs numpy, scipy, shapely.  --barrels (2026-12-25): the
        solved current of every supply via, the largest over the cases, for tools/route_rules_gate.py's via_size

1. The list is made, not kept: each net on an inductor, fuse, ferrite, power FET, shunt, regulator output, supply jack or USB
   supply pin, read from the netlist.  Each must stand in dc.py's rails, in CASES below (solved here) or in SMALL (a stated
   current, judged on the net's narrowest track).  A net in none of the three fails.
2. CASES: the drone input as far as the converters, the switch nodes, the coils' outputs, the USB supply.  dc.py's solver, cells
   of 0.05 mm, separate pieces of a net never joined by the grid (network.APART).
3. Limits: 1.0 A in one barrel (a jack's wide hole: for each 0.3 mm of its drill); 20 K in copper.  A piece's rise is the smaller of two upper bounds: IPC-2152 for a long line, and
   copper that loses heat only through its two ends, rho J^2 L^2 / 8k, added to the warmth of the copper round it, which is what
   holds in a neck of a few millimetres.

Written 2026-12-24.  A net-by-net router had closed the last nets with 0.13 mm lines, among them a 3 A supply (computed: 500 K);
KiCad found no error and no gate looked, because dc.py's list of rails is kept by hand and those nets were not on it.
"""
import argparse, collections, json, os, re, sys
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "sim", "pi"))
import network
network.APART = True
import dc

SH = 0.010
# amperes: docs/POWER_BUDGET.md's maxima; the input at 6.0 V is its 4.38 A, 2.58 A of them for the 5 V converter (2.73 A out, 88 %)
IN5 = 2.73 * 5 / 6 / .88
INH = 4.38 - IN5


def USB(name, main, heat):
    return dict(rail=name, nets=["VBUS", "VBUS_S"], source=("J1201", ["A4", "A9", "B4", "B9"]),
                lumped=[(("R1312", "1"), ("R1312", "2"), SH, "R1312")],
                sinks=[("U1304", ["2"], main, "U1304"), ("U1311", ["2"], heat, "U1311")])


CASES = [
    dict(rail="input", h=.1, v=6.0, nets=["VIN_RAW", "VIN_F", "VIN_CD", "+VIN", "+VIN_BUCK"], source=("J1301", ["2"]),
         lumped=[(("F1301", "1"), ("F1301", "2"), .0067, "F1301"), (("Q1301", "3"), ("Q1301", "6"), .005, "Q1301"),
                 (("Q1302", "6"), ("Q1302", "3"), .005, "Q1302"), (("R1306", "1"), ("R1306", "2"), SH, "R1306")],
         sinks=[("U1303", ["20", "21", "22"], IN5, "5 V converter"), ("U1313", ["20", "21", "22"], INH, "heaters' converter")]),
    dict(rail="B5_SW", nets=["B5_SW"], source=("U1303", ["1", "2", "3", "4", "5"]), sinks=[("L1301", ["1"], 2.73, "L1301")]),
    dict(rail="5 V converter's output", nets=["ISNS_5V_BUCK", "+5V_BUCK"], source=("L1301", ["2"]),
         lumped=[(("R1311", "2"), ("R1311", "1"), SH, "R1311")], sinks=[("U1304", ["7"], 2.73, "U1304")]),
    dict(rail="B3_SW", nets=["B3_SW"], source=("U1305", ["10"]), sinks=[("L1302", ["1"], 2.97, "L1302")]),
    dict(rail="C_SW", nets=["C_SW"], source=("U1306", ["3"]), sinks=[("L1303", ["1"], 1.0, "L1303")]),
    dict(rail="H5_SW", nets=["H5_SW"], source=("U1313", ["1", "2", "3", "4", "5"]), sinks=[("L1304", ["2"], 2.0, "L1304")]),
    dict(rail="heaters' converter's output", nets=["+5V_HEAT_BUCK"], source=("L1304", ["1"]), sinks=[("U1311", ["7"], 2.0, "U1311")]),
    dict(rail="PHY_REG_OUT", nets=["PHY_REG_OUT"], source=("U1101", ["30"]), sinks=[("L1101", ["2"], .4, "L1101")]),
    # USB alone: the board and the heaters share it, and no one split is the worst for both branches (2026-12-24, the coordinator's finding: only the first was held)
    USB("VBUS, the board at its maximum", 2.73, .27),
    USB("VBUS, a typical board", 1.50, 1.20),      # firmware/CHANGES-ecp5.md 3.6: the heaters get what the board leaves of 2.7 A (5378 mW in the test)
    USB("VBUS, the heaters at their maximum", 1.00, 2.00),   # four strings at 0.50 A and the source's 3.0 A; the firmware allows it when the board takes 0.7 A
    # 3.3 V at its maximum, 2.97 A: dc.py's case (1.84 A) leaves out the core's converter, the SDRAM, the storage and the microcontroller
    dict(rail="+3V3 at its maximum", h=.1, v=3.3, nets=["ISNS_3V3", "+3V3"], source=("L1302", ["2"]), lumped=[(("R1321", "2"), ("R1321", "1"), .01, "R1321")],
         sinks=[("U1001", None, .100, "FPGA pins"), ("U1307", ["1", "2", "3"], .314, "U1307"), ("U1308", ["1", "2", "3"], .150, "U1308"), ("U406", ["1", "2", "3"], .414, "U406"),
                ("U1419", ["1", "2", "3"], .548, "U1419"), ("FB1101", ["1"], .194, "PHY"), ("FB1201", ["1"], .120, "FT2232H"), ("U1306", ["4"], .428, "core converter"),
                ("U1002", ["1", "3", "9", "14", "27", "43", "49"], .100, "SDRAM"), ("U1505", ["E6", "F5", "J10", "K9"], .300, "eMMC"), ("U1501", ["1"], .200, "microSD"),
                ("U407", ["6"], .100, "microcontroller")]),
    # dc.py holds these two as well, but judges a pour by its single worst cell
    dict(rail="U1304 to its shunt", nets=["ISNS_5V"], source=("U1304", ["1", "8"]), sinks=[("R1318", ["2"], 2.91, "R1318")]),
    dict(rail="U1311 to its shunt", nets=["ISNS_HEAT"], source=("U1311", ["1", "8"]), sinks=[("R1344", ["2"], 2.0, "R1344")]),
]


# (pattern of the net's short name, amperes, why it is small)
SMALL = [
    (r"\+1V0_PHY$", .30, "the Ethernet PHY's core, its own switcher"),
    (r"\+3V3_ETH$", .20, "the PHY's 3.3 V behind FB1101"),
    (r"\+3V3_FTPHY$|\+1V8_FTDI$", .12, "the FT2232H's own supplies"),
    (r"SD_VDD$", .20, "the microSD card behind its switch"),
    (r"\+2V8_GNSS$|ISNS_GNSS$", .04, "eight GNSS amplifiers"),
    (r"G[01]_V\d$", .005, "one GNSS amplifier"),
    (r"B[35]_VCC$|H5_VCC$", .05, "a converter's internal 5 V, for its own gates"),
    (r"EMMC_VDDI$|ADC_DECAP$|CC_ADC_DECAP$", .02, "a chip's internal regulator, brought out for a capacitor"),
    (r"Net-\(U[23]05-RFOUT\)$", .10, "an amplifier's bias through its coil"),
    (r"FFQB?_[AB]$|Net-\(L(28|29|38|39)\d-Pad\d\)$|BANK_[AB]_OUT$|POSTF_[AB]$", .02, "output coils of a flip-flop: 16 mA"),
    (r"G[01]_[APSNO]\d?$|Net-\([CL][23]\d\d\d-Pad\d\)$|Net-\(FL\d+-", .0, "an RF filter's coil: no direct current"),
    (r"HEAT\d_(I|S\d)$|Net-\(Q50\d-D\)$", .50, "one heater string (dc.py's heater links hold it too)"),
    (r"Net-\(Q50\d-G\)$|Q[12]_G$|DONE$|DONE_LED_K$", .01, "a gate or a lamp"),
]


def power_nets(path):
    """{net: why} for every net on a part that carries supply current; the parts' values from the netlist."""
    s = open(path).read(); i = s.index("(nets"); val, out = {}, {}
    for b in re.split(r"\(comp\s*\(ref", s[:i])[1:]:
        r = re.match(r'\s*"([^"]+)"', b)[1]; v = re.search(r'\(value "([^"]*)"\)', b); val[r] = v[1] if v else ""

    def why(r, pin, fn, kind):
        if re.match(r"L\d", r): return "coil"
        if re.match(r"FB\d", r): return "ferrite"
        if re.match(r"F\d", r): return "fuse"
        if re.match(r"Q\d", r): return "FET"
        if re.match(r"R\d", r) and re.match(r"\s*(\d+(\.\d+)?\s*m|0?\.0\d+|0R0\d)", val[r]): return "shunt"
        if kind == "power_out" or re.match(r"(V?OUT|SW|LX)\d?$", fn or ""): return "regulator output" if re.match(r"U", r) else None
        if r == "J1301" or r == "J1201" and pin in ("A4", "A9", "B4", "B9"): return "supply jack"
    for b in re.split(r"\(net\s*\(code", s[i:])[1:]:
        n = re.search(r'\(name "([^"]*)"\)', b)[1]
        for q in re.findall(r'\(node\s*\(ref "([^"]+)"\)\s*\(pin "([^"]+)"\)(?:\s*\(pinfunction "([^"]*)"\))?(?:\s*\(pintype "([^"]*)"\))?', b):
            w = why(*q)
            if w and n != "GND": out.setdefault(n, "%s %s" % (w, q[0]))
    return out


def ends(i, w, t, length):
    """Rise of a neck cooled only through its ends (its copper at 70 C)."""
    j = i / (w * t * 1e-6)
    return 2.06e-8 * j * j * (length * 1e-3) ** 2 / (8 * 390)


def hottest(C, itot):
    """{net: (rise, what, layer, width, amperes, length, at)}: what touches and is hot is one neck, whatever its width and layer."""
    out = {}
    for net, m in C.models.items():
        I = np.abs(C.edge_currents(net)); short = net.split("/")[-1]
        if not len(I): continue
        T = np.array([dc.S.CU_T[dc.S.LAYERS[l % 10]] if k != 2 else 0. for l, k in zip(m.elayer, m.kind)]); w = np.zeros(len(I)); dt = np.zeros(len(I)); amp = I.copy()
        zone = np.r_[m.zone_cell, np.zeros(m.n - m.n_cells, bool)]
        for k in np.nonzero(m.kind != 2)[0]:
            if m.kind[k] == 1: w[k] = m.width[k]
            elif zone[m.a[k]] and zone[m.b[k]] and I[k] > 0: w[k], amp[k] = max(itot * m.h / I[k], m.h), itot
            else: continue
            dt[k] = dc.brooks_dt(amp[k], w[k], T[k]) if amp[k] > 0 else 0.
        rise = dt.copy(); span = np.zeros(len(I))
        for T0 in (2., 3.5, 5., 7., 10., 12., 14., 16., 18., 20., 28., 40., 56., 80.):      # a hot place in copper that is at most T0 above the board: T0, and what its own length adds
            H = np.nonzero(dt > T0)[0]
            if not len(H): break
            _, comp = connected_components(coo_matrix((np.ones(len(H)), (m.a[H], m.b[H])), shape=(m.n, m.n)), directed=False)
            G = collections.defaultdict(list)
            for k in H: G[comp[m.a[k]]].append(k)
            for ks in G.values():
                ks = np.array(ks); tr = ks[m.kind[ks] == 1]; ce = ks[m.kind[ks] == 0]; ln = float(m.length[tr].sum()) if len(tr) else 0.
                if len(ce): ln += float(np.hypot(np.ptp(m.x[m.a[ce]]), np.ptp(m.y[m.a[ce]]))) + m.h
                r = T0 + ends(amp[ks], w[ks], T[ks], ln); better = r < rise[ks]
                rise[ks[better]] = r[better]; span[ks[better]] = ln
        k = int(np.argmax(rise)); r = float(rise[k]); ln = float(span[k])
        if dt[k] <= 0: k = None
        if k is not None: out[short] = (r, "track" if m.kind[k] == 1 else "pour", dc.S.LAYERS[int(m.elayer[k])], float(w[k]), float(amp[k]), ln, (round(float(m.x[m.a[k]]), 2), round(float(m.y[m.a[k]]), 2)))
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("extract"); ap.add_argument("dc"); ap.add_argument("--json"); ap.add_argument("--barrels"); ap.add_argument("-v", action="store_true")
    ap.add_argument("--netlist", default=os.path.join(os.path.dirname(HERE), "hardware", "checks", "netlist.net")); a = ap.parse_args()
    B = dc.Board(a.extract); D = json.load(open(a.dc)); S = lambda n: n.split("/")[-1]
    rows, bad, barrel = [], [], {}

    def seen(res, rail):                             # each via's largest current over the cases
        for q in res.get("via_currents", []):
            k = (q["net"], *q["at"])
            if q["amps"] >= barrel.get(k, dict(amps=-1.))["amps"]: barrel[k] = dict(q, case=rail)

    def row(net, amps, piece, rise, barrel, src, ok):
        rows.append(dict(net=net, amps=amps, piece=piece, rise_K=None if rise is None else round(rise, 1), barrel_A=barrel, held_by=src, ok=bool(ok)))
        if not ok: bad.append(net)
    for c in CASES:
        case = dict(limit_pct=3.0, v=5.0, lumped=[]); case.update(c); case["nets"] = c["nets"]
        try: res, C = dc.run_rail(B, case, case.get("h", .05), 70.0)
        except Exception as e:                       # noqa: BLE001  (a net that does not reach its load)
            for n in c["nets"]: row(n, None, "NOT JOINED: " + str(e)[:60], None, None, c["rail"], False)
            continue
        seen(res, c["rail"])
        itot = sum(q[2] for q in c["sinks"]); H = hottest(C, itot)
        for n in c["nets"]:
            v = max([q["amps"] / max(1., q["drill_mm"] / .3) for q in res["via_currents"] if q["net"] == S(n)] or [0.])   # a jack's wide barrel: per 0.3 mm of drill
            r = H.get(S(n)); amps = max([itot if r is None or r[1] == "pour" else r[4]])
            row(n, round(itot, 2), "-" if r is None else "%s %s %.2f mm, %.1f mm long, %.2f A at %s" % (r[1], r[2], r[3], r[5], r[4], r[6]), 0. if r is None else r[0],
                round(v, 2), "%s: %.0f mV" % (c["rail"], max(q["copper_mv"] for q in res["loads"])), (r is None or r[0] <= 20) and v <= 1.0)
    done = {q["net"] for q in rows}
    for r in D["rails"]:
        seen(r, r["rail"])
        for n in {h["net"] for h in r.get("heat", [])} - done:
            h = max((q for q in r["heat"] if q["net"] == n and "dT_C" in q), key=lambda q: q["dT_C"], default=None)
            v = max([q["amps"] for q in r["via_currents"] if q["net"] == n] or [0.]); t = 0. if h is None else h["dT_C"]
            if h is not None and t > 20:
                run = max([q["length_mm"] for q in r["hot"] if q["what"] == "track" and q["net"] == n] or [99.]); t = min(t, ends(h["amps"], h.get("width_mm") or h["w_eff_mm"], dc.S.CU_T[h["layer"]], run))
            row(n, None if h is None else round(sum(q["ma"] for q in r["loads"]) / 1e3, 2), "-" if h is None else "%s %s %.2f mm at %s" % (h["what"], h["layer"], h.get("width_mm") or h["w_eff_mm"], h["at"]),
                t, round(v, 2), "dc.py " + r["rail"], t <= 20 and v <= 1.0); done.add(n)
    P = power_nets(a.netlist); miss = []
    for n, w in sorted(P.items()):
        if S(n) in {S(q) for q in done}: continue
        for pat, amps, why in SMALL:
            if re.match(pat, S(n)):
                T = [(t[5], t[0]) for t in B.tracks.get(n, [])]
                if amps and T:
                    k = min(T); layer = dc.S.LAYERS[k[1]] if isinstance(k[1], int) else k[1]; t = dc.brooks_dt(amps, k[0], dc.S.CU_T[layer])
                    row(S(n), amps, "narrowest track %s %.2f mm" % (layer, k[0]), t, None, "SMALL: " + why, t <= 20)
                else: row(S(n), amps, "no track" if amps else "-", 0., None, "SMALL: " + why, True)
                break
        else: miss.append(n); row(S(n), None, "IN NO LIST (%s)" % w, None, None, "-", False)
    rows.sort(key=lambda q: (q["ok"], -(q["amps"] or 0)))
    for q in rows:
        if a.v or not q["ok"] or (q["amps"] or 0) >= .5:
            print("%s %-14s %5s A  %-62s %6s K  barrel %-5s %s" % ("ok  " if q["ok"] else "FAIL", q["net"], q["amps"], q["piece"], q["rise_K"], q["barrel_A"], q["held_by"]))
    if a.barrels:
        json.dump(dict(frame="design (tools/board_frame.py: the outline's corner at (25, 25))", solved=sorted({k[0] for k in barrel} | {S(n) for c in CASES for n in c["nets"]}),
                       stated={S(n): amps for n in B.tracks for pat, amps, _ in reversed(SMALL) if re.match(pat, S(n))}, vias=list(barrel.values())), open(a.barrels, "w"), indent=0, default=float)
    if a.json: json.dump(rows, open(a.json, "w"), indent=1, default=float)
    print("power paths: %d nets on supply parts, %d in no list; %d rows, %d fail -> %s" % (len(P), len(miss), len(rows), len(bad), "FAIL" if bad else "PASS"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
