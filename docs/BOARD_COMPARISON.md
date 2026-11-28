# The two boards compared (snapshot 2026-11-25, Prompt 47; masses updated 2026-11-26; the pod's column refreshed 2026-11-27 for its release candidate 2)

Jason: "what is the cost to produce 5 boards with 2 assembled for each of these designs? (Put the price of the Brain-1
separately in parenthesis.) Then estimate weight and all other relevant parameters in a nice comparison table about
what the status of these two boards are so far."

- **The pod:** DroneChirp-TXR rev B, a SYZYGY TXR-2 pod on an Opal Kelly Brain-1.
- **The ECP5 board:** DroneChirp-ECP5, one board with an LFE5UM5G-45F.

This file is shared (docs/PARITY.md) and is a snapshot: redo it at release.

## Cost: 5 bare PCBs, 2 assembled, at JLCPCB

From `mfg/cost_estimate.py --boards 5 --assembled 2` in each repo: today's netlists, JLCPCB's live prices, consigned
parts at Digi-Key or Mouser, 35 % duty and shipping included.

| | the pod | the ECP5 board |
|---|---:|---:|
| bare boards | $43-139 (6 layers since 2026-11-25, 121 cm2; the ECP5 board's 6-layer model) | $68-210 (6 layers, 189 cm2, via-in-pad; its own model since the fix) |
| assembly fees | $408 (110 Extended codes, 2,596 pads a board; RC2, 2026-11-27) | $506 (143 Extended codes, 4,584 pads a board) |
| parts at JLCPCB | $464 (139 lines; R418's 17.2 k 0.1 % not yet priced: its LCSC number is unconfirmed) | $622 (193 lines) |
| consigned parts + fee | $421 (5 lines) | $1,031 (7 lines: the FPGA 3 x $92.50, the eMMC 3 x $88.13, 5 NB7V52M and 5 PE42540 a board) |
| GNSS shield cans | $10 | $8 |
| duty (35 %) and shipping | $497-545 | $811-863 |
| **total, 5 PCBs with 2 assembled** | **$1,844-1,989** (+ 2 Brain-1s: **$880**) | **$3,031-3,237** |
| per assembled board | $922-994 (+ Brain-1 $439.95) | $1,516-1,618 |
| **a working unit, per board** | **about $1,360-1,435 with its Brain-1** | **about $1,520-1,620** |

- **The ECP5 board costs more at this quantity** because:
  - it has 65 % more parts and 84 % more pads;
  - it consigns more: the FPGA, the eMMC, a fifth NB7V52M and a fifth PE42540 a board;
  - duty applies to all of it.
- **Leaving the eMMC unfitted saves about $120 a board** with duty. At 50+ boards the setup fees spread out and the gap
  narrows.
- The Brain-1 is $439.95 (Digi-Key Marketplace, 18 in stock, 5 a month) or $449.95 from Opal Kelly.
- **Order notes:** on 2026-11-27 the pod's U412 became an ADS7128IRTER (C2867992; 615 at JLCPCB that day, to be
  confirmed in a cart) in place of the TLA2528IRTER, which had 1 in stock against 4. The two share a package and
  footprint. The pod's R418 (17.2 k 0.1 %) has no confirmed LCSC number (docs/TO_FETCH.md S1b). Both head the pod's
  release notes.
  Otherwise nothing was short for either board on 2026-11-25. The ECP5 board's LQW18AN20NG00D now uses the pod's
  no-minimum listing C521747; C77124 has a 232-piece minimum.

## Mass (estimates: FR4 1.85 g/cm3, copper by layer fill, parts by footprint class from each netlist)

| | the pod | the ECP5 board |
|---|---:|---:|
| bare PCB | about 45 g (6 layers, 120 cm2: In3 and In4 add about 2.4 g) | about 73 g (6 layers, 189 cm2) |
| parts | about 34 g, + about 6 g of GNSS cans | about 52 g, + about 6 g of GNSS cans |
| **assembled board** | **about 85 g** | **about 131 g** |
| the Brain-1 | 60 g (Opal Kelly), + about 5 g of standoffs and screws | - |
| the thermal cover (PETG) | 60.5 g round eight (mech/), + about 2.5 g of foam (9 mm roof foam adopted 2026-11-26) | 92.3 g (mech/, open guards), + about 20 g of brass standoffs, screws and foam |
| **flying, with the cover** | **about 213 g** | **about 243 g** |

- The largest single items are the five SMA jacks (about 15 g on each board) and, on the ECP5 board, the RJ45 with
  magnetics (about 7 g).
- RG316 cables are about 10 g/m.

## Capability and status

| | the pod (DroneChirp-TXR rev B) | the ECP5 board (DroneChirp-ECP5) |
|---|---|---|
| architecture | two boards: the pod on the Brain-1's Port B (SYZYGY TXR-2) | one board |
| FPGA and CPU | Zynq XC7Z012S-1: one Cortex-A9 with Linux (PetaLinux/PYNQ) | LFE5UM5G-45F-8BG381C: a VexRiscv soft CPU, bare-metal firmware (28 kB) |
| toolchain | Vivado 2024.1 (free for this part) | open: yosys, nextpnr, LiteX |
| line rate | 3.75 Gb/s (GTP) | 5.0 Gb/s (DCU, 312.5 MHz x16) |
| first Nyquist zone | 1.875 GHz | 2.5 GHz |
| filter rows | A-1, B-1, C-7, D-7 (10-1875 MHz), each refitted as laid | the same rows; refit after routing |
| CHORD (row D + LFCV-1450+) | -60 dB aliased into the band, worst line -28 to -31.7 dB | within 0.5-3 dB of the pod; about +0.5 dB a line |
| in-flight self-calibration | none (the Brain-1 has no spare transceiver) | a fifth 1-bit sampler at 5 GS/s on either channel's filtered output (absorptive PE42540), recorded |
| GNSS samplers | 2 lanes | 2 lanes |
| GNSS recording | the Brain-1's microSD (boot card + a recording partition), via a Linux daemon | a hinged microSD (Hirose DM3CS-SF) **and** a 128 GB eMMC (5.7 h at the default rate) |
| default recording | L1/E1 window, both antennas, 6.25 MB/s | the same files (docs/RECORDING_FORMAT.md) |
| F9P link | two Qwiic I2C buses (TCA4307), both TIMEPULSEs | the same |
| flight controller | MAVLink on the Cube's TELEM2 (Pixhawk GH-6) | the same (docs/MAVLINK.md) |
| drone harness | 9 connectors: SMA (REF in, 2 RF out, 2 GNSS in), MMCX TRIG OUT, 3 x GH-6 | **identical** (parity check: 0 differences) |
| power input | through the Brain-1: 4.5-18 V (2S-4S only) | 7-26 V (2S-6S) on an XT30, or USB-C on the bench |
| power drawn | pod at most 11.6 W (5 V 1.84 A with 7.5 W of heaters, 3.3 V 0.72 A) + Brain-1 about 3-4 W: about 17 W maximum | 14.6 W typical, 24.8 W maximum (every load at maximum) |
| Ethernet | gigabit (the Brain-1's, Linux) | gigabit (RTL8211, LiteEth; 858 Mbit/s on ECP5-2ADC-2DAC rev A) |
| telemetry | the full TELEMETRY.md set | the same, plus the 0x4100 power block |
| heated zone | 65 C; worst lab-to-flight swing **1.40 C** on six layers (target ±1.6; four layers 1.52); hottest part 80.5 C; the timing gate P2f 3.42 ps worst against 4.6 on RC2's copper as laid (its slot bridges' measured copper) | 65 C; the pod's heater layout gives 3.62 C; **layout search running**; hottest part 84.3 C |
| temperature range | the Brain-1 is commercial, 0-70 C | the FPGA is commercial; the rest is mostly industrial |
| size | 80 x 155.5 mm T, 6 layers (JLC06161H-7628, the ECP5 board's stack), 824 parts (RC2), on a 115 x 75 mm Brain-1 | 80 x 236 mm, 6 layers (via-in-pad), 1,331 parts |
| **status: schematic** | done; ERC 0, pin audit PASS, net_check 0 | done; ERC 0, pin audit PASS (167 signals) |
| **status: placement** | done: 824 parts (RC2), 0 overlaps | done: 1,331 parts, 0 overlaps; BGA escape 163 balls, 0 failures |
| **status: routing** | RC2.1 routed and frozen (2026-11-27: RC2 plus collector pours under the heater transistors; six layers, JLC06161H-7628; rebuildable from gen/ by docs/LAYOUT.md's recipe): DRC 0 violations / 0 unconnected / 0 parity, pair skew 27 of 27, 0 GNSS keep-out violations; P29, P30 and both banks' leak pass in openEMS on its copper (lane 1's rerun on RC2.1); the heater transistors' Tj within 125 C but Q501's 5.5 V hot-day bound (137 C, accepted until RC3) | starting (router helper, first seed) |
| **status: release** | RC2.1 awaits Jason's review; its JLCPCB files wait on the release's parity gate (the files shared with this board); before an order, R418's LCSC number and U412's stock in a JLC cart (mfg/release_blockers.md) | after routing, thermal search, cover redraw, refit |
| pMCU firmware | 16,241 host checks pass; heater gains current | its port passes (10,561+ checks); heater gains wait for its thermal layout |
| FPGA design | v2 (REF_MON, TRIG OUT) applied, 4 testbenches pass; Vivado timing met (4,110 LUTs) | 45F meets timing on 8/8 seeds at 76 % of LUTs; 36/36 host tests; the recorder will take it to about 86 % |
| recorder | designed (shared format), not built | designed (RECORDER_PLAN.md, 3.5-5.5 days), not built |
| main risks | Brain-1 supply (5 a month); commercial temperature; two boards and a connector in vibration; 18 V input limit | 5 Gb/s at x16 is unproven in the open toolchain (fallbacks: Diamond's values over SCI, a fabric PLL, 3.75 Gb/s); a denser first-of-kind board; more firmware to write; rev A's unexplained microSD failure (eMMC as backup) |
| availability | Brain-1 18 at Digi-Key Marketplace; consigned parts at Digi-Key | LFE5UM5G-45F: Mouser 135 at $92.50; eMMC consigned |
