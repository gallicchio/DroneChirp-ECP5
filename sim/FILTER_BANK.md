# The four-path filter bank (two ADRF5040 SP4Ts)

Jason's decision (2026-11-22): each channel now has four filtered paths, not two. Two ADI ADRF5040 SP4T switches
select among them, replacing filters_lb.py's two PE4259 SPDTs. The ADRF5040 covers 9 kHz-12 GHz and is
nonreflective: an unselected port sees 50 ohm inside the switch.

Every number here comes from [`filters_bank.py`](filters_bank.py), which writes `build/filter_bank.json` and
`filter_bank_s21.png`. Each figure is through SW1, the row (its jogs, its 50 ohm fill and the ladder), SW2 and the
shared stub section, with the switches at the zone's 65 C set point and all four rows on the board. Nothing here is
measured yet. `filters_bank.py --tables` prints this document's tables from the JSON.

The stub section is new since the first version of this document. The coordinator adopted it on 2026-11-22: the four
printed stubs now have 0402 inductors between them (section 8). The four ladders were refitted around it, and section
9 compares the bank before and after.

Since then, the parts audit ([PARTS_STABILITY.md](PARTS_STABILITY.md)) changed two things, and every figure here
includes both:
- the Monte Carlo varies the board as well as the parts: εr, thickness, loss, the correlated etch, copper, solder mask,
  pads and vias (`filters_bank.BOARD`);
- the high and low bands' loose capacitors were tightened to ±1 % and ±0.05 pF (5 and 3 values moved);
- the pad and the detector tap went to thin film.

```
balun pin 1 -> SW1 RFC
               SW1 RF4 -> left-outer row  (x -9.75 mm): high band 300-1500 MHz   -> SW2 RF1
               SW1 RF3 -> left-inner row  (x -3.25 mm): low band 10-250 MHz      -> SW2 RF2
               SW1 RF2 -> right-inner row (x +3.25 mm): L band 650-1950 MHz      -> SW2 RF3
               SW1 RF1 -> right-outer row (x +9.75 mm): broadband 10-1875 MHz    -> SW2 RF4
SW2 RFC -> LS1 1.3 nH -> stub 4.4 GHz -> LS2 2.2 nH -> stub 5.1 -> LS3 2.2 nH -> stub 5.9 -> LS4 2.2 nH -> stub 7.2
        -> LS5 1.3 nH -> 470 ohm detector tap -> PE43711 -> 10 dB pad -> ESD -> SMA
```

The ADRF5040's truth table (data sheet table 6):

| V1 | V2 | Path |
|---|---|---|
| low | low | RF1 |
| high | low | RF2 |
| low | high | RF3 |
| high | high | RF4 |

The pMCU's pull-ups therefore select RF4, the high band, at power-up.

## Summary

| | high band | low band | L band (new) | broadband (new) |
|---|---|---|---|---|
| pass band, nominal (dB) | -2.0 to -3.4 (320-1450 MHz) | -1.3 to -3.9 (10-250 MHz) | -2.2 to -2.8 (700-1300); -3.6 to -3.8 (1.8-1.95 GHz) | -1.2 to -2.7 (10-1300); -3.7 to -3.9 (1.8-1.875 GHz) |
| at 1 GHz / 1.875 GHz, nominal; worst board | -2.3; -3.3 / - | - | -2.4; -3.1 / -3.6; -4.6 | -2.0; -2.6 / -3.8; -5.0 |
| mean pass-band loss | 2.62 dB (PE4259: 1.85) | 1.76 dB (PE4259: 1.18) | 3.14 dB | 1.90 dB |
| GNSS 1559-1610 MHz, nominal / MC worst | 16.0 / 10.0 dB (not asked; L1 +-12 MHz: 18.0 / 11.3) | - | **43.5 / 32.4 dB** (25 asked) | **34.0 / 25.5 dB** (25 asked) |
| other stop bands, nominal / MC worst | 4.3-5.7 GHz 79.9 / 61.1 (50); 6.5-8 GHz 59.8 / 52.1 (30); 2.5-3.7 GHz 49.9 / 47.5 (50) | 290 MHz-3 GHz 47.4 / 42.0 (40) | 2.5-3.7 GHz 49.6 / 44.3 (40); 400-500 MHz 35.0 / 29.3 (30) | 2.5-3.7 GHz 54.0 / 44.0 (30); 1.7 MHz 69.5 / 69.5 (40) |
| parts per channel | 15 (refitted) | 15 (refitted) | 29 | 30 |
| jack, 0 dB attenuation, typ part | -17.4 dBm, -48.2 dBm/MHz | -15.8 dBm, -39.6 dBm/MHz | -19.0 dBm, -50.2 dBm/MHz | -16.9 dBm, -49.6 dBm/MHz |

The stub section (5 inductors per channel) is shared by the four paths.

- **The stub section** removes the stubs' 1.2-2.7 dB at 1-1.875 GHz (section 8).
  - Mean loss: high band 2.96 → 2.62 dB, L band 4.10 → 3.14 dB, broadband 2.20 → 1.90 dB.
  - At 1 GHz: high band -2.9 → -2.3 dB, L band -3.3 → -2.4 dB, broadband -3.0 → -2.0 dB.
  - At 1.875 GHz: L band -4.9 → -3.6 dB, broadband -5.0 → -3.8 dB.
  - Output return loss in the GHz paths: 4-6 dB → 8-12 dB.
- **filters.py's high-band masks:** the high band now meets 4.3-5.7 GHz (50 dB) and 6.5-8 GHz (30 dB) at the
  worst of 400 boards, at 61.1 and 52.1 dB with the board varied. Before the stub section, the worst boards gave
  35.2 and 17.9 dB (parts only).
- **What it cost:** the old stubs' mismatch was adding a few dB of rejection at 1.5-3.7 GHz. The refit had to make
  that up in the ladders, at 0.1 dB of the low band's mean loss.
- **Asks still short:**
  - the L band's 400-500 MHz is 29.3 dB at the worst board, 0.7 dB short of the 30 asked; 35.0 dB nominal;
  - the high band's 2.5-3.7 GHz is 49.9 dB nominal against filters.py's 50;
  - the high band's L1 and 50-200 MHz are 11.3 and 19.0 dB at the worst board, against 15 and 20 (filters.py's own
    worst boards were 11.8 and 19.1).
- **Spacing:** the switches need **21.5 mm** centre to centre, less than the brief's 26 mm. The low band's ladder
  (18.6 mm, 0603 inductors) on an inner row sets it.
- **Rows:** the assigned rows stand. Section 13 says why no swap is worth it.

![S21 of the four paths](filter_bank_s21.png)

*Top: each path, 0.5 MHz-8 GHz. Middle: the pass bands. Bottom: the GNSS stop band in the L band and broadband
paths, nominal and the range over 400 Monte Carlo boards; the line is the asked 25 dB.*

## 1. The ADRF5040 model

**The source.** ADI publishes S-parameters for the part, but the script could not get them: the product page
refuses scripts (HTTP 403), and no file of ADI's usual media-URL patterns exists. The model is therefore built from
the data sheet's (Rev. B) typical curves, read off figures 9-18 at 250 dpi. (2026-11-25: Jason fetched ADI's de-embedded S-parameters, ADRF5040_RF1-RF4_selected.s5p, into the
git-ignored docs/datasheets/ADRF5040_de-embedded_s-parameters.zip. Rev B uses the PE42540, so the rev A model has not been
refit to them.) They are in `filters_bank.py`
section 1, with the frequencies and dB values written out.

**The on path as a circuit.** The path is modelled as RFC, Cp1, Ls, R(f), Ls, Cp2, port, so that its reflections
have phases. The circuit is fitted to the insertion loss at 25 and 85 C (figure 12) and to the return losses at
RFC and the port (figures 16 and 18).
- R = 5.34 + 1.07 sqrt(f/GHz) ohm, plus (T - 25)/60 x (1.20 + 0.41 sqrt(f)) ohm;
- Ls = 2 x 0.43 nH;
- Cp = 0.127 / 0.083 pF.

It matches the curves within 0.02 dB in insertion loss and 1 dB in return loss to 4 GHz.

**The other ports.**
- An off port is the internal 50 ohm termination, with figure 18's off-state return loss (40 dB at DC, 27.5 dB at
  2 GHz).
- The isolations take, at each frequency, the worst curve of figures 11 and 13-17, with the phase of a coupling
  capacitance.

| at 65 C | 10 MHz | 100 MHz | 500 MHz | 1 GHz | 1.5 GHz | 2 GHz | 3 GHz | 4 GHz | 6 GHz |
|---|---|---|---|---|---|---|---|---|---|
| insertion loss (dB) | 0.53 | 0.55 | 0.60 | 0.63 | 0.66 | 0.68 | 0.73 | 0.78 | 0.89 |
| PE4259, for comparison (25 C) | 0.28 | 0.28 | 0.30 | 0.32 | 0.38 | 0.49 | 1.05 | - | 10.2 |
| RFC return loss (dB) | 25 | 25 | 25 | 24 | 23 | 22 | 21 | 19 | 16 |
| RFC to an off port (dB) | 80 | 76 | 67 | 59 | 56 | 52 | 48 | 45 | 40 |

