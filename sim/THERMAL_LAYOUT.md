# Heaters and loop sensors: the layout study

## Rev B (2026-11-24): 80 x 155.5 mm, the GNSS strip

`sim/thermal_layout.py` and `sim/thermal.py`, rerun for rev B (docs/REVB.md):

- **gen/outline.py:** 80 x 155.5 mm. The zone is y 27-141.3 (9144 mm^2, 1.40 times rev A's), with the 26.5 mm GNSS
  strip below the cold slot and the rows 6 mm longer.
- **build/placement.json** of 2026-11-23 23:07 (md5 7b6b5b14...; frozen through `THERMAL_PLACEMENT` for the runs; 0
  overlaps). It includes U511/U512 and C531/C532 at their new anchors.
- **The zone's parts** now dissipate 2.58 W (rev A's model: 1.73 W). The list is under "What changed in the model".

**Rev A's sites, stretched by outline.revb_y, are not usable.** They score 15.95 C:

- loops 3 and 4 sit at 0 W even in the lab, because U507 and U508 landed beside the GNSS samplers;
- R522, Q503 and Q504 sit in the bank keep-outs;
- U505 and U506 sit on the outgoing switches' jogs (0.14 mm into the copper).

### The answer: f953 (65 C, four groups, 7.2 W)

| f953 | |
|---|---|
| worst flight - lab, 35 critical parts | **1.53 C** (row B.A's LFCG-360+ +1.53 on the hot day, GNSS SAWs 1 -1.53 in prop wash, GNSS sampler B +1.52) |
| prop wash power (0 C air) | 7.10 W (1.80 / 1.80 / 1.80 / 1.71) |
| lab / hot day power | 2.72 W / 1.08 W (no group under 0.15 W) |
| regulates from .. to (air, flight, cover, within 7.2 W) | **-0.7 .. 40.8 C** |
| hottest part | the PLL's board spot: 84.0 C in the lab, 85.0 C on the hot day |
| one guess changed | 1.60-1.97 C; prop wash h 60: 2.57 C; a better cover (h 3): 3.18 C; a 50 % leakier one (h 6): 12.4 C (the 8 W runs out) |
| thermal.py's own `run3`, current split | 1.61 C |
| the firmware test's checks, replicated | all pass (below) |

Rev A's s84 held 0.92 C with 6.45 W on a zone 1.40 times smaller.

![f953](../docs/images/thermal_layout_revb.png)

### The set point: 65 C

| | 65 C | 70 C |
|---|---|---|
| best layout searched at it | f953: 1.53 C | u112: 2.33 C, with groups 1 and 4 at 1.97 and 1.93 W in prop wash. With f953's margins it reaches only 2.78 C, and it cannot keep every group at or under 1.8 W |
| warmest air at which every loop regulates | **40.8 C** (f953) | **41.1 C** (u112). f953 itself at 70 C: 45.8 C |
| hottest critical part, hot day | 85.0 C | u112: 84.9 C, held there only by the search's 85 C rule. f953 at 70 C: 90.8 C (88.9 C in the lab) |
| prop wash at 0 C | 7.10 W | u112: 7.05 W. f953 at 70 C: 7.75 W, with groups 2 and 3 at 2 W, and it regulates only from +4.3 C air |

**Why 65 C:**

1. **Its regulation limit meets the rule.** It is 40.8 C, at or above 38 C.
   - FRONTEND.md 2.9 predicted a limit 8-9 C lower than rev A's 41.6 C. That estimate scaled the parts' extra heat
     against rev A's zone; the 1.40 times larger zone loses more.
   - The search also holds every loop at 0.15 W or more on the 40 C day (`--p-min 0.15`), so a searched layout
     regulates to 40 C by construction. What the extra 0.85 W costs is accuracy, not the limit.
2. **70 C breaks the parts' rating.** The clock cluster runs 19 C above the set point: the LMX2572, the ADCLK944,
   both GNSS samplers, the LMK1D1204 and the LTC6957-1, 1.85 W within about 16 x 30 mm round x 40, y 57-86.
   - At 70 C the PLL's spot reaches 89-91 C.
   - A layout searched at 70 C keeps it at 85 C only by letting everything round the cluster drift: 2.33 C at best.
   - The PLL's 0.65 W is sim/budget.py's high figure. With 0.40 W (the data sheet's one-output 75-86 mA, plus a
     second output), u112's hottest part falls to 83.3 C (the fanout). So the margin at 70 C stays thin either way.
3. **The firmware's closed-loop test is written for 65 C.** test/test_heater.c compares against 65.0.

### The budget: 6.5 W is not enough; 7.2 W

| budget at 65 C | best worst | prop wash groups W | note |
|---|---|---|---|
| 6.5 W, 2 W a group | 2.55 C (u101) | total 6.50 | the budget binds |
| 7.5 W, 2 W a group, hot-day floor 0.05 W | 1.81 C (u105) | 1.99 / 1.02 / 2.00 / 1.85 | two groups at their ceiling; the hot day's warm-up overshoots 1.13 C, and 2.08 C with the dead time x3 |
| 7.5 W, 2 W a group, floor 0.15 W | 1.77 C (w502) | 2.00 / 1.27 / 1.83 / 2.00 | at 4.75 V group 1 hits its ceiling |
| **7.2 W, 1.8 W a group, floor 0.15 W** | **1.53 C (f953)** | 1.80 / 1.80 / 1.80 / 1.71 | chosen |

- **The rise:** the total must go from 6.5 to 7.2 W.
- **Why the margins matter:** the 1.8 W search ceiling leaves each group 0.2 W below its 0.403 A x 5 V. The 0.15 W
  floor leaves every loop room to pull back on the hot day. With both, the search also found a better layout: 1.53 C,
  against 1.77-1.81 C without them.
- **From the 5 V supply:** 7.2 W of heater is 1.44 A. With the pod's other 5 V loads (+3V3_PLL 0.19 A, +3V3_RF about
  0.11 A), that is about **1.75 A** of the Brain-1's 5 V (rated 2.5 A, shared with its USB 5 V). Rev A drew 1.6 A.

### The 5 V rail (f953)

Each group's ceiling is 0.403 A x the rail. In prop wash at 0 C air:

