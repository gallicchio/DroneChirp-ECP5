# The recording format (parity item P18; shared by both boards)

A shared specification, identical in both repos (docs/PARITY.md). Owner: the gateware agent. Version 1, 2026-11-25.

Both boards record the same files, so one post-processing pipeline serves either:
- the ECP5 board writes them from its gateware and firmware (gateware/RECORDER_PLAN.md);
- the pod writes them from the Brain-1's Linux daemon.

Where a board differs (its line rate, its timebase), the difference is a number in `SESSION.TXT`, never a change of
layout.

## 1. A session

Everything recorded between one record start and one record stop. A session directory holds:

| File | Contents |
|---|---|
| `LANE0_L1.2B`, `LANE1_L1.2B` | the L1/E1 window of antenna 1 and antenna 2 (always) |
| `LANE0_B1I.2B`, `LANE1_B1I.2B` | B1I (the site option; absent otherwise) |
| `META.BIN` | the metadata stream (section 3) |
| `SESSION.TXT` | the session description, JSON (section 4) |

- **The directory's name:** `DCR_<board>_<YYYYMMDD>_<HHMMSS>`, in UTC.
  - `<board>` is `E` for the ECP5 board and `P` for the pod.
  - The time is from the F9P (NAV-PVT) at record start. Before the F9P has a fix, the name is
    `DCR_<board>_BOOT<n>_<s>`: the boot count, and seconds since boot.
- **The filesystem:** FAT32 on the ECP5 board's microSD (or on an eMMC, if one was added). On the pod, a recording partition on the Brain-1's
  card.

## 2. The sample files

**The packing: exactly GNSS-SDR's `Two_Bit_Packed_File_Signal_Source`:**
- `item_type=byte`, `sample_type=iq`, `big_endian_bytes=false`.
- Four 2-bit items a byte: bits 1:0 = I of sample n, bits 3:2 = Q of sample n, bits 5:4 = I of sample n + 1, bits
  7:6 = Q of sample n + 1.
- The codes are the requantizer's (GATEWARE.md 2.2), with v = floor(y / T) clipped to -2..1 and the value 2v + 1:

| Code | Value |
|---|---|
| `00` | +1 |
| `01` | +3 |
| `10` | -3 |
| `11` | -1 |

- **The rate:** 6.25 MS/s complex in every channel, so 3.125 MB/s a file.

**Centres:**

| Channel | f_c |
|---|---|
| L1/E1 | 1575.420 MHz |
| B1I | 1561.098 MHz |

