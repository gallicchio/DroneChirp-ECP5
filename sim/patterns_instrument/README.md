# Telescope-weighted patterns (2026-11-24, CLAUDE_CODE_CHAT.md Prompt 28)

From `sim/pattern_inst.py`. Each pattern is designed for one telescope: what lands at its digitiser after our row's
filter and its own front-end filter, folded by its sampling. The facts used are in
docs/research/TELESCOPE_FRONT_ENDS.md.

| file | telescope | our row | bits | period | lines |
|---|---|---|---|---|---|
| `CHIME_3g75.txt` | CHIME, 400-800 MHz, 800 MS/s, second Nyquist zone | B (200-1100 MHz) | 9600 | 2.56 µs | 390.625 kHz: one on each CHIME channel centre |
| `CHORD_3g75.txt` | CHORD, 300-1500 MHz, 3.2 GS/s, first Nyquist zone | D (200-1875 MHz) | 19200 | 5.12 µs | 195.3125 kHz: one on each CHORD channel centre |

Both run at 3.75 Gb/s, first bit on the wire first. The gateware plays 6000-bit patterns today. Longer ones need its
pattern length made a parameter (the loopback checker's rotation search and the PPS/P2C phase register both count
modulo 6000: Prompt 12).

![telescope-weighted](../../docs/images/patterns_instrument/telescope_weighted.png)

## Results

At the telescope's digitiser:
- **aliased into the band:** everything from outside the band that folds into it, over the power in it;
- **worst line:** the coherent sum landing on one calibrator line, over that line, at the worst line. The lines sit
  on channel centres, and fs is a multiple of the spacing, so folded power lands exactly on calibrator lines. It
  biases them, rather than adding noise.

| telescope | pattern | aliased into the band | worst line | power per line | GNSS notches in band |
|---|---|---|---|---|---|
| CHIME | flat-band design for row B | -20.0 dB | -0.2 dB (swamped, at the band edges) | (ref) | - |
| CHIME | filter-weighted design for row B | -19.6 | +0.9 | +0.1 dB | - |
| CHIME | **telescope-weighted design for CHIME** | **-49.4** | **-32.6** (median -68.9) | **+3.7 dB** | - |
| CHORD | flat-band design for row D | -18.1 | +0.4 (swamped, 1452 MHz) | (ref) | L2 -20.1, L5 -19.9 |
| CHORD | filter-weighted design for row D | -18.4 | +1.1 | 0.0 | L2 -21.6, L5 -23.4 |
| CHORD | **telescope-weighted design for CHORD** | **-31.4** | **-10.4** (1459 MHz) | **+0.9 dB** | L2 -25.7, L5 -26.0 |

- **CHIME:** its band fills the whole second Nyquist zone, so everything row B passes outside 400-800 MHz folds in,
  held back only by CHIME's band filter. The row's patterns spread their power over 200-1100 MHz. The CHIME pattern
  keeps it in 400-800 MHz: 3.7 dB more per line, and 29 dB less folded in.
- **CHORD:** 1700-2900 MHz folds onto its band, and row D passes 1750-1875 MHz. At 3.75 Gb/s the pattern's spectrum
  ends at 1875 MHz, so its quantization noise has only 0-300 and 1500-1700 MHz to go to. It does 13 dB better than
  the row's patterns, but the lines near the top of CHORD's band still carry -10 dB from row D's top band.
- **The CHORD figures rest on an assumed filter.** Its anti-alias low-pass is published only as "slow roll-off"; the
  model is a 7th-order Butterworth at 1650 MHz (about 5 dB at 1.7 GHz, 13 at 2 GHz). If the real filter gives 40 dB
  at 1.7-1.9 GHz, the top-edge problem mostly goes away.
  - If it does not, the hardware choices are:
    - a CHORD-specific top edge on a row (an LTCC low-pass near 1.5-1.6 GHz). That takes 1500-1875 MHz away from
      that row's wideband users.
    - a faster bit rate (docs/research/LINE_RATE.md).
- **The CHORD run is the least converged:** 19,200 bits with 6144 in-band lines got 13-17 search restarts in 4
  minutes.
- **DSA-2000** is not done: its digitiser's sample rate and anti-alias filter are not published
  (docs/research/TELESCOPE_FRONT_ENDS.md).