| rail | ceiling | at a limit | prop wash total | worst flight - lab |
|---|---|---|---|---|
| 5.00 V | 2.02 W | none | 7.10 W | 1.53 C |
| 4.90 V | 1.97 W | none | 7.10 W | 1.61 C |
| 4.80 V | 1.93 W | group 2 | 7.07 W | 1.66 C |
| 4.75 V | 1.91 W | group 2 | 7.04 W | 1.86 C |
| 4.70 V | 1.89 W | group 2 | 7.01 W | 2.43 C |
| 4.60 V | 1.85 W | groups 2, 3 | 6.95 W | 3.66 C |
| 4.50 V | 1.81 W | groups 2, 3 | 6.84 W | 5.31 C |
| 4.40 V | 1.77 W | groups 2, 3 | 6.72 W | 6.99 C |

- **No group runs out down to 4.90 V.** Group 2 meets its ceiling at about 4.85 V: a lower rail puts more of each
  watt into its resistors, and its sensor needs 1.90 W at 4.90 V.
- **Rev A was better here:** no group ran out down to 4.47 V, with 1.81 C at 4.75 V and 2.73 C at 4.5 V. The rev B
  groups run at 1.8 W where rev A's ran at 1.3-1.9 W, so they have less headroom to lose. The fix is in the hardware
  ("What limits it", 1).

### Each loop (f953)

The firmware's own design (firmware/tools/heater_design.py), run on this layout with its outputs written outside
firmware/. The zone's heat capacity is rev A's 26.4 J/K scaled by the zone's area to 36.9 J/K, so C_k = 9.22 J/K.

| loop | 1 | 2 | 3 | 4 |
|---|---|---|---|---|
| sensor | U505 (69.0, 34.0) | U506 (48.0, 129.0) | U507 (76.0, 120.0) | U508 (3.0, 42.0) |
| gain G_kk, prop wash (K/W) | 20.31 | 9.99 | 13.76 | 22.17 |
| RGA diagonal, lab / wash / hot | 1.21 / 1.09 / 1.28 | 2.10 / 1.55 / 2.79 | 2.14 / 1.57 / 2.52 | 1.24 / 1.06 / 1.73 |
| nearest own heater (mm) | 2.2 | 6.7 | 5.7 | 9.4 |
| dead time (s) | 1.9 | 7.7 | 5.8 | 14.1 |
| tau_k (s) | 144.0 | 98.5 | 127.4 | 137.5 |
| Kp (mW/C) | 594.6 | 555.8 | 584.0 | 257.1 |
| Ki (mW/(C s)) | 12.463 | 7.834 | 9.213 | 2.665 |
| warm-up, lab: within 0.1 C from | 132 s | 174 s | 303 s | 341 s |
| warm-up, prop wash | 935 s | 1023 s | 993 s | 1192 s |
| warm-up, hot day (peak) | 173 s (+0.38 C) | 112 s (+0.44 C) | 94 s | 448 s (+0.42 C) |

**The checks of test/test_heater.c,** replicated with heater_design.simulate():

- **Nominal warm-up overshoot:** 0.10 C in the lab, 0.00 C in prop wash (limit 0.5), 0.45 C on the hot day (limit
  1.5).
- **After a 10 C drop:** the peak error is 0.97 C in the lab and 1.53 C on the hot day (limit 2.0).
- **Robustness, in the lab:** dead time x3 0.85 C, dead time x2 with heat capacity x0.5 1.00 C, heat capacity x2
  0.51 C (limit 1.5).
- **No zero crossings** after the drop.
- **Prop wash after the drop:** it cannot be held, as in rev A; the 7.2 W is spent.

**Every model variant has a steady state.** All four loops regulate in every variant but these:

- a better cover (h 3): loops 1 and 4 at 0 W on the hot day;
- a leakier cover (h 6): all four at 2 W;
- prop wash h 60 and a 4.75 V rail: group 2 at its ceiling.

**The guesses moved one at a time:**

| guess changed | worst |
|---|---|
| cover h 3 | 3.18 C (hot day: loops 1 and 4 at 0 W) |
| cover h 6 | 12.39 C (prop wash: all four at 2 W, 8.0 W) |
| connector 0.125 W/K | 1.77 C |
| connector 0.5 W/K | 1.60 C |
| SMA 0.016 W/K | 1.78 C |
| prop wash h 60 | 2.57 C (group 2 at 2 W) |
| 5 V rail at 4.75 V | 1.97 C (group 2 at its 1.90 W ceiling) |
| 5 V rail at 5.25 V | 1.87 C |

### Heaters and transistors (f953)

| group | resistors, in string order from +5V (x, y, rot) | transistor |
|---|---|---|
| 1 (96.5 mm) | R511 (39.0, 45.0) 90, R510 (63.0, 39.5) 90, R509 (67.0, 33.0) 0, R508 (67.5, 39.5) 90, R507 (62.5, 48.5) 90 | Q501 (55.5, 58.0) 0 |
| 2 (156.5 mm) | R522 (38.5, 37.0) 90, R521 (36.5, 111.0) 90, R520 (41.5, 116.5) 90, R519 (42.0, 126.0) 90, R518 (17.5, 126.5) 90 | Q502 (31.0, 136.5) 0 |
| 3 (158.0 mm) | R533 (41.0, 53.0) 90, R532 (45.0, 94.0) 90, R531 (52.0, 113.0) 0, R530 (72.0, 124.0) 90, R529 (72.0, 136.0) 0 | Q503 (57.0, 134.0) 0 |
| 4 (147.0 mm) | R547 (13.0, 33.5) 90, R546 (17.5, 36.0) 90, R545 (15.0, 42.5) 0, R544 (17.5, 50.0) 90, R543 (11.0, 47.0) 0 | Q504 (5.0, 119.0) 90 |

**Where they went:**

- **The cold end:** groups 4 and 1 hold it, each with four or five resistors round the outer side of its lane's cans
  (x 11-18 and 62-68). R511, R522 and R533 sit in the 7 mm between the cans and below them.
- **The strip between the banks** (x 33-47) has one resistor, R532 at (45, 94).
- **The far end:** groups 2 and 3 hold it, round the stubs and the attenuators.
- **The transistors:** Q502 and Q503 sit by the SMA slot, Q504 at the left edge by the attenuator, and Q501 below
  the right-hand cans.

**Group powers per case:**

| case | group 1 W | group 2 W | group 3 W | group 4 W | total W | hottest part C | out through cold / SMA bridges W |
|---|---|---|---|---|---|---|---|
| lab, still air, cover | 0.55 | 0.30 | 1.06 | 0.81 | 2.72 | 84.0 | 0.95 / 0.95 |
| flight, prop wash, cover | 1.80 | 1.80 | 1.80 | 1.71 | 7.10 | 84.2 | 2.80 / 1.89 |
| flight, hot day, cover | 0.15 | 0.22 | 0.56 | 0.15 | 1.08 | 85.0 | 0.86 / 0.71 |