- **Insertion loss.** The ADRF5040 loses 0.25-0.3 dB more than the PE4259 below 1.5 GHz, per switch. It is rated
  to 12 GHz, so the 3-8 GHz stop bands now rest on a measured part instead of an extrapolation.
- **Temperature.** Its loss rises about 0.002 dB/C (figure 12). For the two switches that is 0.004 dB/C below
  300 MHz and up to 0.010 dB/C at the GHz paths' band edges, two to four times the ladders' own change. Over the
  zone's +-1.5 C it is 0.015 dB.
- **Monte Carlo.** Each switch varies +-0.07 dB and +-2 deg on its on path and +-3 dB on every isolation. Its
  reflections are scaled x0.7-1.4 and turned up to +-45 deg, since their phases come from a model.

**Use (data sheet).**
- **Supplies.** It needs VDD +3.0-3.6 V **and VSS -3.0 to -3.6 V**, 20 uA typical (100 uA maximum) each. The pod
  has no negative rail today.
- **Control.** V1 and V2: VIL <= 0.8 V, VIH >= 1.4 V, at most VDD + 0.3 V, and applied only after VDD. Pull-ups to
  the switch's own VDD satisfy that.
- **DC.** The RF pins are "dc-coupled ... dc blocking capacitors are required" only if a line carries DC. None
  does:
  - SW1 RFC floats behind Q-bar's 10 nF block;
  - SW2 RFC sits at 0 V through the 470 + 49.9 ohm tap;
  - every ladder either starts with a series capacitor or ties its nodes to ground through shunt inductors.
- **Stock.** JLCPCB has ADRF5040BCPZ-R7 (C481900): 978 in stock, $13.28 at 20, on 2026-11-22. A board needs four.

## 2. The rows

| row | band | SW1 / SW2 port | jog each end | vertical run | ladder | 50 ohm line before / after the ladder |
|---|---|---|---|---|---|---|
| left-outer, -9.75 mm | high band | RF4 / RF1 | 7.75 mm | 23.0 mm | 12.6 mm | 12.95 / 12.95 mm |
| left-inner, -3.25 mm | low band | RF3 / RF2 | 1.25 mm | 20.0 mm | 18.6 mm | 1.95 / 1.95 mm |
| right-inner, +3.25 mm | L band | RF2 / RF3 | 1.25 mm | 20.0 mm | 16.0 mm | 3.25 / 3.25 mm |
| right-outer, +9.75 mm | broadband | RF1 / RF4 | 7.75 mm | 23.0 mm | 16.6 mm | 10.95 / 10.95 mm |

**The geometry.**
- A side's two RF pins are 1.5 mm apart.
- An outer row leaves SW1's upper pin and reaches SW2's lower pin, so its vertical run is the spacing D + 1.5 mm;
  an inner row's is D - 1.5 mm. Nothing crosses.
- Each jog runs from the pin's pad (2 mm from the switch's centre) to the row.
- Each end of a row keeps 0.6 mm of plain line past the bend.
- The fill is split equally before and after the ladder.

**Ladder lengths along the row.**
- A series 0402 takes 1.5 mm, a series 0603 2.3 mm.
- A node takes 0.4 mm, or the shunt pad's width where an arm stands (0402: 0.6 mm, 0603: 0.9 mm), the arms
  alternating sides.
- The longest ladder, the low band's on an inner row, needs D = 18.6 + 1.2 + 1.5 = 21.3 mm; the fits use **21.5 mm**.
- At 26 mm, without a refit:
  - the mean pass-band losses move at most 0.04 dB;
  - every asked mask moves less than 1 dB;
  - the L band's 3.7-8 GHz falls from 71-77 to 60-65 dB.

**The line.** rf_lines.py's CPWG: 0.29 mm track, 0.25 mm gaps, Z0 49.8 ohm, eeff 3.13 (5.90 ps/mm). Its loss is
added here:
- conductor loss by Wheeler's rule on rf_lines.cpwg_z0, with 1 um RMS roughness;
- dielectric loss with tan d 0.02.

| | 0.1 GHz | 0.5 GHz | 1 GHz | 1.5 GHz | 2 GHz | 3 GHz |
|---|---|---|---|---|---|---|
| line loss (dB/mm) | 0.0012 | 0.0036 | 0.0062 | 0.0086 | 0.0110 | 0.0156 |

The high band's row carries 25.9 mm of line, 0.22 dB at 1.45 GHz. Both switches and every line, without the stub
section, cost the high band 1.24 dB at 300 MHz and 1.68 dB at 1.45 GHz, and the L band 1.31 dB at 650 MHz and
1.67 dB at 1.9 GHz.

## 3. Method

The same machinery as filters.py and filters_lb.py is used:
- rfparts.py's part models: the 0402 C0G ESL and tan d; filters.py's generic LQW15AN; filters_lb.py's LQW18AN and
  LQW18CN with their DCR;
