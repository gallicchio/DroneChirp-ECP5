#!/usr/bin/env python3
"""Proof that each release gate can fail (CLAUDE_PCB.md: "Plant a bug or two to prove the test can fail").

    python3 mfg/gate_proofs.py [GATE ...] [--scratch DIR] [--keep]      several at once: other gates, another DIR

For every gate in mfg/make_release.GATES (or the ones named), on ONE scratch copy of this repository:
  (a) the control: the gate, run as the release runs it (python3 <its command>, from the copy's root, with the copy's
      own tools), on the unbroken copy; it must exit 0;
  (b) one real defect of the kind the gate exists for is planted in one file of the copy (FAULTS below);
  (c) the gate again: it must exit non-zero, and its output must name the planted fault (an unrelated error is no
      proof);
  (d) the planted file is put back from its backup and its md5 compared with the original's; a gate that took under a
      minute runs its control once more.
The record goes into hardware/checks/gate_proofs.json and gate_proofs.txt (per board, generated): per gate its
command, the md5 of its checker, the fault and the exact change, the control's and the broken run's exit status and
lines, the time and the board file's md5.  A gate with no fault here is listed as having no proof.

The copy (default <tmp>/gate_proofs/<repository name>, or --scratch DIR/<repository name>) holds everything but build/,
.git, datasheets/ and archive/; a file over 100 MB (tools/jlc_cache.json) is a symlink to the original.  A gate that
stops on a missing file of build/ or datasheets/ in its control has that one file copied and runs again (the list goes into
the record).  The Gerbers are plotted into the copy's mfg/release/gerbers as mfg/make_release.main plots them.  Every
file a gate writes (hardware/checks/drc.json, labels.json, launches.json) lands in the copy.  The environment
variables that point a gate at another netlist or config are removed for the runs (ENV_DROP).  The copy is deleted at
the end unless --keep.

Each fault is chosen from the board's own data, so the tool runs unchanged on both DroneChirp boards:
  pcb_check     the longest track segment of a two-pad signal net (no zone on it) is deleted: DRC's unconnected item
                in the drc.json the gate writes must name the net;
  label_check   one line of the first RF jack in gen/silk.py's LABELS whose line is its own is taken off the board's
                silkscreen text;
  net_check     the second hop of the first path in tools/net_check_config.PATHS that crosses from one part to
                another is moved onto GND in the netlist; the path must read BROKEN;
  pin_audit     the first IC supply pin on a 3.3 V-class rail in tools/pin_audit_config.RAILS is moved onto a rail
                above its data-sheet maximum (+5V where there is one); its row must FAIL;
  doc_check     one digit of the first value of the first CLAIM that matches a document is changed; the claim must
                read stale;
  detour_check  a 40 mm out-and-back pair of segments is added to the RF net with the shortest tree, from one of its
                segment ends; the net must FAIL;
  under_metal   (2026-12-24) a track of the first net that is not ground is put under the first jack's rim;
  plug_check    (2026-12-24) a fitted 0402 capacitor is moved into the mouth of the first JST-GH header on the front;
  launch_check  a pad flash (an existing aperture) is added to the plotted In1 Gerber at the centre pin of the first
                SMA in gen/rf_launch.LAUNCH_SMAS ("the ring is back");
  paste_check   (2026-12-24) paste is flashed on the first front pad of the first part that is not fitted;
  order_notes   (2026-12-24) the PCB Remark of the notes in mfg/release/ is made 201 characters long;
  stock_check   (2026-12-24) a BOM line gets the code of a part of which JLCPCB has none;
  pair_skew     (make_release's skew_gate, sim/pair_skew.py --gate, proved beside GATES under this name) the longest
                segment of the P leg's first net of the first pair in PAIRS_BY_BOARD is bent ZIG_MM out at its middle;
                the pair's row must FAIL.
gen/board_info.GATE_FAULTS, optional, overrides a choice: {"pcb_check": {"net": NAME}, "label_check": {"jack": REF},
"net_check": {"path": NAME}, "pin_audit": {"ref": REF, "pin": PIN, "to": NET}, "doc_check": {"claim": WHAT},
"detour_check": {"net": NAME}, "launch_check": {"sma": REF}, "pair_skew": {"pair": NAME}}.

mfg/make_release.py calls check(gate_names) -> (missing, lines): `missing` the gates with no valid proof (none
recorded; its control failed; its fault passed or failed on something else; or its checker's md5 is no longer the
current file's), `lines` one line per gate for the release notes.

2026-12-01: written by the gate-proof helper of the pod's release (RC2.1).
"""
import datetime, hashlib, json, math, os, re, shutil, subprocess, sys, textwrap, time, uuid

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
NAME = os.path.basename(ROOT)
NICE = ["nice", "-n", "15"]
EXCLUDE = ("build", ".git", "datasheets", "archive")       # not copied (top level)
LINK_OVER = 100 << 20                                      # a file larger than this is symlinked, not copied
ENV_DROP = ("NET_CHECK_NETLIST", "NET_CHECK_CONFIG", "PIN_AUDIT_NETLIST", "DOC_CHECK_CONFIG", "GPIBRIDGE_VARIANT",
            "DRONECHIRP_REV")
BUILD_SEED = 5 << 20                                       # build/'s top-level files under this are copied
ZIG_MM = 4.0                                               # pair_skew: how far a P-leg segment is bent out
STUB_MM = 40.0                                             # detour_check: the out-and-back stub's length


# ---- the record, and check() for mfg/make_release.py --------------------------------------------------------------
def checks_dir():
    try:
        if os.path.join(ROOT, "gen") not in sys.path:
            sys.path.insert(0, os.path.join(ROOT, "gen"))
        import board_info as BI
        return BI.CHECKS
    except Exception:
        return os.path.join(ROOT, "hardware", "checks")


def record_paths():
    d = checks_dir()
    return os.path.join(d, "gate_proofs.json"), os.path.join(d, "gate_proofs.txt")


