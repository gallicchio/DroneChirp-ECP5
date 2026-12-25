# Recording storage and the ZED-F9P link (Prompt 43, 2026-11-25)

Jason: "I'm torn between a microSD (which we still don't know why it didn't work) and an eMMC. I like the idea of the
eMMC for vibration and reliability, but it would have to be large enough to store a whole day's worth of flights ...
It would be trivial to bring a pile of microSD cards and swap them out, but we have to be sure that those are fast
enough and reliable enough." And on the F9Ps: their UART1 goes to the Cube Orange and their UART2s are cross-linked for
RTK yaw. Their Qwiic (I2C) and USB ports are unused.

This applies to both boards; the pod's side is in §4.

## 1. What has to be recorded: the L1 window is enough

| channel | centre, rate | what it holds | both antennas, 2-bit I/Q |
|---|---|---|---|
| **L1/E1 window** | 1575.42 MHz, 6.25 MS/s complex | GPS L1 C/A, Galileo E1, **BeiDou-3 B1C**, QZSS L1, SBAS | **6.25 MB/s, 22.5 GB/h** |
| B1I | 1561.098 MHz, 6.25 MS/s | BeiDou-2 and BeiDou-3 B1I | +6.25 MB/s |
| G1 | 1602 MHz, 12.5 MS/s | GLONASS (FDMA) | not recorded |

- **The L1/E1 window already holds four constellations.** BeiDou-3's MEO satellites broadcast B1C at 1575.42 MHz,
  inside it. That is about 22-30 satellites at the North American sites (GPS 9-12, Galileo 7-10, BeiDou-3 5-8).
- **B1I adds the BeiDou-2 GEO and IGSO satellites.** They are visible from Australia and South Africa (MWA and SKA-Low,
  HERA and SKA-Mid), hardly at all from DRAO or Nevada. So B1I is a site option, not the default.
- **GLONASS is dropped.** Its FDMA inter-frequency biases differ between the drone's and the ground's receivers, so it
  helps a common-view clock little.
