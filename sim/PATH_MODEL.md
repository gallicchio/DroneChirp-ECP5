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
  - `sim/em_region/strip_analyse.py`: FRONTEND.md 3.3 at L1 (59 dB with the +6 dB pair bound; for RC3 re-stated on
    2026-12-17 as per leg with phase kept, plus DS187's 12 ps TOSKEW, 5 ps carrier skew and 5 % imbalance at worst
    phase, the pair bound kept as information; DETAILS.md and DECISIONS 2026-12-17), L5/E5b for the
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

## 11.13 Simulation agent S2g (2026-11-26, from about 13:00): P29's EM, GNSS p9, the bank runs, the fix board, ECP5 job 3

### 11.13.1 The region guard is in the repo

- `sim/em_region/region_guard.py BOARD [REF_BOARD]` (was S2f's scratchpad copy; 11.12.3). The paths are now
  repo-relative, and it exits 1 if a port pad moved or is missing. The regions it guards are the pod's.
- Self-test on the release candidate against itself: OK, 0 GNSS-chain pads moved. Pushed.

### 11.13.2 GNSS p9: the sampler's input (U710 D) into lane 0's chain and the transmit chain (strip_analyse; build/strip_iso.json)

- The run: S2c's queue, 11:44-13:33 (1.82 h, 35,840 steps to -50.6 dB). strip_analyse reran on the release
  candidate's gnss p3/p5/p7/p9 and fanout p5; the p3/p5/p7 rows are unchanged.
- **FRONTEND 3.4 (re-radiation through the transmit jack): PASS.**
  - Into the balun's output T201.1 at L1: -120.5 dB. Through each row's chain from the balun to OUT A at L1, the
    sampler-to-jack coupling is -157.7 dB (row C), -157.8 (D), -182.8 (B), -188.3 (A).
  - The worst row has 76.7 dB of margin against the poor-isolation -81 dB, and 98.7 dB against the typical -59 dB.
  - The run has no port on the chain after the balun, so I also checked the flip-flop's Q pad. U710 D -> U201 Q at L1
    is -97.9 dB, and adding row C's chain (-37.2 dB) gives about -135 dB, still 54 dB under -81.
- **A finding beyond 3.4, against FRONTEND 2.7 (the chain's own stability: output-to-input isolation at least 85-95
  dB in band, 73 dB of gain plus 10-20 dB of margin):**
  - U710 D -> FL701.1 (the first SAW's input) is **-73.7 to -74.1 dB over L1** (1559-1610 MHz).
  - U710 D -> J701 is -80.1 dB.
  - The curve is smooth, with no resonance: -82 dB at 1.2 GHz, -75.4 dB at 1.5 GHz, -69.6 dB at 2 GHz.
  - That's 73.7 dB of isolation against 85-95 dB, **11-21 dB short**. With 73 dB from the SAW's input to the sampler
    the loop gain is about -0.7 dB, at the edge of oscillation, with large in-band gain ripple.
  - The model has the chain's parts off, each pad 50 ohm to In1, and the cans as closed PEC boxes. So this is the
    board's EM path alone, round the parts. The parts' own reverse isolation would only add to it.
- **The geometry that suggests a path (not yet isolated by EM):**
  - Both ends of the chain run on In2, under the cans' east walls, which shield F.Cu only.
  - G0_N1 (C701 -> FL701): In2 at x 59.35 mm, y 53.8-60.8, via at (59.35, 60.8) inside can 1.
  - G0_D (can 2 -> U710.2): In2 at x 59.75, y 68.6-80.6, vias at (58.8, 68.6) inside can 2 and (57.09, 81.75).
  - The two vias are 7.8 mm apart, and both are through-vias that drive the plane-pair cavities.
- **Not yet run:** lane 1's mirror (gnss1 p9, U810 D -> FL801). That's a new EM job, so I've asked the coordinator.

### 11.13.3 P30: a diagnostic EM of lane 0's chain isolation (sim/em_region/p30_diag.py; pushed)

- **What it is:** strip_iso's gnss model on today's (RC1) copper, model-only (the board file is untouched),
  excitation 9 (U710 D). It's the same 7.74 M-cell mesh as p9, so the results compare directly.
  Figure: docs/images/sim/p30_geometry.png.
- **Variant a: fences and wall stitching.** The routing is unchanged.
  - GND posts at 1.0 mm both sides of G0_N1's and G0_D's In2 segments, 0.6 mm off the centreline.
  - Both lane-0 cans' wall lines stitched at 1.25 mm.
  - A post is a through via where it clears every other net on every layer. Otherwise it's a model-only partial
    post: In1-In3 for a fence, F-In3, F-In2 or F-In1 for a wall.
  - Placed: 103 posts.
    - fences: 10 through, 24 In1-In3;
    - walls: 40 through, 29 blind (7 F-In3, 10 F-In2, 12 F-In1);
    - 41 points skipped: other vias within 0.6 mm (22), S_GNSS_EN on In3 (9), +2V8_GNSS and +3V3_PLL on In2 (14).
  - Through vias alone don't fit along G0_D's In2 run: Net-(R521-Pad2) (0.6 mm, B.Cu, x 60.6) runs under it, and
    S_GNSS_EN (In3, x 60.9) under both cans' east walls. So the buildable version of a needs that copper moved.
- **Variant b: the chain's ends on F.Cu inside the cans.** Each end crosses its wall on In2 only, between a via
  0.8 mm inside and one outside, with a GND via each side of the crossing where one fits (3 of 4).
  - G0_N1: F.Cu C701 -> (59.35, 55.0); In2 under the north wall to (59.35, 56.6); F.Cu to FL701.1.
  - G0_D: F.Cu C702.2 -> (59.5, 69.52) -> (59.5, 76.6); In2 under the south wall to (59.75, 78.6); today's In2 and
    via on to U710.
  - G0_V3 (LNA3's supply, F.Cu at x 59.55) blocked that path. It's fed from U705.6 instead of U705.2; the parts are
    off in the model.
  - The GND fills are voided round the new copper. The old vias' antipads are left as 0.85 mm holes.
- **Other lines under both cans** (they link the two compartments and the outside; candidates if neither variant
  fixes it):
  - S_GNSS_EN on In3 at x 60.9, y 44-74: under both cans' east walls, 1.55 mm from G0_N1's In2 leg and 1.15 mm from
    G0_D's, in a slot of the In2 striplines' reference plane;
  - +3V3_PLL on In2 (0.4 mm), diagonal across both cans, 2.0 mm from G0_N1's via;
  - S_REF_MON on B.Cu, diagonal across both cans;
  - Net-(R521-Pad2) on B.Cu under can 2's east wall;
  - +2V8_GNSS on In2 inside both cans.
- **The model's cans are optimistic.** strip_iso's cans are closed PEC boxes whose walls touch F.Cu all the way round.
  - The real Harwin S03-15100300 (0.15 mm nickel silver, one piece, non-vented) sits in six SMT clips per can
    (SH711-716), so the wall touches ground only at the clips, up to about 9 mm apart.
  - Harwin publishes no shielding figure for it.
  - IEEE P2716's round robin (Dawson et al., Univ. of York) found small board-level shields at about 35 dB (stripline
    method), with seams, gaps and corner joints as the leakage. A removable-lid can measured in the low 40s dB
    (Electronic Design).
  - A crude slot estimate for a 9 mm gap at L1, 20 log(lambda / 2L), gives about 20 dB.
  - So a can is worth 20-40 dB at L1, not infinite. What that costs here is the coupling of the paths the can now
    blocks, attenuated by 20-40 dB and added to the paths under it. This run doesn't size that. A seam model
    (walls lifted one cell, touching only at the clips) would.
  - Until then, judge the PEC-can result against the 95 dB end of 2.7's range.
- **Variant c: the seam model.** Approved, and queued after a and b (build/em_runs/s2g_queue.sh).
  - Today's copper, on p9's mesh. Each can wall is lifted one mesh cell (0.126 mm) off F.Cu and touches it only at
    the six clips per can (SH711-716, SH721-726), each 2.3 mm along the wall.
    - A can resting on solder mask sits lower than that, so the model errs pessimistic.
  - It also writes E-field maps at 1575 MHz on four planes: mid In1-In2, mid In2-In3, mid In3-In4, and 1 mm above
    F.Cu. They go to build/em_runs/p30_dumps/.
  - Until it lands, PEC-can results are judged against 95 dB.
- **Variant d (proposed, not run): today's copper without the four foreign nets** (S_GNSS_EN, +3V3_PLL, S_REF_MON,
  Net-(R521-Pad2)), their footprints filled with GND. It would test the rule "no other net under a GNSS can's
  footprint on any layer except ground and the chain itself".
- **Variant d: approved and implemented** (`p30_diag.py d`). Today's copper, PEC cans.
  - Removed in the window: S_GNSS_EN, +3V3_PLL, S_REF_MON and Net-(R521-Pad2), 82 segments and 11 vias.
  - Their footprints (0.35 mm round the copper) are filled with GND where the fill joins existing GND fill: In3 70
    mm2, B.Cu 65, In2 56, In1 11, In4 10, F.Cu 8. Five floating pieces were dropped.
  - +2V8_GNSS is kept.
  - It runs beside c (build/em_runs/s2g_queue_c.pid, s2g_queue_d.pid), after a and b.
- **Judging:** a, b and d against 95 dB (PEC cans); c against 85 dB (seamed cans).
  - `p30_diag.py --report` prints all of them.
  - `--fieldmap PNG` draws c's L1 field maps, with each foreign line's excess over its plane.

### 11.13.4 Bank A's EM complete (p1-p4, p9): S2-3 PASS (bank_analyse --ch A; build/bank_leak_A.json)

- p3/p4/p9 ran in S2c's queue, 13:34-14:57, each to -50 dB or lower.
- **S2-3, worst band per row** (every row's worst is at 3.7-12 GHz, against -55 dB):

  | row | worst leak | margin | at |
  |---|---|---|---|
  | A | -68.3 dB | 13.3 dB | 9.5 GHz |
  | B | -75.0 dB | 20.0 dB | 11.7 GHz |
  | C | -75.0 dB | 20.0 dB | 11.9 GHz |
  | D | -83.1 dB | 28.1 dB | 9.5 GHz |

- C's and D's GNSS stops are at -104.5 and -108.7 dB against -40.
- SW1 RFC -> SW2 RFC is -91.8 dB at worst (8-12 GHz).
- The path's 3.7-12 GHz suppression with the leak, nominal: A 106.9, B 100.8, C 73.0, D 111.0 dB.
- **S2-1, channel A, final (`bank_path --ch A --mc 300`, all five EM columns, the off-throw leak at max):**
  - Worst of 300 boards: A 90.5, B 92.1, **C 66.8**, D 84.1 dB.
  - That's **PASS** by 26.8 dB on the worst row against 40 dB.
  - S2f's preliminary (columns 1-2 only) was 90.0 / 92.9 / 66.7 / 84.0, so the last three columns change nothing
    that matters.
  - S2-2 (row rejection, a goal): D at 6-8 GHz is 28.6 dB, the known D-7 exception; every other row is over 30.
  - Files: build/bank_path_A.json and docs/images/sim/bank_path_A.png. S2c's earlier bank_path_A.json is replaced
    by this final.

### 11.13.5 P30 a and b, and a model bug: strip_iso's cans had no walls (fixed in sim/em_region.py; pushed)

- **a and b, U710 D -> FL701.1 over L1** (`p30_diag.py --report`):

  | run | at L1 | into J701 |
  |---|---|---|
  | today's copper (p9) | -73.7 dB | -80.1 dB |
  | a: fences + wall stitching | **-92.0 dB** | -98.7 dB |
  | b: ends on F.Cu, wall tunnels | **-92.2 dB** | -92.2 dB |

  - Each cuts the dominant path by 18 dB or more.
  - Their curves turn ragged below about -90 dB, where p9's was smooth. That's the model's floor at L1: a 6 GHz
    pulse with little energy at L1, and a -50 dB end criterion.
  - So both are "92 dB or better": a pass against 85 dB, unresolved against 95 dB.
- **The bug: the cans' walls were never in the FDTD.**
  - em_region drew each wall as a zero-thickness PEC sheet at the can's nominal x or y, which isn't a mesh line, so
    openEMS dropped it. The 8 "Unused primitive (Box) in property copper" warnings in every gnss log are those 8
    walls; I confirmed it with a two-step run that put the walls in a property of their own.
  - So every strip_iso gnss/gnss1 run to date (p3, p5, p7, p9, S2e's p5/p6, P30 a/b) had lid-only cans, open on
    all four sides 3 mm high.
  - **The fix:** Region.build snaps each wall to the nearest mesh line, a move of 0.065 mm at most; the mesh is
    unchanged. Only strip_iso gnss/gnss1 use cans.
  - No non-GND F.Cu copper lies under a snapped wall, in either model.
  - Victims inside a can (FL701.1 / FL801.1) were over-coupled. J701 / J801 and their input lines are outside the
    cans, so P29's jack-side numbers should move little.
- **c and d restarted at 15:20** with the fix, an L1-centred pulse (`--f0 1.6e9 --fc 1.5e9`, 0.1-3.1 GHz) and a -60 dB
  end criterion (`--end-crit 1e-6`), so they resolve beyond 95 dB. A rerun of the p9 baseline with walls (w) has been
  requested from the coordinator.
- **Coordinator's decisions:** w, the baseline (today's copper, walled PEC cans, the L1 pulse, -60 dB end), is
  approved. It's queued straight after c and d (build/em_runs/s2g_queue_w.pid), since the load was 48. a and b with
  walls are held until w, c and d are in.
- **The earlier in-can results were lid-only.** Each victim inside can 1 (FL701.1) was open on four sides; J701 and
  the input line were not shielded either way. The jack and SAW ports at L1 (and p7 at 3.75 GHz):

  | run | J701 | FL701.1 (first SAW) |
  |---|---|---|
  | p3, FF A Q | -96.3 dB | -96.3 dB |
  | p5, TX0 P leg (S2e) | -49.3 dB | -48.0 dB |
  | p7, clock Q0 | -80.5 dB | -80.5 dB |
  | p7 at 3.75 GHz | -65.0 dB | -61.1 dB |

  - Where the two ports agree, the coupling lands on the input line outside the can and runs to both ends, and the
    walls can't change it.
  - p7's 3.9 dB SAW excess at 3.75 GHz is the in-can part. Its LNA1 bound used -61.1 dB and has 51 dB of margin.
  - These are rerun only if w shows the walls matter by more than a few dB.
- **P29's jack-side result doesn't change materially with the walls.** TX0's P leg into J701 is -49.3 dB and into
  FL701.1 -48.0 dB, within 1.3 dB of each other.
  - So the coupling is onto the input line outside can 1: TX0_N 1.41 mm from J701's pin, TX0_P crossing the line at
    (41.8, 53.8), 3.7 mm west of the can.
  - Walls can remove at most that 1.3 dB, which leaves about 49 dB against 59. P29's fix is still required.
  - The fix runs (gnss_fix / gnss1_fix) will have the walls.

### 11.13.6 P30 c and d: the coupling runs through the stripline layer between the chain's own In2 legs

- Both runs use the L1 pulse and the -60 dB end (reached at 28,985 steps). The curves are smooth, so these are
  resolved levels, not the floor.

  | run | U710 D -> FL701.1 at L1 | judged against | margin |
  |---|---|---|---|
  | c: today's copper, seamed cans (walls 0.126 mm up, 12 clip contacts) | -73.6 dB | 85 dB | -11.4 dB |
  | d: walled PEC cans, the four foreign nets removed and back-filled with GND | -74.1 dB | 95 dB | -20.9 dB |
  | p9, lid-only, for reference | -73.7 dB | | |

- **The foreign nets account for 0.4 dB at most.** The can walls, seamed or not, change nothing here: c equals the
  lid-only p9 within 0.1 dB. w, the walled PEC baseline, confirms which.
- **The field maps** (docs/images/sim/p30c_fieldmap.png; build/p30c_fieldmap.json):
  - G0_D's In2 leg lights the In1-In3 stripline layer. The field spreads north through the unstitched In2 area
    between the cans (x 55-62) to G0_N1's In2 leg about 8 mm away.
  - +3V3_PLL picks up field: 9.7 dB median above its neighbours mid In2-In3, 18.9 dB at most. But removing it (d)
    changes nothing.
  - S_GNSS_EN carries nothing: its median excess is -5.4 to -0.5 dB.
  - Inside can 1, 1 mm above F.Cu, the field is about -100 dB below the peak.
- **So P30's fix is what a and b did:** fence the chain's inner-layer legs In1 to In3, or keep the ends on F.Cu inside
  the cans. Each takes it to 92 dB or better, at the old floor. Whether either reaches 95 dB needs a and b rerun
  with walls and the L1 pulse; the coordinator is holding that.
- The hdf5 reader needed openEMS's format: one complex dataset FieldData/FD/f0 (3, nx, ny, 1), with the mesh in
  metres.
- **X, the separation for 95 dB with unfenced legs (from c's maps, no new EM):**
  - Mid In1-In2 the field falls about 3-3.5 dB/mm from G0_D's In2 leg towards G0_N1's: -48 dB at y 68, -60 at 64,
    -72 at 61, -87 at 55.
  - Today the near ends are 7.8 mm apart (via to via) for 73.7 dB. 95 dB needs about 7 mm more: **X is about
    15 mm** (17 mm with 6 dB in hand), at today's stitching density.
  - Lane 1's legs are 15.4 mm apart, so lane 1 should sit near 95 dB as routed. gnss1_fix with excitation 9 tests it.
- **a and b rerun with walls** (tags p30aw, p30bw; the L1 pulse, -60 dB end), from 16:45 beside w. Approved, with a
  + b combined to follow if either is marginal.

### 11.13.7 P30 w, aw, bw: b passes 95 dB, a is 1 dB short (build/p30_report.json; docs/images/sim/p30_isolation.png)

- All five runs use walled cans, the L1 pulse and the -60 dB end. The curves are smooth and resolved.

  | run | U710 D -> FL701.1 at L1 | judged against | margin |
  |---|---|---|---|
  | w: today's copper, walled PEC cans | -73.7 dB | 95 dB | -21.3 dB |
  | c: today's copper, seamed cans | -73.6 dB | 85 dB | -11.4 dB |
  | d: w without the four foreign nets | -74.1 dB | 95 dB | -20.9 dB |
  | **aw: fences + wall stitching** | **-94.0 dB** | 95 dB | **-1.0 dB** (85: +9.0) |
  | **bw: ends on F.Cu, wall tunnels** | **-101.5 dB** | 95 dB | **+6.5 dB** |

- **Seam cost (c - w): 0.1 dB.** The walls themselves cost nothing here either: w equals the lid-only p9 to 0.1 dB.
  So the earlier lid-only in-can results (p3, p7) stand, and no rerun is needed (the coordinator's threshold was "more
  than a few dB").
- **The foreign nets' share (w - d): 0.4 dB.**
- **b passes with 6.5 dB, a is marginal.** a's buildable form also needs R521's B.Cu trace and S_GNSS_EN's In3 run
  moved (11.13.3).
- **ab** (b plus 8 In1-In3 fence posts on the In2 that's left) is running from about 18:40 (approved if either was
  marginal). It's tagged p30abw.
- Today's copper (w) at L5 (1.2 GHz): -80.8 dB, for a tri-band lane's record.
- **The fix board's P30 EM (Pod fix agent 4's fin19/fin20)**, when it arrives:
  - Excitation 9 runs on a tag of its own with the L1 pulse and -60 dB end: `strip_iso.py gnss|gnss1 --board FIX
    --tag gnssL1fix|gnss1L1fix --excite 9 --f0 1.6e9 --fc 1.5e9 --end-crit 1e-6`. The default pulse's floor at L1
    is about -90 dB.
  - P29's legs (--excite 5 6, tags gnss_fix / gnss1_fix) keep the default pulse, as RC's p5 did.
  - strip_iso.py now takes --f0/--fc/--end-crit, and em_region records `pulse` and `end_crit` in each npz's info.
    Both are pushed.
  - Judged with `p30_diag.py --report --tags gnssL1fix,gnss1L1fix` (port 2 is FL701.1 / FL801.1) against 95 dB,
    and against bw's 101.5 dB.
  - The pod's copper differs from b: tunnels at x 34.6 (lane 1 45.4) in the board agents' frame, which is
    extract_rf's minus 25 mm; G0_D down the can's east side at 34.6; U705 pins 2 and 6 both connected; 5-6.5 mm of
    In2 left outside the cans, 19 of 42 fence points placed.
- **ab (b plus 8 In1-In3 fence posts on the In2 that's left): -100.7 dB at L1**, against b's -101.5 dB, the same to
  within the model's run-to-run differences.
  - Fencing the leftover In2 outside the cans buys nothing. Once the ends are on F.Cu inside the cans, the leftover
    In2 isn't the path.
  - So the fix board's partial fencing of its 5-6.5 mm of outside In2 (19 of 42 points) shouldn't cost margin.
    Expect about 100-101.5 dB on the fix board.

### 11.13.8 Bank B's EM complete (p1-p4, p9): S2-3 PASS, S2-1 PASS (build/bank_leak_B.json, bank_path_B.json)

- p1-p4 and p9 ran in S2c's queue, 14:57-19:03, each to -50 dB.
- **S2-3, worst band per row** (every row's worst is at 3.7-12 GHz, against -55 dB):

  | row | worst leak | margin | at |
  |---|---|---|---|
  | A | -64.8 dB | 9.8 dB | 9.7 GHz |
  | **B** | **-57.6 dB** | **2.6 dB** | **11.9 GHz** |
  | C | -69.4 dB | 14.4 dB | 11.6 GHz |
  | D | -77.1 dB | 22.1 dB | 11.0 GHz |

- Row B is the tightest result in the bank so far, though resolved well above the model's floor.
- SW1 RFC -> SW2 RFC is -91.6 dB at worst.
- **S2-1, channel B, final** (`bank_path --ch B --mc 300`, all five columns, the off-throw leak at max):
  - Worst of 300 boards: A 95.0, B 83.7, **C 67.0**, D 83.6 dB.
  - That's **PASS** by 27.0 dB against 40.
  - S2-2: D at 6-8 GHz is 28.7 dB, the known D-7 exception; the other rows' worst is 36.9 dB.
  - Figure: docs/images/sim/bank_path_B.png.
- **Both channels are now final:** S2-1's worst board is 66.8 dB (A) and 67.0 dB (B), both on row C.

### 11.13.9 State (S2g, 2026-11-26 about 19:15; updated as things land)

- **Done:**
  - region guard moved into sim/em_region/ and pushed;
  - GNSS p9: FRONTEND 3.4 PASS; it found P30;
  - P30's diagnosis: w/c/d/aw/bw/abw. b passes at 101.5 dB, and the path is the In1-In3 layer between the chain's
    In2 legs;
  - em_region's can-wall bug fixed;
  - bank A and bank B final: S2-3 PASS, S2-1 66.8 / 67.0 dB PASS.
- **Running (not S2g's):** S2d's queue (3539950), the D-runs d6 d5 d1 d2 d3 from 19:03, about 40 min each. When it
  ends, run `sim/em_stubs/section_diag_analyse.py`.
- **S2g's PID files:** build/em_runs/s2g_p30*.pid and s2g_queue_*.pid, all idle. The scripts are s2g_p30.sh (one
  variant) and s2g_queue.sh (AFTER JOBS).
- **Next, when the coordinator sends Pod fix agent 4's frozen board (fin19/fin20):**
  1. Copy it to build/podfix_s2g/FIX.kicad_pcb.
  2. `python3 tools/launch_check.py --gnss-keepout FIX` must give 0 violations.
  3. Run `sim/em_region/region_guard.py FIX`.
  4. Launch four jobs, two at a time:
     - `strip_iso.py gnss --board FIX --tag gnss_fix --excite 5 6`
     - `strip_iso.py gnss1 --board FIX --tag gnss1_fix --excite 5 6`
     - `strip_iso.py gnss --board FIX --tag gnssL1fix --excite 9 --f0 1.6e9 --fc 1.5e9 --end-crit 1e-6`
     - the same for gnss1 with `--tag gnss1L1fix`
  5. Then `strip_analyse.py --suffix _fix` (P29: worse leg + 6 dB, at least 59 dB at L1) and
     `p30_diag.py --report --tags gnssL1fix,gnss1L1fix` (P30: at least 95 dB at L1; bw was 101.5).
- **Then, as inputs arrive:** P28 Y and the legs on real geometry (p28_options --geom, tap_branches --geom); the pod's
  fix-board reruns (s2c_fix_reruns.sh, the loopback eyes, output_match --mc 300, and serdes_eye, whose 00:11 run is
  stale); ECP5 job 3 (11.12.7).

### 11.13.10 The ECP5's P30 EM (strip_iso gnss_e5 / gnss1_e5; build/trials/p30a, frozen at build/e5_s2g/p30a_frozen.kicad_pcb)

- **New models** in strip_iso.py (pushed):
  - The pod's gnss/gnss1 windows, cans and terminations, moved +80 mm in y into the ECP5's extract_rf frame. That
    frame is KiCad minus (25, 25), and the coordinator's board frame plus (0, 80).
  - The cans are checked against all 12 SH?1x clip pads per lane.
  - Ports: 1 the jack pin, 2 the first SAW's input, 3 the sampler's D. Excitation 3 is the pod's 9.
  - The jack port runs in-plane from the pin's edge across its void to the GND fill (1.9 mm on the ECP5, which has
    the voids), on the side away from its track.
  - The TX lanes, flip-flops and clock legs aren't ports (the ECP5's P29 waits for its routed board).
- **The board's chain ends:** each has a 1.6 mm In2 tunnel and the rest on F.Cu.
  - G0_N1: F 9.5 mm, In2 1.6 mm. G0_D: F 15.1 mm, In2 1.6 mm.
  - G1_N1: F 15.5 mm, In2 1.6 mm. G1_D: F 7.6 mm, In2 1.9 mm (diagonal).
- **Runs** from about 19:30, both lanes, with the L1 pulse and -60 dB end (tags gnssE5L1 / gnss1E5L1, excitation 3;
  PIDs build/em_runs/s2g_e5g0.pid and s2g_e5g1.pid).
- Judged with `p30_diag.py --report --tags gnssE5L1:3,gnss1E5L1:3`: FL?01.1 at least 95 dB at L1.
- **The pod's fix board will differ from bw** (coordinator, about 20:00).
  - The input drops to In2 at its old via beside C?01, runs about 4.2 mm on In2 unfenced to the wall crossing at
    x 34.6 (59.6 in extract_rf's frame) with flank vias, and comes up to F.Cu inside the can.
  - The output is as in b.
  - The unfenced legs are about 20 mm apart, beyond X (about 15 mm).
  - The frozen board (fin30-33) is judged at excitation 9 against 95 dB, and flagged at once if it fails.
- **Results** (smooth curves, resolved; -60 dB reached at 8,990 and 19,995 steps):

  | lane | sampler D -> FL?01.1 at L1 | -> jack | isolation | against 95 dB |
  |---|---|---|---|---|
  | 0 | -120.7 dB | -117.7 dB | **117.7 dB** | **PASS**, +22.7 dB |
  | 1 | -98.5 dB | -99.0 dB | **98.5 dB** | **PASS**, +3.5 dB |

  - Lane 1 is the tight one, about 20 dB under lane 0.
  - Its output tunnel is the 1.9 mm diagonal under can 2's SW corner, (70.2, 156.7) -> (69.62, 158.5). Its input
    tunnel crosses the east wall at y 142.95, about 20 mm away.
  - If lane 1's copper changes, rerun gnss1_e5.

### 11.13.11 The D-runs: the ECP5 stub section's floor is a bypass round the inductors (section_diag_analyse; build/section_diag.json)

- S2d's queue ran d6 d5 d1 d2 d3, 19:03-20:37, each to -50 dB or lower. The figures are in DroneChirp-ECP5
  docs/images/ecp5/sim/section_diag_s21.png and section_diag_fields_*.png.
- **The EM's excess over its own circuit counterpart (dB) per band:**

  | case | 6-8 GHz | 8-9.6 | 9.6-10.2 | 10.2-11 | 11-12 |
  |---|---|---|---|---|---|
  | built | 26.1 | 20.6 | 10.5 | 12.0 | 35.9 |
  | D6 built+stitch | 25.6 | 20.2 | 10.7 | 12.2 | 36.0 |
  | D5 nostubs (inductors and pads alone) | -0.9 | 11.9 | 12.0 | 20.5 | 36.4 |
  | D1 ideal L | 16.7 | 11.0 | 10.5 | 0.1 | 2.7 |
  | D2 no pads | 17.7 | 15.6 | 25.7 | 36.3 | 14.3 |
  | D3 stubs on a plain line | -0.3 | 4.2 | 3.1 | 2.1 | 1.3 |

- **Reading:**
  - The pour/In1 cavity and side coupling are ruled out: D6's fence and 2.4 mm via grid change nothing, within
    0.5 dB.
  - The stubs are modelled right: D3, with no inductors, agrees with its circuit within 0-4 dB.
  - With the inductors in, the EM passes 12-36 dB more than the circuit above 8 GHz, even with no stubs (D5). So the
    floor is a bypass round each inductor that the L||C_SRF model lacks: line-to-line coupling across the inductor.
  - It isn't the pads: D2, with no pads, keeps a 16-36 dB excess.
  - With an ideal L (D1), the EM and circuit agree above 10.2 GHz but keep an 11-17 dB excess at 6-9.6 GHz. The
    SRF capacitance accounts for the agreement at the peaks; the floor below 9.6 GHz is the bypass.
- What it means for S2-1 on the ECP5 board is for its bank_path, once the ECP5 board's EM columns exist (job 3).
  The section as built gives -57.5 dB at 6-8 GHz, -47.1 at 8-9.6 and -29.7 at the 9.9 / 10.4 GHz peaks, against
  the circuit's -83.6 / -67.7 / -40.2.
- **State at about 20:45:**
  - Done since 11.13.9: the ECP5's P30 (both lanes pass; lane 1 by 3.5 dB) and the D-runs analysed.
  - Nothing of S2g's is running.
  - Waiting on the coordinator for: the pod's frozen fix board (fin30-33; P30's excitation 9 first, then P29's 5/6,
    as in 11.13.9); P28 Y and the legs on geometry; the fix board's reruns; ECP5 job 3.
- **Coordinator, after the D-runs:** no layout change for now. One low-priority EM variant, **D7**, is approved, to
  run after the pod's P29/P30 fix-board runs.
  - D7 is the built section with a GND via septum between each series inductor's two line ends; or, if that's
    simpler to model, the lines leaving the inductor at 90 deg instead of straight through.
  - It needs a new `section_12g.py --case built+septum` (or `built+90`), queued like S2d's sjob (`--board ecp5
    --board-file <frozen> --tag _s2d`). section_diag_analyse then gives its excess over the circuit per band, against
    built's 26.1 / 20.6 / 10.5 / 12.0 / 35.9 dB.
- **How the ECP5's job-3 bank_path must carry this bypass.** bank_path embeds only the bank's EM (rows and switches);
  the stub section after it is tx_path_12g's circuit (L || C_SRF), which misses the 12-36 dB bypass round the
  inductors.
  - Nominal: replace the section's circuit two-port with its EM two-port as built (sim/em_stubs/out/
    s12_ecp5_built*.npz, de-embedded against the thru run, as section_diag_analyse does).
  - Monte Carlo: keep the circuit section per board and add the nominal bypass B(f) = S21_EM(f) - S21_circuit(f)
    (section_diag's built case) to the section's S21 in phase, |S21_MC| + |B|. That's a bound, like bank_analyse's
    leak term.
  - S2-1 on the ECP5 is then judged on the worst board with both the bank's EM and this section bypass, at least
    40 dB.
  - If D7's septum is adopted, use its run in place of built's.

## 11.14 Simulation agent S2h (2026-11-26, from about 20:40): the pod fix board's P30 and P29, its reruns, the ECP5 lane-1 P30, D7, ECP5 job 3

### 11.14.1 Queue and state

- In order: the pod's frozen fix board (P30 at the L1 pulse first, then P29, then the circuit reruns and P28 Y on
  its geometry); the ECP5's lane-1 P30 rerun after p30b; D7 (built+septum, 11.13.11); ECP5 job 3 (11.12.7).
- S2h's PID files: build/em_runs/s2h_*.pid. Scratch: the session scratchpad's s2h/em.

### 11.14.2 D7: the ECP5 stub section with a GND via septum at each inductor (section_12g --case built+septum)

- **The model** (section_em.layout's new `septum` mod; pushed): built, plus a GND via row across the line at each
  series inductor's centre (the gap between its pads), on both sides. Vias are at y = ±0.80, 1.45, 2.10 and
  2.75 mm off the line's centre. The first sits 0.23 mm from the pads' clearance, the most the 0.2 mm rule allows.
  Positions within 0.35 mm of an existing via (the finger vias at +0.99) are skipped, which adds 30 vias to built's 55.
- **The run:** `section_12g.py --board ecp5 --board-file build/s2d_ecp5_board_0715.kicad_pcb --case built+septum
  --excite 1 --threads 5 --tag _s2d --dump-ghz 1.875 9.0 9.9 10.4`, from 20:44, run to -50 dB
  (build/em_runs/s2h_d7.pid). `section_diag_analyse` has its case ("D7 built+septum").

### 11.14.3 The ECP5's p30b: lane 1's P30 rerun, and G0_MUX_P's new R717 branch (tap_branches; DroneChirp-ECP5 build/tap_branches_s2h_p30b.json)

- **p30b frozen** at build/e5_s2h/p30b_frozen.kicad_pcb (md5 beside it), from DroneChirp-ECP5 build/trials/p30b.
  - Lane 1's G1_D output tunnel is now straight: In2 from (70.4, 156.7) to (70.4, 158.3) in extract_rf's frame,
    1.6 mm, square across can 2's south wall (y 157.4).
  - Flank GND vias are at (69.75, 157.4) and (71.05, 157.4), and a return via at (71.2, 158.35).
- **gnss1_e5 rerun** (tag gnss1E5L1b, excitation 3, the L1 pulse, -60 dB end) from 20:55 beside D7
  (build/em_runs/s2h_e5g1b.pid). It's judged against 95 dB; p30a's diagonal tunnel gave 98.5 dB.
- **G0_MUX_P's 1 k bias branch to R717.1** (new model `mux_bias_branch` in tap_branches.py's ECP5 set; pushed).
  - **Geometry:** from the trunk's T, about 2 mm from U711.4: the router's F.Cu join (taken as 0.5 mm), a via to
    B.Cu, 2.33 mm under G1_D, a via back up, then 0.77 mm of 0.20 mm F.Cu into R717.1. That's 3.6 mm in all.
    R717.2 is on GND.
  - **Vias:** em_lib's f2b compact fit (0.0997 pF shunt, 0.356 nH series). It's for the 0.45 mm via, so a bound for
    the 0.3 mm ones.
  - It's judged against R717.1's pad on the line.

  | branch | worst excess reflection, 0-6 GHz | at 2.5 GHz | at 5 GHz | land spec (-20 dB) |
  |---|---|---|---|---|
  | **p30b's hop (3.6 mm, 2 vias)** | **-1.9 dB** (resonance 6.5 GHz) | -12.9 | -4.0 | **FAIL** by 18 dB |
  | the old 2.4 mm F.Cu branch | -11.4 dB | -21.0 | -13.7 | FAIL |
  | 1.0 mm F.Cu | -20.2 dB | -28.8 | -22.1 | pass |
  | 0.6 mm F.Cu | -24.8 dB | -33.3 | -26.7 | pass |

  - **Sensitivity:** with half the via C it's -2.4 dB; with 1.5 mm of B.Cu, -3.4 dB; 3.6 mm of F.Cu with no vias,
    -6.6 dB. The branch is a stub resonant at 6.5-7.5 GHz, so it fails however the vias are modelled.
  - **The DCU RX eye** (5 Gb/s PRBS7, 300 mV a leg, P with the branch, N with R718 on its line). It's judged against
    serdes_eye's DCU: 150 mV differential open over 0.35 UI = 70 ps.
    - From a sampler's CML output (10 mm before the mux): 175 ps open with the hop, against 175 ps ideal. No
      measurable change.
    - Through channel A's flip-flop loopback (legs with their taps on the line, P27, loopback selected): **75.0 ps**
      (184.7 mV) with the hop, against 137.5 ps (197.3 mV) with R717's pad on the line. That passes by only 5 ps;
      the branch costs 62 ps of width.
  - **Verdict: the branch fails the land spec.** Put R717.1's pad on the line, or keep any F.Cu branch to 1.0 mm or
    less with no vias.

### 11.14.4 D7's result: the septum changes nothing (build/section_diag.json; ECP5 docs/images/ecp5/sim/section_diag_fields_built_septum.png)

- D7 reached -50.15 dB at 386,888 steps (1.21 M cells, 1,791 s). It ran 20:44-21:14.
- **Excess over the circuit (dB) per band:**

  | case | 6-8 GHz | 8-9.6 | 9.6-10.2 | 10.2-11 | 11-12 |
  |---|---|---|---|---|---|
  | built | 26.1 | 20.6 | 10.5 | 12.0 | 35.9 |
  | D6 built+stitch | 25.6 | 20.2 | 10.7 | 12.2 | 36.0 |
  | **D7 built+septum** | **25.7** | **19.9** | **10.5** | **12.1** | **36.2** |

- **The EM's own S21 with the septum** is -57.9 / -47.8 / -29.7 / -29.4 / -42.3 dB, against built's -57.5 / -47.1 /
  -29.7 / -29.5 / -42.6. The return loss to 1.875 GHz is -18.4 dB for both.
- **Reading:** a via wall across the line at each inductor, out to 2.75 mm either side, moves nothing by more than
  0.7 dB, the same as D6's fence and grid.
  - So the bypass doesn't run round the inductor through the pour, the In1 cavity or along the surface.
  - It's local to each gap: line end to line end across the 0.38 mm between the pads, through the mask and the air
    just above. No GND copper can reach that without changing the footprint.
  - 90-degree exits wouldn't help either: the pads would still face each other across the same gap.
- **What would help, untested (not run; it needs an EM job of its own):**
  - a longer gap: a 0603 inductor (pads about 0.8 mm apart) or a part with its terminals at the ends;
  - or two inductors in series per element, which splits the bypass C between two gaps in series.
- **Use for job 3:** the septum isn't a fix, so the ECP5's bank_path carries built's bypass, B(f) from section_diag's
  built case, as 11.13.11 describes.

### 11.14.5 The ECP5's lane-1 P30 on p30b: 96.3 dB, PASS by 1.3 dB (p30_diag --report --tags gnss1E5L1b:3)

- gnss1E5L1b reached -60.18 dB at 22,165 steps (20:55-21:35). The curve is smooth.

  | lane-1 copper | sampler D -> FL801.1 at L1 | -> jack | FL801.1, 1.2-2 GHz | isolation | against 95 dB |
  |---|---|---|---|---|---|
  | p30a: 1.9 mm diagonal tunnel | -98.5 dB | -99.0 dB | -101.3 to -96.4 | 98.5 dB | +3.5 dB |
  | **p30b: 1.6 mm straight tunnel** | **-96.3 dB** | **-96.9 dB** | -99.3 to -93.9 | **96.3 dB** | **+1.3 dB, PASS** |

- **Straightening the tunnel didn't gain anything:** lane 1 is 2.2 dB worse. That's about twice the run-to-run spread
  seen so far (ab against b, 0.8 dB). Lane 0 stays at 117.7 dB.
- **What else changed in lane 1's window** (p30a against p30b, an inline window_diff):
  - The tunnel and its GND vias moved. p30a's west-side GND vias at (68.8, 158.75), (68.85, 159.65) and
    (69.4, 157.25) are gone. p30b's flanks are (69.75, 157.4) and (71.05, 157.4), with a return via at
    (71.2, 158.35).
  - **New foreign copper under G1_D's F.Cu run beyond the can:**
    - G0_MUX_P's R717 hop: a 0.3 mm via at (70.22, 159.97) and B.Cu under G1_D;
    - G1_VT's two 0.3 mm escape vias, at (68.38, 159.72) and (70.3, 162.2).
  - Either could account for the 2.2 dB. R717's branch has to change anyway (11.14.3: the pad goes on the line), which
    takes the G0_MUX_P hop away.
- **Lane 1 is the ECP5's tightest P30 margin.** It needs gnss1_e5 rerun on the final copper, as P30's rule asks, and
  any further change near G1_D's exit should be checked against this 1.3 dB.

### 11.14.6 The ECP5's p30c (pl_tap6b + rp8): R717 on the line; both lanes' P30 rerun

- **Frozen** at build/e5_s2h/p30c_frozen.kicad_pcb (md5 beside it).
- **Lane 1's exit, as built (extract_rf's frame):**
  - G1_D's tunnel is unchanged: (70.4, 156.7) to (70.4, 158.3). The flanks are at (69.75, 157.4) and (71.05, 157.4).
  - Returns are at (71.2, 158.35), (68.95, 158.0) and (68.85, 158.75).
  - G1_VT's vias are at (68.1, 158.85), (70.7, 159.6), (71.95, 159.35) and (70.5, 162.3).
  - The G0_MUX_P hop is gone.
- **R717 on p30c:**
  - R717.1 is at (66.08, 155.4), and G0_MUX_P's trunk from U711.4 ends on its pad (66.35, 155.23).
  - The worst case is 0.32 mm of F.Cu from the line to the pad's centre: excess reflection -30.5 dB worst to 6 GHz
    (-38.7 at 2.5 GHz, -32.3 at 5 GHz). **PASS** against -20 dB.
  - The DCU RX eyes are unchanged from R717's pad on the line: 500 mV / 175 ps from the sampler, and 197.5 mV /
    137.5 ps through channel A's loopback (70 ps asked).
- **P30 reruns** from 22:07, both at once (load 14.5): gnss_e5 (tag gnssE5L1c) and gnss1_e5 (tag gnss1E5L1c), both
  with excitation 3, the L1 pulse and the -60 dB end. PIDs: build/em_runs/s2h_e5g0c.pid and s2h_e5g1c.pid. Lane 1 is
  judged against 95 dB (the coordinator aims for at least 98), and lane 0 against 95 (117.7 on p30a; its escape vias
  are 0.55 mm from G0_D's F.Cu).

### 11.14.7 The pod's frozen fix board (frz35): checks, the queue, the bank B question, P28 Y's geometry

- **Frozen** at build/podfix_s2h/FIX.kicad_pcb (with .kicad_pro/.kicad_dru; md5 in FIX.md5), from
  build/podfix/freeze/ (Pod fix agent 4's frz35; gates/gate_frz35.txt).
- **`launch_check --gnss-keepout`: 0 violations** (80 fast nets).
- **`region_guard`:** 4 pads moved, all of them strip_iso terminations, not ports: the legs' blocks C209.1, C211.1,
  C309.1 and C311.1, 4.36 mm (P27's re-plan).
  - They're found by name and stay inside the gnss/gnss1 windows.
  - All 24 clip pads sit on the hard-coded cans' walls.
  - The moved chain parts (C720/C721/C728, C820/C821/C825) are outside the cans, as before.
  - So the regions fit.
- **The chain's ends on FIX** (extract_rf's frame):
  - Lane 0's input G0_N1: In2 4.95 mm from (56.75, 53.8) to (59.6, 56.6), then F.Cu.
  - Lane 0's output G0_D: F.Cu from the can, In2 6.54 mm from (59.6, 76.6) to U710's D via (57.09, 81.75).
  - Lane 1 mirrors this: G1_N1 In2 4.95 mm; G1_D In2 7.13 mm to (69.49, 83.35).
  - The input and output In2 legs are about 20 mm apart (P30: 15 mm or more).
- **EM queue** (build/em_runs/s2h_podq.sh, then s2h_podq2.sh): at most two S2h EM jobs at once, the second only under
  load 30, in this order:
  1. gnssL1fix and gnss1L1fix (excitation 9, the L1 pulse, -60 dB end; P30);
  2. gnss_fix and gnss1_fix (excitations 5 and 6, the default pulse; P29);
  3. bank B, excitation 2 only (`bank_leak --ch B --excite 2 --board FIX --tag bankBfix`).
  It waits for the ECP5's p30c lane runs to free a slot.
- **Bank B, is the rerun needed?** Row B's S2-3 result (2.6 dB at 11.88 GHz) is S(SW2 throw B, SW1 throw B):
  excitation 2, U306.2.
  - Row B's own copper (34 pads, 25 F.Cu segments, x 90.5-94.5, y 97.6-132.4) is unchanged.
  - Changed router copper lies directly under it on B.Cu/In3/In2: BAND_B_V1, BAND_B_V2, +3V3, SNS_SCL, TX_EN_3V3
    and +3V3_PLL. A changed F.Cu +3V3 run is 0.5 mm from it, as close as before.
  - That's near the path, so the rerun is queued.
  - **New:** bank_leak.py takes `--board`/`--tag`, and bank_analyse.py takes `--overlay TAG` (the tagged columns
    replace the channel's; it writes bank_leak_<ch>_<tag>.json). Both are pushed.
- **P28 Y as built** (build/fix_s2h_frz35/p28_geom_fix.json):
  - a_mm 1.21 (C?08.1 to U?12.4, B.Cu) and dummy_mm 1.08 (U?12.14 to R?20.1, 49.9 ohm).
  - The loop lines (U?12.18 to U?11.19): lane 0 57.1 mm (3 vias), lane 1 20.6 mm (1 via), against the 37.0 / 12.9
    assumed so far.
- **Circuit reruns** (build/em_runs/s2h_fix_reruns.sh through s2h_circuit.sh, 1 thread; results in
  build/fix_s2h_frz35/) from 22:27, in this order: window_diff, pair_skew, clock_paths, serdes_eye (TX lanes and the
  RX/loopback eyes), gnss_chain, p28_options --geom, output_match --mc 300, as_laid_rows --mc 300 and
  tx_path_12g --mc 300.

### 11.14.8 The ECP5's p30c: lane 0 117.5 dB, lane 1 96.7 dB (both PASS 95; lane 1 short of the 98 aimed for)

| lane | copper | sampler D -> FL?01.1 at L1 | -> jack | FL?01.1, 1.2-2 GHz | isolation | against 95 dB |
|---|---|---|---|---|---|---|
| 0 | p30a | -120.7 dB | -117.7 dB | -124.8 to -116.9 | 117.7 dB | +22.7 |
| **0** | **p30c** | **-120.6 dB** | **-117.5 dB** | -124.8 to -116.9 | **117.5 dB** | **+22.5, PASS** |
| 1 | p30a (diagonal tunnel) | -98.5 dB | -99.0 dB | -101.3 to -96.4 | 98.5 dB | +3.5 |
| 1 | p30b (straight; R717 hop, G1_VT vias) | -96.3 dB | -96.9 dB | -99.3 to -93.9 | 96.3 dB | +1.3 |
| **1** | **p30c (hop gone, G1_VT 1.5-1.9 mm off, west returns)** | **-96.7 dB** | **-97.2 dB** | -99.7 to -94.3 | **96.7 dB** | **+1.7, PASS** |

- Both runs reached -60 dB: lane 0 at 9,300 steps, lane 1 at 17,205.
- **Lane 0:** its escape vias 0.55 mm from G0_D's F.Cu cost nothing (0.2 dB).
- **Lane 1:** the foreign copper's removal bought 0.4 dB, within the run-to-run spread. So p30b's 2.2 dB loss wasn't
  the R717 hop or G1_VT's vias.
  - What's left: the straight tunnel's own position, or the west-side return-via pattern (p30a's (69.4, 157.25) GND
    via, beside the old diagonal, is gone).
  - Lane 1 sits about 20 dB under lane 0 with either tunnel, so its main path is elsewhere: the input tunnel at the
    east wall (y 142.95) is about 20 mm from the output, and the field maps would show the rest.
- **To find lane 1's path** (not run; it needs an EM job): gnss1_e5 on p30c with p30_diag's field dumps, as S2g's
  p30c field map did for the pod.

### 11.14.9 A mistake of S2h's, 22:23-23:03: the release candidate's copy was overwritten (fixed), and three cache traps fixed

- **What happened:** at 22:23, S2h's bank_leak --board FIX --setup-only went through tx_path_12g.setup, which
  `shutil.copy2`s its board over TP.COPY = build/tx_path_12g_board.kicad_pcb. That's RC1's copy, the default board
  of every EM region model.
  - So from 22:23 to 23:03 that file held the frozen fix board (read-only, with FIX's 22:17 mtime).
  - From 23:02 to about 23:06, em_region's dropped-pads cache for that path held FIX's pads.
- **Restored at 23:03:** the file is RC1 again (md5 ff62e5d134ef = build/rc_board_1125_2312.kicad_pcb, mode rw), and
  both caches were removed and rebuilt (2,428 pads, 590 dropped, as before).
  - Anything that read build/tx_path_12g_board.kicad_pcb in that window saw the fix board instead of RC1. None of
    S2h's runs did: the pod's strip runs failed at setup, and the circuit reruns name their boards.
- **Fixes (all pushed):**
  - **bank_leak --board** gives tx_path_12g its own working copy beside the frozen board
    (bank_leak_copy_<tag>.kicad_pcb, removed before each run).
  - **extract_rf.load's cache** (<board>.pkl) and **em_region.dropped_pads' cache** (build/em_cache/) are now keyed
    on the board's size and mtime. Before, they were taken whenever the cache was newer than the board, and copy2
    keeps the source's older mtime. So a copy of another board onto a path with a newer cache read that cache:
    as_laid_rows' build/as_laid_board.kicad_pcb and tx_path_12g's copies were exposed. Old caches rebuild once.
  - **A frozen board made read-only** (chmod a-w) passes that mode on through copy2: as_laid_rows'
    build/as_laid_board.kicad_pcb came back read-only and is writable again.
- **strip_iso's pod jack ports** were hard-coded for RC1's 0.25 mm ring round J701/J801 (ground at 1.25 mm). The fix
  board has a 1.9-1.95 mm void there, so gnss/gnss1 failed at setup ("no copper at its ends").
  - New `jack_port()` finds the void on the board, as gnss_e5 did; gnss_e5 now uses it too.
  - On RC1 it gives the same port as before (ends [2, 3]). On FIX the void is 1.9 mm (J701) and 1.95 mm (J801).
  - The pod's EM queue was restarted at 23:07.

### 11.14.10 The ECP5 lane-1 field-map run; the GNSS jacks' launch

- **The ECP5 lane-1 diagnostic** (approved at lower priority):
  - **The run:** gnss1_e5 on p30c with the new `strip_iso --dump`, which adds E-field maps at L1 on p30_diag's four
    planes (mid In1-In2, In2-In3, In3-In4, F.Cu + 1 mm) and keeps them in build/em_runs/p30_dumps/
    gnss1E5L1cd_p30_E_*.h5. strip_iso.py is pushed.
  - **The order:** build/em_runs/s2h_podq3.sh runs it first after the pod's P30 pair, then the pod's P29 pair.
    s2h_podq2.sh's bank B run follows, with the same slot rule. The first queue (s2h_podq.sh) was stopped once it
    had launched the P30 pair.
- **The GNSS jacks' launch on the fix board** (confirmation only; nothing run for it):
  - The 1.9 mm F.Cu / 2.2 mm inner and B.Cu void round J701/J801 is S1's launch fix (rf_launch.LAUNCH_SMAS).
  - gnssL1fix doesn't give the jack's S11 for free: it excites the sampler's D only. Its jack port is in-plane
    across the void, not the coax launch.
  - **From em_lib's launch runs** (sim/em_lib/data/launch_sma), S11 over 1.15-1.61 GHz:
    - **the fix board's void (gnss_pod_void_f): -23.8 dB worst** (-26.6 at 1.176 GHz, -24.0 at 1.575 GHz), against
      the -20 dB spec. S1b quoted -24.7.
    - RC1's 0.25 mm ring (pod_gnss_c): -8.7 dB worst (-11.3 / -8.9).
  - So the void takes the GNSS input's mismatch loss at L1 from about 0.6 dB to about 0.02 dB.
- **Flag on frz35:** the freeze's own DRC (build/podfix/freeze/drc.json) has 9 unconnected items and 3 clearance
  violations.
  - **Lane 1's TX clock N leg is open:** Net-(U103-Q2_N) has 2.1 mm, U103.9 to R113.2, and C304.1 isn't joined
    (RC1: 32.1 mm, 2 vias).
  - The other opens: U712's and U812's EP GND ties; S_RX_SEL's In3 stub to J1.17; F9PB_SCL_C; S_FC_CTS to J1.27.
  - So pair_skew and clock_paths can't follow lane 1's TX clock. P30 isn't affected. P29 lane 1 may need a rerun
    once Q2_N is routed near it. Told the coordinator.
- **Coordinator, on frz35's opens:** they're known; pol35b fixes them. P30, the ECP5 diagnostic, P29 and bank B
  carry on on frz35.
  - **On the board that replaces it:** redo pair_skew and clock_paths; redo P29 lane 1 only if Q2_N's new route
    passes within about 5 mm of GNSS lane 1's box; and redo one P30 pass anyway, since the power helper adds
    decoupling inside the GNSS boxes.

### 11.14.11 The pod fix board's P30 (frz35): lane 0 105.1 dB, lane 1 114.1 dB, both PASS 95

- gnssL1fix and gnss1L1fix: excitation 9 (U?10 D), the L1 pulse, walled PEC cans. They reached -60.25 dB at
  15,345 steps and -60.14 dB at 9,765, and the curves are smooth.

  | run | sampler D -> FL?01.1 at L1 | -> jack at L1 | FL?01.1, 1.2-2 GHz | isolation | against 95 dB |
  |---|---|---|---|---|---|
  | bw (lane 0, S2g's variant b) | -101.5 dB | -103.0 dB | -108.4 to -94.3 | 101.5 dB | +6.5 |
  | **lane 0, frz35** | **-105.1 dB** | **-109.6 dB** | -114.7 to -100.3 | **105.1 dB** | **+10.1, PASS** |
  | **lane 1, frz35** | **-118.1 dB** | **-114.1 dB** | -118.4 to -117.2 | **114.1 dB** (the jack is the lower) | **+19.1, PASS** |

- **Lane 0 is 3.6 dB better than bw.** The In2 input leg (4.95 mm) and the 6.5 mm In2 output leg, about 20 mm apart,
  beat b's F.Cu input. That's about 5 dB short of the 110 dB the coordinator expected, but 10 dB inside the spec.
- **Lane 1 is 9 dB better than lane 0.** Its tightest path is now to the jack (-114.1 dB), not the SAW.
- To be redone once on the board that replaces frz35 (pol35b), since the power helper adds decoupling inside the
  GNSS boxes.

### 11.14.12 The pod fix board's circuit reruns (frz35; build/fix_s2h_frz35/, against RC1's build/s2c_rc_1125_2312/)

| check | frz35 | RC1 | spec / note |
|---|---|---|---|
| pair_skew | 26 of 27 pass (TX0 +0.3 ps, TX1 -0.0, RX0/RX1 -0.1/-0.4, loops +1.1/+0.5, through-mux sums at most 3.2 ps) | | 5.3 ps; lane 1's TX clock not followed (Q2_N open) |
| clock_paths, worst-case margin | TX clock lane 0 9.8 dB; sampler clocks 9.1 / 9.1 dB | 8.6; 9.0 / 9.2 | TX clock lane 1 and the crosstalk case skipped (Q2_N open) |
| serdes_eye, TX0 / TX1 at U?01 D | 63.3 ps width margin (against the maxima), 11.0 dB height margin (worst case RT 45) | | PASS |
| serdes_eye, RX from the samplers | 303 / 288 mV over 200 ps | | 150 mV over 80 ps (0.30 UI): PASS |
| serdes_eye, RX from the loopbacks | RX0 **180.5 mV over 125 ps** (1.6 dB, 45 ps in hand); RX1 209.7 mV over 158 ps | | PASS; lane 0's 57 mm loop line is the tighter |
| gnss_chain at L1 | S21 -0.30 dB, S11 -28.2 dB, pod NF 2.28 dB (system 2.52) | -0.38, -27.2, 2.35 | better |
| P28 Y on frz35's geometry (p28_options --geom) | state shape difference at most 0.36 / 0.43 dB (lanes 0/1); mean shift at most 0.05 / 0.14 dB; loopback eye 175 / 178 mV over 167 / 175 ps; balun eye 310 mV | planned: 0.39 / 0.35 dB | 150 mV over 80 ps: PASS. The loop lines are 57.1 / 20.6 mm |
| output_match --mc 300, S22 in band | nominal worst -25.3 dB (B, row C); worst board -18.6 dB (B, C) | | -20 / -17 dB: PASS (1.6 dB on the worst board) |
| as_laid_rows --mc 300 | row losses 2.15 / 2.55 / 4.71 / 3.64 dB (+0.05 to +0.19 against RC1) | 2.10 / 2.46 / 4.53 / 3.45 | C's and D's own GNSS stop is 23.7 dB nominal against the row's 25, as on RC1 (23.3 / 23.0). The path's GNSS stop (bank EM) is -104.5 / -108.7 dB against -40 |
| tx_path_12g --mc 300, S2-1 (circuit, worst board) | 65.8 dB (A, row C) / 67.9 dB (B, C) | 67.0 / 67.1 | 40: PASS. The bank EM's bank_path stays the final word |
| tx_path_12g, S2-2 (row rejection, worst board) | row B at 10-12 GHz 40.8 / 37.5 dB; D at 6-8 GHz 28.4 / 27.8 dB | 48.9 / 48.7; 27.8 / 28.7 | goal 30: PASS. D is the known D-7 exception |
| tx_path_12g, output RL in band | 25.6-34.3 dB | 13.9-25.3 dB | the re-planned output pads |

- **Row B's 10-12 GHz rejection on the worst board** fell from 48.7 to 37.5 dB. Its nominal value rose from 59.8 to
  68.3 dB. frz35's run reads the rev B rows (build/filter_rows_revb.json); RC1's json predates the rows-file field.
  So the wider spread is the rows' tolerances, not the layout.
- **To redo on the board that replaces frz35:** pair_skew and clock_paths (lane 1's TX clock), plus one P30 pass.

### 11.14.13 The ECP5's lane 1: its leakage path from the field maps (gnss1E5L1cd; DroneChirp-ECP5 docs/images/ecp5/sim/p30_lane1_fieldmap.png, build/p30_lane1_fieldmap.json)

- **The run:** gnss1_e5 on p30c, excitation 3, the L1 pulse, with --dump. It reached -61.87 dB at 17,205 steps, and
  its result equals gnss1E5L1c's (96.7 dB): the dumps change nothing.
- **|E| at 1.575 GHz, dB re the plane set's peak** (p30_diag --fieldmap-e5l1, new, pushed):

  | where | mid In1-In2 | mid In2-In3 | mid In3-In4 | F.Cu + 1 mm |
  |---|---|---|---|---|
  | G1_VT's vias (5; In2 and In3 legs, 9.6 mm in all) | **0.0 to -11** | -3 to -14 | +1 to -17 | -4 to -25 |
  | G1_D's tunnel vias (70.4, 156.7 / 158.3) | -24 / -5 | -30 / -15 | -25 / -16 | -67 / -24 |
  | straight line, output to input, mid-way (under can 2) | -82 to -91 | -92 | -96 to -100 | -81 |
  | **G1_N1's In2 tunnel at can 1's east wall** (83.7 / 85.3, 142.95) | **-63 / -63** | **-65 / -65** | -60 / -60 | -95 / -62 |

  - G1_VT stands 23-26 dB (median) above its neighbours on the In2 planes, up to 49 dB on In3-In4.
  - Inside can 1, 1 mm above F.Cu, the field is about -100 dB.
- **Lane 1's dominant path:** the In1-In4 stripline cavity.
  - It's driven at the output end by **G1_VT's In2/In3 escapes**, the strongest inner-layer source in the window,
    stronger than G1_D's own tunnel.
  - The NB7V52M terminates D (and D-bar and CLK) in 50 ohm to VT, so VT carries D's signal. G1_VT is AC-grounded only
    at C822 (72.42, 160.75), and its In2 hop starts at U810's pin-1 side.
  - The cavity field spreads round the cans (the interior under can 2 is 20-30 dB darker) to the input's In2 tunnel at
    can 1's east wall, where it's -60 to -65 dB.
- **Why lane 0 is 20 dB better:** G0_VT is 4.1 mm of F.Cu with no vias. Every lane-1 trial (p30a/b/c) had G1_VT hops
  (p30_escapes), and the 2 dB swings between trials follow their changes.
- **A secondary candidate:** the open-air field outside the cans is -55 to -65 dB at 1 mm above F.Cu, and G1_N1 has
  about 13 mm of F.Cu outside can 1 (lane 0 about 7 mm).
- **The copper that should fix it:**
  1. **G1_VT on F.Cu only, as G0_VT,** with C822 (or a 100 pF 0201) at the VT pins on F.Cu before anything leaves
     them. That means freeing R810.2 from G1_D's F.Cu run: run G1_D's F.Cu on the other side of R810/R812, or turn
     R810.
  2. If a VT hop can't be avoided: a 100 pF to GND at the hop's U810-side via, and the inner leg fenced In1-In3 at
     1 mm or less on both sides. That's the P30 rule for chain legs, applied to VT (and to G?_DB, D-bar, likewise).
  3. Secondary: shorten G1_N1's F.Cu outside can 1, moving C801 towards the wall crossing.
- **Expected:** toward lane 0's 117 dB. That's not proven: it needs a what-if EM (gnss1_e5 on p30c with G1_VT's
  inner copper removed and VT decoupled at the pins), which hasn't been run or approved.
- **Suggested P30 rule addition:** the sampler's VT (and its D-bar/CLK terminations' common node) counts as part of
  the chain's output: on F.Cu, decoupled at the pins, no unfenced inner leg.
- **The pod's frz35, for comparison (no EM):**
  - G0_VT has 21.3 mm F.Cu, 3.2 mm In3, 1.7 mm B.Cu and 4 vias. G1_VT has 17.1 mm F.Cu, 8.3 mm In3, 4.0 mm B.Cu and 4
    vias. G?_DB is F.Cu only on both boards.
  - So the pod's VTs also hop, yet the pod passes by 10.1 / 19.1 dB, and its lane 1 (more In3 VT) is the better lane.
  - On the pod, the VT legs aren't the limit at its geometry, and the rule addition would only add margin there.
- **Coordinator:** the VT rule is adopted as a P30 addition (SIMULATION_PLAN §5). The what-if is approved at lower
  priority, after the pod's P29 pair and bank B.
- **The what-if, queued** (build/em_runs/s2h_podq4.sh, after bank B starts):
  - **Board:** build/e5_s2h/p30c_vtF.kicad_pcb, which is p30c with G1_VT's 9 In2/In3 segments and 5 vias removed (its
    15.8 mm of F.Cu kept).
  - **Run:** gnss1_e5 with C822 shorted pad to pad (`strip_iso --short C822.1:C822.2`, new, pushed), as VT's
    decoupling at RF, and --dump. Tag gnss1E5L1vt.
  - **A note on the model:** em_region terminates every chain part's non-GND pad in 50 ohm, so C822.1 was a 50 ohm
    term, not a short, in p30a/b/c. U810's internal D-to-VT 50 ohm isn't modelled either. So in the model, G1_VT is
    driven only by its coupling to D's copper. The what-if tests the copper inside those same assumptions.
- **Replaced, about 02:45, at ECP5 Layout agent 8's request** (the coordinator: ECP5 work for it is fine; the pod's
  RC2 jobs keep priority). build/em_runs/s2h_podq5.sh runs after bank B starts:
  1. gnss1_e5 on **p30e** (build/e5_s2h/p30e_frozen.kicad_pcb, md5 0390ae8e00b2).
     - G1_VT there is 9.6 mm F.Cu plus 9.1 mm B.Cu with 3 vias, and no In2/In3.
     - Its 100 pF C829 (0.97 mm from pin 1) and C839 (0.47 mm from pin 8), and C822 (100 nF), are shorted pad to pad.
     - --dump; tag gnss1E5L1e.
  2. gnss_e5 (lane 0) on **la7_c2 s2's routed copper** (build/e5_s2h/la7c2s2_frozen.kicad_pcb).
     - G0_VT there is 6.5 mm F.Cu, 4.9 mm In2 and 18.9 mm B.Cu, with 4 vias. On the planned boards (p30a/c/e) it's
       unrouted, so lane 0's 117.5 dB may not hold.
     - C722 is shorted; --dump; tag gnssE5L1la7.
  - The synthetic what-if (p30c_vtF, s2h_podq4.sh, stopped before it ran) is kept in case p30e falls short.

### 11.14.14 The corrected P30 model: the NB7V52M's input terminations and the VT decouplers (strip_iso --nb7 / --rl; em_region elements)

- **What the model lacked** (found by S2h, fixed at the coordinator's request):
  - em_region ends every chain part's non-GND pad in 50 ohm to the plane under it, so each VT decoupler (C?22
    100 nF; the ECP5's new 100 pF C?29/C839) was a 50 ohm termination, not an AC ground.
  - The NB7V52M's internal 50 ohm input terminations (D to VTD, D-bar to VTD-bar, CLK and R likewise; data sheet pin
    table 1/2, 3/4, 5/6, 7/8, 13/14, 15/16) weren't modelled. So the model's VT was driven only by coupling from D's
    copper, not through the part as the real one drives it.
- **The correction** (pushed):
  - em_region.Region takes `elements`: a lumped series R (+ L) across the gap between two facing pads, snapped to
    the mesh.
  - strip_iso adds `--nb7 REF...`: each NB7V52M's input-to-VT pairs on different nets, 50 ohm each.
  - strip_iso adds `--rl REF.PAD:REF.PAD=R,L_nH`: a decoupler at its RF impedance, with its pads taken out of the
    terms. 100 pF is 1 ohm + 0.5 nH; 100 nF is 0.02 ohm + 0.4 nH.
  - The old behaviour is unchanged without the flags.
- **Every P30 number before this is from the old model:** the pod's w/c/d/aw/bw/abw, frz35's 105.1 / 114.1 dB, and the
  ECP5's p30a/b/c 117.7 / 98.5 / 96.3 / 96.7 / 117.5 dB.
- **The corrected model is used for:** the ECP5's p30e (`--nb7 U810 --rl C829 C839 at 1,0.5; C822 at 0.02,0.4`,
  tag gnss1E5L1eN), lane 0 on la7_c2 s2 (`--nb7 U710 --rl C722`, tag gnssE5L1la7N), and the pod's RC2 final P30
  run (`--nb7 U?10 --rl C?22`, the pod's VT parts being C?22 100 nF, R?10 49.9 ohm, R?11 150 ohm).
- **Approved: frz35's lane 0 on the corrected model**, ahead of bank B, as an early warning for the pod's VT copper.
  It's `gnss --board FIX --excite 9 --nb7 U710 --rl C722.1:C722.2=0.02,0.4 --dump`, tag gnssL1fixN.
- **The queue is now build/em_runs/s2h_podq6.sh** (s2h_podq2/podq5 stopped). After the P29 pair: gnssL1fixN, then
  bank B exc. 2, then the ECP5's p30e (gnss1E5L1eN), then lane 0 on la7_c2 s2 (gnssE5L1la7N).

### 11.14.15 The pod fix board's P29 (frz35): PASS on both lanes (strip_analyse --suffix _fix; build/strip_iso_fix.json; docs/images/sim/gnss_lanes_fix.png)

- gnss_fix and gnss1_fix: excitations 5 and 6 (the GTP TX lane's P and N legs at C?01/C?02), the default pulse, the
  old model. Each excitation reached -50 dB (29,600-36,960 steps). The runs went from 00:14 to 03:33, slow under a
  load of 30-40.

  | lane | worst leg at L1 (into) | bound (worse leg + 6 dB) at L1 | against 59 dB | at L5 | against 67 dB |
  |---|---|---|---|---|---|
  | 0 (TX0) | -77.4 dB, P into J701 | **71.4 dB** | **+12.4, PASS** | 72.8 dB | **+5.8, PASS** |
  | 1 (TX1) | -80.5 dB, P into FL801.1 | **74.5 dB** | **+15.5, PASS** | 79.0 dB | **+12.0, PASS** |

  - Lane 0's sum bound is 73.5 dB and its balanced difference 83.6 dB; lane 1's are 76.7 and 84.7 dB.
  - RC1's TX0 lane gave 48 dB (one leg) and 42 dB (two-leg bound) here (S2e's p5). The coupled re-route took it
    about 30 dB clear.
- **A caveat:** in this model the TX lanes end open at U?01's D pins (U?01's internal 50 ohm terminations aren't in;
  strip_iso --nb7 U201/U301 would add them). An open end doubles the line voltage near the D pins.
- **The tightest margin is lane 0 at L5, 5.8 dB.**
- **Correction to the caveat above** (after checking the model; the coordinator asked for --nb7 U201/U301 on RC2's
  P29). frz35's P29 lanes are terminated, not open, except for one short stub:
  - Ports 5/6 drive the lane at C?01.1/C?02.1 (the DC blocks' lane-side pads) through 50 ohm.
  - The lane runs from there to J1 and leaves the window through em_region's PML, which absorbs it (tracks crossing
    the buffer's edge are extruded through the PML).
  - What ends open is the 2.49 mm stub from C?01.2/C?02.2 to U?01's D/D-bar pins. It sits behind the blocks, which the
    model leaves as open 0402 gaps, so it barely loads the lane. The numbers are open-ended only in that stub.
- **For RC2's P29:** --nb7 U201/U301 only reaches those pins if the blocks are at their RF impedance too. So use
  `--nb7 U201 --rl C201.1:C201.2=0.02,0.4 C202.1:C202.2=0.02,0.4 C207.1:C207.2=0.02,0.4` (C207 is U201's VT
  decoupler, 100 nF, on Net-(U201-R)), and the same with U301/C30x for lane 1. The stub is short, so the effect should
  be small.
- **Coordinator, about 04:10:** p30g (ECP5 lane 0's VT plan; build/e5_s2h/p30g_frozen.kicad_pcb, md5 5bc9a5a546dc)
  replaces the la7_c2 s2 sizing run.
  - p30g: G0_VT is 12.2 mm F.Cu + 9.1 mm B.Cu, no inner layers, 3 vias. C729 (100 pF) is 0.42 mm from pin 1, C722
    0.53 mm from pin 13. It runs with --nb7 U710 --rl C729 1,0.5 C722 0.02,0.4, tag gnssE5L1gN.
  - The sizing runs only if p30g comes in under about 110 dB.
  - The queue is build/em_runs/s2h_podq7.sh (podq6 stopped once it had launched gnssL1fixN and bank B): p30e, then
    p30g. If LA8's p30h is frozen with lane 0 unchanged when the slot opens, it's used instead.

### 11.14.16 The ECP5's P30 on the VT fixes, corrected model: lane 1 (p30e) 107.7 dB, lane 0 (p30g) 111.0 dB, both PASS

| run | copper | model | sampler D -> FL?01.1 at L1 | -> jack | isolation | against 95 dB |
|---|---|---|---|---|---|---|
| gnss1E5L1c | p30c (G1_VT 9.6 mm In2/In3, 5 vias) | old | -96.7 dB | -97.2 dB | 96.7 dB | +1.7 |
| **gnss1E5L1eN** | **p30e** (G1_VT F.Cu + B.Cu, 3 vias; C829/C839 100 pF) | corrected | **-107.7 dB** | **-110.0 dB** | **107.7 dB** | **+12.7, PASS** |
| gnssE5L1c | p30c (G0_VT unrouted) | old | -120.6 dB | -117.5 dB | 117.5 dB | +22.5 |
| **gnssE5L1gN** | **p30g** (G0_VT 12.2 F + 9.1 B, 3 vias; C729 100 pF) | corrected | **-114.5 dB** | **-111.0 dB** | **111.0 dB** | **+16.0, PASS** |

- p30e reached -64.5 dB at 22,010 steps (04:22-05:05) and p30g -60.5 dB at 9,300 steps (05:05-05:21). The energy
  beats by up to about 13 dB on the way down, as the old-model runs did (15-20 dB). There's no instability.
- **Lane 1** is up 11.0 dB on p30c, past the coordinator's 98 dB aim.
  - The field at G1_N1's In2 tunnel is 11 dB lower too (absolute |E| for the same drive, In1-In2 and In2-In3).
  - The p30e maps (DroneChirp-ECP5 docs/images/ecp5/sim/p30_lane1_fieldmap_p30e.png) show no inner-layer VT source.
  - The copper fix and the model change land together. The model now drives VT through U810's 50 ohm, which on its
    own would raise VT's level, so the copper accounts for at least the 11 dB.
- **Lane 0** on the routed-style VT plan is 111.0 dB. That's at the coordinator's "about 110 dB", so the la7_c2 s2
  sizing run is moot.
- ECP5 Layout agent 8's p30h (lane 0's R712 1.7 mm west, R712's +2V5_SMP via 1.7 mm from G0_D, C722's ground on the
  tunnel's return via) arrived after p30g had started. It's frozen at build/e5_s2h/p30h_frozen.kicad_pcb (md5
  f613bc3026e7) and sets up cleanly. LA8 said to finish p30g; the difference is small.
- **The pod's frz35 lane 0 on the corrected model went unstable.** The energy fell to -55 dB at 16k steps, then grew 10x
  every 5k steps up to step 85k, because C722's 0.02 ohm + 0.4 nH lumped series L is nearly lossless.
  - It was stopped at 05:26 and rerun at 05:27, with C722 as a PEC short. `strip_iso --rl` now does that for R under
    0.5 ohm (pushed).
  - It runs under a stability watchdog (build/em_runs/s2h_watch.py: stops a run whose energy rises 25 dB above its
    minimum after step 6000).
  - The ECP5 runs' 0.02 ohm + 0.4 nH C822/C722 stayed stable.

### 11.14.17 Bank B on frz35, excitation 2 (row B's S2-3): -62.5 dB, margin 7.5 dB, PASS (bank_analyse --ch B --overlay bankBfix)

- `bank_leak --ch B --excite 2 --board FIX --tag bankBfix` reached -50.34 dB at 23,736 steps (03:34-04:21). Its
  column replaces RC1's column 2 in bank_analyse (`--overlay`, which writes build/bank_leak_B_bankBfix.json and
  docs/images/sim/bank_leak_B_bankBfix.png).
- **Row B, 3.7-12 GHz:** worst leak **-62.5 dB at 10.12 GHz, against -55: margin 7.5 dB.** On RC1 it was -57.6 dB at
  11.88 GHz, a 2.6 dB margin. So the router lines that changed under row B (BAND_B_V1/V2, +3V3, SNS_SCL, TX_EN_3V3,
  +3V3_PLL) cost nothing; the row is 4.9 dB better.
- Row B's other bands: 0.05-0.15 GHz -87.5 dB (+32.5), 1.3-2.5 GHz -106.9 dB (+51.9).
- Rows A, C and D keep RC1's columns: 9.8, 14.4 and 22.1 dB margins.

### 11.14.18 The pod's frz35 lane 0 on the corrected model: 104.8 dB, the same as the old model's 105.1 (tag gnssL1fixN)

- The run used `gnss --board FIX --excite 9 --nb7 U710 --rl C722.1:C722.2=0.02,0.4` (C722 a PEC short; U710's five
  internal 50 ohm elements), the L1 pulse and --dump. It reached -60.53 dB at 15,345 steps, the same count as the
  old-model run, and the watchdog saw nothing.

  | model | sampler D -> FL701.1 at L1 | -> J701 | FL701.1, 1.2-2 GHz | isolation | against 95 dB |
  |---|---|---|---|---|---|
  | old (gnssL1fix) | -105.1 dB | -109.6 dB | -114.7 to -100.3 | 105.1 dB | +10.1 |
  | **corrected (gnssL1fixN)** | **-104.8 dB** | **-108.5 dB** | -113.8 to -100.7 | **104.8 dB** | **+9.8, PASS** |

- **The corrected model moves the pod's lane 0 by 0.3 dB.** Its VT's inner legs (3.2 mm In3, 1.7 mm B.Cu, 4 vias)
  aren't the pod's path, so on P30 grounds the pod doesn't need the VT rule as a release blocker. The rule adds margin
  only. Lane 1 (114.1 dB, old model) wasn't rerun.
- The field maps are kept (build/em_runs/p30_dumps/gnssL1fixN_*) but not drawn, since the result is above 100 dB.
- **Coordinator, about 06:00:** the pod's VT copper stays for RC2. Pod fix agent 6 freezes RC2 (pw5b + close4, about
  07:30); its results go to it and the coordinator.
- **RC2's checks:**
  - P30 on both lanes, corrected model (`--nb7 U?10 --rl C?22`, the latter a PEC short);
  - **P29 on both lanes.** Lane 1 is needed: its Q2 legs run 2.7-3.1 mm from the box. Use `--nb7 U?01 --rl C?01 C?02
    C?07`;
  - pair_skew and clock_paths;
  - bank B exc. 2 only if its diff shows copper changed near row B.
- **ECP5 hold (coordinator, via ECP5 Layout agent 8, about 08:00):** every ECP5 final-copper EM job waits for the
  8-layer decision (DroneChirp-ECP5 docs/STACK_8LAYER_PLAN.md): the final P29, the final P30, job 3 (bank_path and the
  rest) and the final PI. The planned-build checks done (p30e 107.7 dB, p30g 111.0 dB) stand. The pod's RC2 checks
  aren't held.

### 11.14.19 The pod's RC2 (build/podfix/rc2, md5 57b03e91a895; frozen as build/podfix_s2h/RC2.kicad_pcb; results in build/rc2_s2h/)

- **launch_check --gnss-keepout: 0. region_guard:** the same four terminations moved as on frz35 (C?09.1/C?11.1,
  4.36 mm, inside the windows). The regions fit.
- **The cold-slot bridges' fill cut** (F, In2 and B over x 30-50 / 62-69, y 24-27 in the board frame, which is
  extract_rf y 49-52) lies in the gnss windows' 2 mm buffer at their north edge, 4-7 mm from the jacks. The models
  include it as built.
- **Running from 09:02** (build/em_runs/s2h_rc2.sh, two at a time, each under s2h_watch.py):
  - gnssL1rc2 and gnss1L1rc2 (P30, corrected model);
  - gnss_rc2 and gnss1_rc2 (P29 with --nb7 U?01 and the blocks and C?07 as shorts);
  - bankBrc2 (bank B exc. 2: the +3V3/+2V5_CML lines under row B were widened from 0.15 to 0.3-1.0 mm);
  - pair_skew and clock_paths on 1 thread.
- **RC2 pair_skew: 27 of 27 pass.** Lane 1's TX clock (Q2 to U301 CLK) is P 241.6 / N 241.6 ps, skew 0.0 ps
  [-0.4, +0.4] against 5.3; lane 0's is +0.8 ps.
- **RC2 clock_paths:** worst-case margins are TX clocks 9.8 / 8.9 dB (lanes 0/1) and sampler clocks 9.1 / 9.1 dB.
  RC1 had 8.6 / 8.1 and 9.0 / 9.2.
  - The phase skew at the receivers is -4.0 / -8.9 ps typical, against RC1's 35.2 / 12.9.
  - The lane-1 TX clock to lane-0 sampler clock crosstalk is -21.0 dB (3.8 ps), as RC1.
- **RC2 P30, corrected model (--nb7 U?10, C?22 a PEC short): PASS on both lanes.**

  | lane | run | sampler D -> FL?01.1 at L1 | -> jack | isolation | against 95 dB | frz35 |
  |---|---|---|---|---|---|---|
  | 0 | gnssL1rc2 (-60.32 dB at 23,051 steps) | -106.1 dB | -108.5 dB | **106.1 dB** | **+11.1** | 104.8 (corrected) / 105.1 (old) |
  | 1 | gnss1L1rc2 (-60.10 dB at 17,050 steps) | -119.1 dB | -114.6 dB | **114.6 dB** (the jack is the lower) | **+19.6** | 114.1 (old) |

  - Both runs were stable (the watchdog saw nothing).
  - RC2's changes near the chains (S_RX_SEL re-routed, +2V5_CML/+5V/+3V3 lines, the cold-bridge fill cut, Q2_N laid)
    move P30 by +1.3 / +0.5 dB.
- **RC2 P29, a delay of S2h's making:** excitation 5 (the P legs) finished on both lanes (out/gnss_rc2_p5.npz,
  gnss1_rc2_p5.npz; -50 dB at 35,000 / 37,920 steps).
  - Excitation 6 was stopped at step 6,040 by S2h's watchdog. It took the second excitation's restarted step count
    against the first's -50 dB minimum.
  - Fixed: s2h_watch.py resets at each new excitation.
  - Excitation 6 is rerunning on both lanes (build/em_runs/s2h_rc2e6.sh) from 10:57, beside bank B exc. 2 (running
    since 10:46).
- **RC2 bank B exc. 2 (row B's S2-3): PASS.** bankBrc2 reached -50.47 dB at 22,231 steps (10:46-11:23). Via
  `bank_analyse --ch B --overlay bankBrc2`, which writes build/bank_leak_B_bankBrc2.json and
  docs/images/sim/bank_leak_B_bankBrc2.png:

  | row B band | required | RC1 | frz35 | **RC2** | RC2 margin |
  |---|---|---|---|---|---|
  | 0.05-0.15 GHz | -55 dB | -92.5 | -87.5 | **-84.8** | 29.8 dB |
  | 1.3-2.5 GHz | -55 dB | -105.9 | -106.9 | **-106.3** | 51.3 dB |
  | 2.5-3.7 GHz | -65 dB | -103.5 | -104.7 | **-104.4** | 39.4 dB |
  | 3.7-12 GHz | -55 dB | -57.6 (11.88 GHz) | -62.5 (10.12) | **-60.6 (10.47 GHz)** | **5.6 dB** |

  - The widened +3V3/+2V5_CML lines under row B cost 1.9 dB against frz35 at 3.7-12 GHz. That's still 3.0 dB better
    than RC1.
- **Coordinator, about 11:30:** two more RC2 bank runs, because bank A's and bank B's router lines were widened.
  - Bank A excitation 1 (row A, its worst on RC1: 13.3 dB at 9.5 GHz; tag bankArc2), queued after P29's
    excitation-6 reruns.
  - Then bank B excitation 1 (row A, 9.8 dB on RC1; tag bankBrc2).
- **RC2 P29: PASS on both lanes** (strip_analyse --suffix _rc2; build/strip_iso_rc2.json;
  docs/images/sim/gnss_lanes_rc2.png). The TX lanes end in U?01's internal 50 ohm (--nb7 U?01), with the blocks C?01/C?02
  and VT's C?07 (all 100 nF; --rl 0.02 ohm + 0.4 nH, which goes in as PEC shorts; the 0.4 nH is j2.9-4.0 ohm at
  L5/L1). Each excitation reached -50 dB.

  | lane | worst leg at L1 | bound at L1 | against 59 dB | bound at L5 | against 67 dB | frz35 (L1 / L5) |
  |---|---|---|---|---|---|---|
  | 0 (TX0) | -75.3 dB (N into FL701.1) | **69.3 dB** | **+10.3** | **70.9 dB** | **+3.9** | 71.4 / 72.8 |
  | 1 (TX1) | -81.2 dB (N into J801) | **75.2 dB** | **+16.2** | **79.8 dB** | **+12.8** | 74.5 / 79.0 |

  - Lane 0's legs: P -76.6 (J701) / -78.9 (SAW); N -75.5 / -75.3 dB.
  - **Lane 0 at L5, 3.9 dB, is RC2's tightest P29 margin.** It's 1.9 dB down on frz35. That mixes the terminated
    U201 (now the D stub is joined and terminated) with RC2's copper changes in lane 0's window (S_RX_SEL re-routed,
    +2V5_CML/+5V lines).
  - Lane 1, with Q2's legs now laid 2.7-3.1 mm from the box, is 0.7 dB better at L1 than frz35.
- **RC2 bank A exc. 1 (row A's S2-3; bankArc2, -50.73 dB at 15,480 steps, 12:03-12:41): PASS.** Row A's 3.7-12 GHz
  leak is -68.2 dB at 9.53 GHz against -55: margin 13.2 dB (RC1 13.3). At 0.42-3.7 GHz it's -96.6 dB (41.6). The
  widened +3V3/+5V lines in bank A cost 0.1 dB. Written to build/bank_leak_A_bankArc2.json and
  docs/images/sim/bank_leak_A_bankArc2.png.
- **RC2's REFCLK at its real differential impedance** (coordinator's check; new sim/refclk_zdiff.py; circuit only;
  build/rc2_s2h/refclk_zdiff.json).
  - **What the models did:** clock_paths, serdes_eye and pair_skew model each leg alone, from S1b's single-line
    library. An In2/In3 0.20 mm leg is 53.7 ohm, so a coupled pair counts as about 107 ohm differential, with no
    coupling.
  - No REFCLK eye or jitter model existed. pair_skew gave its skew only (delay is unaffected: in stripline the odd
    mode's eeff is the line's). clock_paths covers the 3.75 GHz clocks only.
  - **REFCLK on RC2:** U104 OUT0 -> 2.8 mm F -> C135 -> F/In3/In2/B/In2/F/In3/B (7 vias) -> J1; In2 47.1 mm, of which
    43.6 mm is coupled at 0.151 mm; In3 30.6 mm, of which 18.6 mm is coupled.
  - **The run:** the coupled sections at 86 ohm (and 82) against the models' ideal; 117.1875 MHz clock, 0.25 ns
    edges; the LVDS driver back-matched or current-mode, VOD 350 mV typical and 250 minimum; against MGTREFCLK's 250 mV
    differential p-p.

    | case (back-matched / current-mode) | worst p-p after each edge, VOD 250 mV | margin over 250 mV | crossing slope, VOD 350 mV |
    |---|---|---|---|
    | models' ideal (107 ohm) | 400.3 / 401.8 mV | 4.1 dB | 1.61 / 1.62 V/ns |
    | coupled at 86 ohm | 401.5 / 405.0 mV | 4.1 dB | 1.58 / 1.51 V/ns |
    | coupled at 82 ohm | 402.6 / 406.1 mV | 4.2 dB | 1.57 / 1.48 V/ns |

  - **Corrected 2026-12-01 (S5), two things in this run:**
    - The requirement is **350 mV**, not 250: the Brain-1's FPGA is a Zynq Z-7015, whose GTP reference input needs
      VIDIFF 350-2000 mV (DS187 Table 86; docs/research/SYZYGY_TXR_FACTS.md:54). 250 mV is the GTX's (DS191).
    - "Worst p-p after each edge" ran to the next crossing and so read the next edge's start as a dip. Taken over
      the flat top only (0.6 ns after one crossing to 0.6 ns before the next; sim/refclk_zdiff.py, pushed), on RC2.1
      (the pod's build/s5/refclk_zdiff_rc21.json):

      | case (back-matched / current-mode) | lowest point of the top, VOD 250 mV | over 350 mV | the same at VOD 350 mV | settled p-p, VOD 250 mV |
      |---|---|---|---|---|
      | models' ideal (107 ohm) | 459.3 / 473.3 mV | 2.4 / 2.6 dB | 643.0 / 662.6 mV | 488 / 515 mV |
      | coupled at 86 ohm | 456.5 / 430.9 mV | 2.3 / 1.8 dB | 639.1 / 603.3 mV | 487 / 496 mV |
      | coupled at 82 ohm | 454.6 / 415.3 mV | 2.3 / 1.5 dB | 636.5 / 581.4 mV | 486 / 493 mV |

    - So the GTP's REFCLK has **1.8-2.3 dB at the buffer's minimum VOD** (1.5 dB at the 82 ohm corner with a
      high-impedance driver) and 4.7-5.2 dB at its typical VOD. Nothing is lost on the way: the settled swing is
      486-496 mV of the buffer's 500 mV; the rest is the top's ripple from the 86 ohm sections. The pod's 16-pin
      LMK1D1204 has no AMP_SEL pin (the coordinator), so this is what RC2.1 has.
    - The ECP5's DCU needs 200 mV differential p-p (FPGA-DS-02012-3.4, VREF-IN-DIFF), 8 dB under the same buffer's
      minimum before copper. Its REFCLK and REFCLK1 pairs are not routed end to end on la10_k2 s2 or la10_p1 (U104 to
      its blocks), so the as-routed run waits for the next board.

  - **The margin change is nil:** within 0.1 dB, and 7.0 dB at the typical VOD. The crossing slope falls 2-7 %, worth
    under 0.1 ps of added jitter per mV of input noise. Return loss at the driver is -30 dB at 117 MHz and -11 dB at
    the 9th harmonic (1.05 GHz).
  - **RC2's other pairs coupled on In2/In3** (0.20 mm legs, gap 0.151 mm unless noted):

    | pair | coupled run |
    |---|---|
    | TX0 (GTP TX0 lane) | In3 42.0 mm |
    | RX0 | In3 25.9 mm |
    | CLK_Q0 (TX clock, lane 0, 3.75 GHz) | In2 24.7 mm |
    | CLK_Q2 (TX clock, lane 1) | In2 21.6 mm |
    | TX1 | In3 18.8 mm |
    | LOOP0 | In3 15.1 mm |
    | P2C_CLK | In3 4.5 mm + In2 2.3 mm (gap 0.15-0.3 mm) |
    | RX1 | In3 3.1 mm |

    The 3.75 GHz clocks and 3.75 Gb/s lanes are more sensitive than REFCLK. Their serdes_eye and clock_paths margins
    (63 ps / 11 dB, 8.9-9.8 dB) also assume uncoupled legs, and haven't been rerun at the real Zdiff.
- **RC2's fast pairs at their real Zdiff** (the coordinator's release check; circuit only; build/rc2_s2h/zdiff/).
  serdes_eye and clock_paths were run on RC2 three ways: legs alone (the old models), coupled sections at 86 ohm,
  and at 82.

  | path | spec | legs alone | coupled 86 ohm | coupled 82 ohm |
  |---|---|---|---|---|
  | TX0 eye at U201 D (worst case) | width vs maxima; 100 mV | 63.3 ps; 11.0 dB | 63.3; 11.3 | 63.3; 11.3 |
  | TX1 eye at U301 D | | 63.3 ps; 11.0 dB | 63.3; 11.1 | 63.3; 11.1 |
  | RX0 from sampler 0 | 150 mV over 80 ps | 120.0 ps; 6.1 dB | 128.3; 6.1 | 120.0; 6.0 |
  | **RX0 from loopback 0** (LOOP0, RX0) | | **45.0 ps; 1.6 dB** (180.5 mV) | 61.7; 1.8 (184.9) | 45.0; 1.6 (181.0) |
  | RX1 from sampler 1 | | 120.0 ps; 5.7 dB | 120.0; 6.3 | 120.0; 6.3 |
  | RX1 from loopback 1 | | 78.3 ps; 2.9 dB (209.7) | 78.3; 2.8 (205.9) | 78.3; 2.7 (205.5) |
  | TX clock lane 0 (CLK_Q0), worst case | | 9.8 dB | 10.0 | 10.0 |
  | TX clock lane 1 (CLK_Q2) | | 8.9 dB | 9.0 | 9.0 |
  | sampler clocks | | 9.1 / 9.1 dB | 9.1 / 9.1 | 9.1 / 9.1 |

  - **The margins move by -0.2 to +0.6 dB and 0 to +17 ps** (eye widths step in 8.3 ps samples). The worst move is
    RX1's loopback, -0.2 dB at 82 ohm. Everything still passes.
  - The pairs' skews are unchanged: both legs couple alike (pair_skew 27/27).
- **The model fix (shared code, both boards; pushed):**
  - net_path keeps each piece's track segments.
  - `pair_skew.Board.pair(p, n)` walks both legs and sets each piece's `coupled_mm`: parallel to the other leg at an
    edge gap of 0.20 mm or less (the pairs are laid at 0.15).
  - clock_paths.piece models the coupled share as the odd-mode half circuit at the pair's Zdiff, with the line's own
    propagation: inner 86 ohm (Layout agent 9's 2D solves; `--zdiff-inner 82` is the corner), outer 98.6 ohm (em_lib's
    pair_w0.2_g0.15).
  - pair_skew's delay takes the outer pairs' odd-mode eeff (3.0); in stripline the odd mode's eeff is the line's.
  - serdes_eye, clock_paths and pair_skew walk their pairs with Board.pair. `--uncoupled` gives the old models.
  - **On REFCLK:** each piece's coupled length now matches refclk_zdiff's per-layer finder (In2 43.6 mm, In3 18.6),
    and also finds REFCLK's coupled B.Cu (11.2 of 12.1 mm) and F.Cu (3.1 of 4.4 mm).
- **RC2 bank B exc. 1 (row A's S2-3; bankBrc2_p1, -50.28 dB at 14,878 steps, 12:42-13:00): PASS.** Row A's 3.7-12
  GHz leak is -64.0 dB at 10.4 GHz against -55: margin 9.0 dB (RC1 9.8). At 0.42-3.7 GHz it's -102.4 dB (47.4). Row
  B's figures are unchanged by the new column (5.6 dB).
- **RC2's S2-3, all re-run rows:** bank A row A 13.2 dB; bank B row A 9.0 dB and row B 5.6 dB. Unrerun rows keep
  RC1's columns: bank A rows B/C/D 20.0 / 20.0 / 28.1 dB; bank B rows C/D 14.4 / 22.1 dB. **RC2's simulation checks
  are complete, and everything passes.**

### 11.14.20 S2h's state at hand-off (2026-11-27, about 14:00)

- **Done:**
  - D7: the septum changes nothing; the bypass is local to each inductor's pad gap.
  - The ECP5's P30: p30b, p30c, the lane-1 field maps (G1_VT's inner legs are the path), and p30e / p30g on the VT
    fix: 107.7 / 111.0 dB on the corrected model.
  - G0_MUX_P's R717 branch: fails as a hop, passes with the pad on the line.
  - The pod's frz35: P30, P29, bank B, the circuit reruns, and lane 0 on the corrected model (104.8 dB).
  - RC2: all simulation checks pass (11.14.19).
  - Model fixes, all pushed:
    - strip_iso's jack_port, --dump, --short, --nb7 and --rl;
    - em_region's lumped elements;
    - p30_diag's general fieldmap;
    - bank_leak's --board/--tag and bank_analyse's --overlay;
    - extract_rf's and em_region's cache stamps;
    - tap_branches' mux_bias_branch;
    - the coupled-pair Zdiff in serdes_eye, clock_paths and pair_skew;
    - sim/refclk_zdiff.py.
- **Held (coordinator, via ECP5 Layout agent 8):** every ECP5 final-copper EM job (the final P29 and P30, job 3, the
  final PI) waits for the 8-layer decision (DroneChirp-ECP5 docs/STACK_8LAYER_PLAN.md).
  - When it comes: run P30 with `--nb7 U?10 --rl` (the VT decouplers; R below 0.5 ohm goes in as a short).
  - Run P29 on the DCU TX lanes with `--nb7` on the flip-flops and the blocks at RF.
  - Job 3: bank_path with the ECP5's EM columns and section_diag's built bypass B(f) (11.13.11; D7 showed the septum
    isn't a fix), serdes_eye --driver dcu, clock_paths at 5 GHz, as_laid_rows / tx_path, output_match.
  - An 8-layer stack needs the line library's and em_region's stack (ER.Z, sim/em_lib/stacks.py) redone first.
- **Tools for whoever follows:**
  - build/em_runs/s2h_strip.sh, s2h_job.sh, s2h_watch.py (a stability watchdog, reset per excitation);
  - s2h_rc2.sh (the RC2 check list in one script);
  - two at a time under load 30.
- **Nothing of S2h's is running.**

## 11.15 Simulation agent S4 (2026-11-27, from about 15:05): the ECP5 board on eight layers (P31)

The owner chose option C (docs/STACK_8LAYER_PLAN.md): DroneChirp-ECP5 moves to JLCPCB's JLC08161H-7628, F | GND | In2
sig | GND | In4 supplies | In5 sig | GND | B, with the same 0.2104 mm of 7628 under F and over B. ECP5 Layout agent 10
converts the board; this section is the simulation side, to the standard of the pod's RC2 (11.14.19). The pod stays on
six layers and its results don't move.

### 11.15.1 The shared code takes each board's stack (pushed; the pod byte-identical)

- **How a stack is chosen:** sim/em_lib/stacks.py BOARD_STACK (the pod JLC06161H-7628, the ECP5 JLC08161H-7628;
  DRONECHIRP_LAYERS=6/8 overrides it on the ECP5). Wherever a board file is read, its own copper layer count decides
  (`stacks.for_board(path)`), so a six-layer board is modelled on six layers from either repository.
- **Made stack-aware:** lines.py (its kinds and file per stack; on eight layers data/lines_lib_JLC08161H-7628.json plus
  lines.json's F/B/pair entries, which are the same cross-section on both stacks), rf_lines.py (STACK8, stripline8_z0,
  IN2_W per board, DIFF_INNER), board_geom.py (CU8), launch_sma.py (`set_stack`, `geometry`, the e8_* presets, the
  BWMMCX-KE as a part), em3d.py (`set_stack`; a Model follows its board's layer count), via_models.py (the e8_* family),
  analyse.py (vias8, launch8), em_region.py (a Region's planes from its board: `stack_of`), sim/pi/stack.py and
  geom.py (`use`: the stack follows the board JSON's layer list), sim/pi/cavity.py (`--supply`, `--plots`, `--json`).
- **The regression:** before any edit, a snapshot of the pod: the geometry XML of 8 launch and via models, RC2's gnss
  and gnss1 region models (setup only), rf_lines' printout, `stacks.py check`, rfl_check, test_pi and every module
  constant. Run again on a scratch mirror of the pod carrying the new code, and in the pod after the push: **every XML,
  printout and pre-existing constant identical** (only additions).

### 11.15.2 The eight-layer line library (lines.py --stack JLC08161H-7628; 177 2D solves, full curves to 12 GHz)

At 1 GHz, as built (the inner layers bare, the outer ones under mask). In2 and In5 agree within 0.01 ohm.

| geometry | Z, ohm | eeff | loss at 6 GHz, dB/mm | note |
|---|---|---|---|---|
| In2/In5 0.17 mm, fill 0.25 mm off | 50.4 | 4.49 | 0.039 | gen's 50 ohm inner line (gen/stack.W_IN2_50) |
| the same, fill 0.15 / 0.20 mm off / none | 48.6 / 49.8 / 51.0 | 4.49-4.50 | | |
| In2 0.15 mm, fill 0.20 / none | 52.8 / 54.1 | 4.50 | 0.040 | a 0.15 mm track on eight layers is a 50 ohm-class line |
| In2 0.20 / 0.22 mm, fill 0.25 | 46.5 / 44.4 | 4.48 | | the six-layer widths, 9-11 % low here |
| pair In2/In5 0.12/0.15, fill 0.20 off / none (Zdiff) | 100.1 / 101.1 | odd 4.52 | 0.044 | gen/stack.PAIR_INNER |
| pair 0.15/0.25 (fill 0.20) / 0.15/0.15 / 0.20/0.15 | 99.9 / 91.8 / 81.1 | | | |
| In2 over a slot bridge (In1 only, no fill): 0.17 / 0.24 / 0.28 mm | 62.9 / 54.2 / 50.4 | 4.41-4.43 | | 0.28 mm: gen/stack.W_IN2_BRIDGE |
| the same with a fill 0.25 off: 0.17 / 0.24 / 0.28 mm | 59.1 / 51.0 / 47.5 | | | |
| F over an In1 relief (In2 0.4256 mm down), gap 0.25: 0.29 / 0.5 / 0.58 / 0.6 / 0.8 mm | 66.3 / 53.5 / 50.0 / 49.2 / 42.7 | 3.02-3.17 | | six layers (In2 0.6256 down): 0.29 mm 70.6 |
| F/B CPWG 0.29/0.25, DCU pair 0.20/0.15 | 52.7 / 98.0 | 3.27 / odd 3.08 | | unchanged: the same solve |

- **rf_lines' stripline on eight layers:** the six-layer corrected form is 12 % off there (its correction was fitted
  with the far plane 0.4 mm away). stripline8_z0 is IPC-2141 with the 0.2 mm core as h_near, corrected to 9 new solves
  under rf_lines' own assumptions (rectangular copper, er 4.4 throughout): within 0.9 % of the static solves, within
  1.8 % at 1 GHz (rfl_check, which prints the eight-layer rows on an eight-layer board only). Its 50 ohm width under
  those assumptions is 0.163 mm (IN_W_8_50); as built, 0.17-0.177 mm. IN2_W is 0.17 on the ECP5 (Layout agent 10:
  gen/ takes its own copy from gen/stack.py).

### 11.15.3 The launches on eight layers (launch_sma e8_* presets; analyse.py launch8; data/launch_sma/JLC08161H-7628/)

The F.Cu geometry of each jack is the six-layer one; the planes under it are eight-layer. S11 at 50 ohm both sides
("s50") and into the 52.9 ohm CPWG as built ("z52.9"); worst over each band from 0.25 GHz.

| run | what | 0.25-1.875 GHz s50 / z52.9 | L5-L1 s50 / z52.9 | C1 / L / C2 | spec | verdict |
|---|---|---|---|---|---|---|
| `e8_out_c` | OUT A/B, voids 2.2 mm on In1-In6 and B, F 1.9, sweep mesh | -22.2 / -20.7 | | 0.78 pF / 1.30 nH / 0.29 pF | -20 dB in the transmit band | **PASS**, 2.2 / 0.7 dB |
| six layers, `ecp5_built_c` | for reference | -22.7 / -21.0 | | 0.76 / 1.28 / 0.28 | | |
| `e8_gnss_f` | GNSS J701/J801, voids 2.2 mm on In1-In6 and B, fine graded mesh | | -24.1 / -22.2 | 0.84 / 1.29 / 0.31 | -20 dB at 1.16-1.61 GHz | **PASS**, 4.1 / 2.2 dB (mismatch loss 0.03 dB) |
| six layers, `gnss_ecp5_void_f` | for reference | | -24.6 / -22.5 | 0.80 / 1.27 / 0.29 | | |
| `e8_gnss_v13_c` | GNSS, voids on In1-In3 and B only (In4-In6 0.2 mm off the hole) | | -10.9 / -10.6 | - / 0.24 / 2.15 | | **FAIL**: the void must go through all six inner layers |

- **The void depth, re-derived:** the planes below In3 carry as much of the pin's capacitance as those above it; with
  In4-In6 unvoided the jack is 2.1 pF and -10.9 dB at L1 (0.36 dB mismatch loss). gen/rf_launch.LAUNCH_R on every
  inner layer and B, as Layout agent 10 lays it (la10_p1: In1-In6 and B at 2.2 mm, F 1.9), is what passes.
- **Output match** (output_match.py --launch JLC08161H-7628/e8_out_c, the default on an eight-layer board), on Layout
  agent 9's 8-layer A/B board with the 0.15 mm feed as laid: worst in-band S22 at the jack -27.7 dB (row C, both
  channels) against -20, PASS; the six-layer launch on the same copper gives -26.9.
- **The BWMMCX-KE test jacks.** As on the boards (Layout agent 9's A/B board and la10_p1): the pin's 1.52 mm pad on
  every layer (remove_unused_layers no) and every plane and pour 0.86 mm from its centre, 0.10 mm off the pad, on all
  eight layers; no launch void (LAUNCH_SMAS holds the SMAs only). Twelve on the board: J1003/J1004 (TX2_MMCX_P/N, the
  DCU1 TX test port), J1401 (TRIG OUT), J106 (REFCLK TP), J1402-J1407 and J702/J802 (the 1 k pick-off test points).

  | run | what | 0.25-1.875 GHz s50 | to 2.5 GHz | 5 / 6 GHz | shunt C at the pin |
  |---|---|---|---|---|---|
  | `e8_mmcx_r_c` | as on the boards | -5.8 | -3.9 | -0.9 / -0.4 | 2.7 pF |
  | `e8_mmcx_void_r_c` | voids 1.6 mm on In1-In6 and B | -10.7 | -8.4 | -3.3 / -2.2 | 1.3 pF |
  | `e8_mmcx_v16f12_c` | the same, and the F.Cu pour 1.2 mm from the pin | -12.4 | -9.9 | -4.2 / -2.8 | 1.2 pF |

  - **Behind a 1 k pick-off it doesn't matter** (fp_taps_fixed with each jack as R140's far load, the detector port
    open: the MMCX pick-off alone): the main line's IL in band is 0.352 dB with the jack terminated (S1's revised spec
    0.35; 0.347 with an ideal 50 ohm jack) and 0.355 dB with it open (spec 0.30, which assumed an ideal open: 0.295);
    RL 22.5 dB against 20. The jack's 1.3-2.7 pF is under 50 ohm against the 1 k, so the open case reads as the
    terminated one. The flight limit (0.30) is short by 0.055 dB because no real jack on this stack is an open.
  - **For the direct test ports** (J1003/J1004's 5 Gb/s DCU TX, J1401, J106) the jack as laid is a 2.7 pF shunt,
    -4 dB at the lane's 2.5 GHz Nyquist. No spec covers it. The SMAs' treatment (voids 1.6 mm on every inner layer
    and B, the F.Cu pour 1.2 mm from the pin, inside the legs) halves the capacitance and gives -12.4 dB in the
    transmit band and -9.9 dB to 2.5 GHz; what's left is the jack's own pin and solder below the board.
  - **The coordinator's decisions (2026-11-27):** the void (1.6 mm on In1-In6 and B, F pour 1.2 mm) on every MMCX; the
    pick-off spec restated as main-line IL at most 0.35 dB with the real jack open or terminated (0.349 / 0.353 dB
    with the void: the open case 0.003 dB over, within the model); the direct ports S11 at most -10 dB to their band,
    falling back to the Nyquist frequency (2.5 GHz) for TX2 since nothing reaches -10 dB to 3.75 GHz:

    | TX2 variant (voids 1.6, F 1.2 unless noted) | to 1.875 GHz | to 2.5 GHz | to 3.75 GHz | C at the pin |
    |---|---|---|---|---|
    | the approved geometry (`e8_mmcx_v16f12_c`) | -12.3 | -9.9 | -6.5 | 1.18 pF |
    | F pour 1.5 mm (`e8_mmcx_f15_c`) | -12.5 | -10.0 | -6.6 | 1.18 |
    | pin clipped 0.3 mm below the board (`e8_mmcx_clip_c`) | -12.8 | -10.3 | -6.9 | 1.10 |
    | **a 0.12 mm neck 1.0 mm from the pad (`e8_mmcx_n12_c`)** | -13.1 | **-10.6** | -6.9 | 1.17 |
    | neck and clipped pin (`e8_mmcx_n12clip_c`) | -13.7 | -11.1 | -7.4 | 1.09 |

    The neck is the layout fix for J1003/J1004 (-10.6 dB to 2.5 GHz, PASS; -6.9 dB at 3.75 GHz reported). On la10_p1
    the TX2 legs reach the jacks at 0.20 mm (the DIFF class's width); with that line instead of 0.29 mm the jack is
    the same at its pad (`e8_mmcx_w20_c`: -12.4 / -9.9 / -6.5 dB), so the 0.12 mm neck is still the fix. J1401 and
    J106 carry low bands and pass at -12.3 dB to 1.875 GHz.

### 11.15.4 em_region on eight layers, and the P30 pre-check on Layout agent 10's planned build la10_p1

- **em_region.Region** reads the board's copper layer count (`stack_of`): an eight-layer board gets
  stacks.inner_planes_z (B 0, In6 0.2104, In5 0.4104, In4 0.6208, In3 0.8208, In2 1.0312, In1 1.2312, F 1.4416 mm),
  its eight layers, and B.Cu's ports and terminations to In6. The mesh keeps two cells a dielectric (14 in the board,
  as on six layers: 66 z lines, 7.74 M cells for gnss_e5). The corrected model's options (--nb7, --rl, a decoupler
  under 0.5 ohm as a PEC short) are unchanged; strip_iso gains gnss_e5x / gnss1_e5x for the ECP5's P29 (the DCU TX
  pair at C?02.1 / C?01.1 as ports 4 and 5) and strip_analyse --e5x to judge it; p30_diag.dump_planes takes a
  region's own planes.
- **The pre-check** (build/s4/boards/la10p1.kicad_pcb, md5 db725969843b; launch_check --gnss-keepout passes,
  region_guard OK): the corrected model, the L1 pulse, --nb7 U?10, C?29/C?39 1 ohm + 0.5 nH, C?22 a PEC short.

  | lane | run | sampler D -> FL?01.1 at L1 | -> jack | isolation | against 95 dB | six layers (S2h) |
  |---|---|---|---|---|---|---|
  | 0 | e8p1L0 (-60 dB at 8,990 steps) | -116.2 dB | -113.5 dB | **113.5 dB** | **+18.5** | p30g 111.0 |
  | 1 | e8p1L1 (-60 dB at 15,345 steps) | -104.0 dB | -105.3 dB | **104.0 dB** | **+9.0** | p30e 107.7 |

  Both stable under the watchdog. No stack-specific leak. Lane 1 is 3.7 dB under its six-layer figure on this
  planned copper (its G1_VT and +2V5_SMP legs are re-planned for In4); its final-copper run gets field maps if it
  comes within 5 dB of 95.

### 11.15.5 The via transitions on eight layers (via_models e8_*; analyse.py vias8; data/compact_JLC08161H-7628.json)

- **The model:** a 0.45/0.25 mm through via, lines 0.29/0.25 CPWG on F/B and 0.17 mm (fill 0.25 off) on In2/In5,
  one GND via at **0.95 mm** (the via-join rule's buildable distance), In4 the supplies' plane (its own net: the GND
  via passes it in a 0.325 mm clearance, so the via's stub couples into the In3-In4 and In4-In5 cavities that no
  ground via shorts). Planes 0.2 mm off the hole (0.325) as built, 0.425 where the via has a pad. Spec: -20 dB to
  6 GHz, -15 dB at 6-12 GHz (S1); the coordinator's -21 dB at 3.75 and 5 GHz. Worst of S11/S22, ports +-0.6 mm.

  | case | holes | 3.75 GHz | 5 GHz | to 6 GHz | 6-12 GHz | L / C (nH / pF) | verdict |
  |---|---|---|---|---|---|---|---|
  | F-In2 | none (as built) | -15.1 | -12.5 | -10.8 | -3.9 | 0.09 / 0.40 | fail |
  | F-In2 | gen's first 8-layer rule: stub layers 0.8, In6 0.9, In1 standard | -21.2 | -18.6 | -16.8 | -8.7 | 0.00 / 0.17 | fail |
  | F-In2 | the same at the old floor 0.6 (In6 0.7) | -19.4 | -16.8 | -15.1 | -7.2 | 0.04 / 0.23 | fail |
  | F-In2 | **rule8: every layer not joined, In1 included, 0.8 (In6 0.9)** | -31.4 | -27.7 | **-25.1** | -11.7 | 0.05 / 0.10 | **pass** (to 6 GHz, 3.75/5) |
  | F-In2 | **rule8's floor 0.7 (In6 0.8)** | -27.4 | -24.2 | **-22.0** | -10.5 | 0.07 / 0.14 | **pass** |
  | F-In2 | the same at 0.6 (In6 0.7) | -23.9 | -21.0 | -19.0 | -8.9 | 0.08 / 0.18 | fail |
  | B-In5 | rule8 (the mirror: 0.8, In1 0.9) | -31.4 | -27.7 | **-25.1** | -11.8 | 0.06 / 0.11 | **pass** |
  | F-In5 | none | -25.5 | -23.0 | -21.2 | -10.1 | 0.27 / 0.20 | pass to 6 GHz |
  | F-In5 | **rule8: every layer not joined 0.6** | -23.4 | -22.3 | **-22.0** | **-16.6** | 0.33 / 0.09 | **pass** (all limits) |
  | F-In5 | 0.8 on every layer not joined | -19.3 | -18.0 | -17.5 | -17.5 | 0.34 / 0.05 | fail (over-inductive) |
  | B-In2 | rule8 (0.6) | -23.4 | -22.3 | **-22.1** | **-16.7** | 0.33 / 0.09 | **pass** |
  | In2-In5 | none | -21.2 | -18.1 | -16.1 | -9.1 | 0.10 / 0.23 | fail |
  | In2-In5 | **rule8: 0.6, In4 0.7** | -31.7 | -31.6 | **-31.2** | **-16.2** | 0.16 / 0.10 | **pass** |
  | F-B | **none (rule8: unholed)** | -34.8 | -31.8 | **-29.5** | **-19.9** | 0.01 / 0.01 | **pass** |
  | F-B | 0.6 on every inner layer | -19.7 | -17.8 | -16.8 | -15.1 | 0.31 / 0.00 | fail (over-inductive) |
  | six layers, f2in2_ap8g95 | for reference | -28.3 | -25.2 | -23.2 | -14.3 | 0.08 / 0.12 | |

- **Why the six-layer rule didn't carry over:** In1 sits 0.2 mm above In2 on eight layers (0.4 on six), so the
  barrel's run through In1 in the main F-to-In2 transition is now a large shunt C, and the stub past In2 crosses four
  planes and B. Holing the stub alone leaves In1's C and fails; holing In1 too passes from 0.7 mm up.
- **Too much hole is worse** on the transitions with little stub (F-In5, B-In2, F-B): they go inductive.
- **The rule as laid** (gen/antipads.rule8, Layout agent 10, 16:25; the coordinator approved the 0.7 floor): F-In2 and
  B-In5 every layer not joined at 0.8 (the far side's reference plane 0.9), floor 0.7 (0.8); F-In5, B-In2 0.6; In2-In5
  0.6 with In4 0.7; F-B none. Every case passes to 6 GHz and at 3.75/5 GHz. No F-In2 or B-In5 transition meets -15 dB
  at 6-12 GHz on either stack (the six-layer best, -14.3); only F-B through vias and the 0.6-holed transitions do.
- **Sensitivities:** In4 a GND fill at the via instead of a supply pour changes F-In2 rule8 by under 0.05 dB. Holing
  only the stub layers (F-In5: In6/B 0.6-0.7) gives -27.6 dB to 6 GHz but -14.8 at 6-12 (0.2 dB short); In2-In5 stub-only
  -23.1 / -11.7. Rule8's every-layer form is the better of each pair.
- **The via-join distance:** a GND via at 0.95 mm keeps its centre 0.05 mm outside a 0.9 mm hole (gen's rmax 0.90), so
  it joins every GND plane under every hole above (0.8, and 0.9 on the far reference plane).
- **Checks:** largest singular value of S at most 1.012 to 6 GHz (a lossless solve); reciprocity within 0.03.
- **tap_branches** on the ECP5 takes the eight-layer fits (`VIA8`): F-In2 rule8 as laid (e8_f2in2_a80: 0.05 nH,
  0.10 pF; the six-layer f2in2 was 0.26 nH, 0.29 pF) and F-B (e8_f2b).

### 11.15.6 The PI models on eight layers (sim/pi; build/s4/pi, build/s4/la10p1)

- **sim/pi/stack.py** holds both stacks and follows each board JSON's own layer list (`use()`, called by
  geom.Board): on eight layers LAYERS F, In1-In6, B; DIEL 0.2104 / 0.2 / 0.2104 / 0.2 / 0.2104 / 0.2 / 0.2104; THICK
  1.6028 mm; In3-In4 0.2 mm (the supply plane's capacitance to GND). dc, pdn, cavity, network and circuit take their
  layers from it, so they run unchanged on an eight-layer board.
- **Checked against Layout agent 9's tree8 copy** on Layout agent 10's planned la10_p1 (dc.py --landing): every rail's
  line identical. On la10_p1: +3V3_RF 0.529 % PASS, +2V5_SMP 0.782 %, +2V5_CML 0.830 %, the logic rails pass,
  **+3V3_DLY 1.055 % FAIL** (1 %), +3V3_PLL not yet joined (Layout agent 10 has the In4 hop plan in hand, hop_plan8).
  Without --landing the four precision rails are "not connected" (a planned build's loads aren't all reached).
- **cavity.py --supply** (new): beside the ground cavities, each supply zone against the nearest GND layer with nothing
  between (In3-In4 and In4-In5 on this stack), solved with no shorts (a decoupling capacitor's 0.4-1 nH is j13-63 ohm
  at 5-10 GHz), reported under "supply_cavities" and not judged by S3's ground-cavity flag. On la10_p1 the +3V3 pour's
  In3/In4 and In4/In5 cavities have 16 modes near the clocks, none driven (the planned build has 0-7 fast vias in
  them); on Layout agent 9's routed A/B board the same cavities had 5-8 modes driven over 30 % and |Z| up to 190 ohm
  (+3V3) and 420 ohm (+2V5_CML) at the fast vias. The routed board decides; the release runs it.
- pdn.py runs on eight layers; on a planned build most loads aren't joined, so its numbers wait for the final copper.

### 11.15.7 S4's state (2026-11-27, about 17:40)

- **Done (steps 1-5 of the 8-layer redo):** the line library, the via fits (and the antipad rule they set: rule8, the
  F-In2 floor 0.7 mm), the SMA and MMCX launches (the MMCX voids and the TX2 neck, the coordinator's decisions),
  em_region's stack with the P30 pre-check on la10_p1 (113.5 / 104.0 dB), the PI models on eight layers (checked
  against Layout agent 9's tree8 copy). Every shared edit pushed; the pod byte-identical (11.15.1's regression, rerun
  before each push).
- **Running:** a P29 pre-check on Layout agent 9's routed 8-layer A/B board (build/s4/boards/ab8s1; tags e8a8x0 and
  e8a8x1, excitations 4 5; about 2.5 h a lane). build/s4/runs/s4_p29_finish.sh writes build/s4/circ/p29_ab8.json and a
  line in CLAUDE_CODE_CHAT.md when both lanes land.
- **The release set on the final 8-layer board** is one command: `build/s4/runs/s4_release.sh SOURCE.kicad_pcb TAG`
  (freezes a copy in build/s4/boards; launch_check --gnss-keepout and region_guard; the circuits pair_skew,
  clock_paths, serdes_eye --driver dcu, gnss_chain, as_laid_rows, tap_branches, output_match, tx_path_12g; the PI dc,
  pdn, cavity --supply; and queues the EM: P30 lanes 0/1, P29 lanes 0/1, bank_leak A exc. 1 and B exc. 1-2). Then
  `setsid build/s4/runs/s4_queue.sh TAG` (two queues at most, each job under s4_watch.py), p30_diag --report --tags
  TAGL0:3,TAGL1:3, strip_analyse --e5x TAGx0,TAGx1, bank_analyse --ch A/B --overlay TAGbA/TAGbB. Also owed on the final
  copper: build/s4/runs/measure_launch.py on the board, then one direct-port MMCX (J1003) and one pick-off (J1402)
  re-solved with its measured voids, and lane 1's P30 field maps (--dump) if it comes within 5 dB of 95.

### 11.15.8 The pod's RC2.1 (pod fix agent 7: RC2 plus the collector pours under Q501-Q504; S4's reruns)

- **The board:** build/podfix/rc2_1/DroneChirp-TXR.kicad_pcb (md5 484ce68c7fda), frozen as the pod's
  build/s4/rc21/RC21.kicad_pcb. Against RC2 (agent 7's bank_diff --fills) only B.Cu fills changed: GND fill became
  collector pours on Net-(Q50x-C). Q501's (34.8 + 11.1 mm2, extract frame x 78.4-90.0, y 75.6-85.0) lies in lane 1's
  gnss1 window; Q502-Q504's are outside every region model (Q503's is 2.6 mm off in x and 8 mm in y from J301's pin,
  B.Cu only, behind In1-In4). launch_check --gnss-keepout passes; region_guard OK.
- **Circuits** (RC2.1 against RC2, both rerun on today's code, the pod's build/s4/rc21 and build/s4/rc2ref):
  pair_skew and clock_paths identical; output_match identical (OUT B unaffected); serdes_eye (coupled Zdiff) moves
  only RX1, whose B.Cu legs now see the floating pour at 0.4 mm or more instead of GND fill at 0.2: loopback 1's eye
  205.9 -> 205.7 mV (margin 2.8 -> 2.7 dB), sampler 1's 311.5 -> 311.7 mV (6.3 -> 6.4 dB). All pass.
- **P30, lane 1** (gnss1 excitation 9, the corrected model: --nb7 U810, C822 a PEC short, the L1 pulse; -60 dB at
  17,050 steps, stable): U810 D into FL801.1 -119.1 dB, into J801 -114.6 dB: **114.6 dB, +19.6 against 95, the same
  as RC2's 114.6.**
- **P29, lane 1** (gnss1 excitations 5 and 6, --nb7 U301, C301/C302/C307 PEC shorts, the default pulse; -50 dB at
  36,640 / 42,720 steps, both stable; strip_analyse --suffix _rc21: the pod's build/strip_iso_rc21.json,
  docs/images/sim/gnss_lanes_rc21.png):

  | | TX1 P leg: jack / first SAW | N leg: jack / first SAW | bound (worse leg + 6 dB) | against | RC2 |
  |---|---|---|---|---|---|
  | L1 | -82.3 / -92.0 dB | -81.2 / -85.6 dB | **75.2 dB** | 59: **+16.2** | 75.2 (+16.2) |
  | L5 | -84.2 / -83.6 dB | -86.6 / -87.8 dB | **77.6 dB** | 67: **+10.6** | 79.8 (+12.8) |

  L1 is unchanged. L5 is 2.2 dB down on RC2: the P leg into the first SAW at L5 rose 3 dB (-86.6 -> -83.6), the
  coupling past Q501's floating collector pour. It still passes by 10.6 dB. The pod's tightest P29 margin stays lane
  0's L5 (3.9 dB on RC2), whose window RC2.1 doesn't touch.
- **Verdict: RC2.1 passes every rerun** (P30 and P29 on lane 1, the circuits). Nothing else's region changed.

### 11.15.9 Paused for the owner until Tuesday 2026-12-01 14:00: S4's state and what's next

- **Done:** 11.15.1-11.15.6: the stack-parametric shared code (the pod byte-identical), the 8-layer line library,
  the vias (rule8, its F-In2 floor 0.7 mm), the launches (OUT, GNSS, the MMCX voids and the TX2 neck), em_region on
  8 layers with the P30 pre-check on la10_p1 (113.5 / 104.0 dB), the PI models on 8 layers; 11.15.8: the pod RC2.1
  reruns.
- **Next, on Tuesday:**
  1. **The ECP5's release set** when Layout agent 10 posts the final routed board (the coordinator sends word):
     `build/s4/runs/s4_release.sh SOURCE.kicad_pcb TAG`, then `setsid build/s4/runs/s4_queue.sh TAG` (11.15.7 has the
     analysis commands), plus measure_launch.py and the J1003 / J1402 MMCX re-solves on the measured geometry, and
     lane 1's P30 field maps if it comes within 5 dB of 95.
  2. **Layout agent 10's 2D request (18:35):** the 0.12/0.15 pair on In2 across a slot bridge (In1 the only plane,
     In3-In6 and B cut): its Zdiff and the leg width and gap for 100 ohm. Not started (a permission for new work was
     refused at the pause). The method: a kind ("In2.Cu", ["In1.Cu"], span In1-B, mask on) in lines.KINDS, cases w
     0.10-0.28 x g 0.15/0.20 x no fill / fill 0.20, `lines.py run --stack JLC08161H-7628` (single-threaded, minutes).
  3. **The P29 pre-check on Layout agent 9's A/B board** (ab8s1): queued in build/s4/runs/vias.q as p29_ab8_L1c and
     p29_ab8_L0b, not running (the queues' .stop files hold them). Remove vias.stop / launch.stop and restart the
     runners to resume it, or drop it for the final board's P29. s4_p29_finish.sh logs it when it lands (its process
     is stopped with the rest; restart it with the queue).
- **Where everything is:** the ECP5's build/s4/ (boards/ frozen copies, runs/ the scripts, logs and PID files,
  la10p1/ and pi/ the PI runs, circ/ the circuit tests); the pod's build/s4/ (rc21/, rc2ref/, runs/ the pod wrappers);
  em_lib's data/*JLC08161H-7628* (lines, vias, launches; Touchstone in data/touchstone/JLC08161H-7628/ and
  data/launch_sma/JLC08161H-7628/); the ECP5's sim/em_region/out/e8p1L0_p3, e8p1L1_p3 (the pre-check); the pod's
  sim/em_region/out/gnss1L1rc21_p9, gnss1_rc21_p5/_p6.
- **The regression** (rerun before every shared push): the ECP5's build/s4/regress/regress.py (constants, the 3D
  models' XML, the region models' XML on the pod's RC2) on a mirror of the pod carrying the new code, against the
  15:10 baseline kept beside it (base_pod/, base_pod_rg/); cmpconst.py compares the constants, circ.sh the circuit
  tools. The mirror itself was in the session scratchpad: rebuild it from the pod (sim, tools, gen, build/*.json).

## 11.16 Simulation agent S5 (2026-12-01, from 16:40): the bridge pair, the pod's MMCX jacks, the heater loops in SPICE, B5, P30 from the sampler's outputs

S5 took over from S4 after the pause. The coordinator's list changed during the day; this section is in the order
the results matter. Working files: the ECP5's build/s5/ and the pod's build/s5/.

### 11.16.1 The In2 pair across a cold-slot bridge on eight layers (lines.py kinds pair_In2_bridge*, In5_bridge, pair_In5_bridge; build/s5/bridge_report.py, build/s5/bridge_pair.json)

A bridge's rule area has no fill on F, In2-In6 or B (gen/routes.BRIDGE_LAYERS), 9 mm long: the 3 mm slot and 3 mm
either side. In1 is whole. So an In2 pair crossing it is a buried pair under In1 alone (0.2 mm core above; 1.03 mm of
laminate, B's mask and air below). 85 new 2D solves (xsec.py, as built), at 1 GHz:

| legs, mm | 0.10 | 0.12 | 0.13 | 0.14 | 0.15 | 0.17 | 0.20 | 0.24 | 0.28 | 100 ohm at |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| gap 0.15, no In2 copper beside | 112.4 | **105.9** | 103.1 | **100.5** | 98.1 | 93.8 | 88.2 | 82.1 | 76.9 | 0.142 mm |
| gap 0.15, In2 copper 0.20 off | 110.0 | 103.5 | 100.7 | 98.2 | 95.8 | 91.5 | 86.1 | 80.1 | 75.1 | 0.133 mm |
| gap 0.20, no In2 copper beside | 120.5 | 113.3 | 110.2 | 107.4 | 104.7 | **99.9** | 93.8 | 87.0 | 81.4 | 0.170 mm |
| gap 0.20, In2 copper 0.20 off | 117.5 | 110.5 | 107.4 | 104.6 | 102.0 | 97.3 | 91.3 | 84.7 | 79.2 | 0.158 mm |

- **The pair as laid (0.12/0.15) is 105.9 ohm on a bridge**, against 101.1 ohm as a stripline (100.1 with the fill
  0.20 mm off): +4.7 %, inside S1's 100 ohm +-10 %. At 5 GHz it is 106.4 ohm; its loss is 0.037 dB/mm there.
- **For 100 ohm:** 0.14/0.15 (100.5 ohm) or 0.17/0.20 (99.9). The gap alone also does it: 0.12 mm legs at 0.125 mm are
  101.1 ohm (at 0.10 mm, 95.3).
- **A crossing left at 0.12/0.15** between striplines reflects -26.7 dB to 2.5 GHz and -25.2 dB to 5 GHz over the whole
  9 mm; over 3 mm, -34.8 and -29.3 dB. Re-sized to 0.14/0.15 over 9 mm: -49 and -47 dB. **So no width step is
  needed; one is free to take.**
- **Why so little, when a single 0.17 mm line goes from 51 to 63 ohm there** (11.15.2): the odd mode's field ends on
  the other leg, 0.15 mm away, as much as on In3, 0.21 mm away. The common mode has no such partner: Zeven/2 goes
  from 34.0 to 44.8 ohm.
- **Sensitivities:** a supply run left on In4 under the crossing, 105.0 ohm; the core's er 4.16 / 4.56, 107.2 /
  104.7 ohm.
- **In5 must not cross a bridge:** with In4 and In6 cut its pair is 114.6 ohm (108.1 with In5 copper 0.20 off) and a
  0.17 mm line 106 ohm (0.28 mm: 93 ohm). In1, 0.83 mm up, is the only plane.
- **Checked independently:** a finite-difference solve of the same two cross-sections (build/s5/fd_check.py, 5 um
  grid, rectangular copper) gives the bridge-to-stripline ratio 1.049 for 0.12/0.15 and 1.080 for 0.20/0.15; the
  library gives 1.047 and 1.087.

### 11.16.2 The P29 pre-check on la10_k2 s2: started, then dropped

Both lanes ran from 16:47 (gnss_e5x and gnss1_e5x on build/s5/boards/la10k2s2.kicad_pcb, md5 5f4f3bdcd5ff, the
corrected model). At 17:50 the coordinator dropped it: the board is superseded and both TX lanes are to be re-planned
over the lane bridges. The runs were stopped at step 9,080 of the first excitation and their scratch deleted; nothing
was analysed. S4's queued ab8s1 jobs (11.15.9 item 3) were never restarted. The final board's P29 is in the release set.

### 11.16.3 The pod's BWMMCX-KE test jacks on six layers, as laid on RC2.1 (launch_sma presets pod_mmcx_*; the pod's build/s5/mmcx/analyse_mmcx.py, mmcx_rc21.json)

The pod has ten MMCX jacks: five through-hole BWMMCX-KE (J202/J302 FF, J203/J303 POST, J404 TRIG OUT) and five
surface-mount Samtec MMCX-J-P-H-ST-SM1 on B.Cu (J102-J104, J702, J802). Measured off RC2.1: each BWMMCX-KE pin has its
1.52 mm pad on all six layers, every plane and pour 0.96 mm from its centre (0.20 mm off the pad; the ECP5's first
8-layer jacks had 0.10 mm on eight layers), no fence and no other via within 3 mm. J404's line is 0.20/0.20 mm on F,
with no In3 or In4 copper at the cold end. J203's branch arrives on In3 (0.15 mm), so launch_sma gained a line on an
inner layer (`line_layer`).

| run | what | C at the pin (the C-L-C fit) | S11 to 0.35 / 1 / 1.875 / 2.5 GHz, dB |
|---|---|---|---|
| `pod_mmcx_trig_c` | J404 (TRIG OUT, a direct port), as laid | 1.33 pF | -25.2 / -16.0 / -10.7 / -8.3 |
| `pod_mmcx_post_c` | J203 (POST A, the 1 k pick-off), as laid, fed on In3 | 1.07 pF | -25.4 / -16.1 / -10.9 / -8.6 |
| for scale: the ECP5's `e8_mmcx_r_c` (11.15.3) | eight layers, planes 0.10 mm off | 2.7 pF | -5.8 to 1.875 |

- **The direct port passes as laid.** TRIG OUT is a 3.3 V CMOS edge of about 1 ns through 68 ohm: -25 dB over its
  band, and -10.7 dB even to 1.875 GHz, where the ECP5's direct ports are held to -10 dB.
- **The pick-off** (S1b's fp_taps_fixed.s4p with the detector port open, as S4's taps_mmcx8.py; port 3 loaded by
  the branch as laid, 0.98 mm of F, an F-In3 via and 13.97 mm of In3, into the jack):

  | load behind the 1 k | main line's IL, 10 MHz-1.875 GHz | RL |
  |---|---|---|
  | J203 as laid, jack open (flight) | **0.357 dB** (0.007 over 0.35) | 22.6 dB |
  | J203 as laid, jack in 50 ohm (bench) | **0.345 dB** | 22.7 dB |
  | an ideal open / 50 ohm / a short at R140's far pad | 0.295 / 0.347 / 0.357 dB | 22.2-22.7 dB |

  - No jack can leave the 0.295-0.357 dB range: the 1 k and the two resistors' lands set it, and at 1.875 GHz the
    14 mm branch turns an open jack's capacitance into a near short. The 0.007 dB excess is that limit, not this jack.
  - **A void cannot help a pick-off.** The spec's 0.35 dB sits 0.007 dB under the worst any load can give; it wants
    restating as "at most 0.36 dB", or as the range above.
- **A void on J404** (1.6 mm on In1, In2 and B, the F pour 1.2 mm off) lowers the pin to 1.02 pF and buys 2.7 dB
  of return loss, which TRIG OUT does not need (11.16.8).
- **Not solved:** the five surface-mount jacks. Their 1.2 mm pad over In4 is about 0.3 pF by the parallel-plate
  estimate; they are 1 k pick-offs but for J104 (REFCLK, an LVDS edge).

### 11.16.4 The heater loops in ngspice (sim/spice/; the ECP5's docs/THERMAL.md 11.4 and the pod's THERMAL.md section 11 have the tables)

- **How it runs:** no ngspice binary is on bell, so sim/spice/ngspice_lib.py drives KiCad 10's libngspice (45.2) with
  PSpice compatibility on and the XSPICE code models loaded. The decks are heater_loop_ecp5.cir and
  heater_loop_pod.cir; heater_loop_spice.py runs them and prints each point beside the hand-built nodal model.
- **Models:** TI's own op-amp model (TLV9062 PSpice rev E, fetched by part number). The BSP295 and BCP56 are data-sheet
  stand-ins (standin_models.lib), because Nexperia's server refuses automated clients and Infineon's page gave no
  link; both are in each repo's docs/TO_FETCH.md, and each deck has the line to change.
- **Two things the macromodel needs:** an operating point reached by continuation (a DC sweep of the set point from
  10 mA, then every node as the .nodeset: a plain .op fails at most set points), and its open-loop gain taken with
  the signal on the inverting input (driven on the other input, its common-mode gain comes too: 83 deg as a follower
  instead of 72.5).
- **Result:** phase margin 70.7-76.3 deg (ECP5, 24 points) and 53.6-79.3 deg (pod, 14 points), against the nodal
  model's 62.8-68.9 and 48.4-75.3 at the same device points. The difference is the op-amp alone; with TI's gain and
  output impedance in the nodal model the two agree to 0.4 deg. No peaking and no overshoot anywhere.
- **Two disagreements, both at full scale on a low supply:** the ECP5's MOSFET is in its linear region there (the
  loop slows to 7-20 kHz and the highest-threshold part needs 4.49 V of gate drive at 4.75 V, not 3.79 V), and the
  pod's BCP56 is left 0.35 V of VCE at 4.75 V, which the stand-in cannot judge.

### 11.16.5 Strategy review B's finding B5: pair copper with no plane next to it (tools/pair_planes.py; the pod's build/s5/b5/)

The review measured that the pod's In3 and In4 ground fills stop short of the connector end (In3 at board y 27, In4
at y 35), and estimated 115-140 ohm for the pairs on B.Cu there. S5's scan agrees with the geometry and not with the
impedance.

- **The scan** (`tools/pair_planes.py BOARD [--name ...] [--gate] [--patch ...] [--solve CLASSES.json]`, shared): each
  leg of each pair in pair_skew's list is sampled every 0.25 mm; at each sample the copper layer above and below is
  tested for fill under the track and 0.30 mm beyond its edges. Stretches are "none" (no plane on either neighbour),
  "one-sided" or "edge", and each gets a cross-section class (its layer, the nearest filled layer above and below,
  its own layer's fill).
  - Pod RC2.1: **6 of 23 pairs** have a stretch of 1 mm or more with no plane next to it: RX0 (B 8.4 mm, In3
    11.4 mm), RX1 (B 13.7 mm), REFCLK (B 7.1 mm), P2C_CLK (B 6.7, In3 5.6), TX0 (In3 8.3), TX1 (In3 6.5).
  - ECP5 la10_k2 s2: 4 of 31, each under 1.6 mm; its bridge crossings show as 20 mm of In2 one-sided.
- **The classes, field-solved** (0.20/0.15 mm legs unless noted; the pod's build/s5/b5/pair_classes_rc21.json):

  | cross-section | on RC2.1 | Zdiff | Zcomm | one leg alone |
  |---|---|---|---|---|
  | B over In4, fill 0.25 off (what the models assumed, and what a patch restores) | | 97.1 ohm | 38 ohm | 62 ohm |
  | B, In2 0.84 mm up, B fill 0.25 off | RX0, RX1, REFCLK: 19.7 mm | **106.0** | 60 | 81 |
  | B, In1 1.26 mm up, no B fill | RX1 over the bridge: 6.5 mm | **113.0** | 93 | 124 |
  | the same, 0.15 mm legs | P2C_CLK: 6.7 mm | 120.7 | 100 | 132 |
  | In3 between In2's fill and In4 (assumed) | | 87.0 | 31 | 54 |
  | In3, In1 0.62 mm up, nothing else | TX0, TX1, RX0 at the bridges: 23 mm | 94.1-98.8 | 50-65 | 69-91 |
  | In3 under In2's fill, no In4 | TX0's 36 mm, TX1, the clocks | 87.2-88.6 | 33-37 | 56-60 |
  | In2 under In1, In3's fill cut | the TX clocks' 6.5-7.4 mm, REFCLK | 92.8-96.5 | 42-53 | 63-78 |

  A tightly coupled pair barely needs its plane, as on the ECP5's bridges (11.16.1). The common mode and a single
  leg do.
- **The eye and clock models with every such stretch at its own solve** (`--planes CLASSES.json` on serdes_eye and
  clock_paths; a pair's legs where they part are taken as single legs; `--plane-patch` adds fill first):

  | path, worst case: height / margin / width margin | as modelled before | as laid | with an In4 patch, board x 30-50, y 0-24 |
  |---|---|---|---|
  | RX0 from loopback 0 | 184.9 mV / 1.8 dB / 61.7 ps | 187.1 / 1.9 / 53.3 | 190.4 / 2.1 / 53.3 |
  | RX1 from loopback 1 | 205.7 / 2.7 / 78.3 | 205.2 / 2.7 / 70.0 | 207.2 / 2.8 / 78.3 |
  | RX0 from sampler 0 | 302.8 / 6.1 / 128.3 | 296.8 / 5.9 / 128.3 | 306.3 / 6.2 / 128.3 |
  | RX1 from sampler 1 | 311.7 / 6.4 / 120.0 | 309.1 / 6.3 / 128.3 | 309.2 / 6.3 / 128.3 |
  | TX0 / TX1 at the flip-flops' D | 11.3 / 11.1 dB | 11.3 / 11.2 dB | 11.3 / 11.2 dB |
  | TX clock, lanes 0 / 1 (typical, differential) | 1006 / 896 mV p-p | 971 / 860 | 971 / 860 |

  - **No eye moves by more than 0.2 dB as laid.** (The width margins move in 8.3 ps steps, the eye's time grid.)
  - **The patch** restores 97 ohm on the B stretches under it and the common-mode impedance (60 to 38 ohm), and adds
    0.2 dB to RX0's loopback eye. It does not reach RX1's bridge crossing (board y 23.5-28), which stays 113 ohm.
  - On a real cut across the corridor at board y 14 (the pod's build/s5/b5/corridor_xtalk.py: RX0 and RX1's four legs
    as signals, everything else on the cut at ground), RX0-to-RX1 differential coupling is -64 dB near-end as laid
    and -72 dB with the patch; common-mode to common-mode, -46 and -52 dB.
- **For RC3:** the patch costs nothing and tidies the return path; it is not an eye-margin fix.

### 11.16.6 P30 from the sampler's outputs (strategy review A, finding A6): the limit, and the runs

- **Why the node matters:** P30 closes the loop at the sampler's D. Its Q and Q-bar carry the L1 band too, as a
  hard-limited copy: 400 mV of swing, 8/pi^2 of it in the fundamental zone, less the NRZ droop at 1.575 GHz
  (sinc(0.42), 2.7 dB): about -4.6 dBm a leg in band, 5 dB above D's -9.8 dBm. The two legs together are 3 dB more:
  FRONTEND.md 3.4's 8 dB is the pair's power. No EM port had sat on it.
- **The limit (the coordinator, 2026-12-01, from S5's derivation):** a limiter's output level is fixed, so the
  requirement follows the noise at the chain's input, not the chain's gain:
  isolation >= (Q's in-band power) - (input noise power) + margin.
  - With the 28 dB antenna powered the input noise is -72.3 dBm: 67-70 dB to break even, **85 dB** with 15 dB of margin.
    That is the review's 62.5 + 8 + 15.
  - With the input terminated or the antenna unpowered the noise is the chain's own, about -95 dBm: break-even is
    90-93 dB. On P30's own basis (73 dB, no pad) the sum is 96 dB.
  - **Judged in three bands: at least 95 dB passes in every state; 85-95 dB passes with the antenna powered, and the
    chain would regenerate its own bit stream with no antenna (a bring-up note); under 85 dB fails.**
  - At 15 dB of margin the leak is a copy of the received signal at -15 dB with a fixed delay. It is inside the heated
    zone, so it calibrates out (about 0.5 ps/K by the SAWs' delay tempco); FRONTEND.md 3.4's -30 dB is for the copy
    that goes through the air.
- **The model** (strip_iso gnss / gnss1 with `--ports U?10.11 U?10.10 U?11.4 U?11.3 --terms U?11.15 U?11.14`, the
  corrected model, the L1 pulse): excitations 11 and 12 drive Q and Q-bar at the sampler's pins, through C?30/C?31
  (shorts) to the mux's inputs, ended there in 50 ohm; 13 and 14 drive the RX pair at the mux's outputs, which runs
  out of the window toward J1 and into the absorber. The mux is not a through path in the model (a strip between its
  pads would cross its ground pad), so a lane's figure adds the two parts' couplings in magnitude.
  - The lane windows hold all of Q and Q-bar (2-4 mm on F) and 31 of RX0's 55 mm (30 mm of it on In3) and 41 of
    RX1's 62 mm (30 mm on B.Cu). The last 20-24 mm of each, north of board y 27 to J1, is outside.
  - Reported: each leg, the true differential coupling |S_P - S_N| / sqrt 2, and the P29-style bound (the worse leg
    + 6 dB) (the pod's build/s5/p30q/analyse_p30q.py).
- **The seamed can** (`--seam`: p30_diag.seam_cans on any board): lane 0, excitation 9, against RC2's 106.1 dB with
  PEC cans (lane 0's window is the same copper on RC2.1) and the 85 dB seamed limit.
- Results: 11.16.8.

### 11.16.7 Shared code changed by S5 (each pushed with parity_check; the pod's existing outputs checked unchanged)

- **sim/em_lib/lines.py:** the bridge kinds and cases (eight layers only; 262 entries). **launch_sma.py:** the
  pod_mmcx_* presets and `line_layer`. Regression on a pod mirror (S4's regress.py): no existing constant differs and
  all eight geometry XMLs are identical; five eight-layer presets' XML identical before and after.
- **sim/pair_skew.py:** the default board is hardware/<repo>.kicad_pcb, not build/tx_path_12g_board.kicad_pcb (a copy
  from 2026-11-25 on the pod, absent on the ECP5); clock_paths, serdes_eye, gnss_chain and p28_options take theirs from
  it. With --board its output is byte-identical. Also the `ANNOTATE` hook. (On top of Layout agent 11's lane-match row.)
- **sim/clock_paths.py, serdes_eye.py:** `--planes`, `--plane-patch` (off by default: RC2.1's results identical to
  S4's). **sim/em_region/strip_iso.py:** `--ports`, `--terms`, `--seam` (the pod's models; model.xml identical
  without them).
- **New:** tools/pair_planes.py; sim/spice/ (ngspice_lib.py, heater_loop_spice.py, two decks, standin_models.lib).
- strip_iso.py, bank_leak.py, region_guard.py and tx_path_12g.py still default to build/tx_path_12g_board.kicad_pcb;
  every EM run names its board.
- **bell's load:** from 17:50 S5 runs at most 10 threads at nice 15 whatever the load (the coordinator), in place of
  nice 10 and the load-30 hold. Before that, S5's jobs were stopped several times for the load (two 33-thread xz
  runs at 16:58, then the layout campaigns): build/s5/runs/s5_hold.log.

### 11.16.8 Later results, and S5's state at hand-back (2026-12-01, about 18:50)

- **The void on J404** (`pod_mmcx_trig_v16_c`: 1.6 mm on In1, In2 and B, the F pour 1.2 mm off): 1.02 pF at the pin
  against 1.33 pF, and S11 -27.9 / -19.0 / -13.5 / -11.0 dB to 0.35 / 1 / 1.875 / 2.5 GHz against -25.2 / -16.0 /
  -10.7 / -8.3 dB. It buys 2.7 dB that TRIG OUT's 1 ns edge does not need. **No MMCX void on the pod.**
- **Four figures two documents gave differently, settled** (the coordinator adopted them; Pod agent 8 corrected the
  documents):
  - the TX eye's window as laid is 63.3 ps (+-32 ps) worst case and 71.7 ps typical (serdes_eye.py:330-331 on
    RC2.1); PLAN's 86 ps was a 0.66 UI eye measured through 1 m of cable (budget.py:293-296). With typical setup and
    hold the same eye leaves 118-127 ps. THERMAL 8.2's P3, a third of the half-window, is 10.6 ps;
  - the GNSS chain is 62.5 dB as built (the 10 dB pad is fitted: 95.3 / 75 / 95.3 ohm, 10.3 dB). P30's 95 dB stays
    as the test limit: 32.5 dB over the built chain. Margins over 62.5 dB: pod RC2.1 43.6 dB (lane 0) and 52.1 dB
    (lane 1); ECP5 la10_p1 51.0 and 41.5 dB;
  - the sampler's output is 8 dB above D for the pair and 5 dB for one leg;
  - the GTP's REFCLK needs 350 mV (DS187 Table 86), and has 1.8-2.3 dB at the buffer's minimum VOD (11.14.19's
    corrected table).
- **Bring-up:** the pod's docs/BRINGUP.md steps 5.21-5.22 (the pairs with no plane) and 6.13-6.15 (the echo in the
  bit stream's autocorrelation as the measure of both isolations) are S5's; fifteen more pass numbers went to Pod
  agent 8 with their derivations (row D's duty-cycle limit is 0.38 ps: jacobs_requirements.duty_cycle on D_3g75.txt
  over 300-1500 MHz).
- **Running when S5 handed back, unattended** (the ECP5's build/s5/runs/: queues qc and qd, PID files, logs; at most
  9 threads at nice 15):
  - `p30q_rc21_L0`, `p30q_rc21_L1`: P30 from the sampler's outputs on RC2.1, excitations 13, 14 (the RX pair), then
    11, 12 (Q, Q-bar), each lane. **They are slow:** at 18:45 lane 1's first excitation was at step 15,965 and
    -25 dB of its -60 dB (the D runs ended at 9,000-23,000 steps), about 2 h an excitation at 0.23 s a step, so
    roughly 8 h a lane.
  - `p30_rc21_seam`: the seamed cans on lane 0 from D, after lane 1.
  - `refit_rc21`: rows A and B refitted through RC2.1's copper (sim/as_laid_fit.py), then as_laid_rows.
  - **build/s5/runs/s5_finish.sh** copies each result into the pod as it lands (sim/em_region/out/gnssQrc21_p*.npz,
    gnss1Qrc21_p*.npz, gnssL1rc21seam_p9.npz; build/s5/as_laid_fit_rc21.json) and reruns the pod's
    build/s5/p30q/analyse_p30q.py into **build/s5/p30q/p30_outputs_rc21.json / .txt** (each pair's legs, its true
    differential coupling and the worse-leg + 6 dB bound, each lane's sum, the three bands' verdict; the seam's cost
    against 106.1 dB). When everything has ended it stops the queue runners and writes build/s5/runs/s5_finish.done.
  - To stop them early: `touch qc.stop qd.stop`, then `kill -- -$(cat NAME.pid)` for each of p30q_rc21_L0,
    p30q_rc21_L1, refit_rc21 (process groups), and `kill $(cat s5_finish.fpid)`.
  - **Read the refit thus:** as_laid_fit_rc21.log prints each value "before->after"; a value that changes is a BOM
    change for the release (Pod agent 8).
- **Not done:** the ECP5's P30 from the outputs and its REFCLK level as routed (both wait for Layout agent 11's next
  board; REFCLK and REFCLK1 are open at U104 on la10_k2 s2 and la10_p1); the ECP5's release set; the five
  surface-mount MMCX jacks; the heater loops on the vendors' pass-device models (docs/TO_FETCH.md).
- **The mirror** the pod's reruns used is in the session scratchpad (s5/DroneChirp-TXR, the pod's sim/, tools/ and gen/
  as of 16:53 with S5's edits): a reboot loses it; rebuild it as 11.15.9 says.

## 11.17 Simulation agent S6 (2026-12-01, from 18:48): the heater groups at the low supply corner, S5's queue, RC3 and the ECP5

S6 took over from S5 at 18:47. S5's unattended queue (11.16.8) runs on; its results are judged in 11.17.2 as they land.

### 11.17.1 What each heater group delivers at the low supply corner (sim/spice/heater_headroom.py; the pod's build/s6/heater/)

The question (the coordinator, for RC3's netlist): with the BSP295 and the TLV9064 on the heaters' own 5 V on both
boards, the maximum current and power a group delivers at the supply's low corner, the worst threshold, the FET at
-20 C (a cold start) and in regulation, and the op-amp's real swing.

- **Method.** Each board's heater network in ngspice (libngspice, as 11.16.4) with every group at full command at
  once and its loop saturated: the supply's low corner, the chain to the strings' top carrying all the groups'
  current, each string at +1 % and its temperature (200 ppm/K), each sense at +1 %, the gate at the op-amp's supply
  node less 20 mV (TLV9064: 20 mV from the rail into 10 k; a gate is no DC load). A second solve with the gate at
  20 V gives the headroom limit alone. The delivered current is the least of the loop's limit, the design current
  and the set point's ceiling (below); P_zone = V(string top) x I (string, sense and FET are all in the zone).
- **The FET.** No vendor BSP295 model can be had (docs/TO_FETCH.md: Infineon answers curl with an empty HTTP 202; the
  Wayback Machine's index has Infineon's 240-800 V OptiMOS small-signal models but no SIPMOS 60 V file). Schematic
  agent 2's VDMOS fit to the data sheet's typical curves (the ECP5's build/sa2_item6/) is used, and **its worst part is
  pinned to both table maxima at 25 C:** VGS(th) 1.80 V at 400 uA (a Vto shift of 0.633 V) and RDS(on) 0.50 ohm at
  4.5 V, 1.8 A (0.493 in ngspice); then the data sheet's RDS(on)(T) (0.78 at -40 C, 1.42 at 100 C) and -3.45 mV/K.
  At 1.8 A and VDS 24 V it needs 3.61 V against the plateau's 3.8 V maximum. The typical part reads 1.17 V at 400 uA
  and 0.39 ohm. The candidate BUK98150-55A/CUF (C458219) is built the same way (2.0 V at 1 mA, 0.161 ohm at 4.5 V),
  and Nexperia's own model of it (typical) agrees with its typical stand-in to 2 mA.
- **The op-amp's swing.** TI's TLV9062 model stops 51 mV under its rail with no load (4.449 V at 4.50 V), more than
  the data sheet's 20 mV bound. With 51 mV every current below moves by 2 mA or less (build/s6/heater/voh051).
- **The supplies, each number's source:**
  - ECP5: +5V_HEAT_BUCK's minimum 4.872 V, U1311 and R1344 105 mohm (Schematic agent 2's 4.67 V at 1.93 A), then the
    trunk copper to the worst string, 77.5 mV at 2.0 A on the last routed board (build/pi/dc_ecp5_pwr7.json, R522):
    39 mohm. String top 4.58-4.59 V.
  - Pod RC3: SYZYGY's 5 V at J1.2 at -10 % (4.50 V), F401 at R1max 0.080 ohm (ASMD1206-200 data sheet; sim/pi lumps
    0.1), R497 20 mohm, RC2.1's copper to the worst string, 58.9 mV at 1.6 A (build/pi/dc_pod_fix21.log): 37 mohm.
    String top 4.30-4.31 V. The 3.3 V group from J1.40 at -5 % (3.135 V) through 25 mohm of its own path (not laid
    yet), T1's example string 5 x 0.56 ohm with a 0.5 ohm sense: string top 3.12 V. U501 on the pod's +5V.
  - The set point's ceiling: each loop's full scale is its ladder's share of the 74LVC1G08's high level, i.e. of
    +3V3. Drawn for the design current at 3.3 V, it caps the command at design x VDDA / 3.3: on the pod +3V3 is
    3.135 V less FB401 (25 mohm) and R498 (50 mohm) at 0.72 A, about 3.08 V (93 %); on the ECP5 3.24 V is taken
    (2 % low, 98 %).

| board, group | FET | cold start (-20 C): A, W zone | in regulation (FET 100 / 125 C, strings 100 C): A, W zone | headroom alone (gate 20 V), A |
|---|---|---|---|---|
| ECP5, each of 4 (0.50 A, 2.5 W at 5.0 V) | BSP295 typ / worst | 0.516 / 0.511 (loop limit) | 0.496-0.494 / **0.491-0.488** | 0.510-0.527 |
| | BUK98150 worst | 0.528 | 0.513-0.511 | 0.514-0.530 |
| | as planned (BSP295, ladder drawn) | **0.491, 2.25** (set point) | **0.488-0.491, 2.24-2.25** | |
| | BUK98150, full scale raised | 0.500, 2.29 | 0.500, 2.29 | |
| Pod, each of 3 on 5 V (0.50 A, 2.5 W) | BSP295 typ / worst | 0.483 / **0.477** | 0.465-0.463 / **0.458-0.456** | 0.479-0.496 |
| | BUK98150 worst | 0.496 | 0.481-0.480 | 0.483-0.498 |
| | BSP295, 0.5 ohm sense | 0.512 / 0.507 | 0.492 / 0.486 | 0.508-0.525 |
| | as planned (BSP295, 1 ohm, ladder drawn) | **0.467, 2.01** (set point) | **0.456-0.465, 1.97-2.00** (loop) | |
| | BUK98150, 0.5 ohm, full scale raised | 0.500, 2.15 | 0.500, 2.15 | |
| Pod, the 3.3 V group (0.75 A, 2.48 W at 3.3 V) | BSP295 typ / worst | 0.843 / 0.816 | 0.788-0.779 / 0.759-**0.750** | 0.851-0.900 |
| | BUK98150 worst | 0.900 | 0.862-0.857 | 0.871-0.912 |
| | as planned (ladder drawn) | **0.700, 2.18** (set point) | **0.700, 2.18** | |
| | full scale raised | 0.750, 2.34 | 0.750, 2.34 | |

- **Gate drive is not the limit on either board; headroom is.** The worst BSP295 sees VGS 3.8 V (pod) and 4.0-4.1 V
  (ECP5) and runs in its linear region; the gate at 20 V adds at most 0.02 A. S5's 4.49 V (11.16.4) was its first
  stand-in's (SA2 corrected it, THERMAL 11.4); near the headroom limit a "gate needed" figure is ill-conditioned, so
  this section gives currents instead.
- **The pod's three 5 V groups cannot reach 0.50 A at SYZYGY's floor with any FET:** 0.50 A through 7.5 + 1 ohm needs
  4.25-4.35 V and the string top is 4.30 V. The BSP295 gives 0.456-0.483 A (3-9 % short), the BUK98150 0.480-0.497 A.
  A 0.5 ohm sense frees 0.25 V: with the BUK98150, 0.500 A at every corner. At SYZYGY -5 % (4.75 V) the BSP295 gives
  0.486-0.500 A. F401 at sim/pi's 0.1 ohm costs 3 mA more. Even at 0.50 A the zone gets only 0.50 x 4.30 = 2.15 W:
  2.5 W is a 5.0 V figure.
- **The pod's 3.3 V group reaches 0.75 A everywhere** (worst part at 125 C: 0.750 A, no margin; with 50 mohm of path,
  0.755 A at 100 C), but the drawn ladder caps it at 0.700 A.
- **The ECP5 is short only hot with a worst BSP295 (1.9-2.3 %)**, and by 1.8 % at its set point's ceiling.
- **The firmware's heater-fault check** (40 mA + 10 % for 3 s) does not trip at the corner on either board: on the
  pod the command is clipped at fs x v5; on the ECP5 it is 535 mA at 4.67 V against 488-500 mA delivered.
- **Proposed (to Schematic agents 3 and 4, T2 and FG2, 2026-12-01 19:05; all three adopted by the coordinator at
  19:20 on 11.17.3's two checks, which pass; (3) taken as design x 3.3/3.0 on both boards):** (1) BUK98150-55A/CUF on both boards (the
  same SOT-223 pads; a third of the on-resistance; Rth(j-sp) 15 K/W max against 25, about 9-10 C less at the I*
  point); (2) the pod's three 5 V groups on a 0.5 ohm sense (0.125 W at 0.5 A: N11's larger package not needed for
  them); (3) each ladder's full scale at the design current with +3V3 at 3.0 V (pod) or 3.23 V (ECP5): bottom resistor
  3.09 k (0.5 ohm sense), 6.81 k (1 ohm) or 4.87 k (the 3.3 V group) on the pod, 6.19 k on the ECP5. Moving the
  op-amp's supply does not help (headroom). With all three the pod's zone gets 3 x 2.15 + 2.34 = 8.79 W at the corner
  (8.09-8.21 W as planned; 9.98 W at nominal supply), the ECP5's 4 x 2.29 = 9.16 W (its firmware cap is 9 W).
- **Bring-up:** SYZYGY's -10 % is a floor, not the Brain-1's figure. Port B's 5 V at J1.2 with the heaters at 1.84 A
  replaces the 4.50 V here.
- **Rerun:** `~/.local/micromamba/envs/em/bin/python sim/spice/heater_headroom.py [--quick] --out DIR [--set
  pod_5v_sense=0.5 pod_f401=0.10 pod_33path=0.05 pod_v5=4.75 voh_loss=0.051 ...]`; outputs heater_headroom.json/.txt.
  When Infineon's model arrives, its subcircuit goes in like the BUK98150's (VENDOR in the script).

### 11.17.3 The BUK98150-55A/CUF: linear-mode SOA, ZTC, and the loops' phase margin (sim/spice/heater_pm.py; the pod's build/s6/heater/pm/)

The coordinator's two conditions for adopting it (19:20). Data sheet: the ECP5's datasheets/BUK98150-55A_Nexperia_2014-03-19.pdf.

- **The worst linear points** (I* = V / 2R at the high supply): ECP5 0.324 A, VDS 2.75 V, 0.89 W (5.5 V, 7.5 + 1 ohm);
  pod 5 V groups 0.344 A, 2.75 V, 0.95 W (7.5 + 0.5 ohm: the halved sense raises it from 0.89 W); pod 3.3 V group 0.525 A,
  1.73 V, 0.91 W (3.465 V, 2.8 + 0.5 ohm). Every full-scale point (0.50-0.83 A, VDS 0.1-1.1 V, at most 0.6 W) is below
  these.
- **DC SOA (Fig. 3, Fig. 1):** the DC line is a constant 8 W at Tsp 25 C (1.5 V, 5.3 A to 55 V, 0.145 A), derated
  linearly to zero at Tsp 150 C (15.6 K/W, matching Rth(j-sp) 15 K/W max). So inside the derated DC SOA is the same
  condition as Tj <= 150 C: Tsp <= 150 - 15.6 P*, 135-136 C here. At the hot cases' solder points from T1's plate
  figures (ECP5 89.5 C plate + 0.89 W x 15.9 K/W = 104 C; pod about 94 C + 0.95 W x 17 K/W = 110 C) the derated limit is
  2.96 W and 2.55-2.59 W: 2.7-3.3 x each P* (in current at that VDS: 1.08, 0.93 and 1.50 A against 0.32, 0.34 and
  0.53 A). The Tj gate's fault-bound line (T2's rerun at 15 K/W) is the binding number.
  - **Corrected 2026-12-01 19:40 with T2's rerun** (its plate under the devices in the hot-day bound is 94-110 C, not the
    94 C taken above): pod layout A fault bound 124-140 C, so Tsp up to about 126 C, where the derated DC SOA allows
    1.55 W against 0.945 W: inside by 1.6 x, not 2.7 x. ECP5 pl_t1 fault bound 125.0 C (Tsp about 112 C): 2.4 W against
    0.89 W, 2.7 x. Steady 103-114 C (pod) and 108.6 C (ECP5), under 125 C. Every point is inside, as Tj < 150 C says.
- **The ZTC point:** Fig. 10 (typical, VDS 25 V) has the 25 C and 150 C transfer curves crossing at about 4.2 A, VGS
  3.0 V. The worst points sit 8-13 x below it. There VGS falls about 2.0 mV/K at a constant current (0.24-0.25 V between
  the curves at 0.3-0.5 A), and with gm 2.5-3.3 S, dID/dT at a fixed gate is +5 to +6.5 mA/K (+1.2 to 1.6 %/K).
  - **The die as a whole cannot run away while the loop works:** the loop regulates the source current through the
    sense resistor and eases the gate by about 2 mV/K. With the gate frozen, the electrothermal loop gain
    S = VDS x dID/dT x Rth(junction to plate, about 32 K/W) is 0.48 (5 V groups) and 0.36 (3.3 V group): under 1.
  - **Within the die** (current crowding, the Spirito effect), S with the die's own 15 K/W is 0.23 and 0.17: a 4-6 x
    margin. S scales with VDS and would reach 1 near 12 V at this current; the loops never put more than 2.75 V across
    the FET at I*. At this die size and under 1 W against an 8 W rating, running below ZTC is harmless.
  - Outside the stuck-gate bound: a string bypassed entirely (a short from the supply to a drain pour) puts V x I in
    the FET, 2.75 W at 0.5 A and 5.5 V, past the hot DC SOA; the current check cannot see it (the loop still
    regulates), only THERM_N ends it. Flagged to T2.
- **Phase margin, R_G 220 ohm (need 45 deg).** ngspice: TI's TLV9062 model; the BUK98150 stand-in typical and worst at
  -20, 25 and 100 C, the high capacitance bracket (Cgs 330 pF, Cgd to 560 pF) cold, and Nexperia's own model at 25 C;
  supplies low / nominal / high; 5-6 set points from 10 mA to the raised full scale. Nodal: 4,320-5,184 corners of the
  op-amp (down to a 45 deg follower) and the device.

  | group | ngspice: points, phase margin, gain margin, peaking | nodal minimum at the op-amp's 45 / 55 / 63 deg; peaking |
  |---|---|---|
  | ECP5, 7.5 + 1 ohm | 126 (9 saturated*), **72.4-76.4 deg**, >= 15 dB, <= 1.12 dB | **51.4** / 58.4 / 63.8 deg; 1.64 dB |
  | pod 5 V, 7.5 + 0.5 ohm | 126 (9 saturated*), **72.7-76.6 deg**, >= 15 dB, <= 0.88 dB | **51.7** / 58.7 / 64.2 deg; 1.62 dB |
  | pod 3.3 V, 2.8 + 0.5 ohm, op-amp on +5V | 162, **72.5-76.2 deg**, >= 15 dB, <= 0.06 dB | **49.5** / 56.6 / 62.2 deg; 0.41 dB |

  *Saturated: the low supply at the raised 0.553 A set point, where the group delivers 0.52-0.53 A (above 0.50).
  All pass. The worst peaking is of the order the coordinator accepted for the BSP295 at 220 ohm (1.27 dB).
- **Sent** (19:25) to Schematic agents 3 and 4 (change the parts), T2 (Tj at 15 K/W, the window), FG2 (full-scale
  constants 553 / 831 mA, and a current cap at the design current beside the mW cap: at a low supply mW / V asks for
  more than 0.50 A), and Pod release agent 2 (a bring-up step: Port B's 5 V at J1.2 at 1.84 A, J1.40's 3.3 V).
- Rerun: `~/.local/micromamba/envs/em/bin/python sim/spice/heater_pm.py --groups ecp5_5v,pod_5v,pod_3v3 [--rg 220]
  [--device BUK98150|BSP295] --out DIR` (about 6 min a group, one thread).

### 11.17.4 Job 3: the Q-bar feeds' rail-end bypass (RC3 list N12; the pod's build/s6/job3/qbar_feed.py)

- Each flip-flop output feed as on the board (100 nH; 330 nH || 680 ohm; 10 uH || 680 ohm: L286-L291, R287-R291 and their
  channel-B twins) with a real capacitor at its rail end in place of bias_lb.py's ideal AC ground: C at 0.4-1.2 x
  (DC bias, tolerance), ESL 0.6-1.6 x, ESR 0.01-0.1 ohm, the rail's other decoupling near (0.1 ohm) or absent; worst
  |Z| from the output, 10 MHz-1.5 GHz, over bias_lb's corners of the string.
  - 100 nF, 10 nF or 1 nF: **414 ohm**, unchanged from the ideal rail end. 100 pF alone: 302 ohm at 10 MHz (not an AC
    ground at the low band's bottom).
- **RC3 revision 2 (build/rc3/frozen_hw_rc3_2, Schematic agent 3): C289 and C389, 100 nF 0402 (C1525, as C286/C386),
  +2V5_CML to GND at the L291/L391 ends; DNP spares C218, C219, C318, C319 on +2V5_CML; no part on any intermediate
  node. PASS** (confirmed 19:25 against the frozen netlist).
- Revision 2's changes inside EM boxes (for the planned board's reruns, RC3_PLAN section 5): P30 both lanes (C740/C840
  series blocks to J702/J802; the sampler-bias decoupling C?36-C?39); P27 (C380 at R301); P28 (U712/U812 on +3V3_RF with
  C735/C835). Noted for the planned board: the unfitted links R143/R144 round the LTC6957-1 put output copper beside
  its input; their pads' coupling is to be estimated there.

### 11.17.2 S5's queue (11.16.8): status
- 18:50: p30q_rc21_L0 and _L1 running (each lane's first excitation at -20 to -25 dB of its -60 dB end), the seam
  queued after lane 1, refit_rc21 fitting row A (from 18:57). Results not yet landed.
- 19:13: lane 1's first excitation at -31.6 dB after 1 h 16 min (about 0.2 s a step); row A's fit done (cost 97.4 to
  69.7), row B fitting. The refit is judged when as_laid_fit_rc21.log and the rows rerun are complete.
- **The rows A/B refit, judged (19:36-19:55; the pod's build/s6/refit/: compare.txt, single/score.txt).** S5's fit
  (as_laid_fit on RC2.1's copper: row A cost 97.4 -> 69.7, 8 values; row B 163.7 -> 141.1, 6 values) by 11.9.4's
  yardstick, today's values and the refit's through as_laid_rows --mc 300 (seed 11, EM pads, built line) in S6's copy of
  S5's mirror:
  - **The full refit: not adopted.** Row A pass worst -3.51 -> -2.78 dB, but its 420-3700 MHz stop worst 40.42 ->
    **38.31** (asked 40); row B pass worst -4.65 -> -4.92, 1.3-3.7 GHz stop worst 32.9 -> 30.3. The fit minimises a
    12-board mean; it also moves 11-26's pick C9 back to 6.6 pF.
  - **Each change alone:** one helps both of row A's masks: **L2104/L3104 (lpA L7, the 445 MHz trap with C2104/C3104)
    39 -> 37 nH** (LQW18AN37NG80D, C2050434, same family and footprint): pass worst -3.51 -> -3.08 dB (nominal -2.61 ->
    -2.43), 420-3700 MHz stop worst 40.42 -> 40.81 (nominal 45.44 -> 45.92); rows B-D identical. C9 -> 6.6 pF and C11
    -> 5 pF each put that stop under 40; row B's L2, L4 and L5 deepen its 1.3-3.7 GHz short (L4 by 3.5 dB); C4 costs
    2.4 dB of pass band; the rest are neutral.
  - **Sent (19:55)** to Pod release agent 2 and the coordinator: no change but for the optional L7 pick (recommended if
    the release can take a two-part value change; RC3 inherits it; record it in build/as_laid_fit.json as 11-26's pick
    was, never by copying as_laid_fit_rc21.json over it).

### 11.17.6 Job 6: tools/pair_planes.py folded into tools/launch_check.py (--pair-planes; pushed about 19:31)

- launch_check.py was free by about 19:28 (ECP5 layout agent 12 folded Layout agent 11's --outer-ref and --in2 bridge
  hunks first). S5's pair_planes code now sits in launch_check.py as its own section, unchanged but for main ->
  main_pair_planes, an argparse import, and a fixed description string; sim/em_lib is appended to sys.path (it shadows
  nothing). `tools/launch_check.py --pair-planes [board] [--name] [--json] [--patch ...] [--frame] [--min-mm] [--gate]
  [--all] [--solve ...]` is the new command; tools/pair_planes.py is a shim that re-exports Scan, solve_classes and the
  rest, so `import pair_planes` (sim/clock_paths.py, serdes_eye --planes) and the command line (tools/rules_check.py,
  the ECP5's tools/route_gates.sh) work unchanged.
- **Regression** (build/s6/fold/): on the pod's hardware board and the ECP5's, the old pair_planes, the shim and
  launch_check --pair-planes give byte-identical JSON and text (pod 6 of 23 pairs, ECP5 3 of 31); the import gives the
  same objects; --gate still exits 1 on the pod; launch_check's other modes are untouched (the diff against the
  pre-fold file is the docstring paragraph, the appended section and the dispatch line) and --in2 runs as before.

### 11.17.7 The pod's heater-feed high-side switches (the coordinator, 2026-12-01 19:33): how much on-resistance the groups take

A switch enabled by THERM_N goes in the pod's 5 V heater bus (after F401 and R497: the three 5 V groups' current) and in
group 1's +3V3_HEAT branch. Its part is Schematic agent 3's to send. heater_headroom.py gained pod_sw5 / pod_sw33;
the sweep on the adopted set (BUK98150, 0.5 ohm sense, full scale raised), SYZYGY at its floor (build/s6/heater/sw/):

| switch on-resistance (hot, its maximum) | 0 | 25 mohm | 50 mohm | 75 mohm | 100 mohm | 150 mohm |
|---|---|---|---|---|---|---|
| each 5 V group, worst BUK98150, strings hot (A) | 0.509 | 0.505 | 0.501 | **0.497** | **0.492** | **0.484** |
| the same, cold start (A) | 0.528 | 0.521 | 0.516 | 0.512 | 0.507 | 0.499 |
| zone power a 5 V group at its delivered current (W) | 2.15 | 2.13 | 2.11 | 2.08 | 2.04 | 1.98 |
| group 1 (3.3 V), worst BUK98150, hot (A; design 0.75) | 0.862 | 0.856 | 0.850 | 0.844 | 0.838 | 0.826 |
| group 1's zone power at 0.75 A (W) | 2.34 | 2.32 | 2.31 | 2.29 | 2.28 | 2.25 |

- **The 5 V switch must be 55 mohm or less at its hot maximum** for the 5 V groups to keep 0.50 A at SYZYGY's floor;
  each 25 mohm costs about 0.02 W a group. Group 1 keeps its 0.75 A up to 150 mohm and beyond.

### 11.17.8 rc3_5's Basic-parts questions (the coordinator, 2026-12-01 about 20:05; build/s6/heater/pm/cf_sens.txt)

- **C298, C398, C734, C834** (1 uF on +2V5_CML at the flip-flops' and samplers' pin 12; X7R 6.3 V CL05B105KQ5NQNC) ->
  X5R 25 V CL05A105KA5NQNC (C52923): electrically acceptable (2.5 V is 10 % of its rating against 40 %; +-15 % either
  way inside 85 C; one decoupler of many on the rail). But X5R is rated to 85 C beside the zone's hottest parts (68-78 C
  on a 40 C day at the 70 C set point; 81-85 C in T2's switch-fault case). Recommended: keep X7R (it saves one line).
- **C503, C506, C509, C517** (the heater loops' 1 nF C0G compensation) -> X7R +-10 % (C1523): the cautious nodal phase
  margin at 0.75 / 1.0 / 1.25 nF is 52.0 / 51.4 / 51.0 deg (ECP5), 52.5 / 51.7 / 51.3 (pod 5 V), 50.1 / 49.5 / 49.2
  (pod group 1), all >= 45; peaking up to 2.4 dB at 0.75 x (harmless behind the set point's 10 Hz filter). Acceptable,
  but it saves no line while the RF injection blocks keep the C0G code: no change recommended.

### 11.17.9 Replacing the LTC6957-1 (Last Time Buy): ADCLK905/907/925 or no squarer (the coordinator, 2026-12-01 20:30; compact)

- **REF IN as built** (rc3_5; HARNESS.md; PRIOR_WORK.md): 10 MHz design case (10-200 MHz), -4 to +16 dBm into 50 ohm; a
  6 dB pad (R101 150 shunt, R102 37.4 series, R103 37.4 shunt) and C101 into U101's IN+ (IN- AC-grounded by C102): 0.2-2
  Vpp at the pin, which for a 10 MHz sine is 0.006-0.063 V/ns. **The flight GPSDO is not a sine:** the LBE-1421 gives
  3.3 V CMOS into 50 ohm (about 1.65 Vpp, ns edges), programmable 1 Hz-800 MHz. A slow sine is the lab case (a
  rubidium).
- **The LMX2572** (lmx2572.txt): OSCin 0.3-3.6 V single-ended, 0.15-1 V differential, 5-250 MHz; PLL floor -232 dBc/Hz
  and flicker -123.5 dBc/Hz "measured with a clean OSCin signal with a high slew rate"; 8.1.2 says only that a low slew
  rate can cost spurs and phase noise (no curve). In-band floor at 3.75 GHz from a 10 MHz PFD: -232 + 20 log 375 + 70 =
  **-110.5 dBc/Hz** (ECP5, 5 GHz, N 500: -108 dBc/Hz); from a 125 MHz reference (N 30): -121.5 dBc/Hz.
- **The LTC6957-1** (6957fb): its additive floor is about -157 to -161 dBc/Hz at 100-300 MHz inputs (45-123 fs); scaled to
  a 10 MHz carrier and multiplied by 375 it is of the same order as the PLL's own floor, so with a square input it buys
  nothing; its value is only with slow sines (its filtered input stage).
- **ADCLK905/907/925:** the data sheet could not be had (analog.com closed the HTTP/2 stream to curl; a retry was refused
  by the permission system and not pursued; docs/TO_FETCH.md). From JLC's listing: broadband 7.5 GHz ECL/LVPECL buffers,
  2.375-3.63 V, LFCSP-16 3 x 3 mm (not the LTC6957-1's footprint); no slow-input filtering is advertised, so at 0.006-0.06
  V/ns nothing suggests they beat the LMX2572's own buffer. **JLC stock (jlc_api.py, 20:35): ADCLK905 7 (C1545804, $22),
  ADCLK907 1, ADCLK925 0;** the LTC6957IMS-1 53 (C689884).
- **The no-squarer path exists** (rc3_5: U101 DNP, R143 and R144 fitted): REF IN reaches OSCinP through C101 and C105,
  loaded by R106 150 ohm || R136 1 k; OSCinM is AC-grounded through R144 and C102. About 0.42 x the jack's voltage at
  OSCinP: the LBE-1421's square gives about 0.7 Vpp with ns edges (inside OSCin's range, the high-slew case); a sine
  needs about +4 dBm or more at the jack to clear OSCin's 0.3 V (+16 dBm gives 1.7 Vpp).
- **Recommendation (sent 20:40):** no squarer: U101 DNP and the links fitted on both boards as the build, REF IN restated
  for a square (or a sine of +6 to +16 dBm, slow-sine noise unspecified); the ADCLKs not adopted (no slow-input benefit
  shown, effectively out of stock, a new footprint). Optional: run the LBE-1421 at 25-125 MHz (integer N) for 6-11 dB less
  in-band floor and harmonics off L1 (FRONTEND 408).

### 11.17.10 P30 from the sampler's outputs on RC2.1: FAIL, the diagnosis, and RC3's rules (2026-12-02, after S5's queue ended at 01:56)

- **Result** (the pod's build/s5/p30q/p30_outputs_rc21.txt): lane 0 76.3 dB differential / 64.6 dB bound (the RX pair, mux
  to J1: P leg 70.9, N leg 80.7, to the SAW 70.9, to the jack 74.9); lane 1 82.2 / 73.2 dB (Q / Q-bar to the mux: 83.0
  differential, 76.3 bound; lane 0's twin 101-107 dB). Against 95 dB pass and 85 dB floor: **FAIL** on both lanes. The
  seamed can: 107.4 dB (-1.3 dB of seam), fine.
- **Geometry** (build/s6/p30q/geom.py, rv_rc21.txt): no weak leg comes within 37 mm of its jack or first SAW (RX0 52-80
  mm), so not near-field. Lane 1: G1_MQ/MQB hop In2/In3 and their vias have no ground via within 1.0 mm (1.32, 1.63
  mm); lane 0's sampler run is essentially F-only. Lane 0: RX0 has no return-via failure, but runs 23 mm on In3 across
  the slot bridges with only In1 above (11.16.5); its P leg dominates by 10 dB. The best fit is an unreferenced,
  unbalanced stretch or launch into the planes and slots: an inference, not a field map.
- **Rules sent to Pod layout agent 12** (2026-12-02). **Rule 1 corrected the same day** (Pod layout agent 12: lane 0 is
  not F-only; both lanes cross once by necessity, gen/revb_plan.mux_lines, each line changing layer twice: lane 0's
  hops are 3.0 mm, clear of Q501, and measured 101-107 dB; lane 1's are 5.4-6.8 mm with G1_MQ's via between Q501's pads,
  83 dB): keep the crossing, make lane 1 the mirror of lane 0 (about 3.0 mm hops, MQ on In2, MQB on In3), and keep every
  via of these nets 2 mm or more from a heater pass device's pads or drain pour (option (c); no netlist or gateware
  change). Rules 2 and 3 as follows: every via of G?_MQ/MQB and RX?_P/N with a GND via within 0.85 mm, P/N symmetric about it; RX0/RX1 with ground
  fill on both neighbouring layers along their whole length, bridges crossed perpendicular and coupled with In1-In3
  ground via pairs at each end; gated by launch_check --pair-planes --gate --min-mm 1.0 and --return-vias.
- **RC3's c1_s6 (first_pass.kicad_pcb) cannot be judged yet:** of its 27 zones only In4 is GND (no In1/In3 planes, no F/B
  ground pours; a filled copy, build/s6/p30q/c1s6/C1S6.kicad_pcb, still shows RX0's 38 mm In2 run with no plane on
  either side). It also still fails the return-via rule on seven of these vias. P30 runs on the first RC3 board with
  its ground copper laid: strip_iso gnss / gnss1 with S5's --ports/--terms/--nb7/--rl (11.16.8's qc/qd lines, plus
  --rl for rc3's new capacitors C?36-C?39 and C740/C840), both lanes in parallel within 9 threads.

### 11.17.5 S6's state (kept current; last update 2026-12-02, at S6's hand-back after the P30 round)

- **Done:** job 2 (11.17.1, 11.17.3, 11.17.7: adopted; RC3 rev 4 carries it with TPS22975N switches, every group at its
  design current at the corner, T2's cold end 56.2 C against air + 55 C); job 3 (11.17.4: PASS on rc3_2); job 6 (11.17.6);
  the rows A/B refit (11.17.2: no change but the optional L7 pick).
- **Running:** nothing. S5's queue ended at 01:56 (11.17.10).
- **P30 from the outputs, when it lands:** build/s5/p30q/p30_outputs_rc21.txt (written by s5_finish.sh) carries each
  lane's legs, true differential and bound, and the verdict against 95 / 85 dB; the seam's cost against 106.1 dB. Judge
  both legs and the true differential at 95 dB pass / 85 dB floor; send the verdicts to the coordinator directly.
- **Waiting on others:** Pod layout agent 10's planned RC3 board and its boxes (job 4: P27-P30 reruns for rc3_2's
  changes, voids, bank refits, the release set); ECP5 layout agent 12's board with planned lanes (job 5); Schematic agent 3's rc3_4 refs (recheck the heater
  values against heater_headroom.py / heater_pm.py).
