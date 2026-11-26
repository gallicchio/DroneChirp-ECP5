# Pin tables

This is the readable version of [`gen/pintables.py`](../../gen/pintables.py). Its dict `PINS` gives each part's pins:
number, name, kind, and a short function from the data sheet. Every power pin also carries the recommended operating
range (`vmin`, `vmax`) and the data sheet's own words for it (`quote`). The build draws the KiCad symbols from it and
runs the power-pin audit against `vmin`/`vmax`. Transcribed 2026-11-22.

**How the pin numbers were checked.** Every pin number and name was read twice:
- from the data sheet's **pin figure**, rendered from the PDF and read as an image, and
- from its **pin table**.

The two were compared pin by pin. Each section's "Cross-checked" line gives the result. They agreed for every part,
apart from one overbar drawn differently in the NB7V52M's figure and table (same pin). Three parts got further checks:
- **STM32G071CB:** the alternate-function column was also checked against the AF tables, and the numbering against
  KiCad's STM32G081CBUx symbol.
- **QTH connector:** checked against the SYZYGY spec table, the Opal Kelly symbol and footprint, and Samtec's land
  pattern.
- **ETC1-1-13:** the land pattern was read off the drawing.

Conventions:
- Overbars are written as a trailing `_N`. Names a sheet spells with -/+ or P/M keep that spelling.
- An exposed pad is `num="EP"`. LTC5582's sheet numbers its pad 11, and KiCad's footprints usually number it after
  the last pin (STM32: 49). The symbol build maps "EP" to the footprint's pad number. The QTH ground blade keeps the
  template footprint's number "0".
- Kinds:
  - `analog` covers analog signal pins and bias, bypass or decoupling pins.
  - `passive` covers connector contacts and transformer windings.
  - `ground` covers VEE/VSS pins and pads that must be grounded.
  - A regulator's output pin is `output`.
- Ranges are the Recommended Operating Conditions. Three sheets have no supply row in an ROC table: LMX2572, NB7V52M
  and LTC5582. Their range comes from the electrical characteristics, and the `quote` says so.

## Data sheets

| Key | Part | LCSC | Data sheet (in `datasheets/`) |
|---|---|---|---|
| LMX2572 | LMX2572RHAR | C2665711 | lmx2572.pdf, TI SNAS740B (Jan 2019) |
| NB7V52M | NB7V52MMNHTBG | C603398 | nb7v52m.pdf, onsemi NB7V52M/D Rev. 5 (Oct 2023) |
| ADCLK944 | ADCLK944BCPZ-R7 | C514318 | adclk944.pdf, ADI Rev. 0 (3/10) |
| LTC6957_2 | LTC6957IMS-2#TRPBF | C689886 | 6957fb.pdf, ADI LTC6957-1/-2/-3/-4 Rev B (12/17) |
| LMK1D1204 | LMK1D1204RGTR | C2985730 | lmk1d1204.pdf, TI SNAS815C (Feb 2026) |
| LTC5582 | LTC5582IDD#TRPBF | C688692 | ltc5582.pdf, ADI Rev. D (3/24) |
| PE43711 | PE43711B-Z | C470929 | pe43711.pdf, pSemi DOC-84940-8.01 (10/2026) |
| TPS7A94 | TPS7A9401DSCR | C5220127 | tps7a94.pdf, TI SBVS336C (Jun 2023) |
| STM32G071CB | STM32G071CBU6 | C529343 | stm32g071cb.pdf, ST DS12232 Rev 5 (Jun 2025) |
| TMP117 | TMP117AIDRVR | C699536 | tmp117.pdf, TI SNOSD82D (Sep 2022) |
| TLV9064 | TLV9064IPWR | C779410 | tlv9064.pdf, TI SBOS839N (Jul 2026) |
| ETC1-1-13 | ETC1-1-13TR | C2834808 | etc1-1-13.pdf, MACOM Rev. V12 |
| QTH-020-01-F-D-DP-A | QTH-020-01-F-D-DP-A-K-TR | C3654517 | Syzygy-Specification-V1p1p1.pdf (v1.1.1); Samtec samtec_qth-xxx-xx-x-d-dp-xx-footprint.pdf (Rev H); Opal Kelly pcb-templates (commit 0a54cb2) |
| 74LVC1G17 | SN74LVC1G17DCKR | C10425 | sn74lvc1g17.pdf, TI SCES351Y (Oct 2025) |
| 74LVC1G08 | SN74LVC1G08DCKR | C7832 | sn74lvc1g08.pdf, TI SCES217AA (Aug 2026) |

## Open questions and things the design must respect

1. **LMK1D1204 has no EN pin.** Its only enable is IN_SEL left open: "The input buffers are disabled and the outputs
   are static logic low" (driven low, not high-Z). PLAN.md section 4 has the pMCU driving "the LMK1D1204's enable".
   So IN_SEL needs a three-state drive (0 = IN0, 1 = IN1, open = off). The sheet does not say whether a high-Z MCU pin
   counts as open; the open level is 0.4 x VCC typ, set by internal 500 k/320 k resistors.
2. **LTC5582 EN must never see voltage before VCC.** The sheet says: "Under no circumstances should voltage be
   applied to the EN Pin before the supply voltage is applied to the VCC pin. If this occurs, damage to the IC may
   result."
3. **LMX2572 VCC is 3.0-3.5 V**, from the electrical characteristics; its ROC table has no supply row.
4. **LMK1D1204 VDD has three separate windows:** 3.135-3.465, 2.375-2.625 and 1.71-1.89 V. The audit uses the 3.3 V
   window; all three are in `vdd_windows`.
5. **STM32 VREF+ must also be <= VDDA.** The audit range is 2.0-3.6 V. PA4/PA5 are not 5 V tolerant (VDDA + 0.3 V
   max). The data sheet does not cover BOOT0's option-bit behaviour (see RM0444 / AN2606).
6. **SN74LVC1G17DCKR (C10425) had 0 stock on 2026-11-22.** TI's in-stock SC-70-5 part is SN74LVC1G17QDCKRQ1
   (C205900). Its data sheet is not transcribed here.
7. **ETC1-1-13 land pattern:** the drawing gives neither pad numbers nor units. The pad numbers come from the
   outline's TOP view and the layout picture beside it. Pin 4 is "Not Connected (ground)" and typed `nc`, but the
   layout grounds it, so `passive` may suit ERC better.
8. **QTH footprint:** Opal Kelly's template has two plated "MH" holes that are not in Samtec's layout and are on no
   net. Find out what they are for before copying them.
9. **TMP117 thermal pad** is not connected to ground. TI: leave it unsoldered, or float or ground it (typed `nc`).
10. **LTC6957-2:** the state of a disabled (SD high) LVDS output is not specified.
11. **PE43711 has no PUP1/PUP2 pins.** In serial mode it always powers up at 31.75 dB.

## Sequencing and unpowered-pin rules (summary; details and quotes in each section)

| Part | Rule |
|---|---|
| LMX2572 | Supplies up, CE high, wait 500 us, reference on OSCin, then program (R0 RESET = 1, then R125 ... R0). Logic inputs <= VCC + 0.3 V (abs max), so do not drive them while it is off. Nothing stated about OSCin unpowered. |
| NB7V52M | Inputs -0.5 to VCC + 0.5 V (abs max). No sequencing rule. |
| ADCLK944 | CLK inputs VEE - 0.5 to VCC + 0.5 V (abs max). No sequencing rule. |
| LTC6957_2 | Inputs have diodes to both rails; beyond a rail, limit the current to < 10 mA. No sequencing rule. |
| LMK1D1204 | Monotonic VDD ramp, 0.1-20 ms. Clock inputs are fail-safe (may be driven before VDD). |
| LTC5582 | No EN before VCC; EN <= VCC + 0.3 V. VCC ramp > 1 ms, or about 1.5 ohm in series. |
| PE43711 | Logic inputs <= 3.6 V whatever VDD is. In serial mode the parallel pins must be low at power-up. Nothing stated about driving pins while VDD is off. |
| TPS7A94 | EN_UV, FB_PG and SNS must not float. OUT <= IN + 0.3 V. No IN/EN order rule. |
| STM32G071CB | FT pins up to 3.6 V with VDD off; TT pins (PA4, PA5) <= VDDA + 0.3 V; VREF+ abs max Min(VDD + 0.4, 4.0) V; VBAT must be connected; NRST must reach VIH at power-on. |
| TMP117 | I/O pins 0-5.5 V, not tied to V+. Nothing stated about the bus while V+ is off. |
| TLV9064 | Inputs are clamped to the rails; limit to 10 mA if driven > 0.5 V beyond them. No sequencing rule. |
| 74LVC1G17, 74LVC1G08 | Ioff: inputs and outputs may sit at up to 5.5 V with VCC = 0. |
| QTH (SYZYGY) | Carrier: 5 V, then 3.3 V, then >= 100 ms, then VIO. Pod outputs at 0 V or high-Z until VIO is good. |

