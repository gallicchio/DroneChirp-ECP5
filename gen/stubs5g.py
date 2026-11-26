"""The stub section retuned for 5 Gb/s: the one place the generator reads it (CLAUDE_PCB.md section 2, "One place
for every parameter").

The coordinator's sim/stubs_5g.py writes build/stubs_5g.json ("ecp5_5g": four stub frequencies and lengths, five
inductor values). The pod's topology is unchanged: SW2 RFC -> 1.0 mm -> LS1 -> stub -> LS2 -> stub -> LS3 -> stub ->
LS4 -> stub -> LS5 -> the tap. gen/parts.py, gen/levels.py and gen/footprints.py take their stubs and inductors from
here, never from sim/filters.STUB_F (the pod's 3.75 Gb/s section).

The JSON gives values in nH; the parts JLCPCB stocks for them (Murata LQW15AN, B grade, +-0.1 nH, 0402) are below,
read by the coordinator from JLCPCB's parts API on 2026-11-25. A value the JSON names and this table does not is an
error, not a guess.
"""
import json, os

HERE = os.path.dirname(os.path.abspath(__file__))
JSON = os.path.join(HERE, "..", "build", "stubs_5g.json")

# nH: (MPN, LCSC, stock seen, note)
LQW15AN = {
    2.4: ("LQW15AN2N4B80D", "C3221977", 1417, "fallback LQW15AN2N4G80D, C412266 (8,559)"),
    3.0: ("LQW15AN3N0B80D", "C2041661", 9291, ""),
    3.3: ("LQW15AN3N3B80D", "C341785", 16950, ""),
}

_D = json.load(open(JSON))["ecp5_5g"]
STUB_F = [f * 1e9 for f in _D["stub_f_ghz"]]               # Hz, in order from SW2
STUB_LEN_MM = list(_D["stub_len_mm"])
INDUCTORS_NH = list(_D["inductors_nh"])                    # LS1..LS5
NOMINAL = _D["nominal"]
WORST = _D["worst_400"]
assert len(STUB_F) == 4 and len(STUB_LEN_MM) == 4 and len(INDUCTORS_NH) == 5


def stub_name(f):
    """A stub's part key and footprint name: two decimals, so 4.969 GHz is not printed as 5.0."""
    return "%.2f" % (f / 1e9)


def key(k):
    return "STUB " + stub_name(STUB_F[k])


def footprint(k):
    return "Stub_%sGHz" % stub_name(STUB_F[k])


def fitted():
    """The five series inductors in filter_parts()'s format (gen/parts.py)."""
    out = []
    for k, nh in enumerate(INDUCTORS_NH):
        nh = round(nh, 2)
        if nh not in LQW15AN:
            raise SystemExit("gen/stubs5g.py: build/stubs_5g.json asks for %.2f nH; add its stocked part to LQW15AN" % nh)
        mpn, lcsc, stock, _ = LQW15AN[nh]
        out.append(dict(name="LS%d" % (k + 1), value=nh * 1e-9, tol="B", tol_rel=0.1 / nh, mpn=mpn, lcsc=lcsc,
                        stock=stock, package="0402"))
    return out


ORDER = ["LS1", 0, "LS2", 1, "LS3", 2, "LS4", 3, "LS5"]      # an int is the k-th stub


def check_lengths(stub_len_m):
    """Assert the JSON's lengths are what the pod's own quarter-wave formula gives (sim/filters.stub_len)."""
    for f, L in zip(STUB_F, STUB_LEN_MM):
        got = stub_len_m(f) * 1e3
        assert abs(got - L) < 0.02, "stub %.3f GHz: build/stubs_5g.json says %.2f mm, stub_len %.3f mm" % (f / 1e9, L, got)
