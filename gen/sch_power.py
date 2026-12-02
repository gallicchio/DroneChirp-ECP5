"""The power sheet: the drone's 7-26 V in, its protection, the 5 V buck, the ideal-diode mux with USB-C, the 3.3 V
buck, the FPGA's rails in their order, and the monitors that read every rail.  References 13xx.

    drone 7-26 V -> XT30 J1301 -> 8 A fuse (Littelfuse 0437008.WR) -> SMBJ28CA (bidirectional) -> LM74800 with two AO4262E (common drain):
      reverse polarity to -65 V, inrush limit (HGATE's dV/dt), off above 28.3 V, on above 6.0 V -> +VIN
    +VIN -> 10 mohm (INA226, 0x44) -> +VIN_BUCK -> LM76005 at 400 kHz -> 5.05 V -> 20 mohm (INA3221 0x43 ch2)
      -> +5V_BUCK -> TPS2121 IN1 (priority)
    USB-C VBUS -> 50 mohm (INA3221 0x42 ch1) -> VBUS_S -> TPS2121 IN2 (cut off above 6.0 V)
    TPS2121 OUT -> 20 mohm (the pod's U411 ch1) -> +5V: the heaters, the pod's three LDOs, the delay chip's, the 3.3 V buck
    +5V -> LM61460 at 1 MHz -> 10 mohm (U411 ch2; the feedback after it) -> +3V3: every bank's VCCIO, the PHY, the FTDI...
    +3V3 -> TLV62569 -> 10 mohm (0x42 ch2) -> +1V2: the core (VCC)
    +3V3 -> TPS7A9401 (SNS at its output, before the shunt) -> 50 mohm (0x42 ch3) -> +1V2_VCCA; beads to +1V2_HTX and +1V2_HRX
    +3V3 -> TPS7A9401, enabled by VCCA's power good -> 50 mohm (0x43 ch1) -> +2V5; beads to +2V5_AUX and +2V5_AUXA

The order the FPGA asks for (DS FPGA-DS-02012 3.5; TN-02038 4): VCCIO8 (+3V3) before VCC and VCCAUX, here by
construction (the core buck and both LDOs run from +3V3); VCCA before VCCAUXA (DS 3.5: "it is required to power up
VCCA, before VCCAUXA"): the 2.5 V regulator's EN_UV is VCCA's regulator's open-drain power good.
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import sch_util as U
from sch_util import part, note, title, pin_to, pins_to, flag, W
from sch_gnss import Grid, two


def pflag(g, net):
    """A PWR_FLAG on a rail driven through a passive (a shunt, a bead, an inductor): ERC's 'driven' mark."""
    x, y = g.at()
    U.pwr_flag(x, y - 5.08)
    W((x, y - 5.08), (x, y))
    if net.startswith("+"):
        flag(net, x, y)
    else:
        W((x, y), (x + 5.08, y))
        U.label(x + 5.08, y, net)


def hl(g, net, shape):
    x, y = g.at()
    W((x - 10.16, y), (x + 5.08, y))
    U.label(x - 10.16, y, net)
    U.S.hlabel(x + 5.08, y, net, shape=shape, rot=0)


def block(x0, y0, text):
    title(x0 - 10, y0 - 12, text, size=1.6)
    return Grid(x0, y0, 8)


