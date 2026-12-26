"""Every part on the board, in one place.

The schematic takes symbols, footprints, values and LCSC codes from here; the library
(gen/library.py) is built from the symbols and footprints named here; the BOM, the CPL and the
checks read it.  A part's LCSC code must name exactly the part described: the release compares
each code's JLCPCB description with `match` (every word must appear) before it writes anything
(CLAUDE_PCB.md section 3).

Fields (after CostasLink-PYNQ-Z2's gen/parts.py):
  sym      symbol in the project library (DroneChirp:...)
  fp       footprint in the project library
  fp_src   where gen/library.py gets the footprint: "stock:<KiCad lib>" or "gen" (gen/footprints.py)
  lcsc     LCSC/JLCPCB code; None for a part JLCPCB does not place (a hole, a test pad)
  mpn      manufacturer part number
  value    what the schematic and silkscreen print
  match    words JLCPCB's description of `lcsc` must contain
  note     why this part (shown in the BOM)
  consign  (optional) the distributor line for a CONSIGNED part, a dict (after CostasLink-PYNQ-Z2's gen/parts.py):
             mpn       the number to buy, where it differs from `mpn` (NB7V52MMNTXG for the NB7V52M)
             digikey   Digi-Key's cut-tape number, read on its own page;  mouser  Mouser's number, where known
             lcsc      the LCSC code JLCPCB files that part under for a consignment (None where it has none)
             dk_unit   Digi-Key's unit price in USD at the break `seen` names
             seen      "Digi-Key <stock> at $<price> (<break>), <where> <date>" (tools/doc_check.py parses the start)
             jlc_unit, jlc_seen   what JLCPCB's shelf asked, for a part it also stocks
           A part with `consign` and lcsc=None is always consigned (consigned()); with an LCSC code as well, JLCPCB's
           shelf comes first and the consignment is the fallback when the shelf is short on the day (fallback()).
           The release must list consigned() parts as consigned lines (mfg/make_release.py does not yet read this
           field: rev A had no consigned part).

Stock was read 2026-11-22 10:04-10:50 PST (docs/research/JLC_PARTS_SURVEY.md, tools/jlc_cache.json).
The output filter's fifteen parts are not typed here: sim/filters.py chooses them and writes
build/filter_design.json, and filter_parts() reads that.
"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from board_info import LIB, FILTER

STOCK = "stock:"


def P(sym, fp, fp_src, lcsc, mpn, value, match, note="", consign=None):
    d = dict(sym=LIB + ":" + sym, fp=LIB + ":" + fp, fp_src=fp_src, lcsc=lcsc, mpn=mpn,
             value=value, match=match, note=note)
    if consign:
        d["consign"] = consign
    return d


QFN = STOCK + "Package_DFN_QFN"
SON = STOCK + "Package_SON"
SO = STOCK + "Package_SO"
SOT = STOCK + "Package_TO_SOT_SMD"

PARTS = {
    # --- the signal: clock, retiming, output chain ---------------------------------------------------------
    "LMX2572": P("LMX2572", "Texas_RHA0040B_VQFN-40-1EP_6x6mm_P0.5mm_EP4.15x4.15mm", QFN, "C2665711", "LMX2572RHAR", "LMX2572",
                 ["LMX2572RHAR"], "PLL with VCO, 3.2-6.4 GHz: 3.75 GHz for the flip-flops, 117.1875 MHz (SYSREF mode, 5 ps delay steps) for the GTP"),
    "ADCLK944": P("ADCLK944", "QFN-16-1EP_3x3mm_P0.5mm_EP1.675x1.675mm", QFN, "C514318", "ADCLK944BCPZ-R7", "ADCLK944",
                  ["ADCLK944BCPZ-R7"], "1:4 LVPECL clock fanout to 7 GHz, 50 fs added jitter: the 3.75 GHz clock to both flip-flops and a monitor"),
    "NB7V52M": P("NB7V52M", "QFN-16-1EP_3x3mm_P0.5mm_EP1.675x1.675mm", QFN, None, "NB7V52MMNTXG", "NB7V52M",
                 [], "10 GHz CML D flip-flop, 0.2 ps added jitter.  Rev B: 4 a board, 2 retiming the transmit lanes and 2 "
                 "sampling the GNSS front ends.  Consigned: NB7V52MMNTXG from Digi-Key (983 in stock, $16.84 at 10); JLCPCB's "
                 "shelf had only 24 of the NB7V52MMNHTBG (C603398, $26.15) on 2026-11-23 and no other stocked flip-flop is fast enough",
                 consign=dict(mpn="NB7V52MMNTXG", digikey="488-NB7V52MMNTXGCT-ND", mouser=None, lcsc=None, dk_unit=16.835,
                              seen="Digi-Key 983 at $16.835 (10-24; $21.06 for 1-9), its product page 2026-11-23",
                              jlc_unit=26.154, jlc_seen="JLCPCB 24 of NB7V52MMNHTBG (C603398) at $26.154 (10+), its parts API 2026-11-23")),
    "LTC6957_2": P("LTC6957-2", "MSOP-12_3x4.039mm_P0.65mm", SO, "C689886", "LTC6957IMS-2#TRPBF", "LTC6957-2",
                   ["LTC6957IMS-2"], "low-jitter clock squarer, sine or square in, LVDS out: the GPSDO's reference into the PLL"),
    "LMK1D1204": P("LMK1D1204", "VQFN-16-1EP_3x3mm_P0.5mm_EP1.68x1.68mm", QFN, "C2985730", "LMK1D1204RGTR", "LMK1D1204",
                   ["LMK1D1204RGTR"], "1:4 LVDS buffer with an enable: the GTP's reference clock and the fabric's clock, held off until VIO is good"),
    "ETC1-1-13": P("ETC1-1-13", "Balun_MACOM_ETC1-1-13", "gen", "C2834808", "ETC1-1-13TR", "ETC1-1-13",
                   ["ETC1-1-13TR"], "1:1 transmission-line balun 4.5-3000 MHz, 0.32 dB below 1 GHz: each flip-flop's pair to one 50 ohm line"),
    "LTC5582": P("LTC5582", "DFN-10-1EP_3x3mm_P0.5mm_EP1.65x2.38mm", QFN, "C688692", "LTC5582IDD#TRPBF", "LTC5582",
                 ["LTC5582IDD"], "RMS power detector 40 MHz-10 GHz, +-0.5 dB over temperature: each channel's level, logged by the pMCU"),
    "PE43711": P("PE43711", "QFN-24-1EP_4x4mm_P0.5mm_EP2.6x2.6mm", QFN, "C470929", "PE43711B-Z", "PE43711",
                 ["PE43711B-Z"], "digital step attenuator 9 kHz-6 GHz, 0-31.75 dB in 0.25 dB steps, serial mode; maximum attenuation at power-up"),
    "PGA-103": P("Amp_SOT89", "SOT-89-3", SOT, "C3008207", "PGA-103+", "PGA-103+ (DNP)",
                 ["PGA-103+"], "optional output amplifier, 50 MHz-4 GHz, 18 dB: fitted only for far-field flights (a 0 ohm bypasses it)"),
    "QTH020": P("SYZYGY_TXR2", "Samtec_QTH-020-01-F-D-DP-A", "gen", "C3654517", "QTH-020-01-F-D-DP-A-K-TR", "SYZYGY TXR-2",
                ["QTH-020-01-F-D-DP-A"], "SYZYGY transceiver pod connector (Samtec, 0.5 mm, differential-pair spacing), 5 mm mated height"),
    # --- power ----------------------------------------------------------------------------------------------------
    "TPS7A94": P("TPS7A94", "Texas_DSC0010J", SON, "C5220127", "TPS7A9401DSCR", "TPS7A9401",
                 ["TPS7A9401DSCR"], "1 A LDO, 0.46 uV rms noise: the PLL's, the RF chips' and the CML parts' rails (one part number for all three)"),
    "PTC1A5": P("Polyfuse", "Fuse_1206_3216Metric", STOCK + "Fuse", "C135341", "ASMD1206-150", "1.5A PTC",
                ["ASMD1206-150"], "resettable fuse, holds 1.5 A, trips at 3 A: the 5 V from the Brain-1 (2 A a pin) before the heaters and LDOs"),
    "FB600": P("Ferrite_Bead", "L_0603_1608Metric", STOCK + "Inductor_SMD", "C85833", "BLM18KG601SN1D", "600R@100MHz",
               ["BLM18KG601SN1D"], "ferrite bead, 1.3 A: the SYZYGY 3.3 V into the pod's digital rail"),
    # --- pMCU and logic ---------------------------------------------------------------------------------------------
    "STM32G071": P("STM32G071CBUx", "QFN-48-1EP_7x7mm_P0.5mm_EP5.6x5.6mm", QFN, "C529343", "STM32G071CBU6", "STM32G071CBU6",
                   ["STM32G071CBU6"], "Cortex-M0+ pMCU: SYZYGY DNA on I2C, the PLL and attenuators on SPI, three heater loops, every rail and detector on its ADC"),
    "TMP117": P("TMP117", "TMP117_WSON-6_2x2mm_P0.65mm_NoEP", "gen", "C699536", "TMP117AIDRVR", "TMP117",
                ["TMP117AIDRVR"], "+-0.1 C digital thermometer: three heater loops' sensors and one at the PLL"),
    "TLV9064": P("TLV9064", "TSSOP-14_4.4x5mm_P0.65mm", SO, "C779410", "TLV9064IPWR", "TLV9064",
                 ["TLV9064IPWR"], "quad rail-to-rail op amp on 5 V: the three heater current loops"),
    "BCP56": P("BCP56", "SOT-223-3_TabPin2", SOT, "C41375109", "BCP56-16", "BCP56-16",
               ["BCP56-16"], "NPN 1 A, 1.33 W, SOT-223: the heater groups' pass transistor until 2026-11-27 (now the BSP295)"),
    # 2026-11-27 (the coordinator's decision, docs/THERMAL.md 11): the heater groups' pass device, on the BCP56's footprint
    # (G D S where it had B C E), its gate driven from U501 on +5V_HEAT: no base current (hFE 25 at 0.6 A needed 24 mA)
    "BSP295": P("BSP295", "SOT-223-3_TabPin2", SOT, "C152410", "BSP295H6327", "BSP295",
                ["BSP295"], "N-MOSFET 60 V 1.8 A, SIPMOS (planar), logic level, SOT-223: each heater group's linear pass device "
                "(Vgs(th) 0.8-1.8 V, Rth(j-s) 25 K/W max; its heat lands in the zone too).  429 in stock (2026-12-01).  "
                "Kept after Schematic agent 2's study (build/sa2_item6/, 2026-12-01): at +5V_HEAT's real minimum on the "
                "drone, 4.67 V, its gate margin at 0.50 A is 0.67-1.08 V with nominal resistors (a refitted data-sheet "
                "stand-in in ngspice).  The drop-in if it cannot be had, or if the hot stacked-tolerance corner must be "
                "covered: BUK98150-55A/CUF, C458219 (6,223 in stock), the same SOT-223 pin order, 0.161 ohm at 4.5 V"),
    # (netlist rp15, the coordinator's ruling on S6's study, 2026-12-01) the heater groups' pass device from rp15: on the
    # drone the string's top sits at 4.58-4.59 V (+5V_HEAT's 4.67 V minimum less the trunk's 39 mohm,
    # build/pi/dc_ecp5_pwr7.json), where the worst BSP295 (VGS(th) and RDS(on) at their maxima, Tj 100-125 C) ran out of
    # headroom across the FET and fell 1.9-2.3 % short of 0.50 A.  This part delivers 0.500 A at every corner, with a
    # third of the on-resistance (161 mohm max at 4.5 V) and Rth(j-sp) 15 K/W against 25 (sim/spice/heater_headroom.py;
    # the pod's build/s6/heater/).  Pins 1 G, 2 D, 3 S, 4 (mounting base) D: the BSP295's on the same land
    # (datasheets/txt/BUK98150-55A_Nexperia_2014-03-19.txt, Table 2)
    "BUK98150": P("BUK98150", "SOT-223-3_TabPin2", SOT, "C458219", "BUK98150-55A/CUF", "BUK98150-55A",
                  ["BUK98150"], "N-MOSFET 55 V 5.5 A, TrenchMOS logic level, SC-73 (SOT-223): each heater group's linear pass "
                  "device (VGS(th) 1-2 V at 1 mA, RDS(on) 161 mohm max at 4.5 V, Rth(j-sp) 15 K/W); its heat lands in the zone"),
    "LVC1G08": P("74LVC1G08", "SOT-353_SC-70-5", SOT, "C7832", "SN74LVC1G08DCKR", "74LVC1G08",
                 ["SN74LVC1G08DCKR"], "AND of TX_EN (the FPGA) and the pMCU's enable, into the flip-flop's R-bar: with either low the flip-flop is held reset, its output silent"),
    "LVC1T45": P("74LVC1T45", "SOT-363_SC-70-6", SOT, "C9382", "SN74LVC1T45DCKR", "74LVC1T45",
                 ["SN74LVC1T45DCKR"], "level translator between VIO (1.65-5.5 V) and the pod's 3.3 V; outputs high-impedance with either supply off"),
    "LVC1G17": P("74LVC1G17", "SOT-353_SC-70-5", SOT, "C19829631", "SN74LVC1G17DCKR", "74LVC1G17",
                 ["SN74LVC1G17DCKR"], "Schmitt buffer on PPS IN"),
    "LED_R": P("LED", "LED_0603_1608Metric", STOCK + "LED_SMD", "C2286", "KT-0603R", "LED", ["KT-0603R"], "status LED (Basic)"),
    # --- connectors and holes ---------------------------------------------------------------------------------------
    "SMA": P("Conn_Coaxial", "SMA_BWSMA-KWE-Z001", "gen", "C496551", "BWSMA-KWE-Z001", "SMA",
             ["BWSMA-KWE-Z001"], "edge SMA jack (CostasLink's part: its launch was field-solved and its CPL rotation read in JLCPCB's viewer)"),
    "MMCX": P("Conn_Coaxial", "MMCX_BWMMCX-KE_Vertical", "gen", "C5137198", "BWMMCX-KE", "MMCX",
              ["BWMMCX-KE"], "monitor jack, 500 matings (CLAUDE_PCB.md section 9: every test point a jack, unpopulated in production)"),
    "ESD": P("D_TVS", "D_0402_1005Metric", STOCK + "Diode_SMD", "C19626254", "PESD0402V05", "ESD 0.05pF",
             ["PESD0402V05"], "0.05 pF bidirectional ESD diode at each SMA jack"),
    "TAGCONNECT": P("Conn_02x03_Odd_Even", "Tag-Connect_TC2030-IDC-NL_2x03_P1.27mm_Vertical", STOCK + "Connector", None, "",
                    "SWD", [], "Tag-Connect TC2030 pads for the pMCU's SWD: copper only, nothing fitted"),
    "HOLE": P("MountingHole_Pad", "MountingHole_3.2mm_M3_Pad_Via", STOCK + "MountingHole", None, "", "M3", [],
              "mounting hole, plated and grounded (the SYZYGY template's are): not a part"),
    "PE4259": P("PE4259", "SOT-363_SC-70-6", SOT, "C470892", "PE4259-63", "PE4259", ["PE4259"],
                "SPDT RF switch, 10 MHz-3 GHz: selects each channel's high-band or low-band filter"),
    "PE4259R": P("PE4259_R", "SOT-363_SC-70-6", SOT, "C470892", "PE4259-63", "PE4259", ["PE4259"],
                 "SPDT RF switch (drawn RF2 on top): its high band on RF2, controlled by BAND-bar"),
    "LVC2G14": P("74LVC2G14", "SOT-363_SC-70-6", SOT, "C37361", "SN74LVC2G14DCKR", "74LVC2G14", ["SN74LVC2G14DCKR"],
                 "dual Schmitt inverter on +2V5_CML: each channel's band select, BAND and BAND-bar at 2.5 V for its PE4259 pair"),
    "ADRF5040": P("ADRF5040", "QFN-24-1EP_4x4mm_P0.5mm_EP2.6x2.6mm", QFN, "C481900", "ADRF5040BCPZ-R7", "ADRF5040", ["ADRF5040"],
                  "SP4T band switch, 9 kHz-12 GHz, nonreflective: the incoming switch of each channel's filter bank"),
    "ADRF5040R": P("ADRF5040_R", "QFN-24-1EP_4x4mm_P0.5mm_EP2.6x2.6mm", QFN, "C481900", "ADRF5040BCPZ-R7", "ADRF5040", ["ADRF5040"],
                   "SP4T band switch (drawn RF1-RF4): the outgoing switch, which takes the inverse code"),
    "LM2776": P("LM2776", "SOT-23-6", SOT, "C69527", "LM2776DBVR", "LM2776", ["LM2776DBVR"],
                "-3.3 V for the band switches' VSS (inverting charge pump, 2 MHz)"),
    "INA3221": P("INA3221", "Texas_RGV0016A_VQFN-16-1EP_4x4mm_P0.65mm_EP2.1x2.1mm", QFN, "C181255", "INA3221AIRGVR", "INA3221",
                 ["INA3221AIRGVR"], "rail telemetry: three channels of shunt current and bus voltage on the sensors' I2C bus"),
    "TMP1075": P("TMP1075", "VSSOP-8_3x3mm_P0.65mm", STOCK + "Package_SO", "C2864807", "TMP1075DGKR", "TMP1075", ["TMP1075DGKR"],
                 "temperature telemetry (+-1 C max, 0.0625 C steps): the cold end, each filter bank, the far end"),
    "TP": P("TestPoint", "TestPoint_Pad_D1.5mm", STOCK + "TestPoint", None, "", "TP", [], "a test pad: not a part"),
    "HOLE_M2": P("MountingHole_Pad", "MountingHole_2.2mm_M2_Pad_Via", STOCK + "MountingHole", None, "", "M2", [],
                  "mounting hole, plated and grounded: not a part"),
    "PWR_FLAG": dict(sym=LIB + ":PWR_FLAG", fp="", fp_src=None, lcsc=None, mpn="", value="PWR_FLAG", match=[], note=""),
    # --- rev B (2026-11-23; docs/research/REVB_PARTS.md) -----------------------------------------------------------------
    "PE42540": P("PE42540", "pSemi_LGA-32_5x5mm_P0.5mm_EP3.08x3.08mm", "gen", None, "PE42540G-Z", "PE42540", [],
                 "SP4T band switch, 10 Hz-8 GHz, absorptive, no negative supply (VSS_EXT grounded): replaces the ADRF5040, 4 a board.  "
                 "+0.0010-0.0012 dB/C against the ADRF5040's +0.0017-0.0025 (sim/consigned_parts).  Consigned (JLCPCB C17553633: 0)",
                 consign=dict(digikey="1046-1167-1-ND", mouser=None, lcsc="C17553633", dk_unit=11.951,
                              seen="Digi-Key 310 at $11.951 (10-; $15.12 for 1-9), its search page 2026-11-23")),
    "ADL5904": P("ADL5904", "LFCSP-16-1EP_3x3mm_P0.5mm_EP1.6x1.6mm", STOCK + "Package_CSP", None, "ADL5904ACPZN-R7", "ADL5904", [],
                 "RMS detector DC-6 GHz, specified from 10 MHz, -30 to +15 dBm, 36.5 mV/dB: replaces the LTC5582; 4 a board (the outputs, "
                 "the reference, the 5 GHz clock: docs/TELEMETRY.md item 4; the pod's round-seven count, ported).  "
                 "Consigned (JLCPCB C206813: 2)",
                 consign=dict(digikey="505-ADL5904ACPZN-R7CT-ND", mouser=None, lcsc="C206813", dk_unit=6.58,
                              seen="Digi-Key 26,898 at $6.58 (10-; $8.49 for 1-9), its product page 2026-11-23")),
    "LTC6957_1": P("LTC6957-1", "MSOP-12_3x4.039mm_P0.65mm", SO, "C689884", "LTC6957IMS-1#TRPBF", "LTC6957-1", ["LTC6957IMS-1"],
                   "clock squarer with LVPECL outputs, 0.10-0.15 ps/C (the -2: up to 1.8): replaces the LTC6957-2, same pins.  OUT1+ "
                   "and OUT1- each need 150 ohm to GND; 100 nF in each leg; 100 ohm across OSCinP/M.  Discontinued: JLCPCB's 54 are the last"),
    "LFCG-360+": P("Filter2", "MiniCircuits_GE0805C_PL-429", "gen", "C29788849", "LFCG-360+", "LFCG-360+", ["LFCG-360+"],
                   "Mini-Circuits LTCC low-pass DC-360 MHz (3 dB 500 MHz): throw A's stop band (chain A-1), 2 a board.  JLCPCB had 28"),
    "LFCG-1200+": P("Filter2", "MiniCircuits_GE0805C_PL-429", "gen", "C2683448", "LFCG-1200+", "LFCG-1200+", ["LFCG-1200+"],
                    "Mini-Circuits LTCC low-pass DC-1200 MHz (3 dB 1470 MHz): throw B's stop band (chain B-1), 2 a board"),
    "LFCG-1800+": P("Filter2", "MiniCircuits_GE0805C_PL-429", "gen", "C4989717", "LFCG-1800+", "LFCG-1800+", ["LFCG-1800+"],
                    "Mini-Circuits LTCC low-pass DC-1800 MHz (3 dB 2030 MHz): throws C and D (chains C-7, D-7), 4 a board.  JLCPCB had 50"),
    "LFCV-1450+": P("Filter2", "MiniCircuits_JV1210C_PL-307", "gen", None, "LFCV-1450+", "LFCV-1450+", ["LFCV-1450+"],
                    "Mini-Circuits LTCC low-pass DC-1450 MHz (3 dB 1500 MHz; 30 dB at 1650, 59 at 2000, 21 at 3000): row D's top "
                    "edge for CHORD (chain D-7: two in row D), 4 a board.  Consigned (JLCPCB C4989879: 0)",
                    consign=dict(digikey="3157-LFCV-1450+CT-ND", mouser=None, lcsc="C4989879", dk_unit=7.81,
                                 seen="Digi-Key 4,902 at $7.81 (1; $7.49 at 50), its search page 2026-11-25, read through a "
                                      "summary: check before ordering.  Mini-Circuits direct about $6.25")),
    "N016MD9S": P("Filter2", "Knowles_DLI_N016MD9S_6.35x6.35mm", "gen", None, "N016MD9S", "N016MD9S", [],
                  "Knowles DLI ceramic notch at 1575 MHz (20 dB at 1570-1580): the GNSS stop in throws C and D, 3 a channel.  "
                  "Consigned; Digi-Key lists it at $170.48 (break 10, bulk, 16 weeks, none stocked)",
                  consign=dict(digikey="1761-N016MD9S-ND", mouser=None, lcsc=None, dk_unit=170.478,
                               seen="Digi-Key 0 at $170.478 (10; 16 weeks), its product page 2026-11-23")),
    "NOTCH_L2": P("Filter2", "Knowles_DLI_N012ME9S_8.89x7.62mm", "gen", None, "N012ME9S", "N012ME9S", [],
                  "NOT FITTED in rev B (the pattern's L2 notch protects the F9P).  Knowles DLI ceramic notch at 1227 MHz, 20 dB only "
                  "at 1222-1233 MHz, 8.89 x 7.62 mm; Digi-Key 1761-N012ME9S-ND $170.48 (10), 16 weeks"),
    "NOTCH_L5": P("Filter2", "Knowles_DLI_N016MD9S_6.35x6.35mm", "gen", None, "", "L5 notch", [],
                  "NOT FITTED in rev B.  No catalogue SMD L5 notch with data exists: custom order: Knowles DLI notch at 1176 MHz "
                  "(placeholder on the N016MD9S footprint; a lower-frequency part is likely larger)"),
    "B8666": P("B8666", "RF360_SMD1713-10P_1.7x1.3mm", "gen", None, "B39162B8666L210", "B8666", [],
               "RF360 SAW extractor, ANT to CELL with GNSS terminated in 49.9 ohm: the GNSS stop's absorptive half in throw C, "
               "2 a channel.  Consigned (JLCPCB C3283682: 0)",
               consign=dict(digikey="B39162B8666L210CT-ND", mouser=None, lcsc="C3283682", dk_unit=1.742,
                            seen="Digi-Key 120 at $1.742 (10-; $2.14 for 1-9), its search page 2026-11-23")),
    "SAFFB1G56AC0F0A": P("SAFFB1G56AC0F0A", "Murata_SAW_1109-5_1.1x0.9mm", "gen", "C910729", "SAFFB1G56AC0F0AR1X", "SAFFB1G56AC0F0A",
                         ["SAFFB1G56AC0F0AR1X"], "GNSS L1 SAW (1559-1606 MHz, 45-55 dB out of band): 4 a lane, 8 a board"),
    "BGA524N6": P("BGA524N6", "Infineon_PG-TSNP-6-10_0.7x1.1mm_0.7x1.1mm_P0.4mm", STOCK + "Package_LGA", "C6752883", "BGA524N6E6329XTSA1",
                  "BGA524N6", ["BGA524N6E6329XTSA1"], "GNSS LNA, 19.6 dB, 0.55 dB NF, 2.6 mA at 2.8 V, PON enable: 4 a lane, 8 a board.  "
                  "Second source MAX2659ELT+T (C28043): another footprint, not drawn"),
    "LP5907-2.8": P("LP5907MFX-2.8", "SOT-23-5", SOT, "C186700", "LP5907MFX-2.8/NOPB", "LP5907-2.8", ["LP5907MFX-2.8"],
                    "2.8 V LDO, 250 mA, 6.5 uV rms, +-2 %: +2V8_GNSS for the eight LNAs from +3V3"),
    "HD3SS3212": P("HD3SS3212", "Texas_RKS0020A_VQFN-20-1EP_2.5x4.5mm_P0.5mm_EP1x3mm", "gen", "C544517", "HD3SS3212IRKSR", "HD3SS3212",
                   ["HD3SS3212IRKSR"], "2:1 two-channel differential mux, 8 GHz, -40 to +85 C: RX0/RX1 from the loopback taps (B, SEL low) "
                   "or the GNSS samplers (C, SEL high)"),
    "SHIELD_GNSS": P("ShieldFrame", "Harwin_S03-15100300_Ring0.6mm", "gen", None, "S03-15100300R", "S03-15100300", [],
                     "Harwin shield can 15 x 10 x 3 mm (0.15 mm nickel silver), one a compartment, 4 a board: clipped by hand onto "
                     "six SHIELD_CLIPs after assembly, no solder.  Digi-Key 952-S03-15100300RCT-ND (102,690, $1.03 at 10, 2026-11-23)"),
    "SHIELD_CLIP": P("ShieldClip", "Harwin_S0911-46R", "gen", "C3308714", "S0911-46R", "S0911-46R", ["S0911-46R"],
                     "Harwin SMT shield clip for 0.15-0.20 mm walls: six per S03-15100300 can (gen/footprints.SHIELD['clips']), "
                     "24 a board.  JLCPCB had 328",
                     # (2026-12-25) JLCPCB has 13 free and two boards take 48: sent in with the other consigned parts, as the pod's
                     consign=dict(digikey="952-4312-1-ND", mouser=None, lcsc="C3308714", dk_unit=0.402,
                                  seen="Digi-Key 59,165 at $0.402 (25; $0.368 at 100), its product page 2026-12-24")),
    "UFL": P("UFL", "U.FL_Hirose_U.FL-R-SMT-1_Vertical", STOCK + "Connector_Coaxial", "C88374", "U.FL-R-SMT-1(80)", "U.FL",
             ["U.FL-R-SMT-1(80)"], "Hirose U.FL (IPEX MHF1) receptacle, 6 GHz: the GNSS inputs"),
    "GH2": P("GH2", "JST_GH_SM02B-GHS-TB_1x02-1MP_P1.25mm_Horizontal", STOCK + "Connector_JST", "C189893", "SM02B-GHS-TB(LF)(SN)", "GH-2",
             ["SM02B-GHS-TB"], "JST GH 2-pin side-entry header, latching: the ZED-F9P's TIMEPULSE (PPS) input.  JLCPCB had 628; the "
             "top-entry BM02B-GHS-TBT (C161690, 44,302) is the alternative"),
    # --- inductors that are not the filter's ----------------------------------------------------------------------
    "L330N": P("L", "L_0603_1608Metric", STOCK + "Inductor_SMD", "C162651", "LQW18ANR33G00D", "330nH", ["LQW18ANR33G"],
               "flip-flop output feed, stage 2 (sim/bias_lb.py): with 680 ohm across it"),
    "L10U": P("L", "L_Murata_LQH2MCNxxxx02_2.0x1.6mm", STOCK + "Inductor_SMD", "C91613", "LQH2MCN100K02L", "10uH", ["LQH2MCN100K02"],
              "flip-flop output feed, stage 3 (sim/bias_lb.py): with 680 ohm across it, to +2V5_CML"),
    "L100N": P("L", "L_0603_1608Metric", STOCK + "Inductor_SMD", "C98088", "LQW18ANR10G00D", "100nH",
               ["LQW18ANR10G00D"], "each flip-flop output's DC path to VCC: 188 ohm at 300 MHz, a few tenths of a pF above its self-resonance"),
}

def consigned():
    """Parts whose only source is a consignment: a `consign` entry and no LCSC code."""
    return {k: p for k, p in PARTS.items() if p.get("consign") and not p.get("lcsc")}


def fallback():
    """Parts bought from JLCPCB's shelf that have a distributor consignment to fall back on when the shelf is short."""
    return {k: p for k, p in PARTS.items() if p.get("consign") and p.get("lcsc")}


