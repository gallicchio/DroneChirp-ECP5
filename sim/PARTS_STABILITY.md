# Parts stability: tolerances, temperature coefficients and the board

Jason (2026-11-22): "trying to find parts with reasonably tight tolerances and tight (or at least known) temperature
coefficients", and "be sure to include variation in the PCB materials and fabrication process as well as
components".

This document covers every part from the flip-flop's output to the jack, in all four bands. For each part it gives:
- its value, tolerance and temperature coefficient, with the coefficient's source, part number, LCSC code and stock;
- what its tolerance and its coefficient cost each band's magnitude and phase.

It also gives the board's own variation, the Monte Carlo spread of each band by source, and the zone's drift.

The numbers come from [`parts_stability.py`](parts_stability.py), which writes `build/part_tempco.json` (read by the
full-path Monte Carlo) and prints the tables below. The bank's model is [`filters_bank.py`](filters_bank.py), whose
Monte Carlo now varies the board too (FILTER_BANK.md).

## Summary

- **Zone drift (per °C of the whole zone).**
  - **Magnitude:** -0.0055 to -0.011 dB/°C in every band (best estimate). The worst case, with every coefficient
    at the bad end of its range, is 0.017 dB/°C.
  - **What drives it:** the two ADRF5040s (about -0.005 dB/°C together, from their data-sheet curves) and the
    PE43711 (-0.003 to -0.004 dB/°C at 0 dB, its figure 6). The ladders' C0G and inductors add less than
    0.001 dB/°C in mid-band, and up to 0.004 dB/°C at the band edges.
  - **Phase:** -0.002 to -0.09 °/°C (best estimate); 0.17 °/°C worst case, at the band edges.
- **Flight against lab, with the zone held to ±0.65 °C:**
  - at most ±0.011 dB and ±0.11° (worst case), typically ±0.006 dB and ±0.05°;
  - the SMA, outside the zone, adds 0.001-0.005 °/°C of air: 0.2° at 1.9 GHz over a 40 °C swing.
  - The PE43711 sits after the detector tap, so its drift (about half the total) is not in the detector's reading.
- **Tolerances (board to board).**
  - The largest single-part effects are inductors at ±2 % (the tightest LQW15AN/LQW18AN grade stocked) and
    capacitors at ±0.05 pF (the tightest GJM grade). They sit in the GNSS arms and at the band edges, up to 1 dB and
    10° at the skirts.
  - No tighter grade exists at JLCPCB for these, so tightening cannot reach them.
- **Tightened** (section 5). The low band's and the high band's loose capacitors (±5 % and ±0.1 pF) went to ±1 % and
  ±0.05 pF, a discrete refit moving 5 values; the pad and the detector tap went to thin film (±0.1 %, ±25 and
  ±10 ppm/°C).
  - The low band's parts spread fell 0.86 → 0.77 dB, and its pass edge improved -4.1 → -3.9 dB.
  - The high band's spread barely moved (1.11 → 1.07 dB).
  - The L band and broadband keep their values. Tightening them moved more than it bought (the broadband's spread
    rose, the L band's 400-500 MHz lost 0.8 dB), and their few loose parts barely matter.
  - The pad and tap went from ±0.05 to ±0.005 dB per resistor, and the detector's coupling from ±0.17 to ±0.02 dB.
- **The board.**
  - **Magnitude:** in the high band, etch (0.79 dB) and the laminate (0.52 dB) rival all the parts (1.07 dB).
  - **Phase:** the board's terms together match the parts in every band but the low band. In the high band: laminate
    18°, pads 11°, etch 10°, against parts 24°.
  - Board variation does not change which parts are worth tightening. It does say that JLCPCB's impedance control
    (±10 %) would buy the high band more than any part can: etch alone moves the line 44-56 ohm.
- **Masks with the board varied** (FILTER_BANK.md):
  - every ask holds at the worst of 400 boards except the L band's 400-500 MHz (29.3 dB, 30 asked) and the high
    band's L1 and 50-200 MHz (11.3 and 19.0 dB; filters.py's own worst boards were 11.8 and 19.1);
  - the broadband's GNSS is 25.5 dB (25 asked).

## 1. The chain and the zone

```
NB7V52M Q, Q-bar -> feed (100 nH; 330 nH || 680; 10 uH || 680) + loopback tap (20 ohm, 100 nF) + 10 nF C0G block
  -> ETC1-1-13 -> SW1 -> row (ladder, lines) -> SW2 -> stub section (LS1-LS5, four stubs) -> 470 ohm tap (49.9 ohm,
     LTC5582) -> PE43711 -> 10 dB pad -> PESD0402V05 -> SMA
```

- **The zone:** everything up to the ESD diode is in it (PLAN.md section 4); the SMA slot cuts the zone off from the
  jacks (docs/LAYOUT.md).
- **Not simulated:** the flip-flop's own output (VOUTPP, its 45-55 ohm back termination). It has no published
  coefficient, and the lab calibration and the detectors track it.

The chain model (`parts_stability.Chain`) cascades:
- bias_lb.py's node (each feed part, the block and the loopback tap scaled);
- filters_bank.py's path for the band (SW1, row, ladder, SW2, stub section, on the board);
- the tail: the detector tap into 49.9 ohm || 200 ohm (the LTC5582); the PE43711 as a matched 2-port with its
  figure 6 loss; the pad; the ESD diode's 0.05 pF; 10 mm of PTFE coax for the SMA.

## 2. Temperature coefficients and where they come from

| family | coefficient used (range) | source |
|---|---|---|
| C0G capacitors (Murata GJM/GRM) | 0 ±30 ppm/°C | Murata C0G (EIA, code 5C): published |
| X7R 100 nF (loopback) | -800 ppm/°C (-2000 to +500) | EIA X7R ±15 % over -55 to 125 °C; slope near 65 °C assumed |
| LQW15AN, LQW18AN (ceramic core) | +100 ppm/°C (+25 to +125) | **not published by Murata**; Coilcraft's ceramic-core 0402HP TCL, +25 to +125 ppm/°C |
| LQW18CN (ferrite core) | +100 ppm/°C (+25 to +150) | not published; Coilcraft's ferrite-core 0402DF, +25 to +150 |
| LQH2MC 10 uH (ferrite drum) | +300 ppm/°C (-500 to +1000) | not published; a wide guess (it moves the path by under 1e-5 dB/°C anyway) |
| thick film (0402WGF, FRC0402) | ±100 ppm/°C | the makers' data, JLCPCB listing |
| thin film (RT0402, ERA-2AEB, PTFR) | ±25 ppm/°C (PTFR...N9: ±10) | the makers' data, JLCPCB listing |
| ADRF5040 | +0.0017 dB/°C (10 MHz) to +0.0025 dB/°C (2 GHz), each | data sheet Rev. B, figure 12; phase not published |
| PE43711, 0 dB state | +0.0025 dB/°C (DC) to +0.0042 dB/°C (2 GHz) | DOC-84940-8.01 page 12, figure 6; phase not published (±0.005 °/°C per GHz assumed) |
| ETC1-1-13 | ±0.001 dB/°C, ±0.01 °/°C (±0.003 dB/°C below 30 MHz) | **not published** ("full temperature plots available on request"); assumed |
| PESD0402V05 | ±1000 ppm/°C of 0.05 pF | not published; irrelevant at 0.05 pF |
| laminate (JLC04161H-7628) | er +150 ppm/°C (+50 to +400); expansion +14 ppm/°C (12-18) | **not published by JLCPCB**; RO4350B is +50, FR-4 is higher |
| SMA (PTFE) | electrical length -150 ppm/°C (-400 to 0) | not published; PTFE's er falls with temperature, brass expands |

