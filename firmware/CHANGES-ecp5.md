# Firmware changes for DroneChirp-ECP5 (firmware 1.0)

Forked from DroneChirp-TXR's pod firmware (rev B, 0.2) on 2026-11-25. The board is one board, no SYZYGY: the
STM32G071's I2C goes to the ECP5, which is the master. The hardware is `PLAN.md` (sections 1, 3, 5 and 7),
`docs/INTERFACES.md` sections 3, 4 and 6 and the netlist (`hardware/checks/netlist.net`, U407). The pod's contract is
`docs/INTERFACES_POD.md`, and everything it says still holds unless this file says otherwise. The register additions
are in `docs/INTERFACES.md` 3.1, where the gateware reads them.

The coordinator's LMX2572 plan (5.000 GHz, RFoutB = CHDIV 16; `tools/lmx2572_regs.py`, `test/board_freq.h`, the
RFoutB model in `test/sim.c`) was already in the fork and is unchanged.

## 1. The host's I2C: a fixed address, no DNA

- **A fixed 7-bit address, 0x31** (`HOST_I2C_ADDR`, config.h), enabled in `app_init()`.
  - **Why:** R_GA is gone (PA0 reads CC1 now), and 0x31 is what the pod's R_GA gave on the Brain-1's Port B, so the
    gateware (`gateware/firmware/config.c`) and dctx.py keep their number.
  - The slave answers from the first main-loop pass. The pod waited for three agreeing R_GA scans.
- **The pins stay PB6/PB7** (pins 45/46, I2C1 AF6).
  - The brief and `docs/INTERFACES.md` 3 said "PB8/PB9". The netlist has PMCU_SCL/PMCU_SDA on U407 pins 45/46, which
    are PB6/PB7; PB8 (47) is PLL_SYSREFREQ and PB9 (48) REFBUF_SEL, as on the pod.
  - PB6/PB7 are also the STM32's I2C bootloader pins, so the FPGA can reflash the pMCU (BOOT_KEY).
  - `docs/INTERFACES.md` 3 is corrected. `gen/sch_control.py`'s two schematic notes ("PB8/PB9") belong to the board
    agent and still need the same fix.
- **The protocol is unchanged:**
  - two-byte sub-addresses, high byte first;
  - the pointer survives a STOP and a repeated START;
  - every byte is acknowledged;
  - a read's first 32 bytes are a snapshot.
- **The DNA is gone:**
  - `src/dna.c`, `src/dna.h`, `src/rga.c`, `src/rga.h`, `src/gen/dna_image.h`, `tools/make_dna.py`,
    `tools/pod_dna.json` and `tools/stubs/` are deleted, and `make gen` and `make check-gen` no longer run make_dna;
  - sub-addresses 0x0000-0x0005 (the DNA firmware registers) and 0x8000-0x8FFF (the image) read 0xFF and ignore
    writes, like any other address outside the registers;
  - `crc16_ccitt()`, which the CAL block uses, moved to `src/regs.c`.
- **The register file grew to 0x4000-0x41FF** (`REGS_SIZE` 0x200; offsets are `uint16_t` throughout):
  - the pod's map stays at 0x000-0x0FF, CAL at 0x80 included;
  - this board's block is at 0x100-0x1FF, read-only (3.1 of INTERFACES.md). Bytes written there count in BAD_WRITES.
- **Renamed:** `szg_slave` to `host_slave`, `szg_i2c_isr` to `host_i2c_isr`, `hw_szg_slave_enable()` to
  `hw_host_slave_enable()`. The SYZYGY names would mislead on a board without SYZYGY.
- **Identity:**
  - ID stays "DCHR", so the gateware's probe still matches;
  - VERSION is **1.0** (0x0100). 1.x is this board's firmware; the pod's is 0.x.

## 2. VIO is gone

