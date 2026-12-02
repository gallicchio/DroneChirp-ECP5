"""Storage and links (docs/TELEMETRY.md items 11-13, PLAN.md section 10; references 15xx): there is no companion
computer on the drone, so the board records the GNSS baseband itself and talks to the flight controller.

    item 11  both recording media (docs/research/STORAGE_AND_F9P_LINK.md, Prompt 43), one LiteSDCard core muxed in the
             gateware: a microSD in a hinged-lid socket (Hirose DM3CS-SF; native 4-bit SD at 50 MHz, its own power
             switch, card detect, ESD) and a soldered 128 GB eMMC (8 data bits routed, 4 used at first; HS52 at 3.3 V)
    item 12  each ZED-F9P's Qwiic I2C port (its UART1 is the Cube's, its UART2 the RTK cross-link): a JST-GH 6 and a
             TCA4307 hot-swap buffer per F9P, two I2C buses to the FPGA, and both TIMEPULSEs
    item 13  the Cube Orange's TELEM port: a Pixhawk-standard 6-pin JST-GH (1 5V, 2 TX, 3 RX, 4 CTS, 5 RTS, 6 GND, named
             from the autopilot's side; a 1:1 cable), 3.3 V UART with flow control, buffered both ways

ECP5-2ADC-2DAC rev A's microSD never answered (its bringup/BRINGUP_LOG 7.x, CONFIGS 3: CMD and DAT0 never left their
pull-ups, in SD and in SPI mode; the FPGA's side read back right).  The cause was not found; what it could have been is
gone here: the socket was on the back with its slot facing inward and the card could sit in it the wrong way up
(this one is on the top at the edge, slot outward); there was no card detect, so "no card" and "no answer" looked
the same (SD_CD_N here); the shell floated (here on ground); CLK had no probe point (here every line has its series
resistor, and SD_VDD a test pad); the card's supply was the bank's +3V3 with no way to reset a card (here its own
switch, SD_PWR_EN).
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


def build(S):
    U.begin(S, ref_base=1500)
    title(20, 18, "Storage and links: the microSD (the GNSS baseband), the ZED-F9P's UART, the Cube Orange's TELEM port",
          size=3.0)
    x0 = 30.48
    # ------------------------------------------------------------------------------------------------- the microSD
    g = block(x0, 50.8, "microSD (item 11): native 4-bit SD at 50 MHz, its own switched supply, card detect, ESD")
    chip(g, "TPS22918", "U1501", {"VIN": "+3V3", "GND": "GND", "ON": "SD_PWR_EN", "CT": "NC", "QOD": "SD_VDD",
                                  "VOUT": "SD_VDD"})
    two(g, "C 1uF", U.nref("C"), "+3V3", "GND")
    two(g, "R 100k", U.nref("R"), "SD_PWR_EN", "GND")              # off until the gateware turns it on
    two(g, "C 10uF", U.nref("C"), "SD_VDD", "GND")
    two(g, "C 100nF", U.nref("C"), "SD_VDD", "GND")
    g.row()
    chip(g, "MICROSD", "J1501", {"DAT2": "SD_D2_J", "DAT3/CD": "SD_D3_J", "CMD": "SD_CMD_J", "VDD": "SD_VDD",
                                 "CLK": "SD_CLK_J", "VSS": "GND", "DAT0": "SD_D0_J", "DAT1": "SD_D1_J",
                                 "DET": "SD_CD_N", "SHIELD": "GND"}, value="microSD")
    two(g, "R 10k", U.nref("R"), "SD_CD_N", "+3V3")                # low with a card in (the switch closes)
    for k, (fpga, jack, r) in enumerate((("SD_CLK", "SD_CLK_J", "R 33"), ("SD_CMD", "SD_CMD_J", "R 22"),
                                         ("SD_D0", "SD_D0_J", "R 22"), ("SD_D1", "SD_D1_J", "R 22"),
                                         ("SD_D2", "SD_D2_J", "R 22"), ("SD_D3", "SD_D3_J", "R 22"))):
        two(g, r, U.nref("R"), fpga, jack)                    # at the FPGA's end (source termination)
    g.row()
    for jack in ("SD_CMD_J", "SD_D0_J", "SD_D1_J", "SD_D2_J", "SD_D3_J"):
        two(g, "R 47k", U.nref("R"), jack, "SD_VDD")          # the SD spec's pull-ups (10-100 k), to the card's own supply
    for jack in ("SD_CLK_J", "SD_CMD_J", "SD_D0_J", "SD_D1_J", "SD_D2_J", "SD_D3_J"):
        two(g, "ESD", U.nref("D"), jack, "GND")
    x, y = g.at()
    tp = part("TP", U.nref("TP"), x, y, value="SD_VDD")
    pin_to(tp, "1", "SD_VDD")
    g.row()
    for net, shape in (("SD_CLK", "input"), ("SD_CMD", "bidirectional"), ("SD_D0", "bidirectional"),
                       ("SD_D1", "bidirectional"), ("SD_D2", "bidirectional"), ("SD_D3", "bidirectional"),
                       ("SD_CD_N", "output"), ("SD_PWR_EN", "input")):
        hl(g, net, shape)
    g.row()
    note(x0, g.bottom() + 2, "Hirose DM3CS-SF (datasheets/DM3CS-SF_C202111.pdf page 7): a hinged metal lid slides to "
         "LOCK over the card, so vibration cannot walk it out; its card-detect switch closes to the shell's ground with "
         "a card in.  On the top side, the lid free to open.  SD high-speed (50 MHz, 3.3 V): 33 ohm on CLK and 22 "
         "ohm on CMD and DAT0-3 at the FPGA (source termination; the lines short and matched within a few mm in the "
         "layout), 47 k pull-ups on CMD and DAT0-3 to SD_VDD (the card's own supply: no back-feed while it is off; the "
         "spec's 10-100 k), ESD 0.05 pF at the socket on every line.  SD_VDD: a TPS22918 from +3V3, on by SD_PWR_EN "
         "(100 k down: off until the gateware asks), quick discharge on, so the gateware can power-cycle a card.  SD_CD_N "
         "(10 k up) is low with a card in.  The shell to ground (rev A's floated).", cols=80)
    y_telem = g.bottom() + 40
    # ---------------------------------------------------------------------------------------------- the eMMC
    x0 = 420.0                                                     # the second column
    g = block(x0, 50.8, "eMMC (item 11): 128 GB soldered, 8 data bits routed, HS52 at 3.3 V (VCC = VCCQ = +3V3)")
    by = {"CLK": "EMMC_CLK_J", "CMD": "EMMC_CMD_J", "RSTN": "EMMC_RST_N_J", "DS": "EMMC_DS", "VDDI": "EMMC_VDDI",
          "VCC": "+3V3", "VCCQ": "+3V3", "VSS": "GND"}
    by.update({"DAT%d" % k: "EMMC_D%d_J" % k for k in range(8)})
    chip(g, "EMMC128", "U1505", by, value="eMMC 128GB")
    two(g, "C 1uF", U.nref("C"), "EMMC_VDDI", "GND")                 # VDDi: 1 uF (Table 11)
    two(g, "C 4.7uF", U.nref("C"), "+3V3", "GND")                    # VCC's 2.2-4.7 uF and 0.1 uF (C1, C2)
    two(g, "C 100nF BGA", U.nref("C"), "+3V3", "GND")                # (the trimmed 0402: on its supply/ground via pair)
    two(g, "C 4.7uF", U.nref("C"), "+3V3", "GND")                    # VCCQ's (C3, C4): decoupled apart from VCC (its note 3)
    two(g, "C 100nF BGA", U.nref("C"), "+3V3", "GND")
    two(g, "R 47k", U.nref("R"), "EMMC_DS", "GND")                   # DS: HS400 only; pulled down (Table 11: 10-100 k)
    g.row()
    for k, (fpga, jack, r) in enumerate([("EMMC_CLK", "EMMC_CLK_J", "R 33"), ("EMMC_CMD", "EMMC_CMD_J", "R 22")] +
                                        [("EMMC_D%d" % k, "EMMC_D%d_J" % k, "R 22") for k in range(8)] +
                                        [("EMMC_RST_N", "EMMC_RST_N_J", "R 22")]):
        two(g, r, U.nref("R"), fpga, jack)                      # at the FPGA (Table 11: 0-33 ohm series)
    g.row()
    two(g, "R 10k", U.nref("R"), "EMMC_CMD_J", "+3V3")          # CMD 4.7-100 k
    for k in range(8):
        two(g, "R 47k", U.nref("R"), "EMMC_D%d_J" % k, "+3V3")  # DAT0-7 10-100 k
    two(g, "R 47k", U.nref("R"), "EMMC_RST_N_J", "+3V3")        # not in reset while the FPGA is unconfigured
    g.row()
    for net, shape in ([("EMMC_CLK", "input"), ("EMMC_CMD", "bidirectional"), ("EMMC_RST_N", "input")] +
                       [("EMMC_D%d" % k, "bidirectional") for k in range(8)]):
        hl(g, net, shape)
    g.row()
    note(x0, g.bottom() + 2, "Foresee FEMDRW128G-88A19 (128 GB, -40 to 85 C; JLCPCB C719928, from rp16) on the JEDEC 153-ball map "
         "(datasheets/txt/femdrw128g.txt Table 2; the Kingston EMMC128-IY29-5B111 and Samsung KLMDG4UCTB-B041 share it).  "
         "VCC and VCCQ both +3V3 (VCCQ's 2.7-3.6 V range: 52 MHz SDR/DDR), each with its own 4.7 uF and 100 nF; VDDi "
         "1 uF; CMD 10 k and DAT0-7 47 k up (Table 11: 4.7-100 k and 10-100 k); RST_N 47 k up (the FPGA drives it); DS "
         "pulled down (HS400 only).  33 ohm on CLK and 22 ohm on CMD, DAT and RST_N at the FPGA.  The used balls sit at "
         "0.5 mm pitch: via-in-pad, filled and capped (the order notes).  One LiteSDCard core drives this or the microSD "
         "through the gateware's pin mux; 4-bit at first (26 MB/s at HS52), 8-bit (52 MB/s) with a PHY change.", cols=80)
    # ------------------------------------------------------------------------------- the ZED-F9Ps' Qwiic I2C ports
    g = block(x0, g.bottom() + 40, "The ZED-F9Ps' Qwiic I2C ports (item 12): a JST-GH 6 and a TCA4307 for each, both TIMEPULSEs")
    for k, (ab, jref, uref) in enumerate((("A", "J901", "U1506"), ("B", "J902", "U1507"))):
        n = lambda s_: "F9P%s_%s" % (ab, s_)
        if ab == "B":                                              # F9P A's connector is the GNSS sheet's J901
            chip(g, "GH6", jref, {"Pin_1": n("3V3"), "Pin_2": n("SDA_J"), "Pin_3": n("SCL_J"), "Pin_4": "GND",
                                  "Pin_5": n("PPS_J"), "Pin_6": "GND", "MountPin": "GND"}, value="ZED-F9P B")
        chip(g, "TCA4307", uref, {"EN": n("EN"), "SCLOUT": n("SCL_J"), "SCLIN": n("SCL"), "GND": "GND",
                                  "READY": n("READY"), "SDAIN": n("SDA"), "SDAOUT": n("SDA_J"), "VCC": "+3V3"})
        two(g, "C 100nF", U.nref("C"), "+3V3", "GND")
        two(g, "R 10k", U.nref("R"), n("3V3"), n("EN"))            # on only while that F9P is powered
        two(g, "R 100k", U.nref("R"), n("EN"), "GND")
        two(g, "R 10k", U.nref("R"), n("READY"), "+3V3")           # READY: open drain, 10 k up (its pin table)
        two(g, "R 2.2k", U.nref("R"), n("SDA"), "+3V3")            # the FPGA side's pull-ups
        two(g, "R 2.2k", U.nref("R"), n("SCL"), "+3V3")
        two(g, "R 4.7k", U.nref("R"), n("SDA_J"), n("3V3"), dnp=True)   # the cable side: the SparkFun board's own
        two(g, "R 4.7k", U.nref("R"), n("SCL_J"), n("3V3"), dnp=True)
        two(g, "ESD", U.nref("D"), n("SDA_J"), "GND")
        two(g, "ESD", U.nref("D"), n("SCL_J"), "GND")
        g.row()
    # F9P B's TIMEPULSE, buffered as F9P A's (the GNSS sheet's D901, R904, R905, U902, R906)
    two(g, "ESD", U.nref("D"), "F9PB_PPS_J", "GND")
    two(g, "R 100", U.nref("R"), "F9PB_PPS_J", "F9PB_PPS_BUF")
    two(g, "R 100k", U.nref("R"), "F9PB_PPS_BUF", "GND")
    x, y = g.at()
    pb = part("LVC1G17", "U1508", x, y)
    for pn, net in (("1", "NC"), ("2", "F9PB_PPS_BUF"), ("3", "GND"), ("4", "F9PB_PPS_OUT"), ("5", "+3V3")):
        pin_to(pb, pn, net)
    two(g, "C 100nF", U.nref("C"), "+3V3", "GND")
    two(g, "R 22", U.nref("R"), "F9PB_PPS_OUT", "PPS_F9P_B")
    g.row()
    for net, shape in (("F9PA_3V3", "bidirectional"), ("F9PA_SDA_J", "bidirectional"), ("F9PA_SCL_J", "bidirectional"),
                       ("F9PA_SDA", "bidirectional"), ("F9PA_SCL", "bidirectional"), ("F9PA_READY", "output"),
                       ("F9PB_SDA", "bidirectional"), ("F9PB_SCL", "bidirectional"), ("F9PB_READY", "output"),
                       ("PPS_F9P_B", "output")):
        hl(g, net, shape)
    g.row()
    note(x0, g.bottom() + 2, "docs/research/STORAGE_AND_F9P_LINK.md 3: each F9P's UART1 belongs to the Cube and UART2 to "
         "the RTK cross-link, so the board reads each one's Qwiic I2C port (its own message rates; 0x42 on each of two "
         "buses).  J901 (F9P A, the GNSS sheet) and J902 (F9P B), JST-GH 6: 1 the Qwiic cable's 3.3 V (sensed only), 2 "
         "SDA, 3 SCL, 4 GND, 5 TIMEPULSE, 6 GND.  A TCA4307 each (datasheets/txt/tca4307.txt): IN the FPGA's side (2.2 k "
         "up), OUT the cable's (its pull-ups DNP: the SparkFun board has them), EN from pin 1 through 10 k over 100 k, so "
         "nothing back-feeds an unpowered F9P and a stuck bus is cleared on its side; READY (10 k up) to the FPGA.  "
         "TIMEPULSEs: A's on PPS_F9P (the GNSS sheet), B's here on PPS_F9P_B, each through 0.05 pF ESD, 100 ohm, 100 k "
         "and a 74LVC1G17 on +3V3.  100 kHz.", cols=80)
    # ------------------------------------------------------------------------------------- the Cube Orange's TELEM
    x0 = 30.48                                                     # the first column, under the microSD
    g = block(x0, y_telem, "The Cube Orange's TELEM port (item 13): Pixhawk-standard JST-GH 6-pin, a 1:1 cable")
    chip(g, "GH6", "J1502", {"Pin_1": "NC", "Pin_2": "TELEM_P2", "Pin_3": "TELEM_P3", "Pin_4": "TELEM_P4",
                             "Pin_5": "TELEM_P5", "Pin_6": "GND", "MountPin": "GND"}, value="TELEM (Cube)")
    # (2026-11-27, the coordinator's item 4, T1) the DNP 10 k / 10 k that could sense the Cube's 5 V on U1407's AIN4 is
    # deleted (its 78 mm crossed the cold slot for an unfitted option); its references (R1553, R1554) stay reserved and
    # its cells empty, so nothing after them renumbers or moves
    for _ in range(2):
        U.nref("R")
        g.at()
    for k, pin in enumerate(("TELEM_P2", "TELEM_P3", "TELEM_P4", "TELEM_P5")):
        two(g, "ESD", U.nref("D"), pin, "GND")
    g.row()
    two(g, "R 100", U.nref("R"), "TELEM_P2", "TELEM_RX_B")          # pin 2: the Cube's TX, into us
    two(g, "R 100k", U.nref("R"), "TELEM_RX_B", "+3V3")
    two(g, "R 100", U.nref("R"), "TELEM_P5", "TELEM_CTS_B")         # pin 5: the Cube's RTS, our CTS
    two(g, "R 100k", U.nref("R"), "TELEM_CTS_B", "GND")             # no cable: clear to send
    chip(g, "LVC2G17", "U1503", {"1A": "TELEM_RX_B", "1Y": "TELEM_RX", "2A": "TELEM_CTS_B", "2Y": "TELEM_CTS",
                                 "VCC": "+3V3", "GND": "GND"})
    two(g, "C 100nF", U.nref("C"), "+3V3", "GND")
    g.row()
    chip(g, "LVC2G17", "U1504", {"1A": "TELEM_TX", "1Y": "TELEM_TX_D", "2A": "TELEM_RTS", "2Y": "TELEM_RTS_D",
                                 "VCC": "+3V3", "GND": "GND"})
    two(g, "C 100nF", U.nref("C"), "+3V3", "GND")
    two(g, "R 100", U.nref("R"), "TELEM_TX_D", "TELEM_P3")          # pin 3: the Cube's RX, from us
    two(g, "R 100", U.nref("R"), "TELEM_RTS_D", "TELEM_P4")         # pin 4: the Cube's CTS, our RTS
    two(g, "R 100k", U.nref("R"), "TELEM_TX", "+3V3")               # idle high while the FPGA is unconfigured
    two(g, "R 100k", U.nref("R"), "TELEM_RTS", "GND")               # ready
    g.row()
    for net, shape in (("TELEM_RX", "output"), ("TELEM_CTS", "output"), ("TELEM_TX", "input"), ("TELEM_RTS", "input")):
        hl(g, net, shape)
    g.row()
    note(x0, g.bottom() + 2, "The Pixhawk connector standard's TELEM port, named from the autopilot (ArduPilot's Pixhawk "
         "overview: 1 5V, 2 TX, 3 RX, 4 CTS, 5 RTS, 6 GND; JST-GH, 1:1 cables, the crossing done in the pin names): so "
         "pin 2 (the Cube's TX) is our RX, pin 3 its RX our TX, pin 4 its CTS our RTS, pin 5 its RTS our CTS.  Pin 1, "
         "the Cube's 5 V, is not used (its DNP sense divider was deleted on 2026-11-27).  Inputs and outputs pass "
         "74LVC2G17s (Ioff), 100 ohm and 0.05 pF ESD at the jack; with no cable the inputs idle high (RX) and low (CTS: "
         "clear to send).  The board speaks MAVLink to the Cube (its TELEM2, 3.3 V).", cols=80)
