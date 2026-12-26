# The GNSS recorder: the design to build next (Prompts 41-43)

Written by the gateware agent on 2026-11-25. The coordinator approved it the same day, and it was revised the same
day for Prompt 43. It is not built yet.

**Specification:**
- `../docs/TELEMETRY.md` section 5, items 11-13;
- `../PLAN.md` section 10;
- `../docs/research/STORAGE_AND_F9P_LINK.md` (Prompt 43: the L1 window, the storage, the F9P over I2C).

The drone has no companion computer and no high-rate link, so the board records to on-board storage, for GNSS-SDR,
PocketSDR and RTKLIB after landing:
- the GNSS baseband;
- each ZED-F9P's UBX stream (over its Qwiic I2C port);
- the Cube Orange's MAVLink.

**What is recorded:**
- **Default: the L1/E1 window, both antennas, 2-bit I/Q at 6.25 MS/s: 6.25 MB/s, 22.5 GB/h.** It holds GPS L1 C/A,
  Galileo E1, BeiDou-3 B1C, QZSS and SBAS.
- **B1I** (+6.25 MB/s, 12.5 MB/s in all) is a site option (Australia, South Africa).
- **G1** is dropped.
- **Post-processing:** GNSS-SDR tracks L1 C/A, E1 and B1I but not B1C. B1C needs PocketSDR, by RTKLIB's author.
  Both produce RTKLIB observations.

**Estimate:** 3.5-5.5 days.