def md5(path):
    h = hashlib.md5()
    with open(path, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def load_record(path=None):
    path = path or record_paths()[0]
    try:
        return json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        return {"gates": {}}


def problems_of(p):
    """Why a recorded proof is not valid now ([] when it is)."""
    why = []
    if (p.get("control") or {}).get("exit") != 0:
        why.append("its control did not pass on the unbroken board (exit %s)" % (p.get("control") or {}).get("exit"))
    b = p.get("broken") or {}
    if b.get("exit") in (0, None):
        why.append("the planted fault did not fail it" if b else "no fault was planted")
    elif not b.get("named"):
        why.append("it failed, but no line of its output names the planted fault")
    if not why and p.get("ok") is False:
        why.append(p.get("problem") or "the proof run marked it not proved")
    chk = p.get("checker")
    cur = md5(os.path.join(ROOT, chk)) if chk and os.path.isfile(os.path.join(ROOT, chk)) else None
    if cur is None:
        why.append("its checker %s is not in this repository" % chk)
    elif cur != p.get("checker_md5"):
        why.append("%s has changed since the proof (md5 %s then, %s now)" % (chk, (p.get("checker_md5") or "?")[:8], cur[:8]))
    return why


def check(gate_names, record=None):
    """(missing, lines): the gates in gate_names with no valid proof in hardware/checks/gate_proofs.json, and one line
    per gate for the release notes.  Valid: the control passed, the planted fault failed the gate with a line naming
    it, and the checker's md5 is the current file's.  A config's md5 (inputs_md5: tools/pin_audit_config.py) is
    recorded, not compared."""
    rec = load_record(record)
    gates = rec.get("gates", {})
    missing, lines = [], []
    for name in gate_names:
        p = gates.get(name)
        if not p:
            missing.append(name)
            lines.append("%s: NO PROOF that it can fail (none in %s; mfg/gate_proofs.py writes them)"
                         % (name, os.path.relpath(record or record_paths()[0], ROOT)))
            continue
        why = problems_of(p)
        if why:
            missing.append(name)
            lines.append("%s: proof of %s NOT VALID: %s" % (name, p.get("when", "?"), "; ".join(why)))
            continue
        lines.append("%s: can fail, proved %s on board md5 %s: %s -> exit %d, \"%s\"; control exit 0" % (
            name, p["when"], p.get("board_md5", "?")[:8], p["fault"], p["broken"]["exit"],
            p["broken"]["named"][0].strip()[:140]))
    return missing, lines


def record_one(rec, name, proof):
    """(2026-12-25) One gate's proof into the record as it is on disk now, under a lock: several runs of this tool, each on
    some of the gates and with its own --scratch, then share one record.  rec's own head and list of gates count."""
    import fcntl
    js, _ = record_paths()
    os.makedirs(os.path.dirname(js), exist_ok=True)
    lock = os.open(os.path.dirname(js), os.O_RDONLY)            # (the folder itself: no lock file to leave behind)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX)
        cur = load_record()
        gates = {g: p for g, p in cur.get("gates", {}).items() if g in rec["gate_order"]}
        gates.pop(name, None)
        if proof is not None:
            gates[name] = proof
        rec["gates"] = gates
        write_record(rec)
    finally:
        os.close(lock)


def write_record(rec):
    js, txt = record_paths()
    os.makedirs(os.path.dirname(js), exist_ok=True)
    rec["updated"] = now()
    tmp = js + ".tmp"
    json.dump(rec, open(tmp, "w", encoding="utf-8"), indent=1)
    os.replace(tmp, js)
    out = ["Release gate proofs for %s (mfg/gate_proofs.py; updated %s)" % (rec.get("board", NAME), rec["updated"]),
           "Each gate: its control on an unbroken scratch copy must pass; one planted fault must fail it, by name.", ""]
    names = rec.get("gate_order") or sorted(rec.get("gates", {}))
    for name in names:
        p = rec["gates"].get(name)
        if not p:
            out += ["== %s: NO PROOF (%s)" % (name, rec.get("no_fault", {}).get(name, "no fault defined")), ""]
            continue
        why = problems_of(p)
        out.append("== %s: %s" % (name, "PROVED" if not why else "NOT PROVED: " + "; ".join(why)))
        out.append("   command:  python3 %s" % p["command"])
        out.append("   checker:  %s md5 %s; %s" % (p["checker"], p["checker_md5"],
                                                   ", ".join("%s md5 %s" % kv for kv in sorted(p.get("inputs_md5", {}).items())) or "no config"))
        out.append("   when:     %s; board %s md5 %s" % (p["when"], p.get("board_file", "?"), p.get("board_md5", "?")))
        c = p.get("control") or {}
        out.append("   control:  exit %s, %.0f s: %s" % (c.get("exit"), c.get("seconds", 0), c.get("last", "")))
        if p.get("build_inputs"):
            out.append("             (build/ inputs copied in for it: %s)" % ", ".join(p["build_inputs"]))
        if c.get("exit") != 0 and c.get("tail"):
            out += ["             | " + l for l in c["tail"].splitlines()[-25:]]
        if p.get("fault"):
            out.append("   fault:    %s" % p["fault"])
            out.append("   file:     %s" % p["file"])
            out += ["   change:   " + l if i == 0 else "             " + l for i, l in enumerate(p["change"].splitlines())]
        b = p.get("broken") or {}
        if b:
            out.append("   broken:   exit %s, %.0f s: %s" % (b.get("exit"), b.get("seconds", 0), b.get("last", "")))
            for l in b.get("named", []):
                out.append("   names it: %s" % l.strip())
            for l in b.get("context", []):
                out.append("   context:  %s" % l.strip())
        r = p.get("restored") or {}
        if r:
            out.append("   restored: md5 %s%s" % ("matches the original" if r.get("md5_ok") else "DIFFERS",
                                                  "; control again exit %s" % r["control_exit"] if r.get("control_exit") is not None else ""))
        if p.get("problem"):
            out.append("   problem:  %s" % p["problem"])
        out.append("")
    open(txt, "w", encoding="utf-8").write("\n".join(out))


# ---- the scratch copy ---------------------------------------------------------------------------------------------
def now():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def say(msg):
    print("[%s] %s" % (datetime.datetime.now().strftime("%H:%M:%S"), msg), flush=True)


def gate_env():
    env = {k: v for k, v in os.environ.items() if k not in ENV_DROP}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


def make_copy(copy):
    if os.path.lexists(copy):
        shutil.rmtree(copy)
    os.makedirs(copy)
    big = []
    for d, dirs, files in os.walk(ROOT):
        if d == ROOT:
            dirs[:] = [x for x in dirs if x not in EXCLUDE]
        dirs[:] = [x for x in dirs if x != "__pycache__"]
        for f in files:
            p = os.path.join(d, f)
            if not os.path.islink(p) and os.path.getsize(p) > LINK_OVER:
                big.append(os.path.relpath(p, ROOT))
    ex = ["--exclude=/%s" % x for x in EXCLUDE] + ["--exclude=__pycache__"] + ["--exclude=/%s" % b for b in big]
    subprocess.run(NICE + ["rsync", "-a"] + ex + [ROOT + "/", copy + "/"], check=True)
    os.makedirs(os.path.join(copy, "build"), exist_ok=True)
    for b in big:
        os.symlink(os.path.join(ROOT, b), os.path.join(copy, b))
    # build/'s top-level files under BUILD_SEED bytes (the budget, the placement, the cost estimate ... that the gates
    # read; 71 MB on the pod); a deeper one is copied when a control stops on it (fetch_build_inputs)
    seed = [f for f in os.listdir(os.path.join(ROOT, "build")) if os.path.isfile(os.path.join(ROOT, "build", f))
            and not os.path.islink(os.path.join(ROOT, "build", f))
            and os.path.getsize(os.path.join(ROOT, "build", f)) < BUILD_SEED] if os.path.isdir(os.path.join(ROOT, "build")) else []
    if seed:
        subprocess.run(NICE + ["rsync", "-a", "--max-size=%d" % (BUILD_SEED - 1), "--exclude=*/", ROOT + "/build/",
                               copy + "/build/"], check=True)
    return big, len(seed)


PRE = ("import sys, os, json\nsys.path[:0] = [os.path.join(os.getcwd(), d) for d in ('mfg', 'tools', 'gen', 'sim')]\n"
       "def emit(x):\n    print('@@JSON@@' + json.dumps(x))\n")


def in_copy(copy, code, python=None):
    """Run a snippet of Python in the copy (its own modules) and return what it emit()s."""
    r = subprocess.run(NICE + (python or [sys.executable]) + ["-c", PRE + textwrap.dedent(code)], cwd=copy,
                       env=gate_env(), capture_output=True, text=True)
    for l in r.stdout.splitlines():
        if l.startswith("@@JSON@@"):
            return json.loads(l[8:])
    raise RuntimeError("in the copy, exit %d:\n%s\n%s%s" % (r.returncode, textwrap.dedent(code)[:300], r.stdout[-3000:],
                                                            r.stderr[-3000:]))


def plot_gerbers(copy):
    """The Gerbers and drill files into the copy's mfg/release/gerbers, as mfg/make_release.main plots them."""
    return in_copy(copy, """
        import shutil, kienv, board_info as BI, make_release as M
        g = os.path.join(M.OUT, "gerbers")
        shutil.rmtree(g, ignore_errors=True)
        os.makedirs(g)
        M.plot(g)
        emit(dict(gerbers=g, files=sorted(os.listdir(g))))
    """)


def run_gate(copy, cmd):
    t0 = time.time()
    r = subprocess.run(NICE + [sys.executable] + cmd, cwd=copy, env=gate_env(), capture_output=True, text=True)
    text = r.stdout + r.stderr
    last = next((l.strip() for l in reversed(text.splitlines()) if l.strip()), "(it printed nothing)")
    return dict(exit=r.returncode, last=last[:300], seconds=round(time.time() - t0, 1)), text


def fetch_build_inputs(copy, text):
    """A gate that stopped on a missing file of build/ or datasheets/ (not copied): copy that file in from the original."""
    got = []
    for p in set(re.findall(r"No such file or directory: '([^']+)'", text)):
        p = os.path.normpath(os.path.join(copy, p))
        rel = os.path.relpath(p, copy)
        if not rel.startswith(("build" + os.sep, "datasheets" + os.sep)) or os.path.exists(p):
            continue
        src = os.path.join(ROOT, rel)
        if os.path.isfile(src) and os.path.getsize(src) < LINK_OVER:
            os.makedirs(os.path.dirname(p), exist_ok=True)
            shutil.copy2(src, p)
            got.append(rel)
    return got


def control(copy, cmd):
    fetched = []
    for _ in range(25):
        res, text = run_gate(copy, cmd)
        got = [] if res["exit"] == 0 else fetch_build_inputs(copy, text)
        if not got:
            return res, text, fetched
        fetched += got
        say("   (copied build input(s) into the copy: %s)" % ", ".join(got))
    return res, text, fetched


# ---- board-file helpers -------------------------------------------------------------------------------------------
SEG_RX = re.compile(r"\n\t\(segment\n(.*?)\n\t\)", re.S)


def net_names(text):
    """KiCad <= 8 numbers its nets ((net 12) in an item, (net 12 "name") in the table): code -> name."""
    return dict(re.findall(r'^\t\(net (\d+) "((?:[^"\\]|\\.)*)"\)', text, re.M))


def segments(text):
    codes = net_names(text)
    out = []
    for m in SEG_RX.finditer(text):
        b = m.group(1)
        s = re.search(r"\(start ([-\d.]+) ([-\d.]+)\)", b)
        e = re.search(r"\(end ([-\d.]+) ([-\d.]+)\)", b)
        n = re.search(r'\(net "((?:[^"\\]|\\.)*)"\)', b) or re.search(r"\(net (\d+)\)", b)
        if not (s and e and n):
            continue
        net = n.group(1) if n.re.pattern.startswith(r'\(net "') else codes.get(n.group(1), n.group(1))
        a, z = (float(s.group(1)), float(s.group(2))), (float(e.group(1)), float(e.group(2)))
        out.append(dict(span=m.span(), body=b, start=a, end=z, net=net, len=((a[0] - z[0]) ** 2 + (a[1] - z[1]) ** 2) ** 0.5,
                        layer=re.search(r'\(layer "([^"]+)"\)', b).group(1), width=re.search(r"\(width ([\d.]+)\)", b).group(1),
                        line=text.count("\n", 0, m.start()) + 2))
    return out


def rail(net):
    s = net.split("/")[-1]
    return s.startswith(("+", "-")) or s in ("GND", "VIO") or s.startswith("unconnected")


def ctx_board(copy):
    return in_copy(copy, """
        import board_info as BI
        emit(dict(pcb=os.path.relpath(BI.PCB), checks=os.path.relpath(BI.CHECKS), name=BI.NAME,
                  faults=getattr(BI, "GATE_FAULTS", {}) or {}))
    """)


# ---- the faults: each returns the plan (file, fault, change, the new text, a test of a line naming it) -------------
def fault_pcb_check(copy, ov, ctx):
    pcb = os.path.join(copy, ctx["pcb"])
    text = open(pcb, encoding="utf-8").read()
    pads = in_copy(copy, """
        import detour_check as D, board_info as BI
        emit({k: len(v["pads"]) for k, v in D.nets(BI.PCB).items()})
    """)
    zones = set()
    for z in re.finditer(r"\n\t\(zone\n(.*?)\n\t\)", text, re.S):
        n = re.search(r'\n\t\t\(net "((?:[^"\\]|\\.)*)"\)', "\n" + z.group(1))
        if n:
            zones.add(n.group(1))
    segs = segments(text)
    by = {}
    for s in segs:
        by.setdefault(s["net"], []).append(s)
    if ov.get("net"):
        cands = [ov["net"]] if ov["net"] in by else []
    else:
        cands = [n for n in by if not rail(n) and pads.get(n) == 2 and n not in zones]
    if not cands:
        raise RuntimeError("no two-pad signal net with track and no zone on the board")
    net = max(cands, key=lambda n: (max(s["len"] for s in by[n]), n))
    seg = max(by[net], key=lambda s: s["len"])
    new = text[:seg["span"][0]] + text[seg["span"][1]:]
    short = net.split("/")[-1]
    drc = os.path.join(copy, ctx["checks"], "drc.json")

    def named(out):
        try:
            d = json.load(open(drc))
        except (OSError, ValueError):
            return [], []
        hits = []
        for v in d.get("unconnected_items", []):
            descs = [it.get("description", "") for it in v.get("items", [])]
            if any("[%s]" % net in x or (short + "]") in x for x in descs):
                hits.append("drc.json unconnected_items: %s: %s" % (v.get("description", ""), " / ".join(descs)))
        ctxl = [l for l in out.splitlines() if "unconnected" in l or l.startswith("DRC")]
        return hits, ctxl
    return dict(file=ctx["pcb"], new=new,
                fault="one track segment of the signal net %s (two pads, no zone), its longest, %.2f mm on %s, deleted: "
                      "the net is cut in two" % (net, seg["len"], seg["layer"]),
                change="line %d: deleted (segment (start %g %g) (end %g %g) (width %s) (layer \"%s\") (net \"%s\") %s)" % (
                    seg["line"], seg["start"][0], seg["start"][1], seg["end"][0], seg["end"][1], seg["width"], seg["layer"],
                    net, re.search(r'\(uuid "[^"]*"\)', seg["body"]).group(0) if "uuid" in seg["body"] else ""),
                named=named)


def silk_labels(copy):
    """gen/silk.py's LABELS: read as a literal from the file (silk.py imports pcbnew), else imported in KiCad's Python."""
    import ast
    src = open(os.path.join(copy, "gen", "silk.py"), encoding="utf-8").read()
    for node in ast.parse(src).body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "LABELS" for t in node.targets):
            try:
                return ast.literal_eval(node.value)
            except ValueError:
                break
    py = in_copy(copy, "import kienv\nemit(kienv.python())")
    return in_copy(copy, "import silk\nemit(silk.LABELS)", python=py)