## LMX2572: TI LMX2572RHAR (VQFN-40 RHA, 6 x 6 mm, 0.5 mm pitch, exposed DAP)
Source: datasheets/lmx2572.pdf, TI SNAS740B (Oct 2017, rev. Jan 2019; same file as ti.com today). Pin figure p.4
"RHA Package 40-Pin VQFN Top View"; pin table p.4-5 "Pin Functions"; supply range p.6 section 6.5.
Cross-checked: pin figure (p.4) against pin table (p.4-5): all 40 numbers, names and the DAP agree (GND count 10 in
both: 2, 4, 25, 31, 34, 39 VCO ground; 6, 14, 40 digital ground; 13 charge-pump ground).

| Pin | Name | Kind | Range (V) | Function |
|---|---|---|---|---|
| 1 | CE | input | | Chip enable, high = on; 1.8-3.3 V CMOS |
| 2 | GND | ground | | VCO ground |
| 3 | VbiasVCO | analog | | VCO bias; 470 nF X7R to VCO ground, close |
| 4 | GND | ground | | VCO ground |
| 5 | SYNC | input | | Phase sync trigger; CMOS or differential |
| 6 | GND | ground | | Digital ground |
| 7 | VccDIG | power_in | 3.0-3.5 | Digital supply; 0.1 uF to digital ground |
| 8 | OSCinP | input | | Reference in (+); self-biasing, AC-couple |
| 9 | OSCinM | input | | Reference in (-); self-biasing, AC-couple |
| 10 | VregIN | analog | | Input-path regulator output; 1 uF to RF ground, close |
| 11 | VccCP | power_in | 3.0-3.5 | Charge-pump supply; 0.1 uF to CP ground |
| 12 | CPout | analog | | Charge-pump output; loop filter C1 close |
| 13 | GND | ground | | Charge-pump ground |
| 14 | GND | ground | | Digital ground |
| 15 | VccMASH | power_in | 3.0-3.5 | Digital supply; 1 uF to digital ground |
| 16 | SCK | input | | SPI clock |
| 17 | SDI | input | | SPI data |
| 18 | RFoutBM | output | | Output B (-); RF or SYSREF; AC-couple |
| 19 | RFoutBP | output | | Output B (+); RF or SYSREF; AC-couple |
| 20 | MUXout | output | | Lock detect or SPI readback |
| 21 | VccBUF | power_in | 3.0-3.5 | Output-buffer supply; 0.1 uF to RF ground |
| 22 | RFoutAM | output | | Output A (-); AC-couple |
| 23 | RFoutAP | output | | Output A (+); AC-couple |
| 24 | CSB | input | | SPI latch |
| 25 | GND | ground | | VCO ground |
| 26 | VccVCO2 | power_in | 3.0-3.5 | VCO supply; 1 uF to VCO ground |
| 27 | VbiasVCO2 | analog | | VCO bias; 100 nF X7R |
| 28 | SysRefReq | input | | SYSREF request; CMOS or differential |
| 29 | VrefVCO2 | analog | | VCO supply reference; 10 uF |
| 30 | RampClk | input | | Ramp trigger / ramp clock |
| 31 | GND | ground | | VCO ground |
| 32 | RampDir | input | | Ramp trigger / segment select |
| 33 | VbiasVARAC | analog | | Varactor bias; 10 uF |
| 34 | GND | ground | | VCO ground |
| 35 | Vtune | analog | | VCO tuning input; >= 1.5 nF to VCO ground |
| 36 | VrefVCO | analog | | VCO supply reference; 10 uF |
| 37 | VccVCO | power_in | 3.0-3.5 | VCO supply; 1 uF to VCO ground |
| 38 | VregVCO | analog | | VCO regulator node; 10 nF |
| 39 | GND | ground | | VCO ground |
| 40 | GND | ground | | Digital ground |
| EP | DAP | ground | | RF ground |

Notes:
- **Supply range is from the Electrical Characteristics, not the ROC.** Section 6.3 Recommended Operating Conditions
  lists only TA and TJ; 6.5 gives "VCC Supply voltage 3 3.3 3.5 V" and is specified over "3.0 V <= VCC <= 3.5 V".
  Abs max VCC -0.3 to 3.6 V. All six Vcc pins share this one VCC spec.
- Power-on (7.5.1.1, p.21): apply all supplies, pull CE high, wait 500 us for the internal LDOs, make sure a valid
  reference is on OSCin, write R0 with RESET = 1, then R125 ... R1, R0. OSCin must carry the reference whenever
  FCAL_EN is written (7.3.1). CE low or POWERDOWN = 1 powers down with registers kept (7.3.10).
- Abs max "VIN Digital IO input voltage VCC + 0.3 V": logic inputs (CE, CSB, SCK, SDI, SYNC, SysRefReq, RampClk,
  RampDir) must not be driven high while the LMX2572 is unpowered. The sheet says nothing about OSCin with VCC off
  (it is AC-coupled and self-biased).
- Logic: VIH 1.4 V min, VIL 0.4 V max; MUXout VOH >= VCC - 0.5 V (a 3.3 V-level output).
- Names are TI's mixed case; the M/P suffixes are TI's spelling for the -/+ legs, not overbars.

## NB7V52M: onsemi NB7V52MMNHTBG (QFN-16 3 x 3 mm, 0.5 mm pitch, exposed pad)
Source: datasheets/nb7v52m.pdf, onsemi NB7V52M/D Rev. 5 (October 2023). Pin figure p.2 Figure 2; pin table p.2
Table 1; supply range p.1 Features and the p.4-5 table headings (there is no ROC table).
Cross-checked: pin figure (p.2 Figure 2) against pin table (p.2 Table 1): all 16 numbers and names, and the EP, agree.

| Pin | Name | Kind | Range (V) | Function |
|---|---|---|---|---|
| 1 | VTD | analog | | 50 ohm termination for D |
| 2 | D | input | | Data input, true |
| 3 | D_N | input | | Data input, inverted |
| 4 | VTD_N | analog | | 50 ohm termination for D_N |
| 5 | VTCLK | analog | | 50 ohm termination for CLK |
| 6 | CLK | input | | Clock input, true |
| 7 | CLK_N | input | | Clock input, inverted |
| 8 | VTCLK_N | analog | | 50 ohm termination for CLK_N |
| 9 | VEE | ground | | Negative supply (0 V here) |
| 10 | Q_N | output | | CML output, inverted |
| 11 | Q | output | | CML output, true |
| 12 | VCC | power_in | 1.71-2.625 | Positive supply |
| 13 | VTR | analog | | 50 ohm termination for R |
| 14 | R | input | | Async reset, true (R high forces Q low) |
| 15 | R_N | input | | Async reset, inverted |
| 16 | VTR_N | analog | | 50 ohm termination for R_N |
| EP | EP | ground | | Must connect to VEE |

Notes:
- Range: "Operating Range: VCC = 1.71 V to 2.625 V with VEE = 0 V" (p.1). There is no ROC table; this is the
  characterised range in the Table 4 and 5 headings. A 3.3 V rail is outside it (abs max VCC is 3.0 V).
- Abs max VIO -0.5 V to VCC + 0.5 V, so no input may be driven above 0.5 V while VCC is off. No sequencing rule is given.
- Note 2: "All VCC and VEE pins must be externally connected to a power supply for proper operation."
- Note 1: with the VT pins tied together or left open and no signal on CLK, "the device will be susceptible to
  self-oscillation."
- Overbars: the figure overbars all of "VTCLK" on pin 8, but Table 1 overbars only its "CLK". It is the same pin,
  written VTCLK_N here.

## ADCLK944: ADI ADCLK944BCPZ-R7 (LFCSP-16 3 x 3 mm CP-16-18, 0.5 mm pitch, 1.5 mm exposed pad)
Source: datasheets/adclk944.pdf, ADI data sheet Rev. 0 (3/10), the copy ADI serves today. Pin figure p.6 Figure 2;
pin table p.6 Table 6; supply p.4 Table 3.
Cross-checked: pin figure (p.6 Figure 2) against pin table (p.6 Table 6): all 16 numbers and names agree. On every
output pair, the lower-numbered pin is the overbarred one (6 Q3_N, 9 Q2_N, 11 Q1_N, 14 Q0_N).

