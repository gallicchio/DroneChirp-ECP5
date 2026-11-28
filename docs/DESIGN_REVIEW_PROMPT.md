# Design review of DroneChirp: prompts for a series of review agents

Written 2026-11-27, during the push to a JLCPCB release. The review covers the whole concept top to bottom, from the
system's purpose down to the 3D field solves, for both boards:
- **DroneChirp-TXR**, the pod (`~/pcbs/DroneChirp-TXR`);
- **DroneChirp-ECP5**, the one-board sister (`~/pcbs/DroneChirp-ECP5`).

This file is shared between the two repositories (`tools/parity_check.py`).

**When to run it.**
- **The pod:** once its release candidate 2 is frozen. Its state and recipe are in `docs/LAYOUT.md`.
- **The ECP5:** at any time, on its current planned copper and latest routed campaign. Its routing isn't finished: about
  55 nets are still in pieces on 6 layers. Its review therefore covers the design, the planned copper and the method,
  not a final board.

**How to run it.**
- **Stages 1 to 7 are independent.** Run them in parallel, one agent each. Stage 2 is four agents, and stage 5 is two.
- **Give every agent the common brief below, followed by its own stage.** Each writes its report to
  `~/pcbs/DroneChirp-TXR/docs/review/<stage>.md`, and nothing else. Tag every finding [pod], [ECP5] or [both].
- **Stage 8 runs last.** It gets every report and checks each finding before keeping it.
- **A finding is only as good as its evidence.** An agent that can't point at a file and line, a datasheet page, or a
  number it computed itself hasn't found anything yet.

---

## Common brief (prepend to every stage)

You are reviewing **DroneChirp**, a drone-borne calibration transmitter for radio telescopes, built as two boards that
do the same job.

**The pod, DroneChirp-TXR,** is a SYZYGY TXR-2 pod for the Opal Kelly Brain-1 (Zynq 7012S), 6 layers, two-sided JLCPCB
assembly.
- The Brain-1's two GTP lanes play designed one-bit patterns at 3.75 Gb/s.
- Every bit is retimed in an NB7V52M flip-flop, clocked by a 3.75 GHz LMX2572 PLL locked to a GPSDO.
- Each channel then runs through:
  - one of four switched filter rows (10 MHz to 1.875 GHz);
  - a stub section;
  - an ADL5904 level monitor;
  - a PE43711 step attenuator;
  - a 10 dB pad to an SMA.
- Two GNSS L1 front ends, made of SAWs, BGA524N6 LNAs and a one-bit sampler, sample on the same clock edges that launch
  the signal. That ties emission time to GNSS time.
- Everything that sets the signal's level, shape or delay sits in a heater-regulated zone under a printed, foam-lined
  cover. A cold slot with bridges isolates the zone thermally.

**The ECP5 board, DroneChirp-ECP5,** does the same on one board.
- A Lattice LFE5UM5G-45F drives the same filter rows at 5 Gb/s.
- It adds SDRAM, microSD, eMMC, Ethernet and USB-C.
- Its pMCU (STM32G071) runs the heaters and housekeeping.
- It's 6 layers, about 1,330 parts. An 8-layer stack is being scoped: `docs/STACK_8LAYER_PLAN.md` in that repository,
  once written.

**The first target is CHORD,** then CHIME, the low-frequency arrays and DSA-2000. The requirement driving the design is
knowing beams and bandpasses to 10^-3 to 10^-4 on 1-20 MHz scales (Jacobs 2026). So two things must hold: the signal
radiated in flight is the one measured in the lab, and its emission time is known.

**Where things are** (in each repository unless noted):
- **The purpose and its numbers:**
  - `README.md`;
  - `docs/research/JACOBS_2026_REQUIREMENTS.md`, `docs/research/TELESCOPE_FRONT_ENDS.md`, `docs/research/LINE_RATE.md`;
  - `docs/study/` (the one-bit transmitter study, the design against an RFSoC);
  - `docs/decision/` (the GNSS stop-band choice);
  - `docs/gnss_timing/FRONTEND.md` and `GATEWARE.md` (the GNSS timing chain and its budgets; pod repo);
  - `docs/PRIOR_WORK.md`;
  - `CLAUDE_CODE_CHAT.md`: every request and decision, in order. Read the owner's prompts and the coordinator's
    decisions before challenging a choice.
