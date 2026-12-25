#!/usr/bin/env python3
"""test_lmx2572_words.py - decode the words in src/gen/lmx2572_regs.h back into the data sheet's fields and check the
frequency plan from them: N, R, fPD, fVCO, the output muxes, SYSREF, the charge pump, the calibration fields, the
fixed "Program Xh" fields, the order of the writes, and the SYSREF delay mapping (Table 140).

The words are parsed from the C header the firmware compiles, not taken from the generator's memory, and the
frequencies are recomputed here from the decoded fields with the data sheet's equations (1), (2) and (7)."""
import json
import cmath
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
FW = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(FW, "tools"))
import lmx2572_regs as L  # noqa: E402  (the field transcription: names and bit positions)

failures = 0
checks = 0


def loop_of(icp, n_prime, kvco):
    """Crossover (Hz) and phase margin (deg) with the filter on the board, written out here apart from sim/pll_loop.py (whose gain was
    2 pi too high until 2026-12-24): Icp / 2 pi A/rad into C1 || (R2 + C2) || (R3 + C3), Vtune at C3, 2 pi Kvco / s, 1 / N'."""
    def g(fr):
        w = 2j * math.pi * fr
        z3 = 150 + 1 / (w * 2.2e-9)
        za = 1 / (w * 330e-12 + 1 / (150 + 1 / (w * 100e-9)) + 1 / z3)
        return icp / (2 * math.pi) * za / z3 / (w * 2.2e-9) * (2 * math.pi * kvco) / w / n_prime
    lo, hi = 1e2, 1e7
    for _ in range(60):
        mid = math.sqrt(lo * hi)
        lo, hi = (mid, hi) if abs(g(mid)) > 1 else (lo, mid)
    return lo, 180 + math.degrees(cmath.phase(g(lo)))


def check(cond, msg):
    global failures, checks
    checks += 1
    if not cond:
        failures += 1
        print("  FAIL", msg)


def parse_header():
    text = open(os.path.join(FW, "src", "gen", "lmx2572_regs.h")).read()
    seqs = {}
    for m in re.finditer(r"lmx2572_seq_(\d+)mhz\[LMX2572_SEQ_LEN\] = \{(.*?)\};", text, re.S):
        seqs[int(m.group(1)) * 1_000_000] = [int(x, 16) for x in re.findall(r"0x([0-9A-F]{6})", m.group(2))]
    plans = []
    for m in re.finditer(r"\{ (\d+)u, (\d+)u, (\d+), (\d+), (\d+), lmx2572_seq_(\d+)mhz \}", text):
        plans.append(dict(ref=int(m.group(1)), fpd=int(m.group(2)), n=int(m.group(3)), r=int(m.group(4)),
                          cpg=int(m.group(5)), seq=seqs[int(m.group(6)) * 1_000_000]))
    return plans


def run(words):
    """Apply the words to a model register file: RESET puts every register at its POR value (Table 8)."""
    regs = dict(L.POR)
    for w in words:
        reg, data = L.decode_word(w)
        if reg == 0 and data & 2:
            regs = dict(L.POR)
            continue
        regs[reg] = data
    return regs


def f(regs, name):
    return L.get_field(regs, name)