def stub_parts():
    """The printed open stubs of the stub section (gen/stubs5g.py, from build/stubs_5g.json: the 5 Gb/s retune):
    copper, not parts.  Each is a one-pad footprint whose pad is the stub (gen/footprints.stub), so the stub is part of
    the line's net."""
    import stubs5g as S5
    out = {}
    for k, f in enumerate(S5.STUB_F):
        out[S5.key(k)] = dict(sym=LIB + ":Stub", fp=LIB + ":" + S5.footprint(k), fp_src="gen", lcsc=None, mpn="",
                              value="%s GHz" % S5.stub_name(f), match=[],
                              note="open stub, %.2f mm of 50 ohm line: copper, not a part" % S5.STUB_LEN_MM[k])
    return out


# Passives that no calculation chooses (decoupling, pull-ups) and the ones sim/budget.py chooses; the latter are
# looked up by value in gen/levels.py, which asserts that the budget's number is what is fitted.
RES = {  # value: (LCSC, MPN, footprint, match, note)
    "0": ("C17168", "0402WGF0000TCE", "R_0402_1005Metric", ["0Ω", "0402"], "link (Basic)"),
    "22": ("C25092", "0402WGF220JTCE", "R_0402_1005Metric", ["22Ω", "0402"], "loopback tap (sim/budget.py R_TAP) (Basic)"),
    "20": ("C25089", "0402WGF200JTCE", "R_0402_1005Metric", ["20Ω", "0402"], "loopback tap (sim/bias_lb.py: 1.26 x the receiver's minimum at 10 MHz)"),
    "47": ("C25118", "0402WGF470JTCE", "R_0402_1005Metric", ["47Ω", "0402"], "the switches' -3.3 V filter (with 10 uF) (Preferred)"),
    "0.05 SNS": ("C42389461", "HoYH0805-3/4W-50mR-1%", "R_0805_2012Metric", ["50mΩ", "0805"], "rail current shunt: alloy, 1 %, 50 ppm/C, 0.75 W"),
    "0.02 SNS": ("C7420010", "FRM121WFR020TM", "R_1206_3216Metric", ["20mΩ", "1206"], "5 V input current shunt: 1 %, 50 ppm/C, 1 W"),
    "100 TF": ("C705627", "RT0402BRD07100RL", "R_0402_1005Metric", ["100Ω", "0402"], "the output's 10 dB pad until 2026-11-26 (now R 95.3 TF): thin film, 0.1 %, 25 ppm/C (sim/PARTS_STABILITY.md)"),
    "75 TF": ("C705639", "RT0402BRD0775RL", "R_0402_1005Metric", ["75Ω", "0402"], "the GNSS pads' series arm (the output's 10 dB pad until 2026-11-26): thin film, 0.1 %, 25 ppm/C"),
    "470 TF": ("C351698", "PTFR0402B470RN9", "R_0402_1005Metric", ["470Ω", "0402"], "detector tap, series: thin film, 0.1 %, 10 ppm/C"),
    "49.9 TF": ("C490832", "ERA2AEB49R9X", "R_0402_1005Metric", ["49.9Ω", "0402"], "detector tap, termination: thin film, 0.1 %, 25 ppm/C"),
    "680": ("C25130", "0402WGF6800TCE", "R_0402_1005Metric", ["680Ω", "0402"], "damper across each output-feed choke (sim/bias_lb.py)"),
    "49.9": ("C25120", "0402WGF499JTCE", "R_0402_1005Metric", ["49.9Ω", "0402"], "50 ohm terminations (Basic)"),
    "71.5": ("C2998146", "FRC0402F71R5TS", "R_0402_1005Metric", ["71.5Ω", "0402"], "the output's 10 dB pad, series arm (S2c's E96 pad, 2026-11-26; the 0402 thin film had 18 in stock)"),
    "95.3": ("C5154018", "FRC0402F95R3TS", "R_0402_1005Metric", ["95.3Ω", "0402"], "thick film 95.3 ohm (unused: the 10 dB pads' shunts are R 95.3 TF, thin film)"),
    "470": ("C25117", "0402WGF4700TCE", "R_0402_1005Metric", ["470Ω", "0402"], "detector tap (sim/budget.py R_DET) (Basic)"),
    "37.4": ("C5159685", "FRC0402F37R4TS", "R_0402_1005Metric", ["37.4Ω", "0402"], "REF IN's 6 dB pad, series arm"),
    "100": ("C25076", "0402WGF1000TCE", "R_0402_1005Metric", ["100Ω", "0402"], "LVDS terminations, LVPECL pull-downs (Basic)"),
    "150": ("C25082", "0402WGF1500TCE", "R_0402_1005Metric", ["150Ω", "0402"], "PLL loop filter R2, R3 (sim/pll_loop.py); REF IN's pad shunts; reset drive"),
    "1.2k": ("C25862", "0402WGF1201TCE", "R_0402_1005Metric", ["1.2kΩ", "0402"], "the flip-flops' R-bar divider (Preferred)"),
    "1k": ("C11702", "0402WGF1001TCE", "R_0402_1005Metric", ["1kΩ", "0402"], "(Basic)"),
    "2.7k": ("C25885", "0402WGF2701TCE", "R_0402_1005Metric", ["2.7kΩ", "0402"], "flip-flop termination bias divider"),
    "16.9k": ("C25858", "0402WGF1692TCE", "R_0402_1005Metric", ["16.9kΩ", "0402"], "TPS7A94 NR/SS: 150 uA x 16.9 k = 2.535 V"),
    "16.9k TF": ("C852560", "RT0402BRD0716K9L", "R_0402_1005Metric", ["16.9kΩ", "0402"],
                 "TPS7A94 NR/SS, rev B: thin film 0.1 %, 25 ppm/C (TI 8.1.10; sim/consigned_parts row 2)"),
    "22k TF": ("C326601", "RT0402BRD0722KL", "R_0402_1005Metric", ["22kΩ", "0402"],
               "TPS7A94 NR/SS, rev B: thin film 0.1 %, 25 ppm/C: 150 uA x 22 k = 3.30 V"),
    "95.3 TF": ("C284730", "ARG02FTC95R3", "R_0402_1005Metric", ["95.3Ω", "0402"],
                "the 10 dB pads' shunt arms: thin film 1 %, 25 ppm/C (GNSS: series R 75 TF, 10.29 dB, RL 45 dB; "
                "the output, from 2026-11-26: series R 71.5, 10.07 dB, RL 54 dB)"),
    "220 TF": ("C478868", "PTFR0402B220RP9", "R_0402_1005Metric", ["220Ω", "0402"],
               "ADL5904 detector tap, series: thin film 0.1 %, 25 ppm/C (sim/consigned_parts row 5: -18 dBm at the detector)"),
    "82.5 TF": ("C705640", "RT0402BRD0782R5L", "R_0402_1005Metric", ["82.5Ω", "0402"],
                "ADL5904 RFIN shunt (its data sheet's 50 ohm match): thin film 0.1 %"),
    "4.02": ("C270603", "0402WGF402KTCE", "R_0402_1005Metric", ["4.02Ω", "0402"], "ADL5904 DECL: 4.02 ohm in series with 100 nF"),
    "330": ("C25104", "0402WGF3300TCE", "R_0402_1005Metric", ["330Ω", "0402"], "GNSS injection (Basic)"),
    "1.8k": ("C25871", "0402WGF1801TCE", "R_0402_1005Metric", ["1.8kΩ", "0402"], "GNSS injection"),
    "2.2k": ("C25879", "0402WGF2201TCE", "R_0402_1005Metric", ["2.2kΩ", "0402"], "GNSS injection (Basic)"),
    "22k": ("C25768", "0402WGF2202TCE", "R_0402_1005Metric", ["22kΩ", "0402"], "TPS7A94 NR/SS: 150 uA x 22 k = 3.30 V (Basic)"),
    "4.7k": ("C25900", "0402WGF4701TCE", "R_0402_1005Metric", ["4.7kΩ", "0402"], "I2C pull-ups on the sensors' bus (Basic)"),
    "10k": ("C25744", "0402WGF1002TCE", "R_0402_1005Metric", ["10kΩ", "0402"], "pull-ups, dividers, R_GA's 1 % pull-up (Basic)"),
    "20k": ("C25765", "0402WGF2002TCE", "R_0402_1005Metric", ["20kΩ", "0402"], "rail-monitor dividers (Basic)"),
    "100k": ("C25741", "0402WGF1003TCE", "R_0402_1005Metric", ["100kΩ", "0402"], "(Basic)"),
    "1 1206": ("C17928", "1206W4F100KT5E", "R_1206_3216Metric", ["1Ω", "1206"], "heater current sense, 0.16 W at 0.4 A (Basic)"),
    "2 2512": ("C3013321", "FRC2512F2R00TS", "R_2512_6332Metric", ["2Ω", "2512"], "heater element, 1 W, 0.32 W each at 0.4 A"),
    # DroneChirp-ECP5 (2026-11-25, the coordinator's heater-power lever): 0.50 A full scale, 2.5 W a group (the default)
    # The sense resistor (approved 2026-11-27, both strings): a 0.75 W 1206, 0.25 W at 0.50 A, 0.36 W at 0.60 A; the 0.5 W
    # part's 70 C knee left it 0.44 W at 80 C
    "1 1206 0.75W": ("C844653", "CRCW12061R00FKEAHP", "R_1206_3216Metric", ["1Ω", "1206"],
                     "heater current sense, 0.25 W at 0.50 A (0.36 W at 0.60 A) in a 0.75 W 1206 (0.66 W at 80 C)"),
    "1.5 2512": ("C2934054", "FRC2512F1R50TS", "R_2512_6332Metric", ["1.5Ω", "2512"],
                 "heater element, 1 W, 0.38 W each at 0.50 A (the same family as the pod's 2 ohm)"),
    "6.04k": ("C25913", "0402WGF6041TCE", "R_0402_1005Metric", ["6.04kΩ", "0402"],
              "the heater set point's divider: 3.3 V of PWM -> 0.50 V full scale"),
    # (netlist rp15, the coordinator's rule on S6's headroom study, 2026-12-01: full scale = design x 3.3 / 3.0, both
    # boards) the divider's bottom resistor from rp15: 0.553 A full scale at 3.3 V (6.81 / 40.61), so 0.50 A is reached
    # with +3V3 down to 2.98 V; the firmware's HEATER_FS_MA_AT_3V3 is 553 and it caps each group at 0.50 A (FG2)
    "6.81k": ("C27175", "0402WGF6811TCE", "R_0402_1005Metric", ["6.81kΩ", "0402"],
              "the heater set point's divider: 3.3 V of PWM -> 0.553 V full scale (0.50 A down to +3V3 = 2.98 V; the firmware caps 0.50 A)"),
    # DRONECHIRP_HEATER=1r2 (opt-in, 2026-11-27, docs/STACK_8LAYER_PLAN.md 3 item 17): 0.60 A full scale, 3.0 W a group
    "1.2 2512": ("C2960682", "FRC2512F1R20TS", "R_2512_6332Metric", ["1.2Ω", "2512"],
                 "heater element, 1 W, 0.43 W each at 0.60 A (the 1.5 ohm's family, FOJAN FRC)"),
    "7.5k": ("C25918", "0402WGF7501TCE", "R_0402_1005Metric", ["7.5kΩ", "0402"],
             "the heater set point's divider: 3.3 V of PWM -> 0.599 V full scale"),
}
CAPS = {
    "10pF": ("C32949", "CL05C100JB5NNNC", "C_0402_1005Metric", ["10pF", "0402"], "C0G (Basic)"),
    "100pF": ("C1546", "0402CG101J500NT", "C_0402_1005Metric", ["100pF", "0402"], "C0G RF bypass (Basic)"),
    "33pF": ("C1562", "0402CG330J500NT", "C_0402_1005Metric", ["33pF", "0402"], "C0G: the GNSS L1 DC blocks (Basic)"),
    "0.3pF": ("C76909", "GJM1555C1HR30WB01D", "C_0402_1005Metric", ["0.3pF", "0402"],
              "C0G, Murata GJM high-Q, +-0.05 pF (W): the GNSS injection's shunt"),
    "330pF": ("C107006", "CC0402JRNPO9BN331", "C_0402_1005Metric", ["330pF", "0402", "NP0"], "PLL loop filter C1 (sim/pll_loop.py)"),
    "2.2nF C0G": ("C2987940", "GRM1555C1H222GA01D", "C_0402_1005Metric", ["2.2nF", "0402", "C0G"], "PLL loop filter C3 at Vtune (>= 1.5 nF, LMX2572 8.1.11)"),
    "100nF C0G": ("C170182", "1206N104J500CT", "C_1206_3216Metric", ["100nF", "1206", "NP0"], "PLL loop filter C2 (sim/pll_loop.py)"),
    "470nF": ("C471404", "GRM155R71C474KE01D", "C_0402_1005Metric", ["470nF", "0402"], "LMX2572 VbiasVCO (X7R, its data sheet)"),
    "1nF C0G": ("C237166", "0402N102J500CT", "C_0402_1005Metric", ["1nF", "0402", "NP0"], "RF DC block: C0G, stable"),
    "10nF C0G": ("C22400107", "GRM1555C1H103JE01D", "C_0402_1005Metric", ["10nF", "0402", "C0G"], "RF DC block to 10 MHz: C0G (sim/bias_lb.py)"),
    "10nF": ("C15195", "CL05B103KB5NNNC", "C_0402_1005Metric", ["10nF", "0402"], "(Basic)"),
    "100nF": ("C1525", "CL05B104KO5NNNC", "C_0402_1005Metric", ["100nF", "0402"], "decoupling; transceiver AC coupling (Basic)"),
    "1uF": ("C52923", "CL05A105KA5NQNC", "C_0402_1005Metric", ["1uF", "0402"], "decoupling (Basic)"),
    "2.2uF": ("C12530", "CL05A225MQ5NSNC", "C_0402_1005Metric", ["2.2uF", "0402"], "(Basic)"),
    "4.7uF": ("C19666", "CL10A475KO8NNNC", "C_0603_1608Metric", ["4.7uF", "0603"], "(Basic)"),
    "10uF": ("C96446", "CL10A106MA8NRNC", "C_0603_1608Metric", ["10uF", "0603"], "LDO in/out, 25 V (Basic)"),
    "22uF": ("C45783", "CL21A226MAQNNNE", "C_0805_2012Metric", ["22uF", "0805"], "5 V input bulk (Basic)"),
}

