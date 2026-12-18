#!/usr/bin/env python3
"""route_drc_gate.py BOARD [--rules DIR] [--refill] [--json OUT] [--base JSON]
   route_drc_gate.py --report DRC.json [--json OUT] [--base JSON]

(Pod agent 24, 2026-12-18: the ECP5's equivalent of the pod's rule 25, tools/rc3/checks.py copper_short; forked under
tools/route_*.)  KiCad's own DRC, errors only: every short, track crossing, clearance and hole-clearance violation
between copper items, gated at 0 and each listed with its nets and position.  The pod added rule 25 after a refill's
tidy laid a 6.6 mm GND join across RX0_P/RX0_N (c7_s3) that only the release's own DRC run would have caught; the
ECP5 has no tools/rc3/checks.py, so the gate is its own tool, and tools/route_gates.sh runs it on pcb_check's report.

BOARD is staged as DroneChirp-ECP5 beside the .kicad_pro and .kicad_dru from DIR (default BOARD's directory);
--refill fills the zones first (a board saved before its fill).  --report reads a DRC report already written (with
errors among its severities: tools/pcb_check.py's --severity-all drc.json).  A run that measured nothing fails: no
report, a report with no violations list, errors not among its severities, or any of the four checks ignored.

--base JSON  an earlier run's --json: the gate is then on the items not in it (same type, nets and position to
             0.01 mm), for a step that must add none to a board that had some (gen/tidy.py on a router's output).
KiCad's DRC lists at most 499 clearance items and 199 of each other kind (drc_engine.cpp's limits): a kind at its
limit is a floor, said so, and with --base the gate cannot pass on it (an item past the limit could be new).
Exit status: 0 PASS, 1 FAIL (an item, or nothing measured), 2 usage."""
import collections, json, os, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import kienv

NAME = "DroneChirp-ECP5"
TYPES = ("shorting_items", "tracks_crossing", "clearance", "hole_clearance")
LIMIT = {"clearance": 499}          # KiCad's EXTENDED_ERROR_LIMIT; every other kind stops at ERROR_LIMIT, 199


def drc(board, rules=None, refill=False):
    board = os.path.abspath(board)
    rules = os.path.abspath(rules or os.path.dirname(board))
    d = tempfile.mkdtemp(prefix="drcgate_")
    try:
        shutil.copy(board, os.path.join(d, NAME + ".kicad_pcb"))
        for ext in (".kicad_pro", ".kicad_dru"):
            src = sorted(f for f in os.listdir(rules) if f.endswith(ext))
            src = [f for f in src if f == NAME + ext] or src
            if not src:
                # the board's clearances are the project's: KiCad's defaults would gate the wrong rules
                raise SystemExit("route_drc_gate: no %s in %s: the run's rules are needed" % (ext, rules))
            shutil.copy(os.path.join(rules, src[0]), os.path.join(d, NAME + ext))
        out = os.path.join(d, "drc.json")
        cmd = kienv.cli() + ["pcb", "drc", "--format", "json", "--severity-error", "--units", "mm", "--output", out] \
            + (["--refill-zones"] if refill else []) + [os.path.join(d, NAME + ".kicad_pcb")]
        r = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, check=False)
        try:
            return json.load(open(out))
        except (OSError, ValueError):
            sys.stderr.write((r.stderr or b"")[-2000:].decode("utf-8", "replace"))
            raise SystemExit("route_drc_gate: kicad-cli wrote no DRC report (exit %s): nothing measured" % r.returncode)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def rows_of(rep):
    """the gated items of a DRC report: [{type, nets, at, what}], or SystemExit when the report measured nothing"""
    if not isinstance(rep, dict) or "violations" not in rep:
        raise SystemExit("route_drc_gate: the report has no violations list: nothing measured")
    sev = rep.get("included_severities")
    if sev is not None and "error" not in sev:
        raise SystemExit("route_drc_gate: the report left errors out (%s): nothing measured" % ",".join(sev))
    off = sorted(c.get("key") for c in rep.get("ignored_checks", []) if c.get("key") in TYPES)
    if off:
        raise SystemExit("route_drc_gate: the rules ignore %s: nothing measured" % ", ".join(off))
    rows = []
    for v in rep["violations"]:
        if v.get("type") not in TYPES or v.get("severity", "error") != "error":
            continue
        items = v.get("items", [])
        nets = []
        for i in items:
            desc = i.get("description", "")
            n = desc.split("[", 1)[1].split("]", 1)[0] if "[" in desc else "?"
            nets.append(n.split("/")[-1] if n.startswith("/") else n)
        p = items[0].get("pos", {}) if items else {}
        rows.append(dict(type=v["type"], nets=nets, at=[round(p.get("x", 0), 2), round(p.get("y", 0), 2)],
                         what=" | ".join(i.get("description", "")[:70] for i in items)))
    return rows


def _key(r):
    return (r["type"], tuple(sorted(r["nets"])), tuple(r["at"]))


def main(a):
    opt = lambda f: a[a.index(f) + 1] if f in a else None
    if not a or (a[0].startswith("-") and "--report" not in a):
        print(__doc__)
        return 2
    try:
        if opt("--report"):
            rep = json.load(open(opt("--report")))
            src = opt("--report")
        else:
            rep = drc(a[0], opt("--rules"), "--refill" in a)
            src = a[0]
        rows = rows_of(rep)
    except (OSError, ValueError) as e:
        print("route_drc_gate: %s: nothing measured" % e, file=sys.stderr)
        return 1
    except SystemExit as e:
        print(e, file=sys.stderr)
        return 1
    by = collections.Counter(r["type"] for r in rows)
    full = sorted(t for t, n in by.items() if n >= LIMIT.get(t, 199))
    gated, what = rows, ""
    if full:
        what = " (%s at KiCad's limit: a floor)" % ", ".join(full)
    if opt("--base"):
        base = {_key(r) for r in json.load(open(opt("--base"))).get("items", [])}
        gated = [r for r in rows if _key(r) not in base]
        what += " (%d not in %s)" % (len(gated), os.path.basename(opt("--base")))
        if full and not gated:
            gated = [dict(type=t, nets=["?"], at=[0, 0], what="at KiCad's limit: new items could be past it") for t in full]
    print("route_drc_gate %s: %d copper shorts, crossings or clearance errors (KiCad's DRC%s)%s: %s" % (
        os.path.basename(src), len(rows), (": " + ", ".join("%s %d" % kv for kv in sorted(by.items()))) if by else "",
        what, "PASS" if not gated else "FAIL"))
    for r in gated[:40]:
        print("  %s %s at (%.2f, %.2f): %s" % (r["type"], "/".join(r["nets"]), r["at"][0], r["at"][1], r["what"]))
    if opt("--json"):
        json.dump(dict(source=os.path.abspath(src), items=rows), open(opt("--json"), "w"), indent=1)
    return 0 if not gated else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
