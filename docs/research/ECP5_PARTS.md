# DroneChirp-ECP5: every part the board adds to the pod's

The pod's parts (DroneChirp-TXR rev B: docs/research/REVB_PARTS.md, gen/parts.py) carry over unchanged, with the
stub section's five inductors replaced by the 5 Gb/s retune's (below). This file is the board's own parts: each with
its JLCPCB code, stock and price at the time it was read, and why it is that part. `gen/parts_board.py` is the table
the schematic and BOM read; this is its readable form.

Stock and prices: JLCPCB's parts API through `tools/jlc_api.py` (cached in tools/jlc_cache.json with the time of each
answer), read 2026-11-25 11:24-12:06 PST. "Ext." is an Extended part (about $3 a line at JLCPCB), "Basic" none.
Re-read on the day of the order (`build_release.py --refresh`).

## 1. The FPGA and its neighbours

| Part | Code | Stock | $ at 10 | Lib | Why |
|---|---|---|---|---|---|
| **LFE5UM5G-45F-8BG381C** (U1001) | none: **consigned** | Mouser 135 (2026-11-25, Jason's browser) | $92.50 (1), $82.28 (25) | - | PLAN.md 1: the ECP5-5G for 5 Gb/s, four SerDes channels, 1.9 Mbit of EBR for long patterns. JLCPCB has no LFE5UM5G of any kind. The footprint takes the LFE5UM5G-25F-8BG381C too (Digi-Key 90, $46): DCU0 only |
| W9825G6KH-6I (U1002) | C97572 | 1,356 | 7.406 | Ext. | 32 MB SDR SDRAM, 16 bits: ECP5-2ADC-2DAC's part (whole array 0 errors at 62.5 MHz), in its industrial grade (-40 to +85 C; the -6 is 0-70 C) for a drone |
| W25Q128JVSIQ (U1003) | C97521 | 78,380 | 1.868 | Basic | 16 MB quad SPI flash: ECP5-2ADC-2DAC's (it boots from it) |
| MC100EP196BMNG (U105) | C897392 | **29** | 14.021 | Ext. | the coordinator's delay chip (PLAN.md 3.1): 10 ps steps, 2.2-12.4 ns. **Thin stock**: 29 covers 2-5 boards; Digi-Key and Mouser stock it as the fallback (consign) |
| CO32H4-25.000-33JDTSN 25 MHz oscillator (X1001) | C2925590 | 38,428 | 0.424 | Ext. | LiteX's system clock; HCI 3225, +-10 ppm, the 3.3 V version (the coordinator's choice, 2026-11-25, over the YXC OT322525MJBA4SL whose data sheet gave no 3.3 V tolerance) |

## 2. Ethernet

| Part | Code | Stock | $ at 10 | Lib | Why |
|---|---|---|---|---|---|
| RTL8211FI-CG (U1101) | C717681 | 6,417 | 1.809 | Ext. | ECP5-2ADC-2DAC's PHY (858 Mbit/s on its rev A) in its industrial grade (the -CG is 0-70 C) |
| HR911130A (J1101) | C54408 | 28,771 | 2.118 | Ext. | RJ45 with 1000BASE-T magnetics, Bob Smith termination and two LEDs: one part where ECP5-2ADC-2DAC had a G2406S module and a plain jack (PLAN.md 3.2). Its data sheet is a drawing: the footprint (gen/footprints_board.py) must be checked against JLCPCB's land in phase 2 |
| 25 MHz crystal X322525MOB4SI (Y1101) | C9006 | 463,095 | 0.090 | Basic | the PHY's, ECP5-2ADC-2DAC's |
| SWPA4030S2R2NT 2.2 uH (L1101) | C279948 | 6,816 | 0.059 | Ext. | the PHY's 1.0 V switcher inductor (2.95 A, 30 mohm), ECP5-2ADC-2DAC's.  KiCad has no SWPA4030 land: SWPA4018S's stands in until phase 2's footprint check |
| 2.49 k 1 % (RSET) | C25884 | 826,759 | 0.001 | Ext. | the PHY's reference resistor |

## 3. USB

