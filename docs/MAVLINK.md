# The MAVLink endpoint (parity item P20; shared by both boards)

A shared specification, identical in both repos (docs/PARITY.md). Owner: the gateware agent. Version 1, 2026-11-25 (P23 added the same day).

Both boards speak this on the Cube Orange's TELEM2, so one ground-station setup serves either.

## 1. The link

**Our side:**
- **The port:** the Cube's TELEM2, through the Pixhawk-standard 6-pin connector. The ECP5 board uses J1502 (TELEM_RX
  C3, TX C4, CTS C5, RTS D1); the pod uses J406.
- **Line format:** 3.3 V UART, 8N1, with RTS/CTS.
  - Our TX waits while CTS is high.
  - Our RTS is low while we can receive.

**The Cube's parameters:**

| Parameter | Setting |
|---|---|
| `SERIAL2_PROTOCOL` | 2 (MAVLink 2) |
| `SERIAL2_BAUD` | 921 (921600) or 460 |
| `BRD_SER2_RTSCTS` | 2 (auto) |
| `SR2_POSITION` | 10 |
| `SR2_EXTRA1` | 10 (ATTITUDE) |
| `SR2_EXTRA3` | 1 (SYSTEM_TIME) |

We also ask for the streams with MAV_CMD_SET_MESSAGE_INTERVAL (511) at each start, so a Cube that ignores SR2_* still
sends them.

**Identity:**
- `sysid`: the autopilot's, learned from its HEARTBEAT. We are a component of the same vehicle.
- `compid`: 191 (MAV_COMP_ID_ONBOARD_COMPUTER) for the ECP5 board, 192 (ONBOARD_COMPUTER2) for the pod, so both can
  share one vehicle.

**Version:** MAVLink 2 only. We send unsigned frames and accept signed ones (the signature is logged, not checked).

## 2. What we send

**Our messages:**

| Message | id | Rate | Contents |
|---|---|---|---|
| HEARTBEAT | 0 | 1 Hz | type 18 (MAV_TYPE_ONBOARD_CONTROLLER), autopilot 8 (INVALID), base_mode 0, custom_mode = the state bits below, system_status 4 (ACTIVE) while recording, else 3 (STANDBY) |
| NAMED_VALUE_FLOAT | 251 | 1 Hz each | the status values below; `time_boot_ms` is our uptime |
| STATUSTEXT | 253 | on events | "DCR: ..." at severity 6 (INFO), 4 (WARNING) or 3 (ERROR): record start and stop, a card stall over 100 ms, a ring overflow, F9P keys re-applied, PLL unlock, an eye-scan result |
| COMMAND_ACK | 77 | on each command | below |
| COMMAND_LONG (MAV_CMD_SET_MESSAGE_INTERVAL) | 76 | at start | to the autopilot: SYSTEM_TIME 1 Hz, GLOBAL_POSITION_INT 10 Hz, ATTITUDE 10 Hz |

**`custom_mode` state bits:**

| Bit | Meaning |
|---|---|
| 0 | recording |
| 1 | TX on |
| 2 | pattern running |
| 3 | PLL locked |
| 4 | storage present |
| 5 | F9P A link up |
| 6 | F9P B link up |
| 7 | a fault (see `DC_FLT`) |
| 8-11 | the band row code (0-3 = A-D) |

**The status values** (NAMED_VALUE_FLOAT `name`, at most 10 characters):

| name | value |
|---|---|
| `DC_REC` | 0 idle, 1 recording, 2 stopping, 3 error |
| `DC_FREE` | free storage, GB |
| `DC_RING` | the SDRAM ring's peak fill since the last report, % |
| `DC_MBPS` | the recording rate, MB/s |
| `DC_TXON` | 0 or 1 |
| `DC_BAND` | the band word (BAND_DRIVEN) |
| `DC_ATT_A`, `DC_ATT_B` | attenuation, dB |
| `DC_TMAX` | the hottest board temperature, deg C |
| `DC_PLL` | 1 when the pMCU's PLL and the DCU / GTP are locked |
| `DC_REFPPB` | REF_MON against PPS, ppb |
| `DC_F9PA`, `DC_F9PB` | that F9P's link: 0 down, 1 polling, 2 RAWX arriving |
| `DC_FLT` | fault bits: 0 storage, 1 ring overflow, 2 PLL, 3 temperature, 4 rail, 5 F9P A, 6 F9P B |

