# DroneChirp-ECP5: what an order costs

5 boards, 2 assembled; prices from JLCPCB's parts API (2026-12-09 21:42); `python3 mfg/cost_estimate.py`.

| | low | high |
|---|---:|---:|
| bare boards (8 layers, an 80 x 236 mm rectangle, 188 cm2, via-in-pad, model) | $68 | $210 |
| assembly fees (two sides, 149 Extended codes at $2.70, 4860 SMD pads and 216 through-hole joints a board) | $523 | $523 |
| parts at JLCPCB (198 lines, attrition and minimum buys included) | $877 | $877 |
| consigned parts (Digi-Key, one spare a line; 6 lines) and JLCPCB's consignment fee (2 %, at least $10) | $761 | $761 |
| parts fitted by hand (the GNSS shield cans) | $8 | $8 |
| duty (35 %) and shipping | $808 | $873 |
| **total** | **$3046** | **$3253** |
| per assembled board | $1523 | $1626 |

## The parts that cost the most

| code | part | value | refs | bought | unit | type | stock |
|---|---|---|---:|---:|---:|---|---:|
| C719928 | FEMDRW128G-88A19 | eMMC 128GB | 1 | 2 | $125.862 | Extended | 106 |
| C514318 | ADCLK944BCPZ-R7 | ADCLK944 | 2 | 4 | $12.290 | Extended | 132 |
| C4989717 | LFCG-1800+ | LFCG-1800+ | 4 | 8 | $3.902 | Extended | 37 |
| C897392 | MC100EP196BMNG | MC100EP196B | 1 | 2 | $14.463 | Extended | 27 |
| C5220127 | TPS7A9401DSCR | TPS7A9401 | 7 | 14 | $2.020 | Extended | 7410 |
| C2670434 | ADS112C04IRTER | ADS112C04 | 2 | 4 | $6.705 | Extended | 866 |
| C29788849 | LFCG-360+ | LFCG-360+ | 2 | 4 | $6.330 | Extended | 28 |
| C3664478 | BME688 | BME688 | 1 | 2 | $11.493 | Extended | 3093 |
| C2665711 | LMX2572RHAR | LMX2572 | 1 | 2 | $11.148 | Extended | 1309 |
| C3308714 | S0911-46R | S0911-46R | 24 | 48 | $0.438 | Extended | 219 |
| C27882 | FT2232HL-REEL | FT2232HL | 1 | 2 | $10.366 | Extended | 12 |
| C2683448 | LFCG-1200+ | LFCG-1200+ | 2 | 4 | $4.806 | Extended | 405 |
| C97572 | W9825G6KH-6I | W9825G6KH-6I | 1 | 2 | $8.460 | Extended | 1545 |
| C470929 | PE43711B-Z | PE43711 | 2 | 4 | $4.177 | Extended | 822 |
| C544517 | HD3SS3212IRKSR | HD3SS3212 | 4 | 8 | $1.873 | Extended | 3390 |

## Consigned parts (Digi-Key, to JLCPCB's warehouse)

| MPN | a board | bought | unit | line | Digi-Key | seen |
|---|---:|---:|---:|---:|---|---|
| LFE5UM5G-45F-8BG381C | 1 | 3 | $92.50 | $278 | None | Mouser 135 at $92.50 (1), $82.28 (25), its product page via Jason 2026-11-25 (DroneChirp-TXR docs/research/ECP5_TRANSCEIVERS.md) |
| NB7V52MMNTXG | 5 | 11 | $16.84 | $185 | 488-NB7V52MMNTXGCT-ND | Digi-Key 983 at $16.835 (10-24; $21.06 for 1-9), its product page 2026-11-23 |
| PE42540G-Z | 5 | 11 | $11.95 | $131 | 1046-1167-1-ND | Digi-Key 310 at $11.951 (10-; $15.12 for 1-9), its search page 2026-11-23 |
| LFCV-1450+ | 4 | 9 | $7.81 | $70 | 3157-LFCV-1450+CT-ND | Digi-Key 4,902 at $7.81 (1; $7.49 at 50), its search page 2026-11-25, read through a summary: check before ordering.  Mini-Circuits direct about $6.25 |
| ADL5904ACPZN-R7 | 4 | 9 | $6.58 | $59 | 505-ADL5904ACPZN-R7CT-ND | Digi-Key 26,898 at $6.58 (10-; $8.49 for 1-9), its product page 2026-11-23 |
| B39162B8666L210 | 6 | 13 | $1.74 | $23 | B39162B8666L210CT-ND | Digi-Key 120 at $1.742 (10-; $2.14 for 1-9), its search page 2026-11-23 |

## By order size: 1, 2, 5, 20 assembled boards wanted

Each column is ordered as JLCPCB takes it: at least 2 assembled, the bare boards the smallest of JLCPCB's quantities that holds them.  The parts are bought at that column's quantity (its price break, attrition and minimum buys); the setup, stencil and feeder fees are once an order; shipping is the same range throughout (more boards weigh more: read the cart).

| | 1 wanted (ordered as 2) | 2 wanted | 5 wanted | 20 wanted |
|---|---:|---:|---:|---:|
| bare boards ordered / assembled | 5 / 2 | 5 / 2 | 5 / 5 | 20 / 20 |
| bare boards (model) | $68-210 | $68-210 | $68-210 | $153-464 |
| assembly fees | $523 | $523 | $563 | $760 |
| parts at JLCPCB | $877 | $877 | $2014 | $7176 |
| consigned parts and fee | $761 | $761 | $1693 | $6351 |
| parts fitted by hand | $8 | $8 | $21 | $82 |
| duty (35 %) and shipping | $808-873 | $808-873 | $1550-1615 | $5108-5232 |
| **total** | **$3046-3253** | **$3046-3253** | **$5908-6114** | **$19630-20065** |
| per assembled board | $1523-1626 | $1523-1626 | $1182-1223 | $981-1003 |

- short at JLCPCB for 20 wanted: C3308714 S0911-46R (SH711,SH712,SH713,SH714): 219 in stock, 480 needed; C29788849 LFCG-360+ (FL2101,FL3101): 28 in stock, 40 needed; C4989717 LFCG-1800+ (FL2304,FL2403,FL3304,FL3403): 37 in stock, 80 needed; C27882 FT2232HL-REEL (U1202): 12 in stock, 20 needed