# inductors that no calculation chooses
IND = {
    "GNSS IN": ("C84404", "LQW15AN8N2G00D", "L_0402_1005Metric", ["LQW15AN8N2G00D"],
                "8.2 nH +-2 %, the BGA524N6's input match (Infineon data sheet Table 6: 8.2 nH 0402 Murata LQW)"),
}

for v, (code, mpn, fp, match, note) in IND.items():
    PARTS["L " + v] = P("L", fp, STOCK + "Inductor_SMD", code, mpn, "8.2nH", match, note)
for v, (code, mpn, fp, match, note) in RES.items():
    PARTS["R " + v] = P("R", fp, STOCK + "Resistor_SMD", code, mpn, v.split()[0], match, note)
for v, (code, mpn, fp, match, note) in CAPS.items():
    PARTS["C " + v] = P("C", fp, STOCK + "Capacitor_SMD", code, mpn, v.split()[0], match, note)


# JLCPCB codes swapped for another listing of the same MPN where the fitted one is short (the filters' JSON keep the code
# their fit chose): {code: (code used, why)}.  The pod's gen/parts.py (2026-11-25), ported: C77124's minimum order is
# 232 (tools/jlc_api: minPurchaseNum), so two parts a board bought 232
LCSC_ALT = {
    "C77124": ("C521747", "LQW18AN20NG00D (20 nH, 2 %), JLCPCB's other listing of the same part: 2290 in stock and no "
                          "minimum order, against C77124's 97 in stock and its 232-piece minimum"),
}