**Each critical part against the lab:**

| part | lab C | prop wash - lab | hot day - lab |
|---|---|---|---|
| LMX2572 PLL | 84.0 | +0.19 | +1.00 |
| clock fanout | 82.8 | +0.71 | +0.40 |
| flip-flop A | 73.0 | +1.50 | +0.53 |
| GNSS sampler A | 77.5 | +0.98 | +0.47 |
| flip-flop B | 75.8 | +1.43 | -0.18 |
| GNSS sampler B | 80.9 | +1.52 | -0.92 |
| balun A | 70.9 | +0.24 | +1.08 |
| balun B | 73.8 | +0.54 | +0.25 |
| switch A1 (in) | 69.9 | -0.32 | +1.30 |
| switch A2 (out) | 66.8 | -0.76 | -1.51 |
| switch B1 (in) | 72.7 | +0.12 | +0.64 |
| switch B2 (out) | 65.5 | +0.37 | +0.80 |
| row A.A | 67.2 | -1.20 | +1.00 |
| row A.A ICs | 66.6 | -1.44 | +0.09 |
| row A.B | 67.5 | -1.06 | +0.97 |
| row A.B ICs | 66.7 | -1.18 | +0.16 |
| row A.C | 68.4 | -0.60 | +1.01 |
| row A.C ICs | 67.0 | -0.49 | +0.45 |
| row A.D | 72.1 | -0.05 | +1.19 |
| row A.D ICs | 68.3 | +0.40 | +0.90 |
| row B.A | 68.3 | -0.50 | +1.48 |
| row B.A ICs | 66.4 | -0.51 | +1.53 |
| row B.B | 68.5 | -0.30 | +1.44 |
| row B.B ICs | 66.6 | -0.21 | +1.44 |
| row B.C | 69.6 | +0.22 | +1.25 |
| row B.C ICs | 67.5 | +0.55 | +1.20 |
| row B.D | 73.7 | +0.56 | +0.97 |
| row B.D ICs | 69.2 | +1.41 | +0.98 |
| attenuator A | 63.6 | -0.70 | -1.51 |
| attenuator B | 65.4 | -1.38 | -0.55 |
| detector A | 64.3 | +0.84 | -0.84 |
| detector B | 65.2 | +0.07 | +0.29 |
| reference input | 74.3 | +0.93 | +1.03 |
| GNSS SAWs 0 | 67.1 | -1.51 | +0.50 |
| GNSS SAWs 1 | 68.9 | -1.53 | +0.14 |

"row A.C" is channel A's band C (the mean over the row's parts). "ICs" is the same row's integrated parts alone.

**The GNSS SAWs** move -1.5 C in prop wash. At FRONTEND.md 2.8's -35 ppm/C on 4 x 10 ns, that is about +-2.1 ps of
carrier-phase drift. FRONTEND.md assumed +-1.3 ps at +-0.92 C.

### Anchors to paste (f953, rev B's absolute frame)

The rev A anchors are written in rev A's frame and moved by the `revb_y` loop in gen/placement.py. These are already
in rev B's frame.

- **Where to paste:** paste the block after that loop, where it overrides them. Or replace the "temperature",
  "heaters" and drive-resistor lines in `ANCHORS` with its entries, and take U505-U508, R507-R511, R518-R522,
  R529-R533, R543-R547, Q501-Q504, R526, R527 and R541 out of the loop's list.
- **Ref order:** each group's resistors follow its string from +5V (R511 ... R507, then Q501).
- **Loop pairing:** U505 with Q501, U506 with Q502, U507 with Q503, U508 with Q504.

```python
# ---- rev B: the loop sensors, heaters, BCP56s and drive resistors (sim/THERMAL_LAYOUT.md "Rev B": f953, four groups,
# 65 C, 7.2 W; build/thermal_layout_revb.json), in rev B's absolute frame: after the revb_y loop, overriding it ----
ANCHORS.update({
    "U505": at(69.0, 34.0, 0), "U506": at(48.0, 129.0, 0), "U507": at(76.0, 120.0, 0),
    "U508": at(3.0, 42.0, 0),         # loop 4's sensor
    # heaters, on the bottom
    "R507": at(62.5, 48.5, 90, "B"), "R508": at(67.5, 39.5, 90, "B"), "R509": at(67.0, 33.0, 0, "B"),
    "R510": at(63.0, 39.5, 90, "B"), "R511": at(39.0, 45.0, 90, "B"), "Q501": at(55.5, 58.0, 0, "B"),
    "R518": at(17.5, 126.5, 90, "B"), "R519": at(42.0, 126.0, 90, "B"), "R520": at(41.5, 116.5, 90, "B"),
    "R521": at(36.5, 111.0, 90, "B"), "R522": at(38.5, 37.0, 90, "B"), "Q502": at(31.0, 136.5, 0, "B"),
    "R529": at(72.0, 136.0, 0, "B"), "R530": at(72.0, 124.0, 90, "B"), "R531": at(52.0, 113.0, 0, "B"),
    "R532": at(45.0, 94.0, 90, "B"), "R533": at(41.0, 53.0, 90, "B"), "Q503": at(57.0, 134.0, 0, "B"),
    "R543": at(11.0, 47.0, 0, "B"), "R544": at(17.5, 50.0, 90, "B"), "R545": at(15.0, 42.5, 0, "B"),
    "R546": at(17.5, 36.0, 90, "B"), "R547": at(13.0, 33.5, 90, "B"), "Q504": at(5.0, 119.0, 90, "B"),
    # the drive resistors on the bottom, beside their BCP56, nearest the pin each serves
    "R526": at(51.75, 136.25, 90, "B"),   # Q503's base (100, 0402), by its pin 1
    "R527": at(51.0, 131.75, 90, "B"),    # Q503's emitter sense (1 ohm, 1206), by its pin 3
    "R541": at(3.5, 125.0, 0, "B"),       # Q504's emitter sense (1 ohm, 1206), by its pin 3
})
```

**The rules, checked on the 23:07 placement** (all pass):

- **The heaters' keep-outs.** Every heater, BCP56 and drive-resistor courtyard is outside:
  - all six BANK_KEEP_BOTTOM rectangles;
  - the four GNSS cans grown by 1 mm;
  - the exit keep-out;
  - 1 mm round every through-hole;
  - 0.3 mm round every other bottom part;
  - 1 mm from the edges and slots.
