# Keeping the two boards in step (started 2026-11-25, Prompt 44)

Jason: "In general, there needs to be a good plan to keep these two boards in sync until I give up on one."

The two boards:
- **the pod:** ~/pcbs/DroneChirp-TXR, a SYZYGY TXR-2 pod on the Brain-1;
- **the ECP5 board:** ~/pcbs/DroneChirp-ECP5, one board, forked from the pod on 2026-11-25.

They do the same job on the same drone, so they share:
- the filter rows;
- the telemetry and recording;
- every cable to the drone;
- the data files.

They differ where the hardware forces it: the FPGA, the line rate, the power entry and the generator code. This file is
identical in both repos.

## 1. The rules

1. **Every change that applies to both boards is a parity item** (§3), with an id. Every message to an agent about it
   cites the id, and goes to both boards' agents in the same turn.
2. **Each file is shared, forked or ignored** (tools/parity_manifest.json).
   - A **shared** file is byte-identical in both repos. Edit it in one, then copy it with
     `tools/parity_check.py --push PATH`. Before pushing, `--diff PATH` must show nothing you'd lose from the other copy.
   - A **forked** file may differ, and its rule says why. A new file in a shared directory is shared by default.
3. **External interfaces are identical:**
   - every drone-facing connector (part and pin functions);
   - the recording files;
   - the MAVLink dialect;
   - the pMCU's shared register block (0x4200);
   - the host tools' commands.
   - Each board writes build/harness.json (§4), and the check compares them.
   - The one allowed difference is the power entry: XT30 on the ECP5 board; on the pod, the Brain-1's supply.
4. **Shared logic, per-board configuration.** Where code must differ only in numbers or pins, split it into a shared
   module and a per-board config, as sensors.c/sensors_config.h and pin_audit.py/pin_audit_config.py are. Don't copy
   and edit.
5. **`tools/parity_check.py` is a release gate for both boards,** next to DRC, ERC, net_check and doc_check. It must
   PASS with no unclassified files before either board is released.
6. **Fixes travel:** a bug found in shared code is fixed in both repos. A bug found in forked code is checked for in the
   other board.
7. **When Jason gives up on one board,** its repo is frozen, and this file says which board and when.

## 2. Who owns what

- **The coordinator (the main session):**
  - this file, the manifest, TELEMETRY.md, HARNESS.md, the parity item list;
  - the sim/ filter and pattern design (edited in DroneChirp-TXR, pushed to DroneChirp-ECP5).
- **Each board's agent:**
  - its board's docs/parity_status.json and build/harness.json;
  - its forked files.
  - It never edits a shared file without saying so in its report, so the coordinator can push it.
- **The gateware agent:** RECORDING_FORMAT.md and MAVLINK.md (shared specifications), and both gateware trees.

## 3. Parity items

Status per board is in each repo's docs/parity_status.json: done, wip, todo or n/a (with the reason).
`tools/parity_check.py` lists the items whose status differs.