def fault_label_check(copy, ov, ctx):
    pcb = os.path.join(copy, ctx["pcb"])
    text = open(pcb, encoding="utf-8").read()
    labels = silk_labels(copy)
    texts = []
    for m in re.finditer(r'\n\t\(gr_text "((?:[^"\\]|\\.)*)"', text):
        lines = [x.replace('\\"', '"').replace("\\\\", "\\") for x in m.group(1).split("\\n")]
        texts.append((m, lines))
    order = ([ov["jack"]] if ov.get("jack") in labels else []) + [r for r in labels if r != ov.get("jack")]
    for ref in order:
        for k, line in enumerate(labels[ref]):
            if sum(line in v for v in labels.values()) != 1:
                continue                       # a line other jacks print too (a shared limit): not this one's alone
            hits = [(m, lines) for m, lines in texts if line in lines]
            if len(hits) != 1:
                continue
            m, lines = hits[0]
            rest = [x for x in lines if x != line]
            if rest:
                enc = "\\n".join(x.replace("\\", "\\\\").replace('"', '\\"') for x in rest)
                new = text[:m.start(1)] + enc + text[m.end(1):]
                change = 'line %d: (gr_text "%s" ...) -> (gr_text "%s" ...)' % (
                    text.count("\n", 0, m.start()) + 2, m.group(1), enc)
            else:
                end = text.index("\n\t)", m.end()) + 3
                new = text[:m.start()] + text[end:]
                change = 'line %d: deleted (gr_text "%s" ...)' % (text.count("\n", 0, m.start()) + 2, m.group(1))

            def named(out, ref=ref, line=line):
                return [l for l in out.splitlines() if "FAIL" in l and (ref + ":") in l and line in l], []
            return dict(file=ctx["pcb"], new=new, named=named, change=change,
                        fault="the RF jack %s's silkscreen line %d, \"%s\", taken off the board (its label text %s)" % (
                            ref, k + 1, line, "keeps only %s" % " / ".join(rest) if rest else "deleted"))
    raise RuntimeError("no RF jack in gen/silk.py's LABELS with a line of its own printed once on the board")


