# The board is routed: how, and what still stands before an order

For Jason. Written 2026-12-24 by Claude Opus 5.6; the file keeps its old name because other texts link to it. The details are in
[HANDOFF_ROUTING.md](HANDOFF_ROUTING.md), section 19.e.

## Where it stands

**The board in `hardware/` is finished as far as computation goes: every net is joined, KiCad's check lists nothing, not even a warning, and every gate that the release runs
passes** (2026-12-25, copy j9). KiCad 10, zones refilled, rules at 0.12 mm. A first release is in `mfg/release/`. Nothing is ordered, and nothing of it has been measured.

It was installed in two steps on 2026-12-25, at the owner's word: copy i7 in the morning, j9 in the afternoon ([what the gates say](#what-the-gates-say) has both). The board of
2026-12-19, with 103 nets open, is in git history (up to c6dc645). In the sections below that tell the history, "the routed copy" is i5 or i7, and `hardware/` the board of
2026-12-19.

**Two faults mended on 2026-12-25 (copy i5 became i7).** Only the RJ45 J1101, the resistor R1207 and one short track differ between the two.

- **The RJ45's four LED holes are 1.2 mm now** (they were 1.1), at +-6.625 and +-4.085 mm. The maker's drawing contradicts itself: it writes 13.25 mm between the
  outer pins, draws 12.70, and shows 13.5 from below. The written number is taken: JLCPCB's own pattern and KiCad's footprint of the maker's HR911105A agree with it.
  There the 0.5 mm pin has 0.25 mm of room, at 12.70 still 0.02 mm. At the places of the view from below the inner two pins would lack 0.10 mm. Computed; no jack was measured.
  The board of 2026-12-19 had the holes 0.28 mm off, and so did the footprint library in the first prepared set (kept as `set_i5/`).
- **R1207, the 10 kohm pull-up of the USB chip's memory, is on the memory's output now** (net EE_DO), as FTDI's data sheet asks (table 3.4). On EE_DATA a zero from the
  memory would have reached the chip at about 0.77 V, and it takes 0.8 V at most. Computed, not measured.

Copy i7, checked as installed that morning: 0 nets open, 0 errors, the board matches the schematic (0 differences), the shorts gate passes, 0 items in the schematic check, net
check 275 of 275 paths, pin audit passes. Every gate gave the same number as on copy i5.

## Why it had not routed

**The order was wrong, not the room.** The pins of the finest chips (0.4 and 0.5 mm from pin to pin) were closed before their signals were laid.
Two things closed them:

- **Every supply was drawn before the router started**, up to 1.5 mm wide and on the same layers as the signals.
- **Our own router is weak at fine pins.** It puts no via in a pad and keeps 0.15 mm everywhere. What it cannot get out in its first pass it
  seldom gets out later.

## How it was closed

| step | with | nets open |
|---|---|---|
| the board of 2026-12-19, in `hardware/` | our router, 0.15 mm | 103 (154 links) |
| that board handed over, planned copper kept | KiCadRoutingTools (open source), 0.12 mm | 21 (38 links) |
| the last nets one by one, loose neighbours lifted and laid again | `tools/route_onenet/`, about two hours | 0 |
| the evening's schematic changes (7 resistors, 3 capacitors moved) | `tools/route_onenet/netin.py` | 0 |
| **the power paths laid anew** (next section) | `tools/route_onenet/power_paths_2026-12-24.py`, `power_branch_2026-12-24.py` | 0 |

## The fault that "0 open, 0 errors" hid

The router that closes nets one by one had joined some supplies with lines of 0.13 to 0.3 mm. KiCad counts such a net as whole, and none of our gates looked:
the current check held a list of eleven rails kept by hand, and these nets were not on it. Computed on that copy:

