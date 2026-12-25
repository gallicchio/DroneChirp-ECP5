#!/usr/bin/env python3
"""lmx2572_regs.py - the LMX2572's register words for DroneChirp-TXR, from fields transcribed from the data sheet.

Source: TI LMX2572 data sheet SNAS740B (October 2017, revised January 2019), datasheets/lmx2572.pdf, text in
datasheets/txt/lmx2572.txt.  Every register's fields are copied from its "Register Rn Field Descriptions" table
(section 7.6, Tables 8-133, pages 28-63); the page and table are kept with each register below.  The script checks the
transcription against the register-map summary's POR column (section 7.6, pages 24-27): the reset value assembled from
the field tables must equal it for every register.

DroneChirp-ECP5: the frequency plan (VCO 5.000 GHz; RFoutA = VCO; RFoutB = CHDIV 16, 312.5 MHz; SYSREF off) is made for
each supported (DroneChirp-TXR, the pod: VCO 3.75 GHz, RFoutB = SYSREF 117.1875 MHz)
reference (10, 25, 50, 100 MHz) and written to src/gen/lmx2572_regs.h as the 24-bit words the firmware sends, in the
order section 7.5.1.1 gives (R0 with RESET = 1, then R125 ... R1, then R0).  test/gen/lmx2572_vectors.json gets the
same words plus the plan and the SYSREF delay table, for the host tests.

    python3 tools/lmx2572_regs.py            # writes the header and the vectors, prints the plans
    python3 tools/lmx2572_regs.py --check    # fails if the committed files differ from what it would write

Bits the data sheet text does not determine (see NOT_FROM_DATASHEET below and the README):
  * SYSREF_DIV's encoding.  Table 141 lists the Post-SR divider as "4, 6, 8, 10, ..., 4096, 4098" and R72 has an
    11-bit SYSREF_DIV field (reset 1), but Table 80 does not say how the code maps to the division.  Codes 0..2047
    for the even values 4..4098 fit code = (div - 4) / 2, and the LMX2594 data sheet (datasheets/lmx2594.pdf, same
    SYSREF block and range) says exactly that in its register table: "R72[10:0] SYSREF_DIV ... 0: Divide by 4,
    1: Divide by 6, 2: Divide by 8, ... 2047: Divide by 4098".  Used here: code 0 for divide-by-4.  To confirm on
    the board: RFoutB must measure 117.1875 MHz.
  * The rows of Table 140 marked "..." are taken as the straight-line steps between the rows given (each listed row
    is consistent with that: two neighbouring DACs, summing to 63, one moving up and one down per step).  The
    LMX2594's R73 description says the same of its JESD_DAC fields: "Two of these must be zero and the other two
    values must sum to 63."
  * Whether a change of JESD_DAC1..4 takes effect without a new SysRefReq edge (the text does not say).
  (OSCin is no longer on this list: the schematic decides it.  Rev B's LTC6957-1 drives LVPECL, AC-coupled by
  100 nF on each leg, with its 150 ohm pull-downs at the squarer and an external 100 ohm across OSCinP/OSCinM
  (gen/sch_signal.py pll(); R108 in hardware/checks/netlist.net).  So IPBUF_TYPE = 0, differential, and IPBUF_TERM = 0:
  Table 13's internal 50 ohm on each pin would double-terminate it.  Rev A's tool set IPBUF_TERM = 1, assuming no
  external resistor.)
  * OUTA_PWR / OUTB_PWR are left at their reset value (34); figure 166 shows little gain above 35.  To set on the
    bench for the ADCLK944 and LMK1D1204 inputs.
"""
import argparse
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
FW = os.path.dirname(HERE)
ROOT = os.path.dirname(FW)
HEADER = os.path.join(FW, "src", "gen", "lmx2572_regs.h")
VECTORS = os.path.join(FW, "test", "gen", "lmx2572_vectors.json")
DELAY_H = os.path.join(FW, "test", "gen", "lmx2572_delay_table.h")

# --------------------------------------------------------------------------------------------------------------------
# 1. The register map, field by field.
#    Each field: (msb, lsb, name, reset) for a named field, or (msb, lsb, None, reset, program) for a field the
#    data sheet says to "Program Xh to this field" (program may differ from reset: R20, R29, R30, R52, R57, R71, R78).
#    TABLE[reg] = (table number, page) of its field-description table.
# --------------------------------------------------------------------------------------------------------------------
F = {}
F[0] = [(15, 15, "RAMP_EN", 0), (14, 14, "VCO_PHASE_SYNC_EN", 0), (13, 12, None, 2, 2), (11, 11, "ADD_HOLD", 0),
        (10, 10, None, 0, 0), (9, 9, "OUT_MUTE", 1), (8, 7, "FCAL_HPFD_ADJ", 0), (6, 5, "FCAL_LPFD_ADJ", 0),
        (4, 4, None, 1, 1), (3, 3, "FCAL_EN", 1), (2, 2, "MUXOUT_LD_SEL", 1), (1, 1, "RESET", 0),
        (0, 0, "POWERDOWN", 0)]
F[1] = [(15, 3, None, 0x101, 0x101), (2, 0, "CAL_CLK_DIV", 0)]
F[2] = [(15, 0, None, 0x500, 0x500)]
F[3] = [(15, 0, None, 0x782, 0x782)]
F[4] = [(15, 0, None, 0xA43, 0xA43)]
F[5] = [(15, 13, None, 1, 1), (12, 12, "IPBUF_TYPE", 1), (11, 11, "IPBUF_TERM", 0), (10, 0, None, 0xC8, 0xC8)]
F[6] = [(15, 11, "LDO_DLY", 0x19), (10, 0, None, 2, 2)]
F[7] = [(15, 15, None, 0, 0), (14, 14, "OUT_FORCE", 0), (13, 0, None, 0xB2, 0xB2)]
F[8] = [(15, 15, None, 0, 0), (14, 14, "VCO_DACISET_FORCE", 0), (13, 12, None, 2, 2), (11, 11, "VCO_CAPCTRL_FORCE", 0),
        (10, 0, None, 0, 0)]