- **Strings:** 96.5, 156.5, 158.0 and 147.0 mm.
- **Group powers:** 0.15-1.80 W in all three cases, 7.10 W in total in prop wash.
- **The TMP117s.**
  - All are clear of the top courtyards, BANK_KEEP, the fan-out bands and the cans.
  - Their gaps to the nearest RF copper are 1.53 mm (U505, beside channel B's column at x 66; in the strip that is
    lane 1's transmit pair), 16.5 mm (U506), 7.3 mm (U507) and 9.5 mm (U508).
- **Parts:** none above 85.0 C. The PLL's spot on the hot day is at the limit.

### What changed in the model

**sim/thermal.py:**

- **Four groups and four loop sensors** (U505-U508). Rev A's file still had three, with U508 only logged.
- **The critical parts are rebuilt by value from hardware/checks/netlist.net.** There are 35:
  - the PLL and the fanout;
  - both transmit flip-flops and both GNSS samplers (the four NB7V52Ms);
  - both baluns;
  - the four PE42540s (`SWITCH_PARTS` was the PE4259 and the ADRF5040);
  - the eight rows, each as the mean over its 13-18 parts;
  - each row's integrated parts on their own ("row A.C ICs"), which carry most of a row's group delay;
  - both attenuators, both ADL5904s (was the LTC5582) and the LTC6957-1;
  - each GNSS lane's four SAWs as one part, the mean of the four (their delays add: FRONTEND.md 2.8).
- **The rows are found again.** The walk from the incoming switch's throws now passes through the integrated parts
  (gen/bank.INLINE_PARTS, from in pad to out pad). Before, it stopped at any part with more than two pins, so it found
  none of rev B's rows. A row is named by its band, from gen/bank.CHANNELS' offset.
- **The dissipations, from the data sheets** (datasheets/txt/; the list sits above `PART_SPECS`):

  | part | W | source |
  |---|---|---|
  | LMX2572 | 0.65 | sim/budget.py's 190 mA at 3.3 V (unchanged; the data sheet's 75-86 mA is one output at 0 dBm) |
  | ADCLK944 | 0.35 | IVCC 139 mA at 2.5 V with all four outputs loaded (rev A 0.30) |
  | NB7V52M, each of 4 | 0.265 | ICC 90 typ / 110 max mA at 2.5 V, plus 16 mA of output (rev A 0.22) |
  | LTC6957-1 | 0.12 | 20 mA inside, plus one LVPECL pair's load through its emitter resistors (rev A 0.10) |
  | LMK1D1204 | 0.20 | IDD 60 mA at 100 MHz, 3.3 V. In the zone but not critical; **missing from rev A's model** |
  | ADL5904, each | 0.012 | 3.5 mA at 3.3 V (the LTC5582 was 0.10) |
  | BGA524N6, each of 8 | 0.014 | FRONTEND.md 2.9's 5 mA at 2.8 V (data sheet: 2.6 typ, 3.6 max) |
  | LP5907-2.8 | 0.02 | 0.5 V across it |
  | PE42540, PE43711, SAWs, filters, baluns | 0 | 90-150 uA; the signal's milliwatts |
  | the three LDOs (cold end) | 0.75 | rev A's 0.60, plus FRONTEND.md 2.9's 0.15 |

  The zone's 2.58 W is rev A's 1.73 W plus:
  - the GNSS front end's 0.71 W;
  - the LMK1D1204's 0.20 W;
  - the flip-flops' and the fanout's corrections;
  - less the detectors' 0.18 W.
- **`THERMAL_PLACEMENT`** names a frozen copy of build/placement.json.

**sim/thermal_layout.py:**

- **No heater under a GNSS can.** gen/outline.FRAMES, grown by 1 mm, are bottom keep-outs.
- **No TMP117 in or on a can.** Each can's wall line, grown by the ring, the clips' reach, the gap and the 1.3 mm RF
  rule, is a top keep-out. The GNSS lines outside the cans (each jack to its first SAW, each last LNA to its sampler)
  are RF lines.