## Does the Brain-1 hold CHORD back? Bit rate against a top-edge low-pass (2026-11-25, Prompts 31-32)

From `sim/pattern_inst_rate.py`, the same CHORD-weighted design at other line rates.
- **The period stays 5.12 µs,** so the lines stay on CHORD's 195.3125 kHz channel centres: 19,200 bits at 3.75 Gb/s,
  25,600 at 5, 30,720 at 6 and 51,200 at 10.
- **"+ LFCV-1450+"** adds a Mini-Circuits LFCV-1450+ low-pass to row D. That is the row D-6 below.
- **Search:** 900 s for each configuration (600 s for the no-anti-alias case), with lambda_o of 0, 300, 1000 and 3000.
- **Selection:** each row shows the least aliased-in candidate whose line power is within 1 dB of its lambda_o = 0
  run. The 6 and 10 Gb/s runs also tried 30 and 100.
- **Results:** build/pattern_inst_rate_CHORD.json, build/pattern_inst_rate_CHORD-noAA.json and
  build/pattern_inst_rate_summary.json.
- **The rewritten pattern:** `CHORD_3g75.txt` is now this script's 900 s design: -31.5 dB with lambda_o 300, against
  the 240 s design's -31.4.

| CHORD's anti-alias filter | rate | row D | aliased into the band | worst line | power per line vs 3.75 Gb/s | L2 / L5 notch | file |
|---|---|---|---|---|---|---|---|
| assumed (7th-order Butterworth, 1650 MHz) | 3.75 Gb/s (Brain-1) | as built (D-5) | -35.6 dB | -10.9 dB | -0.9 dB | -21 / -21 | CHORD_3g75.txt (lambda_o 300: -31.5, -9.9) |
| | 5 Gb/s (ECP5-5G) | D-5 | -33.2 | -11.3 | -0.1 | -26 / -26 | CHORD_5g.txt |
| | 6 Gb/s (K26, the pod's clock parts) | D-5 | -34.1 | -13.2 | 0.0 | -27 / -26 | CHORD_6g.txt |
| | 10 Gb/s (K26, a new PLL) | D-5 | -37.6 | -20.3 | +0.2 | -30 / -31 | CHORD_10g.txt |
| | **3.75 Gb/s (Brain-1)** | **+ LFCV-1450+** | **-60.3** | **-28.1** (lambda_o 300: -31.7) | -0.1 | -26 / -25 | CHORD_3g75_LFCV-1450.txt |
| | 5 Gb/s | + LFCV-1450+ | -60.4 | -30.9 | +0.4 | -28 / -28 | CHORD_5g_LFCV-1450.txt |
| **none at all** (the worst case) | 3.75 Gb/s | D-5 | -26.3 | -6.3 | -0.5 | -23 / -23 | CHORD-noAA_3g75.txt |
| | 6 Gb/s | D-5 | -25.9 | -7.1 | -0.4 | -25 / -25 | CHORD-noAA_6g.txt |
| | **3.75 Gb/s** | **+ LFCV-1450+** | **-55.1** | **-28.5** | +0.1 | -26 / -25 | CHORD-noAA_3g75_LFCV-1450.txt |
| | 6 Gb/s | + LFCV-1450+ | -55.5 | -29.8 | +0.5 | -29 / -30 | CHORD-noAA_6g_LFCV-1450.txt |

- **The bit rate is not what limits CHORD.**
  - With row D as built, going from 3.75 to 10 Gb/s gains 2 dB in folded power, and 9 dB at the worst line.
  - The LFCV-1450+ gains 25-29 dB in folded power and 17-20 dB at the worst line, at any rate.
  - With it, 3.75, 5 and 6 Gb/s are within 0.5-3 dB of each other.
- **Why:** CHORD folds everything from 1.7 to 2.9 GHz onto its band. A faster rate gives the pattern room above
  1875 MHz, but most of that room folds in too. Row D's LFCG-1800+ gives only 5 dB there, rising to 32 dB at 2.3 GHz.
  Only a filter that stops 1.7-2.3 GHz removes it, at any bit rate.
- **It does not depend on CHORD's unpublished filter:** with no anti-alias filter at all, the Brain-1 with the LFCV-1450+
  still folds in only -55 dB, with the worst line at -28.5 dB.
- **What a faster rate still buys:** about +0.5 dB a line at 6 Gb/s, against 3.75.
- **The full chain** (sim/integrated_filters/chord_row.py: both switches, the stub path, 300 Monte Carlo boards, 65 C):

  | row | mean loss, 300-1500 MHz | loss at 1400 / 1450 / 1500 MHz | rejection at 1.7-2.9 GHz, nominal / worst board | L1 |
  |---|---|---|---|---|
  | D-5 (as built) | 3.15 dB | 3.8 / 4.9 / 11.7 | 5.1 / 4.8 dB | 40 dB |
  | D-6 (+ LFCV-1450+) | 3.94 | 5.0 / 6.6 / 14.3 | 47.4 / 42.5 | 54 |
  | D-6b (LFCV-1450+ for LFCG-1800+) | 3.48 | 4.4 / 5.9 / 13.5 | 25.9 / 25.3 (re-entry at 2.3-2.6 GHz) | 53 |

  - D-6 confirms the |S21|^2 product the patterns used. Keep the LFCG-1800+: without it the LFCV-1450+'s re-entry at
    2.3-2.6 GHz leaves only 26 dB.
  - Row D was already 11.7 dB down at 1500 MHz, from its GNSS arms (fitted for 1545-1625 MHz). The CHORD lines at
    1450-1500 MHz are the weak ones with or without the LFCV-1450+.

## On row D-6 (2026-11-25): CHORD's pattern now

**Row D is now D-6,** with the LFCV-1450+ in the chain model itself (sim/integrated_filters/chains.py band D1500).
pattern_inst.py was rerun for CHORD at 3.75 Gb/s on it (the D-5 version is kept as build/CHORD_3g75_D5.txt):

| pattern, measured at CHORD's digitiser | aliased into the band | worst line | power per line | L2 / L5 notch |
|---|---|---|---|---|
| row D's flat-band design (6000 bits, 625 kHz lines) | -61.9 dB | -35.9 dB | 0.541 | -21.3 / -22.1 |
| row D's filter-weighted design (6000 bits) | -60.9 | -33.7 | 0.465 | -22.0 / -21.8 |
| **CHORD-weighted, `CHORD_3g75.txt`** (19,200 bits, one line on each 195.3 kHz channel centre) | **-61.5** | **-33.7** | 0.501 | **-25.9 / -26.3** |

- **On D-6 all three are about -61 dB.** The row's filter now does the work a CHORD-specific pattern had to do on D-5.
  CHORD gets -61 dB folded in either way, against D-5's -31.
- **`CHORD_3g75.txt` is still the one to fly for CHORD,** for two reasons:
  - Its lines sit on CHORD's channel centres. The 6000-bit patterns' 625 kHz lines fall 3.2 channels apart, some near
    a channel edge, where the PFB is 6 dB down.
  - Its L2/L5 notches are 4 dB deeper, which matters for the drone's own GNSS receivers.
- **`CHORD_3g75_LFCV-1450.txt`** (pattern_inst_rate.py, which modelled the LFCV-1450+ as an extra on D-5) is superseded
  by this one.

**CHORD at 5 Gb/s on D-6, for DroneChirp-ECP5** (2026-11-25; `CHORD_5g.txt` now holds this design, and the D-5 one is
in build/pattern_inst_rate_CHORD.json):
- 25,600 bits; -61.2 dB aliased into the band; worst line -34.1 dB at 1479 MHz;
- power per line 0.541, +0.4 dB against 3.75 Gb/s;
- L2/L5 -28 dB.
- Copied to ~/pcbs/DroneChirp-ECP5/sim/patterns_instrument/.


**CHIME at 5 Gb/s, for DroneChirp-ECP5** (2026-11-25, `CHIME_5g.txt`, sim/pattern_inst_rate.py, 600 s searches):
- 12,800 bits; -51.8 dB aliased into the band; worst line -34.7 dB;
- at 3.75 Gb/s: -49.4 / -32.6.
- Copied to ~/pcbs/DroneChirp-ECP5/sim/patterns_instrument/.