def move_node(text, ref, pin, to):
    """The netlist with (ref, pin)'s node moved into the net `to`: (new text, the net it left)."""
    node = re.compile(r'[ \t]*\(node\s+\(ref "%s"\)\s+\(pin "%s"\)(?:\s+\((?:pinfunction|pintype) "(?:[^"\\]|\\.)*"\))*\s*\)\n'
                      % (re.escape(ref), re.escape(pin)))
    m = node.search(text)
    if not m:
        raise RuntimeError("%s pin %s is not in the netlist" % (ref, pin))
    head = text.rfind("(name ", 0, m.start())
    left = re.match(r'\(name "((?:[^"\\]|\\.)*)"\)', text[head:]).group(1)
    nodetext = m.group(0)
    t = text[:m.start()] + text[m.end():]
    tgt = re.search(r'\(net\s+\(code "[^"]*"\)\s+\(name "%s"\)(?:\s+\(class "[^"]*"\))?[ \t]*\n' % re.escape(to), t)
    if not tgt:
        raise RuntimeError("no net %s in the netlist" % to)
    return t[:tgt.end()] + nodetext + t[tgt.end():], left


def fault_net_check(copy, ov, ctx):
    got = in_copy(copy, """
        import importlib, net_check as NC
        C = importlib.import_module("net_check_config")
        path = getattr(C, "NETLIST", os.path.join("hardware", "checks", "netlist.net"))
        B = NC.Board(os.path.join(os.getcwd(), path))
        want = %r
        names = ([want] if want in C.PATHS else []) + [k for k in C.PATHS if k != want]
        for name in names:
            hops = [tuple(h) for h in C.PATHS[name]]
            for a, b in zip(hops, hops[1:]):
                if a[0] == b[0] or a[0].startswith("=") or b[0].startswith("=") or str(a[1]).startswith("=") \\
                        or str(b[1]).startswith("="):
                    continue
                if (a[0], a[1]) not in B.pin_net or (b[0], b[1]) not in B.pin_net:
                    continue
                if B.pin_net[(b[0], b[1])] == "GND" or "GND" not in B.nets:
                    continue
                emit(dict(path=name, a=list(a[:2]), ref=b[0], pin=b[1], net=B.pin_net[(b[0], b[1])], to="GND",
                          netlist=path))
                raise SystemExit(0)
        emit(None)
    """ % ov.get("path"))
    if not got:
        raise RuntimeError("no path in tools/net_check_config.PATHS with a hop from one part to another")
    nl = os.path.join(copy, got["netlist"])
    new, left = move_node(open(nl, encoding="utf-8").read(), got["ref"], got["pin"], got["to"])
    rx = re.compile(r"^\s*%s\s+BROKEN:" % re.escape(got["path"]))

    def named(out):
        return [l for l in out.splitlines() if rx.match(l)], [l for l in out.splitlines() if "ONE-PIN" in l][:3]
    return dict(file=os.path.relpath(nl, copy), new=new, named=named,
                fault="%s pin %s, the hop after %s.%s on the path '%s', moved from %s onto %s in the netlist: the path "
                      "is cut" % (got["ref"], got["pin"], got["a"][0], got["a"][1], got["path"], got["net"], got["to"]),
                change='(node (ref "%s") (pin "%s") ...) moved out of (net (name "%s")) into (net (name "%s"))'
                       % (got["ref"], got["pin"], left, got["to"]))


def fault_pin_audit(copy, ov, ctx, cmd):
    cfg = next(a for a in cmd[1:] if a.endswith(".py"))
    got = in_copy(copy, """
        import re, pin_audit as PA
        cfg = PA.load_config(%r)
        p = cfg.NETLIST if os.path.isabs(cfg.NETLIST) else os.path.join(os.path.dirname(os.path.abspath(%r)), cfg.NETLIST)
        comps, nets, pins = PA.read_netlist(p)
        ov = %r
        R = cfg.RAILS
        def nat(r):
            return (re.sub(r"\\d", "", r), int(re.sub(r"\\D", "", r) or 0))
        cands = []
        for (ref, pin), (net, func, typ) in sorted(pins.items(), key=lambda kv: (nat(kv[0][0]), len(kv[0][1]), kv[0][1])):
            if ov.get("ref") and (ref, pin) != (ov["ref"], str(ov.get("pin"))):
                continue
            if not re.match(r"^(U|IC)\\d", ref) or comps.get(ref, {}).get("dnp"):
                continue
            t = PA.table_for(cfg.PARTS, comps.get(ref, {}).get("value", ""))
            if not t or pin not in t or t[pin][0] == "NC" or t[pin][1] is None:
                continue
            name, lo, hi, src = t[pin]
            if not (net in R and lo > 0 and lo - 1e-9 <= R[net][0] and R[net][1] <= hi + 1e-9 and 3.0 <= R[net][0] <= 3.6):
                if not ov.get("ref"):
                    continue
            ups = sorted((n for n in R if R[n][0] > hi + 0.1), key=lambda n: (n != (ov.get("to") or "+5V"), -R[n][0]))
            if not ups:
                continue
            emit(dict(ref=ref, pin=pin, func=name, net=net, rng=[lo, hi], rail=R.get(net), to=ups[0], to_rng=R[ups[0]],
                      value=comps[ref]["value"], netlist=os.path.relpath(p), src=src))
            raise SystemExit(0)
        emit(None)
    """ % (cfg, cfg, ov))
    if not got:
        raise RuntimeError("no IC supply pin on a 3.3 V rail with a higher rail in RAILS")
    nl = os.path.join(copy, got["netlist"])
    new, left = move_node(open(nl, encoding="utf-8").read(), got["ref"], got["pin"], got["to"])

    def named(out):
        return [l for l in out.splitlines() if re.match(r"^FAIL\s+%s\s" % re.escape(got["ref"]), l)
                and re.search(r"\s%s\s" % re.escape(got["pin"]), l) and got["to"] in l], \
               [l for l in out.splitlines() if l.startswith("RESULT")]
    return dict(file=os.path.relpath(nl, copy), new=new, named=named,
                fault="%s (%s) pin %s, %s (%s-%s V by its data sheet), moved from %s onto %s (%s-%s V) in the netlist"
                      % (got["ref"], got["value"], got["pin"], got["func"], got["rng"][0], got["rng"][1], got["net"],
                         got["to"], got["to_rng"][0], got["to_rng"][1]),
                change='(node (ref "%s") (pin "%s") ...) moved out of (net (name "%s")) into (net (name "%s"))'
                       % (got["ref"], got["pin"], left, got["to"]))