| Pin | Name | Kind | Range (V) | Function |
|---|---|---|---|---|
| 1 | CLK | input | | Differential input, positive |
| 2 | VT | analog | | Center tap of 100 ohm input termination |
| 3 | VREF | analog | | Bias reference output, (VCC + 1)/2 |
| 4 | CLK_N | input | | Differential input, negative |
| 5 | VEE | ground | | Negative supply (ground for LVPECL) |
| 6 | Q3_N | output | | LVPECL output 3, inverted |
| 7 | Q3 | output | | LVPECL output 3 |
| 8 | VCC | power_in | 2.375-3.63 | Positive supply |
| 9 | Q2_N | output | | LVPECL output 2, inverted |
| 10 | Q2 | output | | LVPECL output 2 |
| 11 | Q1_N | output | | LVPECL output 1, inverted |
| 12 | Q1 | output | | LVPECL output 1 |
| 13 | VCC | power_in | 2.375-3.63 | Positive supply |
| 14 | Q0_N | output | | LVPECL output 0, inverted |
| 15 | Q0 | output | | LVPECL output 0 |
| 16 | VEE | ground | | Negative supply |
| EP | EPAD | ground | | Must connect to VEE |

Notes:
- Range: Table 3 "Supply Voltage Requirement VCC - VEE 2.375 3.63 V" (3.3 V + 10 % to 2.5 V - 5 %).
- Abs max: CLK and CLK_N VEE - 0.5 V to VCC + 0.5 V; outputs VCC + 0.5 V; CLK to CLK_N +/-1.8 V; VT to CLK +/-2 V;
  40 mA input-to-VT current. CLK/CLK_N must not be driven above 0.5 V while VCC is off. No sequencing rule is given.
- Outputs drive 50 ohm to VCC - 2 V. Input VICM VEE + 1.35 V to VCC - 0.1 V.
- Input hookups (p.11 Figures 18-21): VT to VCC for CML; VT to VCC - 2 V for PECL; VT to VREF for AC-coupled inputs.