The figures to measure first, because they are assumed and large:
- the ETC1-1-13 (a ferrite at the low band's corner);
- the laminate (the stubs' and lines' phase);
- the two ICs' phase against temperature.

## 3. Every part

The two channels double every count. Bank parts are per band; the stub section is shared by the four bands.

### Outside the bank

| stage | part | value | tol. | temp. coeff. | part number | LCSC | stock | in zone |
|---|---|---|---|---|---|---|---|---|
| feed | feed stage 1 (Q and Q-bar each), 100 nH | 100 nH | +-2 % | +25 to +125 ppm/C (assumed) | LQW18ANR10G00D | C98088 | 35,379 | yes |
| feed | feed stage 2, 330 nH | 330 nH | +-2 % | +25 to +125 ppm/C (assumed) | LQW18ANR33G00D | C162651 | 19,132 | yes |
| feed | stage 2 damper, 680 ohm | 680 ohm | +-1 % | 0 +-100 ppm/C | 0402WGF6800TCE | C25130 | 372,738 | yes |
| feed | feed stage 3, 10 uH | 10 uH | +-10 % | -500 to +1000 ppm/C (assumed) | LQH2MCN100K02L | C91613 | 5,291 | yes |
| feed | stage 3 damper, 680 ohm | 680 ohm | +-1 % | 0 +-100 ppm/C | 0402WGF6800TCE | C25130 | 372,738 | yes |
| block | DC block, output to balun (Q and Q-bar), 10 nF C0G | 10 nF | +-5 % | 0 +-30 ppm/C | GRM1555C1H103JE01D | C22400107 | 36,152 | yes |
| loopback | loopback tap (Q and Q-bar), 20 ohm | 20 ohm | +-1 % | 0 +-100 ppm/C | 0402WGF200JTCE | C25089 | 354,290 | yes |
| loopback | loopback AC coupling, 100 nF X7R | 100 nF | +-10 % | -2000 to +500 ppm/C (assumed) | CL05B104KO5NNNC | C1525 | 32,969,673 | yes |
| balun | balun ETC1-1-13 (1:1 transmission line) | - | IL 0.32 dB below 1 GHz (typ) | +-0.001 dB/C, +-0.01 deg/C (assumed) | ETC1-1-13TR | C2834808 | 1,524 | yes |
| tap | detector tap series, 470 ohm | 470 ohm | +-0.1 % | 0 +-10 ppm/C | PTFR0402B470RN9 | C351698 | 6,861 | yes |
| tap | detector termination, 49.9 ohm | 49.9 ohm | +-0.1 % | 0 +-25 ppm/C | ERA2AEB49R9X | C490832 | 14,319 | yes |
| dsa | PE43711 step attenuator (0 dB state) | - | IL 1.3 typ / 1.5 max dB to 1 GHz | IL +0.0025 (DC) to +0.0042 (2 GHz) dB/C | PE43711B-Z | C470929 | 1,072 | yes |
| pad | 10 dB pad, shunt arm, 100 ohm (two) | 100 ohm | +-0.1 % | 0 +-25 ppm/C | RT0402BRD07100RL | C705627 | 296,153 | yes |
| pad | 10 dB pad, series arm, 75 ohm | 75 ohm | +-0.1 % | 0 +-25 ppm/C | RT0402BRD0775RL | C705639 | 16,323 | yes |
| esd | ESD diode PESD0402V05, 0.05 pF | 0.05 pF | typical only | 0 +-1000 ppm/C (assumed) | PESD0402V05 | C19626254 | 258,474 | yes |
| sma | SMA jack BWSMA-KWE-Z001 (PTFE) | - |  | -400 to +0 ppm/C (assumed) | BWSMA-KWE-Z001 | C496551 | 126,391 | no |

### The stub section (shared)

| # | value | tol. | temp. coeff. | part number | LCSC | stock |
|---|---|---|---|---|---|---|
| LS1 | 1.3 nH | +-0.2 nH | +25 to +125 ppm/C (assumed) | LQW15AN1N3C80D | C412260 | 4,853 |
| LS2 | 2.2 nH | +-2 % | +25 to +125 ppm/C (assumed) | LQW15AN2N2G8ZD | C2041629 | 6,923 |
| LS3 | 2.2 nH | +-2 % | +25 to +125 ppm/C (assumed) | LQW15AN2N2G8ZD | C2041629 | 6,923 |
| LS4 | 2.2 nH | +-2 % | +25 to +125 ppm/C (assumed) | LQW15AN2N2G8ZD | C2041629 | 6,923 |
| LS5 | 1.3 nH | +-0.2 nH | +25 to +125 ppm/C (assumed) | LQW15AN1N3C80D | C412260 | 4,853 |

### High-band ladder

| # | role | value | tol. | temp. coeff. | part number | LCSC | stock |
|---|---|---|---|---|---|---|---|
| C1 | series | 24 pF | +-1 % | 0 +-30 ppm/C | GJM1555C1H240FB01D | C415394 | 24,099 |
| L2 | shunt | 13 nH | +-2 % | +25 to +125 ppm/C (assumed) | LQW15AN13NG00D | C341684 | 46,099 |
| C3 | series | 8.6 pF | +-0.05 pF | 0 +-30 ppm/C | GJM1555C1H8R6WB01D | C2220884 | 1,216 |
| L4 | shunt | 12 nH | +-2 % | +25 to +125 ppm/C (assumed) | LQW15AN12NG00D | C86128 | 36,683 |
| C5 | series | 18 pF | +-1 % | 0 +-30 ppm/C | GRM1555C1H180FA01D | C161534 | 74,641 |
| C6 | shunt | 3.1 pF | +-0.05 pF | 0 +-30 ppm/C | GJM1555C1H3R1WB01D | C2220915 | 28,147 |
| L7 | trap (L parallel C, in series), L | 4.2 nH | +-2 % | +25 to +125 ppm/C (assumed) | LQW15AN4N2G80D | C412282 | 5,233 |
| C7 | trap (L parallel C, in series), C | 1 pF | +-0.05 pF | 0 +-30 ppm/C | GJM1555C1H1R0WB01D | C72134 | 23,222 |
| C8 | shunt | 2.4 pF | +-0.05 pF | 0 +-30 ppm/C | GJM1555C1H2R4WB01D | C88889 | 6,860 |
| L9 | trap (L parallel C, in series), L | 2.2 nH | +-2 % | +25 to +125 ppm/C (assumed) | LQW15AN2N2G8ZD | C2041629 | 6,923 |
| C9 | trap (L parallel C, in series), C | 3.9 pF | +-0.05 pF | 0 +-30 ppm/C | GJM1555C1H3R9WB01D | C88893 | 8,615 |
| C10 | shunt | 1.4 pF | +-0.05 pF | 0 +-30 ppm/C | GJM1555C1H1R4WB01D | C2181496 | 10,310 |
| L11 | trap (L parallel C, in series), L | 4.6 nH | +-2 % | +25 to +125 ppm/C (assumed) | LQW15AN4N6G80D | C412336 | 9,361 |
| C11 | trap (L parallel C, in series), C | 1 pF | +-0.05 pF | 0 +-30 ppm/C | GJM1555C1H1R0WB01D | C72134 | 23,222 |
| C12 | shunt | 1 pF | +-0.05 pF | 0 +-30 ppm/C | GJM1555C1H1R0WB01D | C72134 | 23,222 |

### Low-band ladder

| # | role | value | tol. | temp. coeff. | part number | LCSC | stock |
|---|---|---|---|---|---|---|---|
| C1 | series | 270 pF | +-1 % | 0 +-30 ppm/C | GRM1555C1H271FA01D | C161545 | 5,355 |
| L2 | shunt | 650 nH | +-5 % | +25 to +150 ppm/C (assumed) | LQW18CNR65J0HD | C6584860 | 5,066 |
| C3 | series | 180 pF | +-1 % | 0 +-30 ppm/C | GRM1555C1H181FA01D | C161535 | 9,709 |
| L4 | shunt | 650 nH | +-5 % | +25 to +150 ppm/C (assumed) | LQW18CNR65J0HD | C6584860 | 5,066 |
| C5 | series | 330 pF | +-1 % | 0 +-30 ppm/C | GRM1555C1H331FA01D | C710844 | 47,368 |
| L6 | series | 22 nH | +-2 % | +25 to +125 ppm/C (assumed) | LQW18AN22NG00D | C84341 | 15,651 |
| L7 | shunt arm, L (line side) | 58 nH | +-2 % | +25 to +125 ppm/C (assumed) | LQW18AN58NG80D | C2050377 | 2,784 |
| C7 | shunt arm, C (to ground) | 5.1 pF | +-0.05 pF | 0 +-30 ppm/C | GJM1555C1H5R1WB01D | C437506 | 17,010 |
| L8 | series | 47 nH | +-2 % | +25 to +125 ppm/C (assumed) | LQW18AN47NG00D | C98076 | 32,047 |
| L9 | shunt arm, L (line side) | 23 nH | +-2 % | +25 to +125 ppm/C (assumed) | LQW18AN23NG8ZD | C2042891 | 3,860 |
| C9 | shunt arm, C (to ground) | 10 pF | +-1 % | 0 +-30 ppm/C | GRM1555C1H100FA01D | C161520 | 37,183 |
| L10 | series | 62 nH | +-2 % | +25 to +125 ppm/C (assumed) | LQW18AN62NG00D | C162649 | 7,608 |
| L11 | shunt arm, L (line side) | 9.1 nH | +-2 % | +25 to +125 ppm/C (assumed) | LQW18AN9N1G80D | C2049208 | 1,685 |
| C11 | shunt arm, C (to ground) | 12 pF | +-1 % | 0 +-30 ppm/C | GJM1555C1H120FB01D | C161304 | 36,524 |
| L12 | series | 47 nH | +-2 % | +25 to +125 ppm/C (assumed) | LQW18AN47NG00D | C98076 | 32,047 |

### L-band ladder

| # | role | value | tol. | temp. coeff. | part number | LCSC | stock |
|---|---|---|---|---|---|---|---|
| C1 | series | 47 pF | +-2 % | 0 +-30 ppm/C | GJM1555C1H470GB01D | C3843411 | 5,742 |
| L2 | shunt arm, L (line side) | 26 nH | +-2 % | +25 to +125 ppm/C (assumed) | LQW15AN26NG8ZD | C7295846 | 1,051 |
| C2 | shunt arm, C (to ground) | 3.8 pF | +-0.05 pF | 0 +-30 ppm/C | GJM1555C1H3R8WB01D | C2220864 | 1,764 |
| C3 | series | 4.9 pF | +-0.1 pF | 0 +-30 ppm/C | GJM1555C1H4R9BB01D | C2203129 | 7,888 |
| L4 | shunt arm, L (line side) | 8 nH | +-2 % | +25 to +125 ppm/C (assumed) | LQW15AN8N0G8ZD | C1330566 | 7,499 |
| C4 | shunt arm, C (to ground) | 33 pF | +-1 % | 0 +-30 ppm/C | GRM1555C1H330FA01D | C162096 | 10,103 |
| C5 | series | 3.9 pF | +-0.05 pF | 0 +-30 ppm/C | GJM1555C1H3R9WB01D | C88893 | 8,615 |
| L6 | shunt arm, L (line side) | 19 nH | +-2 % | +25 to +125 ppm/C (assumed) | LQW15AN19NG00D | C115489 | 8,251 |
| C6 | shunt arm, C (to ground) | 7 pF | +-0.05 pF | 0 +-30 ppm/C | GJM1555C1H7R0WB01D | C5646000 | 11,309 |
| C7 | series | 16 pF | +-1 % | 0 +-30 ppm/C | GJM1555C1H160FB01J | C3853959 | 49,221 |
| L8 | series | 3.8 nH | +-2 % | +25 to +125 ppm/C (assumed) | LQW15AN3N8G80D | C412278 | 14,900 |
| L9 | shunt arm, L (line side) | 1.5 nH | +-0.1 nH | +25 to +125 ppm/C (assumed) | LQW15AN1N5B00D | C18221 | 6,077 |
| C9 | shunt arm, C (to ground) | 1.1 pF | +-0.05 pF | 0 +-30 ppm/C | GJM1555C1H1R1WB01D | C88879 | 1,257 |
| C10a | GNSS arm, coupling C | 1.1 pF | +-0.05 pF | 0 +-30 ppm/C | GJM1555C1H1R1WB01D | C88879 | 1,257 |
| L10 | GNSS arm, tank L | 2.2 nH | +-2 % | +25 to +125 ppm/C (assumed) | LQW15AN2N2G8ZD | C2041629 | 6,923 |
| C10b | GNSS arm, tank C | 2.8 pF | +-0.05 pF | 0 +-30 ppm/C | GJM1555C1H2R8WB01D | C527604 | 5,741 |
| L11 | series | 7.1 nH | +-2 % | +25 to +125 ppm/C (assumed) | LQW15AN7N1G80D | C2043904 | 5,397 |
| L12 | shunt arm, L (line side) | 1.5 nH | +-0.1 nH | +25 to +125 ppm/C (assumed) | LQW15AN1N5B00D | C18221 | 6,077 |
| C12 | shunt arm, C (to ground) | 1 pF | +-0.05 pF | 0 +-30 ppm/C | GJM1555C1H1R0WB01D | C72134 | 23,222 |
| C13a | GNSS arm, coupling C | 1.2 pF | +-0.05 pF | 0 +-30 ppm/C | GJM1555C1H1R2WB01D | C76899 | 84,372 |
| L13 | GNSS arm, tank L | 2.2 nH | +-2 % | +25 to +125 ppm/C (assumed) | LQW15AN2N2G8ZD | C2041629 | 6,923 |
| C13b | GNSS arm, tank C | 3.1 pF | +-0.05 pF | 0 +-30 ppm/C | GJM1555C1H3R1WB01D | C2220915 | 28,147 |
| L14 | series | 6.5 nH | +-2 % | +25 to +125 ppm/C (assumed) | LQW15AN6N5G80D | C6217566 | 8,734 |
| L15 | shunt arm, L (line side) | 4 nH | +-2 % | +25 to +125 ppm/C (assumed) | LQW15AN4N0G80D | C412280 | 1,367 |
| C15 | shunt arm, C (to ground) | 0.8 pF | +-0.05 pF | 0 +-30 ppm/C | GJM1555C1HR80WB01D | C88902 | 211,010 |
| C16a | GNSS arm, coupling C | 1.3 pF | +-0.05 pF | 0 +-30 ppm/C | GJM1555C1H1R3WB01D | C88880 | 18,495 |
| L16 | GNSS arm, tank L | 2.2 nH | +-2 % | +25 to +125 ppm/C (assumed) | LQW15AN2N2G8ZD | C2041629 | 6,923 |
| C16b | GNSS arm, tank C | 2.8 pF | +-0.05 pF | 0 +-30 ppm/C | GJM1555C1H2R8WB01D | C527604 | 5,741 |
| L17 | series | 2.2 nH | +-2 % | +25 to +125 ppm/C (assumed) | LQW15AN2N2G8ZD | C2041629 | 6,923 |

### Broadband ladder

| # | role | value | tol. | temp. coeff. | part number | LCSC | stock |
|---|---|---|---|---|---|---|---|
| C1 | series | 470 pF | +-1 % | 0 +-30 ppm/C | GRM1555C1H471FA01D | C117605 | 2,764 |
| L2 | shunt | 650 nH | +-5 % | +25 to +150 ppm/C (assumed) | LQW18CNR65J0HD | C6584860 | 5,066 |
| C3 | series | 180 pF | +-1 % | 0 +-30 ppm/C | GRM1555C1H181FA01D | C161535 | 9,709 |
| L4 | shunt | 650 nH | +-5 % | +25 to +150 ppm/C (assumed) | LQW18CNR65J0HD | C6584860 | 5,066 |
| C5 | series | 680 pF | +-1 % | 0 +-30 ppm/C | GRM1555C1H681FA01D | C782153 | 1,689 |
| L6 | series | 4.8 nH | +-2 % | +25 to +125 ppm/C (assumed) | LQW15AN4N8G80D | C412338 | 3,529 |
| L7 | shunt arm, L (line side) | 2.8 nH | +-2 % | +25 to +125 ppm/C (assumed) | LQW15AN2N8G80D | C412270 | 7,731 |
| C7 | shunt arm, C (to ground) | 0.6 pF | +-0.05 pF | 0 +-30 ppm/C | GJM1555C1HR60WB01D | C88901 | 19,422 |
| C8a | GNSS arm, coupling C | 0.6 pF | +-0.05 pF | 0 +-30 ppm/C | GJM1555C1HR60WB01D | C88901 | 19,422 |
| L8 | GNSS arm, tank L | 2.2 nH | +-2 % | +25 to +125 ppm/C (assumed) | LQW15AN2N2G8ZD | C2041629 | 6,923 |
| C8b | GNSS arm, tank C | 0.8 pF | +-0.05 pF | 0 +-30 ppm/C | GJM1555C1HR80WB01D | C88902 | 211,010 |
| L9 | series | 3.7 nH | +-2 % | +25 to +125 ppm/C (assumed) | LQW15AN3N7G80D | C412277 | 21,215 |
| L10 | shunt arm, L (line side) | 3.3 nH | +-2 % | +25 to +125 ppm/C (assumed) | LQW15AN3N3G8ZD | C1330610 | 9,774 |
| C10 | shunt arm, C (to ground) | 0.9 pF | +-0.05 pF | 0 +-30 ppm/C | GJM1555C1HR90WB01D | C161350 | 15,380 |
| C11a | GNSS arm, coupling C | 1.1 pF | +-0.05 pF | 0 +-30 ppm/C | GJM1555C1H1R1WB01D | C88879 | 1,257 |
| L11 | GNSS arm, tank L | 2.4 nH | +-2 % | +25 to +125 ppm/C (assumed) | LQW15AN2N4G80D | C412266 | 8,892 |
| C11b | GNSS arm, tank C | 2.4 pF | +-0.05 pF | 0 +-30 ppm/C | GJM1555C1H2R4WB01D | C88889 | 6,860 |
| L12 | series | 5.8 nH | +-2 % | +25 to +125 ppm/C (assumed) | LQW15AN5N8G80D | C5143747 | 3,404 |
| L13 | shunt arm, L (line side) | 1.8 nH | +-0.2 nH | +25 to +125 ppm/C (assumed) | LQW15AN1N8C00D | C703123 | 10,343 |
| C13 | shunt arm, C (to ground) | 1 pF | +-0.05 pF | 0 +-30 ppm/C | GJM1555C1H1R0WB01D | C72134 | 23,222 |
| C14a | GNSS arm, coupling C | 1.2 pF | +-0.05 pF | 0 +-30 ppm/C | GJM1555C1H1R2WB01D | C76899 | 84,372 |
| L14 | GNSS arm, tank L | 2.4 nH | +-2 % | +25 to +125 ppm/C (assumed) | LQW15AN2N4G80D | C412266 | 8,892 |
| C14b | GNSS arm, tank C | 2.9 pF | +-0.05 pF | 0 +-30 ppm/C | GJM1555C1H2R9WB01D | C2220838 | 3,309 |
| L15 | series | 6 nH | +-0.2 nH | +25 to +125 ppm/C (assumed) | LQW15AN6N0C10D | C412354 | 2,286 |
| L16 | shunt arm, L (line side) | 1.8 nH | +-0.2 nH | +25 to +125 ppm/C (assumed) | LQW15AN1N8C00D | C703123 | 10,343 |
| C16 | shunt arm, C (to ground) | 0.8 pF | +-0.05 pF | 0 +-30 ppm/C | GJM1555C1HR80WB01D | C88902 | 211,010 |
| C17a | GNSS arm, coupling C | 1.2 pF | +-0.05 pF | 0 +-30 ppm/C | GJM1555C1H1R2WB01D | C76899 | 84,372 |
| L17 | GNSS arm, tank L | 2.2 nH | +-2 % | +25 to +125 ppm/C (assumed) | LQW15AN2N2G8ZD | C2041629 | 6,923 |
| C17b | GNSS arm, tank C | 2.9 pF | +-0.05 pF | 0 +-30 ppm/C | GJM1555C1H2R9WB01D | C2220838 | 3,309 |
| L18 | series | 2.4 nH | +-2 % | +25 to +125 ppm/C (assumed) | LQW15AN2N4G80D | C412266 | 8,892 |

## 4. The board's variation

Each board draws every parameter once (uniform). The pads' placement offset is drawn once per node. Ranges are
JLCPCB's where it publishes one, otherwise IPC-typical, as stated.

| parameter | nominal | range | source |
|---|---|---|---|
| er | 4.4 | 4.2 to 4.7 | JLC04161H-7628 prepreg: JLCPCB quotes 4.4 at high frequency (4.6 in its impedance calculator, at 1 MHz); the project's range (CLAUDE_PCB.md section 14) |
| h_scale | 1 | 0.9 to 1.1 | 7628 prepreg pressed thickness 0.2104 mm +-10 %: IPC-4101/4104-typical (JLCPCB publishes no dielectric tolerance; its +-10 % impedance control is consistent) |
| tan_d | 0.02 | 0.015 to 0.025 | 7628 loss tangent: not published by JLCPCB; FR-4-typical range |
| etch_mm | 0 | -0.025 to 0.025 | copper edge position, per edge, panel-wide: +-0.025 mm (IPC-typical for 1 oz outer layers; JLCPCB publishes +-20 % width only for flex). Correlated: a trace widens by 2 x etch as each of its gaps narrows by 2 x etch; a stub's open end moves by the etch |
| t_cu_mm | 0.035 | 0.03 to 0.045 | outer copper, 1 oz finished: 30-45 um (IPC-6012-typical with plating) |
| rough_um | 1 | 0.5 to 2.5 | RMS roughness of standard ED copper: 0.5-2.5 um (IPC-typical; not published by JLCPCB) |
| mask_t_gap_mm | 0.025 | 0.02 to 0.03 | solder mask in the gaps between traces: JLCPCB's stack-up page and impedance calculator, 0.8-1.2 mil (20-30 um) |
| mask_er | 3.8 | 3.5 to 4.2 | solder mask er: JLCPCB 3.8; LPI-typical 3.5-4.2 |
| pad_board | 1 | 0.85 to 1.15 | 0402 pads' capacitance over L2, board-wide (pad etch, mask opening, fillet height): +-15 % (estimate), times 1/h_scale |
| pad_node | 1 | 0.85 to 1.15 | the same, per node, independent (placement offset, fillet): +-15 % (estimate) |
| via | 1 | 0.7 to 1.5 | ground-via inductance under a shunt part (drill, plating, registration): x0.7-1.5 of 0.15 nH (filters.py's range) |

How they enter the model:
- **Lines:** each line's Z0 and eeff come from rf_lines.cpwg_z0 with the etched width and gap, the thickness, er and
  copper. The mask raises eeff by an estimated 4 % at JLCPCB's typical 25 µm (εr 3.8), in proportion.
- **Stubs:** each stub's Z and eeff follow the line's ratio; its open end moves by the etch.
- **Pads:** the pads' capacitance scales with the board factor and 1/thickness, and per node.
- **Loss:** from roughness, copper thickness and tan δ.
- **Together:** etch alone moves the line from 44 to 56 ohm, and the whole set gives 41-59 ohm (σ 3.6 ohm), against
  JLCPCB's ±10 % for controlled impedance.

## 5. What was tightened, and why

The audit ran on the bank as it stood. Each part was moved alone to its tolerance's edge (section 6), then 300
boards were drawn per group of sources (section 7).

**Bank capacitors and inductors.**
- The largest effects in every band come from ±2 % inductors and ±0.05 pF capacitors, already the tightest grades
  stocked. JLCPCB stocks no ±1 % LQW15AN/LQW18AN and no tighter GJM.
- The looser parts (±5 % C0G in the low band's high-pass, ±0.1 pF and ±2 % capacitors, ±0.2 nH inductors) have no
  tighter grade at the same value. Tightening them meant moving values: `filters_bank.py --tight --refine-only`
  snapped every part to ±0.05 pF / ±1 % capacitors and ±2 % / ±0.1 nH inductors, then repeated the discrete refit.
- **Adopted for the high band and low band:**
  - high band: C1 27 → 24 pF ±1 %, C3 8.2 pF ±0.1 → 8.6 pF ±0.05, C5 19 pF ±2 % → 18 pF ±1 %;
  - low band: C1 300 pF ±5 % → 270 pF ±1 %, C3 160 pF ±5 % → 180 pF ±1 %, C5 270 → 330 pF ±1 %, L8 51 → 47 nH,
    C9 9.9 pF → 10 pF ±1 %.
  - The low band's parts spread fell 0.86 → 0.77 dB and its 250 MHz edge improved -4.1 → -3.9 dB; the high band's
    moved 1.11 → 1.07 dB.
- **Not adopted for the L band and broadband.** The same refit moved 8-9 of their values. It raised the broadband's
  parts spread (2.84 → 3.01 dB) and its 2.5-3.7 GHz worst board fell 44.0 → 41.5 dB. The L band's 400-500 MHz worst
  board fell 29.3 → 28.5 dB. Their loose parts have no tighter grade at the same value, and none of them is among
  their bands' largest effects:
  - L band: C1 47 pF ±2 %, C3 4.9 pF ±0.1 pF;
  - broadband: L13/L16 1.8 nH ±0.2, L15 6.0 nH ±0.2, and the 650 nH LQW18CN, which is ±5 % only.

**The pad and the detector tap: thin film.**
- **Pad:** 95.3/71.5/95.3 ohm thick film (±1 %, ±100 ppm/°C) becomes **100/75/100 ohm thin film**: Yageo
  RT0402BRD07100RL (C705627, 296,153 stocked) and RT0402BRD0775RL (C705639, 16,323), ±0.1 %, ±25 ppm/°C. That is
  10.07 dB with 34 dB return loss (the exact values are not stocked in 0402 thin film).
  - Each arm's tolerance falls from ±0.05 to ±0.005 dB.
  - Its worst drift falls from 0.0005 to 0.0001 dB/°C.
- **Detector tap:** 470 ohm becomes PTFR0402B470RN9 (C351698, 6,861; ±0.1 %, ±10 ppm/°C), and 49.9 ohm becomes
  ERA2AEB49R9X (C490832, 14,319; ±0.1 %, ±25 ppm/°C).
  - The path barely notices (0.005 → 0.0005 dB).
  - The detector's coupling, the drift monitor's reference, goes from ±0.17 dB and up to 0.0017 dB/°C to ±0.017 dB
    and 0.0003 dB/°C.

**Kept.**
- **680 ohm dampers, 20 ohm loopback taps, 10 nF C0G blocks, 100 nF X7R:** each moves the path by under 0.005 dB at
  its tolerance and under 5e-5 dB/°C. Stocked thin film exists (RT0402BRD07680RL C852886, RT0402BRD0720RL C852630)
  but buys nothing.
- **LQH2MC 10 uH ±10 %:** 0.001 dB at its tolerance, below 30 MHz only.
- **Stub section's LS1/LS5 (1.3 nH ±0.2 nH):** 0.03-0.06 dB and 1.2-1.7° each. The only ±0.1 nH alternative is
  1.5 nH (LQW15AN1N5B00D), which halves that but mismatches the half-section.

## 6. Each part's effect

The worst over each band's pass band, one part at a time at the edge of its tolerance, and its per-degree bound at
the ends of its coefficient's range. The five largest per band are shown; `build/part_tempco.json` has every part,
at the representative frequencies too.

#### hband

| part (at its tolerance's edge) | dB, worst in band | deg | dB/C bound | deg/C bound |
|---|---|---|---|---|
| L9 2.2 nH LQW15AN2N2G8ZD | 0.340 | 6.02 | 0.00157 | 0.0349 |
| C9 3.9 pF GJM1555C1H3R9WB01D | 0.189 | 3.46 | 0.00037 | 0.0077 |
| C7 1 pF GJM1555C1H1R0WB01D | 0.150 | 4.54 | 0.00007 | 0.0027 |
| L7 4.2 nH LQW15AN4N2G80D | 0.141 | 4.67 | 0.00070 | 0.0292 |
| C8 2.4 pF GJM1555C1H2R4WB01D | 0.078 | 2.34 | 0.00010 | 0.0034 |

| device / board, per C | dB/C bound, worst in band | deg/C bound |
|---|---|---|
| switches (2 x ADRF5040), data-sheet curve | 0.00779 | 0.0113 |
| PE43711 (0 dB state), figure 6 | 0.00471 | 0.0075 |
| laminate er and expansion (lines, stubs), assumed | 0.00098 | 0.0403 |
| ETC1-1-13 balun (unpublished, assumed bound) | 0.00100 | 0.0100 |

#### lowband

| part (at its tolerance's edge) | dB, worst in band | deg | dB/C bound | deg/C bound |
|---|---|---|---|---|
| L9 23 nH LQW18AN23NG8ZD | 0.143 | 3.45 | 0.00078 | 0.0213 |
| L7 58 nH LQW18AN58NG80D | 0.140 | 3.73 | 0.00071 | 0.0224 |
| C9 10 pF GRM1555C1H100FA01D | 0.112 | 3.00 | 0.00030 | 0.0090 |
| L10 62 nH LQW18AN62NG00D | 0.099 | 2.63 | 0.00057 | 0.0166 |
| C7 5.1 pF GJM1555C1H5R1WB01D | 0.076 | 2.40 | 0.00020 | 0.0072 |

| device / board, per C | dB/C bound, worst in band | deg/C bound |
|---|---|---|
| switches (2 x ADRF5040), data-sheet curve | 0.00532 | 0.0065 |
| PE43711 (0 dB state), figure 6 | 0.00336 | 0.0013 |
| laminate er and expansion (lines, stubs), assumed | 0.00005 | 0.0044 |
| ETC1-1-13 balun (unpublished, assumed bound) | 0.00300 | 0.0100 |

#### lband

| part (at its tolerance's edge) | dB, worst in band | deg | dB/C bound | deg/C bound |
|---|---|---|---|---|
| L13 2.2 nH LQW15AN2N2G8ZD | 0.759 | 8.88 | 0.00357 | 0.0531 |
| C13a 1.2 pF GJM1555C1H1R2WB01D | 0.748 | 10.72 | 0.00040 | 0.0077 |
| C13b 3.1 pF GJM1555C1H3R1WB01D | 0.375 | 4.67 | 0.00059 | 0.0084 |
| C16a 1.3 pF GJM1555C1H1R3WB01D | 0.302 | 4.37 | 0.00020 | 0.0033 |
| L16 2.2 nH LQW15AN2N2G8ZD | 0.247 | 3.11 | 0.00133 | 0.0210 |

| device / board, per C | dB/C bound, worst in band | deg/C bound |
|---|---|---|
| switches (2 x ADRF5040), data-sheet curve | 0.00800 | 0.0079 |
| PE43711 (0 dB state), figure 6 | 0.00501 | 0.0099 |
| laminate er and expansion (lines, stubs), assumed | 0.00053 | 0.0386 |
| ETC1-1-13 balun (unpublished, assumed bound) | 0.00100 | 0.0100 |

#### broad

| part (at its tolerance's edge) | dB, worst in band | deg | dB/C bound | deg/C bound |
|---|---|---|---|---|
| L14 2.4 nH LQW15AN2N4G80D | 1.052 | 9.98 | 0.00468 | 0.0591 |
| C14a 1.2 pF GJM1555C1H1R2WB01D | 0.869 | 10.48 | 0.00046 | 0.0075 |
| C14b 2.9 pF GJM1555C1H2R9WB01D | 0.551 | 5.66 | 0.00078 | 0.0094 |
| C17a 1.2 pF GJM1555C1H1R2WB01D | 0.276 | 4.90 | 0.00016 | 0.0034 |
| L17 2.2 nH LQW15AN2N2G8ZD | 0.221 | 3.24 | 0.00116 | 0.0192 |

| device / board, per C | dB/C bound, worst in band | deg/C bound |
|---|---|---|
| switches (2 x ADRF5040), data-sheet curve | 0.00698 | 0.0083 |
| PE43711 (0 dB state), figure 6 | 0.00497 | 0.0096 |
| laminate er and expansion (lines, stubs), assumed | 0.00037 | 0.0506 |
| ETC1-1-13 balun (unpublished, assumed bound) | 0.00300 | 0.0100 |

## 7. Monte Carlo spreads by source

300 boards per band, each varying the group named:
- **parts:** every part's tolerance, both switches (±0.07 dB, ±2°), and the PE43711's and balun's unit spread
  (±0.2 and ±0.1 dB flat, assumed);
- **laminate, etch, copper, mask, pads and vias:** the board's groups (section 4);
- **all:** everything at once.

Each cell is the 95 % range across boards at each frequency, the worst over the pass band:
- magnitude dB;
- shape dB: the magnitude less its own band average, since a flat offset is calibrated with the level;
- phase °.

The worst-in-band figures for the L band and broadband fall on the GNSS skirts (1.40-1.45 and 1.75 GHz). The
representative frequencies show the flat parts.

**As built (after tightening):**

| band | parts | laminate | etch | copper | mask | pads and vias | all |
|---|---|---|---|---|---|---|---|
| hband | 1.07 / 0.78 / 24.3 | 0.52 / 0.37 / 17.9 | 0.79 / 0.60 / 9.9 | 0.22 / 0.16 / 2.5 | 0.05 / 0.04 / 2.1 | 0.12 / 0.11 / 10.8 | 1.46 / 1.01 / 35.0 |
| lowband | 0.77 / 0.57 / 18.3 | 0.03 / 0.03 / 2.4 | 0.04 / 0.03 / 2.0 | 0.01 / 0.01 / 0.5 | 0.00 / 0.00 / 0.2 | 0.06 / 0.06 / 2.7 | 0.80 / 0.57 / 18.7 |
| lband | 2.64 / 2.32 / 35.8 | 0.27 / 0.18 / 19.9 | 0.34 / 0.24 / 12.6 | 0.09 / 0.07 / 3.2 | 0.03 / 0.02 / 2.0 | 0.34 / 0.31 / 15.3 | 2.65 / 2.30 / 40.9 |
| broad | 2.87 / 2.52 / 34.2 | 0.18 / 0.10 / 23.1 | 0.24 / 0.16 / 14.0 | 0.11 / 0.07 / 3.6 | 0.02 / 0.01 / 2.6 | 0.30 / 0.29 / 12.9 | 3.05 / 2.95 / 46.5 |

at the representative frequencies (dB / deg), per band in order: hband 320,500,750,1000,1250,1450 MHz; lowband 10,20,50,100,150,200,250 MHz; lband 650,800,1000,1200,1400,1800,1950 MHz; broad 10,30,100,300,700,1000,1400,1800,1875 MHz

| band | group | f1 | f2 | f3 | f4 | f5 | f6 | f7 | f8 | f9 |
|---|---|---|---|---|---|---|---|---|---|---|
| hband | parts | 0.55 / 8.3 | 0.69 / 6.8 | 0.56 / 6.7 | 0.72 / 7.5 | 1.04 / 9.6 | 0.81 / 18.9 |  |  |  |
| hband | all | 0.60 / 9.4 | 0.91 / 9.2 | 0.64 / 13.9 | 1.00 / 17.3 | 1.40 / 16.7 | 0.96 / 30.1 |  |  |  |
| lowband | parts | 0.54 / 12.4 | 0.57 / 6.9 | 0.52 / 6.1 | 0.51 / 6.4 | 0.52 / 6.1 | 0.57 / 7.2 | 0.77 / 18.3 |  |  |
| lowband | all | 0.58 / 12.1 | 0.59 / 7.0 | 0.60 / 6.5 | 0.56 / 7.1 | 0.56 / 6.9 | 0.62 / 7.9 | 0.80 / 18.7 |  |  |
| lband | parts | 0.75 / 8.9 | 0.67 / 7.6 | 0.87 / 8.0 | 0.88 / 9.7 | 1.19 / 18.6 | 0.91 / 18.0 | 1.15 / 24.0 |  |  |
| lband | all | 0.80 / 12.8 | 0.89 / 14.5 | 0.87 / 14.8 | 0.84 / 19.1 | 1.19 / 26.7 | 0.91 / 33.1 | 1.05 / 37.7 |  |  |
| broad | parts | 0.69 / 12.3 | 0.62 / 6.3 | 0.64 / 5.7 | 0.71 / 5.9 | 0.71 / 6.9 | 0.76 / 8.3 | 0.95 / 17.2 | 0.97 / 21.1 | 0.97 / 21.2 |
| broad | all | 0.71 / 11.6 | 0.57 / 6.0 | 0.58 / 6.0 | 0.67 / 7.7 | 0.62 / 13.0 | 0.69 / 17.7 | 0.95 / 29.9 | 1.07 / 39.0 | 1.04 / 39.0 |

**Before tightening:**

| band | parts | laminate | etch | copper | mask | pads and vias | all |
|---|---|---|---|---|---|---|---|
| hband | 1.11 / 0.77 / 24.3 | 0.52 / 0.38 / 17.9 | 0.80 / 0.62 / 9.9 | 0.22 / 0.16 / 2.5 | 0.05 / 0.04 / 2.1 | 0.13 / 0.11 / 10.8 | 1.47 / 1.01 / 34.9 |
| lowband | 0.86 / 0.65 / 18.2 | 0.04 / 0.03 / 2.4 | 0.05 / 0.04 / 2.0 | 0.01 / 0.01 / 0.5 | 0.00 / 0.00 / 0.2 | 0.08 / 0.08 / 2.8 | 0.92 / 0.69 / 18.9 |
| lband | 2.69 / 2.34 / 35.7 | 0.26 / 0.18 / 19.8 | 0.32 / 0.23 / 12.6 | 0.09 / 0.06 / 3.2 | 0.03 / 0.02 / 2.0 | 0.34 / 0.31 / 15.3 | 2.66 / 2.32 / 40.9 |
| broad | 2.84 / 2.53 / 33.9 | 0.18 / 0.10 / 23.0 | 0.25 / 0.17 / 13.9 | 0.11 / 0.07 / 3.5 | 0.02 / 0.01 / 2.6 | 0.30 / 0.29 / 12.9 | 3.04 / 2.97 / 46.3 |

at the representative frequencies (dB / deg), per band in order: hband 320,500,750,1000,1250,1450 MHz; lowband 10,20,50,100,150,200,250 MHz; lband 650,800,1000,1200,1400,1800,1950 MHz; broad 10,30,100,300,700,1000,1400,1800,1875 MHz

| band | group | f1 | f2 | f3 | f4 | f5 | f6 | f7 | f8 | f9 |
|---|---|---|---|---|---|---|---|---|---|---|
| hband | parts | 0.60 / 9.1 | 0.72 / 6.7 | 0.61 / 6.8 | 0.76 / 7.5 | 1.10 / 9.7 | 0.86 / 18.9 |  |  |  |
| hband | all | 0.64 / 10.4 | 0.92 / 9.1 | 0.64 / 14.1 | 1.02 / 17.4 | 1.42 / 16.6 | 1.00 / 30.1 |  |  |  |
| lowband | parts | 0.67 / 18.2 | 0.56 / 7.8 | 0.56 / 6.1 | 0.52 / 6.2 | 0.58 / 6.3 | 0.58 / 7.2 | 0.86 / 18.0 |  |  |
| lowband | all | 0.66 / 16.2 | 0.58 / 7.5 | 0.62 / 6.4 | 0.57 / 7.1 | 0.59 / 6.8 | 0.60 / 7.7 | 0.92 / 18.9 |  |  |
| lband | parts | 0.77 / 8.9 | 0.65 / 7.6 | 0.89 / 8.0 | 0.87 / 9.6 | 1.18 / 18.7 | 0.91 / 17.9 | 1.16 / 23.9 |  |  |
| lband | all | 0.78 / 12.8 | 0.85 / 14.5 | 0.88 / 14.8 | 0.82 / 19.2 | 1.19 / 26.9 | 0.93 / 33.1 | 1.02 / 37.6 |  |  |
| broad | parts | 0.72 / 12.3 | 0.61 / 6.2 | 0.63 / 5.6 | 0.69 / 5.9 | 0.67 / 6.9 | 0.73 / 8.3 | 0.94 / 17.2 | 0.97 / 21.1 | 0.99 / 21.2 |
| broad | all | 0.72 / 11.6 | 0.58 / 6.0 | 0.61 / 6.0 | 0.67 / 7.7 | 0.64 / 12.9 | 0.71 / 17.8 | 0.96 / 30.0 | 1.06 / 38.8 | 1.02 / 39.0 |

The tightening's effect on the parts' spread (worst in band, magnitude / phase):

| band | before | after |
|---|---|---|
| high band | 1.11 dB / 24.3° | 1.07 dB / 24.3° |
| low band | 0.86 dB / 18.2° | 0.77 dB / 18.3° |
| L band (values kept; thin-film pad and tap) | 2.69 dB / 35.7° | 2.64 dB / 35.8° |
| broadband (values kept; thin-film pad and tap) | 2.84 dB / 33.9° | 2.87 dB / 34.2° |

The per-degree drift is the same before and after to within 0.0004 dB/°C. The pad and tap's ±100 → ±25 ppm/°C is
all that changed in it.

## 8. Zone drift, and flight against lab

Per °C of the whole zone at the representative frequencies, as three figures:
- **best estimate:** every coefficient at its nominal (C0G at 0, the inductors at +100 ppm/°C, the ICs at their
  curves);
- **RSS:** the bounds with independent signs;
- **worst case:** every bound adding.

The last columns give the worst-case change for the zone's ±0.65 °C, and the SMA's change per °C of the air outside
the zone.

#### hband

| MHz | dB/C | deg/C | +-0.65 C: dB (worst) | deg (worst) | SMA deg per C of air |
|---|---|---|---|---|---|
| 320 | -0.0066 / 0.0062 / 0.0101 | -0.022 / 0.021 / 0.052 | 0.0066 | 0.034 | 0.0008 |
| 500 | -0.0073 / 0.0071 / 0.0119 | -0.008 / 0.021 / 0.053 | 0.0077 | 0.035 | 0.0013 |
| 750 | -0.0072 / 0.0064 / 0.0108 | -0.020 / 0.025 / 0.056 | 0.0070 | 0.036 | 0.0020 |
| 1000 | -0.0080 / 0.0069 / 0.0122 | -0.032 / 0.031 / 0.072 | 0.0079 | 0.047 | 0.0026 |
| 1250 | -0.0099 / 0.0088 / 0.0153 | -0.042 / 0.035 / 0.089 | 0.0100 | 0.058 | 0.0033 |
| 1450 | -0.0100 / 0.0084 / 0.0144 | -0.070 / 0.054 / 0.139 | 0.0094 | 0.090 | 0.0038 |

#### lowband

| MHz | dB/C | deg/C | +-0.65 C: dB (worst) | deg (worst) | SMA deg per C of air |
|---|---|---|---|---|---|
| 10 | -0.0057 / 0.0060 / 0.0108 | -0.016 / 0.018 / 0.039 | 0.0070 | 0.025 | 0.0000 |
| 20 | -0.0058 / 0.0060 / 0.0107 | -0.006 / 0.011 / 0.021 | 0.0070 | 0.014 | 0.0001 |
| 50 | -0.0059 / 0.0054 / 0.0089 | -0.002 / 0.011 / 0.022 | 0.0058 | 0.014 | 0.0001 |
| 100 | -0.0055 / 0.0049 / 0.0082 | -0.005 / 0.011 / 0.024 | 0.0053 | 0.016 | 0.0003 |
| 150 | -0.0062 / 0.0057 / 0.0092 | -0.011 / 0.012 / 0.030 | 0.0060 | 0.019 | 0.0004 |
| 200 | -0.0062 / 0.0055 / 0.0097 | -0.015 / 0.016 / 0.050 | 0.0063 | 0.032 | 0.0005 |
| 250 | -0.0089 / 0.0065 / 0.0133 | -0.072 / 0.042 / 0.128 | 0.0086 | 0.083 | 0.0007 |

#### lband

| MHz | dB/C | deg/C | +-0.65 C: dB (worst) | deg (worst) | SMA deg per C of air |
|---|---|---|---|---|---|
| 650 | -0.0079 / 0.0077 / 0.0125 | -0.031 / 0.021 / 0.065 | 0.0081 | 0.042 | 0.0017 |
| 800 | -0.0078 / 0.0069 / 0.0119 | -0.027 / 0.021 / 0.061 | 0.0078 | 0.039 | 0.0021 |
| 1000 | -0.0086 / 0.0079 / 0.0131 | -0.028 / 0.021 / 0.063 | 0.0085 | 0.041 | 0.0026 |
| 1200 | -0.0087 / 0.0077 / 0.0127 | -0.037 / 0.027 / 0.079 | 0.0083 | 0.052 | 0.0031 |
| 1400 | -0.0108 / 0.0093 / 0.0162 | -0.068 / 0.039 / 0.131 | 0.0105 | 0.085 | 0.0037 |
| 1800 | -0.0088 / 0.0085 / 0.0150 | -0.080 / 0.048 / 0.159 | 0.0097 | 0.103 | 0.0047 |
| 1950 | -0.0103 / 0.0091 / 0.0156 | -0.075 / 0.049 / 0.159 | 0.0102 | 0.103 | 0.0051 |

#### broad

| MHz | dB/C | deg/C | +-0.65 C: dB (worst) | deg (worst) | SMA deg per C of air |
|---|---|---|---|---|---|
| 10 | -0.0054 / 0.0060 / 0.0112 | -0.007 / 0.019 / 0.042 | 0.0073 | 0.027 | 0.0000 |
| 30 | -0.0059 / 0.0054 / 0.0088 | -0.004 / 0.010 / 0.017 | 0.0057 | 0.011 | 0.0001 |
| 100 | -0.0061 / 0.0056 / 0.0090 | -0.004 / 0.010 / 0.017 | 0.0059 | 0.011 | 0.0003 |
| 300 | -0.0068 / 0.0063 / 0.0101 | -0.008 / 0.013 / 0.026 | 0.0065 | 0.017 | 0.0008 |
| 700 | -0.0075 / 0.0068 / 0.0109 | -0.015 / 0.021 / 0.046 | 0.0071 | 0.030 | 0.0018 |
| 1000 | -0.0081 / 0.0072 / 0.0118 | -0.025 / 0.029 / 0.063 | 0.0077 | 0.041 | 0.0026 |
| 1400 | -0.0099 / 0.0081 / 0.0144 | -0.066 / 0.047 / 0.136 | 0.0094 | 0.088 | 0.0037 |
| 1800 | -0.0089 / 0.0086 / 0.0152 | -0.088 / 0.057 / 0.170 | 0.0099 | 0.110 | 0.0047 |
| 1875 | -0.0097 / 0.0082 / 0.0148 | -0.077 / 0.057 / 0.158 | 0.0096 | 0.103 | 0.0049 |

**Flight against lab.**
- With the zone at its set point ±0.65 °C, no band's magnitude moves more than 0.011 dB, nor its phase more than
  0.11°, even with every coefficient at its worst. The best estimate is about half that.
- The level drift is nearly flat across each band: the switches and the PE43711. The detector sees the switches'
  part, not the PE43711's.
- Outside the zone, the SMA's PTFE moves the phase by under 0.005 °/°C of air: 0.2° at 1.9 GHz between a 20 °C lab
  and a 0 or 40 °C flight.
- Where the zone itself drifts, the figures scale with it: ±1.5 °C (THERMAL_LAYOUT.md's older estimate) gives
  ±0.025 dB and ±0.25°.

## 9. What to measure

- The ETC1-1-13's magnitude and phase against temperature, 10 MHz-2 GHz (nothing published).
- One board's stubs' notch frequencies against temperature (the laminate's coefficient, assumed +150 ppm/°C).
- The ADRF5040's and PE43711's phase against temperature (neither published).
- An LQW15AN's inductance against temperature (Murata publishes none; +100 ppm/°C assumed).
- The line impedance on a coupon of a delivered board, against the 44-56 ohm etch range.