def fault_doc_check(copy, ov, ctx):
    got = in_copy(copy, """
        import importlib, re
        C = importlib.import_module("doc_check_config")
        want_claim = %r
        claims = sorted(C.CLAIMS, key=lambda c: c[0] != want_claim) if want_claim else C.CLAIMS
        def mutate(g):
            i = max(i for i, ch in enumerate(g) if ch.isdigit())
            return g[:i] + str((int(g[i]) + 1) %% 10) + g[i + 1:]
        for what, rx, docs, want in claims:
            if callable(want):
                continue
            for d in docs or C.DOCS:
                text = open(d, encoding="utf-8").read()
                m = next(re.finditer(rx, text), None)
                if not m:
                    continue
                for gi, w in enumerate(want):
                    g = m.group(gi + 1)
                    if w is None or g is None or g != w or not any(ch.isdigit() for ch in g):
                        continue
                    new = mutate(g)
                    t2 = text[:m.start(gi + 1)] + new + text[m.end(gi + 1):]
                    m2 = next((x for x in re.finditer(rx, t2) if x.start() == m.start()), None)
                    if not m2 or m2.group(gi + 1) != new:
                        continue
                    emit(dict(what=what, doc=d, line=text.count("\\n", 0, m.start()) + 1, old=g, new=new,
                              start=m.start(gi + 1), end=m.end(gi + 1), quote=re.sub(r"\\s+", " ", m.group(0))[:120],
                              quote2=re.sub(r"\\s+", " ", m2.group(0))[:120]))
                    raise SystemExit(0)
        emit(None)
    """ % ov.get("claim"))
    if not got:
        raise RuntimeError("no CLAIM in tools/doc_check_config.py with a number that matches a document now")
    path = os.path.join(copy, got["doc"])
    text = open(path, encoding="utf-8").read()
    assert text[got["start"]:got["end"]] == got["old"]
    new = text[:got["start"]] + got["new"] + text[got["end"]:]
    head = "%s:%d: %s: reads" % (got["doc"], got["line"], got["what"])

    def named(out):
        return [l for l in out.splitlines() if l.startswith(head)], [l for l in out.splitlines() if l.startswith("doc check:")]
    return dict(file=got["doc"], new=new, named=named,
                fault="the claim '%s' in %s line %d made stale: %s where the build says %s"
                      % (got["what"], got["doc"], got["line"], got["new"], got["old"]),
                change="line %d: \"%s\" -> \"%s\"" % (got["line"], got["quote"], got["quote2"]))


def fault_detour_check(copy, ov, ctx):
    rows = in_copy(copy, """
        import detour_check as D, board_info as BI
        out = []
        for name, e in D.nets(BI.PCB).items():
            if name.startswith(("+", "GND")) or not e["track"] or not e["rf"]:
                continue
            tree = D.mst(e["pads"])
            if tree > 0:
                out.append([name, e["track"], tree])
        emit(dict(rows=out, ratio=D.RF_RATIO, extra=D.RF_EXTRA_MM))
    """)
    pcb = os.path.join(copy, ctx["pcb"])
    text = open(pcb, encoding="utf-8").read()
    segs = segments(text)
    have = {s["net"] for s in segs}
    rows = [r for r in rows["rows"] if r[0] in have]
    if ov.get("net"):
        rows = [r for r in rows if r[0] == ov["net"]]
    if not rows:
        raise RuntimeError("no routed RF net on the board")
    net, track, tree = min(rows, key=lambda r: (r[2], r[0]))
    seg = next(s for s in segs if s["net"] == net)
    (x0, y0), (x1, y1) = seg["start"], seg["end"]
    L = seg["len"] or 1.0
    ux, uy = ((x1 - x0) / L, (y1 - y0) / L) if seg["len"] else (1.0, 0.0)
    far = (round(x1 + STUB_MM * ux, 4), round(y1 + STUB_MM * uy, 4))
    net_tok = re.search(r'\(net (?:"(?:[^"\\]|\\.)*"|\d+)\)', seg["body"]).group(0)

    def block(a, b):
        return ('\n\t(segment\n\t\t(start %g %g)\n\t\t(end %g %g)\n\t\t(width %s)\n\t\t(layer "%s")\n\t\t%s\n'
                '\t\t(uuid "%s")\n\t)' % (a[0], a[1], b[0], b[1], seg["width"], seg["layer"], net_tok, uuid.uuid4()))
    add = block((x1, y1), far) + block(far, (x1, y1))
    new = text[:seg["span"][1]] + add + text[seg["span"][1]:]

    def named(out):
        return [l for l in out.splitlines() if l.rstrip().endswith(net + "   <- RF: FAIL")], \
               [l for l in out.splitlines() if "detoured" in l]
    return dict(file=ctx["pcb"], new=new, named=named,
                fault="a %g mm out-and-back pair of segments added to the RF net %s (track %.1f mm, tree %.1f mm) at its "
                      "segment end (%g, %g) on %s" % (STUB_MM, net, track, tree, x1, y1, seg["layer"]),
                change="after line %d, two segments added: (start %g %g) (end %g %g) and back, width %s, layer %s, %s"
                       % (seg["line"], x1, y1, far[0], far[1], seg["width"], seg["layer"], net_tok))