| Part | Days |
|---|---|
| DDC chain (two channels, plus the B1I option) and its bit-exact simulation | 1 |
| SD PHY, ring, firmware preallocation, card qualification, card-model rate proof (the estimate of 2026-11-25, which held the eMMC's mux and initialisation too) | 1.5-2.5 |
| The F9Ps' I2C (two buses), UBX, TELEM UART and MAVLink | 1 |
| Offload | 0.5 |

## 1. The 45F's resources

The coordinator's choices:
- the fabric correlator goes;
- the single GNSS DDC goes, replaced by the recorder's channels;
- one lag checker is shared between the two lanes (the eye scan then takes about 1.2 s);
- Etherbone stays.

| | LUT4 | Block RAM | MULT18 |
|---|---|---|---|
| The Prompt 40 45F with the correlator (stopped: routing badly congested) | 37,152 (84.7 %) | 101 | 12 |
| **The interim 45F built now**: no correlator; DCU1 as a snapshot source; one GNSS DDC (switchable lane); meters, TRIG OUT, board inputs; the recorder's pins held safe | **33,505 (76.4 %)** | **96** | **8** |
| Remove: the single GNSS DDC (measured alone: 1,814) | -1,800 | -2 | -4 |
| Remove: one lag checker (time-shared between the lanes; measured: 1,381) | -1,400 | 0 | -1 |
| **Add: the recorder DDC, L1/E1 on both lanes.** Two channels: each a DDC (1.8k) plus its half-band FIR, requantizer and packer (0.3k) | +4,200 | +5 | +10 |
| Add: the storage PHY (100 MHz domain), LiteSDCard core and DMAs (the estimate holds a microSD/eMMC pin mux, which is not needed without the eMMC) | +2,000 | +2 | 0 |
| Add: two hardware I2C masters for the F9Ps (litei2c, with FIFOs: bit-banging both at 100 kHz would take about 36 % of the CPU) | +800 | 0 | 0 |
| Add: the TELEM UART with RTS/CTS | +300 | 0 | 0 |
| Add: ring mode on capture lane 0 | +300 | 0 | 0 |
| **Default estimate** | **about 37,900 (86 %)** | **101** | **13** |
| Option: + B1I on both lanes. Two more channels after the shared stage-1 windows: NCO and rotation, CIC, FIR, requantizer | +1,800 | +1 | +10 |
| **With B1I** | **about 39,700 (91 %)** | **102** | **23** |

- **The estimates** come from synthesising each core alone (`docs/CORE_SIZES.md`, `tools/core_sizes.py`). In the SoC,
  Yosys and nextpnr share some of it.
- **Timing at these densities:** the 76 % builds meet timing at dp 125 MHz on most seeds; the 85 % build with the
  correlator did not route cleanly. The default is tight.
- **If it does not close,** in order:
  1. the stage-1 windows built as XOR and popcount (GATEWARE.md 2.2: about 270 LUTs a channel, +0.01 to 0.07 dB),
     saving about 0.5k a lane;
  2. the CIC's comb stages time-shared between the channels (they run once every 10 cycles);
  3. the pattern players' PRBS and fixed-word sources dropped.
- **B1I at 91 % does not fit beside Etherbone. Decided (the coordinator, 2026-11-25): B1I is a separate bitstream
  without Etherbone** (-4k: about 35.7k, 81 %). A B1I site offloads through the CPU's MAC (slower) or by removing the
  card. The default build keeps Etherbone: its hardware UDP core is the only fast offload.
- **The board is 45F only:** the 25F variant is retired.

**Decided on 2026-11-25 (parity items P23-P24, docs/PARITY.md), and binding on the recorder's firmware:**
- **P23:** nothing transmits at power-up.
  - The eye scan and any pattern start happen only on command: MAVLink COMMAND_LONG (`docs/MAVLINK.md` 3,
    including the pre-takeoff check), UDP, or the host tool.
  - Recording may start at power-up if configured, because it does not transmit.
  - The firmware already does this: the power-up eye scan is gone, and CFG_SET refuses a config that would transmit
    at boot.
- **P24:** DHCP first, then the fixed fallback after about 10 s: 192.168.10.50 here, 192.168.10.51 the Brain-1.
  Settable and saved in flash. Done, with libliteeth's DHCP client built into the firmware.
- **The pMCU's I2C address stays 0x31.**

**The in-flight monitor becomes recorded snapshots.**
- DCU1 ch0 RX (the fifth sampler) feeds capture lane 1. That path is built now: `CAP_START` source bit 1.
- Each burst is 2048 words (81,920 bits, 3.2 periods of CHORD_5g). Trigger 3, with a target on a pattern period
  start, starts it on a period.
- Bursts are written to the card in the metadata stream, every N seconds (a config setting).
- On the ground, `tools/monlib.py` (a new function, about 50 lines) averages the bursts period by period and takes
  the DFT. That gives every line across the 2.5 GHz Nyquist band at once, and the TX reference comes from the
  pattern file.
- Its in-fabric cost is DCU1 alone.
- The correlator's RTL stays in `cores/monitor.py`, behind `with_correlator`, for a larger device.

## 2. The DDC chain (`cores/recddc.py`, new)

**Channels:** by default two, the L1/E1 window on each lane. With the B1I option (a build parameter, and a run-time
enable for the band) there are four.

| Band | Centre | Rate | Bandwidth | |
|---|---|---|---|---|
| L1/E1 | 1575.420 MHz | 6.25 MS/s | +-2.6 MHz | default |
| B1I | 1561.098 MHz | 6.25 MS/s | +-2.6 MHz | option |

Each channel is 2-bit I/Q: 3.125 MB/s.

**Stage 1, once a lane:** the 80-bit distributed-arithmetic window of `cores/ddc.py`, centred at L1, with constant
ROMs.
- With the option, B1I (14.3 MHz below) loses 0.4 dB in its pass band (the note in `ddc.py`) and has its own NCO.

**Per channel:**
1. **The NCO and rotation,** as `ddc.py`: 4 MULT18. A lane's two channels share one cos table on two ports.
2. **A CIC-4** decimating by 10 to 12.5 MS/s, 28 bits.
3. **A half-band FIR** decimating by 2 to 6.25 MS/s, which also compensates the CIC's droop (GATEWARE.md 2.2: 41
   taps, symmetric).
   - It is time-shared: one pre-add and multiply each cycle.
   - There are 10 dp cycles per 12.5 MS/s input sample, so one MULT18 does I and Q in 20 cycles per output.
   - The coefficients are in a LUT ROM.
