# Campaign guide: the heated zone's set point, calibration and settle times

For whoever plans and flies a campaign with either board: the pod (DroneChirp-TXR, RC2.1; RC3 where it says so) or
DroneChirp-ECP5.
One file for both boards; it is the same in both repos.

It answers five questions:
1. What set point to use for the campaign's air temperature.
2. Where, and in what air, to calibrate.
3. How long to wait before a map, and what status bit to wait for.
4. How to handle the board on the ground on a hot day.
5. What to log.

**Nothing here is measured.** Every number comes from the plate model: `sim/thermal_window.py` (the set points) and
`sim/thermal_transient.py` (the times), written up in [THERMAL.md](THERMAL.md) sections 12-15 (each board's own copy). The first board's
bring-up (the pod's [docs/BRINGUP.md](https://github.com/gallicchio/DroneChirp-TXR/blob/main/docs/BRINGUP.md), phase 8;
the ECP5's bring-up will follow its pattern) replaces them. The rule and the limits were adopted by the
coordinator on 2026-12-01.

## 1. The set point for the campaign's air

**The rule** (the coordinator, 2026-12-01):
- **the pod's RC3 and DroneChirp-ECP5:** set point = flight air + 55 C, held between 25 and 65 C;
- **the pod's RC2.1:** set point = flight air + its own offset, held between 25 and 65 C. The offset is +48 C until
  bring-up step 3.6 has measured the pod's +5V under heater load; then take it from the table below;
- **every board, above 36 C air:** set point = flight air + 29 C, up to 70 C;
- 65.00 C is the default. It serves flight air from about +10 to +36 C (RC3, ECP5) and +17 to +36 C (RC2.1 at +48).

| Flight air | Pod RC2.1 (at +48) | Pod RC3 | ECP5 |
|---|---|---|---|
| -20 C | 28 C | 35 C | 35 C |
| -10 C | 38 C | 45 C | 45 C |
| 0 C | 48 C | 55 C | 55 C |
| 10 C | 58 C | 65 C | 65 C |
| 20 C | 65 C | 65 C | 65 C |
| 30 C | 65 C | 65 C | 65 C |
| 40 C | 69 C | 69 C | 69 C |

**Why there is a window.** The zone's four heater loops regulate only while the set point is far enough above the
air for every loop to need some heat, and near enough for every loop to have enough.
- Too close to the air, and the zone's own parts hold it above the set point: a loop sits at 0 W.
- Too far above the air, and a heater group reaches its limit.
- A set point outside the window costs 5 to 20 times the level stability of one inside it (section 3).

In flight, with the cover on (hover and transit, the cover's h 10 % either way, and headroom: every loop between
0.05 W and 95 % of its limit), the set point may sit this far above the air:

| Board | At the nominal supply | At the supply's low corner | The rule's offset |
|---|---|---|---|
| Pod RC2.1 | 26.8 to 60.5 C | to about 50 C with +5V at 4.52 V | +48 C (or step 3.6's) |
| Pod RC3 | 26.5 to 63.0 C | to 56.6 C (SYZYGY 5 V at 4.50 V, 3.3 V at -5 %) | +55 C |
| ECP5 | 26.1 to 61.5 C | to 57.0 C (+5V_HEAT at its 4.67 V drone minimum) | +55 C |

The cold side is the low-corner cold end less about 2 C, so the rule holds with any supply inside its tolerance.

**RC2.1's offset from its measured +5V.** RC2.1's BCP56 loops need about 4.9 V of +5V for full current, and its +5V
sags under heater load. Step 3.6 of the pod's bring-up records +5V with all four loops at full command; use that
reading:

| +5V under heater load | 4.52 V | 4.60 V | 4.70 V | 4.80 V | 4.90 V | 4.95 V or more |
|---|---|---|---|---|---|---|
| Cold end, flight | 50.1 C | 52.0 C | 54.4 C | 57.2 C | 59.5 C | 60.5 C |
| RC2.1's offset | +48 C | +50 C | +52 C | +55 C | +57 C | +58 C |

**The limits the firmware enforces:** a commanded set point between 25.00 and 70.00 C.
- 70 C is set by parts. On a 40 C day at 70 C the parts rated for 85 C with no dissipation of their own (band and tap
  switches, baluns, SAW filters) sit at 77-78 C. The junctions have room: the PLL about 92 C of 125 C.
- 25 C serves flight air down to about -30 C (RC3, ECP5) and -23 C (RC2.1 at +48).
- The firmware stores the set point as a number; the rule is the operator's, and this file holds it.

**The status bit to watch: "loop at floor or limit".** It sets when a loop has stayed under 50 mW, or over 95 % of
its group's limit, or the heaters' total over 95 % of the cap, for 10 s. If it sets in flight, the set point is wrong
for the air (or the supply is short). Land, change the set point, and calibrate at the new one.

## 2. Where and in what air to calibrate

**Calibrate at the set point you will fly.** A calibration holds only at its own set point: the firmware flags a
difference of more than 0.10 C. A whole-zone shift of 0.1 C is 0.001 dB of level and 0.2 ps of delay.

**Calibrate with the cover on and the fan on the cover** (one 120 mm fan, 5.5 +- 1 m/s; THERMAL.md section 4). The fan
makes the cover's outside as it is in prop wash, so only the air temperature differs between the calibration and
the flight.

**Calibrate in air below the set point by** 31.4 to 58.7 C (pod RC2.1), 30.6 to 60.0 C (pod RC3) or 28.1 to 58.2 C
(ECP5). The loops must regulate during the calibration too.

| Flight air | Pod RC2.1 (at +48): set point, calibration air | Pod RC3 | ECP5 |
|---|---|---|---|
| -20 C | 28 C: -30 to -4 C | 35 C: -25 to +4 C | 35 C: -23 to +6 C |
| -10 C | 38 C: -20 to +6 C | 45 C: -15 to +14 C | 45 C: -13 to +16 C |
| 0 C | 48 C: -10 to +16 C | 55 C: -5 to +24 C, a 22 C lab is fine | 55 C: -3 to +26 C, a 22 C lab is fine |
| 10 C | 58 C: 0 to +26 C, a 22 C lab | 65 C: +5 to +34 C, a 22 C lab | 65 C: +7 to +36 C, a 22 C lab |
| 20 to 30 C | 65 C: +7 to +33 C, a 22 C lab | 65 C: as above | 65 C: as above |
| 40 C | 69 C: +11 to +37 C, a 22 C lab | 69 C: +9 to +38 C, a 22 C lab | 69 C: +11 to +40 C, a 22 C lab |

(Each range is the set point less the calibration band, rounded inward.)

**A cold campaign needs a cold calibration.** A 22 C lab is too warm when the flight air is colder than about
+5 C (pod RC2.1 at +48), -2 C (pod RC3) or -5 C (ECP5): at the campaign's set point (under 53.4, 52.6 or 50.1 C) the
lab's loops would sit at 0 W and the zone would run hot and unregulated. The reason: under the cover, the zone's own
parts hold it about 25-31 C above the air with every heater off (more with the lab's fan at the low end of its h), so a
set point less than that above the calibration air leaves some loop with nothing to do. The calibration must
regulate, as the flight does, or it calibrates a different temperature map.
- Calibrate on site, in the campaign's own air, with the fan on the cover. This is the best case at any temperature:
  the calibration and the flight then differ only by the fan against the prop wash.
- Or calibrate in a cold box or a cold room held inside the range in the table.
- **A stronger fan does not substitute.** The foam, not the outside air, sets the zone's heat loss. However hard the
  fan blows, the zone's h rises at most 12 % above flight's, which moves the loops' floor by under 3 C.
- A thinner cover for the calibration does not substitute either: the calibration must see flight's h.

## 3. Warm-up, and the wait before a map

**Wait for the "ready to map" status bit.** It sets when all four loops have been inside +-0.2 C of the set point, no
loop is at a floor or limit, and the heaters' total power has changed by less than 30 mW over the last 120 s.
In every case modelled, that marks the output level within 10^-3 of where it ends. For 3 x 10^-4, the firmware's
tighter criterion is 18 mW over the last 180 s.

| After | Typical wait for "ready to map" | Allow | For 10^-4, allow |
|---|---|---|---|
| Switching the heaters on from cold, on the ground, 0 C | 12 min | 15 min | 25 min |
| A take-off on a cold or mild day | 7 min | 5 min is the least; 7 is safer | 10 min |
| A take-off on a hot day (40 C) | 10 min | 10 min | 15 min |
| A change from hover to transit, or back | 3.5 to 5.5 min | 5 min | 6 min |

- The +-0.2 C band alone is not enough. After a cold take-off the loops are back inside it in 4 minutes, but the level
  takes 5 minutes to come within 10^-3 and 10 minutes for 10^-4: the cover and the carrier are still drifting.
- A flight lasts 17 to 20 minutes. On a hot day, spend the settling time on the ground with the props or a fan
  running (section 4), not in the air.
- The firmware's warm-up timeout is 20 minutes. From cold at 0 C in still air the loops reach the band in 7 minutes
  at 65 C and 8.3 minutes at 70 C.

**Within a map,** a change between hover and transit shifts the level by 0.001 to 0.004 dB when the set point follows
the rule (10^-3 is 0.0043 dB). Fly a map in one regime where the plan allows, and keep one attenuator state through
it.

**Change the set point only on the ground, or with the outputs muted.** A new set point invalidates the calibration
and restarts the warm-up.

## 4. On the ground on a hot day

**In still air at 40 C the zone cannot regulate at any set point.** The zone's own parts hold it above the set point
with every heater at 0 W:
- the pod's loop sensors read up to 74 C;
- the ECP5's read up to 76 C.

So:
- **Pre-condition with the props turning or a fan on the cover** before take-off. "Ready to map" will not set in
  still hot air.
- **Keep the board shaded.** Sun on the cover is not in the model, and it adds to the same problem.
- **Do not leave the ECP5 powered and parked in still air near 49 C or above.** Its loop sensors then reach the 85 C
  over-temperature level with no heater on, and the firmware mutes the outputs. The pod reaches it near 51 C.
- The over-temperature levels stay at 85 C (trip) and 80 C (clear) on both boards.

## 5. What to log

At 1 Hz or faster, in flight and during the calibration:
1. each loop's sensor temperature and commanded power, and its measured current;
2. the heaters' total power and the cap in force;
3. the set point, and the set point stored with the calibration;
4. the status bits: "ready to map", "loop at floor or limit", the zone band, over-temperature;
5. every other thermometer on the board, and the one at the supply's entry;
6. the two thermistors under the transmit flip-flops and the two +2V5_CML Kelvin taps (ECP5 from rp13; pod from RC3);
7. both level detectors;
8. the injection fold's reading, and the eye-dither edges when they run;
9. the air's temperature and pressure where the board measures them, and the input voltages and currents.

The heaters' total is the best single record of the air flow the board was in. Keep it at full rate even when the
rest is decimated.

## 6. Where the numbers come from

| Number | Value | From |
|---|---|---|
| Flight band of (set point - air), pod RC2.1 | 26.8 to 60.5 C | `build/thermal_t1/window_rc21.txt` (pod repo) |
| Flight band, pod RC3 | 26.5 to 63.0 C | `build/thermal_t2/window_podA.txt` (pod repo; layout A) |
| Flight band, ECP5 | 26.1 to 61.5 C | `build/thermal_t1/window_pl_t1.txt` (ECP5 repo) |
| Calibration band, pod RC2.1 | 31.4 to 58.7 C | the same pod RC2.1 file |
| Calibration band, pod RC3 | 30.6 to 60.0 C | the same pod RC3 file |
| Calibration band, ECP5 | 28.1 to 58.2 C | the same ECP5 file |
| Cold end at the supply's low corner | pod RC3 56.6 C, ECP5 57.0 C | the pod repo's `build/thermal_t2/window_podA.txt`, `window_ecp5.txt` (Simulation agent S6's derated powers) |
| RC2.1's cold end against +5V | 50.1 C at 4.52 V to 60.5 C at 4.95 V | `build/thermal_t1/window_lowv.txt` (pod repo), each group at +5V (+5V - 0.5 V) / 11 ohm |
| Set point limits | 25.00 to 70.00 C | THERMAL.md 14 |
| Calibration tolerance on the set point | 0.10 C | THERMAL.md 14 |
| "Ready to map" | 30 mW over 120 s | THERMAL.md 13; `build/thermal_t1/csv_rc21/` (pod repo) |
| Over-temperature | 85 C trip, 80 C clear | firmware/src/config.h |

Assumed, and to be measured: the cover's h (THERMAL.md section 6), the transit state (30 % more outside convection
than hover), the carrier's lag (180 s), and the board's heat capacity (4.0 kJ/m2 K).
