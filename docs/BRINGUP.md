# DroneChirp-ECP5: bring-up

Short list for the first board, started 2026-12-24. Nothing here has been measured. No board exists.

## 1. DC on the jacks: read this before any cable

**This board puts no DC on any antenna jack or RF jack.** Traced in the netlist (2026-12-24) from each centre pin through every resistor and coil:

| Jack | At the centre pin | DC there |
|---|---|---|
| J701, J801 `GNSS 1`, `GNSS 2` | a capacitor (C701, C801) and an ESD diode, nothing else | none; an active antenna gets no power from this board |
| J201, J301 `OUT A`, `OUT B` | the 10 dB pad: 95.3 ohm to ground, 71.5 ohm to the attenuator U204, U304 | 0 V, **and no DC may come in** |
| J101 `REF IN` | a resistive pad to ground | 0 V |
| J402 `PPS IN` | 49.9 ohm to ground | 0 V |
| J1401 `TRIG OUT` | a logic output through 34 ohm | 0 or 3.3 V, by design |
| the MMCX test jacks | a capacitor in series | none |

**The pod is different. Its `ANT A` and `ANT B` jacks give out 3.2 V for an active antenna.** So:

- **Never join a pod `ANT` jack to `OUT A` or `OUT B` of this board without a DC block.** 3.2 V there puts 0.11 W into R212 (R312), a 95.3 ohm 0402
  part, and 1.8 V onto the attenuator's RF pin, which its data sheet wants at 0 V.
- The same holds for a bias tee, or a receiver that feeds its antenna, on `OUT A`, `OUT B` or `REF IN`.
- An active antenna on `GNSS 1` or `GNSS 2` needs its own bias tee, with the DC side towards the antenna.
- Check with a meter first: every jack in the table reads 0 V to its shell with the board on, `TRIG OUT` apart.

## 2. First power

1. A bench supply at 12 V with its limit at 1.5 A, on J1301. No heater, no antenna, no Ethernet.
2. The rails in the order of `POWER_BUDGET.md`: +5V, +3V3, +1V2, the 2.5 V rails, the SerDes' rails. Each within 3 %.
3. The microcontroller (over SWD, then its console) reads every rail's current; compare with the budget's "typical" column.
4. Only then the FPGA's image over JTAG. On a board from the netlist before 2026-12-24, do not open the FT2232H's first port as a serial port:
   its DTR# line (ADBUS4) reloads the FPGA. The board in `hardware/` since 2026-12-25 has the line on ADBUS7, which is an input in serial mode.
5. The heaters last, one string at a time, with the thermal camera on.

## 3. Things only the board can say

| What | How | Why |
|---|---|---|
| The PLL's loop | the phase noise of `CLK TP` from 1 kHz to 1 MHz, at the 125 MHz reference | the model's loop gain was 2 pi too high until 2026-12-24; the new pump setting is computed: 68 kHz, 65 degrees |
| RFoutB's phase after each lock | PPS against the loopback over 20 power cycles | 312.5 MHz is no whole multiple of the reference; steps of 200 ps may show |
| The two lanes' whole-bit offset | the loopback lag of each lane, after a transceiver reset; then OUT A against OUT B on a scope with the same pattern on both | by the copper's lengths OUT A plays each bit one clock (200 ps) late. Where both outputs must agree, start lane 0's pattern one bit later than lane 1's (`lane0_start`, [gateware/README.md](../gateware/README.md), "Start phase"). Nothing does it by itself |
| The switches' common nodes | U206.13, U306.13 and U1402.13 with a 10 Mohm probe at power-up | nothing holds them at 0 V; about 2.4 V is expected, leaving slowly |
| The FPGA's junction | its own temperature sensor in still air at room temperature | two estimates put it at 79 and 88 C at 25 C in the room (`THERMAL.md`, last section); the commercial grade ends at 85 C: use a fan |
| The heater loops' gain | a step of the set point on each string | the gains come from a thermal model |

## 4. For the next revision

- **L1302, the 3.3 V converter's coil, saturates before the converter limits its current.** The SWPA4030S2R2NT saturates at 4.9 A or less; the LM61460 limits at 8.9 to
  11.5 A, and its data sheet asks for a coil that does not saturate below that. At the budget's 1.9 A (3.0 A at every maximum) the coil is fine. In a short on +3V3 the
  current runs away until the limit acts: set the bench supply's current limit low at first power. The cure is a 2.2 uH coil of 11 A or more. A moulded 4.1 mm coil that
  fits the pads to 0.07 mm is on JLCPCB's list (C39676081, listed at 10.5 A to saturation, 22 mohm). Its data sheet could not be read on 2026-12-25, so it was not taken.
  Measure one before it goes in.

## 5. Lights and test pads whose names did not fit on the board

Seen from the top, the XT30 at the upper left. The row of lights has short words under it: 5V, 3V, (none: DONE), 0, 1, 2, 3.

| Part | What | Where |
|---|---|---|
| D1302, D1303 | +5V and +3V3 are there | top edge between the XT30 and the USB jack, the first two lights |
| D1001 | DONE: the FPGA is configured | the third light |
| D1002, D1003, D1004, D1005 | LED0, LED1, LED2, LED3 (gateware) | the next four, left to right |
| TP1404, TP1405, TP1406 | SNS_SCL, SNS_SDA, PMCU_SCL | the block of eight pads near the lower edge, first row, left to right |
| TP1407, TP1408, TP1409 | PMCU_SDA, SPI_SCK, SPI_MOSI | second row |
| TP1410, TP1411 | PPS_GPSDO, PPS_F9P | third row |