4. **The 2-bit requantizer** of GATEWARE.md 2.2, matching GNSS-SDR's `Two_Bit_Packed_File_Signal_Source`.
   - v = floor(y / T) clipped to -2..1, giving codes 00 = +1, 01 = +3, 10 = -3, 11 = -1.
   - T = 1.0 sigma, from a register. The 1-bit input has fixed total power, so sigma is set once and logged.
   - Round (add half, then shift) before it, do not truncate.
5. **Packing:** four 2-bit items a byte (I0 Q0 I1 Q1, the first item in bits 1:0, `big_endian_bytes=false`).
   - The packer fills one 512-byte sector per channel in turn, from a 512-byte buffer per channel, into one stream
     for the ring.
   - Each sector belongs to one channel's file (section 4).

**The lattice:** the decimation counters are aligned to the TX bit index. The block index records K - K_tx, as
GATEWARE.md 1.4 and 3.2 require.

**Simulation:** `sim/run_recddc.py`.
- Bit for bit against a Python model, as `run_ddc.py` and `run_monitor.py` do.
- A tone in each band comes out at the right frequency.
- With the option, B1I's level against L1's matches the window.
- The 2-bit statistics: P(|v| = 3) is 0.32 at T = sigma.
- The packed bytes decode back with DroneChirp-TXR's `onebit_ddc.pack_two_bit_iq` and its inverse.

## 3. Storage: a microSD card

- **The recorder writes to the hinged microSD** (DM3CS-SF): one card a flight, 4-bit SD at 50 MHz high speed, for the default
  recording and for B1I. A 128 GB card holds 5.7 h at the default rate and 2.8 h with B1I.
- **A real card keeps up** (measured on an ECP5-2ADC-2DAC board on 2026-12-25; its STATUS and BRINGUP_LOG have the numbers):
  - A 128 GB card, native SD, 4 bits, 50 MHz, took 12.50 MB/s for 9,880 s (2 h 45 min, 123.5 GB, nearly the whole card) without an
    error and without slowing down. The longest pause was 63.6 ms and at most 1 MB waited. 4,116 blocks read back right.
  - 20 MB/s held for 90 s, longest pause 71.7 ms. 12.5 MB/s over blocks written before held for 60 s, longest pause 52.4 ms.
  - That was one card, at room temperature, without vibration and without a file system.
- **Nothing wider can be recorded anyway.** The SAWs pass 1559-1606 MHz, and the FPGA is 86 % full by default and 91 % with B1I
  (section 1). A higher rate would go out over the gigabit Ethernet.
- **The eMMC is an option to add by hand; it is not fitted** (U1505, the owner, 2026-12-25). As planned (4 bits, 52 MHz, 26 MB/s) it
  is no faster than the card's bus (25 MB/s), and it costs $126. Its pads, resistors and capacitors are on the board.
  - **The firmware must work without it.** A build with the pin multiplexer (below) looks for the chip once at start: CMD1, for at most
    1 s. No answer (CMD is pulled up, so it reads all ones) means "no eMMC" and is no fault. A build without it has no target 1.
    No other code waits for the chip.
  - "Storage present" and the storage fault bit (`docs/MAVLINK.md`) speak of the microSD. A command that names target 1 is DENIED
    where no eMMC answered.
  - The pin multiplexer in the fabric and the eMMC's initialisation are built when a board has the chip. Until then the safe
    hold of section 9 stays.
  - The board routes 8 bits; 4 would be used at first, so LiteSDCard's PHY would be unchanged.
