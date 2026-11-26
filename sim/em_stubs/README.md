# EM check of the printed stub cluster (TL201-TL204, TL301-TL304)

Part 1 (below): the four stubs side by side on the line, as first placed.  [Part 2](#part-2-the-stub-section-with-series-inductors-as-built):
the stub section as built, behind SW2, with series inductors between the stubs.

openEMS 0.37, 2026-11-22.  The question: after the lumped low-pass, `sim/filters.py` hangs four open quarter-wave
stubs (4.4, 5.1, 5.9, 7.2 GHz) on the output line to add rejection at 4.3-5.7 GHz and above.  `gen/placement.py`
puts them side by side on one side of the line at a 1.19 mm pitch (0.9 mm between neighbours, a 0.40 mm ground
finger of top pour between each pair).  Does that spacing detune the stopband?

**Yes.**  As placed, the stubs couple through the ground fingers between them (a stub, a finger grounded at its far
end, a stub: an interdigital coupled-resonator section).  The 5.1 GHz notch disappears, the 4.4 GHz notch moves
down 4.6 % and loses 7.5 dB of depth, the 5.9 and 7.2 GHz notches move up 1.9 % and 3.0 %, and the stubs pass
4.4-5.0 GHz at only -7 to -14 dB and peak at -12 dB at 6.14 GHz.  In the whole filter (the fitted lumped ladder
followed by the stubs) the worst rejection in 4.3-5.7 GHz goes from -43.4 dB (the same stubs uncoupled) to -34.7 dB,
in 6.5-8.0 GHz from -33.5 to -24.6 dB (fails filters.py's -30 dB mask), and in 4.3-7.5 GHz from -22.9 to -12.9 dB.
Both of the brief's criteria (3 % of notch shift, 6 dB of rejection) are exceeded.

**Recommendation: change the pitch to 2.0 mm and put vias down the ground fingers; keep the lengths.**  2.0 mm is
the 50 ohm line between stubs that `filters.py` designed with (`STUB_GAP_MM`); the layout's 1.19 mm costs 12-20 dB
in 4.3-5.7 GHz and 10 dB in 6.5-8 GHz even with ideal, uncoupled stubs, because the lumped ladder was fitted to the
2.0 mm cascade.  At 2.0 mm the fingers are 1.21 mm wide, room for a 0.25/0.45 mm via (0.38 mm clear of each
clearance) at the line end of each finger and every 1.2 mm along it.  Checked in openEMS with solder mask: notches
within 1.0 % of the uncoupled stubs, and the whole filter at -55.5 dB across 4.34-5.7 GHz (filters.py's design:
-49.1; as placed: -34.7), -41.1 dB in 6.5-8 GHz (design -41.3), -33.1 dB in 5.7-6.5 GHz (design -32.5) and -52.7 dB in
2.5-3.7 GHz (design -51.9).  The one place 4.3-5.7 GHz misses -50 dB is a 10 MHz-wide peak of the lumped ladder's
own at 4.315 GHz (-43.9 dB with the fix, -40.7 dB in the design itself).  The cost is 3 x 0.81 = 2.43 mm more line,
which the chain does not have today (the attenuator's courtyard ends at y 71.5 and R209's starts at y 71.9).  The
2.0 mm pitch alone, without the finger vias, gets the whole filter nearly as far (-48.0, -40.0, -30.7, -52.4 dB in
the same bands) but leaves the 5.1 GHz notch pulled 4.3 % low; the finger vias alone, at 1.19 mm, take the coupling
out but leave the 1.19 mm pitch's own loss (-22.2 dB in 5.7-6.5 GHz).

The lengths need no retune on a board with solder mask over the stubs (the footprint puts them under the mask): each
stub alone resonates 1.2-1.6 % below its target, inside what the mask's own uncertainty moves it.  Without mask they
would sit 4.7-5.0 % high (the line's er_eff is 3.0 bare, not filters.py's 3.3, and 3.4 under mask).

![S21](s21_coupled_vs_ideal.png)

## The model

`stubs_em.py`, 2.5D after CostasLink's `sim/launch/launch_cl.py`:

- In1, a solid plane under F.Cu, is the z-min PEC boundary.  0.2104 mm of 7628, er 4.4 (`sim/rf_lines.py`), tan d
  0.02 as a fixed conductivity set at 5.5 GHz.  F.Cu 35 um thick (PEC boxes): zero-thickness copper would put the
  line at 59 ohm.
- The line 0.29 mm wide, 0.25 mm gaps to the top pour, 26 mm long.  The stubs 0.29 mm wide from the line's edge,
  9.38, 8.09, 6.99, 5.73 mm (gen/footprints.stub(), `round(filters.stub_len(f), 2)`), at TL201-TL204's places from
  `build/placement.json` (TL201 = 4.4 GHz nearest the filter, from the footprints in the .kicad_pcb).
- The pour fills F.Cu with 0.25 mm clearance round the line and every stub, which leaves the 0.40 mm fingers, joined
  to the pour only beyond the shorter neighbour's tip, as the board's fill does.  Vias (one-cell PEC posts, In1 to
  F.Cu): the fence at +-0.845 mm every 1.2 mm, and a 2.4 x 1.2 mm stitching grid on the rest of the pour; none within
  0.40 mm of a clearance, so the stub side has no fence where the stubs leave the line.  Removing the stitching
  within 3 mm of a stub (the board has almost none there) moves its notch by under 0.05 %.
- Solder mask (`--mask`, the board as built): er 3.8 filling the clearances and 15 um over everything.  It moves
  every stub down 5.9 %; without it the line is 55.3 ohm and er_eff 3.02, with it 53.1 ohm and 3.40 (rf_lines.py's
  formula: 49.8 ohm, 3.13).
- MSL ports at both ends (openEMS's MSL_NotchFilter set-up), their current probes widened to enclose the 35 um strip;
  8-cell PMLs at the four sides, a PEC lid 4 mm up (an 8 mm lid or an open MUR top moves a notch < 0.05 %).
- Not modelled: the detector tap's R207 pad beside TL201, C217 and R208 on the outer side, copper loss (the notches
  are a few dB optimistic, the same for every curve), the pour's real (sparser) stitching beyond the stubs.

Mesh (coarse, the one used): 0.06 mm edge resolution across the line and stubs (openEMS's third rule at every edge),
0.2 mm along the stubs, 0.3 mm along the plain line, 4 cells in the prepreg; 0.7-0.9 M cells, 1-3 minutes a run.
Two traps found on the way, both fixed in the script: fence vias left inside the x PMLs made every run go unstable
after ~170k steps; and a mesh line the smoother put between a third-rule pair moved openEMS's snapped copper edge,
making some stubs 0.31 mm wide and others 0.25 mm, which moved their resonance 6 % with position (`clean()` now
removes such lines).

## Method

- Each run is renormalised to the line's own impedance (the thru run's port Z) and divided by the thru's S21, so
  what is left is the stubs alone, the way filters.py's model sees them (stub and line the same impedance).
- **Ideal**: filters.py's `stubs()` (er_eff 3.3, Z0 50, open stubs Y = tanh(gamma l)/Z0) with the 1.19 mm pitch as
  the line between stubs, and the FDTD's dielectric loss for the notch depths.
- **EM uncoupled**: each stub simulated alone at its own place (single1-4); its shunt admittance extracted
  (S21 = 2/(2 + y)) and the four cascaded with EM line sections at the pitch.  The difference between this and the
  four together is the coupling and nothing else.
- **Whole filter**: the EM cluster's ABCD, from two runs (port 1 driven, port 2 driven: no reference impedance
  enters), the line from each port plane to the outer stubs de-embedded with the thru's own line, put in place of
  `filters.stubs()` in `filters.build()` with the fitted values in `build/filter_design.json`.
- Notch depths and rejection from the lossy runs; pass-band loss from lossless runs (a fixed conductivity is a loss
  tangent of 0.37 at 0.3 GHz).  Rejection lost is taken window by window (each 200 MHz window's worst |S21|, the floor
  between notches), not at the bottom of a notch.

## Results (solder mask, the board as built; bare-board figures in brackets)

### The stubs alone

| | 4.4 GHz stub | 5.1 GHz stub | 5.9 GHz stub | 7.2 GHz stub |
|---|---|---|---|---|
| ideal (filters.py, 1.19 mm, same loss) | 4.405 GHz, -26.4 dB | 5.108, -32.2 | 5.899, -33.1 | 7.199, -45.3 |
| EM, each alone | 4.346 (4.620) | 5.035 (5.351) | 5.819 (6.187) | 7.088 (7.536) |
| EM uncoupled, cascaded | 4.352, -26.4 | 5.043, -32.3 | 5.819, -34.0 | 7.087, -45.6 |
| **EM as placed** | **4.153, -18.9 (-4.6 %)** | **none** | **5.928, -26.1 (+1.9 %)** | **7.302, -40.9 (+3.0 %)** |
| bare board as placed | 4.433, -18.8 (-4.1 %) | none | 6.316, -29.7 (+2.1 %) | 7.709, -42.3 (+2.3 %) |
| 2.0 mm pitch + finger vias | 4.362, -27.4 (+0.4 %) | 5.038, -39.2 (0.0 %) | 5.802, -43.3 (-0.4 %) | 7.012, -47.6 (-1.0 %) |

(percentages against the EM uncoupled stubs at the same pitch)

| worst \|S21\|, stubs alone | 2.5-3.7 GHz | 4.3-5.7 GHz | 5.7-7.5 GHz | rejection lost (200 MHz windows) |
|---|---|---|---|---|
| ideal, 1.19 mm | -4.6 dB | -13.2 | -23.2 | |
| EM uncoupled | -4.4 | -14.0 | -23.6 | |
| **EM as placed** | **-4.8** | **-7.2** | **-12.3** | **12.2 dB at 5.05 GHz** (bare: 13.9 dB at 5.40) |
| 2.0 mm pitch | -1.7 | -19.4 | -26.5 | 9.2 dB at 5.05 GHz (the 5.1 GHz notch pulled -4.3 %) |
| 1.19 mm, finger vias | -4.5 | -15.3 | -21.7 | 6.9 dB at 7.10 GHz (the 7.2 GHz notch -1.5 %) |
| 2.0 mm, finger vias | -1.8 | -16.3 | -26.1 | 4.8 dB at 7.10 GHz |

The worst point in 4.3-5.7 GHz is the 4.3 GHz edge, below the first notch: the stubs alone are not a 4.3-5.7 GHz
stopband, the lumped ladder carries the edge.

### Pass band (lossless, stubs alone)

| insertion loss, stubs alone | 0.3 GHz | 1.0 GHz | 1.5 GHz | 1.575 GHz | shunt C at 0.3 GHz |
|---|---|---|---|---|---|
| ideal: filters.py stubs, 1.19 mm | 0.13 dB | 1.22 dB | 2.35 dB | 2.52 dB | 3.66 pF |
| ideal: filters.py as designed, 2.0 mm | 0.13 | 1.16 | 2.08 | 2.21 | 3.65 |
| EM uncoupled, 1.19 mm | 0.11 | 1.14 | 2.22 | 2.40 | 3.27 |
| **EM as placed** | **0.12** | **1.20** | **2.35** | **2.54** | **3.35** |
| EM, 2.0 mm pitch, finger vias | 0.13 | 1.13 | 2.04 | 2.18 | 3.36 |

Here the stubs are a shunt capacitor (3.4 pF) the ladder was fitted to absorb, so what matters is that it matches
the ideal model's: as placed it does to 0.02 dB at every frequency asked (bare board: 0.11, 1.08, 2.13, 2.30 dB
against 0.13, 1.22, 2.35, 2.52).  Coupling does nothing in the pass band.  With the fix, the whole filter (lossless
EM) is -1.71 dB worst across 320-1450 MHz (design -1.75), -3.86 dB across 1450-1500 MHz (-3.94), 9.5 dB return loss
(9.1) and -18.9 dB at L1 (-19.3).

