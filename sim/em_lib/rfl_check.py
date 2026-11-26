#!/usr/bin/env python3
"""rfl_check.py - sim/rf_lines.py's closed forms against the 2D field solves (lines.py), under rf_lines' own
assumptions (rectangular copper, no mask, er 4.4 everywhere, quasi-static) and as built (mask, etch, the stack's
materials, 1 GHz).  Prints the markdown tables for em_lib/README.md section 1."""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import rf_lines  # noqa: E402
import lines  # noqa: E402

db = json.load(open(lines.OUT))


def em(key, mode=None, f="1"):
    d = db[key]["summary"]
    m = mode or list(d)[0]
    return d[m][f]["z"], d[m][f]["eeff"]


def row(name, z_f, e_f, key, mode=None):
    if key not in db:
        return "| %s | %.2f | %.3f | (not solved) | | | |" % (name, z_f, e_f)
    z, e = em(key, mode)
    return "| %s | %.2f | %.3f | %.2f | %.3f | %+.1f %% | %+.1f %% |" % (name, z_f, e_f, z, e, 100 * (z_f / z - 1),
                                                                        100 * (e_f / e - 1))


def main():
    out = ["| line (rf_lines' assumptions) | rf_lines Z | rf_lines eeff | 2D Z | 2D eeff | Z error | eeff error |",
           "|---|---|---|---|---|---|---|"]
    for w in (0.20, 0.25, 0.29, 0.35, 0.40):
        z, e = rf_lines.cpwg_z0(w, 0.25)
        out.append(row("CPWG w %.2f s 0.25 (cpwg_z0)" % w, z, e, lines.key_of("F", w, 0.25, False, tag="rfl")))
    for w in (0.20, 0.29, 0.345, 0.40):
        z, e = rf_lines.microstrip_z0(w)
        out.append(row("microstrip w %.3f (microstrip_z0)" % w, z, e, lines.key_of("F", w, None, False, tag="rfl")))
    for w in (0.15, 0.20, 0.22, 0.25):
        z, e = rf_lines.stripline_asym_z0(w, rf_lines.STACK6["prepreg_mid"], rf_lines.STACK6["core"])
        out.append(row("In2 stripline w %.2f (stripline_asym_z0)" % w, z, e, lines.key_of("In2", w, None, False, tag="rfl")))
    zd = rf_lines.diff_z(0.20, 0.15)
    out.append(row("pair 0.20/0.15, no pour (diff_z)", zd, float("nan"), lines.key_of("pair", 0.20, None, False, 0.15, 9.0, "rfl"),
                   "diff (2 Z_odd)"))
    print("\n".join(out))


if __name__ == "__main__":
    main()