- **The PHY in its own 100 MHz domain.**
  - LiteSDCard clocks the card from sys / 2: 31.25 MHz at our 62.5 MHz sys, about 14-15 MB/s.
  - So the PHY moves to an `sd` domain at 100 MHz, from a free output of the sys PLL (25 MHz x 4). That gives 50 MHz
    for the card.
  - The core and its DMAs stay in sys, with an async FIFO between them.
  - The bus is SDR. Its timing is set by an output delay or an inverted clock; check it against the card's 2 ns hold.
  - **Keep a sampling adjustment for the card's data.** On ECP5-2ADC-2DAC at 50 MHz only two sampling points exist, 0 and
    10 ns after CLK rises at the pin. Both read clean on two cards, about nine blocks each, at room temperature; the edges
    of the window are unknown (2026-12-24).
  - **LiteSDCard is unproven on our hardware:** nobody has tried it on that board. What wrote the 123.5 GB there is its own
    `gateware/bringup/rtl/sd_host.v` with `sd_stream.v` (one CMD25, the data at a steady rate, every pause timed). Decide
    between the two before the recorder is built.
- **Initialisation (firmware):**
  - **microSD:** CMD0, CMD8, ACMD41, CMD2, CMD3, CMD7, ACMD6 (4-bit), then CMD6 to high speed, then 50 MHz.
  - **eMMC, only where one was added:** CMD0, then CMD1 (OCR, sector mode), CMD2, CMD3 (the host sets the RCA), CMD7, then CMD6 SWITCH, then 52
    MHz.
    - The CMD6 SWITCH writes EXT_CSD BUS_WIDTH (183) = 1 for 4 bits, and HS_TIMING (185) = 1. Check each one with
      CMD13.
    - Then CMD8 SEND_EXT_CSD for the size, from SEC_COUNT.
- **Rates:**
  - The default 6.25 MB/s is within Class 10's guarantee with 1.6x margin.
  - The B1I mode's 12.5 MB/s is above that guarantee: only a card that passed the test below is used for it.
- **Card qualification** (a firmware command, `REC_QUALIFY`; `dctx_ecp5.py rec qualify`):
  - **The very card that flies is tested,** not another one of its kind (the owner, 2026-12-25).
  - It writes the card once from start to end at twice the recording rate and times every pause. At 12.5 MB/s a 128 GB card takes
    2 h 51 min. Everything on the card is lost, and it is formatted anew afterwards.
  - With B1I, twice the rate would be 25 MB/s, all that the bus carries. The test then runs at 20 MB/s, 1.6 times the rate (1 h 47 min).
  - Blocks from all over the card are read back and compared.
  - It reports the longest pause and the 99.9th percentile, and **pass or fail** against the ring's capacity.
  - The result, the date and the card's own number (its CID) go into the ground log. Only cards that passed get flown. The
    number stays out of this public repository.
  - **It is repeated after a hard landing.**
  - Prefer industrial pSLC or MLC cards.
  - Not known yet: how a card does that has been full before (tried for 60 s only), and how one does cold, hot or shaken.
- **The ring:** capture lane 0 in ring mode.
  - It is a new `ring` bit: the DMA wraps at `base + size` and never stops for a full buffer.
  - The read pointer is a CSR the firmware advances after each card write, and the overflow flag goes into the
    metadata.
  - 8 MB of SDRAM is 1.3 s at the default rate and 0.64 s at 12.5 MB/s, against card pauses of up to 72 ms measured, and 100 ms or
    more to be allowed for.
  - With 25 MB/s out, a 150 ms stall drains in 150 ms (at 12.5 MB/s in).
- **Proof in simulation:** `sim/run_sdcard.py`.
  - LiteSDCard's core and PHY run at 100 MHz against a card model: a Python or Verilog responder for CMD25 multi-block
    writes, with CRC status and programmable busy time, including 100-250 ms stalls.
  - It is fed at the DDC's packed rate.
  - It must show the sustained rate, the ring's peak fill, and no overflow, at both rates, with the stall pattern.
