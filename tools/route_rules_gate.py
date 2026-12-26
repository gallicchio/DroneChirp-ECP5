#!/usr/bin/env python3
"""The copper rules of tools/rules_check.py as this board's gate, on a planned or a routed board.

    python3 tools/route_rules_gate.py BOARD.kicad_pcb OUT_DIR [--netlist N.net] [--hw FROZEN_DIR] [--barrels BARRELS.json]
    python3 tools/route_rules_gate.py --plant RULES.json BARRELS.json      the self-test of via_size's currents

(ECP5 layout agent 12's gates helper, 2026-12-01.)  rules_check.py is shared with the pod and decides each rule's own
status; this file is this board's policy (tools/route_* are forked), so the pod's reports do not change with it:

  gated      ep_vias, gnd_pad_via, via_size, netclass, layer_marks, fiducials, launch_void, edge, fast_via_gnd,
             fast_se_via: FAIL on any failing row, a rule rules_check only reports (gnd_pad_via) included.
             (The coordinator, 2026-12-01: a ground via within 1.5 mm of every ground pad, four under every exposed pad
             that can take them, power and ground vias by role (SIMULATION_PLAN 5: trunks at class size, two a layer
             change and enough for the rail's current; others 0.45/0.25; ball fields 0.30/0.15), a ground via by every
             fast via; the rails helper builds them in the planned copper; this gates them.)
  listed     via_in_pad: holes in pads are allowed (the order is Epoxy Filled & Capped); every one is written to
             OUT_DIR/order_via_in_pad.txt for the order notes; a hole in a pad of ANOTHER net still fails.  And
             via_size's ball-field vias (0.30/0.15, filled and capped) to OUT_DIR/order_ball_vias.txt.
  reported   decap, choke_bypass, jack_spacing, float_ctl (the placement's and the netlist's rules, gated by
             rules_check --placement before the freeze), jack_dc, r_power, bom (read by hand).
pair_planes is run by the gate scripts themselves (tools/pair_planes.py --gate --min-mm 2.0).

via_size by the solved currents (2026-12-25; --barrels, from tools/route_power_paths.py --barrels).  rules_check holds a trunk's layer change
against its rail's WHOLE current, and asks for the class's via and for two of them, because it knows no currents: a branch to one capacitor failed
as "0.70 A of vias for the rail's 2.97 A".  dc.py and route_power_paths.py solve every supply's copper, so here each via of a solved net is held to
its own current: at most 1.0 A in a 0.30 mm hole, 0.7 A in 0.25, smaller holes pro rata (rules_check's own figures, _via_amp), and a layer change
on ONE via to half of that, as nothing carries the current if that barrel is bad.  A net with a stated current (route_power_paths.SMALL) is held
to it at every change.  A net in neither, and any via under 0.30/0.15, fails by rules_check's rule as before.  Without --barrels nothing changes.
The rows it no longer fails for (under the class's size, under 0.45/0.25) are counted in the summary and stay in rules.txt.

Writes OUT_DIR/rules.txt (rules_check's own output), rules.json, order_via_in_pad.txt, order_ball_vias.txt,
rules_gate.txt (one line a rule and the verdict).  Exit 1 if a gated rule fails.
"""
import json
import math
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
GATE = ("ep_vias", "gnd_pad_via", "via_size", "netclass", "layer_marks", "fiducials", "launch_void", "edge",
        "fast_via_gnd", "fast_se_via")
LIST = ("via_in_pad",)
REPORT = ("decap", "choke_bypass", "jack_spacing", "float_ctl", "jack_dc", "r_power", "bom")

LONE = 0.5                                        # of a barrel's rating, where a layer change stands on one via
NEAR = 0.12                                       # mm: the solver sets a via on its grid (0.05 or 0.1 mm cells)
OFFSET = (25.0, 105.0)                            # rules_check's board millimetres = the solver's design frame less this (tools/board_frame.py)

NO_HEAT_VIAS = {("U1305.10", "B3_SW"): "the buck's switch pin, a 0.4 mm strip: vias there would carry its edges to every layer"}


def heat_pads(rule):
    """(2026-12-25) ep_vias' failing rows less the two kinds a via cannot help: a pad that is alone in its net (KiCad's "unconnected-": the LM74800's
    RTN pad, left floating by its data sheet; a via there meets no copper) and NO_HEAT_VIAS, by pad AND net.  (what fails, what is let pass)."""
    bad, free = [], []
    for r in rule["rows"]:
        net = str(r["net"]).split("/")[-1]
        why = "alone in its net, left floating by its data sheet" if net.startswith("unconnected-") else NO_HEAT_VIAS.get((r["what"], net))
        (free if why else bad).append("%s [%s] at %s: %d vias%s" % (r["what"], net, r["at"], r["vias"], "; " + why if why else ""))
    return bad, free