def filter_parts(path=FILTER, prefix="FILT", what="high-band filter %s (sim/filters.py)"):
    """A filter's parts as its script fitted them: keys "FILT C1" ... "FILT C12" from build/filter_design.json (the
    high band), "LBF ..." from build/filter_lb_design.json (the low band, sim/filters_lb.py).  Values print as the
    stocked value; tolerance letters as Murata's.  An element may name its package ("0603"); the default is 0402."""
    d = json.load(open(path))
    out = {}
    for e in d["fitted"]:
        kind = e["name"][0]
        unit = 1e9 if kind == "L" else 1e12
        v = e["value"] * unit
        val = ("%gnH" % round(v, 2) if v < 1000 else "%guH" % round(v / 1000, 3)) if kind == "L" else \
              ("%gpF" % round(v, 2) if v < 1000 else "%gnF" % round(v / 1000, 3))
        size = {"0402": "1005", "0603": "1608", "0805": "2012"}[e.get("package", "0402")]
        fp = "%s_%s_%sMetric" % (kind, e.get("package", "0402"), size)
        lib = STOCK + ("Inductor_SMD" if kind == "L" else "Capacitor_SMD")
        code, why = LCSC_ALT.get(e["lcsc"], (e["lcsc"], ""))
        out[prefix + " " + e["name"]] = P(kind, fp, lib, code, e["mpn"], val, [e["mpn"][:13]],
                                         (what % e["name"]) + ", tolerance %s" % e["tol"] + ("; " + why if why else ""))
    return out