F[9] = [(15, 15, None, 0, 0), (14, 14, "MULT_HI", 0), (13, 13, None, 0, 0), (12, 12, "OSC_2X", 0),
        (11, 0, None, 4, 4)]
F[10] = [(15, 12, None, 1, 1), (11, 7, "MULT", 1), (6, 0, None, 0x78, 0x78)]
F[11] = [(15, 12, None, 0xB, 0xB), (11, 4, "PLL_R", 1), (3, 0, None, 8, 8)]
F[12] = [(15, 12, None, 5, 5), (11, 0, "PLL_R_PRE", 1)]
F[13] = [(15, 0, None, 0x4000, 0x4000)]
F[14] = [(15, 7, None, 0x30, 0x30), (6, 3, "CPG", 8), (2, 0, None, 0, 0)]
F[15] = [(15, 0, None, 0x60E, 0x60E)]
F[16] = [(15, 9, None, 0, 0), (8, 0, "VCO_DACISET", 0x80)]
F[17] = [(15, 9, None, 0, 0), (8, 0, "VCO_DACISET_STRT", 0x96)]
F[18] = [(15, 0, None, 0x64, 0x64)]
F[19] = [(15, 8, None, 0x27, 0x27), (7, 0, "VCO_CAPCTRL", 0xB7)]
F[20] = [(15, 14, None, 0, 1), (13, 11, "VCO_SEL", 6), (10, 10, "VCO_SEL_FORCE", 0), (9, 0, None, 0x48, 0x48)]
F[21] = [(15, 0, None, 0x409, 0x409)]
F[22] = [(15, 0, None, 0x1, 0x1)]
F[23] = [(15, 0, None, 0x7C, 0x7C)]
F[24] = [(15, 0, None, 0x71A, 0x71A)]
F[25] = [(15, 0, None, 0x624, 0x624)]
F[26] = [(15, 0, None, 0x808, 0x808)]
F[27] = [(15, 0, None, 0x2, 0x2)]
F[28] = [(15, 0, None, 0x488, 0x488)]
F[29] = [(15, 0, None, 0x18C6, 0x0)]        # Table 37: reset 18C6h, "Program 0h to this field"
F[30] = [(15, 0, None, 0x18C6, 0x18A6)]     # Table 38: reset 18C6h, "Program 18A6h to this field"
F[31] = [(15, 0, None, 0xC3E6, 0xC3E6)]
F[32] = [(15, 0, None, 0x5BF, 0x5BF)]
F[33] = [(15, 0, None, 0x1E01, 0x1E01)]
F[34] = [(15, 3, None, 2, 2), (2, 0, "PLL_N_18_16", 0)]
F[35] = [(15, 0, None, 0x4, 0x4)]
F[36] = [(15, 0, "PLL_N_15_0", 0x28)]
F[37] = [(15, 15, "MASH_SEED_EN", 0), (14, 14, None, 0, 0), (13, 8, "PFD_DLY_SEL", 2), (7, 0, None, 5, 5)]
F[38] = [(15, 0, "PLL_DEN_31_16", 0xFFFF)]
F[39] = [(15, 0, "PLL_DEN_15_0", 0xFFFF)]
F[40] = [(15, 0, "MASH_SEED_31_16", 0)]
F[41] = [(15, 0, "MASH_SEED_15_0", 0)]
F[42] = [(15, 0, "PLL_NUM_31_16", 0)]
F[43] = [(15, 0, "PLL_NUM_15_0", 0)]
F[44] = [(15, 14, None, 0, 0), (13, 8, "OUTA_PWR", 0x22), (7, 7, "OUTB_PD", 1), (6, 6, "OUTA_PD", 0),
         (5, 5, "MASH_RESET_N", 1), (4, 3, None, 0, 0), (2, 0, "MASH_ORDER", 2)]
F[45] = [(15, 13, None, 6, 6), (12, 11, "OUTA_MUX", 0), (10, 6, None, 0x18, 0x18), (5, 0, "OUTB_PWR", 0x22)]
F[46] = [(15, 2, None, 0x1FC, 0x1FC), (1, 0, "OUTB_MUX", 0)]
F[47] = [(15, 0, None, 0x300, 0x300)]
F[48] = [(15, 0, None, 0x3E0, 0x3E0)]
F[49] = [(15, 0, None, 0x4180, 0x4180)]
F[50] = [(15, 0, None, 0x80, 0x80)]
F[51] = [(15, 0, None, 0x80, 0x80)]
F[52] = [(15, 0, None, 0x420, 0x421)]       # Table 60: reset 420h, "Program 421h to this field"
F[53] = [(15, 0, None, 0, 0)]
F[54] = [(15, 0, None, 0, 0)]
F[55] = [(15, 0, None, 0, 0)]
F[56] = [(15, 0, None, 0, 0)]
F[57] = [(15, 0, None, 0, 0x20)]            # Table 65: reset 0h, "Program 20h to this field"
F[58] = [(15, 15, "INPIN_IGNORE", 1), (14, 14, "INPIN_HYST", 0), (13, 12, "INPIN_LVL", 0), (11, 9, "INPIN_FMT", 0),
         (8, 0, None, 1, 1)]
F[59] = [(15, 1, None, 0, 0), (0, 0, "LD_TYPE", 1)]
F[60] = [(15, 0, "LD_DLY", 0x3E8)]
F[61] = [(15, 0, None, 0xA8, 0xA8)]
F[62] = [(15, 15, "DBLBUF_EN_5", 0), (14, 14, "DBLBUF_EN_4", 0), (13, 13, "DBLBUF_EN_3", 0),
         (12, 12, "DBLBUF_EN_2", 0), (11, 11, "DBLBUF_EN_1", 0), (10, 10, "DBLBUF_EN_0", 0), (9, 0, None, 0xAF, 0xAF)]