- **Power:** the card's lines are Hi-Z or low before SD_PWR_EN goes low, and again before it goes high (section 9).
- **Software:** the firmware writes sectors directly, not through FatFs, as in section 4.
- **To add with the PHY: a test on the synthesised JSON,** in `run_tests.sh` or `build.py`. It fails on a constant bit in any
  `inout` port, and on a constant port that is not on a short list (today `sdcard_pwr_en` and `emmc_clk`, held low on purpose; `emmc_clk` stays on that list).
  yosys 0.70 ties an input-only bit of an `inout` port to 0 and drives it, while the RTL simulation passes; on another board
  a microSD card seemed dead for five weeks. Give such a bit its own `BB` with T = 1. The netlist of 2026-12-24 has no
  `inout` port (LiteX puts a `BB` on each of the 44 bidirectional pads).

## 4. The files

- **FAT32, preallocated contiguous.** At record start the firmware uses FatFs (`f_expand`, in LiteX's software
  tree) to create a session directory and preallocate contiguous files:
  - `LANE0_L1.2B` and `LANE1_L1.2B` (plus `LANE0_B1I.2B` and `LANE1_B1I.2B` with the option), sized for the free space or the requested length;
  - `META.BIN`;
  - `SESSION.TXT`.
- **Writing:** from then on, data sectors go straight from the ring to each file's sector range by multi-block
  writes. The CPU only issues commands; no filesystem code runs in the data path.
- **At record stop,** each file's size is set to what was written, and the FAT is updated.
- **The sample files:** GNSS-SDR's format and nothing else. A gap is filled with the exact number of filler samples
  (alternating +1 / -1), so a file's sample count equals elapsed lattice samples (GATEWARE.md 3.2).
- **`META.BIN`:** type-length-value records, each stamped with the dp sample counter (the timebase count, 8 ns):
  - the block index, one record per 0.8 ms block: the block number, the TX bit index of its first sample, the
    flags, the ring's peak fill;
  - the sample counts at each GPSDO PPS and each F9P TIMEPULSE (both already latched by the PPS registers);
  - gaps, CDR relocks, slips (the lag checker) and fold events;
  - the pMCU's telemetry each second (the 0x4100 block and STATUS);
  - each F9P's UBX messages, read over I2C (section 5): RXM-RAWX, RXM-SFRBX, NAV-PVT, TIM-TP and MON-COMMS;
  - each F9P's I2C error counts (NACKs, bus recoveries, UBX checksum failures);
  - every MAVLink frame received, including GPS_RTCM_DATA if the Cube routes the ground station's corrections
    to TELEM2;
  - the monitor snapshots (section 1).
- **`SESSION.TXT`:** each channel's exact f_c, rate, D and T; sigma; the board constants; the GPS start time (from
  TIM-TP and a PPS).
- **The ground converter:** DroneChirp-TXR's `baseband_convert.py` reads these files.

## 5. The F9Ps over I2C, and the TELEM UART (Prompt 43)

**The F9P link: two I2C buses, one per F9P,** to each module's Qwiic port at the default address 0x42.
- **Hardware:**
  - each bus goes through a TCA4307 hot-swap buffer with stuck-bus recovery;
  - each buffer's READY output comes to the FPGA;
  - 100 kHz;
  - the pins (section 9): F9P A on K5/J1 (SDA/SCL), READY E2, TIMEPULSE J3; F9P B on J5/H1, READY F2, TIMEPULSE H4.
- **The cores:** two litei2c masters (hardware, with FIFOs). Bit-banging both through the CPU would take about 36 %
  of it at the expected 2 kB/s a F9P.
- **Polling:** the firmware polls each F9P at 10-20 Hz. It reads the byte count at 0xFD/0xFE, then the stream at
  0xFF.
  - This stays under the port's 1.5 s idle timeout, so CFG-I2C-EXTENDEDTIMEOUT is left at its default. If our board
    dies, the F9P stops queueing within 1.5 s.