# the filter bank's values: the refit through the as-laid board (sim/refit_layout.py) once it exists, else the lumped
# design (sim/filters_bank.py).  Same format; "ladder" (the topology) is the same in both
FILTER_BANK = os.path.join(os.path.dirname(FILTER), "filter_bank_layout.json")
if not os.path.exists(FILTER_BANK):
    FILTER_BANK = os.path.join(os.path.dirname(FILTER), "filter_bank.json")
BANK_PREFIX = {"hb": "FILT", "lb": "LBF", "lband": "LBD", "bb": "BBF"}
FILTER_LB = os.path.join(os.path.dirname(FILTER), "filter_lb_design.json")
if os.path.exists(FILTER):
    PARTS.update(filter_parts())
if os.path.exists(FILTER_LB):
    PARTS.update(filter_parts(FILTER_LB, "LBF", "low-band filter %s (sim/filters_lb.py)"))
if os.path.exists(FILTER_BANK):
    import tempfile
    import stubs5g as _S5                              # the stub section's series inductors: the 5 Gb/s retune
    _tmp = os.path.join(tempfile.gettempdir(), "dctx_stubs_%d.json" % os.getpid())
    json.dump({"fitted": _S5.fitted()}, open(_tmp, "w"))
    PARTS.update(filter_parts(_tmp, "STBL", "stub section inductor %s (sim/stubs_5g.py, build/stubs_5g.json)"))
    os.remove(_tmp)
    _bank = json.load(open(FILTER_BANK)).get("bands", {})
    _keys = {"hb": "hband", "lb": "lowband", "lband": "lband", "bb": "broad"}
    for _key, _pre in BANK_PREFIX.items():
        _key = _keys[_key]
        if _key in _bank:
            _tmp = os.path.join(tempfile.gettempdir(), "dctx_bank_%s_%d.json" % (_key, os.getpid()))
            json.dump(_bank[_key], open(_tmp, "w"))
            PARTS.update(filter_parts(_tmp, _pre, "%s filter %%s (sim/filters_bank.py)" % _key))
            os.remove(_tmp)
