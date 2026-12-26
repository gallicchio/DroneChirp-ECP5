# DroneChirp-ECP5: what an order costs

5 boards, 2 assembled; prices from JLCPCB's parts API (2026-12-25 23:37); `python3 mfg/cost_estimate.py`.

| | low | high |
|---|---:|---:|
| bare boards (8 layers, an 80 x 236 mm rectangle with two shallow notches in its top edge, 14 x 1.5 mm at the XT30 and 19.2 x 1.28 mm at the RJ45, 188 cm2, via-in-pad, model) | $68 | $210 |
| assembly fees (two sides, 148 Extended codes at $2.70, 4721 SMD pads and 112 through-hole joints a board) | $517 | $517 |
| parts at JLCPCB (197 lines, attrition and minimum buys included) | $934 | $934 |
| consigned parts (Digi-Key, one spare a line; 6 lines) and JLCPCB's consignment fee (2 %, at least $10) | $490 | $490 |
| parts fitted by hand (the GNSS shield cans) | $8 | $8 |
| duty (35 %) and shipping | $731 | $795 |
| **total** | **$2746** | **$2953** |
| per assembled board | $1373 | $1477 |

## The parts that cost the most

| code | part | value | refs | bought | unit | type | stock |
|---|---|---|---:|---:|---:|---|---:|
| C603398 | NB7V52MMNHTBG | NB7V52M | 5 | 10 | $27.076 | Extended | 16 |
| C17553633 | PE42540G-Z | PE42540 | 5 | 10 | $7.078 | Extended | 26 |
| C514318 | ADCLK944BCPZ-R7 | ADCLK944 | 2 | 4 | $12.622 | Extended | 115 |
| C897392 | MC100EP196BMNG | MC100EP196B | 1 | 2 | $17.476 | Extended | 12 |
| C4989717 | LFCG-1800+ | LFCG-1800+ | 4 | 8 | $3.892 | Extended | 47 |
| C5220127 | TPS7A9401DSCR | TPS7A9401 | 7 | 14 | $2.072 | Extended | 5353 |
| C2670434 | ADS112C04IRTER | ADS112C04 | 2 | 4 | $6.699 | Extended | 824 |
| C29788849 | LFCG-360+ | LFCG-360+ | 2 | 4 | $6.325 | Extended | 28 |
| C3664478 | BME688 | BME688 | 1 | 2 | $11.483 | Extended | 2115 |
| C2665711 | LMX2572RHAR | LMX2572 | 1 | 2 | $11.138 | Extended | 1088 |
| C27882 | FT2232HL-REEL | FT2232HL | 1 | 2 | $10.357 | Extended | 883 |
| C2683448 | LFCG-1200+ | LFCG-1200+ | 2 | 4 | $4.557 | Extended | 399 |
| C470929 | PE43711B-Z | PE43711 | 2 | 4 | $4.108 | Extended | 1008 |
| C97572 | W9825G6KH-6I | W9825G6KH-6I | 1 | 2 | $7.810 | Extended | 1970 |
| C544517 | HD3SS3212IRKSR | HD3SS3212 | 4 | 8 | $1.882 | Extended | 5649 |

**Holes:** 5,102 drilled in 188 cm2, 271,000 a square metre: JLCPCB charges extra above 150,000, an amount that only its quotation shows and that the bare boards' line above does not hold.

## Consigned parts (Digi-Key, to JLCPCB's warehouse)

| MPN | a board | bought | unit | line | Digi-Key | seen |
|---|---:|---:|---:|---:|---|---|
| LFE5UM5G-45F-8BG381I | 1 | 3 | $101.75 | $305 | 220-2108-ND | 2026-12-25, through a search, undated pages: Digi-Key 57 or 173, Mouser 82 at $85.60; Mouser 5 at $101.75 on 2026-11-25: look again before buying |
| LFCV-1450+ | 4 | 9 | $7.81 | $70 | 3157-LFCV-1450+CT-ND | Digi-Key 4,902 at $7.81 (1; $7.49 at 50), its search page 2026-11-25, read through a summary: check before ordering.  Mini-Circuits direct about $6.25 |
| ADL5904ACPZN-R7 | 4 | 9 | $6.58 | $59 | 505-ADL5904ACPZN-R7CT-ND | Digi-Key 26,898 at $6.58 (10-; $8.49 for 1-9), its product page 2026-11-23 |
| B39162B8666L210 | 6 | 13 | $1.74 | $23 | B39162B8666L210CT-ND | Digi-Key 120 at $1.742 (10-; $2.14 for 1-9), its search page 2026-11-23 |
| S0911-46R | 24 | 49 | $0.40 | $20 | 952-4312-1-ND | Digi-Key 59,165 at $0.402 (25; $0.368 at 100), its product page 2026-12-24 |
| USB4105-GF-A-120 | 1 | 3 | $0.80 | $2 | USB4105-GF-A-120 (cut tape, product 14559037) | Digi-Key thousands at about $0.80, through a search, 2026-12-25 |

## By order size: 1, 2, 5, 20 assembled boards wanted

Each column is ordered as JLCPCB takes it: at least 2 assembled, the bare boards the smallest of JLCPCB's quantities that holds them.  The parts are bought at that column's quantity (its price break, attrition and minimum buys); the setup, stencil and feeder fees are once an order; shipping is the same range throughout (more boards weigh more: read the cart).

| | 1 wanted (ordered as 2) | 2 wanted | 5 wanted | 20 wanted |
|---|---:|---:|---:|---:|
| bare boards ordered / assembled | 5 / 2 | 5 / 2 | 5 / 5 | 20 / 20 |
| bare boards (model) | $68-210 | $68-210 | $68-210 | $152-463 |
| assembly fees | $517 | $517 | $551 | $720 |
| parts at JLCPCB | $934 | $934 | $2183 | $8060 |
| consigned parts and fee | $490 | $490 | $1041 | $3798 |
| parts fitted by hand | $8 | $8 | $21 | $82 |
| duty (35 %) and shipping | $731-795 | $731-795 | $1377-1442 | $4509-4633 |
| **total** | **$2746-2953** | **$2746-2953** | **$5240-5446** | **$17322-17756** |
| per assembled board | $1373-1477 | $1373-1477 | $1048-1089 | $866-888 |

- short at JLCPCB for 5 wanted: C49851 INA226AIDGSR (U1302,U1312,U1420): 10 in stock, 15 needed; C603398 NB7V52MMNHTBG (U201,U301,U710,U810): 16 in stock, 25 needed
- short at JLCPCB for 20 wanted: C49851 INA226AIDGSR (U1302,U1312,U1420): 10 in stock, 60 needed; C897392 MC100EP196BMNG (U105): 12 in stock, 20 needed; C603398 NB7V52MMNHTBG (U201,U301,U710,U810): 16 in stock, 100 needed; C29788849 LFCG-360+ (FL2101,FL3101): 28 in stock, 40 needed; C4989717 LFCG-1800+ (FL2304,FL2403,FL3304,FL3403): 47 in stock, 80 needed; C17553633 PE42540G-Z (U206,U207,U306,U307): 26 in stock, 100 needed
