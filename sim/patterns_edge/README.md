# Edge-clean patterns (2026-11-24, CLAUDE_CODE_CHAT.md Prompt 24)

Twelve patterns from `sim/pattern_gen.py`, one per band and line rate. Each file is the bits, first on the wire first,
in the format of `sim/pattern_A.txt`. All have a 1.6 µs period (625 kHz lines), with GNSS L1/L2/L5 notched ±12 MHz
where in band.

- `<band>_3g75.txt`: 6000 bits, for the Brain-1 (its XC7Z012S-1 GTP stops at 3.75 Gb/s). Load with `python3 gateware/sw/dctx.py pattern load
  sim/patterns_edge/D_3g75.txt -p 0`.
- `<band>_5.txt`: 8000 bits; `<band>_12g5.txt`: 20000 bits. These are for a faster platform (docs/research/LINE_RATE.md).

![after the filter](../../docs/images/patterns_edge/post_filter.png)

## The two techniques

- **Flat-band design** (`sim/onebit_spectra.py` `design()`, 2026-11-22): in-band flatness and the GNSS notches only.
  Its quantization noise therefore piles up right beside the band edges, where the filter is weakest.
- **Filter-weighted design** (`sim/pattern_gen.py`, 2026-11-24): the same, and it also minimises the out-of-band noise
  the row's filter passes.

`pattern_gen.py` weights every out-of-band line by what the row's own filter (A-1, B-1, C-6, D-5, from
sim/integrated_filters) leaves of it. That counts all the line's aliases out to 4 fb, and the 97.5 % boards' envelope.
So the noise goes where the filter is strong.
- **The search:** exact single-bit flips, each evaluated in O(1) for the quadratic terms and O(lines in band) for the
  in-band term, from alternating-projection starts. Then iterated local search until a time limit.
- **The sweep:** the out-of-band and notch weights, 10 candidates a case, all kept in build/pattern_gen_bits.json.
- **The choice** (`choose()`):
  - at most 1 dB of in-band efficiency lost against the flat-band design, since the pod's attenuator sets the level anyway;
  - every GNSS notch within 0.5 dB of the flat-band design's depth, or deeper;
  - then the lowest post-filter noise, plus 5 dB for each dB of efficiency given up.

## Results

**Rows C and D changed on 2026-11-25 (Prompt 32):** C is C-7 (650-1875 MHz) and D is D-6 (200-1500 MHz, CHORD's row).
Their rows below are the redesign for those chains (`python3 sim/pattern_gen.py --bands C,D`). The patterns for C-6
and D-5 are kept in build/patterns_edge_before_C7_D6/, and their table in build/pattern_gen_before_C7_D6.json.
- **D now has no images** above its 1500 MHz edge.
- **C at 3.75 Gb/s is still image-limited** at its 1875 MHz top: post_all -10 dB.

All after the row's filter, over the power in the band:
- **All out-of-band:** everything outside the band. This is the figure to compare across rates.
- **Noise alone:** without the images of in-band lines (fb - f), which no pattern can move; only the rate can. This is
  what the generator was choosing on.
- **Max noise line:** the strongest out-of-band noise line, over the mean in-band line.

**Why noise alone can look worse at a faster rate** (Prompt 26): at 3.75 Gb/s everything just above rows C and D is
images. So it is left out of "noise alone", and the metric counts only the quieter region below the band. At 5 Gb/s
that same region, just above the band where the filters are weakest, is noise and is counted. With everything
counted, faster is better in every band, monotonically (C: -9.0, -21.9, -28.6 dB; D: -14.5, -27.4, -30.2 dB).

**The 12.5 Gb/s patterns are the least converged.** They are 20,000 bits with 300 s each, against 6000 bits with
120 s: 24-76 search restarts against 49-195. More time would improve them a little.

| band | rate (Gb/s) | all out-of-band, flat-band → filter-weighted | noise alone (no images), flat-band → filter-weighted | max noise line, flat-band → filter-weighted | in-band efficiency, filter-weighted vs flat-band | GNSS notches, flat-band → filter-weighted |
|---|---|---|---|---|---|---|
| A | 3.75 | -22.3 → **-41.8 dB** | -22.3 → -41.8 | -3.7 → -27.7 | -0.17 dB | - |
| A | 5 | -24.3 → **-42.9 dB** | -24.3 → -42.9 | -8.3 → -29.0 | -0.15 dB | - |
| A | 12.5 | -24.4 → **-50.1 dB** | -24.4 → -50.1 | -8.0 → -36.9 | -0.35 dB | - |
| B | 3.75 | -20.0 → **-32.3 dB** | -20.0 → -32.3 | -3.3 → -17.0 | +0.15 dB | - |
| B | 5 | -21.0 → **-34.6 dB** | -21.0 → -34.6 | -2.1 → -19.2 | +0.13 dB | - |
| B | 12.5 | -23.4 → **-41.5 dB** | -23.4 → -41.5 | -3.4 → -26.3 | -0.17 dB | - |
| C | 3.75 | -10.0 → **-10.6 dB** | -19.4 → -30.8 | 2.5 → -11.7 | -0.14 dB | L1 -21.2 → -21.0, L2 -19.9 → -21.7, L5 -19.7 → -19.6 |
| C | 5 | -15.7 → **-22.5 dB** | -15.7 → -22.5 | -2.0 → -9.3 | -0.12 dB | L1 -24.1 → -23.7, L2 -22.3 → -25.1, L5 -21.9 → -24.3 |
| C | 12.5 | -19.0 → **-25.5 dB** | -19.0 → -25.5 | -5.0 → -13.3 | -0.77 dB | L1 -30.7 → -34.1, L2 -32.3 → -34.1, L5 -30.2 → -33.7 |
| D | 3.75 | -21.9 → **-39.6 dB** | -21.9 → -39.6 | 1.2 → -18.7 | -0.64 dB | L2 -21.3 → -22.1, L5 -22.1 → -21.8 |
| D | 5 | -24.6 → **-39.5 dB** | -24.6 → -39.5 | -2.2 → -19.2 | -0.26 dB | L2 -23.0 → -26.6, L5 -24.0 → -26.4 |
| D | 12.5 | -27.4 → **-48.1 dB** | -27.4 → -48.1 | -3.5 → -30.9 | -0.41 dB | L2 -30.7 → -31.2, L5 -32.3 → -32.5 |

- **Right beside the edges** (0-10 % out), after the filter, flat-band → filter-weighted:
  - A at 3.75: -13.5 → -34.5 dB above the band.
  - B at 3.75: -12.3 → -24.9 above, -9.1 → -26.1 below.
  - C at 3.75: -7.3 → -16.5 below.
  - D at 3.75: -6.3 → -20.5 below.
- **The images at 3.75 Gb/s in C and D are unchanged** at -9 and -14.5 dB in total, peaking at about 0 dB just above
  1875 MHz. They are the band's own copies, fixed by the rate (docs/research/LINE_RATE.md). At 5 Gb/s and above they
  are below -50 dB after the filter.
- **The L2 notch matters most at 3.75 Gb/s** (filter-weighted against flat-band): rows C and D have no hardware L2 notch, and the F9Ps logged L2 jamming.
  It is 2-3.4 dB deeper in C and 1.4 dB deeper in D.

## Not done yet

- **These are single-channel patterns.** `sim/pattern_pair.py`'s two orthogonal flat-band patterns (even and odd lines, one a
  channel) would need the same edge weighting with the in-band lines restricted by parity. It is a small change to
  `setup()`.
- **Everything is modelled:** the filters from sim/integrated_filters, the bits as ideal rectangles with 35 ps edges.
  Measure one on the first board.
