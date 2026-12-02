# The one-bit pod against an RFSoC 4x2 drone system

2026-11-23. CLAUDE_CODE_CHAT.md, Prompt 16:

> compare the best version of this 1-bit scheme using the transceivers to the RFSoC 4x2 based DAC transmit chrip, ADC
> GNSS reception, and ADC AccumulateAndDump on the telescope side.

**The two systems, each in its best version (section 0 lists what that includes):**
- **The pod.** This board on a Brain-1: GTP one-bit patterns at 3.75 Gb/s, retimed by NB7V52M flip-flops on a
  GPSDO-locked LMX2572; the hybrid LC/LTCC/notch filter rows, attenuator and pad in a heated zone; one-bit GNSS
  samplers on the same clock edges (sampler A), recorded and processed offline with GNSS-SDR and RTKLIB.
- **The RFSoC.** An RFSoC 4x2 on the drone: a DAC plays the chirp and the ADCs record GNSS baseband for the same offline
  processing. A second 4x2 at the telescope receives with AccumulateAndDump (A&D).

The ground receiver is the same in both cases, so the comparison is about the drone.

**Sources.**
- **The pod:** README.md, PLAN.md, sim/ (PATH_MODEL, THERMAL_LAYOUT, PARTS_STABILITY, consigned_parts,
  integrated_filters), docs/gnss_timing/FRONTEND.md and GATEWARE.md, and JACOBS_2026_REQUIREMENTS.md.
- **The RFSoC:** Jason's own notes, read locally:
  - `~/DroneSDR/GPS-RTK-ZED-F9P-playing/Phase_Coherence_Schemes.md` ("PCS" below);
  - `~/DroneSDR/GPSDO-comparison/` (README, RFSoC-MTS-GPSDO.md, the sky-day analysis, the 4x2 schematic and
    reference manual);
  - `~/DroneSDR/fpga/RFSoC4x2.md` and `~/xilinx_projects/RFSoC-MTS/boards/ip/rtl/AccumulateAndDump.v`;
  - `~/DroneSDR/sequence_notebooks/drone_run.py`;
  - `~/DroneSDR/GRCon25_Analysis/` (the flight of 2025-07-16).
- **AMD's data sheets:** DS926 (ZU4xDR tables) and PG269.

**New here:** [`sim/research/rfsoc_vs_onebit.py`](../../sim/research/rfsoc_vs_onebit.py). It simulates both
waveforms in band D, designs 30,000-bit noise-shaped patterns, and builds the budgets, the scorecard and the four
figures in [`docs/images/research/`](../images/research/) (`rfsoc_vs_onebit_*.png`). It writes
`build/research/rfsoc_vs_onebit.json`.

**Confidence**, on every number:
- **M:** measured;
- **S:** simulated;
- **P:** published by the maker;
- **B:** a bound from data-sheet limits;
- **E:** an estimate, with its basis given.

Nothing on the pod has been built. The RFSoC's flight and bench numbers are measured, but its DAC output and its
temperature behaviour never have been.

---

## Bottom line

![scorecard](../images/research/rfsoc_vs_onebit_scorecard.png)

1. **The transmitted signal: the RFSoC wins by a wide margin.**
   - **Noise floor.** A 14-bit DAC's floor sits 63 dB under its in-band density (NSD-limited). The one-bit
     pattern's quantization noise sits 0-25 dB under, depending on the band, and only analog filters remove it (S).
   - **GNSS notches.** The DAC holds the notches at -63 dB with no notch parts, each notch sharp to one 125 kHz
     line. The best one-bit patterns found here reach -20 to -35 dB, and each extra 10 dB costs about 4-5 dB of line
     SNR. The flip-flop's duty-cycle distortion then floors the notches at -44 to -54 dB (S/E).
   - **Coverage.** The DAC reaches past 1.875 GHz; the pod cannot.
   - **Line SNR.** The DAC's lines are flat (effective fraction 0.95-1.0, against 0.16-0.63), worth 2-8 dB of
     SNR on every line.
2. **Lab-to-flight stability: the pod wins**, unless the RFSoC adds what the pod already has.
   - The pod's heated zone gives 0.03 dB and 1.4° RSS at 1.5 GHz (S/B).
   - An unheated RFSoC 4x2 is estimated at 0.1 dB (0.04-0.3) and 22° (14-46°) (E). The largest term is the DAC's
     LMX2594, at TI's published +2.5 ps/°C.
   - Regulating the die and the analog chain to ±2 °C would buy about 7-9×: 0.011 dB and 3° (E).
   - A DAC-to-ADC loopback measures the phase in flight to 1-4 ps; it does nothing for the magnitude.
3. **Timing against GNSS: a tie once both are done right**: about 12 ps RSS and 30 ps worst-case sum, under the RTK
   error of 33-67 ps.
   - The budget is set by terms off the board that the two systems share: troposphere, multipath, the GNSS antennas
     and cables, the ground station.
   - **The RFSoC as Scheme 4 is written is about 25 ps (14-65) (E).** Its GNSS clock bias measures the ADC's clock,
     not the DAC's. The two sides have separate LMX2594s, tile PLLs and analog paths, and an unheated SAW front end
     sits on the GNSS side. Nothing budgets these terms.
   - The pod's sampler A sits on the chirp's own edges by construction. The RFSoC gets the same property by adding a
     loopback ADC.
4. **Self-interference with the drone's ZED-F9Ps.**
   - The DAC's digital notches leave the F9P's L2 untouched even at poor isolation (S).
   - The pod needs the consigned ceramic notches to get there. Today's 6000-bit pattern alone costs L2 14.5 dB at
     poor isolation; with D-1+L2L5 it costs 0.4 dB (S).
5. **SWaP, cost and maturity.**
   - **The pod wins SWaP and cost:** about 3-4× lighter, 1.5-2× less power and half the cost (E).
   - **The RFSoC wins maturity:** it has flown, and its A&D works. The pod is a design in layout, 6-12 months from
     a science flight.

**Recommendation.**
- **Fly the RFSoC 4x2 as the primary system now**, upgraded to its best version (section 7.3), especially:
  - **for throws C and D**, the L-band and GNSS-adjacent bands with the HI line, which its digital notches serve far
    better;
  - **above 1.875 GHz**, which only it can reach.
- **Keep the pod for throws A and B** (10-1100 MHz), where it competes on the signal and wins on weight, power,
  cost and built-in thermal stability.
  - It is worth its trade-offs if the drone is weight-limited, if several cheap transmitters are wanted, or for
    EoR-band maps at 10^-4, provided board 1 confirms the duty-cycle and PLL drifts (section 7.5).
- **A hybrid is worth building on the RFSoC side:** the DAC feeding a pod-style heated analog chain (no notch parts,
  one image low-pass) with a coupler into a spare ADC.
  - Flying the RFSoC's ADCs with the pod's transmitter is not worth it: that flies both boards.

---

## 0. The two systems at their best