- **Configuration: the RAM layer and I2C-port keys only** (UBX-CFG-VALSET, layer RAM), applied at each power-up:
  - CFG-MSGOUT-UBX_RXM_RAWX_I2C (0x209102a4) = 5. That is 1 Hz: the key is a divisor of the navigation rate, the
    autopilot's 5 Hz;
  - CFG-MSGOUT-UBX_RXM_SFRBX_I2C (0x20910231) = 1;
  - CFG-MSGOUT-UBX_TIM_TP_I2C (0x2091017d) = 5;
  - CFG-MSGOUT-UBX_NAV_PVT_I2C (0x20910006) = 5;
  - CFG-MSGOUT-UBX_MON_COMMS_I2C (0x2091034f) = 5;
  - CFG-I2COUTPROT-NMEA (0x10720002) = 0.
- **Never written:** CFG-RATE, CFG-TP, the signal set, the dynamic model, or any UART1 or UART2 key. Those belong to
  the autopilot (the Cube on UART1; the RTCM cross-link on UART2).
- **Re-applying the keys** (the coordinator, Prompt 43):
  - ArduPilot's CFGv2 path, compiled in on the Cube Orange, can delete all the F9P's configuration from BBR and flash
    and soft-reset it once (GPS_AUTO_CONFIG's clear-config option). That wipes our RAM-layer keys.
  - So the firmware re-applies its I2C keys whenever RAWX or TIM-TP stops arriving for more than 3 s, and logs the
    event.
  - It also re-applies them at each power-up and after any bus recovery.
  - (Verified by the coordinator: ArduPilot's driver writes no I2C, USB or SPI keys; STORAGE_AND_F9P_LINK.md 3.)
- **Logged:**
  - RXM-RAWX, RXM-SFRBX, NAV-PVT, TIM-TP;
  - **MON-COMMS**: every port's txPending, txUsage and overrunErrs, including UART1's. It is the in-flight proof that
    we don't disturb the Cube;
  - the error counts: NACKs, bus recoveries (TCA4307 READY low, a stuck SDA cleared), UBX checksum failures.
- **The two TIMEPULSE inputs:** both F9Ps', on PPS-capable inputs time-stamped like PPS_F9P.
  - Each is corrected by its own TIM-TP qErr, and the two are cross-checked.
  - The second TIMEPULSE is PPS_F9P_B (H4); the datapath's Timebase gets a third PPSEdge for it.
- **If I2C errors show** on the bench or in flight: the upgrade is a small top-deck board with PCA9615 differential
  I2C, designed only if it's needed.

**TELEM:** a LiteX UART at 460800 or 921600 baud (SERIAL2_PROTOCOL 2, BRD_SER2_RTSCTS 2).
- CTS gates our TX: a small addition to LiteX's UART PHY.
- RTS is low while our RX FIFO has room.

## 6. MAVLink (firmware, `mavlink.c`, about 4 KB)

On TELEM2, unchanged by Prompt 43.

- **Framing:** v2, with X.25 CRC and CRC_EXTRA for the handful of messages used.
- **Sent:**
  - HEARTBEAT at 1 Hz (MAV_TYPE_ONBOARD_CONTROLLER);
  - NAMED_VALUE_FLOAT once a second for each status value: temperatures, PLL lock, recording state and target, free
    space, the ring's fill, TX on, each F9P's link state;
  - COMMAND_ACK.
- **Logged:** SYSTEM_TIME, GLOBAL_POSITION_INT and ATTITUDE (whole frames, in `META.BIN`), and **GPS_RTCM_DATA** if the
  Cube routes the ground station's corrections to TELEM2.
- **Commands:** COMMAND_LONG with MAV_CMD_USER_1..5 (31010-31014). `param1` selects the action:

| Command | Action |
|---|---|
| USER_1 | pattern start / stop |
| USER_2 | band |
| USER_3 | attenuation |
| USER_4 | record start / stop |
| USER_5 | a status request |

## 7. After landing

- **UDP commands:**
  - `REC_LIST`: the sessions and files, their sizes and sample counts;
  - `REC_READ`: a file range, streamed like `CAP_READ`;
  - `REC_ERASE`.
- **Rate:** the card's read rate limits it, about 20 MB/s at 50 MHz, not gigabit Ethernet. 22 GB (30 minutes) takes
  about 20 minutes, so pulling the card is faster.
- **The host tool:** `dctx_ecp5.py rec list|get|erase`.

## 8. The Brain-1 version (a patch, as for S4/S5)

- **Recording:** Linux on the Brain-1 records to its own microSD (25 MB/s bus).
  - That card is also its boot card, so each card in the pile carries the boot image plus a recording partition.
  - The pod's cover should block the slot.
- **Data path:** the pod gateware's DDC (GATEWARE.md tier (b), L1/E1 by default) writes to a DDR ring. A C daemon
  writes the files, in the same format and the same metadata stream.
- **The F9P link:** the same two GH-6 connectors and TCA4307s, on SYZYGY S lines (STORAGE_AND_F9P_LINK.md 4).
  - S7, S14, S6 and S15 carry the two buses; S16 carries the second TIMEPULSE (the first stays on S11).
  - The PL gets two I2C masters (AXI IIC, or a small one of our own), and the daemon uses the same polling and key
    rules as section 5.
- **TELEM2:** J406, unchanged.
- **Delivery:** prepared as a patch with tests, as `brain1_patch/brain1_s4_s5.patch` is.

## 9. The board's pins (final: the coordinator, 2026-11-25; ERC 0, pin audit PASS; build/fpga_pins.json, 167 signals)

**Already in the gateware, in a safe state.** `pinmap.py` (`OPTIONAL_TELEMETRY`), `dc_platform.py` (`sdcard`, `emmc`,
`f9p_i2c` 0/1, `pps_f9p_b`, `telem_serial`) and `soc.py` hold them as follows:
- **microSD:** SD_PWR_EN low (the card off); the SD lines Hi-Z with no FPGA pull (a pull would feed an unpowered card).
- **eMMC (not fitted):** EMMC_CLK low; CMD and DAT Hi-Z; RST_N released. The board's 10 k and 47 k pull them all up, so no input floats
  with the chip missing.
- **The F9Ps' I2C:** both buses released (open drain, idle high through the board's 2.2 k).
- **TELEM:** TX idles high, RTS is low.
- **`recpins_status`** reads: card present; TELEM RX and CTS; both TCA4307 READYs; PPS_F9P_B.

**The recorder replaces this hold with the real cores.** The generated LPF agrees ball for ball with the board's
`dronechirp_ecp5.lpf` (120 ports since the delay word left the FPGA; 2026-11-26 02:02 after the SDRAM swap and
the bank-3 replan, README 15; both now LVDS on the P pin only for P2C_CLK and REF_MON), apart from the dedicated SerDes balls and FTDI DTR/RTS and SPARE7, which the gateware
does not use.

| Function | Net | Ball | Direction | Notes |
|---|---|---|---|---|
| microSD (Hirose DM3CS-SF, hinged) | SD_CLK | A5 | out | 33 ohm in series at the FPGA; 8 mA FAST |
| | SD_CMD | B1 | inout | 22 ohm at the FPGA; 47 k pull-up on the card's switched supply |
| | SD_D0-3 | B2, B3, B4, B5 | inout | same as CMD |
| | SD_CD_N | C1 | in | low when a card is present |
| | SD_PWR_EN | C2 | out | high powers the card through a TPS22918 (quick discharge); 100 k down holds it off while unconfigured. **Keep every SD line low or Hi-Z while the card is off** |
| eMMC, **not fitted** (its place takes the Foresee FEMDRW128G-88A19, 128 GB, eMMC 5.1) | EMMC_CLK | D2 | out | 33 ohm in series at the FPGA; 8 mA FAST |
| | EMMC_CMD | D3 | inout | 22 ohm at the FPGA |
| | EMMC_D0-7 | D5, E1, E3, E4, E5, F4, F5, G5 | inout | 22 ohm at the FPGA; 4 bits used at first |
| | EMMC_RST_N | H3 | out | 47 k up on the board |
| F9P A (bank 6) | F9PA_SDA | K5 | open drain | 2.2 k pull-ups on the FPGA side of its TCA4307 |
| | F9PA_SCL | J1 | open drain | |
| | F9PA_READY | E2 | in | high when the TCA4307 is connected, i.e. that F9P is powered |
| | PPS_F9P | J3 | in | its TIMEPULSE (unchanged) |
| F9P B (bank 6) | F9PB_SDA | J5 | open drain | |
| | F9PB_SCL | H1 | open drain | |
| | F9PB_READY | F2 | in | |
| | PPS_F9P_B | H4 | in | its TIMEPULSE (GR_PCLK7_1): the Timebase's third PPS input |
| Cube TELEM2 (bank 7) | TELEM_RX | C3 | in | through 74LVC2G17s; J1502 is the Pixhawk 6-pin, wired 1:1 to TELEM2. With no cable RX idles high |
| | TELEM_TX | C4 | out | |
| | TELEM_CTS | C5 | in | idles low (clear to send) with no cable |
| | TELEM_RTS | D1 | out | |

- **The F9P UART pins are gone.**
- **TELEM moved within bank 7:** it was on C5, D1, D2 and D3; D2 and D3 are now the eMMC's.
- **The ADS7128's AIN4** can read the Cube's 5 V through a DNP divider (TELEM_5V_S); the spares are now AIN5-7. Show
  it in the status once the pMCU's register map has it.

**Freed on 2026-11-25:** the 14 bank-6 balls of the old delay word. The MC100EP196B is now driven by a TCA6416A at
0x20 on the PMCU bus (`docs/INTERFACES.md` 2), and the gateware no longer uses them (README sections 8 and 17, done).
They are free for the recorder if it needs them; none is in `build/fpga_pins.json` now:

| Ball | Was | Pad | Note |
|---|---|---|---|
| P2 | DLY_D0 | PL68B | |
| P3 | DLY_D1 | PL68C | LLC_GPLL0T_IN |
| P4 | DLY_D2 | PL68D | LLC_GPLL0C_IN |
| P5 | DLY_D3 | PL59D | |
| N1 | DLY_D4 | PL65D | |
| N2 | DLY_D5 | PL65A | |
| N3 | DLY_D6 | PL62A | |
| N4 | DLY_D7 | PL59C | |
| N5 | DLY_D8 | PL59B | |
| M1 | DLY_D9 | PL65B | |
| M3 | DLY_LEN | PL62B | |
| M4 | DLY_SETMIN | PL59A | |
| L1 | DLY_SETMAX | PL65C | |
| L2 | DLY_FTUNE | PL62D | |

(The balls are those of the last build with the delay on the FPGA, `build/history/45F_5g_delay_on_fpga_pins.lpf`;
the pads from Lattice's CABGA381 pinout.)

**Freed on 2026-11-26** (02:02, the layout agent's replan: 11 nets moved by direction from bank 6 to bank 3, README
15): K1 (was ALERT_N), L5 (GNSS_EN), P1 (MON_SEL), K4 (PMCU_NRST), K2 (PMCU_SCL), K3 (PMCU_SDA), J4 (PPS_GPSDO,
GR_PCLK6_0), H2/G1 (REF_MON_P/N, PCLKT6_0/PCLKC6_0), L4 (RX_SEL), L3 (TX_EN). None is in the plan now.

**Power-up sequences:**
- **The microSD:**
  1. SD lines Hi-Z.
  2. SD_PWR_EN high.
  3. Wait about 1 ms (the TPS22918's rise and the card's ramp), then 74 clocks at 400 kHz.
  4. CMD0, then the initialisation of section 3, ending with CMD6 to high speed.
  5. Only then the 50 MHz clock.
- **To power the microSD down:** lines Hi-Z or low first, then SD_PWR_EN low.
- **The eMMC,** if one was added, is always powered:
  1. Pulse EMMC_RST_N low (at least 1 us; RST_n_FUNCTION in EXT_CSD must be enabled for it to act).
  2. 74 clocks at 400 kHz.
  3. Section 3's sequence.
