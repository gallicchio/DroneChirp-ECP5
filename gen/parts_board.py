"""The parts DroneChirp-ECP5 adds to the pod's (gen/parts.py holds the pod's and merges these).  Same fields as there.

Stock and prices: tools/jlc_query.py on 2026-11-25 (the cache's timestamps); docs/research/ECP5_PARTS.md is the
readable table, with the reason for each part.  Where ECP5-2ADC-2DAC used a part and its rev A board proved it, the
same LCSC code is kept unless a better grade is stocked (the -6I SDRAM and the RTL8211FI: -40 to +85 C, for a drone).
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from board_info import LIB

STOCK = "stock:"
QFN = STOCK + "Package_DFN_QFN"
SO = STOCK + "Package_SO"
SOT = STOCK + "Package_TO_SOT_SMD"


def P(sym, fp, fp_src, lcsc, mpn, value, match, note="", consign=None):
    d = dict(sym=LIB + ":" + sym, fp=LIB + ":" + fp, fp_src=fp_src, lcsc=lcsc, mpn=mpn, value=value, match=match, note=note)
    if consign:
        d["consign"] = consign
    return d


PARTS = {
    # --- the FPGA and its neighbours --------------------------------------------------------------------------------
    # The industrial grade since 2026-12-25, -40 to 100 C at the junction: same balls, same bitstream as ...8BG381C (two estimates put the
    # junction at 79 and 88 C in still air at 25 C in the room, against the commercial grade's 85 C; sim/thermal_fpga_still_air.py).
    "ECP5": P("LFE5UM5G-45F-8BG381C", "Lattice_caBGA-381_17x17mm_Layout20x20_P0.8mm", STOCK + "Package_BGA", None,
              "LFE5UM5G-45F-8BG381I", "LFE5UM5G-45F-8BG381I", [],
              "ECP5-5G FPGA: 44k LUTs, 1.9 Mbit EBR, four SerDes channels to 5 Gb/s, caBGA-381 0.8 mm, -40 to 100 C.  Consigned: "
              "JLCPCB does not list this grade (its C7215983 is the commercial ...8BG381C, 0 in stock).  The commercial grade fits too, with a "
              "fan always on.  The -25F-8BG381C fits the same footprint (DCU0 only)",
              consign=dict(mpn="LFE5UM5G-45F-8BG381I", digikey="220-2108-ND", mouser="842-5UM5G45F8BG381I", lcsc=None, dk_unit=101.75,
                           seen="2026-12-25, through a search, undated pages: Digi-Key 57 or 173, Mouser 82 at $85.60; Mouser 5 at $101.75 on "
                                "2026-11-25: look again before buying")),
    "W9825G6KH": P("W9825G6KH", "TSOP-II-54_22.2x10.16mm_P0.8mm", SO, "C97572", "W9825G6KH-6I", "W9825G6KH-6I",
                   ["W9825G6KH-6I"], "32 MB SDR SDRAM, 16 bits, 166 MHz, -40 to +85 C (ECP5-2ADC-2DAC's -6 is 0-70 C); 1,356 in stock, $7.41"),
    "W25Q128": P("W25Q128JVS", "SOIC-8_5.3x5.3mm_P1.27mm", SO, "C97521", "W25Q128JVSIQ", "W25Q128JVSIQ", ["W25Q128JVSIQ"],
                 "16 MB quad SPI flash: bitstream, firmware, patterns (ECP5-2ADC-2DAC's, Basic)"),
    "MC100EP196B": P("MC100EP196B", "QFN-32-1EP_5x5mm_P0.5mm_EP3.1x3.1mm", QFN, "C897392", "MC100EP196BMNG", "MC100EP196B",
                     ["MC100EP196BMNG"], "3.3 V ECL programmable delay, 10 ps steps, 2.2-12.4 ns: aligns the SerDes' data in the "
                     "flip-flops' eye (coordinator's clock plan, PLAN.md 3.1).  Only 29 in stock (2026-11-25)"),
    "OSC25": P("OSC4", "Oscillator_SMD_Abracon_ASE-4Pin_3.2x2.5mm", STOCK + "Oscillator", "C2925590", "CO32H4-25.000-33JDTSN",
               "25MHz XO", ["CO32H4-25.000-33JDTSN"], "25 MHz CMOS oscillator, 3225, +-10 ppm, the 3.3 V version (HCI CO32H4; "
               "the coordinator's choice, 2026-11-25; 38,428 in stock): LiteX's system PLL"),
    # --- Ethernet --------------------------------------------------------------------------------------------------
    "RTL8211F": P("RTL8211F", "QFN-40-1EP_5x5mm_P0.4mm_EP3.6x3.6mm", QFN, "C717681", "RTL8211FI-CG", "RTL8211FI-CG",
                  ["RTL8211FI-CG"], "gigabit RGMII PHY with its own 1.0 V switcher; the industrial grade (-40 to +85 C) of "
                  "ECP5-2ADC-2DAC's RTL8211F-CG (0-70 C)"),
    "HR911130A": P("HR911130A", "RJ45_Hanrun_HR911130A", "gen", "C54408", "HR911130A", "HR911130A", ["HR911130A"],
                   "RJ45 with 1000BASE-T magnetics, Bob Smith termination and two LEDs (PLAN.md 3.2: a jack with magnetics)"),
    "XTAL25": P("Crystal_GND24", "Crystal_SMD_3225-4Pin_3.2x2.5mm", STOCK + "Crystal", "C9006", "X322525MOB4SI", "25MHz",
                ["X322525MOB4SI"], "the PHY's 25 MHz crystal, 12 pF (ECP5-2ADC-2DAC's)"),
    # --- USB: the FT2232H (JTAG and serial) and the bench's 5 V -----------------------------------------------------
    "FT2232HL": P("FT2232HL", "LQFP-64_10x10mm_P0.5mm", STOCK + "Package_QFP", "C27882", "FT2232HL-REEL", "FT2232HL",
                  ["FT2232HL"], "USB to JTAG (channel A, MPSSE) and serial (channel B); rev A's faults fixed (REVB 12, 13)"),
    "93LC56B": P("93LCxxBxxOT", "SOT-23-6", SOT, "C190271", "93LC56BT-I/OT", "93LC56B", ["93LC56BT"],
                 "the FT2232H's EEPROM (optional: a blank one enumerates)"),
    "XTAL12": P("Crystal_GND24", "Crystal_SMD_3225-4Pin_3.2x2.5mm", STOCK + "Crystal", "C9002", "X322512MSB4SI", "12MHz",
                ["X322512MSB4SI"], "the FT2232H's 12 MHz crystal (ECP5-2ADC-2DAC's)"),
    "USBC": P("USB_C_Receptacle_USB2.0_16P", "USB_C_Receptacle_GCT_USB4105-xx-A_16P_TopMnt_Horizontal", STOCK + "Connector_USB",
              "C5184243", "USB4105-GF-A-120", "USB-C", ["USB4105"], "USB-C receptacle: programming, serial and the bench's 5 V",
              # (2026-12-25) JLCPCB has sold more than it has.  Its -060 is there (C3025063) but its shell stakes are 0.60 mm long, a weak
              # hold in a 1.6 mm board; five other lines are sent in anyway, so this one goes with them
              consign=dict(digikey="USB4105-GF-A-120 (cut tape, product 14559037)", mouser=None, lcsc="C5184243", dk_unit=0.80,
                           seen="Digi-Key thousands at about $0.80, through a search, 2026-12-25")),
    "USBLC6": P("USBLC6-2SC6", "SOT-23-6", SOT, "C7519", "USBLC6-2SC6", "USBLC6-2SC6", ["USBLC6-2SC6"],
                "ESD array on D+/D-: I/O1 pins 1/6, I/O2 pins 3/4.  ST's own (C7519, 38,493): ECP5-2ADC-2DAC's C2827654 is "
                "a TECH PUBLIC copy"),
    # (2026-11-27, the coordinator's item 4 addendum) ESD on the USB-C's CC1/CC2 at the connector: 5.5 V working (CC may
    # sit at up to 5.5 V; the USBLC6's 5.25 V and the PESD0402V05's 5.0 V are both under it), 1.5 pF, IEC 61000-4-2
    # level 4.  TI's own (C1972959, 13,312 at 2026-11-27); SOT-553: pins 3 and 5 the channels, 4 ground, 1 and 2 NC
    "TPD2E2U06": P("TPD2E2U06DRL", "SOT-553", SOT, "C1972959", "TPD2E2U06DRLR", "TPD2E2U06", ["TPD2E2U06DRLR"],
                   "2-channel ESD on the USB-C's CC lines (5.5 V working)"),
    # --- monitors, logic, odds ---------------------------------------------------------------------------------------
    "INA226": P("INA226", "MSOP-10_3x3mm_P0.5mm", SO, "C49851", "INA226AIDGSR", "INA226", ["INA226AIDGSR"],
                "the drone input's voltage and current, 0-36 V (the INA3221 stops at 26 V)"),
    "2N7002": P("Q_NMOS_GSD", "SOT-23", SOT, "C8545", "2N7002", "2N7002", ["2N7002"], "small N-FET: the DONE LED (Basic)"),
    "L2U2": P("L", "L_Sunlord_SWPA4018S", STOCK + "Inductor_SMD", "C279948", "SWPA4030S2R2NT", "2.2uH", ["SWPA4030S2R2NT"],
               "the PHY's 1.0 V switcher inductor, 2.2 uH, 1.9 A (ECP5-2ADC-2DAC's).  KiCad has no SWPA4030S land: the SWPA4018S's "
               "(the same 4 x 4 mm family) stands in until phase 2's footprint check against JLCPCB's"),
    "SW_PUSH": P("SW_Push", "SW_Push_1P1T_XKB_TS-1187A", STOCK + "Button_Switch_SMD", "C318884", "TS-1187A-B-A-B", "PROG",
                 ["TS-1187A"], "tact switch: PROGRAMN (Basic)"),
}

PARTS.update({
    # --- storage and links (docs/TELEMETRY.md items 11-13, Prompts 41-42) -----------------------------------------
    "MICROSD": P("Micro_SD_Card_Det1", "microSD_Hirose_DM3CS-SF", "gen", "C202111", "DM3CS-SF", "microSD", ["DM3CS-SF"],
                 "Hirose DM3CS-SF microSD socket: a hinged metal lid that slides to LOCK over the card (vibration: the card "
                 "cannot walk out), push-pull, card-detect switch closing to the shell's ground with a card in "
                 "(datasheets/DM3CS-SF_C202111.pdf page 7); 6,692 in stock, $1.14 (the coordinator's choice, 2026-11-25)"),
    # (netlist rp16) the heater-supply cut's OR into U1311's OV2 (power sheet): Device:D, pin 1 K, pin 2 A
    "D 1N4148WS": P("D", "D_SOD-323", STOCK + "Diode_SMD", "C2128", "1N4148WS", "1N4148WS", ["1N4148WS"],
                    "100 V 150 mA switching diode, SOD-323 (Basic): HEAT_OFF into U1311's OV2 beside its VBUS divider "
                    "(silicon: nanoamps of leakage, so the divider's 6.04 V threshold holds while HEAT_OFF is low)"),
    # (netlist rp16, the coordinator, 2026-12-01) the Foresee part from JLCPCB's shelf: the Kingston EMMC128-IY29-5B111
    # (C17534992) had none in stock and no distributor to consign from.  Its ball map is the one the symbol and the pin
    # audit were already transcribed from (datasheets/txt/femdrw128g.txt Table 2: DAT0-7 A3-A5 B2-B6, CMD M5, CLK M6,
    # DS H5, RSTN K5, VDDi C2, VCC E6 F5 J10 K9, VCCQ C6 M4 N4 P3 P5, VSS A6 C4 E7 G5 H10 J5 K8 N2 N5 P4 P6); the
    # 128 GB part is 11.5 x 13.0 x 1.2 mm (Figure 3), on the same JEDEC FBGA-153 0.5 mm land
    "EMMC128": P("EMMC153", "LFBGA-153_11.5x13mm_Layout14x14_P0.5mm", STOCK + "Package_BGA", "C719928", "FEMDRW128G-88A19",
                 "eMMC 128GB", ["FEMDRW128G"],
                 "Foresee (Longsys) 128 GB industrial eMMC 5.1 (-40 to 85 C), JEDEC FBGA-153 0.5 mm, 11.5 x 13 x 1.2 mm: the "
                 "second recording target, not fitted since 2026-12-25 (gen/sch_io.py, EMMC_DNP).  47 on JLCPCB's shelf that day, "
                 "$126; the Kingston EMMC128-IY29-5B111 (C17534992, $88) it replaces had none and no source.  Its balls take "
                 "via-in-pad (filled, capped)"),
    "TCA6416A": P("TCA6416A", "QFN-24-1EP_4x4mm_P0.5mm_EP2.6x2.6mm", QFN, "C182336", "TCA6416ARTWR", "TCA6416A",
                  ["TCA6416ARTWR"],
                  "16-bit I2C expander, two supplies (VCCI the bus's 3.3 V, VCCP the delay chip's +3V3_DLY): the MC100EP196B's "
                  "D0-D9, LEN, SETMIN, SETMAX beside it in the zone, so its word no longer crosses the cold slot "
                  "(the coordinator, 2026-11-25); 28,301 in stock"),
    "TCA4307": P("TCA4307", "VSSOP-8_3x3mm_P0.65mm", SO, "C880333", "TCA4307DGKR", "TCA4307", ["TCA4307DGKR"],
                 "hot-swap I2C buffer with stuck-bus recovery, one a ZED-F9P (its Qwiic port): connected only while that "
                 "F9P is powered (EN from the cable's 3.3 V); 7,392 in stock"),
    "TPS22918": P("TPS22918", "SOT-23-6", SOT, "C131941", "TPS22918DBVR", "TPS22918", ["TPS22918DBVR"],
                  "the card's power switch (2 A, 53 mohm, quick discharge): the gateware can power-cycle a card that hangs"),
    "GH4": P("Conn_01x04_MountingPin", "JST_GH_SM04B-GHS-TB_1x04-1MP_P1.25mm_Horizontal", STOCK + "Connector_JST", "C189895",
             "SM04B-GHS-TB(LF)(SN)", "GH-4", ["SM04B-GHS-TB"], "JST GH 4-pin, latching: the ZED-F9P (TIMEPULSE, its UART TX "
             "and RX, ground), 3.3 V; 59,802 in stock"),
    "GH6": P("Conn_01x06_MountingPin", "JST_GH_SM06B-GHS-TB_1x06-1MP_P1.25mm_Horizontal", STOCK + "Connector_JST", "C133065",
             "SM06B-GHS-TB(LF)(SN)", "GH-6", ["SM06B-GHS-TB"], "JST GH 6-pin, latching: the Cube Orange's TELEM port "
             "(Pixhawk standard: 5V, TX, RX, CTS, RTS, GND; a 1:1 cable), 3.3 V; 34,947 in stock"),
    # --- the telemetry sheet (docs/TELEMETRY.md, Prompt 40) --------------------------------------------------------
    "ADS7128": P("ADS7128", "WQFN-16-1EP_3x3mm_P0.5mm_EP1.68x1.68mm", QFN, "C2867992", "ADS7128IRTER", "ADS7128",
                 ["ADS7128IRTER"], "8-channel 12-bit I2C ADC (AVDD reference), the sensors bus at 0x17: Vtune, the two new "
                 "detectors, FTUNE and four spares.  714 in stock; the TLA2528IRTER (C2866175, 28) is its pin-compatible "
                 "alternative, and the ADS7828 is not stocked"),
    "TLV9001": P("TLV9001", "SOT-23-5", SOT, "C398363", "TLV9001IDBVR", "TLV9001", ["TLV9001IDBVR"],
                 "rail-to-rail CMOS op amp (5 pA bias): Vtune's unity buffer"),
    "BME688": P("BME688", "Bosch_LGA-8_3x3mm_P0.8mm_ClockwisePinNumbering", STOCK + "Package_LGA", "C3664478", "BME688",
                "BME688", ["BME688"], "pressure, humidity and temperature (its gas heater unused), I2C 0x76: altitude and "
                "condensation logged in flight.  The BME280 had 3 in stock; this has 3,929 ($11.51)"),
    "LSM6DSO": P("LSM6DSO", "LGA-14_3x2.5mm_P0.5mm_LayoutBorder3x4y", STOCK + "Package_LGA", "C2655100", "LSM6DSOTR",
                 "LSM6DSO", ["LSM6DSOTR"], "6-axis IMU, I2C 0x6A, both interrupts to FPGA balls: vibration and attitude "
                 "against the RF data; 23,326 in stock"),
    "LVC2G17": P("74LVC2G17", "SOT-363_SC-70-6", SOT, "C50714", "SN74LVC2G17DCKR", "74LVC2G17", ["SN74LVC2G17DCKR"],
                 "dual buffer, both halves in parallel through 68 ohm each: TRIG OUT (34 ohm out; 20 mA a gate into 50 ohm)"),
    # --- netlist rp13 (2026-12-01; the strategy reviews' A4 and B8, ~/pcbs/DroneChirp-TXR/docs/review/DECISIONS.md) ------
    "ADS112C04": P("ADS112C04", "Texas_RTE0016D_WQFN-16-1EP_3x3mm_P0.5mm_EP0.8x0.8mm", QFN, "C2670434", "ADS112C04IRTER",
                   "ADS112C04", ["ADS112C04IRTER"],
                   "16-bit delta-sigma I2C converter with its own 2.048 V reference (5 ppm/C typical, 30 maximum), four "
                   "inputs against AVSS, 0x47 on the sensors' bus: both output detectors and a Kelvin tap of +2V5_CML at "
                   "each transmit flip-flop.  WQFN-16 RTE0016D (a 0.8 mm pad, not the ADS7128's 1.68 mm).  886 in stock "
                   "(2026-12-01); the TSSOP-16 ADS112C04IPWR (C701615, 1,396) is the same die.  The ADS1115's four "
                   "addresses (0x48-0x4B) are the TMP117s'; the ADS1219 and ADS1119 had 5 and 49"),
    # netlist rp14: the thermometer under each transmit flip-flop (the coordinator's item 7, from thermal agent T1's study)
    "NTC 10k": P("Thermistor_NTC", "R_0402_1005Metric", STOCK + "Resistor_SMD", "C77131", "NCP15XH103F03RC", "10k NTC",
                 ["NCP15XH103F03RC"],
                 "0402 NTC thermistor, 10 k +-1 %, B(25/50) 3380 K +-1 % (B(25/85) 3434 K), 1 mW/C: on the bottom under "
                 "each transmit flip-flop, read ratiometrically by its lane's ADS112C04 against a 200 k thin film.  "
                 "307,554 in stock (2026-12-01)"),
    "MAX6369": P("MAX6369", "SOT-23-8", SOT, "C128613", "MAX6369KA+T", "MAX6369", ["MAX6369KA+T"],
                 "pin-selectable watchdog timer, open-drain output: pulls PROGRAMN low for 100-300 ms when the gateware "
                 "stops toggling WDT_KICK for 10-30 s; held off (SET = 011) whenever DONE is low.  9,434 in stock "
                 "(2026-12-01).  The TPS3431 had none"),
    # --- the power chain (sch_power.py; datasheets/ for each) ------------------------------------------------------
    "XT30PW": P("Conn_01x02", "AMASS_XT30PW-M_1x02_P2.50mm_Horizontal", STOCK + "Connector_AMASS", "C431092",
                "XT30PW-M30.G.Y", "DRONE 7-26V", ["XT30PW-M"],
                "the drone's power in (Jason, 2026-11-25): Amass XT30PW-M, right-angle PCB male, 15 A, 1.2 mohm, through-hole "
                "(JLCPCB's THT assembly; 89,829 in stock).  Pad 2 is + (KiCad's AMASS footprint prints + beside it), pad 1 -"),
    # (layout agent 7, 2026-11-26, the coordinator's swap: the 466's 5 A was undersized for 2S at full load)
    # (2026-12-24, a reviewer's finding: the 437 breaks 50 A only, and a drone's pack can give several hundred)
    "FUSE8A": P("Fuse", "Fuse_1206_3216Metric", STOCK + "Fuse", "C3161518", "3413.0327.22", "8A T",
                ["3413.0327"], "Schurter UST 1206, 8 A time-lag, 63 V DC, breaks 750 A at 32 V DC (tau < 0.1 ms) and 400 A at 42 V DC, 6.7 mohm, 1206: "
                "115 in stock at JLCPCB on 2026-12-24.  The 10 A part is 3413.0328 (C3166443, 4777 in stock).  Until 2026-12-24 Littelfuse "
                "0437008.WR (C206954), 50 A interrupting; datasheets/3413.0328.24_C3166443.pdf covers the series"),
    "SMBJ28CA": P("D_TVS", "D_SMB", STOCK + "Diode_SMD", "C115825", "SMBJ28CA", "SMBJ28CA", ["SMBJ28CA"],
                  "input TVS, BIDIRECTIONAL (LM7480 data sheet: a reverse-protected input needs one, or two back to back; a "
                  "unidirectional one would conduct a reversed battery through the fuse): 28 V standoff, 31.1 V, 45.4 V clamp"),
    "LM7480": P("LM7480", "WSON-12-1EP_3x3mm_P0.5mm_EP1.5x2.5mm", STOCK + "Package_SON", "C7216630", "LM74800MDRRR", "LM74800",
                ["LM74800"], "ideal diode (reverse polarity to -65 V) and load switch (inrush limit, 28 V overvoltage cut) "
                "controller for two N-FETs, 3-65 V.  Its exposed pad is left floating, as its data sheet says"),
    "AO4262E": P("NMOS_SO8", "SOIC-8_3.9x4.9mm_P1.27mm", SO, "C431178", "AO4262E", "AO4262E", ["AO4262E"],
                 "60 V, 6.5 mohm, 16.5 A, +-20 V VGS N-FET in SO-8: the LM74800's two (common drain)"),
    "LM61460": P("LM61460", "Texas_RJR0014A_VQFN-HR-14_4x3.5mm", "gen", "C2864505", "LM61460AANRJRR", "LM61460",
                 ["LM61460AANRJRR"], "36 V 6 A synchronous buck, internally compensated: the 3.3 V buck from +5V (1 MHz)"),
    "LM76005": P("LM76005", "Texas_RNP0030B_WQFN-30-1EP_4x6mm_P0.5mm_EP1.8x4.5mm", QFN, "C2866241", "LM76005RNPR",
                 "LM76005", ["LM76005RNPR"], "60 V (65 V abs) 5 A synchronous buck, internally compensated, 200-500 kHz: the "
                 "5 V buck from the drone (coordinator, 2026-11-25: survives an input transient without relying on the "
                 "LM74800's cut-off); 4,819 in stock, $3.65"),
    "TPS2121": P("TPS2121", "Texas_VQFN-HR-12_2x2.5mm_P0.5mm", QFN, "C485916", "TPS2121RUXR", "TPS2121", ["TPS2121RUXR"],
                 "priority power mux, 4.5 A: the drone buck's 5 V first, USB-C's VBUS otherwise (PLAN.md 3.4)"),
    "TLV62569": P("TLV62569", "SOT-23-5", SOT, "C141836", "TLV62569DBVR", "TLV62569", ["TLV62569DBVR"],
                  "2 A buck: the FPGA's 1.2 V core from +3V3 (ECP5-2ADC-2DAC's part, at 1.1 V there)"),
    "L6U8": P("L", "L_Vishay_IHLP-4040", STOCK + "Inductor_SMD", "C845080", "IHLP4040DZER6R8M01", "6.8uH",
              ["IHLP4040DZER6R8M01"], "the 5 V buck's inductor: 6.8 uH (LM76005 Table 8-1, 5 V at 400 kHz), Vishay IHLP-4040, "
              "13.5 A saturation (3.1 x the 4.4 A peak, above the LM76005's 7.8 A high-side limit), 8 A rms, 23 mohm; 2,063 "
              "in stock"),
    "CPOLY220": P("C_Polarized", "CP_Elec_6.3x7.7", STOCK + "Capacitor_SMD", "C46550461", "MA16V220M6X8", "220uF 16V",
                  ["MA16V220M6X8"], "the 5 V buck's bulk output: 220 uF 16 V aluminium polymer, 21 mohm, 2.9 A ripple "
                  "(medium ESR: damps the loop and the heaters' steps); 35,158 in stock"),
    "CBULK47": P("C_Polarized", "CP_Elec_6.3x7.7", STOCK + "Capacitor_SMD", "C72523", "RVT1H470M0607", "47uF 50V",
                 ["RVT1H470M0607"], "the drone input's bulk (after the reverse-polarity FET: never reversed): damps the "
                 "cable's ring at hot-plug and the ESCs' ripple"),
    "FB120": P("Ferrite_Bead", "L_0603_1608Metric", STOCK + "Inductor_SMD", "C14709", "BLM18PG121SN1D", "120R@100MHz",
               ["BLM18PG121SN1D"], "120 ohm at 100 MHz, 2 A, 50 mohm: the ECP5's VCCAUX, VCCAUXA, VCCHTX, VCCHRX filters "
               "(TN-02038 Table 3.1: 120 ohm FB + 10 uF + 100 nF a pin; Basic)"),
    # the FPGA's and the eMMC's 100 nF on the bottom: the same part as "C 100nF" (C1525) on KiCad's 0402 pads, its
    # courtyard trimmed so it can stand on two adjacent 0.8 mm ball vias (gen/footprints_board.c0402_bga)
    "C 100nF BGA": P("C", "C_0402_1005Metric_BGA", "gen", "C1525", "CL05B104KO5NNNC", "100nF", ["100nF", "0402"],
                     "decoupling under a BGA, on the ball vias: C1525 (Basic) on an 0402 with a 1.55 x 0.75 mm courtyard"),
})

# passives the new sheets add (value: LCSC, MPN, footprint, match, note); merged into gen/parts.py's RES / CAPS
RES = {
    "0.01 SNS": ("C7467248", "FRM121WFR010TM", "R_1206_3216Metric", ["10mΩ", "1206"], "current shunt, 10 mohm 1 % 50 ppm/C 1 W: VIN, +3V3, +1V2"),
    "68": ("C25131", "0402WGF680JTCE", "R_0402_1005Metric", ["68Ω", "0402"], "TRIG OUT: each buffer half's series resistor"),
    # (netlist rp15, the rules audit's finding 2) a 1206: with J1401 shorted each half can put up to 3.3 V across its
    # 68 ohm, 0.16 W (about 0.11 W with the gate's own 15-30 ohm); the 0402's rating is 0.0625 W and an 0805's 0.125 W
    "68 1206": ("C2930011", "FRC1206F68R0TS", "R_1206_3216Metric", ["68Ω", "1206"],
                "TRIG OUT: each buffer half's series resistor, 0.25 W 1 % 100 ppm/C (rp15: 0.16 W into a shorted jack at "
                "most; the 0402 was rated 0.0625 W)"),
    "56k": ("C25796", "0402WGF5602TCE", "R_0402_1005Metric", ["56kΩ", "0402"], "the LM76005's PGOOD level (56 k over 100 k from 5 V: 3.2 V)"),
    "31.6k": ("C2998091", "FRC0402F3162TS", "R_0402_1005Metric", ["31.6kΩ", "0402"], "the heaters' TPS2121 current limit: 3.0-4.0 A"),
    "18.7k": ("C11476", "0402WGF1872TCE", "R_0402_1005Metric", ["18.7kΩ", "0402"], "the TPS2121's current limit: 4.6-5.8 A (5.2 typ)"),
    "8.06k": ("C276278", "RC0402FR-078K06L", "R_0402_1005Metric", ["8.06kΩ", "0402"], "VCCA's TPS7A9401 NR/SS: 150 uA x 8.06 k = 1.209 V (1 %: +-2.2 % with the LDO's +-1 %, inside VCCA's +-3 %)"),
    "39k": ("C25783", "0402WGF3902TCE", "R_0402_1005Metric", ["39kΩ", "0402"], "the LM74800's UVLO ladder, top"),
    "220k": ("C25767", "0402WGF2203TCE", "R_0402_1005Metric", ["220kΩ", "0402"], "the LM74800's OV ladder, top"),
    "47k": ("C25792", "0402WGF4702TCE", "R_0402_1005Metric", ["47kΩ", "0402"], "the TPS2121's IN2 overvoltage ladder, top"),
    "200k TF": ("C728556", "RT0402BRD07200KL", "R_0402_1005Metric", ["200kΩ", "0402"],
                "the flip-flop thermometers' reference resistor on REFP/REFN (rp14): thin film 0.1 %, 25 ppm/C; 7,680 in stock"),
    "33k": ("C25779", "0402WGF3302TCE", "R_0402_1005Metric", ["33kΩ", "0402"], "the TPS2121's IN1 priority ladder, top"),
    "24.9k": ("C25874", "0402WGF2492TCE", "R_0402_1005Metric", ["24.9kΩ", "0402"], "the 5 V buck's FB, bottom (LM61460 Table 9-2)"),
    "43.2k": ("C2906870", "FRC0402F4322TS", "R_0402_1005Metric", ["43.2kΩ", "0402"], "the 3.3 V buck's FB, bottom (LM61460 Table 9-2)"),
    "13k": ("C2909319", "FRC0402F1302TS", "R_0402_1005Metric", ["13kΩ", "0402"], "the 3.3 V buck's RT: 1 MHz"),
    "33.2k": ("C122548", "0402WGF3322TCE", "R_0402_1005Metric", ["33.2kΩ", "0402"], "the 5 V buck's RT: 400 kHz"),
    "1.5k": ("C25867", "0402WGF1501TCE", "R_0402_1005Metric", ["1.5kΩ", "0402"], "the delay chip's ECL level networks (Basic)"),
    "5.1k": ("C25905", "0402WGF5101TCE", "R_0402_1005Metric", ["5.1kΩ", "0402"], "USB-C CC pull-downs, Rd (Basic)"),
    "33": ("C25105", "0402WGF330JTCE", "R_0402_1005Metric", ["33Ω", "0402"], "series: CCLK, the oscillator, the FT2232H's lines (Basic)"),
    "2.49k": ("C25884", "0402WGF2491TCE", "R_0402_1005Metric", ["2.49kΩ", "0402"], "the PHY's RSET, 1 %"),
    "12k": ("C25752", "0402WGF1202TCE", "R_0402_1005Metric", ["12kΩ", "0402"], "the FT2232H's REF, 1 % (Basic)"),
}
CAPS = {
    "4.7uF 50V": ("C29823", "1206B475K500NT", "C_1206_3216Metric", ["4.7uF", "1206"], "the 26 V side's ceramics, X7R 50 V (Basic)"),
    "100nF 50V": ("C307331", "CL05B104KB54PNC", "C_0402_1005Metric", ["100nF", "0402"], "the 26 V side's HF bypass, X7R 50 V (Basic)"),
    "47pF": ("C1567", "0402CG470J500NT", "C_0402_1005Metric", ["47pF", "0402"], "the LM76005's CFF (its 8.2.2.7 example), C0G (Basic)"),
    "22nF": ("C1532", "0402B223K500NT", "C_0402_1005Metric", ["22nF", "0402"], "the LM76005's soft start: 11 ms (Basic)"),
    # (rp15, the Basic-parts pass) C23630, Basic, for C57895's 25 V part: VCC is the LM76005's internal 5 V bias and its
    # data sheet asks 2.2 uF of 10 V or more; same value, X5R, 10 %, 0603
    "2.2uF 25V": ("C23630", "CL10A225KO8NNNC", "C_0603_1608Metric", ["2.2uF", "0603"], "the LM76005's VCC (2.2 uF, 10 V or more): 16 V X5R (Basic)"),
    "47uF 1210": ("C5440143", "CS3225X7R476K160NRL", "C_1210_3225Metric", ["47uF", "1210"], "the LM76005's ceramic output, X7R 16 V"),
    "22pF": ("C1555", "0402CG220J500NT", "C_0402_1005Metric", ["22pF", "0402"], "the LM61460s' CFF (Table 9-5), C0G (Basic)"),
    "27pF": ("C1557", "0402CG270J500NT", "C_0402_1005Metric", ["27pF", "0402"], "the FT2232H crystal's loads (C0G, Basic)"),
    "18pF": ("C1549", "0402CG180J500NT", "C_0402_1005Metric", ["18pF", "0402"], "the PHY crystal's loads (C0G, Basic)"),
    "4.7uF 0402": ("C23733", "CL05A475MP5NRNC", "C_0402_1005Metric", ["4.7uF", "0402"], "VREGOUT 3.3 uF min"),
}