| | One-bit pod (best) | RFSoC 4x2 (best) |
|---|---|---|
| Waveform source | GTP lanes, 3.75 Gb/s, retimed in NB7V52M flip-flops clocked at 3.75 GHz by an LMX2572 locked to the LBE-1421 through an LTC6957 | RF-DAC, 14 bits, at 4.0 GS/s as built (RFSoC-MTS-GPSDO.md: tile-2 PLL ×8 from 500 MHz). Best: 8.0 GS/s with 2× interpolation (the board's -1 part allows 8.92 GS/s in modes 2-4, DS926; the Vivado project targets -2) |
| Pattern / sequence | 30,000 bits: alias 8 µs, 125 kHz comb, 32,000 samples at the ground's 4 GS/s. Noise-shaped notches over the L1, L2 and L5 groups (section 1.3). CHIME-aligned variants of 9,600 and 19,200 bits | Zadoff-Chu comb over the band, GNSS groups zeroed, 32,000 samples at 4 GS/s (the same 125 kHz comb). Lines placed on the target PFB's channels |
| Analog chain | Hybrid rows A-1, B-1, C-4, D-1 (+L2L5 notches), PE43711, 10 dB thin-film pad, LTC5582, all in the heated zone at 65 °C (±0.92 °C) | MABA-011118 balun (10 MHz-10 GHz, no amplifier, no filter on the board; schematic p28), then **added**: one image low-pass (LFCG-1800+ for B-D, a 400 MHz class part for A), a −20 dB coupler to a spare ADC (loopback), attenuator, pad |
| GNSS capture | Sampler A: an NB7V52M on the transmit clock; L1 group per lane; one bit, 2-bit I/Q DDC; tier (b) recording, 25 MB/s over GbE to a companion computer | Two antennas into two ADC channels (tile 224), direct RF sampling at 4 GS/s; L1, L2 and L5 groups through DDCs to int8 baseband (PCS: 20 MB/s L1, 170 MB/s tri-band an antenna) to a USB 3 SSD |
| Timing tie | The fold: the transmit bits injected 20 dB under the noise, which measures the flip-flop against the sampler to 0.04-0.07 ps in 1 s (FRONTEND.md 1.5) | **Added:** the loopback ADC records the DAC's output at the antenna port on the same ADC clock as the GNSS channels |
| Clocking fixes | (by design) PLL lock telemetry; the fold catches bit slips | LMK input forced to CLKin0 with loss-of-signal on (0x147: 0x4A → 0x0A); LMK OUT1/OUT5 SYNC to both LMX2594s; a fixed Target_Latency; PPS-tagged DAC start and ADC sample count |
| Thermal | Four heater loops, 6.5 W cap, from -0.4 to 41.6 °C air (THERMAL_LAYOUT s84) | **Added (option):** a fan loop on the SYSMON die temperature and an insulated box over the board and the analog chain |

What separates "best" from "today":
- **The pod is all design.** Rev A is in routing. The GNSS sampler is not yet in its schematic (FRONTEND.md section 5),
  and nothing has run on hardware.
- **The RFSoC has flown** (2025-07-16) with the DAC player and A&D. It has not:
  - recorded GNSS (every GNSS-SDR result is from a USRP X310, L1 only);
  - had its clocking fixes (section 2.3);
  - carried a loopback, an image filter or thermal control.

---

## 1. The transmitted signal

![spectra](../images/research/rfsoc_vs_onebit_spectra.png)

*Band D (200-1875 MHz with the L5, L2 and L1 groups notched), simulated by `rfsoc_vs_onebit.py`. (a) Everything to
8.5 GHz in 10 MHz bins, relative to each waveform's in-band mean density. Orange: the 30,000-bit pattern at the
flip-flop; dashed, after the pod's D-1+L2L5 chain. Blue: the DAC at 4 GS/s; dashed, after an LFCG-1800+; light blue,
the DAC at 8 GS/s. (b) The notches in 1 MHz bins, with the hardware floors. (c) Notch depth against line evenness for
the one-bit designs and the DAC.*

### 1.1 Spectral purity

**The models** (S):
- **The pod:** ideal bits with NB7V52M edges (35 ps, a Gaussian low-pass at 7 GHz).
- **Two hardware terms on the pod** that no pattern can design away:
  - **duty-cycle distortion (DCD):** every high bit longer (or shorter) by δ. This adds an impulse of area ±δ at
    each transition. The transition sequence has no notches, so its lines fill them;
  - **random edge jitter:** 0.2-0.8 ps rms (NB7V52M typical and maximum).
- **The DAC:**
  - a static polynomial set to DS926's distortion: HD2 = HD3 = -72 dBc at full scale, which gives IMD3 -74.5 dBc at
    -6 dBFS a tone, against the table's -74.2 at 1.9 GHz;
  - 14-bit quantization;
  - the NRZ hold;
  - a 6 GHz roll-off;
  - NSD -160 dBm/Hz (DS926 ZU4xDR Table 5: -158.2 at 32 mA to -163.5 at 6.4 mA, 1.9 GHz).

| dB relative to the in-band mean density | one-bit, 30,000 bits | 14-bit DAC, 4 GS/s | 14-bit DAC, 8 GS/s |
|---|---|---|---|
| Below the band (1-199 MHz), at the converter | **+0.6** (the noise has nowhere else to go in band D) | **-76** | -80 |
| The same after the filters | -10.6 (D-1's 200 MHz edge: 12 dB at 180 MHz, 42 dB at 160 MHz) | -76 | -79 |
| Wideband floor in the notches | DCD 1 / 2 / 3 ps: **-54 / -48 / -44**; jitter 0.2 / 0.5 / 0.8 ps: -59 / -52 / -47 | **-63** (NSD); distortion lines -75 | -63; -77 |
| First image zone, raw | 1.875-2.5 GHz: -5.6; 2.5-3.8 GHz: -13.6 (images of f at 3.75 GHz - f) | 2.125-3.8 GHz: -8.6 (images at 4 GHz - f) | 6.1-7.8 GHz: -19.8 |
| The same after the filters | 1.875-2.5 GHz: **-9.6**; 2.5-3.8 GHz: -66 | 1.875-2.5 GHz: **-22**; 2.5-3.8 GHz: -57 | 1.875-2.5 GHz: **-85**; 6-8.5 GHz: **-70** |

**What it means:**
- **Inside the band, both are deterministic combs.** The one-bit "noise" in band is only an uneven line level (1.4).
- **Outside the band,** the one-bit pattern needs its filters to do 40-60 dB of real work at each edge:
  - this is why the pod has four switched rows with steep LC edges;
  - a pattern for a narrow band (A or B) can push its noise into the unused spectrum, about 20-25 dB down, but band D
    has only 0-200 MHz to push it into.
- **The DAC needs only an image filter.**
  - **At 4 GS/s** its images begin 250 MHz above band D (4 GHz - 1.875 GHz). An LFCG-1800+ leaves them at -22 dB in
    2.1-2.5 GHz, which is the same problem the pod has at 1.875-2.0 GHz.
  - **At 8 GS/s** (2× interpolation in the RF-DAC, the data path still at 4 GS/s) the images move to 6.1-7.8 GHz. The
    same single LTCC part leaves everything outside the band at -65 dB or below.
- **The flip-flop's DCD is unpublished** (the NB7V52M's AC table gives delay, rise and fall times and jitter, not duty
  cycle). Every ps of it costs notch depth: 1 ps gives -54 dB, 3 ps gives -44 dB.

### 1.2 Flexibility

| | One-bit pod | RFSoC DAC |
|---|---|---|
| Values | ±1 only. Each line's amplitude is a by-product of the search: ripple 2.3 dB rms (today's 6000 bits) to 5.7 dB rms (30,000 bits, deep notches) | 14 bits: every line's amplitude and phase chosen, including exact zeros and per-line pre-emphasis |
| Repeating length | Any multiple of 20 bits. BRAM holds about 1.2 Mbit a lane (320 µs), so the comb can be as fine as 3.1 kHz | The player holds 32,768 samples today (65,536 bytes, the .hwh files). Larger with URAM, though A&D's own 256 KB version failed timing |
| Non-repeating | DDR3 streaming (0.47 GB/s a lane over HP ports) or a fabric modulator: possible, unbuilt | PL DDR4 streaming (8 GB/s at 4 GS/s × 2 bytes; the deep-capture DMA exists in the other direction): possible, unbuilt |
| Noise shaping | Needed: it is the only way to make notches (1.3) | Not needed |
| Sparse combs (IM-free) | Lines can be sparse, but quantization noise fills the empty bins 20-35 dB down | Lines on a sparse set where no 2f_a - f_b lands on another line. This tests the telescope receiver's own intermodulation (Jacobs row 19) directly |

