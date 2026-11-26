# The RF paths as laid: post-layout model, Monte Carlo and temperature

2026-11-22. Jason asked for "extracting an analog model of the signal path traces and parasitic and RF things like
stubbs" and "simulating the RF paths ... many times using the known variation in parameters to get a sense of
magnitude and phase performance", including "variation in the PCB materials and fabrication process as well as
components". This document reports that model. Nothing here is measured.

- [`extract_rf.py`](extract_rf.py) reads the copper and writes `build/rf_extract.json`.
- [`path_model.py`](path_model.py) builds the circuit from it. It compares the circuit with the design, runs the
  Monte Carlo and the temperature drift, and writes `build/path_model.json` and the figures.
  - `--revert branch` writes `build/path_model_branch.json`.
- [`power_paths.py`](power_paths.py) is the rails' Monte Carlo (section 6). It writes `build/power_paths.json`.
- [`refit_layout.py`](refit_layout.py) refits the ladders' values through the rows as laid (section 9).

```
~/.local/micromamba/envs/em/bin/python sim/extract_rf.py --copy     # copies hardware/ to build/ first (2 s)
~/.local/micromamba/envs/em/bin/python sim/path_model.py            # 5 min on 28 cores
~/.local/micromamba/envs/em/bin/python sim/path_model.py --revert branch
```

**Sections 1-8 analyse the router's build of 21:00. Section 10 analyses the coordinator's planned final board, with
the refit values.**

**Inputs: two builds, one refit apart.**
- **The copper** is the router's run of 21:00 (`build/rf_extract_board.kicad_pcb`). Its route report lists 29 nets with
  unrouted connections; one is in the RF (section 1.3).
- **The part values** are `build/filter_bank.json` of 21:15. Eight ladder values on the board are one refit behind:
  - high band: C1, C3, C5;
  - low band: C1, C3, C5, L8, C9.

  The copper and footprints do not depend on the values, so the model uses the current ones.
- **The 10 dB pad** is the board's 95.3 / 71.5 / 95.3 ohm. `part_tempco.json` has since moved it to 75 ohm thin film.
- **Re-run both scripts after every build.** The router lays the shunt parts' connections, and they change from build
  to build.

## Summary

**The copper as laid detunes every filter above 1 GHz. The L band and broadband lose their GNSS stop band.** With
nominal parts, from balun pin 1 to LS5:

| | high band | low band | L band | broadband |
|---|---|---|---|---|
| mean pass-band loss: design / as laid / arms tied (dB) | 2.62 / 4.08 / 3.96 | 1.76 / 1.92 / 1.86 | 3.14 / 10.5 / 5.68 | 1.90 / 3.31 (B 3.04) / 2.45 |
| upper pass-band edge, as laid | 1.25 GHz (1.5 asked) | 240 MHz (-7.5 dB at 250) | holes at 1.05-1.45 GHz | 1.0 GHz (A), 1.2 GHz (B) |
| GNSS 1559-1610 MHz: design / as laid / arms tied (dB) | -16 / -36 / -28 | - | -43.5 / -48 / **-4.4** | -34 / -52 / **-4.0** |
| 2.5-3.7 GHz rejection: design / as laid (dB) | -50 / -33 | -47 / -20 (290 MHz-3 GHz) | -50 / -15 | -54 / -12 |

"Arms tied" is the layout with every shunt part on its node: the router's connections are removed and nothing else
changes.

### Causes

Section 3 lists every frequency range, with the effects that cause it.

- **The router's shunt connections.** In the L-band and broadband rows, four arms per row reach their nodes through
  8-11 mm of 0.15 mm track, some by B.Cu and two vias. That adds 3-6 nH in series with arms of 1.5-4 nH, so their
  resonances fall into the pass band: -40 dB at 1.1-1.3 GHz.
  - In channel A's broadband row the router left L2219 unconnected, so the PS arm L13/C13 is missing.
- **Pads, lands and ground vias,** even with the arms tied:
  - 0402 pads are 0.11 pF each and 0603 pads 0.22 pF, against the design's 0.15 pF a node;
  - an 0402 inductor's lands add 0.31 nH (fitted to openEMS; 0.1-0.3 nH is plausible);
  - each tank part has its own ground via, where the design shares one.

  Together they pull the GNSS arms' zeros from 1585 to 1400 MHz: the pads about 55 MHz, the separate vias about 55 MHz,
  the lands 40-80 MHz.
  - The 0603 pads put a parallel resonance at 0.8-1.2 GHz on the low band's arm nodes, so its 290 MHz-3 GHz rejection
    falls from 47 to 20 dB.
- **The line inside the ladders.** The high band's ladder has 9.2 mm of line between its series parts; the design has
  none. That lowers its upper edge from 1.48 to 1.25 GHz (-28 dB at 1.35 GHz).
- **The rows are longer than fitted.** The switch spacing is 33.5 mm against the fit's 21.5 mm, so each row carries
  12-19 mm more line (section 1.2). It matters only where something else is mismatched.

### Monte Carlo

1000 boards, both channels, with every part and every board-level parameter varied (section 4). The table gives the
in-band 95 % half-width, as the median over each band's 20 report frequencies (the band edge's worst in brackets).
Channel B is similar; its L band and broadband spread up to 1.5x more once each board's delay is removed.

| as laid, channel A | high band | low band | L band (650-1450, 1750-1950) | broadband |
|---|---|---|---|---|
| magnitude (dB) | +-0.58 (7.7 at 1.3-1.4 GHz) | +-0.31 (2.7 at 250 MHz) | +-5.3 (17) | +-0.46 (15 above 1 GHz) |
| phase (deg) | +-17.6 | +-6.6 | +-35 | +-10.3 |
| phase, each board's delay removed (deg) | +-2.3 | +-1.4 | +-10.5 | +-4.3 |
| group delay (ps) | +-97 | +-152 | +-320 | +-243 |
| delay (sigma, ps) | 28 | 83 | 34 | 41 |

**Where the variance comes from.** In band, the parts give 20-55 % of the magnitude variance and 10-40 % of the phase
variance. The rest is the board.
- The laminate's thickness and er dominate the phase: 30-55 % in every band.
- Etch dominates the high band's and L band's magnitude: 40-50 %.
- The one board-level parameter that matters most is the F.Cu-In1 prepreg's thickness (+-10 %): 5-8 deg in the GHz
  bands. Next come er (4.2-4.7), the pads' capacitance and the etch.
- This justifies asking JLCPCB for impedance control: +-5 % on the 0.2104 mm prepreg and +-0.1 on er.

### Temperature

The zone holds +-0.65 C. Within it, the passive path drifts:
- in magnitude, 0.007-0.010 dB/C (0.014 at the 95th percentile of the coefficients' ranges);
- in phase, 0.02-0.05 deg/C (0.06-0.12).

Half the magnitude drift is the PE43711 (0.004 dB/C); most of the rest is the two ADRF5040s.

**Lab calibration against flight, at the jack:**
- **The passive path:** +-0.007 dB and +-0.05 deg in band (+-0.025 dB and +-0.2 deg at the band edges).
- **The SMA jacks,** outside the zone: up to 0.5 deg at 1.5 GHz going from 25 C to -10 C.
- **The rails:** +0.014/-0.009 dB, and under 0.05 deg typical.
- **The chips' delays** set the bound: NB7V52M and LTC6957-2 give up to about +-1 deg at 1.5 GHz over the zone's
  +-0.65 C and the rails. Their data sheets give no coefficient, so this is a bound, not a value.

**So the calibration should hold to about 0.03 dB and 1 deg, set by the active parts.** Measure their delay against
temperature.

## 1. The extraction

`extract_rf.py` reads the board with `tools/sexp.py` and needs no KiCad. It walks each net's copper on every layer.
- **Nodes** are the track ends, the points where one track lands on another's middle, the pad centres and the via
  barrels.
- **Edges** are track pieces. Each has its length outside the net's pads, its width and layer, and the coplanar gap to
  that layer's GND fill: a ray from the track's edge every 0.1 mm, each side.
- **Joins:** tracks overlapping tracks (a fan-out line inside the RF line) and pads overlapping tracks (a stub's root)
  are joined. Vias join layers.
- **The walk** is gen/routes.walk's: at each net, the series part whose far end gets nearer the stop. Traps (L || C)
  are kept as parallel groups. Everything else on a net is a junction, followed through its parts down to ground,
  with the copper between.

### 1.1 Per path (balun pin 1 to the jack; the row; the flip-flop's legs)

| path | line mm | bends | signal vias | series parts | shunt connections, mm of copper | line without coplanar ground, mm |
|---|---|---|---|---|---|---|
| A high band | 61.7 | 2 | 0 | 16 | 14.5 | 3.1 |
| A low band | 40.3 | 2 | 0 | 14 | 13.2 | 3.6 |
| A L band | 42.3 | 2 | 2 | 15 | 49.5 | 4.2 |
| A broadband | 61.8 | 2 | 4 | 15 | 49.1 (L2219 unrouted) | 5.8 |
| B high band | 61.7 | 2 | 0 | 16 | 14.5 | 3.5 |
| B low band | 40.3 | 2 | 0 | 14 | 13.2 | 3.1 |
| B L band | 42.4 | 2 | 2 | 15 | 49.5 | 3.8 |
| B broadband | 61.8 | 2 | 8 | 15 | 49.3 | 11.6 |

- **The gap** is 0.25-0.26 mm wherever the fill comes, as the DRC's 0.25 mm "CPWG gap" rule asks; the median is
  0.261 mm.
  - Beside the stubs, the shunt pads and the switches' corners the line has ground on one side only, for 3-12 mm a
    path.
  - Every pad has In1 under it, except the SMA centre pad (the launch void, as drawn).
- **The flip-flop's legs.** The feed and loopback taps hang on the Q and Q-bar nodes through 0.2 mm router tracks:

  | leg | pin to balun, mm | feed choke's copper | tap resistor's copper |
  |---|---|---|---|
  | A Q | 7.0 | 16.6 mm | 7.7 mm |
  | A Q-bar | 9.7 | 1.05 mm | 6.6 mm |
  | B Q | 9.7 | 24.0 mm (by B.Cu) | 5.7 mm |
  | B Q-bar | 8.8 | 3.5 mm | 0.95 mm |

  Channel B's Q carries 30 mm of open copper on its node. Its source return loss is 8.6-10 dB at 1-1.9 GHz (A:
  12-22 dB), and it reaches the balun 1.8 dB below channel A at 1-1.5 GHz.

### 1.2 The rows against filters_bank.py

filters_bank fits the rows at a switch spacing of 21.5 mm. The board's switches are 33.46 mm apart, centre to centre
(U206 at y 65.35, U207 at y 98.81). The design's ladder is lumped; the board's has line between its series parts.

| row | SW1 pin to the first part, mm | inside the ladder | last part to SW2 pin | total | filters_bank, each end |
|---|---|---|---|---|---|
| A high band (x -9.75) | 12.55 | 9.24 | 18.93 | 40.7 | 12.95 |
| A low band (-3.25) | 4.55 | 7.30 | 7.51 | 19.4 | 1.95 |
| A L band (+3.25) | 5.05 | 7.76 | 8.59 | 21.4 | 3.25 |
| A broadband (+11.5; the fit has 9.75) | 14.80 | 7.76 | 18.30 | 40.9 | 10.95 |
| B (mirrored) | within 0.5 mm of A | | | | |

### 1.3 Things the extraction found

1. **Channel A's broadband: L2219 (the 1.8 nH arm of PS(L13, C13)) is not connected.** It is the route report's
   unrouted `Net-(C2221-Pad1)`.
2. **The router's shunt connections in the GHz rows.** They are 0.15 mm tracks, against the 0.29 mm line:

   | row | arm | copper | layers |
   |---|---|---|---|
   | L band | L2124 (4 nH) | 11.4 mm | B.Cu, two vias |
   | L band | C2126 | 7.9 mm | B.Cu, two vias |
   | L band | L2112 (1.5 nH) | 7.9 mm | F.Cu |
   | L band | L2118 (1.5 nH) | 7.9 mm | F.Cu |
   | broadband | L2225, C2227, L2213, L2207 (channel B: L3219, L3225, L3207, L3213) | 8-11.5 mm each | mostly by B.Cu |

   - The parts sit 3-4 mm along the row from their own node: a node holds a PS arm and a PCT arm, and the series parts
     are only 1.8 mm apart.
   - The high band's and low band's arms are 1.1-1.8 mm from their nodes.
3. **A fan-out via on U?04's RF1 line.** It sits at y 113.95 with a 0.15 mm fan-out track over the 0.29 mm line: a
   0.25 pF barrel stub to B.Cu, left because RF1 is not in routes.RF_PINS.
4. **The DNP amplifier's blocks C?18 and C?19** each leave a 1.05 mm stub and an 0402 pad on the line.
5. **The stub section** is as filters_bank.py models it:
   - pitch 2.0 mm;
   - 0.435 mm of line between neighbouring inductor pads;
   - stubs 9.38, 8.09, 6.99 and 5.73 mm;
   - SW2's RFC to LS1, 0.70 mm (the fit has 1.0).

## 2. The model

**Pieces.** Each piece of a path is a nodal network of every copper node, Kron-reduced to its ports. The pieces are
the flip-flop's legs with the balun, "in", the row, the stub section and "post". They are cascaded with SW1 and SW2
between them.

**The line.** Each piece is a TEM line: rf_lines.cpwg_z0 at its own width and its mean gap (a side without ground
counts as 2 mm). On top of that:
- er falls 0.067 a decade (JLCPCB: 4.6 at 1 MHz, 4.4 high);
- the conductor and dielectric loss are filters_bank's;
- the solder mask adds +12.6 % of eeff, openEMS's figure from sim/em_stubs part 1.

The result is scaled so that the nominal 0.29/0.25 mm line is openEMS's line with mask (the stub section's thru):
**52.1 ohm and eeff 3.48, against rf_lines' 49.8 ohm and 3.13**. B.Cu pieces ride on the bottom prepreg.

**Pads and lands: one fit to openEMS.** Each pad is a capacitance: a CPWG section as wide as the pad, over its
length, at its own measured gap, plus 0.01 pF of solder fillet. The fit, to openEMS's 2-port of the stub section
(section_analyse.py's planes, 0.2-2.6 GHz, S11, S22 and the phase of S21), gives:
- **the pads' scale: x1.06;**
- **each 0402 inductor's lands: 0.31 nH in series.** Murata's value excludes them. rfparts' 0402 capacitor ESL of
  0.30 nH already includes its pads.

The fit's rms error falls from 0.096 to 0.0076. After it the model is within about 1 dB of the EM's return loss and 0.3 deg
of its phase:

| GHz | 0.5 | 1.0 | 1.5 | 1.875 | 2.5 |
|---|---|---|---|---|---|
| S11, model / openEMS (dB) | -26.1 / -27.2 | -18.9 / -19.2 | -15.3 / -15.4 | -14.8 / -14.8 | -12.4 / -12.6 |
| phase of S21, model - openEMS (deg) | 0.07 | 0.21 | 0.33 | 0.30 | -0.29 |

- The openEMS inductor is a lumped element across the pads' 0.38 mm gap, so its current crosses the whole pad. The
  0.31 nH is therefore an upper estimate; 0.1-0.2 nH is likely.
- Section 3 shows the GNSS stop band is lost at any value from 0 to 0.31 nH.

**Parts.**
- **The ladders:** filters_bank.py's models, mapped to the board's references by gen/levels.py's numbering. The
  tolerances and the temperature coefficients are build/part_tempco.json's.
- **LS1-LS5:** filters_bank.STUB_PARTS.
- **Resistors:** rfparts.Resistor.
- **The ESD diode:** 0.05 pF on 0.4 nH.
- **The ground vias:** each ground pad's own vias within 0.6 mm (Johnson's formula over the 0.21 mm to In1, plus
  0.1 nH/mm to the via).
- **Signal vias:** the barrel over the board's layers, and 0.1 pF.
- **The printed stubs:** the line model at their extracted length.
- **The switches:** filters_bank.sw_on_abcd at 65 C.
- **The PE43711 at 0 dB:** a circuit fitted to its data sheet's figure 6 (insertion loss at 25 and 85 C: 0.95 dB at DC,
  1.2 at 1 GHz, 1.5 at 2 GHz) and figure 7 (input return loss about 20 dB).
- **The ETC1-1-13:** three coupled windings, 1:1, centre tap grounded, magnetizing 1.7 µH (its 4.5 MHz lower limit
  taken as the 1 dB point). Then the data sheet's loss (0.25 dB to 0.5 GHz, 0.45 at 1, 0.8 at 2) and an assumed
  100 ps.
- **The source:** each NB7V52M output is a current into its 50 ohm (45-55) back-termination and an assumed 0.4 pF of
  pin.
- **The detector's input:** LTC5582, 400 ohm || 0.5 pF.
- **Lumped branches:** the feed beyond its first choke (bias_lb.feed_z) and the loopback tap (20 ohm, 100 nF, 50 ohm)
  are lumped.

**The design reproduced.** With every layout effect reverted, the model is filters_bank.path_abcd:
- **low band, L band and broadband:** within 0.01 dB and 0.1 deg in band;
- **high band:** within 0.03 dB and 1.1 deg at 1 GHz; its GNSS stop band within 0.3 dB.

**The levels.**
- **The jack's level** is given against budget.py's flat node: 1 A into 50 || 25 || 72 ohm a side, differentially
  into 50 ohm. Add it to budget.py's p_balun for dBm.
- **The legs and balun alone,** into 50 ohm, against that node:
  - channel A: -0.5 dB to 500 MHz, -0.8 at 1 GHz, -1.4 at 1.5 GHz;
  - channel B: -0.5, -2.6, -3.2.
- **"Post"** (the tap, PE43711, 0 ohm, pad, ESD, 9.2 mm of line and the launch) is -11.6 dB at 10 MHz, -12.3 at
  1 GHz and -13.0 at 1.875 GHz. The jack's return loss is 26 dB at 0.5 GHz and 16 dB at 1.875.

## 3. As laid against the design

![as laid against the design](path_compare_2100.png)

*Left: S21 from balun pin 1 to LS5, the design (dashed) and the copper as laid (channel A solid, B dotted), nominal
parts. Right: as laid minus design across each band; the grey strip is +-0.2 dB.*

**Metrics, channel A** (B within 0.2 dB except its broadband):

| | design | as laid | arms tied |
|---|---|---|---|
| high band: mean loss / ripple / group delay p-p | 2.62 dB / 1.9 dB / 2.5 ns | 4.08 / 29 / 16 | 3.96 / - / - |
| low band | 1.76 / 2.6 / 79 ns | 1.92 / 10.1 / 78 | 1.86 |
| L band (650-1450) | 3.14 / 3.0 / 3.2 ns | 10.5 / 43 / 27 | 5.68 |
| broadband (10-1450) | 1.90 / 4.1 / 64 ns | 3.31 / 38 / 82 | 2.45 |

### Where the layout moves the response by more than 0.2 dB in band or 3 dB in a stop band

Each entry gives what reverting each effect alone would change (the three largest), at the worst point. Stop bands are
judged on their envelope (the worst |S21| within +-2.5 %), and only where either response is above -80 dB. The full
list, with the change each effect makes alone, is in `build/path_model.json` ("findings").

The effects:
- **branch:** the router's shunt copper;
- **ladder_lines:** the line between series parts;
- **pads:** the pads' capacitance;
- **lands:** the 0402 inductors' lands;
- **gaps:** necks, router widths, open sides;
- **row_ends:** the rows' lengths;
- **line:** the 52-ohm masked line and er(f);
- **gnd:** the vias;
- **stubs;**
- **extras:** the fan-out via and the DNP pads.

**High band** (A and B alike):
- 322-377 MHz: -0.4 dB (pads, branch and ladder_lines, 0.1 dB each).
- 450-580 MHz: +0.3 dB.
- **800-1480 MHz: -28 dB at 1350.** Reverting would recover: ladder_lines +27, lands +22, gaps +17.
- GNSS 1559-1610: 26 dB more rejection. branch +7 of it.
- **2.5-3.6 GHz: 8-17 dB less rejection** (-33 dB at 3.0 GHz against -50). ladder_lines would recover 22-35 dB.
- 7.0-8.0 GHz: 34 dB less rejection (-56 against -90), from branch.

