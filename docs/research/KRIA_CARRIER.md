# The pod on a Kria K26 board: what it adds and what it costs (2026-11-24, CLAUDE_CODE_CHAT.md Prompt 31)

The question: put the pod and a Kria SOM on one board, to use the K26's faster GTH transceivers. What does that board
need beyond the pod as designed for the Brain-1, and what does it cost against the pod plus a Brain-1?

- **Labels:** **S** = stated in the source; **I** = inferred; **E** = my estimate.
- **Sources** (saved in the git-ignored `datasheets/kria/`):
  - DS987 (K26 SOM, v1.6); UG1091 (carrier card design, v1.7); DS925 and DS891 (Zynq UltraScale+);
  - DS985 (K24); UG1090 (K26 thermal design);
  - DS986, UG1089, DS988 and UG1092 (the KV260 and KR260 kits).
- **Prices** were read from Digi-Key's product pages and AMD's shop on 2026-11-24. The earlier carrier study,
  ~/pcbs/CostasLink-PYNQ-Z2/docs/REVB_DESIGN_SPACE.md section 5.4 (2026-11-02), is corrected here where they differ.

## Which SOM

| SOM | GTH | top line rate | Digi-Key | AMD | for the pod |
|---|---|---|---|---|---|
| **K26 commercial, SM-K26-XCL2GC** (-2LE, Tj 0-85 C) | 4 lanes, 2 reference clocks (SOM240_2) | **12.5 Gb/s** (DS925 Table 99; DS891 for the SFVC784 package) S | $419.25, **0 in stock**, 26 weeks S | $325 list, 26 weeks S | the one to use |
| K26 industrial, SM-K26-XCL2GI (-2LI, Tj -40-100 C) | 4, 2 | **10.3125 Gb/s** (DS987 Table 24; AMD's web page says 12.5, the data sheet governs) S | $580.50, 0 in stock, 26 weeks S | $450 list | wider temperature, slower |
| the K26 on a **KV260 kit**, SK-KV260-G | 4, 2 | as the commercial | **$308.02, 135 in stock** S | $249 list (power supply extra) | **non-production:** no eMMC, the kit rated 0-35 C; AMD says use a production SOM for custom carriers S. It is held on jack-screw standoffs and comes off (UG1091). For two prototypes it works, unsupported I |
| the K26 on a KR260 kit | 4, 2 | | $453.28, 0 in stock S | $349 list | as the KV260's |
| K24, SM-K24-XCL2GC | **none**: 4 PS-GTR only (DS985; UG1091 marks GTH "K26 only") S | | $312.50, 14 in stock S | $250 | **ruled out**: the PS-GTRs belong to the PS's protocol blocks, not to fabric bit patterns I |
| for comparison: **Brain-1**, SZG-BRAIN1 | 4 GTP | 3.75 Gb/s | $439.95, 18 in stock (Marketplace, from Opal Kelly; 5 per 30 days) S | Opal Kelly $449.95 S | today's |

- **Only the KV260 can be bought this month.**
  - Production K26s are at 26 weeks: AMD's own shop shows no stock, and Digi-Key expects its first in January-February
    2027.
  - The SOM connector is also at 0, with 900 due at Digi-Key on 2026-12-18.

## GTH rates against the pod's clock parts

GTH PLLs (DS925) S:
- **CPLL:** 4-8.5 Gb/s at output divider 1.
- **QPLL1:** 8-12.5 Gb/s (K26C) or 8-10.3125 Gb/s (K26I).
- **Reference clocks:** 60-820 MHz in. The SOM AC-couples the reference clocks; it does not AC-couple the data lanes (UG1091).

| rate | pod clock parts | added parts a board | notes |
|---|---|---|---|
| 5 Gb/s | as now: LMX2572 to 6.4 GHz, ADCLK944 to 6.2 GHz, NB7V52M | none | CPLL; GTH reference 156.25 MHz (5000 / 32) |
| **6 Gb/s** | as now | **none** | the fastest without new clock parts. CPLL, reference 187.5 MHz. Retune the stub section and the edge launch (designed for 3.75 GHz) |
| 10 Gb/s | **LMX2594 or LMX2595** for the LMX2572; a 10 GHz fan-out or splitter for the ADCLK944 (it stops at 6.2 GHz) | about +$80-110: LMX2595 $79.63 (JLCPCB, 87 in stock) or LMX2594 $94.55 (2 in stock), less the LMX2572's $13.27; fan-out E | the NB7V52M's guaranteed limit (10 Gb/s, typical 12: its data sheet) |
| 12.5 Gb/s (K26C only) | the above, and flip-flops past the NB7V52M: HMC853LC3 | about +$550-600: HMC853LC3 $233.54 each at JLCPCB (0 in stock), two a board, and a -3.3 V rail | not worth it (docs/research/LINE_RATE.md: under 1 dB more than 10 Gb/s in rows C and D) |

## What the one board needs beyond the pod

**Goes away:**
- the SYZYGY TXR-2 connector (QTH-020, $9.00);
- the R_GA divider;
- the SYZYGY DNA answers in the pMCU (harmless if left).

**Added:**

| block | parts | each board | source |
|---|---|---|---|
| SOM connectors | 2 x Samtec **ADM6-60-01.5-L-4-0-A**. UG1091 still names -4-2-A, now obsolete; -0 is the ball-less termination, so check Samtec's footprint against UG1091's stencil | $39 (Digi-Key $19.60 each; 0 in stock, 900 due 2026-12-18; JLCPCB 0): **consigned** | DS987 S; DK S |
| SOM mounting | 4 x Samtec **JSOM-0515-01** jack-screw standoffs, 5 mm | $20 (Digi-Key $5.02; not at JLCPCB) | UG1091 S |
| | **press-fit at 350 lbf:** an arbor press after assembly. Not soldering, but a step JLCPCB does not do | | S |
| cooling | a heat sink and thermal pad (bond line < 0.5 mm, about 5 W/mK) | $15-30 E | UG1090: the bare spreader manages only about 6.8 W at 35 C ambient; the SOM is 7.5 W typical, 15 W maximum S |
| power in | one buck from the drone's supply to 5 V at about 6 A: VCC_SOM up to 3 A (4.75-5.25 V, 50 mV p-p) and the pod's 1.6 A. Also a 3.3 V buck at 2 A for the pod's +3V3 (the Brain-1 supplied both) | $8-12 (TPS56637 $2.79 at JLCPCB, inductors, capacitors) | DS987 Table 18 S |
| PL bank supplies | one HD bank at 3.3 V (the S lines: TX_EN, ALERT_N, PPS, RX_SEL, GNSS_EN) and one HP bank at 1.8 V (P2C_CLK as LVDS). Each sits behind a load switch enabled by VCCOEN_PL_M2C; unused banks' VCCO pins are tied (UG1091) | $3-5 | S |
| sequencing | the carrier drives PWROFF_C2M_L only after 5 V is stable, and holds it at least 2 s before releasing it after an off (or the sequencer locks until the 5 V is removed). Also PS_POR_L, PS_SRST_C2M_L, the MODE straps (QSPI 0010, eMMC 0110) and a reset supervisor | $1-3 | UG1091 S |
| SOM current | INA260 on VCC_SOM, as AMD's carriers use | $3-5 | DS986 S |
| Ethernet (the Brain-1 has GbE) | DP83867 (AMD's PHY) on GEM3 RGMII, MIO64-75, 1.8 V I/O; 25 MHz crystal; RJ45 with magnetics (HR911105A) | about $10 (DP83867 $6.28, RJ45 $1.72) | UG1089 / device trees S; JLCPCB S |
| console and JTAG | UART1 on MIO36/37 and a 1.8 V JTAG header, with an external cable ($1). Or an on-board FT4232HL USB bridge, as AMD's kits have | $1, or $17 (FT4232HL $13.65) | UG1091 S |
| boot | QSPI and eMMC are on a production SOM. A **microSD socket** is needed if a KV260's SOM (no eMMC) is used | $1 | S |
| misc | straps, LEDs, passives | about $5 E | |
| **total added parts** | | **about $106-147** | |

**No change:**
- **The GTH lanes** take the pod's TX0/TX1 and RX0/RX1 pairs and its REFCLK and P2C_CLK, which the LMK1D1204 already
  makes.
- **To check:** the rev B RX muxes are DC-coupled and rely on the GTP's termination for their bias. The GTH's receive
  termination and common mode differ, so the coupling may change.

**The SOM's own power, mass and size:**
- **Power:** 7.5 W typical (15 W maximum), against the Brain-1's 4.5-18 V input. The Brain-1's own draw is not in
  our notes.
- **Mass:** 58 g, and the heat sink adds to it. The Brain-1 is 60.35 g.
- **Size:** 77 x 60 x 10.9 mm, against the Brain-1's 115 x 75 mm.
- **On a drone:** that is 5-10 W more from the battery than the Brain-1 path, and a heat sink in the prop wash.

## Cost against the pod and a Brain-1

A board for each flying unit, in an order of 5 boards with 2 assembled, as build/COST_ESTIMATE.md. All E, built from
the prices above.

| | pod + Brain-1 (today) | the one Kria board |
|---|---|---|
| the pod's circuitry, assembled | $832-875 (build/COST_ESTIMATE.md) | $823-866 (less the SYZYGY connector) |
| carrier parts | | $106-147 |
| JLCPCB extras (about 25 more Extended codes at $2.70; a larger board, likely 6 layers, about 190 cm2 against 120; 35 % duty and shipping on them) | | $95-215 |
| the FPGA | Brain-1 $440-450 (in stock) | K26C: AMD $325 or Digi-Key $419 (26 weeks); or a KV260's SOM, $308 (in stock, non-production) |
| **each flying unit** | **$1,272-1,325** | **$1,330-1,650** |
| difference | | **about +$60 to +$320 a unit**, at 5-6 Gb/s |
| for 10 Gb/s | | about +$80-110 more (the PLL and fan-out) |
| for 12.5 Gb/s | | about +$550-600 more (the flip-flops) |

**The money is small. The costs that matter are elsewhere:**
- **Lead time.** A production K26 is 26 weeks, much like the ECP5-5G's 40. Only a KV260's non-production SOM is in
  stock.
- **The design work:**
  - the carrier blocks (sequencing, Ethernet, console);
  - a new thermal layout: a 7.5 W SOM beside the 65 C zone, whose 35 critical parts are held within +-1.53 C
    (sim/THERMAL_LAYOUT.md). The Brain-1's heat is on another board today;
  - **rev B's routing, under way, starting again on a larger board;**
  - the gateware's port from GTP to GTH;
  - Kria's Linux.
- **Battery:** 5-10 W more on the drone.

## If it is Kria: two boards rather than one

A small K26 carrier with a SYZYGY TXR-4 socket keeps the pod as it is: its thermal layout, its routing and the Brain-1
as a fallback.
- **The carrier has no RF on it.** It is the carrier the CostasLink study already planned (option D of
  REVB_DESIGN_SPACE.md section 5.4).
- **To check:** the TXR connector's rating at 6-10 Gb/s.
- **Cost:** about the same as the one board, plus a second bare board, a few dollars.
- **I would build this, not the one board.**

## What a faster rate buys CHORD

Little. See sim/patterns_instrument/README.md, "Does the Brain-1 hold CHORD back?" (2026-11-25).
- **With row D as built**, 3.75 to 10 Gb/s gains 2 dB of folded power and 9 dB at the worst line.
- **An LFCV-1450+ on row D** gains 25-29 dB and 17-20 dB at any rate. That holds even with no CHORD anti-alias filter at
  all.
- **So CHORD, the first target, gives no reason to leave the Brain-1.**

## Updates, 2026-11-25 (Prompt 38; files in the git-ignored docs/datasheets/)

- **Mouser** (Jason's screenshot, "Mouser SM-K26 2026-11-25.webp"):
  - SM-K26-XCL2GC: 0 in stock, 1,723 on order, $470.52;
  - SM-K26-XCL2GI: 0 in stock, 3,010 on order, $580.49.
  - Mouser has none either.
- **The connector** (Samtec blog, 2025-12-04, saved as a PDF; Samtec drawings for ASP-246100-01, ADM6 and ADF6):
  - Solder-ball terminations (-1/-2) ended for new customers on 2025-09-25.
  - **For a new carrier use ASP-246100-02, which is the ADM6-60-01.5-L-4-0-A** (solder column). ASP-246100-01 copies
    the old -4-2-A for existing designs.
  - **The PCB footprint is unchanged, but the -0 needs a larger rectangular stencil aperture.** The drawing's
    "recommended stencil layout" gives it, with a 0.127 mm stencil. This closes the question UG1091's stencil left open.
- **AMD's KR260 carrier schematic** (xtp743, sck-kr rev A02, 2021-10-15; Jason fetched it). This answers "power
  regulators: unknown" above:
  - six MPS MP8904 switching regulators, some enabled by VCCOEN_PS_M2C / VCCOEN_PL_M2C;
  - an MP8772 regulator and an MP5016 eFuse;
  - a TPS3430 supervisor and an INA260 on VCC_SOM;
  - four DP83867CS Ethernet PHYs, a USB5744 hub, two USB3320 ULPI PHYs, and a TCA9546A and PCA9306 for I2C;
  - the connectors as ADM6-60-01.5-L-4-2-A-TR, the old ball version.
  - (Part list from the PDF's text; the regulators' roles are inferred from their pins.)