def fault_launch_check(copy, ov, ctx, gdir):
    got = in_copy(copy, """
        import launch_check as L, board_info as BI
        try:
            import rf_launch as RS
        except ImportError:
            import routes as RS
        pads = L.pad_centres(BI.PCB)
        emit([[r] + list(pads[(r, "1")][:2]) for r in RS.LAUNCH_SMAS if (r, "1") in pads])
    """)
    if ov.get("sma"):
        got = [g for g in got if g[0] == ov["sma"]]
    if not got:
        raise RuntimeError("no SMA of LAUNCH_SMAS on the board")
    ref, x, y = got[0]
    names = [f for f in sorted(os.listdir(gdir)) if "In1_Cu" in f and not f.lower().endswith((".drl", ".gbrjob"))]
    if len(names) != 1:
        raise RuntimeError("the In1 Gerber in %s: %s" % (gdir, names or "none"))
    path = os.path.join(gdir, names[0])
    text = open(path, encoding="utf-8").read()
    fs = re.search(r"%FSLAX(\d)(\d)Y(\d)(\d)\*%", text)
    sc = 10 ** int(fs.group(2))
    aps = re.findall(r"%ADD(\d+)C,([\d.]+)", text) or re.findall(r"%ADD(\d+)([A-Z]),", text)
    ap = aps[0]
    end = text.rindex("M02*")
    add = "%%LPD*%%\nD%s*\nX%dY%dD03*\n" % (ap[0], round(x * sc), round(y * sc))
    new = text[:end] + add + text[end:]

    def named(out):
        return [l for l in out.splitlines() if (ref + " centre pin: a pad flash on In1_Cu") in l], \
               [l for l in out.splitlines() if l.startswith("launch_check:")]
    return dict(file=os.path.relpath(path, copy), new=new, named=named,
                fault="copper flashed at the SMA %s's centre pin (%.3f, %.3f) on the plotted In1 Gerber, with its "
                      "aperture D%s (%s): a pad ring inside the launch's antipad" % (ref, x, y, ap[0], ap[1]),
                change="before M02*: " + add.strip().replace("\n", " "))


def fault_under_metal(copy, ov, ctx):
    """A short track under the rim of a jack, 1.5 mm beside its pin: on the metal (1.15 to 1.8 mm) and between the legs' pads,
    on a side where no track or via is near.  (KiCad gives what touches a pad or a track that one's net when it loads the
    board: beside the jack's own line the planted track became that line, and the gate rightly let it pass, 2026-12-25.)"""
    path = os.path.join(copy, ctx["pcb"])
    text = open(path, encoding="utf-8").read()
    num = r"([-\d.]+)"
    lines = [tuple(map(float, g)) for g in re.findall(r"\n\t\((?:segment|arc)\n\t\t\(start " + num + " " + num +
             r"\)(?:\n\t\t\(mid [^)]*\))?\n\t\t\(end " + num + " " + num + r"\)", text)]
    lines += [(float(a), float(b)) * 2 for a, b in re.findall(r"\n\t\(via(?: \w+)?\n\t\t\(at " + num + " " + num + r"\)", text)]

    def near(px, py):
        def d(x0, y0, x1, y1):
            L = (x1 - x0) ** 2 + (y1 - y0) ** 2
            u = 0 if not L else max(0, min(1, ((px - x0) * (x1 - x0) + (py - y0) * (y1 - y0)) / L))
            return math.hypot(px - x0 - u * (x1 - x0), py - y0 - u * (y1 - y0))
        return min((d(*l) for l in lines if min(l[0], l[2]) - 1 < px < max(l[0], l[2]) + 1
                    and min(l[1], l[3]) - 1 < py < max(l[1], l[3]) + 1), default=9)

    for m in re.finditer(r'\n\t\(footprint "[^"]*MMCX_BWMMCX-KE[^"]*"(.*?)\n\t\)', text, re.S):
        body = m.group(1)
        at = re.search(r"\n\t\t\(at ([-\d.]+) ([-\d.]+)", body)
        ref = re.search(r'\(property "Reference" "([^"]+)"', body).group(1)
        layer = re.search(r'\n\t\t\(layer "([^"]+)"\)', body).group(1)
        side = next(((dx, dy) for dx, dy in ((1.5, 0), (-1.5, 0), (0, 1.5), (0, -1.5))
                     if near(float(at.group(1)) + dx, float(at.group(2)) + dy) > 0.6), None)      # (0.2 of it is the plant's half length)
        if side is None:
            continue
        x, y = float(at.group(1)) + side[0], float(at.group(2)) + side[1]
        ex, ey = (0, 0.2) if side[0] else (0.2, 0)                                                # along the rim
        net = next(n for n in re.findall(r'\(net "([^"]+)"\)', text) if n != "GND")
        new = ('\n\t(segment\n\t\t(start %g %g)\n\t\t(end %g %g)\n\t\t(width 0.15)\n\t\t(layer "%s")\n\t\t(net "%s")\n'
               '\t\t(uuid "%s")\n\t)' % (x - ex, y - ey, x + ex, y + ey, layer, net, uuid.uuid4()))
        last = net.split("/")[-1]

        def named(out, ref=ref, last=last):
            return [l for l in out.splitlines() if l.startswith(ref + " ") and " %s " % last in l and "NOT ACCEPTED" in l], \
                   [l for l in out.splitlines() if l.startswith("under_metal:")]
        return dict(file=ctx["pcb"], new=text[:m.start()] + new + text[m.start():], named=named,
                    fault="a track of %s under %s's metal rim" % (last, ref), change="added " + " ".join(new.split()))
    raise RuntimeError("no BWMMCX-KE jack on the board with a free side")


def fault_plug_check(copy, ov, ctx):
    """A fitted 0402 capacitor of the front moved to 1 mm in front of a JST-GH header's face, under the mated plug."""
    path = os.path.join(copy, ctx["pcb"])
    text = open(path, encoding="utf-8").read()
    fps = []
    for m in re.finditer(r'\n\t\(footprint "([^"]*)"(.*?)\n\t\)', text, re.S):
        if '(layer "F.Cu")' not in m.group(2)[:200] or re.search(r"\n\t\t\(attr [^)]*dnp", m.group(2)):
            continue
        at = re.search(r"\n\t\t\(at ([^)]+)\)", m.group(2))
        fps.append((m.group(1), re.search(r'"Reference" "([^"]+)"', m.group(2)).group(1), [float(v) for v in at.group(1).split()],
                    m.start(2) + at.start(), m.start(2) + at.end()))
    jack = next(f for f in fps if "JST_GH_SM" in f[0])
    cap = next(f for f in fps if f[0].endswith("C_0402_1005Metric"))
    a = math.radians(jack[2][2] if len(jack[2]) > 2 else 0.0)
    x, y = jack[2][0] + 3.45 * math.sin(a), jack[2][1] + 3.45 * math.cos(a)
    new = "\n\t\t(at %g %g)" % (x, y)

    def named(out, ref=jack[1]):
        return [l for l in out.splitlines() if l.startswith(ref + " ") and " BAD " in l and cap[1] in l], \
               [l for l in out.splitlines() if l.startswith("plug_check:")]
    return dict(file=ctx["pcb"], new=text[:cap[3]] + new + text[cap[4]:], named=named,
                fault="%s put under the plug of %s" % (cap[1], jack[1]), change="%s: %s" % (cap[1], " ".join(new.split())))


def fault_paste_check(copy, ov, ctx, gdir):
    """The paste of a part nobody fits, as KiCad plots it: two flashes put back at its first pad's place."""
    got = in_copy(copy, """
        import paste_check as P, fab_notes, board_info as BI, re
        B = fab_notes.read_board(BI.PCB)
        m = re.search(r"\\(aux_axis_origin ([-\\d.]+) ([-\\d.]+)\\)", B["text"])
        ox, oy = (float(m.group(1)), float(m.group(2))) if m else (0.0, 0.0)
        fit = P.fitted()
        emit([[r, n, x - ox, oy - y] for r, n, x, y in P.openings(B, "F") if r not in fit and n])
    """)
    if not got:
        raise RuntimeError("no part on the front that is not fitted and has paste in the board file")
    ref, num, x, y = got[0]
    names = [f for f in sorted(os.listdir(gdir)) if "F_Paste" in f]
    path = os.path.join(gdir, names[0])
    text = open(path, encoding="utf-8").read()
    sc = 10 ** int(re.search(r"%FSLAX(\d)(\d)Y", text).group(2))
    ap = re.findall(r"%ADD(\d+)", text)[0]
    end = text.rindex("M02*")
    add = "D%s*\nX%dY%dD03*\n" % (ap, round(x * sc), round(y * sc))

    def named(out):
        return [l for l in out.splitlines() if l.strip().startswith("%s pad %s " % (ref, num)) and "not fitted" in l], \
               [l for l in out.splitlines() if l.startswith("paste_check:")]
    return dict(file=os.path.relpath(path, copy), new=text[:end] + add + text[end:], named=named,
                fault="paste flashed on pad %s of %s, a part that is not fitted" % (num, ref),
                change="before M02*: " + add.strip().replace("\n", " "))


