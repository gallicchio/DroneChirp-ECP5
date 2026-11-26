# Jacobs (2026): how well a 21 cm beam must be calibrated, and how this pod measures up

2026-11-23. Jason added [`docs/papers/2605.20518v1.pdf`](../papers/2605.20518v1.pdf) (kept out of git; [arXiv:2605.20518](https://arxiv.org/abs/2605.20518)) "as a reference that discusses how well the
calibration overall should be" (CLAUDE_CODE_CHAT.md, Prompt 15). The paper is D. C. Jacobs, *Mapping Cosmological
Signal Scales to Beam Calibration Requirements in 21cm Experiments and Implications for Near-Field Measurement*,
arXiv 2605.20518, accepted to the Journal of Astronomical Instrumentation (34 pages; 21 of text).

This note does three things:
- summarises the paper's argument and numbers;
- puts every requirement it states or implies next to the pod's own figure, in the same units;
- says where the pod fits, where it falls short, and what to do.

**Status of the numbers.**
- **Measured:** only the GPSDO pair's wander (from `~/DroneSDR/GPS-RTK-ZED-F9P-playing/Phase_Coherence_Schemes.md`).
- **Modelled:** everything about the pod comes from the `sim/` models (PATH_MODEL, PARTS_STABILITY, integrated_filters,
  THERMAL_LAYOUT, consigned_parts).
- **New here:** the delay-domain figures, made by [`sim/jacobs_requirements.py`](../../sim/jacobs_requirements.py).
  It reads those models and changes none of them. It writes `build/jacobs_requirements.json` and the three figures in
  [`docs/images/research/`](../images/research/).
- **Not yet written:** `docs/gnss_timing/FRONTEND.md` and `GATEWARE.md` (the GNSS-timing studies). Their target
  (Prompt 14, Response 14) is used here: tens of picoseconds, under the RTK error of about 30-70 ps.

## Bottom line

1. **The paper asks for control of spectral structure on 1-20 MHz scales (delays of 50-1000 ns), at 10^-3 to 10^-4.**
   - Its core delay window is 100-500 ns (2-10 MHz) for a HERA-like array, and about 1 µs for global-signal
     experiments.
   - The levels: a 0.1 % ripple is already a leading systematic; beam accuracy must be "a few hundredths of a percent";
     the spectral dynamic range must exceed 10^4.
   - In dB that is 0.0043, 0.0013 and 0.00043 dB of ripple. In phase, 0.057°, 0.017° and 0.0057°.
2. **Our filters' absolute flatness doesn't matter. What matters is how well we know the source's spectrum, and how
   stable it is.** A source spectrum that is fixed over a map multiplies every direction alike. The lab calibration
   divides it out, and the telescope's own bandpass calibration absorbs any error in that. What enters the beam is the
   part that *changes* during a map or between the flights of one map.
3. **The passive path passes with a wide margin.** In the 100-500 ns window, the filter chains' modelled lab-to-flight
   change (+0.92 °C) is:
   - 5×10^-7 dB in throw A (HERA band);
   - under 10^-7 dB in throws B and D (CHIME band);
   - 3×10^-5 dB in throw C (HI intensity mapping; the B8666 model).

   The strictest line is 4.3×10^-4 dB, so the margin is about 17× in C, 900× in A and more than 4000× in B and D.
   The whole chain's 0.03 dB and 1-3° are nearly flat in frequency or a pure delay, so they put almost nothing into
   the window.
4. **The one source term with structure across the whole window is the flip-flop's duty-cycle drift.** It is a change
   in rising-edge timing against falling-edge timing, and its coefficient is unpublished. It gives each comb line an
   independent error, so it spreads evenly over every delay.
   - To stay under 10^-4 it must hold to about 0.9 ps in throw A, 0.33 ps in B and 0.23 ps in C.
   - To stay under the 0.1 % line, the limits are ten times larger.
   - Measure it on board 1.
5. **The patterns repeat too often for the paper's longest delays.**
   - A 6000-bit pattern repeats every 1.6 µs. The dual-polarisation pair puts each polarisation on a 1.25 MHz grid, so
     each repeats every 0.8 µs.
   - The paper needs at least 1 µs, and 2 µs for objects 300 m away. Anything farther than the alias delay folds back
     into the window.
   - Use patterns of at least 15,000 bits (30,000 for the dual-pol pair). The block RAM holds 1.2 Mbit a lane.
6. **The near field: the paper is right, and the pod was built for it.**
   - Far-field distances for the structures that matter run from about 0.2 km to over 100 km. Our flight envelope
     reaches 122 m up and a slant range of about 270 m.
   - The paper concludes that near-field measurement of magnitude and phase is needed. That is this scheme: a coded
     comb, GPSDO timing, GNSS carrier-phase correction and RTK.
   - Even the far field of a single 6 m HIRAX dish at 800 MHz (192 m) or a 14 m HERA dish at 200 MHz (261 m) lies
     above our 122 m ceiling.
7. **The gaps are in the measurement, not the board.**
   - **Position:** RTK's 1-2 cm is 1.8-3.6° at 150 MHz and 17-34° at 1420 MHz. That passes the paper's 22.5° rule below
     about 940 MHz, but is 100-2000× too coarse per sample for the 3×10^-4 level.
   - **Scan geometry:** a 100-300 m effective aperture and its horizon response can't be covered from 122 m.
   - **Flight-to-flight ties:** lab-to-flight figures of 0.03 dB and 1-3° are too coarse to stitch flights at
     10^-3-10^-4. Each flight needs an in-situ tie.
   - **The probe:** the BicoLOG's own pattern and polarisation must be measured.
   - **The AUT's linearity:** intermodulation products of the comb's lines land on the comb's own lines, so a
     non-linear antenna under test (AUT) receiver corrupts the measurement.
8. **The HI tilt doesn't matter** (C-4: 0.36 dB across 1400-1427 MHz; D-1: 0.64 dB). It is smooth and lab-calibrated,
   and it moves by only 1.0-1.3×10^-4 dB over +0.92 °C.
9. **The GNSS-timing target of tens of picoseconds is right for throws C and D, and generous for A.** At 150 MHz the
   paper's 22.5° rule allows 417 ps. For maps made relative to the array (element to element), the clock error is
   common to every element and cancels. Pushing timing below the RTK floor buys nothing until position improves.

## 1. The paper in a page

### 1.1 Method

The 21 cm signal must be separated from foregrounds 10^4 times brighter (§1). Foregrounds are spectrally smooth and
sit at low delay (low k∥). An instrument's chromatic response moves them to higher delays, where the signal is.

**Delay is a length.** A ripple of period δf (or a delay τ = 1/δf) is a path-length difference L = cτ. A reflector at
distance D gives a ripple of period c/2D (§2.1.4, §2.4).

**The steps of the argument:**
1. Take a theory model (ZEUS21: fiducial, and X-ray luminosity ÷3) and convert its power spectrum to observer's delay
   for one short baseline (28 m, HERA-like, 60-200 MHz; Fig 6).
2. **Bound the delays that matter.**
   - Below: the foreground horizon of the baseline, about 65-95 ns.
   - Above: where the signal falls below a realistic noise level (a two-year HERA integration, Breitman et al. 2024).

   The result is a **delay window** (Fig 7), about 100-500 ns (2-10 MHz). All systematics in it must be shown,
   by measurement, to be below the noise.
3. **For global experiments,** take the spectral scale needed to rule out a sharp feature like EDGES's trough
   (Fig 4): "resolve all doubts about ripple on scales at least up to 1 MHz if not faster" (§2.3.1).
4. **Convert delay to an effective antenna size D, then to a far-field distance:**

   **R ≳ 2D²/λ** (eq. 1)

   This step is independent of any detailed simulation. The paper's point is that reflections and coupling make the
   effective antenna far larger than its aperture.
5. **Compare that distance with drone heights** (US limit 121 m; best commercial drones about 5 km).

### 1.2 Key equations and numbers

| Quantity | Paper's value | Where |
|---|---|---|
| Foreground / 21 cm brightness | 10^4 (spectral dynamic range "better than ten thousand") | abstract, §1 |
| Ripple that is already a leading systematic | 0.1 % at cosmological scales (Lanman & Pober 2019) | §2.2.2 |
| Beam amplitude accuracy needed | "a few hundredths of a percent" (Jacobs 2017; Shaw 2015; Ewall-Wice 2017) | §4 |
| A looser view, cited and questioned | 1 % main lobe, 10 % sidelobes (Ewall-Wice 2020) | §1.3 |
| Fornax A example | 750 Jy; 0.1 % beam error leaves 750 mJy. Random per channel that is ~3×10^5 mK², against a forecast never above 200 mK²: "1000× brighter" | §2.2.1 |
| Delay window, HERA-like | 100-500 ns (2-10 MHz); lower edge 65-95 ns (28 m horizon); upper edge 180-380 ns depending on z | Figs 6, 7; §2.3.2 |
| Global signal | ≥ 1 MHz (1 µs). Models put most power below 1/20 MHz (50 ns); the EDGES flattened Gaussian extends to ~100 ns at the 10 mK noise | Fig 4, §2.3.1 |
| Summary of scales | "1 and 20 MHz across the 50 to 200 MHz cosmology band"; "physical scales up to 100 m" | §5 |
| Instrument scales | HERA core 300 m (1 MHz); MWA hex 70 m (4.3 MHz); EDGES ground plane 50 m (6 MHz) | Table 1 |
| Table 2: EDGES | 1 MHz, 300 m path, far field 7.5-30 km (from the trough's slope) | Table 2 |
| Table 2: HERA | 3 MHz, 100 m path, far field 0.9-3.6 km (the largest detectable k∥) | Table 2 |
| k∥ = 0.25 / 0.05 h Mpc⁻¹ | far field 4.8 km / 190 m in Fig 10 (76 km / 800 m in the text: see 1.4) | Fig 10, §2.4 |
| Far fields across the cosmic dawn and EoR bands | "30 to 150 km"; "between 1000 [m] and 126 km depending on instrument" | §2.4 |
| Timing | portable GPSDOs gave errors "equivalent to more than 45° of phase, well beyond the usually accepted 22.5°", degrading beyond a minute (Makhija 2024) | §3.3 |
| Best drone beam map so far | 137 MHz, CW, short dipole; error bars 2 % or better against ORBCOMM (Jacobs 2017) | §3.2 |

**What the paper does not compute.** It does not treat CHIME- or HIRAX-type instruments: CHIME appears only in the
review, and HIRAX only in the references. The table in section 4.3 applies its eq. 1 to them; that extension is ours,
not the paper's.

### 1.3 Near field, far field and drones

- **Everything that matters is in the near field** (§2.4, §5). A 1 MHz ripple is a 300 m path, or a reflector 150 m
  away.
  - At 50-200 MHz that puts the far field at 7.5-30 km (D = 150 m) or 30-120 km (D = 300 m).
  - Drones at legal heights, and ground transmitters below the horizon, are "decidedly inside the near field".
- **The ways to measure in the near field** (§3.3):
  - a VNA probe on a cable (Punzet 2022, Mauermayer 2022). It gives true phase, but the tether limits the scan to a
    small volume;
  - a reference antenna (Ciorba 2019, 2022). The drone flew at 10 λ, phase agreed within 3 %, and local interference
    prevented amplitude;
  - near-field focusing (Virone 2021). It fails at large angles and does not remove passive path differences;
  - differential methods, in frequency or position;
  - a **PRN-coded carrier with synchronised clocks** (Bhopi 2023, 2026). Correlation gives unbiased SNR and averages
    down the drone's own RFI, but clock instability beyond about 1 s prevented absolute phase.
- **The paper's proposal** (§4) is to combine a PRN calibrator with a reference antenna:
  - the reference antenna's correlation measures the calibrator's clock;
  - the PRN system measures the calibrator's beam;
  - the reference antenna itself must be built to minimise its own large-scale phase structure.

  If phase capture proves brittle, phaseless multi-surface methods follow. They need longer flights and repeatable
  positioning.
- **The probe matters.** An ungimballed transmit antenna on the drone changes orientation relative to the AUT, so its
  own pattern must be known (§3.2).
- **The horizon** sets the edge of the wedge and the mutual coupling. The paper calls it "of particular interest" (§3.1).

### 1.4 Where the paper's numbers disagree with each other

These do not change its conclusion, which holds by one to three orders of magnitude. They do change individual
far-field numbers by up to 16×.

- **D is half the path in some places and the whole path in others.**
  - §2.1.4 gives the ripple period of a reflector at distance D as c/2D. §2.4 defines D as the whole path (df = c/D).
  - Table 2 and Fig 10 use D = cτ/2. `jacobs_requirements.py` reproduces Fig 10 exactly: 4.77 km and 0.19 km.
  - Fig 9's 10 MHz and 20 MHz curves use D = cτ (1.42 km and 355 m at z = 5), but its 1 MHz curve uses cτ/2 (36 km).
    That is a factor of 4 between curves.
- **The text's far fields for k∥ = 0.25 / 0.05 h Mpc⁻¹ (76 km and 800 m) are not Fig 10's (4.8 km and 190 m).** The
  800 m matches D = cτ. The 76 km matches neither convention.
- **§2.3.3 mixes its units:** "the fastest spectral scale ... around 1 MHz or 100 ns and the slowest 500 ns". But 1 MHz
  is 1000 ns, and 100 ns is 10 MHz. Read with Fig 7 and §5, the windows are:
  - 100-500 ns for a HERA-like array;
  - up to 1 µs for a global experiment;
  - 50 ns-1 µs as the envelope.
- **Fig 5's caption** maps a 300 m reflection at z = 20 to k∥ = 0.0055 h Mpc⁻¹. The standard conversion, and the
  paper's own Fig 3 axis, give 0.36 h Mpc⁻¹ (1 µs at z = 20).

This note uses D = cτ/2 (the reflector's distance), as Table 2 and Fig 10 do, and says so wherever it matters.

## 2. Converting the units

### 2.1 Delay, spectral period, length, k∥ and far field

k∥ = 2π f21 H0 E(z) τ / (c (1+z)²), with Ωm = 0.315. The far field R uses D = cτ/2.

| Delay | Ripple period | Path | Reflector distance | k∥ at 150 MHz (z 8.5) | k∥ at 600 MHz (z 1.4) | R at 150 MHz | R at 600 MHz |
|---|---|---|---|---|---|---|---|
| 20 ns | 50 MHz | 6 m | 3 m | 0.011 | 0.023 | 9 m | 36 m |
| 50 ns | 20 MHz | 15 m | 7.5 m | 0.027 | 0.059 | 56 m | 225 m |
| 100 ns | 10 MHz | 30 m | 15 m | 0.054 | 0.117 | 225 m | 0.9 km |
| 200 ns | 5 MHz | 60 m | 30 m | 0.109 | 0.234 | 0.9 km | 3.6 km |
| 500 ns | 2 MHz | 150 m | 75 m | 0.272 | 0.586 | 5.6 km | 22 km |
| 1 µs | 1 MHz | 300 m | 150 m | 0.544 | 1.17 | 22 km | 90 km |
| 2 µs | 0.5 MHz | 600 m | 300 m | 1.09 | 2.34 | 90 km | 360 km |

At fixed k∥ the EoR-era far field barely depends on redshift: k∥ = 0.25 gives 4.7-4.8 km for every z from 5 to 25.

### 2.2 Fractions, dB and degrees

The paper's levels are fractions of a brightness, which is a power. A magnitude ripple in dB is the same number in field
and in power. A phase ripple of φ rad enters a cross-correlation as a fraction φ.

| Level | Meaning in the paper | As magnitude ripple | As phase ripple |
|---|---|---|---|
| 10^-2 | 1 % main-lobe error (Ewall-Wice 2020) | 0.043 dB | 0.57° |
| 10^-3 | 0.1 % ripple: already a leading systematic | 0.0043 dB | 0.057° |
| 3×10^-4 | "a few hundredths of a percent" | 0.0013 dB | 0.017° |
| 10^-4 | spectral dynamic range 10^4 | 0.00043 dB | 0.0057° |

For comparison, our whole-chain lab-to-flight figure, 0.03 dB and 1.4-3.8° at 1.5 GHz, is 0.35 % in field and
0.024-0.066 rad. **If it all sat at one delay inside the window it would fail by 3-700×.** It does not (section 3,
rows 2-3).

### 2.3 Timing as phase

δφ = 360 f δt. The paper's 22.5° rule allows the timing errors below. Our terms are shown as phase in
[`jacobs_phase_budget.png`](../images/research/jacobs_phase_budget.png).

| f | 22.5° allows | RTK 2 cm (66.7 ps) | RTK 1 cm | GNSS clock residual 3-17 ps | the pod, lab to flight, 2.6-7 ps |
|---|---|---|---|---|---|
| 50 MHz | 1250 ps | 1.2° | 0.6° | 0.05-0.31° | 0.05-0.13° |
| 150 MHz | 417 ps | 3.6° | 1.8° | 0.16-0.92° | 0.14-0.38° |
| 400 MHz | 156 ps | 9.6° | 4.8° | 0.43-2.5° | 0.37-1.0° |
| 800 MHz | 78 ps | 19.2° | 9.6° | 0.86-4.9° | 0.75-2.0° |
| 1420 MHz | 44 ps | 34.1° | 17.1° | 1.5-8.7° | 1.3-3.6° |
| 1875 MHz | 33 ps | 45.0° | 22.6° | 2.0-11.5° | 1.8-4.7° |

- RTK at 2 cm crosses 22.5° at 937 MHz and 10° at 416 MHz.
- RTK at 1 cm crosses 22.5° at 1.87 GHz and 10° at 832 MHz.
- **The per-sample 3×10^-4 rad is 0.32 ps at 150 MHz and 0.034 ps at 1420 MHz. No clock or position system reaches that
  for a single sample.** The level must come from averaging and differencing (section 4.2).

![timing and position as phase](../images/research/jacobs_phase_budget.png)

### 2.4 What cancels and what does not

The drone measures H(x, f) = V_received / V_transmitted at each position x. Write the error in our knowledge of the
transmitted spectrum as ε(f, t).

- **If ε is constant over a map, it multiplies every direction alike.** The normalised beam shape doesn't see it. Any
  error in it is a bandpass error, which the telescope's own calibration (sky or redundant) solves anyway.
  - It matters only where an absolute gain spectrum is wanted.
- **If ε changes during a map, or between the flights of one map, it becomes a position-dependent error.** The NF2FF
  sum then gives it the scan geometry's delays (path differences across a 100-300 m scan are hundreds of ns).
  - Its fraction, not its own delay, then sets its size in the far field.
  - The change in our spectrum's shape must therefore be small at delays in the window.
  - A smooth change, such as a gain step between flights, must still be small *as a fraction*, unless it is solved
    for.
- **Clock errors common to every element** cancel in comparisons between elements, and so in measurements of beam
  non-redundancy and mutual coupling.
  - Drone position errors almost cancel too. Two elements a baseline b apart at range R see a differential path of
    |δr|·b/R: for b = 14.6 m and R = 100 m, 0.15 of the error.

## 3. The overlap table

**Confidence:**
- **M:** measured.
- **S:** simulated (the sim/ models).
- **B:** a bound from data-sheet limits.
- **E:** an estimate.

**Mapping to the paper:**
- **direct:** the same quantity.
- **approx.:** a translation with an assumption, given in the row.
- **N/A:** the paper sets no requirement.

| # | Requirement (paper) | Our property | Our number (confidence) | Margin or shortfall | Mapping |
|---|---|---|---|---|---|
| 1 | Systematics below noise in the 50-1000 ns window; 10^-3 to 10^-4 (§2.2.2, §2.3, abstract) | **Absolute** spectral shape of the source | The pattern's line-to-line structure is 0.5-1.6 dB rms a line, about 0.15-0.2 dB per delay bin in 100-500 ns. It is known exactly, being digital. The filter chain's shape, its mean delay removed, is 3×10^-4 dB (A, 100-200 MHz), 7×10^-5 dB (B) and 1.3×10^-3 dB (C) at 100-500 ns (S) | **Not a requirement.** It is divided out: the lab calibration measures it per line, and the correlation receiver uses the pattern itself. Absolute flatness costs only SNR in weak lines (the designed pattern's weakest is -6 dB) | approx.: a source error fixed over a map is direction-independent (section 2.4) |
| 2 | Same window and levels | Lab-to-flight **change** of the filter chains (+0.92 °C: THERMAL_LAYOUT s84 worst) | In 100-500 ns: A 5×10^-7 dB; B and D < 10^-7 dB; C 2.6×10^-5 dB, all from the B8666 model. Largest change anywhere in band: 0.0005 (A), 0.001 (B), 0.0019 (C) and 0.0014 dB (D) (S). Figure: `jacobs_delay_budget.png` | **Passes by about 17× (C), 900× (A) and more than 4000× (B, D)** at the 10^-4 line. Limit: the vendor files' 10-50 MHz steps cannot show fine ripple (row 5) | direct, once in dB and delay |
| 3 | Same | Whole chain lab to flight: 0.03 dB RSS (0.047 summed); 1.4-3.8° at 1.5 GHz (consigned_parts/README.md) | Magnitude: switch, attenuator and flip-flop swing drift, flat across each band. Phase: the clock chain, the flip-flop's clock-to-Q, the SMA and the rails, all pure delays (2.6-7 ps) (S/B) | **Effectively zero inside the window**: a gain offset and a ps delay lie inside the window's main lobe (4/B: 10-40 ns). **But between flights it must be tied** (row 15) | approx.: spectral shape versus overall level |
| 4 | Same | **Duty-cycle distortion (DCD) drift** of the NB7V52M: rising against falling edge timing | Per 0.1 ps of DCD change: 2.1×10^-4 dB per line in A (low-band pattern), 1.2×10^-3 dB in B, 1.8×10^-3 dB in C; per delay bin 4.6×10^-5 (A), 1.3×10^-4 (B), 1.9×10^-4 dB rms (C). White over all delays (S; the formula checked against an oversampled waveform). **The coefficient is unpublished.** If DCD drift were 10 % of the clock-to-Q bound (1.2 ps/°C), it would be 0.11 ps over 0.92 °C (E) | Allowed at the 10^-4 line: **0.94 ps (A), 0.64 ps (cosmic dawn), 0.33 ps (B), 0.23 ps (C, and dual-pol B)**. At the 0.1 % line, 10× more. Probably met; unknown | direct |
| 5 | Same | Unmodelled fine ripple of the parts: the B8666 SAW, the ceramic notch, the LTCC packages | Not in any model: the data are 10-50 MHz steps or digitised curves. Rule: a part whose response shifts in frequency by δf changes a ripple at delay τ by a fraction 2πτδf. B8666 (-30 ppm/°C, 39 kHz over 0.92 °C at 1.42 GHz): 0.025 of it at 100 ns, 0.25 at 1 µs. LTCC (-200 ppm/°C at 1 GHz): 0.12 at 100 ns, 1.2 at 1 µs | To stay under 4.3×10^-4 dB, the B8666's own ripple at 500 ns-1 µs must be **≤ 0.002-0.004 dB**. An LTCC part's must be ≤ 0.0004-0.0008 dB; physically it has none at µs delays, having mm-scale structures, but measure it. **Unknown; measure** | direct |
| 6 | Delay scales of 50-1000 ns must be characterised (Fig 7, §5) | Group delay and ringing of our own filters | In-band mean group delay 0.8-5.6 ns; peak-to-peak 0.2-1.4 ns (19 ns over A's 15-85 MHz, at its 10 MHz edge). Impulse-response tail relative to its peak: A-1 1.5 % at 100 ns and 1.5×10^-4 at 500 ns (the 10 MHz high-pass); B-1 3.5×10^-5 at 100 ns; C-4 and D-1 at most 1.4×10^-3 beyond 50 ns, which is below their models' own numerical floor (~7×10^-3), so not resolved (S) | Our intrinsic delays are 1-2 orders below the window, except throw A's 10 MHz edge, which rings into it. That is stable and calibrated (row 2) | direct |
| 7 | Characterise delays up to ~1 µs (global; HERA's 300 m core), and 2 µs for a reflector 300 m away (EDGES's hut) | **The pattern's alias delay** = 1 / line spacing | 6000 bits: 625 kHz, 1.6 µs. Dual-pol pattern_A / pattern_B: 1.25 MHz a polarisation, **0.8 µs**. N = 9600 (CHIME's channels): 2.56 µs (S) | **Short for dual-pol (0.8 < 1 µs). Marginal for 6000 bits** (1.6 µs; reflections beyond it fold into the window). Fix: N ≥ 15,000 (4 µs), or ≥ 30,000 for dual-pol. BRAM holds 1.2 Mbit a lane (Prompt 12) | direct |
| 8 | Delay resolution fine enough to separate the window from the foreground (horizon 65-95 ns) | Band width B; the Blackman-Harris main lobe 4/B | A 340 MHz, B 900 MHz, C 975 MHz, D 1675 MHz: far finer than needed. The HI line alone (27 MHz) gives a 148 ns main lobe, so it cannot use the paper's window as such (S) | Passes, except as a 27 MHz HI-only band | direct |
| 9 | Frequency coverage: 50-200 MHz cosmic dawn and EoR (§2.4); "10-600 MHz" high-z 21 cm (§3.2) | Throws A-D | A 10-350 MHz covers EDGES, HERA, MWA, LWA, REACH and SARAS. B 200-1100 MHz covers CHIME, HIRAX and CHORD-low. C and D cover L band. GNSS gaps: the pattern's notches at L1/L2/L5 ±12 MHz (-22 dBc), and the stop band at 1559-1610 MHz in C and D (S) | **Passes** for every instrument the paper names. The GNSS gaps fall only at L band, outside the paper's subject | direct |
| 10 | Timing: 22.5° "usually accepted"; GPSDOs fail at >45° beyond a minute (§3.3) | GPSDO short term; GNSS carrier-phase correction; pod drift | GPSDO pair: 0.09-0.92 ps over 1-100 ms, 8.3 ps at 1 s, 89-172 ns over 30-60 min, uncorrected (**M**). After GNSS correction, 3-17 ps (S, predicted, not demonstrated). The pod: 2.6-7 ps lab to flight (S/B) | Corrected: **passes 22.5° by 25-160× at 150 MHz and by 2.6-17× at 1420 MHz.** Uncorrected over a flight: fails by 10^3-10^5. The paper's failure mode (Bhopi: instability beyond 1 s) is the one the GNSS correction addresses | approx.: 22.5° is a rule of thumb, not derived |
| 11 | Same 22.5° | RTK position, 1-2 cm | 33-67 ps: 1.8-3.6° at 150 MHz, 9.6-19° at 800 MHz, 17-34° at 1420 MHz (E; Phase_Coherence_Schemes) | **Passes below 940 MHz (2 cm) or 1.87 GHz (1 cm). Fails at the top of C and D with 2 cm.** Vibration of about 2 mm is a further 0.36° at 150 MHz and 3.6° at 1.5 GHz per sample, partly averaged. (Phase_Coherence_Schemes.md gives 63°; (2π f/c)·2 mm is 0.063 rad, i.e. 3.6°) | approx. |
| 12 | "A few hundredths of a percent" (3×10^-4) beam accuracy (§4) | Per-sample phase error after NF2FF | Per sample at 150 MHz: RTK 0.03-0.06 rad; clock 0.003-0.016 rad (E) | **Fails by 100-200× per sample.** It must come from averaging many independent errors (RTK errors stay correlated for minutes, so a 30 min flight gives only ~30-100), from differencing (element to element, about 0.15× of it), or from self-calibration (section 4.2) | approx.: the NF2FF error propagation is not modelled here or in the paper |
| 13 | Measure in the near field (§2.4, §5). Effective sizes of 50-300 m put the far field at 0.8-120 km | Flight envelope; a coded, timed source with magnitude and phase | ≤ 122 m up, ≤ 244 m out, slant range ~270 m (Phase_Coherence_Schemes). Magnitude and absolute phase by design (S/E) | **The approach fits the paper's prescription.** The drone is in the near field of everything that matters. Even single elements' far fields lie above our 122 m ceiling: HIRAX 6 m at 800 MHz, 192 m; HERA 14 m at 200 MHz, 261 m; CHIME's 20 m cylinder width, 1-2 km | direct |
| 14 | Scan the effective aperture; the horizon response matters most (§3.1, §3.3) | Scan geometry | Not part of the pod's design. A planar scan at 100 m over a 300 m aperture, 490 m wide, reconstructs only out to about 43° from zenith (E) | **Shortfall**: horizon coverage for D ≥ 100 m cannot be had from 122 m. Fits for single elements and small groups (a hemisphere of 60-120 m radius) | approx. |
| 15 | Combine maps from many flights at 10^-3-10^-4 (implied; §4's "longer flight durations and more repeatable positioning") | Flight-to-flight repeatability of gain and phase | Lab to flight: 0.03 dB and 1.4-3.8° at 1.5 GHz (0.14-0.38° at 150 MHz, these being delays) (S/B). Within a day the zone's offset moves far less than its 0.92 °C worst case (E) | **0.03 dB against 0.0043 / 0.0013 dB: 7-23× short. Phase at 150 MHz is 2.4-6.6×10^-3 rad: 8-22× short of 3×10^-4.** Close it with tie points, a hover reference, or overlapping tracks (section 5) | approx. |
| 16 | Know the transmit probe's pattern when it isn't gimballed (§3.2) | BicoLOG 30100: 350 × 160 × 140 mm, rated 30 MHz-1 GHz | Its intrinsic delay structure is < 2 ns (0.35 m), plus the drone frame (~1 m, a few ns). Pattern and polarisation not yet measured (E) | Its structure is far below the window, which is good. **Its angular pattern is a gap**: probe correction must be measured, and above 1 GHz and below 30 MHz it is off its rating | direct |
| 17 | (none: the paper is silent on polarisation) | Two outputs; orthogonal patterns (even and odd lines) | Each polarisation on 1.25 MHz lines (row 7). A/B channel difference on one board: ±1-2 dB, ±15-27° at the worst frequency (PATH_MODEL 10.3, S); each channel calibrated | **N/A in the paper.** Calibrate the two channels' relative response per line; lengthen the patterns | N/A |
| 18 | Spectral dynamic range of 10^4 (abstract) | Out-of-band rejection; the pattern's quantisation noise 20-25 dB down; images | Images at 2.5-3.7 GHz rejected 41-58 dB on the worst board (integrated_filters 3.2-3.5). Aliased by the 4 GSPS RFSoC, -61 dB per line (link_quality.out, S). Quantisation noise -70 to -75 dBm/MHz out of band | **Mostly N/A.** The paper's dynamic range is spectral structure on the sky, not interference. Two real links: (a) in a direct-sampling receiver, images fold onto *other* comb lines, a white per-line error. At -61 dB (9×10^-4) that is near the strict line for the ground RFSoC, so its anti-alias filter must add ≥ 20 dB. The AUT's own analog filter normally removes it. (b) Row 19 | approx. |
| 19 | Implied: the AUT's own chain must not add structure | Signal level at the AUT; attenuator 0-31.75 dB | Estimate, at 150 MHz, 100 m, -42 dBm a line (README's low band), BicoLOG -5 dBi (assumed), a 25 dBi dish on axis, T_sys 400 K: the comb arrives ~37 dB above the 100 MHz sky-noise power (E) | Intermodulation products land **on the comb's own lines**, indistinguishable from signal and varying with the beam. Keep IM3 ≤ -80 dBc: attenuate 20-30 dB near the main lobe, and **hold one attenuator state through a map** | approx. |
| 20 | Measurement noise below the systematics to verify (§3.1: "at a low enough level") | SNR a line | Same estimate: per line per 10 ms, about 75 dB on axis and 35 dB at -40 dB sidelobes before attenuation (E) | Ample on axis. Near the horizon, 10^-3-10^-4 needs averaging of 10^2-10^4 samples a direction | approx. |
| 21 | (implied by "HI" work, not the paper's) | HI-band tilt in C and D | C-4 0.36 dB, D-1 0.64 dB over 1400-1427 MHz. Tilt change over +0.92 °C: 1.3×10^-4 dB (C-4), 1.0×10^-4 dB (D-1) (S) | **Doesn't matter**: smooth, calibrated, and stable to 10^-4 dB | N/A (paper) |
| 22 | (implied) | Board-to-board spread | ±0.2-0.4 dB in band (integrated chains; PATH_MODEL ±0.3-0.8 dB) (S) | N/A: every board and channel is calibrated on its own | N/A |

### The delay-domain picture

![delay budget](../images/research/jacobs_delay_budget.png)

**How to read it.**
- The y axis is the amplitude of an equivalent sinusoidal ripple at each delay: the Blackman-Harris delay transform
  across one instrument's band.
- The horizontal lines are the paper's three levels.
- The shading marks the paper's windows. The hatched strip is the window function's own main lobe, where a smooth
  shape, a gain offset or a delay lands.
- **Green:** the absolute source spectrum, dominated by the pattern's line-to-line structure. It is far above every
  line, and that doesn't matter, because it is known exactly.
- **Light blue:** the filter chain's shape. It meets the levels outside the main lobe even uncalibrated, except in C,
  where it is 1.3×10^-3 dB at 100-500 ns.
- **Dark blue:** the chain's lab-to-flight change, orders of magnitude below.
- **Orange:** 0.1 ps of duty-cycle drift. It is the one term that sits flat across all delays.
- **C's spike at 690 ns** comes from the B8666 model's minimum-phase grid (0.73 MHz). It is not physics.

## 4. Where the scheme fits, where it falls short, what would close the gap

### 4.1 Fits well

- **The architecture is what the paper asks for.** Its conclusion is a near-field measurement of magnitude and absolute
  phase, with a coded signal and synchronised clocks, cross-checked against a reference antenna (§3.3, §4).
  - That is this pod (a retimed, GPSDO-locked, periodic coded comb) with the ground RFSoC and its reference antenna, the
    GNSS carrier-phase post-processing, and RTK.
  - The paper's named failure, clock instability beyond about 1 s (Bhopi 2026), is the problem Scheme 4 targets. The
    pod-side GNSS sampler of Response 14, clocked from the transmit fanout, would observe the PLL and fanout drifts
    directly. Those are the largest unpublished phase terms in the lab-to-flight budget.
- **"Stability, not flatness" (PLAN.md 6.1) is the right design rule for this paper.**
  - The passive path's modelled change inside the window is 17-4000× below the strictest level.
  - Every element that drifts is physically short (≤ 10 ns of delay), except the SAW part and the flip-flop's edges.
  - The thermal zone's work therefore lands where the paper cares about it.
- **The source is physically small.** Pod, cable, BicoLOG and drone are all under about 1 m. Their own spectral
  structure is all below about 10 ns, outside the 50-1000 ns window. The things the paper says matter (reflections and
  coupling at 15-150 m) are on the telescope's side.
- **Frequency coverage** matches every instrument the paper discusses: throw A for EoR and global experiments, B for
  CHIME/HIRAX.
- **The correlation receiver's advantages** that the paper credits to PRN systems hold here: unbiased SNR, and the
  drone's own RFI averaged down. The comb can also be placed on the AUT's channel centres (CHIME: N = 9600).
- **For measurements relative to the array,** which the paper emphasises (non-redundancy, mutual coupling), the clock
  error is common to every element and cancels. The position error falls to about b/R of itself.

### 4.2 Falls short, or not designed for

1. **Alias delay** (row 7). The 6000-bit and dual-pol patterns repeat too often for 1-2 µs structure.
   - Folding is the worse problem: a reflection at 2.7 µs (a building 400 m away) lands at 1.1 µs (6000 bits) or
     0.3 µs (dual-pol), inside the window.
   - This is the easiest gap to close (section 5, H1).
2. **Duty-cycle drift** (row 4). Its coefficient is unpublished, and it is the only source term white in delay. Measure
   it.
3. **Fine ripple of the SAW** (row 5). The B8666's frequency shift with temperature scales any µs-scale ripple it has by
   0.25. Its S-parameters at fine resolution are needed. D-1 has no SAW and is the fallback for L-band work at this
   level.
4. **Position, as a fraction** (row 12). RTK passes the 22.5° rule below about 940 MHz. It is two orders short of
   3×10^-4 per sample, and RTK errors stay correlated for minutes, so averaging buys less than √N suggests. What closes
   it:
   - **element-to-element (differential) beams**, which suppress the error by b/R;
   - **a reference antenna** (the paper's §4);
   - **self-calibrating the position from the array.** With N elements and a wideband signal, the geometric delays to
     each element over-determine the drone's 3D position. At 70 dB SNR and ~100 MHz of bandwidth, a single delay is
     good to about 1 ps, or 0.3 mm. The catch is that each element's own direction-dependent delay is part of the
     beam being measured, so the solution must be a joint fit. Worth a study; not done here.
5. **Flight-to-flight ties** (row 15). A map of a 100-300 m aperture at λ/2 sampling needs hours of flying (E: about
   7 h for CHIME at 800 MHz). Each flight's source offset, 0.03 dB and 1-3°, then becomes a position-dependent error.
   The lab calibration alone is 7-23× too coarse to stitch them. A hover over a fixed reference at the start, middle
   and end of each flight measures the offset per line at very high SNR.
6. **Scan geometry and horizon** (row 14). For effective sizes of 100-300 m the horizon response, which the paper
   singles out, is beyond a 122 m ceiling with any planar or hemispherical scan. The options:
   - map elements and small groups completely (hemispheres of 60-120 m radius suit 6-14 m dishes and their
     neighbours);
   - complement them with low-elevation measurements from ground or mast transmitters, also in the near field;
   - use models for the largest scales.

   **The reactive near field at throw A's bottom:** at 10 MHz λ is 30 m, so 120 m is only 4 λ. Ciorba's 10 λ means
   300 m. Measurements below about 25-30 MHz from legal heights are in the radiating near field at best.
7. **The probe** (row 16). The BicoLOG's angular pattern, polarisation and phase centre, and the drone frame's
   scattering, are not characterised. The design has no attitude log feeding probe correction.
8. **The AUT's linearity** (row 19). Comb intermodulation lands on comb lines. Hold one attenuator state through a map,
   or calibrate every state used. The PE43711's states differ by tenths of a dB and degrees, smoothly.

### 4.3 The near-field question with our distances

![far field](../images/research/jacobs_far_field.png)

| Effective size (paper's method; D = cτ/2 where from a delay) | Band | Far field | Our slant range (≤ ~270 m) |
|---|---|---|---|
| HERA 14 m dish | 50-250 MHz | 65-327 m | overhead far field (≤ 122 m) only below ~93 MHz; near field above |
| HERA, Table 2 (3 MHz: D = 50 m) | 50-200 MHz | 0.83-3.3 km | near field, 3-12× |
| HERA core 300 m | 50-200 MHz | 30-120 km | near field, 100-450× |
| EDGES 1 MHz (D = 150 m) | 50-200 MHz | 7.5-30 km | near field, 30-110× |
| EDGES3 ground plane 50 m | 50-200 MHz | 0.83-3.3 km | near field |
| MWA Phase II hex ~70 m | 70-300 MHz | 2.3-9.8 km | near field |
| HIRAX / CHORD 6 m dish | 400-800 MHz | 96-192 m | at the boundary |
| CHORD 6 m dish at 1.5 GHz | 1.5 GHz | 360 m | near field |
| CHIME cylinder, 20 m wide / 100 m long | 400-800 MHz | 1.1-2.1 km / 27-53 km | near field |
| HIRAX-256, about 16 × 16 at 7 m (~112 m) | 400-800 MHz | 33-67 km | near field |
| Intensity mapping, BAO-scale k∥ 0.05-0.2 h Mpc⁻¹ at z 0.8-2.5 (34-218 ns) | 406-789 MHz | 0.14-2.9 km | near field (this row extends the paper's method) |
| The BicoLOG 30100 (0.35 m) as a source | 30 MHz-1 GHz | < 1 m | the probe is a point source |

**Verdict.**
- The paper's conclusion holds for every instrument this pod serves, and for single CHIME/HIRAX-class elements. The
  pod's scheme is a near-field scheme by design, so there is no conflict.
- The paper's Table 2 and Fig 10 numbers stand once D = cτ/2 is used throughout.

## 5. Recommendations, in priority order

### Hardware and gateware

- **H1. Lengthen the patterns** (closes row 7; cost: BRAM and gateware).
  - For one polarisation, use **N ≥ 15,000 bits** (alias ≥ 4 µs, lines ≤ 250 kHz). For the dual-pol pair, use
    **N ≥ 30,000** (≥ 4 µs a polarisation).
  - For CHIME, 19,200 bits gives 195 kHz lines, two to each 390.625 kHz channel, and 5.1 µs. As a dual-pol pair it
    gives each polarisation one line a channel and 2.56 µs.
  - The gateware's loopback search (all rotations) and the PPS phase register (modulo 6000) need the changes noted in
    Response 12.
  - The ground receiver's fold buffer must match the new period.
- **H2. Measure the NB7V52M's duty-cycle distortion against the zone's set point (63-67 °C) and +2V5_CML (±2 %) on
  board 1** (row 4).
  - Measure it per comb line, with the pattern running. A VNA sweep with a CW tone cannot see it.
  - Pass levels: ≤ 0.9 ps in throw A, ≤ 0.33 ps in B, ≤ 0.23 ps in C over the flight's range of zone offsets (the
    10^-4 line), or ten times these at 0.1 %.
  - Do it with the delay and swing measurements consigned_parts already asks for: one bench setup.
- **H3. Get fine-resolution data on the B8666 before committing C-4 for science at the 10^-4 level** (row 5).
  - Ask for S-parameters at ≤ 100 kHz steps and at two temperatures, or measure samples.
  - Requirement: in-band ripple at 0.5-1 µs delays ≤ 0.002-0.004 dB.
  - If it fails, C-3 (two N016MD9S, no SAW) or D-1 avoids the SAW. The cost is 0.2 dB more HI tilt (which doesn't
    matter, row 21) and 0.4 dB more loss.
- **H4. Leave flatness alone.**
  - The paper gives no reason to flatten any band, the HI tilt included, or to tighten parts for board-to-board spread.
  - Spend effort on stability and knowledge instead. Today's thermal zone, holding ±0.92 °C, already exceeds the paper's
    need on the passive path by 17-4000×. Its value is in the active terms: flip-flop swing, delays, and DCD.
- **H5. The GNSS-timing target.**
  - Keep tens of ps for C and D (22.5° at 1420 MHz is 44 ps). For A it may be relaxed to about 100-400 ps.
  - Below RTK's 33-67 ps, timing buys nothing until position improves: improve position first (vibration isolation,
    IMU trajectory, array self-calibration).
  - For array-relative maps the clock cancels, and the timing system mainly guards the absolute (single-antenna) maps.
- **H6. Pick one attenuator state per map,** set for the AUT's linearity (row 19), and calibrate each state used.

### Calibration procedure

- **P1. Calibrate per comb line (complex amplitude), with the pattern and attenuator state to be flown, the flight cable
  and adapter, the cover, and the zone at its set point.**
  - Store the per-line reference. That is what is divided out.
  - A swept-CW VNA calibration alone misses the pattern-dependent terms.
- **P2. Tie every flight in the field.**
  - Hover at a fixed point over a reference antenna (or a fixed track) at the start, middle and end of each flight.
  - Solve each flight's per-line gain and phase offset, and its drift during the flight.
  - The SNR there is high: tens of dB a line in milliseconds. This turns the 0.03 dB and 1-3° lab figure into a
    measured, much smaller residual. It is the main procedural lever for row 15.
- **P3. The lab-to-flight interval is not limited by the passive path.**
  - Its change at window delays is ≤ 3×10^-5 dB even over the worst zone offset. Ageing of C0G, LTCC and ceramic
    parts is smaller still, and a SAW's few ppm a year is below its temperature shift.
  - Recalibrate in the lab at the start of each campaign, after any hardware change, connector re-mate or pattern
    change, and whenever board-1 measurements of the active terms (H2) say so.
  - Rely on P2 day to day. Until H2 is done, treat the lab calibration as good for days, not months: the unmeasured
    active terms are the limit.
- **P4. Log the zone's sensors and the detector in flight** (already planned), plus the drone's attitude for probe
  correction. Fit the board-1 coefficients (H2) to correct the residual.
- **P5. Characterise the probe:** the BicoLOG's pattern, polarisation and phase centre on the drone, 30 MHz-1 GHz, and
  above 1 GHz and below 30 MHz where it is off its rating. Use an antenna range, or flights around a reference antenna.
  This is the paper's §3.2 concern.
- **P6. Design scans to the effective aperture.**
  - For single elements and small groups, fly closed hemispheres (60-120 m radius).
  - For larger apertures, fly planar scans at two or more heights, which also supports the paper's phaseless fallback.
  - State the angular range each scan supports.
- **P7. Measure relative to the array where possible** (non-redundancy, coupling). Common clock and position errors
  cancel to first order there. Study array self-calibration of the drone's position (section 4.2, item 4).
- **P8. Put an anti-alias filter on the ground RFSoC's reference channel** that adds ≥ 20 dB at 2.5-3.7 GHz (row 18).

### What would settle the open rows

1. **Board 1, on the bench:** per-line amplitude and phase against zone temperature and the rails, with the pattern
   running (rows 3 and 4).
2. **The makers' or measured S-parameters of the B8666 and N016MD9S at fine steps** (row 5).
3. **The GNSS-timing front-end study's numbers,** when `docs/gnss_timing/FRONTEND.md` exists, and the two-antenna
   Δt test in Phase_Coherence_Schemes.md (row 10).
4. **A hover-reference test flight:** the repeatability of the source's per-line gain and phase between flights
   (row 15).

## Files

- [`sim/jacobs_requirements.py`](../../sim/jacobs_requirements.py): every number marked as from this note, and the
  figures. It runs in about a minute: `~/.local/micromamba/envs/em/bin/python sim/jacobs_requirements.py`. It writes
  `build/jacobs_requirements.json`.
- [`docs/images/research/jacobs_delay_budget.png`](../images/research/jacobs_delay_budget.png),
  [`jacobs_far_field.png`](../images/research/jacobs_far_field.png),
  [`jacobs_phase_budget.png`](../images/research/jacobs_phase_budget.png).
- **Sources for the pod's numbers:**
  - README.md;
  - sim/PATH_MODEL.md (sections 5, 10.3, 10.4);
  - sim/PARTS_STABILITY.md (section 8);
  - sim/consigned_parts/README.md;
  - sim/THERMAL_LAYOUT.md (s84);
  - sim/integrated_filters/README.md (sections 3, 6, 7) and results.json;
  - docs/study/link_quality.out;
  - `~/DroneSDR/GPS-RTK-ZED-F9P-playing/Phase_Coherence_Schemes.md`.
