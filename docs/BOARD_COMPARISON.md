# The two boards compared (snapshot 2026-11-25, Prompt 47; refreshed 2026-12-09 by the consistency audit: the pod's column is RC3's, the cost table is of 2026-12-25; the ECP5's column rests on netlist rp17 and, where it says so, on its 6-layer board of 2026-11-26)

Jason: "what is the cost to produce 5 boards with 2 assembled for each of these designs? (Put the price of the Brain-1
separately in parenthesis.) Then estimate weight and all other relevant parameters in a nice comparison table about
what the status of these two boards are so far."

- **The pod:** DroneChirp-TXR rev B release candidate 3 (the board to order), a SYZYGY TXR-2 pod on an Opal Kelly
  Brain-1.
- **The ECP5 board:** DroneChirp-ECP5, one board with an LFE5UM5G-45F; paused until the pod is ready to upload, and
  built only if collaborators prefer it or it ends up significantly better (the owner, 2026-12-01).

This file is shared (docs/PARITY.md) and is a snapshot: redo it at release.

## Cost: 5 bare PCBs, 2 assembled, at JLCPCB

From `mfg/cost_estimate.py --boards 5 --assembled 2` in each repo: the pod's RC3.2 (its mfg/release/COST_ESTIMATE.md, prices of
2026-12-24) and the ECP5's rev A RC1 without the eMMC (prices of 2026-12-25), consigned parts at Digi-Key or Mouser, 35 % duty and
shipping included.

