#!/usr/bin/env python3
"""The numbers and names the hand-written documents quote, checked against what the build computed and what the
netlist says (CLAUDE_PCB.md section 2, "one place for every parameter": a document may quote a number, but a step
checks it).

    python3 tools/doc_check.py          exit 1 on a stale claim, or on a claim that matches nowhere

The checker is this file; the claims are the board's tools/doc_check_config.py (PARITY item X1: the checker meant to
be shared, the config forked).  The config gives:

    DOCS     the documents, relative to the repo
    CLAIMS   [(what, regular expression, documents or None for all of DOCS, want)]: the expression's groups are the
             values as a document writes them; want is the list of texts they must read now, or a function of the
             match giving that list (None in it: that group is not checked)
    CHECKS   [(what, function)], optional: a function returns (matches, [problem, ...]) for a claim too irregular for
             one expression (a table, every ball a paragraph names)

Every match must read the current value, and every claim must match at least once: rewording a sentence drops its
check only with an edit to the config.  History is not checked (CLAUDE_CODE_CHAT.md, a past row of a table); a past
number in a checked document says it is past ("rev A had ...") so that no claim's pattern takes it for the present.

2026-11-25 (DroneChirp-ECP5): split from the pod's 119-line checker into this framework and a config, keeping its
claim format.  This repo's copy until now was CostasLink's, which stopped at its first line (KeyError 'parts').
"""
import importlib, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(ROOT, "gen")]


def num(x, places=4):
    """A number as a document writes it: up to `places` decimals, no trailing zeros (117.1875, 3.75)."""
    return ("%%.%df" % places % x).rstrip("0").rstrip(".")


def line_of(text, pos):
    return text.count("\n", 0, pos) + 1


def check(C):
    bad = hits_all = 0
    text = {d: open(os.path.join(ROOT, d), encoding="utf-8").read() for d in C.DOCS}
    for what, rx, docs, want in C.CLAIMS:
        hits, before = 0, bad
        for d in docs or C.DOCS:
            for m in re.finditer(rx, text[d]):
                hits += 1
                got = list(m.groups())
                exp = want(m) if callable(want) else want
                got = [g for g, e in zip(got, exp) if e is not None]
                exp = [e for e in exp if e is not None]
                if got != exp:
                    flat = re.sub(r"\s+", " ", m.group(0))
                    print("%s:%d: %s: reads %s, the build says %s   [%s]" % (d, line_of(text[d], m.start()), what, " / ".join(map(str, got)),
                                                                          " / ".join(map(str, exp)), flat[:100]))
                    bad += 1
        if not hits:
            print("no document matches the claim '%s' (%s): reworded?  update tools/doc_check_config.py" % (what, rx))
            bad += 1
        elif bad == before:
            print("   ok  %-66s %3d" % (what, hits))
        hits_all += hits
    for what, fn in getattr(C, "CHECKS", []):
        hits, problems = fn(text)
        for p in problems:
            print("%s: %s" % (what, p))
        if not hits:
            print("no document matches the check '%s': reworded?  update tools/doc_check_config.py" % what)
            bad += 1
        elif not problems:
            print("   ok  %-66s %3d" % (what, hits))
        bad += len(problems)
        hits_all += hits
    n = len(C.CLAIMS) + len(getattr(C, "CHECKS", []))
    print("doc check: %d claims in %d documents, %d matches, %d stale" % (n, len(C.DOCS), hits_all, bad))
    return bad


def main():
    C = importlib.import_module(os.environ.get("DOC_CHECK_CONFIG", "doc_check_config"))
    return 1 if check(C) else 0


if __name__ == "__main__":
    sys.exit(main())
