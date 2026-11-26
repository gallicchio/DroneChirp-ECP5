"""region_guard.py BOARD [REF_BOARD]: do strip_iso gnss/gnss1's hard-coded ports, windows and cans still fit BOARD?

Prints each port pad's position against the reference board's (default the release candidate,
build/tx_path_12g_board.kicad_pcb) and flags moves. Run it on a frozen board before its strip_iso EM
(PATH_MODEL.md 11.12.3). Exit status 1 if a port pad moved or is missing. The regions are the pod's.
(S2f wrote it; S2g moved it here from a session scratchpad.)
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SIM = os.path.dirname(HERE)
sys.path.insert(0, SIM)
import extract_rf as X          # noqa: E402

REF = os.path.join(os.path.dirname(SIM), "build", "tx_path_12g_board.kicad_pcb")

# strip_iso gnss / gnss1's port pads (lane 0, then lane 1)
PADS = [("J701", "1"), ("FL701", "1"), ("U201", "11"), ("U201", "10"), ("C201", "1"), ("C202", "1"), ("U103", "15"),
        ("U103", "14"), ("U710", "2"), ("T201", "1"), ("J801", "1"), ("FL801", "1"), ("U301", "11"), ("U301", "10"),
        ("C301", "1"), ("C302", "1"), ("U103", "10"), ("U103", "9"), ("U810", "2"), ("T301", "1"),
        ("C209", "1"), ("C211", "1"), ("C309", "1"), ("C311", "1"), ("C701", "1"), ("C801", "1")]
CHAIN = ("FL", "U7", "U8", "L7", "L8", "C7", "C8", "R7", "R8")   # the GNSS chain's 7xx / 8xx parts (inside the cans)


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    ref = sys.argv[2] if len(sys.argv) > 2 else REF
    A, B = X.load(ref)["pads"], X.load(sys.argv[1])["pads"]
    bad = 0
    for k in PADS:
        a, b = A.get(k), B.get(k)
        if b is None:
            print("MISSING", k)
            bad += 1
            continue
        d = ((a["x"] - b["x"]) ** 2 + (a["y"] - b["y"]) ** 2) ** 0.5 if a else -1
        if d > 0.01 or a is None:
            bad += 1
            print("MOVED %s.%s %.2f mm: (%.2f, %.2f) -> (%.2f, %.2f) net %s" % (
                k[0], k[1], d, a["x"] if a else 0, a["y"] if a else 0, b["x"], b["y"], b["net"]))
    mv = [(r, n) for (r, n) in B if r[:2] in CHAIN and (r, n) in A
          and abs(A[(r, n)]["x"] - B[(r, n)]["x"]) + abs(A[(r, n)]["y"] - B[(r, n)]["y"]) > 0.01]
    print("GNSS-chain pads moved: %d %s" % (len(mv), sorted({r for r, _ in mv})[:20]))
    print("guard: %s" % ("OK, the regions fit" if not bad else "%d port pad(s) moved or missing" % bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