def fault_order_notes(copy, ov, ctx):
    """A PCB Remark one character too long for its box (Jason's screenshot of 2026-12-24)."""
    path = os.path.join(copy, "mfg", "release", "FABRICATION_NOTES.txt")
    text = open(path, encoding="utf-8").read()
    m = re.search(r'\n  (?:>>|  ) PCB Remark [. ]+(.*)', text)
    if not m:
        raise RuntimeError("no PCB Remark line in FABRICATION_NOTES.txt")
    new = text[:m.start(1)] + '"%s"' % ("x" * 201) + text[m.end(1):]

    def named(out):
        return [l for l in out.splitlines() if "PCB Remark" in l], [l for l in out.splitlines() if "FABRICATION_NOTES" in l]
    return dict(file=os.path.relpath(path, copy), new=new, named=named, fault="a PCB Remark of 201 characters",
                change="PCB Remark: %s... replaced by 201 letters" % m.group(1)[:40])


def fault_stock_check(copy, ov, ctx):
    """A line of the BOM under a code JLCPCB has none of (a consigned part's, whose stock is 0)."""
    got = in_copy(copy, """
        import make_release as M, stock_check as S, jlc_api, board_info as BI, os, re
        bom, cons = S.lines_of(M.OUT)
        mine = {r["Designators"] for r in cons.values()}
        empty = [c for c, refs, v in bom if ",".join(refs) in mine and re.fullmatch("C[0-9]+", c)
                 and not jlc_api.free_stock(jlc_api.by_code(c)[0])]
        line = next([c, refs] for c, refs, v in bom if ",".join(refs) not in mine and re.fullmatch("C[0-9]+", c))
        emit(dict(empty=empty, line=line, name="%s_rev%s_bom.csv" % (BI.NAME, BI.REV)))
    """)
    if not got["empty"]:
        raise RuntimeError("no consigned part with a JLCPCB code and no stock to plant")
    path = os.path.join(copy, "mfg", "release", got["name"])
    text = open(path, encoding="utf-8", newline="").read()
    old, new = got["line"][0], got["empty"][0]
    if text.count("," + old) != 1:
        raise RuntimeError("%s is not once in the BOM" % old)

    def named(out):
        return [l for l in out.splitlines() if l.strip().startswith("SHORT " + new)], \
               [l for l in out.splitlines() if l.startswith("stock_check:")]
    return dict(file=os.path.relpath(path, copy), new=text.replace("," + old, "," + new), named=named,
                fault="the BOM line of %s asks for %s, of which JLCPCB has none" % (",".join(got["line"][1][:4]), new),
                change="%s -> %s" % (old, new))


def fault_pair_skew(copy, ov, ctx):
    pairs = in_copy(copy, """
        import pair_skew as PS, board_info as BI
        emit([[p[0], p[2], p[3][0], p[4][0]] for p in PS.PAIRS_BY_BOARD.get(BI.NAME, [])])
    """)
    pcb = os.path.join(copy, ctx["pcb"])
    text = open(pcb, encoding="utf-8").read()
    segs = segments(text)
    for pname, f, pnet, nnet in pairs:
        if ov.get("pair") and pname != ov["pair"] or not f:
            continue
        mine = [s for s in segs if (s["net"] == pnet or s["net"].split("/")[-1] == pnet) and s["len"] > 0.2]
        if not mine:
            continue
        seg = max(mine, key=lambda s: s["len"])
        (x0, y0), (x1, y1) = seg["start"], seg["end"]
        L = seg["len"]
        mx, my = (x0 + x1) / 2 - ZIG_MM * (y1 - y0) / L, (y0 + y1) / 2 + ZIG_MM * (x1 - x0) / L
        mid = (round(mx, 4), round(my, 4))
        net_tok = re.search(r'\(net (?:"(?:[^"\\]|\\.)*"|\d+)\)', seg["body"]).group(0)

        def block(a, b):
            return ('\n\t(segment\n\t\t(start %g %g)\n\t\t(end %g %g)\n\t\t(width %s)\n\t\t(layer "%s")\n\t\t%s\n'
                    '\t\t(uuid "%s")\n\t)' % (a[0], a[1], b[0], b[1], seg["width"], seg["layer"], net_tok, uuid.uuid4()))
        new = text[:seg["span"][0]] + block((x0, y0), mid) + block(mid, (x1, y1)) + text[seg["span"][1]:]
        extra = 2 * ((L / 2) ** 2 + ZIG_MM ** 2) ** 0.5 - L

        def named(out, pname=pname):
            return [l for l in out.splitlines() if l.startswith(pname) and "FAIL" in l], \
                   [l for l in out.splitlines() if "pairs and sums measured" in l]
        return dict(file=ctx["pcb"], new=new, named=named,
                    fault="the P leg of '%s' made %.2f mm longer: its longest segment on %s (%s, %.2f mm) bent %g mm "
                          "out at its middle" % (pname, extra, seg["net"], seg["layer"], L, ZIG_MM),
                    change="line %d: (segment (start %g %g) (end %g %g) ...) replaced by (start %g %g) (end %g %g) and "
                           "(start %g %g) (end %g %g), width %s, layer %s, %s" % (
                               seg["line"], x0, y0, x1, y1, x0, y0, mid[0], mid[1], mid[0], mid[1], x1, y1, seg["width"],
                               seg["layer"], net_tok))
    raise RuntimeError("no pair of sim/pair_skew.PAIRS_BY_BOARD with a routed P leg")


FAULTS = {"pcb_check": fault_pcb_check, "label_check": fault_label_check, "net_check": fault_net_check,
          "pin_audit": fault_pin_audit, "doc_check": fault_doc_check, "detour_check": fault_detour_check,
          "launch_check": fault_launch_check, "pair_skew": fault_pair_skew, "paste_check": fault_paste_check,
          "order_notes": fault_order_notes, "stock_check": fault_stock_check,
          "under_metal": fault_under_metal, "plug_check": fault_plug_check}