**Low band:**
- **213-250 MHz: -7.5 dB at 250.** pads +5.7, branch +3.5, lands +1.2.
- 290-445 MHz: the elliptic zeros move, from -7 to +6 dB in places. 290-300 MHz still meets its 40 dB (-46.6 dB).
- **455-1795 MHz: 30 dB less rejection (-20.5 dB at 1.19 GHz against -50.5).** pads -22.5, ladder_lines -4.

**L band:**
- **695-1450 MHz: down to -45 dB at 1280.** branch +40, pads +15, lands +14.
- **1750-1950 MHz: -56 dB at 1750.** branch +49.
- 465-500 MHz: 22 dB less rejection (-17 dB at 485; 30 asked).
- 2.5-3.7 GHz: 37 dB less rejection (-18 dB at 2.96 GHz).
- **Arms tied:** the pass band comes back (5.7 dB mean loss), but the GNSS zeros sit at 1395 MHz. 1559-1610 MHz is
  then only -4.4 dB.
  - With the lands at 0.15 nH: 1436 MHz.
  - With the lands at 0: 1476 MHz.
  - With the pads and ground vias of the design: 1584 MHz.

**Broadband:**
- **Channel A from 590 MHz, channel B from 127 MHz: down to -39 dB at 1120 (A) and -84 dB at 1450 (B).** branch
  +37/+58, pads +20/+67.
- 1750-1875 MHz: -37/-62 dB. branch.
- 2.5-3.5 GHz: 61 dB less rejection (-12 dB).
- **Arms tied:** the GNSS zeros sit at 1401 MHz (1440 at 0.15 nH lands, 1481 at none), and 1559-1610 MHz is
  -4.0 dB.

**The parts of the layout that do not matter here:**
- the rows' extra length: under 0.1 dB, except where it phases a mismatch;
- the gaps outside the arms;
- the stubs' model: openEMS agrees;
- the fan-out via and the DNP pads: under 0.03 dB below 2 GHz;
- the "in" line: 0.01 dB.

## 4. Monte Carlo

**What is drawn.** 1000 boards. Each board draws the board-wide parameters once, so both channels share them. Each
channel draws its own parts. The per-node pad jitter is drawn per pad. Every draw is uniform over its range.

| parameter | range | group | source |
|---|---|---|---|
| er of the 7628 prepreg at 1 GHz | 4.2-4.7 | laminate | JLCPCB 4.4 (4.6 at 1 MHz); project range, CLAUDE_PCB.md 14 |
| er's fall per decade | 0.04-0.09 | laminate | 4.6 at 1 MHz to 4.4 high (JLCPCB); FR-4-typical spread |
| F.Cu-In1 prepreg, 0.2104 mm | +-10 % | laminate | IPC-4101-typical; JLCPCB publishes none (its +-10 % impedance control agrees) |
| In2-B.Cu prepreg (independent) | +-10 % | laminate | as above |
| In1-In2 core, 1.065 mm | +-5 % | laminate | IPC-4101 |
| tan d | 0.015-0.025 | laminate | FR-4-typical; not published |
| outer copper, 1 oz finished | 30-45 µm | copper | IPC-6012-typical |
| roughness, RMS | 0.5-2.5 µm | copper | ED copper, IPC-typical |
| etch, per copper edge, panel-wide | +-0.025 mm | etch | IPC-typical. The track widens 2x as each gap narrows 2x; the stubs' ends move too |
| mask in the gaps | 20-30 µm | mask | JLCPCB stack-up page and calculator |
| mask over the copper | 10-25 µm | mask | LPI-typical |
| mask er | 3.5-4.2 | mask | JLCPCB 3.8; LPI-typical |
| via hole after plating | 0.23-0.27 mm | vias | IPC-6012 class 2 |
| ground-via inductance | x0.7-1.5 | vias | filters_bank.BOARD |
| inner-layer registration | 0-0.1 mm | registration | IPC-typical. It offsets the launch's and the vias' antipads; In1 is solid under every line |
| SMA launch capacitance, 0.1 pF | x0.9-1.1 | registration | the brief's default value; no EM of this jack |
| pads' capacitance, board-wide | x0.85-1.15 | assembly | filters_bank.BOARD |
| pads' capacitance, each pad | x0.85-1.15 | assembly | filters_bank.BOARD (placement, fillet) |
| solder fillet, 0.01 pF a pad | x0.5-1.5 | assembly | estimate |
| part placement (offset, rotation) | +-0.02 nH on each part | assembly | estimate: +-0.05 mm along the pads |
| every part's value | its tolerance (part_tempco.json) | parts | data sheets |
| ADRF5040 | filters_bank.vary_sw | parts | +-0.07 dB, +-2 deg, isolation +-3 dB, reflections x0.7-1.4, +-45 deg |
| PE43711, ETC1-1-13 | +-0.1 dB, +-1 / +-2 deg; balun Lm +-20 % | parts | assumed: their data sheets give typicals |
| NB7V52M back-termination | 45-55 ohm a leg | parts | data sheet table 5 |

### 4.1 Spreads

**As laid** (`build/path_model_2100.json`). In-band 95 % half-widths: the median over each band's 20 report frequencies,
and the worst frequency.

| | A high | A low | A L band | A broad | B high | B low | B L band | B broad |
|---|---|---|---|---|---|---|---|---|
| magnitude, median (dB) | 0.58 | 0.31 | 5.31 | 0.46 | 0.79 | 0.31 | 5.66 | 0.47 |
| magnitude, worst frequency (dB) | 7.7 | 2.7 | 17.2 | 14.9 | 7.4 | 2.8 | 15.1 | 28.7 |
| phase, median (deg) | 17.6 | 6.6 | 35.1 | 10.3 | 18.3 | 6.8 | 33.1 | 10.2 |
| phase less each board's delay, median (deg) | 2.3 | 1.4 | 10.5 | 4.3 | 3.4 | 1.4 | 15.2 | 7.2 |
| group delay, median (ps) | 97 | 152 | 321 | 243 | 118 | 155 | 505 | 248 |
| delay, sigma (ps) | 28 | 83 | 34 | 41 | 21 | 85 | 34 | 30 |

**A against B on one board** (the board-wide parameters shared), 95 % at the worst frequency:
- high band: 6.6 dB, 39 deg;
- low band: 2.7 dB, 15 deg;
- L band: 16 dB, 103 deg;
- broadband: 18 dB, 161 deg.

The worst frequencies are the detuned band edges. Where the response is flat, A and B track within the parts'
spread.

**The reading.**
- **The low band is the one band the layout leaves intact.** It spreads +-0.3 dB and +-1.4 deg once each board's
  delay is removed. Its delay spread (83 ps sigma) is the ladder's own group delay (4-80 ns) moving with the 650 nH
  and 300 pF parts' +-5 %.
- **The high band is -0.5 to -1.4 / +0.2 to +0.5 dB to 1.2 GHz.** Its phase is +-1-3 deg once each board's delay is
  removed (28 ps sigma). Above 1.25 GHz it is on its new skirt.
- **The L band and broadband spreads** are those of a filter whose zeros sit in its pass band. They describe this
  board, not a fixed one.

