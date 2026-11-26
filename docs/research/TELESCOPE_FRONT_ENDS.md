# How CHIME, CHORD and DSA-2000 filter and sample their input (2026-11-24, Prompt 28)

The facts sim/pattern_inst.py uses to work out what each telescope would fold into its band.
- **S** = stated in the source; **I** = inferred or calculated.
- None of the three publishes a full anti-alias or band-filter rejection curve. DSA-2000 publishes no sample rate.

## CHIME (400-800 MHz)

| fact | value | S/I | source |
|---|---|---|---|
| sampling | 800 MS/s, 8-bit, 400-800 MHz directly sampled in the second Nyquist zone | S | [arXiv 2201.07869](https://arxiv.org/abs/2201.07869) s2.4.1 |
| ADC | e2v EV8AQ160, four inputs a chip; SFDR 52 dBc; ICE SFDR measured < -49 dBFS, same-chip crosstalk < -46 dBFS | S | [arXiv 1608.06262](https://arxiv.org/abs/1608.06262); [arXiv 2607.09374](https://arxiv.org/abs/2607.09374) |
| interleaving | none: one core per input (the chip interleaves only in its 2- and 1-channel modes) | I | ICE paper; EV8AQ160 data sheet |
| band filter | custom Mini-Circuits BPF-600-2+ after the first FLA stage, "very sharp" 400/800 MHz edges for half-Nyquist sampling; FLA peak gain 38 dB | S | 2201.07869 s2.3 |
| its rejection | the only published figures: > 20 dB by 390 MHz and by 815 MHz; passband ripple < 3 dB. No data sheet or S-parameters are public | S | [arXiv 1406.2288](https://arxiv.org/abs/1406.2288) s4.3 |
| LNA | 42 dB, rolls off above 1 GHz | S | [arXiv 2402.07898](https://arxiv.org/abs/2402.07898) |
| channels | 2048-sample frames, 4-frame sinc-window PFB, 1024 x 390.625 kHz | S | as above |
| critically sampled | yes: 2048 real samples in, 1024 complex out | I | arithmetic |

## CHORD (300-1500 MHz)

| fact | value | S/I | source |
|---|---|---|---|
| sampling | 3.2 GS/s, 14-bit, ZU47DR RFSoC; first Nyquist zone DC-1600 MHz; 1500-1600 MHz a guard band | S | [arXiv 2607.01625](https://arxiv.org/abs/2607.01625) s2.1 |
| anti-alias low-pass | qualitative only: "a slow roll-off is deliberately preferred" (smooth pass bands, stability); no part, edge or rejection | S | same |
| alias map | 1.7-2.9 GHz folds onto 300-1500 MHz (f -> 3.2 GHz - f) | I | |
| interleaving | **8-way**: gain-time spurs at K fs/8 +- f and offset spurs at K fs/8 (K = 0-8). At a -35 dBFS tone (fs 3.0 GS/s in the thesis): gain-time spurs -78.5 to -96.6 dBFS (mean -91.3), so -43.5 to -61.6 dBc; offset spurs -81.6 to -89.5 dBFS. At 3.2 GS/s they fall at multiples of 400 MHz +- f. This settles the paper-against-PG269 conflict | S | Hendricksen MSc thesis (McGill, 2023), eqs 3.4-3.5, Fig 3.10; docs/papers/ian_hendricksen_msc_thesis.pdf |
| digitiser board (CRS t0 rev 1, ZU47DR) | at each ADC input only an LFCN-9170+ (DC-9.17 GHz) low-pass and a MABA-011118 balun: **no anti-alias filter near 1.5 GHz on the board**. "A single anti-aliasing filter would be needed for each input", elsewhere in the analog chain; the SLP-1650+ in the thesis was a bench filter only | S | Hendricksen s3.2, Fig 3.1-3.2 |
| what this means for us (I) | design for weak or no anti-alias rejection at 1.7-2.9 GHz: row D-6 alone gives 47 dB there (40 on the worst board), and a CHORD pattern folds -55 dB into the band even with no CHORD filter (sim/patterns_instrument/README.md). Each calibrator line's gain-time spurs land on other channel centres, since 400 MHz is 2048 channels, at about -44 to -62 dBc. That is CHORD's own artefact, larger than our residual aliasing, to measure and correct as for any signal | I | |
| spur levels | measured SFDR including interleaving < -78.5 dBFS (F-engine paper) or < -73.3 dBFS (overview); background calibration needs >= -40 dBFS in | S | 2607.01625; 2607.09374 |
| vendor spurs | DS926 Table 9 (ZU4xDR, 5 GS/s, typical): interleaving spurs -92 dBc at 240 MHz, -84 dBc at 3.5 GHz; offset spurs -86 dBFS | S | [AMD DS926](https://docs.amd.com/r/en-US/ds926-zynq-ultrascale-plus-rfsoc/RF-ADC-Performance-Characteristics) |
| channels | critically sampled CASPER PFB, 4-tap Hamming, 16384-point FFT, 8192 x 195.3125 kHz; 6144 kept | S | 2607.01625 Table 1 |

### D3A, CHORD's pathfinder at DRAO (Hendricksen thesis, ch. 2)

| fact | value | S/I |
|---|---|---|
| band | 400-1600 MHz | S |
| path | LNA, ZX60-P103LN+, 100 m of coax to a screen room; then a low-pass, two amplifiers, and a **triplexer into three Nyquist zones** | S |
| sampling | ICE boards (EV8AQ160), **800 MS/s, 8-bit**: low 400-800 (zone 2), mid 800-1200 (zone 3), high 1200-1600 MHz (zone 4) | S |
| band filters | mid: ZX75BP-1062-S+, not 3 dB down until 1320 MHz or 20 dB until 1535 MHz. High: ZX75BP-1307-S+ (X pol: 3.5 dB at 1520, 20 dB at 1710 MHz) and ZX75BP-1350-S+ (Y pol). Aliased noise raises Tsys near 800, 1200 and 1600 MHz; sharper filters are being designed | S |
| for us (I) | if the first CHORD flights are over D3A rather than the full array, its folding is CHIME-like in three zones. A pattern for it would be designed as CHIME's was, on 390.625 kHz lines | I |

## DSA-2000 (0.7-2 GHz)

| fact | value | S/I | source |
|---|---|---|---|
| band | 0.7-2 GHz | S | [arXiv 1907.07648](https://arxiv.org/abs/1907.07648) |
| sampling | "digitization by direct sampling" after amplification, filtering and RF-over-fibre; rate and Nyquist zone not published | S | [URSI AT-RASC 2024](https://www.ursi.org/proceedings/procAT24/papers/1852.pdf) |
| hardware | central RFSoC digitiser/channeliser feeding GPUs | S | [arXiv 2608.30943](https://arxiv.org/abs/2608.30943) |
| channels | stated as 130 kHz (URSI 2024), 130.2 kHz (2311.00896 Table 2), 135 kHz (2022 poster), about 122 kHz at about 8 µs (2608.30943) | S | |
| filters | varactor-tuned quad-stub RFI notches ahead of the LNA, tunable over 550-1050 and 1600-2000 MHz, up to 62.5 dB; no anti-alias spec found | S | [arXiv 2512.01954](https://arxiv.org/abs/2512.01954) s2.2.2 |
| ADC | **Analog Devices AD9207**, 12-bit: 1.475 V p-p full scale into 100 ohm differential (4.34 dBm), ENOB about 9 at 2 GHz. It sits on the "radio camera frontend" (RCF) card with the FPGA, fed from the fiber receivers (FRX) by SMP | S | Shila PhD thesis (Caltech, 2025) s4.2, Table of the analog signal path; docs/papers/shila_kiran_2025_FINAL.pdf |
| anti-alias filter | on each FRX: a **distributed inverse-Chebyshev low-pass**, about 1 dB of loss, folded to save area. **No cutoff or stop band is given** | S | Shila s4.2 |
| other filtering | the FTX (at the antenna) has a lumped band-pass and a place for an external filter. The site's RFI "seems to indicate that no additional filtering will be required" | S | same |
| sample rate | **still not stated.** The AD9207 runs to 6 GS/s (its data sheet), and 0.7-2 GHz in the first Nyquist zone needs at least about 4 GS/s (I). The 2608.30943 overview says "RFSoC digitiser": the design may have changed, or the term may be loose | S / I (conflict) | |
| not available | the CASPER 2025 DSA-2000 talk: no material (Jason, 2026-11-25) | | |

For comparison, DSA-10 ([arXiv 1906.08699](https://arxiv.org/abs/1906.08699)):
- band 1.28-1.53 GHz; the LNA's built-in 1100 MHz high-pass gives 50 dB at 800 MHz;
- down-converted to a 250-500 MHz IF and sampled by an 8-bit HMCAD1511 at 500 MS/s (second Nyquist zone);
- 2048 x 122.07 kHz, 4-tap Hamming PFB.

## A 4-tap sinc-Hamming PFB channel's response (I)

Calculated generically; CHIME, CHORD and DSA-10 all use one. Offset from the channel centre in channel widths:

| offset | 0.25 | 0.5 (edge) | 0.75 | 1.0 | >= 1.5 |
|---|---|---|---|---|---|
| response | -0.7 dB | -6.1 dB | -22 dB | -50 dB | -69 dB or less |

So a calibrator line on a channel centre leaks about -50 dB into each neighbour. That bounds how cleanly "aligned
channels" separate two interleaved patterns (docs/research/ORTHOGONAL_PAIR.md).
