# DroneChirp-ECP5

**A drone-borne calibration transmitter for radio telescopes, on one board.** A Lattice ECP5-5G FPGA
(LFE5UM5G-45F) plays designed one-bit patterns from its SerDes at 5 Gb/s. Two NB7V52M flip-flops retime every bit on a
5.000 GHz clock (an LMX2572 locked to a GPSDO's 125 MHz), so the FPGA decides only which bit comes next. Each channel
then runs through one of four switched filter rows (10 MHz-1.875 GHz), a stub section, a level monitor, a step
attenuator and a 10 dB pad to an SMA. Two GNSS front ends sample in one bit on the transmit clock's own edges, which
ties each chirp's emission time to GNSS time. A fifth one-bit sampler watches either output in flight. Everything that
sets the signal's level, shape or delay sits in a heater-regulated zone under a printed, foam-lined cover. The board
also carries the FPGA's 32 MB SDRAM, a microSD and a 128 GB eMMC for recording, gigabit Ethernet, and a MAVLink link to
the drone's Cube Orange, and runs from a 2S-6S pack. The first target is CHORD, then CHIME, the low-frequency arrays and
DSA-2000.

It is the sister of [DroneChirp-TXR](https://github.com/gallicchio/DroneChirp-TXR), the same transmitter as a SYZYGY pod
for the Opal Kelly Brain-1; [docs/PARITY.md](docs/PARITY.md) keeps the two in step.

**Status (2026-12-09): paused while the pod's RC3 is finished.** The pod is ordered first.
- The schematic is done: netlist rp18, frozen on 2026-12-18 in build/frozen_hw_rp18 (1,411 parts, 1,118 nets).
  hardware/ holds rp17 until a routed rp18 board is installed.
- The board moved to 8 layers (JLC08161H-7628). Its placement is frozen and its 20 transceiver lanes are planned.
- Routing on the frozen 8-layer placement has not started (the whole-board 8-layer campaigns of 2026-11-27 to 12-01
  stopped when the method changed: [docs/HANDOFF_ROUTING.md](docs/HANDOFF_ROUTING.md) 18.0, 19.9), and nothing is
  manufactured. The routed board in hardware/ is the 6-layer one of 2026-11-26 (1,322 footprints, 101 nets in
  pieces: docs/HANDOFF_AUDIT.md 0.1, O3). Every number below measured on copper is that board's or its planned
  copper's, as each row says, and is redone on the re-routed board.
- **rp18 is frozen** (2026-12-18, build/frozen_hw_rp18). It carries the generator corrections of 2026-12-09:
  REF IN's +6 dBm (J101's value; its silk comes with the board's silk pass), this board's own loop on its
  loop-filter note, and REF_MON's 125 MHz in gateware/dronechirp_ecp5.lpf. hardware/ is still rp17
  ([docs/HANDOFF_ROUTING.md](docs/HANDOFF_ROUTING.md) 19.c lists each change).

Every number below is a simulation or an estimate, and the measured column waits for hardware.

## Why

Experiments after faint, spectrally smooth signals (the 21 cm global signal, reionisation, intensity mapping) need
their beams and bandpasses known to 10^-3 to 10^-4 on 1-20 MHz scales (D. C. Jacobs 2026, arXiv:2605.20518; set
against this design in [docs/research/JACOBS_2026_REQUIREMENTS.md](docs/research/JACOBS_2026_REQUIREMENTS.md)). A drone
flying a known broadband signal over an array can map the beam in the far field. That works only if the signal
radiated in flight is the one measured in the lab, and its emission time is known. Hence:
- a one-bit transmitter retimed outside the FPGA (against an RFSoC DAC:
  [docs/research/RFSOC_VS_ONEBIT.md](docs/research/RFSOC_VS_ONEBIT.md));
- a heated zone for everything that sets the signal;
- GNSS sampled on the transmit clock, which holds the chirp's time against GNSS time below the RTK position error of
  33-67 ps (DroneChirp-TXR's docs/gnss_timing/FRONTEND.md).

**Why a single ECP5 board beside the Brain-1 pod** ([docs/BOARD_COMPARISON.md](docs/BOARD_COMPARISON.md), [PLAN.md](PLAN.md) 1):
- one board with no board-to-board connector in the drone's vibration;
- 5.0 Gb/s against the Brain-1's 3.75 Gb/s, so the first Nyquist zone ends at 2.5 GHz, not 1.875 GHz;
- a spare transceiver for in-flight self-calibration: the fifth sampler records the transmitted output, which the
  Brain-1 has no lane for;
- 7-26 V straight from the pack (2S-6S), against the Brain-1's 4.5-18 V;
- an open toolchain (yosys, nextpnr, LiteX) and its own eMMC.

Against it: 5 Gb/s at x16 is unproven in the open toolchain, the board is denser, and at five boards it costs more.
The pod is ordered first. This board follows only if collaborators prefer it, or if it ends up significantly better.

## The board

![The board in 3D, as placed with its planned RF copper, before routing](docs/images/ecp5/readme/board_iso.png)

*The placed board with its planned RF copper, before routing (KiCad 10 render of the gated planned board of
2026-11-26, build/trials/tap1b: 6 layers, 1,331 parts). The board has since moved to 8 layers and netlist rp17 (1,411
parts), with the same 80 x 236 mm outline; new renders will follow its routing. The digital end (FPGA, SDRAM, eMMC, Ethernet, the drone's
power input) is at the far left. The heated RF zone, with the two GNSS cans and their side SMAs, fills the rest. The
near edge, right, carries the two transmit outputs and the REF IN and PPS IN jacks.*

![top](docs/images/ecp5/readme/board_top.png)
![bottom](docs/images/ecp5/readme/board_bottom.png)

*Top and bottom (the bottom seen from below), the digital end on the left; the same planned board, pre-routing. The
bottom carries the BGA's decoupling under its via-in-pad field, most of the heater resistors (the 2512s) and their pass
transistors, and the feed parts the legs' re-plan put under the flip-flops.*

### The cover

| Assembled | Sections |
|---|---|
| ![cover assembly](docs/images/ecp5/mech/cover_assembly.png) | ![cover sections](docs/images/ecp5/mech/cover_sections.png) |

*Two printed PETG shells close over the whole board. Over the heated zone each is a closed, foam-lined compartment,
which is what the thermal model assumes; elsewhere they are open guards carrying every connector's opening. Ports,
capped in use but drawn open here, reach the zone's nine MMCX test points and the pMCU's Tag-Connect with the cover on. Six M3 brass standoffs carry the
board to the frame ([mech/README.md](mech/README.md)).*

## Specifications

Targets are the approved specs ([docs/SIMULATION_PLAN.md](docs/SIMULATION_PLAN.md) section 5, [PLAN.md](PLAN.md)).
"Simulated" names the tool and where the result is written up. Open items are marked **open**.

| Parameter | Target | Simulated or estimated (tool; where) | Measured |
|---|---|---|---|
| Band and rows | 10 MHz-1.875 GHz; four switched rows a channel: A 10-350 MHz, B 200-1100 MHz, C 650-1875 MHz (GNSS L1 stopped), D 200-1500 MHz | rows designed and refit as laid on the pod's copper (sim/PATH_MODEL.md 9-10); **open:** this board's as-laid refit, after routing | TBD |
| Line rate | 5 Gb/s (312.5 MHz x16 on DCU0; first Nyquist zone 2.5 GHz) | the gateware drives the DCU in raw mode at 5 Gb/s and meets timing (gateware/README.md 4, 11); unproven on hardware, and the open toolchain's x16 setting is the main risk (fallbacks: Diamond's values over SCI, a fabric PLL, 3.75 Gb/s; docs/BOARD_COMPARISON.md) | TBD |
| Output match, S22 at the jack | at or below -20 dB nominal and -17 dB on the worst Monte Carlo board, in every row's band | nominal row C -27.4 dB; worst of 300 boards: A -27.7, B -22.6, C -18.4, D -19.2 dB (sim/output_match.py on the shared output section; sim/PATH_MODEL.md 11.9.2); **open:** on this board's routed copper | TBD |
| The 5 Gb/s stub section (EM) | its stop band under the rows' images, its pass band near the circuit's | openEMS on the planned copper of 2026-11-26 (F over In1: the same 0.2104 mm of 7628 on 8 layers): in band -0.62 dB at 1.875 GHz once the stubs' dielectric loss is in the circuit (the EM's -0.79 dB is its dielectric model); stop band -50 dB floor at 8-9.6 GHz and -30 dB peaks at 9.9 / 10.4 GHz, a bypass under diagnosis (sim/PATH_MODEL.md 11.10.1) | TBD |
| S2-1: images at 3.7-12 GHz | at least 40 dB below the row's mean pass-band level, worst Monte Carlo board | this board's estimate (the pod's rows as a stand-in, this board's EM stub section): worst board 64.3 dB (row C, 3.7-5 GHz), at least 81 dB at 8-12 GHz (sim/tx_path_12g.py; sim/PATH_MODEL.md 11.9.5) | TBD |
| RF launches (SMA) | transmit S11 at or below -20 dB over 10 MHz-1.875 GHz; GNSS at or below -20 dB at 1.16-1.61 GHz | on 8 layers (JLC08161H-7628): OUT A/B -22.2 dB (2.2 dB margin); GNSS -24.1 dB at L5-L1 with the voids through all six inner layers and B, -10.9 dB without them on In4-In6 (openEMS, sim/em_lib/launch_sma.py e8_* presets; sim/PATH_MODEL.md 11.15.3; the 6-layer -22.7 / -24.6 dB were the 2026-11-26 board's) | TBD |
| Fast-signal vias | at or below -20 dB to 6 GHz, -15 dB to 12 GHz | on 8 layers, a 0.45/0.25 mm via with a ground via at 0.95 mm: F-to-In2 at 5 GHz -12.5 dB with no antipads, -27.7 dB with gen's rule8 (every plane not joined, In1 included, holed 0.8 mm, the far reference 0.9; -25.1 dB to 6 GHz); only F-to-B through vias and the 0.6 mm-holed transitions meet -15 dB at 6-12 GHz (openEMS, sim/em_lib/via_models.py e8_*; sim/PATH_MODEL.md 11.15.5) | TBD |
| BGA escape (DCU lanes) | the via spec | Sdd11 -40.7 / -35.2 / -32.6 dB at 1.875 / 3.75 / 5.625 GHz, passing by 12.2 / 13.8 dB; mode conversion -55 dB or less. Synthetic: gen/bga.py's numbers, no package model (openEMS, sim/em_lib/diff_models.py; sim/em_lib/README.md 2.5) | TBD |
| Eyes | balun eye near the ideal; loopback eye at least 150 mV; clock legs over the NB7V52M's 100 mV | re-planned flip-flop legs: balun eye 309 mV against 306 mV ideal, loopback 201 mV over 150 ps (sim/tap_branches.py); with P28's tap switches (option Y): balun eye 296-298 mV in flight, loopback 178-179 mV, the two states' band shapes 0.26-0.29 dB apart (sim/p28_options.py; sim/PATH_MODEL.md 11.11.2); 5 GHz clock legs 6.3-7.7 dB over 100 mV at the minimum corner (sim/clock_paths.py; sim/PATH_MODEL.md 11.12.5). These are the 6-layer planned copper's of 2026-11-26 (the clock legs on tap1b; P28 on the shared legs' model), to redo on the re-routed board. **Open:** the DCU lanes' own eye, after routing | TBD |
| Thermal, in time | P2f (the chirp against the GNSS samples, fold running) drifts at most 4.6 ps lab to flight, worst over the cover's h variants | on the frozen 8-layer placement (T1's pl_t1 heaters, the SMA slot's bridges as moved; plate model): P2f 3.47 ps worst over the cover's h variants; the targets P3 4.80 ps (7.0) and P4 1.22 ps (1.5) met; level: Ls 0.0146 dB against its 0.030 dB gate, the monitor's own drift LM 0.0056 dB against a 0.0043 dB target (missed); the pass devices' Tj 108.6 C steady, 124.3 C in the fault bound (sim/thermal_timing.py, sim/thermal_passdev.py; [docs/THERMAL.md](docs/THERMAL.md) 12, 15) | TBD |
| DC drop | copper drop at most 1 % on precision rails, 3 % elsewhere | the 6-layer interim planned board of 2026-11-26 (build/trials/gate_pw8): +1V2 0.31 %, +2V5_CML 0.35 %, +3V3_PLL 0.61 %, +3V3_RF 0.73 %, +3V3_DLY 0.83 %, +5V 2.14 % pass; VCCA 1.31 % and +2V5_SMP 1.02 % fail; VCCAUXA not yet laid (sim/pi/dc.py; sim/pi/README.md). **Open:** the 8-layer In4 split plane's DC and cavity gate (docs/HANDOFF_ROUTING.md 19.9, step 1), then DC, PDN, jitter and cavities on the routed board | TBD |
| Power | 7-26 V from the drone (2S-6S), or a 3 A USB-C charger on the bench | 14.0 W typical, 26.3 W at every maximum with the heaters at their 9 W cap (sim/power_budget.py on rp17's loads, 2026-12-09; [docs/POWER_BUDGET.md](docs/POWER_BUDGET.md)) | TBD |
| Mass | | assembled board about 131 g (the 6-layer estimate of 2026-11-26, [docs/BOARD_COMPARISON.md](docs/BOARD_COMPARISON.md); 8 layers add about 3-4 g of copper, docs/STACK_8LAYER_PLAN.md 3 item 13); cover 92.3 g printed in PETG, about 112 g with foam, gaskets, standoffs and screws ([mech/README.md](mech/README.md)) | TBD |
| Cost | | about $1,523-1,626 an assembled board, ordering 5 PCBs with 2 assembled at JLCPCB ($3,046-3,253 in all), duty and shipping included: netlist rp17 on 8 layers, the LTC6957-1 DNP, the eMMC from JLCPCB's shelf, prices of 2026-12-09 (`mfg/cost_estimate.py`; build/COST_ESTIMATE.md, which has 1, 2, 5 and 20 boards: $5,908-6,114 for five assembled). The bare boards are a model until JLCPCB's 8-layer price is read | n/a |
| Gateware | the 45F at 5 Gb/s, timing met | met (the 2026-12-01 build, seed 3): datapath 133.8 MHz against 125, sys 70.3 against 62.5, 33,631 LUT4 (77 %), 96 of 108 BRAM; every testbench passes; the host tool 51/51 against a board model (nextpnr-ecp5; [gateware/README.md](gateware/README.md) 11, 19) | TBD |
| Recording | the GNSS baseband, both antennas, 6.25 MB/s by default | microSD (hinged) and a 128 GB eMMC: 5.7 h at the default rate. **Open:** the recorder is designed ([gateware/RECORDER_PLAN.md](gateware/RECORDER_PLAN.md)), not built | TBD |

## Gallery

<table>
<tr><td width="50%"><img src="docs/images/ecp5/readme/closeup_clock_ff.png" alt="clock and retiming corner"></td>
<td><b>The 5 GHz corner, as placed.</b> The LMX2572 (centre) makes 5.000 GHz from the GPSDO's 125 MHz (10 MHz in the
lab). The LTC6957 below it is DNP from netlist rp17: 0 ohm links carry REF IN round it. Above the LMX2572 the ADCLK944 fans the clock out to the two NB7V52M flip-flops and their baluns (upper
left and right) and to the GNSS samplers between them; each channel's PE42540 band switch starts its filter rows.
The LMX2572's channel divider (CHDIV 16) also gives the DCU its 312.5 MHz reference, and an MC100EP196B delay line
(10 ps steps) places the SerDes data in the flip-flops' 200 ps eye; the FPGA sweeps it against a loopback tap. The
layout rules here: a ground via within 1 mm of every fast via, and pairs matched in delay, not length.</td></tr>
<tr><td><img src="docs/images/ecp5/readme/closeup_ff_legs_a.png" alt="flip-flop legs"><br>
<img src="docs/images/ecp5/sim/tap_branches.png" alt="tap branches"></td>
<td><b>The flip-flop legs, re-planned by simulation.</b> Top: flip-flop A (U201) and, below it, its balun T201 (no
3D model yet, so its pads show), with the legs' tap resistors on the lines between them. As first planned, each Q leg's 5.5 mm tree of tap pads was a
quarter wave near 5.2 GHz: the balun eye fell to 187 mV against 310 mV ideal (plot: each branch's reflection against
the -20 dB land spec, left; the leg's transfer, right). The re-plan puts every tap's pad on its line, and the model's
balun eye is 309 mV against 306 mV.</td></tr>
<tr><td><img src="docs/images/ecp5/sim/clock_paths_tap1b.png" alt="5 GHz clock legs"></td>
<td><b>The 5 GHz clock legs, walked on the planned copper</b> (the board is not routed yet, whatever the plot's title
says). Voltage at each receiver's termination and the reflection it sees, for every clock leg, in the typical case. At
the minimum corner (sim/clock_paths.py, not plotted) the samplers and the transmit clock keep 6.3-7.7 dB
over the NB7V52M's 100 mV, a little less than the pod's 8-9 dB at 3.75 GHz.</td></tr>
<tr><td><img src="docs/images/ecp5/readme/sch_bank_a.png" alt="filter bank schematic"></td>
<td><b>One channel's filter bank (schematic).</b> Two PE42540 SP4T switches choose among four rows: LC sections with
Mini-Circuits LTCC filters, and on row C three B8666 SAW diplexers whose GNSS ports are terminated, which stop GNSS
L1 in the transmitted band (row D's patterns notch it instead). The values are refit round the switches, and again as
laid after routing.</td></tr>
<tr><td><img src="docs/images/ecp5/readme/closeup_bank_a.png" alt="channel A on the board"></td>
<td><b>Channel A on the board</b> (the band switches U206 and U207 at the left and centre, the jack at the right
edge). Between the switches, the four rows; after them the 5 Gb/s stub section (the inductors L292-L295 and their
open copper stubs: a low-pass whose zeros fall among the rows' images),
the level detector, the step attenuator, the pad and the 0.15 mm feed that matches the jack.</td></tr>
<tr><td><img src="docs/images/ecp5/sim/section_12g_ecp5_diag.png" alt="stub section EM"></td>
<td><b>The stub section in openEMS against its circuit.</b> In band (left) the EM's extra loss is traced to its
dielectric model, and a circuit with the same assumptions reproduces it within 0.1 dB. In the stop band (right) the
EM's -50 dB floor and -30 dB peaks near 10 GHz are a bypass round the stubs; diagnostic runs (a via fence, no stubs,
ideal inductors) are queued to find it.</td></tr>
<tr><td><img src="docs/images/ecp5/sim/section_path_estimate.png" alt="S2-1 margin"></td>
<td><b>The emission spec, S2-1.</b> Left: the stub section in EM against the pod's channel-A circuit, with the rows'
5 Gb/s images shaded.
Right: each row's out-of-band level, balun to jack, against the 40 dB spec. 40 dB puts each image line at -49 dBc or
lower, under the -47 dBc alias already accepted for CHORD, and 45 dB under FCC 15.209, which covers the
radio-astronomy bands at 4.99-5.0, 6.65-6.675 and 10.6-10.7 GHz.</td></tr>
<tr><td><img src="docs/images/ecp5/bga_escape_south.png" alt="BGA escape plan"><br>
<img src="docs/images/ecp5/sim/em_lib_diff_bga.png" alt="BGA escape EM"></td>
<td><b>The FPGA's escape, and its SerDes lanes in EM.</b> The 381-ball, 0.8 mm package (left) and the eMMC's 153-ball,
0.5 mm package (right) escape by filled, capped vias in their pads, planned ball by ball in gen/bga.py: F.Cu red, In2
green, In3 blue, B.Cu purple (the plan as drawn early on 2026-11-26). A synthetic openEMS model of the DCU lanes'
escape (the board's numbers, no package model) passes the via spec by 12-14 dB, with mode conversion near
-55 dB.</td></tr>
<tr><td><img src="docs/images/ecp5/sim/p28_options.png" alt="P28 options"></td>
<td><b>A loopback tap that changed the band (P28).</b> In flight each flip-flop leg carried its unused loopback line as
an open stub, so the transmitted band's shape depended on a switch state (2.5-2.9 dB apart). Of three fixes,
option Y, a second HD3SS3212 at each flip-flop switching the tap to a 49.9 ohm dummy, brings the states within
0.26-0.29 dB on this board. (The panels show the pod's legs; the model is shared.)</td></tr>
<tr><td><img src="docs/images/ecp5/thermal_layout.png" alt="heated zone"></td>
<td><b>The heated zone (sim/thermal_layout.py).</b> Temperature in still lab air, and the change in prop wash and on a
hot day, with the heater groups and their loop sensors. This is the placement-time snapshot (2026-11-25). With the
cover's own heat transfer the acceptance is now in picoseconds of drift per timing path (docs/THERMAL.md 8). The
heaters have since moved twice (t2 #1 on 2026-11-26, T1's pl_t1 on 2026-12-01; docs/THERMAL.md 10.1, 12), and the
frozen placement passes every timing path.</td></tr>
<tr><td><img src="docs/images/ecp5/readme/closeup_digital.png" alt="digital end"><br>
<img src="docs/images/ecp5/readme/closeup_bga_bottom.png" alt="under the FPGA"></td>
<td><b>The digital end.</b> The LFE5UM5G-45F, its W9825G6KH SDRAM and SPI flash, the eMMC, the RTL8211F Ethernet
PHY and RJ45, the FT2232H for JTAG and serial behind the USB-C (J1201), the microSD (J1501, no 3D model yet, so its
pads show), and the drone's power entry (XT30, the 8 A fuse, LM76005). A VexRiscv
runs the LiteX firmware, and the gateware times every pattern and capture against the PPS inputs
(gateware/README.md 6). Below: the FPGA from underneath, with its decoupling under the ball field.</td></tr>
</table>

## How it was made

Designed by Jason Gallicchio and Claude (Anthropic), with every prompt and response logged in
[CLAUDE_CODE_CHAT.md](CLAUDE_CODE_CHAT.md).
- **The generator.** gen/ writes the schematic, footprints, placement, router and board from Python, forked from
  DroneChirp-TXR and ECP5-2ADC-2DAC. Each step passes gates before the next: ERC, a pin audit of every power pin and
  pair, net and document checks (tools/doc_check.py), placement and planned-copper DRC, and launch and keep-out checks.
- **The gateware.** LiteX, with a VexRiscv, LiteEth and LiteDRAM, built by the open toolchain (yosys, nextpnr-ecp5,
  ecppack).
- **The simulation stack.** Cascaded network models of every path with Monte Carlo over the part tolerances (sim/),
  2D field solves and openEMS 3D models of the lines, launches, vias and regions (sim/em_lib, sim/em_stubs), DC drop,
  PDN and cavity modes (sim/pi), and a heated-zone thermal model (sim/thermal*.py).
- `python3 tools/readme_figures.py` regenerates this page's renders, close-ups and schematic excerpts from the current
  board.

## Details

### Overview

**The drone calibration transmitter on one board: DroneChirp-TXR's circuits (the 5 GHz clock, the retiming flip-flops,
four filter rows a channel, the heater-held zone, the GNSS timing receiver) and an ECP5-5G FPGA with its memory,
Ethernet and USB, powered from the drone.** The second build beside DroneChirp-TXR (the Brain-1 SYZYGY pod); when both
are done they are compared (PLAN.md).

- The ECP5-5G's SerDes (LFE5UM5G-45F-8BG381C, DCU0) play the designed bit patterns at **5 Gb/s**; the pod's NB7V52M
  flip-flops retime every bit on the LMX2572's 5.000 GHz clock.
- An MC100EP196B programmable delay (10 ps steps) sets where the SerDes' data sits in the flip-flops' eye.
- The GNSS samplers' 1-bit streams return on DCU0's receivers; DCU1 takes the fifth sampler (the transmit monitor) and brings
  one more transmit channel to two MMCXs.
- A VexRiscv in LiteX, with Ethernet (RTL8211FI), 32 MB SDRAM and 16 MB flash, runs the board; the pod's STM32G071
  keeps its heaters, PLL, attenuators and telemetry, now as the FPGA's I2C slave.
- 7-26 V from the drone (2S-6S), or a 3 A USB-C charger on the bench.

The specification is [`PLAN.md`](PLAN.md); the conversation is [`CLAUDE_CODE_CHAT.md`](CLAUDE_CODE_CHAT.md); the
rules are [ai-pcb-design](https://github.com/gallicchio/ai-pcb-design), which replaced the
`CLAUDE_PCB.md` cited here (its [LEGACY.md](https://github.com/gallicchio/ai-pcb-design/blob/main/LEGACY.md)
says where each old section went).

### Status (rev A, phase 2: layout)

| Stage | State |
|---|---|
| Fork of DroneChirp-TXR's generator | done: gen/, tools/, mfg/, sim/, mech/, firmware/ (reference); the pod's five sheets carry over |
| Stub section at 5 Gb/s | the coordinator's values (build/stubs_5g.json) in the schematic through gen/stubs5g.py |
| FPGA pin plan ([docs/INTERFACES.md](docs/INTERFACES.md)) | 153 signals in build/fpga_pins.json (Lattice's CSV, checked against Trellis on all 203 I/O balls; avoids the six balls the -25F lacks), gateware/dronechirp_ecp5.lpf |
| Schematic (eleven sheets, 1,400 parts, 1,100 nets) | **ERC 0** (KiCad 10.0.7, every severity); 0 touches, net problems and overlaps on every sheet; netlist in hardware/checks/. Phase 2 additions: XT30, LM76005, the heaters' own mux, the telemetry sheet (docs/TELEMETRY.md), row D-7, P28's tap switches, the 8 A input fuse |
| Pin audit (`tools/pin_audit.py`) | **PASS**: every power pin of every IC by voltage (the ECP5's from DS FPGA-DS-02012 Table 3.2), every pair by polarity (USB D+/D-, the SerDes lanes, REFCLKs, P2C_CLK, the MDI pairs, the delay chip, the TX2 MMCX pair) |
| Parts ([docs/research/ECP5_PARTS.md](docs/research/ECP5_PARTS.md)) | every new part with its stock, price and reason; consigned: the ECP5 and the pod's five lines |
| Power budget ([docs/POWER_BUDGET.md](docs/POWER_BUDGET.md)) | generated by sim/power_budget.py: 14.0 W typical, 26.3 W at every maximum from the drone (rp17's loads, the ADL5904s at their operating inputs, 2026-12-09; 14.7 and 27.0 W before) |
| Placement, BGA escape ([docs/LAYOUT.md](docs/LAYOUT.md)) | **paused:** 8 layers (JLC08161H-7628); placement frozen (hardware/placement.json, 1,411 parts, netlist rp17), 20 planned lanes laid; the supply-plane plan is at its gate; the router has not run |
| Thermal ([docs/THERMAL.md](docs/THERMAL.md)) | **passes on the frozen placement** (2026-12-01): every timing path and the level gate (P2f 3.47 ps worst against 4.6 ps; the specifications above), with the BUK98150-55A/CUF pass devices and the heaters' supply cut on THERM_N (U1311's OV pins, rp16). The set point is chosen per campaign from the flight air (flight air + 55 C, held between 25 and 65 C; 65 C by default); [docs/CAMPAIGN.md](docs/CAMPAIGN.md) has the rule, where and in what air to calibrate, the wait before a map, hot-day ground handling and what to log |
| Routing, DRC, as-laid rows, release | **paused** until the pod's RC3 is ready to upload; the state at the pause and the steps to resume are in [docs/HANDOFF_ROUTING.md](docs/HANDOFF_ROUTING.md) (section 19.9) |
| Gateware (LiteX) | 45F at 5 Gb/s meets timing (the 2026-12-01 build, seed 3); every testbench passes; [gateware/README.md](gateware/README.md) |
| pMCU firmware | the pod's port passes its host checks (15,804, 0 failures, rebuilt 2026-12-09); its heater gains come from the 6-layer layout of 2026-11-26 (pl_tap4) and are re-derived on the frozen placement before release; docs/INTERFACES.md 3 lists what the board changes |

### Building

    python3 gen/fpga.py          # the pin plan: build/fpga_pins.json
    python3 gen/lpf.py           # gateware/dronechirp_ecp5.lpf
    python3 gen/library.py       # hardware/lib: every symbol, footprint and 3D model
    python3 gen/schematic.py     # hardware/*.kicad_sch
    python3 gen/project.py       # hardware/DroneChirp-ECP5.kicad_pro and the design rules
    python3 tools/sch_check.py   # ERC and the netlist (hardware/checks/)
    python3 tools/pin_audit.py tools/pin_audit_config.py   # every power pin's voltage, every pair's polarity
    python3 sim/power_budget.py  # docs/POWER_BUDGET.md
    python3 tools/pin_doc.py     # the pin map in docs/INTERFACES.md

`python3 build.py` runs them in that order and stops at the first failure.

    python3 tools/readme_figures.py   # this README's renders, close-ups and schematic excerpts (docs/images/ecp5/readme/)

### Licence

Hardware (KiCad design, manufacturing files, the cover and foam, drawings and renders): CERN-OHL-P-2.0, full text
in [LICENSE-HARDWARE.txt](LICENSE-HARDWARE.txt). Software (generator, simulations, checks, firmware, gateware) and the
documentation text: MIT. See [LICENSE](LICENSE).

---

Questions, ideas or collaboration: Jason Gallicchio, jason@hmc.edu
