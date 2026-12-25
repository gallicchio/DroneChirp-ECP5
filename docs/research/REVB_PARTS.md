# Rev B parts: pins, footprints, sourcing

2026-11-23. The parts added to `gen/parts.py` for DroneChirp-TXR rev B, with the symbol pin names the schematic uses.

- Pin tables: `gen/pintables.py`.
- Symbols: `gen/symbols.py`.
- Generated footprints: `gen/footprints.py`.
- Pin-audit tables: `tools/pin_audit_config.py`.
- Footprint renders: `docs/images/parts_revb/` (its README names each file).

`python3 gen/library.py` builds them all: 64 symbols, 58 footprints, exit 0.

Stock and prices are from 2026-11-23:
- JLCPCB through `tools/jlc_api.py`;
- Digi-Key from its own product or search pages.

Data sheets are in the git-ignored `datasheets/`:
- `consigned/`, `revb/` and `notch_parts/` hold the PDFs;
- `txt/` holds their text.

## 1. Symbol pin names (use these exactly)

Pin numbers are the footprint's pad numbers. "x n" means n pins of that name; join them all.

| PARTS key | symbol | pin name: pad number(s) |
|---|---|---|
| `PE42540` | `PE42540` | RFC: 13; RF1: 18; RF2: 7; RF3: 23; RF4: 2; V1: 29; V2: 30; VDD: 27; VSS_EXT: 31; GND x 24: 1, 3, 4, 5, 6, 8, 9, 10, 11, 12, 14, 15, 16, 17, 19, 20, 21, 22, 24, 25, 26, 28, 32, EP |
| `ADL5904` | `ADL5904` | RFIN: 1; VIN-: 16; RST: 15; ENBL: 14; VPOS x 2: 5, 7; VRMS: 10; VCAL: 3; Q: 12; Q_N: 13; DECL: 4; CRMS: 9; GND: 11; EPAD: EP; DNC x 3: 2, 6, 8 (leave open) |
| `LTC6957_1` | `LTC6957-1` | FILTA: 1; V+: 2; IN+: 3; IN-: 4; GND: 5; FILTB: 6; SD2: 7; OUT2+: 8; OUT2-: 9; OUT1-: 10; OUT1+: 11; SD1: 12 (the LTC6957-2's) |
| `LFCG-360+`, `LFCG-1200+`, `LFCG-1800+` | `Filter2` | IN: 1; OUT: 2; GND: 3 (the footprint numbers all six ground pads 3) |
| `LFCV-1450+` | `Filter2` | IN: 1 (data sheet pad 1); OUT: 2 (pad 3); GND: 3 (pads 2 and 4, and the footprint's ground copper and vias) |
| `N016MD9S` | `Filter2` | IN: 1; OUT: 2; GND: 3 |
| `NOTCH_L2` | `Filter2` | IN: 1; OUT: 2; GND: 3 (not fitted in rev B) |
| `NOTCH_L5` | `Filter2` | IN: 1; OUT: 2; GND: 3 (not fitted in rev B) |
| `B8666` | `B8666` | ANT: 1; CELL: 9; GNSS: 4 (RF360's "BeiDou/GPS/Glonass" port); GND: 2 (all seven ground pads numbered 2). ANT and CELL sit on one row of the symbol |
| `SAFFB1G56AC0F0A` | `SAFFB1G56AC0F0A` | IN: 1; OUT: 4 (Murata calls both "unbalanced port"); GND x 3: 2, 3, 5 |
| `BGA524N6` | `BGA524N6` | AI: 5 (input); AO: 3 (output); VCC: 2; PON: 6; GND x 2: 1, 4 |
| `LP5907-2.8` | `LP5907MFX-2.8` (KiCad's) | IN: 1; GND: 2; EN: 3; NC: 4; OUT: 5 |
| `HD3SS3212` | `HD3SS3212` | port A (common): A0p 3, A0n 4, A1p 7, A1n 8. Port B (SEL low): B0p 19, B0n 18, B1p 17, B1n 16. Port C (SEL high): C0p 15, C0n 14, C1p 13, C1n 12. SEL: 9; OEn: 2 (active low); VCC: 6; RSVD1: 1; RSVD2: 10 (open or VCC); GND x 4: 5, 11, 20, EP |
| `SHIELD_GNSS` | `ShieldFrame` | GND: 1 (the can's ground ring) |
| `SHIELD_CLIP` | `ShieldClip` | GND: 1 |
| `UFL` | `UFL` | SIG: 1; GND: 2 |
| `GH2` | `GH2` | SIG: 1; GND: 2; MP: MP (the two mounting pads; tie to GND) |
| `NB7V52M` | `NB7V52M` | unchanged |
| `R 22k TF`, `R 16.9k TF`, `R 95.3 TF`, `R 220 TF`, `R 82.5 TF`, `R 4.02`, `R 330`, `R 1.8k`, `R 2.2k` | `R` | 1, 2 |
| `C 33pF`, `C 0.3pF` | `C` | 1, 2 |
| `L GNSS IN` | `L` | 1, 2 |

## 2. The parts

| part | PARTS key | package, size | supply | control | sourcing (2026-11-23) | role, per board |
|---|---|---|---|---|---|---|
| pSemi PE42540G-Z, SP4T 10 Hz-8 GHz, absorptive | `PE42540` | LGA-32 5 x 5 x 0.94 mm, 0.5 mm pitch, EP 3.08 mm | VDD 3.0-3.55 V (+3V3), 90 µA typ; no negative supply: VSS_EXT to GND | V1, V2 CMOS, VIH 1.2 V to VDD, VIL 0-0.4 V; 0 0 RF1, 1 0 RF2, 0 1 RF3, 1 1 RF4 | bought at JLCPCB since 2026-12-24 (C17553633: 27 in stock; it was consigned: Digi-Key 1046-1167-1-ND, $11.95 at 10) | band switches, 4 (replace ADRF5040; the LM2776 -3.3 V goes) |
| ADI ADL5904ACPZN-R7, RMS detector DC-6 GHz | `ADL5904` | LFCSP-16 3 x 3 mm (CP-16-22), EP 1.6 mm | VPOS 3.15-3.45 V, 3.5 mA: +3V3_RF | ENBL 2 V-VPOS on (tie to VPOS); VIN- to VPOS disables the comparator; RST low | **consigned**: Digi-Key 505-ADL5904ACPZN-R7CT-ND, 25,049, $6.58 at 10 ($8.49). JLCPCB C206813: 2 | channel detectors, 2 (replace LTC5582) |
| ADI LTC6957IMS-1#TRPBF, clock squarer, LVPECL | `LTC6957_1` | MSOP-12, the LTC6957-2's footprint | V+ 3.15-3.45 V: +3V3_RF | SD1 low (OUT1 on), SD2 high (OUT2 off), FILTA/FILTB as now | JLCPCB C689884, 54, $22.02. Discontinued: the last stock | reference squarer, 1 (replaces LTC6957-2) |
| Mini-Circuits LFCG-360+ | `LFCG-360+` | GE0805C-2, 2.00 x 1.25 x 0.95 mm, 8 pads | - | - | JLCPCB C29788849, 28, $5.40 at 10 | throw A stop band, 2 |
| Mini-Circuits LFCG-1200+ | `LFCG-1200+` | as above | - | - | JLCPCB C2683448, 418, $4.16 | throw B, 2 |
| Mini-Circuits LFCG-1800+ | `LFCG-1800+` | as above | - | - | JLCPCB C4989717, 50, $3.54 | throws C and D, 4 |
| Mini-Circuits LFCV-1450+, LTCC low-pass DC-1450 MHz (2026-11-25, row D: chain D-6) | `LFCV-1450+` | JV1210C, 3.20 x 2.49 x 1.50 mm (.126 x .098 x .059 in), 4 pads: RF at the ends, ground along the long sides | - | - | **consigned**: **Digi-Key 4,902 at $7.81** (1; $7.49 at 50), 3157-LFCV-1450+CT-ND (its search page, 2026-12-24); Mini-Circuits direct about $6.25. JLCPCB C4989879: 0 | row D's top edge for CHORD, ahead of its LFCG-1800+, 2 |
| Knowles DLI N016MD9S, 1575 MHz notch | `N016MD9S` | 6.35 x 6.35 x 2.54 mm max | - | - | **consigned**: Digi-Key 1761-N016MD9S-ND, **$170.48** (break 10, bulk), 16 weeks, none in stock | GNSS stop in C (1 a channel) and D (2): 6 |
| RF360 B39162B8666L210, SAW extractor | `B8666` | 1.7 x 1.3 x 0.5 mm, 10 pads | - | - | **consigned**: Digi-Key B39162B8666L210CT-ND, 108, $1.74 at 10 ($2.14). JLCPCB C3283682: 0 | GNSS stop in C, 2 a channel: 4 |
| Knowles DLI N012ME9S, 1227 MHz notch | `NOTCH_L2` | 8.89 x 7.62 x 2.62 mm max | - | - | Digi-Key 1761-N012ME9S-ND $170.48 (10); -TTR $100.25 (100); 16 weeks | **not fitted** |
| (custom) L5 notch | `NOTCH_L5` | N016MD9S footprint as a placeholder | - | - | custom order: Knowles DLI notch at 1176 MHz | **not fitted** |
| Murata SAFFB1G56AC0F0AR1X, GNSS L1 SAW | `SAFFB1G56AC0F0A` | 1.1 x 0.9 x 0.5 mm, 5 pads | - | - | JLCPCB C910729, 9,115, $0.245 | front end, 4 a lane: 8 |
| Infineon BGA524N6E6329XTSA1, GNSS LNA | `BGA524N6` | TSNP-6, 0.7 x 1.1 x 0.375 mm | VCC 1.5-3.3 V, 2.6 mA at 2.8 V: +2V8_GNSS | PON 1.0 V-VCC on, 0-0.4 V off; abs max VCC + 0.3 V | JLCPCB C6752883, 10,903, $0.60 at 10 | front end, 4 a lane: 8 |
| (second source) ADI MAX2659ELT+T | none | DFN-6 1 x 1.5 mm, another footprint | 1.6-3.6 V | SHDN | JLCPCB C28043, 15,523, $1.09 | not drawn |
| TI LP5907MFX-2.8/NOPB | `LP5907-2.8` | SOT-23-5 | IN 2.2-5.5 V (+3V3); OUT 2.8 V +-2 % = 2.744-2.856 V, 250 mA | EN 0-5.5 V at any VIN, 1 Mohm pull-down | JLCPCB C186700, 3,464, $0.33 | +2V8_GNSS for the LNAs, 1 |
| ASMD1206-200 resettable fuse (PTC), holds 2 A, trips at 3.5 A (2026-11-25) | `PTC2A` | 1206, `Fuse_1206_3216Metric` (unchanged) | +5V_SZG to +5V, 15-80 mohm | - | JLCPCB C135342, 34,668, $0.065 | F401: the 5 V input. Replaces the ASMD1206-150 (holds 1.5 A), under rev B's 1.78 A with the heaters at their 7.2 W cap (sim/budget.py); 1.78 A is also under SYZYGY's 2 A a rail a pod: 1 |
| TI HD3SS3212IRKSR, 2:1 two-channel mux, 8 GHz | `HD3SS3212` | VQFN-20 2.5 x 4.5 mm (RKS0020A), thermal pad 1 x 3 mm | VCC 2.7-3.6 V (+3V3), 0.6 mA | SEL low A-B, high A-C (VIH 1.7 V); OEn low = on | JLCPCB C544517 (the -40 to +85 C grade), 4,158, $1.55 | RX0/RX1 mux, 1 |
| Harwin S03-15100300R shield can | `SHIELD_GNSS` | 15 x 10 x 3 mm (wall centrelines; 15.15 x 10.15 x 3.15 outside), 0.15 mm nickel silver | - | - | Digi-Key 952-S03-15100300RCT-ND, 102,690, $1.03 at 10; clipped on by hand, not soldered | one a compartment: 4 |
| Harwin S0911-46R SMT shield clip | `SHIELD_CLIP` | 2.30 x 1.20 mm land, 2.0 mm tall | - | - | JLCPCB C3308714, 328, $0.44 | 6 a can: 24 |
| Hirose U.FL-R-SMT-1(80) | `UFL` | KiCad's U.FL_Hirose_U.FL-R-SMT-1_Vertical | - | - | JLCPCB C88374, 265,569, $0.10 | GNSS inputs, 2 until round seven; none since Prompt 45: the GNSS inputs are edge SMAs (BWSMA-KWE-Z001), the test points MMCX |
| JST SM02B-GHS-TB(LF)(SN), GH 2-pin side entry | `GH2` | KiCad's JST_GH_SM02B-GHS-TB_1x02-1MP | - | - | JLCPCB C189893, 628, $0.43. Top entry: BM02B-GHS-TBT C161690, 44,302 | the ZED-F9P's PPS input, 1 |
| onsemi NB7V52MMNTXG | `NB7V52M` | QFN-16 3 x 3 mm, unchanged | +2V5_CML | unchanged | bought at JLCPCB since 2026-12-24 as NB7V52MMNHTBG, the same chip and package on a reel of 100 (C603398: 17 in stock); it was consigned: Digi-Key 488-NB7V52MMNTXGCT-ND, $16.84 at 10 | 4: 2 transmit, 2 GNSS samplers |
| thin-film NR/SS, 22.0 k | `R 22k TF` | 0402 RT0402BRD0722KL, 0.1 %, 25 ppm/C | - | - | JLCPCB C326601, 34,001, $0.027 | U404, U405 (+3V3_PLL, +3V3_RF): 2 |
| thin-film NR/SS, 16.9 k | `R 16.9k TF` | 0402 RT0402BRD0716K9L, 0.1 %, 25 ppm/C | - | - | JLCPCB C852560, 5,389, $0.028 | U406 (+2V5_CML): 1 |
| 10 dB pi-pad shunt arms | `R 95.3 TF` | 0402 ARG02FTC95R3, 1 %, 25 ppm/C | - | - | JLCPCB C284730, 7,236, $0.006 | 2 a lane: 4 |
| 10 dB pi-pad series arm | `R 75 TF` (exists) | 0402 RT0402BRD0775RL, 0.1 % | - | - | JLCPCB C705639, 7,723 | 1 a lane: 2 |
| ADL5904 tap, series | `R 220 TF` | 0402 PTFR0402B220RP9, 0.1 %, 25 ppm/C | - | - | JLCPCB C478868, 44,676, $0.054 | 2 |
| ADL5904 RFIN shunt (its data sheet's match) | `R 82.5 TF` | 0402 RT0402BRD0782R5L, 0.1 % | - | - | JLCPCB C705640, 158, $0.020 | if used: 2 |
| ADL5904 DECL series | `R 4.02` | 0402 0402WGF402KTCE, 1 % | - | - | JLCPCB C270603, 2,228 | 2 |
| injection | `R 330`, `R 1.8k`, `R 2.2k` | 0402, 1 % | - | - | C25104 (Basic), C25871, C25879 (Basic) | per the GNSS sheet |
| L1 DC blocks | `C 33pF` | 0402 C0G 5 % | - | - | JLCPCB C1562 (Basic) | per the GNSS sheet |
| injection shunt | `C 0.3pF` | 0402 Murata GJM1555C1HR30WB01D, C0G, +-0.05 pF | - | - | JLCPCB C76909, 140,198, $0.038 | per the GNSS sheet |
| BGA524N6 input match, 8.2 nH | `L GNSS IN` | 0402 Murata LQW15AN8N2G00D, +-2 % | - | - | JLCPCB C84404, 40,783, $0.062 | 8 |

Not added:
- "R 71.5 TF": the only 0402 thin-film part (ARG02FTC71R5, C284673) had 18 in stock. The pad uses "R 75 TF" instead.
  - 95.3 / 75 / 95.3 ohm gives 10.29 dB with 45 dB of return loss.
  - The exact pad is 96.25 / 71.15 ohm.
  - For a 17 dB pad (a 35 dB antenna) the values would be 66.5 / 174 ohm.

## 3. What each part needs on the sheet

**PE42540.**
- **Control logic.** It uses the ADRF5040's truth table, but its throws sit two to a side. RF4 (pin 2) and RF2 (pin 7) are on the pin-1 side, RF3 (23) and RF1 (18) on the opposite side, RFC (13) between them, and the controls (27-31) opposite RFC.
- **The switch pair.** In the planned pair (incoming switch turned 180 degrees with RFC up, outgoing switch not turned), the rows join without crossing as RF1 to RF2 and RF3 to RF4. So invert V1 only and share V2. The ADRF5040 pair inverted both bits.
- **Supply.**
  - VDD's maximum is 3.55 V, so +3V3 (3.117-3.465 V) is fine.
  - VIH is 1.2 V: 1.8 V logic drives it.
  - The data sheet states no sequencing rule. Its control maximum is VDD, so keep V1 and V2 on VDD's rail, as now.
- **VSS_EXT to GND** runs its internal negative generator. That costs:
  - -159 dBm/Hz of spurious output, typical;
  - a 25 kHz maximum switching rate;
  - settling to 0.05 dB in 14-45 µs.
- At most 20 dBm into a terminated port.
- RF pins must be DC-blocked or at 0 V.

**ADL5904.**
- **Input range: -30 to +15 dBm (+-1 dB, three-point calibration).** It does not reach down like the LTC5582 (-57 dBm). This is why the tap goes from 470 to 220 ohm.
- **Output: VRMS is linear in dB.**
  - 36.5 mV/dB from -25 to -10 dBm; 35.3 mV/dB from -10 to +10 dBm.
  - The intercept is -35.2 dBm.
  - VRMS is 0.54 V at -20 dBm and 1.63 V at +10 dBm: about 0.19 V at -30 dBm and 1.8 V at +15 dBm.
- **RFIN is DC-coupled and unmatched.** The data sheet's 50 ohm match is an 82.5 ohm shunt with 0.47 µF coupling (the abs max of 25 dBm assumes it).
- **Other pins:**
  - DECL: 4.02 ohm in series with 100 nF to ground.
  - CRMS: a capacitor between DECL and CRMS (data sheet: 10 nF).
  - ENBL must not exceed VPOS: tie it to VPOS.
  - VIN- to VPOS turns the comparator off; RST low; Q and Q_N open.
- **Supply.** Table 1 gives VPOS 3.15-3.45 V, but the pin table says 3.3 V +-10 %. Use the stricter, so put it on +3V3_RF, not +3V3 (up to 3.465 V).

**LTC6957-1 into the LMX2572.**
- The LVPECL outputs have no internal pull-down: "the user must provide both termination and biasing external to the device".
- Recommended (AC-coupled):
  - **150 ohm from OUT1+ to GND and from OUT1- to GND**, at the LTC6957 (`R 150`, C25082);
  - **100 nF in series in each leg** (as now);
  - **100 ohm across OSCinP/OSCinM** at the PLL (the existing R106), with IPBUF_TYPE = 0 and IPBUF_TERM = 0.
- **Levels.** Each leg carries about 12.7 mA at its 1.9 V common mode. Each leg swings about 0.8 V p-p (VOD +-660 to +-965 mV), inside the LMX2572's 0.15-1 V per leg.
- **OUT2.** With SD2 high it is off; leave OUT2+/- open (no pull-downs), so nothing flows.
- **Supply current** rises from the -2's 26 mA to about 15 mA plus 25 mA in the pull-downs.

**BGA524N6.**
- **PON's abs max is VCC + 0.3 V, with VCC off included.** S_GNSS_EN (3.3 V, from VIO) must not drive PON on a 2.8 V LNA. Either:
  - put S_GNSS_EN on the LP5907's EN (0-5.5 V at any VIN) and tie each PON to +2V8_GNSS (LDO start-up is about 100 µs, not 5 µs); or
  - buffer it with a 74LVC1G on +2V8_GNSS.
- **AI's abs max is 0.9 V.** A SAW in front, or the 33 pF block, keeps DC off it.
- The one external part is the 8.2 nH series inductor at AI (`L GNSS IN`).

**HD3SS3212.**
- Port A is the common side, to RX0/RX1.
- With S_RX_SEL on SEL and its 10 k pull-down:
  - SEL low connects A to B: the loopback taps go on B;
  - SEL high connects A to C: the samplers go on C.
- OEn to GND.
- High-speed pins: -0.5 to 2.5 V abs max and 1.8 Vpp differential, so AC-couple both sides. An unselected port is pulled down through 20 kohm.

**LP5907-2.8.** 1 µF on IN and OUT.

**SAFFB1G56AC0F0A.** 3 V DC maximum between terminals; 50 ohm, no matching.

**B8666.**
- Terminate GNSS in 49.9 ohm.
- The data sheet specifies ANT-CELL loss at 699-960 MHz and 1427-2690 MHz. Its rejection at GNSS is not specified.

**Shield.**
- JLCPCB places and reflows the six S0911-46R clips per can. The S03-15100300 can is clipped on by hand after assembly, with no solder.
- The can is 3.15 mm tall over the board: the cover must clear it.

## 4. Footprints and pad positions

Coordinates are in footprint millimetres at rotation 0, with y down (KiCad). The renders are in `docs/images/parts_revb/`.

| footprint (key) | source | pads at rotation 0 |
|---|---|---|
| `pSemi_LGA-32_5x5mm_P0.5mm_EP3.08x3.08mm` (`PE42540`), generated | pSemi DOC-77985 Figure 22 recommended land: pads 0.34 x 0.485 mm, outer extent 4.90 mm, EP 3.08 mm (3 x 3 paste windows; the router's ep_vias fill it) | pins 1-8 down the left (x = -2.21, y = -1.75 to +1.75), 9-16 along the bottom, 17-24 up the right, 25-32 along the top. RFC 13 (0.25, 2.21); RF1 18 (2.21, 1.25); RF2 7 (-2.21, 1.25); RF3 23 (2.21, -1.25); RF4 2 (-2.21, -1.25); VDD 27 (0.75, -2.21); V1 29 (-0.25, -2.21); V2 30 (-0.75, -2.21); VSS_EXT 31 (-1.25, -2.21). Courtyard 5.5 mm square |
| `MiniCircuits_GE0805C_PL-429` (LFCG), generated | Mini-Circuits PL-429, read off the drawing (160 px/mm) | **IN 1 (-1.20, 0) and OUT 2 (+1.20, 0)**, 0.98 x 0.34 mm lands reaching +-1.69 mm, 0.25 mm from ground. Ground: six 0.36 x 0.98 lands at x = -0.65, 0, +0.65, y = +-0.885 (mask open), mask-covered copper joining them, and nine 0.45/0.25 mm vias at PL-429's places nearest the part: (0, 0), (+-0.45, +-1.79), (+-1.23, +-1.04). Paste only under the terminals. Courtyard 3.9 x 4.6 mm |
| `MiniCircuits_JV1210C_PL-307` (`LFCV-1450+`), generated | Mini-Circuits PL-307 (the LFCV-1450+ data sheet, page 4), read off the drawing at 224 px/mm (rendered at 1200 dpi; the .050 in via pitch is 285 px). The drawing has the line vertical; here it runs along x, IN at -x | **IN 1 (-1.90, 0) and OUT 2 (+1.90, 0)**: 1.50 x 0.71 mm lands (.059 x .028) from 1.15 to 2.65 mm out, 0.37-0.38 mm (.015) from ground copper on every side. Ground: two 3.25 x 1.50 mm lands (.128 x .059) from 0.725 to 2.225 mm either side of the line (mask open), the strip under the body joining them and the copper beyond their ends (under mask). Vias 0.45/0.25 mm: PL-307's four beside the RF lands' ends, (+-2.26, +-1.46); its four 0.33 mm vias inside the ground lands are to be plugged, so here they are four tented vias in the strip under the body, (+-0.42, +-0.38). PL-307's other 16 vias and its 0.965 mm line (Rogers 0.020 in) are not drawn: the board's CPWG and its fence take their place. Paste only under the terminals. Courtyard 5.8 x 5.0 mm |
| `Knowles_DLI_N016MD9S_6.35x6.35mm` (`N016MD9S`, `NOTCH_L5`), generated | Knowles' underside drawing (no land pattern is published) | **IN 1 (-3.20, 0), OUT 2 (+3.20, 0)**, 0.9 x 0.6 mm, from 2.75 to 3.65 mm out. Ground land 5.7 x 5.9 mm, notched round each RF pad (1.32 mm tall, cut to x = +-2.48). A 4 x 5 grid of 0.45/0.25 vias at 1.2 mm; 12 paste windows. Courtyard 7.8 x 6.85 mm |
| `Knowles_DLI_N012ME9S_8.89x7.62mm` (`NOTCH_L2`), generated | the same construction, from the N012ME9S drawing as the research agent read it (not re-checked: not fitted) | **IN 1 (-4.45, 0), OUT 2 (+4.45, 0)**, 0.9 x 0.7 mm; ground 8.3 x 7.2 mm, 6 x 6 vias |
| `RF360_SMD1713-10P_1.7x1.3mm` (`B8666`), generated | RF360's land pattern as drawn (data sheet page 4; corrected 2026-12-24, below) | **ANT 1 (-0.675, +0.4625), CELL 9 (-0.675, -0.4625)**: the same edge, 0.925 mm apart centre to centre. **GNSS 4 (+0.675, +0.4625).** Ground "2": (-0.225, +-0.4625), (+0.225, +-0.4625), (+0.675, -0.4625); bars (-0.50, 0) 0.60 x 0.25 and (+0.55, 0) 0.50 x 0.25. Rows 0.25 x 0.275. Pin-1 dot and chamfer at the bottom left (ANT) |
| `Murata_SAW_1109-5_1.1x0.9mm` (`SAFFB1G56AC0F0A`), generated | Murata's recommended land (Rev. L) | **IN 1 (-0.40, 0); OUT 4 (+0.40, -0.25)**; GND 5 (0, -0.25), 2 (0, +0.25), 3 (+0.40, +0.25); pads 0.20 x 0.25 |
| `Infineon_PG-TSNP-6-10_0.7x1.1mm_0.7x1.1mm_P0.4mm` (`BGA524N6`), KiCad's | the same as Infineon's Figure 7 (0.25 mm pads at 0.4 mm, round 0.25 mm paste), which covers TSNP-6-2 and TSNP-6-10 | pin 1 at the top left. **AI 5 (+0.2, 0), AO 3 (-0.2, +0.4)**: input on the right at rotation 0. **At 180 degrees, AI is at (-0.2, 0) and AO at (+0.2, -0.4).** VCC 2 (-0.2, 0); PON 6 (+0.2, -0.4); GND 1 (-0.2, -0.4), 4 (+0.2, +0.4) |
| `Texas_RKS0020A_VQFN-20-1EP_2.5x4.5mm_P0.5mm_EP1x3mm` (`HD3SS3212`), generated | TI's RKS0020A layout and stencil: pads 0.25 x 0.6, 2.3 and 4.3 mm between centres, EP 1 x 3 with two 0.95 x 1.31 paste windows (KiCad's DHVQFN-20 has 0.825 mm pads) | pin 1 (-0.25, -2.15) and 20 (+0.25, -2.15) on the top end; 2-9 down the left (x = -1.15); 10, 11 on the bottom end; 12-19 up the right (x = +1.15). Port A (3, 4, 7, 8) on the left, B and C on the right |
| `LFCSP-16-1EP_3x3mm_P0.5mm_EP1.6x1.6mm` (`ADL5904`), KiCad's | CP-16-22 exactly (KiCad cites ADI's CP_16_22 drawing); pad 17 renamed EP (library.EP_PAD) | RFIN 1 at the left top |
| `Harwin_S03-15100300_Ring0.6mm` (`SHIELD_GNSS`), generated | Harwin DRG-03105 (A, B from the material's centre) | a continuous 0.6 mm ring, pad 1, centred on the 15.0 x 10.0 mm wall line (outside 15.6 x 10.6), mask open, no paste. **No courtyard**, origin at the centre. The clips' places are on F.Fab |
| `Harwin_S0911-46R` (`SHIELD_CLIP`), generated | Harwin's recommended pad, 2.30 x 1.20 mm, the wall along the 2.30 mm axis through its centre | six a can, from the can's centre: **(-4.5, -5.0), (+4.5, -5.0), (-4.5, +5.0), (+4.5, +5.0) at rotation 0; (-7.5, 0), (+7.5, 0) at rotation 90** (`gen/footprints.SHIELD["clips"]`) |
| `U.FL_Hirose_U.FL-R-SMT-1_Vertical` (`UFL`), KiCad's | Hirose | SIG 1 (-1.525, 0); GND 2 (0, +-1.475) |
| `JST_GH_SM02B-GHS-TB_1x02-1MP_P1.25mm_Horizontal` (`GH2`), KiCad's | JST | SIG 1 (-0.625, -1.85); GND 2 (+0.625, -1.85); MP (+-2.475, +1.35) |
| `SOT-23-5` (`LP5907-2.8`), KiCad's | TI DBV | already in the board's set; JLC_ROTATION has its 180-degree correction |

**Shield's inner clear area**, 0.3 mm from the land: 13.8 x 8.8 mm. Beside the clips it narrows to 13.2 mm in x and 8.2 mm in y, because each clip pad reaches 0.6 mm inside the wall line. Two cans stacked with 1 mm between rings take 15.6 x 22.2 mm.

**The B8666's land was wrong until RC3.2 (2026-12-24).** RF360's 0.4625 mm goes from the part's middle to the CENTRE of each row. It had been read as the distance to the row's outer edge, so the rows were drawn 0.125 mm too near the middle, and the 0.0625 mm gap to the ground bars that followed was then "mended" by trimming the pads. The terminals would have stood half off their pads. As drawn, the gap is 0.2 mm and nothing needs trimming, so the pads are RF360's own (rows 0.25 x 0.275, bars 0.25 tall) with ordinary mask openings, and the two DRC exceptions are gone.

## 5. What was not found, and why

**The shield.**
- No two-piece frame of 14-22 x 7-12 mm or 18-22 x 16-22 mm is stocked at JLCPCB. Sweeps for "shielding frame", "shield cover", "EMI shield frame", 屏蔽框 and 屏蔽罩 found only:
  - Laird BMI-S-205-F (38.1 x 25.4 mm, 54 in stock);
  - Harwin's S02-20150300 can (20 x 15 x 3 mm, 40).
- Harwin's clip system meets "machine-soldered, lid clipped on by hand":
  - the S0911-46R clips are stocked (328);
  - the S03 cans are 10 x 10, 15 x 10 and 30 x 10 mm, all 3 mm tall.
- The per-lane alternative is the S02-20150300 on S1711-46R clips (C3308752, 3,664): 20 x 15 x 3 mm, no divider.

**L5 and L2/G2 notches** (dropped from rev B; recorded):
- **L2/G2.** Knowles DLI N012ME9S is the only catalogue SMD part with data. It is not on the N016MD9S footprint.
  - Size: 8.89 x 7.62 x 2.62 mm max.
  - Band: 20 dB guaranteed only at 1222-1233 MHz. Typically (digitised) it gives 20 dB at about 1200-1247 MHz and 15 dB at 1191-1260 MHz.
  - Loss: about 3-6.5 dB at 1300-1350 MHz, 1.1 dB at 1420 and 0.5 dB at 1750-1875 MHz.
  - Price: Digi-Key $170.48 (10) or $100.25 (100, tape and reel); 16 weeks; none stocked.
- **L5.** No catalogue SMD L5 notch with a data sheet exists.
  - "NIC 524-334" is EverythingRF's page ID, not a part number. Networks International's 1176 MHz ceramic notch (30 dBc at 1163.5-1188.5 MHz, 0.57 x 0.50 x 0.196 in) has no drawing or part number to be had: it is a quote request.
  - Reactel's ceramic notches are custom only. Its one catalogue L2 notch is a cavity with SMA connectors.
  - The nearest SMD part with data is RF360's B8920 L1/L5 extractor: 9 dB minimum at L5, and it also notches L1.
  - `NOTCH_L5` is a placeholder: "custom order: Knowles DLI notch at 1176 MHz". A lower-frequency part is likely larger than the N016MD9S.

## 6. Data-sheet surprises

1. **N016MD9S costs $170.48 each** at Digi-Key (break 10, 16 weeks, none in stock). Six a board is about $1,000 a board. The integrated-filter study had it as "Knowles distributors, unverified".
2. **PE42540: one control bit, not two, for the facing pair** (section 3). It also has a 25 kHz rate limit and 14-45 µs settling with its own generator.
3. **ADL5904: -30 to +15 dBm, and VPOS 3.15-3.45 V** (section 3).
4. **BGA524N6 PON and the 3.3 V enable** (section 3).
   - Lifecycle: one element14 page lists BGA524N6E6327 as no longer manufactured, and an Octopart listing shows a 2026-06-30 date (search snippets, not verified).
   - JLCPCB's code is the E6329 variant, 10,903 in stock.
   - Check Infineon's status before buying a lifetime's worth.
5. **The two Murata data sheets in `datasheets/gnss_timing/` are swapped.**
   - `murata_SAFFB1G56AC0F0A.pdf` (and its `.txt`) holds the SAFFW1G56AA0E0A, and vice versa.
   - FRONTEND.md's figures do match the SAFFB.
   - Correctly named copies are in `datasheets/revb/`.
6. **RF360's B8666 land leaves 0.0625 mm** between ground and the RF pads (section 4).
7. **The LTC6957-1** has only JLCPCB's 54 left anywhere new.

Also fixed in passing:
- `gen/pintables.py`'s `__main__` block sat mid-file, so the tables after it (PE4259 onward) were never printed or checked. It now runs last.
- The schema check now accepts a negative supply (the ADRF5040's VNEG failed it).
- `gen/library.py` exited 1 on three 3D models KiCad names but does not ship (L10U's LQH2MCN, the INA3221's RGV0016A, and the new TSNP-6). Each now has a stand-in.
- `gen/parts.py` gains `consign=`, `consigned()` and `fallback()`, after CostasLink, which `tools/doc_check.py` already calls.
  - `consigned()` is PE42540, ADL5904, B8666, N016MD9S and NB7V52M, and since 2026-11-25 the LFCV-1450+.
  - `mfg/make_release.py` does not read the field yet. A consigned part has lcsc=None, so today's release would leave it off the JLCPCB BOM.

## Round seven (2026-11-25): telemetry and test access (docs/TELEMETRY.md, the P column)

Stock and prices from `tools/jlc_api.py`, 2026-11-25.  Data sheets: `datasheets/revc/` (tla2528, sn65lvds2, bme688; ST's
LSM6DSO data sheet could not be fetched by script: its pins are JLCPCB's symbol for C2655100, as KiCad's LSM6DS3).

| part | PARTS key | package | supply | I2C / role | sourcing |
|---|---|---|---|---|---|
| TI TLA2528IRTER, 8-channel 12-bit ADC | `TLA2528` | WQFN-16 3 x 3 mm, KiCad's WQFN-16-1EP_3x3mm_P0.5mm_EP1.75x1.75mm (pad 17 the thermal pad) | AVDD = DVDD = +3V3; DECAP 1.8 V, 1 uF | 0x10 (ADDR open); AIN0 Vtune, AIN1 the reference's level, AIN2 the bit clock's, AIN3/AIN4 spares on test pads | JLCPCB C2866175, **28**, $2.03: consign from Digi-Key if short; fallback two MCP3428 at 0x68/0x69 (the ADS7828's 0x48-0x4B are the TMP117s') |
| Bosch BME688 | `BME688` | LGA-8 3 x 3 mm (the BME680's pins and KiCad footprint) | VDD = VDDIO = +3V3 | 0x76 (SDO low through 10 k), CSB high (I2C); gas heater unused | JLCPCB C3664478, 3,929, $9.70 (the BME280: 3) |
| ST LSM6DSOTR, 6-axis IMU | `LSM6DSO` | LGA-14 2.5 x 3 mm (KiCad's LGA-14_3x2.5mm_P0.5mm_LayoutBorder3x4y) | VDD = VDDIO = +3V3 | 0x6A (SA0 low through 10 k), CS high; SDx/SCx held low (10 k), OCS_Aux, SDO_Aux, INT1/2 open | JLCPCB C2655100, 23,326, $3.45 |
| TI SN65LVDS2DBVR, LVDS receiver | `SN65LVDS2` | SOT-23-5 | VIO | REF_MON: the LTC6957-1's OUT2 (LVPECL, about 2 V common mode, inside 0.05-2.35 V) to S4 | JLCPCB C38204, 3,613, $0.62 |
| TI TLV9061IDBVR, op-amp | `TLV9061` | SOT-23-5 | +3V3 | Vtune's unity buffer behind 100 k (0.5 pA bias) | JLCPCB C398358, 247,244, $0.09 |
| TI TMP1075DGKR x 2 more | `TMP1075` | VSSOP-8 | +3V3 | U514 0x50 (the clock section), U515 0x51 (the 5 V entry): A1 to SDA, A0 to SDA / SCL | as U510-U513 (C2864807) |
| ADI ADL5904 x 2 more | `ADL5904` | LFCSP-16 3 x 3 mm | +3V3_RF | U106 the reference's level (330 ohm pick-off), U107 the bit clock's (470 ohm on Q2+) | consigned, 4 a board now |
| BWMMCX-KE vertical MMCX x 5 | `MMCX` | through-hole, MMCX_BWMMCX-KE_Vertical | - | FF A/B (after the baluns), POST A/B (the attenuators' inputs), TRIG OUT; JLCPCB stocks no vertical SMT MMCX it draws | JLCPCB C5137198, 8,208, $0.48 (read right in CostasLink's preview) |
| Samtec MMCX-J-P-H-ST-SM1, vertical SMT MMCX x 5 | `MMCXS` | gen/footprints.mmcx_smt, from Samtec drawing MMCX-J-P-X-ST-SM1 rev E's recommended PCB layout (datasheets/revc/MMCX-J-P-X-ST-SM1-MKT.pdf) | - | REF SQ (J102), CLK 3G75 (J103), REFCLK (J104), SAMP 0/1 (J702, J802), on the bottom by their taps: a through-hole MMCX needs both sides and displaced the parts round it (docs/LAYOUT.md); no U.FL left on the pod | JLCPCB C3174373, 56, $4.52 |
| 74LVC1G17 | `LVC1G17` | SC70-5 | +3V3 | TRIG OUT's buffer (S5, 33 ohm into 50 ohm) | as U402 |
| 33 ohm 0402 | `R 33` | 0402 | - | TRIG OUT's series resistor | JLCPCB C25105 (Basic) |
| JST SM06B-GHS-TB(LF)(SN), GH 6-pin side entry x 3 | `GH6` (J406), `GH6Q` (J901, J902) | KiCad's JST_GH_SM06B-GHS-TB_1x06-1MP_P1.25mm_Horizontal | - | J406 the Cube Orange's TELEM2 (Pixhawk standard: VCC, TX, RX, CTS, RTS, GND as the autopilot names them; VCC not connected); J901 and J902 the two ZED-F9Ps (QWIIC_3V3 sense, SDA, SCL, GND, TIMEPULSE, GND) | JLCPCB C133065, 34,947.  J901 was a GH-2 (C189893) until round seven |
| TI TCA4307DGKR, hot-swap I2C buffer with stuck-bus recovery x 2 | `TCA4307` | VSSOP-8 (DGK) | VCC = VIO (3.3 V by the DNA; 2.3-5.5 V) | U903 (F9P A: S7 SDA, S14 SCL), U906 (F9P B: S6, S15); EN from the cable's 3.3 V through 10 k / 100 k; READY 10 k up, not connected on; 4.7 k pull-ups to VIO on the S lines, 4.7 k DNP on the cable side.  Data sheet: datasheets/revc/tca4307.pdf (SCPS270B) | JLCPCB C880333, 7,392, $3.09 |
| TI SN74LVC2G17DCKR, dual Schmitt buffer x 2 | `LVC2G17` | SC70-6 | VIO | U904 (TELEM2's TX and RTS in), U905 (S9 and S12 out to its RX and CTS) | JLCPCB C50714, 37,607 |
| 74LVC1G17 x 1 more | `LVC1G17` | SC70-5 | VIO | U907: F9P B's TIMEPULSE onto S16 (F9P A's is U902 onto S11, as before) | as U402 |
| BWSMA-KWE-Z001 edge SMA x 2 more | `SMA` | through-hole, SMA_BWSMA-KWE-Z001 | - | J701, J801: the GNSS inputs (Prompt 45: never a U.FL for a field connector), on the long edges by the input cans | as J101 (C496551) |
| ESD diodes x 15 more | `ESD` | 0402 | - | at every pin of J406 (4), J901 (3 more) and J902 (4); 0.05 pF | as D901 |
