# DroneChirp-TXR interfaces: what the Brain-1, the pMCU and the pod's chips say to each other

The one place the schematic, the pMCU firmware (`firmware/`) and the Brain-1 gateware (`gateware/`) agree on.
Rev B, 2026-11-23 (rev A 2026-11-22; docs/REVB.md lists what changed). A change here changes all three; the build will check the schematic's nets against it.

**In DroneChirp-ECP5 this file is a copy of the pod's rev B document (2026-11-23), kept for the pMCU's protocol and
register map (sections 3.2-3.7), which the ECP5's pMCU keeps.** Its hardware facts are the pod's rev B, not this
board's or the pod's RC3. This board's own interfaces are docs/INTERFACES.md, and firmware/CHANGES-ecp5.md lists
where its firmware differs.

## 1. Port B of the Brain-1 (SYZYGY TXR-2), pin by pin

Pin numbers and directions are the SYZYGY specification's (Table 4, TXR-2); FPGA pins are Opal Kelly's pin list
for the Brain-1 (`docs/research/SYZYGY_TXR_FACTS.md` section 2).

| Pin | SYZYGY name | FPGA pin | Pod net | Direction | Use |
|---|---|---|---|---|---|
| 1 | SCL | (SmartVIO controller, PS I2C) | `SZG_SCL` | carrier to pod | I2C: the pMCU's DNA and registers (pull-ups on the carrier) |
| 3 | SDA | | `SZG_SDA` | both | |
| 2 | +5V | | `+5V_SZG` | carrier to pod | the pod's RF regulators and the heaters: about 1.6 A with the heaters at their 6.5 W limit (sim/THERMAL_LAYOUT.md; the DNA's max 5 V load is 1600 mA).  Brain-1: 2.5 A, shared with its USB |
| 40 | +3.3V | | `+3V3_SZG` | carrier to pod | the 2.5 V regulator, the pMCU, sensors, logic (Brain-1: 2 A) |
| 39 | VIO | | `VIO` | carrier to pod | the S-line translators' carrier side, ALERT_N's pull-up, the P2C_CLK bias; **the DNA asks for 3.3 V only** (the gateware's S lines are LVCMOS33; SmartVIO would otherwise pick 1.8 V) |
| 4 | R_GA | | `R_GA` | | 10 kohm 1 % to +3.3 V on the pod, read by the pMCU's ADC (Brain-1 Port B: 0x31) |
| 6, 8 | TX0 P/N | AA3/AB3 (GTP X0Y0) | `TX0_P/N` | carrier to pod | lane 0's bits into flip-flop A (AC-coupled on the pod) |
| 10, 12 | TX1 P/N | W4/Y4 (GTP X0Y1) | `TX1_P/N` | carrier to pod | lane 1's bits into flip-flop B |
| 5, 7 | RX0 P/N | AA7/AB7 | `RX0_P/N` | pod to carrier | **rev B: lane 0's RX mux** (HD3SS3212 U711, DC-coupled: the GTP's termination biases it). `S_RX_SEL` low: flip-flop A's 20 ohm loopback tap (AC-coupled at the tap, as rev A); high: GNSS sampler 0 (antenna 1; docs/gnss_timing/FRONTEND.md I1, I4) |
| 9, 11 | RX1 P/N | W8/Y8 | `RX1_P/N` | pod to carrier | **rev B: lane 1's RX mux** (U811): loopback from flip-flop B, or GNSS sampler 1 (antenna 2) |
| 13, 15 | REFCLK P/N | U9/V9 (MGTREFCLK0_112) | `REFCLK_P/N` | pod to carrier | 117.1875 MHz LVDS, AC-coupled on the pod; off until VIO is good |
| 33, 35 | P2C_CLK P/N | U2/U1 (SRCC) | `P2C_CLK_P/N` | pod to carrier | the same 117.1875 MHz, LVDS, AC-coupled on the pod, then 2 x 49.9 ohm across the pair whose centre is biased at 0.33 x VIO (1.1 V at VIO 3.3 V, inside LVDS_25's input range; FPGA: DIFF_TERM FALSE): with VIO off the bias is 0 V, so nothing reaches the carrier; off until VIO is good |
| 14 | S0 | P1 | `S_TX_EN` | carrier to pod | **TX_EN**: high lets the flip-flops run; pulled down on the pod by **1 k** (the FPGA's configuration pull-ups, up to 330 uA, reach only 0.33 V), so a Brain-1 that is off, configuring or running another design leaves the outputs silent |
| 16 | S1 | M3 | `S_ALERT_N` | pod to carrier | **ALERT_N**: open drain from the pMCU, pulled up to VIO on the pod: low = something the FPGA should read (unlock, over-temperature, a rail out of range (rev B: +2V8_GNSS too; rev A's -3V3 is gone), a telemetry chip missing: the pMCU's ALERT_LATCH says which) |
| 28 | S13 | L5 (MRCC) | `S_PPS` | pod to carrier | **PPS**: the GPSDO's 1PPS, buffered, at VIO |
| 26 | S11 | L4 (MRCC) | `S_PPS_F9P` | pod to carrier | **rev B: the ZED-F9P's TIMEPULSE**, from J901 through a 74LVC1G17 at VIO (U902): labels GPS seconds on the GNSS sample counter (FRONTEND.md I8) |
| 17 | S2 | N1 | `S_RX_SEL` | carrier to pod | **rev B: RX mode**: low (the pod's 10 k pull-down, R907) = loopback, high = GNSS samplers on RX0/RX1 (FRONTEND.md I2) |
| 18 | S3 | N3 | `S_GNSS_EN` | carrier to pod | **rev B: GNSS LNAs on**: high = the eight BGA524N6 on: S3 drives the EN pin of their LP5907-2.8 (U901, +2V8_GNSS) through 2.2 k / 10 k (R902, R903: 2.70 V at EN), and the LNAs' PON pins are tied to their own supply (this row said the divider fed the PON pins until 2026-12-01); low or undriven = off. The gateware's `IO_CTRL[17]` (FRONTEND.md I3) |
| 19-25, 27, 29-32 | S4-S10, S12, S14-S17 | | | | not connected on the pod |
| 34, 36 | C2P_CLK P/N | M2/M1 | | | not connected |
| 37, 38 | RSVD | | | | not connected |
| spine | ground | | `GND` | | |

## 2. Clocks

| Clock | Frequency | From | To |
|---|---|---|---|
| reference in | 10-200 MHz (the LBE-1421's OUT2; 10 MHz was the design case at the fork. **2026-12-01:** 125 MHz in flight, 10 MHz a lab reference; square, or sine +6 to +16 dBm, the LTC6957-1 DNP on both boards) | REF IN SMA | LTC6957-1 (rev B), LVPECL with 150 ohm pull-downs, AC-coupled to the LMX2572's OSCin (100 ohm across it, R108; IPBUF_TERM = 0) |
| bit clock | 3.75 GHz | LMX2572 RFoutA (VCO direct) | ADCLK944: Q0 flip-flop A, Q2 flip-flop B; rev B: Q1 GNSS sampler 0 (U710), Q3 GNSS sampler 1 (U810), the same edges as the transmit flip-flops (docs/gnss_timing/FRONTEND.md I5); each output has a 100 ohm pull-down at the driver |
| transceiver reference | 117.1875 MHz = 3750 / (4 x 2 x 4) | LMX2572 RFoutB in SYSREF continuous mode, delay 0-200 steps of ~5 ps | LMK1D1204: OUT0 `REFCLK`, OUT1 `P2C_CLK`, OUT2 and OUT3 unused (100 ohm across each, its data sheet) |
| GTP PLL | 1.875 GHz = 117.1875 MHz x 16 (N1 = 4, N2 = 4, M = 1), D = 1 | | 3.75 Gb/s, `TXUSRCLK2` = 187.5 MHz for a 20-bit word |

## 3. The pMCU (STM32G071CBU6)

**What the pMCU controls (rev B, firmware 0.2; `firmware/CHANGES-revB.md`).** The PLL, both attenuators, both
filter banks (rows A-D, 3.6), the flip-flops' half of the transmit enable (3.4), the heaters, ALERT_N and the
telemetry. **Not the GNSS timing receiver:** its LNAs, samplers and RX muxes belong to the Brain-1's gateware.
S2 (`S_RX_SEL`) switches the RX muxes and S3 (`S_GNSS_EN`) the LNAs' LP5907 (section 1); neither line reaches a
pMCU pin, and the pMCU has no free pin to read them. Its only view of the receiver is the LNAs' rail, +2V8_GNSS, on
U411 channel 3 (`GNSS_MV`, `GNSS_MA`, STATUS[15]: 3.6). Rev B also removed the -3.3 V rail (the PE42540s make their
own), so STATUS[13] is reserved.

### 3.1 I2C on the SYZYGY bus

The pMCU answers at the DNA address its R_GA divider gives (0x30-0x3F; 0x31 on the Brain-1's Port B), with
two-byte sub-addresses, high byte first, 1-32 bytes per transaction (SYZYGY DNA specification 2.2):

| Sub-address | What | Access |
|---|---|---|
| 0x0000-0x0005 | DNA firmware registers: firmware major, minor; DNA major, minor; DNA EEPROM size high, low | read |
| 0x8000-0x8FFF | the DNA image (header, CRC, strings) | read |
| 0x9000-0x9FFF | reserved by the DNA spec (the reference firmware's sequencer) | |
| **0x4000-0x40FF** | **the pod's registers** (below) | read / write |

**Band changes** (`BAND`, 3.6).  Rev B: each channel has four filter rows, A-D, between two pSemi PE42540 SP4T
switches (`gen/bank.py`, drawn by `gen/sch_bands.py`); the pMCU drives the first switch's V1 and V2, and the second
takes V1 inverted (one 74LVC2G14 gate) and V2 itself.  The channels are mirror images on the board, so each row has
its own levels per channel (3.6).  A write to `BAND` is ACKed and stored at its STOP like any other; the main loop
applies it on its next pass, normally within 1 ms (`firmware/src/app.c`, `band_apply()`).  For each channel whose
row changed:

1. FF_EN_x goes low: the flip-flop is held in reset (3.4), so no RF reaches the switches while they move;
2. BAND_x_V1 takes the row's level, then BAND_x_V2 (table in 3.6).  When both move, V2 follows V1 by 40 us: with
   its internal negative generator (VSS_EXT grounded) the PE42540 switches at 25 kHz at most (Table 3, note 1).
   Meanwhile the switches sit on a third throw; the mute covers it;
3. the pMCU waits 100 us after the last edge.  The PE42540 settles to 0.05 dB of final in 18 us at most after a
   rising control edge and 45 us after a falling one (14 and 15 us typical, -40 to +85 C: Table 3);
4. FF_EN_x returns to the level it had, and the output gate (CONTROL[0], VIO, lock, temperature) carries on.

The wait happens even when the channel was already muted.  Channels changed in one write move together, with one
wait; the other channel is not touched.  `BAND_DRIVEN` reports the rows once driven.  The host needs no sequence of
its own (TX_EN and CONTROL[0] may stay on), but the 100-140 us of reset reach that lane's loopback, which loses lock
and re-acquires: clear its counters after a band change (3.7).  The PE42540's VDD and its control lines share
+3V3, the pMCU's own rail (its control inputs' maximum is 4 V).

### 3.2 The pod's registers (sub-address 0x4000 + offset; little-endian; writes take effect at once)

| Offset | Name | Bits | Meaning |
|---|---|---|---|
| 0x00 | `ID` | 32 | 0x44434852 ("DCHR") |
| 0x04 | `VERSION` | 16 | firmware version (major.minor) |
| 0x06 | `STATUS` | 16 | [0] PLL locked, [1] reference present, [2] VIO good, [3] REFCLK enabled, [4] outputs enabled (both enables), [5] zone at set point (all four loops within 0.2 C), [6] a rail out of range (+5V, +3V3_PLL, +3V3_RF, +2V5_CML or the 3.3 V input: the ADC's check and the INA3221s', 3.6), [7] over-temperature (any sensor > 85 C: heaters off, outputs muted), [8] TX_EN from the FPGA, [9] warm-up in progress |
| 0x08 | `CONTROL` | 16 | [0] output enable request (the pMCU's half of the flip-flop enable), [1] heaters on, [2] REFCLK enable override (1 = follow VIO-good, the default), [3] PLL re-program, [4] PLL SYNC pulse, [8] ALERT_N on lock loss, [9] ALERT_N on zone excursion |
| 0x0A | `REF_HZ` | 32 | the reference frequency the PLL is programmed for (125000000 default since 2026-12-01, the drone's LBE-1421; 10000000 before); writing re-programs it |
| 0x0E | `SYSREF_DELAY` | 16 | 0-200: the transceiver reference's delay, ~5 ps a step (the eye search writes this) |
| 0x10 | `ATTEN_A` | 16 | channel A's attenuation in 0.25 dB steps, 0-127; power-up 127 |
| 0x12 | `ATTEN_B` | 16 | channel B's, the same |
| 0x14 | `SETPOINT` | 16 | the zone's set point in 0.01 C (6500 default) |
| 0x16 | `HEATER_MAX_MW` | 16 | the four groups' total power limit, mW (6500 default and maximum: 1.6 A from 5 V with the rest of the pod) |
| 0x20-0x27 | `TEMP[0..3]` | 4 x 16 | the TMP117s in 0.01 C: [k] is loop k+1's sensor, U505-U508 at 0x48-0x4B (placed by sim/THERMAL_LAYOUT.md's four-group layout; U508 was the PLL's logger) |
| 0x28-0x2F | `HEATER_MW[0..3]` | 4 x 16 | each group's commanded power, mW |
| 0x30-0x33 | `DET_A`, `DET_B` | 2 x 16 | signed: the level at each channel's ADL5904 in 0.01 dBm, VRMS / slope + intercept (defaults 36.5 mV/dB and -35.2 dBm, its 10 MHz figures; calibrated per board in the lab, `CAL`).  Specified over -30 to +15 dBm (VRMS 0.19-1.83 V); nominal output about -18 dBm.  The tap couples 14.6 dB, so the line there is about DET + 14.6 dB (3.6) |
| 0x34-0x3F | `RAIL[0..5]` | 6 x 16 | mV: +5V, +3V3_PLL, +3V3_RF, +2V5_CML, +3V3, VIO.  [0] and [4] from U411 and [1]-[3] from U410 (the INA3221s, 3.6) while those answer; else [0], [3], [4] from the pMCU's ADC (+3V3 as VDDA, from VREFINT) and [1], [2] read 0.  VIO always from the ADC |
| 0x40 | `UPTIME_S` | 32 | seconds since power-up |
| 0x44 | `PPS_COUNT` | 32 | PPS edges seen by the pMCU |
| 0x48 | `LOCK_LOSSES` | 16 | PLL unlock events since power-up |
| 0x80-0xFF | `CAL` | | per-board calibration (detector intercepts and slopes, sensor offsets, the four groups' full-scale currents), kept in flash |

### 3.3 Pins (STM32G071CBU6, UFQFPN-48; alternate functions from `gen/pintables.py`, DS12232 rev 5)

| Pin | Port | Function | Net | Notes |
|---|---|---|---|---|
| 45, 46 | PB6, PB7 | I2C1 SCL, SDA (AF6), slave | `SZG_SCL`, `SZG_SDA` | the SYZYGY bus; pull-ups on the carrier.  PB6/PB7 so the STM32's I2C bootloader (I2C1 on PB6/PB7 only) answers on this bus: firmware updates from the Brain-1 |
| 25, 26 | PB13, PB14 | I2C2 SCL, SDA (AF6), master | `SNS_SCL`, `SNS_SDA` | the four TMP117s at 0x48-0x4B (the loops), the INA3221s U410 at 0x40 and U411 at 0x41, the TMP1075s U510-U513 at 0x4C-0x4F (telemetry, 3.6); 4.7 k pull-ups to +3V3.  One transaction at a time (`firmware/src/sensbus.c`) |
| 39 | PD1 | SPI2 SCK (AF1) | `SPI_SCK` | the LMX2572 and both PE43711s |
| 27 | PB15 | SPI2 MOSI (AF0) | `SPI_MOSI` | |
| 41 | PD3 | SPI2 MISO (AF1) / GPIO | `PLL_MUXOUT` | the LMX2572's MUXout: lock detect, or register read-back |
| 38 | PD0 | GPIO out | `PLL_CSB` | the LMX2572's chip select, idle high (10 k pull-up to +3V3_PLL, so nothing feeds the PLL while its rail is off).  The firmware raises PLL_CE and drives the SPI only while U410 reads +3V3_PLL within 3.135-3.465 V, in a reading taken 120 ms or more after +5V (the LDO's input) came into range; if U410 does not answer, once +5V has been in range for 250 ms.  The first +5V ADC scan out of range (every 5 ms) parks them; a U410 reading out of range parks them within one telemetry cycle (250 ms).  The attenuators' SPI waits likewise for +3V3_RF |
| 40 | PD2 | GPIO out | `ATTA_LE` | channel A's PE43711 latch, idle low (10 k pull-down) |
| 42 | PB3 | GPIO out | `ATTB_LE` | channel B's, idle low |
| 43 | PB4 | GPIO out | `PLL_CE` | the LMX2572's chip enable: 100 k pull-down, so it stays powered down until the pMCU runs |
| 44 | PB5 | GPIO out | `PLL_SYNC` | the LMX2572's SYNC pin (phase synchronisation) |
| 47 | PB8 | GPIO out | `PLL_SYSREFREQ` | the LMX2572's SysRefReq pin (starts the continuous SYSREF) |
| 48 | PB9 | GPIO, three-state | `REFBUF_SEL` | the LMK1D1204's IN_SEL: **left high-impedance (input mode, the reset state) its outputs are static**; driven, it selects the input.  So `REFCLK` and `P2C_CLK` stay off until the pMCU sees VIO good |
| 8 | PF0 | GPIO out | `FF_EN_A` | the pMCU's half of channel A's enable (AND with `TX_EN`: both high = run), 100 k pull-down |
| 9 | PF1 | GPIO out | `FF_EN_B` | channel B's |
| 28, 29, 32, 33 | PA8, PA9, PA10, PA11 | TIM1 CH1-CH4 PWM (AF2) | `HEAT1_SET`, `HEAT2_SET`, `HEAT3_SET`, `HEAT4_SET` | the four heater groups' current set points, each through a 74LVC1G08 gated by THERM_N (U509 for group 4) and a 2-pole RC filter (group 4: U501 unit D, Q504).  PA11 was S_ALERT_N |
| 34 | PA12 | GPIO in | `TX_EN_3V3` | the FPGA's `TX_EN`, translated; 10 k pull-down |
| 37 | PA15 | TIM2 CH1 input capture (AF2) | `PPS_3V3` | the buffered PPS |
| 1, 2 | PC13, PC14 | GPIO out (3 mA RTC-domain pins) | `LED_LOCK`, `LED_HEAT` | 1 k to each LED.  The TX LED is not the pMCU's: `TX_EN_3V3` drives it through its 1 k, so it shows TX_EN directly |
| 3 | PC15 | GPIO out (3 mA RTC-domain pin) | `BAND_A_V2` | channel A's V2, to both of its PE42540s (V2 is not inverted for the second); drives CMOS inputs only; **100 k pull-up** (with `BAND_A_V1`: H H, channel A's row C, until the pMCU runs).  Was LED_TX |
| 11 | PA0 | ADC IN0 | `R_GA` | the geographical address (10 k pull-up on the pod, the carrier's R_GA down) |
| 12 | PA1 | ADC IN1 | `VIO_MON` | VIO through 10 k / 10 k |
| 13 | PA2 | ADC IN2 | `DET_A_ADC` | channel A's ADL5904 VRMS (`DET_A`, 0.19-1.83 V over its range), through 1 k (the bootloader may drive PA2 as USART2 TX: 1 k keeps that to about 3 mA into the detector's output) |
| 14 | PA3 | ADC IN3 | `DET_B_ADC` | channel B's, through 1 k (bench check: the bootloader with PA3 low) |
| 15 | PA4 | ADC IN4 | `MON_5V` | +5V (after the fuse) through 20 k / 10 k |
| 16 | PA5 | ADC IN5 | `HEAT4_I` | group 4's sense resistor (1 ohm: 0-0.4 V), as HEAT1-3_I.  Was MON_3V3_PLL |
| 17 | PA6 | GPIO, open drain | `S_ALERT_N` (via the S1 line) | 10 k pull-up to VIO on the pod.  Was MON_3V3_RF (ADC IN6, no longer scanned).  PA6 is also the system bootloader's SPI1 MISO (AF0): check on the bench that the bootloader leaves it alone |
| 18 | PA7 | ADC IN7 | `MON_2V5_CML` | through 10 k / 10 k |
| 19, 20, 21 | PB0, PB1, PB2 | ADC IN8-10 | `HEAT1_I`, `HEAT2_I`, `HEAT3_I` | groups 1-3's sense resistors (1 ohm: 0-0.4 V) |
| 22 | PB10 | GPIO out | `BAND_B_V1` | channel B's first PE42540's V1 (its second's through one 74LVC2G14 gate, inverted: `BAND_B_V1N`); **100 k pull-down** (with `BAND_B_V2`: L L, channel B's row D, until the pMCU runs; codes in 3.6).  Was a spare ADC input (IN11), no longer scanned |
| 35, 36 | PA13, PA14 | SWDIO, SWCLK | `SWDIO`, `SWCLK` | Tag-Connect TC2030 |
| 10 | PF2 | NRST | `NRST` | Tag-Connect; 100 nF to ground |
| 30 | PC6 | GPIO out | `REF_FILTA` | the LTC6957-1's FILTA (10 k pull-up: high at reset; the -1, LVPECL out, replaced rev A's -2 with the same filter pins).  FILTB is strapped high by its own 10 k, so FILTB/FILTA H/H = 50 MHz input bandwidth (10 MHz sine), H/L = 160 MHz (FILTA low, for 100 MHz and up) |
| 31 | PC7 | GPIO out | `BAND_B_V2` | channel B's V2, to both of its PE42540s; **100 k pull-down**, as `BAND_B_V1`.  Was REF_FILTB |
| 23 | PB11 | GPIO in | `THERM_N` | the four TMP117 ALERTs wired together (10 k up): low = a sensor over its EEPROM limit (85 C).  It also gates all four heater PWMs in hardware |
| 24 | PB12 | GPIO out | `BAND_A_V1` | channel A's first PE42540's V1 (its second's inverted, `BAND_A_V1N`); **100 k pull-up**, as `BAND_A_V2` |
| 4, 5, 6 | VBAT, VREF+, VDD/VDDA | | `+3V3` | 100 nF at each, 1 uF at VDD |
| 7, EP | VSS | | `GND` | |

### 3.4 The flip-flops' enable and bias (the schematic's arithmetic)

The NB7V52M's D, CLK and R inputs and their termination pins (VTD, VTD-bar, VTCLK, VTCLK-bar, VTR) share one bias,
49.9 ohm over 150 ohm from +2V5_CML = 1.88 V (inside VCMR 1.05-2.45 V), decoupled 100 nF.  Its 37 ohm source keeps the
data sheet's worst-case input currents (+-250 uA a pin, six pins) to 0.06 V; it costs 12.5 mA a flip-flop.  R sits on
the bias; R-bar is driven single-ended (data sheet: Vth on the complementary input, VIH >= Vth + 100 mV, VIL <= Vth -
100 mV, swing 200-1200 mV) with VTR-bar left open: 1 k to +2V5_CML and 1.2 k from the output of a 74LVC1G08 (TX_EN_3V3
AND FF_EN_x, on +2V5_CML).  Gate low: R-bar = 1.36 V, 0.52 V below R (reset, Q low, no RF); gate high: 2.50 V, 0.62 V
above (run); swing 1.14 V; 545 ohm source (0.14 V at 250 uA).  (An earlier draft fed R-bar's 50 ohm termination
from the shared bias, which the gate would have pulled to 0.4 V; the next used 22 k / 16.9 k and 1 k / 2.7 k, which
the pin audit showed the input currents could move by volts.)

### 3.5 Thermal cut-off in hardware

THERM_N is the wire-OR of the four TMP117 ALERT outputs.  The pMCU writes each sensor's EEPROM once (therm mode,
THIGH 85 C, TLOW 80 C, active low, continuous conversion), and from then on the sensors alone hold THERM_N low above
85 C.  Each of the four heater PWMs passes a 74LVC1G08 (PWM AND THERM_N; U509 for group 4) before its filter, so the
cut-off works with the pMCU crashed, in reset (the PWM pins float, 4.7 k holds the set points at 0 V) or in its
bootloader (which may drive PA9 and PA10 high).

### 3.6 Register additions (the firmware's, accepted)

| Offset | Name | Meaning |
|---|---|---|
| 0x18 | `HEATER_GAIN_PCT` | scales all four loops' gains, 10-400 % |
| 0x1A | `ALERT_LATCH` | the events behind ALERT_N; write 1 to clear |
| 0x1C | `RESET_CAUSE` | power, pin, watchdog, software |
| 0x1E | `BOOT_KEY` | write 0xB007 to enter the STM32's I2C bootloader |
| 0x4A-0x4F | `HEATER_MA[0..2]` | measured heater currents, groups 1-3, mA (group 4's is at 0x5E: 0x50 was taken) |
| 0x50 | `FAULTS` | [0-3] TMP117 k failed, [4-7] heater group k's current does not follow its command, [8] no valid R_GA, [9] CAL invalid at boot, [10] U410, [11] U411, [12]-[15] U510-U513 missing or failed (no answer, a wrong ID register, or three bad cycles in a row; eight good ones clear it) |
| 0x52 | `BAD_WRITES` | rejected or ignored writes |
| 0x54 | `PLL_STATE` | PLL state and plan index |
| 0x56 | `REF_FILT` | [0] the LTC6957-1's FILTA as driven; [1] FILTB, always 1 (strapped high on the board: a written bit 1 is ignored, not counted); [15] 1 = drive [0] as written, 0 = automatic from REF_HZ (the data sheet picks the filter by the input's slew rate).  Other bits: the write is rejected and counted |
| 0x58 | `TMP117_EEPROM` | 4 bits per sensor: 0 not yet checked, 1 already right, 2 programmed and verified, 3 programming failed, 4 no answer |
| 0x5A | `BAND` | [1:0] channel A's row, [3:2] channel B's: 0-3 = rows A-D (table below); power-on **0x000E**, A on row C and B on row D (the pulls' state: A's up, B's down; both rows stop GNSS L1).  [15:4] read 0; a write that sets them still takes [3:0] and counts in `BAD_WRITES`, as `CONTROL` does.  Applied as in 3.1 |
| 0x5C | `BAND_DRIVEN` | read-only, `BAND`'s layout: the rows the V1/V2 lines now select (equal to `BAND` within a main-loop pass) |
| 0x5E | `HEATER_MA3` | group 4's measured current, mA (HEAT4_I) |
| 0x60-0x69 | `RAIL_MA[0..4]` | signed mA, `RAIL`'s order: the 5 V input (heaters included), +3V3_PLL, +3V3_RF, +2V5_CML, the 3.3 V input |
| 0x6A | `GNSS_MV` | **rev B:** signed mV, +2V8_GNSS (the GNSS LNAs' LP5907, U901), U411 channel 3's bus voltage.  0 while S3 holds the LNAs off.  Rev A had `NEG3V3_MV` here (the -3V3 rail, gone) |
| 0x6C | `POWER_IN_MW` | mW: the pod's input power, 5 V and 3.3 V, V x I |
| 0x6E-0x75 | `TEMP_X[0..3]` | signed 0.01 C, the TMP1075s: [0] U510 the cold end by the regulators, [1] U511 under channel A's filter bank, [2] U512 under channel B's, [3] U513 the far end beside OUT A.  Monitoring only |
| 0x76 | `GNSS_MA` | **rev B:** signed mA, +2V8_GNSS's current (U411 channel 3, R901 50 mohm: 0.8 mA LSB).  About 37-40 mA with the eight BGA524N6 on, 0 off |

**Telemetry** (`firmware/src/monitor.c`).  On the sensors' I2C bus, read every 250 ms (each INA3221 channel's average
is renewed every 106 ms); every reading of a chip that is missing or failed reads 0x8000:

| Chip | Address | Channel | Measures | Shunt |
|---|---|---|---|---|
| INA3221 U410 | 0x40 | 1, 2, 3 | +3V3_PLL (U404), +3V3_RF (U405), +2V5_CML (U406): bus voltage at IN-, the rail itself | 50 mohm each (40 uV LSB: 0.8 mA) |
| INA3221 U411 | 0x41 | 1 | the 5 V input, heaters included | 20 mohm (2 mA) |
| | | 2 | the 3.3 V input | 50 mohm |
| | | 3 | **rev B:** +2V8_GNSS, the GNSS LNAs' rail (`ISNS_GNSS` to `+2V8_GNSS` across R901 on the GNSS sheet) | 50 mohm (0.8 mA) |
| TMP1075 U510-U513 | 0x4C-0x4F | | temperature, 0.0625 C, +-1 C max; ALERT not connected | |

- **Configuration.** INA3221: all three channels, 16 averages, 1.1 ms bus and shunt conversions, continuous
  (7527h), checked every cycle and rewritten if a chip has lost it. TMP1075: its power-up configuration.
- **Present.** INA3221 Manufacturer ID (FEh) 5449h and Die ID (FFh) 3220h; TMP1075 Device ID (0Fh) 7500h.
- **Limits** (STATUS[6] and the alert latch, two cycles in a row either way, beside the ADC's 5 ms check of +5V,
  +2V5_CML and +3V3): +3V3_PLL, +3V3_RF and the 3.3 V input 3.135-3.465 V, +2V5_CML 2.375-2.625 V (+-5 %), the
  5 V input 4.5-5.5 V.
- **+2V8_GNSS** (rev B): bad when it carries more than 5 mA (the LNAs on, or a fault) and reads outside 2.7-2.9 V,
  two cycles in a row either way: STATUS[15] and the alert latch.  The carrier switches the rail with S3, which the
  pMCU cannot see, so 0 V at 0 mA is "off", not a fault; a dead LDO with S3 high looks the same, and only the
  gateware, which drives S3, can tell the two apart (`GNSS_MV`, `GNSS_MA`).
- **-3V3** (rev A only): gone with the ADRF5040s and the LM2776.  STATUS[13] is reserved and reads 0.
- **A chip missing or failed:** its FAULTS bit, STATUS[14], the alert latch.

**The rows (rev B).**  The codes mean the same row on both channels, but the two channels are mirror images on the
board (`gen/bank.py` CHANNELS, CODE, PULL, BAND_CODE), so their rows sit on different throws: channel B's levels
are channel A's with V1 inverted.  PE42540 Table 5 (V1 V2): L L RF1, H L RF2, L H RF3, H H RF4; the second switch
takes V1 inverted and V2 the same, so each row meets it on the throw paired with its first (RF1-RF2, RF3-RF4).  The
pulls leave channel A on row C and channel B on row D with no firmware running; the firmware starts there too.

| Code | Row | Filter | Channel A: V1, V2 (first / second switch) | Channel B: V1, V2 (first / second switch) |
|---|---|---|---|---|
| 0 | A | 10-350 MHz (LC + LFCG-360+) | L, L (RF1 / RF2) | H, L (RF2 / RF1) |
| 1 | B | 200-1100 MHz (LC + LFCG-1200+) | L, H (RF3 / RF4) | H, H (RF4 / RF3) |
| 2 | C | 900-1875 MHz, GNSS L1 stopped (LC + B8666 + N016MD9S + B8666 + LFCG-1800+) | H, H (RF4 / RF3) | L, H (RF3 / RF4) |
| 3 | D | 200-1875 MHz, GNSS L1 stopped (LC + N016MD9S x 2 + LFCG-1800+) | H, L (RF2 / RF1) | L, L (RF1 / RF2) |
| pulls | | | 100 k up (PB12, PC15): row C | 100 k down (PB10, PC7): row D |

STATUS gains [10] sensor fault, [11] heater fault, [12] THERM_N low, [13] reserved (rev A: -3V3 out of range; reads
0), [14] a telemetry chip missing or failed, [15] (rev B) +2V8_GNSS out of range with the LNAs drawing current.  All
of [6], [7], [10]-[12], [14] and [15] are always in the alert latch (two 2-bit rows would not have fitted in
STATUS: hence `BAND_DRIVEN`).  CONTROL [15] saves the calibration to flash; CONTROL resets to 0x0306.  REF_HZ
accepts 10, 25, 50 and 100 MHz (and 125 MHz, the default, since 2026-12-01: the pod's fPD 62.5 MHz, N 30; this
board's own plans are in firmware/README.md).  The PLL in SYSREF (SYNC) mode halves N: a 10 MHz reference compares at 5 MHz
(N = 375 at the doubled rate; the loop narrows to 56 kHz, 65 deg, ~180 fs); 25-100 MHz references compare at
25 MHz (firmware/README.md).

**The detectors (rev B: ADL5904).**  Specified from DC to 6 GHz with a 10 MHz column, so row A's 10 MHz content is
now inside its specification (rev A's LTC5582 started at 40 MHz).  The tap is 220 ohm from the line into
49.9 ohm || the ADL5904: 14.6 dB of coupling and about -18 dBm at the detector for the nominal output
(`sim/consigned_parts/README.md`), inside its -30 to +15 dBm.  `DET_x` = VRMS / slope + intercept, with the 10 MHz
figures by default (36.5 mV/dB, -35.2 dBm, Table 1 at 25 C over -25 to -10 dBm).  Over 10-1900 MHz its slope runs
33.9-36.8 mV/dB and its intercept -34.7 to -36.8 dBm, so that one pair reads any row within about 0.3 dB at
-18 dBm; `CAL` still holds one intercept and slope per channel, not per row.  Any level alarm built on them should
use per-row thresholds.  The firmware itself raises no alarm on them.  The envelope comparator (Q, VIN-) is unused
and reaches no pMCU pin.

### 3.7 Gateware notes (accepted)

- P2C_CLK's 2 x 49.9 ohm at the pod is a source termination; the FPGA end is unterminated (DIFF_TERM FALSE).
- Each lane's TXUSRCLK comes from its own MMCM at 8:5 to the reference: each reset may land a lane in one of five
  phases, 4 bits apart (to measure on the bench; a 16-bit datapath would remove it).  One SYSREF_DELAY serves both
  flip-flops: the eye search takes the window where both lanes are clean.
- The eye search is Linux software through the pMCU (the fabric cannot reach the SYZYGY I2C bus): a start-up script.
- A muted flip-flop returns all zeros to its lane's checker: read "not locked" as "muted?" first.
- The loopback tap is ahead of the band switches, so the row does not change what the receiver sees; the pattern
  does.  A row-A pattern (10-350 MHz) has few transitions (`build/pattern_lb_6000.txt`, written for rev A's
  10-250 MHz filter: 430 in 6000 bits, runs up to 59 bits; 10 MHz content allows runs up to 187 bits at 3.75 Gb/s).
  DS187 Table 93 gives the GTP receiver's run length (CID) as 512 UI maximum; UG482 gives no figure, and its CDR settings
  are qualified only for scrambled/PRBS and 8B/10B data (Tables 4-13 to 4-15).  With TX and RX on one reference, the
  gateware should acquire on a transition-rich pattern, then hold the CDR (RXCDRHOLD = 1, RXCDROVRDEN = 0: UG482 "RX
  CDR Lock to Reference", p. 144) while a row-A pattern plays, or skip the check (`gateware/README.md` section 9,
  item 10).

## 4. The Brain-1's gateware (sketch; `gateware/` will hold it)

| Block | Does |
|---|---|
| two GTP lanes, raw | 3.75 Gb/s from the 117.1875 MHz reference, TX buffer bypassed, 20-bit words |
| pattern RAMs | 6000 bits a lane (300 words), written from Linux over AXI; two patterns or one shared |
| loopback checkers | each lane's receiver against its own pattern, any rotation: error counts and the alignment found |
| PPS time tag | `S_PPS` sampled on `P2C_CLK` (8.5 ns) and finer by an ISERDES; the pattern's bit position at each edge |
| enables | `S_TX_EN`; `S_ALERT_N` as an interrupt to Linux |
| eye search (Linux) | step `SYSREF_DELAY` 0-200 through the pMCU, read the loopback errors at each, set the middle of the widest error-free window |
