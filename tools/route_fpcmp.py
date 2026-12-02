#!/usr/bin/env python3
"""(Layout agent 9, clusters helper) fpcmp.py BASE_LOG NEW_LOG: the nets a first pass leaves in pieces (its FIRST PASS
lines), base against new: the clusters' nets first, then every net that changed, then the counts."""
import re, sys
CLU = ["SQ_N", "DLY_IN_P", "DLY_IN_N", "DLY_OUT_P", "DLY_OUT_N", "REF_MON_P", "REF_MON_N", "Net-(U104-OUT0_P)",
       "Net-(U104-OUT0_N)", "Net-(U104-OUT1_N)", "Net-(U104-OUT3_P)", "Net-(U104-OUT3_N)", "Net-(U104-IN1_P)",
       "Net-(U104-IN1_N)", "Net-(U102-CPout)", "DCLK_VINM", "DCLK_DECL", "DCLK_DECLR", "G1_INJN", "Net-(U201-CLK)",
       "GNSS_EN", "Net-(R520-Pad2)", "HEAT3_I", "SNS_SDA", "SNS_SCL", "MON_CC1", "MON_CC2", "USB_CC1", "USB_CC2",
       "P2C_CLK_P", "P2C_CLK_N", "P2C_BIAS", "DLY_VBB"]


def read(p):
    out, total = {}, None
    for l in open(p):
        m = re.search(r"FIRST PASS (\S+): from ([^:]*): (.*)", l)
        if m:
            out.setdefault(m.group(1), []).append("%s: %s" % (m.group(2), m.group(3).strip()))
        m = re.search(r"stopping after the first pass, (\d+) in pieces", l)
        if m:
            total = int(m.group(1))
    return out, total


a, ta = read(sys.argv[1])
b, tb = read(sys.argv[2])
print("in pieces after the first pass: base %s, new %s" % (ta, tb))
print("clusters' nets (base -> new):")
for n in CLU:
    print("  %-22s %-6s -> %-6s %s" % (n, "PIECES" if n in a else "whole", "PIECES" if n in b else "whole",
                                       ("| " + b[n][0][:90]) if n in b else ""))
print("newly in pieces: %s" % " ".join(sorted(set(b) - set(a))))
print("newly whole: %s" % " ".join(sorted(set(a) - set(b))))
