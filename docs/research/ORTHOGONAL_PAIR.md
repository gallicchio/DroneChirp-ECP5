# Two outputs at once: what "orthogonal" means after two different antennas (2026-11-24, Prompt 26)

The pair is in sim/pattern_pair.py; the leakage figures below are from sim/pair_leakage.py.

## The construction

- Output A sends A = [p, p]. It repeats every half period (0.8 µs), so its power is only on the even multiples of
  625 kHz.
- Output B sends B = [q, -q]: the second half is the first inverted. So its power is only on the odd multiples.
- The two line sets are disjoint by construction, not by optimisation.

## Why that survives any antenna, cable or beam

- **Every path is linear and time-invariant:** cable, filter, antenna, beam, cross-polar leakage, multipath, and the
  telescope's own front end. Each such path multiplies every line by one complex number. It cannot move power from one
  frequency to another.
- So after two quite different responses H_A(f) and H_B(f), A's power is still only on even lines and B's only on odd
  lines.
- **This is the only kind of orthogonality that survives different responses.** For periodic signals, "zero
  cross-correlation at every delay" is the same as "no line in common":
  sum_k X_A(k) X_B*(k) e^{j 2 pi k tau / N} = 0 for all tau, if and only if X_A(k) X_B*(k) = 0 for every k.
- Code pairs that are orthogonal only at zero delay (Walsh codes, for example) lose it once the two paths differ in
  delay or response.

## Per bin

- **At each line frequency exactly one transmitter is present.** A dual-polarised receiver sees, at an even line,
  y_x = J_xA X_A and y_y = J_yA X_A. That is the A column of the 2 x 2 Jones matrix: the co-polar and the cross-polar
  response to the A antenna. At an odd line it sees the B column.
- The cross-polar leakage is measured as such, not mistaken for the other transmitter.
- **For a group of nearby bins:** each polarisation is sampled every 1.25 MHz, the two interleaved 625 kHz apart.
  Interpolating each to the other's lines gives the full Jones matrix wherever the response is smooth on 1.25 MHz.
  That holds for delays under 0.8 µs (240 m of path).
- The 0.8 µs limit is short for HERA-scale delays (docs/research/JACOBS_2026_REQUIREMENTS.md row 7). Lengthen the
  pattern: N >= 30,000 bits gives at least 4 µs per polarisation.

## How the receiver separates them

| receiver | how A and B come apart |
|---|---|
| **resolves the lines:** channels at most about 300 kHz, or raw voltages with a long FFT (the ground RFSoC's 1.6 µs fold) | read each line; its parity says which output |
| **channels coarser than the lines, but aligned:** pattern period chosen so one line sits at each channel centre (Prompt 12: N = 9600 for CHIME's 390.625 kHz) | A fills the even channels and B the odd ones. The separation is the filter bank's adjacent-channel rejection |
| **channels holding several lines of both parities**, e.g. a total-power spectrometer with 1 MHz bins | the powers add with no cross term (they are orthogonal over the integration), but the channel cannot say how much is A. Fix it in time: switch the outputs in a known sequence (A, B, both) with TX_EN, or key B on and off and demodulate. Or record voltages and channelise finer |
| **an interferometer's correlator** | as the two rows above, per channel and per baseline |

## What can break it

- **Duty-cycle distortion in the flip-flops (B onto A's lines only).**
  - Any time-invariant distortion of A alone keeps its half-period, so A stays on the even lines whatever the output
    stage does.
  - B's inversion survives only odd-symmetric distortion. A rise/fall delay mismatch is even-order and puts some of B
    onto the even lines (sim/pair_leakage.py; pattern_B over 300-1500 MHz, relative to B's own lines):

    | rise/fall delay mismatch | B on A's lines, mean | worst line |
    |---|---|---|
    | 0.5 ps | -61 dB | -50 dB |
    | 1 ps | -55 | -44 |
    | 2 ps | -49 | -38 |
    | 5 ps | -41 | -30 |
    | 10 ps | -35 | -24 |

  - The NB7V52M data sheet gives no rise/fall skew. **Measure it on board 1:** send B alone and read the even lines.
  - **No other construction escapes it.** Any two periodic patterns with commensurate periods share some harmonics once
    each is distorted, so no pair is immune to every distortion.
  - **But the leakage is deterministic and stable:** it is set by the pattern and the part's skew. Fixes:
    - measure it once with B alone (on the bench or in flight) and subtract it from A's lines;
    - put A on the antenna whose measurement is the more critical.
- **Crosstalk between the two channels on the pod.**
  - A's signal leaking into B's output radiates A's lines from B's antenna. A's measurement then picks up
    (crosstalk x H_B / H_A).
  - At -40 dB that is 1 % in amplitude: 0.09 dB and 0.6°.
  - Not yet quantified for rev B. **Measure it on board 1:** send A, terminate A's jack, and read B's jack.
- **Nonlinearity where the two meet,** in the air and the telescope's front end. Mixed products (f_even ± f_odd,
  2 f_even - f_odd) land on odd lines, and B x B products on even lines. At calibrator levels, far below compression,
  this is negligible.
- **Time variation within an integration:** the drone's motion and the beam's change. Doppler at 10 m/s is about
  47 Hz at 1.4 GHz, far below the 625 kHz spacing. Negligible.
- **Clock offset:** both ends are locked to GNSS, so the lines stay on their bins. An unlocked receiver must track
  the offset.