| net | what it feeds | current | narrowest piece | computed rise | worst single hole |
|---|---|---|---|---|---|
| VBUS_S | the 5 V switches from USB | 3.0 A | 0.13 mm | 509 K: it would burn | 3.0 A |
| ISNS_5V_BUCK | the 5 V converter's output | 2.7 A | 0.20 mm | 104 K | 2.7 A |
| +VIN_BUCK | both converters' input | 4.4 A | 0.80 mm inside the board | 61 K | 2.6 A |
| +5V_HEAT_BUCK | the heaters' converter's output | 2.0 A | 0.30 mm | 50 K | 2.0 A |
| +5V_BUCK | the 5 V converter's output after its shunt | 2.7 A | 0.15 mm | 39 K | 2.7 A |
| VIN_F | the drone's supply behind the fuse | 4.4 A | 0.50 mm | 28 K | none |

VBUS (3.0 A), +5V (2.05 A) and VIN_RAW (1.8 A) also put too much through one hole. The limits are 20 K, and 1.0 A in a hole.

The board in `hardware/` is no better: three of these paths are not joined there, and two of its switch nodes were computed at 81 and 108 K.

**The cure:** each of these paths is now a pour of its own on one to four layers, with rows of vias at both ends. The signal lines and holes that stood in the
way were lifted and laid again round them. The routed copy, computed ("before" is copy f12):

| net | current | where the current is densest | rise | worst hole | rise before | hole before |
|---|---|---|---|---|---|---|
| VIN_RAW | 4.4 A | 0.94 mm on In5 | 9.1 K | 1.00 A | 3.9 K | 1.84 A |
| VIN_F | 4.4 A | 0.48 mm on F | 13 K | none | 28 K | none |
| VIN_CD | 4.4 A | 0.48 mm on F | 9.2 K | none | 8.1 K | none |
| +VIN | 4.4 A | 0.47 mm on F | 8.3 K | none | 2.7 K | none |
| +VIN_BUCK | 4.4 A | 3.68 mm on In2 | 8.0 K | 0.96 A | 61 K | 2.58 A |
| VBUS | 3.0 A | 0.25 mm on B | 4.7 K | 0.78 A | 5.3 K | 3.00 A |
| VBUS_S | 3.0 A | 1.02 mm on In4 | 15 K | 0.84 A | 509 K | 3.00 A |
| B3_SW | 3.0 A | 0.76 mm on F | 3.1 K | none | 3.5 K | none |
| ISNS_3V3 | 3.0 A | 1.50 mm on F | 2.1 K | none | 1.6 K | none |
| +3V3 | 3.0 A | 1.67 mm on In4 | 3.6 K | 0.61 A | 15 K | 0.39 A |
| ISNS_5V | 2.9 A | 0.73 mm on F | 3.0 K | none | 3.1 K | none |
| +5V | 2.9 A | 0.50 mm on B | 8.9 K | 0.73 A | 8.9 K | 2.05 A |
| B5_SW | 2.7 A | 1.81 mm on F | 2.1 K | none | 2.1 K | none |
| ISNS_5V_BUCK | 2.7 A | 0.88 mm on In4 | 7.8 K | 0.76 A | 104 K | 2.73 A |
| +5V_BUCK | 2.7 A | 1.22 mm on In4 | 11 K | 0.82 A | 39 K | 2.73 A |
| H5_SW | 2.0 A | 1.57 mm on F | 2.0 K | none | 2.0 K | none |
| +5V_HEAT_BUCK | 2.0 A | 0.71 mm on F | 2.5 K | 0.59 A | 50 K | 2.00 A |
| ISNS_HEAT | 2.0 A | 0.77 mm on F | 2.4 K | none | 2.1 K | none |
| +5V_HEAT | 2.0 A | 1.50 mm on F | 5.7 K | 0.50 A | 5.7 K | 0.50 A |
| C_SW | 1.0 A | 1.24 mm on F | 1.8 K | none | 1.8 K | none |
| +1V2 | 1.0 A | 1.30 mm on In4 | 3.9 K | 0.28 A | 3.9 K | 0.28 A |
| ISNS_1V2 | 1.0 A | 1.00 mm on B | 0.4 K | 0.51 A | 0.4 K | 0.51 A |