The exact centre each board realised (its NCO's quantisation) is in `SESSION.TXT`.

**One sample lattice:**
- Sample k of every file in a session is the same instant: the boards equalise the channels' group delays
  (GATEWARE.md 1.4).
- Sample 0's time is given in `SESSION.TXT` and in `META.BIN`'s START record, as a timebase count and a TX bit index.

**Nothing but samples:**
- A file holds no headers.
- A gap (a receiver reset, a CDR relock, a ring overflow) is written as exactly the missing number of filler samples:
  I = Q = +1, -1, +1, -1, and so on.
- So a file's sample count always equals the elapsed lattice samples, and a GAP record (section 3) says where and why.

**Reading:**
- **GNSS-SDR:** `Two_Bit_Packed_File_Signal_Source`, `sampling_frequency=6250000`, one source per file, with
  `freq` = the file's f_c. It tracks GPS L1 C/A, Galileo E1 and BeiDou B1I.
- **PocketSDR:** for BeiDou-3 B1C, inside the L1/E1 window; GNSS-SDR does not track it. Convert with
  `baseband_convert.py` (DroneChirp-TXR sim/gnss_timing), which also writes `ibyte` files and the GNSS-SDR
  configuration.

## 3. `META.BIN`: the metadata stream

**Records.** A sequence of records, little-endian, each 8-byte aligned:

| Field | Type | Meaning |
|---|---|---|
| `type` | u16 | the record type (below) |
| `len` | u16 | payload bytes |
| `stamp` | u64 | the board's timebase count when the record's event happened (unit: `SESSION.TXT` `tick_hz`) |
| payload | `len` bytes | |
| pad | 0-7 bytes | zeros, to the next multiple of 8 |
| `crc` | u32 | CRC-32 (IEEE) of `type` through payload |
| pad | 4 bytes | zeros |

**Reading rules:**
- A reader skips records it does not know (by `len`), and stops at a bad CRC.
- **The timebase:**
  - ECP5: the dp count, 8 ns at 5 Gb/s.
  - Pod: the P2C_CLK cycle count. Its 8 ns-scale fine part goes in the records that need it.
  - Convert to lattice samples with `SESSION.TXT`'s `tick_at_sample0` and `ticks_per_sample`.

**Record types:**

| type | name | payload |
|---|---|---|
| 0x0001 | START | u32 version (1); char[4] board ("ECP5" or "POD "); u32 line_rate_mbps; u64 tx_bit_at_sample0; u32 channels (bit 0 lane 0 L1, 1 lane 1 L1, 2 lane 0 B1I, 3 lane 1 B1I); f64 f_c[4] (Hz); f32 T[4]; f32 sigma[4] |
| 0x0002 | BLOCK | one a block: 0.8 ms, 5,000 samples a channel. u32 block; u64 first_sample; u64 tx_bit_index; i32 k_minus_ktx; u32 flags (bit 0 filler in it, 1 slip, 2 overflow, 3 RX_SEL, 4 GNSS_EN, 5 TX on, 6 pattern running, 7 canceller on); u32 ring_peak_bytes; u16 pattern_id; u16 bank |
| 0x0003 | PPS | u8 source (0 GPSDO, 1 F9P A TIMEPULSE, 2 F9P B TIMEPULSE); u8 sub_units (ECP5 4 = quarter ticks, 2 ns; pod 8 = eighths); u16 sub; u64 lattice_sample; u32 interval_ticks; i32 qerr_ps (from that F9P's TIM-TP; 0 for the GPSDO) |
| 0x0004 | GAP | u64 first_sample; u64 n_samples; u32 reason (1 RX reset, 2 CDR relock, 3 ring overflow, 4 mode change) |
| 0x0005 | EVENT | u32 code (1 CDR slip, 2 fold, 3 band change, 4 TX on, 5 TX off, 6 pattern start, 7 delay set, 8 eye scan, 9 F9P keys re-applied, 10 card stall over 100 ms); i64 value |
| 0x0010 | UBX | u8 source (1 F9P A, 2 F9P B); u8[3] 0; the UBX frame as received (sync chars through checksum): RXM-RAWX, RXM-SFRBX, NAV-PVT, TIM-TP, MON-COMMS |
| 0x0011 | F9P_LINK | u8 source; u8 ready; u16 0; u32 nacks; u32 recoveries; u32 checksum_failures; u32 bytes (counts since the session start, once a second) |
| 0x0020 | MAVLINK | the MAVLink 2 frame as received (magic 0xFD through the checksum, and the signature if present) |
| 0x0030 | PMCU | once a second: u16 status; u16 0; the pMCU's shared telemetry block (the 0x4200 block, PARITY.md 1.3) as read; then the board's own block (ECP5 0x4100), its length in u16 |
| 0x0040 | SNAPSHOT | the in-flight monitor (ECP5; n/a on the pod): u64 tx_bit_index of the first bit; u32 n_words; u32 bits_per_word (40); the raw words, LSB first |
| 0x0050 | IMU | u8 pin (1 INT1, 2 INT2); u8[3] 0; u32 count (an event, or one a second as a count) |
| 0x00FF | END | u64 samples_written a channel; u32 gaps; u32 overflow_bytes |

## 4. `SESSION.TXT`

One JSON object, written at record start and rewritten at record stop.

```json
{"version": 1, "board": "ECP5", "board_serial": "...", "firmware": "...", "gateware": "...",
 "start_utc": "2026-11-25T18:00:00Z", "start_gps_week": 2394, "start_gps_tow_s": 324018.0,
 "line_rate_mbps": 5000, "tick_hz": 125000000, "tick_at_sample0": 123456789, "ticks_per_sample": 20.0,
 "tx_bit_at_sample0": 2469135780, "samples_per_block": 5000,
 "channels": [{"file": "LANE0_L1.2B", "lane": 0, "band": "L1", "f_c_hz": 1575420000.0, "rate_sps": 6250000,
               "decimation": 800, "T": 1.0, "sigma": 1.0}],
 "media": {"target": "microSD", "cid": "...", "qualified": true},
 "ended": true, "samples_written": 0, "gaps": 0}
```

- **The times:** `start_gps_*` comes from the PPS and TIM-TP: the GPS second of the first PPS, and the TX bit of that
  PPS's tag.
- **The per-board constants** (GATEWARE.md I11) are added as `"constants": {...}` when the boards have them.

## 5. Changes

A change to this file is a parity item. Bump `version` in the START record and in `SESSION.TXT`, and keep readers
accepting every earlier version.