PARTS.update(stub_parts())

# rev B: rows A-D's LC parts (build/filter_rows_revb.json, tools/make_rows_revb.py; gen/levels.row_items):
# keys "R<row><section> <element>", e.g. "RA1 C1", "RB2 L3"
FILTER_ROWS = os.path.join(os.path.dirname(FILTER), "filter_rows_revb.json")
if os.path.exists(FILTER_ROWS):
    import tempfile
    for _row, _d in json.load(open(FILTER_ROWS))["rows"].items():
        _k = 0
        for _part in _d["chain"]:
            if _part["kind"] != "lc":
                continue
            _k += 1
            _tmp = os.path.join(tempfile.gettempdir(), "dctx_row_%s%d_%d.json" % (_row, _k, os.getpid()))
            json.dump({"fitted": _part["fitted"]}, open(_tmp, "w"))
            PARTS.update(filter_parts(_tmp, "R%s%d" % (_row, _k), "row %s %s %%s (sim/integrated_filters)" % (_row, _part["section"])))
            os.remove(_tmp)


# ---- DroneChirp-ECP5's own parts (gen/parts_board.py) ----------------------------------------------------------------
import parts_board as _PB
for _k, _v in _PB.PARTS.items():
    assert _k not in PARTS, "part %s defined twice" % _k
    PARTS[_k] = _v