| Part | Code | Stock | $ at 10 | Lib | Why |
|---|---|---|---|---|---|
| FT2232HL (U1202) | C27882 | 5,086 | 9.131 | Ext. | JTAG (channel A) and serial (channel B) at once, ECP5-2ADC-2DAC's, with REVB 12 (VPHY/VPLL on +3V3) and 13 (D+/D- by pin name) fixed |
| 93LC56BT-I/OT (U1203) | C190271 | 1,142 | 0.331 | Ext. | its EEPROM (optional) |
| 12 MHz crystal X322512MSB4SI (Y1201) | C9002 | 521,744 | 0.090 | Basic | its crystal |
| USB4105-GF-A-120 (J1201) | C5184243 | 1,356 | 0.719 | Ext. | the USB-C (programming, serial, bench power), 5 A contacts |
| USBLC6-2SC6 (U1201) | **C7519** (ST) | 38,493 | 0.153 | Ext. | ESD on D+/D-.  ECP5-2ADC-2DAC's C2827654 is a TECH PUBLIC copy (the survey) |
| 5.1 k (CC Rd), 12 k (REF), 33 ohm, 27 pF | C25905, C25752, C25105, C1557 | > 400,000 | 0.001-0.002 | Basic | |

## 4. Monitors, logic, odds

| Part | Code | Stock | $ at 10 | Lib | Why |
|---|---|---|---|---|---|
| INA226AIDGSR | C49851 | 39,536 | 0.557 | Ext. | the drone input's voltage and current: 0-36 V (the pod's INA3221 stops at 26 V; a 6S pack is 25.2 V full) |
| INA3221AIRGVR (x2 more) | C181255 | 5,101 | 1.812 | Ext. | the pod's monitor, for the board's new rails (docs/INTERFACES.md 4) |
| TPS7A9401DSCR (x2 more) | C5220127 | 9,468 | 2.023 | Ext. | the pod's LDO: VCCA (1.2 V +-3 %, quiet) and the delay chip's +3V3_DLY; one BOM line with the pod's three |
| 2N7002 | C8545 | 5,996,483 | 0.015 | Basic | the DONE LED's switch |
| TS-1187A-B-A-B | C318884 | 659,229 | 0.020 | Basic | the PROG button |
| U.FL-R-SMT-1(80) (x5) | C88374 | 246,819 | 0.103 | Ext. | the pod's: DCU1's four, the LMK1D1204 OUT2 test point |
| LQW15AN2N4B80D / 3N3B80D / 3N0B80D | C3221977, C341785, C2041661 | 1,417 / 16,950 / 9,291 | | Ext. | the 5 Gb/s stub section's LS1-LS5 (coordinator, build/stubs_5g.json) |

## 5. Power (sch_power.py; docs/POWER_BUDGET.md is what each must carry)