Neither length is the limit in practice. A&D folds at most 32,768 samples (8.19 µs, section 4), and a non-repeating
sequence cannot be folded at all.

### 1.3 Notch depth at the GNSS bands

The one-bit search (`design_patterns()`) works in two steps:
1. **A one-bit sigma-delta modulator.** Its noise transfer function has 11 zeros spread over the three groups
   (r = 0.96, peak gain 3.8 dB), and a chirp across the band drives it at 0.45 rms.
2. **A bit-flip polish** with onebit_spectra's cost (mean 1/p over the in-band lines + w × the notch power).

**The weight w trades notch depth against line evenness** (figure 1c). The table gives the mean level over the L5,
L2 and L1 groups, relative to the in-band mean (S):

| Waveform | Notch mean (L5 / L2 / L1) | Worst notch line | Effective fraction | Line ripple |
|---|---|---|---|---|
| Today's 6,000 bits (pattern_notch_check.py, groups notched) | -15.8 (-15.2 / -16.4 / -15.9) | -2.9 | 0.63 | 2.3 dB rms |
| 30,000 bits, polished, w 30 | -20.0 | -10.9 | 0.54 | 3.5 |
| 30,000 bits, w 300 | -23.8 | -15.6 | 0.27 | 5.1 |
| 30,000 bits, w 3000 | -30.6 (-31.4 / -29.4 / -31.1) | -17.4 | 0.16 | 5.7 |
| 30,000 bits, sigma-delta unpolished | -35.2 | -17.6 | 0.10 | 5.9 |
| **14-bit DAC, 4 GS/s** | **-75 in lines; -63 with NSD** | -67 | **0.95** | 1.0 |
| 14-bit DAC, 8 GS/s | -77; -63 with NSD | -70 | 1.00 | 0.25 |

- **"Effective fraction"** is the harmonic mean of the line powers over their mean (onebit_spectra.metrics). It sets
  the average noise on the measured transfer function: 0.16 costs 8 dB against a flat comb.
- **Each 10 dB of one-bit notch depth costs about 4-5 dB of SNR on every line** (from w 30 to the unpolished
  modulator: 15 dB deeper, 7 dB of SNR). These are first-pass searches. A better optimiser may move the curve, but not
  past the DCD floor of -44 to -54 dB.
- **Notch sharpness.**
  - **The DAC:** the notch edge is one 125 kHz bin, with no transition band, so nothing between the GNSS groups is
    lost. The 1197-1257 MHz notch can sit 6 MHz from the 1191 MHz L5 edge, and the HI line at 1420 MHz is untouched.
  - **The pod:** its pattern notches need a few MHz of transition. Its analog notches (N016MD9S, B8666) have skirts
    hundreds of MHz wide: with L2/L5 notched, 1100-1300 MHz is lost and 1270 MHz is down 13-15 dB
    (integrated_filters 4).
- **The DAC's own limits, not modelled:**
  - its clock's phase noise mixing the strong in-band lines into the notch. An LMX2594-class floor near
    -150 dBc/Hz at 4 GHz, scaled to 1.5 GHz, gives about -67 dB: the same order as the NSD (E);
  - dynamic (frequency-dependent) nonlinearity;
  - the output's even-order products at the balun.

  Measure the notch on a spectrum analyzer (section 8).

### 1.4 Flatness, and how well the spectrum is known

**Absolute flatness does not matter** (Jacobs 2.4): a spectrum that is fixed over a map divides out. What matters is
how well the spectrum is known, and how stable it is.

- **The one-bit pattern's line powers are known exactly from the bits, but the waveform is set by its edges:**
  - the DCD and the rise/fall asymmetry change every line by a pattern-dependent amount (per 0.1 ps of DCD,
    2×10^-4 dB a line in A to 1.8×10^-3 dB in C; Jacobs row 4);
  - the uneven lines cost SNR: the weakest line of the deep-notch pattern is 28 dB under the mean.
- **The DAC's lines are flat to 1.0 dB rms at 4 GS/s** (the sinc droop, which the RF-DAC's inverse-sinc filter
  corrects to ±0.05 dB to 89 % of Nyquist, PG269) and 0.25 dB at 8 GS/s.
  - Its error terms are the distortion (-70 to -75 dBc, landing on comb lines because the signal is periodic) and its
    drift, which is unpublished.
  - It is also the one place the RFSoC has an analog unknown at the jack that the pod lacks: no data sheet gives the
    RF-DAC's output power or delay against temperature.
- **Both need the per-line lab calibration of Jacobs P1**, with the pattern or chirp, the attenuator state, the cable
  and the cover that will fly. A swept-CW VNA calibration misses the pattern-dependent terms of the one-bit waveform,
  and the distortion terms of the DAC.

**Verdict:** the DAC is better known a priori and 2-8 dB better per line. Calibrated, both are known to the lab's
measurement accuracy. The one-bit DCD drift and the DAC's distortion drift are the two unmeasured, white-in-delay
terms.

### 1.5 Band coverage, 10 MHz to 1.875 GHz, and the filters each needs

