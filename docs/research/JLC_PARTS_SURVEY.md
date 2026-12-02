# JLCPCB parts survey for DroneChirp-TXR (RF/clock board)

**Query time:** 2026-11-22, 10:04 to 10:33 PST (-08:00), JLCPCB `selectSmtComponentList` API via
`tools/jlc_api.py` (answers cached in `tools/jlc_cache.json` with per-query timestamps).
Stock and price are a snapshot from that moment. "$ @10" is JLCPCB's unit price at quantity 10, in USD.

**Since 2026-12-01** the flight reference is 125 MHz (the drone's LBE-1421; docs/HARNESS.md) and the LTC6957-1 is
DNP on both boards (the pod's docs/review/DECISIONS.md). This survey's "10 MHz" rows are the design case it was written for;
10 MHz stays a lab reference.

**How to read the tables**

- Lib: `Basic` = no setup fee. `Preferred` = Extended part that JLCPCB treats like Basic for the fee.
  `Ext` = Extended, about $3 setup fee per distinct part.
- Stock flags: **(0)** = none in stock. **(risky)** = fewer than 20. (thin) = 20 to 49.
  For ICs, 50 or more counts as usable.
- Search method: MPN queries (top 30 hits each), plus category sweeps with `stockFlag` (every in-stock
  part in LCSC categories "Balun", "RF Attenuators", "RF Detectors", "RF Directional Coupler",
  "Flip Flops", "Clock Generators, PLLs, Frequency Synthesizers", "Clock Buffers, Drivers, Distributors",
  "RF Amplifiers", "Coaxial Connectors (RF)", "Temperature Compensated Crystal Oscillators (TCXO)",
  and the keywords "125MHz" and "156.25MHz"). Sweeps catch alternates that MPN searches miss.
- Brands with an `H2`/`H3`/`HT`/`XR`/`S` prefix on a Mini-Circuits or MACOM MPN (HenryTech, XR,
  Sunltech, and others) are Chinese pin-compatible clones. They are well stocked but unverified.
  The same goes for Archiwave `ARW` parts, which look like ADI/pSemi equivalents.
- I did not fetch any datasheets. Notes about function come from LCSC attributes or general knowledge.
  Check anything that matters (divider ratios, isolation, footprints) against the datasheet.


## Recommendations at a glance

| # | Category | Pick (stock) | Backup |
|---|---|---|---|
| 1 | 3.75 GHz synthesizer | **LMX2572RHAR** C2665711 (1418) | LMX2582RHAR C2864397 (113); MAX2871 C7458627 (1942) cannot make 125/156.25 MHz |
| 1b | Transceiver reference / jitter cleaner | **LMK03318RHSR** C2860827 (2195) or **CDCM6208V1RGZR** C544567 (1489) | LMK04832NKDR C2666119 (1821; outputs only up to 3.255 GHz) |
| 2 | Fanout to 4 GHz | **ADCLK944BCPZ-R7** C514318 (165), 1:4 LVPECL | ADCLK950 C514320 (91), 1:10; NB7L1008MNTXG C899920 (33), 1:8 |
| 3 | D flip-flop at 3.75 Gb/s or more | **NB7V52MMNHTBG** C603398 (24, thin) | MC100EP52MNR4G C899644 (1000), rated about 3 GHz, so marginal |
| 4 | 10 MHz squaring | **LTC6957IMS-2** C689886 (222) | TLV3601DBVR C5213958 (3209); ADCMP600 C93798 (1557) |
| 5 | Balun, 100 ohm diff to 50 ohm | **TCM2-33X+** C5445202 (269), 1:2, 30 MHz to 3 GHz | Clones H3-TCM2-63WX+ C22383437 (1030), STCM233WX+ C55539829 (458); 1:1 MABA-007159 C350943 (15239) |
| 6 | Gain block | **ADL5611ARKZ-R7** C208262 (1459) | GVA-63+ C3193270 (2977); PGA-103+ C3008207 (695) |
| 7 | Step attenuator | **PE43711B-Z** C470929 (1075) | PE4312C-Z C500480 (1479); HMC1122LP4METR C481892 (1654) |
| 8 | RMS detector, temperature-compensated | **LTC5582IDD#TRPBF** C688692 (283) | AD8362ARUZ C514262 (1130); log type AD8317 C578693 (2717) |
| 9 | Directional coupler | **HHM22152A2** C2654262 (3774), 450 MHz and up | H3-TCD-12-222X+ C22383448 (672); DBTC-17-5+ C2683462 (100) |
| 10 | L/C for filters | **Murata LQW15AN** (0402, 75 values) and **GJM1555C** (0402 high-Q C0G) | LQW18AN (0603); GRM1555C |
| 11 | Ultra-low-noise LDO | **LT3045EMSE** C666577 (5731) | ADM7150ACPZ-3.3 C658437 (1438); TPS7A9401 C5220127 (10262) |
| 12 | Buck, 6S battery to 4-5 V | **TPS62933FDRLR** C5219272 (2687), forced PWM, 30 V | LT8609AEMSE C673982 (2095); LMR33630ADDAR C841384 (24520) |
| 13 | Temperature sensor and heater | **TMP117AIDRVR** C699536 (6594); NTC NCP18XH103F03RB C13564; 2512 25121WF200JT4E C41950; AO3400A C20917 (Basic) | STS40, TMP119 |
| 14 | MCU | **STM32G031G8U6** C432211 (9999) | STM32C031G6U6TR C7324966 (3301); STM32G071CBU6 C529343 (1686) |
| 15 | Edge SMA | Female: **Molex 73251-2120** C19807503 (2082); Samtec SMA-J-P-H-ST-EM1 C5199907 (1008). Male: HJ-SMA362 C2905338 (3430) | U.FL: Hirose C88374 (268k) |
| 15b | SYZYGY TXR | QSE-014-01-L-D-DP-A C7329986 (77) | QTE-014-01-F-D-DP-A C5836088 (38); the exact QTE-014-02-L-D-DP-A has 0 |
| 16 | Backup XO / TCXO | 156.25 MHz LVDS: OB2EL89CLIB112YLC-156.25M C7425469 (4799). 125 MHz LVDS: CO53D6-125.000-33KDTSN C2925607 (2477). 10 MHz TCXO: OW2EL89CEIUXK7YLC-10M C55266004 (2929, 0.5 ppm) | SiT9121 parts (about 500 each) |



## 1. PLL / synthesizers (3.75 GHz from 10 MHz) and jitter cleaners

**Recommendation.** **LMX2572RHAR** (C2665711, 1418 in stock, $11.60). Its VCO covers 3.2 to 6.4 GHz, so 3.75 GHz
comes straight from the VCO on OUTA. OUTB can take the channel divider: 3750 / 24 = 156.25 MHz exactly.
3750 / 30 = 125 MHz is not possible because /30 is not a divider value. **Verify the channel-divider list and
whether OUTA and OUTB can run at different frequencies in the datasheet.**
Second choice: **LMX2582RHAR** (C2864397, 113, $9.67; VCO 3.55 to 7.1 GHz, similar divider arrangement).
MAX2870/MAX2871 (about 2000 each, $8 to $10) are well stocked, but their dividers are powers of 2 only,
which gives no 125 or 156.25 MHz from 3.75 GHz, and their phase noise is worse.
To get 125 MHz from the 10 MHz reference, use a separate cleaner/generator: **LMK03318RHSR** (C2860827, 2195,
$9.22) or **CDCM6208V1RGZR** (C544567, 1489, $5.84). Check that their input range accepts 10 MHz.
LMK04832 (1821) is a strong jitter cleaner, but its maximum output is 3.255 GHz, so it cannot make 3.75 GHz directly.
Not stocked: LMX2615, ADF4372, ADF5356, ADF5610, HMC834, HMC7044, Si5345, Si5395.

| LCSC | MPN | Package | Lib | Stock | $ @10 | Notes |
|---|---|---|---|---:|---:|---|
| C2665711 | LMX2572RHAR | VQFN-40-EP(6x6) | Ext | 1418 | 11.60 | **pick**: 6.4 GHz, 2 outputs, integrated VCO |
| C2864397 | LMX2582RHAR | VQFN-40-EP(6x6) | Ext | 113 | 9.67 | 5.5 GHz synth, VCO 3.55 to 7.1 GHz |
| C2666418 | LMX2592RHAR | VQFN-40-EP(6x6) | Ext | 72 | 33.47 | 9.8 GHz, 49 fs; pricey |
| C5215036 | LMX2595RHAR | VQFN-40(6x6) | Ext | 87 | 79.53 | 20 GHz, 45 fs; overkill |
| C2862572 | LMX2594RHAR | VQFN-40-EP(6x6) | Ext | 7 **(risky)** | 94.43 | 15 GHz; stock 7 |
| C5215031 | LMX2820RTCR | VQFN-48(7x7) | Ext | 136 | 121.84 | 22.6 GHz; $122 |
| C7458627 | MAX2871ETJ+T | TQFN-32(5x5) | Ext | 1942 | 8.17 | 23.5 MHz to 6 GHz frac-N; dividers are powers of 2 only |
| C7454677 | MAX2870ETJ+T | TQFN-32(5x5) | Ext | 2129 | 10.40 | MAX2870 (sibling of 2871) |
| C654681 | ADF4351BCPZ | LFCSP-32(5x5) | Ext | 303 | 12.73 | 4.4 GHz frac-N; dividers are powers of 2 only |
| C98705 | ADF4350BCPZ-RL7 | LFCSP-32(5x5) | Ext | 166 | 12.29 | ADF4350, 4.4 GHz |
| C514408 | HMC833LP6GETR | SMT-40(6x6) | Ext | 86 | 16.42 | HMC833, 6 GHz frac-N |
| C661825 | HMC835LP6GETR | VFQFN-40(6x6) | Ext | 346 | 11.76 | HMC835, up to 4.1 GHz |
| C461530 | HMC830LP6GETR | VQFN-40-EP(6x6) | Ext | 66 | 9.34 | HMC830, 3 GHz max: too low |
| C495333 | ADF4159CCPZ-RL7 | LFCSP-24(4x4) | Ext | 2247 | 10.82 | ADF4159, PLL only (needs an external VCO) |
| C578975 | ADF4002BCPZ-RL7 | LFCSP-20(4x4) | Ext | 1962 | 6.97 | ADF4002, integer-N to 400 MHz; for disciplining a VCXO |
| C654704 | ADF4371BCCZ | LGA-48(7x7) | Ext | 10 **(risky)** | 497.33 | ADF4371, 32 GHz; $497, stock 10 |
| C578986 | ADF4356BCPZ | LFCSP-32(5x5) | Ext | 4 **(risky)** | 76.57 | ADF4356; stock 4 |
| C2666119 | LMK04832NKDR | WQFN-64-EP(9x9) | Ext | 1821 | 31.26 | LMK04832 dual-loop jitter cleaner, 3.255 GHz max |
| C478068 | LMK04828BISQ/NOPB | WQFN-64-EP(9x9) | Ext | 135 | 21.54 | LMK04828, 3.08 GHz max |
| C2662714 | LMK05318RGZT | VQFN-48-EP(7x7) | Ext | 166 | 14.73 | LMK05318 network synchronizer, 800 MHz outputs |
| C5215085 | LMK5B33216RGCR | VQFN-64(9x9) | Ext | 10 **(risky)** | 68.33 | LMK5B33216; stock 10 |
| C2860827 | LMK03318RHSR | WQFN-48-EP(7x7) | Ext | 2195 | 9.22 | LMK03318 ultra-low-jitter generator, outputs to 1 GHz |
| C544831 | LMK03328RHSR | WQFN-48-EP(7x7) | Ext | 11 **(risky)** | 10.47 | LMK03328; stock 11 |
| C544567 | CDCM6208V1RGZR | VQFN-48-EP(7x7) | Ext | 1489 | 5.84 | CDCM6208V1, 8 outputs, 800 MHz |
| C2870969 | CDCE62005RGZR | VQFN-48-EP(7x7) | Ext | 10 **(risky)** | 13.11 | CDCE62005; stock 10 |
| C1519875 | SI5341D-D-GM | QFN-64-EP(9x9) | Ext | 10 **(risky)** | 24.54 | Si5341; stock 10 |
| C1500524 | SI5332B-D-GM2 | VQFN-40-EP(6x6) | Ext | 12 **(risky)** | 20.45 | Si5332; stock 12 |
| C481893 | AD9528BCPZ-REEL7 | LFCSP-72(10x10) | Ext | 500 | 17.26 | AD9528, 1.25 GHz |
| C653497 | AD9516-1BCPZ | LFCSP-64(9x9) | Ext | 14 **(risky)** | 16.70 | AD9516-1; stock 14 |
| C514402 | HMC7043LP7FETR | LFCSP-48(7x7) | Ext | 5 **(risky)** | 21.16 | HMC7043 fanout/divider; stock 5 |
| C579571 | HMC7044LP10BE | LFCSP-68(10x10) | Ext | 0 **(0)** | 281.32 | HMC7044 |


## 2. Clock/data fanout buffers good to about 4 GHz

**Recommendation.** **ADCLK944BCPZ-R7** (C514318, 165, $10.45): 1:4 LVPECL, 7 GHz, 3x3 LFCSP.
For more outputs, **ADCLK950BCPZ-REEL7** (C514320, 91, $7.80): 1:10 LVPECL, 4.8 GHz, 2:1 input mux.
**NB7L1008MNTXG** (C899920, 33, thin): 1:8, 7 GHz.
For a 1:2 part, the only candidates are ADCLK925 (C514317, 8) and NB7L14M (C891910, 10), and both are risky.
In practice, use the ADCLK944 with 2 outputs unused.
LMK00304 (1828 in stock) and LMK1D1204 (801) are well stocked but rated 3.1 GHz and 2 GHz. They are fine for
125 or 156.25 MHz fanout, not for 3.75 GHz.
Not stocked: ADCLK946, ADCLK948, HMC987, SY89833, SY58011, SY58012, NB7V33M.

| LCSC | MPN | Package | Lib | Stock | $ @10 | Notes |
|---|---|---|---|---:|---:|---|
| C514318 | ADCLK944BCPZ-R7 | LFCSP-16(3x3) | Ext | 165 | 10.45 | **pick**: 1:4 LVPECL, 7 GHz |
| C514320 | ADCLK950BCPZ-REEL7 | LFCSP-40(6x6) | Ext | 91 | 7.80 | 1:10 LVPECL, 4.8 GHz |
| C899920 | NB7L1008MNTXG | QFN-32(5x5) | Ext | 33 (thin) | 10.11 | NB7L1008M, 1:8, 7 GHz |
| C897405 | NB7L1008MNG | QFN-32-EP(5x5) | Ext | 10 **(risky)** | 14.32 | NB7L1008M, other package code |
| C514321 | ADCLK954BCPZ-REEL7 | LFCSP-40(6x6) | Ext | 20 (thin) | 99.37 | ADCLK954, 1:12, 4.8 GHz; $99 |
| C891910 | NB7L14MNTXG | QFN-16-EP(3x3) | Ext | 10 **(risky)** | 22.05 | NB7L14M, 1:4 CML, 8 GHz |
| C514317 | ADCLK925BCPZ-R7 | LFCSP-16(3x3) | Ext | 8 **(risky)** | 17.68 | ADCLK925, dual 1:2, 7.5 GHz |
| C1545804 | ADCLK905BCPZ-WP | LFCSP-16-VQ(3x3) | Ext | 10 **(risky)** | 22.15 | ADCLK905, 1:1, 7.5 GHz |
| C631879 | SY89851UMG | QFN-16 | Ext | 10 **(risky)** | 6.48 | SY89851U, 4 GHz per LCSC |
| C603393 | NB7L585MNR4G | QFN-32-EP(5x5) | Ext | 10 **(risky)** | 15.91 | NB7L585, 5 GHz |
| C897855 | NB6L14MNG | QFN-16(3x3) | Ext | 28 (thin) | 14.26 | NB6L14, 3 GHz only |
| C2672937 | LMK00304SQX/NOPB | WQFN-32-EP(5x5) | Ext | 1828 | 5.39 | LMK00304, 3.1 GHz: for 125/156 MHz |
| C2985730 | LMK1D1204RGTR | VQFN-16(3x3) | Ext | 801 | 5.28 | LMK1D1204 LVDS, 2 GHz: for 125/156 MHz |
| C179696 | CDCLVP1204RGTR | VQFN-16-EP(3x3) | Ext | 100 | 2.53 | CDCLVP1204, 2 GHz |
| C701736 | CDCLVP1102RGTT | VQFN-16-EP(3x3) | Ext | 4 **(risky)** | 8.02 | CDCLVP1102 |
| C544770 | LMK00101SQ/NOPB | WQFN-32-EP(5x5) | Ext | 20 (thin) | 3.82 | LMK00101 LVCMOS, 200 MHz |
| C631826 | SY58020UMG | MLF-16 | Ext | 1 **(risky)** | 14.30 | SY58020 |
| C654482 | ADCLK946BCPZ | LFCSP-24(4x4) | Ext | 0 **(0)** | 8.47 | ADCLK946 |
| C578960 | ADCLK948BCPZ | LFCSP-32(5x5) | Ext | 0 **(0)** | 18.15 | ADCLK948 |
| C1520063 | HMC987LP5E | QFN-32(5x5) | Ext | 0 **(0)** | 8.25 | HMC987 |


## 3. High-speed D flip-flops (3.75 Gb/s or more, CML/ECL)

**Recommendation.** This category has the weakest supply on the board.
**NB7V52MMNHTBG** (C603398, **24**, $26.13) is the only stocked D-FF clearly rated well above 4 GHz
(12 GHz, 1.8/2.5 V CML/RSECL). The other package code, NB7V52MMNG, has 0 in stock. Buy them early or consign parts.
**MC100EP52MNR4G** (C899644, 1000, $8.27) is plentiful, but LCSC lists it at 3 GHz. A 3.75 GHz clock is at or
past its limit: check the datasheet's f_max and toggle curves before relying on it.
NB4L52 (C891899, 7) is rated 4 GHz but risky.
The latched comparators ADCMP582 and ADCMP572 (10 and 14 in stock) are risky too.
Not stocked or not listed: NB7L52, NB6L52, SY58052U, SY100EP52, SY89547, HMC853, HMC723, HMC747, HMC749, ADCMP580.
The "Flip Flops" category sweep (830 in-stock parts) found no other ECL/CML part above 3 GHz.

| LCSC | MPN | Package | Lib | Stock | $ @10 | Notes |
|---|---|---|---|---:|---:|---|
| C603398 | NB7V52MMNHTBG | QFN-16-EP(3x3) | Ext | 24 (thin) | 26.13 | **pick**: 12 GHz D-FF, CML/RSECL, 1.71 to 2.625 V |
| C463109 | NB7V52MMNG | QFN-16(3x3) | Ext | 0 **(0)** | 16.14 | NB7V52MMNG |
| C899644 | MC100EP52MNR4G | DFN-8-EP(2x2) | Ext | 1000 | 8.27 | 100EP D-FF, DFN-8; LCSC says 3 GHz (marginal) |
| C603229 | MC100EP52DG | SOIC-8 | Ext | 52 | 8.66 | MC100EP52 in SOIC-8 |
| C603230 | MC100EP52DR2G | SOIC-8 | Ext | 10 **(risky)** | 16.22 | MC100EP52 SOIC-8 T&R |
| C891899 | NB4L52MNR2G | QFN-16-EP(3x3) | Ext | 7 **(risky)** | 17.40 | NB4L52, 4 GHz, 2.5/3.3/5 V |
| C899669 | MC10EP51MNTAG | DFN-8-EP(2x2) | Ext | 10 **(risky)** | 7.95 | MC10EP51 reset D-FF, 3 GHz |
| C632352 | SY10EP51VMG-TR | MLF-8 | Ext | 10 **(risky)** | 5.45 | SY10EP51V |
| C220629 | SY55852UKG | MSOP-10 | Ext | 8 **(risky)** | 16.16 | SY55852U, 2.5 GHz |
| C603214 | MC100EP131FAG | LQFP-32(7x7) | Ext | 10 **(risky)** | 26.29 | MC100EP131 quad D-FF, 3 GHz |
| C578968 | ADCMP582BCPZ-RL7 | LFCSP-16(3x3) | Ext | 10 **(risky)** | 24.33 | ADCMP582 latched comparator (RSPECL output) |
| C654505 | ADCMP572BCPZ-RL7 | LFCSP-16(3x3) | Ext | 14 **(risky)** | 50.71 | ADCMP572 latched comparator |
| C879511 | ADCMP580BCPZ-WP | LFCSP-16(3x3) | Ext | 0 **(0)** | 36.87 | ADCMP580 |
| C662771 | HMC853LC3TR | CSMT-16(3x3) | Ext | 0 **(0)** | 233.24 | HMC853, 28 GHz |
| C605674 | HMC723LP3E | QFN-16-EP(3x3) | Ext | 0 **(0)** | 216.26 | HMC723, 13 GHz |
| C632486 | SY89547LMG-TR | QFN-32(5x5) | Ext | 0 **(0)** | 26.20 | SY89547L |


## 4. Reference-input squaring / clock receivers (10 MHz sine or square)

**Recommendation.** For the lowest added jitter on a sine input, use **LTC6957IMS-2** (C689886, 222, $25.01, LVDS
output) or **LTC6957IMS-1** (C689884, 54, LVPECL output).
Cheaper options are **TLV3601DBVR** (C5213958, 3209, $4.13, 2.5 ns) and **ADCMP600BRJZ** (C93798, 1557, $4.15).
For an LVDS-output comparator, ADCMP605 (35) or LMH7220 (184).
Once the signal is square, use **LMK1C1102PWR** (C2859546, 11333, $0.92) or LMK1C1104 to fan the 10 MHz out.
Schmitt gates (SN74LVC1G14, 174k) work, but they add more jitter on a slow sine.
NB3N551 is not stocked.

| LCSC | MPN | Package | Lib | Stock | $ @10 | Notes |
|---|---|---|---|---:|---:|---|
| C689886 | LTC6957IMS-2#TRPBF | MSOP-12-0.65mm | Ext | 222 | 25.01 | **pick**: sine to LVDS, low additive jitter |
| C689884 | LTC6957IMS-1#TRPBF | MSOP-12-0.65mm | Ext | 54 | 21.42 | LVPECL output version |
| C93798 | ADCMP600BRJZ-REEL7 | SOT-23-5 | Ext | 1557 | 4.15 | ADCMP600, SOT-23-5, TTL/CMOS output |
| C578969 | ADCMP601BKSZ-REEL7 | SC-70-6 | Ext | 143 | 6.49 | ADCMP601 with latch |
| C207991 | ADCMP602BRMZ | MSOP-8 | Ext | 98 | 8.61 | ADCMP602, MSOP-8 |
| C207482 | ADCMP603BCPZ-R7 | LFCSP-12(3x3) | Ext | 83 | 5.50 | ADCMP603 |
| C578970 | ADCMP605BCPZ-R7 | LFCSP-12(3x3) | Ext | 35 (thin) | 7.53 | ADCMP605, LVDS output |
| C5213958 | TLV3601DBVR | SOT-23-5 | Ext | 3209 | 4.13 | TLV3601, 2.5 ns push-pull |
| C6333183 | TLV3602DGKR | VSSOP-8 | Ext | 556 | 7.13 | TLV3602, dual |
| C193413 | TLV3501AIDBVR | SOT-23-6 | Ext | 4691 | 1.69 | TLV3501, 4.5 ns; cheap |
| C689478 | LTC6752IS5#TRPBF | TSOT-23-5 | Ext | 31 (thin) | 9.67 | LTC6752, 2.9 ns |
| C701930 | LMH7322SQ/NOPB | WQFN-24-EP(4x4) | Ext | 59 | 13.78 | LMH7322, dual RSPECL output |
| C206475 | LMH7220MK/NOPB | SOT-23-Thin-6 | Ext | 184 | 5.63 | LMH7220, LVDS output |
| C3659066 | MAX9601EUP+T | TSSOP-20 | Ext | 40 (thin) | 21.07 | MAX9601, dual ECL |
| C124667 | MAX999EUK+T | SOT-23-5 | Ext | 1484 | 1.25 | MAX999 |
| C2859546 | LMK1C1102PWR | TSSOP-8 | Ext | 11333 | 0.92 | LMK1C1102 LVCMOS 1:2 buffer |
| C3613454 | LMK1C1104DQFR | WSON-8(2x2) | Ext | 538 | 1.15 | LMK1C1104 1:4 |
| C7835 | SN74LVC1G14DBVR | SOT-23-5 | Ext | 174168 | 0.06 | Schmitt inverter |
| C212314 | 74LVC1G17SE-7 | SOT-353 | Ext | 5915 | 0.22 | 74LVC1G17 Schmitt buffer |
| C146731 | NB3N551DG | SOIC-8 | Ext | 0 **(0)** | 2.71 | NB3N551 |


## 5. Wideband baluns / RF transformers (300 to 1500 MHz)

**Recommendation.** For 100 ohm differential to 50 ohm single-ended (1:2 impedance), use **Mini-Circuits TCM2-33X+**
(C5445202, 269, $2.44; 30 MHz to 3 GHz). The genuine TCM2-33WX+ (C5445195) has only 1 in stock.
Well-stocked 1:2 clones: H3-TCM2-63WX+ (C22383437, 1030; 30 MHz to 6 GHz) and Sunltech STCM233WX+ (C55539829,
458; a TCM2-33WX+ copy). The genuine MABA-011118 has 0; its H2/H3 clones have 164 and 128.
If a 1:1 transformer with a split 2 x 50 ohm termination is acceptable, **MACOM MABA-007159-000000** (C350943, 15239, $0.54;
4.5 MHz to 3 GHz) and MABACT0059 (3996) are the safest. For better phase balance at the top of the band, TCM1-83X+
(C879838, 3383, $13; 10 MHz to 8 GHz).
Chip LTCC option: **TTM B0322J5050AHF** (C33167189, 2699, $1.34): 300 MHz to 2.2 GHz, 50:50 ohm, about 2 x 1.25 mm.
It sits right at the 300 MHz band edge.
TDK HHM17147A1 (3516) starts at 673 MHz, which is too high.
Johanson BL, Murata LDB/LDM, Coilcraft WBC/PWB, and Anaren BD1631/BD0810/BD1222 have no stock or are narrowband.
Of the 413 in-stock baluns, 79 cover 300 to 1500 MHz. The most useful are below.

| LCSC | MPN | Package | Lib | Stock | $ @10 | Notes |
|---|---|---|---|---:|---:|---|
| C5445202 | TCM2-33X+ | SMD-6P,4.1x3.8mm | Ext | 269 | 2.44 | **pick**: 1:2, 30 MHz to 3 GHz, genuine MCL |
| C22383437 | H3-TCM2-63WX+ | SMD-5P,4.2x4.2mm | Ext | 1030 | 2.70 | clone, 1:2, 30 MHz to 6 GHz |
| C55539829 | STCM233WX+ | SMD-6P,4.3x3.8mm | Ext | 458 | 2.65 | clone of TCM2-33WX+, 1:2, 10 MHz to 3 GHz |
| C5445195 | TCM2-33WX+ | SMD-6P,4.1x3.8mm | Ext | 1 **(risky)** | 11.95 | genuine TCM2-33WX+ |
| C55072708 | HT-TCM2-33WX+ | SMD-6P,4.2x4.2mm | Ext | 10 **(risky)** | 4.53 | clone TCM2-33WX+ |
| C22383433 | H3-TCM2-43X-2+ | SMD-6P,4.2x4.2mm | Ext | 32 (thin) | 2.26 | clone TCM2-43X, 1:2, to 4 GHz |
| C3305026 | MABA-011118 | SMD-6P | Ext | 0 **(0)** | 5.98 | MABA-011118 (1:2, 10 MHz to 10 GHz) |
| C46641356 | H2MABA-011118 | SMD-6P,3.8x3.8mm | Ext | 164 | 9.86 | clone MABA-011118 |
| C50327609 | H3-MABA-011118 | SMD-6P,3.8x3.8mm | Ext | 128 | 8.99 | clone MABA-011118 |
| C3305191 | MABA-010247-2R1250 | SMD-5P | Ext | 25 (thin) | 4.58 | MACOM 1:2, 1 MHz to 1.6 GHz |
| C5549047 | ADTL2-18+ | SMD-6P | Ext | 20 (thin) | 7.70 | 1:2, 30 MHz to 1.8 GHz |
| C3305232 | TTC2-63W+ | SMD-5P | Ext | 2 **(risky)** | 12.57 | 1:2, 100 MHz to 6 GHz, small |
| C350943 | MABA-007159-000000 | SMD-5P | Ext | 15239 | 0.54 | **1:1**, 4.5 MHz to 3 GHz; huge stock |
| C3305082 | MABACT0059 | SMD-5P | Ext | 3996 | 0.58 | 1:1, 4.5 MHz to 3 GHz |
| C2834808 | ETC1-1-13TR | SMD-5P | Ext | 1524 | 0.61 | 1:1, 4.5 MHz to 3 GHz |
| C22383443 | H3-TC1-1-13M+ | SMD-5P,3.8x3.8mm | Ext | 3862 | 0.79 | clone TC1-1-13M+ |
| C879838 | TCM1-83X+ | SMD-6P | Ext | 3383 | 13.01 | 1:1, 10 MHz to 8 GHz, genuine |
| C494678 | TCM1-63AX+ | SMD-6P | Ext | 2182 | 11.85 | 1:1, 10 MHz to 6 GHz, genuine |
| C22383425 | H3-TCM1-63AX+ | SMD-5P,4.2x4.2mm | Ext | 1347 | 2.77 | clone TCM1-63AX+ |
| C5445185 | TCM1-43X+ | SMD-6P | Ext | 198 | 9.76 | 1:1, 10 MHz to 4 GHz |
| C3305083 | MABA-011082 | SMD-6P | Ext | 118 | 2.47 | 1:1, 5 MHz to 8 GHz |
| C33167189 | B0322J5050AHF | SMD | Ext | 2699 | 1.34 | LTCC chip, 300 MHz to 2.2 GHz, 50:50 |
| C695582 | HHM17147A1 | SMD-6P,1.6x0.8mm | Ext | 3516 | 0.11 | LTCC chip, 673 MHz to 2.7 GHz, 50:100 (misses 300 MHz) |
| C5160206 | BD0826J50200AHF | 0805 | Ext | 76 | 1.62 | LTCC, 0.8 to 2.6 GHz, 50:200 |
| C502736 | BD1631J50100AHF | 0805 | Ext | 0 **(0)** | 1.24 | Anaren BD1631 |
| C3304880 | ADTL1-12+ | SMD-6P,7.9x5.6mm | Ext | 17 **(risky)** | 5.94 | ADTL1-12+, 20 MHz to 1.2 GHz |
| C22355873 | H2WBC1-1TL | SMD-6P,4.1x3.8mm | Ext | 137 | 2.47 | clone WBC1-1, to 750 MHz only |
| C3304930 | ETC1.6-4-2-3TR | SMD-5P | Ext | 27 (thin) | 1.74 | 4:1, 500 MHz to 3 GHz |
| C2917679 | 0900BL18B100E | SMD-6P,3.2x1.6mm | Ext | 0 **(0)** | 0.25 | Johanson 0900BL |


## 6. Broadband RF gain blocks (50 ohm, 100 MHz to 2.5 GHz)

**Recommendation.** **ADL5611ARKZ-R7** (C208262, 1459, $4.92): 30 MHz to 6 GHz, 22 dB, P1dB 21 dBm, SOT-89, 5 V.
**GVA-63+** (C3193270, 2977, $1.69): 16 dB.
**PGA-103+** (C3008207, 695): low NF, 23 dBm P1dB.
Others: ADL5545 (941), ADL5602 (800), HMC589A (2232), SKY65017-70LF (1548).
I checked no reverse-isolation (S12) figures. Darlington/MMIC gain blocks are typically about 20 dB, so add a pad
after the amplifier if you need more isolation.
Not stocked: SBB2089Z, SPF5189Z, HMC311 (1), MAAM-011100 (2), BGA2869, HMC740, Mini-Circuits CMA-.

| LCSC | MPN | Package | Lib | Stock | $ @10 | Notes |
|---|---|---|---|---:|---:|---|
| C208262 | ADL5611ARKZ-R7 | SOT-89-3 | Ext | 1459 | 4.92 | **pick**: 22 dB, 30 MHz to 6 GHz |
| C208550 | ADL5545ARKZ-R7 | SOT-89-3 | Ext | 941 | 3.33 | ADL5545, 24 dB |
| C496494 | ADL5602ARKZ-R7 | SOT-89-3 | Ext | 800 | 3.25 | ADL5602, 20 dB, to 4 GHz |
| C579165 | ADL5542ACPZ-R7 | LFCSP-8(3x3) | Ext | 30 (thin) | 7.28 | ADL5542 |
| C3193270 | GVA-63+ | SOT-89 | Ext | 2977 | 1.69 | GVA-63+, 16 dB, 10 MHz to 6 GHz |
| C5445191 | GVA-84+ | SOT-89 | Ext | 127 | 3.12 | GVA-84+, high P1dB |
| C3008207 | PGA-103+ | SOT-89-4 | Ext | 695 | 2.35 | PGA-103+, 18 dB, NF 1.5 |
| C879859 | PGA-105+ | SOT-89-3 | Ext | 897 | 2.24 | PGA-105+, 40 MHz to 2.6 GHz |
| C5240848 | PSA4-5043+ | SOT-343 | Ext | 942 | 1.91 | PSA4-5043+ LNA |
| C661261 | HMC589AST89ETR | SOT-89 | Ext | 2232 | 6.28 | HMC589A, 15 dB, to 4 GHz |
| C2649469 | SKY65017-70LF | SOT-89-3 | Ext | 1548 | 2.00 | SKY65017, 20 dB |
| C5367093 | QPL9547TR7 | DFN-8(2X2) | Ext | 4357 | 5.28 | QPL9547 LNA, NF 0.3 |
| C470902 | SPF5043Z | SOT-343 | Ext | 5710 | 2.90 | SPF5043Z LNA |
| C415710 | TQP3M9009 | SOT-89 | Ext | 507 | 5.34 | TQP3M9009 |
| C920261 | TQP3M9036 | DFN-8-EP(2x2) | Ext | 903 | 3.54 | TQP3M9036 LNA |
| C2654187 | BGA2817,115 | SOT-363 | Ext | 2820 | 0.83 | BGA2817 MMIC, 3.3 V, 0 to 2.2 GHz; cheap |
| C440700 | BGA2818,115 | SOT-363-6 | Ext | 4768 | 1.65 | BGA2818 |
| C879837 | ERA-5SM+ | SMD-4P | Ext | 990 | 2.86 | ERA-5SM+ |
| C3193274 | GALI-S66+ | SOT-89 | Ext | 551 | 2.94 | GALI-S66+ |
| C6587070 | MAR-6SM+ | SMD-4P | Ext | 733 | 1.99 | MAR-6SM+ |
| C2833465 | PHA-1+ | SOT-89-3 | Ext | 507 | 2.57 | PHA-1+, 22 dBm |
| C514409 | HMC8410LP2FETR | LFCSP-6(2x2) | Ext | 500 | 20.01 | HMC8410 LNA, 10 MHz to 10 GHz; $20 |
| C19631614 | SBB5089Z | SOT-89 | Ext | 816 | 6.87 | SBB5089Z; $6.87 |
| C5160672 | SBB2089Z | SOT-89 | Ext | 0 **(0)** | 4.01 | SBB2089Z |
| C1525949 | HMC311LP3E | QFN-16-EP(3x3) | Ext | 1 **(risky)** | 13.67 | HMC311 |
| C3189935 | MAAM-011100-TR1000 | TDFN-6(1.5x1.2) | Ext | 2 **(risky)** | 18.66 | MAAM-011100 |


## 7. Digital step attenuators and fixed attenuators

**Recommendation.** **pSemi PE43711B-Z** (C470929, 1075, $3.28): 9 kHz to 6 GHz, 7-bit, 0.25 dB steps, serial/parallel.
**PE4312C-Z** (C500480, 1479, $2.40): 1 MHz to 4 GHz, 6-bit, 0.5 dB steps.
**HMC1122LP4METR** (C481892, 1654, $6.95).
HMC472A (697) and HMC542B (876) are also well stocked.
Archiwave ARW621A (C49842520, 3473, $0.87) looks like a PE4302-class clone; it is unverified.
Not stocked: PE4302, PE4305, PE4306, PE43703, F1958, F1956, F1953, SKY12347, SKY12343, RFSA3713/3714, MAAD-011021.
HMC624A has 8 (risky) and DAT-31R5A has 87.
For fixed pads, plain 0402 thick-film resistors (Basic) make adequate pi pads at 1.5 GHz. Integrated options:
Susumu PAT1220 6 dB (464) and PAT0816 3 dB (401) (other values out of stock); Mini-Circuits YAT-xA+ (2 x 2 mm,
18 GHz; 1 dB 304, 3 dB 365, 10 dB 65, 20 dB 47); Panasonic EXB24AT 6 dB array (4189).

| LCSC | MPN | Package | Lib | Stock | $ @10 | Notes |
|---|---|---|---|---:|---:|---|
| C470929 | PE43711B-Z | QFN-24-EP(4x4) | Ext | 1075 | 3.28 | **pick**: 7-bit, 0.25 dB steps, 6 GHz |
| C2654160 | PE43712B-Z | VFQFN-32-EP(5x5) | Ext | 219 | 5.80 | PE43712, 5x5 |
| C500480 | PE4312C-Z | QFN-20-EP(4x4) | Ext | 1479 | 2.40 | 6-bit, 0.5 dB steps, 4 GHz |
| C7327101 | PE4314B-Z | VFQFN-20-EP | Ext | 801 | 1.82 | PE4314, 2.5 GHz |
| C470906 | PE43205B-Z | QFN-12-EP(3x3) | Ext | 51 | 3.11 | PE43205, 2-bit (6/12 dB) |
| C481892 | HMC1122LP4METR | QFN-24-EP(4x4) | Ext | 1654 | 6.95 | HMC1122, 0.1 to 6 GHz, 0.5 dB |
| C662546 | HMC1119LP4METR | LFCSP-24(4x4) | Ext | 89 | 6.36 | HMC1119, 0.25 dB |
| C208585 | HMC472ALP4ETR | QFN-24-EP(4x4) | Ext | 697 | 4.27 | HMC472A, parallel, DC to 3.8 GHz |
| C579554 | HMC542BLP4ETR | QFN-24-EP(4x4) | Ext | 876 | 7.12 | HMC542B, DC to 4 GHz |
| C662314 | HMC624ALP4ETR | QFN-24-EP(4x4) | Ext | 8 **(risky)** | 10.34 | HMC624A |
| C20231695 | DAT-31R5A-PN+ | QFN-20-EP(4x4) | Ext | 87 | 9.97 | DAT-31R5A-PN+ |
| C49842520 | ARW621A | QFN-20(4x4) | Ext | 3473 | 0.87 | Archiwave clone, 1 MHz to 6 GHz, 0.5 dB |
| C49842521 | ARW637 | QFN-24(4x4) | Ext | 220 | 1.16 | Archiwave clone, 0.25 dB |
| C1525927 | F1958NBGK | QFN-24-EP(4x4) | Ext | 0 **(0)** | 11.01 | F1958 |
| C2654127 | SKY12347-362LF | VFQFN-24-EP(4x4) | Ext | 0 **(0)** | 2.50 | SKY12347 |
| C470927 | RFSA3713TR7 | QFN-16-EP(3x3) | Ext | 0 **(0)** | 3.56 | RFSA3713 |
| C32951947 | PAT1220-C-6DB-T5 | SMD-3P,2x1.2mm | Ext | 464 | 0.53 | fixed 6 dB, 0805-ish, to 3 GHz |
| C2655485 | PAT0816-C-3DB-T5 | SMD-3P,1.6x0.8mm | Ext | 401 | 0.53 | fixed 3 dB, 0603, to 10 GHz |
| C2151339 | PAT0510S-C-9DB-T10 | 0402 | Ext | 0 **(0)** | 0.22 | PAT0510S 9 dB 0402 |
| C7130291 | YAT-1A+ | VDFN-6-EP | Ext | 304 | 2.88 | fixed 1 dB, to 18 GHz |
| C5205332 | YAT-3A+ | SMD-6P | Ext | 365 | 2.91 | fixed 3 dB |
| C5839318 | YAT-10A+ | VDFN-6-EP | Ext | 65 | 2.99 | fixed 10 dB |
| C5181338 | YAT-20A+ | VDFN-6-EP | Ext | 47 (thin) | 2.95 | fixed 20 dB |
| C153012 | EXB24AT6AR5X | 0404 | Ext | 4189 | 0.13 | 6 dB 0404 array, to 3 GHz |
| C19192361 | LAT-10+ | SOT-143 | Ext | 50 | 4.64 | LAT-10+, SOT-143 |


## 8. RF power detectors (300 to 1500 MHz, temperature-compensated)

**Recommendation (RMS).** **LTC5582IDD#TRPBF** (C688692, 283, $14.56): RMS detector, 40 MHz to 10 GHz,
-57 to +2 dBm, temperature compensated, ±0.5 dB.
**AD8362ARUZ-REEL7** (C514262, 1130, $12.40): RMS, 50 Hz to 3.8 GHz, 60 dB range.
ADL5501 (C208240, 835, $5.20) is a small, cheap RMS detector, but LCSC does not tag it as temperature-compensated.
HMC909 (284) is RMS with temperature compensation.
**Log detectors** (fine for a CW chirp): AD8317 (2717), AD8319 (4430, $4.76), AD8318 (50), LMH2110 (3023, $1.24).
Not stocked: LTC5596, ADL5902, ADL6010, HMC1021, HMC611, HMC713, MAX2015.
LTC5587, ADL5904, ADL5906, AD8363, and HMC1020 have fewer than 20 each.

| LCSC | MPN | Package | Lib | Stock | $ @10 | Notes |
|---|---|---|---|---:|---:|---|
| C688692 | LTC5582IDD#TRPBF | DFN-10-EP(3x3) | Ext | 283 | 14.56 | **pick**: RMS, temperature-compensated, 40 MHz to 10 GHz |
| C514262 | AD8362ARUZ-REEL7 | TSSOP-16 | Ext | 1130 | 12.40 | RMS, 50 Hz to 3.8 GHz |
| C208240 | ADL5501AKSZ-R7 | SC-70-6 | Ext | 835 | 5.20 | RMS, -18 to +6 dBm, SC-70 |
| C462179 | HMC909LP4ETR | QFN-24-EP(4x4) | Ext | 284 | 5.62 | RMS, temperature-compensated, 0.1 to 5.8 GHz |
| C2654224 | LMH2120UMX/NOPB | DSBGA-6(0.8x1.2) | Ext | 58 | 2.71 | LMH2120 RMS, DSBGA |
| C130107 | AD8361ARMZ-REEL7 | MSOP-8 | Ext | 37 (thin) | 15.79 | AD8361 TruPwr |
| C578712 | AD8363ACPZ-R7 | LFCSP-16(4x4) | Ext | 12 **(risky)** | 20.56 | AD8363 RMS |
| C688698 | LTC5587IDD#TRPBF | DFN-12-EP(3x3) | Ext | 6 **(risky)** | 15.41 | LTC5587 RMS + ADC |
| C206813 | ADL5904ACPZN-R7 | LFCSP-16(3x3) | Ext | 2 **(risky)** | 21.44 | ADL5904 |
| C579172 | ADL5906ACPZN-R7 | LFCSP-16(4x4) | Ext | 2 **(risky)** | 15.97 | ADL5906 |
| C579170 | ADL5902ACPZ-R7 | LFCSP-16(4x4) | Ext | 0 **(0)** | 24.45 | ADL5902 |
| C688714 | LTC5596IDC#TRPBF | DFN-8-EP(2x2) | Ext | 0 **(0)** | 92.00 | LTC5596 |
| C657791 | ADL5920ACPZ-R7 | LFCSP-32(5x5) | Ext | 10 **(risky)** | 55.95 | ADL5920 bidirectional bridge + RMS; $56 |
| C578693 | AD8317ACPZ-R7 | LFCSP-8(2x3) | Ext | 2717 | 11.60 | log, temperature-compensated, 1 MHz to 10 GHz |
| C21652 | AD8319ACPZ-R7 | DFN-8-EP(2x3) | Ext | 4430 | 4.76 | log, -43 to 0 dBm |
| C578694 | AD8318ACPZ-REEL7 | LFCSP-16(4x4) | Ext | 50 | 12.26 | log, 1 MHz to 8 GHz |
| C652687 | AD8314ARMZ-REEL | MSOP-8 | Ext | 2244 | 2.50 | AD8314 log, 2.7 GHz |
| C44417 | MAX4003EUA+T | MSOP-8 | Ext | 438 | 2.79 | MAX4003 log |
| C129356 | LMH2110TMX/NOPB | WFBGA-6 | Ext | 3023 | 1.24 | LMH2110 log, DSBGA-6 |
| C459867 | LT5534ESC6#TRPBF | SC-70-6 | Ext | 242 | 10.22 | LT5534 log |
| C580924 | LTC5507ES6#TRPBF | TSOT-23-6L | Ext | 112 | 6.58 | LTC5507 envelope, to 1 GHz |
| C494995 | HMC1020LP4ETR | QFN-24-EP(4x4) | Ext | 8 **(risky)** | 12.64 | HMC1020 RMS |
| C49842504 | ARW28340 | DFN-8(2x3) | Ext | 5693 | 1.40 | Archiwave, unverified |
| C49842502 | ARW22347CR7 | CP-8 | Ext | 2721 | 0.76 | Archiwave, unverified |


## 9. RF directional couplers (300 to 1500 MHz)

**Recommendation.** There is no stocked chip coupler that is flat across the full 300 to 1500 MHz band.
**TDK HHM22152A2** (C2654262, 3774, $0.09; 1.6 x 0.8 mm, 450 MHz to 3.8 GHz, 27.5 dB coupling).
Expect weaker coupling below 450 MHz; calibrate against frequency.
For true 300 MHz coverage, use transformer couplers: HenryTech **H3-TCD-12-222X+** (C22383448, 672, $1.65; a clone,
5 MHz to 2.25 GHz, 13.4 dB) or genuine Mini-Circuits **DBTC-17-5+** (C2683462, 100, $4.92; 50 MHz to 2 GHz, 17.5 dB).
TCD-9-1W+ and TCD-20-4X+ have only 20 to 25 each.
Anaren/TTM X3C09P1, 1P510, 1P503, and the DC series all have 0 in stock.

| LCSC | MPN | Package | Lib | Stock | $ @10 | Notes |
|---|---|---|---|---:|---:|---|
| C2654262 | HHM22152A2 | 0603 | Ext | 3774 | 0.09 | **pick** chip: 450 MHz to 3.8 GHz, 27.5 dB |
| C380024 | HHM22106B1 | SMD-6P,1.6x0.8mm | Ext | 379 | 0.14 | 700 MHz to 2.7 GHz, 28 dB |
| C415328 | HHM22137A1 | SMD | Ext | 196 | 0.12 | 578 MHz to 12.75 GHz, 27 dB |
| C201816 | RFCPL1608070P38Q1C | SMD-6P,1.6x0.8mm | Ext | 4003 | 0.06 | Walsin, 698 MHz to 2.69 GHz, 27.5 dB |
| C2654266 | CP0402W2700FNTR | 0402 | Ext | 443 | 0.81 | 0402, 0.7 to 2.7 GHz |
| C22383448 | H3-TCD-12-222X+ | SMD-5P,3.8x3.8mm | Ext | 672 | 1.65 | **pick** wideband: clone, 5 MHz to 2.25 GHz, 13.4 dB |
| C2683462 | DBTC-17-5+ | SMD-5P | Ext | 100 | 4.92 | genuine MCL, 50 MHz to 2 GHz, 17.5 dB |
| C3176784 | DBTC-7-152L+ | SMD-5P | Ext | 33 (thin) | 3.61 | DBTC-7-152L+, 10 MHz to 1.5 GHz, 7 dB |
| C3176910 | TCD-9-1W+ | SMD-6P | Ext | 25 (thin) | 2.71 | TCD-9-1W+, 5 MHz to 2 GHz, 9 dB |
| C3176750 | TCD-20-4X+ | SMD-6P,4.1x3.8mm | Ext | 24 (thin) | 4.39 | TCD-20-4X+, 5 MHz to 1 GHz, 20 dB |
| C53278719 | H3-RDC-20-252-5WX+ | SMD-6P,7.1x6.4mm | Ext | 20 (thin) | 12.96 | clone, 30 MHz to 2.5 GHz, 20 dB |
| C6514748 | BDCN-10-25+ | SMD-6P | Ext | 15 **(risky)** | 4.82 | BDCN-10-25+ bidirectional, 0.8 to 2.5 GHz |
| C52139895 | MHC1500L10 | SMD | Ext | 500 | 3.79 | MEGSINE, 1 to 2 GHz, 10 dB |
| C502683 | X3C09P1-03S | SMD,5.1x6.4mm | Ext | 0 **(0)** | 1.47 | Anaren Xinger X3C09P1 |
| C509386 | 1P510S | SMD | Ext | 0 **(0)** | 2.83 | 1P510S |


## 10. High-Q inductors and C0G capacitors for LC filters

**Inductors.** **Murata LQW15AN (0402 wire-wound) has by far the most values.** It has 75 distinct values from
1 to 47 nH with at least 50 in stock. Values of 10 nH and up come in ±2% (G) at 10k to 66k each, for about $0.05.
Values below 6.8 nH come in ±0.1 nH (B) or ±0.2 nH (C).
Tolerance codes seen: B ±0.1 nH, C ±0.2 nH, D ±0.5 nH, G ±2%, H ±3%, J ±5%.
In 0603, LQW18AN offers 30 values (±0.2 nH below 10 nH, ±2% from 10 to 47 nH).
LQG15HS (multilayer, lower Q) offers 33 values, with ±2% only on 10 of them.
Coilcraft 0402HP/0402CS/0603HP/0603CS, Sunlord SDWL, and Abracon AISC carry only 3 to 19 values each.
Taiyo HK has almost none in stock, and LQP15MN has none.
No RF inductors are Basic. The only Basic inductors are 10 µH ferrite multilayers.

| Series | Size | Values 1-47 nH (stock>=50) | Tolerance codes in stock (count of values) |
|---|---|---:|---|
| LQW15AN | 0402 | 75 | ±0.2nH 41, ±2% 28, ±5% 19, ±3% 18, ±0.1nH 17, ±0.5nH 5 |
| LQW18AN | 0603 | 30 | ±2% 17, ±5% 16, ±0.2nH 10, ±0.5nH 10 |
| LQG15HS | 0402 multilayer | 33 | ±0.1nH 20, ±0.3nH 20, ±5% 13, ±2% 10, ±0.2nH 8, ±3% 6 |
| AISC-0402 | 0402 | 19 | ±2% 14, ±5% 14 |
| AISC-0603 | 0603 | 19 | ±2% 11, ±5% 15 |
| 0603CS | 0603 | 15 | ±5% 9, ±2% 7 |
| 0402CS | 0402 | 11 | ±2% 10, ±5% 5 |
| SDWL1005 | 0402 | 11 | ±5% 6, ±0.3nH 3, ±2% 2, ±0.1nH 1 |
| 0603HP | 0603 | 9 | ±2% 7, ±5% 2 |
| 0402HP | 0402 | 5 | ±5% 4, ±2% 2 |
| LQW04AN | 01005-ish 03015 | 5 | mixed |
| SDWL1608 | 0603 | 3 | ±5% 3 |
| HK1005 | 0402 | 2 | ±5% 2 |
| HK1608 | 0603 | 0 | - |
| LQP15MN | 0402 | 0 | not listed |


LQW15AN values in stock (stock >= 50), by tolerance:


- ±0.1nH: 1.5, 2.4, 2.5, 2.6, 2.7, 2.8, 2.9, 3, 3.2, 3.9, 4.3, 4.7, 4.9, 5.1, 5.8, 6.2, 6.5 nH

- ±0.2nH: 1.3, 1.4, 1.5, 1.6, 1.7, 1.8, 2.2, 2.3, 2.4, 2.5, 2.7, 3, 3.2, 3.3, 3.4, 3.5, 3.6, 3.8, 3.9, 4, 4.2, 4.3, 4.7, 5.1, 5.2, 5.3, 5.4, 5.5, 5.6, 5.7, 5.9, 6, 6.1, 6.2, 7.4, 7.8, 7.9, 8, 8.1, 8.3, 8.4 nH

- ±2%: 6.8, 7.3, 7.5, 8.2, 8.7, 9, 9.1, 9.5, 10, 11, 12, 13, 15, 16, 18, 19, 20, 22, 23, 24, 27, 30, 33, 36, 39, 40, 43, 47 nH

- LQW18AN ±2%: 10, 11, 12, 13, 15, 16, 18, 20, 22, 24, 27, 30, 33, 36, 39, 43, 47 nH; ±0.2 nH: 3.6, 3.9, 4.3, 5.6, 6.2, 6.8, 7.5, 8.2, 8.7, 9.1 nH


Representative LCSC codes:


| LCSC | MPN | Package | Lib | Stock | $ @10 | Notes |
|---|---|---|---|---:|---:|---|
| C3223325 | LQW15AN3N3C10D | 0402 | Ext | 56877 | 0.05 | LQW15AN 3.3 nH ±0.2nH |
| C82919 | LQW15AN6N8G00D | 0402 | Ext | 62602 | 0.06 | LQW15AN 6.8 nH ±2% |
| C90642 | LQW15AN10NG00D | 0402 | Ext | 66549 | 0.05 | LQW15AN 10 nH ±2% |
| C98055 | LQW15AN15NG00D | 0402 | Ext | 33435 | 0.06 | LQW15AN 15 nH ±2% |
| C86129 | LQW15AN22NG00D | 0402 | Ext | 26423 | 0.05 | LQW15AN 22 nH ±2% |
| C113114 | LQW15AN33NG00D | 0402 | Ext | 56092 | 0.04 | LQW15AN 33 nH ±2% |
| C22334 | LQW15AN47NG00D | 0402 | Ext | 41583 | 0.04 | LQW15AN 47 nH ±2% |
| C86136 | LQW18AN6N8C00D | 0603 | Ext | 11718 | 0.05 | LQW18AN 6.8 nH ±0.2nH |
| C86131 | LQW18AN10NG00D | 0603 | Ext | 39578 | 0.04 | LQW18AN 10 nH ±2% |
| C84341 | LQW18AN22NG00D | 0603 | Ext | 15651 | 0.06 | LQW18AN 22 nH ±2% |
| C98076 | LQW18AN47NG00D | 0603 | Ext | 32055 | 0.05 | LQW18AN 47 nH ±2% |
| C464435 | LQG15HS10NG02D | 0402 | Ext | 13975 | 0.05 | LQG15HS 10 nH ±2% |
| C3910448 | LQG15HS22NG02D | 0402 | Ext | 6006 | 0.04 | LQG15HS 22 nH ±2% |

**Capacitors.** **Basic C0G covers only ±5% and 10 pF and up.** 0402: 10, 12, 15, 18, 20, 22, 33, 47, 100 pF
(C32949, C1547, C1548, C1549, C1554, C1555, C1562, C1567, C1546). 0603: 10, 12, 15, 18, 20, 22, 30, 33, 47, 100 pF.
No Basic C0G part is below 10 pF or tighter than ±5%.
For filters, use **Murata GJM1555C (0402 high-Q)**: 91 distinct values from 0.5 to 47 pF.
In stock are ±0.05 pF (W, 60 values, 0.5 to 9.9 pF), ±0.1 pF (B, 52 values), ±0.25 pF (C, 29), ±1% (F, 17 values, 12 to 47 pF),
and ±2% (G, 18 values). They are Extended, $0.02 to $0.06.
GRM1555C (0402 general purpose) has 39 values (±0.05 pF on 8 of them); GRM1885C (0603) has 27.
Murata tolerance letters: W ±0.05 pF, B ±0.1 pF, C ±0.25 pF, D ±0.5 pF, F ±1%, G ±2%, J ±5%.

| LCSC | MPN | Package | Lib | Stock | $ @10 | Notes |
|---|---|---|---|---:|---:|---|
| C72134 | GJM1555C1H1R0WB01D | 0402 | Ext | 23222 | 0.04 | GJM1555C 1 pF ±0.05pF |
| C88887 | GJM1555C1H2R2WB01D | 0402 | Ext | 19751 | 0.06 | GJM1555C 2.2 pF ±0.05pF |
| C161327 | GJM1555C1H4R7BB01D | 0402 | Ext | 14220 | 0.02 | GJM1555C 4.7 pF ±0.1pF |
| C85873 | GJM1555C1H100GB01D | 0402 | Ext | 11247 | 0.03 | GJM1555C 10 pF ±2% |
| C882567 | GJM1555C1H220FB01D | 0402 | Ext | 40580 | 0.05 | GJM1555C 22 pF ±1% |
| C3843411 | GJM1555C1H470GB01D | 0402 | Ext | 5742 | 0.04 | GJM1555C 47 pF ±2% |
| C76946 | GRM1555C1H100JA01D | 0402 | Ext | 327993 | 0.01 | GRM1555C 10 pF ±5% (general purpose) |
| C32949 | CL05C100JB5NNNC | 0402 | Basic | 1860900 | 0.01 | **Basic** 0402 10 pF ±5% C0G |
| C1555 | 0402CG220J500NT | 0402 | Basic | 2185939 | 0.00 | **Basic** 0402 22 pF ±5% C0G |
| C1567 | 0402CG470J500NT | 0402 | Basic | 757751 | 0.00 | **Basic** 0402 47 pF ±5% C0G |


## 11. Ultra-low-noise, high-PSRR LDOs

**Recommendation.** **LT3045EMSE#TRPBF** (C666577, 5731, $6.80; 500 mA, 0.8 µVrms, 20 V in) for the PLL/VCO rail.
**LT3042** (200 mA, about 3000 in stock, $4 to $6) for lighter loads.
**ADM7150ACPZ-3.3** (C658437, 1438) or the SOIC-8-EP version (C658444, 515, $8.00) for 800 mA.
**TPS7A9401DSCR** (C5220127, 10262, $2.02; 0.46 µVrms, 1 A) is the cheapest top-tier option, but its input is
limited to about 5.5 to 6 V, so it must follow a buck.
LT3094 (3236) is the negative-rail version. For general low-noise rails, TPS7A20 (100k, $0.20) and LP5912 (19.5k).
Not stocked: LT3070. TPS7A8300 and TPS7A5301 are thin.

| LCSC | MPN | Package | Lib | Stock | $ @10 | Notes |
|---|---|---|---|---:|---:|---|
| C666577 | LT3045EMSE#TRPBF | MSOP-12-EP | Ext | 5731 | 6.80 | **pick**: 500 mA, 0.8 µVrms, MSOP-12 |
| C514420 | LT3045EDD#TRPBF | DFN-10-EP(3x3) | Ext | 4056 | 6.11 | LT3045, DFN-10 |
| C666568 | LT3042IDD#TRPBF | TDFN-10-EP(3x3) | Ext | 3191 | 6.02 | LT3042, 200 mA |
| C461518 | LT3042EMSE#TRPBF | MSOP-10-EP | Ext | 2273 | 4.02 | LT3042, MSOP-10 |
| C670494 | LT3094EMSE#TRPBF | MSOP-12-EP | Ext | 3236 | 6.11 | LT3094, negative |
| C7452881 | LT3041ADE#PBF | DFN-14-EP(3x4) | Ext | 196 | 20.86 | LT3041, 1 A |
| C658437 | ADM7150ACPZ-3.3-R7 | LFCSP-8-EP(3x3) | Ext | 1438 | 16.84 | ADM7150 3.3 V, 800 mA |
| C658444 | ADM7150ARDZ-3.3-R7 | SOIC-8-EP | Ext | 515 | 8.00 | ADM7150 3.3 V, SOIC-8-EP; cheaper |
| C208146 | ADM7150ACPZ-5.0-R7 | LFCSP-8(3x3) | Ext | 160 | 9.11 | ADM7150 5.0 V |
| C514339 | ADM7151ACPZ-04-R7 | LFCSP-8-WD(3x3) | Ext | 1962 | 5.50 | ADM7151 adjustable |
| C579219 | ADM7154ACPZ-2.5-R7 | LFCSP-8(3x3) | Ext | 100 | 6.73 | ADM7154 2.5 V, 600 mA |
| C209353 | ADM7154ACPZ-3.3-R7 | LFCSP-8(3x3) | Ext | 37 (thin) | 6.42 | ADM7154 3.3 V |
| C209548 | ADM7155ACPZ-04-R7 | LFCSP-8(3x3) | Ext | 164 | 5.52 | ADM7155 adjustable |
| C658475 | ADM7170ACPZ-R7 | LFCSP-8(3x3) | Ext | 1355 | 3.12 | ADM7170, 500 mA, 5 µVrms |
| C90084 | TPS7A4701RGWR | VQFN-20-EP(5x5) | Ext | 3749 | 11.60 | TPS7A4701, 36 V in, 1 A |
| C114839 | TPS7A4700RGWR | VQFN-20-EP(5x5) | Ext | 11477 | 7.10 | TPS7A4700, 1 A |
| C5220127 | TPS7A9401DSCR | WSON-10(3x3) | Ext | 10262 | 2.02 | TPS7A94, 0.46 µVrms, 1 A |
| C2878140 | TPS7A9101DSKR | SON-10-EP(2.5x2.5) | Ext | 1514 | 0.69 | TPS7A91, 1 A |
| C882405 | TPS7A9201DSKR | DFN-10-EP(2.6x2.6) | Ext | 1451 | 4.09 | TPS7A92, 2 A |
| C2872296 | TPS7A9001DSKT | WSON-10-EP(2.5x2.5) | Ext | 651 | 1.74 | TPS7A90, 500 mA |
| C2860640 | TPS7A8300ARGWR | VQFN-20(5x5) | Ext | 62 | 2.87 | TPS7A8300A, 2 A |
| C2876777 | TPS7A5201RPSR | VQFN-12(2.2x2.5) | Ext | 2273 | 1.08 | TPS7A52, 2 A |
| C2870107 | TPS7A5401RPSR | VQFN-12(2.2x2.5) | Ext | 1742 | 3.17 | TPS7A54, 4 A |
| C16430 | TPS7A4901DGNR | HVSSOP-8 | Ext | 11186 | 1.48 | TPS7A49, 36 V in, 150 mA |
| C33835 | TPS7A3001DGNR | HVSSOP-8 | Ext | 4590 | 1.79 | TPS7A30, negative, 200 mA |
| C2862740 | TPS7A2033PDBVR | SOT-23-5 | Ext | 100637 | 0.20 | TPS7A20 3.3 V, 300 mA; cheap |
| C524780 | LP5912-3.3DRVR | WSON-6-EP(2x2) | Ext | 19536 | 0.72 | LP5912 3.3 V, 500 mA |
| C133572 | LP5907SNX-3.3/NOPB | XDFN-4-EP(1x1) | Ext | 29552 | 0.13 | LP5907 3.3 V, 250 mA |
| C194022 | ADP7118AUJZ-3.3-R7 | TSOT-5 | Ext | 4545 | 1.49 | ADP7118 3.3 V, 20 V in |
| C514356 | ADP7142AUJZ-R7 | TSOT-5 | Ext | 4310 | 3.14 | ADP7142 adjustable, 40 V in |
| C107813 | LT3070EUFD#PBF | QFN-28-EP(4x5) | Ext | 0 **(0)** | 9.85 | LT3070 |


## 12. Buck converters (5 to 26 V in, 3.6 to 5 V at 1 to 2 A)

**Recommendation.** **TPS62933FDRLR** (C5219272, 2687, $0.92): 3.8 to 30 V in (covers 6S at 25.2 V), 3 A, SOT-583,
2.2 MHz. In TI's naming, F means forced PWM. Verify that and the spread-spectrum option in the datasheet.
**LT8609AEMSE** (C673982, 2095, $4.30): 42 V Silent Switcher with spread spectrum.
**LMR33630ADDAR** (C841384, 24520, $0.52; 36 V, 400 kHz) or the 2.1 MHz C variant (C2071783, 1896).
For the 12 V-only case, **TPS62913RPUR** (C5189914, 14774, $3.32) is a low-noise buck, but its 17 V maximum input
rules out 6S. TPS62130 and TPS82130 are also 17 V maximum.
LMZM23601 (1 A, 36 V module) has 132 in stock at $23.81.
TPS62A02 has a 5.5 V maximum input and is not usable on the battery.

| LCSC | MPN | Package | Lib | Stock | $ @10 | Notes |
|---|---|---|---|---:|---:|---|
| C5219272 | TPS62933FDRLR | SOT-583 | Ext | 2687 | 0.92 | **pick**: forced PWM, 30 V, 3 A |
| C3200405 | TPS62933DRLR | SOT-583 | Ext | 11582 | 0.36 | TPS62933 (PFM) |
| C6290372 | TPS62933ODRLR | SOT-583 | Ext | 2777 | 1.14 | TPS62933O |
| C3032935 | TPS62932DRLR | SOT-5x3-8 | Ext | 11005 | 0.61 | TPS62932, 2 A |
| C673982 | LT8609AEMSE#TRPBF | MSOP-10-EP | Ext | 2095 | 4.30 | LT8609A, 42 V, 3 A, spread spectrum |
| C462620 | LT8608EMSE#TRPBF | MSOP-10-EP | Ext | 2580 | 5.63 | LT8608, 42 V, 1.5 A |
| C841384 | LMR33630ADDAR | ESOP-8 | Ext | 24520 | 0.52 | LMR33630A, 36 V, 400 kHz |
| C2071783 | LMR33630CRNXR | VQFN-12-HR(2x3) | Ext | 1896 | 2.00 | LMR33630C, 2.1 MHz |
| C2867810 | LMR36015FBRNXT | VQFN-12(2x3) | Ext | 786 | 3.12 | LMR36015FB, 60 V, 1.5 A |
| C5185863 | LMR51430XDDCR | SOT-23-6 | Ext | 14756 | 0.66 | LMR51430, 36 V, 3 A, SOT-23-6 |
| C191884 | TPS54202DDCR | SOT-23-6 | Ext | 210256 | 0.17 | TPS54202, 28 V, 2 A; cheap |
| C97054 | SY8303AIC | TSOT-23-8 | Ext | 102973 | 0.52 | SY8303, 40 V, 3 A; cheap |
| C600929 | MPQ4420AGJ-AEC1-Z | TSOT-23-8 | Ext | 67 | 3.32 | MPQ4420, 36 V, 2 A |
| C5189914 | TPS62913RPUR | VQFN-10-HR(2x2) | Ext | 14774 | 3.32 | TPS62913 low-noise, 17 V max |
| C3198056 | TPS62912RPUR | VQFN-10-HR(2x2) | Ext | 1409 | 1.69 | TPS62912, 2 A, 17 V max |
| C43590 | TPS62130RGTR | QFN-16-EP(3x3) | Ext | 22717 | 0.92 | TPS62130, 17 V max |
| C324077 | TPS62160DSGR | WSON-8-EP(2x2) | Ext | 12427 | 0.73 | TPS62160, 17 V, 1 A |
| C473914 | TPS82130SILR | USIP-8 | Ext | 27828 | 2.45 | TPS82130 module, 17 V |
| C2868357 | LMZM23601V5SILR | SMD-10P,3.8x3mm | Ext | 132 | 23.81 | LMZM23601 5 V module, 36 V |
| C20346006 | TPSM365R3FRDNR | QFN-11(3.5x4.5) | Ext | 10285 | 4.54 | TPSM365R3 module, 65 V, 300 mA |
| C5350187 | TPS62A02DRLR | SOT-563 | Ext | 14337 | 0.11 | TPS62A02, 5.5 V max |


## 13. Temperature sensors, NTCs, heater resistors and MOSFETs

**Recommendation.** **TMP117AIDRVR** (C699536, 6594, $1.34; ±0.1 °C, I2C, WSON-6) for the oven/plate sensor.
TMP119 (DSBGA, 4280) and STS40 (10185, $0.44) are alternates.
**NTC:** Murata **NCP18XH103F03RB** (C13564, 0603, 10k ±1%, B = 3380 K, 241k in stock, $0.04) or NCP15XH103F03RC
(C77131, 0402, 307k). Both are Extended.
**Heater:** UNI-ROYAL 2512 1 W ±1% thick film, for example 20 ohm C41950 (97k), 15 ohm C20087, 100 ohm C35218,
or FOJAN FRC2512J (5%). There are no Basic 2512/2010 resistors. For 2 W, spread the heat over two or more 1 W parts.
**MOSFET:** **AO3400A C20917 (Basic, 1.5M)**. 2N7002 C8545 is Basic too, but for low current only.

| LCSC | MPN | Package | Lib | Stock | $ @10 | Notes |
|---|---|---|---|---:|---:|---|
| C699536 | TMP117AIDRVR | WDFN-6-EP(2x2) | Ext | 6594 | 1.34 | **pick**: ±0.1 °C |
| C2803242 | TMP117MAIDRVR | WSON-6-EP(2x2) | Ext | 1097 | 1.81 | TMP117M |
| C22428347 | TMP119AIYBGR | DSBGA-6 | Ext | 4280 | 3.21 | TMP119, DSBGA |
| C2691433 | TMP116AIDRVR | WSON-6-EP(2x2) | Ext | 1256 | 3.02 | TMP116 |
| C182074 | TMP116NAIDRVR | WSON-6-EP(2x2) | Ext | 986 | 1.45 | TMP116N |
| C89843 | ADT7420UCPZ-RL7 | LFCSP-16(4x4) | Ext | 170 | 8.99 | ADT7420, ±0.2 °C |
| C3663715 | STS40-AD1B-R3 | DFN-4(1.5x1.5) | Ext | 10185 | 0.44 | STS40, ±0.2 °C |
| C2909890 | SHT40-AD1B-R2 | DFN-4-EP(1.5x1.5) | Ext | 12780 | 1.10 | SHT40 (also RH) |
| C129490 | MCP9808T-E/MS | MSOP-8 | Ext | 436 | 1.96 | MCP9808, ±0.5 °C |
| C99269 | TMP102AIDRLR | SOT-563 | Ext | 30518 | 0.49 | TMP102, ±0.5 °C |
| C3663150 | AS6221-AWLT-S | WLCSP-6(1x1.5) | Ext | 658 | 1.10 | AS6221, ±0.09 °C typ |
| C13564 | NCP18XH103F03RB | 0603 | Ext | 241413 | 0.04 | NTC 0603 10k 1%, B 3380 |
| C77131 | NCP15XH103F03RC | 0402 | Ext | 307694 | 0.02 | NTC 0402 10k 1%, B 3380 |
| C406719 | NTCG163JF103FT1S | 0603 | Ext | 47815 | 0.23 | TDK NTC 0603 10k 1% |
| C51597 | CMFB103F3950FANT | 0805 | Ext | 20280 | 0.07 | NTC 0805 10k 1%, B 3950 |
| C41950 | 25121WF200JT4E | 2512 | Ext | 97397 | 0.04 | 2512 1 W 20 ohm 1% heater |
| C20087 | 25121WF150JT4E | 2512 | Ext | 74935 | 0.04 | 2512 1 W 15 ohm 1% |
| C35218 | 25121WF1000T4E | 2512 | Ext | 37251 | 0.04 | 2512 1 W 100 ohm 1% |
| C3000662 | FRC2512J200TS | 2512 | Ext | 174906 | 0.02 | 2512 1 W 20 ohm 5% |
| C3000661 | FRC2512J470TS | 2512 | Ext | 80260 | 0.03 | 2512 1 W 47 ohm 5% |
| C3000647 | FRC2010J220TS | 2010 | Ext | 118299 | 0.02 | 2010 0.75 W 22 ohm 5% |
| C2930454 | FRC2010J510TS | 2010 | Ext | 72843 | 0.02 | 2010 0.75 W 51 ohm 5% |
| C20917 | AO3400A | SOT-23 | Basic | 1516031 | 0.08 | **Basic** N-FET, 30 V, 5.7 A, logic-level |
| C8545 | 2N7002 | SOT-23 | Basic | 6094008 | 0.02 | **Basic** 2N7002, 60 V, 115 mA |
| C347499 | AO3416A | SOT-23 | Ext | 58360 | 0.04 | AO3416A, 20 V, 6.5 A |
| C5296725 | SI2302-2.3A-JSM | SOT-23 | Ext | 1442378 | 0.01 | SI2302 clone |


## 14. Microcontrollers, I2C-SPI bridge, EEPROM

**Recommendation.** **STM32G031G8U6** (C432211, 9999, $0.90; UFQFPN-28, 64 KB, 12-bit ADC, I2C, SPI, timers).
STM32G030F6P6 (TSSOP-20, 10873) if you prefer TSSOP.
STM32C031G6U6 (3301, $0.96) and STM32G071CBU6 (1686, 48-pin) are alternates.
ATtiny1616/816 and CH32V003 have only a 10-bit ADC. PY32F002 (145k, $0.17) has a 12-bit ADC but is a less familiar part.
**SC18IS602B and SC18IS606 have 0 in stock**, so let the MCU do I2C-to-SPI.
EEPROM: M24C02-WMN6TP (C7562, **Preferred**, 207k, $0.12). 24AA025E48 (C129895, 1520) if you want an EUI-48 MAC.

| LCSC | MPN | Package | Lib | Stock | $ @10 | Notes |
|---|---|---|---|---:|---:|---|
| C432211 | STM32G031G8U6 | UFQFPN-28(4x4) | Ext | 9999 | 0.90 | **pick**: G031, UFQFPN-28 |
| C529334 | STM32G031F8P6 | TSSOP-20 | Ext | 2337 | 1.29 | G031, TSSOP-20 |
| C529330 | STM32G030F6P6TR | TSSOP-20 | Ext | 10873 | 1.27 | G030, TSSOP-20 |
| C431631 | STM32G030K8T6 | LQFP-32(7x7) | Ext | 4953 | 1.37 | G030, LQFP-32 |
| C529343 | STM32G071CBU6 | UFQFPN-48(7x7) | Ext | 1686 | 1.49 | G071, UFQFPN-48 |
| C707495 | STM32G071G8U6N | UFQFPN-28(4x4) | Ext | 2123 | 4.29 | G071, UFQFPN-28 |
| C7324966 | STM32C031G6U6TR | UFQFPN-28(4x4) | Ext | 3301 | 0.96 | C031, UFQFPN-28 |
| C5456198 | STM32C011F6P6 | TSSOP-20 | Ext | 6646 | 1.29 | C011, TSSOP-20 |
| C115208 | STM32L031F6P6 | TSSOP-20 | Ext | 4925 | 1.84 | L031, TSSOP-20 |
| C503083 | STM32L011F4P6TR | TSSOP-20 | Ext | 20190 | 0.86 | L011, TSSOP-20 |
| C529356 | STM32G431CBU6 | UFQFPN-48(7x7) | Ext | 5367 | 4.82 | G431, 170 MHz; overkill |
| C2040 | RP2040 | LQFN-56(7x7) | Ext | 69207 | 1.00 | RP2040; needs external QSPI flash |
| C507118 | ATTINY1616-MNR | QFN-20-EP(3x3) | Ext | 6338 | 1.03 | ATtiny1616, 10-bit ADC |
| C2052778 | ATTINY816-MNR | VQFN-20-EP(3x3) | Ext | 11991 | 0.71 | ATtiny816, 10-bit ADC |
| C177166 | ATSAMD10D14A-MUT | QFN-24-EP(4x4) | Ext | 215 | 2.77 | SAMD10, 12-bit ADC |
| C624145 | PIC16F18446T-I/GZ | UQFN-20-EP(4x4) | Ext | 3 **(risky)** | 2.75 | PIC16F18446, 12-bit ADC |
| C5187096 | CH32V003F4P6 | TSSOP-20-175mil | Ext | 18670 | 0.30 | CH32V003, 10-bit ADC |
| C7469099 | PY32F002BF15U6TR | QFN-20-EP(3x3) | Ext | 145121 | 0.17 | Puya PY32F002B, 12-bit ADC |
| C19189323 | MSPM0L1306SRGER | VQFN-24(4x4) | Ext | 7742 | 1.09 | TI MSPM0L1306, 12-bit ADC |
| C2678036 | SC18IS602BIPW/S8HP | TSSOP-16 | Ext | 0 **(0)** | 2.54 | SC18IS602B I2C-SPI bridge |
| C5190384 | SC18IS606PWJ | TSSOP-16 | Ext | 0 **(0)** | 5.88 | SC18IS606 |
| C7562 | M24C02-WMN6TP | SOIC-8 | Preferred | 207614 | 0.12 | 2 kbit EEPROM, SOIC-8 |
| C6203 | AT24C02C-SSHM-T | SOIC-8 | Ext | 193732 | 0.19 | AT24C02C |
| C5453 | 24LC02BT-I/SN | SOIC-8 | Ext | 15263 | 0.29 | 24LC02B |
| C129895 | 24AA025E48T-I/OT | SOT-23-6 | Ext | 1520 | 0.44 | 2 kbit + EUI-48, SOT-23-6 |


## 15. Connectors: edge-launch SMA, U.FL, Samtec SYZYGY

**Edge-launch vs. vertical.** LCSC's `Style` attribute is "Offset Pin" on the known end-launch parts
(Cinch 142-0701-801, Amphenol 132255, Molex 73251-2120). "Positive Pin" / "Normal Contact" plus "Plugin" usually
means a vertical through-hole jack, and "Elbow" / "Bent tip" means right-angle.
I treat "Offset Pin" as edge-launch, but **check the drawing for a 1.6 mm board slot.**
**Female (jack) edge-launch:** **Molex 73251-2120** (C19807503, 2082, $3.93; 18 GHz) or **Samtec SMA-J-P-H-ST-EM1**
(C5199907, 1008, $4.63; EM1 = edge mount for .062 in board). LCSC's attribute says "Inner pin" for the Samtec part,
but in Samtec's naming J is the jack, so check the drawing. Amphenol 132255-11 (872) is another option.
Cheap Chinese edge clamp jacks: BWSMA-KE-P001 (84k, $0.32) and XUNPU SMA-KE-347-H13.5-1.6 (624, sized for 1.6 mm,
rated 3 GHz).
**Male (plug) edge-launch:** HJ-SMA362 (C2905338, 3430, $0.92); HenryTech HL-SMA-JEP-1.6-02 (102; sized for 1.6 mm)
and HL-SMA-JHDC (95, 18 GHz); Molex 73251-1350 (C3175073, 1392, $3.05; LCSC attribute says male pin, so verify).
Cinch 142-0701-801 has 1 in stock; 142-0711-821, 142-0761-801, and Linx CONSMA003.062 have 0.
**U.FL:** Hirose U.FL-R-SMT-1(80) (C88374, 268k, $0.11).
**SYZYGY:** none of the requested `-DP-A` 40-pin parts (QTE-020-02/-01-L-D-DP-A, QSE-020-01-L-D-DP-A) are stocked.
The non-DP 40-pin QSE-020-01-L-D-A has 265 and QTE-020-01-L-D-A has 192.
For TXR (28-pin DP): QSE-014-01-L-D-DP-A has 77 (carrier side). On the peripheral side, QTE-014-02-L-D-DP-A has 0,
QTE-014-01-L-D-DP-A has 5, QTE-014-01-F-D-DP-A has 38 (F = flash gold), and QTE-014-05-F-D-DP-A has 20.
Confirm which stack height the SYZYGY TXR spec requires before substituting. Otherwise buy from Samtec directly and
consign the parts.

| LCSC | MPN | Package | Lib | Stock | $ @10 | Notes |
|---|---|---|---|---:|---:|---|
| C19807503 | 732512120 | - | Ext | 2082 | 3.93 | **pick** female edge-launch, 18 GHz |
| C5199907 | SMA-J-P-H-ST-EM1 | SMD | Ext | 1008 | 4.63 | Samtec edge mount (EM1), 20 GHz |
| C3173700 | 132255-11 | - | Ext | 872 | 6.33 | Amphenol end-launch jack, 18 GHz |
| C3173345 | 142-0701-801 | SMD | Ext | 1 **(risky)** | 8.93 | Cinch end-launch, .062 in |
| C3174138 | 142-0711-821 | - | Ext | 0 **(0)** | 8.03 | Cinch 142-0711-821 |
| C3173312 | CONSMA003.062 | - | Ext | 0 **(0)** | 9.82 | Linx CONSMA003.062 |
| C496550 | BWSMA-KE-P001 | SMD | Ext | 84002 | 0.32 | Chinese edge clamp jack, SMD; cheap |
| C22467617 | A-SMA-KE-16.5A | SMD | Ext | 3531 | 0.72 | Chinese edge jack, SMD |
| C5723200 | SMA-KE-347-H13.5-1.6 | SMD | Ext | 624 | 0.41 | XUNPU edge jack for 1.6 mm; 3 GHz rated |
| C2905338 | HJ-SMA362 | Plugin | Ext | 3430 | 0.92 | **pick** male edge plug, 6 GHz |
| C53278680 | HL-SMA-JEP-1.6-02 | - | Ext | 102 | 0.84 | male edge plug for 1.6 mm |
| C55232068 | HL-SMA-JHDC | Plugin | Ext | 95 | 2.40 | male edge plug, 18 GHz |
| C3175073 | 73251-1350 | - | Ext | 1392 | 3.05 | Molex 73251-1350 (male per LCSC) |
| C3172997 | 132365-10 | - | Ext | 3 **(risky)** | 15.46 | Amphenol male end-launch |
| C496549 | BWSMA-KE-Z001 | Plugin | Ext | 137191 | 0.31 | vertical TH jack (contrast) |
| C496551 | BWSMA-KWE-Z001 | Plugin | Ext | 127722 | 0.41 | right-angle TH jack (contrast) |
| C88374 | U.FL-R-SMT-1(80) | SMD | Ext | 268733 | 0.11 | Hirose U.FL |
| C88373 | U.FL-R-SMT-1(10) | SMD | Ext | 36704 | 0.23 | Hirose U.FL, 10k reel |
| C5137195 | BWU.FL-IPEX1 | SMD | Ext | 650717 | 0.04 | U.FL clone |
| C18221168 | CONMHF4-SMD-G-T | SMD | Ext | 6251 | 0.55 | MHF4 |
| C7329986 | QSE-014-01-L-D-DP-A | SMD,P=0.8mm | Ext | 77 | 6.51 | SYZYGY TXR carrier side (28-pin DP) |
| C6958723 | QTE-014-02-L-D-DP-A | SMD,P=0.8mm | Ext | 0 **(0)** | 9.40 | exact requested peripheral part |
| C7033841 | QTE-014-01-L-D-DP-A | SMD,P=0.8mm | Ext | 5 **(risky)** | 6.80 | peripheral, 5 mm stack |
| C5836088 | QTE-014-01-F-D-DP-A | SMD,P=0.8mm | Ext | 38 (thin) | 6.07 | peripheral, flash gold |
| C5715238 | QTE-014-05-F-D-DP-A | SMD,P=0.8mm | Ext | 20 (thin) | 10.76 | peripheral, -05 height |
| C3650037 | QSE-020-01-L-D-A | SMD,P=0.8mm | Ext | 265 | 5.88 | 40-pin non-DP (SYZYGY Std carrier) |
| C5340031 | QTE-020-01-L-D-A | SMD,P=0.8mm | Ext | 192 | 7.36 | 40-pin non-DP peripheral |
| C3647938 | QTE-020-01-F-D-A | SMD,P=0.8mm | Ext | 183 | 5.37 | 40-pin non-DP peripheral, flash gold |


## 16. Backup oscillators (125 / 156.25 MHz LVDS XO, 10 MHz TCXO)

**Recommendation.** 156.25 MHz LVDS: **YXC OB2EL89CLIB112YLC-156.25M** (C7425469, 4799, $2.27, 3225).
SiTime SiT9121AI-2B1-33E156.25 (C832635, 477, $4.33) is a better-documented alternative.
125 MHz LVDS: **HCI CO53D6-125.000-33KDTSN** (C2925607, 2477, $2.53, 5032) or SiT9121AC-2B2-33E125 (C836758, 493).
LMK61E2 and LMK61A2 (the TI low-jitter XOs) have only 4 to 32 each.
10 MHz TCXO: **YXC OW2EL89CEIUXK7YLC-10M** (C55266004, 2929, $1.24; ±0.5 ppm, clipped sine) or HCI 8122H CMOS (2591, ±2.5 ppm).
For sub-0.3 ppm parts (XTALTQ NT0503, YXC O31) stock is 20 or fewer. A 10 MHz OCXO NO0914AS3C508GN10 has 12 at $72.
I did not check phase-jitter specs: LCSC leaves jitter blank for most of these.

| LCSC | MPN | Package | Lib | Stock | $ @10 | Notes |
|---|---|---|---|---:|---:|---|
| C7425469 | OB2EL89CLIB112YLC-156.25M | SMD3225-6P | Ext | 4799 | 2.27 | **pick** 156.25 MHz LVDS, 3.3/2.5 V |
| C5444541 | OB8EL4C4LIB112YLC-156.25M | SMD7050-6P | Ext | 1007 | 2.59 | 156.25 MHz LVDS, 7050 |
| C51822825 | 1575D-156.250KWVDT | SMD7050-6P | Ext | 661 | 2.95 | 156.25 MHz LVDS ±15 ppm |
| C832635 | SiT9121AI-2B1-33E156.250000 | SMD3225-6P | Ext | 477 | 4.33 | SiTime 156.25 MHz LVDS 3.3 V |
| C835588 | SiT9121AC-2C1-33E156.250000 | SMD5032-6P | Ext | 496 | 4.28 | SiTime 156.25 MHz LVDS |
| C2666995 | LMK61E2-156M25SIAR | QFM-6(5x7) | Ext | 28 (thin) | 15.27 | TI 156.25 MHz LVPECL, low jitter |
| C2651361 | LMK61A2-156M25SIAT | QFM-6(5x7) | Ext | 32 (thin) | 20.07 | TI LMK61A2 156.25 MHz |
| C2925607 | CO53D6-125.000-33KDTSN | SMD5032-6P | Ext | 2477 | 2.53 | **pick** 125 MHz LVDS ±15 ppm |
| C7425465 | OB2EL89CLIB112YLC-125M | SMD3225-6P | Ext | 1140 | 1.88 | 125 MHz LVDS, 3225 |
| C836758 | SiT9121AC-2B2-33E125.000000 | SMD3225-6P | Ext | 493 | 4.28 | SiTime 125 MHz LVDS 3.3 V |
| C831155 | SiT9121AI-2C2-25E125.000000 | SMD5032-6P | Ext | 500 | 4.28 | SiTime 125 MHz LVDS 2.5 V |
| C2868844 | LMK61A2-125M00SIAT | SMD7050-6P | Ext | 4 **(risky)** | 12.80 | TI LMK61A2 125 MHz LVDS |
| C2873405 | LMK61E2-125M00SIAR | SMD7050-6P | Ext | 8 **(risky)** | 13.33 | TI LMK61E2 125 MHz LVPECL |
| C55266004 | OW2EL89CEIUXK7YLC-10M | SMD3225-4P | Ext | 2929 | 1.24 | **pick** 10 MHz TCXO ±0.5 ppm, clipped sine |
| C54561384 | TC20F010000GECN001 | SMD2016-4P | Ext | 2986 | 0.31 | 10 MHz TCXO ±1.5 ppm, 2016 |
| C51822847 | 8122H-Y10.000NK33DT | SMD2520-4P | Ext | 2591 | 1.45 | 10 MHz TCXO CMOS ±2.5 ppm |
| C19674256 | 8132S-10.000NQ33DTL | SMD3225-4P | Ext | 270 | 1.55 | 10 MHz TCXO ±0.5 ppm clipped sine |
| C3002508 | NT0503CC3I287EN10 | SMD5234-4P | Ext | 23 (thin) | 20.39 | 10 MHz ±0.28 ppm |
| C5236676 | NT0507BH3I107EN10 | SMD7050-10P | Ext | 22 (thin) | 37.07 | 10 MHz ±0.1 ppm |
| C37328929 | NO0914AS3C508GN10 | SMD,14.7x9.4mm | Ext | 12 **(risky)** | 72.21 | 10 MHz OCXO ±50 ppb |


---
Generated from query results in the session scratchpad; regenerate by re-running the queries with `tools/jlc_api.py`.