| Part | Code | Stock | $ at 10 | Lib | Why |
|---|---|---|---|---|---|
| **Amass XT30PW-M30.G.Y** (J1301) | C431092 | 89,829 | 0.385 | Ext. | the drone's power in (Jason, 2026-11-25): right-angle PCB male, 15 A, 1.2 mohm, through-hole (JLCPCB's THT assembly); pad 2 + (KiCad's AMASS footprint), silkscreened |
| Littelfuse 0437008.WR 8 A (F1301; was 0466005.NRHF 5 A, C57525) | C206954 | 3,110 (2026-11-26) | | Ext. | the input's last-resort fuse, 32 V AC / 35 V DC, 50 A interrupting, 1206 |
| SMBJ28CA (D1301) | C115825 | 39,943 | 0.055 | Ext. | input TVS, **bidirectional**: the LM7480 data sheet asks for one (or two back to back) at a reverse-protected input; a unidirectional one would carry a reversed battery |
| LM74800MDRRR (U1301) | C7216630 | 4,626 | 3.512 | Ext. | ideal diode (reverse polarity to -65 V, reverse current blocked) and load switch (inrush by HGATE's dV/dt, overvoltage cut at 28.3 V, UVLO 6.0 V) for two N-FETs. The survey's cheaper alternative is LM74502DDFR (C3236215, 12,014, $0.91: no reverse-current blocking) |
| AO4262E x2 (Q1301, Q1302) | C431178 | 19,029 | 0.334 | Ext. | 60 V, 6.5 mohm, 16.5 A, +-20 V VGS, SO-8 (a land KiCad draws exactly) |
| **LM76005RNPR** x2 (U1303, U1313) | C2866241 | 4,819 | 3.648 | Ext. | the 5 V buck from the drone, and the heaters' own (U1313, the coordinator's, 2026-11-25: 1.6 A of 5 A; the main one 2.55 A) (the coordinator's decision, 2026-11-25): 60 V operating, 65 V absolute, 5 A, internally compensated; 398 kHz, forced PWM, 11 ms soft start, PGOOD to the FPGA. KiCad draws its RNP0030B land |
| LM61460AANRJRR (U1305) | C2864505 | 2,914 | 1.700 | Ext. | the 3.3 V buck from +5V (1 MHz), 6 A, internally compensated. Its VQFN-HR-14 land is drawn from TI's (gen/footprints_board.py): check against JLCPCB's in phase 2 |
| TPS2121RUXR x2 (U1304, U1311) | C485916 | 27,272 | 0.762 | Ext. | priority muxes: the drone first, USB-C otherwise; 4.5 A, 56 mohm. U1304 the board's +5V (its ST to an FPGA ball), U1311 the heaters' +5V_HEAT |
| TLV62569DBVR (U1306) | C141836 | 486,196 | 0.066 | Ext. | the core's 1.2 V, 2 A (ECP5-2ADC-2DAC's) |
| TPS7A9401DSCR x2 (U1307, U1308) | C5220127 | 9,468 | 2.023 | Ext. | VCCA (1.2 V +-3 %) and +2V5 (VCCAUX, VCCAUXA, enabled by VCCA's power good): the pod's LDO, one line for six |
| INA226AIDGSR (U1302) | C49851 | 39,536 | 0.557 | Ext. | the drone's voltage and current, 0-36 V |
| **IHLP4040DZER6R8M01** 6.8 uH x2 (L1301, L1304) | C845080 | 2,063 | 1.163 | Ext. | the LM76005's inductor (its Table 8-1: 6.8 uH at 5 V, 400 kHz): 13.5 A saturation, 2.9 x the 4.7 A peak and above the LM76005's 7.8 A high-side limit; 8 A rms, 23 mohm; soft saturation (powdered iron); KiCad's IHLP-4040 land |
| **MA16V220M6X8** 220 uF 16 V polymer x2 (C1318, C1360) | C46550461 | 35,158 | 0.190 | Ext. | the 5 V buck's bulk output: 21 mohm, 2.9 A ripple; with 2 x 47 uF X7R (CS3225X7R476K160NRL, C5440143, 158,112) about 280 uF in use against the data sheet's 180 uF |
| SWPA4030S2R2NT 2.2 uH (L1302, L1303) | C279948 | 6,816 | 0.059 | Ext. | the 3.3 V and 1.2 V bucks' (and the PHY's) inductor: one line for three |
| RVT1H470M0607 47 uF 50 V | C72523 | 303,640 | 0.034 | Ext. | the drone input's bulk, after the reverse-polarity FET |
| BLM18PG121SN1D | C14709 | 2,283,423 | 0.015 | **Basic** | 120 ohm beads for VCCHTX, VCCHRX, VCCAUX, VCCAUXA (TN-02038 Table 3.1) |
| FRM121WFR010TM 10 mohm 1 W 1206 | C7467248 | 445,844 | 0.030 | Ext. | shunts: VIN, +3V3, +1V2 |
| 1206B475K500NT 4.7 uF 50 V | C29823 | 872,152 | 0.080 | **Basic** | the 26 V side's ceramics |
| CL05B104KB54PNC 100 nF 50 V | C307331 | 19,402,485 | 0.008 | **Basic** | the 26 V side's HF bypass |
| 18.7 k, 24.9 k, 43.2 k, 13 k, 33.2 k, 8.06 k, 220 k, 39 k, 33 k, 47 k | C11476, C25874, C2906870, C2909319, C122548, C276278, C25767, C25783, C25779, C25792 | > 27,000 each | 0.001-0.003 | Ext./Basic | the regulators' set resistors (each in the sheet's notes and the comments of gen/sch_power.py) |

## 6. Telemetry (docs/TELEMETRY.md, Prompt 40; gen/sch_telem.py)