F[63] = [(15, 0, None, 0, 0)]
F[64] = [(15, 0, None, 0x1388, 0x1388)]
F[65] = [(15, 0, None, 0, 0)]
F[66] = [(15, 0, None, 0x1F4, 0x1F4)]
F[67] = [(15, 0, None, 0, 0)]
F[68] = [(15, 0, None, 0x3E8, 0x3E8)]
F[69] = [(15, 0, "MASH_RST_COUNT_31_16", 0)]
F[70] = [(15, 0, "MASH_RST_COUNT_15_0", 0xC350)]
F[71] = [(15, 8, None, 0, 0), (7, 5, "SYSREF_DIV_PRE", 4), (4, 4, "SYSREF_PULSE", 0), (3, 3, "SYSREF_EN", 0),
         (2, 2, "SYSREF_REPEAT", 0), (1, 0, None, 0, 1)]   # Table 79: bits 1-0 reset 0h, "Program 1h"
F[72] = [(15, 11, None, 0, 0), (10, 0, "SYSREF_DIV", 1)]
F[73] = [(15, 12, None, 0, 0), (11, 6, "JESD_DAC2_CTRL", 0), (5, 0, "JESD_DAC1_CTRL", 0x3F)]
F[74] = [(15, 12, "SYSREF_PULSE_CNT", 0), (11, 6, "JESD_DAC4_CTRL", 0), (5, 0, "JESD_DAC3_CTRL", 0)]
F[75] = [(15, 11, None, 1, 1), (10, 6, "CHDIV", 0), (5, 0, None, 0, 0)]
F[76] = [(15, 0, None, 0xC, 0xC)]
F[77] = [(15, 0, None, 0, 0)]
F[78] = [(15, 12, None, 0, 0), (11, 11, "RAMP_THRESH_32", 0), (10, 10, None, 0, 0), (9, 9, "QUICK_RECAL_EN", 0),
         (8, 1, "VCO_CAPCTRL_STRT", 0x32), (0, 0, None, 0, 1)]   # Table 86: bit 0 reset 0h, "Program 1h"
F[79] = [(15, 0, "RAMP_THRESH_31_16", 0)]
F[80] = [(15, 0, "RAMP_THRESH_15_0", 0)]
F[81] = [(15, 1, None, 0, 0), (0, 0, "RAMP_LIMIT_HIGH_32", 0)]
F[82] = [(15, 0, "RAMP_LIMIT_HIGH_31_16", 0)]
F[83] = [(15, 0, "RAMP_LIMIT_HIGH_15_0", 0)]
F[84] = [(15, 1, None, 0, 0), (0, 0, "RAMP_LIMIT_LOW_32", 0)]
F[85] = [(15, 0, "RAMP_LIMIT_LOW_31_16", 0)]
F[86] = [(15, 0, "RAMP_LIMIT_LOW_15_0", 0)]
for _r in range(87, 96):
    F[_r] = [(15, 0, None, 0, 0)]
F[96] = [(15, 15, "RAMP_BURST_EN", 0), (14, 2, "RAMP_BURST_COUNT", 0), (1, 0, None, 0, 0)]
F[97] = [(15, 15, "RAMP0_RST", 0), (14, 11, None, 0, 0), (10, 7, "RAMP_TRIGB", 0), (6, 3, "RAMP_TRIGA", 0),
         (2, 2, None, 0, 0), (1, 0, "RAMP_BURST_TRIG", 0)]
F[98] = [(15, 2, "RAMP0_INC_29_16", 0), (1, 1, None, 0, 0), (0, 0, "RAMP0_DLY", 0)]
F[99] = [(15, 0, "RAMP0_INC_15_0", 0)]
F[100] = [(15, 0, "RAMP0_LEN", 0)]
F[101] = [(15, 7, None, 0, 0), (6, 6, "RAMP1_DLY", 0), (5, 5, "RAMP1_RST", 0), (4, 4, "RAMP0_NEXT", 0),
          (3, 2, None, 0, 0), (1, 0, "RAMP0_NEXT_TRIG", 0)]
F[102] = [(15, 14, None, 0, 0), (13, 0, "RAMP1_INC_29_16", 0)]
F[103] = [(15, 0, "RAMP1_INC_15_0", 0)]
F[104] = [(15, 0, "RAMP1_LEN", 0)]
F[105] = [(15, 6, "RAMP_DLY_CNT", 0x111), (5, 5, "RAMP_MANUAL", 0), (4, 4, "RAMP1_NEXT", 0), (3, 2, None, 0, 0),
          (1, 0, "RAMP1_NEXT_TRIG", 0)]
F[106] = [(15, 5, None, 0, 0), (4, 4, "RAMP_TRIG_CAL", 0), (3, 3, None, 0, 0), (2, 0, "RAMP_SCALE_COUNT", 7)]
F[107] = [(15, 0, "NOT_USED_RO", 0)]
F[108] = [(15, 0, "NOT_USED_RO", 0)]
F[109] = [(15, 0, "NOT_USED_RO", 0)]
F[110] = [(15, 11, "RO_ZERO_15_11", 0), (10, 9, "rb_LD_VTUNE", 0), (8, 8, "RO_ZERO_8", 0), (7, 5, "rb_VCO_SEL", 0),
          (4, 0, "RO_ZERO_4_0", 0)]
F[111] = [(15, 8, "RO_ZERO_15_8", 0), (7, 0, "rb_VCO_CAPCTRL", 0)]
F[112] = [(15, 9, "RO_ZERO_15_9", 0), (8, 0, "rb_VCO_DACISET", 0)]
F[113] = [(15, 0, "NOT_USED_RO", 0)]
F[114] = [(15, 11, None, 0xF, 0xF), (10, 10, "FSK_EN", 0), (9, 7, None, 0, 0), (6, 5, "FSK_SPI_LEVEL", 0),
          (4, 2, "FSK_SPI_DEV_SEL", 0), (1, 0, "FSK_MODE_SEL", 0)]
