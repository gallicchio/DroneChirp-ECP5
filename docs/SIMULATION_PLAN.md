# Post-layout simulation plan: no surprises at 5, 5.5 or 6 GHz (2026-11-26, Prompt 50)

Jason: "If there are more simulations to run that involve extracting the layout to an RLC network for each signal and
possibly power path, do those. If there are 3D or 2D electromagnetic simulations that should be run to confirm copper
and dielectric patterns around SMAs, passive, and other components, run those. I don't want any annoying 'does not meet
specs at 5 GHz or 5.5 GHz or 6 GHz' types of surprises when the boards come back. You've got the long weekend to
really get all of this right, so do everything within reason to simulate and check these things."

This file is shared by both boards (docs/PARITY.md). The pod uses JLC06161H-7628 (6 layers: F, In1 GND, In2, In3, In4,
B); the ECP5 has used JLC08161H-7628 since 2026-11-27 (8 layers: F, In1 GND, In2, In3 GND, In4 supplies, In5, In6 GND,
B), with the same 0.2104 mm of 7628 under F and over B. Both use the same RF block and the same SMA, MMCX and filter
parts, so the line and launch library is built once, with the ECP5's eight-layer entries in their own files
(sim/em_lib/README.md 6).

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
   - the clock and RF rails (LMX2572, ADCLK944, NB7V52M, LTC6957 (DNP on both boards since 2026-12-01), TPS7A94 outputs) against the parts' supply-noise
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
- **Rule (b) at the regulators' corners, and the two waivers (pod power helper, 2026-11-27; the coordinator's decisions):**
  *(RC2's and RC2.1's. The pod's RC3 carries no waiver on a precision rail: +2V5_CML has a planned plane and remote
  sense, set to 2.505 V at the sense point by R418 16.7 k; +3V3_PLL is held to 1 % in copper (0.897 % after the finish's
  widening, 2026-12-09); the LTC6957-1 is DNP; docs/RC3_PLAN.md D1, D4 and section 7.)*
  - **Both precision LDOs sense locally on RC2** (SNS on OUT). +2V5_CML's set point is raised to 2.580 V (R418 17.2 k,
    from 16.9 k); +3V3_PLL stays at 3.30 V (22 k).
  - **Corners:** INR/SS ±1 % (tps7a94.txt:280-283), the resistor's 0.1 % and 25 ppm/°C over 50 °C, VOS ±2 mV
    (:289-290): ±1.225 % ±2 mV, i.e. 2.546-2.614 V and 3.257-3.342 V at the regulators.
  - **Each load's worst supply-pin voltage** at 70 °C copper and full load (dc.py on the freeze), against its data
    sheet:

    | rail, load (range) | low corner | high corner |
    |---|---|---|
    | +2V5_CML, ADCLK944 U103 (2.375-3.63 V) | 2.399 V (+24 mV) | 2.614 V |
    | +2V5_CML, NB7V52M U201/U301/U710/U810 (1.71-2.625 V) | 2.40 V | 2.614 V with no drop (+11 mV); 2.583 V with the CML's static 31 mV in R496 (+42 mV) |
    | +3V3_PLL, LMX2572 (3.0-3.5 V) | 3.175 V (+175 mV) | 3.342 V (+158 mV) |

    - For comparison, local sense at 2.535 V put the ADCLK944 at 2.360 V, 15 mV under its minimum. That was the case
      for remote sense.
    - The ADCLK944's low corner is 31 mV in R496 plus 116 mV of copper to the fanout. There is no room for wider copper
      under the flip-flop row.
  - **Waiver 1, +2V5_CML:** about 4.7 % of copper drop against its 1 %; sim/pi's ceiling is 5 %.
    - Remote sense was designed (SNS split 100 ohm / 1 uF; pw5's import test passed it), but at U406 pin 8 (SNS) was
      OUT's only way out to C418, its only output capacitor (10 uF, before the 50 mohm shunt).
    - The one whole route then reached C418 by a 25 mm detour: about 50-80 mohm and 20 nH between the LDO and its
      output capacitor, outside the TPS7A94's ESR range (1-20 mohm). That stability risk is worse than thinner range
      margins.
    - Remote sense with U410/J902 moved, or a second output capacitor at U406's north exit, is an RC3 candidate
      (docs/LAYOUT.md).
  - **Waiver 2, +3V3_PLL:** about 2.2 % against its 1 %; sim/pi's ceiling is 2.5 %.
    - Its sense line had no route on this placement: every path ran 100-110 mm round heater 1 and blocked slow nets.
    - The LMX2572 keeps +175 mV at the low corner and runs its cores from internal LDOs. For it the 1 % bought only
      reference stability, not range.
  - **Waiver 3, +3V3_RF:** 1.126 % against its 1 % on pw5; sim/pi's ceiling is 1.5 %.
    - The drop is the feed to the fanout's LTC6957-1 and LMK1D1204: 69 mm of 0.4 mm F.Cu and 45 mm of 0.8 mm In2.
      Its second feed finds no path outside bank B's box, which it must stay out of.
    - Its loads stay 65-123 mV inside their ranges at both corners: LTC6957-1 3.215 V low (3.15 V minimum) and
      3.342 V high (3.45 V maximum); LMK1D1204 3.216 V low (3.135 V) and 3.342 V high (3.465 V).
  - sim/pi/cases_pod.py carries all three waivers. dc.py reports a drop under the ceiling as WAIVED and fails past it.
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
- **How a coupled pair crosses (coordinator, 2026-12-01, from DroneChirp-ECP5's planned lanes).** The routers hold the
  rule as per-net zones: inside the 3 mm band the inner layers are open to a single track only along one-cell channels
  at right angles to the input. A pair's centreline is kept a leg's offset off every keep-out, so it can never use a
  channel: until this date every coupled pair went round the jacks on the outer layers instead (on the ECP5, both
  transmit lanes down the 1.5 mm edge rails).
  - A planned lane names a **crossing window**: a box where the inner layers' band is lifted for that lane's two nets
    only.
  - The window is drawn where the lane meets the input at 60 deg or more, under solid In1.
  - The jack's 5 mm disc, the via ban inside the band and the outer layers' band all stay.
  - `--gnss-keepout` checks the angle on the copper, and the EM run on the planned copper judges the result.

**Waiver, the pod's QTH lane breakout (coordinator, 2026-11-26, from S1c's synthetic models):** the via spec (-20 dB
to 6 GHz, -15 dB at 6-12 GHz) is waived at J1's GTP lane breakout.
- With vertical ports as modelled, the breakout gives -18.5 dB worst to 6 GHz; at the lane's 1.875 GHz Nyquist it is
  -28.9 dB.
- No via clearance (0.325/0.425/0.6 mm) passes both limits.
- In4 relief under the pads passes by 0.2 dB, within the model's accuracy, and costs 5 dB at 12 GHz.
- The port model alone moves the result by about 8 dB, and the Samtec connector interface (not modelled) dominates above
  5 GHz.
- The lane vias stay at 0.325 mm with no relief. The eyes (serdes_eye) pass with margin, and they're the gate.

**GNSS front-end self-isolation rule (P30, coordinator, 2026-11-26, from S2g's walled EM runs):** the chain's output-to-
input isolation (sampler D into the first SAW's input) must be at least 95 dB over L1 with PEC cans (85 dB seamed).
- **The rule:** the chain's input and output run on F.Cu inside their cans. Each crosses a can wall only through a
  short inner-layer tunnel: via to via about 1.6 mm, with a GND via either side. Any longer inner-layer leg of the chain
  is fenced In1-In3 with GND vias at 1 mm pitch or less, both sides. An unfenced inner-layer leg of the input and one of
  the output are kept at least 15 mm apart.
- **Measured on lane 0:**
  - today's copper: 73.7 dB;
  - F.Cu ends with tunnels: 101.5 dB;
  - fences only: 94.0 dB.
- Can seams cost 0.1 dB, and the foreign nets under the cans 0.4 dB.
- **Checked by EM** on each board's final copper (strip_iso gnss/gnss1, excitation 9).
- **P30 note (2026-11-26, S2g's a+b run, 100.7 dB):** with the chain's ends on F.Cu inside the cans, fencing the
  remaining inner-layer run outside the cans (5-6.5 mm here) buys nothing. Those fence vias are optional; leave them
  out wherever they would wall in other nets.

- **P30 addition (coordinator, 2026-11-27, from S2h's lane-1 field maps on ECP5 p30c):** the sampler's VT node is
  part of the chain's output. The NB7V52M terminates D, D-bar and CLK in 50 ohm to VT, so VT carries D's signal.
  - Keep VT on F.Cu, decoupled at the VT pins (100 pF at or within 1 mm of the pins, plus the 100 nF).
  - Any unavoidable inner leg gets a 100 pF to GND at its device-side via, and is fenced In1-In3 at 1 mm or less.
  - **Measured:** on the ECP5, lane 1's G1_VT hops (9.6 mm of In2/In3, 5 vias) were the strongest inner source and
    held it at 96.7 dB. Lane 0, with VT on F.Cu only, gives 117.5 dB.
  - **Pod:** its VT hops (In3/B.Cu) pass P30 by 10-19 dB on frz35, so there the rule adds margin but isn't a release
    blocker. The final-copper EM decides.

**Return vias at a shared-reference transition (coordinator, 2026-11-27):** a signal via between two layers that
reference the same plane, one on each face, needs no return via. An example is F.Cu and In2 around In1 on a cold-slot
bridge, where In3/In4 and the F/B fills are cut. The return current passes from one face to the other around the
via's antipad edge. --return-vias lists such vias; the gate accepts them with this reason. First case: the pod's
REFCLK_P/N vias on the centre bridge (pw5d).

**Return vias for the fast single-ended class (coordinator, 2026-12-01, on the rules audit; both boards):** SDRAM,
RGMII, SD and eMMC lines (the HS class, and the eMMC's nets by name until they bind to it). A via between two layers
that share one reference plane needs no return via, as above. A via that changes reference plane needs a ground via
within 1.5 mm. In a BGA's ball field, the BGA's own ground-ball vias count. Gated by tools/rules_check.py
(fast_se_via). Coupled pairs and RF lines keep their own rule: a ground via within 1.0 mm of each fast via (gated);
"within 1.5 mm, or the partner via" is reported beside it.

**Power and ground via sizes, by role (coordinator, 2026-12-01; both boards):** the net classes keep their sizes
(gen/project.py: Power, Power_5V and GND vias 0.60/0.30), and the gate classifies each via by what it does:
- (a) **trunk vias** at class size, 0.60/0.30. These are regulator outputs, In4 (or the pod's supply-layer) spines,
  hops and feeds, and any rail track of 0.5 mm or more changing layer. Each layer change has at least two, and enough
  for the rail's current from the supply-plan table at 1.0 A or less per 0.30 mm drill (0.7 A per 0.25 mm), so a
  heater or core-rail trunk may need three or more.
- (b) **every other power and ground via** outside a ball field at 0.45/0.25 or more. These are pad fan-outs,
  stitching, and the return vias beside fast vias (gen/fastvia.py; S4's models).
- (c) **a ball field** at 0.30/0.15, listed for the order notes (filled and capped).
- (d) after closure, the grow pass (tools/route_grow_vias.py) takes what it can to the next size.

**PDN target on passive bias ports (coordinator, 2026-11-26, from the pod power helper):** pdn.py's flat 0.269 ohm to
100 MHz isn't applied to passive bias ports (VT termination resistors, pull-ups, output feed chokes). One 0402 100 nF
with its vias is about 1 nH, about 0.6 ohm at 100 MHz. The rule for those ports:
- 100 pF + 100 nF within 1 mm of each port;
- impedance as low as the layout allows, reported before and after;
- the VT node behind its 49.9 ohm keeps its own 100 nF.
Active supply pins keep the PDN target.

**Pairs' fill gap, "Pair to pour" (coordinator, 2026-11-27; derived by DroneChirp-ECP5 Layout agent 9 from 2D solves):**
the .kicad_dru rule keeping the GND fill off the DIFF class's tracks. The old 0.35 mm (rf_lines.DIFF_POUR) was never
derived, and on both boards it bound no net, because the pairs were written as class "LO".
- **Zdiff at 1 GHz, as built, against the fill's gap p from the pair's outer edges** (sim/em_lib/stacks.py --set pour,
  `stacks.py pour-table`; data sim/em_lib/data/lines_JLC0[68]161H-7628.json):

  | pair (legs / gap, mm) | p 0.10 | 0.15 | 0.20 | 0.25 | 0.35 | no fill | 100 ohm at |
  |---|---:|---:|---:|---:|---:|---:|---|
  | F/B 0.20 / 0.15 (the pair router's width) | 90.4 | 94.2 | 96.1 | 97.1 | 98.0 | 98.7 | none |
  | F/B 0.15 / 0.15 (the fallback width) | 99.3 | 103.6 | 105.8 | 106.9 | 108.0 | 108.7 | 0.107 |
  | 8 layers, In2/In5 0.12 / 0.15 | 96.3 | 98.9 | 100.1 | 100.7 | 101.0 | 101.1 | 0.195 |
  | 6 layers, In2/In3 0.15 / 0.15 | 91.0 | 93.9 | 95.4 | 96.1 | 96.8 | 97.1 | none |
  | 6 layers, In2/In3 0.20 / 0.15 | 81.7 | 84.2 | 85.4 | 86.1 | 86.7 | 87.0 | none |
  | 6 layers, In2 0.22 / 0.15 | 78.6 | 81.0 | 82.1 | 82.8 | 83.3 | 83.6 | none |

- **A fill only lowers Zdiff,** so a pair whose legs are too wide for 100 ohm can't be corrected by its gap.
- **The rule on DroneChirp-ECP5: 0.20 mm on every layer** (gen/project.py PAIR_POUR).
  - On F/B, both routed widths' worst deviation is smallest near 0.20 mm (96.1 and 105.8 ohm, both within ±6 %).
  - 0.20 mm is the 8-layer stripline's 100 ohm gap.
  - It equals the fills' own 0.2 mm clearance, so U105.3 and U1403.9 keep their GND joins (wb_r1, refilled: DRC as
    before).
- **Open: the 6-layer inner pairs.** Coupled 0.20-0.22 mm legs at 0.15 mm on In2/In3 are 78-87 ohm at any gap, outside
  S1's 100 ohm ±10 %. For example, CLK_SM's In2 legs are 0.22 mm and run about 60 mm each on wb_r1. The fix is the legs'
  width and gap on the inner layers, not the fill.
- The pod's copy of this paragraph waits for the owner's push (its fill sat 0.20 mm off its pairs on RC2).

**8-layer via antipads (coordinator, 2026-11-27, from S4's openEMS via fits on JLC08161H-7628; ECP5 only):** In1 sits
0.2 mm above In2 on 8 layers, against 0.4 mm on 6, so an F-to-In2 fast via needs In1 holed as well as its stub layers.
- **F-In2 fast vias:** antipads of 0.8 mm on In1 and every stub layer (In6 0.9). That gives -27.7 dB at 5 GHz and
  -25.1 dB to 6 GHz. Without In1 it's -16.8 dB, a fail, and the 0.6/0.7 floor gives -15.1. The floor is 0.7 mm (In6 0.8):
  -24.2 dB at 5 GHz and -22.0 dB to 6 GHz. 0.6 mm fails (-18.9 dB).
- **MMCX jacks (ECP5, 8 layers):** a 1.6 mm void, with the F pour at 1.2 mm. Direct ports (TX2 J1003/J1004, TRIG
  OUT, J106) must reach S11 ≤ -10 dB to their signal's band. For the 5 Gb/s TX2 ports that's to 3.75 GHz if a
  variant reaches it, and otherwise to the Nyquist frequency (2.5 GHz), with the 3.75 GHz figure reported. Pick-off
  jacks keep the main line's IL ≤ 0.35 dB with the real jack open or terminated (an ideal open isn't a real
  jack).
- **F-B through vias:** leave them unholed (-29.5 dB).
- **F-In5 and In2-In5:** 0.6 mm on their passed layers passes.
- **GNSS jack launches:** the voids stay on all six inner layers and B (with In4-In6 not voided: -10.9 dB, a fail).

**Level in the thermal gate (coordinator, 2026-12-01, from strategy review A3 and Thermal agent T1):**
`sim/thermal_timing.py --level` reports three lab-to-flight level paths per channel and row, beside the timing paths.
Each term is |dB/°C| times that part's own temperature change. No coefficient is measured yet.
- **Ls** (the flip-flop's swing at its sibling's 0.0013 dB/°C; every coefficient published, sibling or modelled):
  **gated at 0.030 dB or less, worst over the variants.** That is the lab-to-flight figure the README quotes, and the
  one JACOBS row 15 sets against 10^-3. Target: 0.013 dB or less.
- **LM** (the level monitor's own drift): target 0.0043 dB or less (10^-3 in power), so the monitor can carry the
  flip-flop's level into flight.
- **L** (the swing at its data-sheet bound, 0.0392 dB/°C): reported against 0.030 dB, not gated, until board 1
  measures the swing's tempco. Heater layout can't meet it on either board; if the measured tempco is near the bound,
  the fix is a loop sensor at each transmit flip-flop.
- **First results:** pod RC2.1 Ls 0.029 dB, LM 0.008, L 0.137. ECP5 as placed (pl_tap19) Ls 0.034, a fail; with
  T1's eight heater and sensor moves Ls 0.015, LM 0.006, L 0.086, and P2f 3.44 ps, P3 5.35, P4 1.30.
- **Within a map:** a hover-to-transit change shifts Ls by 0.0017 dB on a cold day and by 0.010 dB on the hot day at a
  65 °C set point, where a loop sits at its floor. So the set point is chosen per campaign (see THERMAL.md).

**The heater pass devices' junctions, the Tj gate (coordinator, 2026-12-01, from Thermal agents T1 and T2; both
boards):** two lines, both at the heater supply's high bound, 5.5 V (the pod's 3.3 V group at 3.465 V):
- **Steady:** every flight and lab case at the per-campaign rule's set points (58, 65 and 70 C), each pass device at its
  own share of its group's solved power: **Tj at or below 125 C.**
- **Fault bound:** one loop stuck at half supply (I* = V / 2 R_total), on the 40 C day at the 70 C set point, the other
  loops as solved: **Tj under the part's 150 C, with the margin reported,** and the time from the stuck gate to THERM_N
  falling, with the junction's peak until then.
- Tj = the plate under the device + P x theta; theta = the device's Rth(j-sp) maximum (BUK98150-55A/CUF, 15 K/W, since
  2026-12-01) + its drain pour's net path.
- **Placement rule:** each pass device's drain pour is 120 mm2 or more of compact B.Cu, planned before routing.
- **Tools:** the ECP5's sim/thermal_passdev.py (sim/thermal_timing.py's TJ lines); the pod's
  `DRONECHIRP_REV=rc3 tools/podfix/heater_tj.sh` on a routed RC3 board. The pod's RC2.1 keeps its released single line
  (125 C at the 5.5 V hot-day bound, Q501 accepted past it).
- **First results** (THERMAL.md 15 in each repo): pod RC3 layout A with 120 mm2 pours, steady 103-114 C, fault bound
  124-140 C; ECP5 pl_t1 with 10 x 10 mm pours, 108.6 C and 125.0 C. In time, THERM_N falls after 73-321 s for two
  groups on each board and never for the other two, whose junctions then hold at 113-120 C.
- **Outside both lines, recorded:** a shorted pass device (THERM_N cannot end it, and 85 C-rated parts pass their rating
  by 10-25 C on a 40 C day: the coordinator's question of a high-side switch on each heater feed, opened by HEAT_ARM);
  a string bypassed by a supply-to-drain short (an assembly fault: a bring-up resistance check of each string and a
  layout rule keeping supply copper off the drain pours).
