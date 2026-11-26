# GNSS notch parts for the L band and broadband rows

2026-11-23. A parts survey for rejecting GNSS 1559-1610 MHz by at least 25 dB while passing 650-1450 and 1750-1950 MHz
(the L band row) or 10-1450 and 1750-1875 MHz (the broadband row). The signal is about -10 dBm. Nothing here is measured;
the numbers come from data sheets and their plots. Background: sim/PATH_MODEL.md sections 9-10, sim/FILTER_BANK.md
sections 6-7. Context (telescopes, HI, spectrum rules): [CONTEXT.md](CONTEXT.md).

## Bottom line

- **No single catalogue part does the whole job.** Nothing found rejects all of 1559-1610 MHz by 25 dB and passes 1450 and
  1750 MHz in a small SMD package.
  - The acoustic (SAW) parts that exist are narrower than the GNSS band, or shallower.
  - The ceramic notches in catalogues are narrower, larger, or both.
- **None of the useful parts is in JLCPCB stock.**
  - LCSC lists four RF360 extractors with zero stock.
  - JLCPCB stocks only GNSS band-pass SAWs, and those cannot make a deep notch (see "Not suitable").
  - Every candidate below means consignment, or JLCPCB's global sourcing.
- **The best option from purchasable parts is two in cascade: the RF360 B8666 SAW extractor, then the Knowles DLI N016MD9S
  ceramic notch.** It suits the L band row; the B8666 cannot pass below about 600 MHz.
  - Rejection: about 24-26 dB at 1606-1610 MHz and 32 dB or more over the rest of the band, from typical curves.
  - Loss: about 2.0 dB at 1450 MHz and 2.5 dB at 1750 MHz. Today's LC refit gives -13.3 and -9.7 dB there.
  - No LC GNSS arms are needed, so the land-inductance problem goes away. One LC arm near 1610 MHz would add margin.
  - The catch: the B8666's rejection on that path is not specified, and both parts' data are typical, not limits.
    **Get the S-parameters and samples before committing.**
- **For a single part that meets the specification, ask for a custom ceramic band-stop.** Mini-Circuits, ECHO Microwave
  and Knowles DLI all build them. Mini-Circuits' engineering model CBS-EDU2040, a notch just above the GNSS band, shows the
  technology can do it.
- **Inside the present topology, the fix for the lands is ceramic coaxial resonators as the GNSS tanks** (Trans-Tech
  SR8800). By my estimate, a 0.2 nH land error then moves a zero about 2 MHz, not about 40. They are not at JLCPCB.

## Candidates

Loss in dB (positive is loss). "dig." means read from the data sheet's plot (CSV in this directory); "spec" means the data
sheet's table (typ / max). The SAW parts' curves are typical parts at +25 C.