F[115] = [(15, 8, None, 0, 0), (7, 3, "FSK_DEV_SCALE", 0), (2, 0, None, 0, 0)]
for _i, _r in enumerate(range(116, 124)):
    F[_r] = [(15, 0, "FSK_DEV%d" % _i, 0)]
F[124] = [(15, 0, "FSK_SPI_FAST_DEV", 0)]
F[125] = [(15, 0, None, 0x2288, 0x2288)]

READ_ONLY = set(range(107, 114))     # Tables 115-121: type R ("Not used. (Read back only)" and the rb_ fields)

# The field-description table and its page for each register (found by scanning the text's page breaks).
TABLE = {r: (8 + r, None) for r in range(126)}
_PAGES = [28, 29, 29, 29, 30, 30, 30, 31, 31, 32, 32, 32, 33, 33, 33, 33, 34, 34, 34, 34, 35, 35, 35, 36, 36, 36, 36,
          37, 37, 37, 37, 38, 38, 38, 38, 39, 39, 39, 39, 40, 40, 40, 40, 41, 41, 42, 42, 42, 43, 43, 43, 43, 44, 44, 44,
          44, 44, 45, 45, 45, 46, 46, 46, 47, 47, 47, 47, 48, 48, 48, 48, 49, 49, 49, 50, 50, 50, 50, 51, 51, 51, 52, 52,
          52, 52, 53, 53, 53, 53, 54, 54, 54, 54, 54, 55, 55, 55, 56, 56, 56, 57, 57, 57, 58, 58, 58, 59, 59, 59, 59, 60,
          60, 60, 60, 61, 61, 61, 62, 62, 62, 62, 62, 63, 63, 63, 63]
for _r in range(126):
    TABLE[_r] = (8 + _r, _PAGES[_r])

# The register-map summary's POR column (section 7.6, pages 24-27), for the cross-check.
POR = {0: 0x221C, 1: 0x0808, 2: 0x0500, 3: 0x0782, 4: 0x0A43, 5: 0x30C8, 6: 0xC802, 7: 0x00B2, 8: 0x2000, 9: 0x0004,
       10: 0x10F8, 11: 0xB018, 12: 0x5001, 13: 0x4000, 14: 0x1840, 15: 0x060E, 16: 0x0080, 17: 0x0096, 18: 0x0064,
       19: 0x27B7, 20: 0x3048, 21: 0x0409, 22: 0x0001, 23: 0x007C, 24: 0x071A, 25: 0x0624, 26: 0x0808, 27: 0x0002,
       28: 0x0488, 29: 0x18C6, 30: 0x18C6, 31: 0xC3E6, 32: 0x05BF, 33: 0x1E01, 34: 0x0010, 35: 0x0004, 36: 0x0028,
       37: 0x0205, 38: 0xFFFF, 39: 0xFFFF, 40: 0x0000, 41: 0x0000, 42: 0x0000, 43: 0x0000, 44: 0x22A2, 45: 0xC622,
       46: 0x07F0, 47: 0x0300, 48: 0x03E0, 49: 0x4180, 50: 0x0080, 51: 0x0080, 52: 0x0420, 53: 0, 54: 0, 55: 0, 56: 0,
       57: 0x0000, 58: 0x8001, 59: 0x0001, 60: 0x03E8, 61: 0x00A8, 62: 0x00AF, 63: 0, 64: 0x1388, 65: 0, 66: 0x01F4,
       67: 0, 68: 0x03E8, 69: 0, 70: 0xC350, 71: 0x0080, 72: 0x0001, 73: 0x003F, 74: 0, 75: 0x0800, 76: 0x000C,
       77: 0, 78: 0x0064, 79: 0, 80: 0, 81: 0, 82: 0, 83: 0, 84: 0, 85: 0, 86: 0, 87: 0, 88: 0, 89: 0, 90: 0, 91: 0,
       92: 0, 93: 0, 94: 0, 95: 0, 96: 0, 97: 0, 98: 0, 99: 0, 100: 0, 101: 0, 102: 0, 103: 0, 104: 0, 105: 0x4440,
       106: 0x0007, 107: 0, 108: 0, 109: 0, 110: 0, 111: 0, 112: 0, 113: 0, 114: 0x7800, 115: 0, 116: 0, 117: 0, 118: 0,
       119: 0, 120: 0, 121: 0, 122: 0, 123: 0, 124: 0, 125: 0x2288}

NOT_FROM_DATASHEET = {
    "SYSREF_DIV": "code = (division - 4) / 2: not stated in Table 80; inferred from Table 141's range and the LMX2594's "
                  "documented encoding",
    "JESD_DAC1..4 for the steps Table 140 elides": "linear between the listed rows",
    "OUTA_PWR, OUTB_PWR": "reset value kept; to set on the bench",
}

# --------------------------------------------------------------------------------------------------------------------
# 2. Field lookup, assembly and decoding
# --------------------------------------------------------------------------------------------------------------------
FIELD_INDEX = {}
for _r, _fl in F.items():
    for _f in _fl:
        if _f[2] is not None and not _f[2].startswith(("NOT_USED", "RO_ZERO")):
            assert _f[2] not in FIELD_INDEX, _f[2]
            FIELD_INDEX[_f[2]] = (_r, _f[0], _f[1])


def check_transcription():
    """Every register covers bits 15..0 exactly once, every value fits its width, and the reset values assembled
    from the field tables equal the summary map's POR column."""
    errs = []
    for r in range(126):
        if r not in F:
            errs.append("R%d missing" % r)
            continue
        covered = 0
        reset = 0
        for f in F[r]:
            msb, lsb = f[0], f[1]
            w = msb - lsb + 1
            mask = ((1 << w) - 1) << lsb
            if covered & mask:
                errs.append("R%d bits %d-%d overlap" % (r, msb, lsb))
            covered |= mask
            for v in f[3:]:
                if v >> w:
                    errs.append("R%d %s value %#x does not fit %d bits" % (r, f[2], v, w))
            reset |= f[3] << lsb
        if covered != 0xFFFF:
            errs.append("R%d covers %#06x, not 0xFFFF" % (r, covered))
        if reset != POR[r]:
            errs.append("R%d: fields' reset %#06x != POR %#06x" % (r, reset, POR[r]))
    return errs