- **The jogs at the PE42540s' throw pads** come from the placed pads: 1.25 mm either side of the switch's centre.
  Rev A's 0.75 mm was the ADRF5040's.
  - Each row is a vertical line at its x (the column plus gen/bank.CHANNELS' offset), from the incoming switch's jogs
    to the outgoing switch's.
  - That covers rows B and C starting 5-6 mm lower (bank.ROW_Y0), and every row running straight on from its last
    part to the outgoing jog.
- **`envelope()`** looked for the warmest regulated air only above 40 C. It now steps down from 40 C when a loop
  already sits at 0 W there.
- **A layout with no steady state is no longer walled off** (`--hard-fold` restores the wall). Past about 2.5 W a
  group's transistor takes less of each watt, so a group that would need more has no solution.
  - With four groups near 2 W in prop wash, up to 90 % of an element's moves met that wall, and the search stalled
    at 3-6 C.
  - Such a layout now scores 5 + 5 x the sensor's shortfall (K). It is still never chosen, but the search can cross
    it.
- **`--keep-bottom x0,y0,x1,y1`** adds a heater keep-out (below, 4).

### How the search went

| round | what | best |
|---|---|---|
| 1 | from the stretched layout, 65 / 70 C x 6.5 / 7.5 W, 3 seeds each | 2.91 C (65 C, 7.5 W); 3.26 C at 70 C |
| 2 | the same, plus 5 random starts and the round-1 results | 1.81 C (65 C, 7.5 W); 2.55 C (65 C, 6.5 W); 2.33 C (70 C, 7.5 W) |
| 2e | `--split equal` (no fold), 6 random starts | 1.59 C (65 C), 2.29 C (70 C): good starts, not layouts |
| 3-4 | refinements with 20-25 kicks; the soft rule | 1.81-1.86 C: no better |
| 5 | the 0.15 W hot-day floor | 1.77 C (w502) |
| 6 | the floor, plus 1.8 W a group and 7.2 W | 1.57 C (m902); 70 C with the same margins: 2.78 C, over budget |
| 7 | m902 refined, 6 seeds | 1.52-1.57 C. **f953**: 1.53 C, the best firmware margins (f956: 1.52 C) |

### Running it again (rev B)

```
export THERMAL_PLACEMENT=/path/to/frozen/placement.json        # optional: a copy of build/placement.json
python3 sim/thermal_layout.py --show placed --tset 65 --p-total 7.2 --no-robust --json build/tl4_placed.json
for s in 951 952 953 954 955 956; do python3 sim/thermal_layout.py --tset 65 --groups 4 --p-min 0.15 --p-max 1.8 \
        --p-total 7.2 --start build/thermal_layout_revb.json --restarts 0 --kicks 10 --keep 1 --seed $s \
        --json build/tl4_$s.json > build/tl4_$s.log 2>&1 & done
python3 sim/thermal_layout.py --show build/tl4_953.json --out build/tl4_953_check.json \
        --png docs/images/thermal_layout_revb.png
```

- **From a far start** (the stretched layout, or a placement that moved a lot), start with `--restarts 5` and a
  `--split equal` round, then refine those with the current split and the margins.
- **What it reads and the rules it keeps:** as rev A's "Running it again" below lists them, plus the cans, the GNSS
  lines and the throw pads ("What changed in the model").
- **Times:** a refinement of 10 kicks takes about 5 min a core from a polished layout and 15-30 min from a far
  start; a `--show` takes about 3 min.

### The firmware's heater tables

These were not regenerated: firmware/ belongs to another session. The set point stays 65 C. The budget, the zone's
heat capacity and every gain change:

1. **firmware/tools/heater_design.py:**
   - `P_TOTAL_MAX = 6.5` becomes 7.2 (it asserts that the layout file's `p_total` matches);
   - `C_TOTAL = 11.0 * 2.4` becomes `11.0 * 2.4 * 9144 / 6544` (36.9 J/K);
   - point `LAYOUT` at build/thermal_layout_revb.json, or copy that file over build/thermal_layout_4g.json.
2. **firmware/src/config.h:** `HEATER_MAX_MW_DEFAULT` and `HEATER_MAX_MW_LIMIT` go from 6500 to 7200 (the comment's
   1.6 A becomes about 1.75 A). `SETPOINT_DEFAULT_C100` stays 6500.
3. **Then:** `make -C firmware gen && make -C firmware check-gen && make -C firmware test`.

**The new gains**, from heater_design.py's own code on f953 (outputs written outside firmware/):

| | loop 1 | loop 2 | loop 3 | loop 4 |
|---|---|---|---|---|
| Kp (mW/C), rev A s84 -> rev B f953 | 586.1 -> 594.6 | 505.3 -> 555.8 | 439.2 -> 584.0 | 354.7 -> 257.1 |
| Ki (mW/(C s)) | 12.286 -> 12.463 | 9.651 -> 7.834 | 7.125 -> 9.213 | 6.385 -> 2.665 |

### What limits it, and what would help

1. **The per-group ceiling.** Each group gets 0.403 A x 5 V = 2 W, and its 10 ohm string would cap it near 0.43 A
   anyway. Rev B runs every group at 1.8 W in prop wash, so a 4.85 V rail or a leakier cover runs them out.
   - **The fix:** five 1.5 ohm 2512s (7.5 ohm a string) and a 0.5 A full scale would give each group 2.5 W.
   - **What that changes:** the PWM filter's divider or the sense resistor, `HEATER_FS_MA_AT_3V3` and
     `HEATER_GROUP_MAX_MW`.
   - **What it gives back:** the rail margin, and room for a cover worse than h 4.
2. **The clock cluster's heat.** Its 1.85 W in about 16 x 30 mm puts the PLL's spot 19 C above the set point: 84 C in
   the lab at 65 C.
   - The LMX2572's 0.65 W is sim/budget.py's high figure. Measure it on the bench.
   - Spreading the cluster (the LMK1D1204 and the samplers) would lower the spot and the hot-day drift.
3. **The banks cannot be heated from below.** Their heat comes from the cold end, from the 14 mm strip between them
   (x 33-47; rev A's was 17 mm) and from the far end.
4. **The transmit lanes in the GNSS strip.** docs/REVB.md has them on F.Cu with via fences at x 11-18 and 62-69,
   y 27-57. No rule keeps the heaters off them, and gen/routes.py fences only the two output lines today.
   - **What sits there:** group 4's five resistors and group 1's R507-R510 are on the bottom right under those
     corridors.
   - **If the lanes get through-via fences,** rerun with `--keep-bottom 11,27,18,55 --keep-bottom 62,27,69,55`.
   - **A first what-if round** (four seeds from f953 and m902, plus two random starts each, the same margins) reached
     2.74 C. The flanks of the cold end are where groups 1 and 4 hold the SAWs and the flip-flops against the cold
     bridges, so a fence there costs about 1.2 C unless the lanes' fences can stop short of the heaters' pads.
5. **What the search does not see.** It optimises the steady state at 5 V only. The rail sweep, the guesses and the
   firmware checks are the checks, and they come in that order: loops that settle, then firmware margins, then
   accuracy.

---

## Rev A (2026-11-22): 80 x 123 mm

Everything below is rev A's study, kept for the record.

`sim/thermal_layout.py` and `sim/thermal.py`, 2026-11-22. Final placement:

- **gen/outline.py:** an 80 x 123 mm T. The cold slot is at y 24–27, the zone at y 27–108.8.
- **build/placement.json** of 23:02: the filter rows final; the banks', stubs' and columns' bottom keep-outs.
- **Set point** 65 C.

Every number is an estimate. It rests on thermal.py's guessed heat-transfer coefficients and conductances (see its
docstring); the sensitivity tables show how far those guesses move it. Coordinates are in the **board frame**
(x across, y along from the connector end).

**Metric.** For each critical part: its temperature in "flight, prop wash, cover" (0 C air) and in "flight, hot
day, cover" (40 C air), each minus "lab, still air, cover". All three cases have the loops at the set point.

There are 21 critical parts:

- the PLL and the fanout;
- both flip-flops;
- the eight filter rows (four bands per channel), each read as the mean over its 15–30 parts;
- the four ADRF5040s;
- both attenuators and both detectors;
- the reference input.

### The answer: s84 (four groups, 6.5 W)

The zone needs about 6.5 W of heater in prop wash at 0 C air; three groups (6 W at most) cannot hold it.

**The constraints** (`gen/placement.BANK_KEEP_BOTTOM`, read from the file). No heater or BCP56 may sit:

- under the banks: x 0.5–31.5 and 48.5–79.5, over y 41.5–77;
- under the stubs' finger vias and fences: (12.5, 77, 24, 90) and (56, 77, 67.5, 90);
- under the columns' fences down to the SMA slot: x 12.7–15.3 and 64.7–67.3, from y 77.

That leaves the heaters:

- the zone's cold end (y 28–41.5);
- the 17 mm strip between the banks (x 31.5–48.5);
- the far end round the stubs.

**On top,** the TMP117s stay out of BANK_KEEP and 1.3 mm from every RF line, ends included:

- the columns at x 14 and 66;
- the rows at x 4.25 / 10.75 / 17.0 / 26.5 and 53.5 / 63.0 / 69.25 / 75.75, over y 41.85–75.95;
- the jogs at y 42.6, 44.1, 73.7 and 75.2.

**r62 breaks the new rules** with R507, R509, R518, R519, R543 (the stub and column rectangles), Q503 and Q504 (by
0.1 mm), and R522 (by 0.4 mm). Its four TMP117s still pass.

**The search.**

1. **First round:** four refinements from r62 (r71–r74) and two fresh searches, `--groups 4 --p-total 6.5`.
2. **The RF check corrected.** The first round's RF check only looked across each line, not past its ends. The
   best two, r71 and r72, put U506 at (28.0, 78.0), just 0.66 mm diagonally from the end of the x 26.5 broadband
   row. The check now covers the ends too, and `thermal_layout.py` keeps that rule.
3. **Second round:** four refinements under the corrected rule: from r72 (s81, s82, s84) and from r71 (s83).
   Each moved U506 to (28.0, 79.0).

Each candidate went through the model's guesses, the 5 V rail and `make -C firmware gen test`:

| layout | worst | 4.75 V | 4.5 V | loops settle in every variant | firmware tests (worst robustness overshoot, limit 1.5 C) |
|---|---|---|---|---|---|
| r71 | 0.95 C | 1.59 C | 2.08 C | yes | pass, 1.499 C; U506 too near a row's end |
| r72 | 0.93 C | 1.75 C | 2.54 C | yes | pass, 0.50 C; U506 too near a row's end |
| r73 | 0.85 C | 1.49 C | 4.01 C | yes | 1 failure |
| r74 | 0.93 C | 2.08 C | 4.13 C | yes | pass |
| x75, x76 (fresh) | 1.03, 0.96 C | | | | |
| s81 | 0.93 C | 1.85 C | 2.84 C | yes | pass, 0.59 C |
| s82 | 0.93 C | 1.83 C | 2.78 C | yes | pass, 0.53 C |
| s83 | 0.94 C | 1.64 C | 2.15 C | yes | pass, 1.455 C |
| **s84** | **0.92 C** | **1.81 C** | **2.73 C** | **yes** | **pass, 0.60 C** |

**s84 is the recommendation:**

- **It settles.** Its loops settle in every variant of the model's guesses, and it passes the firmware tests with
  margin: 0.60 C of 1.5 at worst in the robustness cases.
- **It is the most accurate of the layouts with that margin,** and the best of them in most of the variants.
- **It keeps regulating on a low rail.** No group reaches its ceiling down to 4.47 V.

s82 is equivalent (0.53 C robustness, 0.93 C worst, 2.78 C at 4.5 V).

**s83 is the low-rail alternative.** It is 0.6 C better at 4.5 V, but, like r71, it passes the robustness test only
narrowly (1.455 C of 1.5).

| s84 | |
|---|---|
| worst flight - lab | 0.92 C (reference input -0.92, switch B1 +0.92, attenuator B -0.90) |
| prop wash power | 6.45 W (1.41 / 1.31 / 1.88 / 1.86) |
| lab / hot day power | 2.42 W / 1.17 W |
| regulates from .. to (air, flight, cover, within 6.5 W) | -0.4 .. 41.6 C |
| hottest part | 78.8 C (the PLL's board spot) |
| one guess changed (connector, SMAs, cover h 3) | 1.1–1.9 C |
| a 50 % leakier cover / prop wash h 60 (the 6.5 W runs out) | 4.4 / 2.6 C |
| thermal.py's own `run3`, current split | 1.12 C |

### The 5 V rail (s84)

Each group's ceiling is 0.403 A x the rail, and the total is 6.5 W. In prop wash at 0 C air:

| rail | ceiling | at a limit | prop wash total | worst flight - lab |
|---|---|---|---|---|
| 5.00 V | 2.00 W | none | 6.45 W | 0.92 C |
| 4.90 V | 1.96 W | none | 6.44 W | 1.27 C (reference input) |
| 4.80 V | 1.92 W | none | 6.43 W | 1.63 C |
| 4.75 V | 1.90 W | none | 6.42 W | 1.81 C |
| 4.70 V | 1.88 W | none | 6.41 W | 1.99 C |
| 4.60 V | 1.84 W | none | 6.38 W | 2.35 C |
| 4.50 V | 1.80 W | none | 6.35 W | 2.73 C |
| 4.47 V | 1.79 W | none | 6.34 W | 2.84 C |

**No group runs out** down to 4.47 V.

- **The nearest is group 4.** It needs 1.75 W at 4.47 V against its 1.79 W ceiling.
- **Group 3 moves the other way.** It falls from 1.88 W at 5 V to 1.60 W, as a lower rail puts more of each watt
  into its resistors.

**The error that does grow comes from the split, not the ceilings.** The reference input drifts as the heat moves
between the transistors and the resistors.

### Anchors to paste into gen/placement.py (s84, final frame)

These replace the "temperature" and "heaters" blocks of `ANCHORS`.

- **Ref order.** Each group's resistors follow its string from +5V (R511 ... R507, then Q501, and so on).
- **Loop pairing.** U505 with Q501, U506 with Q502, U507 with Q503, U508 with Q504.

```python
    # ---- temperature (sim/THERMAL_LAYOUT.md: s84, four groups, 6.5 W, final placement) ----
    "U505": at(53.0, 80.0, 0),
    "U506": at(28.0, 79.0, 0),
    "U507": at(28.0, 34.0, 0),
    "U508": at(56.0, 34.0, 0),        # loop 4's sensor
    # ---- heaters, on the bottom ----
    "R507": at(52.0, 82.0, 0, "B"), "R508": at(35.5, 86.5, 90, "B"), "R509": at(10.0, 81.0, 90, "B"),
    "R510": at(19.5, 34.5, 0, "B"), "R511": at(26.5, 32.5, 90, "B"), "Q501": at(59.0, 99.0, 0, "B"),
    "R518": at(17.5, 94.0, 90, "B"), "R519": at(22.5, 94.0, 90, "B"), "R520": at(26.0, 82.0, 90, "B"),
    "R521": at(58.0, 92.0, 0, "B"), "R522": at(45.5, 43.0, 90, "B"), "Q502": at(8.0, 89.0, 0, "B"),
    "R529": at(26.0, 39.0, 0, "B"), "R530": at(3.0, 33.5, 90, "B"), "R531": at(15.5, 30.0, 0, "B"),
    "R532": at(39.0, 35.0, 0, "B"), "R533": at(69.5, 32.0, 90, "B"), "Q503": at(37.0, 42.0, 0, "B"),
    "R543": at(72.5, 84.0, 90, "B"), "R544": at(77.0, 85.0, 90, "B"), "R545": at(76.5, 34.5, 90, "B"),
    "R546": at(61.0, 35.0, 0, "B"), "R547": at(58.5, 30.5, 0, "B"), "Q504": at(36.0, 62.0, 0, "B"),
    # ---- the drive resistors on the bottom, beside their BCP56 (courtyard gap 0.4-0.5 mm) ----
    "R526": at(33.75, 46.5, 0, "B"),    # Q503's base (100, 0402), by its pin 1
    "R527": at(32.5, 36.75, 0, "B"),    # Q503's emitter sense (1 ohm, 1206), by its pin 3
    "R541": at(34.0, 56.75, 0, "B"),    # Q504's emitter sense (1 ohm, 1206), by its pin 3
```

**The rules, checked on the 23:02 placement:**

- **The keep-outs.** Every heater, BCP56 and drive-resistor courtyard is outside all six BANK_KEEP_BOTTOM rectangles.
  In the strip, Q504 and R541 start at x 31.6 and 31.7, and R522 ends at x 47.43. R527 crosses x 31.5, but at
  y 35.7–37.9, on the cold side of the banks' y 41.5.
- **Other bottom parts.** All clear: the U601 group, U511, U512, the switches' support parts and J403's holes.
- **Edges.** All are 1 mm from the edges and slots, and out of the B.Cu exit keep-out.
- **Strings:** 160, 160, 155 and 160 mm.
- **The TMP117s.**
  - All are out of BANK_KEEP and the fan-out bands, and clear of C122, R481 and D401.
  - Their gaps to the nearest RF trace edge are 2.66 mm (U505, past the end of the x 53.5 row), 1.66 mm (U506, past
    the end of the x 26.5 row), 6.46 mm (U507) and 6.54 mm (U508).

![s84](../docs/images/thermal_layout_4g.png)

**Heaters and transistors:**

| group | resistors, in string order from +5V (x, y, rot) | transistor |
|---|---|---|
| 1 (160 mm) | R511 (26.5, 32.5) 90, R510 (19.5, 34.5) 0, R509 (10.0, 81.0) 90, R508 (35.5, 86.5) 90, R507 (52.0, 82.0) 0 | Q501 (59.0, 99.0) 0 |
| 2 (160 mm) | R522 (45.5, 43.0) 90, R521 (58.0, 92.0) 0, R520 (26.0, 82.0) 90, R519 (22.5, 94.0) 90, R518 (17.5, 94.0) 90 | Q502 (8.0, 89.0) 0 |
| 3 (155 mm) | R533 (69.5, 32.0) 90, R532 (39.0, 35.0) 0, R531 (15.5, 30.0) 0, R530 (3.0, 33.5) 90, R529 (26.0, 39.0) 0 | Q503 (37.0, 42.0) 0 |
| 4 (160 mm) | R547 (58.5, 30.5) 0, R546 (61.0, 35.0) 0, R545 (76.5, 34.5) 90, R544 (77.0, 85.0) 90, R543 (72.5, 84.0) 90 | Q504 (36.0, 62.0) 0 |

**Group powers per case:**

| case | group 1 W | group 2 W | group 3 W | group 4 W | total W | hottest part C | out through cold / SMA bridges W |
|---|---|---|---|---|---|---|---|
| lab, still air, cover | 0.87 | 0.52 | 0.21 | 0.83 | 2.42 | 77.9 | 1.08 / 0.86 |
| flight, prop wash, cover | 1.41 | 1.31 | 1.88 | 1.86 | 6.45 | 78.8 | 3.17 / 1.69 |
| flight, hot day, cover | 0.45 | 0.25 | 0.06 | 0.41 | 1.17 | 77.4 | 0.98 / 0.64 |

**Each critical part against the lab:**

| part | lab C | prop wash - lab | hot day - lab |
|---|---|---|---|
| LMX2572 PLL | 77.9 | +0.87 | -0.52 |
| clock fanout | 70.9 | +0.44 | -0.20 |
| flip-flop A | 63.3 | -0.21 | +0.72 |
| flip-flop B | 65.3 | -0.52 | -0.04 |
| filter A1 | 65.0 | -0.26 | +0.46 |
| filter A2 | 63.7 | -0.22 | +0.64 |
| filter A3 | 63.0 | -0.18 | +0.89 |
| filter A4 | 68.2 | -0.42 | -0.23 |
| filter B1 | 64.5 | -0.03 | +0.76 |
| filter B2 | 63.4 | +0.42 | +0.86 |
| filter B3 | 63.1 | +0.46 | +0.92 |
| filter B4 | 66.9 | -0.41 | +0.39 |
| switch A1 | 63.5 | +0.66 | +0.77 |
| switch A2 | 64.7 | +0.04 | -0.07 |
| switch B1 | 64.4 | +0.92 | +0.46 |
| switch B2 | 63.6 | +0.85 | +0.55 |
| attenuator A | 63.1 | -0.34 | -0.26 |
| attenuator B | 63.4 | -0.90 | +0.01 |
| detector A | 64.3 | -0.06 | +0.06 |
| detector B | 65.4 | -0.42 | -0.05 |
| reference input | 72.9 | -0.92 | -0.92 |

**The guesses moved one at a time** (every one settles):

| guess changed | worst |
|---|---|
| cover h 3 | 1.89 C |
| cover h 6 | 4.37 C (prop wash: groups 1 and 4 at 2 W) |
| connector 0.125 W/K | 1.31 C |
| connector 0.5 W/K | 1.11 C |
| SMA 0.016 W/K | 1.43 C |
| prop wash h 60 | 2.57 C (groups 3 and 4 at 2 W) |
| 5 V rail at 4.75 V | 1.81 C |
| 5 V rail at 5.25 V | 1.63 C |

### The firmware's heater design (regenerated on s84)

- **The make targets** (`build/thermal_layout_4g.json` = s84):
  - `make -C firmware gen`: the model reproduces the layout file's powers exactly; it rewrote
    src/gen/heater_params.h and test/gen/thermal_model.h.
  - `make -C firmware check-gen`: up to date.
  - `make -C firmware test`: 15956 checks, 0 failures.
- **The loop design** (prop wash):

  | loop | 1 | 2 | 3 | 4 |
  |---|---|---|---|---|
  | gain G_kk (K/W) | 9.68 | 12.04 | 10.58 | 15.13 |
  | nearest own heater (mm) | 2.2 | 3.6 | 5.4 | 4.3 |
  | dead time (s) | 1.9 | 3.1 | 5.4 | 3.9 |
  | tau_k (s) | 67.7 | 79.6 | 71.6 | 74.5 |
  | Kp (mW/C) | 586.1 | 505.3 | 439.2 | 354.7 |
  | Ki (mW/(C s)) | 12.286 | 9.651 | 7.125 | 6.385 |

  C_k is 6.6 J/K per loop and tau_c 10 s.
- **The closed-loop tests:**
  - warm-up overshoot 0.04 C in the lab, 0.03 C in prop wash and 0.22 C on the hot day;
  - in the robustness cases (dead time x3, heat capacity x0.5 or x2), at most 0.60 C (limit 1.5);
  - after a 10 C ambient drop, the peak error is at most 0.93 C (limit 2.0).

### Earlier choices

| layout | file | note |
|---|---|---|
| r72 | `build/thermal_layout_4g_r72.json` | this round's first pick; U506 0.66 mm from the end of the x 26.5 row |
| r71 | `build/thermal_layout_4g_r71.json` | the same U506 problem; narrow robustness pass |
| r62 | `build/thermal_layout_4g_r62.json` | chosen at 22:50; breaks the stub, column and widened bank keep-outs |
| x66 | `build/thermal_layout_4g_x66.json` | 22:50's low-rail alternative; its loops hunt with the SMAs' conductance doubled |
| r54, r52 | `build/thermal_layout_4g_r54.json`, `build/thermal_layout_4g_r52.json` | before the bank keep-outs |

### Three groups

Three groups cannot hold this zone: 5.65 C at 5 W, and 2.81 C at their 6 W limit, on the 80 x 120 placement of
19:17. They were not re-run on the final placement, where the keep-outs leave even less room.

### What limits it

1. **The size of the zone, against the heater power.** From the lab to prop wash at 0 C, the cold bridges carry
   1.08 -> 3.17 W and the SMA bridges 0.86 -> 1.69 W. The heaters add 4.0 W on top of the lab's 2.4 W, using 6.45
   of the 6.5 W.
2. **The keep-outs.** No heater may sit under the banks, the stubs' via fields or the columns' fences, so the banks
   are heated from the cold end, the strip between them and round the stubs. Two transistors and R522 sit in the
   17 mm strip.
3. **The total budget.** It is 6.45 of 6.5 W at 0 C air, so a leakier cover or stronger prop wash saturates the
   groups, and the parts then move 3–4 C.
4. **The hot limit.** At 65 C the parts' own heat leaves the heaters 1.2 W on a 40 C day. The first loop reaches
   0 W at 41.6 C air.
5. **How the heat divides.** A group's heat moves from its transistor to its resistors as its power rises, and
   with the rail. On a low rail that, not the ceilings, is what costs accuracy here.
6. **What the search does not see.** It optimises steady state at 5 V only. The firmware's closed-loop tests, the
   rail cases and the guesses are the checks, and the choice is made in that order: loops that settle, then
   firmware margins, then accuracy.

### Running it again

When the placement moves:

```
python3 sim/thermal_layout.py --show placed --tset 65 --p-total 6.5 --json build/tl4_placed.json   # placed, as a layout file
for s in 81 82 83 84; do python3 sim/thermal_layout.py --tset 65 --groups 4 --p-total 6.5 --start build/tl4_placed.json \
        --restarts 0 --kicks 4 --keep 1 --seed $s --json build/tl4_$s.json > build/tl4_$s.log & done; wait
python3 sim/thermal_layout.py --show build/tl4_84.json --out build/tl4_84_check.json    # each: the guesses, the 5 V rail
cp build/tl4_84.json build/thermal_layout_4g.json        # the one chosen: the file heater_design.py reads
make -C firmware gen && make -C firmware check-gen && make -C firmware test
```

`--start` moves any sensor that breaks a rule to the nearest legal spot.

**Times** (one core per process):

| step | time |
|---|---|
| a refinement | 10–30 min (no kicks to 8 kicks) |
| `--show` | about a minute |
| `make gen` plus `make test` | about 4 min per layout |

**What it reads:**

- **gen/outline.py:** the outline, slots, bridges, zone and jacks.
- **build/placement.json:** every part's position.
- **The netlist:** the critical parts by value, and the filter rows by connection.
- **gen/bank.py:** the row offsets, for the RF lines.
- **gen/placement.py,** imported read-only: courtyards, fan-out bands, BANK_KEEP, BANK_KEEP_BOTTOM, through-holes.

**The rules it keeps:**

- **Heater courtyards:**
  - 1 mm from the edges and slots;
  - out of the exit keep-out and every BANK_KEEP_BOTTOM rectangle;
  - 1 mm from through-holes;
  - 0.3 mm from each other and from every other bottom-side part. The groups' bottom-side drive resistors are the
    exception: they are re-placed beside their BCP56, courtyard within 4 mm, nearest the pin they serve, under the
    same keep-outs.
- **Strings:** at most 160 mm.
- **TMP117s:**
  - 0.3 mm from any top courtyard;
  - out of the fan-out bands and BANK_KEEP;
  - 1.3 mm from every RF line's copper. The check boxes each line out by 1.3 mm in every direction, ends included;
    at a line's end the square corner is slightly stricter than a true distance.
- **Group powers:** 0–2 W, at most the budget in total, the heat divided by current.
- **Loops:** each loop's own gain, Niederlinski's index and the RGA diagonal checked at every operating point.
- **Parts:** none above 85 C.
- **Steady state:** a layout with no exact steady state is rejected.

### Follow-ups

- **The B.Cu routing.** The strings run on B.Cu and cross; groups 1, 2 and 4 use the full 160 mm. Q503, Q504, R522
  and the drive resistors share the strip between the banks with the U601 group.
- **The emitter resistors.** Put each top-side 1 ohm emitter resistor (R505, R516) beside its BCP56 too; the model
  counts its heat with the transistor's.
- **The rows' ends.** `rf_lines()` ends each broadband row 1.5 mm past its outer switch (y 75.95). If the copper
  really stops nearer the switch, U506 has more room than the 1.66 mm counted here.

### Earlier studies (superseded)

| board | result |
|---|---|
| 50 x 95 | three groups held 0.80 C with 4.2 W |
| 70 x 107 | three groups 1.15 C and four groups 1.69 C at 5 W; 0.45–0.69 C with about 5.5 W |
| 80 x 120 / 123 | before the bank keep-outs, four groups 0.65–0.86 C at 6.5 W (r52, r54) and three groups 5.65 C at 5 W; under the first bank keep-outs, r62 at 0.90 C |