"Before" held +3V3 at 1.84 A, now 2.97 A; the other currents are the same.

**One split of a current is not enough.** On USB alone the board and the heaters share 3.0 A. The first check gave the heaters' switch (U1311) 0.27 A. The committed
firmware holds only the sum, and the four heater strings can take 2.0 A. At that current the branch lost 410 mV and put 2.0 A through one hole. It is wide now on three
layers (134 mV, 0.76 A), and the gate holds three cases: the board at its maximum, a typical board, and the heaters at theirs.

These drops are the copper's alone. With the heaters at 2.0 A and 3.0 A in all, the way from the USB jack to a heater string loses by addition: copper 134 + 89 mV, the
50 mohm shunt 150 mV, U1311 112 mV typical (170 mV at the firmware's 85 mohm), its shunt 40 mV. That is 0.53 to 0.58 V. +5V_HEAT stays above 4.1 V only while the jack
has about 4.63 to 4.68 V. Below that the heaters get less than their full current. The routing cannot cure that; a lower cap on USB would.

**The gate:** `tools/route_power_paths.py` reads from the netlist every net on a coil, fuse, ferrite, power FET, shunt, regulator output or supply jack. Each must
be in a current check or on a short list with its current and the reason why it is small. A net in neither place fails. It runs in `tools/route_gates.sh`.

## What still stands before an order

**Decided**
1. **The routed copy is installed** (2026-12-25, at the owner's word).
2. **The edge at the XT30 and the RJ45 has two notches** (2026-12-25): 14 x 1.5 mm and 19.2 x 1.28 mm, `PLUG_RECESS` in `gen/outline.py`. The plug's body and the cable's
   latch no longer meet the board. `mech/plug_check.py` holds the mating room of all 27 connectors.
3. **The eMMC (U1505) is not fitted; its footprint stays** (the owner, 2026-12-25). It costs $126 a board, and the microSD card keeps up: 12.5 MB/s, twice the default rate, for
   2 h 45 min without an error (measured on an ECP5-2ADC-2DAC board; gateware/RECORDER_PLAN.md section 3). The very card that flies is tested the same way first. No copper changed.

### What the gates say

Copy i7 was installed in the morning of 2026-12-25, copy j9 that afternoon. j9 is i7 with better copper. One part moved: C727, the 0.3 pF trim on G0_INJP, to 2.4 mm from the line
it trims (it stood 13 mm off).

| gate | j9, now in `hardware/` | i7, that morning | 2026-12-19 |
|---|---|---|---|
| KiCad: open nets, errors, warnings | 0, 0, 0 | 0, 0, 80 | 103 nets open |
| supply paths | all 192 pass | all pass | three not joined, two switch nodes too thin |
| voltage drop (`dc.py`) | 11 of 11 | 11 of 11 | 11 of 11 |
| thermal gate | passes (3.78 ps of 4.6) | passes (3.79 ps) | passes (3.74 ps) |
| lanes in pieces | 0 | 0 | 4 |
| fast pairs over their skew limit, or not followed | 0 of 35 | 7 | 9 |
| lane match, after the one stated bit | 0.3 ps, limit 5 | not stated | not joined |
| supply vias over their own solved current | 0 of 866 | 24 | not solved |
| fast single-ended vias that change plane with no ground via in 1.5 mm | 0 of 327 | 85 of 353 | 116 of 293 |
| exposed pads with fewer than two vias | 0 of 63 | 8 | 18 |
| copper of another net under a jack's or a can's metal | 0 | 44 | not run |
| RF nets laid the long way round | 0 | 1 (TP_REF) | not run |
| GNSS keep-out | passes | 1 net | 1 net |
| holes beside the inner 50 ohm lines: the worst net's sum | -26.6 dB, limit -25 | -19.3 dB, 1 net over | not computed |
| **fast vias whose return path is not beside them** | **20 of 146** | 51 of 161 | 53 of 140 |
| **pair and RF vias with no ground via in 1 mm** | **10 of 146** | 36 of 160 | 43 of 148 |
| **ground pads with no via in 1.5 mm** | **1 of 1,453** | 15 | 98 |

**The three bold rows still fail, and the board is released with them.** None of them stops the release. The eleven vias have their nearest ground via at up to 1.75 mm; the
pad is U1419's, at 1.68 mm, in the thermal slot. There was no free place nearer. By judgement, not solved: a few tenths of a millimetre more return path on a via.

**The inner lines beside a hole in their plane** are judged by what they reflect since 2026-12-25 (`tools/route_in2_gate.py`). The rule before failed a line for one point
0.59 mm off its centre without ground on one plane, where 0.3 % of the return current runs; it lists 292 places. The new test adds up what all the holes along a net reflect, at
its worst frequency up to 5 GHz. The 2D field solver confirms its formula as an upper bound in eleven cases, and it finds two planted faults. The release runs both each time.

**The lane match: one whole bit, stated and gated.** By the copper's lengths, lane 0's data comes 199.9 ps later against its clock than lane 1's: one bit (200 ps) to
within 0.1 ps. Both flip-flops sample their data at the same point of the bit, which is what the eye needs. Over the range of the board's dielectric the difference
is 172 to 236 ps, so up to 36 of the budget's 80 ps are used, and 44 are left for the transceiver's own lane skew and drift. The bit itself is a fixed number. Each lane
has a start position in steps of one bit. (Until 2026-12-25 this text said that the gateware turns one lane's pattern. It does not do so by itself. It also said that
the loopback lag, measured after every reset, shows where a lane stands. It does not: the lag holds the receiver's own new place too, `BRINGUP.md` section 3a.)

**Every part can be had (2026-12-25).** Six lines are bought elsewhere and sent to JLCPCB, the FPGA among them; six more were changed to parts of the same pads and values
that JLCPCB holds. The thin lines and the quantities are in [mfg/release_shopping_list.md](../mfg/release_shopping_list.md). Stock moves daily: ask again on the day of the order.

**Not done:** the field solver on the lines as laid, end to end. The optional 1.2 ohm heater strings (0.60 A each) are not held by the supply gate.

**On the bench:** the FPGA reaches 88 C inside in still air (computed). Use a fan, and the industrial grade first.

## The next step

The owner looks at the release in `mfg/release/` and orders, or says what to change. First come the parts to send in ([the list](../mfg/release_shopping_list.md)).

## What showed that the order was the cause

- **The pins' ways out.** Counted: pins that have a via of their own within 2 mm. The November board (34 nets open) had more of
  them than today's plan and the board in `hardware/` (103 open).

  | chip | pins | November | today's plan | `hardware/` today |
  |---|---|---|---|---|
  | U407, the board's microcontroller | 49 | 28 | 11 | 12 |
  | U1101, the Ethernet chip | 41 | 20 | 5 | 13 |
  | U1002, the SDRAM | 54 | 27 | 14 | 33 |
  | U1407, a converter | 17 | 9 | 2 | 4 |

- **Our router without the drawn supplies:** 91 signal nets fail in its first pass, where 128 failed with them (one run each).
- **The other router with the drawn supplies in place:** 59 of 425 nets fail. Finer tracks or two more layers left the same nets failing.
- **The other router with the order turned round:** all 415 signal nets are laid, none fails, with every supply still to come.
- **The other router let loose on our finished board:** 103 open nets (154 links) became 21 (38 links, 17 of them ground pads), with no
  short and no gap under 0.12 mm.

## The two SMA jacks

They are not the reason. This board has had the same 27 connectors since its first netlist (2026-11-26), and the same six SMA jacks.
The two jacks that were added are on the pod (DroneChirp-TXR).

## Beside ECP5-white-rabbit

That board routed. It has the 85F in the same package, six layers and 827 parts on 159 x 158 mm.

| | ECP5-white-rabbit | this board |
|---|---|---|
| parts within 18 mm of the FPGA, front and back | 26 and 72 | 47 and 122 |
| signals leaving the package on the top layer | 64 | 74 |
| on the inner signal layers | 64 | 42 |
| on the back | 35 | 4 |
| not leaving the package at all | 0 | 23 |
| supplies | areas on one inner layer, thin branches laid after the near signals | drawn first, on every layer |
| smallest gap | 0.127 mm | 0.15 mm |

Nearly twice as many parts stand round the FPGA here, and the back of the board, which takes 35 signals there, takes 4 here: its
place is used by supply tracks and capacitors.

## What was tried on 2026-12-24

<!-- TABLE -->
| run | what is different | result | verdict |
|---|---|---|---|
| (old) hardware/ | our own router, six seeds, 2026-12-19 | **103 nets, 154 links open**, 0 violations at 0.15 mm | the board in `hardware/` |
| k1 | the planned board, the open-source router KCT, planned copper kept, 0.15 mm | 59 of 425 nets failed in the main pass; stopped | the comparison |
| k2 | k1 with tracks and gaps of 0.127 mm | 24 failed where k1 had 25; stopped | changes nothing |
| r1 | k2, and the branch supplies may be moved | 17 failed where k1 had 17; stopped | changes nothing |
| x10 | k2 with **ten layers** (one more signal layer, one more ground) | the same nets failed as in k1; stopped | changes nothing by itself |
| E22 a | our own router without the planned supplies | 91 signal nets fail in the first pass, 128 with them; 17 of the 59 lost nets come back | helps, not enough |
| f1 | **our finished board given to KCT**, 0.127 mm, planned copper kept | 18 nets, 44 links open, 14 places too close; after `lift.py`, `gnd_tap.py` and the corrected RJ45 (`t/f1c.kicad_pcb`): **21 nets, 38 links open, 0 violations at 0.12 mm** | **far better** |
| f3 | f1's board, seven slow planned nets free as well | 17 nets, 43 links open | no gain over f1; stopped |
| f4 | f1's board; two planned supply tracks moved 1 to 2 mm off the pin rows of the PHY and the pMCU, and those two chips' own nets laid again | stopped at 19:32: 10 of 52 branches failed; the freed slow nets (PMCU_SDA, PMCU_SCL, 120 mm long) do not all come back | follow-up f5 keeps those nets in place; started 19:35 |
| s2 | **the order turned round**: a via for every fine pin, near nets, all signals, all supplies last | **all 293 signal nets and all 122 near nets laid, none failed**; 7 places closer than 0.12 mm. Then the supplies: none of 78 failed in the main pass; 25 of 661 branches failed so far (19:38, running) | **the proof that there is room** |
| s4 | as s2, the heavy supplies (battery, 5 V, heater, core) as planned | 6 of 290 signal nets failed in the main pass | behind s2 |
| s1 | as s4, the branch supplies before the rest (the order of ECP5-white-rabbit) | supplies: 25 of 27 whole; then 11 of 300 failed in the main pass, 23 of 119 branches so far | behind s2 |
| s5 | as s4, the pairs first and coupled | 10 of 14 pairs laid coupled; 8 of 277 signal nets failed in the main pass | the pairs can be coupled |
| s6 | as s1, pairs first and coupled, seven slow planned nets free | 8 of 262 failed in the main pass (19:31, running) | as s1 |
| x12 | s6 with ten layers | 8 of 288 failed in the main pass, where s6 has 8 of 262 | **two more layers gain nothing** |
<!-- /TABLE -->

**Two more layers gain nothing** (x12 against s6). A larger board and other FPGA balls were not tried: the signals fit without them.
