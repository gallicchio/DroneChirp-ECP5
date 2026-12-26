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
| RFoutB's phase after each lock | the PPS against `OUT A` on a scope over 20 power cycles, together with section 3a. Not the loopback lag alone: it also holds the receiver's own new place | 312.5 MHz is no whole multiple of the reference; steps of 200 ps may show |
| The two lanes' whole-bit offset | section 3a. The loopback lags do not give it | if both serializers and their FIFOs start alike (not known), then by the copper's lengths OUT A plays each bit one clock (200 ps) late. Where both outputs must agree, start lane 0's pattern one bit later than lane 1's (`lane0_start`, [gateware/README.md](../gateware/README.md), "Start phase"). Nothing does it by itself |
| The switches' common nodes | U206.13, U306.13 and U1402.13 with a 10 Mohm probe at power-up | nothing holds them at 0 V; about 2.4 V is expected, leaving slowly |
| The FPGA's junction | its own temperature sensor in still air at room temperature | two estimates put it at 79 and 88 C at 25 C in the room (`THERMAL.md`, last section); the commercial grade ends at 85 C: use a fan |
| The heater loops' gain | a step of the set point on each string | the gains come from a thermal model |

## 3a. Where the two lanes stand after a transmitter reset

**The question.** Each restart of the transmitter may put a lane on another whole word clock (4 ns) or bit (200 ps). The pod does this
on its own transceivers. Here nobody knows. The loopback lag cannot tell: it is the transmitter's place plus the receiver's own
place, and both are new after every restart ([gateware/README.md](../gateware/README.md) section 4, risk 3).

**With a scope** (two channels of 2 GHz or more, and a third for `TRIG OUT`):

1. The same pattern on both lanes, one that has a clear feature, both start positions 0, the same filter row on both. `OUT A` and `OUT B` through
   equal cables, `trig wrap0` on `TRIG OUT`. That output is timed in the fabric, so it marks where the pattern should be.
2. Note three times: `OUT A` after `TRIG OUT`, `OUT B` after `OUT A`, and both loopback lags (`loopback -t 1`).
3. `dcu rx` 50 times, the transmitter left alone. The scope must not move. The spread of the lags is the receivers' own.
4. `dcu restart` 100 times, with the pattern started again each time. Note the same numbers.
5. Read it so:
   - `OUT B` after `OUT A` always the same: the lanes start alike, and one fixed `lane0_start` is right for good.
   - It takes several values: the FIFOs or serializers start apart. The list of values and how often each came is the result.
   - `OUT A` after `TRIG OUT` moves: the chirp moves against the PPS tag too, by that much.
   - The lags' spread in step 3 is 0, and in step 4 they follow the scope: only then may the lag be used in place of the scope.
6. Once more against the PPS (`start --at pps`, the scope on `PPS IN`'s signal): `dp` itself may start on another place, and `TRIG OUT` with it.

**Without a scope,** for `OUT A` against `OUT B` only: the board's own sampler (DCU1) sees either channel through the switch `MON_SEL`, so
one receiver serves both.

1. The same pattern on both lanes. Take a raw snapshot of the monitor's stream, triggered at a count that is a pattern start, with `monsel A`, then
   `monsel B`, then `monsel A` again. The host tool's `capture` has no option for that stream yet: send `CAP_START` with `source` 2 and `lanes` 2.
2. Find each one's place in the pattern. The two A results must agree to the bit, and DCU1's receiver must not have restarted in between; if not,
   discard the set, because switching can make the clock recovery slip.
3. B's place less A's is the offset of the two outputs, apart from the two paths' fixed difference on the board.

**The cure proposed, not built:** after each start, measure the offset in the second way and load `lane0_start` and `lane1_start` turned by that many
bits. A pattern repeats, so this is exact. Restarting until it is right is the other way; the pod needed 4 restarts on average with two places, 31
with five.

## 3b. The block RAMs and the transmitter's resets

The pod lost bits of its checkers' pattern copies, which it reads on the recovered clock, to transmitter resets. The gateware here shuts the block RAMs around every reset
([gateware/README.md](../gateware/README.md) section 20). Whether the ECP5 needs it is not known.

1. A pattern on both lanes, then `memcheck`: all right.
2. `dcu restart` 5000 times (about 20 ms each and the readout), `memcheck` after every tenth. Expected: nothing wrong, ever.
3. The LMX2572 programmed again 100 times without `mem_shut`, `memcheck` after each: this is the case that the gate cannot catch.
4. If anything is found wrong in step 2, the enable alone is not enough: build the DCCA of section 20.
5. To learn whether the ECP5 has the weakness at all, run step 2 with a build from before 2026-12-25 and read the patterns back.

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