def programmed_defaults():
    """Each register's value with every named field at its reset value and every fixed field at the value the data
    sheet says to program."""
    regs = {}
    for r, fl in F.items():
        v = 0
        for f in fl:
            v |= (f[4] if f[2] is None else f[3]) << f[1]
        regs[r] = v
    return regs


def set_field(regs, name, value):
    r, msb, lsb = FIELD_INDEX[name]
    w = msb - lsb + 1
    if value < 0 or value >> w:
        raise ValueError("%s = %d does not fit %d bits" % (name, value, w))
    mask = ((1 << w) - 1) << lsb
    regs[r] = (regs[r] & ~mask) | (value << lsb)


def get_field(regs, name):
    r, msb, lsb = FIELD_INDEX[name]
    return (regs[r] >> lsb) & ((1 << (msb - lsb + 1)) - 1)


def decode_word(word):
    """24-bit SPI word (section 7.5: R/W, ADDR[6:0], DATA[15:0]) -> (reg, data)."""
    assert word >> 24 == 0
    assert (word >> 23) & 1 == 0, "R/W must be 0 for a write"
    return (word >> 16) & 0x7F, word & 0xFFFF


def word(reg, data):
    return (reg << 16) | (data & 0xFFFF)


# --------------------------------------------------------------------------------------------------------------------
# 3. Data-sheet tables used by the plan
# --------------------------------------------------------------------------------------------------------------------
# Table 2 (p.16): charge-pump gain, uA, by CPG code
CPG_UA = {0: 0, 1: 625, 2: 1250, 3: 1875, 4: 2500, 5: 3125, 6: 3750, 7: 4375, 8: 2500, 9: 3125, 10: 3750, 11: 4375,
          12: 5000, 13: 5625, 14: 6250, 15: 6875}
# Table 136 (p.65): VCO cores for the partial-assist start values (equations 5 and 6)
VCO_CORES = {1: (3200, 3650, 131, 19, 138, 137), 2: (3650, 4200, 143, 25, 162, 142), 3: (4200, 4650, 135, 34, 126, 114),
             4: (4650, 5200, 136, 25, 195, 172), 5: (5200, 5750, 133, 20, 190, 163), 6: (5750, 6400, 151, 27, 256, 204)}


def sysref_delay_dacs(step):
    """Table 140 (p.71): SYSREF delay step 0..200 -> (JESD_DAC1, DAC2, DAC3, DAC4)."""
    if not 0 <= step <= 200:
        raise ValueError("delay step %d outside 0..200 (Table 140: > 200 invalid)" % step)
    if step <= 36:
        return (36 - step, 27 + step, 0, 0)
    if step <= 99:
        return (0, 63 - (step - 36), step - 36, 0)
    if step <= 162:
        return (0, 0, 63 - (step - 99), step - 99)
    return (step - 162, 0, 0, 63 - (step - 162))


TABLE_140_ROWS = {0: (36, 27, 0, 0), 36: (0, 63, 0, 0), 37: (0, 62, 1, 0), 99: (0, 0, 63, 0), 100: (0, 0, 62, 1),
                  162: (0, 0, 0, 63), 163: (1, 0, 0, 62), 200: (38, 0, 0, 25)}

# --------------------------------------------------------------------------------------------------------------------
# 4. The frequency plan
# --------------------------------------------------------------------------------------------------------------------
# DroneChirp-ECP5 (2026-11-25, PLAN.md section 3.1): 5 Gb/s. RFoutA = VCO at 5.000 GHz to the ADCLK944; RFoutB = CHDIV
# 16 = 312.5 MHz, through the MC100EP196B delay to the LMK1D1204 and the ECP5's DCU (x16). The pod's SYSREF output
# cannot make an ECP5 refclk at 5 GHz (equation 7, Table 141), so SYSREF is off and the delay chip does the alignment.
# SYNC: VCO_PHASE_SYNC_EN = 1 in the sequence (8.1.6: set through software).  Figure 170 puts this plan in category 3 (312.5 MHz is no
# whole multiple of any listed reference), where only the SYNC pin, timed against OSCin, fixes CHDIV's phase; until 2026-12-24 this
# comment said category 2.  What is open and how to measure it: README.md, "RFoutB's phase against the reference".
F_VCO = 5_000_000_000
CHDIV_CODE = 5                # R75 CHDIV code 5 = divide by 16 (Table 83)
CHDIV_VALUE = 16
SYSREF_DIV_PRE = 2            # R71 code 2 = divide by 2 (Table 79); SYSREF disabled on this board
SYSREF_DIV_VALUE = 4          # Post-SR division (Table 141: 4, 6, 8, ...)
SYSREF_DELAY_DEFAULT = 100    # the middle of 0..200 until the eye search sets it
# (2026-12-24, a reviewer's finding: sim/pll_loop.py's loop gain had been 2 pi too high, and the pump was set about five times too low by
# it: 20 kHz where 102 was stated.)  With the filter on the board and Kvco 64.6 MHz/V (5.0 GHz on VCO4, Table 135, equation 4) 43.75 uA
# for each unit of N' gives 64 kHz, 65 degrees and the least jitter (141 fs); the pump's 6.875 mA ends that at N' 157.
ICP_PER_N_UA = 43.75

