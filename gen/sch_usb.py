"""The USB sheet: the USB-C that programs the board, gives it a serial console and powers it on the bench, and the
FT2232H behind it (ported from ECP5-2ADC-2DAC's gen/sheet_usb.py, with its rev A faults fixed).  References 12xx.

Rev A's faults (ECP5-2ADC-2DAC bringup/REVB.md) and what this sheet does about each:
  * row 12: VPHY (4) and VPLL (9) were fed 1.8 V from VREGOUT; the data sheet asks 3.0-3.6 V.  Here they are +3V3
    through a 600 ohm bead (+3V3_FTPHY, the LC filter the data sheet recommends); VREGOUT feeds only VCORE.
  * row 13: D+ and D- were swapped at the chip (`dmp, dpp = u.pin("8"), u.pin("7")`, and pin 7 is DM).  Here every
    FT2232H pin is joined by its NAME (DP, DM) from KiCad's symbol, and tools/pin_audit.py walks the pair from the
    USB-C's D+ through the USBLC6-2SC6's I/O1 (1 to 6) to the chip's DP.
  * row 6: the host can reload and watch the FPGA: ADBUS4 drives PROGRAMN through 1 k (the PROG button still wins),
    ADBUS5 reads DONE and ADBUS6 INITN.
  * row 2 (power-cycling from the PC): not fixed here; the power sheet's ideal-diode mux keeps drone power first.

Channel A is MPSSE JTAG (ADBUS0-3: TCK, TDI, TDO, TMS; openFPGALoader -c ft2232), channel B the serial console
(BDBUS0 TXD to the FPGA's UART_RX, BDBUS1 RXD from UART_TX, RTS# and DTR# as FPGA inputs).
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import sch_util as U
from sch_util import part, note, title, pin_to, pins_to
from sch_gnss import Grid, two


def build(S):
    U.begin(S, ref_base=1200)
    title(20, 18, "USB: the USB-C (programming, serial console, bench power) and the FT2232H", size=3.0)
    # ---- the connector, its CC resistors, ESD ----
    j = part("USBC", "J1201", 60.96, 101.6, value="USB-C PROG / SERIAL / 5V")
    g = Grid(116.84, 60.96, 4)
    pins_to(j, "USBC", {"VBUS": "VBUS", "GND": "GND", "SHIELD": "GND", "CC1": "USB_CC1", "CC2": "USB_CC2", "D+": "USB_DP",
                        "D-": "USB_DM", "SBU1": "NC", "SBU2": "NC"})
    two(g, "R 5.1k", "R1201", "USB_CC1", "GND")
    two(g, "R 5.1k", "R1202", "USB_CC2", "GND")
    x, y = g.at(2)
    e = part("USBLC6", "U1201", x, y)
    # (layout agent 7's swap helper, 2026-11-26, rp8: the twist check) D+ through I/O1 and D- through I/O2 (the pod's way
    # round was D- through I/O1): with U1201 under the receptacle (mirrored) and the FT2232H's DP west of DM, USB_DP_F
    # and USB_DM_F then run straight, and D+ and D- leave the receptacle by its B6/A7 pads (D+ west)
    for n, net in (("1", "USB_DP"), ("6", "USB_DP_F"), ("3", "USB_DM"), ("4", "USB_DM_F"), ("5", "VBUS"), ("2", "GND")):
        pin_to(e, n, net)
    g.row()
    two(g, "R 10k", "R1205", "USB_CC1", "MON_CC1")
    two(g, "R 10k", "R1206", "USB_CC2", "MON_CC2")
    for net in ("VBUS",):                           # (MON_CC1/MON_CC2 stay on this sheet since 2026-11-27: the ADC below)
        x, y = g.at()
        U.W((x - 10.16, y), (x + 5.08, y))
        U.label(x - 10.16, y, net)
        U.S.hlabel(x + 5.08, y, net, shape="output", rot=0)
    g.row()
    note(30.48, max(g.bottom(), 150) + 2, "USB-C: a device (5.1 k Rd on CC1 and CC2), USB 2.0 full/high speed.  Its VBUS goes to the "
         "power sheet's ideal-diode mux, which takes it only when the drone input is absent.  CC1 and CC2 reach the pMCU's "
         "ADC through 10 k (MON_CC1, MON_CC2: since 2026-11-27 an ADS7128 beside the connector, 0x10 on the pMCU's sensors bus): the source's current limit (0.2-0.66 V default USB, 0.66-1.23 V 1.5 A, "
         "above 3 A, across the 5.1 k Rd), so the heaters stay within it on the bench.  ESD: USBLC6-2SC6, D+ through "
         "I/O1 (pins 1 to 6), D- through I/O2 (pins 3 to 4): the channels chosen so both pairs run straight on the "
         "board (USB cannot be inverted).", cols=70)
    # ---- the FT2232H ----
    u = part("FT2232HL", "U1202", 406.4, 190.5)
    g = Grid(500.38, 60.96, 6)
    by = {"DP": "USB_DP_F", "DM": "USB_DM_F", "OSCI": "FT_OSCI", "OSCO": "FT_OSCO", "REF": "FT_REF", "TEST": "GND",
          "~{RESET}": "FT_RESET_N", "VPHY": "+3V3_FTPHY", "VPLL": "+3V3_FTPHY", "VREGIN": "+3V3", "VREGOUT": "+1V8_FTDI",
          "VCORE": "+1V8_FTDI", "VCCIO": "+3V3", "GND": "GND", "AGND": "GND",
          "ADBUS0": "FT_TCK", "ADBUS1": "FT_TDI", "ADBUS2": "FT_TDO", "ADBUS3": "FT_TMS",
          "ADBUS4": "FT_PROGRAMN", "ADBUS5": "FT_DONE", "ADBUS6": "FT_INITN", "ADBUS7": "NC",
          "BDBUS0": "FT_TXD", "BDBUS1": "FT_RXD", "BDBUS2": "FT_RTS_N", "BDBUS3": "NC", "BDBUS4": "FT_DTR_N",
          "BDBUS5": "NC", "BDBUS6": "NC", "BDBUS7": "NC", "EECS": "EE_CS", "EECLK": "EE_CLK", "EEDATA": "EE_DATA",
          "~{SUSPEND}": "NC", "~{PWREN}": "NC"}
    for k in range(8):
        by["ACBUS%d" % k] = "NC"
        by["BCBUS%d" % k] = "NC"
    U.pins_to_bars(u, "FT2232HL", by)
    g.row()
    # supplies: VCORE x3 and the regulator's output, VCCIO x4 and VREGIN, the PHY's filtered 3.3 V
    for c in ["C 4.7uF 0402", "C 100nF", "C 100nF", "C 100nF"]:
        two(g, c, U.nref("C"), "+1V8_FTDI", "GND")
    for c in ["C 4.7uF", "C 100nF", "C 100nF", "C 100nF", "C 100nF", "C 100nF"]:
        two(g, c, U.nref("C"), "+3V3", "GND")
    x, y = g.at()
    U.bead(x, y, "FB600", "FB1201", "+3V3", "+3V3_FTPHY")
    from sch_power import pflag
    pflag(g, "+3V3_FTPHY")
    two(g, "C 4.7uF", U.nref("C"), "+3V3_FTPHY", "GND")
    two(g, "C 100nF", U.nref("C"), "+3V3_FTPHY", "GND")
    two(g, "C 100nF", U.nref("C"), "+3V3_FTPHY", "GND")
    g.row()
    # the crystal, REF, RESET#
    x, y = g.at(2)
    xt = part("XTAL12", "Y1201", x, y, value="12MHz")
    pins_to(xt, "XTAL12", {"1": "FT_OSCI", "3": "FT_OSCO", "G": "GND"})
    two(g, "C 27pF", U.nref("C"), "FT_OSCI", "GND")
    two(g, "C 27pF", U.nref("C"), "FT_OSCO", "GND")
    two(g, "R 12k", "R1203", "FT_REF", "GND")
    two(g, "R 10k", "R1204", "FT_RESET_N", "+3V3")
    x, y = g.at()
    tp = part("TP", U.nref("TP"), x, y, value="FT_RESET#")
    pin_to(tp, "1", "FT_RESET_N")
    g.row()
    # the EEPROM
    x, y = g.at(2)
    ee = part("93LC56B", "U1203", x, y)
    pins_to(ee, "93LC56B", {"CS": "EE_CS", "CLK": "EE_CLK", "DI": "EE_DATA", "DO": "EE_DO", "VCC": "+3V3", "GND": "GND"})
    two(g, "R 10k", U.nref("R"), "EE_DATA", "+3V3")
    two(g, "R 2.2k", U.nref("R"), "EE_DO", "EE_DATA")
    two(g, "C 100nF", U.nref("C"), "+3V3", "GND")
    g.row()
    # JTAG and serial to the FPGA: 33 ohm at the driver (the FT2232H's outputs here; TDO's at the FPGA end is the
    # FPGA's own drive)
    for a, b in (("FT_TCK", "JTAG_TCK"), ("FT_TDI", "JTAG_TDI"), ("FT_TMS", "JTAG_TMS"), ("FT_TDO", "JTAG_TDO"),
                 ("FT_TXD", "UART_RX"), ("FT_RXD", "UART_TX"), ("FT_RTS_N", "FTDI_RTS_N"), ("FT_DTR_N", "FTDI_DTR_N"),
                 ("FT_DONE", "DONE"), ("FT_INITN", "INITN")):
        two(g, "R 33", U.nref("R"), a, b)
    two(g, "R 1k", U.nref("R"), "FT_PROGRAMN", "PROGRAMN")
    g.row()
    # the Tag-Connect for an external JTAG programmer (copper only), and the hierarchical labels
    x, y = g.at(2)
    tc = part("TAGCONNECT", "J1202", x, y, value="TC2030 JTAG")
    for n, net in (("1", "+3V3"), ("2", "JTAG_TMS"), ("3", "JTAG_TDO"), ("4", "JTAG_TCK"), ("5", "GND"), ("6", "JTAG_TDI")):
        pin_to(tc, n, net)
    g.row()
    for net, shape in (("JTAG_TCK", "output"), ("JTAG_TDI", "output"), ("JTAG_TMS", "output"), ("JTAG_TDO", "input"),
                       ("UART_RX", "output"), ("UART_TX", "input"), ("FTDI_RTS_N", "output"), ("FTDI_DTR_N", "output"),
                       ("PROGRAMN", "bidirectional"), ("DONE", "bidirectional"), ("INITN", "bidirectional")):
        x, y = g.at()
        U.W((x - 10.16, y), (x + 5.08, y))
        U.label(x - 10.16, y, net)
        U.S.hlabel(x + 5.08, y, net, shape=shape, rot=0)
    g.row()
    note(330.2, max(g.bottom(), 270) + 2, "FT2232H (FTDI, LQFP-64): VREGIN on +3V3; its 1.8 V regulator (VREGOUT) feeds VCORE x3 "
         "only, with 4.7 uF and 100 nF a pin; VCCIO x4 on +3V3; VPHY and VPLL on +3V3 through a 600 ohm bead, 4.7 uF and "
         "100 nF each (DS_FT2232H: \"+3.3V input ... It is recommended that this supply is filtered using an LC filter\").  "
         "12 k 1 % on REF; RESET# 10 k up, on a test pad (ground it to free JTAG for an external programmer on the "
         "Tag-Connect).  EEPROM: optional (a blank 93LC56 enumerates; ftdi_eeprom names the board).  33 ohm at each "
         "driven line.", cols=90)
    # ---- (the long-nets helper, 2026-11-27: the coordinator's item 4, C2) the CC lines' ADC at the connector ----
    # MON_CC1/MON_CC2 crossed the board (175/194 mm, the cold slot) to the pMCU's PA0/PA1.  An ADS7128 (U1407's part)
    # here reads them instead, on the sensors bus the pMCU already runs to this end (SNS_SCL/SNS_SDA); R1205/R1206 stand
    # by the connector with it.  ADDR open (R1 and R2 both DNP in its Table 2): 0x10, free on the bus (U1407 is 0x17).
    # Drawn last so no reference above renumbers.
    g2 = Grid(30.48, 190.5, 4)
    x, y = g2.at(2)
    adc = part("ADS7128", U.nref("U"), x, y, value="ADS7128")
    U.pins_to_bars(adc, "ADS7128", {"AIN0": "MON_CC1", "AIN1": "MON_CC2", "AIN2": "NC", "AIN3": "NC", "AIN4": "NC",
                                     "AIN5": "NC", "AIN6": "NC", "AIN7": "NC", "AVDD": "+3V3", "DVDD": "+3V3",
                                     "DECAP": "CC_ADC_DECAP", "ADDR": "NC", "GND": "GND", "PAD": "GND",
                                     "SCL": "SNS_SCL", "SDA": "SNS_SDA", "ALERT": "NC"}, rail_len=20.32)
    two(g2, "C 1uF", U.nref("C"), "+3V3", "GND")
    two(g2, "C 1uF", U.nref("C"), "CC_ADC_DECAP", "GND")
    g2.row()
    two(g2, "C 100nF", U.nref("C"), "+3V3", "GND")
    for net, shape in (("SNS_SCL", "input"), ("SNS_SDA", "bidirectional")):
        x, y = g2.at()
        U.W((x - 10.16, y), (x + 5.08, y))
        U.label(x - 10.16, y, net)
        U.S.hlabel(x + 5.08, y, net, shape=shape, rot=0)
    g2.row()
    note(30.48, g2.bottom() + 2, "The CC lines' ADC (2026-11-27): an ADS7128 at 0x10 on the pMCU's sensors bus (SNS), AVDD = "
         "+3V3 its reference.  AIN0 MON_CC1, AIN1 MON_CC2, each CC through 10 k (R1205, R1206, beside J1201); AIN2-AIN7 "
         "unused.  The pMCU reads them as it read PA0/PA1 before (docs/INTERFACES.md 3, 4).", cols=70)
    # ---- (2026-11-27, the coordinator's item 4 addendum) ESD on CC1/CC2 at the connector, drawn last as above ----
    g3 = Grid(30.48, g2.bottom() + 30.48, 4)
    x, y = g3.at(2)
    tvs = part("TPD2E2U06", U.nref("U"), x, y, value="TPD2E2U06")
    for n, net in (("3", "USB_CC1"), ("5", "USB_CC2"), ("4", "GND"), ("1", "NC"), ("2", "NC")):
        pin_to(tvs, n, net)
    g3.row()
    note(30.48, g3.bottom() + 2, "CC1/CC2 ESD (2026-11-27): a TPD2E2U06 at the USB-C, 5.5 V working (CC can sit at up to "
         "5.5 V), 1.5 pF; channels on pins 3 and 5, ground on 4.  The CC lines' 5.1 k Rd and 10 k to U1204 stand beside "
         "it.", cols=70)