| id | item | where it's specified |
|---|---|---|
| P1 | REF_MON: the reference counted against PPS | TELEMETRY.md 1 |
| P2 | LMX2572 Vtune on the slow ADC | TELEMETRY.md 2 |
| P3 | the 8-channel slow I2C ADC | TELEMETRY.md 3 |
| P4 | two more RF detectors (reference, bit clock) | TELEMETRY.md 4 |
| P5 | the extra TMP1075s | TELEMETRY.md 5 |
| P6 | BME688 environment sensor | TELEMETRY.md 6 |
| P7 | LSM6DSO IMU | TELEMETRY.md 7 |
| P8 | TRIG OUT on an MMCX | TELEMETRY.md 8 |
| P9 | RF and clock test points | TELEMETRY.md 9 |
| P10 | the fast 1-bit monitor of the transmitted signal (ECP5 only: the Brain-1 has no spare transceiver) | TELEMETRY.md 10 |
| P11 | GNSS baseband storage (ECP5: microSD, and the place for an eMMC, not fitted; pod: the Brain-1's microSD) | TELEMETRY.md 11, STORAGE_AND_F9P_LINK.md 2 |
| P12 | two F9P I2C links (JST-GH 6, TCA4307) and both TIMEPULSEs | TELEMETRY.md 12, STORAGE_AND_F9P_LINK.md 3 |
| P13 | the Cube Orange TELEM2 port (Pixhawk 6-pin) | TELEMETRY.md 13 |
| P14 | rows A-1, B-1, C-7, D-7, each refitted as laid on its own board | sim/integrated_filters/chains.py, tools/make_rows_revb.py |
| P15 | the patterns: one generator, each board's line rate | sim/pattern_gen.py, sim/pattern_inst*.py |
| P16 | sensors.c and the pMCU's 0x4200 register block | firmware/src/sensors.c |
| P17 | heater control and the source-dependent power limits | firmware heater.c (forked) |
| P18 | the GNSS recorder: L1/E1 window by default, B1I option, the same files | RECORDING_FORMAT.md |
| P19 | the F9P I2C reader: RAM-layer I2C keys only, MON-COMMS logged, re-applied on silence | STORAGE_AND_F9P_LINK.md 3 |
| P20 | the MAVLink endpoint on TELEM2: logging, commands, status | MAVLINK.md |
| P21 | one host tool for both boards (status, pattern, record, download) | gateware/ host tools |
| P22 | the drone harness: identical connectors and pinouts | HARNESS.md, build/harness.json |
| P23 | **no transmission without an explicit command** (Jason, Prompt 46): nothing radiates at power-up; the eye scan and any pattern start only on command (MAVLink, UDP or the bench tool) | gateware, firmware; MAVLINK.md |
| P24 | Ethernet: DHCP first, then a fixed fallback after about 10 s (ECP5 board 192.168.10.50, Brain-1 192.168.10.51), settable and saved in flash (Jason, Prompt 46) | gateware/firmware (ECP5), the Brain-1's Linux network config |
| P25 | power routing to SIMULATION_PLAN.md §5's DC specs: ISNS_* in the power class, wide feeds to the zone, the 5 V entry as a pour with 3+ vias per layer change, and remote sense on the precision LDOs where the TPS7A94 allows | docs/SIMULATION_PLAN.md §5, sim/pi/ |
| P26 | high-frequency decoupling: each CML/LVPECL/PLL supply pin's 100 pF and 100 nF within 1 mm, 1 uF per flip-flop pair; stitching vias against ground-cavity modes near the clocks | docs/SIMULATION_PLAN.md §5, sim/pi/ |
| P27 | the flip-flop Q/Q-bar legs: every tap's and choke's pad on the line or on its own short arm, no open tree and no router-laid branch; legs matched in delay (found 2026-11-26 by S2d's tap_branches.py: a 5.5 mm tree resonates near 5.2 GHz on both boards) | sim/tap_branches.py, DroneChirp-ECP5 docs/HANDOFF_ROUTING.md 10.8-10.9 |
| P28 | the loopback mux state (RX_SEL) changes the transmit band's shape (up to 2.3 dB) and level (1.6-1.8 dB), since a deselected loop line is an open stub on the flip-flop's Q node: calibrate in the flight state, log RX_SEL in telemetry and in each recording's header, and shorten the tap-to-mux lines if the re-plan allows (S2d, 2026-11-26). **Decided 2026-11-26 (coordinator, under Jason's Prompt 53): option Y**, a second HD3SS3212 at each flip-flop, on the same RX_SEL, switching the loopback tap between the loop line and a 49.9 ohm-per-leg dummy, so both states load the Q node alike (state difference 0.26-0.39 dB against 2.3-2.9 dB today; sim/p28_options.py). The dummy sits on the port that pairs with the main mux's sampler port at the same RX_SEL level | sim/PATH_MODEL.md 10.4, RECORDING_FORMAT.md, TELEMETRY.md |
| P29 | GNSS keep-out for fast lines: no transceiver lane, flip-flop leg, loopback or clock line within 3 mm of a GNSS input line (jack to LNA) on an outer layer, or within 5 mm of a GNSS jack's centre; crossings only on an inner layer under solid In1, at 60 deg or more, with their vias outside the GNSS can and 5 mm or more from the jack; fast pairs routed as coupled pairs (found 2026-11-26: the pod's TX0 lane passes 1.41 mm from J701, 48 dB isolation at L1 against FRONTEND 3.3's 59 dB) | docs/SIMULATION_PLAN.md 5, tools/launch_check.py --gnss-keepout |
| P30 | GNSS front-end self-isolation: the chain's output-to-input isolation (sampler D into the first SAW's input) at least 85-95 dB over L1 (FRONTEND 2.7; 73 dB of gain). S2g's p9 found about 74 dB on the pod's RC1 copper, likely through In2 legs under the cans' walls. **Decided 2026-11-26 (S2g's walled runs): the chain's input and output run on F.Cu inside the cans and cross a can wall only through a short inner-layer tunnel (via to via about 1.6 mm, a GND via each side); any longer inner-layer leg of the chain is fenced In1-In3 with GND vias at 1 mm or less; unfenced inner legs of input and output at least 15 mm apart.** Measured: today's copper 73.7 dB; F.Cu ends with tunnels 101.5 dB (passes 95); fences alone 94.0 dB | docs/FRONTEND.md 2.7, sim/em_region/strip_iso.py p9 |
| P31 | Each board's stack-up (owner, 2026-11-27: the ECP5 goes to 8 layers). The pod stays on JLC's 6-layer stack. **The ECP5 moves to JLC08161H-7628** (F \| GND \| sig \| GND \| supplies \| sig \| GND \| B), with the same 0.2104 mm 7628 under F/B, so outer-layer geometries carry over. Shared sim code takes per-board stack configs (sim/em_lib/stacks.py BOARD_STACK); the pod's outputs must stay byte-identical. Rule texts that name layers (P26, P29, P30, the cavity spec) are read per board. | docs/STACK_8LAYER_PLAN.md (ECP5); ECP5 HANDOFF_ROUTING §16 |
| X1 | tools/doc_check.py and tools/net_check.py: split into shared checkers plus per-board configs | parity_manifest.json |
| X2 | firmware: move the modules both boards run (heater, monitor, telemetry, regs) to shared files plus per-board configs | firmware/CHANGES-ecp5.md |
| X3 | sim/as_laid_fit.py and sim/as_laid_rows.py: shared, run on each board's copper | P14 |

| X4 | the ECP5 board's forked files (gen/*, firmware/*): port the fixes the pod made in its copies after the fork (e.g. parts.LCSC_ALT, found missing 2026-11-25); review once before each board's release | parity_check.py --diff on each forked file |

Add items here as they arise: the next number, one line, and where it's specified.

## 4. build/harness.json

Each board's generator writes it from its own netlist. The keys are function names, not reference designators:

```json
{"connectors": {
  "F9P_A":  {"refdes": "J901", "part": "SM06B-GHS-TB",
             "pins": {"1": "QWIIC_3V3_SENSE", "2": "SDA", "3": "SCL", "4": "GND", "5": "TIMEPULSE", "6": "GND"}},
  "TELEM":  {"refdes": "J1502", "part": "SM06B-GHS-TB",
             "pins": {"1": "NC", "2": "RX", "3": "TX", "4": "RTS", "5": "CTS", "6": "GND"}}
}}
```

- The pin functions are named from our board's side.
- The connectors compared are listed in parity_manifest.json's "harness_connectors": F9P_A, F9P_B, TELEM, TRIG_OUT,
  REF_IN, RF_OUT_A, RF_OUT_B, GNSS_IN_0, GNSS_IN_1.