| | One-bit pod | RFSoC 4x2 DAC |
|---|---|---|
| Top | 1.875 GHz, the Nyquist of 3.75 Gb/s (the GTP's -1 limit). 1.875-2.0 GHz is the image of 1.75-1.875 | 4.0 GHz at 8 GS/s, about 4.4 GHz at 8.92 GS/s; DS926 bandwidth 6 GHz. Covers DSA-2000 to 2 GHz and Parkes UWL to 4 GHz |
| Bottom | 10 MHz (throw A's chain, soft: 1-4 dB down at 8-9 MHz); ETC1-1-13 balun from 4.5 MHz | The MABA-011118 is rated from 10 MHz. The ADC side's measured corner is near 2 MHz (balun plus AC coupling), costing 0.2 dB at 10 MHz (M, RFSoC-MTS-GPSDO.md). 10-30 MHz sits on the balun's corner, where loss and phase slope move most with temperature (E) |
| Filters needed | Four switched rows. Each confines the pattern's noise (40-60 dB at its edges) and its images. C and D need consigned GNSS notch parts | One image low-pass per band family: LFCG-1800+ for B-D (0.56 dB mean loss, -0.73 dB at 1.5 GHz, vendor .s2p), a 400 MHz class part for A, both JLCPCB stock. No notch parts, no steep high-pass edges. A 2-way switch, or a fixed part per flight |
| The HI line in C and D | -4.4 dB with 0.34 dB of tilt (C-4) or 0.67 dB (D-1), from the notch parts' skirts | Flat; the digital notch is one line wide |

**Verdict.**
- In 10 MHz-1.875 GHz, both cover every throw. The RFSoC needs one low-pass and no notch parts; the pod needs its
  four rows.
- Above 1.875 GHz only the RFSoC exists.
- At 10-30 MHz both depend on a balun near its corner, and both should be calibrated there.

### 1.6 Output power

| | One-bit pod | RFSoC DAC |
|---|---|---|
| At the converter | -0.3 dBm from each flip-flop (FRONTEND.md 3.3), 75-87 % of it in band | Full-scale sine about +1 dBm at 20 mA through the balun (E; DS926 allows -18.5 to +6.5 dBm). The band-D chirp's PAPR is 6.7 dB, so -4.6 dBm in band (S) |
| At the jack, 10 dB pad, 0 dB attenuation | -15.8 (A), -16.9 (D) to -19 dBm (C) (README) | about -15.6 dBm with an LFCG-1800+ (S/E), and about -10 dBm at 32 mA |
| Per-line SNR at the AUT | about 75 dB on axis per 10 ms (Jacobs row 20), less 2-8 dB for uneven lines | the same level, no evenness penalty |

**Verdict:** a tie. Both are 20-30 dB more than a map needs. The calibration plan attenuates by that much anyway, to
keep the telescope's receiver linear and to protect GNSS.

---

## 2. Lab-to-flight stability

![stability](../images/research/rfsoc_vs_onebit_stability.png)

### 2.1 The pod (S/B)

- **The figures.** The whole chain, lab to flight, at 1.5 GHz: 0.03 dB and 1.4° RSS; 0.05 dB and 3° summed
  (README, sim/consigned_parts/README.md, scaled to s84's ±0.92 °C).
- **What sets them:** the NB7V52M's swing bound (0.0255 dB), and the LMX2572's and NB7V52M's unpublished delay
  drifts.
- **The passive path alone:** ±0.015 dB and ±0.15°.
- **In Jacobs's 100-500 ns window** its change is 17-4000× under the 10^-4 line (JACOBS row 2).
- **For timing,** sampler A makes the clock-chain terms common, which leaves 1-2 ps (FRONTEND.md 1.4).

### 2.2 The RFSoC 4x2 unheated (E)

**The temperature swing.**
- **Measured:** the PS die read 47.7 → 49.1 °C over the 8.5 h sky day, under a tent (M). Nothing in the GPSDO-pair
  phase tracked it (M).
- **No in-flight temperatures exist.** For lab (25 °C, still air, about 50 °C die) against flight (0-40 °C air, prop
  wash), the estimate here is ±20 °C at the die and ±15 °C on the board (E).

The terms, phase at 1.5 GHz (1 ps = 0.54°) and magnitude:

| Term | Coefficient (basis) | Phase, ps (low / mid / high) | Magnitude, dB |
|---|---|---|---|
| LMX2594 on the DAC side, REF to output | +2.5 ps/°C (P: TI, the sibling figure consigned_parts uses for the LMX2572) | 25 / 37.5 / 62 | |
| LMK04828, its 160 MHz VCXO and distribution | 0.5-2 ps/°C (E; unpublished) | 5 / 15 / 50 | |
| RF-DAC tile PLL and clock tree | 0.25-1 ps/°C (E; unpublished) | 2.5 / 10 / 30 | |
| RF-DAC output stage | 0.05-0.3 ps/°C (E) | 0.5 / 3 / 9 | |
| RF-DAC full-scale current | 0.002-0.01 dB/°C (E; DS926 gives none) | | 0.02 / 0.08 / 0.30 |
| MABA-011118 balun | 0.05-0.15 ps/°C, 0.001-0.003 dB/°C (E; as the pod assumes for its balun) | 0.5 / 1.5 / 3.8 | 0.01 / 0.03 / 0.08 |
| LFCG-1800+ low-pass, unheated | **-0.034°/°C at 1.5 GHz, 0.0032 dB/°C worst in band (P: Mini-Circuits' -55/+25/+125 °C files)** | 0.6 / 0.9 / 1.6 | 0.03 / 0.05 / 0.08 |
| SMA and cable | as the pod's jack | 0.4 / 0.6 / 0.9 | 0.002 |
| **RSS** | | **26 / 42 / 86 ps = 14 / 22 / 46°** | **0.04 / 0.10 / 0.32 dB** |

- **The phase.** Most of it is pure delay, common to the band. Jacobs's window sees almost none of it, as for the
  pod's 1-3°. But it changes with the drone's thermal state through a flight: over a map it becomes a
  position-dependent error unless it is measured.
- **The magnitude.** The DAC's current is the largest unknown; nothing publishes it.

### 2.3 Calibration, MTS and the clock chain across power cycles

- **MTS makes the digital latency deterministic** ("reproducibly, from one power-up to the next",
  RFSoC-MTS-GPSDO.md). It does not track analog delay against temperature.
- **As configured today, not even the integer-sample offset is fixed:**
  - `Target_Latency = -1` ("measure it and pick one"): each run may settle on a different target;
  - the DACs and ADCs are synced in separate calls;
  - the LMK's SYNC outputs to the LMXs (OUT1/OUT5) are off, so "every reload puts the LMX dividers at a fresh
    arbitrary phase";
  - "MTS Alignment is not stable - please power-cycle board" does happen.

  One sample at 4 GS/s is 250 ps, which is 135° at 1.5 GHz.
- **No measurement exists** of DAC-to-ADC latency repeatability, of DAC-to-ADC delay against temperature, or of
  two-board alignment.
- **The fix is known:** SYNC on, an explicit Target_Latency, and the measured latencies logged at each boot.
- **The pod's equivalent ambiguity** is the GTP word phase (five MMCM phases) and whole-bit offsets (266.67 ps). The
  fold measures the bit that left the flip-flop continuously, so neither matters (FRONTEND.md 1.2).
- **RFDC calibration.**
  - The RF-DAC's output current (VOP) and inverse sinc are set once; PG269 describes no background calibration on it
    like the ADC's (E).
  - The RF-ADC's background calibrations (offset, gain, time skew) adapt to the signal. On the drone's loopback and
    GNSS channels, and on the ground's A&D channels receiving a sample-locked periodic comb, they are a slow, unlogged
    variable. PG269's `XRFdc_SetCalFreeze` freezes them; freeze them after warm-up and log the state (E: no
    measurement of the effect exists).
- **The flight of 2025-07-16 shows what an unverified clock costs:**
  - the drone-ground correlation lag walked 716 ns in 239 s: about 3 ns/s, varying from 0.15 to 1.4 m/s of
    apparent range rate;
  - a linear fit over 100-200 s leaves residuals up to 26 m (87 ns) outside that window (M, read from
    `correlation_shift_vs_time_and_height_after_fit.png`).
  - **The cause is the LMK04828 configuration, not the GPSDOs.** Two locked LBE-1421s drift -3.4 ns/h against each
    other (M, sky day), 1000× less. The stock LMK file leaves input selection on auto with loss-of-signal off, and
    drone_run selects CLKin0 before `mtsOverlay()` resets it (REVIEW finding SQ-01). PLL1 read back unlocked, in
    holdover, with no reference connected.
  - The pod's LMX2572 has no holdover mode to fall into, and reports its lock in telemetry.

### 2.4 What heating or enclosing an RFSoC would buy (E)

The RFSoC dissipates more than 20 W, so it is its own heater. The design problem is to hold it steady, not to warm it.

**What to regulate:**
- **The die:** a fan loop on the SYSMON temperature, holding about ±1-2 °C.
- **The board and the analog chain:** an insulated box with a regulated vent, ±2 °C.
- **The set point** must clear the hottest day: box air at about 55-60 °C for 40 °C air, which puts the die near
  80-85 °C, inside the -E grade's 100 °C limit.

**What it buys:**
- **The terms in 2.2 scaled to ±2 °C:** 5.5 ps (3.0°) and 0.011 dB, about 7-9× better than unheated.
- **Against the pod,** that is about as good in magnitude and twice as bad in phase.

**What it costs:** about 150-300 g, a box around a 200 × 180 mm board with a heat sink, and a hot-day ceiling (E).

**A cheaper route:**
- Heat only the analog chain (filter, coupler, attenuator, pad) in a pod-sized zone.
- Measure everything upstream with the loopback ADC. The phase is then known to 1-4 ps in flight.
- The magnitude is only as stable as the loopback ADC's gain. That is unpublished, and probably as large as the
  DAC's own drift (E), so it still needs the die held.

**Either way,** Jacobs P2 applies to both systems: a hover over a reference at the start, middle and end of each
flight. Neither 0.01-0.03 dB nor 1-3° is good enough to stitch flights at 10^-3-10^-4.

---

## 3. Timing against GNSS time

### 3.1 What each GNSS clock bias measures

**The pod (sampler A).**
- **The GNSS sampler is a flip-flop beside the transmit flip-flop,** clocked from the same ADCLK944 fanout.
- **What cancels:** the GPSDO, the squarer, the PLL and the fanout are common.
- **What remains** is the transmit flip-flop's clock-to-Q against the sampler's aperture, bounded at 3.8 ps. The fold
  measures it to 0.04-0.07 ps in 1 s (S).
- **After the launch,** the transmit chain adds about 1 ps, and the GNSS front end, being in the zone, 1.4 ps.

**The RFSoC 4x2, Scheme 4 as written.** It relies on "every ADC and DAC tile is driven by the same LMK04828 output"
(PCS:191). The schematic disagrees:
- **Separate synthesizers:** one LMX2594 drives `ADC_224/226_REFCLK` (p17) and a second drives `DAC_228/230_REFCLK`
  (p18).
- **Separate tile PLLs:** in the MTS build each side's tile-2 PLL multiplies its own LMX's 500 MHz by 8.
- **Not common:**
  - the two LMX2594s (2.5 ps/°C each, partly correlated);
  - the two tile PLLs and the on-die clock trees;
  - the DAC's output stage against the ADC's track-and-hold;
  - the transmit chain after the SMA against the GNSS front end.
- **PCS assigns these no term,** and MTS gives no analog guarantee for them.
- **The estimate:** 5-45 ps of non-common drift over a flight (E), plus a per-boot integer-sample offset with today's
  settings.
- **So with Scheme 4 as written, the ADC's GNSS clock bias measures the ADC's clock, not the DAC's.**

**The RFSoC, best version.**
- **The loopback.** A -20 dB coupler at the end of the transmit chain feeds a spare ADC on the same clock as the GNSS
  channels. That ADC records the chirp that actually leaves, against the same sample clock the GNSS solution
  measures.
- **The residual** is the loopback ADC channel against the GNSS ADC channel, plus the coupler and cable:
  - measured cross-tile ADC nulls are 0.9 ps rms across captures and 1.1 ps rms over 60 min (M);
  - a DAC→ADC loopback at 490 MHz gave 0.4-2.0 ps channel to channel over 328 µs (M);
  - over a 20 °C swing that is estimated at 1-4 ps (E).
- **What this matches:** sampler A plus the fold, and it observes after the filters, where the pod's fold sees the
  flip-flop.
- **A second gain: the GNSS front end can be calibrated in flight.** Through a wideband (LTCC) front end, the RFSoC's
  linear ADC sees the drone's own comb lines beside the GNSS bands, so the front end's delay drift can be fitted in flight. The pod's one-bit sampler
  cannot do that, which is why the pod's SAWs must sit in the heated zone.

### 3.2 The GNSS capture itself

| | Pod, sampler A | RFSoC ADC |
|---|---|---|
| Quantization loss | 0.56-0.64 dB (one bit, 40× oversampled) + 0.44-0.50 dB (2-bit output) | 0.003 dB at int8 (PCS) |
| C/N0, GPS L1 C/A zenith / 15° | 47.7 / 41.7 dB-Hz (GATEWARE 5.2, S) | about 48.8 / 42.8 dB-Hz (the same front end less 1.1 dB, S) |
| Bands | L1 group per lane (tri-band in rev B, through a shared limiter) | L1, L2 and L5 at once (all in the first Nyquist zone at 4 GS/s). Each ADC has one hard DDC (dec ≤ 40), so three bands from one antenna need a wide DDC (dec 4, 1 GS/s) and fabric DDCs |
| Interference | None tolerated: the interference must stay 10 dB under the noise at the sampler, or be periodic and cancelled | 14 bits: the drone's own comb can be subtracted linearly (it is known exactly) and other interferers notched |
| Storage | 25 MB/s over GbE to a companion computer (the Brain-1 image has one core, no CMA, SD at 25 MB/s) | 20 MB/s (L1) to 170 MB/s (tri-band) an antenna to a USB 3 SSD (250-400 MB/s) |
| Demonstrated | nothing | GNSS-SDR on X310 recordings: 39-46 dB-Hz, zero-baseline clock differences of 1-17 ps rms (M, one clock, co-located). No RFSoC recording yet |

**Verdict.** The RFSoC captures GNSS better on every row, but none of it moves the timing result:
- **The thermal term** is under 1 ps either way; the one bit adds 14 % to it.
- **Dual frequency** cuts carrier multipath by about √2 (3 → 2.1 ps) and speeds ambiguity fixing.

### 3.3 The budgets against RTK and Jacobs

![timing](../images/research/rfsoc_vs_onebit_timing.png)

*1 σ, ps, drone chirp clock minus ground ADC clock, smoothed over 10-100 s.*
- *Orange: FRONTEND.md 4.2 for the pod (S).*
- *Light blue: the RFSoC as Scheme 4 is written (E). Its three board terms carry ranges: non-common clock 5-45 ps, a
  SAW-filtered L1 front end unheated 5-45 ps (one SAW to four), transmit chain 2-10 ps.*
- *Blue: the RFSoC with a loopback ADC, a low-delay front end calibrated in flight and dual-frequency multipath (E).*

| | RSS | Worst-case sum | 22.5° rule passes up to | Basis |
|---|---|---|---|---|
| Pod, sampler A | **11.8 ps** | 30 ps | 1.875 GHz (8°) | S, FRONTEND.md 4.2 |
| RFSoC, Scheme 4 as written | **24.7 ps** (14-65) | 62 ps | about 2.5 GHz at 25 ps; 0.96 GHz at 65 ps | E |
| RFSoC, best version | **11.7 ps** | 31 ps | 1.875 GHz | E |

- **What the NF2FF sees.** The RTK error enters as (e - u)·dr, not dr (FRONTEND.md 4.3, GATEWARE 5.3): 15-25 ps
  for 1 cm horizontal and 2 cm vertical. That makes 19-28 ps total for either best version, against 33-67 ps for the
  position alone.
- **Against Jacobs.** Both best versions pass the paper's 22.5° rule across all four throws: 12 ps against the 417 ps
  it allows at 150 MHz (35×) and the 44 ps at 1420 MHz (3.7×).
  - Neither reaches the per-sample 3×10^-4: that must come from averaging, differencing and array self-calibration.
  - **Timing below RTK buys nothing until position improves** (Jacobs H5), so the systems tie here.
- **The terms the two share dominate both budgets:**
  - troposphere 8 ps (it must be modelled with altitude; PCS never mentions it);
  - GNSS antenna LNA 5 ps and cable 3.4 ps (both assumed; measure them);
  - ground station 4 ps.

---

## 4. The telescope side

### 4.1 AccumulateAndDump

> **2026-11-23, Jason:** "AccumulateAndDump limits the pod's patterns, but AccumulateAndDump can be updated." The
> 32,768-sample limit below is today's build, not a constraint on either system.
> - **What sets it:** the 128 KB memory, and timing. The single-cycle read-add-write already fails timing at
>   128 KB.
> - **The change:** pipeline the read-add-write, parameterise the depth, use URAM.
> - **What it buys:** 2^17 samples (32.8 µs) per channel takes about 40 % of the ZU48DR's URAM for dual-pol; 2^18
>   fits too.
> - **Where it's planned:** ~/DroneSDR/sequence_notebooks/TODO.md, item T7.
>
> Today's 32,768 already meets the Jacobs minimum (8 µs for a dual-pol pair), with no margin.

**The firmware**, from `AccumulateAndDump.v` (exp16c) and the built .hwh files:
- **Data:** 4 GS/s real, 16 int16 a clock at 250 MHz, accumulated in int32.
- **Memory:** 131,072 bytes (`MEM_SIZE_BYTES`), so a period may be at most 32,768 samples (8.19 µs).
- **Period:** `samples_in_window` must be a multiple of 16 samples. It need not be a power of two.
- **Overflow:** none for int16 inputs up to 65,536 accumulations (0.54 s at the longest period).
- **Start:** a GPIO trigger. **No PPS alignment** (a TODO in the Verilog and in drone_run).

**What fits.** At 4 GS/s a pod pattern of N bits lasts 16N/15 samples. So N must be a multiple of 15 for A&D, and of
20 for the GTP's words: a multiple of 60, at most 30,720 bits.

| N bits | Samples at 4 GS/s | Comb | Alias | A&D | Note |
|---|---|---|---|---|---|
| 6,000 | 6,400 | 625 kHz | 1.6 µs | ✓ | today's; drone_run's default window |
| 9,600 | 10,240 | 390.625 kHz | 2.56 µs | ✓ | CHIME: one line a channel |
| 15,000 | 16,000 | 250 kHz | 4.0 µs | ✓ | Jacobs H1's minimum, one polarisation |
| 19,200 | 20,480 | 195.3 kHz | 5.12 µs | ✓ | CHIME: two lines a channel |
| **30,000** | **32,000** | **125 kHz** | **8.0 µs** | ✓ | Jacobs H1 for a dual-pol pair; this study's patterns |
| 30,720 | 32,768 | 122.07 kHz | 8.19 µs | ✓ | the A&D maximum; the GRCon25 flight's comb |
| 60,000 | 64,000 | 62.5 kHz | 16 µs | ✗ | needs a larger A&D |

**What A&D asks of each transmitter:**
- **The DAC** plays at the A&D's own rate, so any multiple of 16 samples up to 32,768 matches by construction.
- **The pod** has to respect the 15:16 ratio of 3.75 Gb/s to 4 GS/s. Both are locked to GPSDOs, so the ratio is exact.
- **The length limit is the same for both:** longer than 8.19 µs needs a larger A&D (URAM, or a fold after a DDC).
- **Coherence within a dump is the same for both:**
  - the GPSDO pair holds 0.09-0.15 ps rms within 3-10 ms dumps (M);
  - drone motion is the limit: 5 m/s of range rate is 83 ps in a 5 ms dump, 45° at 1.5 GHz. Keep dumps at about
    1 ms at speed, or compensate the motion;
  - the GRCon25 flight's 81.92 ms dumps were safe only because the drone was near the antennas; at its 3 ns/s clock
    drift they smeared 117° at 1.2 GHz.

**Images at the ground ADC: a difference in kind.** The 4 GS/s ADC folds everything above 2 GHz back into 0-2 GHz.
- **The DAC at 4 GS/s:** the image of line f sits at 4 GHz - f and folds back onto f itself. It adds coherently to
  the wanted line, with a different path response: an error in H at that line.
- **The pod:** the image of f sits at 3.75 GHz - f and folds to f + 250 MHz, onto a different comb line. It adds a
  white, per-line error instead.
- **Both need their image rejection** (-57 to -66 dB in 2.5-3.8 GHz after the filters above) plus the ground
  receiver's anti-alias filter (Jacobs P8).
- **The DAC at 8 GS/s** puts its images where the LFCG-1800+ removes them to -70 dB.

### 4.2 The telescope's own correlator

**One line per channel, or a known number.** With lines on channel centres there is no scalloping and no line
straddles two channels. CHIME's 390.625 kHz channels, for example, take:
- the pod: 9,600 or 19,200 bits;
- the DAC: 10,240 or 20,480 samples at 4 GS/s.

**Holding the alignment.** Both are locked to GPSDOs and the observatory to its maser or GPS, so the lines stay
centred: 10^-11 is 15 mHz at 1.5 GHz.

**What only the DAC can do:**
- leave the channels it does not use empty, or skip RFI-occupied channels exactly;
- set the per-channel power to the AUT's linearity;
- place a sparse comb whose third-order products fall between lines (1.2). It then measures the receiver's own
  intermodulation, which otherwise lands on comb lines (Jacobs row 19).

**For the pod:**
- every empty bin carries quantization noise 20-35 dB down;
- the comb is fixed at 3.75 GHz / N, unless the LMX2572 and the GTP reference are retuned.

**Verdict.** Either can feed A&D or a PFB correlator. The DAC places lines and powers exactly; the pod only places
lines.

---

## 5. Self-interference with the drone's GNSS, and isolation

**The method** is FRONTEND.md 3.2's:
- PSD at the jack in each group = in-band PSD + notch level;
- C/N0 loss = 10 log(1 + I/N), with N0 = -171.5 dBm/Hz at the antenna element;
- isolation 32 / 55 / 80 dB (poor / typical / good, FRONTEND.md 3.1);
- in-band PSD at the jack: the pod -108.8 dBm/Hz (band D, -16.9 dBm), the DAC -107.5 dBm/Hz (S).

| Band D waveform and filter | L5 | **L2 group (the F9P's second band)** | L1 group |
|---|---|---|---|
| Pod, today's 6,000 bits, the pattern alone (no filter) | 15.7 / 0.72 / 0 | **14.5 / 0.56 / 0** | 15.0 / 0.62 / 0 |
| Pod, 30,000 bits (w 3000), the pattern alone | 2.7 / 0.02 / 0 | 3.7 / 0.03 / 0 | 2.8 / 0.02 / 0 |
| Pod, 6,000 bits + D-1+L2L5 | 0.23 / 0 / 0 | **0.40** / 0 / 0 | 0.09 / 0 / 0 |
| Pod, 30,000 bits + D-1+L2L5 | 0.004 / 0 / 0 | 0.03 / 0 / 0 | 0.001 / 0 / 0 |
| **DAC, digital notch + LFCG-1800+** | **0 / 0 / 0** | **0 / 0 / 0** | **0 / 0 / 0** |

*C/N0 loss in dB at poor / typical / good isolation (S).*

**Reading the table.**
- **The DAC needs no isolation engineering and no notch parts** for the F9Ps. The DAC's noise floor at -63 dB sets
  its notch level; even poor isolation leaves the notch levels 30 dB under N0.
- **The pod meets the same target** only with its consigned ceramic notches, or with deep-notch patterns at a cost
  in line SNR. Poor isolation then still costs a few dB.
- **The 30,000-bit patterns relax the pod's need for notch parts:** typical isolation then costs under 0.03 dB.
  That makes "pattern notches only, measure the isolation" a credible rev-A plan for C and D, if the isolation
  measurement comes out typical or better.

**Interference into each system's own GNSS capture.**
- **The pod's sampler** sees the transmitter through its L1-group SAWs (L1 is 53-89 dB under the band's level), and
  on the board through 43-59 dB (FRONTEND.md 3.3). It can only cancel a periodic leak.
- **The RFSoC's ADC** is linear: the drone's comb, known to the sample, can be subtracted. Two risks remain:
  - its gain must be planned so that the comb plus GNSS noise stays under full scale (+1 dBm) with a 10 dB crest
    factor;
  - its own electronics: two DDR4-2400 banks clock at 1.2 GHz, beside L2 and E5b, and the board is 200 × 180 mm with
    a fan. This is not quantified (E).
- **The pod's matching risk** is the Brain-1's DDR3: its third harmonic falls at 1600 MHz, in GLONASS G1 (GATEWARE
  risk 7).

**Isolation on the drone is the same physics for both** (FRONTEND.md 3.1, 32-80 dB). The DAC's notches make the
answer matter far less. **Measure it on the airframe in either case.**

---

## 6. Size, weight, power, cost, heat, vibration, complexity

| | Pod system (best) | RFSoC 4x2 system (best) |
|---|---|---|
| Boards | Brain-1 (115 × 75 mm, 60 g) + pod (T, 80 × 123 mm) + printed cover | 200 × 180 mm board with heat sink and fan (Radian FA40) |
| Mass of the payload electronics | about 0.3-0.35 kg with GPSDO, companion computer, cables, plate (E) | the RFSoC payload was 1066 g in the eCalc notes (via docs/study/TRANSMITTER_DESIGN_VS_RFSOC.md; not itemised, so the 3-4× ratio is soft until it is weighed); add 0.15-0.3 kg for an enclosure (E) |
| Power | Brain-1 about 5 W; pod 2-9 W (heater 1.2-6.5 W); GNSS front ends 0.75 W; GPSDO 1.25 W; companion computer 5-8 W: **15-24 W** (E) | "more than 20 W" in the device (RM); 12 V, 10.7-13.3 V input; with GPSDO, LNAs and SSD **about 28-40 W** (E; never measured: read its power monitors) |
| Flight time, Tarot X6, 16 Ah | about 20 min (interpolated, E) | 17.3 min (eCalc notes) |
| Cost of what flies | pod $680-710 assembled + Brain-1 about $450 + LBE-1421 $294 + companion: **about $1,500** | 4x2 $2,149-2,499 (academic) + LBE-1421 + filters, coupler, LNAs, box: **about $3,000** |
| Heat | Regulates itself: -0.4 to 41.6 °C air with the cover. Beyond 41.6 °C the zone drifts above its set point. Hardware cut-off at 85 °C | Needs its fan. An over-temperature LED resets the device. A hot, still day on the ground before take-off is its worst case (E) |
| Vibration | Small, light, stiff 4-layer board, two M3 at each end. No VCXO between the GPSDO and the LMX2572. The SYZYGY QTH/QSH connector carries the GHz lanes: check it under vibration | Large board, heat sink and fan mass. The LMK's 160 MHz VCXO adds microphonics: 0.5-5 ps per 1 ms dump at 0.5-5 g with 10^-9/g (Jason's model, S), partly suppressed by PLL1. The GPSDO's own g-sensitivity is common to both |
| Gateware | dctx (written, testbenches pass); the GNSS DDC (RTL bit-exact against the model, timing met); tier (b) recorder, 6-10 weeks | the MTS overlay, DAC player and A&D: working and flown. GNSS: the hard DDC exists; fabric DDCs, recorder and loopback to add, about 4-8 weeks (E) |
| Software | custom: Brain-1 stock image limits (one core, no CMA, no USB serial); companion computer | PYNQ and the RFDC drivers; known bugs to fix (SQ-01 to SQ-05: clock selection, scatter-gather) |
| Maturity | rev A in routing; nothing on hardware; consigned parts 2-5 weeks; bring-up and board-1 measurements | flown on 2025-07-16; polarisation tracked cos²(yaw); clock drift and dropped sequence numbers seen |


---

## 7. Scorecard and recommendation

### 7.1 Who wins each axis, and by how much

| Axis | Winner | By | Conf. |
|---|---|---|---|
| Noise outside the band | RFSoC | 40-60 dB at the converter; the pod's filters close most of it | S |
| Waveform flexibility | RFSoC | per-line amplitude and phase, sparse combs | - |
| GNSS notch depth, waveform | RFSoC | -63 dB against -16 (today) / -20 to -35 (30k bits) / floor -44 to -54 | S/E |
| Notch parts and the HI line | RFSoC | no parts; the HI line flat; 1100-1300 MHz kept | S |
| Line evenness | RFSoC | 2-8 dB of SNR on every line | S |
| Coverage | RFSoC above 1.875 GHz; tie below | | P |
| Level at the jack | tie | 0-6 dB | S/E |
| Lab to flight, magnitude | pod | 3× against unheated (0.03 vs 0.10 dB); tie if the RFSoC is regulated | S/E |
| Lab to flight, phase | pod | 15× against unheated (1.4 vs 22°); tie with a loopback ADC | S/E |
| GNSS clock = chirp edges | pod by construction | tie once the RFSoC has a loopback | E |
| GNSS capture | RFSoC | +1.1 dB C/N0, tri-band, linear; < 1 ps of timing | S |
| Timing budget | tie | 12 ps RSS each, best versions; the RFSoC as written is about 25 ps | S/E |
| Self-interference into the F9Ps | RFSoC | the notch parts, and the isolation dependence | S |
| Mass, power, cost | pod | 3-4×, 1.5-2×, 2× | E |
| Heat, vibration | pod | no fan, regulated zone, no VCXO | E |
| Maturity | RFSoC | 6-12 months | M/E |

### 7.2 Which to pursue for which bands and telescopes

| Throw | Instruments | Recommendation | Why |
|---|---|---|---|
| A, 10-350 MHz | EDGES, MIST, REACH, HERA, OVRO-LWA, ALBATROS (above 10 MHz) | **either; the pod if it is built** | GNSS is far out of band, the pattern's noise is filtered, and the 10^-4 EoR level favours a heated zone (passive path 900× under, DCD limit 0.9 ps, the loosest). The RFSoC needs only a 400 MHz low-pass to do it now |
| B, 200-1100 MHz | CHIME, CHORD, HIRAX, PUMA | **either**; the RFSoC now | The pod needs its noise steered off 1164-1257 MHz and B-1's weak 1.1-1.3 GHz edge. The RFSoC flew 600-1200 MHz |
| C, 900-1875 MHz | DSA-110, FAST, MeerKAT L, ASKAP, VLA L | **RFSoC** | Digital GNSS notches with a flat HI line and nothing lost at 1100-1300 MHz; no consigned notch parts; linear GNSS capture beside the transmitter |
| D, 200-1875 MHz | DSA-2000, Parkes UWL (to 1.875 GHz) | **RFSoC** | The same, and the pod's notch parts are the price of D |
| Above 1.875 GHz | DSA-2000 to 2 GHz, Parkes UWL to 4 GHz | **RFSoC only** | The pod stops at 1.875 GHz |

### 7.3 The RFSoC's best version: what to add, in order

1. **Clocking** (days):
   - force CLKin0 with loss-of-signal on, and check `PLL1=LOCKED holdover=False` before every recording (the
     "MMCM: LOCKED" message prints with no reference at all);
   - LMK SYNC to both LMX2594s, an explicit Target_Latency, and the latencies logged at each boot.

   This removes the flight's 3 ns/s.
2. **A loopback:** a -20 dB coupler at the end of the transmit chain into a spare ADC (days of hardware, weeks of
   gateware). It ties the DAC's output to the GNSS clock to 1-4 ps (E).
3. **GNSS recording** on two ADC channels (tile 224):
   - L1 first, then tri-band with a wide DDC and fabric DDCs;
   - a low-delay LTCC front end (no SAWs, or SAWs in a regulated box).

   PCS's own pass test applies: Δt against the 10 MHz truth under 30 ps over 30 minutes.
4. **The waveform:** GNSS groups zeroed digitally, lines on the target PFB's channels, the DAC at 8 GS/s with 2×
   interpolation, and one LFCG-1800+ (or a 400 MHz part for A).
5. **Thermal:** first the analog chain in a small heated zone (the pod's idea, minus its notch parts and LC rows); then,
   if magnitude matters, the die regulated by the fan loop and a box.
6. **PPS:** a PPS-tagged DAC start and ADC sample counter, and the same at the ground's A&D.

### 7.4 Hybrids

| Hybrid | Verdict |
|---|---|
| **RFSoC DAC + a pod-style heated analog chain** (low-pass, coupler, attenuator, pad, detector in a 65 °C zone) | **Yes.** It gives the RFSoC the pod's passive-path stability with a simpler chain: no notch parts, no LC rows. With the loopback it closes the phase gap. A small board: the pod's heater, sensor and pMCU design, re-used |
| RFSoC ADCs for GNSS + the pod's transmitter, on one drone | **No.** It flies both boards, all the mass, and the RFSoC's ADC clock is not the pod's edges. That would need the pod's output looped into an RFSoC ADC, and then the DAC could simply be used |
| The pod's transmitter + a multi-bit GNSS front-end chip (MAX2771 class) | **No.** It loses sampler A's same-edges property (TRANSMITTER_DESIGN_VS_RFSOC.md scheme B), for 1 dB of C/N0 that does not move the timing |
| Ground reference antenna on the ground RFSoC (TRANSMITTER_DESIGN_VS_RFSOC.md scheme A) | **Yes, for both.** The drone's clock and its transmitter drifts cancel in the telescope/reference ratio wherever the reference sees the drone |
| The pod's injection fold, used as a one-bit self-VNA (a tap after the filters into the sampler, folded) | **A possible pod upgrade (E).** Folding a noise-dithered one-bit sampler is linear for small signals, so a post-filter tap would measure the transmitted per-line spectrum in flight. Its SNR is about 30 dB a line in 1 s (-20 dB injection, 2/π one-bit gain, 125,000 periods folded), and about 58 dB over 10 minutes: about 0.07° and 0.01 dB. It would give the pod the RFSoC loopback's knowledge as well as its own stability. The tap competes with GNSS at 0.04 dB; study before rev B |

### 7.5 What would make the one-bit scheme worth its trade-offs

1. **A weight- or power-limited airframe.** A 0.3 kg payload against 1.1 kg can mean a smaller drone class or about
   15 % more endurance. Jacobs's CHIME-scale map needs about 7 hours of flying.
2. **Several transmitters.** Orthogonal dual-pol pairs, several drones, spares: $700 a pod against $2,500 a 4x2.
3. **Stability without in-flight measurement.** For EoR maps at 10^-4 in throw A, the heated zone gives 0.03 dB and
   1.4° by construction. It must be confirmed on board 1:
   - DCD drift ≤ 0.9 ps in A (0.23 ps in C);
   - the LMX2572's delay coefficient;
   - the NB7V52M's swing.
4. **Deeper pattern notches in hardware.** If 30,000-bit noise-shaped patterns hold -25 to -35 dB on the bench (static
   DCD ≤ 2 ps), C and D need no consigned notch parts at typical isolation.
5. **Sampler A demonstrated:** λ steady for hours and Δt within 15-30 ps of the reference truth (GATEWARE phases 2-3;
   the GPSDOs' recorded references, the drone's at 125 MHz since 2026-12-01).

Without (3) and (5), the pod's two distinctive advantages, stability and same-edge timing, are paper advantages. The
RFSoC can buy both with a loopback and a regulated chain.

---

## 8. The measurements that would settle the open questions

| # | Measurement | Settles | System |
|---|---|---|---|
| 1 | DAC→ADC loopback phase and DAC output power against board temperature, 0-60 °C (a cold soak, a heat gun, or a chamber), with SYSMON and board sensors logged | the unheated 14-46° and 0.04-0.3 dB estimates (2.2); the loopback ADC's own gain drift (2.4) | RFSoC |
| 2 | DAC-to-ADC latency over 20 power cycles and MTS runs, with LMK SYNC on and a fixed Target_Latency | the per-boot integer-sample offsets (2.3) | RFSoC |
| 3 | The band-D chirp with the GNSS groups zeroed on a spectrum analyzer, at 20 and 32 mA, 4 and 8 GS/s, before and after an LFCG-1800+ | the -63 dB notch (NSD, clock noise, dynamic distortion) and the image levels (1.1, 1.3) | RFSoC |
| 4 | An F9P beside the running RFSoC on the drone: DAC off, then chirping; then with the pod | the RFSoC's own emissions near L2 (DDR4 at 1.2 GHz), and the isolation on the airframe (5) | both |
| 5 | GNSS baseband on the RFSoC ADC against an F9P on the same antenna; then the two-board test with both GPSDOs' references recorded as truth (the drone's LBE-1421 at 125 MHz since 2026-12-01) | Scheme 4 itself: under 30 ps over 30 minutes (PCS's own criterion) | RFSoC |
| 6 | The temperatures of the die, the LMX2594s and the balun through a flight (SYSMON plus a few sensors) | the ±15-20 °C assumption (2.2) | RFSoC |
| 7 | Weigh the RFSoC payload and log its supply power in flight | the SWaP row (6) | RFSoC |
| 8 | Board 1: the NB7V52M's static DCD and its drift against the zone set point and +2V5_CML; the LMX2572's delay coefficient; the 30,000-bit pattern's notches at the jack | the pod's notch floor (1.1), its white-in-delay term (Jacobs row 4), and the 1.4° | pod |
| 9 | Re-fly a hover with the clocking fixed | the 3 ns/s of 2025-07-16 against the -3.4 ns/h of the locked GPSDO pair | RFSoC |

Measurements 1, 3 and 9 need only a coupler, a spectrum analyzer and one flight, and they settle most of this
comparison.

---

## Corrections to the sources found on the way

- **Vibration phase.** PCS:846 gives 63° for 2 mm at 1.5 GHz; (2π f / c) × 2 mm = 0.063 rad = 3.6° (already noted
  in JACOBS row 11). The error carries to PCS:852 (0.15° should be about 0.0085°) and PCS:1074.
- **Separate synthesizers.** PCS:191 and 1178 say every ADC and DAC tile is driven by the same LMK04828 output. The
  4x2 schematic has separate LMX2594s for the ADC and DAC reference clocks (pp. 17-18), and the MTS build uses each
  side's tile PLL.
- **Linear sum, not RSS.** PCS's summary total of 38-41° adds RTK (36°) and clock (1.6-5.4°) linearly. Its later
  verdict uses RSS (36-37°).
- **The L1 low-pass claim.** "A 7th-order Chebyshev low-pass at 1.5 GHz gives 60-80 dB at 1575 MHz" (PCS:650) is
  optimistic. 1575 MHz is 1.05× the cutoff, where such a filter gives a few dB. The digital notch is what protects
  L1.
- **"A few nanoseconds per second"** (GPSDO-comparison README:12) is the LMK in holdover. Locked LBE-1421s differ by
  -3.4 ns/h (sky day).
- **The 4x2's speed grade.** The BOM lists XCZU48DR-**1** (DAC to 8.92 GS/s), the manual claims 9.85 GS/s, and the
  Vivado project targets -2. Check the chip's marking before planning 9+ GS/s.
- **No troposphere term** in PCS. It is the largest single term in both budgets here (8 ps after modelling with
  altitude).

---

## Files

| File | What |
|---|---|
| [`sim/research/rfsoc_vs_onebit.py`](../../sim/research/rfsoc_vs_onebit.py) | The patterns, both waveforms' spectra, the floors, the filters, the self-interference table, the budgets, the figures. About 30 s; `--redesign` remakes the patterns (about a minute) |
| `build/research/rfsoc_vs_onebit.json` | Every number in sections 1-5 (git-ignored; regenerated) |
| `build/research/pattern_D_sd30000_{raw,w30,w300,w3000}.txt` | The 30,000-bit band-D patterns (git-ignored; deterministic) |
| [`rfsoc_vs_onebit_spectra.png`](../images/research/rfsoc_vs_onebit_spectra.png) | Figure 1: spectra, notches, trade-off |
| [`rfsoc_vs_onebit_stability.png`](../images/research/rfsoc_vs_onebit_stability.png) | Figure 2: lab to flight |
| [`rfsoc_vs_onebit_timing.png`](../images/research/rfsoc_vs_onebit_timing.png) | Figure 3: timing budgets |
| [`rfsoc_vs_onebit_scorecard.png`](../images/research/rfsoc_vs_onebit_scorecard.png) | The scorecard |

**Inputs, read only:**
- `build/integrated_filters_{curves.npz,grid.npy}` (sim/integrated_filters/chains.py);
- `build/gnss_timing/pattern_D_200-1875_L1grp_L2grp_L5.txt` (sim/gnss_timing/pattern_notch_check.py);
- Mini-Circuits' LFCG-1800+ .s2p files in `sim/integrated_filters/LFCG-1800+/` (vendor data, kept local).