## LTC6957_2: ADI LTC6957IMS-2#TRPBF (MSOP-12 MS12, 0.65 mm pitch, no exposed pad)
Source: datasheets/6957fb.pdf (ADI's file name for the LTC6957 sheet), LTC6957-1/-2/-3/-4 Rev B (12/17). Pin figure
p.2 "PIN CONFIGURATION" (MS package, -1/-2); pin descriptions p.16 "PIN FUNCTIONS"; supply p.6 "ELECTRICAL
CHARACTERISTICS LTC6957-2".
Cross-checked: pin figure (p.2, MS package) against PIN FUNCTIONS (p.16): all 12 numbers and names agree. The MS
package has no exposed pad; only the DD (DFN) package has pin 13.

| Pin | Name | Kind | Range (V) | Function |
|---|---|---|---|---|
| 1 | FILTA | input | | Input bandwidth select (CMOS) |
| 2 | V+ | power_in | 3.15-3.45 | Supply; 0.1 uF to GND pin 5 |
| 3 | IN+ | input | | Signal input +, self-biased ~2 V |
| 4 | IN- | input | | Signal input - (AC-ground it if single-ended) |
| 5 | GND | ground | | Ground |
| 6 | FILTB | input | | Input bandwidth select (CMOS) |
| 7 | SD2 | input | | High = OUT2 off |
| 8 | OUT2+ | output | | LVDS output 2 + |
| 9 | OUT2- | output | | LVDS output 2 - |
| 10 | OUT1- | output | | LVDS output 1 - |
| 11 | OUT1+ | output | | LVDS output 1 + |
| 12 | SD1 | input | | High = OUT1 off |

Variants (same pins 1-7 and 12):
- -1: pins 8-11 have the same names as the -2 but are LVPECL outputs, terminated 50 ohm to V+ - 2 V.
- -3 / -4: pins 8-11 are different: 8 GNDOUT, 9 OUT2 (CMOS), 10 OUT1 (CMOS), 11 VDD. VDD is the output supply,
  2.4-3.45 V, and "must be less than or equal to that on Pin 2". The -3 has in-phase outputs, the -4 complementary.
- The DD (DFN-12) package adds pin 13, the exposed pad, which is GND.

Notes:
- Range: "V+ Operating Supply Voltage Range 3.15 3.3 3.45 V" (p.6); abs max 3.6 V.
- Note 2: the IN+, IN-, FILT and SD pins have steering diodes to both rails. "If the inputs go beyond either supply
  rail, the input current should be limited to less than 10mA." A reference driving IN+/IN- while V+ is off must
  therefore be current-limited. The -2 has no sequencing rule (single supply).
- Logic inputs: VIH >= V+ - 0.4 V, VIL <= 0.4 V.
- Shutdown state of the LVDS outputs is not specified: "should be used as a slow, power-saving on/off control, not a
  logic gating/enable control" (p.28).

## LMK1D1204: TI LMK1D1204RGTR (VQFN-16 RGT 3 x 3 mm, 0.5 mm pitch, thermal pad)
Source: datasheets/lmk1d1204.pdf, TI SNAS815C (Dec 2020, rev. Feb 2026). Pin figure p.6 Figure 5-1; pin table
p.6-7 Table 5-1; ranges p.8 6.3 ROC; IN_SEL p.17 Table 8-1.
Cross-checked: pin figure (p.6 Figure 5-1) against pin table (p.6-7 Table 5-1, LMK1D1204 column): all 16 numbers and
names, and the DAP, agree.

| Pin | Name | Kind | Range (V) | Function |
|---|---|---|---|---|
| 1 | GND | ground | | Ground |
| 2 | IN_SEL | input | | 0 = IN0, 1 = IN1, open = outputs off (low) |
| 3 | IN1_P | input | | Clock input 1 + |
| 4 | IN1_N | input | | Clock input 1 - |
| 5 | VDD | power_in | 3.135-3.465 | Supply (3.3 V window; see notes) |
| 6 | IN0_P | input | | Clock input 0 + |
| 7 | IN0_N | input | | Clock input 0 - |
| 8 | VAC_REF0 | analog | | Bias output for AC-coupled inputs; 0.1 uF to GND if used |
| 9 | OUT0_P | output | | LVDS output 0 + |
| 10 | OUT0_N | output | | LVDS output 0 - |
| 11 | OUT1_P | output | | LVDS output 1 + |
| 12 | OUT1_N | output | | LVDS output 1 - |
| 13 | OUT2_P | output | | LVDS output 2 + |
| 14 | OUT2_N | output | | LVDS output 2 - |
| 15 | OUT3_P | output | | LVDS output 3 + |
| 16 | OUT3_N | output | | LVDS output 3 - |
| EP | DAP | ground | | To the ground plane |

Notes:
- **There is no EN pin.** The enable is IN_SEL's third state. Table 8-1: "IN_SEL 0 -> IN0; 1 -> IN1; Open -> None:
  The input buffers are disabled and the outputs are static logic low." The disabled outputs are driven low, not
  high-Z.
- IN_SEL levels (p.9): VIH >= 0.7 x VCC, VIL <= 0.3 x VCC; open sits at 0.4 x VCC typ, set by an internal 500 k
  pull-up and 320 k pull-down. The sheet does not say whether a high-Z MCU pin counts as "Open". PLAN.md section 4
  ("The LMK1D1204's enable is driven by the pMCU") needs to drive IN_SEL accordingly.
- VDD: ROC gives three separate windows: 3.135-3.465 V, 2.375-2.625 V, 1.71-1.89 V. `vmin`/`vmax` hold the 3.3 V
  window and `vdd_windows` holds all three; anything between the windows is out of range.
- ROC: "Supply voltage ramp: Requires monotonic ramp (10-90% of VDD) 0.1 min, 20 max ms."
- Fail-safe (p.16 8.3.1): the inputs may be driven "before VDD is applied without damaging the device". Unused
  inputs may float.

## LTC5582: ADI LTC5582IDD#TRPBF (DFN-10 DD 3 x 3 mm, 0.5 mm pitch, exposed pad = pin 11)
Source: datasheets/ltc5582.pdf, LTC5582 Rev. D (3/24). Pin figure p.2; pin functions p.9; supply p.3 Electrical
Characteristics (no ROC table); EN and supply ramp p.15.
Cross-checked: pin figure (p.2) against PIN FUNCTIONS (p.9): all 10 numbers and names, and pad 11, agree.

| Pin | Name | Kind | Range (V) | Function |
|---|---|---|---|---|
| 1 | VCC | power_in | 3.1-3.5 | Supply; 1 nF + 1 uF bypass |
| 2 | IN+ | input | | RF input +; DC-block it (biased 1.585 V) |
| 3 | DEC | analog | | Input common-mode decoupling |
| 4 | IN- | input | | RF input -; DC-block it |
| 5 | GND | ground | | Ground |
| 6 | OUT | output | | Detector DC output (100 ohm internal series resistance) |
| 7 | RT2 | analog | | 2nd-order temp comp (ground = off) |
| 8 | RT1 | analog | | 1st-order temp comp (ground = off) |
| 9 | EN | input | | > 1 V on, < 0.4 V off |
| 10 | FLTR | analog | | Filter cap C3 >= 8 nF, to VCC |
| EP | GND | ground | | Pin 11 in the figure; solder to ground |

Notes:
- Range: Electrical Characteristics "Supply Voltage 3.1 3.3 3.5 V"; abs max 3.8 V.
- **EN sequencing (p.15):** "Under no circumstances should voltage be applied to the EN Pin before the supply voltage
  is applied to the VCC pin. If this occurs, damage to the IC may result." Also "at no time should the Enable pin
  voltage be allowed to exceed VCC by more than 0.3V" (p.9).
- Supply ramp (p.15): "A supply voltage ramp time of greater than 1ms is recommended". Otherwise, put a ~1.5 ohm
  resistor in series with VCC.
- The exposed pad is numbered 11 in the sheet and "EP" in pintables.py.

## PE43711: pSemi PE43711B-Z (QFN-24, 4 x 4 x 0.85 mm, 0.50 mm pitch, 2.70 mm exposed pad)
Source: datasheets/pe43711.pdf, pSemi DOC-84940-8.01 (10/2026). Pin figure p.24 Figure 35; pin table p.24
Table 9; ranges p.3 Table 2; modes p.8-9; package p.25 Figure 36.
Cross-checked: pin figure (p.24 Figure 35) against pin table (p.24 Table 9): all 24 numbers, names and the pad
agree (GND = 4, 6-13, 15 in both).

| Pin | Name | Kind | Range (V) | Function |
|---|---|---|---|---|
| 1 | C0.25 | input | | Attenuation bit 0.25 dB (parallel D0) |
| 2 | VDD | power_in | 2.3-5.5 | Supply voltage |
| 3 | P_N/S | input | | Serial/parallel mode select: low = parallel, high = serial |
| 4 | GND | ground | | Ground |
| 5 | RF1 | analog | | RF1 port (RF input); must be at 0 VDC |
| 6 | GND | ground | | Ground |
| 7 | GND | ground | | Ground |
| 8 | GND | ground | | Ground |
| 9 | GND | ground | | Ground |
| 10 | GND | ground | | Ground |
| 11 | GND | ground | | Ground |
| 12 | GND | ground | | Ground |
| 13 | GND | ground | | Ground |
| 14 | RF2 | analog | | RF2 port (RF output); must be at 0 VDC |
| 15 | GND | ground | | Ground |
| 16 | LE | input | | Serial interface latch enable |
| 17 | CLK | input | | Serial interface clock |
| 18 | SI | input | | Serial interface data |
| 19 | C16 | input | | Parallel bit 16 dB (D6) |
| 20 | C8 | input | | Parallel bit 8 dB (D5) |
| 21 | C4 | input | | Parallel bit 4 dB (D4) |
| 22 | C2 | input | | Parallel bit 2 dB (D3) |
| 23 | C1 | input | | Parallel bit 1 dB (D2) |
| 24 | C0.5 | input | | Parallel bit 0.5 dB (D1) |
| EP | GND | ground | | Exposed pad, ground |

Notes:
- **No PUP1/PUP2 pins.** Power-up state (p.9): "always initializes to the maximum attenuation setting (31.75 dB) on
  power-up for both serial and latched parallel modes"; in direct parallel mode (LE high) the C-pins preset the state
  after a 400 us delay at 31.75 dB; floating control pins in that mode give minimum attenuation.
- **Serial mode = P_N/S high** ("P/S = high selects the serial interface"; overbar over P only, written P_N/S).
  In serial mode all parallel inputs must be low: "When using the DSA in serial mode, ground all parallel control
  inputs" (p.8), and "If the DSA powers up in serial mode (P/S = high) all the parallel control inputs DI[6:0] must
  be set to logic low" (p.9).
- Serial word: 8 bits, LSB first, D7 always 0, word = 4 x dB. Data shifts on CLK rising with LE low; LE rising
  transfers the word to the attenuator (Table 6); LE then returns low. FCLK 10 MHz max.
- Logic levels (Table 2): VIH 1.17-3.6 V, VIL -0.3-0.6 V; abs max digital input 3.6 V even though VDD may be up to
  5.5 V. The sheet states no rule about driving control pins while VDD is off.
- Unused C-pins: "Ground C0.25, C0.5, C1, C2, C4, C8, and C16 if not in use" (Table 9 note 1).
- Names: Figure 35 prints C0.25 ... C16; Table 9 adds "(D0)" ... "(D6)". The .py uses the figure names.

## TPS7A94: TI TPS7A9401DSCR (WSON-10 DSC, 3 x 3 mm, 0.5 mm pitch, 1.65 x 2.4 mm thermal pad)
Source: datasheets/tps7a94.pdf, TI SBVS336C (Sep 2021, rev. Jun 2023; same file as ti.com today). Pin figure p.3
Figure 5-1; pin table p.3 "Pin Functions"; ranges p.5 6.3 ROC; Vout setting p.28 7.3.1, p.37 8.1.7.
Cross-checked: pin figure (p.3 Figure 5-1) against pin table (p.3): all 10 numbers, names and the thermal pad agree.

| Pin | Name | Kind | Range (V) | Function |
|---|---|---|---|---|
| 1 | IN | power_in | 1.7-5.7 | Input supply |
| 2 | IN | power_in | 1.7-5.7 | Input supply |
| 3 | EN_UV | input | | Precision enable / external UVLO; on at 1.22 V typ rising, 150 mV hysteresis |
| 4 | PG | output | | Open-drain power good |
| 5 | FB_PG | analog | | Divider from OUT: sets PG threshold and current-limit scale |
| 6 | GND | ground | | Ground |
| 7 | NR/SS | analog | | Output-voltage set resistor and noise/soft-start capacitor |
| 8 | SNS | analog | | Output sense; Kelvin to output capacitor and load |
| 9 | OUT | output | | Regulated output |
| 10 | OUT | output | | Regulated output |
| EP | Thermal pad | ground | | Connected to GND; large GND plane |

Notes:
- **How Vout is set:** VOUT = INR/SS x RNR/SS, with RNR/SS from NR/SS to GND and INR/SS = 150 uA typ (+/-1 % for
  1.2-5.1 V). The error amplifier is unity gain; there is no output feedback divider. SNS senses OUT (Kelvin at the
  load). FB_PG is only the power-good / current-limit divider (VFB_PG 0.2 V trip; parallel impedance < 12.5 k /
  < 50 k / < 100 k gives 100 / 80 / 60 % current limit, sampled at start-up). 3.3 V needs 22.0 k (by arithmetic).
- CNR/SS 1-100 uF (ROC), "use a 4.7-uF CNR/SS" for low noise; tSS = VOUT x CNR/SS / (INR/SS + IFAST_SS), IFAST_SS
  2.1 mA typ.
- **Must not float:** EN_UV (no internal pull-down), FB_PG (impedance sampled at start-up), SNS. PG may float if
  unused.
- EN_UV abs max is 6.0 V, a fixed limit not referred to IN, and IEN_UV is specified for 0-5.5 V with VIN = 5.7 V;
  the sheet does not forbid EN_UV above IN. Sequencing is by an IN->EN_UV divider (Equations 1-2, p.33).
- OUT abs max VIN + 0.3 V: do not back-drive OUT above IN. Overshoot-prevention restarts are avoided by an input
  ramp faster than the CNR/SS || RNR/SS time constant (8.1.1).
- Suffix: Table 9-2 "TPS7A9401 yyy z: yyy is the package designator. z is the package quantity." There is no
  device-comparison table; "01" is not explained.
- Sheet inconsistency (no wiring effect): the pin table calls SNS the non-inverting input of the error amplifier,
  8.1.7 calls NR/SS the inverting input.

## STM32G071CB: STM32G071CBU6 (UFQFPN48 7x7 mm, 0.5 mm pitch, EP 5.6x5.6 mm)
Source: datasheets/stm32g071cb.pdf, ST DS12232 Rev 5 (June 2025): Figure 8 p.40, Table 12 pp.42-48, AF Tables 13-17 pp.49-52, Table 21 p.56, sec 3.7.1 p.17, Tables 18-19 p.55, Table 50 p.80, Table 58 p.87, Figure 45/Table 83 pp.128-129.
Cross-checked: pin figure (p.40 Figure 8, rendered) against pin table (Table 12, LQFP48/UFQFPN48 column): all 48 numbers and names agree. Table 12's alternate-function column also agrees with AF Tables 13-17 for every pin (scripted).

Function column: I/O structure (FT = 5 V tolerant, TT = 3.6 V tolerant, _a analog switch, _f Fm+, _c/_d USB-C PD) and the alternate functions that matter here, AF number first. Other alternates (CEC, IR_OUT, UCPD, LPTIM, COMP, EVENTOUT, RTC) are in `alt_other` in the .py.

| Pin | Name | Kind | Range (V) | Function |
|---|---|---|---|---|
| 1 | PC13 | bidir |  | FT; AF2:TIM1_BKIN, WKUP2 |
| 2 | PC14-OSC32_IN | bidir |  | FT; AF2:TIM1_BKIN2, OSC32_IN |
| 3 | PC15-OSC32_OUT | bidir |  | FT; AF2:TIM15_BKIN, OSC32_OUT |
| 4 | VBAT | power_in | 1.55-3.6 | Backup supply for RTC, TAMP, LSE oscillator and backup registers |
| 5 | VREF+ | power_in | 2.0-3.6 | ADC/DAC reference input (or VREFBUF output); must also be <= VDDA (see notes) |
| 6 | VDD/VDDA | power_in | 1.7-3.6 | Supply: VDD (regulator, system analog), VDDA (ADC, DAC, COMP, VREFBUF) and VDDIO1 (I/O) bonded to one pin |
| 7 | VSS/VSSA | ground |  | Ground: VSS and VSSA bonded to one pin |
| 8 | PF0-OSC_IN | bidir |  | FT; AF2:TIM14_CH1, OSC_IN |
| 9 | PF1-OSC_OUT | bidir |  | FT; AF2:TIM15_CH1N, OSC_OUT |
| 10 | PF2-NRST | bidir |  | RST, FT; NRST |
| 11 | PA0 | bidir |  | FT_a; AF0:SPI2_SCK, AF1:USART2_CTS, AF2:TIM2_CH1_ETR, AF4:USART4_TX, ADC_IN0, WKUP1 |
| 12 | PA1 | bidir |  | FT_a; AF0:SPI1_SCK/I2S1_CK, AF1:USART2_RTS_DE_CK, AF2:TIM2_CH2, AF4:USART4_RX, AF5:TIM15_CH1N, AF6:I2C1_SMBA, ADC_IN1 |
| 13 | PA2 | bidir |  | FT_a; AF0:SPI1_MOSI/I2S1_SD, AF1:USART2_TX, AF2:TIM2_CH3, AF5:TIM15_CH1, AF6:LPUART1_TX, ADC_IN2, WKUP4 |
| 14 | PA3 | bidir |  | FT_a; AF0:SPI2_MISO, AF1:USART2_RX, AF2:TIM2_CH4, AF5:TIM15_CH2, AF6:LPUART1_RX, ADC_IN3 |
| 15 | PA4 | bidir |  | TT_a; AF0:SPI1_NSS/I2S1_WS, AF1:SPI2_MOSI, AF4:TIM14_CH1, ADC_IN4, DAC_OUT1 |
| 16 | PA5 | bidir |  | TT_a; AF0:SPI1_SCK/I2S1_CK, AF2:TIM2_CH1_ETR, AF4:USART3_TX, ADC_IN5, DAC_OUT2 |
| 17 | PA6 | bidir |  | FT_a; AF0:SPI1_MISO/I2S1_MCK, AF1:TIM3_CH1, AF2:TIM1_BKIN, AF4:USART3_CTS, AF5:TIM16_CH1, AF6:LPUART1_CTS, ADC_IN6 |
| 18 | PA7 | bidir |  | FT_a; AF0:SPI1_MOSI/I2S1_SD, AF1:TIM3_CH2, AF2:TIM1_CH1N, AF4:TIM14_CH1, AF5:TIM17_CH1, ADC_IN7 |
| 19 | PB0 | bidir |  | FT_a; AF0:SPI1_NSS/I2S1_WS, AF1:TIM3_CH3, AF2:TIM1_CH2N, AF4:USART3_RX, ADC_IN8 |
| 20 | PB1 | bidir |  | FT_a; AF0:TIM14_CH1, AF1:TIM3_CH4, AF2:TIM1_CH3N, AF4:USART3_RTS_DE_CK, AF6:LPUART1_RTS_DE, ADC_IN9 |
| 21 | PB2 | bidir |  | FT_a; AF1:SPI2_MISO, AF4:USART3_TX, ADC_IN10 |
| 22 | PB10 | bidir |  | FT_fa; AF1:LPUART1_RX, AF2:TIM2_CH3, AF4:USART3_TX, AF5:SPI2_SCK, AF6:I2C2_SCL, ADC_IN11 |
| 23 | PB11 | bidir |  | FT_fa; AF0:SPI2_MOSI, AF1:LPUART1_TX, AF2:TIM2_CH4, AF4:USART3_RX, AF6:I2C2_SDA, ADC_IN15 |
| 24 | PB12 | bidir |  | FT_a; AF0:SPI2_NSS, AF1:LPUART1_RTS_DE, AF2:TIM1_BKIN, AF5:TIM15_BKIN, ADC_IN16 |
| 25 | PB13 | bidir |  | FT_f; AF0:SPI2_SCK, AF1:LPUART1_CTS, AF2:TIM1_CH1N, AF4:USART3_CTS, AF5:TIM15_CH1N, AF6:I2C2_SCL |
| 26 | PB14 | bidir |  | FT_f; AF0:SPI2_MISO, AF2:TIM1_CH2N, AF4:USART3_RTS_DE_CK, AF5:TIM15_CH1, AF6:I2C2_SDA |
| 27 | PB15 | bidir |  | FT_c; AF0:SPI2_MOSI, AF2:TIM1_CH3N, AF4:TIM15_CH1N, AF5:TIM15_CH2 |
| 28 | PA8 | bidir |  | FT_c; AF1:SPI2_NSS, AF2:TIM1_CH1 |
| 29 | PA9 | bidir |  | FT_fd; AF1:USART1_TX, AF2:TIM1_CH2, AF4:SPI2_MISO, AF5:TIM15_BKIN, AF6:I2C1_SCL |
| 30 | PC6 | bidir |  | FT; AF1:TIM3_CH1, AF2:TIM2_CH3 |
| 31 | PC7 | bidir |  | FT; AF1:TIM3_CH2, AF2:TIM2_CH4 |
| 32 | PA10 | bidir |  | FT_fd; AF0:SPI2_MOSI, AF1:USART1_RX, AF2:TIM1_CH3, AF5:TIM17_BKIN, AF6:I2C1_SDA |
| 33 | PA11 \[PA9\] | bidir |  | FT_f; AF0:SPI1_MISO/I2S1_MCK, AF1:USART1_CTS, AF2:TIM1_CH4, AF5:TIM1_BKIN2, AF6:I2C2_SCL |
| 34 | PA12 \[PA10\] | bidir |  | FT_f; AF0:SPI1_MOSI/I2S1_SD, AF1:USART1_RTS_DE_CK, AF2:TIM1_ETR, AF6:I2C2_SDA |
| 35 | PA13 | bidir |  | FT; AF0:SWDIO |
| 36 | PA14-BOOT0 | bidir |  | FT; AF0:SWCLK, AF1:USART2_TX, BOOT0 |
| 37 | PA15 | bidir |  | FT; AF0:SPI1_NSS/I2S1_WS, AF1:USART2_RX, AF2:TIM2_CH1_ETR, AF4:USART4_RTS_DE_CK, AF5:USART3_RTS_DE_CK |
| 38 | PD0 | bidir |  | FT_c; AF1:SPI2_NSS, AF2:TIM16_CH1 |
| 39 | PD1 | bidir |  | FT_d; AF1:SPI2_SCK, AF2:TIM17_CH1 |
| 40 | PD2 | bidir |  | FT_c; AF0:USART3_RTS_DE_CK, AF1:TIM3_ETR, AF2:TIM1_CH1N |
| 41 | PD3 | bidir |  | FT_d; AF0:USART2_CTS, AF1:SPI2_MISO, AF2:TIM1_CH2N |
| 42 | PB3 | bidir |  | FT_a; AF0:SPI1_SCK/I2S1_CK, AF1:TIM1_CH2, AF2:TIM2_CH2, AF4:USART1_RTS_DE_CK |
| 43 | PB4 | bidir |  | FT_a; AF0:SPI1_MISO/I2S1_MCK, AF1:TIM3_CH1, AF4:USART1_CTS, AF5:TIM17_BKIN |
| 44 | PB5 | bidir |  | FT; AF0:SPI1_MOSI/I2S1_SD, AF1:TIM3_CH2, AF2:TIM16_BKIN, AF6:I2C1_SMBA, WKUP6 |
| 45 | PB6 | bidir |  | FT_fa; AF0:USART1_TX, AF1:TIM1_CH3, AF2:TIM16_CH1N, AF4:SPI2_MISO, AF6:I2C1_SCL |
| 46 | PB7 | bidir |  | FT_fa; AF0:USART1_RX, AF1:SPI2_MOSI, AF2:TIM17_CH1N, AF4:USART4_CTS, AF6:I2C1_SDA |
| 47 | PB8 | bidir |  | FT_f; AF1:SPI2_SCK, AF2:TIM16_CH1, AF4:USART3_TX, AF5:TIM15_BKIN, AF6:I2C1_SCL |
| 48 | PB9 | bidir |  | FT_f; AF2:TIM17_CH1, AF4:USART3_RX, AF5:SPI2_NSS, AF6:I2C1_SDA |
| EP | VSS | ground |  | Exposed pad, VSS; 'recommended to connect and solder this back-side pad to PCB ground' (KiCad pad 49) |

Notes:
- Supplies: one VDD/VDDA pin (6) feeds VDD, VDDA and VDDIO1; one VSS/VSSA pin (7); separate VREF+ (5) and VBAT (4); EP is VSS. Table 21: VDD 1.7-3.6 V; VDDA 1.62-3.6 V for ADC/COMP, 1.8-3.6 V for DAC, 2.4-3.6 V for VREFBUF; VBAT 1.55-3.6 V. Decoupling (Figure 13): 100 nF + 4.7 uF on VDD/VDDA; 100 nF + 1 uF on VREF+ when VREFBUF is used.
- VREF+ (sec 3.7.1): "When VDDA < 2 V, VREF+ must be equal to VDDA. When VDDA >= 2 V, VREF+ must be between 2 V and VDDA. It can be grounded when the analog peripherals using VREF+ are not active." Abs max Min(VDD + 0.4, 4.0) V (Table 18), so it must not lead VDD by more than 0.4 V at power-up. If VREFBUF is enabled the pin is an output (2.048 or 2.5 V).
- VBAT must not float: Table 19 note 1, "All main power (VDD/VDDA, VBAT) and ground (VSS/VSSA) pins must always be connected to the external power supplies, in the permitted range." No VBAT/VDD sequencing rule is given.
- I/O voltage, operating (Table 21): FT pins -0.3 to Min(VDD + 3.6, 5.5) V, i.e. up to 3.6 V while VDD is off; FT_c (PA8, PB15, PD0, PD2) up to 5.0 V; TT_xx (PA4, PA5) only up to VDDA + 0.3 V, so do not drive them while unpowered; NRST in reset mode up to VDD + 0.3 V. Above VDD + 0.3 V the internal pull-up/down must be off. Injection (Table 19): FT -5 mA / positive "not possible"; TT_a -5 / 0 mA; total 25 mA. Table 50: PA6, PB0, PB3 tolerate 0 mA negative injection.
- NRST (PF2-NRST): permanent pull-up 25-55 kOhm; Figure 23 recommends 0.1 uF to ground. Note 2: "The user must ensure that, upon power-on, the level on the NRST pin can exceed the minimum VIH(NRST) level. Otherwise, the device does not exit the power-on reset. This applies to any PF2-NRST configuration set, the GPIO mode inclusive."
- BOOT0 shares pin 36 with PA14/SWCLK. Sec 3.5: "The boot pin is shared with a standard GPIO and can be enabled through the boot selector option bit." Table 12 note 6: "Upon reset, these pins are configured as SW debug alternate functions, and the internal pull-up on PA13 pin and the internal pull-down on PA14 pin are activated." The data sheet does not say more (option-bit names, sampling instant): see RM0444 / AN2606, not read here.
- PA11/PA12 can be replaced by PA9/PA10 via SYSCFG_CFGR1 (Table 12 note 5); the figure prints them "PA11 [PA9]", "PA12 [PA10]".
- UCPD dead-battery (Table 12 note 4): "Upon reset, a pull-down resistor might be present on PA8, PB15, PD0, or PD2, depending on the voltage level on PA9/PC6, PA10/PB0, PD1, and PD3, respectively. In order to disable this resistor, strobe the UCPDx_STROBE bit of the SYSCFG_CFGR1 register during start-up sequence."
- PC13-PC15 sit behind the backup power switch (3 mA): max 2 MHz / 30 pF, not to be used as current sources (Table 12 note 1).
- Bootloader interfaces (sec 3.5): USART on PA9/PA10, PC10/PC11 or PA2/PA3; I2C on PB6/PB7 or PB10/PB11; SPI on PA4-PA7 or PB12-PB15.

KiCad 10 `STM32G081CBUx` symbol, compared pin by pin (scripted) with this table: **numbering identical** for pins 1-48, and the symbol's pin 49 "VSS" (passive) is the exposed pad. 36 of 48 names are identical; the other 12 differ only in style: pins 2/3/8/9/10/36 drop the "-OSC32_IN", "-OSC32_OUT", "-OSC_IN", "-OSC_OUT", "-NRST", "-BOOT0" suffixes; 6/7 are "VDD"/"VSS" (not "VDD/VDDA"/"VSS/VSSA"); 29/32 are "PA9/UCPD1_DBCC1"/"PA10/UCPD1_DBCC2"; 33/34 are "PA9/PA11"/"PA10/PA12" (for "PA11 [PA9]"/"PA12 [PA10]"). Every I2C, SPI, USART, LPUART, TIM, ADC, DAC and SWD function listed above is among the symbol's alternates, but NRST (pin 10) and BOOT0 (pin 36) are not. VREF+ is typed `input`, VSS `power_in`. KiCad 10 has no 48-pin STM32G071 symbol of its own. The symbol's footprint, QFN-48-1EP_7x7mm_P0.5mm_EP5.6x5.6mm, matches Table 83 (EP 5.6 mm typ).

## TMP117: TMP117AIDRVR (WSON-6 DRV, 2 x 2 mm, 0.65 mm pitch, thermal pad)
Source: datasheets/tmp117.pdf, TI SNOSD82D (revised September 2022): p.4 Figure 5-1 and Table 5-1; p.5 6.3 ROC;
p.21 Table 7-2; p.33-35 sections 8.2.1, 9, 10.1.
Cross-checked: pin figure (p.4 Figure 5-1, DRV top view) against pin table (p.4 Table 5-1, WSON column): all 6
numbers and names agree.

| Pin | Name | Kind | Range (V) | Function |
|---|---|---|---|---|
| 1 | SCL | input | | Serial clock |
| 2 | GND | ground | | Ground |
| 3 | ALERT | output | | Alert or data-ready; open-drain, needs pull-up |
| 4 | ADD0 | input | | Address select: GND, V+, SDA or SCL |
| 5 | V+ | power_in | 1.8-5.5 | Supply voltage |
| 6 | SDA | bidir | | Serial data, open-drain; needs pull-up |
| EP | Thermal Pad | nc | | Not connected to device ground; unsoldered, floating or grounded |

I2C address (p.21 Table 7-2, 7-bit): ADD0 to GND 0x48, to V+ 0x49, to SDA 0x4A, to SCL 0x4B.

Notes:
- V+ ROC: "Supply voltage, TA = -55 °C to 150 °C 1.8 3.3 5.5 V"; 1.7 V min only for TA = -55 to 70 °C. The table
  uses 1.8 V. POR 1.6 V rising, brownout 1.1 V falling; 1.5 ms power-up. No sequencing requirement stated.
- ALERT: "open-drain output [that] requires a pullup resistor". Active low by default (config register POL bit
  resets to 0 = active low). Can be left floating or grounded when unused. Pull-ups on SDA/ALERT: 5 kOhm
  recommended, "larger than 2 kΩ".
- I/O pins: ROC "VI/O SCL, SDA, ALERT and ADD0 0 ... 5.5 V", with no tie to V+. So ALERT and SDA may be pulled up to
  a rail above V+ (up to 5.5 V). The sheet says nothing about bus pins while V+ is off (open question if the TMP117
  can be unpowered on a live bus).
- Thermal pad: "not connected to the device ground and should be left unsoldered for best measurement accuracy.
  If the thermal pad is soldered, it must be left floating or grounded."

## TLV9064: TLV9064IPWR (TSSOP-14 PW, 5.0 x 4.4 mm body, 0.65 mm pitch)
Source: datasheets/tlv9064.pdf, TI SBOS839N (revised July 2026): p.8 Figure 5-13 and Table 5-5 (SOIC, TSSOP
column); p.10 6.3 ROC; p.13 6.10 Electrical Characteristics; p.22 7.3.1-7.3.2.
Cross-checked: pin figure (p.8 Figure 5-13, D or PW top view) against pin table (p.8 Table 5-5, SOIC/TSSOP
column): all 14 numbers and names agree.

| Pin | Name | Kind | Range (V) | Function |
|---|---|---|---|---|
| 1 | OUT1 | output | | Output, channel 1 |
| 2 | IN1- | input | | Inverting input, channel 1 |
| 3 | IN1+ | input | | Noninverting input, channel 1 |
| 4 | V+ | power_in | 1.8-5.5 (total, V- = 0) | Positive supply |
| 5 | IN2+ | input | | Noninverting input, channel 2 |
| 6 | IN2- | input | | Inverting input, channel 2 |
| 7 | OUT2 | output | | Output, channel 2 |
| 8 | OUT3 | output | | Output, channel 3 |
| 9 | IN3- | input | | Inverting input, channel 3 |
| 10 | IN3+ | input | | Noninverting input, channel 3 |
| 11 | V- | ground | | Negative supply or ground (single supply) |
| 12 | IN4+ | input | | Noninverting input, channel 4 |
| 13 | IN4- | input | | Inverting input, channel 4 |
| 14 | OUT4 | output | | Output, channel 4 |

Notes:
- Supply ROC: "VS Supply voltage (VS = [V+] – [V–]) 1.8 5.5 V". The range is the total supply, so V+ = 1.8-5.5 V
  only when V- is grounded. Absolute max is 6 V.
- Input common-mode range: (V–) – 0.1 to (V+) + 0.1 V (ROC and EC). Rail-to-rail inputs, with a crossover region
  around (V+) – 1.4 V to (V+) – 0.8 V. Rail-to-rail output: within 20 mV of the rails with 10 kOhm and 5.5 V
  supply, 60 mV with 2 kOhm.
- The inputs are diode-clamped to the rails. If an input is driven while the part is unpowered, current flows
  through the clamp: keep it to 10 mA or less. No sequencing rule is stated.
- Kinds input/output follow the sheet's I/O TYPE column. The sheet's minus signs are written as ASCII "-".

## ETC1-1-13: MACOM ETC1-1-13TR (5-pin SMD 1:1 transmission-line transformer)
Source: datasheets/etc1-1-13.pdf, MACOM DS-ETC1-1-13 Rev. V12: p.1 Pin Configuration table and Functional
Schematic; p.3 Recommended Board Layout / Footprint, Outline Drawing, Application Circuit.
Cross-checked: pin table (p.1) against the Functional Schematic (p.1) and the Outline Drawing TOP view (p.3):
pins 1 and 2 on one side (1 top), pins 5, 4, 3 on the other (5 top). All 5 agree.

| Pin | Name | Kind | Range (V) | Function |
|---|---|---|---|---|
| 1 | Primary Dot | passive | | Primary, dotted end; DC path to pin 5; grounded in the app circuit |
| 2 | Primary | passive | | Primary; DC path to pin 3; unbalanced input in the app circuit |
| 3 | Secondary | passive | | Secondary; balanced output with pin 5 |
| 4 | Not Connected (ground) | nc | | No internal connection; sheet says "(ground)", layout grounds it |
| 5 | Secondary Dot | passive | | Secondary, dotted end; balanced output with pin 3 |

Land pattern (p.3; mm; origin at the pattern centre; top view; +x toward pins 5/4/3; +y toward pins 1/5).
Every pad is 1.40 (x) by 0.76 (y).

| Pad | x | y |
|---|---|---|
| 1 | -1.715 | +1.27 |
| 2 | -1.715 | -1.27 |
| 3 | +1.715 | -1.27 |
| 4 | +1.715 | 0 |
| 5 | +1.715 | +1.27 |

Printed on the drawing: 4.83 across the outer pad edges, 3.30 top-to-bottom outer edges, 1.27 pitch, pad 1.40 x
0.76. Derived: the column centres ±1.715 and the 2.54 between pins 1 and 2. I checked by pixel measurement that
all five pads are the same size and that the printed numbers agree with each other at one scale (within 1%). The
drawing has no pad numbers. I assigned them from the TOP view, and the GCPW layout picture beside it agrees: pins
1 and 4 in ground copper, pin 2 the input trace, pins 5 and 3 the output traces.

Outline (p.3, ±0.2 mm): 3.94 across the terminals, 3.83 body along the rows, 2.75 tall (0.64 base). BOTTOM view:
body 2.79 between the terminal columns, terminals protrude 0.51, terminals 0.76 long, terminal centres 0.64 /
1.91 / 3.18 from the body end.

Notes:
- No supply pins. Max ratings: 250 mW RF, 30 mA DC, -55 to +85 °C.
- The DC paths 1-5 and 2-3 come from the Functional Schematic drawing; the text does not state them.
- Open points: the land-pattern drawing states no units (the outline's note "Dimensions in mm" sits beside it,
  and the values are inch-round mm). The BOTTOM and TOP views differ by 0.13 mm in width (2.79 + 2 x 0.51 = 3.81
  against 3.94), which is within tolerance. JLCPCB/LCSC's copy could not be downloaded to compare revisions.

## QTH-020-01-F-D-DP-A: Samtec QTH-020-01-F-D-DP-A-K-TR (SYZYGY TXR-2 pod connector)
Source: datasheets/Syzygy-Specification-V1p1p1.pdf (v1.1.1): p.9 Figure 2, p.12 Table 4 (TXR-2), p.13 Table 5
(TXR-4), p.14 Table 6, p.21 Figure 6, p.24 Table 9, p.25 4.3. Opal Kelly pcb-templates (commit 0a54cb2):
- footprint `datasheets/syzygy-github/pcb-templates/KiCAD/lib/SYZYGY.pretty/QTH-020-01-F-D-DP-A.kicad_mod`
- symbol `datasheets/syzygy-github/pcb-templates/KiCAD/lib/SYZYGY.lib` (`SYZYGY_TXR-2`, `SYZYGY_TXR-4`; the TXR
  template schematic `KiCAD/SZG-TEMPLATE-TXR/SZG-TEMPLATE-TXR.kicad_sch` uses `SYZYGY_TXR-4`)
- 3D model `datasheets/syzygy-github/pcb-templates/KiCAD/3D/QTH-020-01-F-D-DP-A.stp`

Samtec drawings fetched for the check: `datasheets/samtec_qth-xxx-xx-x-d-dp-xx-footprint.pdf` (Recommended PCB
Layout, Rev H) and `datasheets/samtec_qth-xxx-xx-x-d-dp-xx-mkt.pdf` (part drawing, Rev K).

Cross-checked: spec Table 4 against the symbol, by script: all 40 numbers agree (TXR-4 against Table 5 as well).
Footprint pads against Samtec's Rev H layout: every dimension agrees. Pin-1 position against spec Figures 2 and 6,
and against the template PCB placement: they agree.

Footprint (library coordinates, mm, +y down, front view; the pod mounts it on **B.Cu**):
- Signal pads: 40 SMD pads, 0.30 x 1.45. Odd pins 1-39 sit at y = -3.09 and even pins 2-40 at y = +3.09, with
  pin 2k-1 above pin 2k. x runs -7.25, -6.75, -5.75, -5.25, -4.25, -3.75 ... 6.25, 6.75: 0.5 mm inside a pair,
  1.5 mm pair to pair (DP spacing: every third 0.5 mm position empty). The field is 0.25 mm off-centre toward pin
  1, as in Samtec's drawing.
- Ground blade: four SMD pads all numbered **0**: 2.54 x 0.64 at x = ±8.44, and 4.70 x 0.64 at x = -3.17 / +3.18,
  all on y = 0. They map to the symbol's single pin 0 "GND".
- Holes: 2 NPTH Ø1.02 at (±9.24, -2.03), the -A alignment pins, on the pin-1 side. Also 2 plated "MH" holes,
  Ø0.8 drill / 1.2 pad, at (±10.845, -0.5), with no net in the template.
- On the pod: flipped to the back, pin 1 lands at the left in a top-down view, on the row nearer the pod body.
  The connector centre is 7.00 mm from the carrier-side edge and on the pod's centre line (spec Figure 6; the
  template PCB matches).