def rating(drill):
    """rules_check._via_amp: amperes in one barrel."""
    return 1.0 if drill >= 0.30 - 1e-6 else 0.7 * min(drill, 0.25) / 0.25


def by_current(rule, B):
    """via_size judged by the solved currents B: (what fails, the summary)."""
    solved, stated = set(B["solved"]), B["stated"]
    at = {}
    for v in B["vias"]:
        at.setdefault(v["net"], []).append((v["at"][0] - OFFSET[0], v["at"][1] - OFFSET[1], v["amps"], v["drill_mm"]))
    bad, n, lone, old = [], 0, 0, {"class": 0, "small": 0}
    for net, vs in sorted(at.items()):
        for x, y, amps, d in vs:
            n += 1
            if amps > rating(min(d, 0.30)) * max(1.0, d / 0.30) + 1e-6:        # (a jack's wide hole: for each 0.30 mm of its drill)
                bad.append("%s via at (%.2f, %.2f): %.2f A in a %.2f mm hole, %.2f A allowed" % (net, x, y, amps, d, rating(d)))
    for r in rule["rows"]:
        role, net = str(r.get("role", "")), r["what"]
        if r.get("info"):
            continue
        if role.startswith("(a) trunk layer change"):
            drills = [float(q.split("/")[1]) for q in r["sizes"]]
            if net in solved:
                if r["vias"] > 1:
                    continue                      # (each of its barrels is held above)
                lone += 1
                near = min(at.get(net, []), key=lambda v: math.hypot(v[0] - r["at"][0], v[1] - r["at"][1]), default=None)
                if near is None or math.hypot(near[0] - r["at"][0], near[1] - r["at"][1]) > NEAR:
                    bad.append("%s via at %s: alone, and not in the solved copper" % (net, r["at"]))
                elif near[2] > LONE * rating(near[3]) + 1e-6:
                    bad.append("%s via at %s: alone with %.2f A in a %.2f mm hole, %.2f A allowed" % (net, r["at"], near[2], near[3], LONE * rating(near[3])))
            elif net in stated:
                lone += r["vias"] == 1
                cap = sum(rating(d) for d in drills) * (LONE if r["vias"] == 1 else 1.0)
                if stated[net] > cap + 1e-6:
                    bad.append("%s vias at %s: %.2f A stated, %.2f A allowed" % (net, r["at"], stated[net], cap))
            else:
                bad.append("%s vias at %s: %s, and no current is solved or stated for the net" % (net, r["at"], r["why"]))
        else:
            size, drill = (float(q) for q in r["via"].split("/"))
            if size < 0.30 - 1e-6 or drill < 0.15 - 1e-6:
                bad.append("%s via at %s: %s, under 0.30/0.15" % (net, r["at"], r["via"]))
            else:
                old["class" if role.startswith("(a)") else "small"] += 1
    return bad, ("%d vias of %d solved nets held to their own current, %d layer changes on one via to half of it: %d over; (not failed: %d trunk vias "
                 "under their class's size, %d others under 0.45/0.25)" % (n, len(at), lone, len(bad), old["class"], old["small"]))


def plant(rules, barrels):
    """by_current on the board's own numbers, and with a fault planted in each kind of row it judges: every one must be found."""
    import copy
    rule, B = json.load(open(rules))["rules"]["via_size"], json.load(open(barrels))
    base = len(by_current(rule, B)[0])
    said = " ".join(by_current(rule, B)[0])                          # (one that passes as it stands)
    lone = next(r for r in rule["rows"] if r.get("vias") == 1 and r["what"] in B["solved"] and not r.get("info") and "%s via at %s" % (r["what"], r["at"]) not in said)
    key = min((v for v in B["vias"] if v["net"] == lone["what"]), key=lambda v: math.hypot(v["at"][0] - OFFSET[0] - lone["at"][0], v["at"][1] - OFFSET[1] - lone["at"][1]))
    k, out = B["vias"].index(key), []

    def fault(what, edit):
        r2, b2 = copy.deepcopy(rule), copy.deepcopy(B)
        edit(r2, b2)
        got = len(by_current(r2, b2)[0]) > base
        out.append(got)
        print("  %-62s %s" % (what, "found" if got else "MISSED"))
    fault("0.6 of its rating in a via that stands alone", lambda r, b: b["vias"][k].update(amps=0.6 * rating(key["drill_mm"])))
    fault("1.1 A in one of several 0.30 mm barrels", lambda r, b: b["vias"].append(dict(net=lone["what"], at=[0, 0], drill_mm=0.3, amps=1.1)))
    fault("a net that nobody solved", lambda r, b: b.update(solved=[n for n in b["solved"] if n != lone["what"]]))
    fault("a stated net with more than its vias carry", lambda r, b: (b.update(solved=[n for n in b["solved"] if n != lone["what"]]), b["stated"].update({lone["what"]: 3.0})))
    fault("a via alone that the solver never saw", lambda r, b: b["vias"].pop(k))
    fault("a via of 0.25/0.10", lambda r, b: r["rows"].append(dict(what="GND", role="(b) other", at=[0, 0], via="0.25/0.10", why="planted")))
    row = lambda what, net: {"rows": [dict(what=what, net=net, at=[0, 0], vias=1)]}
    for what, rows, want in (("a ground pad with one via", row("U104.EP", "GND"), 1), ("the switch pin's pad on another net", row("U1305.10", "GND"), 1),
                             ("another part's pad on the switch node", row("U1306.10", "/Power/B3_SW"), 1)):
        out.append(len(heat_pads(rows)[0]) == want)
        print("  %-62s %s" % (what, "found" if out[-1] else "MISSED"))
    print("route_rules_gate --plant: %d of %d planted faults found" % (sum(out), len(out)))
    return 0 if all(out) else 1