# ---- one gate's proof ---------------------------------------------------------------------------------------------
def prove(copy, backup, name, cmd, ctx, gdir):
    shown = " ".join(os.path.relpath(a, copy) if a.startswith(copy) else a for a in cmd)
    pys = [a for a in cmd if a.endswith(".py")]
    entry = dict(gate=name, command=shown, checker=pys[0], checker_md5=md5(os.path.join(copy, pys[0])),
                 inputs_md5={p: md5(os.path.join(copy, p)) for p in pys[1:]}, when=now(), board_file=ctx["pcb"],
                 board_md5=md5(os.path.join(copy, ctx["pcb"])), env_dropped=[k for k in ENV_DROP if k in os.environ])
    say("%s: control (python3 %s)" % (name, shown))
    res, text, fetched = control(copy, cmd)
    entry["control"], entry["build_inputs"] = res, fetched
    say("%s: control exit %d in %.0f s: %s" % (name, res["exit"], res["seconds"], res["last"][:160]))
    if res["exit"] != 0:
        res["tail"] = text[-4000:]
        entry["ok"], entry["problem"] = False, "the control FAILED on the unbroken copy"
        return entry
    ov = (ctx.get("faults") or {}).get(name, {})
    try:
        if name == "pin_audit":
            plan = fault_pin_audit(copy, ov, ctx, cmd)
        elif name in ("launch_check", "paste_check"):
            plan = FAULTS[name](copy, ov, ctx, gdir)
        else:
            plan = FAULTS[name](copy, ov, ctx)
    except Exception as e:
        entry["ok"], entry["problem"] = False, "no fault could be chosen: %s" % e
        say("%s: %s" % (name, entry["problem"]))
        return entry
    target = os.path.join(copy, plan["file"])
    keep = os.path.join(backup, name + "__" + os.path.basename(target))
    shutil.copy2(target, keep)
    before = md5(target)
    entry.update(fault=plan["fault"], file=plan["file"], change=plan["change"])
    say("%s: fault: %s" % (name, plan["fault"]))
    try:
        with open(target, "w", encoding="utf-8") as fh:
            fh.write(plan["new"])
        b, btext = run_gate(copy, cmd)
        b["named"], b["context"] = plan["named"](btext)
        b["named"], b["context"] = b["named"][:6], b["context"][:6]
        if b["exit"] != 0 and not b["named"]:
            b["tail"] = btext[-3000:]
        entry["broken"] = b
    finally:
        shutil.copy2(keep, target)
        os.remove(keep)
    entry["restored"] = dict(md5_ok=md5(target) == before, control_exit=None)
    say("%s: broken exit %d in %.0f s; naming it: %s" % (name, b["exit"], b["seconds"], (b["named"] or ["NOTHING"])[0][:160]))
    if res["seconds"] < 60:
        again, _ = run_gate(copy, cmd)
        entry["restored"]["control_exit"] = again["exit"]
    entry["ok"] = b["exit"] != 0 and bool(b["named"]) and entry["restored"]["md5_ok"]
    if not entry["ok"]:
        entry["problem"] = ("the gate PASSED with the fault planted" if b["exit"] == 0 else
                            "the gate failed, but no line names the planted fault" if not b["named"] else
                            "the planted file did not come back to its original md5")
    elif entry["restored"]["control_exit"] not in (None, 0):
        entry["problem"] = "the control failed after the file was put back (exit %d)" % entry["restored"]["control_exit"]
    return entry


def main(argv):
    args = argv[1:]
    keep = "--keep" in args
    scratch = None
    if "--scratch" in args:
        scratch = args[args.index("--scratch") + 1]
        args = [a for i, a in enumerate(args) if a != "--scratch" and (i == 0 or args[i - 1] != "--scratch")]
    args = [a for a in args if a != "--keep"]
    scratch = os.path.abspath(scratch or os.environ.get("GATE_PROOFS_SCRATCH") or
                              os.path.join(os.environ.get("TMPDIR") or "/tmp", "gate_proofs"))
    copy, backup = os.path.join(scratch, NAME), os.path.join(scratch, "backup")
    t0 = time.time()
    say("copying %s to %s" % (ROOT, copy))
    big, nseed = make_copy(copy)
    os.makedirs(backup, exist_ok=True)
    say("copied (%s linked; %d top-level build/ files under %d MB)" % (", ".join(big) or "nothing", nseed, BUILD_SEED >> 20))
    try:
        ctx = ctx_board(copy)
        gates = in_copy(copy, """
            import make_release as M, board_info as BI
            if not hasattr(M, "GATES"):
                raise SystemExit("mfg/make_release.py has no GATES list: nothing to prove")
            cmd = M.gate_command
            out = [[g[0], g[1], cmd(g[0])] for g in M.GATES]
            # make_release's skew_gate (its own function, not in GATES), as it runs it, its JSON into the copy's build/
            if hasattr(M, "skew_gate") and os.path.exists(os.path.join("sim", "pair_skew.py")):
                out.append(["pair_skew", "board", ["sim/pair_skew.py", "--board", BI.PCB, "--name", BI.NAME, "--out",
                                                   os.path.join(os.getcwd(), "build", "PAIR_SKEW.json"), "--gate"]])
            emit(out)
        """)
        order = [g[0] for g in gates]
        want = args or order
        bad = [w for w in want if w not in order]
        if bad:
            raise SystemExit("no such gate: %s (make_release.GATES: %s)" % (", ".join(bad), ", ".join(order)))
        rec = load_record()
        rec.update(board=ctx["name"], tool="mfg/gate_proofs.py", gate_order=order)
        rec.setdefault("gates", {})
        rec["no_fault"] = {g: "mfg/gate_proofs.py has no fault for it" for g in order if g not in FAULTS}
        for g in list(rec["gates"]):
            if g not in order:
                rec["gates"].pop(g)
        gdir = None
        if any(st == "gerbers" for n, st, _ in gates if n in want):
            say("plotting the Gerbers in the copy")
            gdir = plot_gerbers(copy)["gerbers"]
        if any(st == "notes" for n, st, _ in gates if n in want):
            say("writing the parts lists and the order notes in the copy")      # today's parts, not the last release's
            in_copy(copy, """
                import csv, glob, os, zipfile, make_release as M, fab_notes, board_info as BI
                bom = M.write_parts(M.OUT)[4]
                stem = os.path.join(M.OUT, "%s_rev%s" % (BI.NAME, BI.REV))
                if not os.path.exists(stem + "_cpl_jlcpcb_upload.csv"):
                    # before a board's first release there is no placement list and no zip: the notes take only the
                    # designators, their sides and the zip's file names, so stand-ins with those do (2026-12-25)
                    back = {f["ref"]: f["back"] for f in fab_notes.read_board(BI.PCB)["fps"]}
                    refs = [r.strip() for row in csv.DictReader(open(bom, encoding="utf-8")) for r in row["Designator"].split(",") if r.strip()]
                    with open(stem + "_cpl_jlcpcb_upload.csv", "w", newline="") as fh:
                        csv.writer(fh).writerows([["Designator", "Layer"]] + [[r, "bottom" if back[r] else "top"] for r in refs])
                if not os.path.exists(stem + "_gerbers.zip"):
                    with zipfile.ZipFile(stem + "_gerbers.zip", "w") as z:
                        for f in sorted(glob.glob(os.path.join(M.OUT, "gerbers", "*"))):
                            z.write(f, os.path.basename(f))
                fab_notes.write()
                emit("ok")
            """)
        for n, st, cmd in gates:
            if n not in want:
                continue
            if n not in FAULTS:
                say("%s: NO FAULT DEFINED: no proof" % n)
                record_one(rec, n, None)
                continue
            record_one(rec, n, prove(copy, backup, n, cmd, ctx, gdir))
    finally:
        if not keep:
            shutil.rmtree(scratch, ignore_errors=True)
            say("scratch copy deleted")
    missing, lines = check(order)
    for l in lines:
        print("  " + l)
    say("done in %.0f s; %d of %d gates without a valid proof%s" % (time.time() - t0, len(missing), len(order),
                                                                     ": " + ", ".join(missing) if missing else ""))
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
