# DroneChirp-ECP5: what an order costs

5 boards, 2 assembled; prices from JLCPCB's parts API (2026-11-25 16:10); `python3 mfg/cost_estimate.py`.

| | low | high |
|---|---:|---:|
| bare boards (6 layers, an 80 x 236 mm rectangle, 188 cm2, via-in-pad, model) | $68 | $210 |
| assembly fees (two sides, 143 Extended codes at $2.70, 4584 SMD pads and 216 through-hole joints a board) | $506 | $506 |
| parts at JLCPCB (193 lines, attrition and minimum buys included) | $613 | $613 |
| consigned parts (Digi-Key, one spare a line; 7 lines) and JLCPCB's consignment fee (2 %, at least $10) | $1031 | $1031 |
| parts fitted by hand (the GNSS shield cans) | $8 | $8 |
| duty (35 %) and shipping | $804 | $869 |
| **total** | **$3031** | **$3237** |
| per assembled board | $1515 | $1619 |

## The parts that cost the most

| code | part | value | refs | bought | unit | type | stock |
|---|---|---|---:|---:|---:|---|---:|
| C514318 | ADCLK944BCPZ-R7 | ADCLK944 | 2 | 4 | $12.016 | Extended | 165 |
| C689884 | LTC6957IMS-1#TRPBF | LTC6957-1 | 1 | 2 | $22.028 | Extended | 54 |
| C4989717 | LFCG-1800+ | LFCG-1800+ | 4 | 8 | $4.138 | Extended | 47 |
| C897392 | MC100EP196BMNG | MC100EP196B | 1 | 2 | $14.488 | Extended | 29 |
| C5220127 | TPS7A9401DSCR | TPS7A9401 | 7 | 14 | $2.023 | Extended | 9468 |
| C2665711 | LMX2572RHAR | LMX2572 | 1 | 2 | $13.277 | Extended | 1396 |
| C29788849 | LFCG-360+ | LFCG-360+ | 2 | 4 | $6.341 | Extended | 28 |
| C3664478 | BME688 | BME688 | 1 | 2 | $11.513 | Extended | 3929 |
| C3308714 | S0911-46R | S0911-46R | 24 | 48 | $0.439 | Extended | 328 |
| C27882 | FT2232HL-REEL | FT2232HL | 1 | 2 | $10.384 | Extended | 5086 |
| C2683448 | LFCG-1200+ | LFCG-1200+ | 2 | 4 | $4.815 | Extended | 418 |
| C181255 | INA3221AIRGVR | INA3221 | 4 | 8 | $2.138 | Extended | 5101 |
| C97572 | W9825G6KH-6I | W9825G6KH-6I | 1 | 2 | $8.474 | Extended | 1356 |
| C470929 | PE43711B-Z | PE43711 | 2 | 4 | $3.855 | Extended | 914 |
| C2866241 | LM76005RNPR | LM76005 | 2 | 4 | $3.648 | Extended | 4819 |

## Consigned parts (Digi-Key, to JLCPCB's warehouse)

| MPN | a board | bought | unit | line | Digi-Key | seen |
|---|---:|---:|---:|---:|---|---|
| LFE5UM5G-45F-8BG381C | 1 | 3 | $92.50 | $278 | None | Mouser 135 at $92.50 (1), $82.28 (25), its product page via Jason 2026-11-25 (DroneChirp-TXR docs/research/ECP5_TRANSCEIVERS.md) |
| EMMC128-IY29-5B111 | 1 | 3 | $88.13 | $264 | None | JLCPCB/LCSC listing C17534992, $88.13, 0 in stock (2026-11-25) |
| NB7V52MMNTXG | 5 | 11 | $16.84 | $185 | 488-NB7V52MMNTXGCT-ND | Digi-Key 983 at $16.835 (10-24; $21.06 for 1-9), its product page 2026-11-23 |
| PE42540G-Z | 5 | 11 | $11.95 | $131 | 1046-1167-1-ND | Digi-Key 310 at $11.951 (10-; $15.12 for 1-9), its search page 2026-11-23 |
| LFCV-1450+ | 4 | 9 | $7.81 | $70 | 3157-LFCV-1450+CT-ND | Digi-Key 4,902 at $7.81 (1; $7.49 at 50), its search page 2026-11-25, read through a summary: check before ordering.  Mini-Circuits direct about $6.25 |
| ADL5904ACPZN-R7 | 4 | 9 | $6.58 | $59 | 505-ADL5904ACPZN-R7CT-ND | Digi-Key 26,898 at $6.58 (10-; $8.49 for 1-9), its product page 2026-11-23 |
| B39162B8666L210 | 6 | 13 | $1.74 | $23 | B39162B8666L210CT-ND | Digi-Key 120 at $1.742 (10-; $2.14 for 1-9), its search page 2026-11-23 |
