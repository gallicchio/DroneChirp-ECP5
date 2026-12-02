# Consigned parts: what opening the floodgates would buy

2026-11-23. Jason asked: "If we were to open the floodgates to consigned parts, how much better could we do overall
on everything else?" Until now every part had to be in JLCPCB's stock. This survey assumes parts can come from
Digi-Key, Mouser or the maker and be consigned to JLCPCB.

Two related questions are handled elsewhere and are not repeated here:
- integrated filters in place of the LC filter rows;
- the logistics and fees of consignment.

The question is judged by the board's main goal: the signal at the antenna in flight should match the lab
calibration. For each block this survey gives:
- the current part's weakness for that goal;
- the consignable alternatives;
- what each would buy at the jack, as phase at 1.5 GHz, dB, stock and cost;
- whether it is worth doing.

The figures come from [`lab_to_flight.py`](lab_to_flight.py), which also draws the figure below. It re-uses the zone
and rail models of `sim/PATH_MODEL.md` section 5 and `build/power_paths.json`; it does not re-run them.

Prices and stock were read on 2026-11-23: Digi-Key US product pages, and JLCPCB through `tools/jlc_query.py`. Mouser's
pages timed out on every attempt, so there are no Mouser figures. The vendor PDFs are in the git-ignored
`datasheets/consigned/`, with text copies in `datasheets/txt/`. "`NOTES.md` item n" is
`design_reviews/2026-11-22_Claude-Opus-5.5/NOTES.md`.

## Headline

**Consignment buys stock security, and little of the lab-to-flight figure.**

- **Why it buys little.**
  - The terms that limit the figure most are the flip-flop's and the PLL's unpublished drifts. No part sold today
    publishes them at a sane price.
  - The two best fixes, the LTC6957-1 and thin-film set resistors, are already in JLCPCB's stock.
- **What consignment does buy:**
  - **stock:** the flip-flop, the SYZYGY connector, and the squarer, which ADI discontinued;
  - **two rev-B improvements:** a detector specified down to 10 MHz, and band switches with half the drift and no
    -3.3 V rail. Both also cost less than the parts they replace.

![lab-to-flight budget by term](../../docs/images/consigned_parts/lab_to_flight_budget.png)

**The top five changes, and what they do:**

| | change | lab to flight at 1.5 GHz | stock | cost a board |
|---|---|---|---|---|
| 1 | LTC6957-2 → **LTC6957-1** (JLCPCB C689884), and a lifetime buy | squarer 0.63° → 0.05° | the whole LTC6957 family is discontinued: JLCPCB's 54 (-1) and 222 (-2) are the last stock | -$3.59 |
| 2 | **thin-film set resistors** on the three TPS7A9401s (JLCPCB-stocked) | rails 1.56° → 0.64° (bound); 0.015 → 0.006 dB | - | +$0.08 |
| 3 | **consign NB7V52MMNTXG** from Digi-Key | none: no better flip-flop exists | 24 at JLCPCB → 983 + 216 at Digi-Key | about -$20 in parts, before consignment fees |
| 4 | **measure** the LMX2572 and NB7V52M, and add the PLL to the budget | the PLL is likely the largest term: 0.88° by its sibling's +2.5 ps/°C | - | - |
| 5 (rev B) | **ADL5904** detectors and **PE42540** switches, consigned | switches 0.0030 → 0.0014 dB; the detector specified at 10 MHz; no -3.3 V charge pump | 26,898 and 310 at Digi-Key | about -$25 |

**Lab to flight, all terms** (zone ±0.65 °C; regulators going from 25 °C to -10 °C; worst case per term):

| | phase at 1.5 GHz: sum / RSS | of which the zone's chips | magnitude: sum / RSS |
|---|---|---|---|
| today, as `PATH_MODEL.md` budgets it (no PLL term) | 2.89° / 1.41° | 1.08° ("about 1°") | 0.047 / 0.030 dB |
| today, with the PLL's likely drift added | 3.77° / 1.66° | 1.96° | 0.047 / 0.030 dB |
| recommended (changes 1-4) | 2.27° / 1.11° | 1.38° | 0.039 / 0.027 dB |
| ceiling: everything consignment can buy | 0.78° / 0.47° | 0.51° | 0.031 / 0.026 dB |

The ceiling adds four things to the recommended set:
- an ADF4377 for the 3.75 GHz clock;
- LT3045s with ADR4525B references on the rails;
- PE42540 switches;
- a PE43704 attenuator.

