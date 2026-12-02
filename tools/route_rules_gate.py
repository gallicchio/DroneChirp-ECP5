#!/usr/bin/env python3
"""The copper rules of tools/rules_check.py as this board's gate, on a planned or a routed board.

    python3 tools/route_rules_gate.py BOARD.kicad_pcb OUT_DIR [--netlist N.net] [--hw FROZEN_DIR]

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

Writes OUT_DIR/rules.txt (rules_check's own output), rules.json, order_via_in_pad.txt, order_ball_vias.txt,
rules_gate.txt (one line a rule and the verdict).  Exit 1 if a gated rule fails.
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
GATE = ("ep_vias", "gnd_pad_via", "via_size", "netclass", "layer_marks", "fiducials", "launch_void", "edge",
        "fast_via_gnd", "fast_se_via")
LIST = ("via_in_pad",)
REPORT = ("decap", "choke_bypass", "jack_spacing", "float_ctl", "jack_dc", "r_power", "bom")


def main(argv):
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
