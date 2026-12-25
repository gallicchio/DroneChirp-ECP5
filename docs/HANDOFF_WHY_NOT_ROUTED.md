# Why the board does not route, and the ways out

For Jason. Written 2026-12-24 by Claude Opus 5.6, from the runs of that evening. The details are in
[HANDOFF_ROUTING.md](HANDOFF_ROUTING.md), section 19.e.

## The short answer

**The order was wrong, not the room.** The pins of the finest chips (0.4 and 0.5 mm from pin to pin) were closed before their signals were laid.
Two things closed them:

- **Every supply is drawn before the router starts**, up to 1.5 mm wide and on the same layers as the signals.
- **Our own router is weak at fine pins.** It puts no via in a pad and keeps 0.15 mm everywhere. What it cannot get out in its first pass it
  seldom gets out later.

With another router (KiCadRoutingTools, open source) and the order turned round, the same parts at the same places on the same eight layers
come out almost whole.

## What shows it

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

## The ways out

<!-- WAYS -->
| way | what it brings | what it costs |
|---|---|---|
| **1. Finish the board in `hardware/` with the other router** (line f) | same parts, same places, same eight layers, same RF copper | smallest gap and track 0.127 mm in place of 0.15 (JLCPCB makes 0.09 on eight layers, and its quote of 2026-12-01, $277.57 for five bare boards, was for 0.10 to 0.12 mm with filled vias in pads: no extra money). No change to weight, functions or gateware |
| **2. Lay the slow copper new in the right order** (line s) | room to spare | as 1, and the supplies' drop, pair skew and heater bridges have to be checked anew |
| **3. Ten layers** | nothing: 8 nets fail with ten layers and 8 with eight, in the same order of work | a new impedance table; the price has to be read from JLCPCB's form (eight layers: $277.57 for five, read 2026-12-01); about 5 g more copper |
| **4. A larger board, or a block moved away from the FPGA** | not tried: the signals fit without it | new placement, new RF, heat and mechanical work; more weight |
| **5. Other FPGA balls** | not tried: no ball was found to be the cause | netlist, constraints file and gateware build (over an hour) |
<!-- /WAYS -->

## What I recommend

<!-- RECOMMEND -->
Way 1. One evening brought the installed board from 103 open nets (154 links) to 21 (38 links, 17 of them ground) this way, and every signal has been shown to fit. The last nets sit round two chips, and three supply tracks are what closes their pins.

Three spare nets of the FPGA (SPARE3_0, SPARE3_1 and the like) may be dropped if one of them is the last to stay open: nothing uses them.
<!-- /RECOMMEND -->