- 0.15 pF of pads at each node, and 0.15 nH of via under each part to ground;
- least squares from several starts;
- the snap to JLCPCB codes with >= 1000 in stock (build/filter_lb_values.json, 2026-11-22);
- a coordinate search over neighbouring stocked values;
- 400 Monte Carlo boards, each varying:
  - every part within its tolerance;
  - the board (PARTS_STABILITY.md section 4): er 4.2-4.7, thickness ±10 %, tan δ, the correlated etch ±0.025 mm a
    copper edge (widths, gaps, the stubs' ends), copper thickness and roughness, solder mask, the pads board-wide and
    per node, the vias x0.7-1.5;
  - both switches;
  - all four ladders.

Four things are new:
- **Pass masks are on each ladder's own loss.** They are measured over the same path with the row all line and
  without the stub section, so the switches' and lines' fixed 1.2-1.8 dB cannot crowd out the stop bands.
  - With the stub section in, the last refit raised the weights of the stop bands the old stubs' mismatch had been
    helping: the low band's 290 MHz-3 GHz, the 2.5-3.7 GHz of the L band and broadband, and the L band's
    300-500 MHz.
  - The stub section's inductors move with the corners and in the Monte Carlo.
  - The high band keeps filters.py's masks, with 0.6 dB more allowed below 1.45 GHz.
  - The output return loss has a soft mask.
- **Stop bands are fitted at two tolerance corners too.** One corner puts every part at the high end of the
  tightest tolerance stocked at its value, with vias x1.5 and pads x1.3; the other is the opposite. The fit asks
  4 dB less at the corners.
  - The GNSS, the 2.5-3.7 GHz and the 300-500 MHz bands are fitted this way.
  - Using each value's own tolerance keeps the fit off values sold only loosely: an inductor under 2.2 nH is
    +-0.1 nH, not +-2 %.
- **The GNSS arms' tank inductors are restricted to +-2 % (G) codes.**
- **A new ladder step, PCT** (the "ladder" lists in the JSON use it):

  > **PCT (Cc, L, C):** a tapped shunt resonator. A coupling capacitor Cc runs from the line to a parallel L-C tank
  > whose two parts share one ground pad and via. It has a transmission zero near
  > f_z = 1 / (2 pi sqrt(L (C + Cc))), lowered a little by the parts' ESL, where the tank, inductive below its own
  > resonance, cancels Cc. Near f_z it acts as a series resonator of
  > 200-300 ohm reactance slope, as a narrow stop band inside a wide pass band needs, while its capacitors stay at
  > 1-3 pF.
  >
  > A plain series L-C (PS) of that slope needs 0.4-0.5 pF, whose +-0.05 pF moves its zero +-5-6 %. The PCT's
  > zero moves about +-1.7 %: +-1 % from L's +-2 %, the rest from C + Cc's +-0.1 pF.

The other steps are filters_lb.py's:
- S: in series;
- P: shunt to ground;
- PS: L then C in series, line to ground;
- T: L parallel C, in series with the line.

PP (a shunt parallel L-C) was not needed.

## 4. The high band through the ADRF5040s

filters.py's ladder and masks, refitted from the PE4259 version (`build/filter_hb_switched.json`).

Nominal; worst of 400 boards, in dB (the ADRF5040 column with the board varied):

| dB | filters.py, no switches | PE4259 refit | ADRF5040 refit |
|---|---|---|---|
| pass 320-1450 | -1.8; -2.4 | -3.2; -3.7 | -3.4; -4.3 |
| pass 1450-1500 | -3.9; -6.7 | -4.6; -6.4 | -4.7; -7.3 |
| stop 1563-1587 | -16.4; -11.8 | -14.9; -10.6 | -18.0; -11.3 |
| stop 2500-3700 | -51.9; -48.3 | -50.7; -46.6 | -49.9; -47.5 |
| stop 4300-5700 | -49.1; -24.3 | -64.7; -36.1 | -79.9; -61.1 |
| stop 6500-8000 | -41.3; -31.7 | -54.2; -19.0 | -59.8; -52.1 |
| stop 50-200 | -19.7; -19.1 | -19.9; -19.2 | -20.0; -19.0 |
| return loss | 9.1; 8.6 | 10.1; 9.3 | 11.4; 8.2 |

Values moved from the PE4259 refit: C1 47 pF -> 24 pF, L2 16 nH -> 13 nH, C3 7.5 pF -> 8.6 pF, L4 11 nH -> 12 nH, C6 2.1 pF -> 3.1 pF, L7 3.7 nH -> 4.2 nH, C7 1.4 pF -> 1 pF, C8 2.9 pF -> 2.4 pF, C9 3.6 pF -> 3.9 pF, C10 3.5 pF -> 1.4 pF, L11 2.8 nH -> 4.6 nH.

Through SW1, the row, SW2 and the stub section, in dB; "MC worst" is the worst of 400 boards, the board varied:

| dB | nominal | MC worst | asked |
|---|---|---|---|
| pass 320-1450 MHz | -3.4 | -4.3 | -1 |
| pass 1450-1500 MHz | -4.7 | -7.3 | -3 |
| pass 300-1500 MHz | -4.7 | -7.3 |  |
| stop 1563.42-1587.42 MHz | -18.0 | -11.3 | -15 |
| stop 1559-1610 MHz | -16.0 | -10.0 |  |
| stop 2500-3700 MHz | -49.9 | -47.5 | -50 |
| stop 4300-5700 MHz | -79.9 | -61.1 | -50 |
| stop 6500-8000 MHz | -59.8 | -52.1 | -30 |
| stop 50-200 MHz | -20.0 | -19.0 | -20 |
| return loss 320-1480 MHz | 11.4 | 8.2 |  |
| output return loss 320-1480 MHz | 8.4 | 5.8 |  |

| at | nominal dB | MC lowest / median / highest |
|---|---|---|
| 300 MHz | -2.8 | -3.4 / -2.9 / -2.5 |
| 320 MHz | -2.2 | -2.6 / -2.3 / -2.1 |
| 1000 MHz | -2.3 | -3.3 / -2.5 / -2.0 |
| 1450 MHz | -3.4 | -4.2 / -3.6 / -3.1 |
| 1500 MHz | -4.7 | -7.3 / -5.0 / -4.0 |
| 1575.42 MHz | -23.1 | -29.4 / -23.2 / -14.8 |

mean pass-band loss 2.62 dB; pattern-weighted 2.46 dB; per C of every part 0.083 deg 0.0024 dB; switches 0.0060 dB/C

**What changed.** Against the PE4259 version, the mean pass-band loss rose 0.7 dB (1.85 → 2.57). That is 0.5 dB
of switches and 0.2-0.3 dB of the outer row's 26 mm of line; the stub section costs about 0.2 dB more and gives back
the rest.
- L1 is 18.0 dB nominal and 11.3 at the worst board (15 asked; filters.py's own worst board was 11.8).
- 50-200 MHz is 20.0 dB nominal, 19.0 at the worst board.
- 2.5-3.7 GHz is 49.9 dB nominal and 47.5 at the worst board (50 asked).
- **4.3-5.7 GHz and 6.5-8 GHz now meet filters.py's 50 and 30 dB on every board, the board varied:** 61.1 and
  52.1 dB at the worst. Before the stub section the worst boards gave 35.2 and 17.9 (parts only).
- The audit's tightening moved C1, C3 and C5 to ±1 % and ±0.05 pF parts (PARTS_STABILITY.md section 5).

## 5. The low band through the ADRF5040s

filters_lb.py's ladder and masks, refitted from `build/filter_lb_design.json`.

Nominal; worst of 400 boards, in dB (the ADRF5040 column with the board varied):

| dB | PE4259 | ADRF5040 |
|---|---|---|
| pass 10-250 MHz | -2.7; -3.1 | -3.9; -4.6 |
| pass 10-11 MHz | -1.5; -1.8 | -1.8; -2.1 |
| pass 240-250 MHz | -2.7; -3.1 | -3.9; -4.6 |
| stop 0.5-1.7 MHz | -85.7; -84.5 | -81.2; -80.2 |
| stop 1.7-3 MHz | -62.4; -61.0 | -57.9; -56.7 |
| stop 3-5 MHz | -37.5; -36.0 | -33.2; -31.8 |
| stop 290-300 MHz | -43.3; -37.3 | -47.4; -43.9 |
| stop 290-3000 MHz | -43.3; -37.3 | -47.4; -42.0 |
| stop 300-1500 MHz | -46.2; -41.9 | -47.4; -44.1 |
| stop 3000-8000 MHz | -48.1; -34.6 | -44.6; -38.5 |
| return loss in 10-250 MHz | 11.3; 10.6 | 10.8; 9.5 |
| output return loss in 10-250 MHz | 11.0; 10.6 | 10.4; 8.9 |

Values moved: C1 220 pF -> 270 pF, C3 160 pF -> 180 pF, C5 270 pF -> 330 pF, L6 23 nH -> 22 nH, L7 56 nH -> 58 nH, L9 24 nH -> 23 nH, C9 9.6 pF -> 10 pF, L10 58 nH -> 62 nH, L11 9.5 nH -> 9.1 nH.

Through SW1, the row, SW2 and the stub section, in dB; "MC worst" is the worst of 400 boards, the board varied:

| dB | nominal | MC worst | asked |
|---|---|---|---|
| pass 10-250 MHz | -3.9 | -4.6 |  |
| pass 10-11 MHz | -1.8 | -2.1 |  |
| pass 240-250 MHz | -3.9 | -4.6 |  |
| stop 0.5-1.7 MHz | -81.2 | -80.2 | -30 |
| stop 1.7-3 MHz | -57.9 | -56.7 |  |
| stop 3-5 MHz | -33.2 | -31.8 |  |
| stop 290-300 MHz | -47.4 | -43.9 | -40 |
| stop 290-3000 MHz | -47.4 | -42.0 | -40 |
| stop 300-1500 MHz | -47.4 | -44.1 | -40 |
| stop 3000-8000 MHz | -44.6 | -38.5 |  |
| return loss 10-250 MHz | 10.8 | 9.5 |  |
| output return loss 10-250 MHz | 10.4 | 8.9 |  |

| at | nominal dB | MC lowest / median / highest |
|---|---|---|
| 1.7 MHz | -80.1 | -81.2 / -80.2 / -79.1 |
| 10 MHz | -1.8 | -2.1 / -1.9 / -1.6 |
| 250 MHz | -3.9 | -4.6 / -4.0 / -3.7 |
| 290 MHz | -50.8 | -53.1 / -50.3 / -45.8 |

mean pass-band loss 1.76 dB; pattern-weighted 1.76 dB; per C of every part 0.092 deg 0.0028 dB; switches 0.0040 dB/C

The mean pass-band loss rose 0.6 dB (1.18 → 1.76). 0.5 dB of it is the switches (0.53-0.55 dB each at
10-250 MHz, against 0.28). The rest went to the stop band:
- the old stubs' mismatch had added a few dB at 1.5-3 GHz;
- the last refit weighted 290 MHz-3 GHz harder to keep 40 dB on every board without it.

The 290-300 MHz corner is better than the PE4259 version's: 43.9 dB at the worst board (the board varied)
against 37.3. The high-pass is unchanged in form, 3 dB down at 8.3 MHz. The audit's tightening moved its three series
capacitors from ±5 % to ±1 % (300 → 270, 160 → 180, 270 → 330 pF) and C9 to 10 pF ±1 %; L8 went 51 → 47 nH. The PE4259's 10 MHz floor is gone: the ADRF5040 is rated
from 9 kHz.

## 6. The L band, 650-1950 MHz (new)

**Topology** (29 parts, 16.0 mm):
- **A 7th-order elliptic high-pass:** series C, shunt L-C arm, series C, arm, series C, arm, series C. Its three
  zeros sit at 300, 430 and 500 MHz.
- **A 7th-order elliptic low-pass in its minimum-capacitor form:** series L, shunt L-C arm, and so on, zeros at
  2.7-3.6 GHz.
- **Three PCT GNSS arms**, one at each of the low-pass's shunt nodes.
  - The low-pass's series inductors (5-7 nH) and its capacitive nodes act as the quarter-wave inverters between
    the arms at 1.58 GHz.

**How the topology was chosen.** Each block was first fitted alone between 50 ohm.
- The 7th-order high-pass gave -0.8 dB at 650 MHz and 39 dB at 500 MHz; a 5th order gave -1.5 dB at 650 MHz.
- Three arms beat four in the joint fit through the bank: 27.8 against 27.0 dB at a 200-board worst, for six
  parts fewer.
- With plain PS arms the fit drove their capacitors to the 0.3-0.5 pF bound; hence PCT.

Through SW1, the row, SW2 and the stub section, in dB; "MC worst" is the worst of 400 boards, the board varied:

| dB | nominal | MC worst | asked |
|---|---|---|---|
| pass 650-1450 MHz | -5.2 | -7.9 |  |
| pass 1750-1950 MHz | -4.5 | -5.7 |  |
| pass 650-700 MHz | -2.7 | -3.2 |  |
| stop 1559-1610 MHz | -43.5 | -32.4 | -25 |
| stop 2500-3700 MHz | -49.6 | -44.3 | -40 |
| stop 400-500 MHz | -35.0 | -29.3 | -30 |
| stop 0.5-500 MHz | -35.0 | -29.3 | -30 |
| stop 3700-4300 MHz | -71.1 | -51.3 |  |
| stop 4300-8000 MHz | -77.0 | -63.4 |  |
| return loss 650-1450 MHz | 11.2 | 7.1 |  |
| output return loss 650-1450 MHz | 9.8 | 7.0 |  |
| return loss 1750-1950 MHz | 17.7 | 10.3 |  |
| output return loss 1750-1950 MHz | 12.4 | 8.2 |  |

| at | nominal dB | MC lowest / median / highest |
|---|---|---|
| 1000 MHz | -2.4 | -3.1 / -2.5 / -2.0 |
| 1400 MHz | -3.7 | -4.7 / -3.9 / -3.2 |
| 1450 MHz | -5.2 | -7.9 / -5.4 / -4.4 |
| 1500 MHz | -17.1 | -26.3 / -17.5 / -10.8 |
| 1530 MHz | -32.1 | -43.2 / -32.4 / -22.3 |
| 1550 MHz | -42.3 | -51.5 / -41.3 / -32.3 |
| 1559 MHz | -43.5 | -55.8 / -43.6 / -32.5 |
| 1585 MHz | -47.6 | -57.2 / -47.0 / -37.1 |
| 1610 MHz | -43.8 | -54.2 / -43.9 / -32.4 |
| 1620 MHz | -42.1 | -49.9 / -40.6 / -28.7 |
| 1650 MHz | -26.5 | -36.8 / -26.4 / -16.1 |
| 1700 MHz | -8.9 | -14.1 / -9.2 / -5.8 |
| 1750 MHz | -4.5 | -5.7 / -4.7 / -4.0 |
| 1875 MHz | -3.6 | -4.6 / -3.8 / -3.3 |

mean pass-band loss 3.14 dB; pattern-weighted 3.37 dB; per C of every part 0.149 deg 0.0104 dB; switches 0.0062 dB/C

**The GNSS stop band.**
- **Depth:** 43.5 dB or more across 1559-1610 MHz nominally (47.6 dB at 1585 MHz), and 32.4 dB on the worst of
  400 boards, the board varied. The pattern's own 22.5 dB notch adds to that.
- **What it costs.** The flat pass band runs -2.2 to -2.8 dB at 700-1300 MHz and -3.6 to -3.8 dB at
  1.8-1.95 GHz. Against that:
  - 1400 MHz -3.7 dB and 1450 MHz -5.2 dB: 0.9 and 2.4 dB extra;
  - 1500 MHz -17; 1530 MHz -32; 1550 MHz -42;
  - 1620 MHz -42; 1650 MHz -27; 1700 MHz -8.9; 1750 MHz -4.5, 0.9 dB extra.
- **In short:** **1.46-1.71 GHz is lost**, 3 dB or more extra. That is about 255 MHz of pass band for the 51 MHz
  GNSS band. The loss is 10 dB or more extra from 1.49 to 1.68 GHz, and 1 dB or more from 1.41 to 1.75 GHz.
- **Why it can't be narrower:**
  - Each arm's zero moves about +-1.7 % (+-27 MHz) with its parts' tolerances, so the stop band must be designed
    about 60 MHz wider than the GNSS band.
  - The inductors' Q (about 55 at 1.6 GHz) rounds its shoulders.
  - Narrower needs better than +-2 % inductors, which JLCPCB does not stock, or a SAW or ceramic notch.
- **Below the band:** 400-500 MHz is 35.0 dB nominal and 29.3 dB at the worst board, 0.7 dB short of the 30 asked.
  520-650 MHz is the high-pass's skirt, so the path passes from about 520 MHz.

## 7. The broadband, 10-1875 MHz (new)

**Topology** (30 parts, 16.6 mm):
- **A 5th-order high-pass** of 650 nH LQW18CN (0603) shunt inductors, as the low band's. 650 nH is the largest
  stocked in 0603. It is 3 dB under the pass band at 8.5 MHz and 1 dB under at 9.8 MHz.
- **A 9th-order elliptic low-pass** with **four** PCT GNSS arms at its four shunt nodes. Three arms left the
  200-board worst at 24.6 dB.

**The asks.** PUMA's 200-1100 MHz is -1.3 to -2.2 dB, and 250-300 MHz is now covered. 1.7 MHz is 69.5 dB down (40
asked). 2.5-3.7 GHz is 54.0 nominal and 44.0 at the worst board (30 asked).

Through SW1, the row, SW2 and the stub section, in dB; "MC worst" is the worst of 400 boards, the board varied:

| dB | nominal | MC worst | asked |
|---|---|---|---|
| pass 10-1450 MHz | -5.3 | -9.6 |  |
| pass 1750-1875 MHz | -4.6 | -6.5 |  |
| pass 10-11 MHz | -2.1 | -2.6 |  |
| pass 200-1100 MHz | -2.2 | -2.8 |  |
| stop 1559-1610 MHz | -34.0 | -25.5 | -25 |
| stop 2500-3700 MHz | -54.0 | -44.0 | -30 |
| stop 0.5-1.7 MHz | -70.6 | -69.5 | -40 |
| stop 3700-4300 MHz | -68.5 | -48.6 |  |
| stop 4300-8000 MHz | -99.0 | -73.7 |  |
| return loss 10-1450 MHz | 9.8 | 6.4 |  |
| output return loss 10-1450 MHz | 10.4 | 8.2 |  |
| return loss 1750-1875 MHz | 11.4 | 8.1 |  |
| output return loss 1750-1875 MHz | 11.9 | 7.3 |  |

| at | nominal dB | MC lowest / median / highest |
|---|---|---|
| 1.7 MHz | -69.5 | -71.2 / -69.6 / -68.4 |
| 5 MHz | -23.4 | -25.3 / -23.4 / -22.0 |
| 7 MHz | -9.7 | -11.2 / -9.8 / -8.6 |
| 10 MHz | -2.1 | -2.6 / -2.1 / -1.8 |
| 1000 MHz | -2.0 | -2.6 / -2.1 / -1.8 |
| 1400 MHz | -3.6 | -4.6 / -3.8 / -3.2 |
| 1450 MHz | -5.3 | -9.6 / -5.5 / -4.4 |
| 1500 MHz | -20.2 | -31.1 / -20.9 / -10.4 |
| 1530 MHz | -31.9 | -40.4 / -31.2 / -23.5 |
| 1550 MHz | -32.5 | -44.4 / -32.9 / -24.4 |
| 1559 MHz | -34.0 | -45.0 / -34.4 / -25.5 |
| 1585 MHz | -39.5 | -45.3 / -38.3 / -30.3 |
| 1610 MHz | -34.7 | -48.6 / -35.1 / -25.7 |
| 1620 MHz | -33.8 | -45.9 / -34.2 / -24.9 |
| 1650 MHz | -30.0 | -36.1 / -29.1 / -18.6 |
| 1700 MHz | -9.7 | -17.4 / -9.9 / -6.0 |
| 1750 MHz | -4.6 | -6.5 / -4.9 / -4.0 |
| 1875 MHz | -3.8 | -5.0 / -4.0 / -3.5 |

mean pass-band loss 1.90 dB; pattern-weighted 2.30 dB; per C of every part 0.145 deg 0.0105 dB; switches 0.0058 dB/C

**The GNSS stop band.**
- **Depth:** 34.0 dB or more across 1559-1610 MHz nominally (39.5 at 1585 MHz), and 25.5 dB on the worst board,
  the board varied.
- **What it costs:** 1450 MHz -5.3 dB, 1500 MHz -20, 1650 MHz -30, 1700 MHz -9.7, 1750 MHz -4.6. 1.46-1.72 GHz is
  lost (3 dB or more extra; 10 dB or more from 1.48 to 1.69 GHz), as in the L band.

## 8. The stub section

The four quarter-wave stubs (4.4/5.1/5.9/7.2 GHz) are open circuits that look like 3.7 pF to ground below 2 GHz.
- In filters.py they sat right behind C12, and the elliptic took them as its last shunt capacitor.
- Behind SW2 no ladder can absorb them.
- On their own, as first drawn, they lost 1.2 dB at 1 GHz and 2.7 dB at 1.875 GHz, and reflected -3 to -6 dB.

The coordinator adopted series inductors between them (2026-11-22). The section is now:

```
SW2 RFC -> 1.0 mm -> LS1 -> TL 4.4 GHz (TL201, nearest SW2) -> LS2 -> TL 5.1 -> LS3 -> TL 5.9 -> LS4 -> TL 7.2 -> LS5 -> tap
```

With about 0.9 pF a stub below 2 GHz, 2.2 nH between stubs makes a low-pass whose image impedance is close to
50 ohm. Its cut-off lies near 7 GHz, and the stubs' four zeros sit in its stop band. The 1.1 nH ends are its
half-sections.

| # | value | tol. | part | LCSC | stock | size |
|---|---|---|---|---|---|---|
| LS1 | 1.3 nH | +-0.2 nH | LQW15AN1N3C80D | C412260 | 4,853 | 0402 |
| LS2 | 2.2 nH | +-2 % | LQW15AN2N2G8ZD | C2041629 | 6,923 | 0402 |
| LS3 | 2.2 nH | +-2 % | LQW15AN2N2G8ZD | C2041629 | 6,923 | 0402 |
| LS4 | 2.2 nH | +-2 % | LQW15AN2N2G8ZD | C2041629 | 6,923 | 0402 |
| LS5 | 1.3 nH | +-0.2 nH | LQW15AN1N3C80D | C412260 | 4,853 | 0402 |

Order: LS1 -> TL 4.4 GHz -> LS2 -> TL 5.1 GHz -> LS3 -> TL 5.9 GHz -> LS4 -> TL 7.2 GHz -> LS5; stubs 4.4/5.1/5.9/7.2 GHz, 9.38/8.09/6.99/5.73 mm long; pitch 2.0 mm.

**The 1.1 nH ends.** JLCPCB stocks no wire-wound 1.1 nH. The ends are LQW15AN1N3C80D, 1.3 nH +-0.2 nH, the
nearest LQW15AN (self-resonance at least 18 GHz). Against an ideal 1.1 nH, the section alone (nominal; worst of 300
boards) compares:

| ends | S21 at 1.875 GHz | worst 4.3-8 GHz |
|---|---|---|
| ideal 1.1 nH | -0.36 dB | 42.0 dB; 31.3 dB |
| **LQW15AN1N3C80D, 1.3 nH (chosen)** | -0.40 dB | 42.6 dB; 31.1 dB |
| 2 x LQW15AN2N2G8ZD in parallel (1.1 nH +-2 %) | -0.36 dB | 42.5 dB; 31.3 dB |
| LQG15HS1N1B02D, multilayer 1.1 nH +-0.1 nH (12,042 stocked) | -0.45 dB | 43.8 dB; 33.5 dB |

- Two 2.2 nH in parallel give nothing for twice the parts and wider pads.
- The multilayer 1.1 nH gains 1-2 dB at 4.3-8 GHz, but only through its self-resonance near 6 GHz, which its
  listing gives as a minimum. It also has a lower Q.

**The inductor models.** These parts use Murata's data-sheet figures: the self-resonance minimum, Q at least 30
(2.2 nH) or 20 (1.3 nH) at 250 MHz, and the DCR (`datasheets/lqw15an_8zd.pdf`). filters.py's generic LQW15AN model,
which the four ladders keep, puts every self-resonance 1.6-1.8x lower: 2.2 nH at 8.8 GHz against Murata's 15.5,
10 nH at 4.1 GHz against 6.0. The ladders' high stop bands are therefore pessimistic, not optimistic.

**The pitch: 2.0 mm, stub centre to stub centre, as before.**
- Each inductor stands on the line between two stub roots. Its pads (0.59 x 0.64 mm on 0.97 mm centres) leave
  0.44 mm between neighbouring inductors' pads, where the 0.29 mm stub root joins them.
- 1.85 mm is the least that fits.
- 2.0 mm also keeps the stub-to-stub geometry the openEMS run checked (sim/em_stubs: 2.0 mm, vias in the fingers).
- The section alone at 1.6/1.8/2.0/2.4 mm pitch: worst 4.3-8 GHz 40.0/41.2/42.6/38.2 dB; 2.0 mm is the best.
- The model puts 0.515 mm of line from each inductor's pad centre to the stub's centre, 0.15 pF of pads at each
  stub node (rfparts' C_NODE: two pads and the root), and 0.08 pF at each end pad.

**The stub lengths are unchanged.** filters.STUB_F stays 4.4/5.1/5.9/7.2 GHz, so gen/footprints.stub() keeps
9.38/8.09/6.99/5.73 mm.
- Retuning would help the section alone: 4.26/4.68/6.34/8.08 GHz (9.68/8.82/6.50/5.10 mm) raises its worst case
  over er 4.2-4.7 and the pads at 4.3-8 GHz from 31 to 49 dB.
- But it costs 0.15 dB at 1.875 GHz and 2.6 dB of return loss.
- No band needs it: the high band's 4.3-5.7 and 6.5-8 GHz are 15-18 dB past their masks at the worst board without
  it.

**The section alone**, between 50 ohm, from SW2's pad to LS5's last pad. Its worst of 400 boards varies the
board (PARTS_STABILITY.md section 4) and the inductors:

| alone, 50 ohm (dB) | 0.5 GHz | 1 GHz | 1.5 GHz | 1.875 GHz | 2.5 GHz | 3 GHz | 3.7 GHz | 4.3-5.7 GHz | 6.5-8 GHz |
|---|---|---|---|---|---|---|---|---|---|
| as drawn before: S21 | -0.34 | -1.17 | -2.09 | -2.67 | -3.08 | -2.53 | -1.20 | -12.6 | -19.7 |
| as drawn before: S11 / S22 | -11 / -11 | -6 / -6 | -4 / -4 | -3 / -3 | -3 / -3 | -4 / -4 | -6 / -6 |  |  |
| stub section: S21 | -0.11 | -0.22 | -0.37 | -0.46 | -0.68 | -1.62 | -8.77 | -42.7 | -42.8 |
| stub section: S11 / S22 | -24 / -25 | -18 / -18 | -15 / -15 | -14 / -15 | -13 / -13 | -7 / -8 | -1 / -2 |  |  |
| stub section, stubs retuned to 4.26/4.68/6.34/8.08 GHz (not adopted): S21 | -0.11 | -0.24 | -0.46 | -0.60 | -0.70 | -1.32 | -14.83 | -50.1 | -52.8 |
| stub section, stubs retuned to 4.26/4.68/6.34/8.08 GHz (not adopted): S11 / S22 | -24 / -25 | -17 / -17 | -13 / -13 | -12 / -12 | -12 / -13 | -8 / -10 | -0 / -1 |  |  |
| stub section, worst of 400 boards: S21 | -0.19 | -0.41 | -0.56 | -0.55 | -1.20 | -1.00 | -4.44 | -28.2 | -31.6 |
| stub section, worst of 400 boards: S11 / S22 | -17 / -17 | -13 / -13 | -12 / -12 | -13 / -13 | -8 / -9 | -5 / -6 | -0 / -2 |  |  |

### EM check needed (for the openEMS agent)

The circuit model above (`filters_bank.stub_section()`) is what the bank was fitted with. An openEMS model of the
section should check it against these:

- **Model scope.** From SW2's RFC pad to 1 mm past LS5, on JLC04161H-7628, with the CPWG, its via fence and L2,
  ports at both ends.
  - The inductors are lumped series L with a series R (Q) and a parallel C at the self-resonance (Murata's 8ZD
    table).
  - Better, if openEMS can take them, use Murata's S-parameters for LQW15AN2N2G8ZD and LQW15AN1N3C80D.
- **S21 and S11 against the model**, at er 4.4 and at 4.2 and 4.7:
  - S21 at 1, 1.5 and 1.875 GHz: model -0.22, -0.37, -0.46 dB;
  - return loss below 2 GHz: model 14-15 dB;
  - the four notch frequencies;
  - the worst rejection at 4.3-5.7 and 6.5-8 GHz: model 42.7 and 42.8 dB nominal; 28.2 and 31.6 dB worst of 400
    boards, the board varied (etch, laminate, mask move the notches).
- **The stubs' reference planes.**
  - The 0.64 mm pads stand 0.175 mm beyond the 0.29 mm track on each side. A stub's root now leaves a pad-to-pad
    copper island, not the line's edge.
  - If the stub's electrical length starts at the pad's edge, each notch rises by about 0.175 mm over its length:
    1.9 % (80 MHz) at 4.4 GHz, 3.1 % at 7.2 GHz.
  - Find the shift, and say whether gen/footprints.stub() should add the overhang to each stub's length.
- **The inductor pads' coupling to the stubs.**
  - The 0.29 mm root leaves the 0.44 mm of line between two pads, 0.075 mm from each pad's inner edge, so the
    junction is a pad-line-pad copper island with the root at its middle.
  - Each inductor's body ends about 0.35 mm from the stub roots' edges on either side.
  - Measure the junction's capacitance against the model's 0.15 pF a node, and any coupling from a winding into
    the first millimetre of the stubs beside it.
- **The fingers between the stubs.** The ground fingers and their vias (gen/routes.stub_finger_vias) start at the
  line's coplanar gap. That gap now has to clear 0.64 mm pads instead of a 0.29 mm track.
  - Each finger now ends against an inductor: the finger lies midway between two stubs, where the inductor
    stands.
  - Its first via (0.625 mm from the track's edge, a 0.45 mm pad) comes 0.26 mm, copper to copper, from the nearest
    inductor pad's corner. That is just over the 0.25 mm gap: confirm it in the DRC, and its effect in the EM.
  - Check that the fingers still isolate neighbouring stubs, as at 2.0 mm without inductors (sim/em_stubs: without
    the vias the 5.1 GHz notch sat 4.3 % low).
- **The inductors' mutual coupling.** Adjacent LQW15ANs on one line at 2.0 mm pitch are coaxial (their windings lie
  along the part), the strongest orientation. A coupling k of a few per cent between neighbours changes each
  section's inductance by about k. Report k, or the section's S21 with and without the neighbours.
- **The coplanar gap and ground round the pads.** Keep 0.25 mm from every pad and root to the coplanar ground, and
  keep L2 solid under the inductors. The model assumes both.
- **The two end transitions:** SW2's LFCSP RFC pad into the 1.0 mm line and LS1, and LS5 into the 470 ohm tap's node
  (the tap and the PE43711's pad add capacitance the model leaves at 0.08 pF).

## 9. Before and after the stub section

The bank before the stub section (the previous version of this document) against the bank as it stands. Nominal;
worst of 400 boards, in dB. The "before" column's Monte Carlo varied the parts only; the "after" column's also
varies the board, and has the audit's tightened high and low bands (PARTS_STABILITY.md).

### high band, 300-1500 MHz

| dB | before | with the stub section |
|---|---|---|
| pass 320-1450 MHz | -4.2; -5.3 | -3.4; -4.3 |
| pass 1450-1500 MHz | -5.5; -7.7 | -4.7; -7.3 |
| pass 300-1500 MHz | -5.5; -7.7 | -4.7; -7.3 |
| stop 1563.42-1587.42 MHz | -15.8; -10.2 | -18.0; -11.3 |
| stop 1559-1610 MHz | -14.4; -9.2 | -16.0; -10.0 |
| stop 2500-3700 MHz | -49.3; -44.8 | -49.9; -47.5 |
| stop 4300-5700 MHz | -51.8; -35.2 | -79.9; -61.1 |
| stop 6500-8000 MHz | -29.6; -17.9 | -59.8; -52.1 |
| stop 50-200 MHz | -19.9; -19.1 | -20.0; -19.0 |
| return loss 320-1480 MHz | 9.1; 7.6 | 11.4; 8.2 |
| output return loss 320-1480 MHz | 6.1; 5.1 | 8.4; 5.8 |
| mean pass-band loss | 2.96 | 2.62 |
| jack, typ part, 0 dB (dBm) | -17.7 | -17.4 |

### low band, 10-250 MHz

| dB | before | with the stub section |
|---|---|---|
| pass 10-250 MHz | -3.6; -4.3 | -3.9; -4.6 |
| pass 10-11 MHz | -1.8; -2.1 | -1.8; -2.1 |
| pass 240-250 MHz | -3.6; -4.3 | -3.9; -4.6 |
| stop 0.5-1.7 MHz | -79.8; -78.8 | -81.2; -80.2 |
| stop 1.7-3 MHz | -56.5; -55.4 | -57.9; -56.7 |
| stop 3-5 MHz | -32.0; -30.8 | -33.2; -31.8 |
| stop 290-300 MHz | -46.1; -42.5 | -47.4; -43.9 |
| stop 290-3000 MHz | -43.0; -41.3 | -47.4; -42.0 |
| stop 300-1500 MHz | -46.1; -42.8 | -47.4; -44.1 |
| stop 3000-8000 MHz | -42.1; -34.1 | -44.6; -38.5 |
| return loss 10-250 MHz | 11.4; 10.0 | 10.8; 9.5 |
| output return loss 10-250 MHz | 10.7; 9.5 | 10.4; 8.9 |
| mean pass-band loss | 1.69 | 1.76 |
| jack, typ part, 0 dB (dBm) | -15.7 | -15.8 |

### L band, 650-1950 MHz

| dB | before | with the stub section |
|---|---|---|
| pass 650-1450 MHz | -6.4; -9.7 | -5.2; -7.9 |
| pass 1750-1950 MHz | -6.0; -8.8 | -4.5; -5.7 |
| pass 650-700 MHz | -3.9; -4.8 | -2.7; -3.2 |
| stop 1559-1610 MHz | -35.8; -26.7 | -43.5; -32.4 |
| stop 2500-3700 MHz | -52.8; -42.3 | -49.6; -44.3 |
| stop 400-500 MHz | -35.7; -29.9 | -35.0; -29.3 |
| stop 0.5-500 MHz | -35.6; -29.9 | -35.0; -29.3 |
| stop 3700-4300 MHz | -46.3; -34.9 | -71.1; -51.3 |
| stop 4300-8000 MHz | -79.0; -63.5 | -77.0; -63.4 |
| return loss 650-1450 MHz | 8.8; 5.8 | 11.2; 7.1 |
| output return loss 650-1450 MHz | 4.4; 2.7 | 9.8; 7.0 |
| return loss 1750-1950 MHz | 13.8; 6.8 | 17.7; 10.3 |
| output return loss 1750-1950 MHz | 5.3; 3.5 | 12.4; 8.2 |
| mean pass-band loss | 4.10 | 3.14 |
| jack, typ part, 0 dB (dBm) | -19.9 | -19.0 |

### broadband, 10-1875 MHz

| dB | before | with the stub section |
|---|---|---|
| pass 10-1450 MHz | -5.4; -8.1 | -5.3; -9.6 |
| pass 1750-1875 MHz | -5.6; -7.2 | -4.6; -6.5 |
| pass 10-11 MHz | -1.6; -2.1 | -2.1; -2.6 |
| pass 200-1100 MHz | -3.1; -3.8 | -2.2; -2.8 |
| stop 1559-1610 MHz | -33.2; -25.7 | -34.0; -25.5 |
| stop 2500-3700 MHz | -34.6; -30.5 | -54.0; -44.0 |
| stop 0.5-1.7 MHz | -64.4; -63.2 | -70.6; -69.5 |
| stop 3700-4300 MHz | -44.2; -34.1 | -68.5; -48.6 |
| stop 4300-8000 MHz | -63.5; -52.6 | -99.0; -73.7 |
| return loss 10-1450 MHz | 9.6; 7.5 | 9.8; 6.4 |
| output return loss 10-1450 MHz | 5.9; 4.4 | 10.4; 8.2 |
| return loss 1750-1875 MHz | 12.2; 7.8 | 11.4; 8.1 |
| output return loss 1750-1875 MHz | 5.6; 4.3 | 11.9; 7.3 |
| mean pass-band loss | 2.20 | 1.90 |
| jack, typ part, 0 dB (dBm) | -17.3 | -16.9 |

## 10. What the rows do to each other

| selected | ripple dB / deg | other rows, worst dB | ripple, iso 10 dB worse | other rows, iso 10 dB worse |
|---|---|---|---|---|
| high band, 300-1500 MHz | 1.7e-04 / 2.2e-04 | -96.7 at 1522 MHz | 1.7e-03 | -76.7 |
| low band, 10-250 MHz | 7.7e-06 / 2.0e-05 | -96.1 at 1413 MHz | 7.7e-05 | -76.2 |
| L band, 650-1950 MHz | 4.8e-04 / 8.2e-04 | -88.5 at 2000 MHz | 4.8e-03 | -68.4 |
| broadband, 10-1875 MHz | 5.0e-04 / 9.0e-04 | -86.0 at 2020 MHz | 5.0e-03 | -66.0 |

The table compares the bank with the other three rows against the bank with them removed (their switch ports open).
- The nonreflective switches leave every pass band unchanged to 5e-4 dB.
- The other rows' combined contribution is -86 dB or less, and -66 dB or less with every isolation 10 dB worse than
  the data sheet's.
- The board's coupling between rows is the remaining risk, as in LOW_BAND.md section 4.
  - Where an outer row's jog passes 1.5 mm from the inner row's first bend, keep a via fence between them.
  - Run a fence along each row.

## 11. Levels at the jack

budget.py section 3, with each band's own pattern. Each line is the flip-flop's power into the balun (budget.py,
minimum and typical part) with these terms:
- **plus** the output feed's effect in the band (bias_lb.py's feed);
- **plus** the pattern's fraction in band;
- **less** budget.py's balun, tap, attenuator and ESD losses (2.7 dB) and the 10 dB pad;
- **less** the bank's loss, taken as the pattern's line powers weighted by |S21|^2 of the selected path.

dBm/MHz divides the in-band power by the whole band's width.

| band | pattern in band | bank loss on the pattern, dB | feed | jack, 0 dB: dBm (min / typ) | dBm/MHz (min / typ) | at 31.75 dB |
|---|---|---|---|---|---|---|
| high band, 300-1500 MHz | 66.0 % | 2.46 | -0.13 | -19.9 / -17.4 | -50.7 / -48.2 | -51.6 / -49.1 |
| low band, 10-250 MHz | 82.9 % | 1.76 | -0.20 | -18.3 / -15.8 | -42.1 / -39.6 | -50.0 / -47.5 |
| L band, 650-1950 MHz | 54.8 % | 3.37 | -0.08 | -21.5 / -19.0 | -52.7 / -50.2 | -53.3 / -50.8 |
| broadband, 10-1875 MHz | 71.4 % | 2.30 | -0.13 | -19.4 / -16.9 | -52.1 / -49.6 | -51.1 / -48.6 |

The patterns:
- **L band and broadband:** new 6000-bit patterns (onebit_spectra.design(), `build/pattern_lband_6000.txt` and
  `build/pattern_broad_6000.txt`), flat across the band, with their own notch over 1559-1610 MHz. The notch is
  22.5 dB under the mean line, at the top of the 17-20 dB the brief expected.
- **High band:** designed_6000.txt, with its L1/L2/L5 notches. 66.0 % is its power in 300-1500 MHz by onebit_spectra's
  line powers, which include the edge-speed roll-off; budget.py's 69.5 % has the bit shape only.
- **Low band:** bias_lb.py's pattern.

Against the PE4259s:
- the high band is 0.9 dB lower and the low band 0.6 dB lower;
- the stub section gave back 0.4 dB in the high band against the bank without it, 0.9 dB in the L band and 0.4 dB in
  the broadband.

## 12. Parts

Per channel; two channels double every count. Package and stock are JLCPCB's on 2026-11-22. The tolerance letters
are Murata's:
- inductors: G +-2 %, J +-5 %, B +-0.1 nH, C +-0.2 nH;
- capacitors: W +-0.05 pF, B +-0.1 pF, F +-1 %, G +-2 %, J +-5 %.

| band | parts | L / C | 0603 | distinct codes |
|---|---|---|---|---|
| high band | 15 | 5 / 10 | 0 | 13 |
| low band | 15 | 9 / 6 | 9 | 13 |
| L band | 29 | 13 / 16 | 0 | 23 |
| broadband | 30 | 15 / 15 | 2 | 21 |
| stub section (shared) | 5 | 5 / 0 | 0 | 2 |
| **bank** | **94 + 2 ADRF5040** | | | **59** (13 already in the PE4259 design) |

That is 64 more filter parts per channel than the PE4259 bank's 30, and 46 more codes to load, each an extended part
at JLCPCB.

The smallest stocks:
- LQW15AN26NG8ZD 26 nH: 1,051;
- GJM1555C1H1R1WB01D 1.1 pF: 1,257, three per channel;
- GJM1555C1H8R6WB01D 8.6 pF: 1,216 (the high band's C3).

LQW15AN2N2G8ZD (6,923 stocked) is used nine times per channel.

### high band, 300-1500 MHz

| # | role | value | tol. | part | LCSC | stock | size |
|---|---|---|---|---|---|---|---|
| C1 | series | 24 pF | +-1 % | GJM1555C1H240FB01D | C415394 | 24,099 | 0402 |
| L2 | shunt | 13 nH | +-2 % | LQW15AN13NG00D | C341684 | 46,099 | 0402 |
| C3 | series | 8.6 pF | +-0.05 pF | GJM1555C1H8R6WB01D | C2220884 | 1,216 | 0402 |
| L4 | shunt | 12 nH | +-2 % | LQW15AN12NG00D | C86128 | 36,683 | 0402 |
| C5 | series | 18 pF | +-1 % | GRM1555C1H180FA01D | C161534 | 74,641 | 0402 |
| C6 | shunt | 3.1 pF | +-0.05 pF | GJM1555C1H3R1WB01D | C2220915 | 28,147 | 0402 |
| L7 | trap (L parallel C, in series), L | 4.2 nH | +-2 % | LQW15AN4N2G80D | C412282 | 5,233 | 0402 |
| C7 | trap (L parallel C, in series), C | 1 pF | +-0.05 pF | GJM1555C1H1R0WB01D | C72134 | 23,222 | 0402 |
| C8 | shunt | 2.4 pF | +-0.05 pF | GJM1555C1H2R4WB01D | C88889 | 6,860 | 0402 |
| L9 | trap (L parallel C, in series), L | 2.2 nH | +-2 % | LQW15AN2N2G8ZD | C2041629 | 6,923 | 0402 |
| C9 | trap (L parallel C, in series), C | 3.9 pF | +-0.05 pF | GJM1555C1H3R9WB01D | C88893 | 8,615 | 0402 |
| C10 | shunt | 1.4 pF | +-0.05 pF | GJM1555C1H1R4WB01D | C2181496 | 10,310 | 0402 |
| L11 | trap (L parallel C, in series), L | 4.6 nH | +-2 % | LQW15AN4N6G80D | C412336 | 9,361 | 0402 |
| C11 | trap (L parallel C, in series), C | 1 pF | +-0.05 pF | GJM1555C1H1R0WB01D | C72134 | 23,222 | 0402 |
| C12 | shunt | 1 pF | +-0.05 pF | GJM1555C1H1R0WB01D | C72134 | 23,222 | 0402 |

15 parts (5 L, 10 C), 13 codes; ladder S(C1) P(L2) S(C3) P(L4) S(C5) P(C6) T(L7,C7) P(C8) T(L9,C9) P(C10) T(L11,C11) P(C12)

### low band, 10-250 MHz

| # | role | value | tol. | part | LCSC | stock | size |
|---|---|---|---|---|---|---|---|
| C1 | series | 270 pF | +-1 % | GRM1555C1H271FA01D | C161545 | 5,355 | 0402 |
| L2 | shunt | 650 nH | +-5 % | LQW18CNR65J0HD | C6584860 | 5,066 | 0603 |
| C3 | series | 180 pF | +-1 % | GRM1555C1H181FA01D | C161535 | 9,709 | 0402 |
| L4 | shunt | 650 nH | +-5 % | LQW18CNR65J0HD | C6584860 | 5,066 | 0603 |
| C5 | series | 330 pF | +-1 % | GRM1555C1H331FA01D | C710844 | 47,368 | 0402 |
| L6 | series | 22 nH | +-2 % | LQW18AN22NG00D | C84341 | 15,651 | 0603 |
| L7 | shunt arm, L (line side) | 58 nH | +-2 % | LQW18AN58NG80D | C2050377 | 2,784 | 0603 |
| C7 | shunt arm, C (to ground) | 5.1 pF | +-0.05 pF | GJM1555C1H5R1WB01D | C437506 | 17,010 | 0402 |
| L8 | series | 47 nH | +-2 % | LQW18AN47NG00D | C98076 | 32,047 | 0603 |
| L9 | shunt arm, L (line side) | 23 nH | +-2 % | LQW18AN23NG8ZD | C2042891 | 3,860 | 0603 |
| C9 | shunt arm, C (to ground) | 10 pF | +-1 % | GRM1555C1H100FA01D | C161520 | 37,183 | 0402 |
| L10 | series | 62 nH | +-2 % | LQW18AN62NG00D | C162649 | 7,608 | 0603 |
| L11 | shunt arm, L (line side) | 9.1 nH | +-2 % | LQW18AN9N1G80D | C2049208 | 1,685 | 0603 |
| C11 | shunt arm, C (to ground) | 12 pF | +-1 % | GJM1555C1H120FB01D | C161304 | 36,524 | 0402 |
| L12 | series | 47 nH | +-2 % | LQW18AN47NG00D | C98076 | 32,047 | 0603 |

15 parts (9 L, 6 C), 13 codes; ladder S(C1) P(L2) S(C3) P(L4) S(C5) S(L6) PS(L7,C7) S(L8) PS(L9,C9) S(L10) PS(L11,C11) S(L12)

### L band, 650-1950 MHz

| # | role | value | tol. | part | LCSC | stock | size |
|---|---|---|---|---|---|---|---|
| C1 | series | 47 pF | +-2 % | GJM1555C1H470GB01D | C3843411 | 5,742 | 0402 |
| L2 | shunt arm, L (line side) | 26 nH | +-2 % | LQW15AN26NG8ZD | C7295846 | 1,051 | 0402 |
| C2 | shunt arm, C (to ground) | 3.8 pF | +-0.05 pF | GJM1555C1H3R8WB01D | C2220864 | 1,764 | 0402 |
| C3 | series | 4.9 pF | +-0.1 pF | GJM1555C1H4R9BB01D | C2203129 | 7,888 | 0402 |
| L4 | shunt arm, L (line side) | 8 nH | +-2 % | LQW15AN8N0G8ZD | C1330566 | 7,499 | 0402 |
| C4 | shunt arm, C (to ground) | 33 pF | +-1 % | GRM1555C1H330FA01D | C162096 | 10,103 | 0402 |
| C5 | series | 3.9 pF | +-0.05 pF | GJM1555C1H3R9WB01D | C88893 | 8,615 | 0402 |
| L6 | shunt arm, L (line side) | 19 nH | +-2 % | LQW15AN19NG00D | C115489 | 8,251 | 0402 |
| C6 | shunt arm, C (to ground) | 7 pF | +-0.05 pF | GJM1555C1H7R0WB01D | C5646000 | 11,309 | 0402 |
| C7 | series | 16 pF | +-1 % | GJM1555C1H160FB01J | C3853959 | 49,221 | 0402 |
| L8 | series | 3.8 nH | +-2 % | LQW15AN3N8G80D | C412278 | 14,900 | 0402 |
| L9 | shunt arm, L (line side) | 1.5 nH | +-0.1 nH | LQW15AN1N5B00D | C18221 | 6,077 | 0402 |
| C9 | shunt arm, C (to ground) | 1.1 pF | +-0.05 pF | GJM1555C1H1R1WB01D | C88879 | 1,257 | 0402 |
| C10a | GNSS arm, coupling C | 1.1 pF | +-0.05 pF | GJM1555C1H1R1WB01D | C88879 | 1,257 | 0402 |
| L10 | GNSS arm, tank L | 2.2 nH | +-2 % | LQW15AN2N2G8ZD | C2041629 | 6,923 | 0402 |
| C10b | GNSS arm, tank C | 2.8 pF | +-0.05 pF | GJM1555C1H2R8WB01D | C527604 | 5,741 | 0402 |
| L11 | series | 7.1 nH | +-2 % | LQW15AN7N1G80D | C2043904 | 5,397 | 0402 |
| L12 | shunt arm, L (line side) | 1.5 nH | +-0.1 nH | LQW15AN1N5B00D | C18221 | 6,077 | 0402 |
| C12 | shunt arm, C (to ground) | 1 pF | +-0.05 pF | GJM1555C1H1R0WB01D | C72134 | 23,222 | 0402 |
| C13a | GNSS arm, coupling C | 1.2 pF | +-0.05 pF | GJM1555C1H1R2WB01D | C76899 | 84,372 | 0402 |
| L13 | GNSS arm, tank L | 2.2 nH | +-2 % | LQW15AN2N2G8ZD | C2041629 | 6,923 | 0402 |
| C13b | GNSS arm, tank C | 3.1 pF | +-0.05 pF | GJM1555C1H3R1WB01D | C2220915 | 28,147 | 0402 |
| L14 | series | 6.5 nH | +-2 % | LQW15AN6N5G80D | C6217566 | 8,734 | 0402 |
| L15 | shunt arm, L (line side) | 4 nH | +-2 % | LQW15AN4N0G80D | C412280 | 1,367 | 0402 |
| C15 | shunt arm, C (to ground) | 0.8 pF | +-0.05 pF | GJM1555C1HR80WB01D | C88902 | 211,010 | 0402 |
| C16a | GNSS arm, coupling C | 1.3 pF | +-0.05 pF | GJM1555C1H1R3WB01D | C88880 | 18,495 | 0402 |
| L16 | GNSS arm, tank L | 2.2 nH | +-2 % | LQW15AN2N2G8ZD | C2041629 | 6,923 | 0402 |
| C16b | GNSS arm, tank C | 2.8 pF | +-0.05 pF | GJM1555C1H2R8WB01D | C527604 | 5,741 | 0402 |
| L17 | series | 2.2 nH | +-2 % | LQW15AN2N2G8ZD | C2041629 | 6,923 | 0402 |

29 parts (13 L, 16 C), 23 codes; ladder S(C1) PS(L2,C2) S(C3) PS(L4,C4) S(C5) PS(L6,C6) S(C7) S(L8) PS(L9,C9) PCT(C10a,L10,C10b) S(L11) PS(L12,C12) PCT(C13a,L13,C13b) S(L14) PS(L15,C15) PCT(C16a,L16,C16b) S(L17)

### broadband, 10-1875 MHz

| # | role | value | tol. | part | LCSC | stock | size |
|---|---|---|---|---|---|---|---|
| C1 | series | 470 pF | +-1 % | GRM1555C1H471FA01D | C117605 | 2,764 | 0402 |
| L2 | shunt | 650 nH | +-5 % | LQW18CNR65J0HD | C6584860 | 5,066 | 0603 |
| C3 | series | 180 pF | +-1 % | GRM1555C1H181FA01D | C161535 | 9,709 | 0402 |
| L4 | shunt | 650 nH | +-5 % | LQW18CNR65J0HD | C6584860 | 5,066 | 0603 |
| C5 | series | 680 pF | +-1 % | GRM1555C1H681FA01D | C782153 | 1,689 | 0402 |
| L6 | series | 4.8 nH | +-2 % | LQW15AN4N8G80D | C412338 | 3,529 | 0402 |
| L7 | shunt arm, L (line side) | 2.8 nH | +-2 % | LQW15AN2N8G80D | C412270 | 7,731 | 0402 |
| C7 | shunt arm, C (to ground) | 0.6 pF | +-0.05 pF | GJM1555C1HR60WB01D | C88901 | 19,422 | 0402 |
| C8a | GNSS arm, coupling C | 0.6 pF | +-0.05 pF | GJM1555C1HR60WB01D | C88901 | 19,422 | 0402 |
| L8 | GNSS arm, tank L | 2.2 nH | +-2 % | LQW15AN2N2G8ZD | C2041629 | 6,923 | 0402 |
| C8b | GNSS arm, tank C | 0.8 pF | +-0.05 pF | GJM1555C1HR80WB01D | C88902 | 211,010 | 0402 |
| L9 | series | 3.7 nH | +-2 % | LQW15AN3N7G80D | C412277 | 21,215 | 0402 |
| L10 | shunt arm, L (line side) | 3.3 nH | +-2 % | LQW15AN3N3G8ZD | C1330610 | 9,774 | 0402 |
| C10 | shunt arm, C (to ground) | 0.9 pF | +-0.05 pF | GJM1555C1HR90WB01D | C161350 | 15,380 | 0402 |
| C11a | GNSS arm, coupling C | 1.1 pF | +-0.05 pF | GJM1555C1H1R1WB01D | C88879 | 1,257 | 0402 |
| L11 | GNSS arm, tank L | 2.4 nH | +-2 % | LQW15AN2N4G80D | C412266 | 8,892 | 0402 |
| C11b | GNSS arm, tank C | 2.4 pF | +-0.05 pF | GJM1555C1H2R4WB01D | C88889 | 6,860 | 0402 |
| L12 | series | 5.8 nH | +-2 % | LQW15AN5N8G80D | C5143747 | 3,404 | 0402 |
| L13 | shunt arm, L (line side) | 1.8 nH | +-0.2 nH | LQW15AN1N8C00D | C703123 | 10,343 | 0402 |
| C13 | shunt arm, C (to ground) | 1 pF | +-0.05 pF | GJM1555C1H1R0WB01D | C72134 | 23,222 | 0402 |
| C14a | GNSS arm, coupling C | 1.2 pF | +-0.05 pF | GJM1555C1H1R2WB01D | C76899 | 84,372 | 0402 |
| L14 | GNSS arm, tank L | 2.4 nH | +-2 % | LQW15AN2N4G80D | C412266 | 8,892 | 0402 |
| C14b | GNSS arm, tank C | 2.9 pF | +-0.05 pF | GJM1555C1H2R9WB01D | C2220838 | 3,309 | 0402 |
| L15 | series | 6 nH | +-0.2 nH | LQW15AN6N0C10D | C412354 | 2,286 | 0402 |
| L16 | shunt arm, L (line side) | 1.8 nH | +-0.2 nH | LQW15AN1N8C00D | C703123 | 10,343 | 0402 |
| C16 | shunt arm, C (to ground) | 0.8 pF | +-0.05 pF | GJM1555C1HR80WB01D | C88902 | 211,010 | 0402 |
| C17a | GNSS arm, coupling C | 1.2 pF | +-0.05 pF | GJM1555C1H1R2WB01D | C76899 | 84,372 | 0402 |
| L17 | GNSS arm, tank L | 2.2 nH | +-2 % | LQW15AN2N2G8ZD | C2041629 | 6,923 | 0402 |
| C17b | GNSS arm, tank C | 2.9 pF | +-0.05 pF | GJM1555C1H2R9WB01D | C2220838 | 3,309 | 0402 |
| L18 | series | 2.4 nH | +-2 % | LQW15AN2N4G80D | C412266 | 8,892 | 0402 |

30 parts (15 L, 15 C), 21 codes; ladder S(C1) P(L2) S(C3) P(L4) S(C5) S(L6) PS(L7,C7) PCT(C8a,L8,C8b) S(L9) PS(L10,C10) PCT(C11a,L11,C11b) S(L12) PS(L13,C13) PCT(C14a,L14,C14b) S(L15) PS(L16,C16) PCT(C17a,L17,C17b) S(L18)

## 13. Row assignment

The high band's row is fixed (power-up). Swapping the low band and the broadband would do two things:
- put the broadband's GHz path on an inner row, 16 mm less line;
- let the low band's 0603 ladder use an outer row's longer run (D 19.5 mm instead of 21.5).

Evaluated with the ladders as fitted, the swap makes the broadband 0.05 dB better on average. That is too little to
redraw the rows. **No swap is recommended.**

What does matter is where each row's arms go. The PS and PCT arms reach 3.5-4.5 mm sideways, and the rows are
6.5 mm apart. Give each gap one row's arms:
- the high band's outward (-x);
- the low band's into the centre gap;
- the L band's into the gap toward the broadband;
- the broadband's outward (+x).

That leaves about 1.5 mm in each gap for a via fence.

## 14. Open

- **The EM check of the stub section (section 8).** Above all, the stubs' reference planes at the wider inductor
  pads.
- **ADI's S-parameters.** Fetch them by browser from the ADRF5040 product page and rerun: the reflections' phases
  here are a model's.
- **The inductor models.** The stub section uses Murata's self-resonances; the ladders keep filters.py's generic,
  pessimistic ones. Refitting with Murata's would change the ladders' stop bands above 3 GHz, for the better.
- **Where the fill goes.** The fits split it equally between the row's ends; putting it at one end was not tried.
- **The ADRF5040's -3.3 V supply and its control sequencing (section 1).** The schematic needs both.
- **Margins at the limit:**
  - the L band's 400-500 MHz is 29.3 dB at the worst board (30 asked);
  - the high band's 2.5-3.7 GHz is 49.9 dB nominal (50 asked);
  - the broadband's GNSS stop band is 25.5 dB at the worst board (25 asked).
- **Measure the switches' isolation and the rows' coupling with all four ladders fitted.**