## 3. Commands

**Parity item P23 (Jason, 2026-11-25): no transmission without an explicit command.**
- Neither board radiates at power-up: no eye scan, no TX_EN, no pattern start.
- Only these start transmission: USER_1 (the pattern) and USER_5 with param1 = 1 (the pre-takeoff check), or the
  UDP command and host tool equivalents.
- Recording (USER_4) does not transmit.

COMMAND_LONG (76), addressed to our `compid`. Each is answered with COMMAND_ACK: `result` 0 ACCEPTED, 2 DENIED,
3 UNSUPPORTED, 4 FAILED or 5 IN_PROGRESS (then a second ACK when done).

| command | id | param1 | param2 | param3 | action |
|---|---|---|---|---|---|
| MAV_CMD_USER_1 | 31010 | 0 stop, 1 start now, 2 start at the next GPSDO PPS | | | the pattern on both lanes. TX_EN and the pMCU's output enable follow the board's config; DENIED if the board's interlock refuses |
| MAV_CMD_USER_2 | 31011 | channel mask (1 A, 2 B, 3 both) | row code 0-3 (A-D) | | the filter band; ACCEPTED once BAND_DRIVEN matches |
| MAV_CMD_USER_3 | 31012 | channel mask | attenuation, dB (0-31.75, 0.25 steps) | | the attenuators |
| MAV_CMD_USER_4 | 31013 | 0 stop, 1 start | target (0 microSD; 1 eMMC, only on an ECP5 board that had one added; the pod ignores it) | bands (1 L1/E1, 3 L1/E1 + B1I) | recording; DENIED for a target that does not answer, for B1I where the build lacks it, or for an unqualified card |
| MAV_CMD_USER_5 | 31014 | 0 status, 1 the pre-takeoff check | | | 0: send every status value now. 1: **the check, which transmits.** About 1 s of PRBS on row A with both attenuators at 31.75 dB, through the loopback eye scan, then the delay word set to the eye's centre, then the requested band and attenuation restored. IN_PROGRESS, then ACCEPTED with `result_param2` = the window's width in steps, or FAILED with no window. STATUSTEXT gives both lanes' windows |

A command sent with `confirmation` > 0 is acted on once: the board keeps the last (command, confirmation) pair.

## 4. What we log

Every MAVLink frame received is written whole to `META.BIN` (RECORDING_FORMAT.md, record 0x0020), time-stamped by the
board's timebase. At least these:

| Message | id | Why |
|---|---|---|
| HEARTBEAT | 0 | the autopilot's mode and arming, to line up the logs |
| SYSTEM_TIME | 2 | the autopilot's UTC and boot time against our timebase |
| ATTITUDE | 30 | attitude, against the RF data and our IMU |
| GLOBAL_POSITION_INT | 33 | position for the post-processing (the F9Ps' raw data is the primary) |
| GPS_RTCM_DATA | 233 | the ground station's corrections, if the Cube routes them to TELEM2 |

## 5. Framing (for the implementation)

- **The header:** 0xFD, len, incompat_flags, compat_flags, seq, sysid, compid, msgid (24 bits), payload, then a
  16-bit X.25 CRC over everything after the magic, plus `CRC_EXTRA`.
  - Trailing zero bytes of the payload are truncated on send, per MAVLink 2.
- **CRC_EXTRA for the messages used:**

| Message | CRC_EXTRA |
|---|---|
| HEARTBEAT | 50 |
| SYSTEM_TIME | 137 |
| ATTITUDE | 39 |
| GLOBAL_POSITION_INT | 104 |
| COMMAND_LONG | 152 |
| COMMAND_ACK | 143 |
| NAMED_VALUE_FLOAT | 170 |
| STATUSTEXT | 83 |
| GPS_RTCM_DATA | 35 |

  Check them against the generator's output for `common.xml` when the code is written.
- **Size:** the firmware's endpoint (`mavlink.c`) is about 4 KB. It parses and sends these messages only, and logs
  everything else unparsed.

## 6. Changes

A change to this file is a parity item. Additions keep the existing ids and names, so an older ground setup still
works.