def build(S):
    U.begin(S, ref_base=1300)
    title(20, 18, "Power: the drone's 7-26 V, its protection, 5 V, USB-C, 3.3 V, the FPGA's rails in order, every rail measured", size=3.0)
    x0 = 30.48
    # ---------------------------------------------------------------------------------------------------- input
    g = block(x0, 50.8, "Drone input: 7-26 V (2S-6S), 8 A fuse, bidirectional TVS, reverse polarity, inrush and overvoltage (LM74800)")
    x, y = g.at()
    j = part("XT30PW", "J1301", x, y, value="DRONE 7-26V")
    U.pins_to_bars(j, "XT30PW", {"Pin_1": "GND", "Pin_2": "VIN_RAW"}, rail_len=20.32)     # pad 2 is + (the footprint's +)
    two(g, "FUSE8A", "F1301", "VIN_RAW", "VIN_F")
    two(g, "SMBJ28CA", "D1301", "VIN_F", "GND")
    two(g, "C 100nF 50V", "C1301", "VIN_F", "GND")
    x, y = g.at(2)
    u = part("LM7480", "U1301", x, y)
    U.pins_to_bars(u, "LM7480", {"DGATE": "Q1_G", "A": "VIN_F", "VSNS": "VIN_F", "SW": "OV_TOP", "OV": "VIN_OV",
                          "EN/UVLO": "VIN_EN", "GND": "GND", "HGATE": "Q2_G", "OUT": "+VIN", "VS": "VIN_CD",
                          "CAP": "LM_CAP", "C": "VIN_CD", "RTN": "NC"}, rail_len=20.32)
    x, y = g.at(2)
    q1 = part("AO4262E", "Q1301", x, y)
    U.pins_to_bars(q1, "AO4262E", {"G": "Q1_G", "S": "VIN_F", "D": "VIN_CD"}, rail_len=20.32)
    x, y = g.at(2)
    q2 = part("AO4262E", "Q1302", x, y)
    U.pins_to_bars(q2, "AO4262E", {"G": "Q2_G", "S": "+VIN", "D": "VIN_CD"}, rail_len=20.32)
    g.row()
    two(g, "C 100nF 50V", "C1302", "VIN_CD", "GND")             # VS: 100 nF to GND (Table 6-1)
    two(g, "C 100nF 50V", "C1303", "LM_CAP", "VIN_CD")          # CAP: 100 nF to VS
    two(g, "R 220k", "R1301", "OV_TOP", "VIN_OV")               # OV: 1.231 V x 23 = 28.3 V rising
    two(g, "R 10k", "R1302", "VIN_OV", "GND")
    two(g, "R 39k", "R1303", "VIN_F", "VIN_EN")                 # EN/UVLO: 1.231 V x 4.9 = 6.03 V rising
    two(g, "R 10k", "R1304", "VIN_EN", "GND")
    two(g, "R 100", "R1305", "Q2_G", "VIN_DVDT")                # CdVdT with its series resistor (Figure 9-3)
    two(g, "C 10nF", "C1304", "VIN_DVDT", "GND")
    g.row()
    x, y = g.at()
    cb = part("CBULK47", "C1305", x, y)
    pin_to(cb, "1", "+VIN")
    pin_to(cb, "2", "GND")
    two(g, "C 4.7uF 50V", "C1306", "+VIN", "GND")
    two(g, "C 4.7uF 50V", "C1307", "+VIN", "GND")
    pflag(g, "VIN_CD")
    pflag(g, "+VIN")
    x, y = g.at()                                    # ground's flag (it was at the SYZYGY connector on the pod)
    U.pwr_flag(x, y - 5.08)
    W((x, y - 5.08), (x, y))
    U.gnd(x, y)
    g.row()
    note(x0, g.bottom() + 2, "J1301 is an XT30 (Jason, 2026-11-25), right-angle PCB male: pad 2 + and pad 1 -, as KiCad's AMASS footprint marks them; the silkscreen says so beside it.  The 8 A fuse (Littelfuse 437) is the last resort.  SMBJ28CA, "
         "bidirectional, ahead of the reverse-polarity FET (the LM7480 data sheet: a unidirectional TVS there would carry a "
         "reversed battery): 28 V standoff (6S full is 25.2 V), 45.4 V clamp.  LM74800 (TI; datasheets/lm7480.pdf): Q1301 "
         "the ideal diode (reverse polarity to -65 V, reverse current blocked), Q1302 the load switch, drains together on "
         "VS.  HGATE rises at 55 uA / 10 nF: about 0.4 A into +VIN's 70 uF for 5 ms at 26 V.  OV: 220 k / 10 k, off above "
         "28.3 V (27.5-29.1 V).  EN/UVLO: 39 k / 10 k, on above 6.0 V.  Its exposed pad (RTN) floats, as its data sheet "
         "says.  The electrolytic sits after Q1301: never reversed.", cols=80)
    # ------------------------------------------------------------------------------------------- VIN monitor, 5 V buck
    g = block(x0, g.bottom() + 40, "The drone's current (INA226, 0x44) and the 5 V buck (LM76005, 60 V, 400 kHz, 5.05 V)")
    x, y = g.at()
    U.bead(x, y, "R 0.01 SNS", "R1306", "+VIN", "+VIN_BUCK")
    x, y = g.at(2)
    m = part("INA226", "U1302", x, y)
    U.pins_to_bars(m, "INA226", {"IN+": "+VIN", "IN-": "+VIN_BUCK", "VBUS": "+VIN_BUCK", "VS": "+3V3", "GND": "GND",
                          "A1": "+3V3", "A0": "GND", "SDA": "SNS_SDA", "SCL": "SNS_SCL", "ALERT": "NC"}, rail_len=20.32)
    two(g, "C 100nF", "C1308", "+3V3", "GND")
    x, y = g.at(2)
    b5 = part("LM76005", "U1303", x, y)
    U.pins_to_bars(b5, "LM76005", {"PVIN": "+VIN_BUCK", "EN": "+VIN_BUCK", "SYNC/MODE": "B5_SYNC", "RT": "B5_RT",
                                   "SS/TRK": "B5_SS", "BIAS": "ISNS_5V_BUCK", "VCC": "B5_VCC", "AGND": "GND", "PGND": "GND",
                                   "DAP": "GND", "FB": "B5_FB", "PGOOD": "BUCK5_PG", "SW": "B5_SW", "BOOT": "B5_BOOT",
                                   "#7": "NC", "#23": "NC", "NC": "GND"}, rail_len=20.32)   # 7, 23 float; 19, 27-30 to ground
    g.row()
    for k in range(2):
        two(g, "C 4.7uF 50V", "C%d" % (1309 + k), "+VIN_BUCK", "GND")
        two(g, "C 100nF 50V", "C%d" % (1311 + k), "+VIN_BUCK", "GND")
    two(g, "R 100k", "R1307", "B5_RT", "GND")                  # 38400 / 100 k + 14.33 = 398 kHz (its equation 13)
    two(g, "C 22nF", "C1313", "B5_SS", "GND")                  # 2 uA x 11 ms / 1 V: 22 nF (equation 24; > 6.3 ms)
    two(g, "C 2.2uF 25V", "C1314", "B5_VCC", "GND")
    two(g, "R 100k", "R1308", "B5_VCC", "B5_SYNC")             # SYNC/MODE high: forced PWM, a fixed 398 kHz at any load
    two(g, "C 470nF", "C1315", "B5_BOOT", "B5_SW")
    two(g, "L6U8", "L1301", "B5_SW", "ISNS_5V_BUCK")
    g.row()
    two(g, "R 100k", "R1309", "ISNS_5V_BUCK", "B5_FB")
    two(g, "R 24.9k", "R1310", "B5_FB", "GND")                 # 1.006 V x (1 + 100 / 24.9) = 5.05 V
    two(g, "C 47pF", "C1316", "ISNS_5V_BUCK", "B5_FB")
    two(g, "C 1uF", "C1317", "ISNS_5V_BUCK", "GND")            # BIAS's 1 uF (8.2.2.10)
    x, y = g.at()
    cp = part("CPOLY220", "C1318", x, y)
    pin_to(cp, "1", "ISNS_5V_BUCK")
    pin_to(cp, "2", "GND")
    two(g, "C 47uF 1210", "C1319", "ISNS_5V_BUCK", "GND")
    two(g, "C 47uF 1210", "C1320", "ISNS_5V_BUCK", "GND")
    two(g, "R 56k", "R1337", "ISNS_5V_BUCK", "BUCK5_PG")          # PGOOD's pull-up from its own output: low when the
    two(g, "R 100k", "R1338", "BUCK5_PG", "GND")                  # buck is off (USB power) as well as when it is out
    two(g, "R 0.02 SNS", "R1311", "ISNS_5V_BUCK", "+5V_BUCK")
    pflag(g, "+VIN_BUCK")
    pflag(g, "ISNS_5V_BUCK")
    pflag(g, "+5V_BUCK")
    hl(g, "BUCK5_PG", "output")
    g.row()
    note(x0, g.bottom() + 2, "LM76005 (TI; datasheets/lm76005.pdf; the coordinator's choice, 2026-11-25: 60 V operating, 65 V "
         "absolute, so a transient on the drone's bus does not rely on the LM74800's cut-off).  Table 8-1's row for 5 V at "
         "400 kHz: 6.8 uH, 180 uF out, 100 k / 24.9 k (VFB 1.006 V: 5.05 V).  RT 100 k: 398 kHz.  L: Vishay IHLP-4040 "
         "6.8 uH, 13.5 A saturation: the peak is 3.3 A (2.55 A, the budget's maximum without the heaters, which have their "
         "own buck, plus half of 1.5 A of ripple at 26 V), 4.1 x, and above the LM76005's 7.8 A high-side limit as 8.2.2.5 "
         "asks.  Out: 220 uF polymer (21 mohm) and 2 x 47 uF "
         "X7R, about 280 uF in use (equation 20 asks 115 uF for a 2.6 A step within 0.15 V; under the 800 uF limit); CFF 47 pF "
         "(its example).  In: 2 x 4.7 uF 50 V and 2 x 100 nF (the TVS clamps at 45 V, the LM74800 cuts off above 29 V).  "
         "Soft start 22 nF: 11 ms.  CBOOT 470 nF, VCC 2.2 uF, BIAS from the output with 1 uF.  SYNC/MODE high from VCC "
         "through 100 k: forced PWM, a fixed frequency for the RF side.  EN tied to PVIN (the LM74800 holds the UVLO).  "
         "PGOOD (open drain) pulled up from the buck's own output, 56 k over 100 k: 3.2 V when good, 0 V when out or off "
         "(an unpowered LM76005 cannot pull it down): BUCK5_PG to an FPGA ball.  Pins 7 and 23 float; 19 and 27-30 go to "
         "ground copper.  The INA226 reads the drone's voltage and current (10 mohm: 0.25 mA a step).", cols=80)
    # ------------------------------------------------------------------------------------------- the heaters' buck
    g = block(x0, g.bottom() + 40, "+5V_HEAT_BUCK: the heaters' own LM76005 from the drone, started by the main buck's power good")
    x, y = g.at(2)
    hb = part("LM76005", "U1313", x, y)
    U.pins_to_bars(hb, "LM76005", {"PVIN": "+VIN_BUCK", "EN": "BUCK5_PG", "SYNC/MODE": "H5_SYNC", "RT": "H5_RT",
                                   "SS/TRK": "H5_SS", "BIAS": "+5V_HEAT_BUCK", "VCC": "H5_VCC", "AGND": "GND", "PGND": "GND",
                                   "DAP": "GND", "FB": "H5_FB", "PGOOD": "NC", "SW": "H5_SW", "BOOT": "H5_BOOT",
                                   "#7": "NC", "#23": "NC", "NC": "GND"}, rail_len=20.32)
    g.row()
    for k in range(2):
        two(g, "C 4.7uF 50V", "C%d" % (1351 + k), "+VIN_BUCK", "GND")
        two(g, "C 100nF 50V", "C%d" % (1353 + k), "+VIN_BUCK", "GND")
    two(g, "R 100k", "R1345", "H5_RT", "GND")
    two(g, "C 22nF", "C1355", "H5_SS", "GND")
    two(g, "C 2.2uF 25V", "C1356", "H5_VCC", "GND")
    two(g, "R 100k", "R1346", "H5_VCC", "H5_SYNC")
    two(g, "C 470nF", "C1357", "H5_BOOT", "H5_SW")
    two(g, "L6U8", "L1304", "H5_SW", "+5V_HEAT_BUCK")
    g.row()
    two(g, "R 100k", "R1347", "+5V_HEAT_BUCK", "H5_FB")
    two(g, "R 24.9k", "R1348", "H5_FB", "GND")
    two(g, "C 47pF", "C1358", "+5V_HEAT_BUCK", "H5_FB")
    two(g, "C 1uF", "C1359", "+5V_HEAT_BUCK", "GND")
    x, y = g.at()
    cp = part("CPOLY220", "C1360", x, y)
    pin_to(cp, "1", "+5V_HEAT_BUCK")
    pin_to(cp, "2", "GND")
    two(g, "C 47uF 1210", "C1361", "+5V_HEAT_BUCK", "GND")
    two(g, "C 47uF 1210", "C1362", "+5V_HEAT_BUCK", "GND")
    pflag(g, "+5V_HEAT_BUCK")
    g.row()
    note(x0, g.bottom() + 2, "The heaters' 5 V (coordinator, 2026-11-25: the heaters' 7.2 W stays, so they get their own "
         "buck): a second LM76005, the main one's circuit part for part (398 kHz, IHLP-4040 6.8 uH, 220 uF polymer + 2 x "
         "47 uF, 22 nF soft start, forced PWM), from +VIN_BUCK (after the INA226's shunt: the drone's whole current is "
         "still read there).  2.0 A of its 5 A (2.5 x).  EN from the main buck's power good (BUCK5_PG, 3.2 V when good; "
         "its threshold 1.2 V): it starts once the board's 5 V is in regulation, and stops with it.  Its own PGOOD is "
         "not used: the INA226 at 0x46 reads +5V_HEAT.  Placed apart from U1303 (each on its own copper).", cols=80)
    # ---------------------------------------------------------------------------------------------------- the mux
    x0 = 420.0                                                    # the second column: the two muxes
    g = block(x0, 50.8, "The ideal-diode mux (TPS2121): the drone's 5 V first, USB-C's VBUS when it is absent")
    hl(g, "VBUS", "input")
    two(g, "R 0.05 SNS", "R1312", "VBUS", "VBUS_S")
    x, y = g.at(2)
    mx = part("TPS2121", "U1304", x, y)
    U.pins_to_bars(mx, "TPS2121", {"IN1": "+5V_BUCK", "IN2": "VBUS_S", "OUT": "ISNS_5V", "PR1": "MUX_PR1", "CP2": "GND",
                            "OV1": "GND", "OV2": "MUX_OV2", "ST": "PWR_ST", "ILIM": "MUX_ILM", "SS": "MUX_SS", "GND": "GND"}, rail_len=20.32)
    two(g, "R 33k", "R1313", "+5V_BUCK", "MUX_PR1")             # PR1: IN1 has priority above 1.06 V x 4.3 = 4.56 V
    two(g, "R 10k", "R1314", "MUX_PR1", "GND")
    two(g, "R 47k", "R1315", "VBUS_S", "MUX_OV2")               # OV2: VBUS cut off above 1.06 V x 5.7 = 6.04 V
    two(g, "R 10k", "R1316", "MUX_OV2", "GND")
    two(g, "R 18.7k", "R1317", "MUX_ILM", "GND")                # 4.6-5.8 A: clear of the 3.7 A worst load
    two(g, "R 10k", "R1336", "PWR_ST", "+3V3")                  # ST: open drain, 6-20 k pull-up (ROC); to an FPGA ball
    g.row()
    two(g, "C 10nF", "C1321", "MUX_SS", "GND")
    two(g, "C 4.7uF", "C1322", "VBUS_S", "GND")
    two(g, "C 10uF", "C1323", "+5V_BUCK", "GND")
    two(g, "C 22uF", "C1324", "ISNS_5V", "GND")
    two(g, "R 0.02 SNS", "R1318", "ISNS_5V", "+5V")
    two(g, "C 22uF", "C1325", "+5V", "GND")
    two(g, "C 22uF", "C1326", "+5V", "GND")
    pflag(g, "VBUS_S")
    pflag(g, "+5V")
    g.row()
    note(x0, g.bottom() + 2, "TPS2121 (TI; datasheets/tps2121.pdf): IN1, the drone buck, has priority whenever it is above "
         "4.56 V (PR1: 33 k / 10 k against 1.06 V); otherwise IN2, USB-C.  IN2 is cut off above 6.04 V (OV2: 47 k / 10 k), "
         "so a source that offers more than 5 V does no harm.  Current limit 18.7 k: 4.6-5.8 A, above the board's 3.7 A worst case (its continuous rating is 4.5 A).  ST (open drain, 10 k "
         "up) tells the FPGA which source is on (PWR_ST).  VBUS carries 5.7 uF (C1322 and, at the heaters' mux, C1365; USB "
         "allows 10 uF).  On USB alone the board takes up to 2.6 A without the heaters (docs/POWER_BUDGET.md): a 3 A USB-C "
         "charger, not a computer's port.  The heaters are not on +5V: they have their own mux below.", cols=80)
    # ------------------------------------------------------------------------------------------- the heaters' mux
    g = block(x0, g.bottom() + 40, "+5V_HEAT: the heaters' own mux (a second TPS2121): their buck first, USB-C second, measured (INA226 0x46)")
    x, y = g.at(2)
    hx = part("TPS2121", "U1311", x, y)
    U.pins_to_bars(hx, "TPS2121", {"IN1": "+5V_HEAT_BUCK", "IN2": "VBUS_S", "OUT": "ISNS_HEAT", "PR1": "HMUX_PR1", "CP2": "GND",
                                   "OV1": "HEAT_OFF", "OV2": "HMUX_OV2", "ST": "NC", "ILIM": "HMUX_ILM", "SS": "HMUX_SS",
                                   "GND": "GND"}, rail_len=20.32)
    two(g, "R 33k", "R1339", "+5V_HEAT_BUCK", "HMUX_PR1")       # as U1304: IN1 above 4.56 V has priority
    two(g, "R 10k", "R1340", "HMUX_PR1", "GND")
    two(g, "R 47k", "R1341", "VBUS_S", "HMUX_OV2")              # IN2 cut off above 6.04 V
    two(g, "R 10k", "R1342", "HMUX_OV2", "GND")
    two(g, "R 31.6k", "R1343", "HMUX_ILM", "GND")               # 3.0-4.0 A: 1.5-2 x the heaters' 2.0 A
    two(g, "C 10nF", "C1347", "HMUX_SS", "GND")
    # (netlist rp15; the rules audit's finding 3) U1311's own input capacitor on IN2: the only one on VBUS_S was C1322
    # at U1304, 48 mm away (tps2121.txt:1589, "Bypass capacitors on these pins should be placed as close to the device
    # as possible").  1 uF, 25 V: VBUS then carries 5.7 uF in all, under USB's 10 uF
    two(g, "C 1uF", "C1365", "VBUS_S", "GND")
    g.row()
    # (netlist rp16, the coordinator on thermal agent T2's shorted-pass-device study) THERM_N low cuts +5V_HEAT at this
    # mux: HEAT_OFF = NOT THERM_N (U1314, a 74LVC2G14 gate) into OV1 directly and into OV2 through D1304, OR-ed with OV2's
    # own VBUS divider.  OVx >= VREF (1.01-1.10 V rising) turns that input off; both off is Hi-Z (TPS2121 Table 9-3,
    # "Invalid Inputs"), so there is no fall-back to VBUS.  R1351 holds HEAT_OFF low while +3V3 is absent (the mux then
    # behaves as it did before rp16; the heaters' gates on +3V3 are off anyway)
    x, y = g.at(2)
    inv = part("LVC2G14", "U1314", x, y)
    for pn, net in (("1", "THERM_N"), ("3", "GND"), ("4", "NC"), ("6", "HEAT_OFF")):
        pin_to(inv, pn, net)
    flag("+3V3", *inv.pin("5"))
    U.gnd(*inv.pin("2"))
    two(g, "C 100nF", "C1366", "+3V3", "GND")                   # U1314's, at its pin 5
    two(g, "R 100k", "R1351", "HEAT_OFF", "GND")
    two(g, "D 1N4148WS", "D1304", "HMUX_OV2", "HEAT_OFF")      # pin 1 K on OV2, pin 2 A on HEAT_OFF
    x, y = g.at()
    W((x - 10.16, y), (x + 5.08, y))
    U.label(x - 10.16, y, "THERM_N")
    U.S.hlabel(x + 5.08, y, "THERM_N", shape="input", rot=0)
    g.row()
    two(g, "C 10uF", "C1348", "ISNS_HEAT", "GND")
    two(g, "R 0.02 SNS", "R1344", "ISNS_HEAT", "+5V_HEAT")
    two(g, "C 22uF", "C1349", "+5V_HEAT", "GND")
    x, y = g.at(2)
    hm = part("INA226", "U1312", x, y)
    U.pins_to_bars(hm, "INA226", {"IN+": "ISNS_HEAT", "IN-": "+5V_HEAT", "VBUS": "+5V_HEAT", "VS": "+3V3", "GND": "GND",
                                  "A1": "+3V3", "A0": "SNS_SDA", "SDA": "SNS_SDA", "SCL": "SNS_SCL", "ALERT": "NC"},
                   rail_len=20.32)
    two(g, "C 100nF", "C1350", "+3V3", "GND")
    pflag(g, "+5V_HEAT")
    g.row()
    fs = "0.60 A, 2.4 A," if os.environ.get("DRONECHIRP_HEATER") == "1r2" else "0.50 A, 2.0 A,"   # sch_heat.py's strings
    note(x0, g.bottom() + 2, "The heaters (up to 2.0 A: the pMCU's 9 W HEATER_MAX_MW cap at 4.5 V; four groups at " + fs + " without it) leave the "
         "main mux, which now carries at most 2.6 A of its 4.5 A (1.7 x).  Their own TPS2121, wired as U1304: their own buck's "
         "+5V_HEAT_BUCK first (PR1 33 k / 10 k), USB-C's VBUS_S otherwise (OV2 47 k / 10 k), current limit 31.6 k: 3.0-4.0 A.  "
         "IN2 is taken after VBUS's 50 mohm, so the INA3221 0x42 channel 1 still sees all of USB's current (the "
         "firmware's USB limiter).  +5V_HEAT's own 20 mohm and INA226 (0x46: A1 to VS, A0 to SDA) read the heaters "
         "alone; the INA3221 0x41 channel 1 now reads +5V without them.  THERM_N low cuts +5V_HEAT (rp16): any TMP117 "
         "over its limit, or the pMCU disarmed (HEAT_ARM low: blank, in reset or in its bootloader), raises HEAT_OFF "
         "(U1314) onto OV1 and, through D1304, OV2, so both inputs are off and the output is Hi-Z: a shorted pass "
         "device cannot run on.  Off within microseconds of THERM_N falling; back on through the 10 nF soft start, a few "
         "ms after it rises.", cols=80)
    # ------------------------------------------------------------------------------------------------- 3.3 V and 1.2 V
    x0 = 810.0                                                    # the third column: +3V3, the FPGA's rails, the monitors
    g = block(x0, 50.8, "+3V3 (LM61460 at 1 MHz from +5V) and the FPGA's core +1V2 (TLV62569 from +3V3)")
    x, y = g.at(2)
    b3 = part("LM61460", "U1305", x, y)
    U.pins_to_bars(b3, "LM61460", {"VIN1": "+5V", "VIN2": "+5V", "EN/SYNC": "+5V", "RT": "B3_RT", "BIAS": "ISNS_3V3",
                            "VCC": "B3_VCC", "AGND": "GND", "PGND1": "GND", "PGND2": "GND", "FB": "B3_FB", "PGOOD": "NC",
                            "SW": "B3_SW", "RBOOT": "B3_RBOOT", "CBOOT": "B3_CBOOT"}, rail_len=20.32)
    for k in range(2):
        two(g, "C 10uF", "C%d" % (1327 + k), "+5V", "GND")
        two(g, "C 100nF", "C%d" % (1329 + k), "+5V", "GND")
    two(g, "R 13k", "R1319", "B3_RT", "GND")
    two(g, "C 1uF", "C1331", "B3_VCC", "GND")
    g.row()
    two(g, "R 0", "R1320", "B3_RBOOT", "B3_CBOOT")
    two(g, "C 100nF", "C1332", "B3_CBOOT", "B3_SW")
    two(g, "L2U2", "L1302", "B3_SW", "ISNS_3V3")
    two(g, "C 1uF", "C1333", "ISNS_3V3", "GND")
    for k in range(3):
        two(g, "C 22uF", "C%d" % (1334 + k), "ISNS_3V3", "GND")
    two(g, "R 0.01 SNS", "R1321", "ISNS_3V3", "+3V3")
    two(g, "R 100k", "R1322", "+3V3", "B3_FB")                 # feedback after the shunt: +3V3 is what is regulated
    two(g, "R 43.2k", "R1323", "B3_FB", "GND")
    two(g, "C 22pF", "C1337", "+3V3", "B3_FB")
    pflag(g, "ISNS_3V3")
    pflag(g, "+3V3")
    g.row()
    x, y = g.at(2)
    c = part("TLV62569", "U1306", x, y)
    U.pins_to_bars(c, "TLV62569", {"VIN": "+3V3", "EN": "+3V3", "GND": "GND", "SW": "C_SW", "FB": "C_FB"}, rail_len=20.32)
    two(g, "C 10uF", "C1338", "+3V3", "GND")
    two(g, "L2U2", "L1303", "C_SW", "ISNS_1V2")
    two(g, "C 22uF", "C1339", "ISNS_1V2", "GND")
    two(g, "C 22uF", "C1340", "ISNS_1V2", "GND")
    two(g, "R 0.01 SNS", "R1324", "ISNS_1V2", "+1V2")
    two(g, "R 10k", "R1325", "+1V2", "C_FB")                   # 0.6 V x (1 + 10 k / 10 k) = 1.20 V, after the shunt
    two(g, "R 10k", "R1326", "C_FB", "GND")
    pflag(g, "ISNS_1V2")
    pflag(g, "+1V2")
    g.row()
    note(x0, g.bottom() + 2, "+3V3: the second LM61460, its Table 9-2 row for 3.3 V at 1 MHz (RT 13 k, 2.2 uH, 100 k / 43.2 k: "
         "3.315 V, 22 pF, 3 x 22 uF), the feedback taken after U411's 10 mohm so +3V3 itself is regulated; up to 2.2 A of "
         "its 6 A.  +1V2: TLV62569 (ECP5-2ADC-2DAC's core regulator), 10 k / 10 k: 1.20 V after its shunt, up to 1.0 A of "
         "2 A.  Both run from rails that are up first, so VCCIO8 (+3V3) leads VCC, as DS FPGA-DS-02012 3.5 asks.", cols=80)
    # ------------------------------------------------------------------------------------------- VCCA, then 2.5 V
    g = block(x0, g.bottom() + 40, "The SerDes' VCCA (1.2 V +-3 %, its own TPS7A9401), then 2.5 V (VCCAUX, VCCAUXA) once VCCA is good")
    x, y = g.at(2)
    a = part("TPS7A94", "U1307", x, y)
    U.pins_to_bars(a, "TPS7A94", {"IN": "+3V3", "EN_UV": "+3V3", "PG": "VCCA_PG", "FB_PG": "VA_FBPG", "GND": "GND",
                           "NR/SS": "VA_NR", "SNS": "ISNS_VCCA", "OUT": "ISNS_VCCA", "Thermal_pad": "GND"}, rail_len=20.32)
    # (the power helper of layout agent 3, 2026-11-26; approved by the coordinator) SNS on ISNS_VCCA, before the 50 mohm
    # shunt, as the other five TPS7A94s: SNS is a Kelvin tap at the output capacitor, and a 50 mohm shunt inside the loop
    # is outside TI's stability envelope (S3b's DC check and the pod fix agent).  Was "+1V2_VCCA" (after the shunt).
    two(g, "C 10uF", "C1341", "+3V3", "GND")
    two(g, "R 8.06k", "R1327", "VA_NR", "GND")                  # 150 uA x 8.06 k = 1.209 V
    two(g, "C 4.7uF", "C1342", "VA_NR", "GND")
    two(g, "R 4.7k", "R1328", "ISNS_VCCA", "VA_FBPG")           # FB_PG at 1.209 V x 1.2 / 5.9 = 0.246 V
    two(g, "R 1.2k", "R1329", "VA_FBPG", "GND")
    two(g, "R 10k", "R1330", "VCCA_PG", "+3V3")
    g.row()
    two(g, "C 10uF", "C1343", "ISNS_VCCA", "GND")
    two(g, "R 0.05 SNS", "R1331", "ISNS_VCCA", "+1V2_VCCA")
    x, y = g.at()
    U.bead(x, y, "FB120", "FB1301", "+1V2_VCCA", "+1V2_HTX")
    x, y = g.at()
    U.bead(x, y, "FB120", "FB1302", "+1V2_VCCA", "+1V2_HRX")
    pflag(g, "+1V2_VCCA")
    pflag(g, "+1V2_HTX")
    pflag(g, "+1V2_HRX")
    g.row()
    x, y = g.at(2)
    b = part("TPS7A94", "U1308", x, y)
    U.pins_to_bars(b, "TPS7A94", {"IN": "+3V3", "EN_UV": "VCCA_PG", "PG": "NC", "FB_PG": "V25_FBPG", "GND": "GND",
                           "NR/SS": "V25_NR", "SNS": "ISNS_2V5", "OUT": "ISNS_2V5", "Thermal_pad": "GND"}, rail_len=20.32)
    # (the power helper of layout agent 3, 2026-11-26; approved) SNS on ISNS_2V5, before R1335, as U1307's.  Was "+2V5".
    two(g, "C 10uF", "C1344", "+3V3", "GND")
    two(g, "R 16.9k TF", "R1332", "V25_NR", "GND")             # 150 uA x 16.9 k = 2.535 V (the pod's +2V5_CML setting)
    two(g, "C 4.7uF", "C1345", "V25_NR", "GND")
    two(g, "R 10k", "R1333", "ISNS_2V5", "V25_FBPG")
    two(g, "R 1k", "R1334", "V25_FBPG", "GND")
    two(g, "C 10uF", "C1346", "ISNS_2V5", "GND")
    g.row()
    two(g, "R 0.05 SNS", "R1335", "ISNS_2V5", "+2V5")
    x, y = g.at()
    U.bead(x, y, "FB120", "FB1303", "+2V5", "+2V5_AUX")
    x, y = g.at()
    U.bead(x, y, "FB120", "FB1304", "+2V5", "+2V5_AUXA")
    pflag(g, "+2V5")
    pflag(g, "+2V5_AUX")
    pflag(g, "+2V5_AUXA")
    g.row()
    note(x0, g.bottom() + 2, "VCCA: a TPS7A9401 of its own (TN-02038 2.3.2: \"VCCA quiet and isolated\"), 8.06 k on NR/SS: "
         "1.209 V; SNS at its output capacitor, before the 50 mohm shunt (its 15 mV is designed drop), and no bead (its drop "
         "would eat the +-3 %: DS FPGA-DS-02012 Table 3.2, 1.164-1.236 V); about 0.31 A at most (3 channels at 5 Gb/s, Table 3.10).  VCCHTX and VCCHRX hang from it through "
         "120 ohm beads (TN-02038 Figure 3.1).  +2V5: the same regulator, 16.9 k (2.535 V), held off by EN_UV until VCCA's "
         "power good rises (10 k up): VCCA before VCCAUXA (DS 3.5).  VCCAUX and VCCAUXA through 120 ohm beads.", cols=80)
    # ------------------------------------------------------------------------------------------------- the monitors
    g = block(x0, g.bottom() + 40, "Monitors on the sensors' I2C bus (the pMCU reads them): INA3221 0x42 and 0x43; LEDs; test pads")
    chans = {"U1309": ("SNS_SDA", [("VBUS", "VBUS_S"), ("ISNS_1V2", "+1V2"), ("ISNS_VCCA", "+1V2_VCCA")]),
             "U1310": ("SNS_SCL", [("ISNS_2V5", "+2V5"), ("ISNS_5V_BUCK", "+5V_BUCK"), ("ISNS_DLY", "+3V3_DLY")])}
    for ref, (a0, ch) in chans.items():
        x, y = g.at(2)
        u = part("INA3221", ref, x, y)
        by = {"IN+1": ch[0][0], "IN-1": ch[0][1], "IN+2": ch[1][0], "IN-2": ch[1][1], "IN+3": ch[2][0], "IN-3": ch[2][1],
              "VS": "+3V3", "VPU": "+3V3", "A0": a0, "SCL": "SNS_SCL", "SDA": "SNS_SDA", "GND": "GND", "EPAD": "GND",
              "Warning": "NC", "Critical": "NC", "PV": "NC", "TC": "NC"}
        U.pins_to_bars(u, "INA3221", by, rail_len=20.32)
        two(g, "C 100nF", U.nref("C"), "+3V3", "GND")
    g.row()
    for net in ("+5V", "+3V3"):
        two(g, "R 1k", U.nref("R"), net, "LED_" + net[1:])
        x, y = g.at()
        d = part("LED_R", U.nref("D"), x, y, rot=90, value=net)
        pin_to(d, "2", "LED_" + net[1:])
        pin_to(d, "1", "GND")
    for net in ("+VIN", "+5V", "+3V3", "+1V2", "+1V2_VCCA", "+2V5", "VBUS_S", "GND"):
        x, y = g.at()
        tp = part("TP", U.nref("TP"), x, y, value=net)
        pin_to(tp, "1", net)
    g.row()
    for net, shape in (("ISNS_5V", "output"), ("ISNS_3V3", "output"), ("ISNS_DLY", "input"), ("PWR_ST", "output"), ("SNS_SCL", "input"),
                       ("SNS_SDA", "bidirectional")):
        hl(g, net, shape)
    g.row()
    note(x0, g.bottom() + 2, "INA3221 0x42 (A0 to SDA): VBUS, +1V2, +1V2_VCCA.  0x43 (A0 to SCL): +2V5, +5V_BUCK, +3V3_DLY.  "
         "The pod's U410 (0x40) and U411 (0x41) are on the control sheet; U411 reads +5V and +3V3 through the shunts drawn "
         "here (ISNS_5V, ISNS_3V3).  Every bus voltage is read at IN-, the rail itself (docs/INTERFACES.md 4).", cols=80)