| Pin | Name | Kind | Range (V) | Function |
|---|---|---|---|---|
| 0 | GND | passive | | Ground blade: 4 footprint pads, all numbered "0" |
| 1 | SCL | passive | | C2P: I2C clock for SYZYGY DNA |
| 2 | +5V | passive | | C2P: 5 V +-10 % from carrier (symbol: "5V") |
| 3 | SDA | passive | | C2P: I2C data for SYZYGY DNA |
| 4 | R_GA | passive | | C2P: geographical address resistor |
| 5 | RX0P | passive | | P2C: lane 0 RX P (pod drives) (symbol: "RX0p") |
| 6 | TX0P | passive | | C2P: lane 0 TX P (host drives) (symbol: "TX0p") |
| 7 | RX0N | passive | | P2C: lane 0 RX N (pod drives) (symbol: "RX0n") |
| 8 | TX0N | passive | | C2P: lane 0 TX N (host drives) (symbol: "TX0n") |
| 9 | RX1P | passive | | P2C: lane 1 RX P (pod drives) (symbol: "RX1p") |
| 10 | TX1P | passive | | C2P: lane 1 TX P (host drives) (symbol: "TX1p") |
| 11 | RX1N | passive | | P2C: lane 1 RX N (pod drives) (symbol: "RX1n") |
| 12 | TX1N | passive | | C2P: lane 1 TX N (host drives) (symbol: "TX1n") |
| 13 | REFCLKP | passive | | P2C: transceiver reference clock P (symbol: "REFCLKp") |
| 14 | S0 | passive | | BIDIR: single-ended I/O at VIO |
| 15 | REFCLKN | passive | | P2C: transceiver reference clock N (symbol: "REFCLKn") |
| 16 | S1 | passive | | BIDIR: single-ended I/O at VIO |
| 17 | S2 | passive | | BIDIR: single-ended I/O at VIO |
| 18 | S3 | passive | | BIDIR: single-ended I/O at VIO |
| 19 | S4 | passive | | BIDIR: single-ended I/O at VIO |
| 20 | S5 | passive | | BIDIR: single-ended I/O at VIO |
| 21 | S6 | passive | | BIDIR: single-ended I/O at VIO |
| 22 | S7 | passive | | BIDIR: single-ended I/O at VIO |
| 23 | S8 | passive | | BIDIR: single-ended I/O at VIO |
| 24 | S9 | passive | | BIDIR: single-ended I/O at VIO |
| 25 | S10 | passive | | BIDIR: single-ended I/O at VIO |
| 26 | S11 | passive | | BIDIR: single-ended I/O at VIO |
| 27 | S12 | passive | | BIDIR: single-ended I/O at VIO |
| 28 | S13 | passive | | BIDIR: single-ended I/O at VIO |
| 29 | S14 | passive | | BIDIR: single-ended I/O at VIO |
| 30 | S15 | passive | | BIDIR: single-ended I/O at VIO |
| 31 | S16 | passive | | BIDIR: single-ended I/O at VIO |
| 32 | S17 | passive | | BIDIR: single-ended I/O at VIO |
| 33 | P2C_CLKP | passive | | P2C: clock pair P, pod to carrier (symbol: "P2C_CLKp") |
| 34 | C2P_CLKP | passive | | C2P: clock pair P, carrier to pod (symbol: "C2P_CLKp") |
| 35 | P2C_CLKN | passive | | P2C: clock pair N, pod to carrier (symbol: "P2C_CLKn") |
| 36 | C2P_CLKN | passive | | C2P: clock pair N, carrier to pod (symbol: "C2P_CLKn") |
| 37 | RSVD | passive | | Reserved |
| 38 | RSVD | passive | | Reserved |
| 39 | VIO1 | passive | | C2P: VIO from carrier (SmartVIO-set, +-5 %) (symbol: "VIO") |
| 40 | +3.3V | passive | | C2P: 3.3 V +-5 % from carrier |

