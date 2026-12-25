"""The telemetry sheet (docs/TELEMETRY.md, Prompt 40; references 14xx): what the board measures of itself and where it
can be probed.

    item 1   REF_MON: the LTC6957-1's OUT2 (now on), LVPECL, AC-coupled into an FPGA PCLK pair, terminated here
    item 2   Vtune: 100 k from the loop filter's node into a TLV9001 follower, to the ADC
    item 3   the ADC: ADS7128, 8 x 12 bits on the pMCU's sensors bus (0x17)
    item 4   two more ADL5904s: the reference after the input pad, the 5 GHz clock (the first fan-out's spare output)
    item 5   seven TMP1075s (0x58-0x5E): the FPGA, the PHY, the three bucks, the 5 V entry, the clock section
    item 6   BME688 (0x76): pressure, humidity, temperature, at a cool edge
    item 7   LSM6DSO (0x6A): 6-axis IMU, both interrupts to the FPGA
    item 8   TRIG OUT: an FPGA ball through a 74LVC2G17 (both halves, 68 ohm each) to an MMCX
    item 9   MMCX test points, each a 470 ohm pick-off and a DC block
    item 10  the fifth sampler: either channel's post-filter tap through a PE42540 (absorptive) into an NB7V52M on the second fan-out
             stage (with samplers 0 and 1), out to DCU1 channel 0's receiver

The clock (item 10's): the first ADCLK944 (signal sheet) keeps Q0 and Q2 for the flip-flops; its Q1 now feeds this
sheet's ADCLK944, which clocks GNSS samplers 0 and 1 and the monitor sampler (Q0, Q1, Q2; Q3 open): every sampler on
the same stage.  Its Q3 is the monitor output: the 5 GHz detector on one leg, the CLK TP on the other.
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import sch_util as U
from sch_util import part, note, title, pin_to, W
from sch_gnss import Grid, two
from sch_power import pflag, hl, block


def chip(g, key, ref, by_name, span=2, value=None):
    x, y = g.at(span)
    p = part(key, ref, x, y, value=value)
    U.pins_to_bars(p, key, by_name, rail_len=20.32)
    return p


def detector(g, ref, src, name, out, dcblock=None):
    """An ADL5904 level monitor as on the output chains (sch_signal.channel): 220 ohm TF from the line to node T, 49.9 ohm
    TF to ground there, 10 nF C0G into RFIN; DECL 4.02 ohm + 100 nF, CRMS 100 nF from DECL, the envelope comparator
    unused (VIN- held high through 10 k, RST low)."""
    if dcblock:
        two(g, dcblock, U.nref("C"), src, name + "_AC")
        src = name + "_AC"
    two(g, "R 220 TF", U.nref("R"), src, name + "_T")
    two(g, "R 49.9 TF", U.nref("R"), name + "_T", "GND")
    two(g, "C 10nF C0G", U.nref("C"), name + "_T", name + "_IN")
    x, y = g.at(2)
    det = part("ADL5904", ref, x, y)
    for pin, net in (("1", name + "_IN"), ("2", "NC"), ("6", "NC"), ("8", "NC"), ("3", "NC"), ("12", "NC"), ("13", "NC"),
                     ("4", name + "_DECL"), ("9", name + "_CRMS"), ("5", "+3V3_RF"), ("15", "GND"), ("16", name + "_VINM"),
                     ("11", "GND"), ("EP", "GND")):            # as sch_signal.channel draws its detectors
        pin_to(det, pin, net, length=20.32 if pin == "16" else 5.08)
    pin_to(det, "7", "+3V3_RF", length=12.7)
    pin_to(det, "14", "+3V3_RF", length=20.32)
    pin_to(det, "10", out)
    two(g, "R 4.02", U.nref("R"), name + "_DECL", name + "_DECLR")
    two(g, "C 100nF", U.nref("C"), name + "_DECLR", "GND")
    two(g, "C 100nF", U.nref("C"), name + "_DECL", name + "_CRMS")
    two(g, "R 10k", U.nref("R"), "+3V3_RF", name + "_VINM")
    two(g, "C 100pF", U.nref("C"), "+3V3_RF", "GND")
    two(g, "C 100nF", U.nref("C"), "+3V3_RF", "GND")


def mmcx_tp(g, src, name, value, cap="C 100nF", r="R 1k"):
    """A test point: a pick-off resistor from the line (at the line: the stub is the resistor), a DC block, the MMCX.
    1 k on a live line (coordinator, 2026-11-25: the largest the instrument still reads): -26.4 dB into a 50 ohm
    instrument, the line seeing 1.05 k (0.21 dB) only while one is connected; 470 ohm (-20.3 dB) on a spare output,
    whose loading costs nothing."""
    two(g, r, U.nref("R"), src, name + "_R")
    two(g, cap, U.nref("C"), name + "_R", name)
    x, y = g.at()
    j = part("MMCX", U.nref("J"), x, y, value=value)
    pin_to(j, "1", name)
    pin_to(j, "2", "GND")


def build(S):
    U.begin(S, ref_base=1400)
    title(20, 18, "Telemetry: the fifth sampler, the reference counted, Vtune, detectors, temperatures, environment, motion, "
          "TRIG OUT, test points", size=3.0)
    x0 = 30.48
    # ---------------------------------------------------------------------------------- +2V5_SMP: the samplers' rail
    g = block(x0, 50.8, "+2V5_SMP: the second fan-out and all three samplers on their own TPS7A9401 (INA226 at 0x45)")
    chip(g, "TPS7A94", "U1419", {"IN": "+3V3", "EN_UV": "+3V3", "PG": "NC", "FB_PG": "SMP_FBPG", "GND": "GND",
                                 "NR/SS": "SMP_NR", "SNS": "ISNS_SMP", "OUT": "ISNS_SMP", "Thermal_pad": "GND"})
    two(g, "C 10uF", U.nref("C"), "+3V3", "GND")
    two(g, "R 16.9k TF", U.nref("R"), "SMP_NR", "GND")           # 150 uA x 16.9 k = 2.535 V, as +2V5_CML
    two(g, "C 4.7uF", U.nref("C"), "SMP_NR", "GND")
    two(g, "R 10k", U.nref("R"), "ISNS_SMP", "SMP_FBPG")
    two(g, "R 1k", U.nref("R"), "SMP_FBPG", "GND")
    two(g, "C 10uF", U.nref("C"), "ISNS_SMP", "GND")
    g.row()
    two(g, "R 0.05 SNS", U.nref("R"), "ISNS_SMP", "+2V5_SMP")
    chip(g, "INA226", "U1420", {"IN+": "ISNS_SMP", "IN-": "+2V5_SMP", "VBUS": "+2V5_SMP", "VS": "+3V3", "GND": "GND",
                                "A1": "+3V3", "A0": "+3V3", "SDA": "SNS_SDA", "SCL": "SNS_SCL", "ALERT": "NC"})
    two(g, "C 100nF", U.nref("C"), "+3V3", "GND")
    pflag(g, "+2V5_SMP")
    g.row()
    note(x0, g.bottom() + 2, "+2V5_CML (the pod's U406) would carry 0.81 A with the second ADCLK944 and the fifth sampler "
         "added (0.97 A at the budget's +20 %, of its 1 A): so the receive side gets its own regulator, the pod's own "
         "circuit (sch_control.ldo: 16.9 k TF for 2.535 V, FB_PG 10 k / 1 k, 4.7 uF on NR/SS, SNS at the output node), "
         "and +2V5_CML keeps the transmit side (the first ADCLK944, both flip-flops).  The INA226 at 0x45 (A1 and A0 to "
         "VS) reads it through 50 mohm.", cols=80)
    # ------------------------------------------------------------------------------------- the second fan-out stage
    g = block(x0, g.bottom() + 40, "The second fan-out stage (item 10): ADCLK944 on the first one's Q1, clocking every sampler")
    two(g, "C 100pF", U.nref("C"), "CLK_FO2_P", "FO2_INP")
    two(g, "C 100pF", U.nref("C"), "CLK_FO2_N", "FO2_INN")
    chip(g, "ADCLK944", "U1401", {"CLK": "FO2_INP", "CLK_N": "FO2_INN", "VT": "FO2_VREF", "VREF": "FO2_VREF",
                                  "VCC": "+2V5_SMP", "VEE": "GND", "EPAD": "GND", "Q0": "CLK_S0_P", "Q0_N": "CLK_S0_N",
                                  "Q1": "CLK_S1_P", "Q1_N": "CLK_S1_N", "Q2": "CLK_SM_P", "Q2_N": "CLK_SM_N",
                                  "Q3": "NC", "Q3_N": "NC"})
    two(g, "C 100nF", U.nref("C"), "FO2_VREF", "GND")
    for k in range(2):
        two(g, "C 100pF", U.nref("C"), "+2V5_SMP", "GND")
        two(g, "C 100nF", U.nref("C"), "+2V5_SMP", "GND")
    g.row()
    for net in ("CLK_S0_P", "CLK_S0_N", "CLK_S1_P", "CLK_S1_N", "CLK_SM_P", "CLK_SM_N"):
        two(g, "R 100", U.nref("R"), net, "GND")              # each leg's DC path at the driver (its figure 16)
    for net, shape in (("CLK_FO2_P", "input"), ("CLK_FO2_N", "input"), ("CLK_S0_P", "output"), ("CLK_S0_N", "output"),
                       ("CLK_S1_P", "output"), ("CLK_S1_N", "output")):
        hl(g, net, shape)
    g.row()
    note(x0, g.bottom() + 2, "As the first stage (sch_signal.fanout): AC-coupled in through 100 pF a leg, VT tied to VREF "
         "with 100 nF; each used output leg a 100 ohm pull-down at the driver; Q3 open.  The stage adds about 100 ps "
         "(its tPD) and its share of the trace: fixed, and calibrated like the transmit-to-sampler offset already is.  "
         "All three samplers sit on this stage, so they share edges; the flip-flops stay on the first.", cols=80)
    # ------------------------------------------------------------------------------------------ the monitor sampler
    g = block(x0, g.bottom() + 40, "The fifth sampler (item 10): either channel's post-filter tap, 1 bit at 5 Gb/s, into DCU1 ch0 RX")
    for ch, rf in (("A", "MON_RF1"), ("B", "MON_RF2")):
        two(g, "R 470", U.nref("R"), "POSTF_" + ch, "MON_%s_T" % ch)          # at the line, beside the detector tap
        two(g, "C 10nF C0G", U.nref("C"), "MON_%s_T" % ch, rf)
    # the coordinator's choice (2026-11-25): the PE42540, absorptive, as the band switches: each tap always sees 50 ohm,
    # selected or not, so switching the monitor never changes what is transmitted.  RF1 (V1 0, V2 0) channel A, RF2
    # (V1 1, V2 0) channel B (datasheets/txt/pe42540.txt Table 5); RF3 and RF4 unused (terminated inside); V2 low
    sw = chip(g, "PE42540", "U1402", {"RF1": "MON_RF1", "RF2": "SKIP", "RF3": "NC", "RF4": "NC", "RFC": "MON_RFC",
                                      "V1": "MON_SEL", "V2": "GND", "VDD": "+3V3", "VSS_EXT": "GND", "GND": "GND"}, span=3)
    pin_to(sw, "7", "MON_RF2", length=10.16)                    # RF2's label clear of RF1's and RF3's flags
    two(g, "C 100pF", U.nref("C"), "+3V3", "GND")
    two(g, "C 100nF", U.nref("C"), "+3V3", "GND")
    two(g, "R 10k", U.nref("R"), "MON_SEL", "GND")               # U107 P16 an input: channel A
    two(g, "C 10nF C0G", U.nref("C"), "MON_RFC", "SM_D")
    two(g, "R 10k", "R1446", "MON_RFC", "GND")                   # (2026-12-24) the switch's common held at 0 V between two capacitors
    two(g, "C 10nF C0G", U.nref("C"), "SM_DB", "GND")            # D-bar at AC ground, as D sees it
    g.row()
    sm = chip(g, "NB7V52M", "U1403", {"D": "SM_D", "D_N": "SM_DB", "Q": "SM_Q", "Q_N": "SM_QB", "R_N": "SM_RB",
                                      "CLK": "SM_CK", "CLK_N": "SM_CKB", "VCC": "+2V5_SMP", "VEE": "GND", "EP": "GND",
                                      "VTR_N": "NC", "VTD": "SM_VT", "VTD_N": "SM_VT", "VTCLK": "SM_VT", "VTCLK_N": "SM_VT",
                                      "VTR": "SM_VT", "R": "SM_VT"})
    two(g, "C 100pF", U.nref("C"), "+2V5_SMP", "GND")
    two(g, "C 100nF", U.nref("C"), "+2V5_SMP", "GND")
    two(g, "R 49.9", U.nref("R"), "+2V5_SMP", "SM_VT")            # the samplers' bias: 49.9 over 150 ohm, 1.88 V
    two(g, "R 150", U.nref("R"), "SM_VT", "GND")
    two(g, "C 100nF", U.nref("C"), "SM_VT", "GND")
    two(g, "R 1k", U.nref("R"), "+2V5_SMP", "SM_RB")              # R-bar high: always run
    # (layout agent 7's swap helper, 2026-11-26, rp8: the twist check) the clock's legs cross at the blocks' entries
    # (CLK_SM_N into CLK's block, CLK_SM_P into CLK-bar's) and the outputs' at the blocks' exits (Q's block to RX2_N,
    # Q-bar's to RX2_P), so both pairs run straight; each an inversion the gateware absorbs (the sheet's note)
    two(g, "C 100pF", U.nref("C"), "CLK_SM_N", "SM_CK")
    two(g, "C 100pF", U.nref("C"), "CLK_SM_P", "SM_CKB")
    g.row()
    two(g, "R 49.9 TF", U.nref("R"), "+2V5_SMP", "SM_Q")
    two(g, "R 49.9 TF", U.nref("R"), "+2V5_SMP", "SM_QB")
    two(g, "C 100nF", U.nref("C"), "SM_Q", "RX2_N")              # DCU1 ch0 RX: its internal 50 ohm terminates it
    two(g, "C 100nF", U.nref("C"), "SM_QB", "RX2_P")
    for net, shape in (("POSTF_A", "input"), ("POSTF_B", "input"), ("MON_SEL", "input"), ("RX2_P", "output"),
                       ("RX2_N", "output")):
        hl(g, net, shape)
    g.row()
    note(x0, g.bottom() + 2, "Each channel's line, just after its detector tap, gives 470 ohm into the PE42540's port: "
         "-20.3 dB, so about -25 dBm (35 mV p-p) at the sampler for the nominal -3.4 dBm on the line, after the switch's "
         "1 dB.  The switch is absorptive: each tap always sees 50 ohm, selected or not, so each line always carries the "
         "same 520 ohm shunt (0.41 dB, a constant, in the output's calibration) and switching the monitor never changes "
         "the transmitted signal.  MON_SEL low (the 10 k, U107 P16 an input): channel A (RF1); high: B (RF2).  The PE42540 runs on +3V3 as the band switches do, V1 straight from the FPGA, V2 low.  10 nF C0G blocks: the switch's ports must sit at 0 V, the sampler's D at 1.88 V.  The "
         "sampler is the GNSS lanes' circuit (sch_gnss.lane): 49.9 / 150 ohm bias, R-bar high, Q and Q-bar 49.9 ohm "
         "pull-ups and 100 nF to DCU1 channel 0's receiver.  The gateware correlates its stream with the pattern.  "
         "Both pairs are wired P/N-swapped at their blocks so each runs straight on the board: the clock (CLK_SM_P into "
         "CLK-bar) samples on the other edge, a static offset of 100 ps (half a 5 GHz period) that the gateware's "
         "calibration owns; Q drives RX2_N, so the gateware negates the sampled bits.", cols=80)
    # --------------------------------------------------------------------------------------------------- REF_MON
    x0 = 420.0                                                     # the second column
    g = block(x0, 50.8, "REF_MON (item 1): the reference from REF IN's bypass node (rp17; the LTC6957-1's OUT2 before), into an FPGA PCLK pair")
    for leg, other in (("P", "N"), ("N", "P")):
        # (rp17, no squarer) SQ2_N carries the reference from R182 (signal sheet): its pull-down (R1421) is not fitted
        two(g, "R 150", U.nref("R"), "SQ2_" + leg, "GND", dnp=leg == "N")   # the LVPECL output's DC path, at the pins
        # (layout agent 7's swap helper, 2026-11-26, rp8: the twist check) the legs cross at the blocks' exits (OUT2+ to
        # REF_MON_N, the M20 ball), so the pair runs straight: an edge counter, so the inversion does not matter
        two(g, "C 100nF", U.nref("C"), "SQ2_" + leg, "REF_MON_" + other)
        # (rp17) REF_MON_P's bias through 1 k, not 49.9 ohm: it no longer terminates a line, and 1 k keeps it off the
        # reference's node (R1420)
        two(g, "R 49.9" if leg == "N" else "R 1k", U.nref("R"), "REF_MON_" + leg, "REFMON_BIAS")
    two(g, "R 20k", U.nref("R"), "+3V3", "REFMON_BIAS")
    two(g, "R 10k", U.nref("R"), "REFMON_BIAS", "GND")
    two(g, "C 100nF", U.nref("C"), "REFMON_BIAS", "GND")
    g.row()
    for net, shape in (("SQ2_P", "input"), ("SQ2_N", "input"), ("REF_MON_P", "output"), ("REF_MON_N", "output")):
        hl(g, net, shape)
    g.row()
    note(x0, g.bottom() + 2, "From rp17 (no squarer): SQ2_N takes REF IN's bypass node through R182 (signal sheet), 100 nF "
         "into REF_MON_P, biased at 1.1 V (20 k / 10 k) through 1 k; REF_MON_N sits at the bias, AC-grounded through its "
         "100 nF and SQ2_P's 150 ohm: a square wave of 0.5-1.7 V p-p about 1.1 V across the FPGA's differential input.  "
         "With the LTC6957-1 fitted (R182 off, R1421 fitted, R1420 49.9 ohm) this was its OUT2: 150 ohm to ground on each "
         "leg, 100 nF a leg, 2 x 49.9 ohm across the pair, as P2C_CLK.  The gateware counts it against CLK25 and against each PPS: the GPSDO's presence, frequency and "
         "phase in flight.  The legs cross at the 100 nF blocks' exits (OUT2+ to REF_MON_N) so the pair runs straight on "
         "the board: REF_MON is inverted, which an edge counter does not see.", cols=80)
    # -------------------------------------------------------------------------------------------------- detectors
    g = block(x0, g.bottom() + 40, "Two more ADL5904 level monitors (item 4): the reference after the pad, the 5 GHz clock")
    detector(g, "U1404", "REF_SQIN", "DREF", "DET_REF")
    g.row()
    detector(g, "U1405", "CLK_MON_P", "DCLK", "DET_CLK", dcblock="C 100pF")
    g.row()
    for net, shape in (("REF_SQIN", "input"), ("CLK_MON_P", "input"), ("CLK_MON_N", "input")):
        hl(g, net, shape)
    g.row()
    note(x0, g.bottom() + 2, "Each as on the output chains: 220 ohm TF into 49.9 ohm TF, 10 nF C0G into RFIN; 36.5 mV/dB, "
         "-30 to +15 dBm; to the ADC (DET_REF on AIN1, DET_CLK on AIN2).  REF: from the squarer's input node (after the 6 dB "
         "pad and its 100 nF; 10 MHz): about -15 dB, so -25 to -5 dBm for the -4 to +16 dBm REF IN range; the node sees 270 "
         "ohm against the pad's 37.4 ohm arm (about 1 dB less at the squarer, inside its 0.2-2 V p-p).  CLK: the first "
         "fan-out's spare output Q3 (CLK_MON), P leg through 100 pF (its DC stays on its 100 ohm pull-down): the 5 GHz "
         "amplitude the flip-flops see from the same chip.", cols=80)
    g = block(x0, g.bottom() + 40, "Vtune (item 2) and the slow ADC (item 3): ADS7128, 0x17 on the sensors bus")
    two(g, "R 100k", U.nref("R"), "PLL_VTUNE", "VT_IN")            # at the loop filter's Vtune node
    two(g, "C 1nF C0G", U.nref("C"), "VT_IN", "GND")
    chip(g, "TLV9001", "U1406", {"+": "VT_IN", "-": "VT_BUF", "OUT": "VT_BUF", "V+": "+3V3", "V-": "GND"})
    two(g, "C 100nF", U.nref("C"), "+3V3", "GND")
    two(g, "R 1k", U.nref("R"), "VT_BUF", "ADC_VTUNE")
    two(g, "C 1nF C0G", U.nref("C"), "ADC_VTUNE", "GND")
    two(g, "R 10k", U.nref("R"), "DLY_FTUNE_A", "ADC_FTUNE")
    g.row()
    chip(g, "ADS7128", "U1407", {"AIN0": "ADC_VTUNE", "AIN1": "DET_REF", "AIN2": "DET_CLK", "AIN3": "NC",
                                 "AIN4": "NC", "AIN5": "ADC_SP5", "AIN6": "ADC_SP6", "AIN7": "ADC_SP7",
                                 "AVDD": "+3V3", "DVDD": "+3V3", "DECAP": "ADC_DECAP", "ADDR": "ADC_DECAP", "GND": "GND",
                                 "PAD": "GND", "SCL": "SNS_SCL", "SDA": "SNS_SDA", "ALERT": "NC"})
    two(g, "C 1uF", U.nref("C"), "+3V3", "GND")
    two(g, "C 1uF", U.nref("C"), "ADC_DECAP", "GND")
    two(g, "C 100nF", U.nref("C"), "+3V3", "GND")
    for k in range(5, 8):
        x, y = g.at()
        tp = part("TP", U.nref("TP"), x, y, value="ADC_SP%d" % k)
        pin_to(tp, "1", "ADC_SP%d" % k)
    g.row()
    for net, shape in (("PLL_VTUNE", "input"), ("DLY_FTUNE_A", "input"), ("ADC_FTUNE", "output"),
                       ("SNS_SCL", "input"), ("SNS_SDA", "bidirectional")):
        hl(g, net, shape)
    g.row()
    note(x0, g.bottom() + 2, "Vtune: 100 k at the loop filter's node (placed there: the trace beyond it carries no loop "
         "current), 1 nF, a TLV9001 follower (5 pA bias: 0.5 uV across the 100 k), 1 k and 1 nF into AIN0.  ADC channels: "
         "AIN0 Vtune, AIN1 DET_REF, AIN2 DET_CLK, AIN3 and AIN4 unused (2026-11-27: the FTUNE "
         "node's 10 k now goes to the pMCU's PA6, ADC_FTUNE; the Cube's 5 V sense was deleted), AIN5-7 spares on test pads.  Reference AVDD (+3V3): 0.8 mV a step.  ADDR to DECAP: 0x17 (its Table 2).  The pMCU reads it.", cols=80)
    # ------------------------------------------------------------------------------------------------ temperatures
    col2_bottom = g.bottom()                                       # (the P26 block goes under this column, at the end)
    x0 = 810.0                                                     # the third column
    g = block(x0, 50.8, "Seven more TMP1075s (item 5), 0x58-0x5E: each placed at its heat source")
    tmps = (("TMP FPGA", "GND", "SNS_SDA", "GND"), ("TMP PHY", "GND", "SNS_SDA", "+3V3"),
            ("TMP 5V BUCK", "GND", "SNS_SCL", "GND"), ("TMP 3V3 BUCK", "GND", "SNS_SCL", "+3V3"),
            ("TMP 1V2 BUCK", "+3V3", "SNS_SDA", "GND"), ("TMP 5V IN", "+3V3", "SNS_SDA", "+3V3"),
            ("TMP CLOCK", "+3V3", "SNS_SCL", "GND"))
    for k, (val, a2, a1, a0) in enumerate(tmps):
        t = chip(g, "TMP1075", "U%d" % (1408 + k), {"SDA": "SNS_SDA", "SCL": "SNS_SCL", "ALERT": "NC", "GND": "GND",
                                                     "A2": "SKIP", "A1": "SKIP", "A0": "SKIP", "V+": "+3V3"})
        for pin, net, ln in (("7", a0, 5.08), ("6", a1, 12.7), ("5", a2, 22.86)):     # staggered: flags clear of each other
            pin_to(t, pin, net, length=ln)
        two(g, "C 100nF", U.nref("C"), "+3V3", "GND")
        if k % 3 == 2:
            g.row()
    g.row()
    note(x0, g.bottom() + 2, "Addresses (TMP1075 Table 7-2: A2 A1 A0): 0x58 FPGA (0 SDA 0), 0x59 PHY (0 SDA 1), 0x5A the 5 V "
         "buck (0 SCL 0), 0x5B the 3.3 V buck (0 SCL 1), 0x5C the 1.2 V buck (1 SDA 0), 0x5D the 5 V entry, beside the "
         "XT30 and the LM74800's FETs (1 SDA 1), 0x5E the clock section (1 SCL 0).  The pod's four are at 0x4C-0x4E and 0x5F (U513, moved from 0x4F in rp14) and "
         "its TMP117s at 0x48-0x4B.", cols=80)
    # --------------------------------------------------------------------------------------------- environment, motion
    g = block(x0, g.bottom() + 40, "Environment (item 6, BME688 at 0x76) and motion (item 7, LSM6DSO at 0x6A)")
    chip(g, "BME688", "U1415", {"GND": "GND", "CSB": "+3V3", "SDI": "SNS_SDA", "SCK": "SNS_SCL", "SDO": "GND",
                                "VDDIO": "+3V3", "VDD": "+3V3"})
    two(g, "C 100nF", U.nref("C"), "+3V3", "GND")
    two(g, "C 100nF", U.nref("C"), "+3V3", "GND")
    chip(g, "LSM6DSO", "U1416", {"SDO/SA0": "GND", "SDX": "GND", "SCX": "GND", "INT1": "IMU_INT1", "VDDIO": "+3V3",
                                 "GND": "GND", "VDD": "+3V3", "INT2": "IMU_INT2", "OCS_AUX": "NC", "SDO_AUX": "NC",
                                 "CS": "+3V3", "SCL": "SNS_SCL", "SDA": "SNS_SDA"})
    two(g, "C 100nF", U.nref("C"), "+3V3", "GND")
    two(g, "C 100nF", U.nref("C"), "+3V3", "GND")
    g.row()
    for net in ("IMU_INT1", "IMU_INT2"):
        hl(g, net, "output")
    g.row()
    note(x0, g.bottom() + 2, "BME688 (the BME280 is out of stock; the BME680's successor, same LGA-8): CSB to VDDIO for "
         "I2C, SDO to ground for 0x76; its gas heater stays off.  At a board edge away from the heater zone and the "
         "bucks, with a slot or a window in the enclosure.  LSM6DSO: CS high for I2C, SA0 low for 0x6A, the auxiliary SPI "
         "pins as its Table 1 asks (SDx, SCx to ground; OCS_Aux, SDO_Aux open); INT1 and INT2 to FPGA balls, so the "
         "gateware can time-stamp its data-ready against PPS.", cols=80)
    # ------------------------------------------------------------------------------------------------- TRIG OUT
    g = block(x0, g.bottom() + 40, "TRIG OUT (item 8): an FPGA ball, a 74LVC2G17 (both halves), 2 x 68 ohm, an MMCX")
    chip(g, "LVC2G17", "U1417", {"1A": "TRIG_OUT", "2A": "TRIG_OUT", "1Y": "TRIG_Y1", "2Y": "TRIG_Y2", "VCC": "+3V3",
                                 "GND": "GND"})
    two(g, "C 100nF", U.nref("C"), "+3V3", "GND")
    two(g, "R 10k", U.nref("R"), "TRIG_OUT", "GND")              # low while the FPGA is unconfigured
    two(g, "R 68 1206", U.nref("R"), "TRIG_Y1", "TRIG_J")        # (rp15) 1206, 0.25 W: a shorted jack puts up to 0.16 W in each
    two(g, "R 68 1206", U.nref("R"), "TRIG_Y2", "TRIG_J")
    x, y = g.at()
    j = part("MMCX", U.nref("J"), x, y, value="TRIG OUT", production="fit")      # an output, not a test jack
    pin_to(j, "1", "TRIG_J")
    pin_to(j, "2", "GND")
    hl(g, "TRIG_OUT", "input")
    g.row()
    note(x0, g.bottom() + 2, "The two halves in parallel through 68 ohm each: 34 ohm out (the item's 33 ohm), 2.0 V into a "
         "50 ohm scope input at 20 mA a gate (the 74LVC2G17's +-24 mA at 3.3 V; one gate through 33 ohm would need 40 mA), "
         "3.3 V into a high-impedance one.", cols=80)
    # --------------------------------------------------------------------------------------------- MMCX test points
    g = block(x0, g.bottom() + 40, "Test points (item 9): MMCX jacks, each a 470 ohm pick-off and a DC block")
    for src, name, value, cap, r in (("SQ_P", "TP_REF", "REF TP", "C 100nF", "R 1k"),
                                     ("CLK_MON_N", "TP_CLK", "CLK TP", "C 100pF", "R 470"),     # the spare output; 5 GHz
                                     ("FFQ_A", "TP_FFA", "FF A TP", "C 100nF", "R 1k"), ("FFQ_B", "TP_FFB", "FF B TP", "C 100nF", "R 1k"),
                                     ("POSTF_A", "TP_OUTA", "OUT A TP", "C 100nF", "R 1k"),
                                     ("POSTF_B", "TP_OUTB", "OUT B TP", "C 100nF", "R 1k")):
        mmcx_tp(g, src, name, value, cap, r)
    g.row()
    for net in ("SQ_P", "FFQ_A", "FFQ_B"):
        hl(g, net, "input")
    g.row()
    note(x0, g.bottom() + 2, "REF after the squarer (OUT1's + leg, SQ_P), the bit clock after the fan-out (the first "
         "stage's spare Q3, - leg; 470 ohm), each channel's flip-flop output before its rows (FFQ), each channel's "
         "post-filter signal at the detector tap (POSTF); 1 k on every live line (0.21 dB while probed).  The LMK1D1204's OUT2 (the GT refclk) is the signal sheet's J106, DCU1 "
         "channel 0's TX the FPGA sheet's J1003/J1004, the GNSS samplers' inputs MMCXs on the GNSS sheet.  Each pick-off "
         "sits at its line; the 50 ohm trace after it may run to the edge.  With nothing connected the line sees an open "
         "stub behind the resistor; with an instrument, 1.05 k (0.21 dB) or 520 ohm (0.41 dB).", cols=80)
    # ----------------------------------------------------------------------------------------------- test pads
    g = block(x0, g.bottom() + 40, "Test pads: the buses, PPS, and the rails without one elsewhere")
    for net in ("SNS_SCL", "SNS_SDA", "PMCU_SCL", "PMCU_SDA", "SPI_SCK", "SPI_MOSI", "PPS_GPSDO", "PPS_F9P",
                "+2V5_SMP", "+3V3_RF", "+3V3_PLL", "+3V3_DLY", "+2V8_GNSS", "+5V_BUCK", "+1V0_PHY",
                "+3V3_ETH", "+1V8_FTDI", "+2V5_AUX", "+1V2_HTX"):
        x, y = g.at()
        tp = part("TP", U.nref("TP"), x, y, value=net)
        pin_to(tp, "1", net)
    g.row()
    for net, shape in (("PMCU_SCL", "input"), ("PMCU_SDA", "bidirectional"), ("SPI_SCK", "input"), ("SPI_MOSI", "input"),
                       ("PPS_GPSDO", "input"), ("PPS_F9P", "input")):
        hl(g, net, shape)
    g.row()
    # --------------------------------------------------- P26: high-frequency decoupling at the clock parts' supply pins
    # (the RF fork of the layout rework agent, 2026-11-26; gen/p26.py has the table and the pin each capacitor serves).
    # Fixed references above this sheet's own, so no other reference moves.
    import p26
    x0 = 420.0
    g = block(x0, col2_bottom + 40, "High-frequency decoupling (PARITY P26): 100 pF and 100 nF within 1 mm of every "
              "LMX2572 supply pin, 1 uF beside every NB7V52M")
    for ref, key, rail, chip_, pin in p26.NEW:
        two(g, key, ref, rail, "GND")
    g.row()
    note(x0, g.bottom() + 2, "S3's PDN check (2026-11-26) found the clock parts' decoupling 3.8-10 mm from their supply "
         "pins: 12-29 ohm at 1 GHz.  The rule (docs/SIMULATION_PLAN.md section 5, PARITY P26): every CML, LVPECL or PLL "
         "supply pin has its 100 pF and 100 nF within 1 mm, on the same side or directly beneath on a shared via, and a "
         "1 uF per flip-flop pair (one beside each NB7V52M here: the transmit pair stands 52 mm apart).  These add the "
         "LMX2572's six 100 pF (pins 7, 11, 15, 21, 26, 37) and the 100 nF its pins 15, 26 and 37 lacked (they had 1 uF "
         "only), and the five 1 uF (U201, U301, U710, U810, U1403).  The ADCLK944s, the samplers and the flip-flops had "
         "their 100 pF and 100 nF already (their own blocks); the placement moves them to the pins (gen/p26.PINS).",
         cols=80)