| | RF360 B8666 extractor, ANT to CELL | RF360 B3470 SAW band-stop | Knowles DLI N016MD9S ceramic notch | RF360 B4340 extractor, ANT to NON |
|---|---|---|---|---|
| Part number | B39162B8666L210 | B39162B3470H910 | N016MD9S | B39162B4340P810 |
| Maker | Qualcomm RF360 (TDK/EPCOS design) | Qualcomm RF360 (TDK/EPCOS) | Knowles Precision Devices (DLI) | Qualcomm RF360 (TDK/EPCOS) |
| Package | 1.7 x 1.3 x 0.5 mm, 10 pads; no external matching | 3.0 x 2.5 x 0.98 mm (QCC10G) + 3 inductors (8.2, 3.3, 8.2 nH) | 6.35 x 6.35 x 2.54 mm, shielded | 2.0 x 1.6 x 0.45 mm + 6.8 nH, 3.3 nH, 1.3 pF |
| How it rejects | GNSS goes to the BGG port, which is terminated in 50 ohm: an absorptive notch | Reflective SAW band-stop | Reflective (S11 about -3 dB in the notch) | As B8666 |
| ≥25 dB stop band | Not specified. Dig.: two dips, about 34 dB near 1562-1581 and 23-25 dB near 1584-1605; between them perhaps 11-15 dB (the plot is too coarse to tell) | Dig. 1562-1586 MHz (spec: 32 dB min at 1572.42-1578.42) | Dig. 1565-1592 MHz (spec: 20 dB at 1570-1580) | Not specified (plot clipped at 8 dB) |
| At 1559 / 1585 / 1600 / 1610 MHz | dig. ~15 / 13-23 / 11-25 / 7-10 | dig. 14.3 / 27.7 / 1.9 / 1.3 | dig. 21.3 / 30.4 / 21.3 / 17.3 | - |
| 650 MHz | dig. 1.0-1.2 (500 MHz: 4-5.5; 300 MHz: 34) | dig. 2.7 (its matching is a high-pass; 500 MHz: 12) | spec 1.5 max DC-1300 | spec 1.0 / 1.6 (704-824) |
| 1000 | dig. 0.5 | dig. 0.6 | dig. 0.24 | spec 0.9 / 1.3 (824-960) |
| 1400 | dig. 0.5 | dig. 0.55 | dig. 0.74 | spec 0.9 / 1.2 (1427.9-1462.9) |
| 1420 | dig. 0.5-0.6; spec 0.7 / 1.7 (1427.9-1510.9) | dig. 0.59 | dig. 0.96 | spec as above |
| 1450 | dig. 0.55-0.6 | dig. 0.68 | dig. 1.5 | spec as above |
| 1750 | dig. 1.15-1.2; spec 1.2 / 1.8 (1710-1850) | dig. 1.3; spec 1.35 / 1.7 (1710-1990) | dig. 1.4 | spec 1.4 / 1.8 (1710-1995) |
| 1950 | dig. 1.0; spec 1.1 / 1.7 (1850-2025) | dig. 1.27 | dig. 0.48 | spec as above |
| Return loss in band | VSWR 1.1-1.6 typ, 2.1 max (RL ≥ 9 dB) | not specified; ESD/matching notes only | 12 dB over the pass bands (spec); dig. 15-26 dB at 0.8-1.45 GHz | VSWR 1.5-1.9 typ, 2.4 max |
| Power | 27 dBm CW at CELL | 33 dBm CW | not stated | 31 dBm |
| Temperature coefficient | not published; LiTaO3 SAW is typically -30 to -40 ppm/C | not published; as B8666 | not published ("temperature stable materials") | not published |
| Specified range | -30 to +85 C | -40 to +85 C (operable -45 to +125) | -55 to +125 C | -40 to +85 C |
| Impedance | 50 ohm, all ports | 50 ohm with the matching | 50 ohm | 50 ohm with the matching |
| S-parameters | not public; ask Qualcomm RF360 sales | the data sheet names B3470_NB.s2p, B3470_WB.s2p, B3470_NB_UN.s4p and B3470_WB_UN.s4p; RF360 sales only | not reachable (the product page sits behind a bot check); ask Knowles DLI | the data sheet names B4340_NB_UN.s3p and B4340_WB_UN.s3p; RF360 sales only |
| JLCPCB / LCSC | C3283682, stock 0 (2026-11-23) | not listed | not listed | C7218416, stock 0 |
| Elsewhere | Mouser listed it with about 5,480 in stock (search snippet, unverified); Arrow, Richardson (0) | Arrow lists it; stock unverified. In RF360's Feb 2020 automotive table, data sheet via sales | Knowles distributors; stock unverified | old (2014); superseded by B4368 / B8666 |
| Data sheet | [chipdip mirror, v2.9 2016](https://static.chipdip.ru/lib/301/DOC013301427.pdf) | [dtsheet mirror, v2.1 2013](https://dtsheet.com/model/4182772) | [Knowles, June 2020](https://www.knowlescapacitors.com/getattachment/Products/Microwave-Products/Bandpass-Filters/N016MD9S_Datasheet-(002).pdf?lang=en-US) | [dtsheet mirror, v2.0 2014](https://dtsheet.com/model/4118298) |

Temperature in this use:
- The zone sits at 65 C. At -30 to -40 ppm/C, a SAW notch sits about 1.9-2.5 MHz lower there than at 25 C. That is inside
  every data sheet's specified range, and small against the stop band's edges.
- Over the zone's ±0.65 C it moves ±0.04 MHz. At 1450 and 1750 MHz the skirts are flat, so the pass band does not notice.

### The others

- **Other RF360 GNSS extractors** have the same function as the B8666:
  - B4322 (LCSC C5950074, stock 0);
  - B3405, 3.0 x 2.5 mm;
  - B3478, 3.0 x 2.5 mm, 1559.05-1605.89 MHz;
  - B4368, 2.0 x 1.6 mm, 1559.05-1605.89 MHz;
  - B8636 (LCSC C28973888, stock 0; needs a 9.1 nH shunt coil);
  - B8939, 1.5 x 1.1 mm, in the 2023 table;
  - the older B4340, in the table above.

  None publishes the cellular path's GNSS rejection. RF360's own deck says "The band-stop filter offers a much deeper notch
  than the extractor" ([2021 automotive RFFE deck](https://www.qualcomm.com/content/dam/qcomm-martech/dm-assets/documents/rf360_-_rffe_auto_-_public_-_2021-05.pdf),
  slide 9). Selection tables:
  - [automotive, Feb 2020](https://www.qualcomm.com/media/documents/files/automotive-electronics-saw-device-selection-table.pdf), "Extractor / Band Stop filter";
  - [industrial, Apr 2023](https://www.qualcomm.com/content/dam/qcomm-martech/dm-assets/documents/SDST_IE_2023_April.pdf);
  - [telematics brief, 2015](https://www.qualcomm.com/content/dam/qcomm-martech/dm-assets/documents/saw-for-telematics-pb.pdf).
- **Knowles DLI custom notches.** The catalogue's other notch is N012ME9S at 1227 MHz. Knowles invites custom frequencies
  ([Microwave Product Catalog R9-2](https://www.knowlescapacitors.com/getmedia/45d2482c-a54e-480b-b940-a54fcaae073f/Microwave_Product_Catalog_R9-2-sm),
  "Notch Filters").
- **ECHO Microwave ceramic band-stops** ([catalogue](https://echomicrowave.com/ceramic-filters/band-stop.php)) are too narrow
  or too large for this use:
  - EDRA3C1575C30: 13 x 12 x 4.5 mm, 30 dB at 1575 MHz only, ≤1.5 dB at 1350-1557 and 1593-1850 MHz;
  - EDRA8E1565F1585D25: 45 x 25 x 11 mm, 25 dB at 1565-1585 MHz.

  The range is offered leaded and surface-mount, and custom.
- **Mini-Circuits CBS-EDU2040** ([spec](https://www.minicircuits.com/pdfs/CBS-EDU2040_SPEC.pdf)) is a non-catalogue
  engineering model, a surface-mount ceramic-resonator band-stop in case MP1766:
  - stop band >15 dB at 1616-1625 MHz;
  - pass bands <1.5 dB at DC-1575 and 1900-2500 MHz, VSWR 2;
  - 5 W, -40 to +85 C.

  Mini-Circuits offers to make such models to order. Its stop band sits just above ours and its transition is tighter than
  we need. It is evidence that a custom part for 1559-1610 MHz is feasible.
- **Ceramic coaxial resonators as the GNSS tanks**
  ([Trans-Tech catalogue](https://www.rf-microwave.com/resources/products_attachments/5a4386ce529bc.pdf);
  [Skyworks AN1008](https://pccomponents.com/datasheets/SKYWO-SR8800SPQ1160BYTR.pdf)). Material 8800:
  - εr 39, τf +4 ± 2 ppm/C;
  - λ/4 parts up to 2100-2600 MHz in the LS, LP, MP and SM profiles (4 mm square, and smaller);
  - f0 to ±0.5 % ("A") or ±1 % ("B"), ±2 MHz at least;
  - specified minimum Q about 270-400 (LS/LP);
  - length L = 472 / f0 inches, about 7.3 mm at 1.65 GHz;
  - tab inductance 0.6-1.0 nH.

  **My estimate** for one PCT arm (Z0 9.5 ohm, 1 pF coupling capacitor):
  - a 0.2 nH land error moves the arm's zero about 0.12 % (about 2 MHz), against about 2.5 % (about 40 MHz) for a 2 nH
    0402 tank;
  - the 1 pF coupling capacitor's ±0.05 pF moves it about ±5 MHz, and the resonator's ±0.5 % about ±8 MHz.

  The Q of 300 against 55 sharpens the skirts. The cost is three 4 x 4 x 7 mm parts per row per channel, a layout change.
  They are made to order (custom f0) through Skyworks distributors; none was found at JLCPCB/LCSC.

## Combinations

Rejections are added in dB from the digitised typical curves, with the B8666 at the low end of its reading. This ignores
the interaction between the parts. That is mild where the B8666's stop band absorbs, but the N016MD9S and B3470 reflect in
theirs. It needs the S-parameters to check.

| MHz | B8666 + N016MD9S | B8666 + B3470 | B3470 + N016MD9S |
|---|---|---|---|
| 1000 / 1400 / 1450 | 0.7 / 1.2 / 2.0 | 1.1 / 1.0 / 1.2 | 0.8 / 1.3 / 2.2 |
| 1559 | ≥32 (B8666 about 11-16) | about 25-30 | 35.6 |
| 1575 / 1585 | ≥44 | ≥41 | ≥58 |
| 1595 / 1600 | ≥36 / ≥33 | 14 / 13 | 27 / 23 |
| 1606 / 1610 | about 25-26 / 24 | 8 / 8 | 20 / 19 |
| 1700 / 1750 / 1950 | 4.0 / 2.5 / 1.5 | 2.4 / 2.4 / 2.2 | 4.1 / 2.7 / 1.7 |
| Rows it suits | L band only (the B8666 cuts below 600 MHz) | L band only, misses GLONASS | broadband too, if the B3470 is re-matched without its shunt inductors (needs the S4P) |

For comparison, the LC refit on the planned board, nominal (PATH_MODEL.md 10.1):
- L band: -13.3 dB at 1400-1450 and -9.7 at 1750-1950 MHz; GNSS 37.0 dB, 27.3 at the worst of 224 boards;
- broadband: -14.1 and -11.2 dB; GNSS 35.5, 23.1 at the worst board.

A further option: keep the LC GNSS section but ask it only for the difference.
- B8666 + LC (L band): the LC needs about 10-15 dB, mostly at 1590-1615 MHz, instead of 25 dB over all 1559-1610 MHz.
- N016MD9S + LC (broadband): the LC needs about 8 dB at the edges.

Either way the LC arms can be narrower and less sensitive to the lands. The B8666's absorptive stop band also isolates a
reflective LC section from the rest of the path.

## Ranking for this use

1. **RF360 B8666**, on the L band row. The best pass band of anything found: 0.5 dB at 1400-1450 and 1.2 dB at 1750 MHz.
   It is the smallest (1.7 x 1.3 mm), needs no matching, and absorbs the GNSS band. Its depth is unspecified, about 11-34
   dB, so it must be paired. Consignment.
2. **Knowles DLI N016MD9S.** The widest stop band of any single SMD part found: 17 dB or more over 1559-1610 MHz, 25 dB
   or more at 1565-1592, typical. It is ceramic and temperature stable, and it passes DC-1450 MHz, so it suits the
   broadband row too. Against it: 6.35 mm square (the L band row at ±3.0 mm from the switch column would need re-placing),
   typical data only, and a reflective stop band. Consignment.
3. **RF360 B3470.** The deepest notch, 28-52 dB at 1562-1586 MHz, with an excellent pass band. It misses GLONASS G1: 3 dB
   or less at 1595-1610 MHz. Its recommended matching loses 2.7 dB at 650 MHz and blocks the broadband row's low end.
   Status uncertain (2013 data sheet, "Sales" in 2020).
4. **A custom ceramic band-stop** (Mini-Circuits, ECHO, Knowles DLI). The only route found to one part that meets the
   specification as asked. Ask for:
   - ≥30 dB at 1559-1610 MHz;
   - ≤1.5 dB at 10-1450 and 1750-1950 MHz;
   - return loss ≥15 dB;
   - smallest size;
   - S-parameters with the part.
5. **Coaxial-resonator tanks** (Trans-Tech SR8800 λ/4). Keeps the topology and the fit tools. Removes most of the land
   sensitivity and widens the usable pass band. Made to order, not at JLCPCB, and a layout change.
6. **RF360 B4340 and the other extractors.** The same idea as the B8666, but older or needing external matching. Use only
   if the B8666 is unavailable (then the B4368 or B8939 first).

## Not suitable, and why

- **GNSS band-pass SAWs in JLCPCB stock**, for a reflective or absorptive notch:
  - stocked parts: Murata SAFFB1G56KB0F0AR1X (C91647, 40,755 in stock), Qualcomm B39162B4300F210 (C2650962, 4,413), TST
    TA0757A (C498204, 2,454), TA0440A (C5155057, 1,941), TA1575IG (C498206, 1,498);
  - in a 90° hybrid with two such filters, the notch depth is about the filters' in-band return loss, 10-15 dB;
  - the hybrid would have to cover 650-1950 MHz (3:1);
  - a single band-pass in shunt with a 50 ohm load gives only 3.5 dB;
  - cancelling against the main path needs the SAW's 10-20 ns of group delay matched across 51 MHz.
- **Mini-Circuits HFCN parts that JLCPCB lists as "Band-Stop"** (HFCN-1910+, HFCN-1500D+ ...) are high-pass filters; the
  "band-stop" is their stop band below cutoff.
- **LTCC diplexers.** None found splits around L1 while passing both sides.
  - Yageo DPX1608LL87R1524A (C2935231) splits GNSS from 2.4/5 GHz.
  - Bourns FDP2009N122157H4 splits L5/L2 from L1.
  - The LTE low/high-band diplexers do not pass 960-1710 MHz.
- **Murata SADAG1G17AA0C0A** (an L1 + L5 + cellular extractor) also rejects L5, 1164-1215 MHz, which is inside our pass
  band.
- **Connectorised cavity or ceramic notches** (Reactel, Anatech AE1575NS2174, Southwest Antennas 1080-155, BSC GPS 474-01)
  are not PCB parts.

## Files

- `rf360_B8666_extractor/B8666_ANT-CELL_S21_digitised.csv`, `rf360_B3470_bandstop/B3470_S21_digitised.csv`,
  `knowles_N016MD9S/N016MD9S_S21_S11_digitised.csv`: magnitudes read from the data sheets' plots.
  - **Not S-parameters:** no phase, and no S11 for the SAW parts.
  - Each file's header gives the source, the reading error and the panel each row came from.
  - The B8666's plot is a 150 ppi bitmap, so in the GNSS band its columns are 7 MHz wide.
  - **No .s2p file for any of the best candidates is public.** RF360 releases them through sales; Knowles' product page
    refused automated access. Ask for them, with samples:
    - B8666: the S3P, and the ANT-CELL attenuation over 1559-1610 MHz as a limit;
    - B3470: the four files its data sheet names;
    - N016MD9S: S2P and the response over temperature.
- The data sheets and selection tables are in `datasheets/notch_parts/` (git-ignored, as the project's other data sheets).

Sources for stock: `tools/jlc_api.py` searches of 2026-11-23 (B39162B8666, B39162B4340, B39162B4322, B39162B8636,
B39162B3470, N016MD9S, "notch", "band stop", "Band-stop", "1.57542GHz", "1.575GHz", "Diplexer", "coaxial resonator",
"dielectric resonator", their Chinese equivalents, and others).
