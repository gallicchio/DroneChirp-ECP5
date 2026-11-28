# em_lib: the boards' line and launch library (simulation agent S1, 2026-11-26)

Shared by both boards (docs/SIMULATION_PLAN.md section 1; edited in the pod's repo, pushed with
`tools/parity_check.py --push`). Everything here is simulated; nothing is measured.

- **Environment:** `~/.local/micromamba/envs/em` (openEMS 0.37, CSXCAD, scikit-rf), plus scikit-fem 12, gmsh 4.15,
  meshio and pyamg (pip, into that environment).
- **One openEMS job at a time,** through `queue.sh` (it runs `logs/queue.txt` in order); 7-8 threads.
  - The machine ran at a load of 37-54 on 32 cores all night, so openEMS got 15-40 MC/s.
- **The boards' copper** comes from copies in `build/em_lib/` (`pod_board.kicad_pcb`, `ecp5_board.kicad_pcb`), read
  by `board_geom.py`.

| file | what |
|---|---|
| `xsec.py` | 2D quasi-TEM field solver: P2 finite elements on a gmsh mesh, RLGC to 12 GHz, a causal dielectric, mask, etch, roughness |
| `lines.py` | the line library: every geometry in use, solved; `Library().zg(kind, w, s, f)` and `.abcd(...)` for the path models |
| `rfl_check.py` | sim/rf_lines.py's closed forms against the solves |
| `board_geom.py` | the boards' copper as shapely shapes by layer and net, a window, a cross-section profile, a synthetic board |
| `em3d.py` | an openEMS model of a board window (or a synthetic board) as laid: copper, vias, mask, parts on pads, ports |
| `launch_sma.py` | the BWSMA-KWE-Z001 launch, parametric (voids, keyhole, clearances) |
| `via_models.py` | the via transitions |
| `footprints_em.py` | the parts on the lines: 0402/0603 series lands, PE43711, PE42540, LFCG, LFCV, the 1 k taps |
| `data/` | the results (`lines.json`, `launch_sma/*.json, *.s2p`, `em3d/*.npz`, Touchstone files) |

## 1. Lines (2D field solves)

### 1.1 The model (`xsec.py`)

- **Stack:** JLC06161H-7628 (`sim/rf_lines.STACK6`).
  - F.Cu and B.Cu 35 um thick; the inner layers 15.2 um.
  - Prepreg 7628: er 4.40. The 0.4 mm cores: er 4.36. Both are JLCPCB's impedance-calculator values for Nan Ya NP-155F.
  - tan d 0.020 (the project's value; JLCPCB publishes none, and third-party copies of its calculator's table carry
    0.0168).
- **Dispersion:** the dielectrics are causal Djordjevic-Sarkar materials (10 kHz-1 THz) set to those values at 1 GHz.
  - The 7628 then runs from 4.79 at 1 MHz to 4.30 at 5.5 GHz and 4.26 at 12 GHz.
  - JLCPCB quotes 4.6 at 1 MHz. A causal material with tan d 0.02 cannot hold 4.6 at 1 MHz and 4.4 at 1 GHz; the
    loss tangent wins here.
- **Solder mask:** JLCPCB's calculator: er 3.8, tan d 0.02, 30.5 um on the laminate and in the gaps, 15.2 um over the
  copper.
- **Etch:** the etched face 17.8 um narrower than the base (JLCPCB's calculator).
- **Conductor loss:** the surface-current integral of the vacuum solution (the TEM current pattern), times Rs(f) and
  Hammerstad's roughness factor with Rq 1.0 um (the project's nominal). It is blended with the strip's DC resistance;
  L_int = R_ac / omega.
- **Dielectric loss:** to first order in tan d from the same potentials.
- **Checks:**
  - A thin microstrip against Hammerstad-Jensen: 0.8 % in Z, 0.6 % in eeff.
  - The conductor loss against Wheeler's incremental-inductance rule on the same mesh: 2.7 %.
  - The surface charge integrates to the solve's charge exactly.
  - Mesh: 4 um against 2 um elements at the copper moves Z 0.07 %.
- **Against openEMS** (sim/em_stubs, the same line, bare board): 55.08 ohm and eeff 2.997 here; openEMS 54.7-55.3 ohm
  and 2.99-3.02 on its fine and coarse meshes.
  - With mask, em_stubs' FDTD put 50 um of mask in the gaps (the gap filled plus 15 um over everything). That gave
    eeff 3.40-3.48.
  - JLCPCB's 30.5 um gives 3.275. sim/path_model.py's MASK_EEFF_EM (+12.6 %) is therefore about 3 points high: with
    JLCPCB's mask the printed stubs sit about 1.5 % higher in frequency than em_stubs found.

### 1.2 The geometries in use, as built (mask on the outer layers)

- **Notation:** w = track width, s = the coplanar fill's gap, mm.
- **Loss** is the total: conductor (Rq 1.0 um) plus dielectric (tan d 0.02).
- **Full curves** (Z0(f), gamma(f), R/L/G/C, 10 kHz-12 GHz) are in `data/lines.json`, read by `lines.Library`.