The per-frequency tables (as laid, channel A with channel B's magnitude and phase) follow. Columns:
- nominal: the jack's level against budget.py's flat node;
- 2.5 / 97.5 % of each quantity against the nominal board;
- "less delay": the phase with each board's best-fit delay and offset removed;
- the group delay's nominal and its spread.

#### high band

| MHz | A nominal (dB) | A magnitude, 2.5 / 97.5 % (dB) | A phase (deg) | A phase less delay (deg) | A group delay: nominal, spread (ps) | B magnitude (dB) | B phase (deg) |
|---|---|---|---|---|---|---|---|
| 300 | -14.7 | -0.50 / +0.23 | -9.2 / +6.4 | -2.7 / +2.1 | 4415, -250 / +195 | -0.55 / +0.23 | -10.0 / +6.3 |
| 363 | -15.0 | -0.47 / +0.29 | -9.8 / +5.7 | -3.0 / +2.7 | 2635, -76 / +136 | -0.47 / +0.35 | -9.9 / +5.8 |
| 426 | -14.9 | -0.50 / +0.30 | -12.0 / +7.3 | -1.7 / +1.1 | 2244, -104 / +123 | -0.55 / +0.38 | -12.3 / +6.9 |
| 489 | -14.7 | -0.49 / +0.25 | -13.2 / +8.4 | -1.4 / +0.9 | 2032, -65 / +70 | -0.54 / +0.24 | -14.3 / +8.7 |
| 553 | -14.7 | -0.54 / +0.27 | -14.4 / +9.3 | -1.2 / +1.2 | 1909, -45 / +76 | -0.57 / +0.23 | -15.8 / +9.4 |
| 616 | -14.6 | -0.61 / +0.25 | -16.0 / +10.3 | -1.3 / +1.4 | 1853, -47 / +73 | -0.66 / +0.24 | -17.8 / +10.1 |
| 679 | -14.7 | -0.72 / +0.29 | -17.7 / +11.0 | -1.3 / +1.6 | 1810, -36 / +50 | -0.80 / +0.25 | -19.7 / +10.9 |
| 742 | -14.9 | -0.81 / +0.32 | -18.7 / +11.3 | -1.1 / +1.6 | 1756, -32 / +43 | -0.98 / +0.33 | -20.1 / +11.8 |
| 805 | -15.2 | -0.80 / +0.33 | -19.4 / +11.8 | -1.3 / +2.0 | 1719, -32 / +60 | -1.06 / +0.39 | -20.9 / +11.8 |
| 868 | -15.4 | -0.77 / +0.30 | -21.0 / +12.4 | -1.6 / +2.2 | 1741, -44 / +101 | -1.07 / +0.36 | -22.3 / +12.5 |
| 932 | -15.5 | -0.86 / +0.33 | -23.6 / +13.4 | -1.8 / +2.3 | 1827, -62 / +115 | -1.31 / +0.41 | -24.7 / +13.7 |
| 995 | -15.7 | -1.08 / +0.41 | -25.7 / +14.5 | -1.8 / +2.4 | 1923, -77 / +97 | -1.68 / +0.57 | -25.6 / +15.0 |
| 1058 | -16.2 | -1.21 / +0.48 | -26.6 / +15.2 | -1.9 / +3.0 | 1990, -80 / +90 | -1.90 / +0.77 | -24.6 / +15.2 |
| 1121 | -16.6 | -1.09 / +0.50 | -28.0 / +15.6 | -2.5 / +4.6 | 2127, -83 / +139 | -1.53 / +0.76 | -24.3 / +14.1 |
| 1184 | -16.9 | -0.85 / +0.35 | -32.1 / +16.8 | -5.0 / +5.5 | 2577, -155 / +332 | -1.19 / +0.54 | -28.3 / +15.9 |
| 1247 | -17.2 | -1.41 / +0.23 | -39.0 / +21.3 | -14.3 / +9.4 | 3977, -485 / +924 | -1.89 / +0.44 | -34.8 / +19.6 |
| 1311 | -26.2 | -8.79 / +4.48 | -40.7 / +30.0 | -10.6 / +22.8 | 4586, -5334 / +1518 | -8.57 / +4.27 | -29.8 / +26.3 |
| 1374 | -41.3 | -8.46 / +4.59 | -66.1 / +23.8 | -50.4 / +9.8 | 209, -10416 / +1494 | -7.86 / +4.52 | -55.4 / +20.3 |
| 1437 | -41.2 | -5.09 / +2.70 | -28.5 / +16.7 | -4.7 / +9.0 | 1525, -277 / +225 | -4.12 / +2.56 | -24.7 / +14.6 |
| 1500 | -45.2 | -4.17 / +2.20 | -26.3 / +15.3 | -8.0 / +13.9 | 1413, -144 / +165 | -3.24 / +2.02 | -26.1 / +15.2 |

#### low band

| MHz | A nominal (dB) | A magnitude, 2.5 / 97.5 % (dB) | A phase (deg) | A phase less delay (deg) | A group delay: nominal, spread (ps) | B magnitude (dB) | B phase (deg) |
|---|---|---|---|---|---|---|---|
| 10 | -13.9 | -0.46 / +0.29 | -7.1 / +7.2 | -4.4 / +4.2 | 82827, -3815 / +4078 | -0.49 / +0.26 | -7.3 / +8.1 |
| 23 | -13.3 | -0.37 / +0.23 | -4.5 / +4.5 | -1.6 / +1.5 | 14364, -252 / +330 | -0.39 / +0.23 | -4.6 / +4.6 |
| 35 | -13.3 | -0.37 / +0.22 | -4.6 / +4.0 | -1.4 / +1.2 | 7736, -126 / +196 | -0.39 / +0.23 | -4.6 / +4.4 |
| 48 | -13.3 | -0.38 / +0.22 | -4.8 / +4.0 | -1.2 / +0.9 | 5716, -107 / +163 | -0.40 / +0.23 | -4.8 / +4.3 |
| 61 | -13.4 | -0.38 / +0.23 | -5.2 / +4.1 | -1.0 / +0.8 | 4870, -102 / +146 | -0.40 / +0.23 | -5.2 / +4.5 |
| 73 | -13.4 | -0.39 / +0.22 | -5.6 / +4.3 | -0.9 / +0.8 | 4467, -96 / +136 | -0.41 / +0.22 | -5.6 / +4.6 |
| 86 | -13.4 | -0.40 / +0.23 | -5.9 / +4.7 | -0.8 / +0.8 | 4277, -92 / +128 | -0.40 / +0.22 | -6.0 / +4.9 |
| 98 | -13.5 | -0.39 / +0.22 | -6.5 / +4.9 | -0.9 / +1.0 | 4209, -81 / +127 | -0.41 / +0.21 | -6.5 / +5.2 |
| 111 | -13.5 | -0.40 / +0.21 | -6.9 / +5.0 | -1.0 / +1.2 | 4222, -81 / +124 | -0.42 / +0.21 | -6.8 / +5.5 |
| 124 | -13.6 | -0.40 / +0.21 | -7.3 / +5.0 | -1.2 / +1.4 | 4298, -73 / +124 | -0.42 / +0.21 | -7.1 / +5.6 |
| 136 | -13.7 | -0.40 / +0.21 | -7.6 / +5.2 | -1.4 / +1.6 | 4427, -76 / +132 | -0.41 / +0.21 | -7.6 / +5.6 |
| 149 | -13.8 | -0.40 / +0.21 | -8.1 / +5.5 | -1.6 / +1.8 | 4612, -82 / +150 | -0.40 / +0.22 | -8.1 / +5.8 |
| 162 | -13.9 | -0.40 / +0.21 | -8.6 / +5.7 | -1.8 / +2.0 | 4874, -112 / +173 | -0.41 / +0.21 | -8.8 / +6.0 |
| 174 | -14.0 | -0.40 / +0.22 | -9.4 / +6.3 | -1.9 / +2.1 | 5259, -143 / +200 | -0.42 / +0.21 | -9.7 / +6.5 |
| 187 | -14.1 | -0.42 / +0.21 | -10.2 / +7.0 | -1.9 / +2.1 | 5851, -175 / +223 | -0.42 / +0.20 | -10.7 / +7.0 |
| 199 | -14.3 | -0.43 / +0.21 | -11.1 / +7.7 | -1.6 / +1.8 | 6748, -200 / +262 | -0.44 / +0.21 | -11.6 / +7.9 |
| 212 | -14.6 | -0.43 / +0.22 | -12.1 / +8.2 | -1.1 / +1.3 | 8019, -247 / +374 | -0.47 / +0.22 | -12.7 / +8.3 |
| 225 | -15.1 | -0.44 / +0.24 | -14.6 / +9.2 | -0.9 / +0.5 | 10105, -506 / +905 | -0.46 / +0.26 | -15.4 / +9.4 |
| 237 | -16.1 | -0.92 / +0.29 | -20.3 / +13.4 | -6.6 / +4.4 | 16668, -1781 / +1937 | -0.88 / +0.31 | -22.7 / +13.3 |
| 250 | -23.7 | -3.00 / +2.10 | -17.1 / +13.4 | -4.2 / +5.0 | 15642, -2463 / +2474 | -3.18 / +2.11 | -18.2 / +13.9 |

#### L band

| MHz | A nominal (dB) | A magnitude, 2.5 / 97.5 % (dB) | A phase (deg) | A phase less delay (deg) | A group delay: nominal, spread (ps) | B magnitude (dB) | B phase (deg) |
|---|---|---|---|---|---|---|---|
| 650 | -15.4 | -0.59 / +0.27 | -21.5 / +12.7 | -12.5 / +3.3 | 3124, -99 / +113 | -0.67 / +0.24 | -23.0 / +13.6 |
| 712 | -15.4 | -0.78 / +0.32 | -23.2 / +13.5 | -11.3 / +3.5 | 2828, -79 / +127 | -1.02 / +0.34 | -24.7 / +14.1 |
| 773 | -16.1 | -0.88 / +0.36 | -26.5 / +14.5 | -11.6 / +2.8 | 2588, -94 / +186 | -1.03 / +0.37 | -26.3 / +14.8 |
| 835 | -17.2 | -1.23 / +0.47 | -31.4 / +17.1 | -13.7 / +2.8 | 2620, -164 / +259 | -1.17 / +0.44 | -32.0 / +16.9 |
| 896 | -19.1 | -2.38 / +0.82 | -32.4 / +19.6 | -15.3 / +4.6 | 2800, -173 / +121 | -2.88 / +0.78 | -38.6 / +22.4 |
| 958 | -23.2 | -3.42 / +1.55 | -27.6 / +19.0 | -12.4 / +5.2 | 2504, -301 / +198 | -4.77 / +2.06 | -27.8 / +19.4 |
| 1019 | -29.5 | -5.63 / +2.50 | -25.1 / +15.6 | -10.4 / +7.3 | 2091, -478 / +212 | -7.96 / +3.22 | -19.2 / +15.4 |
| 1081 | -44.2 | -2.64 / +9.91 | -43.5 / +97.6 | -28.6 / +93.2 | -7658, -8656 / +12004 | -4.52 / +12.49 | -101.3 / +27.7 |
| 1142 | -34.1 | -5.12 / +2.66 | -37.2 / +29.3 | -18.6 / +18.1 | 3719, -1449 / +1479 | -5.83 / +3.58 | -30.7 / +31.0 |
| 1204 | -40.8 | -4.31 / +2.37 | -26.3 / +15.4 | -11.2 / +10.9 | 1639, -494 / +281 | -4.71 / +2.62 | -19.2 / +13.5 |
| 1265 | -53.8 | -5.75 / +5.50 | -29.4 / +100.3 | -18.8 / +102.8 | -3271, -10050 / +3828 | -6.21 / +5.25 | -21.9 / +100.2 |
| 1327 | -44.8 | -7.77 / +12.69 | -65.0 / +64.9 | -46.7 / +61.0 | -168, -7252 / +11076 | -7.58 / +13.74 | -56.2 / +65.6 |
| 1388 | -27.9 | -18.25 / +3.27 | -81.0 / +83.9 | -68.8 / +75.3 | 14126, -19614 / +160 | -16.15 / +4.90 | -52.1 / +89.7 |
| 1450 | -47.9 | -6.44 / +3.55 | -35.9 / +16.7 | -24.3 / +14.3 | 1295, -6192 / +686 | -5.32 / +3.36 | -33.9 / +15.7 |
| 1750 | -70.3 | -19.20 / +11.78 | -134.9 / +32.2 | -109.4 / +7.3 | 732, -9060 / +535 | -15.76 / +12.62 | -148.2 / +29.5 |
| 1790 | -64.6 | -16.08 / +8.78 | -57.8 / +32.2 | -11.1 / +3.5 | 1071, -2598 / +150 | -17.53 / +9.03 | -68.7 / +25.0 |
| 1830 | -61.1 | -11.30 / +7.32 | -47.3 / +30.7 | -5.1 / +8.8 | 1068, -503 / +92 | -12.00 / +7.15 | -47.1 / +23.7 |
| 1870 | -58.5 | -9.21 / +6.57 | -45.2 / +29.8 | -4.7 / +14.9 | 1022, -180 / +77 | -8.77 / +6.14 | -47.0 / +24.7 |
| 1910 | -56.4 | -7.78 / +6.11 | -44.4 / +29.3 | -5.0 / +17.3 | 988, -93 / +72 | -7.22 / +5.60 | -49.6 / +26.1 |
| 1950 | -54.5 | -6.89 / +5.81 | -45.1 / +28.7 | -5.6 / +19.7 | 982, -56 / +112 | -6.31 / +5.29 | -51.6 / +27.3 |

#### broadband

| MHz | A nominal (dB) | A magnitude, 2.5 / 97.5 % (dB) | A phase (deg) | A phase less delay (deg) | A group delay: nominal, spread (ps) | B magnitude (dB) | B phase (deg) |
|---|---|---|---|---|---|---|---|
| 10 | -14.7 | -0.61 / +0.37 | -6.8 / +6.8 | -6.2 / +4.2 | 66608, -3016 / +2769 | -0.61 / +0.38 | -6.5 / +6.9 |
| 15 | -13.3 | -0.39 / +0.22 | -5.2 / +5.6 | -4.2 / +2.3 | 27647, -994 / +1166 | -0.42 / +0.21 | -5.3 / +5.7 |
| 22 | -13.3 | -0.38 / +0.23 | -4.7 / +4.6 | -3.8 / +1.4 | 12253, -239 / +360 | -0.40 / +0.23 | -4.6 / +4.8 |
| 32 | -13.2 | -0.38 / +0.24 | -4.6 / +4.2 | -3.5 / +1.0 | 6434, -153 / +221 | -0.40 / +0.23 | -4.5 / +4.4 |
| 46 | -13.2 | -0.40 / +0.23 | -4.7 / +4.2 | -3.4 / +0.9 | 3844, -110 / +159 | -0.40 / +0.22 | -5.0 / +4.5 |
| 68 | -13.2 | -0.41 / +0.21 | -5.2 / +4.2 | -3.2 / +1.1 | 2624, -78 / +121 | -0.43 / +0.22 | -5.4 / +4.6 |
| 99 | -13.4 | -0.48 / +0.22 | -5.9 / +4.4 | -2.9 / +1.3 | 2028, -56 / +85 | -0.48 / +0.24 | -6.1 / +4.8 |
| 146 | -13.7 | -0.53 / +0.25 | -6.8 / +4.8 | -2.5 / +1.3 | 1719, -43 / +65 | -0.57 / +0.26 | -6.7 / +5.0 |
| 214 | -14.0 | -0.56 / +0.28 | -7.7 / +5.2 | -2.1 / +1.7 | 1569, -34 / +64 | -0.60 / +0.29 | -7.6 / +5.3 |
| 314 | -14.2 | -0.48 / +0.26 | -10.2 / +6.2 | -2.2 / +2.3 | 1557, -52 / +116 | -0.51 / +0.26 | -9.7 / +5.8 |
| 460 | -14.2 | -0.54 / +0.22 | -15.5 / +9.4 | -2.8 / +4.0 | 1647, -74 / +95 | -0.53 / +0.26 | -16.3 / +8.9 |
| 674 | -14.9 | -0.91 / +0.35 | -22.5 / +13.5 | -4.1 / +7.9 | 1894, -75 / +148 | -0.80 / +0.27 | -23.8 / +12.9 |
| 989 | -25.2 | -3.33 / +1.48 | -33.4 / +18.7 | -7.0 / +14.0 | 2191, -159 / +157 | -1.24 / +0.26 | -40.9 / +19.3 |
| 1450 | -50.0 | -12.75 / +11.18 | -49.3 / +83.8 | -33.9 / +85.5 | -2613, -6465 / +9809 | -2.86 / +33.61 | -120.0 / +171.8 |
| 1750 | -58.2 | -15.76 / +13.74 | -126.3 / +21.1 | -113.0 / +25.5 | 700, -11986 / +1294 | -14.58 / +16.37 | -140.7 / +22.9 |
| 1775 | -52.4 | -17.24 / +12.40 | -69.3 / +21.7 | -34.6 / +15.4 | 1238, -8037 / +1561 | -17.69 / +13.14 | -117.5 / +22.6 |
| 1800 | -47.3 | -13.36 / +11.71 | -71.0 / +26.4 | -9.6 / +10.4 | 1695, -1923 / +2312 | -18.77 / +11.33 | -55.1 / +24.4 |
| 1825 | -42.3 | -11.17 / +9.94 | -92.8 / +32.2 | -24.3 / +21.0 | 2358, -1107 / +2354 | -14.19 / +10.26 | -48.4 / +27.3 |
| 1850 | -37.4 | -10.26 / +7.21 | -104.8 / +42.0 | -35.6 / +31.1 | 3463, -1613 / +1451 | -11.38 / +9.74 | -50.7 / +29.0 |
| 1875 | -33.5 | -8.70 / +4.83 | -98.4 / +55.6 | -31.5 / +44.3 | 4618, -1986 / +424 | -10.00 / +9.58 | -54.1 / +30.5 |

![Monte Carlo, channel A](path_mc_fan_A_2100.png)

*Channel A: 200 of the 1000 boards. Left: the jack's level against budget.py's flat node. Right: the phase against
the nominal board. Shaded: GNSS 1559-1610 MHz. Channel B: `path_mc_fan_B_2100.png`.*

**Arms tied** (`--revert branch`, `build/path_model_branch_2100.json`, figure `path_mc_fan_A_branch_2100.png`):

| | A high | A low | A L band | A broad |
|---|---|---|---|---|
| magnitude, worst frequency (dB) | 7.3 | 2.3 | 14.9 | 15.2 |
| phase less delay, worst (deg) | 44 | 6.9 | 116 | 51 |

The worst frequencies are now the GNSS notch, sitting at 1.40 GHz in the L band's and broadband's pass band.

### 4.2 Where the variance comes from

Each group was drawn alone over 300 boards. Its share is its variance over the sum of the groups' variances, the mean
over the band's report frequencies. These are channel A's; B is within a few percent.

| band, magnitude / phase % | parts | laminate | copper | etch | mask | vias | registration | assembly |
|---|---|---|---|---|---|---|---|---|
| high band, as laid | 32 / 11 | 15 / 55 | 2 / 1 | 41 / 11 | 1 / 5 | 1 / 0 | 0 / 0 | 9 / 17 |
| low band, as laid | 56 / 38 | 22 / 34 | 0 / 1 | 1 / 8 | 1 / 2 | 0 / 0 | 0 / 0 | 20 / 17 |
| L band, as laid | 18 / 16 | 8 / 29 | 2 / 1 | 51 / 20 | 1 / 2 | 7 / 14 | 0 / 0 | 13 / 17 |
| broadband, as laid | 21 / 17 | 24 / 43 | 0 / 1 | 16 / 8 | 2 / 3 | 3 / 4 | 0 / 0 | 34 / 25 |
| high band, arms tied | 29 / 11 | 16 / 51 | 2 / 1 | 45 / 15 | 0 / 4 | 0 / 0 | 0 / 0 | 7 / 17 |
| low band, arms tied | 57 / 38 | 21 / 33 | 0 / 1 | 3 / 9 | 0 / 1 | 0 / 0 | 0 / 0 | 17 / 18 |
| L band, arms tied | 25 / 9 | 16 / 39 | 0 / 1 | 4 / 10 | 1 / 2 | 32 / 17 | 0 / 0 | 22 / 22 |
| broadband, arms tied | 21 / 15 | 17 / 42 | 1 / 1 | 7 / 8 | 1 / 2 | 38 / 6 | 0 / 0 | 16 / 26 |

**Each board-level parameter alone over its range.** The table gives the standard deviation a uniform draw gives:
|hi - lo| / sqrt 12, the median in band (`build/path_model.json` "board_sensitivity").

| channel A, as laid | high band | low band | L band | broadband |
|---|---|---|---|---|
| prepreg thickness (+-10 %) | 0.11 dB, 5.2 deg | 0.008 dB, 1.5 deg | 0.40 dB, 7.9 deg | 0.06 dB, 2.2 deg |
| er (4.2-4.7) | 0.07 dB, 4.3 deg | 0.004 dB, 0.8 deg | 0.39 dB, 5.9 deg | 0.03 dB, 1.4 deg |
| pads, board-wide (+-15 %) | 0.06 dB, 3.3 deg | 0.003 dB, 1.0 deg | 0.67 dB, 5.4 deg | 0.03 dB, 1.0 deg |
| etch (+-0.025 mm an edge) | 0.13 dB, 2.5 deg | 0.007 dB, 1.1 deg | 0.85 dB, 4.8 deg | 0.09 dB, 2.1 deg |
| mask over the copper | 0.02 dB, 1.4 deg | - | 0.12 dB, 2.0 deg | - |
| mask er | 0.02 dB, 1.2 deg | - | 0.10 dB, 1.6 deg | - |
| copper, roughness, tan d, vias, registration | under 0.02 dB, 0.6 deg | | | |

- **Prepreg thickness first.** The thickness of the F.Cu-In1 prepreg is the board parameter that matters most in
  every band. It is closely followed by er and by the etch (which also sets the pads).
- **What to ask JLCPCB for.** Impedance control on the 0.29/0.25 mm CPWG (+-5 %), or a laminate with a specified
  thickness and er (+-5 %, +-0.1), would halve the board's share. JLCPCB's impedance-control option is the cheapest
  lever. Registration and the vias do not matter.

## 5. Temperature

**The model.** Every part at its best-estimate coefficient (build/part_tempco.json), for +1 C of the zone:
- C0G 0 (+-30 ppm/C);
- LQW 100 ppm/C (25-125, not published);
- thick film 0 (+-100);
- laminate er +150 ppm/C (50-400) and x-y +14 ppm/C;
- copper +0.39 %/C;
- the ADRF5040s' data-sheet curves;
- the PE43711's figure 6;
- the balun's magnetizing L +0.2 %/C (assumed).

Then 300 boards with every coefficient drawn over its range. The table gives the median in band (the worst frequency
in brackets).

| per C of the zone | high band | low band | L band | broadband |
|---|---|---|---|---|
| magnitude, best estimate (dB/C) | 0.010 (0.028) | 0.007 (0.023) | 0.010 (0.030) | 0.007 (0.038) |
| magnitude, 95 % of coefficient draws | 0.012 | 0.008 | 0.014 | 0.010 |
| phase, best estimate (deg/C) | 0.037 (0.09) | 0.016 (0.07) | 0.052 (0.27) | 0.026 (0.14) |
| phase, 95 % of coefficient draws | 0.058 | 0.021 | 0.116 | 0.034 |
| over the heater's +-0.65 C (95 % coefficients) | +-0.008 dB, +-0.04 deg | +-0.005 dB, +-0.014 deg | +-0.009 dB, +-0.08 deg | +-0.007 dB, +-0.02 deg |
| over +-1 C (95 % coefficients) | +-0.012 dB, +-0.06 deg | +-0.008 dB, +-0.02 deg | +-0.014 dB, +-0.12 deg | +-0.010 dB, +-0.03 deg |

**What drifts.**
- The magnitude is the active parts' loss: 0.0038 dB/C for the PE43711 and 0.0019-0.0022 dB/C for each ADRF5040.
- The phase is the laminate's er and the inductors' coefficients.
- The worst frequencies are the band edges, where a small shift of a skirt moves a lot.

**Lab calibration (zone at 65 C, 25 C air) against flight (zone held +-0.65 C, air -10 to +40 C), at 1.5 GHz:**

| contribution | magnitude | phase | source |
|---|---|---|---|
| the passive path in the zone, +-0.65 C | +-0.007-0.009 dB | +-0.02-0.08 deg | this model |
| the SMA jack, outside the zone: 25 C to -10 C | - | +0.2 deg (0.5 at -400 ppm/C) | part_tempco.json: PTFE about -150 ppm/C; the jack's 70 ps assumed |
| the 7 mm of line beyond the SMA slot | - | 0.06 deg | this model's line, at 35 C |
| the rails: regulators at ambient, -10 to +40 C | +0.014 / -0.009 dB | under 0.05 deg typical; -0.9 / +1.4 deg bound | power_paths.py |
| NB7V52M output swing over +-0.65 C | +-0.025 dB bound | - | no coefficient; min/max over -40-85 C |
| NB7V52M clock-to-Q over +-0.65 C | - | +-0.4 deg bound (1.2 ps/C) | no coefficient; bound from table 5 |
| LTC6957-2 squarer (REF IN to the clock) over +-0.65 C | - | +-0.6 deg (1.8 ps/C) | its data sheet, relative to REF IN |

**The answer.** The passive path holds the calibration to 0.01 dB and 0.1 deg. The jack adds a few tenths of a
degree in a cold flight. The active parts' coefficients are unpublished, and they bound the rest at about 0.03 dB and
1 deg at 1.5 GHz.
- Measure the pod's delay and level against the zone's set point (63-67 C) and the rails (+-2 %) before flight.
- Log the zone's sensors and the detectors in flight. Their coefficients then calibrate out.

## 6. The power paths

`power_paths.py` runs a 20,000-board Monte Carlo of the three TPS7A9401 rails.
- **There is no FB divider.** VOUT = 150 µA x R_NR/SS - VOS (data sheet 7.3.1, eq. 6). The set resistor is 1 %, the
  reference current +-1 %, and VOS +-2 mV.
- **The figures are at the loads,** after the 50 mohm shunts.

| rail | set by | at the loads | sigma | 0.1-99.9 % | corners | tightest margin |
|---|---|---|---|---|---|---|
| +3V3_PLL (U404) | 22 k, gen/sch_control.py:282 | 3.290 V | 15.5 mV | 3.244-3.338 | 3.210-3.373 | LMX2572 +210 / +127 mV |
| +3V3_RF (U405) | 22 k, :285 | 3.293 V | 15.4 mV | 3.248-3.340 | 3.213-3.375 | LTC6957-2 (3.15-3.45) +63 / +75 mV |
| +2V5_CML (U406) | 16.9 k, :287 | 2.517 V | 12.0 mV | 2.482-2.553 | 2.452-2.583 | NB7V52M maximum 2.625 V: +42 mV |

- **No rail leaves a load's range** at any corner.
- **Drift with the regulators' ambient:** about -0.1 mV/C; -0.43 to +0.23 mV/C with the thick-film set resistors'
  +-100 ppm/C. TI advises thin film there.

**Effect on the jack:**
- **NB7V52M level against its supply:** 0.032 dB per % of the rail (its table 4, between its two specified supplies).
  - Board to board: +-0.045 dB.
  - Lab to flight: -0.009 to +0.014 dB.
- **The phase.**
  - ADCLK944: -3 ps/V. LTC6957-2: 5 ps/V typical (60 maximum).
  - The NB7V52M's delay against supply is not given. Bounded by its table 5, it is 164 ps/V, 2.3 deg per % at 1.5 GHz.
  - Board to board: +-0.14 deg typical at 1.5 GHz (+-3.6 deg bound).
  - Lab to flight: under 0.05 deg typical (+1.4 / -0.9 deg bound).
- **Not given anywhere:**
  - the NB7V52M's delay against supply, temperature and clock swing;
  - the LMX2572's output against VCC;
  - the PE43711 and LTC5582 against VDD.
- **A comment to correct:** gen/sch_control.py:205 says the shunt drops "under 10 mV". On +2V5_CML it is 17.9 mV,
  because budget.py's load list leaves out the flip-flops' 25 mA of VT dividers.

## 7. Recommendations

1. **Put every shunt arm on its node, in planned copper.** gen/routes.rf_lines_by_plan lays only the spine. The
   router joins each shunt pad with 0.15 mm track, in the GHz rows 8-11.5 mm and by B.Cu. That costs:
   - the L band 7.4 dB of mean loss and -45 dB holes at 1.1-1.3 GHz;
   - the broadband -39 dB at 1.1 GHz.

   Fix:
   - place each PS/PCT arm at its node, not 3-4 mm along the row;
   - lay a planned 0.29 mm stub of at most 0.5 mm from the line to each shunt pad, and each arm's parts pad to pad;
   - give every ground pad its own via within 0.4 mm;
   - route L2219 (channel A's broadband).

   The L band's mean loss returns from 10.5 to 5.7 dB.
2. **Refit the four ladders through this model, not a lumped one,** and give the GNSS arms room. With the arms tied,
   the pads (0.11 pF an 0402, 0.22 pF an 0603), the lands (0.1-0.3 nH an 0402 inductor) and the separate ground vias
   still pull the GNSS zeros from 1585 to 1395-1476 MHz: 1559-1610 MHz is -4 dB, not -43.5. The same parasitics:
   - put the low band's 290 MHz-3 GHz rejection at 20 dB, not 47;
   - cost 7.5 dB at 250 MHz.

   The fix:
   - use `path_model.Piece` (the row as laid) in filters_bank.residuals in place of ladder_abcd;
   - or at least put C_NODE at the extracted pads (0.25-0.66 pF a node) and add the lands and each part's own ground
     via.

   Re-check the GNSS arms' +-1.7 % zero budget afterwards. The arms' own pads and vias move the zeros 3-7 %.
3. **Close the high band's ladder up and shorten the rows.** The high band's 9.2 mm of line between series parts takes
   its edge from 1.48 to 1.25 GHz (-28 dB at 1.35 GHz). The ladder fits in the 12.6 mm filters_bank assumed:
   - put the series parts pad to pad (0.4 mm nodes), with the arms beside;
   - or refit it with the lines (as in 2).

   The switches are 33.5 mm apart against the fit's 21.5, so each row carries 15-19 mm more line than fitted. Pulling
   U?07 up by what the compacted ladders free removes up to 12 mm a row (0.1 dB, about 75 ps).

   Also:
   - add U?04 pin 5 to routes.RF_PINS so no fan-out via lands on the RF1 line;
   - shorten channel B's Q feed and tap copper (30 mm on the node) to channel A's or less: it costs 1.8 dB at
     1-1.5 GHz and 2 dB of A/B imbalance.

**For the board's own spread:** order JLCPCB's impedance control on the 0.29/0.25 mm CPWG. The prepreg's thickness
and er are the largest board-level terms, 5-8 deg in the GHz bands.

## 8. What the model leaves out

- **Coupling between neighbouring copper** (rows, arms, stubs; and the B.Cu pieces to their neighbours). Only the stub
  section's coupling is in, through the openEMS fit.
- **Bends:** under 0.03 pF each, two a row.
- **The B.Cu pieces' reference.** In2 is taken as a ground; it carries +3V3_RF's pour under the far end.
- **The fit's limits.** The pads' and lands' calibration comes from one section of 0402 inductors. The 0603 pads use
  the same formula.
- **The ADRF5040 and PE43711** are models fitted to typical curves. Neither has S-parameters.
- **The balun's delay and its temperature coefficient** are assumed.
- **The SMA launch** is the brief's 0.1 pF; no EM of this jack.
- **Mismatch between the rows** through the switches' isolation is left out: under 5e-4 dB (FILTER_BANK.md section 10).
- **The Monte Carlo's ranges** are uniform, and IPC-typical where JLCPCB publishes nothing. They are listed in
  section 4.

## 9. The refit through the layout (`refit_layout.py`)

**What it is.** The coordinator is re-placing the arms and compacting the 0402 rows; the footprints and the switch
spacing do not change. That leaves a values-only refit: `refit_layout.py` refits each ladder through the row as laid.
It keeps filters_bank.py's:
- ladders, masks and objective (residuals: pass masks on the ladder's own loss, return losses, the "stopc" stop bands
  at the two tolerance corners with pads x1.3 / 0.7 and vias x1.5 / 0.7);
- stock rules: candidates, snap_one, the tight tolerances for the bands filter_bank.json lists (high band, low band),
  and the G-only GNSS tank inductors.

What changes is the circuit. Each ladder sits in its row's nodal network from `build/rf_extract.json`, with SW1, "in"
and the stub section as laid. Every part keeps its board package. Its fixed loss is the span with the row all line, at
the row's extracted length.

**How it fits.**
- A homotopy: the layout's parasitics are scaled x0.25, 0.5, 0.75 and 1 (pads, lands, ground vias, the line inside
  the ladder, the arms' copper). At each step, least squares runs from the last step's best and five perturbed starts.
  Two more restarts follow at x1.
- Then the snap to stock and a coordinate search over the neighbouring stocked values.
- A single least squares from the design's values, without the homotopy, stalls far off: the high band's pass band
  stays at -20 dB.

```
~/.local/micromamba/envs/em/bin/python sim/refit_layout.py --board PATH   # extract PATH, refit as laid, write
                                                                          # build/filter_bank_layout.json (filter_bank.json's
                                                                          # format: "fitted" replaced, "layout_refit" added)
... --standin                       # today's extraction with path_model.STANDIN: build/filter_bank_layout_standin.json
... --lands 0.1 0.2                 # refit at these 0402 land inductances (nH); default openEMS's 0.31
... --lands-range 0.1 0.31          # the stop bands fitted with the lands at both ends as well
```

About 6 minutes for four bands on 28 cores, Monte Carlo included.

**The stand-in.** Until the new board exists, `path_model.STANDIN` approximates it on today's extraction:
- every arm centred on its node, its signal pad 0.4 mm from the line by planned 0.29 mm copper;
- an arm's own parts pad to pad;
- one ground via per part, 0.2 mm beyond its pad;
- the 0402 rows' line between series pads cut to 0.64 mm (the 2.2 mm pitch);
- the low band's spine as laid;
- the router's arm copper and its vias left out.

### 9.1 Results on the stand-in (channel A, lands 0.31 nH)

Worst of 280 Monte Carlo boards, the board and the parts both drawn (section 4).

| dB | design, lumped (filters_bank) | design values, as laid | refit, as laid | refit, MC worst | asked |
|---|---|---|---|---|---|
| high band: pass 320-1450 MHz | -3.4 | -24.8 | -3.8 | -6.3 | -1 (fit -1.6) |
| high band: L1 +-12 MHz | -18.0 | -27.1 | -15.8 | -10.3 | -15 |
| high band: 2.5-3.7 GHz | -49.9 | -46.9 | -49.4 | -45.9 | -50 |
| high band: mean loss | 2.6 | 3.6 | 2.7 | | |
| low band: 240-250 MHz | -3.9 | -8.5 | -5.3 | -8.1 | |
| low band: 290 MHz-3 GHz | -47.4 | -21.5 | -45.6 | -43.7 | -40 |
| low band: mean loss | 1.8 | 1.9 | 2.3 | | |
| L band: pass 650-1450 MHz | -5.2 | -44.2 | -7.1 | -22.5 | |
| L band: GNSS 1559-1610 MHz | -43.5 | -4.4 | -35.1 | -26.6 | -25 |
| L band: 400-500 MHz | -35.0 | -21.2 | -33.9 | -30.5 | -30 |
| L band: 2.5-3.7 GHz | -49.6 | -32.9 | -57.6 | -48.0 | -40 |
| L band: mean loss | 3.1 | 5.8 | 3.9 | | |
| broadband: pass 10-1450 MHz | -5.3 | -36.1 | -8.1 | -25.6 | |
| broadband: GNSS 1559-1610 MHz | -34.0 | -4.1 | -33.4 | -23.7 | -25 |
| broadband: 2.5-3.7 GHz | -54.0 | -44.4 | -41.2 | -34.0 | -30 |
| broadband: mean loss | 1.9 | 2.5 | 2.3 | | |

Every value is in `build/filter_bank_layout_standin.json`, with the values that moved.
- The high band's L1 shortfall at the worst board (10.3 against 15 asked) is the design's own: filters_bank gives
  10.4.
- The large moves:
  - high band: C1 24 -> 39 pF, C5 18 -> 36 pF, L2 13 -> 9.2 nH, L4 12 -> 8.4 nH;
  - low band: L11 9.1 -> 3.9 nH, L12 47 -> 72 nH;
  - L band: C1 47 -> 9.6 pF, L6 19 -> 53 nH, L15 4 -> 2.2 nH; its GNSS tanks' capacitors 2.8-3.1 -> 1.7-2.4 pF;
  - broadband: C5 680 -> 180 pF; its tank capacitors 2.4-2.9 -> 1.6-1.9 pF.

**What values alone cannot do (on the stand-in):**
- **The low band's 250 MHz edge.** It ends 1.4 dB below the design's (-5.3 against -3.9 dB), with 6-8 dB of output
  return loss. Its 0603 pads hold 0.66 pF a node. Moving the series inductors (22-82 nH) to 0402 LQW15AN where stock
  allows would roughly halve that: a package change.
- **The L band's and broadband's pass-band edges next to the GNSS stop band** (1.40-1.45 and 1.70-1.75 GHz). They are
  nominally 2-3 dB worse than the design. Over boards they are fragile: -22 to -26 dB at the worst board, against -8
  to -10 for the lumped design. The ground vias' and pads' spread moves the GNSS skirts; in section 4.2 the "vias"
  group is a third of these bands' variance.
  - The topology fix: arms whose tanks take larger L (3.9-4.7 nH) and smaller C. That halves each skirt's sensitivity
    to a via's or land's inductance.
  - Alternatively, move the asked pass bands back from the GNSS stop band, to 650-1400 and 1750-1950 MHz.
- **The broadband's GNSS stop band at the worst board** is 23.7 dB, 1.3 short of 25. It meets 25 when the refit uses
  the right land inductance (below).

### 9.2 The lands' sensitivity

The 0402 inductors' land inductance is the openEMS fit's 0.31 nH. That is an upper estimate: the EM inductor sits
across the pads' gap (section 2). This table refits at one land value and evaluates GNSS 1559-1610 MHz at another
(nominal; worst of 56 boards; 25 dB asked):

| refit at -> evaluated at | 0.10 nH | 0.20 nH | 0.31 nH |
|---|---|---|---|
| L band, refit at 0.10 | 33.0; 27.1 | 36.8; 21.3 | 34.8; 10.5 |
| L band, refit at 0.20 | 34.1; 29.4 | 33.8; 29.2 | 34.9; 23.4 |
| L band, refit at 0.31 | 33.2; 19.7 | 34.7; 27.9 | 35.0; 26.6 |
| L band, refit at 0.20, fitted over 0.10-0.31 | 38.5; 32.7 | 37.8; 26.0 | 34.5; 22.2 |
| broadband, refit at 0.10 | 37.3; 27.9 | 33.1; 25.7 | 32.4; 12.3 |
| broadband, refit at 0.20 | 31.9; 27.3 | 33.5; 28.9 | 38.5; 22.6 |
| broadband, refit at 0.31 | 33.4; 16.3 | 39.7; 25.7 | 33.3; 23.7 |
| broadband, refit at 0.20, fitted over 0.10-0.31 | 34.0; 29.8 | 36.8; 26.7 | 32.3; 24.5 |
| high band L1 (15 asked), refit at 0.31 | 6.1; 5.1 | 8.9; 6.2 | 14.5; 9.4 |
| high band L1, refit at 0.20 | 9.1; 7.2 | 15.4; 12.2 | 24.9; 20.7 |

**The answer: no.** A refit holds the GNSS stop band over the boards only within about +-0.07 nH of the land value it
assumes.
- The nominal stays above 31 dB everywhere. The worst board falls to 10-20 dB when the lands are 0.2 nH off.
- The best single choice is the refit at 0.20 nH. It holds 0.10-0.20 nH and leaves 22.6-23.4 dB at 0.31.
- Fitting over the whole 0.10-0.31 nH range (`--lands-range`) leaves 22-24.5 dB at 0.31 nH. Its cost stays high
  (7500 against 2900): no set of values satisfies both ends.
- The high band's L1 rejection moves 15 dB over the range.

**What would hold it:**
1. **Know the lands to +-0.05 nH, then refit at that value** (`--lands X`). Either an EM of an LQW15AN on its lands with
   its terminations where the solder puts them (not across the gap), or a VNA sweep of one tank on the first boards.
   This is the cheapest fix and the tool is ready for it.
2. **Make each GNSS tank's capacitor a select-on-test part.** One 0.1 pF step moves a zero about 1.7 %, which is
   27 MHz.
3. **Larger tank inductors** (3.9-4.7 nH with about 1-1.5 pF). A 0.1 nH error then moves a zero about 1 % instead of
   2 %. This changes the arms' values and the fit's bounds, not the footprints.

### 9.3 Larger GNSS tanks (3.9-4.7 nH), and the pass edges moved in

The coordinator's follow-up: the same 0402 packages and topology, with the L band's and broadband's PCT tank
inductors held to 3.9-4.7 nH (LQW15AN G codes; the snap took 3.8-4.1 nH) and their capacitors free.
- `--tank-l 3.9 4.7` moves each tank's L into the range at the start and keeps the arm's zero by moving its C.
- `--edges-in 50` moves the asked pass edges next to the GNSS stop band in by 50 MHz: 1450 -> 1400 MHz and 1750 ->
  1800 MHz, with the transition masks.

GNSS 1559-1610 MHz (nominal; worst of 112 boards) at each land inductance; 25 dB asked:

| fit | band | 0.10 nH | 0.20 nH | 0.31 nH | 224-board worst at 0.20 | mean loss | 1400-1450 / 1700-1750 MHz, nominal |
|---|---|---|---|---|---|---|---|
| refit at 0.20, tanks 1.5-82 nH (9.2) | L band | 34.1; 29.4 | 33.8; 29.2 | 34.9; 23.4 | 27.7 | 3.95 | |
| refit at 0.20, tanks 3.9-4.7 nH | L band | 32.7; 24.9 | 34.4; 25.4 | 34.6; 23.7 | 22.8 | 4.03 | -11.2 / -27.1 |
| over 0.10-0.31, tanks 3.9-4.7 | L band | 32.0; 23.8 | 33.5; 22.3 | 33.7; 21.6 | 22.3 | 4.34 | -15.8 / -28.7 |
| over 0.10-0.31, tanks 3.9-4.7, edges in 50 | L band | 34.4; 28.2 | 34.5; 28.4 | 35.6; 28.5 | 24.3 | 4.91 | -21.7 / -31.4 |
| refit at 0.20, tanks 1.5-82 nH (9.2) | broadband | 31.9; 27.3 | 33.5; 28.9 | 38.5; 22.6 | 26.3 | 2.24 | |
| refit at 0.20, tanks 3.9-4.7 nH | broadband | 33.9; 23.8 | 33.4; 22.2 | 30.7; 21.0 | 19.9 | 2.37 | -10.6 / -27.0 |
| over 0.10-0.31, tanks 3.9-4.7 | broadband | 30.6; 24.5 | 33.3; 23.9 | 33.2; 22.0 | 20.6 | 2.62 | -14.9 / -30.5 |
| over 0.10-0.31, tanks 3.9-4.7, edges in 50 | broadband | 32.5; 26.8 | 34.0; 27.8 | 36.7; 26.1 | 23.4 | 2.43 | -21.5 / -33.9 |

**What the larger tanks do.**
- **The lands stop mattering.** The worst board moves only 2-4 dB from 0.10 to 0.31 nH, where it moved 6-17 dB with
  2.2 nH tanks.
- **The tank capacitors' tolerance now matters instead.** With 3.8-4.1 nH the fit puts the tank capacitors at
  0.3-1.1 pF. There ±0.05 pF (the tightest stocked) is 5-17 %, so the parts move the zeros as much as the lands did.
  The worst board sits at 21-25 dB, 0-4 dB short of 25.

**Moving the pass edges in by 50 MHz closes most of the rest.** The worst of 112 boards holds 26-28.5 dB at every
land inductance from 0.10 to 0.31 nH. The worst of 224 boards at 0.20 nH is 24.3 (L band) and 23.4 dB (broadband):
0.7-1.6 dB short. It costs:
- the L band's pass band down to -8.6 dB at its new 1400 MHz edge (the design gives -3.7 there), and 4.9 dB of mean
  loss against the design's 3.1;
- the broadband's 10-1400 MHz down to -6.3 dB at 1400 MHz, and 2.4 dB of mean loss against 1.9;
- the bands' edges at the worst board: -22 to -29 dB.

**So the larger tanks are not, on their own, the plan.** Together with the moved edges they come within 1-2 dB of
25 dB at the 224-board worst. They trade the lands' uncertainty for the tank capacitors' tolerance, and spend 0.5-1.8
dB of pass band. The first-board VNA check of one tank (9.2, item 1) is still the cheaper way to know which refit to
build. The files are `build/filter_bank_layout_standin_lands_0.2_*tank_3.9_4.7*.json`.

### 9.4 The lands in openEMS with the part's real terminations (`land_em.py`)

`land_em.py` re-runs openEMS on section_em.py's stub section with the same mesh rules, ports, materials and lossless
runs. Each inductor is now a part on its pads:
- PEC end caps, 0.25 mm long, 0.5 mm wide and 0.45 mm tall, on the pads' inner ends;
- the winding as the lumped L || C between the caps' inner faces, across the body (0.5 x 0.35 mm, 0.05-0.40 mm
  above the pads).

Mesh: 370 x 218 x 17 = 1.37 M cells. Two runs of 7-9 minutes, each stopped at 420,000 steps with -31 dB of energy
left. The pads' scale and the lands were then fitted exactly as path_model.calibrate() fits them:

| openEMS model | pads | lands | rms | lands, pads held at x1.064 |
|---|---|---|---|---|
| lumped element across the pads' gap (section_em.py) | x1.064 | 0.308 nH | 0.0076 | 0.308 nH |
| part on its pads, end caps (land_em.py) | x1.023 | 0.348 nH | 0.0073 | 0.331 nH |

**Not conclusive to +-0.05 nH.**
- **Where the current enters the part hardly matters.** The two terminations agree within 0.04 nH. Raising the
  current into the caps adds about as much loop as it saves on the pads.
- **But both models count more than the board does.** Each puts Murata's L in a lumped element that spans 0.4-0.5 mm
  of the model, and the field round that span adds its own inductance on top. Murata's value is measured on a fixture
  compensated with a short bar of the part's size, which removes much of that span's inductance.
- **The board's true excess is therefore below 0.31 nH,** likely 0.1-0.25 nH, and openEMS at this mesh cannot place
  it within 0.05 nH. Placing it would need the winding's real geometry, or Murata's S-parameters with their reference
  planes.
- **So the review should carry the first-board VNA check of one GNSS tank.** The refit for the board (section 10)
  uses the range fit: lands 0.20 nH, with 0.10 and 0.31 nH at the tolerance corners.

## 10. The planned board (`build/planned_final.kicad_pcb`) with the refit values

**Inputs.**
- **The board:** the coordinator's planned final board, 2026-11-23 00:02. All its RF copper is planned:
  - every arm at its node by planned copper with its own via;
  - the 0402 rows at the courtyard pitch;
  - the L band rows at +-3.0 mm, the broadband rows at +-12.5 mm;
  - the legs symmetric (2.1 mm pin to balun, 1.35 mm of branch each).

  The extraction finds no signal vias on any path. It finds 4.7-6.2 mm of arm copper a row, where the router's build
  had 13-49 mm.
- **The refit:** the plain refit (tanks free), lands 0.20 nH, fitted over 0.10-0.31 nH (`refit_layout.py --board
  build/planned_final.kicad_pcb --lands 0.2 --lands-range 0.1 0.31`). It writes `build/filter_bank_layout.json`.
  - Larger tanks were not used (9.3): they traded the lands' uncertainty for the tank capacitors' tolerance and did
    not lift the worst board.
  - 0.20 nH comes from 9.4: openEMS was not conclusive, so the board gets the value whose refit is most robust over
    the range.
- **The model run:** `PATH_MODEL_VALUES=build/filter_bank_layout.json PATH_MODEL_TIE=1 PATH_MODEL_LANDS=0.2 path_model.py`
  produced `build/path_model.json`, `path_compare.png` and `path_mc_fan_A.png` / `_B.png`.
  - The figures of sections 3 and 4 are the 21:00 build's (`*_2100.png`, `build/path_model_2100.json`).
- **Untied pads, tied in the model.** On this board the 10 dB pad's shunt resistors (R?10, R?12, now 100 ohm), the
  ESD diode (D?01) and the DNP block C?19 have no copper to the line. The model ties each with a planned 0.4 mm stub
  (`PATH_MODEL_TIE=1`). Without them the "pad" is a lone 75 ohm in series.
- **Stock:** no refit value is stocked under 100. The lowest are L band C3 and C5 (4.3 pF W, GJM1555C1H4R3WB01D,
  C161326) at 2,034, from the project's JLCPCB stock list of 2026-11-22; every candidate is >= 1,000 by
  filters_bank's rule.

### 10.1 The masks, channel A

The design (filters_bank, lumped), the refit through this board nominally, and the worst of 224 Monte Carlo boards
(the board and the parts both drawn; lands 0.20 nH). "skirt" rows are the 50 MHz next to the GNSS stop band, and the
pass bands with their edges 50 MHz in.

| band | dB | design, lumped | refit, as laid | refit, worst of 224 boards | asked |
|---|---|---|---|---|---|
| high | pass 320-1450 MHz | -3.4 | -3.8 | -6.0 | -1 |
| high | pass 1450-1500 MHz | -4.7 | -5.2 | -7.6 | -3 |
| high | pass 300-1500 MHz | -4.7 | -5.2 | -7.6 |  |
| high | stop 1563.42-1587.42 MHz | -18.0 | -16.3 | -10.9 | -15 |
| high | stop 1559-1610 MHz | -16.0 | -14.9 | -9.8 |  |
| high | stop 2500-3700 MHz | -49.9 | -49.8 | -45.9 | -50 |
| high | stop 4300-5700 MHz | -79.9 | -85.0 | -69.1 | -50 |
| high | stop 6500-8000 MHz | -59.9 | -59.8 | -34.0 | -30 |
| high | stop 50-200 MHz | -20.0 | -20.4 | -19.5 | -20 |
| high | return loss 320-1480 MHz | 11.4 | 11.2 | 8.6 |  |
| high | mean pass-band loss | 2.6 | 2.8 |  |  |
| low | pass 10-250 MHz | -3.9 | -4.9 | -7.5 |  |
| low | pass 10-11 MHz | -1.8 | -2.4 | -2.9 |  |
| low | pass 240-250 MHz | -3.9 | -4.9 | -7.5 |  |
| low | stop 0.5-1.7 MHz | -81.2 | -86.4 | -85.7 | -30 |
| low | stop 1.7-3 MHz | -57.9 | -63.0 | -62.1 |  |
| low | stop 3-5 MHz | -33.2 | -38.0 | -36.9 |  |
| low | stop 290-300 MHz | -47.4 | -48.4 | -44.9 | -40 |
| low | stop 290-3000 MHz | -47.4 | -44.4 | -42.5 | -40 |
| low | stop 300-1500 MHz | -47.4 | -44.4 | -42.5 | -40 |
| low | stop 3000-8000 MHz | -44.6 | -105.4 | -96.1 |  |
| low | return loss 10-250 MHz | 10.8 | 7.4 | 6.5 |  |
| low | mean pass-band loss | 1.8 | 2.2 |  |  |
| L band | pass 650-1450 MHz | -5.2 | -13.3 | -31.5 |  |
| L band | pass 1750-1950 MHz | -4.5 | -9.7 | -19.7 |  |
| L band | pass 650-700 MHz | -2.7 | -3.2 | -3.9 |  |
| L band | stop 1559-1610 MHz | -43.5 | -37.0 | -27.3 | -25 |
| L band | stop 2500-3700 MHz | -49.6 | -53.0 | -46.4 | -40 |
| L band | stop 400-500 MHz | -35.0 | -35.8 | -33.1 | -30 |
| L band | stop 0.5-500 MHz | -35.0 | -35.8 | -33.1 | -30 |
| L band | stop 3700-4300 MHz | -71.1 | -89.4 | -73.4 |  |
| L band | stop 4300-8000 MHz | -77.0 | -82.7 | -62.1 |  |
| L band | return loss 650-1450 MHz | 11.2 | 8.4 | 3.8 |  |
| L band | return loss 1750-1950 MHz | 17.7 | 6.8 | 2.4 |  |
| L band | skirt 1400-1450 MHz | -5.2 | -13.3 | -31.5 |  |
| L band | skirt 1700-1750 MHz | -8.9 | -26.2 | -39.7 |  |
| L band | skirt 650-1400 MHz | -3.7 | -6.0 | -11.3 |  |
| L band | skirt 1800-1950 MHz | -3.8 | -6.2 | -19.7 |  |
| L band | mean pass-band loss | 3.1 | 4.3 |  |  |
| broadband | pass 10-1450 MHz | -5.3 | -14.1 | -39.4 |  |
| broadband | pass 1750-1875 MHz | -4.6 | -11.2 | -30.7 |  |
| broadband | pass 10-11 MHz | -2.1 | -4.1 | -5.2 |  |
| broadband | pass 200-1100 MHz | -2.2 | -2.9 | -4.2 |  |
| broadband | stop 1559-1610 MHz | -34.0 | -35.5 | -23.1 | -25 |
| broadband | stop 2500-3700 MHz | -54.0 | -61.1 | -47.9 | -30 |
| broadband | stop 0.5-1.7 MHz | -70.6 | -84.0 | -83.0 | -40 |
| broadband | stop 3700-4300 MHz | -68.5 | -78.2 | -51.7 |  |
| broadband | stop 4300-8000 MHz | -99.0 | -102.9 | -82.6 |  |
| broadband | return loss 10-1450 MHz | 9.8 | 7.6 | 3.9 |  |
| broadband | return loss 1750-1875 MHz | 11.4 | 7.2 | 3.2 |  |
| broadband | skirt 1400-1450 MHz | -5.3 | -14.1 | -39.4 |  |
| broadband | skirt 1700-1750 MHz | -9.7 | -28.2 | -34.9 |  |
| broadband | skirt 10-1400 MHz | -3.6 | -5.2 | -16.3 |  |
| broadband | skirt 1800-1875 MHz | -3.9 | -5.8 | -13.3 |  |
| broadband | mean pass-band loss | 1.9 | 2.4 |  |  |

**GNSS 1559-1610 MHz against the land inductance** (nominal; worst of 112 boards; 25 dB asked):

| band | 0.10 nH | 0.20 nH | 0.31 nH |
|---|---|---|---|
| L band | 38.7; 29.3 | 37.0; 27.3 | 34.5; 27.0 |
| broadband | 34.1; 29.3 | 35.5; 26.5 | 33.5; 22.7 |
| high band L1 +-12 MHz (15 asked; the design's worst board is 10.4) | 9.7; 7.5 | 14.9; 11.8 | 22.0; 18.2 |

**By band:**
- **High band.** Back to the design: 2.8 dB of mean loss (design 2.6), -3.8 / -6.0 dB at 320-1450 MHz (design -3.4 /
  -4.2), 49.8 dB at 2.5-3.7 GHz (50 asked). Its L1 rejection follows the lands, as every band's GNSS stop band does.
- **Low band.**
  - 290 MHz-3 GHz: 44.4 dB nominal, 42.5 at the worst board (40 asked).
  - 250 MHz: -4.9 dB (design -3.9), -7.5 at the worst board.
  - Return loss: 7.4 dB (design 10.5).
  - The 0603 pads (9.2) remain.
- **L band.**
  - GNSS: 27.0-29.3 dB at the worst board across all three land values. **It holds 25 dB over the whole land range.**
  - 400-500 MHz: 35.8 / 33.1 dB (30 asked).
  - 2.5-3.7 GHz: 53.0 / 46.4 dB (40 asked).
  - **The pass band's edges next to the stop band are lost:** -13.3 dB at 1450 MHz and -9.7 at 1750 nominally.
    With the edges moved in 50 MHz the band is -6.0 dB at 650-1400 and -6.2 at 1800-1950 MHz nominally (-11 / -20 at
    the worst board).
  - Mean loss 4.3 dB (design 3.1). Output return loss 4.0 dB.
- **Broadband.**
  - GNSS: 26.5-29.3 dB at the worst board for 0.10-0.20 nH, but 22.7 dB at 0.31 nH (23.1 on the worst of 224 at
    0.20).
  - 200-1100 MHz (PUMA): -2.9 / -4.2 dB.
  - 2.5-3.7 GHz: 61.1 / 47.9 dB.
  - The edges are lost as in the L band: -14.1 dB at 1450 and -11.2 at 1750.
  - Mean loss 2.4 dB (design 1.9). Output return loss 3.5 dB.

**So the values alone get the GNSS stop band but not its 1.40-1.45 / 1.70-1.75 GHz neighbours.** The layout's pads,
lands and per-part vias widen each PCT arm's stop band. Across the land uncertainty, the fit can hold 25 dB of
rejection only by widening it into the pass band's last 50 MHz each side. The choices:
- move the asked pass edges to 1400 / 1800 MHz (the L band then has -6 dB edges);
- measure the lands on the first board and refit at that value (9.2): a known land value lets the fit narrow the
  stop band again;
- accept 25 dB at the worst board only for lands up to about 0.25 nH in the broadband.

### 10.2 As laid against the design (nominal; balun pin 1 to LS5)

![the planned board against the design](path_compare.png)

| channel A (B identical) | design | refit, as laid |
|---|---|---|
| high band: mean loss / ripple / group delay p-p | 2.62 dB / 1.9 dB / 2.48 ns | 2.78 / 2.2 / 2.43 |
| low band | 1.76 / 2.6 / 79 ns | 2.21 / 3.4 / 90 |
| L band (650-1450; 1750-1950) | 3.14 / 3.0, 0.9 / 3.2, 1.3 ns | 4.32 / 10.8, 4.7 / 4.8, 2.3 |
| broadband (10-1450; 1750-1875) | 1.90 / 4.1, 0.9 / 64, 1.2 ns | 2.40 / 12.8, 6.1 / 95, 2.8 |
| the jack against budget.py's flat node, mean in band | | high -14.8, low -13.5, L -16.6, broad -14.3 dB |

Every remaining place where the as-laid response leaves the design by more than 0.2 dB in band or 3 dB in a stop band
is in `build/path_model.json` ("findings"), with the effects. In band they are:
- **high band:** 320-339 MHz (-0.6 dB), 545-845 MHz (-0.5), 1355-1480 MHz (-0.5 at 1480);
- **low band:** 10-29 MHz (-0.7 dB at 11 MHz: the refit's high-pass edge), 50-250 MHz (-1.0 at 250);
- **L band:** 650-910 MHz (-0.5), 1115-1450 MHz (-8.1 at 1450), 1750-1950 MHz (-5.2 at 1750);
- **broadband:** 10-25 MHz (-2.0 at 10: the refit took the 650 nH shunts to 470 nH), 189-1450 MHz (-8.8 at 1450), 1750-1875 MHz (-6.5 at 1750).

### 10.3 Monte Carlo (1000 boards, both channels; lands 0.20 nH)

In-band 95 % half-widths, the median over each band's 20 report frequencies (the worst frequency in brackets):

| | high band | low band | L band | broadband |
|---|---|---|---|---|
| magnitude (dB) | +-0.51 (2.0) | +-0.32 (1.2) | +-0.77 (11.5, at 1450 MHz) | +-0.46 (16.9, at 1450 MHz) |
| phase (deg) | +-16.9 | +-7.7 | +-29 | +-9.9 |
| phase, each board's delay removed (deg) | +-2.5 | +-1.5 | +-9.7 | +-6.7 |
| group delay (ps) | +-89 | +-167 | +-183 | +-302 |
| delay, sigma (ps) | 33 | 95 | 93 | 70 |
| A against B on one board, worst frequency | 1.7 dB, 27 deg | 1.0 dB, 15 deg | 7.9 dB, 44 deg | 11.8 dB, 81 deg |

Channel B is within a few percent of A.

**Variance shares** (magnitude / phase %):
- **The parts:** 49-78 / 5-31.
- **The laminate:** 11-19 / 38-56.
- **Etch:** 2-21 / 8-11.
- **Vias** (L band and broadband only): 20-25 / 4-5.
- **Assembly** (pads, fillet, placement): 5-27 / 17-29.
- **Copper, mask and registration:** under 4 % each.

The prepreg's thickness and er remain the board-level terms to order controlled.

![Monte Carlo, channel A, the planned board](path_mc_fan_A.png)

### 10.4 Lab calibration against flight, the planned board

Per C of the zone, median in band (95 % of the coefficient draws; the worst frequency):

| | high band | low band | L band | broadband |
|---|---|---|---|---|
| magnitude (dB/C) | 0.010 (0.011; 0.013) | 0.006 (0.007; 0.012) | 0.010 (0.012; 0.034) | 0.008 (0.010; 0.033) |
| phase (deg/C) | 0.032 (0.050; 0.13) | 0.019 (0.025; 0.09) | 0.054 (0.076; 0.19) | 0.027 (0.037; 0.21) |
| over the heater's +-0.65 C | +-0.007 dB, +-0.03 deg | +-0.004 dB, +-0.016 deg | +-0.008 dB, +-0.05 deg | +-0.007 dB, +-0.024 deg |

**Lab to flight at 1.5 GHz** (the other rows as section 5):
- the passive path: +-0.004-0.008 dB and +-0.02-0.05 deg in band;
- the band edges: 0.02 dB and 0.13 deg;
- the SMA outside the zone: +0.2 deg (0.5 at worst) going from 25 to -10 C;
- the rails: +0.014 / -0.009 dB;
- the active parts' unpublished delays: the bound, up to about +-1 deg.

**The calibration holds to about 0.03 dB and 1 deg, set by the chips.** The passive path contributes under 0.01 dB
and 0.05 deg.

**Procedure (S2d, 2026-11-26; parity item P28): calibrate in the flight RX_SEL state, the loopback deselected.**
- In flight the GTP (pod) or DCU (ECP5 board) RX is on the samplers, so each HD3SS3212's loopback port is open.
- Each flip-flop leg then carries its loopback line as an open stub through its 20 ohm tap (R?05/R?06 -> C?08/C?10 ->
  LOOP?_P/N -> the mux pin). The stub costs the leg about 5 dB at its quarter wave, 0.77-1.9 GHz for the release
  candidate's 9-47 mm lines.
- tx_path_12g models that state (its walked tree ends at the mux pin, 0.3 pF).
- With the loopback selected (the mux into the RX's 50 ohm) the transmit band changes shape. On the release candidate
  (tx_path_12g nominal, the jack's voltage, ch A / B), the in-band ripple peak to peak:

| row | loopback off (flight) | loopback selected |
|---|---|---|
| A | 4.6 / 3.9 dB | 3.4 dB |
| B | 5.0 / 4.8 dB | 2.7 dB |
| C | 4.8 / 5.5 dB | 4.6 dB |
| D | 6.3 / 8.6 dB | 5.2 dB |

- The shape differs by up to 2.3 dB (row B ch A at 0.2 GHz; D 2.1 dB) and the mean level by 1.6-1.8 dB.
- A chirp calibrated with the loopback selected and flown deselected carries those errors, about 70 times the 0.03 dB
  the calibration otherwise holds.
- Calibrate, and log RX_SEL with each calibration, in the flight state. A loopback test belongs before or after the
  calibration, never during it. The layout options (shorter loop lines, a larger tap) are sized in 11.10.
- **P28 decided (coordinator, 2026-11-26): option Y on both boards.** A second HD3SS3212 at each flip-flop, on the
  same RX_SEL, switches the loopback tap between the loop line and a 49.9 ohm-a-leg dummy (S2e, sim/p28_options.py;
  11.11).
  - Y shrinks the state difference to 0.26-0.39 dB (0.65 dB with a 62 ohm loop line) and the mean shift to 0.16 dB
    or less. It does not remove them.
  - **So this rule stays:** calibrate, and log RX_SEL, in the flight state.
  - Y's flight level is 1.2-1.9 dB below a stub-free leg's, since the dummy loads the Q node in flight.

**Procedure (thermal agent, 2026-11-26; adopted by the coordinator): calibrate with the fan on the cover.**
- **Why.** The cover's h over the zone follows the outside air: about 3.2 W/m^2K in still air and 4.3 in prop wash
  (each repo's docs/THERMAL.md).
  - Calibrated in still air, the heaters run at 1.1 W (ECP5) or 2.0 W (pod), against about 7 W in prop wash.
  - With still air's h 25 % under the estimate, two of the ECP5's loops sit at 0 W in the lab, and the swing to flight
    reaches 4.8 C.
  - With the fan, the lab's h is flight's, and only the air temperature differs (22 C against 0-40 C). The heaters
    then run at 3.3-3.8 W in the lab, every loop well clear of 0 W. The thermal search's lab case
    ("lab, fan, cover") is this one.
- **The airflow** (the model's case: the outside h on the shell equal to prop wash's, 35 W/m^2K):
  - One 120 mm axial fan (120 x 38 mm, 150-190 CFM class).
  - Its axis lies along the board's length, blowing over both faces from the cold end. Its face is 150 mm from the
    cover's end, and nothing is closer than 100 mm round the cover.
  - Set the speed so that a vane anemometer at the cover's middle, 10 mm above the roof, reads **5.5 +- 1 m/s**.
  - At that speed: laminar flow over the 115 mm compartment gives about 27 W/m^2K, plus 6 of radiation; the fan's
    turbulence adds more.
- **The check: the fan is right when the zone's heater power at steady state is the model's lab-fan value +-15 %.**
  - Steady state: all loops at 65 C, 30 min after warm-up; air 22 +- 2 C.
  - The model's value is the accepted layout's "lab, fan, cover" total in its docs/THERMAL.md.
  - Otherwise adjust the speed.
- **Calibrate with the fan on, and log its speed and the air temperature with each calibration.** This is the same
  rule as RX_SEL above: calibrate in the flight state.
- **Bring-up measures each cover's h** (docs/THERMAL.md "Bring-up"): still air and fanned, then the foam trimmed so that
  flight's h is within +-10 % of the design's.

## 11. Post-layout campaign, simulation agent S2 (2026-11-26; docs/SIMULATION_PLAN.md section 2)

The pod's release candidate (hardware/DroneChirp-TXR.kicad_pcb, rev B, six layers). Specs S2-1 to S2-3 were proposed
here and approved (SIMULATION_PLAN.md section 5). Every script is in sim/ (shared, pushed to DroneChirp-ECP5) and runs
with ~/.local/micromamba/envs/em/bin/python.

### 11.1 Item 1: each channel through every row, 10 kHz-12 GHz (`tx_path_12g.py`)

- **The model.** as_laid_rows' Row and Ends (the rows and the stub section as routed), plus:
  - the flip-flop's legs and the balun as a Thevenin source;
  - the POST and DET taps, the PE43711 (path_model's fit), the DNP pads, the 10 dB pad, the ESD diode and the 7.7 mm
    to the SMA (0.1 pF), all walked off the board.
  - The bank is one network: both PE42540s as absorptive 5-ports from their data-sheet table (`pe42540_s5`;
    isolation above 8 GHz extrapolated, `--iso-slope`), with all four rows on their throws.
- **Monte Carlo:** 300 boards. Data: build/tx_path_12g.json (`_slope20` for 20 dB/decade isolation) and
  build/tx_path_12g_curves.npz. Figure: docs/images/sim/tx_path_12g_s.png.
- **Result:** the path's suppression below the pass band, 3.7-12 GHz, worst board: A 81, B 92, C 67 (3.7-5 GHz),
  D 93 dB, against S2-1's 40. Round the row through the switches: 88 dB or more.
  - Row D's own rejection is 28 dB at 6-8 GHz (the LFCV-1450+ re-enters at 6 GHz). That is S2-2's noted exception; the
    stub section covers it.
- **Gaps:**
  - PE42540 above 8 GHz;
  - LFCV-1450+ s2p ends at 9 GHz;
  - B8666 digitised to 6 GHz;
  - PE43711 fitted to 6 GHz;
  - the balun above 3 GHz;
  - single-SRF LC models (no Murata S2P);
  - the SMA's 0.1 pF.

### 11.2 Intra-pair skew (`pair_skew.py`, `net_path.py`; build/pair_skew.json)

- **Method:** every leg from pin to pin through its blocks, each segment at its layer's eps_eff (outer 3.45, inner
  4.4), the vias at their depth.
- **Result:** 11 of 21 pairs fail the 2 % rule:
  - TX clocks -35 and -17 ps (legs on different layers);
  - GTP TX0 -100, TX1 +10.5, RX0 on its range, RX1 +93;
  - loopbacks -101 and +67;
  - sampler outputs +31 and +45.
- A pod fix agent is re-routing them. Its tune.py and release gate call pair_skew (it now owns pair_skew.py and
  rf_lines.py).
- Shared fix: extract_rf.NetGraph took every SMD pad as F.Cu (`_smd_layer`); as_laid_rows unchanged.

### 11.3 Item 3: the 3.75 GHz clocks (`clock_paths.py`; build/clock_paths.json, docs/images/sim/clock_paths.png)

- **Swing:** each CLK input sees 255-306 mV p-p single-ended on the minimum corner (403-473 typical), against the
  NB7V52M's 100 mV. That is 8.1-9.2 dB of margin.
- **Common mode** stays inside VCMR.
- **Taps:** 0.06 dB each.
- **Reflections:** the receivers' view back is -4 to -9 dB (unterminated LVPECL by design).
- **REFCLK:** 500-900 mV p-p against the GTP's 350 mV.
- **Crosstalk bound:** -21 dB between TX clock lane 1 and sampler lane 0 (Johnson's rule), to be checked in openEMS
  (the fan-out model, 11.6).
  - **Checked (S2d, 2026-11-26; the fan-out p5, docs/images/sim/fanout_xtalk.png):** at 3.75 GHz near end Q1P -51.2 /
    Q1N -26.2 dB, far end C723 -50.9 / C724 -27.4 dB: the victim's N leg beside Q2P at U103's 0.5 mm pitch.  The
    in-phase bound (near + far, both legs) is -20.4 dB, a 4.06 ps static pull: the estimate confirmed within 0.6 dB.
    Sampler lane 1 -63.9 dB, TX lane 0 -58.6 dB.
  - **Accepted, not a spec failure (coordinator):** a coherent, static offset between two outputs of one ADCLK944, which
    the injection fold (FRONTEND.md 1.5) measures; only its drift counts (femtoseconds).  FRONTEND.md's 3.8 ps is a
    different term (the flip-flops' clock-to-Q).  No re-pin.
- **Gaps:** the ADCLK944 and NB7V52M packages (no IBIS).

### 11.4 Item 4: the GTP lanes (`serdes_eye.py`; build/serdes_eye.json, docs/images/sim/serdes_eye.png)

- **Today's figures (S2f, 2026-11-26 about 13:30, build/tx_path_12g_board.kicad_pcb).** The leg models
  (clock_paths.leg_abcd: S1b's line library, the as-built line) changed after S2's 00:11 run, while the board did not.
  S2's file is kept as build/serdes_eye_s2_0011.json (and serdes_eye_s2_0011.png).
- **TX** (GTP to D, worst of 5 patterns x 3 terminations; width after 0.30 UI TJ, against 90 ps of setup + hold max):
  - TX0: 647 mV, 112 ps, **+22 ps** (RT 45, row A's pattern; S2: 715 mV, +13 ps);
  - TX1: 757 mV, 153 ps, **+63 ps** (S2: 771 mV, +63 ps).
- **RX** through the HD3SS3212 (150 mV and 80 ps needed):
  - samplers: 297 / 257 mV, 200 / 117 ps (S2: 297 / 265 mV, 200 / 133 ps);
  - loopbacks: not on this board since option Y (P28): its tap switch U?12 isn't on the release candidate, so rx_main
    skips them. S2's 190 / 200 mV, 100 / 92 ps were the pre-Y line (U201 Q straight to U711). They're rerun on the fix
    board.
- **All pass.**
- **Gaps:** the Brain-1 trace and the QTH are assumed (40 mm and 0.25 dB).

### 11.5 Item 5, circuit (`gnss_chain.py`; build/gnss_chain.json)

- **The input as routed:** 24.9 mm F.Cu, 8.1 mm In2, 2 vias, the ESD diode and the 33 pF. It costs 0.38 dB at L1
  (0.37 dB dissipative; S11 -27 dB).
- **Noise figure:** the pod's is 2.35 dB (budget.py's lumped 0.2 dB gave 2.18). The system noise figure at the element
  (28 dB antenna) is 2.517 dB against 2.516: no change that matters.
- **Out of band:**
  - the SAW gives 30 dB minimum at 3.3-4.2 GHz (the clock);
  - its rejection at L2/L5 is not specified (1164-1300 MHz lies between its 960 and 1427 MHz limits).

### 11.6 openEMS region models (`em_region.py`)

- **What it builds:** any board window, all six layers as zero-thickness PEC (the fills hole-free by cutting), the
  vias as one-cell posts, 7628 between, the PETG roofs at 7 and 5 mm (not conductive: mech/), MUR top and bottom, PML
  at the sides.
- **On pads:** lumped ports, 50 ohm terminations, 1 ohm links.
- **Runs** (one at a time, 4 threads; PIDs in build/em_runs/):
  - `em_region/bank_leak.py --ch A --excite 1 2 3 4 9`: channel A's bank, the rows' parts off and their pads 50 ohm.
    Log build/em_bankA.log; results sim/em_region/out/bankA_p*.npz. Analyse with `em_region/bank_analyse.py` (S2-3
    table, the path with the leak, docs/images/sim/bank_leak_A.png).
  - build/em_runs/queue1.sh (after the bank):
    - `em_region/strip_iso.py gnss --excite 3 5 7 9`: lane 0's strip with the cans as PEC boxes;
    - `fanout --excite 5`.
    - Analyse with `em_region/strip_analyse.py` (FRONTEND.md 3.3: 59 dB at L1; 3.4: the sampler-to-jack coupling).
  - build/em_runs/queue2.sh (after queue 1):
    - `em_stubs/section_12g.py`: the ECP5 board's 5 Gb/s stub section (item 6), built p1/p2 and thru;
    - then the pod's own section to 12 GHz (section_em.py stopped at 9 GHz).
    - Analysis to write: de-embed with thru and compare with sim/stubs_5g.section and filters_bank.stub_section.
- **Geometry checks:** docs/images/sim/em_bank_A_geometry.png, em_gnss_strip_geometry.png.

### 11.7 Status at hand-off (2026-11-26, about 00:45)

**The openEMS region models are not yet stable.** None of their results exist, so items 2 and 5 (EM), item 3's
fan-out check and item 6 are still open.
- **What went unstable:** em_region.py's runs (bank A, then a small 1-port/1-termination test) decay to -31 to -45 dB
  of energy, then climb back to 0 dB within 2,000-4,000 steps. It happened with:
  - PML at the sides (the planes and the 7628 running into it);
  - MUR on all six sides;
  - openEMS's default timestep, and the plain CFL step at 0.8.
- **What is ruled out so far:** the boundary type and the timestep.
- **The tests queued** (scratchpad stab/run_tests.sh; build/em_runs/stab_tests.pid; result in its summary.txt): the
  same small window
  - lossless (no kappa in the 7628),
  - without the PETG roofs,
  - both,
  - and without the 50 ohm terminations.
  The candidates are the conductive 7628 or the PETG slab touching the absorbing boundary, and the lumped elements on
  one-cell lines.
  - Last resort: give each termination and port a two-cell box (`vert()` in em_region.py), or stop every run at its
    energy minimum (watchdog) and report the leakage as an estimate.
- **Once a variant is stable:** set it in em_region.py and run build/em_runs/queue_all.sh. It runs, one job at a time
  with a watchdog:
  - bank A;
  - the GNSS strip;
  - the fan-out;
  - the two stub sections (section_12g.py uses section_em.py's verified 2.5D model, PEC under In1, and should be
    stable).
  - Then analyse with em_region/bank_analyse.py, em_region/strip_analyse.py and em_stubs/section_12g_analyse.py.
- **Process lessons:**
  - A job started with `&` inside a queue script outlives the script when the script is killed. Stop runs through
    openEMS's ABORT file in the run's own folder, or kill the job's PID (build/em_runs/current.pid) first.
  - The watchdog aborts the newest em* folder, so run one queue at a time.

## 11.8 Simulation agent S2b (2026-11-26): the region model made stable, and its geometry corrected

### 11.8.1 Why S2's region runs grew, and the fix (`em_region.py`)

- **S2's stability tests could not decide anything.** stab.py took `ports or R0.ports[:1]`, and no bank port lay in
  its window. Its port (U206.18, x 37.04) sat outside the domain (x <= 35.8) and snapped onto the MUR plane ("Excitation
  inside the Mur-ABC"). All five variants drifted up slowly, as (t - 3000)^2, which is that artifact.
- **The real failure was exponential:**
  - S2's bank A p1 reached -32 dB at step 4,150, then grew 46 decades in 10,000 steps, to NaN.
  - The fan-out and the GNSS strip did the same.
- **Ruled out:**
  - **the time step:** S2's 1.5266e-13 s is under the strict vacuum CFL on the smallest cells, 2.158e-13 s;
  - **the materials:** every element is passive (PEC, plain parallel-R terminations, kappa). openEMS's UPML treats a
    conductive slab in it as lossless, harmlessly.
- **The cause: small metal in or at the absorbing boundary.**
  - The old model ran every via post, pad, track end and fill edge through its 2 mm margin, which was exactly the 8 PML
    cells (or touched the MUR plane).
  - openEMS's MUR writes every edge of its plane, PEC included.
  - sim/em_stubs had already seen fence vias in a PML go unstable.
- **The model now (S2b):**
  1. **PML_8 on all six sides.** The top and bottom PMLs are in air, 1 mm beyond the PETG roofs.
  2. **The board's copper** runs as laid through a 2 mm buffer outside the window, with vias at least 0.3 mm inside
     it.
     - What crosses the buffer's edge (planes and tracks) is extruded straight through the side PMLs, uniform along
       their normal.
     - The corners are filled only where the buffer's corner is copper.
     - Option: `EXTRUDE=False` ends all copper at the PML's face, as em_lib/em3d.py does.
  3. **A DC-free Gaussian:** 6/6 GHz, a sine carrier (this openEMS build's `dc_free`), so no static charge is left for a
     boundary to integrate.
  4. **openEMS's default time step** (Rennings_2): 2.42e-13 s at 0.12/0.12/0.10 mm cells.
  5. **The mesh:** neighbouring cells within x1.3, no slivers, the PML cells exactly uniform (0.4 mm at the sides,
     0.6 mm top and bottom).
- **The proof** (docs/images/sim/em_region_stability.png): the same 6 x 15.3 mm window round SW1, with 3 ports, 5
  terminations and the C266 short.
  - The old model reached -28 dB, then grew exponentially, and was aborted at step 9,447.
  - The new one decayed monotonically to -90.2 dB at step 12,427: no plateau, no creep.
  - Its S11 at a throw is -31 dB; throw to throw is -78 dB at 0.5 GHz rising to -57 dB at 12 GHz; at most 0.2 % of the
    power comes back through the ports.

### 11.8.2 Geometry corrected in the region models

- **extract_rf.load() keeps one pad per (ref, number).** On the release candidate it drops 590 pads in 76 footprints:
  - each LFCG/LFCV filter's ~24 ground pads;
  - each PE42540's 9 exposed-pad sub-pads;
  - 3 of J701's 4 ground posts.
  - em_region.dropped_pads() puts them back as copper (cached in build/em_cache), never as ports or terminations.
    Bank A's posts go from 337 to 385, bank B's from 354 to 400.
  - extract_rf.py itself is unchanged: its (ref, number) dict is what the connectivity code expects.
  - Anything that uses it for geometry has the same blind spot.
- **J701 is a through-hole jack:** a 2 mm pin in a 0.2 mm ring gap to ground on F and B, with the inner layers void
  round it.
  - S2's port ran from the pin down to In3 inside the pin's own antipad, so it drove the pin's top half against its
    bottom.
  - The port is now in-plane on F.Cu across the ring gap, away from the track (`Region` takes a port as
    {name, a, b}).
- **Every port and termination is checked:** inside the window, with each end on copper (at least one copper edge at
  the node; all four models have 2 or more). Each element sits at the node near its pad's centre with the most copper
  edges at both ends.
- **Pads with no net** (an exposed pad left unassigned) are no longer terminated in strip_iso.

### 11.8.3 The as-built line (S1's field solve), and what it moves

- **path_model.LineModel("built")** is scaled to sim/em_lib/lines.py (S1's field solve, JLCPCB's 30.5 um of mask in
  the gaps): the 0.29/0.25 mm F.Cu CPWG at 52.89 ohm and eeff 3.219 at 3 GHz (`path_model.LIB`), with the model's own
  er(f).
  - Before, it was scaled to sim/em_stubs' openEMS line (52.1 ohm, eeff 3.48), whose 50 um of mask made the lines
    about 3.5 % long.
  - MASK_EEFF_EM is now 0.092 (S1: 2.948 bare, 3.219 with mask), not 0.126.
  - Over 0.5-12 GHz it gives 52.6-53.1 ohm and eeff 3.25-3.19, against the solve's 52.6-53.2 and 3.32-3.16. Its
    er(f) is milder than xsec's 7628, so electrical length is within about 0.5 % across the band.
- **as_laid_rows.py and tx_path_12g.py take `--line built`** (the default), which puts every CPWG piece on that line
  for the run (`as_laid_rows.use_built_line()`).
  - Until now they used filters_bank's design line, rf_lines' closed form: 49.8 ohm / 3.13 before S1's correction of
    cpwg_z0, 54.0 / 2.92 after it, and neither is the board's line.
  - filters_bank.py and results.json are unchanged; the designed values are fixed.
- **What it moves** (300 boards each, the release candidate; S2's figures on the old line in brackets):
  - **as_laid_rows:** every row mask within 0.5 dB nominal and 0.3 dB on the worst board. The refit need not be redone
    for the line. The shortfalls already known (sections 1, 9-10) are unchanged: B 1.3-3.7 GHz 30.5 dB worst; the C and
    D GNSS stops 21.2 and 13.0 dB worst.
  - **tx_path_12g, S2-1** (suppression below the pass band, 3.7-12 GHz, worst board): A 80.6/82.6 (81), B 92.6/92.4
    (92), C 67.0/67.1 (67), D 93.6/95.4 (93) dB, channel A/B, against 40.
  - **S2-2:** D's own rejection at 6-8 GHz is 27.8/28.7 dB worst (the known exception).
  - **Elsewhere:** mean losses move by 0.13 dB or less; deep stop-band figures move by plus or minus 1-4 dB.

### 11.8.4 Status at S2b's hand-off (2026-11-26, about 02:30)

- **The EM queue is running:** build/em_runs/s2b_queue.sh em.
  - PID files: s2b_queue.pid (the queue), s2b_current.pid (the running job); the job's scratch folder is in
    s2b_current.dir; the queue log is s2b_queue.log; aborts go to s2b_unstable.log.
  - It runs one excitation per job, each logged to build/em_runs/s2b_<job>.log: bank A p1, p2, p3, p4, p9; bank B
    the same; the GNSS strip p3, p5, p7, p9; the fan-out p5.
  - The thread count is read from build/em_runs/s2b_threads as each job starts. It is 2 while S2's stray bank job
    (PID 3274747, garbage) runs; raise it to 5 when that has gone.
  - The watchdog aborts a run whose energy climbs 15 dB above its lowest (or reads nan/inf), in that run's own folder.
  - To stop: kill the queue's PID first, then touch ABORT in the folder named in s2b_current.dir.
- **What the bank runs do:** they ring at about 10 GHz (a board cavity mode, Q about 50, damped by the 7628) after
  -30 dB, and decay about 1.1 dB per 300 steps to the -50 dB end. That is about 1.3 h an excitation at 2 threads.
- **The stub sections at 12 GHz** come from S2's old queue (PID 3271867, section_em's stable 2.5D model), which the
  owner left to finish: s12_ecp5_built/thru/_p2, then the pod's, in sim/em_stubs/out/.
- **Analysis, once the runs land:**
  - `sim/em_region/bank_analyse.py --ch A` (and `B`): S2-3 per row, and S2-1 with the leak. Writes
    build/bank_leak_<ch>.json and docs/images/sim/bank_leak_<ch>.png.
  - `sim/em_region/strip_analyse.py`: FRONTEND.md 3.3 at L1 (59 dB with the +6 dB pair bound), L5/E5b for the
    record, the 3.75 GHz clock at LNA1 (-32 dBm asked), 3.4's sampler-to-jack, and the fan-out's -21 dB bound.
    Writes build/strip_iso.json.
  - `sim/em_stubs/section_12g_analyse.py`: the EM stubs moved +1.5 % (S1's mask), the worst S21 over every row's
    image bands at 3.75 / 5 Gb/s. Writes build/section_12g.json, docs/images/sim/section_12g_pod.png and
    DroneChirp-ECP5's docs/images/ecp5/sim/section_12g_ecp5.png.
  - The analyses skip any npz without the new model's `version` (S2's unstable runs) or marked `aborted`.
- **Still to do:**
  - The circuit reruns on the pod fix agent's board when it is ready: pair_skew, clock_paths, serdes_eye,
    tx_path_12g --line built and gnss_chain.
  - Repeat the EM windows if its re-route changes them. They read build/tx_path_12g_board.kicad_pcb, the release
    candidate of 2026-11-25 23:12; build/rc_board_1125_2312.kicad_pcb is a frozen copy.
  - Then the ECP5 board: its pair list into pair_skew.PAIRS_BY_BOARD, and items 1-5.
- **Model gaps:**
  - Zero-thickness copper (Z a few ohms high).
  - A 0.12-0.13 mm mesh: the 0.15 mm tracks are a cell wide.
  - The parts are off (no coupling through their bodies), and the cover is PETG only.
  - J701's port is one radial element across its ring gap, not the coax.
  - The built line's er(f) is milder than the field solve's (about 0.5 % in electrical length across 0.5-12 GHz).

## 11.9 Simulation agent S2c (2026-11-26): the first EM results, S1b's library in the path models, the output match

### 11.9.1 The path models now use S1b's library (all pushed to DroneChirp-ECP5)

- **The SMA launches** (`tx_path_12g.LAUNCH_TX`, `read_s2p`, `launch_abcd`; `--launch`, `cap` = the old 0.1 pF):
  sim/em_lib/data/launch_sma/NAME.s2p, cascaded after the walked copper less its last 1.0 mm (port 2 is at the pad's
  edge).  The pod's OUT A/B: pod_built_c.  gnss_chain `--launch void|built|cap`: "void" is each board's own
  (gnss_pod_void_f, gnss_ecp5_void_f), "built" the RC's jack without voids (pod_gnss_c).
- **The lines:** every off-size F.Cu/B.Cu piece (tx_path_12g.line: the legs, necks, taps, clock and GNSS runs) is
  scaled from the 0.29/0.25 line by the field-solved grid's ratios (sim/em_lib/lines.Library; Z, beta^2 and alpha at
  each frequency), so the board's spreads carry over; In2/In3 pieces (clock_paths.inner_line) take the grid's Z and
  gamma directly.  `LINE_LIB = False` puts back rf_lines' closed forms.  It moves little (a 0.2 mm leg 62.7 -> 62.3 ohm).
- **The pads** (`as_laid_rows.use_em_pads`, `--pads em`, the default in as_laid_rows, tx_path_12g, bank_path,
  output_match, as_laid_fit): S1b's open-land fit, 0.102 pF an 0402 pad and 0.222 pF an 0603, against the design's
  0.075 / 0.15.  extract_rf's lines stop at the pads' outer edges, S1b's reference plane, so C_PAD is the whole pad.
- **Shared arms** (`tx_path_12g.shunt_groups`): two parts on one arm (D?01 and R?12; the POST and DET taps; the FF
  legs' choke and terminations) each had the whole arm; the shared copper now counts once.  The rows have none.
- **Bugs fixed on the way:** clock_paths.crosstalk() matched nothing after pair_skew moved to short net names and
  returned {} (it now raises when a lane has no segment); tx_path_12g copied any --board onto
  build/tx_path_12g_board.kicad_pcb, the EM queue's board (`--copy` now); gnss_chain had no `--board`.
- **On the RC, nominal:** in-band loss within 0.03 dB; output RL 0.2-1.2 dB worse with the launch; S2-1 -0.4 dB at
  3.7-5 GHz and +0.5 to +3.4 dB at 6-12 GHz (the launch's C-L-C reflects up there).  GNSS at L1: the RC's jack as
  built S11 -9.8 dB, NF_pod 2.43 dB counting the 0.48 dB mismatch; with the voids S11 -25.8 dB, NF_pod 2.29 dB; the
  system NF at the element 2.517 dB either way.

### 11.9.2 The output's return loss at the jack (`output_match.py`; docs/images/sim/output_match.png)

- **As laid, nominal, worst in band (ch A / B):** C -15.2 / -15.8 dB, D -16.1 / -16.8, B -18.3 / -19.6, A -25; on the
  worst of 300 boards C -11.2 (+-1.5 dB of ripple against VSWR 2).
- **The cause is the output section's own capacitance:** each piece alone at row C's worst (1.47 GHz): the pad as laid
  -19.8 dB (its 100/75/100 values alone -34.2: its 3 mm of internal line, the 1.15-1.75 mm x 0.4 mm arms, pads and ESL),
  the launch -25.4, the ESD with its arm and pad -24.6, the DNP C?16/C?17 pads -26.5 each, the 7.7 mm of 52.9 ohm line
  -32.7.  All of one sign.  Nothing behind the pad matters (the PE43711 at +6 dB changes nothing).
- **Spec (approved, section 5):** S22 <= -20 dB nominal and <= -17 dB on the worst board in every row's pass band.
- **The fix (approved; layout only):** the J?01 feed (7.7 mm) at 0.15 mm (a series L), R?10 / R?12 / D?01 within
  0.3 mm of the line on their own arms, no DNP C?16/C?17 pads, the pad at E96 95.3 / 71.5 / 95.3.  Worst board / p95 /
  median: C -18.4 / -20.5 / -24.8, D -19.2, B -22.6, A -27.7 dB; nominal C -27.4.  The feed alone: C -16.0 worst.

### 11.9.3 The first EM results

- **The queue** is build/em_runs/s2c_queue.sh (coordinator's order): S2b's bank A p2 adopted, then the fan-out, the
  GNSS strip, bank A p3/p4/p9, bank B.  About 2.7 h an excitation at 2-3 threads (bank A p1: 15,480 steps to -50.8 dB,
  ringing in the 10 GHz board mode).
- **Bank A p1:** row A's leak SW1 throw to SW2 throw -68.3 dB at 9.5 GHz against S2-3's -55 (+13.3 dB), <= -96.5 dB
  below 3.7 GHz (+41.5); to SW2's other throws -78 dB, to SW2's RFC -87.6 dB.  Below 0.5 GHz the DC-free pulse is
  weak and the -100 to -110 dB there is a floor.  docs/images/sim/bank_leak_A.png.
- **S2-1 with the EM bypass in the circuit** (`em_region/bank_path.py`): the coupling as mutual admittances between the
  bank's ten nodes (from S: Y_ij = -2 S_ij / (Z0 (1 + S_ii)(1 + S_jj))), solved nodally with tx_path_12g's own
  network and Monte Carlo draws.  bank_analyse's in-phase sum puts the leak between matched ports, but in a row's
  stop band its input reflects (up to twice the throw's voltage) and SW2's throw sees the row's output reactance, up
  to 12 dB more.  Row A: worst board 80.0 -> 80.7 dB (the 3.7 GHz edge is the row's); 6-8 GHz 149 -> 122, 8-10 GHz
  118 -> 103; its own rejection with EM 40.2 dB worst (S2-2: 30).

### 11.9.4 The EM pad capacitance, and rows A and B's two-part change (approved 2026-11-26)

- **The finding (S1b's lands):** 0.102 pF an 0402 pad and 0.222 pF an 0603 (In1 0.21 mm below, the pour 0.25 mm off,
  mask; de-embedded to the pads' outer edges, where extract_rf's lines stop), against as_laid_rows' 0.075 / 0.15.  The
  round-seven A/B refit (as_laid_fit) used 0.075 / 0.15; refit_layout's C/D values came through path_model's 0.11/0.22.
- **As laid with the EM pads** (300 boards, the RC, built line; nominal / worst board): row A's 420-3700 MHz stop 45.9 ->
  44.4 / 41.0 -> 39.7 (under its 40), its 350 MHz edge -3.70 -> -3.94; row B's pass band worst -3.82 -> -5.68 dB
  (1100 MHz -4.28 -> -4.76), its 1.3-3.7 GHz stop 30.5 -> 33.8 worst; rows C and D within 0.5 dB (D's stops better).
- **The full refit** (as_laid_fit --pads em --line built: 16 values, all in their family and footprint, stocked;
  build/as_laid_fit_empads.json) improves the nominal masks but not the tail: A's stop worst 36.9, B's 1.3-3.7 GHz
  worst 30.1.  Its cost is least squares over a 12-board ensemble, which fits the mean, not the worst board.  Not
  adopted.
- **The pick** (a greedy search from the old values, each refit change alone, scored on the worst of 300 boards with
  common random numbers): **C2105/C3105 (A-1 lpA C9) 6.6 -> 6.8 pF**, GJM1555C1H6R8WB01D (C2169817); **L2206/L3206
  (B-1 lp1300 L3) 10 -> 9.2 nH**, LQW15AN9N2G8ZD (C6287432).  Same footprints.  build/as_laid_fit.json carries them
  (the round-seven values otherwise), so tools/make_rows_revb.py picks them up; the record is build/filter_rows_rec.json
  and build/as_laid_rows_empads_rec.json.

| row, mask | asked | EM pads, old values: nominal / worst | with the pick: nominal / worst |
|---|---|---|---|
| A pass 10-350 MHz | | -2.42 / -3.11 | -2.59 / -3.47 |
| A stop 420-3700 MHz | 40 | 44.42 / 39.71 | 45.21 / **40.23** |
| A stop 0.5-1.7 GHz | 30 | 57.10 / 55.64 | 57.10 / 55.64 |
| A at 350 / 420 MHz | | -3.94 / -44.47 | -4.11 / -47.19 |
| B pass 200-1100 MHz | | -2.69 / -5.68 | -2.37 / **-4.59** |
| B stop 0.05-0.15 GHz | 40 | 46.03 / 45.26 | 46.04 / 45.27 |
| B stop 1.3-3.7 GHz | 40 | 48.37 / 33.75 | 47.75 / 32.75 (known short; 30.46 with the design pads) |
| B stop 2.5-3.7 GHz | 50 | 74.53 / 53.85 | 73.05 / 53.73 |
| B GNSS 1559-1610 MHz | | 48.43 / 43.52 | 47.81 / 42.93 |
| B at 1100 / 1300 MHz | | -4.76 / -48.76 | -4.43 / -47.93 |

  Channel B agrees within 0.02 dB.  Rows C and D are unchanged.

### 11.9.5 Status at S2c's hand-off (2026-11-26, about 07:00)

- **Results so far** (all on the RC, build/rc_board_1125_2312.kicad_pcb):
  - S2-3, bank A: row A +13.3 dB (3.7-12 GHz), row B +20.0 dB; S2-1 with the EM bypass, row A 80.7 dB worst board.
  - GNSS strip p3 (FF Q driven): 90.3 dB isolation at L1 (+6 dB pair bound) against 59 (+31.3 dB); L5 bound 87.3 dB.
  - ECP5 stub section in EM: -30 dB peaks at 9.9 / 10.4 GHz against the model's -65 to -70 (follows it to 7 GHz); the
    ECP5 path (the pod's rows as a stand-in) still holds S2-1: worst board 64.3 dB (C, 3.7-5 GHz), >= 81 dB at 8-12 GHz.
  - The canonical RC run (tx_path_12g --mc 300, S1b's launch, library lines, shared arms, design pads): S2-1 worst
    board A 80.0, B 95.3, C 66.4, D 96.5 dB (ch A).  The EM-pad and EM-tap rerun was going at the hand-off.
- **Running:**
  - build/em_runs/s2c_queue.sh (PID file s2c_queue.pid; running job s2c_current.pid / .dir; log s2c_queue.log; aborts
    s2c_unstable.log; job logs s2c_<job>.log; threads from s2b_threads, 5): the pod's stub thru (`--tag _s2c`), then
    the fan-out p5, GNSS p7/p9, bank A p3/p4/p9, bank B p1-p4/p9, GNSS p3/p5 only if missing (`have` skips valid ones).
    Stop: kill the queue's PID, then touch ABORT in the folder named in s2c_current.dir.
  - build/em_runs/s2c_circuit.sh (1 thread; PID files s2c_circuit.pid / s2c_circuit_current.pid; log s2c_circuit.log):
    tx_path_12g --mc 300 (EM pads and taps; becomes build/tx_path_12g*.json/npz), then bank_path --ch A --mc 300 (p1+p2).
  - Not ours (the owner's list): queue_all.sh 3271867 (section_12g: ECP5 p2, then the pod's built + thru; its thru
    will be aborted by its own watchdog, as the ECP5's was; the `_s2c` thru is preferred), abort_orphan.sh 3279244, and
    S2's queue1.sh 3266586 with its strip_iso gnss 3356720 (valid; p5 about 10:15; its p7/p9 will be aborted by
    abort_orphan; then a duplicate fan-out).
- **Analysing each result:** bank_analyse --ch A|B (S2-3) and bank_path --ch A|B --mc 300 (S2-1 with the bypass);
  strip_analyse (GNSS at L1/L5, the clock into LNA1, the fan-out's differential bound and phase pull against -21 dB /
  3.8 ps); section_12g_analyse (the stubs' notches and image bands) and section_path (the pod's, or --section ecp5).
- **To do:**
  - The pod fix agent's board: `build/em_runs/s2c_fix_reruns.sh SRC STAMP` freezes it as build/fix_STAMP.kicad_pcb and
    runs window_diff (which EM windows changed), pair_skew, clock_paths, serdes_eye, gnss_chain, as_laid_rows --mc 300
    and tx_path_12g --mc 300 (its own --copy).  After tools/make_rows_revb.py runs, the rows carry the 11.9.4 pick.
  - output_match --mc 300 again with the EM pads (07:00's run was nominal: C -14.4 / -14.9, the fix set -24.0 / -23.7).
  - The stub section's rise above 8 GHz: compare the pod's section_12g when it lands; proposed diagnostic EM set: the
    section with ideal inductors (no SRF), without the inductors' pads and vias, the stubs alone on the line, the line
    alone (the thru).
  - The ECP5 board (job 3): its own launch (ecp5_built_c; S1b's keyhole fix pending), gnss_ecp5_void_f, its pair list
    in pair_skew, and tx_path_12g on its copper (Ends.tail takes FB.STUB_PARTS, the pod's inductors: the 5 Gb/s values
    must be put in).
- **Model gaps added:** the launches and lands are lossless EM fits (cross-faded below 0.25 GHz); the taps' model is
  channel A's copper used for both; the ECP5 estimate uses the pod's rows; bank_path's coupling has only the excited
  columns (SW2's pads among themselves are zero) and lumps each node's coupling at the throw.

## 11.10 Simulation agent S2d (2026-11-26, 07:00-09:10): the stub section's diagnosis, the stubs' loss, the fan-out, the taps, P28

### 11.10.1 The stub section in openEMS against the circuit (`section_12g`; DroneChirp-ECP5 docs/images/ecp5/sim/section_12g_ecp5_diag.png)

- **In band, the ECP5 section's EM loss (-0.79 dB at 1.875 GHz) and S11 (-11 dB) are an artifact of the EM model.**
  - section_em's 7628 and mask are a constant conductivity, set for tan d 0.02 at 5.5 GHz (stubs_em.F_KAPPA). So
    tan d_eff = 0.02 x 5.5 GHz / f: 0.059 at 1.875 GHz, 0.44 at 0.25 GHz. The inductors are lossless.
  - A circuit with exactly those assumptions reproduces the EM within 0.06-0.10 dB over 0.25-3 GHz.
  - The -11 dB is at 50 MHz; the bare thru line shows -9.9 dB there. Over 0.25-1.875 GHz the EM S11 is -18.4 to
    -28.7 dB, at or better than the circuit's. The port-2 run (S22 -18.8 dB in band) is reciprocal within 1.75 dB
    wherever S21 is above -50 dB.
- **The real gap: the circuit's open stubs were lossless.** As implemented (11.10.2), the stubs' loss costs the section
  0.19 dB at 1.875 GHz on the pod (-0.45 -> -0.65 dB) and 0.21 dB on the ECP5 board (-0.41 -> -0.62).
- **Stop band (EM -30 dB peaks at 9.9 / 10.4 GHz):** these are the section's own transmission resonances (the circuit
  has one at 10.7 GHz), moved down by the real node capacitance. With the Nov-22 EM fit's C_NODE 0.25-0.30 pF and
  C_PAD1 0.136 pF (model 0.15 / 0.08), the circuit's peaks sit at 9.9-10.1 and 10.2-10.4 GHz.
  - Pad-to-pad gap capacitance across the inductors is ruled out: it deepens 9.5-11 GHz.
  - Not explained: the EM peaks are 13 dB higher than the circuit's, and a broad floor rises from -80 dB at 6 GHz to
    -50 dB at 8.5-9.6 GHz (circuit -70 to -108). That is a bypass.
  - S2-1 holds regardless (11.9.5: at least 81 dB at 8-12 GHz on the ECP5 estimate).
- **The diagnostic set (approved; queued):** build/em_runs/s2d_queue.sh, on the frozen copper
  build/s2d_ecp5_board_0715.kicad_pcb (the copper S2c's built run read, 55 vias), port 1, 12 GHz, E-field dumps at
  1.875 / 9.0 / 9.9 / 10.4 GHz into build/em_dumps/. In order:
  - D6 built+stitch (a fence and a 2.4 mm via grid);
  - D5 nostubs;
  - D1 ideal inductors (--ideal-l);
  - D2 built+nopads;
  - D3 plainbuilt.
  Analysis: `sim/em_stubs/section_diag_analyse.py`. Each case goes against its own circuit counterpart (the EM's
  assumptions, C_NODE 0.25 pF) as the "excess" of EM's band maximum over the circuit's. Built's excess is 26 dB at
  6-8 GHz, 21 at 8-9.6, 10-12 at the peaks and 36 at 11-12 GHz. A case that removes the bypass brings these down.
  Field maps: section_diag_fields_<case>.png.

### 11.10.2 The stubs' dielectric loss in the post-layout models (approved; pushed)

- **Code:** filters_bank.STUB_TAND (0, the design) / STUB_TAND_BUILT (0.018 = 7628's 0.02 filled as the CPWG) and
  stub_y(), used by:
  - FB.stub_section;
  - as_laid_rows.Ends.tail;
  - path_model's "design" stubs (its as-laid stubs already used the lossy line).
- as_laid_rows.use_built_line() calls use_stub_loss(), so every post-layout model has it (AL.STUB_LOSS = False to
  compare). results.json, refit_layout and stubs_5g's tuning are unchanged.
- **In-band change** (pod: tx_path_12g nominal, the full path; ECP5: its section, which on the pod agrees with the full
  path within 0.02 dB):

| row | pod mean / band top | ECP5 mean / band top |
|---|---|---|
| A | -0.02 / -0.03 dB | -0.01 / -0.03 dB |
| B | -0.05 / -0.09 dB | -0.06 / -0.11 dB |
| C | -0.11 / -0.21 dB | -0.13 / -0.21 dB |
| D | -0.07 / -0.13 dB | -0.08 / -0.15 dB |

  Output RL moves 0.4 dB or less.
- **The RC's canonical tx_path_12g with it** (300 boards; build/s2d_tx_path_12g_rc_stubloss.json, also
  build/tx_path_12g.json), S2-1 worst board:
  - A 105.3, B 94.9-96.1, C 68.0-68.3, D 89.8-90.0 dB;
  - lossless stubs: 103.7, 95.4-96.9, 67.0-67.4, 86.2-87.4 dB.
  S2c's lossless run is build/s2c_rc_1125_2312/tx_path_12g_empads_taps_losslessstubs.json.
- **bank_path A** (300 boards, p1 + p2, stub loss on): S2-1 with the EM bypass, worst board, A 90.4, B 98.9, C 68.0,
  D 90.0 dB. The rows' own rejection with EM is A 46.0, B 41.2, C 42.8, D 28.6 dB (6-8 GHz: S2-2's known exception).
- **The stub set follows the board:** as_laid_rows.stub_set_of(board) (from the Stub_*GHz footprints) and
  use_stub_parts("pod"|"ecp5"; the ECP5's from DroneChirp-ECP5 sim/stubs_5g.py and build/stubs_5g.json). tx_path_12g
  has `--stubs auto` (default). Ends.tail, FB.stub_section and FB.vary_section take them.

### 11.10.3 The fan-out (EM): accepted, not a spec failure

See 11.3: the in-phase bound is -20.4 dB (4.06 ps), confirming clock_paths' -21 dB / 3.77 ps within 0.6 dB. It is a
static, coherent offset that the injection fold measures. No re-pin.

### 11.10.4 The taps

- **ATTIN taps:** S1b's fp_taps_fixed.s4p is tx_path_12g's default (`--taps em`); the as-laid model is `em_laid`.
  - The planes are 1.8 mm either side, with 1.24 mm between the taps.
  - taps_abcd() replaces the walk from its first tap junction to its last. It records any model line the walk lacks
    (taps_extra_mm; on the RC 0.73 mm).
  - On the RC, nominal, laid -> fixed: mean level +0.00 to +0.13 dB; ripple A 2.93 -> 3.10, B 2.63 -> 2.68,
    C 4.72 -> 4.45, D 4.90 -> 5.08 dB; largest in-band change 0.27 dB.
- **`sim/tap_branches.py`:** tap branches on fast lines, each against the same taps with their pads on the line.
  - Built from S1b's lines, EM pads and via fit.
  - The land spec is taken as the change in the node's reflection on 50 ohm.
  - The legs' trees are data: GEOM, or `--geom FILE` (the form is in its docstring; a template is in
    DroneChirp-ECP5/build/tap_branches_geom_planned.json); `--board ecp5|pod`.
  - It reports the balun eye and the loopback eye at the RX.
- **The ECP5 board's taps as planned (HANDOFF_ROUTING 10.8):**

| branch | land spec (<= -20 dB to 6 GHz) | other | verdict |
|---|---|---|---|
| FF Q legs R?05/R?84/R14?1 (A and B) | -3.0 dB (a quarter wave near 5.2 GHz) | Q to balun -8.4 dB at 5 GHz; balun eye 187 mV against 310 mV ideal | fail |
| FF Q-bar legs R?06/R?85 | -3.8 (A) / -3.2 dB (B): the 17 / 46 mm router detours | loopback eye at the RX: A 160 mV / 87.5 ps, B closed | fail |
| CLK_MON_P C1433 + R1429 | -13.4 dB | passes with C1433.1 within 0.8 mm of R117.1 and pad to pad on (0.6 mm: -23.0 dB) | fail |
| CLK_MON_N R1440 (0.60 mm) | -25.3 dB | | pass |
| sampler D R?19 / R?13 | -21.9 dB; -35 dB in the GNSS band | D level -0.02 to -0.04 dB | pass |

  A tap helper re-plans the legs and CLK_MON_P to these targets and runs tap_branches.py; S2d's successor checks its
  final geometry.
- **The pod's legs at 3.75 Gb/s** (build/tap_branches_geom_pod_{rc1,roundB}.json):
  - land spec: RC1 -11.1 to -12.9 dB, round B -4.4 to -4.9 dB. Fail both; round B's tree is 5.3 mm against RC1's
    2.9 mm.
  - balun eye, loopback off: RC1 214 / 259 mV against ideal 230 / 336; round B 212 / 239 mV against 226 / 349.
  - loopback eye at the GTP RX: 179-181 mV over 158-192 ps, a pass everywhere.
  - To be re-planned like the ECP5's.

### 11.10.5 P28: the loopback line's stub, and the RX_SEL state (`sim/loopback_stub.py`; docs/images/sim/loopback_stub.png)

- **The finding:** with the loopback deselected (flight), each flip-flop leg carries its loopback line as an open stub
  through its 20 ohm tap. The transmit band's shape then depends on RX_SEL.
  - On the RC: ripple 3.9-8.6 dB with the loopback off against 2.7-5.2 dB selected.
  - Shapes differ by up to 2.3 dB and the level by 1.6-1.8 dB.
  - Procedure note in 10.4 (calibrate in the flight state).
- **Sized** (re-planned legs on the RC's path; tx_path_12g's LEG_ABCD hook; the ECP5's legs as a stand-in on it):
  - With a 20 ohm tap at 4 / 8 / 12 / 20 mm from C?08 to the mux, the worst state difference is
    0.71 / 0.87 / 2.57 / 3.43 dB (pod) and 0.68 / 1.06 / 2.54 / 3.47 dB (ECP5).
  - The mean shift is 1.1-1.8 dB at every length: the selected loopback's 70 ohm load.
  - Row A keeps a 0.6-0.7 dB floor from C?08 (100 nF: 159 ohm at 10 MHz); a 1 uF C?08 is untested.
  - Rows B-D fall under 0.5 dB at about 4 mm.
  - The ECP5's 5 Gb/s balun eye with the stub: 363 / 288 / 273 / 215 mV.
  - A 30 ohm tap gains 0.1-1.1 dB on the shape and costs the loopback eye 0.7-0.9 dB of margin on the pod (162-166 mV
    against 150 mV). Not recommended.

### 11.10.6 State at the hand-off (2026-11-26, about 09:10)

- **Running:**
  - S2c's EM queue (build/em_runs/s2c_queue.sh, PID 3510433; job s2c_current.pid / .dir; 5 threads from s2b_threads)
    is on GNSS p7 (from 08:48), then GNSS p9, bank A p3/p4/p9, bank B p1-p4/p9.
  - S2d's diagnostic queue (build/em_runs/s2d_queue.sh, PID 3539950; s2d_current.pid / .dir; threads from
    s2d_threads, 5; log s2d_queue.log; aborts s2d_unstable.log) waits for s2c_queue, then D6, D5, D1, D2, D3.
    - Stop it: kill its PID first, then touch ABORT in the folder named in s2d_current.dir.
    - To run D5/D6 early on freed threads (if the owner stops queue1.sh): kill 3539950, then start
      `s2d_queue.sh d6 d5`, and later `s2d_queue.sh d1 d2 d3`. Never two instances (one set of PID files).
  - S2d's circuit queue (s2d_circuit.sh) is idle. It waits for s2c_circuit before each start.
  - The owner's: queue_all.sh 3271867 (section_12g pod built at about -38 dB, about 09:40; then its thru, aborted by
    its own watchdog, then pod p2); queue1.sh 3266586 (GNSS p5 at -44 dB, about 09:30-10:15; then aborted p7/p9 and a
    duplicate fan-out); abort_orphan.sh 3279244.
- **To do:**
  - The pod's built stub section (s12_pod_built.npz): run section_12g_analyse.py and section_path.py (the pod's own,
    now with the _s2c thru), and compare with the ECP5's (11.10.1).
  - GNSS p5 / p7 / p9: strip_analyse.py (L1 59 dB, L5 67 dB, the clock at LNA1, the sampler to the jack).
  - Bank A p3/p4/p9 and bank B: bank_analyse --ch A|B (S2-3), then bank_path --ch A|B --mc 300 (S2-1 with the bypass,
    every row).
  - The diagnostic set: section_diag_analyse.py as each lands.
  - The pod fix board, when the coordinator says so:
    - `build/em_runs/s2c_fix_reruns.sh SRC STAMP` (it uses s2c_circuit.sh; check that no s2c circuit job is running);
    - then `output_match.py --mc 300` (EM pads);
    - report against every spec, with the in-band level/ripple change from the fixed taps (11.10.4) as placed.
  - The tap helper's final geometry: tap_branches.py `--geom`.
  - The ECP5 board (job 3, when routed): tx_path_12g `--board .../DroneChirp-ECP5.kicad_pcb --launch ecp5_built_c`
    (the stubs auto-detect to the 5 Gb/s set); pair_skew's list; gnss_ecp5_void_f; S1b's via results into
    clock_paths.
- **Model gaps added:**
  - The EM's constant-conductivity dielectric overstates loss below 5.5 GHz and understates it above.
  - tap_branches' far ends and the loopback lines are assumed (its docstring).
  - loopback_stub puts the ECP5's legs on the pod's path.
  - The re-planned legs are a sketch of the tap helper's design, not its geometry.

## 11.11 Simulation agent S2e (2026-11-26, from 09:10): C?08, the feed, P28's options, the pod's stub section, the LTCC footprints

### 11.11.1 C?08 at 1 uF, and the legs' feed (`sim/loopback_stub.py --c08`; docs/images/sim/loopback_stub_c08.png)

- **A 1 uF C?08 changes nothing:** within 0.01 dB (0.15 dB at its 0.7 uF / 0.45 nH corner) at 4-15 mm, both boards'
  legs.
  - 100 nF is 0.16 ohm at 10 MHz (11.10.5's "159 ohm" was its reactance at 10 kHz), against the ~56 ohm of the
    selected loopback.
  - Keep CL05B104KO5NNNC. CL05A105KA5NQNC (C52923; 0.838 uF at 0 V, 82 % at 2.5 V, SRF 9.56 MHz) gains nothing:
    above 33 MHz both are their ESL.
- **Model fix:** tap_branches.choke_z had stopped at L?87. Both boards fit L?88 (10 uH || R?88 680 ohm). The feed
  was 27 ohm at 10 MHz against 479 ohm. CFG feed "full" is now the default ("s2d" keeps the old).
  - With the full feed, row A's state floor is 0.46-0.51 dB at 15 MHz, the same 0.4-0.5 dB as rows B-D at 4-6 mm: the
    loopback's load on the Q node.
  - The P28 sweep at 4/8/12/20 mm: pod 0.53/0.87/2.57/3.43 dB, ECP5 0.52/1.06/2.54/3.47 dB (S2d's in *_s2dfeed).
  - The legs' land numbers are unchanged; the balun eyes rise 4-12 mV.

### 11.11.2 P28's options (`sim/p28_options.py`; build/p28_options*.json; docs/images/sim/p28_options.png)

- **Decided: Y on both boards** (coordinator, 10.4): a second HD3SS3212 at each flip-flop on RX_SEL, the tap to the
  loop line (test) or a 49.9 ohm-a-leg dummy (flight).
- **The model:**
  - the (a) legs on the pod RC's path (ch A, nominal);
  - the lanes' lines as the 0.20/0.15 pair's odd mode (49 ohm);
  - the HD3SS3212 as TI's SLAR119 S-parameters (ON) plus COFF 0.8 pF and a 125 fF isolation C (fits OIRR to
    0.75 dB);
  - the main mux's off pin at 0.8 pF (tap_branches has 0.5).
- **Results** (worst row; pod / ECP5):

| | X (mux under the balun) | Y (decided) | Z (today) |
|---|---|---|---|
| state shape difference | 0.92 / 0.72-0.99 dB | 0.34-0.39 / 0.26-0.29 dB | 2.4-2.8 / 2.5-2.9 dB |
| mean shift between states | 1.1-1.8 dB | 0.16 dB or less | -1.8 to +0.8 dB |
| flight level against X | 0 | -1.2 to -1.9 dB | to -2.4 dB |
| balun eye, flight | 379 / 352 mV | 311 / 296-298 mV | 226-308 / 205-262 mV |
| loopback eye (150 mV asked) | 188 / 188-190 mV | 178-179 / 178-179 mV | 186-188 / 193 mV |
| sampler eye | -1 dB | unchanged | today |

- X's GNSS coupling, 2D on the same layer: 0.5 mm -29 dB; 1 mm -42 (fenced -50); 2 mm -57 (fenced -66). Its In2
  route under In1 couples only at the via antipads.
- **To do:** rerun Y with the board agents' geometry: `p28_options.py --geom FILE --tag T`. The FILE form is in the
  script's header.

### 11.11.3 The pod's built stub section (openEMS; build/section_12g.json, section_path.json)

- **In band:** EM -0.77 dB at 1.875 GHz, the EM's dielectric artifact (the EM-assumption circuit gives -0.69 dB).
- **Stop band:** the excess over the EM-assumption circuit (C_NODE 0.25 pF) is 7 / 4 / 2 / 12 / 10 dB at 6-8 /
  8-9.6 / 9.6-10.2 / 10.2-11 / 11-12 GHz. That is a mild bypass; the ECP5's was 26 / 21 dB.
- **S2-1 with it** (RC, 300 boards, worst board): A 105.3 (90.4 with bank EM), B 94.9-96.1, C 68.0-68.3, D 72.3-72.6 dB
  (8-10 GHz; 89.8-90.0 with the circuit section).

### 11.11.4 The LTCC filters by their footprints (`sim/lfcv_em.py`; as_laid_rows.use_ltcc_em; tx_path_12g/as_laid_rows `--ltcc-em`)

- **FL?401 by S1c's fp_lfcv.s4p** (four pad ports; it replaces C?407.2's pad to FL?402.1's). The vendor .s2p goes
  across 3-4.
- **The rows' LFCG by S1b's fp_lfcg.s4p:** FL?101 its own part; FL?201, FL?304, FL?403 labelled stand-ins on the
  same GE0805C land. The walk loses 0.31 mm of line each side.
- **The vendor files' reference planes** (TB-526+ and kin; not settled by the vendor's notes):
  - "pins" takes the planes at the part's pins;
  - "deembed" removes 0.30 pF (LFCV) / 0.10 pF (LFCG) a port;
  - "walk" was the model so far.
- **Row D, the bound (deembed against pins):** level 0.10-0.11 dB, ripple 0.29-0.77 dB, shape 0.54-0.89 dB. Rejection
  43.1 dB or more in every band.
- **Rows A-C:** level within 0.03 dB, ripple within 0.08 dB, shape within 0.09 dB. Nominal rejection A 60.0-61.3,
  B 67.0-68.4, C 55.0-56.0 dB (S2-2: 30).
- **Coordinator's setting for the fix board's rerun and the ECP5's job 3:** both hooks on, **"deembed" the nominal**
  (now the default of `--ltcc-em` in tx_path_12g and as_laid_rows) and **"pins" the bound**. Results files record it
  (`ltcc_em`).
- **S1c's lumped-port sign fix** changes none of these cascades: the pin ports flip together and end in one-ports or
  one 2-port. tx_path_12g's fixed taps were checked numerically (0.0).

### 11.11.5 GNSS p5: the GTP TX0 lane into the GNSS input (strip_analyse; build/strip_iso.json): FAIL

- **At L1, with TX0 P driven:** J701 -49.3 dB, FL701 input -48.0 dB. Isolation is 48.0 dB for one leg and 42.0 dB as
  the two-leg bound, against FRONTEND 3.3's 59 dB: **a fail by 11-17 dB.**
- **L5 bound 48.3 dB** (67 asked for a tri-band lane). The flip-flop's Q (p3) gives 96.3 dB.
- **The cause, on the copper as built:**
  - TX0_N runs on F.Cu 1.41 mm from J701's pin centre;
  - TX0_P crosses the J701-FL701 input line and has its via beside it;
  - the legs are routed apart (64.2 / 83.7 mm).
- **The fix asked:** reroute TX0 as a delay-matched coupled pair clear of the jack and the input line, or under a
  solid In1 with right-angle crossings and its vias outside the can.
- **To check:** EM p6 (the N leg) and a rerun on the fixed copper (not started; the machine is loaded).
- **Note:** the owner's queue1 left aborted gnss_p7 / p9 files (66 s). S2c's p7 will overwrite p7; strip_analyse
  skips aborted files.

### 11.11.6 P29: the GNSS keep-out checker (`tools/launch_check.py --gnss-keepout`)

- **The rule** is in SIMULATION_PLAN 5. The per-board table is GNSS_KEEPOUT.
- **Results (JSON in the session scratchpad, s2e/boards/):**
  - pod RC1: 63 violations on 10 nets (TX0/TX1 0.20-0.34 mm from the jack lines; P2C_CLK, REFCLK and RX near G?_N1);
  - pod rw2: 344 on 10 nets (P2C_CLK_P 285 along lane 1's chain; TX0/TX1 0.20-0.63 mm);
  - ECP5 la6_t3: 0, but its DCU TX lanes are unrouted.
- **EM approved** (ahead of the D-runs) on the pod's rerouted copper, after `--gnss-keepout` shows 0 violations:
  - `strip_iso gnss --board FIX --excite 5 6` (TX0 P/N into lane 0);
  - `strip_iso gnss1 --board FIX --excite 5 6` (TX1 P/N into lane 1).
  - "gnss1" is S2e's mirror of lane 0's model: window (62, 52)-(102, 93); it builds at 7.74 M cells with every port on
    copper. strip_analyse reads both.
  - P2C_CLK_P gets a port and a run only if the reroute leaves it within 3 mm of a GNSS line.
  - Pass: 59 dB at L1 with the +6 dB pair bound.
  - ECP5 job 3: the checker, then ECP5 versions of both regions (the pod's coordinates don't fit its placement).

### 11.11.7 State at S2e's hand-off (2026-11-26, about 10:15)

- **Running (not S2e's):**
  - S2c's EM queue (3510433): GNSS p7 (-27 dB at 10:11), then p9, bank A p3/p4/p9, bank B p1-p4/p9.
  - S2d's diagnostic queue (3539950) waits for it, then D6, D5, D1, D2, D3.
  - The owner's queue_all.sh is on the pod stub section's port 2; queue1.sh is still alive. abort_orphan.sh has ended.
  - The owner's queue1 left aborted gnss_p7/p9 files (66 s). S2c's p7 overwrites p7; strip_analyse skips aborted
    files.
- **S2e's circuit runner:** build/em_runs/s2e_circuit.sh (idle; PID files s2e_circuit.pid / s2e_circuit_current.pid;
  log s2e_circuit.log; each job's output in s2e_<name>.log). It waits for S2c's and S2d's circuit queues.
- **To do, in order:**
  - GNSS p7 / p9 as they land: strip_analyse.py. p7 is the clock at LNA1 (-32 dBm asked); p9 is the sampler to the
    jack (FRONTEND 3.4: -81 / -59 dB).
  - P29's EM: strip_iso p5/p6 on the pod's rerouted copper when Pod fix agent 2 sends it (approved). Rerun
    `launch_check --gnss-keepout` on it first. The same for the ECP5's DCU TX lanes at job 3.
  - P28 Y on the board agents' real geometry: `p28_options.py --geom FILE --tag T`.
  - The re-plans' legs: `tap_branches.py --geom FILE --board ecp5|pod`. Judge against the land spec (-20 dB to
    6 GHz), the balun and loopback eyes, and the in-band ripple with the loopback off.
  - Bank A p3/p4/p9 and bank B: bank_analyse --ch A|B (S2-3), then bank_path --ch A|B --mc 300 (S2-1 with the
    bypass).
  - The D-runs: section_diag_analyse.py as each lands. The pod's section showed only a mild bypass (11.11.3).
  - The pod's fix board: build/em_runs/s2c_fix_reruns.sh SRC STAMP. It now runs with --ltcc-em deembed by default.
    Then `tx_path_12g.py --ltcc-em pins --mc 0` as the bound, and output_match.py --mc 300.
  - The ECP5's job 3, the same settings.
- **Model gaps added by S2e:**
  - p28_options: the ECP5's loop-line lengths today are assumed equal to the pod's; the HD3SS3212's off state is a fit
    to the data sheet's OIRR.
  - lfcv_em: the vendor files' reference planes are bounded, not known. fp_lfcg stands in for FL?201/304/403.
  - X's GNSS coupling is 2D (same layer); via apertures are not modelled.

## 11.12 Simulation agent S2f (2026-11-26, from 10:20): P29's tooling, GNSS p7, SW1's off-throw leak, pair rows by role, the ECP5's clocks at 5 GHz

### 11.12.1 GNSS p7: the 3.75 GHz clock into lane 0's GNSS input (strip_analyse; build/strip_iso.json): PASS

- U103 Q0's P leg into the first SAW's input: -61.1 dB at 3.75 GHz (J701 -65.0 dB).
- The bound at LNA1 is +2 dBm + (-61.1) + 6 (both legs) - 30 (SAW0) = **-83.1 dBm against FRONTEND 2.7's -32 dBm**,
  a margin of 51.1 dB.
- For the record: at L1 the leg is -80.5 dB into the jack or SAW; -66.9 dB into the sampler's D at 3.75 GHz; the worst
  anywhere from 0.05 to 12 GHz is -21.7 dB into the sampler's D, out of band.
- The run took 2.92 h and ended normally. p9 (the sampler to the jack, FRONTEND 3.4: -81 / -59 dB) started 11:44 in
  S2c's queue.

### 11.12.2 SW1's off-throw leak in bank_path (S1c's fp_pe42540; `bank_path.py --offthrow max|add|none`)

- compact.json pe42540.offthrow_leak, built from S1c's four runs.
  - It goes in as mutual admittances from node 0 (BANK_A_IN / U206.13) and node 1 (ROW_AA_IN / U206.18) to the off
    rows' throws, in parallel with the vendor 5-port's isolation.
  - Worst at 3.7-12 GHz: bank line -> row D -57.9 dB; row A's RF1 -> row B -60.9 dB.
- The bank region's EM measures RFC-to-throw too, so `max` (the default) takes the larger term per entry; `add` sums.
- U206.23 is excluded (S1c: non-physical; bounded at a -58 dB termination error). U206 stands in for channel B and
  for the ECP5.
- **S2-1, channel A, worst of 300 (bank A's EM columns 1-2 only):** A 90.0, B 92.9, C 66.7, D 84.0 dB.
  - With the leak or without it, the same to 0.1 dB, nominal or on the worst board; `add` gives the same.
  - Files: build/bank_path_A_s2f_prelim*.json. S2c's bank_path_A.json is untouched.
- bank_path also takes `--suffix` for its outputs.

### 11.12.3 P29's tooling (pushed)

- **`strip_iso.py --tag T`** writes out/<T>_p<k>.npz and its own scratch directory (tags gnss_fix, gnss1_fix), so a
  run on another board can't overwrite the release candidate's results or share S2c's scratch.
- **`strip_analyse.py --suffix _fix`** writes build/strip_iso_fix.json and docs/images/sim/gnss_lanes_fix.png (no
  fan-out).
  - With both legs in, it adds the pair's sum bound max_f(|S_vP| + |S_vN|) and the balanced |S_vP - S_vN|, for the
    record.
  - The pass mark is the worse leg + 6 dB, at least 59 dB at L1; L5 is recorded against 67 dB.
- **A region guard** (session scratchpad s2f/region_guard.py BOARD): checks that the gnss/gnss1 regions' hard-coded
  port pads (J701/J801, FL?01, U?01, C?01/C?02, U103, U?10, T?01) and the GNSS chain's parts haven't moved against the
  release candidate. Run it on the frozen fix board before its EM.

### 11.12.4 Pair rows by role, not index (pair_skew.find_pair; pushed)

- **The bug:** serdes_eye.RX took PAIRS[17]/[18] for the sampler outputs; the pod's loopback split moved them to 19/20,
  and p28_options failed ("U712 has no pad on /LOOP0_P"). serdes_eye.LANES and clock_paths.LANES were indexed too.
- **The fix:**
  - `find_pair(kind, p_net, start, end, board_name)` returns exactly one row of the repo's PAIRS_BY_BOARD list.
  - RX holds (the row into U?11, the row out of it). Option Y's loopback is RX_PRE's tap row (U?01 -> U?12) and then
    the loop line.
  - rx_main and clock_paths skip, with a note, a leg a board can't walk.
- **Checked:** every role resolves on both boards' lists, and p28_options' pod sampler eye runs again (302.7 mV, S2e's
  302.6). The switch helper's run_p28.py wrapper can go.

### 11.12.5 The ECP5's clocks at 5 GHz (clock_paths: FC by board, `--rate/--out/--img`)

- **No earlier ECP5 result used the pod's legs.** The pod's rows can't be walked on the ECP5's boards, except
  U102 -> U103, which is the same path on both. The "8-9 dB" and "eyes pass" are the pod's (11.3-11.4), and the pod
  reruns identically.
- **gate_final2 / tap1b, min corner, against NB7V52M's 100 mV:**
  - sampler lane 0 7.7 dB;
  - sampler lane 1 6.3 / 7.0 dB (N leg 208-224 mV);
  - TX clock lane 1 (Q2, tap1b) 7.4 dB;
  - CLK_FO2 703 mV diff typical; RFoutA 975 mV.
  - TX clock lane 0 and CLK_SM are routed on neither board.
- **So the ECP5's margin is 6.3-7.7 dB, not 8-9.** q2_abut's 0.2-0.6 dB is still covered.
- **Flags against the 4 ps intra-pair limit** (phase at 5 GHz, reflections included): sampler lane 1 12 ps, CLK_FO2
  13-14 ps, tap1b's Q2 -55.5 ps. These are for pair_skew on the board agents' current copper.
- **serdes_eye can't run on the ECP5:** no board has its DCU TX lanes or RX mux paths routed. The script is also the
  pod's (3.75 Gb/s, the GTP, the Brain-1 carrier) and needs a DCU mode at job 3.

### 11.12.6 serdes_eye's DCU mode (`--driver gtp|dcu`, `--unrouted-mm L`, `--out/--img`; pushed)

- **dcu** (the ECP5's default; FPGA-DS-02012-3.4):
  - 5 Gb/s with no carrier or QTH;
  - TX 1.0 V p-p at the setting plus its -25 % corner, 0.75 V; edges 50 ps; TJ 0.25 UI;
  - RX 150 mV, the eye open over 0.35 UI (0.65 UI tolerance at 3.125 Gb/s; 5 Gb/s is TBD).
  - Only main() applies it; importers keep the GTP's constants.
- **`--unrouted-mm`** stands in a 0.29 CPWG for both legs of an unrouted row (no series parts).
- **gate_final2, 30 mm stand-ins:**
  - RX1 from sampler 1 (real G1_Q) 344.5 mV / 150 ps;
  - RX0 (all stand-in) 499 mV / 169 ps;
  - TX0/TX1 716 mV / 175 ps at -25 %, +35 ps.
- **The pod (gtp) code is unchanged, but 11.4's figures are stale** (the leg models changed after S2's 00:11 run).
  Today: TX0 647 mV, +22 ps; TX1 757 mV, +63 ps; RX0 297 mV / 200 ps; RX1 257 mV / 117 ps. All pass.

### 11.12.7 State at S2f's hand-off (2026-11-26, about 13:40)

- **Running (not S2f's):** S2c's queue (3510433), GNSS p9 from 11:44 (about 3-4 h), then bank A p3/p4/p9 and bank B
  p1-p4/p9. Its last step, gnss_35, is skipped by ejob (valid p3/p5 exist). S2d's queue (3539950) waits on it.
- **S2f's circuit PID file:** build/em_runs/s2f_circuit.pid (idle).
- **To do, in order:**
  - P29 EM: when the coordinator sends Pod fix agent 2's board, freeze a copy; run `launch_check --gnss-keepout`
    (0 violations) and region_guard; then `strip_iso gnss --board FIX --tag gnss_fix --excite 5 6` and the same for
    gnss1 with `--tag gnss1_fix`, two at a time if the load allows (about 3.7 h each). Then
    `strip_analyse --suffix _fix`. P2C_CLK_P only if the checker still puts it within 3 mm.
  - GNSS p9 (PID 3723125, from 11:44, about 3-4 h): `strip_analyse.py` when it lands (FRONTEND 3.4: sampler to
    jack -81 / -59 dB).
  - The bank runs as they land: bank_analyse --ch A|B, then the final `bank_path --ch A|B --mc 300` (the off-throw
    leak is in by default).
  - Then the D-runs, P28 Y / the legs on the board agents' geometry, the fix board's reruns and ECP5 job 3 (11.11.7).
    Job 3 includes `serdes_eye.py` (dcu by default) and `clock_paths.py` (5 GHz by default) on the routed ECP5
    copper, from the ECP5 repo with `--out build/..._<board>.json --img docs/images/ecp5/sim/..._<board>.png`.
  - The pod's serdes_eye.json (00:11) is stale against today's leg models: rerun it with the fix board's reruns.
  - Sent to layout agent 7 by the coordinator: the ECP5 clock legs' phase skews at 5 GHz (11.12.5).
