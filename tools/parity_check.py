#!/usr/bin/env python3
"""parity_check.py - keep the two DroneChirp boards (the Brain-1 pod and the ECP5 board) in step.

Run from either repo; it finds the other as a sibling directory (../DroneChirp-TXR or ../DroneChirp-ECP5).

  tools/parity_check.py                 # check: shared files identical, every common file classified, items, harness
  tools/parity_check.py --diff PATH     # show how a shared file differs between the repos
  tools/parity_check.py --push PATH...  # copy this repo's PATH to the other repo (shared files only)
  tools/parity_check.py --list          # print each common file's class

Exit status 1 if a shared file differs, a shared file exists in one repo only, or the harness pinouts differ.
The rules are in docs/PARITY.md; the classes in tools/parity_manifest.json. Both files are shared.
"""
import argparse, difflib, filecmp, fnmatch, json, os, re, shutil, sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MANIFEST = json.load(open(os.path.join(HERE, "tools", "parity_manifest.json")))
NAME = os.path.basename(HERE)
OTHER_NAME = [r for r in MANIFEST["repos"] if r != NAME]
if NAME not in MANIFEST["repos"] or len(OTHER_NAME) != 1:
    sys.exit(f"parity_check: this repo ({NAME}) is not one of {MANIFEST['repos']}")
OTHER = os.path.join(os.path.dirname(HERE), OTHER_NAME[0])
SKIP_DIRS = {".git", "build", "datasheets", "papers", "node_modules", "bitstreams", "out", "__pycache__"}
EXTS = {".py", ".c", ".h", ".md", ".v", ".sv", ".json", ".txt", ".tcl", ".lpf", ".xdc", ".scad", ".sh", ".yaml",
        ".yml", ".csv"}


def classify(path):
    for cls, pat, why in MANIFEST["rules"]:
        if fnmatch.fnmatch(path, pat):
            return cls, why
    return "unclassified", ""


def files(root):
    out = set()
    for dp, dn, fn in os.walk(root):
        dn[:] = [d for d in dn if d not in SKIP_DIRS and not d.startswith(".")]
        rel = os.path.relpath(dp, root)
        if rel.startswith(("hardware" + os.sep + "kicad", "gateware" + os.sep + "build")):
            continue
        for f in fn:
            if os.path.splitext(f)[1] in EXTS or f == "Makefile":
                out.add(os.path.normpath(os.path.join(rel, f)))
    return out


def same(path):
    return filecmp.cmp(os.path.join(HERE, path), os.path.join(OTHER, path), shallow=False)


def items(root):
    """PARITY.md's item ids, and this repo's docs/parity_status.json."""
    p = os.path.join(root, "docs", "PARITY.md")
    ids = re.findall(r"^\|\s*(P\d+|X\d+)\s*\|", open(p).read(), re.M) if os.path.exists(p) else []
    s = os.path.join(root, "docs", "parity_status.json")
    st = json.load(open(s)).get("items", {}) if os.path.exists(s) else {}
    return ids, st


def harness(root):
    p = os.path.join(root, "build", "harness.json")
    return json.load(open(p)).get("connectors", {}) if os.path.exists(p) else None


def check(args):
    fa, fb = files(HERE), files(OTHER)
    bad = 0
    drift, one_sided, unclassified = [], [], []
    for path in sorted(fa | fb):
        cls, _ = classify(path)
        if cls == "ignore":
            continue
        if path in fa and path in fb:
            if cls == "shared" and not same(path):
                drift.append(path)
            elif cls == "unclassified":
                unclassified.append(path)
            elif cls == "home":
                one_sided.append((path, "both repos; a home file has one copy"))
        elif cls == "shared":
            one_sided.append((path, NAME if path in fa else OTHER_NAME[0]))
        elif cls == "home":
            home = re.match(r"home=(\S+?):", classify(path)[1])
            where = NAME if path in fa else OTHER_NAME[0]
            if home and home.group(1) != where:
                one_sided.append((path, where + f", but its home is {home.group(1)}"))
    print(f"parity_check: {NAME} against {OTHER_NAME[0]}")
    print(f"  shared files that differ: {len(drift)}")
    for p in drift:
        a = os.path.getmtime(os.path.join(HERE, p)); b = os.path.getmtime(os.path.join(OTHER, p))
        print(f"    {p}   (newer: {NAME if a > b else OTHER_NAME[0]})")
    print(f"  shared files in one repo only: {len(one_sided)}")
    for p, where in one_sided:
        print(f"    {p}   (only in {where})")
    if unclassified:
        print(f"  WARNING, common files no rule classifies (add a rule to tools/parity_manifest.json): {len(unclassified)}")
        for p in unclassified:
            print(f"    {p}")
    bad += len(drift) + len(one_sided)

    ids, sa = items(HERE)
    _, sb = items(OTHER)
    for n, st in ((NAME, sa), (OTHER_NAME[0], sb)):
        missing = [i for i in ids if i not in st]
        if missing:
            print(f"  WARNING, {n}/docs/parity_status.json has no status for: {' '.join(missing)}")
    if ids:
        lag = []
        for i in ids:
            a = sa.get(i, {}).get("status", "?"); b = sb.get(i, {}).get("status", "?")
            if a != b and "n/a" not in (a, b):
                lag.append((i, a, b))
        print(f"  PARITY items: {len(ids)}; not at the same status on both boards: {len(lag)}")
        for i, a, b in lag:
            print(f"    {i}: {NAME} {a}, {OTHER_NAME[0]} {b}")

    ha, hb = harness(HERE), harness(OTHER)
    if ha is None or hb is None:
        print(f"  harness: build/harness.json missing in {', '.join(n for n, h in ((NAME, ha), (OTHER_NAME[0], hb)) if h is None)}")
    else:
        hd = 0
        for c in MANIFEST["harness_connectors"]:
            x, y = ha.get(c), hb.get(c)
            if x is None or y is None:
                print(f"    harness {c}: missing in {NAME if x is None else OTHER_NAME[0]}"); hd += 1
            elif x.get("part") != y.get("part") or x.get("pins") != y.get("pins"):
                print(f"    harness {c}: {NAME} {x.get('part')} {x.get('pins')}  vs  {OTHER_NAME[0]} {y.get('part')} {y.get('pins')}"); hd += 1
        print(f"  harness connectors that differ: {hd}")
        bad += hd
    print("PASS" if bad == 0 else f"FAIL ({bad})")
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--diff", metavar="PATH")
    ap.add_argument("--push", metavar="PATH", nargs="+")
    ap.add_argument("--list", action="store_true")
    args = ap.parse_args()
    if args.diff:
        a = open(os.path.join(HERE, args.diff)).readlines(); b = open(os.path.join(OTHER, args.diff)).readlines()
        sys.stdout.writelines(difflib.unified_diff(b, a, f"{OTHER_NAME[0]}/{args.diff}", f"{NAME}/{args.diff}"))
        return 0
    if args.push:
        for p in args.push:
            p = os.path.normpath(p)
            cls, _ = classify(p)
            if cls != "shared":
                sys.exit(f"--push: {p} is {cls}, not shared; change tools/parity_manifest.json first if it should be")
            dst = os.path.join(OTHER, p)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(os.path.join(HERE, p), dst)
            print(f"pushed {p} -> {OTHER_NAME[0]}")
        return 0
    if args.list:
        for p in sorted(files(HERE) & files(OTHER)):
            print(f"{classify(p)[0]:12s} {'same' if same(p) else 'DIFF'}  {p}")
        return 0
    return check(args)


if __name__ == "__main__":
    sys.exit(main())
