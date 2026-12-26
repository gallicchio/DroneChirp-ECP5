# Telemetry, test access and self-measurement, on both boards (2026-11-25, Prompt 40)

Jason: "we want as much I2C telemetry (voltages, currents, clocks, etc) as is reasonable for bring up, debugging, and
remote drone operation and logging. MMCX or, if necessary, U.FL test points are also helpful. If having onboard slow or
fast ADCs or DACs would really help with bring up or remote operation, have those on board too. Don't be afraid to
rethink things and do a major architectural or PCB rework or rerouting."

This file specifies the additions. The same file is in ~/pcbs/DroneChirp-TXR/docs/TELEMETRY.md. **E** marks the
ECP5 board, **P** the Brain-1 pod, **both** both. What already exists stays: INA3221s, INA226 (E), TMP117 x4, TMP1075 x4,
ADL5904 output detectors, LMX2572 lock on MUXout, heater currents, and every rail on a monitor.

## 1. What each addition is for

| # | addition | boards | for |
|---|---|---|---|
| 1 | **The reference, counted.** LTC6957-1's second output (OUT2, now shut down) is turned on. **E:** AC-coupled LVPECL into an FPGA clock-capable LVDS pair, REF_MON. **P:** an LVPECL-to-LVCMOS receiver at VIO, to an unused SYZYGY S line (S8 on RC3, S4 on RC2.1). The FPGA counts it against its own oscillator and against each PPS. **Since 2026-12-01** the LTC6957-1 is DNP on both boards, so REF_MON takes REF IN's bypass node instead (E: through R182, netlist rp17; P: RC3's re-bias network into the same receiver, U105), and the reference is 125 MHz in flight (the LBE-1421; 10 MHz in the lab: docs/HARNESS.md). **P at 125 MHz is not yet shown on a board:** the Brain-1 sampled the line in its 125 MHz FCLK0 until 2026-12-01 and now clocks a counter with it (gateware/rtl/refmon_trig.v), and RC3's 4.7 k into U105's input capacitance, which left an estimated 10-40 mV of 125 MHz at U105 against its 100 mV threshold, has 12 pF across it since rc3_8 (the pod's docs/INTERFACES.md, `S_REF_MON`) | both | GPSDO health in flight: present, its frequency to ppb against PPS, its phase against PPS |
| 2 | **LMX2572 Vtune.** The tuning voltage, through 100 k into a low-bias unity buffer, to the slow ADC (item 3) | both | PLL margin: Vtune walking to a rail warns before lock is lost; it also tracks the VCO's temperature |
| 3 | **A slow I2C ADC** on the pMCU's sensors bus: 8 channels, 12 bits or more (e.g. TI TLA2528 or ADS7828, whichever is stocked). It reads items 2 and 4 and two spares on test pads, and frees nothing on the pMCU | both | analog telemetry with no pins needed on the pMCU (the pod's has none spare) |
| 4 | **Two more RF detectors** (ADL5904, as on the outputs): the reference after the input pad (a resistive pick-off, before the squarer; the squarer is DNP on both boards since 2026-12-01), and the 5 GHz (E) or 3.75 GHz (P) clock (a resistive pick-off from a fan-out output's spare leg or a tap). To the slow ADC | both | reference level, and clock amplitude at the flip-flops: the two things that silently degrade the retiming |
| 5 | **More temperatures:** TMP1075s near the clock section, the 5 V entry, and (E) the FPGA, the PHY and each buck | both | heat sources outside the zone, logged; the FPGA's has no on-die sensor reachable in the open flow |
| 6 | **Environment:** BME280, or an equivalent stocked pressure, humidity and temperature sensor, at a board edge away from heat | both | altitude and condensation in flight, logged with the data |
| 7 | **Motion:** a 6-axis IMU (e.g. LSM6DSO or ICM-42670-P, whichever is stocked) on I2C | both | vibration and attitude logged against the RF data, to explain any glitch |
| 8 | **Trigger out:** a 3.3 V buffer with a 68 ohm series resistor (short-proof; about 1.4 V into 50 ohm) to an MMCX, "TRIG OUT", from an FPGA pin. **P:** a SYZYGY S line, S12 on RC3 (S5 on RC2.1). The gateware drives it: pattern start, PPS-aligned marker, or a register-selected source | both | a scope or analyser triggered on the pattern's start |
| 9 | **RF and clock test points.** MMCX (vertical SMT). U.FL only for a bench test point with really no room for an MMCX, never for a field connector (Jason, Prompt 45; docs/HARNESS.md). Each through a resistive pick-off: a series resistor R into the 50 ohm port shunts the line with R + 50 ohm, so 470 ohm picks off -20 dB and costs the line 0.41 dB; 1 k picks off -26 dB and costs 0.21 dB (corrected 2026-11-25; it had said 0.1 dB). Use the largest R whose pick-off level the instrument still reads, and carry the loss as a calibration constant | both | probe every stage without cutting traces |
| 10 | **A fast 1-bit monitor of the transmitted, filtered signal** (E only; the Brain-1 has no spare transceiver). A fifth NB7V52M sampler, clocked by the same 5 GHz edges, takes either channel's post-filter tap (an SPDT RF switch, set by the pMCU or the FPGA) into DCU1 ch0 RX at 5 Gb/s. The gateware cross-correlates it with the pattern | E | the transmitted spectrum, line by line, in flight: each line's amplitude and phase drift through the rows, the switches and the stubs, measured instead of only held stable. This is the board's in-flight self-calibration |

### The test points of item 9

| test point | E | P |
|---|---|---|
| REF after the squarer (OUT1's line, a pick-off; with the squarer DNP since 2026-12-01, the reference itself at OSCin) | MMCX | MMCX |
| the bit clock after the fan-out (one output's pick-off) | MMCX | MMCX |
| the GT refclk (LMK1D1204 OUT2: E's MMCX J106, through 470 ohm and 100 nF; P: an unused LMK output) | MMCX | MMCX |
| each channel's flip-flop output, before the rows | 2 x MMCX | 2 x MMCX |
| each channel's post-filter signal (at the detector tap) | 2 x MMCX | 2 x MMCX |
| each GNSS sampler's input (the field inputs themselves are SMA: HARNESS.md) | 2 x MMCX | 2 x MMCX |
| DCU1's TX2 (E: MMCX J1003/J1004) | MMCX | - |
| TRIG OUT (item 8) | MMCX | MMCX |
| slow-ADC spares, I2C, SPI, PPS, every rail | test pads | test pads |

## 2. Item 10's clock

- **E's ADCLK944 is 1:4,** and all four outputs are used: flip-flops A and B, samplers 0 and 1.
- **The fifth sampler needs a fifth copy of the same edges.** Either:
  - cascade: one ADCLK944 output feeds a second ADCLK944, which drives the samplers (0, 1 and the monitor) and a
    spare. The added delay is fixed and calibrated, like the TX-against-sampler offset on the pod; or
  - a stocked 1:6 to 1:8 fan-out guaranteed to at least 5.5 GHz.
- **The board agent chooses, from stock and jitter,** and keeps all the samplers on the same stage, so they share
  edges.

- **The ECP5's polarity choices (rp8, 2026-11-26):**
  - The monitor's sampling clock CLK_SM is inverted at its DC block, so the measured ratio carries a fixed
    -2pi f x 100 ps (36 deg at 1 GHz). It is static and calibrated with the rest; nothing assumes an absolute phase.
  - The monitor's data (DCU1 RX2) is negated in the monitor core.
  - TX0/TX1 are inverted at DCU0's inputs, so the flip-flops see the pattern as written (gateware README §17).

## 3. Firmware and gateware

- **The pMCU (both boards):** drivers for the slow ADC, the extra TMP1075s, the BME280 and the IMU, all on the sensors
  bus. Registers for each reading, in the telemetry block; limits and ALERT where a range makes sense (Vtune within
  0.4-2.8 V; detector levels).
- **The ECP5 gateware:**
  - frequency counters on every clock it sees: CLK25, REF_MON, P2C_CLK, the DCU recovered clocks, and each PPS
    interval;
  - TRIG OUT;
  - item 10's correlator: the received monitor stream against the pattern, accumulated over N periods, each line's
    complex amplitude read out over UDP.
- **The Brain-1 gateware:** the counter on S_REF_MON (S8) and TRIG OUT on S_TRIG (S12).
- **RX_SEL, the loopback mux state (parity item P28; added 2026-12-16):**
  - The gateware drives it, on S_RX_SEL on the TXR, and the pMCU cannot read it. So the gateware reports it.
  - It is logged in every BLOCK record's flags (docs/RECORDING_FORMAT.md, bit 3; GNSS_EN is bit 4). A recording file
    holds no header, so the flags are where PARITY's "each recording's header" lives.
  - It is logged with each calibration record.
  - **Why it must be logged:** the two states load the flip-flop's Q node differently. Option Y's designed difference
    is 0.26-0.39 dB, against a lab-to-flight magnitude budget of 0.03 dB RSS. So no layout bar protects calibration.
    The rule does: calibrate and fly in the same RX_SEL state, with the loopback deselected (sim/PATH_MODEL.md,
    P28's procedure). The logged state is that rule's record.

## 4. Costs

- **Each board:** the extra parts are about $25-45 in all. The largest items are 2 x ADL5904 at $6.58 and, on E, the
  fifth NB7V52M ($16.84, consigned) and its fan-out (about $12).
- **Board area:** perhaps 6-10 cm2, mostly the MMCX jacks at the edges.
- **Each test point's pick-off** costs its line 0.41 dB at 470 ohm and 0.21 dB at 1 k (item 9).

## 5. Recording, the ZED-F9P link and the flight controller (Prompt 41-42, 2026-11-25)

Jason: "there is no companion computer. There will be a Cube Orange flight controller, and the board that you are
working on itself will be the closest thing to a companion computer." **No high-rate path leaves the drone.** The GNSS
baseband is recorded on board and post-processed against the ground station's data with GNSS-SDR and RTKLIB (carrier
phase in common view, GATEWARE.md's data product). Real-time tracking would give only a quick-look clock.

| # | addition | boards | what |
|---|---|---|---|
| 11 | **On-board storage** | E | **A microSD card** (docs/research/STORAGE_AND_F9P_LINK.md, Prompt 43) in a hinged-lid Hirose DM3CS-SF, one card a flight; native 4-bit SD at 50 MHz, its own power switch, card detect, ESD. The default recording is the L1/E1 window, both antennas, 6.25 MB/s; B1I adds 6.25 MB/s. A 128 GB card holds 5.7 h of the default, and one took 12.5 MB/s for 2 h 45 min (123.5 GB) without an error, its longest pause 63.6 ms (measured on an ECP5-2ADC-2DAC board, 2026-12-25; one new card, room temperature, no vibration, no file system). The very card that flies is tested the same way first (gateware/RECORDER_PLAN.md 3). **The place for a 128 GB eMMC** (Foresee FEMDRW128G-88A19; 8 data bits routed) is on the board beside its resistors and capacitors, on bank 7, but the chip is not fitted (the owner, 2026-12-25): it costs $126 and is no faster than the card. It can be added by hand. ECP5-2ADC-2DAC rev A's microSD was never dead (2026-12-24): its gateware had tied DAT0 to DAT2 to 0, a yosys trap with input-only bits of an `inout` port. The hardware causes suspected before are designed out all the same (gen/sch_io.py). Offload over Ethernet or by pulling the card. **P:** the Brain-1's own microSD |
| 12 | **Each ZED-F9P's Qwiic I2C port, and both TIMEPULSEs** | both | UART1 is the Cube's and UART2 the RTK cross-link, so the board reads each F9P's own I2C port (separate message rates; docs/research/STORAGE_AND_F9P_LINK.md 3): a JST-GH 6 (1 Qwiic 3.3 V sensed, 2 SDA, 3 SCL, 4 GND, 5 TIMEPULSE, 6 GND) and a TCA4307 hot-swap buffer per F9P, two I2C buses. **E:** to FPGA pins (J901, J902). **P:** SYZYGY S lines. RXM-RAWX and RXM-SFRBX are logged with the baseband |
| 13 | **The Cube Orange's TELEM port** | both | a Pixhawk-standard 6-pin JST-GH (5 V not connected, TX, RX, CTS, RTS, GND; 3.3 V UART, as the Pixhawk connector standard). **E:** to FPGA pins. **P:** to four free SYZYGY S lines (or two, TX/RX, if the S lines run short). The board speaks MAVLink: it logs the autopilot's time, position and attitude; it takes commands (start or stop the pattern, band, attenuation) and reports its status, so the ground station sees it over the Cube's telemetry radio |
