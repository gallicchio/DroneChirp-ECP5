# DroneChirp-ECP5 pMCU firmware (STM32G071CBU6), 1.0

Bare-metal C for the board's microcontroller, the FPGA's I2C slave. It drives:
- the LMX2572 PLL (5.000 GHz; RFoutB = CHDIV 16);
- the two PE43711 attenuators and the two four-way band selects;
- four TMP117s and four heater loops, capped by the power source (the drone, or USB-C with the source's advertised
  current and a limiter on VBUS);
- the ADC's telemetry and the rail and temperature telemetry chips: four INA3221s, three INA226s and four TMP1075s;
- docs/TELEMETRY.md's additions (`src/sensors.c`, the same file on the pod): the slow ADC (ADS7128; TLA2528 on the
  pod) with Vtune and two RF detectors, seven more TMP1075s, a BME688 and an LSM6DSO with a vibration RMS;
- the alert latch the FPGA polls (ALERT_N's place since 2026-11-27), PPS counting and the watchdog.

It is DroneChirp-TXR's pod firmware (rev B, 0.2), forked on 2026-11-25. The SYZYGY parts are gone: the DNA, R_GA and
VIO. [`CHANGES-ecp5.md`](CHANGES-ecp5.md) lists every change and why. The contract is
[`docs/INTERFACES.md`](../docs/INTERFACES.md) section 3 (what changed, and the registers in 3.1) and section 4 (the
telemetry chips), over the pod's [`docs/INTERFACES_POD.md`](../docs/INTERFACES_POD.md) (pins 3.3, protocol and
registers 3.1-3.2 and 3.6). Nothing here has run on hardware yet. Every test below runs on the PC against models.

## Building

```
make              # build/firmware.elf, .bin, .hex, and the size
make test         # every host test (about a minute)
make gen          # regenerate src/gen/ and test/gen/ (needs python3, numpy, scipy; see below)
make check-gen    # fail if a committed generated file is stale
make flash        # SWD, see below
```

The Makefile names `/usr/bin/arm-none-eabi-gcc` (GCC 14) itself (`CROSS ?= /usr/bin/arm-none-eabi-`), because the
Xilinx toolchain comes first on the PATH. Current size: **31.7 KB of 126 KB flash, 2.4 KB of 36 KB RAM**. The last
flash page (2 KB at 0x0801F800) holds the per-board calibration.

The build needs no Python: the generated headers are committed. `make gen` remakes them:

| Script | Makes | From |
|---|---|---|
| `tools/lmx2572_regs.py` | `src/gen/lmx2572_regs.h`, `test/gen/lmx2572_vectors.json`, `test/gen/lmx2572_delay_table.h` | the LMX2572 register map, field by field, with a table and page for each register (SNAS740B Tables 8-133). It checks itself against the summary map's POR column for all 126 registers, and checks the loop against `sim/pll_loop.py`. This board's plan: VCO 5.000 GHz, RFoutB = CHDIV 16 (312.5 MHz), SYSREF off |
| `tools/heater_design.py` | `src/gen/heater_params.h`, `test/gen/thermal_model.h` | **until this board's thermal layout exists** (`build/thermal_layout_ecp5.json`), the pod's gains: `tools/pod_heater_gains.json`, every number the headers need, taken by `--snapshot-pod` from the pod's tree (DroneChirp-TXR rev B, `build/thermal_layout_revb.json`, f953). Once that file exists: `sim/thermal_layout.py`'s model (`sim/thermal.py`'s plate) of it, checked against the file's per-case group powers (CHANGES-ecp5.md 6) |
| `tools/band_table.py` | `test/gen/band_table.h` (the simulator's band-switch model) | `gen/bank.py`, the schematic's filter-bank table (CHANNELS, CODE, PULL, BAND_CODE), checked against the PE42540's pin table (Table 7) and truth table (Table 5), the second switch's wiring (V1 inverted, V2 direct) and the pulls' rows (A: C, B: D). `make test` fails if the header is stale |

`vendor/` holds ST's CMSIS device headers and ARM's CMSIS core headers, with their licences (`vendor/README.md`).
The startup code, the linker script and the clock set-up (HSI16, 16 MHz, no PLL) are this project's own, in
`src/target/`.

## Flashing

### SWD (Tag-Connect TC2030)

Use an ST-LINK (V2 or V3) with a TC2030-CTX-NL cable on the pod's TC2030 footprint. That gives SWDIO (PA13),
SWCLK (PA14), NRST, 3.3 V sense and GND. The pod needs its own power, either on the Brain-1 or from a bench 3.3 V
on +3V3. Then:

```
make flash                                            # openocd: program, verify, reset
st-flash --reset write build/firmware.bin 0x08000000  # or with stlink-tools
```

The watchdog (500 ms) is frozen while a debugger halts the core (DBG_APB_FZ1).

### Over the FPGA's I2C

The STM32G071's system bootloader uses I2C only on PB6/PB7 (I2C1) or PB10/PB11 (I2C2) (DS12232 section 3.5; ST
AN2606). The FPGA's I2C to the pMCU (PMCU_SCL/PMCU_SDA) is on **PB6/PB7 (pins 45/46, I2C1 AF6)**, so the FPGA can
reach the bootloader. PLL_SYSREFREQ is on PB8 (47) and REFBUF_SEL on PB9 (48). The board's firmware or a host tool
then:

1. writes BOOT_KEY = 0xB007 to sub-address 0x401E. The pMCU makes its outputs safe (muted, REFCLK off, PLL off,
   heaters off) and resets into the bootloader, and the address 0x31 disappears from the bus;
2. speaks the bootloader's I2C protocol (AN4221) at its address. AN2606 gives 0b1010110x (7-bit 0x56) and ST's
   STM32CubeProgrammer how-to for a G071 uses 0x51: check which one answers.

PMCU_NRST, the FPGA's open-drain ball on NRST, resets the pMCU without SWD. A blank chip starts the bootloader on
its own (the G0's empty-flash check), so a new board can be flashed this way with no SWD at all. To check on the bench
first, as on the pod:
- that nothing else on the bus sits at 0x51 or 0x56;
- that the bootloader's other I2C (PB10/PB11: BAND_B_V1 and THERM_N) and USART2 (PA2/PA3: the detectors) do no harm.

`hw_enter_bootloader()` sets a flag in `.noinit` RAM and resets. The reset handler sees the flag before setting
anything up and jumps to system memory. Going through a reset matters because the IWDG cannot be stopped once
started.

## What it does

From power-up, with no host (`src/app.c`):

- **Safe from the first instruction.** FF_EN_A/B are low (outputs muted). IN_SEL (REFBUF_SEL) is high-impedance:
  an analog-mode pin, so the LMK1D1204's outputs are static and REFCLK/P2C_CLK are off. The heaters are at
  zero. PLL_CE stays low, and the SPI pins are parked low, until U410 (an INA3221 on the sensors'
  bus) reads +3V3_PLL within 3.135-3.465 V. The LMX2572's logic inputs may not exceed VCC + 0.3 V. +3V3_PLL and
  +3V3_RF are TPS7A9401s fed from +5V with EN_UV tied to IN and a ~100 ms soft start (3.3 V × 4.7 µF / 150 µA on
  NR/SS). Only a U410 reading taken `MON_INA_FRESH_MS` (120 ms, past one 106 ms average) after +5V came into range
  counts, so neither a reading from before a dropout nor an average spanning it vouches for a rail still ramping.
  The first +5V ADC scan out of range (every 5 ms) parks the PLL at once; a U410 reading out of range parks it
  within one telemetry cycle (250 ms). If U410 does not answer, +5V in range for 250 ms (`LDO_SETTLE_MS`) stands
  for both rails.
- **The host's I2C.** I2C1 answers at the fixed address **0x31** (`HOST_I2C_ADDR`) from `app_init()`. The pod read
  its address from R_GA; this board has none.
- **The power source** (`power_source()`, `src/app.c`): **drone** while the INA226 (0x44) reads the drone input above
  6.0 V (two readings in a row to enter, one to leave), otherwise **USB-only**. If the INA226 is missing, +5V_BUCK
  (U1310 ch2) above 4.5 V stands for it. Until the first telemetry cycle the source is not known and the heaters get
  nothing.
- **USB-C** (`usb_cc()`): MON_CC1/MON_CC2 (each CC through 10 k across the 5.1 k Rd) give the source's
  advertisement from the higher line: below 0.2 V none, 0.2-0.66 V default USB, 0.66-1.23 V 1.5 A, above 3.0 A.
  - **Since 2026-11-27 the ADS7128 U1204 reads them** (0x10 on the sensors' bus, beside J1201; AIN0, AIN1), where
    PA0/PA1 did: the coordinator's item 4, lines off the cold slot (CHANGES-ecp5.md 9).
  - It is read every 10 ms (`SENS_CC_PERIOD_MS`), one 4-byte transaction for both lines: its auto-sequence mode, with
    the channel ID appended to each result.
  - A class is believed after two readings (`CC_STABLE_READS`, about 20 ms, as the four 5 ms ADC scans before).
  - A reading U1204 misses counts as no source. Missing or failed, it reads 8000h in CC_MV and sets SENS_FAULTS[3]
    and STATUS[14].
- **The heater cap** (`apply_cap()`, `usb_limiter()`): 9 W on the drone (HEATER_MAX_MW_LIMIT). On USB-only it is 0 unless the source
  advertises 3.0 A. At 3.0 A a limiter holds VBUS's current (U1309 ch1) at or below 2.7 A:
  - each 250 ms it takes target = heater power + (2.65 A - I_VBUS) x V_VBUS, within 0-9 W;
  - above 2.7 A the cap drops to the target at once;
  - below 2.6 A it rises towards the target with a 1 s time constant;
  - between the two it holds.
  - Entering USB-only power starts it at 0.
  - A falling cap reaches the PWMs at once (`heater_limit()`).
  - STATUS[13] says when the USB source limits the heaters.
  - Details in CHANGES-ecp5.md 3.
- **PLL.** Raise CE, wait (data sheet 7.5.1.1), write R0 with RESET = 1, then R125 … R1, R0. MUXout is lock detect.
  SysRefReq rises 2 ms after lock, which starts the continuous 117.1875 MHz SYSREF. The PLL is programmed for
  REF_HZ, **125 MHz by default: the drone's LBE-1421** (the owner, 2026-12-01; `REF_HZ_DEFAULT` in config.h). If it
  does not lock in 100 ms, autodetect tries 10 MHz (a lab reference), then 125 MHz again (`PLL_AUTO_REFS`), so it
  finds either by itself: with one plan's input on the other's plan the VCO would sit at 400 MHz or 62.5 GHz, so a
  wrong plan cannot lock. 25, 50 and 100 MHz are not tried: a host writes REF_HZ, or stores the reference as
  `CAL_REF_MHZ` (CAL+0x2A, in MHz), which the firmware tries first at power-up (autodetect still runs). **A 100 MHz lab
  reference must be stored:** the 125 MHz plan (R 4, N' 160) would lock a 100 MHz input with the VCO at 4.0 GHz, the
  wrong frequency. Clear a stored 100 MHz before flight: the 100 MHz plan would lock a 125 MHz input at 6.25 GHz. A
  plan that has locked before gets 5 retries before the search moves on. A host write to REF_HZ fixes the plan. After
  a lock loss the firmware waits 200 ms for relock, then re-programs.
- **LTC6957-1 input filter.** REF_FILTA on PC6 (rev B's squarer is the LVPECL -1; the filter pins are rev A's):
  low for references of 100 MHz and up, otherwise high (its pull-up's state). FILTB is strapped high on the board
  (PC7 is now BAND_B_V2), so the filter is 50 MHz (H/H) or 160 MHz (FILTB/FILTA H/L); REF_FILT bit 1 always reads 1
  and a written bit 1 is ignored. From netlist rp17 the LTC6957-1 is DNP (R180 and R181 carry REF IN round it), so
  FILTA drives nothing; the rule stays for a board that fits it.
- **Attenuators.** Both are set from ATTEN_A/B (31.75 dB at power-up) whenever +3V3_RF comes (back) up, by the same
  rule from U410's channel 2 (or, without U410, +5V in range for 250 ms), and again on every write.
- **Telemetry** (`src/monitor.c`, table-driven, sharing the sensors' I2C bus with the TMP117s through `src/sensbus.c`:
  one transaction at a time, the bus free between any two of the telemetry's). Every 250 ms, after the TMP117s' boot
  check and 30 ms for the TMP1075s' first conversion, in this order:
  - **INA226 U1302 (0x44):** the drone input, 10 mΩ (2.5 µV and 1.25 mV steps; configured 4527h).
  - **INA3221 U1309 (0x42):** VBUS (50 mΩ), +1V2 (10 mΩ), +1V2_VCCA (50 mΩ).
  - **INA3221 U410 (0x40):** +3V3_PLL, +3V3_RF, +2V5_CML, each through 50 mΩ.
  - **INA3221 U411 (0x41):** the board's whole +5V after the mux (20 mΩ, without the heaters), its whole +3V3 (10 mΩ),
    and +2V8_GNSS, the GNSS LNAs' LP5907, through its own 50 mΩ.
  - **INA226 U1312 (0x46):** +5V_HEAT, the heaters alone (20 mΩ): their measured power (HEAT_PWR_MW), and the
    voltage their mW-to-mA conversion uses.
  - **INA3221 U1310 (0x43):** +2V5 (50 mΩ), +5V_BUCK (20 mΩ), +3V3_DLY (50 mΩ).
  - **INA226 U1420 (0x45):** +2V5_SMP, the samplers' rail (50 mΩ).
  - **TMP1075 U510-U513 (0x4C-0x4F):** four temperatures for monitoring.

  Each INA3221 is identified by its Manufacturer and Die IDs (5449h, 3220h), configured to 7527h (16 averages,
  1.1 ms conversions, continuous: a new average every 106 ms) and checked each cycle; each TMP1075 by its Device ID
  (7500h), on its power-up configuration. A NAK, a wrong ID or an implausible temperature fails that chip's cycle;
  three in a row mark it failed (FAULTS[10-15], STATUS[14], the alert latch; its readings then read 8000h), and
  eight good ones clear it. A chip's readings change only when its whole cycle succeeded.
  - RAIL[0..4] take the INA readings (falling back to the ADC for +5V, +2V5_CML and +3V3); RAIL[5] (the pod's VIO)
    reads 0.
  - RAIL_MA, GNSS_MV, GNSS_MA, POWER_IN_MW (the drone's input power plus USB's, V × I) and TEMP_X hold the rest;
    RAILX_MV and RAILX_MA at 0x110 and 0x120 the new rails; RAIL_BAD at 0x10C which rail is out; FAULTS2 at 0x10E the
    new chips (docs/INTERFACES.md 3.1).
  - **Limits**, two cycles in a row either way, each rail against its loads and its regulator (config.h): +5V
    4.10-5.50 V; the 3.3 V rails (+3V3, +3V3_PLL, +3V3_RF, +3V3_DLY) 3.135-3.465 V; +2V5_CML and +2V5 2.375-2.625 V;
    +1V2 1.14-1.26 V; +1V2_VCCA 1.164-1.236 V; on the drone's power, +5V_BUCK 4.75-5.25 V and VIN 6.0-26.0 V; with a
    USB-C source attached, VBUS 4.36-5.50 V. Into RAIL_BAD and STATUS[6], beside the ADC's 5 ms check of +5V (now also
    4.1 V), +2V5_CML and +3V3.
  - **+2V8_GNSS** outside 2.7-2.9 V while it carries more than 5 mA (the LNAs on, or a fault): STATUS[15]. The
    carrier switches it with S3 (S_GNSS_EN), which the pMCU cannot see, so 0 V at 0 mA is "off" and no fault. Both
    go to the alert latch. Rev A's -3V3 check is gone with its rail; STATUS[13] is reserved and reads 0.
- **The sensors' block** (`src/sensors.c`, `src/sensors_config.h`; CHANGES-ecp5.md 8; served at 0x4200-0x425F): every
  second U1407's channels (Vtune, DET_REF and DET_CLK in dBm, spares; FTUNE, ADC_MV[3], comes from the pMCU's PA6
  since 2026-11-27, every scan), the seven TMP1075s at
  0x58-0x5E and the BME688 (forced mode, its gas heater off, the data sheet's integer compensation); every 20 ms the
  LSM6DSO's acceleration for the vibration RMS over the last second, and once a second its rate and temperature. Vtune
  outside 0.4-2.8 V or a detector outside -30..+15 dBm: SENS_ALARM, STATUS[2], and the latch if CONTROL[11] is set.
- **Band select.** Rev B: each channel has four filter rows between two pSemi PE42540 SP4T switches
  (`gen/bank.py`, drawn by `gen/sch_bands.py`): row A 10-350 MHz, row B 200-1100 MHz, row C 900-1875 MHz and row D
  200-1875 MHz, C and D with GNSS L1 stopped in hardware. The pMCU drives the first switch's V1 and V2; the second
  takes V1 inverted (one 74LVC2G14 gate) and V2 itself. The lines are BAND_A_V1 (PB12), BAND_A_V2 (PC15, a 3 mA
  RTC-domain pin, driving CMOS inputs only), BAND_B_V1 (PB10) and BAND_B_V2 (PC7). The two channels are mirror
  images on the board, so their rows sit on different throws: channel B's levels are channel A's with V1 inverted
  (`gen/bank.py` BAND_CODE). Channel A's lines are pulled up 100 k (row C), channel B's down 100 k (row D). The
  BAND register (0x5A) holds a 2-bit row per channel, A in [1:0] and B in [3:2]; power-on 0x000E (A row C, B row D):

  | Code | Row | Channel A V1, V2 (first / second switch) | Channel B V1, V2 (first / second switch) |
  |---|---|---|---|
  | 0 | A, 10-350 MHz | L, L (RF1 / RF2) | H, L (RF2 / RF1) |
  | 1 | B, 200-1100 MHz | L, H (RF3 / RF4) | H, H (RF4 / RF3) |
  | 2 | C, 900-1875 MHz, GNSS L1 stopped | H, H (RF4 / RF3) | L, H (RF3 / RF4) |
  | 3 | D, 200-1875 MHz, GNSS L1 stopped | H, L (RF2 / RF1) | L, L (RF1 / RF2) |

  `hw_init()` sets each channel's lines to its pulls' level (A's high, B's low) before making them outputs, so
  nothing moves, and `app_init()` drives the same rows again with FF_EN_A/B low. The PE42540s' VDD and control lines
  share +3V3, the pMCU's own rail; VSS_EXT is grounded (the switch's own negative generator: no -3.3 V rail). BAND
  is applied in the main loop (`band_apply()`, `src/app.c`), for each channel whose row changed:
  1. FF_EN_x low (the NB7V52M held in reset through the 74LVC1G08: no RF);
  2. V1, then V2. When both move, V2 follows by `BAND_EDGE_GAP_US` = 40 us: with its internal negative generator
     the PE42540 switches at 25 kHz at most (Table 3, note 1). Meanwhile the switch sits on a third throw; the mute
     covers that;
  3. wait `BAND_SETTLE_US` = 100 us (`hw_delay_us()`, on SysTick). The PE42540 settles to 0.05 dB of final in
     18 us at most after a rising control edge, 45 us after a falling one (14 and 15 us typical);
  4. FF_EN_x back to the level it had; the output gate below then runs as usual.

  The wait happens even if the channel was already muted, because the gate can open on the next pass. Channels
  that change in one write are muted together, wait once and come back together; an unchanged channel is not
  touched. A change mutes a channel for 100-140 us. BAND_DRIVEN (0x5C, read-only, BAND's layout) reports the rows
  the lines now select. The firmware has no detector-based level alarm (DET_A/B are telemetry only); the CAL block
  holds one detector intercept and slope per channel, not per row. The ADL5904 is specified from 10 MHz, so row A's
  readings are inside its specification (rev A's LTC5582 started at 40 MHz).
- **Detectors (rev B: ADL5904).** DET_A/B (0x30, 0x32) = VRMS / slope + intercept, the level at the detector's
  input in 0.01 dBm, with CAL's per-board slope and intercept (defaults 36.5 mV/dB and -35.2 dBm, its Table 1 at
  10 MHz). Specified over -30 to +15 dBm (VRMS 0.19-1.83 V). The tap (220 Ω into 49.9 Ω || the ADL5904) couples
  14.6 dB, so the nominal output reads about -18 dBm and the line is about DET + 14.6 dB. Over 10-1900 MHz the
  data sheet's slope and intercept stay within about 0.3 dB of the 10 MHz pair at -18 dBm.
- **The GNSS timing receiver is not the pMCU's.** Its LNAs, samplers and RX muxes follow S2 (S_RX_SEL) and S3
  (S_GNSS_EN) from the Brain-1's gateware; neither reaches a pMCU pin. The pMCU only reports the LNAs' rail
  (+2V8_GNSS: GNSS_MV, GNSS_MA, STATUS[15]).
- **The hardware heater cut-off.** The four TMP117 ALERT pins are wire-ORed onto THERM_N (PB11, active low), and a
  74LVC1G08 gates each heater PWM with it. At boot, before reading temperatures, the firmware makes sure each
  sensor's EEPROM holds what that needs (`src/tmp117.c`, data sheet 7.5.1.2 and Figure 7-7):
  1. A general-call reset makes every sensor reload its registers from EEPROM.
  2. It reads Configuration, THigh and TLow and compares them with continuous conversion, therm mode (T/nA = 1),
     ALERT active low (POL = 0), CONV 010 / AVG 01, THigh 85.00 °C and TLow 80.00 °C.
  3. For a sensor that differs it sets EUN, writes only the wrong registers, waits 7 ms and polls EEPROM_Busy
     after each.
  4. A second general-call reset locks the EEPROM and reloads, and a read-back verifies.

  The outcome per sensor is in the proposed TMP117_EEPROM register (0x58). A sensor already right is never
  written. So the cut-off works with the pMCU crashed, in reset or in the bootloader. While THERM_N is low the
  firmware sets STATUS[12], latches it (not maskable) and holds its own loops off, so their integrators do not
  wind up against a heater that is not heating and no false heater fault appears.
- **Heaters.** (rp16: THERM_N low also opens the heaters' supply, +5V_HEAT, so its range check waits until the
  heaters are armed and untripped.) Off at power-up until commanded (CONTROL[1] reads 0), unless the CAL block's autostart flag is set
  (CAL_HEAT_AUTO, CAL+0x22 = 0x0001, stored by bring-up once the board is proven). From rp14 the heaters also wait
  for the arm line HEAT_ARM (PA1), which the firmware raises only once the TMP117s' boot check has verified every
  answering sensor's limits (CONTROL[12] overrides; FAULTS[8] and HEAT_STATE[6] say when it is still low). The
  TMP117s are read every 250 ms. HEAT_STATE (0x7A) reports armed, autostart, a loop at its floor or limit, ready to
  map with its grade, the calibration's set point, parked, and the stuck-loop trip (src/regs.h HS_*).
- **REFCLK.** IN_SEL is driven low (IN0) as soon as the PLL is ready, while CONTROL[2] is set; there is no VIO to
  wait for (the pod's 100 ms of VIO good is gone; STATUS[2] reads 0).
- **Output gate.** FF_EN_A/B is high when CONTROL[0] (the host's request) is set, the PLL is locked, there is no
  over-temperature, and warm-up is over. The flip-flops run on AND(TX_EN, FF_EN); TX_EN is the FPGA's ball itself,
  on PA12. STATUS[4] reports both halves.
- **LEDs.**
  - LED_LOCK: on when locked, blinks while it tries.
  - LED_HEAT: on at the set point; slow blink while warming or off it; fast blink on over-temperature, THERM_N
    low, or a sensor or heater fault; off with the heaters disabled.
  - The TX LED is not the pMCU's: TX_EN drives it through its 1 k, so it shows the FPGA's TX_EN directly (not the
    pMCU's half of the gate).
- **The alert latch** (ALERT_LATCH, 0x401A, cleared by writing 1s to it). **ALERT_N is gone** since 2026-11-27 (the
  coordinator's item 4, A1): PA6 is ADC_FTUNE now, and the FPGA polls STATUS and ALERT_LATCH over I2C at 10 Hz
  (gateware/firmware/pmcu.c). A non-empty latch is what a low ALERT_N was. The latch takes:
  - lock loss, if CONTROL[8] is set;
  - zone excursion, if CONTROL[9] is set;
  - the heaters limited by the USB source (STATUS[13]), if CONTROL[10] is set (the default);
  - SENS_ALARM (STATUS[2]), if CONTROL[11] is set (the default);
  - always: over-temperature, a rail out of range, a sensor fault, a heater fault, THERM_N low, a telemetry chip
    missing or failed (FAULTS[15:10], FAULTS2 or SENS_FAULTS), +2V8_GNSS bad with the LNAs drawing current.

  CONTROL[8]-[11] were ALERT_N's masks and keep their bits and defaults; they now gate the latch itself, which is
  `latch AND mask` on every pass, so a cleared bit drops that event at once (as the pin rose at once). STATUS reports
  every condition live either way.
- **Reset by the FPGA** (PMCU_NRST): nothing depends on a long reset. The pins fall to their pulls at once (muted,
  PLL_CE low, IN_SEL open), RESET_CAUSE reads 2 (pin), and the boot starts again. REFCLK and P2C_CLK stop until the
  PLL is back, about 0.3 s after the release.
- **Watchdog.** IWDG at 500 ms. The longest main-loop pass is the PLL's SPI burst (120 words at 4 MHz, about
  0.8 ms).

### The I2C slave never waits

`src/host_i2c_isr.c` handles each STM32 I2C1 event (ADDR, RXNE, TXIS, NACKF, STOPF, errors) in a few instructions.
It uses NOSTRETCH = 0 and SBC = 0, so the hardware ACKs every byte. The protocol (`src/host_slave.c`) follows Opal
Kelly's AVR reference:

- two sub-address bytes, high first;
- the pointer survives a STOP;
- reads may be any length.

The STM32 slave transmitter fetches one byte ahead (RM0444's diagram: "data4 (not sent)"). At the end of a read the
handler sees that byte still in TXDR, steps the pointer back and flushes it, so consecutive reads do not skip a
byte. A read's first 32 bytes are copied when it starts, so a multi-byte register is never torn. Host writes are
staged and committed at the STOP, still in the interrupt, as a few stores plus an event flag. The slow work (SPI,
flash) happens in the main loop. The one exception is saving CAL to flash: the page erase stalls the CPU about
22 ms and stretches SCL for that long. It happens only when the host asks (CONTROL[15]).

Bytes written outside the registers (0x4000-0x41FF), or rejected by a range check, are ACKed and dropped; those
inside the register file count in BAD_WRITES (the ECP5 block at 0x4100 is read-only). ACKing keeps the STM32 out of
byte-control mode and a master's retries off the bus.

## The LMX2572 frequency plan, and what the data sheet does not settle

**This board's plan is the coordinator's (PLAN.md 3.1; `tools/lmx2572_regs.py`):** VCO 5.000 GHz, RFoutA = VCO,
RFoutB = CHDIV 16 = 312.5 MHz (the DCU's refclk, x16 = 5 Gb/s, through the FPGA's MC100EP196B delay), SYSREF off,
SYNC mode for CHDIV's phase. At 5 GHz every reference gives an even N' at its own fPD:

| Reference | fPD | N' | PLL_N | CPG | Loop (`sim/pll_loop.py`) |
|---|---|---|---|---|---|
| 10 MHz | 10 MHz | 500 | 250 | 15 (6.875 mA; 21.9 wanted) | 23 kHz, 59°, 181 fs |
| 25 MHz | 25 MHz | 200 | 100 | 15 (6.875 mA; 8.75 wanted) | 52 kHz, 66°, 144 fs |
| 50 MHz | 50 MHz | 100 | 50 | 7 (4.375 mA) | 64 kHz, 65°, 141 fs |
| 100 MHz | 50 MHz (R = 2) | 100 | 50 | 7 | 64 kHz, 65°, 141 fs |
| **125 MHz, the default** (the drone's LBE-1421) | **62.5 MHz** (R = 2) | 80 | 40 | 6 (3.75 mA; 3.5 wanted) | 68 kHz, 65°, 141 fs |

**The loop's numbers changed on 2026-12-24.** A reviewer found that `sim/pll_loop.py` had the loop gain 2 pi too high. The
plans until then (1.875 mA at fPD 31.25 MHz for 125 MHz) would have given 20 kHz and 190 fs, where this table said 102 kHz
and 151 fs. No part changes. The charge pump is set for 43.75 µA for each unit of N', which gives 64 kHz and the least
jitter with the filter on the board; at 10 and 25 MHz the pump is at its maximum and the loop is narrower. Over VCO4's
spread of Kvco (50 to 73 MHz/V) the margin stays above 55° at every reference. `sim/test_pll_loop.py` holds the model against
the sum written out. All of this is computed; no board has run it.

**125 MHz, the flight reference** (the owner, 2026-12-01; sim/PATH_MODEL.md 11.17.9), at fPD 62.5 MHz (R 2, N 40). The
PLL's in-band floor, -232 + 20 log N' + 10 log fPD, is -116.0 dBc/Hz at 5 GHz, 8 dB below the 10 MHz plan's -108.0. The
pod (3.75 GHz) runs 125 MHz at fPD 62.5 MHz as well. The jitter column is the model's: it scales the LBE-1421's measured
10 MHz phase noise to the carrier; the LBE-1421's own noise at 125 MHz is not measured.

**The doubler stays off.** At 10 MHz it would halve N' (42 kHz, 148 fs). With it, 312.5 MHz is not a multiple of twice
the reference, and the data sheet's figure 170 then calls SYNC unreliable (category 4).

**RFoutB's phase against the reference, not settled.** 312.5 MHz is not a whole multiple of 10, 25, 50, 100 or 125 MHz. By
figure 170 that is category 3, where SYNC is timing-critical and needs the SYNC pin, not category 2 as the register
script says. So the 312.5 MHz clock may come up at a different one of the VCO's 16 cycles after each lock. The eye
setting does not see this, because it repeats every 200 ps; the delay of the bits against the reference would, in steps
of 200 ps. Measure it on the first board: PPS against the loopback, over 20 power cycles.

The SYSREF_DELAY register and its table are kept for the code's interface and do nothing here. The rest of this
section is the pod's (3.75 GHz, SYSREF on RFoutB), kept because the register-level findings carry over.

Three of the requested constraints conflict for two of the references:

- SYSREF needs SYNC mode (7.3.14);
- in SYNC mode, N = N'/2 (section 8.1.8, Table 137);
- N must be an integer.

At fPD 10 MHz N' = 375, and at fPD 50 MHz N' = 75, so N would be 187.5 or 37.5: fractional-N, with a MASH spur at
fPD/2. The plans therefore keep N an integer and change fPD:

| Reference | fPD | N' | PLL_N | CPG (Table 2) | Loop (`sim/pll_loop.py`, fitted filter) |
|---|---|---|---|---|---|
| 10 MHz | **5 MHz** (R = 2) | 750 | 375 | 15 = 6.875 mA (13.75 wanted) | 55.9 kHz, 65.5° margin, 180 fs rms |
| 25 MHz | 25 MHz | 150 | 75 | 4 = 2.5 mA (2.75 wanted) | 95.4 kHz, 61.0°, 162 fs |
| 50 MHz | **25 MHz** (R = 2) | 150 | 75 | 4 | 95.4 kHz, 61.0°, 162 fs |
| 100 MHz | **25 MHz** (R = 4) | 150 | 75 | 4 | 95.4 kHz, 61.0°, 162 fs |

**10 MHz at fPD 5 MHz.** The charge pump would need twice its maximum to keep the designed loop gain. The loop
narrows from 104 to 56 kHz, but jitter barely moves (177 to 180 fs, reference-dominated), so this is acceptable.
The alternative is fPD 10 MHz with fractional N = 187.5, which keeps the designed loop at the price of a fractional
spur at 5 MHz. To switch to it, change `PLANS` in `tools/lmx2572_regs.py`.

**CPG.** Table 2 is not linear in the code: 15 is 6.875 mA, not 9.375. So "CPG = 15 × N/375" would be wrong.
The script picks the code whose current is nearest in ratio.

Not determined from the data sheet text (also printed by `test/test_lmx2572_words.py`):

1. **SYSREF_DIV's encoding.** Table 141 gives the divisions as 4, 6, …, 4098 and R72 has an 11-bit field, but
   Table 80 does not say how codes map to divisions. Used: code 0 for ÷4, which is what the LMX2594 data sheet
   (`datasheets/lmx2594.pdf`, same block and range) states: "0: Divide by 4, 1: Divide by 6, … 2047: Divide by
   4098". To verify on the board: RFoutB = 117.1875 MHz.
2. **Table 140's elided rows.** Taken as the straight line between the listed rows: two neighbouring counters, sum
   63. Every listed row fits, and the LMX2594's R73 text says "two of these must be zero and the other two values
   must sum to 63".
3. **Delay changes while running.** Whether a JESD_DAC change takes effect without a new SysRefReq edge. The
   firmware writes R74 then R73 and does not touch SysRefReq. Verify with the eye search.
4. **OUTA_PWR / OUTB_PWR.** Left at their reset value of 34, to set on the bench.
5. **LDO_DLY.** Left at reset. Table 144 applies only to wake-up from POWERDOWN, which the firmware does not use.

Other choices:

- PFD_DLY_SEL = 0 (Table 3, integer mode, fVCO < 4 GHz).
- FCAL_HPFD/LPFD_ADJ set per fPD (Table 8).
- VCO2 partial-assist start values: equations 5-6 and Table 136.
- OSCin differential (IPBUF_TYPE = 0) with its internal 50 Ω off (IPBUF_TERM = 0, R5 = 0x20C8), the external 100 Ω
  across OSCinP/OSCinM (R108; `gen/sch_signal.py` `pll()`). Until netlist rp17 the LTC6957-1 drove LVPECL into
  OSCin through 100 nF on each leg, with 150 Ω pull-downs at the squarer. From rp17 it is DNP: REF IN, after the
  pad, reaches OSCinP through R180 (0 Ω) and C105, and OSCinM sits at AC ground through R181 and C106; a 3.3 V CMOS
  reference gives about 0.55 V p-p at OSCinP, inside the 0.15-1.0 V p-p the register setting expects
  (build/frozen_hw_rp17/README.txt). The internal 50 Ω on each pin (Table 13) would double-terminate it. Rev A's table had IPBUF_TERM = 1.
- Registers R107-R113 (read-only) are skipped in the write sequence.
- R0 is never written outside a full programming: every R0 write must have FCAL_EN = 1, which recalibrates. That
  is why MUXout stays on lock detect and register read-back is not used.

## Heater loops

Each of the four loops is a PI controller (`src/heater.c`):

- anti-windup by conditional integration, with the integrator clamped to 0..2.5 W;
- a 200 mW/s rate limit on the way up (shutting off is immediate);
- 2.5 W per group (HEATER_GROUP_MAX_MW; 0.500 A × the measured 5 V, capped at 2.5 W);
- the HEATER_MAX_MW total (9 W default and maximum on the drone; less on USB and under F1301's cap), shared by
  scaling.

Loop k regulates TMP117 k: U505, U506, U507, U508 at 0x48-0x4B for loops 1-4. The groups are five 1.5 Ω 2512s and a
BUK98150-55A/CUF N-MOSFET each (Q501-Q504; adopted 2026-12-01, docs/THERMAL.md 11.5; the BSP295 from 2026-11-27, the
BCP56 before): U501 (TLV9064, on +5V_HEAT) drives each gate through 220 Ω, and the 1 Ω source resistor carries the
set point as current (docs/THERMAL.md 11.3). On the frozen 8-layer placement, prop wash at 65 °C in 0 °C air takes
7.75 W of the 9 W cap, no loop at its 2.5 W limit (docs/THERMAL.md 12; the 6-layer layouts of 2026-11-26/27 took
6.7-7.7 W, and 7.5-8.6 W on the first 8-layer placement, with loops 1-2 at 2.5 W).

**The 1.2 Ω strings (opt-in).** `DRONECHIRP_HEATER=1r2 make` (and `make test`) builds with HEATER_STRING_1R2: five
1.2 Ω 2512s, the divider's 7.5 k (0.599 A full scale, HEATER_FS_MA_AT_3V3 599), 3.0 W a group (HEATER_GROUP_MAX_MW
3000), and that string's gains (both sets are in `src/gen/heater_params.h`). The same name selects the schematic
(gen/sch_heat.py) and the thermal model (sim/). It is an option, not for release (the coordinator, 2026-11-27): with the BSP295 its pass devices' junctions
reached 131 °C in the hot-day bound against the single 125 °C line then in force (docs/THERMAL.md 11). With the
BUK98150-55A/CUF and the two-line gate they read 115.8 °C steady (limit 125) and 135.3 °C in the fault bound (limit
150; docs/THERMAL.md 15), so they are eligible on Tj grounds; whether they are fitted is decided at the ECP5's resume
(the coordinator, 2026-12-09: docs/THERMAL.md 11).

**Shutdowns.**

- Over-temperature (any sensor above 85 °C) turns all heaters off and mutes the outputs. It clears after 10 s with
  every sensor below 80 °C. Independently, the sensors' own THERM_N cuts the heater PWMs in hardware at the same
  limits and, from netlist rp16, the heaters' supply +5V_HEAT as well (U1311's OV pins, through U1314).
- A sensor failure turns off that sensor's loop. A failure is 3 NAKs, bus errors or implausible values in a row;
  8 good reads clear it.
- A heater fault turns off that group. A fault is the measured current (PB0-PB2, and PA5 for group 4) differing
  from the command by more than 40 mA + 10 % for 3 s. Toggling CONTROL[1] clears it.

**The PWM.** TIM1 CH1-CH4 on PA8-PA11 at 3.9 kHz with 12-bit resolution, each gated by THERM_N in hardware (a
74LVC1G08; U509 for group 4). The schematic's set-point filter (gen/sch_heat.py) is 16.9 k + 1 µF + 16.9 k + 1 µF ‖
6.81 k (netlist rp15 on; 6.04 k before). That is a gain of 6.81/40.61, so 3.3 V gives 0.553 V across the 1 Ω sense:
0.553 A full scale (HEATER_FS_MA_AT_3V3 = 553), 0.50 A down to +3V3 at 2.98 V, and the firmware caps each group at
its 0.50 A design current (HEATER_GROUP_MAX_MA; the 1.2 Ω strings' 7.5 k: 0.599 A). It has poles at 14.1 and 37.5 Hz
(13.6 and 35.9 Hz with 7.5 k). The full scale scales with the measured VDD and can be overridden per group in CAL. The command is power,
converted to current with the measured 5 V rail. `tools/heater_design.py` computes the filter from the component
values. It checks the full scale against config.h, adds the filter's 15-16 ms of lag to the loop's dead time, and puts
the 3.9 kHz ripple at 12 µA. The closed-loop test's plant runs the same ladder.

**Gains** (`src/gen/heater_params.h` of 2026-12-18, derived in `tools/heater_design.py` from
`build/thermal_layout_ecp5_frozen.json`: the frozen 8-layer placement, `hardware/placement.json`, on the cover's model,
solved in the environment the file records (8 layers, the bridges as measured on the 8-layer board wb_r1, In4 0.3 on
the centre bridge: the routing record's thermal command), which the script applies, or stops if the caller's
differs; `--make-layout` re-solves it. The 1.2 Ω strings' come from the same placement solved for them,
`build/thermal_layout_ecp5_frozen_1r2.json`. Until 2026-12-18 they were t2 #1's as placed in pl_tap4 on 6 layers:
Kp 719.3, 773.6, 628.5, 628.6; docs/THERMAL.md 11):

| Loop | Kp (mW/°C) | Ki (mW/°C/s) | Ti (s) | loop gain (K/W) | dead time (s) | 1.2 Ω: Kp, Ki, loop gain |
|---|---|---|---|---|---|---|
| 1 | 877.6 | 18.85 | 46.6 | 10.0 | 1.6 | 817.5, 17.55, 10.7 |
| 2 | 420.7 | 4.77 | 88.1 | 10.3 | 12.0 | 407.5, 4.62, 10.6 |
| 3 | 646.9 | 11.99 | 53.9 | 10.4 | 3.5 | 663.4, 12.30, 10.2 |
| 4 | 673.1 | 12.24 | 55.0 | 11.4 | 3.8 | 671.4, 12.21, 11.4 |

1. **Steady state.** `sim/thermal_layout.py`'s plate, with the layout file's heaters and sensors patched in as its
   `--show` does, gives each loop sensor's response to a watt in each group's five resistors and in its pass device, per
   case. A group's heat divides by current (the resistors take KR P², KR = 7.5 Ω / (5 V)² = 0.30 per watt; 0.24 with
   the 1.2 Ω strings), so the plant is not linear in P. The script solves the loops' steady state (each at 65 °C, or
   held at 0 or the group limit) and
   reproduces the layout file's per-group powers in all three cases. The cases are the layout file's: the lab with
   the fan and the cover (the calibration), prop wash and the hot day, both covered.
2. **Loop gains** are the incremental gains at the design case's operating point (prop wash, where the groups run
   hardest): 10.0-11.4 K/W (10.2-11.4 with the 1.2 Ω strings).
3. **Dynamics.** The heat capacity scales with the zone's area (C_PER_MM2 × gen/outline.py's ZONE): 36.9 J/K
   (4.0 kJ/(m² K)), split four ways. τ_k = C_k·Meq_kk ≈ 91-105 s, Meq being the response with the heat in equal
   sixths. Loops 1, 3 and 4's sensors are 2.2-5.4 mm from their nearest heater element; over the plate's in-plane
   diffusivity that is 0.4-2.5 s of lag, which with the TMP117's sampling and the set-point filter gives 1.6-3.8 s of
   dead time. Loop 2's sensor is 11.1 mm from its nearest element: 10.8 s of lag and 12.0 s of dead time, so SIMC
   gives it about half the others' Kp and the longest Ti.
4. **Skogestad's SIMC rule** with τ_c = 10 s. On the script's nonlinear 4-node model every case settles within
   ±0.004 °C before its step. The hot day overshoots 0.42 °C on warm-up (0.41 °C with the 1.2 Ω strings). After a
   further 10 °C drop the lab and the hot day still regulate; prop wash does not, its four groups needing more than
   the 9 W total, so no loop holds (the model says so, and `test/test_heater.c` expects it). The warm-up from cold
   peaks at the 9 W total. Both strings alike.

## Tests (`make test`, all on the PC)

| Test | What | Result |
|---|---|---|
| `tools/band_table.py --check` | `test/gen/band_table.h` still matches `gen/bank.py`, and `gen/bank.py` agrees with the PE42540 data sheet | passes |
| `test/unit_tests` (C, ASan + UBSan) | the firmware's portable sources on `test/sim.c` and `test/sim_sensors.c` (fake `board.h` with chip models) and `test/i2c_slave_model.c` (the STM32 I2C slave peripheral, driving the real `host_i2c_isr()`) | 15,806 checks, 0 failures, with either heater string (2026-12-18, the frozen placement's gains; 15,804 on 2026-12-09, 10,665 on 2026-11-27) |
| `test_lmx2572_words.py` | parses `src/gen/lmx2572_regs.h`, replays the words on a register model, decodes the fields | 1,414 checks, 0 failures |

`make check-gen` passes: the LMX2572 words, the heater gains (this board's, from the frozen placement's layout files;
in a fresh clone it needs only `build/pll_loop.json`, which `sim/pll_loop.py` writes for the LMX2572 check) and the
band table. The pod's SmartVIO harness (Opal Kelly's `smartvio-brain.cpp` against the simulated pod) went with the
DNA; so did the DNA tests' 6,000 or so image checks, which is most of the drop from the pod's 15,992.

What the unit tests cover:

- **The host's I2C** (`test/test_slave.c`). The fixed address 0x31 from the first pass, and only there, whatever
  the CC lines read. FAULTS[8] reads 0. ID and VERSION; the DNA's sub-addresses (0x0000, 0x8000) read 0xFF. Every read
  length 1-32 from many offsets across the pod's map, the ECP5 block and past the end. Pointer continuity across
  reads (the prefetched byte), repeated START, one-byte writes, long reads past the snapshot. Writes outside the file
  dropped; the ECP5 block read-only (counted in BAD_WRITES). Handler calls per byte; no model errors.
- **Power** (`test/test_power.c`).
  - The CC classes, read by U1204: every band and either side of each threshold (0.19/0.21, 0.65/0.67, 1.22/1.24 V),
    on CC1 and on CC2 (USB_CC[2]), the higher line winning. At every phase of U1204's 10 ms readings, a 9 ms
    disturbance is ignored and a real change is taken within 25 ms.
  - U1204 itself: about 100 readings a second, one transaction each, set up once. Reset mid-run, it is set up again
    with no class change. Missing or answering wrongly: no class and so no heat on USB, CC_MV 8000h, SENS_FAULTS[3],
    STATUS[14] and the latch, tried once a second, then recovered. Missing from boot.
  - The source: unknown (no heat) before the first cycle; the drone on the first cycle at boot; USB on one reading;
    5.9 V not the drone, 6.1 V the drone after two readings and not one; both connected; the INA226 missing (the
    +5V_BUCK fallback) and both chips missing (USB).
  - USB below 3.0 A (none, default, 1.5 A): no heat, no false heater fault, STATUS[13], and the latch while
    CONTROL[10] is set (cleared, the latch drops it); not set when the host has turned the heaters off.
  - The limiter at 3.0 A, against a VBUS reading averaged over 106 ms:
    - from boot, VBUS never above 2.705 A (2.7018 A in the model, whose I2C transactions take their own byte time:
      CHANGES-ecp5.md 9); converged at 2.675 A with the cap at 5.38 W;
    - no movement over the next minute;
    - ±40 mA of noise every millisecond moves nothing;
    - a +300 mA load step is back under 2.7 A in 320 ms with no oscillation, and the step back down climbs slowly;
    - the host's lower HEATER_MAX_MW takes over (and clears STATUS[13]);
    - the drone unplugged at 7.2 W: 3.04 A for 164 ms, then under 2.7 A;
    - a class drop to 1.5 A: the heaters off in 15 ms;
    - U1309 missing: no heat until it is back.
- **Registers.** Defaults (VERSION 1.0, HEATER_MAX_MW 7200, RAIL[5] 0); telemetry scaling;
  attenuators (including re-sending once +5V, and so +3V3_RF, has been back 250 ms); range checks
  and BAD_WRITES; read-only registers; self-clearing CONTROL bits; REF_HZ; ALERT_LATCH and its masks; BOOT_KEY;
  CAL save, reload and CRC rejection; a 32-bit read that is not torn when the value changes mid-read.
- **LMX2572.** The power-up order: CE only once U410 has read +3V3_PLL in range, at least 120 ms after +5V came up
  (and, without U410, after 250 ms of +5V); no logic pin driven with +3V3_PLL off; +5V lost parks everything within
  the ADC's reaction time; a failed +3V3_PLL LDO alone parks the PLL within one telemetry cycle, with STATUS[6] and
  the latch, and it comes back only after U410 reads the rail again; ≥ 500 µs from CE; RESET then
  R125 … R1, R0). The model computes fVCO = 3.75 GHz and fSYSREF = 117.1875 MHz from the words it receives, for
  all four references. Autodetect from 25/50/100 MHz. No reference, then a reference. The SYSREF delay against
  Table 140 for all 201 steps, two words and no recalibration. Lock loss, short and long. Rail loss. The LTC6957-1
  filter selects and their override.
- **PE43711.** Word, bit order and latch for all 128 states against a shift-register model of Figure 2; the data
  sheet's 12.5 dB example.
- **Band select** (`test/test_band.c`), against a model of the four PE42540s in `sim.c` that reads `gen/bank.py`
  through `test/gen/band_table.h` (first switch on V1/V2, second on V1 inverted and V2, each row's two throws per
  channel, each channel's pulls), not the firmware's table; the tests' own expected levels are the brief's table,
  so firmware, schematic and brief are compared three ways. The model reports the row both switches select (or a
  disagreement), and counts every band-line edge with FF_EN_x high, every FF_EN_x rising less than 45 us after one
  (the PE42540's worst-case settling), and every two edges of a channel less than 40 us apart (its 25 kHz).
  - Power-on: BAND and BAND_DRIVEN read 0x000E; channel A's lines high (pulled up: row C, SW1 RF4, SW2 RF3),
    channel B's low (pulled down: row D, SW1 RF1, SW2 RF2), through `app_init()` with no edge; lines found against
    their pulls (A row A, B row B) are driven back with both channels muted and no fast edge; a reset forgets the
    host's choice.
  - All sixteen pairs of rows: for each, V1/V2 on both channels as the brief's per-channel table, both switches on
    the row the code names, BAND and BAND_DRIVEN equal; an unchanged channel's lines never move. A one-byte write; a
    repeated value moves nothing; the neighbouring registers are untouched.
  - Masking: 0xFFF6 keeps 0110, 0xFFFF keeps 1111, the high byte alone changes nothing, each counted once in
    BAD_WRITES; a write to BAND_DRIVEN is rejected (two bytes counted) and moves nothing.
  - The sequence, with both channels running: row C to row A (both lines fall): FF_EN_A falls first, V1 moves
    first, V2 at least 40 us later, FF_EN_A rises at least 100 us after V2 and within 1 ms of the mute, channel B
    sees no edge; row A to row D moves V1 only and spends no gap. Both channels in one write: both muted before
    either moves, A's V2 40 us after its V1, each back at least 100 us after its last edge. A muted channel still
    waits and is not enabled by the change. No hot switch and no fast edge in any of it; no main-loop pass of
    2 ms or more.
  - Eight changes on both channels in eight back-to-back passes (no time between them but the waits): each
    channel's changes at least 100 us apart and every two edges at least 40 us apart.
  - LED_TX and FILTB removed: TX_EN off and on, the output request off and on, and REF_FILT by hand (including a
    written FILTB 0) move no band line; REF_FILT bit 1 reads 1 and the write is not counted.
  - The model itself catches a line moved under RF, an enable 22 us after a move and two edges 22 us apart, decodes
    Table 5 on both channels with the second switch on the paired throw (RF1-RF2, RF3-RF4), and puts the throw that
    is channel A's row r on channel B's row 3 - r (the mirror).
  - Compile-time checks: `BAND_SETTLE_US` >= 45 us, `BAND_EDGE_GAP_US` >= 40 us, and the first >= the second.
- **Telemetry** (`test/test_monitor.c`), against INA3221 and TMP1075 models on the sim's I2C2 bus (their ID,
  configuration and data registers; the rails, currents and +2V8_GNSS from the rest of the model, the heaters' current
  in the 5 V input; the TMP1075s' 0 °C before their first conversion, and the general-call reset).
  - Every chip identified, both INA3221s configured; RAIL[0..5] within one 8 mV LSB; the currents within one LSB;
    +2V8_GNSS off (0 V, 0 mA), then on (2.80 V within 8 mV, 37 mA within 1); the input power; the four temperatures
    to 0.0625 °C, negative ones too; the heaters' current showing in the 5 V input and the power; STATUS[13] 0.
  - Limits: +2V8_GNSS at 2.60 and 3.00 V with 37 mA sets STATUS[15] and the latch after two cycles, not
    STATUS[6] or [13]; back in range it clears, the latch holds; one bad cycle is tolerated; 2.712 and 2.888 V are
    in, 2.648 and 2.952 V out; 0 V at 0 mA and 1.2 V at 4 mA are no fault, 1.2 V at 8 mA and 0 V at 40 mA are.
    +3V3_RF failing alone: STATUS[6], the attenuators re-sent once U410 reads it back. +2V5_CML at 2.40 V in,
    2.35 V out.
  - A TMP1075 not answering: its FAULTS bit after three cycles, STATUS[14], the latch, 8000h, the others fine;
    cleared after eight good cycles. U411 with a wrong ID: the ADC's +5V and +3V3 in RAIL, 8000h elsewhere
    (GNSS_MV and GNSS_MA included), no GNSS fault even with a bad rail behind it. U410 missing: RAIL[1..2] 0, the
    ADC's +2V5_CML, the PLL up on the 250 ms fallback without an abs-max violation.
  - An INA3221 back at 7127h (a supply glitch): seen and rewritten on the next cycle.
  - The bus shared: both 4 Hz cycles kept, no transaction started over another (the sim counts any), also with
    10 ms transactions that make the two collide; sensbus turns a second owner away.
- **TMP117 EEPROM and THERM_N**, against a sensor model with EEPROM: a reset reloads it, EUN makes writes program
  it (busy 7 ms; writes while busy or during the reset load are counted as violations), and therm mode with its
  hysteresis drives a wire-ORed ALERT.
  - Factory-fresh sensors are programmed: three cells each, locked afterwards, no write while busy. The next boot
    finds them right and writes nothing.
  - A sensor with one wrong cell gets one write, with slow (25 ms) programming exercising the busy poll.
  - A sensor in alert mode with an active-high ALERT is corrected.
  - A missing sensor is reported as absent, and one whose cells will not take as failed (still locked); the rest
    carry on.
  - THERM_N: a sensor above 85 °C cuts the heater power at once. STATUS[12] is set, and the latch takes it with
    both ALERT masks off. The loops hold off with no false heater fault. THERM_N holds through 82 °C (hysteresis)
    and releases at 79 °C; the latch holds until cleared, and regulation resumes.
  - With no pMCU running and the PWMs stuck full on, programmed sensors still cut the heaters; factory ones do not.
- **Application.**
  - No-host behaviour: REFCLK on with the PLL, the alert latch empty, STATUS[2] 0.
  - No VIO gating: IN_SEL driven within 1 ms of PLL ready; CONTROL[2]; REFCLK off with the lock and back; the lock
    loss latched with no VIO.
  - Output gating by request, TX_EN, lock and warm-up.
  - Over-temperature trip, hysteresis and latch (on loop 4's sensor); sensor failure and recovery, including
    U508 (loop 4) now stopping group 4 and no other; heater-open faults on group 3 and group 4 (TIM1 CH4, HEAT4_I
    on IN5 into HEATER_MA3 at 0x5E, FAULTS bit 7).
  - Rails (+5V at 4.2 V in, 4.0 V out; with VDDA off nominal); zone-excursion alert; watchdog gap ≤ 3 ms; main loop
    ≤ 2 ms.
- **Heaters, closed loop.** Through the TMP117 driver, the four loops, the PWM, the set-point filter and the
  current loop into `tools/heater_design.py`'s nonlinear 4-node model (`test/gen/thermal_model.h`: each group's heat
  split by current between its resistors and its pass transistor, diffusion lags): 90 min from cold, then a 10 °C ambient
  drop for 90 min, in the lab, prop wash and hot-day cases.
  - Overshoot 0.004 °C in the lab and prop wash; at most 0.42 °C on the hot day's warm-up (allowed 1.5 °C; 0.13 °C on
    pl_tap4's model). Settled within ±0.004 °C. `make test` and `DRONECHIRP_HEATER=1r2 make test` both pass
    (2026-12-18, the frozen placement's model).
  - After the drop: peak 0.69-0.75 °C and back within ±0.004 °C in the lab and on the hot day. In prop wash the four
    groups would need more than the 9 W, so no loop holds; the model says so and the test expects it.
  - On the hot day loops 1 and 2 regulate under HEATER_FLOOR_MW (42 and 28 mW), so HEAT_STATE reports a loop at its
    floor and "ready to map" does not come: the set point is low for that air (docs/THERMAL.md 14). The test takes its
    expectation from the model's powers against config.h's floor and limit.
  - Total (9 W) and per-group (2.5 W, or 3 W with the 1.2 Ω strings) limits respected; the warm-up peaks at 9.0 W.
    At the set point every group, PWM channel 4 included, carries current, HEATER_MW and HEATER_MA match the model,
    and all four TEMP registers read 65.00 °C.
  - Robust with the lags ×3, or the heat capacity ×0.5 or ×2, in prop wash and in the lab.
  - A 3 W total (HEATER_MAX_MW 3000) is respected, and power steps stay within the 200 mW/s rate limit;
    HEATER_MAX_MW refuses HEATER_MAX_MW_LIMIT + 1.
- **The sensors' block** (`test/test_sensors.c`, against `test/sim_sensors.c`; both shared with the pod). Every
  reading; both ADC parts; Vtune's and the detectors' alarms at their edges, held, masked by CONTROL[11]; a CAL
  intercept; the BME688's integer compensation against the data sheet's floating-point one; the gas heater never run;
  the vibration RMS (122.0 mg for 100 mg at 137 Hz on each axis, 122.5 expected) and IMU_SAMPLES; the IMU's
  configuration restored after a power cycle; each chip missing or wrong, and back; a BME688 that never finishes (it
  found a stall, fixed); the bus shared at 50 Hz.
- **Telemetry, this board's** (`test/test_monitor.c`).
  - Every new channel against the model: the INA226's VIN and current (1.25 mV, 0.25 mA), U1309's VBUS, +1V2 and
    +1V2_VCCA, U1310's +2V5, +5V_BUCK and +3V3_DLY, U411's whole +5V and +3V3 (10 mΩ now), each moving with its rail;
    on USB, VBUS carrying +5V's current, the drone's channels at 0 and unchecked, POWER_IN_MW from USB.
  - Every new limit just inside and just outside both ends (+1V2, +1V2_VCCA, +2V5, +3V3_DLY, +5V_BUCK, VBUS, VIN,
    +5V): its RAIL_BAD bit, STATUS[6] and the latch; back in range, the bit clears and the latch holds. One
    bad cycle tolerated. +5V_BUCK and VIN not checked on USB, VBUS not without a source. RAIL_BAD[12] and [15].
  - The INA226's Die IDs 2260h and 2261h accepted, another refused (FAULTS2[2]); U1309 not answering and U1310 with
    a wrong ID (FAULTS2[0], [1], their rails 8000h, the rest unaffected, recovery after eight cycles); the INA226's
    configuration lost and rewritten.
  - The bus shared with 5 ms transactions (both cycles keep 4 Hz) and 12 ms ones (collisions, the TMP117s keep
    4 Hz, the telemetry's cycles stretch but complete, no overlap).

## What only the board can show

- The INA3221s' and TMP1075s' real readings, and that U410's averaging and the 250 ms cycle catch a failing LDO
  quickly enough; the shunts' and dividers' tolerances (1 % shunts: about 1 % of current).

- The STM32 itself: clocks, GPIO modes, the ADC (calibration, oversampling, DMA, sampling time against the
  dividers' source impedance and ADC_FTUNE's 10 k; FTUNE's reading against a meter on the node), TIM1/TIM2, IWDG, flash erase/program, the bootloader jump, and `hw_delay_us()`'s
  SysTick count (check the band change on a scope: FF_EN_x low across the V1/V2 edges, V2 40 us after V1, and
  100 us from the last edge to FF_EN_x). These compile without
  warnings against ST's headers, and the I2C bit definitions are checked against them at compile time, but none
  has run.
- The I2C1 slave's real timing: clock stretching against the FPGA's bit-banged master (gateware/firmware/hw_soc.c),
  which must honour SCL held low. Also the snapshot at the start of a read (32 bytes, an estimated 40 µs of stretch),
  and the I2C2 master to real TMP117s, including the general call and the EEPROM programming.
- U1204's auto-sequence reading on the real part: two results, one of each line, with their channel IDs. Then the
  CC readings with a real charger (and a PD charger's messages on CC), and VBUS's real sag at 2.7 A through a
  real cable: the 0.25 V allowed in RAIL_VBUS_MIN is an assumption.
- The INA226 and the two new INA3221s on real rails; that the drone input reads 0 V with the LM74800 off.
- That a pMCU reset from PMCU_NRST behaves as the model says (REFCLK back about 0.3 s after release).
- Everything in the LMX2572 list above, lock time, and phase noise.
- The real thermal time constants, and retuning the gains. HEATER_GAIN_PCT scales them without a rebuild. The
  heat capacity behind them (26.4 J/K) is PLAN.md's estimate scaled by area.
- TIM1 CH4 on PA11 and ADC IN5 on PA5 (group 4); that the TPS7A9401s are up within LDO_SETTLE_MS of +5V; that
  the system bootloader, whose SPI1 uses PA4-PA7, leaves PA6 alone. PA6 is its SPI1 MISO and now ADC_FTUNE: driven,
  it would pull the delay chip's FTUNE node through 10 k for as long as the bootloader runs.
- This board's own thermal time constants and gains: until its layout exists the gains are the pod's.
- That THERM_N really cuts the heaters: heat one sensor past 85 °C with a hot-air tool and watch the heater
  currents.
- The detector intercepts and slopes (CAL), per channel: the ADL5904 against a power meter at the tap, on each
  row; and the TMP117 offsets.
- +2V8_GNSS's real reading with GNSS_EN high and low (37-40 mA expected with the eight LNAs on), and the sanity
  flag with the LNAs on.

## Registers added

**On this board** (firmware 1.0): the block at 0x4100 (POWER_SOURCE, USB_CC, HEATER_CAP_MW, SOURCE_CAP_MW, CC_MV,
RAIL_BAD, FAULTS2, RAILX_MV, RAILX_MA) and the changes to the pod's map (STATUS[2] reserved, STATUS[13] USB_LIMIT,
CONTROL[10], FAULTS[8] reserved, RAIL[5] reserved, POWER_IN_MW) are in
[`docs/INTERFACES.md`](../docs/INTERFACES.md) 3.1, with every bit and unit.

**From the pod** (its firmware's additions, now in docs/INTERFACES_POD.md 3.6):

These all sit in offsets 3.2 leaves unused:

| Offset | Name | Meaning |
|---|---|---|
| 0x18 | HEATER_GAIN_PCT | 10-400 %, scales every loop's Kp and Ki (default 100) |
| 0x1A | ALERT_LATCH | the alert events, at their STATUS bit positions ([0] lock lost, [5] zone excursion, [6] rail, [7] over-temperature, [10] sensor, [11] heater, [12] THERM_N; on this board also [2], [13], [14], [15]); what ALERT_N showed until the pin went (2026-11-27): the FPGA polls it; write 1 to clear |
| 0x1C | RESET_CAUSE | 1 power, 2 pin, 4 watchdog, 8 software, 16 other |
| 0x1E | BOOT_KEY | a command key: 0xB007 safe outputs, reset into the system bootloader; 0x0D06 safe outputs, heaters and arm line, then no more watchdog kicks (the reset follows in 500 ms; RESET_CAUSE 4); 0x1DE7 the LEDs flash at 4 Hz for 10 s (identify); anything else counts in BAD_WRITES |
| 0x4A-0x4F | HEATER_MA[0..2] | measured heater currents, groups 1-3, mA (group 4's: 0x5E) |
| 0x50 | FAULTS | [0-3] TMP117 k failed, [4-7] heater k fault, [8] rp14 on: not armed, a TMP117's limits unverified or none answering (the pod's "no valid R_GA"), [9] CAL invalid at boot |
| 0x52 | BAD_WRITES | writes rejected or ignored |
| 0x54 | PLL_STATE | state, and plan index << 8 |
| 0x56 | REF_FILT | [0] FILTA as driven; [1] FILTB, always 1 (strapped high on the board; a written bit 1 is ignored and not counted); [15] 1 = drive [0] as written, 0 = automatic from REF_HZ. Other bits: the write is rejected and counted |
| 0x58 | TMP117_EEPROM | the boot-time EEPROM check, 4 bits a sensor (sensor k in bits 4k+3..4k): 0 not yet checked, 1 already right, 2 programmed and verified, 3 programming failed, 4 no answer |
| 0x5A | BAND | [1:0] channel A's row, [3:2] channel B's: 0 row A (10-350 MHz), 1 row B (200-1100 MHz), 2 row C (900-1875 MHz, GNSS L1 stopped), 3 row D (200-1875 MHz, GNSS L1 stopped); power-on 0x000E (A row C, B row D: the pulls); [15:4] read 0, and a write that sets them still takes [3:0] and counts in BAD_WRITES (as CONTROL). In INTERFACES.md 3.6 |
| 0x5C | BAND_DRIVEN | read-only, BAND's layout: the rows the V1/V2 lines now select (equal to BAND within a main-loop pass) |
| 0x5E | HEATER_MA3 | group 4's measured current, mA (0x4A-0x4F holds groups 1-3 and 0x50 is FAULTS) |
| 0x60-0x69 | RAIL_MA[0..4] | signed mA in RAIL's order: the 5 V input, +3V3_PLL, +3V3_RF, +2V5_CML, the 3.3 V input |
| 0x6A | GNSS_MV | rev B: signed mV, +2V8_GNSS (U411 ch3 bus voltage). Rev A's NEG3V3_MV was here |
| 0x6C | POWER_IN_MW | mW: the 5 V and 3.3 V inputs, V × I |
| 0x6E-0x75 | TEMP_X[0..3] | signed 0.01 °C: TMP1075 U510 (cold end), U511 (bank A), U512 (bank B), U513 (far end) |
| 0x76 | GNSS_MA | rev B: signed mA, +2V8_GNSS's current (U411 ch3, 50 mΩ) |
| 0x78 | BOOT_OPT | this board only: [0] nBOOT_SEL, [1] nBOOT1, [2] nBOOT0, [3] the BOOT0 pin, [7:4] the strap's state (0 ready, 1 waiting: the FPGA must not reset the pMCU, 2 done, 3 failed, 4 refused), [8] the option bytes did not load, [12] HEAT_ARM as driven, [13] WDT_EN as driven (rp15) |
| 0x7A | HEAT_STATE | both boards: [0] armed, [1] autostart stored, [2] a loop at its floor or limit for 10 s, [3] ready to map with [9:8] its grade, [4] the set point off the calibration's by over 0.10 °C, [5] no calibration set point, [6] not armed, [7] parked, [15:12] the stuck-loop trip by group |

The new readings read 8000h while their chip is missing or failed. FAULTS gains [10] U410, [11] U411, [12-15]
U510-U513. ALERT_LATCH also carries [12], THERM_N. STATUS gains five bits, and [13] is reserved:

- [10] sensor fault;
- [11] heater fault;
- [12] THERM_N low: a TMP117 is above 85 °C (until it falls below 80 °C), and the heaters are cut in hardware;
- [13] reserved, reads 0 (rev A: -3V3 out of range; rev B has no negative rail);
- [14] a telemetry chip missing or failed;
- [15] (rev B) +2V8_GNSS outside 2.7-2.9 V while it carries more than 5 mA.

CONTROL gains [15], save CAL to flash (self-clearing). **On this board CONTROL's power-up value is 0x0F04** (CONTROL[10]
and [11], the latch taking the USB limit and SENS_ALARM, added; CONTROL[2] follows the PLL alone): the heaters off
until commanded (0x0F06), unless CAL_HEAT_AUTO is set. CONTROL[12] (rp14 on) arms the heaters although a TMP117's
limits could not be verified; CONTROL[13] (rp15) arms the FPGA's watchdog (WDT_EN, PA0) now, and at power-up it
follows the stored flag CAL_WDT_ARM (CAL+0x28 = 0x0001; bring-up sets it once a production bitstream with the kicker
is in the flash). Since 2026-11-27 CONTROL[8]-[11]
gate what ALERT_LATCH takes, ALERT_N being gone. The CAL block (0x80-0xFF) is laid out in `src/regs.h`:

- magic 0xCA1B;
- per channel, the detector intercept (0.01 dBm) and slope (µV/dB);
- four TMP117 offsets (0.01 °C);
- four heater full-scale currents (mA, 0x92-0x99 in the block: group 4's was free; rp15's ladder: 553 mA, capped
  at the 500 mA design current);
- the slow ADC's two detectors (0x9A-0xA1);
- CAL_HEAT_AUTO (0xA2), CAL_SETPOINT (0xA4: the set point at power-up, 2500-7000), CAL_AT_SETPOINT (0xA6: the
  calibration's set point), CAL_WDT_ARM (0xA8: the FPGA's watchdog armed at power-up);
- CAL_REF_MHZ (0xAA, CAL+0x2A, 2026-12-01; the same offset on both boards): a lab reference in MHz (10, 25, 50, 100
  or 125) that the PLL tries first at power-up, autodetect still running. Anything else, erased 0xFFFF included: the
  default, 125 MHz. A 100 MHz lab reference must be stored here; clear it before flight;
- a CRC-16 at 0xFE.

`tools/swd_regs.py` reads the register image over SWD with no FPGA: it finds regs.c's `img` by its ELF symbol and
reads it with openocd without halting the chip. `make` builds rp16 (the default), `make BOARD_NETLIST=15`, `14` or `13` the
superseded netlists in their own directories.

## Layout

| Path | |
|---|---|
| `src/*.c, *.h` | portable firmware: `app` (supervisor, power source and heater cap, band select), `host_slave` + `host_i2c_isr` (the FPGA's I2C), `regs`, `lmx2572`, `pe43711`, `tmp117`, `monitor` (INA3221s, INA226s, TMP1075s), `sensors` + `sensors_config.h` (the slow ADC, extra TMP1075s, BME688, IMU; the same `sensors.c` as the pod's), `sensbus` (the sensors' bus, shared), `heater`, `telemetry`, `config.h`, `board.h` (the hardware layer's interface) |
| `src/target/` | STM32G071: `hw_stm32.c` (board.h on the registers), `startup_stm32g071.c`, `stm32g071cb.ld`, `main.c` |
| `src/gen/` | generated headers (committed) |
| `tools/` | the generators, and `pod_heater_gains.json` (the pod's heater gains until this board's thermal layout exists) |
| `test/` | host tests, models, `test/gen/` (generated test data) |
| `vendor/` | CMSIS headers (Apache-2.0) |