| line | where (section 1.4) | Z0, ohm: 1 / 6 GHz | eeff: 1 / 6 / 12 GHz | loss, dB/mm: 1 / 6 / 12 GHz (6 GHz: cond. + diel.) |
|---|---|---|---|---|
| F w 0.29 s 0.25 (the 50 ohm CPWG) | RF lines, both boards | 52.69 / 53.05 | 3.275 / 3.187 / 3.155 | 0.0055 / 0.0266 (0.0090 + 0.0176) / 0.0490 |
| the same, no mask | (the bare board) | 55.08 / 55.43 | 2.997 / 2.919 / 2.890 | 0.0052 / 0.0249 / 0.0456 |
| the same, 40.6 um copper (JLCPCB's 1.6 mil) | | 52.19 / 52.55 | 3.251 / 3.164 / 3.132 | 0.0055 / 0.0263 / 0.0484 |
| F w 0.29 s 0.10 | the ECP5 board's G1_N1 as filled today | 44.65 / 44.88 | 3.214 / 3.119 / 3.085 | 0.0066 / 0.0302 / 0.0543 |
| F w 0.29, no coplanar fill | | 55.58 / 55.99 | 3.414 / 3.323 / 3.290 | 0.0054 / 0.0266 / 0.0492 |
| F w 0.25 s 0.25 | necks into pads | 56.43 / 56.80 | 3.251 / 3.163 / 3.131 | 0.0056 / 0.0268 / 0.0492 |
| F w 0.40 s 0.25 | the tap branches, POSTF | 44.74 / 45.06 | 3.338 / 3.250 / 3.217 | 0.0055 / 0.0265 / 0.0489 |
| F w 0.20 s 0.25 | the pod's clock legs (RF class) | 62.07 / 62.47 | 3.223 / 3.135 / 3.103 | 0.0057 / 0.0272 / 0.0497 |
| F w 0.20 s 0.20 | the pod's pair legs (Default class) | 60.17 / 60.54 | 3.197 / 3.108 / 3.076 | 0.0059 / 0.0276 / 0.0503 |
| F w 0.15 s 0.20 | 0.15 mm signal tracks | 67.02 / 67.41 | 3.174 / 3.084 / 3.052 | 0.0061 / 0.0283 / 0.0513 |
| F w 0.15, no fill | | 73.60 / 74.09 | 3.332 / 3.240 / 3.207 | 0.0058 / 0.0275 / 0.0504 |
| B (over In4): the same as F at the same w, s | | (identical within 0.02 ohm) | | |
| In2 w 0.22 s 0.20 | the pod's GNSS In2 crossings | 48.88 / 49.23 | 4.477 / 4.336 / 4.285 | 0.0079 / 0.0371 (0.0139 + 0.0232) / 0.0676 |
| In2 w 0.22 s 0.25 | RF-class In2 lines (the ECP5's) | 49.85 / 50.21 | 4.473 / 4.334 / 4.283 | 0.0077 / 0.0364 / 0.0666 |
| In2 w 0.22, no fill | rf_lines.IN2_W's assumption | 51.18 / 51.56 | 4.469 / 4.332 / 4.282 | 0.0075 / 0.0358 / 0.0656 |
| In2 w 0.20 s 0.25 | the pod's 3.75 GHz clock legs on In2 | 52.12 / 52.49 | 4.476 / 4.336 / 4.284 | 0.0079 / 0.0369 / 0.0673 |
| In2 w 0.15 s 0.20 | 0.15 mm tracks | 57.77 / 58.14 | 4.490 / 4.343 / 4.290 | 0.0085 / 0.0391 / 0.0706 |
| In3 (the mirror of In2 in this stack) | REFCLK, RX legs | the same as In2 at the same w, s | | |
| pair F w 0.20 g 0.15, fill 0.35 off: Zdiff | the ECP5's DCU pairs (DIFF class) | 98.05 / 98.57 | odd 3.080 / 2.992 / 2.961 | 0.0061 / 0.0282 / 0.0509 |
| the same: Zcomm (Z_even / 2) | | 39.19 / 39.48 | even 3.457 / 3.364 / 3.329 | |
| the same, no mask: Zdiff | | 105.74 / 106.22 | odd 2.648 / 2.577 / 2.551 | |
| pair F w 0.15 g 0.15, fill 0.35 off: Zdiff | | 107.99 / 108.52 | odd 3.074 / 2.985 / 2.953 | 0.0064 / 0.0290 / 0.0521 |

- **What it says:**
  - The 50 ohm CPWG is 52.7 ohm as built: -32 dB of mismatch at each change to a true 50 ohm. No change is needed.
  - The DCU pairs are 98 ohm: right.
  - The pod's In2 GNSS crossings are 48.9 ohm: the zone keeps the Default 0.2 mm off them, not RF's 0.25, because their
    nets are not in the RF class. Harmless.
  - The ECP5 board's G1_N1 on F.Cu is 44.7 ohm where its pour fills 0.1 mm off it today (-25 dB at each end). It is
    mid-routing; the fix is G0_N1/G1_N1 (and every GNSS line) in the RF class, so the 0.25 mm CPWG gap rule applies.
- **The mask is worth -4.3 % in Z and +9 % in eeff** on the CPWG. The 15.2 um over the copper and the 30.5 um in the
  gaps both matter.
- **The loss at 6 GHz is 2/3 dielectric.** The tan d range (0.015-0.025) is +-25 % of it; roughness Rq 0.5-2.5 um moves
  the conductor part by -24 % / +15 % at 6 GHz (Hammerstad's factor 1.29 / 1.70 / 1.95).

### 1.3 sim/rf_lines.py against the solves

(see below)

### 1.4 Where each geometry is used (measured off the copper with `board_geom.profile`)

## 2. 3D models (openEMS)

What the 3D models share:
- **The stack:** em3d.py and launch_sma.py take xsec.py's stack. F.Cu and B.Cu are 35 um thick; the inner layers are
  sheets on their prepreg-side face.
- **Dielectrics:** at their 6 GHz permittivity (prepreg 4.30, core 4.26) and lossless. The line library carries the loss.
- **Mask:** it fills the outer copper's gaps. The 15 um over the copper is left out, because a 15 um cell would set the
  time step.
- **Ports:** openEMS line ports, their current probes widened over the 35 um strip (as em_stubs); the planes are
  de-embedded with each port's own measured line. Internal ports are 50 ohm lumped ports.
- **Boundaries:** PML_8. Where In1 is solid under the window, a PEC floor at In1 (em3d's z_floor), and signal vias stop
  above it.
- **No small metal in the PML** (S2b's recipe, sim/em_region.py). em3d: the copper crossing the window's edge is
  extruded straight out through a grading zone and the PML (uniform along each PML's normal). Every pad, via and track
  end stops at the window: sim/em_stubs found fence vias in the PML going unstable. The mask covers the whole domain.
  - S1's em3d clipped the board's copper into the PML as laid. S1b changed that before any em3d model ran.
- **Mesh** (S1b): `launch_sma.grade()`. Features closer than 0.25-0.4 of the local step are merged.
  - Neighbouring cells are within x1.3 both ways. The exception is two adjacent cells that are each a whole gap
    between features (the 35 um copper against its prepreg; close pad edges), worst 1.35-1.7.
  - Beyond the window, the cells grade up to the PML's 0.4 mm (0.25 mm in z), and the 8 PML cells are uniform.
  - Slabs get their cells per layer as a resolution, not as fixed lines.
  - em3d uses it always. launch_sma uses it with `--set grade=true`: the fine-mesh runs, `_f`.
  - The sweep runs (`_c`) keep S1's `fill()`, which limits only growth to the right. It jumped 0.4 to 0.04 mm (x10)
    at the em3d PMLs and x2.7-2.9 in the launch; the launch decayed cleanly anyway.
  - The fine graded GNSS launch agrees with the sweep mesh within 0.1 dB in band (section 2.1).
- **End:** -35 dB of energy (EndCriteria 3e-4). Runs that plateau above that are stopped with openEMS's ABORT file;
  the port data stand.
- **Two traps found and fixed:**
  - The SMA's coax shell landed on the line where it leaves the pad (a dead short; |S11| = 1).
    `launch_sma.check()` now flood-fills openEMS's own rasterised PEC before every run (CostasLink's check_cl.py).
  - Synthetic boards' fills ended at the window's edge while the line ports ran into the PML. The fills now run on
    through it.
- **S1b's corrections (2026-11-26, before or just after the runs concerned):**
  - **launch_sma.two_port:** port 2 runs on into the PML, so it is terminated in the model line's own Z (49.7-50.9 ohm,
    by mesh), not in 50 ohm.
    - b1/a1 is therefore S11 + S21 a2/a1. S1 took it as S11, and terminated() then added zl's mismatch again.
    - S at 50 ohm is now solved with reciprocity and unitarity. The sweep figures move by 0.1-0.3 dB; the fine-mesh
      figure moved by 1.5 dB.
    - S11 at 50 ohm is now purely reactive at low frequency, as a C-L-C launch must be.
  - **em3d nets_only** compared plain net names with the board's hierarchical ones ("/Signal: .../ATTIN_A"), so the
    taps model had no main line. It compares the last path component now.
  - **The taps:** R207 is 220 ohm as placed (REVB.md), not 470.
  - **analyse.footprints** de-embedded the series lands to the pads' centres; it now goes to their outer edges, as
    documented.
  - The em3d jobs ran 8 threads; they default to 7 now (EM_THREADS).
- **S1c's correction (2026-11-26, 09:50): the lumped ports' polarity.**
  - openEMS's LumpedPort reads U = V(stop) - V(start); em3d gave it start = the pad, so every lumped port stored
    -V(pad). Every line-to-pin transfer read -1 at DC.
  - em3d.waves now negates a lumped port's V and I. A lumped port is V(a) - V(b) (pad minus plane), as a line port is
    strip minus reference. The runs are unchanged, so no rerun.
  - fp_lfcg, fp_taps and fp_taps_fixed .s4p were regenerated: only the signs of their line-to-pin entries changed.
  - Unaffected: every |S|, every reflection, the taps' terminated results, and any cascade that puts a model across a
    pair of lumped ports (S2d's use), which sees D S D with D = -1 on both.
- **S1c, 11:10: lines that leave the window side by side couple beyond the port planes.**
  - em3d extrudes each line straight through the PML, so two parallel lines become a semi-infinite coupled pair. Their
    near-end crosstalk then saturates at the backward coefficient Kb = (Ze - Zo) / 2 (Ze + Zo), flat in frequency.
    The driven line's wave comes back in on its neighbour:
    - the BGA's legs (0.20/0.15 mm pair): -17.9 dB measured, against Kb -19 dB from Zo 49 and Ze 77 ohm (Ze from the
      leg's measured 59.9 ohm). Physical: the board's pair runs on too.
    - PE42540's rows AA and AB (2.5 mm apart at x0): -58.2 dB. An extrusion artefact: on the board, AB turns away
      0.4 mm past the window.
    - QTH's uncoupled legs (1.1 mm apart): -48.7 dB.
  - **S = B A^-1 with every port driven is immune.** The coupling lies beyond the planes and its wave is part of the
    measured a. So the Touchstone files stand, and the board's lines beyond the planes are the cascade's.
  - **Not immune:**
    - an undriven port's reading. PE42540's off pins absorb the returned wave, so analyse.offthrow_leak uses the off
      lines' outgoing b only;
    - a per-run b/a. Its column power sum read 1.0265 for the BGA's first excitation. Judge passivity on the full S.
  - A line port's own flat a/b (-21 to -23 dB) is its line's Z (57.7-59.9 ohm) against the 50 ohm reference, not a
    reflection.
  - Lines leaving by opposite edges (vias, lands, LFCG, LFCV, PE43711, taps) have none of this. Where the board's lines
    part soon after the window, fan them apart in the model or end them in lumped ports.
- **Each chip and differential result carries `checks`** (largest singular value of S, so passivity; largest
  |S_ij - S_ji|, so reciprocity), `port_names`, `line_planes_mm` (cut the walked copper there) and the pins' compact
  models (`pi_fits`). `analyse.py diffs` gives the BGA/QTH mixed-mode results.
- **Results reach DroneChirp-ECP5** after every analysis: .sNp copied by hand (parity_check doesn't carry them), JSON
  with `tools/parity_check.py --push`.

### 2.1 SMA launch (BWSMA-KWE-Z001)

- **Geometry:** read off both boards; voids measured on every layer (section 1.4's tool). The voids:
  - pod J201/J301: F.Cu clearance 1.9 mm radius; In1, In2 and B.Cu voids 2.2 mm; In3/In4 empty at the SMA end (only
    the legs' rings, 2.49 mm off);
  - ECP5 J201/J301: the same, with In3/In4 present and voided at 2.2 mm;
  - **GNSS SMAs J701/J801:** no voids on the boards S1 read. In1/In2/In3 came 0.85 mm from the pin (0.2 mm off the
    1.3 mm hole), the F.Cu pour 1.2 mm. Both board agents have since put them in gen/rf_launch.LAUNCH_SMAS (S1's
    finding): F.Cu 1.9 mm, every inner layer and B.Cu 2.2 mm;
  - REF IN J101 and PPS IN J402: no voids. They carry 10 MHz-class and pulse signals, so no change is needed.
- **Model:** `launch_sma.py`. The pin is fed by a vertical 50 ohm PTFE coax that lands on the pad, with the jack's
  0.1 mm flange relief over the line. Port 2 is on the CPWG; its plane is the pad's edge, 1.0 mm from the pin.
  - **Sweep mesh (`_c`):** 0.08 mm round the launch, 0.15 mm along the line, 0.4 mm far; about 2.0 M cells.
  - **Fine mesh (`_f`):** res_fine 0.05, graded; about 3.7 M cells.
- **Figures:**
  - **s50:** S11 with 50 ohm on both sides, the launch alone.
  - **z52.9:** S11 with port 2 in the 0.29/0.25 CPWG as built (52.9 ohm, section 1.2). It is what the jack sees from
    the launch plus the line's own -31 dB step.
  - **The bands' worst:** taken from 0.25 GHz up. The DC-free pulse is too weak below 0.2 GHz to trust there, and the
    launch's reflection only falls toward DC (it is a C-L-C, much smaller than a wavelength).
- **Specs** (SIMULATION_PLAN.md section 5, S1's as revised): transmit at or below -20 dB over the operating band, the
  rows' pass band, 10 MHz-1.875 GHz on both boards (coordinator, 04:00: the ECP5's 5 Gb/s moves the images, not the
  band); GNSS at or below -20 dB at 1.16-1.61 GHz.

**Results (S11, dB; s50 / z52.9)**

| run | what | 1.176 GHz | 1.575 GHz | 1.875 GHz | 2.5 GHz | 6 GHz | 12 GHz |
|---|---|---|---|---|---|---|---|
| `pod_built_c` | pod J201/J301 as built | -27.5 / -24.9 | -24.7 / -22.7 | **-23.0 / -21.2** | -20.1 / -18.6 | -8.9 | -0.5 |
| `ecp5_built_c` | ECP5 J201/J301 as built | -27.1 / -24.7 | -24.4 / -22.5 | -22.7 / -21.0 | **-19.8 / -18.4** | -8.7 | -0.4 |
| `key35_c` | pod, In1/In2 keyhole 3.5 x 1.1 mm | -31.8 / -26.4 | -28.2 / -24.2 | -25.9 / -22.6 | -21.8 / -19.4 | -7.8 | -0.4 |
| `pod_gnss_c` | GNSS J701/J801 as built, no voids | -11.3 / -11.0 | **-9.0 / -8.7** | | | -0.9 | -5.8 |
| `gnss_ecp5_void_f` | ECP5 GNSS with LAUNCH_SMAS voids, fine mesh | -27.5 / -24.9 | **-24.8 / -22.7** | | | -8.9 | -0.5 |
| `gnss_pod_void_f` | pod GNSS with LAUNCH_SMAS voids (In4 absent), fine mesh | -27.7 / -25.0 | **-24.9 / -22.8** | | | -9.0 | -0.5 |

| jack | band | worst s50 | worst z52.9 | spec | verdict |
|---|---|---|---|---|---|
| pod OUT A/B (`pod_built_c`) | 0.25-1.875 GHz | -23.0 dB | -21.3 dB | -20 dB | **pass**, 3.0 / 1.3 dB margin |
| ECP5 OUT A/B (`ecp5_built_c`) | 0.25-1.875 GHz | -22.7 dB | -21.0 dB | -20 dB | **pass**, 2.7 / 1.0 dB margin (to 2.5 GHz it would be -19.8 dB; the band is 1.875 GHz) |
| GNSS, voided (`gnss_ecp5_void_f`, fine) | 1.16-1.61 GHz | -24.6 dB | -22.5 dB | -20 dB | **pass**, 4.6 / 2.5 dB; mismatch loss 0.02-0.03 dB |
| GNSS, voided (`gnss_pod_void_f`, fine) | 1.16-1.61 GHz | -24.7 dB | -22.6 dB | -20 dB | **pass**, 4.7 / 2.6 dB |
| GNSS as built (`pod_gnss_c`) | 1.16-1.61 GHz | -8.8 dB | -8.5 dB | -20 dB | fail (0.59 dB mismatch loss): fixed by the voids |

**The ECP5 sweep, for the record (sweep mesh), and each launch with S2c's 0.15 mm jack feed**

The last column is the worst in-band S22 at the jack: sim/output_match.jack_s22 unchanged (pod path, nominal), with
jack_line (0.15, 0.25), over rows A-D and both channels.

| run | change | s50 / z52.9 to 1.875 GHz | s50 to 2.5 GHz | 6 GHz | C1 / L / C2 | with the 0.15 mm feed |
|---|---|---|---|---|---|---|
| `ecp5_built_c` | as built | -22.7 / -21.0 | -19.8 | -8.7 | 0.76 pF / 1.28 nH / 0.28 pF | **-22.9 dB** |
| `ecp5_key35_c` | In1/In2 keyhole 3.5 x 1.1 mm | -25.4 / -22.3 | -21.4 | -7.7 | 0.75 / 1.45 / 0.26 | **-22.9 dB** |
| `ecp5_key50_c` | keyhole 5.0 x 1.1 mm | -25.3 / -21.7 | -20.2 | -6.0 | 0.74 / 1.52 / 0.17 | -21.3 |
| `ecp5_void30_c` | voids 3.0 mm on In1-In4 and B.Cu | -26.7 / -23.2 | -22.8 | -9.0 | 0.67 / 1.40 / 0.25 | -22.1 |
| `ecp5_pinclip_c` | centre pin clipped to 0.3 mm below the board | -24.3 / -22.2 | -21.3 | -10.1 | 0.64 / 1.21 / 0.23 | -22.6 |
| `pod_built_c` | the pod as built | -23.0 / -21.3 | -20.1 | -8.9 | 0.75 / 1.26 / 0.27 | **-23.0 dB** |
| `pod_built_f` | the pod as built, fine graded mesh | -23.2 / -21.4 | -20.2 | -9.2 | 0.76 / 1.23 / 0.27 | **-23.0 dB** |
| `key35_c` | the pod, keyhole 3.5 mm | -25.9 / -22.6 | -21.8 | -7.8 | 0.73 / 1.45 / 0.25 | -22.5 |

- On its own, each variant improves the launch, by 1.6-4.0 dB in band.
- With the 0.15 mm feed (series L), as built and the 3.5 mm keyhole tie at -22.9/-23.0 dB on row C. The 5 mm
  keyhole overcompensates; the larger voids and the clipped pin take away C that the feed was sized against.
- Every row's worst is row C's (0.65-1.875 GHz). Row A (from 10 MHz) is -25.3 dB for every launch.
  - An earlier ranking (S1b, 04:10) read row A from the DC-free runs' noise below 0.25 GHz; the Touchstone files now
    carry the low-band fit (launch_sma.low_band).
- **The fine mesh confirms the pod's launch:** pod_built_f is -23.2 dB to 1.875 GHz, against pod_built_c's -23.0.
- **Recommendation:** each board's launch as built, with the feed. No void or keyhole change.

- **The compact model** (coax 50 ohm, then shunt C1, series L, shunt C2, then the line), fitted 0.1-12 GHz:
  - pod as built: C1 0.75 pF, L 1.26 nH, C2 0.27 pF;
  - ECP5 as built: 0.76 pF, 1.28 nH, 0.28 pF;
  - GNSS voided: 0.80 pF, 1.27 nH, 0.29 pF;
  - keyhole 3.5: 0.73 pF, 1.45 nH, 0.25 pF.
- **What sets it:** the plated barrel below F.Cu and the 1.9 mm of pin and solder under the board are an open stub of
  about 3.5 mm, hanging on the junction.
  - At low frequency it is most of C1.
  - Its quarter-wave resonance near 12 GHz shorts the junction.
  - CostasLink's 4-layer model of the same jack found 0.5 pF and -7.1 dB at 5.8 GHz. Its V3 test board measured
    -12.7 to -15.1 dB, so the model runs about 5 dB pessimistic there.
  - The ECP5's In3/In4 planes (voided 2.2 mm) cost 0.3 dB against the pod's empty In3/In4.
- **A keyhole** (the In1/In2 void carried along the line) adds series L over the line's first millimetres, which
  offsets the shunt C in band: 2-3 dB better to 2.5 GHz, 1 dB worse at 6 GHz, which no spec covers.
- **Mesh:** the fine graded mesh (`gnss_ecp5_void_f`) and the sweep mesh (`pod_built_c`, nearly the same geometry)
  agree within 0.1 dB to 3 GHz.
- **Passivity:** |S11|^2 + |S21|^2 is 1.07 at 6 GHz on these meshes (as CostasLink's): |S11| is the figure to use;
  |S21| reads high.
- `pod_built_c` was S1's run with a Gaussian that carries DC. It was stopped at -34.2 dB, and its low-frequency data
  are clean. Every later run is DC-free.
- **Touchstone:** `data/launch_sma/<run>.s2p` (50 ohm; port 1 the jack's coax at the board's top face, port 2 the
  CPWG at the pad's edge). They are in both repos.
  - **Below 0.25 GHz they carry the C-L-C model fitted over 0.4-2 GHz,** cross-faded in over 0.25-0.40 GHz
    (`launch_sma.low_band`; DC-free runs only). There the DC-free pulse is too weak: S11 read -26 to -31 dB at
    10 MHz, against -69 dB from pod_built_c, whose pulse carries DC.
  - The fit reproduces pod_built_c's clean low band within 0.3 dB (-69.1 against -68.9 dB at 10 MHz, -49.1 at 0.1 GHz).
  - em3d's Touchstone files get the same treatment (`em3d.low_band`: a real-coefficient polynomial in j omega).

![launch](../../docs/images/sim/em_lib_sma_launch.png)

![gnss](../../docs/images/sim/em_lib_sma_gnss.png)

### 2.2 MMCX test points and their pick-offs (ATTIN_A: `footprints_em.py taps`, the pod's copper as laid)

- **Model:** ATTIN_A from the stub section towards U204, window (37.6, 146.5)-(42.6, 150.5).
  - The parts: R140 (1 k, to the POST A MMCX) and R207 (220 ohm, to the detector: 49.9 ohm || ADL5904 behind C212),
    both on a shared 0.4 mm branch, 1.42 mm to R140 and 1.24 mm on to R207.
  - The ports: 1-2 the main line; 3 R140's far pad; 4 R207's far pad.
  - 4 excitations, clean decay, reciprocal within 0.012.
- **Main line** (`analyse.taps_eval`; jack open, 0.4 pF, or 50 ohm; detector 50 ohm or open):

| case | IL to 1.875 GHz | RL to 1.875 GHz | IL / RL at 6 GHz |
|---|---|---|---|
| as built (detector 50 ohm; jack 50 ohm, open or 0.4 pF) | 1.06 dB | 16.2 dB | 2.1 / 8.0 dB |
| the MMCX pick-off alone (detector port open) | 0.88 dB (0.21 dB at 10 MHz) | 14.7 dB | 2.3 / 7.7 dB |

- **Against the spec as first proposed** (IL <= 0.3 dB, RL >= 25 dB to 6 GHz): **fail**. The re-placed taps (`fp_taps_fixed`) pass the revised spec (in band: 0.35 dB terminated, 0.30 dB open, RL 22.2-22.7 dB).
  - The branch and its pads hang about 0.55 pF on ATTIN_A: the copper 0.36 pF, the two 0402 pads 0.1 pF each.
  - The 220 ohm detector tap is 0.77 dB and -21 dB by design.
- **Proposed fix** (board agents): each resistor's pad 1 directly on ATTIN_A, with no branch. Estimate: the pick-off
  alone at 0.21 dB, RL about 28 dB at 1.875 GHz and about 25 dB at 6 GHz.
- **Touchstone:** `data/touchstone/fp_taps.s4p`. Figure: `docs/images/sim/em_lib_taps.png`.

### 2.3 Via transitions (`via_models.py`)

- **The boards' vias** all have remove_unused_layers and keep_end_layers: a signal via has pads on its end layers and
  where its net has copper, none elsewhere.
  - em3d follows that rule since 06:20 (`Model._via_pad`).
  - The first f2in2 run drew pads on every layer, 0.1 mm from In1/In3's planes: S11 -22.9 dB at 1.875 GHz, -12.7 at
    6, about 0.36 pF too much. It is kept as `via_f2in2allpads_WITHDRAWN.s2p` (renamed by S1c) and was rerun.
- **Spec:** -20 dB to 6 GHz, -15 dB to 12 GHz (planes +-0.6 mm from the via, 50 ohm). The coordinator decides at
  3.75 and 5 GHz against -21 dB.
- **Geometry:** a 0.45/0.25 mm via. Lines 0.29/0.25 CPWG on F/B, 0.22/0.20 mm on In2. A ground via 0.85 mm off,
  except nognd. Antipads are radii from the via centre, on the layers the via passes without joining.

**Results: worst of S11/S22, dB**

| case | antipads | 3.75 GHz | 5 GHz | 6 GHz | 12 GHz | series L / shunt C |
|---|---|---|---|---|---|---|
| `f2in2` | as built: In1/In3 0.325, In4 0.625, B 0.425 | -20.1 | -17.5 | -15.8 | -9.4 | 0.26 nH / 0.29 pF |
| `f2in2_ap` | In3 0.6, In4 0.7, B 0.6 | -24.7 | -21.9 | -20.0 | -12.5 | 0.17 / 0.19 |
| `f2in2_ap8` | In3 0.8, In4 0.9, B 0.8 | -27.8 | -24.8 | -22.7 | -13.9 | 0.07 / 0.12 |
| `f2in2_ap8g95` | ap8 with the GND via at 0.95 mm (buildable form i) | -28.3 | -25.2 | -23.2 | -14.3 | 0.08 / 0.12 |
| `f2in2_ap8cut` | ap8 with In4's hole cut to 0.8 mm at the GND via (buildable form ii) | -27.8 | -24.8 | -22.7 | -13.9 | 0.07 / 0.12 |
| `f2in2_nognd` | as built, no ground via (the pod's TX clock legs) | -21.7 | -18.0 | -15.5 | -11.7 | 0.27 / 0.29 |
| `f2b` | as built, 0.425 | -25.6 | -23.4 | -22.0 | -15.9 | 0.36 / 0.10 |
| `b2in2` | as built: In1 0.325, F 0.425 (the stub up to F) | -23.4 | -19.9 | -17.5 | -9.8 | 0.36 / 0.28 |
| `b2in2_ap` | In1 0.6, F 0.6 | -27.9 | -23.9 | -21.2 | -12.8 | 0.35 / 0.22 |
| `b2in2_ap8` | In1 0.8, F 0.8 | -29.8 | -25.6 | -22.7 | -14.1 | 0.34 / 0.20 |

- **What sets it:** the barrel's stub beyond the exit layer, and the planes 0.2 mm from the hole on the layers it
  passes.
- **Buildability** (KiCad 10 joins a GND via to a fill only if its centre is outside the hole; layout agent 6): ap8's
  GND via at 0.85 mm sat inside In4's 0.9 mm hole. Its barrel touched In4 in the model, so ap8 is electrically form
  ii. Form i (GND via at 0.95 mm) is 0.4 dB better at 5 GHz, and form ii is identical to ap8: neither is worse, and
  the board agents' preference (i) stands.
- **Recommended** (sent 08:00): 0.8 mm antipads (0.9 on In4) on every layer a fast signal via passes without
  joining, at least 0.6 / 0.7 mm; a ground via within 1.0 mm.
  - F-to-B through vias pass as built.
  - Only F-to-B passes -15 dB at 12 GHz.
- **The ECP5's Q2 vias** (`q2`, `q2_ap`, `q2_ap1`: F escape, In2 line, and a B.Cu branch to a 100 ohm pull-down)
  were run after this block; see section 5.

### 2.4 Parts on the lines

**Series lands** (synthetic, on the 0.29/0.25 CPWG, the pour 0.25 mm off the pads; planes at the pads' outer edges;
all decayed to -35 dB):

| land | pad C (open, pads alone) | shorted: excess C per pad / L | S11 at 1.875 / 3.75 / 5 / 6 / 12 GHz | verdict (-20 dB to 6 GHz) |
|---|---|---|---|---|
| 0402 (0.54 x 0.64 at 1.02) | 0.10 pF | 0.054 pF / none | -30.0 / -23.9 / -21.4 / -19.9 / -14.0 | accepted (coordinator): 0.1 dB over at 6 GHz, which carries no signal |
| 0603 (0.88 x 0.95 at 1.58) | 0.22 pF | 0.24 pF / 0.27 nH | -19.5 / -13.7 / -11.5 / -10.2 / -6.6 | the rows' filter inductors: the pad C goes into the filter models |

- **as_laid_rows assumes 0.075 pF (0402) and 0.15 pF (0603) a pad**; the EM gives 1.36x and 1.47x that. S2c is
  rerunning the rows with the EM values.
- **Coupling across an open land:** 0.0025 pF (0402), 0.0018 pF (0603).
- **In1 relief under the pads** (`_rel` cases: In1 cut 0.2 mm round each pad, In2 below; S1c, run for information):
  0402 shorted -28.0 dB at 6 GHz (-24.6 worst at 6-12), 0603 shorted -26.1 dB (-17.0). The excess pad C goes to
  about zero (shorted lands: 0402 -0.02 pF, 0603 +0.03 pF). The open lands' C then trades against delay, so their
  fit reads 0 at its bound. The coordinator decides after S2d's rerun with the as-built EM pads.
- **Chips** (S1c; the pod's copper as laid; lumped 50 ohm ports pin-to-In1 for the vendor models to go across; plane
  coordinates, port names and pin compact models in compact.json; figures em_lib_fp_<case>.png):

  | file | ports | reflections at 1.875 / 6 GHz | pin model (line or pad to pin) | leakage round the part, 3.7-12 GHz | checks (sv / recip. to 6 GHz) |
  |---|---|---|---|---|---|
  | fp_lfcg.s4p | 2 lines, 2 pins | -26.3 dB or better to 6 GHz | 0.12-0.13 nH, 0.096-0.099 pF | -70.7 dB (S21), pins -65.0 | 1.0021 / 2.8e-3 |
  | fp_lfcv.s4p | 4 lumped: C2407.2, FL2402.1, FL2401.1, FL2401.2 | -21.0 / -11.8, -18.7 / -10.2 (the filter's 0.3 pF pads) | 0.116 pF - 0.284 nH - 0.290 pF; 0.228 - 0.400 - 0.318 | -70.8 dB, pins -64.1 | 1.0018 / 1.9e-3 |
  | fp_pe43711.s4p | 2 lines, RF1/RF2 pins | lines -47.0 / -36.3, -59.8 / -41.9 | 0.108 nH / 0.054 pF; 0.132 / 0.059 | -84.0 dB, pins -70.2 | 1.0047 / 8.9e-3 (0.5 deg) |
  | fp_pe42540.s4p | bank and row AA lines, RFC/RF1 pins | lines -53.5 / -41.2, -62.9 / -43.6 | 0.112 nH / 0.052 pF; 0.124 / 0.055 | -67.6 dB, pins -60.0; into the off rows' lines -57.9 dB | 1.0059 / 1.2e-2 (0.7 deg) |

  - LFCV's vendor file (Mini-Circuits, TB-526+) does not say where its planes are; if they include the fixture's pads,
    the 0.3 pF per pin is counted twice.
  - PE42540's off rows are in the model (lines plus pins as 50 ohm loads), not in the file; `offthrow_leak` gives their
    coupling from the off lines' outgoing waves.

### 2.5 Differential transitions (ECP5 BGA escape, SYZYGY QTH)

**SYNTHETIC approximations** (diff_models.py; S1c). Both are built to the boards' numbers, not read off the boards.
Neither has the package or the connector, so they describe the board's escape only; label them so wherever used.

`analyse.py diffs` gives the mixed-mode results at 100 ohm, P first. Ports 1/2 are the P/N balls or pads (lumped);
ports 3/4 are the legs, with planes 1.0 mm in and not de-embedded. Each ran 4 excitations, all decayed monotonically
to -35.3 to -37.5 dB. The figures are em_lib_diff_<case>.png and em_lib_diff_qth_clearance.png.

| file | Sdd11 at 1.875 / 3.75 / 5.625 GHz | worst to 6 / 6-12 GHz | Scd21 worst to 6 / 6-12 | via spec (-20 to 6, -15 to 12) |
|---|---|---|---|---|
| diff_bga.s4p (ECP5 DCU escape) | -40.7 / -35.2 / -32.6 | -32.2 / -28.8 | -60.5 / -55.1 | pass, 12.2 / 13.8 dB margin |
| diff_qth.s4p (pod QTH lanes, clearance 0.325 mm as modelled) | -28.9 / -22.5 / -19.0 | -18.5 / -17.3 | -39.0 / -24.3 | fails to 6 GHz by 1.5 dB; passes 6-12 |
| diff_qth_ap425.s4p (clearance 0.425 mm on In1-In4) | -33.9 / -24.4 / -19.0 | -18.2 / -14.4 | -39.5 / -26.0 | fails both, by 1.8 / 0.6 dB |
| diff_qth_ap600.s4p (clearance 0.6 mm on In1-In4) | -34.5 / -23.4 / -17.4 | -16.5 / -11.3 | -39.7 / -27.5 | fails both |

- **The QTH's worst is not its vias.** At 6 GHz the connector side is capacitive in every case: Zdd11 89-20j,
  100-25j and 112-30j ohm.
  - Wider clearances lift the via section's impedance (to 109-114 ohm at 3-5 GHz with 0.6 mm), which helps below about
    4.5 GHz and hurts above.
  - The term left is the 0.30 x 1.45 mm pads' C to In4. The coordinator kept 0.325 mm.
- **In4 relief under the pads: an A/B, both RE-PORTED** (`qth_ip`, `qth_ip_rel`; S1c, 13:30;
  em_lib_diff_qth_relief.png).
  - Why re-ported: relief removes In4 under the pads, where qth's vertical ports land. Both cases instead use an
    in-plane B.Cu port from each pad's outer end across the 0.2 mm gap to the ground fill.
  - The relief: In4 cut 0.2 mm round each pad, one 1.20 x 1.85 mm window under the pair.
  - Re-ported, as built: Sdd11 -26.4 dB worst to 6 GHz, -20.0 dB at 6-12 GHz.
  - Re-ported, relieved: -28.1 dB and -14.8 dB.
  - The relief's change: -1.0 / -4.9 / -2.3 / -1.7 dB at 1.875 / 3.75 / 5.625 / 6 GHz, and +5.2 dB at 12 GHz. Scd21
    is 1.8 dB worse to 6 GHz.
  - Applied to qth's baseline: -20.2 dB worst to 6 GHz and -15.2 dB at 6-12. That passes both limits by 0.2 dB, inside
    the model's accuracy.
  - **The port moves the result more than the relief does.** The as-built breakout is -18.5 dB with vertical ports
    and -26.4 dB with in-plane ones. So the connector interface, unmodelled (Samtec's model is not public), sets the
    answer above 5 GHz.
  - The coordinator decides between the relief and a waiver: -28.9 dB at the lane's Nyquist, with the connector
    dominating above 5 GHz.
- QTH loses 5.7 % of its power at 6 GHz and 23 % at 12 GHz into the plane cavities, through the vias' clearances. Its
  reciprocity error is 1.9-2.2e-2 (about 0.1 dB, 1 degree), the library's largest; the slow cavity decay under a
  -35 dB end criterion fits it.
- BGA's reciprocity error is 8.6e-3, at 0.38 GHz only (the low-band fade).
- The legs couple beyond the planes (section 2, S1c 11:10): the BGA pair's -17.9 dB near-end crosstalk is physical.

## 3. Specs proposed (for SIMULATION_PLAN.md section 5; the coordinator approves)

No document sets these above 3.7 GHz. Each is proposed from the physics of the path it sits in.

| item | proposed spec | why | status |
|---|---|---|---|
| 50 ohm lines, as built | Z0 within 50 ohm +-10 % (45-55), 0.3-12 GHz | -26 dB per junction at the limit; the parts' own pads are worse | 0.29/0.25 CPWG 52.7-53.2 ohm: **pass**. ECP5 G1_N1 at 0.10 mm gap, 44.7 ohm: **fail**, fix in the net class |
| DCU and lane pairs | Zdiff 100 ohm +-10 % | the ECP5's CML and the GTP's 100 ohm | 0.20/0.15 mm, fill 0.35 mm off: 98 ohm, **pass** |
| SMA launch, transmit outputs (J201/J301) | **approved as revised:** S11 <= -20 dB over the operating band, the rows' 10 MHz-1.875 GHz on both boards; nothing above it | S1 proposed -15 dB to 6 GHz; the coordinator judged the jack in band only (out of band S2-1's emission limit binds, and a mismatch only helps it) | pod -23.0 dB (s50), -21.3 into 52.9 ohm; ECP5 -22.7 / -21.0: both **pass**. No keyhole needed |
| SMA launch, GNSS inputs (J701/J801) | **approved:** S11 <= -20 dB at 1.16-1.61 GHz (0.04 dB, about 0.04 dB of NF) | the loss ahead of the LNA adds to the noise figure | as built (no voids): -8.8 dB, 0.59 dB mismatch loss: **fail**. With LAUNCH_SMAS's voids (fine mesh, S1b): -24.6 dB s50, -22.5 into 52.9 ohm: **pass**; both boards have added J701/J801 |
| via transitions | S11 <= -20 dB to 6 GHz, <= -15 dB to 12 GHz | a via is one of several discontinuities a path has | queued |
| series 0402 / 0603 lands | S11 <= -20 dB to 6 GHz (part shorted) | as vias | 0402 -19.9 dB at 6 GHz (accepted), 0603 -10.2 dB (its pad C goes into the filter models); with In1 relief -28.0 / -26.1 dB (information; section 2.4) |
| a 1 k MMCX pick-off on a live line | **approved as revised (coordinator, 08:50):** in the transmit band 10 MHz-1.875 GHz, IL from the 1 k <= 0.35 dB with the MMCX terminated (0.30 open), RL >= 20 dB | the band is what matters; S2-1 binds out of band | as laid (fp_taps): 0.88 dB / 14.7 dB, **fail**. Re-placed, pads on the line (fp_taps_fixed): 0.35 / 22.7 dB terminated, 0.30 / 22.2 dB open: **pass** |

## 4. Vendor part models (datasheets/em_models/, git-ignored)

`datasheets/em_models/MANIFEST.json` lists every file: part, kind, frequency range, reference impedance, source URL
and date. Fetched 2026-11-26 by part number only. The missing ones are on docs/TO_FETCH.md, "Simulation models (S1)".

| part (board refs) | found | range | missing, why |
|---|---|---|---|
| LFCG-360+ / -1200+ / -1800+ | s2p at -55 / +25 / +125 C (`sim/integrated_filters/`) | 10 MHz-15 GHz (360+), -20 GHz | |
| LFCV-1450+ | s2p (`sim/integrated_filters/`) | 1 MHz-9 GHz, 41 points | **stops at 9 GHz** |
| Murata GJM 0402 C0G (25 values) | s2p + SPICE | 100 MHz-20 GHz | |
| Murata GRM 0402 C0G (12 values; 5 NRND with a same-value stand-in) | s2p + SPICE | 100 MHz-8.5 GHz | stops at 8.5 GHz; 300 pF (pod) and 130 pF (ECP5): no data |
| GRM1555C1H103 (10 nF DC blocks), 182 | s2p + SPICE | 1 MHz-6 GHz | **stops at 6 GHz** |
| LQW15AN (17), LQW18AN (14), LQW18CN | s2p + SPICE | 50 MHz-20 GHz | |
| LQH2MCN100K02L, BLM18KG601SN1D | s2p + SPICE | to 3 GHz | |
| PE42540 (U206/U207/U306/U307, ECP5 U1402) | s5p, 4 states, on pSemi's evaluation board | 1 Hz-10 GHz | stops at 10 GHz |
| PE43711 (U204/U304) | | | **behind pSemi's click-through licence** |
| B8666 (row C) | | | RF360 sales (TO_FETCH V1) |
| ETC1-1-13 (T201/T301) | s4p, on MACOM's test board | 4.5 MHz-3 GHz | **stops at 3 GHz** |
| BGA524N6 (GNSS LNAs) | | | myInfineon login |
| SAFFB1G56AC0F0A (GNSS SAWs) | | | Murata serves an empty file |
| ADCLK944 | | | IBIS behind ADI's licence page |
| ADL5904, LTC6957-1 | | | none published / inside LTspice |
| NB7V52M | IBIS of the NB7V33M (same family, CML), marked SURROGATE | | none for the part |
| MC100EP196B (ECP5) | IBIS of the MC100EP196FA | | |
| LMX2572, LMK1D1204 | IBIS 4.1 | | |
| HD3SS3212 (ECP5) | s4p, through path | 300 kHz-20 GHz | no IBIS |
| LFE5UM5G-45F | IBIS 4.2 (sysIO only, generic package) | | **SerDes IBIS-AMI: Lattice login** |
| QTH-020-01-F-D-DP-A | 2005 test-report PDFs (differential IL -3 dB at 9.08 GHz) | to 10 GHz | **no Touchstone (Samtec's form)** |
| MMCX-J-P-H-ST-SM1 | test-report PDFs | | no Touchstone |
| BWSMA-KWE-Z001, BWMMCX-KE | EasyEDA STEP (not the maker's) | | none: the 3D models here stand in |
| DOWO PESD0402V05 ("ESD 0.05pF", C19626254) | data sheet only | | no S-parameters |
| PE4259, ADRF5040 (on neither rev B board) | s2p / s5p | | |

- **Reference planes:** Murata's files are the part alone, de-embedded from its fixture. That is why section 2.4's
  footprint models go round them.
- **Licence:** Murata's terms forbid redistribution, so the files stay git-ignored.
  - Murata's product page shows a one-time "Precautions for use" notice. It was not clicked; the files came through the
    public endpoint the page's own links use.
  - The coordinator is asking Jason whether that is acceptable. If not, delete `datasheets/em_models/Murata_*`.

## 5. State, gaps and what is next

### 5.1 The queue (one openEMS job at a time)

```bash
cd sim/em_lib
nohup ./queue.sh > /dev/null 2>&1 &        # runs logs/queue.txt in order; logs/queue.log; logs/job_<n>.log
echo "$PY launch_sma.py run NAME --preset pod_built --set key=value ..." >> logs/queue.txt   # add a job
touch logs/queue.stop                        # stop after the current job
touch $EM_SCRATCH/<the run's directory>/ABORT    # stop a run cleanly; its port data are written and analysed
PY=~/.local/micromamba/envs/em/bin/python; $PY analyse.py launch vias footprints   # Touchstone, compact models, figures
```

- **PIDs** (S1b): `logs/queue.pid` holds queue.sh's PID (3273723, started 00:29). The current job is the queue's
  child (`ps --ppid $(cat logs/queue.pid)`): `bash -c` execs a plain command, so the child is the python job itself.
  Stop a job by that PID, never by pattern.
- **Reordering:** queue.sh re-reads logs/queue.txt by line number (logs/queue.done counts the lines done). Edit only
  the lines after the running one, and write the file atomically (a temporary file, then mv).
  - footprints_em, via_models and diff_models skip ports already run, so a stopped 4-port job resumes where it was.
- **After every analysis,** copy the results to DroneChirp-ECP5: `data/launch_sma/*.s2p` and `data/touchstone/*` by
  hand (cmp first), and the JSON with `tools/parity_check.py --push`. S2c's tx_path_12g, gnss_chain and
  output_match read from there.
- **The machine:** a load of 37-58 on 32 cores. openEMS got 11-34 MC/s.
  - The launch runs took 11-30 min (sweep) and 20-30 min (fine).
  - A land excitation took 6 min.
  - LFCG: 45 min per excitation (time step 29 fs, from pad features 0.0115 mm apart).

As of 08:45, 2026-11-26 (S1b's hand-off):
- **done and published** (both repos):
  - the launch: 11 runs, section 2.1;
  - the lands: 4 (2.4);
  - the taps as laid and as re-placed (2.2; `fp_taps_fixed` synthetic, from build/placement.json);
  - LFCG (`fp_lfcg.s4p`);
  - the vias: f2in2, _ap, _ap8, _nognd, f2b, b2in2, _ap, _ap8 (2.3);
  - the ECP5 Q2 vias: q2, q2_ap, q2_ap1, q2_abut_ap1 (synthetic: F escape, In2 line, a B.Cu branch to a 100 ohm
    pull-down; the pull-down alone is -14.0 dB / -1.94 dB at 50 ohm, so judge the excess over it).
- **withdrawn:**
  - `fp_lfcv_INVALID_port_in_pad.s4p`: the line ports' planes were inside FL2401's pads. The model is fixed (lumped
    ports at C2407.2 and FL2402.1) and requeued.
  - `via_f2in2allpads_WITHDRAWN.s2p` (renamed by S1c, 12:40): unused-layer via pads were drawn.
- **then queued** (logs/queue.txt lines 38-48), all run by S1c (section 2.4 and 2.5):
  1. (done 08:49: f2in2_ap8g95 -25.2 dB, f2in2_ap8cut -24.8 dB at 5 GHz, against ap8's -24.8; section 2.3)
  2. LFCV (re-built), PE43711, PE42540, BGA and QTH;
  3. the In1-relief lands (`_rel`), which the coordinator decides on after S2d's rerun of the rows.

As of 13:35, 2026-11-26 (S1c's hand-off):
- **The queue is empty and stopped:** 52 of 52 lines done; queue.sh (PID 3273723) was stopped with logs/queue.stop at
  the coordinator's request (13:35). To restart it: `rm logs/queue.stop; nohup ./queue.sh > /dev/null 2>&1 &`, then
  write its PID to logs/queue.pid.
- **Done and published** (both repos, every Touchstone file cmp-identical):
  - fp_lfcv, fp_pe43711, fp_pe42540 (2.4);
  - the four `_rel` lands (2.4);
  - diff_bga, diff_qth, and the coordinator's two QTH clearance cases diff_qth_ap425 and diff_qth_ap600 (2.5);
  - the QTH In4-relief A/B, re-ported: diff_qth_ip and diff_qth_ip_rel (2.5; compact.json diffs.qth_relief_ab).
- **S1c's corrections** (section 2): the lumped ports' polarity, now in em3d.waves (fp_lfcg and fp_taps* re-signed,
  magnitudes unchanged), and the side-by-side lines' coupling beyond the planes.
- **New in compact.json:** checks, port_names, line_planes_mm, pi_fits, offthrow_leak (PE42540) and diffs.
- The pod variants void30_c, key50_c and pinclip_c were dropped. The pod passes as built, and the sweep moved to the
  ECP5 preset.
- **The BGA and QTH models are synthetic approximations** (diff_models.py): the ECP5's ball field and escape built
  to gen/bga.py's numbers, not read off the board, with the package side as 50 ohm lumped ports (no Lattice
  package model). The QTH breakout uses the pod's pad and via dimensions; the connector itself is absent (Samtec's
  model is not public). Their results describe the board's escape, not the connector or the package, and must be
  labelled so wherever they are used.

### 5.2 Still to do

- **As each em3d item lands,** check its first excitation closely (energy decay, ports joined as drycheck found,
  low-band fit), then analyse, copy to DroneChirp-ECP5, and report it against section 3. Specs:
  - vias at or below -20 dB to 6 GHz and -15 dB to 12 GHz;
  - the taps: main-line IL at most 0.3 dB and RL at least 25 dB to 6 GHz, jack open and terminated
    (analyse.taps_eval; the detector tap is by design about 0.8 dB on its own);
  - the chips: Touchstone files only. S2c cascades the vendor models: PE42540 s5p; LFCG and LFCV s2p (LFCV's stops
    at 9 GHz); PE43711 none, it's behind pSemi's licence.
- **Footprints:** done (S1c): the chips' pin compact models are compact.json `pi_fits` (section 2.4).
- **QTH (pod J1 lanes):** no via clearance passes the via spec (2.5). In4 relief passes by only 0.2 dB on the
  estimate, and the port model moves the result by 8 dB, so the connector's own model decides it.
- **PE42540's off rows:** the 4-port leaves out the other rows' throws. If S2-1 needs them, drive their pins (3 more
  excitations) or ask the vendor model's isolation to carry them.
- **Withdrawn files** are marked in their names in both repos: via_f2in2allpads_WITHDRAWN.s2p and
  fp_lfcv_INVALID_port_in_pad.s4p. Neither is in compact.json.
- **MMCX:** the jacks' own launches (BWMMCX-KE, Samtec SMT) are not modelled in 3D; behind 1 k they move the main line
  much less than the 1 k does. Jack open is modelled as an open, and as 0.4 pF, at R140's far pad.
- **The 3D line's Z:** the em3d CPWG port measures 51.4 ohm against the 2D library's 52.7 (mask over the copper left
  out). Touchstone files are at 50 ohm; cascade them with the library's lines.
- **The Murata files** (datasheets/em_models/Murata_*) are not used by any em_lib result. The owner's decision on
  the "Precautions" notice is still open.

## 6. JLC08161H-7628: the ECP5 board on eight layers (P31; simulation agent S4, 2026-11-27)

The ECP5 board moved to JLCPCB's 8-layer template (F | GND | In2 | GND | In4 supplies | In5 | GND | B; stacks.py). The
pod stays on six layers. Everything above is the six-layer library and stands for the pod; the eight-layer results are
the ECP5's own, in their own files (sim/PATH_MODEL.md 11.15 has the tables and the verdicts):

| what | file | made by |
|---|---|---|
| the line library (In2, In5, the inner pairs, the slot-bridge line, F over an In1 relief, full curves to 12 GHz) | `data/lines_lib_JLC08161H-7628.json`; `lines.Library()` on an eight-layer repository merges it with lines.json's F, B and pair entries | `lines.py run --stack JLC08161H-7628` |
| the via transitions (F-In2, F-In5, F-B, In2-In5, B-In5, B-In2; as built, the antipad rule's floor and target as gen lays them, and a 0.6/0.8 sweep) | `data/em3d/JLC08161H-7628/`, `data/touchstone/JLC08161H-7628/via_e8_*.s2p`, `data/compact_JLC08161H-7628.json` "vias" | `via_models.py run e8_...`, `analyse.py vias8` |
| the SMA launches (OUT A/B, GNSS) and the BWMMCX-KE test jacks | `data/launch_sma/JLC08161H-7628/`, `data/compact_JLC08161H-7628.json` "launch_sma" | `launch_sma.py run NAME --preset e8_...`, `analyse.py launch8` |

- **How a model picks its stack:** stacks.name_for() (BOARD_STACK by repository, DRONECHIRP_LAYERS=6/8 on the ECP5);
  a board file's own copper count wherever one is read (`stacks.for_board`, board_geom.cu_of, em3d.Model). The
  six-layer code paths are unchanged: the pod's model XML is byte-identical (PATH_MODEL 11.15.1).
- **In the eight-layer via models** In4 is the supplies' plane: its own net, the GND via passing it in a 0.325 mm
  clearance, so the via's stub couples into the In3-In4 and In4-In5/In6 cavities that no ground via shorts. The
  `i4g` cases put a GND fill there instead (In4 carries GND fills where there's no pour).