# For each reference: Pre-R and Post-R so that fVCO / fPD = N' is even (SYNC mode needs N = N'/2, section 8.1.8,
# and the plan keeps N an integer).  fPD 10 MHz (N' 375) and fPD 50 MHz (N' 75) would need N = 187.5 and 37.5, i.e.
# fractional N, so 10 MHz runs at fPD 5 MHz and 50/100 MHz at fPD 25 MHz.  See the README.
# At 5 GHz every listed reference gives an even N' at fPD = ref (10 MHz: N' 500), so the 10/25/50 MHz plans run at
# fPD = ref; 100 MHz runs at fPD 50 MHz to keep N = 50 well above Table 3's 24.
PLANS = [
    dict(ref_hz=10_000_000, r_pre=1, r=1),
    dict(ref_hz=25_000_000, r_pre=1, r=1),
    dict(ref_hz=50_000_000, r_pre=1, r=1),
    dict(ref_hz=100_000_000, r_pre=1, r=2),
    # 125 MHz, the drone's LBE-1421 (the owner, 2026-12-01; sim/PATH_MODEL.md 11.17.9: the in-band floor lower and the
    # reference's harmonics out of L1), last so the other plans keep their indices.  fPD 62.5 MHz (N 40, above Table 3's
    # 24): CPG 6 = 3.75 mA, 68 kHz, 64.5 deg, 141 fs; the in-band floor 3 dB below fPD 31.25 MHz's, which stood here until
    # the loop gain was corrected.  The pod (3.75 GHz) runs 125 MHz at fPD 62.5 MHz as well.
    # The input doubler (OSC_2X) stays off at every reference, 10 MHz too, where it would halve N': with it M = 2 in the
    # data sheet's figure 170, and with CHDIV 16 the divider's phase could then not be set by SYNC (category 4).
    dict(ref_hz=125_000_000, r_pre=1, r=2),
]


def choose_cpg(n_prime):
    """Charge pump scaled with N' so the loop's bandwidth stays at ICP_PER_N_UA's 64 kHz as far as the pump reaches; Table 2
    is not linear in the code, so pick the code whose current is nearest in ratio (codes 1-7 and 12-15 only)."""
    target = ICP_PER_N_UA * n_prime
    best = None
    for code, ua in CPG_UA.items():
        if code == 0 or 8 <= code <= 11:     # 8-11 duplicate 4-7
            continue
        err = abs(math.log(ua / target))
        if best is None or err < best[0]:
            best = (err, code, ua)
    return best[1], best[2], target


def fcal_hpfd_adj(fpd):     # Table 8, R0[8:7]
    if fpd <= 37.5e6:
        return 0
    if fpd <= 75e6:
        return 1
    if fpd <= 100e6:
        return 2
    return 3


def fcal_lpfd_adj(fpd):     # Table 8, R0[6:5]
    if fpd >= 10e6:
        return 0
    if fpd >= 5e6:
        return 1
    if fpd >= 2.5e6:
        return 2
    return 3


def pfd_dly_sel_integer(fvco):   # Table 3 (p.17), integer column
    return 0 if fvco < 4e9 else 1


def vco_start(fvco_mhz):
    """Section 8.1.4.1 partial assist: the core holding fVCO, and equations 5 and 6 with Table 136."""
    for core, (fmin, fmax, cmin, cmax, amin, amax) in VCO_CORES.items():
        if fmin <= fvco_mhz < fmax:
            capctrl = round(cmin - (fvco_mhz - fmin) * (cmin - cmax) / (fmax - fmin))
            daciset = round(amin - (fvco_mhz - fmin) * (amin - amax) / (fmax - fmin))
            return core, capctrl, daciset
    raise ValueError(fvco_mhz)