| Part | Code | Stock | $ at 10 | Lib | Why |
|---|---|---|---|---|---|
| ADS7128IRTER (U1407) | C2867992 | 714 | 3.329 | Ext. | the slow ADC (item 3): 8 x 12 bits, I2C 0x17, AVDD reference, averaging. The suggested TLA2528 had 28 (C2866175; pin-compatible) and the ADS7828 none |
| TLV9001IDBVR (U1406) | C398363 | 8,164 | 0.080 | Ext. | Vtune's follower (item 2): CMOS, 5 pA bias, rail to rail |
| ADL5904 x2 more (U1404, U1405) | consigned (C206813: 2) | Digi-Key | 6.58 | - | the reference's and the 5 GHz clock's levels (item 4), as the pod's output detectors |
| ADCLK944 (U1401) | C514318 | 165 | 12.016 | Ext. | the second fan-out stage (item 10): the three samplers on one stage. Cheaper than any stocked 1:6-1:8 part to 5.5 GHz (none found) and the pod's line |
| NB7V52M (U1403) | consigned | Digi-Key 983 | 16.84 | - | the fifth sampler (item 10) |
| PE4259-63 (U1402) | C470892 | 12,104 | 1.188 | Ext. | the monitor's SPDT (10 MHz-3 GHz), on +2V5_SMP (its VDD maximum is 3.3 V) |
| SN74LVC1G17DCKR (U1418) | C19829631 | 18,197 | 0.038 | Ext. | MON_SEL's level shifter onto +2V5_SMP (the PE4259's CTRL may not exceed VDD + 0.3 V) |
| TPS7A9401DSCR (U1419) | C5220127 | 9,468 | 2.023 | Ext. | +2V5_SMP, the samplers' rail: +2V5_CML would have carried 0.97 A of its 1 A |
| INA226AIDGSR (U1420) | C49851 | 39,536 | 0.557 | Ext. | +2V5_SMP's monitor, 0x45 |
| TMP1075DGKR x7 (U1408-U1414) | C2864807 | 20,824 | 0.397 | Ext. | item 5: the FPGA, the PHY, the three bucks, the 5 V entry, the clock section, 0x58-0x5E |
| BME688 (U1415) | C3664478 | 3,929 | 11.513 | Ext. | item 6: pressure, humidity, temperature, 0x76. The BME280 had 3 in stock; the BME680 1,370 |
| LSM6DSOTR (U1416) | C2655100 | 23,326 | 3.994 | Ext. | item 7: 6-axis IMU, 0x6A, both interrupts to the FPGA |
| SN74LVC2G17DCKR (U1417) | C50714 | 37,607 | 0.177 | Ext. | TRIG OUT (item 8): both halves through 68 ohm each, 34 ohm out, 20 mA a gate into 50 ohm |
| BWMMCX-KE x10 | C5137198 | 8,208 | 0.421 | Ext. | the MMCX test points (item 9), the pod's part and land: vertical, through-hole posts (JLCPCB's THT assembly). The Molex 73415-1471 (C588477, 3,691) costs $2.12 |
| U.FL-R-SMT-1 x2 more | C88374 | 246,819 | 0.103 | Ext. | the GNSS samplers' input test points (item 9: no room for an MMCX in the shield can's neighbourhood) |

## 7. Storage and links (docs/TELEMETRY.md items 11-13; gen/sch_io.py)

| Part | Code | Stock | $ at 10 | Lib | Why |
|---|---|---|---|---|---|
| **Hirose DM3CS-SF** microSD (J1501) | C202111 | 6,692 | 1.14 | Ext. | hinged metal lid that slides to LOCK over the card (vibration), push-pull, card-detect switch to the shell's ground (datasheets/DM3CS-SF_C202111.pdf p. 7); KiCad has no land: gen/footprints_board.dm3cs from JLCPCB's land, checked against Hirose's drawing (the coordinator's choice; the Molex 104031-0811 push-pull it replaced had no lid) |
| **Kingston EMMC128-IY29-5B111** (U1505) | C17534992 | 0: **consigned** | 88.13 | - | 128 GB industrial eMMC 5.1, -40 to 85 C, JEDEC FBGA-153 at 0.5 mm: the second recording target. Stocked alternatives: Samsung KLMDG4UCTB-B041 (C2920532, 9, $100.71, -25 C), Foresee FEMDRW128G-88A19 (C719928, 125, $118.46, -40 C). **Its balls need via-in-pad, filled and capped** (order notes, cost) |
| TCA4307DGKR x2 (U1506, U1507) | C880333 | 7,392 | 3.09 | Ext. | the F9Ps' I2C hot-swap buffers with stuck-bus recovery |
| SM06B-GHS-TB x3 (J901, J902, J1502) | C133065 | 34,947 | 0.283 | Ext. | the two F9Ps (Qwiic I2C + TIMEPULSE) and the Cube's TELEM |
| TPS22918DBVR (U1501) | C131941 | 49,559 | 0.342 | Ext. | the card's power switch: a hung card can be power-cycled |
| SN74LVC2G17DCKR x2 (U1503, U1504) | C50714 | 37,607 | 0.177 | Ext. | the TELEM UART's buffers both ways (Ioff, 5.5 V tolerant) |
| SN74LVC1G17DCKR (U1508) | C19829631 | 18,197 | 0.038 | Ext. | F9P B's TIMEPULSE buffer, as F9P A's U902 |

**Not stocked at JLCPCB (consigned):** the LFE5UM5G-45F-8BG381C (Mouser), and the pod's five consigned lines
(PE42540, ADL5904, NB7V52M, B8666, LFCV-1450+). **Thinly stocked:** MC100EP196BMNG (29), ADCLK944 (165, two a board), ADS7128 (714),
93LC56BT-I/OT (1,142), W9825G6KH-6I (1,356), USB4105-GF-A-120 (1,356), IHLP4040DZER6R8M01 (2,063); each covers a 2-5
board order today.
