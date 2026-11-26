# Post-layout simulation plan: no surprises at 5, 5.5 or 6 GHz (2026-11-26, Prompt 50)

Jason: "If there are more simulations to run that involve extracting the layout to an RLC network for each signal and
possibly power path, do those. If there are 3D or 2D electromagnetic simulations that should be run to confirm copper
and dielectric patterns around SMAs, passive, and other components, run those. I don't want any annoying 'does not meet
specs at 5 GHz or 5.5 GHz or 6 GHz' types of surprises when the boards come back. You've got the long weekend to
really get all of this right, so do everything within reason to simulate and check these things."

This file is shared by both boards (docs/PARITY.md). Both boards now use the same stack (JLC06161H-7628, 6 layers: F,
In1 GND, In2, In3, In4, B), the same RF block, the same SMA, MMCX and filter parts. So the line and launch library is
built once and used by both.

## 0. The bar

- **Frequency span:**
  - every RF, clock and SerDes path is checked from DC (10 kHz where AC-coupled) to **12 GHz**;
  - every rail from 1 kHz to 1 GHz.
  - 12 GHz covers the 5 GHz clock's second harmonic and the first images of both line rates (3.75 and 5 Gb/s) with
    margin.
- **The specs** come from the documents that set them (REVB.md, sim/FILTER_BANK.md, docs/research/*,
  JACOBS_2026_REQUIREMENTS.md, the parts' data sheets).
  - Where no document sets one above 3.7 GHz (the rows' stop bands, return losses, isolation), the simulation agent
    proposes one from the physics, and the coordinator approves it. Examples: the transmitted images, what each
    telescope's front end passes, regulatory sense.
  - Every proposal and approval is recorded in §5 here.
- **Every result is a table:** spec, nominal, Monte Carlo worst where the model has spreads, and margin. Plus a plot in
  docs/images/sim/ (the pod) or docs/images/ecp5/sim/ (the ECP5 board).
- **A failure** comes with its cause and a proposed fix, sent to the coordinator. The board agents change layouts; the
  simulation agents don't edit gen/ or hardware/.

## 1. The line and launch library (shared, `sim/em_lib/`)

1. **2D cross-sections** of every line geometry in use, solved with a field solver:
   - CPWG 0.29 mm on F over In1;
   - asymmetric stripline 0.22 mm on In2;
   - the 100 ohm differential pairs (SerDes, REFCLK, the LVDS and CML clocks) on each layer they use;
   - the 0.15 mm signal tracks.
   For each: Z0 or Zdiff, effective er, conductor loss (copper roughness) and dielectric loss with 7628's dispersion,
   with and without solder mask, to 12 GHz. Check sim/rf_lines.py's formulas against the solves, and correct the
   module if they differ by more than 2 %.
2. **3D openEMS models,** DC-12 GHz, of every transition the boards use (S-parameters in Touchstone plus a fitted
   lumped or line model for each):
   - the SMA edge launch (BWSMA-KWE-Z001) with the planned voids (1.9 mm on F; 2.2 mm on In1, In2 and B; none on
     In3/In4 at the SMA end). Tune the voids for return loss better than -20 dB to 6 GHz and -15 dB to 12 GHz if it's
     reachable. The result is the same for every SMA on both boards;
   - the MMCX test points: through-hole BWMMCX-KE and SMT Samtec MMCX-J-P-H-ST-SM1, each through its 1 k pick-off. The
     main line's insertion loss and return loss, with the jack open (flight) and terminated (bench);
   - the via transitions: F to In2 (0.22 mm stripline) with the 0.85 mm ground vias; F to B; and any other a path
     uses;
   - the differential transitions: the ECP5's BGA escape for the DCU pairs, and the pod's SYZYGY QTH pins and their
     breakout (the QTH's own model, if Samtec publishes one, else a documented approximation);
   - the parts on lines: 0402 and 0603 DC blocks and resistors, the PE43711 and PE42540 footprints (pads, paddle and
     vias), the ADL5904 tap, the LFCG/LFCV LTCC footprints, and their ground vias. Use the land_em.py method (end caps
     and lumped element), and the vendors' S-parameters where they exist.
3. **Part models:**
   - collect every S-parameter or SPICE model the vendors publish (Mini-Circuits LFCG/LFCV, Murata inductors and
     capacitors, pSemi PE42540 and PE43711, RF360 B8666, the SAWs, MACOM ETC1-1-13, Samtec QTH, ADI ADCLK944 and
     onsemi NB7V52M IBIS);
   - vendor them in the git-ignored datasheets/;
   - list what's missing in docs/TO_FETCH.md.

## 2. Each path as laid, in both boards (extraction to a cascaded network)

Extend sim/extract_rf.py and sim/path_model.py (shared) so that every critical net becomes a network of line segments
(from §1.1), vias and transitions (§1.2) and parts (§1.3), simulated from DC to 12 GHz with the Monte Carlo spreads
already in path_model. These are the paths:

1. **Each transmit channel, A and B, through every row** (A-1, B-1, C-7, D-7), flip-flop Q to the SMA: S21, S11 and
   S22, to 12 GHz.
   - The rows' stop bands must hold to 12 GHz. The parts' self-resonances and pad parasitics lift LC stop bands above
     a few GHz, and that is the surprise to rule out.
2. **The bypass coupling round each row** (the PATH_MODEL.md §8 gap):
   - an openEMS model of each row's region (its input and output lines, the switch fans, the ground and the cover's
     inside surface, if it is metal or coated) with the parts' pads terminated;
   - the leakage S21 from row input to row output, to 12 GHz;
   - it must sit at least 15 dB below the row's required stop band.
3. **The clock distribution:**
   - the pod at 3.75 GHz; the ECP5 board at 5 GHz, including the second fan-out and the monitor sampler;
   - LMX2572 RFoutA to each NB7V52M's clock input through the ADCLK944 and the terminations;
   - the amplitude at each input against the NB7V52M's minimum, the reflections, the crosstalk between the four
     clocks, and the test taps' load;
   - the 312.5 MHz (ECP5) and the pod's REFCLK paths.
4. **The SerDes channels:**
   - the ECP5 DCU0 TX pairs to the flip-flops' D inputs at 5 Gb/s;
   - the pod's GTP lanes through the SYZYGY connector at 3.75 Gb/s;
   - DCU1/RX paths;
   - S-parameters, then an eye at the flip-flop (the driver's edge rate and swing from the data sheet or IBIS), with
     the eye height and width against the NB7V52M's setup, hold and minimum input swing.
5. **The GNSS receive chains:**
   - SMA, ESD, DC block, SAW, LNA, cans, sampler, at L1 (and L2/L5 out of band), with the noise figure from the line
     loss;
   - the isolation from each transmit path and clock line to the GNSS inputs: an openEMS model of the GNSS strip and
     its neighbours, the cans as PEC boxes. The spec is in docs/gnss_timing/ISOLATION_MEASUREMENT.md; propose one if
     it isn't there.
6. **The ECP5 board's 5 Gb/s stub section** (sim/stubs_5g.py, its planned copper): re-verify it in openEMS as laid,
   as sim/em_stubs did for the pod's.

The pod's board is routed (hardware/DroneChirp-TXR.kicad_pcb, the rev B release candidate), so it goes first. The ECP5
board's planned RF copper can be checked now, and its routed copper when its routing finishes.

## 3. Power integrity (both boards)

1. **PDN impedance** of each rail (the planes and pours as laid, the decoupling as placed with vendor models, via and
   mounting inductance, the regulators' output impedance) from 1 kHz to 1 GHz:
   - against a target impedance from each load's current steps and ripple tolerance;
   - the clock and RF rails (LMX2572, ADCLK944, NB7V52M, LTC6957, TPS7A94 outputs) against the parts' supply-noise
     sensitivity, turned into phase noise or jitter;
   - the ECP5's core and SerDes rails (VCC, VCCA, VCCHRX/TX, VCCAUX) against Lattice's guidance.
2. **DC IR drop and current density** in the pours: the heater strings (0.5 A x 4 on the ECP5 board, 0.4 A x 4 on the
   pod), the FPGA rails, the 5 V entry. Limits: 1 % drop on precision rails and 3 % on the rest; current density under
   IPC-2152's 10 C rise.
3. **Plane resonances,** and the cavity between In1 and the In3/In4 fills: check that no resonance between 1 and
   12 GHz sits on a clock or its harmonics without damping, and add stitching vias where needed.

## 4. Process

- **Tools:**
  - openEMS 0.37, CSXCAD and scikit-rf are in ~/.local/micromamba/envs/em (see sim/em_stubs/README.md for running it).
  - Add packages with micromamba (conda-forge) or pip into that environment: ngspice, gmsh, scikit-fem or femwell.
  - Don't install system-wide.
- **Cores:** about 30 of 32 are shared. Simulation agents get the share the coordinator names; set openEMS's thread
  count to it.
- **Shared code** goes in sim/ (shared): edit in one repo, then `tools/parity_check.py --push`.
- **Logging:** each agent logs in the CLAUDE_CODE_CHAT.md of the repo it works on.
- **Images** go in docs/images/sim/, and each report names them.
- **Model gaps** that weaken a conclusion are listed, never hidden. A missing vendor model goes on TO_FETCH.md.

## 5. Specs proposed and approved during the campaign

(filled in as they are decided)

**S2-1 (approved 2026-11-26):** the transmit path, balun pin 1 to the jack, 3.7-12 GHz: at least **40 dB** below the
row's mean pass-band level on the worst Monte Carlo board, with every bypass included (the switches' isolation, EM
round the rows and the stub section, the cover). Why:
- unfiltered NRZ images sit 9-22 dB below the in-band lines, so 40 dB puts each image line at -49 dBc or lower, under
  the -47 dBc alias line already accepted for CHORD. CHORD's digitiser passes to 9.17 GHz with no anti-alias filter;
- the images land below -86 dBm/MHz, 45 dB under FCC 15.209, and that covers the RAS bands at 4.99-5.0, 6.65-6.675 and
  10.6-10.7 GHz.

**S2-2 (approved as a goal):** each row's own rejection is at least 30 dB, 3.7-12 GHz, so no row leans wholly on the stub
section.
- Known exception: D-7 at 6-8 GHz, where the LFCV-1450+ re-enters. Its worst board has 28 dB (44 nominal), and the path
  there is 99 dB.
- S2-1 is the binding spec.

**S2-3 (approved):** EM leakage from SW1's throw to SW2's throw round each row is at most -(row mask + 15) dB:
- -55 dB where the mask is 40 dB (including 3.7-12 GHz for every row);
- -65 dB for B-1 at 2.5-3.7 GHz;
- -40 dB for the GNSS stops of C-7 and D-7.

**Differential clocks and pairs (coordinator, 2026-11-26):** match each pair's legs **in delay, not length**.
- Keep both legs on the same layer wherever possible; F's eps_eff of about 3.4 and In2's 4.4 differ by 0.9 ps/mm.
- Intra-pair skew at most 2 % of the period at the clock (5 ps at 3.75 GHz, 4 ps at 5 GHz).
- Pair-to-pair, as the receiving part needs.

**S3 DC specs (approved 2026-11-26):**
- (a) **Precision rails** are the LDO outputs that feed clock and RF parts: +3V3_PLL, +3V3_RF, +2V5_CML, +2V8_GNSS (the
  ECP5 board adds +2V5_SMP, +3V3_DLY and VCCA). Their limit is 1 % copper drop; other rails get 3 %.
- (b) **The limits cover copper only,** from the regulator's sense point. Designed series parts (shunts, PTC, beads) are
  reported apart and checked against the loads' supply ranges at the tolerance corners.
- (c) **Via current:** at most 1.0 A per 0.25 mm via. Use more vias per layer change.
- (d) **IPC-2152:** 10 C rise by the long-trace fit. Segments under 3 mm are flagged and judged at the fault current
  (the PTC's trip, 3.5 A, on the 5 V entry).
- **Coordinator's rule for both boards:** the current-sense nets (ISNS_*) carry the whole rail current, so they are in
  the power class, never 0.15 mm signals. The precision rails' feeds from regulator to zone are wide (1 mm or more, or
  pours, preferably on the 35 um outer layers).

**S3 PDN specs (approved 2026-11-26):**
- **Target impedance:** Z_t = tolerance x V / dI.
  - Tolerance: 1 % on precision rails, 3 % elsewhere.
  - dI: 10 % of a current-steering load (CML, LVPECL, LVDS, PLL), 50 % of a CMOS load, plus the deliberate steps (TX
    keying, the detector's signal, one heater string).
  - Judged to 10 MHz on the LDO-fed clock/RF rails and to 100 MHz on the CMOS and FPGA rails.
- **Supply-induced clock impairment, per clock part:**
  - random jitter at most 50 fs rms;
  - spurs at or below -80 dBc on any comb line;
  - neighbour crosstalk at most 23 fs/mA at the line frequencies.
- **Coordinator's placement rule (both boards):** every CML, LVPECL or PLL supply pin has its smallest decoupling
  capacitor (100 pF-class) and its 100 nF within 1 mm, on the same side or directly beneath on a shared via. Add 1 uF
  per flip-flop pair.
- **S3's power-class widths:** 0.6 mm or more at 0.3 A or less; 1.0 mm up to 1 A; 1.5 mm or a pour at 2 A. Use the 35 um
  outer layers or pours for long runs. Put 2 or more vias per layer change at 1 A or more, and 3 or more at 2 A.

**S3 cavity spec (approved 2026-11-26):**
- (f) **A cavity flag** is a ground-cavity mode within ±5 % of a clock harmonic (3.75, 7.5, 11.25 GHz on the pod; 5 and
  10 GHz on the ECP5 board) that a fast via drives at more than 30 % of the mode's peak.
- **The coordinator's rule for both boards:** every fast signal via (TX/RX lanes, REFCLK, P2C_CLK, loopback,
  injection, clock legs) has a ground via within 1.0 mm. The ground fills on In2/In3/In4 are stitched at 3 mm or less
  wherever fast vias cross them.

**S1 specs (approved 2026-11-26, with the coordinator's revision for the transmit SMA):**
- **Lines** 50 ohm ±10 %, **pairs** 100 ohm ±10 %, as built. The 0.29 mm CPWG is 52.9 ohm and the DCU pair 98 ohm,
  both pass.
- **Transmit SMA (OUT A/B):** at or below -20 dB over the operating band (10 MHz-1.875 GHz on the pod, to 2.5 GHz on
  the ECP5 board). No return-loss requirement above it.
  - Out of band, the binding spec is S2-1's emission limit, and a mismatched jack only helps it.
  - The through-hole right-angle jack resonates near 12 GHz (-0.5 dB) and is -9 dB at 6 GHz. That's accepted, so no
    part change.
- **GNSS SMA (J701/J801):** at or below -20 dB at 1.16-1.61 GHz. As built (no voids) it's -9.0 dB, a 0.59 dB mismatch
  loss; with voids, 0.02 dB. The voids are being added on both boards.
- **Vias on fast signals:** at or below -20 dB to 6 GHz and -15 dB to 12 GHz.
- **0402/0603 lands on RF and clock paths:** at or below -20 dB to 6 GHz.
- **The 1 k MMCX pick-off:** the main line's insertion loss at most 0.3 dB, and return loss at least 25 dB to 6 GHz.
  **Revised 2026-11-26 (coordinator, from S1b's fp_taps_fixed):** judged in the transmit band, as for the SMA, since
  out of band S2-1's emission limit binds and a tap's mismatch only helps it. The spec is now: the main line's
  insertion loss from the 1 k at most 0.35 dB with the MMCX terminated (0.30 open), and return loss at least 20 dB, both
  over 10 MHz-1.875 GHz. The re-placed taps (pad 1 on the line) give 0.30-0.35 dB and 22.2-22.7 dB, so they pass; at
  6 GHz they are 0.8 dB and 16.3 dB, recorded but not judged. An 0402 on the 0.29 mm line adds about 0.08 pF, and 25 dB
  at 6 GHz would need under 0.03 pF.

**S2c output-match spec (approved 2026-11-26):**
- **S22 at the jack** is at or below -20 dB in every row's pass band, nominal, on both channels. Against an antenna of
  VSWR 2 that keeps the standing-wave ripple under ±0.56 dB. On the worst Monte Carlo board it is at or below -17 dB
  (±0.8 dB).
- **The fix, on both boards:** the 7.7 mm feed from the output pad (R?12/D?01) to the jack pin runs at **0.15 mm**, with
  the coplanar gap kept at 0.25 mm. That makes about 70 ohm, a series L cancelling the section's shunt C. Row C goes from
  -15.2 to -23.4 dB.
- **Correction to the SMA spec above:** the transmit band is the rows' pass band, 10 MHz-1.875 GHz, on BOTH boards.
  The 5 Gb/s line rate moves the images, not the band. So the ECP5 board's launch as built (-22.7 dB over
  0.25-1.875 GHz) passes, and the keyhole is optional.

**IPC fault-case limit (coordinator, 2026-11-26, from S3b's question):** at a current limiter's maximum current (the
TPS2121s' 5.8 A and 4.0 A limits, the PTC's trip), no copper on that path may rise more than **40 C** in steady state,
by IPC-2152's long-trace fit. The fit is pessimistic for necks under 3 mm, which are judged by it anyway. With the cold
end at about 70 C this keeps copper near 110 C, under FR-4's Tg. Normal operation stays at 10 C.

**GNSS keep-out rule (coordinator, 2026-11-26, P29, from S2e's GNSS p5 EM result):** the pod's GTP TX0 lane, routed
as two uncoupled legs, one 1.41 mm from J701's pin and the other crossing the J701-FL701 line on F.Cu, gives 48 dB (one
leg) / 42 dB (two-leg bound) of isolation at L1 against FRONTEND 3.3's 59 dB. On both boards:
- no fast line (transceiver lanes, flip-flop legs, loopback, sampler streams, clocks) within 3 mm of a GNSS input line
  (jack to LNA input) on F or B, or within 5 mm of a GNSS jack's centre;
- a crossing only on In2/In3 under solid In1 (S2e's 2D solve: no measurable coupling), at 60 deg or more, its vias
  outside the GNSS can and 5 mm or more from the jack;
- every fast lane routed as a coupled, delay-matched pair, so its common-mode radiation stays small;
- checked by `tools/launch_check.py --gnss-keepout` on every board, and confirmed by EM (strip_iso p5/p6) on the
  final copper: at least 59 dB at L1 (67 dB at L5 for a tri-band lane).

**Waiver, the pod's QTH lane breakout (coordinator, 2026-11-26, from S1c's synthetic models):** the via spec (-20 dB
to 6 GHz, -15 dB at 6-12 GHz) is waived at J1's GTP lane breakout.
- With vertical ports as modelled, the breakout gives -18.5 dB worst to 6 GHz; at the lane's 1.875 GHz Nyquist it is
  -28.9 dB.
- No via clearance (0.325/0.425/0.6 mm) passes both limits.
- In4 relief under the pads passes by 0.2 dB, within the model's accuracy, and costs 5 dB at 12 GHz.
- The port model alone moves the result by about 8 dB, and the Samtec connector interface (not modelled) dominates above
  5 GHz.
- The lane vias stay at 0.325 mm with no relief. The eyes (serdes_eye) pass with margin, and they're the gate.