Directions are from spec Table 6 (C2P = carrier to pod, P2C = pod to carrier). All contacts have kind passive. The symbol itself types 5V, VIO and +3.3V as power_out.

Notes:
- This pod is TXR-2. On TXR-4 (Table 5), pins 25-32 become RX3P, TX3P, RX3N, TX3N, RX2P, TX2P, RX2N, TX2N.
- Supplies (Table 9): 5V "+5.0 VDC ±10%", 3.3V "+3.3 VDC ±5%", VIO "Adjustable in 10 mV steps", "±5% for all
  voltages", and carriers are recommended to support 1.2-3.3 V. Each is limited to 2 A per port.
- Sequencing (4.3): 5V first, 3.3V with or after it, then at least 100 ms before the SmartVIO query, then VIO.
  The pod "shall not output any signals to the carrier until the VIO supply has been enabled". All pod outputs
  (RX, REFCLK, P2C_CLK, S) "must remain at 0 V or in a high-impedance state until VIO has reached a "good" state".
- Unused RX pins: "connect unused pins to ground". Unused TX pins: "leave these pins unconnected". The carrier
  has no AC coupling; "Peripherals shall provide AC-coupling".
- -K-TR variant: Samtec lists -K as a "POLYAMIDE FILM" (pick-and-place) option and -TR as tape and reel. The
  Rev H layout covers "QTH-XXX-XX-X-D-DP-XXX", so -K-TR uses the same land pattern. Samtec's "No OF POSITIONS
  -020 ... (PER ROW)" with DP gives 40 signal contacts, which matches the spec and the template.