for _v, (_code, _mpn, _fp, _match, _note) in _PB.RES.items():
    assert "R " + _v not in PARTS, _v
    PARTS["R " + _v] = P("R", _fp, STOCK + "Resistor_SMD", _code, _mpn, _v.split()[0], _match, _note)
for _v, (_code, _mpn, _fp, _match, _note) in _PB.CAPS.items():
    assert "C " + _v not in PARTS, _v
    PARTS["C " + _v] = P("C", _fp, STOCK + "Capacitor_SMD", _code, _mpn, _v.split()[0], _match, _note)

# (2026-12-24) What the ORDER takes in place of the netlist's part: {the netlist's MPN: (JLCPCB code, MPN ordered, why)}.
# The schematic, the netlist and the board stay rp18's; mfg/make_release.py, mfg/cost_estimate.py and mfg/fab_notes.py write
# these on the BOM instead.  Same pads, same function.  The next netlist revision takes them into PARTS.  Stock of 17:52.
BOM_SWAP = {
    "NB7V52MMNTXG": ("C603398", "NB7V52MMNHTBG", "the same chip in the same QFN-16 on a reel of 100 instead of 3000: on JLCPCB's "
                     "shelf (17; this board takes 5, the pod's order may take them first), so not consigned"),
    "PE42540G-Z": ("C17553633", "PE42540G-Z", "the same part: on JLCPCB's shelf again (27; this board takes 5), so not consigned"),
    "GRM1555C1H821GA01D": ("C913510", "GRM1555C1H821FA01D", "the same Murata 820 pF C0G 50 V 0402 at 1 % instead of 2 % (2,154)"),
    "GJM1555C1H4R6WB01D": ("C1855288", "CQ0402BRNPO9BN4R6", "4.6 pF NP0 50 V 0402, YAGEO's high-Q CQ series, +-0.1 pF instead of "
                           "+-0.05 (the pod's choice for the same place in the same filter)"),
    "RT0402BRD0775RL": ("C705653", "RT0402BRE0775RL", "the same YAGEO thin film 75 ohm 0.1 % 0402 at 50 ppm/C instead of 25"),
    "LQW15AN2N4B80D": ("C412266", "LQW15AN2N4G80D", "the same Murata winding, 2.4 nH +-2 % instead of +-0.1 nH (4,991)"),
    # (2026-12-25) JLCPCB's shelf count says these are there, others' orders have taken them (canPresaleNumber below 0;
    # tools/jlc_api.free_stock).  The pod's choices (its gen/parts.py, 2026-12-24), so that both boards carry the same parts.
    "RT0402BRD0716K9L": ("C2693057", "PTFR0402B16K9N9", "RESI thin film 16.9 kohm 0.1 % 0402 at 10 ppm/C instead of 25; 60 mW, "
                         "and these carry under 1"),
    "RT0402BRD0722KL": ("C478869", "PTFR0402B22K0P9", "RESI thin film 22 kohm 0.1 % 0402 at 25 ppm/C; 60 mW, and these carry 0.5"),
}
_TCA9511A = ("C1855780", "TCA9511ADGKR", "TCA9511A", "TI's hot-swap I2C buffer without a stuck-bus recovery, in place of the "
             "TCA4307, of which JLCPCB has sold more than it has: the same VSSOP-8, pins, 2.3-5.5 V, enable and undervoltage "
             "levels, 1 V precharge, 60 mV offset and 400 kHz; if an F9P holds SDA low, the FPGA has to clock SCL "
             "nine times (its I2C master for these ports is not written yet) or the F9P is power-cycled")
# The same by reference, where one value changes and its neighbours of the same part do not: {ref: (JLCPCB code, MPN, value, why)}
_CFG = ("C25104", "0402WGF3300TCE", "330", "a configuration pin of the ECP5 that is to read low wants less than 500 ohm to ground "
        "(Lattice TN-02039, 4.6.1); rp18 has 1 k, which passed every check of logic levels")
BOM_SWAP_REF = {"R1002": _CFG, "R1003": _CFG, "U1506": _TCA9511A, "U1507": _TCA9511A}
# What is done about a line of the BOM that JLCPCB is short of and that is not consigned (mfg/stock_check.py; a short line
# with no entry stops the release): {JLCPCB code: what}
STOCK_PLAN = {}
# Every configuration strap, the net it is tied to and the most its resistor may be, in ohm (Lattice TN-02039, 4.6.1)
STRAPS = {"CFG0": ("GND", 500), "CFG1": ("+3V3", 4700), "CFG2": ("GND", 500)}