- **No VIO gating.** `+3V3` (the pMCU's own rail) is up before the pMCU runs, and the ALERT_N pull-up is on it.
  - **REFBUF_SEL / IN_SEL:** driven as soon as the PLL is ready, if CONTROL[2] allows it. The pod waited for 100 ms
    of VIO good as well.
  - **The flip-flops' enable (FF_EN_A/B):** CONTROL[0], lock, no over-temperature and the end of warm-up, as before;
    VIO was the fifth condition and is gone.
  - **ALERT_N:** pulled whenever the latch holds an enabled event. The pod released it while VIO was off.
- **STATUS[2]** (VIO good) is reserved and reads 0.
- **RAIL[5]** (VIO, 0x3E) is reserved and reads 0.
- **PA1** (the pod's VIO_MON) reads MON_CC2.
- **CONTROL[2]** keeps its place and default: 1 = REFCLK runs once the PLL is ready, 0 = held off.
- **Deleted:** the VIO window, the DNA's VIO range, `VIO_GOOD_HOLD_MS`, `VIO_BAD_SCANS` and `app_view()->vio_good`.

## 3. USB-C bench power (the coordinator's decision)

### 3.1 The CC lines

MON_CC1 and MON_CC2 (PA0/PA1, ADC IN0/IN1) see CC1 and CC2 through 10 k, with the board's 5.1 k Rd on each line
(`gen/sch_usb.py`). The ADC reads them in volts, not ratiometrically, every scan (about 5 ms). The higher of the two
is the line the cable uses. Its voltage gives the source's advertisement (`cc_classify()`, `src/app.c`):

| Volts | Class (USB_CC[1:0]) |
|---|---|
| below 0.20 | 0, nothing attached |
| 0.20-0.66 | 1, default USB (500/900 mA) |
| 0.66-1.23 | 2, 1.5 A |
| 1.23 and above | 3, 3.0 A |

- **Debounce:** a new class must read the same on four scans in a row (`CC_STABLE_SCANS`, about 20 ms).
  - That is the Type-C tPDDebounce (10-20 ms).
  - It also rides out a USB PD message on CC, which a PD source sends at attach; this sink ignores PD.
- **A class that drops on USB-only power** cuts the heaters at once, without waiting for the telemetry cycle. The
  test measures 15 ms from the change to zero heater power; a Type-C sink has 60 ms (tSinkAdj).

### 3.2 The power source

- **"Drone"** while the INA226 (U1302, 0x44) reads the drone input above 6.0 V; otherwise **"USB-only"**.
  - Entering "drone" takes two readings in a row (`MON_BAD_CYCLES`).
  - Leaving it takes one: the safe direction is the fast one.
  - At boot the first reading decides at once, so a drone boot never raises a spurious "USB limited".
- **Until the first telemetry cycle** the source is "not known" (POWER_SOURCE 0) and the heater cap is 0. That costs
  a few hundred milliseconds of heating at boot.
- **A fallback that the brief did not ask for:** if the INA226 is missing or failed, +5V_BUCK above 4.5 V (U1310
  channel 2) stands for the drone, because the buck runs only from the drone.
  - **Why:** without it, one failed telemetry chip would turn the heaters off in flight.
  - With neither chip, the firmware assumes USB, the safe answer.

### 3.3 The heater cap

| Source | Cap |
|---|---|
| drone | 7.2 W (`HEATER_MAX_MW_LIMIT`), as on the pod |
| USB-only, 3.0 A | the limiter below |
| USB-only, 1.5 A, default USB, or no advertisement | 0: heaters off |
| not known yet | 0 |

The cap in effect is the lower of this and the host's HEATER_MAX_MW.

### 3.4 The limiter (USB-only, 3.0 A)

Each telemetry cycle (250 ms):

    target = clamp(heater power now + (I_TARGET - I_VBUS) x V_VBUS, 0, 7.2 W)

`I_VBUS` and `V_VBUS` come from INA3221 0x42, channel 1.

- **Above 2.7 A** (`USB_I_LIMIT_MA`): the cap drops to the target at once.
- **Below 2.6 A** (2.7 A less `USB_I_HYST_MA`): the cap rises towards the target with a 1 s time constant
  (`USB_RISE_TAU_MS`).
- **Between the two: it holds.** That band is the hysteresis, and it keeps the limiter from hunting.
- **I_TARGET is 2.65 A, the band's middle, not 2.7 A.** The brief's formula, aimed at 2.7 A itself, crept a few mA over
  the limit in the test:
  - the INA3221's 106 ms average lags a heater ramp by about 8 mA;
  - and every cut landed exactly on the edge.
  - The model now averages VBUS's current over 106 ms, as the chip does, which is how this was found.
- **Entering USB-only power starts the cap at 0.** The first VBUS reading after a switch from the drone may straddle
  the switch, or saturate: 163.8 mV across 50 mohm is 3.28 A.
- **A falling cap reaches the heaters at once.**
  - `heater_limit()` scales the four commands down and the PWMs are rewritten in the same pass. Neither the next
    TMP117 cycle nor the loops' 200 mW/s rate limit holds it up.
  - The total limit is now a ceiling in `heater_step()` too, applied after the rate limit (`src/heater.c`).
  - A host write that lowers HEATER_MAX_MW therefore acts at once. On the pod it ramped down at 200 mW/s per group.
- **If U1309 (VBUS's monitor) is missing on USB**, the current cannot be held, so the heaters stay off.

### 3.5 STATUS[13], "heaters limited by the USB source"

- **Set** on USB-only power, with the heaters enabled (CONTROL[1]), when either:
  - the advertisement is below 3.0 A, or the cap is 0; or
  - the limiter's cap is below HEATER_MAX_MW and the loops ask for more than it allows (`heater_demand_mw()`).
- **Latched** in ALERT_LATCH[13].
- **ALERT_N** goes low for it unless **CONTROL[10]** (`CTL_ALERT_USB`, new, default 1) is cleared. A bench warm-up on
  USB holds it for minutes, and the gateware may want it masked. CONTROL's default is now 0x0706.
- STATUS[13] was the pod's rev A "-3V3 out of range" and is reserved on the pod's rev B.

### 3.6 What the tests measured (`test/test_power.c`)

| Case | Result |
|---|---|
| boot on USB, 3.0 A, cold zone | VBUS never above 2.705 A; converges to 2.675 A, cap 5378 mW, heaters at the cap |
| the next minute | the cap does not move (0 turns) |
| +-40 mA of noise on the board's load, every millisecond | cap unchanged, VBUS 2635-2715 mA |
| a +300 mA step in the board's load | back under 2.7 A in 320 ms, no oscillation after |
| the load stepping back down | the cap climbs back over several cycles |
| drone to USB at the full 7.2 W | VBUS at 3.04 A for 164 ms, then under 2.7 A and in the band |
| 3.0 A to 1.5 A | heaters off in 15 ms |

## 4. New telemetry, and U411 remapped

All the chips are on the sensors' bus (I2C2). `src/monitor.c` is now table-driven: each chip's address, type
(INA3221, INA226, TMP1075) and shunts, and each rail's chip and channel.

**The chips** (docs/INTERFACES.md 4; the shunts are checked against gen/sch_power.py, gen/sch_control.py,
gen/sch_signal.py and gen/sch_gnss.py):

| Chip | Address | Channels and shunts |
|---|---|---|
| INA3221 U1309 | 0x42 | VBUS 50 mohm, +1V2 10 mohm, +1V2_VCCA 50 mohm |
| INA3221 U1310 | 0x43 | +2V5 50 mohm, +5V_BUCK 20 mohm, +3V3_DLY 50 mohm |
| INA226 U1302 | 0x44 | the drone input, 10 mohm |
| INA226 U1420 | 0x45 | +2V5_SMP, the samplers' and second fan-out's TPS7A9401, 50 mohm (added 2026-11-25 afternoon) |
| INA226 U1312 | 0x46 | +5V_HEAT, the heaters alone (their own TPS2121: the drone's 5 V first, else VBUS), 20 mohm (added the same afternoon) |
| INA3221 U411 (remapped) | 0x41 | ch1 the whole +5V after the mux, 20 mohm (as before), **without the heaters** once they moved to +5V_HEAT; ch2 the whole +3V3, now 10 mohm (it was 50 mohm); ch3 +2V8_GNSS, unchanged |

- **The INA226:**
  - its ID is Manufacturer 5449h with Die ID bits 15-4 = 226h, which accepts both 2260h and 2261h (its data sheet,
    Table 7-15: the die's country of origin);
  - its configuration is 4527h (AVG 16, 1.1 ms, continuous; reset value 4127h), checked every cycle and rewritten if
    lost;
  - it reads shunt and bus at 2.5 uV and 1.25 mV, no shift.
- **The cycle order:** the INA226 and U1309 are read first, so the source decision and the limiter see the drone
  input and VBUS from the same moment.
- **The registers (INTERFACES.md 3.1):**
  - RAILX_MV and RAILX_MA at 0x110 and 0x130 (16 slots each, 9 used: VIN, VBUS, +1V2, +1V2_VCCA, +2V5, +5V_BUCK,
    +3V3_DLY, +2V5_SMP, +5V_HEAT), signed, 8000h while their chip is missing or failed;
  - HEAT_PWR_MW at 0x150: the heaters' measured power, +5V_HEAT's V x I (the coordinator asked for it measured, not
    inferred from the commands);
  - RAIL_BAD at 0x10C: which rail is out ([0]-[13] the rails, [14] +2V8_GNSS, [15] the ADC's check);
  - FAULTS2 at 0x10E: [0] U1309, [1] U1310, [2] U1302, [3] U1420, [4] U1312. FAULTS[15:10] keep their pod meanings;
  - POWER_IN_MW (0x6C) is now the board's input power, the drone's plus USB's. The pod added U411's 5 V and 3.3 V
    inputs, which on this board would count +3V3 twice (it is made from +5V).
- **The limits**, each rail against its loads and its regulator, held two cycles either way. Any out-of-range rail
  sets STATUS[6], its RAIL_BAD bit and the alert latch, as on the pod:

| Rail | Limits (V) | From | Checked |
|---|---|---|---|
| +5V | 4.10-5.50 | VBUS's floor less the TPS2121 (85 mohm at most) and U411's 20 mohm at 2.7 A: 4.08 V; the pod's 4.5 V would trip on the drone at full load (about 4.5 V) and on any USB cable | always (U411 and the ADC) |
| +3V3, +3V3_PLL, +3V3_RF | 3.135-3.465 | +-5 %; the ECP5's VCCIO tops out at 3.465 V | always |
| +2V5_CML | 2.375-2.625 | +-5 % (the pod's) | always |
| VIN | 6.0-26.0 | the LM74800's 6.0 V on; the plan's 7-26 V range (6S full is 25.2 V) | drone only |
| VBUS | 4.36-5.50 | vSafe5V 4.75 V less 0.25 V allowed for the cable and 0.135 V for the shunt, at 2.7 A | a source attached (CC) |
| +1V2 | 1.14-1.26 | the ECP5-5G's VCC (DS Table 3.2) | always |
| +1V2_VCCA | 1.164-1.236 | the ECP5-5G's VCCA (Table 3.2) | always |
| +2V5 | 2.375-2.625 | VCCAUX, VCCAUXA (Table 3.2) | always |
| +5V_BUCK | 4.75-5.25 | the buck's 5.02 V +-5 % | drone only |
| +2V5_SMP | 2.375-2.625 | its TPS7A9401 at 2.535 V, +-5 % like +2V5_CML | always |
| +5V_HEAT | 4.10-5.50 | +5V's (the same sources through a second TPS2121); below 4.1 V a group cannot reach 0.40 A, which happens only on USB, where the heaters are capped | always |
| +3V3_DLY | 3.135-3.465 | +-5 %, inside the MC100EP196B's 3.0-3.6 V | always |
| +2V8_GNSS | 2.7-2.9 | unchanged (bad only above 5 mA) | always |

- **The heaters' supply for their mW-to-mA conversion and each group's maximum** is +5V_HEAT (INA226 0x46) while it
  answers, else the ADC's +5V. The USB limiter still works from VBUS (U1309 ch1), which carries the heaters on USB;
  it keeps using the commanded heater power, not the measured one: with the commands, the limiter's fixed point lands
  on its target whatever the current loop's gain error, where the measured power would leave a few percent of it.
- **+5V's limit in the ADC's 5 ms check is also 4.1 V.** That check parks the PLL at once, so at the pod's 4.5 V a
  loaded drone or a USB cable would have dropped the PLL.
- **Assumed, not from a document:** the 0.25 V cable allowance in VBUS's floor. Measure a real cable at 2.7 A on the
  bench.

## 5. Pins

Checked against the netlist's U407 (every pin) and `docs/INTERFACES.md` 3:

| Pin | Then (pod) | Now | Firmware |
|---|---|---|---|
| PA0, PA1 | R_GA, VIO_MON | MON_CC1, MON_CC2 | `ADC_CC1`, `ADC_CC2` (ADC IN0, IN1); the sampling time (160.5 cycles, 20 us) covers 10 k plus Rd |
| PA12 | TX_EN_3V3, through a 74LVC1T45 | TX_EN, the FPGA's ball directly (10 k down) | same input; comments only |
| PA6 | S_ALERT_N, 10 k to VIO | ALERT_N, open drain, 10 k to +3V3 | same, no longer gated by VIO |
| PA15 | PPS_3V3 | PPS_GPSDO (also an FPGA ball) | same TIM2 CH1 capture |
| NRST | NRST | PMCU_NRST, also an FPGA open-drain ball | no change |

**NRST and the FPGA:** nothing depends on a long reset.
- At any reset the pins fall to their pulls: muted, PLL_CE low, IN_SEL open, band lines held.
- `hw_init()` drives the same levels before the pins become outputs.
- RESET_CAUSE reports a pin reset as 2.
- The TMP117s are not reprogrammed on a warm reset (their EEPROM is checked and found right).
- A warm zone ends warm-up on the first temperature cycle.
- The FPGA must not drive NRST as a push-pull GPIO: the option bytes leave NRST in bidirectional reset mode, which an
  open-drain driver suits.
- **What a reset costs the gateware:** REFCLK and P2C_CLK stop until the PLL is back, about LDO_SETTLE_MS (250 ms)
  plus programming and lock after the release.

## 6. The heaters' gains

- **The ECP5 board's thermal layout does not exist yet**: the board agent lays it out in phase 2. No layout is
  invented here.
- **Until it exists, the gains are the pod's**, from DroneChirp-TXR rev B's `build/thermal_layout_revb.json` (layout
  f953 as placed, 2026-11-25 12:25).
  - **The snapshot:** `tools/heater_design.py --snapshot-pod` ran the derivation on the pod's tree (read only) and
    wrote every number the headers need into `tools/pod_heater_gains.json`.
  - **The headers:** `make gen` renders `src/gen/heater_params.h` and `test/gen/thermal_model.h` from that file, and
    `make check-gen` checks them against it.
  - **Matched:** Kp 578.6, 557.2, 580.2, 256.4 mW/C; Ki 11.80, 7.85, 9.15, 2.66 mW/(C s). These are the pod's
    committed values number for number (only the header comments differ).
  - **Why the snapshot was needed:** the fork's copy (`build/thermal_layout_revb.json` of 2026-11-24, with stale
    gains 594.6 ... 257.1 in the header) no longer matched the model, and `check-gen` failed before this change.
- **When `build/thermal_layout_ecp5.json` exists** (`LAYOUT_ECP5`), the script derives the gains from it on this
  tree's `sim/thermal.py` and `gen/outline.py`.
  - The heat capacity scales with the zone's area (`C_PER_MM2` x outline.ZONE; the pod's 36.9 J/K for 9144 mm²).
  - `check-gen` then fails until `make gen` is run. That is intended: the committed gains would be for a board that
    no longer exists.
  - **The board agent needs to give `sim/thermal_layout.py --json` that file name**, and keep the layout file's
    format (groups, split, tset, p_total, layouts[0] with heaters, sensors and powers_w).
- **2026-11-26 (thermal agent 3): the gains for t2 #1 as placed in pl_tap4** (docs/THERMAL.md 10.1, 10.3).
  - `build/thermal_layout_ecp5_cover.json` is re-saved from `build/placement_thermal_tap4.json`, the frozen copy of
    pl_tap4, on the cover as built with the lab fan. The pl_tap1 version is in build/thermal3/.
  - Kp 719.6, 773.7, 629.3, 628.7 mW/C; Ki 11.92, 15.67, 11.10, 10.82 mW/(C s). pl_tap1's heaters gave Kp 892.6,
    676.1, 648.8, 723.1.
  - 10,624 checks pass. That is one fewer than before: loop 4 now idles at 0 W on the hot day, so that case's
    zone-ok check is skipped.
- **2026-11-27 (Layout agent 10's heater helper): the 1.2 ohm strings, opt-in** (docs/STACK_8LAYER_PLAN.md 3 item 17): `DRONECHIRP_HEATER=1r2 make` / `make test` defines HEATER_STRING_1R2 (HEATER_GROUP_MAX_MW 3000, HEATER_FS_MA_AT_3V3 599, the divider's 7.5 k; built in build_1r2/). The default stays 1.5 ohm, 2500 / 500. heater_design.py derives both (build/thermal_layout_ecp5_cover_1r2.json for the 1.2 ohm: Kp 637.7, 741.9, 644.7, 625.1) into one header each; make test passes both ways, 10,665 checks.
- **2026-11-27 (round 3, the coordinator's decision): the pass devices are BSP295 MOSFETs (gate 220 ohm), U501 on +5V_HEAT** (gen/sch_heat.py; docs/THERMAL.md 11.3). Nothing in the firmware changes: the heat split is the device's I (V - I R) either way, so the gains stand (heater_design.py: one header comment). The heater fault check still compares HEATn_I, now the source, with the command.

## 7. Tests

- **Deleted:** `test/run_smartvio.py`, `test/smartvio_shim.c`, `test/vendor/brain-tools` (Opal Kelly's SmartVIO code
  against the simulated pod) and `test/test_dna.c`.
- **`test/sim.c` and `test/sim.h`:**
  - the R_GA, VIO and TPS65400 models are gone;
  - added: the CC lines, the power path (the drone input above 6.0 V feeds +5V through the buck, else VBUS does,
    and the currents follow), the INA226, the two new INA3221s, U411's new shunt, and a 106 ms average on VBUS's
    current;
  - the default is a healthy board on a 12 V drone with no USB.
- **`test/test_slave.c`** (new; the DNA tests' protocol checks, kept):
  - the fixed address from the first pass, and only 0x31, whatever PA0/PA1 read;
  - every read length 1-32 across the pod's map, the ECP5 block and past it;
  - the pointer rules (the prefetched byte, repeated START, the one-byte write, long reads);
  - writes outside the file;
  - the read-only block;
  - no DNA (0x0000 and 0x8000 read 0xFF).
- **`test/test_power.c`** (new): the CC bands and their edges on each line, the higher line, the debounce, the source
  and its 6.0 V threshold and timing, the fallbacks, and the USB heater limiter (table in 3.6).
- **`test/test_app.c`:** the VIO tests are replaced by "no VIO gating":
  - REFCLK within a millisecond of PLL ready;
  - CONTROL[2];
  - lock loss;
  - ALERT_N with no VIO;
  - the output gate's four conditions.
- **`test/test_monitor.c`:** each new channel's reading and its limits, in and out at both ends:
  - +1V2, +1V2_VCCA, +2V5, +3V3_DLY, +5V_BUCK, VBUS, VIN, +5V;
  - the conditional checks;
  - RAIL_BAD's bits;
  - the INA226's two die IDs, a wrong one, and its configuration;
  - U1309 and U1310 missing or wrong;
  - U411's remapped readings;
  - the bus shared with 5 ms and 12 ms transactions.
- `make test` and `make check-gen` pass; the counts are in README.md.

## 8. The telemetry additions of docs/TELEMETRY.md (items 2-7; Jason's Prompt 40)

**`src/sensors.c`, one module, the same file on this board and on DroneChirp-TXR.** Each board's addresses and channel
map are in `src/sensors_config.h`. Here, from the board agent's docs/INTERFACES.md 4 and 4.1:

| Part | Address | Use |
|---|---|---|
| TI ADS7128 U1407 (the driver also takes the pod's TLA2528) | 0x17 | AIN0 Vtune, AIN1 DET_REF, AIN2 DET_CLK, AIN3 FTUNE, AIN4-7 spares |
| TMP1075 U1408-U1414 | 0x58-0x5E | the FPGA, the PHY, the 5 V, 3.3 V and 1.2 V bucks, the 5 V entry, the clock section |
| Bosch BME688 U1415 | 0x76 | pressure, humidity, temperature; its gas heater off |
| ST LSM6DSO U1416 | 0x6A | acceleration, rotation rate, the vibration RMS |

- **The schedule:**
  - every second, the slow cycle: the BME688 triggered (forced mode), the ADC's channels, the TMP1075s, then the
    BME688 read once its measurement is done;
  - every 20 ms, the IMU's acceleration for the vibration RMS;
  - once a second, the IMU's whole output block, and its configuration checked.
  - It shares the sensors' bus through sensbus.c, as SB_SENSORS. On the real bus (0.5-2 ms an operation at 100 kHz)
    everything together keeps the bus about 16 % busy.
- **The ADC:**
  - manual mode is the TLA2528's and ADS7128's reset state, so nothing is configured and a reset (BOR) changes
    nothing; BOR is cleared;
  - SYSTEM_STATUS bit 7 is the presence check;
  - register 20h tells the two parts apart (the ADS7128's HYSTERESIS_CH0 resets to F0h; the TLA2528 reads 0 past its
    map);
  - a conversion is a CHANNEL_SEL write and a repeated-START read of 12 bits of +3V3, the pMCU's measured VDDA.
- **The BME688:**
  - its gas heater is off: heat_off = 1 and run_gas = 0, written once, nothing else of the gas side touched;
  - forced mode: T x2, P x4, H x1;
  - the calibration is read at identification;
  - the compensation is the data sheet's integer one. The model checks it against the data sheet's floating-point
    one: -12.25 C, 87.5 %RH and 61640 Pa read -12.25, 87.47 and 61638.
- **The LSM6DSO:**
  - 416 Hz, ±8 g, ±1000 dps, BDU;
  - its configuration is re-read every second and rewritten if lost (a reset).
  - **The vibration RMS** is the acceleration's RMS about its mean over the last second, per axis and together. It
    uses 50 unsynchronised samples of the 416 Hz output; aliasing moves the power but keeps it. The model gives 122.0
    mg for 100 mg peak at 137 Hz on each axis, where 122.5 is expected.
- **The registers** are a block at **0x4200-0x425F** (sensors.h; docs/INTERFACES.md 3.1), the same on both boards:
  readings, SENS_ALARM, SENS_FAULTS, SENS_INFO, IMU_SAMPLES.
- **Limits and ALERT:**
  - Vtune outside 0.4-2.8 V, and each detector outside -30..+15 dBm (the ADL5904's specified range, until the
    board's levels are measured), held two readings either way. They set SENS_ALARM, **STATUS[2]** (`ST_SENS_ALARM`;
    the pod's VIO bit, reserved since the port) and the latch.
  - **ALERT_N** follows them unless **CONTROL[11]** (`CTL_ALERT_SENS`, default 1) is cleared. CONTROL's default is
    now 0x0F06.
  - A missing chip: SENS_FAULTS, STATUS[14] and the latch.
- **CAL:** the two detectors' intercepts and slopes at CAL + 0x1A-0x21, defaulting to the ADL5904's figures.
- **Tests:** `test/sim_sensors.c` has the models and `test/test_sensors.c` the tests; both files are the same in both
  trees.
  - Every reading, including both ADC parts, the alarms at their edges with the hold and the mask, the CAL intercept,
    the vibration RMS at two amplitudes and none, and the IMU's configuration restored after a power cycle.
  - Each chip missing or answering wrongly, and recovering.
  - A BME68x whose measurement never completes, and a BME680.
  - The bus shared at 50 Hz with no overlap and every rate kept.
  - **The not-ready BME688 case found a stall:** a failed last job of the slow cycle skipped the cycle's end, so its
    faults were never published. It is fixed in `next_job()`.
- **Bus load in the simulator** (one main-loop pass a millisecond, so an operation costs 3 ms there, against
  0.5-2 ms on the bus):
  - the IMU's 50 Hz made the monitor's slow-bus stress cases (5 and 12 ms transactions) stretch the telemetry's
    cycles, and their checks now expect that;
  - tests that change the board's inputs after an arbitrary wait now wait for a cycle's end first.

## 9. Lines off the cold slot (the coordinator's item 4, 2026-11-27)

Four of the pMCU's lines crossed the board's cold slot. The approved changes (C2, A1, F1, T1) move them, and the
firmware follows. Nothing here has run on hardware.

| Pin | Was | Now |
|---|---|---|
| PA0 (11), PA1 (12), ADC IN0/IN1 | MON_CC1, MON_CC2 | unconnected; not scanned, left in analog mode |
| PA6 (17) | ALERT_N, open drain to FPGA ball U18 (10 k up, R404) | **ADC_FTUNE, ADC IN6**: the MC100EP196B's FTUNE node through 10 k (R1435) |
| U1407 (ADS7128, 0x17) AIN3, AIN4 | ADC_FTUNE, TELEM_5V_S (a DNP divider) | unconnected (AIN3 no longer read) |
| **U1204** (ADS7128, **0x10**, by the USB-C) | | AIN0 MON_CC1, AIN1 MON_CC2 (each CC through 10 k), AIN2-AIN7 unconnected |

- **ALERT_N is gone (A1).** The FPGA polls STATUS and ALERT_LATCH over I2C instead (gateware/firmware/pmcu.c, 10 Hz).
  - **CONTROL[8]-[11] keep their bits and defaults but lose the pin.** They now say which optional events ALERT_LATCH
    takes: [8] lock loss, [9] zone excursion, [10] the USB heater limit (STATUS[13]), [11] SENS_ALARM (STATUS[2]). The
    latch always takes the rest.
  - The latch is `latch AND mask` on every pass, so it holds exactly what the pin showed. A cleared mask bit drops that
    event at once, as the pin rose at once.
  - The difference from before: an event whose mask is off is not latched at all. The pod's latch took [2] and [13]
    "either way". STATUS still reports it live.
  - `PIN_ALERT_N` is gone from board.h; hw_init() puts PA0, PA1 and PA6 in analog mode.
- **ADC_FTUNE on PA6 (F1).**
  - The scan is IN2-IN10 plus IN13 (VREFINT): CHSELR 0x27FC, 10 channels; `ADC_FTUNE` is in config.h's enum.
  - Sampling stays 160.5 cycles at 8 MHz (20 us) on every channel. DS12232 Table 59 allows 50 k at 4.6 us, so 10 k
    from a node held by 100 nF settles hundreds of time constants over.
  - **The register keeps its meaning:** ADC_MV[3] (0x4216) is still FTUNE in mV. It now comes from PA6, every scan
    (`sensors_ext_mv()`, `SENS_ADC_CH_EXT` = 3 in sensors_config.h). U1407's AIN3 is not read (SENS_ADC_CH_MASK
    0xF7). AIN4 is read as a spare, unconnected.
- **The CC lines on U1204 (C2).** CC_MV (0x4108/0x410A) and USB_CC (0x4102) keep their meaning. They now come from
  U1204, read with U1407's driver (sensors.c) every `SENS_CC_PERIOD_MS` = 10 ms.
  - **Auto-sequence mode, so one transaction reads both lines** (SBASA82 8.4.3): AUTO_SEQ_CH_SEL = 03h, DATA_CFG
    APPEND_STATUS = 01b (the channel ID in each result's low nibble), SEQUENCE_CFG SEQ_MODE 01b, then SEQ_START.
  - Each reading is one 4-byte read, about 0.5 ms (5 % of the 100 kHz bus). Two manual-mode transactions would cost
    1.3 ms, and in the simulator they starved the IMU's 50 Hz.
  - The two results are one of each line, in either order; the IDs say which. Anything else (a reset back in manual
    mode, with no ID) fails that reading and the set-up is written again.
  - SYSTEM_STATUS (presence, BOR) and register 20h are read when the chip is first seen, then its status once a
    second.
  - **The debounce keeps its time:** CC_STABLE_SCANS (4 ADC scans of 5 ms) became `CC_STABLE_READS` = 2 readings
    10 ms apart. A new class is taken within 25 ms in the model, at any phase; a disturbance under 10 ms is never seen
    twice; a 3.0 A -> 1.5 A drop cuts the heaters after 11 ms.
  - **A reading U1204 misses counts as 0 V on both lines.** Two in a row and the class is "none": no heat on USB. That
    is the safe side.
  - After three misses U1204 is failed: SENS_FAULTS[3] (`SF_CC`, new), STATUS[14] and the latch, CC_MV 8000h (it
    reads 8000h until the first reading too). A failed chip is tried once a second, and eight good readings clear it.
  - U1204 is first read after the TMP117s' boot check, as the rest of sensors.c is; the class is known before the
    first telemetry cycle decides the source.
- **sensors.c is shared with the pod** (tools/parity_manifest.json). Everything new in it compiles only where this
  board's sensors_config.h defines `SENS_CC_ADDR` or `SENS_ADC_CH_EXT`. Checked against the committed sensors.h and a
  sensors_config.h without them (host gcc with -Wmissing-prototypes, and arm-none-eabi-gcc): it builds with the
  original API and nothing more. Its only unconditional change is the bookkeeping of whose operation is on the bus,
  which behaves the same.
- **Tests:**
  - The simulator has U1204 (sim_sensors.c: a second ADS7128 model with the auto-sequencer and channel IDs, CC1/CC2
    from `env.cc_mv`) and FTUNE on PA6 (`env.ftune_mv`). The tests read the alert as the FPGA does: `sim_alert_n()`,
    ALERT_LATCH over the host's I2C.
  - **New:** t_cc_adc (the rate, set-up once, a reset mid-run with no class change, missing, wrong ID and recovery,
    missing from boot); t_cc_debounce at every phase; ADC_MV[3] following FTUNE and not U1407's AIN3.
  - **Changed expectations:** the masked cases (CONTROL[8], [10], [11] off) expect the event not latched.
  - **The simulator's I2C transactions take their own time on the bus** (sim.c `hw_i2c2_poll()`): 9 bits a byte at
    100 kHz with each phase's address byte, plus 20 us.
    - Every register read here is 0.5-1 ms, so it ends at the first poll, a pass (1 ms) after it started. None lasts
      past its second poll, the old model's length; a test's tight loop polling with no time passing ends there too.
    - Before, every transaction was busy at its first poll and ended at its second: 3 ms an operation with the pass's
      gap, against 0.5-1 ms on the bus. A time-based schedule such as U1204's every 10 ms then took about six times its
      real share of the bus.
    - `env.i2c2_busy_polls` (default 0 now, 1 before) still sets the stress cases' minimum (3 and 10 polls: 5 and 12 ms
      an operation, unchanged).
    - A transaction also ends once its time has passed without a poll, as the peripheral would. Tests that read many
      registers over the host bus advance time without the main loop, and sensbus.c's 20 ms timeout used to release
      the bus under a transaction still in flight (an overlap was counted in t_readings).
    - The old firmware's whole suite, on this model, still passes: 10,605 checks, 0 failures.
  - **Phase-robust waits:** three monitor tests and t_fuse_in now wait for whole telemetry cycles instead of a fixed
    `CYCLE + 50` from an arbitrary phase. A simulated cycle lasts about 175 ms, so the old bound held only for some
    phases, and the boot's U1204 set-up moved the phase.
  - **The VBUS peaks while the USB cap rises from 0 keep their +5 mA bound:** 2.7018 A from boot (t_usb_limiter) and
    2.6774 A after the drone goes (t_drone_to_usb).
    - On the old model they were 2.7106 and 2.7087 A: U1204's reads took the bus from the telemetry and aged the VBUS
      reading the limiter acts on.
    - The limiter itself is unchanged (its functions are byte-identical; a replay of 1,036 recorded limiter steps
      through the old and the new code differs on none).
    - Even on this model U1204 still adds to the peak: 2.6676 A without its bus traffic, 2.7018 A with it. Each
      operation still costs at least a 1 ms pass, against about 0.5 ms on the bus. On the board U1204's reads add
      about 1 ms to a telemetry cycle of about 25 ms.
- **Size:** 32,408 B text + 24 B data of 126 KB flash, 2.4 KB RAM.

## 2026-12-01: FG1's safety items finished, rp15 and rp16 (FG2)

- **Netlists:** `BOARD_NETLIST` 16 is the default (build/frozen_hw_rp16); 15, 14 and 13 still build in their own
  directories, and `make test` runs rp16's and rp13's unit tests.
  - rp14 added HEAT_ARM on PA1 and active-low LEDs.
  - rp15 added WDT_EN on PA0 and the 6.81 k heater ladder (553 mA full scale, capped at the 500 mA design current).
  - rp16 has THERM_N cutting +5V_HEAT: its range check waits for the heaters to be armed and untripped for 500 ms.
- **Heaters:**
  - Off at power-up unless CAL_HEAT_AUTO (CAL+0x22) is set.
  - The set point is 25.00-70.00 C, taken only with CONTROL[0] clear, with CAL_SETPOINT / CAL_AT_SETPOINT and a 0.10 C tag.
  - HEAT_STATE (0x7A) reports armed, autostart, at a floor or limit, ready to map with its grades, the calibration tag, not armed, parked, and the stuck-loop trip.
  - The stuck-loop trip: over the command by 50 mA, or over the design current by 25 mA, for 2 s drops HEAT_ARM until a reset.
- **Watchdog and keys:** WDT_EN (CONTROL[13], CAL_WDT_ARM at CAL+0x28, BOOT_OPT[13]). BOOT_KEY keys: 0x0D06 fires the watchdog with everything safe first; 0x1DE7 identifies the board (LEDs at 4 Hz for 10 s).
- **Fixed:** hw_init() set PA0/PA1 back to analog after the output loop, so HEAT_ARM would never have driven on the chip. test/test_pin_modes.py now checks the target file for that, for every netlist.
- **SWD:** tools/swd_regs.py and its test decode HEAT_STATE's stuck groups.
- **Shared with the pod:** adc16.c/h, test/sim_adc16.c/h and test/test_adc16.c (parity manifest). The per-lane tests key on ADC16_PER_LANE.
- **2026-12-24, found on the pod and mended here too:**
  - The pins' speed was never set. OSPEEDR stays 0 after a reset (2 MHz at most, edges of up to 75-100 ns, DS12232 table 53), and SPI2's clock ran at 8 MHz, half a period 62.5 ns: at the worst the synthesizer and the attenuators are never programmed. Now speed 1 on SCK, MOSI, the heaters' PWM and every output that is not a static line, and SPI2 at 4 MHz. test/test_pin_modes.py: 28 failures before, 0 after.
  - A TMP117 that answers but no longer converts held its heater on for ever; its limit registers were read only at start-up. Now one register is looked at in each cycle (all twelve in 3 s) and the Data_Ready flag is watched (src/tmp117.c, test/test_tmp117.c).
  - A reset of the pMCU alone in the middle of a sensor read left SDA held low until the power went. src/i2c_clear.h frees the bus at each reset of I2C2 (test/test_monitor.c, a model of a stuck part: 4608 cases).