- Open questions:
  1. The plated "MH" holes are not in Samtec's Rev H layout, and nothing in the template connects to them. Spec
     Figure 6 draws small circles there but neither dimensions nor explains them. Find out what they are for
     before copying them.
  2. The tables spell pin 39 "VIO1"; Table 6 calls it "VIO".

## 74LVC1G17: TI SN74LVC1G17DCKR (SC-70-5 DCK)
Source: datasheets/sn74lvc1g17.pdf, TI SCES351Y (rev. Oct 2025). Pin figure and table p.3; ROC p.5.
Cross-checked: DCK pin figure (p.3) against the Pin Functions table (p.3, DBV/DCK/DRL/DPW column): all 5 agree.

| Pin | Name | Kind | Range (V) | Function |
|---|---|---|---|---|
| 1 | NC | nc | | No internal connection |
| 2 | A | input | | Schmitt-trigger input |
| 3 | GND | ground | | Ground |
| 4 | Y | output | | Output, Y = A |
| 5 | VCC | power_in | 1.65-5.5 | Supply |

Notes:
- VCC ROC 1.65-5.5 V. The inputs may go to 5.5 V at any VCC. Ioff: "allows voltages on the inputs and outputs when
  VCC is 0V". No sequencing rule.
- Stock: TI's C10425 showed 0 on 2026-11-22. TI's in-stock SC-70-5 part is SN74LVC1G17QDCKRQ1, C205900 (30k, Q1
  grade). Its data sheet has not been transcribed here.

## 74LVC1G08: TI SN74LVC1G08DCKR, LCSC C7832 (SC-70-5 DCK)
Source: datasheets/sn74lvc1g08.pdf, TI SCES217AA (rev. Aug 2026). Pin figure and table p.3; ROC p.5.
Cross-checked: DCK pin figure (p.3) against the Pin Functions table (p.3, DBV/DCK/DRL/YZP column): all 5 agree.

| Pin | Name | Kind | Range (V) | Function |
|---|---|---|---|---|
| 1 | A | input | | Input |
| 2 | B | input | | Input |
| 3 | GND | ground | | Ground |
| 4 | Y | output | | Output, Y = A AND B |
| 5 | VCC | power_in | 1.65-5.5 | Supply |

Notes:
- VCC ROC 1.65-5.5 V; VI 0-5.5 V at any VCC. Ioff (7.3.2): with VCC at 0 V "the outputs neither source nor sink
  current, regardless of the input voltages." No sequencing rule.
- C7832 is TI-made, 207,077 in stock on 2026-11-22 (JLCPCB API). C19829629 is a TECH PUBLIC part sold under the
  same number, in SOT-353.