- **The specifications and the decisions that set them:**
  - `docs/SIMULATION_PLAN.md`, §5 above all: every spec, waiver and rule (P29 GNSS keep-outs, P30 self-isolation with
    its VT addition, the return-via acceptance rule, the precision-rail rules and rule (b)'s corner table, the PDN rule
    for passive bias ports).
  - `docs/PARITY.md` and `tools/parity_manifest.json`: what the two boards share and where they differ on purpose.
  - `docs/THERMAL.md`: the timing gate P2f ≤ 4.6 ps, with P3/P4 as targets and P1/P2 reported.
  - `docs/POWER_BUDGET.md`, `docs/INTERFACES.md`, `docs/HARNESS.md`, `docs/TELEMETRY.md`, `docs/MAVLINK.md`,
    `docs/RECORDING_FORMAT.md`, `docs/BOARD_COMPARISON.md`, `docs/BRINGUP.md` (pod).
- **The circuit, as code:**
  - `gen/schematic.py` and `gen/sch_*.py` (signal, bands, GNSS, heat, telemetry, control);
  - `gen/parts.py` (each part's LCSC number and why);
  - `gen/pintables.py`;
  - the drawn schematic in `hardware/*.kicad_sch`;
  - checks by `tools/sch_check.py`, `tools/pin_audit.py` (supply ranges per pin), `tools/net_check.py`.
- **The board, generated:**
  - `gen/placement.py`, `gen/outline.py` (outline, cold slot and bridges, zone);
  - `gen/revb_plan.py` (all planned copper: the flip-flop legs P27, the tap switches P28, the GNSS chain ends and tunnels
    P30, the escapes);
  - `gen/routes.py` (the router's stages and the power stage), `gen/router.py`/`gen/routing.py` (the grid router),
    `gen/pairs.py` (coupled pairs);
  - `gen/stitch.py`, `gen/tidy.py`, `gen/tune.py`;
  - `gen/rf_launch.py` (the SMA/MMCX launches and their voids), `gen/decap_plan.py`, `gen/silk.py`;
  - **ECP5 only:** `gen/negotiate.py` (PathFinder rip-up), `gen/gndfinal.py` (the final ground-via pass),
    `gen/holes.py`, `gen/bga.py`;
  - **pod only:** the post-passes in `tools/podfix/` (close4 etc.), with the exact recipe in `docs/LAYOUT.md`, "RC2's
    recipe".
  - The boards themselves: `hardware/*.kicad_pcb`. The ECP5's current boards are listed in `docs/HANDOFF_ROUTING.md`
    §15.
- **The simulations:**
  - `sim/PATH_MODEL.md`: the log of every EM and circuit run, with its numbers. Section 11.14 has the latest.
  - `sim/em_region.py` and `sim/em_region/strip_iso.py`: openEMS region models for P29 and P30, with the NB7V52M's
    internal terminations (`--nb7`) and the decouplers at their RF impedance (`--rl`).
  - `sim/em_lib/` (launches, via fits), `sim/em_stubs/`, `sim/land_em.py`, `sim/lfcv_em.py`, the bank leakage runs
    (`bank_leak`, `bank_analyse`).
  - The circuit models:
    - `sim/filters*.py`, `sim/FILTER_BANK.md`;
    - `sim/as_laid_rows.py`, `sim/tx_path_12g.py`, `sim/output_match` (`sim/rf_lines.py`, `sim/rfparts.py`);
    - `sim/serdes_eye.py`, `sim/pair_skew.py`, `sim/clock_paths.py`;
    - `sim/gnss_chain.py`, `sim/tap_branches.py`, `sim/p28_options.py`, `sim/loopback_stub.py`;
    - `sim/link_quality.py`, `sim/pattern_gen.py`.
  - Power integrity: `sim/pi/` (dc, pdn, jitter, cavity, and the cases files); `sim/power_paths.py`.
  - Thermal: `sim/thermal.py`, `sim/thermal_layout.py`, `sim/thermal_sensors.py`, `sim/thermal_timing.py`,
    `sim/THERMAL_LAYOUT.md`.
- **The checks and tools:**
  - `tools/launch_check.py` (`--in2`, `--gnss-keepout`, `--return-vias`), `tools/pcb_check.py`, `tools/path_walk.py`,
    `tools/label_check.py`, `tools/harness.py`, `tools/doc_check.py`;
  - **pod:** `tools/podfix/gates.sh`, `parity.sh` (real schematic parity), `rv_classes.py`, `bank_diff.py`,
    `bridge_copper.py`, `loop_eye.py`.
- **Gateware, firmware and mechanics:**
  - `gateware/` (pod: Brain-1 Zynq; ECP5: LiteX `soc.py`, `dronechirp_ecp5.lpf`, `dcu_raw.py`);
  - `firmware/` (the pMCU: heater loops, safety caps, telemetry; `make test`);
  - `mech/` (the cover, foam and labels; `check_cover.py`).
- **The release:** `mfg/` and `mfg/release/` (gerbers, BOM, CPL).
- **Data sheets:** `datasheets/` (vendor files listed in `docs/VENDOR_DATA.md`).
- **The group's rules for every board:** `~/OpticsPCBs/CLAUDE_PCB.md` (sections 2, 5, 10, 13, 14 and 15 above all).
  Use it as a checklist, and say where these boards break one of its rules.

**Known open items.** Don't report these as new. Do report if one is worse than recorded, or mis-characterised.
- **ECP5 routing:** about 55 nets in pieces on 6 layers. An outside-autorouter test (Freerouting) is running, then an
  8-layer study.
- **Pod RC2 waivers** (SIMULATION_PLAN §5): copper drop on +2V5_CML (local sense, set point 2.580 V), +3V3_PLL and
  +3V3_RF.
- **RC3 candidates** (pod `docs/LAYOUT.md`): six decoupling caps with no clean site, and remote sense with U410/J902
  moved.
- **R418 (17.2 k 0.1 %, the pod's +2V5_CML set point) has no confirmed LCSC number** (`docs/TO_FETCH.md`).
- **P1/P2 timing paths are reported, not gated,** until the LMX2572's and NB7V52M's tempcos are measured.
- **The thermal model's bridge copper:** it was found to differ from the routed copper. Cutting the GND fills on the
  bridges is the fix, and the extraction is being made automatic.

**Ground rules.**
1. **Read only.** Don't edit anything in either project.
   - Scratch work (scripts, re-runs with changed geometry, plots) goes in a directory of your own under `/tmp`.
   - Python with openEMS, scikit-rf, NumPy and SciPy: `~/.local/micromamba/envs/em/bin/python`.
   - KiCad's Python and CLI: through `tools/kienv.py`.
2. **Check, don't trust.** A document saying "checked" or "passes" is a claim. Re-derive the numbers that matter from
   the data sheet, a hand calculation or a re-run of the script, and say which you did. Read the data sheet itself, not
   only the transcription in `gen/parts.py` or a research note.
3. **Every finding carries:**
   - **severity:** **blocker** (the board won't work, won't be built, or breaks a part); **major** (a spec is missed or
     a part is stressed); **minor** (margin or quality); **note** (worth knowing);
   - **confidence:** **verified** (you reproduced it); **likely** (strong evidence, not reproduced); **suspected**
     (worth a look);
   - **the evidence:** file and line, data-sheet page and table, or your number with the method;
   - **what would fix it.**
4. **Design choices made on purpose are recorded with their reasons,** in `CLAUDE_CODE_CHAT.md`, `SIMULATION_PLAN.md`
   §5 and `PARITY.md`. Challenge one only with evidence that the reason is wrong or the cost too high. Don't re-suggest
   what was rejected for a stated reason without answering that reason.
5. **No style nits.** Naming, comment wording and code layout are out of scope unless they hide an error.
6. **Long jobs.** A full board generation takes 1-5 hours and an openEMS region solve 30-90 minutes on this shared
   machine.
   - Run one only when a finding depends on it.
   - Run at `nice 10` with at most 4 threads, and record its process-group PID in a file.
   - Signal only processes you started, by that PID. Never find or kill processes by name (no `pgrep -f`/`pkill -f`).
7. **Privacy.** Send nothing about the project, its owner or its files to an outside service.
8. **Report format:**
   - a summary of at most ten lines, with the three findings that matter most first;
   - the findings table (id, board tag, severity, confidence, title, evidence, fix);
   - what you checked and found sound, so the consolidator knows the coverage;
   - what you couldn't check, and why.

---

## Stage 1: the concept and its numbers

Does the system, as specified, do what the telescopes need? Are the requirements numbers a bench test can check? Read:
- `README.md` (both);
- `docs/research/JACOBS_2026_REQUIREMENTS.md`, `TELESCOPE_FRONT_ENDS.md`, `LINE_RATE.md`;
- `docs/study/*`, `docs/gnss_timing/FRONTEND.md`;
- `docs/BOARD_COMPARISON.md`, `docs/PRIOR_WORK.md`.

Probe at least:
- **The one-bit transmitter itself:**
  - Can retimed one-bit patterns through switched filter rows give a spectrum that is flat, stable and clean enough
    (spurs, harmonics, the image around the line rate) for 10^-3 to 10^-4 bandpass work?
  - Re-derive the spectral lines and their levels from `sim/pattern_gen.py` and `sim/link_quality.py`, and check the
    patterns' assumptions.
- **Level stability, lab to flight:** list every element that sets the radiated level and shape, its temperature
  coefficient, and the zone's regulation. Does the budget close at 10^-3 to 10^-4? Include the attenuator, the
  monitor, the pad, the SMA and the cable, and the antenna, which is outside the zone.
- **The timing chain:** GNSS one-bit sampling on the launch edges, against the claimed emission-time accuracy. Check
  that P1-P4 (`docs/THERMAL.md` §8) are the right paths and that their budgets add up. Does the fold actually cancel
  what it claims?
- **The link at the telescopes:** EIRP against each target array's band, sensitivity and saturation. Check the
  drone's range and its regulatory limits, and whether the levels are safe for the receivers (no compression, and no
  damage at closest approach).
- **The drone integration:** mass (pod about 213 g flying, ECP5 about 243 g), power, the MAVLink and harness
  interfaces, what happens on a brown-out or a lost link, and prop wash on the zone.
- **Requirements that aren't numbers, and numbers with no bench test.**

## Stage 2: the circuit against the data sheets (four agents)

For each part in your group, on both boards:
- every pin's connection against the data sheet's pin table and application circuit;
- every absolute maximum and recommended operating condition against what the circuit applies in every power state:
  power-up order, the USB-only or battery-only cases, the heater on and off, the fault cases;
- logic levels across every interface;
- the passive values against the data sheet's formulas;
- decoupling and filtering against the data sheet's layout guidance.

Re-run `tools/pin_audit.py` and read its config: are its ranges the data sheet's?
- **2a, the clock and the retiming:**
  - LMX2572 (loop filter, reference path, output power, VCO calibration, lock detect);
  - LTC6957 (the squarer);
  - ADCLK944 and LMK1D1204 (fan-out, terminations);
  - NB7V52M:
    - CML outputs and their VT termination networks, the internal 50 ohm terminations to VTD/VTD-bar/VTCLK/VTR;
    - the set point and supply range at the corners (SIMULATION_PLAN §5 rule (b): the ADCLK944's 2.375 V minimum
      against +2V5_CML);
    - R and R-bar's bias;
    - the polarity swaps (the GTP TXPOLARITY/RXPOLARITY settings; the ECP5's DCU polarity, `docs/TELEMETRY.md`).
- **2b, the RF path:**
  - the filter rows (`sim/FILTER_BANK.md`, `sim/filters*.py`) and their switches;
  - the stub section;
  - the ADL5904 level monitors;
  - the PE43711 attenuators (control levels, power-up state);
  - the output pad and SMA, the loopback tap switches (HD3SS3212, P28);
  - the DC blocks;
  - the output's power and voltage limits, against what the silk labels say.
- **2c, the GNSS front ends:**
  - the SAWs, the BGA524N6 LNAs (bias, stability, the VCC/PON wiring), the sampler;
  - the gain budget (73 dB) against the one-bit sampler's input, and the noise figure (`sim/gnss_chain.py`);
  - the antenna jacks' bias and protection;
  - the u-blox F9P interfaces.
- **2d, power, heat, protection and housekeeping:**
  - every regulator's dropout, noise and stability at its real load and output capacitance (TPS7A94: local sense, its
    ESR range);
  - the bucks' switching frequencies against the RF bands;
  - the fuses (pod F401 ASMD1206-200 derated, with its firmware cap; ECP5 F1301 0437008.WR);
  - the heater current loops: TLV9064 plus a pass device plus a 1 ohm sense. The pod has BCP56s with 47 ohm bases
    (RC2.1); the ECP5 has BSP295 MOSFETs on +5V_HEAT with 220 ohm gates. Check each pass device's junction
    temperature at its worst point, I = V/2R, with its collector or drain pour (sim/thermal_passdev.py on the
    ECP5, tools/podfix's heater check on the pod), and its drive at the worst gain or threshold;
  - the pMCU and its I2C expanders, the ADS7128s, the INA monitors;
  - ESD on every external connector;
  - the ECP5's SDRAM, eMMC, microSD, Ethernet PHY and USB-C (CC handling) against their data sheets.

## Stage 3: gateware, firmware and the system's software

- **Pod gateware (Brain-1):** the GTP configuration at 3.75 Gb/s (GT_CTRL_RESET, polarity), pattern playback and its
  timing closure, the loopback and its use in calibration.
- **ECP5 gateware:** the DCU configuration at 5 Gb/s, timing closure margin (7.1 %, 2 of 4 seeds), the LPF pin map
  against the schematic, the MON_SEL polarity (recently fixed: check the fix and its test), the recorder.
- **The pMCU firmware:**
  - the heater control loops and their limits;
  - the fuse-derating power cap (pod);
  - the USB input current cap (ECP5);
  - the watchdogs, and what happens on each fault;
  - `make test` and what it covers.
- **The data interfaces:** MAVLink, telemetry, the recording format (`docs/RECORDING_FORMAT.md`). Can the ground
  analysis reconstruct emission time and level from what's recorded?
- **Bring-up:** `docs/BRINGUP.md`. Is the first-power sequence safe, and does every measurement the design depends on
  have a step?

## Stage 4: placement, routing, DRC and the manufacturing package

- **Re-run the gates on each board's current file:**
  - DRC with real schematic parity (pod: `tools/podfix/parity.sh`);
  - `tools/launch_check.py --in2 --gnss-keepout --return-vias`;
  - `tools/pcb_check.py`;
  - `sim/pair_skew.py`.
  Compare with what `docs/LAYOUT.md` and `HANDOFF_ROUTING.md` claim.
- **The return-via acceptance rule** (SIMULATION_PLAN §5): is it physically justified at 3-6 GHz? Is the cavity
  check (`sim/pi/cavity.py`) that waives the residuals sound?
- **The planned copper** (P27-P30, `gen/revb_plan.py`): does each item do what its parity entry says?
- **JLCPCB manufacturability:**
  - the stack (JLC's 6-layer impedance stack, as `gen/project.py` declares it), drill and annular ring, via-in-pad,
    the cold slot's milling;
  - assembly: rotations, the CPL, parts' stock, the extended-part count and cost;
  - the BOM against the schematic.
- **The silk:**
  - every RF jack labelled with function, IN/OUT and limits (the owner's priority);
  - the labels' limits match the circuit;
  - they're visible with the cover on.
- **Reproducibility:** can the pod's RC2 be rebuilt from git alone (`docs/LAYOUT.md`, "RC2's recipe";
  `tools/podfix/lineage/`)? Does anything the board depends on live only in `build/`?
- **The ECP5's routing method:** are the router's rules sound? Is the plateau at about 55 nets a router limit or
  real congestion? Look at `docs/HANDOFF_ROUTING.md` §15 and `build/la7/planb/table.md`.

## Stage 5: the RF layout and the simulations, down to the 3D field solves (two agents)

### 5a. The field solves

- **The openEMS region models** (`sim/em_region*.py`, `strip_iso.py`):
  - **Mesh and boundaries:** mesh density at the gaps that matter; the PML distance; the end criterion (-50/-60 dB).
  - **Pitfalls:**
    - zero-thickness sheets off mesh lines get dropped (count the "Unused primitive" warnings);
    - nearly lossless lumped inductors can go unstable;
    - the port definitions and polarity.
  - **The model against the routed copper:** removed unused pads, fill clearances, KiCad's via-join rule.
- **P30 (GNSS self-isolation ≥ 95 dB):**
  - Re-run one lane on the current board with the corrected model (NB7V52M internal terminations, VT decouplers as
    shorts). Pod frz35 lane 0 gave 104.8 dB; ECP5 p30e/p30g gave 107.7/111.0 dB.
  - Do a convergence check: halve the mesh at the tunnel and the VT pins.
  - Is the 95 dB spec right (FRONTEND §2.7), and is L1 the only band that matters?
- **P29 (TX lanes into GNSS, ≥ 59 dB at L1, 67 dB at L5):** pod frz35 gave a 5.8 dB margin at L5. Does the excitation
  (C?01/C?02 ports) represent the GTP's real drive and edge rate?
- **The filter banks' leakage** (`bank_leak`; row B's S2-3 7.5 dB margin on the pod): the coupling paths, and the
  stub section's inductor-pad-gap bypass (`sim/PATH_MODEL.md` D-runs; D7's septum did nothing).
- **The launches** (`gen/rf_launch.py`, `sim/em_lib/`): the SMA/MMCX end launches, the GNSS jacks' voids (-23.8 dB),
  and the OUT_A/OUT_B CPWG. Check them against JLC's real stack and copper.
- **The via models** (em_lib's f2b fits) at 3-6 GHz, including the antipad floor rule.

### 5b. The as-laid circuit and the cascade

- `sim/as_laid_rows.py` and `sim/tx_path_12g.py` (S2-1, S2-2, Monte Carlo over tolerances); `output_match`
  (S22 -18.6 dB on the pod's worst board, against -17).
- `sim/serdes_eye.py`: the TX, RX and loopback eyes. The pod's lane-0 loopback is the tightest, at 1.6 dB.
- `sim/tap_branches.py`: the stubs off 5 Gb/s lines (the 1 mm branch rule). `sim/p28_options.py` (option Y).
- `sim/clock_paths.py` (margins 9.1-9.8 dB) and `sim/pair_skew.py` (the rows, the eps_eff per layer, delay rather
  than length).
- `sim/gnss_chain.py` (NF 2.28 dB).
- **Are the parts' models the makers' measured S-parameters,** where those exist (`datasheets/`, `sim/rfparts.py`)?
- **Does any result depend on a model never checked against a field solve or a measurement?**

## Stage 6: power integrity, thermal and timing stability

- **`sim/pi/dc.py`:**
  - the copper drop at 70 °C, full load;
  - the waivers and their ceilings;
  - rule (b)'s corner table against the data sheets' tolerances: TPS7A94 NR/SS current, VOS, the set resistor's
    tempco;
  - IPC-2152 at the fault current (the PTC's trip);
  - the via current, at most 1.0 A per via.
- **`sim/pi/pdn.py`, `jitter.py`, `cavity.py`:** are the targets the right ones (SIMULATION_PLAN §5)? Is the jitter
  bound case's "not physical" judgement sound?
- **The thermal model:**
  - the zone, the cover and foam, prop wash, the flight and lab cases;
  - the bridges' copper, now to be extracted from the board. Check the extraction (`tools/podfix/bridge_copper.py`)
    and what P2f becomes.
  - the heater power against the fuse and the supply;
  - every part's temperature at the hot case.
- **`sim/thermal_timing.py`:**
  - the tempcos it uses, their sources, and whether the sibling-part figures are reasonable;
  - the P2f gate's derivation (FRONTEND 4.2).
- **The heater control** in firmware: loop stability, sensor placement (`sim/thermal_sensors.py`), and the
  sensor-to-part gradients.

## Stage 7: the two boards' parity and the system view

- **Run `tools/parity_check.py`.** For each item in `docs/PARITY.md`, does each board do what the item says? Is any
  difference undocumented?
- **Shared files:** is any logic in a shared file wrong for one of the boards?
- **The pod against the ECP5:** where one board solved a problem the other still has, and where a decision on one was
  never carried to the other.

## Stage 8: consolidation (one agent, after the others)

You get every stage's report. For each finding:
1. **Check it yourself against the evidence given.** Discard what you can't confirm, or what a stated design reason
   answers, and say why.
2. **Merge duplicates,** keeping the strongest evidence.
3. **Rank what's left:** blockers first, each with the smallest fix that removes it; then majors; then the rest.
4. **List the areas no stage covered well enough to trust.**

Write `~/pcbs/DroneChirp-TXR/docs/review/CONSOLIDATED.md`, with:
- a one-paragraph verdict for each board: order as is, order after the listed fixes, or don't order;
- the ranked table, with board tags;
- the coverage gaps;
- for every blocker and major, a concrete change to the generator or the simulation that would show it fixed.