def main(argv):
    if argv[:1] == ["--plant"]:
        return plant(*argv[1:3])
    if len(argv) < 2:
        print(__doc__)
        return 2
    board, out = argv[0], argv[1]
    os.makedirs(out, exist_ok=True)
    opt = lambda k: argv[argv.index(k) + 1] if k in argv else None
    js = os.path.join(out, "rules.json")
    cmd = [sys.executable, os.path.join(HERE, "rules_check.py"), board, "--json", js, "--cache", out, "--name", "DroneChirp-ECP5"]
    nl = opt("--netlist") or (os.path.join(opt("--hw"), "netlist.net") if opt("--hw") else None)
    if nl:
        cmd += ["--netlist", nl]
    cmd += ["--only", ",".join(GATE + LIST + REPORT)]
    pr = subprocess.run(cmd, capture_output=True, text=True)
    open(os.path.join(out, "rules.txt"), "w").write(pr.stdout + pr.stderr)
    if not os.path.exists(js):
        print("rules gate: rules_check did not run (%s)\n%s" % (" ".join(cmd), (pr.stdout + pr.stderr)[-1500:]))
        return 1
    R = json.load(open(js))["rules"]
    lines, bad = [], []
    for name in GATE + LIST + REPORT:
        r = R.get(name)
        if r is None:
            lines.append("%-13s -     not run (see rules.txt)" % name)
            if name in GATE:
                bad.append(name)
            continue
        if name == "via_size":
            with open(os.path.join(out, "order_ball_vias.txt"), "w") as f:
                f.write("# power and ground vias in the ball fields, for the order notes (filled and capped): %s\n" % r["summary"])
                for x in r["rows"]:
                    if str(x.get("role", "")).startswith("(c)"):
                        f.write("%-12s %s at %s\n" % (x["what"], x.get("via"), x.get("at")))
        if name in GATE:
            fail = r["status"] == "FAIL" or (r["status"] == "info" and (r.get("fails") or 0) > 0)
            if r["status"] == "info" and r.get("total") is None:
                fail = True                       # (a gated rule that could not run, no project file or plane map: not a pass)
            if name == "via_size" and opt("--barrels") and r["status"] != "info":
                over, r["summary"] = by_current(r, json.load(open(opt("--barrels"))))
                fail = bool(over)
                open(os.path.join(out, "via_current.txt"), "w").write("\n".join(over + [r["summary"]]) + "\n")
            if name == "ep_vias" and r["status"] != "info":
                over, free = heat_pads(r)
                fail = bool(over)
                r["summary"] = "%d of %d exposed pads and tabs have fewer than two vias of their net; %d more need none: %s" % (len(over), r["total"], len(free), "; ".join(q.split(" at ")[0] for q in free) or "-")
            verdict = "FAIL" if fail else "PASS"
            if fail:
                bad.append(name)
        elif name in LIST:
            verdict = "FAIL" if r["status"] == "FAIL" else "LIST"
            if verdict == "FAIL":
                bad.append(name)
            with open(os.path.join(out, "order_via_in_pad.txt"), "w") as f:
                f.write("# holes with an edge inside an SMD pad's copper, for the order notes (Epoxy Filled & Capped): %s\n"
                        % r["summary"])
                for x in r["rows"]:
                    if x.get("inside"):
                        f.write("%-12s %-30s via %s  hole %.3f mm into the pad%s\n" % (
                            x["what"], str(x["net"]).split("/")[-1], x["via"], x["hole_in_pad_mm"],
                            "  (BGA field)" if x.get("bga_field") else ""))
        else:
            verdict = "note"
        lines.append("%-13s %-4s %s" % (name, verdict, r["summary"]))
    lines.append("rules gate: %d of %d gated rules failing%s -> %s" % (
        len(bad), len(GATE) + len(LIST), (": " + " ".join(bad)) if bad else "", "FAIL" if bad else "PASS"))
    txt = "\n".join(lines) + "\n"
    open(os.path.join(out, "rules_gate.txt"), "w").write(txt)
    sys.stdout.write(txt)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
