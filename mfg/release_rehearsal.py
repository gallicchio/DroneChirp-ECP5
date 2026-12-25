#!/usr/bin/env python3
"""release_rehearsal.py [OUTDIR]: the release step run on the board as it stands, routed or not, into a scratch folder.

mfg/make_release.py stops at the first gate that fails, and an unrouted board fails several; so the parts list, the
stock, the rotations, the notes and the price would meet their first test on the day of the order (ai-pcb-design,
"Rehearse the release while the board is still being routed", 2026-12-24).  This runs the same main() with three changes:
a gate that fails is listed and does not stop it, a missing planted-fault proof is listed and does not stop it, and
everything is written to OUTDIR (default build/release_rehearsal), with REHEARSAL_DO_NOT_ORDER as the label.
Nothing in mfg/release/ is touched.  Exit 0: every step after the gates ran; the last lines say what would stop the order."""
import os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.abspath(next((a for a in sys.argv[1:] if not a.startswith("-")), os.path.join(ROOT, "build", "release_rehearsal")))
if os.path.realpath(OUT) == os.path.realpath(os.path.join(HERE, "release")):
    sys.exit("not into mfg/release")
if os.path.isdir(OUT) and os.listdir(OUT) and not os.path.basename(OUT).startswith("release_rehearsal"):
    sys.exit("%s is not empty, and the release step empties its folder first: name one that begins with release_rehearsal" % OUT)
sys.path.insert(0, HERE)
sys.argv = [sys.argv[0], "--label", "REHEARSAL_DO_NOT_ORDER"]
import make_release as M                                                      # noqa: E402
import board_info as BI                                                       # noqa: E402

stops = []


def soft(name):
    real = getattr(M, name)

    def run(*a, **k):
        try:
            return real(*a, **k)
        except SystemExit as e:
            stops.append("%s: %s" % (name, str(e).splitlines()[0][:200] if str(e) else "?"))
            print("rehearsal: %s would stop the release" % name)
            return {} if name == "proof_check" else ""
    setattr(M, name, run)


gates = M.release_gates


def all_gates(*a, **k):
    log = gates(*a, **dict(k, stop=False))
    stops.extend("%s: %s" % (n, t.strip()[:200]) for n, s, t in log if s == "FAIL")
    return log


M.OUT = BI.RELEASE = OUT
M.release_gates = all_gates
for n in ("parity_gate", "proof_check", "skew_gate"):
    soft(n)
os.makedirs(OUT, exist_ok=True)
M.main()
print("\nrehearsal: written to %s; %d thing(s) would stop the order:" % (os.path.relpath(OUT, ROOT), len(stops)))
for s in stops:
    print("  " + s)