**What limits the figure.**
- **Magnitude.** Every case is held near 0.03 dB by one number: the NB7V52M's output-swing **bound** (0.0255 dB over
  ±0.65 °C). It comes from the data sheet's process limits, not from a temperature coefficient, and no part on the
  market publishes a better one.
  - The same maker's SiGe flip-flop NBSG53A does publish its swing at three temperatures. If the NB7V52M behaves like
    it, the recommended set holds **0.008 dB RSS**, and the ceiling 0.003 dB.
- **Phase.** In the recommended case the largest phase terms are the PLL (0.88°, from its sibling's figure), the
  NB7V52M's two bounds, and the jack. Measuring the NB7V52M and the PLL on the first board is the lever, not
  buying parts.
- **The newest thermal layout.** `sim/THERMAL_LAYOUT.md`'s s84 holds the reference input to 0.92 °C and the PLL to
  0.87 °C, not 0.65 °C. Multiply the zone's terms by 1.4 for it.

**What a degree is worth here.** Every clock-chain term above is a pure delay, common to both channels except for the
two flip-flops:
- 1° at 1.5 GHz is 1.85 ps, or 0.56 mm of path;
- a drone position known to 1 cm is 33 ps, or 18°.

So these terms matter only for an absolute phase referenced to the GPSDO with millimetre positioning. They cancel in
an interferometer's cross-correlations.

## The ranked table

"Cost a board" is the change in parts cost for one assembled board: Digi-Key's 10-piece price against JLCPCB's for
consigned parts. It leaves out consignment handling, which the other survey covers.

| # | block | current part | its weakness for this goal | best alternative | improvement in this board's terms | cost a board | layout impact | recommendation |
|---|---|---|---|---|---|---|---|---|
| 1 | reference squarer | LTC6957-2 (LVDS) | **published** 1.8 ps/°C at the 10 MHz filter setting, the largest published delay drift in the chain. **Discontinued** with its whole family (ADI PDN 23_0089: last buy 17 Aug 2024, last ship 16 Jul 2025); Digi-Key lists every variant as obsolete with no stock | **LTC6957-1** (LVPECL), the same die family: 0.15 ps/°C. JLCPCB C689884, 54 in stock, $21.42 | 0.63° → 0.05° over ±0.65 °C (0.89° → 0.07° at s84's 0.92 °C). Supply: 50 ps/V max against 60 | -$3.59 | the same MSOP-12 and pins (OUT1± on 10/11); LVPECL needs a pull-down or 50 Ω-to-(V+ - 2 V) termination on each leg of the output used, and about 15 mA more (one output: 15 mA plus about 25 mA in its termination, against the -2's 26 mA) | **Yes, and buy a lifetime stock now** (JLCPCB's 54 of the -1 are the only new ones anywhere). The PDN names an "ADF6957" as a future pin-compatible part; I found no data sheet for it |
| 2 | regulators | TPS7A9401, R_NR/SS thick film (±100 ppm/°C) | the set resistor's tempco, not the regulator's, sets most of the rails' drift from lab to flight: +2V5_CML moves up to 0.33 mV/°C. Through the NB7V52M's 164 ps/V bound and the LTC6957's 60 ps/V maximum that is 1.56° | **thin film** 0.1 %, ±25 ppm/°C: RT0402BRD0722KL (C326601, 34,428 stocked), RT0402BRD0716K9L (C852560, 5,389). TI's own advice (TPS7A94 section 8.1.10) | rails' phase bound 1.56° → 0.64°; +2V5_CML level 0.015 → 0.006 dB | +$0.08 | none | **Yes.** Ceiling: an LT3045 (C666577) with its SET driven by an ADR4525B (C403914, 2 ppm/°C) gives 0.02° and 0.0002 dB, for about +$11 a rail and a new footprint. Do it on +2V5_CML only if the bench shows the NB7V52M near its 164 ps/V bound |
| 3 | retiming flip-flop | NB7V52MMNHTBG | stock: **24** at JLCPCB. Delay tempco, delay vs VCC and swing tempco unpublished; their bounds (0.42°, 1.07° through the rail, 0.0255 dB) are the largest unknowns | **the same die from Digi-Key**: NB7V52MMNTXG, 983 in stock, $16.84 at 10; NB7V52MMNG, 216 in stock, $17.98 | stock only; the figures stay bounds. No alternative publishes them: HMC723LP3E ($139.95, 0 stock, -3.3 V, publishes only output swing vs supply); SY58052AU end of life; NBSG53A end of life | about -$20 | none (same QFN-16) | **Yes, consign.** Measure delay and swing against zone temperature and +2V5_CML on the first board |
| 4 | PLL | LMX2572 | REF-to-RFout delay drift **unpublished, and missing from today's budget**. Its sibling LMX2594 states "+2.5 ps/°C": 0.88° over ±0.65 °C, the largest phase term. Supply sensitivity unpublished | ADF4377 (0.03 ps/°C published; 800 MHz-12.8 GHz, so the LMX2572 must stay for the 117.1875 MHz) or ADF4382A (0.06 ps/°C) | 0.88° → 0.01° | +$150-200 (ADF4377, Digi-Key regional pages; 118 in stock) plus a second PLL's parts | a second PLL in a 7 x 7 mm LGA-48, with a loop filter and a 5 V supply | **No.** Measure the LMX2572 against the zone's set point and correct it in software from the zone's sensors; add the term to `PATH_MODEL.md` |
| 5 | RMS detector | LTC5582 (pod rev A; since replaced by the ADL5904) | specified only from 40 MHz; the low band and the broadband reach 10 MHz. Its data sheet tabulates and plots nothing below 40 MHz (Note 5: "Operation over a wider frequency range is possible with reduced performance") | **ADL5904**: DC-6 GHz, specified at 10 MHz, -0.2/+0.2 dB from -40 to +85 °C at -15 dBm, 3.3 V and 3.5 mA. Digi-Key 26,898, $6.58 | the low band's and the broadband's readings become specified; 0.25 W less heat in the zone | -$17 (2 x $8.61) | LFCSP-16 3 x 3 in place of DFN-10 3 x 3. Its range bottoms at -30 dBm against the -24 dBm it would see, so the tap goes 470 → 220 Ω: -18 dBm at the detector, 0.36 dB more path loss | **Rev B.** For rev A, sweep the LTC5582 from 10 to 40 MHz on the bench and keep one calibration per band (`NOTES.md` item 2). Check the ADL5904 on the pattern's crest factor first |
| 6 | band switches | 4 x ADRF5040 (nonreflective, its data sheet's title) | +0.0017 to +0.0025 dB/°C each, the second-largest passive drift. Needs -3.3 V from the LM2776 charge pump, with 2 MHz spurs (`NOTES.md` item 7) | **PE42540** (10 Hz-8 GHz, absorptive): +0.0010-0.0012 dB/°C. No negative rail: its own generator, specified at -159 dBm/Hz, or -3.3 V on VSS_EXT for spur-free operation. Digi-Key 310, $11.95. The PE42441 is the same at $5.95 (8,482 in stock), but it is specified only from 10 MHz, the low band's very edge | switches 0.0030 → 0.0014 dB over ±0.65 °C; no charge pump | -$8 (PE42540) or -$32 (PE42441) | LGA-32 5 x 5 in place of LFCSP-24 4 x 4 in all four bank positions; re-run the masks (isolation 40 min / 45 typ dB against 44 typ) | **Rev B**, or rev A only if the -3.3 V spur estimate fails. For the spur alone, the JLCPCB-stocked LM27761 (C129351: charge pump with a post-LDO) is the smaller change |
| 7 | SYZYGY connector | QTH-020-01-F-D-DP-A-K-TR | stock: 50 at JLCPCB | the same part from Digi-Key: 95 on cut tape, $7.53 at 10; or -L- plating, 313 at $10.15 | stock only | about -$1.50 | none | **Consign when JLCPCB falls below about 10**; keep the -K pick-up pad (a tray version is fine, a non-K one is not) |
| 8 | step attenuator | PE43711 | half the passive drift: +0.0025-0.0042 dB/°C (`PARTS_STABILITY.md`), after the detector tap. Phase and supply sensitivity unpublished | PE43704 (+0.0020-0.0027 dB/°C, $27.77); ADRF5720 (+0.0017-0.0021, but ±3.3 V and $157) | 0.0025 → 0.0021 dB | +$48 (PE43704) | QFN-32 5 x 5 | **No.** The research agent's trace of the PE43711's figure 6 gives +0.0028 dB/°C at 1 GHz and +0.0032 at 2 GHz, below the +0.0042 the model uses, so today's figure may be slightly pessimistic |
| 9 | balun | ETC1-1-13 | temperature behaviour unpublished ("plots available on request") | none publishes it: MABA-007159, MABA-011082/-011108 ("on request"), Mini-Circuits TCM1-63AX+/TCM1-83X+ and Marki BALH-0003SMG (25 °C only) | nothing published to gain; the assumed bound is ±0.001-0.003 dB/°C, ±0.002 dB over ±0.65 °C | - | - | **No.** Measure it, 10 MHz-2 GHz |
| 10 | filter inductors | Murata LQW15AN/18AN/18CN | inductance tempco unpublished (assumed +25 to +125 ppm/°C) | Coilcraft 0402HP/0402DC/0603HP: **publish** +25 to +125 ppm/°C, exactly the range assumed; ±2 % at best (no ±1 %); higher Q (0402DC 10 nH: 77 at 900 MHz) | none: the published range equals the assumption. The inductors add under 0.001 dB/°C in mid-band | stock and price unverified (Digi-Key lists Coilcraft as marketplace, 0 stock) | the same 0402/0603 | **No** for lab to flight. Tolerance and Q are the filter survey's question |
| 11 | laminate | JLC04161H-7628 FR-4 | εr tempco unpublished (+150 ppm/°C assumed) | RO4350B (+50 ppm/°C, εr 3.48 ± 0.05), but **JLCPCB's Rogers boards are 2-layer only** | the laminate's phase term, 0.04°/°C → about 0.013°/°C: 0.017° over ±0.65 °C | not available in 4 layers | - | **No.** Order JLCPCB's impedance control (±10 %, ±5 % on request); it buys more than the laminate's tempco would |
| 12 | SMA jacks | BWSMA-KWE-Z001, PTFE, outside the zone | phase vs temperature unpublished for any edge SMA; PTFE has a phase transition at 18-20 °C, between a 25 °C lab and a cold flight | Bulgin RFSMACJAAA (PEI insulator, $30.71, 51 in stock): avoids the PTFE knee, but its PEI tempco is unpublished and its board-thickness option unverified | unknown; today's 0.2° (0.5° worst) assumes -150 ppm/°C over 35 °C, which already exceeds the PTFE knee's roughly -1000 to -1300 ppm | +$60 | a different launch to re-solve | **No.** Use foam over the jacks, and calibrate with the jack, cable and adapter that fly (`NOTES.md` item 27) |
| 13 | thermometers, heater transistors | TMP117 (±0.15 °C max at 65 °C), TMP1075; BCP56-16 | none for this goal: TMP117 repeatability ±1 LSB (7.8 m°C), drift ±0.03 °C after 1000 h at 150 °C. The BCP56 sits in a current loop, so its VBE drift does not matter | TMP119 (±0.09 °C max), DSBGA only | absolute accuracy only; repeatability, which is what lab to flight needs, is the same | - | WSON → DSBGA | **No** |
| 14 | clock buffers | ADCLK944 (fanout), LMK1D1204 (GTP reference) | ADCLK944 **publishes** 75 fs/°C and -3 ps/V: 0.03°. The LMK1D1204's drift reaches only the eye margin (27 % of it at worst, `power_paths.json`), never the jack | - | - | - | - | **No.** 170 and 803 at JLCPCB |

## How the numbers were made

[`lab_to_flight.py`](lab_to_flight.py) writes each term's worst case and its kind:
- **pub:** a data-sheet figure;
- **bound:** read from a data sheet's min/max limits, as `power_paths.py` does;
- **proxy:** a sibling part's published figure;
- **model:** `PATH_MODEL.md`;
- **assumed.**

Conventions:
- phase at 1.5 GHz, where 1 ps = 0.54°;
- the zone's chips over ±0.65 °C;
- the regulators, outside the zone, from 25 °C to -10 °C.

| term | today | recommended | ceiling | source |
|---|---|---|---|---|
| LMX2572, REF to RFout | 0.88° (proxy) | 0.88° | 0.011° (ADF4377) | LMX2594 SNAS696C section 7.3.12: "The variation in delay through the device also changes on the order of +2.5 ps/°C"; the LMX2572 data sheet (SNAS740B) is silent |
| LTC6957 squarer | 0.63° (pub) | 0.053° | 0.053° | LTC6957 data sheet, ΔtPD/ΔT: -2 at FILTB = FILTA = H 1.8 ps/°C; -1 0.15 ps/°C |
| NB7V52M clock-to-Q | 0.42° (bound) | 0.42° | 0.42° | NB7V52M/D Rev 5, table 5: tPD 200 typ / 350 max ps over -40..85 °C, no coefficient |
| ADCLK944 | 0.026° (pub) | 0.026° | 0.026° | ADCLK944 data sheet: tPD temperature coefficient 75 fs/°C |
| +2V5_CML rail | 1.07° (bound) | 0.46° | 0.018° | `power_paths.json`: 0.33 mV/°C worst (thick film), times the NB7V52M's 164 ps/V bound plus the ADCLK944's 5.5 ps/V |
| +3V3_RF rail | 0.49° (bound) | 0.18° | 0.005° | 0.43 mV/°C worst, times the LTC6957's 60 ps/V max (-1: 50) |
| passive path | 0.05° | 0.05° | 0.05° | `PATH_MODEL.md` section 10.4 |
| SMA jack | 0.2° (assumed) | 0.2° | 0.2° | `PATH_MODEL.md` section 5 (0.5° at -400 ppm/°C) |
| NB7V52M swing | 0.0255 dB (bound) | 0.0255 dB | 0.0255 dB | table 4: 370-650 mV at 2.5 V over -40..85 °C and process |
| +2V5_CML rail, level | 0.0147 dB | 0.0064 dB | 0.0002 dB | table 4's typical swing vs VCC, 0.032 dB per % |
| band switches | 0.0030 dB | 0.0030 dB | 0.0014 dB (PE42540) | ADRF5040 figure 12; PE42540 figure 6 |
| attenuator | 0.0025 dB | 0.0025 dB | 0.0021 dB (PE43704) | PE43711 figure 6; PE43704 figure 17 |
| rest of the passive path | 0.0015 dB | 0.0015 dB | 0.0015 dB | `PARTS_STABILITY.md` section 8 |

**Thin film on the rails.** The TPS7A9401's I_NR/SS drifts about 32 ppm/°C (its figure 6-51, as `power_paths.py`
reads it). The 0402WGF set resistor adds up to ±100 ppm/°C; thin film cuts that to ±25. The worst rail drift falls
from 132 to 57 ppm/°C: 0.33 → 0.14 mV/°C on +2V5_CML.

**References on the rails.**
- The LT3045 data sheet allows it: "the SET pin may be actively driven by an external voltage source capable of
  sinking 100µA. Connecting a precision voltage reference to the SET pin eliminates any errors present in the output
  voltage due to the reference current and SET pin resistor tolerances."
- Its figure G03 shows VOUT - VSET moving about 0.1 mV over -75 to 150 °C.
- With an ADR4525B (2 ppm/°C) the rail drifts about 5.5 µV/°C.

**The NB7V52M's sibling** (`datasheets/consigned/nbsg53a.pdf`, NBSG53A/D Rev 4, the FCBGA's table 10 and table 7).
- At -40, 25 and 70 °C its typical CLK-to-Q delay is 205, 210 and 215 ps: about 0.09 ps/°C. The QFN's table 11 does
  not change at all across temperature.
- Its typical output amplitude is 615, 610 and 605 mV: -0.0013 dB/°C.
- Those are 13x and 30x below the NB7V52M's bounds. The NB7V52M is a different and newer part, so this is a
  plausibility argument for measuring, not a figure to design to.

**The PLL.**
- The LMX2594's +2.5 ps/°C is the closest published figure for this family's delay. The LMX2572 shares the
  architecture (VCO, SYNC mode, channel dividers).
- A TI E2E study of the LMX2594 measured 2.4 ps/°C, as a web search summarised it; the PDF was not opened ([LMX2594
  Global Delay](https://e2e.ti.com/cfs-file/__key/communityserver-discussions-components-files/48/LMX2594-Global-Delay.pdf)).
- So the figure is a proxy, and it is not small.

## Block by block

### Clock chain

**LTC6957-2 (reference squarer).**
- **What it publishes.** The brief's premise needs one correction: this part's delay drift is published (typical).
  - Delay vs temperature: 0.5 ps/°C (FILTB = FILTA = L) to 1.8 ps/°C (H/H, the board's 10 MHz sine setting).
  - Delay vs V+: 5 ps/V typical, 60 maximum. That figure is specified only at L/L; `power_paths.py` notes it.
  - `PATH_MODEL.md` already uses these figures. Of the parts in today's budget, only the NB7V52M's figures are
    truly unpublished.
- **The LTC6957-1.** It has the same pins and the same input filters, with LVPECL out.
  - It drifts 0.10-0.15 ps/°C, 12x less at the 10 MHz setting.
  - Its supply figure is 4 typical, 50 maximum ps/V.
  - The LMX2572's OSCin takes a differential 0.15-1 V or a single-ended 0.3-3.6 V; LVPECL's roughly 0.8 V a leg
    fits.
  - Source: [6957fb.pdf](https://www.analog.com/media/en/technical-documentation/data-sheets/6957fb.pdf), Electrical
    Characteristics, pp. 4-7.
- **Stock.** ADI discontinued the whole family: "Tower Fab3 (JAZZ-3) EOL SBC35 process", last time buy 17 Aug 2024,
  last ship 16 Jul 2025 ([PDN
  23_0089](https://mm.digikey.com/Volume0/opasdata/d220001/medias/docus/5791/PDN_23_0089.pdf), the LTC6957IMS-1/-2
  lines). Every replacement is listed as "None", with the comment "ADF6957 will be function, package, and pin
  compatible with LTC6957".
  - Digi-Key lists [LTC6957IMS-1#PBF](https://www.digikey.com/en/products/detail/analog-devices-inc/LTC6957IMS-1-PBF/3973490),
    [-2#PBF](https://www.digikey.com/en/products/detail/analog-devices-inc/LTC6957IMS-2-PBF/3973491) and
    [-2#TRPBF](https://www.digikey.com/en/products/detail/analog-devices-inc/LTC6957IMS-2-TRPBF/3972594) as obsolete
    with no stock. It suggests the ADCLK925, a SiGe clock buffer rather than a sine squarer (not checked further).
  - JLCPCB holds the last new stock: 54 of the -1 (C689884) and 222 of the -2 (C689886).
  - Without a squarer, the PLL could take the LBE-1421's square wave directly (OSCin single-ended). The squarer's
    term would then become part of the PLL's own.
- **Why the delay drift matters.** The PLL locks its output to the squarer's edge, so every picosecond of squarer
  delay reaches the jack.

**LMX2572 (PLL).**
- Its data sheet gives no delay drift and no supply sensitivity. The LMX2594's (its sibling's) is +2.5 ps/°C
  ([lmx2594.pdf](https://www.ti.com/lit/ds/symlink/lmx2594.pdf) SNAS696C, section 7.3.12; also
  `datasheets/lmx2594.pdf`).
- The only synthesizers that publish a small figure are ADI's newer delay-matched parts:
  - ADF4377: "propagation delay temperature coefficient 0.03 ps/°C", 800 MHz-12.8 GHz;
    [Digi-Key](https://www.digikey.com/en/products/detail/analog-devices-inc/ADF4377BCCZ/18702494), about
    €134-210 a part on its regional pages.
  - ADF4382A: 0.06 ps/°C; $315-408 at JLCPCB.
  - These figures come from ADI's product pages and search extracts of the data sheets; analog.com timed out for the
    PDFs.
- Neither part makes the GTP's 117.1875 MHz, so the LMX2572 would stay for it. The 3.75 GHz path would get a second
  PLL.
- That buys under 1° of pure delay for $150-200 a board. **Not worth it.**
- Measure the LMX2572 on the first board instead:
  - the jack's phase against REF IN, with the set point stepped 63-67 °C;
  - then correct it in flight from the zone's sensors.

**ADCLK944, LMK1D1204.** Both are fine as they are; see row 14.

### Retiming flip-flops

**What exists.** The CML/ECL D flip-flops found that clock at 3.75 GHz:

| part | maker's status | Digi-Key | what it publishes about drift |
|---|---|---|---|
| **NB7V52MMNTXG** | active | 983 in stock, $21.06 / $16.84 at 10 ([Digi-Key](https://www.digikey.com/en/products/detail/onsemi/NB7V52MMNTXG/2003326)) | nothing |
| NB7V52MMNG | active | 216 in stock, $22.44 / $17.98 ([Digi-Key](https://www.digikey.com/en/products/detail/onsemi/NB7V52MMNG/2003325)) | nothing |
| HMC723LP3E / LC3C | active | 0 in stock, $139.95 ([Digi-Key](https://www.digikey.com/en/products/detail/analog-devices-inc/HMC723LP3E/3882010)) | output swing vs supply at three temperatures only; needs -3.3 V at 80 mA ([hmc723lc3c.pdf](https://www.analog.com/media/en/technical-documentation/data-sheets/hmc723lc3c.pdf)) |
| SY58052AU | end of life (Microchip product page, as search reported it; not opened) | | a delay-vs-temperature plot (Micrel era) |
| NBSG53A | end of life (Octopart, as search reported it) | | -40/25/70 °C table columns (FCBGA): the sibling figures above |

**Recommendation.** Consign NB7V52MMNTXG.
- Digi-Key's NB7V52MMNTXG is the same part as JLCPCB's NB7V52MMNHTBG, at $10 less each.
- Then measure the part's delay and swing:
  - against the zone (60-70 °C);
  - against +2V5_CML (2.45-2.55 V), as `NOTES.md` item 26 already asks.

That one measurement retires the three largest bounds in the budget.

### Regulators

See row 2.
- **No consignment is needed.** The thin-film resistors, the LT3045 (C666577, 5,131 stocked) and the ADR4525B
  (C403914, 3,258) are all at JLCPCB.
- **A part-free alternative** is to move U406 (+2V5_CML) into the zone. Its 0.29 W would land among the parts it
  feeds, and the zone's ±0.65 °C would then hold the rail. That is a layout question for `docs/LAYOUT.md`.

### Detector

- The LTC5582, the pod's rev A detector ([product page](https://www.analog.com/en/products/ltc5582.html), Rev D):
  - Table 1's input impedance starts at 40 MHz (220.7 - j63.0 Ω).
  - The electrical table's lowest column is 450 MHz.
  - The slope and intercept plots start at about 0.45 GHz.
- The other RMS detectors checked:

| part | lowest frequency with a specification column | drift at that frequency, -40 to +85 °C | Digi-Key |
|---|---|---|---|
| **ADL5904** | 10 MHz | -0.2/+0.2 dB at -15 dBm | 26,898 in stock |
| ADL5906 | 100 MHz | -0.8/+0.4 dB at -45 dBm | 0 in stock |
| AD8363 | 100 MHz | | 0 in stock, 53-week lead time |
| LTC5587 | 450 MHz | | 0 in stock |

- **The ADL5904** ([adl5904.pdf](https://www.analog.com/media/en/technical-documentation/data-sheets/adl5904.pdf)
  table 1; [Digi-Key](https://www.digikey.com/en/products/detail/analog-devices-inc/ADL5904ACPZN-R7/6566178), $8.49 /
  $6.58) is the one RMS detector specified at 10 MHz. Its input is DC-coupled and needs an external 50 Ω match.
- **The tap.** Its range starts at -30 dBm, so it needs the stronger tap of row 5.
  - With 220 Ω in place of 470 Ω, the coupling rises 20.3 → 14.6 dB.
  - The line loss at the tap rises 0.41 → 0.77 dB.
  - Thin film keeps both stable.
- **In the zone, the detector's own drift hardly matters** (±0.65 °C). What the ADL5904 buys is a specified response
  below 40 MHz.

### Band switches

- **The ADRF5040 is non-reflective.** Its data sheet's title reads "High Isolation, Silicon SP4T, Nonreflective
  Switch, 9 kHz to 12.0 GHz"; `gen/parts.py` agrees.
- **The pSemi PE42540 and PE42441**
  ([pe42540ds.pdf](https://www.psemi.com/pdf/datasheets/pe42540ds.pdf),
  [pe42441ds.pdf](https://www.psemi.com/pdf/datasheets/pe42441ds.pdf)) drift about half as much, read from their
  -40/25/85 °C figures.
  - Neither needs -3.3 V.
  - Their supply curves (3.0, 3.3, 3.6 V) overlap within the figure's resolution.
- **The ADGM1004 (MEMS)** drifts only +0.0005 dB/°C, but four things rule it out:
  - its operating range is 0 to 85 °C;
  - it costs $102.67 and Digi-Key has none in stock;
  - its RON creeps "−0.05 Ω per decade" of time after each actuation, about 0.004 dB per decade: the wrong property
    for a calibration source;
  - it has a 10 MHz charge-pump spur at -123 dBm.
- **No candidate publishes phase against temperature.**

### Attenuator, balun, inductors, laminate, SMA, sensors

See rows 8-13. The facts behind them:

- **Attenuators.**
  - [pe43704ds.pdf](https://www.psemi.com/pdf/datasheets/pe43704ds.pdf), figure 17.
  - [PE43704 at Digi-Key](https://www.digikey.com/en/products/detail/psemi/PE43704B-Z/4807907): 12,110 in stock, $27.77.
  - The PE43712 is the PE43711 in a 5 x 5 mm package, with the same figure 6. Digi-Key has
    [1,137](https://www.digikey.com/en/products/detail/psemi/PE43712B-Z/5269637) as a stock hedge.
  - The F1958 is discontinued.
  - The HMC1119/HMC1122 start at 100 MHz.
- **Baluns.**
  - [MABA-007159](https://cdn.macom.com/datasheets/MABA-007159.pdf) (Digi-Key 11,209 in stock) and
    [MABA-011082](https://cdn.macom.com/datasheets/MABA-011082.pdf): "temperature plots available on request".
  - Mini-Circuits TCM1-63AX+/TCM1-83X+: 25 °C only. They were read from third-party copies of REV A, because
    minicircuits.com refused the fetch.
  - Marki BALH-0003SMG: `datasheets/consigned/marki_BALH-0003SMG.pdf`, Rev G; 25 °C limits only.
- **Inductors.**
  - Coilcraft [0402HP](https://www.coilcraft.com/pdfs/0402hp.pdf), [0402DC](https://www.coilcraft.com/pdfs/0402dc.pdf)
    and [0603HP](https://www.coilcraft.com/pdfs/0603hp.pdf), page 1: "Temperature Coefficient of Inductance (TCL)
    +25 to +125 ppm/°C".
  - Murata's [LQW18AN reference specification](https://pim.murata.com/asset/pim4/inductor/JELF243A-0024_PDF_INDUCTOR)
    gives no TCL.
- **Laminate.**
  - JLCPCB's [high-frequency PCBs](https://jlcpcb.com/pcb-fabrication/high-frequency-pcb) are RO4350B and PTFE, 2
    layers only, from $47 for 5.
  - Impedance control is ±10 % (±5 % on request), per its
    [capabilities](https://jlcpcb.com/capabilities/pcb-capabilities) page.
  - Rogers' RO4000 data sheet (`datasheets/consigned/rogers_ro4000_datasheet.pdf`): the thermal coefficient of εr is
    +50 ppm/°C for RO4350B and +40 for RO4003C.
- **SMA.**
  - The PTFE transition: "molecular phase change between 18° and 20 °C ... a 1.5 percent volumetric change" (Times
    Microwave,
    [Microwave Journal 2017](https://www.microwavejournal.com/articles/27954-minimizing-temperature-induced-phase-errors-in-coaxial-cables)).
  - [Bulgin RFSMACJAAA](https://www.digikey.com/en/products/detail/bulgin/RFSMACJAAA/16162184) (PEI).
- **Sensors.**
  - [TMP117](https://www.ti.com/lit/ds/symlink/tmp117.pdf), SNOSD82D section 6.5.
  - [TMP119](https://www.ti.com/lit/ds/symlink/tmp119.pdf): DSBGA only.
- **SYZYGY connector.**
  - [Digi-Key QTH-020-01-F-D-DP-A-K-TR](https://www.digikey.com/en/products/detail/samtec-inc/QTH-020-01-F-D-DP-A-K-TR/7853741).
  - JLCPCB also holds 20 without -K (C5852101) and 5 with -K but not on tape (C7267728).

## What no part fixes: measure on the first board

These four measurements retire the budget's largest bounds and its proxy.

1. **The NB7V52M's delay and swing** against the zone's set point (63-67 °C) and against +2V5_CML (2.45-2.55 V).
   They retire 0.42° + 1.07° and 0.0255 dB of bounds.
2. **The LMX2572's REF-to-RFout delay** against its own temperature: the 0.88° proxy.
3. **The ETC1-1-13's loss and phase** from 10 MHz to 2 GHz against temperature.
4. **The ADL5904's response from 10 to 40 MHz**, for each band's calibration. This item named the LTC5582, the pod's
   rev A detector, until 2026-12-01. The ADL5904 is specified at 10 MHz, so this now checks its data sheet.

The first three are sweeps of the zone's set point (the firmware's `SETPOINT` register) or of +2V5_CML; the fourth
is a sweep of frequency. In each the jack is read by a VNA, or by a receiver against REF IN, so all four need the same
bench setup.
