# sim/pi: power integrity (SIMULATION_PLAN.md section 3), shared by both boards

Simulation agent S3. Edited in the pod's repo (DroneChirp-TXR) and pushed to DroneChirp-ECP5 with
`tools/parity_check.py --push sim/pi/...` after `--diff`.

## Running it

| Step | Command | Writes |
|---|---|---|
| Extract the copper (KiCad's own Python) | `~/.local/kicad10/AppDir/AppRun python3.11 sim/pi/extract.py hardware/DroneChirp-TXR.kicad_pcb build/pi/pod.json` | the zones' fills, tracks, vias, pads, footprints as JSON |
| Check the solvers | `~/.local/micromamba/envs/em/bin/python sim/pi/test_pi.py` | PASS/FAIL against closed forms |
| DC drop and current density | `python sim/pi/dc.py --board pod [--temp 70] [--h 0.1] [--pcb-json J] [--landing] [--widen NET:W] [--tag T]` | build/pi/dc_pod[_T].json; docs/images/sim/pi_dc_pod_[T_]*.png |
| PDN impedance, 1 kHz - 1 GHz | `python sim/pi/pdn.py --board pod [--h 0.15] [--only RAIL]` | build/pi/pdn_pod.json; docs/images/sim/pi_pdn_pod_*.png |
| Ground cavities, 1-12 GHz | `python sim/pi/cavity.py --board pod [--h 0.25]` | build/pi/cavity_pod.json; docs/images/sim/pi_cavity_pod_*.png |
| Supply noise into timing | `python sim/pi/jitter.py --board pod` (after pdn.py) | build/pi/jitter_pod.json |
| The ground's own DC drop | `python sim/pi/gnd.py --board pod` | printed |

dc.py's options (S3b):
- `--landing` is for planned boards. A load that no hop has reached draws its current at the hop's landing (its
  decoupling within 6 mm, where gen/routes.route_pads lands a whole chip's hop). Such loads are marked.
- A "HOT ... pour" row at a lumped part's pad centre is a model artifact, not copper. A shunt (circuit.py) joins its
  net at one cell, so a pour that floods the pad feeds the whole current into that point. On a 0.1 mm grid this gives a
  w_eff of about 0.46 mm whatever the pour is: ISNS_5V at R1318.2 and ISNS_HEAT at R1344.2 on the ECP5's pw2_2/pw2_3,
  0.46 and 0.47 mm. The real part takes the current across its terminal's width. Judge such a pour by its narrowest
  copper section away from the pad instead. (power helper 2 of DroneChirp-ECP5, 2026-11-26)
- A rail with an unjoined load or SNS pin is still solved: the drop is taken from the OUT pin, and an unjoined load is
  listed. A rail with no load joined is reported as not solved.
- Series parts are subtracted only where they lie on each load's own path from the sense node. A regulator sensing
  after its shunt holds the shunt inside its loop.
- `--apart` keeps separate pieces of one net apart, however near (2026-12-24). Without it a gap under about 1.4 cells is bridged, and the pod has gaps of
  0.01 to 0.05 mm between a net's own pieces, where tracks and pads round off. Use it with `--h 0.05`; it needs shapely (the `em` environment has it).
- Every solve is direct and asks its balance: what leaves the source is what the loads draw, or it stops (2026-12-24).
- `--widen NET:W[:LAYER]` is a what-if: that net's tracks of 0.35 mm or wider are set to at least W.
- `--tag` is named into the JSON and the plots.
- Every IPC-2152 run over 10 C and every barrel over 1.0 A are listed ("hot" in the JSON), with runs under 3 mm flagged
  as short.
- The fault case (SIMULATION_PLAN 5): a rail's `fault_a` in cases_*.py is its limiter's maximum current. The pod's +5V
  has 3.5 A (the PTC's trip); the ECP5's +5V has 5.8 A (U1304) and +5V_HEAT 4.0 A (U1311).
  - Each run is judged at its current scaled to that, against 40 C by the long-trace fit; short runs too.
  - Runs of 3 mm or more are also judged at operating current against 10 C.
  - The JSON gives dT_fault_C, fail_fault and fail_op.

Use `OMP_NUM_THREADS=2` (S3's share). The ECP5 board: `--board ecp5`, its JSON from its routed seed or planned board,
its cases in `cases_ecp5.py`, its plots in docs/images/ecp5/sim/.

## The files

- `extract.py`: pcbnew -> JSON (runs under KiCad 10's Python; nothing else needs pcbnew).
- `stack.py`: JLC06161H-7628 (F 35 um, In1-In4 15.2 um, B 35 um; 0.2104 / 0.4 / 0.2028 / 0.4 / 0.2104 mm), copper
  rho and TCR, 18 um via plating, er 4.4 (4.6 at 1 MHz), tan d 0.02.
- `geom.py`: the JSON as rasters (PIL) and lists.
- `network.py`: one net's copper as a network: zone fills and pads and via lands as h-mm cells (nine-point stencil:
  2/3 of the sheet conductance to each side neighbour, 1/6 to each corner), tracks as line resistors (split where
  another track, a via or a pad lands on them; overlapping ends joined), vias and plated pins as barrels.
- `circuit.py`: several nets joined by lumped parts (shunts, the PTC, a ferrite), the DC solve (current over each
  pad's area), the drop along the current's path to a load, grouped by where it happens.
- `dc.py`: the DC cases; IPC-2152 by Brooks and Adam's fit (dT = 215.3 I^2 W^-1.15 Th^-1, mils), a pour as the
  track that would carry its whole current at its peak density; vias against 1.0 A.
- `parts.py`: capacitors from Samsung's series-thru s2p files (datasheets/caps/raw/, git-ignored) rescaled for DC
  bias; TPS7A94 output impedance fitted to its load-transient figures; TPS7A94 PSRR read off figure 6-3; LP5907,
  carrier, ferrite and resistor models.
- `pdn.py`: the rail's copper as an RLGC network over ideal ground (each cell's L and C from its distances to the
  nearest ground layers above and below; tracks as microstrip; via segments outside the rail's own cavity as a loop
  with the nearest ground via), every capacitor on the rail with its ground pad's mounting, the regulator, the
  shunts; Z at each load from 1 kHz to 1 GHz.
- `jitter.py`: the PDN's impedances into timing: LDO noise, carrier ripple through PSRR, neighbours' crosstalk, on
  power_paths.py's sensitivities.
- `gnd.py`: the ground's own DC drop, all six layers, the return currents to the carrier's ground pins.
- `cavity.py`: facing ground copper with no other zone between, ground vias as shorts; modes near the clock
  harmonics and the driven impedance at every fast via, 1-12 GHz.
- `cases_pod.py` (and `cases_ecp5.py`): each rail's nets, source, sense node, series parts, loads and currents, and the
  PDN targets.
- `test_pi.py`: a strip of pour and a track against closed forms (within 4 %).

## Model gaps (they weaken the conclusions where said)

- Ground is ideal in the rails' DC and PDN models. Its own DC drop is solved apart (gnd.py: 2.2-2.7 mV on the pod).
- No IC package or die capacitance; the loads' ground pins' inductance is left out (the PDN is seen at the pads).
- The TPS7A94's output impedance is fitted to its transient figures, not measured; the LP5907's and the Brain-1's
  supply impedance are assumptions; the PTC's resistance (0.1 ohm) and the ferrite's are typical, not the fitted lots'.
- Supply-noise sensitivities: the NB7V52M's delay against VCC is unpublished (power_paths' bound, 164 ps/V, is
  pessimistic by construction); the LMX2572's pushing is unpublished.
- Capacitor C(V): Samsung's small-signal curves at 0 V scaled by its DC-bias curves (the bias-specific s2p needs the
  vendor's tool: docs/TO_FETCH.md).

## State (2026-11-26)

The tables are in CLAUDE_CODE_CHAT.md, "Simulation agent S3" (pod) and the ECP5 board's own log.

**The pod (hardware/DroneChirp-TXR.kicad_pcb, rev B release candidate, 2026-11-25 23:12): done.**
- DC (dc.py): five of six rails over their drop limits. The ISNS_* nets (regulator to shunt) and the feeds to the
  zone are 0.15-0.4 mm tracks, mostly on the 15.2 um inner layers. +2V8_GNSS passes. The 5 V entry is over IPC-2152
  (0.15-0.3 mm at 1.94 A; single vias at 1.6-1.94 A).
- PDN (pdn.py): +3V3_PLL, +2V8_GNSS and +5V pass. +2V5_CML fails at the samplers. +3V3_RF and +3V3 fail by their
  feeds' resistance. The flip-flops' decoupling is 4-10 mm from their VCC pins, giving 12-29 ohm at 1 GHz.
- Jitter (jitter.py): LDO noise and carrier ripple are negligible on typical sensitivities. Neighbour crosstalk on
  +2V5_CML is near the proposed 23 fs/mA for the ADCLK944. The NB7V52M figures rest on an unpublished bound.
- Cavities (cavity.py): ten modes within 5 % of 3.75/7.5/11.25 GHz driven by fast vias. Their vias (REFCLK,
  RX1, TX0, LOOP1, U103's Q0_N leg) have no ground via within 3.7-5.7 mm. Fix: a ground via within 1 mm of each, and
  stitching at 3 mm or less in the centre corridor and round flip-flop A's D input.
- Ground drop (gnd.py): 2.2-2.7 mV; negligible.

**The ECP5 board, the power helper's interim planned board (S3b, 07:15):** build/trials/gate_pw8 -> build/pi/ecp5_gate_pw8.json.
- PASS: +1V2 0.31 %, HTX/HRX, +2V5 (VCCAUX) 0.52 %, +3V3_PLL 0.61 %, +3V3_RF 0.73 %, +3V3_DLY 0.83 %, +2V5_CML 0.35 %
  (U201's branch still open), +5V_HEAT 1.63 %, +5V 2.14 %, +3V3 1.01 %.
- FAIL: VCCA 1.31 % (the 0.2 mm In2 escape to T6/U6) and +2V5_SMP 1.02 %.
- Not laid: VCCAUXA.
- IPC-2152 and vias: the TPS2121 necks (ISNS_5V/+5V, ISNS_HEAT), 0.4 mm B.Cu under U1304, one +5V via at 2.91 A.
- Fixes: the ECP5 log, "S3b job 1b".

**Model joints (S3b, network.py):**
- Ends off copper meet a cluster node.
- Tees are found at shared ends.
- Pads are tested by their polygons.
- End caps join every pad they overlap.
- Checked against KiCad's connectivity on gate_pw8: agreement on every rail net.

**Gap:** at h = 0.1 mm the raster still merges same-net copper under about 0.15 mm apart (adjacent pins of one chip, a
via beside a fill's notch). Use `--h 0.05` where it matters.

**The ECP5 board, planned (S3b, 03:10):** build/trials/gate_m1 (POWER_CLASS=1) -> build/pi/ecp5_gate_m1.json, `--landing`.
- PASS: +3V3_PLL 0.50 %, +3V3_RF 0.62 %, +3V3 1.16 % (of 3 %), +5V_HEAT 2.50 % (of 3 %).
- FAIL: +1V2 1.02 %, +3V3_DLY 1.11 %, +2V5_CML 1.37 %, +2V5_SMP 1.13 %, +5V 3.29 %.
- Not laid: +1V2_VCCA and +2V5 (routes.power_cases skips every U1001 sink).
- IPC-2152: ISNS_5V, the +5V trunk and its In2 hop, and ISNS_HEAT (26-80 C). Single vias at 2.91 A (+5V) and 1.84 A (+3V3).
- Causes and the what-if fixes: the ECP5 log, "Simulation agent S3b". U1307/U1308 sense after their shunts (schematic
  question raised).

**The ECP5 board, the earlier seed (S3):** run on the routing seed build/campaign/c3/s1 (in progress; extract with extract.py to
build/pi/ecp5_c3s1.json in that repo).
- DC: +3V3_PLL, +3V3_RF, +2V5_CML and +5V_HEAT fail the same way as the pod. +1V2 passes (2 mV). The other rails
  were not yet joined in that seed.
- PDN +1V2: 0.19 ohm at 56 kHz against Lattice's 48 mohm. This depends on the buck's assumed loop, so it is
  model-dependent. 75 mohm at 100 MHz.
- **To do when the ECP5 board is routed:**
  1. Extract the routed board.
  2. Run dc.py, pdn.py, jitter.py and cavity.py with `--board ecp5` (each rail's case is in cases_ecp5.py).
  3. Check VCCA/VCCHTX/VCCHRX and VCCAUX/VCCAUXA against Lattice: 1 % peak (SerDes), 0.25 % (PLL), bead ESR x I
     under 1 %.