| | the pod | the ECP5 board |
|---|---:|---:|
| bare boards | $45-142 (6 layers, 126 cm2; 80 x 161.5 mm) | $68-210 (8 layers, 188 cm2, via-in-pad; a model: JLCPCB's 8-layer price is still to read) |
| assembly fees | $477 (136 Extended codes, 2,958 SMD pads and 65 through-hole joints a board) | $517 (148 Extended codes, 4,721 SMD pads and 112 through-hole joints a board) |
| parts at JLCPCB | $740 (167 lines) | $934 (197 lines) |
| consigned parts + fee | $188 (4 lines) | $490 (6 lines, the FPGA 3 x $101.75 of it) |
| GNSS shield cans | $8 | $8 |
| duty (35 %) and shipping | $536-584 | $731-795 |
| **total, 5 PCBs with 2 assembled** | **$1,994-2,139** (+ 2 Brain-1s: **$880**) | **$2,746-2,953** |
| per assembled board | $997-1,070 (+ Brain-1 $439.95) | $1,373-1,477 |
| **a working unit, per board** | **about $1,437-1,510 with its Brain-1** | **about $1,370-1,480** |

- **The ECP5 board alone costs more** because:
  - it has 1,401 fitted parts against the pod's 977, and 60 % more pads;
  - the FPGA is its own, about $102, where the pod's is on the Brain-1;
  - duty applies to all of it.
- **As a working unit the two cost about the same.** Leaving the eMMC off (2026-12-25) saves $347 on two assembled ECP5 boards.
- Five assembled: the pod $3,669-3,814 and five Brain-1s $2,200, the ECP5 $5,240-5,446. Twenty: $11,766-12,063 and $8,799 of
  Brain-1s, against $17,322-17,756 (each repo's cost estimate; JLCPCB's stock does not hold all parts for twenty).
- The Brain-1 is $439.95 (Digi-Key Marketplace, 18 in stock, 5 a month) or $449.95 from Opal Kelly.
- **Order notes:** on 2026-11-27 the pod's U412 became an ADS7128IRTER (C2867992) in place of the TLA2528IRTER, which
  had 1 in stock against 4; the two share a package and footprint. RC3's R418 is 16.7 k 0.1 % (C861155). The pod's
  MMCX test jack C3174373 read 11 in stock on 2026-12-09 against the 10 two boards take; two codes of the same Samtec
  jack in other packaging hold 37 more (the pod's docs/TO_FETCH.md S1d).
  Otherwise nothing was short for either board on 2026-11-25. The ECP5 board's LQW18AN20NG00D now uses the pod's
  no-minimum listing C521747; C77124 has a 232-piece minimum.

## Mass (estimates: FR4 1.85 g/cm3, copper by layer fill, parts by footprint class from each netlist)

| | the pod | the ECP5 board |
|---|---:|---:|
| bare PCB | about 47 g (6 layers, 126 cm2; RC2.1's 45 g plus 1.8 g for 6 mm more, by mech/modes.py's mass model) | about 73 g (6 layers, 189 cm2; 8 layers add about 3-4 g) |
| parts | about 34 g, + about 6 g of GNSS cans | about 52 g, + about 6 g of GNSS cans |
| **assembled board** | **about 87 g** | **about 131 g** (the 6-layer estimate of 2026-11-26) |
| the Brain-1 | 60 g (Opal Kelly), + about 5 g of standoffs and screws | - |
| the thermal cover (PETG) | 67.6 g with its foams and caps (RC3's cover, 2026-12-09; the pod's docs/images/rc3/mech/) | 92.3 g (mech/, open guards), + about 20 g of brass standoffs, screws and foam |
| **flying, with the cover** | **about 220 g** | **about 243 g** |

- The largest single items are the five SMA jacks (about 15 g on each board) and, on the ECP5 board, the RJ45 with
  magnetics (about 7 g).
- RG316 cables are about 10 g/m.

## Capability and status

| | the pod (DroneChirp-TXR rev B) | the ECP5 board (DroneChirp-ECP5) |
|---|---|---|
| architecture | two boards: the pod on the Brain-1's Port B (SYZYGY TXR-2) | one board |
| FPGA and CPU | Zynq XC7Z012S-1: one Cortex-A9 with Linux (PetaLinux/PYNQ) | LFE5UM5G-45F-8BG381I (industrial grade): a VexRiscv soft CPU, bare-metal firmware (39 kB) |
| toolchain | Vivado 2024.1 (free for this part) | open: yosys, nextpnr, LiteX |
| line rate | 3.75 Gb/s (GTP) | 5.0 Gb/s (DCU, 312.5 MHz x16) |
| first Nyquist zone | 1.875 GHz | 2.5 GHz |
| filter rows | A-1, B-1, C-7, D-7 (10-1875 MHz), each refitted as laid | the same rows; refit after routing |
| CHORD (row D + LFCV-1450+) | -60 dB aliased into the band, worst line -28 to -31.7 dB | within 0.5-3 dB of the pod; about +0.5 dB a line |
| in-flight self-calibration | none (the Brain-1 has no spare transceiver) | a fifth 1-bit sampler at 5 GS/s on either channel's filtered output (absorptive PE42540), recorded |
| GNSS samplers | 2 lanes | 2 lanes |
| GNSS recording | the Brain-1's microSD (boot card + a recording partition), via a Linux daemon | a hinged microSD (Hirose DM3CS-SF): 5.7 h at the default rate on a 128 GB card; the place for an eMMC, not fitted |
| default recording | L1/E1 window, both antennas, 6.25 MB/s | the same files (docs/RECORDING_FORMAT.md) |
| F9P link | two Qwiic I2C buses (TCA4307), both TIMEPULSEs | the same |
| flight controller | MAVLink on the Cube's TELEM2 (Pixhawk GH-6) | the same (docs/MAVLINK.md) |
| drone harness | 9 connectors: SMA (REF in, 2 RF out, 2 GNSS in), MMCX TRIG OUT, 3 x GH-6 | **identical** (parity check: 0 differences) |
| power input | through the Brain-1: 4.5-18 V (2S-4S only) | 7-26 V (2S-6S) on an XT30, or USB-C on the bench |
| power drawn | pod at most 13.9 W (5 V 1.81 A with 7.5 W of heaters, 3.3 V 1.45 A with 2.48 W; RC3, sim/budget.py) + Brain-1 about 3-4 W: about 18 W maximum | 14.0 W typical, 26.3 W with every load at its maximum and the 9 W heater cap (rp17's loads, build/power_budget.json, 2026-12-09) |
| Ethernet | gigabit (the Brain-1's, Linux) | gigabit (RTL8211, LiteEth; 858 Mbit/s on ECP5-2ADC-2DAC rev A) |
| telemetry | the full TELEMETRY.md set | the same, plus the 0x4100 power block |
| heated zone | set point per campaign (flight air + 55 C, between 25 and 65 C; docs/CAMPAIGN.md); on RC3's planned board the timing gate P2f 4.15 ps worst against 4.6, the level gate Ls 0.0167 dB against 0.030; four BUK98150-55A loops, 9.98 W (7.5 W from 5 V, 2.48 W from 3.3 V) | the same rule; on the frozen 8-layer placement P2f 3.47 ps worst against 4.6, Ls 0.0146 dB against 0.030; four BUK98150-55A loops, a 9 W cap |
| temperature range | the Brain-1 is commercial, 0-70 C | the FPGA is commercial; the rest is mostly industrial |
| size | 80 x 161.5 mm T, 6 layers (JLC06161H-7628), 916 parts (RC3's netlist rc3_9m), on a 115 x 75 mm Brain-1 | 80 x 236 mm, 8 layers (JLC08161H-7628, FR4 TG170, vias in pads filled and capped), 1,411 parts (netlist rp17) |
| **status: schematic** | RC3's netlist rc3_9m frozen (916 parts, 17 DNP); ERC 0 | rp17 (1,411 parts, 16 DNP); ERC 0, pin audit PASS |
| **status: placement** | RC3's placement 9e, 916 parts | frozen on 8 layers: 1,411 parts, 20 transceiver lanes planned |
| **status: routing** | RC3 being routed (2026-12-09): planned rails, lanes and rows, one campaign, then closure by rip-and-rework and the finish (the pod's docs/LAYOUT.md). RC2.1 (80 x 155.5 mm, 824 parts) was the last fully routed board and will not be ordered | paused: the router has not run on the frozen 8-layer placement; hardware/ holds the 6-layer board of 2026-11-26 (1,322 footprints, 101 nets in pieces) |
| **status: release** | RC3's JLCPCB files after its finish and gates; RC2.1's package is in mfg/release/ as history | after routing, the thermal recheck, the cover's redraw and the refit |
| pMCU firmware | RC3 the default build; 21,156 (RC3) and 18,806 (RC2.1) host checks pass; RC3's heater gains derived on its placement 9e and 161.5 mm outline (2026-12-09) | its port passes 15,804 host checks; heater gains from its 6-layer layout of 2026-11-26, re-derived on the frozen placement before release |
| FPGA design | v2 (REF_MON, TRIG OUT); the bitstream rebuilt 2026-12-08 for RC3's S-line pins, timing met (WNS +0.314 ns) | the 12-01 build, seed 3: dp 133.8 MHz, 77 % of LUT4; 51/51 host tests; the recorder will take it to about 86 % |
| recorder | designed (shared format), not built | designed (RECORDER_PLAN.md, 3.5-5.5 days), not built |
| main risks | Brain-1 supply (5 a month); commercial temperature; two boards and a connector in vibration; 18 V input limit | 5 Gb/s at x16 is unproven in the open toolchain (fallbacks: Diamond's values over SCI, a fabric PLL, 3.75 Gb/s); a denser first-of-kind board; more firmware to write. (ECP5-2ADC-2DAC rev A's microSD is off this list since 2026-12-24: its circuit works, its gateware was at fault) |
| availability | Brain-1 18 at Digi-Key Marketplace; consigned parts at Digi-Key | LFE5UM5G-45F: Mouser 135 at $92.50 |