### The whole filter (filters.py's fitted ladder + each stub section, lossy, 5 MHz grid)

| worst \|S21\| | 2.5-3.7 GHz (mask -50) | 4.3-5.7 GHz (-50) | 4.34-5.7 GHz | 5.7-6.5 GHz (none) | 6.5-8.0 GHz (-30) |
|---|---|---|---|---|---|
| filters.py as designed (2.0 mm, ideal) | -51.9 dB | -40.7 | -49.1 | -32.5 | -41.3 |
| ideal stubs at 1.19 mm | -57.2 | -28.7 | -28.7 | -21.3 | -31.6 |
| EM uncoupled, 1.19 mm | -57.0 | -43.4 | -45.9 | -22.9 | -33.5 |
| **EM as placed** | **-57.4** | **-34.7** | **-34.7** | **-12.9** | **-24.6** |
| EM, 2.0 mm pitch | -52.4 | -45.1 | -48.0 | -30.7 | -40.0 |
| EM, 1.19 mm, finger vias | -57.0 | -41.7 | -49.8 | -22.2 | -33.6 |
| **EM, 2.0 mm, finger vias** | **-52.7** | **-43.9** | **-55.5** | **-33.1** | **-41.1** |

4.34-5.7 GHz leaves out the lumped ladder's own 10 MHz-wide peak at 4.315 GHz, which sets the 4.3-5.7 figure in
every row but the as-placed one (whose worst point, -34.7 dB at 5.44 GHz, is the coupling's).  Bare board: as placed
-26.5 / -18.7 dB in 4.3-5.7 / 6.5-8 GHz, 2.0 mm pitch -33.2 / -40.1.

Two things this table shows besides the coupling.  First, the design's own -49.1 dB in 4.3-5.7 GHz
(`build/filter_design.json`) is -40.6 dB on a 1 MHz grid: a 10 MHz-wide peak at 4.315 GHz falls between the points of
filters.py's 20 MHz grid above 2 GHz.  Second, the line between the stubs matters by itself: the same ideal stubs at
1.19 mm instead of 2.0 mm lose 12 dB in 4.3-5.7 GHz (20 dB away from that peak) and 10 dB in 6.5-8 GHz.  Refitting the ladder to 1.19 mm
(`filters.design()` with `STUB_GAP_MM = 1.19`) gets the stopbands back (-44.2 and -33.9 dB on filters.py's grid) but
at -12.6 dB at L1 (now -16.4) and 7.8 dB return loss (now 9.1), with 12 of the 15 values changed: worse than moving
the stubs.

### The other fixes the brief listed

- (ii) Alternating sides: not run.  Only the 7.2 GHz stub fits outside, C217 (5.75, 62.35) sits there beside the
  cluster, and the three inward stubs would still have fingers between them; the finger vias take the coupling out
  without moving parts.
- (iii) Retuned lengths at the current pitch: no retune recovers the 5.1 GHz notch the coupling removes, and with mask
  the lengths are already within 1.6 %.  A bare-board retune (lengths x 1.05, 9.85/8.49/7.33/6.00 mm, er_eff 3.0) was
  run at 2.0 mm to check the model's tuning: notches at 4.436/4.958/5.925/7.202 GHz.

## Convergence

Coarse (0.06 mm edges, 4 cells in the prepreg) against fine (0.03 mm, 8 cells, 0.1 mm along the stubs), bare
board, lossy:

| | coarse | fine |
|---|---|---|
| line | 55.3 ohm, er_eff 3.018 | 54.7 ohm, er_eff 2.986 |
| 4.4 GHz stub alone | 4.620 GHz (0.46 M cells) | 4.646 GHz (1.15 M cells) |
| 7.2 GHz stub alone | 7.536 GHz | 7.583 GHz |
| as placed | 4.433, 6.316, 7.709 GHz, worst 4.3-5.7 GHz -7.2 dB (0.73 M cells) | 4.445, 6.350, 7.764 GHz, -7.0 dB (2.12 M cells) |

Everything moves up 0.3-0.6 % together (the line's er_eff), and the coupling does not move: the first notch sits
4.05 % below its stub alone on the coarse mesh and 4.33 % on the fine one; depths agree to 0.3 dB.  An extra-fine
thru (0.015 mm edges, 12 cells) gave 54.1 ohm and er_eff 2.98, so the coarse mesh's absolute frequencies are about
0.7 % low and the coarse mesh is the one used.

## Reproducing

```bash
cd sim/em_stubs
export EM_SCRATCH=/tmp                                          # openEMS's working files
./run_all.sh                                                    # bare board: thru, placed, single1-4
OPTS=--mask ./run_all.sh                                        # the same with solder mask (the board as built)
OPTS=--mask LOSSES=0.02 ./run_all.sh pitch2.0 placed+fv         # the fixes
OPTS=--mask ./run_all.sh pitch2.0+fv                            # the recommended one, lossy and lossless
MESHES=fine LOSSES=0.02 ./run_all.sh thru placed single1 single4    # the convergence check (bare)
PY=~/.local/micromamba/envs/em/bin/python
$PY analyse.py --mask --fix pitch2.0 placed+fv pitch2.0+fv --plot-fix pitch2.0+fv     # the figure, out/summary_coarse_mask.json
$PY analyse.py --modes loss --fix pitch2.0 placed+fv --plot /tmp/bare.png              # bare board, out/summary_coarse.json
$PY tables.py                                                   # the pass-band and convergence tables
```

(`run_all.sh` runs everything but the single stubs from both ports; the as-placed lossless port-2 run, which rings
for 50 ns through the undamped fingers, is not needed by any table here.)  `em-env` is not on this machine; the
environment is `~/.local/micromamba/envs/em` (openEMS 0.37, CSXCAD, scikit-rf).  One run at a time: openEMS's threads
spin, and two runs sharing the 16 cores ran 30x slower than one.

- `stubs_em.py` the model; cases `thru`, `placed`, `single1`-`4`, `pitch<p>[:L1,..]`, `retune:L1,..`, `stub:dx,L`,
  modifiers `+fv` (finger vias), `+nof` (no fingers); options `--mask`, `--tand 0`, `--excite 2`, `--sparse`.
- `analyse.py` the comparison, the tables (stdout, `out/report_coarse*.txt`, `out/summary_coarse*.json`), the plot.
- `tables.py` the pass-band and convergence tables above.
- `out/*.npz` each run's port voltages and currents, a few hundred kB each (openEMS's own files stay in
  `EM_SCRATCH`).

---

# Part 2: the stub section with series inductors, as built

openEMS, 2026-11-22.  sim/FILTER_BANK.md section 8 moved the stubs behind the outgoing band switch and put an 0402
inductor in the line before, between and after them: SW2 RFC -> LS1 1.3 nH -> TL 4.4 GHz -> LS2 2.2 nH -> TL 5.1 ->
LS3 2.2 nH -> TL 5.9 -> LS4 2.2 nH -> TL 7.2 -> LS5 1.3 nH, Murata LQW15AN, stubs at 2.0 mm with vias down the
fingers.  This part checks channel A's section (U207, L292-L296, TL201-TL204) as the board has it, against
filters_bank.py's model of it, and works through section 8's "EM check needed" list.

**The pass band and the match are as modelled; the stop band is, up to 6 GHz, and is not above it.**

- **Pass band** (50 ohm, the lossless EM plus the model's own losses): S21 -0.21 dB at 1 GHz and -0.45 dB at
  1.875 GHz (model -0.23 and -0.47); return loss below 2 GHz 14.7 dB at SW2's side and 14.8 dB at the tap's (model
  14.3 and 14.8).  The geometry alone moves S21 by 0.04 dB at most.
- **The stubs' notches:** each stub alone in the section resonates 1.2-1.6 % below its STUB_F, as in part 1 with
  mask (TL201 4.347 GHz, TL204 7.083 GHz; TL202 and TL203 5.035 and 5.819 GHz there).  The pad island moves them
  by +0.21 % and -0.04 % against the same stub off a plain line: **a stub's length starts at the line's edge, as
  gen/footprints.stub() draws it; it needs no overhang term**, and section 8's 1.9-3.1 % does not happen.
- **4.3-5.7 GHz:** worst -43.8 dB (model -42.8).  **6.5-8 GHz: worst -28.8 dB (model -42.8), 14 dB short.**  Two
  causes, both tested: from 5 to 7.3 GHz a floor at -55 to -43 dB, which is the pour on the outer side, unstitched
  for 13 mm to the board edge (a fence along the section takes it down 8-12 dB); above 7.5 GHz the section's upper
  skirt, which the model's exact 7.2 GHz stub and its 0.15 pF nodes put higher than the board's 7.08 GHz stub and
  0.25 pF nodes do (8.0 GHz, the band's edge, is the worst point).
- **The finger vias are what make the section work** (without them 4.3-5.7 GHz is -17 dB, not -44), and they are
  enough as built: moving each finger's first via from 0.995 to 0.85 mm from the line's centre changes nothing
  (0.3 dB).  They stand 0.48 mm, copper to copper, from the nearest inductor pad, not the 0.26 mm section 8 feared.
- **The inductors' mutual coupling is negligible:** k = 0.0026 between neighbours (M 0.006 nH), 0.0004 to the next
  but one, 0.004 nH from a winding into the first millimetre of the stub beside it; in the model they move S21 by
  0.002 dB in the pass band and the notches by 0.1-0.2 %.

**Changes (numbers for gen/):** (1) a via fence along the section's outer side, the one change the EM says the
board needs; (2) TL204 shortened from 5.73 to 5.14 mm, if the 6.5-8 GHz margin is wanted: with both, 6.5-8 GHz is
-38.1 dB (as built -28.5 on the same measure) for 0.05 dB more loss at 1.875 GHz and about 1 dB less return loss.
Positions below.

![section](section_s21_s11.png)

## The model (section_em.py)

- The copper from a copy of hardware/DroneChirp-TXR.kicad_pcb (19:27): the line 0.29 mm wide, broken under each
  inductor; the inductors' pads 0.59 x 0.64 mm on 0.97 mm centres; the stubs from the footprints' polygons (9.38,
  8.09, 6.99, 5.73 mm from the line's edge, at y 103.64 + 2k); the 0.075 mm slots between each stub root and the pads
  beside it left open, as drawn.  Local coordinates: x along the line from SW2's RFC pad centre (board y - 100.748),
  y toward the stubs (board x - 39.0).
- The pour out to the board edge (x 25.3; a PMC wall at 25.0), less 0.25 mm round the copper: 0.395 mm from the
  centre along the bare line, 0.57 mm along the pads (the fill's 0.44-0.48 mm dips between pads on the outer side
  are left at 0.57), 0.25 mm round the stubs; In1 solid (it is, under the whole section).  Every ground via of the
  board in the window: the finger vias (first at 0.995 mm from the line's centre, then every 1.2 mm), the row
  by the switch at y 100.4, the few round the tap.  There is no via fence along the section on either side; the pour
  outside it, 13 mm to the board edge, has no via within 9 mm of the line between y 101 and 111.
- SW2 replaced by a fenced 50 ohm lead-in, its plane at the RFC pad's centre; the line continues 1.0 mm past LS5's
  outer pad to the second plane (the 470 ohm tap and the PE43711's pad are not modelled).
- Each inductor as a lumped L in parallel with the C that puts its self-resonance at Murata's minimum (15.5 GHz
  for 2.2 nH, 18 GHz for 1.3 nH), lossless, across its pads' 0.38 mm gap.  The winding's loss is put back from the
  circuit model (the pass-band numbers below are the lossless EM plus the model's own loss).
- Stack, mask, copper and loss as part 1 (mask er 3.8, tan d 0.02 at 5.5 GHz); open top (MUR, 2.75 mm up); 0.04 mm
  edge resolution, 0.2 mm along the stubs; 1.27 M cells, 3-4 minutes a run on a free machine.

Three traps on the way: openEMS's series R-L lumped element went unstable here (the first run's port voltages grew
to 1e7, and a one-inductor test held its energy and grew), so the inductors are parallel L-C elements, which are
stable (a test's port signals decayed to -67 dB); a PEC lid, which part 1 used, is replaced by an open top (it made
no difference here, unlike what it could have done); and the section must be compared against a thru of the same
domain, since the line on this mesh is 52.0 ohm, er_eff 3.47 (part 1's coarser mesh: 53.1 ohm, 3.40).

## Results

### Pass band and match (50 ohm, between SW2's RFC pad centre and 1.0 mm past LS5)

| dB | 0.5 GHz | 1 GHz | 1.5 GHz | 1.875 GHz | 2.5 GHz | 3 GHz | 3.7 GHz |
|---|---|---|---|---|---|---|---|
| S21, model (filters_bank.py) | -0.12 | -0.23 | -0.39 | -0.47 | -0.71 | -1.64 | -8.80 |
| S21, openEMS (lossless + the model's losses) | -0.11 | -0.21 | -0.36 | -0.45 | -0.69 | -1.63 | -9.78 |
| S21, lossless: model / openEMS | -0.02 / -0.01 | -0.07 / -0.05 | -0.15 / -0.13 | -0.17 / -0.15 | -0.26 / -0.24 | -1.02 / -1.01 | -7.85 / -8.83 |
| S11, model | -24.0 | -17.6 | -14.7 | -14.3 | -12.6 | -7.0 | -1.1 |
| S11, openEMS | -27.2 | -19.2 | -15.4 | -14.8 | -12.6 | -6.8 | -0.6 |

Return loss below 2 GHz: openEMS 14.7 dB (S11) and 14.8 dB (S22), model 14.3 and 14.8.  The model fitted to the
lossless EM over 0.3-2.5 GHz wants 0.25 pF at each stub node (model 0.15: two 0402 pads, the root and its slots)
and 0.14 pF at each end pad (model 0.08); that is the junctions' capacitance with the stubs' and the line's own
differences folded in (the EM's line is 52 ohm, er_eff 3.47).  (The lossy run's own pass band, -0.78 dB at 1 GHz,
is not used: its loss tangent is a fixed conductivity, 0.11 at 1 GHz.)

### The stop band (tan d 0.02 at 5.5 GHz in the prepreg and the mask)

| worst \|S21\| | 4.3-5.7 GHz | 6.5-8 GHz | 5.5 / 6 / 7 / 8 GHz |
|---|---|---|---|
| model, stubs lossless (filter_bank.json) | -42.8 | -42.8 | |
| model, stubs given the FDTD's loss | -42.8 | -43.3 | -70 / -80 / -70 / -43 |
| **openEMS, as built (50 ohm)** | **-43.8** | **-28.8** | |
| openEMS, as built (\|S21\| against the thru, as the rows below) | -43.5 | -28.5 | -56 / -54 / -44 / -29 |
| no finger vias | -17.0 | -25.1 | -31 / -36 / -27 / -32 |
| each finger's first via at 0.85 mm from the centre | -43.7 | -28.8 | -55 / -54 / -44 / -29 |
| a fence along the outer side | -43.4 | -28.2 | -63 / -64 / -52 / -28 |
| the fence and a 2.4 mm via grid over all the pour | -43.5 | -27.9 | -64 / -68 / -52 / -28 |
| **the fence, and TL204 at 5.14 mm** | **-43.2** | **-38.1** | -66 / -75 / -55 / -38 |

The model's 4.4/5.1/5.9/7.2 GHz zeros do not show in the full EM section above 5 GHz: they lie under the floor.
Its dips are at 4.44 and 4.85 GHz as built; with the fence and TL204 shortened at 4.43, 5.09 and 5.90 GHz.

What sets the 6.5-8 GHz shortfall:
- **The outer side's pour.**  Along the section the outer side has one ground via (37.2, 111.0, by LS5); the pour
  there runs 13 mm to the board edge.  The section's pads and stubs excite the parallel-plate mode between that pour
  and In1, which carries round to the output.  A fence (below) takes 5-7 GHz down 8-12 dB; stitching the whole pour
  on a 2.4 mm grid adds only 2-4 dB more.  This is the gen/routes fence that stops at the section.
- **The upper skirt.**  The bare ladder (no stubs) and one stub at a time agree with the model within 1-4 dB from 5 to
  9 GHz, so the parts are modelled right; what moves the skirt is the stubs sitting 1.5 % low and the nodes'
  0.25 pF: the model with those two changes gives -33 dB at 8 GHz (EM -28.5) and -24 dB at 8.5 GHz (EM -23.5).  Above
  the 7.2 GHz stub nothing holds the band's edge, so a shorter TL204 does: at 5.14 mm (about 7.9 GHz on the board)
  8 GHz goes from -28 to -38 dB.

### The stubs' reference plane

| | TL201 (4.4 GHz, 9.38 mm) | TL204 (7.2 GHz, 5.73 mm) |
|---|---|---|
| alone in the section (pads, slots, inductors) | 4.347 GHz | 7.083 GHz |
| alone off a plain 0.29 mm line (same mesh) | 4.338 GHz | 7.086 GHz |
| the pad island's shift | +0.21 % (as if 0.02 mm shorter) | -0.04 % |
| against STUB_F | -1.2 % | -1.6 % |

The 0.175 mm the pads stand beyond the track does not shorten the stubs: the 0.075 mm slots leave the root's
current where the track's edge is.  Lengths measured from the line's edge (gen/footprints.stub()) are right.  The
1.2-1.6 % below STUB_F is the mask (part 1: without it the stubs sit 5 % high); filters.py's er_eff 3.3 happens to
be within 1.6 % for a masked board.

### The finger vias

- Without them: 4.3-5.7 GHz -17.0 dB, 6.5-8 GHz -25.1 dB.  With them (as built): -43.5 and -28.5.
- As built, each finger's first via stands 0.995 mm from the line's centre: gen/routes.stub_finger_vias() steps its
  0.85 mm from the stub pad's origin, which is the line's edge (its comment means the centre).  That is 0.43 mm
  out from the finger's end (the pour's edge at 0.57 mm), 0.48 mm copper to copper from the nearest inductor pad
  corner and 0.52 mm from the inductor's body.  At 0.85 mm from the centre (0.33 mm from the pad) the EM is the same
  within 0.3 dB, so neither the position nor the DRC needs a change.

### The inductors' coupling (coil_coupling.py)

Neumann's integral between filament windings (a 0.19 mm radius, 0.55 mm long winding, its axis 0.50 mm above In1,
with In1 as an image plane), the solenoid part only (the windings' net current along the axis is the line's own
current, which the EM model carries):

| | k | M |
|---|---|---|
| neighbouring LQW15AN, coaxial, 2.0 mm apart | 0.0026 (free space 0.0017) | 0.006 nH |
| next but one, 4.0 mm | 0.0004 | 0.001 nH |
| a winding to the first 1 mm of the stub root beside it | | 0.004 nH (that millimetre's own: 0.33 nH) |

In filters_bank.py's section, raising each L by its neighbours' mutuals and putting 0.004 nH in each stub root
moves S21 by 0.002 dB at 1-1.875 GHz, the notches by -0.1 to -0.2 % and the stop band by under 1 dB.  The image
plane raises k (a horizontal winding's image is parallel to it); the radius is an estimate and k goes as its fourth
power, so k could be twice this; it would still not matter.

### Not done

- er 4.2 and 4.7: not run (the time went to the floor above).  The stubs scale as er^-0.45 near this point: about
  +2 % and -3 %; filters_bank.py's Monte Carlo already covers that range.
- The end transitions: SW2's QFN pad is replaced by a fenced 50 ohm lead-in; the tap (R207) and the PE43711's pad
  after LS5 are not modelled (section 8's 0.08 pF).

## The changes, in numbers (channel A; channel B mirrored about x = 40.0 in placement coordinates)

1. **A fence along the section's outer side** (the stubs' other side): 0.45/0.25 mm GND vias at 1.0 mm from the line's
   centre, every 1.2 mm, from 1.3 mm past SW2's RFC pad centre to 1.0 mm past LS5's outer pad:
   - channel A, placement (x, y): x = 13.0, y = 77.048, 78.248, 79.448, 80.648, 81.848, 83.048, 84.248, 85.448, 86.648
     (board: x 38.0, y + 25);
   - and on the stubs' side, before TL201's clearance and after TL204's: (15.0, 77.048) and (15.0, 85.448);
   - channel B: x = 67.0 and 65.0 at the same y (its stubs point -x).
   1.0 mm from the centre puts the via 0.43 mm inside the pour's edge (0.57) and 0.455 mm, copper to copper, from the
   inductor pads; the as-built fence at 0.845 mm would land in the pads' clearance.  In the EM this is the
   "built+fence" row: 5-7 GHz 8-12 dB lower, nothing else changed.
2. **If the 6.5-8 GHz margin is needed: TL204 at 5.14 mm** (from 5.73), its notch about 7.9 GHz on the board
   (8.03 GHz in filters.py's er_eff 3.3).  With the fence: 6.5-8 GHz -38.1 dB, 4.3-5.7 GHz -43.2 dB.  In
   filters_bank.py's model it costs 0.045 dB at 1.875 GHz and 1.0 dB of return loss (13.3 dB, the EM ran 0.4 dB
   better than the model); STUB_F's last entry would be 8.03e9, or a length override for TL204 alone.
3. **No change:** the stub lengths' reference (no overhang term), the finger vias, the 2.0 mm pitch, the inductors'
   orientation or spacing.

## Reproducing part 2

```bash
cd sim/em_stubs
cp ../../hardware/DroneChirp-TXR.kicad_pcb /tmp/board.kicad_pcb       # the router rewrites the original
export EM_SCRATCH=/tmp; PY=~/.local/micromamba/envs/em/bin/python
for c in thru "thru --excite 2" built "built --excite 2" "thru --tand 0" "thru --tand 0 --excite 2" \
         "built --tand 0" "built --tand 0 --excite 2" single1 plainsingle1 single4 plainsingle4 nostubs \
         built+nofv built+fv085 built+fence built+stitch built+fence+L4=5.14; do
  $PY section_em.py $c --board /tmp/board.kicad_pcb --threads 16; done              # 2-7 minutes each
$PY section_analyse.py        # the tables, out/section_summary.json, section_s21_s11.png
$PY coil_coupling.py          # the inductors' coupling and its effect on filters_bank.py's section
```

- `section_em.py` the section's model (cases above; `+L4=5.14` sets a stub's length).
- `section_analyse.py` the comparison with filters_bank.py's stub_section() at the same planes.
- `coil_coupling.py` the Neumann estimate.
- `out/sec_*.npz` the runs; `out/sec_*_pec.npz` the first runs, under a PEC lid (kept: they show the same floor).