def make_plan(p):
    ref = p["ref_hz"]
    fpd = ref / (p["r_pre"] * p["r"])
    n_prime = F_VCO / fpd
    assert abs(n_prime - round(n_prime)) < 1e-9, "N' must be an integer"
    n_prime = int(round(n_prime))
    assert n_prime % 2 == 0, "SYNC mode: N = N'/2 must be an integer (ref %d)" % ref
    n = n_prime // 2
    cpg, icp_ua, target_ua = choose_cpg(n_prime)
    core, capctrl, daciset = vco_start(F_VCO / 1e6)
    regs = programmed_defaults()
    # R0 (Table 8)
    set_field(regs, "VCO_PHASE_SYNC_EN", 1)        # SYNC mode: CHDIV's phase (Figure 170, category 2)
    set_field(regs, "OUT_MUTE", 1)
    set_field(regs, "FCAL_HPFD_ADJ", fcal_hpfd_adj(fpd))
    set_field(regs, "FCAL_LPFD_ADJ", fcal_lpfd_adj(fpd))
    set_field(regs, "FCAL_EN", 1)
    set_field(regs, "MUXOUT_LD_SEL", 1)            # MUXout = lock detect
    set_field(regs, "RESET", 0)
    set_field(regs, "POWERDOWN", 0)
    # reference path (Tables 9, 13, 17-20)
    set_field(regs, "CAL_CLK_DIV", 0 if ref <= 200e6 else 1)
    set_field(regs, "IPBUF_TYPE", 0)               # differential (the LTC6957-1's LVPECL, AC-coupled), Table 134
    set_field(regs, "IPBUF_TERM", 0)               # internal 50 ohm off: the 100 ohm across OSCin is external
    set_field(regs, "OSC_2X", 0)
    set_field(regs, "MULT", 1)                     # bypassed
    set_field(regs, "MULT_HI", 0)
    set_field(regs, "PLL_R_PRE", p["r_pre"])
    set_field(regs, "PLL_R", p["r"])
    # charge pump (Table 22, Table 2)
    set_field(regs, "CPG", cpg)
    # VCO calibration start (8.1.4.1)
    set_field(regs, "VCO_SEL", core)
    set_field(regs, "VCO_SEL_FORCE", 0)
    set_field(regs, "VCO_CAPCTRL_STRT", capctrl)
    set_field(regs, "VCO_DACISET_STRT", daciset)
    set_field(regs, "QUICK_RECAL_EN", 0)
    # N divider, integer (Tables 42, 44, 45, 52, 3)
    set_field(regs, "PLL_N_18_16", n >> 16)
    set_field(regs, "PLL_N_15_0", n & 0xFFFF)
    set_field(regs, "PFD_DLY_SEL", pfd_dly_sel_integer(F_VCO))
    set_field(regs, "MASH_ORDER", 0)               # integer mode
    set_field(regs, "PLL_NUM_31_16", 0)
    set_field(regs, "PLL_NUM_15_0", 0)
    set_field(regs, "MASH_SEED_EN", 0)
    # outputs (Tables 52-54)
    set_field(regs, "OUTA_PD", 0)
    set_field(regs, "OUTB_PD", 0)
    set_field(regs, "OUTA_MUX", 1)                 # VCO
    set_field(regs, "OUTB_MUX", 0)                 # channel divider (Table 54)
    set_field(regs, "CHDIV", CHDIV_CODE)           # divide by 16: 312.5 MHz
    # SYNC / SysRefReq pins (Table 66): not ignored in SYNC mode, CMOS
    set_field(regs, "INPIN_IGNORE", 0)
    set_field(regs, "INPIN_FMT", 0)
    # lock detect (Table 67)
    set_field(regs, "LD_TYPE", 1)                  # VCO calibration done and Vtune in range
    # SYSREF (Tables 79-82, equation 7, Table 141)
    set_field(regs, "SYSREF_DIV_PRE", SYSREF_DIV_PRE)
    set_field(regs, "SYSREF_PULSE", 0)
    set_field(regs, "SYSREF_EN", 0)                # off: the MC100EP196B aligns the GT data instead
    set_field(regs, "SYSREF_REPEAT", 0)            # master mode: continuous
    set_field(regs, "SYSREF_DIV", (SYSREF_DIV_VALUE - 4) // 2)
    d1, d2, d3, d4 = sysref_delay_dacs(SYSREF_DELAY_DEFAULT)
    set_field(regs, "JESD_DAC1_CTRL", d1)
    set_field(regs, "JESD_DAC2_CTRL", d2)
    set_field(regs, "JESD_DAC3_CTRL", d3)
    set_field(regs, "JESD_DAC4_CTRL", d4)
    set_field(regs, "SYSREF_PULSE_CNT", 0)
    # checks against the data sheet's limits
    assert 5e6 <= ref <= 250e6                     # Table 1 OSCin
    assert 0.25e6 <= fpd <= 250e6                  # 6.5 fPD, integer channel
    assert 3.2e9 <= F_VCO <= 6.4e9                 # 7.3.5
    assert n >= (24 if F_VCO >= 4.9e9 else 20)     # Table 3, integer column
    f_sysref = F_VCO / CHDIV_VALUE                 # RFoutB: the channel divider's output (the name kept for the callers)
    assert f_sysref == 312_500_000
    seq = [word(0, programmed_defaults()[0] | (1 << 1))]          # R0 with RESET = 1 (7.5.1.1 step 5)
    seq += [word(r, regs[r]) for r in range(125, 0, -1) if r not in READ_ONLY]
    seq += [word(0, regs[0])]                                     # R0 last, FCAL_EN = 1
    return dict(ref_hz=ref, fpd_hz=fpd, n_prime=n_prime, pll_n=n, r_pre=p["r_pre"], r=p["r"], cpg=cpg,
                icp_ua=icp_ua, icp_target_ua=target_ua, vco_core=core, capctrl_strt=capctrl, daciset_strt=daciset,
                f_sysref=f_sysref, regs=regs, seq=seq)


def loop_check(plan):
    """Bandwidth, phase margin and jitter from sim/pll_loop.py with the fitted filter, if it can be imported."""
    try:
        sys.path.insert(0, os.path.join(ROOT, "sim"))
        import numpy as np
        import pll_loop
        fitted = json.load(open(os.path.join(ROOT, "build", "pll_loop.json")))["fitted"]
    except Exception as e:                      # noqa: BLE001  (the plan does not depend on it)
        return dict(note="sim/pll_loop.py not run: %s" % e)
    fc, pm = pll_loop.margins(fitted, plan["icp_ua"] * 1e-6, plan["n_prime"])
    f = np.logspace(0, 7.5, 3000)
    tot = pll_loop.phase_noise(fitted, f, plan["icp_ua"] * 1e-6, plan["n_prime"], plan["fpd_hz"])
    return dict(bw_khz=round(fc / 1e3, 1), pm_deg=round(pm, 1), jitter_fs=round(pll_loop.jitter(tot, f) * 1e15))


# --------------------------------------------------------------------------------------------------------------------
# 5. Output
# --------------------------------------------------------------------------------------------------------------------
def render_header(plans):
    L = []
    L.append("/* lmx2572_regs.h - GENERATED by tools/lmx2572_regs.py from the LMX2572 data sheet (SNAS740B).")
    L.append(" * Do not edit: change the script and run `make gen`.")
    L.append(" *")
    L.append(" * DroneChirp-ECP5: VCO 5.000 GHz, integer N, SYNC mode (VCO_PHASE_SYNC_EN = 1, N = N'/2, section 8.1.8);")
    L.append(" * RFoutA = VCO (OUTA_MUX 1); RFoutB = channel divider (OUTB_MUX 0), CHDIV 16: 312.5 MHz, the ECP5")
    L.append(" * DCU's refclk (x16 = 5 Gb/s) through the MC100EP196B delay.  SYSREF is off; the SYSREF delay")
    L.append(" * defines below are kept for the code's interface and do nothing on this board.")
    L.append(" * Each sequence: R0 with RESET = 1, then R125 ... R1 (read-only R107-R113 skipped), then R0 (7.5.1.1).")
    L.append(" */")
    L.append("#ifndef LMX2572_REGS_H")
    L.append("#define LMX2572_REGS_H")
    L.append("#include <stdint.h>")
    L.append("")
    L.append("#define LMX2572_SEQ_LEN %d" % len(plans[0]["seq"]))
    L.append("#define LMX2572_NUM_PLANS %d" % len(plans))
    L.append("#define LMX2572_SYSREF_DELAY_DEFAULT %d" % SYSREF_DELAY_DEFAULT)
    L.append("#define LMX2572_SYSREF_DELAY_MAX 200")
    L.append("#define LMX2572_REG_JESD12 73   /* R73: JESD_DAC2_CTRL[11:6], JESD_DAC1_CTRL[5:0] (Table 81) */")
    L.append("#define LMX2572_REG_JESD34 74   /* R74: SYSREF_PULSE_CNT[15:12], JESD_DAC4_CTRL[11:6], JESD_DAC3_CTRL[5:0] */")
    L.append("#define LMX2572_R0_FCAL_EN (1u << 3)")
    L.append("#define LMX2572_R0_RESET (1u << 1)")
    L.append("")
    L.append("typedef struct {")
    L.append("    uint32_t ref_hz;      /* reference on OSCin */")
    L.append("    uint32_t fpd_hz;      /* phase-detector frequency */")
    L.append("    uint16_t pll_n;       /* PLL_N = N'/2 */")
    L.append("    uint8_t  pll_r;       /* PLL_R (post-R) */")
    L.append("    uint8_t  cpg;         /* charge-pump code (Table 2) */")
    L.append("    const uint32_t *seq;  /* LMX2572_SEQ_LEN 24-bit words, sent in order */")
    L.append("} lmx2572_plan_t;")
    L.append("")
    for p in plans:
        lc = p.get("loop", {})
        L.append("/* %g MHz reference: fPD %g MHz (Pre-R %d, R %d), N' %d, PLL_N %d, CPG %d = %d uA (target %.0f uA);"
                 % (p["ref_hz"] / 1e6, p["fpd_hz"] / 1e6, p["r_pre"], p["r"], p["n_prime"], p["pll_n"], p["cpg"],
                    p["icp_ua"], p["icp_target_ua"]))
        if "bw_khz" in lc:
            L.append(" * loop (sim/pll_loop.py, fitted filter): bandwidth %.1f kHz, phase margin %.1f deg, jitter %d fs"
                     " rms 1 kHz-20 MHz */" % (lc["bw_khz"], lc["pm_deg"], lc["jitter_fs"]))
        else:
            L.append(" */")
        L.append("static const uint32_t lmx2572_seq_%dmhz[LMX2572_SEQ_LEN] = {" % (p["ref_hz"] // 1_000_000))
        for i in range(0, len(p["seq"]), 8):
            L.append("    " + ", ".join("0x%06X" % w for w in p["seq"][i:i + 8]) + ",")
        L.append("};")
        L.append("")
    L.append("static const lmx2572_plan_t lmx2572_plans[LMX2572_NUM_PLANS] = {")
    for p in plans:
        L.append("    { %du, %du, %d, %d, %d, lmx2572_seq_%dmhz }," % (p["ref_hz"], int(p["fpd_hz"]), p["pll_n"], p["r"],
                                                                     p["cpg"], p["ref_hz"] // 1_000_000))
    L.append("};")
    L.append("")
    L.append("#endif")
    return "\n".join(L) + "\n"


def render_vectors(plans):
    out = dict(source="tools/lmx2572_regs.py", f_vco=F_VCO, sysref_div_pre=SYSREF_DIV_PRE,
               sysref_div_value=SYSREF_DIV_VALUE, sysref_delay_default=SYSREF_DELAY_DEFAULT,
               sysref_delay_table=[list(sysref_delay_dacs(s)) for s in range(201)],
               not_from_datasheet=NOT_FROM_DATASHEET, plans=[])
    for p in plans:
        out["plans"].append({k: v for k, v in p.items() if k != "regs"})
    return json.dumps(out, indent=1) + "\n"


def render_delay_table():
    L = ["/* lmx2572_delay_table.h - GENERATED by tools/lmx2572_regs.py: Table 140 (JESD_DAC1..4 for SYSREF delay",
         " * steps 0-200), for test/test_lmx2572.c to check the firmware's own mapping against. */",
         "static const unsigned char lmx2572_delay_table[201][4] = {"]
    for s_ in range(201):
        L.append("    { %d, %d, %d, %d }," % sysref_delay_dacs(s_))
    L.append("};")
    return "\n".join(L) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="fail if the committed outputs are stale")
    a = ap.parse_args()
    errs = check_transcription()
    if errs:
        raise SystemExit("transcription errors:\n  " + "\n  ".join(errs))
    for s, row in TABLE_140_ROWS.items():
        assert sysref_delay_dacs(s) == row, (s, sysref_delay_dacs(s), row)
    plans = [make_plan(p) for p in PLANS]
    for p in plans:
        p["loop"] = loop_check(p)
        print("%5.0f MHz ref: fPD %5.1f MHz, R %d, N' %3d, PLL_N %3d, CPG %2d (%4d uA, target %4.0f), %s" % (
            p["ref_hz"] / 1e6, p["fpd_hz"] / 1e6, p["r"], p["n_prime"], p["pll_n"], p["cpg"], p["icp_ua"],
            p["icp_target_ua"], p["loop"]))
    hdr = render_header(plans)
    vec = render_vectors(plans)
    dly = render_delay_table()
    if a.check:
        stale = [path for path, text in ((HEADER, hdr), (VECTORS, vec), (DELAY_H, dly))
                 if not os.path.exists(path) or open(path).read() != text]
        if stale:
            raise SystemExit("stale: " + ", ".join(stale) + " (run make gen)")
        print("lmx2572_regs: outputs up to date")
        return
    os.makedirs(os.path.dirname(HEADER), exist_ok=True)
    os.makedirs(os.path.dirname(VECTORS), exist_ok=True)
    open(HEADER, "w").write(hdr)
    open(VECTORS, "w").write(vec)
    open(DELAY_H, "w").write(dly)
    print("wrote %s, %s and %s" % (os.path.relpath(HEADER, FW), os.path.relpath(VECTORS, FW),
                                   os.path.relpath(DELAY_H, FW)))


if __name__ == "__main__":
    main()