- **Post-processing:**
  - GNSS-SDR tracks GPS L1 C/A, Galileo E1 and BeiDou B1I. As far as I know it does not track B1C.
  - PocketSDR (T. Takasu, the author of RTKLIB) lists B1C-D and B1C-P, E1-B/C and L1C/A among its signals
    ([PocketSDR](https://github.com/tomojitakasu/PocketSDR)).
  - So the recordings feed either, and both produce RTKLIB observations.

**Default recording: the L1/E1 window, both antennas, 6.25 MB/s. Optional: + B1I at 12.5 MB/s.**

## 2. Storage

### The facts

- **SD write guarantees** ([Kingston](https://www.kingston.com/blog/personal-storage/memory-card-speed-classes),
  [SD Association](https://www.sdcard.org/consumers/speed-class/)):
  - Class 10 guarantees a 10 MB/s minimum sequential write. U3 and V30 guarantee 30 MB/s, but only on a UHS bus (1.8 V
    signalling).
  - Our 3.3 V high-speed bus (50 MHz, 4 bits) is 25 MB/s raw. Good cards sustain about 18-22 MB/s on it, but nothing
    guarantees more than Class 10's 10 MB/s there.
- **LiteSDCard has no UHS-I PHY** (its README lists "add UHS-I/II PHYs" as planned) and is 4-bit only (the Linux
  litex_mmc driver: "LiteSDCard only supports 4-bit bus width").
  - JLCPCB stocks none of the 1.8 V-switching SD translators (TXS0206A, IP4856, NVT4857).
  - So UHS-I would be a new PHY plus a consigned translator: not worth the risk.
- **Hinged-lid microSD sockets are stocked:** Hirose **DM3CS-SF** (C202111, 6,692 in stock, $1.14, hinged lid, card
  detect per distributors; check the spec sheet). The lid latches the card in, so vibration can't walk it out.
  Molex 503398-1892 (C428492, 2,464 in stock) may also be a hinged type; check it.
- **eMMC (BGA-153, 0.5 mm pitch; needs via-in-pad at JLCPCB, the board agent confirmed):**

| part | size | temperature | JLCPCB | price |
|---|---|---|---|---|
| Samsung KLMDG4UCTB-B041 | 128 GB | -25..85 C | 9 | $100.71 |
| Foresee FEMDRW128G-88A19 | 128 GB | -40..85 C | 125 | $118.46 |
| RS70BT7G4M08G (C48587025) | 128 GB | -25..85 C | 77 | $43.04 |
| Kingston EMMC128-IY29-5B111 | 128 GB | -40..85 C | 0 (consign) | $88.13 listed |
| Micron MTFC256GASAONS-IT | 256 GB | -40..95 C | 1 | $122.17 |
| Kingston EMMC256-TY29-5B101 | 256 GB | -25..85 C | 0 (consign) | $91.93 listed |

  - eMMC on 4 bits at 52 MHz is 26 MB/s. That runs with LiteSDCard's PHY unchanged; only the firmware's
    initialisation differs (CMD1, CMD3, CMD6).
  - 8 bits (52 MB/s) needs a PHY change.
  - The flash itself writes at 100+ MB/s, so the bus is the limit, and every board gets the same part.

### Rates against each medium

| | microSD, 3.3 V HS | eMMC, 4-bit HS52 | eMMC, 8-bit HS52 |
|---|---|---|---|
| bus | 25 MB/s | 26 MB/s | 52 MB/s |
| guaranteed write | 10 MB/s (Class 10) | the part's data sheet (100+ MB/s internal) | same |
| margin at 6.25 MB/s (default) | **1.6x guaranteed**, about 3x typical | about 3.5x | about 7x |
| margin at 12.5 MB/s (+ B1I) | none guaranteed, about 1.6x typical | about 1.8x | about 3.5x |
| capacity | as many cards as you bring | 128 GB: **5.7 h at 6.25 MB/s**, 2.8 h at 12.5 MB/s | |
| after landing | swap the card (30 s) | nothing until evening; then offload over Ethernet (128 GB in 1-2.5 h) | |
| after a crash | pull the card | data on the damaged board | |

### The decision: fit both, one recorder core

- **The microSD in a hinged-lid socket (DM3CS-SF) is the field medium:** one card a flight, swapped in 30 seconds. At the
  default 6.25 MB/s it is within Class 10's guarantee with 1.6x margin, about 3x on real cards, and the SDRAM ring
  absorbs 1.3 s of card busy time.
- **A soldered 128 GB eMMC is the second target, for three things:**
  - B1I mode at 12.5 MB/s;
  - a day without swapping (5.7 h at the default rate);
  - insurance against a card that fails in flight. (Until 2026-12-24 this line named ECP5-2ADC-2DAC rev A's microSD as an unexplained failure.
    It was never dead: its circuit works, two cards read on four lines at 25 and 50 MHz with every CRC right. Its own gateware had tied DAT0 to
    DAT2 to 0, a yosys trap with input-only bits of an `inout` port.)
- **One LiteSDCard core** drives either target through a pin multiplexer (a register picks it). A second core, to mirror
  both, waits until the 45F has room.
- **Every card is qualified on the bench first:** a firmware command writes at 2x the recording rate for 10 minutes and
  logs the worst busy time. Only cards that pass get flown. Prefer industrial pSLC or MLC cards.
- **Cost:** about $45-105 for the eMMC (the board agent picks: 128 GB or more, -40 C if it can, $100 or less) plus
  via-in-pad, 11 bank-7 pins (8-bit routed, 4-bit used at first) and about 2 cm2.

## 3. The ZED-F9P link: each F9P's Qwiic I2C port, read only by us

- **Each port has its own message rates:** "A protocol (e.g. UBX, NMEA) can be assigned to several ports
  simultaneously, each configured with individual settings (e.g. baud rate, message rates, etc.)" (ZED-F9P Integration
  Manual UBX-18010802 R12, §3.8). The I2C keys are separate, so setting them leaves the rates the Cube set on UART1 and
  the RTCM on UART2 unchanged (F9 HPG 1.32 Interface Description, UBX-22008968):
  - CFG-MSGOUT-UBX_RXM_RAWX_I2C 0x209102a4
  - CFG-MSGOUT-UBX_RXM_SFRBX_I2C 0x20910231
  - CFG-MSGOUT-UBX_TIM_TP_I2C 0x2091017d
  - CFG-MSGOUT-UBX_NAV_PVT_I2C 0x20910006
  - CFG-MSGOUT-UBX_MON_COMMS_I2C 0x2091034f
  - CFG-I2COUTPROT-NMEA 0x10720002 (default on; we turn it off)
- **ArduPilot never touches the I2C port.** I checked all four files of master's u-blox driver: AP_GPS_UBLOX.cpp
  and .h, AP_GPS_UBLOX_CFGv2.cpp, AP_GPS_UBLOX_CFG_List.h.
  - None contains an I2C, USB or SPI key.
  - The moving-baseline lists set only UART1 and UART2 keys, e.g. config_MB_Rover_uart2: CFG_UART2_BAUDRATE 460800,
    CFG_UART2INPROT_RTCM3X 1, CFG_UART1INPROT_RTCM3X 0.
  - Message rates use the short CFG-MSG form, which applies to the port it arrives on.
  - **Two side effects:**
    - GPS_SAVE_CFG sends CFG-CFG with SAVE_CFG_ALL, which would also persist our RAM-layer I2C settings. That is harmless.
    - If GPS_AUTO_CONFIG is set to its clear-config option, the CFGv2 path deletes every key from BBR and flash
      (CFG-VALDEL, key 0x0FFF0000) and soft-resets the F9P, once. Our RAM settings vanish with the reset, so the firmware
      re-applies them whenever its messages stop.
- **An unread I2C port can't hurt the Cube's UART.**
  - When a port's buffer overflows, "new messages to be sent will be dropped" (Integration Manual §3.8.1).
  - The I2C port also times out "if no activity for 1.5 s" unless CFG-I2C-EXTENDEDTIMEOUT is set (Interface
    Description, CFG-PRT flags), so we leave that key at its default.
  - If our board dies, the F9P stops queueing for I2C within 1.5 s.
- **We can watch the Cube's link from our side.** UBX-MON-COMMS, polled on I2C, reports every port's txPending,
  txUsage and overrunErrs, including UART1's. The firmware logs it, which proves in flight that we don't disturb the
  Cube.
- **Bandwidth:** RXM-RAWX is 16 + 32 bytes a signal. A dual-band F9P tracks about 50-60 signals, so about 1.9 kB an
  epoch: 2 kB/s at 1 Hz, which fits a 100 kHz bus (about 8 kB/s) with margin. 5 Hz needs 400 kHz.
- **Rules for our firmware:**
  - write only the RAM layer;
  - write only I2C-port keys, never CFG-RATE, CFG-TP, the GNSS signal set or the dynamic model, which belong to the
    autopilot;
  - poll at 10-20 Hz (under the 1.5 s timeout);
  - re-apply the keys at each power-up.
- **RTCM:**
  - ArduPilot forwards RTCM corrections it receives over MAVLink (GPS_RTCM_DATA, from the ground station through the
    telemetry radio) to the GPSes ([ArduPilot GPS for Yaw](https://ardupilot.org/copter/docs/common-gps-for-yaw.html)).
  - With GPS1_TYPE 17 (moving-baseline base) and GPS2_TYPE 18 (rover), and GPS_DRV_OPTIONS bit 0, the base's RTCM for
    yaw goes straight over the UART2 cross-link, not through the autopilot.
  - PX4 is the same: "UART2 carries RTCM between the modules", and the main GPS is the rover
    ([PX4](https://docs.px4.io/main/en/gps_compass/u-blox_f9p_heading.html)).
  - None of it involves the I2C or USB ports.
- **Rejected options:**
  - **Tapping UART1:** it routes flight-critical GPS wiring through a board under the frame, and it sees only what the
    Cube enabled.
  - **USB:** it needs a USB host on our side.
- **A backup that needs no hardware:** ArduPilot's GPS_RAW_DATA logs RXM-RAWX in the Cube's own log, on UART1.

### The connection

- **Two separate I2C buses, one a F9P,** both left at the default address 0x42, so nothing is written to the F9Ps'
  flash.
- **Each bus goes through a TI TCA4307 hot-swap buffer with stuck-bus recovery** (C880333, 7,392 in stock, $3.09) at
  our end, run at 100 kHz.
  - Its EN pin is driven from the Qwiic cable's 3.3 V (through 10 k, with 100 k down), so the buffer connects only while
    that F9P is powered. Nothing back-feeds an unpowered F9P.
  - READY goes to the FPGA.
  - The cable-side pull-ups are the SparkFun board's (plus the F9P's internal ones). Ours are DNP.
- **Connector, one a F9P: JST-GH 6-pin** (SM06B-GHS-TB):
  1. QWIIC_3V3 (sense only)
  2. SDA
  3. SCL
  4. GND
  5. TIMEPULSE
  6. GND
- **The cable:** a Qwiic JST-SH 4 (black GND, red 3.3 V, blue SDA, yellow SCL) at the F9P end, plus a wire from the
  SparkFun board's PPS pin. Each signal is twisted with a ground, 1 m at most. The SH connector has only a friction
  lock, so secure it with a tie or adhesive.
- **Both F9Ps' TIMEPULSEs come in:** two PPS inputs, cross-checked, each corrected by its TIM-TP qErr.
- **If the bench or flight shows I2C errors** (the firmware counts NACKs, recoveries and UBX checksum failures), the
  upgrade is a small board on the top deck with PCA9615 differential I2C. It is designed only if it's needed.

### The flight controller: TELEM2, unchanged

- The Pixhawk-standard 6-pin port stays as designed: MAVLink 2 on the Cube Orange's TELEM2 (SERIAL2_PROTOCOL 2,
  BRD_SER2_RTSCTS 2, 460800 or 921600 baud).
- Logging the Cube's state (SYSTEM_TIME, GLOBAL_POSITION_INT, ATTITUDE) with our IMU, sensors and sample counter lines up
  the two logs for comparison.

## 4. The pod (Brain-1)

- **Storage:** the Brain-1's own microSD is its boot card too, so each card in the pile carries the boot image plus a
  recording partition. The pod's cover should block the slot.
- **The F9P link:** the same two GH-6 connectors and TCA4307s, on SYZYGY S lines.
  - S7, S14, S6 and S15 carry the two buses; S16 carries the second TIMEPULSE (the first stays on S11).  (RC2.1's
    pins.  RC3, 2026-12-08: S13/S15 for F9P A's SDA/SCL, S16/S14 for F9P B's, S10 for the second TIMEPULSE, S11 as
    before: docs/INTERFACES.md section 1.)
  - The Brain-1 reads them through PL I2C masters.
- **TELEM2:** J406 unchanged.
