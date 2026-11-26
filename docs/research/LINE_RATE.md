# What a faster line rate buys (2026-11-24, CLAUDE_CODE_CHAT.md Prompt 23)

Source: sim/line_rate_study.py, which writes build/line_rate_study.json and the figure below.

For each band and rate, the flat-band design (sim/onebit_spectra.py design(): in-band flatness and GNSS L1/L2/L5 notches ±12 MHz only) makes a pattern. sim/patterns_edge/README.md compares it with the filter-weighted design.
- The period stays 1.6 µs, so each line's power compares directly between rates.
- The bits have the NB7V52M's rectangular shape and 35 ps edges.
- All levels below are relative to the in-band mean line power, before any filter.

The rates:
- 3.75 Gb/s: the Brain-1's XC7Z012S-1 GTP maximum.
- 5 Gb/s: the ECP5-5G.
- 6 Gb/s: about the limit of the pod's own clock parts. The ADCLK944 is guaranteed to 6.2 GHz and the LMX2572 reaches
  6.4 GHz.
- 10 and 12.5 Gb/s: a Kria K26 GTH. These need a new PLL and fanout; the NB7V52M is guaranteed only to 10 GHz.

![Row D's pattern at three rates](../images/line_rate/band_D_spectra.png)

## Rows C and D: the only ones a faster rate changes

| | 3.75 Gb/s | 5 Gb/s | 6 Gb/s | 10 Gb/s | 12.5 Gb/s |
|---|---|---|---|---|---|
| in-band line level, vs 3.75 | 0 | +0.9 / +0.5 dB | +1.4 / +0.8 | +1.8 / +1.2 | +1.9 / +1.3 |
| sinc droop at 1875 MHz (pattern must correct it) | -3.1 / -3.9 dB | -1.6 / -2.1 | -1.1 / -1.4 | -0.4 / -0.5 | -0.2 / -0.3 |
| first image of the band starts at | **1875 MHz (the band top)** | 3125 MHz | 4125 | 8125 | 10625 |
| image band, mean / peak | -4.7 / +1.7 and -7.3 / +1.9 dB | -9 / -3 and -12 / -2 | -12 / -7 and -14 / -5 | -20 / -15 and -22 / -15 | -24 / -20 and -26 / -19 |
| noise 5-20 % above the top edge | -3.1 / -3.8 dB (images) | -10.3 / -7.4 | -10.5 / -7.7 | -12.0 / -9.2 | -13.0 / -10.3 |
| the same, pattern asked to keep 30 % above clean | -3.3 / -4.0 (cannot) | -14.4 / -13.9 | -14.4 / -14.1 | -16.6 / -16.7 | -17.4 / -18.0 |
| pattern's own L1 notch | -21 / -22 dB | -24.5 / -23 | -26.5 / -24 | -29 / -28 | -31.5 / -30 |

(C / D in each cell; the image row gives each row's mean / peak.)

- **The one real limit at 3.75 Gb/s is the top of C and D.** The images of 1750-1875 MHz land at 1875-2000 MHz at
  about the band's own level, and the LFCG-1800+ gives only 4-8 dB at 2.06 GHz. At 5 Gb/s the nearest image is at
  3125 MHz, where the LFCG-1800+ gives about 50 dB.
- **Room above the band lets a pattern keep a guard band clean**: 14 dB below the band at 5 Gb/s, 17-18 dB at
  12.5 Gb/s, against 4 dB at 3.75 Gb/s. With this greedy designer that cost in-band ripple and the L1 notch's depth
  (the guarded run's ripple is 14-29 dB p-p and its L1 notch 11-18 dB). A proper noise-shaping design would do better.
  That is future work, worth doing only on a faster platform.

## Rows A and B gain almost nothing

- Level: +0.1 to +0.7 dB.
- Their images are already 2.4x (B) and 9.7x (A) above the band top at 3.75 Gb/s, at -13 and -26 dB before the
  filter.
- The noise just beyond their edges improves by 1-4 dB.

## Unchanged by the rate

- **Phase noise and jitter:** the pod retimes every bit from the same LMX2572.
- **The noise just outside each band's edges:** a 1-bit pattern must put its quantization noise somewhere, and only
  the filter skirts take it down. It improves by a few dB at most.
- **The GNSS receive side:** the sampler already oversamples the 51 MHz L1 band 37 times at 3.75 GS/s. Not modelled
  here.

## So

- A faster transceiver would fix the pod's weakest spot: rows C and D above about 1750 MHz.
- 5 Gb/s already gets most of the image benefit.
- Most of the rest of the gain is under 2 dB.
- That spot is also where docs/research/RFSOC_VS_ONEBIT.md already recommends the RFSoC. A faster carrier is not worth
  a platform change for the pod. On a future ECP5-5G board, the pod's clock parts would run 5 Gb/s as they are.
  Retune the stub section and the launch, which are designed for 3.75 GHz.