def main():
    plans = parse_header()
    vec = json.load(open(os.path.join(HERE, "gen", "lmx2572_vectors.json")))
    check(len(plans) == 5, "five plans")
    check([p["ref"] for p in plans] == [10_000_000, 25_000_000, 50_000_000, 100_000_000, 125_000_000],
          "10/25/50/100/125 MHz, 125 last (the plan indices of the others unchanged)")
    for p in plans:
        name = "%d MHz" % (p["ref"] // 1_000_000)
        seq = p["seq"]
        # order: R0 RESET, R125..R1 without the read-only R107-R113, R0
        regs_order = [L.decode_word(w)[0] for w in seq]
        want = [0] + [r for r in range(125, 0, -1) if not 107 <= r <= 113] + [0]
        check(regs_order == want, name + ": write order (7.5.1.1)")
        check(L.decode_word(seq[0])[1] & 2, name + ": first word has RESET = 1")
        check(all(w >> 23 == 0 for w in seq), name + ": every word is a write (R/W = 0)")
        jv = [v for v in vec["plans"] if v["ref_hz"] == p["ref"]][0]
        check(jv["seq"] == seq, name + ": header and vectors agree")
        r = run(seq)
        # R0 as written last (Table 8)
        check(f(r, "FCAL_EN") == 1, name + ": FCAL_EN")
        check(f(r, "RESET") == 0 and f(r, "POWERDOWN") == 0, name + ": not reset, not powered down")
        check(f(r, "MUXOUT_LD_SEL") == 1, name + ": MUXout = lock detect")
        check(f(r, "VCO_PHASE_SYNC_EN") == 1, name + ": SYNC mode")
        check(f(r, "RAMP_EN") == 0 and f(r, "ADD_HOLD") == 0, name + ": no ramp, no address hold")
        # reference path, equation (1)
        osc2x = 2 if f(r, "OSC_2X") else 1
        mult = f(r, "MULT")
        r_pre, r_post = f(r, "PLL_R_PRE"), f(r, "PLL_R")
        check(mult == 1 and osc2x == 1, name + ": no doubler, multiplier bypassed")
        fpd = p["ref"] * osc2x * mult / (r_pre * r_post)
        check(fpd == p["fpd"], name + ": fPD %g == plan %g" % (fpd, p["fpd"]))
        check(r_pre * r_post == p["r"], name + ": R")
        check(f(r, "CAL_CLK_DIV") == 0, name + ": CAL_CLK_DIV (fOSCin <= 200 MHz, Table 9)")
        # N, integer, equation (2) with SYNC mode's extra /2
        n = (f(r, "PLL_N_18_16") << 16) | f(r, "PLL_N_15_0")
        num = (f(r, "PLL_NUM_31_16") << 16) | f(r, "PLL_NUM_15_0")
        check(n == p["n"], name + ": PLL_N %d" % n)
        check(f(r, "MASH_ORDER") == 0 and num == 0, name + ": integer mode, NUM = 0")
        fvco = fpd * n * 2
        check(fvco == 5.0e9, name + ": fVCO %g (DroneChirp-ECP5: 5 Gb/s)" % fvco)
        check(3.2e9 <= fvco <= 6.4e9, name + ": VCO range")
        check(n >= 24 and f(r, "PFD_DLY_SEL") == 1, name + ": Table 3, integer, 4.9 <= fVCO <= 6.4 GHz: N >= 24, PFD_DLY_SEL 1")
        # calibration settings per fPD (Table 8)
        hp = 0 if fpd <= 37.5e6 else 1 if fpd <= 75e6 else 2 if fpd <= 100e6 else 3
        lp = 0 if fpd >= 10e6 else 1 if fpd >= 5e6 else 2 if fpd >= 2.5e6 else 3
        check(f(r, "FCAL_HPFD_ADJ") == hp and f(r, "FCAL_LPFD_ADJ") == lp, name + ": FCAL_HPFD/LPFD_ADJ")
        # VCO partial assist (8.1.4.1): VCO4 (4650-5200 MHz, Table 136: CAPCTRL 136 -> 25, DACISET 195 -> 172) holds 5000
        check(f(r, "VCO_SEL") == 4 and f(r, "VCO_SEL_FORCE") == 0, name + ": VCO_SEL = VCO4, not forced")
        check(f(r, "VCO_CAPCTRL_STRT") == round(136 - 350 * 111 / 550), name + ": VCO_CAPCTRL_STRT (eq. 5)")
        check(f(r, "VCO_DACISET_STRT") == round(195 - 350 * 23 / 550), name + ": VCO_DACISET_STRT (eq. 6)")
        # charge pump: Table 2, scaled with N' = 2N
        ua = L.CPG_UA[f(r, "CPG")]
        kvco = 50 + (73 - 50) * (5000 - 4650) / (5200 - 4650)       # MHz/V, VCO4 at 5.0 GHz (Table 135, equation 4)
        check(f(r, "CPG") == p["cpg"], name + ": CPG matches the plan table")
        bw, pm = loop_of(ua * 1e-6, 2 * n, kvco * 1e6)
        check(50 <= pm <= 70, name + ": phase margin %.1f deg" % pm)
        if ua < 6875:
            check(50e3 <= bw <= 80e3, name + ": Icp %d uA gives a loop of %.0f kHz" % (ua, bw / 1e3))
        else:
            check(20e3 <= bw <= 64e3, name + ": Icp at its maximum, a loop of %.0f kHz" % (bw / 1e3))
        # outputs (Tables 52-54)
        check(f(r, "OUTA_MUX") == 1, name + ": RFoutA = VCO")
        check(f(r, "OUTB_MUX") == 0, name + ": RFoutB = channel divider")
        chdiv = {0: 2, 1: 4, 3: 8, 5: 16, 7: 32, 9: 64, 12: 128, 14: 256}.get(f(r, "CHDIV"))     # Table 83
        check(chdiv == 16, name + ": CHDIV = 16")
        check(fvco / chdiv == 312.5e6 and fvco / chdiv * 16 == 5.0e9, name + ": RFoutB 312.5 MHz; the DCU's x16 = 5 Gb/s")
        check(f(r, "OUTA_PD") == 0 and f(r, "OUTB_PD") == 0, name + ": both outputs on")
        # input pins and lock detect (Tables 66, 67)
        check(f(r, "INPIN_IGNORE") == 0 and f(r, "INPIN_FMT") == 0, name + ": SYNC/SysRefReq CMOS, not ignored")
        check(f(r, "LD_TYPE") == 1, name + ": lock detect = VCOCal and Vtune")
        check(f(r, "IPBUF_TYPE") == 0 and f(r, "IPBUF_TERM") == 0,
              name + ": OSCin differential, internal 50 ohm off (the 100 ohm across OSCin is external)")
        # SYSREF: off on DroneChirp-ECP5 (the MC100EP196B delay aligns the GT data); the delay registers keep their default
        check(f(r, "SYSREF_EN") == 0, name + ": SYSREF off")
        d = (f(r, "JESD_DAC1_CTRL"), f(r, "JESD_DAC2_CTRL"), f(r, "JESD_DAC3_CTRL"), f(r, "JESD_DAC4_CTRL"))
        check(list(d) == vec["sysref_delay_table"][vec["sysref_delay_default"]], name + ": default delay in R73/R74")
        check(f(r, "SYSREF_PULSE_CNT") == 0, name + ": SYSREF_PULSE_CNT")
        # "Program Xh to this field" values that differ from reset
        check(r[29] == 0x0000 and r[30] == 0x18A6 and r[52] == 0x0421 and r[57] == 0x0020, name + ": R29/R30/R52/R57")
        check((r[20] >> 14) == 1 and (r[71] & 3) == 1 and (r[78] & 1) == 1, name + ": R20[15:14], R71[1:0], R78[0]")
        # every fixed field holds its programmed value
        for reg, fl in L.F.items():
            if reg in L.READ_ONLY:
                continue
            for fld in fl:
                if fld[2] is None:
                    w = fld[0] - fld[1] + 1
                    v = (r[reg] >> fld[1]) & ((1 << w) - 1)
                    check(v == fld[4], name + ": R%d[%d:%d] = %#x, data sheet says %#x" % (reg, fld[0], fld[1], v, fld[4]))
    # Table 140, independently of the generator's formula: the listed rows, then the structure between them
    t = vec["sysref_delay_table"]
    rows = {0: (36, 27, 0, 0), 36: (0, 63, 0, 0), 37: (0, 62, 1, 0), 99: (0, 0, 63, 0), 100: (0, 0, 62, 1),
            162: (0, 0, 0, 63), 163: (1, 0, 0, 62), 200: (38, 0, 0, 25)}
    for s, row in rows.items():
        check(tuple(t[s]) == row, "Table 140 row %d" % s)
    check(len(t) == 201, "201 delay steps")
    for s in range(201):
        nz = [i for i in range(4) if t[s][i]]
        check(sum(t[s]) == 63, "step %d: the two active counters sum to 63" % s)
        check(len(nz) <= 2, "step %d: at most two counters active" % s)
        check(all(0 <= x <= 63 for x in t[s]), "step %d: 6-bit fields" % s)
    for s in range(1, 201):
        check(sum(abs(a - b) for a, b in zip(t[s], t[s - 1])) == 2, "step %d: one count moves between counters" % s)
    print("lmx2572 words: %d checks, %d failures" % (checks, failures))
    print("  not determined from the data sheet text:")
    for k, v in vec["not_from_datasheet"].items():
        print("   - %s: %s" % (k, v))
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
